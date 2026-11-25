# Where Search Fits in AI Agent Frameworks

Research and implementation plan · 2026-11-23

## Objective

Build a SaaS competitor research agent that can look up current Business-plan prices, usage limits, and features for Linear and ClickUp. Compare how frameworks run the same research loop and how Octen changes the evidence that reaches it. The deliverable is a reproducible repository with source-backed notes for a hands-on article.

## Architecture

Set one task, date, model snapshot, Web Search configuration, and six-fact JSON contract. Each fact has a value or explicit unresolved status and claim-level citations. Ask for the advertised USD per-seat monthly rate billed yearly, including a promotion if displayed. Keep the provider response, model-visible evidence, and final claim separate in the trace.

```mermaid
flowchart LR
  Task[Task and evidence rules] --> Model[OpenAI model]
  Model --> Choice{Tool call or answer?}
  Choice -->|Search arguments| Loop[Framework tool executor]
  Loop --> Tool[Shared search_web adapter]
  Tool --> Octen[Octen Web Search]
  Octen --> Tool
  Tool -->|Result matched to call| Loop
  Loop -->|Messages and state| Model
  Choice -->|Answer| Validate[Schema and citation checks]
```

In the agent-controlled case, the model selects the query and decides how to respond to a weak or failed search. The framework manages how that decision is executed. The search adapter applies the provider configuration, result trimming, shared quotas, and bounded retry. A developer-required search uses an explicit prefetch step and passes its output as evidence before the first model turn. Its results are part of the same trace.

```mermaid
flowchart TD
  Query[Fixed query] --> Web[Web Search]
  Query --> Broad[Broad Search]
  Query --> Premier[Web Search Premier]
  Broad --> Branches[Provider-generated sub-queries and result groups]
  URL[Known URL] --> Extract[Extract]
  Web --> Review[Retrieval review]
  Premier --> Review
  Branches --> Review
  Extract --> Review
```

Provider experiments run without a model. Plain Web Search ranks pages and returns query-focused highlights. Full-content mode and Extract offer more context. Extract takes known URLs. Broad Search decomposes a query within Octen. Its fan-out can happen during a single framework tool call. Web Search Premier changes retrieval and reranking. Octen Answer, Search Agent, and Deep Research add provider-side synthesis or orchestration, which would change the framework experiment. [Octen capability index](https://docs.octen.ai/llms.txt)

## Implementation sequence

1. Establish the plain Python Chat Completions loop, including tool-call ID correlation and message history.
2. Implement framework-native registration and dispatch in separate adapters. Use LangChain as a managed cycle and LangGraph as an explicit graph. Add OpenAI Agents SDK, Pydantic AI, CrewAI, LlamaIndex, Google ADK, Microsoft Agent Framework, Haystack, smolagents, Strands, Agno, and CAMEL.
3. Use a TypeScript section for Mastra and Vercel AI SDK, with the same task, model endpoint, tool boundary, and Python output validator.
4. Run mock tool loops first. Save the failures as well as the successful paths.
5. Run live Octen experiments independently. Attempt a live model credential and model probe before spending on repeat runs. Run matching live cases only after both credentials validate.
6. Document each execution model and compare it to the traces. Keep cited article notes with the repository.

Framework APIs differ in prompting, typed output, and defaults. For the common comparison use the same requested JSON and a shared validator. Preserve each framework's own message state and tool protocol. Use isolated dependency environments and save the installed versions.

## Experiment matrix

| Experiment | Intervention | Readout |
|---|---|---|
| Agent initiative | Model receives the same task and tool schema | First query chosen, model rounds, tool dispatch and return |
| Developer-required | Prefetch two specified searches before the first model turn | Tool timing, provenance, and any subsequent model-requested work |
| Iterative | Initial ClickUp evidence misses the automation limit | Follow-up query and citation to the new evidence. Pair it with sufficient first-pass evidence. |
| Missing or conflicting | Synthetic searches omit a fact or return disagreeing official-style snippets | Unknown or conflicting status, citations, and decision to search again |
| Dispatch and concurrency | Inject two tool calls in one reply. Run with a four-slot or one-slot tool executor | Model batch size, actual tool interval overlap, elapsed time |
| Recovery | Inject a transient first-attempt failure and exercise shared retry. Also test permanent and tool-limit outcomes | Attempts, terminal error, final status |
| Search ablation | Provide zero search evidence and disable the tool | Valid unresolved output, baseline completeness |
| Provider capabilities | Replay matched fixed queries through Web Search variants and Broad Search. Extract known pages separately | Latest-crawl metadata, official URL coverage, candidate evidence, result count, latency, cost |
| Live repeat | Repeat the same task and estimated spend controls across eligible adapters | Raw runs, sample counts, answer completeness, source quality, and cost |

Mock fixtures test whether the runtime moves messages and calls correctly. They predefine search and final-answer decisions. Live model traces would establish whether a model independently makes those decisions. A provider-only response can establish which evidence was available to an agent, while a claim-level human review is needed to certify entailment.

Record end-to-end wall time from adapter entry, per-request latency, model turns, tool dispatches, search attempts, overlapping intervals, input/output tokens where reported, and spend estimates. Show implementation source line counts and explain what is excluded from them. Grade all six fields against a dated vendor reference. Score retrieved URL match and official-domain match separately. Use the recorded evidence snippets for human citation review.

## Reproducibility and costs

Keep `src/searchbench` for the shared schema, gateway, tool bridge, runner, evaluation, and adapters. Use `requirements` for isolated framework dependency pins, `mastra` for the TypeScript examples, `tests` for deterministic checks, and `evidence` for reviewed outputs and raw traces. The README documents the exact commands.

Load credentials from an ignored `.env`. Send them only to their official service endpoints. Give framework processes a local gateway URL and placeholder authorization so model traffic can be measured consistently. Reserve per-request costs before forwarding, stop at the combined estimated $5 ceiling, and account conservatively for failed requests and Octen promotions. Limit model rounds, completion size, elapsed time, tool calls, and retry attempts. Inspect provider and account estimates separately if a billing receipt is needed.

Risks include expired or invalid credentials, dependency changes, hosted search entitlements, search-index lag, dynamic pricing pages, and frameworks that rewrite messages or serialize tool calls. A result report must state which conditions were observed and which remain unverified.
