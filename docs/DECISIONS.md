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
| M0 | `[tool.uv] link-mode = "copy"`: on this machine hardlinks between the uv cache and the repo fail and leave half-installed packages. | Slower installs |

## Tolerance calibrations

None yet (M4-T12, M6-T23).
