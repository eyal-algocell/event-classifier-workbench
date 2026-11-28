"""Session store (spec §3, §15): one folder per session under ``ECW_HOME`` (default
``~/.ecw``) holding ``session.json`` and the uploaded file in ``input/``. Every write is
atomic: a temporary file in the same folder, then ``os.replace``."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ecw import __version__
from ecw.api.migrations import CURRENT_SCHEMA, migrate

MAX_NAME = 120
MIN_NAME = 16
MAX_PATH = 240
_ID = re.compile(r"^[0-9a-f]{12}(-[0-9]{1,6})?$")
_BAD_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')


class SessionTooNew(Exception):
    pass


def ecw_home() -> Path:
    env = os.environ.get("ECW_HOME")
    return Path(env) if env else Path.home() / ".ecw"


def safe_name(name: str, limit: int = MAX_NAME) -> str:
    """The last path component of an uploaded file name, without unsafe characters, at
    most ``limit`` characters (the extension is kept)."""
    base = name.replace("\\", "/").split("/")[-1]
    base = _BAD_CHARS.sub("_", base).strip().strip(".")
    if len(base) > limit:
        stem, dot, ext = base.rpartition(".")
        if dot and 0 < len(ext) <= 10 and limit > len(ext) + 1:
            base = f"{stem[: limit - len(ext) - 1]}.{ext}"
        else:
            base = base[:limit]
    return base or "upload"


def atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


@dataclass(frozen=True)
class SessionRef:
    id: str
    folder: Path

    @property
    def input_dir(self) -> Path:
        return self.folder / "input"


class SessionStore:
    def __init__(
        self,
        home: Path | None = None,
        *,
        clock: Callable[[], dt.datetime] = _now,
        folder: str = "sessions",
        id_prefix: str = "",
    ):
        self.home = home or ecw_home()
        # "sessions" for the user's own; "sandbox" for tutorials (spec §13.1), whose ids
        # carry a prefix so the same file never gives both kinds the same id
        self.root = self.home / folder
        self.id_prefix = id_prefix
        self.clock = clock

    def _folder(self, sid: str) -> Path:
        if not _ID.match(sid) and not (self.root / sid / "session.json").is_file():
            raise KeyError(sid)
        folder = self.root / sid
        if folder.resolve().parent != self.root.resolve() or not folder.is_dir():
            raise KeyError(sid)
        return folder

    def create(
        self, original_name: str, data: bytes, *, dataset_name: str | None = None
    ) -> SessionRef:
        self.incoming.mkdir(parents=True, exist_ok=True)
        tmp = self.incoming / f"{os.getpid()}-{hashlib.sha256(data).hexdigest()[:12]}.part"
        atomic_write(tmp, data)
        return self.create_from_file(
            original_name, tmp, hashlib.sha256(data).hexdigest(), dataset_name=dataset_name
        )

    @property
    def incoming(self) -> Path:
        """Where uploads are streamed before they become a session (inside ECW_HOME)."""
        return self.home / "incoming"

    def create_from_file(
        self, original_name: str, path: Path, digest: str, *, dataset_name: str | None = None
    ) -> SessionRef:
        """Make a session from a file already written inside ECW_HOME (moved, not copied)."""
        self.root.mkdir(parents=True, exist_ok=True)
        base = f"{self.id_prefix}{digest[:12]}"
        sid, n = base, 1
        while (self.root / sid).exists():
            n += 1
            sid = f"{base}-{n}"
        folder = self.root / sid
        (folder / "input").mkdir(parents=True)
        # Windows paths are limited to 260 characters: keep the stored name short enough
        room = MAX_PATH - len(str((folder / "input").resolve())) - 1
        name = safe_name(original_name, max(MIN_NAME, min(MAX_NAME, room)))
        try:
            os.replace(path, folder / "input" / name)
        except OSError:
            shutil.rmtree(folder, ignore_errors=True)  # no orphan session folder
            raise
        now = self.clock().isoformat()
        doc = {
            "schema_version": CURRENT_SCHEMA,
            "app_version": __version__,
            "id": sid,
            "created": now,
            "updated": now,
            "dataset": {
                "name": dataset_name or Path(name).stem,
                "original_name": name,
                "sha256": digest,
                "rows": None,
            },
            "config": {},
            "log": {},
        }
        self.save(sid, doc, touch=False)
        return SessionRef(sid, folder)

    def ref(self, sid: str) -> SessionRef:
        return SessionRef(sid, self._folder(sid))

    def input_path(self, sid: str) -> Path:
        doc = self.load(sid)
        return self._folder(sid) / "input" / str(doc["dataset"]["original_name"])

    def save(self, sid: str, doc: dict[str, Any], *, touch: bool = True) -> Path:
        folder = self.root / sid
        if touch:
            doc = {**doc, "updated": self.clock().isoformat()}
        doc = {**doc, "app_version": __version__, "schema_version": CURRENT_SCHEMA}
        path = folder / "session.json"
        doc = {k: v for k, v in doc.items() if not k.startswith("_")}
        if path.is_file():  # keep the previous good save as a backup
            try:
                previous = path.read_bytes()
                json.loads(previous)
                atomic_write(path.with_name("session.json.bak"), previous)
            except ValueError:
                pass
        atomic_write(path, json.dumps(doc, indent=1, sort_keys=True).encode("utf-8"))
        return path

    def load(self, sid: str) -> dict[str, Any]:
        folder = self._folder(sid)
        notice = None
        try:
            d = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            bak = folder / "session.json.bak"
            if not bak.is_file():
                raise
            d = json.loads(bak.read_text(encoding="utf-8"))
            notice = (
                "The session file was damaged; ECW opened the backup from the previous save. "
                "The most recent change may be missing."
            )
        if int(d.get("schema_version", 0)) > CURRENT_SCHEMA:
            raise SessionTooNew(
                f"This session was saved by a newer version of ECW ({d.get('app_version')}). "
                "Update ECW to open it."
            )
        d, changed = migrate(d)
        if changed:
            self.save(sid, d, touch=False)
        if notice:
            d["_notice"] = notice
        return d

    def delete(self, sid: str) -> None:
        """Remove a session folder (sandbox clean-up; never called on the user's own)."""
        shutil.rmtree(self._folder(sid), ignore_errors=True)

    def ids(self) -> list[str]:
        if not self.root.is_dir():
            return []
        return [p.name for p in self.root.iterdir() if (p / "session.json").is_file()]

    def update(self, sid: str, **fields: Any) -> dict[str, Any]:
        doc = self.load(sid)
        for k, v in fields.items():
            if k in ("rows", "name"):
                doc["dataset"][k] = v
            else:
                doc[k] = v
        self.save(sid, doc)
        return doc

    def list(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if not self.root.is_dir():
            return out
        for folder in self.root.iterdir():
            p = folder / "session.json"
            if not p.is_file():
                continue
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            ds = d.get("dataset") or {}
            out.append(
                {
                    "id": d.get("id", folder.name),
                    "dataset_name": ds.get("name", d.get("dataset_name")),
                    "rows": ds.get("rows", d.get("rows")),
                    "updated": d.get("updated") or d.get("created") or "",
                    "sandbox": bool(d.get("sandbox", False)),
                }
            )
        out.sort(key=lambda s: s["updated"], reverse=True)
        return out
