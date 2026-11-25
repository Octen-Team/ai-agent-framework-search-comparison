"""Google ADK events and session state around a LiteLLM-backed agent."""

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL


async def run(ctx):
    sessions = InMemorySessionService()
    session = await sessions.create_session(app_name="research", user_id="benchmark")
    model = LiteLlm(model="openai/" + MODEL, api_base=ctx.base_url, api_key=LOCAL_KEY, num_retries=0)
    agent = LlmAgent(name="competitor_research", model=model, instruction=ctx.system,
                     tools=[ctx.tool.async_function()] if ctx.enabled else [])
    runner = Runner(agent=agent, app_name="research", session_service=sessions)
    message = types.Content(role="user", parts=[types.Part(text=ctx.prompt)])
    final = ""
    async for event in runner.run_async(user_id="benchmark", session_id=session.id,
                                        new_message=message, run_config=RunConfig(max_llm_calls=MAX_TURNS)):
        if event.is_final_response() and event.content:
            text = "".join(part.text or "" for part in event.content.parts or [])
            if text:
                final = text
    return final
