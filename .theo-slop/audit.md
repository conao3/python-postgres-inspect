# Stage 1 audit

The full package, CLI tests and sample SQL are covered in audit.json.
All 19 tests exercise observable results or interactions. Ten fresh processes
pass all 190 executions. No test or code deletion is proposed.

## F1. Inherited tables can resolve the wrong parent on replay

In src/postgres_inspect/__main__.py lines 104-112, CreateTable uses the
unqualified parent name supplied by PostgreSQL reflection. For two tables
in sales, the renderer emits CREATE TABLE sales.z_parent first, followed by
CREATE TABLE sales.a_child with INHERITS (z_parent). With only public on
search_path, PostgreSQL looks there for z_parent. Ordering alone cannot
identify the parent. Verification should cover a same-named public table
and a parent in a different schema. The child schema alone cannot determine
the parent schema. This is a compiler-output check without a live server.

## F2. A single string parent loses its ordering dependency

In src/postgres_inspect/__main__.py lines 60-67, the loop processes each
character of a string. SQLAlchemy accepts a scalar parent for CreateTable.
The renderer puts a_child before z_parent even though it emits INHERITS
(z_parent). This affects direct helper inputs. The locked PostgreSQL
dialect reflects parent names as tuples, as in the existing inheritance test.

Both probes use the following fixture with (schema, parents) set to
("sales", ("z_parent",)) for F1 and (None, "z_parent") for F2.

```python
import sqlalchemy as sa
from postgres_inspect.__main__ import _render_schema

m = sa.MetaData()
sa.Table("a_child", m, sa.Column("id", sa.Integer),
         schema=schema, postgresql_inherits=parents)
sa.Table("z_parent", m, sa.Column("id", sa.Integer), schema=schema)
print(_render_schema(m, include=None, exclude=None, include_indexes=False))
```

## Other checks

No redundant wrappers, code-restating comments, dead paths, duplicated
logic or fixed sleeps found. The test invocation helper captures stdout
and supplies the offline URL. The compiler override preserves literal SQL.
Regex validation catches errors before engine creation while rendering uses
compiled searches and preserves the public string arguments. Empty exclusion
has an explicit compatibility test.
