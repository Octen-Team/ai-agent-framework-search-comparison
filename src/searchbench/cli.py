"""Command-line entry points."""

import argparse
from datetime import date

from .runner import ADAPTERS, SCENARIOS, run_one
from .search import TOOL_STUDIES


def common(parser):
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--output", help="New directory for traces, reports, and versions")
    parser.add_argument("--budget", type=float, default=5.0, help="Estimated USD ceiling, at most $5")


def main():
    parser = argparse.ArgumentParser(prog="searchbench")
    commands = parser.add_subparsers(dest="command", required=True)
    agent = commands.add_parser("agent", help="Run a single framework")
    common(agent)
    agent.add_argument("--adapter", choices=ADAPTERS, default="plain")
    agent.add_argument("--scenario", choices=SCENARIOS, default="agent")
    agent.add_argument("--mode", choices=("mock", "live"), default="mock")
    agent.add_argument("--tool-study", choices=TOOL_STUDIES, help="Apply a labeled live tool intervention")
    agent.add_argument("--dispatch", choices=("parallel", "sequential", "serial-batch"), default="parallel")
    agent.add_argument("--as-of", type=lambda x: date.fromisoformat(x).isoformat(), default=date.today().isoformat())
    provider = commands.add_parser("provider", help="Run a live Octen-only retrieval experiment")
    common(provider)
    provider.add_argument("--repeat", type=int, choices=range(1, 6), default=2)
    provider.add_argument("--sdk", action="store_true", help="Also run the documented Python SDK")
    provider.add_argument("--only", choices=("sdk", "follow-up", "additional"), help="Run a focused provider follow-up")
    args = parser.parse_args()
    if args.command == "agent":
        if args.mode == "live" and args.scenario not in {"agent", "required"}:
            parser.error("live mode supports autonomous agent search and developer-required prefetch")
        if args.dispatch == "serial-batch" and (args.mode != "live" or args.scenario != "agent"):
            parser.error("serial-batch is a live autonomous dispatch control")
        if args.tool_study and (args.mode != "live" or args.scenario != "agent"):
            parser.error("--tool-study requires --mode live --scenario agent")
        return run_one(args)
    from .provider_experiment import run_provider
    return run_provider(args)


if __name__ == "__main__":
    raise SystemExit(main())
