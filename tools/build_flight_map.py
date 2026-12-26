"""Rebuild the Ukraine Sim map: 40 x 40 km from Kramatorsk in the north-west to Bakhmut, Ukraine, from public data.

Run python tools/build_flight_map.py DIRECTORY to cache the source data (about 1.4 GB) in DIRECTORY.
Requires numpy, scipy, opencv-python-headless, Pillow, requests, rasterio, shapely, pyarrow and mapbox_earcut.
The dashboard build uses the checked-in result. assets/plains/README.md says what is measured and what is made up.
"""
import argparse
import gzip
import math
from pathlib import Path

import cv2
import mapbox_earcut
import numpy as np
import pyarrow.compute as pc
import pyarrow.dataset
import pyarrow.fs
import pyarrow.parquet
import rasterio as rio
import requests
import shapely
import shapely.ops
from PIL import Image
from rasterio.features import shapes
from rasterio.merge import merge
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform, transform_bounds
from scipy import ndimage

OUT = Path(__file__).resolve().parents[1] / "dashboard/live/assets/plains"
WIDTH, CHUNK, CELL = 40000, 1000, 10  # m: the square, one block of buildings and streets, one cell of land cover
TILES = 20  # the map is cut into this many files a side, which the page loads round the camera
WEST, NORTH = 388920, 5407400  # UTM 37N. Myru Square in Kramatorsk is 7 km from the western edge and 8 km from the northern.
CELLS = 1280  # terrain cells per side, 31.25 m each
COARSE = 8  # the overview has the height of every eighth of them
CITY = 8000  # city.bin holds positions in 1/65535 of this many metres (beam-model.ts)
DEM = "Copernicus_DSM_COG_10_N48_00_E0{0}_00_DEM"
# m: rivers and streams that are mapped as a line only. Where they are wider, the land cover shows it.
WATERWAYS = {"river": 7, "canal": 6, "stream": 1.8, "drain": 1.5, "ditch": 1.5}
SCENES = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/37/U/{0}/2021/7/S2B_37U{0}_20210727_0_L2A/{1}.tif"
COVER = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N48E036_Map.tif"
OVERTURE = "overturemaps-us-west-2/release/2026-12-16.0/"


def source(cache, url, name=None):
    target = cache / (name or url.split("/")[-1])
    if not target.exists():
        with requests.get(url, stream=True, timeout=180) as response:
            response.raise_for_status()
            partial = target.with_suffix(".part")
            with partial.open("wb") as f:
                for block in response.iter_content(1024 * 1024):
                    f.write(block)
            partial.replace(target)
    return rio.open(target)


def overture(cache, theme, kind):
    """Rows of one Overture layer, with shapes in metres east and south of the north-west corner."""
    saved = cache / f"{kind}-{WEST}-{NORTH}-{WIDTH}.parquet"
    west, south, east, north = transform_bounds("EPSG:32637", "EPSG:4326", WEST, NORTH - WIDTH, WEST + WIDTH, NORTH)
    near = ((pc.field("bbox", "xmin") < east) & (pc.field("bbox", "xmax") > west)
            & (pc.field("bbox", "ymin") < north) & (pc.field("bbox", "ymax") > south))
    if not saved.exists():
        data = pyarrow.dataset.dataset(f"{OVERTURE}theme={theme}/type={kind}/", format="parquet",
                                       filesystem=pyarrow.fs.S3FileSystem(anonymous=True, region="us-west-2"))
        pyarrow.parquet.write_table(data.to_table(filter=near), saved)

    def local(lonlat):
        x, y = transform("EPSG:4326", "EPSG:32637", lonlat[:, 0], lonlat[:, 1])
        return np.column_stack([np.asarray(x) - WEST, NORTH - np.asarray(y)])

    table = pyarrow.parquet.read_table(saved, filters=near)
    shapes = shapely.transform(shapely.from_wkb(table["geometry"].to_numpy(zero_copy_only=False)), local)
    rows = table.drop_columns(["geometry", "bbox"]).to_pylist()
    for row, shape in zip(rows, shapes):
        row["shape"] = shape
    return rows


