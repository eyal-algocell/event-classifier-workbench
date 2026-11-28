"""M11-T03: tutorial sessions, progress and first launch (REQ-13.1-01, REQ-13.1-02,
REQ-13.2-01).

Tutorials run in sandbox sessions under ``<ECW_HOME>/sandbox/``; progress is kept in
``prefs.json`` so a walkthrough resumes where it stopped, even after a restart.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from ecw.api.app import create_app
from tests.api.conftest import BASE
from tests.api.helpers import load_synthetic

IDS = ("T1", "T2", "T3", "T4", "T5", "T6", "T8")


def _tutorial(tid: str, datasets: list[str], steps: list[dict[str, Any]]) -> dict[str, Any]:
    return {"id": tid, "title": f"Tutorial {tid}", "minutes": 5, "datasets": datasets,
            "takeaway": "Something learned.", "steps": steps}  # fmt: skip


def _steps() -> list[dict[str, Any]]:
    return [
        {"target": "step-load", "instruction": "This is the loaded file.",
         "expect": [{"path": "dataset.mapped", "equals": True}]},
        {"target": "ranking", "instruction": "Read the ranking.",
         "checkpoint": {"question": "Which feature has the highest AUC?",
                        "answer": {"path": "ranking[0].feature"},
                        "hint": "The table is sorted by AUC, highest first."}},
        {"target": "criterion", "instruction": "Commit a threshold.",
         "expect": [{"path": "threshold.criterion", "equals": "target_fpr"}]},
    ]  # fmt: skip


@pytest.fixture()
def tdir(tmp_path: Path) -> Path:
    d = tmp_path / "tutorials"
    d.mkdir()
    for tid in IDS:
        data = _tutorial(tid, ["D02"], _steps())
        (d / f"{tid.lower()}.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    return d


def _client(tdir: Path) -> TestClient:
    return TestClient(create_app(tutorials_dir=tdir), base_url=BASE, client=("127.0.0.1", 50000))


@pytest.fixture()
def tc(home: Path, tdir: Path) -> Iterator[TestClient]:
    with _client(tdir) as c:
        yield c


def _best(c: TestClient) -> str:
    """D02's best feature by its generator's truth (ecw/synth/data/D02.truth.json: f_d30
    has the largest true AUC, 0.983), not by the ranking under test."""
    return "f_d30"


def test_list_shows_tutorials_core_minutes_and_completion(tc: TestClient) -> None:
    body = tc.get("/api/tutorials").json()
    rows = body["tutorials"]
    assert [r["id"] for r in rows] == list(IDS)
    assert [r["id"] for r in rows if r["core"]] == ["T1", "T2", "T3", "T4", "T5"]
    assert all(r["minutes"] == 5 and r["completed"] is False for r in rows)
    assert body["progress"] is None


def test_sandbox_not_listed(tc: TestClient, home: Path) -> None:
    mine = load_synthetic(tc, "D07")["session_id"]
    r = tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    assert r.status_code == 200, r.text
    sid = r.json()["session"]["session_id"]
    assert (home / "sandbox" / sid / "session.json").is_file()
    assert not (home / "sessions" / sid).exists()
    assert [s["id"] for s in tc.get("/api/sessions").json()["sessions"]] == [mine]
    assert tc.get("/api/session").json()["session_id"] == sid  # the tutorial is active
    # a sandbox session cannot be opened as one of the user's own
    assert tc.post(f"/api/sessions/{sid}/open").status_code == 404


def test_datasets_loaded_during_a_tutorial_stay_in_the_sandbox(tc: TestClient, home: Path) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "let_me"})
    second = load_synthetic(tc, "D04")["session_id"]  # a later stage's dataset
    assert (home / "sandbox" / second).is_dir()
    assert tc.get("/api/sessions").json()["sessions"] == []
    assert tc.get("/api/tutorials").json()["progress"]["session_id"] == second


def test_check_advances_only_when_expectations_pass(tc: TestClient) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "let_me"})
    r = tc.post("/api/tutorials/check", json={"step": 0}).json()
    assert r["passed"] is True and r["progress"]["step"] == 1
    # step 1: a checkpoint; a wrong answer gets the hint and does not advance
    r = tc.post("/api/tutorials/check", json={"step": 1, "answer": "not a feature"}).json()
    assert r["passed"] is False and r["checkpoint"]["correct"] is False
    assert r["checkpoint"]["hint"] == "The table is sorted by AUC, highest first."
    assert r["progress"]["step"] == 1
    best = _best(tc)
    r = tc.post("/api/tutorials/check", json={"step": 1, "answer": best}).json()
    assert r["passed"] is True and r["progress"]["step"] == 2
    # step 2 expects a target-FPR threshold on the open feature
    ui = {"feature": best}
    r = tc.post("/api/tutorials/check", json={"step": 2, "ui": ui}).json()
    assert r["passed"] is False
    assert r["expect"] == [{"path": "threshold.criterion", "ok": False}]
    rev = tc.get("/api/session").json()["revision"]
    tc.post("/api/threshold", json={"feature": best, "criterion": "target_fpr",
                                    "params": {"alpha": 0.1}, "commit": True,
                                    "revision": rev})  # fmt: skip
    r = tc.post("/api/tutorials/check", json={"step": 2, "ui": ui}).json()
    assert r["passed"] is True and r["completed"] is True


def test_check_refuses_a_step_that_is_not_current(tc: TestClient) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    r = tc.post("/api/tutorials/check", json={"step": 2})
    assert r.status_code == 409 and r.json()["error"]["code"] == "stale_step"


def test_check_without_a_running_tutorial(tc: TestClient) -> None:
    r = tc.post("/api/tutorials/check", json={"step": 0})
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_tutorial"


def test_unknown_tutorial(tc: TestClient) -> None:
    r = tc.post("/api/tutorials/T9/start", json={"mode": "show_me"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_tutorial"


def test_resume_after_restart(home: Path, tdir: Path) -> None:
    with _client(tdir) as c:
        sid = c.post("/api/tutorials/T2/start", json={"mode": "let_me"}).json()["session"][
            "session_id"
        ]
        c.post("/api/tutorials/check", json={"step": 0})
        best = _best(c)
        c.post("/api/tutorials/check", json={"step": 1, "answer": best})
        rev = c.get("/api/session").json()["revision"]
        c.post("/api/threshold", json={"feature": best, "criterion": "manual", "index": 5,
                                       "commit": True, "revision": rev})  # fmt: skip
    with _client(tdir) as c:  # a new server process on the same ECW_HOME
        listing = c.get("/api/tutorials").json()
        assert listing["progress"] == {
            "id": "T2", "step": 2, "mode": "let_me", "session_id": sid, "screen": "load"
        }  # fmt: skip
        r = c.post("/api/tutorials/resume")
        assert r.status_code == 200, r.text
        assert r.json()["session"]["session_id"] == sid
        assert r.json()["progress"]["step"] == 2
        assert [s["target"] for s in r.json()["tutorial"]["steps"]] == [
            "step-load", "ranking", "criterion"
        ]  # fmt: skip
        t = c.get("/api/threshold", params={"feature": best}).json()
        assert (t["criterion"], t["index"]) == ("manual", 5)  # the same state


def test_pause_returns_to_the_users_session(tc: TestClient) -> None:
    mine = load_synthetic(tc, "D07")["session_id"]
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    tc.post("/api/tutorials/check", json={"step": 0})
    r = tc.post("/api/tutorials/pause")
    assert r.status_code == 200
    assert tc.get("/api/session").json()["session_id"] == mine
    assert tc.get("/api/tutorials").json()["progress"]["step"] == 1  # still resumable
    tc.post("/api/tutorials/resume")
    assert tc.get("/api/session").json()["session_id"] != mine


def test_resume_with_nothing_to_resume(tc: TestClient) -> None:
    r = tc.post("/api/tutorials/resume")
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_progress"


def test_completion_marked(home: Path, tdir: Path) -> None:
    with _client(tdir) as c:
        c.post("/api/tutorials/T1/start", json={"mode": "show_me"})
        c.post("/api/tutorials/check", json={"step": 0})
        best = _best(c)
        c.post("/api/tutorials/check", json={"step": 1, "answer": best})
        rev = c.get("/api/session").json()["revision"]
        c.post("/api/threshold", json={"feature": best, "criterion": "target_fpr",
                                       "params": {"alpha": 0.1}, "commit": True,
                                       "revision": rev})  # fmt: skip
        assert c.post("/api/tutorials/check", json={"step": 2, "ui": {"feature": best}}).json()[
            "completed"
        ]
    prefs = json.loads((home / "prefs.json").read_text(encoding="utf-8"))
    assert prefs["completed"] == ["T1"] and prefs["progress"] is None
    with _client(tdir) as c:
        rows = {r["id"]: r for r in c.get("/api/tutorials").json()["tutorials"]}
        assert rows["T1"]["completed"] is True and rows["T2"]["completed"] is False


def test_first_launch_until_the_offer_is_answered(home: Path, tdir: Path) -> None:
    with _client(tdir) as c:
        assert c.get("/api/tutorials").json()["first_launch"] is True
        assert c.post("/api/tutorials/offer", json={"accepted": False}).status_code == 200
        assert c.get("/api/tutorials").json()["first_launch"] is False
    with _client(tdir) as c:
        assert c.get("/api/tutorials").json()["first_launch"] is False


def test_tutorial_content_is_served_from_the_yaml(tc: TestClient, tdir: Path) -> None:
    t = tc.get("/api/tutorials/T3").json()
    assert t["steps"][0]["instruction"] == "This is the loaded file."
    p = tdir / "t3.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    data["steps"][0]["instruction"] = "Edited without code."
    p.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert tc.get("/api/tutorials/T3").json()["steps"][0]["instruction"] == "Edited without code."


def test_view_reads_the_session(tc: TestClient) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    best = _best(tc)
    v = tc.get("/api/tutorials/view", params={"feature": best}).json()
    assert v["dataset"] == {"id": "D02", "rows": 5000, "mapped": True}
    assert v["ranking"][0]["feature"] == best
    assert v["threshold"]["feature"] == best and v["threshold"]["criterion"] == "youden"
    assert v["split"] == {"confirmed": False, "mode": None}
    assert v["test_log"] == {"count": 0, "tpr": None, "fpr": None} and v["models"] == []
    assert v["threshold"]["validation"] is None  # no split yet


def test_show_me_reveals_the_checkpoint_answer(tc: TestClient) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    tc.post("/api/tutorials/check", json={"step": 0})
    r = tc.post("/api/tutorials/check", json={"step": 1, "show_me": True}).json()
    assert r["passed"] is True
    assert r["checkpoint"] == {"correct": True, "hint": None, "answer": _best(tc)}


def test_progress_remembers_the_screen(tc: TestClient) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "let_me"})
    assert tc.get("/api/tutorials").json()["progress"]["screen"] == "load"
    tc.post("/api/tutorials/check", json={"step": 0, "ui": {"screen": "profile"}})
    assert tc.get("/api/tutorials").json()["progress"]["screen"] == "profile"


def test_test_mode_adds_extra_tutorials(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    extra = tmp_path / "extra"
    extra.mkdir()
    data = _tutorial("FX", ["D02"], _steps())
    (extra / "fx.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setenv("ECW_TUTORIALS_EXTRA", str(extra))
    monkeypatch.setenv("ECW_TEST_MODE", "1")
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 50000)) as c:
        ids = [t["id"] for t in c.get("/api/tutorials").json()["tutorials"]]
    assert "FX" in ids
    monkeypatch.delenv("ECW_TEST_MODE")
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 50000)) as c:
        ids = [t["id"] for t in c.get("/api/tutorials").json()["tutorials"]]
    assert "FX" not in ids  # never outside test mode


def test_view_counts_per_1000_as_the_sentence_says(tc: TestClient) -> None:
    import re

    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    best = _best(tc)
    t = tc.get("/api/threshold", params={"feature": best}).json()
    m = re.search(
        r"out of 1,000 false events, ([\d,]+) .* out of 100 true events, (\d+)", t["sentence"]
    )
    assert m is not None
    v = tc.get("/api/tutorials/view", params={"feature": best}).json()["threshold"]
    assert v["false_alarms_per_1000"] == int(m.group(1).replace(",", ""))
    assert v["caught_per_100"] == int(m.group(2))


def test_view_stability_matches_the_panel(tc: TestClient) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    best = _best(tc)
    st = tc.post("/api/uncertainty", json={"target": {"feature": best}}).json()["stability"]
    v = tc.get("/api/tutorials/view", params={"feature": best}).json()["stability"]
    assert v == {
        "verdict": st["verdict"], "low": st["threshold_range"][0], "high": st["threshold_range"][1]
    }  # fmt: skip


def test_view_after_a_split_and_a_test_evaluation(tc: TestClient) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    rev = tc.get("/api/session").json()["revision"]
    r = tc.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": rev})
    assert r.status_code == 200, r.text
    best = _best(tc)
    op = tc.get("/api/operating-point", params={"feature": best}).json()
    val = {m["key"]: m["value"] for m in op["parts"]["Validation"]}
    rev = tc.get("/api/session").json()["revision"]
    r = tc.post("/api/model/evaluate", json={"config_name": "first", "target": {"feature": best},
                                             "revision": rev})  # fmt: skip
    assert r.status_code == 200, r.text
    last = tc.get("/api/test-log").json()["entries"][-1]["results"]["metrics"]
    test = {m["key"]: m["value"] for m in last}
    v = tc.get("/api/tutorials/view", params={"feature": best}).json()
    assert v["split"]["confirmed"] is True and v["split"]["mode"] == "stratified"
    assert v["threshold"]["validation"]["tpr"] == val["tpr"]
    assert v["test_log"] == {"count": 1, "tpr": test["tpr"], "fpr": test["fpr"]}


def test_view_models_and_comparison(tc: TestClient) -> None:
    """D07: f2 alone is near chance and gets a negative weight; the model gains."""
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    load_synthetic(tc, "D07")
    rev = tc.get("/api/session").json()["revision"]
    tc.post("/api/split", json={"mode": "stratified", "confirm": True, "revision": rev})
    rev = tc.get("/api/session").json()["revision"]
    r = tc.post("/api/model/fit", json={"family": "logistic", "features": ["f1", "f2"],
                                        "revision": rev})  # fmt: skip
    assert r.status_code == 200, r.text
    m = tc.get("/api/models").json()
    terms = {t["label"]: t["coef"] for t in m["models"][0]["terms"]}
    row = next(r for r in m["comparison"]["rows"] if r["role"] == "model")
    v = tc.get("/api/tutorials/view").json()
    assert v["models"][0]["negative_features"] == [f for f, c in terms.items() if c < 0]
    lo, hi = row["delta_tpr_ci"]
    assert v["comparison"] == {
        "verdict": m["comparison"]["verdict"],
        "significant": not lo <= 0 <= hi,
        "gain_per_100": round(row["delta_tpr"] * 100),
    }


def test_view_findings_count_unacknowledged_load_warnings(tc: TestClient) -> None:
    """D13 (messy data): each warning is resolved once acknowledged on the Load screen;
    the counts come from the findings ECW reports."""
    tc.post("/api/tutorials/T1/start", json={"mode": "let_me"})
    d = load_synthetic(tc, "D13")
    warnings = [f for f in d["findings"] if f["severity"] == "warning"]
    rows = {f["rule"]: f["rows"] for f in d["findings"]}
    v = tc.get("/api/tutorials/view").json()["findings"]
    assert v == {
        "unresolved": len(warnings),
        "missing_label_rows": rows["V4"],
        "duplicate_rows": rows["V10"],
        "placeholders_missing": 0,
    }
    rev = tc.get("/api/session").json()["revision"]
    handling = {"sentinel_is_missing": {"f_d15": True}}
    tc.put("/api/handling", json={"revision": rev, "handling": handling})
    for f in warnings[:-1]:
        rev = tc.get("/api/session").json()["revision"]
        body = {"key": f["rule"], "about": ",".join(f["columns"]), "step": "load", "revision": rev}
        assert tc.post("/api/warnings/ack", json=body).status_code == 200
    v = tc.get("/api/tutorials/view").json()["findings"]
    assert v["unresolved"] == 1 and v["placeholders_missing"] == 1
    last = warnings[-1]
    rev = tc.get("/api/session").json()["revision"]
    tc.post("/api/warnings/ack", json={"key": last["rule"], "about": ",".join(last["columns"]),
                                       "step": "load", "revision": rev})  # fmt: skip
    assert tc.get("/api/tutorials/view").json()["findings"]["unresolved"] == 0


# --- review fixes (M11 independent review) -------------------------------------------

MINE = b"x,label\n" + b"".join(f"{i},{i % 2}\n".encode() for i in range(40))


def _upload(c: TestClient) -> Any:
    return c.post(
        "/api/dataset",
        params={"name": "mine.csv"},
        content=MINE,
        headers={"content-type": "application/octet-stream"},
    )


def test_opening_a_recent_session_ends_the_run(tc: TestClient, home: Path) -> None:
    """The user's own session and files never go into the sandbox, even mid-walkthrough."""
    mine = load_synthetic(tc, "D07")["session_id"]
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    assert tc.post(f"/api/sessions/{mine}/open").status_code == 200
    r = _upload(tc)
    assert r.status_code == 200, r.text
    new = r.json()["session_id"]
    assert (home / "sessions" / new).is_dir() and not (home / "sandbox" / new).exists()
    ids = {s["id"] for s in tc.get("/api/sessions").json()["sessions"]}
    assert {mine, new} <= ids
    progress = tc.get("/api/tutorials").json()["progress"]
    assert progress is not None and progress["session_id"] not in (mine, new)  # resumable
    assert tc.post("/api/tutorials/check", json={"step": 0}).status_code == 409


