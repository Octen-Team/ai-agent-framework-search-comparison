#!/usr/bin/env python3
"""Extract scheduler and recovery behavior from saved live tool interventions."""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import median

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from searchbench.runner import ADAPTERS, carries_tool_evidence
from searchbench.task import GOLD


def read(path):
    return json.loads(path.read_text())


def trace_row(root, path, condition):
    run = read(path / "summary.json")
    trace = [json.loads(line) for line in (path / "trace.jsonl").read_text().splitlines()]
    requested = {e["call"]: e for e in trace if e["event"] == "tool_requested"}
    started = {e["call"]: e["at_ms"] for e in trace if e["event"] == "tool_started"}
    finished = {e["call"]: e for e in trace if e["event"] == "tool_finished"}
    interventions = [e for e in trace if e["event"] == "tool_intervention"]
    replies = [e for e in trace if e["event"] == "model_response" and e["source"] == "openai"]
    batch = []
    for e in replies:
        for choice in e["body"].get("choices", []):
            calls = choice["message"].get("tool_calls") or []
            batch = [call for call in calls if call.get("function", {}).get("name") == "search_web"]
            if batch:
                break
        if batch:
            turn = e
            break
    next_model = next((e for e in trace if e["event"] == "model_request" and e["at_ms"] > turn["at_ms"]), None) if batch else None
    window_end = next_model["at_ms"] if next_model else float("inf")
    match = []
    payloads = [(c["id"], json.loads(c["function"]["arguments"]).get("query")) for c in batch]
    available = {i for i, e in requested.items() if batch and turn["at_ms"] <= e["at_ms"] < window_end}
    for call_id, query in payloads:
        call = next((i for i in sorted(available) if requested[i]["query"] == query), None)
        if call is not None:
            available.remove(call)
            match.append((call_id, call))
    observation = [m for m in (next_model["body"].get("messages") if next_model else []) or []
                   if carries_tool_evidence(m)]
    delivered = [m.get("tool_call_id") for m in observation if m.get("tool_call_id")]
    batch_ends = [finished[i]["at_ms"] for _, i in match if i in finished]
    batch_starts = [started[i] for _, i in match if i in started]
    slow = next((e["call"] for e in interventions if e["intervention"] == "local_delay"), None)
    injected = next((e for e in interventions if e["intervention"] in
                     {"injected_failure", "raised_exception"}), None)
    injected_call = injected["call"] if injected else None
    terminal = injected_call in finished and "error" in finished[injected_call]
    failure_time = finished[injected_call]["at_ms"] if terminal else float("inf")
    later_queries = [e["query"] for i, e in requested.items() if e["at_ms"] > failure_time
                     and re.search(r"\bclickup\b", e["query"], re.IGNORECASE)]
    later_success = any(finished.get(i, {}).get("results") and
                        e["at_ms"] > failure_time and e["query"] in later_queries for i, e in requested.items())
    errors = [e["error"] for e in finished.values() if "error" in e]
    rendered = str(observation)
    local_code = injected.get("synthetic_error_code") if injected else None
    error_visible = bool(terminal and (re.search(r"error.{0,14}" + str(local_code), rendered, re.I)
                                       if local_code else "benchmark_injected_tool_exception" in rendered))
    first_batch_matched = {i for _, i in match}
    sibling_success = any(finished.get(i, {}).get("results") for i in first_batch_matched - {injected_call})
    score = run.get("score", {})
    return {
        "condition": condition, "adapter": run["adapter"], "status": run["status"],
        "first_batch": len(batch), "batch_calls_dispatched": len(match),
        "overlapping_pairs": run["overlapping_tool_pairs"], "all_first_batch_tool_ids_returned": (
            bool(batch) and all(call_id in delivered for call_id, _ in payloads)),
        "observation_messages": len(observation),
        "initial_dispatch_spread_ms": round(max(batch_starts) - min(batch_starts), 3) if batch_starts else None,
        "first_batch_span_ms": round(max(batch_ends) - min(batch_starts), 3) if batch_starts and batch_ends else None,
        "finish_to_next_model_ms": round(window_end - max(batch_ends), 3) if next_model and batch_ends else None,
        "slow_tool_duration_ms": round(finished[slow]["at_ms"] - started[slow], 3) if slow in finished else None,
        "injected_code": local_code,
        "injected_intervention": injected["intervention"] if injected else None,
        "both_interventions_in_first_batch": slow in first_batch_matched and injected_call in first_batch_matched,
        "sibling_provider_result": bool(sibling_success),
        "model_continued_after_first_batch": next_model is not None,
        "injected_call_recovered_by_wrapper": bool(injected and finished.get(injected_call, {}).get("results")),
        "terminal_returned": bool(terminal),
        "terminal_error_visible_in_next_model": error_visible,
        "later_clickup_queries": later_queries, "later_clickup_query_succeeded": later_success,
        "terminal_codes": errors, "tool_attempts": run["tool_attempts"], "model_search_calls": run["model_search_calls"],
        "model_search_rounds": run["model_search_rounds"], "octen_http_successes": run["octen_http_successes"],
        "verified_slots": score.get("verified_slots"), "correct_slots": score.get("correct_slots_against_reference"),
        "citations": score.get("citations"), "matched_citations": score.get("retrieved_citations"),
        "e2e_ms": run["e2e_ms"], "input_tokens": run.get("input_tokens"), "output_tokens": run.get("output_tokens"),
        "estimated_committed_usd": run["estimated_committed_usd"], "error": run.get("error"),
        "evidence": str((path / "trace.jsonl").relative_to(root)),
    }


