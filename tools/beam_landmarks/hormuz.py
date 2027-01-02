"""Hormuz Sim's landmarks, from Bandar Abbas to Dubai. build_hormuz.py packs them into landmarks.bin. Places, outlines and most heights are the
map's or published figures. The ships, the aircraft at the gates and the containers are made up, as types and not as named ones."""
import math

import numpy as np
import shapely
import shapely.affinity

from . import kit, planes, skyline, wide, yard
from .airports import controltower, terminal
from .civic import parapet, rect
from .florida import highrise, smallest
from .havanaport import freighter, quaycrane, straddler
from .kit import Model, area, ccw, circle, shrink, turned
from .pieces import block, box_of, fine, halves

kit.MATERIALS.update({
    "burjglass": (158, 172, 184, kit.GLASS, 1.5, 3.3, 0.9, 0.72), "sailcloth": (240, 241, 238, kit.PAINT), "arabwall": (226, 230, 232, kit.WINDOWS, 3.4, 3.9, 0.5, 0.5),
    "atlantis": (222, 178, 150, kit.WINDOWS, 3.6, 3.4, 0.46, 0.56), "atlantisroof": (196, 138, 112, kit.PAINT), "royalwall": (216, 208, 194, kit.WINDOWS, 4.2, 3.6, 0.72, 0.66),
    "frameskin": (206, 168, 92, kit.WINDOWS, 2.6, 2.6, 0.4, 0.4), "museum": (182, 188, 194, kit.GLOSS), "script": (36, 42, 50, kit.GLASS, 9.0, 9.0, 0.99, 0.99), "waveglass": (92, 138, 168, kit.GLASS, 3.2, 3.5, 0.92, 0.7),
    "emirates": (168, 176, 182, kit.GLASS, 1.6, 3.9, 0.94, 0.6), "emred": (196, 30, 42, kit.GLOSS), "emgreen": (20, 110, 62, kit.GLOSS), "flyorange": (236, 126, 36, kit.GLOSS), "flyblue": (16, 82, 150, kit.GLOSS),
    "mosquegold": (212, 172, 84, kit.GLOSS), "mosqueteal": (64, 138, 140, kit.GLOSS), "mosquewhite": (236, 234, 226, kit.PAINT), "dhowwood": (126, 84, 52, kit.PLANKS, 0.4), "dhowdark": (82, 54, 36, kit.PAINT),
    "tankerred": (142, 52, 44, kit.PAINT), "tankerblack": (38, 42, 50, kit.PAINT), "shipblue": (36, 74, 122, kit.PAINT), "shipgreen": (40, 92, 78, kit.PAINT), "gasdome": (226, 226, 220, kit.GLOSS),
    "lattice": (212, 206, 190, kit.LATTICE, 6.0, 0.34), "fortwall": (176, 142, 108, kit.PAINT), "redfort": (152, 92, 66, kit.PAINT), "cunardblack": (28, 32, 42, kit.PAINT), "funnelred": (206, 60, 38, kit.PAINT),
})

LEVEL = lambda ring, z: np.column_stack([ring, np.full(len(ring), z)])
# What OpenStreetMap has of cranes, as [(latitude, longitude), ...] for each. build_hormuz.py fills it in.
CRANES = []


# Dubai.

def khalifa(city, x, y):
    """Burj Khalifa (2010), 828 m: three wings round a core, each shorter at every ninth of its height, in turn, and the spire."""
    shape = shapely.Polygon(city.outline(x, y, 1.0))
    c = np.array(shape.centroid.coords[0])
    reach = lambda d: shape.intersection(shapely.LineString([c, c + 200 * np.array([math.cos(math.radians(d)), math.sin(math.radians(d))])])).length
    first = max(range(0, 120, 3), key=lambda d: sum(reach(d + 120 * k) for k in range(3)))
    g = city.ground(*c)
    wing = lambda long, half, turn: (np.vstack([[(0, -half), (long - half, -half)], circle(half, 8, long - half, 0, -75, 75), [(long - half, half), (0, half)]]) @ turned(turn)[:2, :2].T) + c
    low, high = (Model(f"Burj Khalifa {part}", near=60000, clear=[ccw(np.asarray(shape.exterior.coords)[:-1])] if part == "lower" else []) for part in ("lower", "upper"))
    for w in range(3):
        turn, tops = first + 120 * w, [g] + [g + 78 + 19.2 * (3 * k + w) for k in range(9)]
        for k, (z0, z1) in enumerate(zip(tops, tops[1:])):
            ring = wing(50 - 4.3 * k, 9.6 - 0.28 * k, turn)
            for m, a, b in ((low, z0, min(z1, g + 405)), (high, max(z0, g + 405), z1)):
                if b > a:
                    m.prism(ring, a, b, "burjglass", "steel", foot=g)
                    m.solid(ring, a, b)
                    with m.detail(1):
                        skyline.fins(m, ring, a, b, 4.6, 0.35, "silver", 0.3)
    for z in (74, 152, 230, 308, 386):  # the floors with the machines
        for w in range(3):
            k = sum(z > 78 + 19.2 * (3 * j + w) for j in range(9))
            ring = shrink(wing(50 - 4.3 * k, 9.6 - 0.28 * k, first + 120 * w), -0.25)
            low.loft([LEVEL(ring, g + z - 4), LEVEL(ring, g + z + 3)], "steel")
    low.prism(circle(12.5, 18, *c, first), g, g + 405, "burjglass", foot=g, smooth=False)
    for r0, r1, z0, z1 in ((12.5, 12.0, 405, 598), (9.5, 9.0, 598, 636), (7.0, 6.4, 636, 676), (4.6, 4.0, 676, 714), (2.7, 2.2, 714, 760), (1.3, 0.35, 760, 826)):
        high.loft([LEVEL(circle(r0, 18, *c, first), g + z0), LEVEL(circle(r1, 18, *c, first), g + z1)], "burjglass" if z0 < 630 else "silver", z0 > 630, foot=g)
        high.flat(circle(r1, 18, *c, first), g + z1, "steel")
        high.solid(circle(max(r0, 1.5), 10, *c), g + z0, g + z1)
    high.lathe([(0.3, g + 826), (0.5, g + 827), (0.1, g + 828)], "redlamp", 8, *c)
    low.solid(circle(12.5, 10, *c), g, g + 405)
    podium = circle(62, 40, *c)
    low.prism(podium, g - 1, g + 5, "shopglass", "pale", foot=g)
    yield low
    yield high


def fountain(city, x, y):
    """The Dubai Fountain on the lake at the foot of Burj Khalifa, at play."""
    m, g = Model("Dubai Fountain", near=3500), 0.5 + city.ground(x, y)
    for k in range(46):
        a = k / 46 * 2 * math.pi
        u, v = x + 66 * math.sin(a), y + 24 * math.sin(2 * a)
        high = 16 + 34 * abs(math.sin(3 * a)) ** 2
        m.tube([(u, v, g - 0.5), (u, v, g + high * 0.7), (u, v, g + high)], [0.35, 0.6, 0.1], "spray", 5)
    for k in range(3):
        m.lathe([(0.8, g - 0.5), (1.3, g + 55), (0.2, g + 78)], "spray", 7, x - 20 + 20 * k, y)
    yield m


def arab(city, x, y):
    """Burj Al Arab (1999), 321 m: a sail of cloth between two wings that meet at the mast, on an island of its own."""
    ring = city.outline(x, y, 1.0)
    c, g = ring.mean(0), city.ground(x, y)
    m = Model("Burj Al Arab", near=40000, clear=[ccw(ring)])
    with m.at(*c, g, -37):
        m.prism(circle(62, 40, 6, 0), -6, 3, "sandpale", "deckway")
        front = lambda z: -30 + 74 * max(0.0, 1 - (z / 288) ** 2.3) ** 0.62
        half = lambda z: 4 + 0.47 * (front(z) + 30)
        zs = [3, 20, 45, 70, 95, 120, 145, 170, 195, 215, 232, 248, 262, 274, 282, 287]
        wing = lambda f: [np.array([(-30, f * 4, z), (front(z), f * half(z), z)][::f]) for z in zs]
        for f in (-1, 1):
            m.loft(wing(f), "arabwall", closed=False, foot=3)
        belly = lambda z: np.array([(front(z) + 0.42 * half(z) * math.cos(math.radians(a)), half(z) * math.sin(math.radians(a)), z) for a in np.linspace(-90, 90, 11)])
        m.loft([belly(z) for z in zs], "sailcloth", True, closed=False)
        m.loft([np.array([(-30, 4, z), (-30, -4, z)]) for z in zs], "waveglass", closed=False, foot=3)
        for z in range(24, 280, 20):  # the seams of the cloth
            with m.detail(1):
                m.tube([p + (0.15, 0, 0) for p in belly(z)], 0.35, "steel", 4)
        for f in (-1, 1):  # the frame outside
            m.tube([(front(z) + 1.0, f * (half(z) + 3.2), z) for z in zs], [1.9 - 0.06 * k for k in range(len(zs))], "white", 8)
            for z0, z1 in ((6, 78), (84, 152), (158, 218)):
                a, b = (front(z0) + 1, f * (half(z0) + 3), z0), (-31, f * 6, z1)
                m.beam(a, b, 2.2, 3.2, "white")
                m.beam((-31, f * 6, z0), (front(z1) + 1, f * (half(z1) + 3), z1), 1.2, 1.8, "white")
        m.tube([(-33, 0, 0), (-33, 0, 250), (-31, 0, 300), (-30, 0, 321)], [2.6, 2.2, 1.2, 0.4], "white", 10)
        m.lathe([(0.4, 320), (0.1, 321.5)], "redlamp", 6, -30, 0)
        m.box(-42, -30, -27, 27, 196, 203, "darkglass", "white", "white")  # the restaurant
        pad = front(212) + 15
        m.lathe([(3, 203), (12.2, 210), (12.2, 211.2)], "white", 28, pad, 0)
        m.flat(circle(12.2, 28, pad, 0), 211.2, "cranegreen")
        m.beam((front(200), -8, 200), (pad, -5, 208), 1.2, 1.6, "white")
        m.beam((front(200), 8, 200), (pad, 5, 208), 1.2, 1.6, "white")
        for z0, z1 in zip(zs[::3], zs[3::3] + [287]):
            m.solid([(-32, -5), (front(z0), -half(z0)), (front(z0) + 0.35 * half(z0), 0), (front(z0), half(z0)), (-32, 5)], z0, z1)
        m.solid(circle(2, 6, -32, 0), 0, 320)
        m.solid(circle(62, 20, 6, 0), -6, 3)
    yield m


