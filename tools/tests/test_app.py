"""The Windows app's data file, and the heads of the pages (tools/tests/app.test.ts runs the app itself)."""

import zipfile

from kestrel_tools import app, dashboard


def test_the_site_goes_into_one_uncompressed_file(tmp_path):
    site = tmp_path / "site"
    for name in ("live/index.html", "live/kestrel_live.wasm", "live/station.js", "live/assets/home/film.mp4", "live/assets/a.bin"):
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        (site / name).write_bytes(b"x" * 100)
    (tmp_path / "Kestrel.exe").write_bytes(b"MZ")
    assert app.main(["--exe", str(tmp_path / "Kestrel.exe"), "--site", str(site), "--out", str(tmp_path / "out")]) == 0
    with zipfile.ZipFile(tmp_path / "out" / "site.zip") as z:
        assert sorted(z.namelist()) == ["live/assets/a.bin", "live/index.html", "live/kestrel_live.wasm", "live/station.js"]
        assert all(i.compress_type == zipfile.ZIP_STORED and i.file_size == 100 for i in z.infolist())


def test_a_page_names_every_module_it_leads_to(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    page = live / "index.html"
    page.write_text('<html>\n  <head>\n    <script type="module" src="../gate.js"></script>\n  </head>\n  <script type="module" src="a.js"></script>\n</html>\n', encoding="utf-8")
    (tmp_path / "gate.js").write_text('import { x } from "./shared.js";\n', encoding="utf-8")
    (tmp_path / "shared.js").write_text("export const x = 1;\n", encoding="utf-8")
    (live / "a.js").write_text('import { b,\n  c } from "./b.js";\nconst late = () => import("./late.js");\n', encoding="utf-8")
    (live / "b.js").write_text('export { d } from "./d.js";\nimport "./a.js"; // in a circle\n', encoding="utf-8")
    (live / "d.js").write_text("export const d = 1;\n", encoding="utf-8")
    dashboard._announce_modules(page)
    html = page.read_text(encoding="utf-8")
    named = [line.split('"')[3] for line in html.splitlines() if "modulepreload" in line]
    assert sorted(named) == ["../gate.js", "../shared.js", "a.js", "b.js", "d.js"]
    assert html.index("modulepreload") < html.index("</head>")
