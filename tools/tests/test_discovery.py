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
        if html.name in ("sign-in.html", "monte-carlo.html"):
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
        assert url in html.with_suffix(".md").read_text(encoding="utf8")
        assert f"]({url})" in (tmp_path / "llms.txt").read_text(encoding="utf8")
    assert sorted(public) == sorted(urls)
    catalog = json.loads((tmp_path / ".well-known/ai-agent.json").read_text(encoding="utf8"))
    assert len(catalog["markdown"]) == len(urls)
    assert "Runehamar" in (tmp_path / "llms-full.txt").read_text(encoding="utf8")
