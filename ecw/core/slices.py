"""Slices (spec §9.4): where the classifier fails.

v1 slices by the deciles of one feature (``FeatureQuantiles``); metadata slices (v2) can
be added as another :class:`SliceProvider` without changing callers. Each slice reports
n, prevalence, and TPR / FPR with Wilson 95% CIs (the M4 intervals). TPR is flagged when
its CI lies entirely below the overall TPR, FPR when its CI lies entirely above the
overall FPR (N40). Slices with fewer than 20 events of either class are greyed and never
flagged. Flagged slices sort first.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray

from ecw.core.ci import wilson
from ecw.core.format import format_sig3

MIN_CLASS = 20
DECILES = np.linspace(0.1, 0.9, 9)


@runtime_checkable
class SliceProvider(Protocol):
    def slices(
        self, X: NDArray[np.float64], names: list[str]
    ) -> list[tuple[str, NDArray[np.bool_], float, float]]:
        """(label, row mask, low, high) for each slice."""
        ...


@dataclass(frozen=True)
class FeatureQuantiles:
    feature: str

    def slices(
        self, X: NDArray[np.float64], names: list[str]
    ) -> list[tuple[str, NDArray[np.bool_], float, float]]:
        x = np.asarray(X[:, names.index(self.feature)], dtype=np.float64)
        present = ~np.isnan(x)
        if not present.any():
            return []
        # x <= edge[k] goes to slice k, so equal values always share a slice; coinciding
        # deciles collapse and fewer slices are reported
        edges = np.unique(np.quantile(x[present], DECILES))
        idx = np.full(len(x), -1)
        idx[present] = np.searchsorted(edges, x[present], side="left")
        out = []
        for k in range(len(edges) + 1):
            m = idx == k
            if not m.any():
                continue
            lo, hi = float(x[m].min()), float(x[m].max())
            label = f"{self.feature} {format_sig3(lo)}–{format_sig3(hi)}"
            out.append((label, m, lo, hi))
        return out


def slice_table(
    provider: SliceProvider,
    X: NDArray[np.float64],
    names: list[str],
    y: NDArray[np.int8],
    pred: NDArray[np.bool_],
) -> list[dict[str, Any]]:
    y = np.asarray(y)
    pred = np.asarray(pred, dtype=bool)
    pos, neg = y == 1, y != 1
    overall_tpr = float((pred & pos).sum() / pos.sum()) if pos.any() else float("nan")
    overall_fpr = float((pred & neg).sum() / neg.sum()) if neg.any() else float("nan")
    rows = []
    for order, (label, m, lo, hi) in enumerate(provider.slices(X, names)):
        n_pos, n_neg = int((m & pos).sum()), int((m & neg).sum())
        tp, fp = int((m & pos & pred).sum()), int((m & neg & pred).sum())
        tlo, thi = wilson(tp, n_pos)
        flo, fhi = wilson(fp, n_neg)
        greyed = n_pos < MIN_CLASS or n_neg < MIN_CLASS
        n = int(m.sum())
        rows.append(
            {
                "label": label,
                "low": lo,
                "high": hi,
                "n": n,
                "n_pos": n_pos,
                "n_neg": n_neg,
                "prevalence": n_pos / n,
                "tpr": tp / n_pos if n_pos else float("nan"),
                "tpr_ci": (float(tlo), float(thi)),
                "fpr": fp / n_neg if n_neg else float("nan"),
                "fpr_ci": (float(flo), float(fhi)),
                "tpr_flag": bool(not greyed and float(thi) < overall_tpr),
                "fpr_flag": bool(not greyed and float(flo) > overall_fpr),
                "greyed": greyed,
                "order": order,
            }
        )
    rows.sort(key=lambda r: (not (r["tpr_flag"] or r["fpr_flag"]), r["order"]))
    return rows
