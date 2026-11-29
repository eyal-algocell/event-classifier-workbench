"""The scripted D17 analysis behind the determinism test (M12-T04, REQ-15-11, N57).

``analysis()`` runs the same steps a user would through the API (in process, on a fresh
ECW_HOME) and returns every number it produced, flattened to ``{key: (value, kind)}``.
``kind`` says how two platforms may differ: ``rate`` values (shares in [0, 1]) within 1e-9
absolute, everything else (thresholds, coefficients, counts) within 1e-9 relative.

The golden file is ECW's own output, so it proves only that results do not move between
runs and platforms; it is never evidence of correctness (N57), and only
tests/unit/test_determinism_golden.py reads it.

    uv run python scripts/update_golden.py           # rewrite tests/golden/d17_analysis.json
    uv run python scripts/update_golden.py --print   # print the analysis as JSON
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden" / "d17_analysis.json"
RATE_KEYS = ("tpr", "fpr", "tnr", "fnr", "precision", "npv", "accuracy", "f1", "auc", "pauc",
             "ks", "youden_j", "balanced_accuracy", "delta_tpr", "share", "prevalence")  # fmt: skip

RANK_KEYS = ("auc_corrected", "pauc", "ks", "youden_j", "youden_threshold", "tpr_at_target_fpr")
CMP_KEYS = ("auc", "pauc", "tpr_at_target_fpr", "delta_tpr", "delta_tpr_ci", "auc_ci")


def _kind(key: str, value: float) -> str:
    last = key.rsplit(".", 1)[-1].split("[", 1)[0]
    return (
        "rate"
        if any(last.startswith(r) for r in RATE_KEYS) and 0.0 <= abs(value) <= 1.0
        else "relative"
    )


def _flatten(prefix: str, value: Any, out: dict[str, tuple[float, str]]) -> None:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return
    if isinstance(value, int | float):
        out[prefix] = (float(value), _kind(prefix, float(value)))
    elif isinstance(value, dict):
        for k in sorted(value):
            _flatten(f"{prefix}.{k}" if prefix else str(k), value[k], out)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _flatten(f"{prefix}[{i}]", v, out)


def analysis() -> dict[str, tuple[float, str]]:
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as home:
        os.environ["ECW_HOME"] = home
        from fastapi.testclient import TestClient

        from ecw.api.app import create_app

        out: dict[str, tuple[float, str]] = {}
        with TestClient(
            create_app(), base_url="http://127.0.0.1:8765", client=("127.0.0.1", 1)
        ) as c:

            def rev() -> int:
                return int(c.get("/api/session").json()["revision"])

            def ok(r: Any) -> Any:
                assert r.status_code == 200, r.text
                return r.json()

            ok(c.post("/api/dataset/synthetic", json={"id": "D17"}))
            rows = ok(c.get("/api/ranking"))["rows"]
            for r in rows:
                _flatten(f"ranking.{r['feature']}", {k: r[k] for k in RANK_KEYS}, out)
            best = rows[0]["feature"]
            for crit, params in (("youden", {}), ("target_fpr", {"alpha": 0.01})):
                t = ok(c.post("/api/threshold", json={"feature": best, "criterion": crit,
                                                      "params": params}))  # fmt: skip
                _flatten(f"threshold.{crit}", {"threshold": t["threshold"],
                         **{m["key"]: m["value"] for m in t["metrics"]},
                         **t["confusion"]["counts"]}, out)  # fmt: skip
            ok(
                c.post(
                    "/api/split", json={"mode": "stratified", "confirm": True, "revision": rev()}
                )
            )
            top5 = [r["feature"] for r in ok(c.get("/api/ranking"))["rows"][:5]]
            ok(c.post("/api/model/fit", json={"family": "logistic", "features": top5,
                                              "revision": rev()}))  # fmt: skip
            models = ok(c.get("/api/models"))
            m = models["models"][0]
            counts = m["validation"]["confusion"]["counts"]
            _flatten("logistic", {"intercept": m["intercept"], "threshold": m["threshold"],
                     "coef": [t["coef"] for t in m["terms"]], **counts,
                     "auc": m["validation"]["auc"]}, out)  # fmt: skip
            for row in models["comparison"]["rows"]:
                _flatten(f"comparison.{row['name']}", {k: row.get(k) for k in CMP_KEYS}, out)
            u = ok(c.post("/api/uncertainty", json={"target": {"feature": best}}))
            _flatten("bootstrap.fixed", {k: v["ci"] for k, v in u["fixed"].items()}, out)
            _flatten("bootstrap.stability", {"threshold_range": u["stability"]["threshold_range"],
                     "tpr_range": u["stability"]["tpr_range"]}, out)  # fmt: skip
        return out


def as_json(result: dict[str, tuple[float, str]]) -> str:
    doc = {k: {"value": v, "kind": kind} for k, (v, kind) in sorted(result.items())}
    return json.dumps(doc, indent=1, sort_keys=True, allow_nan=True) + "\n"


def main() -> int:
    text = as_json(analysis())
    if "--print" in sys.argv:
        sys.stdout.write(text)
        return 0
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN.write_text(text, encoding="utf-8", newline="\n")
    n = len(json.loads(text))
    print(f"wrote {GOLDEN.relative_to(ROOT)} ({n} numbers)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
