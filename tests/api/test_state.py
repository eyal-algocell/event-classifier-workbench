"""M8-T03: session state, undo/redo, revision guard (REQ-10.4-01, REQ-10.4-04)."""

from __future__ import annotations

import json

import pytest

from ecw.api.state import DEFAULT_CONFIG, SessionState, StaleRevision


def _dump(s: SessionState) -> str:
    return json.dumps(s.config, sort_keys=True)


def test_default_config_has_every_section() -> None:
    assert set(DEFAULT_CONFIG) >= {
        "mapping",
        "handling",
        "split",
        "features",
        "target_fpr",
        "deployment_prevalence",
        "models",
        "ui_mode",
        "seed",
    }
    s = SessionState()
    assert set(s.log) == {"test_evaluations", "split_versions", "acknowledged_warnings"}


def test_commit_pushes_previous_config_and_bumps_revision() -> None:
    s = SessionState()
    before = _dump(s)
    rev = s.commit({"mapping": {"label": "y"}}, revision=0)
    assert rev == 1 and s.revision == 1
    assert s.config["mapping"] == {"label": "y"}
    assert s.can_undo and not s.can_redo
    s.undo(revision=1)
    assert _dump(s) == before


@pytest.mark.parametrize(
    "change",
    [
        {"mapping": {"label": "y", "features": ["a", "b"]}},
        {"handling": {"a": {"missing": "impute"}}},
        {
            "split": {
                "config": {"mode": "stratified", "proportions": [0.6, 0.2, 0.2]},
                "active_version": 1,
            }
        },
        {"features": {"a": {"criterion": "youden", "threshold": 3.5}}},
    ],
)
def test_undo_redo_round_trip_is_byte_identical(change: dict) -> None:
    s = SessionState()
    s.commit({"mapping": {"label": "label"}}, revision=0)
    before = _dump(s)
    s.commit(change, revision=1)
    after = _dump(s)
    s.undo(revision=2)
    assert _dump(s) == before
    s.redo(revision=3)
    assert _dump(s) == after


def test_undo_never_removes_log_entries() -> None:
    s = SessionState()
    s.commit({"split": {"config": {"mode": "random"}, "active_version": 1}}, revision=0)
    s.append_log("split_versions", {"version": 1}, revision=1)
    s.append_log("test_evaluations", {"n": 1, "config_name": "lr"}, revision=2)
    s.undo(revision=3)
    assert s.log["split_versions"] == [{"version": 1}]
    assert s.log["test_evaluations"] == [{"n": 1, "config_name": "lr"}]


def test_log_is_append_only() -> None:
    s = SessionState()
    s.append_log("acknowledged_warnings", {"key": "small_counts"}, revision=0)
    s.log["acknowledged_warnings"].clear()  # a copy: the stored log is unchanged
    assert s.log["acknowledged_warnings"] == [{"key": "small_counts"}]
    with pytest.raises(KeyError):
        s.append_log("config", {}, revision=1)


def test_new_change_after_undo_clears_redo() -> None:
    s = SessionState()
    s.commit({"ui_mode": "expert"}, revision=0)
    s.undo(revision=1)
    assert s.can_redo
    s.commit({"target_fpr": 0.05}, revision=2)
    assert not s.can_redo


def test_stale_revision_is_rejected() -> None:
    s = SessionState()
    s.commit({"ui_mode": "expert"}, revision=0)
    with pytest.raises(StaleRevision) as e:
        s.commit({"ui_mode": "guided"}, revision=0)
    assert e.value.status == 409
    assert str(e.value) == "Session changed elsewhere. Reload to continue."
    for op in (s.undo, s.redo):
        with pytest.raises(StaleRevision):
            op(revision=0)
    with pytest.raises(StaleRevision):
        s.append_log("acknowledged_warnings", {}, revision=0)


def test_undo_with_nothing_to_undo() -> None:
    s = SessionState()
    with pytest.raises(LookupError):
        s.undo(revision=0)
    with pytest.raises(LookupError):
        s.redo(revision=0)


def test_commit_does_not_share_mutable_state_with_the_caller() -> None:
    s = SessionState()
    change = {"features": {"a": {"threshold": 1.0}}}
    s.commit(change, revision=0)
    change["features"]["a"]["threshold"] = 99.0
    assert s.config["features"]["a"]["threshold"] == 1.0
    s.config["features"]["a"]["threshold"] = 5.0  # a read-only view
    assert s.config["features"]["a"]["threshold"] == 1.0


def test_unknown_config_key_is_rejected() -> None:
    with pytest.raises(KeyError):
        SessionState().commit({"bogus": 1}, revision=0)


def test_derived_results_cached_by_relevant_config_and_never_stored() -> None:
    s = SessionState()
    calls: list[int] = []

    def compute() -> dict:
        calls.append(1)
        return {"auc": 0.8}

    key = {"feature": "a", "mapping": s.config["mapping"]}
    assert s.cached("roc", key, compute) == {"auc": 0.8}
    assert s.cached("roc", key, compute) == {"auc": 0.8}
    assert len(calls) == 1
    assert s.cached("roc", {**key, "feature": "b"}, compute) == {"auc": 0.8}
    assert len(calls) == 2
    assert "auc" not in _dump(s) and "roc" not in _dump(s)


def test_json_round_trip_keeps_config_log_and_stacks() -> None:
    s = SessionState()
    s.commit({"ui_mode": "expert"}, revision=0)
    s.append_log("split_versions", {"version": 1}, revision=1)
    s.commit({"target_fpr": 0.01}, revision=2)
    s.undo(revision=3)
    t = SessionState.from_json(json.loads(json.dumps(s.to_json())))
    assert _dump(t) == _dump(s) and t.log == s.log and t.revision == s.revision
    assert t.can_undo and t.can_redo


def test_ui_mode_is_a_preference_outside_undo() -> None:
    """M9-T20 (REQ-2-01): switching mode never touches the undo history or the analysis."""
    s = SessionState()
    s.commit({"target_fpr": 0.05}, revision=0)
    s.commit({"target_fpr": 0.02}, revision=1)
    s.undo(revision=2)
    rev = s.revision
    s.set_preference("ui_mode", "expert")
    assert s.revision == rev  # not a data change: open tabs stay current
    assert s.can_redo  # redo survives a mode switch
    s.redo(revision=rev)
    assert s.config["target_fpr"] == 0.02
    assert s.config["ui_mode"] == "expert"  # redo does not bring back the old mode
    s.undo(revision=s.revision)
    s.undo(revision=s.revision)
    assert s.config["target_fpr"] is None
    assert s.config["ui_mode"] == "expert"


def test_set_preference_rejects_other_keys() -> None:
    s = SessionState()
    with pytest.raises(KeyError):
        s.set_preference("target_fpr", 0.1)
