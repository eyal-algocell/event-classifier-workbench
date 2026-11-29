"""Write the session fixture for a schema version (M12-T08, REQ-15-16).

Builds a session through the API on a fresh ECW_HOME (D07: a committed target-FPR
threshold, a confirmed split, a logistic regression, one Test evaluation), copies its
folder to ``tests/fixtures/sessions/v<schema>/`` and records what the build gave in
``expected.json``. Later builds must open the fixture and give the same results (within
1e-9, the cross-platform bound of REQ-15-11).

    uv run python scripts/make_session_fixture.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "sessions"


def results(c: Any) -> dict[str, Any]:
    """What a session gives: the numbers compared after a later build opens it."""
    feature = c.get("/api/ranking").json()["rows"][0]["feature"]
    op = c.get("/api/operating-point", params={"feature": feature}).json()
    models = c.get("/api/models").json()
    log = c.get("/api/test-log").json()["entries"]
    return {
        "feature": feature,
        "ranking": [
            {k: r[k] for k in ("feature", "auc_corrected", "ks")}
            for r in c.get("/api/ranking").json()["rows"]
        ],  # fmt: skip
        "operating_point": {
            "criterion": op["criterion"],
            "threshold": op["threshold"],
            "counts": op["confusion"]["counts"],
            "validation": {m["key"]: m["value"] for m in op["parts"]["Validation"]},
        },
        "models": [
            {
                "intercept": m["intercept"],
                "threshold": m["threshold"],
                "coef": [t["coef"] for t in m["terms"]],
                "validation": m["validation"]["confusion"]["counts"],
            }
            for m in models["models"]
        ],  # fmt: skip
        "verdict": models["comparison"]["verdict"],
        "test_log": [
            {
                "config_name": e["config_name"],
                "split_version": e["split_version"],
                "counts": e["results"]["confusion"]["counts"],
            }
            for e in log
        ],  # fmt: skip
    }


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from fastapi.testclient import TestClient

    from ecw.api.app import create_app
    from ecw.api.migrations import CURRENT_SCHEMA

    out = FIXTURES / f"v{CURRENT_SCHEMA}"
    if out.exists() and "--force" not in sys.argv[1:]:
        # the fixture freezes an earlier build's results: rewriting it from the current
        # code would make the migration test compare the code with itself
        print(f"{out} exists; it guards results of an earlier build. Use --force to replace.")
        return 1
    with tempfile.TemporaryDirectory() as home:
        os.environ["ECW_HOME"] = home
        with TestClient(
            create_app(), base_url="http://127.0.0.1:8765", client=("127.0.0.1", 1)
        ) as c:

            def rev() -> int:
                return int(c.get("/api/session").json()["revision"])

            def ok(r: Any) -> Any:
                assert r.status_code == 200, r.text
                return r.json()

            sid = ok(c.post("/api/dataset/synthetic", json={"id": "D07"}))["session_id"]
            feature = ok(c.get("/api/ranking"))["rows"][0]["feature"]
            ok(c.post("/api/split", json={"mode": "stratified", "confirm": True,
                                          "revision": rev()}))  # fmt: skip
            ok(c.post("/api/threshold", json={"feature": feature, "criterion": "target_fpr",
                                              "params": {"alpha": 0.1}, "commit": True,
                                              "revision": rev()}))  # fmt: skip
            names = [r["feature"] for r in ok(c.get("/api/ranking"))["rows"]]
            ok(c.post("/api/model/fit", json={"family": "logistic", "features": names,
                                              "revision": rev()}))  # fmt: skip
            ok(c.post("/api/model/evaluate", json={"config_name": "fixture",
                                                   "target": {"model": "m1"},
                                                   "revision": rev()}))  # fmt: skip
            ok(c.post("/api/session/save"))
            expected = results(c)
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(
            Path(home) / "sessions" / sid, out / sid, ignore=shutil.ignore_patterns("*.bak")
        )
        (out / "expected.json").write_text(
            json.dumps({"session_id": sid, "results": expected}, indent=1, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
