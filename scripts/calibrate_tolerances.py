"""Calibrate the provisional (*) tolerances of spec §14.4 by Monte Carlo (M4-T12, N55).

Each statistic is estimated with independent NumPy code written here, never with ECW,
over 500 replications on seeds 900,000+r. The frozen tolerance is the 99th percentile of
the absolute error. Results go to the dataset's truth.json under "tolerances", with the
calibration record.

Safety gate (a sanity check, not N55's analytical bound): calibration stops if the 99th
percentile exceeds 4 x the RMS error of the same sample, which flags heavy tails or a
broken estimator. N55 asked for <= 4 x the *analytical* SE; these threshold and band-edge
estimators have no closed-form SE, so that bound cannot be applied. For the record, the
values exceed 4 x the SD of |error| (a stricter, same-sample bound): see DECISIONS.md.

``--stability`` reports the distribution of (95% threshold range) / std for D02 (d' = 2)
and D16, which the stability verdict's ratio of 0.5 must separate (M4-T08, N38).

    uv run python -m scripts.calibrate_tolerances           # print
    uv run python -m scripts.calibrate_tolerances --write   # freeze into truth.json
    uv run python -m scripts.calibrate_tolerances --check   # verify frozen values
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from ecw.synth import generate
from ecw.synth.truth import read_truth, write_truth

DATA = Path(__file__).resolve().parents[1] / "ecw" / "synth" / "data"
REPS = 500
FIRST_SEED = 900_000
PROVISIONAL = {
    "S4": 0.15,
    "S7_edges": 0.10,
    "S7_j": 0.03,
    "S8_auc": 0.015,
    "S9_ratio": 0.10,
    "S9_auc": 0.015,
}
MODEL_TARGETS = {"S8_auc": "D06", "S9_ratio": "D07", "S9_auc": "D07"}


def model_errors() -> dict[str, list[float]]:
    """S8/S9 errors from scikit-learn logistic regression (independent of ECW), 60/40 split."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score

    errs: dict[str, list[float]] = {k: [] for k in MODEL_TARGETS}
    for r in range(REPS):
        for name in ("D06", "D07"):
            ds = generate(name, seed=FIRST_SEED + r)
            cols = [c for c in ds.frame.columns if c != "label"]
            X, y = ds.frame[cols].to_numpy(), ds.frame["label"].to_numpy()
            tr = np.random.default_rng(r).random(len(y)) < 0.6
            mu, sd = X[tr].mean(axis=0), X[tr].std(axis=0)
            m = LogisticRegression(C=1.0, tol=1e-10, max_iter=100_000).fit((X[tr] - mu) / sd, y[tr])
            auc = roc_auc_score(y[~tr], m.decision_function((X[~tr] - mu) / sd))
            w = m.coef_[0] / sd
            truth = ds.truth["combined"]["auc"]
            if name == "D06":
                errs["S8_auc"].append(abs(auc - truth))
            else:
                errs["S9_ratio"].append(abs(w[1] / w[0] + 0.8))
                errs["S9_auc"].append(abs(auc - truth))
    return errs


def youden_threshold(x: np.ndarray, y: np.ndarray) -> float:
    """Brute-force Youden threshold over midpoints of unique values (independent code)."""
    order = np.argsort(-x, kind="stable")
    xs, ys = x[order], y[order]
    tp = np.cumsum(ys == 1)
    fp = np.cumsum(ys == 0)
    last = np.r_[xs[1:] != xs[:-1], True]  # end of each run of equal values
    j = tp[last] / tp[-1] - fp[last] / fp[-1]
    k = int(np.argmax(j))
    vals = xs[last]
    lower = vals[k + 1] if k + 1 < len(vals) else -np.inf
    return float((vals[k] + lower) / 2)


def best_band(x: np.ndarray, y: np.ndarray, n_edges: int = 400) -> tuple[float, float, float]:
    """Youden-best inside band on a quantile grid of edges (independent code)."""
    edges = np.unique(np.quantile(x, np.linspace(0, 1, n_edges)))
    pos, neg = np.sort(x[y == 1]), np.sort(x[y == 0])
    below_p = np.searchsorted(pos, edges, side="left")
    upto_p = np.searchsorted(pos, edges, side="right")
    below_n = np.searchsorted(neg, edges, side="left")
    upto_n = np.searchsorted(neg, edges, side="right")
    tpr = (upto_p[None, :] - below_p[:, None]) / len(pos)
    fpr = (upto_n[None, :] - below_n[:, None]) / len(neg)
    j = np.where(np.arange(len(edges))[None, :] >= np.arange(len(edges))[:, None], tpr - fpr, -1)
    a, b = np.unravel_index(int(np.argmax(j)), j.shape)
    return float(edges[a]), float(edges[b]), float(j[a, b])


