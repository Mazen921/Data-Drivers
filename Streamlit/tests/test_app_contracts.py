from pathlib import Path


def test_app_compiles_and_uses_single_section_navigation():
    source = Path(__file__).parents[1] / "app.py"
    text = source.read_text(encoding="utf-8")
    compile(text, str(source), "exec")
    assert "st.tabs(" not in text
    assert "st.selectbox(" in text


def test_missing_dataset_is_not_replaced_with_random_demo_rows():
    source = Path(__file__).parents[1] / "app.py"
    text = source.read_text(encoding="utf-8")
    assert "_generate_fallback_faers_df" not in text
    assert "random.choices" not in text


def test_ask_tab_is_a_chatbot_and_patient_data_warning_is_visible():
    source = Path(__file__).parents[1] / "app.py"
    text = source.read_text(encoding="utf-8")
    assert "st.chat_input(" in text
    assert 'st.chat_message("assistant")' in text
    assert "never report IDs or raw patient-level records" in text
    assert "Do not enter patient names, identifiers, or private health information." in text


def test_arabic_sidebar_flag_is_initialized_before_ai_settings_use():
    source = Path(__file__).parents[1] / "app.py"
    text = source.read_text(encoding="utf-8")
    assert text.index("_is_ar = lang == \"العربية\"") < text.index('with st.sidebar.expander(T("ai_settings"')


def test_ai_settings_exposes_active_provider_and_auto_selects_key_provider():
    source = Path(__file__).parents[1] / "app.py"
    text = source.read_text(encoding="utf-8")
    assert 'key="ai_provider"' in text
    assert 'on_change=select_provider_from_key' in text
    assert 'ai_provider_user_selected' in text
    assert "Changing the model name does not change the provider" in text
    assert "APP_ACCESS_PASSWORD at the TOML root" in text


def test_ask_page_has_provider_connection_test():
    source = Path(__file__).parents[1] / "app.py"
    text = source.read_text(encoding="utf-8")
    assert 'key="ask_test_ai_connection"' in text
    assert 'test_provider(_ask_provider)' in text


def test_ai_assistant_is_floating_and_remains_mounted_when_closed():
    app = Path(__file__).parents[1] / "app.py"
    text = app.read_text(encoding="utf-8")
    assert 'key="floating_ai_trigger"' in text
    assert 'key="floating_ai_drawer"' in text
    assert 'key="floating_ai_maximize"' in text
    assert 'key="floating_ai_close"' in text
    assert '"floating_ai_open": False' in text
    assert '"floating_ai_maximized": False' in text
    assert 'display: none !important;' in text
    assert 'bottom: calc(64px + env(safe-area-inset-bottom, 0px)) !important;' in text
    assert 'width: min(420px, calc(100vw - 320px))' in text
    assert 'width: min(920px, calc(100vw - 340px))' in text
    assert 'overflow-y: auto !important;' in text
    assert 'overflow-x: hidden !important;' in text
    assert 'background-image: url("{brand_logo_data}") !important;' in text
    assert 'render_ai_research_assistant()' in text
    assert 'open("logo.png", "rb").read()' in text
    assert 'st.button(" ", key="floating_ai_trigger"' in text
    assert '"ask",' not in text
    assert 'render_floating_ai_dock()' in text


def test_floating_assistant_has_english_and_arabic_translations():
    from faers_i18n import TXT, translate_ui, validate_assistant_translations

    assert validate_assistant_translations() == []
    required = (
        "floating_ai_label", "floating_ai_title", "floating_ai_open_help",
        "floating_ai_maximize", "floating_ai_restore", "floating_ai_close_help",
        "floating_ai_close", "floating_ai_minimize", "floating_ai_brand_alt",
        "ask_privacy_warning", "ask_suggestion_1", "ask_suggestion_2",
        "ask_suggestion_3", "ask_suggestion_4", "ask_test_connection",
        "ask_test_spinner", "ask_chat_placeholder", "ask_export_conversation",
        "ask_clear_conversation",
    )
    for locale in ("English", "العربية"):
        for key in required:
            assert TXT[locale].get(key), f"Missing {locale} translation: {key}"
            assert translate_ui(locale, key) != key
    assert translate_ui("English", "ask_missing_action") != "ask_missing_action"
    assert "المساعد البحثي للذكاء الاصطناعي" in TXT["العربية"]["floating_ai_label"]


def test_every_literal_ask_translation_used_by_app_exists_in_both_locales():
    import re
    from faers_i18n import TXT, translate_ui

    app = Path(__file__).parents[1] / "app.py"
    source = app.read_text(encoding="utf-8")
    keys = sorted(set(re.findall(r'T\(\s*[\'\"](ask_[a-zA-Z0-9_]+)', source)))
    assert keys, "Expected at least one translated Ask UI key"
    for locale in ("English", "العربية"):
        for key in keys:
            assert TXT[locale].get(key), f"Missing {locale} translation for {key}"
            assert translate_ui(locale, key) != key


def test_navigation_has_19_sequential_sections_and_no_assistant_entry():
    import ast
    from faers_i18n import TXT, validate_assistant_translations

    app = Path(__file__).parents[1] / "app.py"
    source = app.read_text(encoding="utf-8")
    tree = ast.parse(source)
    nav_items_node = next(
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "_NAVIGATION_ITEMS" for target in node.targets)
    )
    nav_items = ast.literal_eval(nav_items_node.value)
    expected_ids = [
        "dashboard", "wizard", "compare", "compare_multi", "signals",
        "signal_explorer", "heatmap", "timeline", "demographics", "overview",
        "explorer", "reports", "monitor", "network", "quality", "poly",
        "live", "labels", "methods",
    ]
    assert [section_id for section_id, _ in nav_items] == expected_ids
    assert len(nav_items) == 19
    assert "ask" not in [section_id for section_id, _ in nav_items]

    for locale in ("English", "العربية"):
        assert all(TXT[locale].get(label_key) for _, label_key in nav_items)
    assert "enumerate(_NAVIGATION_ITEMS, start=1)" in source
    assert 'f"{number:02d} · {T(label_key)}"' in source
    assert "_saved_section not in nav_ids" in source
    assert 'st.session_state["active_app_section"] = "dashboard"' in source
    assert validate_assistant_translations() == []


def test_floating_assistant_remains_available_without_navigation_entry():
    app = Path(__file__).parents[1] / "app.py"
    source = app.read_text(encoding="utf-8")
    assert 'render_ai_research_assistant()' in source
    assert 'render_floating_ai_dock()' in source
    assert 'key="floating_ai_trigger"' in source
