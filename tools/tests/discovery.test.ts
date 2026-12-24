import test from "node:test";
import assert from "node:assert/strict";
import worker from "../../worker/index.ts";

const site = "https://kestrel-autonomy.com";
const env = {
  ASSETS: {
    async fetch(request: Request) {
      const path = new URL(request.url).pathname;
      const text = path === "/llms.txt" ? "- [GPS lab](/live/lab)\n- [Pilot](/live/pilot)" : path;
      return new Response(request.method === "HEAD" ? null : text);
    },
  },
} as Parameters<typeof worker.fetch>[1];

test("public URLs prefer HTTPS, preserve query strings and negotiate Markdown", async () => {
  const redirect = await worker.fetch(new Request("http://www.kestrel-autonomy.com/live/?hangar=vbat"), env);
  assert.equal(redirect.status, 308);
  assert.equal(redirect.headers.get("Location"), site + "/live/?hangar=vbat");
  for (const [path, accept, expected] of [
    ["/", "text/html,*/*", "/"],
    ["/live/", "text/markdown", "/live/index.md"],
    ["/live/lab", "text/markdown;q=0", "/live/lab"],
    ["/guide", "text/markdown,text/html;q=0.4", "/guide.md"],
  ]) {
    const response = await worker.fetch(new Request(site + path, { headers: { accept } }), env);
    assert.equal(response.headers.get("Vary"), "Accept");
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
