"""Shapes for KestrelBeam's landmarks: what a model is made of, and the file it is packed into.

A Model collects flat faces in metres: x east, y north and z up, from the middle of the city and from NAVD 88.
Outlines run counter-clockwise seen from above, and faces counter-clockwise seen from outside.
"""
from __future__ import annotations

import json
import math
import struct
import zlib
from contextlib import contextmanager

import mapbox_earcut
import numpy as np

STEP = 100  # stored positions are centimetres from the model's own middle, so a model spans up to 650 m
PAINT, GLOSS, GLASS, WINDOWS, TILES, PHOTO, LAMP, FABRIC, PLANKS, LATTICE, ROADWAY = range(11)

# name: (red, green, blue, kind, a, b, c, d). For GLASS and WINDOWS: metres between bays, metres between
# floors, and the share of each that is window. LAMP shines at night. LATTICE is a grid seen through: the size
# of its cells in metres and the share that is solid. ROADWAY is a bridge's deck, with the lanes of the road that runs over it.
MATERIALS = {
    "white": (232, 232, 228, PAINT), "cream": (222, 208, 180, PAINT), "stone": (196, 186, 168, PAINT), "sand": (206, 188, 156, PAINT),
    "concrete": (176, 174, 168, PAINT), "pale": (208, 206, 200, PAINT), "dark": (58, 60, 64, PAINT), "black": (28, 29, 31, PAINT),
    "steel": (150, 155, 160, GLOSS), "silver": (196, 200, 204, GLOSS), "gold": (206, 168, 84, GLOSS), "copper": (104, 156, 140, PAINT),
    "red": (178, 42, 36, PAINT), "orange": (214, 108, 40, PAINT), "yellow": (222, 184, 48, PAINT), "blue": (44, 82, 140, PAINT),
    "green": (54, 96, 66, PAINT), "brick": (142, 84, 66, PAINT), "wood": (138, 104, 70, PLANKS, 0.2), "teak": (170, 138, 98, PLANKS, 0.15),
    "tile": (176, 92, 62, TILES, 0.35), "asphalt": (74, 75, 78, PAINT), "grass": (78, 104, 58, PAINT), "sail": (240, 240, 236, FABRIC),
    "photo": (255, 255, 255, PHOTO), "lamp": (255, 236, 200, LAMP), "redlamp": (255, 70, 50, LAMP), "pane": (44, 56, 66, GLASS, 1.2, 1.4, 0.93, 0.93),
    "navy": (142, 150, 156, PAINT), "flightdeck": (86, 91, 95, PAINT), "rust": (120, 74, 52, PAINT), "water": (52, 120, 128, GLOSS),
    "bluetile": (38, 92, 150, GLOSS), "goldtile": (222, 170, 62, GLOSS), "lath": (138, 84, 62, LATTICE, 0.5, 0.62), "iron": (44, 44, 46, PAINT), "flag": (186, 60, 62, FABRIC), "pine": (52, 88, 50, PAINT), "redwood": (122, 70, 50, PAINT), "bronze": (92, 78, 56, GLOSS), "spray": (232, 242, 246, PAINT),
    "pond": (42, 66, 58, GLOSS), "bench": (176, 172, 160, PAINT), "southwest": (36, 72, 158, GLOSS), "delroof": (158, 66, 54, TILES, 0.3),
    "pradowall": (226, 210, 178, WINDOWS, 6.0, 5.6, 0.32, 0.5), "delwall": (240, 238, 232, WINDOWS, 3.4, 3.4, 0.42, 0.6), "shoreswall": (206, 200, 190, WINDOWS, 3.6, 2.95, 0.72, 0.76),
    "pink": (226, 160, 146, PAINT), "pinkwall": (226, 160, 146, WINDOWS, 3.4, 3.3, 0.36, 0.5), "templewall": (244, 244, 240, WINDOWS, 3.0, 9.0, 0.22, 0.72), "cottage": (150, 186, 200, WINDOWS, 2.6, 3.4, 0.36, 0.5),
    "rose": (184, 150, 138, PAINT), "sandpale": (214, 200, 180, PAINT), "terracotta": (190, 122, 92, PAINT), "greenlamp": (70, 255, 130, LAMP), "soffit": (255, 246, 226, LAMP),
    "louvre": (156, 158, 158, PLANKS, 0.5), "podium": (188, 180, 168, WINDOWS, 4.4, 4.6, 0.7, 0.62),
    "resident": (214, 210, 202, WINDOWS, 3.3, 3.05, 0.7, 0.68), "resident2": (190, 190, 188, WINDOWS, 2.9, 3.0, 0.74, 0.7), "tanresident": (206, 188, 162, WINDOWS, 3.4, 2.95, 0.6, 0.6),
    "granderose": (212, 190, 174, WINDOWS, 3.2, 3.1, 0.66, 0.66), "hotelwhite": (222, 220, 214, WINDOWS, 3.6, 3.1, 0.62, 0.58), "greytower": (172, 172, 170, WINDOWS, 2.4, 4.0, 0.66, 0.56),
    "stonetower": (196, 184, 164, WINDOWS, 2.6, 3.9, 0.5, 0.64), "oldstone": (208, 196, 172, WINDOWS, 3.2, 4.2, 0.5, 0.56), "oldcream": (224, 208, 178, WINDOWS, 3.1, 3.4, 0.4, 0.54),
    "blankwall": (198, 194, 186, WINDOWS, 5.5, 5.0, 0.24, 0.3), "slitwall": (178, 164, 146, WINDOWS, 1.8, 3.2, 0.16, 0.66), "courtstone": (206, 196, 178, WINDOWS, 5.0, 5.2, 0.6, 0.66),
    "rosegranite": (176, 144, 132, WINDOWS, 2.2, 3.9, 0.62, 0.6), "americaglass": (112, 134, 150, GLASS, 1.55, 3.9, 0.9, 0.62), "silverglass": (150, 166, 176, GLASS, 1.5, 3.9, 0.93, 0.66),
    "emeraldglass": (62, 104, 92, GLASS, 1.6, 3.4, 0.9, 0.7), "bluegreen": (92, 132, 144, GLASS, 1.6, 3.1, 0.93, 0.8), "sapphire": (52, 92, 148, GLASS, 1.6, 3.1, 0.93, 0.8),
    "bayblue": (78, 122, 160, GLASS, 1.7, 3.3, 0.94, 0.72), "palegate": (150, 176, 190, GLASS, 1.6, 3.3, 0.94, 0.8), "courtglass": (128, 152, 166, GLASS, 1.5, 4.6, 0.92, 0.82),
    "clearoffice": (120, 146, 158, GLASS, 1.5, 4.6, 0.93, 0.84), "darkglass": (52, 62, 72, GLASS, 1.5, 3.9, 0.92, 0.8), "blackglass": (30, 34, 40, GLASS, 1.5, 3.9, 0.94, 0.8),
    "bronzeglass": (92, 72, 56, GLASS, 1.5, 4.0, 0.93, 0.66), "goldglass": (168, 138, 84, GLASS, 1.5, 3.9, 0.93, 0.76), "copperglass": (86, 132, 122, GLASS, 2.4, 2.4, 0.95, 0.95),
    "mirror": (148, 140, 136, GLASS, 1.8, 3.05, 0.96, 0.74), "stucco": (226, 212, 186, PAINT), "stucco2": (204, 186, 156, PAINT), "gravel": (158, 154, 146, PAINT), "skin": (214, 168, 140, PAINT), "domeblue": (58, 104, 150, GLOSS),
    "turf": (72, 110, 54, PAINT), "turf2": (86, 126, 64, PAINT), "infield": (158, 104, 72, PAINT), "seats": (44, 62, 104, PAINT), "shingle": (112, 104, 96, TILES, 0.3),
    "countywall": (222, 210, 188, WINDOWS, 3.1, 4.1, 0.38, 0.62), "countytower": (222, 210, 188, WINDOWS, 2.6, 12.5, 0.36, 0.8), "metalwall": (184, 188, 190, WINDOWS, 6.0, 6.0, 0.5, 0.3),
    "silverwall": (206, 212, 216, GLASS, 3.0, 2.7, 0.9, 0.9), "shedwall": (210, 210, 204, WINDOWS, 7.3, 11.5, 0.6, 0.16), "hallwall": (206, 202, 192, WINDOWS, 8.0, 7.6, 0.5, 0.2),
    "greenglass": (92, 146, 138, GLASS, 1.5, 2.4, 0.9, 0.9), "shopglass": (70, 84, 90, GLASS, 3.0, 5.5, 0.93, 0.86), "clearglass": (120, 150, 160, GLASS, 1.6, 3.6, 0.92, 0.92),
    "lampglass": (255, 232, 180, LAMP), "librarywall": (204, 200, 190, WINDOWS, 5.2, 4.4, 0.72, 0.52), "mesh": (176, 184, 190, LATTICE, 0.9, 0.42), "sandwall": (208, 184, 146, WINDOWS, 4.6, 4.4, 0.42, 0.5),
    "brickwall": (146, 86, 66, WINDOWS, 3.9, 4.2, 0.5, 0.6), "screen": (70, 96, 150, LAMP), "shopwall": (206, 196, 176, WINDOWS, 3.2, 3.6, 0.6, 0.6),
    "mast": (176, 138, 92, PAINT), "ochre": (206, 166, 76, PAINT), "navyblue": (32, 48, 82, GLOSS), "court": (150, 62, 48, PAINT), "pool": (70, 168, 196, GLOSS),
    "ferry": (236, 234, 226, WINDOWS, 1.9, 3.8, 0.55, 0.42), "cabins": (238, 238, 234, WINDOWS, 3.2, 2.9, 0.8, 0.74), "railglass": (136, 168, 182, GLASS, 1.6, 1.1, 0.94, 0.9),
    "solar": (38, 46, 70, GLASS, 2.0, 1.4, 0.92, 0.9), "bridgeblue": (98, 134, 164, PAINT), "deckway": (152, 150, 144, PAINT), "bulbs": (246, 244, 236, LAMP), "gull": (204, 206, 204, PAINT), "ghost": (156, 164, 172, PAINT), "canopy": (40, 52, 62, GLOSS), "hull": (128, 136, 142, PAINT),
    "signalcase": (52, 50, 40, PAINT), "redlight": (236, 46, 34, LAMP), "amberlight": (96, 66, 20, PAINT), "greenlight": (24, 74, 58, PAINT),
    "signgreen": (22, 104, 68, PAINT), "stopred": (176, 30, 34, PAINT), "glassgreen": (96, 128, 118, GLOSS), "roadway": (112, 112, 110, ROADWAY),
}


