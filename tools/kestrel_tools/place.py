"""Any place on Earth as ground to fly over: real hills, a satellite map for the drone, and a photo for its camera.

    python -m kestrel_tools.place zermatt 46.0207 7.7491
    python -m kestrel_tools.place yosemite 37.7390 -119.5850
    python -m kestrel_tools.place farm 48.8000 2.1000 --photo farm.png --bounds 2.07 48.78 2.13 48.82

The latitude and longitude are the launch point. The place goes to dashboard/live/assets/atlas/place-NAME, which Git
ignores, and a scenario flies there with `map_source = atlas:place-NAME`. It reaches 5 km to every side.

  Hills   everywhere, about 30 m from one measurement to the next: Terrain Tiles on AWS (SRTM, 3DEP, EU-DEM and others)
  Map     everywhere, 10 m per pixel: Sentinel-2 cloudless 2016 by EOX, what `map_nav` compares its pictures with
  Water   sea, lakes and wide rivers, 30 m per pixel: where the Global Surface Water map of the EU's JRC saw it most of the time
  Photo   0.6 m per pixel, what the camera of `camera_flight` sees: NAIP in the contiguous United States, your own elsewhere.
          It has to reach 2 km from the launch point to every side; --bounds are its west, south, east and north edges.

Requires numpy and Pillow.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from .atlas import ATLAS, CAMERA_REACH, degrees

EARTH = 6378137.0
REACH = 5000.0          # m from the launch point to each side
SAMPLES, MAP = 1025, 2048  # heights and map pixels per side
PHOTO, PARTS = 6656, 4  # pixels of the camera's photo per side, fetched in 4 x 4 parts
HILLS = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
SATELLITE = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg"
WATER = "https://storage.googleapis.com/global-surface-water/tiles2021/occurrence/{z}/{x}/{y}.png"
NAIP = ("https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer/exportImage"
        "?bbox={},{},{},{}&bboxSR=3857&imageSR=3857&size={},{}&format=jpg&f=image")
CREDITS = {
    "hills": "Terrain Tiles, https://registry.opendata.aws/terrain-tiles (sources: https://github.com/tilezen/joerd/blob/master/docs/attribution.md)",
    "map": "Sentinel-2 cloudless - https://s2maps.eu by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2016 & 2017), CC BY 4.0",
    "water": "Global Surface Water 1984-2021, https://global-surface-water.appspot.com (source: EC JRC/Google)",
    "naip": "USDA NAIP, from The National Map of the U.S. Geological Survey",
}


def mercator(lat: float, lon: float) -> tuple[float, float]:
    """Web Mercator metres, east and north."""
    return EARTH * math.radians(lon), EARTH * math.asinh(math.tan(math.radians(lat)))


def around(lat: float, lon: float, reach: float) -> tuple[float, float, float, float]:
    """West, south, east and north of a square, Web Mercator metres, that holds `reach` metres of ground to every side."""
    x, y = mercator(lat, lon)
    half = 1.01 * reach / math.cos(math.radians(lat))  # the ellipsoid is not quite the sphere of the map
    return x - half, y - half, x + half, y + half


def fetch(address: str) -> bytes:
    for attempt in range(4):  # the photo service gives up under load now and then
        try:
            with urllib.request.urlopen(address, timeout=120) as reply:
                return reply.read()
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == 3:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
        time.sleep(3 * (attempt + 1))
    raise AssertionError


def mosaic(address: str, zoom: int, bounds, decode) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """The map tiles that cover the bounds, each through `decode`, and where in them the bounds lie (left, top, right, bottom)."""
    count, half = 2**zoom, math.pi * EARTH
    west, north, east, south = ((v + half) / (2 * half) * count for v in (bounds[0], -bounds[3], bounds[2], -bounds[1]))
    columns, rows = range(math.floor(west), math.ceil(east)), range(math.floor(north), math.ceil(south))
    with ThreadPoolExecutor(8) as pool:
        tiles = list(pool.map(lambda place: decode(fetch(address.format(z=zoom, x=place[1] % count, y=place[0]))), [(r, c) for r in rows for c in columns]))
    size = tiles[0].shape[0]
    whole = np.block([[tiles[i * len(columns) + j] for j in range(len(columns))] for i in range(len(rows))])
    return whole, tuple(size * (v - start) for v, start in ((west, columns[0]), (north, rows[0]), (east, columns[0]), (south, rows[0])))


def heights(data: bytes) -> np.ndarray:
    """Terrarium: metres in three bytes."""
    r, g, b = np.moveaxis(np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), np.float32), -1, 0)
    return r * 256 + g + b / 256 - 32768


def wet(data: bytes) -> np.ndarray:
    """The water map runs from red, where water was seen now and then, to blue, where it always stood. It is clear where there was none."""
    red, _, blue, seen = np.moveaxis(np.asarray(Image.open(io.BytesIO(data)).convert("RGBA")), -1, 0)
    return np.uint8((seen > 0) & (blue > red)) * 255


def grey(data: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(data)).convert("L"))


def cut(picture: np.ndarray, box, size: int) -> np.ndarray:
    return np.asarray(Image.fromarray(picture).resize((size, size), Image.Resampling.BICUBIC, box=box))


def naip(bounds) -> np.ndarray | None:
    """The photo of a square, or None where NAIP has none."""
    west, south, east, north = bounds
    corner, other = mercator(24.0, -125.0), mercator(50.0, -66.0)  # the contiguous states; elsewhere it takes a minute to say no
    if west < corner[0] or south < corner[1] or east > other[0] or north > other[1]:
        return None
    part, step = PHOTO // PARTS, (east - west) / PARTS

    def one(place):
        row, col = place
        return grey(fetch(NAIP.format(west + col * step, north - (row + 1) * step, west + (col + 1) * step, north - row * step, part, part)))

    if np.ptp(one((PARTS // 2, PARTS // 2))) < 10:
        return None
    with ThreadPoolExecutor(4) as pool:
        parts = list(pool.map(one, [(r, c) for r in range(PARTS) for c in range(PARTS)]))
    return np.block([[parts[r * PARTS + c] for c in range(PARTS)] for r in range(PARTS)])


def own_photo(file: Path, edges, bounds) -> np.ndarray:
    (west, south), (east, north) = (mercator(lat, lon) for lon, lat in (edges[:2], edges[2:]))
    if not (west <= bounds[0] and south <= bounds[1] and east >= bounds[2] and north >= bounds[3]):
        raise ValueError(f"the photo has to reach {CAMERA_REACH / 1000:.0f} km from the launch point to every side")
    with Image.open(file) as image:
        width, height, picture = *image.size, np.asarray(image.convert("L"))
    box = ((bounds[0] - west) / (east - west) * width, (north - bounds[3]) / (north - south) * height,
           (bounds[2] - west) / (east - west) * width, (north - bounds[1]) / (north - south) * height)
    return cut(picture, box, PHOTO)


def camera_grid(lat: float, lon: float, bounds) -> dict:
    """camera.json: the pixel that shows a point so many metres north and east of the launch point, as PhotoGround has it."""
    north_degree, east_degree = degrees(lat)
    n, e = (v.ravel() for v in np.meshgrid(*[np.linspace(-CAMERA_REACH, CAMERA_REACH, 7)] * 2, indexing="ij"))
    plane = np.array([mercator(lat + a / north_degree, lon + b / east_degree) for a, b in zip(n, e)])
    width = bounds[2] - bounds[0]
    column, row = (plane[:, 0] - bounds[0]) / width * PHOTO - 0.5, (bounds[3] - plane[:, 1]) / width * PHOTO - 0.5
    terms = np.column_stack([np.ones_like(n), n, e, n * e, n * n, e * e])
    fits = [np.linalg.lstsq(terms, pixel, rcond=None)[0] for pixel in (column, row)]
    return {"cell": width * math.cos(math.radians(lat)) / PHOTO, "column": fits[0].tolist(), "row": fits[1].tolist()}


def build(name: str, lat: float, lon: float, photo: Path | None = None, edges=None) -> Path:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        raise ValueError("a name has small letters, digits and hyphens only")
    if not (abs(lat) <= 80 and abs(lon) <= 180):
        raise ValueError("the latitude must be within 80 degrees of the equator, and the longitude within 180")
    bounds, view = around(lat, lon, REACH), around(lat, lon, CAMERA_REACH)
    whole, box = mosaic(HILLS, 13, bounds, heights)
    ground = cut(whole, box, SAMPLES)
    base = float(ground[SAMPLES // 2, SAMPLES // 2])
    relative = np.rint(10 * (ground - base))  # decimetres from the launch point: the highest mountains would not fit otherwise
    if np.abs(relative).max() > 32767:
        raise ValueError("the ground here rises or falls by more than 3,276 m within 5 km")
    # Heights do not tell: some of the Netherlands lies below the sea, and some of the sea shows its floor.
    try:
        water, shore = mosaic(WATER, 13, bounds, wet)
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise
        water, shore = np.uint8(whole <= 0) * 255, box  # the map ends at 78 degrees north
    picture, box = mosaic(SATELLITE, 14, bounds, grey)
    if photo:
        seen, credit = own_photo(photo, edges, view), str(photo.name)
    else:
        seen, credit = naip(view), CREDITS["naip"]

    folder = ATLAS / f"place-{name}"
    folder.mkdir(exist_ok=True)
    relative.astype("<i2").tofile(folder / "height.i16")
    (folder / "aerial.gray").write_bytes(cut(picture, box, MAP).tobytes())
    (folder / "water.gray").write_bytes(np.asarray(Image.fromarray(water).resize((MAP, MAP), Image.Resampling.BILINEAR, box=shore)).tobytes())
    for file in ("camera.gray", "camera.json"):
        (folder / file).unlink(missing_ok=True)
    if seen is not None:
        (folder / "camera.gray").write_bytes(seen.tobytes())
        (folder / "camera.json").write_text(json.dumps(camera_grid(lat, lon, view)))
    (folder / "site.json").write_text(json.dumps({
        "base": [lat, lon], "bounds3857": bounds, "samples": SAMPLES, "minM": math.floor(ground.min()), "maxM": math.ceil(ground.max()), "launchM": round(base, 1),
        "sources": [CREDITS["hills"], CREDITS["map"], CREDITS["water"], *([credit] if seen is not None else [])]}, indent=2) + "\n")
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name")
    parser.add_argument("latitude", type=float)
    parser.add_argument("longitude", type=float)
    parser.add_argument("--photo", type=Path, help="a picture from straight above, north up")
    parser.add_argument("--bounds", type=float, nargs=4, metavar=("WEST", "SOUTH", "EAST", "NORTH"), help="its edges, degrees")
    args = parser.parse_args(argv)
    if (args.photo is None) != (args.bounds is None):
        parser.error("--photo and --bounds go together")
    try:
        folder = build(args.name, args.latitude, args.longitude, args.photo, args.bounds)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    about = json.loads((folder / "site.json").read_text())
    print(f"map_source = atlas:{folder.name}\nground from {about['minM']} to {about['maxM']} m, launch at {about['launchM']} m")
    print("the camera has a photo" if (folder / "camera.gray").exists() else "no photo for the camera: camera_flight needs --photo here")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
