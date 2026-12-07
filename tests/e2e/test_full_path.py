"""M12-T05: the full D17 path in Chromium and Firefox (REQ-14.6-02, REQ-14.1-06, REQ-15-09).

Guided mode from Home to the exported report, moving on only with each step's Next
button (never the left rail): load D17 → map → profile → threshold at FPR 1% → split →
logistic regression → evaluate on Test → export HTML, PDF and JSON. Every number in the
exported files is checked against the public API for the session (the mirror of
tests/report/test_numbers_match.py), and axe finds no serious violation on any screen.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Page, Playwright, expect
from pypdf import PdfReader

from tests.e2e.axe import violations
from tests.e2e.conftest import Server
from tests.report.test_numbers_match import _at, _format, _mirror, _Nums

SLOW = 120_000


@pytest.fixture(scope="module", params=["chromium", "firefox"])
def any_browser(
    request: pytest.FixtureRequest, playwright_instance: Playwright
) -> Iterator[Browser]:
    b = getattr(playwright_instance, request.param).launch()
    yield b
    b.close()


@pytest.fixture()
def full(any_browser: Browser, server: Server) -> Iterator[Page]:
    context = any_browser.new_context(
        viewport={"width": 1600, "height": 1000}, accept_downloads=True
    )
    page = context.new_page()
    page.set_default_timeout(30_000)
    page.goto(server.url)
    page.wait_for_selector("[data-testid=shell]")
    yield page
    context.close()


def _axe(page: Page, where: str) -> None:
    found = violations(page)
    assert found == [], (where, found)


def _next(page: Page, screen: str) -> None:
    """Forward only through the step's own Next button (the stepper), never the rail."""
    button = page.get_by_test_id("btn-next")
    expect(button).to_be_enabled(timeout=SLOW)
    button.click()
    expect(page.get_by_test_id(f"screen-{screen}")).to_be_visible(timeout=SLOW)


def _acknowledge_all(page: Page) -> None:
    """Tick every open warning in the panel on the right (guided mode asks for it)."""
    for _ in range(20):
        open_ = page.locator('[data-tour-id="warning-ack"]:not([disabled])')
        if open_.count() == 0:
            return
        box = open_.first
        testid = box.get_attribute("data-testid")
        box.click()  # ticked once the server has logged it
        expect(page.get_by_test_id(str(testid))).to_be_checked(timeout=SLOW)
    raise AssertionError("warnings kept appearing")


def _download(page: Page, testid: str, out: Path) -> Path:
    with page.expect_download(timeout=SLOW) as dl:
        page.get_by_test_id(testid).click()
    path = out / dl.value.suggested_filename
    dl.value.save_as(path)
    return path


def _full_mirror(api: Any, feature: str) -> dict[str, Any]:
    """The report test's mirror plus what the JSON carries beyond the printed numbers
    (curves, split checks, data findings, settings), all from public API calls."""
    m = _mirror(api, feature)
    session = api.get("/api/session").json()
    config = session["config"]
    log = api.get("/api/test-log").json()["entries"]
    if log:
        last = log[-1]
        m["summary"]["headline"].update(
            auc=last["results"].get("auc"), split_version=last["split_version"], n=last["n"]
        )
    m["data"]["warnings"] = api.get("/api/dataset").json()["findings"]
    cfg = config["split"]["config"]
    if cfg:
        preview = api.post(
            "/api/split",
            json={
                "mode": cfg["mode"],
                "proportions": [cfg["train"], cfg["validation"], cfg["test"]],
                "seed": cfg["seed"],
                "k": cfg["k"],
                "preview": True,
            },
        ).json()
        m["split"].update(
            version=config["split"]["active_version"],
            proportions=[cfg["train"], cfg["validation"], cfg["test"]],
            seed=cfg["seed"],
            checks=preview["checks"],
        )
    op = m["operating_point"]
    op["params"] = (config["features"].get(feature) or {}).get("params", {})
    op["roc"] = api.post("/api/roc", json={"feature": feature}).json()
    op["distribution"] = api.post("/api/distribution", json={"feature": feature}).json()
    m["reproducibility"] = {"seed": config["seed"], "settings": config}
    return m


def test_full_d17_path(full: Page, server: Server, tmp_path: Path) -> None:
    run_full_path(full, server, tmp_path)


