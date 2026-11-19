# ECW — Progress

One section per milestone: what was built, test counts, coverage, deviations, open issues, and the verification output.

## M0 — Scaffold, tooling, offline harness (2026-11-20)

**Built.** Python package `ecw` (`core`, `synth`, `api`, `report`) with `ecw --version`; uv-managed Python 3.11 environment; ruff, mypy strict, pre-commit; nox sessions mirroring every §14.1 level; GitHub Actions workflows (commit, merge, nightly; Linux and Windows) that call only nox; import-boundary tests; a process-wide network guard active for every test; purpose-keyed seed derivation (`ecw.core.rng`); a traceability checker that derives row status from the plan; React 18 + TypeScript strict frontend scaffold built by Vite into `ecw/api/static`, with the Inter font bundled locally and a check that the bundle contains no external URL.

**Tests.** 103 Python tests pass, 1 skipped (`sendmsg` does not exist on Windows); 1 Vitest test; 11 static-asset checks after the build. Engine coverage: line 100%, branch 100% (18 statements in `ecw.core`). Traceability: 376 rows, 0 problems; 3 rows passing, 15 in progress.

**Hand check (M0-T02).** A scratch module with an untyped function made `mypy` fail with `no-untyped-def`; the module was removed.

**Independent review.** One reviewer subagent (did not write the code) found 1 critical, 4 important and 7 minor issues. Fixed, each with a test seen failing first:
- Network guard bypasses on Windows: asyncio's Proactor connects and sends datagrams without raising audit events, and `gethostbyname`, `gethostbyaddr`, `getnameinfo` and `sendmsg` were not hooked. The guard now hooks those events and wraps the Proactor's `connect` and `sendto`.
- A blocked attempt that a library swallowed did not fail the test. An autouse fixture now fails any test that records an attempt, unless it is marked `netguard_probe`.
- The static-asset allowlist matched prefixes (it would have let `github.com` update checks and the Inter CDN through) and missed `ws://`, `wss://` and `//host` references. It now allows six exact strings.
- Workflows ran `playwright install` with Playwright not installed. The step is removed until M9-T01, and a test checks every `uv run <tool>` against `uv.lock`.
- The checker did not flag rows whose status disagreed with the plan; the coverage gate read "nothing measured" as 100%; the `security` session reported success with no end-to-end capture. All three fixed.

**Deviations.** See DECISIONS.md "Implementation rulings" (M0 rows).

**Open issues (deferred minors).**
- `child_seed` truncates seeds ≥ 2^64.
- ESLint bans only the bare `fetch` global; `window.fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource` and `sendBeacon` are to be banned with the API client in M9-T02.
- Some guard tests are weak (the idempotence test checks the module's own counter; subprocess tests run without the guard).
- `socket.bind` is not hooked.
- CI workflows are unverified on GitHub until a remote exists, and Actions are pinned by tag, not SHA.
- `npm audit`: a moderate `minimatch` advisory in lint-only tooling.

**Verification output.**

```
$ uv run nox -s lint types fast frontend security
All checks passed!
103 passed, 1 skipped in 4.49s
ecw.core coverage: line 100.0% (min 90%), branch 100.0% (min 80%)
 Test Files  1 passed (1)
      Tests  1 passed (1)
11 passed in 0.07s
nox > * lint: success
nox > * types: success
nox > * fast: success, took 7 seconds
nox > * frontend: success, took 37 seconds
nox > * security: skipped (end-to-end network capture not implemented yet (M12-T06))
$ uv run python -m scripts.check_traceability
traceability: 376 rows, 0 problems
```
