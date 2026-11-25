"""Plain SDK reference loop. The application owns every dispatch and state transition."""

import asyncio
import json

from openai import AsyncOpenAI

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL
from searchbench.task import TOOL_SCHEMA


async def run(ctx):
    history = [{"role": "system", "content": ctx.system}, {"role": "user", "content": ctx.prompt}]

    async def invoke(call):
        try:
            args = json.loads(call.function.arguments)
            if call.function.name != "search_web":
                raise ValueError("unknown tool")
            result = await ctx.tool.async_function()(args["query"])
        except (ValueError, TypeError, KeyError):
            result = json.dumps({"error": "invalid_tool_arguments"})
        return {"role": "tool", "tool_call_id": call.id, "content": result}

    async with AsyncOpenAI(api_key=LOCAL_KEY, base_url=ctx.base_url, max_retries=0) as client:
        for _ in range(MAX_TURNS):
            completion = await client.chat.completions.create(
                model=MODEL, messages=history, tools=[TOOL_SCHEMA] if ctx.enabled else None
            )
            message = completion.choices[0].message
            calls = message.tool_calls or []
            if not calls:
                return message.content or ""
            history.append(message.model_dump(exclude_none=True))
            if ctx.parallel:
                history.extend(await asyncio.gather(*(invoke(call) for call in calls)))
            else:
                for call in calls:
                    history.append(await invoke(call))
    raise RuntimeError("plain Python turn limit reached")
