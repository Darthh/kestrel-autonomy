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

// The page asks for files as the real ones do, and tells through its title, which the app shows as its window's.
const page = `<!doctype html><title>Out of the file</title><script type="module">
  const get = async (path, headers) => { const r = await fetch(path, { headers }); return [r.status, r.headers.get("content-type"), r.headers.get("content-range"), await r.text()].join("|"); };
  document.title = "told " + JSON.stringify([location.href, await get("station.js?v=2"), await get("pilot"), await get("station.js", { Range: "bytes=2-4" }), await get("station.js", { Range: "bytes=7-" }), "webview" in chrome]);
</script>`;

test("the app opens the station out of its own file and gives players of sound the part they ask for", { skip: !existsSync(exe) && "build-app is missing" }, async () => {
  const folder = mkdtempSync(join(tmpdir(), "kestrel-app-"));
  mkdirSync(join(folder, "site/live"), { recursive: true });
  for (const [name, text] of [["index.html", page], ["pilot.html", "a page"], ["station.js", "0123456789"], ["kestrel_live.wasm", ""]]) writeFileSync(join(folder, "site/live", name), text);
  execFileSync("python", ["-m", "kestrel_tools.app", "--exe", exe, "--site", join(folder, "site"), "--out", join(folder, "app")], { env: { ...process.env, PYTHONPATH: join(root, "tools") } });
  const app = spawn(join(folder, "app/Kestrel.exe"), { env: { ...process.env, WEBVIEW2_USER_DATA_FOLDER: join(folder, "profile") } });
  const over = new Promise((done) => app.once("exit", done));
  try {
    let title = "";
    for (const until = Date.now() + 60_000; !title.startsWith("told ") && app.exitCode === null && Date.now() < until; ) {
      await new Promise((wait) => setTimeout(wait, 300));
      title = execFileSync("powershell", ["-NoProfile", "-Command", `(Get-Process -Id ${app.pid}).MainWindowTitle`], { encoding: "utf8" }).trim();
    }
    assert.ok(title.startsWith("told "), `The page did not run. The window says "${title}", exit code ${app.exitCode}`);
    assert.deepEqual(JSON.parse(title.slice(5)), [
      "https://kestrel-autonomy.com/live/",
      "200|text/javascript; charset=utf-8||0123456789",
      "200|text/html; charset=utf-8||a page",
      "206|text/javascript; charset=utf-8|bytes 2-4/10|234",
      "206|text/javascript; charset=utf-8|bytes 7-9/10|789",
      true,
    ]);
  } finally {
    app.kill();
    await over;
    // The browser engine's processes end a moment after the window.
    await rm(folder, { recursive: true, force: true, maxRetries: 20, retryDelay: 250 }).catch(() => {});
  }
});
