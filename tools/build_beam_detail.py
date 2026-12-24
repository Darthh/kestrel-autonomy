"""Draw what KestrelBeam shows from close by: the roads' asphalt and paint, runways, rails, signs, signals, poles, barriers, and the
aircraft, vehicles and boats that stand about.

Run python tools/build_beam_detail.py DIRECTORY [AREA ...] after build_beam_city.py, with the same DIRECTORY. It writes a
detail-RRCC.bin for each tile, and props.bin with the models that stand in many places. Requires what that needs, and osmium.
"""
import argparse
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import mapbox_earcut
import numpy as np
import shapely
import shapely.ops

import beam_roads as br
import build_beam_city as city
from build_beam_city import COLS, DEST, HEIGHT, ROWS, TILE, WIDTH, overture, raster, squeeze
from beam_landmarks import kit, props

SPAN = 2 * TILE       # m across which a tile spreads its positions
REACH = 24            # m: how far a tile's roads go on beyond its edge, so that its picture of them is whole
CYCLE = 16 * 48.768   # m along a road after which its pattern repeats: 48.768 is four of the 40-foot cycles of lane lines
STEP = 9.0            # m between the points of a curve


def smooth(line, step=STEP):
    """Points along a line no more than `step` metres apart, its own corners among them."""
    xy = np.asarray(line, float)
    gaps = np.hypot(*np.diff(xy, axis=0).T)
    out = [xy[:1]]
    for a, b, gap in zip(xy, xy[1:], gaps):
        n = max(1, math.ceil(gap / step))
        out.append(a + (b - a) * (np.arange(1, n + 1) / n)[:, None])
    return np.concatenate(out)


def headings(xy):
    """The unit vector along a line at each of its points."""
    along = np.gradient(xy, axis=0) if len(xy) > 2 else np.repeat(np.diff(xy, axis=0), 2, 0)
    return along / np.maximum(np.hypot(*along.T), 1e-6)[:, None]


def right_of(along):
    """To the right of a direction. Rows run south, so right of (x, y) is (-y, x)."""
    return np.column_stack([-along[:, 1], along[:, 0]])


