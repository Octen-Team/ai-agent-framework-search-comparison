"""A loopback Chat Completions gateway with live accounting and scripted fixtures."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from time import monotonic

import httpx

from .task import CLICKUP, CLICKUP_LIMIT, GOLD, LINEAR
from .trace import BudgetExceeded
from .search import InjectedToolError

MODEL = "gpt-5.4-mini-2026-03-17"
OPENAI_BASE = "https://api.openai.com/v1"
LOCAL_KEY = "sk-local-searchbench-placeholder"
MAX_TURNS = 10
MAX_OUTPUT = 2500
INPUT_RATE = 0.75 / 1_000_000
OUTPUT_RATE = 4.50 / 1_000_000


def llm_cost(input_tokens, output_tokens):
    return input_tokens * INPUT_RATE + output_tokens * OUTPUT_RATE


def fixture_report(scenario, as_of):
    facts = []
    for name, (value, _) in GOLD.items():
        urls = [LINEAR if name.startswith("linear") else CLICKUP]
        if name == "clickup_automations":
            urls = [CLICKUP_LIMIT]
        status, note = "verified", "Synthetic fixture evidence."
        if scenario == "no-search" or (scenario in {"missing", "permanent"} and name == "clickup_automations"):
            status, value, urls, note = "unknown", None, [], "Evidence unavailable."
        if scenario == "conflict" and name == "clickup_automations":
            status, value, urls = "conflicting", None, [CLICKUP, CLICKUP_LIMIT]
            note = "The synthetic vendor sources report different limits."
        facts.append({"id": name, "status": status, "value": value, "citations": urls, "note": note})
    return json.dumps({"as_of": as_of, "facts": facts, "summary": "Scripted benchmark response."})


def fixture_turn(body, turn, scenario, as_of):
    names = {tool["function"]["name"] for tool in (body.get("tools") or []) if "function" in tool}
    queries = []
    if scenario not in {"required", "no-search"} and "search_web" in names:
        if turn == 1:
            queries = ["Linear Business pricing annual and teams and Insights",
                       "ClickUp Business pricing annual Google SSO"]
        elif turn == 2 and CLICKUP_LIMIT not in json.dumps(body.get("messages", [])):
            queries = ["ClickUp Business monthly Workspace automation action limit"]
        elif turn == 3 and scenario == "tool-limit":
            queries = [f"ClickUp Business automation follow-up {i}" for i in range(6)]

    def call(index, name, arguments):
        return {"id": f"call_t{turn}_{index}", "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)}}

    text = fixture_report(scenario, as_of)
    if queries:
        return {"role": "assistant", "content": None,
                "tool_calls": [call(i, "search_web", {"query": q}) for i, q in enumerate(queries)]}
    if "final_answer" in names:
        return {"role": "assistant", "content": None,
                "tool_calls": [call(0, "final_answer", {"answer": text})]}
    # Older text-protocol agents can be diagnosed from the mock gateway's request trace.
    return {"role": "assistant", "content": text}


class Gateway:
    def __init__(self, trace, budget, *, mode, scenario, date, parallel, key=None, tool=None):
        self.trace, self.budget, self.mode = trace, budget, mode
        self.scenario, self.date, self.parallel, self.key = scenario, date, parallel, key
        self.tool = tool
        self.turn = 0
        self.lock = Lock()
        self.client = httpx.Client(timeout=55.0, follow_redirects=False, trust_env=False)

    def completion(self, body):
        with self.lock:
            self.turn += 1
            turn = self.turn
        if turn > MAX_TURNS:
            self.trace.add("model_request_rejected", turn=turn, reason="turn_limit")
            return 429, {"error": {"message": "benchmark_model_turn_limit", "type": "benchmark_limit"}}, False
        body = {**body, "model": MODEL}
        # Normalize the parameter names and model settings across clients.
        for field in ("temperature", "top_p", "max_tokens", "presence_penalty", "frequency_penalty",
                      "reasoning_effort", "verbosity", "service_tier", "logprobs", "top_logprobs"):
            body.pop(field, None)
        body.update(max_completion_tokens=MAX_OUTPUT, reasoning_effort="none")
        if body.get("tools"):
            body["parallel_tool_calls"] = self.parallel
        else:
            for field in ("tools", "parallel_tool_calls", "tool_choice"):
                body.pop(field, None)
        stream = bool(body.get("stream"))
        # Forward nonstreaming to OpenAI so usage can be accounted before adapting the response.
        body.pop("stream_options", None)
        body["stream"] = False
        self.trace.add("model_request", turn=turn, client_streaming=stream, body=body)
        start = monotonic()
        if self.mode == "live":
            estimate_input = len(json.dumps(body, ensure_ascii=True).encode()) + 2048
            if estimate_input > 50000:
                self.trace.add("model_request_rejected", turn=turn, reason="input_limit")
                return 400, {"error": {"message": "benchmark_input_limit", "type": "benchmark_limit"}}, False
            reserve = llm_cost(estimate_input, MAX_OUTPUT)
            try:
                self.budget.reserve(reserve)
            except BudgetExceeded:
                self.trace.add("model_request_rejected", turn=turn, reason="budget_exhausted")
                return 429, {"error": {"message": "benchmark_budget_limit", "type": "benchmark_limit"}}, False
            self.trace.add("openai_request", turn=turn, reserved_usd=reserve)
            try:
                response = self.client.post(
                    OPENAI_BASE + "/chat/completions", json=body,
                    headers={"Authorization": "Bearer " + self.key},
                )
                status = response.status_code
                result = response.json()
            except (httpx.HTTPError, ValueError) as error:
                status = 502
                result = {"error": {"message": type(error).__name__, "type": "benchmark_upstream"}}
            if status >= 400:
                error = result.get("error", {})
                result = {"error": {"message": "OpenAI request failed", "type": error.get("type"),
                                    "code": error.get("code")}}
            usage = result.get("usage")
            if usage:
                self.budget.settle(reserve, llm_cost(usage.get("prompt_tokens", 0),
                                                     usage.get("completion_tokens", 0)))
        else:
            message = fixture_turn(body, turn, self.scenario, self.date)
            result = {
                "id": f"chatcmpl-fixture-{turn}", "created": 0, "model": MODEL, "object": "chat.completion",
                "choices": [{"index": 0, "message": message,
                             "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}],
                "usage": {"prompt_tokens": 100 + turn * 10, "completion_tokens": 30,
                          "total_tokens": 130 + turn * 10},
            }
            status = 200
        self.trace.add("model_response", turn=turn, http_status=status, source="openai" if self.mode == "live" else "mocked",
                       latency_ms=round((monotonic() - start) * 1000, 3), body=result)
        return status, result, stream and status == 200


def chunks(result):
    base = {k: result[k] for k in ("id", "created", "model")}
    base["object"] = "chat.completion.chunk"
    choice = result["choices"][0]
    message = choice["message"]
    yield {**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""},
                                "finish_reason": None}]}
    for delta in ({"content": message["content"]} if message.get("content") else {},
                  {"tool_calls": [{"index": i, **call} for i, call in enumerate(message.get("tool_calls", []))]}
                  if message.get("tool_calls") else {}):
        if delta:
            yield {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}
    yield {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": choice["finish_reason"]}]}
    if result.get("usage"):
        yield {**base, "choices": [], "usage": result["usage"]}


@contextmanager
def serve(gateway):
    class BenchmarkServer(ThreadingHTTPServer):
        request_queue_size = 128

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def send_body(self, status, payload, streaming=False):
            if streaming:
                data = ("".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks(payload))
                        + "data: [DONE]\n\n").encode()
            else:
                data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/event-stream" if streaming else "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if not self.path in {"/v1/chat/completions", "/v1/benchmark-tool"}:
                self.send_body(404, {"error": {"message": "unsupported benchmark route"}})
                return
            if self.headers.get("Authorization") != "Bearer " + LOCAL_KEY:
                self.send_body(401, {"error": {"message": "invalid local gateway credential"}})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1_000_000:
                    raise ValueError("invalid request size")
                payload = json.loads(self.rfile.read(size))
                if self.path.endswith("/benchmark-tool"):
                    self.send_body(200, json.loads(gateway.tool.search_web(payload.get("query"))))
                else:
                    self.send_body(*gateway.completion(payload))
            except InjectedToolError:
                self.send_body(500, {"error": "benchmark_injected_tool_exception"})
            except (ValueError, KeyError, TypeError) as error:
                self.send_body(400, {"error": {"message": type(error).__name__}})

    server = BenchmarkServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
        gateway.client.close()
