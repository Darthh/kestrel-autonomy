"""Build Hormuz Sim, the KestrelBeam map of the Strait of Hormuz: 304 x 304 km, from the mountains behind Bandar Abbas to the desert south of Dubai.

Run python tools/build_hormuz.py DIRECTORY [STAGE ...] to cache the source data in DIRECTORY: about 6 GB. It is build_florida.py, aimed at another
map. All of this one is built as Cuba is there: no free photo is sharper than the satellite's 10 m a pixel, so the mapped roads and roofs are
painted over it.
"""
import functools
import json
import math
import time
import zlib
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import pyarrow.parquet
import shapely
import shapely.ops
from scipy.spatial import cKDTree

import beam_dress
import build_beam_city as city
import build_florida as base
import hormuz_infill
from beam_landmarks import hormuz
from build_beam_city import PLANETARY, SEA, TILE

SPAN = 304000                   # m on each side
SIDE = base.SIDE
HALF = SPAN / 2
UAE = (24.6, 54.3, 25.95, 56.12)  # south, west, north and east of its west coast, where the towns are densest
# Iran's side of the strait and its islands, as longitude and latitude.
IRAN = [(53.9, 25.8), (54.8, 25.8), (55.0, 26.2), (55.6, 26.2), (56.0, 26.52), (56.45, 26.7), (56.7, 26.5), (56.85, 25.5), (57.0, 24.4), (58.2, 24.4), (58.2, 28.2), (53.9, 28.2)]
# The satellite's passes, one clear day for each of its three orbits over the map: the first one wins where two overlap.
PASSES = [(20, "2025-03-18"), (63, "2025-03-18"), (120, "2025-03-20")]
GRID = 400                      # m between the points where the passes are compared
HOUSES, TOWNS = 60, 130         # buildings that make a tile worth files of its own round Dubai, and elsewhere
SHARP = 420                     # and round Dubai a sharp photo

base.SIGHTS = hormuz
base.DEST, base.AROUND = base.ROOT / "hormuz", base.ROOT / "hormuz-around"
base.ORIGIN, base.EAST = (26.03, 55.94), 0
base.WIDE = base.HIGH = SPAN
base.COLS = base.ROWS = SPAN // TILE
base.TOP, base.STEP = 0, 100
base.WILD = 512                 # the satellite saw 400
base.META = dict(steps=True)    # store() packs the coarse ground
base.STRAIT = HALF              # all of it is "Cuban"
base.CUBA = (-HALF, -HALF, HALF, HALF)
base.BOX = (54.2, 24.45, 57.7, 27.6)
base.HARBOR = (0, 0, 0.01, 0.01)
base.EXTRACTS = ("https://download.geofabrik.de/asia/gcc-states-latest.osm.pbf", "https://download.geofabrik.de/asia/iran-latest.osm.pbf")
# Floating Bridge, Infinity Bridge, Al Maktoum Bridge, Al Garhoud Bridge, Business Bay Crossing and Ras Al Khor's.
base.HUMPS = [(25.2585, 55.3180, 9.0), (25.2525, 55.3190, 14.0), (25.2390, 55.3370, 15.0), (25.2225, 55.3455, 15.0)]
base.LOW, base.PITCHED, base.CARS, base.PALMS, base.ROUGH = 1.4, (0.02, 0.02), 1, 0.72, (3.5, 2.5, 1.5)
base.ROOFS = [(214, 208, 196), (198, 190, 176), (226, 222, 214), (186, 178, 166), (206, 192, 170), (222, 212, 192), (176, 170, 162), (232, 230, 226), (196, 180, 158), (168, 128, 104)]
beam_dress.region = lambda north: beam_dress.GULF


def away(xy):
    """Longitude and latitude rows to metres east and north of the middle of the map."""
    return np.column_stack(city.convert("EPSG:4326", xy[:, 0], xy[:, 1], base.around(0, 0)))


def back(xy):
    return np.column_stack(city.convert(base.around(0, 0), xy[:, 0], xy[:, 1], "EPSG:4326"))


@functools.lru_cache(maxsize=1)
def iran():
    shape = shapely.transform(shapely.segmentize(shapely.Polygon(IRAN), 0.1), away)
    shapely.prepare(shape)
    return shape


# The pictures from space.

@base.once("granules.pkl")
def granules(cache):
    """(number of the pass, addresses of its red, green and blue, outline in metres on the map) of each picture. A day's pass may be cut in two
    across a picture, which then comes twice, and each shows a part."""
    west, south, east, north = base.BOX
    found = []
    for k, (orbit, day) in enumerate(PASSES):
        for item in base.search("sentinel-2-l2a", (west, south, east, north), f"{day}T00:00:00Z/{day}T23:59:59Z", query={"sat:relative_orbit": {"eq": orbit}}):
            found.append((k, [item["assets"][band]["href"] for band in ("B04", "B03", "B02")], shapely.transform(shapely.geometry.shape(item["geometry"]), away)))
    print(f"{len(found)} pictures from space", flush=True)
    return found