class Strips:
    """Ribbons of surface."""
    def __init__(self):
        self.found, self.areas = [], []

    def add(self, xy, kind, ahead=0, back=0, left=1.0, right=1.0, layer=0, start=0.0):
        """A ribbon along points (metres from the north-west corner), so wide to each side. `ahead` and `back` are its lanes, or up
        to 7 what else the shader must know."""
        xy = np.asarray(xy, float)
        keep = np.concatenate([[True], np.hypot(*np.diff(xy, axis=0).T) > 0.05])
        if keep.sum() > 1:
            code = kind + 16 * ahead + 128 * back + 1024 * (layer > 0)
            self.found.append((layer, kind, code, left, right, start % CYCLE, xy[keep]))

    def wide(self, xy, kind, half, layer=0, start=0.0):
        """One of a width that the shader reads from the ribbon: whole half metres to each side."""
        twice = round(2 * half)
        self.add(xy, kind, twice % 8, twice // 8, twice / 2, twice / 2, layer, start)


def raised(row):
    return any("is_bridge" in flag["values"] for flag in (row["road_flags"] or []) + (row["rail_flags"] or []))


def hidden(row):
    return any("is_tunnel" in flag["values"] or "is_indoor" in flag["values"] for flag in (row["road_flags"] or []) + (row["rail_flags"] or []))


def streets(strips, folder, rise):
    """Every road with its lanes; rise(points) is how far a bridge there lies over the ground. Returns, for each connector, the arms that meet there: (road, direction away from it, place, sign, segment)."""
    def lay(line, layer, add):
        """Add a line: to the bridges where it runs over the ground, and to the ground where it does not. The survey's ground
        takes in some bridges, and near their ends both meet."""
        if not layer:
            return add(line, 0, 0.0)
        along, high = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))]), rise(line)
        for where, some in ((layer, high > 0.6), (0, high < 1.6)):
            for run in np.split(np.arange(len(line)), np.flatnonzero(np.diff(some.astype(int))) + 1):
                if some[run[0]]:
                    run = np.arange(max(0, run[0] - 1), min(len(line), run[-1] + 2))
                    if len(run) > 1:
                        add(line[run], where, along[run[0]])

    arms = {}
    for row in overture("segment"):
        shape, kind, sub = row["shape"], row["class"], row["subclass"]
        if shape.length < 2 or hidden(row) or shape.geom_type != "LineString":
            continue
        if row["subtype"] == "rail":
            lay(smooth(shape.coords), int(raised(row)), lambda line, layer, start: strips.add(line, br.RAILS, left=1.9, right=1.9, layer=layer, start=start))
            continue
        if row["subtype"] != "road":
            continue
        roads, long = br.stretches(row, folder), shape.length
        flags = [flag["between"] or (0, 1) for flag in row["road_flags"] or [] if "is_bridge" in flag["values"]]
        cuts = sorted({0.0, 1.0, *(v for flag in flags for v in flag), *(v for a, b, _ in roads for v in (a, b))})
        for a, b in zip(cuts, cuts[1:]):
            middle = (a + b) / 2
            part = shapely.ops.substring(shape, a, b, normalized=True) if len(cuts) > 2 else shape
            if part.geom_type != "LineString" or part.length < 0.3:
                continue
            road = next((road for c, d, road in roads if c <= middle <= d), None)
            layer = max(1, road.layer if road else 1) if any(c <= middle <= d for c, d in flags) else 0
            line = smooth(part.coords)
            if road:
                lay(line, layer, lambda line, layer, start: strips.add(line, road.kind, road.ahead, road.back, road.left, road.right, layer, a * long + start))
            elif kind == "service" and sub != "driveway":
                lay(line, layer, lambda line, layer, start: strips.wide(line, br.SERVICE, {"parking_aisle": 3.5, "alley": 2.5}.get(sub, 3), layer, start))
            elif kind in ("footway", "cycleway", "pedestrian") and sub not in ("crosswalk", "cycle_crossing"):
                lay(line, layer, lambda line, layer, start: strips.wide(line, br.PATH, 1.5 if kind == "cycleway" else 1, layer, start))
        for at in row["connectors"] or []:
            road = next((road for c, d, road in roads if c <= at["at"] <= d), None)
            if not road:
                continue
            here = shape.interpolate(at["at"] * long)
            for sign in (-1, 1):  # against the way and along it, where it goes on
                away = shape.interpolate(min(max(at["at"] * long + sign * 12, 0), long))
                d = np.array([away.x - here.x, away.y - here.y])
                if np.hypot(*d) > 1:
                    arms.setdefault(at["connector_id"], []).append((road, d / np.hypot(*d), (here.x, here.y), sign, row))
    return arms


STALL = 48.768 / 18  # m wide
DEEP = 5.5, 4.6      # m deep, or less where cars stand at an angle


