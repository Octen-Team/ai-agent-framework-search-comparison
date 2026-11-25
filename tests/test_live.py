"""Opt-in integration checks. The model gate fails clearly on invalid credentials."""

import asyncio
import os
from argparse import Namespace
from pathlib import Path

import httpx
import pytest

from searchbench.runner import execute, read_key
from searchbench.search import Octen, SearchOptions
from searchbench.task import GOLD_DATE
from searchbench.trace import Budget, Trace

pytestmark = pytest.mark.skipif(os.getenv("SEARCHBENCH_RUN_LIVE") != "1", reason="live checks are opt-in")
ENV_FILE = Path(os.getenv("SEARCHBENCH_ENV_FILE", ".env"))


def test_octen_web_and_broad_live():
    key = read_key("OCTEN_API_KEY", ENV_FILE)
    assert key, "OCTEN_API_KEY is required"
    trace = Trace()
    with httpx.Client(timeout=30, follow_redirects=False) as client:
        provider = Octen(client, key, trace, Budget(0.05))
        query = "Linear Business annual plan pricing and unlimited teams"
        assert provider.search(query)
        assert provider.search(query, SearchOptions(mode="broad"))


def test_plain_live(tmp_path):
    args = Namespace(adapter="plain", mode="live", scenario="agent", dispatch="parallel",
                     env_file=ENV_FILE, budget=0.5, as_of=os.getenv("SEARCHBENCH_TASK_DATE", GOLD_DATE))
    summary = asyncio.run(execute(args, tmp_path / "live-agent"))
    assert summary["status"] == "ok", summary
    assert summary["tool_attempts"] >= 1
    assert summary["score"]["retrieved_citations"] == summary["score"]["citations"]
