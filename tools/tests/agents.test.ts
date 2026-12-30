import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import worker from "../../worker/index.ts";

const site = "https://kestrel-autonomy.com";
const assets = new Map([
  ["/guide.md", "# Simulator guide"],
  ["/llms.txt", "- [GPS lab](/live/lab)\n- [Pilot](/live/pilot)"],
  ["/live/aircraft.json", readFileSync("dashboard/live/aircraft.json", "utf8")],
  ["/live/recordings.json", readFileSync("docs/results/recordings.json", "utf8")],
]);
const env = {
  GUESTS: { limit: async () => ({ success: true }) },
  ASSETS: {
    async fetch(request: Request) {
      assert.equal(request.method, "GET");
      assert.equal(request.headers.has("cookie"), false);
      const text = assets.get(new URL(request.url).pathname);
      assert.ok(text, "Only fixed public assets may be read");
      return new Response(text);
    },
  },
} as unknown as Parameters<typeof worker.fetch>[1];

const headers = { Accept: "application/json, text/event-stream", "Content-Type": "application/json", "A2A-Version": "1.0" };
const send = (path: string, init?: RequestInit) => worker.fetch(new Request(site + path, init), env);

async function rpc(path: string, method: string, params: unknown) {
  const response = await send(path, {
    method: "POST", headers, body: JSON.stringify({ jsonrpc: "2.0", id: 7, method, params }),
  });
  const body = await response.text();
  // Legacy Streamable HTTP wraps a single reply in an SSE event.
  const result = JSON.parse(body.match(/^data: (.+)$/m)?.[1] ?? body);
  assert.equal(result.id, 7);
  return result;
}

const message = (part: unknown) => ({ message: { messageId: "m1", contextId: "test", role: "ROLE_USER", parts: [part] } });

test("discovery cards match the live MCP tool list and each A2A skill returns the same public data", async () => {
  const mcp = await (await send("/.well-known/mcp.json")).json();
  const card = await send("/.well-known/agent-card.json");
  assert.equal(card.headers.get("X-Robots-Tag"), "googlebot: noindex"); // or Search Console lists it as a page left out
  const a2a = await card.json();
  assert.equal(mcp.endpoint, site + "/mcp");
  assert.equal(a2a.supportedInterfaces[0].url, site + "/a2a");
  const { result } = await rpc("/mcp", "tools/list", {});
  assert.deepEqual(mcp.tools, result.tools);
  assert.equal(mcp.tools.length, 4);
  assert.deepEqual(a2a.skills.map((s: { id: string }) => s.id), mcp.tools.map((t: { name: string }) => t.name));
  for (const { name, annotations } of mcp.tools) {
    assert.equal(annotations.readOnlyHint, true);
    const args = name === "search_pages" ? { q: "GPS" } : {};
    const reply = await rpc("/mcp", "tools/call", { name, arguments: args });
    const value = reply.result.structuredContent;
    assert.ok(value.source.startsWith(site + "/"));
    const a = await rpc("/a2a", "SendMessage", message({ data: { skill: name, arguments: args } }));
    assert.deepEqual(a.result.message.parts[1].data, value);
    assert.equal(a.result.message.contextId, "test");
    if (name === "get_drift_benchmarks") {
      assert.ok(value.rows[0].endpoint_rms.length);
      assert.ok(!("traces" in value.rows[0]));
    }
    if (name === "list_aircraft") assert.equal(value.models[0].id, "vbat");
  }
  const found = await rpc("/a2a", "SendMessage", message({ text: "GPS" }));
  assert.match(found.result.message.parts[0].text, /GPS lab/);
  assert.doesNotMatch(found.result.message.parts[0].text, /Pilot/);
});

test("agent endpoints reject invalid requests and never use client-supplied URLs as assets", async () => {
  for (const path of ["/mcp", "/a2a"]) {
    assert.equal((await send(path)).status, 405);
    assert.equal((await send(path, { headers: { Accept: "text/event-stream" } })).status, 405);
    const page = await send(path, { headers: { Accept: "text/html,*/*;q=0.8" } });
    assert.deepEqual([page.status, page.headers.get("Location")], [308, "/guide#agents"]);
    assert.equal((await send(path, { method: "POST", body: "{}" })).status, 415);
    assert.equal((await send(path, { method: "POST", headers: { ...headers, Origin: "https://unrelated.example" }, body: "{}" })).status, 403);
    assert.equal((await send(path, { method: "POST", headers, body: "x".repeat(16385) })).status, 413);
  }
  const bad = { skill: "get_simulator_guide", arguments: { url: "/api/account" } };
  assert.equal((await rpc("/a2a", "SendMessage", message({ data: bad }))).error.code, -32602);
  assert.equal((await rpc("/a2a", "SendMessage", message({ data: { skill: "delete_account" } }))).error.code, -32602);
  const invalid = await rpc("/mcp", "tools/call", { name: bad.skill, arguments: bad.arguments });
  assert.ok(invalid.error || invalid.result.isError);
});