def stalls(strips):
    """The marked places of car parks, along both sides of their aisles, where nothing else is mapped. The page puts cars there."""
    ways = [(row["shape"], row["subclass"] == "parking_aisle") for row in overture("segment") if row["subtype"] == "road" and row["class"] not in ("footway", "path", "steps", "cycleway")]
    houses = [row["shape"] for row in overture("building")]
    near_ways, near_houses, count = shapely.STRtree([way for way, _ in ways]), shapely.STRtree(houses), 0
    for row in overture("infrastructure"):
        ground, tags = row["shape"], dict(row["source_tags"] or [])
        if row["class"] != "parking" or ground.geom_type not in ("Polygon", "MultiPolygon") or tags.get("parking", "surface") != "surface":
            continue
        strips.areas.append(ground)
        here = [ways[i] for i in near_ways.query(ground, predicate="intersects")]
        aisles = [way for way, aisle in here if aisle]
        if not aisles:
            continue
        # A picture of the car park at two dots a metre: 1 where a car may stand.
        x0, y0, x1, y1 = ground.bounds
        spot = lambda line: np.rint((np.asarray(line) - (x0, y0)) * 2).astype(np.int32)
        free = np.zeros((int(2 * (y1 - y0)) + 3, int(2 * (x1 - x0)) + 3), np.uint8)
        for part in shapely.get_parts(ground):
            cv2.fillPoly(free, [spot(ring.coords) for ring in (part.exterior, *part.interiors)], 1)
        for house in near_houses.query(ground, predicate="intersects"):
            for part in shapely.get_parts(houses[house]):
                if part.geom_type == "Polygon":
                    cv2.fillPoly(free, [spot(part.exterior.coords)], 0)
        for way, _ in here:
            for part in shapely.get_parts(way):
                cv2.polylines(free, [spot(part.coords)], False, 0, 13)
        wide = STALL
        for deep, way in [(deep, way) for deep in DEEP for way in aisles]:
            for line in (np.asarray(way.coords), np.asarray(way.coords)[::-1]):
                front = shapely.offset_curve(shapely.LineString(line), 3.6)  # rows run south, so this lies to the right
                for edge in shapely.get_parts(front):
                    if edge.geom_type != "LineString" or edge.length < 2 * wide:
                        continue
                    run = []
                    for k in range(int(edge.length / wide) + 1):
                        a, b = shapely.get_coordinates([edge.interpolate(k * wide), edge.interpolate((k + 1) * wide)]) if (k + 1) * wide <= edge.length else (None, None)
                        good = False
                        if a is not None and np.hypot(*(b - a)) > 0.9 * wide:
                            along = (b - a) / np.hypot(*(b - a))
                            side = right_of(along[None])[0]
                            at = np.rint((np.array([a + along * u * wide + side * v * deep for u in (0.2, 0.8) for v in (0.15, 0.5, 0.92)]) - (x0, y0)) * 2).astype(int)
                            if (at >= 0).all() and (at < free.shape[::-1]).all() and free[at[:, 1], at[:, 0]].all():
                                good = True
                                cv2.fillPoly(free, [spot([a, b, b + side * deep, a + side * deep])], 0)
                        if good:
                            run = run + [b] if run else [a, b]
                            count += 1
                        if run and not good:
                            strips.add(run, br.STALLS, left=0.0, right=deep)
                            run = []
    return count


def flow(strips):
    """Let each stretch of freeway count its metres on from the one before, so that the page's traffic runs on across them."""
    ways = [k for k, found in enumerate(strips.found) if found[1] == br.FREEWAY]
    end = lambda k, i: tuple(np.rint(strips.found[k][6][i] * 4).astype(int))
    after = {}
    for k in ways:
        after.setdefault(end(k, 0), []).append(k)
    follows = {k for way in ways for k in after.get(end(way, -1), ())}
    done, line = set(), [(k, 0.0) for k in ways if k not in follows] + [(k, 0.0) for k in ways]
    while line:
        k, start = line.pop(0)
        if k in done:
            continue
        done.add(k)
        strips.found[k] = (*strips.found[k][:5], start % CYCLE, strips.found[k][6])
        long = np.hypot(*np.diff(strips.found[k][6], axis=0).T).sum()
        line[:0] = [(j, start + long) for j in after.get(end(k, -1), ())]


def features(kind):
    """Overture's features of one class of infrastructure, as points: x, y and the row."""
    return [(row["shape"].centroid.x, row["shape"].centroid.y, row) for row in overture("infrastructure") if row["class"] == kind]


