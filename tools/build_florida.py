"""Build Florida Sim, the KestrelBeam map from Miami in Florida to Havana in Cuba: 280 km east to west and 336 km north to south.

Run python tools/build_florida.py DIRECTORY [STAGE ...] to cache the source data in DIRECTORY: about 2 GB, and 175 GB of rasters, which can go afterwards. It
takes about an hour. Nearly all of the map is sea, so only the tiles where people live get files of their own, and the land is worked
through in squares of 8 km by the same steps as San Diego's (build_beam_city.py, build_beam_detail.py). Requires what those need.
"""
import argparse
import functools
import itertools
import json
import math
import pickle
import shutil
import threading
import time
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import cv2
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

import beam_dress
import beam_landmarks
import beam_roads
import build_beam_city as city
import build_beam_detail as detail
from beam_landmarks import florida
from build_beam_city import PLANETARY, PX, SEA, SOFTER, TILE

ROOT = city.DEST
DEST, AROUND = ROOT / "florida", ROOT / "florida-around"
SIGHTS = florida                # whose PLACES and everything() stand on the map
ORIGIN = (24.275, -81.365)      # latitude and longitude of the projection's
EAST = -16000                   # m from there to the middle of the map, which once reached less far west
WIDE, HIGH = 280000, 336000     # m
COLS, ROWS = WIDE // TILE, HIGH // TILE
WIDTHS = np.array((4, 1, 2, 3, 4, 3, 4, 2, 3))  # words of a record in each of city.SECTIONS
SIDE = 8                        # tiles on each side of the squares that are worked through
TOP = 4                         # rows of tiles of the first squares that lie north of the map
WILD = 1024                     # px of the photo of 4 km where nobody lives
TOGETHER = 2                    # tiles on each side of a detail file: Cloudflare takes 20,000 files for the whole site
MARGIN = 20000                  # m of sea and land round the map, in one coarse photo
STEP = 200                      # m between the points of the coarse ground
META = {}                       # more for site.json
RIM = 400                       # m between those of the land round the map
STRAIT = -40000                 # m north of the middle: Florida lies beyond this line, and Cuba on this side
FEW, MANY, SHARP = 20, 250, 150  # buildings that make a tile worth files of its own, in Florida and in Cuba, and a sharp photo
# South, west, north and east of two places in Cuba with more to see than their number of houses says, and how many are enough there.
CLOSER = [(23.115, -81.33, 23.22, -81.10, 20), (23.03, -82.52, 23.19, -82.22, 80)]  # Varadero, and Havana to its edges
HARBOR = (23.112, -82.3535, 23.1475, -82.311)  # south, west, north and east of Havana's, behind its narrow mouth
BOX = (-83.25, 22.45, -79.85, 26.05)
GOOGLE = "https://storage.googleapis.com/open-buildings-temporal-data/"
EXTRACTS = ("https://download.geofabrik.de/north-america/us/florida-latest.osm.pbf", "https://download.geofabrik.de/central-america/cuba-latest.osm.pbf")
# What is Cuban about the ground: the lowest land, how many houses have a pitched roof there and in Florida, one parked car in so many, the share of
# palms, what lays boats at the docks, how uneven the ground's colour is at 2, 8 and 36 m, and the colours of flat concrete, tar, rust and tiles. build_hormuz.py has its own, as it has for all above.
TINT = None                     # the colours of all roofs by their outlines and the satellite's picture, where that can tell them
LOW, PITCHED, CARS, PALMS, BERTHS, ROUGH = 0.3, (0.1, 0.72), 4, 0.3, None, (7.0, 9.0, 6.0)
ROOFS = [(178, 174, 166), (156, 152, 146), (196, 192, 184), (134, 130, 126), (168, 156, 140), (186, 178, 160), (150, 104, 82), (166, 116, 90), (142, 134, 128), (204, 202, 198)]
# Bridges that rise for boats: where, how high the road runs there and what the map's data does not say, in metres.
HUMPS = [(24.7000, -81.1690, 21.5), (25.1846, -80.3893, 21.5), (25.2885, -80.3790, 21.5), (24.8385, -80.7760, 21.5), (24.6605, -81.4340, 14.0),
         (24.6563, -81.2830, 9.0), (24.9530, -80.5880, 9.0), (24.8060, -80.8500, 7.0)]


def around(east, north):
    """A map projection whose origin lies so many metres from the middle of the map."""
    return f"+proj=tmerc +lat_0={ORIGIN[0]} +lon_0={ORIGIN[1]} +k=1 +x_0={-east - EAST} +y_0={-north} +ellps=GRS80 +units=m +no_defs"


def corner(square):
    """Metres east and north of the middle of the map to the north-west corner of a square."""
    return square[1] * SIDE * TILE - WIDE / 2, HIGH / 2 - (square[0] * SIDE - TOP) * TILE


def aim(cache, square=None):
    """Turn the modules that built San Diego to one square of this map, (row, column), or to its middle."""
    if square:
        row, col = square
        west, north = corner(square)
        city.MAP = around(west + SIDE * TILE / 2, north - SIDE * TILE / 2)
        city.NAME, city.CACHE = f"square-{row:02}{col:02}", cache / f"square-{row:02}{col:02}"
        city.CACHE.mkdir(parents=True, exist_ok=True)
        city.WIDTH = city.HEIGHT = detail.WIDTH = detail.HEIGHT = SIDE * TILE
        city.COLS = city.ROWS = detail.COLS = detail.ROWS = SIDE
        city.UP, city.DEST, detail.DEST = 0, cache / "out", cache / "out"
        city.overture.cache_clear()
    else:
        city.MAP = around(0, 0)


def place(lat, lon):
    """Metres east and north of the middle of the map."""
    x, y = city.convert("EPSG:4326", [lon], [lat], around(0, 0))
    return float(x[0]), float(y[0])


def once(name):
    """Keep what a step made in a file of the cache, and in memory: nobody may write to it."""
    def wrap(make):
        lock = threading.RLock()

        def step(cache):
            with lock:
                return kept(cache)

        @functools.lru_cache(maxsize=1)
        def kept(cache):
            saved = cache / name
            if not saved.exists():
                start = time.time()
                made = make(cache)
                part = saved.with_suffix(".part")
                with open(part, "wb") as file:
                    np.save(file, made) if name.endswith(".npy") else pickle.dump(made, file, pickle.HIGHEST_PROTOCOL)
                part.replace(saved)
                print(f"{name}: {time.time() - start:.0f} s", flush=True)
            return np.load(saved) if name.endswith(".npy") else pickle.loads(saved.read_bytes())  # written above, never downloaded
        return functools.wraps(make)(step)
    return wrap


def ask(url, tries=6, **options):
    for attempt in range(tries):
        try:
            reply = requests.get(url, timeout=120, **options)
            if reply.status_code < 400:
                return reply
            if reply.status_code not in (408, 429, 500, 502, 503, 504):
                reply.raise_for_status()
        except (requests.ConnectionError, requests.Timeout):
            pass
        time.sleep(3 * 2 ** attempt)
    raise OSError(f"{url[:120]} does not answer")


# The sources.

def overture(cache):
    """Overture's features over the whole map, where city.overture() looks for them."""
    west, south, east, north = BOX

    def fetch(kind):
        saved = cache / f"beam-{kind}.parquet"
        if not saved.exists():
            source = pyarrow.dataset.dataset(f"{city.OVERTURE}theme={city.THEMES[kind]}/type={kind}/", format="parquet",
                                             filesystem=pyarrow.fs.S3FileSystem(anonymous=True, region="us-west-2"))
            pyarrow.parquet.write_table(source.to_table(filter=city.within(west, south, east, north)), saved)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, city.THEMES))


def streetmap(cache):
    """The tags of the roads, where beam_roads.osm() looks for them."""
    saved = cache / "osm.pkl"
    if saved.exists():
        return
    import osmium
    west, south, east, north = BOX
    nodes, ways = {}, {}
    for url in EXTRACTS:
        extract = cache / url.rsplit("/", 1)[1]
        if not extract.exists():
            part = extract.with_suffix(".part")
            with requests.get(url, stream=True, timeout=60) as reply, open(part, "wb") as file:
                reply.raise_for_status()
                for chunk in reply.iter_content(1 << 20):
                    file.write(chunk)
            part.replace(extract)
        for way in osmium.FileProcessor(str(extract), osmium.osm.NODE | osmium.osm.WAY).with_locations().with_filter(osmium.filter.KeyFilter("highway")):
            if way.is_way():
                line = [(node.ref, node.lon, node.lat) for node in way.nodes if node.location.valid()]
                if line and west < line[0][1] < east and south < line[0][2] < north:
                    ways[way.id] = (dict(way.tags), [ref for ref, _, _ in line], [(lon, lat) for _, lon, lat in line])
            elif west < way.lon < east and south < way.lat < north and "ref" in way.tags:
                nodes[way.id] = (way.lon, way.lat, dict(way.tags))
    saved.write_bytes(pickle.dumps((nodes, ways), pickle.HIGHEST_PROTOCOL))


