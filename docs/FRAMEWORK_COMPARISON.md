# How the frameworks carry search

All 16 adapters completed a validated live run. The live data shows model-generated calls, Octen results, final reports, and validation failures. The table describes the ownership of tool invocation and state in each implementation. The historical **MOCKED TESTS** are below the live findings. [Per-framework measurements](LIVE_RESULTS.md)

## Responsibilities in the implemented adapters

| Runtime | Task, dispatch, and completion | State, limits, and observability | Lines | Mocked batch overlapped |
|---|---|---|---:|:---:|
| Plain Python | App sends the system and user messages, parses native calls, and appends results under the original call IDs. A text reply ends the loop. | App owns history, task scheduling, malformed arguments, and turn cap. | 33 | Yes |
| LangChain | `create_agent` takes the system prompt and typed search function. Its managed graph loops until the model stops calling tools. | Graph owns message state and tool messages. The adapter supplies a recursion cap. Middleware and tracing are extension points. | 12 | Yes |
| LangGraph | Explicit model node and `tools_condition` edge reach a `ToolNode` and return to the model. | `MessagesState` appends responses. The caller owns routing and can add checkpointing. ToolNode handles calls and observation messages. | 27 | Yes |
| OpenAI Agents SDK | `function_tool` and `Runner.run` handle tool registration, execution, and final output. | Runner owns turn state and has a max-turn setting. Optional SDK tracing is disabled in these runs. | 15 | Yes |
| Pydantic AI | `Agent` infers the search input schema from the function and runs it asynchronously when requested. | Agent owns message and result state. `UsageLimits` bounds requests. The example uses common JSON validation instead of native structured output. | 13 | Yes |
| CrewAI | One agent runs one task with the OpenAI completion provider and a native tool. It returns the task output. | Agent executor carries tool observations and bounds iterations. Tool caching and delegation are disabled. | 13 | Yes |
| LlamaIndex | `FunctionAgent` runs a workflow. It accepts a typed callable and returns an agent output. | The workflow manages context, memory, and iterations. The OpenAI wrapper uses the alias for metadata and the gateway sends the snapshot. | 10 | Yes |
| Google ADK | `LlmAgent` registers the function, LiteLLM calls the model, and Runner yields function and final-response events. | An in-memory session stores events. `RunConfig` bounds LLM calls. | 24 | Yes |
| Microsoft Agent Framework | A provider client exposes `as_agent`. The decorated tool is invoked by the client's function loop. | The loop correlates results and applies an iteration cap. Sessions and function middleware can add persistence and telemetry. | 15 | Yes |
| Haystack | Agent invokes an OpenAI chat generator and a `Tool` built from the common schema. | Agent state carries messages. The adapter caps steps and configures tool failure feedback. | 18 | Yes |
| smolagents | `ToolCallingAgent` dispatches search and ends through the native `final_answer` tool. | The runtime keeps step memory. Tool workers and steps are bounded. The final-answer call is separate from search. | 16 | Yes |
| Strands Agents | OpenAI event stream and decorated search tool enter the Strands agent loop. | The adapter selects a concurrent or sequential executor. Hooks and session integration are available. | 13 | Yes |
| Agno | `Agent.arun` wires typed search into the OpenAI model's run loop. | In-memory run state holds tool results. The adapter sets a tool-call limit and disables telemetry. | 11 | Yes |
| CAMEL-AI | `ChatAgent.astep` registers a `FunctionTool` and returns a final assistant message. | CAMEL owns memory and limits tool iterations. The two calls in one reply ran sequentially in this configuration. | 13 | No |
| Mastra | `Agent.generate` wraps a Zod-described tool and returns text. | Its step loop carries observations and uses a max-step setting. A local bridge invokes the Python search boundary. | Shared | Yes |
| Vercel AI SDK | `ToolLoopAgent.generate` uses a Zod tool and `stepCountIs` to manage the loop. | Its generation steps expose the tool calls and results. It uses the same bridge as Mastra. | Shared | Yes |

Line counts describe the original benchmark adapter snapshot and exclude blank lines and Python comment lines. They cover each Python adapter and include imports and docstrings. Mastra and Vercel share 39 lines in the Node driver and 33 lines in the Python subprocess bridge. The shared prompt, search client, scoring, gateway, and runner are outside these counts. See the [official framework inventory](../FRAMEWORK_LANDSCAPE.md).

## Live observations

- Plain Python owned call-ID matching and dispatched two model-requested searches together, then sent a third when the actual model asked for more ClickUp evidence.
- LangChain and Microsoft Agent Framework received their first two queries in separate replies. Their primary runs measured serial model decisions. LangGraph and most other runtimes received a batch and overlapped retrieval. CAMEL received a batch and dispatched it serially.
- smolagents put tool evidence in native `Observation` text and completed through `final_answer`. This required an observation-aware citation audit. Native tool messages in most other runtimes carried evidence under a tool role.
- PydanticAI returned a schema-valid answer with a rewritten help URL on its first attempt. The independent repeat passed. The same shared validator also caught a LlamaIndex normalization error and smolagents numeric values in separate control cases.
- In the prefetch control, the application guaranteed that two searches occurred and passed their excerpts in the input. The model could still issue its own queries. Thirteen runs finished using only prefetch, and the control produced frequent Linear price mismatches when relevant price evidence was absent from the delivered excerpts.

