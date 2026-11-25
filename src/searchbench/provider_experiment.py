"""Fixed-query retrieval experiments. This command never calls a model."""

import json
from importlib.metadata import version
from pathlib import Path
from time import monotonic

import httpx

from .runner import read_key, safe_error
from .search import COUNT, HIGHLIGHT_TOKENS, OCTEN_BASE, Octen, SearchOptions, rows_from_octen
from .task import CLICKUP, CLICKUP_LIMIT, LINEAR, on_domain
from .trace import Budget, Trace, clock_stamp

QUERIES = {
    "linear": "Linear Business plan pricing annual per user unlimited teams Linear Insights",
    "clickup": "ClickUp Business plan pricing billed annually Google SSO monthly Workspace automation action limit",
    "comparison": "Compare Linear Business and ClickUp Business plan annual seat pricing Linear team limit and ClickUp monthly Workspace automation actions",
    "follow-up": "ClickUp Business monthly Workspace Automation Actions limit by plan site:help.clickup.com",
}
TARGETS = {
    "linear": ("linear.app",),
    "clickup": ("clickup.com",),
    "comparison": ("linear.app", "clickup.com"),
    "follow-up": ("clickup.com",),
}
VARIANTS = {
    "web": lambda domains: SearchOptions(),
    "web-filtered": lambda domains: SearchOptions(domains=domains),
    "web-full": lambda domains: SearchOptions(full_content=True),
    "broad": lambda domains: SearchOptions(mode="broad"),
    "premier": lambda domains: SearchOptions(mode="premier"),
}
ADDITIONAL_VARIANTS = {
    "web-dynamic": lambda domains: SearchOptions(dynamic=True),
    "pulse-lite": lambda domains: SearchOptions(mode="pulse-lite"),
    "pulse-standard": lambda domains: SearchOptions(mode="pulse-standard"),
}
URLS = (LINEAR, CLICKUP, CLICKUP_LIMIT)


def measurements(rows, domains):
    valid = [row for row in rows if isinstance(row, dict)]
    urls = [str(row["url"]) for row in valid if row.get("url")]
    top = urls[:COUNT]
    official = [url for url in urls if any(on_domain(url, host) for host in domains)]
    return {
        "rows": len(rows), "unique_urls": len(set(urls)), "urls": urls,
        "top4_official_rows": sum(any(on_domain(url, host) for host in domains) for url in top),
        "official_rows": len(official),
        "official_domains": sorted(host for host in domains if any(on_domain(url, host) for url in urls)),
        "known_primary_urls": sorted(set(urls).intersection(URLS)),
        "highlight_chars": sum(len(str(row.get("highlight") or "")) for row in valid),
        "full_content_chars": sum(len(str(row.get("full_content") or "")) for row in valid),
        "crawled_timestamps": [row["time_last_crawled"] for row in valid if row.get("time_last_crawled")],
    }


def extract(client, key, trace, budget, mode):
    budget.reserve(len(URLS) * (0.001 if mode == "standard" else 0.0025))
    body = {"urls": list(URLS), "mode": mode, "format": "markdown", "timeout": 20}
    trace.add("provider_request", endpoint="/extract", body=body)
    start = monotonic()
    response = client.post(OCTEN_BASE + "/extract", headers={"x-api-key": key}, json=body)
    result = response.json()
    trace.add("provider_response", endpoint="/extract", http_status=response.status_code,
              latency_ms=round((monotonic() - start) * 1000, 3), body=result)
    response.raise_for_status()
    if result.get("code") != 0:
        raise ValueError(f"Octen business code {result.get('code')}")
    return result["data"]["results"]


def sdk_search(key, budget, trace):
    from octen import Octen as OctenSDK
    from octen.models.search import FullContentOptions, HighlightOptions

    budget.reserve(SearchOptions().reservation)
    trace.add("sdk_request", endpoint="/search", sdk_version=version("octen"),
              query=QUERIES["linear"], count=COUNT, highlight_max_tokens=HIGHLIGHT_TOKENS)
    kwargs = {"query": QUERIES["linear"], "count": COUNT,
              "highlight": HighlightOptions(enable=True, max_tokens=HIGHLIGHT_TOKENS),
              "full_content": FullContentOptions(enable=False)}
    with OctenSDK(api_key=key, base_url=OCTEN_BASE, timeout=25, max_retries=0) as sdk:
        result = sdk.search.search(**kwargs)
    dump = result.model_dump(mode="json")
    trace.add("sdk_response", endpoint="/search", body=dump)
    if dump.get("code") != 0:
        raise ValueError(f"Octen SDK business code {dump.get('code')}")
    return rows_from_octen(dump)


