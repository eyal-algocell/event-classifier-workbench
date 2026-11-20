"""Two-feature view (spec §8.7): scatter coloured by class, the model's decision boundary
(a line for linear models, step regions for rules), and manual boundaries in expert mode.
Above about 5,000 points the scatter becomes per-class density contours."""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray

from ecw.core.deploy import LinearModel, Term
from ecw.core.preprocess import Transform
from ecw.core.rule_model import Condition, RuleModel

DENSITY_ABOVE = 5000
GRID = 64


def _rows(
    names: list[str],
    fx: str,
    fy: str,
    xs: NDArray[np.float64],
    ys: NDArray[np.float64],
    medians: dict[str, float],
) -> NDArray[np.float64]:
    R = np.empty((len(xs), len(names)))
    for j, n in enumerate(names):
        R[:, j] = xs if n == fx else ys if n == fy else medians[n]
    return R


def _straight(model: LinearModel, fx: str, fy: str) -> bool:
    """True when the score is linear in (fx, fy) with the other features held fixed."""
    for f in (fx, fy):
        if f in model.transforms and model.transforms[f].kind != "identity":
            return False
    for t in model.terms:
        if t.kind == "square" and t.features[0] in (fx, fy):
            return False
        if t.kind == "product" and {fx, fy} <= set(t.features):
            return False
    return True


def _contour(
    g: Any, xr: tuple[float, ...], yr: tuple[float, ...], grid: int = GRID
) -> list[list[list[float]]]:
    """Segments of the curve g(x, y) = 0 over the view (marching squares); each crossing is
    refined by bisection on g along its cell edge, so endpoints lie on the boundary."""
    gx = np.linspace(xr[0], xr[1], grid + 1)
    gy = np.linspace(yr[0], yr[1], grid + 1)
    PX, PY = np.meshgrid(gx, gy, indexing="ij")
    pos = (g(PX.ravel(), PY.ravel()) >= 0).reshape(PX.shape)

    def crossings(
        ax: NDArray[np.float64],
        ay: NDArray[np.float64],
        bx: NDArray[np.float64],
        by: NDArray[np.float64],
        a_pos: NDArray[np.bool_],
    ) -> NDArray[np.float64]:
        lo_x, lo_y, hi_x, hi_y = ax.copy(), ay.copy(), bx.copy(), by.copy()
        for _ in range(60):
            mx, my = (lo_x + hi_x) / 2, (lo_y + hi_y) / 2
            same = (g(mx, my) >= 0) == a_pos
            lo_x, lo_y = np.where(same, mx, lo_x), np.where(same, my, lo_y)
            hi_x, hi_y = np.where(same, hi_x, mx), np.where(same, hi_y, my)
        return np.column_stack([(lo_x + hi_x) / 2, (lo_y + hi_y) / 2])

    # horizontal edges (i, j)-(i+1, j) and vertical edges (i, j)-(i, j+1)
    h = pos[:-1, :] != pos[1:, :]
    v = pos[:, :-1] != pos[:, 1:]
    hi_, hj = np.nonzero(h)
    vi, vj = np.nonzero(v)
    hp = crossings(gx[hi_], gy[hj], gx[hi_ + 1], gy[hj], pos[hi_, hj])
    vp = crossings(gx[vi], gy[vj], gx[vi], gy[vj + 1], pos[vi, vj])
    hpt = {(int(i), int(j)): hp[k] for k, (i, j) in enumerate(zip(hi_, hj, strict=True))}
    vpt = {(int(i), int(j)): vp[k] for k, (i, j) in enumerate(zip(vi, vj, strict=True))}
    segs: list[list[list[float]]] = []
    for i in range(grid):
        for j in range(grid):
            e = {
                "b": hpt.get((i, j)),
                "t": hpt.get((i, j + 1)),
                "l": vpt.get((i, j)),
                "r": vpt.get((i + 1, j)),
            }
            have = [k for k in "btlr" if e[k] is not None]
            if len(have) == 2:
                pairs = [(have[0], have[1])]
            elif len(have) == 4:  # saddle: decide by the cell centre
                cx = np.array([(gx[i] + gx[i + 1]) / 2])
                cy = np.array([(gy[j] + gy[j + 1]) / 2])
                centre_like_00 = bool(g(cx, cy)[0] >= 0) == bool(pos[i, j])
                pairs = [("b", "r"), ("t", "l")] if centre_like_00 else [("b", "l"), ("t", "r")]
            else:
                continue
            for a, b in pairs:
                pa, pb = e[a], e[b]
                assert pa is not None and pb is not None
                segs.append([[float(pa[0]), float(pa[1])], [float(pb[0]), float(pb[1])]])
    return segs


