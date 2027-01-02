// Packs each .glb of dashboard/live/assets/ into the .mesh that the pages load, in build-web/. npm run build runs it.
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { decode, pack } from "./glb.ts";

const assets = new URL("../dashboard/live/assets/", import.meta.url),
  out = new URL("../build-web/live/assets/", import.meta.url);
for (const folder of ["aircraft/", "patrol/", "ships/"]) {
  mkdirSync(new URL(folder, out), { recursive: true });
  for (const file of readdirSync(new URL(folder, assets)).filter((name) => name.endsWith(".glb"))) {
    const glb = new Uint8Array(readFileSync(new URL(folder + file, assets)));
    writeFileSync(new URL(folder + file.replace(".glb", ".mesh"), out), pack(decode(glb.buffer, folder === "ships/")));
  }
}