def crossroads(strips, arms, things):
    """Asphalt without lines where streets meet, crosswalks, stop lines, turn arrows, signals and stop signs."""
    signals = features("traffic_signals")
    stops = features("stop")
    near_signal = shapely.STRtree([shapely.Point(x, y) for x, y, _ in signals])
    near_stop = shapely.STRtree([shapely.Point(x, y) for x, y, _ in stops])
    town = {br.LOCAL, br.STREET, br.AVENUE}
    nodes = []
    for found in arms.values():
        streets_ = [arm for arm in found if arm[0].kind in town]
        if len(streets_) >= 3:
            nodes.append((np.array(streets_[0][2]), found))
    # Divided roads meet in two or four points: what lies close together and has a signal is one crossing.
    tree = shapely.STRtree([shapely.Point(p) for p, _ in nodes])
    group, seen = [], set()
    for k, (p, found) in enumerate(nodes):
        if k in seen:
            continue
        lit = len(near_signal.query(shapely.Point(p), predicate="dwithin", distance=38)) > 0
        wide = max(arm[0].width for arm in found)
        members = [j for j in tree.query(shapely.Point(p), predicate="dwithin", distance=min(34, 0.9 * wide + 8)) if j not in seen] if lit and wide > 12 else [k]
        seen.update(members)
        group.append(([nodes[j][0] for j in members], [arm for j in members for arm in nodes[j][1]], lit))
    for points, found, lit in group:
        middle = np.mean(points, axis=0)
        # Arms that lead away from the whole crossing, not from one of its points to the next.
        out = [arm for arm in found if arm[0].kind in town | {br.RAMP} and (len(points) == 1 or (np.asarray(arm[2]) - middle) @ arm[1] > -4)]
        if len(out) < 3:
            continue
        main = max(out, key=lambda arm: (arm[0].kind, arm[0].width))
        across = [arm for arm in out if abs(arm[1] @ main[1]) < 0.8]
        if not across:
            continue
        reach = max(arm[0].width for arm in across) / 2 + 1.0 + (max(abs((np.asarray(p) - middle) @ main[1]) for p in points) if len(points) > 1 else 0)
        half = max(arm[0].width for arm in out if abs(arm[1] @ main[1]) >= 0.8) / 2 + (max(abs((np.asarray(p) - middle) @ right_of(main[1][None])[0]) for p in points) if len(points) > 1 else 0)
        if lit or main[0].kind == max(arm[0].kind for arm in across):
            strips.wide([middle - main[1] * reach, middle + main[1] * reach], br.JUNCTION, min(half - 0.3, 31))
        for road, away, here, sign, row in out:
            backward = sign > 0  # those who come towards the crossing drive against the way's direction
            lanes = road.lanes(backward)
            if not lanes:
                continue
            toward, here = -away, np.asarray(here)
            right = right_of(toward[None])[0]
            crossing = [arm for arm in out if abs(arm[1] @ away) < 0.8]
            if not crossing:
                continue
            back_off = max(arm[0].width for arm in crossing) / 2 + (6.5 if lit else 2.2)
            minor = road.kind < max(arm[0].kind for arm in crossing) or road.kind == br.LOCAL and len(out) == 3 and not any(arm[1] @ away < -0.8 for arm in out)
            stop = lit or minor or len(near_stop.query(shapely.Point(here + away * back_off), predicate="dwithin", distance=14)) > 0
            if not stop or row["shape"].length < back_off + 6:
                continue
            at = here + away * back_off
            low, high = min(lanes) - road.lane / 2, max(lanes) + road.lane / 2
            if road.kind == br.LOCAL:
                low, high = 0.3, 4.6
            strips.add([at + right * (low + 0.15), at + right * (high - 0.1)], br.BAR, 1, left=1.2, right=1.2)
            heading = math.atan2(-toward[1], toward[0])  # counter-clockwise from east
            edge = high + (road.right - (road.ahead + road.back) / 2 * road.lane if road.kind != br.LOCAL else 0.6) + 0.9
            if lit:
                # The mast stands on the far right corner and reaches over the lanes.
                far = here + toward * (max(arm[0].width for arm in crossing) / 2 + 3.0) + right * edge
                things.add("signal" + str(min((5, 8, 11, 14), key=lambda n: abs(n - (edge - low - 1.0)))), far, heading + math.pi)
                turns = road.turns_back if backward else road.turns
                if len(turns) == len(lanes):
                    for lane, turn in zip(lanes, turns):
                        for off in (8.0, 26.0):
                            if turn in br.ARROWS and row["shape"].length > back_off + off + 8:
                                start = at + away * (off + 3.8) + right * lane
                                strips.add([start, start + toward * 3.8], br.ARROW, br.ARROWS[turn], left=1.5, right=1.5)
            else:
                things.add("stop", at + right * (edge + 0.2), heading + math.pi)
    for row in overture("segment"):
        if row["subclass"] in ("crosswalk", "cycle_crossing") and 5 < row["shape"].length < 70:
            line = np.asarray(row["shape"].coords)
            lit = len(near_signal.query(row["shape"], predicate="dwithin", distance=30)) > 0
            strips.add(smooth(line), br.CROSSING, 1 if lit else 2, left=2.4, right=2.4)


