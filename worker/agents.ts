// Public, stateless tools. Only the static asset binding crosses this boundary.
import { createMcpHandler, McpServer, originValidationResponse } from "@modelcontextprotocol/server";
import * as z from "zod/v4";
import { searchIndex, type Assets } from "./index.ts";

const site = "https://kestrel-autonomy.com";
const version = "1.0.0";
const maxBytes = 16 * 1024;
const description = "Explore Kestrel Autonomy's public drone simulator guide, aircraft and recorded navigation benchmarks.";
const noArgs = z.strictObject({});
const markdown = z.object({ source: z.url(), markdown: z.string() });
const tools = [
  {
    name: "get_simulator_guide", title: "Read the simulator guide",
    description: "Get instructions for simulated surveys, GPS loss, flight controls and replay.",
    path: "/guide.md", inputSchema: noArgs, outputSchema: markdown,
  },
  {
    name: "search_pages", title: "Find public Kestrel pages",
    description: "Find public pages and data by keyword. Returns Markdown links, including the matching source URLs.",
    path: "/llms.txt", inputSchema: z.strictObject({ q: z.string().trim().min(1).max(200) }), outputSchema: markdown,
  },
  {
    name: "list_aircraft", title: "List simulated aircraft",
    description: "Read the aircraft catalog with model IDs, names and simulated cruise speeds in metres per second.",
    path: "/live/aircraft.json", inputSchema: noArgs,
    outputSchema: z.object({ source: z.url(), note: z.string(), models: z.array(z.object({
      id: z.string(), name: z.string(), maker: z.string().optional(), cruise_ms: z.number(),
    })) }),
  },
  {
    name: "get_drift_benchmarks", title: "Read recorded flight benchmarks",
    description: "Compare horizontal endpoint RMS error in metres by recording, in series order. Unscored flights have no RMS values.",
    path: "/live/recordings.json", inputSchema: noArgs,
    outputSchema: z.object({ source: z.url(), protocol: z.string(), seconds: z.number(), series: z.array(z.string()),
      rows: z.array(z.object({ id: z.string(), title: z.string(), windows: z.int(), endpoint_rms: z.array(z.number()).optional() })),
    }),
  },
];

const annotations = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const catalog = tools.map(({ name, title, description, inputSchema, outputSchema }) => ({
  name, title, description, annotations, inputSchema: z.toJSONSchema(inputSchema, { io: "input" }), outputSchema: z.toJSONSchema(outputSchema),
}));

export function agentCard(path: string, head: boolean) {
  const common = { name: "Kestrel Autonomy", version, description, documentationUrl: site + "/guide#agents" };
  const endpoint = site + "/mcp";
  const card = path === "/.well-known/mcp.json" ? {
    ...common, url: endpoint, endpoint, transport: "streamable-http", authentication: { type: "none" },
    capabilities: { tools: {} }, tools: catalog,
  } : {
    ...common, description: description + ' Send keywords as text, or a data part containing {"skill":"<id>","arguments":{}}.',
    supportedInterfaces: [{ url: site + "/a2a", protocolBinding: "JSONRPC", protocolVersion: "1.0" }],
    provider: { organization: common.name, url: site },
    capabilities: { streaming: false, pushNotifications: false },
    defaultInputModes: ["application/json", "text/plain"], defaultOutputModes: ["application/json", "text/plain"],
    skills: catalog.map(({ name, title, description }) => ({ id: name, name: title, description, tags: ["simulation", "navigation"] })),
  };
  return new Response(head ? null : JSON.stringify(card), {
    headers: { "Content-Type": "application/json", "Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=300", "X-Robots-Tag": "googlebot: noindex" },
  });
}

type Tool = typeof tools[number];
async function run(tool: Tool, args: { q?: string }, assets: Assets) {
  const source = site + tool.path;
  const response = await assets.fetch(new Request(source));
  if (!response.ok) throw Error("Public file unavailable");
  // Project only fields in the output schema. Full traces remain available at source.
  if (tool.path.endsWith(".json")) return tool.outputSchema.parse({ ...await response.json(), source });
  const text = await response.text();
  return { source, markdown: args.q ? searchIndex(text, args.q) : text };
}

