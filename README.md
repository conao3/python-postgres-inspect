<p align="center"><img src="docs/assets/banner.png" alt="postgres-inspect: Inspect PostgreSQL databases and generate readable DDL statements" width="880"></p>
<p align="center"><strong>Inspect PostgreSQL databases and generate readable DDL statements</strong></p>
<p align="center"><a href="LICENSE"><img src="https://img.shields.io/github/license/conao3/python-postgres-inspect" alt="License"></a> <a href="https://github.com/conao3/python-postgres-inspect/stargazers"><img src="https://img.shields.io/github/stars/conao3/python-postgres-inspect?style=flat" alt="GitHub stars"></a></p>
<p align="center"><a href="#installation">Installation</a> | <a href="#quick-start">Quick Start</a> | <a href="#options">Options</a> | <a href="#license">License</a></p>
<h1>postgres-inspect</h1>

A lightweight command-line tool for inspecting PostgreSQL databases and generating DDL (Data Definition Language) statements.

## Features

- Extracts schema definitions from PostgreSQL databases
- Generates clean, readable DDL output
- Supports schema filtering and table exclusion patterns
- Works with PostgreSQL and Redshift

## Installation

```bash
poetry install
```

## Quick Start

```bash
poetry run postgres-inspect --url postgresql://postgres:postgres@localhost:5432/mydb
```

For a sample database to experiment with, check out [docker-postgres-dvdrental](https://github.com/conao3-playground/docker-postgres-dvdrental).

## Options

### `--url <URL>`

**Required.** Database connection URL in the format:

```
postgresql://{username}:{password}@{host}:{port}/{database}
```

### `--schema <SCHEMA>`

Target schema name. Defaults to `public`.

### `--exclude <PATTERN>`

Exclude tables matching a regex pattern (uses `re.search`).

For example, to exclude date-partitioned tables like `user_20231127` or `store_20231127`:

```bash
--exclude '_[0-9]+$'
```

Note: Use single quotes to prevent shell glob expansion.

## Sample Output

See the [sample DDL output](https://github.com/conao3/python-postgres-inspect/blob/master/sample/dvdrental/ddl.sql) generated from the dvdrental database.

## Working with Redshift

For Redshift compatibility, downgrade SQLAlchemy to version 1.x:

```bash
poetry add 'sqlalchemy@^1'
```

See [amundsen-io/amundsen#2105](https://github.com/amundsen-io/amundsen/issues/2105) for details.

## License

Apache-2.0