def imagery(cache):
    """Red, green, blue and the vegetation index of every 10 m cell, on one cloudless day before the war."""
    box = (WEST, NORTH - WIDTH, WEST + WIDTH, NORTH)
    bands = []
    for band in ("TCI", "B08"):
        scenes = [source(cache, SCENES.format(t, band), f"S2B_37U{t}_20210727_0_{band}.tif") for t in ("CP", "DP", "CQ", "DQ")]
        bands.append(merge(scenes, bounds=box, nodata=0)[0])
    rgb, infrared = np.moveaxis(bands[0], 0, 2), bands[1][0].astype(np.float32)
    if not rgb.any(axis=2).all():
        raise ValueError("Incomplete satellite coverage")
    red = rgb[:, :, 0] / 255 * 3558  # the true-colour image tops out at this reflectance
    return rgb, (infrared - red) / np.maximum(infrared + red, 1)


def sharpen(rgb):
    """The photo at 2.5 m a pixel. Field edges and tree lines, which are sharp on the ground, get sharp edges again."""
    big = cv2.resize(rgb, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC).astype(np.float32)
    for _ in range(14):  # a shock filter: every pixel moves away from the edge it lies beside
        smooth = cv2.GaussianBlur(big, (0, 0), 2.2)
        grey = smooth @ np.array([0.3, 0.6, 0.1], np.float32)
        side = np.tanh(cv2.Laplacian(grey, cv2.CV_32F, ksize=3) / 1.2)[:, :, None]
        kernel = np.ones((3, 3), np.uint8)
        big += 0.32 * np.where(side > 0, (cv2.erode(big, kernel) - big) * side, (big - cv2.dilate(big, kernel)) * side)
    return np.clip(big, 0, 255).astype(np.uint8)


def grid(cache, urls, count, vertices):
    """Height samples include both edges of the square. Land classes refer to the middles of their cells."""
    step = WIDTH / (count - int(vertices))
    pad = step / 2 if vertices else 0
    data = np.zeros((count, count), dtype=np.float32 if vertices else np.uint8)
    sheets = [source(cache, url) for url in urls]
    box = transform_bounds("EPSG:32637", sheets[0].crs, WEST - 200, NORTH - WIDTH - 200, WEST + WIDTH + 200, NORTH + 200)
    values, place = merge(sheets, bounds=box)
    reproject(values[0], data, src_crs=sheets[0].crs, src_transform=place, dst_crs="EPSG:32637",
              dst_transform=from_origin(WEST - pad, NORTH + pad, step, step),
              resampling=Resampling.bilinear if vertices else Resampling.nearest)
    if not np.all(data > 0):
        raise ValueError(f"Incomplete coverage from {urls}")
    return data


def height_at(z, xy):
    """Ground under points, on the triangles that the page draws (Plains.ground)."""
    q = np.clip(np.asarray(xy, float) / (WIDTH / CELLS), 0, CELLS - 1e-6)
    (i, j), (u, v) = q.astype(int).T, (q % 1).T
    a, b, c, d = z[j, i], z[j, i + 1], z[j + 1, i], z[j + 1, i + 1]
    return np.where(u + v < 1, a + u * (b - a) + v * (c - a), d + (1 - v) * (b - d) + (1 - u) * (c - d))


def parts(shape, kind="Polygon"):
    return [p for p in shapely.get_parts(shapely.make_valid(shape) if kind == "Polygon" else shape) if p.geom_type == kind and not p.is_empty]


