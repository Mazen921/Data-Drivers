import io

import pandas as pd

from faers_data import load_faers_frame, row_indicates_serious
from faers_features import build_report_universe, serious_report_metrics

REQUIRED = [
    "drugname", "side_effects", "suspect", "age_grp_cleaned",
    "sex", "route_cleaned", "outcome_severity",
]


def _load(rows, unique_only):
    frame = pd.DataFrame(rows)
    payload = frame.to_csv(index=False).encode("utf-8")
    return load_faers_frame(
        path=None,
        upload_bytes=payload,
        upload_name="synthetic_faers.csv",
        unique_only=unique_only,
        required_cols=REQUIRED,
        country_resolver=lambda value: None,
    )


def test_faers_serious_criteria_use_reported_serious_outcomes_not_severe_intensity():
    assert row_indicates_serious("HO", None)
    assert row_indicates_serious("Hospitalization - Initial or Prolonged", None)
    assert row_indicates_serious("Other Serious (Important Medical Event)", None)
    assert row_indicates_serious("OT - Other Serious (Important Medical Event)", None)
    assert row_indicates_serious("HO - Hospitalization - Initial or Prolonged", None)
    assert row_indicates_serious(None, "fatal")
    assert row_indicates_serious(None, "serious")
    assert not row_indicates_serious("Nausea", "severe")
    assert not row_indicates_serious("Nausea", "non-serious")
    assert not row_indicates_serious("Nausea", "not serious")


def test_serious_report_count_is_independent_of_count_each_drug_once_toggle():
    rows = [
        # Same report/drug/role duplicated. The serious outcome exists only in
        # the row that the unique-drug toggle would otherwise remove.
        {"primaryid": 100, "drugname": "DRUG A", "side_effects": "Nausea", "outcomes": "", "outcome_severity": "severe", "suspect": "PS", "age_grp_cleaned": "Adult", "sex": "F", "route_cleaned": "Oral"},
        {"primaryid": 100, "drugname": "DRUG A", "side_effects": "Nausea", "outcomes": "DE", "outcome_severity": "non-serious", "suspect": "PS", "age_grp_cleaned": "Adult", "sex": "F", "route_cleaned": "Oral"},
        {"primaryid": 200, "drugname": "DRUG B", "side_effects": "Headache", "outcomes": "", "outcome_severity": "non-serious", "suspect": "PS", "age_grp_cleaned": "Adult", "sex": "M", "route_cleaned": "Oral"},
        {"primaryid": 300, "drugname": "DRUG C", "side_effects": "Vomiting", "outcomes": "", "outcome_severity": "severe", "suspect": "PS", "age_grp_cleaned": "Adult", "sex": "F", "route_cleaned": "Oral"},
    ]

    results = []
    for unique_only in (True, False):
        data, _, _, _, _ = _load(rows, unique_only)
        reports = build_report_universe(data, drug_col="drugname", id_col="primaryid")
        results.append(serious_report_metrics(reports))

    assert results == [(3, 1, 33.3), (3, 1, 33.3)]


def test_seriousness_is_or_aggregated_across_source_rows_for_same_report():
    frame = pd.DataFrame([
        {"primaryid": 1, "drugname": "A", "side_effects": "Nausea", "outcomes": "", "outcome_severity": "non-serious"},
        {"primaryid": 1, "drugname": "B", "side_effects": "Nausea", "outcomes": "HO", "outcome_severity": "non-serious"},
        {"primaryid": 2, "drugname": "C", "side_effects": "Headache", "outcomes": "", "outcome_severity": "severe"},
    ])
    reports = build_report_universe(frame, drug_col="drugname", id_col="primaryid")
    assert serious_report_metrics(reports) == (2, 1, 50.0)
    assert reports.loc[reports["_report_key"] == "1", "_serious"].iloc[0]


def test_serious_flag_column_is_honored_when_present():
    assert row_indicates_serious(None, None, "Y")
    assert row_indicates_serious(None, None, True)
    assert not row_indicates_serious(None, None, "N")
