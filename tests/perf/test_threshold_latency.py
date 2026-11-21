"""M8-T07 (perf): manual threshold moves are fast once the curve is cached (REQ-15-01)."""

from __future__ import annotations

import statistics
import time

import pytest
from fastapi.testclient import TestClient

from ecw.synth import generate
from ecw.synth.export import csv_bytes


@pytest.mark.perf
@pytest.mark.parametrize(("n", "budget_ms"), [(10_000, 10.0), (100_000, 30.0)])
def test_manual_move_latency(client: TestClient, n: int, budget_ms: float) -> None:
    data = csv_bytes(generate("D02", n=n, seed=1))
    r = client.post(
        "/api/dataset",
        params={"name": "d.csv"},
        content=data,
        headers={"content-type": "application/octet-stream"},
    )
    assert r.status_code == 200
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    client.post("/api/threshold", json={"feature": f, "criterion": "youden"})  # warm cache
    times = []
    for k in range(200):
        t0 = time.perf_counter()
        r = client.post(
            "/api/threshold",
            json={
                "feature": f,
                "criterion": "manual",
                "index": 10 + (k * 37) % 500,
                "commit": False,
            },
        )
        times.append((time.perf_counter() - t0) * 1000)
        assert r.status_code == 200
    assert statistics.median(times) <= budget_ms, statistics.median(times)
