"""Strands owns its streamed model loop and supports selectable tool executors."""

from strands import Agent, tool
from strands.models.openai import OpenAIModel
from strands.tools.executors import ConcurrentToolExecutor, SequentialToolExecutor

from searchbench.gateway import LOCAL_KEY, MODEL


async def run(ctx):
    model = OpenAIModel(model_id=MODEL, client_args={
        "api_key": LOCAL_KEY, "base_url": ctx.base_url, "max_retries": 0,
    })
    agent = Agent(model=model, system_prompt=ctx.system, callback_handler=None,
                  tools=[tool(ctx.tool.async_function())] if ctx.enabled else [],
                  tool_executor=ConcurrentToolExecutor() if ctx.parallel else SequentialToolExecutor())
    return str(await agent.invoke_async(ctx.prompt))
