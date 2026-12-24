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
from pathlib import Path

import numpy as np
from PIL import Image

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
PLAIN, PHOTO, FACADE, LEAVES = range(4)
# The launch points of the ground station's bases (geography.ts), and the area, first column and first row of each square (city.ts).
LAUNCH = {"san-diego": (32.7126, -117.1745), "mission-bay": (32.7733, -117.2177), "la-jolla": (32.8579, -117.2575),
          "miramar": (32.8939, -117.1414), "oceanside": (33.1946, -117.3850)}
WINDOWS = {"san-diego": ("san-diego", 33, 27), "mission-bay": ("san-diego", 28, 20), "la-jolla": ("san-diego", 25, 10),
           "miramar": ("san-diego", 35, 8), "oceanside": ("north-county", 15, 15)}
# Sections of a part in order, and the 16-bit words of a record (beam-model.ts).
LAYOUT = {"prisms": 4, "rings": 1, "points": 2, "triangles": 3, "trees": 4, "lights": 3, "cars": 4, "decks": 2, "deckPoints": 3}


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
                break
            except urllib.error.HTTPError as error:
                if error.code != 404 or place == "main":
                    raise
        if not right(content):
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


def quads(corners):
    """Two triangles for each quad: (n, 4, 3) to (2n, 3, 3)."""
    return np.asarray(corners, dtype=np.float32)[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3, 3)


BOX = np.array([[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7], [4, 5, 6, 7]])  # four sides and a top


def boxes(centers, sizes, headings, base):
    """Five faces of upright boxes: centers (n, 2), length and width (n, 2) or one pair, heading from north, bottom and top."""
    centers, headings = np.atleast_2d(centers), np.atleast_1d(headings)
    half = np.broadcast_to(np.asarray(sizes, dtype=float) / 2, centers.shape)
    ahead = np.stack([np.sin(headings), np.cos(headings)], -1)
    aside = np.stack([np.cos(headings), -np.sin(headings)], -1)
    flat = np.stack([centers + a * half[:, :1] * ahead + b * half[:, 1:] * aside for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))], 1)
    low, high = (np.broadcast_to(np.asarray(z, dtype=float), len(centers)) for z in base)
    corners = np.concatenate([np.dstack([flat, np.repeat(z[:, None], 4, 1)]) for z in (low, high)], 1)
    return quads(corners[:, BOX].reshape(-1, 4, 3)), 10


