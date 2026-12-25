// The public pages support Markdown. Accounts and shared flights have separate API handlers.
import accounts, { type Env as AccountsEnv } from "./accounts.ts";
import { enterBeam, type Env as BeamEnv } from "./beam.ts";
export { BeamServers } from "./beam.ts";

export type Assets = { fetch(request: Request): Promise<Response> };

function prefersMarkdown(accept: string) {
  let html = -1, markdown = -1;
  for (const part of accept.toLowerCase().split(",")) {
    const [type, ...params] = part.trim().split(/\s*;\s*/);
    const q = Number(params.find((p) => p.startsWith("q="))?.slice(2) ?? 1);
    if (type === "text/html") html = q;
    if (type === "text/markdown") markdown = q;
  }
  return markdown > 0 && markdown <= 1 && markdown > html;
}

export function searchIndex(index: string, query: string) {
  const terms = query.slice(0, 200).toLowerCase().match(/[a-z0-9]+/g) ?? [];
  const results = index.split("\n").filter((line) =>
    line.startsWith("- [") && terms.every((term) => line.toLowerCase().includes(term)),
  );
  return results.join("\n") || "No matching public pages. Try a shorter query.";
}

async function search(url: URL, assets: Assets, head: boolean) {
  const index = await assets.fetch(new Request(new URL("/llms.txt", url)));
  if (!index.ok) return new Response(null, { status: 503 });
  const body = searchIndex(await index.text(), url.searchParams.get("q") ?? "");
  return new Response(head ? null : "# Kestrel Autonomy\n\n" + body + "\n", {
    headers: { "Content-Type": "text/markdown; charset=utf-8", "Access-Control-Allow-Origin": "*", "X-Robots-Tag": "noindex, follow" },
  });
}

export default {
  async fetch(request: Request, env: AccountsEnv & BeamEnv & { ASSETS: Assets }) {
    const url = new URL(request.url);
    // First of all, so that no password is answered over plain HTTP. Only the routes in wrangler.jsonc come here before the files.
    if (url.hostname === "www.kestrel-autonomy.com" || (url.hostname === "kestrel-autonomy.com" && url.protocol === "http:")) {
      url.protocol = "https:";
      url.host = "kestrel-autonomy.com";
      return Response.redirect(url, 308);
    }
    if (url.pathname === "/api/beam") return enterBeam(request, env);
    if (url.pathname.startsWith("/api/")) return accounts.fetch(request, env);
    if (url.pathname === "/mcp" || url.pathname === "/a2a") {
      const { agentRequest } = await import("./agents.ts");
      return agentRequest(request, env.ASSETS);
    }
    if (request.method !== "GET" && request.method !== "HEAD") return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });

    if (url.pathname === "/.well-known/search") return search(url, env.ASSETS, request.method === "HEAD");
    if (url.pathname === "/.well-known/mcp.json" || url.pathname === "/.well-known/agent-card.json") {
      const { agentCard } = await import("./agents.ts");
      return agentCard(url.pathname, request.method === "HEAD");
    }

    let markdown = prefersMarkdown(request.headers.get("Accept") ?? "");
    if (markdown) url.pathname += url.pathname.endsWith("/") ? "index.md" : ".md";
    let asset = await env.ASSETS.fetch(markdown ? new Request(url, request) : request);
    if (markdown && asset.status === 404) {
      markdown = false; // the sign-in page, say, has no text version
      asset = await env.ASSETS.fetch(request);
    }
    const response = new Response(asset.body, asset);
    response.headers.append("Vary", "Accept");
    if (markdown && asset.ok) response.headers.set("Content-Location", url.pathname);
    return response;
  },
};
