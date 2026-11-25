import asyncio
from datetime import datetime
from importlib.metadata import version
import json
import os
import platform
import re
from zoneinfo import ZoneInfo

import httpx

from article_snippet import broad_rows, search_web


QUERY = "Linear Business plan pricing annual billing"
SECRET_VALUES = tuple(os.environ.get(key) for key in ("OCTEN_API_KEY", "OPENAI_API_KEY"))


def safe_print(value):
    text = str(value)
    for secret in SECRET_VALUES:
        if secret:
            text = text.replace(secret, "[redacted]")
    text = re.sub(r"(?i)(Incorrect API key provided:\s*)[^.\s\"']+", r"\1[redacted]", text)
    print(text, flush=True)


def show(value):
    safe_print(json.dumps(value, ensure_ascii=False, indent=2, default=str))


async def web_search():
    result = json.loads(await search_web(QUERY))
    if "results" in result:
        rows = []
        for row in result["results"]:
            displayed = dict(row)
            if isinstance(displayed.get("highlight"), str):
                displayed["highlight"] = displayed["highlight"][:200]
            rows.append(displayed)
        show({**result, "results": rows})
        show({"rows": len(rows), "row_fields": [list(row) for row in rows],
              "null_time_published": sum(row.get("time_published") is None for row in rows),
              "empty_time_published": sum(row.get("time_published") == "" for row in rows),
              "null_time_last_crawled": sum(row.get("time_last_crawled") is None for row in rows)})
    else:
        show(result)
    return any((row.get("url") or "").startswith("https://") for row in result.get("results", []))


async def invalid_key():
    original = os.environ.get("OCTEN_API_KEY")
    try:
        os.environ["OCTEN_API_KEY"] = "invalid-key"
        result = json.loads(await search_web(QUERY))
    finally:
        if original is None:
            os.environ.pop("OCTEN_API_KEY", None)
        else:
            os.environ["OCTEN_API_KEY"] = original
    show(result)
    return "error" in result and result.get("results") != []


async def broad_search():
    body = {
        "query": "Compare Linear Business and ClickUp Business plan annual pricing",
        "max_queries": 3,
        "search_options": {"count": 4, "highlight": {"enable": True, "max_tokens": 256}},
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post("https://api.octen.ai/broad-search", json=body,
                                     headers={"x-api-key": os.environ["OCTEN_API_KEY"]})
    payload = response.json()
    show({"http_status": response.status_code, "code": payload.get("code")})
    if response.status_code != 200 or payload.get("code") != 0:
        show(payload)
        return False
    show({"queries": payload["data"]["queries"]})
    rows = broad_rows(payload)
    show({"row_count": len(rows), "rows": [
        {key: row.get(key) for key in ("subquery", "title", "url")} for row in rows
    ]})
    return bool(rows) and all(row.get("url") and row.get("subquery") for row in rows)


async def agent_round_trip():
    from agents import Agent, Runner, function_tool

    agent = Agent(
        name="Pricing Research",
        instructions="Use search_web for anything about current pricing. Cite the URL for every claim. If the tool returns an error, say that search failed.",
        tools=[function_tool(search_web)],
    )
    result = await Runner.run(agent, "What does Linear's Business plan cost per user per month with annual billing? Cite the source URL.")
    tool_calls = []
    result_urls = set()
    for item in result.new_items:
        if item.type == "tool_call_item":
            call = item.raw_item
            tool_calls.append({
                "name": call.get("name") if isinstance(call, dict) else getattr(call, "name", None),
                "arguments": call.get("arguments") if isinstance(call, dict) else getattr(call, "arguments", None),
            })
        elif item.type == "tool_call_output_item":
            payload = item.output
            if isinstance(payload, str):
                payload = json.loads(payload)
            if isinstance(payload, dict):
                result_urls.update(row["url"] for row in payload.get("results", []) if row.get("url"))
                if "error" in payload:
                    show({"tool_error": payload["error"]})
    show({"tool_calls": tool_calls})
    safe_print(f"Final output: {result.final_output}")
    final_urls = {url.rstrip(".,;:!?") for url in re.findall(r'https?://[^\s<>"\)\]]+',
                                                          str(result.final_output))}
    matched = final_urls & result_urls
    show({"result_urls": sorted(result_urls), "matched_urls": sorted(matched)})
    return any(call["name"] == "search_web" for call in tool_calls) and bool(matched)


async def main():
    show({
        "started_at": datetime.now(ZoneInfo("Africa/Lagos")).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "httpx": version("httpx"),
        "openai-agents": version("openai-agents"),
    })
    checks = (web_search, invalid_key, broad_search, agent_round_trip)
    results = []
    for number, check in enumerate(checks, start=1):
        safe_print(f"\nCheck {number} ({check.__name__})")
        try:
            passed = await check()
        except Exception as error:
            safe_print(f"{type(error).__name__}: {error}")
            passed = False
        safe_print("PASS" if passed else "FAIL")
        results.append(passed)
    safe_print(f"Finished at {datetime.now(ZoneInfo('Africa/Lagos')).isoformat(timespec='seconds')}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