_token = [0.0, ""]


def token():
    if time.time() - _token[0] > 1200:
        _token[:] = time.time(), base.ask(PLANETARY + "sas/v1/token/sentinel-2-l2a").json()["token"]
    return _token[1]


def seen(cache, k, box, size):
    """What one pass shows of a box on the map, (height, width, 3), 0 where nothing. The satellite's ready picture is white wherever sand
    reflects more than a third of the light, so this is made from its bands, on a curve that leaves room up to 0.65."""
    city.MAP = base.around(0, 0)
    found = np.zeros((size[1], size[0], 3), np.float32)
    for number, addresses, outline in granules(cache):
        if number == k and outline.intersects(shapely.box(*box)):
            bands = [city.warp(f"{address}?{token()}", box, size, [1]) for address in addresses]
            if bands[0] is not None:
                part = np.stack([band[0] for band in bands], axis=2).astype(np.float32)
                there = (part > 0).all(axis=2, keepdims=True)
                part = np.clip(255 * (np.maximum(part - 1000, 20) / 6500) ** 0.72, 1, 255)
                found = np.where(found.any(axis=2, keepdims=True), found, part * there)
    # Between the two halves of a pass that was cut lies a thin line with nothing.
    full = found.any(axis=2).astype(np.uint8)
    gap = (cv2.morphologyEx(full, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8)) > 0) & (full == 0)
    if gap.any():
        share = cv2.blur(full.astype(np.float32), (41, 41))
        found[gap] = (cv2.blur(found, (41, 41)) / np.maximum(share, 1e-3)[:, :, None])[gap]
    return found


WHOLE = (-HALF - base.MARGIN, -HALF - base.MARGIN, HALF + base.MARGIN, HALF + base.MARGIN)


