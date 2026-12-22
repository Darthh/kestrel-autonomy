"""Rebuild KestrelBeam's 5 km x 5 km San Diego from public data.

Run python tools/build_beam_city.py DIRECTORY to cache the source data (about 1 GB) in DIRECTORY.
Requires numpy, scipy, opencv-python-headless, Pillow, pyshp, lerc, requests, pyarrow, shapely,
mapbox_earcut, laspy and lazrs. The dashboard build uses the checked-in result.
"""
import argparse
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

from build_survey_atlas import ELEVATION, NAIP, R, cached, mercator

DEST = Path(__file__).resolve().parents[1] / "dashboard/live/assets/beam/san-diego"
CENTER = (32.7089, -117.162)  # downtown, the bay, the whole Coronado Bridge and southern Balboa Park
SIZE = 5000                  # m on each side; the working rasters hold one pixel per metre
SAMPLES = 513                # terrain samples per side (about 10 m apart)
PHOTO, TILES = 8192, 4       # px of photo in all, saved as TILES x TILES images
LIDAR = "https://s3-us-west-2.amazonaws.com/usgs-lidar-public/CA_SanDiegoQL2_2014/"
OVERTURE = "overturemaps-us-west-2/release/2026-12-16.0/"

# The square measures SIZE metres on the WGS 84 ellipsoid.
_s = 1 - 6.6943799901413165e-3 * math.sin(math.radians(CENTER[0])) ** 2
DLAT = math.degrees(SIZE / 2 * _s ** 1.5 / (R * (1 - 6.6943799901413165e-3)))
DLON = math.degrees(SIZE / 2 * math.sqrt(_s) / (R * math.cos(math.radians(CENTER[0]))))
WEST, SOUTH = mercator(CENTER[1] - DLON, CENTER[0] - DLAT)
EAST, NORTH = mercator(CENTER[1] + DLON, CENTER[0] + DLAT)


def pixels(lonlat):
    """Longitude/latitude rows to metres east and south of the north-west corner."""
    x = R * np.radians(lonlat[:, 0])
    y = R * np.arcsinh(np.tan(np.radians(lonlat[:, 1])))
    return np.stack([(x - WEST) / (EAST - WEST), (NORTH - y) / (NORTH - SOUTH)], axis=1) * SIZE


def export(cache, name, service, size, box, **params):
    return cached(cache / name, service + "/exportImage",
                  dict(bbox=",".join(f"{v:.6f}" for v in box), bboxSR=3857, imageSR=3857, f="image",
                       size=f"{size},{size}", **params))


def photo(cache, bands, size, tiles, name):
    whole, px = np.zeros((size, size, 3), np.uint8), size // tiles
    for row in range(tiles):
        for col in range(tiles):
            w, n = WEST + (EAST - WEST) * col / tiles, NORTH - (NORTH - SOUTH) * row / tiles
            box = [w, n - (NORTH - SOUTH) / tiles, w + (EAST - WEST) / tiles, n]
            part = export(cache, f"beam-{name}-{row}{col}.jpg", NAIP, px, box, format="jpg",
                          compressionQuality=95, bandIds=bands)
            with Image.open(part) as im:
                whole[row * px:(row + 1) * px, col * px:(col + 1) * px] = np.asarray(im.convert("RGB"))
    return whole


def elevation(cache, size):
    part = export(cache, "beam-dem.lerc", ELEVATION, size, [WEST, SOUTH, EAST, NORTH], format="lerc",
                  pixelType="F32", lercVersion=2, compressionTolerance=0.02,
                  interpolation="RSP_BilinearInterpolation", renderingRule='{"rasterFunction":"None"}')
    error, dem, valid = lerc.decode(part.read_bytes())
    if error or dem.shape != (size, size) or (valid is not None and not valid.all()) or not np.isfinite(dem).all():
        raise ValueError("DEM does not cover the city")
    return dem


def surface(cache):
    """Highest lidar return in every square metre (NaN where there is none)."""
    saved = cache / "beam-lidar.npz"
    if saved.exists():
        with np.load(saved) as data:
            return data["top"]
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
    folder = cache / "beam-lidar"
    folder.mkdir(exist_ok=True)

    def fetch(key):
        path = folder / f"{key}.laz"
        if not path.exists():
            response = requests.get(f"{LIDAR}ept-data/{key}.laz", timeout=180)
            response.raise_for_status()
            path.write_bytes(response.content)
        return path

    top = np.full(SIZE * SIZE, -np.inf, np.float32)
    with ThreadPoolExecutor(12) as pool:
        for path in pool.map(fetch, nodes):
            points = laspy.read(path)
            col = np.floor((np.asarray(points.x) - WEST) / (EAST - WEST) * SIZE).astype(int)
            row = np.floor((NORTH - np.asarray(points.y)) / (NORTH - SOUTH) * SIZE).astype(int)
            z = np.asarray(points.z, np.float32)
            keep = ((col >= 0) & (col < SIZE) & (row >= 0) & (row < SIZE)
                    & ~np.isin(np.asarray(points.classification), (7, 18)))  # low and high noise
            cell = row[keep] * SIZE + col[keep]
            np.maximum.at(top, cell, z[keep])
    top[~np.isfinite(top)] = np.nan
    top = top.reshape(SIZE, SIZE)
    np.savez_compressed(saved, top=top)
    return top


