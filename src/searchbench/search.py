"""Octen retrieval and the framework-neutral tool boundary."""

import asyncio
import json
import re
from dataclasses import dataclass
from threading import BoundedSemaphore, Condition, Lock
from time import monotonic, sleep

import httpx

from .task import CLICKUP, CLICKUP_LIMIT, LINEAR, TOOL_DESCRIPTION
from .trace import Budget, BudgetExceeded, Trace

OCTEN_BASE = "https://api.octen.ai"
COUNT = 4
HIGHLIGHT_TOKENS = 256
BROAD_QUERIES = 3
# Reserve list pricing rather than relying on promotional rates or included calls.
SEARCH_RESERVE = 0.005
WEB_PUBLIC_PRICE_PER_QUERY = 0.001
CONTENT_PER_RESULT = 0.0005


class SearchError(Exception):
    def __init__(self, code, retryable=False):
        super().__init__(str(code))
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class SearchOptions:
    mode: str = "web"
    domains: tuple[str, ...] = ()
    full_content: bool = False
    dynamic: bool = False

    def request(self, query):
        params = {
            "count": COUNT,
            "highlight": {"enable": True, "max_tokens": HIGHLIGHT_TOKENS},
            "full_content": {"enable": self.full_content},
        }
        if self.full_content:
            params["full_content"]["max_tokens"] = 640
        if self.domains:
            params["include_domains"] = list(self.domains)
        if self.dynamic:
            params["result_type"] = "dynamic"
        if self.mode in {"pulse-lite", "pulse-standard"}:
            mode = self.mode.removeprefix("pulse-")
            return "/pulse-search", {"query": query, "count": COUNT, "mode": mode}
        if self.mode == "broad":
            return "/broad-search", {
                "query": query, "max_queries": BROAD_QUERIES, "search_options": params
            }
        if self.mode == "premier":
            return "/search-premier", {"query": query, **params}
        if self.mode == "web":
            return "/search", {"query": query, **params}
        raise ValueError("unknown Octen search mode")

    @property
    def reservation(self):
        if self.mode in {"pulse-lite", "pulse-standard"}:
            return 0.0002
        queries = BROAD_QUERIES if self.mode == "broad" else 1
        # Count each possible Broad sub-query at list price for a conservative estimate.
        return queries * (SEARCH_RESERVE + COUNT * CONTENT_PER_RESULT * self.full_content)


def rows_from_octen(body):
    data = body["data"]
    if "search_results" in data:
        return [item for group in data["search_results"] for item in group["results"]]
    return data["results"]


class Octen:
    def __init__(self, client: httpx.Client, key: str, trace: Trace, budget: Budget):
        self.client, self.key, self.trace, self.budget = client, key, trace, budget

    def search(self, query, options=SearchOptions()):
        endpoint, payload = options.request(query)
        self.budget.reserve(options.reservation)
        self.trace.add("provider_request", endpoint=endpoint, body=payload,
                       reserved_usd=options.reservation)
        start = monotonic()
        try:
            response = self.client.post(
                OCTEN_BASE + endpoint, json=payload, headers={"x-api-key": self.key}
            )
        except (httpx.TimeoutException, httpx.NetworkError) as error:
            self.trace.add("provider_error", endpoint=endpoint, error=type(error).__name__)
            raise SearchError(type(error).__name__, retryable=True) from None
        try:
            body = response.json()
        except ValueError:
            body = None
        self.trace.add("provider_response", endpoint=endpoint, http_status=response.status_code,
                       latency_ms=round((monotonic() - start) * 1000, 3), body=body)
        if not response.is_success:
            raise SearchError(response.status_code, response.status_code in {429, 500, 502, 503, 504})
        if not isinstance(body, dict) or body.get("code") != 0:
            code = body.get("code") if isinstance(body, dict) else "invalid_json"
            raise SearchError(code, code in {429, 500, 502, 503, 504})
        try:
            return rows_from_octen(body)
        except (KeyError, TypeError):
            raise SearchError("invalid_response_shape") from None


