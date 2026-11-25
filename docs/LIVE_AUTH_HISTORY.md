# Historical live authentication blocker

This page preserves the earlier blocked attempt. The current study reports 16 validated runtimes. [Current results](LIVE_RESULTS.md)

**Zero of 16 adapters completed a live end-to-end run in this historical attempt.** The official OpenAI SDK returned HTTP 401 `invalid_api_key` for both model listing and retrieval of `gpt-5.4-mini-2026-03-17`. The updated matrix independently reproduced the same response at its shared model gate and wrote all 48 planned cases as blocked. It performed no model inference or Octen calls for those cases. [SDK diagnosis](../evidence/live-auth-diagnostic.json) · [Matrix preflight](../evidence/framework-live/preflight.json) · [All live cases](../evidence/framework-live/matrix.csv)

The explicit private `.env` contained both entries and the OpenAI value contained no whitespace. The SDK was pointed directly at the official API with retries and environment proxy discovery disabled. The environment had no OpenAI endpoint, organization, or project overrides. Account access to the selected model remains unverified because authentication failed at both model endpoints. [OpenAI error reference](https://developers.openai.com/api/docs/guides/error-codes)

| Framework | Implementation | MOCKED TESTS | Live model auth | Live Octen inside adapter | Live end-to-end | Live tool calls | E2E latency / cost | Error and evidence |
|---|---|---:|---|---|---|---:|---|---|
| Plain Python + OpenAI SDK | Present | [9/9](../evidence/framework-mock/plain--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| LangChain | Present | [9/9](../evidence/framework-mock/langchain--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| LangGraph | Present | [9/9](../evidence/framework-mock/langgraph--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| OpenAI Agents SDK | Present | [9/9](../evidence/framework-mock/openai-agents--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| PydanticAI | Present | [9/9](../evidence/framework-mock/pydantic-ai--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| CrewAI | Present | [9/9](../evidence/framework-mock/crewai--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| LlamaIndex | Present | [9/9](../evidence/framework-mock/llamaindex--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| Google ADK | Present | [9/9](../evidence/framework-mock/google-adk--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| Microsoft Agent Framework | Present | [9/9](../evidence/framework-mock/microsoft--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| Haystack | Present | [9/9](../evidence/framework-mock/haystack--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| smolagents | Present | [9/9](../evidence/framework-mock/smolagents--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| Strands Agents | Present | [9/9](../evidence/framework-mock/strands--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| Agno | Present | [9/9](../evidence/framework-mock/agno--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| CAMEL-AI | Present | [9/9](../evidence/framework-mock/camel--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| Mastra | Present | [9/9](../evidence/framework-mock/mastra--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |
| Vercel AI SDK | Present | [9/9](../evidence/framework-mock/vercel--agent--parallel--r1/trace.jsonl) | Shared 401 | Unobserved | Blocked | 0 | — / $0 reserved | `invalid_api_key`. [Live case rows](../evidence/framework-live/matrix.csv) |

The **MOCKED TESTS** column preserves earlier deterministic checks. The zero tool calls reflect zero started adapter runs. The dash in the latency column means there was no end-to-end duration to measure. The three selected cases per adapter were two autonomous conditions and a separately labeled developer-prefetch control.

## Independently measured Octen retrieval

A separate run loaded the Octen key from the same private `.env`. It completed 13 of 18 requests across Web Search, domain filters, full content, Broad Search, and the SDK. Three Premier and two Extract cases returned HTTP 403 with a payment-method requirement. The provider-only run used fixed queries and no model. [Provider recheck](../evidence/provider-live-auth-followup/summary.json) · [Raw provider traces](../evidence/provider-live-auth-followup/trace.jsonl) · [Retrieval analysis](OCTEN_SEARCH.md)

## Budget

The 48 framework cases reserved $0 for inference or search. The latest provider recheck reserved $0.1265, for combined estimated reservations of **$0.5341** at that stage. The later credential recovery and live runs have their own entries in the ledger. Account billing totals were unavailable. [Matrix spend](../evidence/framework-live/spend.json) · [Combined budget ledger](../evidence/project-spend.json)

## What remains unverified

At the time of this attempt, the 16 live paths still needed evidence of model-chosen queries, full message round trips, follow-up choices, citation entailment, runtime concurrency under real service latency, recovery from live failures, and actual token usage. The existing code and official documentation support an architecture comparison. The live provider traces support retrieval findings only. [Framework comparison](FRAMEWORK_COMPARISON.md)