def boxes(cache, kind, *more):
    """The middles of Overture's features of a kind, in metres from the middle of the map, and other columns."""
    table = pyarrow.parquet.read_table(cache / f"beam-{kind}.parquet", columns=["bbox", *more])
    box = table["bbox"].combine_chunks()
    x, y = city.convert("EPSG:4326", *((np.asarray(box.field(f"{axis}min")) + np.asarray(box.field(f"{axis}max"))) / 2 for axis in "xy"), around(0, 0))
    return x, y, *(table[name] for name in more)


def runways(cache):
    """Points every 100 m along the runways on the map that are longer than 1,200 m."""
    table = pyarrow.parquet.read_table(cache / "beam-infrastructure.parquet", columns=["geometry"], filters=pc.field("class") == "runway")
    for shape in shapely.from_wkb(table["geometry"].to_pylist()):
        if shape.geom_type == "LineString":
            line = shapely.transform(shape, lambda xy: np.column_stack(city.convert("EPSG:4326", xy[:, 0], xy[:, 1], around(0, 0))))
            for at in np.arange(0, line.length + 1, 100) if line.length > 1200 else ():
                spot = line.interpolate(min(at, line.length))
                if abs(spot.x) < WIDE / 2 and abs(spot.y) < HIGH / 2:
                    yield spot.x, spot.y


