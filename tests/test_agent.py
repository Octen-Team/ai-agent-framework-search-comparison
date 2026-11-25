import asyncio
import json
from argparse import Namespace

import pytest

from searchbench.runner import execute
from searchbench.task import GOLD_DATE


@pytest.mark.parametrize("scenario,dispatch,verified,failed_tries,rejected", [
    ("agent", "parallel", 6, 0, 0),
    ("agent", "sequential", 6, 0, 0),
    ("required", "parallel", 6, 0, 0),
    ("sufficient-first-pass", "parallel", 6, 0, 0),
    ("recover", "parallel", 6, 1, 0),
    ("missing", "parallel", 5, 0, 0),
    ("conflict", "parallel", 5, 0, 0),
    ("permanent", "parallel", 5, 1, 0),
    ("tool-limit", "parallel", 6, 0, 3),
    ("no-search", "parallel", 0, 0, 0),
])
def test_plain_agent_runs(scenario, dispatch, verified, failed_tries, rejected, tmp_path, monkeypatch):
    # The runner scopes framework SDKs to a placeholder in its own process.
    monkeypatch.setenv("OPENAI_API_KEY", "not-used")
    monkeypatch.setenv("OCTEN_API_KEY", "not-used")
    args = Namespace(adapter="plain", mode="mock", scenario=scenario, dispatch=dispatch,
                     env_file=tmp_path / "absent", budget=1.0, as_of=GOLD_DATE)
    directory = tmp_path / "run"
    summary = asyncio.run(execute(args, directory))
    assert summary["status"] == "ok", summary.get("error")
    assert summary["score"]["verified_slots"] == verified
    assert summary["score"]["retrieved_citations"] == summary["score"]["citations"]
    assert summary["failed_attempts"] == failed_tries
    assert summary["tool_rejections"] == rejected
    assert summary["estimated_committed_usd"] == 0
    trace = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]
    model_events = [e for e in trace if e["event"] == "model_request"]
    if scenario == "agent":
        assert len(model_events) == 3
        assert summary["overlapping_tool_pairs"] == (1 if dispatch == "parallel" else 0)
        first_results = [m for m in model_events[1]["body"]["messages"] if m["role"] == "tool"]
        assert {m["tool_call_id"] for m in first_results} == {"call_t1_0", "call_t1_1"}
        assert any("Automation actions fixture" in m["content"] for m in model_events[2]["body"]["messages"]
                   if m["role"] == "tool")
    if scenario == "sufficient-first-pass":
        assert len(model_events) == 2 and summary["tool_requests"] == 2
    if scenario == "required":
        assert len(model_events) == 1
        assert "Developer prefetch evidence" in model_events[0]["body"]["messages"][-1]["content"]
    if scenario == "no-search":
        assert not any(e["event"] == "tool_requested" for e in trace)