def turned(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def circle(radius, n=24, x=0.0, y=0.0, start=0.0, end=360.0, ry=None):
    """Points on a circle or an arc of it, counter-clockwise from east, in degrees."""
    whole = abs(end - start) >= 360
    a = np.radians(np.linspace(start, end, n, endpoint=not whole))
    return np.column_stack([x + radius * np.cos(a), y + (ry or radius) * np.sin(a)])


def area(ring):
    x, y = np.asarray(ring, float)[:, :2].T
    return 0.5 * float(np.sum(x * np.roll(y, -1) - y * np.roll(x, -1)))


def ccw(ring):
    ring = np.asarray(ring, float)
    return ring if area(ring) > 0 else ring[::-1]


def shrink(ring, by):
    """The outline moved inwards by `by` metres (outwards if negative), corner by corner."""
    ring = ccw(ring)
    before, after = ring - np.roll(ring, 1, 0), np.roll(ring, -1, 0) - ring
    n1, n2 = (np.column_stack([-d[:, 1], d[:, 0]]) / np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None] for d in (before, after))
    miter = n1 + n2
    return ring + by * miter / np.maximum((miter * n1).sum(1), 0.35)[:, None]


class Shape:
    """Faces with a material and a level of detail: 0 is seen from anywhere, 1 from a kilometre or two, 2 from close by."""
    def __init__(self):
        self.runs, self.level, self.shift, self.turn = [], 0, np.zeros(3), np.eye(3)

    @contextmanager
    def at(self, x=0.0, y=0.0, z=0.0, turn=0.0, pitch=0.0, roll=0.0, scale=1.0):
        """Everything inside is placed there: turned by degrees counter-clockwise, then tipped nose-up and rolled."""
        old = self.shift, self.turn
        cp, sp, cr, sr = (f(math.radians(v)) for v in (pitch, roll) for f in (math.cos, math.sin))
        tip = np.array([[cp, 0, -sp], [0, 1, 0], [sp, 0, cp]]) @ np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
        self.shift, self.turn = old[0] + old[1] @ np.array([x, y, z], float), old[1] @ turned(turn) @ tip * scale
        yield self
        self.shift, self.turn = old

    @contextmanager
    def detail(self, level):
        old, self.level = self.level, max(self.level, level)
        yield self
        self.level = old

    def faces(self, corners, material, along=0.0, foot=None, smooth=False):
        """Quads (n, 4, 3); a triangle repeats its last corner. `along` is where along a wall each starts, for its windows,
        which count floors up from `foot`."""
        corners = np.asarray(corners, float).reshape(-1, 4, 3)
        if not len(corners):
            return
        if material not in MATERIALS:
            raise KeyError(material)
        placed = corners @ self.turn.T + self.shift
        along = np.broadcast_to(np.asarray(along, float), len(placed))
        while len(tall := np.flatnonzero(np.abs(placed[:, 3] - placed[:, 0]).max(axis=1) > 320)):  # more than the file can hold: a wall in two halves
            low, up = placed[tall].copy(), placed[tall].copy()
            low[:, 3] = up[:, 0] = (placed[tall, 0] + placed[tall, 3]) / 2
            low[:, 2] = up[:, 1] = (placed[tall, 1] + placed[tall, 2]) / 2
            placed, along = np.concatenate([np.delete(placed, tall, 0), low, up]), np.concatenate([np.delete(along, tall), along[tall], along[tall]])
        foot = float(placed[..., 2].min()) if foot is None else float(foot * self.turn[2, 2] + self.shift[2])
        self.runs.append((material, self.level, foot, smooth, placed, along.copy()))

    def triangles(self, corners, material, **options):
        corners = np.asarray(corners, float).reshape(-1, 3, 3)
        self.faces(np.concatenate([corners, corners[:, 2:]], 1), material, **options)

    def poly(self, points, material, holes=(), **options):
        """One flat face with any outline, counter-clockwise seen from its front, and holes in it."""
        loops = [np.asarray(points, float)] + [np.asarray(h, float) for h in holes]
        flat = np.concatenate(loops)
        normal = np.zeros(3)
        for a, b in zip(loops[0], np.roll(loops[0], -1, 0)):
            normal += np.cross(a, b)
        normal /= max(np.linalg.norm(normal), 1e-12)
        side = np.cross(normal, [0, 0, 1.0]) if abs(normal[2]) < 0.9 else np.array([1.0, 0, 0])
        side -= normal * side.dot(normal)
        side /= np.linalg.norm(side)
        up = np.cross(normal, side)
        spots = np.column_stack([flat @ side, flat @ up])
        index = mapbox_earcut.triangulate_float64(spots, np.cumsum([len(l) for l in loops]).astype(np.uint32)).reshape(-1, 3)
        tri = spots[index]
        d1, d2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        back = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0] < 0
        index[back] = index[back][:, ::-1]
        self.triangles(flat[index], material, **options)

    def flat(self, ring, z, material, holes=(), down=False):
        """A level surface: a roof, a deck or a floor."""
        lift = lambda r, up: np.column_stack([r if up != down else r[::-1], np.full(len(r), z)])
        self.poly(lift(ccw(ring), True), material, [lift(ccw(h), False) for h in holes])

    def loft(self, rings, material, smooth=False, closed=True, foot=None):
        """A skin over outlines of equal length, from the lowest to the highest: (n, 3) each."""
        rings = [np.asarray(r, float) for r in rings]
        run = np.linalg.norm(np.diff(rings[0][:, :2], axis=0, append=rings[0][:1, :2]), axis=1)
        along = np.concatenate([[0], np.cumsum(run)[:-1]])
        n = len(rings[0]) - (0 if closed else 1)
        for low, high in zip(rings, rings[1:]):
            nl, nh = np.roll(low, -1, 0), np.roll(high, -1, 0)
            self.faces(np.stack([low, nl, nh, high], 1)[:n], material, along[:n], foot, smooth)

    def prism(self, ring, z0, z1, wall, top=None, bottom=None, holes=(), smooth=False, foot=None):
        """Upright walls round an outline, with a roof in `top`."""
        ring = ccw(ring)
        lift = lambda r, z: np.column_stack([r, np.full(len(r), z)])
        self.loft([lift(ring, z0), lift(ring, z1)], wall, smooth, foot=foot)
        for hole in holes:
            hole = ccw(hole)[::-1]
            self.loft([lift(hole, z0), lift(hole, z1)], wall, smooth, foot=foot)
        if top:
            self.flat(ring, z1, top, holes)
        if bottom:
            self.flat(ring, z0, bottom, holes, down=True)

    def box(self, x0, x1, y0, y1, z0, z1, wall, top=None, bottom=None):
        self.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, wall, top or wall, bottom)

    def beam(self, a, b, wide, high, material):
        """A straight bar between two points, `high` measured upwards."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        ahead = b - a
        length = np.linalg.norm(ahead)
        if length < 1e-6:
            return
        ahead /= length
        side = np.cross(ahead, [0, 0, 1.0]) if abs(ahead[2]) < 0.999 else np.array([1.0, 0, 0])
        side *= 0.5 * wide / np.linalg.norm(side)
        up = np.cross(side, ahead)
        up *= 0.5 * high / np.linalg.norm(up)
        ends = [np.stack([p - side - up, p + side - up, p + side + up, p - side + up]) for p in (a, b)]
        near, far = ends
        sides = [np.stack([near[(k + 1) % 4], near[k], far[k], far[(k + 1) % 4]]) for k in range(4)]
        self.faces([*(s[::-1] for s in sides), near, far[::-1]], material)

    def tube(self, points, radius, material, sides=6, caps=False):
        """A round bar along a line of points; `radius` may be one for each."""
        points = np.asarray(points, float)
        radius = np.broadcast_to(np.asarray(radius, float), len(points))
        ahead = np.gradient(points, axis=0)
        ahead /= np.maximum(np.linalg.norm(ahead, axis=1), 1e-9)[:, None]
        helper = np.where((np.abs(ahead[:, 2]) < 0.95)[:, None], [0, 0, 1.0], [1.0, 0, 0])
        side = np.cross(ahead, helper)
        side /= np.linalg.norm(side, axis=1)[:, None]
        for k in range(1, len(side)):  # do not flip over where the line turns upright
            if side[k].dot(side[k - 1]) < 0:
                side[k] *= -1
        up = np.cross(side, ahead)
        a = 2 * np.pi * np.arange(sides) / sides
        rings = points[:, None] + radius[:, None, None] * (np.cos(a)[None, :, None] * side[:, None] + np.sin(a)[None, :, None] * up[:, None])
        after = np.roll(rings, -1, 1)
        self.faces(np.stack([rings[:-1], rings[1:], after[1:], after[:-1]], 2).reshape(-1, 4, 3), material, smooth=sides > 4)
        if caps:
            self.poly(rings[0], material)
            self.poly(rings[-1][::-1], material)

    def lathe(self, profile, material, n=20, x=0.0, y=0.0, start=0.0, end=360.0, smooth=True, foot=None):
        """A shape turned round an upright axis, from (radius, height) pairs, lowest first."""
        whole = abs(end - start) >= 360
        rings = [np.column_stack([circle(max(r, 1e-4), n, x, y, start, end), np.full(n, z)]) for r, z in profile]
        self.loft(rings, material, smooth, closed=whole, foot=foot)

    def dome(self, radius, high, z, material, n=24, x=0.0, y=0.0, steps=6):
        a = np.linspace(0, np.pi / 2, steps + 1)
        self.lathe([(radius * math.cos(t), z + high * math.sin(t)) for t in a], material, n, x, y)

    def wall(self, a, b, z0, z1, material, openings=(), pane="pane", deep=0.3, frame=None):
        """A wall from a to b, seen with a on the left, with openings (from, to, low, high, arched) in metres along it and
        up from z0: real holes with sides, and a pane set back in each (None leaves it open)."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        ahead = (b - a) / np.linalg.norm(b - a)
        out = np.array([ahead[1], -ahead[0]])
        put = lambda u, v, back=0.0: np.column_stack([a + np.outer(u, ahead) - out * back, np.asarray(v, float) + z0])
        length, holes = np.linalg.norm(b - a), []
        for left, right, low, high, arched in openings:
            u, v = [left, right], [low, low]
            if arched:
                r = (right - left) / 2
                t = np.linspace(0, np.pi, 9)
                u, v = [*u, *(left + r + r * np.cos(t))], [*v, *(high - r + r * np.sin(t))]
            else:
                u, v = [*u, right, left], [*v, high, high]
            holes.append((np.array(u, float), np.array(v, float)))
        self.poly(put(np.array([0, length, length, 0]), [0, 0, z1 - z0, z1 - z0]), material, [put(u, v)[::-1] for u, v in holes])
        for u, v in holes:
            front, back = put(u, v), put(u, v, deep)
            with self.detail(1):
                self.faces(np.stack([front, np.roll(front, -1, 0), np.roll(back, -1, 0), back], 1), frame or material)
            if pane:
                self.poly(back, pane)

    def rail(self, points, high, material, every=2.0, bars=2, thick=0.05):
        """A handrail along points that carry their own height."""
        points = np.asarray(points, float)
        with self.detail(2):
            for a, b in zip(points, points[1:]):
                n = max(1, round(np.linalg.norm(b - a) / every))
                for k in range(n + 1):
                    p = a + (b - a) * k / n
                    self.beam(p, p + [0, 0, high], thick, thick, material)
                for k in range(1, bars + 1):
                    self.beam(a + [0, 0, high * k / bars], b + [0, 0, high * k / bars], thick, thick, material)

    def gable(self, x0, x1, y0, y1, z, rise, material, ends=None, over=0.4):
        """A pitched roof with its ridge along x, over a rectangle."""
        m = (y0 + y1) / 2
        drop = rise * over / ((y1 - y0) / 2)
        a, b, c, d = (x0 - over, y0 - over, z - drop), (x1 + over, y0 - over, z - drop), (x1 + over, m, z + rise), (x0 - over, m, z + rise)
        e, f = (x1 + over, y1 + over, z - drop), (x0 - over, y1 + over, z - drop)
        self.faces([[a, b, c, d], [e, f, d, c], [b, a, d, c], [f, e, c, d]], material)
        if ends:
            self.triangles([[(x1, y0, z), (x1, y1, z), (x1, m, z + rise)], [(x0, y1, z), (x0, y0, z), (x0, m, z + rise)]], ends)

    def hip(self, x0, x1, y0, y1, z, rise, material, over=0.5):
        """A roof that slopes up from all four sides of a rectangle."""
        x0, x1, y0, y1 = x0 - over, x1 + over, y0 - over, y1 + over
        half = min(x1 - x0, y1 - y0) / 2
        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        r, s = ((x0 + half, ym, z + rise), (x1 - half, ym, z + rise)) if x1 - x0 >= y1 - y0 else ((xm, y0 + half, z + rise), (xm, y1 - half, z + rise))
        a, b, c, d = (x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)
        faces = [[a, b, s, r], [b, c, s, s], [c, d, r, s], [d, a, r, r]] if x1 - x0 >= y1 - y0 else [[a, b, r, r], [b, c, s, r], [c, d, s, s], [d, a, r, s]]
        self.faces(faces, material)


