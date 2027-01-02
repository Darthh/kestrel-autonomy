"""The bundles that the site has the large maps' tiles in."""
import json
import struct

from kestrel_tools import bundles


def test_a_bundle_holds_its_tiles_in_order_and_the_page_is_told(tmp_path):
    source, out = tmp_path / "source/beam", tmp_path / "out/beam"
    for folder in (source, out):
        (folder / "hormuz").mkdir(parents=True)
    (source / "hormuz/site.json").write_text('{"up": 0}')
    tiles = {(3, 4): b"a", (3, 5): b"bcd", (5, 3): b"ef", (6, 3): b"g"}
    for (row, col), data in tiles.items():
        (source / f"hormuz/far-{row:03}{col:03}.avif").write_bytes(data)
    (out / "hormuz/far-009009.avif").write_bytes(b"from an older build")
    assert bundles.write(source, out) == 2
    n = bundles.BUNDLES["hormuz"]["far"]
    assert json.loads((out / "hormuz/site.json").read_text()) == {"up": 0, "bundles": bundles.BUNDLES["hormuz"]}
    found = {}
    for file in (out / "hormuz").glob("far-*.avif"):
        raw, top, left = file.read_bytes(), int(file.name[4:7]) * n, int(file.name[7:10]) * n
        at = 4 * n * n
        for k, size in enumerate(struct.unpack(f"<{n * n}I", raw[:at])):
            if size:
                found[top + k // n, left + k % n] = raw[at:at + size]
                at += size
        assert at == len(raw)
    assert found == tiles


def test_only_tiles_of_the_large_maps_are_left_to_the_bundles():
    names = ["far-001002.avif", "site.json", "whole.webp", "detail-000001.bin"]
    assert bundles.loose("x/beam/florida", names) == {"far-001002.avif"}
    assert bundles.loose("x/beam/san-diego", names) == set()
    assert bundles.loose("x/florida", names) == set()


def test_the_site_stays_under_cloudflares_limit():
    """20,000 files on the free plan. All but the two maps were 12,369 on January 2, 2027."""
    from kestrel_tools import runner
    source, count = runner.ROOT / "dashboard/live/assets/beam", 0
    for area, kinds in bundles.BUNDLES.items():
        names = [p.name for p in (source / area).iterdir()]
        loose = bundles.loose(str(source / area), names)
        groups = set()
        for name in loose:
            kind, row, col = name.split("-")[0], int(name.split("-")[1][:3]), int(name.split("-")[1][3:6])
            groups.add((kind, row // kinds[kind], col // kinds[kind]))
        count += len(names) - len(loose) + len(groups)
    assert count < 7300, count  # 331 left for everything else: another large map needs larger bundles first
