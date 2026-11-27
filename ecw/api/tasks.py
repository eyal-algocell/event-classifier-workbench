"""Background tasks (spec §15): one worker thread, no external queue (N42).

A task runs ``fn(cancel, progress)``. Submitting a task of the same kind for the same
target cancels the earlier one (superseded). Cancellation is cooperative: core loops
check the event every batch, so a cancel takes effect within a fraction of a second.
"""

from __future__ import annotations

import itertools
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from ecw.core.bootstrap import Cancelled
from ecw.core.exceptions import EcwError

MAX_FINISHED = 50
TaskFn = Callable[[threading.Event, Callable[[float], None]], Any]


@dataclass
class Task:
    id: str
    kind: str
    target: str
    status: str = "queued"  # queued | running | done | cancelled | failed
    progress: float = 0.0
    result: Any = None
    action: str | None = None  # what the user can do about a failure
    error: str | None = None
    cancel: threading.Event = field(default_factory=threading.Event)

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "task_id": self.id,
            "kind": self.kind,
            "target": self.target,
            "status": self.status,
            "progress": self.progress,
        }
        if self.status == "done":
            out["result"] = self.result
        if self.error:
            out["error"] = self.error
        if self.action:
            out["action"] = self.action
        return out


class TaskManager:
    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ecw-task")
        self._tasks: dict[str, Task] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def submit(self, kind: str, target: str, fn: TaskFn) -> str:
        with self._lock:
            for t in self._tasks.values():
                if t.kind == kind and t.target == target and t.status in ("queued", "running"):
                    t.cancel.set()  # superseded
            self._prune_locked()
            task = Task(f"t{next(self._ids)}", kind, target)
            self._tasks[task.id] = task
        self._pool.submit(self._run, task, fn)
        return task.id

    def _run(self, task: Task, fn: TaskFn) -> None:
        if task.cancel.is_set():
            task.status = "cancelled"
            return
        task.status = "running"

        def progress(p: float) -> None:
            task.progress = max(task.progress, min(1.0, float(p)))

        try:
            result = fn(task.cancel, progress)
        except Cancelled:
            task.status = "cancelled"
            return
        except EcwError as e:  # the user can act on it: keep the message and the action
            task.status, task.error, task.action = "failed", str(e), e.action
            return
        except Exception as e:  # reported to the client, never raised in the worker
            task.status, task.error = "failed", f"{type(e).__name__}: {e}"
            return
        if task.cancel.is_set():
            task.status = "cancelled"
            return
        task.result, task.progress, task.status = result, 1.0, "done"

    def prune(self) -> None:
        with self._lock:
            self._prune_locked()

    def _prune_locked(self) -> None:
        done = [t for t in self._tasks.values() if t.status in ("done", "cancelled", "failed")]
        for t in done[: max(0, len(done) - MAX_FINISHED)]:
            del self._tasks[t.id]

    def get(self, task_id: str) -> Task:
        return self._tasks[task_id]

    def cancel(self, task_id: str) -> Task:
        t = self._tasks[task_id]
        t.cancel.set()
        if t.status == "queued":
            t.status = "cancelled"
        return t

    def shutdown(self) -> None:
        for t in self._tasks.values():
            t.cancel.set()
        self._pool.shutdown(wait=True, cancel_futures=True)
        for t in self._tasks.values():
            if t.status == "queued":  # never started
                t.status = "cancelled"
