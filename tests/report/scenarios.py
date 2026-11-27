"""Scripted analyses for the report tests, driven only through the public API.

`standard` is the plan's standard analysis (M10-T07): a 60/20/20 split, a target-FPR
threshold on the best feature, a logistic regression on the top features and one Test
evaluation. Each step can be left out to reach the report's other branches.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi.testclient import TestClient
from starlette.requests import Request


@dataclass(frozen=True)
class Analysis:
    dataset: str
    feature: str
    model: str | None
    evaluated: bool


def rev(client: TestClient) -> int:
    return int(client.get("/api/session").json()["revision"])


def ok(r: Any) -> dict[str, Any]:
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def standard(
    client: TestClient,
    dataset: str = "D17",
    *,
    split: bool = True,
    target_fpr: float = 0.01,
    n_model_features: int = 5,
    model: bool = True,
    evaluate: bool = True,
) -> Analysis:
    ok(client.post("/api/dataset/synthetic", json={"id": dataset}))
    if split:
        ok(
            client.post(
                "/api/split",
                json={
                    "mode": "stratified",
                    "proportions": [60, 20, 20],
                    "confirm": True,
                    "revision": rev(client),
                },
            )
        )
    ok(client.put("/api/settings", json={"target_fpr": target_fpr, "revision": rev(client)}))
    rows = ok(client.get("/api/ranking"))["rows"]
    usable = [r["feature"] for r in rows if not r.get("excluded")]
    feature = usable[0]
    ok(
        client.post(
            "/api/threshold",
            json={
                "feature": feature,
                "criterion": "target_fpr",
                "params": {"alpha": target_fpr},
                "commit": True,
                "revision": rev(client),
            },
        )
    )
    model_id = None
    if model and split and len(usable) >= 2:
        fit = ok(
            client.post(
                "/api/model/fit",
                json={
                    "family": "logistic",
                    "features": usable[: max(2, min(n_model_features, len(usable)))],
                    "settings": {"C": 1.0},
                    "revision": rev(client),
                },
            )
        )
        model_id = str(fit["id"])
    evaluated = False
    if evaluate and split:
        target = {"model": model_id} if model_id else {"feature": feature}
        ok(
            client.post(
                "/api/model/evaluate",
                json={"config_name": "standard", "target": target, "revision": rev(client)},
            )
        )
        evaluated = True
    return Analysis(dataset, feature, model_id, evaluated)


def request_for(client: TestClient) -> Request:
    """A request bound to the test app, as the report route receives one."""
    return Request({"type": "http", "app": client.app, "method": "GET", "path": "/", "headers": []})
