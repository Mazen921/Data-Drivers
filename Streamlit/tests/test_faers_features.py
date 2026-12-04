import pandas as pd

from faers_features import (
    build_report_universe,
    pair_signal_table,
    time_series,
    demographic_summary,
    comparison_summary,
    quality_summary,
    network_data,
    build_research_report,
)


def sample_rows():
    return pd.DataFrame({
        "primaryid": [1, 1, 2, 3, 4, None, None],
        "drugname": ["DRUG A", "DRUG B", "DRUG A", "DRUG C", "DRUG B", "DRUG A", "DRUG A"],
        "side_effects": ["Nausea; Pancreatitis", "Nausea", "Rash", "Pancreatitis", "Nausea", "Rash", "Rash"],
        "outcomes": ["DE", "DE", "", "HO", "", "", ""],
        "age_grp_cleaned": ["65+", "65+", "45-64", "18-44", "45-64", "Unknown", "Unknown"],
        "age_cleaned": [70, 70, 55, 30, 50, None, None],
        "sex": ["M", "M", "F", "F", "M", None, None],
        "route_cleaned": ["Oral"] * 7,
        "outcome_severity": ["fatal", "fatal", "other", "serious", "other", "other", "other"],
        "reporter_country": ["US", "US", "GB", "US", "JP", None, None],
        "year": [2024, 2024, 2024, 2023, 2023, 2022, 2022],
        "quarter": ["Q1", "Q1", "Q2", "Q4", "Q3", "Q1", "Q1"],
        "suspect": ["primary", "concomitant", "primary", "primary", "secondary", "primary", "primary"],
    })


def test_build_report_universe_collapses_drug_rows_but_not_missing_ids():
    reports = build_report_universe(sample_rows(), "drugname", "primaryid")
    # IDs 1–4 collapse to four reports; each missing-ID row remains independent.
    assert len(reports) == 6
    one = reports[reports["_report_key"] == "1.0"].iloc[0]
    assert set(one["_drugs"]) == {"DRUG A", "DRUG B"}
    assert set(one["_reactions"]) == {"Nausea", "Pancreatitis"}
    assert one["_serious"] is True or bool(one["_serious"]) is True


def test_pair_signal_table_uses_unique_reports_and_returns_expected_pair_count():
    reports = build_report_universe(sample_rows(), "drugname", "primaryid")
    table = pair_signal_table(reports, ["DRUG A"], ["Pancreatitis"], min_pair_reports=1)
    assert len(table) == 1
    row = table.iloc[0]
    # A appears in report 1 and 2; pancreatitis appears in reports 1 and 3.
    assert row["reports"] == 1
    assert row["drug_reports"] == 4
    assert row["event_reports"] == 2
    assert row["prr"] > 0
    assert 0 <= row["q_value"] <= 1


def test_time_series_and_demographic_summary_are_report_level():
    reports = build_report_universe(sample_rows(), "drugname", "primaryid")
    trend = time_series(reports)
    assert trend["reports"].sum() == len(reports)
    age = demographic_summary(reports, "sex", "DRUG A")
    assert age["reports"].sum() == 4  # report 1, report 2 and two missing-ID rows
    assert set(age["group"]) <= {"M", "F", "Unknown"}


def test_comparison_quality_network_and_report_exports_are_populated():
    rows = sample_rows()
    reports = build_report_universe(rows, "drugname", "primaryid")
    reaction_rows, outcome_rows, kpis = comparison_summary(reports, ["DRUG A", "DRUG B"])
    assert set(kpis["drug"]) == {"DRUG A", "DRUG B"}
    assert not reaction_rows.empty
    assert not outcome_rows.empty

    metrics, missing = quality_summary(rows, reports, {"n_raw": 10, "source_label": "sample"})
    assert "Unique reports" in set(metrics["metric"])
    assert "missing_pct" in missing.columns

    nodes, edges = network_data(reports, 5, 5, min_cob_reports=1)
    assert not nodes.empty
    assert not edges.empty

    report = build_research_report("DRUG A", reports, "sample", ("2022 Q1", "2024 Q2"))
    assert "FAERS Exploratory Safety Report" in report
    assert "not incidence, absolute risk, or causal effects" in report


def test_bh_is_calculated_before_minimum_co_report_display_filter():
    reports = build_report_universe(sample_rows(), "drugname", "primaryid")
    full_family = pair_signal_table(reports, ["DRUG A"], ["Pancreatitis", "Rash"], min_pair_reports=0)
    filtered = pair_signal_table(reports, ["DRUG A"], ["Pancreatitis", "Rash"], min_pair_reports=2)
    assert len(full_family) == 2
    assert not filtered.empty
    assert set(filtered["reports"]) == {3}
    full_rash = full_family[full_family["reaction"] == "Rash"].iloc[0]
    filtered_rash = filtered[filtered["reaction"] == "Rash"].iloc[0]
    assert full_rash["q_value"] == filtered_rash["q_value"]