def airfields(strips, things):
    """Runways and taxiways with their markings."""
    for row in overture("infrastructure"):
        if row["class"] not in ("runway", "taxiway", "taxilane") or row["shape"].geom_type != "LineString":
            continue
        line = np.asarray(row["shape"].coords)
        tags = dict(row["source_tags"] or [])
        if row["class"] == "runway":
            half = min(32, max(9, float(br.number(tags.get("width"), 30)))) / 2
            strips.wide(smooth(line, 60), br.RUNWAY, half + 2)
            for a, b in ((line[0], line[-1]), (line[-1], line[0])):
                along = (b - a) / np.hypot(*(b - a))
                side = right_of(along[None])[0]
                count = 3 if half < 14 else 4 if half < 20 else 6
                for k in range(count):  # the threshold's bars, and the two blocks to aim at
                    for f in (-1, 1):
                        off = f * (1.7 + k * (half - 2.5) / count)
                        strips.add([a + along * 6 + side * off, a + along * (45 if half > 14 else 24) + side * off], br.BAR, 2 if half < 20 else 3, left=1.9, right=1.9)
                if half >= 14:
                    for f in (-1, 1):
                        off = f * half * 0.42
                        strips.add([a + along * 310 + side * off, a + along * 355 + side * off], br.BAR, 4, left=4.2, right=4.2)
        else:
            strips.wide(smooth(line), br.TAXIWAY, 9 if row["class"] == "taxiway" else 6)


class Things:
    """What stands about: (prop, x, y, height above the ground or None, heading, scale)."""
    def __init__(self):
        self.found = []

    def add(self, name, at, heading=0.0, z=None, scale=1.0):
        self.found.append((name, float(at[0]), float(at[1]), z, heading, scale))


def furniture(things, folder):
    """Poles and towers of the power lines, freeway lamps, street lamps, hydrants and bus stops."""
    rows = {}
    for row in overture("infrastructure"):
        rows.setdefault(row["class"], []).append(row)
    lines = [np.asarray(part.coords) for kind in ("power_line", "minor_line") for row in rows.get(kind, []) for part in shapely.get_parts(row["shape"]) if part.geom_type == "LineString"]
    segments = [shapely.LineString(line[i:i + 2]) for line in lines for i in range(len(line) - 1)]
    tree = shapely.STRtree(segments)
    for kind, name in (("power_tower", "pylon"), ("power_pole", "pole")):
        for row in rows.get(kind, []):
            p = row["shape"].centroid
            heading = 0.0
            near = tree.query(p, predicate="dwithin", distance=3)
            if len(near):
                a, b = np.asarray(segments[near[0]].coords)
                heading = math.atan2(-(b - a)[1], (b - a)[0])
            things.add(name, (p.x, p.y), heading)
    for x, y, _ in features("bus_stop"):
        things.add("busstop", (x, y))
    for x, y, _ in features("fire_hydrant"):
        things.add("hydrant", (x, y))


def lamps(things, lights):
    """A pole for every street lamp of city.bin: where it stands, the way its arm points and whether it is a freeway's."""
    for x, y, z, heading, freeway in lights:
        things.add("mast" if freeway else "lamp", (x, y), heading, z=z)


def moored(things):
    """A boat for every hull that build_beam_city.py saw in the photo."""
    for x, y, z, heading, long in np.load(city.CACHE / "afloat.npy"):
        kinds = ("skiff", "cruiser", "sloop") if long < 12 else ("cruiser", "sloop", "yacht") if long < 18 else ("yacht",)
        name = kinds[int(x * 7 + y * 13) % len(kinds)]
        things.add(name, (x, y), heading + (math.pi if int(x * 3 + y) % 2 else 0), z=z, scale=long / props.LONG[name])


