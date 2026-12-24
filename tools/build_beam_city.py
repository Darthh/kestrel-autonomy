"""Rebuild KestrelBeam's cities from public data: squares of 8 km, and two wide ones of 20 and 16 km.

Run python tools/build_beam_city.py DIRECTORY [CITY ...] to cache the source data in DIRECTORY: about 2 GB for a
square of 8 km, and 25 GB for a wide one, whose rasters live there too.
Requires numpy, scipy, opencv-python-headless, Pillow, pyshp, lerc, requests, pyarrow, shapely,
mapbox_earcut, laspy, lazrs and rasterio. The dashboard build uses the checked-in result.
"""
import argparse
import heapq
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import laspy
import lerc
import mapbox_earcut
import numpy as np
import pyarrow.compute as pc
import pyarrow.dataset
import pyarrow.fs
import pyarrow.parquet
import requests
import shapely
import shapely.ops
from PIL import Image
from scipy import ndimage

import beam_landmarks
from build_survey_atlas import ELEVATION, NAIP, R, SOFTER, cached, mercator, naip, naip_files, naip_part
from split_beam_city import split

DEST = Path(__file__).resolve().parents[1] / "dashboard/live/assets/beam"
CITIES = {
    "san-diego": (32.7089, -117.1620),    # downtown and the bay, from the airport and Balboa Park to Hotel del Coronado
    "mission-bay": (32.7760, -117.2182),  # the middle of the field map: Pacific Beach to Ocean Beach, SeaWorld and Old Town
    "la-jolla": (32.8610, -117.2470),     # La Jolla Cove and Mount Soledad to UC San Diego, the Salk Institute and University City
    "miramar": (32.8800, -117.1430),      # the air station, Miramar Road and the south of Mira Mesa
    "oceanside": (33.2050, -117.3600),    # the pier, the harbor and downtown, inland to the airport and Mission San Luis Rey
    "san-diego-wide": (32.7089, -117.1620),  # Point Loma to San Diego State, Mission Valley to National City and Chula Vista
    "la-jolla-wide": (32.8610, -117.2470),   # Pacific Beach to Torrey Pines, inland past University City and Sorrento Mesa
}
WIDE = {"san-diego-wide": (20000, 16), "la-jolla-wide": (16000, 13)}  # m on each side, and photo tiles on each side
# Their photo is one year's NAIP files; the others' is the image service's.
YEAR = {"la-jolla": 2024, "miramar": 2024, "oceanside": 2024, "san-diego-wide": 2024, "la-jolla-wide": 2024}
SIZE = 8000                  # m on each side; the working rasters hold one pixel per metre
SAMPLES = 801                # terrain samples per side (10 m apart, or up to 12.5 m in a wide city)
TILE = 2048                  # px of a photo tile, of 0.56 to 0.61 m each; the source has 0.6 m
PHOTO, TILES = 14336, 7      # px of photo in all, in TILES x TILES images
BLOCK, MARGIN = 4000, 100    # m: wide rasters are worked through in squares that overlap
LIDAR = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanDiegoQL2_2014/"
OVERTURE = "overturemaps-us-west-2/release/2026-12-16.0/"



def locate(city):
    """Aim the module at one city. The square measures SIZE metres on the WGS 84 ellipsoid."""
    global NAME, CENTER, DLAT, DLON, WEST, SOUTH, EAST, NORTH, SIZE, SAMPLES, PHOTO, TILES
    NAME, CENTER = city, CITIES[city]
    SIZE, TILES = WIDE.get(city, (8000, 7))
    SAMPLES, PHOTO = 1601 if city in WIDE else 801, TILE * TILES
    e2 = 6.6943799901413165e-3
    s = 1 - e2 * math.sin(math.radians(CENTER[0])) ** 2
    DLAT = math.degrees(SIZE / 2 * s ** 1.5 / (R * (1 - e2)))
    DLON = math.degrees(SIZE / 2 * math.sqrt(s) / (R * math.cos(math.radians(CENTER[0]))))
    WEST, SOUTH = mercator(CENTER[1] - DLON, CENTER[0] - DLAT)
    EAST, NORTH = mercator(CENTER[1] + DLON, CENTER[0] + DLAT)


def pixels(lonlat):
    """Longitude/latitude rows to metres east and south of the north-west corner."""
    x = R * np.radians(lonlat[:, 0])
    y = R * np.arcsinh(np.tan(np.radians(lonlat[:, 1])))
    return np.stack([(x - WEST) / (EAST - WEST), (NORTH - y) / (NORTH - SOUTH)], axis=1) * SIZE


def across(city):
    """Scale and shift, each (east, north), from another city's metres to this one's. The two squares may share a centre and
    still differ by a few metres, since the middle of a Mercator square is not quite its middle on the ground."""
    here = NAME
    locate(city)
    size, low, high = SIZE, np.array([WEST, SOUTH]), np.array([EAST, NORTH])
    locate(here)
    a, b = np.array([WEST, SOUTH]), np.array([EAST, NORTH])
    return (high - low) / size * SIZE / (b - a), ((low + high) / 2 - (a + b) / 2) / (b - a) * SIZE


def on_disk(cache, name, shape, dtype, empty=0):
    """A fresh raster kept on disk, so that a wide city need not fit in memory."""
    data = np.lib.format.open_memmap(cache / f"work-{name}.npy", "w+", dtype, shape)
    if empty != 0:
        data[:] = empty
    return data


def squares():
    """The square in blocks of (rows, columns) with a margin, and which part of each is its own."""
    for top in range(0, SIZE, BLOCK):
        for left in range(0, SIZE, BLOCK):
            box = [max(0, top - MARGIN), min(SIZE, top + BLOCK + MARGIN), max(0, left - MARGIN), min(SIZE, left + BLOCK + MARGIN)]
            own = lambda y, x, top=top, left=left: (y >= top) & (y < top + BLOCK) & (x >= left) & (x < left + BLOCK)
            yield slice(*box[:2]), slice(*box[2:]), own


def own_axis(span):
    """Which places along one side of a block, from its slice, are its own."""
    start = span.start + (MARGIN if span.start else 0)
    return np.arange(start, min(start + BLOCK, SIZE)) - span.start


def export(cache, name, service, size, box, **params):
    return cached(cache / name, service + "/exportImage",
                  dict(bbox=",".join(f"{v:.6f}" for v in box), bboxSR=3857, imageSR=3857, f="image",
                       size=f"{size},{size}", **params))