class Model(Shape):
    """One landmark. `kind` is what the drones' cameras call it: building, boat or bridge. The survey's own buildings and
    decks inside `clear` make way for it, `solid` blocks stand in for it in the simulator, and inside `wash` the aerial
    photo's own picture of it gives way to water."""
    def __init__(self, name, kind="building", clear=(), near=2500.0, wash=()):
        super().__init__()
        self.name, self.kind, self.clear, self.near = name, kind, [np.asarray(c, float) for c in clear], near
        self.wash = [np.asarray(c, float) for c in wash]
        self.solids, self.parts, self.placed = [], {}, []

    def solid(self, ring, z0, z1):
        ring = np.column_stack([ccw(ring), np.zeros(len(ring))]) @ self.turn.T + self.shift
        self.solids.append((ccw(ring[:, :2]), z0 + self.shift[2], z1 + self.shift[2]))

    def middle(self):
        """Its middle on the ground, (east, north)."""
        points = np.concatenate([r[4].reshape(-1, 3)[:, :2] for r in self.runs] or [np.array([p[1:3] for p in self.placed])])
        return (points.min(0) + points.max(0)) / 2

    def moved(self, east, north, turn=0.0):
        """The whole model, finished, somewhere else, and turned about its middle by some degrees."""
        middle = np.array([*self.middle(), 0.0])
        spin, to = turned(turn), middle + [east, north, 0.0]
        go = lambda points: (points - middle) @ spin.T + to
        flat = lambda ring: go(np.column_stack([ring[:, :2], np.zeros(len(ring))]))[:, :2]
        self.runs = [(material, level, foot, smooth, go(quads), along) for material, level, foot, smooth, quads, along in self.runs]
        self.placed = [(name, *go(np.array([x, y, z], float)), around + turn, scale) for name, x, y, z, around, scale in self.placed]
        self.solids = [(flat(ring), z0, z1) for ring, z0, z1 in self.solids]
        self.clear, self.wash = ([flat(ring) for ring in rings] for rings in (self.clear, self.wash))
        return self

    def part(self, name, build):
        """Something that comes many times: built once, by build(shape), round its own origin."""
        if name not in self.parts:
            shape = Shape()
            shape.level = self.level
            build(shape)
            self.parts[name] = shape
        return name

    def place(self, name, x, y, z, turn=0.0, scale=1.0):
        spot = self.turn @ np.array([x, y, z], float) + self.shift
        around = math.degrees(math.atan2(self.turn[1, 0], self.turn[0, 0]))
        self.placed.append((name, *spot, around + turn, scale))


