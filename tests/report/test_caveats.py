"""M10-T04: caveats (REQ-11.3-05, REQ-14.7-02).

Each scenario triggers one warning type through the public API and checks the caveat's
fixed wording on page 1; the expected texts are written out from caveats.yaml's wording
with the session's own numbers taken from the API.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ecw.core.format import format_ci, format_count, format_rate, format_threshold
from ecw.report.caveats import PRIORITY, build_caveats, page1
from ecw.report.data import ReportOptions, build_report_data
from tests.report.scenarios import ok, request_for, rev, standard

CLOCK = dt.datetime(2026, 11, 27, tzinfo=dt.UTC)


def _data(client: TestClient, **opts: Any) -> Any:
    return build_report_data(request_for(client), ReportOptions(**opts), lambda: CLOCK)


def _evaluate_again(client: TestClient, target: dict[str, str]) -> None:
    ok(
        client.post(
            "/api/model/evaluate",
            json={"config_name": "again", "target": target, "revision": rev(client)},
        )
    )


def _task_result(client: TestClient, tid: str) -> dict[str, Any]:
    for _ in range(1200):
        t: dict[str, Any] = client.get(f"/api/tasks/{tid}").json()
        if t["status"] == "done":
            out: dict[str, Any] = t["result"]
            return out
        assert t["status"] in ("queued", "running"), t
        time.sleep(0.25)
    raise AssertionError("task did not finish")


def _scenario(client: TestClient, kind: str) -> str:
    """Trigger warning ``kind``; return the expected caveat text."""
    if kind == "in_sample":
        standard(client, "D07", split=False, evaluate=False)
        return (
            "No split was confirmed, so every number is in-sample and likely better than "
            "on new data."
        )
    if kind == "test_reused":
        a = standard(client, "D07", n_model_features=2)
        _evaluate_again(client, {"model": str(a.model)})
        return "Test was opened 2 times; repeated evaluations bias the Test result upward."
    if kind == "small_counts":
        a = standard(client, "D16", model=False, evaluate=False)
        t = client.get("/api/threshold", params={"feature": a.feature}).json()
        c = t["confusion"]["counts"]
        tpr = next(m for m in t["metrics"] if m["key"] == "tpr")
        return (
            f"Few events back these numbers ({format_count(c['tp'] + c['fn'])} true, "
            f"{format_count(c['fp'] + c['tn'])} false on {t['part']}); the 95% interval for "
            f"TPR is {format_ci(tpr['ci'][0], tpr['ci'][1], 'guided')}."
        )
    if kind == "changed_since_test":
        a = standard(client, "D07", model=False)  # evaluates the feature rule on Test
        ok(
            client.post(
                "/api/threshold",
                json={
                    "feature": a.feature,
                    "criterion": "target_fpr",
                    "params": {"alpha": 0.05},
                    "commit": True,
                    "revision": rev(client),
                },
            )
        )
        return (
            "The settings changed after `standard` was evaluated on Test: the Test numbers on "
            "page 1 are for the rule as evaluated, not for the current configuration. Evaluate "
            "on Test again to report the current one."
        )
    if kind == "small_counts_test":
        standard(client, "D16", model=False)  # n = 60: a Test part of about 12 rows
        res = client.get("/api/test-log").json()["entries"][-1]["results"]
        c = res["confusion"]["counts"]
        tpr = next(m for m in res["metrics"] if m["key"] == "tpr")
        return (
            f"Few events back the Test numbers ({format_count(c['tp'] + c['fn'])} true, "
            f"{format_count(c['fp'] + c['tn'])} false); the 95% interval for TPR is "
            f"{format_ci(tpr['ci'][0], tpr['ci'][1], 'guided')}."
        )
    if kind == "unstable_threshold":
        a = standard(client, "D16", model=False, evaluate=False)
        # the public Refine task (B = 2,000), not the report's own data
        tid = client.post(
            "/api/uncertainty", json={"target": {"feature": a.feature}, "refine": True}
        ).json()["task_id"]
        u = _task_result(client, tid)["stability"]
        assert u["verdict"] == "unstable"  # D16's truth: an unstable threshold
        lo, hi = u["threshold_range"]
        return (
            "The threshold is unstable: across bootstrap resamples the chosen threshold "
            f"ranges from {format_threshold(lo)} to {format_threshold(hi)}."
        )
    if kind == "prevalence_mismatch":
        a = standard(client, "D07", n_model_features=2)
        ok(
            client.put(
                "/api/settings", json={"deployment_prevalence": 0.01, "revision": rev(client)}
            )
        )
        t = client.get("/api/threshold", params={"feature": a.feature}).json()
        d = t["deployment"]
        c = t["confusion"]["counts"]
        data_prev = (c["tp"] + c["fn"]) / sum(c.values())
        return (
            f"True events are {format_rate(data_prev, 'guided')} of this data but expected at "
            f"{format_rate(0.01, 'guided')} in deployment, where precision would be "
            f"{format_rate(d['precision'], 'guided')} instead of "
            f"{format_rate(d['precision_data'], 'guided')}."
        )
    assert kind == "flagged_slices"
    a = standard(client, "D07", n_model_features=2)
    s = client.get(
        "/api/slices", params={"target": f"model:{a.model}", "feature": a.feature}
    ).json()
    n = sum(r["tpr_flag"] or r["fpr_flag"] for r in s["slices"])
    assert n > 0
    slices = "1 slice" if n == 1 else f"{n} slices"
    return f"The rule does clearly worse on {slices} of `{a.feature}` than overall."


@pytest.mark.parametrize("kind", PRIORITY)
def test_each_warning_type_on_page1(client: TestClient, kind: str) -> None:
    want = _scenario(client, kind)
    data = _data(client)
    caveats = build_caveats(data)
    shown, more = page1(caveats, data.options.sections_off)
    found = [c for c in caveats if c.key == kind]
    assert len(found) == 1 and found[0].text == want
    assert kind in [c.key for c in shown], ([c.key for c in shown], more)


def test_priority_order_and_more_line(client: TestClient) -> None:
    # D16 without a split, two Test evaluations would need a split: use split + reuse
    a = standard(client, "D16", model=False)
    _evaluate_again(client, {"feature": a.feature})
    ok(client.put("/api/settings", json={"deployment_prevalence": 0.01, "revision": rev(client)}))
    data = _data(client)
    caveats = build_caveats(data)
    keys = [c.key for c in caveats]
    assert keys == [k for k in PRIORITY if k in keys]  # priority order
    assert len(caveats) > 3
    shown, more = page1(caveats, frozenset())
    assert [c.key for c in shown] == keys[:3]
    rest = caveats[3:]
    sections = sorted({c.section_number for c in rest})
    where = (
        f"section {sections[0]}"
        if len(sections) == 1
        else "sections " + ", ".join(map(str, sections[:-1])) + f" and {sections[-1]}"
    )
    noun = "1 more caveat is" if len(rest) == 1 else f"{len(rest)} more caveats are"
    assert more == f"{noun} listed in {where}."


def test_no_caveat_is_dropped_with_its_section(client: TestClient) -> None:
    standard(client, "D07", n_model_features=2)
    data = _data(client, sections_off=frozenset({"errors"}))
    caveats = build_caveats(data)
    assert "flagged_slices" in [c.key for c in caveats]
    shown, more = page1(caveats, frozenset({"errors"}))
    # its own section is not in the report, so it stays on page 1
    assert "flagged_slices" in [c.key for c in shown]
    assert more is None or "section 7" not in more


def test_there_is_no_option_to_remove_a_caveat() -> None:
    names = {f.name for f in dataclasses.fields(ReportOptions)}
    assert names == {"author", "sections_off", "notes", "feature"}
