<p align="center"><img src="docs/assets/banner.png" alt="postgres-inspect: Inspect PostgreSQL databases and generate readable DDL statements" width="880"></p>
<p align="center"><strong>Inspect PostgreSQL databases and generate readable DDL statements</strong></p>
<p align="center"><a href="LICENSE"><img src="https://img.shields.io/github/license/conao3/python-postgres-inspect" alt="License"></a> <a href="https://github.com/conao3/python-postgres-inspect/stargazers"><img src="https://img.shields.io/github/stars/conao3/python-postgres-inspect?style=flat" alt="GitHub stars"></a></p>
<p align="center"><a href="#installation">Installation</a> | <a href="#quick-start">Quick Start</a> | <a href="#options">Options</a> | <a href="#license">License</a></p>
<h1>postgres-inspect</h1>

A lightweight command-line tool for inspecting PostgreSQL databases and generating DDL (Data Definition Language) statements.

## Features

- Extracts schema definitions from PostgreSQL databases
- Generates clean, readable DDL output
- Filters output by schema and table name
- Optionally includes standalone indexes
- Emits foreign keys that form a cycle after creating their tables

## Installation

```bash
poetry install
```

## Quick Start

```bash
poetry run postgres-inspect --url postgresql+psycopg://postgres@localhost:5432/mydb
```

For a sample database to experiment with, check out [docker-postgres-dvdrental](https://github.com/conao3-playground/docker-postgres-dvdrental).

## Options

### `--url <URL>`

**Required.** Database connection URL in the format:

```
postgresql://{username}:{password}@{host}:{port}/{database}
```

### `--schema <SCHEMA>`

Target schema name. If omitted, SQLAlchemy uses the connection's default schema
(usually `public` on PostgreSQL).

### `--include <PATTERN>`

Emit only tables whose names match a regex (uses `re.search`). Patterns match the
unqualified table name. For example, `--include '^sales_'` selects tables that start
with `sales_`.

### `--exclude <PATTERN>`

Exclude tables matching a regex pattern (uses `re.search` on the unqualified
table name). Exclusion wins if a table matches both patterns.

For example, to exclude date-partitioned tables like `user_20231127` or `store_20231127`:

```bash
--exclude '_[0-9]+$'
```

Note: Use single quotes to prevent shell glob expansion.

### `--include-indexes`

Emit standalone indexes after their owning tables, including unique and partial
indexes that SQLAlchemy reflects. Indexes that back primary key or unique
constraints are represented by the constraints themselves. Without this flag,
standalone indexes are not printed.

## Output scope

This is a table DDL inspector, not a complete backup. It does not emit data,
schema creation, standalone type definitions, views, triggers, or grants.
SQLAlchemy may reflect additional tables referenced by foreign keys. The
include and exclude patterns filter the emitted tables, not which tables are
reflected. If a foreign key references a filtered-out table, that table must
already exist when replaying the output. Review dependencies before applying
any generated DDL.

## Sample Output

See the [sample DDL output](https://github.com/conao3/python-postgres-inspect/blob/master/sample/dvdrental/ddl.sql) generated from the dvdrental database.

## Working with Redshift

Older Redshift dialects may require SQLAlchemy 1.x. If your dialect requires it,
install the matching dialect and use a compatible SQLAlchemy version:

```bash
poetry add 'sqlalchemy@^1'
```

See [amundsen-io/amundsen#2105](https://github.com/amundsen-io/amundsen/issues/2105) for details.

## Tests

After installing the project dependencies, run the tests without a database:

```bash
poetry run python -m unittest discover -s tests -v
```

The tests mock engine creation and reflection and compile synthetic PostgreSQL
metadata locally.

## License

Apache-2.0
