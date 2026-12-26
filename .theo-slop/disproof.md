# Stage 2 independent review

Reviewed all six audit files at `c74fb9f9eb5c2940c6df0d6da55fcdafc390a7ab`.
Two of four candidates survived, including one of the two audit.json findings.
The other two were disproved for action in this stage. No vetoes.

## F1 survived | Parent identity is lost on replay

On a temporary PostgreSQL 16.2 cluster, create sales.z_parent(id integer)
and sales.a_child() INHERITS (sales.z_parent). Run main with --schema sales.
The parent appears first, but the child ends in `INHERITS (z_parent)`.
Drop the two fixture tables and replay stdout with search_path set to public.

* With no public.z_parent, PostgreSQL reported relation "z_parent" does not exist.
* After creating public.z_parent(id integer), replay succeeded. For sales.a_child,
  pg_inherits.inhparent equaled the OID of public.z_parent.

The README limits backup scope, yet both original tables were selected and
the replay changed their relationship. SQLAlchemy 2.1.10 base.py:4231-4248
collects only relname. Its DDL compiler quotes each name as one identifier
(lines 3020-3026). The ordering helper cannot recover a namespace. Preserve
the actual catalog parent identity and order, including cross-schema and
filtered parents. Guessing the child's schema or quoting a dotted name as
one identifier would also give incorrect SQL.

## F2 disproved | Scalar input has no demonstrated CLI path

Injecting a string into mocked reflection put a_child first because
__main__.py:60-67 iterates characters. The tuple control put z_parent first.
Live reflection of the single parent returned `('z_parent',)`, consistent
with base.py:4322. main creates fresh metadata and calls reflect. Only
_render_schema calls the private dependency helper. The inheritance test
uses a tuple and checks that a filtered parent remains in the clause.
SQLAlchemy accepts scalar declarations, but this CLI accepts no user
metadata. Leave that synthetic edge case alone.

## 10WH1 survived | Index selected tables by name

Repeated the 10wh.md prototype on CPython 3.12.14 and SQLAlchemy 2.1.10
with fresh metadata for each render, alternating original-first and
indexed-first across ten pairs. All statement lists matched. The geometric
mean was 2.734x and the lower endpoint of the two-sided 95% paired log
ratio t interval was 2.233x. Raw nanoseconds are in disproof.json.

This measures sorting, dependency construction and compilation for one
parent and 2,000 direct children. It excludes reflection and printing.
No speedup is established for typical schemas or the sample, which has
no INHERITS clauses. Index only selected tables, retain all same-name
candidates, exclude the child by identity and require exactly one remaining
match. This preserves the scan's ambiguity rule. It cannot resolve F1.

## CI1 disproved | Insufficient evidence for caching

ci.yml runs one install, test invocation and build on Python 3.14. The
single cold and three retained Python 3.12 installs omit cache restore
and save costs. They cannot establish a repeatable net runner saving.
Both action tags match actions.lock. WORKFLOW_ACTIONS_LOCK_NEEDED: no

## Compatibility checks

All 19 offline tests passed with unittest discovery. The empty package
initializer, parse_args and main signatures, console and module entry
points, flags, regex behavior, output ordering and exit handling remain
unchanged. No deletion candidates or victim sleeps were found. Preserve
the job timeout and cancellation behavior. No source, test or CI changes.
