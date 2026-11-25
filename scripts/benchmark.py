#!/usr/bin/env python3
"""Run matched cases in isolated adapter environments and write a flat CSV."""

import argparse
import csv
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from searchbench.gateway import MODEL
from searchbench.runner import ADAPTERS, model_probe, read_key
from searchbench.search import TOOL_STUDIES
from searchbench.trace import clock_stamp

CASES = {
    "core": (("agent", "parallel"), ("agent", "sequential"),
             ("required", "parallel"), ("recover", "parallel")),
    "edges": (("missing", "parallel"), ("conflict", "parallel"),
              ("permanent", "parallel"), ("tool-limit", "parallel"), ("no-search", "parallel")),
    "sufficiency": (("agent", "parallel"), ("sufficient-first-pass", "parallel")),
    "live": (("agent", "parallel"), ("agent", "sequential"),
             ("required", "parallel")),
}
LIVE_CONDITIONS = {f"{scenario}-{dispatch}": (scenario, dispatch) for scenario, dispatch in CASES["live"]}
LIVE_CONDITIONS["agent-serial-batch"] = ("agent", "serial-batch")


def expected_fixture(case, result):
    scenario, dispatch = case
    score = result.get("score", {})
    expected_verified = {"no-search": 0, "missing": 5, "conflict": 5, "permanent": 5}
    errors = {"recover": 1, "permanent": 1}
    return all((
        result.get("status") == "ok",
        score.get("verified_slots") == expected_verified.get(scenario, 6),
        score.get("correct_slots_against_reference") == score.get("verified_slots"),
        score.get("retrieved_citations") == score.get("citations"),
        result.get("failed_attempts") == errors.get(scenario, 0),
        result.get("terminal_tool_failures") == (scenario == "permanent"),
        result.get("tool_rejections", 0) >= (3 if scenario == "tool-limit" else 0),
        (dispatch != "sequential" or result.get("overlapping_tool_pairs") == 0),
        (scenario != "agent" or (result.get("model_requests") == 3 and result.get("tool_requests") == 3)),
        (scenario != "required" or (result.get("model_requests") == 1 and result.get("tool_requests") == 2)),
        (scenario != "no-search" or (result.get("model_requests") == 1 and result.get("tool_requests") == 0)),
        (scenario != "sufficient-first-pass" or
         (result.get("model_requests") == 2 and result.get("tool_requests") == 2)),
    ))



def run_label(adapter, case, repeat):
    return f"{adapter}--{case[0]}--{case[1]}--r{repeat}"


