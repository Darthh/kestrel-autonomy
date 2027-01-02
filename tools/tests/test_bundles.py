"""The bundles that the site has the maps' tiles in."""
import json
import struct

from kestrel_tools import bundles


def read(file, count):
    """The files in a bundle, by their number."""
    raw, at, found = file.read_bytes(), 4 * count, {}
    for k, size in enumerate(struct.unpack(f"<{count}I", raw[:at])):
        if size:
            found[k] = raw[at:at + size]
            at += size
    assert at == len(raw)
    return found


def test_a_bundle_holds_its_tiles_in_order_and_the_page_is_told(tmp_path):
    source, out = tmp_path / "source/beam", tmp_path / "out/beam"
    for folder in (source, out):
        (folder / "hormuz").mkdir(parents=True)
    (source / "hormuz/site.json").write_text('{"up": 0}')
    (source / "hormuz/city.bin").write_bytes(b"city")
    (out / "hormuz/city.bin").write_bytes(b"city")
    for name, data in {"far-004004.avif": b"a", "far-004005.avif": b"bcd", "block-005004.bin": b"ef", "block-006003.bin": b"g", "photo-005005.avif": b"hi"}.items():
        (source / f"hormuz/{name}").write_bytes(data)
    (out / "hormuz/far-009009.avif").write_bytes(b"from an older build")
    (out / "hormuz/far-004004.avif").write_bytes(b"from an older build")
    assert bundles.write(source, out) == 3
    assert sorted(p.name for p in (out / "hormuz").iterdir()) == ["city.bin", "photo-002002.avif", "site.json", "tile-002002.bin", "tile-003001.bin"]
    assert json.loads((out / "hormuz/site.json").read_text()) == {"up": 0, "bundles": bundles.BUNDLES["hormuz"]}
    # Four blocks, row by row, then the four photos of the same tiles.
    assert read(out / "hormuz/tile-002002.bin", 8) == {2: b"ef", 4: b"a", 5: b"bcd"}
    assert read(out / "hormuz/tile-003001.bin", 8) == {1: b"g"}
    assert read(out / "hormuz/photo-002002.avif", 4) == {3: b"hi"}


def test_san_diego_keeps_a_file_for_each_tile_and_each_sharp_photo():
    names = ["block-0102.bin", "far-0102.avif", "photo-0102.avif", "detail-0203.bin", "site.json", "whole.webp"]
    assert bundles.groups(names, bundles.BUNDLES["san-diego"]) == {"tile-0102.bin": {0: "block-0102.bin", 1: "far-0102.avif"}, "detail-0101.bin": {1: "detail-0203.bin"}}
    assert bundles.loose("x/beam/san-diego", names) == {"block-0102.bin", "far-0102.avif", "detail-0203.bin"}
    assert bundles.loose("x/san-diego", names) == set()


def test_the_site_stays_far_under_cloudflares_limit():
    """20,000 files on the free plan. All but the four maps were 1,391 on January 2, 2027."""
    from kestrel_tools import runner
    source, count = runner.ROOT / "dashboard/live/assets/beam", 0
    for area, kinds in bundles.BUNDLES.items():
        names = [p.name for p in (source / area).iterdir()]
        count += len(names) - len(bundles.loose(str(source / area), names)) + len(bundles.groups(names, kinds))
    assert count < 11_500, count