def wavehotel(city, x, y):
    """Jumeirah Beach Hotel (1997): 275 m of blue glass in the shape of a breaking wave."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, deep = box_of(ring)
    g, m = city.ground(x, y), Model("Jumeirah Beach Hotel", near=15000, clear=[ccw(ring)])
    half = max(long, 180) / 2
    u = np.linspace(-half, half, 29)
    t = (u + half) / (2 * half)
    top = 34 + 70 * np.sin(np.pi * np.clip(t / 1.36, 0, 1)) ** 1.6
    mid = 9 * np.sin(2.4 * np.pi * (t - 0.2))
    with m.at(*c, g, turn):
        for k in range(len(u) - 1):
            a, b = (u[k], mid[k]), (u[k + 1], mid[k + 1])
            for f, wall in ((-1, "waveglass"), (1, "hotelwhite")):
                p, q = (a[0], a[1] + f * 9), (b[0], b[1] + f * 9)
                face = [(*p, 0), (*q, 0), (*q, top[k + 1]), (*p, top[k])]
                m.faces([face if f < 0 else [face[1], face[0], face[3], face[2]]], wall, u[k] + half, 0)
            m.faces([[(a[0], a[1] - 10.5, top[k] + 0.3), (b[0], b[1] - 10.5, top[k + 1] + 0.3), (b[0], b[1] + 9.5, top[k + 1] + 0.3), (a[0], a[1] + 9.5, top[k] + 0.3)]], "white")
            m.solid([(a[0], a[1] - 9), (b[0], b[1] - 9), (b[0], b[1] + 9), (a[0], a[1] + 9)], 0, float(max(top[k], top[k + 1])))
        for k, f in ((0, 1), (len(u) - 1, -1)):
            side = [(u[k], mid[k] + 9 * f, 0), (u[k], mid[k] - 9 * f, 0), (u[k], mid[k] - 9 * f, top[k]), (u[k], mid[k] + 9 * f, top[k])]
            m.faces([side], "hotelwhite")
    yield m


def palmhotel(city, x, y):
    """Atlantis, The Palm (2008): two wings of pink stone, joined high up over a pointed gate."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, _ = box_of(ring)
    g, m = city.ground(x, y), Model("Atlantis, The Palm", near=18000, clear=[ccw(ring)])
    u = long / 2
    with m.at(*c, g, turn):
        for f in (-1, 1):
            for a, b, high, deep in ((24, 74, 78, 14), (74, 102, 62, 13), (102, u, 44, 12)):
                x0, x1 = sorted((f * a, f * b))
                m.box(x0, x1, -deep, deep, -1, high, "atlantis", "atlantisroof")
                m.solid(rect(x0, x1, -deep, deep), -1, high)
                with m.detail(1):
                    m.box(x0, x1, -deep - 0.8, deep + 0.8, high - 1, high + 0.4, "sandpale")
            m.prism(circle(7.5, 12, f * 24, 0), -1, 92, "atlantis", foot=0)
            m.lathe([(8.4, 92), (8.0, 93), (6.6, 99), (3.4, 106), (0.5, 112), (0.1, 121)], "atlantisroof", 12, f * 24, 0)
            m.solid(circle(7.5, 8, f * 24, 0), 0, 106)
        # The gate: an arch of 32 m, 58 m tall.
        t = np.linspace(0, 1, 9)
        arch = [(-16, 0)] + [(-16 + 16 * (1 - (1 - s) ** 1.9), 30 + 28 * s) for s in t] + [(16 - 16 * (1 - (1 - s) ** 1.9), 30 + 28 * s) for s in t[::-1][1:]] + [(16, 0)]
        for v, f in ((-11, 1), (11, -1)):
            outer = [(-20, v, 0), (20, v, 0), (20, v, 86), (-20, v, 86)]
            inner_ = [(a, v, max(b, 0.01)) for a, b in arch]
            m.poly(outer[::f], "atlantis", [inner_[::-1][::f]])
        for (a, za), (b, zb) in zip(arch, arch[1:]):
            m.faces([[(a, -11, za), (a, 11, za), (b, 11, zb), (b, -11, zb)]], "sandpale")
        m.box(-20, 20, -11.5, 11.5, 86, 87, "sandpale", "atlantisroof")
        m.solid(rect(-20, 20, -11, 11), 58, 87)
        m.lathe([(4, 87), (3.2, 96), (0.3, 104)], "atlantisroof", 10)
    yield m


