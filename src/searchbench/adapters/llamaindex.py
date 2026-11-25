"""Use the FunctionAgent workflow to carry tools and memory between steps."""

from llama_index.core.agent.workflow import FunctionAgent
from llama_index.llms.openai import OpenAI

from searchbench.gateway import LOCAL_KEY, MAX_TURNS


async def run(ctx):
    # LlamaIndex uses the alias for metadata. The gateway pins the transmitted snapshot.
    llm = OpenAI(model="gpt-5.4-mini", api_key=LOCAL_KEY, api_base=ctx.base_url, max_retries=0)
    agent = FunctionAgent(llm=llm, system_prompt=ctx.system, streaming=False,
                          tools=[ctx.tool.async_function()] if ctx.enabled else [])
    result = await agent.run(user_msg=ctx.prompt, max_iterations=MAX_TURNS)
    return str(result)
