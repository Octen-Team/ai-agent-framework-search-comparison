import json, os
import httpx

async def search_web(query: str) -> str:
    """Search the web for current competitor prices, limits and features."""
    body = {"query": query[:500], "count": 4,
            "highlight": {"enable": True, "max_tokens": 256}}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post("https://api.octen.ai/search", json=body,
                                  headers={"x-api-key": os.environ["OCTEN_API_KEY"]})
    except httpx.HTTPError as err:  # timeout or connection error
        return json.dumps({"error": type(err).__name__})
    try:
        payload = r.json()
    except ValueError:
        payload = {}
    code = payload.get("code") if isinstance(payload, dict) else None
    if r.status_code != 200 or code != 0:  # HTTP status and business code
        return json.dumps({"error": code or r.status_code})
    fields = ("title", "url", "time_published", "time_last_crawled", "highlight")
    rows = [{k: row.get(k) for k in fields} for row in payload["data"]["results"]]
    return json.dumps({"results": rows})  # [] means searched, found nothing


def broad_rows(payload: dict) -> list[dict]:
    return [{**row, "subquery": group["query"]}
            for group in payload["data"]["search_results"]
            for row in group["results"]]
