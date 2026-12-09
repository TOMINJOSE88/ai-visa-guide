from fastapi.testclient import TestClient

from api.main import app, llm_dependency
from llm.adapter import FakeLLM, LLMError, load_env
from llm.explain import build_prompt, explain
from tests.test_checks import make_profile
from visa_engine.assess import assess
from visa_engine.rules import load_rules

RULES = load_rules()


def phe(profile):
    return next(a for a in assess(profile, RULES) if a.stream == "post-higher-education-work")


class Broken:
    def complete(self, system, prompt):
        raise LLMError("down")


def test_good_cited_answer_is_used():
    answer = phe(make_profile(age=40))
    llm = FakeLLM("You are not eligible. You are 40 and the limit is 35 [485-phe-age].")
    result = explain(answer, RULES, llm)
    assert result.written_by == "ai"
    assert result.citations == ["485-phe-age"]
    assert result.sources["485-phe-age"].startswith("https://")


def test_prompt_contains_the_facts_and_rule_ids():
    answer = phe(make_profile(age=40))
    prompt = build_prompt(answer, {r.rule_id: r for r in RULES})
    assert "[485-phe-age] FAIL" in prompt and "NOT ELIGIBLE" in prompt


def test_answer_without_citations_is_rejected():
    result = explain(phe(make_profile()), RULES, FakeLLM("You are eligible."))
    assert result.written_by == "engine"


def test_invented_citation_is_rejected():
    result = explain(phe(make_profile()), RULES, FakeLLM("You are eligible [485-made-up]."))
    assert result.written_by == "engine"


def test_wrong_verdict_is_rejected():
    answer = phe(make_profile(age=40))
    result = explain(answer, RULES, FakeLLM("You are eligible [485-phe-age]."))
    assert result.written_by == "engine"
    assert not result.eligible


def test_model_failure_falls_back_to_engine_text():
    result = explain(phe(make_profile(age=40)), RULES, Broken())
    assert result.written_by == "engine" and "485-phe-age" in result.text


def test_explain_endpoint_uses_the_model_and_falls_back_per_stream():
    app.dependency_overrides[llm_dependency] = lambda: FakeLLM("You are eligible [485-phe-age].")
    try:
        response = TestClient(app).post("/explain", json=make_profile().model_dump(mode="json"))
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    by_stream = {e["stream"]: e for e in response.json()}
    assert by_stream["post-higher-education-work"]["written_by"] == "ai"
    assert by_stream["post-vocational-education-work"]["written_by"] == "engine"  # cited an id it was not given


def test_explain_endpoint_works_without_any_model(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setattr("llm.adapter.load_env", lambda *a, **k: None)
    response = TestClient(app).post("/explain", json=make_profile().model_dump(mode="json"))
    assert response.status_code == 200
    assert all(e["written_by"] == "engine" for e in response.json())


def test_load_env_does_not_override_real_environment(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# comment\nA_TEST_KEY="from-file"\nB_TEST_KEY=two\n', encoding="utf-8")
    monkeypatch.setenv("A_TEST_KEY", "from-shell")
    monkeypatch.delenv("B_TEST_KEY", raising=False)
    load_env(env)
    import os
    assert os.environ["A_TEST_KEY"] == "from-shell" and os.environ["B_TEST_KEY"] == "two"
    monkeypatch.delenv("B_TEST_KEY")


# --- Groq adapter: rate limits ---

import httpx
import pytest

from llm.adapter import GroqLLM, retry_delay


def fake_response(status, headers=None, json=None):
    request = httpx.Request("POST", "https://api.groq.com/x")
    return httpx.Response(status, headers=headers or {}, json=json, request=request)


OK = {"choices": [{"message": {"content": " hello "}}]}


def test_groq_retries_once_after_429(monkeypatch):
    replies = [fake_response(429, {"retry-after": "1"}), fake_response(200, json=OK)]
    sleeps = []
    monkeypatch.setattr("llm.adapter.httpx.post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr("llm.adapter.time.sleep", sleeps.append)
    assert GroqLLM("key").complete("s", "p") == "hello"
    assert sleeps == [1.0]


def test_groq_gives_up_after_second_429(monkeypatch):
    calls = []
    monkeypatch.setattr("llm.adapter.httpx.post", lambda *a, **k: calls.append(1) or fake_response(429))
    monkeypatch.setattr("llm.adapter.time.sleep", lambda s: None)
    with pytest.raises(LLMError):
        GroqLLM("key").complete("s", "p")
    assert len(calls) == 2


def test_groq_does_not_retry_other_errors(monkeypatch):
    calls = []
    monkeypatch.setattr("llm.adapter.httpx.post", lambda *a, **k: calls.append(1) or fake_response(404))
    with pytest.raises(LLMError):
        GroqLLM("key").complete("s", "p")
    assert len(calls) == 1


def test_retry_delay_is_capped_and_safe():
    assert retry_delay(fake_response(429, {"retry-after": "600"})) == 8.0
    assert retry_delay(fake_response(429, {"retry-after": "soon"})) == 2.0
    assert retry_delay(fake_response(429)) == 2.0