def run_provider(args):
    directory = Path(args.output) if args.output else Path("runs") / (clock_stamp() + "-octen")
    directory.mkdir(parents=True, exist_ok=False)
    trace, budget = Trace(), Budget(args.budget)
    key = read_key("OCTEN_API_KEY", args.env_file)
    outcomes = []

    def measure(name, query_id, repeat, function):
        start = monotonic()
        before = budget.committed
        first_event = len(trace.events)
        trace.add("case_started", variant=name, query=query_id, repeat=repeat)
        record = {"variant": name, "query": query_id, "repeat": repeat}
        try:
            rows = function()
            record.update(status="ok", **measurements(rows, TARGETS.get(query_id, TARGETS["comparison"])))
            if query_id == "known_urls":
                record["extraction_statuses"] = [
                    {"url": row.get("url"), "status": row.get("status"),
                     "resolved_mode": row.get("resolved_mode")} for row in rows
                ]
        except Exception as error:
            record.update(status="failed", error=safe_error(error, (key,)))
        responses = [e for e in trace.events[first_event:] if e["event"] == "provider_response"]
        if responses and isinstance(responses[-1]["body"], dict):
            response = responses[-1]["body"]
            data = response.get("data") or {}
            record.update(http_status=responses[-1]["http_status"], provider_code=response.get("code"),
                          provider_latency_ms=(response.get("meta") or {}).get("latency"),
                          provider_usage=(response.get("meta") or {}).get("usage"),
                          generated_queries=data.get("queries") if isinstance(data, dict) else None)
        record.update(latency_ms=round((monotonic() - start) * 1000, 3),
                      reserved_usd=round(budget.committed - before, 8))
        trace.add("case_finished", variant=name, query=query_id, repeat=repeat, status=record["status"])
        outcomes.append(record)

    if key:
        with httpx.Client(timeout=40.0, follow_redirects=False, trust_env=False) as client:
            octen = Octen(client, key, trace, budget)
            variants = list(VARIANTS.items())
            queries = ("linear", "clickup", "comparison")
            if args.only == "follow-up":
                queries = ("follow-up",)
                variants = [(name, VARIANTS[name]) for name in ("web", "web-full", "broad")]
            if args.only == "additional":
                queries = ("linear", "clickup")
                variants = list(ADDITIONAL_VARIANTS.items())
            repeats = range(1, args.repeat + 1) if args.only != "sdk" else ()
            for repeat in repeats:
                order = variants if repeat % 2 else list(reversed(variants))
                for query_id in queries:
                    query = QUERIES[query_id]
                    for name, options in order:
                        measure(name, query_id, repeat, lambda: octen.search(query, options(TARGETS[query_id])))
                for mode in (() if args.only else ("standard", "advanced")):
                    measure("extract-" + mode, "known_urls", repeat,
                            lambda: extract(client, key, trace, budget, mode))
            if args.sdk or args.only == "sdk":
                measure("python-sdk", "linear", 1, lambda: sdk_search(key, budget, trace))
    summary = {
        "mode": "provider-only-live",
        "status": "completed" if key else "blocked_missing_octen_key",
        "budget_ceiling_usd": args.budget,
        "estimated_committed_usd": round(budget.committed, 8),
        "config": {"queries": QUERIES, "extraction_urls": URLS, "repeat": args.repeat,
                   "count": COUNT, "highlight_max_tokens": HIGHLIGHT_TOKENS, "only": args.only,
                   "sdk_enabled": args.sdk or args.only == "sdk", "httpx_version": version("httpx")},
        "cases": outcomes,
    }
    trace.write(directory / "trace.jsonl", secrets=(key,))
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"directory": str(directory), "status": summary["status"],
                      "ok": sum(o["status"] == "ok" for o in outcomes), "cases": len(outcomes),
                      "estimated_committed_usd": summary["estimated_committed_usd"]}))
    return 0 if key and all(o["status"] == "ok" for o in outcomes) else 1