def royal(city, x, y):
    """Atlantis The Royal (2023): blocks of terraces piled up like bricks, with a pool on the bridge between them."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, _ = box_of(ring)
    g, m = city.ground(x, y), Model("Atlantis The Royal", near=20000, clear=[ccw(ring)])
    rng = np.random.default_rng(5)
    with m.at(*c, g, turn):
        for k, high in enumerate((112, 150, 185, 185, 146, 104)):
            u, z = (k - 2.5) * long / 6.4, 0.0
            while z < high:
                up, shift = float(rng.uniform(20, 31)), float(rng.uniform(-5, 5))
                z1 = min(high, z + up)
                x0, x1, y0, y1 = u - 21 + shift, u + 21 + shift, -14 + shift * 0.6, 14 + shift * 0.6
                m.box(x0, x1, y0, y1, z, z1 - 1.2, "royalwall", "pale", "pale")
                m.solid(rect(x0, x1, y0, y1), z, z1)
                for h in np.arange(z + 3.6, z1 - 2, 3.6):
                    with m.detail(1):
                        m.box(x0 - 1.4, x1 + 1.4, y0 - 1.4, y1 + 1.4, h - 0.25, h, "pale")
                z = z1
            m.flat(rect(u - 12, u + 12, -7, 7), high + 0.4, "pool")
        m.box(-long / 13, long / 13, -11, 11, 92, 104, "royalwall", "deckway", "pale")
        m.box(-long / 15, long / 15, -4, 4, 104, 104.3, "pool")
        m.solid(rect(-long / 13, long / 13, -11, 11), 92, 105)
    yield m


def frame(city, x, y):
    """The Dubai Frame (2018): 150 m tall and 95 m wide, in gold."""
    ring = city.outline(x, y, 0.5)
    c, turn, _, _ = box_of(ring)
    g, m = city.ground(x, y), Model("Dubai Frame", near=20000, clear=[ccw(ring)])
    with m.at(*c, g, turn):
        for x0, x1, z0, z1 in ((-47.5, -34, 0, 150), (34, 47.5, 0, 150), (-34, 34, 137, 150)):
            m.box(x0, x1, -4.6, 4.6, z0, z1, "frameskin", "gold", "gold")
            m.solid(rect(x0, x1, -4.6, 4.6), z0, z1)
        for v in (-4.75, 4.75):
            for a, b in (((-47.5, 0), (-47.5, 150)), ((47.5, 0), (47.5, 150)), ((-34, 0), (-34, 137)), ((34, 0), (34, 137)), ((-47.5, 150), (47.5, 150)), ((-34, 137), (34, 137))):
                m.beam((a[0], v, a[1]), (b[0], v, b[1]), 0.8, 0.8, "gold")
        with m.detail(1):  # the rings on its skin
            for v, f in ((-4.68, 1), (4.68, -1)):
                for u in (-40.7, 40.7):
                    for z in np.arange(8, 146, 13.0):
                        for r in (5.6, 3.2):
                            m.poly([(u + r * math.cos(a), v, z + r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)][::f], "goldtile" if r > 4 else "frameskin")
                            v += 0.02 * (1 if f < 0 else -1)
                        v = -4.68 if f > 0 else 4.68
        m.box(-52, 52, -13, 13, -1, 7, "clearoffice", "pale")
        m.solid(rect(-52, 52, -13, 13), -1, 7)
    yield m


def future(city, x, y):
    """The Museum of the Future (2022): a ring of steel 77 m tall on a green hill, whose windows are lines of Arabic script."""
    ring = city.outline(x, y, 1.0)
    c, turn, _, _ = box_of(ring)
    g, m = city.ground(x, y), Model("Museum of the Future", near=20000, clear=[ccw(ring)])
    at = lambda t, s, out=0.0: ((26 + (11.5 + 2.2 * math.sin(t) + out) * math.cos(s)) * math.cos(t) + 2, (15.5 + out) * math.sin(s), 45 + (19 + (11.8 - 1.6 * math.sin(t) + out) * math.cos(s)) * math.sin(t))
    with m.at(*c, g, turn):
        m.loft([[(a * math.cos(t), b * math.sin(t), z) for t in np.linspace(0, 2 * math.pi, 40, endpoint=False)] for a, b, z in ((58, 42, -1), (50, 36, 6), (38, 27, 12), (24, 18, 15.5), (8, 6, 16.5))], "turf", True)
        n, k = 48, 20
        t, s = np.linspace(0, 2 * math.pi, n + 1), np.linspace(0, 2 * math.pi, k + 1)
        m.faces([[at(t[i], s[j]), at(t[i + 1], s[j]), at(t[i + 1], s[j + 1]), at(t[i], s[j + 1])] for i in range(n) for j in range(k)], "museum", smooth=True)
        rng = np.random.default_rng(7)
        with m.detail(1):  # the script: strokes that run round the ring in lines
            for side in (1, -1):
                for lane in range(7):
                    s0, a = side * (math.pi * (0.2 + 0.1 * lane)), 0.0
                    while a < 2 * math.pi:
                        long, wide_ = rng.uniform(0.03, 0.16), rng.uniform(0.02, 0.075)
                        bend = rng.uniform(-0.06, 0.06)
                        q = [at(a, s0 - wide_, 0.07), at(a + long, s0 - wide_ + bend, 0.07), at(a + long, s0 + wide_ * 0.5 + bend, 0.07), at(a, s0 + wide_, 0.07)]
                        m.faces([q], "script")
                        if rng.random() < 0.4:
                            q = [at(a + long * 0.4, s0 - 0.15, 0.07), at(a + long * 0.4 + 0.025, s0 - 0.15, 0.07), at(a + long * 0.4 + 0.025, s0 + 0.1, 0.07), at(a + long * 0.4, s0 + 0.1, 0.07)]
                            m.faces([q], "script")
                        a += long + rng.uniform(0.02, 0.07)
        for a0 in np.linspace(0, 2 * math.pi, 13)[:-1]:
            u, _, z = at(a0 + 0.26, math.pi / 2)
            m.solid(rect(u - 10, u + 10, -14, 14), z - 10, z + 10)
        m.solid(circle(40, 16), -1, 14)
    yield m


def emirates(name, high, roof):
    """One of the Emirates Towers (2000): a three-sided shaft with a slanted top and a spire."""
    def build(city, x, y):
        ring = smallest(city, x, y)
        c, g = ring.mean(0), city.ground(x, y)
        m = Model(name, near=20000, clear=[ring])
        way = 90 if name.endswith("Office") else -90
        plan = np.concatenate([circle(6.5, 5, *(c + 24 * np.array([math.cos(math.radians(way + 120 * k)), math.sin(math.radians(way + 120 * k))])), way + 120 * k - 55, way + 120 * k + 55) for k in range(3)])
        m.prism(plan, g, g + roof, "emirates", foot=g)
        skyline.fins(m, plan, g + 8, g + roof, 5.2, 0.5, "silver", 0.35)
        tops = [g + roof + 46 * max(0.0, (p - c) @ np.array([math.cos(math.radians(way)), math.sin(math.radians(way))])) / 30 for p in plan]
        m.loft([LEVEL(plan, g + roof), np.column_stack([plan, tops])], "emirates", foot=g)
        m.poly(np.column_stack([plan, tops]), "silver")
        tip = c + 24 * np.array([math.cos(math.radians(way)), math.sin(math.radians(way))])
        m.tube([(*tip, g + roof + 30), (*tip, g + high)], [1.6, 0.25], "silver", 8)
        m.solid(plan, g, g + roof + 20)
        yield m
    return build


def cayan(city, x, y):
    """Cayan Tower (2013), 306 m: each floor is turned a little over the one below, a quarter of a turn in all."""
    ring = smallest(city, x, y)
    c, turn, _, _ = box_of(ring)
    g, m = city.ground(x, y), Model("Cayan Tower", near=20000, clear=[ring])
    plan = np.array([(-17, -12), (0, -16), (17, -12), (19, 0), (17, 12), (0, 16), (-17, 12), (-19, 0)], float)
    rings = [LEVEL(plan @ turned(turn + 90 * k / 44)[:2, :2].T + c, g + 300 * k / 44) for k in range(45)]
    m.loft(rings, "resident2", foot=g)
    m.flat(rings[-1][:, :2], g + 300, "gravel")
    m.loft([rings[-1], rings[-1] + (0, 0, 6)], "silver")
    with m.detail(1):
        for k in range(0, 8):
            m.tube([r[k] for r in rings[::2]], 0.5, "white", 5)
    for k in range(0, 44, 11):
        m.solid(circle(18, 10, *c), g + 300 * k / 44, g + 300 * (k + 11) / 44 + 6 * (k == 33))
    yield m


def aindubai(city, x, y):
    """Ain Dubai (2021) on Bluewaters Island, the tallest wheel there is: 250 m, with 48 cabins."""
    g, m = city.ground(x, y), Model("Ain Dubai", near=25000, clear=[circle(30, 12, x, y)])
    hub, r = 126.0, 119.0
    with m.at(x, y, g, -78.6):
        a = np.linspace(0, 2 * math.pi, 49)
        rim = lambda v, rad: [(rad * math.cos(t), v, hub + rad * math.sin(t)) for t in a]
        for v, rad in ((-3.6, r), (3.6, r), (0, r - 6.5)):
            m.tube(rim(v, rad), 0.85, "white", 7)
        for t in a[:-1]:
            o = lambda v, rad, d=0.0: (rad * math.cos(t + d), v, hub + rad * math.sin(t + d))
            m.beam(o(-3.6, r), o(3.6, r), 0.5, 0.5, "white")
            with m.detail(1):
                m.beam(o(-3.6, r), o(0, r - 6.5), 0.4, 0.4, "white")
                m.beam(o(3.6, r), o(0, r - 6.5, 0.065), 0.4, 0.4, "white")
                m.beam(o(0, r - 6.5), (4 * math.cos(t), -6, hub + 4 * math.sin(t)), 0.16, 0.16, "steel")
                m.beam(o(0, r - 6.5), (4 * math.cos(t), 6, hub + 4 * math.sin(t)), 0.16, 0.16, "steel")
            u, _, z = o(0, r + 2.9)
            m.lathe([(0.3, z - 2.1), (2.3, z - 1.2), (2.3, z + 1.2), (0.3, z + 2.1)], "silverglass", 8, u, 0)
        m.tube([(0, -11, hub), (0, 11, hub)], 4.2, "white", 14, True)
        for f in (-1, 1):
            for s in (-1, 1):
                m.tube([(s * 42, f * 34, 0), (s * 21, f * 22, hub * 0.52), (0, f * 10, hub)], [3.4, 3.0, 2.2], "white", 10)
                m.solid(circle(3.4, 6, s * 42, f * 34), 0, 40)
                m.solid(circle(3.4, 6, s * 21, f * 22), 40, 95)
        m.solid(rect(-6, 6, -11, 11), hub - 6, hub + 6)
        m.box(-60, 60, -24, 24, -1, 9, "shopglass", "pale")
        m.solid(rect(-60, 60, -24, 24), -1, 9)
    for k in range(48):
        t = (k + 0.5) / 48 * 2 * math.pi
        p = np.array([x, y]) + r * math.cos(t) * np.array([math.cos(math.radians(-78.6)), math.sin(math.radians(-78.6))])
        m.solid(circle(7.5, 6, *p), g + hub + r * math.sin(t) - 6, g + hub + r * math.sin(t) + 6)
    yield m


def zaabeel(city, x, y):
    """One Za'abeel (2024): two towers, and The Link, 230 m long, that lies across the road 100 m up."""
    a, b = (smallest(city, *city.spot(lat, lon)) for lat, lon in ((25.22744, 55.29142), (25.22732, 55.29254)))
    for name, ring, high in (("One Za'abeel Tower One", a, 305.0), ("One Za'abeel Tower Two", b, 235.0)):
        m, g = Model(name, near=20000, clear=[ring]), city.ground(*ring.mean(0))
        m.prism(ring, g, g + high, "silverglass", "steel", foot=g)
        skyline.fins(m, ring, g + 20, g + high, 3.2, 0.5, "silver", 0.3)
        parapet(m, ring, g + high, 2.0, "silver")
        m.solid(ring, g, g + high)
        yield m
    p, q = a.mean(0), b.mean(0)
    ahead = (q - p) / np.linalg.norm(q - p)
    g, m = city.ground(*p), Model("The Link", near=20000)
    with m.at(*p, g, math.degrees(math.atan2(ahead[1], ahead[0]))):
        m.box(-88, np.linalg.norm(q - p) + 30, -15, 15, 100, 126, "clearoffice", "deckway", "silver")
        m.box(-82, -20, -8, 8, 126, 126.4, "pool")
        for u in np.arange(-88, np.linalg.norm(q - p) + 20, 13.0):
            for v in (-15.2, 15.2):
                m.beam((u, v, 100), (u + 13, v, 126), 0.9, 0.9, "white")
                m.beam((u + 13, v, 100), (u, v, 126), 0.9, 0.9, "white")
        m.solid(rect(-88, np.linalg.norm(q - p) + 30, -15, 15), 100, 127)
    yield m


def joined(name, spots, high, low, top, facade="hotelwhite"):
    """Two towers with a bridge between them, from `low` to `top` metres up."""
    def build(city, x, y):
        rings = [smallest(city, *city.spot(*spot)) for spot in spots]
        m, g = Model(name, near=20000, clear=rings), city.ground(x, y)
        for ring, up in zip(rings, high):
            m.prism(ring, g, g + up, facade, "gravel", foot=g)
            skyline.balconies(m, ring, g + 12, g + up, 3.4)
            parapet(m, ring, g + up, 1.5, "white")
            m.solid(ring, g, g + up)
        p, q = (r.mean(0) for r in rings)
        long = np.linalg.norm(q - p)
        with m.at(*p, g, math.degrees(math.atan2(*(q - p)[::-1]))):
            m.box(-14, long + 14, -11, 11, low, top, "silverglass", "deckway", "white")
            m.box(0, long, -5, 5, top, top + 0.4, "pool")
            m.solid(rect(-14, long + 14, -11, 11), low, top + 1)
        yield m
    return build


def addressbeach(city, x, y):
    """Address Beach Resort (2020): a tower with a hole 50 m wide through it, and the highest pool of its kind on top."""
    ring = smallest(city, x, y)
    c, turn, long, deep = box_of(ring)
    g, m = city.ground(x, y), Model("Address Beach Resort", near=20000, clear=[ring])
    u, v = max(long, 96) / 2, min(max(deep, 30), 36) / 2
    with m.at(*c, g, turn):
        for x0, x1, z0, z1 in ((-u, -24, 0, 301), (24, u, 0, 301), (-24, 24, 0, 48), (-24, 24, 226, 301)):
            m.box(x0, x1, -v, v, z0, z1, "hotelwhite", "deckway", "pale")
            m.solid(rect(x0, x1, -v, v), z0, z1)
        for z in np.arange(8, 300, 7.2):
            with m.detail(1):
                for x0, x1 in ((-u, -24), (24, u)):
                    m.box(x0 - 1.2, x1 + 1.2, -v - 1.2, v + 1.2, z, z + 0.3, "pale")
        m.box(-u + 4, u - 4, -6, 6, 301, 301.6, "pool")
    yield m


