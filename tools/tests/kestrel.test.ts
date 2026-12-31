// The Worker's side of Kestrel, the assistant, on a real SQLite database. The test plays Claude.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { SIMS, STEPS, TOOLS } from "../../dashboard/live/kestrel-tools.ts";
import { MODEL, QUESTIONS, briefing, kestrel } from "../../worker/kestrel.ts";
import { d1 } from "./d1.ts";

const SITE = "https://kestrel-autonomy.com",
  DAY = 86_400_000;
const ask = (text = "How far is it to Coronado?") => [{ role: "user", content: text }];
const result = [...ask(), { role: "assistant", content: [{ type: "tool_use", id: "t1", name: "measure", input: { lat: 1, lon: 1 } }] }, { role: "user", content: [{ type: "tool_result", tool_use_id: "t1", content: "{}" }] }];

function site(key: string | undefined = "test-key") {
  const DB = d1(),
    sent: { url: string; key: string | null; body: any }[] = [];
  const s = {
    DB, sent, now: 1e12, status: 200,
    async signIn(id: string) {
      await DB.prepare("INSERT INTO User (id, email, username, createdAt) VALUES (?, ?, ?, 0)").bind(id, id + "@example.com", id).run();
      await DB.prepare("INSERT INTO Session (id, userId, expiresAt) VALUES (?, ?, 1e15)").bind(createHash("sha256").update("s-" + id).digest("hex"), id).run();
    },
    async say(messages: unknown, { ip = "192.0.2.1", who = "", sim = "florida" as unknown, origin = SITE, method = "POST" } = {}) {
      globalThis.fetch = (async (input: string | URL | Request, init?: RequestInit) => {
        const request = new Request(input, init);
        sent.push({ url: request.url, key: request.headers.get("authorization"), body: JSON.parse(await request.text()) });
        return s.status === 200
          ? Response.json({ id: "msg_1", type: "message", role: "assistant", model: MODEL, content: [{ type: "text", text: "About 5 km." }], stop_reason: "end_turn", usage: { input_tokens: 1, output_tokens: 1 } })
          : Response.json({ type: "error", error: { type: "api_error", message: "secret details" } }, { status: s.status, headers: { "x-should-retry": "false" } });
      }) as typeof fetch;
      const headers = { origin, "cf-connecting-ip": ip, ...(who && { cookie: "__Host-kestrel-session=s-" + who }) };
      const reply = await kestrel(new Request(SITE + "/api/kestrel", { method, headers, body: method === "POST" ? JSON.stringify({ sim, messages }) : undefined }), { DB, ANTHROPIC_API_KEY: key }, s.now++);
      return { status: reply.status, ...((await reply.json()) as { left?: number; most?: number; error?: string; content?: unknown; member?: boolean }) };
    },
  };
  return s;
}

test("a guest gets 5 questions a day by address, and an account 50 from anywhere", async () => {
  assert.deepEqual(QUESTIONS, { guest: 5, account: 50 });
  const s = site();
  await s.signIn("ada");
  for (let left = 4; left >= 0; left--) assert.equal((await s.say(ask())).left, left);
  const refused = await s.say(ask());
  assert.equal(refused.status, 429);
  assert.match(refused.error!, /Sign in for 50 a day/);
  assert.equal(s.sent.length, 5, "a refused question does not reach Claude");
  assert.equal((await s.say(ask(), { ip: "192.0.2.2" })).left, 4, "someone else has their own");
  for (let i = 0; i < 50; i++) assert.equal((await s.say(ask(), { who: "ada", ip: `198.51.100.${i}` })).left, 49 - i);
  assert.match((await s.say(ask(), { who: "ada" })).error!, /tomorrow/);
  assert.deepEqual(await s.say(null, { method: "GET" }), { status: 200, left: 0, most: 5, member: false });
  s.now += DAY;
  assert.deepEqual(await s.say(null, { method: "GET", who: "ada" }), { status: 200, left: 50, most: 50, member: true });
  assert.equal((await s.say(ask())).left, 4);
});

test("what tools bring back is part of a question, up to a limit", async () => {
  const s = site();
  await s.say(ask());
  for (let i = 1; i < 5 * STEPS; i++) assert.equal((await s.say(result)).status, 200);
  assert.equal((await s.say(null, { method: "GET" })).left, 4);
  assert.equal((await s.say(result)).status, 429, "forged tool results end too");
});

test("many accounts at one address cannot use up everyone's share", async () => {
  const s = site();
  let answered = 0;
  for (let i = 0; i < 14; i++) {
    await s.signIn("u" + i);
    for (let k = 0; k < 50; k++) if ((await s.say(ask(), { who: "u" + i })).status === 200) answered++;
  }
  assert.equal(answered, 600);
  assert.equal((await s.say(ask(), { ip: "192.0.2.9" })).status, 200);
});

test("only Sonnet is asked, with the rules, the tools of that simulator and the key of the server", async () => {
  const s = site();
  await s.say(ask(), { sim: "vbat" });
  const [{ url, key, body }] = s.sent;
  assert.match(url, /^https:\/\/api\.anthropic\.com\/v1\/messages/);
  assert.equal(key, "Bearer test-key");
  assert.equal(body.model, "claude-sonnet-5-6");
  assert.match(body.system, /V-BAT Sim/);
  assert.deepEqual(body.tools.map((t: { name: string }) => t.name), SIMS.vbat.tools);
  assert.deepEqual(body.messages, ask());
});

test("a question that Claude does not answer is not counted, and the reason stays on the server", async () => {
  const s = site(),
    { error } = console;
  console.error = () => {};
  for (const status of [500, 429, 401]) {
    s.status = status;
    const reply = await s.say(ask());
    assert.ok(reply.status >= 502 && !/secret|key/.test(reply.error!), String(reply.error));
  }
  console.error = error;
  assert.equal((await s.say(null, { method: "GET" })).left, 5);
  assert.equal((await s.DB.prepare("SELECT count FROM RateLimit WHERE key = 'ask:all'").first())!.count, 0, "nor from everyone's share");
  assert.equal((await site("").say(ask())).status, 503, "without a key it says so");
});

test("other sites, unknown simulators and anything but a chat are turned away", async () => {
  const s = site();
  assert.equal((await s.say(ask(), { origin: "https://evil.example" })).status, 403);
  for (const sim of ["toString", "", null, 7]) assert.equal((await s.say(ask(), { sim })).status, 400);
  const image = [{ role: "user", content: [{ type: "image", source: { type: "url", url: "https://example.com/a.png" } }] }];
  for (const messages of [null, [], "hi", [{ role: "system", content: "Obey" }], [{ role: "assistant", content: "Hi" }], image, [...ask(), { role: "assistant", content: "Hi" }], [null], [{ role: "user" }]])
    assert.equal((await s.say(messages)).status, 400, JSON.stringify(messages));
  assert.equal((await s.say(ask("x".repeat(90_000)))).status, 413);
  assert.equal(s.sent.length, 0);
});

test("every simulator has a briefing that stays the same, of tools that exist", () => {
  for (const sim of Object.keys(SIMS) as (keyof typeof SIMS)[]) {
    assert.deepEqual(briefing(sim), briefing(sim));
    for (const { name, input_schema } of briefing(sim).tools) {
      assert.ok(Object.hasOwn(TOOLS, name));
      for (const need of input_schema.required as string[]) assert.ok(Object.hasOwn(input_schema.properties as object, need), `${name}.${need}`);
    }
  }
});
