// The Windows app (apps/kestrel_app.cpp) with a site of four files. Skipped where it has not been built.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../..", import.meta.url)),
  exe = process.env.KESTREL_APP ?? join(root, "build-app/Release/Kestrel.exe");

test("the app opens the station out of its own file and gives players of sound the part they ask for", { skip: !existsSync(exe) && "build-app is missing", timeout: 60_000 }, async () => {
  const folder = mkdtempSync(join(tmpdir(), "kestrel-app-")),
    port = 9000 + Math.floor(Math.random() * 900);
  mkdirSync(join(folder, "site/live"), { recursive: true });
  for (const [name, text] of [["index.html", "<!doctype html><title>Out of the file</title>"], ["pilot.html", "a page"], ["station.js", "0123456789"], ["kestrel_live.wasm", ""]]) writeFileSync(join(folder, "site/live", name), text);
  execFileSync("python", ["-m", "kestrel_tools.app", "--exe", exe, "--site", join(folder, "site"), "--out", join(folder, "app")], { env: { ...process.env, PYTHONPATH: join(root, "tools") } });
  const app = spawn(join(folder, "app/Kestrel.exe"), { env: { ...process.env, WEBVIEW2_USER_DATA_FOLDER: join(folder, "profile"), WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-port=${port}` } });
  const over = new Promise((done) => app.once("exit", done));
  try {
    let page: { webSocketDebuggerUrl: string } | undefined;
    while (!page) {
      await new Promise((wait) => setTimeout(wait, 200));
      const open = (await fetch(`http://127.0.0.1:${port}/json`).then((r) => r.json()).catch(() => [])) as { url: string; title: string; webSocketDebuggerUrl: string }[];
      page = open.find(({ url, title }) => url === "https://kestrel-autonomy.com/live/" && title === "Out of the file");
    }
    const socket = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((open) => (socket.onopen = open));
    const expression = `(async () => {
      const get = async (path, headers) => { const r = await fetch(path, { headers }); return [r.status, r.headers.get("content-type"), r.headers.get("content-range"), await r.text()]; };
      return JSON.stringify([await get("station.js?v=2"), await get("pilot"), await get("station.js", { Range: "bytes=2-4" }), await get("station.js", { Range: "bytes=7-" }), "webview" in chrome]);
    })()`;
    const answer = new Promise<string>((done) => (socket.onmessage = ({ data }) => done(JSON.parse(data as string).result.result.value)));
    socket.send(JSON.stringify({ id: 1, method: "Runtime.evaluate", params: { expression, awaitPromise: true } }));
    assert.deepEqual(JSON.parse(await answer), [
      [200, "text/javascript; charset=utf-8", null, "0123456789"],
      [200, "text/html; charset=utf-8", null, "a page"],
      [206, "text/javascript; charset=utf-8", "bytes 2-4/10", "234"],
      [206, "text/javascript; charset=utf-8", "bytes 7-9/10", "789"],
      true,
    ]);
    socket.close();
  } finally {
    app.kill();
    await over;
    // The browser engine's processes end a moment after the window.
    await rm(folder, { recursive: true, force: true, maxRetries: 20, retryDelay: 250 });
  }
});
