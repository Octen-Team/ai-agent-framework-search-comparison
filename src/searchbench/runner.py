"""Run one adapter with comparable controls and persist raw evidence."""

import asyncio
import importlib
import json
import os
import platform
import re
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.metadata import distributions
from pathlib import Path
from time import monotonic

import httpx
from dotenv import dotenv_values

from .gateway import Gateway, LOCAL_KEY, MODEL, OPENAI_BASE, llm_cost, serve
from .search import COUNT, HIGHLIGHT_TOKENS, WEB_PUBLIC_PRICE_PER_QUERY, FixtureSearch, Octen, ResearchTool, ToolStudy
from .task import SYSTEM, TASK, parse_report, score
from .trace import Budget, Trace, clock_stamp

ADAPTERS = (
    "plain", "langchain", "langgraph", "openai-agents", "pydantic-ai", "crewai",
    "llamaindex", "google-adk", "microsoft", "haystack", "smolagents",
    "strands", "agno", "camel", "mastra", "vercel",
)
SCENARIOS = ("agent", "required", "recover", "missing", "conflict", "permanent", "tool-limit",
             "no-search", "sufficient-first-pass")
REQUIRED_QUERIES = (
    "Linear Business annual pricing team limit and Linear Insights site:linear.app",
    "ClickUp Business annual pricing Google SSO monthly automation actions site:clickup.com",
)
REPO = Path(__file__).resolve().parents[2]


def read_key(name, filename):
    return dotenv_values(filename, encoding="utf-8-sig", interpolate=False).get(name)


@contextmanager
def local_model_environment(base_url):
    overrides = {
        "OPENAI_API_KEY": LOCAL_KEY,
        "OPENAI_BASE_URL": base_url,
        "OPENAI_API_BASE": base_url,
        "OTEL_SDK_DISABLED": "true",
        "CREWAI_DISABLE_TELEMETRY": "true",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        "ADK_DISABLE_TELEMETRY": "true",
        "AGNO_TELEMETRY": "false",
        "HAYSTACK_TELEMETRY_ENABLED": "false",
        "LANGSMITH_TRACING": "false",
        "HF_HUB_OFFLINE": "1",
    }
    previous = {name: os.environ.get(name) for name in (*overrides, "OCTEN_API_KEY")}
    os.environ.update(overrides)
    os.environ.pop("OCTEN_API_KEY", None)
    try:
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


@dataclass
class Context:
    system: str
    prompt: str
    tool: ResearchTool
    base_url: str
    parallel: bool
    enabled: bool


def model_probe(key):
    if not key:
        return {"status": "missing_openai_key"}
    try:
        with httpx.Client(timeout=15.0, follow_redirects=False, trust_env=False) as client:
            response = client.get(OPENAI_BASE + "/models/" + MODEL, headers={"Authorization": "Bearer " + key})
        body = response.json()
        error = body.get("error") or {}
        result = {"status": "ok" if response.is_success else "failed", "http_status": response.status_code,
                  "error_code": error.get("code"), "error_type": error.get("type"), "model": MODEL}
        request_id = response.headers.get("x-request-id", "")
        if re.fullmatch(r"req_[A-Za-z0-9]+", request_id):
            result["request_id"] = request_id
        return result
    except (httpx.HTTPError, ValueError) as error:
        return {"status": "failed", "error_type": type(error).__name__, "model": MODEL}


def trace_metrics(trace):
    events = trace.events
    model_responses = [e for e in events if e["event"] == "model_response"]
    usage = [e["body"]["usage"] for e in model_responses if e["body"].get("usage")]
    starts = {e["call"]: e["at_ms"] for e in events if e["event"] == "tool_started"}
    ends = {e["call"]: e["at_ms"] for e in events if e["event"] == "tool_finished"}
    completed = sorted((starts[call], end) for call, end in ends.items())
    overlaps = sum(first_end > second_start for i, (_, first_end) in enumerate(completed)
                   for second_start, _ in completed[i + 1:])
    observed_batches = [
        len(e["body"].get("choices", [{}])[0].get("message", {}).get("tool_calls") or [])
        for e in model_responses
    ]
    return {
        "model_requests": sum(e["event"] == "model_request" for e in events),
        "max_model_tool_batch": max(observed_batches, default=0),
        "tool_requests": sum(e["event"] == "tool_requested" for e in events),
        "tools_started": len(starts), "tool_rejections": sum(e["event"] == "tool_rejected" for e in events),
        "tool_attempts": sum(e["event"] == "tool_attempt" for e in events),
        "failed_attempts": sum(e["event"] == "tool_attempt_failed" for e in events),
        "terminal_tool_failures": sum("error" in e for e in events if e["event"] == "tool_finished"),
        "overlapping_tool_pairs": overlaps,
        "input_tokens": sum(u.get("prompt_tokens", 0) for u in usage) if usage else None,
        "output_tokens": sum(u.get("completion_tokens", 0) for u in usage) if usage else None,
        "model_responses_with_usage": len(usage),
    }