def test_uploading_a_file_mid_walkthrough_keeps_it_the_users(tc: TestClient, home: Path) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    r = _upload(tc)
    new = r.json()["session_id"]
    assert (home / "sessions" / new).is_dir()
    assert new in {s["id"] for s in tc.get("/api/sessions").json()["sessions"]}


def test_sandbox_and_user_ids_never_clash(tc: TestClient) -> None:
    mine = load_synthetic(tc, "D02")["session_id"]  # the same bytes as T1's sandbox
    sid = tc.post("/api/tutorials/T1/start", json={"mode": "show_me"}).json()["session"][
        "session_id"
    ]
    assert sid != mine and sid.startswith("sbx-")
    s = tc.get("/api/session").json()
    assert s["session_id"] == sid and s["sandbox"] is True


def test_finishing_returns_to_the_users_session(tc: TestClient) -> None:
    mine = load_synthetic(tc, "D07")["session_id"]
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    tc.post("/api/tutorials/check", json={"step": 0})
    tc.post("/api/tutorials/check", json={"step": 1, "show_me": True})
    rev = tc.get("/api/session").json()["revision"]
    body = {"feature": "f_d30", "criterion": "target_fpr", "params": {"alpha": 0.1},
            "commit": True, "revision": rev}  # fmt: skip
    tc.post("/api/threshold", json=body)
    r = tc.post("/api/tutorials/check", json={"step": 2, "ui": {"feature": "f_d30"}}).json()
    assert r["completed"] is True and r["session"]["session_id"] == mine
    assert tc.get("/api/session").json()["session_id"] == mine


