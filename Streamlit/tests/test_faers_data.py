import io

import pandas as pd

from faers_data import (
    collapse_report_rows_by_id,
    latest_case_version,
    load_faers_frame,
    read_dataset_path,
)

REQUIRED = [
    "drugname", "side_effects", "suspect", "age_grp_cleaned", "sex",
    "route_cleaned", "outcome_severity",
]


def test_latest_case_version_keeps_latest_and_does_not_group_null_case_ids():
    data = pd.DataFrame(
        {
            "CASEID": [10, 10, 20, None, None],
            "CASEVERSION": [1, 2, 1, 1, 2],
            "primaryid": [100, 101, 200, 300, 301],
        }
    )
    result, note = latest_case_version(data)
    assert set(result["primaryid"]) == {101, 200, 300, 301}
    assert "latest CASEVERSION" in note


def test_collapse_report_rows_preserves_distinct_terms():
    rows = pd.DataFrame(
        {
            "primaryid": [1, 1, 2],
            "_se": [["Nausea", "Headache"], ["Nausea"], ["Rash"]],
            "_outcomes": [["HO"], ["DE"], []],
        }
    )
    result = collapse_report_rows_by_id(rows, "primaryid").set_index("primaryid")
    assert result.loc[1, "_se"] == ["Nausea", "Headache"]
    assert result.loc[1, "_outcomes"] == ["HO", "DE"]
    assert len(result) == 2


def test_load_faers_frame_builds_report_counts_after_case_version_filter():
    rows = pd.DataFrame(
        {
            "drugname": ["Drug A", "Drug A", "Drug B", "Drug C"],
            "side_effects": ["Headache", "Nausea", "Rash", "Dizziness"],
            "suspect": ["Primary", "Primary", "Secondary", "Secondary"],
            "age_grp_cleaned": ["Adult"] * 4,
            "sex": ["M", "F", "M", "F"],
            "route_cleaned": ["Oral"] * 4,
            "outcome_severity": ["Other"] * 4,
            "primaryid": [100, 101, 200, 300],
            "CASEID": [10, 10, 20, None],
            "CASEVERSION": [1, 2, 1, 1],
            "ingredient": ["ING A", "ING A", "ING B", "ING C"],
            "reporter_country": ["US"] * 4,
            "year": [2024] * 4,
            "quarter": ["Q1"] * 4,
        }
    )
    data, reactions, meta, report_df, drug_counts = load_faers_frame(
        path=None,
        upload_bytes=rows.to_csv(index=False).encode(),
        upload_name="mini.csv",
        unique_only=True,
        required_cols=REQUIRED,
        country_resolver=lambda value: None,
    )
    assert len(data) == 3
    assert meta["n_reports"] == 3
    assert set(report_df["primaryid"]) == {101, 200, 300}
    assert reactions == {"Nausea": 1, "Rash": 1, "Dizziness": 1}
    assert drug_counts["drugname"].sum() == 3
    assert meta["deduplication"].startswith("latest CASEVERSION")


def test_quarter_folder_rejects_mixed_csv_and_parquet(tmp_path):
    (tmp_path / "2024q1.csv").write_text("a\n1\n")
    (tmp_path / "2024q1.parquet").write_bytes(b"placeholder")
    try:
        read_dataset_path(str(tmp_path))
    except ValueError as exc:
        assert "both CSV and Parquet" in str(exc)
    else:
        raise AssertionError("Mixed formats should be rejected to prevent accidental double counting.")
