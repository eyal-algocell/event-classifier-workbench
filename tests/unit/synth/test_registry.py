"""M1-T01: generator framework (REQ-12.1-01)."""

from __future__ import annotations

import pandas as pd
import pytest

from ecw.synth import NotInThisVersion, generate, registered_ids


def test_generate_is_deterministic() -> None:
    a = generate("D02", n=500)
    b = generate("D02", n=500)
    pd.testing.assert_frame_equal(a.frame, b.frame)


def test_seed_changes_data() -> None:
    a = generate("D02", n=500, seed=1)
    b = generate("D02", n=500, seed=2)
    assert not a.frame.equals(b.frame)


def test_datasets_use_independent_streams() -> None:
    # Same seed, different datasets: D01's first column is not D02's.
    a = generate("D01", n=200).frame.iloc[:, 0].to_numpy()
    b = generate("D02", n=200).frame.iloc[:, 0].to_numpy()
    assert not (a == b).all()


def test_exact_class_counts() -> None:
    ds = generate("D02", n=1000, prevalence=0.3)
    assert int((ds.frame[ds.label_column] == 1).sum()) == 300
    assert len(ds.frame) == 1000


def test_rows_are_shuffled() -> None:
    labels = generate("D02", n=1000).frame["label"].to_numpy()
    assert labels[:500].sum() not in (0, 500)


def test_truth_carries_generation_metadata() -> None:
    ds = generate("D02", n=800, prevalence=0.25, seed=5)
    t = ds.truth
    assert (t["id"], t["n"], t["prevalence"], t["seed"]) == ("D02", 800, 0.25, 5)
    assert t["name"] == "gaussian_ladder"


def test_unknown_id_raises() -> None:
    with pytest.raises(KeyError, match="D99"):
        generate("D99")


@pytest.mark.parametrize("dataset_id", ["D14", "D15"])
def test_v2_ids_not_registered(dataset_id: str) -> None:
    with pytest.raises(NotInThisVersion):
        generate(dataset_id)
    assert dataset_id not in registered_ids()


def test_invalid_prevalence_rejected() -> None:
    with pytest.raises(ValueError, match="prevalence"):
        generate("D02", n=100, prevalence=1.0)
    with pytest.raises(ValueError, match="both classes"):
        generate("D02", n=10, prevalence=0.01)


# --- M1 review fixes -----------------------------------------------------------------


def test_unknown_parameter_rejected() -> None:
    with pytest.raises(TypeError, match="sep"):
        generate("D01", sep=9.0)


@pytest.mark.parametrize("dataset_id", ["D02", "D04", "D06", "D09", "D13", "D17"])
def test_datasets_without_parameters_reject_any(dataset_id: str) -> None:
    with pytest.raises(TypeError):
        generate(dataset_id, separation=2.0)


@pytest.mark.parametrize(("dataset_id", "default"), [("D01", 4.0), ("D03", 1.5), ("D16", 1.0)])
def test_separation_parameter_changes_data_and_truth(dataset_id: str, default: float) -> None:
    from scipy import stats

    base = generate(dataset_id, n=4000, prevalence=0.5)
    wide = generate(dataset_id, n=4000, prevalence=0.5, separation=2.5)
    assert base.truth["params"] == {} and wide.truth["params"] == {"separation": 2.5}
    f = wide.truth["features"]["f1"]
    assert abs(f["d_prime"]) == 2.5 and abs(base.truth["features"]["f1"]["d_prime"]) == default
    assert f["auc"] == pytest.approx(stats.norm.cdf(2.5 / 2**0.5), abs=1e-12)
    x, y = wide.frame["f1"], wide.frame["label"]
    gap = abs(float(x[y == 1].mean() - x[y == 0].mean()))
    assert abs(gap - 2.5) < 4 * (2 / 2000) ** 0.5
