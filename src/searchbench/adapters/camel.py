"""CAMEL ChatAgent maintains its own memory and native function results."""

from camel.agents import ChatAgent
from camel.models import OpenAIModel
from camel.toolkits import FunctionTool

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL


async def run(ctx):
    model = OpenAIModel(model_type=MODEL, api_key=LOCAL_KEY, url=ctx.base_url,
                        max_retries=0, model_config_dict={})
    agent = ChatAgent(system_message=ctx.system, model=model,
                      tools=[FunctionTool(ctx.tool.async_function())] if ctx.enabled else [],
                      max_iteration=MAX_TURNS, retry_attempts=1)
    response = await agent.astep(ctx.prompt)
    return response.msg.content if response.msgs else ""