LOW = {"garage", "garages", "shed", "service", "roof", "farm_auxiliary", "shelter", "static_caravan", "greenhouse", "kiosk", "hut", "toilets"}
HALLS = {"industrial", "warehouse", "manufacture", "hangar", "barn", "cowshed", "sty", "stable", "train_station"}
CIVIC = {"school": 3, "kindergarten": 2, "hospital": 4, "university": 4, "college": 3, "office": 3, "public": 2, "commercial": 2, "retail": 1, "supermarket": 1, "hotel": 4, "civic": 2}


def buildings(cache, z, excess):
    """(outline, base, top, plain, rise) of every building. A plain one has no flats or rooms: a shed, a garage, a hall.

    Outlines are mapped, and so are the storeys of most blocks of flats. Other heights are estimates, from the
    mapped blocks nearby, from what the building is, and for large halls from the elevation model."""
    found = []
    for row in overture(cache, "buildings", "building"):
        if row["is_underground"]:
            continue
        for shape in parts(row["shape"]):
            shape = shapely.simplify(shape, 0.3)
            x0, y0, x1, y1 = shape.bounds
            if shape.geom_type == "Polygon" and shape.area > 9 and min(x0, y0) > 2 and max(x1, y1) < WIDTH - 2:
                found.append((row, shape))
    middle = shapely.get_coordinates(shapely.centroid([s for _, s in found]))
    floors = np.array([row["num_floors"] or 0 for row, _ in found])
    known = np.flatnonzero(floors >= 4)
    near = shapely.STRtree(shapely.points(middle[known]))
    bulk = ndimage.map_coordinates(excess, (middle / (WIDTH / CELLS)).T[::-1], order=1)
    city = []
    for k, (row, shape) in enumerate(found):
        kind, area = row["class"], shape.area
        spot, size, angle = cv2.minAreaRect(np.asarray(shape.exterior.coords, np.float32))
        long, short = max(size), max(0.1, min(size))
        rng = np.random.default_rng([int(v) for v in middle[k]])
        neighbours = floors[known[near.query(shapely.Point(middle[k]), predicate="dwithin", distance=220)]]
        slab = area > 330 and 9 < short < 19 and long > 26 and kind not in LOW | HALLS | set(CIVIC)
        plain = kind in LOW or kind in HALLS or area < 26
        if row["height"]:
            tall = row["height"]
        elif floors[k]:
            tall = floors[k] * 3 + (1.2 if floors[k] > 3 else 0.4)
        elif kind in HALLS or (area > 900 and not slab and kind not in CIVIC):
            tall, plain = float(np.clip(5.5 + 1.4 * bulk[k], 5.5, 22)), True
        elif kind in LOW or area < 26:
            tall = rng.uniform(2.3, 2.9)
        elif kind in ("apartments", "dormitory") or (slab and len(neighbours) > 2):
            tall = (float(np.median(neighbours)) if len(neighbours) else 2) * 3 + 1
        elif kind in CIVIC:
            tall = CIVIC[kind] * 3.4 + 0.6
        else:
            tall = rng.uniform(2.9, 3.5) if area < 300 else rng.uniform(3.6, 5)
        rise = 0
        if not plain and tall < 10.5 and area < 800 and 4 < short < 17:
            # Hipped roofs need a rectangle. Keep the area of houses with a porch or a wing.
            shrink = math.sqrt(area / (long * short))
            shape = shapely.Polygon(cv2.boxPoints((spot, (size[0] * shrink, size[1] * shrink), angle)).astype(float))
            rise = min(4.2, rng.uniform(0.24, 0.34) * short * shrink)
        ground = height_at(z, np.vstack([np.asarray(shape.exterior.coords), middle[k:k + 1]]))
        city.append((shape, float(ground.min()) - 0.4, float(np.median(ground)) + tall, plain, rise))
    return city


