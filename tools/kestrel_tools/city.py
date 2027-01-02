"""Cameras in the real San Diego and Oceanside: color, depth, a class and an object for every pixel.

    from kestrel_tools.city import City
    city = City("san-diego")
    shot = city.shot((0, 0, -120), yaw=45, pitch=-20)     # north, east, down in m from the launch point
    shot.rgb, shot.depth, shot.label, shot.object

    python -m kestrel_tools.city san-diego --count 200 --out runs/city                  # random views
    python -m kestrel_tools.city san-diego --telemetry runs/x.csv --out runs/city       # along a flight
    python -m kestrel_tools.city san-diego --fly scenarios/nominal.cfg --seconds 20     # stereo odometry over it

City.scenario() returns the scenario lines that put the same ground and buildings into the simulator.

A dataset holds rgb/, depth/ (16-bit PNG, centimetres), label/ and object/ images, poses.csv and
annotations.json with boxes and masks in COCO's format. It needs no graphics card and gives the same
pictures for the same seed. The city's data is described in dashboard/live/assets/beam/README.md.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import os
import urllib.error
import urllib.request
import zlib
from collections import OrderedDict
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np
from PIL import Image

from .contingency import kestrel_py

ASSETS = Path(__file__).resolve().parents[2] / "dashboard" / "live" / "assets" / "beam"
# An installed copy fetches the city's files as it needs them, and keeps them: those of its own release,
# since the city goes on changing, or of a version not released yet, from the main branch.
SOURCE = "https://raw.githubusercontent.com/Darthh/kestrel-autonomy/{}/dashboard/live/assets/beam/"
CACHE = Path(os.environ.get("KESTREL_CACHE") or Path.home() / ".cache" / "kestrel") / "beam"
# A city is a square of 8 x 8 tiles of 1 km round its launch point, out of one of KestrelBeam's two areas.
SIZE = 8000.0
TILES = 8
TILE = 1000.0
LABELS = ("sky", "ground", "water", "building", "boat", "bridge", "tree", "car", "person", "drone")
SKY, GROUND, WATER, BUILDING, BOAT, BRIDGE, TREE, CAR, PERSON, DRONE = range(len(LABELS))
# The launch points of the ground station's bases (geography.ts), and the area, first column and first row of each square (city.ts).
LAUNCH = {"san-diego": (32.7126, -117.1745), "mission-bay": (32.7733, -117.2177), "la-jolla": (32.8579, -117.2575),
          "miramar": (32.8939, -117.1414), "oceanside": (33.1946, -117.3850)}
WINDOWS = {"san-diego": ("san-diego", 33, 27), "mission-bay": ("san-diego", 28, 20), "la-jolla": ("san-diego", 25, 10),
           "miramar": ("san-diego", 35, 8), "oceanside": ("north-county", 15, 15)}
WALLS = np.array([[196, 190, 180], [168, 152, 134], [214, 210, 202], [142, 110, 94], [178, 178, 178], [204, 188, 160]], np.uint8)
PAINT = np.array([[235, 235, 235], [40, 42, 46], [150, 153, 158], [96, 100, 106], [122, 28, 30], [34, 58, 104]], np.uint8)


@dataclass
class Shot:
    """One picture. Depth is metres along the camera's axis, infinite for the sky."""
    rgb: np.ndarray
    depth: np.ndarray
    label: np.ndarray    # an index into LABELS
    object: np.ndarray   # one number for each building part, boat, tree, car and moving thing; 0 for the rest
    position: tuple      # north, east, down of the camera, m
    rotation: np.ndarray  # camera axes (right, down, forward) as rows, in north, east, down
    lens: tuple          # fx, fy, cx, cy in pixels

    def annotations(self, smallest=20, classes=(BUILDING, BOAT, CAR, PERSON, DRONE)):
        """COCO annotations of every object of these classes with at least `smallest` pixels."""
        found = []
        wanted = np.isin(self.label, classes)
        for number in np.unique(self.object[wanted]):
            mask = (self.object == number) & wanted
            area = int(mask.sum())
            if area < smallest:
                continue
            rows, cols = np.flatnonzero(mask.any(axis=1)), np.flatnonzero(mask.any(axis=0))
            flat = np.concatenate(([0], mask.ravel(order="F").view(np.uint8), [0]))  # COCO counts down the columns
            edges = np.flatnonzero(np.diff(flat))
            counts = np.diff(np.concatenate(([0], edges, [mask.size]))).tolist()
            found.append({"category_id": int(self.label[mask][0]), "object": int(number), "area": area, "iscrowd": 0,
                          "bbox": [int(cols[0]), int(rows[0]), int(cols[-1] - cols[0] + 1), int(rows[-1] - rows[0] + 1)],
                          "distance_m": round(float(np.median(self.depth[mask])), 2),
                          "segmentation": {"size": list(mask.shape), "counts": counts}})
        return found