class FixtureSearch:
    """Synthetic providers with latency and a repeatable first failure."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.failed = False
        self.lock = Lock()

    def search(self, query, options):
        sleep(0.075)
        with self.lock:
            if self.scenario == "recover" and not self.failed:
                self.failed = True
                raise SearchError(503, retryable=True)
        query = query.lower()
        if "linear" in query:
            return [{"url": LINEAR, "title": "Linear pricing fixture",
                     "highlight": "Business: USD 16/seat/month yearly, unlimited teams, Linear Insights included."}]
        limit = {"url": CLICKUP_LIMIT, "title": "Automation actions fixture",
                 "highlight": "Business includes 10,000 Actions per Workspace per month."}
        if self.scenario == "sufficient-first-pass":
            return [self.clickup_pricing(), limit]
        if "automation" in query:
            if self.scenario == "missing":
                return []
            if self.scenario == "permanent":
                raise SearchError(403)
            if self.scenario == "conflict":
                return [
                    {"url": CLICKUP_LIMIT, "title": "Help center fixture", "highlight": "Business: 5,000 Actions monthly."},
                    {"url": CLICKUP, "title": "Pricing fixture", "highlight": "Business: 10,000 Actions monthly."},
                ]
            if self.scenario != "required":
                return [limit]
            return [self.clickup_pricing(), limit]
        return [self.clickup_pricing()]

    @staticmethod
    def clickup_pricing():
        return {"url": CLICKUP, "title": "ClickUp pricing fixture",
                "highlight": "Business: displayed USD 17/seat/month yearly and Google SSO included."}


TOOL_STUDIES = ("slow-retry", "partial-failure", "raised-exception")


class InjectedToolError(RuntimeError):
    """A local exception deliberately allowed to reach the framework dispatcher."""


class ToolStudy:
    """Apply one recorded intervention per target before the actual provider call."""

    def __init__(self, mode):
        if mode not in TOOL_STUDIES:
            raise ValueError("unknown tool study")
        self.mode = mode
        self.applied = set()
        self.lock = Lock()

    def apply(self, query, call, trace):
        vendors = set(re.findall(r"\b(?:linear|clickup)\b", query.lower()))
        if len(vendors) != 1:
            return
        vendor = vendors.pop()
        if vendor == "linear" and self.mode != "slow-retry":
            return
        with self.lock:
            if vendor in self.applied:
                return
            self.applied.add(vendor)
        if vendor == "linear":
            trace.add("tool_intervention", call=call, intervention="local_delay", delay_ms=900)
            sleep(0.9)
            return
        if self.mode == "raised-exception":
            trace.add("tool_intervention", call=call, intervention="raised_exception")
            raise InjectedToolError("benchmark_injected_tool_exception")
        retryable = self.mode == "slow-retry"
        trace.add("tool_intervention", call=call, intervention="injected_failure",
                  synthetic_error_code=503 if retryable else 403, retryable=retryable)
        raise SearchError(503 if retryable else 403, retryable=retryable)


class ResearchTool:
    def __init__(self, provider, trace, scenario, *, max_calls=6, parallel=True, enabled=True, study=None):
        self.provider, self.trace, self.scenario = provider, trace, scenario
        self.max_calls, self.enabled = max_calls, enabled
        self.study = study
        self.slots = BoundedSemaphore(4 if parallel else 1)
        self.lock = Lock()
        self.calls = 0
        self.urls = set()
        self.pending = Condition()
        self.active = 0

    def drain(self):
        with self.pending:
            return self.pending.wait_for(lambda: self.active == 0, timeout=30)

    def search_web(self, query: str, *, origin="model") -> str:
        with self.pending:
            self.active += 1
        try:
            return self._search_web(query, origin)
        finally:
            with self.pending:
                self.active -= 1
                self.pending.notify_all()

    def _search_web(self, query, origin):
        with self.lock:
            self.calls += 1
            call = self.calls
        self.trace.add("tool_requested", call=call, query=query, origin=origin)
        if not self.enabled or call > self.max_calls or not isinstance(query, str) or not query.strip() or len(query) > 500:
            error = ("search_disabled" if not self.enabled else
                     "tool_call_limit" if call > self.max_calls else "invalid_query")
            self.trace.add("tool_rejected", call=call, error=error)
            return json.dumps({"error": error})

        with self.slots:
            self.trace.add("tool_started", call=call)
            for attempt in range(1, 3):
                self.trace.add("tool_attempt", call=call, attempt=attempt)
                try:
                    if self.study and attempt == 1:
                        self.study.apply(query, call, self.trace)
                    rows = self.provider.search(query.strip(), SearchOptions())
                    break
                except InjectedToolError:
                    self.trace.add("tool_finished", call=call, error="benchmark_injected_tool_exception")
                    raise
                except (SearchError, BudgetExceeded) as error:
                    code = getattr(error, "code", "budget_exhausted")
                    self.trace.add("tool_attempt_failed", call=call, attempt=attempt, error=code)
                    if attempt == 2 or not getattr(error, "retryable", False):
                        self.trace.add("tool_finished", call=call, error=code)
                        return json.dumps({"error": code})
                    sleep(0.2)

            filtered = []
            for row in rows[:COUNT]:
                if not isinstance(row, dict) or not str(row.get("url", "")).startswith(("https://", "http://")):
                    continue
                filtered.append({**{k: row[k] for k in ("url", "time_published", "time_last_crawled") if k in row},
                                 "title": str(row.get("title") or "")[:200],
                                 "highlight": str(row.get("highlight") or "")[:1200]})
            with self.lock:
                self.urls.update(row["url"] for row in filtered)
            self.trace.add("tool_finished", call=call, results=filtered)
            return json.dumps({"results": filtered}, ensure_ascii=False)

    def sync_function(self):
        def search_web(query: str) -> str:
            return self.search_web(query)
        search_web.__doc__ = TOOL_DESCRIPTION
        return search_web

    def async_function(self):
        async def search_web(query: str) -> str:
            return await asyncio.to_thread(self.search_web, query)
        search_web.__doc__ = TOOL_DESCRIPTION
        return search_web
