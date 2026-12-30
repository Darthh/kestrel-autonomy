"""Publish static search metadata and text versions of the public simulator pages."""

import json
import re
from html import unescape
from pathlib import Path
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

from . import research

SITE = "https://kestrel-autonomy.com"
REPO = "https://github.com/Darthh/kestrel-autonomy"
TOOLS = {"live/index": "station", "live/lab": "lab", "live/pilot": "pilot", "live/vbat": "vbat", "live/beam": "beam", "live/nav": "nav", "live/validation": "validation"}
DATA = {
    "/live/recordings.json": "Recorded IMU drift by flight and five-second window",
    "/live/validation.json": "Earlier EuRoC replay experiments and reference measurements",
    "/live/aircraft.json": "Simulated aircraft and survey parameters",
}


def hosted_links(out: Path) -> None:
    """Cloudflare and the Windows app serve clean URLs. Local http.server needs the file names."""
    aliases = {}
    for loc in ET.parse(out / "sitemap.xml").iterfind("{*}url/{*}loc"):
        path = loc.text.removeprefix(SITE)
        aliases[path + ("index.html" if path.endswith("/") else ".html")] = path
    (out / "_redirects").write_text("".join(f"{old} {new} 308\n" for old, new in aliases.items()), encoding="utf8")
    for page in [*out.glob("*.html"), *out.glob("live/*.html"), *out.glob("live/studio.js")]:
        base = "/" + page.relative_to(out).as_posix()
        text = page.read_text(encoding="utf8")
        clean = re.sub(r'href="([^"?#]+\.html)(?=["?#])',
                       lambda m: 'href="' + aliases.get(urljoin(base, m[1]), m[1]), text)
        if clean != text:
            page.write_text(clean, encoding="utf8")


def sections(page: Path) -> dict[str, str]:
    """The guide and policies share a simple article of headings, paragraphs and links."""
    article = ET.fromstring(re.search(r"<article\b.*?</article>", page.read_text(encoding="utf8"), re.S)[0])
    result = {}
    for item in article:
        if item.tag == "h2":
            key = item.get("id", item.text)
            result[key] = "## " + item.text
        elif item.tag == "p":
            for link in item.iter("a"):
                url = urljoin(SITE, link.attrib["href"])
                if url.startswith(SITE + "/"):
                    url = url.removesuffix(".html")
                link.text = f"[{link.text}]({url})"
            result[key] += "\n\n" + " ".join("".join(item.itertext()).split())
    return result