def replay_value_audit(root):
    replay = root / "evidence-replay"
    if not (replay / "summary.json").is_file():
        return []
    outcomes = []
    for row in read(replay / "summary.json")["runs"]:
        relative = Path(row["case"]) / f"{row['condition']}-r{row['repeat']}" / "output.txt"
        output = replay / relative
        values = {}
        if output.is_file():
            raw = output.read_text().strip()
            if raw.startswith("```") and raw.endswith("```"):
                raw = raw.partition("\n")[2][:-3].strip()
            try:
                values = {f["id"]: str(f["value"]).strip().lower()
                          for f in json.loads(raw)["facts"] if f["status"] == "verified"}
            except (TypeError, ValueError, KeyError):
                pass
        outcomes.append({"case": row["case"], "condition": row["condition"], "repeat": row["repeat"],
                         "schema_status": row["status"],
                         "value_only_matches": sum(values.get(slot) == gold[0] for slot, gold in GOLD.items()),
                         "clickup_automations": values.get("clickup_automations"),
                         "matched_citations": row.get("score", {}).get("retrieved_citations"),
                         "reference_values_only": True, "evidence": str(relative)})
    return outcomes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=REPO / "evidence/framework-deep-dive")
    args = parser.parse_args()
    root = args.input
    records = [trace_row(root, p.parent, condition)
               for condition in ("slow-retry", "serial-batch", "partial-failure", "raised-exception")
               for p in (root / condition).glob("*/summary.json")]
    records.sort(key=lambda r: (r["condition"], ADAPTERS.index(r["adapter"])))
    with (root / "tool-execution.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        for row in records:
            writer.writerow({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in row.items()})
    digest = {}
    for condition in dict.fromkeys(r["condition"] for r in records):
        subset = [r for r in records if r["condition"] == condition]
        digest[condition] = {
            "runs": len(subset), "status": dict(Counter(r["status"] for r in subset)),
            "two_calls_in_first_batch": sum(r["first_batch"] == 2 for r in subset),
            "any_overlap": sum(r["overlapping_pairs"] > 0 for r in subset),
            "median_first_batch_span_ms": round(median(r["first_batch_span_ms"] for r in subset if r["first_batch_span_ms"] is not None), 3),
            "median_e2e_ms": round(median(r["e2e_ms"] for r in subset), 3),
            "injected_calls": sum(r["injected_intervention"] is not None for r in subset),
            "model_continued": sum(r["model_continued_after_first_batch"] for r in subset),
            "sibling_provider_results": sum(r["sibling_provider_result"] for r in subset),
            "wrapper_recoveries": sum(r["injected_call_recovered_by_wrapper"] for r in subset),
            "terminal_errors_visible_to_model": sum(r["terminal_error_visible_in_next_model"] for r in subset),
            "later_clickup_recoveries": sum(r["later_clickup_query_succeeded"] for r in subset),
            "actual_octen_successes": sum(r["octen_http_successes"] for r in subset),
            "fully_correct_schema_valid_reports": sum(r["correct_slots"] == 6 for r in subset),
        }
    serial = {r["adapter"]: r for r in records if r["condition"] == "serial-batch"}
    pairs = []
    for parallel in (r for r in records if r["condition"] == "slow-retry"):
        other = serial.get(parallel["adapter"])
        if not other or not all(r["first_batch"] == 2 and r["both_interventions_in_first_batch"]
                                and r["first_batch_span_ms"] is not None for r in (parallel, other)):
            continue
        pairs.append({"adapter": parallel["adapter"],
                      "parallel_ms": parallel["first_batch_span_ms"], "serial_ms": other["first_batch_span_ms"],
                      "serial_minus_parallel_ms": round(other["first_batch_span_ms"] - parallel["first_batch_span_ms"], 3)})
    replay = replay_value_audit(root)
    (root / "tool-execution.json").write_text(json.dumps({
        "conditions": digest, "dispatch_comparison_pairs": pairs, "runs": records}, indent=2) + "\n")
    if replay:
        (root / "replay-value-audit.json").write_text(json.dumps(replay, indent=2) + "\n")
    print(json.dumps({"conditions": digest, "dispatch_comparison_pairs": len(pairs),
                      "median_serial_minus_parallel_ms": round(median(p["serial_minus_parallel_ms"] for p in pairs), 3)
                      if pairs else None}, indent=2))


if __name__ == "__main__":
    main()