def data(path, assets=None):
    """A file of the city data: from a source checkout, from the cache, or fetched and checked into it."""
    path = str(path).replace("\\", "/")
    local = Path(assets or ASSETS) / path
    if local.is_file() or assets:
        return local
    kept = CACHE / path
    sums = dict(reversed(line.split()) for line in (Path(__file__).parent / "SHA256SUMS").read_text().splitlines())
    if path not in sums:
        raise FileNotFoundError(f"no city file {path}")
    right = lambda content: hashlib.sha256(content).hexdigest() == sums[path]
    if not kept.is_file() or not right(kept.read_bytes()):  # another version may have left its own there
        for place in (f"v{importlib.metadata.version('kestrel-autonomy')}", "main"):
            try:
                with urllib.request.urlopen(SOURCE.format(place) + path, timeout=60) as reply:
                    content = reply.read(1 << 26)
            except urllib.error.HTTPError as error:
                if error.code != 404 or place == "main":
                    raise
                continue
            if right(content):  # a copy installed from main still has the last release's number
                break
        else:
            raise ValueError(f"{path} does not match this version of Kestrel: update the package")
        kept.parent.mkdir(parents=True, exist_ok=True)
        part = kept.with_name(f"{kept.name}.{os.getpid()}.part")
        part.write_bytes(content)
        part.replace(kept)
    return kept


def sun(hour):
    """Unit vector (east, north, up) to the sun at a solar hour, in mid April or late August."""
    lat, tilt, turn = math.radians(32.7089), math.radians(10), math.radians(15 * (hour - 12))
    return np.array([-math.cos(tilt) * math.sin(turn),
                     math.cos(lat) * math.sin(tilt) - math.sin(lat) * math.cos(tilt) * math.cos(turn),
                     math.sin(lat) * math.sin(tilt) + math.cos(lat) * math.cos(tilt) * math.cos(turn)], dtype=np.float32)


def transverse(lat, lon, meridian):
    """Metres east of a meridian and north of the equator on a transverse Mercator map (as in beam-area.ts)."""
    radius, f = 6378137.0, 1 / 298.257223563
    es = f * (2 - f)
    ep, phi = es / (1 - es), math.radians(lat)
    n, t = radius / math.sqrt(1 - es * math.sin(phi) ** 2), math.tan(phi) ** 2
    c, a = ep * math.cos(phi) ** 2, math.cos(phi) * math.radians(lon - meridian)
    m = radius * ((1 - es / 4 - 3 * es ** 2 / 64 - 5 * es ** 3 / 256) * phi - (3 * es / 8 + 3 * es ** 2 / 32 + 45 * es ** 3 / 1024) * math.sin(2 * phi)
                  + (15 * es ** 2 / 256 + 45 * es ** 3 / 1024) * math.sin(4 * phi) - 35 * es ** 3 / 3072 * math.sin(6 * phi))
    x = n * (a + (1 - t + c) * a ** 3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * ep) * a ** 5 / 120)
    y = m + n * math.tan(phi) * (a * a / 2 + (5 - t + 9 * c + 4 * c * c) * a ** 4 / 24 + (61 - 58 * t + t * t + 600 * c - 330 * ep) * a ** 6 / 720)
    return x, y


