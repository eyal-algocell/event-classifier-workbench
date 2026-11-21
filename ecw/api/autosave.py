"""Autosave (spec §15): committed changes are written at once; a timer retries every
30 seconds for a session whose last write failed (marked dirty)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from ecw.api.workspace import Workspace

INTERVAL = 30.0


class Autosaver:
    def __init__(
        self,
        ws: Workspace,
        *,
        clock: Callable[[], float] = time.monotonic,
        interval: float = INTERVAL,
    ) -> None:
        self.ws, self.clock, self.interval = ws, clock, interval
        self.last = clock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def tick(self) -> None:
        now = self.clock()
        if now - self.last < self.interval:
            return
        self.last = now
        if self.ws.dirty and self.ws.active is not None:
            self.ws.persist(self.ws.active)

    def start(self) -> None:
        def loop() -> None:
            while not self._stop.wait(1.0):
                self.tick()

        self._thread = threading.Thread(target=loop, name="ecw-autosave", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
