"""M9-T15: combine, features and model setup (REQ-10.2-06, REQ-8.3-01..04 UI, REQ-2-06)."""

from __future__ import annotations

from playwright.sync_api import Page, expect

from tests.e2e.conftest import Server, load_synthetic, shot, walk_to


def _open(app: Page, server: Server, ds: str = "D07", split: bool = True) -> None:
    load_synthetic(app, server, ds)
    if split:
        server.api.post(
            "/api/split", json={"mode": "stratified", "confirm": True, "revision": server.rev()}
        ).raise_for_status()
        app.reload()
    else:
        app.get_by_test_id("toggle-expert").check()  # guided never opens Combine without a split
    walk_to(app, "combine")


def test_no_split_links_to_split(app: Page, server: Server) -> None:
    _open(app, server, split=False)
    expect(app.get_by_test_id("combine-needs-split")).to_be_visible()
    app.get_by_test_id("goto-split").click()
    expect(app.get_by_test_id("screen-split")).to_be_visible()


def test_feature_checklist_sorted_and_limited(app: Page, server: Server) -> None:
    _open(app, server, "D17")
    sel = app.get_by_test_id("feature-selector")
    expect(sel).to_be_visible(timeout=30_000)
    rows = [
        r
        for r in server.api.get("/api/ranking").json()["rows"]
        if not r["excluded"] and r["auc_corrected"] is not None
    ]
    want = [r["feature"] for r in sorted(rows, key=lambda r: -r["auc_corrected"])]
    boxes = sel.locator("input[type=checkbox]")
    got = [b.get_attribute("data-testid").removeprefix("pick-") for b in boxes.all()]  # type: ignore[union-attr]
    assert got == want
    for f in want[2:5]:
        sel.get_by_test_id(f"pick-{f}").check()
    expect(sel.get_by_test_id("max-features")).to_be_visible()
    expect(sel.get_by_test_id(f"pick-{want[5]}")).to_be_disabled()


def test_families_by_mode(app: Page, server: Server) -> None:
    _open(app, server)
    form = app.get_by_test_id("model-form")
    expect(form.locator("input[name=family]")).to_have_count(2)
    expect(form).to_contain_text("Logistic regression")
    expect(form).to_contain_text("Depth-2 tree")
    expect(form.get_by_test_id("lr-settings")).to_have_count(0)
    app.get_by_test_id("toggle-expert").check()
    expect(form.locator("input[name=family]")).to_have_count(4)
    expect(form.get_by_test_id("lr-settings")).to_be_visible()
    for tid in (
        "lr-l1",
        "lr-C",
        "lr-weights",
        "lr-pairs",
        "lr-squares",
        "lr-indicators",
        "lr-transforms",
    ):
        expect(form.get_by_test_id(tid)).to_be_visible()
    form.get_by_test_id("family-lda").check()
    expect(form.get_by_test_id("lda-settings")).to_be_visible()
    form.get_by_test_id("family-tree").check()
    expect(form.get_by_test_id("tree-depth").locator("option")).to_have_count(4)
    form.get_by_test_id("family-rulesearch").check()
    expect(form.get_by_test_id("rule-search")).to_be_visible()
    expect(app.get_by_test_id("l1-path")).to_be_visible(timeout=60_000)
    shot(app, "M9-T15", "combine-setup-expert")


def test_fit_and_list(app: Page, server: Server) -> None:
    _open(app, server)
    app.get_by_test_id("fit-model").click()
    item = app.get_by_test_id("model-m1")
    expect(item).to_be_visible(timeout=60_000)
    m = server.api.get("/api/models").json()["models"][0]
    expect(item.get_by_test_id("model-m1-text")).to_have_text(m["formula"])
    app.get_by_test_id("family-tree").check()
    app.get_by_test_id("fit-model").click()
    tree = app.get_by_test_id("model-m2")
    expect(tree).to_be_visible(timeout=60_000)
    expect(tree.get_by_test_id("model-m2-text")).to_contain_text("IF ")
    shot(app, "M9-T15", "combine-models")


def test_l1_path_and_stepwise(app: Page, server: Server) -> None:
    _open(app, server, "D17")
    app.get_by_test_id("toggle-expert").check()
    path = app.get_by_test_id("l1-path")
    expect(path.get_by_test_id("l1-chart")).to_be_visible(timeout=90_000)
    slider = path.get_by_test_id("l1-slider")
    slider.focus()
    app.keyboard.press("End")
    expect(path.get_by_test_id("l1-features")).not_to_have_text("no feature yet")
    path.get_by_test_id("stepwise-run").click()
    expect(path.get_by_test_id("stepwise-result")).to_contain_text("Stepwise picks", timeout=90_000)


def test_rule_search_progress_and_add(app: Page, server: Server) -> None:
    _open(app, server, "D09")
    app.get_by_test_id("toggle-expert").check()
    app.get_by_test_id("family-rulesearch").check()
    app.get_by_test_id("rule-search-run").click()
    candidates = app.get_by_test_id("rule-candidates")
    expect(candidates).to_be_visible(timeout=60_000)
    candidates.get_by_test_id("add-rule").first.click()
    expect(app.get_by_test_id("model-m1")).to_contain_text("rules", timeout=30_000)
