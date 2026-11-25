#!/usr/bin/env python3
"""Pair live OpenAI answers using the first and complete evidence from a real trace."""

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from searchbench.gateway import Gateway, MODEL
from searchbench.runner import model_probe, read_key, safe_error
from searchbench.task import SYSTEM, TASK, parse_report, score
from searchbench.trace import Budget, Trace

PRIMARY = REPO / "evidence/framework-live-current"
CASES = {
    "plain": PRIMARY / "plain-baseline/trace.jsonl",
    "openai-agents": PRIMARY / "frameworks/openai-agents--agent--parallel--r1/trace.jsonl",
    "pydantic-ai": PRIMARY / "frameworks/pydantic-ai--agent--parallel--r1/trace.jsonl",
    "mastra": PRIMARY / "frameworks/mastra--agent--parallel--r1/trace.jsonl",
}


def load_observations(path):
    records = [json.loads(line) for line in path.read_text().splitlines()]
    first_dispatch = next(e for e in records if e["event"] == "tool_started")
    cutoff = next(e["at_ms"] for e in records if e["event"] == "model_request"
                  and e["at_ms"] > first_dispatch["at_ms"])
    queries = {e["call"]: e["query"] for e in records if e["event"] == "tool_requested"}
    deliveries = [(e["at_ms"], {"query": queries[e["call"]], "results": e["results"]})
                  for e in records if e["event"] == "tool_finished" and e.get("results")]
    first = [body for at, body in deliveries if at < cutoff]
    complete = [body for _, body in deliveries]
    if not first or len(complete) <= len(first):
        raise ValueError("trace has no evidence added after its first search round")
    return first, complete


def answer(key, budget, record, evidence, output, date):
    trace = Trace()
    gateway = Gateway(trace, budget, mode="live", scenario="agent", date=date, parallel=False, key=key)
    policy = (SYSTEM + "\nUse the logged observations supplied in the user message. "
              "Base the report on these excerpts. If an excerpt lacks a needed fact, mark it unknown.")
    evidence_text = json.dumps(evidence, ensure_ascii=False)
    prompt = TASK.format(as_of=date) + "\nRecorded search observations:\n" + evidence_text
    body = {"messages": [{"role": "system", "content": policy}, {"role": "user", "content": prompt}]}
    target = output / record["case"] / f"{record['condition']}-r{record['repeat']}"
    target.mkdir(parents=True)
    record["evidence_calls"] = len(evidence)
    record["evidence_urls"] = sorted({entry["url"] for observation in evidence for entry in observation["results"]})
    before = budget.committed
    try:
        with gateway.client:
            status, data, _ = gateway.completion(body)
        record["http_status"] = status
        if status != 200:
            raise RuntimeError("OpenAI HTTP " + str(status))
        text = data["choices"][0]["message"]["content"].replace(key, "[redacted]")
        target.joinpath("output.txt").write_text(text)
        report = parse_report(text, date)
        target.joinpath("report.json").write_text(report.model_dump_json(indent=2) + "\n")
        record.update(status="ok", score=score(report, set(record["evidence_urls"])))
        record["facts"] = {fact.id: {"status": fact.status, "value": fact.value, "citations": fact.citations}
                           for fact in report.facts}
    except Exception as error:
        record.update(status="failed", error=safe_error(error, (key,)))
    finally:
        record["reserved_usd"] = round(budget.committed - before, 8)
        trace.write(target / "trace.jsonl", secrets=(key,))
        target.joinpath("summary.json").write_text(json.dumps(record, indent=2) + "\n")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--env-file", type=Path, default=REPO / ".env")
    p.add_argument("--date", default="2026-11-23")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--repeat", type=int, choices=range(1, 4), default=2)
    p.add_argument("--budget", type=float, default=0.35)
    args = p.parse_args()
    key = read_key("OPENAI_API_KEY", args.env_file)
    probe = model_probe(key)
    args.output.mkdir(parents=True)
    budget = Budget(args.budget)
    all_rows = []
    if probe["status"] == "ok":
        for case, path in CASES.items():
            first, complete = load_observations(path)
            for repeat in range(1, args.repeat + 1):
                arms = [("first", first), ("all", complete)]
                for condition, evidence in arms if repeat % 2 else reversed(arms):
                    record = {"case": case, "condition": condition, "repeat": repeat,
                              "source_trace": str(path.relative_to(REPO)), "model": MODEL}
                    answer(key, budget, record, evidence, args.output, args.date)
                    all_rows.append(record)
                    print(case, condition, repeat, record["status"], flush=True)
    summary = {"mode": "live-model-replay-of-recorded-live-octen-results", "openai_model_probe": probe,
               "new_octen_requests": 0, "model": MODEL, "estimated_committed_usd": round(budget.committed, 8),
               "runs": all_rows}
    args.output.joinpath("summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return 0 if all_rows and all(row["status"] == "ok" for row in all_rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
