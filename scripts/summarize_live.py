#!/usr/bin/env python3
"""Recompute citation provenance from recorded live wire traces without network calls."""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from searchbench.runner import ADAPTERS, live_metrics, live_status
from searchbench.task import Report, score
from searchbench.trace import Trace


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def available_runs(root):
    if (root / "plain-baseline" / "summary.json").is_file():
        yield "primary", root / "plain-baseline"
    for name, phase in (("frameworks", "primary"), ("controls", "control"),
                        ("diagnostic-repeat", "diagnostic_repeat")):
        for path in sorted((root / name).glob("*/summary.json")):
            yield phase, path.parent


def case_record(root, phase, path):
    run = read_json(path / "summary.json")
    if run["mode"] != "live":
        raise ValueError("live summaries can only contain live runs")
    trace = Trace()
    trace.events = [json.loads(line) for line in (path / "trace.jsonl").read_text().splitlines()]
    if any(e["event"] == "model_response" and e.get("source") != "openai" for e in trace.events):
        raise ValueError("encountered a non-OpenAI response in live evidence")
    observed = live_metrics(trace)
    initial_status = run["status"]
    regraded_status = initial_status
    citation_metrics = run.get("score", {})
    unsupported = []
    if (path / "report.json").is_file():
        report = Report.model_validate_json((path / "report.json").read_text())
        urls = set(observed["model_visible_evidence_urls"])
        citation_metrics = score(report, urls)
        unsupported = sorted({url for fact in report.facts for url in fact.citations} - urls)
        if initial_status in {"ok", "failed_invalid_citation"}:
            verdict = "failed_invalid_citation" if unsupported else "ok"
            regraded_status = live_status(verdict, observed)
    provider_median = median(observed["octen_response_latency_ms"]) if observed["octen_response_latency_ms"] else None
    estimates = [observed[name] for name in ("openai_list_price_estimate_usd", "octen_public_price_estimate_usd")]
    return {
        "phase": phase, "adapter": run["adapter"], "scenario": run["scenario"], "dispatch": run["dispatch"],
        "requested_model": run["model"], "observed_models": sorted({
            e["body"]["model"] for e in trace.events if e["event"] == "model_response" and "model" in e["body"]
        }),
        "recorded_status": initial_status, "audited_status": regraded_status,
        "model_turns": run["model_requests"], "model_search_calls": observed["model_search_calls"],
        "search_rounds": observed["model_search_rounds"], "later_round_search_calls": observed["model_followup_search_calls"],
        "developer_prefetch_calls": observed["developer_prefetch_calls"],
        "executed_search_calls": run["tools_started"], "octen_http_successes": observed["octen_http_successes"],
        "max_model_tool_batch": run["max_model_tool_batch"], "overlapping_tool_pairs": run["overlapping_tool_pairs"],
        "failed_tool_attempts": run["failed_attempts"], "terminal_tool_failures": run["terminal_tool_failures"],
        "e2e_ms": run["e2e_ms"], "median_octen_http_ms": round(provider_median, 3) if provider_median is not None else None,
        "input_tokens": run["input_tokens"], "output_tokens": run["output_tokens"],
        "matched_reference_facts": citation_metrics.get("correct_slots_against_reference"),
        "verified_facts": citation_metrics.get("verified_slots"),
        "matched_citations": citation_metrics.get("retrieved_citations"), "total_citations": citation_metrics.get("citations"),
        "unsupported_citations": unsupported,
        "measured_usage_estimate_usd": round(sum(x for x in estimates if x is not None), 8) if any(x is not None for x in estimates) else None,
        "estimated_reservations_usd": run["estimated_committed_usd"],
        "error": run.get("error"),
        "search_queries": [e["query"] for e in trace.events if e["event"] == "tool_requested"],
        "evidence": str(path.relative_to(root) / "trace.jsonl"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=REPO / "evidence/framework-live-current")
    args = parser.parse_args()
    root = args.input
    records = [case_record(root, phase, path) for phase, path in available_runs(root)]
    if not records:
        parser.error("no live runs found")
    records.sort(key=lambda row: (("primary", "control", "diagnostic_repeat").index(row["phase"]),
                                  ADAPTERS.index(row["adapter"]), row["scenario"], row["dispatch"]))
    with (root / "case-results.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        for row in records:
            writer.writerow({key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                             for key, value in row.items()})
    phases = {}
    for phase in dict.fromkeys(record["phase"] for record in records):
        rows = [record for record in records if record["phase"] == phase]
        phases[phase] = {
            "runs": len(rows), "recorded_outcomes": dict(Counter(row["recorded_status"] for row in rows)),
            "audited_outcomes": dict(Counter(row["audited_status"] for row in rows)),
            "model_search_calls": sum(row["model_search_calls"] for row in rows),
            "developer_prefetch_calls": sum(row["developer_prefetch_calls"] for row in rows),
            "successful_octen_requests": sum(row["octen_http_successes"] for row in rows),
            "usage_estimate_usd": round(sum(row["measured_usage_estimate_usd"] or 0 for row in rows), 8),
        }
    (root / "audit.json").write_text(json.dumps({"phases": phases, "records": records}, indent=2) + "\n")
    print(json.dumps(phases, indent=2))


if __name__ == "__main__":
    main()