def two_feature_view(
    model: Any, X: NDArray[np.float64], y: NDArray[np.int8], fx: str, fy: str, names: list[str]
) -> dict[str, Any]:
    ix, iy = names.index(fx), names.index(fy)
    x, yv = X[:, ix], X[:, iy]
    ok = ~np.isnan(x) & ~np.isnan(yv)
    if not ok.any():
        raise ValueError(f"no row has both features present ({fx}, {fy})")
    xr = tuple(float(v) for v in np.percentile(x[ok], [0.5, 99.5]))
    yr = tuple(float(v) for v in np.percentile(yv[ok], [0.5, 99.5]))
    medians = {n: float(np.nanmedian(X[:, j])) for j, n in enumerate(names)}
    held = {n: medians[n] for n in names if n not in (fx, fy)}
    model_names = list(getattr(model, "features", names))
    out: dict[str, Any] = {"x": fx, "y": fy, "x_range": xr, "y_range": yr, "held_at_median": held}

    def predict_xy(px: NDArray[np.float64], py: NDArray[np.float64]) -> NDArray[np.bool_]:
        return np.asarray(model.predict(_rows(model_names, fx, fy, px, py, medians)))

    if int(ok.sum()) <= DENSITY_ABOVE:
        pred = predict_xy(x[ok], yv[ok])
        out["points"] = [
            [float(a), float(b), int(c), bool(p == (c == 1))]
            for a, b, c, p in zip(x[ok], yv[ok], y[ok], pred, strict=True)
        ]
        out["density"] = None
    else:
        ex = np.linspace(xr[0], xr[1], GRID + 1)
        ey = np.linspace(yr[0], yr[1], GRID + 1)
        pos = np.histogram2d(x[ok & (y == 1)], yv[ok & (y == 1)], bins=[ex, ey])[0]
        neg = np.histogram2d(x[ok & (y == 0)], yv[ok & (y == 0)], bins=[ex, ey])[0]
        top = max(pos.max(), neg.max(), 1.0)
        out["points"] = None
        out["density"] = {
            "pos": pos.tolist(),
            "neg": neg.tolist(),
            "levels": [float(top * q) for q in (0.1, 0.3, 0.5, 0.7, 0.9)],
        }
    if isinstance(model, LinearModel) and not _straight(model, fx, fy):

        def g(px: NDArray[np.float64], py: NDArray[np.float64]) -> NDArray[np.float64]:
            rows = _rows(model_names, fx, fy, px, py, medians)
            return np.asarray(model.score(rows) - model.threshold, dtype=np.float64)

        out["boundary"] = {"kind": "contour", "segments": _contour(g, xr, yr)}
    elif isinstance(model, LinearModel):

        def f(px: float, py: float) -> float:
            row = _rows(model_names, fx, fy, np.array([px]), np.array([py]), medians)
            return float(model.score(row)[0])

        a = f(0.0, 0.0)
        bx, by = f(1.0, 0.0) - a, f(0.0, 1.0) - a
        t = model.threshold
        pts = []
        for xv in xr:  # where the line meets the left and right edges
            if by != 0:
                yy = (t - a - bx * xv) / by
                if yr[0] <= yy <= yr[1]:
                    pts.append((xv, yy))
        for yy in yr:
            if bx != 0:
                xv = (t - a - by * yy) / bx
                if xr[0] <= xv <= xr[1]:
                    pts.append((xv, yy))
        pts = sorted(set(pts))
        out["boundary"] = {"kind": "line", "segment": [list(p) for p in pts[:1] + pts[-1:]]}
    elif isinstance(model, RuleModel):
        rects = []
        for clause in model.clauses:
            xlo, xhi, ylo, yhi = xr[0], xr[1], yr[0], yr[1]
            keep = True
            for c in clause:
                if c.feature == fx:
                    xlo, xhi = (
                        (max(xlo, c.threshold), xhi)
                        if c.op in (">", ">=")
                        else (xlo, min(xhi, c.threshold))
                    )
                elif c.feature == fy:
                    ylo, yhi = (
                        (max(ylo, c.threshold), yhi)
                        if c.op in (">", ">=")
                        else (ylo, min(yhi, c.threshold))
                    )
                else:
                    keep &= bool(c.holds(np.array([held.get(c.feature, np.nan)]))[0])
            if keep and xlo < xhi and ylo < yhi:
                rects.append([[xlo, xhi], [ylo, yhi]])
        out["boundary"] = {"kind": "rectangles", "rectangles": rects}
    return out


def manual_line(
    p1: tuple[float, float],
    p2: tuple[float, float],
    *,
    positive_side: tuple[float, float],
    features: tuple[str, str],
) -> LinearModel:
    """A linear model whose boundary passes through two dragged points (spec §8.7)."""
    (x1, y1), (x2, y2) = p1, p2
    nx, ny = y2 - y1, -(x2 - x1)
    if nx * (positive_side[0] - x1) + ny * (positive_side[1] - y1) < 0:
        nx, ny = -nx, -ny
    f1, f2 = features
    return LinearModel(
        features,
        {f1: Transform.identity(), f2: Transform.identity()},
        {f1: float("nan"), f2: float("nan")},
        (Term("linear", (f1,), nx), Term("linear", (f2,), ny)),
        -(nx * x1 + ny * y1),
        0.0,
        {"manual": True},
    )


def manual_rule(
    f1: str, op1: str, t1: float, f2: str, op2: str, t2: float, *, combine: str = "AND"
) -> RuleModel:
    c1, c2 = Condition(f1, op1, t1), Condition(f2, op2, t2)
    clauses = [[c1, c2]] if combine == "AND" else [[c1], [c2]]
    return RuleModel(clauses, (f1, f2))