def overture(cache, theme, kind, columns):
    saved = cache / f"beam-{kind}.parquet"
    if not saved.exists():
        source = pyarrow.dataset.dataset(
            f"{OVERTURE}theme={theme}/type={kind}/", format="parquet",
            filesystem=pyarrow.fs.S3FileSystem(anonymous=True, region="us-west-2"))
        near = ((pc.field("bbox", "xmin") < CENTER[1] + DLON) & (pc.field("bbox", "xmax") > CENTER[1] - DLON)
                & (pc.field("bbox", "ymin") < CENTER[0] + DLAT) & (pc.field("bbox", "ymax") > CENTER[0] - DLAT))
        pyarrow.parquet.write_table(source.to_table(columns=columns, filter=near), saved)
    rows = pyarrow.parquet.read_table(saved).to_pylist()
    for row in rows:
        row["shape"] = shapely.transform(shapely.from_wkb(row.pop("geometry")), pixels)
    return rows


def fill(shape, dtype=np.uint8, box=None):
    """A 1 m mask of one polygon in the box (x0, y0, x1, y1), holes left out."""
    x0, y0, x1, y1 = box or (0, 0, SIZE, SIZE)
    mask = np.zeros((y1 - y0, x1 - x0), dtype)
    for part in shapely.get_parts(shape):
        if part.geom_type == "Polygon":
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
        if area < 60:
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
    """Split a footprint where the lidar shows a tower standing on a lower podium."""
    values = height[mask > 0]
    if depth < 2 and values.size > 300:
        scale = 255 / max(1, values.max())
        cut, _ = cv2.threshold((np.clip(values, 0, None) * scale).astype(np.uint8), 0, 255, cv2.THRESH_OTSU)
        high = cv2.morphologyEx(((height * scale > cut) & (mask > 0)).astype(np.uint8), cv2.MORPH_OPEN,
                                np.ones((5, 5), np.uint8))
        lower = values[values * scale <= cut]
        if high.sum() > 80 and lower.size > 0.12 * values.size:
            floor = float(np.median(lower))
            if np.median(height[high > 0]) - floor > 5:
                yield shape, base, floor
                for tower in outline(high, origin):
                    x0, y0 = origin
                    inner = fill(tower, box=(x0, y0, x0 + mask.shape[1], y0 + mask.shape[0])) & mask
                    if inner.sum() > 40:
                        yield from tiers(tower, inner, height, origin, floor, depth + 1)
                return
    yield shape, base, float(np.percentile(values, 80))


def buildings(cache, height, ground, water):
    """(footprint, base, top, plain) for every building, in metres above NAVD 88."""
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
            window, floor = height[y0:y1, x0:x1], float(np.percentile(ground[y0:y1, x0:x1][mask > 0], 10))
            seen = float(np.percentile(window[mask > 0], 80))
            # Museum ships and pier sheds stand over mapped water. Like open roofs, they have no windows.
            plain = row["subtype"] == "outbuilding" or water[y0:y1, x0:x1][mask > 0].mean() > 0.5
            told = row["height"] or (row["num_floors"] or 0) * 3.4
            if seen > 2.2 and told < 1.4 * seen + 8:
                inner = cv2.erode(mask, np.ones((3, 3), np.uint8))
                for tier, base, top in tiers(shape, inner if inner.sum() > 20 else mask, window, (x0, y0), 0):
                    yield tier, floor + base, floor + max(top, base + 2.2), plain
                continue
            # Built after the 2014 lidar flight: use the mapped height and parts.
            newer += 1
            pieces = [(p["shape"], p["min_height"] or 0, p["height"] or (p["num_floors"] or 0) * 3.4)
                      for p in parts.get(row["id"], [])]
            for piece, base, top in [p for p in pieces if p[2] > p[1]] or [(shape, 0, told or 6)]:
                for poly in shapely.get_parts(shapely.intersection(shapely.make_valid(piece), city)):
                    if poly.geom_type == "Polygon" and poly.area > 6:
                        yield poly, floor + base, floor + top, plain
    print(f"{newer} buildings newer than the lidar use mapped heights")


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