def barriers(folder):
    """Concrete between the two halves of a freeway where they run close together: lines of x and y."""
    ways, found = [], []
    for row in overture("segment"):
        road = br.of_segment(row, folder) if row["class"] == "motorway" else None
        if road and road.kind == br.FREEWAY and row["shape"].geom_type == "LineString" and not hidden(row):
            ways.append((row["shape"], road, raised(row)))
    tree = shapely.STRtree([w[0] for w in ways])
    for shape, road, up in ways:
        xy = smooth(np.asarray(shape.coords), 12.0)
        along = headings(xy)
        left = -right_of(along)
        run, lost = [], 0
        for p, a, side in zip(xy, along, left):
            ray = shapely.LineString([p + side * 3, p + side * 34])
            best = None
            for j in tree.query(ray, predicate="intersects"):
                other, theirs, _ = ways[j]
                hit = shapely.intersection(ray, other)
                if hit.is_empty or other is shape:
                    continue
                q = np.asarray(hit.centroid.coords[0])
                at = other.project(shapely.Point(q))
                b = np.asarray(other.interpolate(min(other.length, at + 2)).coords[0]) - np.asarray(other.interpolate(max(0, at - 2)).coords[0])
                gap = np.hypot(*(q - p)) - road.left - theirs.left
                if b @ a < 0 and gap < 9 and (best is None or gap < best[0]):
                    best = gap, p + side * (road.left + max(0.4, gap / 2))
            if best:
                run.append(best[1])
                lost = 0
                continue
            lost += 1
            if lost > 3:  # a short gap is one in the map
                if len(run) > 1:
                    found.append((np.array(run), up))
                run = []
        if len(run) > 1:
            found.append((np.array(run), up))
    # Each of the two halves finds the same line: keep what the half that heads north or east found.
    return [(line, up) for line, up in found if (line[-1] - line[0]) @ (1, -1) > 0]


def signs(folder):
    """The green signs over freeways where a ramp leaves: {x, y, heading, exit, lines of text}, a little before it."""
    ways = br.osm(folder)[1]
    starts = {}
    for tags, refs, line in ways.values():
        if tags.get("highway") == "motorway_link" and any(key.startswith("destination") for key in tags):
            starts.setdefault(refs[0], []).append(tags)
    nodes, found = br.osm(folder)[0], []
    for tags, refs, line in ways.values():
        if tags.get("highway") != "motorway":
            continue
        xy = None
        for k, ref in enumerate(refs):
            for ramp in starts.get(ref, []):
                if k == 0:
                    continue
                if xy is None:
                    xy = city.pixels(np.array(line))
                way = shapely.LineString(xy[:k + 1])
                at = way.interpolate(max(0, way.length - 45))
                on = way.interpolate(max(1, way.length - 40))
                d = np.array([on.x - at.x, on.y - at.y])
                road = br.road(tags)
                right = right_of((d / max(1e-6, np.hypot(*d)))[None])[0]
                places = [t.strip() for t in ramp.get("destination", "").replace("|", ";").split(";") if t.strip()]
                streets_ = [t.strip() for t in ramp.get("destination:street", "").split(";") if t.strip()]
                routes = [t.strip() for t in ramp.get("destination:ref", "").split(";") if t.strip()]
                text = (routes[:2] and ["  ".join(routes[:2])]) + (streets_ + places)[:2]
                if text:
                    exit_ = nodes.get(ref, (0, 0, {}))[2].get("ref", "")
                    edge = np.array([at.x, at.y]) + right * (road.right + 1.4)
                    found.append((edge, math.atan2(-d[1], d[0]), exit_, text, road.left + road.right))
    return found