class Mesh:
    """Triangles in columns, collected in pieces."""
    def __init__(self):
        self.parts = []

    def add(self, corners, label, color, surface=PLAIN, object=0, base=0.0, bays=0.0):
        corners = np.asarray(corners, dtype=np.float32).reshape(-1, 3, 3)
        n = len(corners)
        full = lambda v, t: np.broadcast_to(np.asarray(v, dtype=t), (n,)).copy()
        self.parts.append((corners.reshape(-1), np.broadcast_to(np.asarray(color, dtype=np.uint8), (n, 3)).copy().reshape(-1),
                           full(label, np.uint8), full(surface, np.uint8), full(object, np.int32), full(base, np.float32),
                           np.broadcast_to(np.asarray(bays, dtype=np.float32), (n, 4)).copy().reshape(-1)))

    def build(self):
        from .contingency import kestrel_py
        if not self.parts:
            return None
        return kestrel_py().RenderMesh(*(np.concatenate(c) for c in zip(*self.parts)))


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
        from .contingency import kestrel_py as module
        kestrel_py = module()
        self.name, self.sharp = name, sharp
        if name not in WINDOWS:
            raise ValueError(f"no city called {name}: there are {' and '.join(sorted(WINDOWS))}")
        area, self.col, self.row = WINDOWS[name]
        self.file = lambda what: data(f"{area}/{what}", assets)
        self.meta = json.loads(self.file("site.json").read_text())
        # The middle of the square, east and north of the middle of the area.
        self.middle = np.array([(self.col + TILES / 2) * TILE - self.meta["size"][0] / 2, self.meta["size"][1] / 2 - (self.row + TILES / 2) * TILE])
        parts = self.tiles()
        self.scene = kestrel_py.RenderScene(SIZE, self.heights, self.water)
        self.north, self.east = self.local(*(launch or LAUNCH[name]))
        self.datum = self.scene.ground(self.east, self.north)
        self.photos = OrderedDict()
        self.load(parts, np.random.default_rng(seed))

    def local(self, lat, lon):
        """Metres north and east of the middle of the city."""
        base = self.meta["base"]
        (x, y), (x0, y0) = transverse(lat, lon, base[1]), transverse(*base, base[1])
        return y - y0 - self.middle[1], x - x0 - self.middle[0]

    def kind(self, row, col):
        """0 for a tile of open sea, 1 without the sharpest photo and 2 with it."""
        return int(self.meta["kinds"][self.row + row][self.col + col])

    def tiles(self):
        """Put the ground, the water and the streets of the square together, and return its parts: words, middle and span."""
        n = self.meta["size"][0] // 50 + 1
        coarse = np.fromfile(self.file("height.i16"), dtype="<i2").reshape(-1, n).astype(np.float32) / 10
        at = np.arange(TILES * 100 + 1) / 5
        row, col = np.clip(self.row * 20 + at, 0, len(coarse) - 1.001), np.clip(self.col * 20 + at, 0, n - 1.001)
        r, c = row.astype(int), col.astype(int)
        v, u = (row - r)[:, None], (col - c)[None]
        self.heights = ((1 - v) * ((1 - u) * coarse[np.ix_(r, c)] + u * coarse[np.ix_(r, c + 1)])
                        + v * ((1 - u) * coarse[np.ix_(r + 1, c)] + u * coarse[np.ix_(r + 1, c + 1)])).astype(np.float32)
        self.water, self.loops, parts = np.full((TILES * 400,) * 2, 255, np.uint8), [], []
        raw = zlib.decompress(self.file("city.bin").read_bytes())
        count, wide = int.from_bytes(raw[:4], "little"), 2 + len(LAYOUT)
        start = 4 + 4 * count * wide
        for head in np.frombuffer(raw, "<u4", count * wide, 4).reshape(-1, wide).astype(int):
            part, start = sections(raw, head[2:], start)
            middle = np.array([(head[0] + 0.5) * 2 * TILE - self.meta["size"][0] / 2, self.meta["size"][1] / 2 - (head[1] + 0.5) * 2 * TILE]) - self.middle
            if np.abs(middle).max() < SIZE / 2 + 2 * TILE:
                parts.append((part, middle, 4 * TILE))
        for row, col in np.ndindex(TILES, TILES):
            if not self.kind(row, col):
                continue
            raw = zlib.decompress(self.file(f"block-{self.row + row:02}{self.col + col:02}.bin").read_bytes())
            head = np.frombuffer(raw, "<u4", len(LAYOUT) + 3).astype(int)
            part, start = sections(raw, head, head.size * 4)
            middle = np.array([(col + 0.5) * TILE - SIZE / 2, SIZE / 2 - (row + 0.5) * TILE])
            parts.append((part, middle, 2 * TILE))
            moving, side, shore = head[len(LAYOUT):]
            self.loops += streets(np.frombuffer(raw, "<u2", moving, start), middle)
            steps = np.frombuffer(raw, "<i2", side * side, start + 2 * moving).reshape(side, side).astype(int)
            first = np.cumsum(steps[:, 0])
            fine = np.cumsum(np.column_stack([first, steps[:, 1:]]), axis=1)
            self.heights[row * 100:row * 100 + 101, col * 100:col * 100 + 101] = fine[1:-1, 1:-1] / 10
            self.water[row * 400:(row + 1) * 400, col * 400:(col + 1) * 400] = np.frombuffer(raw, np.uint8, shore * shore, start + 2 * (moving + side * side)).reshape(shore, shore)
        return parts

    def world(self, position):
        """North, east, down from the launch point to the scene's east, north, up."""
        n, e, d = position
        return np.array([e + self.east, n + self.north, self.datum - d])

    def is_water(self, x, y):
        n = len(self.water)
        col = np.clip(((np.asarray(x) / SIZE + 0.5) * n).astype(int), 0, n - 1)
        row = np.clip(((0.5 - np.asarray(y) / SIZE) * n).astype(int), 0, n - 1)
        return self.water[row, col] > 127

    def load(self, parts, rng):
        signed = lambda q: q.astype("<u2").view("<i2").astype(float) / 10
        # The parts as one, with positions in metres from the middle of the square.
        flat = {key: np.concatenate([np.column_stack([(p[key][:, 0] / 65535 - 0.5) * span + middle[0], (0.5 - p[key][:, 1] / 65535) * span + middle[1]])
                                     for p, middle, span in parts]) for key in ("points", "trees", "cars", "deckPoints")}
        part = {key: np.concatenate([p[key] for p, _, _ in parts]) for key in LAYOUT}
        mesh = Mesh()
        number = self.buildings(mesh, part, flat["points"], signed, rng)
        self.solid += self.decks(mesh, part, flat["deckPoints"], signed)
        self.solid = [solid for solid in self.solid if (np.abs(solid[0]) < SIZE / 2).all(axis=1).any()]
        number = self.landmarks(mesh, number)
        number = self.trees(mesh, flat["trees"], part["trees"][:, 2:].astype(float) / 10, number, rng)
        spots, z = flat["cars"], signed(part["cars"][:, 2].copy())
        paint = rng.choice(np.array([[235, 235, 235], [40, 42, 46], [150, 153, 158], [96, 100, 106], [122, 28, 30], [34, 58, 104]], np.uint8), len(spots))
        cars(mesh, spots, z, part["cars"][:, 3] / 65536 * 2 * np.pi, paint, np.arange(len(spots)) + number)
        self.objects = number + len(spots)
        self.scene.add(mesh.build())

    def buildings(self, mesh, part, points, signed, rng):
        wall, roof, slope, self.solid = [], [], [], []
        ring = point = triangle = 0
        prisms, rings = part["prisms"], part["rings"][:, 0].astype(int)
        base, top = signed(prisms[:, 2].copy()), signed(prisms[:, 3].copy())
        labels = np.full(len(prisms) + 1, BUILDING, np.uint8)
        for i, (head, faces) in enumerate(prisms[:, :2].astype(int)):
            loops, rise, plain, first = head & 0x7f, ((head >> 8) & 0x7f) / 10, head >> 15, point
            low, high = base[i], top[i]
            if head & 0x80:  # stands in for a landmark, which has a model of its own
                point += rings[ring]
                ring += 1
                self.solid.append((points[first:point], low, high))
                continue
            edge = high + (0.9 if not plain and not rise and high - low > 6.5 else 0)
            for r in range(loops):
                n = rings[ring]
                a = points[point:point + n]
                b = np.roll(a, -1, axis=0)
                wall.append((a, b, i, low, edge))
                point += n
                ring += 1
            self.solid.append((points[first:first + rings[ring - loops]], low, high + rise))
            if plain and self.is_water(*points[first:point].mean(axis=0)):
                labels[i + 1] = BOAT
            if rise:
                slope.append((i, hip(points[first:first + 4], high, rise)))
            if faces:
                p = points[first + part["triangles"][triangle:triangle + faces].astype(int)]
                roof.append((i, np.dstack([p, np.full(p.shape[:2], high)])))
                triangle += faces
        wall_paint = np.array([[196, 190, 180], [168, 152, 134], [214, 210, 202], [142, 110, 94], [178, 178, 178], [204, 188, 160]], np.uint8)
        paint = wall_paint[rng.integers(len(wall_paint), size=len(prisms))]
        plain = prisms[:, 0] >> 15 > 0
        paint[plain] = (214, 214, 210)
        a, b = np.concatenate([w[0] for w in wall]), np.concatenate([w[1] for w in wall])
        count = [len(w[0]) for w in wall]
        owner, low, high = (np.repeat([w[k] for w in wall], count) for k in (2, 3, 4))
        up = lambda p, z: np.column_stack([p, z])
        faces = quads(np.stack([up(a, low), up(b, low), up(b, high), up(a, high)], 1))
        who = np.repeat(owner, 2)
        mesh.add(faces, labels[who + 1], paint[who], np.where(plain[who], PLAIN, FACADE), who + 1, np.repeat(low, 2))
        who = np.concatenate([np.full(len(p), i) for i, p in roof])
        tall = top[who] - base[who] > 25  # tall towers lean in the photos, so their roofs are plain
        mesh.add(np.concatenate([p for _, p in roof]), labels[who + 1], np.where(tall[:, None], (150, 148, 144), (255, 255, 255)),
                 np.where(tall, PLAIN, PHOTO), who + 1)
        if slope:
            who = np.concatenate([np.full(len(p), i) for i, p in slope])
            mesh.add(np.concatenate([p for _, p in slope]), labels[who + 1], (255, 255, 255), PHOTO, who + 1)
        return len(prisms) + 1

    def landmarks(self, mesh, number):
        """The detailed models (tools/beam_landmarks). Each is one object."""
        packed, shift = self.file("landmarks.bin").read_bytes(), np.append(self.middle, 0)
        label = {"building": BUILDING, "boat": BOAT, "bridge": BRIDGE}
        for entry, table, quads, about, _ in unpack_landmarks(packed):
            if np.abs(entry["middle"][:2] - self.middle).max() > SIZE / 2 + 500:
                continue
            table = np.array([(row + [0] * 4)[:8] for row in table], float)
            corners = quads[:, :, [0, 1, 2]] - shift
            keep = ~np.all(corners[:, 3] == corners[:, 2], 1)
            kind = table[about[:, 0].astype(int)]
            # Curtain walls (2) and windows (3) have their own bays and floors; 5 shows the aerial photo, as roofs do.
            walls = np.isin(kind[:, 3], (2, 3))
            surface = np.select([kind[:, 3] == 5, walls], [PHOTO, FACADE], PLAIN).astype(np.uint8)
            bays = kind[:, 4:] * walls[:, None]
            for pick, who in (((0, 1, 2), np.ones(len(quads), bool)), ((0, 2, 3), keep)):
                mesh.add(corners[who][:, pick], label[entry["kind"]], kind[who, :3].astype(np.uint8), surface[who], number, about[who, 2], bays[who])
            number += 1
        return number

    @staticmethod
    def decks(mesh, part, points, signed):
        """Bridge decks as triangles; returns stretches of up to 24 m as solid blocks (ring, base, top)."""
        z, at, solid = signed(part["deckPoints"][:, 2].copy()), 0, []
        for n, width in part["decks"].astype(int):
            line, height = points[at:at + n], z[at:at + n]
            at += n
            if n < 2:
                continue
            step = np.gradient(line, axis=0)
            step /= np.maximum(np.linalg.norm(step, axis=1), 1e-6)[:, None]
            side = np.column_stack([-step[:, 1], step[:, 0]]) * width / 2
            for a, b, low, high in ((line + side, line - side, 0, 0), (line + side, line - side, -1.6, -1.6),
                                    (line + side, line + side, -1.6, 0.9), (line - side, line - side, -1.6, 0.9)):
                p, q = np.column_stack([a, height + low]), np.column_stack([b, height + high])
                mesh.add(quads(np.stack([p[:-1], p[1:], q[1:], q[:-1]], 1)), BRIDGE, (92, 92, 94) if low == high == 0 else (168, 166, 160))
            for k in range(0, n - 1, 3):
                end = min(n - 1, k + 3)
                along = line[end] - line[k]
                length = np.linalg.norm(along)
                if length >= 1:
                    s = np.array([-along[1], along[0]]) / length * width / 2
                    solid.append((np.array([line[k] + s, line[end] + s, line[end] - s, line[k] - s]),
                                  height[k:end + 1].min() - 1.6, height[k:end + 1].max() + 0.9))
        return solid

    def trees(self, mesh, spots, shape, number, rng):
        ground = grid(self.heights, spots)
        turn = np.arange(6) * np.pi / 3
        belt = np.stack([np.cos(turn), np.sin(turn)], -1)
        tall, wide = shape[:, 0], shape[:, 1]
        palm = (tall > 8) & (wide < 2.6)
        foot, middle = np.where(palm, tall - 1.6, 0.22 * tall), np.where(palm, tall - 0.8, 0.6 * tall)
        r = np.where(palm, np.maximum(wide, 1.9) * 1.25, wide)
        push = 0.8 + 0.4 * rng.random((len(spots), 6))
        rim = np.dstack([spots[:, None] + belt * (r[:, None] * push)[..., None], np.repeat((ground + middle)[:, None], 6, 1)])
        crown = np.column_stack([spots, ground + tall])
        under = np.column_stack([spots, ground + foot])
        after = np.roll(rim, -1, axis=1)
        faces = np.concatenate([np.stack([rim, after, np.repeat(crown[:, None], 6, 1)], 2),
                                np.stack([after, rim, np.repeat(under[:, None], 6, 1)], 2)], 1)
        green = np.where(palm[:, None], (92, 104, 56), (66, 84, 46)) * (0.8 + 0.45 * rng.random((len(spots), 1)))
        who = np.arange(len(spots)) + number
        mesh.add(faces.reshape(-1, 3, 3), TREE, np.repeat(green.astype(np.uint8), 12, 0), LEAVES, np.repeat(who, 12))
        trunk, k = boxes(spots, (0.5, 0.5), np.zeros(len(spots)), (ground, ground + foot + 0.3))
        mesh.add(trunk, TREE, (84, 72, 54), PLAIN, np.repeat(who, k))
        return number + len(spots)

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
        mesh = Mesh()
        for k, thing in enumerate(things):
            thing(mesh, self, self.objects + 1 + k)
        extra = mesh.build()
        into_scene = axes[:, [1, 0, 2]] * (1, 1, -1)
        rgb, depth, label, number = self.scene.render(eye, into_scene, lens, size, sun(hour), haze, shadows, extra, threads)
        if smooth:
            big = self.scene.render(eye, into_scene, tuple(2 * v for v in lens), (2 * width, 2 * height), sun(hour), haze, shadows, extra, threads)[0]
            rgb = big.reshape(height, 2, width, 2, 3).mean(axis=(1, 3)).round().astype(np.uint8)
        return Shot(rgb, depth, label, number, tuple(float(v) for v in position), axes, lens)

    def movers(self, t, walking):
        """Everyone (or every car) on the streets at a time: north, east, down from the launch point and heading (degrees
        from north), one row each. The row of a mover is the same at every time."""
        rows = []
        for on_foot, movers, phase, points, times in self.loops:
            if on_foot != walking:
                continue
            when = (t / times[-1] + phase + np.arange(movers) / movers) % 1 * times[-1]
            k = np.clip(np.searchsorted(times, when, side="right") - 1, 0, len(points) - 1)
            a, b = points[k], points[(k + 1) % len(points)]
            share = ((when - times[k]) / np.maximum(1e-6, times[k + 1] - times[k]))[:, None]
            rows.append(np.column_stack([a + (b - a) * share, np.arctan2(b[:, 0] - a[:, 0], b[:, 1] - a[:, 1])]))
        x, y, z, heading = np.concatenate(rows).T
        return np.column_stack([y - self.north, x - self.east, self.datum - z, np.degrees(heading) % 360])

    def street(self, t):
        """The cars and people on the streets at a time, as one of the `things` of a picture. Each keeps its object number."""
        def draw(mesh, city, number):
            for walking in (False, True):
                rows = city.movers(t, walking)
                numbers = 1_000_000 * (2 if walking else 1) + np.arange(len(rows))
                x, y, z, heading = rows[:, 1] + city.east, rows[:, 0] + city.north, city.datum - rows[:, 2], np.radians(rows[:, 3])
                spots, rng = np.column_stack([x, y]), np.random.default_rng(5)
                if walking:
                    shirt = rng.integers(40, 225, (len(rows), 3)).astype(np.uint8)
                    for (deep, wide, low, high), paint in zip(PERSON_BOXES, ((48, 54, 74), shirt, (176, 134, 108))):
                        faces, k = boxes(spots, (deep, wide), heading, (z + low, z + high))
                        mesh.add(faces, PERSON, np.repeat(paint, k, 0) if np.ndim(paint) == 2 else paint, PLAIN, np.repeat(numbers, k))
                else:
                    paint = rng.choice(np.array([[235, 235, 235], [40, 42, 46], [150, 153, 158], [96, 100, 106], [122, 28, 30], [34, 58, 104]], np.uint8), len(rows))
                    cars(mesh, spots, z, np.pi / 2 - heading, paint, numbers)
        return draw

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
        spots = np.column_stack([(e + self.east).ravel(), (n + self.north).ravel()])
        if np.abs(spots).max() > SIZE / 2:
            raise ValueError("the survey reaches beyond the city")
        ground = grid(self.heights, spots) - self.datum
        s, w, north, east = min(area[0], 0) - 300, min(area[1], 0) - 300, max(area[2], 0) + 300, max(area[3], 0) + 300
        words = []
        for ring, base, top in self.solid:
            p = ring[:, ::-1] - (self.north, self.east)
            if top - base > 0.2 and ((p > (s, w)) & (p < (north, east))).all(axis=1).any():
                words.append(f"{base - self.datum:.1f} {top - self.datum:.1f} {len(p)} " + " ".join(f"{v:.1f}" for v in p.ravel()))
        return (f"survey = {' '.join(map(str, area))}\nelevation_step = {step}\nelevation_grid = {' '.join(f'{v:.1f}' for v in ground)}\n"
                f"buildings = {' '.join(words)}\n")


