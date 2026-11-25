#!/usr/bin/env python3
"""Install one isolated Python 3.12 environment per selected adapter."""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NAMES = ("plain", "langchain", "langgraph", "openai-agents", "pydantic-ai", "crewai",
         "llamaindex", "google-adk", "microsoft", "haystack", "smolagents", "strands",
         "agno", "camel", "octen-sdk")


def setup():
    parser = argparse.ArgumentParser()
    parser.add_argument("names", choices=NAMES, nargs="*", default=None)
    parser.add_argument("--venvs", type=Path, default=REPO / ".venvs")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--locked", action="store_true", help="Use the recorded package snapshots")
    args = parser.parse_args()

    def install(name):
        env = args.venvs / name
        subprocess.run(["uv", "venv", "--allow-existing", "--python", "3.12", str(env)], check=True)
        command = ["uv", "pip", "install", "--python", str(env / "bin/python")]
        if args.locked:
            command.extend(("-r", str(REPO / "requirements" / "snapshots" / (name + ".txt"))))
        else:
            command.extend(("-r", str(REPO / "requirements/base.txt")))
            if name != "plain":
                command.extend(("-r", str(REPO / "requirements" / (name + ".txt"))))
            else:
                command.append("pytest==9.2.0")
        subprocess.run(command, check=True)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(install, args.names or NAMES))


if __name__ == "__main__":
    setup()