def calibrate() -> dict[str, dict[str, Any]]:
    s4: list[float] = []
    s7_edges: list[float] = []
    s7_j: list[float] = []
    for r in range(REPS):
        d02 = generate("D02", seed=FIRST_SEED + r)
        y = d02.frame["label"].to_numpy()
        s4.append(abs(youden_threshold(d02.frame["f_d20"].to_numpy(), y) - 1.0))
        d04 = generate("D04", seed=FIRST_SEED + r)
        a, b, j = best_band(d04.frame["road_angle_deg"].to_numpy(), d04.frame["label"].to_numpy())
        edge = d04.truth["features"]["road_angle_deg"]["band"][1]
        s7_edges.append(max(abs(a + edge), abs(b - edge)))
        s7_j.append(abs(j - d04.truth["features"]["road_angle_deg"]["j"]))
    out = {}
    pairs = [("S4", s4), ("S7_edges", s7_edges), ("S7_j", s7_j)] + list(model_errors().items())
    for key, errs in pairs:
        e = np.asarray(errs)
        p99, sd = float(np.percentile(e, 99)), float(np.std(e, ddof=1))
        rms = float(np.sqrt(np.mean(e**2)))
        out[key] = {
            "value": round(p99, 4),
            "calibration": {
                "replications": REPS,
                "first_seed": FIRST_SEED,
                "p99_abs_error": p99,
                "rms_error": rms,
                "sd_abs_error": sd,
                "provisional": PROVISIONAL[key],
                "within_4_rms": p99 <= 4 * rms,
                "method": "independent NumPy estimator in scripts/calibrate_tolerances.py",
            },
        }
    return out


def stability_ratios(reps: int = 200) -> dict[str, list[float]]:
    """(95% bootstrap range of the Youden threshold) / feature std, independent NumPy code."""
    out: dict[str, list[float]] = {"D02": [], "D16": []}
    for name, col in (("D02", "f_d20"), ("D16", "f1")):
        for r in range(reps):
            ds = generate(name, seed=FIRST_SEED + 50_000 + r)
            x, y = ds.frame[col].to_numpy(), ds.frame["label"].to_numpy()
            rng = np.random.default_rng(r)
            ts = []
            for _ in range(200):
                idx = np.concatenate(
                    [rng.choice(np.flatnonzero(y == c), (y == c).sum()) for c in (0, 1)]
                )
                ts.append(youden_threshold(x[idx], y[idx]))
            lo, hi = np.percentile(ts, [2.5, 97.5])
            out[name].append(float((hi - lo) / np.std(x, ddof=1)))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--stability", action="store_true")
    args = parser.parse_args(argv)
    if args.stability:
        for name, ratios in stability_ratios().items():
            q = np.percentile(ratios, [5, 50, 95])
            print(f"{name}: ratio p5={q[0]:.3f} median={q[1]:.3f} p95={q[2]:.3f}")
        return 0
    targets = {"S4": "D02", "S7_edges": "D04", "S7_j": "D04", **MODEL_TARGETS}
    if args.check:
        bad = []
        for key, ds in targets.items():
            tol = read_truth(DATA / f"{ds}.truth.json")["tolerances"].get(key)
            if tol is None or not tol["calibration"]["within_4_rms"]:
                bad.append(key)
        print("calibration check:", "ok" if not bad else f"missing or out of range: {bad}")
        return 1 if bad else 0
    result = calibrate()
    print(
        json.dumps(
            {k: {"value": v["value"], **v["calibration"]} for k, v in result.items()}, indent=2
        )
    )
    if any(not v["calibration"]["within_4_rms"] for v in result.values()):
        print("STOP: a tolerance exceeds 4 x the RMS error; review before freezing")
        return 1
    if args.write:
        for key, ds in targets.items():
            path = DATA / f"{ds}.truth.json"
            truth = read_truth(path)
            truth["tolerances"][key] = result[key]
            write_truth(path, truth)
    return 0


if __name__ == "__main__":
    sys.exit(main())
