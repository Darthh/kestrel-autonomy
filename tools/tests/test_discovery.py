import json
import re
import shutil
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET

from kestrel_tools import dashboard, discovery


def test_public_pages(tmp_path):
    for folder in ("", "live"):
        (tmp_path / folder).mkdir(exist_ok=True)
        for page in (dashboard.WEB_DIR / folder).glob("*.html"):
            shutil.copy(page, tmp_path / folder)
    shutil.copy(dashboard.WEB_DIR / "sitemap.xml", tmp_path)
    shutil.copy(dashboard.runner.ROOT / "docs/results/recordings.json", tmp_path / "live")
    discovery.write_discovery(tmp_path)
    robots = RobotFileParser()
    robots.parse((dashboard.WEB_DIR / "robots.txt").read_text().splitlines())
    assert robots.site_maps() == [discovery.SITE + "/sitemap.xml"]
    urls = [e.text for e in ET.parse(tmp_path / "sitemap.xml").iterfind("{*}url/{*}loc")]
    public = set()
    for html in tmp_path.rglob("*.html"):
        if html.name in ("404.html", "sign-in.html", "monte-carlo.html"):
            assert not html.with_suffix(".md").exists()
            continue
        path = html.relative_to(tmp_path).as_posix().removesuffix("index.html").removesuffix(".html")
        url = discovery.SITE + "/" + path
        public.add(url)
        for bot in ("Googlebot", "Bingbot", "OAI-SearchBot", "Claude-SearchBot", "PerplexityBot", "GPTBot", "OtherBot"):
            assert robots.can_fetch(bot, url)
        page = html.read_text(encoding="utf8")
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page)[1])
        assert schema["url"] == url and schema["description"]
        if path == "live/validation":
            assert schema["mainEntity"]["creator"]["name"] and schema["mainEntity"]["license"]  # Search Console asks for both
        assert url in html.with_suffix(".md").read_text(encoding="utf8")
        assert f"]({url})" in (tmp_path / "llms.txt").read_text(encoding="utf8")
    assert sorted(public) == sorted(urls)
    for name, section in discovery.TOOLS.items():
        page = (tmp_path / f"{name}.html").read_text(encoding="utf8")
        assert re.search(rf'<body[^>]*>\s*<noscript>.*href="\.\./guide\.html#{section}"', page), f"{name} says nothing without JavaScript"
    catalog = json.loads((tmp_path / ".well-known/ai-agent.json").read_text(encoding="utf8"))
    assert len(catalog["markdown"]) == len(urls)
    assert "Runehamar" in (tmp_path / "llms-full.txt").read_text(encoding="utf8")
    assert catalog["auth"]["required"] is False
    assert catalog["contact"]["email"] in (tmp_path / "index.html").read_text(encoding="utf8")
    assert catalog["pricing"] == json.loads((tmp_path / "pricing.json").read_text(encoding="utf8"))
    assert catalog["pricing"]["price"] == 0
    assert all(item["price"] == 0 for item in catalog["pricing"]["products"])
    assert catalog["rateLimit"]["maxRpcBodyBytes"] == 16 * 1024
    assert catalog["mcp"]["url"] == discovery.SITE + "/mcp"
    assert catalog["mcp"]["discovery"] == discovery.SITE + "/.well-known/mcp.json"
    assert catalog["a2a"]["agentCard"] == discovery.SITE + "/.well-known/agent-card.json"
    spec = json.loads((tmp_path / "openapi.json").read_text(encoding="utf8"))
    assert set(spec["paths"]) == set(discovery.DATA) | {"/guide.md", "/.well-known/search"}
    for capability in catalog["capabilities"]:
        path = capability["url"].removeprefix(discovery.SITE)
        op = spec["paths"][path]["get"]
        assert op["operationId"] == capability["id"] == capability["name"]
        assert capability["inputSchema"]["required"] == [p["name"] for p in op["parameters"]]
        assert capability["outputSchema"] == next(iter(op["responses"]["200"]["content"].values()))["schema"]
        if path in discovery.DATA:
            assert capability["outputSchema"]["required"]

    discovery.hosted_links(tmp_path)
    rules = (tmp_path / "_redirects").read_text().splitlines()
    assert "/index.html / 308" in rules
    assert "/live/validation.html /live/validation 308" in rules
    home = (tmp_path / "index.html").read_text(encoding="utf8")
    assert 'href="/live/validation"' in home and 'href="/live/lab#demo"' in home
    assert 'href="sign-in.html"' in home
    for policy in ("privacy-policy", "terms-of-use"):
        html = (tmp_path / f"{policy}.html").read_text(encoding="utf8")
        assert 'href="/"' in html and ".html" not in html