def unpack_landmarks(data):
    """The models in landmarks.bin (tools/beam_landmarks/kit.py writes it): for each its index entry, the material table,
    quads (n, 4, 3), and for each quad (material, level of detail, foot, smooth) and where along its wall it starts."""
    raw = zlib.decompress(data)
    size = int.from_bytes(raw[:4], "little")
    index, words, at = json.loads(raw[4:4 + size]), np.frombuffer(raw, "<i2", offset=4 + size), 0

    def take(runs):
        nonlocal at
        n = sum(run[0] for run in runs)
        first = words[at:at + 3 * n].reshape(3, n).T.astype(np.int32)
        rest = words[at + 3 * n:at + 12 * n].reshape(9, n).T.reshape(n, 3, 3).astype(np.int32)
        along = words[at + 12 * n:at + 13 * n] / 20
        at += 13 * n
        quads = np.concatenate([first[:, None], first[:, None] + rest], 1) / index["step"]
        return quads, np.repeat(np.array([run[1:] for run in runs], float), [run[0] for run in runs], 0), along

    for entry in index["models"]:
        found = [take(entry["runs"])] if entry["runs"] else []
        parts = [take(runs) for runs in entry["parts"]]
        for k, x, y, z, turn, scale in entry["placed"]:
            quads, about, along = parts[k]
            c, s = scale * math.cos(math.radians(turn)), scale * math.sin(math.radians(turn))
            about = about.copy()
            about[:, 2] = about[:, 2] * scale + z
            found.append((quads @ np.array([[c, s, 0], [-s, c, 0], [0, 0, scale]]) + [x, y, z], about, along * scale))
        quads, about, along = (np.concatenate(column) for column in zip(*found))
        about[:, 2] += entry["middle"][2]
        yield entry, index["materials"], quads + entry["middle"], about, along
    if at != len(words):
        raise ValueError("landmark data does not match its index")


