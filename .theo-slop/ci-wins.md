# CI execution time

One opportunity in .github/workflows/ci.yml is to restore the Poetry
environment before the dependency install. Key it by runner OS and
architecture, exact Python version, Poetry version and poetry.lock hash.
Keep poetry install --no-interaction on hits to reconcile the project.

| Local install state | Wall seconds |
| --- | ---: |
| Empty Poetry cache and no project environment | 5.355231803 |
| Retained environment and cache, run 1 | 1.375259587 |
| Retained environment and cache, run 2 | 1.918312333 |
| Retained environment and cache, run 3 | 1.223092689 |

The difference from the warm median is 3.979972216 seconds per hit before
cache transfer. This single cold sample and three warm runs use Poetry
2.5.3 on Cloud Linux with Python 3.12.14. CI uses 3.14. Actual runner
savings depend on restore and save costs. Queue time and Poetry installation
are excluded. Measure those costs on Actions before enabling caching.

The single check job has PR cancellation by ref and a 15-minute timeout.
It installs Poetry via pipx, runs the tests once and builds distributions
once. No forced source build, Nix, Cargo, single-job cap or duplicate build
appears. Both action references use release tags matching actions.lock.

WORKFLOW_ACTIONS_LOCK_NEEDED: no
