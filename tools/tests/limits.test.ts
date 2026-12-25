// The Worker's limits on requests, with Cloudflare's counters and the accounts database played by the test.
import test from "node:test";
import assert from "node:assert/strict";
import worker from "../../worker/index.ts";

function site() {
  const s = { lookups: 0, served: 0 };
  const counter = (most: number) => {
    const counts = new Map<string, number>();
    return { limit: async ({ key }: { key: string }) => (counts.set(key, (counts.get(key) ?? 0) + 1), { success: counts.get(key)! <= most }) };
  };
  let cookies: unknown[] = [];
  const env = {
    GUESTS: counter(100),
    MEMBERS: counter(200),
    ASSETS: { fetch: async () => (s.served++, new Response("page")) },
    // Whoever has any session but "made-up" is Ada.
    DB: { prepare: () => ({ bind: (...values: unknown[]) => ((cookies = values), { first: async () => (s.lookups++, cookies[0] === madeUp ? null : { id: "ada", email: "a@b.co", username: "Ada_L" }) }) }) },
  } as unknown as Parameters<typeof worker.fetch>[1];
  const ask = async (ip: string, session = "", path = "/") =>
    worker.fetch(new Request("https://kestrel-autonomy.com" + path, { headers: { "cf-connecting-ip": ip, ...(session && { cookie: "__Host-kestrel-session=" + session }) } }), env);
  /** How many of `count` requests are answered. */
  const passed = async (count: number, ...from: Parameters<typeof ask>) => {
    let ok = 0;
    for (let i = 0; i < count; i++) if ((await ask(...from)).status === 200) ok++;
    return ok;
  };
  return { s, ask, passed };
}
const madeUp = (await import("node:crypto")).createHash("sha256").update("made-up").digest("hex");

test("a guest gets 100 requests a minute, whoever else is there", async () => {
  const { s, ask, passed } = site();
  assert.equal(await passed(150, "192.0.2.1"), 100);
  assert.equal(await passed(1, "192.0.2.2"), 1);
  assert.deepEqual([s.served, s.lookups], [101, 0]); // the rest reach neither the files nor the database
  for (const path of ["/", "/api/auth/session", "/api/beam", "/mcp"]) {
    const refused = await ask("192.0.2.1", "", path);
    assert.deepEqual([refused.status, refused.headers.get("retry-after")], [429, "60"]);
    assert.match(((await refused.json()) as { error: string }).error, /Too many requests/); // what the sign-in form shows
  }
});

test("an account gets 300, from however many addresses, and a made-up cookie is a guest's", async () => {
  const { s, passed } = site();
  assert.equal(await passed(500, "192.0.2.1"), 100);
  assert.equal(await passed(300, "192.0.2.1", "ada"), 200); // a guest at the same address leaves an account its share
  assert.equal(await passed(150, "192.0.2.2", "ada"), 100); // from another address it is a guest again: the account's share is gone
  const before = s.lookups;
  assert.equal(await passed(1000, "192.0.2.3", "made-up"), 100);
  assert.equal(s.lookups - before, 200); // and it cannot keep the database busy
});