def carries_tool_evidence(message):
    role = message.get("role")
    if role in {"tool", "function"}:
        return True
    if role != "user":
        return False
    content = message.get("content")
    parts = content if isinstance(content, list) else [content]
    for part in parts:
        text = part.get("text") if isinstance(part, dict) else part
        if isinstance(text, str) and ("Developer prefetch evidence follows" in text or
                                      text.startswith("Observation:\n")):
            return True
    return False


def live_metrics(trace):
    events = trace.events
    model = [e for e in events if e["event"] == "model_response" and e["source"] == "openai"]
    model_reqs = [e for e in events if e["event"] == "model_request"]
    search_batches = []
    for response in model:
        calls = [
            call for choice in response["body"].get("choices", [])
            for call in choice.get("message", {}).get("tool_calls", []) or []
            if call.get("function", {}).get("name") == "search_web"
        ]
        if calls:
            search_batches.append(len(calls))
    requests = [e for e in events if e["event"] == "tool_requested"]
    provider = [e for e in events if e["event"] == "provider_response"]
    successful = [e for e in provider if e["http_status"] < 300 and
                  isinstance(e["body"], dict) and e["body"].get("code") == 0]
    usage = [(e["body"].get("meta") or {}).get("usage") or {} for e in successful]
    tokens = [e["body"]["usage"] for e in model if e["body"].get("usage")]
    passed_urls = {}
    for event in events:
        if event["event"] == "tool_finished":
            for row in event.get("results", []):
                passed_urls.setdefault(row["url"], event["at_ms"])
    model_visible = set()
    for event in model_reqs:
        observations = [
            msg for msg in event["body"].get("messages", [])
            if carries_tool_evidence(msg)
        ]
        messages = json.dumps(observations, ensure_ascii=False)
        model_visible.update(url for url, at_ms in passed_urls.items() if at_ms <= event["at_ms"] and url in messages)
    queries = [u.get("num_search_queries") for u in usage if isinstance(u.get("num_search_queries"), int)]
    return {
        "openai_http_attempts": sum(e["event"] == "openai_request" for e in events),
        "openai_http_successes": sum(e["http_status"] < 300 for e in model),
        "model_search_calls": sum(search_batches),
        "model_search_rounds": len(search_batches),
        "model_followup_search_calls": sum(search_batches[1:]),
        "developer_prefetch_calls": sum(e.get("origin") == "developer_prefetch" for e in requests),
        "octen_http_attempts": sum(e["event"] == "provider_request" for e in events),
        "octen_http_successes": len(successful),
        "octen_response_latency_ms": [e["latency_ms"] for e in provider],
        "octen_reported_search_queries": sum(queries) if queries else None,
        "octen_success_responses_with_usage": len(queries),
        "octen_public_price_estimate_usd": round(sum(queries) * WEB_PUBLIC_PRICE_PER_QUERY, 8) if queries else None,
        "source_urls_visible_to_model": len(model_visible),
        "model_visible_evidence_urls": sorted(model_visible),
        "openai_list_price_estimate_usd": round(sum(llm_cost(u["prompt_tokens"], u["completion_tokens"])
                                                    for u in tokens), 8) if tokens else None,
        "budget_limit_reached": any(e.get("reason") == "budget_exhausted" or
                                    e.get("error") == "budget_exhausted" for e in events),
    }


def live_status(status, metrics):
    if metrics["budget_limit_reached"]:
        return "limited_budget"
    if status != "ok":
        return status
    if metrics["openai_http_successes"] == 0:
        return "failed_no_model_response"
    if not metrics["model_search_calls"] and not metrics["developer_prefetch_calls"]:
        return "completed_no_search"
    if metrics["octen_http_successes"] == 0:
        return "completed_without_octen_success"
    if not metrics["source_urls_visible_to_model"]:
        return "completed_without_octen_urls_in_model_context"
    return "ok"


def safe_error(error, credentials):
    message = str(error)
    for key in credentials:
        if key:
            message = message.replace(key, "[redacted]")
    return {"type": type(error).__name__, "message": re.sub(r"\x1b\[[0-9;]*m", "", message)[:1600]}


async def run_adapter(adapter, ctx):
    if adapter in {"mastra", "vercel"}:
        from .adapters.typescript import run
        return await run(ctx, adapter)
    module = importlib.import_module("searchbench.adapters." + adapter.replace("-", "_"))
    return await module.run(ctx)


