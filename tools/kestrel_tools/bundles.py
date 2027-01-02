"""Put the tiles of KestrelBeam's maps into bundles for the site: Cloudflare's free plan takes 20,000 files, and the four maps have some 31,000.
The repository keeps a file for each tile, so that a rebuilt square changes its own files only.

A bundle holds N x N files of a kind: first their sizes in 32-bit counts, 0 for one that is not there, and then the files. Its name counts in Ns.
One called "tile" holds the buildings and the photo of each of its tiles, first all of the one and then all of the other, as they are always
wanted together. beam-area.ts reads them, as the map's site.json tells it to."""

import json
import re
import struct
from pathlib import Path

PAIR = ("block", "far")
# The maps, and the files on each side of a bundle of each kind. Neighbours in one file make fewer files but load more than is in sight, which a
# slow line feels: San Diego's tiles are too large for it.
BUNDLES = {
    "san-diego": {"tile": 1, "detail": 2},
    "north-county": {"tile": 1, "detail": 2},
    "florida": {"tile": 2, "detail": 2, "photo": 2, "mid": 2},
    "hormuz": {"tile": 2, "detail": 2, "photo": 2, "mid": 4},
}


def groups(names: list[str], kinds: dict[str, int]) -> dict[str, dict[int, str]]:
    """The bundles of a map: under the name of each, the files in it by their number there."""
    made: dict[str, dict[int, str]] = {}
    for name in names:
        found = re.fullmatch(r"(photo|far|mid|block|detail)-(\d{4}|\d{6})\.(avif|bin)", name)
        if not found:
            continue
        kind, digits, end = found.groups()
        whole = "tile" if "tile" in kinds and kind in PAIR else kind
        if whole not in kinds:
            continue
        n, wide = kinds[whole], len(digits) // 2
        row, col = int(digits[:wide]), int(digits[wide:])
        place = PAIR.index(kind) * n * n if whole == "tile" else 0
        made.setdefault(f"{whole}-{row // n:0{wide}}{col // n:0{wide}}.{'bin' if whole == 'tile' else end}", {})[place + row % n * n + col % n] = name
    return made


def loose(folder: str, names: list[str]) -> set[str]:
    """For shutil.copytree: the files that go into bundles instead."""
    path = Path(folder)
    kinds = BUNDLES.get(path.name, {}) if path.parent.name == "beam" else {}
    return {name for files in groups(names, kinds).values() for name in files.values()}


def write(source: Path, out: Path) -> int:
    """Bundle the tiles of every map under `source` into the same folders under `out`. Returns how many bundles there are."""
    count = 0
    for area, kinds in BUNDLES.items():
        if not (source / area / "site.json").exists():
            continue
        names = {file.name for file in (source / area).iterdir()}
        made = groups(sorted(names), kinds)
        for old in (out / area).iterdir():
            if old.name not in made and old.name not in names - {name for files in made.values() for name in files.values()}:
                old.unlink()  # from an older build
        for name, files in made.items():
            kind = name.split("-")[0]
            size = kinds[kind] ** 2 * (len(PAIR) if kind == "tile" else 1)
            parts = [(source / area / files[k]).read_bytes() if k in files else b"" for k in range(size)]
            (out / area / name).write_bytes(struct.pack(f"<{size}I", *map(len, parts)) + b"".join(parts))
        meta = json.loads((source / area / "site.json").read_text(encoding="utf-8"))
        (out / area / "site.json").write_text(json.dumps({**meta, "bundles": kinds}), encoding="utf-8", newline="\n")
        count += len(made)
    return count
