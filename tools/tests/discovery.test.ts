import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import worker, { searchIndex } from "../../worker/index.ts";

const site = "https://kestrel-autonomy.com";
const env = {
  GUESTS: { limit: async () => ({ success: true }) },
  ASSETS: {
    async fetch(request: Request) {
      const path = new URL(request.url).pathname;
      if (path === "/sign-in.md") return new Response("Page not found", { status: 404 });
      const text = path === "/llms.txt" ? "- [GPS lab](/live/lab)\n- [Pilot](/live/pilot)" : path;
      const headers: HeadersInit = path.endsWith(".md") ? { "X-Robots-Tag": "googlebot: noindex" } : {};
      return new Response(request.method === "HEAD" ? null : text, { headers });
    },
  },
} as unknown as Parameters<typeof worker.fetch>[1];

test("public URLs prefer HTTPS, preserve query strings and negotiate Markdown", async () => {
  const redirect = await worker.fetch(new Request("http://www.kestrel-autonomy.com/live/?hangar=vbat"), env);
  assert.equal(redirect.status, 308);
  assert.equal(redirect.headers.get("Location"), site + "/live/?hangar=vbat");
  // Neither the sign-in form nor its answers over plain HTTP.
  for (const [method, path] of [["GET", "/sign-in"], ["GET", "/api/auth/session"], ["POST", "/api/auth/sign-in"]])
    for (const host of ["http://kestrel-autonomy.com", "https://www.kestrel-autonomy.com"]) {
      const sent = await worker.fetch(new Request(host + path, { method }), env);
      assert.deepEqual([sent.status, sent.headers.get("Location")], [308, site + path]);
    }
  for (const [path, accept, expected] of [
    ["/", "text/html,*/*", "/"],
    ["/live/", "text/markdown", "/live/index.md"],
    ["/live/lab", "text/markdown;q=0", "/live/lab"],
    ["/guide", "text/markdown,text/html;q=0.4", "/guide.md"],
    ["/sign-in", "text/markdown", "/sign-in"], // which has no text version
  ]) {
    const response = await worker.fetch(new Request(site + path, { headers: { accept } }), env);
    assert.equal(response.headers.get("Vary"), "Accept");
    assert.equal(response.headers.get("X-Robots-Tag"), null); // a page's own address stays in Google
    assert.equal(await response.text(), expected);
  }
});

test("site search uses only the static public index and leaves API paths alone", async () => {
  const url = site + "/.well-known/search?q=GPS";
  const result = await (await worker.fetch(new Request(url), env)).text();
  assert.match(result, /GPS lab/);
  assert.doesNotMatch(result, /Pilot/);
  assert.equal(await (await worker.fetch(new Request(url, { method: "HEAD" }), env)).text(), "");
  assert.equal((await worker.fetch(new Request(url, { method: "POST" }), env)).status, 405);
  assert.equal((await worker.fetch(new Request(site + "/api/missing", { headers: { Accept: "text/markdown" } }), env)).status, 404);
});

test("public search reaches the worker before the static 404 and understands list queries", () => {
  const config = readFileSync(new URL("../../wrangler.jsonc", import.meta.url), "utf8");
  const routes = config.match(/"run_worker_first"\s*:\s*\[([^\]]*)\]/)?.[1] ?? "";
  assert.ok(routes.includes('"/.well-known/search"'));
  const comparison = "- [10 open-source simulators for GPS-denied drone navigation](/open-source-gps-denied-simulators)";
  const index = comparison + "\n- [GPS lab](/live/lab)";
  assert.equal(searchIndex(index, "top 10 list of open source gps denied simulators"), comparison);
  assert.match(searchIndex(index, "list of unrelated simulators"), /No matching/);
  assert.match(searchIndex(index, "list of"), /No matching/);
});
