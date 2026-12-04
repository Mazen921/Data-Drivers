"""FAERS loading, report deduplication, and normalized report-level data.

This module contains no Streamlit UI code. It prepares report/drug-row frames;
all analyses still need to identify their denominator explicitly.
"""
from __future__ import annotations

import io
import re
from collections import Counter
from itertools import chain
from pathlib import Path
from typing import Callable, Optional

import pandas as pd


# FAERS seriousness is defined by regulatory outcome criteria, not symptom
# intensity. In particular, "severe" alone is not equivalent to "serious".
_SERIOUS_OUTCOME_TOKENS = {
    "DE", "DEATH", "FATAL",
    "LT", "LIFE THREATENING",
    "HO", "HOSPITALIZATION", "HOSPITALISATION",
    "HOSPITALIZATION INITIAL OR PROLONGED",
    "HOSPITALISATION INITIAL OR PROLONGED",
    "DS", "DISABILITY",
    "CA", "CONGENITAL ANOMALY",
    "RI", "REQUIRED INTERVENTION",
    "OT", "OTHER SERIOUS",
    "OTHER SERIOUS IMPORTANT MEDICAL EVENT",
    "OTHER IMPORTANT MEDICAL EVENT",
}
_SERIOUS_SEVERITY_TOKENS = {"SERIOUS", "FATAL", "DEATH", "LIFE THREATENING"}
_TRUE_SERIOUS_FLAGS = {"1", "Y", "YES", "TRUE", "T", "SERIOUS"}

def _iter_field_terms(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)): 
        values = value
    else:
        try:
            if pd.isna(value):
                return []
        except (TypeError, ValueError):
            pass
        values = re.split(r"[;,|]", str(value))
    return [str(item).strip() for item in values if item is not None and str(item).strip()]

def _normalize_serious_token(value: str) -> str:
    token = re.sub(r"[^A-Z0-9]+", " ", str(value).upper()).strip()
    return re.sub(r"\s+", " ", token)

