"""Publish static search metadata and text versions of the public simulator pages."""

import json
import re
from html import unescape
from pathlib import Path
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

SITE = "https://kestrel-autonomy.com"
REPO = "https://github.com/Darthh/kestrel-autonomy"
TOOLS = {"live/index": "station", "live/lab": "lab", "live/pilot": "pilot", "live/beam": "beam", "live/validation": "validation"}
DATA = {
    "/live/recordings.json": "Recorded IMU drift by flight and five-second window",
    "/live/validation.json": "Earlier EuRoC replay experiments and reference measurements",
    "/live/aircraft.json": "Simulated aircraft and survey parameters",
}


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
                link.text = f'[{link.text}]({urljoin(SITE, link.attrib["href"])})'
            result[key] += "\n\n" + " ".join("".join(item.itertext()).split())
    return result


def write_discovery(out: Path) -> None:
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
        picture = {"live/lab": "lab", "live/pilot": "reaper", "live/beam": "detail"}.get(name, "station")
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
            html = html.replace("<body>", "<body>\n    " + fallback, 1)
        elif name == "index":
            content = "\n\n".join(guide[key] for key in ("simulator", "station", "lab"))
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
                   '</llms.txt>; rel="describedby", </index.md>; rel="alternate"; type="text/markdown"')
    with (out / "_headers").open("a", encoding="utf8") as f:
        f.write("\n" + "\n".join(headers) + "\n")
    index.extend(["\n## Public data", *(f"- [{label}]({SITE}{path})" for path, label in DATA.items()),
                  f"- [Search the site]({SITE}/.well-known/search?q=GPS)", f"- [Source and documentation]({REPO})",
                  f"- [Sitemap]({SITE}/sitemap.xml)", f"- [Full text guide]({SITE}/llms-full.txt)",
                  "\n## Content use", "Public pages are open to search, AI answers and training. Third-party materials retain their own licenses."])
    summary = "\n".join(index) + "\n"
    (out / "llms.txt").write_text(summary, encoding="utf8")
    (out / "llms-full.txt").write_text(summary + "\n" + "\n\n".join(guide.values()) + "\n", encoding="utf8")
    write_catalog(out, texts)


def write_catalog(out: Path, texts: list[str]) -> None:
    public = out / ".well-known"
    public.mkdir(exist_ok=True)
    api = SITE + "/openapi.json"
    docs = SITE + "/guide"

    def save(file: Path, value: dict) -> None:
        file.write_text(json.dumps(value, indent=2) + "\n", encoding="utf8")

    paths = {}
    for path, label in DATA.items():
        response = {"description": label, "content": {"application/json": {"schema": {"type": "object"}}}}
        paths[path] = {"get": {"summary": label, "responses": {"200": response}}}
    save(out / "openapi.json", {"openapi": "3.1.0", "info": {"title": "Kestrel public flight data", "version": "1.0.0"},
                               "servers": [{"url": SITE}], "paths": paths})
    save(public / "api-catalog", {"linkset": [{"anchor": SITE + "/live/", "service-desc": [{"href": api, "type": "application/vnd.oai.openapi+json"}],
                                             "service-doc": [{"href": docs, "type": "text/html"}]}]})
    save(public / "ai-catalog.json", {"specVersion": "0.9", "host": {"displayName": "Kestrel Autonomy",
         "identifier": "kestrel-autonomy.com", "documentationUrl": docs},
         "entries": [{"identifier": "urn:air:kestrel-autonomy.com:openapi", "displayName": "Kestrel public flight data",
                      "type": "application/vnd.oai.openapi+json", "url": api}]})
    save(public / "ai-agent.json", {"name": "Kestrel Autonomy", "url": SITE + "/", "documentation": docs,
         "llmsTxt": SITE + "/llms.txt", "llmsFullTxt": SITE + "/llms-full.txt", "sitemap": SITE + "/sitemap.xml",
         "aiCatalog": SITE + "/.well-known/ai-catalog.json", "api": {"openapi": api, "catalog": SITE + "/.well-known/api-catalog"},
         "search": {"endpoint": SITE + "/.well-known/search?q={query}", "method": "GET", "contentType": "text/markdown"},
         "markdown": texts})
