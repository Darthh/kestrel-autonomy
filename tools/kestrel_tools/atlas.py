"""Decode the ground station's atlas photos into raw grey levels the simulator can read.

`map_source = atlas:<site>` makes the simulator's map-matching camera look at a site's real
aerial photo. It reads two raw 8-bit files that this writes next to the site's aerial.webp
(git-ignored, about 9 MB each, and left out of the published dashboard):

  aerial.gray  the photo in grey, one byte per pixel, row 0 at the north edge
  water.gray   on the same grid, 255 where the census maps water, 0 on land

For `camera_flight = 1` it also cuts what the drone's camera sees out of KestrelBeam's 2024 photos, where they
cover the site. They are sharper than the site's own photo and from another capture:

  camera.gray  4 km round the launch point in grey, 0.6 m per pixel (44 MB)
  camera.json  which of its pixels shows a point north and east of the launch point

Run python -m kestrel_tools.atlas [site ...] (all sites when none are named). The scenario
runner calls decode() itself before a run that needs a site. Requires Pillow.
"""

from __future__ import annotations

import argparse
import json
import math
import threading
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path

ATLAS = Path(__file__).resolve().parents[2] / "dashboard/live/assets/atlas"
CAMERA_REACH = 2000.0  # m from the launch point to each side of camera.gray
TILE, TILE_PIXELS = 1000.0, 1664  # of KestrelBeam's photos
_lock = threading.Lock()


def decode(site: str) -> Path:
    """Writes the site's aerial.gray and water.gray unless they are newer than their sources."""
    folder = ATLAS / site
    photo, water = folder / "aerial.webp", folder / "water.png"
    outputs = folder / "aerial.gray", folder / "water.gray"
    if not photo.exists():
        if all(p.exists() for p in outputs):  # place.py writes them itself
            return folder
        raise FileNotFoundError(f"no atlas site '{site}' in {ATLAS}")
    with _lock:  # the runner starts seeds in parallel threads
        newest = max(photo.stat().st_mtime, water.stat().st_mtime)
        if all(p.exists() and p.stat().st_mtime >= newest for p in outputs):
            return folder
        from PIL import Image

        with Image.open(photo) as im:
            grey = im.convert("L")
        with Image.open(water) as im:
            # The builder draws open water at alpha 63 and the shoreline brighter; land is clear.
            mask = im.getchannel("A").point(lambda a: 255 if a > 31 else 0)
        mask = mask.resize(grey.size, Image.Resampling.BILINEAR)
        for image, path in zip((grey, mask), outputs):
            path.write_bytes(image.tobytes())
    return folder


def degrees(lat: float) -> tuple[float, float]:
    """Metres in a degree north and a degree east on the ellipsoid, as AtlasSite::uv has them."""
    e2 = 6.6943799901413165e-3
    d = 1 - e2 * math.sin(math.radians(lat)) ** 2
    return math.radians(6378137.0) * (1 - e2) / d ** 1.5, math.radians(6378137.0) * math.cos(math.radians(lat)) / math.sqrt(d)


def decode_camera(site: str) -> Path | None:
    """Writes camera.gray and camera.json unless they are there. None where KestrelBeam has no photos."""
    import numpy as np
    from PIL import Image

    from .city import ASSETS, transverse

    folder = ATLAS / site
    raw, about = folder / "camera.gray", folder / "camera.json"
    with _lock:
        if raw.exists() and about.exists():
            return raw
        lat, lon = json.loads((folder / "site.json").read_text())["base"]
        for area in ("san-diego", "north-county"):
            meta = json.loads((ASSETS / area / "site.json").read_text())
            (width, height), (x0, y0) = meta["size"], transverse(*meta["base"], meta["base"][1])
            x, y = transverse(lat, lon, meta["base"][1])
            left, top = x - x0 + width / 2 - CAMERA_REACH, height / 2 - (y - y0) - CAMERA_REACH  # m from the north-west corner
            if min(left, top) >= 0 and left + 2 * CAMERA_REACH <= width and top + 2 * CAMERA_REACH <= height:
                break
        else:
            return None
        size = 2 * round(CAMERA_REACH / TILE * TILE_PIXELS)
        first = round(top / TILE * TILE_PIXELS), round(left / TILE * TILE_PIXELS)
        picture = np.zeros((size, size), np.uint8)

        def fill(place):
            row, col = place
            sharp, far = (ASSETS / area / f"{kind}-{row:02}{col:02}.avif" for kind in ("photo", "far"))
            if not far.exists():
                return  # open sea
            with Image.open(sharp if sharp.exists() else far) as im:
                tile = np.asarray(im.convert("L").resize((TILE_PIXELS, TILE_PIXELS), Image.Resampling.BICUBIC))
            r, c = row * TILE_PIXELS - first[0], col * TILE_PIXELS - first[1]
            r0, c0, r1, c1 = max(r, 0), max(c, 0), min(r + TILE_PIXELS, size), min(c + TILE_PIXELS, size)
            picture[r0:r1, c0:c1] = tile[r0 - r:r1 - r, c0 - c:c1 - c]

        reach = [range(f // TILE_PIXELS, (f + size - 1) // TILE_PIXELS + 1) for f in first]
        with ThreadPoolExecutor() as pool:
            list(pool.map(fill, product(*reach)))
        # Local metres to degrees as AtlasSite::uv does, then to the photos' transverse Mercator pixels.
        spots = np.array([(n, e) for n in np.linspace(-CAMERA_REACH, CAMERA_REACH, 7) for e in np.linspace(-CAMERA_REACH, CAMERA_REACH, 7)])
        north_degree, east_degree = degrees(lat)
        plane = np.array([transverse(lat + n / north_degree, lon + e / east_degree, meta["base"][1]) for n, e in spots])
        column = (plane[:, 0] - x0 + width / 2) / TILE * TILE_PIXELS - 0.5 - first[1]
        row = (height / 2 - (plane[:, 1] - y0)) / TILE * TILE_PIXELS - 0.5 - first[0]
        n, e = spots.T
        terms = np.column_stack([np.ones_like(n), n, e, n * e, n * n, e * e])
        fits = [np.linalg.lstsq(terms, pixel, rcond=None)[0] for pixel in (column, row)]
        assert max(np.abs(terms @ fit - pixel).max() for fit, pixel in zip(fits, (column, row))) < 0.05  # pixels
        raw.write_bytes(picture.tobytes())
        about.write_text(json.dumps({"cell": TILE / TILE_PIXELS, "column": fits[0].tolist(), "row": fits[1].tolist()}))
    return raw


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sites", nargs="*", help="site folders under dashboard/live/assets/atlas (default: all)")
    parser.add_argument("--observation", type=Path, help="second north-up image on the same grid")
    args = parser.parse_args()
    if args.observation:
        if len(args.sites) != 1 or Path(args.sites[0]).name != args.sites[0] or args.sites[0] in (".", ".."):
            parser.error("supply one atlas site for --observation")
        from PIL import Image

        folder = decode(args.sites[0])
        with Image.open(args.observation) as image, Image.open(folder / "aerial.webp") as ref:
            if image.size != ref.size:
                parser.error("observation dimensions must match aerial.webp")
            (folder / "observation.gray").write_bytes(image.convert("L").tobytes())
        return
    for site in args.sites or sorted(p.name for p in ATLAS.iterdir() if (p / "aerial.webp").exists()):
        print(decode(site))
        decode_camera(site)


if __name__ == "__main__":
    main()
