import argparse
import re

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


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

    dialect = postgresql.dialect()

    def render(ddl: sa.schema.ExecutableDDLElement) -> str:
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
    except sa.exc.SQLAlchemyError as exc:
        raise SystemExit(
            f"postgres-inspect: cannot initialize database engine ({type(exc).__name__}); "
            "check the database URL"
        ) from None

    metadata = sa.MetaData(schema=args.schema)
    try:
        metadata.reflect(bind=engine)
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
