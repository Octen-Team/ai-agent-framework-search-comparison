"""Pydantic AI owns typed tool dispatch, message history, and usage limits."""

from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL


async def run(ctx):
    provider = OpenAIProvider(base_url=ctx.base_url, api_key=LOCAL_KEY)
    model = OpenAIChatModel(MODEL, provider=provider)
    agent = Agent(model, instructions=ctx.system,
                  tools=[ctx.tool.async_function()] if ctx.enabled else [])
    result = await agent.run(ctx.prompt, usage_limits=UsageLimits(request_limit=MAX_TURNS))
    return result.output
