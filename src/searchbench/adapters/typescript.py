"""Run either TypeScript library through the same model and Octen boundaries."""

import asyncio
import json
import os
from pathlib import Path

from searchbench.gateway import LOCAL_KEY, MAX_TURNS, MODEL
from searchbench.runner import REPO
from searchbench.task import TOOL_DESCRIPTION


async def run(ctx, adapter):
    project = Path(os.environ.get("SEARCHBENCH_NODE_PROJECT", REPO / "mastra"))
    command = project / "agent.mjs"
    process = await asyncio.create_subprocess_exec(
        "node", str(command), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    config = {
        "adapter": adapter, "system": ctx.system, "prompt": ctx.prompt, "baseUrl": ctx.base_url,
        "model": MODEL, "localKey": LOCAL_KEY, "enabled": ctx.enabled, "maxTurns": MAX_TURNS,
        "toolDescription": TOOL_DESCRIPTION,
    }
    try:
        stdout, stderr = await process.communicate(json.dumps(config).encode())
    except asyncio.CancelledError:
        process.kill()
        await process.communicate()
        raise
    if process.returncode:
        raise RuntimeError(stderr.decode(errors="replace")[-2400:])
    prefix = "SEARCHBENCH_RESULT "
    for line in reversed(stdout.decode().splitlines()):
        if line.startswith(prefix):
            return json.loads(line[len(prefix):])
    raise RuntimeError("Node process did not emit a result")