class City:
    def __init__(self, name="san-diego", launch=None, assets=None, sharp=True, seed=0):
        module = kestrel_py()
        self.name, self.sharp = name, sharp
        if name not in WINDOWS:
            raise ValueError(f"no city called {name}: there are {' and '.join(sorted(WINDOWS))}")
        area, self.col, self.row = WINDOWS[name]
        self.file = lambda what: data(f"{area}/{what}", assets)
        self.meta = json.loads(self.file("site.json").read_text())
        # The middle of the square, east and north of the middle of the area.
        self.middle = np.array([(self.col + TILES / 2) * TILE - self.meta["size"][0] / 2, self.meta["size"][1] / 2 - (self.row + TILES / 2) * TILE])
        self.map = module.CityMap(self.meta["size"], self.col, self.row, self.file("height.i16").read_bytes())
        self.read()
        self.heights, self.water, self.is_water = self.map.heights, self.map.water, self.map.is_water
        self.scene = module.RenderScene(SIZE, self.heights, self.water)
        self.north, self.east = self.local(*(launch or LAUNCH[name]))
        self.datum = self.scene.ground(self.east, self.north)
        self.photos = OrderedDict()
        # NumPy draws the looks, so that a seed goes on giving the same pictures.
        rng = np.random.default_rng(seed)
        walls = WALLS[rng.integers(len(WALLS), size=self.map.buildings)]
        leaves = np.column_stack([rng.random((self.map.trees, 6)), rng.random(self.map.trees)])
        self.scene.add(self.map.mesh(walls, leaves, rng.choice(PAINT, self.map.cars)))
        self.objects = self.map.objects

    def local(self, lat, lon):
        """Metres north and east of the middle of the city."""
        base = self.meta["base"]
        (x, y), (x0, y0) = transverse(lat, lon, base[1]), transverse(*base, base[1])
        return y - y0 - self.middle[1], x - x0 - self.middle[0]

    def kind(self, row, col):
        """0 for a tile of open sea, 1 without the sharpest photo and 2 with it."""
        return int(self.meta["kinds"][self.row + row][self.col + col])

    def read(self):
        """Unpack the files of the square: src/world/city.cpp reads what is in them."""
        inflate = lambda name: zlib.decompress(self.file(name).read_bytes())
        self.map.read_districts(inflate("city.bin"))
        for row, col in np.ndindex(TILES, TILES):
            if self.kind(row, col):
                self.map.read_tile(row, col, inflate(f"block-{self.row + row:02}{self.col + col:02}.bin"))
        raw = inflate("landmarks.bin")
        end = 4 + int.from_bytes(raw[:4], "little")
        index, label = json.loads(raw[4:end]), {"building": BUILDING, "boat": BOAT, "bridge": BRIDGE}
        self.map.read_landmarks(raw[end:], index["step"], index["materials"],
                                [(label[m["kind"]], m["middle"], m["runs"], m["parts"], m["placed"]) for m in index["models"]])

    @cached_property
    def loops(self):
        """The loops that cars and people follow: on foot or not, movers, phase, points east, north and up, and the seconds to each and once round."""
        return self.map.loops()

    @cached_property
    def solid(self):
        """What the simulators meet: the corners of each part, east and north, its base and its top."""
        return self.map.footprints()

    def world(self, position):
        """North, east, down from the launch point to the scene's east, north, up."""
        n, e, d = position
        return np.array([e + self.east, n + self.north, self.datum - d])

    def tiles_for(self, x, y, reach):
        side = SIZE / TILES
        cols = range(max(0, int((x - reach + SIZE / 2) // side)), min(TILES - 1, int((x + reach + SIZE / 2) // side)) + 1)
        rows = range(max(0, int((SIZE / 2 - y - reach) // side)), min(TILES - 1, int((SIZE / 2 - y + reach) // side)) + 1)
        return {(r, c) for r in rows for c in cols}

    def focus(self, x, y, reach=2600.0, close=500.0, keep=30):
        """Load the photos round a view: sharp ones nearby, half size further out."""
        near = self.tiles_for(x, y, close) if self.sharp else set()
        for tile in sorted(self.tiles_for(x, y, reach) | near):
            kind = "photo" if tile in near else "far"
            if self.photos.get(tile) not in (kind, "photo"):
                self.scene.set_photo(TILES, *tile, self.photo(kind, *tile))
                self.photos[tile] = kind
            self.photos.move_to_end(tile)
        while len(self.photos) > keep:
            self.scene.drop_photo(*self.photos.popitem(last=False)[0])

    def photo(self, kind, row, col):
        """A tile's aerial photo. The open sea has none of its own, only its place in the coarse one of the whole area."""
        if self.kind(row, col):
            name = f"{'far' if self.kind(row, col) < 2 else kind}-{self.row + row:02}{self.col + col:02}.avif"
            return np.asarray(Image.open(self.file(name)).convert("RGB"))
        with Image.open(self.file("whole.webp")) as whole:
            px, at = whole.width * TILE / self.meta["size"][0], (self.col + col, self.row + row)
            return np.asarray(whole.convert("RGB").resize((256, 256), Image.Resampling.BICUBIC, box=(at[0] * px, at[1] * px, (at[0] + 1) * px, (at[1] + 1) * px)))

    def shot(self, position, yaw=0.0, pitch=0.0, roll=0.0, rotation=None, size=(640, 480), fov=70.0, hour=15.0,
             haze=12000.0, shadows=True, smooth=False, things=(), lens=None, threads=0):
        """A picture from `position` (north, east, down of the launch point), looking along yaw from north and
        pitch up from level (degrees), or along `rotation`: the camera's right, down and forward as rows, in NED.
        `things` are what moves; see person(), car() and drone(). `smooth` averages the color of 2 x 2 samples.
        `lens` (fx, fy, cx, cy in pixels) replaces the field of view."""
        width, height = size
        f = 0.5 * width / math.tan(math.radians(fov) / 2)
        lens = lens or (f, f, width / 2, height / 2)
        axes = look(yaw, pitch, roll) if rotation is None else np.asarray(rotation, dtype=float)
        eye = self.world(position)
        self.focus(eye[0], eye[1])
        extra = kestrel_py().RenderMesh()
        for k, thing in enumerate(things):
            thing(extra, self, self.objects + 1 + k)
        into_scene = axes[:, [1, 0, 2]] * (1, 1, -1)
        rgb, depth, label, number = self.scene.render(eye, into_scene, lens, size, sun(hour), haze, shadows, extra, threads)
        if smooth:
            big = self.scene.render(eye, into_scene, tuple(2 * v for v in lens), (2 * width, 2 * height), sun(hour), haze, shadows, extra, threads)[0]
            rgb = big.reshape(height, 2, width, 2, 3).mean(axis=(1, 3)).round().astype(np.uint8)
        return Shot(rgb, depth, label, number, tuple(float(v) for v in position), axes, lens)

    def movers(self, t, walking):
        """Everyone (or every car) on the streets at a time: north, east, down from the launch point and heading (degrees
        from north), one row each. The row of a mover is the same at every time."""
        x, y, z, heading = self.map.movers(t, walking).T
        return np.column_stack([y - self.north, x - self.east, self.datum - z, np.degrees(heading) % 360])

    def street(self, t):
        """The cars and people on the streets at a time, as one of the `things` of a picture. Each keeps its object number."""
        return lambda mesh, city, number: city.map.add_street(mesh, t, *city.dress)

    @cached_property
    def dress(self):
        """The paint of every moving car, and everyone's shirt."""
        cars, people = (len(self.map.movers(0.0, walking)) for walking in (False, True))
        return np.random.default_rng(5).choice(PAINT, cars), np.random.default_rng(5).integers(40, 225, (people, 3)).astype(np.uint8)

    def vehicles(self, area, count=3, seed=1):
        """A scenario's `platforms` line: cars driving real streets inside an area (south, west, north, east), for
        kestrel_swarm's mission_type = track. Each goes round one of the city's loops at its mean speed."""
        inside = []
        for walking, _, _, points, times in self.loops:
            p = points[:, [1, 0]] - (self.north, self.east)
            if not walking and (p >= area[:2]).all() and (p <= area[2:]).all():
                step = np.hypot(*np.diff(p, axis=0, append=p[:1]).T)
                inside.append((p, step.sum() / times[-1]))
        if len(inside) < count:
            raise ValueError(f"only {len(inside)} street loops lie inside that area")
        picks = np.random.default_rng(seed).choice(len(inside), count, replace=False)
        return ("platform_types = car apc speed 30\nplatforms = " + ", ".join(
            f"car neutral {speed:.1f} " + " ".join(f"{v:.1f}" for v in p.ravel()) + " loop" for p, speed in (inside[k] for k in picks)) + "\n")

    def scenario(self, area):
        """Scenario lines for the ground and buildings round a survey (south, west, north, east), as the station writes them."""
        reach = max(200.0, *map(abs, area))
        step = math.ceil(reach * 1.2 / 32)
        n, e = np.mgrid[-32:33, -32:33] * step
        x, y = (e + self.east).ravel(), (n + self.north).ravel()
        if max(np.abs(x).max(), np.abs(y).max()) > SIZE / 2:
            raise ValueError("the survey reaches beyond the city")
        ground = self.map.ground(x, y) - self.datum
        s, w, north, east = min(area[0], 0) - 300, min(area[1], 0) - 300, max(area[2], 0) + 300, max(area[3], 0) + 300
        words = []
        for ring, base, top in self.solid:
            p = ring[:, ::-1] - (self.north, self.east)
            if ((p > (s, w)) & (p < (north, east))).all(axis=1).any():
                words.append(f"{base - self.datum:.1f} {top - self.datum:.1f} {len(p)} " + " ".join(f"{v:.1f}" for v in p.ravel()))
        return (f"survey = {' '.join(map(str, area))}\nelevation_step = {step}\nelevation_grid = {' '.join(f'{v:.1f}' for v in ground)}\n"
                f"buildings = {' '.join(words)}\n")


def look(yaw, pitch, roll=0.0):
    """The right, down and forward axes of a camera, as rows in north, east, down. Degrees; pitch is up."""
    y, p, r = np.radians([yaw, pitch, roll])
    forward = np.array([math.cos(p) * math.cos(y), math.cos(p) * math.sin(y), -math.sin(p)])
    right = np.array([-math.sin(y), math.cos(y), 0.0])
    down = np.cross(forward, right)
    return np.stack([math.cos(r) * right + math.sin(r) * down, math.cos(r) * down - math.sin(r) * right, forward])


def standing(north, east, sizes, heading, color, label):
    """A thing made of upright boxes on the ground: (length, width, low, high) each."""
    def draw(mesh, city, number):
        x, y, _ = city.world((north, east, 0))
        ground = city.scene.ground(x, y)
        for (length, width, low, high), paint in zip(sizes, color):
            mesh.box(x, y, length, width, math.radians(heading), ground + low, ground + high, label, paint, number)
    return draw


PERSON_BOXES = [(0.28, 0.36, 0.0, 0.85), (0.26, 0.48, 0.85, 1.45), (0.2, 0.18, 1.48, 1.74)]  # legs, trunk, head


def person(north, east, heading=0.0, shirt=(190, 60, 50)):
    return standing(north, east, PERSON_BOXES, heading,
                    [(48, 54, 74), shirt, (176, 134, 108)], PERSON)


def car(north, east, heading=0.0, paint=(200, 200, 205)):
    dark = tuple(int(0.35 * v) for v in paint)
    return standing(north, east, [(4.6, 1.9, 0.25, 0.95), (2.4, 1.7, 0.95, 1.5)], heading, [paint, dark], CAR)


def drone(position, span=0.7):
    """Another drone in the air, at north, east, down of the launch point."""
    def draw(mesh, city, number):
        x, y, z = city.world(position)
        for length, width, low, high in ((0.3 * span, 0.3 * span, -0.06, 0.08), (span, 0.05 * span, 0, 0.04), (0.05 * span, span, 0, 0.04)):
            mesh.box(x, y, length, width, math.pi / 4, z + low, z + high, DRONE, (34, 36, 40), number)
    return draw


class Dataset:
    """Writes pictures with their labels and one COCO index."""
    def __init__(self, out, city):
        self.out, self.city = Path(out), city
        for name in ("rgb", "depth", "label", "object"):
            (self.out / name).mkdir(parents=True, exist_ok=True)
        self.images, self.annotations, self.poses = [], [], []

    def add(self, shot, t=0.0, hour=15.0):
        k = len(self.images)
        name = f"{k:06}.png"
        Image.fromarray(shot.rgb).save(self.out / "rgb" / name)
        depth = np.where(np.isfinite(shot.depth), np.clip(np.rint(shot.depth * 100), 1, 65535), 0).astype(np.uint16)
        Image.fromarray(depth).save(self.out / "depth" / name)
        Image.fromarray(shot.label).save(self.out / "label" / name)
        np.savez_compressed(self.out / "object" / f"{k:06}.npz", object=shot.object)
        height, width = shot.label.shape
        self.images.append({"id": k, "file_name": f"rgb/{name}", "width": width, "height": height})
        for a in shot.annotations():
            self.annotations.append({"id": len(self.annotations) + 1, "image_id": k, **a})
        self.poses.append([k, round(t, 3), hour, *np.round(shot.position, 3), *np.round(shot.rotation.ravel(), 6), *np.round(shot.lens, 3)])

    def close(self):
        with open(self.out / "poses.csv", "w", newline="") as f:
            write = csv.writer(f)
            write.writerow(["image", "t", "hour", "north", "east", "down", *(f"{a}_{b}" for a in ("right", "down", "forward") for b in "ned"), "fx", "fy", "cx", "cy"])
            write.writerows(self.poses)
        index = {"info": {"description": f"Kestrel synthetic views of {self.city.name}", "source": "USGS photos, terrain and lidar; "
                          "map data (c) OpenStreetMap contributors and Overture Maps Foundation, ODbL"},
                 "categories": [{"id": i, "name": n} for i, n in enumerate(LABELS) if i],
                 "images": self.images, "annotations": self.annotations}
        (self.out / "annotations.json").write_text(json.dumps(index))


def random_views(city, count, seed=1, low=15.0, high=120.0, size=(640, 480), hours=(7.0, 18.0), people=12, vehicles=6, spread=1200.0):
    """Views from open air over land round the launch point, with people and vehicles in front of the camera."""
    rng = np.random.default_rng(seed)
    made = 0
    while made < count:
        n, e = rng.uniform(-spread, spread, 2)
        x, y, _ = city.world((n, e, 0))
        if max(abs(x), abs(y)) > SIZE / 2 - 100 or city.is_water(x, y):
            continue
        d = city.datum - city.scene.ground(x, y) - rng.uniform(low, high)
        yaw, pitch, hour = rng.uniform(0, 360), -rng.uniform(15, 75), float(rng.uniform(*hours))
        # A quick small look first: not inside or against a wall, and not only sky.
        glance = city.shot((n, e, d), yaw, pitch, size=(64, 48), shadows=False)
        if glance.depth.min() < 5 or (glance.label == SKY).mean() > 0.5:
            continue
        reach = -(d + city.scene.ground(x, y) - city.datum) / math.tan(math.radians(max(20, -pitch)))
        things = []
        for k in range(people + vehicles):
            far, turn = abs(reach) * rng.uniform(0.6, 1.5), math.radians(yaw + rng.uniform(-28, 28))
            at = n + far * math.cos(turn), e + far * math.sin(turn)
            px, py, _ = city.world((*at, 0))
            if city.is_water(px, py):
                continue
            color = tuple(int(v) for v in rng.integers(30, 230, 3))
            things.append(person(*at, rng.uniform(0, 360), color) if k < people else car(*at, rng.uniform(0, 360), color))
        things.append(city.street(float(rng.uniform(0, 3600))))
        yield city.shot((n, e, d), yaw, pitch, size=size, hour=hour, smooth=True, things=things), hour
        made += 1


def flight_views(city, telemetry, every=1.0, size=(640, 480), pitch=-45.0, hour=15.0):
    """Views along a flight that kestrel_sim recorded, from a leveled camera that points ahead and down."""
    due = 0.0
    with open(telemetry, newline="") as f:
        for row in csv.DictReader(f):
            t = float(row["t"])
            if t < due:
                continue
            due = t + every
            position = [float(row[k]) for k in ("px", "py", "pz")]  # the true pose, not the estimate
            yield city.shot(position, math.degrees(float(row["yaw"])), pitch, size=size, hour=hour, smooth=True, things=[city.street(t)]), t


def stereo(city, hour=15.0, **optics):
    """A downward stereo camera over the city for Flight.set_camera: only its pictures reach the filter."""
    from .camera import StereoSurvey, rotation

    class CityStereo(StereoSurvey):
        def render(self, position, q, contrast=1.0):
            axes = rotation(q) @ self.R
            height, width = self.rays.shape[:2]
            # The tracker counts pixel centres from zero.
            lens = (self.K[0, 0], self.K[1, 1], self.K[0, 2] + 0.5, self.K[1, 2] + 0.5)
            shots = [city.shot(np.asarray(position) + axes[:, 0] * offset, rotation=axes.T, size=(width, height), lens=lens, hour=hour)
                     for offset in (0.0, self.baseline)]
            views = [np.clip(128 + (s.rgb @ (0.299, 0.587, 0.114) - 128) * contrast, 0, 255).astype(np.uint8) for s in shots]
            return views, np.where(np.isfinite(shots[0].depth), shots[0].depth, np.nan)

    return CityStereo(**optics)


def fly(city, scenario, seconds, seed=1, output=None):
    """Fly a scenario over the city on stereo odometry and compare its velocities with the truth."""
    from .runner import scenario_config, scenario_path
    area = [float(v) for v in scenario_config(str(scenario)).get("survey", "0 -60 150 60").split()]
    camera = stereo(city, seed=seed, output=output)
    truth = []
    observe = camera.__call__

    def watch(t, position, q, contrast):
        v = observe(t, position, q, contrast)
        truth.append((t, *position, *(v or (np.nan,) * 3), *q))
        return v
    flight = kestrel_py().Flight(scenario_path(str(scenario)).read_text() + "\n" + city.scenario(area) + "scene_vision=1\n", seed)
    flight.set_camera(watch)
    flight.advance(seconds)
    from .geometry import rotation
    errors = []
    for a, b in zip(truth, truth[1:]):
        if np.isfinite(b[4]) and b[0] - a[0] < 0.3:
            real = rotation(a[7:]).T @ np.subtract(b[1:4], a[1:4]) / (b[0] - a[0])
            errors.append(np.linalg.norm(np.subtract(b[4:7], real)))
    return {"frames": camera.frames, "velocities": camera.accepted, "time": round(flight.time(), 2),
            "velocity_rmse_mps": float(np.sqrt(np.mean(np.square(errors)))) if errors else None,
            "outcome": flight.result()["outcome"] if flight.done() else "running"}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("city", choices=sorted(LAUNCH))
    p.add_argument("--out", type=Path)
    p.add_argument("--count", type=int, default=20, help="random views")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--telemetry", type=Path, help="follow a kestrel_sim telemetry CSV instead")
    p.add_argument("--fly", type=Path, metavar="SCENARIO", help="fly a scenario on stereo odometry over the city")
    p.add_argument("--seconds", type=float, default=20.0, help="length of that flight")
    p.add_argument("--every", type=float, default=1.0, help="seconds between pictures of a flight")
    p.add_argument("--size", default="640x480")
    p.add_argument("--hour", type=float, default=15.0, help="solar time of a flight")
    a = p.parse_args()
    size = tuple(int(v) for v in a.size.split("x"))
    city = City(a.city)
    if a.fly:
        print(json.dumps(fly(city, a.fly, a.seconds, a.seed, a.out)))
        return
    if not a.out:
        p.error("--out is needed for pictures")
    data = Dataset(a.out, city)
    if a.telemetry:
        for shot, t in flight_views(city, a.telemetry, a.every, size, hour=a.hour):
            data.add(shot, t, a.hour)
    else:
        for shot, hour in random_views(city, a.count, a.seed, size=size):
            data.add(shot, hour=hour)
    data.close()
    print(f"{len(data.images)} pictures and {len(data.annotations)} labeled objects in {a.out}")


if __name__ == "__main__":
    main()
