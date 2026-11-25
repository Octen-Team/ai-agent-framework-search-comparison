# AI agent framework search comparison

Where does web search sit in an agent loop, and what changes when the model, the application, or the retrieval provider decides how to search?

This project runs the same competitor research task across **15 agent frameworks and a plain Python baseline**. The task asks for the annual-billing monthly price, one limit, and one feature for each of the Linear and ClickUp Business plans. Results use six structured fields with source URLs and a reference date of **November 23, 2026**.

## Implementations

| Scope | Runtimes |
|---|---|
| Plain Python baseline | [Plain Python + OpenAI SDK](src/searchbench/adapters/plain.py) |
| 11 featured in the article | [LangChain](src/searchbench/adapters/langchain.py), [LangGraph](src/searchbench/adapters/langgraph.py), [OpenAI Agents SDK](src/searchbench/adapters/openai_agents.py), [CrewAI](src/searchbench/adapters/crewai.py), [Pydantic AI](src/searchbench/adapters/pydantic_ai.py), [CAMEL-AI](src/searchbench/adapters/camel.py), [Google ADK](src/searchbench/adapters/google_adk.py), [Microsoft Agent Framework](src/searchbench/adapters/microsoft.py), [LlamaIndex](src/searchbench/adapters/llamaindex.py), [Strands Agents](src/searchbench/adapters/strands.py), and [Mastra](mastra/agent.mjs) |
| Four additional implementations | [Haystack](src/searchbench/adapters/haystack.py), [smolagents](src/searchbench/adapters/smolagents.py), [Agno](src/searchbench/adapters/agno.py), and [Vercel AI SDK](mastra/agent.mjs) |

See the [framework inventory](FRAMEWORK_LANDSCAPE.md) for adapter IDs, package versions, and documentation-only entries. [Architecture diagrams](docs/ARCHITECTURE.md) describe execution and state for all 16 runtimes.

## Method

The live framework cases used the same OpenAI model snapshot (`gpt-5.4-mini-2026-03-17`), task and report validator. Each implementation calls a shared Octen Web Search tool that requests four results with 256-token highlights. The study separates autonomous search, sequential dispatch, developer-required prefetch, tool failures, and the provider-only comparison of Web Search and Broad Search. The deep dive also includes a SQLite resume case and a specialist delegation case.

Report schema validation, exact URL provenance, and factual accuracy are separate checks. A returned URL can match even when the supplied excerpt omits the fact it is cited for. [Method and controls](IMPLEMENTATION_PLAN.md) · [Evidence quality](docs/SEARCH_STRATEGY.md)

## Install and run offline

Run commands from the repository root. The setup script creates isolated Python **3.12** environments and requires [uv](https://docs.astral.sh/uv/). **Node.js 22+** and npm are needed for Mastra and Vercel AI SDK.

```bash
python3 scripts/setup_envs.py plain
export PYTHONPATH="$PWD/src"

.venvs/plain/bin/python -m pytest -q -rs
.venvs/plain/bin/python -m searchbench.cli agent \
  --adapter plain --mode mock --scenario agent --as-of 2026-11-23
```

For all 16 runtimes, install the remaining Python dependencies and the TypeScript lockfile.

```bash
python3 scripts/setup_envs.py
npm ci --prefix mastra
.venvs/plain/bin/python scripts/benchmark.py --profile full --date 2026-11-23 --jobs 1
```

The offline matrix uses a scripted model endpoint and synthetic search results. It requires no API keys. The setup script accepts `--locked` for the recorded Python dependency snapshots. New runs default to the ignored `runs/` directory.

## Run with live APIs

```bash
cp .env.example .env
chmod 600 .env
```

Replace the placeholders in `.env`. The runner reads this file directly. Use `--env-file` to select a different file.

| Variable | Use |
|---|---|
| `OPENAI_API_KEY` | Required for live model calls and the model-access diagnostic. |
| `OCTEN_API_KEY` | Required for live Web Search, Broad Search, and other Octen provider cases. |

```bash
.venvs/plain/bin/python scripts/check_openai.py --env-file .env

.venvs/plain/bin/python scripts/benchmark.py --profile live \
  --live-condition agent-parallel --adapters plain --date 2026-11-23 \
  --budget 0.50 --env-file .env

.venvs/plain/bin/python -m searchbench.cli provider \
  --only follow-up --repeat 2 --budget 0.10 --env-file .env
```

Use the historical date to compare against the bundled reference facts. The services still return results at run time. Price pages, snippets, model access, and timing can change. The budgets are estimates. See [Reproduction guide](docs/REPRODUCIBILITY.md) for the full matrix, deep dive, provider suite, and evidence analysis commands.

The pytest suite includes two opt-in live checks. `test_octen_web_and_broad_live` requires an Octen key. `test_plain_live` requires both keys and access to the pinned model. Set `SEARCHBENCH_RUN_LIVE=1` and run `.venvs/plain/bin/python -m pytest -q tests/test_live.py` to enable them. They can make billable requests.

## Findings and limits

- All 16 runtimes completed a validated live run. In the original 50 live cases, 47 passed the schema and exact-URL audit. [Live results](docs/LIVE_RESULTS.md)
- Across 15 matched deep-dive pairs, the median serial-minus-parallel first tool batch was 589 ms. CAMEL's tested configuration ran its two calls serially. This result describes the recorded conditions. [Tool execution study](docs/DEEP_DIVE.md)
- All 16 runtimes made another ClickUp search after receiving an injected terminal error as tool output. Eleven continued when the tool raised an exception. Five propagated it. [Error controls](docs/DEEP_DIVE.md)
- The plain Python evidence replay improved from three to six correct facts in both paired repeats. It used new model calls over recorded excerpts and issued no new searches. [Search strategy and evidence](docs/SEARCH_STRATEGY.md)

The tests cover one task, one model snapshot, and the recorded adapter settings. They give no general ranking of frameworks or search providers. Native approval and MCP features were documented separately from the live execution experiments. [Provider analysis](docs/OCTEN_SEARCH.md)

## Evidence and code

- [Evidence index](evidence/README.md) locates original results, dates, trace files, and redaction notes.
- [Research notes](ARTICLE_NOTES.md) connect the article examples with individual runs.
- [Article snippet check](examples/article-snippet/) contains the exact snippet, the check harness, and the November 25, 2026 live output.
- [Python adapters](src/searchbench/adapters/), [TypeScript adapters](mastra/), [experiment scripts](scripts/), and [tests](tests/) contain the executable project.
