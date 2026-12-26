import argparse
import re

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


class _VerbatimTextCompiler(postgresql.dialect.statement_compiler):
    """Render reflected SQL source without interpreting colons as parameters."""

    def visit_textclause(self, textclause, *args, **kwargs):
        return textclause.text


class _OutputDialect(postgresql.dialect):
    statement_compiler = _VerbatimTextCompiler
    supports_statement_cache = False

    def __init__(self):
        # The output is a script, not input for a driver that unescapes "%%".
        super().__init__(paramstyle="named")


def _regex_argument(value: str) -> str:
    try:
        re.compile(value)
    except (re.error, OverflowError, RecursionError) as exc:
        raise argparse.ArgumentTypeError(f"invalid regular expression: {exc}") from exc
    return value


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspect a PostgreSQL database and print table DDL."
    )
    parser.add_argument(
        "--url",
        help="database URL (for example, postgresql://user@localhost/database)",
        required=True,
    )
    parser.add_argument("--schema", help="schema name (default: connection's default)")
    parser.add_argument(
        "--include", type=_regex_argument, help="only emit tables matching this regex"
    )
    parser.add_argument(
        "--exclude", type=_regex_argument, help="skip tables matching this regex"
    )
    parser.add_argument(
        "--include-indexes",
        action="store_true",
        help="also emit standalone indexes for the selected tables",
    )
    return parser.parse_args(argv)


# SQLAlchemy reflects parent names without their schemas.
_INHERITANCE_QUERY = sa.text(
    """
    SELECT child_ns.nspname, child.relname, pg_catalog.pg_table_is_visible(child.oid),
           parent_ns.nspname, parent.relname, pg_catalog.pg_table_is_visible(parent.oid)
    FROM pg_catalog.pg_inherits AS i
    JOIN pg_catalog.pg_class AS child ON child.oid = i.inhrelid
    JOIN pg_catalog.pg_namespace AS child_ns ON child_ns.oid = child.relnamespace
    JOIN pg_catalog.pg_class AS parent ON parent.oid = i.inhparent
    JOIN pg_catalog.pg_namespace AS parent_ns ON parent_ns.oid = parent.relnamespace
    WHERE child.relkind IN ('r', 'p')
    ORDER BY i.inhrelid, i.inhseqno
    """
)


def _resolve_inheritance(metadata: sa.MetaData, engine: sa.Engine) -> None:
    """Qualify reflected parent names and order parents before their children."""
    children = [
        table
        for table in metadata.tables.values()
        if table.dialect_options["postgresql"].get("inherits")
    ]
    if not children:
        return

    # Tables reflected without a schema are those visible on the search path.
    parents_by_child: dict[tuple[str | None, str], list[tuple[str, str, bool]]] = {}
    with engine.connect() as connection:
        for child_schema, child, child_visible, *parent in connection.execute(
            _INHERITANCE_QUERY
        ):
            for schema in (child_schema, None) if child_visible else (child_schema,):
                parents_by_child.setdefault((schema, child), []).append(tuple(parent))

    tables = {(table.schema, table.name): table for table in metadata.tables.values()}
    preparer = _OutputDialect().identifier_preparer
    for table in children:
        inherits = []
        for schema, name, visible in parents_by_child.get(
            (table.schema, table.name), ()
        ):
            if table.schema is None and visible:
                inherits.append(name)
            else:
                # The compiler quotes each parent as a single identifier.
                qualified = f"{preparer.quote_schema(schema)}.{preparer.quote(name)}"
                inherits.append(sa.sql.quoted_name(qualified, quote=False))
            for parent_schema in (schema, None) if visible else (schema,):
                parent = tables.get((parent_schema, name))
                if parent is not None:
                    table.add_is_dependent_on(parent)
        if inherits:
            table.dialect_options["postgresql"]["inherits"] = tuple(inherits)


def _render_schema(
    metadata: sa.MetaData,
    *,
    include: str | None,
    exclude: str | None,
    include_indexes: bool,
) -> list[str]:
    included = re.compile(include) if include is not None else None
    excluded = re.compile(exclude) if exclude else None
    tables = [
        table
        for table in sorted(metadata.tables.values(), key=lambda table: table.key)
        if (included is None or included.search(table.name))
        and (excluded is None or not excluded.search(table.name))
    ]

    dialect = _OutputDialect()

    def render(ddl: sa.sql.ClauseElement) -> str:
        # Strip only the exterior padding. Inside a SQL literal, spaces and
        # newlines can be part of a column's default value or an expression.
        return str(ddl.compile(dialect=dialect)).strip() + ";"

    statements = []
    for table, constraints in sa.schema.sort_tables_and_constraints(tables):
        if table is None:
            # Cyclic or explicitly deferred foreign keys need ALTER TABLE
            # statements after both tables (and any requested indexes) exist.
            deferred = sorted(
                (constraint.table.key, render(sa.schema.AddConstraint(constraint)))
                for constraint in constraints
            )
            statements.extend(statement for _, statement in deferred)
            continue

        statements.append(
            render(
                sa.schema.CreateTable(
                    table, include_foreign_key_constraints=constraints
                )
            )
        )
        if include_indexes:
            for index in sorted(table.indexes, key=lambda index: index.name or ""):
                statements.append(render(sa.schema.CreateIndex(index)))

    return statements


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    try:
        engine = sa.create_engine(args.url)
    except ImportError:
        raise SystemExit(
            "postgres-inspect: database driver unavailable; check the installed driver"
        ) from None
    except (sa.exc.SQLAlchemyError, ValueError) as exc:
        raise SystemExit(
            f"postgres-inspect: cannot initialize database engine ({type(exc).__name__}); "
            "check the database URL"
        ) from None

    # A schema on MetaData would also apply to foreign keys that target the
    # connection's default schema.
    metadata = sa.MetaData()
    try:
        metadata.reflect(bind=engine, schema=args.schema)
        _resolve_inheritance(metadata, engine)
    except sa.exc.SQLAlchemyError as exc:
        # Driver errors can contain connection details, so do not echo them.
        raise SystemExit(
            f"postgres-inspect: cannot reflect database ({type(exc).__name__}); "
            "check connectivity, schema, and permissions"
        ) from None
    finally:
        engine.dispose()

    try:
        statements = _render_schema(
            metadata,
            include=args.include,
            exclude=args.exclude,
            include_indexes=args.include_indexes,
        )
    except sa.exc.SQLAlchemyError as exc:
        raise SystemExit(
            f"postgres-inspect: cannot compile schema DDL ({type(exc).__name__})"
        ) from None

    if statements:
        print("\n\n".join(statements))


if __name__ == "__main__":
    main()