The live traces establish message flow, dispatch timing, and output behavior for the tested adapter configurations. The multi-agent and persistence surfaces remain documentation-only. [Complete live table](LIVE_RESULTS.md) · [Multi-agent inventory](../FRAMEWORK_LANDSCAPE.md#multi-agent-architecture--documentation-only)

## MOCKED TESTS

- **Model-led loop.** Every runtime dispatched two independent searches from one model reply, returned the results, dispatched a narrower third search, and reached a schema-valid final report. Each run had three model requests and three searches. The fixture prescribed the queries and final text. [Full matrix](../evidence/framework-mock/matrix.csv)
- **Batching and overlap.** Model responses requested two tools together in all 16 parallel cases. The search intervals overlapped in 15 cases. CAMEL's requests reached the shared executor serially. The serial configuration yielded zero overlap throughout. LangChain's managed agent and the explicit LangGraph implementation both overlapped calls. [CAMEL trace](../evidence/framework-mock/camel--agent--parallel--r1/trace.jsonl) · [LangGraph trace](../evidence/framework-mock/langgraph--agent--parallel--r1/trace.jsonl)
- **Developer-required search.** Two fixed queries completed before the first model request. The task supplied their results inline. There were two search dispatches and one model turn in each fixture run. [Plain prefetch trace](../evidence/framework-mock/plain--required--parallel--r1/trace.jsonl)
- **Follow-up trigger.** A separate paired test gave four runtimes an initial result with the missing automation help-page URL. A scripted response rule saw the URL in returned tool messages and stopped at two searches and two model requests. The matched cases without the help page needed three of each. [Sufficiency matrix](../evidence/framework-sufficiency/matrix.csv)
- **Recovery.** All recovery runs saw one injected 503 and one retry. The tool wrapper recovered before returning to the model. In the terminal case, the tool returned an error and the scripted answer marked the automation field unknown. These runs distinguish wrapper retry from model behavior after an error. [Retry trace](../evidence/framework-mock/plain--recover--parallel--r1/trace.jsonl) · [Terminal error trace](../evidence/framework-mock/plain--permanent--parallel--r1/trace.jsonl)
- **Evidence and limits.** Missing evidence produced an unknown field. Conflicting fixture sources produced a null value and two citations. Stress cases submitted nine requests while the wrapper allowed six to reach its provider. The no-search runs returned six unknowns with zero tool dispatches. [Missing result](../evidence/framework-mock/plain--missing--parallel--r1/report.json) · [Conflict result](../evidence/framework-mock/plain--conflict--parallel--r1/report.json) · [Tool cap trace](../evidence/framework-mock/plain--tool-limit--parallel--r1/trace.jsonl)

All primary agent fixtures had six verified fields and six retrieved citations because the scripted answers followed the dated reference. This establishes protocol flow and schema validity. The mocked results have no human entailment score. The live comparison above reports observed behavior and separately checks dated reference values.

## MOCKED TESTS · local timing, usage, and debugging

The main matrix ran at up to five workers for functional coverage. A second 32-case matrix ran at a single worker, repeating the four core scenarios across plain Python, LangGraph, Pydantic AI, and Vercel. The table shows median local end-to-end wall time in milliseconds for the two agent cases. It includes process-local imports and loopback overhead. Each cell has two samples.

| Adapter | Parallel | Sequential |
|---|---:|---:|
| Plain Python | 516 | 499 |
| LangGraph | 1,044 | 1,004 |
| Pydantic AI | 884 | 950 |
| Vercel AI SDK | 508 | 500 |

Observed search overlap is a more direct measure of tool dispatch in this fixture. For timing work with a live model, use more repeats and report dispersion. Serving a locally scripted response has very different latency from remote inference. [Single-worker matrix](../evidence/framework-timing/matrix.csv)

The three-turn mock reports show 360 input and 90 output tokens from the fixture. Trace events preserve client streaming preference and gateway responses. The gateway adapts SSE consumers from a nonstreaming upstream completion so model latency and token usage can be accounted centrally. This design measures complete response arrival and tool execution. It has no measurement of time to first upstream token.

The shared trace was used to debug issues outside the framework code. LlamaIndex's local metadata catalog accepted the model alias, so its adapter now uses the alias while the gateway pins the snapshot. CAMEL imports required MCP 1.30.0 with the selected release. The initial full run also exposed a null tool-list assumption and a dropped loopback connection during a burst. Both were repaired and the full matrix rerun. [Initial failure traces](../evidence/regressions-first)

Native multi-agent coordination and persistent state were researched as potential extensions. Each is documentation-only here. [Multi-agent inventory](../FRAMEWORK_LANDSCAPE.md#multi-agent-architecture--documentation-only)

## November 24 tool execution follow-up

The 64-case study exposed the distinction between model batching and actual scheduling. Keeping model batching on while serializing tool execution increased the median first-batch span by 589 ms across 15 matched pairs. CAMEL's tested async entrypoint already awaited calls serially. CrewAI, Haystack and smolagents overlapped synchronous registered tools. Most adapters delivered original call IDs in tool-role messages, and smolagents delivered textual observations. [Per-runtime execution table](DEEP_DIVE.md) · [Architecture diagrams](ARCHITECTURE.md)

The shared wrapper recovered every locally injected transient error in both dispatch arms. A terminal error returned as a tool value led all 16 models to search ClickUp again. When the callable raised, five configurations propagated the exception and 11 continued. These paths affect production error boundaries independently of model or provider quality. [Failure traces](../evidence/framework-deep-dive/tool-execution.csv)

The LangGraph checkpoint and SDK manager experiments show concrete ownership differences. LangGraph let the app restart a graph from previously stored tool messages. The SDK let a manager invoke and collect evidence from specialist agents through native agent-as-tool calls. Plain Python exposes sufficient control for the original single loop. Checkpoints, orchestration, approval and trace integration can justify added abstractions when the service needs those features. [Live workflow examples](DEEP_DIVE.md)
