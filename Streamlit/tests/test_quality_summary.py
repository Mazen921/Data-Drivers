import numpy as np
import pandas as pd

from faers_features import quality_summary


def _metric_value(metrics, name):
    row = metrics.loc[metrics["metric"] == name, "value"]
    assert len(row) == 1
    return int(row.iloc[0])


def test_quality_summary_handles_list_and_dict_columns_and_counts_exact_duplicates():
    rows = pd.DataFrame(
        {
            "primaryid": [1, 1, 2, 2, 3],
            "drugname": ["A", "A", "B", "B", "C"],
            "suspect": ["PS", "PS", "SS", "SS", "PS"],
            "_se": [["Nausea"], ["Nausea"], ["Headache"], ["Headache"], ["Rash"]],
            "_outcomes": [["DE"], ["DE"], [], [], None],
            "metadata": [{"a": 1}, {"a": 1}, {"a": 2}, {"a": 3}, None],
        }
    )
    reports = pd.DataFrame({"primaryid": [1, 2, 3]})
    original = rows.copy(deep=True)

    metrics, missing = quality_summary(rows, reports, {"n_raw": 5})

    assert _metric_value(metrics, "Exact duplicate rows remaining") == 1
    assert _metric_value(metrics, "Duplicate report/drug/role keys remaining") == 2
    pd.testing.assert_frame_equal(rows, original)
    assert set(missing["column"]) == set(rows.columns)


def test_quality_summary_handles_nested_tuples_arrays_sets_and_missing_values():
    rows = pd.DataFrame(
        {
            "primaryid": [10, 10, 11, 11],
            "drugname": ["A", "A", "B", "B"],
            "suspect": ["PS", "PS", "SS", "SS"],
            "nested": [
                ([1, 2], {"x": np.array([3, 4])}),
                ([1, 2], {"x": np.array([3, 4])}),
                ({"set": {"b", "a"}},),
                ({"set": {"a", "b"}},),
            ],
            "optional": [np.nan, np.nan, pd.NA, None],
        }
    )
    reports = pd.DataFrame({"primaryid": [10, 11]})

    metrics, _ = quality_summary(rows, reports)

    assert _metric_value(metrics, "Exact duplicate rows remaining") == 2
    assert _metric_value(metrics, "Duplicate report/drug/role keys remaining") == 2


def test_quality_summary_empty_and_scalar_only_frames_keep_working():
    empty = pd.DataFrame(columns=["primaryid", "drugname", "suspect"])
    metrics_empty, missing_empty = quality_summary(empty, pd.DataFrame())
    assert _metric_value(metrics_empty, "Exact duplicate rows remaining") == 0
    assert missing_empty.empty is False

    scalar = pd.DataFrame(
        {
            "primaryid": [1, 1, 2],
            "drugname": ["A", "A", "B"],
            "suspect": ["PS", "PS", "SS"],
        }
    )
    metrics_scalar, _ = quality_summary(scalar, pd.DataFrame({"primaryid": [1, 2]}))
    assert _metric_value(metrics_scalar, "Exact duplicate rows remaining") == 1