def spired(kind):
    """What stands on a tower: a dome, a pyramid, a slant or a needle."""
    def top(m, ring, z):
        c, room = skyline.heart(ring)
        r = min(room, math.sqrt(area(ring)) * 0.46)
        if kind == "dome":
            m.lathe([(r, z), (r, z + 9), (r * 0.9, z + 10)], "silverglass", 20, *c, foot=z)
            m.dome(r * 0.88, r * 1.1, z + 10, "silver", 20, *c)
            m.tube([(*c, z + 10 + r), (*c, z + 34 + r)], [0.9, 0.15], "silver", 6)
        elif kind == "pyramid":
            base = shrink(ring, 1.0)
            m.loft([LEVEL(base, z), LEVEL(c + (base - c) * 0.72, z + 16), LEVEL(c + (base - c) * 0.03, z + 46)], "goldtile")
        elif kind == "ball":
            base = shrink(ring, 1.0)
            m.loft([LEVEL(base, z), LEVEL(c + (base - c) * 0.45, z + 24), LEVEL(c + (base - c) * 0.12, z + 40)], "silverglass", foot=z)
            m.lathe([(0.3, z + 39), (3.2, z + 41.5), (3.2, z + 44), (0.3, z + 46.5)], "goldtile", 12, *c)
            m.tube([(*c, z + 46), (*c, z + 58)], [0.5, 0.1], "silver", 6)
        elif kind == "slant":
            tops = z + 2 + 26 * (ring[:, 0] - ring[:, 0].min()) / max(1, np.ptp(ring[:, 0]))
            m.loft([LEVEL(ring, z), np.column_stack([ring, tops])], "silverglass", foot=z)
            m.poly(np.column_stack([ring, tops]), "silver")
        elif kind == "steps":
            for k, s in enumerate((0.82, 0.62, 0.42, 0.24)):
                m.prism(c + (ring - c) * s, z + 7 * k, z + 7 * (k + 1), "clearoffice", "pale", foot=z)
            m.tube([(*c, z + 28), (*c, z + 50)], [0.8, 0.12], "silver", 6)
        else:
            m.tube([(*c, z), (*c, z + 20), (*c, z + 52)], [1.6, 1.0, 0.15], "silver", 7)
        return m
    return top


def tower(name, high, facade, crown=None, base="podium", **how):
    """A tower on its mapped outline at its published height, with a crown of its own."""
    plain = highrise(name, high, facade, base, how)

    def build(city, x, y):
        for m in plain(city, x, y):
            m.near = 22000
            if crown:
                ring = smallest(city, x, y)
                spired(crown)(m, ring, min(city.ground(*p) for p in ring) + high)
            yield m
    return build


def opera(city, x, y):
    """Dubai Opera (2016): glass in the shape of a dhow's hull."""
    ring = fine(ccw(city.outline(x, y, 1.0)), 40)
    c, turn, long, deep = box_of(ring)
    g, m = city.ground(x, y), Model("Dubai Opera", near=8000, clear=[ring])
    with m.at(*c, g, turn):
        line = lambda k, z: np.array([(u * k, v * k, z) for u, v in ((-long / 2, -deep * 0.3), (long * 0.1, -deep / 2), (long * 0.38, -deep * 0.3), (long * 0.56, 0), (long * 0.38, deep * 0.3), (long * 0.1, deep / 2), (-long / 2, deep * 0.3))])
        m.loft([line(0.86, 0), line(0.95, 16), line(1.04, 31)], "clearoffice", foot=0)
        m.poly(line(1.06, 32) + np.column_stack([np.zeros((7, 2)), [0, 2, 7, 11, 7, 2, 0]]), "white")
        m.loft([line(1.04, 31), line(1.06, 32) + np.column_stack([np.zeros((7, 2)), [0, 2, 7, 11, 7, 2, 0]])], "white")
        m.solid(line(1.0, 0)[:, :2], 0, 34)
    yield m


def skislope(city, x, y):
    """Ski Dubai (2005): the slope in its tube over the Mall of the Emirates."""
    g, m = city.ground(x, y), Model("Ski Dubai", near=12000)
    with m.at(x, y, g, 149):
        for a, b, z0, z1 in ((-150, -10, 24, 34), (-10, 130, 34, 86), (130, 178, 86, 86)):
            half = 24
            low, top = (z0 - 8, z1 - 8), (z0 + 12, z1 + 12)
            p = lambda u, v, z: (u, v, z)
            m.faces([[p(a, -half, low[0]), p(b, -half, low[1]), p(b, -half, top[0] + z1 - z0), p(a, -half, top[0])], [p(b, half, low[1]), p(a, half, low[0]), p(a, half, top[0]), p(b, half, top[1])],
                     [p(a, -half, top[0]), p(b, -half, top[1]), p(b, half, top[1]), p(a, half, top[0])], [p(a, half, low[0]), p(b, half, low[1]), p(b, -half, low[1]), p(a, -half, low[0])]], "silver")
            n = 6
            for k in range(n):
                s0, s1 = k / n, (k + 1) / n
                m.solid(rect(a + (b - a) * s0, a + (b - a) * s1, -half, half), low[0] + (low[1] - low[0]) * s0, top[0] + (top[1] - top[0]) * s1)
        m.faces([[(178, -24, 78), (178, 24, 78), (178, 24, 98), (178, -24, 98)], [(-150, 24, 16), (-150, -24, 16), (-150, -24, 36), (-150, 24, 36)]], "silver")
        for u in (40, 90, 140, 168):
            for v in (-18, 18):
                m.beam((u, v, 0), (u, v, 26 + 52 * min(1, max(0, (u + 10) / 140))), 2.4, 2.4, "concrete")
    yield m


def meydan(city, x, y):
    """Meydan (2010): a mile of stands beside the racecourse under a roof like a crescent moon."""
    ring = ccw(city.outline(x, y, 2.0))
    c, turn, long, deep = box_of(ring)
    g = city.ground(x, y)
    parts = 4
    for k in range(parts):
        a, b = -long / 2 + long * k / parts, -long / 2 + long * (k + 1) / parts
        m = Model(f"Meydan Grandstand {k + 1}", near=12000, clear=[ring] if not k else [])
        with m.at(*c, g, turn):
            m.box(a, b, -12, 30, -1, 27, "clearoffice", "gravel")
            m.solid(rect(a, b, -12, 30), -1, 27)
            u = np.linspace(a, b, 9)
            lift = lambda s: 44 + 14 * math.cos(math.pi * s / long)
            reach = lambda s: -34 - 26 * math.cos(math.pi * s / long)
            for p, q in zip(u, u[1:]):
                top = [(p, reach(p), lift(p) + 6), (q, reach(q), lift(q) + 6), (q, 30, lift(q) - 6), (p, 30, lift(p) - 6)]
                m.faces([top, [(x_, y_, z_ - 1.6) for x_, y_, z_ in top[::-1]]], "silver")
                m.faces([[(p, reach(p), lift(p) + 4.4), (q, reach(q), lift(q) + 4.4), (q, reach(q), lift(q) + 6), (p, reach(p), lift(p) + 6)]], "white")
                m.beam((p, 26, 0), (p, 26, lift(p) - 7), 1.4, 1.4, "white")
                m.solid([(p, reach(p)), (q, reach(q)), (q, 30), (p, 30)], lift(p) - 7, lift(p) + 6)
        yield m


def wasl(city, x, y):
    """Al Wasl Dome (2021) at Expo City: a lattice of steel 130 m across and 67 m high over the square."""
    g, m = city.ground(x, y), Model("Al Wasl Dome", near=12000, clear=[ccw(city.outline(x, y, 1.0))])
    turns = np.linspace(0, math.pi / 2, 9)
    rows = [LEVEL(circle(65 * math.cos(0.1 + 0.9 * t) ** 0.8, 36, x, y), g + 6 + 61 * math.sin(t)) for t in turns]
    m.loft(rows, "lattice")
    m.loft([r[::-1] for r in rows], "lattice")
    for k in range(0, 36, 3):
        m.tube([r[k] for r in rows], 0.9, "gold", 6)
    for r in rows[::2]:
        m.tube(np.vstack([r, r[:1]]), 0.6, "gold", 5)
    for k in range(12):
        p = circle(64, 12, x, y)[k]
        m.beam((*p, g), (*p, g + 8), 1.6, 1.6, "gold")
    m.solid(circle(12, 8, x, y), g + 62, g + 68)
    yield m


