# Live framework results

All 16 implementations completed at least one end-to-end run using real OpenAI inference and Octen Web Search, with a schema-valid report and exact retrieved citations. Across the whole experiment, **47 of 50 live runs met those criteria** after the trace audit. The other three produced real model output that failed citation or schema validation. The original verdicts and raw responses are preserved. [Case CSV](../evidence/framework-live-current/case-results.csv) · [Trace audit](../evidence/framework-live-current/audit.json)

## Configuration

The new OpenAI credential authenticated and could access the selected snapshot. The newly supplied Octen credential returned HTTP 401. The previously authorized Octen credential returned a real result on the same endpoint and was used for every framework run. Both credentials were loaded from an ignored private `.env`. [OpenAI verification](../evidence/framework-live-current/openai-auth.json) · [Octen verification](../evidence/framework-live-current/octen-auth.json)

Every case used `gpt-5.4-mini-2026-03-17`, a November 23, 2026 task for Linear and ClickUp Business plans, and the same six-fact report validator. All 113 model turns reported the selected snapshot. Search sent one ordinary `POST /search` per dispatched tool attempt, with four results, a 256-token highlight request, full content disabled, and a 1,200-character per-result cap in the shared tool. All 114 dispatched searches returned successful Octen responses. Agent runtimes still serialized their own prompts, tool definitions, and observation messages. Those differences are visible in the raw model requests. [Shared request contract](../src/searchbench/search.py) · [Task and schema](../src/searchbench/task.py)

## Primary autonomous runs

Plain Python completed first. Its first model response requested separate Linear and ClickUp searches together. After it received both results, the model requested another search scoped to ClickUp and produced a six-fact report. Each remaining adapter then ran the same autonomous condition.

Fifteen first runs met the schema and exact-URL checks when scored against the full wire record. PydanticAI's first response cited an English help URL when the actual result was the Italian path. Its independent repeat passed. For smolagents, the original checker missed its native `Observation` block in a user-role message. The raw trace already contained all cited URLs in that block. The corrected scorer verified that trace and the independent repeat passed as well. [Plain baseline](../evidence/framework-live-current/plain-baseline/trace.jsonl) · [PydanticAI repeat](../evidence/framework-live-current/diagnostic-repeat/pydantic-ai--agent--parallel--r1/trace.jsonl) · [smolagents repeat](../evidence/framework-live-current/diagnostic-repeat/smolagents--agent--parallel--r1/trace.jsonl)

The table shows the first autonomous run for each framework, using the audited verdict. Calls are model-generated searches. Batch is the largest tool-call batch. Overlap is the number of overlapping search pairs. Cost is an estimate based on reported OpenAI tokens and Octen query units. Wall time includes preflight, inference, retrieval, and framework work. Each row is one observation, and the remaining 15 adapters ran with up to three workers.

| Runtime | First verdict | Calls / model turns | Batch / overlap | Matched facts / 6 | Exact URLs | Wall s | Est. USD | Raw evidence |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Plain Python + OpenAI SDK | Passed | 3 / 3 | 2 / 1 | 6 | 6 / 6 | 11.02 | 0.0104 | [Trace](../evidence/framework-live-current/plain-baseline/trace.jsonl) |
| LangChain | Passed | 2 / 3 | 1 / 0 | 6 | 6 / 6 | 10.29 | 0.0082 | [Trace](../evidence/framework-live-current/frameworks/langchain--agent--parallel--r1/trace.jsonl) |
| LangGraph | Passed | 2 / 2 | 2 / 1 | 6 | 6 / 6 | 7.71 | 0.0067 | [Trace](../evidence/framework-live-current/frameworks/langgraph--agent--parallel--r1/trace.jsonl) |
| OpenAI Agents SDK | Passed | 3 / 3 | 2 / 1 | 6 | 6 / 6 | 9.52 | 0.0114 | [Trace](../evidence/framework-live-current/frameworks/openai-agents--agent--parallel--r1/trace.jsonl) |
| PydanticAI | Citation mismatch | 3 / 3 | 2 / 1 | 6 | 7 / 8 | 9.36 | 0.0119 | [Trace](../evidence/framework-live-current/frameworks/pydantic-ai--agent--parallel--r1/trace.jsonl) |
| CrewAI | Passed | 2 / 2 | 2 / 1 | 6 | 6 / 6 | 8.30 | 0.0068 | [Trace](../evidence/framework-live-current/frameworks/crewai--agent--parallel--r1/trace.jsonl) |
| LlamaIndex | Passed | 2 / 2 | 2 / 1 | 6 | 6 / 6 | 8.16 | 0.0067 | [Trace](../evidence/framework-live-current/frameworks/llamaindex--agent--parallel--r1/trace.jsonl) |
| Google ADK | Passed | 2 / 2 | 2 / 1 | 6 | 7 / 7 | 9.82 | 0.0070 | [Trace](../evidence/framework-live-current/frameworks/google-adk--agent--parallel--r1/trace.jsonl) |
| Microsoft Agent Framework | Passed | 2 / 3 | 1 / 0 | 6 | 6 / 6 | 7.78 | 0.0080 | [Trace](../evidence/framework-live-current/frameworks/microsoft--agent--parallel--r1/trace.jsonl) |
| Haystack | Passed | 2 / 2 | 2 / 1 | 6 | 6 / 6 | 7.37 | 0.0068 | [Trace](../evidence/framework-live-current/frameworks/haystack--agent--parallel--r1/trace.jsonl) |
| smolagents | Passed on audit | 2 / 2 | 2 / 1 | 6 | 6 / 6 | 7.60 | 0.0084 | [Trace](../evidence/framework-live-current/frameworks/smolagents--agent--parallel--r1/trace.jsonl) |
| Strands Agents | Passed | 2 / 2 | 2 / 1 | 6 | 6 / 6 | 7.19 | 0.0066 | [Trace](../evidence/framework-live-current/frameworks/strands--agent--parallel--r1/trace.jsonl) |
| Agno | Passed | 2 / 2 | 2 / 1 | 6 | 6 / 6 | 6.73 | 0.0067 | [Trace](../evidence/framework-live-current/frameworks/agno--agent--parallel--r1/trace.jsonl) |
| CAMEL-AI | Passed | 2 / 2 | 2 / 0 | 6 | 6 / 6 | 7.48 | 0.0067 | [Trace](../evidence/framework-live-current/frameworks/camel--agent--parallel--r1/trace.jsonl) |
| Mastra | Passed | 4 / 4 | 2 / 1 | 6 | 6 / 6 | 10.23 | 0.0157 | [Trace](../evidence/framework-live-current/frameworks/mastra--agent--parallel--r1/trace.jsonl) |
| Vercel AI SDK | Passed | 2 / 2 | 2 / 1 | 6 | 6 / 6 | 6.65 | 0.0068 | [Trace](../evidence/framework-live-current/frameworks/vercel--agent--parallel--r1/trace.jsonl) |