# What ground.bin holds, drawn in this order (GROUND in pilot-ground.ts has the same table): m wide, or 0 for an area.
WATER, YARD, PLAZA, PITCH, SAND, TRACK, PARKING, PATH, FIELD_TRACK, FOOTWAY, DIRT_STREET, SERVICE, STREET, ROAD, AVENUE, HIGHWAY, RAIL = range(17)
WIDE = {PATH: 1.2, FIELD_TRACK: 2.8, FOOTWAY: 2, DIRT_STREET: 4.4, SERVICE: 3.8, STREET: 5.6, ROAD: 7, AVENUE: 9, HIGHWAY: 12, RAIL: 3.6}
AREAS = {"plaza": PLAZA, "pedestrian": PLAZA, "pitch": PITCH, "playground": SAND, "beach": SAND, "track": TRACK, "garages": YARD, "railway": YARD, "farmyard": YARD}
LINES = {"track": FIELD_TRACK, "path": PATH, "bridleway": PATH, "footway": FOOTWAY, "steps": FOOTWAY, "pedestrian": FOOTWAY, "cycleway": FOOTWAY,
         "service": SERVICE, "residential": STREET, "living_street": STREET, "unclassified": ROAD, "tertiary": ROAD, "secondary": AVENUE, "primary": HIGHWAY, "trunk": HIGHWAY}
UNPAVED = {"unpaved", "gravel", "dirt"}


def ground_shapes(cache, cover):
    """(kind, shape) of everything flat, and the raised decks of the bridges as (width, line)."""
    square, flat, decks = shapely.box(0, 0, WIDTH, WIDTH), [], []

    def add(kind, shape):
        flat.extend((kind, p) for p in parts(shapely.intersection(shape, square), "LineString" if kind in WIDE else "Polygon"))

    for row in overture(cache, "base", "water"):
        width = WATERWAYS.get(row["class"])
        if row["shape"].geom_type.endswith("Polygon"):
            add(WATER, shapely.make_valid(row["shape"]))
        elif width and row["shape"].geom_type.endswith("LineString"):
            add(WATER, row["shape"].buffer(width / 2, quad_segs=2))
    # Rivers and lakes as wide as the land cover has them. What touches no mapped water is a dark roof or a shadow.
    mapped = shapely.union_all([s for k, s in flat if k == WATER])
    wet = ndimage.gaussian_filter(np.kron((cover == 80).astype(np.float32), np.ones((4, 4), np.float32)), 2.5) > 0.5
    for outline, _ in shapes(wet.astype(np.uint8), wet, transform=from_origin(0, 0, CELL / 4, -CELL / 4)):
        shape = shapely.simplify(shapely.geometry.shape(outline), 2.5)
        if shape.intersects(mapped):
            add(WATER, shape)
    for layer, field in (("land_use", "class"), ("infrastructure", "class"), ("land", "class")):
        for row in overture(cache, "base", layer):
            kind = PARKING if row[field] == "parking" else AREAS.get(row[field])
            if kind is not None and row["shape"].geom_type.endswith("Polygon"):
                add(kind, shapely.make_valid(row["shape"]))
    for row in overture(cache, "transportation", "segment"):
        kind = RAIL if row["subtype"] == "rail" else LINES.get(row["class"])
        flags = (row["road_flags"] or []) + (row["rail_flags"] or [])
        if kind is None or row["shape"].length < 1 or any("is_tunnel" in f["values"] for f in flags):
            continue
        if any(s["value"] in UNPAVED for s in row["road_surface"] or []):
            kind = {STREET: DIRT_STREET, ROAD: DIRT_STREET, SERVICE: DIRT_STREET, FOOTWAY: PATH}.get(kind, kind)
        add(kind, row["shape"])
        for flag in flags:
            if "is_bridge" in flag["values"] and WIDE[kind] > 3:
                deck = shapely.ops.substring(row["shape"], *(flag["between"] or [0, 1]), normalized=True)
                if deck.length > 6 and square.buffer(-20).contains(deck):
                    decks.append((round(WIDE[kind]) + 1, deck))
    # The page fills all areas of a kind at once, and those that overlap would cancel out.
    lines, areas = [f for f in flat if f[0] in WIDE], {kind for kind, _ in flat} - set(WIDE)
    merged = [(kind, p) for kind in areas for p in parts(shapely.union_all([s for k, s in flat if k == kind]))]
    return sorted(merged + lines, key=lambda f: f[0]), decks