def sections(raw, counts, at):
    """A part's records by section, from a byte of a file, and where they end."""
    part = {}
    for count, (key, width) in zip(counts, LAYOUT.items()):
        part[key] = np.frombuffer(raw, "<u2", count * width, at).reshape(-1, width)
        at += 2 * count * width
    return part, at


def streets(words, middle):
    """The loops that cars and people follow on the tile round a point (streets.ts reads the same words the same way)."""
    count = int(words[0])
    heads, at, loops = words[1:1 + 4 * count].reshape(-1, 4).astype(int), 1 + 4 * count, []
    for kind, n, movers, phase in heads:
        rows = words[at:at + 4 * n].reshape(-1, 4)
        at += 4 * n
        x, y, z = rows[:, :3].T.copy().view("<i2") * [[0.25], [-0.25], [0.1]]
        points = np.column_stack([x + middle[0], y + middle[1], z])
        speed = rows[:, 3] / 10
        step = np.hypot(*(np.roll(points[:, :2], -1, axis=0) - points[:, :2]).T) / np.maximum(0.5, (speed + np.roll(speed, -1)) / 2)
        loops.append((kind == 1, movers, phase / 65536, points, np.concatenate([[0.0], np.cumsum(step)])))
    if at != len(words):
        raise ValueError("street data does not match its index")
    return loops