def trees(height, built, water, infrared):
    """x, y, height and crown radius of every canopy peak over ground that is still green."""
    nir, red = infrared[:, :, 0].astype(float), infrared[:, :, 1].astype(float)
    green = ndimage.uniform_filter((nir - red) / np.maximum(nir + red, 1), 3) > 0.02
    canopy = np.where(green & (built == 0) & (water == 0) & (height < 45), height, 0)
    canopy = ndimage.median_filter(canopy, 3)
    smooth = ndimage.gaussian_filter(canopy, 1.1)
    peak = (smooth == ndimage.maximum_filter(smooth, 7)) & (canopy > 3)
    y, x = np.nonzero(peak)
    radius = ndimage.distance_transform_edt(canopy > 0.4 * ndimage.maximum_filter(canopy, 7))[y, x]
    tall = ndimage.maximum_filter(canopy, 3)[y, x]
    return np.column_stack([x + 0.5, y + 0.5, tall, np.clip(1.25 * radius, 1.3, 7)])


def pack(city, decks, lights, woods):
    """Everything in 16-bit words: positions in 1/65535 of the square, heights in decimetres."""
    prisms, rings, points, triangles = [], [], [], []
    spot = lambda xy: np.clip(np.rint(np.asarray(xy) / SIZE * 65535), 0, 65535).astype(np.uint16)
    deci = lambda z: np.rint(np.asarray(z) * 10).astype(np.int16).view(np.uint16)
    for shape, base, top, plain in city:
        loops = [np.asarray(ring.coords)[:-1] for ring in (shapely.geometry.polygon.orient(shape).exterior,
                                                         *shapely.geometry.polygon.orient(shape).interiors)]
        flat = np.concatenate(loops)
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
        "decks": np.array([[len(line), width] for width, line in decks]),
        "deckPoints": np.concatenate([np.column_stack([spot(d[:, :2]), deci(d[:, 2])]) for _, d in decks]),
    }
    data = np.concatenate([s.astype("<u2").ravel() for s in sections.values()])
    return data, {name: len(s) for name, s in sections.items()}


def build(cache):
    DEST.mkdir(parents=True, exist_ok=True)
    picture = photo(cache, "0,1,2", PHOTO, TILES, "photo")
    infrared = cv2.resize(photo(cache, "3,0,1", 4096, 2, "infrared"), (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
    dem = elevation(cache, 2500)
    ground = cv2.resize(dem, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
    top = surface(cache)
    # Dark roofs return no pulse now and then: borrow the nearest neighbour. The public lidar also
    # leaves out whole tiles on the waterfront, which stay NaN.
    gap, near = ndimage.distance_transform_edt(np.isnan(top), return_indices=True)
    top = np.where(gap <= 5, top[tuple(near)], np.nan)
    height = np.nan_to_num(top - ground)

    water = np.zeros((SIZE, SIZE), np.uint8)
    for row in overture(cache, "base", "water", None):
        if row["subtype"] != "human_made" and row["shape"].area > 400:
            water |= fill(shapely.intersection(shapely.make_valid(row["shape"]), shapely.box(-9, -9, SIZE + 9, SIZE + 9)))
    city = list(buildings(cache, height, ground, water))
    decks, lights = roads(cache, top, ground)
    built = np.zeros((SIZE, SIZE), np.uint8)
    for shape, *_ in city:
        cv2.fillPoly(built, [np.round(np.asarray(shape.exterior.coords)).astype(np.int32)], 1)
    for width, line in decks:
        cv2.polylines(built, [np.round(line[:, :2]).astype(np.int32)], False, 1, width + 6)
    woods = trees(height, cv2.dilate(built, np.ones((3, 3), np.uint8)), water, infrared)

    data, counts = pack(city, decks, lights, woods)
    data.tofile(DEST / "city.bin")
    dem = cv2.resize(dem, (SAMPLES, SAMPLES), interpolation=cv2.INTER_AREA)
    np.rint(dem * 10).astype("<i2").tofile(DEST / "height.i16")
    Image.fromarray(cv2.resize(water * 255, (2048, 2048), interpolation=cv2.INTER_AREA)).save(
        DEST / "water.png", optimize=True)
    px = PHOTO // TILES
    for row in range(TILES):
        for col in range(TILES):
            Image.fromarray(picture[row * px:(row + 1) * px, col * px:(col + 1) * px]).save(
                DEST / f"photo-{row}{col}.webp", quality=84, method=6)
    meta = dict(base=CENTER, bounds3857=[WEST, SOUTH, EAST, NORTH], samples=SAMPLES,
                minM=round(float(dem.min())), maxM=round(float(dem.max())), counts=counts)
    (DEST / "site.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    build(args.cache)