def fences(cache, flat, city, z):
    """Mapped fences, and made-up ones along the streets that have cottages, with a gap for every gate."""
    lines = [(p, 2.0) for row in overture(cache, "base", "infrastructure") if row["class"] in ("fence", "wall")
             for p in parts(row["shape"], "LineString")]
    roads = shapely.STRtree([s.buffer(WIDE[k] / 2 + 0.6) for k, s in flat if k in WIDE])
    solid = shapely.STRtree([c[0] for c in city])
    homes = shapely.STRtree([c[0] for c in city if c[4]])
    rng = np.random.default_rng(5)
    for kind, street in flat:
        if kind not in (STREET, DIRT_STREET):
            continue
        for side in (-1, 1):
            verge = shapely.offset_curve(street, side * 5.2)
            for line in parts(verge, "LineString"):
                at = rng.uniform(1, 6)
                while at < line.length - 5:
                    end = min(line.length, at + rng.uniform(9, 19))
                    lines.append((shapely.ops.substring(line, at, end), rng.uniform(1.4, 2.0)))
                    at = end + rng.uniform(1.2, 4)
    made_up, out = len(lines), []
    for k, (line, tall) in enumerate(lines):
        mapped = tall == 2.0
        points = shapely.get_coordinates(shapely.segmentize(shapely.simplify(line, 0.3), 24))
        for a, b in zip(points, points[1:]):
            length = math.hypot(*(b - a))
            piece = shapely.LineString([a, b])
            if length < 1.5 or not ((np.minimum(a, b) > 3) & (np.maximum(a, b) < WIDTH - 3)).all():
                continue
            if not mapped and (len(roads.query(piece, predicate="intersects")) or len(solid.query(piece, predicate="dwithin", distance=0.8))
                               or not len(homes.query(piece, predicate="dwithin", distance=24))):
                continue
            across = np.array([a[1] - b[1], b[0] - a[0]]) / length * 0.13
            ground = height_at(z, [a, b])
            out.append((shapely.Polygon([a + across, b + across, b - across, a - across]), float(ground.min()) - 0.3, float(ground.max()) + tall, True, 0))
    print(f"{len(out)} stretches of fence from {made_up} lines")
    return out


def scatter(i, j):
    """seed() in pilot-model.ts, for whole arrays."""
    i, j = np.asarray(i, np.uint32), np.asarray(j, np.uint32)
    a = i * np.uint32(1597334677) ^ j * np.uint32(3812015801)
    a = (a ^ (a >> np.uint32(16))) * np.uint32(0x7FEB352D)
    a = (a ^ (a >> np.uint32(15))) * np.uint32(0x846CA68B)
    return a ^ (a >> np.uint32(16))


