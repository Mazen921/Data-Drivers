"""Additional FAERS dashboard analytics and UI pages.

All counts are report-level unless explicitly labelled as source/drug rows.
The module is defensive: optional columns may be absent in uploaded extracts.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Optional
import base64
import html
import json
import re
import zlib
from urllib.parse import quote

import requests

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
try:
    import streamlit as st
    import streamlit.components.v1 as components
except ImportError:  # Pure analytics remain testable without the Streamlit runtime.
    st = None
    components = None
from scipy.stats import chi2 as chi2_dist

from faers_stats import bayesian_ic, benjamini_hochberg, disproportionality
from faers_data import row_indicates_serious


SERIOUS_CODES = {
    "DE", "LT", "HO", "DS", "CA", "RI", "OT",
    "DEATH", "LIFE THREATENING", "HOSPITALIZATION", "HOSPITALISATION",
    "DISABILITY", "CONGENITAL ANOMALY", "REQUIRED INTERVENTION", "OTHER SERIOUS",
}
SERIOUS_SEVERITY = {"SERIOUS", "FATAL", "DEATH", "LIFE-THREATENING"}
# Drug-visual metadata shared by module-level render helpers. Keep these at
# module scope: `_rows_for_selected_drug`, `_resolve_active_ingredient`, and
# the molecular parsers execute outside `render_multi_comparison`.
_BRAND_TO_GENERIC = {
    "keytruda": "pembrolizumab", "ozempic": "semaglutide", "wegovy": "semaglutide",
    "rybelsus": "semaglutide", "enhertu": "trastuzumab deruxtecan", "herceptin": "trastuzumab",
    "perjeta": "pertuzumab", "opdivo": "nivolumab", "mounjaro": "tirzepatide",
    "zepbound": "tirzepatide", "humira": "adalimumab", "dupixent": "dupilumab",
    "skyrizi": "risankizumab", "stelara": "ustekinumab", "entyvio": "vedolizumab",
    "remicade": "infliximab", "cosentyx": "secukinumab", "xolair": "omalizumab",
    "tecentriq": "atezolizumab", "imfinzi": "durvalumab", "yervoy": "ipilimumab",
    "avastin": "bevacizumab", "rituxan": "rituximab", "enbrel": "etanercept",
}
_BIOLOGIC_INGREDIENTS = {
    "pembrolizumab", "trastuzumab", "trastuzumab deruxtecan", "pertuzumab", "nivolumab",
    "adalimumab", "dupilumab", "risankizumab", "ustekinumab", "vedolizumab", "infliximab",
    "secukinumab", "omalizumab", "atezolizumab", "durvalumab", "ipilimumab", "bevacizumab",
    "rituximab", "etanercept",
}
_DRUG_NAME_COLUMNS = (
    "drugname", "drug_name", "product_name", "brand_name", "medication_name",
    "medicinalproduct", "prod_ai", "ingredient", "active_ingredient", "activeingredient",
    "generic_name", "substance_name",
)
_ION_ELEMENTS = {"C", "N", "O", "P", "Cl", "F", "S", "H", "Br", "I", "B", "Si", "Na", "K", "Ca", "Fe", "Mg", "Zn"}

REPORT_ATTRIBUTE_CANDIDATES = [
    "age_grp_cleaned", "age_cleaned", "sex", "route_cleaned", "outcome_severity",
    "reporter_country", "gen_indication", "year", "quarter", "_period",
    "serious", "is_serious", "serious_report", "seriousness",
    "is_fatal", "fatal", "outc_cod", "outcome", "outcome_code", "outcome_codes",
]


def _as_terms(value) -> list[str]:
    if isinstance(value, (list, tuple, set)):
        values = value
    else:
        try:
            if value is None or pd.isna(value):
                values = []
            else:
                values = re.split(r"[;,]", str(value))
        except (TypeError, ValueError):
            values = re.split(r"[;,]", str(value))
    seen, output = set(), []
    for item in values:
        term = str(item).strip()
        key = term.casefold()
        if term and key not in seen:
            seen.add(key)
            output.append(term)
    return output


def _first_present(series: pd.Series):
    values = series.dropna()
    return values.iloc[0] if not values.empty else None


def _union_values(series: pd.Series) -> list[str]:
    output, seen = [], set()
    for value in series:
        for term in _as_terms(value):
            key = term.casefold()
            if key not in seen:
                seen.add(key)
                output.append(term)
    return output


def _make_period(year, quarter) -> Optional[str]:
    try:
        if pd.isna(year) or pd.isna(quarter):
            return None
        y = int(float(year))
    except (TypeError, ValueError):
        return None
    q_text = str(quarter).strip().upper()
    match = re.search(r"(?:Q\s*)?([1-4])$", q_text)
    if not match:
        match = re.search(r"Q\s*([1-4])", q_text)
    if not match:
        return None
    return f"{y} Q{int(match.group(1))}"


def build_report_universe(
    rows: pd.DataFrame,
    drug_col: str = "drugname",
    id_col: Optional[str] = "primaryid",
) -> pd.DataFrame:
    """Collapse drug rows to one row per report, retaining multi-valued fields.

    Missing report IDs are kept as separate synthetic rows instead of being
    grouped together. The returned _report_key is internal and non-identifying.
    """
    columns = ["_report_key", "_drugs", "_reactions", "_outcomes", "_serious"] + REPORT_ATTRIBUTE_CANDIDATES
    if rows is None or rows.empty:
        return pd.DataFrame(columns=columns)

    work = rows.copy()
    if "_se" not in work.columns:
        source = work["side_effects"] if "side_effects" in work.columns else pd.Series([[]] * len(work), index=work.index)
        work["_se"] = source.apply(_as_terms)
    else:
        work["_se"] = work["_se"].apply(_as_terms)
    if "_outcomes" not in work.columns:
        source = work["outcomes"] if "outcomes" in work.columns else pd.Series([[]] * len(work), index=work.index)
        work["_outcomes"] = source.apply(_as_terms)
    else:
        work["_outcomes"] = work["_outcomes"].apply(_as_terms)

    if id_col and id_col in work.columns:
        raw_ids = work[id_col]
        work["_report_key"] = raw_ids.astype("string")
        missing = raw_ids.isna()
        if missing.any():
            work.loc[missing, "_report_key"] = [f"__missing_id_row_{i}" for i in work.index[missing]]
    else:
        work["_report_key"] = [f"__row_{i}" for i in range(len(work))]

    if drug_col not in work.columns:
        work[drug_col] = pd.NA
    work["_drug_terms"] = work[drug_col].apply(_as_terms)
    attrs = [c for c in REPORT_ATTRIBUTE_CANDIDATES if c in work.columns]
    aggregations = {
        "_se": _union_values,
        "_outcomes": _union_values,
        "_drug_terms": _union_values,
    }
    aggregations.update({
        column: (_union_values if column in {"outcome_severity", "serious", "is_serious", "serious_report", "seriousness", "is_fatal", "fatal", "outc_cod", "outcome", "outcome_code", "outcome_codes"} else _first_present)
        for column in attrs
    })
    if "_serious_report" in work.columns:
        aggregations["_serious_report"] = lambda values: values.fillna(False).map(
            lambda value: value if isinstance(value, bool) else str(value).strip().casefold() in {"1", "y", "yes", "true", "t", "serious"}
        ).any()
    report = work.groupby("_report_key", sort=False, dropna=False).agg(aggregations).reset_index()
    report = report.rename(columns={"_drug_terms": "_drugs", "_se": "_reactions", "_outcomes": "_outcomes"})

    if "year" in report.columns and "quarter" in report.columns:
        derived = [
            _make_period(y, q) for y, q in zip(report["year"], report["quarter"])
        ]
        if "_period" in report.columns:
            report["_period"] = report["_period"].where(report["_period"].notna(), pd.Series(derived, index=report.index))
        else:
            report["_period"] = derived
    elif "_period" not in report.columns:
        report["_period"] = None

    def is_serious(row) -> bool:
        # Prefer the pre-dedup report flag from the loader, while retaining a
        # fallback for direct calls to build_report_universe in tests/notebooks.
        precomputed = row.get("_serious_report", False)
        if isinstance(precomputed, bool) and precomputed:
            return True
        fallback_flag = [row.get(column) for column in ("serious", "is_serious", "serious_report", "seriousness") if column in row.index]
        return row_indicates_serious(row.get("_outcomes", []), row.get("outcome_severity"), fallback_flag)

    report["_serious"] = report.apply(is_serious, axis=1)
    report["_reactionset"] = report["_reactions"].apply(lambda values: set(values))
    report["_drugset"] = report["_drugs"].apply(lambda values: set(values))
    return report


def pair_signal_table(
    reports: pd.DataFrame,
    drugs: Optional[Iterable[str]] = None,
    reactions: Optional[Iterable[str]] = None,
    min_pair_reports: int = 1,
) -> pd.DataFrame:
    """Compute drug-event 2x2 signal metrics on unique report IDs."""
    out_cols = [
        "drug", "reaction", "reports", "drug_reports", "event_reports", "pct_drug_reports",
        "prr", "ror", "ror_lo", "ror_hi", "chi2", "p_value", "q_value", "ic", "ic025", "signal",
    ]
    if reports is None or reports.empty:
        return pd.DataFrame(columns=out_cols)
    drug_universe = sorted({x for values in reports["_drugset"] for x in values})
    reaction_universe = sorted({x for values in reports["_reactionset"] for x in values})
    selected_drugs = list(drugs) if drugs is not None else drug_universe
    selected_reactions = list(reactions) if reactions is not None else reaction_universe
    selected_drugs = [d for d in selected_drugs if d in set(drug_universe)]
    selected_reactions = [r for r in selected_reactions if r in set(reaction_universe)]
    n_total = len(reports)
    if n_total < 2 or not selected_drugs or not selected_reactions:
        return pd.DataFrame(columns=out_cols)

    drug_sets = {d: set(reports.index[reports["_drugset"].apply(lambda s: d in s)]) for d in selected_drugs}
    reaction_sets = {r: set(reports.index[reports["_reactionset"].apply(lambda s: r in s)]) for r in selected_reactions}
    records = []
    for drug in selected_drugs:
        d_ids = drug_sets[drug]
        n_drug = len(d_ids)
        if not n_drug or n_drug >= n_total:
            continue
        for reaction in selected_reactions:
            e_ids = reaction_sets[reaction]
            a = len(d_ids & e_ids)
            b = n_drug - a
            c = len(e_ids - d_ids)
            d = n_total - a - b - c
            prr, ror, lo, hi, chi2, signal = disproportionality([a], [b], [c], [d])
            ic, ic025 = bayesian_ic([a], [b], [c], [d])
            p = float(chi2_dist.sf(float(chi2[0]), df=1))
            records.append({
                "drug": drug, "reaction": reaction, "reports": int(a),
                "drug_reports": int(n_drug), "event_reports": int(len(e_ids)),
                "pct_drug_reports": round(100 * a / n_drug, 2),
                "prr": float(prr[0]), "ror": float(ror[0]),
                "ror_lo": float(lo[0]), "ror_hi": float(hi[0]),
                "chi2": float(chi2[0]), "p_value": p,
                "ic": float(ic[0]), "ic025": float(ic025[0]),
                "signal": bool(signal[0]),
            })
    result = pd.DataFrame(records)
    if result.empty:
        return pd.DataFrame(columns=out_cols)
    # Correct across the complete selected candidate family before applying
    # the display threshold; sparse pairs still contribute to the BH family.
    result["q_value"] = benjamini_hochberg(result["p_value"].to_numpy())
    result = result[result["reports"] >= int(min_pair_reports)]
    return result.sort_values(["q_value", "prr", "reports"], ascending=[True, False, False]).reset_index(drop=True)


def top_terms(reports: pd.DataFrame, field: str = "_reactions", n: int = 15) -> pd.Series:
    counter = Counter()
    if reports is None or reports.empty or field not in reports.columns:
        return pd.Series(dtype=int)
    for values in reports[field]:
        counter.update(_as_terms(values))
    return pd.Series(dict(counter.most_common(n)), dtype=int)


def time_series(
    reports: pd.DataFrame,
    drug: Optional[str] = None,
    reaction: Optional[str] = None,
) -> pd.DataFrame:
    if reports is None or reports.empty or "_period" not in reports.columns:
        return pd.DataFrame(columns=["period", "reports"])
    sub = reports.copy()
    if drug:
        sub = sub[sub["_drugset"].apply(lambda values: drug in values)]
    if reaction:
        sub = sub[sub["_reactionset"].apply(lambda values: reaction in values)]
    sub = sub[sub["_period"].notna()].copy()
    if sub.empty:
        return pd.DataFrame(columns=["period", "reports"])
    sub["_sort"] = sub["_period"].astype(str).str.extract(r"(\d{4})").fillna("0").astype(int)[0] * 10
    sub["_sort"] += sub["_period"].astype(str).str.extract(r"Q([1-4])", expand=False).fillna("0").astype(int)
    result = sub.groupby(["_sort", "_period"], as_index=False).size().rename(columns={"size": "reports", "_period": "period"})
    return result.sort_values("_sort").drop(columns="_sort").reset_index(drop=True)


def build_quarterly_trend_figure(trend: pd.DataFrame, *, line_width: float = 2.5, show_axis_titles: bool = False) -> go.Figure:
    """Smooth clinical-blue spline with a vertical gradient area fill.

    `trend` has columns `period` ("2025 Q1") and `reports`. Every quarter is
    plotted, but the x-axis shows one horizontal year label per year.
    """
    blue = "#2563EB"
    fig = go.Figure()
    if trend is None or trend.empty:
        return fig
    periods = trend["period"].astype(str).tolist()
    values = pd.to_numeric(trend["reports"], errors="coerce").fillna(0).tolist()

    trace_kwargs = dict(
        x=periods, y=values, mode="lines", name="Unique reports", showlegend=False,
        line=dict(shape="spline", smoothing=0.85, width=line_width, color=blue),
        fill="tozeroy", fillcolor="rgba(37, 99, 235, 0.16)",
        hovertemplate="Unique reports: %{y:,}<extra></extra>",
    )
    try:
        trace = go.Scatter(
            **trace_kwargs,
            fillgradient=dict(
                type="vertical",
                colorscale=[[0, "rgba(37, 99, 235, 0.01)"], [1, "rgba(37, 99, 235, 0.32)"]],
            ),
        )
    except (ValueError, TypeError):  # older Plotly: flat fillcolor fallback
        trace = go.Scatter(**trace_kwargs)
    fig.add_trace(trace)

    # One tick per year, anchored at that year's first (normally Q1) quarter.
    tickvals, ticktext, seen = [], [], set()
    for period in periods:
        year = period[:4]
        if year not in seen:
            seen.add(year)
            tickvals.append(period)
            ticktext.append(year)

    hi = max(values) if values else 1.0
    fig.update_layout(
        meta="faers_quarterly_trend",  # lets app.py's Plotly theme wrapper leave this chart's axes alone
        hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        font=dict(size=10, color="#64748B"),
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#2563EB", font=dict(color="#102A43", size=11)),
    )
    fig.update_xaxes(
        type="category", tickmode="array", tickvals=tickvals, ticktext=ticktext, tickangle=0,
        range=[0, max(len(periods) - 1, 1)],  # curve runs edge to edge, first tick sits on the left edge
        ticks="outside", ticklen=4, tickcolor="rgba(148, 163, 184, 0.45)",
        showgrid=False, zeroline=False, showline=False, title_text=None,
    )
    fig.update_yaxes(
        range=[0, hi * 1.05], rangemode="tozero", showgrid=True, gridcolor="rgba(148, 163, 184, 0.18)",
        zeroline=False, tickformat=",d",
        title_text="Unique reports" if show_axis_titles else None,
    )
    return fig


def demographic_summary(reports: pd.DataFrame, dimension: str, drug: Optional[str] = None) -> pd.DataFrame:
    if reports is None or reports.empty or dimension not in reports.columns:
        return pd.DataFrame(columns=["group", "reports", "serious_reports", "serious_share_pct"])
    sub = reports.copy()
    if drug:
        sub = sub[sub["_drugset"].apply(lambda values: drug in values)]
    sub[dimension] = sub[dimension].fillna("Unknown").astype(str).str.strip().replace("", "Unknown")
    result = sub.groupby(dimension, dropna=False).agg(
        reports=("_report_key", "size"), serious_reports=("_serious", "sum")
    ).reset_index().rename(columns={dimension: "group"})
    result["serious_share_pct"] = np.where(result["reports"] > 0, result["serious_reports"] / result["reports"] * 100, 0).round(1)
    return result.sort_values("reports", ascending=False).reset_index(drop=True)


def comparison_summary(reports: pd.DataFrame, drugs: list[str], top_n: int = 15):
    reaction_rows, outcome_rows, kpis = [], [], []
    if reports is None or reports.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    for drug in drugs:
        cohort = reports[reports["_drugset"].apply(lambda values: drug in values)]
        n = len(cohort)
        kpis.append({
            "drug": drug, "reports": n,
            "serious_reports": int(cohort["_serious"].sum()) if n else 0,
            "serious_share_pct": round(100 * float(cohort["_serious"].mean()), 1) if n else 0.0,
            "median_age": pd.to_numeric(cohort.get("age_cleaned", pd.Series(dtype=float)), errors="coerce").median(),
        })
        rc = Counter(term for values in cohort["_reactions"] for term in _as_terms(values))
        oc = Counter(term for values in cohort["_outcomes"] for term in _as_terms(values))
        for term, count in rc.most_common(top_n):
            reaction_rows.append({"drug": drug, "reaction": term, "reports": count, "pct_reports": round(100 * count / n, 2) if n else 0})
        for term, count in oc.most_common(12):
            outcome_rows.append({"drug": drug, "outcome": term, "reports": count, "pct_reports": round(100 * count / n, 2) if n else 0})
    return pd.DataFrame(reaction_rows), pd.DataFrame(outcome_rows), pd.DataFrame(kpis)


@dataclass(frozen=True)
class _DuplicateCell:
    """Hashable representation of a nested value used only for duplicate checks."""

    kind: str
    value: object


def _canonical_duplicate_value(value):
    """Convert nested/unhashable cell values into stable, hashable equivalents.

    FAERS preprocessing adds list-valued columns such as ``_se`` and
    ``_outcomes``. Pandas ``DataFrame.duplicated`` cannot factorize list/dict/
    ndarray cells. This helper is used only on a temporary comparison frame;
    the original analysis data is never modified.
    """
    if value is None or value is pd.NA or value is pd.NaT:
        return _DuplicateCell("missing", None)

    # Normalize scalar NaN/NaT values the same way pandas duplicate detection
    # treats missing values, while avoiding the ambiguous truth value of arrays.
    try:
        missing = pd.isna(value)
        if isinstance(missing, (bool, np.bool_)) and bool(missing):
            return _DuplicateCell("missing", None)
    except (TypeError, ValueError):
        pass

    if isinstance(value, np.generic):
        value = value.item()

    if isinstance(value, np.ndarray):
        return _DuplicateCell(
            "ndarray",
            (str(value.dtype), tuple(value.shape), tuple(_canonical_duplicate_value(v) for v in value.ravel())),
        )
    if isinstance(value, list):
        return _DuplicateCell("list", tuple(_canonical_duplicate_value(v) for v in value))
    if isinstance(value, tuple):
        return _DuplicateCell("tuple", tuple(_canonical_duplicate_value(v) for v in value))
    if isinstance(value, dict):
        items = [
            (_canonical_duplicate_value(k), _canonical_duplicate_value(v))
            for k, v in value.items()
        ]
        return _DuplicateCell("dict", tuple(sorted(items, key=lambda pair: repr(pair[0]))))
    if isinstance(value, (set, frozenset)):
        values = [_canonical_duplicate_value(v) for v in value]
        return _DuplicateCell(type(value).__name__, tuple(sorted(values, key=repr)))
    if isinstance(value, bytearray):
        return _DuplicateCell("bytearray", bytes(value))
    if isinstance(value, pd.Series):
        return _DuplicateCell(
            "series",
            (tuple(_canonical_duplicate_value(v) for v in value.index),
             tuple(_canonical_duplicate_value(v) for v in value.tolist())),
        )
    if isinstance(value, pd.Index):
        return _DuplicateCell("index", tuple(_canonical_duplicate_value(v) for v in value.tolist()))

    try:
        hash(value)
    except (TypeError, ValueError):
        return _DuplicateCell(
            "fallback",
            (type(value).__module__, type(value).__qualname__, repr(value)),
        )
    return value


def _duplicate_count(frame: pd.DataFrame, subset: Optional[list[str]] = None) -> int:
    """Count duplicate rows/keys without pandas factorization.

    Some processed FAERS columns contain nested Python values (lists, dicts,
    arrays, sets). Even a conditional ``DataFrame.duplicated`` fast path can
    fail if one such value is missed or introduced by an uploaded extract.
    A Python set of canonical row tuples avoids that failure entirely. The
    source DataFrame is read-only from this function's perspective.
    """
    if frame is None or frame.empty:
        return 0

    candidate = frame if subset is None else frame.loc[:, subset]
    if candidate.empty:
        return 0

    seen: set[tuple] = set()
    duplicate_count = 0
    for row in candidate.itertuples(index=False, name=None):
        # Normalize every value, not just columns currently known to contain
        # lists. This also handles mixed object columns and future upload fields.
        key = tuple(_canonical_duplicate_value(value) for value in row)
        try:
            hash(key)
        except (TypeError, ValueError):
            # Last-resort deterministic representation for custom extension
            # objects whose hash implementation is not usable.
            key = tuple(
                (type(value).__module__, type(value).__qualname__, repr(value))
                for value in key
            )
        try:
            already_seen = key in seen
        except (TypeError, ValueError):
            # Defensive fallback for objects with pathological equality/hash.
            key = tuple(repr(value) for value in key)
            already_seen = key in seen

        if already_seen:
            duplicate_count += 1
        else:
            seen.add(key)

    return duplicate_count


def quality_summary(rows: pd.DataFrame, reports: pd.DataFrame, meta: Optional[dict] = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    meta = meta or {}
    if rows is None:
        rows = pd.DataFrame()
    n = len(rows)
    missing = pd.DataFrame({
        "column": list(rows.columns),
        "missing_count": [int(rows[c].isna().sum()) for c in rows.columns],
    })
    if n:
        missing["missing_pct"] = (missing["missing_count"] / n * 100).round(2)
    else:
        missing["missing_pct"] = 0.0
    missing = missing.sort_values(["missing_pct", "missing_count"], ascending=False).reset_index(drop=True)

    # FAERS preprocessing creates list-valued columns (_se, _outcomes, etc.).
    # Normalize those values only for comparison so the quality page works on
    # the processed frame without mutating the original data or dropping fields.
    duplicate_full = _duplicate_count(rows) if n else 0
    key_cols = [c for c in ("primaryid", "drugname", "suspect") if c in rows.columns]
    duplicate_report_drug = _duplicate_count(rows, key_cols) if len(key_cols) >= 2 else None
    invalid_age = None
    if "age_cleaned" in rows.columns:
        age = pd.to_numeric(rows["age_cleaned"], errors="coerce")
        invalid_age = int((age.notna() & ~age.between(0, 110)).sum())
    metrics = [
        {"metric": "Source rows loaded after configured processing", "value": n, "interpretation": "Drug/report rows; not unique patients"},
        {"metric": "Unique reports", "value": len(reports) if reports is not None else 0, "interpretation": "Unique primary IDs or synthetic rows when IDs are missing"},
        {"metric": "Rows removed by configured preprocessing", "value": max(int(meta.get("n_raw", n)) - n, 0), "interpretation": "Cannot attribute all removals to duplicates without source-level audit fields"},
        {"metric": "Exact duplicate rows remaining", "value": duplicate_full, "interpretation": "Exact full-row duplicates in the loaded frame"},
    ]
    if duplicate_report_drug is not None:
        metrics.append({"metric": "Duplicate report/drug/role keys remaining", "value": duplicate_report_drug, "interpretation": "Repeated composite keys after configured processing"})
    if invalid_age is not None:
        metrics.append({"metric": "Age values outside 0–110", "value": invalid_age, "interpretation": "Non-null values only"})
    metrics.append({"metric": "Rows with missing primaryid", "value": int(rows["primaryid"].isna().sum()) if "primaryid" in rows.columns else None, "interpretation": "May limit unique-report calculations"})
    if "year" in rows.columns:
        yrs = pd.to_numeric(rows["year"], errors="coerce").dropna()
        metrics.append({"metric": "Distinct report years", "value": int(yrs.nunique()), "interpretation": f"Range: {int(yrs.min())}–{int(yrs.max())}" if len(yrs) else "Not available"})
    if "quarter" in rows.columns:
        metrics.append({"metric": "Distinct quarter labels", "value": int(rows["quarter"].nunique(dropna=True)), "interpretation": ", ".join(sorted(rows["quarter"].dropna().astype(str).unique())[:12])})
    return pd.DataFrame(metrics), missing


def network_data(reports: pd.DataFrame, top_drugs_n: int = 12, top_reactions_n: int = 16, min_cob_reports: int = 5):
    if reports is None or reports.empty:
        return pd.DataFrame(), pd.DataFrame()
    drug_counts = Counter(d for values in reports["_drugset"] for d in _as_terms(values))
    reaction_counts = Counter(r for values in reports["_reactionset"] for r in _as_terms(values))
    top_drugs = [name for name, _ in drug_counts.most_common(top_drugs_n)]
    top_reactions = [name for name, _ in reaction_counts.most_common(top_reactions_n)]
    edges = []
    for drug in top_drugs:
        d_ids = set(reports.index[reports["_drugset"].apply(lambda values: drug in values)])
        for reaction in top_reactions:
            r_ids = set(reports.index[reports["_reactionset"].apply(lambda values: reaction in values)])
            shared = len(d_ids & r_ids)
            if shared >= int(min_cob_reports):
                edges.append({"drug": drug, "reaction": reaction, "co_reports": shared})
    edge_df = pd.DataFrame(edges)
    nodes = []
    for idx, drug in enumerate(top_drugs):
        nodes.append({"node": drug, "kind": "Drug", "reports": drug_counts[drug], "x": 0.05, "y": 1 - (idx + 1) / (len(top_drugs) + 1)})
    for idx, reaction in enumerate(top_reactions):
        nodes.append({"node": reaction, "kind": "Reaction", "reports": reaction_counts[reaction], "x": 0.95, "y": 1 - (idx + 1) / (len(top_reactions) + 1)})
    return pd.DataFrame(nodes), edge_df


def build_research_report(
    drug: str,
    reports: pd.DataFrame,
    source_label: str,
    period_range=None,
    signal_df: Optional[pd.DataFrame] = None,
    ai_narrative: str = "",
) -> str:
    cohort = reports[reports["_drugset"].apply(lambda values: drug in values)] if reports is not None and not reports.empty else pd.DataFrame()
    n = len(cohort)
    reactions = Counter(term for values in cohort.get("_reactions", []) for term in _as_terms(values))
    outcomes = Counter(term for values in cohort.get("_outcomes", []) for term in _as_terms(values))
    serious = int(cohort["_serious"].sum()) if n else 0
    period_text = f"{period_range[0]} to {period_range[1]}" if period_range else "not available in the loaded dataset"
    lines = [
        f"# FAERS Exploratory Safety Report: {drug}",
        "",
        f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"**Data source:** {source_label}",
        f"**Reporting period:** {period_text}",
        "",
        "## Cohort definition",
        f"Reports containing the selected drug/ingredient value **{drug}** in the loaded dataset. The report-level unit is a unique `primaryid` where available.",
        "",
        "## Descriptive results",
        f"- Unique reports: **{n:,}**",
        f"- Unique reports meeting recorded serious-outcome criteria: **{serious:,}** ({(serious / n * 100):.1f}% of cohort)" if n else "- Serious reports: not estimable (no matching reports)",
        "",
        "### Most frequently co-reported reactions",
    ]
    lines.extend([f"- {name}: {count:,}" for name, count in reactions.most_common(15)] or ["- No reaction terms available."])
    lines.extend(["", "### Recorded outcomes"])
    lines.extend([f"- {name}: {count:,}" for name, count in outcomes.most_common(12)] or ["- No outcome terms available."])
    if signal_df is not None and not signal_df.empty:
        lines.extend(["", "## Exploratory disproportionality results", "| Reaction | Reports | PRR | ROR | 95% ROR CI | BH q-value | IC025 |", "|---|---:|---:|---:|---:|---:|---:|"])
        for _, row in signal_df.head(20).iterrows():
            lines.append(f"| {row.get('reaction', '')} | {int(row.get('reports', 0)):,} | {row.get('prr', 0):.2f} | {row.get('ror', 0):.2f} | {row.get('ror_lo', 0):.2f}–{row.get('ror_hi', 0):.2f} | {row.get('q_value', 1):.4g} | {row.get('ic025', 0):.3f} |")
    if ai_narrative:
        lines.extend(["", "## AI-assisted interpretation", ai_narrative.strip()])
    lines.extend([
        "", "## Interpretation and limitations",
        "FAERS is a spontaneous-reporting system. These results describe reports in the loaded data, not incidence, absolute risk, or causal effects. Reporting is affected by under-reporting, stimulated reporting, duplicate submissions, co-medication, indication confounding, missingness and changes in reporting practices. A disproportionality signal is a hypothesis for further evaluation, not proof that the drug caused the event.",
        "", "## Reproducibility",
        f"Analysis universe: {len(reports):,} report-level records. Source label: {source_label}. Save this report together with the exact input dataset, preprocessing settings, and application version to reproduce the analysis.",
    ])
    return "\n".join(lines)


def _render_status_card(
    message: str,
    icon: str = "ⓘ",
    title: Optional[str] = None,
    tone: str = "info",
    *,
    loading: bool = False,
    container=None,
) -> None:
    """Render an accessible, bilingual-ready status card into Streamlit or a placeholder.

    The optional container allows a status card to be mounted before a synchronous
    public API request and cleared when it finishes. Inline base styling keeps the
    card readable even while the rest of the app's stylesheet is still loading.
    """
    if st is None:
        return
    tone_colors = {
        "info": ("#1D6FD8", "rgba(29,111,216,.10)"),
        "success": ("#0D9488", "rgba(13,148,136,.10)"),
        "warning": ("#D97706", "rgba(217,119,6,.10)"),
        "risk": ("#DC2626", "rgba(220,38,38,.10)"),
    }
    accent, tint = tone_colors.get(tone, tone_colors["info"])
    title_html = f'<div class="status-title">{html.escape(str(title))}</div>' if title else ""
    loading_class = " faers-status-loading" if loading else ""
    icon_html = (
        f'<span class="status-loading-indicator" aria-hidden="true" style="display:inline-block;width:10px;height:10px;border-radius:50%;background:{accent};box-shadow:0 0 0 4px {tint};"></span>'
        if loading else html.escape(str(icon))
    )
    markup = (
        '<style>@keyframes faers-status-pulse{0%,100%{transform:scale(.88);opacity:.7}50%{transform:scale(1.12);opacity:1}}'
        '.faers-status-loading .status-loading-indicator{animation:faers-status-pulse 1.1s ease-in-out infinite}</style>'
        f'<div class="faers-status-card faers-status-{tone}{loading_class}" role="status" aria-live="polite" '
        'style="display:flex;align-items:flex-start;gap:11px;width:100%;min-width:0;padding:13px 15px;margin:8px 0 12px;'
        f'border:1px solid rgba(128,150,170,.24);border-radius:12px;background:linear-gradient(135deg,var(--secondary-background-color,#FFFFFF),var(--background-color,#EFF7FC));box-shadow:0 4px 14px rgba(91,137,166,.075);">'
        f'<div class="status-icon" style="flex:0 0 34px;width:34px;height:34px;border-radius:10px;display:grid;place-items:center;color:{accent};background:{tint};font-weight:900;">{icon_html}</div>'
        f'<div class="status-copy" style="min-width:0;flex:1;">{title_html}'
        f'<div class="status-message" style="font-size:.82rem;line-height:1.58;color:var(--text-color,#41556A);overflow-wrap:anywhere;">{html.escape(str(message))}</div></div></div>'
    )
    target = container if container is not None else st
    target.markdown(markup, unsafe_allow_html=True)


def render_status_card(message: str, title: Optional[str] = None, icon: str = "ⓘ", tone: str = "info", *, loading: bool = False, container=None) -> None:
    """Public status-card renderer shared by the main app and feature views."""
    _render_status_card(message, icon=icon, title=title, tone=tone, loading=loading, container=container)


def _metric_columns(items, card_prefix: Optional[str] = None):
    cols = st.columns(len(items))
    for index, (col, item) in enumerate(zip(cols, items)):
        label, value, help_text = item[:3]
        secondary = item[3] if len(item) > 3 else None
        with col:
            if card_prefix:
                with st.container(key=f"{card_prefix}_{index}"):
                    st.metric(label, value, help=help_text)
                    if secondary:
                        st.caption(secondary)
            else:
                st.metric(label, value, help=help_text)
                if secondary:
                    st.caption(secondary)


def fatal_report_metrics(reports: pd.DataFrame) -> tuple[int, float]:
    """Return the unique-report fatal count and share from recorded FAERS outcomes.

    The canonical FAERS death code is ``DE``. Expanded labels and normalized
    severity/flag fields are accepted as compatible fallbacks. If duplicate
    report keys are supplied, fatal status is OR-aggregated per report.
    """
    if reports is None or reports.empty:
        return 0, 0.0

    truthy = {"1", "1.0", "Y", "YES", "TRUE", "T", "FATAL", "DEATH"}
    fatal_terms = {"DE", "DEATH", "FATAL", "FATALITY", "DECEASED", "DIED"}

    def is_fatal_report(row: pd.Series) -> bool:
        for column in ("_outcomes", "outcomes", "outc_cod", "outcome", "outcome_code", "outcome_codes"):
            if column not in row.index:
                continue
            if fatal_terms.intersection(term.strip().upper() for term in _as_terms(row.get(column))):
                return True
        severity = row.get("outcome_severity", "")
        if fatal_terms.intersection(term.strip().upper() for term in _as_terms(severity)):
            return True
        for column in ("is_fatal", "fatal"):
            if column not in row.index:
                continue
            value = row.get(column)
            if isinstance(value, (bool, np.bool_)) and bool(value):
                return True
            if str(value).strip().upper() in truthy:
                return True
        return False

    work = reports.copy()
    work["_dashboard_fatal"] = work.apply(is_fatal_report, axis=1)
    if "_report_key" in work.columns:
        fatal_by_report = work.groupby("_report_key", dropna=False, sort=False)["_dashboard_fatal"].any()
        total = int(fatal_by_report.shape[0])
        fatal_n = int(fatal_by_report.sum())
    else:
        total = int(len(work))
        fatal_n = int(work["_dashboard_fatal"].sum())
    return fatal_n, round(100.0 * fatal_n / total, 1) if total else 0.0


def serious_report_metrics(reports: pd.DataFrame) -> tuple[int, int, float]:
    """Return unique-report total, serious-report count, and percentage.

    Defensive grouping makes the metric correct even if a caller accidentally
    supplies repeated report keys. Seriousness is an OR across all rows per key.
    """
    if reports is None or reports.empty:
        return 0, 0, 0.0
    if "_report_key" in reports.columns:
        if "_serious" in reports.columns:
            per_report = reports.groupby("_report_key", dropna=False, sort=False)["_serious"].any()
        else:
            per_report = pd.Series(False, index=reports["_report_key"].drop_duplicates())
        total = int(per_report.shape[0])
        serious = int(per_report.fillna(False).astype(bool).sum())
    else:
        total = int(len(reports))
        serious = int(reports.get("_serious", pd.Series(False, index=reports.index)).fillna(False).astype(bool).sum())
    pct = round(100.0 * serious / total, 1) if total else 0.0
    return total, serious, pct



# =============================================================================
# Uiverse-inspired FAERS dashboard insight cards
# =============================================================================
# From Uiverse.io by Gidarx - https://uiverse.io/Gidarx/clever-panther-6
# MIT License, Copyright (c) Gidarx (Gidarx)
# From Uiverse.io by NK2552003 - https://uiverse.io/NK2552003/silly-moth-73
# MIT License, Copyright (c) NK2552003 (Nitish)
# From Uiverse.io by SouravBandyopadhyay - https://uiverse.io/SouravBandyopadhyay/rude-tiger-29
# MIT License, Copyright (c) SouravBandyopadhyay (Sourav Bandyopadhyay)
# From Uiverse.io by themrsami - https://uiverse.io/themrsami/lovely-yak-39
# MIT License, Copyright (c) themrsami (themrsami)

def _render_faers_uiverse_insights(reports: pd.DataFrame, labels) -> None:
    """Render four responsive Uiverse-inspired cards using real FAERS aggregates."""
    if reports is None or reports.empty:
        return

    trend = time_series(reports)
    if trend.empty:
        trend_values = []
        latest_period = "—"
        latest_count = 0
        previous_count = 0
    else:
        trend_values = pd.to_numeric(trend["reports"], errors="coerce").fillna(0).astype(int).tolist()
        latest_period = str(trend.iloc[-1]["period"])
        latest_count = int(trend_values[-1])
        previous_count = int(trend_values[-2]) if len(trend_values) > 1 else 0

    change_pct = (
        ((latest_count - previous_count) / previous_count) * 100
        if previous_count > 0 else None
    )
    change_text = (
        f"{change_pct:+.1f}%" if change_pct is not None
        else labels("Not available", "غير متاح")
    )
    change_color = "#84cc16" if change_pct is not None and change_pct >= 0 else "#fb7185"

    # A compact SVG sparkline, scaled to the actual quarterly report counts.
    if len(trend_values) >= 2:
        lo, hi = min(trend_values), max(trend_values)
        span = max(hi - lo, 1)
        coords = [
            (10 + idx * (280 / (len(trend_values) - 1)),
             68 - ((value - lo) / span) * 48)
            for idx, value in enumerate(trend_values[-12:])
        ]
        # Re-space the visible last 12 points after truncation.
        if len(coords) > 1:
            coords = [
                (10 + idx * (280 / (len(coords) - 1)), y)
                for idx, (_, y) in enumerate(coords)
            ]
        polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
        spark_svg = (
            '<svg viewBox="0 0 300 84" preserveAspectRatio="none" role="img" '
            'aria-label="Quarterly unique-report trend">'
            '<defs><linearGradient id="faers-insight-fill" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0%" stop-color="#a3e635" stop-opacity=".24"/>'
            '<stop offset="100%" stop-color="#a3e635" stop-opacity="0"/></linearGradient></defs>'
            f'<polygon points="10,84 {polyline} 290,84" fill="url(#faers-insight-fill)"/>'
            f'<polyline points="{polyline}" fill="none" stroke="#a3e635" stroke-width="2.5" '
            'stroke-linecap="round" stroke-linejoin="round"/>'
            '</svg>'
        )
    else:
        spark_svg = '<div class="faers-u-empty">Quarterly trend unavailable</div>'

    # Serious-report metrics are computed on the report-level universe.
    serious = reports.get("_serious", pd.Series(False, index=reports.index)).fillna(False).astype(bool)
    serious_n = int(serious.sum())
    total_n = int(len(reports))
    serious_pct = (100 * serious_n / total_n) if total_n else 0.0

    quarter_serious = pd.DataFrame()
    if "_period" in reports.columns:
        quarter_serious = (
            reports.loc[reports["_period"].notna()]
            .groupby("_period", dropna=True)
            .agg(reports=("_report_key", "size"), serious_reports=("_serious", "sum"))
            .reset_index()
        )
        if not quarter_serious.empty:
            quarter_serious["share"] = (
                100 * quarter_serious["serious_reports"] / quarter_serious["reports"].clip(lower=1)
            )

    if not quarter_serious.empty:
        q_min = float(quarter_serious["share"].min())
        q_max = float(quarter_serious["share"].max())
        q_avg = float(quarter_serious["share"].mean())
        bar_values = quarter_serious["share"].tail(7).tolist()
        bar_html = "".join(
            f'<div class="faers-heart-bar-wrap"><div class="faers-heart-bar" '
            f'style="height:{max(8, min(100, (v / max(q_max, 1)) * 76)):.1f}%">'
            f'<i class="faers-heart-dot"></i></div></div>'
            for v in bar_values
        )
        heart_range = f"{q_min:.1f}–{q_max:.1f}"
        heart_avg = f"{q_avg:.1f}%"
        quarter_span = f"{len(quarter_serious):,} " + labels("quarters", "أرباع")
    else:
        heart_range, heart_avg, quarter_span, bar_html = "—", "—", labels("No quarter data", "لا توجد بيانات ربع سنوية"), ""

    # Top drug distribution, using report-level drug sets rather than source rows.
    drug_counts = Counter(d for values in reports["_drugset"] for d in values)
    top_drugs = drug_counts.most_common(7)
    max_drug = max((count for _, count in top_drugs), default=1)
    drug_bars = "".join(
        '<div class="faers-perf-row">'
        f'<span title="{html.escape(str(name), quote=True)}">{html.escape(str(name)[:22])}</span>'
        f'<div class="faers-perf-track"><i style="width:{(count / max_drug) * 100:.1f}%"></i></div>'
        f'<b>{count:,}</b></div>'
        for name, count in top_drugs
    )

    source_rows = int(len(reports))
    optional_fields = ["age_grp_cleaned", "sex", "route_cleaned", "reporter_country", "year", "quarter"]
    present_fields = [col for col in optional_fields if col in reports.columns]
    available_fields = len(present_fields)
    missing_profile = (
        float(reports[present_fields].isna().mean().mean() * 100)
        if present_fields else None
    )
    missing_text = f"{missing_profile:.1f}%" if missing_profile is not None else "—"
    field_text = f"{available_fields}/{len(optional_fields)}"

    card_html = f"""
    <style>
    .faers-uiverse-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin:18px 0 22px}}
    .faers-u-card{{position:relative;isolation:isolate;min-width:0;overflow:hidden;border-radius:18px;padding:18px;background:#111827;color:#e5e7eb;box-shadow:0 12px 30px rgba(15,23,42,.13);transition:transform .25s ease,box-shadow .3s ease}}
    .faers-u-card:hover{{transform:translateY(-2px);box-shadow:0 16px 34px rgba(15,23,42,.2)}}
    .faers-u-card *{{box-sizing:border-box}}
    .faers-u-card p{{margin:0}}
    .faers-u-head{{position:relative;display:flex;align-items:center;justify-content:space-between;gap:10px;padding-bottom:12px;border-bottom:1px solid rgba(148,163,184,.2);z-index:2}}
    .faers-u-title{{font-weight:700;font-size:14px;color:#f8fafc}}
    .faers-u-sub{{font-size:11px;color:#94a3b8;margin-top:3px!important}}
    .faers-u-kpi{{font-size:29px;font-weight:750;letter-spacing:-.04em;color:#f8fafc;line-height:1.15;margin-top:12px!important}}
    .faers-u-meta{{font-size:11px;color:#94a3b8;margin-top:5px!important}}
    .faers-u-green{{color:#a3e635!important;font-size:12px;font-weight:700}}
    .faers-u-chart{{height:78px;margin-top:10px;position:relative}}
    .faers-u-chart svg{{width:100%;height:100%;display:block}}
    .faers-u-empty{{font-size:11px;color:#94a3b8;padding:20px 0}}
    .faers-heart-card{{background:#fff;color:#1f2937;border:1px solid #e5e7eb;box-shadow:0 8px 22px rgba(15,23,42,.06)}}
    .faers-heart-card .faers-u-title,.faers-heart-card .faers-u-kpi{{color:#1f2937}}
    .faers-heart-card .faers-u-sub,.faers-heart-card .faers-u-meta{{color:#9ca3af}}
    .faers-heart-range{{font-size:28px;font-weight:750;letter-spacing:-.04em;color:#1f2937;margin-top:12px}}
    .faers-heart-unit{{font-size:17px;color:#9ca3af;font-weight:400;margin-left:3px}}
    .faers-heart-chart{{height:92px;display:flex;align-items:flex-end;justify-content:space-around;gap:8px;padding:0 8px;margin-top:8px;border-bottom:1px solid #f1f5f9}}
    .faers-heart-bar-wrap{{height:100%;flex:1;display:flex;align-items:flex-end;justify-content:center;position:relative}}
    .faers-heart-bar{{position:relative;width:min(22px,70%);min-height:5px;border-radius:9px 9px 3px 3px;background:linear-gradient(180deg,#ff5a76,#ff9bad);transition:transform .25s ease}}
    .faers-heart-bar:hover{{transform:scale(1.06)}}
    .faers-heart-dot{{position:absolute;top:-3px;left:50%;width:7px;height:7px;border:1px solid #ff5a76;border-radius:50%;background:#fff;transform:translateX(-50%)}}
    .faers-heart-foot{{display:flex;justify-content:space-between;gap:8px;font-size:10px;color:#9ca3af;margin-top:8px}}
    .faers-notice-card{{height:100%;min-height:194px;background:#18181b;border:1px solid rgba(61,131,255,.22);font-family:'Gill Sans','Gill Sans MT',Calibri,sans-serif}}
    .faers-notice-card:before{{content:"";position:absolute;inset:1px;border-radius:17px;background:#111827;z-index:-1}}
    .faers-notice-card:after{{content:"";position:absolute;left:7px;top:14px;bottom:14px;width:4px;border-radius:4px;background:linear-gradient(#2eadff,#3d83ff,#7e61ff);transition:transform .3s ease}}
    .faers-notice-card:hover:after{{transform:translateX(2px)}}
    .faers-notice-glow{{position:absolute;inset:-40%;background:radial-gradient(circle at 50% 50%,rgba(255,255,255,.14),transparent 42%);opacity:0;transition:opacity .3s;pointer-events:none}}
    .faers-notice-card:hover .faers-notice-glow{{opacity:1}}
    .faers-notice-copy{{position:relative;z-index:2;padding-left:8px}}
    .faers-notice-title{{color:#60a5fa;font-weight:700;font-size:14px;margin:3px 0 10px!important}}
    .faers-notice-body{{font-size:12px;line-height:1.6;color:#a1a1aa}}
    .faers-notice-stats{{display:flex;gap:18px;margin-top:16px}}
    .faers-notice-stats b{{display:block;color:#e5e7eb;font-size:18px}}
    .faers-notice-stats span{{font-size:10px;color:#9ca3af}}
    .faers-perf-card{{background:#080f24;border:1px solid rgba(129,140,248,.28);transition:transform .3s ease,box-shadow .3s ease}}
    .faers-perf-card:hover{{transform:scale(1.01);box-shadow:0 15px 35px rgba(99,102,241,.18)}}
    .faers-perf-head{{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:13px}}
    .faers-live-pill{{display:inline-flex;align-items:center;gap:6px;border-radius:99px;background:rgba(16,185,129,.12);padding:5px 9px;color:#34d399;font-size:10px;font-weight:700}}
    .faers-live-pill i{{width:6px;height:6px;border-radius:50%;background:#34d399;display:inline-block}}
    .faers-perf-row{{display:grid;grid-template-columns:minmax(65px,1fr) minmax(70px,1.4fr) auto;align-items:center;gap:8px;margin:9px 0;font-size:10px;color:#cbd5e1}}
    .faers-perf-row span{{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
    .faers-perf-row b{{font-size:10px;color:#f8fafc;font-variant-numeric:tabular-nums}}
    .faers-perf-track{{height:6px;border-radius:99px;background:rgba(99,102,241,.22);overflow:hidden}}
    .faers-perf-track i{{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#6366f1,#c084fc)}}
    @media(max-width:760px){{.faers-uiverse-grid{{grid-template-columns:1fr;gap:12px}}}}
    @media(prefers-reduced-motion:reduce){{.faers-u-card,.faers-heart-bar,.faers-notice-card:after{{transition:none!important}}}}
    </style>
    <div class="faers-uiverse-grid">
      <section class="faers-u-card" aria-label="Quarterly reporting snapshot">
        <div class="faers-u-head">
          <div><p class="faers-u-title">{labels("Quarterly reporting pulse", "نبض التقارير ربع السنوي")}</p>
          <p class="faers-u-sub">{labels("Latest available reporting period", "أحدث فترة إبلاغ متاحة")}: {html.escape(latest_period)}</p></div>
          <span class="faers-u-green">FAERS</span>
        </div>
        <p class="faers-u-meta">{labels("Unique reports", "التقارير الفريدة")}</p>
        <p class="faers-u-kpi">{latest_count:,}</p>
        <p class="faers-u-meta"><span style="color:{change_color};font-weight:700">{change_text}</span> {labels("vs previous quarter", "مقارنة بالربع السابق")}</p>
        <div class="faers-u-chart">{spark_svg}</div>
      </section>

      <section class="faers-u-card faers-heart-card" aria-label="Serious report share">
        <div class="faers-u-head">
          <div><p class="faers-u-title">{labels("Serious-report share", "نسبة التقارير الخطيرة")}</p>
          <p class="faers-u-sub">{html.escape(quarter_span)}</p></div>
          <span style="font-size:10px;color:#ff5a76;font-weight:700">SERIOUS</span>
        </div>
        <div class="faers-heart-range">{html.escape(heart_range)}<span class="faers-heart-unit">%</span></div>
        <p class="faers-u-meta">{labels("Quarterly range", "النطاق ربع السنوي")} · {labels("Average", "المتوسط")}: {html.escape(heart_avg)}</p>
        <div class="faers-heart-chart">{bar_html}</div>
        <div class="faers-heart-foot"><span>{labels("Latest", "الأحدث")}: {serious_pct:.1f}%</span><span>{labels("All loaded reports", "كل التقارير المحمّلة")}: {serious_n:,}/{total_n:,}</span></div>
      </section>

      <section class="faers-u-card faers-notice-card" aria-label="Dataset interpretation note">
        <div class="faers-notice-glow"></div>
        <div class="faers-notice-copy">
          <p class="faers-notice-title">{labels("Interpretation & coverage", "التفسير والتغطية")}</p>
          <p class="faers-notice-body">{labels("FAERS reports are spontaneous submissions. They do not establish causality or estimate incidence. Changes in report volume may reflect reporting behaviour, sampling or dataset coverage.", "تقارير FAERS بلاغات عفوية؛ لا تثبت السببية ولا تقدّر معدل الحدوث. وقد تعكس تغيرات حجم البلاغات سلوك الإبلاغ أو أخذ العينات أو تغطية البيانات.")}</p>
          <div class="faers-notice-stats">
            <div><b>{field_text}</b><span>{labels("profile fields present", "حقول الملف المتاحة")}</span></div>
            <div><b>{missing_text}</b><span>{labels("missing in profile fields", "قيم مفقودة في حقول الملف")}</span></div>
          </div>
        </div>
      </section>

      <section class="faers-u-card faers-perf-card" aria-label="Most reported drugs">
        <div class="faers-perf-head">
          <div><p class="faers-u-title">{labels("Top reported drugs", "أكثر الأدوية وروداً")}</p>
          <p class="faers-u-sub">{labels("Ranked by unique reports", "مرتبة حسب التقارير الفريدة")}</p></div>
          <span class="faers-live-pill"><i></i>{labels("Loaded", "محمّل")}</span>
        </div>
        {drug_bars if drug_bars else '<p class="faers-u-empty">No drug values available</p>'}
        <div class="faers-u-head" style="border:0;border-top:1px solid rgba(148,163,184,.2);padding:12px 0 0;margin-top:12px">
          <span class="faers-u-sub">{labels("Distinct drugs", "الأدوية المختلفة")}: {len(drug_counts):,}</span>
          <span class="faers-u-sub">{labels("Unique reports", "التقارير الفريدة")}: {total_n:,}</span>
        </div>
      </section>
    </div>
    """
    st.markdown(card_html, unsafe_allow_html=True)


def render_dashboard(rows, reports, meta, drug_col, colors, labels):
    st.title(labels("FAERS Safety Overview", "نظرة عامة على سلامة الأدوية"))
    st.caption(labels("A report-level snapshot of the currently loaded dataset. All values are scoped to this data source.", "ملخص على مستوى التقارير لمجموعة البيانات المحمّلة حالياً. جميع القيم مقيدة بمصدر البيانات هذا."))
    if reports.empty:
        _render_status_card(labels("Load a valid FAERS dataset to populate the dashboard.", "حمّل مجموعة بيانات FAERS صالحة لعرض لوحة المعلومات."), "▦", labels("Dashboard is waiting for data", "لوحة المعلومات بانتظار البيانات"))
        return
    drug_total = len({d for values in reports["_drugset"] for d in values})
    reaction_total = len({r for values in reports["_reactionset"] for r in values})
    unique_report_n, serious_n, serious_pct = serious_report_metrics(reports)
    fatal_n, fatal_pct = fatal_report_metrics(reports)
    _metric_columns([
        (labels("Unique reports", "التقارير الفريدة"), f"{unique_report_n:,}", labels("Unique report IDs; rows without IDs remain individual records", "معرّفات التقارير الفريدة؛ وتُعامل الصفوف دون معرّف كسجلات منفصلة")),
        (labels("Distinct drugs", "الأدوية المختلفة"), f"{drug_total:,}", labels("Selected drug naming field", "حقل تسمية الدواء المختار")),
        (labels("Distinct reactions", "التفاعلات المختلفة"), f"{reaction_total:,}", labels("Reported reaction terms", "مصطلحات التفاعلات المبلغ عنها")),
        (labels("Fatal reports", "تقارير الوفاة"), f"{fatal_n:,}", labels("Unique reports with a recorded FAERS death outcome (DE), fatal/death label, or explicit fatal flag", "التقارير الفريدة التي تتضمن نتيجة وفاة مسجلة في FAERS (DE)، أو وصف وفاة/مميت، أو علامة وفاة صريحة"), labels(f"{fatal_pct:.1f}% of unique reports", f"{fatal_pct:.1f}٪ من التقارير الفريدة")),
    ], card_prefix="dashboard_kpi")
    _render_faers_uiverse_insights(reports, labels)
    c1, c2 = st.columns([1.15, 1])
    with c1:
        st.subheader(labels("Quarterly reporting trend", "اتجاه التقارير ربع السنوي"))
        trend = time_series(reports)
        if not trend.empty:
            fig = build_quarterly_trend_figure(trend, line_width=2.5, show_axis_titles=True)
            fig.update_layout(height=330, margin=dict(l=10, r=10, t=25, b=10))
            st.plotly_chart(fig, use_container_width=True)
            if meta.get("period_equal"):
                st.warning(labels("Quarterly counts are unusually uniform; check whether the dataset was sampled or balanced across quarters before interpreting trends.", "أعداد الفصول متقاربة بشكل غير معتاد؛ تحقق مما إذا كانت البيانات عينة موزونة بالتساوي قبل تفسير الاتجاهات."))
        else:
            _render_status_card(labels("Year/quarter fields are not available for a trend chart.", "حقول السنة/الربع غير متاحة للرسم الزمني."), "◷")
    with c2:
        st.subheader(labels("Most reported reactions", "أكثر التفاعلات وروداً"))
        reaction_counts = top_terms(reports, "_reactions", 12).sort_values()
        if not reaction_counts.empty:
            fig = px.bar(x=reaction_counts.values, y=reaction_counts.index, orientation="h", labels={"x": "Unique reports", "y": "Reaction"})
            fig.update_layout(height=330, margin=dict(l=10, r=10, t=25, b=10), plot_bgcolor=colors.get("card", "white"), paper_bgcolor=colors.get("card", "white"))
            st.plotly_chart(fig, use_container_width=True)
    c3, c4 = st.columns(2)
    with c3:
        st.subheader(labels("Most reported drugs", "أكثر الأدوية وروداً"))
        dc = Counter(d for values in reports["_drugset"] for d in values).most_common(10)
        st.dataframe(pd.DataFrame(dc, columns=["Drug", "Unique reports"]), use_container_width=True, hide_index=True)
    with c4:
        st.subheader(labels("Top reporter countries", "أكثر الدول إبلاغاً"))
        if "reporter_country" in reports.columns:
            cc = reports["reporter_country"].fillna("Unknown").astype(str).value_counts().head(10)
            st.dataframe(cc.rename_axis("Reporter country").reset_index(name="Unique reports"), use_container_width=True, hide_index=True)
        else:
            _render_status_card(labels("Reporter-country field is unavailable.", "حقل دولة المبلّغ غير متاح."), "◎")


def render_signal_explorer(reports, drug_col, colors, labels):
    st.title(labels("Advanced Signal Detection Explorer", "مستكشف كشف الإشارات المتقدم"))
    if reports is None or reports.empty:
        _render_status_card(labels("Load a valid dataset first.", "حمّل مجموعة بيانات صالحة أولاً."), "▤", labels("Dataset required", "مجموعة البيانات مطلوبة"))
        return
    drug_counts = Counter(d for values in reports["_drugset"] for d in values)
    reaction_counts = Counter(r for values in reports["_reactionset"] for r in values)
    left_col, right_col = st.columns([0.32, 0.68], gap="medium")
    with left_col:
        top_drug_n = st.slider(labels("Drug candidates", "عدد الأدوية"), 5, 40, 15, key="fx_sig_drug_n")
        top_reaction_n = st.slider(labels("Reaction candidates", "عدد التفاعلات"), 5, 60, 25, key="fx_sig_reaction_n")
        min_pair = st.number_input(labels("Minimum co-reports", "الحد الأدنى للتقارير المشتركة"), min_value=1, max_value=500, value=3, key="fx_sig_min")
        drug_options = [name for name, _ in drug_counts.most_common(top_drug_n)]
        reaction_options = [name for name, _ in reaction_counts.most_common(top_reaction_n)]
        selected_drugs = st.multiselect(labels("Limit to drugs (empty = top candidates)", "تحديد الأدوية (فارغ = أعلى الأدوية)"), drug_options, default=drug_options[:min(8, len(drug_options))], key="fx_sig_drugs")
        selected_reactions = st.multiselect(labels("Limit to reactions (empty = top candidates)", "تحديد التفاعلات (فارغ = أعلى التفاعلات)"), reaction_options, default=reaction_options[:min(15, len(reaction_options))], key="fx_sig_reactions")
        use_fdr = st.checkbox(labels("Show only BH q-value < 0.05", "عرض قيم BH q أقل من 0.05 فقط"), value=False, key="fx_sig_fdr")
    chosen_drugs = selected_drugs or drug_options
    chosen_reactions = selected_reactions or reaction_options
    table = pair_signal_table(reports, chosen_drugs, chosen_reactions, int(min_pair))
    with right_col:
        if table.empty:
            _render_status_card(labels("No drug-event pairs met these settings. Broaden the candidate lists or lower the minimum co-report count.", "لم تستوفِ أي أزواج دواء وتفاعل هذه الإعدادات. وسّع قوائم المرشحين أو اخفض الحد الأدنى للتقارير المشتركة."), "◎", labels("No candidate signals in this view", "لا توجد إشارات مرشحة في هذا العرض"))
            return
        view = table[table["q_value"] < 0.05] if use_fdr else table
        m1, m2 = st.columns(2, gap="small")
        m1.metric(labels("Pairs evaluated", "الأزواج التي تم تقييمها"), f"{len(table):,}")
        m2.metric(labels("Pairs passing BH q < 0.05", "الأزواج التي اجتازت BH q < 0.05"), f"{int((table['q_value'] < 0.05).sum()):,}")
        display = view.rename(columns={
            "drug": labels("Drug", "الدواء"), "reaction": labels("Reaction", "التفاعل"),
            "reports": labels("Co-reports", "التقارير المشتركة"), "drug_reports": labels("Drug reports", "تقارير الدواء"),
            "pct_drug_reports": labels("% drug reports", "٪ تقارير الدواء"), "prr": "PRR", "ror": "ROR",
            "ror_lo": "ROR CI low", "ror_hi": "ROR CI high", "chi2": "Chi-square", "q_value": "BH q-value",
            "ic": "IC", "ic025": "IC025", "signal": labels("Evans screen", "فحص إيفانز"),
        })
        if not view.empty:
            rank_col, volcano_col = st.columns(2, gap="small")
            with rank_col:
                chart_df = view.sort_values("prr", ascending=True).tail(12)
                st.subheader(labels("Signal ranking", "ترتيب الإشارات"))
                fig = px.bar(chart_df, x="prr", y="drug", color="reaction", orientation="h", hover_data=["reports", "ror", "q_value", "ic025"], labels={"prr": "PRR", "drug": "Drug"})
                fig.update_layout(height=200, margin=dict(l=26, r=8, t=18, b=18))
                st.plotly_chart(fig, use_container_width=True)
            with volcano_col:
                st.subheader(labels("Volcano / disproportionality view", "مخطط الإشارات الإحصائية"))
                volcano = view.copy()
                volcano["_log2_ror"] = np.log2(pd.to_numeric(volcano["ror"], errors="coerce").clip(lower=1e-9))
                volcano["_neglog10_q"] = -np.log10(pd.to_numeric(volcano["q_value"], errors="coerce").clip(lower=1e-12))
                fig = px.scatter(volcano, x="_log2_ror", y="_neglog10_q", color="signal", hover_data=["drug", "reaction", "reports", "prr", "ror", "q_value", "ic025"], labels={"_log2_ror": "log2(ROR)", "_neglog10_q": "−log10(BH q)", "signal": "Evans screen"})
                fig.update_layout(height=200, margin=dict(l=26, r=8, t=18, b=18))
                st.plotly_chart(fig, use_container_width=True)
        st.dataframe(display, use_container_width=True, hide_index=True, height=210)
        st.download_button("⇩  " + labels("Download signal table (CSV)", "تنزيل جدول الإشارات (CSV)"), view.to_csv(index=False).encode("utf-8-sig"), file_name="faers_signal_explorer.csv", mime="text/csv")
        st.caption(labels("PRR/ROR compare reporting proportions within this loaded dataset. They do not estimate incidence, absolute risk, or causation. BH correction only addresses the tested family defined by the selected candidate lists.", "تقارن PRR/ROR نسب الإبلاغ داخل مجموعة البيانات المحمّلة، ولا تقدّر الحدوث أو الخطر المطلق أو السببية. ويقتصر تصحيح BH على مجموعة الاختبارات المحددة بقوائم المرشحين المختارة."))


def render_heatmap(reports, colors, labels, compact: bool = False):
    """Render drug/reaction co-reporting metrics; compact mode embeds in Dashboard."""
    if not compact:
        st.title(labels("Drug–Reaction Safety Heatmap", "خريطة حرارية للأدوية والتفاعلات"))
        st.caption(labels("Explore report-level co-reporting patterns or disproportionality metrics among the most frequently reported terms.", "استكشف أنماط الإبلاغ المشترك على مستوى التقارير أو مقاييس عدم التناسب بين المصطلحات الأكثر وروداً."))
    if reports is None or reports.empty:
        _render_status_card(labels("Load a valid dataset first.", "حمّل مجموعة بيانات صالحة أولاً."), "▤", labels("Dataset required", "مجموعة البيانات مطلوبة"))
        return
    drug_counts = Counter(d for values in reports["_drugset"] for d in values)
    reaction_counts = Counter(r for values in reports["_reactionset"] for r in values)
    if not drug_counts or not reaction_counts:
        _render_status_card(labels("No drug or reaction terms are available for the heatmap.", "لا تتوفر أسماء أدوية أو تفاعلات لعرض الخريطة الحرارية."), "▦")
        return
    if compact:
        c1, c2, c3 = st.columns([0.24, 0.24, 0.52], gap="small")
        with c1:
            n_d = st.slider(labels("Top drugs", "أعلى الأدوية"), 5, 15, 8, key="fx_hm_dash_d")
        with c2:
            n_r = st.slider(labels("Top reactions", "أعلى التفاعلات"), 5, 16, 10, key="fx_hm_dash_r")
        with c3:
            metric = st.selectbox(labels("Heatmap metric", "مقياس الخريطة"), ["Co-reports", "% of drug reports", "log2(PRR)", "IC025"], key="fx_hm_dash_metric", label_visibility="collapsed")
    else:
        c1, c2, c3 = st.columns(3)
        with c1:
            n_d = st.slider(labels("Top drugs", "أعلى الأدوية"), 5, 30, 15, key="fx_hm_d")
        with c2:
            n_r = st.slider(labels("Top reactions", "أعلى التفاعلات"), 5, 40, 20, key="fx_hm_r")
        with c3:
            metric = st.selectbox(labels("Heatmap metric", "مقياس الخريطة"), ["Co-reports", "% of drug reports", "log2(PRR)", "IC025"], key="fx_hm_metric")
    drugs = [d for d, _ in drug_counts.most_common(n_d)]
    reactions = [r for r, _ in reaction_counts.most_common(n_r)]
    table = pair_signal_table(reports, drugs, reactions, 0)
    if table.empty:
        _render_status_card(labels("No matrix values are available.", "لا تتوفر قيم للمصفوفة."), "▦")
        return
    value_col = {"Co-reports": "reports", "% of drug reports": "pct_drug_reports", "log2(PRR)": "prr", "IC025": "ic025"}[metric]
    pivot = table.pivot(index="drug", columns="reaction", values=value_col).reindex(index=drugs, columns=reactions)
    if metric == "log2(PRR)":
        pivot = np.log2(pivot.clip(lower=1e-9))
    fig = px.imshow(
        pivot, aspect="auto", color_continuous_scale="RdYlBu_r",
        labels={"x": "Reaction", "y": "Drug", "color": metric},
    )
    fig.update_layout(
        height=160 if compact else max(450, n_d * 28),
        margin=dict(l=95, r=10, t=22, b=24) if compact else dict(l=10, r=10, t=25, b=130),
        xaxis_tickangle=0 if compact else -45,
        font=dict(size=9 if compact else 11),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    if not compact:
        st.caption(labels("The displayed drugs and reactions are the most frequently reported candidates in this dataset, not a complete ontology.", "الأدوية والتفاعلات المعروضة هي الأكثر وروداً ضمن هذه المجموعة وليست قائمة تصنيفية كاملة."))


_TIMELINE_NON_DRUG_TOKENS = {
    "MG", "MCG", "UG", "G", "KG", "ML", "L", "IU", "U", "UNITS", "UNIT",
    "MEQ", "MMOL", "MM", "CM", "PERCENT", "TABLET", "TABLETS", "CAPSULE", "CAPSULES",
    "ORAL", "TOPICAL", "INTRAVENOUS", "INTRAMUSCULAR", "SUBCUTANEOUS", "UNKNOWN",
    "UNSPECIFIED", "OTHER", "USE", "ADMINISTRATION", "ROUTE", "INJECTION", "INJECTABLE",
    "NOT", "REPORTED", "NONE", "NAN", "NULL", "NA", "DRUG", "MEDICATION", "MEDICINE",
    "PRODUCT", "PLACEBO", "PATIENT", "SAMPLE", "UNCLASSIFIED", "DOSE", "DOSAGE", "FORM",
    "STRENGTH", "SOLUTION", "SUSPENSION", "POWDER", "CREAM", "OINTMENT", "SYRUP",
    "PATCH", "SPRAY", "DROPS", "ELIXIR", "SUPPOSITORY", "VIAL", "AMPOULE", "AMP",
    "INHALER", "NEBULIZER", "PEN", "DEVICE",
}


def clean_faers_drugname(val) -> str:
    """Replicate the Power Query M cleaning sequence for FAERS drugname values."""
    if val is None:
        return ""
    try:
        if pd.isna(val):
            return ""
    except (TypeError, ValueError):
        pass

    trimmed = str(val).upper().strip()
    if trimmed.endswith("/") and trimmed.count("/") >= 2:
        trimmed = trimmed.rsplit("/", 2)[0].strip()
    no_question_marks = trimmed.replace("??", "-").replace("?", "-")
    clean_human = no_question_marks.replace("(HUMAN)", "HUMAN")
    return clean_human.rstrip(".").strip()


def _valid_timeline_drugname(value) -> bool:
    """Exclude punctuation, numeric dose/unit fragments, and non-drug tokens."""
    cleaned = clean_faers_drugname(value)
    if not cleaned:
        return False
    alpha_tokens = re.findall(r"[A-Z]+", cleaned)
    meaningful_tokens = [token for token in alpha_tokens if token not in _TIMELINE_NON_DRUG_TOKENS]
    return bool(meaningful_tokens)


def _clean_timeline_drugset(values) -> set[str]:
    """Return deduplicated cleaned drug labels for one unique report."""
    if values is None:
        return set()
    if isinstance(values, str):
        source_values = _as_terms(values)
    elif isinstance(values, (list, tuple, set, frozenset, np.ndarray, pd.Series)):
        source_values = values
    else:
        source_values = [values]
    cleaned = set()
    for value in source_values:
        name = clean_faers_drugname(value)
        if _valid_timeline_drugname(name):
            cleaned.add(name)
    return cleaned


def _open_popup(title: str, body, width: str = "large") -> None:
    """Open `body()` inside a modal pop-up window (st.dialog needs Streamlit >= 1.37)."""
    @st.dialog(title, width=width)
    def _dialog():
        body()
    _dialog()


def _quarterly_breakdown(reports: pd.DataFrame, drug: Optional[str] = None, reaction: Optional[str] = None) -> pd.DataFrame:
    """Per-quarter reports, serious reports and change vs the previous quarter for the given scope."""
    columns = ["period", "reports", "serious", "serious_pct", "change_pct"]
    if reports is None or reports.empty or "_period" not in reports.columns:
        return pd.DataFrame(columns=columns)
    sub = reports
    if drug:
        sub = sub[sub["_drugset"].apply(lambda values: drug in values)]
    if reaction:
        sub = sub[sub["_reactionset"].apply(lambda values: reaction in values)]
    sub = sub[sub["_period"].notna()].copy()
    if sub.empty:
        return pd.DataFrame(columns=columns)
    period_text = sub["_period"].astype(str)
    sub["_sort"] = period_text.str.extract(r"(\d{4})").fillna("0").astype(int)[0] * 10
    sub["_sort"] += period_text.str.extract(r"Q([1-4])", expand=False).fillna("0").astype(int)
    serious = sub["_serious"].fillna(False).astype(bool) if "_serious" in sub.columns else pd.Series(False, index=sub.index)
    sub["_serious_flag"] = serious
    grouped = sub.groupby(["_sort", "_period"], as_index=False).agg(reports=("_period", "size"), serious=("_serious_flag", "sum"))
    grouped = grouped.sort_values("_sort").reset_index(drop=True)
    grouped["serious"] = grouped["serious"].astype(int)
    grouped["serious_pct"] = (grouped["serious"] / grouped["reports"].clip(lower=1) * 100).round(1)
    grouped["change_pct"] = grouped["reports"].pct_change() * 100
    return grouped.rename(columns={"_period": "period"})[columns]


def render_timeline(reports, colors, labels, filters_renderer=None):
    st.title(labels("Drug Safety Timeline", "الخط الزمني لسلامة الدواء"))
    if reports is None or reports.empty:
        _render_status_card(labels("Load a valid dataset first.", "حمّل مجموعة بيانات صالحة أولاً."), "▤", labels("Dataset required", "مجموعة البيانات مطلوبة"))
        return

    # Larger chart: lift the dashboard's compact max-height for this page only.
    st.markdown(
        # overflow stays hidden and the height is fixed: scrollbars appearing/disappearing changed the chart width
        # and made it resize back and forth.
        "<style>.st-key-timeline_chart_big, .st-key-timeline_chart_big [data-testid='stPlotlyChart'], "
        ".st-key-timeline_chart_big [data-testid='stPlotlyChart'] > div, .st-key-timeline_chart_big .js-plotly-plot, "
        ".st-key-timeline_chart_big .plot-container, .st-key-timeline_chart_big .svg-container"
        "{max-height:none !important; overflow:hidden !important; overflow-x:hidden !important; overflow-y:hidden !important;}"
        ".st-key-timeline_chart_big [data-testid='stPlotlyChart']{height:520px !important;}</style>",
        unsafe_allow_html=True,
    )
    all_drugs_label, all_reactions_label = labels("All drugs", "كل الأدوية"), labels("All reactions", "كل التفاعلات")
    drug_col_slot, reaction_col_slot, filter_col_slot = st.columns([1.0, 1.0, 0.42], gap="small")
    # Render the filter pop-over first so the drug/reaction lists reflect the active filters.
    if callable(filters_renderer):
        with filter_col_slot:
            reports = filters_renderer(reports)
    if reports is None or reports.empty:
        _render_status_card(
            labels("No reports match the selected filters. Open Filters and press Reset or relax one filter.", "لا توجد تقارير مطابقة لعوامل التصفية المحددة. افتح عوامل التصفية واضغط إعادة ضبط أو خفف أحدها."),
            "◎", labels("No matching reports", "لا توجد تقارير مطابقة"), tone="warning",
        )
        return

    # Apply the Power BI drugname normalization to both selector values and the
    # report-level drug sets used by time_series(), so filtering and counts agree.
    timeline_reports = reports.copy()
    timeline_reports["_drugset"] = timeline_reports["_drugset"].apply(_clean_timeline_drugset)
    drugs = sorted({drug for values in timeline_reports["_drugset"] for drug in values})
    reactions = sorted({r for values in timeline_reports["_reactionset"] for r in values})
    if not drugs:
        _render_status_card(labels("No valid medication names are available for the timeline.", "لا توجد أسماء أدوية صالحة لعرضها في الخط الزمني."), "◎")
        return
    drug_options, reaction_options = [all_drugs_label] + drugs, [all_reactions_label] + reactions
    # A previous selection may no longer exist once the filters change.
    if st.session_state.get("fx_timeline_drug") not in drug_options:
        st.session_state["fx_timeline_drug"] = all_drugs_label
    if st.session_state.get("fx_timeline_reaction") not in reaction_options:
        st.session_state["fx_timeline_reaction"] = all_reactions_label
    with drug_col_slot:
        drug = st.selectbox(labels("Drug (optional)", "الدواء (اختياري)"), drug_options, key="fx_timeline_drug", label_visibility="collapsed", help=labels("Drug (optional)", "الدواء (اختياري)"))
    with reaction_col_slot:
        reaction = st.selectbox(labels("Reaction (optional)", "التفاعل (اختياري)"), reaction_options, key="fx_timeline_reaction", label_visibility="collapsed", help=labels("Reaction (optional)", "التفاعل (اختياري)"))
    drug_arg = None if drug in ("All drugs", "كل الأدوية") else drug
    reaction_arg = None if reaction in ("All reactions", "كل التفاعلات") else reaction
    trend = time_series(timeline_reports, drug_arg, reaction_arg)
    breakdown = _quarterly_breakdown(timeline_reports, drug_arg, reaction_arg)
    if trend.empty:
        _render_status_card(labels("No report-year and quarter fields are available for this selection.", "لا تتوفر حقول السنة والربع لهذا الاختيار."), "◷")
        return
    chart_col, data_col = st.columns([0.76, 0.24], gap="medium")
    with chart_col:
        with st.container(key="timeline_chart_big"):
            fig = build_quarterly_trend_figure(trend, line_width=3, show_axis_titles=True)
            fig.update_layout(height=520, autosize=True, margin=dict(l=48, r=12, t=14, b=34), meta="faers_timeline_large")
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    with data_col:
        st.markdown(f"<div style='font-size:.82rem;font-weight:800;margin:0 0 1px'>{html.escape(labels('Quarterly report counts', 'أعداد التقارير ربع السنوية'))}</div>", unsafe_allow_html=True)
        scope = " · ".join([drug_arg or all_drugs_label, reaction_arg or all_reactions_label])
        st.caption(f"{scope} · {int(breakdown['reports'].sum()):,} " + labels("reports in scope", "تقرير ضمن النطاق"))
        table = pd.DataFrame({
            labels("Period", "الفترة"): breakdown["period"],
            labels("Reports", "التقارير"): breakdown["reports"].astype(int),
            labels("Serious %", "٪ الخطيرة"): breakdown["serious_pct"].map(lambda v: f"{v:.1f}%"),
            labels("vs prev.", "مقارنة بالسابق"): breakdown["change_pct"].map(
                lambda v: "—" if pd.isna(v) else ("→ 0.0%" if abs(v) < 0.05 else (f"↑ +{v:.1f}%" if v > 0 else f"↓ {v:.1f}%"))
            ),
        })
        st.dataframe(table, use_container_width=True, hide_index=True, height=480)
    st.caption(labels("A report trend is a trend in submitted reports, not a trend in incidence or risk. Changes in reporting, dataset coverage and sampling can create apparent increases or decreases.", "اتجاه التقارير يعكس البلاغات المقدمة وليس اتجاه الحدوث أو الخطر. وقد تؤدي التغيرات في الإبلاغ أو تغطية البيانات أو أخذ العينات إلى زيادات أو انخفاضات ظاهرية."))


def render_demographics(reports, labels):
    st.title(labels("Patient Profile & Stratified Exploration", "ملف المريض والاستكشاف الطبقي"))
    if reports.empty:
        _render_status_card(labels("Load a valid dataset first.", "حمّل مجموعة بيانات صالحة أولاً."), "▤", labels("Dataset required", "مجموعة البيانات مطلوبة")); return
    drugs = sorted({d for values in reports["_drugset"] for d in values})
    drug = st.selectbox(labels("Drug (optional)", "الدواء (اختياري)"), [labels("All drugs", "كل الأدوية")] + drugs, key="fx_demo_drug")
    drug_arg = None if drug in ("All drugs", "كل الأدوية") else drug
    dimensions = [("Age group", "age_grp_cleaned"), ("Sex", "sex"), ("Administration route", "route_cleaned"), ("Reporter country", "reporter_country"), ("Therapeutic area", "gen_indication")]
    available = [(name, col) for name, col in dimensions if col in reports.columns and reports[col].nunique(dropna=True) > 0]
    if not available:
        _render_status_card(labels("No demographic or clinical profile fields are available in this dataset.", "لا تتوفر حقول ديموغرافية أو سريرية في هذه المجموعة."), "♙"); return
    dimension_label = st.selectbox(labels("Break down by", "التقسيم حسب"), [x[0] for x in available], key="fx_demo_dim")
    dimension = next(col for name, col in available if name == dimension_label)
    summary = demographic_summary(reports, dimension, drug_arg)
    if summary.empty:
        _render_status_card(labels("No records are available for this dimension.", "لا توجد سجلات لهذا البعد."), "♙"); return
    c1, c2 = st.columns(2)
    with c1:
        fig = px.bar(summary.head(20).sort_values("reports"), x="reports", y="group", orientation="h", labels={"reports": "Unique reports", "group": dimension_label})
        fig.update_layout(height=205, margin=dict(l=26, r=8, t=22, b=20))
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        fig = px.bar(summary.head(20).sort_values("serious_share_pct"), x="serious_share_pct", y="group", orientation="h", labels={"serious_share_pct": "Serious reports (%)", "group": dimension_label})
        fig.update_layout(height=205, margin=dict(l=26, r=8, t=22, b=20))
        st.plotly_chart(fig, use_container_width=True)
    st.dataframe(summary, use_container_width=True, hide_index=True)
    st.caption(labels("Serious-report classification uses recorded FAERS serious outcomes or an explicit serious/fatal flag. A generic severe-intensity label alone is not counted as regulatory seriousness; missing fields can cause under-classification.", "يعتمد تصنيف التقارير الخطيرة على نتائج الخطورة المسجلة في FAERS أو علامة صريحة للخطورة/الوفاة. ولا تُعد شدة العرض وحدها معياراً تنظيمياً للخطورة؛ وقد يؤدي نقص الحقول إلى تقليل التصنيف."))


def render_multi_comparison(
    reports, labels, *, rows=None, drug_col="drugname", row_getter=None,
    visual_renderer=None, translate=None,
):
    """Compact 2-5 drug comparison: one row of mini molecule cards, one row of four analysis panels."""
    if reports.empty:
        _render_status_card(labels("Load a valid dataset first.", "حمّل مجموعة بيانات صالحة أولاً."), "▤", labels("Dataset required", "مجموعة البيانات مطلوبة")); return
    drug_counts = Counter(d for values in reports["_drugset"] for d in values)
    drug_options = [d for d, _ in drug_counts.most_common()]
    selected = st.multiselect(
        labels("Drugs to compare · + Add drug (up to 5)", "الأدوية للمقارنة · + إضافة دواء (حتى 5)"),
        drug_options, default=drug_options[:min(2, len(drug_options))],
        max_selections=5, key="fx_cmp_drugs", label_visibility="collapsed",
        placeholder=labels("Drugs to compare · + Add drug (up to 5)", "الأدوية للمقارنة · + إضافة دواء (حتى 5)"),
        help=labels("Compare two to five medication cohorts using unique-report denominators. A report may contribute to more than one selected drug cohort.", "قارن مجموعات من دوائين إلى خمسة باستخدام مقامات التقارير الفريدة. قد يُحتسب التقرير ضمن أكثر من مجموعة دوائية مختارة."),
    )
    if len(selected) < 2:
        _render_status_card(labels("Select at least two different drugs.", "اختر دواءين مختلفين على الأقل."), "⇄"); return

    # The 3D drug visuals were removed from this tab so the analysis panels below always fit the page.

    reactions, outcomes, kpis = comparison_summary(reports, selected, top_n=6)
    chart_reactions = reactions.groupby("drug", sort=False).head(4).copy() if not reactions.empty else reactions
    if not chart_reactions.empty:
        chart_reactions["reaction"] = chart_reactions["reaction"].astype(str).map(lambda s: s if len(s) <= 22 else s[:21] + "…")

    panel_a, panel_b, panel_c, panel_d = st.columns(4, gap="small")
    with panel_a:
        st.markdown(f'<div class="chart-title">{html.escape(labels("Reaction-share comparison", "مقارنة نسب التفاعلات"))}</div>', unsafe_allow_html=True)
        if not chart_reactions.empty:
            fig = px.bar(chart_reactions, x="pct_reports", y="reaction", color="drug", barmode="group", orientation="h", hover_data=["reports"], labels={"pct_reports": "% of drug reports", "reaction": "Reaction", "drug": "Drug"})
            fig.update_layout(height=190, margin=dict(l=8, r=6, t=6, b=20), legend=dict(orientation="h", y=-0.28, x=0, title_text=""))
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    with panel_b:
        st.markdown(f'<div class="chart-title">{html.escape(labels("Recorded outcome profile", "ملف النتائج المسجلة"))}</div>', unsafe_allow_html=True)
        if not outcomes.empty:
            fig = px.bar(outcomes, x="outcome", y="pct_reports", color="drug", barmode="group", labels={"pct_reports": "% of drug reports", "outcome": "Recorded outcome"})
            fig.update_layout(height=190, margin=dict(l=8, r=6, t=6, b=20), showlegend=False)
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    with panel_c:
        st.markdown(f'<div class="chart-title">{html.escape(labels("Side-effect breakdown", "تفصيل الآثار الجانبية"))}</div>', unsafe_allow_html=True)
        if not reactions.empty:
            breakdown = reactions.pivot_table(index="reaction", columns="drug", values="pct_reports", aggfunc="max").fillna(0).round(1)
            st.dataframe(breakdown, use_container_width=True, height=190)
    with panel_d:
        st.markdown(f'<div class="chart-title">{html.escape(labels("Cohort summary", "ملخص المجموعات"))}</div>', unsafe_allow_html=True)
        st.dataframe(kpis, use_container_width=True, hide_index=True, height=190)
    st.caption(labels("Overlapping reports can contribute to more than one drug cohort. Percentages are not mutually exclusive and do not compare patient-level risk.", "قد تدخل التقارير المشتركة في أكثر من مجموعة دوائية. النسب ليست متبادلة الاستبعاد ولا تقارن مخاطر على مستوى المرضى."))


def render_report_generator(reports, meta, period_range, drug_options, signal_function, ai_function, labels):
    st.title(labels("AI Research Report Generator", "منشئ تقارير الأبحاث بالذكاء الاصطناعي"))
    if reports is None or reports.empty:
        _render_status_card(labels("Load a valid dataset first.", "حمّل مجموعة بيانات صالحة أولاً."), "▤", labels("Dataset required", "مجموعة البيانات مطلوبة"))
        return
    left_col, right_col = st.columns([0.30, 0.70], gap="medium")
    with left_col:
        drug = st.selectbox(labels("Drug / active ingredient", "الدواء / المادة الفعالة"), drug_options, key="fx_report_drug")
        include_ai = st.checkbox(labels("Include an AI-assisted interpretation", "تضمين تفسير بمساعدة الذكاء الاصطناعي"), value=True, key="fx_report_ai")
        generate = st.button(labels("Generate research report", "إنشاء تقرير بحثي"), type="primary", key="fx_report_generate", icon=":material/auto_awesome:", use_container_width=True)
    if generate:
        signal_df = signal_function(drug)
        ai_narrative = ""
        cohort = reports[reports["_drugset"].apply(lambda values: drug in values)]
        if include_ai:
            top_reactions = top_terms(cohort, "_reactions", 12).to_dict()
            signal_records = signal_df.head(12).to_dict(orient="records") if not signal_df.empty else []
            prompt = (
                "Write a cautious, concise pharmacovigilance interpretation using only this aggregate dataset summary. "
                "Do not claim causality, incidence, risk, novelty, or clinical significance. Identify data gaps and avoid recommendations. "
                "Do not invent numbers. Return plain text.\n\n"
                f"Drug: {drug}\nUnique reports: {len(cohort)}\nTop reactions: {json.dumps(top_reactions, ensure_ascii=False)}\n"
                f"Signal metrics: {json.dumps(signal_records, ensure_ascii=False, default=str)}"
            )
            ai_narrative, err = ai_function(prompt)
            if err:
                st.session_state["fx_report_ai_error"] = str(err)
                ai_narrative = ""
            else:
                st.session_state.pop("fx_report_ai_error", None)
        report_text = build_research_report(drug, reports, meta.get("source_label", "Unknown"), period_range, signal_df, ai_narrative)
        st.session_state["fx_generated_report"] = report_text
        st.session_state["fx_generated_report_drug"] = drug
        st.session_state["fx_generated_report_stats"] = {
            "n": int(len(cohort)),
            "serious": int(cohort["_serious"].sum()) if len(cohort) and "_serious" in cohort.columns else 0,
            "top": [(str(k), int(v)) for k, v in top_terms(cohort, "_reactions", 8).items()],
            "ai": bool(ai_narrative),
        }
        st.toast(labels("Research report ready.", "التقرير البحثي جاهز."), icon="📄")
    with right_col:
        with st.container(key="research_report_scroll"):
            if st.session_state.get("fx_report_ai_error"):
                st.warning(labels(f"AI interpretation unavailable: {st.session_state['fx_report_ai_error']}", f"تعذر إنشاء التفسير بالذكاء الاصطناعي: {st.session_state['fx_report_ai_error']}"))
            report_text = st.session_state.get("fx_generated_report", "")
            if report_text:
                report_drug = str(st.session_state.get("fx_generated_report_drug", "drug"))
                stats = st.session_state.get("fx_generated_report_stats") or {}
                n_reports, n_serious = int(stats.get("n", 0)), int(stats.get("serious", 0))
                st.markdown(f"**{html.escape(report_drug)}** · " + labels("report ready", "التقرير جاهز") + (" · " + labels("includes AI interpretation", "يتضمن تفسيراً بالذكاء الاصطناعي") if stats.get("ai") else ""))
                m1, m2, m3 = st.columns(3, gap="small")
                m1.metric(labels("Unique reports", "التقارير الفريدة"), f"{n_reports:,}")
                m2.metric(labels("Serious reports", "التقارير الخطيرة"), f"{n_serious:,}", f"{(n_serious / n_reports * 100 if n_reports else 0):.1f}%", delta_color="off")
                top_items = stats.get("top") or []
                m3.metric(labels("Top reaction", "أبرز تفاعل"), top_items[0][0] if top_items else "—", f"{top_items[0][1]:,}" if top_items else None, delta_color="off")
                b1, b2 = st.columns(2, gap="small")
                with b1:
                    if st.button(labels("Open full report", "فتح التقرير كاملاً"), key="fx_report_open_popup", icon=":material/open_in_full:", type="primary", use_container_width=True):
                        def _report_body():
                            st.markdown(report_text)
                            st.download_button("⇩  " + labels("Download Markdown report", "تنزيل التقرير بصيغة Markdown"), report_text.encode("utf-8"), file_name=f"faers_report_{report_drug.replace(' ', '_')}.md", mime="text/markdown", key="fx_report_download_popup")
                        _open_popup(labels("FAERS Exploratory Safety Report", "تقرير FAERS الاستكشافي للسلامة") + f": {report_drug}", _report_body)
                with b2:
                    st.download_button("⇩  " + labels("Download Markdown report", "تنزيل التقرير بصيغة Markdown"), report_text.encode("utf-8"), file_name=f"faers_report_{report_drug.replace(' ', '_')}.md", mime="text/markdown", key="fx_report_download", use_container_width=True)
                if top_items:
                    st.caption(labels("Most frequently co-reported reactions", "أكثر التفاعلات المبلغ عنها"))
                    st.dataframe(pd.DataFrame(top_items, columns=[labels("Reaction", "التفاعل"), labels("Reports", "التقارير")]), use_container_width=True, hide_index=True, height=250)
            else:
                _render_status_card(labels("Choose a drug and generate a report to display the cohort summary and export.", "اختر دواءً وأنشئ تقريراً لعرض ملخص المجموعة وتصديره."), "▤")


def _normalise_drug_key(value) -> str:
    """Normalize drug labels for robust case/punctuation-insensitive matching."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).strip()


def _resolve_active_ingredient(drug_name: str, ingredient: Optional[str] = None) -> str:
    """Prefer the dataset-mapped ingredient, then known brand-to-generic aliases."""
    ingredient_text = str(ingredient or "").strip()
    if ingredient_text and ingredient_text.casefold() not in {"nan", "none", "unknown", "n/a"}:
        return ingredient_text
    return _BRAND_TO_GENERIC.get(_normalise_drug_key(drug_name), str(drug_name or "").strip())


def _is_combination_name(value: str) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    return bool(re.search(r"(?:\s+\+\s+|\s+and\s+|\s+with\s+|[;/&,])", text, flags=re.IGNORECASE))


def _is_biologic(ingredient: str, class_label: Optional[str] = None) -> bool:
    key = _normalise_drug_key(ingredient)
    class_text = str(class_label or "").casefold()
    known = {_normalise_drug_key(x) for x in _BIOLOGIC_INGREDIENTS}
    return key in known or bool(re.search(r"\b(mab|monoclonal antibody|antibody|biologic|fusion protein|adc)\b", class_text)) or key.endswith("mab") or key.endswith("cept")


def _parse_sdf_structure(sdf: str) -> dict:
    """Parse SDF atom XYZ coordinates and bond connectivity without RDKit."""
    lines = str(sdf or "").splitlines()
    counts_index = None
    atom_count = bond_count = 0
    for idx, line in enumerate(lines[:12]):
        if "V2000" in line or "V3000" in line:
            counts_index = idx
            try:
                atom_count, bond_count = int(line[0:3].strip()), int(line[3:6].strip())
            except ValueError:
                parts = line.split()
                atom_count = int(parts[0]) if parts else 0
                bond_count = int(parts[1]) if len(parts) > 1 else 0
            break
    if counts_index is None or atom_count <= 0 or "V3000" in lines[counts_index]:
        return {"atoms": [], "bonds": [], "element_counts": {}, "atom_count": 0, "bond_count": 0}

    atoms, bonds, element_counts = [], [], Counter()
    atom_start = counts_index + 1
    for line in lines[atom_start:atom_start + atom_count]:
        try:
            x, y, z = float(line[0:10]), float(line[10:20]), float(line[20:30])
            element = line[31:34].strip()
            if not element:
                parts = line.split()
                x, y, z, element = float(parts[0]), float(parts[1]), float(parts[2]), parts[3]
            if element not in _ION_ELEMENTS:
                continue
            atoms.append({"element": element, "x": x, "y": y, "z": z})
            element_counts[element] += 1
        except (ValueError, IndexError):
            continue

    bond_start = atom_start + atom_count
    for line in lines[bond_start:bond_start + bond_count]:
        try:
            if len(line) >= 9:
                a, b, order = int(line[0:3]), int(line[3:6]), int(line[6:9])
            else:
                parts = line.split()
                a, b, order = int(parts[0]), int(parts[1]), int(parts[2])
            bonds.append({"a": a, "b": b, "order": order})
        except (ValueError, IndexError):
            continue
    return {"atoms": atoms, "bonds": bonds, "element_counts": dict(element_counts), "atom_count": len(atoms), "bond_count": len(bonds)}


def _fetch_pubchem_structure_uncached(query: str) -> dict:
    """Fetch PubChem CID/properties and prefer 3D SDF, falling back to 2D SDF."""
    name = str(query or "").strip()
    empty = {"status": "not_found", "source": "PubChem", "sdf": None, "cid": None, "record_type": None,
             "formula": None, "molecular_weight": None, "atoms": [], "bonds": [], "element_counts": {}, "atom_count": 0, "bond_count": 0}
    if not name or _is_combination_name(name):
        return {**empty, "status": "combination_or_empty"}
    headers = {"User-Agent": "FAERS-Clinical-Suite/1.0 (public scientific structure preview)"}
    cid = formula = molecular_weight = None
    encoded = quote(name, safe="")
    try:
        prop_url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{encoded}/property/MolecularFormula,MolecularWeight/JSON"
        prop_response = requests.get(prop_url, headers=headers, timeout=(1.0, 2.2))
        if prop_response.status_code == 200:
            props = prop_response.json().get("PropertyTable", {}).get("Properties", [])
            if props:
                cid = str(props[0].get("CID") or "") or None
                formula = props[0].get("MolecularFormula")
                molecular_weight = props[0].get("MolecularWeight")

        for record_type in ("3d", "2d"):
            sdf_url = (f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{quote(cid)}/SDF"
                       if cid else f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{encoded}/SDF")
            response = requests.get(sdf_url, params={"record_type": record_type}, headers=headers, timeout=(1.0, 2.5))
            if response.status_code != 200:
                continue
            sdf = response.text.strip()
            parsed = _parse_sdf_structure(sdf)
            if not parsed["atoms"] or "$$$$" not in sdf:
                continue
            if cid is None:
                match = re.search(r"PUBCHEM_COMPOUND_CID\s*>\s*\n\s*(\d+)", sdf, flags=re.IGNORECASE)
                cid = match.group(1) if match else None
            # If the name-property lookup was unavailable but the SDF resolved a
            # CID, make one CID-based metadata attempt for formula and weight.
            if cid and (formula is None or molecular_weight is None):
                try:
                    meta_response = requests.get(
                        f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{quote(cid)}/property/MolecularFormula,MolecularWeight/JSON",
                        headers=headers, timeout=(1.0, 2.0),
                    )
                    if meta_response.status_code == 200:
                        meta_rows = meta_response.json().get("PropertyTable", {}).get("Properties", [])
                        if meta_rows:
                            formula = formula or meta_rows[0].get("MolecularFormula")
                            molecular_weight = molecular_weight or meta_rows[0].get("MolecularWeight")
                except Exception:
                    pass
            return {"status": "ok_3d" if record_type == "3d" else "ok_2d", "source": "PubChem",
                    "sdf": sdf, "cid": cid, "record_type": record_type, "formula": formula,
                    "molecular_weight": molecular_weight, **parsed}
        return {**empty, "status": "no_3d_or_2d_record", "cid": cid, "formula": formula, "molecular_weight": molecular_weight}
    except requests.Timeout:
        return {**empty, "status": "timeout"}
    except requests.RequestException:
        return {**empty, "status": "offline_or_unavailable"}
    except (ValueError, TypeError, KeyError):
        return {**empty, "status": "invalid_response"}
    except Exception:
        return {**empty, "status": "lookup_failed"}


def _fetch_rcsb_structure_uncached(query: str) -> dict:
    """Find an RCSB PDB entry by biologic/ingredient name and download its mmCIF."""
    name = str(query or "").strip()
    empty = {"status": "not_found", "source": "RCSB PDB", "pdb_id": None, "cif": None, "title": None}
    if not name:
        return empty
    # Search the exact phrase first. ADCs such as trastuzumab deruxtecan may
    # not have a deposited conjugate structure; a parent-antibody structure is
    # then a useful reference, and is identified as such in the UI note.
    search_terms = [name]
    if _normalise_drug_key(name) == "trastuzumab deruxtecan":
        search_terms.append("trastuzumab")
    headers = {"User-Agent": "FAERS-Clinical-Suite/1.0 (PDB structure preview)", "Content-Type": "application/json"}
    try:
        pdb_ids = []
        for search_term in search_terms:
            payload = {"query": {"type": "terminal", "service": "full_text", "parameters": {"value": f'"{search_term}"'}},
                       "return_type": "entry", "request_options": {"paginate": {"start": 0, "rows": 5}}}
            response = requests.post("https://search.rcsb.org/rcsbsearch/v2/query", json=payload, headers=headers, timeout=(1.0, 2.0))
            if response.status_code != 200:
                if not pdb_ids:
                    return {**empty, "status": "search_unavailable"}
                continue
            result_set = response.json().get("result_set", [])
            found = [str(hit.get("identifier", "")).upper() for hit in result_set
                     if re.fullmatch(r"[0-9A-Z]{4}", str(hit.get("identifier", "")).upper())]
            if found:
                pdb_ids.extend(found)
                break
        if not pdb_ids:
            return empty
        for pdb_id in pdb_ids[:2]:
            cif_response = requests.get(f"https://files.rcsb.org/download/{pdb_id}.cif", headers=headers, timeout=(1.0, 2.8))
            if cif_response.status_code != 200:
                continue
            cif = cif_response.text
            if len(cif) > 8_000_000 or not (cif.lstrip().startswith("data_") or "_atom_site." in cif):
                continue
            title = None
            try:
                detail = requests.get(f"https://data.rcsb.org/rest/v1/core/entry/{pdb_id}", headers=headers, timeout=(1.0, 1.5))
                if detail.status_code == 200:
                    title = detail.json().get("struct", {}).get("title")
            except Exception:
                pass
            return {"status": "ok", "source": "RCSB PDB", "pdb_id": pdb_id, "cif": cif, "title": title}
        return {**empty, "status": "structure_download_failed"}
    except requests.Timeout:
        return {**empty, "status": "timeout"}
    except requests.RequestException:
        return {**empty, "status": "offline_or_unavailable"}
    except (ValueError, TypeError, KeyError):
        return {**empty, "status": "invalid_response"}
    except Exception:
        return {**empty, "status": "lookup_failed"}


if st is not None:
    fetch_pubchem_structure = st.cache_data(ttl=86400, max_entries=256, show_spinner=False)(_fetch_pubchem_structure_uncached)
    fetch_rcsb_structure = st.cache_data(ttl=86400, max_entries=128, show_spinner=False)(_fetch_rcsb_structure_uncached)
else:  # pragma: no cover - import-only environments
    fetch_pubchem_structure = _fetch_pubchem_structure_uncached
    fetch_rcsb_structure = _fetch_rcsb_structure_uncached


def _fetch_pubchem_3d_sdf_uncached(query: str):
    """Backward-compatible helper for tests and notebooks."""
    result = _fetch_pubchem_structure_uncached(query)
    return result.get("sdf"), result.get("cid"), result.get("status")


if st is not None:
    fetch_pubchem_3d_sdf = st.cache_data(ttl=86400, max_entries=256, show_spinner=False)(_fetch_pubchem_3d_sdf_uncached)
else:  # pragma: no cover
    fetch_pubchem_3d_sdf = _fetch_pubchem_3d_sdf_uncached


def _drug_visual_metadata(rows: Optional[pd.DataFrame], drug_name: str, drug_col: str):
    """Return the selected row's mapped ingredient and class, matching case-insensitively."""
    if rows is None or rows.empty:
        return None, None
    selected = _rows_for_selected_drug(rows, drug_name, drug_col)
    if selected.empty:
        return None, None
    ingredient = None
    for column in ("ingredient", "active_ingredient", "activeingredient", "generic_name", "substance_name"):
        if column in selected.columns:
            values = selected[column].dropna().astype(str).str.strip()
            values = values[values.ne("") & ~values.str.casefold().isin({"nan", "none", "unknown", "n/a"})]
            if not values.empty:
                ingredient = values.mode().iloc[0]
                break
    class_label = None
    for column in ("pharmacologic_class", "pharmacological_class", "drug_class", "therapeutic_class", "therapeutic_area", "gen_indication"):
        if column in selected.columns:
            values = selected[column].dropna().astype(str).str.strip()
            values = values[values.ne("")]
            if not values.empty:
                class_label = values.mode().iloc[0]
                break
    return ingredient, class_label


def _rows_for_selected_drug(rows: Optional[pd.DataFrame], drug_name: str, drug_col: Optional[str] = None) -> pd.DataFrame:
    """Match exact drug/ingredient labels first, then reverse-resolve known brand aliases."""
    if rows is None or rows.empty:
        return pd.DataFrame()
    target = _normalise_drug_key(drug_name)
    columns = list(dict.fromkeys(([drug_col] if drug_col in rows.columns else []) + [c for c in _DRUG_NAME_COLUMNS if c in rows.columns]))

    def match_names(names):
        mask = pd.Series(False, index=rows.index)
        wanted = {_normalise_drug_key(name) for name in names if _normalise_drug_key(name)}
        for column in columns:
            mask |= rows[column].astype("string").map(_normalise_drug_key).isin(wanted)
        return rows.loc[mask]

    # Exact selected label takes precedence, preventing one brand from absorbing
    # every other brand that happens to share the same active ingredient.
    exact = match_names([drug_name])
    if not exact.empty:
        return exact

    # If the selector is a generic ingredient but source rows only carry a known
    # brand, link those rows to the same ingredient using the curated alias map.
    brand_names = [brand for brand, generic in _BRAND_TO_GENERIC.items() if _normalise_drug_key(generic) == target]
    return match_names(brand_names) if brand_names else exact


def _drug_visual_report_summary(reports: Optional[pd.DataFrame], drug_name: str,
                                rows: Optional[pd.DataFrame] = None, drug_col: Optional[str] = None,
                                ingredient: Optional[str] = None) -> dict:
    """Summarize report-level metrics; source-row IDs bridge brand/generic naming fields."""
    if reports is None or reports.empty:
        return {"reports": 0, "serious": 0, "serious_pct": 0.0, "top_reactions": []}
    target = _normalise_drug_key(drug_name)
    drug_values = reports.get("_drugset", pd.Series([set()] * len(reports), index=reports.index))
    direct_mask = drug_values.apply(lambda values: any(_normalise_drug_key(item) == target for item in _as_terms(values)))
    linked_keys = set()
    matched_rows = _rows_for_selected_drug(rows, drug_name, drug_col)
    if not matched_rows.empty and "primaryid" in matched_rows.columns and "_report_key" in reports.columns:
        linked_keys = set(matched_rows["primaryid"].dropna().astype(str).str.strip())
    linked_mask = reports["_report_key"].astype(str).isin(linked_keys) if linked_keys and "_report_key" in reports.columns else pd.Series(False, index=reports.index)
    cohort = reports.loc[direct_mask | linked_mask]
    n = len(cohort)
    serious = int(cohort["_serious"].fillna(False).astype(bool).sum()) if "_serious" in cohort.columns else 0
    counts = Counter(term for values in cohort.get("_reactions", pd.Series(dtype=object)) for term in _as_terms(values))
    return {"reports": n, "serious": serious, "serious_pct": round(100 * serious / n, 1) if n else 0.0,
            "top_reactions": counts.most_common(3)}


def _capsule_figure(color_key: str):
    """Create a compact offline Plotly dosage-form concept as a last-resort fallback."""
    palette = ["#147DB3", "#16A085", "#6457C8", "#D97736", "#C34F79", "#268B8B"]
    color_index = zlib.crc32(str(color_key or "FAERS").casefold().encode("utf-8")) % len(palette)
    first, second = palette[color_index], "#EAF4FB"
    theta = np.linspace(0, 2 * np.pi, 42)
    z = np.linspace(-1.24, 1.24, 54)
    theta_grid, z_grid = np.meshgrid(theta, z)
    radius, half_cylinder = 0.48, 0.72
    cap_distance = np.maximum(np.abs(z_grid) - half_cylinder, 0.0)
    radial = np.where(np.abs(z_grid) <= half_cylinder, radius, radius * np.sqrt(np.clip(1.0 - (cap_distance / radius) ** 2, 0.0, 1.0)))
    x, y = radial * np.cos(theta_grid), radial * np.sin(theta_grid)
    surface_color = (z_grid >= 0).astype(int)
    fig = go.Figure()
    fig.add_trace(go.Surface(x=x, y=y, z=z_grid, surfacecolor=surface_color,
        colorscale=[[0.0, first], [0.499, first], [0.5, second], [1.0, second]], cmin=0, cmax=1,
        showscale=False, opacity=1.0, lighting=dict(ambient=0.55, diffuse=0.85, specular=0.55, roughness=0.35, fresnel=0.2),
        lightposition=dict(x=100, y=150, z=180), hoverinfo="skip"))
    ring_theta = np.linspace(0, 2 * np.pi, 100)
    fig.add_trace(go.Scatter3d(x=radius * 1.005 * np.cos(ring_theta), y=radius * 1.005 * np.sin(ring_theta),
        z=np.zeros_like(ring_theta), mode="lines", line=dict(color="#8AA9BC", width=5), hoverinfo="skip", showlegend=False))
    fig.update_layout(height=285, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False, hovermode=False, scene=dict(xaxis=dict(visible=False), yaxis=dict(visible=False), zaxis=dict(visible=False),
        bgcolor="rgba(0,0,0,0)", aspectmode="manual", aspectratio=dict(x=1, y=1, z=1.65), camera=dict(eye=dict(x=1.55, y=1.45, z=1.25))))
    return fig


def _molecule_viewer_html(sdf: str, drug_name: str, fallback_text: str = "3D molecular viewer unavailable.", height: int = 235) -> str:
    """Embed 3Dmol.js molecular ball-and-stick rendering with gentle auto-rotation."""
    payload = base64.b64encode(sdf.encode("utf-8")).decode("ascii")
    fallback_payload = base64.b64encode(str(fallback_text).encode("utf-8")).decode("ascii")
    safe_name = html.escape(str(drug_name))
    return f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<script src="https://3Dmol.org/build/3Dmol-min.js"></script>
<style>html,body{{margin:0;padding:0;background:transparent;overflow:hidden;font-family:Inter,Arial,sans-serif}}.v-wrap{{position:relative;width:100%;height:{int(height)}px;border:1px solid rgba(29,111,216,.28);border-radius:14px;background:radial-gradient(circle at 30% 25%,#ffffff,#e6f3fb);box-shadow:inset 0 0 22px rgba(29,111,216,.06);overflow:hidden}}#faers-mol-viewer{{width:100%;height:100%}}.v-badge{{position:absolute;right:8px;bottom:8px;z-index:5;padding:3px 8px;border-radius:999px;background:rgba(255,255,255,.86);border:1px solid rgba(29,111,216,.24);color:#1e3a5f;font-size:10px;font-weight:700;backdrop-filter:blur(6px);pointer-events:none}}#faers-mol-fallback{{height:100%;display:flex;align-items:center;justify-content:center;padding:18px;box-sizing:border-box;color:#415a6b;font-size:13px;line-height:1.5;text-align:center}}</style></head>
<body><div class="v-wrap"><div id="faers-mol-viewer"><div id="faers-mol-fallback">Loading molecular structure for {safe_name}...</div></div><span class="v-badge">3D Interactive · Double-click spin</span></div>
<script>(function(){{const encoded="{payload}";const fallbackEncoded="{fallback_payload}";const host=document.getElementById("faers-mol-viewer");function fallback(){{host.innerHTML="";const n=document.createElement("div");n.id="faers-mol-fallback";n.textContent=atob(fallbackEncoded);host.appendChild(n);}}if(!window.$3Dmol){{fallback();return;}}try{{host.innerHTML="";const viewer=$3Dmol.createViewer(host,{{backgroundColor:"#f5faff"}});viewer.addModel(atob(encoded),"sdf");viewer.setStyle({{}},{{stick:{{radius:0.16}},sphere:{{scale:0.22}}}});viewer.zoomTo();let spinning=true;viewer.spin("y",0.35);viewer.render();host.addEventListener("pointerdown",()=>{{if(spinning){{viewer.spin(false);spinning=false;}}}});host.addEventListener("dblclick",()=>{{spinning=!spinning;viewer.spin(spinning?"y":false,0.35);}});window.addEventListener("resize",()=>viewer.resize());}}catch(e){{fallback();}}}})();</script></body></html>'''


def _protein_viewer_html(cif: str, drug_name: str, fallback_text: str = "Protein structure viewer unavailable.", height: int = 235) -> str:
    """Embed 3Dmol.js cartoon/ribbon rendering with gentle auto-rotation."""
    payload = base64.b64encode(cif.encode("utf-8")).decode("ascii")
    fallback_payload = base64.b64encode(str(fallback_text).encode("utf-8")).decode("ascii")
    safe_name = html.escape(str(drug_name))
    return f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<script src="https://3Dmol.org/build/3Dmol-min.js"></script>
<style>html,body{{margin:0;padding:0;background:transparent;overflow:hidden;font-family:Inter,Arial,sans-serif}}.v-wrap{{position:relative;width:100%;height:{int(height)}px;border:1px solid rgba(13,148,136,.30);border-radius:14px;background:radial-gradient(circle at 30% 25%,#ffffff,#e5f6f4);box-shadow:inset 0 0 22px rgba(13,148,136,.06);overflow:hidden}}#faers-protein-viewer{{width:100%;height:100%}}.v-badge{{position:absolute;right:8px;bottom:8px;z-index:5;padding:3px 8px;border-radius:999px;background:rgba(255,255,255,.86);border:1px solid rgba(13,148,136,.24);color:#0f766e;font-size:10px;font-weight:700;backdrop-filter:blur(6px);pointer-events:none}}#faers-protein-fallback{{height:100%;display:flex;align-items:center;justify-content:center;padding:18px;box-sizing:border-box;color:#415a6b;font-size:13px;line-height:1.5;text-align:center}}</style></head>
<body><div class="v-wrap"><div id="faers-protein-viewer"><div id="faers-protein-fallback">Loading protein structure for {safe_name}...</div></div><span class="v-badge">3D Ribbon · Double-click spin</span></div>
<script>(function(){{const encoded="{payload}";const fallbackEncoded="{fallback_payload}";const host=document.getElementById("faers-protein-viewer");function fallback(){{host.innerHTML="";const n=document.createElement("div");n.id="faers-protein-fallback";n.textContent=atob(fallbackEncoded);host.appendChild(n);}}if(!window.$3Dmol){{fallback();return;}}try{{host.innerHTML="";const viewer=$3Dmol.createViewer(host,{{backgroundColor:"#f5faff"}});viewer.addModel(atob(encoded),"cif");viewer.setStyle({{}},{{cartoon:{{color:"spectrum"}}}});viewer.zoomTo();let spinning=true;viewer.spin("y",0.30);viewer.render();host.addEventListener("pointerdown",()=>{{if(spinning){{viewer.spin(false);spinning=false;}}}});host.addEventListener("dblclick",()=>{{spinning=!spinning;viewer.spin(spinning?"y":false,0.30);}});window.addEventListener("resize",()=>viewer.resize());}}catch(e){{fallback();}}}})();</script></body></html>'''


def render_drug_visual(drug_name: Optional[str], rows: Optional[pd.DataFrame], reports: Optional[pd.DataFrame],
                       drug_col: str, labels, translate=None, key_prefix: str = "drug_visual", compact: bool = False):
    """Render real PubChem/RCSB molecular structures first; offline capsule only as fallback."""
    if st is None or not drug_name:
        return

    def text(key: str, english: str, arabic: str) -> str:
        if callable(translate):
            try:
                result = translate(key)
                if result and result != key:
                    return result
            except Exception:
                pass
        return labels(english, arabic)

    ingredient, class_label = _drug_visual_metadata(rows, str(drug_name), drug_col)
    resolved_ingredient = _resolve_active_ingredient(str(drug_name), ingredient)
    summary = _drug_visual_report_summary(reports, str(drug_name), rows=rows, drug_col=drug_col, ingredient=ingredient)
    # "mini" cards (Drug Comparison pairwise + Wizard results) leave the page room for the analysis below.
    tiny = str(key_prefix).startswith("multi_compare_")
    mini = tiny or str(key_prefix).startswith(("comparison_", "wizard_selected_drug"))
    if tiny:
        viewer_height = 78
    elif mini:
        viewer_height = 92
    else:
        viewer_height = 170 if (str(key_prefix).startswith(("comparison_", "multi_compare_", "label_view"))) else (190 if compact else 235)
    fingerprint = f"{key_prefix}:{drug_name}"
    token_base = re.sub(r"[^a-zA-Z0-9]+", "_", fingerprint).strip("_")[:24]
    token = f"{token_base}_{zlib.crc32(fingerprint.encode('utf-8')):08x}"
    card_key = f"drug_visual_card_{token}"

    st.markdown("""<style>
    [class*="st-key-drug_visual_card_"] {border:1px solid #D6E2EC;border-radius:12px;padding:12px 14px;background:linear-gradient(135deg,rgba(255,255,255,.98),rgba(239,247,252,.96));box-shadow:0 5px 16px rgba(21,83,119,.055);margin:8px 0 14px 0;}
    [class*="st-key-drug_visual_card_"] [data-testid="stMetric"] {background:rgba(255,255,255,.82);border:1px solid rgba(130,170,194,.25);padding:8px 10px;border-radius:10px;}
    [class*="st-key-drug_visual_card_"] [data-testid="stMetricValue"] {font-size:1.3rem;white-space:normal;overflow-wrap:anywhere;}
    .dv-info {display:flex;flex-direction:column;gap:3px;min-width:0;font-size:.72rem;line-height:1.3;}
    .dv-title {font-size:.70rem;font-weight:800;letter-spacing:.04em;text-transform:uppercase;opacity:.75;white-space:nowrap;}
    .dv-name {font-size:.82rem;font-weight:800;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
    .dv-line {white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;}
    .dv-line.dim, .dv-meta {opacity:.72;}
    .dv-info .faers-ingredient-pill {max-width:100%;box-sizing:border-box;align-self:flex-start;font-size:.66rem;padding:2px 8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;}
    .dv-meta {font-size:.64rem;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px;}
    </style>""", unsafe_allow_html=True)

    with st.container(key=card_key):
        if not mini:
            st.markdown(f"#### {text('drug_visual_title', '3D Drug Visual', 'تصور ثلاثي الأبعاد للدواء')}")
        if tiny:
            info_col, view_col = st.container(), st.container()
        else:
            info_col, view_col = st.columns([1.0, 1.0] if mini else [0.92, 1.25], gap="small" if mini else "medium")
        with info_col:
          if mini:
            _q = lambda s: html.escape(str(s), quote=True)
            _serious_line = (
                f"{text('drug_visual_serious', 'Serious reports', 'التقارير الخطيرة')}: <b>{summary['serious']:,}</b> "
                f"({summary['serious_pct']:.1f}%) · {summary['reports']:,} {labels('reports', 'تقرير')}"
            )
            _parts = []
            if not tiny:
                _parts.append(f"<div class='dv-title'>{_q(text('drug_visual_title', '3D Drug Visual', 'تصور ثلاثي الأبعاد للدواء'))}</div>")
            else:
                _parts.append(f"<div class='dv-name' title='{_q(drug_name)}'>{_q(drug_name)}</div>")
            _pill = f"{text('drug_visual_ingredient', 'Active ingredient', 'المادة الفعالة')}: {resolved_ingredient}"
            _parts.append(f"<span class='faers-ingredient-pill' title='{_q(_pill)}'>{_q(_pill)}</span>")
            if class_label and not tiny:
                _cls = f"{text('drug_visual_class', 'Class / reported area', 'الفئة / المجال المبلّغ عنه')}: {class_label}"
                _parts.append(f"<div class='dv-line' title='{_q(_cls)}'>{_q(_cls)}</div>")
            _parts.append(f"<div class='dv-line'>{_serious_line}</div>")
            if summary["top_reactions"] and not tiny:
                _lead = " · ".join(f"{name} ({count:,})" for name, count in summary["top_reactions"][:2])
                _top = f"{text('drug_visual_top_reactions', 'Top reported reactions', 'أكثر التفاعلات وروداً')}: {_lead}"
                _parts.append(f"<div class='dv-line dim' title='{_q(_top)}'>{_q(_top)}</div>")
            st.markdown(f"<div class='dv-info'>{''.join(_parts)}</div>", unsafe_allow_html=True)
          else:
            st.markdown(f"**{html.escape(str(drug_name))}**")
            st.caption(text("drug_visual_name_label", "Selected drug / product", "الدواء / المنتج المحدد"))
            st.markdown(f"<span class='faers-ingredient-pill'>{html.escape(text('drug_visual_ingredient', 'Active ingredient', 'المادة الفعالة'))}: {html.escape(resolved_ingredient)}</span>", unsafe_allow_html=True)
            if class_label:
                st.caption(f"{text('drug_visual_class', 'Class / reported area', 'الفئة / المجال المبلّغ عنه')}: {class_label}")
            st.metric(text("drug_visual_serious", "Serious reports", "التقارير الخطيرة"), f"{summary['serious']:,}", help=text("drug_visual_serious_help", "Unique reports with a recorded serious outcome/flag", "التقارير الفريدة ذات نتيجة أو علامة خطورة مسجلة"))
            st.caption(text("drug_visual_serious_share", "{pct:.1f}% of this drug's reports", "{pct:.1f}٪ من تقارير هذا الدواء").format(pct=summary["serious_pct"]))
            st.caption(text("drug_visual_report_count", "{n:,} unique reports for this drug", "{n:,} تقرير فريد لهذا الدواء").format(n=summary["reports"]))
            if summary["top_reactions"]:
                lead = " · ".join(f"{name} ({count:,})" for name, count in summary["top_reactions"][:2])
                st.caption(f"{text('drug_visual_top_reactions', 'Top reported reactions', 'أكثر التفاعلات وروداً')}: {lead}")
        with view_col:
            biologic = _is_biologic(resolved_ingredient, class_label)
            lookup_status = st.empty()
            _render_status_card(
                text("drug_visual_lookup", "Resolving a real molecular structure from public scientific databases…", "جارٍ تحديد بنية جزيئية حقيقية من قواعد البيانات العلمية العامة…"),
                icon="◌",
                title=text("drug_visual_lookup_title", "Looking up a public molecular structure", "جارٍ البحث عن بنية جزيئية عامة"),
                tone="info", loading=True, container=lookup_status,
            )
            try:
                if biologic:
                    structure = fetch_rcsb_structure(resolved_ingredient)
                else:
                    structure = fetch_pubchem_structure(resolved_ingredient)
                    # Peptides and antibody-like drugs can be absent from small-molecule PubChem records.
                    peptide_like = (
                        "peptide" in str(class_label or "").casefold()
                        or _normalise_drug_key(resolved_ingredient) in {"teduglutide", "semaglutide", "tirzepatide", "liraglutide", "dulaglutide", "exenatide"}
                    )
                    if structure.get("status") not in {"ok_3d", "ok_2d"} and peptide_like:
                        structure = fetch_rcsb_structure(resolved_ingredient)
            except Exception:
                structure = {"status": "lookup_failed"}
            finally:
                lookup_status.empty()

            if structure.get("status") == "ok" and structure.get("cif") and components is not None:
                offline = text("drug_visual_viewer_offline", "The browser 3D viewer is unavailable. A local fallback is shown.", "عارض البنية ثلاثية الأبعاد غير متاح في المتصفح. سيظهر عرض بديل محلي.")
                components.html(_protein_viewer_html(structure["cif"], resolved_ingredient, offline, height=viewer_height), height=viewer_height + 6, scrolling=False)
                if mini:
                    st.markdown(f"<div class='dv-meta'>{html.escape(text('drug_visual_rcsb_source', 'RCSB PDB protein structure', 'بنية بروتينية من RCSB PDB'))} · {html.escape(str(structure.get('pdb_id', '')))} · {html.escape(labels('reference structure, may be a target-bound complex', 'بنية مرجعية قد تكون معقداً مرتبطاً بالهدف'))}</div>", unsafe_allow_html=True)
                else:
                    st.caption(f"{text('drug_visual_rcsb_source', 'RCSB PDB protein structure', 'بنية بروتينية من RCSB PDB')} · {structure.get('pdb_id', '')}")
                if structure.get("title") and not mini:
                    st.caption(str(structure["title"])[:240])
                if not mini:
                  st.caption(text("drug_visual_protein_note", "Reference protein structure associated with this ingredient; it may represent a target-bound complex rather than the complete marketed biologic.", "بنية بروتينية مرجعية مرتبطة بالمادة الفعالة؛ وقد تمثل معقداً مرتبطاً بالهدف وليس المستحضر البيولوجي التجاري كاملاً."))
            elif structure.get("status") in {"ok_3d", "ok_2d"} and structure.get("sdf") and components is not None:
                offline = text("drug_visual_viewer_offline", "The browser 3D viewer is unavailable. A local fallback is shown.", "عارض البنية ثلاثية الأبعاد غير متاح في المتصفح. سيظهر عرض بديل محلي.")
                components.html(_molecule_viewer_html(structure["sdf"], resolved_ingredient, offline, height=viewer_height), height=viewer_height + 6, scrolling=False)
                record_type = structure.get("record_type")
                source_key = "drug_visual_pubchem_3d_source" if record_type == "3d" else "drug_visual_pubchem_2d_source"
                source_en = "PubChem 3D conformer" if record_type == "3d" else "PubChem 2D coordinates (fallback)"
                source_ar = "بنية ثلاثية الأبعاد من PubChem" if record_type == "3d" else "إحداثيات ثنائية الأبعاد من PubChem (بديل)"
                _source_text = f"{text(source_key, source_en, source_ar)}" + (f" · CID: {structure['cid']}" if structure.get("cid") else "")
                if mini:
                    _bits = [_source_text]
                    if structure.get("formula"):
                        _bits.append(f"{text('drug_visual_formula', 'Molecular formula', 'الصيغة الجزيئية')}: <b>{html.escape(str(structure['formula']))}</b>")
                    if structure.get("molecular_weight") is not None:
                        try:
                            _bits.append(f"<b>{float(structure['molecular_weight']):,.1f} g/mol</b>")
                        except (TypeError, ValueError):
                            pass
                    st.markdown(f"<div class='dv-meta'>{' · '.join(_bits)}</div>", unsafe_allow_html=True)
                    structure = {**structure, "formula": None, "molecular_weight": None, "element_counts": None}
                else:
                    st.caption(_source_text)
                if structure.get("formula"):
                    st.caption(f"{text('drug_visual_formula', 'Molecular formula', 'الصيغة الجزيئية')}: **{structure['formula']}**")
                if structure.get("molecular_weight") is not None:
                    try:
                        mw_text = f"{float(structure['molecular_weight']):,.2f} g/mol"
                    except (TypeError, ValueError):
                        mw_text = str(structure["molecular_weight"])
                    st.caption(f"{text('drug_visual_molecular_weight', 'Molecular weight', 'الوزن الجزيئي')}: **{mw_text}**")
                if structure.get("element_counts"):
                    atoms_text = " · ".join(f"{element} × {count}" for element, count in sorted(structure["element_counts"].items()))
                    st.caption(f"{text('drug_visual_atom_inventory', 'Parsed atoms', 'الذرات التي تم تحليلها')}: {atoms_text}")
            else:
                status = structure.get("status", "not_found")
                if status == "combination_or_empty":
                    message = text("drug_visual_combo_fallback", "A single-molecule structure is not available for this combination product.", "لا تتوفر بنية جزيئية واحدة لهذا المنتج المركب.")
                elif status in {"timeout", "offline_or_unavailable", "search_unavailable"}:
                    message = text("drug_visual_lookup_timeout", "The public structure lookup timed out or is offline. Showing a last-resort visual.", "انتهت مهلة البحث عن البنية أو تعذر الاتصال. سيتم عرض شكل بديل أخير.")
                else:
                    message = text("drug_visual_lookup_miss", "No suitable public molecular structure was found. Showing a last-resort visual.", "لم يتم العثور على بنية جزيئية عامة مناسبة. سيتم عرض شكل بديل أخير.")
                _render_status_card(message, "⚗", labels("Structure fallback", "عرض بديل للبنية"))
                _capsule = _capsule_figure(class_label or resolved_ingredient or drug_name)
                if mini:
                    _capsule.update_layout(height=100)
                st.plotly_chart(_capsule, use_container_width=True, config={"displayModeBar": False}, key=f"drug_capsule_fallback_{token}")
                st.caption(text("drug_visual_capsule_note", "Last-resort illustrative dosage-form concept; not the actual marketed formulation.", "تصور توضيحي احتياطي للشكل الدوائي؛ وليس المستحضر التجاري الفعلي."))

def render_network(reports, labels):
    st.title(labels("Drug–Reaction Network Graph", "شبكة العلاقات بين الأدوية والتفاعلات"))
    st.caption(labels("A bipartite co-reporting map. An edge means the drug and reaction appeared in the same submitted report; it does not establish interaction or causality.", "خريطة ثنائية للعلاقات في التقارير المشتركة. تعني الوصلة أن الدواء والتفاعل ظهرا في التقرير نفسه؛ ولا تثبت التفاعل الدوائي أو السببية."))
    if reports is None or reports.empty:
        _render_status_card(labels("Load a valid dataset first.", "حمّل مجموعة بيانات صالحة أولاً."), "▤", labels("Dataset required", "مجموعة البيانات مطلوبة"))
        return
    left_col, right_col = st.columns([0.64, 0.36], gap="medium")
    with left_col:
        controls = st.columns(3, gap="small")
        with controls[0]:
            nd = st.slider(labels("Top drugs", "أعلى الأدوية"), 5, 20, 10, key="fx_net_drugs")
        with controls[1]:
            nr = st.slider(labels("Top reactions", "أعلى التفاعلات"), 5, 25, 12, key="fx_net_reactions")
        with controls[2]:
            minimum = st.number_input(labels("Minimum shared reports", "الحد الأدنى للتقارير المشتركة"), 1, 10000, 5, key="fx_net_min")
        nodes, edges = network_data(reports, nd, nr, minimum)
        if nodes.empty or edges.empty:
            _render_status_card(labels("No drug–reaction edges meet the threshold. Lower the shared-report threshold.", "لا توجد وصلات دواء وتفاعل تستوفي الحد. اخفض حد التقارير المشتركة."), "⌘")
            return
        coords = {row["node"]: (row["x"], row["y"]) for _, row in nodes.iterrows()}
        fig = go.Figure()
        max_count = max(int(edges["co_reports"].max()), 1)
        weighted = edges.copy()
        weighted["_strength"] = np.sqrt(weighted["co_reports"].astype(float) / max_count)
        weighted["_band"] = np.minimum((weighted["_strength"] * 4).astype(int), 3)
        band_styles = [(1.1, 0.18, "#8CA6B8"), (1.8, 0.34, "#6695B3"), (2.7, 0.54, "#287FAE"), (3.8, 0.78, "#3F86B5")]
        for band, (line_width, opacity, color) in enumerate(band_styles):
            subset_edges = weighted[weighted["_band"] == band]
            if subset_edges.empty:
                continue
            edge_x, edge_y, hover = [], [], []
            for _, edge in subset_edges.iterrows():
                x0, y0 = coords[edge["drug"]]
                x1, y1 = coords[edge["reaction"]]
                edge_x.extend([x0, x1, None])
                edge_y.extend([y0, y1, None])
                hover.extend([f"{html.escape(str(edge['drug']))} ↔ {html.escape(str(edge['reaction']))}<br>{int(edge['co_reports']):,} co-reports", "", ""])
            fig.add_trace(go.Scatter(
                x=edge_x, y=edge_y, mode="lines",
                line=dict(width=line_width, color=f"rgba({int(color[1:3],16)},{int(color[3:5],16)},{int(color[5:7],16)},{opacity})"),
                text=hover, hoverinfo="text", showlegend=False,
            ))
        for kind, node_color in (("Drug", "#087FB5"), ("Reaction", "#16A085")):
            subset = nodes[nodes["kind"] == kind]
            fig.add_trace(go.Scatter(
                x=subset["x"], y=subset["y"], mode="markers+text", text=subset["node"],
                textposition="middle left" if kind == "Drug" else "middle right",
                marker=dict(size=np.clip(np.sqrt(subset["reports"].to_numpy()) * 2, 12, 34), color=node_color, line=dict(width=1.5, color="white")),
                name=labels(kind, "دواء" if kind == "Drug" else "تفاعل"), customdata=subset[["reports"]],
                hovertemplate="%{text}<br>Unique reports: %{customdata[0]}<extra></extra>",
            ))
        fig.update_layout(
            height=340, xaxis=dict(visible=False, range=[-0.15, 1.15]), yaxis=dict(visible=False),
            margin=dict(l=30, r=30, t=18, b=16), legend=dict(orientation="h"),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            hoverlabel=dict(bgcolor="#F7FBFE", bordercolor="#C5DCEB", font=dict(color="#17364B")),
        )
        with st.container(key="network_graph_card"):
            st.caption(labels("Stronger links represent more co-reports; line styling is a relative visual scale within this view.", "تعني الوصلات الأقوى عدداً أكبر من التقارير المشتركة؛ وسماكة الخط وشفافيته مقياس بصري نسبي داخل هذا العرض."))
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    with right_col:
        st.subheader(labels("Strongest co-reporting links", "أقوى روابط الإبلاغ المشترك"))
        with st.container(key="network_links_scroll"):
            st.dataframe(edges.sort_values("co_reports", ascending=False), use_container_width=True, hide_index=True, height=380)


def render_data_quality(rows, reports, meta, labels):
    st.title(labels("Data Quality & Coverage Monitor", "مراقبة جودة البيانات والتغطية"))
    st.caption(labels("Inspect missingness, duplicate keys, available reporting periods and the processing scope of the loaded files.", "افحص القيم المفقودة ومفاتيح التكرار وفترات الإبلاغ المتاحة ونطاق معالجة الملفات المحمّلة."))
    metrics, missing = quality_summary(rows, reports, meta)
    c1, c2, c3 = st.columns(3)
    c1.metric(labels("Input rows", "صفوف الإدخال"), f"{int(meta.get('n_raw', len(rows))):,}")
    c2.metric(labels("Processed rows", "الصفوف المعالجة"), f"{len(rows):,}")
    c3.metric(labels("Unique reports", "التقارير الفريدة"), f"{len(reports):,}")
    st.subheader(labels("Processing and coverage checks", "فحوصات المعالجة والتغطية"))
    st.dataframe(metrics, use_container_width=True, hide_index=True)
    st.subheader(labels("Missing-value profile", "ملف القيم المفقودة"))
    if not missing.empty:
        top = missing.head(25).sort_values("missing_pct")
        fig = px.bar(top, x="missing_pct", y="column", orientation="h", hover_data=["missing_count"], labels={"missing_pct": "Missing values (%)", "column": "Column"})
        fig.update_layout(height=max(360, len(top) * 22))
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(missing, use_container_width=True, hide_index=True, height=420)
    st.subheader(labels("Source and preprocessing provenance", "مصدر البيانات وسجل المعالجة"))
    st.write({key: value for key, value in meta.items() if key not in ("missing", "load_error")})
    st.warning(labels("Multiple drug rows can belong to one primaryid. Do not label source-row counts as patient counts. The displayed coverage reflects only the files currently loaded.", "قد تنتمي عدة صفوف دوائية إلى معرّف تقرير واحد. لا تصف عدد صفوف المصدر بأنه عدد المرضى. وتعكس التغطية المعروضة الملفات المحمّلة حالياً فقط."))


def render_label_explorer(drug_options, label_fetcher, get_api_key, labels, signal_function=None, ai_function=None, rows=None, reports=None, drug_col="drugname", translate=None):
    st.title(labels("Drug Label Evidence Explorer", "مستكشف أدلة نشرات الأدوية"))
    st.caption(labels("Retrieve public FDA label sections and compare their wording with local report-level reaction terms. Exact text matching is a screening aid only.", "استرجع أقسام نشرات FDA العامة وقارن نصها بمصطلحات التفاعلات المحلية. مطابقة النص وسيلة فحص أولي فقط."))
    if not drug_options:
        _render_status_card(labels("No drug values are available.", "لا توجد أسماء أدوية متاحة."), "⚗")
        return

    select_col, retrieve_col, visual_col = st.columns([0.50, 0.25, 0.25], gap="small")
    with select_col:
        drug = st.selectbox(labels("Drug / product name", "اسم الدواء / المنتج"), drug_options, key="fx_label_drug", label_visibility="collapsed", help=labels("Drug / product name", "اسم الدواء / المنتج"))
    with retrieve_col:
        retrieve = st.button(labels("Retrieve FDA label", "استرجاع نشرة FDA"), type="primary", key="fx_label_retrieve", icon=":material/cloud_download:", use_container_width=True)
    with visual_col:
        if st.button(labels("3D Drug Visual", "تصور ثلاثي الأبعاد للدواء"), key="fx_label_visual_open", icon=":material/view_in_ar:", use_container_width=True):
            _open_popup(
                labels("3D Drug Visual", "تصور ثلاثي الأبعاد للدواء") + f": {drug}",
                lambda: render_drug_visual(drug, rows, reports, drug_col, labels, translate=translate, key_prefix="label_dialog"),
            )

    if retrieve:
        st.session_state.fx_label_results = []
        st.session_state.fx_label_ai_text = ""
        st.session_state.fx_label_ai_error = None
        label_status = st.empty()
        _render_status_card(
            labels("Retrieving public FDA label sections…", "جارٍ استرجاع أقسام نشرة FDA العامة…"),
            icon="◌", title=labels("Looking up FDA label evidence", "جارٍ البحث عن أدلة نشرة FDA"),
            tone="info", loading=True, container=label_status,
        )
        try:
            result = label_fetcher(drug, get_api_key())
            st.session_state.fx_label_results = result
            st.session_state.fx_label_name = drug
            st.session_state.fx_label_error = None
        except Exception as exc:
            st.session_state.fx_label_error = f"{type(exc).__name__}: {exc}"
        finally:
            label_status.empty()

    if st.session_state.get("fx_label_error"):
        _render_status_card(
            labels("The FDA label lookup could not be completed. Check connectivity or try again.", "تعذر إكمال البحث عن نشرة FDA. تحقق من الاتصال أو حاول مرة أخرى."),
            icon="!", title=labels("FDA lookup unavailable", "البحث عن نشرة FDA غير متاح"), tone="risk",
        )
    results = st.session_state.get("fx_label_results", [])
    label_name = st.session_state.get("fx_label_name", drug)
    if not results:
        if st.session_state.get("fx_label_name") == drug and st.session_state.get("fx_label_results") == []:
            _render_status_card(labels("No public FDA label records matched this search term. Try the active ingredient or a shorter product name.", "لم يتم العثور على سجلات نشرات FDA عامة تطابق عبارة البحث. جرّب المادة الفعالة أو اسماً أقصر للمنتج."), "◎", labels("No matching label records", "لا توجد سجلات نشرات مطابقة"))
        else:
            _render_status_card(labels("Choose a drug and retrieve its public FDA label. Each label section then opens in its own full-size window.", "اختر دواءً واسترجع نشرته العامة من FDA. يُفتح كل قسم من النشرة في نافذة بحجم كامل."), "⚗", labels("Select a drug to begin", "اختر دواءً للبدء"))
        return

    sections = ["boxed_warning", "indications_and_usage", "dosage_and_administration", "contraindications", "warnings_and_cautions", "warnings", "precautions", "adverse_reactions", "drug_interactions", "use_in_specific_populations"]
    records = []
    for section in sections:
        snippets = []
        for result in results:
            value = result.get(section) or []
            snippets.extend(value if isinstance(value, list) else [value])
        if snippets:
            records.append({"Section": section.replace("_", " ").title(), "Retrieved text excerpts": "\n\n".join(map(str, snippets))[:12000]})
    section_text = {record["Section"].casefold(): record["Retrieved text excerpts"].casefold() for record in records}
    st.success(labels(f"Retrieved {len(results)} label record(s) for {label_name}. Select a section to read it in full.", f"تم استرجاع {len(results)} سجل/سجلات نشرة للدواء {label_name}. اختر قسماً لقراءته كاملاً."))

    # Label sections: one button per section, each opens a full-size pop-up window.
    st.markdown(f"**{labels('Label sections', 'أقسام النشرة')}**")
    section_cols = st.columns(4, gap="small")
    for index, record in enumerate(records):
        with section_cols[index % 4]:
            if st.button(record["Section"], key=f"fx_label_section_{index}", icon=":material/description:", use_container_width=True):
                def _section_body(text=record["Retrieved text excerpts"]):
                    with st.container(height=540):
                        st.write(text)
                _open_popup(f"{record['Section']} · {label_name}", _section_body)

    st.markdown(f"**{labels('Analysis', 'التحليل')}**")
    action_cols = st.columns(3, gap="small")
    with action_cols[0]:
        if signal_function is not None and st.button(labels("Local FAERS signal cross-reference", "مقارنة الإشارات المحلية مع النشرة"), key="fx_label_signal_open", icon=":material/compare_arrows:", use_container_width=True):
            def _signal_body():
                local_signals = signal_function(label_name)
                if local_signals is None or local_signals.empty:
                    st.caption(labels("No local signals are available for this drug.", "لا تتوفر إشارات محلية لهذا الدواء."))
                    return
                cross_rows = []
                for _, signal in local_signals.iterrows():
                    term = str(signal.get("reaction", ""))
                    matched = [name for name, text in section_text.items() if term.casefold() in text]
                    cross_rows.append({
                        "Reaction": term, "FAERS reports": int(signal.get("reports", 0)),
                        "PRR": signal.get("prr"), "ROR": signal.get("ror"),
                        "Potential label text sections": ", ".join(matched) if matched else "No exact phrase match — manual review",
                    })
                st.dataframe(pd.DataFrame(cross_rows), use_container_width=True, hide_index=True, height=420)
                st.caption(labels("This is literal phrase matching, not semantic clinical equivalence. Synonyms, MedDRA preferred terms, spelling, product, label revision and context require manual review.", "هذه مطابقة حرفية للعبارات وليست تكافؤاً سريرياً دلالياً. تتطلب المرادفات ومصطلحات MedDRA والتهجئة والمنتج وإصدار النشرة والسياق مراجعة يدوية."))
            _open_popup(labels("Local FAERS signal cross-reference", "مقارنة الإشارات المحلية مع النشرة") + f": {label_name}", _signal_body)
    with action_cols[1]:
        if ai_function is not None and records and st.button(labels("Label-grounded AI summary", "ملخص للنشرة بالذكاء الاصطناعي"), key="fx_label_ai_open", icon=":material/auto_awesome:", use_container_width=True):
            def _ai_body():
                if st.button(labels("Generate summary", "إنشاء الملخص"), key="fx_label_ai_summary", type="primary"):
                    context = "\n\n".join(f"[{record['Section']}]\n{record['Retrieved text excerpts'][:5000]}" for record in records)
                    prompt = (
                        "Summarize only the following retrieved public FDA label excerpts. Cite the section headings in prose. "
                        "Do not infer beyond the supplied wording, do not make treatment recommendations, and do not claim the text "
                        "matches a particular FAERS report's product or version. Distinguish label text from reporting signals.\n\n"
                        f"Selected search term: {label_name}\n{context}"
                    )
                    ai_loading = st.empty()
                    _render_status_card(
                        labels("Preparing a label-grounded summary from the retrieved excerpts…", "جارٍ إعداد ملخص مستند إلى النشرة من المقتطفات المسترجعة…"),
                        icon="✦", title=labels("Generating the FDA label summary", "جارٍ إنشاء ملخص نشرة FDA"),
                        tone="info", loading=True, container=ai_loading,
                    )
                    try:
                        answer, error = ai_function(prompt)
                    finally:
                        ai_loading.empty()
                    if answer:
                        st.session_state.fx_label_ai_text = answer
                        st.session_state.fx_label_ai_error = None
                    else:
                        st.session_state.fx_label_ai_error = str(error or "AI response unavailable")
                if st.session_state.get("fx_label_ai_error"):
                    st.warning(st.session_state.fx_label_ai_error)
                if st.session_state.get("fx_label_ai_text"):
                    st.markdown(st.session_state.fx_label_ai_text)
                else:
                    st.caption(labels("Press Generate summary to summarize only the retrieved label text.", "اضغط إنشاء الملخص لتلخيص نص النشرة المسترجع فقط."))
            _open_popup(labels("Label-grounded AI summary", "ملخص للنشرة بالذكاء الاصطناعي") + f": {label_name}", _ai_body)
    with action_cols[2]:
        st.download_button("⇩  " + labels("Download label excerpts (CSV)", "تنزيل مقتطفات النشرة (CSV)"), pd.DataFrame(records).to_csv(index=False).encode("utf-8-sig"), file_name="fda_label_evidence.csv", mime="text/csv", key="fx_label_csv", use_container_width=True)
    st.caption(labels("The retrieved label may not correspond to the exact branded product, formulation, revision, or indication represented in a report. No text match does not prove that an event is unlabeled. This feature is not clinical advice.", "قد لا تتطابق النشرة المسترجعة مع المنتج التجاري أو الشكل الصيدلاني أو الإصدار أو الاستطباب المحدد في التقرير. عدم العثور على تطابق لا يثبت أن الحدث غير مدرج في النشرة. هذه الميزة ليست نصيحة طبية."))


def inject_responsive_css(st_module):
    """Central clinical UI system shared by all feature pages."""
    st_module.markdown(
        """<style>
        :root {
          --faers-blue:#1D6FD8; --faers-navy:#557D98; --faers-teal:#0D9488;
          --faers-cyan:#0284C7; --faers-amber:#D97706; --faers-coral:#DC2626;
          --faers-radius:12px;
        }
        .block-container {padding-top:1.2rem;padding-bottom:2rem;max-width:1500px;}
        [data-testid="stMetric"] {
          background:var(--secondary-background-color);padding:.82rem .95rem;
          border-radius:var(--faers-radius);border:1px solid rgba(128,128,128,.16);
          min-width:0;box-shadow:0 3px 12px rgba(91,137,166,.055);
        }
        [data-testid="stMetricLabel"], [data-testid="stMetricValue"], [data-testid="stMetricDelta"] {min-width:0;}
        [data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;white-space:normal;overflow-wrap:anywhere;line-height:1.14;}
        [data-testid="stDataFrame"], [data-testid="stTable"] {border-radius:var(--faers-radius);overflow:hidden;border:1px solid rgba(128,150,170,.18);font-variant-numeric:tabular-nums;}
        [data-testid="stDataFrame"] *, [data-testid="stTable"] *, .coach-table td, .coach-table th {font-variant-numeric:tabular-nums;}
        .stPlotlyChart, [data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"], [data-testid="stPyplotChart"] {border-radius:var(--faers-radius);overflow:hidden;max-width:100%;min-width:0;background:transparent;}
        .kpi-card, .dark-panel-card, .ledger-item,
        [data-testid="stMetric"], [data-testid="stDataFrame"], [data-testid="stTable"],
        [data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"], [data-testid="stPyplotChart"],
        [data-testid="stExpander"] details, .faers-status-card,
        .drug-visual-card, .network-graph-card, .coach-table-wrap {
          border:1px solid rgba(128,150,170,.22); border-radius:12px;
          transition:transform .17s ease, box-shadow .17s ease, border-color .17s ease;
        }
        .kpi-card, .dark-panel-card, .ledger-item, .lime-hero-card, .lime-sub-box,
        .coach-table-wrap, .chart-note, .faers-status-card,
        [class*="st-key-drug_visual_card_"], [class*="st-key-network_graph_card"] {padding:12px 14px;}
        .kpi-card:hover, .dark-panel-card:hover, .ledger-item:hover,
        [data-testid="stMetric"]:hover, [data-testid="stDataFrame"]:hover,
        [data-testid="stTable"]:hover, [data-testid="stPlotlyChart"]:hover,
        [data-testid="stVegaLiteChart"]:hover, [data-testid="stPyplotChart"]:hover,
        [data-testid="stExpander"] details:hover, .faers-status-card:hover,
        [class*="st-key-drug_visual_card_"]:hover, [class*="st-key-network_graph_card"]:hover,
        .coach-table-wrap:hover {
          transform:translateY(-1px); box-shadow:0 7px 18px rgba(91,137,166,.095); border-color:rgba(29,111,216,.26);
        }
        @media (prefers-reduced-motion: reduce) {
          .kpi-card, .dark-panel-card, .ledger-item, .lime-hero-card, .lime-sub-box,
          .coach-table-wrap, [class*="st-key-drug_visual_card_"], [class*="st-key-network_graph_card"],
          .chart-note, [data-testid="stMetric"],
          [data-testid="stDataFrame"], [data-testid="stTable"], [data-testid="stPlotlyChart"],
          [data-testid="stVegaLiteChart"], [data-testid="stPyplotChart"], .faers-status-card,
          .stButton > button, .stDownloadButton > button {transition:none!important;transform:none!important;}
        }
        [data-testid="stAlert"] {border-radius:12px;border-width:1px;line-height:1.55;}
        [data-testid="stCaptionContainer"] {line-height:1.55;color:var(--text-color);opacity:.78;}
        h1, h2, h3, h4 {line-height:1.28;letter-spacing:-.018em;}
        [data-testid="stExpander"] details {border-radius:12px;border-color:rgba(128,150,170,.22);overflow:hidden;}
        .stButton > button, .stDownloadButton > button {border-radius:10px;transition:transform .16s ease,box-shadow .16s ease,border-color .16s ease;}
        .stButton > button:hover, .stDownloadButton > button:hover {transform:translateY(-1px);box-shadow:0 5px 14px rgba(91,137,166,.11);}
        [class*="st-key-dashboard_kpi_"] [data-testid="stMetric"] {
          min-height:112px;border:1px solid rgba(113,160,190,.25)!important;
          border-top:3px solid var(--faers-blue)!important;border-radius:12px!important;
          box-shadow:0 4px 14px rgba(19,76,111,.055);transition:transform .17s ease,box-shadow .17s ease;
        }
        [class*="st-key-dashboard_kpi_0"] [data-testid="stMetric"] {border-top-color:var(--faers-blue)!important;}
        [class*="st-key-dashboard_kpi_1"] [data-testid="stMetric"] {border-top-color:var(--faers-teal)!important;}
        [class*="st-key-dashboard_kpi_2"] [data-testid="stMetric"] {border-top-color:var(--faers-cyan)!important;}
        [class*="st-key-dashboard_kpi_3"] [data-testid="stMetric"] {border-top-color:var(--faers-coral)!important;}
        [class*="st-key-dashboard_kpi_"] [data-testid="stMetric"]:hover {transform:translateY(-2px);box-shadow:0 9px 22px rgba(19,76,111,.12);}
        [class*="st-key-dashboard_kpi_"] [data-testid="stMetricValue"] {overflow:visible;white-space:normal;overflow-wrap:anywhere;font-variant-numeric:tabular-nums;line-height:1.12;}
        [class*="st-key-drug_visual_card_"] {border:1px solid rgba(113,160,190,.30);border-radius:14px;padding:12px 14px;background:linear-gradient(135deg,var(--secondary-background-color),rgba(29,111,216,.06));backdrop-filter:blur(10px);box-shadow:0 6px 20px rgba(21,83,119,.08);margin:8px 0 14px;}
        [class*="st-key-drug_visual_card_"] [data-testid="stMetric"] {background:var(--secondary-background-color);border:1px solid rgba(130,170,194,.28);padding:8px 10px;border-radius:10px;}
        [class*="st-key-drug_visual_card_"] [data-testid="stMetricValue"] {font-size:1.3rem;white-space:normal;overflow-wrap:anywhere;}
        [class*="st-key-network_graph_card"] {border:1px solid rgba(113,160,190,.30);border-radius:14px;padding:10px 12px;background:linear-gradient(145deg,var(--secondary-background-color),rgba(13,148,136,.05));backdrop-filter:blur(10px);box-shadow:0 6px 20px rgba(15,75,110,.08);margin:8px 0 14px;}
        .faers-status-card {display:flex;align-items:flex-start;gap:11px;width:100%;min-width:0;padding:13px 15px;margin:8px 0 12px;border:1px solid rgba(128,150,170,.24);border-radius:12px;background:linear-gradient(135deg,var(--secondary-background-color),rgba(232,244,252,.55));box-shadow:0 4px 14px rgba(91,137,166,.075);}
        .faers-status-card .status-icon {flex:0 0 34px;width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:rgba(29,111,216,.10);color:var(--faers-navy);font-weight:900;}
        .faers-status-card .status-brand-icon {flex:0 0 32px;width:32px;height:32px;border-radius:8px;background:#F8FBFE;border:1px solid rgba(128,150,170,.30);overflow:hidden;padding:2px;display:flex;align-items:center;justify-content:center;box-sizing:border-box;}
        .faers-status-card .status-brand-icon img {width:26px;height:26px;max-width:26px;max-height:26px;object-fit:contain;object-position:center;border-radius:4px;display:block;}
        .faers-status-card .status-copy {min-width:0;flex:1;}
        .faers-status-card .status-title {font-size:.92rem;font-weight:800;margin:0 0 3px;color:var(--text-color);}
        .faers-status-card .status-message {font-size:.82rem;line-height:1.58;color:var(--text-color);opacity:.82;overflow-wrap:anywhere;}
        .faers-status-warning .status-icon {background:rgba(217,119,6,.12)!important;color:var(--faers-amber)!important;}
        .faers-status-risk .status-icon {background:rgba(220,38,38,.10)!important;color:var(--faers-coral)!important;}
        .faers-status-success .status-icon {background:rgba(13,148,136,.12)!important;color:var(--faers-teal)!important;}
        .faers-ingredient-pill {display:inline-flex;align-items:center;gap:5px;border-radius:999px;padding:4px 9px;background:rgba(13,148,136,.10);color:#0F766E;border:1px solid rgba(13,148,136,.2);font-size:.76rem;font-weight:750;}
        [dir="rtl"], [dir="rtl"] p, [dir="rtl"] h1, [dir="rtl"] h2, [dir="rtl"] h3, [dir="rtl"] h4,
        [dir="rtl"] label, [dir="rtl"] [data-testid="stCaptionContainer"] {text-align:right;line-height:1.75;}
        [dir="rtl"] .faers-status-card, [dir="rtl"] .drug-visual-card, [dir="rtl"] .network-graph-card {direction:rtl;text-align:right;}
        [dir="rtl"] .chart-note {border-radius:12px!important; text-align:right;}
        @media (max-width:900px) {
          .block-container {padding-left:1rem;padding-right:1rem;}
          [data-testid="stHorizontalBlock"] {gap:.65rem!important;}
        }
        @media (max-width:760px) {
          .block-container {padding-left:.72rem;padding-right:.72rem;}
          [data-testid="stMetricValue"] {font-size:1.3rem;}
          [data-testid="stSidebar"] {min-width:250px;}
          [data-testid="stHorizontalBlock"] > [data-testid="column"] {min-width:100%!important;flex:1 1 100%!important;width:100%!important;}
          [class*="st-key-dashboard_kpi_"] [data-testid="stMetric"] {min-height:96px;}
          .faers-status-card {padding:11px 12px;}
        }
        @media (max-width:420px) {
          .block-container {padding-left:.55rem;padding-right:.55rem;}
          [data-testid="stMetricValue"] {font-size:1.18rem;}
          .stPlotlyChart {margin-left:-2px;margin-right:-2px;}
        }
        @media (min-width:1024px) {
          [data-testid="stVerticalBlock"] {gap:.35rem!important;}
          [data-testid="stHorizontalBlock"] {gap:.65rem!important;}
          [class*="st-key-dashboard_kpi_"] [data-testid="stMetric"] {min-height:62px!important;padding:.35rem .6rem!important;}
          [class*="st-key-dashboard_kpi_"] [data-testid="stMetricValue"] {font-size:1.35rem!important;line-height:1.1!important;}
          [class*="st-key-drug_visual_card_"] {padding:7px 9px!important;margin:4px 0 6px!important;}
          [class*="st-key-drug_visual_card_"] [data-testid="stMetricValue"] {font-size:1.15rem!important;}
          [data-testid="stDataFrame"], [data-testid="stTable"] {max-height:220px!important;overflow:auto!important;}
          [data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"], [data-testid="stPyplotChart"] {max-height:235px!important;overflow:hidden!important;}
          .faers-status-card {padding:7px 9px!important;margin:4px 0 6px!important;}
          .faers-status-card .status-title {font-size:.80rem!important;}
          .faers-status-card .status-message {font-size:.70rem!important;line-height:1.35!important;}
        }
        </style>""",
        unsafe_allow_html=True,
    )

# Public functions consumed by app.py. Keep this contract synchronized with
# app.py's _FEATURES_API tuple; tests verify that every name is callable.
__all__ = (
    "build_report_universe",
    "inject_responsive_css",
    "render_dashboard",
    "render_signal_explorer",
    "render_heatmap",
    "render_timeline",
    "clean_faers_drugname",
    "render_multi_comparison",
    "render_report_generator",
    "render_network",
    "render_label_explorer",
    "render_drug_visual",
    "render_status_card",
    "build_quarterly_trend_figure",
)
