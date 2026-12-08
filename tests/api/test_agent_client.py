"""The agent client (`ecw.agent`, `ecw api`): every ECW capability from code, no browser.

The client starts the real server on 127.0.0.1 in its own process (or attaches to one
that runs) and calls the same routes as the web app, so sessions, undo, the Test lock and
the reports behave exactly as they do for a person. Expected values come from the public
API answered directly, from the synthetic datasets' truth files, or from the files the
routes write, never from the client itself.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ecw.agent import Client, EcwApiError
from ecw.cli import main
from ecw.synth import DEFAULT_SEED, generate
from ecw.synth.export import write_dataset

DATA = Path(__file__).parents[2] / "ecw" / "synth" / "data"


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    h = tmp_path / "ecw_home"
    monkeypatch.setenv("ECW_HOME", str(h))
    return h


def test_client_runs_the_core_path_and_respects_the_test_lock(home: Path) -> None:
    with Client() as c:
        assert c.url.startswith("http://127.0.0.1:")
        c.post("/api/dataset/synthetic", json={"id": "D02"})
        best = c.get("/api/ranking")["rows"][0]["feature"]
        truth = json.loads((DATA / "D02.truth.json").read_text(encoding="utf-8"))
        assert best == max(truth["features"], key=lambda f: truth["features"][f]["auc"])
        t = c.post(
            "/api/threshold",
            json={"feature": best, "criterion": "target_fpr", "params": {"alpha": 0.05},
                  "commit": True, "revision": "auto"},
        )  # fmt: skip
        assert t["criterion"] == "target_fpr"
        c.post("/api/split", json={"mode": "stratified", "proportions": [60, 20, 20],
                                   "confirm": True, "revision": "auto"})  # fmt: skip
        first = c.post("/api/model/evaluate", json={"config_name": "final",
                       "target": {"feature": best}, "revision": "auto"})  # fmt: skip
        assert first["evaluation_count"] == 1 and first["warning"] is None
        again = c.post("/api/model/evaluate", json={"config_name": "again",
                       "target": {"feature": best}, "revision": "auto"})  # fmt: skip
        assert again["warning"]  # the Test lock counts every look, as in the web app
        assert len(c.get("/api/test-log")["entries"]) == 2


def test_errors_carry_the_envelope(home: Path) -> None:
    with Client() as c, pytest.raises(EcwApiError) as e:
        c.get("/api/ranking")  # nothing loaded
    assert e.value.status == 409 and e.value.code and e.value.action


def test_upload_a_file_and_wait_for_a_pdf(home: Path, tmp_path: Path) -> None:
    write_dataset(generate("D07", seed=DEFAULT_SEED), tmp_path, formats=("csv",))
    with Client() as c:
        loaded = c.upload(tmp_path / "D07.csv")
        truth = json.loads((DATA / "D07.truth.json").read_text(encoding="utf-8"))
        assert loaded["dataset"]["rows"] == truth["n"]
        feature = c.get("/api/ranking")["rows"][0]["feature"]
        c.post("/api/threshold", json={"feature": feature, "commit": True, "revision": "auto"})
        out = tmp_path / "r.pdf"
        c.download_report("pdf", out)
        assert out.read_bytes().startswith(b"%PDF")
        # every format the report route offers is written to disk
        html = c.download_report("html", tmp_path / "r.html").read_text(encoding="utf-8")
        assert html.lstrip().lower().startswith("<!doctype html>")
        report = json.loads(c.download_report("json", tmp_path / "r.json").read_text("utf-8"))
        assert report["schema_version"] == 1


def test_cli_keeps_the_session_between_calls(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def call(*args: str) -> dict:  # type: ignore[type-arg]
        assert main(["api", *args]) == 0
        return json.loads(capsys.readouterr().out)

    loaded = call("POST", "/api/dataset/synthetic", "--json", '{"id": "D02"}')
    sid = call("GET", "/api/session")["body"]["session_id"]
    assert loaded["status"] == 200
    # a second process sees the same session: the client reopened it
    assert call("GET", "/api/session")["body"]["session_id"] == sid
    ranking = call("GET", "/api/ranking")["body"]["rows"]
    assert ranking


def test_cli_reports_an_error_with_exit_code_1(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["api", "GET", "/api/ranking"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == 409 and out["body"]["error"]["code"]


def test_the_client_refuses_a_non_loopback_url() -> None:
    for url in ("http://10.0.0.5:8765", "https://127.0.0.1:8765", "file:///etc/passwd"):
        with pytest.raises(ValueError):
            Client(url)