def pack(models):
    """Every model in one compressed file: a JSON index, then columns of 16-bit words."""
    names = list(MATERIALS)
    index = {"step": STEP, "materials": [list(MATERIALS[n]) + [0] * (8 - len(MATERIALS[n])) for n in names], "models": []}
    columns = []

    def store(shape, middle):
        runs, corners, along = [], [], []
        # Coarse faces first, so that a distant view draws only the start of the list.
        for material, level, foot, smooth, quads, start in sorted(shape.runs, key=lambda r: r[1]):
            if runs and runs[-1][1:] == [names.index(material), level, round(foot - middle[2], 2), int(smooth)]:
                runs[-1][0] += len(quads)
            else:
                runs.append([len(quads), names.index(material), level, round(foot - middle[2], 2), int(smooth)])
            corners.append(quads - middle)
            along.append(start)
        words = np.rint(np.concatenate(corners) * STEP)
        if max(np.abs(words).max(), np.abs(words - words[:, :1]).max()) > 32767:
            raise ValueError(f"{shape.name if isinstance(shape, Model) else shape}: a model may reach 327 m from its middle, and a face from corner to corner; split it")
        words = words.astype(np.int16)
        columns.append(words[:, 0].T)  # the first corner, and the others as steps from it, which compress well
        columns.append((words[:, 1:] - words[:, :1]).reshape(len(words), 9).T)
        columns.append(np.rint(np.concatenate(along) * 20).astype(np.int64).astype(np.int16)[None])
        return runs

    for m in models:
        points = np.concatenate([r[4].reshape(-1, 3) for r in m.runs]) if m.runs else np.array([p[1:4] for p in m.placed])
        middle = np.round((points.min(0) + points.max(0)) / 2, 2)
        entry = {"name": m.name, "kind": m.kind, "middle": middle.tolist(), "near": m.near, "runs": store(m, middle) if m.runs else []}
        entry["parts"] = []
        order = {}
        for name, shape in m.parts.items():
            order[name] = len(order)
            entry["parts"].append(store(shape, np.zeros(3)))
        entry["placed"] = [[order[n], round(x - middle[0], 2), round(y - middle[1], 2), round(z - middle[2], 2), round(t, 2), round(s, 3)]
                           for n, x, y, z, t, s in m.placed]
        index["models"].append(entry)
    head = json.dumps(index, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    return zlib.compress(struct.pack("<I", len(head)) + head + b"".join(c.astype("<i2").tobytes() for c in columns), 9)
