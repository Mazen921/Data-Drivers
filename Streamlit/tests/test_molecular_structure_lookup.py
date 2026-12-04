from unittest.mock import Mock, patch

import pandas as pd

from faers_features import (
    _drug_visual_report_summary,
    _fetch_pubchem_structure_uncached,
    _fetch_rcsb_structure_uncached,
    _is_biologic,
    _parse_sdf_structure,
    _resolve_active_ingredient,
    _protein_viewer_html,
)
from faers_i18n import TXT, validate_assistant_translations


def _valid_sdf():
    counts = f"{2:3d}{1:3d}{0:3d}{0:3d}{0:3d}{0:3d}  0  0  0  0            999 V2000"
    atom1 = f"{0.0:10.4f}{0.0:10.4f}{0.0:10.4f} {'C':<3s} 0  0  0  0  0  0  0  0  0  0  0  0"
    atom2 = f"{1.2:10.4f}{0.0:10.4f}{0.0:10.4f} {'O':<3s} 0  0  0  0  0  0  0  0  0  0  0  0"
    bond = f"{1:3d}{2:3d}{1:3d}  0  0  0  0"
    return "Test molecule\nFAERS\n\n" + counts + "\n" + atom1 + "\n" + atom2 + "\n" + bond + "\nM  END\n$$$$\n"


def _response(status=200, text="", json_data=None):
    response = Mock()
    response.status_code = status
    response.text = text
    response.json.return_value = json_data or {}
    return response


def test_brand_names_resolve_to_active_ingredients():
    assert _resolve_active_ingredient("Keytruda") == "pembrolizumab"
    assert _resolve_active_ingredient("OZEMPIC") == "semaglutide"
    assert _resolve_active_ingredient("Enhertu") == "trastuzumab deruxtecan"
    assert _resolve_active_ingredient("Ozempic", "semaglutide sodium") == "semaglutide sodium"


def test_biologics_route_to_protein_structure_source():
    assert _is_biologic("pembrolizumab")
    assert _is_biologic("trastuzumab deruxtecan")
    assert _is_biologic("generic", "monoclonal antibody")
    assert not _is_biologic("cyclophosphamide")


def test_sdf_parser_extracts_elements_xyz_and_bonds():
    parsed = _parse_sdf_structure(_valid_sdf())
    assert parsed["atom_count"] == 2
    assert parsed["bond_count"] == 1
    assert parsed["element_counts"] == {"C": 1, "O": 1}
    assert parsed["atoms"][1] == {"element": "O", "x": 1.2, "y": 0.0, "z": 0.0}
    assert parsed["bonds"] == [{"a": 1, "b": 2, "order": 1}]


def test_pubchem_prefers_3d_then_falls_back_to_2d_with_properties():
    prop = _response(json_data={"PropertyTable": {"Properties": [{"CID": 2244, "MolecularFormula": "C2H6O", "MolecularWeight": 46.07}]}})
    no_3d = _response(status=404)
    two_d = _response(text=_valid_sdf())
    with patch("faers_features.requests.get", side_effect=[prop, no_3d, two_d]) as get:
        result = _fetch_pubchem_structure_uncached("ethanol")
    assert result["status"] == "ok_2d"
    assert result["cid"] == "2244"
    assert result["formula"] == "C2H6O"
    assert result["molecular_weight"] == 46.07
    assert result["element_counts"] == {"C": 1, "O": 1}
    assert get.call_count == 3
    assert get.call_args_list[1].kwargs["params"]["record_type"] == "3d"
    assert get.call_args_list[2].kwargs["params"]["record_type"] == "2d"


def test_pubchem_timeout_is_a_status_not_an_exception():
    import requests
    with patch("faers_features.requests.get", side_effect=requests.Timeout):
        result = _fetch_pubchem_structure_uncached("aspirin")
    assert result["status"] == "timeout"
    assert result["sdf"] is None


def test_rcsb_search_fetches_cif_for_biologic():
    search = _response(json_data={"result_set": [{"identifier": "5DK3"}]})
    cif = _response(text="data_5DK3\n_atom_site.Cartn_x 0.0\n")
    detail = _response(json_data={"struct": {"title": "PD-1 complex with pembrolizumab"}})
    with patch("faers_features.requests.post", return_value=search) as post, patch(
        "faers_features.requests.get", side_effect=[cif, detail]
    ):
        result = _fetch_rcsb_structure_uncached("pembrolizumab")
    assert result["status"] == "ok"
    assert result["pdb_id"] == "5DK3"
    assert result["cif"].startswith("data_5DK3")
    assert "pembrolizumab" in post.call_args.kwargs["json"]["query"]["parameters"]["value"]


def test_protein_viewer_uses_real_mmcif_and_cartoon_style():
    rendered = _protein_viewer_html("data_5DK3\n_atom_site.Cartn_x 0.0", "Pembrolizumab")
    assert 'viewer.addModel(atob(encoded),"cif")' in rendered
    assert 'cartoon:{color:"spectrum"}' in rendered
    assert "https://3Dmol.org/build/3Dmol-min.js" in rendered


def test_generic_selection_links_to_brand_rows_for_report_metrics():
    rows = pd.DataFrame({
        "primaryid": [101, 102],
        "drugname": ["KEYTRUDA", "OTHER BRAND"],
        "ingredient": ["Pembrolizumab", "Other ingredient"],
    })
    reports = pd.DataFrame({
        "_report_key": ["101", "102"],
        "_drugset": [{"KEYTRUDA"}, {"OTHER BRAND"}],
        "_reactions": [["Rash", "Fatigue"], ["Nausea"]],
        "_serious": [True, False],
    })
    summary = _drug_visual_report_summary(reports, "pembrolizumab", rows=rows, drug_col="drugname")
    assert summary["reports"] == 1
    assert summary["serious"] == 1
    assert summary["serious_pct"] == 100.0
    assert summary["top_reactions"] == [("Rash", 1), ("Fatigue", 1)]


def test_new_molecule_viewer_labels_exist_in_english_and_arabic():
    assert validate_assistant_translations() == []
    for locale in ("English", "العربية"):
        for key in (
            "drug_visual_formula", "drug_visual_molecular_weight", "drug_visual_atom_inventory",
            "drug_visual_pubchem_3d_source", "drug_visual_pubchem_2d_source", "drug_visual_rcsb_source",
        ):
            assert TXT[locale].get(key)


def test_drug_visual_defaults_to_molecular_mode_and_uses_one_day_lookup_cache():
    from pathlib import Path
    import inspect
    import faers_features

    source = inspect.getsource(faers_features.render_drug_visual)
    module = Path(faers_features.__file__).read_text(encoding="utf-8")
    assert "3D Molecule" in source
    assert "fetch_pubchem_structure(resolved_ingredient)" in source
    assert "fetch_rcsb_structure(resolved_ingredient)" in source
    assert "st.radio(" not in source  # no capsule-first mode selector
    assert "ttl=86400" in module