def run_full_path(page: Page, server: Server, tmp_path: Path) -> None:
    """The whole path and its checks (also run under the network guard, M12-T06)."""
    assert server.api.get("/api/session").status_code == 409  # nothing loaded yet
    _axe(page, "home")
    page.get_by_test_id("home-synthetic").click()
    page.get_by_test_id("synthetic-D17").click()
    expect(page.get_by_test_id("screen-load")).to_be_visible(timeout=SLOW)
    _axe(page, "load")
    page.get_by_test_id("ack-V5").check()
    page.get_by_test_id("confirm-mapping").click()
    expect(page.get_by_test_id("screen-profile")).to_be_visible(timeout=SLOW)
    _axe(page, "profile")

    _next(page, "single")
    expect(page.get_by_test_id("threshold-line")).to_be_visible(timeout=SLOW)
    page.get_by_test_id("criterion-select").select_option("target_fpr")
    page.get_by_test_id("param-alpha").fill("0.01")
    page.get_by_test_id("criterion-apply").click()
    feature = server.api.get("/api/ranking").json()["rows"][0]["feature"]
    expect(page.get_by_test_id("status-rule")).to_have_text(
        server.api.get("/api/threshold", params={"feature": feature}).json()["rule"], timeout=SLOW
    )
    t = server.api.get("/api/threshold", params={"feature": feature}).json()
    assert t["criterion"] == "target_fpr" and t["params"] == {"alpha": 0.01}
    _acknowledge_all(page)
    _axe(page, "single")

    _next(page, "split")
    page.get_by_test_id("confirm-split").click()
    expect(page.get_by_test_id("btn-next")).to_be_enabled(timeout=SLOW)
    assert server.api.get("/api/session").json()["split_version"] == 1
    _acknowledge_all(page)
    _axe(page, "split")

    _next(page, "combine")
    page.get_by_test_id("fit-model").click()
    expect(page.get_by_test_id("model-m1")).to_be_visible(timeout=SLOW)
    page.get_by_test_id("evaluate-test").click()
    page.get_by_test_id("config-name").fill("final")
    page.get_by_test_id("config-name-ok").click()
    expect(page.get_by_test_id("test-log-1")).to_be_visible(timeout=SLOW)
    _acknowledge_all(page)
    _axe(page, "combine")

    _next(page, "report")
    expect(page.get_by_test_id("export-html")).to_be_enabled(timeout=SLOW)
    _axe(page, "report")
    html = _download(page, "export-html", tmp_path).read_text(encoding="utf-8")
    doc: dict[str, Any] = json.loads(
        _download(page, "export-json", tmp_path).read_text(encoding="utf-8")
    )
    pdf = _download(page, "export-pdf", tmp_path).read_bytes()
    assert server.api.get("/api/session").json()["mode"] == "guided"  # never left guided

    # every number the HTML prints equals the API's value, formatted by the screen rules
    mirror = _full_mirror(server.api, feature)
    p = _Nums()
    p.feed(html)
    assert len(p.tagged) > 50
    wrong = [(k, text, _format(_at(mirror, k), f, "guided")) for k, f, text in p.tagged
             if text != _format(_at(mirror, k), f, "guided")]  # fmt: skip
    assert not wrong, wrong[:10]
    # the JSON carries the API's raw values exactly
    numbers = {n["key"]: n["value"] for n in doc["numbers"]}
    # every number the HTML prints is in the JSON; an undefined one (printed "—", None in
    # the API) is null with the reason "undefined"
    reasons = {n["key"]: n["reason"] for n in doc["numbers"]}
    for key, fmt, _ in p.tagged:
        value = _at(mirror, key)
        ends = [None, None] if value is None else value  # no interval at all: both null
        parts = (
            [(f"{key}.0", ends[0]), (f"{key}.1", ends[1])]
            if fmt.startswith("ci-")
            else [(key, value)]
        )
        for k, v in parts:
            assert k in numbers, k
            if v is None:
                assert numbers[k] is None and reasons[k] == "undefined", k
    # and every number in the JSON, printed or not, is the API's value
    unresolved, differ = [], []
    for key, value in numbers.items():
        try:
            expected = _at(mirror, key)
        except (KeyError, IndexError, TypeError):
            # one end of an interval the API gives as a whole None: undefined, so null
            parent, _, end = key.rpartition(".")
            try:
                whole_none = end in ("0", "1") and _at(mirror, parent) is None
            except (KeyError, IndexError, TypeError):
                whole_none = False
            if not (whole_none and value is None):
                unresolved.append(key)
            continue
        if value != expected:
            differ.append((key, value, expected))
    assert not differ, differ[:10]
    assert not unresolved, unresolved[:20]
    # the PDF's headline numbers are the formatted API values
    text = " ".join(" ".join(pg.extract_text() for pg in PdfReader(io.BytesIO(pdf)).pages).split())
    headline = [(k, shown) for k, _f, shown in p.tagged if k.startswith("summary.headline.")]
    assert headline
    for key, shown in headline:  # a whole token: "0.9" must not match inside "0.95"
        assert re.search(rf"(?<![\d.]){re.escape(shown)}(?![\d])", text), (key, shown)
