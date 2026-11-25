"""Single CrewAI agent executing a task with its native OpenAI tool path."""

from crewai import Agent, Task
from crewai.llms.providers.openai.completion import OpenAICompletion
from crewai.tools import tool

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL


async def run(ctx):
    model = OpenAICompletion(model=MODEL, api_key=LOCAL_KEY, base_url=ctx.base_url, max_retries=0)
    agent = Agent(role="SaaS competitor researcher", goal=ctx.system,
                  backstory="Research software plans from retrieved public evidence.",
                  llm=model, tools=[tool(ctx.tool.sync_function())] if ctx.enabled else [],
                  max_iter=MAX_TURNS, cache=False, allow_delegation=False, verbose=False)
    task = Task(description=ctx.prompt, expected_output="The requested JSON object.", agent=agent)
    return await agent.aexecute_task(task)