@base.once("passes.pkl")
def passes(cache):
    """For each pass: its share in the picture every GRID metres, and what to add to its water and to its land, so that open water has SEA's
    colour in all of them and land looks alike on both sides of a seam. And where the water is, also round the map, where only its colour tells."""
    n = round((WHOLE[2] - WHOLE[0]) / GRID)
    with ThreadPoolExecutor(len(PASSES)) as pool:
        parts = list(pool.map(lambda k: seen(cache, k, WHOLE, (n, n)), range(len(PASSES))))
    wet = base.wet_at(cache, WHOLE, (n, n)) > 0
    first = functools.reduce(lambda a, b: np.where(a.any(axis=2, keepdims=True), a, b), parts)
    edge = base.MARGIN // GRID
    inside = np.zeros((n, n), bool)
    inside[edge:-edge, edge:-edge] = True
    smooth = cv2.blur(first, (5, 5))
    wet = np.where(inside, wet, (smooth.max(axis=2) < 62) | (smooth[:, :, 2] > smooth[:, :, 0] + 6) & (smooth[:, :, 0] < 90))
    open_ = cv2.distanceTransform(wet.astype(np.uint8), cv2.DIST_L2, 5) * GRID > 9000
    left, shares, shifts, before = np.ones((n, n), np.float32), [], [], None
    for part in parts:
        there = cv2.morphologyEx(part.any(axis=2).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        away_ = np.clip(cv2.distanceTransform(np.pad(there, 1, constant_values=1), cv2.DIST_L2, 5)[1:-1, 1:-1] * GRID / 6000 - 0.15, 0, 1)
        shares.append((left * away_).astype(np.float32))
        there = there > 0
        sea = part[open_ & there]
        water = SEA - np.median(sea, axis=0) if len(sea) > 50 else np.zeros(3)
        land, both = np.zeros(3), ~wet & there & (before is not None and before.any(axis=2))
        if before is not None and both.sum() > 200:
            land = np.median(before[both] - part[both], axis=0)
        shifts.append((water, land))
        fixed = np.clip(part + np.where(wet[:, :, None], 0, land), 1, 255) * there[:, :, None]
        before = fixed if before is None else np.where(before.any(axis=2, keepdims=True), before, fixed)
        left = left - shares[-1]
    print("passes:", *(f"water {np.round(w)} land {np.round(l)}" for w, l in shifts), f"bare {(left > 0.5).mean():.3f}", flush=True)
    return shares, shifts, wet.astype(np.float32)


def composed(cache, box, size, pad=4):
    """The pictures of a box put together, with the open water far from the shores in SEA's colour."""
    metres = (box[2] - box[0]) / size[0]
    box, size = (box[0] - pad * metres, box[1] - pad * metres, box[2] + pad * metres, box[3] + pad * metres), (size[0] + 2 * pad, size[1] + 2 * pad)
    shares, shifts, water_ = passes(cache)
    x = ((box[0] - WHOLE[0]) + (np.arange(size[0]) + 0.5) * metres) / GRID - 0.5
    y = ((WHOLE[3] - box[3]) + (np.arange(size[1]) + 0.5) * metres) / GRID - 0.5
    east, north = np.abs(x * GRID + GRID / 2 + WHOLE[0]) < HALF, np.abs(y * GRID + GRID / 2 - WHOLE[3]) < HALF
    x, y = (v.astype(np.float32) for v in np.meshgrid(x, y))
    at = lambda grid: cv2.remap(grid, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    wet = np.where(north[:, None] & east[None], base.wet_at(cache, box, size).astype(np.float32), at(water_))
    wet = cv2.GaussianBlur(wet.astype(np.float32), (0, 0), 0.8)[:, :, None]
    total, weight = np.zeros((size[1], size[0], 3), np.float32), np.zeros((size[1], size[0], 1), np.float32)
    for k, (share, (water, land)) in enumerate(zip(shares, shifts)):
        share = at(share)[:, :, None]
        if share.max() < 0.004:
            continue
        part = seen(cache, k, box, size)
        share = share * part.any(axis=2, keepdims=True)
        total += share * (part + wet * water.astype(np.float32) + (1 - wet) * land.astype(np.float32))
        weight += share
    found = np.where(weight > 0.02, total / np.maximum(weight, 0.02), SEA.astype(np.float32))
    far = at(offing(cache))[:, :, None] * (wet > 0.5)
    return np.clip(found * (1 - far) + SEA.astype(np.float32) * far, 1, 255).astype(np.uint8)[pad:-pad, pad:-pad]


@base.once("offing.npy")
def offing(cache):
    """How much of the water's own colour gives way to SEA every GRID metres: mud and glint differ from day to day, the shallows do not."""
    off = cv2.distanceTransform(passes(cache)[2].astype(np.uint8), cv2.DIST_L2, 5) * GRID
    return np.clip((off - 5000) / 8000, 0, 1).astype(np.float32)


def pieced(cache, name, box, metres, side):
    """The pictures of a square box, `metres` a pixel, worked through in blocks of `side` metres."""
    saved, many, n = cache / f"{name}.npy", round((box[2] - box[0]) / side), round(side / metres)
    if not saved.exists():
        part = cache / f"{name}-part.npy"
        whole = np.lib.format.open_memmap(part, "w+", np.uint8, (many * n, many * n, 3))
        offing(cache)  # what all blocks share

        def block(place):
            row, col = place
            west, north = box[0] + col * side, box[3] - row * side
            whole[row * n:(row + 1) * n, col * n:(col + 1) * n] = composed(cache, (west, north - side, west + side, north), (n, n))
        with ThreadPoolExecutor(22) as pool:
            for k, _ in enumerate(pool.map(block, np.ndindex(many, many))):
                if k % 60 == 0:
                    print(f"{name}: {k} of {many ** 2}", flush=True)
        whole.flush()
        del whole
        part.replace(saved)
    return np.load(saved, mmap_mode="r")


def overview(cache):
    return pieced(cache, "overview", WHOLE, 50, 17200)


def space(cache):
    """The map 10 m a pixel, without the shadows of towers, which fall on other ground than the page's own."""
    saved = cache / "bright.npy"
    if not saved.exists():
        whole = pieced(cache, "space", base.CUBA, 10, 16000)
        part = cache / "bright-part.npy"
        made = np.lib.format.open_memmap(part, "w+", np.uint8, whole.shape)
        mask, n, edge = base.sea(cache), len(whole), 60

        def strip(top):
            a, b = max(0, top - edge), min(n, top + 1600 + edge)
            some = np.array(whole[a:b]).astype(np.float32)
            dry = (cv2.resize(mask[a // 2:(b + 1) // 2], (n, b - a), interpolation=cv2.INTER_NEAREST) == 0).astype(np.float32)
            light = some.mean(axis=2)
            share = np.maximum(cv2.blur(dry, (61, 61)), 1e-3)
            usual = cv2.blur(light * dry, (61, 61)) / share
            lush = np.clip((2 * some[:, :, 1] - some[:, :, 0] - some[:, :, 2] - 4) / 10, 0, 1)
            # Only in the plain by the sea: on a mountain the shadows belong to the ground.
            low = cv2.resize(np.array(ground(cache)[a // 3:(b + 2) // 3]), (n, b - a), interpolation=cv2.INTER_LINEAR) < 60
            dark = np.clip((0.86 * usual - light) / (0.2 * usual + 1), 0, 1) * (1 - lush) * dry * low
            local = cv2.blur(some * dry[:, :, None], (61, 61)) / share[:, :, None]
            some += (dark * 0.85)[:, :, None] * (local * 0.97 - some)
            made[top:top + 1600] = np.clip(some, 1, 255).astype(np.uint8)[top - a:top - a + 1600]
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(strip, range(0, n, 1600)))
        made.flush()
        del made
        part.replace(saved)
        print("bright.npy", flush=True)
    return np.load(saved, mmap_mode="r")


def tone(cache):
    """A factor and an offset for each colour that make the land as warm and as light as sand is to the eye."""
    return np.array([[1.10, 1.03, 0.95], [4.0, 3.0, 2.0]])


# The ground.

@base.once("ground.npy")
def ground(cache):
    """The ground 30 m apart. In the plains the towers and houses are taken out of the Copernicus model. The mountains stay as they are."""
    city.MAP = base.around(0, 0)
    n = round(SPAN / 30)
    lon, lat = city.convert(city.MAP, *np.meshgrid(base.CUBA[::2], base.CUBA[1::2]), "EPSG:4326")
    key, found = base.ask(PLANETARY + "sas/v1/token/cop-dem-glo-30").json()["token"], np.zeros((n, n), np.float32)
    items = base.search("cop-dem-glo-30", (lon.min(), lat.min(), lon.max(), lat.max()))
    with ThreadPoolExecutor(6) as pool:
        for part in pool.map(lambda item: city.warp(f"{item['assets']['data']['href']}?{key}", base.CUBA, (n, n), [1]), items):
            if part is not None:
                found = np.where(part[0] != 0, part[0], found)
    flat = cv2.GaussianBlur(cv2.morphologyEx(found, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))), (0, 0), 4.0)
    wide = cv2.morphologyEx(found, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    around = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41))
    rough = cv2.dilate(flat, around) - cv2.erode(flat, around)
    share = cv2.GaussianBlur(np.clip((rough - 25) / 35, 0, 1), (0, 0), 8.0)
    return flat * (1 - share) + cv2.GaussianBlur(np.where(rough > 120, found, wide), (0, 0), 0.9) * share


def store(heights):
    """height.bin: each point as the step from the one above it and then from the one to its left, deflated. Above 20 m to the metre."""
    heights = np.where(heights > 200, np.rint(heights / 10) * 10, heights).astype(np.int16)
    steps = np.diff(np.diff(heights.astype(np.int32), axis=0, prepend=0), axis=1, prepend=0).astype("<i2")
    (base.DEST / "height.bin").write_bytes(zlib.compress(steps.tobytes(), 9))


# What stands on it.

@base.once("known.npy")
def known(cache):
    """East and north, footprint in m² and height of every building whose height or storeys are mapped."""
    table = pyarrow.parquet.read_table(cache / "beam-building.parquet", columns=["bbox", "height", "num_floors", "geometry"])
    high = np.array(table["height"].to_pylist(), float)
    floors = np.array(table["num_floors"].to_pylist(), float)
    high = np.where(np.isfinite(high), high, floors * 3.5 + 1)
    some = np.flatnonzero(np.isfinite(high) & (high > 2.5))
    shapes = shapely.transform(shapely.from_wkb(table["geometry"].take(some).to_pylist()), away)
    at = shapely.get_coordinates(shapely.centroid(shapes))
    return np.column_stack([at, shapely.area(shapes), high[some]])


@functools.lru_cache(maxsize=1)
def near_known(cache):
    rows = known(cache)
    return rows, cKDTree(rows[:, :2])


def tall(rows, cache, square):
    """Give every building without a mapped height one: that of its mapped neighbours of like size, or what is usual for its size."""
    table, tree = near_known(cache)
    west, north = base.corner(square)
    for row in rows:
        if row["height"] or row["num_floors"]:
            continue
        shape = row["shape"]
        size, spot = shape.area, shape.representative_point()
        luck = (int(spot.x) * 7919 + int(spot.y) * 104729) % 1000 / 1000
        row["height"] = 3.2 if size < 70 else 4.2 + 4.3 * (luck > 0.25) if size < 700 else 7.5 + 8 * luck if size < 1500 else 9.0 + 3 * luck
        if row["class"] == "mosque":
            row["height"] = 5.5 + min(6.0, size / 350)
            continue
        if row["class"] in ("warehouse", "industrial", "hangar"):
            row["height"] = 9.0 + 4 * luck
            continue
        if row["class"] in ("villa", "house", "detached", "residential_villa", "terrace", "semidetached_house") or size < 150:
            continue
        like = [table[k] for k in tree.query_ball_point((west + spot.x, north - spot.y), 450) if 0.55 < table[k][2] / size < 1.8]
        if len(like) >= 2:
            like.sort(key=lambda r: math.hypot(r[0] - west - spot.x, r[1] - north + spot.y))
            usual = float(np.median([r[3] for r in like[:7]]))
            row["height"] = round(min(usual, 75.0) * (0.82 + 0.3 * luck), 1)


@base.once("kinds.npy")
def kinds(cache):
    """What each tile gets: 0 nothing, 1 files of its own, 2 a sharp photo too, 3 only a share in the photo of 4 km."""
    n = SPAN // TILE
    at = lambda x, y: (int((HALF - y) // TILE), int((x + HALF) // TILE))
    x, y = base.boxes(cache, "building")
    inside = (np.abs(x) < HALF) & (np.abs(y) < HALF)
    houses = np.histogram2d(HALF - y[inside], x[inside] + HALF, (n, n), ((0, SPAN), (0, SPAN)))[0]
    north, east = np.meshgrid(HALF - (np.arange(n) + 0.5) * TILE, (np.arange(n) + 0.5) * TILE - HALF, indexing="ij")
    (x0, y0), (x1, y1) = base.place(*UAE[:2]), base.place(*UAE[2:])
    coast = (east > x0) & (east < x1) & (north > y0) & (north < y1)
    found = np.where(houses >= np.where(coast, HOUSES, TOWNS), 1, 0)
    (x0, y0), (x1, y1) = base.place(24.94, 54.96), base.place(25.36, 55.46)
    found[(found == 1) & (houses >= SHARP) & (east > x0) & (east < x1) & (north > y0) & (north < y1)] = 2
    for x, y in base.runways(cache):
        found[at(x, y)] = max(1, found[at(x, y)])
    for _, lat, lon, _ in hormuz.PLACES:
        found[at(*base.place(lat, lon))] = 2
    land = 1 - base.sea(cache)[:SPAN // 20, :SPAN // 20].reshape(n, 50, n, 50).mean(axis=(1, 3))
    found[(found == 0) & (land > 0.02)] = 3
    print(f"tiles: {np.bincount(found.ravel())}", flush=True)
    return found


# South, west, north and east of the communities whose villas wear tiled hipped roofs, and the colour of the tiles.
TILED = [
    (25.0480, 55.1500, 25.0850, 55.1990, (196, 158, 122)),  # Emirates Hills, the Springs, the Meadows and the Lakes
    (25.0480, 55.1380, 25.0640, 55.1600, (186, 112, 82)),   # Jumeirah Islands
    (25.0280, 55.1420, 25.0480, 55.1720, (184, 104, 76)),   # Jumeirah Park
    (25.0300, 55.2450, 25.0720, 55.2850, (200, 166, 132)),  # Arabian Ranches
    (25.0960, 55.1080, 25.1340, 55.1620, (196, 138, 104)),  # the fronds of Palm Jumeirah
    (25.0300, 55.2000, 25.0480, 55.2300, (190, 128, 96)),   # Victory Heights
    (24.9980, 55.1500, 25.0120, 55.1750, (188, 126, 96)),   # Green Community
    (25.0120, 55.1850, 25.0300, 55.2150, (190, 134, 104)),  # Jumeirah Golf Estates
    (25.6650, 55.7600, 25.7050, 55.8050, (192, 120, 88)),   # Al Hamra Village
    (25.1650, 55.2350, 25.1830, 55.2560, (206, 178, 146)),  # Al Safa Park's villas
]


def tiled(x, y):
    """The colour of the tiles at a point of the square, in metres east and south of its corner, or None."""
    lon, lat = (float(v[0]) for v in city.convert(city.MAP, [x - city.WIDTH / 2], [city.HEIGHT / 2 - y], "EPSG:4326"))
    return next((colour for s, w, n, e, colour in TILED if s < lat < n and w < lon < e), None)


def tints(houses, seen):
    """What colour each roof has. A pixel of 10 m holds a house and what lies round it, so that the roof differs from its surroundings more than
    the pixel does, and is stronger in colour."""
    if not houses:
        return np.zeros((0, 3))
    seen = seen.astype(np.float32)
    round_ = cv2.blur(seen, (9, 9))
    spots = np.array([part.representative_point().coords[0] for part in houses], np.float32) / 10 + 1.5
    size = np.array([part.area for part in houses], np.float32)
    grid = np.resize(spots, (-(-len(spots) // 1000), 1000, 2))  # OpenCV takes no more than 32,767 in a row
    at = lambda picture: cv2.remap(picture, grid, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).reshape(-1, 3)[:len(spots)]
    sharp, soft = at(seen), at(cv2.blur(seen, (3, 3)))
    near = np.where(size[:, None] > 900, soft, sharp)
    full = np.clip(size / 260, 0.45, 1.0)[:, None]  # how much of its pixel a roof fills
    roof = np.maximum(at(round_) + (near - at(round_)) / full, 20)
    grey = np.maximum(roof.mean(1, keepdims=True), 1)
    cast = np.median(roof / grey, axis=0)  # the sand in the air warms them all
    roof = (grey * 1.1 + 6) * (roof / grey / cast) ** 1.45 * cast ** 0.85
    rng = np.random.default_rng(len(houses))
    own = np.array(base.ROOFS, np.float32)[rng.integers(0, len(base.ROOFS), len(houses))]
    share = np.where(size < 500, 0.4, 0.16)[:, None]  # no two houses are alike, which 10 m a pixel does not show
    roof = np.clip(roof * (1 - share) + own * share, (62, 62, 60), (240, 238, 232))
    for k, part in enumerate(houses):
        if 45 < size[k] < 900 and (tile := tiled(*part.representative_point().coords[0])):
            roof[k] = roof[k] * 0.3 + np.array(tile) * (0.66 + 0.1 * rng.random())
    return roof


def halved(shape, deep=2):
    """An outline in right angles as the rectangles that it is made of."""
    rect = shape.minimum_rotated_rectangle
    if deep == 0 or shape.area > 0.86 * rect.area:
        return [shape]
    ring, best = np.asarray(shape.exterior.coords)[:-1], None
    for i, p in enumerate(ring):
        before, after = ring[i - 1], ring[(i + 1) % len(ring)]
        for q in (before, after):
            way = (p - q) / max(1e-6, np.hypot(*(p - q)))
            pieces = [s for s in shapely.ops.split(shape, shapely.LineString([p - way * 0.01, p + way * 200])).geoms if s.area > 12]
            if len(pieces) == 2:
                fit = sum(s.area for s in pieces) / sum(s.minimum_rotated_rectangle.area for s in pieces)
                best = max(best or (0, None), (fit, pieces), key=lambda b: b[0])
    return [part for piece in best[1] for part in halved(piece, deep - 1)] if best and best[0] > shape.area / rect.area + 0.04 else [shape]


def hipped(parts, _):
    """The parts of buildings, with hipped roofs on the villas of the tiled communities."""
    found = []
    for shape, low, top, plain, rise in parts:
        high = top - low
        if rise or plain or not 45 < shape.area < 900 or not 2.6 < high < 13 or not tiled(*shape.representative_point().coords[0]):
            found.append((shape, low, top, plain, rise))
            continue
        for piece in halved(shapely.simplify(shape, 0.6)):
            (_, size, _) = rect = cv2.minAreaRect(np.asarray(piece.exterior.coords, np.float32))
            ring = shapely.Polygon(cv2.boxPoints(rect))
            if min(size) > 3.4 and piece.area > 0.72 * size[0] * size[1] and min(ring.bounds) > 1 and max(ring.bounds) < base.SIDE * TILE - 1:
                up = min(0.27 * min(size), 0.4 * high)
                found.append((ring, low, max(low + 2.4, top - 0.4 * up), plain, up))
            else:
                found.append((piece, low, top - 0.5, plain, 0))
    return found


def painted(cache, square):
    """The photo of a square, with the fields of solar panels that are mapped one by one, the aprons of the airports and the runways."""
    picture = cuban_paint(cache, square)
    spot = lambda xy: np.rint(np.asarray(xy) * city.PX / TILE * 16 - 8).astype(np.int32)
    roofs = np.array([row["shape"] for row in city.overture("building")])
    tree = shapely.STRtree(roofs)
    for row in city.overture("infrastructure"):
        if row["class"] == "apron" and row["shape"].geom_type in ("Polygon", "MultiPolygon"):
            shape = shapely.make_valid(row["shape"])
            under = tree.query(shape, predicate="intersects")
            for part in shapely.get_parts(shapely.difference(shape, shapely.union_all(shapely.make_valid(roofs[under]))) if len(under) else shape):
                if part.geom_type == "Polygon" and part.area > 50:
                    (x0, y0), (x1, y1) = (np.clip(v, 0, len(picture)) for v in ((np.floor(np.array(part.bounds[:2]) * city.PX / TILE) - 2).astype(int), (np.ceil(np.array(part.bounds[2:]) * city.PX / TILE) + 2).astype(int)))
                    if x1 > x0 and y1 > y0:
                        mask = np.zeros((y1 - y0, x1 - x0), np.uint8)
                        cv2.fillPoly(mask, [spot(ring.coords) - np.array([x0, y0], np.int32) * 16 for ring in (part.exterior, *part.interiors)], 255, cv2.LINE_AA, 4)
                        share = mask[:, :, None].astype(np.float32) / 255 * 0.8
                        picture[y0:y1, x0:x1] = (picture[y0:y1, x0:x1] * (1 - share) + np.array([176, 171, 162], np.float32) * share).astype(np.uint8)
    for row in city.overture("infrastructure"):
        if row["class"] == "generator":
            for part in shapely.get_parts(row["shape"]):
                if part.geom_type == "Polygon" and part.area < 20000:
                    cv2.fillPoly(picture, [spot(part.exterior.coords)], (38, 46, 68), cv2.LINE_AA, 4)
        elif row["class"] in ("runway", "taxiway") and row["shape"].geom_type == "LineString":
            wide = 50 if row["class"] == "runway" else 24
            cv2.polylines(picture, [spot(row["shape"].coords)], False, (92, 91, 90) if wide == 50 else (116, 114, 110), round(wide * city.PX / TILE), cv2.LINE_AA, 4)
    return picture


def berths():
    """Boats side by side along the short docks of the marinas. Which berth is taken is made up."""
    rng, water, found = np.random.default_rng(len(city.NAME) + int(city.NAME[-4:])), city.raster("water"), []
    for row in city.overture("infrastructure"):
        if row["class"] != "pier" or row["shape"].geom_type != "LineString" or not 15 < row["shape"].length < 260:
            continue
        line = row["shape"]
        for at in np.arange(4, line.length - 3, 5.6):
            p, q = (np.array(line.interpolate(at + d).coords[0]) for d in (0, 1))
            ahead = (q - p) / max(1e-6, np.hypot(*(q - p)))
            for side in (np.array([-ahead[1], ahead[0]]), np.array([ahead[1], -ahead[0]])):
                long = float(rng.choice([8, 10, 12, 15], p=[0.3, 0.35, 0.25, 0.1]))
                half = min(2.3, long / 5.2)
                ring = [p + ahead * u + side * v for u, v in ((-half, 1.6), (half, 1.6), (half, 1.6 + long), (-half, 1.6 + long))]
                spots = np.array([*ring, p + side * (long + 8)]).astype(int)
                if rng.random() < 0.72 and (spots > 30).all() and (spots < city.WIDTH - 30).all() and water[spots[:, 1], spots[:, 0]].all():
                    found.append((shapely.Polygon(ring), 0.8 + 0.13 * long))
    tree, gone = shapely.STRtree([hull for hull, _ in found]), set()
    for k, (hull, _) in enumerate(found):
        if k not in gone:
            gone |= {j for j in tree.query(hull, predicate="intersects") if j > k}
    return [berth for k, berth in enumerate(found) if k not in gone]


@base.once("cranes.pkl")
def cranes(cache):
    """The corners of every crane on the map, which Overture leaves out, as latitude and longitude."""
    import osmium
    west, south, east, north = base.BOX
    found = []
    for url in base.EXTRACTS:
        for thing in osmium.FileProcessor(str(cache / url.rsplit("/", 1)[1])).with_locations().with_filter(osmium.filter.TagFilter(("man_made", "crane"))):
            line = [(thing.location.lat, thing.location.lon)] if thing.is_node() else [(n.lat, n.lon) for n in thing.nodes if n.location.valid()] if thing.is_way() else []
            if line and south < line[0][0] < north and west < line[0][1] < east:
                found.append(line)
    print(f"{len(found)} cranes", flush=True)
    return found


cuban_paint, plain_build = base.paint, base.build


def build(cache, square, pictures=True):
    """A square as build_florida.py makes it, and then without the rasters that nothing needs again."""
    hormuz.CRANES = cranes(cache)
    plain_build(cache, square, pictures)
    for name in ("photo", "top", "built", "deck"):
        (cache / f"square-{square[0]:02}{square[1]:02}" / f"{name}.npy").unlink(missing_ok=True)


COUNTRIES = ("United Arab Emirates", "Oman", "Iran")


def borders():
    """borders.json, as Florida's. The waters round Abu Musa and the Tunbs, which Iran holds and the Emirates claim, are a zone of their own."""
    zones, near, disputed = {}, {}, []
    for row, shape in base.layer("eez"):
        if row["pol_type"] == "Overlapping claim":
            disputed.append(shape)
        elif row["territory1"] in COUNTRIES:
            zones[row["territory1"]] = shape
    for row, shape in base.layer("eez_12nm"):
        if row["territory1"] in COUNTRIES:
            near[row["territory1"]] = shape
    disputed, beyond = shapely.union_all(disputed), {}
    for name in COUNTRIES:
        # What lies behind a country's baselines is its own water too. A coast, unlike a border at sea, makes its outline long for its size.
        parts = [p for p in shapely.get_parts(shapely.difference(zones[name], near[name].buffer(60))) if p.geom_type == "Polygon" and p.area > 2e7]
        seaward = [p for p in parts if p.area > 3e8 and p.length / math.sqrt(p.area) < 9]
        beyond[name] = shapely.union_all(seaward)
        inner = [p.buffer(150) for p in parts if not any(p is q for q in seaward)]
        near[name] = shapely.simplify(shapely.difference(shapely.union_all([near[name].buffer(150), *inner]).buffer(-150), disputed), 40)
    lines = [(sorted((row["territory1"], row["territory2"])), part) for row, shape in base.layer("eez_boundaries") if row["territory1"] in COUNTRIES and row["territory2"] in COUNTRIES
             for part in shapely.get_parts(shapely.line_merge(shape)) if part.length > 500]
    data = dict(waters=[*(dict(name=name, rings=base.rings(near[name])) for name in COUNTRIES), dict(name="Abu Musa and the Tunbs", rings=base.rings(disputed))],
                beyond=[dict(name=name, rings=base.rings(beyond[name])) for name in COUNTRIES], lines=[dict(between=names, points=np.rint(np.asarray(part.coords)).astype(int).ravel().tolist()) for names, part in lines])
    (base.DEST / "borders.json").write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    (base.DEST / "fleet.bin").write_bytes(hormuz.kit.pack(hormuz.fleet()))
    print(f"borders: {(base.DEST / 'borders.json').stat().st_size // 1024} KB, {len(lines)} lines, and the tankers: {(base.DEST / 'fleet.bin').stat().st_size // 1024} KB", flush=True)


def sources(cache):
    """Everything from the net that the other stages need, several things at a time."""
    base.DEST.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(base.overture, cache), pool.submit(base.streetmap, cache), pool.submit(granules, cache)]
        [job.result() for job in jobs]
    if not (cache / "beam-building-overture.parquet").exists():
        hormuz_infill.add(cache, iran(), away, back, HALF, space(cache))
    base.sea(cache)
    with ThreadPoolExecutor(3) as pool:
        [job.result() for job in [pool.submit(ground, cache), pool.submit(cranes, cache), pool.submit(lambda: (overview(cache), space(cache)))]]


def canopies(cache, square, picture):
    """x, y, height and crown radius of trees: where the satellite saw green, and palms in rows along many of the avenues of the Emirates."""
    rng, side = np.random.default_rng(square[0] * 100 + square[1] + 7), SIDE * TILE
    top, left = round((HALF - base.corner(square)[1]) / 10), square[1] * SIDE * 100
    seen = np.array(space(cache)[top:top + SIDE * 100, left:left + SIDE * 100]).astype(np.float32)
    green = np.clip((2 * seen[:, :, 1] - seen[:, :, 0] - seen[:, :, 2] - 3) / 16, 0, 0.9)
    n = 2600 * SIDE * SIDE
    xy = rng.uniform(2, side - 2, (n, 2))
    xy = xy[rng.random(n) < green[xy[:, 1].astype(int) // 10, xy[:, 0].astype(int) // 10]]
    high = rng.gamma(7, 1.0, len(xy)).clip(3, 15)
    found = [np.column_stack([xy, high, np.clip(high * rng.uniform(0.25, 0.42, len(xy)), 1.3, 5.0)])]
    clear = cv2.dilate(np.array(city.raster("built")), np.ones((5, 5), np.uint8)) | (np.array(city.raster("water")) > 0)
    for row in city.overture("segment"):
        if row["subtype"] == "road" and row["shape"].geom_type == "LineString":
            cv2.polylines(clear, [np.rint(np.asarray(row["shape"].coords)).astype(np.int32)], False, 1, city.ROADS.get(row["class"], 4) + 2)
    for row in city.overture("infrastructure"):
        wide = {"runway": 300, "taxiway": 90, "taxilane": 60}.get(row["class"])
        if wide and row["shape"].geom_type == "LineString":
            cv2.polylines(clear, [np.rint(np.asarray(row["shape"].coords)).astype(np.int32)], False, 1, wide)
    for row in city.overture("segment"):
        line, wide = row["shape"], {"trunk": 15, "primary": 14, "secondary": 12, "tertiary": 9}.get(row["class"])
        if wide and line.geom_type == "LineString" and line.length > 60 and int(line.length * 100) % 100 < 55:
            x, y = line.centroid.coords[0]
            lon, lat = back(np.array([[base.corner(square)[0] + x, base.corner(square)[1] - y]]))[0]
            if lat > 26.05 or lon > 56.4:
                continue
            at = np.arange(6, line.length - 6, 13.0)
            p, q = (shapely.get_coordinates(shapely.line_interpolate_point(line, at + d)) for d in (0, 1))
            out = np.column_stack([p[:, 1] - q[:, 1], q[:, 0] - p[:, 0]])
            for f in (-1, 1):
                spots = p + out * f * (wide / 2 + 3.4)
                found.append(np.column_stack([spots, rng.uniform(8.3, 13, len(spots)), rng.uniform(1.9, 2.5, len(spots))]))
    found = np.concatenate(found)
    found = found[(found[:, :2] > 2).all(axis=1) & (found[:, :2] < side - 2).all(axis=1)]
    return found[clear[found[:, 1].astype(int), found[:, 0].astype(int)] == 0]


def nothing(*_):
    """What Florida and Cuba need and this map does not."""


base.google = base.storeys = nothing
base.BERTHS, base.canopies = berths, canopies
base.cuba, base.overview, base.tone = space, overview, tone
base.cuban_ground, base.store, base.borders = ground, store, borders
base.TINT, base.roofed = tints, hipped
base.kinds, base.tall, base.paint, base.build = kinds, tall, painted, build

if __name__ == "__main__":
    base.main(sources)