def liner(city, x, y):
    """Queen Elizabeth 2 (1967), 294 m, a hotel at Port Rashid since 2018."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, deep = box_of(ring)
    m = Model("Queen Elizabeth 2", "boat", near=12000, clear=[ccw(ring)], wash=[ccw(shrink(ring, -4))])
    with m.at(*c, 0.0, turn):
        a, b = 146.5, 16.0
        line = lambda k, z, bow=0.0: np.array([(-a * k, -b * 0.6 * k, z), (-a * 0.8, -b * k, z), (a * 0.5, -b * k, z), (a * 0.82, -b * 0.55 * k, z), (a * k + bow, 0, z), (a * 0.82, b * 0.55 * k, z), (a * 0.5, b * k, z), (-a * 0.8, b * k, z), (-a * k, b * 0.6 * k, z)])
        m.loft([line(0.9, -2), line(0.97, 4, 2), line(1.0, 15, 5)], "cunardblack")
        m.flat(line(1.0, 15, 5)[:, :2], 15, "teak")
        for x0, x1, z0, z1, half in ((-118, 96, 15, 24, 15), (-104, 84, 24, 30, 14), (-84, 72, 30, 35, 12), (48, 70, 35, 40, 12)):
            m.box(x0, x1, -half, half, z0, z1, "cabins", "deckway")
            m.solid(rect(x0, x1, -half, half), z0, z1)
        m.loft([[(-28 + u, v, z) for u, v in ((-11, -5), (11, -4), (13, 0), (11, 4), (-11, 5))] for z in (35, 50)], "funnelred")
        m.box(-34, -14, -4, 4, 50, 54, "black")
        m.tube([(58, 0, 40), (58, 0, 58)], [0.9, 0.3], "white", 6)
        for f in (-1, 1):
            for u in range(-70, 60, 14):
                m.box(u, u + 9, f * 15 - 1.4, f * 15 + 1.4, 25, 28, "lifeboat")
        m.solid(line(1.0, 0)[:, :2], -2, 15)
    yield m


# The airports.

def superjumbo(s):
    """An A380, 73 m long and 80 m across, with two decks and four engines."""
    planes.jet(s, 72.7, 79.8, 3.95, "jetwhite", None, "emred", "jetwhite", power=1.75, winglet="small", swept=0.62, aft=("jetwhite",))
    flagged(s, 72.7, 3.95)
    for f in (-1, 1):
        s.tube([(-5.2, f * 25.4, 4.3), (-2.0, f * 25.4, 4.2), (0.4, f * 25.4, 4.2)], [0.9, 1.7, 1.6], "jetwhite", 12)
        s.poly([(0.42, f * 25.4 + 1.5 * math.cos(a), 4.2 + 1.5 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 12, endpoint=False)], "black")
        with s.detail(1):
            s.box(-22, 22, f * 3.5 - 0.5, f * 3.5 + 0.5, 7.9, 8.35, "pane")


def flagged(s, long, r):
    """The flag on the fin: green, white and black behind the red."""
    c, root = 1.5 + r, -long / 2 + 1.2 * r
    fin = 0.165 * long
    for f in (-1, 1):
        for low, high, paint in ((0.66, 0.98, "emgreen"), (0.36, 0.66, "jetwhite"), (0.08, 0.36, "black")):
            row = []
            for h in (low, high):
                z = c + 0.62 * r + (fin + 0.3 * r) * h
                x0, x1 = root + 0.17 * long - 0.135 * long * h, root - 0.01 * long - 0.04 * long * h
                row.append([(x0 + (x1 - x0) * 0.34, f * 0.34, z), (x1, f * 0.22, z)])
            q = [row[0][0], row[0][1], row[1][1], row[1][0]]
            s.faces([q[::-f]], paint)


def triple(s):
    """A 777-300ER, 74 m long."""
    planes.jet(s, 73.9, 64.8, 3.1, "jetwhite", None, "emred", "jetwhite", power=1.85, winglet=None, swept=0.66)
    flagged(s, 73.9, 3.1)


planes.EVERY.update({
    "superjumbo": superjumbo, "triple": triple, "flydubai": lambda s: planes.jet(s, 39.5, 35.8, 1.88, "jetwhite", None, "flyorange", "flyblue", winglet="split", aft=("flyblue", "flyblue")),
    "arabia": lambda s: planes.jet(s, 37.6, 35.8, 1.98, "jetwhite", None, "red", "silver", winglet="up"), "cargo": lambda s: planes.jet(s, 63.7, 64.8, 3.1, "jetwhite", None, "emred", "jetwhite", power=1.85, winglet=None, swept=0.66)})
planes.REACH.update({"superjumbo": (36, 40), "triple": (37, 32), "flydubai": (20, 18), "arabia": (19, 18), "cargo": (32, 32)})


def gates(city):
    """An airliner at most of the mapped gates, its nose to the building. The biggest stand at the biggest buildings."""
    from build_beam_city import HEIGHT, WIDTH, overture
    found, m, rng = [], None, np.random.default_rng(11)
    for row in overture("infrastructure"):
        if row["class"] != "airport_gate":
            continue
        p = np.array(row["shape"].centroid.coords[0]) * (1, -1) + (-WIDTH / 2, HEIGHT / 2)
        if np.abs(p).max() > WIDTH / 2 - 60:
            continue
        ring = city.outline(*p, 1.0)
        shape = shapely.Polygon(ring)
        if shape.area < 2500 or shape.distance(shapely.Point(p)) > 90:
            continue
        edges = [e for e in skyline.edges(ring, 8)]
        if not edges:
            continue
        a, b, ahead, out, long = min(edges, key=lambda e: shapely.LineString([e[0], e[1]]).distance(shapely.Point(p)))
        foot = a + ahead * np.clip((p - a) @ ahead, 0, long)
        kinds = ("superjumbo", "triple", "triple") if shape.area > 50000 else ("flydubai", "flydubai", "arabia", "triple") if shape.area > 20000 else ("arabia", "flydubai")
        for kind in rng.permutation(kinds).tolist() + ["flydubai"]:
            reach, half = planes.REACH[kind]
            at = foot + out * (reach + 9)
            body = shapely.box(-reach, -half, reach, half)
            body = shapely.affinity.translate(shapely.affinity.rotate(body, math.degrees(math.atan2(*-out[::-1])), origin=(0, 0)), *at)
            if rng.random() < 0.9 and not any(body.buffer(4).intersects(o) for o in found) and not shape.intersects(body) and city.ground(*at) > 0.5:
                if m is None or len(m.placed) > 24 or math.dist(at, m.home) > 420:
                    if m:
                        yield m
                    m = Model(f"Airliners {len(found)}", near=6000)
                    m.home = at
                planes.park(m, city, kind, *map(float, at), math.degrees(math.atan2(*-out[::-1])))
                found.append(body)
                break
    if m:
        yield m


def concourse(name, high, roof="silver", glass="clearoffice"):
    """One of Dubai International's long halls: glass under a roof that curves from side to side."""
    def build(city, x, y):
        ring = ccw(city.outline(x, y, 2.0))
        c, turn, long, _ = box_of(ring)
        g, pieces, spin = city.ground(x, y), max(1, math.ceil(long / 420)), turned(turn)[:2, :2]
        flat = (ring - c) @ spin
        shape = shapely.make_valid(shapely.Polygon(flat))
        for k in range(pieces):
            a, b = -long / 2 + long * k / pieces, -long / 2 + long * (k + 1) / pieces
            m = Model(f"{name} {k + 1}" if pieces > 1 else name, near=9000, clear=[ring] if not k else [])
            n = max(4, round((b - a) / 14))
            us, sides = np.linspace(a, b, n + 1), []
            for u in us:
                cut = shape.intersection(shapely.LineString([(np.clip(u, -long / 2 + 1, long / 2 - 1), -400), (np.clip(u, -long / 2 + 1, long / 2 - 1), 400)]))
                sides.append((cut.bounds[1], cut.bounds[3]) if not cut.is_empty else (-5, 5))
            with m.at(*c, g, turn):
                for (u0, (l0, h0)), (u1, (l1, h1)) in zip(zip(us, sides), zip(us[1:], sides[1:])):
                    m.faces([[(u0, l0, 0), (u1, l1, 0), (u1, l1, high * 0.55), (u0, l0, high * 0.55)], [(u1, h1, 0), (u0, h0, 0), (u0, h0, high * 0.55), (u1, h1, high * 0.55)]], glass, u0 + long, 0)
                    s = np.linspace(-1, 1, 9)
                    lift = high * 0.55 + high * 0.45 * np.sqrt(np.clip(1 - s ** 2, 0, 1)) + 0.4
                    at = lambda u, l, h: [(u, (l + h) / 2 + (h - l) / 2 * 1.05 * t, z) for t, z in zip(s, lift)]
                    p, q = at(u0, l0, h0), at(u1, l1, h1)
                    m.faces([[p[i], q[i], q[i + 1], p[i + 1]] for i in range(8)], roof, smooth=True)
                    m.solid([(u0, l0), (u1, l1), (u1, h1), (u0, h0)], 0, high * 0.9)
                for u, (l, h), f in ((us[0], sides[0], -1), (us[-1], sides[-1], 1)):
                    if (f < 0 and k == 0) or (f > 0 and k == pieces - 1):
                        end = [(u, l, 0), (u, h, 0)] + [(u, (l + h) / 2 + (h - l) / 2 * t, z) for t, z in zip(s[::-1], lift[::-1])]
                        m.poly(end[::f], glass)
            yield m
    return build


def hall(name, high, roof="whiteroof"):
    def build(city, x, y):
        m = Model(name, near=8000)
        terminal(m, city, city.outline(x, y, 1.5), high, roof)
        yield m
    return build


def atc(name, high):
    def build(city, x, y):
        m = Model(name, near=9000, clear=[circle(9, 10, x, y)])
        controltower(m, x, y, city.ground(x, y), high, 6.0, "white", 12)
        yield m
    return build


def hangars(city, x, y):
    """Emirates' hangars, of 110 m each, and aircraft on the stands before them."""
    for k, (lat, lon) in enumerate(((25.25544, 55.37987), (25.25633, 55.38047), (25.25456, 55.37923), (25.25244, 55.38295), (25.25400, 55.38015), (25.25297, 55.38202), (25.25348, 55.38109), (25.25361, 55.38539))):
        u, v = city.spot(lat, lon)
        m = Model(f"Emirates hangar {k + 1}", near=6000)
        ring = ccw(city.outline(u, v, 1.5))
        c, turn, long, deep = box_of(ring)
        g = city.ground(u, v)
        m.clear.append(ring)
        with m.at(*c, g, turn):
            m.box(-long / 2, long / 2, -deep / 2, deep / 2, -0.5, 26, "metalwall", "silver")
            m.gable(-long / 2, long / 2, -deep / 2, deep / 2, 26, 7, "silver", "metalwall", 1.0)
            m.solid(rect(-long / 2, long / 2, -deep / 2, deep / 2), -0.5, 31)
        yield m


# What comes many times.