async def execute(args, directory):
    directory.mkdir(parents=True, exist_ok=False)
    trace = Trace()
    budget = Budget(args.budget)
    mode = args.mode
    study_name = getattr(args, "tool_study", None)
    openai_key = read_key("OPENAI_API_KEY", args.env_file) if mode == "live" else None
    octen_key = read_key("OCTEN_API_KEY", args.env_file) if mode == "live" else None
    summary = {
        "adapter": args.adapter, "scenario": args.scenario, "dispatch": args.dispatch, "mode": mode,
        "model": MODEL, "as_of": args.as_of, "tool_study": study_name, "os": platform.platform(), "python": platform.python_version(),
        "provider_options": {"mode": "web", "count": COUNT, "highlight_max_tokens": HIGHLIGHT_TOKENS},
        "budget_ceiling_usd": budget.ceiling, "token_source": "scripted" if mode == "mock" else "OpenAI",
    }
    start = monotonic()
    measurements = None
    try:
        if mode == "live":
            if args.scenario not in {"agent", "required"}:
                raise ValueError("live runs must use agent search or developer-required prefetch")
            probe = await asyncio.to_thread(model_probe, openai_key)
            trace.add("openai_model_probe", **probe)
            summary["openai_model_probe"] = probe
            if probe["status"] != "ok":
                summary["status"] = ("blocked_model_authentication" if probe.get("http_status") == 401
                                     else "blocked_model_probe")
                return summary
            if not octen_key:
                summary["status"] = "blocked_missing_octen_key"
                return summary

        with httpx.Client(timeout=25.0, follow_redirects=False, trust_env=False) as client:
            provider = FixtureSearch(args.scenario) if mode == "mock" else Octen(client, octen_key, trace, budget)
            parallel = args.dispatch == "parallel"
            enabled = args.scenario != "no-search"
            study = ToolStudy(study_name) if study_name else None
            tool = ResearchTool(provider, trace, args.scenario, parallel=parallel, enabled=enabled, study=study)
            gateway = Gateway(trace, budget, mode=mode, scenario=args.scenario, date=args.as_of,
                              parallel=args.dispatch != "sequential", key=openai_key, tool=tool)
            prompt = TASK.format(as_of=args.as_of)
            if study:
                prompt += ("\nIf you choose independent vendor searches, request them together in one model turn "
                           "when possible. Choose the queries yourself and use subsequent calls if needed.")
            with serve(gateway) as base_url, local_model_environment(base_url):
                if args.scenario == "required":
                    tasks = [asyncio.to_thread(tool.search_web, query, origin="developer_prefetch")
                             for query in REQUIRED_QUERIES]
                    supplied = (await asyncio.gather(*tasks) if parallel
                                else [await task for task in tasks])
                    prompt += "\nDeveloper prefetch evidence follows. Use search_web for follow-ups if needed.\n"
                    prompt += "\n".join(supplied)
                if not enabled:
                    prompt += "\nSearch is disabled for this run. Report unavailable evidence as unknown."
                ctx = Context(SYSTEM, prompt, tool, base_url, parallel, enabled)
                adapter_start = monotonic()
                try:
                    output = await asyncio.wait_for(run_adapter(args.adapter, ctx), timeout=120)
                finally:
                    summary["adapter_ms"] = round((monotonic() - adapter_start) * 1000, 3)
                    if study_name == "raised-exception":
                        trace.add("diagnostic_tool_drain", completed=await asyncio.to_thread(tool.drain))
            output = output.replace(openai_key, "[redacted]") if openai_key else output
            output = output.replace(octen_key, "[redacted]") if octen_key else output
            (directory / "output.txt").write_text(output)
            report = parse_report(output, args.as_of)
            if mode == "live":
                measurements = live_metrics(trace)
                visible_urls = set(measurements["model_visible_evidence_urls"])
            else:
                visible_urls = tool.urls
            metrics = score(report, visible_urls)
            summary["score"] = metrics
            summary["status"] = ("ok" if metrics["citations"] == metrics["retrieved_citations"]
                                 else "failed_invalid_citation")
            (directory / "report.json").write_text(report.model_dump_json(indent=2) + "\n")
    except Exception as error:
        summary.update(status="failed", error=safe_error(error, (openai_key, octen_key)))
    finally:
        summary.update(trace_metrics(trace), e2e_ms=round((monotonic() - start) * 1000, 3),
                       estimated_committed_usd=round(budget.committed, 8))
        if mode == "live":
            measurements = measurements or live_metrics(trace)
            summary.update(measurements)
            summary["status"] = live_status(summary["status"], measurements)
        trace.write(directory / "trace.jsonl", secrets=(openai_key, octen_key))
        (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        versions = {d.metadata["Name"]: d.version for d in distributions() if d.metadata["Name"]}
        (directory / "versions.json").write_text(json.dumps(versions, indent=2, sort_keys=True) + "\n")
    return summary


def run_one(args):
    directory = Path(args.output) if args.output else Path("runs") / (clock_stamp() + "-" + args.adapter)
    summary = asyncio.run(execute(args, directory))
    print(json.dumps({"directory": str(directory), **summary}, indent=2))
    return 0 if summary["status"] == "ok" else 1