def test_the_walkthrough_runs_in_guided_mode(tc: TestClient) -> None:
    load_synthetic(tc, "D07")
    tc.put("/api/session/mode", json={"mode": "expert"})
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    assert tc.get("/api/session").json()["mode"] == "guided"


def test_stability_view_follows_refine(tc: TestClient) -> None:
    """After Refine, the panel shows B = 2,000; the checkpoint must read the same."""
    import time

    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    f = _best(tc)
    task = tc.post("/api/uncertainty", json={"target": {"feature": f}, "refine": True}).json()
    for _ in range(600):
        t = tc.get(f"/api/tasks/{task['task_id']}").json()
        if t["status"] in ("done", "failed"):
            break
        time.sleep(0.2)
    assert t["status"] == "done", t
    st = t["result"]["stability"]
    v = tc.get("/api/tutorials/view", params={"feature": f}).json()["stability"]
    assert (v["low"], v["high"]) == tuple(st["threshold_range"])


def test_a_failed_start_leaves_no_run(tc: TestClient, tdir: Path) -> None:
    data = _tutorial("T3", ["D99"], _steps())  # no such dataset
    (tdir / "t3.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    r = tc.post("/api/tutorials/T3/start", json={"mode": "show_me"})
    assert r.status_code >= 400
    assert tc.get("/api/tutorials").json()["progress"] is None
    load_synthetic(tc, "D07")  # an ordinary load goes to the user's sessions again
    assert len(tc.get("/api/sessions").json()["sessions"]) == 1


def test_an_extra_tutorial_cannot_replace_a_shipped_one(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    extra = tmp_path / "extra"
    extra.mkdir()
    (extra / "t1.yaml").write_text(yaml.safe_dump(_tutorial("T1", ["D02"], _steps())),
                                   encoding="utf-8")  # fmt: skip
    monkeypatch.setenv("ECW_TUTORIALS_EXTRA", str(extra))
    monkeypatch.setenv("ECW_TEST_MODE", "1")
    with TestClient(create_app(), base_url=BASE, client=("127.0.0.1", 50000)) as c:
        r = c.get("/api/tutorials")
    assert r.status_code == 500 and r.json()["error"]["code"] == "tutorial_invalid"


def test_starting_again_clears_old_practice_sessions(tc: TestClient, home: Path) -> None:
    tc.post("/api/tutorials/T1/start", json={"mode": "show_me"})
    load_synthetic(tc, "D04")  # a second stage's session
    tc.post("/api/tutorials/T2/start", json={"mode": "show_me"})
    left = [p.name for p in (home / "sandbox").iterdir() if p.is_dir()]
    assert left == [tc.get("/api/session").json()["session_id"]]
