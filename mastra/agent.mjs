import { createOpenAI } from "@ai-sdk/openai";
import { ToolLoopAgent, stepCountIs, tool } from "ai";
import { z } from "zod";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const config = JSON.parse(input);
const authorization = "Bearer " + config.localKey;
const openai = createOpenAI({ apiKey: config.localKey, baseURL: config.baseUrl });
const model = openai.chat(config.model);
const inputSchema = z.object({ query: z.string().describe("Targeted web query") });

async function search({ query }) {
  const response = await fetch(config.baseUrl + "/benchmark-tool", {
    method: "POST",
    headers: { "content-type": "application/json", authorization },
    body: JSON.stringify({ query }),
    signal: AbortSignal.timeout(55_000),
  });
  if (response.status === 500) {
    const payload = await response.json();
    if (payload.error === "benchmark_injected_tool_exception") throw new Error(payload.error);
    return { error: "tool_bridge_error" };
  }
  if (!response.ok) return { error: "tool_bridge_error" };
  return response.json();
}

const definition = { description: config.toolDescription, inputSchema, execute: search };
let result;
if (config.adapter === "mastra") {
  const { Agent } = await import("@mastra/core/agent");
  const { createTool } = await import("@mastra/core/tools");
  const tools = config.enabled ? { search_web: createTool({ id: "search_web", ...definition }) } : {};
  const agent = new Agent({
    id: "competitor-research", name: "Competitor Research",
    instructions: config.system, model, tools,
  });
  result = await agent.generate(config.prompt, { maxSteps: config.maxTurns, maxRetries: 0 });
} else {
  const tools = config.enabled ? { search_web: tool(definition) } : {};
  const agent = new ToolLoopAgent({
    instructions: config.system, model, tools, stopWhen: stepCountIs(config.maxTurns), maxRetries: 0,
  });
  result = await agent.generate({ prompt: config.prompt });
}

process.stdout.write("\nSEARCHBENCH_RESULT " + JSON.stringify(result.text) + "\n");
