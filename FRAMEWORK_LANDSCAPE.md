# Framework landscape

Inventory checked 2026-11-23. Versions below are the direct package releases chosen for the isolated benchmark environments. A published release and accessible documentation establish a current implementation surface. Exact installed dependency versions and run outcomes are recorded with the evidence. All 16 included runtimes subsequently completed a validated live run in the single-agent comparison. [Live results](docs/LIVE_RESULTS.md)


## Article coverage and adapter IDs

The study includes a plain Python baseline and 15 framework adapters. Eleven frameworks are featured in the article and four remain available as additional implementations.

| Scope | Framework | CLI adapter |
|---|---|---|
| Baseline | Plain Python + OpenAI SDK | `plain` |
| Article | LangChain | `langchain` |
| Article | LangGraph | `langgraph` |
| Article | OpenAI Agents SDK | `openai-agents` |
| Article | CrewAI | `crewai` |
| Article | Pydantic AI | `pydantic-ai` |
| Article | CAMEL-AI | `camel` |
| Article | Google ADK | `google-adk` |
| Article | Microsoft Agent Framework | `microsoft` |
| Article | LlamaIndex | `llamaindex` |
| Article | Strands Agents | `strands` |
| Article | Mastra | `mastra` |
| Additional | Haystack | `haystack` |
| Additional | smolagents | `smolagents` |
| Additional | Agno | `agno` |
| Additional | Vercel AI SDK | `vercel` |

## Runtime capabilities

