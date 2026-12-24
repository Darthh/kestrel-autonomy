// The flight engine for the tests that need it. They are skipped where build-wasm/ has not been built.
import { existsSync } from "node:fs";
import { createRequire } from "node:module";

const file = new URL("../../build-wasm/kestrel_live.js", import.meta.url);
export const engine: KestrelModule = existsSync(file) ? await createRequire(import.meta.url)("../../build-wasm/kestrel_live.js")() : undefined!;
export const needsEngine = { skip: !engine };