function mcp(assets: Assets) {
  const server = new McpServer({ name: "kestrel-autonomy", version });
  for (const tool of tools) {
    const { name, title, description, inputSchema, outputSchema } = tool;
    server.registerTool(name, { title, description, inputSchema, outputSchema, annotations }, async (args) => {
      try {
        const data = await run(tool, args, assets);
        return { structuredContent: data, content: [{ type: "text", text: JSON.stringify(data) }] };
      } catch {
        return { isError: true, content: [{ type: "text", text: "The public file is unavailable." }] };
      }
    });
  }
  return server;
}

const rpc = z.object({ jsonrpc: z.literal("2.0"), id: z.union([z.string(), z.int()]), method: z.string(), params: z.unknown() });
const messageParams = z.object({ message: z.object({
  messageId: z.string().min(1), role: z.literal("ROLE_USER"), contextId: z.string().min(1).optional(),
  parts: z.tuple([z.union([
    z.object({ text: z.string().trim().min(1).max(200), data: z.never().optional() }),
    z.object({ data: z.strictObject({ skill: z.string(), arguments: z.record(z.string(), z.unknown()).optional() }), text: z.never().optional() }),
  ])]),
}) });

function error(id: string | number | null, code: number, message: string) {
  return Response.json({ jsonrpc: "2.0", id, error: { code, message } });
}

// A2A 1.0 JSON-RPC, one synchronous Message per request. No tasks or conversation storage.
async function a2a(request: Request, assets: Assets) {
  const reader = request.body?.getReader();
  if (!reader) return error(null, -32700, "Missing JSON");
  const bytes = new Uint8Array(maxBytes);
  let size = 0;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    if (size + value.length > maxBytes) {
      await reader.cancel();
      return new Response(null, { status: 413 });
    }
    bytes.set(value, size);
    size += value.length;
  }
  let body: unknown;
  try { body = JSON.parse(new TextDecoder().decode(bytes.subarray(0, size))); }
  catch { return error(null, -32700, "Invalid JSON"); }
  const envelope = rpc.safeParse(body);
  if (!envelope.success) return error(null, -32600, "Invalid JSON-RPC request");
  const { id, method, params } = envelope.data;
  const requested = request.headers.get("A2A-Version") ?? new URL(request.url).searchParams.get("A2A-Version");
  if (requested !== "1.0") return error(id, -32009, "Send A2A-Version 1.0");
  if (method !== "SendMessage") return error(id, -32601, "Only SendMessage is supported");
  const parsed = messageParams.safeParse(params);
  if (!parsed.success) return error(id, -32602, "Send one user message with one text or data part");
  const { parts: [part], contextId } = parsed.data.message;
  const call = part.data ?? { skill: "search_pages", arguments: { q: part.text } };
  const tool = tools.find((t) => t.name === call.skill);
  if (!tool) return error(id, -32602, "Unknown skill. See /.well-known/agent-card.json");
  const args = tool.inputSchema.safeParse(call.arguments ?? {});
  if (!args.success) return error(id, -32602, "Invalid skill arguments. See /.well-known/mcp.json");
  try {
    const data = await run(tool, args.data, assets);
    return Response.json({ jsonrpc: "2.0", id, result: { message: {
      messageId: crypto.randomUUID(), contextId: contextId ?? crypto.randomUUID(), role: "ROLE_AGENT",
      parts: [{ text: "markdown" in data ? data.markdown : tool.title + " — " + data.source }, { data, mediaType: "application/json" }],
    } } });
  } catch {
    return error(id, -32603, "The public file is unavailable");
  }
}

export function agentRequest(request: Request, assets: Assets) {
  // The guide prints these addresses, so people and search engines open them as pages. MCP clients ask for text/event-stream and need the 405.
  if ((request.method === "GET" || request.method === "HEAD") && request.headers.get("Accept")?.includes("text/html"))
    return new Response(null, { status: 308, headers: { Location: "/guide#agents", Vary: "Accept" } });
  if (request.method !== "POST") return new Response(null, { status: 405, headers: { Allow: "POST" } });
  const blocked = originValidationResponse(request, ["kestrel-autonomy.com", "www.kestrel-autonomy.com"]);
  if (blocked) return blocked;
  if (!/^application\/json(?:\s*;|$)/i.test(request.headers.get("Content-Type") ?? "")) return new Response(null, { status: 415 });
  if (new URL(request.url).pathname === "/a2a") return a2a(request, assets);
  return createMcpHandler(() => mcp(assets), { maxRequestBodySize: maxBytes }).fetch(request);
}
