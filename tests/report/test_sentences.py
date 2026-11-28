"""M10-T03: finding sentences (REQ-11.3-01, REQ-11.3-02).

Expected sentences are written out by hand. Numbers follow the UI rules (§10.3), as the
user ruled for the spec's example (DECISIONS M10-T03): AUC 0.91 prints as 0.910.
"""

from __future__ import annotations

import ast
import string
from pathlib import Path
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from ecw.report import sentences as sentences_module
from ecw.report.sentences import section_sentence, template_regexes

ROW = {"excluded": False, "auc_ci": [0.89, 0.93]}


def _rank(*aucs: float) -> dict[str, Any]:
    names = ["ttc_s", "speed", "brake", "gap"]
    return {"rows": [{**ROW, "feature": names[i], "auc_corrected": a} for i, a in enumerate(aucs)]}


def _card(key: str, v: float) -> dict[str, Any]:
    return {"key": key, "value": v, "ci": None}


def _threshold(form: str = "threshold", part: str = "Train") -> dict[str, Any]:
    return {
        "form": form,
        "rule": "ttc_s ≤ 1.5" if form == "threshold" else "1.2 ≤ ttc_s ≤ 2.4",
        "part": part,
        "metrics": [_card("tpr", 0.913), _card("fpr", 0.0123)],
    }


def test_screening_sentence_spec_example() -> None:
    s = section_sentence("screening", {"screening": _rank(0.91, 0.87)}, "expert")
    assert s == (
        "Feature `ttc_s` separates the classes best (AUC 0.910 [0.890, 0.930]); "
        "the next best is 0.0400 lower."
    )


def test_screening_single_feature_only() -> None:
    sec = {
        "rows": [
            {**ROW, "feature": "ttc_s", "auc_corrected": 0.91},
            {**ROW, "feature": "flat", "auc_corrected": 0.5, "excluded": True},
        ]
    }
    s = section_sentence("screening", {"screening": sec}, "expert")
    assert s == "Feature `ttc_s` is the only usable feature (AUC 0.910 [0.890, 0.930])."


def test_operating_point_threshold_and_band() -> None:
    op = {"threshold": _threshold()}
    assert section_sentence("operating_point", {"operating_point": op}, "guided") == (
        "With the rule ttc_s ≤ 1.5, 91.3% of true events are caught at a false-alarm rate "
        "of 1.2% on Train."
    )
    band = {"threshold": _threshold("band")}
    assert section_sentence("operating_point", {"operating_point": band}, "expert") == (
        "With the band rule 1.2 ≤ ttc_s ≤ 2.4, 0.913 of true events are caught at a "
        "false-alarm rate of 0.0123 on Train."
    )


def _summary(evaluated: bool) -> dict[str, Any]:
    head: dict[str, Any] = (
        {"evaluated": True, "metrics": [_card("tpr", 0.9), _card("fpr", 0.01)]}
        if evaluated
        else {"evaluated": False, "text": "not evaluated on test"}
    )
    return {
        "summary": {
            "recommended": {"kind": "feature", "id": "ttc_s", "rule": "ttc_s ≤ 1.5"},
            "headline": head,
        },
        "operating_point": {"threshold": _threshold(part="all data")},
    }


def test_summary_with_and_without_test_evaluation() -> None:
    assert section_sentence("summary", _summary(True), "guided") == (
        "Recommended: ttc_s ≤ 1.5. On Test it catches 90.0% of true events at a false-alarm "
        "rate of 1.0%."
    )
    assert section_sentence("summary", _summary(False), "guided") == (
        "Recommended: ttc_s ≤ 1.5. It has not been evaluated on Test yet; the numbers in this "
        "report come from all data."
    )


def test_data_sentence() -> None:
    d = {
        "file_name": "events.csv",
        "rows": 5000,
        "class_counts": [{"value": "1", "count": 1250}, {"value": "0", "count": 3750}],
        "mapping": {"positive": "1"},
        "warnings": [],
    }
    assert section_sentence("data", {"data": d}, "guided") == (
        "events.csv has 5,000 rows: 1,250 true and 3,750 false events (25.0% true)."
    )
    # a missing label ("nan", "null") is neither class (review M10, finding 10)
    with_missing = {**d, "class_counts": [*d["class_counts"], {"value": "nan", "count": 40}]}
    assert section_sentence("data", {"data": with_missing}, "guided") == (
        "events.csv has 5,000 rows: 1,250 true and 3,750 false events (25.0% true)."
    )
    d["warnings"] = [{"rule": "V3"}, {"rule": "V6"}]
    assert section_sentence("data", {"data": d}, "guided").endswith(
        "(25.0% true); 2 validation findings are listed below."
    )


