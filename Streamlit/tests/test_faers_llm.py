from datetime import date

from faers_llm import LLM_SESSION_LIMIT, call_provider_llm, provider_api_key


class DummyStreamlit:
    def __init__(self, session_state):
        self.session_state = session_state
        self.secrets = {}


PROVIDERS = {
    "claude": {"name": "Claude", "env": "ANTHROPIC_API_KEY", "input": "anthropic_key_input"}
}


def test_server_key_is_not_exposed_without_authenticated_session(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "server-secret")
    st = DummyStreamlit({"server_keys_enabled": False})
    assert provider_api_key("claude", st, PROVIDERS) == ""
    st.session_state["anthropic_key_input"] = "visitor-key"
    assert provider_api_key("claude", st, PROVIDERS) == "visitor-key"
    st.session_state["server_keys_enabled"] = True
    assert provider_api_key("claude", st, PROVIDERS) == "visitor-key"
    st.session_state.pop("anthropic_key_input")
    assert provider_api_key("claude", st, PROVIDERS) == "server-secret"


def test_session_request_limit_stops_provider_call_before_network():
    st = DummyStreamlit(
        {
            "anthropic_key_input": "visitor-key",
            "llm_usage": {"date": date.today().isoformat(), "calls": LLM_SESSION_LIMIT},
        }
    )
    answer, error = call_provider_llm(
        system="system",
        prompt="prompt",
        provider="claude",
        st_module=st,
        providers=PROVIDERS,
    )
    assert answer is None
    assert error == "session_limit"
    assert st.session_state["llm_usage"]["calls"] == LLM_SESSION_LIMIT


def test_successful_responses_are_cached_per_session_without_spending_another_call(monkeypatch):
    import faers_llm

    st = DummyStreamlit({"anthropic_key_input": "visitor-key"})
    calls = []

    def fake_claude(key, system, prompt, max_tokens):
        calls.append((system, prompt))
        return "Grounded answer", None

    monkeypatch.setattr(faers_llm, "_call_claude", fake_claude)
    first = call_provider_llm(
        system="system", prompt="same question", provider="claude",
        st_module=st, providers=PROVIDERS,
    )
    second = call_provider_llm(
        system="system", prompt="same question", provider="claude",
        st_module=st, providers=PROVIDERS,
    )

    assert first == second == ("Grounded answer", None)
    assert len(calls) == 1
    assert st.session_state["llm_usage"]["calls"] == 1


def test_gemini_secret_is_available_only_after_authentication(monkeypatch):
    gemini_providers = {
        "gemini": {"name": "Gemini", "env": "GEMINI_API_KEY", "input": "gemini_key_input"}
    }
    st = DummyStreamlit({"server_keys_enabled": False})
    st.secrets = {"GEMINI_API_KEY": "secret-gemini-key", "GOOGLE_API_KEY": "alternate-google-key"}
    assert provider_api_key("gemini", st, gemini_providers) == ""

    st.session_state["server_keys_enabled"] = True
    assert provider_api_key("gemini", st, gemini_providers) == "secret-gemini-key"

    st.secrets = {"GOOGLE_API_KEY": "alternate-google-key"}
    assert provider_api_key("gemini", st, gemini_providers) == "alternate-google-key"


def test_gemini_uses_x_goog_api_key_header_and_current_fallback_models(monkeypatch):
    import faers_llm

    captured = {}
    def fake_post(url, payload, headers, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = payload
        return {"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}, None, 200

    monkeypatch.setattr(faers_llm, "_post_json", fake_post)
    answer, error, status = faers_llm._gemini_one_model(
        "gemini-3.5-flash-lite", "AQ.test-key", "system", "hello", 100
    )
    assert answer == "OK"
    assert error is None
    assert status == 200
    assert captured["headers"]["x-goog-api-key"] == "AQ.test-key"
    assert "Authorization" not in captured["headers"]
    assert "gemini-3.5-flash-lite" in captured["url"]


def test_gemini_model_fallback_uses_current_model_after_legacy_model_404():
    import faers_llm

    st = DummyStreamlit({})
    tried = []
    def fake_model(model, key, system, prompt, max_tokens):
        tried.append(model)
        if model == "gemini-2.5-flash":
            return None, "HTTP 404: model not found", 404
        return "Fallback answer", None, 200

    answer, error = faers_llm._call_model_chain(
        "gemini", "gemini-2.5-flash", ["gemini-3.5-flash-lite", "gemini-3.8-flash"],
        fake_model, "AQ.fake", "system", "prompt", 100, st,
        {"gemini": {"name": "Gemini"}},
    )
    assert answer == "Fallback answer"
    assert error is None
    assert tried == ["gemini-2.5-flash", "gemini-3.5-flash-lite"]
