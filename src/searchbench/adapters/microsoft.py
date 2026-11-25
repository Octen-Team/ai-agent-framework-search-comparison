"""Microsoft Agent Framework wraps a provider client as an agent."""

from agent_framework import tool
from agent_framework_openai import OpenAIChatCompletionClient
from openai import AsyncOpenAI

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL


async def run(ctx):
    async with AsyncOpenAI(api_key=LOCAL_KEY, base_url=ctx.base_url, max_retries=0) as model_client:
        client = OpenAIChatCompletionClient(
            model=MODEL, async_client=model_client,
            function_invocation_configuration={"max_iterations": MAX_TURNS},
        )
        agent = client.as_agent(name="research", instructions=ctx.system,
                                tools=[tool(ctx.tool.async_function())] if ctx.enabled else [])
        result = await agent.run(ctx.prompt)
        return result.text