@once("kinds.npy")
def kinds(cache):
    """What each tile gets: 0 nothing, 1 files of its own, 2 a sharp photo too, 3 only a share in the photo of 4 km."""
    def grid(x, y):
        """How many of these places lie on each tile."""
        inside = (np.abs(x) < WIDE / 2) & (np.abs(y) < HIGH / 2)
        return np.histogram2d(HIGH / 2 - y[inside], x[inside] + WIDE / 2, (ROWS, COLS), ((0, HIGH), (0, WIDE)))[0]
    houses = grid(*boxes(cache, "building"))
    x, y, classes = boxes(cache, "segment", "class")
    main = np.isin(np.array(classes.to_pylist(), object), ["motorway", "trunk", "primary"]) & (y > STRAIT)
    highways = grid(x[main], y[main])
    north = np.arange(ROWS)[:, None] * TILE < HIGH / 2 - STRAIT
    found = np.where(north, np.where((houses >= FEW) | (highways > 0), 1 + (houses >= SHARP), 0), houses >= MANY)
    for south, west, up, east, few in CLOSER:
        (x0, y0), (x1, y1) = place(south, west), place(up, east)
        there = tuple(slice(max(0, int(a // TILE)), int(b // TILE) + 1) for a, b in ((HIGH / 2 - y1, HIGH / 2 - y0), (x0 + WIDE / 2, x1 + WIDE / 2)))
        found[there] = np.maximum(found[there], houses[there] >= few)
    for x, y in runways(cache):  # people land there
        found[int((HIGH / 2 - y) // TILE), int((x + WIDE / 2) // TILE)] = 2 if y > STRAIT else 1
    for name, lat, lon, _ in SIGHTS.PLACES:
        x, y = place(lat, lon)
        found[int((HIGH / 2 - y) // TILE), int((x + WIDE / 2) // TILE)] = 2
    # What lies between gets a share in the coarser photos: all of Florida's land, and Cuba's near the coast and the towns.
    land = 1 - sea(cache)[:HIGH // 20, :WIDE // 20].reshape(ROWS, 50, COLS, 50).mean(axis=(1, 3))
    near = cv2.dilate((found > 0).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    found[(found == 0) & (land > 0.02) & (north | near)] = 3
    print(f"tiles: {np.bincount(found.ravel())}")
    return found


@once("sea.npy")
def sea(cache):
    """A mask of the sea and the lakes, 20 m a pixel, row by row from the north-west."""
    table = pyarrow.parquet.read_table(cache / "beam-water.parquet", columns=["subtype", "geometry"])
    mask, away = np.zeros((HIGH // 20, WIDE // 20), np.uint8), lambda xy: np.column_stack(city.convert("EPSG:4326", xy[:, 0], xy[:, 1], around(0, 0)))
    frame = shapely.box(*BOX)
    for kind, shape in zip(table["subtype"].to_pylist(), shapely.from_wkb(table["geometry"].to_pylist())):
        if kind == "human_made" or shape.geom_type not in ("Polygon", "MultiPolygon"):
            continue
        for part in shapely.get_parts(shapely.intersection(shapely.make_valid(shape), frame)):
            if part.geom_type == "Polygon":
                rings = [np.rint((away(np.asarray(ring.coords)) * (1, -1) + (WIDE / 2, HIGH / 2)) / 20 * 16 - 8).astype(np.int32) for ring in (part.exterior, *part.interiors)]
                low, high = rings[0].min(0) // 16 - 1, rings[0].max(0) // 16 + 2
                low, high = np.maximum(low, 0), np.minimum(high, mask.shape[::-1])
                if (high > low).all():
                    layer = np.zeros((high - low)[::-1], np.uint8)
                    cv2.fillPoly(layer, [ring - low.astype(np.int32) * 16 for ring in rings], 1, shift=4)
                    mask[low[1]:high[1], low[0]:high[0]] |= layer
    return mask


def squares(cache):
    """The squares with tiles that get files of their own."""
    found = np.pad(np.isin(kinds(cache), (1, 2)), ((TOP, -(ROWS + TOP) % SIDE), (0, 0))).reshape(-1, SIDE, COLS // SIDE, SIDE).any(axis=(1, 3))
    return [(int(row), int(col)) for row, col in np.argwhere(found)]


def own(cache, square):
    """The tiles of a square that get files of their own: row and column in the square and on the map, and their kind."""
    found = kinds(cache)
    for r, c in np.ndindex(SIDE, SIDE):
        at = square[0] * SIDE - TOP + r, square[1] * SIDE + c
        if 0 <= at[0] < ROWS and found[at] in (1, 2):
            yield (r, c), at, found[at]


def cuban(square):
    return corner(square)[1] - SIDE * TILE / 2 < STRAIT


def search(collection, box, when=None, **query):
    """Every item of one of Planetary Computer's collections over a box in degrees."""
    url, body, found = PLANETARY + "stac/v1/search", {"collections": [collection], "bbox": list(map(float, box)), "limit": 250, **query}, []
    if when:
        body["datetime"] = when
    while url:
        reply = requests.post(url, json=body, timeout=90)
        reply.raise_for_status()
        reply = reply.json()
        found += reply["features"]
        after = [link for link in reply["links"] if link["rel"] == "next"]
        url, body = (after[0]["href"], after[0].get("body", body)) if after else (None, None)
    return found


@once("naip.pkl")
def naip(cache):
    """The aerial photos of Florida, the newest first: (number, outline in degrees)."""
    west, south, east, north = -83.0, 24.35, -80.0, 25.9
    return [(item["id"], shapely.geometry.shape(item["geometry"])) for when in ("2025-01-01/2026-12-31", "2021-06-01/2023-12-31")
            for item in search("naip", (west, south, east, north), when)]


def healed(picture):
    """A photo without the thin black lines where two files of it meet."""
    dark = (picture.max(axis=2) < 14).astype(np.uint8)
    thin = dark & ~cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    lines = cv2.morphologyEx(thin, cv2.MORPH_OPEN, np.ones((25, 1), np.uint8)) | cv2.morphologyEx(thin, cv2.MORPH_OPEN, np.ones((1, 25), np.uint8))
    return cv2.inpaint(picture, cv2.dilate(lines, np.ones((5, 5), np.uint8)), 3, cv2.INPAINT_TELEA) if lines.any() else picture


def aerial(cache, name, box, size, bands="1,2,3"):
    """What the aerial photos show of a box in metres on the map, (size, size, 3), black where there is none. Planetary Computer
    renders it, which is a tenth of the bytes of the photos themselves."""
    saved = cache / "naip" / f"{name}.png"
    if saved.exists():
        return healed(np.array(Image.open(saved)))
    x, y = np.meshgrid(np.linspace(box[0], box[2], 9), np.linspace(box[3], box[1], 9))
    lon, lat = (v.reshape(9, 9) for v in city.convert(around(0, 0), x, y, "EPSG:4326"))
    west, south, east, north = lon.min(), lat.min(), lon.max(), lat.max()
    middles = lambda corners: cv2.remap(corners.astype(np.float64).astype(np.float32), *np.meshgrid(*[((np.arange(size) + 0.5) / size * 8).astype(np.float32)] * 2), cv2.INTER_LINEAR)
    at = middles((lon - west) / (east - west) * size - 0.5), middles((north - lat) / (north - south) * size - 0.5)
    picture, area = np.zeros((size, size, 3), np.uint8), shapely.box(west, south, east, north)
    for item, outline in naip(cache):
        empty = ~picture.any(axis=2)
        if empty.mean() < 0.002:
            break
        if not outline.intersects(area):
            continue
        ask_for = f"{PLANETARY}data/v1/item/bbox/{west:.7f},{south:.7f},{east:.7f},{north:.7f}/{size}x{size}.jpg"
        reply = ask(ask_for, params=dict(collection="naip", item=item, assets="image", asset_bidx=f"image|{bands}", nodata=0))
        part = cv2.cvtColor(cv2.imdecode(np.frombuffer(reply.content, np.uint8), cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
        # Beyond the photo it is black, but for the fringe that JPEG leaves.
        there = cv2.erode((part.max(axis=2) > 10).astype(np.uint8), np.ones((5, 5), np.uint8)) if (part.max(axis=2) <= 10).mean() > 0.002 else np.ones(part.shape[:2], np.uint8)
        part[there == 0] = 0
        part = cv2.remap(np.maximum(part, there[:, :, None]), *at, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        picture[empty] = part[empty]
    saved.parent.mkdir(exist_ok=True)
    Image.fromarray(picture).save(saved.with_suffix(".part"), "PNG", compress_level=1)
    saved.with_suffix(".part").replace(saved)
    return healed(picture)


def tile_box(row, col, side=1):
    west, north = col * TILE - WIDE / 2, HIGH / 2 - row * TILE
    return west, north - side * TILE, west + side * TILE, north


def photographs(cache):
    """Fetch the photos of Florida: sharp, and with infrared at 1 m for the trees, and 4 km at a time."""
    found = kinds(cache)
    jobs = [job for row, col in np.argwhere(np.isin(found, (1, 2)) & (np.arange(ROWS)[:, None] < (HIGH / 2 - STRAIT) / TILE))
            for job in ((f"{row:03}{col:03}", tile_box(row, col), PX), (f"{row:03}{col:03}-red", tile_box(row, col), 1000, "4,1,2"))]
    jobs += [(f"mid-{row:02}{col:02}", tile_box(4 * row, 4 * col, 4), 1024) for row, col in np.argwhere(fours(found))
             if HIGH / 2 - 4 * TILE * row > STRAIT]
    naip(cache)
    done = itertools.count(1)

    def fetch(job):
        aerial(cache, *job)
        k = next(done)
        if k % 200 == 0:
            print(f"photos: {k} of {len(jobs)}", flush=True)
    with ThreadPoolExecutor(24) as pool:
        list(pool.map(fetch, jobs))


def fours(found):
    """Which squares of 4 km have a photo."""
    return (found > 0).reshape(ROWS // 4, 4, COLS // 4, 4).any(axis=(1, 3))


def wet_at(cache, box, size):
    """1 where the map has water, for each pixel of a picture of a box in metres. What lies beyond the map counts as land."""
    mask = sea(cache)
    x, y = ((np.arange(n) + 0.5) * (high - low) / n for n, low, high in ((size[0], box[0], box[2]), (size[1], box[1], box[3])))
    col, row = ((x + box[0] + WIDE / 2) // 20).astype(int), ((y + HIGH / 2 - box[3]) // 20).astype(int)
    inside = ((row >= 0) & (row < mask.shape[0]))[:, None] & ((col >= 0) & (col < mask.shape[1]))[None]
    return np.where(inside, mask[np.ix_(np.clip(row, 0, mask.shape[0] - 1), np.clip(col, 0, mask.shape[1] - 1))], 0).astype(np.uint8)


def passes(cache, chosen, box, show):
    """What to add to the water of each of the satellite's passes, so that the deep water of the strait has SEA's colour in all of them. A
    pass that did not see the strait follows those it overlaps."""
    size = round((box[2] - box[0]) / 500), round((box[3] - box[1]) / 500)
    x, y = np.meshgrid(np.linspace(box[0], box[2], size[0]), np.linspace(box[3], box[1], size[1]))
    wet = wet_at(cache, box, size) > 0
    x = x + EAST
    strait = wet & (y > np.where(x < 5000, -117000, -98000)) & (y < 12000 + 0.25 * np.maximum(x, 0)) & (x < 60000)  # clear of reefs and banks
    with ThreadPoolExecutor(8) as pool:
        parts = [None if part is None else np.moveaxis(part, 0, 2).astype(float) for part in pool.map(show, chosen, itertools.repeat(size))]
    takes, shifts, known = {}, {}, np.full((*strait.shape, 3), np.nan)
    for item, part in zip(chosen, parts):
        if part is not None:
            takes.setdefault(item["properties"]["s2:datatake_id"], []).append(part)
    left = dict(takes)
    while left:
        def overlap(take):
            """Its water where the strait is, or else what other passes show there, and what it should be."""
            mine = [(part[seen], SEA * np.ones((seen.sum(), 3))) for part in left[take] for seen in [strait & part.any(axis=2)]]
            if sum(len(a) for a, _ in mine) < 60:
                mine = [(part[seen], known[seen]) for part in left[take] for seen in [wet & part.any(axis=2) & np.isfinite(known[:, :, 0])]]
                return 0, sum(len(a) for a, _ in mine), mine
            return 1, sum(len(a) for a, _ in mine), mine
        take, (_, count, pairs) = max(((take, overlap(take)) for take in left), key=lambda found: found[1][:2])
        shifts[take] = np.median(np.concatenate([b - a for a, b in pairs]), axis=0) if count > 20 else np.mean(list(shifts.values()) or [np.zeros(3)], axis=0)
        for part in left.pop(take):
            new = part.any(axis=2) & ~np.isfinite(known[:, :, 0])
            known[new] = part[new] + shifts[take]
    return shifts


def satellite(cache, name, box, metres, scenes=2):
    """Sentinel-2's picture of a box in metres on the map, with deep water in SEA's colour whatever the light that day."""
    saved = cache / f"{name}.npy"
    if saved.exists():
        return np.load(saved, mmap_mode="r")
    aim(cache)
    lon, lat = city.convert(city.MAP, *np.meshgrid(box[::2], box[1::2]), "EPSG:4326")
    items = search("sentinel-2-l2a", (lon.min(), lat.min(), lon.max(), lat.max()), "2023-11-01/2026-12-30", query={"eo:cloud_cover": {"lt": 1.5}})
    by_tile = {}
    for item in items:
        about = item["properties"]
        by_tile.setdefault(((about.get("grid:code") or "MGRS-" + about["s2:mgrs_tile"])[5:], about["sat:relative_orbit"]), []).append(item)
    # One clear day shows nearly all of it, so that day comes first.
    worth = lambda item: (item["properties"]["datetime"][:10] != "2025-03-18", item["properties"]["eo:cloud_cover"] + item["properties"].get("s2:nodata_pixel_percentage", 0) / 40)
    token = ask(PLANETARY + "sas/v1/token/sentinel-2-l2a").json()["token"]
    size = round((box[2] - box[0]) / metres), round((box[3] - box[1]) / metres)
    chosen = sorted((item for some in by_tile.values() for item in sorted(some, key=worth)[:scenes]), key=worth)
    show = lambda item, size: city.warp(f"{item['assets']['visual']['href']}?{token}", box, size, [1, 2, 3])
    shifts = passes(cache, chosen, box, show)
    whole = np.zeros((size[1], size[0], 3), np.uint8)
    wet = wet_at(cache, box, size)
    x, y = np.linspace(box[0], box[2], size[0]), np.linspace(box[3], box[1], size[1])
    inside = (np.abs(y) < HIGH / 2)[:, None] & (np.abs(x) < WIDE / 2)[None]
    with ThreadPoolExecutor(4) as pool:
        for start in range(0, len(chosen), 4):
            some = chosen[start:start + 4]
            for item, part in zip(some, pool.map(show, some, itertools.repeat(size))):
                if part is None:
                    continue
                part = np.moveaxis(part, 0, 2)
                there = cv2.erode(part.any(axis=2).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0  # its edge is dark
                filled = whole.any(axis=2)
                new = there & ~filled
                # Beyond the map the colour alone tells water.
                over = np.where(inside, wet > 0, (part[:, :, 2] > part[:, :, 0] + 3.0) | (part.max(axis=2) < 26))[new][:, None]
                whole[new] = np.clip(part[new] + over * shifts[item["properties"]["s2:datatake_id"]], 1, 255).astype(np.uint8)
                # Where two passes overlap, one runs into the other over 4 km.
                if new.any():
                    share = 1 - cv2.distanceTransform((~new).astype(np.uint8), cv2.DIST_L2, 5) * metres / 4000
                    blend = there & filled & (share > 0)
                    share = share[blend][:, None]
                    fresh = np.clip(part[blend] + (wet[blend] > 0)[:, None] * shifts[item["properties"]["s2:datatake_id"]], 1, 255)
                    whole[blend] = np.rint(whole[blend] * (1 - share) + fresh * share).astype(np.uint8)
    whole[~whole.any(axis=2)] = SEA
    # Small white spots on blue water are clouds. Mud along a coast is as pale, but wide.
    red, wide = whole[:, :, 0].astype(np.float32), 2 * (round(1500 / metres) // 2) + 1
    cloud = (wet > 0) & (red - cv2.blur(red, (wide, wide)) > 14) & (red > SEA[0] + 34) & (whole[:, :, 2] < red + 30)
    away = cv2.distanceTransform(wet, cv2.DIST_L2, 5) * metres > 1500
    cloud = cv2.dilate((cloud & away).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    clear = (~cloud).astype(np.float32)
    share = np.maximum(cv2.blur(clear, (wide, wide)), 1e-3)
    for k in range(3):
        whole[:, :, k][cloud] = (cv2.blur(whole[:, :, k] * clear, (wide, wide)) / share)[cloud]
    np.save(saved, whole)
    print(f"{name}: {len(chosen)} pictures from space", flush=True)
    return whole


@once("tone.npy")
def tone(cache):
    """How the pictures from space become as light as the aerial photos: a factor and an offset for each colour, from Florida's land."""
    wide, theirs, ours = overview(cache), [], []
    for row, col in np.argwhere(fours(kinds(cache))):
        if HIGH / 2 - 4 * TILE * row <= STRAIT:
            continue
        west, south, east, north = tile_box(4 * row, 4 * col, 4)
        x, y = round((west + WIDE / 2 + MARGIN) / 50), round((HIGH / 2 + MARGIN - north) / 50)
        air = cv2.resize(aerial(cache, f"mid-{row:02}{col:02}", None, 1024), (80, 80), interpolation=cv2.INTER_AREA)
        dry = cv2.resize(sea(cache)[4 * row * 50:4 * row * 50 + 200, 4 * col * 50:4 * col * 50 + 200], (80, 80), interpolation=cv2.INTER_AREA) == 0
        good = dry & (air.min(axis=2) > 3)
        ours.append(SOFTER[air[good]])
        theirs.append(wide[y:y + 80, x:x + 80][good])
    ours, theirs = np.concatenate(ours).astype(float), np.concatenate(theirs).astype(float)
    factor = np.clip(ours.std(0) / theirs.std(0), 0.6, 1.4)
    return np.array([factor, ours.mean(0) - factor * theirs.mean(0)])


def overview(cache):
    """The map and MARGIN round it, 50 m a pixel, as the satellite saw it."""
    return satellite(cache, "overview", (-WIDE / 2 - MARGIN, -HIGH / 2 - MARGIN, WIDE / 2 + MARGIN, HIGH / 2 + MARGIN), 50)


CUBA = (-WIDE / 2, -HIGH / 2, WIDE / 2, -108000)  # m on the map: what is seen there at 10 m a pixel


def cuba(cache):
    return satellite(cache, "cuba", CUBA, 10)


def toned(cache, picture, water):
    """A picture from space in the colours of the aerial photos. `water` says where the sea is, 0 to 1."""
    factor, offset = tone(cache)
    picture = np.asarray(picture, np.float32)
    land = np.clip(picture * factor + offset, 1, 255)
    wet = picture - SEA
    wet = np.minimum(wet, 80 + 0.3 * (wet - 80))  # surf is not the colour of the water
    # The last of the swell, and of the seams between the satellite's passes, is noise.
    strong = np.clip((np.abs(cv2.blur(wet, (5, 5))).max(axis=2, keepdims=True) - 9) / 16, 0, 1)
    ocean = SEA + wet * strong
    share = np.asarray(water, np.float32).reshape(*picture.shape[:2], 1)
    return np.clip(land * (1 - share) + ocean * share, 1, 255).astype(np.float32)


# The ground.

@once("cuba-ground.npy")
def cuban_ground(cache):
    """The ground of the Cuban side 30 m apart, from the Copernicus model without its houses and woods."""
    aim(cache)
    size = round((CUBA[2] - CUBA[0]) / 30), round((CUBA[3] - CUBA[1]) / 30)
    lon, lat = city.convert(city.MAP, *np.meshgrid(CUBA[::2], CUBA[1::2]), "EPSG:4326")
    token, found = ask(PLANETARY + "sas/v1/token/cop-dem-glo-30").json()["token"], np.zeros(size[::-1], np.float32)
    for item in search("cop-dem-glo-30", (lon.min(), lat.min(), lon.max(), lat.max())):
        part = city.warp(f"{item['assets']['data']['href']}?{token}", CUBA, size, [1])
        if part is not None:
            found = np.where(part[0] != 0, part[0], found)
    low = cv2.morphologyEx(found, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    return cv2.GaussianBlur(low, (0, 0), 2.0)


def cuban_heights(cache, x, y):
    """Its heights at some places in metres on the map."""
    at = ((np.asarray(x) - CUBA[0]) / 30 - 0.5).astype(np.float32), ((CUBA[3] - np.asarray(y)) / 30 - 0.5).astype(np.float32)
    return cv2.remap(cuban_ground(cache), *at, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def relief(cache, square):
    """A square's water, and its ground 2.5 m and 1 m apart, level with the sea where that lies."""
    aim(cache, square)
    if (city.CACHE / "ground.done").exists():
        return
    size = SIDE * TILE
    city.shores()
    n = size * 2 // 5
    if cuban(square):
        west, north = corner(square)
        x, y = np.meshgrid(west + (np.arange(n) + 0.5) * 2.5, north - (np.arange(n) + 0.5) * 2.5)
        dem = cuban_heights(cache, x, y)
    else:
        dem = city.elevation((-size / 2, -size / 2, size / 2, size / 2), (n, n)).astype(np.float32)
    water = cv2.resize(np.array(city.raster("water")), (n, n), interpolation=cv2.INTER_AREA)
    dem = np.where((water > 0) & (dem < 4), 0, np.maximum(dem, LOW)).astype(np.float32)
    city.raster("dem", new=True)[:] = dem
    city.raster("ground", new=True)[:] = cv2.resize(dem, (size, size), interpolation=cv2.INTER_LINEAR)
    (city.CACHE / "ground.done").touch()


@once("bridges.pkl")
def bridges(cache):
    """The road over every bridge as x, y and z rows in metres on the map. No survey of their heights is at hand: the road runs from bank to
    bank, over water at least as high as the old railway, and rises where HUMPS says."""
    table = pyarrow.parquet.read_table(cache / "beam-segment.parquet", columns=["subtype", "road_flags", "rail_flags", "geometry"])
    lines, grounds = [], {}
    for flags, rails, shape in zip(table["road_flags"].to_pylist(), table["rail_flags"].to_pylist(), table["geometry"].to_pylist()):
        for flag in (flags or []) + (rails or []):
            if "is_bridge" in flag["values"]:
                line = shapely.transform(shapely.from_wkb(shape), lambda xy: np.column_stack(city.convert("EPSG:4326", xy[:, 0], xy[:, 1], around(0, 0))))
                lines.append(shapely.ops.substring(line, *(flag["between"] or (0, 1)), normalized=True))
    lines = shapely.set_precision(np.array([line for line in lines if line.geom_type == "LineString" and line.length > 1]), 0.05)
    have = set(squares(cache))

    def ground(x, y):
        down, right = HIGH / 2 + TOP * TILE - y, x + WIDE / 2
        square = int(down // (SIDE * TILE)), int(right // (SIDE * TILE))
        if square not in have:
            return 1.0 if y > STRAIT else float(cuban_heights(cache, [[x]], [[y]])[0, 0])
        if square not in grounds:
            grounds[square] = np.load(cache / f"square-{square[0]:02}{square[1]:02}" / "ground.npy", mmap_mode="r")
        return float(grounds[square][int(down % (SIDE * TILE)), int(right % (SIDE * TILE))])
    mask, humps, found = sea(cache), [(*place(lat, lon), high) for lat, lon, high in HUMPS], []
    for line in shapely.get_parts(shapely.line_merge(shapely.union_all(lines))):
        long = line.length
        at = np.linspace(0, long, max(2, round(long / 8) + 1))
        xy = shapely.get_coordinates(shapely.line_interpolate_point(line, at))
        ends = [max(1.2, ground(*p)) for p in (xy[0], xy[-1])]
        spots = np.clip(np.array([(HIGH / 2 - xy[:, 1]) // 20, (xy[:, 0] + WIDE / 2) // 20], int), 0, [[len(mask) - 1], [mask.shape[1] - 1]])
        off = np.minimum(at, long - at)
        z = np.interp(at, [0, long], ends)
        if mask[tuple(spots)].mean() > 0.4 or long > 150:
            z = np.maximum(z, np.minimum(np.minimum(ends[0] + 0.05 * at, ends[1] + 0.05 * (long - at)), 5.0))
        else:
            z = np.maximum(z, np.minimum(z + 0.06 * off, z + 1.5))
        for x, y, high in humps:
            near = np.hypot(xy[:, 0] - x, xy[:, 1] - y)
            if near.min() < 90 and long > 60:
                z = np.maximum(z, np.minimum(high - 0.045 * np.maximum(0, np.abs(at - at[near.argmin()]) - 40), np.minimum(ends[0] + 0.1 * at, ends[1] + 0.1 * (long - at))))
        found.append(np.column_stack([xy, ndimage.gaussian_filter1d(z, 4, mode="nearest") if len(z) > 12 else z]))
    print(f"{len(found)} bridges, {sum(np.hypot(*np.diff(b[:, :2], axis=0).T).sum() for b in found) / 1000:.0f} km")
    return found


@once("google.pkl")
def google(cache):
    """The files of Google's Open Buildings 2.5D of 2023 over the Cuban side, each with its west, south, east and north in EPSG:32617."""
    lon, lat = city.convert(around(0, 0), *np.meshgrid(CUBA[::2], CUBA[1::2]), "EPSG:4326")
    x, y = city.convert("EPSG:4326", lon, lat, "EPSG:32617")
    found = []
    for name in ("89", "8f"):
        manifest = ask(f"{GOOGLE}v1/manifests/{name}_EPSG_32617_2023_06_30.json").json()
        for source in (source for tiles in manifest["tilesets"] for source in tiles["sources"]):
            to, size = source["affineTransform"], source["dimensions"]
            west, north = to["translateX"], to["translateY"]
            box = west, north + size["height"] * to["scaleY"], west + size["width"] * to["scaleX"], north
            if box[0] < x.max() and box[2] > x.min() and box[1] < y.max() and box[3] > y.min():
                found.append(((manifest["uriPrefix"] + source["uris"][0]).replace("gs://open-buildings-temporal-data/", GOOGLE), box))
    return found


def storeys(cache, square):
    """How high the buildings of a Cuban square are, 4 m a pixel."""
    saved, size = cache / f"square-{square[0]:02}{square[1]:02}" / "storeys.npy", SIDE * TILE
    if not saved.exists():
        aim(cache, square)  # which drops the rows of buildings that were read before
        box = (-size / 2, -size / 2, size / 2, size / 2)
        x, y = city.convert(city.MAP, *np.meshgrid(box[::2], box[1::2]), "EPSG:32617")
        high = np.zeros((size // 4, size // 4), np.float32)
        for address, (west, south, east, north) in google(cache):
            if west < x.max() and east > x.min() and south < y.max() and north > y.min():
                part = city.warp(address, box, (size // 4, size // 4), [2])
                if part is not None:
                    high = np.maximum(high, np.nan_to_num(part[0]))
        np.save(saved, np.clip(high, 0, 120))
    return np.load(saved)


# What stands on it.

def tall(rows, cache, square):
    """Give every building without a mapped height one: Google's measurement in Cuba, or what is usual for its size."""
    high = storeys(cache, square) if cuban(square) else None
    for row in rows:
        if row["height"] or row["num_floors"]:
            continue
        area = row["shape"].area
        row["height"] = 3.2 if area < 60 else 4.6 if area < 350 else 5.5 if area < 900 else 7.0
        if high is not None:
            row["height"] = 3.3 if area > 45 else 2.7
            x0, y0, x1, y1 = np.clip(np.array(row["shape"].bounds) / 4, 0, len(high) - 1).astype(int)
            seen = high[y0:y1 + 1, x0:x1 + 1]
            if seen.size and seen.max() > 2.5:
                # A tall neighbour spills over onto what is small.
                most = 9 if area < 60 else 13 if area < 150 else 24 if area < 400 else 60
                row["height"] = round(min(most, float(max(row["height"], np.percentile(seen, 80)))), 1)


def roofed(parts, share):
    """The parts of buildings with a hipped roof on that share of the houses. No lidar tells which have one."""
    for k, (shape, base, top, plain, rise) in enumerate(parts):
        high = top - base
        if not rise and not plain and 45 < shape.area < 420 and 2.6 < high < 8.5:
            (_, size, _) = rect = cv2.minAreaRect(np.asarray(shape.exterior.coords, np.float32))
            ring = shapely.Polygon(cv2.boxPoints(rect))
            seed = (int(ring.centroid.x) * 7919 + int(ring.centroid.y) * 104729) % 1000 / 1000
            if seed < share and shape.area > 0.76 * size[0] * size[1] and min(size) > 5 and min(ring.bounds) > 1 and max(ring.bounds) < SIDE * TILE - 1:
                up = min(0.26 * min(size), 0.42 * high)
                parts[k] = (ring, base, max(base + 2.2, top - up), plain, up)
    return parts


def paint(cache, square):
    """A photo of a Cuban square: the satellite's 10 m a pixel for the colours of the land, with the mapped roads, houses, trees and shore
    drawn over it."""
    row, col = square
    rng, size, side = np.random.default_rng(row * 100 + col), SIDE * PX, SIDE * 100
    top, left = round((CUBA[3] - corner(square)[1]) / 10), col * side
    base, water = cuba(cache), np.array(city.raster("water"))
    rows, cols = (np.clip(np.arange(start - 2, start + side + 2), 0, most - 1) for start, most in ((top, base.shape[0]), (left, base.shape[1])))
    part = toned(cache, base[np.ix_(rows, cols)], np.pad(cv2.resize(water.astype(np.float32), (side, side), interpolation=cv2.INTER_AREA), 2, mode="edge"))
    # The land is mixed at half the size, which is still ten times finer than what the satellite saw.
    half = size // 2
    x, y = np.meshgrid(*[((np.arange(half) + 0.5) * side / half + 1.5).astype(np.float32)] * 2)
    picture = cv2.remap(part, x, y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    del x, y
    k, spot = PX / TILE, lambda xy: np.rint(np.asarray(xy) * PX / TILE * 16 - 8).astype(np.int32)
    wet = cv2.resize(water.astype(np.float32), (half, half), interpolation=cv2.INTER_AREA)
    dry = 1 - wet[:, :, None]
    # Close up the satellite's single pixels are too gaudy.
    grey = picture.mean(axis=2, keepdims=True)
    picture += dry * (0.25 * (grey - picture) - 0.35 * np.maximum(grey - 170, 0))
    # Ships and piers that the satellite saw in Havana's harbour are pale smudges on the water, which has its own colour there.
    (west, east), (low, high) = city.convert("EPSG:4326", np.array(HARBOR[1::2]), np.array(HARBOR[::2]))
    inside = ((np.arange(half) + 0.5) * SIDE * TILE / half - SIDE * TILE / 2)
    box = np.ix_((-inside > low) & (-inside < high), (inside > west) & (inside < east))
    if picture[box].size and (wet[box] > 0.9).sum() > 1000:
        calm = np.percentile(picture[box][wet[box] > 0.9], 25, axis=0)
        picture[box] = np.where(wet[box][:, :, None] > 0.02, np.minimum(picture[box], calm * 1.12 + (1 - wet[box][:, :, None]) * 90), picture[box])
    # Along the shore they are half surf.
    shore = np.minimum(cv2.distanceTransform((wet == 0).astype(np.uint8), cv2.DIST_L2, 5), 1e6)[:, :, None] * (SIDE * TILE / half)
    picture -= dry * np.clip((55 - shore) / 25, 0, 1) * np.maximum(picture - np.array([150, 144, 134], np.float32), 0)
    # Grass, soil and gardens are not smooth.
    for cells, strength in zip((size // 4, size // 14, size // 60), ROUGH):
        picture += cv2.resize(rng.normal(0, strength, (cells, cells)).astype(np.float32), (half, half), interpolation=cv2.INTER_CUBIC)[:, :, None] * dry
    picture = cv2.resize(np.clip(picture, 1, 255).astype(np.uint8), (size, size), interpolation=cv2.INTER_LINEAR)
    segments = [(r, city.ROADS.get(r["class"], 5 if r["class"] in ("service", "track") else 0)) for r in city.overture("segment") if r["subtype"] == "road" and not detail.hidden(r)]
    for wider, tones in ((2.6, {}), (0, {"motorway": 104, "trunk": 104, "primary": 106, "secondary": 110, "tertiary": 114, "track": 150, "footway": 158, "pedestrian": 160})):
        for r, wide in sorted(segments, key=lambda item: item[1]):
            if not wide or r["class"] in ("steps", "path") or wider and wide < 6:
                continue
            tone_ = 146 if wider else tones.get(r["class"], 122)
            colour = (tone_ + 4, tone_, tone_ - 7) if r["class"] != "track" else (tone_ + 12, tone_ - 8, tone_ - 38)
            for line in shapely.get_parts(r["shape"]):
                if line.geom_type == "LineString":
                    cv2.polylines(picture, [spot(line.coords)], False, colour, max(1, round((wide + wider) * k)), cv2.LINE_AA, 4)
    roofs = np.array(ROOFS, float)
    houses = [part for r in city.overture("building") for part in shapely.get_parts(r["shape"]) if part.geom_type == "Polygon"]
    shift, tints = np.array([-1.6, -1.9]), TINT(houses, part) if TINT else None
    for dark, some in ((True, houses), (False, houses)):
        for n, part in enumerate(some):
            ring = np.asarray(part.exterior.coords)
            if ring.max() < 0 or ring.min() > SIDE * TILE:
                continue
            if dark:
                cv2.fillPoly(picture, [spot(ring + shift)], (74, 74, 72), cv2.LINE_AA, 4)
            else:
                pick = int(abs(ring[0, 0] * 31 + ring[0, 1] * 17)) % 97
                colour = roofs[pick % len(roofs)] if tints is None else tints[n]
                cv2.fillPoly(picture, [spot(ring)], tuple(float(v) for v in colour * (0.9 + 0.2 * (pick / 97))), cv2.LINE_AA, 4)
    return picture


def canopies(cache, square, picture):
    """x, y, height and crown radius of trees for a Cuban square, where the satellite saw green. Their places are made up."""
    rng, n = np.random.default_rng(square[0] * 100 + square[1] + 7), 90 * SIDE * SIDE * 10
    xy = rng.uniform(2, SIDE * TILE - 2, (n, 2))
    x, y = xy.astype(int).T
    small = cv2.blur(cv2.resize(picture, (SIDE * 250, SIDE * 250), interpolation=cv2.INTER_AREA), (5, 5)).astype(float)[y // 4, x // 4]
    green = small[:, 1] - np.maximum(small[:, 0], small[:, 2])
    built = cv2.dilate(np.array(city.raster("built")), np.ones((5, 5), np.uint8))
    streets = np.zeros_like(built)
    for r in city.overture("segment"):
        if r["subtype"] == "road" and r["shape"].geom_type == "LineString":
            cv2.polylines(streets, [np.rint(np.asarray(r["shape"].coords)).astype(np.int32)], False, 1, city.ROADS.get(r["class"], 4) + 2)
    for r in city.overture("infrastructure"):
        clear = {"runway": 120, "taxiway": 50, "taxilane": 40}.get(r["class"])
        if clear and r["shape"].geom_type == "LineString":
            cv2.polylines(streets, [np.rint(np.asarray(r["shape"].coords)).astype(np.int32)], False, 1, clear)
    keep = (rng.random(n) < np.clip((green + 1) / 16, 0.04, 0.75)) & (built[y, x] == 0) & (streets[y, x] == 0) & (city.raster("water")[y, x] == 0)
    xy = xy[keep]
    high = rng.gamma(7, 1.0, len(xy)).clip(3, 16)
    return np.column_stack([xy, high, np.clip(high * rng.uniform(0.25, 0.42, len(xy)), 1.3, 5.5)])


def palms(woods, share, seed):
    """Turn a share of the trees into palms, which the page tells by their thin, high crowns."""
    if len(woods):
        rng = np.random.default_rng(seed)
        some = rng.random(len(woods)) < share
        woods[some, 2], woods[some, 3] = rng.uniform(8.3, 14, some.sum()), rng.uniform(1.9, 2.5, some.sum())
    return woods


def square_photo(cache, square):
    """The photo of a square, tile by tile, with the water far from the shore as the satellite saw it."""
    picture = city.raster("photo", new=True)
    if cuban(square):
        picture[:] = paint(cache, square)
        return
    red = city.raster("infrared", new=True)
    wide, water = overview(cache), sea(cache)
    for (r, c), at, _ in own(cache, square):
        name = f"{at[0]:03}{at[1]:03}"
        tile = SOFTER[aerial(cache, name, tile_box(*at), PX)]
        near = SOFTER[aerial(cache, name + "-red", tile_box(*at), 1000, "4,1,2")]
        rows, cols = (np.clip(np.arange(v * 50 - 60, v * 50 + 110), 0, most - 1) for v, most in zip(at, water.shape))
        out = city.far_out(water[np.ix_(rows, cols)], 20)[59:111, 59:111].astype(np.float32)
        missing = (tile.max(axis=2) <= SOFTER[2]).mean() > 0.01
        if out.any() or missing:
            x, y = np.meshgrid(*[(np.arange(PX, dtype=np.float32) + 0.5) * 50 / PX + 0.5] * 2)
            share = cv2.remap(out, x, y, cv2.INTER_LINEAR)[:, :, None]
            y0, x0 = (round((v * TILE + MARGIN) / 50) - 2 for v in at)
            part = toned(cache, wide[y0:y0 + 24, x0:x0 + 24], np.ones((24, 24)))
            x, y = np.meshgrid(*[((np.arange(PX) + 0.5) * 20 / PX + 1.5).astype(np.float32)] * 2)
            part = cv2.remap(part, x, y, cv2.INTER_CUBIC)
            if missing:
                share = np.maximum(share, (tile.max(axis=2, keepdims=True) <= SOFTER[2]).astype(np.float32))
            tile = np.rint(np.clip(tile * (1 - share) + part * share, 0, 255)).astype(np.uint8)
        picture[r * PX:(r + 1) * PX, c * PX:(c + 1) * PX] = tile
        red[r * TILE:(r + 1) * TILE, c * TILE:(c + 1) * TILE] = near
    # Some flights show the infrared duller than others. The lushest twentieth of the land is as green everywhere.
    some, dry = np.array(red[::7, ::7]).astype(float), np.array(city.raster("water")[::7, ::7]) == 0
    some = some[dry & (some[:, :, 0] > SOFTER[2])]
    if len(some) > 1000:
        lush = np.percentile((some[:, 0] - some[:, 1]) / (some[:, 0] + some[:, 1]), 95)
        red[:, :, 0] = np.clip(red[:, :, 0] * np.clip(1.985 * (1 - lush) / (1 + lush), 1, 1.8), 0, 255).astype(np.uint8)


@functools.lru_cache(maxsize=1)
def models_module():
    """Turn the steps that search San Diego's surveys to what is known here."""
    beam_roads.osm = functools.lru_cache(maxsize=1)(beam_roads.osm)
    city.everywhere = lambda work, jobs=None, workers=8: [work(job) for job in (city.squares() if jobs is None else jobs)]
    city.breakers = lambda: np.zeros((city.HEIGHT // 20, city.WIDTH // 20), bool)
    city.shade = lambda rgb: np.clip(rgb.min(axis=2).astype(int) + 18, 0, 255).astype(np.uint8)  # the banks are pale, but not white
    return dict(buildings=city.buildings, trees=city.trees, parked_cars=city.parked_cars, boats=city.boats, berths=city.berths)


def build(cache, square, pictures=True):
    """Everything on one square, in files of its own that merge() puts together. Leaves its models in models.pkl."""
    start = time.time()
    usual = models_module()
    aim(cache, square)
    folder, dest, here = city.CACHE, cache / "out" / city.NAME, cuban(square)
    dest.mkdir(parents=True, exist_ok=True)
    if pictures or not (folder / "photo.npy").exists():
        square_photo(cache, square)
    top, size = city.raster("top", new=True), SIDE * TILE
    top[:] = np.nan
    for line in bridges(cache):
        xy = (line[:, :2] - corner(square)) * (1, -1)
        if (xy.max(0) > 0).all() and (xy.min(0) < size).all():
            for a, b, p, q in zip(xy, xy[1:], line[:, 2], line[1:, 2]):
                if (np.maximum(a, b) > -30).all() and (np.minimum(a, b) < size + 30).all():
                    cv2.line(top, np.rint(a).astype(int).tolist(), np.rint(b).astype(int).tolist(), float(p + q) / 2, 11)
    np.save(folder / "out.npy", np.zeros((SIDE, SIDE)))

    def buildings():
        tall(city.overture("building"), cache, square)
        return roofed(usual["buildings"](), PITCHED[not here])

    def trees(block):
        if here:
            first = block[0].start == 0 and block[1].start == 0
            return palms(canopies(cache, square, np.array(city.raster("photo"))), PALMS, 5) if first else np.zeros((0, 4))
        return palms(usual["trees"](block), 0.3, block[0].start + block[1].start)
    nothing = lambda *_: []
    city.buildings, city.trees = buildings, trees
    city.boats, city.berths = (nothing, BERTHS or nothing) if here else (usual["boats"], usual["berths"])
    city.parked_cars = lambda *what: usual["parked_cars"](*what)[::CARS] if here else usual["parked_cars"](*what)
    _, models = city.assemble(dest, SIGHTS.everything)
    if not here:
        city.washed(city.raster("photo"), models)
    with open(folder / "models.pkl", "wb") as file:
        pickle.dump([m for m in models], file, pickle.HIGHEST_PROTOCOL)
    detail.write(city.NAME, cache)
    if pictures:
        save_photos(cache, square)
    print(f"{city.NAME}: {time.time() - start:.0f} s, {len(models)} models", flush=True)


def digits(row, col):
    return f"{row:03}{col:03}"


def save_photos(cache, square):
    """The photos of a square's tiles, under their names on the whole map."""
    picture = city.raster("photo")

    def save(tile):
        (r, c), at, kind = tile
        image = Image.fromarray(np.array(picture[r * PX:(r + 1) * PX, c * PX:(c + 1) * PX]))
        if kind == 2:
            image.save(DEST / f"photo-{digits(*at)}.avif", quality=42, speed=5, max_threads=1)
        image.resize((PX // 2, PX // 2), Image.Resampling.LANCZOS).save(DEST / f"far-{digits(*at)}.avif", quality=46, speed=5, max_threads=1)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(save, own(cache, square)))


def work(cache, squares_, pictures=True, workers=8):
    with ProcessPoolExecutor(workers) as pool:
        jobs = {pool.submit(build, cache, square, pictures): square for square in squares_}
        for job, square in jobs.items():
            try:
                job.result()
            except Exception as error:
                raise RuntimeError(f"square {square}") from error


# The whole map.

def dressed(cache, square):
    """The detail files of a square's tiles, with balconies, porches and all that beam_dress.py adds. Returns how many things it added. A file
    holds the 32-bit sizes of TOGETHER x TOGETHER tiles, 0 for one without, and then those tiles."""
    files, folder, more = {}, cache / "out" / f"square-{square[0]:02}{square[1]:02}", 0
    raw = zlib.decompress((folder / "city.bin").read_bytes())
    count, wide, towers = int(np.frombuffer(raw, "<u4", 1)[0]), 2 + len(city.SECTIONS), {}
    head = np.frombuffer(raw, "<u4", count * wide, 4).reshape(count, wide)
    at, side = 4 + head.nbytes, city.DISTRICT * TILE
    for col, row, *sizes in head.astype(int):
        words = np.frombuffer(raw, "<u2", int(np.dot(sizes, WIDTHS)), at)
        at += words.nbytes
        a, b, c = np.cumsum(np.multiply(sizes[:3], WIDTHS[:3]))
        for ring, *rest in beam_dress.buildings(words[:a].reshape(-1, 4), words[a:b], words[b:c].reshape(-1, 2), (col + 0.5) * side, (row + 0.5) * side, 2 * side):
            c_, r_ = np.clip(ring.mean(0) // TILE, 0, SIDE - 1).astype(int)
            towers.setdefault((r_, c_), []).append((ring - (np.array([c_, r_]) + 0.5) * TILE, *rest))
    for (r, c), at, _ in own(cache, square):
        block, plain = ((folder / f"{kind}-{r:02}{c:02}.bin").read_bytes() for kind in ("block", "detail"))
        tile = beam_dress.Tile(block, plain, HIGH / 2 - (at[0] + 0.5) * TILE, towers.get((r, c), ()), at[0] * 1000 + at[1])
        files.setdefault((at[0] // TOGETHER, at[1] // TOGETHER), [b""] * TOGETHER ** 2)[at[0] % TOGETHER * TOGETHER + at[1] % TOGETHER] = tile.dress()
        more += len(tile.found)
    for at, tiles in files.items():
        (DEST / f"detail-{digits(*at)}.bin").write_bytes(np.array([len(tile) for tile in tiles], "<u4").tobytes() + b"".join(tiles))
    return more


def dress(cache, chosen):
    with ProcessPoolExecutor(10) as pool:
        print(f"{sum(pool.map(dressed, itertools.repeat(cache), chosen))} balconies, porches, tanks and the like", flush=True)


def store(ground):
    ground.astype("<i2").tofile(DEST / "height.i16")


def merge(cache):
    """The squares' files under their names on the whole map, and city.bin, landmarks.bin and site.json from all of them."""
    found, out = kinds(cache), cache / "out"
    heads, bodies, models, low, high = [], [], [], 0, 0
    wide = 2 + len(city.SECTIONS)
    for kind in ("block", "detail"):
        for old in DEST.glob(f"{kind}-*.bin"):
            old.unlink()
    dress(cache, squares(cache))
    for square in squares(cache):
        name = f"square-{square[0]:02}{square[1]:02}"
        for (r, c), at, _ in own(cache, square):
            shutil.copyfile(out / name / f"block-{r:02}{c:02}.bin", DEST / f"block-{digits(*at)}.bin")
        raw = zlib.decompress((out / name / "city.bin").read_bytes())
        count = int(np.frombuffer(raw, "<u4", 1)[0])
        head = np.frombuffer(raw, "<u4", count * wide, 4).reshape(count, wide).copy()
        at = 4 + head.nbytes
        for one in head:
            size = int(one[2:] @ WIDTHS) * 2
            row = int(one[1]) + (square[0] * SIDE - TOP) // city.DISTRICT
            if 0 <= row < ROWS // city.DISTRICT:
                one[0] += square[1] * SIDE // city.DISTRICT
                one[1] = row
                heads.append(one)
                bodies.append(raw[at:at + size])
            at += size
        assert at == len(raw)
        meta = json.loads((out / name / "site.json").read_text())
        low, high = min(low, meta["minM"]), max(high, meta["maxM"])
        west, north = corner(square)
        moved = [m.moved(west + SIDE * TILE / 2, north - SIDE * TILE / 2) for m in pickle.loads((cache / name / "models.pkl").read_bytes())]
        models += [m for m in moved if abs(m.middle()[1]) < HIGH / 2]
    models += getattr(SIGHTS, "adrift", lambda place: ())(place)  # ships far from any square
    (DEST / "city.bin").write_bytes(zlib.compress(np.uint32(len(heads)).tobytes() + np.array(heads, "<u4").tobytes() + b"".join(bodies), 9))
    (DEST / "landmarks.bin").write_bytes(beam_landmarks.kit.pack(models))
    ground = coarse(cache)
    store(ground)
    (lon,), (lat,) = city.convert(around(0, 0), [0], [0], "EPSG:4326")
    meta = dict(base=[round(lat, 9), round(lon, 9)], meridian=ORIGIN[1], size=[WIDE, HIGH], up=0, minM=low, maxM=max(high, int(ground.max() // 10 + 1)), step=STEP, **META, together=TOGETHER, kinds=["".join(map(str, row)) for row in found])
    (DEST / "site.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(heads)} parts of the skyline, {len(models)} models, tiles {np.bincount(found.ravel())}")


MARINE = "https://geo.vliz.be/geoserver/MarineRegions/wfs"
WATERS = ("United States", "Cuba", "Bahamas")


def layer(name):
    """One layer of the Flanders Marine Institute's Maritime Boundaries Geodatabase over the map: what each shape is, and it in metres."""
    rows = ask(MARINE, params=dict(service="WFS", version="1.0.0", request="GetFeature", typeName="MarineRegions:" + name, outputFormat="application/json",
                                   bbox=f"{BOX[0]},{BOX[1]},{BOX[2]},{BOX[3]}")).json()["features"]
    near, whole = shapely.box(*BOX), shapely.box(-WIDE / 2, -HIGH / 2, WIDE / 2, HIGH / 2)
    for row in rows:
        shape = shapely.intersection(shapely.make_valid(shapely.geometry.shape(row["geometry"])), near)
        shape = shapely.transform(shapely.segmentize(shape, 0.02), lambda p: np.column_stack(city.convert("EPSG:4326", p[:, 0], p[:, 1], around(0, 0))))
        yield row["properties"], shapely.simplify(shapely.intersection(shapely.make_valid(shape), whole), 40)


def rings(shape):
    """Its outlines and the larger holes in them, as borders.json has them."""
    parts = [p for p in shapely.get_parts(shape) if p.geom_type == "Polygon" and p.area > 1e6]
    return [np.rint(np.asarray(r.coords)[:-1]).astype(int).ravel().tolist() for p in parts for r in (p.exterior, *(i for i in p.interiors if shapely.Polygon(i).area > 2e7))]


def borders():
    """borders.json: the waters of each country to 12 nautical miles off its coast, the international waters beyond them, and the agreed lines
    between the countries, in metres on the map."""
    near = {row["territory1"]: shape for row, shape in layer("eez_12nm") if row["territory1"] in WATERS}
    zone = {row["territory1"]: shape for row, shape in layer("eez") if row["territory1"] in WATERS}
    lines = [(row, part) for row, shape in layer("eez_boundaries") if row["territory2"] in WATERS for part in shapely.get_parts(shapely.line_merge(shape))]
    beyond = {}
    for name in WATERS:  # what lies behind a country's baselines, such as Cuba's bays, is its own water too
        *inner, beyond[name] = sorted((p for p in shapely.get_parts(shapely.difference(zone[name], near[name].buffer(60))) if p.geom_type == "Polygon"), key=lambda p: p.area)
        near[name] = shapely.simplify(shapely.union_all([near[name].buffer(150), *(p.buffer(150) for p in inner)]).buffer(-150), 40)
    data = dict(waters=[dict(name=name, rings=rings(near[name])) for name in WATERS], beyond=[dict(name=name, rings=rings(beyond[name])) for name in WATERS],
                lines=[dict(between=sorted((row["territory1"], row["territory2"])), points=np.rint(np.asarray(part.coords)).astype(int).ravel().tolist()) for row, part in lines if part.length > 500])
    (DEST / "borders.json").write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"borders: {(DEST / 'borders.json').stat().st_size // 1024} KB, " + ", ".join(f"{' and '.join(row['between'])} {len(row['points']) // 2}" for row in data["lines"]))


@once("coarse.npy")
def coarse(cache):
    """The ground STEP metres apart in decimetres, over the whole map."""
    aim(cache)
    rows, cols = HIGH // STEP + 1, WIDE // STEP + 1
    x, y = np.meshgrid(np.arange(cols) * STEP - WIDE / 2, HIGH / 2 - np.arange(rows) * STEP)
    north = int((HIGH / 2 - STRAIT) // STEP)
    found = np.zeros((rows, cols), np.float32)
    city.CACHE = cache
    if north:
        found[:north] = city.elevation((-WIDE / 2 - STEP / 2, HIGH / 2 - (north - 0.5) * STEP, WIDE / 2 + STEP / 2, HIGH / 2 + STEP / 2), (cols, north))
    south = y[:, 0] < CUBA[3]
    found[south] = cuban_heights(cache, x[south], y[south])
    for square in squares(cache):  # where a tile brings ground of its own, both agree
        ground = np.load(cache / f"square-{square[0]:02}{square[1]:02}" / "ground.npy", mmap_mode="r")
        n, top = SIDE * TILE // STEP, (square[0] * SIDE - TOP) * TILE // STEP
        here = slice(max(top, 0), min(top + n, rows))
        found[here, square[1] * n:(square[1] + 1) * n] = ground[::STEP, ::STEP][here.start - top:here.stop - top]
    mask = sea(cache)
    at = np.clip((HIGH / 2 - y) // 20, 0, len(mask) - 1).astype(int), np.clip((x + WIDE / 2) // 20, 0, mask.shape[1] - 1).astype(int)
    found = np.where((mask[at] > 0) & (found < 4), 0, np.maximum(found, LOW))
    return np.rint(found * 10).astype(np.int16)


def photos_of_fours(cache):
    """The photos of 4 km."""
    found, mask, wide = kinds(cache), sea(cache), overview(cache)
    space = cuba(cache)

    def four(place_):
        row, col = place_
        north = HIGH / 2 - 4 * TILE * row
        water = cv2.resize(mask[row * 200:row * 200 + 200, col * 200:col * 200 + 200].astype(np.float32), (1024, 1024), interpolation=cv2.INTER_LINEAR)
        if north > STRAIT:
            picture = SOFTER[aerial(cache, f"mid-{row:02}{col:02}", tile_box(4 * row, 4 * col, 4), 1024)].astype(np.float32)
            y0, x0 = (round((v * 4 * TILE + MARGIN) / 50) - 2 for v in (row, col))
            x, y = np.meshgrid(*[((np.arange(1024) + 0.5) * 80 / 1024 + 1.5).astype(np.float32)] * 2)
            part = cv2.remap(np.array(wide[y0:y0 + 84, x0:x0 + 84]), x, y, cv2.INTER_CUBIC)
            rows, cols = (np.clip(np.arange(v * 200 - 60, v * 200 + 260), 0, most - 1) for v, most in zip((row, col), mask.shape))
            share = cv2.resize(city.far_out(mask[np.ix_(rows, cols)], 20)[60:-60, 60:-60].astype(np.float32), (1024, 1024), interpolation=cv2.INTER_LINEAR)
            share = np.maximum(share, picture.max(axis=2) <= SOFTER[2])[:, :, None]
            picture = picture * (1 - share) + toned(cache, part, water) * share
        else:
            y0, x0 = round((CUBA[3] - north) / 10), col * 400
            x, y = np.meshgrid(*[((np.arange(1024) + 0.5) * 400 / 1024 - 0.5).astype(np.float32)] * 2)
            picture = toned(cache, cv2.remap(np.array(space[y0:y0 + 400, x0:x0 + 400]), x, y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), water)
            grey = picture.mean(axis=2, keepdims=True)
            picture += (1 - water[:, :, None]) * (0.25 * (grey - picture) - 0.35 * np.maximum(grey - 170, 0)) + np.random.default_rng(row * 100 + col).normal(0, 3 if WILD == 1024 else 1, (1024, 1024, 1))
            # Where a tile has a photo of its own, the same shows from afar.
            for r, c in np.ndindex(4, 4):
                at = 4 * row + r, 4 * col + c
                if found[at] in (1, 2):
                    own = np.asarray(Image.open(DEST / f"far-{digits(*at)}.avif").convert("RGB").resize((256, 256), Image.Resampling.BOX))
                    picture[r * 256:(r + 1) * 256, c * 256:(c + 1) * 256] = own
        image = Image.fromarray(np.clip(picture, 0, 255).astype(np.uint8))
        if WILD < 1024 and not np.isin(found[4 * row:4 * row + 4, 4 * col:4 * col + 4], (1, 2)).any():
            image = image.resize((WILD, WILD), Image.Resampling.LANCZOS)
        image.save(DEST / f"mid-{digits(row, col)}.avif", quality=48, speed=5, max_threads=1)
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(four, [(int(r), int(c)) for r, c in np.argwhere(fours(found))]))


def photos_from_afar(cache):
    """The photos of the whole map and of what lies round it, and the water."""
    mask, wide, edge = sea(cache), overview(cache), MARGIN // 50
    water = np.pad(cv2.resize(mask[: HIGH // 20, : WIDE // 20].astype(np.float32), (WIDE // 50, HIGH // 50), interpolation=cv2.INTER_AREA), edge, mode="edge")
    # Beyond the map nothing says where the sea is but its colour.
    beyond = np.ones_like(water, bool)
    beyond[edge:-edge, edge:-edge] = False
    raw = np.asarray(wide, np.float32)
    dark = cv2.blur((raw[:, :, 0] < raw[:, :, 2] + 6).astype(np.float32), (9, 9)) > 0.5
    water = np.where(beyond, dark, water).astype(np.float32)
    whole = Image.fromarray(toned(cache, raw, water).astype(np.uint8))
    inner = whole.crop((edge, edge, whole.width - edge, whole.height - edge))
    inner.resize((COLS * 16, ROWS * 16), Image.Resampling.LANCZOS).save(DEST / "whole.webp", quality=82, method=6)
    inner.resize((COLS * 4, ROWS * 4), Image.Resampling.LANCZOS).save(DEST / "whole-small.webp", quality=74, method=6)
    Image.fromarray(np.rint(cv2.resize(mask * 255.0, (WIDE // 80, HIGH // 80), interpolation=cv2.INTER_AREA)).astype(np.uint8)).save(DEST / "water.png", optimize=True)
    rim = AROUND
    rim.mkdir(exist_ok=True)
    whole.resize((whole.width // 3, whole.height // 3), Image.Resampling.LANCZOS).save(rim / "photo.webp", quality=78, method=6)
    whole.resize((whole.width // 12, whole.height // 12), Image.Resampling.LANCZOS).save(rim / "photo-small.webp", quality=74, method=6)
    Image.fromarray(np.rint(cv2.resize(water * 255, (whole.width // 4, whole.height // 4), interpolation=cv2.INTER_AREA)).astype(np.uint8)).save(rim / "water.png", optimize=True)
    width, height = WIDE + 2 * MARGIN, HIGH + 2 * MARGIN
    # No survey is needed for land that only shows in the haze: it lies a little over the sea.
    np.rint(cv2.resize((water < 0.5).astype(np.float32), (width // RIM + 1, height // RIM + 1), interpolation=cv2.INTER_AREA) * 15).astype("<i2").tofile(rim / "height.i16")
    (rim / "site.json").write_text(json.dumps(dict(size=[width, height], step=RIM)) + "\n", encoding="utf-8", newline="\n")


def fetch(cache):
    overture(cache)
    streetmap(cache)
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(photographs, cache), pool.submit(lambda: (overview(cache), cuba(cache)))]
        [job.result() for job in jobs]
    tone(cache)


def main(fetch=fetch):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("stages", nargs="*", choices=["sources", "ground", "squares", "merge", "dress", "pictures", "borders"], help="default: all; merge dresses the towns too")
    parser.add_argument("--only", nargs="*", default=[], metavar="RRCC", help="only these squares")
    parser.add_argument("--keep-pictures", action="store_true", help="rebuild everything but the photos")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    cache, stages = args.cache.resolve(), args.stages or ["sources", "ground", "squares", "merge", "pictures", "borders"]
    DEST.mkdir(parents=True, exist_ok=True)
    if "sources" in stages:
        fetch(cache)
    chosen = [(int(v[:2]), int(v[2:])) for v in args.only] or squares(cache)
    if "ground" in stages:
        cuban_ground(cache)
        google(cache)
        with ProcessPoolExecutor(6) as pool:
            list(pool.map(relief, itertools.repeat(cache), squares(cache)))
            list(pool.map(storeys, itertools.repeat(cache), [square for square in squares(cache) if cuban(square)]))
        bridges(cache)
    if "squares" in stages:
        work(cache, chosen, not args.keep_pictures, args.workers)
    if "merge" in stages:
        merge(cache)
    if "dress" in stages:
        dress(cache, chosen)
    if "pictures" in stages:
        photos_of_fours(cache)
        photos_from_afar(cache)
    if "borders" in stages:
        borders()


if __name__ == "__main__":
    main()
