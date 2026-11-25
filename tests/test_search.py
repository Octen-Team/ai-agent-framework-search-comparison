import json

import httpx
import pytest

from searchbench.search import Octen, ResearchTool, SearchOptions, rows_from_octen
from searchbench.task import LINEAR
from searchbench.trace import Budget, BudgetExceeded, Trace


def test_octen_rest_schema_and_four_result_boundaries():
    trace, budget = Trace(), Budget()
    expected = [{"url": LINEAR, "title": "Vendor", "highlight": "x" * 2000} for _ in range(7)]

    def transport(request):
        assert request.method == "POST"
        assert str(request.url) == "https://api.octen.ai/search"
        assert request.headers["x-api-key"] == "fake-key"
        assert json.loads(request.content)["count"] == 4
        return httpx.Response(200, json={"code": 0, "data": {"results": expected}})

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        tool = ResearchTool(Octen(client, "fake-key", trace, budget), trace, "agent", max_calls=1)
        result = json.loads(tool.search_web("Linear Business"))
        assert len(result["results"]) == 4
        assert len(result["results"][0]["highlight"]) == 1200
        assert json.loads(tool.search_web("second query"))["error"] == "tool_call_limit"
    assert budget.committed == 0.005
    assert "fake-key" not in str(trace.events)


@pytest.mark.parametrize("http_status,attempts", [(429, 2), (503, 2), (403, 1)])
def test_retry_policy_and_terminal_error(http_status, attempts):
    trace, budget = Trace(), Budget()
    seen = []

    def transport(request):
        seen.append(request)
        return httpx.Response(http_status, json={"code": http_status})

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        tool = ResearchTool(Octen(client, "mock", trace, budget), trace, "agent")
        assert json.loads(tool.search_web("query")) == {"error": http_status}
    assert len(seen) == attempts
    assert sum(e["event"] == "tool_attempt_failed" for e in trace.events) == attempts
    assert budget.committed == 0.005 * attempts


def test_broad_filters_affect_provider_http_spec():
    endpoint, payload = SearchOptions(mode="broad", domains=("linear.app",)).request("query")
    assert endpoint == "/broad-search"
    assert payload["max_queries"] == 3
    assert payload["search_options"]["include_domains"] == ["linear.app"]
    data = {"data": {"search_results": [{"query": "a", "results": [1, 2]}, {"query": "b", "results": [3]}]}}
    assert rows_from_octen(data) == [1, 2, 3]
    assert SearchOptions(dynamic=True).request("query")[1]["result_type"] == "dynamic"
    assert SearchOptions(mode="pulse-lite").request("query")[1]["mode"] == "lite"


def test_budget_ceiling_and_reservations():
    budget = Budget(0.01)
    budget.reserve(0.008)
    with pytest.raises(BudgetExceeded):
        budget.reserve(0.003)
    budget.settle(0.008, 0.004)
    budget.reserve(0.005)
    assert budget.committed == pytest.approx(0.009)
    with pytest.raises(ValueError):
        Budget(5.01)
