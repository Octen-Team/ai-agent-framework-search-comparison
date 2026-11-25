#!/usr/bin/env python3
"""Run focused live persistence or multi-agent examples using the benchmark gateway."""

import argparse
import asyncio
import json
import sys
from importlib.metadata import version
from pathlib import Path
from time import monotonic

import httpx

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from searchbench.gateway import Gateway, LOCAL_KEY, MAX_TURNS, MODEL, serve
from searchbench.runner import Context, live_metrics, local_model_environment, model_probe, read_key, safe_error
from searchbench.search import Octen, ResearchTool
from searchbench.task import SYSTEM, TASK, parse_report, score
from searchbench.trace import Budget, Trace


async def langgraph_resume(ctx, trace, directory):
    from langchain_core.messages import HumanMessage, ToolMessage
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
    from searchbench.adapters.langgraph import build_graph

    database = directory / "checkpoint.sqlite"
    config = {"configurable": {"thread_id": "competitor-research"}, "recursion_limit": 20}
    async with AsyncSqliteSaver.from_conn_string(str(database)) as saver:
        graph = build_graph(ctx).compile(checkpointer=saver, interrupt_after=["tools"])
        await graph.ainvoke({"messages": [HumanMessage(content=ctx.prompt)]}, config=config)
        snapshot = await graph.aget_state(config)
        saved_calls = [m.tool_call_id for m in snapshot.values["messages"] if isinstance(m, ToolMessage)]
        trace.add("workflow_paused", next_nodes=list(snapshot.next), saved_tool_call_ids=saved_calls,
                  database="checkpoint.sqlite")
        if not saved_calls or snapshot.next != ("model",):
            raise RuntimeError("no completed tool batch at the checkpoint")
    async with AsyncSqliteSaver.from_conn_string(str(database)) as saver:
        graph = build_graph(ctx).compile(checkpointer=saver)
        restored = await graph.aget_state(config)
        restored_calls = [m.tool_call_id for m in restored.values["messages"] if isinstance(m, ToolMessage)]
        restored_matches = restored_calls == saved_calls and restored.next == snapshot.next
        trace.add("workflow_reopened", next_nodes=list(restored.next), restored_calls=restored_calls,
                  checkpoint_consistent=restored_matches)
        if not restored_matches:
            raise RuntimeError("reopened checkpoint did not contain the original state")
        result = await graph.ainvoke(None, config=config)
    return result["messages"][-1].text, {
        "persisted_tool_call_ids": saved_calls, "restored_tool_call_ids": restored_calls,
        "checkpoint_version": version("langgraph-checkpoint-sqlite"),
    }


async def agents_manager(ctx, trace, directory):
    from agents import Agent, OpenAIChatCompletionsModel, RunConfig, Runner, function_tool
    from openai import AsyncOpenAI

    async with AsyncOpenAI(api_key=LOCAL_KEY, base_url=ctx.base_url, max_retries=0) as client:
        model = OpenAIChatCompletionsModel(model=MODEL, openai_client=client)
        specialists = []
        for vendor in ("Linear", "ClickUp"):
            specialist = Agent(
                name=vendor + " Research Specialist", model=model,
                instructions=(f"You are the {vendor} specialist. Use search_web for current official evidence "
                              "requested by the manager. Return facts, exact source URLs, and uncertainty. "
                              "Keep the evidence and values compact. Cite only retrieved URLs."),
                tools=[function_tool(ctx.tool.async_function())],
            )
            specialists.append(specialist.as_tool(
                tool_name="research_" + vendor.lower(),
                tool_description=f"Research only the {vendor} Business plan and report evidence to the manager.",
                max_turns=4,
                run_config=RunConfig(tracing_disabled=True),
            ))
        manager = Agent(
            name="Research Manager", model=model, tools=specialists,
            instructions=(ctx.system.replace("Use search_web when you need external evidence.",
                                             "Use the registered research specialists for external evidence.")
                          + " Delegate both vendor investigations to the appropriate specialists. "
                            "You can request follow-up work. Use only evidence their responses contain."),
        )
        result = await Runner.run(manager, ctx.prompt, max_turns=MAX_TURNS,
                                  run_config=RunConfig(tracing_disabled=True))
    delegation = []
    for event in trace.events:
        if event["event"] == "model_response":
            for choice in event["body"].get("choices", []):
                for call in choice["message"].get("tool_calls") or []:
                    name = call["function"]["name"]
                    if name in {"research_linear", "research_clickup"}:
                        delegation.append({"turn": event["turn"], "name": name, "id": call["id"]})
    trace.add("manager_delegation_observed", calls=delegation)
    if {call["name"] for call in delegation} != {"research_linear", "research_clickup"}:
        raise RuntimeError("both specialist tools were not called")
    return result.final_output, {"manager_calls": delegation, "agents_sdk_version": version("openai-agents")}


WORKFLOWS = {"langgraph-resume": langgraph_resume, "agents-manager": agents_manager}


async def execute(args):
    args.output.mkdir(parents=True, exist_ok=False)
    openai = read_key("OPENAI_API_KEY", args.env_file)
    octen = read_key("OCTEN_API_KEY", args.env_file)
    trace, budget = Trace(), Budget(args.budget)
    summary = {"kind": args.kind, "model": MODEL, "mode": "live", "task_date": args.date}
    start = monotonic()
    try:
        probe = model_probe(openai)
        trace.add("openai_model_probe", **probe)
        if probe["status"] != "ok" or not octen:
            raise RuntimeError("required live credential or model access unavailable")
        with httpx.Client(timeout=25, follow_redirects=False, trust_env=False) as client:
            tool = ResearchTool(Octen(client, octen, trace, budget), trace, "agent", max_calls=8)
            gate = Gateway(trace, budget, mode="live", scenario="agent", date=args.date,
                           parallel=True, key=openai, tool=tool)
            with serve(gate) as base, local_model_environment(base):
                ctx = Context(SYSTEM, TASK.format(as_of=args.date), tool, base, True, True)
                output, experiment = await asyncio.wait_for(WORKFLOWS[args.kind](ctx, trace, args.output),
                                                             timeout=120)
        summary.update(experiment)
        for secret in (octen, openai):
            if secret:
                output = output.replace(secret, "[redacted]")
        (args.output / "output.txt").write_text(output)
        report = parse_report(output, args.date)
        (args.output / "report.json").write_text(report.model_dump_json(indent=2) + "\n")
        observed = live_metrics(trace)
        summary["score"] = score(report, set(observed["model_visible_evidence_urls"]))
        citations_passed = summary["score"]["citations"] == summary["score"]["retrieved_citations"]
        summary["status"] = "ok" if citations_passed and observed["octen_http_successes"] else "failed_provenance"
    except Exception as error:
        summary.update(status="failed", error=safe_error(error, (openai, octen)))
    finally:
        summary.update(live_metrics(trace), e2e_ms=round((monotonic() - start) * 1000, 3),
                       estimated_committed_usd=round(budget.committed, 8))
        trace.write(args.output / "trace.jsonl", secrets=(openai, octen))
        (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--kind", choices=WORKFLOWS, required=True)
    p.add_argument("--date", required=True)
    p.add_argument("--env-file", type=Path, default=REPO / ".env")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--budget", type=float, default=0.25)
    args = p.parse_args()
    result = asyncio.run(execute(args))
    print(json.dumps({key: result.get(key) for key in
                      ("kind", "status", "e2e_ms", "openai_http_successes", "octen_http_successes",
                       "estimated_committed_usd", "error")}))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