| Framework and decision | Execution and tool registration | Result, state, concurrency, and recovery |
|---|---|---|
| Plain Python + OpenAI SDK · include as baseline | Chat Completions function schema. The model emits named calls and the application dispatches them. | App owns message history, call IDs, thread-pool dispatch, turns, and error feedback. [Function calling](https://developers.openai.com/api/docs/guides/function-calling) |
| LangChain 1.5.2 · include | `create_agent` registers a typed Python function and runs a managed tool loop on LangGraph. | Tool messages join the graph message state. Middleware controls guardrails, retries, and permissions. The ToolNode path supports parallel execution. [Agents](https://docs.langchain.com/oss/python/langchain/agents) |
| LangGraph 1.2.24 · include | `StateGraph`, a model node, `ToolNode`, and conditional edges make the tool cycle explicit. | ToolNode correlates results and executes concurrent calls. Developers choose checkpoints, retry policy, recursion bounds, and routing. [Overview](https://docs.langchain.com/oss/python/langgraph/overview) · [ToolNode](https://reference.langchain.com/python/langgraph.prebuilt/tool_node/ToolNode) |
| OpenAI Agents SDK 0.25.0 · include | `Agent`, `function_tool`, and `Runner` manage invocation and continuation. Select the Chat Completions model adapter for this experiment. | Runner owns run items and max turns. Sessions and tracing are optional. Async tool dispatch and error formatting are available. [Running agents](https://openai.github.io/openai-agents-python/running_agents/) · [Models](https://openai.github.io/openai-agents-python/models/) |
| Pydantic AI 2.71.0 · include | `Agent` registers typed tools. OpenAIChatModel connects to the common model endpoint. | The run owns message history and usage. UsageLimits bound requests and tool calls. Tools can run concurrently and raise ModelRetry for correction. [OpenAI models](https://pydantic.dev/docs/ai/models/openai/) · [Tools](https://ai.pydantic.dev/tools/) |
| CrewAI 1.15.44 · include | Run one role with native tools. CrewAI can use a separate function-calling model or a parser-based tool loop, depending on configuration and version. | Agent iterations and framework observations are distinct from crew task orchestration. Crew-level async tasks do not establish within-turn tool parallelism. [Agents](https://docs.crewai.com/en/concepts/agents) · [Tools](https://docs.crewai.com/en/concepts/tools) |
| LlamaIndex 0.14.26 · include | `FunctionAgent` runs a workflow around tool-calling chat. Its tools may wrap typed Python functions. | Workflow context carries memory and tool events. Tool selection and dispatch are visible as events. Bound iterations and retain the event stream for debugging. [FunctionAgent workflow](https://developers.llamaindex.ai/python/examples/agent/agent_workflow_basic/) |
| Google ADK 2.15.0 · include | A model-backed `LlmAgent` registers functions. LiteLLM connects it to OpenAI. Runner dispatches model and tool events. | Session services handle history and state. Function results return as events. Parallel workflow agents and multiple function calls are different execution surfaces. [LiteLLM](https://adk.dev/agents/models/litellm/) · [Sessions](https://adk.dev/sessions/) |
| Microsoft Agent Framework · include core 1.26.0 / OpenAI provider 1.18.2 | Create an agent using the OpenAI Chat Completions client and pass an annotated function tool. | Agent sessions and middleware support state and instrumentation. Framework function invocation options govern concurrent calls and continuation. [Overview](https://learn.microsoft.com/en-us/agent-framework/overview/) · [Python changes](https://learn.microsoft.com/en-us/agent-framework/support/upgrade/python-2026-significant-changes) |
| Haystack 3.5.0 · include | `Agent` wraps a tool-capable chat generator and Haystack Tool. | Agent messages and optional state schema hold results. Exit conditions, step limits, failure feedback, and tool concurrency are configurable. [Agent](https://docs.haystack.deepset.ai/docs/agent) |
| smolagents 1.26.0 · include ToolCallingAgent | Decorated Tool plus `OpenAIServerModel` use a message-based tool loop. | Step memory stores actions and observations. `max_steps` bounds the loop and tool workers govern concurrency. The separate CodeAgent executes code and is outside this experiment. [Agents](https://huggingface.co/docs/smolagents/en/reference/agents) |
| Strands Agents 1.66.0 · include | Typed `@tool` registers a function. The OpenAI model streams into the Strands event loop. | The agent owns messages, session extension points, hooks, and tool result correlation. Sequential and concurrent tool executors are selectable. [OpenAI](https://strandsagents.com/docs/user-guide/sdk/model-providers/openai/) · [Executors](https://strandsagents.com/docs/user-guide/sdk/tools/executors/) |
| Agno 3.2.1 · include | `Agent` with `OpenAIChat` invokes its registered function tool on model requests. | Agent run output exposes response content and tool execution. Session persistence is optional. Use async run and the tool-call limit when appropriate. [Running agents](https://docs.agno.com/agents/running-agents) · [Tool call limit](https://docs.agno.com/tools/tool-call-limit) |
| CAMEL-AI 0.2.90 · include | `ChatAgent` registers a `FunctionTool` and uses the OpenAI-compatible backend. | The agent records messages and tool executions. Async and single-iteration settings influence dispatch and continuation. [ChatAgent](https://docs.camel-ai.org/reference/camel.agents.chat_agent) |
| Mastra 1.85.0 · include in TypeScript | `Agent.generate` registers a `createTool` tool with a schema and a controlled OpenAI provider. | Steps and tool results are available on the run. A step cap bounds the loop. Memory storage is optional. [Agents](https://mastra.ai/docs/agents/overview) |
| Vercel AI SDK 7.0.181 · include in TypeScript | `ToolLoopAgent` takes a language model, instructions, tools, and `stopWhen`. | The agent carries messages across generation steps, executes tools, and exposes step results. [Agents](https://ai-sdk.dev/docs/agents/overview) |
| AutoGen · investigate, exclude from primary matrix | Existing AssistantAgent and multi-agent runtimes support model tool use. Microsoft points new users toward Agent Framework. | Treat it as a migration source. The upstream README limits development to bug fixes, security patches, and documentation improvements in maintenance mode. [AutoGen repository](https://github.com/microsoft/autogen) · [Migration](https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-autogen/) |
| Semantic Kernel · investigate, exclude from primary matrix | Plugins and function invocation continue to matter for installed applications. Microsoft calls Agent Framework the direct successor and provides a separate agent migration path. | Keep existing SDK usage distinct from the recommendation for new Microsoft agent workloads. An exclusion here is a scope decision. [Successor guidance](https://learn.microsoft.com/en-us/agent-framework/overview/) · [Semantic Kernel repository](https://github.com/microsoft/semantic-kernel) · [Migration](https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-semantic-kernel/) |
| DSPy 3.5.0 · research, exclude from the common protocol | ReAct uses LM predictions to choose named tools and a separate output prediction. | Useful for comparing optimization and ReAct programs. It would require a separate scripted protocol and measurement for prediction and extraction steps. [ReAct](https://dspy.ai/3.0.2/api/modules/ReAct/) · [Tools](https://dspy.ai/current/diving-deeper/tools/) |
| Apache Burr · research, exclude from the common protocol | Developer-defined state machine and action routing can host search or a separate tool loop. | Useful for fixed workflow controls. The benchmark already covers developer-owned routing with plain Python and LangGraph. [Burr](https://burr.apache.org/) |
| OpenAI Swarm · exclude as predecessor | Educational orchestration API superseded in upstream guidance by the OpenAI Agents SDK. | Existing Swarm projects can read the examples for historical context. [Swarm repository](https://github.com/openai/swarm) |

All included implementations use the same Octen callable. The framework owns how it hands the query and tool result across turns. The provider owns retrieval, result ordering, snippets, and any provider-generated sub-queries. Provider transport limits and backoff are implemented once in the shared wrapper.

## Multi-agent architecture · documentation only

The current comparison uses one research agent per runtime. Multi-agent behavior, persistent state, and live recovery have separate test requirements. The following describes the published integration surfaces for coordinating researchers and reviewers. See the [live status table](docs/LIVE_RESULTS.md) for the current experimental evidence.

| Runtime | Multi-agent model and implication for search |
|---|---|
| Plain Python | The app must define roles, orchestration, state, and limits. Independent vendor agents could run as separate SDK loops with a shared search budget. [Function calling](https://developers.openai.com/api/docs/guides/function-calling) |
| LangChain | Tool-based subagents, handoffs, and routing let the application decide which agent receives search tools and which context a parent sees. [Multi-agent](https://docs.langchain.com/oss/python/langchain/multi-agent) |
| LangGraph | Put agent or research loops in subgraphs and define the parent state and routing explicitly. [Subgraphs](https://docs.langchain.com/oss/python/langgraph/use-subgraphs) |
| OpenAI Agents SDK | Handoffs transfer control to another agent. Agents as tools support centralized delegation while the parent remains responsible for the answer. [Handoffs](https://openai.github.io/openai-agents-python/handoffs/) · [Agents](https://openai.github.io/openai-agents-python/agents/) |
| PydanticAI | Delegate through tools or use application-controlled handoff. Typed dependencies can carry the shared provider and policies across agent calls. [Multi-agent applications](https://pydantic.dev/docs/ai/guides/multi-agent-applications/) |
| CrewAI | A crew defines agents, tasks, and process. The application assigns retrieval permissions to roles and chooses how research output reaches the reviewer. [Crews](https://docs.crewai.com/en/concepts/crews) |
| LlamaIndex | AgentWorkflow uses coordinated agents, workflow state, and handoff declarations. Search could be provided to particular participants. [Multi-agent workflow](https://developers.llamaindex.ai/python/examples/agent/agent_workflow_multi/) |
| Google ADK | Agents can collaborate inside workflows. The application defines relationships and state boundaries for search and review. [Collaborative workflows](https://adk.dev/workflows/collaboration/) |
| Microsoft Agent Framework | Workflow orchestrations offer patterns such as sequential, concurrent, and handoff coordination. Separate sessions and workflow state govern evidence propagation. [Orchestrations](https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/) |
| Haystack | Agents can form multi-agent systems through delegation and component composition. Each search-capable component needs its own invocation contract. [Multi-agent systems](https://docs.haystack.deepset.ai/docs/3.3/multi-agent-systems) |
| smolagents | Managed agents can be delegated tasks by a parent agent. Scope available tools explicitly when assigning retrieval or synthesis. [Multi-agent example](https://huggingface.co/docs/smolagents/en/examples/multiagents) |
| Strands Agents | Agents as tools, swarms, and graphs provide different ownership for delegation and routing. [Multi-agent patterns](https://strandsagents.com/docs/user-guide/sdk/multi-agent/multi-agent-patterns/) |
| Agno | Teams let agents collaborate under a team mode and assigned roles. The agent or team needs a design for sharing source evidence. [Teams](https://docs.agno.com/teams/overview) |
| CAMEL-AI | Workforce coordinates multiple agents or workers on subtasks. The developer still specifies search tools and assembles evidence. [Workforce](https://docs.camel-ai.org/key_modules/workforce) |
| Mastra | Agent networks allow a routing agent to choose registered agents, workflows, and tools. Tool ownership determines which worker can invoke search. [Agent networks](https://mastra.ai/docs/agents/networks) |
| Vercel AI SDK | Build orchestration with workflow patterns and tool calls to subagents. The developer owns the coordination and state design. [Workflow patterns](https://ai-sdk.dev/docs/agents/workflows) |

## Architecture deep dive

The November 24 follow-up traces native execution, tool correlation, synchronization and error propagation in all 16 adapters. Each runtime has a diagram and a source-linked capability description. Durability and multi-agent coordination have focused live examples in LangGraph and the OpenAI Agents SDK. The broader MCP, deployment, resumption and human approval inventory is documentation evidence. The AutoGen and Semantic Kernel entries above retain their Microsoft migration context. [Architecture diagrams](docs/ARCHITECTURE.md) · [Live tool study](docs/DEEP_DIVE.md)