def minaret(s):
    """A minaret of 30 m."""
    s.prism(rect(-1.7, 1.7, -1.7, 1.7), 0, 9, "mosquewhite", "mosquewhite")
    s.prism(circle(1.45, 8), 9, 21, "mosquewhite", "mosquewhite")
    s.prism(circle(2.3, 8), 20.2, 21, "mosquewhite", "mosquewhite", "mosquewhite")
    s.prism(circle(1.0, 8), 21, 26, "mosquewhite", "mosquewhite")
    s.lathe([(1.5, 26), (1.3, 27.4), (0.5, 29), (0.1, 30.6)], "mosquewhite", 8)
    with s.detail(1):
        s.rail([(*p, 21) for p in np.vstack([circle(2.2, 8), circle(2.2, 8)[:1]])], 1.0, "mosquewhite", 1.7, 1)


def cupola(paint):
    """A dome 2 m across its drum, to be scaled."""
    def build(s):
        s.lathe([(1.06, 0), (1.06, 0.34), (1.0, 0.36)], "mosquewhite", 14)
        s.lathe([(1.0, 0.36), (1.1, 0.62), (1.0, 0.98), (0.7, 1.32), (0.3, 1.52), (0.03, 1.66)], paint, 14)
        s.tube([(0, 0, 1.6), (0, 0, 2.0)], [0.03, 0.01], "mosquegold", 5)
    return build


DOMES = {"white": cupola("mosquewhite"), "gold": cupola("mosquegold"), "teal": cupola("mosqueteal")}


