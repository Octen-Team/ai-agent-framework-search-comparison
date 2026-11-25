"""Explicit message state and conditional routing through LangGraph."""

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from searchbench.gateway import LOCAL_KEY, MODEL


def build_graph(ctx):
    model = ChatOpenAI(model=MODEL, api_key=LOCAL_KEY, base_url=ctx.base_url, max_retries=0,
                       use_responses_api=False)
    tools = [ctx.tool.async_function()] if ctx.enabled else []
    model_with_tools = model.bind_tools(tools) if tools else model

    async def ask(state):
        response = await model_with_tools.ainvoke([SystemMessage(content=ctx.system), *state["messages"]])
        return {"messages": [response]}

    graph = StateGraph(MessagesState)
    graph.add_node("model", ask)
    graph.add_edge(START, "model")
    if tools:
        graph.add_node("tools", ToolNode(tools))
        graph.add_conditional_edges("model", tools_condition, {"tools": "tools", END: END})
        graph.add_edge("tools", "model")
    else:
        graph.add_edge("model", END)

    return graph


async def run(ctx):
    result = await build_graph(ctx).compile().ainvoke(
        {"messages": [HumanMessage(content=ctx.prompt)]}, config={"recursion_limit": 20}
    )
    return result["messages"][-1].text
