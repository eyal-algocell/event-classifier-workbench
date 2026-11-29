"""M12-T03: memory at 100,000 rows (REQ-15-08).

A real `ecw serve` subprocess runs the scripted analysis on D18 (100,000 rows): load,
profile, ranking, threshold, split, logistic regression, bootstrap B = 2,000 and the
report data. The resident memory of the server's whole process tree is sampled every
50 ms; its peak must stay at or under 2 GB.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psutil
import pytest

from ecw.synth.registry import generate
from tests.e2e.conftest import Server, start_server, stop_server

pytestmark = pytest.mark.perf

LIMIT = 2 * 1024**3  # 2 GB
INTERVAL = 0.05


class Peak:
    """Samples the RSS of a process and its children in a background thread."""

    def __init__(self, pid: int) -> None:
        self.root = psutil.Process(pid)
        self.peak = 0
        self.samples = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _rss(self) -> int:
        total = 0
        for p in [self.root, *self.root.children(recursive=True)]:
            try:
                total += p.memory_info().rss
            except psutil.NoSuchProcess:
                pass
        return total

    def _run(self) -> None:
        while not self._stop.is_set():
            self.peak = max(self.peak, self._rss())
            self.samples += 1
            time.sleep(INTERVAL)

    def __enter__(self) -> Peak:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=5)


@pytest.fixture()
def big_server(tmp_path: Path) -> Iterator[Server]:
    s = start_server(tmp_path / "ecw_home")
    try:
        yield s
    finally:
        stop_server(s)


def _ok(r: Any) -> Any:
    assert r.status_code in (200, 202), r.text
    return r.json()


def _task(s: Server, started: dict[str, Any]) -> dict[str, Any]:
    deadline = time.monotonic() + 600
    while True:
        t: dict[str, Any] = s.api.get(f"/api/tasks/{started['task_id']}").json()
        if t["status"] in ("done", "failed", "cancelled"):
            assert t["status"] == "done", t
            return t
        assert time.monotonic() < deadline, t
        time.sleep(0.2)


def test_peak_rss(big_server: Server) -> None:
    s = big_server
    data = generate("D18").frame.to_csv(index=False).encode("utf-8")
    with Peak(s.proc.pid) as peak:
        binary = {"content-type": "application/octet-stream"}
        d = _ok(s.api.post("/api/dataset", params={"name": "D18.csv"}, content=data,
                           headers=binary, timeout=600))  # fmt: skip
        assert d["dataset"]["rows"] == 100_000
        _ok(s.api.get("/api/profile", timeout=600))
        rows = _ok(s.api.get("/api/ranking", timeout=600))["rows"]
        best = [r["feature"] for r in rows if not r["excluded"]][:5]
        _ok(s.api.post("/api/threshold", json={"feature": best[0], "criterion": "target_fpr",
                                                "params": {"alpha": 0.01}, "commit": True,
                                                "revision": s.rev()}, timeout=600))  # fmt: skip
        _ok(s.api.post("/api/split", json={"mode": "stratified", "confirm": True,
                                            "revision": s.rev()}, timeout=600))  # fmt: skip
        _ok(s.api.post("/api/model/fit", json={"family": "logistic", "features": best,
                                                "revision": s.rev()}, timeout=600))  # fmt: skip
        _ok(s.api.get("/api/models", timeout=600))
        refine = {"target": {"feature": best[0]}, "refine": True}
        started = _ok(s.api.post("/api/uncertainty", json=refine, timeout=600))
        _task(s, started)
        report = _ok(s.api.post("/api/report", json={"format": "json"}, timeout=600))
        assert report["report"]["sections"]
    gb = peak.peak / 1024**3
    print(f"peak RSS {gb:.2f} GB over {peak.samples} samples")
    assert peak.samples > 20
    assert peak.peak <= LIMIT, f"peak RSS {gb:.2f} GB > 2 GB"
