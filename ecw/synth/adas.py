"""D17 adas_like_mix and D18 large_perf (spec §12.2).

Forty features with ADAS-style names and units. Each feature is an affine map
``x = offset + scale · z`` of a latent ``z`` whose class-conditional law is known, so
analytical AUCs are those of the latent (a positive affine map does not change AUC):

- 5 informative: z ~ N(d', 1) vs N(0, 1), d' = 0.5 … 2.5
- 1 inverted:    d' = -1.2 (lower values indicate a true event)
- 1 band:        z ~ N(0, 0.5²) vs N(0, 2²) (as D04)
- 1 redundant pair: z₁ with d' = 1.0, z₂ = z₁ + N(0, 0.2²)
- 1 suppressor pair: mean shift (1, 0), within-class correlation 0.8 (as D07)
- 29 noise:      z ~ N(0, 1) in both classes

2% of rows miss one feature value each (row and feature chosen at random), so 98% of
rows stay complete for multi-feature models.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from ecw.synth import truth_math as tm
from ecw.synth.registry import LABEL, register

Result = tuple[pd.DataFrame, dict[str, Any]]
MISSING_ROW_SHARE = 0.02


@dataclass(frozen=True)
class Feature:
    name: str
    kind: str
    d_prime: float  # mean of z for positives (0 for band and noise)
    scale: float
    offset: float


INFORMATIVE = [
    Feature("lead_decel_mps2", "informative", 2.5, 1.2, 2.0),
    Feature("closing_speed_mps", "informative", 2.0, 3.0, 8.0),
    Feature("brake_pressure_bar", "informative", 1.5, 10.0, 40.0),
    Feature("lateral_offset_m", "informative", 1.0, 0.4, 0.0),
    Feature("yaw_rate_dps", "informative", 0.5, 2.0, 0.0),
]
INVERTED = Feature("ttc_s", "inverted", -1.2, 1.0, 4.0)
BAND = Feature("road_angle_deg", "band", 0.0, 1.0, 0.0)
REDUNDANT = [
    Feature("obj_height_m", "redundant", 1.0, 0.3, 1.5),
    Feature("obj_height_radar_m", "redundant", 1.0, 0.3, 1.5),
]
SUPPRESSOR = [
    Feature("lane_curv_cam_1pkm", "suppressor", 1.0, 0.5, 0.0),
    Feature("lane_curv_map_1pkm", "suppressor", 0.0, 0.5, 0.0),
]
NOISE_NAMES = [
    "ambient_temp_c",
    "wiper_rate_hz",
    "cabin_noise_db",
    "sun_elev_deg",
    "ego_speed_kph",
    "steer_angle_deg",
    "throttle_pct",
    "lane_width_m",
    "cam_exposure_ms",
    "lidar_pts_idx",
    "radar_rcs_db",
    "gps_hdop_idx",
    "road_grip_pct",
    "illum_lux",
    "tire_press_bar",
    "fog_density_pct",
    "obj_track_age_s",
    "frame_jitter_ms",
    "pitch_rate_dps",
    "roll_rate_dps",
    "hood_vib_hz",
    "bbox_width_px",
    "bbox_height_px",
    "class_score_pct",
    "map_age_s",
    "headway_var_s",
    "cpu_load_pct",
    "can_latency_ms",
    "seat_load_n",
]
NOISE = [Feature(n, "noise", 0.0, 1.0, 0.0) for n in NOISE_NAMES]
FEATURES: list[Feature] = [*INFORMATIVE, INVERTED, BAND, *REDUNDANT, *SUPPRESSOR, *NOISE]
REDUNDANT_NOISE_SD = 0.2
SUPPRESSOR_RHO = 0.8


def _latent(rng: np.random.Generator, y: np.ndarray) -> dict[str, np.ndarray]:
    n = len(y)
    pos = y == 1
    z: dict[str, np.ndarray] = {}
    for f in [*INFORMATIVE, INVERTED, *NOISE]:
        z[f.name] = rng.normal(0.0, 1.0, n) + np.where(pos, f.d_prime, 0.0)
    z[BAND.name] = rng.normal(0.0, 1.0, n) * np.where(pos, 0.5, 2.0)
    r1 = rng.normal(0.0, 1.0, n) + np.where(pos, REDUNDANT[0].d_prime, 0.0)
    z[REDUNDANT[0].name] = r1
    z[REDUNDANT[1].name] = r1 + rng.normal(0.0, REDUNDANT_NOISE_SD, n)
    cov = np.array([[1.0, SUPPRESSOR_RHO], [SUPPRESSOR_RHO, 1.0]])
    s = rng.multivariate_normal(np.zeros(2), cov, n, method="cholesky")
    z[SUPPRESSOR[0].name] = s[:, 0] + np.where(pos, SUPPRESSOR[0].d_prime, 0.0)
    z[SUPPRESSOR[1].name] = s[:, 1]
    return z


def _feature_truth() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    band = tm.same_mean_band(sigma_pos=0.5, sigma_neg=2.0)
    for f in FEATURES:
        info: dict[str, Any] = {"kind": f.kind, "scale": f.scale, "offset": f.offset}
        if f.kind == "band":
            info |= {
                "direction": "band_inside",
                "single_threshold_auc": 0.5,
                "band_score_auc": tm.band_score_auc(0.5, 2.0),
                "j": band.j,
                "band": [f.offset - f.scale * band.edge, f.offset + f.scale * band.edge],
                "tpr": band.tpr,
                "fpr": band.fpr,
            }
        elif f.name == REDUNDANT[1].name:
            d = f.d_prime / math.sqrt(1.0 + REDUNDANT_NOISE_SD**2)
            info |= {
                "direction": "upper",
                "d_prime": d,
                "auc": tm.auc_equal_variance(d),
                "threshold": f.offset + f.scale * f.d_prime / 2.0,
            }
        else:
            d = f.d_prime
            info |= {
                "direction": "lower" if d < 0 else "upper",
                "d_prime": d,
                "auc": tm.auc_equal_variance(abs(d)),
                "threshold": f.offset + f.scale * d / 2.0,
            }
        out[f.name] = info
    return out


def _bayes_direction() -> tuple[dict[str, float], float]:
    """Σ⁻¹·Δμ over the Gaussian features (all but the band), in raw units."""
    gaussian = [f for f in FEATURES if f.kind != "band"]
    index = {f.name: i for i, f in enumerate(gaussian)}
    k = len(gaussian)
    cov = np.eye(k)
    r0, r1 = index[REDUNDANT[0].name], index[REDUNDANT[1].name]
    cov[r0, r1] = cov[r1, r0] = 1.0
    cov[r1, r1] = 1.0 + REDUNDANT_NOISE_SD**2
    s0, s1 = index[SUPPRESSOR[0].name], index[SUPPRESSOR[1].name]
    cov[s0, s1] = cov[s1, s0] = SUPPRESSOR_RHO
    shift = np.array([f.d_prime for f in gaussian])
    shift[r1] = REDUNDANT[0].d_prime
    delta, w_latent = tm.mahalanobis(shift, cov)
    w_raw = np.array([w / f.scale for w, f in zip(w_latent, gaussian, strict=True)])
    w_raw = w_raw / np.linalg.norm(w_raw)
    return {f.name: float(w) for f, w in zip(gaussian, w_raw, strict=True)}, tm.auc_mahalanobis(
        delta
    )


def _build(rng: np.random.Generator, n_pos: int, n_neg: int) -> Result:
    y = np.concatenate([np.ones(n_pos, dtype=np.int64), np.zeros(n_neg, dtype=np.int64)])
    z = _latent(rng, y)
    x = np.column_stack([f.offset + f.scale * z[f.name] for f in FEATURES])
    rows = rng.choice(x.shape[0], size=round(MISSING_ROW_SHARE * x.shape[0]), replace=False)
    x[rows, rng.integers(0, x.shape[1], size=len(rows))] = np.nan
    frame = pd.DataFrame(x, columns=[f.name for f in FEATURES])
    frame[LABEL] = y
    direction, linear_auc = _bayes_direction()
    best = max(INFORMATIVE, key=lambda f: f.d_prime)
    truth = {
        "features": _feature_truth(),
        "missing_row_share": MISSING_ROW_SHARE,
        "complete_row_share": 1.0 - MISSING_ROW_SHARE,
        "best_feature": best.name,
        "tpr_at_fpr_0.01": tm.tpr_at_fpr_equal_variance(best.d_prime, 0.01),
        "bayes_linear_direction": direction,
        "bayes_linear_auc": linear_auc,
        "expected": {"warnings": ["V5", "V12"]},
    }
    return frame, truth


@register(
    "D17",
    "adas_like_mix",
    n=8000,
    prevalence=0.15,
    demonstrates="Main walkthrough dataset, end-to-end demo",
)
def d17(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    return _build(rng, n_pos, n_neg)


@register(
    "D18",
    "large_perf",
    n=100_000,
    prevalence=0.10,
    demonstrates="Performance tests (10x the expected size)",
)
def d18(rng: np.random.Generator, n_pos: int, n_neg: int, /) -> Result:
    return _build(rng, n_pos, n_neg)
