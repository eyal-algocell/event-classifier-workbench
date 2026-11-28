"""Caveats (spec §11.3): generated from the session's warnings and never suppressed.

`build_caveats` finds every warning that applies, in priority order. `page1` puts the
first three on page 1 with one line saying where the rest are; a caveat whose own
section is dropped from the report stays on page 1, so none is ever lost.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from ecw.core.format import format_ci, format_count, format_rate, format_threshold
from ecw.core.metrics import prevalence_mismatch
from ecw.core.warnings import small_counts
from ecw.report.data import SECTION_KEYS, ReportData
from ecw.report.sentences import fill

TEMPLATES = Path(__file__).parent / "templates" / "caveats.yaml"
PRIORITY = (
    "changed_since_test",
    "in_sample",
    "test_reused",
    "small_counts_test",
    "small_counts",
    "unstable_threshold",
    "prevalence_mismatch",
    "flagged_slices",
)
ON_PAGE1 = 3


@dataclass(frozen=True)
class Caveat:
    key: str
    section: str  # the report section it belongs to
    text: str

    @property
    def section_number(self) -> int:
        return SECTION_KEYS.index(self.section) + 1

    def to_json(self) -> dict[str, Any]:
        return {"key": self.key, "section": self.section, "text": self.text}


@cache
def templates() -> dict[str, Any]:
    loaded: dict[str, Any] = yaml.safe_load(TEMPLATES.read_text(encoding="utf-8"))
    return loaded


def build_caveats(data: ReportData) -> list[Caveat]:
    s, mode = data.sections, data.mode
    found: dict[str, dict[str, str]] = {}
    split = s["split"] or {}
    if not split.get("confirmed"):
        found["in_sample"] = {}
    entries = (s["test_log"] or {}).get("entries", [])
    head = (s["summary"] or {}).get("headline") or {}
    if head.get("evaluated") and head.get("current") is False:
        found["changed_since_test"] = {"config": str(head["config_name"])}
    if len(entries) > 1:
        found["test_reused"] = {"n": format_count(len(entries))}
    if head.get("evaluated") and entries:
        # the same small-count rule the screens apply, to the Test counts on page 1
        res = entries[-1]["results"]
        c = res["confusion"]["counts"]
        tpr = next(m for m in res["metrics"] if m["key"] == "tpr")
        n_pos, n_neg = c["tp"] + c["fn"], c["fp"] + c["tn"]
        lo, hi = (float("nan") if v is None else float(v) for v in tpr["ci"])
        if small_counts(n_pos=n_pos, n_neg=n_neg, tpr_ci=(lo, hi)) is not None:
            found["small_counts_test"] = {
                "n_pos": format_count(n_pos),
                "n_neg": format_count(n_neg),
                "ci": format_ci(lo, hi, mode),  # type: ignore[arg-type]
            }
    op = s["operating_point"] or {}
    t = op.get("threshold") or {}
    if any(w.get("key") == "small_counts" for w in t.get("warnings", [])):
        c = t["confusion"]["counts"]
        tpr = next(m for m in t["metrics"] if m["key"] == "tpr")
        lo, hi = tpr["ci"]
        found["small_counts"] = {
            "n_pos": format_count(c["tp"] + c["fn"]),
            "n_neg": format_count(c["fp"] + c["tn"]),
            "part": str(t["part"]),
            "ci": format_ci(lo, hi, mode),  # type: ignore[arg-type]
        }
    stability = (op.get("uncertainty") or {}).get("stability") or {}
    if stability.get("verdict") == "unstable":
        lo, hi = stability["threshold_range"]
        found["unstable_threshold"] = {"low": _threshold(lo), "high": _threshold(hi)}
    dep = t.get("deployment")
    if dep:
        c = t["confusion"]["counts"]
        data_prev = (c["tp"] + c["fn"]) / max(1, sum(c.values()))
        if prevalence_mismatch(data_prev, float(dep["prevalence"])):
            found["prevalence_mismatch"] = {
                "data": format_rate(data_prev, mode),  # type: ignore[arg-type]
                "deployment": format_rate(float(dep["prevalence"]), mode),  # type: ignore[arg-type]
                "precision_deployment": _rate(dep["precision"], mode),
                "precision_data": _rate(dep["precision_data"], mode),
            }
    err = s["errors"] or {}
    slices = (err.get("slices") or {}).get("slices", [])
    flagged = [r for r in slices if r["tpr_flag"] or r["fpr_flag"]]
    if flagged:
        found["flagged_slices"] = {
            "n": format_count(len(flagged)),
            "feature": str(err["slices"]["feature"]),
        }
    tpl = templates()
    out = []
    for k in PRIORITY:
        if k in found:
            one = found[k].get("n") == "1" and "text_one" in tpl[k]
            out.append(
                Caveat(k, tpl[k]["section"], fill(tpl[k]["text_one" if one else "text"], found[k]))
            )
    return out


def page1(caveats: list[Caveat], sections_off: Iterable[str]) -> tuple[list[Caveat], str | None]:
    """The caveats shown on page 1, and the line pointing to the others (if any)."""
    off = set(sections_off)
    homeless = [c for c in caveats if c.section in off]
    rest = [c for c in caveats if c.section not in off]
    shown = rest[:ON_PAGE1] + homeless  # a caveat without its section stays on page 1
    shown.sort(key=lambda c: PRIORITY.index(c.key))
    later = [c for c in caveats if c not in shown]
    if not later:
        return shown, None
    numbers = sorted({c.section_number for c in later})
    where = (
        f"section {numbers[0]}"
        if len(numbers) == 1
        else "sections " + ", ".join(map(str, numbers[:-1])) + f" and {numbers[-1]}"
    )
    key = "more_one" if len(later) == 1 else "more"
    return shown, fill(templates()[key], {"n": format_count(len(later)), "where": where})


def _rate(v: float | None, mode: str) -> str:
    return format_rate(float("nan") if v is None else float(v), mode)  # type: ignore[arg-type]


def _threshold(v: float | str | None) -> str:
    if v is None:
        return "—"
    if isinstance(v, str):  # ±inf arrive as text
        return v
    return format_threshold(float(v))
