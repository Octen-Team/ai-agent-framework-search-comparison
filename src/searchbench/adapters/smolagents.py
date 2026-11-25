"""Hugging Face ToolCallingAgent uses a final_answer tool for completion."""

import asyncio

from smolagents import OpenAIServerModel, ToolCallingAgent, tool

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL


async def run(ctx):
    model = OpenAIServerModel(model_id=MODEL, api_base=ctx.base_url, api_key=LOCAL_KEY,
                              client_kwargs={"max_retries": 0})
    search = ctx.tool.sync_function()
    search.__doc__ += "\n\nArgs:\n    query: Targeted web query."
    agent = ToolCallingAgent(
        model=model, tools=[tool(search)] if ctx.enabled else [],
        instructions=ctx.system + " Submit the JSON object as a string to final_answer.",
        max_steps=MAX_TURNS, max_tool_threads=4 if ctx.parallel else 1,
        verbosity_level=0,
    )
    return str(await asyncio.to_thread(agent.run, ctx.prompt))
