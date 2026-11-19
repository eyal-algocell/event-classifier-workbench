# ECW — Decisions

Decisions on ambiguous spec points are N01–N57 in [SPEC_NOTES.md](SPEC_NOTES.md); they were approved with the plan on 2026-11-20 and are not repeated here. This file records everything decided since: dependencies, implementation rulings and tolerance calibrations.

## Dependencies

Each dependency is pinned exactly in `pyproject.toml` / `frontend/package.json` and locked in `uv.lock` / `package-lock.json`. Add one only when a task needs it.

### Runtime (Python)

| Package | Version | Added in | Why |
| --- | --- | --- | --- |
| numpy | 2.4.6 | M0-T06 | Arrays and the PCG64 generator behind every seeded operation |

### Development (Python)

| Package | Version | Added in | Why |
| --- | --- | --- | --- |
| pytest | 9.2.0 | M0-T01 | Test runner (spec §14.1) |
| pyyaml | 6.0.3 | M0-T01 | Read workflow YAML in tests; later `metrics.yaml` and tutorials move it to runtime |
| ruff | 0.17.6 | M0-T02 | Lint and format |
| mypy | 2.4.1 | M0-T02 | Strict typing (spec §15) |
| types-pyyaml | 6.0.12.20261113 | M0-T02 | Type stubs for PyYAML |
| nox | 2026.10.20 | M0-T02 | One local command per CI level; CI calls only nox sessions |
| pre-commit | 4.7.0 | M0-T02 | Run ruff, mypy and the traceability check before each commit |
| hypothesis | 6.170.16 | M0-T03 | Property-based tests (spec §14.3) |
| pytest-cov | 7.1.0 | M0-T03 | Coverage data for the engine gate |

### Frontend (npm, exact versions, resolved with `--before=2026-11-06`)

| Package | Version | Why |
| --- | --- | --- |
| react, react-dom | 18.3.1 | UI framework named in spec §3 (React 18 per plan) |
| @fontsource-variable/inter | 5.3.0 | The one sans-serif family, bundled locally (spec §10.3); OFL licence |
| typescript | 6.0.3 | TypeScript strict (spec §15) |
| vite, @vitejs/plugin-react | 6.4.5, 4.7.0 | Local bundler; builds into `ecw/api/static` |
| vitest, @testing-library/react, @testing-library/jest-dom | 4.1.12, 16.3.3, 6.9.1 | Component tests |
| jsdom | 25.x | Test DOM. 27.x needs Node ≥ 20.19 (`require(esm)`); the machine has Node 20.11 |
| eslint, @eslint/js, typescript-eslint, eslint-plugin-react-hooks, globals | 10.14.0, 10.0.1, 8.72.1, 7.1.1, 17.14.0 | Lint |
| @types/react, @types/react-dom, @types/node | 18.x, 18.x, 20.x | Type declarations |

## Implementation rulings

| Task | Ruling | Cost if wrong |
| --- | --- | --- |
| M0-T03 | Engine coverage gate is on from M0 instead of from M3-T22; it is vacuous until the engine has code and then catches untested code from the first commit. | None |
| M0-T03 | `scripts/coverage_gate.py` checks line ≥ 90% and branch ≥ 80% separately, because coverage.py's `fail_under` merges them into one number. | One small script |
| M0-T05 | `OutboundBlocked` subclasses `ConnectionRefusedError`, so libraries that catch connection errors fail closed instead of crashing. | None |
| M0-T06 | Seed derivation mixes the key count into the entropy, so `("ab",)` and `("a", "b")` are different streams; negative seeds raise. | None |
| M0-T07 | Milestone slow tests run as `nox -s slow -- <paths>` instead of one `slow_m<N>` session per milestone. | Rename only |
| M0-T07 | A suite session whose test directory does not exist yet reports *skipped*, not *success*, so an empty level stays visible. | None |
| M0-T07 | GitHub Actions are pinned by major tag, not commit SHA, and cannot run until a remote exists (N53). Pin by SHA when the remote is set up. | Supply-chain exposure on CI only |
| M0-T09 | `npm audit` reports a moderate ReDoS in `minimatch` via typescript-eslint 8.72.1. It is lint-time tooling, never bundled or run on user data; the fix needs typescript-eslint 8.73.0, published after the 2026-11-06 cut-off. Upgrade at the next dependency refresh. | Developer-machine DoS on crafted globs only |
| M0-T09 | ESLint forbids the global `fetch` in the frontend; all requests go through one same-origin client (added in M9-T02). | None |
| M0-T09 | Static-asset checks skip when the frontend is not built and fail when `ECW_REQUIRE_STATIC=1`; the `frontend` nox session builds and then runs them with that flag. | None |
| M0 review | `OutboundBlocked` stays a `ConnectionRefusedError` subclass; the autouse blocked-attempt check makes a swallowed attempt fail the test, which was the reviewer's condition for keeping it. | None |
| M0 review | On Windows the guard wraps `asyncio.windows_events.IocpProactor.connect` and `.sendto`, a private asyncio API, because the Proactor raises no audit events. A Python upgrade that renames them is caught by `test_asyncio_tcp_to_ip_literal_is_blocked`. | Guard patch breaks on a CPython upgrade (test fails loudly) |
| M0 | `[tool.uv] link-mode = "copy"`: on this machine hardlinks between the uv cache and the repo fail and leave half-installed packages. | Slower installs |

## Tolerance calibrations

None yet (M4-T12, M6-T23).
