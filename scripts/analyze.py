#!/usr/bin/env python3
"""Summarize recorded runs without network calls."""

import argparse
import csv
import json
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[1]


def middle(values):
    values = [float(v) for v in values if v not in (None, "")]
    return round(median(values), 3) if values else None


def source_lines(path):
    return sum(bool(line.strip()) and not line.lstrip().startswith("#")
               for line in path.read_text().splitlines())


def frameworks(directory):
    with (directory / "matrix.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    by_adapter = {}
    for name in dict.fromkeys(row["adapter"] for row in rows):
        subset = [row for row in rows if row["adapter"] == name]
        parallel = [row for row in subset if row["scenario"] == "agent" and row["dispatch"] == "parallel"]
        serial = [row for row in subset if row["scenario"] == "agent" and row["dispatch"] == "sequential"]
        source = REPO / "src/searchbench/adapters" / (name.replace("-", "_") + ".py")
        is_ts = name in {"mastra", "vercel"}
        by_adapter[name] = {
            "cases": len(subset), "pass": sum(row["assessment_passed"] == "True" for row in subset),
            "adapter_source_lines": source_lines(source if not is_ts else REPO / "mastra/agent.mjs"),
            "shared_source_lines_for_typescript": source_lines(REPO / "src/searchbench/adapters/typescript.py") if is_ts else None,
            "parallel_overlap_pairs": middle(row["overlapping_tool_pairs"] for row in parallel),
            "parallel_wall_ms": middle(row["e2e_ms"] for row in parallel),
            "sequential_wall_ms": middle(row["e2e_ms"] for row in serial),
            "model_turns": middle(row["model_requests"] for row in parallel),
            "tool_calls": middle(row["tool_requests"] for row in parallel),
        }
    return by_adapter


def retrieval(directory):
    summary = json.loads((directory / "summary.json").read_text())
    by_mode = {}
    for mode in dict.fromkeys(case["variant"] for case in summary["cases"]):
        cases = [case for case in summary["cases"] if case["variant"] == mode]
        successful = [case for case in cases if case["status"] == "ok"]
        metrics = {
            "cases": len(cases), "successful": len(successful),
            "http_statuses": sorted({case["http_status"] for case in cases if case.get("http_status")}),
            "client_median_ms": middle(case["latency_ms"] for case in successful),
            "octen_median_ms": middle(case.get("provider_latency_ms") for case in successful),
            "rows": sum(case["rows"] for case in successful),
            "absolute_vendor_rows": sum(case["official_rows"] for case in successful),
            "scheme_less_rows": 0,
            "scheme_less_vendor_rows": 0,
            "highlight_chars": sum(case["highlight_chars"] for case in successful),
            "full_content_chars": sum(case["full_content_chars"] for case in successful),
        }
        for case in successful:
            targets = {"linear": ("linear.app",), "clickup": ("clickup.com",),
                       "follow-up": ("clickup.com",)}.get(case["query"], ("linear.app", "clickup.com"))
            for url in case["urls"]:
                if not url.startswith(("https://", "http://")):
                    host = urlsplit("https://" + url.lstrip("/")).hostname or ""
                    metrics["scheme_less_rows"] += 1
                    metrics["scheme_less_vendor_rows"] += any(host == d or host.endswith("." + d) for d in targets)
        by_mode[mode] = metrics
    return by_mode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, default=REPO / "evidence")
    args = parser.parse_args()
    source = args.evidence
    output = {
        "frameworks": frameworks(source / "framework-mock"),
        "single_worker": frameworks(source / "framework-timing"),
        "evidence_sufficiency": frameworks(source / "framework-sufficiency"),
        "octen": {path.name: retrieval(path) for path in sorted(source.glob("provider-live*"))},
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