def paved(strips):
    """{(row, column): corners of the triangles, x and y, that car parks cover there}."""
    tiles = {}
    for shape in strips.areas:
        x0, y0, x1, y1 = shape.bounds
        for row in range(max(0, int(y0 // TILE)), min(ROWS - 1, int(y1 // TILE)) + 1):
            for col in range(max(0, int(x0 // TILE)), min(COLS - 1, int(x1 // TILE)) + 1):
                box = shapely.box(col * TILE - 2, row * TILE - 2, (col + 1) * TILE + 2, (row + 1) * TILE + 2)
                for part in shapely.get_parts(shapely.intersection(shapely.make_valid(shape), box)):
                    if part.geom_type == "Polygon" and part.area > 10:
                        loops = [np.asarray(ring.coords)[:-1] for ring in (part.exterior, *part.interiors)]
                        flat = np.concatenate(loops)
                        mesh = mapbox_earcut.triangulate_float64(flat, np.cumsum([len(ring) for ring in loops]).astype(np.uint32))
                        tiles.setdefault((row, col), []).append(flat[mesh])
    return tiles


def cut(strips):
    """{(row, column): the ribbons there in the order they are painted}, each cut to what lies on the tile and REACH beyond."""
    tiles = {}
    for _, _, code, left, right, start, xy in sorted(strips.found, key=lambda s: s[:2]):
        along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])
        room = max(left, right) + REACH
        low, high = xy.min(0) - room, xy.max(0) + room
        for row in range(max(0, int(low[1] // TILE)), min(ROWS - 1, int(high[1] // TILE)) + 1):
            for col in range(max(0, int(low[0] // TILE)), min(COLS - 1, int(high[0] // TILE)) + 1):
                box = np.array([col * TILE - room, row * TILE - room]), np.array([(col + 1) * TILE + room, (row + 1) * TILE + room])
                near = ((np.minimum(xy[:-1], xy[1:]) < box[1]) & (np.maximum(xy[:-1], xy[1:]) > box[0])).all(axis=1)
                if not near.any():
                    continue
                edges = np.flatnonzero(np.diff(np.concatenate([[0], near.astype(int), [0]])))
                for a, b in zip(edges[::2], edges[1::2]):
                    part = xy[a:b + 1]
                    if max(np.abs(part - (np.array([col, row]) + 0.5) * TILE).max(), 0) < SPAN / 2:
                        tiles.setdefault((row, col), []).append((code, left, right, (start + along[a]) % CYCLE, part))
                    else:  # a long straight piece: cut it at the edge of what a tile can hold
                        shape = shapely.intersection(shapely.LineString(part), shapely.box(*box[0], *box[1]))
                        for piece in shapely.get_parts(shape):
                            if piece.geom_type == "LineString" and piece.length > 0.1:
                                first = shapely.LineString(xy).project(shapely.Point(piece.coords[0]))
                                tiles.setdefault((row, col), []).append((code, left, right, (start + first) % CYCLE, np.asarray(piece.coords)))
    return tiles


def write(area, folder):
    """detail-RRCC.bin of every tile: a head of 32-bit counts, then 16-bit words (beam-detail.ts reads them)."""
    dest, ground, deck = DEST / area, raster("ground"), raster("deck")
    height = lambda x, y: float(ground[int(np.clip(y, 0, HEIGHT - 1)), int(np.clip(x, 0, WIDTH - 1))])

    def over(xy):
        """The height of the deck along a line, in decimetres; the ground's where the survey has none."""
        x, y = np.clip(np.asarray(xy).astype(int), 0, (WIDTH - 1, HEIGHT - 1)).T
        z = deck[y, x]
        known = np.isfinite(z)
        z = np.interp(np.arange(len(z)), np.flatnonzero(known), z[known]) if known.any() else ground[y, x]
        return np.rint(z * 10) % 65536

    strips, things = Strips(), Things()
    arms = streets(strips, folder, lambda xy: ((over(xy) + 32768) % 65536 - 32768) / 10 - np.array([height(*p) for p in xy]))
    flow(strips)
    crossroads(strips, arms, things)
    print(f"{stalls(strips)} places to park", flush=True)
    airfields(strips, things)
    furniture(things, folder)
    lamps(things, np.load(city.CACHE / "lamps.npy"))
    names = list(props.PROPS)
    moored(things)
    walls, boards = barriers(folder), signs(folder)
    tiles, areas = cut(strips), paved(strips)
    kinds = [[int(v) for v in row] for row in json.loads((dest / "site.json").read_text())["kinds"]]
    stands, runs, texts = {}, {}, {}
    home = lambda x, y: (int(y // TILE), int(x // TILE))
    for name, x, y, z, turn, scale in things.found:
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            stands.setdefault(home(x, y), []).append((names.index(name), x, y, height(x, y) if z is None else z, turn, scale))
    for line, raised_ in walls:
        for part in (line[k:k + 21] for k in range(0, len(line) - 1, 20)):  # each begins where the last ends
            x, y = part[0]
            if 0 <= x < WIDTH and 0 <= y < HEIGHT:
                runs.setdefault(home(x, y), []).append(np.column_stack([part, over(part) if raised_ else [round(height(*p) * 10) % 65536 for p in part]]))
    for at, heading, exit_, text, wide in boards:
        if 0 <= at[0] < WIDTH and 0 <= at[1] < HEIGHT:
            row, col = home(*at)
            texts.setdefault((row, col), []).append(dict(x=round(at[0] - WIDTH / 2, 1), y=round(HEIGHT / 2 - at[1], 1), z=round(height(*at), 1), turn=round(heading, 3), exit=exit_, text=text, wide=round(wide, 1)))

    def tile(place):
        row, col = place
        if not kinds[row][col]:
            return 0
        middle = (np.array([col, row]) + 0.5) * TILE
        spot = lambda xy: np.clip(np.rint(((np.asarray(xy) - middle) / SPAN + 0.5) * 65535), 0, 65535)
        parts = tiles.get(place, [])
        heads = np.array([[len(xy), code, round(left * 50), round(right * 50), round(start * 80)] for code, left, right, start, xy in parts]).reshape(-1, 5)
        points = np.concatenate([spot(xy) for *_, xy in parts] or [np.zeros((0, 2))])
        # Traffic on a bridge needs to know how high it is.
        levels = np.concatenate([over(xy) for code, *_, xy in parts if code >= 1024 and code % 16 == br.FREEWAY] or [np.zeros(0)])
        # By squares of 250 m of the area, so that the page can skip those out of sight.
        park = np.concatenate([spot(corners) for corners in areas.get(place, [])] or [np.zeros((0, 2))])
        some = sorted(stands.get(place, []), key=lambda thing: (math.floor((thing[1] - WIDTH / 2) / 250), math.floor((HEIGHT / 2 - thing[2]) / 250), thing))
        props = np.array([[kind, *spot((x, y)), round(z * 10) % 65536, round(turn / math.tau * 65536) % 65536, min(65535, round(scale * 256))] for kind, x, y, z, turn, scale in some]).reshape(-1, 6)
        fences = runs.get(place, [])
        lengths = np.array([len(line) for line in fences])
        rail = np.concatenate([np.column_stack([spot(line[:, :2]), line[:, 2]]) for line in fences] or [np.zeros((0, 3))])
        words = json.dumps(texts.get(place, []), separators=(",", ":"), ensure_ascii=False).encode()
        head = np.array([len(park), len(heads), len(points), len(levels), len(props), len(lengths), len(rail), len(words)], "<u4")
        data = squeeze(head, *(v.astype(np.int64).astype("<u2") for v in (park, heads, points, levels, props, lengths, rail)), np.frombuffer(words, np.uint8))
        (dest / f"detail-{row:02}{col:02}.bin").write_bytes(data)
        return len(data)

    with ThreadPoolExecutor(12) as pool:
        size = sum(pool.map(tile, list(np.ndindex(ROWS, COLS))))
    print(f"{area}: {len(strips.found)} ribbons, {len(things.found)} things, {len(walls)} barriers, {len(boards)} signs, {size / 1e6:.1f} MB", flush=True)


def models():
    """props.bin: every prop as a model of its own round its origin, in the format of landmarks.bin."""
    found = []
    for name, build in props.PROPS.items():
        model = kit.Model(name, near=200)
        build(model)
        found.append(model)
    (DEST / "props.bin").write_bytes(kit.pack(found))
    print(f"{len(found)} props, {(DEST / 'props.bin').stat().st_size // 1024} KB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("areas", nargs="*", metavar="AREA", help=f"default: {', '.join(city.AREAS)}")
    args = parser.parse_args()
    models()
    for name in args.areas or city.AREAS:
        city.locate(name, args.cache / name)
        write(name, args.cache)
    city.sums()
