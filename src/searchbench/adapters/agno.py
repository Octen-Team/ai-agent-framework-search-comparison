"""Agno's Agent runs the OpenAI-compatible tool loop."""

from agno.agent import Agent
from agno.models.openai import OpenAIChat

from searchbench.gateway import LOCAL_KEY, MODEL


async def run(ctx):
    model = OpenAIChat(id=MODEL, api_key=LOCAL_KEY, base_url=ctx.base_url, max_retries=0)
    agent = Agent(model=model, instructions=ctx.system, markdown=False, telemetry=False,
                  tools=[ctx.tool.async_function()] if ctx.enabled else [],
                  tool_call_limit=10)
    result = await agent.arun(ctx.prompt)
    return result.content or ""