def grid(heights, spots):
    n = len(heights) - 1
    c, r = np.clip((spots[:, 0] / SIZE + 0.5) * n, 0, n - 1e-6), np.clip((0.5 - spots[:, 1] / SIZE) * n, 0, n - 1e-6)
    c0, r0 = c.astype(int), r.astype(int)
    u, v = c - c0, r - r0
    return ((1 - v) * ((1 - u) * heights[r0, c0] + u * heights[r0, c0 + 1]) +
            v * ((1 - u) * heights[r0 + 1, c0] + u * heights[r0 + 1, c0 + 1]))


def hip(ring, eave, rise):
    """A hipped roof over four corners, its ridge along the long side."""
    if np.linalg.norm(ring[1] - ring[0]) < np.linalg.norm(ring[2] - ring[1]):
        ring = np.roll(ring, -1, axis=0)
    a, b, c, d = ring
    inset = min(0.5, 0.5 * np.linalg.norm(c - b) / max(np.linalg.norm(b - a), 1e-6))
    west, east = (a + d) / 2, (b + c) / 2
    r, s = west + (east - west) * inset, west + (east - west) * (1 - inset)
    a, b, c, d = (np.append(p, eave) for p in (a, b, c, d))
    r, s = np.append(r, eave + rise), np.append(s, eave + rise)
    return np.array([[a, b, s], [a, s, r], [b, c, s], [c, d, r], [c, r, s], [d, a, r]])


def cars(mesh, spots, z, heading, paint, numbers, size=(4.6, 1.9)):
    """Car bodies and cabins; heading is from east, counter-clockwise."""
    heading = np.pi / 2 - np.asarray(heading)
    body, k = boxes(spots, size, heading, (np.asarray(z) + 0.25, np.asarray(z) + 0.95))
    mesh.add(body, CAR, np.repeat(paint, k, 0), PLAIN, np.repeat(numbers, k))
    cabin, k = boxes(spots, (0.52 * size[0], 0.88 * size[1]), heading, (np.asarray(z) + 0.95, np.asarray(z) + 1.5))
    mesh.add(cabin, CAR, np.repeat((np.asarray(paint) * 0.35).astype(np.uint8), k, 0), PLAIN, np.repeat(numbers, k))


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
            faces, _ = boxes([[x, y]], (length, width), [math.radians(heading)], (ground + low, ground + high))
            mesh.add(faces, label, paint, PLAIN, number)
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
            faces, _ = boxes([[x, y]], (length, width), [math.pi / 4], (z + low, z + high))
            mesh.add(faces, DRONE, (34, 36, 40), PLAIN, number)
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
    from .contingency import kestrel_py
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
