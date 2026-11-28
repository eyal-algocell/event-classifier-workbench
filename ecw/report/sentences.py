"""Finding sentences that open each report section (spec §11.3).

A sentence is a template from ``templates/sentences.yaml`` with its placeholders filled;
this module only picks the branch and formats the values (with ``ecw.core.format``, as
on the screens). It writes no text of its own.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from ecw.core.format import format_ci, format_count, format_rate, format_sig3
from ecw.core.mapping import MISSING_TOKENS

TEMPLATES = Path(__file__).parent / "templates" / "sentences.yaml"
_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")

Values = dict[str, str]
Sections = dict[str, Any]


@cache
def templates() -> dict[str, dict[str, str]]:
    loaded: dict[str, dict[str, str]] = yaml.safe_load(TEMPLATES.read_text(encoding="utf-8"))
    return loaded


@cache
def template_regexes() -> list[re.Pattern[str]]:
    """One pattern per template: literal text with each placeholder as a wildcard."""
    out = []
    for branches in templates().values():
        for t in branches.values():
            parts = _PLACEHOLDER.split(t)
            regex = "".join(re.escape(p) if i % 2 == 0 else ".+?" for i, p in enumerate(parts))
            out.append(re.compile(regex, re.DOTALL))
    return out


def fill(template: str, values: Values) -> str:
    missing = set(_PLACEHOLDER.findall(template)) - set(values)
    if missing:
        raise KeyError(f"no value for {sorted(missing)} in {template!r}")
    return _PLACEHOLDER.sub(lambda m: values[m.group(1)], template)


def section_sentence(key: str, sections: Sections, mode: str) -> str:
    branch, values = _BUILDERS[key](sections, mode)
    return fill(templates()[key][branch], values)


# --- one builder per section: (branch, values) ------------------------------------------


def _metric(cards: list[dict[str, Any]], key: str) -> float | None:
    for c in cards:
        if c["key"] == key:
            v = c["value"]
            return None if v is None else float(v)
    return None


def _rate(v: float | None, mode: str) -> str:
    return format_rate(float("nan") if v is None else v, mode)  # type: ignore[arg-type]


def _summary(s: Sections, mode: str) -> tuple[str, Values]:
    rec, head = s["summary"]["recommended"], s["summary"]["headline"]
    if head["evaluated"]:
        m = head["metrics"]
        return "evaluated", {
            "rule": str(rec.get("label") or rec["rule"]),
            "tpr": _rate(_metric(m, "tpr"), mode),
            "fpr": _rate(_metric(m, "fpr"), mode),
        }
    return "not_evaluated", {
        "rule": str(rec.get("label") or rec["rule"]),
        "part": str(s["operating_point"]["threshold"]["part"]),
    }


def _data(s: Sections, mode: str) -> tuple[str, Values]:
    d = s["data"]
    counts = {str(c["value"]): int(c["count"]) for c in d["class_counts"]}
    positive = str((d.get("mapping") or {}).get("positive"))
    n_pos = counts.get(positive, 0)
    # a missing label ("nan", "null") is neither class, as in the label mapping
    n_neg = sum(v for k, v in counts.items() if k != positive and k not in MISSING_TOKENS)
    values = {
        "file": str(d["file_name"]),
        "rows": format_count(d["rows"]),
        "n_pos": format_count(n_pos),
        "n_neg": format_count(n_neg),
        "prevalence": _rate(n_pos / (n_pos + n_neg) if n_pos + n_neg else None, mode),
    }
    if d["warnings"]:
        return "warnings", {**values, "n_warnings": format_count(len(d["warnings"]))}
    return "clean", values


def _split(s: Sections, mode: str) -> tuple[str, Values]:
    sp = s["split"]
    if not sp.get("confirmed"):
        return "no_split", {"rows": format_count(s["data"]["rows"])}
    applicable = [c for c in sp["checks"] if c["status"] != "not_applicable"]
    failed = [c for c in applicable if c["status"] == "fail"]
    values = {
        "proportions": "/".join(format_count(p) for p in sp["proportions"]),
        "mode": str(sp["mode"]),
        "seed": str(sp["seed"]),
    }
    if failed:
        return "checks_fail", {
            **values,
            "n_failed": format_count(len(failed)),
            "n_checks": format_count(len(applicable)),
        }
    return "checks_pass", values


def _screening(s: Sections, mode: str) -> tuple[str, Values]:
    rows = [r for r in s["screening"]["rows"] if not r.get("excluded")]
    best = rows[0]
    lo, hi = best["auc_ci"]
    values = {
        "feature": str(best["feature"]),
        "auc": format_sig3(best["auc_corrected"]),
        "ci": format_ci(lo, hi, "expert"),  # AUC is a score, not a rate: 3 digits in both modes
    }
    if len(rows) == 1:
        return "only", values
    gap = float(best["auc_corrected"]) - float(rows[1]["auc_corrected"])
    return "best", {**values, "gap": format_sig3(gap)}


def _operating_point(s: Sections, mode: str) -> tuple[str, Values]:
    t = s["operating_point"]["threshold"]
    values = {
        "rule": str(t["rule"]),
        "tpr": _rate(_metric(t["metrics"], "tpr"), mode),
        "fpr": _rate(_metric(t["metrics"], "fpr"), mode),
        "part": str(t["part"]),
    }
    return ("band" if t.get("form") == "band" else "threshold"), values


def _models(s: Sections, mode: str) -> tuple[str, Values]:
    cmp = s["models"]["comparison"]
    baseline = next(r for r in cmp["rows"] if r["role"] == "baseline")
    values = {
        "baseline": str(baseline["name"]),
        "target_fpr": _rate(cmp["target_fpr"], mode),
    }
    better = [
        r
        for r in cmp["rows"]
        if r["role"] == "model" and r.get("delta_tpr_ci") and (r["delta_tpr_ci"][0] or 0) > 0
    ]
    if not better:
        return "not_better", values
    best = max(better, key=lambda r: r.get("tpr_at_target_fpr") or 0)
    lo, hi = best["delta_tpr_ci"]
    return "better", {
        **values,
        "model": str(best["name"]),
        "delta": _rate(best["delta_tpr"], mode),
        "ci": format_ci(lo, hi, mode),  # type: ignore[arg-type]
    }


def _errors(s: Sections, mode: str) -> tuple[str, Values]:
    e = s["errors"]
    flagged = [r for r in e["slices"]["slices"] if r["tpr_flag"] or r["fpr_flag"]]
    values = {
        "part": str(e["part"]),
        "n_fp": format_count(e["counts"]["fp"]),
        "n_fn": format_count(e["counts"]["fn"]),
        "feature": str(e["slices"]["feature"]),
    }
    if len(flagged) == 1:
        return "flagged_one", values
    if flagged:
        return "flagged", {**values, "n_flagged": format_count(len(flagged))}
    return "none_flagged", values


def _test_log(s: Sections, mode: str) -> tuple[str, Values]:
    entries = s["test_log"]["entries"]
    if not entries:
        return "none", {}
    last = entries[-1]
    values = {"config": str(last["config_name"]), "version": str(last["split_version"])}
    if len(entries) == 1:
        return "once", values
    return "repeated", {**values, "n": format_count(len(entries))}


def _glossary(s: Sections, mode: str) -> tuple[str, Values]:
    return "entries", {"n": format_count(len(s["glossary"]["entries"]))}


def _reproducibility(s: Sections, mode: str) -> tuple[str, Values]:
    r = s["reproducibility"]
    return "versions", {
        "version": str(r["app_version"]),
        "seed": str(r["seed"]),
        "sha_short": str(r["sha256"])[:12],
    }


_BUILDERS: dict[str, Callable[[Sections, str], tuple[str, Values]]] = {
    "summary": _summary,
    "data": _data,
    "split": _split,
    "screening": _screening,
    "operating_point": _operating_point,
    "models": _models,
    "errors": _errors,
    "test_log": _test_log,
    "glossary": _glossary,
    "reproducibility": _reproducibility,
}
