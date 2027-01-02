"""Put the tiles of the large maps into bundles for the site: Cloudflare's free plan takes 20,000 files, and Florida Sim and Hormuz Sim alone have
17,000. The repository keeps a file for each tile, so that a rebuilt square changes its own files only.

A bundle holds N x N files of a kind: first their sizes in 32-bit counts, 0 for one that is not there, and then the files. Its name counts in Ns.
beam-area.ts reads them, as the map's site.json tells it to."""

import json
import re
import struct
from pathlib import Path

# The maps, and the files on each side of a bundle of each kind: as few files as can be without loading much that is not wanted.
BUNDLES = {
    "florida": {"photo": 2, "far": 3, "mid": 2, "block": 3},
    "hormuz": {"photo": 2, "far": 3, "mid": 4, "block": 3, "detail": 2},
}
NAME = re.compile(r"(photo|far|mid|block|detail)-(\d{3})(\d{3})\.(avif|bin)")


def loose(folder: str, names: list[str]) -> set[str]:
    """For shutil.copytree: the files that go into bundles instead."""
    path = Path(folder)
    kinds = BUNDLES.get(path.name, {}) if path.parent.name == "beam" else {}
    return {name for name in names if (found := NAME.fullmatch(name)) and found[1] in kinds}


def write(source: Path, out: Path) -> int:
    """Bundle the tiles of every large map under `source` into the same folders under `out`. Returns how many bundles there are."""
    count = 0
    for area, kinds in BUNDLES.items():
        if not (source / area / "site.json").exists():
            continue
        groups: dict[str, dict[int, Path]] = {}
        for file in sorted((source / area).iterdir()):
            found = NAME.fullmatch(file.name)
            if found and found[1] in kinds:
                n, row, col = kinds[found[1]], int(found[2]), int(found[3])
                groups.setdefault(f"{found[1]}-{row // n:03}{col // n:03}.{found[4]}", {})[row % n * n + col % n] = file
        for old in (out / area).iterdir():
            if (found := NAME.fullmatch(old.name)) and found[1] in kinds and old.name not in groups:
                old.unlink()
        for name, files in groups.items():
            n = kinds[name.split("-")[0]]
            parts = [files[k].read_bytes() if k in files else b"" for k in range(n * n)]
            (out / area / name).write_bytes(struct.pack(f"<{n * n}I", *map(len, parts)) + b"".join(parts))
        meta = json.loads((source / area / "site.json").read_text(encoding="utf-8"))
        (out / area / "site.json").write_text(json.dumps({**meta, "bundles": kinds}), encoding="utf-8", newline="\n")
        count += len(groups)
    return count
