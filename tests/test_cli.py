import contextlib
import io
import unittest
from unittest.mock import patch

import sqlalchemy as sa

from postgres_inspect import __main__ as cli

# These URLs are passed only to a mocked engine factory.
OFFLINE_URL = "postgresql://fixture.invalid/catalog"


class InspectCliTests(unittest.TestCase):
    def setUp(self):
        engine_mock = patch.object(cli.sa, "create_engine")
        self.create_engine = engine_mock.start()
        self.addCleanup(engine_mock.stop)
        self.engine = self.create_engine.return_value

        def reflect(metadata, *, bind, schema=None):
            self.assertIs(bind, self.engine)
            self.assertEqual(schema, self.expected_schema)
            self.populate(metadata)

        reflect_mock = patch.object(cli.sa.MetaData, "reflect", autospec=True)
        self.reflect = reflect_mock.start()
        self.reflect.side_effect = reflect
        self.addCleanup(reflect_mock.stop)
        self.populate = lambda metadata: None
        self.expected_schema = None

    def invoke(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            cli.main(["--url", OFFLINE_URL, *args])
        return output.getvalue()

    def test_help_does_not_create_engine(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as error:
            cli.main(["--help"])
        self.assertEqual(error.exception.code, 0)
        self.assertIn("--include-indexes", output.getvalue())
        self.create_engine.assert_not_called()

    def test_url_is_required(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit) as error:
            cli.main([])
        self.assertEqual(error.exception.code, 2)
        self.assertIn("--url", errors.getvalue())
        self.create_engine.assert_not_called()

    def test_invalid_regex_fails_before_database_access(self):
        for option, pattern in (("--include", "["), ("--exclude", "a{999999999999}")):
            with self.subTest(option=option, pattern=pattern):
                errors = io.StringIO()
                with (
                    contextlib.redirect_stderr(errors),
                    self.assertRaises(SystemExit) as error,
                ):
                    self.invoke(option, pattern)
                self.assertEqual(error.exception.code, 2)
                self.assertIn(option, errors.getvalue())
                self.assertIn("invalid regular expression", errors.getvalue())
        self.create_engine.assert_not_called()
        self.reflect.assert_not_called()

    def test_default_output_orders_dependencies_and_omits_standalone_indexes(self):
        def populate(metadata):
            sa.Table(
                "a_child",
                metadata,
                sa.Column("parent_id", sa.ForeignKey("z_parent.id")),
            )
            parent = sa.Table(
                "z_parent",
                metadata,
                sa.Column("id", sa.Integer, primary_key=True),
                sa.Column("name", sa.Text, unique=True),
            )
            sa.Index("name_idx", parent.c.name)

        self.populate = populate
        ddl = self.invoke()
        self.assertLess(
            ddl.index("CREATE TABLE z_parent"), ddl.index("CREATE TABLE a_child")
        )
        self.assertIn("FOREIGN KEY(parent_id) REFERENCES z_parent (id)", ddl)
        self.assertIn("UNIQUE (name)", ddl)
        self.assertNotIn("CREATE INDEX", ddl)
        self.assertNotIn("ALTER TABLE", ddl)
        self.assertTrue(ddl.endswith(");\n"))
        self.create_engine.assert_called_once_with(OFFLINE_URL)
        self.engine.dispose.assert_called_once_with()

    def test_schema_filters_and_index_output(self):
        def populate(metadata):
            for name in ("sales", "north_sales", "old_sales", "inventory"):
                table = sa.Table(
                    name,
                    metadata,
                    sa.Column("name", sa.Text),
                    schema=self.expected_schema,
                )
                sa.Index(f"{name}_z", table.c.name)
                sa.Index(
                    f"{name}_a",
                    table.c.name,
                    unique=True,
                    postgresql_where=table.c.name.is_not(None),
                )
                sa.Index(
                    "Capital Index" if name == "sales" else f"{name}_b", table.c.name
                )

        self.populate = populate
        self.expected_schema = "Sales Data"
        ddl = self.invoke(
            "--schema",
            self.expected_schema,
            "--include",
            "sales$",
            "--exclude",
            "^old_",
            "--include-indexes",
        )
        self.assertIn('CREATE TABLE "Sales Data".sales', ddl)
        self.assertIn('CREATE TABLE "Sales Data".north_sales', ddl)
        self.assertIn('CREATE INDEX "Capital Index" ON "Sales Data".sales (name);', ddl)
        self.assertIn(
            'CREATE UNIQUE INDEX sales_a ON "Sales Data".sales (name) '
            "WHERE name IS NOT NULL;",
            ddl,
        )
        self.assertLess(
            ddl.index('CREATE TABLE "Sales Data".sales'),
            ddl.index('CREATE INDEX "Capital Index"'),
        )
        self.assertLess(ddl.index("sales_a ON"), ddl.index("sales_z ON"))
        self.assertNotIn("old_sales", ddl)
        self.assertNotIn("inventory", ddl)

    def test_excluded_foreign_key_target_is_not_emitted(self):
        def populate(metadata):
            sa.Table("parent", metadata, sa.Column("id", sa.Integer, primary_key=True))
            sa.Table(
                "child",
                metadata,
                sa.Column("parent_id", sa.ForeignKey("parent.id")),
            )

        self.populate = populate
        ddl = self.invoke("--exclude", "aren")
        self.assertNotIn("CREATE TABLE parent", ddl)
        self.assertIn("REFERENCES parent (id)", ddl)

    def test_empty_exclusion_preserves_existing_behavior(self):
        self.populate = lambda metadata: sa.Table(
            "items", metadata, sa.Column("id", sa.Integer)
        )
        self.assertIn("CREATE TABLE items", self.invoke("--exclude", ""))

    def test_no_matching_tables_means_no_stdout(self):
        self.populate = lambda metadata: sa.Table(
            "items", metadata, sa.Column("id", sa.Integer)
        )
        self.assertEqual(self.invoke("--include", "invoices"), "")
        self.engine.dispose.assert_called_once_with()

    def test_cyclic_foreign_keys_are_emitted_after_tables_and_indexes(self):
        def populate(metadata):
            first = sa.Table(
                "first",
                metadata,
                sa.Column("id", sa.Integer, primary_key=True),
                sa.Column(
                    "second_id", sa.ForeignKey("second.id", name="first_to_second")
                ),
            )
            sa.Table(
                "second",
                metadata,
                sa.Column("id", sa.Integer, primary_key=True),
                sa.Column(
                    "first_id", sa.ForeignKey("first.id", name="second_to_first")
                ),
            )
            sa.Index("first_second_id_idx", first.c.second_id)

        self.populate = populate
        ddl = self.invoke("--include-indexes")
        table_statements, alter_statements = ddl.split("ALTER TABLE", 1)
        self.assertIn("CREATE TABLE first", table_statements)
        self.assertIn("CREATE TABLE second", table_statements)
        self.assertIn("CREATE INDEX first_second_id_idx", table_statements)
        self.assertNotIn("FOREIGN KEY", table_statements)
        self.assertIn(
            "first ADD CONSTRAINT first_to_second FOREIGN KEY(second_id) "
            "REFERENCES second (id);",
            alter_statements,
        )
        self.assertIn(
            "ALTER TABLE second ADD CONSTRAINT second_to_first FOREIGN KEY(first_id) "
            "REFERENCES first (id);",
            alter_statements,
        )

    def test_self_referential_key_stays_inline(self):
        self.populate = lambda metadata: sa.Table(
            "nodes",
            metadata,
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("parent_id", sa.ForeignKey("nodes.id")),
        )
        ddl = self.invoke()
        self.assertIn("FOREIGN KEY(parent_id) REFERENCES nodes (id)", ddl)
        self.assertNotIn("ALTER TABLE", ddl)

    def test_multiline_default_preserves_literal_whitespace(self):
        self.populate = lambda metadata: sa.Table(
            "notes",
            metadata,
            sa.Column(
                "body", sa.Text, server_default=sa.text("'line one  \nline two'")
            ),
        )
        self.assertIn("DEFAULT 'line one  \nline two'", self.invoke())

    def test_reflected_sql_text_is_emitted_verbatim(self):
        # PostgreSQL returns these expressions as SQL source, so percent signs,
        # colons, and backslashes have no driver or bind parameter meaning.
        literal = r"'50% :name \:tag %(x)s'::text"

        def populate(metadata):
            table = sa.Table(
                "rules",
                metadata,
                sa.Column("id", sa.Integer),
                sa.Column("body", sa.Text, server_default=sa.text(literal)),
                sa.Column(
                    "copy", sa.Text, sa.Computed(sa.text(f"(body || {literal})"))
                ),
                sa.CheckConstraint(sa.text("(id % 2) = 0"), name="even%"),
                sa.CheckConstraint(sa.text(f"body <> {literal}"), name="body_check"),
            )
            sa.Index(
                "rules_idx",
                sa.text(f"(body || {literal})"),
                postgresql_where=sa.text(f"(body <> {literal})"),
                _table=table,
            )

        self.populate = populate
        ddl = self.invoke("--include-indexes")
        self.assertIn(f"body TEXT DEFAULT {literal}", ddl)
        self.assertIn(f"GENERATED ALWAYS AS ((body || {literal}))", ddl)
        self.assertIn('CONSTRAINT "even%" CHECK ((id % 2) = 0)', ddl)
        self.assertIn(f"CONSTRAINT body_check CHECK (body <> {literal})", ddl)
        self.assertIn(
            f"CREATE INDEX rules_idx ON rules ((body || {literal})) "
            f"WHERE (body <> {literal});",
            ddl,
        )

    def test_percent_signs_in_identifiers_are_not_doubled(self):
        self.populate = lambda metadata: sa.Table(
            "rate%", metadata, sa.Column("per%cent", sa.Integer)
        )
        ddl = self.invoke()
        self.assertIn('CREATE TABLE "rate%"', ddl)
        self.assertIn('"per%cent" INTEGER', ddl)

    def test_foreign_key_to_default_schema_keeps_its_target(self):
        def populate(metadata):
            for schema in (None, "app"):
                sa.Table(
                    "users",
                    metadata,
                    sa.Column("id", sa.Integer, primary_key=True),
                    schema=schema,
                )
            sa.Table(
                "orders",
                metadata,
                sa.Column("user_id", sa.ForeignKey("users.id")),
                sa.Column("app_user_id", sa.ForeignKey("app.users.id")),
                schema="app",
            )

        self.populate = populate
        self.expected_schema = "app"
        ddl = self.invoke("--schema", "app")
        self.assertIn("FOREIGN KEY(user_id) REFERENCES users (id)", ddl)
        self.assertIn("FOREIGN KEY(app_user_id) REFERENCES app.users (id)", ddl)

    def set_inheritance(self, *rows):
        connection = self.engine.connect.return_value.__enter__.return_value
        connection.execute.return_value = rows

    def test_inherited_tables_follow_their_parents(self):
        def populate(metadata):
            sa.Table(
                "a_child",
                metadata,
                sa.Column("id", sa.Integer),
                postgresql_inherits=("z_parent", "filtered_parent"),
            )
            for name in ("z_parent", "filtered_parent"):
                sa.Table(name, metadata, sa.Column("id", sa.Integer))

        self.populate = populate
        self.set_inheritance(
            ("s1", "a_child", True, "public", "z_parent", True),
            ("s1", "a_child", True, "public", "filtered_parent", True),
        )
        ddl = self.invoke("--exclude", "^filtered")
        self.assertLess(
            ddl.index("CREATE TABLE z_parent"), ddl.index("CREATE TABLE a_child")
        )
        self.assertRegex(ddl, r"INHERITS \( ?z_parent, filtered_parent ?\)")
        self.assertNotIn("CREATE TABLE filtered_parent", ddl)

    def test_inherited_parents_keep_their_schemas(self):
        def populate(metadata):
            sa.Table(
                "a_child",
                metadata,
                sa.Column("id", sa.Integer),
                schema="Sales",
                postgresql_inherits=("z_parent", "z_parent", "Rate%.x"),
            )
            sa.Table("z_parent", metadata, sa.Column("id", sa.Integer), schema="Sales")

        self.populate = populate
        self.expected_schema = "Sales"
        self.set_inheritance(
            ("other", "a_child", False, "other", "unrelated", False),
            ("Sales", "a_child", False, "public", "z_parent", True),
            ("Sales", "a_child", False, "Sales", "z_parent", False),
            ("Sales", "a_child", False, "other", "Rate%.x", False),
        )
        ddl = self.invoke("--schema", "Sales")
        self.assertLess(
            ddl.index('CREATE TABLE "Sales".z_parent'),
            ddl.index('CREATE TABLE "Sales".a_child'),
        )
        self.assertIn(
            'INHERITS (public.z_parent, "Sales".z_parent, other."Rate%.x")', ddl
        )

    def test_unqualified_child_names_parent_in_another_schema(self):
        self.populate = lambda metadata: sa.Table(
            "child",
            metadata,
            sa.Column("id", sa.Integer),
            postgresql_inherits=("parent",),
        )
        self.set_inheritance(("public", "child", True, "sales", "parent", False))
        self.assertIn("INHERITS (sales.parent)", self.invoke())

    def test_create_engine_errors_do_not_reveal_connection_details(self):
        for failure in (
            sa.exc.ArgumentError("private fixture details"),
            ModuleNotFoundError("private fixture details"),
            ValueError("private fixture details"),
        ):
            with (
                self.subTest(failure=type(failure)),
                self.assertRaises(SystemExit) as error,
            ):
                self.create_engine.side_effect = failure
                self.invoke()
            self.assertNotIn("private fixture details", str(error.exception))
            self.assertIn("postgres-inspect:", str(error.exception))
        self.reflect.assert_not_called()
        self.engine.dispose.assert_not_called()

    def test_reflection_failure_disposes_engine_and_hides_details(self):
        self.reflect.side_effect = sa.exc.OperationalError(
            None, None, RuntimeError("private fixture details")
        )
        with self.assertRaises(SystemExit) as error:
            self.invoke()
        self.assertIn(
            "cannot reflect database (OperationalError)", str(error.exception)
        )
        self.assertNotIn("private fixture details", str(error.exception))
        self.engine.dispose.assert_called_once_with()

    def test_no_partial_output_if_compilation_fails(self):
        def populate(metadata):
            sa.Table("a_valid", metadata, sa.Column("id", sa.Integer))
            sa.Table("z_invalid", metadata, sa.Column("id", sa.types.NullType))

        self.populate = populate
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as error:
            cli.main(["--url", OFFLINE_URL])
        self.assertIn("cannot compile schema DDL", str(error.exception))
        self.assertEqual(output.getvalue(), "")
        self.engine.dispose.assert_called_once_with()

    def test_parse_args_still_returns_regex_strings(self):
        args = cli.parse_args(["--url", OFFLINE_URL, "--exclude", "^old_"])
        self.assertEqual(args.exclude, "^old_")
        self.assertIsNone(args.schema)


if __name__ == "__main__":
    unittest.main()
