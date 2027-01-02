"""Houses for the Iranian towns of Hormuz Sim, where no open map has more than a few, and for the new quarters of the Emirates and Oman that it
lacks. They are made up: rows of plain houses along the residential streets that are mapped, in Iran where those lie as close together as in a
town, and elsewhere where the satellite saw houses beside them. build_hormuz.py adds them to Overture's buildings."""
import itertools
import math
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
import pyarrow as pa
import pyarrow.parquet
import shapely
from scipy.spatial import cKDTree

import build_beam_city as city

CELL = 250                      # m: a cell counts as town by the streets in it and round it
DENSE = 5.5                     # km of streets to a square km that make a town
STREETS = ("residential", "living_street", "unclassified", "tertiary", "secondary")
LINED = ("residential", "living_street", "tertiary")
BLOCK = 2000                    # m on each side of what one process works through
SETBACK = 2.2                   # m from the edge of the street to the wall
SPECKLED = 9.0                  # how much lighter or darker pixels of 10 m are than those round them, on average, where houses stand
TILED = (6.5, 5.5)              # roofs of red tiles are about as light as sand: that again, and how much redder or bluer the pixels are


def iranian(x, y, iran):
    return shapely.contains_xy(iran, x, y)


def lots(job):
    """Outlines of houses on one block of the map, and how many floors each has."""
    corner, lines, classes, walls, wet, dense, lined = job
    rng = np.random.default_rng(int(abs(corner[0]) * 7 + abs(corner[1])) % 2 ** 32)
    wide = np.array([city.ROADS.get(c, 8) / 2 for c in classes])
    roads = shapely.STRtree(lines)
    found, taken = [], [shapely.STRtree(walls)]
    fresh, cells = [], {}
    for line, kind, half, here in zip(lines, classes, wide, lined):
        if not here or kind not in LINED or line.length < 18:
            continue
        for side in (1, -1):
            at = rng.uniform(3, 9)
            while at < line.length - 4:
                front, deep = rng.uniform(9, 16), rng.uniform(11, 17)
                p, q = (np.array(line.interpolate(v).coords[0]) for v in (at, min(at + front, line.length)))
                at += front + (rng.uniform(0.2, 1.2) if rng.random() < 0.72 else rng.uniform(4, 16))
                ahead = q - p
                long = math.hypot(*ahead)
                if long < 7 or not (0 <= p - corner).all() or not (p - corner < BLOCK).all():
                    continue
                ahead /= long
                out = np.array([-ahead[1], ahead[0]]) * side
                a = p + out * (half + SETBACK)
                shape = shapely.Polygon([a, a + ahead * long, a + ahead * long + out * deep, a + out * deep])
                middle = shape.centroid
                c = int((middle.x - corner[0]) // CELL) + 2, int((middle.y - corner[1]) // CELL) + 2
                if not dense[c[1], c[0]] or wet is not None and shapely.intersects(wet, shape):
                    continue
                if len(taken[0].query(shape, predicate="intersects")):
                    continue
                near = roads.query(shape, predicate="dwithin", distance=9)
                if any(shapely.distance(lines[k], shape) < wide[k] + 1.0 for k in near):
                    continue
                key = int(middle.x // 40), int(middle.y // 40)
                if any(shape.intersects(other) for i, j in itertools.product((-1, 0, 1), repeat=2) for other in cells.get((key[0] + i, key[1] + j), ())):
                    continue
                cells.setdefault(key, []).append(shape)
                busy = kind == "tertiary"
                fresh.append(shape)
                found.append(int(rng.choice([1, 2, 3, 4, 5], p=[0.12, 0.26, 0.3, 0.22, 0.1] if busy else [0.36, 0.38, 0.17, 0.07, 0.02])))
    return fresh, found


def unmapped(lines, walls, seen, half):
    """Which streets have houses in the satellite's picture, of 10 m a pixel, and none within 45 m on the map."""
    speckle = lambda part: cv2.blur(np.abs(part - cv2.blur(part, (7, 7))), (9, 9))
    light = speckle(np.asarray(seen[:, :, :3]).mean(2).astype(np.float32))
    colour = speckle(seen[:, :, 0].astype(np.float32) - seen[:, :, 2])
    built = (light > SPECKLED) | (light > TILED[0]) & (colour > TILED[1])
    middles = shapely.get_coordinates(shapely.line_interpolate_point(lines[:, None], np.array([0.2, 0.5, 0.8]), normalized=True))
    far, _ = cKDTree(shapely.get_coordinates(shapely.centroid(walls))).query(middles, distance_upper_bound=45)
    row, col = (np.clip(v / 10, 0, len(light) - 1).astype(int) for v in (half - middles[:, 1], middles[:, 0] + half))
    return (built[row, col] & ~np.isfinite(far)).reshape(-1, 3).sum(1) > 1


def add(cache, iran, away, back, half, seen):
    """Write beam-building.parquet: Overture's buildings, kept as beam-building-overture.parquet, and these. `iran` is the country's land in
    metres on the map, `away` and `back` turn degrees into those metres and the other way round, and `seen` is the picture from space."""
    first = cache / "beam-building-overture.parquet"
    if not first.exists():
        (cache / "beam-building.parquet").rename(first)
    table = pyarrow.parquet.read_table(first)
    metres = lambda shapes: shapely.transform(shapes, away)
    west, south, east, north = -half, -half, half, half
    rows = pyarrow.parquet.read_table(cache / "beam-segment.parquet", columns=["class", "geometry"])
    kinds = np.array(rows["class"].to_pylist(), object)
    some = np.isin(kinds, STREETS)
    kinds, lines = kinds[some], metres(shapely.from_wkb(np.array(rows["geometry"].to_pylist(), object)[some]))
    middle = shapely.get_coordinates(shapely.centroid(lines))
    there = (np.abs(middle) < half).all(axis=1) & (shapely.get_type_id(lines) == 1)
    kinds, lines, ours = kinds[there], lines[there], iranian(*middle[there].T, iran)
    walls = metres(shapely.from_wkb(np.array(table["geometry"].to_pylist(), object)))
    bare = ~ours & np.isin(kinds, ("residential", "living_street"))
    bare[bare] = unmapped(lines[bare], walls, seen, half)
    water = pyarrow.parquet.read_table(cache / "beam-water.parquet", columns=["geometry"])
    water = metres(shapely.from_wkb(np.array(water["geometry"].to_pylist(), object)))
    water = shapely.make_valid(water[np.isin(shapely.get_type_id(water), (3, 6))])
    n = math.ceil(2 * half / CELL)
    long = np.zeros((n, n))
    cells = lambda some: np.clip((shapely.get_coordinates(shapely.segmentize(lines[some], 25)) - (west, south)) // CELL, 0, n - 1).astype(int).T
    col, row = cells(ours)
    np.add.at(long, (row, col), 0.025)
    pad = np.pad(long, 1)
    round_ = sum(pad[1 + i:n + 1 + i, 1 + j:n + 1 + j] for i in (-1, 0, 1) for j in (-1, 0, 1)) / (9 * (CELL / 1000) ** 2)
    dense = np.pad(round_ > DENSE, 2)
    col, row = cells(bare)
    dense[row + 2, col + 2] = True
    trees = [shapely.STRtree(v) for v in (lines, walls, water)]
    jobs, span = [], BLOCK // CELL
    for r, c in itertools.product(range(0, n, span), repeat=2):
        if dense[r + 2:r + 2 + span, c + 2:c + 2 + span].any():
            corner = np.array([west + c * CELL, south + r * CELL], float)
            box = shapely.box(*(corner - 60), *(corner + BLOCK + 60))
            near, hit, sea = (tree.query(box, predicate="intersects") for tree in trees)
            wet = shapely.union_all(shapely.intersection(water[sea], box)).buffer(6) if len(sea) else None
            jobs.append((corner, lines[near], kinds[near], walls[hit], wet, np.pad(dense, 8)[r + 8:r + 8 + span + 4, c + 8:c + 8 + span + 4], (ours | bare)[near]))
    with ProcessPoolExecutor(12) as pool:
        made = list(pool.map(lots, jobs, chunksize=4))
    shapes = np.array([s for fresh, _ in made for s in fresh])
    floors = [f for _, found in made for f in found]
    shapes = shapely.transform(shapes, back)
    b = shapely.bounds(shapes)
    columns = []
    for field in table.schema:
        if field.name == "bbox":
            order = {"xmin": 0, "ymin": 1, "xmax": 2, "ymax": 3}
            column = pa.StructArray.from_arrays([pa.array(b[:, order[f.name]], f.type) for f in field.type], fields=list(field.type))
        elif field.name == "geometry":
            column = pa.array(shapely.to_wkb(shapes).tolist(), field.type)
        elif field.name == "id":
            column = pa.array([f"made-up-{k}" for k in range(len(shapes))], field.type)
        elif field.name == "num_floors":
            column = pa.array(floors, field.type)
        else:
            column = pa.nulls(len(shapes), field.type)
        columns.append(column)
    pyarrow.parquet.write_table(pa.concat_tables([table, pa.table(columns, schema=table.schema)]), cache / "beam-building.parquet")
    print(f"{len(shapes)} houses made up in {len(jobs)} blocks", flush=True)
