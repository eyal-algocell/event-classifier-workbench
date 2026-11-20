"""M8-T02: session store (REQ-3-07, REQ-15-16)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from ecw import __version__
from ecw.api import session as session_mod
from ecw.api.migrations import CURRENT_SCHEMA
from ecw.api.session import SessionStore, SessionTooNew, ecw_home

FIXTURES = Path(__file__).parent / "fixtures"
DATA = b"label,x\n1,0.5\n0,0.1\n"


class Clock:
    def __init__(self) -> None:
        self.t = dt.datetime(2026, 11, 20, 9, 0, tzinfo=dt.UTC)

    def __call__(self) -> dt.datetime:
        self.t += dt.timedelta(seconds=1)
        return self.t


def test_create_layout(home: Path) -> None:
    store = SessionStore(home)
    s = store.create("events.csv", DATA, dataset_name="events")
    folder = home / "sessions" / s.id
    assert (folder / "session.json").is_file()
    assert (folder / "input" / "events.csv").read_bytes() == DATA
    d = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    assert d["app_version"] == __version__
    assert d["schema_version"] == CURRENT_SCHEMA
    assert d["dataset"]["sha256"] == hashlib.sha256(DATA).hexdigest()
    assert d["dataset"]["original_name"] == "events.csv"


def test_default_home_is_dot_ecw(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ECW_HOME", raising=False)
    assert ecw_home() == Path.home() / ".ecw"


def test_env_overrides_home(home: Path) -> None:
    assert ecw_home() == home


@pytest.mark.parametrize(
    "name", ["../../evil.csv", r"..\..\evil.csv", "/abs/evil.csv", r"C:\x\evil.csv"]
)
def test_original_name_cannot_escape_the_session_folder(home: Path, name: str) -> None:
    s = SessionStore(home).create(name, DATA)
    stored = list((home / "sessions" / s.id / "input").iterdir())
    assert [p.name for p in stored] == ["evil.csv"]
    assert not (home / "evil.csv").exists() and not (home.parent / "evil.csv").exists()


@pytest.mark.parametrize("name", ["", "..", ".", "  "])
def test_empty_or_dot_names_get_a_safe_default(home: Path, name: str) -> None:
    s = SessionStore(home).create(name, DATA)
    stored = list((home / "sessions" / s.id / "input").iterdir())
    assert len(stored) == 1 and stored[0].name == "upload"


def test_list_newest_first_with_name_and_rows(home: Path) -> None:
    store = SessionStore(home, clock=Clock())
    a = store.create("a.csv", DATA, dataset_name="first")
    b = store.create("b.csv", DATA + b"1,0.7\n", dataset_name="second")
    store.update(a.id, rows=2)
    store.update(b.id, rows=3)
    store.update(a.id, rows=2)  # a is now the most recently updated
    listing = store.list()
    assert [s["id"] for s in listing] == [a.id, b.id]
    assert listing[0]["dataset_name"] == "first" and listing[0]["rows"] == 2
    assert listing[1]["rows"] == 3


def test_same_upload_twice_gets_distinct_ids(home: Path) -> None:
    store = SessionStore(home)
    assert store.create("a.csv", DATA).id != store.create("a.csv", DATA).id


def test_v0_session_is_migrated_and_saved(home: Path) -> None:
    folder = home / "sessions" / "legacy0000001"
    folder.mkdir(parents=True)
    shutil.copy(FIXTURES / "session_v0.json", folder / "session.json")
    d = SessionStore(home).load("legacy0000001")
    assert d["schema_version"] == CURRENT_SCHEMA
    assert d["dataset"] == {
        "name": "pump_events",
        "original_name": "pump_events.csv",
        "sha256": "0" * 64,
        "rows": 1234,
    }
    assert d["config"]["mapping"] == {"label": "label", "positive": "1", "features": ["x"]}
    on_disk = json.loads((folder / "session.json").read_text(encoding="utf-8"))
    assert on_disk["schema_version"] == CURRENT_SCHEMA


def test_newer_session_is_refused(home: Path) -> None:
    s = SessionStore(home).create("a.csv", DATA)
    p = home / "sessions" / s.id / "session.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["schema_version"] = CURRENT_SCHEMA + 1
    d["app_version"] = "99.0.0"
    p.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(SessionTooNew, match="newer version of ECW"):
        SessionStore(home).load(s.id)


def test_writes_are_atomic(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[Path, Path]] = []
    real = os.replace

    def spy(src: str | Path, dst: str | Path) -> None:
        calls.append((Path(src), Path(dst)))
        real(src, dst)

    monkeypatch.setattr(session_mod.os, "replace", spy)
    s = SessionStore(home).create("a.csv", DATA)
    target = home / "sessions" / s.id / "session.json"
    assert any(dst == target and src.parent == target.parent and src != dst for src, dst in calls)


def test_failed_write_leaves_previous_file(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = SessionStore(home)
    s = store.create("a.csv", DATA, dataset_name="kept")
    target = home / "sessions" / s.id / "session.json"
    before = target.read_bytes()

    def boom(src: str | Path, dst: str | Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(session_mod.os, "replace", boom)
    with pytest.raises(OSError):
        store.update(s.id, rows=99)
    assert target.read_bytes() == before
    assert [p.name for p in target.parent.iterdir() if p.suffix == ".tmp"] == []


def test_unknown_session_id_is_refused(home: Path) -> None:
    with pytest.raises(KeyError):
        SessionStore(home).load("../../etc")