## Parallel dispatch and separate live controls

- **Autonomous parallel.** All 16 models chose to search. Six used another search round. In two of those, the model searched the other vendor in a later turn, so an additional round alone does not establish that the model found evidence gaps. Fourteen models emitted a two-call batch. Thirteen adapter runs overlapped the pair. CAMEL received two calls together and executed them serially. LangChain and Microsoft Agent Framework received one call at a time in their first runs. [CAMEL trace](../evidence/framework-live-current/frameworks/camel--agent--parallel--r1/trace.jsonl) · [LangGraph trace](../evidence/framework-live-current/frameworks/langgraph--agent--parallel--r1/trace.jsonl)
- **Autonomous sequential.** This live condition requested serial model tool calls and used a single tool slot. All 16 first batches had at most one call and every run had zero search overlap. Fifteen met the output checks. smolagents returned numeric values where the schema required strings. Its raw answer also reported a five-team cap and a $12 ClickUp price, which did not match the dated Business-plan labels. [Sequential results](../evidence/framework-live-current/controls/matrix.csv) · [smolagents raw output](../evidence/framework-live-current/controls/smolagents--agent--sequential--r1/output.txt)
- **Developer-required prefetch.** The application executed two fixed Octen queries before the first model request. Thirteen models made no additional searches and three issued seven additional searches in total. Fifteen reports met the schema and URL checks. Only four matched all six dated reference fields. The other 11 schema-valid reports missed Linear's annual Business price. LlamaIndex's raw report also gave a different annual value and used `Unlimited` where the schema expected lowercase `unlimited`. Those are case-level observations. The tested fixed Linear query surfaced official pages but its delivered prefetch excerpts omitted the $16 figure in the inspected traces. [LangGraph prefetch trace](../evidence/framework-live-current/controls/langgraph--required--parallel--r1/trace.jsonl) · [LlamaIndex raw output](../evidence/framework-live-current/controls/llamaindex--required--parallel--r1/output.txt) · [Linear pricing](https://linear.app/pricing)

Primary autonomous wall time had a median of 7.97 seconds. The separate sequential control had a median of 8.48 seconds. Octen request latency in the primary condition had a median of 938 ms. The compared conditions used different query paths and worker counts. These measurements describe the runs and do not isolate runtime overhead.

## Citation evidence and reliability

Every primary run matched all six dated reference values. Exact citation provenance caught PydanticAI's URL mismatch. It does not establish that a snippet supports every cited claim. For example, the plain and Mastra runs cited the canonical Linear pricing page for Insights. The raw provider response contained the Insights row beyond the shared tool's 1,200-character cutoff. A separate parameterized Linear pricing result delivered to the model mentioned Insights directly. The evidence for the claim was visible, but the cited excerpt alone did not contain it. No sampled audit was extrapolated into a full citation-entailment score. [Plain trace](../evidence/framework-live-current/plain-baseline/trace.jsonl) · [Mastra trace](../evidence/framework-live-current/frameworks/mastra--agent--parallel--r1/trace.jsonl)

There were no terminal Octen errors or retry attempts in the 50 live agent runs. The search wrapper's retry logic remains an implementation feature with separate mocked coverage. Native multi-agent operation and durable session recovery remain documentation-only in this study. [Framework comparison](FRAMEWORK_COMPARISON.md) · [Framework inventory](../FRAMEWORK_LANDSCAPE.md)

## Spend

The 50 agent runs recorded 275,673 input tokens, 20,409 output tokens, and 114 successful Octen searches. The public-rate estimate from reported usage is **$0.4126** for those runs. Including earlier experiments and conservative reservations, the project accounted for **$1.4127** of the $5 ceiling. Actual account billing totals were unavailable. [Combined spend ledger](../evidence/project-spend.json)