def _flag_is_serious(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and not pd.isna(value):
        return value == 1
    return any(_normalize_serious_token(term) in _TRUE_SERIOUS_FLAGS for term in _iter_field_terms(value))

def _has_serious_phrase(tokens: set[str], known_terms: set[str]) -> bool:
    """Match exact terms and code-prefixed/suffixed label variants."""
    for token in tokens:
        # Explicit negation must never be interpreted as a positive outcome.
        if token.startswith(("NON ", "NOT ", "NO ")):
            continue
        if token in known_terms:
            return True
        if any(token.startswith(term + " ") or token.endswith(" " + term) for term in known_terms if len(term) > 2):
            return True
    return False

def row_indicates_serious(outcomes=None, severity=None, serious_flag=None) -> bool:
    """Return whether one source row meets a recorded FAERS serious criterion.

    Serious outcomes are death, life-threatening, hospitalization, disability,
    congenital anomaly, required intervention, or another serious medical event.
    A generic "severe" intensity label alone is intentionally not sufficient.
    """
    if _flag_is_serious(serious_flag):
        return True
    outcome_tokens = {_normalize_serious_token(term) for term in _iter_field_terms(outcomes)}
    if _has_serious_phrase(outcome_tokens, _SERIOUS_OUTCOME_TOKENS):
        return True
    severity_tokens = {_normalize_serious_token(term) for term in _iter_field_terms(severity)}
    return _has_serious_phrase(severity_tokens, _SERIOUS_SEVERITY_TOKENS)


def discover_data_path(data_file: str, alt_data_file: str, base_dir: Optional[Path] = None) -> Optional[str]:
    """Find a primary CSV/Parquet source or a folder of quarterly extracts."""
    script_dir = Path(base_dir or Path(__file__).resolve().parent)
    cwd = Path.cwd()
    quarter_dirs = [cwd / "data" / "faers_quarters", script_dir / "data" / "faers_quarters"]
    for directory in quarter_dirs:
        if directory.is_dir() and (any(directory.glob("*.parquet")) or any(directory.glob("*.csv"))):
            return str(directory)

    names = (data_file, "faers_final.parquet", alt_data_file)
    candidates = []
    for fname in names:
        candidates.extend((cwd / fname, script_dir / fname, cwd / "data" / fname, script_dir / "data" / fname))
    for parent in list(script_dir.parents)[:4]:
        for fname in names:
            candidates.extend((parent / fname, parent / "data" / fname))
    return next((str(candidate) for candidate in candidates if candidate.is_file()), None)


def read_dataset_path(path: str) -> pd.DataFrame:
    """Read one CSV/Parquet file or combine same-format quarterly extracts.

    Mixing CSV and Parquet files in one quarter folder is rejected to prevent
    accidentally loading the same quarter twice in two formats.
    """
    source = Path(path)
    if source.is_dir():
        parquet_files = sorted(source.glob("*.parquet"))
        csv_files = sorted(source.glob("*.csv"))
        if parquet_files and csv_files:
            raise ValueError(
                "The data/faers_quarters folder contains both CSV and Parquet files. "
                "Keep one format in that folder to avoid double-counting quarterly records."
            )
        files = parquet_files or csv_files
        if not files:
            return pd.DataFrame()
        if parquet_files:
            try:
                import duckdb
                paths_sql = ", ".join("'" + str(item).replace("'", "''") + "'" for item in parquet_files)
                return duckdb.query(
                    f"SELECT * FROM read_parquet([{paths_sql}], union_by_name=true)"
                ).to_df()
            except ImportError:
                return pd.concat((pd.read_parquet(item) for item in parquet_files), ignore_index=True, sort=False)
        return pd.concat((pd.read_csv(item, low_memory=False) for item in csv_files), ignore_index=True, sort=False)
    if source.suffix.lower() == ".parquet":
        return pd.read_parquet(source)
    return pd.read_csv(source, low_memory=False)


def latest_case_version(data: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Keep the highest numeric CASEVERSION per known CASEID.

    Rows without CASEID are retained unchanged; grouping all null case IDs
    together would incorrectly discard unrelated reports.
    """
    by_lower = {str(column).casefold(): column for column in data.columns}
    case_col = by_lower.get("caseid")
    version_col = by_lower.get("caseversion")
    if not case_col or not version_col:
        return data, "CASEID/CASEVERSION unavailable; no version-level deduplication"

    versions = pd.to_numeric(data[version_col], errors="coerce")
    known_case = data[case_col].notna()
    if versions[known_case].notna().sum() == 0:
        return data, "CASEVERSION contains no numeric values for known CASEID; no version-level deduplication"

    latest = versions[known_case].groupby(data.loc[known_case, case_col]).transform("max")
    known_keep = versions.loc[known_case].eq(latest) | (versions.loc[known_case].isna() & latest.isna())
    keep = ~known_case
    keep.loc[known_case] = known_keep
    reduced = data.loc[keep].copy()
    return reduced, f"latest CASEVERSION retained by {case_col}/{version_col}; rows without CASEID retained"


def collapse_report_rows_by_id(sub: pd.DataFrame, id_col: Optional[str]) -> pd.DataFrame:
    """Create one row per report ID while retaining every reaction/outcome term."""
    if sub.empty:
        return pd.DataFrame(columns=[id_col, "_se", "_outcomes"] if id_col else ["_se", "_outcomes"])
    if not id_col or id_col not in sub.columns:
        return sub[[column for column in ("_se", "_outcomes") if column in sub.columns]].copy()
    cols = [id_col] + [column for column in ("_se", "_outcomes", "_serious_report") if column in sub.columns]
    work = sub[cols]
    aggregations = {
        column: (
            (lambda series: series.fillna(False).astype(bool).any())
            if column == "_serious_report"
            else lambda series: list(dict.fromkeys(
                chain.from_iterable(item if isinstance(item, list) else [] for item in series)
            ))
        )
        for column in cols if column != id_col
    }
    return work.groupby(id_col, dropna=False, as_index=False).agg(aggregations).reset_index(drop=True)


def load_faers_frame(
    path: Optional[str],
    upload_bytes: Optional[bytes],
    upload_name: str,
    unique_only: bool,
    required_cols: list[str],
    country_resolver: Callable,
):
    """Load and normalize FAERS-like rows, returning drug and report frames."""
    source_label = "DATASET NOT FOUND"
    try:
        if upload_bytes is not None:
            suffix = Path(upload_name).suffix.lower()
            if suffix in (".xlsx", ".xls"):
                data = pd.read_excel(io.BytesIO(upload_bytes))
            elif suffix == ".parquet":
                data = pd.read_parquet(io.BytesIO(upload_bytes))
            else:
                data = pd.read_csv(io.BytesIO(upload_bytes), low_memory=False)
            source_label = f"UPLOADED: {upload_name}"
        elif path and Path(path).exists():
            data = read_dataset_path(path)
            source_label = f"FAERS DATASET: {Path(path).name}"
        else:
            data = pd.DataFrame(columns=required_cols)
    except Exception as exc:
        empty = pd.DataFrame(columns=required_cols)
        return empty, {}, {
            "n_raw": 0, "source_label": source_label,
            "load_error": f"Could not load the selected data source: {type(exc).__name__}: {exc}",
            "missing": required_cols,
        }, pd.DataFrame(), {}

    meta = {"n_raw": len(data), "source_label": source_label}
    missing = [column for column in required_cols if column not in data.columns]
    if missing:
        meta["missing"] = missing
        return data, {}, meta, pd.DataFrame(), {}
    if data.empty:
        meta["missing"] = required_cols
        return data, {}, meta, pd.DataFrame(), {}

    data = data.copy()
    data["drugname"] = data["drugname"].astype("string").str.strip().str.upper()
    if "ingredient" in data.columns:
        data["ingredient"] = data["ingredient"].astype("string").str.strip().str.upper().replace("", pd.NA)

    # Calculate source-row seriousness before optional drug-row deduplication.
    # This protects report-level seriousness from the "count each drug once"
    # toggle: any qualifying row marks its entire primaryid as serious.
    outcome_source = data["outcomes"] if "outcomes" in data.columns else pd.Series([None] * len(data), index=data.index)
    severity_source = data["outcome_severity"] if "outcome_severity" in data.columns else pd.Series([None] * len(data), index=data.index)
    flag_column = next((column for column in data.columns if str(column).casefold() in {
        "serious", "is_serious", "serious_report", "seriousness"
    }), None)
    flag_source = data[flag_column] if flag_column else pd.Series([None] * len(data), index=data.index)
    data["_serious_row"] = [
        row_indicates_serious(outcome, severity, flag)
        for outcome, severity, flag in zip(outcome_source, severity_source, flag_source)
    ]
    if "primaryid" in data.columns:
        known_ids = data["primaryid"].notna()
        serious_by_report = data.loc[known_ids].groupby("primaryid", sort=False)["_serious_row"].any()
        data["_serious_report"] = data["_serious_row"].astype(bool)
        data.loc[known_ids, "_serious_report"] = (
            data.loc[known_ids, "primaryid"].map(serious_by_report).fillna(False).astype(bool)
        )
    else:
        data["_serious_report"] = data["_serious_row"].astype(bool)

    dedup_note = "duplicate rows retained"
    if unique_only:
        data, dedup_note = latest_case_version(data)
        if "primaryid" in data.columns:
            data = data.drop_duplicates(["primaryid"] + [column for column in ("drugname", "suspect") if column in data.columns])
    data = data.reset_index(drop=True)
    meta["deduplication"] = dedup_note
    meta["n_rows"] = len(data)
    meta["n_reports"] = data["primaryid"].nunique() if "primaryid" in data.columns else len(data)

    def split_terms(value, separators):
        return list(dict.fromkeys(term.strip() for term in re.split(separators, str(value)) if term.strip()))

    data["_se"] = data["side_effects"].fillna("").apply(lambda value: split_terms(value, r";"))
    if "outcomes" in data.columns:
        data["_outcomes"] = data["outcomes"].fillna("").apply(lambda value: split_terms(value, r"[;,]"))
    else:
        data["_outcomes"] = [[] for _ in range(len(data))]

    country_col = "reporter_country" if "reporter_country" in data.columns else (
        "occr_country" if "occr_country" in data.columns else None
    )
    if country_col:
        raw_country = data[country_col].fillna("Unspecified").astype(str).str.strip()
        data["reporter_country"] = raw_country.apply(
            lambda value: (country_resolver(value) or (None, None, value))[2]
        )

    if "year" in data.columns and "quarter" in data.columns:
        data["_period"] = data["year"].astype(str) + " " + data["quarter"].astype(str)
        period_base = data.drop_duplicates("primaryid") if "primaryid" in data.columns else data
        period_counts = period_base["_period"].value_counts()
        meta["period_equal"] = bool(
            (period_counts.between(period_counts.median() * 0.95, period_counts.median() * 1.05)).mean() >= 0.8
        ) if len(period_counts) else False
        meta["period_range"] = (min(period_counts.index), max(period_counts.index)) if len(period_counts) else None

    if "event_dt" in data.columns and "start_dt" in data.columns:
        days_to_event = (
            pd.to_datetime(data["event_dt"], errors="coerce")
            - pd.to_datetime(data["start_dt"], errors="coerce")
        ).dt.days
        data["_tto"] = days_to_event.where((days_to_event >= 0) & (days_to_event <= 3650))

    id_col = "primaryid" if "primaryid" in data.columns else None
    report_df = collapse_report_rows_by_id(data, id_col)
    global_reactions = Counter(chain.from_iterable(report_df["_se"])) if "_se" in report_df.columns else Counter()
    drug_counts_by_col = {}
    for drug_col in ("drugname", "ingredient"):
        if drug_col in data.columns:
            if id_col:
                drug_counts_by_col[drug_col] = data.groupby(drug_col)[id_col].nunique().sort_values(ascending=False)
            else:
                drug_counts_by_col[drug_col] = data[drug_col].value_counts()
    meta["n_reports"] = len(report_df) if not report_df.empty else len(data)
    return data, dict(global_reactions), meta, report_df, drug_counts_by_col