def write_discovery(out: Path) -> None:
    articles = research.publish(out, SITE)
    guide = sections(out / "guide.html")
    report = json.loads((out / "live/recordings.json").read_text(encoding="utf8"))
    scores = [f"- {r['title']} ({r['windows']} windows) — {r['endpoint_rms'][0]:.2f} m"
              for r in report["rows"] if r["windows"]]
    guide["validation"] += "\n\nRecorded IMU, five-second horizontal RMS error\n\n" + "\n".join(scores)
    index = ["# Kestrel Autonomy", "", "> An open-source browser simulator for drone navigation without GPS.", "", "## Public pages", ""]
    texts = []
    headers = []
    for loc in ET.parse(out / "sitemap.xml").iterfind("{*}url/{*}loc"):
        url = loc.text
        path = url.removeprefix(SITE + "/")
        name = path + "index" if not path or path.endswith("/") else path
        page = out / f"{name}.html"
        html = page.read_text(encoding="utf8")
        if f'<link rel="canonical" href="{url}"' not in html or 'content="noindex' in html:
            raise ValueError(f"Sitemap entry {url} must be indexable and canonical")
        title = re.search(r"<title>(.*?)</title>", html)[1]
        desc = re.search(r'<meta name="description" content="([^"]+)"', html)[1]
        picture = {"live/lab": "lab", "live/pilot": "reaper", "live/beam": "detail", "live/nav": "nav"}.get(name, "station")
        image = f"{SITE}/live/assets/home/{picture}.webp"
        text_url = f"{SITE}/{name}.md"
        texts.append(text_url)
        index.append(f"- [{unescape(title)}]({url}) — {unescape(desc)} [Markdown]({text_url})")
        if name in TOOLS:
            content = guide[TOOLS[name]]
            fallback = (f'<noscript><p style="position:fixed;inset:0;z-index:10000;background:white;color:black;'
                        f'padding:2rem;font:18px/1.5 sans-serif;overflow:auto">{desc} The interactive simulator needs JavaScript. '
                        f'<a style="color:#1244ad;text-decoration:underline" href="../guide.html#{TOOLS[name]}">'
                        'Read the simulator guide</a></p></noscript>')
            html = re.sub("<body[^>]*>", lambda body: body[0] + "\n    " + fallback, html, count=1)
        elif name in articles:
            content = articles[name]
        elif name == "index":
            content = "\n\n".join(guide[key] for key in ("simulator", "research", "station", "lab"))
            content += f"\n\n[Complete simulator guide]({SITE}/guide)"
        elif name == "guide":
            content = "\n\n".join(guide.values())
        else:
            content = "\n\n".join(sections(page).values())
        (out / f"{name}.md").write_text(f"# {unescape(title)}\n\n<{url}>\n\n{content}\n", encoding="utf8")
        headers.append(f'/{name}.md\n  Link: <{url}>; rel="canonical"')

        website = {"@type": "WebSite", "@id": SITE + "/#website", "name": "Kestrel Autonomy", "url": SITE + "/"}
        data = {"@context": "https://schema.org", "@type": "WebPage", "url": url, "name": unescape(title),
                "description": unescape(desc), "image": image, "isPartOf": website, "inLanguage": "en"}
        if name in articles:
            study = research.STUDIES[name]
            author = {"@type": "Organization", "name": "Kestrel Autonomy", "url": SITE + "/"}
            data.update({"@type": "TechArticle", "headline": study.title, "author": author,
                         "datePublished": research.PUBLISHED.isoformat(), "isAccessibleForFree": True})
            data["about"] = {"@type": "Dataset", "name": research.DATASETS[study.dataset],
                             "description": research.DATASETS[study.dataset], "creator": author,
                             "license": REPO + "/blob/main/LICENSE",
                             "distribution": [{"@type": "DataDownload", "encodingFormat": mime,
                                               "contentUrl": f"{SITE}/results/{study.dataset}.{ext}"}
                                              for ext, mime in (("csv", "text/csv"), ("json", "application/json"))]}
        if name == "index" or (name in TOOLS and name != "live/validation"):
            data["mainEntity"] = {"@type": "WebApplication", "name": "Kestrel Autonomy" if name == "index" else title.split(" | ")[0],
                                  "url": url, "description": unescape(desc), "applicationCategory": "EducationalApplication",
                                  "operatingSystem": "Web browser", "isAccessibleForFree": True}
            if name == "index":
                website["sameAs"] = REPO
                website["alternateName"] = "Kestrel"
        if name == "live/validation":
            data["mainEntity"] = {"@type": "Dataset", "name": "Kestrel recorded IMU drift benchmarks",
                                  "description": unescape(desc), "url": url, "measurementTechnique": report["protocol"],
                                  "creator": {"@type": "Organization", "name": "Kestrel Autonomy", "url": SITE + "/"},
                                  # The scores are MIT; the tunnel traces come from NTNU recordings under BSD-3-Clause.
                                  "license": [REPO + "/blob/main/LICENSE", SITE + "/live/ntnu-notice.txt"],
                                  "distribution": {"@type": "DataDownload", "encodingFormat": "application/json",
                                                   "contentUrl": SITE + "/live/recordings.json"}}
        graph = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        tags = f'''  <meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">
  <link rel="alternate" type="text/markdown" href="{text_url}">
  <link rel="sitemap" type="application/xml" href="{SITE}/sitemap.xml">
  <link rel="describedby" type="text/plain" href="{SITE}/llms.txt">
  <meta property="og:site_name" content="Kestrel Autonomy">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{desc}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{image}">
  <meta name="twitter:card" content="summary_large_image">
  <script type="application/ld+json">{graph}</script>
'''
        page.write_text(html.replace("</head>", tags + "</head>", 1), encoding="utf8")

    headers.append('/\n  Link: </.well-known/api-catalog>; rel="api-catalog", </openapi.json>; rel="service-desc", '
                   '</.well-known/ai-agent.json>; rel="describedby"; type="application/json", '
                   '</llms.txt>; rel="describedby", </index.md>; rel="alternate"; type="text/markdown"')
    with (out / "_headers").open("a", encoding="utf8") as f:
        f.write("\n" + "\n".join(headers) + "\n")
    index.extend(["\n## Public data", *(f"- [{label}]({SITE}{path})" for path, label in DATA.items()),
                  f"- [Search the site]({SITE}/.well-known/search?q=GPS)", f"- [Source and documentation]({REPO})",
                  f"- [Sitemap]({SITE}/sitemap.xml)", f"- [Full text guide]({SITE}/llms-full.txt)",
                  "\n## Free read-only tools",
                  f"- [Agent manifest]({SITE}/.well-known/ai-agent.json) and [pricing]({SITE}/pricing.json)",
                  f"- [MCP tools and schemas]({SITE}/.well-known/mcp.json) — Streamable HTTP at {SITE}/mcp",
                  f"- [A2A agent card]({SITE}/.well-known/agent-card.json) — JSON-RPC at {SITE}/a2a",
                  f"- [OpenAPI]({SITE}/openapi.json) — public data and page search",
                  "\n## Content use", "Public pages are open to search, AI answers and training. Third-party materials retain their own licenses."])
    index.append("\n## Reproducible flight experiments")
    for key, label in research.DATASETS.items():
        index.append(f"- [{label}]({SITE}/results/{key}.json) [CSV]({SITE}/results/{key}.csv)")
    summary = "\n".join(index) + "\n"
    (out / "llms.txt").write_text(summary, encoding="utf8")
    full = [*guide.values(), *(f"# {research.STUDIES[name].title}\n\n<{SITE}/{name}>\n\n{text}" for name, text in articles.items())]
    (out / "llms-full.txt").write_text(summary + "\n" + "\n\n".join(full) + "\n", encoding="utf8")
    write_catalog(out, texts)


