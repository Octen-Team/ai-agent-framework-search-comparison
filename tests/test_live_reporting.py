"""MOCKED TESTS for credential loading and the live result classifier."""

import json

from searchbench.runner import live_metrics, live_status, read_key
from searchbench.trace import Trace


def test_explicit_dotenv_wins_without_interpolation(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "ignored-environment-value")
    monkeypatch.setenv("EXT_VAR", "still-ignored")
    dotenv = tmp_path / ".env"
    dotenv.write_text("OPENAI_API_KEY=literal-${EXT_VAR}\n")
    assert read_key("OPENAI_API_KEY", dotenv) == "literal-${EXT_VAR}"
    assert read_key("OPENAI_API_KEY", tmp_path / "absent") is None


def test_trace_redacts_secret_character_sequences(tmp_path):
    trace = Trace()
    trace.add("test_record", body={"message": 'failure for token-"sensitive"'})
    path = tmp_path / "trace.jsonl"
    trace.write(path, secrets=('token-"sensitive"',))
    assert json.loads(path.read_text())["body"]["message"] == "failure for [redacted]"


def test_no_search_is_an_observation_and_no_usage_is_unmeasured():
    trace = Trace()
    trace.add("model_response", source="openai", http_status=200, body={"choices": []})
    metrics = live_metrics(trace)
    assert metrics["model_search_calls"] == 0
    assert metrics["octen_response_latency_ms"] == []
    assert metrics["openai_list_price_estimate_usd"] is None
    assert live_status("ok", metrics) == "completed_no_search"


def test_delivered_octen_urls_are_measured_after_the_tool_finishes():
    trace = Trace()
    url = "https://example.invalid/pricing"
    trace.add("openai_request")
    call = {"function": {"name": "search_web", "arguments": "{}"}}
    trace.add("model_response", source="openai", http_status=200,
              body={"choices": [{"message": {"tool_calls": [call]}}]})
    trace.add("provider_request")
    trace.add("provider_response", http_status=200, latency_ms=10.0,
              body={"code": 0, "meta": {"usage": {"num_search_queries": 1}}})
    trace.add("tool_finished", results=[{"url": url}])
    assert live_status("ok", live_metrics(trace)) == "completed_without_octen_urls_in_model_context"
    trace.add("model_request", body={"messages": [{"role": "tool", "content": url}]})
    metrics = live_metrics(trace)
    assert metrics["model_visible_evidence_urls"] == [url]
    assert metrics["octen_public_price_estimate_usd"] == 0.001
    assert live_status("ok", metrics) == "ok"
    trace.add("model_request_rejected", reason="budget_exhausted")
    assert live_status("ok", live_metrics(trace)) == "limited_budget"


def test_smolagents_observation_block_is_model_visible():
    trace = Trace()
    url = "https://example.invalid/pricing"
    trace.add("model_request", body={"messages": [{"role": "user", "content": url}]})
    trace.add("tool_finished", results=[{"url": url}])
    trace.add("model_request", body={"messages": [{"role": "user", "content": url}]})
    assert live_metrics(trace)["model_visible_evidence_urls"] == []
    trace.add("model_request", body={"messages": [
        {"role": "user", "content": [{"type": "text", "text": "Observation:\n" + url}]},
    ]})
    assert live_metrics(trace)["model_visible_evidence_urls"] == [url]
