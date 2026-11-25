"""LangChain owns the tool loop and accumulated state."""

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI

from searchbench.gateway import LOCAL_KEY, MODEL


async def run(ctx):
    model = ChatOpenAI(model=MODEL, api_key=LOCAL_KEY, base_url=ctx.base_url, max_retries=0,
                       use_responses_api=False)
    agent = create_agent(model, tools=[ctx.tool.async_function()] if ctx.enabled else [],
                         system_prompt=ctx.system)
    result = await agent.ainvoke({"messages": [{"role": "user", "content": ctx.prompt}]},
                                 config={"recursion_limit": 20})
    return result["messages"][-1].text
