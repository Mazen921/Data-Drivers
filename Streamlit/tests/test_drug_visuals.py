from pathlib import Path

import pandas as pd

from faers_features import (
    _capsule_figure,
    _drug_visual_report_summary,
    _is_combination_name,
    _molecule_viewer_html,
)
from faers_i18n import TXT, translate_ui, validate_assistant_translations


def test_drug_visual_report_summary_uses_selected_drug_report_level_cohort():
    reports = pd.DataFrame({
        "_drugset": [
            {"Ozempic"},
            {"Ozempic", "Metformin"},
            {"Mounjaro"},
        ],
        "_reactions": [
            ["Nausea", "Headache"],
            ["Nausea"],
            ["Vomiting"],
        ],
        "_serious": [False, True, True],
    })
    summary = _drug_visual_report_summary(reports, "ozempic")
    assert summary["reports"] == 2
    assert summary["serious"] == 1
    assert summary["serious_pct"] == 50.0
    assert summary["top_reactions"][0] == ("Nausea", 2)


def test_drug_visual_summary_handles_missing_report_universe():
    assert _drug_visual_report_summary(pd.DataFrame(), "Ozempic") == {
        "reports": 0, "serious": 0, "serious_pct": 0.0, "top_reactions": []
    }


def test_combination_detection_keeps_simple_molecules_eligible():
    assert _is_combination_name("amoxicillin + clavulanate")
    assert _is_combination_name("ingredient A; ingredient B")
    assert _is_combination_name("Drug A / Drug B")
    assert not _is_combination_name("metformin")
    assert not _is_combination_name("acetaminophen")


def test_offline_capsule_figure_is_an_interactive_plotly_surface():
    figure = _capsule_figure("GLP-1 receptor agonist")
    assert len(figure.data) == 2
    assert figure.data[0].type == "surface"
    assert figure.layout.scene.xaxis.visible is False
    assert figure.layout.height == 285


def test_molecule_viewer_escapes_sdf_in_base64_and_has_browser_fallback():
    sdf = "molecule\nFAERS\n\n  1  0  0  0  0  0            999 V2000\n  0.0 0.0 0.0 C 0 0 0 0 0 0 0 0 0 0 0 0\nM  END\n$$$$"
    html = _molecule_viewer_html(sdf, "Drug <Test>")
    assert "https://3Dmol.org/build/3Dmol-min.js" in html
    assert "atob(encoded)" in html
    assert "faers-fallback-capsule" in html and "fallbackEncoded" in html
    assert "Drug &lt;Test&gt;" in html


def test_drug_visual_translations_exist_for_both_locales():
    assert validate_assistant_translations() == []
    keys = [
        "drug_visual_title", "drug_visual_name_label", "drug_visual_ingredient", "drug_visual_color_note",
        "drug_visual_serious", "drug_visual_serious_share", "drug_visual_top_reactions", "drug_visual_mode",
        "drug_visual_capsule_mode", "drug_visual_molecule_mode",
        "drug_visual_combo_fallback", "drug_visual_lookup", "drug_visual_lookup_timeout",
        "drug_visual_lookup_miss", "drug_visual_viewer_offline", "drug_visual_pubchem_source", "drug_visual_capsule_note",
    ]
    for locale in ("English", "العربية"):
        for key in keys:
            assert TXT[locale].get(key), f"Missing {locale} translation for {key}"
            assert translate_ui(locale, key) != key
    assert "1,234" in translate_ui("English", "drug_visual_report_count", n=1234)


def test_app_places_visual_on_wizard_comparison_and_label_views_and_styles_header_kpis():
    root = Path(__file__).parents[1]
    app = (root / "app.py").read_text(encoding="utf-8")
    features = (root / "faers_features.py").read_text(encoding="utf-8")
    assert app.count("render_drug_visual(") >= 2  # Wizard results + comparison; label view is called inside features.
    assert "rows=df_faers, reports=ANALYTIC_REPORTS" in app
    assert "render_drug_visual(drug, rows, reports, drug_col, labels" in features
    assert "linear-gradient(122deg, #F7FBFF" in app
    assert "translateY(-2px)" in features
    assert "_strength" in features and "line_width" in features
    assert "render_network(ANALYTIC_REPORTS, L)" in app