def test_split_sentences_including_no_split() -> None:
    sp = {
        "confirmed": True,
        "mode": "stratified",
        "proportions": [60, 20, 20],
        "seed": 7,
        "checks": [{"status": "pass"}, {"status": "pass"}, {"status": "not_applicable"}],
    }
    assert section_sentence("split", {"split": sp}, "guided") == (
        "The data was split 60/20/20 into Train, Validation and Test (stratified, seed 7); "
        "every representativeness check passed."
    )
    sp["checks"] = [{"status": "fail"}, {"status": "pass"}, {"status": "not_applicable"}]
    assert section_sentence("split", {"split": sp}, "guided").endswith(
        "1 of 2 representativeness checks failed."
    )
    none = {"split": {"confirmed": False}, "data": {"rows": 1234}}
    assert section_sentence("split", none, "guided") == (
        "No split was confirmed, so every number in this report is in-sample, from all 1,234 rows."
    )


def test_models_better_and_no_model_better_than_baseline() -> None:
    base = {"name": "ttc_s", "role": "baseline"}
    model = {
        "name": "m1 logistic",
        "role": "model",
        "delta_tpr": 0.123,
        "delta_tpr_ci": [0.05, 0.2],
        "tpr_at_target_fpr": 0.6,
    }
    cmp = {"rows": [base, model], "target_fpr": 0.01}
    assert section_sentence("models", {"models": {"comparison": cmp}}, "guided") == (
        "Model m1 logistic catches more true events than the best single feature `ttc_s` at "
        "a false-alarm rate of 1.0% on Validation (12.3% more, 95% CI [5.0, 20.0])."
    )
    model["delta_tpr_ci"] = [-0.02, 0.2]
    assert section_sentence("models", {"models": {"comparison": cmp}}, "guided") == (
        "No combined model catches clearly more true events than the best single feature "
        "`ttc_s` at a false-alarm rate of 1.0% on Validation."
    )


def test_errors_test_log_glossary_reproducibility() -> None:
    er = {
        "part": "Validation",
        "counts": {"fp": 84, "fn": 1107},
        "slices": {
            "feature": "f1",
            "slices": [
                {"tpr_flag": True, "fpr_flag": False},
                {"tpr_flag": False, "fpr_flag": False},
            ],
        },
    }
    assert section_sentence("errors", {"errors": er}, "guided") == (
        "On Validation, the rule makes 84 false alarms and misses 1,107 true events; "
        "1 slice of `f1` is flagged."
    )
    er["slices"]["slices"][0]["tpr_flag"] = False
    assert section_sentence("errors", {"errors": er}, "guided").endswith(
        "no slice of `f1` stands out."
    )
    entry = {"n": 1, "config_name": "LR top 5", "split_version": 2}
    assert section_sentence("test_log", {"test_log": {"entries": []}}, "guided") == (
        "Test has not been opened: no configuration was evaluated on Test."
    )
    assert section_sentence("test_log", {"test_log": {"entries": [entry]}}, "guided") == (
        "Test was opened once, for `LR top 5` (split v2)."
    )
    two = [entry, {**entry, "n": 2, "config_name": "LR top 3"}]
    assert section_sentence("test_log", {"test_log": {"entries": two}}, "guided") == (
        "Test was opened 2 times, which biases the result; the last evaluation was "
        "`LR top 3` (split v2)."
    )
    g = {"glossary": {"entries": [{"key": "tpr"}, {"key": "fpr"}]}}
    assert section_sentence("glossary", g, "guided") == (
        "This report uses 2 metrics; each is defined here as in the metric catalog."
    )
    rp = {"reproducibility": {"app_version": "1.0.0", "seed": 20261120, "sha256": "ab" * 32}}
    assert section_sentence("reproducibility", rp, "guided") == (
        "This report was produced by ECW 1.0.0 with seed 20261120 from data with SHA-256 "
        "abababababab."
    )


# --- every placeholder filled, for generated report data -------------------------------