def plant(cover, green, flat, decks, city):
    """The land cover with trees only where they can stand. Cells that had one in a street or a house become 11, and
    green cells between houses 12, a garden tree. 60 is bare ground, such as a paved yard."""
    n = WIDTH // CELL
    j, i = np.mgrid[0:n, 0:n]
    bits = scatter(i, j)
    x = (i * CELL + 2 + 6 * ((bits >> 8) & 255) / 255).astype(np.int32)
    y = (j * CELL + 2 + 6 * ((bits >> 16) & 255) / 255).astype(np.int32)
    clear, chance = np.zeros((n, n), bool), (bits & 255) / 256
    half = WIDTH // 2
    for top, left in ((0, 0), (0, half), (half, 0), (half, half)):  # a quarter at a time, which takes a quarter of the memory
        solid = np.zeros((half, half), np.uint8)  # 1 m cells
        ring = lambda r: np.round(np.asarray(r.coords)).astype(np.int32) - (left, top)
        for kind, shape in flat:
            if kind in WIDE:
                cv2.polylines(solid, [ring(shape)], False, 1, math.ceil(WIDE[kind] + 3))
            elif kind != YARD:
                cv2.fillPoly(solid, [ring(shape.exterior), *(ring(r) for r in shape.interiors)], 1)
        for width, line in decks:
            cv2.polylines(solid, [ring(line)], False, 1, width + 4)
        for shape, *_ in city:
            cv2.polylines(solid, [ring(shape.exterior)], True, 1, 4)
            cv2.fillPoly(solid, [ring(shape.exterior)], 1)
        part = np.s_[top // CELL:(top + half) // CELL, left // CELL:(left + half) // CELL]
        clear[part] = solid[y[part] - top, x[part] - left] == 0
    wet = np.zeros((WIDTH // 2, WIDTH // 2), np.uint8)
    for kind, shape in flat:
        if kind == WATER:
            cv2.fillPoly(wet, [np.round(np.asarray(r.coords) / 2).astype(np.int32) for r in (shape.exterior, *shape.interiors)], 1)
    out = np.where(cover == 80, 30, cover).astype(np.uint8)  # only what the page paints as water is water
    out[cv2.resize(wet.astype(np.float32), (n, n), interpolation=cv2.INTER_AREA) > 0.5] = 80
    # Seen from space, the gardens round cottages pass for woodland. They have beds, lawns and fewer, smaller trees.
    gardens = np.zeros((n, n), np.uint8)
    for shape, _, _, _, rise in city:
        if rise:
            gardens[int(shape.centroid.y // CELL), int(shape.centroid.x // CELL)] = 1
    gardens = cv2.dilate(gardens, np.ones((5, 5), np.uint8)) > 0
    out[gardens & np.isin(out, (10, 30))] = 50
    town = out == 50
    out[town & (green < 0.3)] = 60
    out[town & clear & (chance < np.clip((green - 0.36) * 1.9, 0, 0.75) * np.where(gardens, 0.5, 1))] = 12
    out[~clear & np.isin(out, (10, 30))] = 11
    return out


def pack(city, decks, z):
    """The buildings of every tile: an index of its blocks, then the sections of each (beam-model.ts) one after another."""
    blocks = {}
    for part in city:
        x, y = shapely.get_coordinates(shapely.centroid(part[0]))[0] // CHUNK
        blocks.setdefault((int(y), int(x)), ([], []))[0].append(part)
    for width, line in decks:
        x, y = shapely.get_coordinates(line.interpolate(0.5, normalized=True))[0] // CHUNK
        blocks.setdefault((int(y), int(x)), ([], []))[1].append((width, line))
    files = {(row, col): ([], []) for row in range(TILES) for col in range(TILES)}
    deci = lambda v: np.rint(np.asarray(v) * 10).astype(np.int16).view(np.uint16)
    for (row, col), (solids, bridges) in sorted(blocks.items()):
        spot = lambda xy: np.rint((np.asarray(xy) - (np.array([col, row]) + 0.5) * CHUNK + CITY / 2) / CITY * 65535).astype(np.uint16)
        prisms, rings, points, triangles, lines, line_points = [], [], [], [], [], []
        for shape, base, top, plain, rise in solids:
            shape = shapely.geometry.polygon.orient(shape)
            loops = [np.asarray(r.coords)[:-1] for r in (shape.exterior, *shape.interiors)]
            flat = np.concatenate(loops)
            mesh = [] if rise else mapbox_earcut.triangulate_float64(flat, np.cumsum([len(r) for r in loops]).astype(np.uint32))
            if not rise and not len(mesh):
                continue
            prisms.append([len(loops) | int(plain) << 15 | min(127, round(rise * 10)) << 8, len(mesh) // 3, *deci([base, top])])
            rings.extend(len(r) for r in loops)
            points.append(spot(flat))
            triangles.append(np.asarray(mesh, np.uint16))
        for width, line in bridges:
            at = shapely.get_coordinates(shapely.line_interpolate_point(line, np.linspace(0, 1, max(2, round(line.length / 8) + 1)), normalized=True))
            ground = height_at(z, at)
            # No survey gives the deck, so run it level from bank to bank.
            deck = np.maximum(np.linspace(ground[0], ground[-1], len(at)), ground) + 0.7
            lines.append([len(at), width])
            line_points.append(np.column_stack([spot(at), deci(deck)]))
        sections = [prisms, rings, points, triangles, [], [], [], lines, line_points]
        flat = [np.concatenate([np.asarray(s, np.uint16).ravel() for s in part]) if len(part) and k in (2, 3, 8)
                else np.asarray(part, np.uint16).ravel() for k, part in enumerate(sections)]
        counts = [len(s) // words for s, words in zip(flat, (4, 1, 2, 3, 4, 3, 4, 2, 3))]
        assert max(counts) < 65536
        index, data = files[row * TILES * CHUNK // WIDTH, col * TILES * CHUNK // WIDTH]
        index.append([col, row, *counts])
        data.extend(flat)
    return {tile: np.concatenate([[len(index)], np.ravel(index), *data]).astype("<u2") for tile, (index, data) in files.items()}


def pack_ground(flat):
    """For every tile [blocks, then for each its column, row and words], then every block's shapes: kind, rings, points in each, x, y."""
    blocks = {}
    for kind, shape in flat:
        x0, y0, x1, y1 = (int(v // CHUNK) for v in shape.bounds)
        for row in range(max(0, y0), min(WIDTH // CHUNK - 1, y1) + 1):
            for col in range(max(0, x0), min(WIDTH // CHUNK - 1, x1) + 1):
                box = (col * CHUNK - 1, row * CHUNK - 1, (col + 1) * CHUNK + 1, (row + 1) * CHUNK + 1)
                for part in parts(shapely.clip_by_rect(shape, *box), "LineString" if kind in WIDE else "Polygon"):
                    part = shapely.simplify(part, 0.25)
                    loops = [shapely.get_coordinates(r) for r in ((part.exterior, *part.interiors) if part.geom_type == "Polygon" else (part,))]
                    middle = (np.array([col, row]) + 0.5) * CHUNK
                    xy = np.rint((np.concatenate(loops) - middle + CITY / 2) / CITY * 65535)
                    blocks.setdefault((row, col), []).append(np.concatenate([[kind, len(loops)], [len(r) for r in loops], xy.ravel()]))
    files = {(row, col): ([], []) for row in range(TILES) for col in range(TILES)}
    for (row, col), shapes in sorted(blocks.items()):
        index, data = files[row * TILES * CHUNK // WIDTH, col * TILES * CHUNK // WIDTH]
        index.append([col, row, sum(len(s) for s in shapes)])
        assert index[-1][2] < 65536
        data.extend(shapes)
    return {tile: np.concatenate([[len(index)], np.ravel(index), *data]).astype("<u2") for tile, (index, data) in files.items()}


def rooftops(cache, city):
    """Print the settlements with the flat roof nearest to each, for the table of places in pilot-model.ts."""
    flat = [(c[0], c[2] - c[1]) for c in city if not c[4] and c[0].area > 90]
    circles = [shapely.maximum_inscribed_circle(s, tolerance=0.5) for s, _ in flat]
    good = [k for k, c in enumerate(circles) if c.length > 4.5]
    tree = shapely.STRtree([shapely.Point(circles[k].coords[0]) for k in good])
    for row in overture(cache, "divisions", "division"):
        if row["names"] and max(abs(c - WIDTH / 2) for c in row["shape"].coords[0]) < WIDTH / 2:
            k = good[tree.nearest(row["shape"])]
            x, y = circles[k].coords[0]
            east, south = row["shape"].coords[0]
            name = dict(row["names"]["common"] or []).get("en")
            print([row["wikidata"], name, row["names"]["primary"], row["class"] or row["subtype"], round(east - WIDTH / 2), round(WIDTH / 2 - south)],
                  "roof", [round(x - WIDTH / 2, 1), round(WIDTH / 2 - y, 1)], f"{circles[k].length:.0f} m clear, {flat[k][1]:.0f} m up")


def build(cache):
    cache.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rgb, green = imagery(cache)
    side, margin = len(rgb) // TILES, 40  # 10 m pixels. The filter in sharpen() reaches less than the margin.
    wide, whole = np.pad(rgb, ((margin, margin), (margin, margin), (0, 0)), "edge"), Image.new("RGB", (100 * TILES, 100 * TILES))
    for row in range(TILES):
        for col in range(TILES):
            sharp = sharpen(wide[row * side:(row + 1) * side + 2 * margin, col * side:(col + 1) * side + 2 * margin])
            photo = Image.fromarray(sharp[4 * margin:-4 * margin, 4 * margin:-4 * margin])
            photo.save(OUT / f"photo-{row:02}{col:02}.webp", quality=82, method=6)
            whole.paste(photo.reduce(8), (100 * col, 100 * row))
    whole.save(OUT / "fields-preview.webp", quality=78, method=6)  # shows first
    dems = [DEM.format(east) for east in (37, 38)]
    surface = grid(cache, [f"https://copernicus-dem-30m.s3.amazonaws.com/{dem}/{dem}.tif" for dem in dems], CELLS + 1, True)
    cover = grid(cache, [COVER], WIDTH // CELL, False)
    # The elevation model rides over roofs and tree crowns. Under those, take the ground around them.
    low = ndimage.gaussian_filter(ndimage.grey_opening(surface, size=(7, 7)), 1)
    raised = cv2.resize(np.isin(cover, (10, 50, 60)).astype(np.float32), (CELLS + 1, CELLS + 1), interpolation=cv2.INTER_AREA)
    z = surface + (low - surface) * np.clip(1.6 * ndimage.gaussian_filter(raised, 1), 0, 1)
    z = np.rint(z * 10) / 10
    flat, decks = ground_shapes(cache, cover)
    city = buildings(cache, z, surface - low)
    print(f"{len(city)} buildings, {sum(1 for c in city if c[4])} with hipped roofs, {len(decks)} bridges, {len(flat)} streets, paths and areas")
    rooftops(cache, city)
    cover = plant(cover, green, flat, decks, city)
    everything = city + fences(cache, flat, city, z)
    deci, solids, streets = np.rint(z * 10).astype("<i2"), pack(everything, decks, z), pack_ground(flat)
    save = lambda name, data: (OUT / (name + ".bin")).write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
    # The page starts with the overview. A tile then brings its own heights, with those of its edges, and land cover.
    size = save("overview", deci[::COARSE, ::COARSE].tobytes())
    step, cells = CELLS // TILES, WIDTH // CELL // TILES
    for row, col in solids:
        heights = deci[row * step:(row + 1) * step + 1, col * step:(col + 1) * step + 1]
        land = cover[row * cells:(row + 1) * cells, col * cells:(col + 1) * cells]
        size += save(f"tile-{row:02}{col:02}", heights.tobytes() + land.tobytes() + solids[row, col].tobytes() + streets[row, col].tobytes())
    print(f"heights, land cover, buildings and streets: {size // 1024} KB")
    print(f"{WIDTH / 1000:g} km square, elevation {z.min():.1f} to {z.max():.1f} m, photos {sum(p.stat().st_size for p in OUT.glob('photo-*.webp')) // 1024} KB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    build(parser.parse_args().cache)
