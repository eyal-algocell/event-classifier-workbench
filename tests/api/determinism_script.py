"""Scripted D17 analysis for the determinism test: run as
``python -m tests.api.determinism_script <ecw_home> <out.json>`` in a fresh process."""

from __future__ import annotations

import json
import os
import sys
from typing import Any

from fastapi.testclient import TestClient


def strip_timestamps(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: strip_timestamps(x) for k, x in v.items() if k != "timestamp"}
    if isinstance(v, list):
        return [strip_timestamps(x) for x in v]
    return v


def run() -> dict[str, Any]:
    from ecw.api.app import create_app

    out: dict[str, Any] = {}
    with TestClient(create_app(), base_url="http://127.0.0.1:8765", client=("127.0.0.1", 1)) as c:

        def rev() -> int:
            return int(c.get("/api/session").json()["revision"])

        def rec(name: str, r: Any) -> Any:
            assert r.status_code < 400, (name, r.status_code, r.text)
            ctype = r.headers.get("content-type", "")
            out[name] = strip_timestamps(r.json()) if "json" in ctype else r.text
            return out[name]

        rec("dataset", c.post("/api/dataset/synthetic", json={"id": "D17"}))
        rec("profile", c.get("/api/profile"))
        rec("correlation", c.get("/api/profile/correlation"))
        ranking = rec("ranking", c.get("/api/ranking", params={"pairwise": 5}))
        feats = [r["feature"] for r in ranking["rows"] if not r["excluded"]]
        rec("distribution", c.get(f"/api/profile/feature/{feats[0]}"))
        rec("roc", c.post("/api/roc", json={"feature": feats[0]}))
        rec(
            "threshold",
            c.post(
                "/api/threshold",
                json={
                    "feature": feats[0],
                    "criterion": "youden",
                    "commit": True,
                    "revision": rev(),
                },
            ),
        )
        rec(
            "split",
            c.post(
                "/api/split",
                json={
                    "mode": "stratified",
                    "confirm": True,
                    "revision": rev(),
                    "feature": feats[0],
                },
            ),
        )
        rec("uncertainty", c.post("/api/uncertainty", json={"target": {"feature": feats[0]}}))
        rec(
            "fit",
            c.post(
                "/api/model/fit",
                json={
                    "family": "logistic",
                    "features": feats[:4],
                    "settings": {"C": 1.0},
                    "revision": rev(),
                },
            ),
        )
        rec(
            "tree",
            c.post(
                "/api/model/fit",
                json={
                    "family": "tree",
                    "features": feats[:4],
                    "settings": {"depth": 2},
                    "revision": rev(),
                },
            ),
        )
        rec("models", c.get("/api/models"))
        rec(
            "evaluate",
            c.post(
                "/api/model/evaluate",
                json={"config_name": "lr4", "target": {"model": "m1"}, "revision": rev()},
            ),
        )
        rec("test_log", c.get("/api/test-log"))
        rec(
            "errors",
            c.get(
                "/api/errors",
                params={"target": "model:m1", "part": "validation", "tab": "fp", "limit": 50},
            ),
        )
        rec(
            "errors_csv",
            c.get("/api/errors.csv", params={"target": "model:m1", "part": "validation"}),
        )
        rec("slices", c.get("/api/slices", params={"target": "model:m1", "feature": feats[1]}))
        rec(
            "two_feature",
            c.get("/api/two-feature", params={"model": "m1", "x": feats[0], "y": feats[1]}),
        )
        rec("export_json", c.get("/api/model/m1/export"))
        rec("export_python", c.get("/api/model/m1/export", params={"format": "python"}))
        rec("explain", c.get("/api/explain/mcc", params={"target": f"feature:{feats[0]}"}))
        rec("session", c.get("/api/session"))
    return out


if __name__ == "__main__":
    os.environ["ECW_HOME"] = sys.argv[1]
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(run(), f, sort_keys=True)