NAME = st.text(alphabet=string.ascii_letters + string.digits + "_ .-", min_size=1, max_size=12)
RATE = st.floats(0, 1)


@st.composite
def report_sections(draw: Any) -> dict[str, Any]:
    n_rows = draw(st.integers(1, 3))
    rows = [
        {
            **ROW,
            "feature": draw(NAME),
            "auc_corrected": draw(st.floats(0.5, 1)),
            "auc_ci": [draw(RATE), draw(RATE)],
            "excluded": i > 0 and draw(st.booleans()),
        }
        for i in range(n_rows)
    ]
    entries = [
        {"n": i + 1, "config_name": draw(NAME), "split_version": draw(st.integers(1, 9))}
        for i in range(draw(st.integers(0, 3)))
    ]
    pos, neg = draw(st.integers(1, 10**6)), draw(st.integers(1, 10**6))
    card = [_card("tpr", draw(RATE)), _card("fpr", draw(RATE))]
    model = {
        "name": draw(NAME),
        "role": "model",
        "delta_tpr": draw(RATE),
        "delta_tpr_ci": [draw(st.floats(-1, 1)), draw(RATE)],
        "tpr_at_target_fpr": draw(RATE),
    }
    return {
        "summary": {
            "recommended": {"kind": "feature", "id": draw(NAME), "rule": draw(NAME)},
            "headline": {"evaluated": True, "metrics": card}
            if draw(st.booleans())
            else {"evaluated": False, "text": "not evaluated on test"},
        },
        "data": {
            "file_name": draw(NAME),
            "rows": pos + neg,
            "class_counts": [{"value": "1", "count": pos}, {"value": "0", "count": neg}],
            "mapping": {"positive": "1"},
            "warnings": [{}] * draw(st.integers(0, 3)),
        },
        "split": {
            "confirmed": draw(st.booleans()),
            "mode": "stratified",
            "proportions": [60, 20, 20],
            "seed": draw(st.integers(0, 2**31)),
            "checks": [
                {"status": draw(st.sampled_from(["pass", "fail", "not_applicable"]))}
                for _ in range(3)
            ],
        },
        "screening": {"rows": rows},
        "operating_point": {
            "threshold": {
                "form": draw(st.sampled_from(["threshold", "band"])),
                "rule": draw(NAME),
                "part": draw(NAME),
                "metrics": card,
            }
        },
        "models": {
            "comparison": {
                "rows": [{"name": draw(NAME), "role": "baseline"}, model],
                "target_fpr": draw(RATE),
            }
        },
        "errors": {
            "part": draw(NAME),
            "counts": {"fp": draw(st.integers(0, 10**5)), "fn": draw(st.integers(0, 10**5))},
            "slices": {
                "feature": draw(NAME),
                "slices": [{"tpr_flag": draw(st.booleans()), "fpr_flag": False}],
            },
        },
        "test_log": {"entries": entries},
        "glossary": {"entries": [{"key": "tpr"}] * draw(st.integers(0, 5))},
        "reproducibility": {"app_version": "1.0", "seed": 1, "sha256": "f" * 64},
    }


SECTIONS = (
    "summary",
    "data",
    "split",
    "screening",
    "operating_point",
    "models",
    "errors",
    "test_log",
    "glossary",
    "reproducibility",
)


@settings(max_examples=150, deadline=None)
@given(report_sections(), st.sampled_from(["guided", "expert"]))
def test_every_placeholder_is_filled(sections: dict[str, Any], mode: str) -> None:
    patterns = template_regexes()
    for key in SECTIONS:
        s = section_sentence(key, sections, mode)
        assert "{" not in s and "}" not in s, (key, s)
        assert any(p.fullmatch(s) for p in patterns), (key, s)


def test_only_template_output() -> None:
    """Sentences come only from template substitution: the module imports nothing that
    could write text, and every template's output is matched by its own pattern."""
    src = Path(sentences_module.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    allowed = {
        "__future__",
        "re",
        "functools",
        "pathlib",
        "typing",
        "collections.abc",
        "yaml",
        "ecw.core.format",
        "ecw.core.mapping",  # MISSING_TOKENS only: data, not text (review M10, finding 10)
    }
    assert imported <= allowed, imported - allowed
    assert "format(" not in src.replace("format_", "")  # no ad-hoc string formatting
