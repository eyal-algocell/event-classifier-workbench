"""M3-T21: contextual warnings (REQ-6.4-01, 03, 05)."""

from __future__ import annotations

from ecw.core.warnings import in_sample, prevalence_mismatch_warning, small_counts


def test_small_counts() -> None:
    w = small_counts(n_pos=29, n_neg=500, tpr_ci=(0.74, 0.97))
    assert w is not None and w.key == "small_counts" and w.severity == "warning"
    assert w.text == "These numbers are uncertain; the 95% range for TPR is 0.74–0.97."
    assert w.attaches_to == "metrics"
    assert small_counts(n_pos=30, n_neg=30, tpr_ci=(0.7, 0.9)) is None
    assert small_counts(n_pos=300, n_neg=12, tpr_ci=(0.7, 0.9)) is not None


def test_in_sample() -> None:
    w = in_sample()
    assert w.key == "in_sample"
    assert w.text == "In-sample result; expect lower performance on new data."


def test_prevalence_mismatch() -> None:
    w = prevalence_mismatch_warning(0.15, 0.05, precision_data=0.8, precision_deploy=0.55)
    assert w is not None and w.key == "prevalence_mismatch"
    assert w.details == {
        "precision_data": 0.8,
        "precision_deployment": 0.55,
        "prevalence_data": 0.15,
        "prevalence_deployment": 0.05,
    }
    assert prevalence_mismatch_warning(0.15, 0.08, precision_data=0.8, precision_deploy=0.7) is None


def test_accuracy_trap() -> None:
    from ecw.core.warnings import accuracy_trap

    w = accuracy_trap(0.01)
    assert w is not None and w.key == "accuracy_trap" and w.attaches_to == "accuracy"
    assert w.text == 'Accuracy is misleading here: always saying "false" scores 99.0%.'
    assert accuracy_trap(0.5) is None
    assert accuracy_trap(0.10) is None and accuracy_trap(0.099) is not None
    assert accuracy_trap(0.95).text.endswith('always saying "true" scores 95.0%.')  # type: ignore[union-attr]
