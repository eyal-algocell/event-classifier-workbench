"""M9-T11: confusion matrix, metric cards, status strip (REQ-5.4-04, REQ-5.4-05,
REQ-10.1-05, REQ-9-01 UI)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from ecw.core.format import format_ci, format_count, format_rate
from tests.e2e.conftest import Server, api_threshold, load_synthetic, open_single, shot

SHOWN = ["tpr", "fpr", "tnr", "precision", "npv", "f1", "mcc", "accuracy"]


def test_confusion_matrix(app: Page, server: Server) -> None:
    f = open_single(app, server, "D17")
    t = api_threshold(server, f)
    c, pct = t["confusion"]["counts"], t["confusion"]["row_pct"]
    cm = app.get_by_test_id("confusion-matrix")
    for k in ("tp", "fn", "fp", "tn"):
        cell = cm.get_by_test_id(f"cm-{k}")
        expect(cell.locator(".cm-count")).to_have_text(format_count(c[k]))
        expect(cell).to_contain_text(f"{format_rate(pct[k], 'guided')} of row")
    for k in ("tp", "tn"):
        expect(cm.get_by_test_id(f"cm-{k}")).to_contain_text("✓ correct")
    for k in ("fp", "fn"):
        expect(cm.get_by_test_id(f"cm-{k}")).to_contain_text("✗ error")
    good = cm.get_by_test_id("cm-tp").evaluate("e => getComputedStyle(e).backgroundColor")
    bad = cm.get_by_test_id("cm-fp").evaluate("e => getComputedStyle(e).backgroundColor")
    assert good != bad
    expect(cm.get_by_test_id("op-sentence")).to_have_text(t["sentence"])
    shot(app, "M9-T11", "cards-d17-light")


def test_cards_equal_api(app: Page, server: Server) -> None:
    f = open_single(app, server, "D02")
    t = api_threshold(server, f)
    cards = {m["key"]: m for m in t["metrics"]}
    for k in SHOWN:
        card = app.get_by_test_id(f"card-{k}")
        mode = "expert" if k == "mcc" else "guided"
        want = format_rate(cards[k]["value"], mode)
        expect(card.get_by_test_id(f"card-{k}-value")).to_have_text(want)
        expect(card.locator(f"[data-metric={k}]")).to_have_count(1)
        if cards[k]["ci"]:
            ci = format_ci(cards[k]["ci"][0], cards[k]["ci"][1], mode)
            expect(card.get_by_test_id(f"card-{k}-ci")).to_have_text(ci)
    # F1 and MCC take the bootstrap interval once it is computed
    expect(app.get_by_test_id("card-f1-ci")).to_contain_text("[", timeout=60_000)


def test_deployment_precision(app: Page, server: Server) -> None:
    f = open_single(app, server, "D02")
    app.get_by_test_id("deployment-prevalence").fill("1")
    app.get_by_test_id("deployment-apply").click()
    dep = app.get_by_test_id("card-precision-deployment")
    expect(dep).to_be_visible(timeout=15_000)
    t = api_threshold(server, f)
    expect(dep).to_contain_text(format_rate(t["deployment"]["precision"], "guided"))
    expect(app.get_by_test_id("card-npv-deployment")).to_contain_text(
        format_rate(t["deployment"]["npv"], "guided")
    )


def test_status_strip(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D02")
    app.get_by_test_id("step-profile").click()
    expect(app.get_by_test_id("status-strip")).to_have_count(0)
    app.get_by_test_id("step-single").click()
    strip = app.get_by_test_id("status-strip")
    expect(strip).to_be_visible(timeout=30_000)
    f = app.locator("#single-title").inner_text().split(": ", 1)[1]
    t = api_threshold(server, f)
    expect(strip.get_by_test_id("status-feature")).to_have_text(f)
    expect(strip.get_by_test_id("status-rule")).to_have_text(t["rule"])
    tpr = next(m["value"] for m in t["metrics"] if m["key"] == "tpr")
    expect(strip.get_by_test_id("status-tpr")).to_have_text(f"TPR {format_rate(tpr, 'guided')}")
    expect(strip.get_by_test_id("status-part")).to_have_text("all data")


def test_train_and_validation_side_by_side(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D02")
    server.api.post(
        "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
    ).raise_for_status()
    app.reload()
    app.get_by_test_id("step-single").click()
    expect(app.get_by_test_id("card-tpr-validation")).to_be_visible(timeout=60_000)
    expect(app.get_by_test_id("metric-cards")).to_contain_text("Train and Validation")
    expect(app.get_by_test_id("status-part")).to_have_text("Train")
    shot(app, "M9-T11", "cards-train-validation")
