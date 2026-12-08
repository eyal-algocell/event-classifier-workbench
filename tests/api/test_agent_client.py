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


def test_the_client_never_uses_a_proxy(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A configured HTTP proxy (env or the Windows registry) must not see any request:
    data would leave the machine through it (spec §3)."""
    import socket

    trap = socket.socket()
    trap.bind(("127.0.0.1", 0))
    trap.listen(1)
    trap.settimeout(0.5)
    proxy = f"http://127.0.0.1:{trap.getsockname()[1]}"
    for var in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.setenv(var, proxy)
    for var in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(var, raising=False)
    import urllib.request

    monkeypatch.setattr(urllib.request, "_opener", None)  # urlopen caches proxies on first use
    try:
        with Client(timeout=5) as c:  # through the trap, this call would time out
            assert c.get("/api/health")["status"] == "ok"
        with pytest.raises(TimeoutError):
            trap.accept()[0].close()
    finally:
        trap.close()


def test_the_client_refuses_lookalike_hosts() -> None:
    for url in ("http://127.0.0.1@evil.example:80", "http://localhost.evil.example:8765"):
        with pytest.raises(ValueError):
            Client(url)


def test_cli_chooses_a_sheet_of_a_workbook(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    for i, title in enumerate(("A", "B")):
        ws = wb.active if i == 0 else wb.create_sheet()
        ws.title = title
        ws.append(["label", "x"])
        for r in range(40):
            ws.append([r % 2, r + (5 if r % 2 else 0)])
    book = tmp_path / "two.xlsx"
    wb.save(book)
    assert main(["api", "POST", "/api/dataset", "--upload", str(book)]) == 0
    first = json.loads(capsys.readouterr().out)["body"]
    assert first["needs_sheet"] is True
    assert main(["api", "POST", "/api/dataset/sheet", "--json", '{"sheet": "A"}']) == 0
    chosen = json.loads(capsys.readouterr().out)["body"]
    assert chosen["dataset"]["rows"] == 40


def test_cli_no_wait_needs_a_running_server(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Without --url each call's server ends with the call, so a task id would be useless."""
    assert main(["api", "GET", "/api/health", "--no-wait"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["body"]["error"]["code"] == "no_wait_needs_url"


def test_cli_bad_arguments_answer_in_json(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for args in (["--query", "novalue"], ["--json", "{not json"], ["--upload", "missing.csv"]):
        assert main(["api", "POST", "/api/dataset", *args]) == 1
        out = json.loads(capsys.readouterr().out)
        assert out["status"] == 0 and out["body"]["error"]["code"] == "bad_request"


def test_cli_reports_the_real_status(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["api", "POST", "/api/dataset/synthetic", "--json", '{"id": "D02"}']) == 0
    assert json.loads(capsys.readouterr().out)["status"] == 200


def test_a_failed_start_releases_the_socket(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import uvicorn

    from ecw.api import server

    opened = []
    real = server.pick_socket

    def spy(*a: object, **k: object):  # type: ignore[no-untyped-def]
        s = real(*a, **k)  # type: ignore[arg-type]
        opened.append(s)
        return s

    def boom(self: object, sockets: object = None) -> None:
        return None  # ends without ever reporting "started"

    monkeypatch.setattr(server, "pick_socket", spy)
    monkeypatch.setattr(uvicorn.Server, "run", boom)
    with pytest.raises(RuntimeError):
        Client()
    assert opened and opened[0].fileno() == -1  # closed
