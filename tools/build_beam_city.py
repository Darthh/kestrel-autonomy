"""Rebuild KestrelBeam's two areas from public data: North County and San Diego, each 56 km east to west and 43 km north to south.

Run python tools/build_beam_city.py DIRECTORY [AREA ...] to cache the source data in DIRECTORY: about 30 GB for an area,
and 70 GB of rasters. It takes about an hour an area.
Requires numpy, scipy, opencv-python-headless, Pillow 11.3 or later, lerc, requests, pyarrow, shapely, mapbox_earcut, laspy,
lazrs and rasterio. The dashboard build uses the checked-in result.
"""
import argparse
import functools
import hashlib
import heapq
import io
import json
import math
import threading
import time
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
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
import rasterio
import rasterio.warp
import requests
import shapely
import shapely.ops
from PIL import Image
from scipy import ndimage

import beam_landmarks
import beam_roads
from build_survey_atlas import ELEVATION, NAIP_FILES, R, SOFTER, cached, mercator, naip_files

DEST = Path(__file__).resolve().parents[1] / "dashboard/live/assets/beam"
# Both areas lie on one plane of true metres, x east and y north of MIDDLE, on either side of the line y = 0. It touches the
# earth along the meridian through MIDDLE, so 28 km from there a metre is still a metre to 1 part in 100,000.
MIDDLE = (32.9903, -117.2615)
MAP = f"+proj=tmerc +lat_0={MIDDLE[0]} +lon_0={MIDDLE[1]} +k=1 +x_0=0 +y_0=0 +ellps=GRS80 +units=m +no_defs"
WIDTH, HEIGHT = 56000, 43000  # m; the working rasters hold one pixel per metre
AREAS = {"north-county": HEIGHT // 2,  # San Onofre to Del Mar, inland to Escondido and Valley Center
         "san-diego": -HEIGHT // 2}    # Torrey Pines to Chula Vista, inland to Poway, Santee and Otay Ranch
COLS, ROWS, TILE = 56, 43, 1000       # tiles of 1 km
PX = 1664                             # px of a tile's photo, of 0.6 m each like the source
YEAR = 2024
SEA = SOFTER[[15, 39, 65]]            # the photos' own colour of deep water, for where they stop
BLOCK, MARGIN = 2000, 100             # m: the rasters are worked through in squares that overlap
AROUND = (96000, 126000)              # m east and north of the land round both areas
LIDAR = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/"
SURVEYS = ("CA_SanDiegoQL2_2014", "CA_SanDiego_2015_C17_1")
OVERTURE = "overturemaps-us-west-2/release/2026-12-16.0/"
THEMES = {"building": "buildings", "building_part": "buildings", "water": "base", "infrastructure": "base", "segment": "transportation"}
PLANETARY = "https://planetarycomputer.microsoft.com/api/"
# The squares of 8, 16 and 20 km that the landmarks were measured in: their middle and metres on each side.
FRAMES = {"san-diego": (32.7089, -117.1620, 8000), "mission-bay": (32.7760, -117.2182, 8000), "la-jolla": (32.8610, -117.2470, 8000),
          "miramar": (32.8800, -117.1430, 8000), "oceanside": (33.2050, -117.3600, 8000),
          "san-diego-wide": (32.7089, -117.1620, 20000), "la-jolla-wide": (32.8610, -117.2470, 16000)}


def locate(area, cache):
    """Aim the module at one area and the folder with its rasters."""
    global NAME, UP, CACHE
    NAME, UP, CACHE = area, AREAS[area], Path(cache)


def convert(crs, x, y, to=None):
    return tuple(np.array(v) for v in rasterio.warp.transform(crs, to or MAP, np.ravel(x), np.ravel(y)))


def corner(x, y):
    """Metres on the map to metres east and south of the area's north-west corner."""
    return np.stack([np.asarray(x) + WIDTH / 2, UP + HEIGHT / 2 - np.asarray(y)], axis=1)


def pixels(lonlat):
    """Longitude/latitude rows to metres east and south of the north-west corner."""
    return corner(*convert("EPSG:4326", lonlat[:, 0], lonlat[:, 1]))


def bounds(crs):
    """The area's west, south, east and north in another projection, with 200 m to spare."""
    x, y = np.meshgrid(np.linspace(-WIDTH / 2 - 200, WIDTH / 2 + 200, 30), UP + np.linspace(-HEIGHT / 2 - 200, HEIGHT / 2 + 200, 30))
    x, y = convert(MAP, x, y, crs)
    return x.min(), y.min(), x.max(), y.max()


# The rasters stay on disk: an area's would not fit in memory.
def shapes():
    return {"photo": (np.uint8, (ROWS * PX, COLS * PX, 3)), "infrared": (np.uint8, (HEIGHT, WIDTH, 3)), "dem": (np.float32, (HEIGHT * 2 // 5, WIDTH * 2 // 5)),
            "ground": (np.float32, (HEIGHT, WIDTH)), "bare": (np.float32, (HEIGHT, WIDTH)), "top": (np.float32, (HEIGHT, WIDTH)),
            "deck": (np.float32, (HEIGHT, WIDTH)), "water": (np.uint8, (HEIGHT, WIDTH)), "built": (np.uint8, (HEIGHT, WIDTH))}


def raster(name, new=False):
    kind, shape = shapes()[name]
    return np.lib.format.open_memmap(CACHE / f"{name}.npy", "w+", kind, shape) if new else np.load(CACHE / f"{name}.npy", mmap_mode="r+")


def once(make):
    """Skip a step whose rasters an earlier run finished."""
    @functools.wraps(make)
    def step():
        mark = CACHE / f"{make.__name__}.done"
        if not mark.exists():
            print(f"{NAME}: {make.__name__}", flush=True)
            make()
            mark.touch()
    return step


def squares():
    """The area in blocks of (rows, columns) with a margin round each."""
    span = lambda at, most: slice(max(0, at - MARGIN), min(most, at + BLOCK + MARGIN))
    return [(span(top, HEIGHT), span(left, WIDTH)) for top in range(0, HEIGHT, BLOCK) for left in range(0, WIDTH, BLOCK)]


def own(square, y, x):
    """Which of these places are the block's own, and not in its margin."""
    inside = lambda v, span: (v // BLOCK).astype(int) == (span.start + MARGIN) // BLOCK
    return inside(np.asarray(y), square[0]) & inside(np.asarray(x), square[1])


def everywhere(work, jobs=None, workers=8):
    """The results of a function for every block, or for other jobs, from several processes."""
    with ProcessPoolExecutor(workers, initializer=locate, initargs=(NAME, str(CACHE))) as pool:
        return list(pool.map(work, squares() if jobs is None else jobs))


def warp(address, box, size, bands):
    """What one GeoTIFF shows of a box on the map, (bands, height, width), zero beyond it; or None."""
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="2"), rasterio.open(address) as src:
        west, south, east, north = rasterio.warp.transform_bounds(MAP, src.crs, *box)
        west, south, east, north = max(west, src.bounds.left), max(south, src.bounds.bottom), min(east, src.bounds.right), min(north, src.bounds.top)
        if east - west < 2 * src.res[0] or north - south < 2 * src.res[0]:
            return None
        window = src.window(west, south, east, north).round_offsets().round_lengths()
        metres = src.res[0] * (111320 if src.crs.is_geographic else 1)
        shrink = max(1, int((box[2] - box[0]) / size[0] / metres))
        data = src.read(bands, window=window, out_shape=(len(bands), math.ceil(window.height / shrink), math.ceil(window.width / shrink)),
                        resampling=rasterio.warp.Resampling.average)
        here = src.window_transform(window) * rasterio.Affine.scale(window.width / data.shape[2], window.height / data.shape[1])
        part = np.zeros((len(bands), size[1], size[0]), data.dtype)
        rasterio.warp.reproject(data, part, src_transform=here, src_crs=src.crs, dst_transform=rasterio.transform.from_bounds(*box, *size),
                                dst_crs=MAP, resampling=rasterio.warp.Resampling.cubic)
        return part


def tile_box(row, col):
    west, north = col * TILE - WIDTH / 2, UP + HEIGHT / 2 - row * TILE
    return west, north - TILE, west + TILE, north


@once
def photos():
    """The aerial photo, and its infrared, red and green at 1 m, tile by tile from the NAIP files."""
    whole, coarse = raster("photo", new=True), raster("infrared", new=True)
    files = naip_files(list(bounds("EPSG:3857")), YEAR)

    def fetch(place):
        row, col = place
        box = tile_box(row, col)
        x, y = convert(MAP, box[::2], box[1::2], "EPSG:3857")
        tile = np.zeros((4, PX, PX), np.uint8)
        for address, (west, south, east, north) in files:
            if west < x[1] + 20 and east > x[0] - 20 and south < y[1] + 20 and north > y[0] - 20 and not tile[:3].any(axis=0).all():
                part = warp(address, box, (PX, PX), [1, 2, 3, 4])
                if part is not None:
                    new = ~tile[:3].any(axis=0) & part[:3].any(axis=0)
                    tile[:, new] = part[:, new]
        tile = np.moveaxis(tile, 0, 2)
        whole[row * PX:(row + 1) * PX, col * PX:(col + 1) * PX] = np.where(tile[:, :, :3].any(axis=2, keepdims=True), SOFTER[tile[:, :, :3]], SEA)
        coarse[row * TILE:(row + 1) * TILE, col * TILE:(col + 1) * TILE] = SOFTER[cv2.resize(tile[:, :, [3, 0, 1]], (TILE, TILE), interpolation=cv2.INTER_AREA)]

    with ThreadPoolExecutor(32) as pool:
        list(pool.map(fetch, np.ndindex(ROWS, COLS)))


def elevation(box, size):
    """Heights in metres above NAVD 88 over a box on the map, from 3DEP."""
    frame = json.dumps({"wkt": rasterio.crs.CRS.from_string(MAP).to_wkt()})
    part = cached(CACHE / "dem.lerc", ELEVATION + "/exportImage",
                  dict(bbox=",".join(f"{v:.3f}" for v in box), bboxSR=frame, imageSR=frame, f="image", size=f"{size[0]},{size[1]}", format="lerc", pixelType="F32",
                       lercVersion=2, compressionTolerance=0.02, interpolation="RSP_BilinearInterpolation", renderingRule='{"rasterFunction":"None"}'))
    error, tile, valid = lerc.decode(part.read_bytes())
    if error or tile.shape != size[::-1]:
        raise ValueError("Invalid elevation samples")
    return np.where(np.isfinite(tile) & (np.abs(tile) < 4500) & (True if valid is None else valid.reshape(tile.shape) > 0), tile, 0)


@once
def terrain():
    """Heights 2.5 m apart, and from them the ground at every metre."""
    dem, ground, parts = raster("dem", new=True), raster("ground", new=True), 10
    h, w = dem.shape[0] // parts, dem.shape[1] // parts

    def fetch(place):
        row, col = place
        west, north = col * w * 2.5 - WIDTH / 2, UP + HEIGHT / 2 - row * h * 2.5
        dem[row * h:(row + 1) * h, col * w:(col + 1) * w] = elevation((west, north - h * 2.5, west + w * 2.5, north), (w, h))

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, np.ndindex(parts, parts)))
    dem.flush()

    def resample(square):
        rows, cols = square
        y0, x0 = max(0, int(rows.start / 2.5) - 2), max(0, int(cols.start / 2.5) - 2)
        window = np.array(dem[y0:int(rows.stop / 2.5) + 3, x0:int(cols.stop / 2.5) + 3])
        x, y = np.meshgrid((np.arange(cols.start, cols.stop) + 0.5) / 2.5 - 0.5 - x0, (np.arange(rows.start, rows.stop) + 0.5) / 2.5 - 0.5 - y0)
        ground[rows, cols] = cv2.remap(window, x.astype(np.float32), y.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(resample, squares()))


def survey_nodes(survey):
    """The files of a point cloud that reach into the area: names, points and corners in metres from its north-west corner."""
    ept = requests.get(f"{LIDAR}{survey}/ept.json", timeout=60).json()
    x0, y0, _, x1 = ept["bounds"][:4]
    west, south, east, north = bounds("EPSG:3857")

    def inside(key):
        depth, i, j, _ = map(int, key.split("-"))
        s = (x1 - x0) / 2 ** depth
        return x0 + i * s < east and x0 + (i + 1) * s > west and y0 + j * s < north and y0 + (j + 1) * s > south

    names, pages = [], ["0-0-0-0"]
    with ThreadPoolExecutor(32) as pool:
        while pages:
            batch, pages = pages, []
            for page in pool.map(lambda key: requests.get(f"{LIDAR}{survey}/ept-hierarchy/{key}.json", timeout=60).json(), batch):
                for key, count in page.items():
                    if inside(key):
                        (pages if count == -1 else names).append(key)
    names = sorted(set(names))
    depth, i, j = np.array([[int(v) for v in name.split("-")[:3]] for name in names]).T
    s = (x1 - x0) / 2.0 ** depth
    corners = [corner(*convert("EPSG:3857", x0 + (i + a) * s, y0 + (j + b) * s)) for a, b in ((0, 0), (1, 0), (0, 1))]
    return names, x0 + i * s, y0 + j * s, s, depth, np.stack(corners, axis=1)


@once
def lidar():
    """The highest lidar return in every square metre (NaN where there is none)."""
    raster("bare", new=True)
    (CACHE.parent / "lidar").mkdir(exist_ok=True)
    jobs = [(square, []) for square in squares()]
    for survey in SURVEYS:
        names, west, south, side, depth, at = survey_nodes(survey)
        low, high = np.minimum(at.min(axis=1), at[:, 1] + at[:, 2] - at[:, 0]), np.maximum(at.max(axis=1), at[:, 1] + at[:, 2] - at[:, 0])
        for (rows, cols), found in jobs:
            top, left = rows.start + (MARGIN if rows.start else 0), cols.start + (MARGIN if cols.start else 0)
            for k in np.flatnonzero((low[:, 0] < left + BLOCK) & (high[:, 0] > left) & (low[:, 1] < top + BLOCK) & (high[:, 1] > top)):
                found.append((survey, names[k], west[k], south[k], side[k], depth[k], at[k]))
    everywhere(lidar_block, jobs)


def lidar_block(job):
    (rows, cols), found = job
    top, left = rows.start + (MARGIN if rows.start else 0), cols.start + (MARGIN if cols.start else 0)
    high = min(BLOCK, HEIGHT - top)

    def fetch(node):
        path = CACHE.parent / "lidar" / f"{node[0]}-{node[1]}.laz"  # neighbouring blocks and areas share files
        for attempt in range(8):
            try:
                if path.exists():
                    return path.read_bytes()
                response = requests.get(f"{LIDAR}{node[0]}/ept-data/{node[1]}.laz", timeout=120)
                response.raise_for_status()
                part = path.with_suffix(f".{threading.get_ident()}-{left}-{top}")
                part.write_bytes(response.content)
                try:
                    part.replace(path)
                except OSError:
                    part.unlink(missing_ok=True)  # another process was first
                return response.content
            except (requests.RequestException, OSError):  # Windows lets no one read a file that another process is putting in place
                if attempt == 7:
                    raise
                time.sleep(0.5 * 2 ** attempt)

    best = np.full(high * BLOCK, -np.inf, np.float32)
    with ThreadPoolExecutor(12) as pool:
        for node, content in zip(found, pool.map(fetch, found)):
            points = laspy.read(io.BytesIO(content))
            x, y = np.asarray(points.x), np.asarray(points.y)
            if node[5] < 6:
                x, y = corner(*convert("EPSG:3857", x, y)).T
            else:  # a file this small is flat
                a, b, c = node[6]
                u, v = (x - node[2]) / node[4], (y - node[3]) / node[4]
                x, y = a[0] + u * (b[0] - a[0]) + v * (c[0] - a[0]), a[1] + u * (b[1] - a[1]) + v * (c[1] - a[1])
            col, row = np.floor(x).astype(int) - left, np.floor(y).astype(int) - top
            keep = (col >= 0) & (col < BLOCK) & (row >= 0) & (row < high) & ~np.isin(np.asarray(points.classification), (7, 18))  # low and high noise
            np.maximum.at(best, row[keep] * BLOCK + col[keep], np.asarray(points.z, np.float32)[keep])
    best[best == -np.inf] = np.nan
    raster("bare")[top:top + high, left:left + BLOCK] = best.reshape(high, BLOCK)


@once
def surface():
    """The lidar without its small gaps: dark roofs return no pulse now and then, and borrow the nearest neighbour. The public
    lidar leaves out whole tiles round the bases. On the coast a 2 m survey of 2016 fills them; elsewhere they stay NaN."""
    raster("top", new=True)
    area = [float(v) for v in bounds("EPSG:4326")]
    found = requests.post(PLANETARY + "stac/v1/search", json={"collections": ["3dep-lidar-dsm"], "bbox": area, "limit": 500}, timeout=60).json()["features"]
    token = requests.get(PLANETARY + "sas/v1/token/3dep-lidar-dsm", timeout=60).json()["token"]
    coast = [(f"{item['assets']['data']['href']}?{token}", item["bbox"]) for item in found if "WestCoastElNino" in item["id"]]
    jobs = []
    for rows, cols in squares():
        x, y = np.array([cols.start, cols.stop]) - WIDTH / 2, UP + HEIGHT / 2 - np.array([rows.stop, rows.start])
        lon, lat = convert(MAP, x, y, "EPSG:4326")
        jobs.append(((rows, cols), [address for address, (w, s, e, n) in coast if w < lon[1] and e > lon[0] and s < lat[1] and n > lat[0]]))
    everywhere(surface_block, jobs)


def surface_block(job):
    (rows, cols), coast = job
    part = np.array(raster("bare")[rows, cols])
    gap, near = ndimage.distance_transform_edt(np.isnan(part), return_indices=True)
    part = np.where(gap <= 5, part[tuple(near)], np.nan) if np.isfinite(part).any() else part
    for address in coast if np.isnan(part).any() else ():
        box = (cols.start - WIDTH / 2, UP + HEIGHT / 2 - rows.stop, cols.stop - WIDTH / 2, UP + HEIGHT / 2 - rows.start)
        with rasterio.open(address) as src:
            more = np.full(part.shape, np.nan, np.float32)
            rasterio.warp.reproject(rasterio.band(src, 1), more, dst_transform=rasterio.transform.from_bounds(*box, *part.shape[::-1]), dst_crs=MAP, dst_nodata=np.nan)
        part = np.where(np.isnan(part) & (np.abs(more) < 1500), more, part)
    inner = tuple(slice(MARGIN if span.start else 0, (MARGIN if span.start else 0) + min(BLOCK, most - span.start - (MARGIN if span.start else 0)))
                  for span, most in ((rows, HEIGHT), (cols, WIDTH)))
    raster("top")[tuple(slice(span.start + part_.start, span.start + part_.stop) for span, part_ in zip((rows, cols), inner))] = part[inner]


NEEDS = {"building": ("id", "subtype", "class", "is_underground", "height", "num_floors", "names"),
         "building_part": ("building_id", "min_height", "height", "num_floors"), "water": ("subtype",),
         "infrastructure": ("class", "source_tags"),
         "segment": ("subtype", "class", "subclass", "sources", "road_flags", "rail_flags", "connectors", "speed_limits", "access_restrictions")}


@functools.lru_cache(maxsize=8)
def overture(kind):
    """Overture's features of one kind in the area, with their shapes in metres from its north-west corner."""
    saved = CACHE.parent / f"beam-{kind}.parquet"  # both areas'
    if not saved.exists():
        source = pyarrow.dataset.dataset(f"{OVERTURE}theme={THEMES[kind]}/type={kind}/", format="parquet",
                                         filesystem=pyarrow.fs.S3FileSystem(anonymous=True, region="us-west-2"))
        x, y = np.meshgrid([-WIDTH / 2 - 300, WIDTH / 2 + 300], [-HEIGHT - 300, HEIGHT + 300])
        lon, lat = convert(MAP, x, y, "EPSG:4326")
        pyarrow.parquet.write_table(source.to_table(filter=within(lon.min(), lat.min(), lon.max(), lat.max())), saved)
    table = pyarrow.parquet.read_table(saved, columns=[*NEEDS[kind], "geometry"], filters=within(*bounds("EPSG:4326")))
    shapes = shapely.from_wkb(table.column("geometry").to_pylist())
    shapes = shapely.transform(shapes, pixels)
    rows = table.select(list(NEEDS[kind])).to_pylist()
    for row, shape in zip(rows, shapes):
        row["shape"] = shape
    return rows


def within(west, south, east, north):
    return ((pc.field("bbox", "xmin") < east) & (pc.field("bbox", "xmax") > west) & (pc.field("bbox", "ymin") < north) & (pc.field("bbox", "ymax") > south))


def fill(shape, box, dtype=np.uint8):
    """A 1 m mask of one polygon in the box (x0, y0, x1, y1), holes left out."""
    x0, y0, x1, y1 = box
    mask = np.zeros((y1 - y0, x1 - x0), dtype)
    for part in shapely.get_parts(shape):
        if part.geom_type == "Polygon" and not part.is_empty:
            rings = [np.round((np.asarray(r.coords) - (x0 + 0.5, y0 + 0.5)) * 16).astype(np.int32)
                     for r in (part.exterior, *part.interiors)]
            layer = np.zeros_like(mask)
            cv2.fillPoly(layer, rings, 1, shift=4)
            mask |= layer
    return mask


@once
def shores():
    """A 1 m mask of the sea, the bays and the lakes."""
    water = raster("water", new=True)
    shapes = [part for row in overture("water") if row["subtype"] != "human_made" and row["shape"].area > 400
              for part in shapely.get_parts(shapely.make_valid(row["shape"])) if part.geom_type == "Polygon"]
    tree = shapely.STRtree(shapes)
    for rows, cols in squares():
        box = (cols.start, rows.start, cols.stop, rows.stop)
        for i in tree.query(shapely.box(*box), predicate="intersects"):
            water[rows, cols] |= fill(shapely.intersection(shapes[i], shapely.box(*box).buffer(9)), box=box)


def far_out(water, metres):
    """How far to fade the photo to SEA, 0 to 1, from a mask of the water and the size of its pixels: the strips it was put
    together from differ most on open water."""
    return np.clip((cv2.distanceTransform(water.astype(np.uint8), cv2.DIST_L2, 5) * metres - 300) / 600, 0, 1)


@once
def offshore():
    """Fade the photo to one colour away from the coast."""
    picture, water = raster("photo"), raster("water")
    out = far_out(np.pad(water[10::20, 10::20], 1, mode="edge"), 20)
    np.save(CACHE / "out.npy", out[1:-1, 1:-1].reshape(ROWS, 50, COLS, 50).min(axis=(1, 3)))

    def fade(place):
        row, col = place
        part = out[row * 50:row * 50 + 52, col * 50:col * 50 + 52]
        if part.any():
            x, y = np.meshgrid(*[(np.arange(PX, dtype=np.float32) + 0.5) * 50 / PX + 0.5] * 2)
            share = cv2.remap(part.astype(np.float32), x, y, cv2.INTER_LINEAR)[:, :, None]
            tile = picture[row * PX:(row + 1) * PX, col * PX:(col + 1) * PX]
            tile[:] = np.rint(tile * (1 - share) + SEA * share).astype(np.uint8)

    with ThreadPoolExecutor(12) as pool:
        list(pool.map(fade, np.ndindex(ROWS, COLS)))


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


def raised(rows):
    """(footprint, base, top, plain, rise) for each of some buildings, in metres above NAVD 88. A house with a rise has a hipped
    roof that much above its walls."""
    surface, ground, water, city, out = raster("top"), raster("ground"), raster("water"), shapely.box(0, 0, WIDTH, HEIGHT), []
    for row in rows:
        for shape in shapely.get_parts(shapely.intersection(shapely.make_valid(row["shape"]), city)):
            shape = shapely.simplify(shape, 0.25)
            if shape.geom_type != "Polygon" or shape.area < 12:
                continue
            x0, y0 = np.floor(shape.bounds[:2]).astype(int)
            x1, y1 = np.minimum(np.ceil(shape.bounds[2:]).astype(int) + 1, (WIDTH, HEIGHT))
            mask = fill(shape, box=(x0, y0, x1, y1))
            if not mask.any():
                continue
            land = np.array(ground[y0:y1, x0:x1])
            window, floor = np.nan_to_num(surface[y0:y1, x0:x1] - land), float(np.percentile(land[mask > 0], 10))
            seen = float(np.percentile(window[mask > 0], 80))
            # Museum ships and pier sheds stand over mapped water. Like open roofs, they have no windows.
            plain = row["subtype"] == "outbuilding" or water[y0:y1, x0:x1][mask > 0].mean() > 0.5
            told = row["height"] or (row["num_floors"] or 0) * 3.4
            if seen > 2.2 and told < 1.4 * seen + 8:
                house = None if plain else pitched(shape, mask, window, (x0, y0))
                if house and city.contains(house[0]):
                    out.append((house[0], floor, floor + house[1], plain, house[2] - house[1]))
                    continue
                inner = cv2.erode(mask, np.ones((3, 3), np.uint8))
                for tier, base, top in tiers(shape, inner if inner.sum() > 20 else mask, window, (x0, y0), 0):
                    # Low steps on a roof are plant rooms, which have no windows.
                    out.append((tier, floor + base, floor + max(top, base + 2.2), plain or (base > 6 and top - base < 6), 0))
                continue
            # Built after the lidar flight, or where there is none: use the mapped height and parts.
            pieces = [(p["shape"], p["min_height"] or 0, p["height"] or (p["num_floors"] or 0) * 3.4) for p in row["parts"]]
            for piece, base, top in [p for p in pieces if p[2] > p[1]] or [(shape, 0, told or 6)]:
                for poly in shapely.get_parts(shapely.intersection(shapely.make_valid(piece), city)):
                    if poly.geom_type == "Polygon" and poly.area > 6:
                        out.append((poly, floor + base, floor + top, plain, 0))
    return out


def buildings():
    parts = {}
    for row in overture("building_part"):
        parts.setdefault(row["building_id"], []).append({k: row[k] for k in ("shape", "min_height", "height", "num_floors")})
    rows = [{**{k: row[k] for k in ("subtype", "height", "num_floors", "shape")}, "parts": parts.get(row["id"], [])}
            for row in overture("building") if not row["is_underground"]]
    place = lambda row: (int(row["shape"].bounds[1]) // BLOCK, int(row["shape"].bounds[0]) // BLOCK)
    rows.sort(key=place)
    return [part for some in everywhere(raised, [rows[i:i + 400] for i in range(0, len(rows), 400)]) for part in some]


def settled(parts, ground, others=()):
    """The parts of buildings with each one on the ground or on another. The map and the lidar now and then give a tower
    without what is under it, which would leave it in the air. `others` are blocks that also bear."""
    parts = list(parts)
    bearing = [(p[0], p[1], p[2]) for p in parts] + list(others)
    tree, moved = shapely.STRtree([b[0] for b in bearing]), 0
    for i, (shape, base, top, plain, rise) in enumerate(parts):
        x, y = (int(np.clip(v, 0, most - 1)) for v, most in zip(shape.representative_point().coords[0], (WIDTH, HEIGHT)))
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


def roads(surface, ground):
    """Raised decks as (width, x/y/z rows) and street-light positions as x/y/z rows. Leaves lamps.npy for build_beam_detail.py:
    where the pole of each stands, the way its arm points, and whether it is a freeway's."""
    decks, lamps = [], []

    def lamp(p, ahead, off, z, freeway):
        """A pole `off` metres to the right of a point, or to the left if negative, with its arm over the road."""
        side = np.array([-ahead[1], ahead[0]]) * np.sign(off)  # rows run south, so right of (x, y) is (-y, x)
        x, y = p + side * abs(off)
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            lamps.append((x, y, ground[int(y), int(x)] if z is None else z, math.atan2(side[1], -side[0]), freeway))

    for row in overture("segment"):
        width = ROADS.get(row["class"]) if row["subtype"] == "road" else 6 if row["subtype"] == "rail" else None
        if not width or row["shape"].length < 1:
            continue
        road = beam_roads.of_segment(row, CACHE.parent) if row["subtype"] == "road" else None
        width, freeway = round(road.width) if road else width, bool(road and road.kind == beam_roads.FREEWAY)
        raised = [flag["between"] or [0, 1] for flag in (row["road_flags"] or []) + (row["rail_flags"] or [])
                  if "is_bridge" in flag["values"]]
        tunnel = any("is_tunnel" in flag["values"] for flag in (row["road_flags"] or []) + (row["rail_flags"] or []))
        if tunnel:
            continue
        for start, end in raised:
            line = shapely.ops.substring(row["shape"], start, end, normalized=True)
            for part in shapely.get_parts(shapely.intersection(line, shapely.box(0, 0, WIDTH, HEIGHT))):
                if part.geom_type != "LineString" or part.length < 1:
                    continue
                at = np.linspace(0, 1, max(2, round(part.length / 8) + 1))
                xy = shapely.get_coordinates(shapely.line_interpolate_point(part, at, normalized=True))
                run = np.arange(len(xy))
                z = np.array([np.median(surface[max(0, y - 2):y + 3, max(0, x - 2):x + 3]) for x, y in np.minimum(xy.astype(int), (WIDTH - 1, HEIGHT - 1))])
                known = np.isfinite(z)
                if not known.any():
                    continue
                # Carry the deck across lidar gaps, then drop passing trucks.
                z = np.interp(run, run[known], z[known])
                line = np.column_stack([xy[run], ndimage.median_filter(z, 5, mode="nearest")])
                decks.append((width, line))
                if road:
                    for p, q in zip(line[2:-1:5], line[3::5]):
                        lamp(p[:2], (q - p)[:2] / max(1e-6, np.hypot(*(q - p)[:2])), width / 2 - 0.4, p[2], freeway)
        if road and not raised:
            apart = 50 if freeway else 34
            for k in range(int(row["shape"].length // apart)):
                p, q = shapely.get_coordinates([row["shape"].interpolate(apart * (k + 0.5) + step) for step in (0, 1)])
                left = k % 2 and road.back  # by turns on a road with two directions
                lamp(p, (q - p) / max(1e-6, np.hypot(*(q - p))), -road.left - 0.8 if left else road.right + (1.6 if freeway else 0.8), None, freeway)
    lamps = np.array(lamps).reshape(-1, 5)  # none stands at sea
    np.save(CACHE / "lamps.npy", lamps)
    reach, high = np.where(lamps[:, 4:] > 0, (4.6, 12.0), (2.4, 8.9)).T  # as beam_landmarks/props.py builds them
    return decks, np.column_stack([lamps[:, 0] + reach * np.cos(lamps[:, 3]), lamps[:, 1] - reach * np.sin(lamps[:, 3]), lamps[:, 2] + high])


def parked_cars(surface, ground, deck):
    """x, y, height and heading of cars at the kerb of quiet streets. Their places are made up."""
    rng, cars = np.random.default_rng(8), []
    for row in overture("segment"):
        road = beam_roads.of_segment(row, CACHE.parent) if row["subtype"] == "road" else None
        flags = {value for flag in row["road_flags"] or [] for value in flag["values"]}
        if not road or road.kind != beam_roads.LOCAL or "is_tunnel" in flags:
            continue
        line, at = row["shape"], rng.uniform(0, 30)
        while at < line.length - 3:
            a, b = shapely.get_coordinates([line.interpolate(at), line.interpolate(at + 2)])
            along = (b - a) / max(1e-6, np.hypot(*(b - a)))
            side = rng.choice([-1, 1])
            # Traffic keeps to the right. Rows run south, so right of (x, y) is (-y, x).
            x, y = a + np.array([-along[1], along[0]]) * side * (road.right - 1.5)
            if 3 <= x < WIDTH - 3 and 3 <= y < HEIGHT - 3:
                on = int(y), int(x)
                z = ground[on]
                if "is_bridge" in flags and not abs(surface[on] - z) < 1.5:
                    z = deck[on]  # NaN beside the deck, which leaves the car out
                heading = math.atan2(along[0] * side, -along[1] * side)
                if np.isfinite(z):
                    cars.append((x, y, z, heading))
            at += rng.uniform(9, 45)
    return np.array(cars)


# m/s where the map gives no limit, and who may use each class of road.
DRIVE = {"motorway": 28, "trunk": 22, "primary": 17, "secondary": 15, "tertiary": 13, "residential": 10, "unclassified": 10, "living_street": 5}
WALK = {"footway", "pedestrian", "path", "living_street", "residential", "unclassified", "tertiary", "secondary"}


def network(walking):
    """Directed stretches of road between junctions: {from: [(to, seconds, points, m/s, raised, lanes)]}, the lanes as metres to
    the right of the points."""
    ways = {}
    for row in overture("segment"):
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
        road = beam_roads.of_segment(row, CACHE.parent)
        kerb = [0 if kind in ("footway", "path", "pedestrian") or not road else road.right + 1.2]
        ahead, back = (kerb, kerb) if walking or not road else (road.lanes(), road.lanes(True) or road.lanes())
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
                ways.setdefault(start, []).append((end, seconds, xy, speed, up, ahead))
            if walking or "backward" not in closed:
                ways.setdefault(end, []).append((start, seconds, xy[::-1], speed, up[::-1], back))
    return ways


def way_back(ways, start, goal, used, most):
    """The quickest way from start to goal within `most` seconds, rather not on stretches already used."""
    best, queue, came = {start: 0.0}, [(0.0, start)], {}
    while queue:
        cost, at = heapq.heappop(queue)
        if at == goal:
            out = []
            while at != start:
                at, way = came[at]
                out.append(way)
            return out[::-1]
        if cost > most:
            return None
        if cost > best[at]:
            continue
        for way in ways.get(at, ()):
            next_cost = cost + way[1] * (3 if (at, way[0]) in used or (way[0], at) in used else 1)
            if next_cost < best.get(way[0], math.inf):
                best[way[0]] = next_cost
                came[way[0]] = (at, way)
                heapq.heappush(queue, (next_cost, way[0]))
    return None


def streets(ground, deck, built):
    """Closed loops along the real streets and paths, for cars and people that move: (kind, movers, phase, points) with x, y, z
    and m/s at each point. A mover's place at any time follows from these alone, so every view and the simulator agree
    (streets.ts, city.cpp)."""
    rng, loops = np.random.default_rng(11), []
    for kind, most, seconds in ((0, 14, (150, 420)), (1, 10, (200, 700))):
        ways = network(walking=kind == 1)
        inside = lambda way: ((way[2] > 20) & (way[2] < (WIDTH - 20, HEIGHT - 20))).all()
        ways = {a: [w for w in out if inside(w)] for a, out in ways.items()}
        starts = {}
        for a, out in ways.items():
            if len(out) >= 2:
                starts.setdefault(tuple((out[0][2][0] // TILE).astype(int)), []).append(a)
        for near in starts.values():
            # More where there are many streets.
            wanted, made = min(most, math.ceil(len(near) / 20)), 0
            for start in rng.choice(len(near), size=3 * wanted):
                if made == wanted:
                    break
                start, trip, spent, used = near[start], [], 0.0, set()
                at, aim = start, rng.uniform(*seconds) / 2
                while spent < aim and ways.get(at):
                    options = [w for w in ways[at] if (w[0], at) not in used and (at, w[0]) not in used] or ways[at]
                    way = options[rng.integers(len(options))]
                    used.add((at, way[0]))
                    trip.append(way)
                    spent += way[1]
                    at = way[0]
                back = way_back(ways, at, start, used, 3 * seconds[1]) if spent >= aim and at != start else None
                if not back or not seconds[0] < spent + sum(w[1] for w in back) < 3 * seconds[1]:
                    continue
                points, lane = [], rng.random()  # each loop keeps to the inner or the outer lanes
                for _, _, xy, speed, up, lanes in trip + back:
                    step = np.gradient(xy, axis=0)
                    step /= np.maximum(np.hypot(*step.T), 1e-6)[:, None]
                    # Keep right: rows run south, so right of (x, y) is (-y, x).
                    points += [(*p, speed, u) for p, u in zip(xy + np.column_stack([-step[:, 1], step[:, 0]]) * lanes[int(lane * len(lanes))], up)]
                points = np.array(points)
                points = points[np.concatenate([[True], np.hypot(*np.diff(points[:, :2], axis=0).T) > 1.5])]
                if len(points) < 6 or np.abs(points[:, :2] - points[:, :2].mean(0)).max() > 7000:
                    continue
                # Round the corners, and slow down for them.
                before, after = np.roll(points[:, :2], 1, axis=0), np.roll(points[:, :2], -1, axis=0)
                turn = np.abs(np.angle(np.exp(1j * (np.angle((after - points[:, :2]) @ (1, 1j)) - np.angle((points[:, :2] - before) @ (1, 1j))))))
                points[:, :2] = 0.7 * points[:, :2] + 0.15 * (before + after) if kind == 0 else points[:, :2]
                points[:, 2] = np.minimum(points[:, 2], np.where(turn > 0.35, 5.0 if kind == 0 else 1.35, 99))
                x, y = np.clip(points[:, :2].astype(int), 0, (WIDTH - 1, HEIGHT - 1)).T
                if kind == 1 and built[y, x].mean() > 0.15:
                    continue  # the map runs it through a building
                z = np.where((points[:, 3] > 0) & np.isfinite(deck[y, x]), np.nan_to_num(deck[y, x]), ground[y, x])
                length = np.hypot(*(after - points[:, :2]).T).sum()
                movers = int(np.clip(length / (95 if kind == 0 else 110), 2, 24))
                loops.append((kind, movers, int(rng.integers(65536)), np.column_stack([points[:, :2], z, points[:, 2]])))
                made += 1
    print(f"streets: {sum(l[1] for l in loops if l[0] == 0)} cars and {sum(l[1] for l in loops if l[0] == 1)} people on {len(loops)} loops")
    return loops


def breakers():
    """Where surf breaks, on a grid of 20 m: within 250 m of land that faces the open sea, which lies to the west."""
    water = np.pad(np.array(raster("water")[10::20, 10::20]), 60, mode="edge")
    away = lambda mask: cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5) * 20
    deep = ndimage.label(away(water) > 700)[0]
    sea = away(deep != deep[len(deep) // 2, 0]) < 900
    return (water & sea & (away(water) < 250))[60:-60, 60:-60].astype(bool)


def shade(rgb):
    """How pale each pixel is, which tells hulls from water."""
    return rgb.max(axis=2)


def boats(square):
    """Footprints of the boats and docks the photo shows in a block: pale, compact shapes on the bay."""
    rows, cols = square
    water, k, out = np.array(raster("water")[rows, cols]), PX / TILE, []
    if not water.any() or water.all():  # the open sea
        return out
    twice = 2 * (cols.stop - cols.start), 2 * (rows.stop - rows.start)
    window = raster("photo")[round(rows.start * k):round(rows.stop * k), round(cols.start * k):round(cols.stop * k)]
    grey = shade(cv2.resize(np.array(window), twice, interpolation=cv2.INTER_AREA))
    bay = cv2.erode(cv2.resize(water, twice, interpolation=cv2.INTER_NEAREST), np.ones((3, 3), np.uint8))
    pale = ((grey > 165) & (bay > 0)).astype(np.uint8)
    for contour in cv2.findContours(pale, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
        area = cv2.contourArea(contour) / 4
        if 8 < area < 900:
            rect = cv2.minAreaRect(contour)
            long, short = max(rect[1]) / 2 + 0.5, min(rect[1]) / 2 + 0.5
            if 4.5 < long < 80 and 1.7 < long / short < 7 and area > 0.5 * long * short:
                ring = cv2.boxPoints(rect) / 2 + (cols.start, rows.start)
                if own(square, *ring.mean(0)[::-1]):
                    out.append((shapely.Polygon(ring), min(9.0, 0.8 + 0.13 * long)))
    return out


def wired(woods):
    """Which trees are really the wires of a power line, which look like tall, thin crowns to the lidar."""
    thin = np.flatnonzero((woods[:, 2] > 8) & (woods[:, 3] < 2.6))
    lines = [(row["shape"], 22 if row["class"] == "power_line" else 5) for row in overture("infrastructure") if row["class"] in ("power_line", "minor_line")]
    found = np.zeros(len(woods), bool)
    if lines and len(thin):
        near = shapely.STRtree(shapely.points(woods[thin, :2])).query([line for line, _ in lines], predicate="dwithin", distance=[reach for _, reach in lines])[1]
        found[thin[near]] = True
    return found


def berths():
    """Footprints of the boats packed side by side along the mapped docks of the marinas, where boats() sees one pale mass."""
    picture, water, k, found = raster("photo"), raster("water"), PX / TILE, []
    for row in overture("infrastructure"):
        if row["class"] != "pier" or row["shape"].geom_type != "LineString":
            continue
        line = np.asarray(row["shape"].coords)
        for a, b in zip(line, line[1:]):
            long = np.hypot(*(b - a))
            if long < 8 or not (np.minimum(a, b) > 40).all() or not (np.maximum(a, b) < (WIDTH - 40, HEIGHT - 40)).all():
                continue
            along = (b - a) / long
            for side in (np.array([-along[1], along[0]]), np.array([along[1], -along[0]])):
                # Rows along the dock and columns away from it, 0.3 m apart. Hulls are pale, and water and docks are not.
                t, o = np.arange(0, long, 0.3), np.arange(1.5, 27, 0.3)
                spots = a + t[:, None, None] * along + o[None, :, None] * side
                low = np.floor(spots.min((0, 1)) * k).astype(int) - 2
                high = np.ceil(spots.max((0, 1)) * k).astype(int) + 3
                window = shade(np.array(picture[low[1]:high[1], low[0]:high[0]]))
                at = (spots * k - low - 0.5).astype(np.float32)
                pale = cv2.remap(window, at[..., 0], at[..., 1], cv2.INTER_LINEAR) > 158
                x, y = np.moveaxis(spots.astype(int), 2, 0)
                pale &= water[y, x] > 0
                moored = np.pad(pale[:, 6:20].mean(axis=1) > 0.45, 1).astype(int)
                for start, end in zip(np.flatnonzero(np.diff(moored) > 0), np.flatnonzero(np.diff(moored) < 0)):
                    parts = max(1, round((end - start) * 0.3 / 4.4))
                    for from_, to in zip(*(np.linspace(start, end, parts + 1)[j:j + parts].astype(int) for j in (0, 1))):
                        beam = (to - from_) * 0.3
                        inner = pale[from_ + (to - from_) // 4:max(to - (to - from_) // 4, from_ + 1)].mean(axis=0) > 0.3
                        inner = ndimage.binary_closing(np.pad(inner, 6), np.ones(6))[6:-6]  # across windows and cockpits
                        gap = np.flatnonzero(~inner[6:])
                        reach = 1.5 + 0.3 * (6 + (gap[0] if len(gap) else len(inner) - 6)) - 0.6
                        if beam < 1.5 or not 5 < reach < 26 or reach < 1.7 * beam:
                            continue
                        half, middle = min(beam, reach / 2.4) / 2, a + along * (from_ + to) * 0.15
                        ring = [middle + along * u + side * v for u, v in ((-half, 0.6), (half, 0.6), (half, 0.6 + reach), (-half, 0.6 + reach))]
                        found.append((shapely.Polygon(ring), min(9.0, 0.8 + 0.13 * reach)))
    # Where docks meet, two of them may claim the same hull: the longer one is right.
    found.sort(key=lambda berth: -berth[0].area)
    tree, gone = shapely.STRtree([hull for hull, _ in found]), set()
    for k, (hull, _) in enumerate(found):
        if k not in gone:
            gone |= {j for j in tree.query(hull, predicate="intersects") if j > k and found[j][0].intersection(hull).area > 0.25 * found[j][0].area}
    return [berth for k, berth in enumerate(found) if k not in gone]


def trees(square):
    """x, y, height and crown radius of every canopy peak in a block over ground that is still green."""
    top, ground, built, water, infrared = (np.array(raster(name)[square]) for name in ("top", "ground", "built", "water", "infrared"))
    if water.all():
        return np.zeros((0, 4))
    distance = lambda mask: cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    seen = np.isfinite(top)
    height = np.nan_to_num(top - ground)
    nir, red = infrared[:, :, 0].astype(np.float32), infrared[:, :, 1].astype(np.float32)
    lush = cv2.blur((nir - red) / np.maximum(nir + red, 1), (3, 3))
    open_land = (cv2.dilate(built, np.ones((3, 3), np.uint8)) == 0) & (water == 0)
    canopy = cv2.medianBlur(np.where((lush > 0.02) & open_land & (height < 45), height, 0).astype(np.float32), 3)
    # Where there is no lidar, crowns are the dark-edged, very green spots; lawns are smooth.
    rough = np.sqrt(np.maximum(0, cv2.blur(nir ** 2, (5, 5)) - cv2.blur(nir, (5, 5)) ** 2))
    guess = distance((lush > 0.16) & (rough > 14) & open_land & ~seen)
    canopy = np.where(seen, canopy, np.where(guess > 1.2, 3 + 1.6 * np.minimum(guess, 5), 0)).astype(np.float32)
    smooth = cv2.GaussianBlur(canopy.astype(np.float32), (0, 0), 1.0)
    peak = (smooth == cv2.dilate(smooth, np.ones((6, 6), np.uint8))) & (canopy > 2.6)
    y, x = np.nonzero(peak)
    radius = distance(canopy > 0.4 * cv2.dilate(canopy, np.ones((7, 7), np.uint8)))[y, x]
    tall = cv2.dilate(canopy, np.ones((3, 3), np.uint8))[y, x]
    found = np.column_stack([x + square[1].start + 0.5, y + square[0].start + 0.5, tall, np.clip(1.25 * radius, 1.2, 7)])
    return found[own(square, found[:, 1], found[:, 0])]


# The sections of a part of the city, in file order (beam-model.ts, city.cpp).
SECTIONS = ("prisms", "rings", "points", "triangles", "trees", "lights", "cars", "decks", "deckPoints")
TALL = 14  # m: buildings over this show from far off
TOWN = 100  # low buildings on a tile that make it worth a sharp photo; the site may not grow past 1 GB
DISTRICT = 2  # tiles on each side of a part of city.bin


def pack(middle, span, city=(), decks=(), lights=(), woods=(), cars=(), blocks=()):
    """Everything on one square of the map in 16-bit words: positions in 1/65535 of `span` metres round its middle, heights in
    decimetres. Returns the number of records in each section, and the words."""
    prisms, rings, points, triangles = [], [], [], []
    spot = lambda xy: np.clip(np.rint(((np.asarray(xy) - middle) / span + 0.5) * 65535), 0, 65535).astype(np.uint16)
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
    none = np.zeros((0, 4))
    woods, cars, lights = (np.asarray(v, float) if len(v) else none for v in (woods, cars, lights))
    sections = [np.array(prisms), np.array(rings), np.concatenate(points or [none]), np.concatenate(triangles or [none]),
                np.column_stack([spot(woods[:, :2]), deci(woods[:, 2:])]), np.column_stack([spot(lights[:, :2]), deci(lights[:, 2])]),
                np.column_stack([spot(cars[:, :2]), deci(cars[:, 2]), np.rint(cars[:, 3] / math.tau * 65536).astype(int) % 65536]),
                np.array([[len(line), width] for width, line in decks]), np.concatenate([np.column_stack([spot(d[:, :2]), deci(d[:, 2])]) for _, d in decks] or [none])]
    data = [s.astype("<u2").ravel() for s in sections]
    widths = (4, 1, 2, 3, 4, 3, 4, 2, 3)
    return [len(words) // width for words, width in zip(data, widths)], np.concatenate(data)


def by_tile(places, side=1):
    """{(row, column): numbers of the places on it}, for tiles of `side` km."""
    if not len(places):
        return {}
    col, row = (np.clip(np.asarray(places)[:, axis] // (TILE * side), 0, math.ceil(most / side) - 1).astype(int) for axis, most in ((0, COLS), (1, ROWS)))
    key = row * COLS + col
    order = np.argsort(key, kind="stable")
    cuts = np.flatnonzero(np.diff(key[order])) + 1
    return {(int(key[some[0]]) // COLS, int(key[some[0]]) % COLS): some for some in np.split(order, cuts)}


def districts(decks):
    """The decks cut where they leave a district, so that each piece lies in one."""
    for width, line in decks:
        home = (line[:, :2] // (TILE * DISTRICT)).astype(int) @ (1, 1000)
        for run in np.split(np.arange(len(line)), np.flatnonzero(np.diff(home)) + 1):
            piece = line[run[0]:run[-1] + 2]  # up to the next one's first point
            if len(piece) > 1:
                yield width, piece


def relief():
    """The ground at points 10 m apart from 10 m outside the area, and 50 m apart from its corner."""
    dem, found = np.array(raster("dem")), []  # a blur over an even number of samples lies half a sample back, on the points
    for step, margin in ((10, 1), (50, 0)):
        smooth = cv2.blur(dem, (int(step / 2.5), int(step / 2.5)), borderType=cv2.BORDER_REPLICATE)
        y, x = np.meshgrid(*((np.arange(-margin, most // step + 1 + margin) * step / 2.5) for most in (HEIGHT, WIDTH)), indexing="ij")
        found.append(np.rint(ndimage.map_coordinates(smooth, [y, x], order=1, mode="nearest") * 10).astype(np.int16))
    return found


def squeeze(*parts):
    return zlib.compress(b"".join(np.ascontiguousarray(p).tobytes() for p in parts), 9)


def write(dest, city, decks, lights, woods, cars, blocks, loops, models):
    """The area's files but for the photos: city.bin, block-RRCC.bin, height.i16, landmarks.bin, water.png and site.json."""
    ground, water, (fine, coarse) = raster("ground"), raster("water"), relief()
    middles = lambda parts: np.array([[(p[0].bounds[0] + p[0].bounds[2]) / 2, (p[0].bounds[1] + p[0].bounds[3]) / 2] for p in parts]).reshape(-1, 2)

    def foot(part):
        """Far off the page knows the ground only coarsely, so a tall building goes down to the lowest ground round it."""
        shape, base, top, plain, rise = part
        ring = np.asarray(shape.exterior.coords)
        x, y = np.clip(np.concatenate([ring, (ring + np.roll(ring, 1, axis=0)) / 2]).astype(int), 0, (WIDTH - 1, HEIGHT - 1)).T
        low = ground[y, x]
        return (shape, min(base, float(low.min()) - 0.2), top, plain, rise) if base < low.max() + 1 else part

    tall = [foot(p) for p in city if p[2] - p[1] > TALL]
    low = [p for p in city if p[2] - p[1] <= TALL]
    decks = list(districts(decks))
    groups = [by_tile(v, DISTRICT) for v in (middles(tall), middles(blocks), lights, [line[:-1, :2].mean(0) for _, line in decks])]
    heads, bodies = [], []
    for row, col in sorted(set().union(*groups)):
        some = [[things[i] for i in group.get((row, col), ())] for group, things in zip(groups, (tall, blocks, lights, decks))]
        middle = (np.array([col, row]) + 0.5) * DISTRICT * TILE
        counts, words = pack(middle, 2 * DISTRICT * TILE, some[0], some[3], some[2], blocks=some[1])
        heads.append([col, row, *counts])
        bodies.append(words)
    (dest / "city.bin").write_bytes(squeeze(np.array([len(heads)], "<u4"), np.array(heads, "<u4"), *bodies))

    groups = [by_tile(v) for v in (middles(low), woods, cars, [loop[3][:, :2].mean(0) for loop in loops])]
    kinds, out = np.zeros((ROWS, COLS), int), np.load(CACHE / "out.npy")
    # What is worth a model is worth a sharp photo.
    marked = {(int((HEIGHT / 2 - y) // TILE), int((x + WIDTH / 2) // TILE)) for x, y in (model.middle() for model in models)}

    def block(place):
        row, col = place
        wet = water[row * TILE:(row + 1) * TILE, col * TILE:(col + 1) * TILE]
        sea, stands = wet.mean(), len(groups[0].get(place, ()))
        if out[place] == 1 and place not in marked and not any(place in group for group in groups):
            return  # open sea, all of one colour
        kinds[place] = 2 if stands >= TOWN or 0.05 < sea < 0.995 or place in marked else 1
        some = [[things[i] for i in group.get(place, ())] for group, things in zip(groups, (low, woods, cars, loops))]
        middle = (np.array([col, row]) + 0.5) * TILE
        counts, words = pack(middle, 2 * TILE, some[0], woods=some[1], cars=some[2])
        # Loops reach far from their tile: quarters of a metre from its middle.
        moving = [np.array([len(some[3])]), *(np.array([kind, len(points), movers, phase]) for kind, movers, phase, points in some[3]),
                  *(np.rint(np.column_stack([(points[:, :2] - middle) * 4, points[:, 2:] * 10])).ravel() for *_, points in some[3])]
        moving = np.concatenate(moving).astype(np.int64).astype("<u2")
        heights = fine[row * 100:row * 100 + 103, col * 100:col * 100 + 103].astype(np.int32)
        heights = np.diff(heights, axis=1, prepend=np.concatenate([[[0]], heights[:-1, :1]])).astype("<i2")  # steps compress well
        shore = np.rint(cv2.resize(wet * 255.0, (400, 400), interpolation=cv2.INTER_AREA)).astype(np.uint8)
        head = np.array([*counts, len(moving), heights.shape[0], shore.shape[0]], "<u4")
        (dest / f"block-{row:02}{col:02}.bin").write_bytes(squeeze(head, words, moving, heights, shore))

    with ThreadPoolExecutor(12) as pool:
        list(pool.map(block, np.ndindex(ROWS, COLS)))
    coarse.astype("<i2").tofile(dest / "height.i16")
    (dest / "landmarks.bin").write_bytes(beam_landmarks.kit.pack(models))
    small = np.concatenate([cv2.resize(water[top:top + TILE] * 255.0, (WIDTH // 20, 50), interpolation=cv2.INTER_AREA) for top in range(0, HEIGHT, TILE)])
    Image.fromarray(np.rint(small).astype(np.uint8)).save(dest / "water.png", optimize=True)
    lon, lat = convert(MAP, [0], [UP], "EPSG:4326")
    meta = dict(base=[round(float(lat[0]), 7), round(float(lon[0]), 7)], size=[WIDTH, HEIGHT], up=UP, minM=int(coarse.min() // 10), maxM=int(coarse.max() // 10 + 1),
                kinds=["".join(map(str, row)) for row in kinds])  # per tile: 0 open sea, 1 without the sharpest photo, 2 with it
    (dest / "site.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(tall)} tall and {len(low)} low parts, {len(models)} landmarks, tiles {np.bincount(kinds.ravel())}")
    return kinds


class Survey:
    """What the landmark models are measured on, in metres east and north of the middle of the area."""
    def __init__(self, decks, city):
        self.terrain, self.surface = raster("ground"), raster("top")
        self.decks = [(width, line * (1, -1, 1) + (-WIDTH / 2, HEIGHT / 2, 0)) for width, line in decks]
        self.shapes = [part for row in overture("building") for part in shapely.get_parts(row["shape"]) if part.geom_type == "Polygon"]
        self.tree = shapely.STRtree(self.shapes)
        self.city, self.pieces = city, shapely.STRtree([part[0] for part in city])

    def ground(self, x, y):
        return float(self.terrain[int(np.clip(HEIGHT / 2 - y, 0, HEIGHT - 1)), int(np.clip(x + WIDTH / 2, 0, WIDTH - 1))])

    def top(self, x, y, r=1):
        """The lidar's median height round a point, or None."""
        i, j = int(HEIGHT / 2 - y), int(x + WIDTH / 2)
        z = self.surface[max(0, i - r):i + r + 1, max(0, j - r):j + r + 1]
        return float(np.nanmedian(z)) if np.isfinite(z).any() else None

    def parts(self, x, y):
        """What the survey made of the building over a point: (outline, base, top) for each of its parts."""
        spot = shapely.Point(x + WIDTH / 2, HEIGHT / 2 - y)
        whole = shapely.union_all([self.shapes[i] for i in self.tree.query(spot, predicate="dwithin", distance=1.5)] or [self.shapes[self.tree.nearest(spot)]])
        found = [self.city[i] for i in self.pieces.query(whole, predicate="intersects")]
        return [(beam_landmarks.kit.ccw(np.asarray(shape.exterior.coords)[:-1] * (1, -1) + (-WIDTH / 2, HEIGHT / 2)), z0, z1)
                for shape, z0, z1, *_ in found if shapely.intersection(shape, whole).area > 0.7 * shape.area]

    def tall(self, least):
        """A point in every building that stands `least` metres over its ground, tallest first, and that height."""
        found = {}
        for shape, _, z1, *_ in self.city:
            spot = shape.representative_point()
            high = z1 - self.ground(spot.x - WIDTH / 2, HEIGHT / 2 - spot.y)
            if high >= least:
                whole = self.tree.nearest(spot)
                found[whole] = max(found.get(whole, (0,)), (high, spot.x - WIDTH / 2, HEIGHT / 2 - spot.y))
        return [(x, y, high) for high, x, y in sorted(found.values(), reverse=True)]

    def seen_from(self, frame):
        return Elsewhere(self, frame)

    def spot(self, lat, lon):
        """Metres east and north of the middle for a place on the map."""
        x, y = pixels(np.array([[lon, lat]]))[0]
        return float(x - WIDTH / 2), float(HEIGHT / 2 - y)

    def outline(self, x, y, simplify=0.3):
        """The mapped outline of the building over a point, counter-clockwise, or of the nearest one."""
        spot = shapely.Point(x + WIDTH / 2, HEIGHT / 2 - y)
        shape = shapely.simplify(self.shapes[self.tree.nearest(spot)], simplify)
        ring = np.asarray(shape.exterior.coords)[:-1] * (1, -1) + (-WIDTH / 2, HEIGHT / 2)
        return beam_landmarks.kit.ccw(ring)


class Elsewhere:
    """This area's survey in the metres of one of the squares in FRAMES, so that the models measured there can be made here. Such
    a square lies level in EPSG:3857."""
    def __init__(self, survey, frame):
        lat, lon, size = FRAMES[frame]
        e2 = 6.6943799901413165e-3
        s = 1 - e2 * math.sin(math.radians(lat)) ** 2
        up = math.degrees(size / 2 * s ** 1.5 / (R * (1 - e2)))
        across = math.degrees(size / 2 * math.sqrt(s) / (R * math.cos(math.radians(lat))))
        low, high = np.array(mercator(lon - across, lat - up)), np.array(mercator(lon + across, lat + up))
        self.survey, self.middle, self.metre = survey, (low + high) / 2, (high - low) / size
        self.decks = [(width, np.column_stack([self.back(line[:, :2]), line[:, 2]])) for width, line in survey.decks
                      if np.abs(self.back(line[:1, :2])).max() < size / 2]

    def out(self, x, y):
        x, y = convert("EPSG:3857", *(np.array([x, y], float) * self.metre + self.middle))
        return np.array([x[0], y[0] - UP])

    def back(self, ring):
        ring = np.asarray(ring, float)
        x, y = convert(MAP, ring[:, 0], ring[:, 1] + UP, "EPSG:3857")
        return (np.column_stack([x, y]) - self.middle) / self.metre

    def spot(self, lat, lon):
        return tuple(float(v) for v in (np.array(mercator(lon, lat)) - self.middle) / self.metre)

    def ground(self, x, y):
        return self.survey.ground(*self.out(x, y))

    def top(self, x, y, r=1):
        return self.survey.top(*self.out(x, y), r)

    def parts(self, x, y):
        return [(self.back(ring), z0, z1) for ring, z0, z1 in self.survey.parts(*self.out(x, y))]

    def outline(self, x, y, simplify=0.3):
        return self.back(self.survey.outline(*self.out(x, y), simplify))

    def bring(self, models):
        """The models moved and turned from the square's metres to this area's."""
        for m in models:
            middle = m.middle()
            spot, ahead = self.out(*middle), self.out(middle[0] + 1000, middle[1])
            yield m.moved(*(spot - middle), math.degrees(math.atan2(ahead[1] - spot[1], ahead[0] - spot[0])))


def washed(picture, models):
    """The aerial photo without what the models of ships and bridges now show, which it would paint flat on the water. The
    gap is filled with the water round it. Returns the photo tiles that changed."""
    k, small, tiles = PX / TILE, 8, set()
    for ring in (r for m in models for r in m.wash):
        spots = (np.asarray(ring) * (1, -1) + (WIDTH / 2, HEIGHT / 2)) * k
        (x0, y0), (x1, y1) = np.maximum(spots.min(0).astype(int) - 160, 0), np.minimum(spots.max(0).astype(int) + 160, (COLS * PX, ROWS * PX))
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
        tiles |= {(r, c) for r in range(y0 // PX, (y1 - 1) // PX + 1) for c in range(x0 // PX, (x1 - 1) // PX + 1)}
    return tiles


def save_photos(dest, kinds, only=None):
    """The photo of every tile in the sizes the page asks for, and of the whole area. Or only some tiles' own."""
    picture = raster("photo")

    def tile(place):
        row, col = place
        if not kinds[place]:
            return
        image = Image.fromarray(picture[row * PX:(row + 1) * PX, col * PX:(col + 1) * PX])
        if kinds[place] == 2:
            image.save(dest / f"photo-{row:02}{col:02}.avif", quality=42, speed=4, max_threads=1)  # seen from close by
        image.resize((PX // 2, PX // 2), Image.Resampling.LANCZOS).save(dest / f"far-{row:02}{col:02}.avif", quality=42 if kinds[place] == 2 else 54, speed=4, max_threads=1)

    with ThreadPoolExecutor(20) as pool:
        list(pool.map(tile, only if only is not None else np.ndindex(ROWS, COLS)))
        if only is not None:
            return
        small = list(pool.map(lambda place: cv2.resize(np.array(picture[place[0] * PX:(place[0] + 1) * PX, place[1] * PX:(place[1] + 1) * PX]), (256, 256),
                                                        interpolation=cv2.INTER_AREA), np.ndindex(ROWS, COLS)))
    whole = np.concatenate([np.concatenate(small[row * COLS:(row + 1) * COLS], axis=1) for row in range(ROWS)])
    # What shows beyond the nearest tiles: 4 km squares of 1,024 px, and past those one photo of 14 m a pixel.
    for row, col in np.ndindex(math.ceil(ROWS / 4), COLS // 4):
        if kinds[row * 4:row * 4 + 4, col * 4:col * 4 + 4].any():
            part = whole[row * 1024:(row + 1) * 1024, col * 1024:(col + 1) * 1024]
            part = np.pad(part, ((0, 1024 - len(part)), (0, 0), (0, 0)), mode="edge")
            Image.fromarray(part).save(dest / f"mid-{row:02}{col:02}.avif", quality=54, speed=4)
    Image.fromarray(whole).resize((COLS * 72, ROWS * 72), Image.Resampling.LANCZOS).save(dest / "whole.webp", quality=80, method=6)
    Image.fromarray(whole).resize((COLS * 18, ROWS * 18), Image.Resampling.LANCZOS).save(dest / "whole-small.webp", quality=74, method=6)  # shows first


def build(area, cache, pictures=True):
    locate(area, cache / area)
    CACHE.mkdir(parents=True, exist_ok=True)
    dest = DEST / area
    dest.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(photos)
        for step in (terrain, lidar, surface, shores):
            step()
        first.result()
    offshore()
    kinds, models = assemble(dest, beam_landmarks.AREAS[area])
    changed = washed(raster("photo"), models)
    if not pictures:  # a new landmark asks for a sharp photo of its tile
        changed |= {place for place in np.ndindex(ROWS, COLS) if kinds[place] == 2 and not (dest / f"photo-{place[0]:02}{place[1]:02}.avif").exists()}
    save_photos(dest, kinds, None if pictures else changed)


def assemble(dest, landmarks):
    """Everything that stands on the surveyed ground, written to the area's files but for the photos. Returns the kind of each tile, and the
    models that landmarks(survey) made."""
    top, ground = raster("top"), raster("ground")
    city = settled(buildings(), ground)
    print(f"{len(city)} parts of buildings", flush=True)
    decks, lights = roads(top, ground)
    # The landmarks have models of their own. What the survey made of them goes, and simple blocks in
    # their shape stay for the simulator, unseen.
    models = list(landmarks(Survey(decks, city)))
    print(f"{len(models)} landmarks", flush=True)
    flip = lambda ring: np.asarray(ring) * (1, -1) + (WIDTH / 2, HEIGHT / 2)
    room = shapely.union_all([shapely.make_valid(shapely.Polygon(flip(r))) for m in models for r in m.clear])
    shapely.prepare(room)
    taken = lambda shape: shapely.intersects(room, shape) and shapely.intersection(room, shape).area > 0.4 * shape.area
    city = [part for part in city if not taken(part[0])]
    all_decks = decks  # traffic goes on using the surveyed ones
    decks = [(width, line) for width, line in decks if not shapely.intersects(room, shapely.LineString(line[:, :2]).interpolate(0.5, normalized=True))]
    blocks = [(shapely.Polygon(flip(ring)), z0, z1) for m in models for ring, z0, z1 in m.solids]
    city = settled(city, ground, blocks)  # a landmark may have taken what a neighbour stood on
    built, deck = raster("built", new=True), raster("deck", new=True)
    deck[:] = np.nan

    def draw(target, shape, paint):
        """Draw with OpenCV on the part of a raster round a shape: it cannot address the whole."""
        (x0, y0), (x1, y1) = np.maximum(np.floor(shape.min(0)).astype(int) - 20, 0), np.minimum(np.ceil(shape.max(0)).astype(int) + 20, (WIDTH, HEIGHT))
        if x1 > x0 and y1 > y0:
            window = np.array(target[y0:y1, x0:x1])
            paint(window, np.round(shape - (x0, y0)).astype(np.int32))
            target[y0:y1, x0:x1] = window

    for shape in [*shapely.get_parts(room), *(b[0] for b in blocks), *(c[0] for c in city)]:
        if shape.geom_type == "Polygon" and not shape.is_empty:
            draw(built, np.asarray(shape.exterior.coords), lambda window, ring: cv2.fillPoly(window, [ring], 1))
    for width, line in all_decks:
        draw(built, line[:, :2], lambda window, at, width=width: cv2.polylines(window, [at], False, 1, width + 6))
        for a, b in zip(line, line[1:]):
            draw(deck, np.array([a[:2], b[:2]]), lambda window, at, z=float(a[2] + b[2]) / 2, width=width: cv2.line(window, at[0].tolist(), at[1].tolist(), z, max(1, int(width) - 2)))
    surf = breakers()  # it is as pale as a boat
    afloat = [(hull, tall) for hull, tall in berths() if not taken(hull)]
    docked = shapely.STRtree([hull for hull, _ in afloat])
    afloat += [(hull, tall) for some in everywhere(boats) for hull, tall in some if not taken(hull) and not surf[int(hull.centroid.y) // 20, int(hull.centroid.x) // 20]
               and not len(docked.query(hull, predicate="intersects"))]
    hulls = []  # x, y, waterline, heading and length for build_beam_detail.py, whose boats take the place of plain blocks
    for hull, tall in afloat:
        if shapely.box(0, 0, WIDTH, HEIGHT).contains(hull):
            level = float(ground[int(hull.centroid.y), int(hull.centroid.x)])
            base = 0.0 if level < 1.5 else level  # at sea, or on a reservoir
            a, b, c, _, _ = np.asarray(hull.exterior.coords)
            along = max(a - b, b - c, key=lambda side: np.hypot(*side))
            long = np.hypot(*along)
            if hull.area < long * long / 4.6:  # a floating dock
                city.append((hull, base + 0.1, base + 0.7, True, 0))
                continue
            hulls.append((hull.centroid.x, hull.centroid.y, base, math.atan2(-along[1], along[0]), long))
            blocks.append((hull, base + 0.3, base + 0.3 + tall))
    np.save(CACHE / "afloat.npy", np.array(hulls))
    deck.flush()
    loops = streets(ground, deck, built)
    cars = parked_cars(top, ground, deck)
    print(f"{sum(1 for c in city if c[4])} pitched roofs, {len(afloat)} boats and docks, {len(cars)} cars", flush=True)
    built.flush()
    woods = np.concatenate(everywhere(trees, workers=6))
    woods = woods[~wired(woods)]
    print(f"{len(woods)} trees", flush=True)
    return write(dest, city, decks, lights, woods, cars, blocks, loops, models), models


def surroundings(cache):
    """The land round both areas in one coarse photo, with its water and heights 300 m apart."""
    dest, (width, height) = DEST / "around", AROUND
    dest.mkdir(parents=True, exist_ok=True)
    size, box = (width // 30, height // 30), (-width / 2, -height / 2, width / 2, height / 2)
    x, y = np.meshgrid(box[::2], box[1::2])
    lon, lat = convert(MAP, x, y, "EPSG:4326")
    east, north = convert(MAP, x, y, "EPSG:3857")
    files = [address for address, _ in naip_files([east.min(), north.min(), east.max(), north.max()], YEAR)]
    photo = np.zeros((3, *size[::-1]), np.uint8)
    with ThreadPoolExecutor(16) as pool:
        for part in pool.map(lambda address: warp(address, box, size, [1, 2, 3]), files):
            if part is not None:
                new = ~photo.any(axis=0) & part.any(axis=0)
                photo[:, new] = part[:, new]
    # NAIP stops at the border and out at sea. Sentinel-2 goes on, in the colours NAIP has where they overlap.
    query = {"collections": ["sentinel-2-l2a"], "bbox": [float(v) for v in (lon.min(), lat.min(), lon.max(), lat.max())], "limit": 100,
             "datetime": f"{YEAR}-06-01/{YEAR}-10-31", "query": {"eo:cloud_cover": {"lt": 2}}}
    found = requests.post(PLANETARY + "stac/v1/search", json=query, timeout=60).json()["features"]
    token = requests.get(PLANETARY + "sas/v1/token/sentinel-2-l2a", timeout=60).json()["token"]
    wide = np.zeros_like(photo)
    for item in sorted(found, key=lambda item: item["properties"]["eo:cloud_cover"]):
        if wide.any(axis=0).mean() > 0.999:
            break
        part = warp(f"{item['assets']['visual']['href']}?{token}", box, size, [1, 2, 3])
        if part is not None:
            new = ~wide.any(axis=0) & part.any(axis=0)
            wide[:, new] = part[:, new]
    dem = elevation(box, (width // 100, height // 100))
    land = cv2.resize(dem, size) > 1
    seen = photo.any(axis=0)
    both = seen & wide.any(axis=0) & land
    for channel, other in zip(photo, wide):
        toned = (other - other[both].mean()) * (channel[both].std() / other[both].std()) + channel[both].mean()
        channel[~seen] = np.clip(toned, 1, 255)[~seen]
    flat = ndimage.label(dem < 0.6)[0]  # what is level with the sea and joins its south-west corner
    sea = np.uint8(flat == flat[-1, 0])
    out = cv2.resize(far_out(sea, 100).astype(np.float32), size)[:, :, None]
    sea = cv2.resize(sea * 255, (width // 60, height // 60), interpolation=cv2.INTER_LINEAR)
    image = Image.fromarray(np.rint(SOFTER[np.moveaxis(photo, 0, 2)] * (1 - out) + SEA * out).astype(np.uint8))
    image.save(dest / "photo.webp", quality=78, method=6)
    image.resize((size[0] // 4, size[1] // 4), Image.Resampling.LANCZOS).save(dest / "photo-small.webp", quality=74, method=6)
    Image.fromarray(sea).save(dest / "water.png", optimize=True)
    np.rint(elevation((box[0] - 150, box[1] - 150, box[2] + 150, box[3] + 150), (width // 300 + 1, height // 300 + 1)) * 10).astype("<i2").tofile(dest / "height.i16")
    (dest / "site.json").write_text(json.dumps(dict(size=AROUND)) + "\n", encoding="utf-8", newline="\n")


def sums():
    """SHA256SUMS, by which an installed kestrel_tools checks what it downloads. It never asks for the files of Florida Sim and Hormuz Sim."""
    # Git may have given a checked-out .json the line ends of Windows.
    data = lambda path: path.read_bytes().replace(b"\r\n", b"\n") if path.suffix == ".json" else path.read_bytes()
    lines = [f"{hashlib.sha256(data(path)).hexdigest()}  {path.relative_to(DEST).as_posix()}" for path in sorted(DEST.glob("*/*")) if not path.parent.name.startswith(("florida", "hormuz"))]
    (DEST / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("areas", nargs="*", metavar="AREA", help=f"default: {', '.join(AREAS)} and around")
    parser.add_argument("--keep-pictures", action="store_true", help="rebuild everything but the photos")
    args = parser.parse_args()
    for name in args.areas or [*AREAS, "around"]:
        if name == "around":
            locate("san-diego", args.cache / "around")
            CACHE.mkdir(parents=True, exist_ok=True)
            surroundings(args.cache)
        else:
            build(name, args.cache, pictures=not args.keep_pictures)
    sums()
