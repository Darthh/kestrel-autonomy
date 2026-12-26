"""Decode the ground station's atlas photos into raw grey levels the simulator can read.

`map_source = atlas:<site>` makes the simulator's map-matching camera look at a site's real
aerial photo. It reads two raw 8-bit files that this writes next to the site's aerial.webp
(git-ignored, about 9 MB each, and left out of the published dashboard):

  aerial.gray  the photo in grey, one byte per pixel, row 0 at the north edge
  water.gray   on the same grid, 255 where the census maps water, 0 on land

Run python -m kestrel_tools.atlas [site ...] (all sites when none are named). The scenario
runner calls decode() itself before a run that needs a site. Requires Pillow.
Wheels contain the decoded files for Mission Bay and need no writable data folder.
"""

from __future__ import annotations

import argparse
import re
import threading
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent
_INSTALLED = (_PACKAGE / "bin").is_dir()
ATLAS = _PACKAGE / "atlas" if _INSTALLED else _PACKAGE.parents[1] / "dashboard/live/assets/atlas"
_lock = threading.Lock()


def decode(site: str, *, output: Path | None = None) -> Path:
    """Return the ready-to-read site, decoding the images in source builds."""
    if not re.fullmatch("[a-z0-9-]+", site):  # same site grammar as src/scenario.cpp
        raise ValueError(f"invalid atlas site {site!r}")
    folder = ATLAS / site
    target = folder if output is None else output / site
    outputs = target / "aerial.gray", target / "water.gray"
    if _INSTALLED:
        if output is not None:
            raise ValueError("decoding to a separate folder requires a source checkout")
        if all(p.is_file() for p in outputs):
            return folder
        raise FileNotFoundError(f"no bundled atlas site '{site}' in {ATLAS}")
    photo, water = folder / "aerial.webp", folder / "water.png"
    if not photo.exists():
        raise FileNotFoundError(f"no atlas site '{site}' in {ATLAS}")
    with _lock:  # the runner starts seeds in parallel threads
        newest = max(photo.stat().st_mtime, water.stat().st_mtime)
        if output is None and all(p.exists() and p.stat().st_mtime >= newest for p in outputs):
            return target
        from PIL import Image

        with Image.open(photo) as im:
            grey = im.convert("L")
        with Image.open(water) as im:
            # The builder draws open water at alpha 63 and the shoreline brighter; land is clear.
            mask = im.getchannel("A").point(lambda a: 255 if a > 31 else 0)
        mask = mask.resize(grey.size, Image.Resampling.BILINEAR)
        target.mkdir(parents=True, exist_ok=True)
        for image, path in zip((grey, mask), outputs):
            path.write_bytes(image.tobytes())
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sites", nargs="*", help="site folders under dashboard/live/assets/atlas (default: all)")
    parser.add_argument("--output", type=Path, help="stage decoded files under this directory for packaging")
    parser.add_argument("--observation", type=Path, help="second north-up image on the same grid")
    args = parser.parse_args()
    if args.observation:
        if _INSTALLED or args.output:
            parser.error("--observation requires decoding in place in a source checkout")
        if len(args.sites) != 1 or Path(args.sites[0]).name != args.sites[0] or args.sites[0] in (".", ".."):
            parser.error("supply one atlas site for --observation")
        from PIL import Image

        folder = decode(args.sites[0])
        with Image.open(args.observation) as image, Image.open(folder / "aerial.webp") as ref:
            if image.size != ref.size:
                parser.error("observation dimensions must match aerial.webp")
            (folder / "observation.gray").write_bytes(image.convert("L").tobytes())
        return
    for site in args.sites or sorted(p.name for p in ATLAS.iterdir() if (p / "site.json").exists()):
        print(decode(site, output=args.output))


if __name__ == "__main__":
    main()
