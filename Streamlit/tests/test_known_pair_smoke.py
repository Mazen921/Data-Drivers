"""Optional smoke test for a commonly reviewed FAERS pair.

The repository owner must add the normalized dataset for this test to run.
The test checks that the 2x2 table is computable; it does not assert that the
pair is a signal, because disproportionality depends on the loaded data scope.
"""
from pathlib import Path
import re

import numpy as np
import pandas as pd
import pytest

from faers_stats import disproportionality


ROOT = Path(__file__).resolve().parents[1]
DATA_CANDIDATES = [ROOT / "faers_final.csv", ROOT / "data" / "faers_final.csv"]


def test_semaglutide_pancreatitis_pair_can_be_screened_when_dataset_is_available():
    data_path = next((path for path in DATA_CANDIDATES if path.is_file()), None)
    if data_path is None:
        pytest.skip("The private/local faers_final.csv dataset is not included in this code bundle.")

    frame = pd.read_csv(data_path, low_memory=False)
    required = {"primaryid", "drugname", "side_effects"}
    if not required.issubset(frame.columns):
        pytest.skip(f"Dataset is missing required columns: {sorted(required - set(frame.columns))}")

    drug_values = frame["drugname"].fillna("").astype(str)
    exposed_rows = drug_values.str.contains(r"semaglutide", case=False, regex=True)
    if "ingredient" in frame.columns:
        exposed_rows |= frame["ingredient"].fillna("").astype(str).str.contains(
            r"semaglutide", case=False, regex=True
        )

    pancreatitis_rows = frame["side_effects"].fillna("").astype(str).str.contains(
        r"pancreatitis", case=False, regex=True
    )
    all_report_ids = set(frame["primaryid"].dropna().astype(str))
    exposed_report_ids = set(frame.loc[exposed_rows, "primaryid"].dropna().astype(str))
    event_report_ids = set(frame.loc[pancreatitis_rows, "primaryid"].dropna().astype(str))
    if not exposed_report_ids or not event_report_ids:
        pytest.skip("Semaglutide or pancreatitis is not represented in this dataset extract.")

    a = len(exposed_report_ids & event_report_ids)
    b = len(exposed_report_ids - event_report_ids)
    c = len((all_report_ids - exposed_report_ids) & event_report_ids)
    d = len(all_report_ids - exposed_report_ids - event_report_ids)
    metrics = disproportionality(a, b, c, d)

    assert a + b + c + d == len(all_report_ids)
    assert all(np.isfinite(float(np.asarray(metric).reshape(-1)[0])) for metric in metrics[:5])
