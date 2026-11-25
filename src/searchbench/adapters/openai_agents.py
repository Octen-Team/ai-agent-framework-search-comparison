"""Agents SDK runner with native function tools and a per-run turn cap."""

from agents import Agent, OpenAIChatCompletionsModel, RunConfig, Runner, function_tool
from openai import AsyncOpenAI

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL


async def run(ctx):
    async with AsyncOpenAI(api_key=LOCAL_KEY, base_url=ctx.base_url, max_retries=0) as client:
        agent = Agent(
            name="Competitor Research",
            model=OpenAIChatCompletionsModel(model=MODEL, openai_client=client),
            instructions=ctx.system,
            tools=[function_tool(ctx.tool.async_function())] if ctx.enabled else [],
        )
        result = await Runner.run(agent, ctx.prompt, max_turns=MAX_TURNS,
                                  run_config=RunConfig(tracing_disabled=True))
        return result.final_output
