"""M12-T02: a newer interactive bootstrap request cancels the one it replaces (REQ-15-01).

Each committed slider move asks for new B = 200 intervals; at 100,000 rows one takes
seconds. Without cancellation the superseded computations pile up and starve the slider's
own requests. The screen already ignores a superseded answer, so the server stops it.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from fastapi.testclient import TestClient

from ecw.api.routes.uncertainty import Supersede
from tests.api.helpers import load_synthetic


def test_registering_again_cancels_the_previous_request() -> None:
    s = Supersede()
    first = s.register(("s1", "f"))
    other = s.register(("s1", "g"))  # another feature: independent
    second = s.register(("s1", "f"))
    assert first.is_set() and not second.is_set() and not other.is_set()
    s.release(("s1", "f"), first)  # a finished old request does not drop the new one
    third = s.register(("s1", "f"))
    assert second.is_set() and not third.is_set()


def test_a_superseded_request_stops_with_409(client: TestClient) -> None:
    load_synthetic(client, "D17")
    f = client.get("/api/ranking").json()["rows"][0]["feature"]
    results: dict[str, Any] = {}

    def first() -> None:
        results["first"] = client.post("/api/uncertainty", json={"target": {"feature": f}})

    t = threading.Thread(target=first)
    t.start()
    time.sleep(0.15)  # the first is computing (B = 200 at 8,000 rows takes longer)
    rev = client.get("/api/session").json()["revision"]
    client.post("/api/threshold", json={"feature": f, "criterion": "manual", "index": 40,
                                        "commit": True, "revision": rev})  # fmt: skip
    second = client.post("/api/uncertainty", json={"target": {"feature": f}})
    t.join(timeout=60)
    assert second.status_code == 200
    r = results["first"]
    assert r.status_code == 409 and r.json()["error"]["code"] == "superseded", r.text