def write_matrix(folder, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with (folder / "matrix.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def blocked_rows(tasks, status, probe, task_date):
    return [
        {
            "run": run_label(adapter, case, repeat), "adapter": adapter, "scenario": case[0],
            "dispatch": case[1], "repeat": repeat, "mode": "live", "assessment_passed": False,
            "status": status, "model": MODEL, "as_of": task_date,
            "openai_auth_http_status": probe.get("http_status"),
            "openai_auth_error_code": probe.get("error_code"),
            "openai_http_attempts": 0, "model_search_calls": 0, "developer_prefetch_calls": 0,
            "octen_http_attempts": 0, "input_tokens": None, "output_tokens": None,
            "e2e_ms": None, "estimated_committed_usd": 0.0, "evidence": "preflight.json",
        }
        for adapter, case, repeat in tasks
    ]


def write_spend(folder, args, rows):
    reservations = sum(float(row.get("estimated_committed_usd") or 0) for row in rows)
    missing = sum(row["status"] == "worker_failed" for row in rows)
    available = args.budget - args.already_reserved_usd
    missing_case_ceiling = (available / len(rows)) * missing
    record = {
        "combined_ceiling_usd": args.budget,
        "prior_estimated_reservations_usd": args.already_reserved_usd,
        "new_reported_reservations_usd": round(reservations, 8),
        "reserved_for_workers_without_evidence_usd": round(missing_case_ceiling, 8),
        "combined_estimated_reservations_usd": round(args.already_reserved_usd + reservations
                                                     + missing_case_ceiling, 8),
        "actual_billed_usd": None,
    }
    (folder / "spend.json").write_text(json.dumps(record, indent=2) + "\n")

def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("--venvs", type=Path, default=REPO / ".venvs")
    parser.add_argument("--adapters", nargs="+", choices=ADAPTERS, default=ADAPTERS)
    parser.add_argument("--profile", choices=("core", "edges", "full", "sufficiency", "live"), default="core")
    parser.add_argument("--live-condition", choices=LIVE_CONDITIONS, action="append",
                        help="Run a specific live condition. Repeat the flag to select multiple conditions.")
    parser.add_argument("--tool-study", choices=TOOL_STUDIES)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=1, help="Set to 1 for comparable latency")
    parser.add_argument("--date", required=True, help="Task date, for example 2026-11-23")
    parser.add_argument("--env-file", type=Path, default=REPO / ".env")
    parser.add_argument("--output", type=Path, default=REPO / "runs" / ("matrix-" + clock_stamp()))
    parser.add_argument("--budget", type=float, default=5.0, help="Combined estimated USD ceiling")
    parser.add_argument("--already-reserved-usd", type=float, default=0.0,
                        help="Estimated reservations from earlier experiments under the same ceiling")
    args = parser.parse_args()
    if not 0 < args.budget <= 5 or args.repeat < 1 or args.jobs < 1:
        parser.error("use a positive repeat count and job count, and a budget of at most $5")
    if not 0 <= args.already_reserved_usd <= args.budget:
        parser.error("previous estimated reservations must fit within the combined ceiling")
    remaining = args.budget - args.already_reserved_usd
    live = args.profile == "live"
    if args.live_condition and not live:
        parser.error("--live-condition requires --profile live")
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    cases = (*CASES["core"], *CASES["edges"]) if args.profile == "full" else CASES[args.profile]
    if args.live_condition:
        cases = tuple(LIVE_CONDITIONS[name] for name in dict.fromkeys(args.live_condition))
    if args.tool_study and (not live or len(cases) != 1 or cases[0] not in {
        ("agent", "parallel"), ("agent", "serial-batch")
    }):
        parser.error("--tool-study requires one live agent condition with model batching permitted")
    tasks = [(adapter, case, repeat) for repeat in range(1, args.repeat + 1)
             for case in cases for adapter in args.adapters]
    config = {
        "profile": args.profile, "adapters": args.adapters, "repeat": args.repeat, "jobs": args.jobs,
        "date": args.date, "budget": args.budget, "cases": cases, "case_count": len(tasks),
        "mode": "live" if live else "mock", "tool_study": args.tool_study,
    }
    blocked = None
    if live:
        probe = model_probe(read_key("OPENAI_API_KEY", args.env_file)) if remaining else {"status": "skipped"}
        octen_configured = bool(read_key("OCTEN_API_KEY", args.env_file))
        config.update(preflight=probe, octen_key_present_in_dotenv=octen_configured,
                      already_reserved_usd=args.already_reserved_usd, available_usd=round(remaining, 8),
                      per_case_ceiling_usd=round(remaining / len(tasks), 10))
        if not remaining:
            blocked = "blocked_budget"
        elif probe.get("http_status") == 401:
            blocked = "blocked_model_authentication"
        elif probe["status"] != "ok":
            blocked = "blocked_model_probe"
        elif not octen_configured:
            blocked = "blocked_missing_octen_key"
        (args.output / "preflight.json").write_text(json.dumps({
            "openai_model_lookup": probe, "octen_key_present_in_dotenv": octen_configured,
            "credential_source": ".env", "status": blocked or "ok",
        }, indent=2) + "\n")
    (args.output / "matrix-config.json").write_text(json.dumps(config, indent=2) + "\n")
    if blocked:
        rows = blocked_rows(tasks, blocked, probe, args.date)
        write_matrix(args.output, rows)
        write_spend(args.output, args, rows)
        print(json.dumps({"status": blocked, "planned_cases": len(tasks),
                          "adapter_runs_started": 0, "openai_model_lookup": probe}))
        return 1

    def invoke(task):
        adapter, case, repeat = task
        scenario, dispatch = case
        envname = "plain" if adapter in {"mastra", "vercel"} else adapter
        python = args.venvs / envname / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        run_name = run_label(adapter, case, repeat)
        directory = args.output / run_name
        command = [str(python.absolute()), "-m", "searchbench.cli", "agent",
                   "--adapter", adapter, "--scenario", scenario, "--dispatch", dispatch,
                   "--as-of", args.date, "--mode", "live" if live else "mock",
                   "--output", str(directory), "--env-file", str(args.env_file.resolve()),
                   "--budget", str(remaining / len(tasks) if live else args.budget)]
        if args.tool_study:
            command.extend(("--tool-study", args.tool_study))
        env = os.environ | {"PYTHONPATH": str(REPO / "src")}
        if not live:
            env.pop("OPENAI_API_KEY", None)
            env.pop("OCTEN_API_KEY", None)
        process = None
        try:
            process = subprocess.run(command, cwd=REPO, env=env, capture_output=True, text=True, timeout=150)
            result = json.loads((directory / "summary.json").read_text())
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            result = {"status": "worker_failed", "error": {"type": type(error).__name__}}
        if process and process.returncode and not live:
            (args.output / (run_name + ".stderr.txt")).write_text(process.stderr)
        rating = expected_fixture(case, result) if not live else result["status"] == "ok"
        row = {
            "run": run_name, "repeat": repeat, "adapter": adapter, "scenario": scenario, "dispatch": dispatch,
            "assessment_passed": rating, **{k: v for k, v in result.items() if not isinstance(v, dict)},
            **result.get("score", {}), "error": (result.get("error") or {}).get("message"),
            "evidence": run_name + "/trace.jsonl" if (directory / "trace.jsonl").is_file() else None,
        }
        print(run_name, result["status"], "pass" if rating else "fail", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(invoke, tasks))
    write_matrix(args.output, rows)
    if live:
        write_spend(args.output, args, rows)
    return 0 if all(row["assessment_passed"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(run())