def mosques(city):
    """Domes and a minaret or two on every building that the map calls a mosque. Which has which is made up."""
    from build_beam_city import HEIGHT, WIDTH, overture
    groups = {}
    for row in overture("building"):
        if row["class"] == "mosque" and row["shape"].area > 90:
            shape = max(shapely.get_parts(row["shape"]), key=shapely.area)
            ring = np.asarray(shape.exterior.coords)[:-1] * (1, -1) + (-WIDTH / 2, HEIGHT / 2)
            c = np.array(shape.representative_point().coords[0]) * (1, -1) + (-WIDTH / 2, HEIGHT / 2)
            if np.abs(c).max() < WIDTH / 2:
                groups.setdefault((c[0] // 800, c[1] // 800), []).append((ccw(ring), c, shape.area))
    for k, some in enumerate(groups.values()):
        m = Model(f"Mosques {k + 1}", near=5000)
        for ring, c, size in some:
            tops = [z1 for _, _, z1 in city.parts(*c)]
            if not tops:
                continue
            middle, turn, long, deep = box_of(ring)
            z, g, seed = max(tops), city.ground(*c), int(abs(c[0]) * 3 + abs(c[1]))
            if z - g > 24:  # a room for prayer in a tower
                continue
            paint = ("white", "white", "gold", "teal")[seed % 4]
            r = min(13.0, 0.24 * min(long, deep))
            m.place(m.part(paint, DOMES[paint]), *c, z - 0.1, turn, r)
            if size > 500:
                u = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
                for f in (-1, 1):
                    p = c + u * f * (long * 0.3)
                    if shapely.Polygon(ring).buffer(-r * 0.4).contains(shapely.Point(p)):
                        m.place(m.part(paint, DOMES[paint]), *p, z - 0.1, turn, r * 0.45)
            corners = sorted(ring, key=lambda p: -np.linalg.norm(p - c))[:2 if size > 700 else 1]
            for p in corners:
                q = p + (c - p) / max(1, np.linalg.norm(c - p)) * 2.2
                m.place(m.part("minaret", minaret), *q, g, turn, float(np.clip(0.62 + size / 2600, 0.7, 1.7)))
                m.solid(circle(1.6, 6, *q), g, g + 20)
        if m.placed:
            yield m


def tankfarm(city):
    """Every storage tank on the map, a model for each group of them."""
    from build_beam_city import HEIGHT, WIDTH, overture
    groups = {}
    for row in overture("infrastructure"):
        if row["class"] == "storage_tank" and row["shape"].geom_type == "Polygon":
            x0, y0, x1, y1 = row["shape"].bounds
            x, y, r = (x0 + x1) / 2 - WIDTH / 2, HEIGHT / 2 - (y0 + y1) / 2, (x1 - x0 + y1 - y0) / 4
            if max(abs(x), abs(y)) < WIDTH / 2 and r > 2:
                groups.setdefault((x // 400, y // 400), []).append((x, y, r, float(np.clip(r * 0.62, 7, 21))))
    for k, some in enumerate(groups.values()):
        m = Model(f"Tank farm {k + 1}", near=5000, clear=[circle(r + 0.5, 20, x, y) for x, y, r, _ in some])
        for x, y, r, high in some:
            yard.storage(m, x, y, city.ground(x, y), r, high, "tankwhite" if int(x + y) % 5 else "stucco", r > 6)
        yield m


def boxes(seed):
    """A block of stacked containers, 39 by 15 m."""
    def build(s):
        rng = np.random.default_rng(seed)
        for i in range(3):
            for j in range(6):
                for t in range(int(rng.integers(1, 5))):
                    paint = ("boxred", "boxblue", "boxgreen", "boxtan", "boxgrey", "white")[rng.integers(6)]
                    s.box(-19.3 + 13 * i, -7.1 + 13 * i, -7.6 + 2.55 * j, -5.2 + 2.55 * j, 2.6 * t, 2.55 + 2.6 * t, paint)
    return build


def boxship(m, long=320.0, wide_=48.0, hull="shipblue", seed=1):
    """A container ship: her bays are drawn in blocks, as there are thousands of boxes."""
    rng, a, b = np.random.default_rng(seed), long / 2, wide_ / 2
    line = lambda k, z, bow=0.0: np.array([(-a, -b * 0.8 * k, z), (-a * 0.86, -b * k, z), (a * 0.62, -b * k, z), (a * 0.86, -b * 0.55 * k, z), (a + bow, 0, z), (a * 0.86, b * 0.55 * k, z), (a * 0.62, b * k, z), (-a * 0.86, b * k, z), (-a, b * 0.8 * k, z)])
    m.loft([line(0.9, -2), line(0.96, 2)], "tankerred")
    m.loft([line(0.96, 2), line(1.0, 15, 6)], hull)
    m.poly(line(1.0, 15, 6), "deckgrey")
    m.solid(line(1.0, 0)[:, :2], -2, 15)
    bays = int(long * 0.84 / 14.5)
    for k in range(bays):
        x0 = -a * 0.9 + 14.5 * k
        if k in (bays // 4, bays * 2 // 3):  # the funnel, and the bridge
            high = 46 if k > bays // 2 else 38
            m.box(x0, x0 + 11, -b * (0.98 if high > 40 else 0.5), b * (0.98 if high > 40 else 0.5), 15, high, "cabins", "deckgrey")
            m.box(x0 + 3, x0 + 8, -4, 4, high, high + 8, "white" if high > 40 else hull)
            m.solid(rect(x0, x0 + 11, -b, b), 15, high)
            continue
        half = b * (0.97 if x0 < a * 0.5 else 0.97 - 1.1 * (x0 / a - 0.5))
        rows = 5
        for r in range(rows):
            y0, y1 = -half + 2 * half * r / rows, -half + 2 * half * (r + 1) / rows
            z = 16.5
            for _ in range(int(rng.integers(1, 4))):
                up = 2.6 * int(rng.integers(1, 3))
                m.box(x0, x0 + 12.4, y0 + 0.1, y1 - 0.1, z, z + up, ("boxred", "boxblue", "boxgreen", "boxtan", "boxgrey", "white", "orange")[rng.integers(7)])
                z += up
        m.solid(rect(x0, x0 + 12.4, -half, half), 15, 30)


def gascarrier(m):
    """An LNG carrier with four round tanks, 290 m."""
    a, b = 145.0, 24.0
    line = lambda k, z, bow=0.0: np.array([(-a, -b * 0.75 * k, z), (-a * 0.85, -b * k, z), (a * 0.62, -b * k, z), (a * 0.87, -b * 0.5 * k, z), (a + bow, 0, z), (a * 0.87, b * 0.5 * k, z), (a * 0.62, b * k, z), (-a * 0.85, b * k, z), (-a, b * 0.75 * k, z)])
    m.loft([line(0.92, -2), line(0.97, 2.5)], "tankerred")
    m.loft([line(0.97, 2.5), line(1.0, 16, 5)], "shipblue")
    m.poly(line(1.0, 16, 5), "deckred")
    for k in range(4):
        u = -62 + 46 * k
        m.prism(circle(21, 24, u, 0), 16, 20, "gasdome")
        m.dome(20.5, 20, 20, "gasdome", 24, u, 0)
        m.solid(circle(20, 12, u, 0), 16, 36)
    m.box(-128, -100, -22, 22, 16, 44, "cabins", "deckgrey")
    m.box(-140, -130, -6, 6, 16, 48, "shipblue", "black")
    m.solid(rect(-140, -100, -22, 22), 16, 45)
    m.solid(line(1.0, 0)[:, :2], -2, 16)


def ports(city):
    """The cranes that are mapped at the quays, containers behind them and ships before them."""
    spots = []
    for line in CRANES:
        p = np.mean([city.spot(lat, lon) for lat, lon in line], axis=0)
        if np.abs(p).max() < 3960:
            spots.append(p)
    wet = lambda p: max(abs(p[0]), abs(p[1])) < 3990 and city.ground(*p) < 0.3
    ways = []
    for p in spots:
        sea = {d: next((r for r in range(4, 90, 3) if all(wet(p + (r + more) * np.array([math.cos(math.radians(d)), math.sin(math.radians(d))])) for more in (0, 18, 36))), 999) for d in range(0, 360, 10)}
        best = min(sea.values())
        ways.append(float(np.degrees(np.angle(sum(np.exp(1j * math.radians(d)) for d, r in sea.items() if r <= best + 6)))) if best < 999 else None)
    groups = {}
    for p, way in zip(spots, ways):
        if way is not None:
            groups.setdefault((p[0] // 420, p[1] // 420), []).append((p, way))
    moored, stacks = [], []
    for k, some in enumerate(groups.values()):
        m = Model(f"Port cranes {k + 1}", near=9000)
        for p, way in some:
            quaycrane(m, *p, max(1.4, city.ground(*p)), way, "cranegreen" if k % 3 else "craneyellow")
        yield m
        m = Model(f"Containers {k + 1}", near=3500)
        for p, way in some[::2]:
            out = np.array([math.cos(math.radians(way)), math.sin(math.radians(way))])
            side = np.array([-out[1], out[0]])
            for row in range(8):
                for f in (-22, 22):
                    q = p - out * (52 + 24 * row) + side * f
                    if np.abs(q).max() < 3980 and city.ground(*q) > 0.5 and all(math.dist(q, s) > 40 for s in stacks) and not _inside(city, q, 24):
                        name = f"boxes{(k + row) % 4}"
                        m.place(m.part(name, boxes((k + row) % 4)), *q, city.ground(*q), way + 90)
                        m.solid((rect(-19, 19, -8, 8) @ turned(way + 90)[:2, :2].T) + q, city.ground(*q), city.ground(*q) + 8)
                        stacks.append(q)
        if m.placed:
            yield m
    for p, way in zip(spots, ways):
        if way is None:
            continue
        out = np.array([math.cos(math.radians(way)), math.sin(math.radians(way))])
        side, off = np.array([-out[1], out[0]]), 34
        q = p + out * (off + 9)
        free = all(wet(q + side * s + out * d) for s in (-170, -85, 0, 85, 170) for d in (-4, 24))
        if free and all(math.dist(q, s) > 400 for s in moored):
            moored.append(q)
            m = Model(f"Ship at the quay {len(moored)} at {q[0]:.0f}", "boat", near=12000)
            with m.at(*(q + out * 8), 0, way + 90):
                boxship(m, 310.0, 46.0, ("shipblue", "tankerblack", "shipgreen")[len(moored) % 3], len(moored))
            yield m


def _inside(city, p, room):
    """Whether a building of the map lies so close to a point."""
    spot = shapely.Point(p[0] + len(city.terrain) / 2, len(city.terrain) / 2 - p[1])
    return len(city.tree.query(spot, predicate="dwithin", distance=room)) > 0


def dhow(s):
    """A cargo dhow of 30 m, with her high stern."""
    rows = []
    for k, z in ((0.55, -0.6), (0.85, 1.0), (1.0, 2.4)):
        rows.append([(-14 * (0.9 + 0.1 * k), -3.0 * k, z + 1.5 * (k > 0.9)), (-6, -3.9 * k, z), (6, -3.7 * k, z), (12 * (0.8 + 0.2 * k), -1.5 * k, z + 1.0 * (k > 0.9)), (18.5 * (0.7 + 0.3 * k), 0, z + 2.6 * (k > 0.9)),
                     (12 * (0.8 + 0.2 * k), 1.5 * k, z + 1.0 * (k > 0.9)), (6, 3.7 * k, z), (-6, 3.9 * k, z), (-14 * (0.9 + 0.1 * k), 3.0 * k, z + 1.5 * (k > 0.9))])
    s.loft(rows, "dhowwood")
    s.poly([(x, y, 2.0) for x, y, _ in rows[-1]], "teak")
    s.box(-14, -7, -2.9, 2.9, 2.0, 5.6, "white", "dhowwood")
    s.box(-13, -8.5, -2.4, 2.4, 5.6, 7.8, "bluetile", "white")
    s.beam((3, 0, 2), (3.6, 0, 13.5), 0.3, 0.3, "mast")
    with s.detail(1):
        s.beam((-3, 0, 9), (12, 0, 12.5), 0.16, 0.16, "mast")
        for k, (u, v) in enumerate(((-4, -1.4), (-2, 1.2), (0.6, -1.0), (6, 0.8), (8.2, -0.7))):
            s.box(u - 0.9, u + 0.9, v - 0.9, v + 0.9, 2.0, 3.4, ("boxtan", "blue", "sand", "pale", "green")[k])


# The Creek's middle from its mouth to the floating bridge, where dhows lie two and three deep on the Deira side.
CREEK = [(25.2683, 55.2945), (25.2665, 55.2972), (25.2645, 55.3000), (25.2622, 55.3048), (25.2600, 55.3100), (25.2572, 55.3150), (25.2535, 55.3185), (25.2490, 55.3215)]


def creek(city, x, y):
    """Dhows along the wharves of Dubai Creek."""
    line = np.array([city.spot(*p) for p in CREEK])
    path = shapely.LineString(line)
    m, first = None, 0.0
    for at in np.arange(10, path.length - 10, 11.5):
        if m is None or at - first > 700:  # the page draws a model as far as 500 m round its middle
            if m and m.placed:
                yield m
            m, first = Model(f"Dhows on the Creek {at:.0f}", "boat", near=3500), at
        p, q = (np.array(path.interpolate(at + d).coords[0]) for d in (0, 1))
        ahead = (q - p) / np.linalg.norm(q - p)
        side = np.array([-ahead[1], ahead[0]])
        for f in (1, -1):
            bank = next((r for r in range(0, 260, 2) if city.ground(*(p + side * f * r)) > 0.5), None)
            if bank is None or bank < 34 or f < 0 and int(at) % 5:
                continue
            if int(at / 11.5) % 3 == 0:
                for deep in range(1 + int(at) % 3):
                    s = p + side * f * (bank - 6.5 - 8.4 * deep)
                    m.place(m.part("dhow", dhow), *s, 0.0, math.degrees(math.atan2(ahead[1], ahead[0])) + (180 if int(at) % 2 else 0), 0.85 + 0.3 * (int(at * 7) % 10) / 10)
    if m.placed:
        yield m


# The strait's other shores.

def fortress(name, high=9.0, wall="fortwall", towers=6.0):
    """A castle on its mapped outline: walls with battlements, and round towers at the corners."""
    def build(city, x, y):
        ring = fine(ccw(city.outline(x, y, 2.5)), 60)
        g, m = min(city.ground(*p) for p in ring), Model(name, near=6000, clear=[ccw(city.outline(x, y, 2.5))])
        inner = shrink(ring, 3.0)
        if not shapely.Polygon(inner).is_valid:
            inner = ring * 0.94 + ring.mean(0) * 0.06
        m.loft([LEVEL(ring, g - 2), LEVEL(ring, g + high)], wall)
        m.loft([LEVEL(inner[::-1], g), LEVEL(inner[::-1], g + high - 1.4)], wall)
        for a, b, c, d in zip(ring, np.roll(ring, -1, 0), np.roll(inner, -1, 0), inner):
            m.faces([[(*a, g + high - 1.4), (*b, g + high - 1.4), (*c, g + high - 1.4), (*d, g + high - 1.4)]], "sandpale")
            m.solid([a, b, c, d], g - 2, g + high)
            n = int(np.linalg.norm(b - a) // 2.4)
            with m.detail(1):
                for k in range(n):
                    p = a + (b - a) * (k + 0.5) / max(n, 1)
                    m.box(p[0] - 0.5, p[0] + 0.5, p[1] - 0.5, p[1] + 0.5, g + high, g + high + 0.9, wall)
        for p in ccw(city.outline(x, y, 6.0)):
            m.lathe([(towers * 1.1, g - 2), (towers, g + high * 1.35)], wall, 16, *p)
            m.flat(circle(towers, 16, *p), g + high * 1.35 - 0.8, "sandpale")
            m.solid(circle(towers, 8, *p), g - 2, g + high * 1.3)
        yield m
    return build


def sharjahwheel(city, x, y):
    """The Eye of the Emirates (2005) on Al Qasba canal, 60 m."""
    g, m = city.ground(x, y), Model("Eye of the Emirates", near=8000)
    with m.at(x, y, g, 120):
        a = np.linspace(0, 2 * math.pi, 43)
        for v in (-1.6, 1.6):
            m.tube([(27 * math.cos(t), v, 32 + 27 * math.sin(t)) for t in a], 0.4, "white", 6)
        for t in a[:-1]:
            m.beam((27 * math.cos(t), 0, 32 + 27 * math.sin(t)), (0, 0, 32), 0.12, 0.12, "steel")
            m.box(28.6 * math.cos(t) - 1, 28.6 * math.cos(t) + 1, -1, 1, 31 + 28.6 * math.sin(t), 33 + 28.6 * math.sin(t), "silverglass", "white")
        for f in (-1, 1):
            for s in (-1, 1):
                m.beam((s * 14, f * 8, 0), (0, f * 2.5, 32), 1.3, 1.3, "white")
        m.solid(rect(-28, 28, -2, 2), 4, 60)
    yield m


def refinery(name):
    """The heart of a refinery: columns, furnaces, pipe racks and the flare."""
    def build(city, x, y):
        from .havanaport import refinery as havana

        class Here:  # the same plant on other ground
            ground = staticmethod(lambda u, v: city.ground(x, y))
        for m in havana(Here, lambda u, v: (x + u - 1080, y + v - 1058)):
            if "Refinery" in m.name:
                m.name = name
                yield m
    return build


# Ships in the lanes through the strait, at anchor off the ports and bound for them: latitude, longitude, the way the bow points in degrees from east, and the kind.
TRAFFIC = [
    (26.600, 56.570, 200, "tanker"), (26.560, 56.420, 205, "box"), (26.480, 56.200, 212, "gas"), (26.390, 56.020, 214, "tanker"), (26.620, 56.700, 155, "bulk"), (26.300, 55.840, 212, "tanker"), (26.190, 55.630, 210, "box"),
    (26.526, 56.497, 205, "box"), (26.513, 56.512, 25, "tanker"), (26.532, 56.476, 204, "gas"), (26.506, 56.488, 24, "bulk"), (26.500, 56.560, 335, "tanker"), (26.515, 56.420, 20, "tanker"), (26.440, 56.240, 30, "gas"), (26.340, 56.060, 33, "box"), (26.240, 55.870, 32, "tanker"), (26.400, 56.740, 300, "tanker"), (26.100, 55.640, 30, "bulk"),
    (26.260, 56.850, 285, "box"), (26.050, 56.920, 280, "tanker"), (25.850, 56.900, 275, "gas"), (25.650, 56.880, 272, "tanker"), (26.180, 56.980, 100, "tanker"), (25.950, 57.020, 97, "box"), (25.720, 56.990, 95, "tanker"), (25.480, 56.930, 94, "bulk"),
    (25.250, 56.520, 30, "tanker"), (25.230, 56.560, 35, "tanker"), (25.270, 56.600, 28, "tanker"), (25.200, 56.500, 33, "bulk"), (25.190, 56.580, 31, "tanker"), (25.300, 56.540, 30, "gas"), (25.150, 56.470, 36, "tanker"), (25.160, 56.540, 29, "tanker"),
    (25.110, 56.520, 32, "bulk"), (25.320, 56.620, 34, "tanker"), (25.220, 56.640, 27, "tanker"), (25.100, 56.600, 30, "tanker"), (27.020, 56.000, 60, "bulk"), (27.000, 56.070, 55, "tanker"), (27.040, 56.180, 62, "box"), (26.990, 56.140, 58, "bulk"),
    (27.070, 56.260, 57, "tanker"), (25.120, 54.930, 120, "box"), (25.150, 54.890, 125, "tanker"), (25.100, 54.860, 118, "bulk"), (25.180, 54.960, 122, "box"), (25.380, 55.240, 130, "tanker"), (25.420, 55.270, 126, "bulk"), (25.400, 55.310, 128, "tanker"),
    (25.700, 55.200, 40, "box"), (25.620, 54.900, 35, "tanker"), (25.900, 55.300, 218, "gas"), (26.780, 55.960, 20, "dhow"), (26.300, 56.400, 340, "dhow"), (26.820, 56.420, 80, "dhow"), (25.500, 55.420, 50, "dhow"), (27.090, 56.380, 150, "dhow"),
]


def adrift(place):
    """The ships at sea, far from any square that is built, in metres on the whole map."""
    for k, (lat, lon, way, kind) in enumerate(TRAFFIC):
        x, y = place(lat, lon)
        m = Model(f"{kind} {k + 1}", "boat", near=16000)
        with m.at(x, y, 0.0, way):
            if kind == "tanker":
                freighter(m, 290.0 + 7 * (k % 5), 54.0, "oil", ("tankerblack", "tankerred", "navyblue")[k % 3], "deckred", k)
            elif kind == "bulk":
                freighter(m, 225.0, 32.0, "bulk", ("navyblue", "shipgreen")[k % 2], "deckred", k)
            elif kind == "box":
                boxship(m, 320.0, 48.0, ("shipblue", "tankerblack", "shipgreen")[k % 3], k)
            elif kind == "gas":
                gascarrier(m)
            else:
                dhow(m)
        yield m


HOMES, GLASS = dict(balcony=3.2), dict(fins=(3.6, "silver"))
# Where each stands and what builds it: build(city, x, y) in the metres of the square that is worked on.
PLACES = [
    ("Burj Khalifa", 25.19721, 55.27416, khalifa), ("Dubai Fountain", 25.19560, 55.27530, fountain), ("Burj Al Arab", 25.14131, 55.18535, arab), ("Jumeirah Beach Hotel", 25.14157, 55.19073, wavehotel),
    ("Atlantis, The Palm", 25.13048, 55.11716, palmhotel), ("Atlantis The Royal", 25.13826, 55.12779, royal), ("Dubai Frame", 25.23546, 55.30037, frame), ("Museum of the Future", 25.21911, 55.28183, future),
    ("Emirates Towers Office", 25.21758, 55.28238, emirates("Emirates Towers Office", 355.0, 262.0)), ("Emirates Towers Hotel", 25.21762, 55.28363, emirates("Emirates Towers Hotel", 309.0, 224.0)),
    ("Cayan Tower", 25.08685, 55.14517, cayan), ("Ain Dubai", 25.08005, 55.12379, aindubai), ("One Za'abeel", 25.22738, 55.29190, zaabeel), ("Address Beach Resort", 25.07236, 55.12689, addressbeach),
    ("Address Sky View", 25.20146, 55.27066, joined("Address Sky View", ((25.20121, 55.27028), (25.20171, 55.27103)), (260.0, 236.0), 205, 219)),
    ("Dubai Opera", 25.19564, 55.27192, opera), ("Ski Dubai", 25.11740, 55.19830, skislope), ("Meydan Grandstand", 25.15726, 55.30138, meydan), ("Al Wasl Dome", 24.96085, 55.15074, wasl), ("Queen Elizabeth 2", 25.26229, 55.28098, liner),
    ("Princess Tower", 25.08865, 55.14677, tower("Princess Tower", 372.0, "tanresident", "dome", **HOMES)), ("23 Marina", 25.08971, 55.15073, tower("23 Marina", 380.0, "silverglass", "needle", fins=(4.2, "white"))),
    ("Elite Residence", 25.08952, 55.14790, tower("Elite Residence", 358.0, "resident", "steps", **HOMES)), ("Ciel", 25.08738, 55.14470, tower("Ciel", 365.0, "bluegreen", "slant", **GLASS)),
    ("DAMAC Heights", 25.08739, 55.14556, tower("DAMAC Heights", 320.0, "silverglass", "slant", bands=(4.0, "white"))), ("Ocean Heights", 25.09067, 55.14878, tower("Ocean Heights", 300.0, "bayblue", "slant", bands=(3.8, "white"))),
    ("Almas Tower", 25.06912, 55.14111, tower("Almas Tower", 320.0, "silverglass", "needle", **GLASS)),
    ("Uptown Tower", 25.06069, 55.14157, tower("Uptown Tower", 333.0, "darkglass", "slant", fins=(3.0, "silver"))), ("Index Tower", 25.20746, 55.27772, tower("Index Tower", 326.0, "stonetower", None, fins=(5.0, "stone"))),
    ("JW Marriott Marquis 1", 25.18538, 55.25774, tower("JW Marriott Marquis 1", 318.0, "stonetower", "steps", fins=(3.0, "sandpale"))), ("JW Marriott Marquis 2", 25.18606, 55.25836, tower("JW Marriott Marquis 2", 318.0, "stonetower", "steps", fins=(3.0, "sandpale"))),
    ("Gevora Hotel", 25.21237, 55.27714, tower("Gevora Hotel", 310.0, "bronzeglass", "pyramid", bands=(3.8, "sandpale"))), ("Rose Rayhaan", 25.21167, 55.27659, tower("Rose Rayhaan", 275.0, "silverglass", "ball", **GLASS)),
    ("The Palm Tower", 25.11387, 55.13997, tower("The Palm Tower", 232.0, "hotelwhite", None, bands=(3.6, "white"))), ("Al Habtoor Tower", 25.18217, 55.25315, tower("Al Habtoor Tower", 345.0, "resident2", None, **HOMES)),
    ("Opera Grand", 25.19366, 55.27130, tower("Opera Grand", 288.0, "silverglass", None, bands=(3.8, "white"))), ("Millennium Tower", 25.19484, 55.26588, tower("Millennium Tower", 270.0, "resident", "needle", **HOMES)),
    ("21st Century Tower", 25.21096, 55.27613, tower("21st Century Tower", 255.0, "tanresident", "steps", **HOMES)), ("D1 Tower", 25.22694, 55.34347, tower("D1 Tower", 270.0, "bayblue", "steps", **HOMES)),
    ("Concourse A", 25.24308, 55.37249, concourse("Concourse A", 40.0)), ("Concourse B", 25.24842, 55.36167, concourse("Concourse B", 43.0)), ("Concourse C", 25.25259, 55.35410, concourse("Concourse C", 30.0)),
    ("Concourse D", 25.25790, 55.34418, concourse("Concourse D", 27.0)), ("Terminal 1", 25.24921, 55.35281, hall("Terminal 1", 26.0)), ("Terminal 2", 25.26601, 55.35720, hall("Terminal 2", 18.0)),
    ("Dubai Airport Tower", 25.24690, 55.35330, atc("Dubai Airport Tower", 87.0)), ("Emirates Engineering", 25.25400, 55.38015, hangars),
    ("Dubai Creek", 25.26220, 55.30480, creek), ("Eye of the Emirates", 25.32280, 55.37560, sharjahwheel),
    ("Jebel Ali Port", 25.02500, 55.05000, lambda city, x, y: ()), ("Portuguese Castle", 27.10055, 56.45227, fortress("Portuguese Castle", 11.0, "redfort")), ("Khasab Fort", 26.19819, 56.24915, fortress("Khasab Fort", 9.0)),
    ("Fujairah Fort", 25.13863, 56.33715, fortress("Fujairah Fort", 12.0)), ("Al Fahidi Fort", 25.26307, 55.29726, fortress("Al Fahidi Fort", 8.0, "stucco2", 4.5)),
    ("Bukha Fort", 26.14214, 56.15841, fortress("Bukha Fort", 9.0, towers=4.5)), ("Shinas Fort", 24.74330, 56.46640, fortress("Shinas Fort", 8.0)), ("Qeshm Portuguese Castle", 26.95997, 56.27772, fortress("Qeshm Portuguese Castle", 7.0, "redfort", 3.5)), ("Bandar Abbas Refinery", 27.17200, 56.07000, refinery("Bandar Abbas Refinery")), ("Shahid Rajaee Port", 27.10800, 56.06500, lambda city, x, y: ()),
]


def everything(city, half=4000):
    """The landmarks on one square of the map, what comes many times, and a facade for its highest other towers."""
    models = []
    for _, lat, lon, build in PLACES:
        x, y = city.spot(lat, lon)
        if abs(x) < half and abs(y) < half:
            models += build(city, x, y)
    for some in (gates, ports, tankfarm):
        models += some(city)
    models += wide.towers(city, models, 95)
    return models + list(mosques(city))
