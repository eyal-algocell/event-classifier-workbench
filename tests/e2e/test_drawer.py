"""M9-T19: explanation drawer and warnings (REQ-6-01 UI, REQ-6.1-01, REQ-6.1-02 UI,
REQ-6.4-01..05 UI, REQ-10.1-04, REQ-2-03)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, load_synthetic, open_single, shot, walk_to


def test_drawer_opens_and_pins(app: Page, server: Server) -> None:
    open_single(app, server)
    drawer = app.get_by_test_id("drawer")
    expect(drawer).to_have_attribute("data-pinned", "true")
    expect(drawer.get_by_test_id("drawer-body")).to_be_visible()
    expect(drawer.get_by_test_id("drawer-toggle")).to_have_count(0)
    app.get_by_test_id("toggle-expert").check()
    expect(drawer).to_have_attribute("data-pinned", "false")
    expect(drawer.get_by_test_id("drawer-body")).to_have_count(0)
    ranking = app.get_by_test_id("ranking")
    sorted_th = ranking.locator("th[aria-sort]:not([aria-sort=none])")
    before = sorted_th.get_attribute("aria-sort")
    ranking.get_by_test_id("info-ks").click()  # beside the sort button, not inside it
    expect(drawer.get_by_test_id("explanation")).to_have_attribute("data-metric-key", "ks")
    assert (
        ranking.locator("th[aria-sort]:not([aria-sort=none])").get_attribute("aria-sort") == before
    )
    assert ranking.locator("button button").count() == 0
    app.get_by_test_id("card-precision").get_by_test_id("info-precision").click()
    expect(drawer.get_by_test_id("explanation")).to_have_attribute("data-metric-key", "precision")


def test_six_fields_follow_the_threshold(app: Page, server: Server) -> None:
    f = open_single(app, server)
    app.get_by_test_id("card-tpr").get_by_test_id("info-tpr").click()
    ex = app.get_by_test_id("explanation")
    cat = server.api.get("/api/catalog").json()["tpr"]
    expect(ex.get_by_test_id("explain-name")).to_contain_text(cat["name"])
    for alias in cat["aliases"]:
        expect(ex.get_by_test_id("explain-name")).to_contain_text(alias)
    expect(ex.get_by_test_id("explain-meaning")).to_have_text(cat["meaning"])
    expect(ex.get_by_test_id("explain-formula")).to_have_text(cat["formula"])
    expect(ex.get_by_test_id("explain-when")).to_have_text(cat["when_it_matters"])
    order = ex.locator("h4").all_inner_texts()
    assert order == ["Meaning", "Formula", "Your data now", "When it matters", "Pitfall"]
    t = server.api.get("/api/threshold", params={"feature": f}).json()
    c = t["confusion"]["counts"]
    want = server.api.get("/api/explain/tpr", params=c).json()["your_data"]
    expect(ex.get_by_test_id("explain-yourdata-formula")).to_have_text(want["formula"])
    expect(ex.get_by_test_id("explain-yourdata-sentence")).to_have_text(want["sentence"])
    before = ex.get_by_test_id("explain-yourdata-formula").inner_text()
    app.get_by_test_id("threshold-line").focus()
    app.keyboard.press("Shift+ArrowRight")
    expect(ex.get_by_test_id("explain-yourdata-formula")).not_to_have_text(before, timeout=15_000)
    shot(app, "M9-T19", "drawer-tpr-guided")


def test_explanations_by_mode(app: Page, server: Server) -> None:
    open_single(app, server)
    panel = app.get_by_test_id("what-means-single")
    expect(panel).to_have_attribute("open", "")
    app.get_by_test_id("toggle-expert").check()
    expect(app.get_by_test_id("what-means-single")).not_to_have_attribute("open", "")
    meaning = server.api.get("/api/catalog").json()["fpr"]["meaning"]
    expect(app.get_by_test_id("card-fpr").get_by_test_id("info-fpr")).to_have_attribute(
        "title", meaning
    )


def test_every_metric_label_has_a_catalog_entry(app: Page, server: Server) -> None:
    load_synthetic(app, server, "D07")
    keys = set(server.api.get("/api/catalog").json())
    server.api.post(
        "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
    ).raise_for_status()
    server.api.post(
        "/api/model/fit",
        json={
            "family": "logistic",
            "features": ["f1", "f2"],
            "settings": {"C": 1.0},
            "revision": server.rev(),
        },
    ).raise_for_status()
    app.reload()
    seen: set[str] = set()
    for step, ready in (("single", "metric-cards"), ("combine", "comparison")):
        walk_to(app, step)
        expect(app.get_by_test_id(ready)).to_be_visible(timeout=60_000)
        found = app.locator("[data-metric]").evaluate_all("els => els.map(e => e.dataset.metric)")
        seen |= set(found)
    assert seen and seen <= keys, seen - keys
    assert {"tpr", "fpr", "precision", "auc", "mcc"} <= seen


def test_warning_badges_open_the_drawer(app: Page, server: Server) -> None:
    f = open_single(app, server, "D16")  # 60 rows: wide AUC intervals (D16 truth)
    cards = app.get_by_test_id("metric-cards")
    expect(cards.get_by_test_id("warning-in_sample")).to_be_visible(timeout=30_000)
    wide = app.get_by_test_id("ranking").get_by_test_id(f"warning-auc_ci_wide-{f}")
    expect(wide).to_be_visible()
    app.get_by_test_id("toggle-expert").check()
    wide.click()
    drawer = app.get_by_test_id("drawer")
    expect(drawer.get_by_test_id(f"drawer-warning-auc_ci_wide-{f}")).to_be_visible()
    expect(drawer.get_by_test_id("drawer-warning-in_sample")).to_be_visible()
    shot(app, "M9-T19", "drawer-warnings-expert")
