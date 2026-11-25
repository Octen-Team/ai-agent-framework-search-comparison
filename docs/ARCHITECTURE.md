# Agent execution architecture across 16 runtimes

Each diagram describes the adapter in this repository. In every diagram, the search node is the shared `ResearchTool`. It applies the query and call budgets and sends ordinary Web Search requests to Octen. The gateway records the actual model conversation. The shared validator checks the final report after the runtime exits. Framework-specific feature descriptions are documentation and source inspection unless marked as observed. [Adapter sources](../src/searchbench/adapters) · [Live tool traces](../evidence/framework-deep-dive/tool-execution.csv)

## Plain Python and OpenAI SDK

```mermaid
flowchart LR
  U[Task] --> H[Message list] --> M[AsyncOpenAI]
  M --> F[Parse calls] --> S[gather or serial await]
  S --> W[Octen search tool] --> I[Append tool call ID]
  I --> H
  M -->|Final text| V[Validate]
```

The developer owns the loop, validation of tool arguments, message history, scheduling and stopping. The client sends and decodes model requests. The adapter explicitly uses `asyncio.gather` in the parallel arm and awaits one call at a time in the serial arm. It returns responses in input order and attaches the original call ID. The loop is application state. Persisting or replaying it, approval, MCP and worker coordination each need an application implementation or another library. A service deployment needs request isolation and its own tracing and storage. [Adapter](../src/searchbench/adapters/plain.py) · [Function calling](https://developers.openai.com/api/docs/guides/function-calling)

## LangChain

```mermaid
flowchart LR
  U[Task] --> A[create_agent state graph]
  A --> M[ChatOpenAI] -->|Tool calls| T[Managed tool step]
  T --> W[Octen search tool] --> O[ToolMessage]
  O --> A
  M -->|Final text| V[Validate]
```

`create_agent` supplies the recurring graph and tool messages. The app registers a typed async function and passes a recursion limit. The model decides when to use it. The agent layer offers tool and model middleware, structured-output strategies and short-term memory via checkpoints. The app must configure those features and decide whether to retry or surface errors. Interrupt-based approval and MCP integration use middleware and separate adapters. LangSmith tracing or deployment sit outside this local profile. [Adapter](../src/searchbench/adapters/langchain.py) · [Agents](https://docs.langchain.com/oss/python/langchain/agents) · [Human-in-the-loop](https://docs.langchain.com/oss/python/langchain/human-in-the-loop) · [MCP](https://docs.langchain.com/oss/python/langchain/mcp)

## LangGraph

```mermaid
flowchart LR
  U[Task] --> S[MessagesState] --> M[Model node]
  M --> R[Conditional edge]
  R -->|Calls present| T[ToolNode] --> W[Octen search tool]
  W -->|ToolMessages| S
  R -->|Final text| V[Validate]
  S -. Optional checkpointer .-> C[SQLite thread]
```

The app defines state, edges and termination. `ToolNode` owns execution and call-ID association. The installed async ToolNode gathers its scheduled coroutines. Checkpointing requires a saver and stable thread ID. Native interrupts support an approval UI supplied by the developer. The live SQLite case closed and reopened its saver with completed results intact. MCP is a tool integration and is outside the graph state machine. A service can choose a production saver and run its graph behind a worker or graph server. [Adapter](../src/searchbench/adapters/langgraph.py) · [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence) · [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) · [MCP](https://docs.langchain.com/oss/python/langchain/mcp)

## OpenAI Agents SDK

```mermaid
flowchart LR
  U[Task] --> R[Runner and run items] --> M[Chat Completions model]
  M --> X[Function tool scheduler] --> W[Octen search tool]
  W -->|Function output item| R
  M -->|Final output| V[Validate]
  X -. Agent as tool .-> D[Nested specialist runner]
```

`Runner` handles repeated model turns, result items and the max-turn limit. `function_tool` adapts the async search callable. The SDK decides how to dispatch function calls in a batch. The registered tool and shared wrapper own the actual query and retry. Sessions provide message history, and human approval can interrupt and resume a run with its state. MCP transports and tracing are SDK features requiring configuration. The manager experiment used actual agent-as-tool coordination. A deployed app still needs to persist approved state securely and forward it through an authenticated API. [Adapter](../src/searchbench/adapters/openai_agents.py) · [Runner](https://openai.github.io/openai-agents-python/running_agents/) · [Approval](https://openai.github.io/openai-agents-python/human_in_the_loop/) · [MCP](https://openai.github.io/openai-agents-python/mcp/)

## PydanticAI

```mermaid
flowchart LR
  U[Task] --> A[Agent run graph] --> M[OpenAIChatModel]
  M --> T[Typed tool dispatch] --> W[Octen search tool]
  W -->|ToolReturnPart and ID| A
  M -->|Text result| V[Validate]
```

The app registers a typed callable and sets a request limit. The graph builds tool-call segments and schedules async calls in concurrent segments. The tested adapter uses an async wrapper around shared synchronous I/O. The result object exposes message history. Deferred tools support approval with application-supplied decisions. Durable execution uses a configured integration, and the MCP client attaches toolsets. A production app can add telemetry and deliberately choose a persistence or durable workflow backend. [Adapter](../src/searchbench/adapters/pydantic_ai.py) · [Tools](https://pydantic.dev/docs/ai/tools-toolsets/tools-advanced/) · [Deferred tools](https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/) · [Durability](https://pydantic.dev/docs/ai/capabilities/durable_execution/overview/) · [MCP](https://pydantic.dev/docs/ai/mcp/client/)

## CrewAI

```mermaid
flowchart LR
  U[Task and role] --> A[Agent task executor] --> M[Native OpenAI function calls]
  M --> T[Tool dispatcher] --> W[Octen search tool]
  W -->|Native tool result| A
  A -->|Task output| V[Validate]
```

The adapter runs one CrewAI task, using `aexecute_task` with a native OpenAI completion provider and a synchronous CrewAI tool function. The observed task allowed the two network searches to overlap despite that function signature. A Crew, task scheduling and Flow orchestration are distinct layers. Flows can persist state and support human input when configured. A production Crew or Flow needs deliberate role assignments, memory and deployment choices. MCP servers can supply CrewAI tool adapters. [Adapter](../src/searchbench/adapters/crewai.py) · [Agents](https://docs.crewai.com/en/concepts/agents) · [Flows](https://docs.crewai.com/en/concepts/flows) · [MCP](https://docs.crewai.com/en/mcp/overview)

## LlamaIndex

```mermaid
flowchart LR
  U[Task] --> M[FunctionAgent model step]
  M --> E[ToolCall events] --> W[Octen search tool]
  W --> C[Collect ToolCallResult events]
  C --> H[Workflow context and memory] --> M
  M -->|AgentOutput| V[Validate]
```

The adapter supplies an OpenAI model and an async callable. `FunctionAgent` sends a `ToolCall` event per requested call and collects the expected result events before continuing. The workflow owns invocation state and iteration handling. Use Workflow Context and a persistence mechanism when passing state across runs. Workflow events also expose human input patterns. MCP tools and orchestration across agents require integration configuration. Production deployment should persist the context deliberately and expose a trace or event stream. [Adapter](../src/searchbench/adapters/llamaindex.py) · [FunctionAgent](https://developers.llamaindex.ai/python/examples/agent/agent_workflow_basic/) · [Workflows](https://developers.llamaindex.ai/python/llamaagents/workflows/) · [MCP example](https://developers.llamaindex.ai/python/examples/tools/mcp/)

## Google ADK

```mermaid
flowchart LR
  U[User content] --> R[Runner with session] --> M[LiteLLM to OpenAI]
  M --> T[Function call batch] --> W[Octen search tool]
  W -->|Function response events| R
  R -->|Final event| V[Validate]
```

The Runner and session service hold events. The tool flow's batch executor coordinates function responses, with conversion between OpenAI's message format and ADK events through LiteLLM. The adapter registers an async function and caps LLM calls. It creates an in-memory session per run. Choosing a persistent session service, enabling resumability, implementing confirmation UI and connecting MCP tools are separate integrations. Observe and persist events at the service boundary for deployments. [Adapter](../src/searchbench/adapters/google_adk.py) · [Sessions](https://adk.dev/sessions/session/) · [Resumability](https://adk.dev/runtime/resume/) · [Confirmation](https://adk.dev/tools-custom/confirmation/) · [MCP](https://adk.dev/tools-custom/mcp-tools/)

## Microsoft Agent Framework

```mermaid
flowchart LR
  U[Task] --> A[Chat client as agent] --> M[OpenAI completions]
  M --> D[Function invocation loop] --> W[Octen search tool]
  W -->|Call ID and result| D
  D --> M
  M -->|Agent response| V[Validate]
```

The OpenAI client supplies the chat/tool loop. The installed function invocation dispatch branches on `allow_concurrent_invocation` and gathers tasks when enabled. Application code registers the tool and configures turn limits. Agent sessions, middleware and function approval are separate controls. Workflow checkpoints are the persistence mechanism for workflow execution and should be distinguished from single-agent message history. Deployment needs a storage and telemetry strategy. [Adapter](../src/searchbench/adapters/microsoft.py) · [Function tools and approval](https://learn.microsoft.com/en-us/agent-framework/agents/tools/function-tools) · [Workflow checkpoints](https://learn.microsoft.com/en-us/agent-framework/workflows/checkpoints) · [MCP](https://learn.microsoft.com/en-us/agent-framework/agents/tools/local-mcp-tools)

## Haystack

```mermaid
flowchart LR
  U[ChatMessage] --> A[Agent state] --> M[OpenAIChatGenerator]
  M --> T[Agent tool invoker] --> W[Octen search tool]
  W -->|Tool result message| A
  A -->|Exit condition or limit| V[Validate]
```

The Agent composes a chat generator and tool invoker, maintains messages and optional typed state, and exposes tool-concurrency, max-step and error-propagation settings. Our synchronous `Tool` overlapped in the async agent path. Developers add checkpointing or longer-lived state through an application and its stores and can attach hooks for customized policies and telemetry. MCPToolset provides an integration. Running as a component in an application or Haystack pipeline makes ownership of lifecycle and evidence shaping explicit. [Adapter](../src/searchbench/adapters/haystack.py) · [Agent](https://docs.haystack.deepset.ai/docs/agent) · [Hooks](https://docs.haystack.deepset.ai/docs/hooks) · [MCP](https://docs.haystack.deepset.ai/docs/mcptoolset)

## smolagents

```mermaid
flowchart LR
  U[Task] --> A[ToolCallingAgent memory] --> M[OpenAIServerModel]
  M --> T[Tool thread pool] --> W[Octen search tool]
  W -->|Observation block| A
  M -->|final_answer| V[Validate]
```

The adapter selects `ToolCallingAgent` and configures `max_tool_threads` and `max_steps`. Its synchronous registered tools are dispatched in a thread pool when the batch allows it. The next model request carries a native observation block and a textual tool-call representation. It does not use ordinary tool-role call-ID fields in this path. `final_answer` ends the run. Native memory and managed agents are different from a durable resume contract. The developer is responsible for persistence and approval in this example. MCP tools are available through tool collections. [Adapter](../src/searchbench/adapters/smolagents.py) · [Agents](https://huggingface.co/docs/smolagents/en/reference/agents) · [Tools](https://huggingface.co/docs/smolagents/en/reference/tools)

## Strands Agents

```mermaid
flowchart LR
  U[Task] --> A[Agent messages] --> M[OpenAI streaming adapter]
  M --> T[Concurrent or sequential executor] --> W[Octen search tool]
  W -->|Tool result blocks| A
  A -->|Final text| V[Validate]
```

The adapter selects a framework executor and provides an async tool. ConcurrentToolExecutor schedules asyncio tasks and gathers results. SequentialToolExecutor controls execution independently of whether the model can return a batch. Interrupt hooks, session managers and MCP clients are SDK surfaces. An application chooses storage, interruption policy, deployment and tracing configuration. The study observes wire events and does not compare native streaming latency because the common gateway reframes a complete upstream response. [Adapter](../src/searchbench/adapters/strands.py) · [Executors](https://strandsagents.com/docs/user-guide/sdk/tools/executors/) · [Sessions](https://strandsagents.com/docs/user-guide/sdk/agents/session-management/) · [Interrupts](https://strandsagents.com/docs/user-guide/sdk/interrupts/) · [Tools](https://strandsagents.com/docs/user-guide/sdk/tools/)

## Agno

```mermaid
flowchart LR
  U[Task] --> A[Agent async run] --> M[OpenAIChat]
  M --> F[FunctionCall batch] --> W[Octen search tool]
  W -->|Run events and result messages| A
  A -->|RunOutput| V[Validate]
```

Agno registers the typed async tool, emits run events and connects results to function calls. The adapter configures the tool-call limit. A configured database holds sessions and approvals can pause a tool for confirmation. Teams and MCP tools are additional abstractions. AgentOS can expose managed routes, and the developer owns secrets, storage and use of tracing. [Adapter](../src/searchbench/adapters/agno.py) · [Run API](https://docs.agno.com/agents/running-agents) · [Confirmation](https://docs.agno.com/hitl/user-confirmation) · [MCP tool example](https://docs.agno.com/examples/agents/human-in-the-loop/confirmation-required-mcp-toolkit)

## CAMEL-AI

```mermaid
flowchart LR
  U[Task] --> A[ChatAgent astep and memory] --> M[OpenAI backend]
  M --> T[For each internal tool call]
  T --> W[Await Octen search tool]
  W -->|Append call record| T
  T -->|Batch finished| A
  M -->|Final response| V[Validate]
```

The installed `ChatAgent.astep` path iterates `internal_tool_requests` and awaits `_aexecute_tool` inside the loop. The second call starts only after the first returns, even with an async function. The adapter uses that internal-tool path. A manually coordinated external tool path or a Workforce composition changes execution ownership and needs its own test. ChatAgent memory and pause events are available. Durable resume and an operator approval policy need a persistence and interaction design for the application. MCPToolkit and Workforce are separate integration points. [Adapter](../src/searchbench/adapters/camel.py) · [ChatAgent](https://docs.camel-ai.org/reference/camel.agents.chat_agent) · [Official ChatAgent implementation](https://github.com/camel-ai/camel/blob/master/camel/agents/chat_agent.py) · [Workforce](https://docs.camel-ai.org/key_modules/workforce)

## Mastra

```mermaid
flowchart LR
  U[Task] --> A[Agent.generate steps] --> M[OpenAI chat provider]
  M --> T[Zod tool batch] --> B[Loopback tool bridge]
  B --> W[Octen search tool] -->|JSON result for call| A
  A -->|Result text| V[Validate]
```

Mastra owns generation steps, tool registration, and result histories. The observed search functions are async and cross a shared loopback bridge. The app sets stop limits and owns transport controls. Mastra offers stateful workflows with suspend/resume, agent approval, storage, and observability facilities, which need their own configuration. MCP is available through its connections integration. The loopback bridge here is a research instrument and would be replaced by a direct app integration for deployment. [Adapter](../mastra/agent.mjs) · [Agents](https://mastra.ai/docs/agents/overview) · [Workflows](https://mastra.ai/docs/workflows/overview) · [Approval](https://mastra.ai/docs/agents/human-in-the-loop) · [MCP](https://mastra.ai/docs/connections/mcp)

## Vercel AI SDK

```mermaid
flowchart LR
  U[Task] --> A[ToolLoopAgent] --> M[OpenAI chat provider]
  M --> T[Execute tool calls and collect steps] --> B[Loopback tool bridge]
  B --> W[Octen search tool] -->|Tool result with call ID| A
  A -->|Stop condition| V[Validate]
```

ToolLoopAgent owns repeat steps and supplies result events. The developer chooses tools, prompt, stop condition and how to persist messages. Tool approval is part of the tool API. Durable service execution requires integration with a workflow or storage layer. The SDK provides MCP clients and telemetry hooks. As with Mastra, the loopback bridge is a study design. [Adapter](../mastra/agent.mjs) · [Building agents](https://ai-sdk.dev/docs/agents/building-agents) · [Tool calling and approval](https://ai-sdk.dev/docs/ai-sdk-core/tools-and-tool-calling) · [MCP](https://ai-sdk.dev/docs/ai-sdk-core/mcp-tools)

## Deployment implications across runtimes

Use a stable run identity, persist conversation and checkpoints according to the native abstraction, and keep tools idempotent across resume where possible. A resumed workflow and an inferred retry have different identities and billing consequences. MCP can change how a tool is supplied and transported. Tool-level approvals and authenticated MCP connections each need a configured policy and a service integration. The benchmark used a local function in all 16 adapters, so the MCP routes, deployment features and most approval mechanisms above have documentation evidence. [Multi-agent inventory](../FRAMEWORK_LANDSCAPE.md#multi-agent-architecture--documentation-only) · [Persistence and manager experiments](DEEP_DIVE.md)