def write_catalog(out: Path, texts: list[str]) -> None:
    public = out / ".well-known"
    public.mkdir(exist_ok=True)
    api = SITE + "/openapi.json"
    docs = SITE + "/guide#agents"
    contact = {"name": "Kestrel Autonomy", "email": "patrick@feargreedflow.com", "url": SITE + "/"}
    pricing = {"model": "free", "currency": "USD", "price": 0, "unit": "request", "payableByAgent": False,
               "products": [{"id": name, "price": 0, "unit": "request"} for name in ("public-data", "mcp", "a2a")],
               "description": "No charge or API key for public data, MCP tools or A2A skills."}

    def save(file: Path, value: dict) -> None:
        file.write_text(json.dumps(value, indent=2) + "\n", encoding="utf8")

    def fields(**properties):
        return {"type": "object", "properties": properties, "required": list(properties)}

    def array(items):
        return {"type": "array", "items": items}

    text, number, integer = ({"type": kind} for kind in ("string", "number", "integer"))
    recording = fields(id=text, title=text, windows=integer, status=text, dataset=text)
    # A recording without eligible windows does not have an endpoint error.
    recording["properties"]["endpoint_rms"] = dict(array(number), description="Metres, in series order")
    outputs = {
        "/live/recordings.json": fields(protocol=text, seconds=number, series=array(text), rows=array(recording)),
        "/live/validation.json": fields(source=text, reference=text, seeds=integer, rows=array(
            fields(sequence=text, mode=text, filter=text, duration=number, rmse_h=number, max_h=number))),
        "/live/aircraft.json": fields(note=text, models=array(
            fields(id=text, name=text, summary=text, cruise_ms=number, lines=array(text)))),
    }
    paths, capabilities = {}, []

    def operation(path, name, label, output, media="application/json", **inputs):
        response = {"description": label, "content": {media: {"schema": output}}}
        params = [{"name": key, "in": "query", "required": True, "schema": value} for key, value in inputs.items()]
        paths[path] = {"get": {"summary": label, "operationId": name, "parameters": params, "responses": {"200": response}}}
        capabilities.append({"id": name, "name": name, "description": label, "method": "GET", "url": SITE + path,
                             "inputSchema": dict(fields(**inputs), additionalProperties=False), "outputSchema": output})

    for path, label in DATA.items():
        operation(path, "get_" + Path(path).stem, label, outputs[path])
    operation("/guide.md", "get_simulator_guide", "Read the simulator guide", text, "text/markdown")
    operation("/.well-known/search", "search_pages", "Find public pages by keyword", text, "text/markdown",
              q={"type": "string", "minLength": 1, "maxLength": 200, "examples": ["GPS"]})
    info = {"title": "Kestrel public flight data", "version": "1.1.0", "contact": contact,
            "description": pricing["description"], "termsOfService": SITE + "/terms-of-use"}
    save(out / "pricing.json", pricing)
    save(out / "openapi.json", {"openapi": "3.1.0", "info": info, "security": [],
                               "servers": [{"url": SITE}], "paths": paths})
    save(public / "api-catalog", {"linkset": [{"anchor": SITE + "/live/", "service-desc": [{"href": api, "type": "application/vnd.oai.openapi+json"}],
                                             "service-doc": [{"href": docs, "type": "text/html"}]}]})
    save(public / "ai-catalog.json", {"specVersion": "0.9", "host": {"displayName": "Kestrel Autonomy",
         "identifier": "kestrel-autonomy.com", "documentationUrl": docs},
         "entries": [{"identifier": "urn:air:kestrel-autonomy.com:openapi", "displayName": "Kestrel public flight data",
                      "type": "application/vnd.oai.openapi+json", "url": api}]})
    save(public / "ai-agent.json", {"name": "Kestrel Autonomy", "version": info["version"], "url": SITE + "/", "documentation": docs,
         "description": "Search the public drone simulator guide and read aircraft, GPS outage and IMU drift data.",
         "capabilities": capabilities, "contact": contact, "auth": {"type": "none", "required": False},
         "pricing": pricing, "pricingUrl": SITE + "/pricing.json",
         "rateLimit": {"maxRpcBodyBytes": 16384, "requestsPerMinute": 100,  # GUESTS in wrangler.jsonc
                       "policy": "Each address may ask 100 times a minute for pages, the search, MCP and A2A together. Data files do not count. "
                                 "Over that the answer is HTTP 429 with Retry-After."},
         "mcp": {"url": SITE + "/mcp", "transport": "streamable-http", "discovery": SITE + "/.well-known/mcp.json"},
         "a2a": {"endpoint": SITE + "/a2a", "protocolVersion": "1.0", "agentCard": SITE + "/.well-known/agent-card.json"},
         "llmsTxt": SITE + "/llms.txt", "llmsFullTxt": SITE + "/llms-full.txt", "sitemap": SITE + "/sitemap.xml",
         "openapi": api, "aiCatalog": SITE + "/.well-known/ai-catalog.json", "api": {"openapi": api, "catalog": SITE + "/.well-known/api-catalog"},
         "search": {"endpoint": SITE + "/.well-known/search?q={query}", "method": "GET", "contentType": "text/markdown"},
         "markdown": texts})