def photo(cache, bands, size, tiles, name):
    whole, px = np.zeros((size, size, 3), np.uint8), size // tiles

    def fetch(place):
        row, col = place
        w, n = WEST + (EAST - WEST) * col / tiles, NORTH - (NORTH - SOUTH) * row / tiles
        box = [w, n - (NORTH - SOUTH) / tiles, w + (EAST - WEST) / tiles, n]
        for kind in ("jpg", "png"):
            part = export(cache, f"beam-{name}-{row:x}{col:x}.{kind}", NAIP, px, box, format=kind,
                          compressionQuality=95, bandIds=bands)
            with Image.open(part) as im:
                tile = np.asarray(im.convert("RGB"))
            # The server's JPEGs now and then lose the green of a block of pixels. Its PNGs do not.
            if name != "photo" or not ((tile[:, :, 1] < 6) & (tile[:, :, ::2].min(axis=2) > 40)).mean() > 1e-4:
                break
        whole[row * px:(row + 1) * px, col * px:(col + 1) * px] = tile

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, np.ndindex(tiles, tiles)))
    return whole


def photo_files(cache, year):
    """The photo of a wide city, (PHOTO, PHOTO, 3), and its infrared, red and green, (SIZE, SIZE, 3), straight from the NAIP
    files and tile by tile, since the whole does not fit in memory."""
    names = [cache / f"beam-{which}-{year}.npy" for which in ("photo", "infrared")]
    if all(name.exists() for name in names):
        return [np.load(name, mmap_mode="r+") for name in names]
    whole, coarse = on_disk(cache, "photo", (PHOTO, PHOTO, 3), np.uint8), on_disk(cache, "infrared", (SIZE, SIZE, 3), np.uint8)
    files, px = naip_files([WEST, SOUTH, EAST, NORTH], year), PHOTO // TILES
    edge = [round(SIZE * k / TILES) for k in range(TILES + 1)]
    seen = np.zeros((TILES * 64, TILES * 64), bool)

    def fetch(place):
        row, col = place
        w, n = WEST + (EAST - WEST) * col / TILES, NORTH - (NORTH - SOUTH) * row / TILES
        box = [w, n - (NORTH - SOUTH) / TILES, w + (EAST - WEST) / TILES, n]
        tile = np.zeros((4, px, px), np.uint8)
        for address, (west, south, east, north) in files:
            if west < box[2] and east > box[0] and south < box[3] and north > box[1] and not tile[:3].any(axis=0).all():
                part = naip_part(address, box, px)
                if part is not None:
                    new = ~tile[:3].any(axis=0) & part[:3].any(axis=0)
                    tile[:, new] = part[:, new]
        tile = np.moveaxis(tile, 0, 2)
        seen[row * 64:(row + 1) * 64, col * 64:(col + 1) * 64] = tile[::px // 64, ::px // 64, :3].any(axis=2)
        whole[row * px:(row + 1) * px, col * px:(col + 1) * px] = tile[:, :, :3]
        rows, cols = slice(edge[row], edge[row + 1]), slice(edge[col], edge[col + 1])
        coarse[rows, cols] = SOFTER[cv2.resize(tile[:, :, [3, 0, 1]], (cols.stop - cols.start, rows.stop - rows.start), interpolation=cv2.INTER_AREA)]

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(fetch, np.ndindex(TILES, TILES)))
    # The photos stop some way out to sea. Beyond, the water keeps the colour it has at their edge.
    if seen.mean() < 0.6:
        raise ValueError(f"the {year} photos cover only {seen.mean():.0%} of {NAME}")
    small = whole[::px // 64, ::px // 64].copy()
    rim = seen & ndimage.shift(~seen, (0, 3), order=0, cval=False)  # landward of the edge, on this west coast
    sea = np.median(small[rim], axis=0).astype(np.uint8) if rim.any() else np.zeros(3, np.uint8)
    for row, col in np.ndindex(TILES, TILES):
        tile = whole[row * px:(row + 1) * px, col * px:(col + 1) * px]
        tile[~tile.any(axis=2)] = sea
        tile[:] = SOFTER[tile]
    for raster, name, saved in ((whole, "photo", names[0]), (coarse, "infrared", names[1])):
        raster.flush()
        (cache / f"work-{name}.npy").rename(saved)
    return [np.load(name, mmap_mode="r+") for name in names]


def elevation(cache, size, parts=1):
    dem, px = np.zeros((size, size), np.float32), size // parts
    for row, col in np.ndindex(parts, parts):
        w, n = WEST + (EAST - WEST) * col / parts, NORTH - (NORTH - SOUTH) * row / parts
        box = [w, n - (NORTH - SOUTH) / parts, w + (EAST - WEST) / parts, n]
        part = export(cache, "beam-dem.lerc", ELEVATION, px, box, format="lerc",
                      pixelType="F32", lercVersion=2, compressionTolerance=0.02,
                      interpolation="RSP_BilinearInterpolation", renderingRule='{"rasterFunction":"None"}')
        error, tile, valid = lerc.decode(part.read_bytes())
        if error or tile.shape != (px, px) or (valid is not None and not valid.all()) or not np.isfinite(tile).all():
            raise ValueError("DEM does not cover the city")
        dem[row * px:(row + 1) * px, col * px:(col + 1) * px] = tile
    return dem


def surface(cache):
    """Highest lidar return in every square metre (NaN where there is none)."""
    saved = cache / "beam-lidar.npy"
    if saved.exists():
        return np.load(saved, mmap_mode="r")
    ept = requests.get(LIDAR + "ept.json", timeout=60).json()
    x0, y0, _, x1 = ept["bounds"][:4]

    def inside(key):
        depth, i, j, _ = map(int, key.split("-"))
        s = (x1 - x0) / 2 ** depth
        return x0 + i * s < EAST and x0 + (i + 1) * s > WEST and y0 + j * s < NORTH and y0 + (j + 1) * s > SOUTH

    nodes, pages = [], ["0-0-0-0"]
    while pages:
        page = requests.get(f"{LIDAR}ept-hierarchy/{pages.pop()}.json", timeout=60).json()
        for key, count in page.items():
            if inside(key):
                (pages if count == -1 else nodes).append(key)
    folder = cache.parent / "beam-lidar"  # neighbouring cities share tiles
    folder.mkdir(exist_ok=True)

    def fetch(key):
        path = folder / f"{key}.laz"
        if not path.exists():
            response = requests.get(f"{LIDAR}ept-data/{key}.laz", timeout=180)
            response.raise_for_status()
            path.write_bytes(response.content)
        return path

    def read(key):
        points = laspy.read(fetch(key))
        col = np.floor((np.asarray(points.x) - WEST) / (EAST - WEST) * SIZE).astype(int)
        row = np.floor((NORTH - np.asarray(points.y)) / (NORTH - SOUTH) * SIZE).astype(int)
        keep = ((col >= 0) & (col < SIZE) & (row >= 0) & (row < SIZE)
                & ~np.isin(np.asarray(points.classification), (7, 18)))  # low and high noise
        return row[keep] * SIZE + col[keep], np.asarray(points.z, np.float32)[keep]

    top = np.full(SIZE * SIZE, -np.inf, np.float32)
    with ThreadPoolExecutor(12) as pool:
        for start in range(0, len(nodes), 96):  # a few at a time, so that what is read does not pile up
            for cell, z in pool.map(read, nodes[start:start + 96]):
                np.maximum.at(top, cell, z)
    top[top == -np.inf] = np.nan
    np.save(saved, top.reshape(SIZE, SIZE))
    return np.load(saved, mmap_mode="r")


NEEDS = {"building": ("id", "subtype", "class", "is_underground", "height", "num_floors", "names"),
         "building_part": ("building_id", "min_height", "height", "num_floors"), "water": ("subtype",),
         "segment": ("subtype", "class", "road_flags", "rail_flags", "connectors", "speed_limits", "access_restrictions")}


def overture(cache, theme, kind, columns):
    saved = cache / f"beam-{kind}.parquet"
    if not saved.exists():
        source = pyarrow.dataset.dataset(
            f"{OVERTURE}theme={theme}/type={kind}/", format="parquet",
            filesystem=pyarrow.fs.S3FileSystem(anonymous=True, region="us-west-2"))
        near = ((pc.field("bbox", "xmin") < CENTER[1] + DLON) & (pc.field("bbox", "xmax") > CENTER[1] - DLON)
                & (pc.field("bbox", "ymin") < CENTER[0] + DLAT) & (pc.field("bbox", "ymax") > CENTER[0] - DLAT))
        pyarrow.parquet.write_table(source.to_table(columns=columns, filter=near), saved)
    rows = pyarrow.parquet.read_table(saved, columns=[*NEEDS[kind], "geometry"]).to_pylist()
    for row in rows:
        row["shape"] = shapely.transform(shapely.from_wkb(row.pop("geometry")), pixels)
    return rows


def fill(shape, dtype=np.uint8, box=None):
    """A 1 m mask of one polygon in the box (x0, y0, x1, y1), holes left out."""
    x0, y0, x1, y1 = box or (0, 0, SIZE, SIZE)
    mask = np.zeros((y1 - y0, x1 - x0), dtype)
    for part in shapely.get_parts(shape):
        if part.geom_type == "Polygon" and not part.is_empty:
            rings = [np.round((np.asarray(r.coords) - (x0 + 0.5, y0 + 0.5)) * 16).astype(np.int32)
                     for r in (part.exterior, *part.interiors)]
            layer = np.zeros_like(mask)
            cv2.fillPoly(layer, rings, 1, shift=4)
            mask |= layer
    return mask


def outline(mask, origin):
    """Straight-sided polygons around the set pixels of a mask."""
    for contour in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
        area = cv2.contourArea(contour)
        if area < 30:
            continue
        rect = cv2.minAreaRect(contour)
        # Pixel centres sit half a metre inside the wall they trace.
        ring = (cv2.boxPoints((rect[0], (rect[1][0] + 1, rect[1][1] + 1), rect[2]))
                if area > 0.8 * rect[1][0] * rect[1][1]
                else cv2.approxPolyDP(contour, 1.8, True)[:, 0].astype(float))
        if len(ring) > 2:
            shape = shapely.Polygon(ring + np.asarray(origin) + 0.5)
            if shape.is_valid:
                yield shape


def tiers(shape, mask, height, origin, base, depth=0):
    """Split a footprint where the lidar shows a tower on a podium, or plant rooms on a roof."""
    values = height[mask > 0]
    if depth < 3 and values.size > 250:
        scale = 255 / max(1, values.max())
        cut, _ = cv2.threshold((np.clip(values, 0, None) * scale).astype(np.uint8), 0, 255, cv2.THRESH_OTSU)
        high = cv2.morphologyEx(((height * scale > cut) & (mask > 0)).astype(np.uint8), cv2.MORPH_OPEN,
                                np.ones((5, 5), np.uint8))
        lower = values[values * scale <= cut]
        if high.sum() > 40 and lower.size > 0.12 * values.size:
            floor = float(np.median(lower))
            if np.median(height[high > 0]) - floor > (2.5 if floor > 9 else 5):
                yield shape, base, floor
                for tower in outline(high, origin):
                    x0, y0 = origin
                    inner = fill(tower, box=(x0, y0, x0 + mask.shape[1], y0 + mask.shape[0])) & mask
                    if inner.sum() > 40:
                        yield from tiers(tower, inner, height, origin, floor, depth + 1)
                return
    yield shape, base, float(np.percentile(values, 80))


def pitched(shape, mask, height, origin):
    """The rectangle, eave and ridge height of a small house whose lidar returns rise to a ridge."""
    if not 40 < shape.area < 450:
        return None
    ring = np.asarray(shape.exterior.coords)
    rect = cv2.minAreaRect(ring.astype(np.float32))
    long, short = max(rect[1]), min(rect[1])
    if short < 5 or shape.area < 0.72 * long * short:
        return None
    # How far each cell lies from the nearest wall, against how high it is.
    inset = cv2.distanceTransform(mask, cv2.DIST_L2, 3)
    middle, edge = height[inset > 0.3 * short], height[(inset > 0.9) & (inset < 2.2)]
    if middle.size < 6 or edge.size < 10:
        return None
    eave, ridge = float(np.median(edge)), float(np.percentile(middle, 75))
    if not (2 < eave < 9 and 0.6 < ridge - eave < 0.6 * short):
        return None
    return shapely.Polygon(cv2.boxPoints(rect)), eave - 0.3, ridge + 0.2


def buildings(cache, surface, ground, water):
    """(footprint, base, top, plain, rise) for every building, in metres above NAVD 88. A house with
    a rise has a hipped roof that much above its walls."""
    parts = {}
    for row in overture(cache, "buildings", "building_part", None):
        parts.setdefault(row["building_id"], []).append(row)
    city, newer = shapely.box(0, 0, SIZE, SIZE), 0
    for row in overture(cache, "buildings", "building", None):
        if row["is_underground"]:
            continue
        for shape in shapely.get_parts(shapely.intersection(shapely.make_valid(row["shape"]), city)):
            shape = shapely.simplify(shape, 0.25)
            if shape.geom_type != "Polygon" or shape.area < 12:
                continue
            x0, y0 = np.floor(shape.bounds[:2]).astype(int)
            x1, y1 = np.minimum(np.ceil(shape.bounds[2:]).astype(int) + 1, SIZE)
            mask = fill(shape, box=(x0, y0, x1, y1))
            if not mask.any():
                continue
            land = ground[y0:y1, x0:x1]
            window, floor = np.nan_to_num(surface[y0:y1, x0:x1] - land), float(np.percentile(land[mask > 0], 10))
            seen = float(np.percentile(window[mask > 0], 80))
            # Museum ships and pier sheds stand over mapped water. Like open roofs, they have no windows.
            plain = row["subtype"] == "outbuilding" or water[y0:y1, x0:x1][mask > 0].mean() > 0.5
            told = row["height"] or (row["num_floors"] or 0) * 3.4
            if seen > 2.2 and told < 1.4 * seen + 8:
                house = None if plain else pitched(shape, mask, window, (x0, y0))
                if house and city.contains(house[0]):
                    yield house[0], floor, floor + house[1], plain, house[2] - house[1]
                    continue
                inner = cv2.erode(mask, np.ones((3, 3), np.uint8))
                for tier, base, top in tiers(shape, inner if inner.sum() > 20 else mask, window, (x0, y0), 0):
                    # Low steps on a roof are plant rooms, which have no windows.
                    yield tier, floor + base, floor + max(top, base + 2.2), plain or (base > 6 and top - base < 6), 0
                continue
            # Built after the 2014 lidar flight: use the mapped height and parts.
            newer += 1
            pieces = [(p["shape"], p["min_height"] or 0, p["height"] or (p["num_floors"] or 0) * 3.4)
                      for p in parts.get(row["id"], [])]
            for piece, base, top in [p for p in pieces if p[2] > p[1]] or [(shape, 0, told or 6)]:
                for poly in shapely.get_parts(shapely.intersection(shapely.make_valid(piece), city)):
                    if poly.geom_type == "Polygon" and poly.area > 6:
                        yield poly, floor + base, floor + top, plain, 0
    print(f"{newer} buildings newer than the lidar use mapped heights")


def settled(parts, ground, others=()):
    """The parts of buildings with each one on the ground or on another. The map and the lidar now and then give a tower
    without what is under it, which would leave it in the air. `others` are blocks that also bear."""
    parts = list(parts)
    bearing = [(p[0], p[1], p[2]) for p in parts] + list(others)
    tree, moved = shapely.STRtree([b[0] for b in bearing]), 0
    for i, (shape, base, top, plain, rise) in enumerate(parts):
        x, y = (int(np.clip(v, 0, SIZE - 1)) for v in shape.representative_point().coords[0])
        floor = float(ground[y, x])
        if base - floor < 3 or (top - base < 2.5 and base - floor < 12):  # on a slope, or a canopy
            continue
        under = [bearing[j] for j in tree.query(shape, predicate="intersects") if j != i and bearing[j][1] < base - 0.1]
        held = max((min(z1, base) for other, z0, z1 in under if shapely.intersection(shape, other).area > 0.35 * shape.area), default=floor)
        if held < base - 0.6:
            parts[i], moved = (shape, held, top, plain, rise), moved + 1
    print(f"{moved} parts of buildings that hung in the air now stand")
    return parts


ROADS = {"motorway": 13, "trunk": 13, "primary": 13, "secondary": 11, "tertiary": 9, "residential": 8,
         "unclassified": 8, "living_street": 6, "pedestrian": 4, "footway": 3, "cycleway": 3, "steps": 3}


def roads(cache, surface, ground):
    """Raised decks as (width, x/y/z rows) and street-light positions as x/y/z rows."""
    decks, lights = [], []
    for row in overture(cache, "transportation", "segment", None):
        width = ROADS.get(row["class"]) if row["subtype"] == "road" else 6 if row["subtype"] == "rail" else None
        if not width or row["shape"].length < 1:
            continue
        raised = [flag["between"] or [0, 1] for flag in (row["road_flags"] or []) + (row["rail_flags"] or [])
                  if "is_bridge" in flag["values"]]
        tunnel = any("is_tunnel" in flag["values"] for flag in (row["road_flags"] or []) + (row["rail_flags"] or []))
        if tunnel:
            continue
        for start, end in raised:
            line = shapely.ops.substring(row["shape"], start, end, normalized=True)
            at = np.linspace(0, 1, max(2, round(line.length / 8) + 1))
            xy = shapely.get_coordinates(shapely.line_interpolate_point(line, at, normalized=True))
            inside = ((xy >= 3) & (xy < SIZE - 4)).all(axis=1)
            for run in np.split(np.arange(len(xy)), np.flatnonzero(np.diff(inside.astype(int))) + 1):
                if not inside[run[0]] or len(run) < 2:
                    continue
                z = np.array([np.median(surface[y - 2:y + 3, x - 2:x + 3]) for x, y in xy[run].astype(int)])
                known = np.isfinite(z)
                if not known.any():
                    continue
                # Carry the deck across lidar gaps, then drop passing trucks.
                z = np.interp(run, run[known], z[known])
                decks.append((width, np.column_stack([xy[run], ndimage.median_filter(z, 5, mode="nearest")])))
        if width >= 8 and not raised:
            count = int(row["shape"].length // 34)
            for k in range(count):
                x, y = row["shape"].interpolate(17 + 34 * k).coords[0]
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    lights.append((x, y, ground[int(y), int(x)] + 8))
    for width, line in decks:
        if width >= 8:
            lights.extend(line[2::4] + (0, 0, 7))
    return decks, np.array(lights)


def parked_cars(cache, surface, ground, deck):
    """x, y, height and heading of cars at the kerb of quiet streets. Their places are made up."""
    rng, cars = np.random.default_rng(8), []
    for row in overture(cache, "transportation", "segment", None):
        width = ROADS.get(row["class"], 0) if row["subtype"] == "road" else 0
        flags = {value for flag in row["road_flags"] or [] for value in flag["values"]}
        if row["class"] not in ("residential", "unclassified", "living_street") or "is_tunnel" in flags:
            continue
        line, at = row["shape"], rng.uniform(0, 30)
        while at < line.length - 3:
            a, b = shapely.get_coordinates([line.interpolate(at), line.interpolate(at + 2)])
            along = (b - a) / max(1e-6, np.hypot(*(b - a)))
            side = rng.choice([-1, 1]) * (width / 2 - 1)
            # Traffic keeps to the right. Rows run south, so right of (x, y) is (-y, x).
            x, y = a + np.array([-along[1], along[0]]) * side
            if 3 <= x < SIZE - 3 and 3 <= y < SIZE - 3:
                on = int(y), int(x)
                z = ground[on]
                if "is_bridge" in flags and not abs(surface[on] - z) < 1.5:
                    z = deck[on]  # NaN beside the deck, which leaves the car out
                heading = math.atan2(along[0] * np.sign(side), -along[1] * np.sign(side))
                if np.isfinite(z):
                    cars.append((x, y, z, heading))
            at += rng.uniform(9, 45)
    return np.array(cars)


# m/s where the map gives no limit, and who may use each class of road.
DRIVE = {"motorway": 28, "trunk": 22, "primary": 17, "secondary": 15, "tertiary": 13, "residential": 10, "unclassified": 10, "living_street": 5}
WALK = {"footway", "pedestrian", "path", "living_street", "residential", "unclassified", "tertiary", "secondary"}


def network(cache, walking):
    """Directed stretches of road between junctions: {from: [(to, seconds, points, m/s, raised, half width)]}."""
    ways = {}
    for row in overture(cache, "transportation", "segment", None):
        kind = row["class"]
        flags = {value for flag in row["road_flags"] or [] for value in flag["values"]}
        if row["subtype"] != "road" or "is_tunnel" in flags or kind not in (WALK if walking else DRIVE) or row["shape"].length < 1:
            continue
        limits = [rule["max_speed"] for rule in row["speed_limits"] or [] if rule["max_speed"]]
        speed = 1.35 if walking else max(4, 0.9 * limits[0]["value"] * (0.44704 if limits[0]["unit"] == "mph" else 1 / 3.6)) if limits else DRIVE[kind]
        closed = {rule["when"]["heading"] for rule in row["access_restrictions"] or [] if rule["access_type"] == "denied"
                  and rule["when"] and rule["when"]["heading"] and not rule["when"]["mode"] and not rule["when"]["using"]}
        raised = [flag["between"] or [0, 1] for flag in row["road_flags"] or [] if "is_bridge" in flag["values"]]
        stops = sorted((c["at"], c["connector_id"]) for c in row["connectors"] or [])
        half = 0 if walking and kind in ("footway", "path", "pedestrian") else ROADS.get(kind, 4) / 2 + 1.2 if walking else 1.8 if "backward" not in closed else 0
        for (a, start), (b, end) in zip(stops, stops[1:]):
            line = shapely.ops.substring(row["shape"], a, b, normalized=True)
            if line.length < 0.5:
                continue
            count = max(2, math.ceil(line.length / 18) + 1)
            share = np.unique(np.concatenate([np.linspace(0, 1, count), [line.project(shapely.Point(p), normalized=True) for p in line.coords]]))
            xy = shapely.get_coordinates(shapely.line_interpolate_point(line, share, normalized=True))
            up = np.array([any(lo <= a + (b - a) * s <= hi for lo, hi in raised) for s in share])
            seconds = line.length / speed
            if walking or "forward" not in closed:
                ways.setdefault(start, []).append((end, seconds, xy, speed, up, half))
            if walking or "backward" not in closed:
                ways.setdefault(end, []).append((start, seconds, xy[::-1], speed, up[::-1], half))
    return ways


def way_back(ways, start, goal, used):
    """The quickest way from start to goal, rather not on stretches already used."""
    best, queue, came = {start: 0.0}, [(0.0, start)], {}
    while queue:
        cost, at = heapq.heappop(queue)
        if at == goal:
            out = []
            while at != start:
                at, way = came[at]
                out.append(way)
            return out[::-1]
        if cost > best[at]:
            continue
        for way in ways.get(at, ()):
            next_cost = cost + way[1] * (3 if (at, way[0]) in used or (way[0], at) in used else 1)
            if next_cost < best.get(way[0], math.inf):
                best[way[0]] = next_cost
                came[way[0]] = (at, way)
                heapq.heappush(queue, (next_cost, way[0]))
    return None


def streets(cache, dest, ground, deck, built):
    """Closed loops along the real streets and paths, for cars and people that move: streets.bin.

    16-bit words: the number of loops, then for each its kind (0 cars, 1 people), points, movers and a phase,
    then every loop's points as x, y, height (as in city.bin) and the speed there in dm/s. A mover's place at
    any time follows from these alone, so every view and the simulator agree (streets.ts, city.py)."""
    rng = np.random.default_rng(11)
    heads, rows = [], []
    many = (SIZE / 8000) ** 2
    for kind, wanted, seconds in ((0, round(260 * many), (150, 420)), (1, round(340 * many), (200, 700))):
        ways = network(cache, walking=kind == 1)
        inside = lambda way: ((way[2] > 20) & (way[2] < SIZE - 20)).all()
        ways = {a: [w for w in out if inside(w)] for a, out in ways.items()}
        # Start where there are many streets: junctions, and more of them near the middle.
        starts = [a for a, out in ways.items() if len(out) >= 2]
        middle = np.array([np.hypot(*(ways[a][0][2][0] - SIZE / 2)) for a in starts])
        weight = np.exp(-middle / (0.275 * SIZE))
        made = 0
        for start in rng.choice(len(starts), size=4 * wanted, p=weight / weight.sum()):
            if made == wanted:
                break
            start, trip, spent, used = starts[start], [], 0.0, set()
            at, aim = start, rng.uniform(*seconds) / 2
            while spent < aim and ways.get(at):
                options = [w for w in ways[at] if (w[0], at) not in used and (at, w[0]) not in used] or ways[at]
                way = options[rng.integers(len(options))]
                used.add((at, way[0]))
                trip.append(way)
                spent += way[1]
                at = way[0]
            back = way_back(ways, at, start, used) if spent >= aim and at != start else None
            if not back or not seconds[0] < spent + sum(w[1] for w in back) < 3 * seconds[1]:
                continue
            points = []
            for _, _, xy, speed, up, half in trip + back:
                step = np.gradient(xy, axis=0)
                step /= np.maximum(np.hypot(*step.T), 1e-6)[:, None]
                # Keep right: rows run south, so right of (x, y) is (-y, x).
                points += [(*p, speed, u) for p, u in zip(xy + np.column_stack([-step[:, 1], step[:, 0]]) * half, up)]
            points = np.array(points)
            keep = np.concatenate([[True], np.hypot(*np.diff(points[:, :2], axis=0).T) > 1.5])
            points = points[keep]
            if len(points) < 6:
                continue
            # Round the corners, and slow down for them.
            before, after = np.roll(points[:, :2], 1, axis=0), np.roll(points[:, :2], -1, axis=0)
            turn = np.abs(np.angle(np.exp(1j * (np.angle((after - points[:, :2]) @ (1, 1j)) - np.angle((points[:, :2] - before) @ (1, 1j))))))
            points[:, :2] = 0.7 * points[:, :2] + 0.15 * (before + after) if kind == 0 else points[:, :2]
            points[:, 2] = np.minimum(points[:, 2], np.where(turn > 0.35, 5.0 if kind == 0 else 1.35, 99))
            x, y = np.clip(points[:, :2].astype(int), 0, SIZE - 1).T
            if kind == 1 and built[y, x].mean() > 0.15:
                continue  # the map runs it through a building
            z = np.where((points[:, 3] > 0) & np.isfinite(deck[y, x]), np.nan_to_num(deck[y, x]), ground[y, x])
            length = np.hypot(*(after - points[:, :2]).T).sum()
            movers = int(np.clip(length / (95 if kind == 0 else 110), 2, 24))
            heads.append([kind, len(points), movers, int(rng.integers(65536))])
            rows.append(np.column_stack([np.clip(np.rint(points[:, :2] / SIZE * 65535), 0, 65535).astype(np.uint16),
                                         np.rint(z * 10).astype(np.int16).view(np.uint16), np.rint(points[:, 2] * 10).astype(np.uint16)]))
            made += 1
    words = np.concatenate([[len(heads)], np.array(heads).ravel(), np.concatenate(rows).ravel()])
    words.astype("<u2").tofile(dest / "streets.bin")
    print(f"streets: {sum(h[2] for h in heads if h[0] == 0)} cars and {sum(h[2] for h in heads if h[0] == 1)} people on {len(heads)} loops, {2 * len(words) // 1024} KB")


def boats(picture, water):
    """Footprints of the boats and docks the photo shows: pale, compact shapes on the bay."""
    k = PHOTO / SIZE
    for rows, cols, own in squares():
        if not water[rows, cols].any():
            continue
        twice = 2 * (cols.stop - cols.start), 2 * (rows.stop - rows.start)
        window = picture[round(rows.start * k):round(rows.stop * k), round(cols.start * k):round(cols.stop * k)]
        grey = cv2.resize(window, twice, interpolation=cv2.INTER_AREA).max(axis=2)
        bay = cv2.erode(cv2.resize(water[rows, cols], twice, interpolation=cv2.INTER_NEAREST), np.ones((3, 3), np.uint8))
        pale = ((grey > 165) & (bay > 0)).astype(np.uint8)
        for contour in cv2.findContours(pale, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
            area = cv2.contourArea(contour) / 4
            if 8 < area < 900:
                rect = cv2.minAreaRect(contour)
                long, short = max(rect[1]) / 2 + 0.5, min(rect[1]) / 2 + 0.5
                if 4.5 < long < 80 and 1.7 < long / short < 7 and area > 0.5 * long * short:
                    ring = cv2.boxPoints(rect) / 2 + (cols.start, rows.start)
                    if own(*ring.mean(0)[::-1]):
                        yield shapely.Polygon(ring), min(9.0, 0.8 + 0.13 * long)


def trees(top, ground, built, water, infrared):
    """x, y, height and crown radius of every canopy peak over ground that is still green."""
    found = []
    for rows, cols, own in squares():
        part = np.s_[rows, cols]
        seen = np.isfinite(top[part])
        height = np.nan_to_num(top[part] - ground[part])
        nir, red = infrared[part][:, :, 0].astype(np.float32), infrared[part][:, :, 1].astype(np.float32)
        lush = ndimage.uniform_filter((nir - red) / np.maximum(nir + red, 1), 3)
        open_land = (cv2.dilate(built[part], np.ones((3, 3), np.uint8)) == 0) & (water[part] == 0)
        canopy = ndimage.median_filter(np.where((lush > 0.02) & open_land & (height < 45), height, 0), 3)
        # Where there is no lidar, crowns are the dark-edged, very green spots; lawns are smooth.
        rough = np.sqrt(np.maximum(0, ndimage.uniform_filter(nir ** 2, 5) - ndimage.uniform_filter(nir, 5) ** 2))
        guess = ndimage.distance_transform_edt((lush > 0.16) & (rough > 14) & open_land & ~seen)
        canopy = np.where(seen, canopy, np.where(guess > 1.2, 3 + 1.6 * np.minimum(guess, 5), 0))
        smooth = ndimage.gaussian_filter(canopy, 1.0)
        peak = (smooth == ndimage.maximum_filter(smooth, 6)) & (canopy > 2.6)
        y, x = np.nonzero(peak)
        radius = ndimage.distance_transform_edt(canopy > 0.4 * ndimage.maximum_filter(canopy, 7))[y, x]
        tall = ndimage.maximum_filter(canopy, 3)[y, x]
        rows_ = np.column_stack([x + cols.start + 0.5, y + rows.start + 0.5, tall, np.clip(1.25 * radius, 1.2, 7)])
        found.append(rows_[own(rows_[:, 1], rows_[:, 0])])
    return np.concatenate(found)


def pack(city, decks, lights, woods, cars, blocks=()):
    """Everything in 16-bit words: positions in 1/65535 of the square, heights in decimetres."""
    prisms, rings, points, triangles = [], [], [], []
    spot = lambda xy: np.clip(np.rint(np.asarray(xy) / SIZE * 65535), 0, 65535).astype(np.uint16)
    deci = lambda z: np.rint(np.asarray(z) * 10).astype(np.int16).view(np.uint16)
    for shape, base, top, plain, rise, unseen in [(*part, 0) for part in city] + [(*block, True, 0, 1) for block in blocks]:
        loops = [np.asarray(ring.coords)[:-1] for ring in (shapely.geometry.polygon.orient(shape).exterior,
                                                         *shapely.geometry.polygon.orient(shape).interiors)]
        flat = np.concatenate(loops)
        if rise:  # a hipped roof is built from its four corners
            prisms.append([1 | min(127, round(rise * 10)) << 8, 0, *deci([base, top])])
            rings.append(4)
            points.append(spot(flat))
            continue
        if unseen:  # only the simulator meets it
            prisms.append([1 | 1 << 7 | 1 << 15, 0, *deci([base, top])])
            rings.append(len(loops[0]))
            points.append(spot(loops[0]))
            continue
        mesh = mapbox_earcut.triangulate_float64(flat, np.cumsum([len(r) for r in loops]).astype(np.uint32))
        if not len(mesh):
            continue
        prisms.append([len(loops) | plain << 15, len(mesh) // 3, *deci([base, top])])
        rings.extend(len(r) for r in loops)
        points.append(spot(flat))
        triangles.append(mesh.astype(np.uint16))
    sections = {
        "prisms": np.array(prisms), "rings": np.array(rings), "points": np.concatenate(points),
        "triangles": np.concatenate(triangles).reshape(-1, 3),
        "trees": np.column_stack([spot(woods[:, :2]), deci(woods[:, 2:])]),
        "lights": np.column_stack([spot(lights[:, :2]), deci(lights[:, 2])]),
        "cars": np.column_stack([spot(cars[:, :2]), deci(cars[:, 2]), np.rint(cars[:, 3] / math.tau * 65536).astype(int) % 65536]),
        "decks": np.array([[len(line), width] for width, line in decks]),
        "deckPoints": np.concatenate([np.column_stack([spot(d[:, :2]), deci(d[:, 2])]) for _, d in decks]),
    }
    data = np.concatenate([s.astype("<u2").ravel() for s in sections.values()])
    return data, {name: len(s) for name, s in sections.items()}


class Survey:
    """What the landmark models are measured on, in metres east and north of the middle of the city."""
    def __init__(self, cache, ground, top, decks, city):
        self.terrain, self.surface, self.cache = ground, top, cache
        self.decks = [(width, line * (1, -1, 1) + (-SIZE / 2, SIZE / 2, 0)) for width, line in decks]
        self.shapes = [part for row in overture(cache, "buildings", "building", None) for part in shapely.get_parts(row["shape"]) if part.geom_type == "Polygon"]
        self.tree = shapely.STRtree(self.shapes)
        self.city, self.pieces = city, shapely.STRtree([part[0] for part in city])

    def ground(self, x, y):
        return float(self.terrain[int(np.clip(SIZE / 2 - y, 0, SIZE - 1)), int(np.clip(x + SIZE / 2, 0, SIZE - 1))])

    def top(self, x, y, r=1):
        """The lidar's median height round a point, or None."""
        i, j = int(SIZE / 2 - y), int(x + SIZE / 2)
        z = self.surface[max(0, i - r):i + r + 1, max(0, j - r):j + r + 1]
        return float(np.nanmedian(z)) if np.isfinite(z).any() else None

    def parts(self, x, y):
        """What the survey made of the building over a point: (outline, base, top) for each of its parts."""
        spot = shapely.Point(x + SIZE / 2, SIZE / 2 - y)
        whole = shapely.union_all([self.shapes[i] for i in self.tree.query(spot, predicate="dwithin", distance=1.5)] or [self.shapes[self.tree.nearest(spot)]])
        found = [self.city[i] for i in self.pieces.query(whole, predicate="intersects")]
        return [(beam_landmarks.kit.ccw(np.asarray(shape.exterior.coords)[:-1] * (1, -1) + (-SIZE / 2, SIZE / 2)), z0, z1)
                for shape, z0, z1, *_ in found if shapely.intersection(shape, whole).area > 0.7 * shape.area]

    def tall(self, least):
        """A point in every building that stands `least` metres over its ground, tallest first, and that height."""
        found = {}
        for shape, _, z1, *_ in self.city:
            spot = shape.representative_point()
            high = z1 - self.ground(spot.x - SIZE / 2, SIZE / 2 - spot.y)
            if high >= least:
                whole = self.tree.nearest(spot)
                found[whole] = max(found.get(whole, (0,)), (high, spot.x - SIZE / 2, SIZE / 2 - spot.y))
        return [(x, y, high) for high, x, y in sorted(found.values(), reverse=True)]

    def seen_from(self, city):
        return Elsewhere(self, city)

    def spot(self, lat, lon):
        """Metres east and north of the middle for a place on the map."""
        x, y = pixels(np.array([[lon, lat]]))[0]
        return float(x - SIZE / 2), float(SIZE / 2 - y)

    def outline(self, x, y, simplify=0.3):
        """The mapped outline of the building over a point, counter-clockwise, or of the nearest one."""
        spot = shapely.Point(x + SIZE / 2, SIZE / 2 - y)
        shape = shapely.simplify(self.shapes[self.tree.nearest(spot)], simplify)
        ring = np.asarray(shape.exterior.coords)[:-1] * (1, -1) + (-SIZE / 2, SIZE / 2)
        return beam_landmarks.kit.ccw(ring)


class Elsewhere:
    """This city's survey in the metres of another, so that the models made for that one can be made here too."""
    def __init__(self, survey, city):
        self.survey, (self.scale, self.shift) = survey, across(city)
        self.decks = [(width, np.column_stack([self.back(line[:, :2]), line[:, 2]])) for width, line in survey.decks]

    def out(self, x, y):
        return np.array([x, y]) * self.scale + self.shift

    def back(self, ring):
        return (np.asarray(ring) - self.shift) / self.scale

    def ground(self, x, y):
        return self.survey.ground(*self.out(x, y))

    def top(self, x, y, r=1):
        return self.survey.top(*self.out(x, y), r)

    def parts(self, x, y):
        return [(self.back(ring), z0, z1) for ring, z0, z1 in self.survey.parts(*self.out(x, y))]

    def outline(self, x, y, simplify=0.3):
        return self.back(self.survey.outline(*self.out(x, y), simplify))

    def bring(self, models):
        """The models moved from the other city's metres to this one's, leaving out what lies beyond the square."""
        for m in models:
            middle = m.middle()
            spot = self.out(*middle)
            if np.abs(spot).max() < SIZE / 2 - 60:
                yield m.moved(*(spot - middle))


def washed(picture, models):
    """The aerial photo without what the models of ships and bridges now show, which it would paint flat on the water. The
    gap is filled with the water round it. Returns the photo tiles that changed."""
    k, small, tiles = PHOTO / SIZE, 8, set()
    for ring in (r for m in models for r in m.wash):
        spots = (np.asarray(ring) * (1, -1) + SIZE / 2) * k
        (x0, y0), (x1, y1) = np.maximum(spots.min(0).astype(int) - 160, 0), np.minimum(spots.max(0).astype(int) + 160, PHOTO)
        window = picture[y0:y1, x0:x1]
        mask = np.zeros(window.shape[:2], np.uint8)
        cv2.fillPoly(mask, [np.round(spots - (x0, y0)).astype(np.int32)], 255)
        size = (window.shape[1] // small, window.shape[0] // small)
        coarse = cv2.resize(window, size, interpolation=cv2.INTER_AREA)
        # Learn only from water: dark, and more green than red.
        dry = (coarse.max(2) > 95) | (coarse[:, :, 1].astype(int) < coarse[:, :, 0].astype(int) + 8)
        hole = cv2.dilate(cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST), np.ones((3, 3), np.uint8)) > 0
        wet = ~dry & ~hole
        if wet.sum() < 20:
            continue
        near = ndimage.distance_transform_edt(~wet, return_distances=False, return_indices=True)
        fill_in = cv2.GaussianBlur(coarse[tuple(near)], (0, 0), 6)
        ripple = np.random.default_rng(3).normal(0, 2.2, (*window.shape[:2], 1))
        fresh = cv2.resize(fill_in, window.shape[1::-1], interpolation=cv2.INTER_CUBIC) + ripple
        soft = cv2.GaussianBlur(mask, (0, 0), 1.5)[:, :, None] / 255
        window[:] = np.clip(window * (1 - soft) + fresh * soft, 0, 255).astype(np.uint8)
        px = PHOTO // TILES
        tiles |= {(r, c) for r in range(y0 // px, (y1 - 1) // px + 1) for c in range(x0 // px, (x1 - 1) // px + 1)}
    return tiles


def build(city_name, cache, pictures=True):
    locate(city_name)
    cache = cache / city_name
    dest = DEST / city_name
    for folder in (cache, dest):
        folder.mkdir(parents=True, exist_ok=True)
    if city_name in WIDE:
        picture, infrared = photo_files(cache, YEAR[city_name])
    elif city_name in YEAR:
        bands = naip(cache, city_name, [WEST, SOUTH, EAST, NORTH], PHOTO, YEAR[city_name])
        picture, infrared = (np.ascontiguousarray(np.moveaxis(bands[which], 0, 2)) for which in ([0, 1, 2], [3, 0, 1]))
    else:
        picture = photo(cache, "0,1,2", PHOTO, TILES, "photo")
        infrared = photo(cache, "3,0,1", 8192, 4, "infrared")
    if infrared.shape[0] != SIZE:
        infrared = cv2.resize(infrared, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
    dem = elevation(cache, 8000, 2) if city_name in WIDE else elevation(cache, 4000)
    ground = cv2.resize(dem, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
    bare = surface(cache)
    # Dark roofs return no pulse now and then: borrow the nearest neighbour. The public lidar also
    # leaves out whole tiles on the waterfront, which stay NaN.
    top = on_disk(cache, "top", (SIZE, SIZE), np.float32)
    for rows, cols, own in squares():
        part = bare[rows, cols]
        gap, near = ndimage.distance_transform_edt(np.isnan(part), return_indices=True)
        inner = np.ix_(*(own_axis(axis) for axis in (rows, cols)))
        top[rows, cols][inner] = np.where(gap <= 5, part[tuple(near)], np.nan)[inner]

    water = np.zeros((SIZE, SIZE), np.uint8)
    for row in overture(cache, "base", "water", None):
        if row["subtype"] != "human_made" and row["shape"].area > 400:
            shape = shapely.intersection(shapely.make_valid(row["shape"]), shapely.box(-9, -9, SIZE + 9, SIZE + 9))
            if shape.is_empty:
                continue
            x0, y0 = np.maximum(np.floor(shape.bounds[:2]).astype(int), 0)
            x1, y1 = np.minimum(np.ceil(shape.bounds[2:]).astype(int) + 1, SIZE)
            if x1 > x0 and y1 > y0:
                water[y0:y1, x0:x1] |= fill(shape, box=(x0, y0, x1, y1))
    city = settled(buildings(cache, top, ground, water), ground)
    decks, lights = roads(cache, top, ground)
    # The landmarks have models of their own. What the survey made of them goes, and simple blocks in
    # their shape stay for the simulator, unseen.
    models = list(beam_landmarks.CITIES.get(city_name, lambda survey: ())(Survey(cache, ground, top, decks, city)))
    raster = lambda ring: np.asarray(ring) * (1, -1) + SIZE / 2
    room = shapely.union_all([shapely.make_valid(shapely.Polygon(raster(r))) for m in models for r in m.clear]) if models else shapely.Polygon()
    shapely.prepare(room)
    taken = lambda shape: shapely.intersects(room, shape) and shapely.intersection(room, shape).area > 0.4 * shape.area
    city = [part for part in city if not taken(part[0])]
    all_decks = decks  # traffic goes on using the surveyed ones
    decks = [(width, line) for width, line in decks if not shapely.intersects(room, shapely.LineString(line[:, :2]).interpolate(0.5, normalized=True))]
    blocks = [(shapely.Polygon(raster(ring)), z0, z1) for m in models for ring, z0, z1 in m.solids]
    city = settled(city, ground, blocks)  # a landmark may have taken what a neighbour stood on
    built = np.zeros((SIZE, SIZE), np.uint8)
    for shape in [*shapely.get_parts(room), *(b[0] for b in blocks)]:
        if shape.geom_type == "Polygon" and not shape.is_empty:
            cv2.fillPoly(built, [np.round(np.asarray(shape.exterior.coords)).astype(np.int32)], 1)
    for shape, *_ in city:
        cv2.fillPoly(built, [np.round(np.asarray(shape.exterior.coords)).astype(np.int32)], 1)
    for width, line in all_decks:
        cv2.polylines(built, [np.round(line[:, :2]).astype(np.int32)], False, 1, width + 6)
    afloat = [(hull, tall) for hull, tall in boats(picture, water) if not taken(hull)]
    city.extend((hull, 0.3, 0.3 + tall, True, 0) for hull, tall in afloat if shapely.box(0, 0, SIZE, SIZE).contains(hull))
    deck = on_disk(cache, "deck", (SIZE, SIZE), np.float32, np.nan)
    for width, line in all_decks:
        for a, b in zip(line, line[1:]):
            cv2.line(deck, np.round(a[:2]).astype(int).tolist(), np.round(b[:2]).astype(int).tolist(),
                     float(a[2] + b[2]) / 2, max(1, int(width) - 2))
    streets(cache, dest, ground, deck, built)
    cars = parked_cars(cache, top, ground, deck)
    print(f"{sum(1 for c in city if c[4])} pitched roofs, {len(afloat)} boats and docks, {len(cars)} cars")
    woods = trees(top, ground, built, water, infrared)

    data, counts = pack(city, decks, lights, woods, cars, blocks)
    (dest / "landmarks.bin").write_bytes(beam_landmarks.kit.pack(models))
    print(f"{len(models)} landmarks, {(dest / 'landmarks.bin').stat().st_size // 1024} KB")
    if city_name in WIDE:
        counts = split(dest, data, counts, TILES)
    else:
        data.tofile(dest / "city.bin")
    print(json.dumps(counts))
    meta = dict(base=CENTER, bounds3857=[WEST, SOUTH, EAST, NORTH], samples=SAMPLES, **({"size": SIZE, "tiles": TILES} if city_name in WIDE else {}),
                minM=round(float(dem.min())), maxM=round(float(dem.max())), counts=counts)
    (dest / "site.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n")
    changed = washed(picture, models)
    if not pictures:
        for place in changed:
            save_photo(dest, picture, place)
        return
    dem = cv2.resize(dem, (SAMPLES, SAMPLES), interpolation=cv2.INTER_AREA)
    np.rint(dem * 10).astype("<i2").tofile(dest / "height.i16")
    sea = (8192, 8192) if city_name in WIDE else (4096, 4096)
    Image.fromarray(cv2.resize(water * 255, sea, interpolation=cv2.INTER_AREA)).save(dest / "water.png", optimize=True)
    # What shows until the tiles arrive, and beyond the nearest of them.
    px, small = PHOTO // TILES, (4096 if city_name in WIDE else 2048) // TILES
    whole = np.zeros((small * TILES, small * TILES, 3), np.uint8)
    for row, col in np.ndindex(TILES, TILES):
        tile = picture[row * px:(row + 1) * px, col * px:(col + 1) * px]
        whole[row * small:(row + 1) * small, col * small:(col + 1) * small] = cv2.resize(tile, (small, small), interpolation=cv2.INTER_AREA)
    Image.fromarray(whole).save(dest / "whole.webp", quality=82, method=6)
    Image.fromarray(whole).resize((1024, 1024), Image.Resampling.LANCZOS).save(dest / "whole-small.webp", quality=78, method=6)  # shows first
    with ThreadPoolExecutor() as pool:
        list(pool.map(lambda place: save_photo(dest, picture, place), np.ndindex(TILES, TILES)))


def save_photo(dest, picture, place):
    (row, col), px = place, PHOTO // TILES
    tile = Image.fromarray(picture[row * px:(row + 1) * px, col * px:(col + 1) * px])
    wide = TILES > 7  # five times the ground, so a little more compression
    tile.save(dest / f"photo-{row:x}{col:x}.webp", quality=74 if wide else 84, method=6)  # seen from close by
    tile.resize((px // 2, px // 2), Image.Resampling.LANCZOS).save(dest / f"far-{row:x}{col:x}.webp", quality=72 if wide else 80, method=6)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("cities", nargs="*", metavar="CITY", help=f"default: all of {', '.join(CITIES)}")
    parser.add_argument("--keep-pictures", action="store_true", help="rebuild everything but the photos, terrain and water")
    args = parser.parse_args()
    for name in args.cities or CITIES:
        build(name, args.cache, pictures=not args.keep_pictures)
