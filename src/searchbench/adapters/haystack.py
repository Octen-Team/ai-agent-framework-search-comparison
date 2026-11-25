"""Haystack Agent provides a chat-generator loop and a tool invoker."""

from haystack.components.agents import Agent
from haystack.components.generators.chat import OpenAIChatGenerator
from haystack.dataclasses import ChatMessage
from haystack.tools import Tool
from haystack.utils import Secret

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL
from searchbench.task import TOOL_SCHEMA


async def run(ctx):
    model = OpenAIChatGenerator(model=MODEL, api_key=Secret.from_token(LOCAL_KEY),
                                api_base_url=ctx.base_url, max_retries=0)
    definition = TOOL_SCHEMA["function"]
    tools = [Tool(name=definition["name"], description=definition["description"],
                  parameters=definition["parameters"], function=ctx.tool.sync_function())]
    agent = Agent(chat_generator=model, tools=tools if ctx.enabled else [], system_prompt=ctx.system,
                  max_agent_steps=MAX_TURNS, raise_on_tool_invocation_failure=False)
    result = await agent.run_async(messages=[ChatMessage.from_user(ctx.prompt)])
    return result["last_message"].text or ""
