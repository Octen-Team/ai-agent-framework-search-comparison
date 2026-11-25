# Research notes and examples

## The four paths

```mermaid
flowchart LR
  R[Research task] --> M[Model]
  R --> P[Developer-required prefetch]
  P --> W[Web Search]
  W --> M
  M --> F[Framework tool executor]
  F --> W
  F --> M
  M --> A[Validated cited report]
  B[One Broad Search request] --> Q[Octen sub-queries]
  Q --> G[Grouped results]
```

| Path | Who chooses queries | Who executes them | When it fits |
|---|---|---|---|
| Developer-required prefetch | Application chooses fixed queries | Application invokes the shared tool, then supplies evidence in the prompt | Each run must start with an evidence check or an approved set of sources |
| Agent-controlled Web Search | Model proposes explicit queries | Framework dispatches tools and correlates results | Research questions need different searches or adaptive follow-ups |
| Framework-side parallel search | Model emits multiple independent calls | Framework can schedule concurrent calls if the runtime and wrapper allow it | Separate vendor lookups can proceed without each other's results |
| Octen Broad Search | Octen chooses related sub-queries from one input | Provider retrieves and groups results | A single request needs multiple query angles |

The next model turn depends on the observations from the previous turn. The agent can evaluate the evidence and narrow a query after an initial batch. In the plain implementation, tool responses use the model-provided call IDs. In LangGraph, ToolNode constructs the messages and the graph's conditional edge returns to the model.

## Code excerpts

The plain SDK adapter sends the model a function schema and owns the loop. This excerpt omits argument-error handling and the request cap.

```python
reply = await client.chat.completions.create(
    model=MODEL, messages=history, tools=[TOOL_SCHEMA]
)
message = reply.choices[0].message
history.append(message.model_dump(exclude_none=True))
for call in message.tool_calls or []:
    query = json.loads(call.function.arguments)["query"]
    evidence = await search_web(query)
    history.append(
        {"role": "tool", "tool_call_id": call.id, "content": evidence}
    )
```

When the model emits no calls, the adapter returns its text and the shared validator checks six distinct entries, typed values and statuses, the requested date, and citation URLs. The parallel case uses `asyncio.gather` for dispatch. [Plain adapter](src/searchbench/adapters/plain.py) · [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling)

With LangGraph, the developer writes the edges and the framework runs the tool node.

```python
graph.add_node("tools", ToolNode(tools))
graph.add_conditional_edges("model", tools_condition, {"tools": "tools", END: END})
graph.add_edge("tools", "model")
```

LangChain's `create_agent` builds a similar model/tool cycle. Its benchmark adapter has 12 nonblank lines, compared with 27 in the explicit graph and 33 in plain Python. Stack depth, deployment work, and production observability are outside the line count. [LangGraph adapter](src/searchbench/adapters/langgraph.py) · [LangChain adapter](src/searchbench/adapters/langchain.py) · [ToolNode reference](https://reference.langchain.com/python/langgraph.prebuilt/tool_node/ToolNode)

Octen exposes the same query as Web Search for all adapters. The provider-only Broad experiment changes the endpoint and payload.

```python
endpoint = "/broad-search"
payload = {
    "query": "Compare Linear and ClickUp Business plan limits and annual pricing",
    "max_queries": 3,
    "search_options": {"count": 4},
}
# Use the same key and client. Inspect data.queries and data.search_results.
```

