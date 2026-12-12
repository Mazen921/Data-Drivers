"""Statistical utilities for the FAERS dashboard.

These are signal-screening calculations, not estimates of clinical risk or
causality. Counts are report counts within the supplied dataset universe.
"""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np
from scipy.stats import chi2 as chi2_dist
from scipy.special import digamma, polygamma


def disproportionality(a, b, c, d):
    """Return PRR, ROR, 95% ROR CI, Pearson chi-square and Evans flag.

    A 0.5 continuity correction is applied to all four cells only when any
    cell is zero. The Evans-style flag is a screening threshold, not a
    clinical conclusion.
    """
    a, b, c, d = (np.asarray(x, dtype=float) for x in (a, b, c, d))
    n = a + b + c + d
    zero = (a == 0) | (b == 0) | (c == 0) | (d == 0)
    k = np.where(zero, 0.5, 0.0)
    a_, b_, c_, d_ = a + k, b + k, c + k, d + k

    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        prr = (a_ / (a_ + b_)) / (c_ / (c_ + d_))
        ror = (a_ * d_) / (b_ * c_)
        se = np.sqrt(1 / a_ + 1 / b_ + 1 / c_ + 1 / d_)
        lo = np.exp(np.log(ror) - 1.96 * se)
        hi = np.exp(np.log(ror) + 1.96 * se)
        denom = (a + b) * (c + d) * (a + c) * (b + d)
        chi2 = np.where(
            denom > 0,
            n * (a * d - b * c) ** 2 / np.where(denom > 0, denom, 1),
            0.0,
        )

    # Keep outputs finite for empty/degenerate tables.
    prr = np.nan_to_num(prr, nan=0.0, posinf=np.inf, neginf=0.0)
    ror = np.nan_to_num(ror, nan=0.0, posinf=np.inf, neginf=0.0)
    lo = np.nan_to_num(lo, nan=0.0, posinf=np.inf, neginf=0.0)
    hi = np.nan_to_num(hi, nan=0.0, posinf=np.inf, neginf=0.0)
    chi2 = np.nan_to_num(chi2, nan=0.0, posinf=np.inf, neginf=0.0)
    signal = (a >= 3) & (prr >= 2) & (chi2 >= 4)
    return prr, ror, lo, hi, chi2, signal


def benjamini_hochberg(p_values: Iterable[float]) -> np.ndarray:
    """Benjamini-Hochberg adjusted p-values, preserving the input order."""
    p = np.asarray(list(p_values), dtype=float)
    if p.size == 0:
        return np.asarray([], dtype=float)
    p = np.where(np.isfinite(p), np.clip(p, 0.0, 1.0), 1.0)
    order = np.argsort(p)
    ranked = p[order]
    m = len(p)
    adjusted_sorted = ranked * m / np.arange(1, m + 1, dtype=float)
    adjusted_sorted = np.minimum.accumulate(adjusted_sorted[::-1])[::-1]
    adjusted = np.empty_like(adjusted_sorted)
    adjusted[order] = np.clip(adjusted_sorted, 0.0, 1.0)
    return adjusted


def bayesian_ic(a, b, c, d, prior: float = 0.5):
    """Approximate Bayesian information component and lower 95% bound.

    Uses a symmetric Dirichlet prior over the four cells and a normal
    approximation to the posterior IC distribution. This is a transparent
    shrinkage measure; it is not a full WHO-UMC BCPNN implementation.
    Returns base-2 IC and its approximate lower 95% bound (IC025).
    """
    a, b, c, d = (np.asarray(x, dtype=float) for x in (a, b, c, d))
    n = a + b + c + d
    row = a + b
    col = a + c
    alpha0 = 4.0 * prior

    ic_ln = (
        digamma(a + prior)
        - digamma(row + 2.0 * prior)
        - digamma(col + 2.0 * prior)
        + digamma(n + alpha0)
    )
    variance = (
        polygamma(1, a + prior)
        + polygamma(1, row + 2.0 * prior)
        + polygamma(1, col + 2.0 * prior)
        - polygamma(1, n + alpha0)
    )
    variance = np.maximum(np.asarray(variance, dtype=float), 0.0)
    scale = np.log(2.0)
    ic = np.asarray(ic_ln, dtype=float) / scale
    ic025 = (np.asarray(ic_ln, dtype=float) - 1.96 * np.sqrt(variance)) / scale
    return ic, ic025


def mantel_haenszel_summary(tables: Sequence[Sequence[float]]):
    """Common MH odds ratio and CMH test for a list of [a,b,c,d] strata.

    Each stratum table is [[exposed+event, exposed-no-event],
    [unexposed+event, unexposed-no-event]]. Empty or single-report strata are
    ignored. The two-sided CMH p-value tests a common odds ratio of one.
    """
    usable = []
    for cells in tables:
        if len(cells) != 4:
            raise ValueError("Each stratum must contain [a, b, c, d].")
        a, b, c, d = (float(x) for x in cells)
        n = a + b + c + d
        if n > 1:
            usable.append((a, b, c, d, n))
    if len(usable) < 2:
        return None

    numerator = sum(a * d / n for a, b, c, d, n in usable)
    denominator = sum(b * c / n for a, b, c, d, n in usable)
    if denominator == 0:
        mh_or = float("inf") if numerator > 0 else 1.0
    else:
        mh_or = numerator / denominator

    score = 0.0
    variance = 0.0
    for a, b, c, d, n in usable:
        row1, row2 = a + b, c + d
        col1, col2 = a + c, b + d
        expected = row1 * col1 / n
        score += a - expected
        if n > 1:
            variance += (row1 * row2 * col1 * col2) / (n * n * (n - 1))

    statistic = (score * score / variance) if variance > 0 else 0.0
    p_value = float(chi2_dist.sf(statistic, df=1)) if variance > 0 else 1.0
    return {
        "mh_or": float(mh_or),
        "cmh_chi2": float(statistic),
        "p_value": p_value,
        "strata": len(usable),
    }
