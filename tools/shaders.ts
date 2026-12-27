// Turns dashboard/live/shaders/*.glsl into modules that the pages import: beam.glsl becomes beam.ts, which git ignores.
// npm runs this before it builds, type-checks or tests.
// In a .glsl file, a line "//// name" starts a piece, exported by that name, and longer "////" lines are notes. `$word` stands for
// something the page fills in: the piece is then a function of its words, so tsc finds one that is missing.
import { readFileSync, readdirSync, writeFileSync } from "node:fs";

const folder = new URL("../dashboard/live/shaders/", import.meta.url);
for (const file of readdirSync(folder).filter((name) => name.endsWith(".glsl"))) {
  const [head, ...pieces] = readFileSync(new URL(file, folder), "utf8").replaceAll("\r", "").split(/^\/\/\/\/ (\w+)$/m);
  if (head.replace(/^\/\/.*$/gm, "").trim() || !pieces.length) throw new Error(file + " must start with comments and a line \"//// name\"");
  let module = `// Made from ${file} by tools/shaders.ts.\n`;
  for (let i = 0; i < pieces.length; i += 2) {
    const text = pieces[i + 1].replace(/^\/\/\/\/.*\n/gm, "").trim() + "\n",
      words = [...new Set(text.match(/(?<=\$)\w+/g))].map((word) => word + ": string | number").join("; ");
    module += `export const ${pieces[i]} = ${words && `(words: { ${words} }) => `}\`${text.replace(/[\\`]/g, "\\$&").replace(/\$(\w+)/g, "${words.$1}")}\`;\n`;
  }
  writeFileSync(new URL(file.replace(".glsl", ".ts"), folder), module);
}