A model might call one Broad Search tool while Octen executes three searches. A different run might have the model emit three separate Web Search calls. These paths can produce different queries, rankings, evidence volumes, latency, and billing units. [Broad Search reference](https://docs.octen.ai/api-reference/broad-search) · [Provider experiment](docs/OCTEN_SEARCH.md)

## Live retrieval findings to cite

| Claim | Observation and scope |
|---|---|
| An official URL can still return the wrong section | The mixed live query surfaced ClickUp's pricing URL with Enterprise-led highlights. A vendor-specific query surfaced the Business card. [Live provider trace](evidence/provider-live/trace.jsonl) |
| Narrowing the question can resolve a factual ambiguity | An unseeded query about monthly Automation Actions ranked the dedicated ClickUp help article first in all six matched calls across three search modes. [Follow-up evidence](evidence/provider-live-followup/summary.json) |
| Application-issued searches can leave evidence gaps | In the live prefetch control, the delivered Linear results lacked the $16 Business price in inspected cases. Four of 16 runs matched all six facts. The model in the plain control searched again and received the current price. [Plain control](evidence/framework-live-current/controls/plain--required--parallel--r1/trace.jsonl) · [Live analysis](docs/LIVE_RESULTS.md) |
| Provider-side fan-out has a measured cost in latency | In six matched calls per mode, Web Search had a 371 ms median client time and 24 returned rows in aggregate. Broad Search had a 1,631 ms median and 54 rows. These are request-level observations for three inputs and two repeats. [Provider results](docs/OCTEN_SEARCH.md) |

## Reference checks for the article

| Field | Verified label for November 23, 2026 | Source |
|---|---|---|
| Linear Business annual rate | $16 per user per month | [Linear pricing](https://linear.app/pricing) |
| Linear Business team limit | Unlimited | [Linear pricing](https://linear.app/pricing) |
| Linear Insights | Included | [Linear pricing](https://linear.app/pricing) |
| ClickUp Business annual rate | Displayed $17 per user per month. The crossed-out regular price was $25 | [ClickUp pricing](https://clickup.com/pricing) |
| ClickUp Business Automation Actions | 10,000 per Workspace per month | [ClickUp Help](https://help.clickup.com/hc/en-us/articles/23477062949911-Automations-feature-availability-and-limits) |
| ClickUp Business Google SSO | Included | [ClickUp pricing](https://clickup.com/pricing) |

For a publishing check, refresh the reference labels against official pages. Check each claim against the exact excerpt shown to the model, then check the source page for corroboration. Count retrieved-URL matching and vendor-domain matching separately from whether an excerpt supports a claim.

## Runtime architecture and evidence limits

Plain Python exposes the entire loop and makes the developer responsible for call IDs, message state, and dispatch. LangChain manages those transitions. LangGraph exposes them as a graph the developer can route or checkpoint. Google ADK represents calls and observations as events under a session. OpenAI Agents SDK, PydanticAI, Agno, and Microsoft Agent Framework use agent or provider loops with different ownership of typed results, limits, and state. Strands exposes executor choice. smolagents uses a `final_answer` tool in its native loop. A required native tool can therefore be the completion tool even when the model chooses to skip search. [Adapter comparison](docs/FRAMEWORK_COMPARISON.md)

The primary plain Python run issued its own two-vendor batch and made a narrower ClickUp query after it received both observations. Mastra made two later search requests. Fourteen primary runs received a model batch of two. Thirteen overlapped the searches, while the CAMEL adapter dispatched that batch serially. A retrieved URL check verified the citation path but could miss a detail removed by the shared tool's clipping, as happened with the cited canonical Linear Insights excerpt in the plain and Mastra samples. The shared adapter defines what is shown, retries, and the usage cap. [Live traces](docs/LIVE_RESULTS.md) Framework docs describe multi-agent handoffs, teams, graphs, or subagents. Those surfaces have separate implementation and test requirements. [Multi-agent inventory](FRAMEWORK_LANDSCAPE.md#multi-agent-architecture--documentation-only)

## Mocked implementation checks

The historical 144-case matrix, local timing repeat, and sufficiency fixture exercised protocol behavior with scripted model responses and synthetic retrieval. Keep these examples separate from the live evidence.

| Fixture check | Observed in MOCKED TESTS |
|---|---|
| Runtime dispatch and search batching are distinct | Every parallel agent fixture received a two-call batch. Fifteen runtimes overlapped the searches. CAMEL's dispatch was serial in the tested adapter. [Matrix](evidence/framework-mock/matrix.csv) |
| More first-pass evidence can shrink the loop | Four pairs used the same model tool protocol. The fixture stopped at two turns and two searches when the needed help-page URL was present. The comparison case used three turns and three searches. The fixture uses a known URL as a proxy for sufficiency. [Paired comparison](evidence/framework-sufficiency/matrix.csv) |
| Required search moves the decision outside the model | In the prefetch fixture, two fixed tool calls appeared before any model call. The model received the results on its first turn. [Prefetch trace](evidence/framework-mock/plain--required--parallel--r1/trace.jsonl) |

## Live results summary

All 16 runtimes completed at least one valid live run. Forty-seven of 50 live cases passed the shared schema and citation checks. PydanticAI's first run cited an English help-page path when Octen supplied an Italian path, and its repeat passed. The scorer was corrected for smolagents' native observation messages and the original trace remains available. Two separate controls failed schema checks. Use the full per-framework table with those outcomes visible.

Keep the framework comparison tied to ordinary Octen Web Search. The earlier provider-only dataset measures alternate retrieval modes independently. Wall times describe the recorded runs and include remote inference and retrieval. The study has single-agent observations for each runtime and documentation-only coverage of multi-agent capabilities. [Live framework results](docs/LIVE_RESULTS.md) · [Provider analysis](docs/OCTEN_SEARCH.md)

## November 24 research additions

- **Separate three types of concurrency.** The model can emit two calls, the framework can dispatch them together, and the provider can fan out inside one request. A live serial-batch control kept model batching enabled. It lengthened the first search batch by a median 589 ms across the 15 eligible pairs. The CAMEL trace and installed internal-tool loop explain why an async function can still run serially. [Tool execution study](docs/DEEP_DIVE.md)
- **Show the return path.** Tool results carry original IDs in most adapters. smolagents carries observations in the model conversation in a separate textual representation. The slow controls expose when each next model request begins, after the current batch completes. [Diagrams](docs/ARCHITECTURE.md) · [Wire trace metrics](evidence/framework-deep-dive/tool-execution.csv)
- **Explain error ownership.** The injected retryable error stayed inside the application wrapper. All 16 models searched again when a terminal error became an observation. Five tested configurations propagated a raised exception and 11 continued. The error manipulations were local and successful search responses came from Octen. Four terminal-error runs still failed schema validation. [Recovery experiments](docs/DEEP_DIVE.md)
- **Use ClickUp to show why query reformulation matters.** The narrow official help article distinguishes monthly Actions from active Automations. The paired replay found that follow-up evidence moved the plain trace from three to six correct fields in two repeats. For PydanticAI, it added a more precise citation with no change in value coverage. The original wire traces and isolated answer replays answer different questions. [Search strategy and quality](docs/SEARCH_STRATEGY.md)
- **Show when the abstractions pay off.** The plain loop owns scheduling, state and limits directly. The LangGraph sample resumed inside a reopened SQLite thread with no duplicate search batch. The SDK manager used two specialists to retrieve and relay vendor evidence. Both examples used the same OpenAI snapshot and live Octen tools. [State and multi-agent results](docs/DEEP_DIVE.md)
