#!/usr/bin/env python3
"""Check credentials with the official OpenAI SDK without generating tokens."""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from stat import S_IMODE
from time import monotonic

import httpx
from openai import APIConnectionError, APIStatusError, OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from searchbench.gateway import MODEL, OPENAI_BASE
from searchbench.runner import read_key


def probe(method, key):
    start = monotonic()
    try:
        with OpenAI(api_key=key, base_url=OPENAI_BASE, max_retries=0, timeout=15,
                    http_client=httpx.Client(trust_env=False, follow_redirects=False)) as client:
            if method == "list_models":
                client.models.list()
            else:
                client.models.retrieve(MODEL)
        result = {"status": "ok", "http_status": 200}
    except APIStatusError as error:
        result = {"status": "failed", "http_status": error.status_code, "error_code": error.code,
                  "error_type": error.type, "sdk_exception": type(error).__name__}
        request_id = error.response.headers.get("x-request-id", "")
        if re.fullmatch(r"req_[A-Za-z0-9]+", request_id):
            result["request_id"] = request_id
    except (APIConnectionError, ValueError) as error:
        result = {"status": "failed", "sdk_exception": type(error).__name__}
    result["elapsed_ms"] = round((monotonic() - start) * 1000, 3)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    key = read_key("OPENAI_API_KEY", args.env_file)
    record = {
        "observed_at_utc": datetime.now(timezone.utc).isoformat(),
        "dotenv_file": "explicit private .env",
        "dotenv_permissions": oct(S_IMODE(args.env_file.stat().st_mode)) if args.env_file.is_file() else None,
        "dotenv_interpolation": False, "key_present": bool(key),
        "key_has_whitespace": bool(key and any(ch.isspace() for ch in key)),
        "octen_key_present": bool(read_key("OCTEN_API_KEY", args.env_file)),
        "env_overrides_present": {
            name: bool(os.environ.get(name)) for name in (
                "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_BASE", "OPENAI_ORG_ID",
                "OPENAI_PROJECT_ID", "HTTPS_PROXY", "ALL_PROXY"
            )
        },
        "official_base": OPENAI_BASE, "expected_model": MODEL, "sdk_version": version("openai"),
        "chat_completion_requests": 0, "search_requests": 0, "new_estimated_usd": 0.0,
    }
    methods = ("list_models", "retrieve_selected_model")
    record["probes"] = {method: probe(method, key) for method in methods} if key else {}
    output = json.dumps(record, indent=2) + "\n"
    if args.output:
        with args.output.open("x") as stream:
            stream.write(output)
    print(output, end="")
    return 0 if key and all(p["status"] == "ok" for p in record["probes"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
