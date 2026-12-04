import numpy as np

from faers_stats import (
    bayesian_ic,
    benjamini_hochberg,
    disproportionality,
    mantel_haenszel_summary,
)


def test_disproportionality_matches_hand_calculated_table():
    # 2x2 table: a=30, b=70, c=10, d=90
    prr, ror, lo, hi, chi2, signal = disproportionality([30], [70], [10], [90])
    assert np.isclose(prr[0], 3.0)
    assert np.isclose(ror[0], (30 * 90) / (70 * 10))
    assert lo[0] < ror[0] < hi[0]
    assert chi2[0] > 0
    assert bool(signal[0]) is True


def test_zero_cell_correction_is_finite():
    values = disproportionality([0], [12], [4], [80])
    for value in values[:5]:
        assert np.isfinite(value[0])


def test_benjamini_hochberg_adjustment_is_bounded_and_monotone_by_rank():
    p = np.array([0.04, 0.001, 0.02, 0.8])
    q = benjamini_hochberg(p)
    assert np.all(q >= p)
    assert np.all((q >= 0) & (q <= 1))
    order = np.argsort(p)
    assert np.all(np.diff(q[order]) >= -1e-12)


def test_bayesian_ic_shrinks_and_returns_finite_values():
    ic, ic025 = bayesian_ic([30], [70], [10], [90])
    assert np.isfinite(ic[0])
    assert np.isfinite(ic025[0])
    assert ic025[0] <= ic[0]


def test_mantel_haenszel_uses_multiple_strata():
    result = mantel_haenszel_summary([
        [12, 28, 8, 52],
        [18, 42, 10, 70],
    ])
    assert result is not None
    assert result["strata"] == 2
    assert result["mh_or"] > 0
    assert 0 <= result["p_value"] <= 1
