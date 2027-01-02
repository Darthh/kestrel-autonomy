"""The detailed Anduril Roadrunner, the plain reusable one, legs open or folded.

The plan is measured from a square-on photograph of it standing on its legs, and the rest from five other photographs.
Lengths here are in that photograph's pixels: `d` behind the nose, `y` to port and `h` above the middle. The aircraft is 424
of them long, which at a reported 1.5 to 1.8 m makes one about 3.9 mm, and 294 across the wing.
Estimated: every depth (no photograph shows it from the side), the insides of the intakes and tail, and the underside,
which copies the top.
"""

import itertools
import math
from math import cos, pi, sin, tau

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import fine_kit as k
from fine_kit import Hull, curve, fasteners, placed, seams, turned
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "RunnerCarbon": "1a1a19", "RunnerWeave": "2b2a26", "RunnerDeep": "111212", "RunnerBlack": "141517", "RunnerPit": "08090a", "RunnerGlass": "0a0f16",
    "RunnerSilver": "b9bab6", "RunnerLip": "d8d6d0", "RunnerSteel": "8b8a86", "RunnerTube": "5d5b55", "RunnerDull": "3b3a38",
    "RunnerHeatA": "7e6c66", "RunnerHeatB": "93827a", "RunnerHeatC": "a59790", "RunnerHeatD": "b3a8a1", "RunnerSoot": "2a2522",
    "RunnerOrange": "e39a2d", "RunnerYellow": "d9dc12", "RunnerWhite": "dededa", "RunnerGold": "8f8152", "RunnerSeam": "070808",
}
FINISH = {
    "RunnerCarbon": (0.0, 0.34, 0.5), "RunnerWeave": (0.05, 0.30, 0.5), "RunnerDeep": (0.0, 0.40, 0.3), "RunnerBlack": (0.0, 0.16, 0.9), "RunnerGlass": (0.0, 0.04, 1.0),
    "RunnerSilver": (1, 0.30, 0), "RunnerLip": (1, 0.14, 0), "RunnerSteel": (1, 0.24, 0), "RunnerTube": (0.6, 0.36, 0.3), "RunnerDull": (1, 0.42, 0),
    "RunnerHeatA": (1, 0.30, 0), "RunnerHeatB": (1, 0.28, 0), "RunnerHeatC": (1, 0.26, 0), "RunnerHeatD": (1, 0.24, 0), "RunnerSoot": (0.6, 0.55, 0),
    "RunnerOrange": (0.0, 0.34, 0.4), "RunnerYellow": (0.0, 0.38, 0.3), "RunnerWhite": (0.0, 0.40, 0.3), "RunnerGold": (0.3, 0.35, 0.3),
}

S, MID = 0.0078, 228  # units to a pixel, and the station at the origin
X = lambda d: (MID - d) * S
P = lambda d, y, h: Vector((X(d), y * S, h * S))

NOSE = [(0, 0.05), (0.4, 4.8), (1.5, 9.2), (3.5, 13.8), (6.5, 18.3), (12, 23.6), (18, 26.6), (24, 28.1), (30, 28.6), (48, 28.9), (60, 29.2), (76, 29.3), (90, 28.6), (105, 27.5), (118, 26.6), (131, 26.0)]
# d, half width, half depth and squareness of the deck, radius of the two ducts, radius of the humps over the two engines, how widely they melt together
DECK = [
    (131, 26.0, 26.0, 2.00, 0.1, 0.1, 24), (146, 26.0, 26.0, 2.00, 0.1, 0.1, 24), (161.5, 27.2, 25.9, 2.06, 0.1, 0.1, 24), (162, 27.3, 25.9, 2.06, 12.1, 0.1, 24),
    (176, 31.0, 25.5, 2.20, 12.3, 0.1, 20), (200, 37.0, 25.3, 2.30, 13.0, 0.1, 12), (235, 45.0, 25.0, 2.40, 13.4, 0.1, 8), (271, 53.0, 24.6, 2.45, 13.5, 0.1, 6),
    (310, 57.5, 24.0, 2.50, 13.5, 8.0, 6), (345, 59.5, 22.8, 2.50, 13.5, 19.0, 6), (370, 60.0, 20.4, 2.50, 13.5, 21.6, 6), (392, 60.0, 18.2, 2.45, 13.4, 21.0, 6), (418, 59.0, 15.0, 2.40, 13.0, 17.0, 6),
]
DUCT, ENGINE = 46.5, 19.5  # how far the intakes and the nozzles lie from the middle
EDGE = [(57.2, 149), (58.5, 151), (60, 160), (63, 171), (67, 180), (71.5, 188), (79, 202), (87, 216), (100, 239), (108, 251), (121, 271.5), (128, 284), (135, 301), (139.5, 317), (143, 326), (145.3, 333), (146.6, 339), (147.0, 346)]
TAIL, HINGE, INNER = 400, 332.5, 62.4  # the trailing edge, the elevons' hinge and their inner end
RIB = 4.8  # half width of the spine between the folded legs
BRACKET = (309, 12, 20.5)  # where the upper end of a strut is pinned


class Body:
    """The deck, the ducts along its sides and the humps over its engines, melted together."""

    def __init__(self, g):
        self.rows = smooth_rows(DECK, 4)
        self.turns = np.arange(144) * tau / 144
        ds = sorted({131.0, 418.0, *np.arange(133, 161, 3.5), 161.45, 161.5, 162.0, *np.arange(164, 200, 2.5), *np.arange(200, 416, 4.5)})
        n = len(self.turns)
        verts = [p for d in ds for p in (self.step() if d == 161.5 else self.ring(d))]
        faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(len(ds) - 1) for i in range(n)]
        faces = [t for a, b, c, d in faces for t in ((a, b, c), (a, c, d))]  # flat faces, which the cuts leave whole
        self.obj = k.recalc(g.mesh("Body", verts, [*faces, tuple(range(n)), tuple(range(n * (len(ds) - 1), n * len(ds)))], "RunnerCarbon", True))

    def step(self):
        """The ring before the webs begin: each point of the next one drawn in to the neck, so that the step between them stays behind the webs."""
        neck = [(q.y, q.z) for q in self.ring(161.45)[36::-1]]
        out = []
        for q in self.ring(162):
            y = min(abs(q.y), 25.7 * S)
            z = np.interp(y, [v[0] for v in neck], [v[1] for v in neck])
            z = z if abs(q.y) <= y else min(z, abs(q.z) * 0.55)
            out.append(Vector((X(161.5), math.copysign(y, q.y), math.copysign(z, q.z))))
        return out

    def ring(self, d, gap=0.0):
        """The outline at a station, from the port edge over the top: its height is found at each y, so it may have a waist."""
        w, h, e, duct, hump, wide = sample(self.rows, d)

        def melt(a, b, t):
            q = np.maximum(t - np.abs(a - b), 0) / t
            return np.minimum(a, b) - q * q * t / 4

        def away(y, z):
            r = np.hypot(y, z) + 1e-9
            f = r - (np.abs(y / r / w) ** e + np.abs(z / r / h) ** e) ** (-1 / e)
            if hump > 1:
                f = melt(f, np.hypot(y - ENGINE, z) - hump, 4.0)
            return melt(f, np.hypot(y - DUCT, z) - duct, wide) if duct > 1 else f

        def root(f, low, high):
            for _ in range(40):
                mid = (low + high) / 2
                low, high = np.where(f(mid) < 0, mid, low), np.where(f(mid) < 0, high, mid)
            return low

        edge = float(root(lambda y: away(y, 0.0), np.float64(DUCT if duct > 1 else 5.0), np.float64(80.0)))
        y = edge * np.cos(self.turns)
        z = root(lambda z: away(np.abs(y), z), np.zeros_like(y), np.full_like(y, 45.0))
        if 146 < d < 161.9:  # swell towards the webs that join the neck to the intakes
            port = [(q.y / S, q.z / S) for q in self.ring(162)[36::-1]]
            full = np.interp(np.abs(y), [0, *(q[0] for q in port[1:])], [port[0][1], *(q[1] for q in port[1:])])
            z = z + np.maximum(full - z, 0) * k.k_ease((d - 146) / 16) * np.clip((25.5 - np.abs(y)) / 3.5, 0, 1)
        z = z * np.sign(np.round(np.sin(self.turns), 9))
        if gap:
            dy, dz = np.roll(y, -1) - np.roll(y, 1), np.roll(z, -1) - np.roll(z, 1)
            long = np.hypot(dy, dz)
            y, z = y + gap * dz / long, z - gap * dy / long
        return [P(d, a, b) for a, b in zip(y, z)]


def skin(objs, up):
    """The top (1) or underside (-1) of some parts as a surface of (x, y). Its `normal` is the smooth one that the parts are shaded with."""
    verts, faces, bends = [], [], []
    for obj in objs:
        mesh, n = obj.data, len(verts)
        mesh.calc_loop_triangles()
        shade = [Vector(c.vector) for c in mesh.corner_normals]
        verts += [v.co.copy() for v in mesh.vertices]
        faces += [tuple(n + i for i in t.vertices) for t in mesh.loop_triangles]
        bends += [[shade[i] for i in t.loops] for t in mesh.loop_triangles]
    tree = BVHTree.FromPolygons(verts, faces)

    def hit(x, y):
        p, n, i, _ = tree.ray_cast(Vector((x, y, up)), Vector((0, 0, -up)))
        if p is None:
            raise ValueError(f"nothing at d {MID - x / S:.1f}, y {y / S:.1f}")
        a, b, c = (verts[v] for v in faces[i])
        whole = (b - a).cross(c - a)
        area = whole.length_squared
        if area < 1e-18:
            return p, n if n.z * up > 0 else -n
        u, v = (b - p).cross(c - p).dot(whole) / area, (c - p).cross(a - p).dot(whole) / area
        q = (bends[i][0] * u + bends[i][1] * v + bends[i][2] * (1 - u - v)).normalized()
        return p, q if q.z * up > 0 else -q

    def at(x, y, gap):
        p, n = hit(x, y)
        return p + n * gap

    at.normal = lambda x, y: hit(x, y)[1]
    return at


def on(d, y):
    return X(d), y * S


def reach(d):
    """How far out a folded leg's fairing goes."""
    return sample([(170, 25.5), (176, 27.5), (271, 50), (320, 55), (355, 57), (400, 57)], d)[0]


def leg_frame(top):
    """The skewed hinge of the port upper leg: a point on it, its direction and how far it turns to open."""
    p = Vector(top(*on(373, 29), 0))
    shut = Vector(top(*on(181, 15), 0)) - p
    way = (P(456, 141, 141) - p).normalized() * shut.length
    axis = Vector((0, 0, 1)).cross(way - shut).normalized()
    axis = axis if axis.y > 0 else -axis
    a, b = (v - axis * v.dot(axis) for v in (shut, way))
    return p, axis, math.atan2(axis.dot(a.cross(b)), a.dot(b))


def carcass(g):
    """The body with its bays cut out, and the wing. Returns the smooth skin that the bays and the legs' fairings follow, and the hinge."""
    body = Body(g)
    obj = body.obj
    smooth = {up: skin([obj], up) for up in (1, -1)}
    frame = leg_frame(smooth[1])
    p, axis, _ = frame
    hinge = lambda y: MID - (p.x + (y * S - p.y) * axis.x / axis.y) / S

    def pocket(d0, d1, y0, y1, depth, liner, floor=None):
        """A bay between two stations and two edges, its floor a depth under the skin or at a height."""
        m, n = 16, 7
        for up, f in itertools.product((1, -1), (1, -1)):
            low, high = [], []
            for i in range(m + 1):
                for j in range(n + 1):
                    y = lerp(y0(lerp(d0, 373, i / m)), y1(lerp(d0, 373 if callable(d1) else d1, i / m)), j / n)
                    d = lerp(d0, d1(y) if callable(d1) else d1, i / m)
                    q = Vector(smooth[up](*on(d, f * y), 0))
                    low.append((q.x, q.y, up * floor * S if floor else q.z - up * depth * S))
                    high.append((q.x, q.y, up * 0.5))
            c = m * (n + 1)
            rim = [i * (n + 1) for i in range(m)] + [c + j for j in range(n)] + [i * (n + 1) + n for i in range(m, 0, -1)] + [j for j in range(n, 0, -1)]
            q = len(low)
            faces = [(i * (n + 1) + j, i * (n + 1) + j + 1, (i + 1) * (n + 1) + j + 1, (i + 1) * (n + 1) + j) for i in range(m) for j in range(n)]
            faces += [tuple(q + v for v in t) for t in faces] + [(a, b, q + b, q + a) for a, b in zip(rim, rim[1:] + rim[:1])]
            k.carve(g, obj, "Bay", low + high, faces, liner)

    pocket(177.6, hinge, lambda d: RIB, reach, 3.6, "RunnerCarbon")
    pocket(181, 317, lambda d: 7.4, lambda d: 16.6, 0, "RunnerDeep", 12.5)
    # The tail is a thin shell, open behind, whose edge runs further aft round the outside.
    n = len(body.turns)
    ds = [387, 392, 398, 404, 410, 416, 424]
    inner = [q for d in ds for q in (body.ring(min(d, 418), -1.4) if d < 420 else [v - Vector((0.05, 0, 0)) for v in body.ring(418, -1.4)])]
    k.carve(g, obj, "Tail bay", inner, [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(len(ds) - 1) for i in range(n)] + [tuple(range(n)), tuple(range(n * (len(ds) - 1), n * len(ds)))], "RunnerDeep")
    edge = [(0, 395), (5, 395.5), (9, 398), (14, 400), (20, 400.8), (27, 402), (33, 406), (38, 411), (43, 413.5), (50, 413.5), (56, 411), (64, 405)]
    edge = [(q.x, q.y) for q in curve([(y, d, 0) for y, d in edge], 3)]
    plan = [(X(d), -y * S) for y, d in reversed(edge)] + [(X(d), y * S) for y, d in edge[1:]]
    k.drill(g, obj, [[*plan, (X(440), 64 * S), (X(440), -64 * S)]], lambda x, y, z: (x, y, z), -0.4, 0.4, "RunnerDull")
    for f in (1, -1):  # the intakes' bores
        ring = [[(X(d), (f * DUCT + 11.6 * cos(i * tau / 40)) * S, 11.6 * S * sin(i * tau / 40)) for i in range(40)] for d in (140, 201)]
        k.carve(g, obj, "Bore", ring[0] + ring[1], [(i, (i + 1) % 40, 40 + (i + 1) % 40, 40 + i) for i in range(40)] + [tuple(range(40)), tuple(range(40, 80))], "RunnerDeep")
    obj.data.update()

    wings = {}
    rows = [(y * S, X(d), (TAIL - d) * S, 0, lerp(7.6, 2.6, min(1, (y - 57) / 84)) * S) for y, d in EDGE]
    rows[-3:] = [(r[0], r[1], r[2], 0, t * S) for r, t in zip(rows[-3:], (2.3, 1.7, 0.7))]
    for f in (1, -1):
        w = g.wing(smooth_rows(rows, 3), "RunnerCarbon", f, "Wing", None)
        slot = [(X(HINGE), 50), (X(HINGE), 150), (X(HINGE + 1.5), 150), (X(HINGE + 1.5), INNER), (X(415), INNER), (X(415), 50)]
        k.recalc(w.obj)
        k.drill(g, w.obj, [[(x, f * y * S) for x, y in slot]], lambda x, y, z: (x, y, z), -0.2, 0.2, "RunnerDeep")
        wings[f] = w
    return obj, wings, smooth, frame, hinge


def nose(g):
    """The glass dome, the black sleeve, the metal ring with its ports, and the orange band."""
    def part(name, a, b, paint, dip=0.0):
        rows = [(a, sample(NOSE, a)[0] - dip), *(r for r in smooth_rows(NOSE, 4) if a < r[0] < b), (b, sample(NOSE, b)[0] - dip)]
        turned(g, name, [(X(d), (r if 0 < i < len(rows) - 1 or not dip else r) * S) for i, (d, r) in enumerate(rows)], paint, 80, caps=False)

    for name, a, b, paint in (("Sensor dome", 0, 12, "RunnerGlass"), ("Nose sleeve", 12.5, 47.6, "RunnerBlack"), ("Port ring", 48.2, 60, "RunnerSilver"), ("Ring gap", 60, 66, "RunnerBlack"),
                              ("Orange band", 66, 76, "RunnerOrange"), ("Forward body", 76, 130.4, "RunnerBlack")):
        part(name, a, b, paint)
    for d, wide in ((12.25, 0.5), (47.9, 0.6), (130.7, 0.7)):
        r = sample(NOSE, d)[0] - 0.7
        turned(g, "Nose joint", [(X(d - wide), r * S), (X(d + wide), r * S)], "RunnerPit", 80, caps=False)
    for d in (12.0, 48.3, 60.0):
        g.torus("Bright edge", P(d, 0, 0), (1, 0, 0), (sample(NOSE, d)[0] - 0.12) * S, 0.22 * S, "RunnerDull", 80, 5)

    tube = lambda x, a, gap: (x, (sample(NOSE, MID - x / S)[0] * S + gap) * cos(a), (sample(NOSE, MID - x / S)[0] * S + gap) * sin(a))
    seams(g, tube, [[(X(13), a), (X(47.4), a)] for a in (pi / 2 + 0.62, pi / 2 - 0.62, -pi / 2 + 0.62, -pi / 2 - 0.62)], 0.0030, "RunnerSeam", 0.0012)
    seams(g, tube, [[(X(127.5), i * tau / 72) for i in range(73)]], 0.0022, "RunnerSeam", 0.0012, 1)
    for d, n, r in ((15.5, 16, 0.55), (45, 20, 0.5), (63, 24, 0.45), (80, 12, 0.6), (125, 20, 0.55)):
        fasteners(g, tube, [(X(d), (i + 0.5) * tau / n) for i in range(n)], r * S, "RunnerDull", 0.0014, 8)
    for i in range(8):  # pairs of ports, each with a label beside it
        a = pi / 2 + i * tau / 8
        for s in (-1, 1):
            c, n = k.normal(tube, X(54), a + s * 0.088 - 0.03)
            g.tube("Port rim", c - n * 0.002, c + n * 0.0016, 2.35 * S, "RunnerSteel", 2.2 * S, 24)
            g.tube("Port", c + n * 0.0015, c + n * 0.0024, 1.75 * S, "RunnerPit", 1.7 * S, 22)
        g.patch("Ring label", lambda u, v, a=a: tube(X(lerp(56, 52, v)), a + lerp(0.44, 0.19, u), 0.0014), "RunnerWhite", 5, 1, True)["flat"] = True
        k.outward(g.parts[-1], Vector((0, cos(a), sin(a))))
        fasteners(g, tube, [(X(d), a + tau / 16 + 0.06) for d in (50.5, 57.5)], 0.6 * S, "RunnerDull", 0.0014, 8)

    def label(a0, d0, text):  # a block of white bars with a line of small type under it
        for i in range(6):
            b = a0 + 0.27 - i * 0.092
            k.outward(g.patch("Bar", lambda u, v, b=b: tube(X(lerp(d0 + 6, d0, v)), b - u * 0.060, 0.0014), "RunnerWhite", 2, 2), Vector((0, cos(a0), sin(a0))))["flat"] = True
        k.outward(k.letters(g, text, 9 * S, lambda u, v: tube(X(d0 + 8.6) + v, a0 - 0.10 + u / (26.6 * S), 0.0014), "RunnerWhite", 2), Vector((0, cos(a0), sin(a0))))
    label(pi / 2 - 0.14, 113.5, "RR-1000")
    label(-pi / 2 - 0.14, 113.5, "RR-1000")
    for a in (0.0, pi):  # upright marks on both sides
        for i in range(7):
            k.outward(g.patch("Bar", lambda u, v, i=i, a=a: tube(X(104 + i * 2.6 + 1.5 * v), a + lerp(-0.07, 0.07, u), 0.0014), "RunnerWhite", 2, 1), Vector((0, cos(a), 0)))["flat"] = True
        k.outward(k.letters(g, "LIFT HERE", 15 * S, lambda u, v, a=a: tube(X(112) - u * cos(a), a + (0.17 + v / (27 * S)) * cos(a), 0.0014), "RunnerWhite", 1), Vector((0, cos(a), 0)))
    for a in (pi / 2, -pi / 2):
        tri = [(X(64.6), a), (X(61.4), a + 0.06), (X(61.4), a - 0.06)]
        k.tile(g, "Index mark", tube, tri, "RunnerWhite", 0.0014, (0, 0, sin(a)), 2)
    for a in (pi / 2 - 0.55, -pi / 2 + 0.55, pi + 0.5, -0.5):  # flush sockets on the black sleeve
        c, n = k.normal(tube, X(87), a)
        g.tube("Socket", c - n * 0.002, c + n * 0.0012, 1.7 * S, "RunnerDull", 1.6 * S, 20)
        g.tube("Socket hole", c + n * 0.001, c + n * 0.0016, 0.9 * S, "RunnerPit", n=14)


def eye(g, top):
    """The teardrop housing behind the neck, with its lens and the white target on it."""
    rows = [(X(d), w * S, h * S, 6 * S, 23.5 * S, 0.95, 1) for d, w, h in ((172, 0.3, 0.8), (168, 2.0, 2.6), (160, 5.6, 5.4), (152, 9.0, 8.4), (145, 10.6, 10.2), (138, 9.8, 10.0), (133.5, 7.2, 8.0), (131.2, 4.0, 5.0), (130.6, 0.5, 1.0))]
    Hull(g, "Eye housing", rows, "RunnerBlack", 4, 40)
    c = P(145, 0, 33.5)
    up = Vector((-0.02, 0, 1)).normalized()
    for paint, a, b, r in (("RunnerDull", -0.01, 0.0035, 5.4), ("RunnerWhite", 0.0035, 0.0045, 4.8), ("RunnerPit", 0.0045, 0.0052, 1.9), ("RunnerWhite", 0.0052, 0.0058, 0.8)):
        g.tube("Target", c + up * a, c + up * b, r * S, paint, r * S * 0.97, 32)
    c, n = P(135.0, 0, 29.5), Vector((0.93, 0, 0.36)).normalized()
    for paint, a, b, r0, r1 in (("RunnerDull", -0.02, 0.016, 4.9, 4.7), ("RunnerPit", 0.016, 0.0165, 4.1, 4.1)):
        g.tube("Camera rim", c + n * a, c + n * b, r0 * S, paint, r1 * S, 32)
    g.ball("Camera lens", c + n * 0.010, (3.8 * S,) * 3, "RunnerGlass", 28, 14)
    seams(g, top, [[(X(153.5 + 20.5 * cos(t)), 14.5 * S * sin(t)) for t in (i * tau / 48 for i in range(49))]], 0.0026, "RunnerSeam", 0.0026)
    fasteners(g, top, [(X(153.5 + 18.7 * cos(t)), 12.8 * S * sin(t)) for t in (i * tau / 16 for i in range(16))], 0.7 * S, "RunnerDull", 0.0029, 8)


def intakes(g):
    for f in (1, -1):
        c = (0, f * DUCT * S, 0)
        lathe = lambda name, rows, paint: turned(g, name, [(X(d), r * S) for d, r in rows], paint, 56, c, False)
        lathe("Intake tube", [(149, 12.5), (155, 12.6), (165, 12.7), (180, 12.75), (200, 12.6)], "RunnerCarbon")
        k.crisp(lathe("Intake lip", [(149.2, 12.55), (147.2, 12.5), (146.2, 12.15), (145.9, 11.75), (146.2, 11.35), (147.5, 11.05), (151, 10.95)], "RunnerLip"), 60)
        k.bore(g, "Intake bore", [[(X(d), (f * DUCT + r * cos(t)) * S, r * S * sin(t)) for t in (i * tau / 56 for i in range(56))] for d, r in ((151, 10.95), (165, 10.6), (182, 10.4), (199.5, 10.4))], "RunnerDeep")
        k.fan(g, X(194), (f * DUCT * S, 0), 10.3 * S, 17, "RunnerSteel", "RunnerDull")
        g.torus("Lip joint", P(149.3, f * DUCT, 0), (1, 0, 0), 12.5 * S, 0.3 * S, "RunnerSeam", 56, 5)


def saddle(g, smooth):
    """The rounded webs between the neck and the intakes: a skin from the body's top, round the front edge, to its underside. Over the
    intake tube it keeps within the tube's wall, clear of the bore."""
    ys = np.linspace(21, 47, 27)
    for f in (1, -1):
        verts, faces = [], []
        for y in ys:
            high = Vector(smooth[1](*on(162.2, f * y), 0)).z / S
            front = 156.5 - 7.5 * ((y - 30) / 5.5) ** 2 if abs(y - 30) < 5.5 else 149 + max(0, y - 35.5) * 0.3
            wall = math.sqrt(max(0, 11.8 ** 2 - (y - DUCT) ** 2)) if y > 35.5 else 0
            for i in range(-10, 11):
                t = abs(i) * pi / 20
                verts.append(P(front + (162.2 - front) * (1 - cos(t)) if i else front, f * y, math.copysign(max(high * sin(t), wall), i) if i else 0))
        for a in range(len(ys) - 1):
            for b in range(20):
                if ys[a + 1] < 36 or b not in (9, 10):  # the tube is open in front
                    q = a * 21 + b
                    faces.append((q, q + 1, q + 22, q + 21))
        k.outward(g.mesh("Intake web", verts, faces, "RunnerCarbon", True), Vector((1, 0, 0)))


def inside(ring, x, y):
    return sum((a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in zip(ring, ring[1:] + ring[:1])) % 2


def weave(g, surface, box, fits=lambda d, y: True, cell=2.05, steep=0.7, axis=2, bend=None):
    """A 2x2 twill of bare carbon: each light thread shows over two dark ones and steps along by one from row to row. Every thread is a
    flat piece of its own with its corners square over the skin, high enough not to sink into it, and takes the smooth skin's shading."""
    threads = {}
    d0, d1, y0, y1 = box
    for j in range(int((y1 - y0) / cell)):
        for i in range(int((d1 - d0) / cell / 4) + 2):
            d, y = d0 + (4 * i + j % 4 - 3) * cell, y0 + j * cell
            a, b, c, e = d + 0.06 * cell, d + 1.94 * cell, y + 0.06 * cell, y + 0.94 * cell
            if a < d0 or b > d1 or not all(fits(u, v) for u in (a, lerp(a, b, 1 / 3), lerp(a, b, 2 / 3), b) for v in (c, e)):
                continue
            try:
                skin_ = [Vector(surface(*on(*q), 0)) for q in ((a, c), (b, c), (b, e), (a, e), ((a + b) / 2, (c + e) / 2))]
                n = [bend(*on(*q)) if bend else k.normal(surface, *on(*q))[1] for q in ((a, c), (b, c), (b, e), (a, e))]
            except ValueError:
                continue
            up = sum(n, Vector()).normalized()
            if abs(up[axis]) < steep or min(v.dot(up) for v in n) < 0.97 or max(abs((q - skin_[4]).dot(up)) for q in skin_[:4]) > 0.20 * S:  # not across an edge
                continue
            turn = (skin_[1] - skin_[0]).cross(skin_[3] - skin_[0]).dot(up) > 0
            threads[4 * i + j % 4, j] = [q + up * 0.0013 for q in skin_[:4]], n, (0, 1, 2, 3) if turn else (3, 2, 1, 0)
    verts, faces, shades = [], [], []
    for (i, j), (pts, n, order) in threads.items():
        ends = [next(q for q in itertools.count(1) if (i + way * q, j + way * q) not in threads) for way in (1, -1)]
        if sum(ends) > 4:  # a diagonal of less than four threads looks like dirt
            faces.append(tuple(len(verts) + q for q in order))
            verts += pts
            shades += n
    obj = g.mesh("Carbon weave", verts, faces, "RunnerWeave", True)
    obj.data.normals_split_custom_set_from_vertices(shades)
    obj["flat"] = True
    obj.visible_glossy = obj.visible_diffuse = False  # in Blender's renders the skin would mirror the threads' undersides
    return obj


def spot(surface, d, y, up, turned_=False):
    """A flat surface of (across, up) for markings on the top (1) or underside (-1): upright with the nose up, or turned to read towards it."""
    if turned_:
        return lambda a, b, gap: surface(X(d) + a, y * S + up * b, gap)
    return lambda a, b, gap: surface(X(d) + b, y * S - up * a, gap)


def sheet_on(g, at, outline, paint, gap=0.0036, m=3):
    """A painted area with a convex outline in pixels."""
    return k.tile(g, "Mark", at, [(a * S, b * S) for a, b in outline], paint, gap, k.facing(at), m, 4 * S)


def words(g, at, text, a, b, width, paint="RunnerWhite"):
    return k.outward(k.letters(g, text, width * S, lambda u, v: at(a * S + u, b * S + v, 0.0036), paint, 2), k.facing(at))


def nought(g, at, a, b, w, h, stroke, paint="RunnerWhite"):
    """A square 0 with rounded corners."""
    loops = []
    for q in (0, stroke):
        loop = k.rounded(a - w / 2 + q, a + w / 2 - q, b - h / 2 + q, b + h / 2 - q, 0.24 if q else 0.27, 4)
        fine = []
        for i, (u, v) in enumerate(itertools.pairwise(loop)):
            n = 6 if i % 5 == 4 else 1  # the straight sides bend with the skin
            fine += [(lerp(u[0], v[0], t / n), lerp(u[1], v[1], t / n)) for t in range(n)]
        loops.append(fine)
    n = len(loops[0])
    verts = [at(u * S, v * S, 0.0036) for loop in loops for u, v in loop]
    k.outward(g.mesh("Number", verts, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], paint, True), k.facing(at))["flat"] = True


def number(g, at, size=1.0):
    """The aircraft's number, 1000, 69 pixels long and 22.5 high."""
    h = 22.5 * size
    sheet_on(g, at, [(-34.5 * size, -h / 2), (-29.7 * size, -h / 2), (-29.7 * size, h / 2), (-34.5 * size, h / 2)], "RunnerWhite")
    for i in range(3):
        nought(g, at, (-17.6 + 21.6 * i) * size, 0, 18 * size, h, 4.7 * size)


def bars(g, at, a0, a1, b0, b1, n, slant, paint="RunnerWhite", share=0.55):
    """A row of leaning bars."""
    step = (a1 - a0 - slant) / (n - 1 + share)
    for i in range(n):
        a = a0 + i * step
        sheet_on(g, at, [(a, b0), (a + step * share, b0), (a + step * share + slant, b1), (a + slant, b1)], paint, m=2)


def chevrons(g, at, n, size, paint, gap=0.0036):
    for i in range(n):
        b = -i * size * 0.62
        for s in (1, -1):
            sheet_on(g, at, [(0, b - size * 0.45), (0, b - size * 0.15), (s * size * 0.6, b + size * 0.35), (s * size * 0.6, b + size * 0.05)], paint, gap, 2)


def wing_marks(g, wings):
    """Yellow edges, on both faces, and what stands on the elevons' hinges."""
    for f, w in wings.items():
        lead = lambda y: sample(w.rows, y * S)[0]
        for face in (1, -1):
            def strip(u, v):  # six pixels wide, square to the edge
                y = lerp(99.6, 140.2, v)
                way = Vector((0.8, (lead(y - 0.4) - lead(y + 0.4)) / S)).normalized()
                q = 6.0 * u ** 1.8
                x, y = lead(y) - q * way.x * S, (y - q * way.y) * S
                return w.at(y, max(0, sample(w.rows, y)[0] - x) / sample(w.rows, y)[1], face, 0.0026)
            k.outward(g.patch("Yellow leading edge", strip, "RunnerYellow", 8, 40), Vector((0, 0, face)))["flat"] = True
            tail = lambda u, v: w.at(lerp(lerp(91, 94.5, 1 - u), 146.4, v) * S, 1 - (1 - u) * 6.0 / (TAIL - sample(EDGE, lerp(91, 146.4, v))[0]), face, 0.0026)
            k.outward(g.patch("Yellow trailing edge", tail, "RunnerYellow", 5, 20), Vector((0, 0, face)))["flat"] = True


def hinges(g, top, up):
    """The plate and arm over each elevon's hinge, with its screws, and the fairing beside it."""
    for f in (1, -1):
        c = Vector(top(*on(HINGE - 1, f * 121.5), 0))
        with placed(g, Matrix.Translation(c) @ Matrix.Diagonal((1, f, up, 1))):
            k.prism(g, "Hinge plate", [(-2.6 * S, -2.0 * S), (2.6 * S, -2.0 * S), (2.6 * S, 1.7 * S), (1.7 * S, 2.3 * S), (-1.7 * S, 2.3 * S), (-2.6 * S, 1.7 * S)], 11 * S, -3 * S, "RunnerBlack", r=0.5 * S, trim=0.8 * S)
            k.prism(g, "Hinge arm", [(-1.3 * S, -2.6 * S), (1.3 * S, -2.6 * S), (1.3 * S, 1.3 * S), (0.7 * S, 2.0 * S), (-0.7 * S, 2.0 * S), (-1.3 * S, 1.3 * S)], -2 * S, -23 * S, "RunnerBlack", r=0.4 * S, trim=0.8 * S)
            g.tube("Hinge pin", (-0.8 * S, -3.6 * S, 0.9 * S), (-0.8 * S, 3.6 * S, 0.9 * S), 1.0 * S, "RunnerSteel", n=14)
            for d in (8, 3.6):
                g.tube("Hinge screw", (d * S, 0, 2.0 * S), (d * S, 0, 2.55 * S), 1.25 * S, "RunnerSteel", n=16)
                g.tube("Screw socket", (d * S, 0, 2.5 * S), (d * S, 0, 2.6 * S), 0.65 * S, "RunnerPit", n=6)
            g.tube("Arm screw", (-20 * S, 0, 1.6 * S), (-20 * S, 0, 2.3 * S), 0.9 * S, "RunnerSteel", n=12)
        for y in (72, 139):  # smaller hinges
            c = Vector(top(*on(HINGE - 0.7, f * y), 0))
            g.box("Small hinge", c, (7 * S, 2.0 * S, 1.4 * S), "RunnerBlack")


def markings(g, skins, smooth, wings, hinge):
    wing_marks(g, wings)
    gold = "RunnerGold"
    for up, top in skins.items():
        line = lambda *paths, paint=gold, wide=0.75, lift=0.0026: seams(g, top, [[on(*q) for q in path] for path in paths], wide * S, paint, lift, 4 * S)
        smoothly = lambda pts, n=6: [(q.x, q.y) for q in curve([(d, y, 0) for d, y in pts], n)]
        hinges(g, top, up)
        for f in (1, -1):
            line(smoothly([(173, f * 28), (173.5, f * 38), (177, f * 46), (186, f * 54), (212, f * 77), (237, f * 94.5)], 5))
            line(smoothly([(318, f * 132.0), (323.5, f * 131), (327, f * 127.5), (327.8, f * 121), (326.5, f * 100), (325, f * 72), (326.5, f * 65.5), (330.5, f * 63.6)], 4))
            line([(d, f * (reach(d) + 1.5)) for d in range(180, 352, 10)])  # round the leg's bay
            line([(188, f * 62), (188, f * 70.5)], [(252, f * 60.5), (252, f * 97)], paint="RunnerSeam", wide=0.5, lift=0.0026)
            line([(TAIL - 62, f * 122), (TAIL - 7, f * 122)], paint="RunnerSeam", wide=0.5, lift=0.0026)
            line([(336, f * 66), (336, f * 143.5)], paint="RunnerWeave", wide=0.8, lift=0.0026)
            line([(hinge(y) + 4, f * y) for y in range(8, 56, 6)], paint=gold, wide=0.6)
            fasteners(g, top, [on(d, f * (reach(d) + 3.4)) for d in range(190, 352, 18)], 0.55 * S, "RunnerDull", 0.0029, 8)
            fasteners(g, top, [on(329.6, f * y) for y in range(68, 118, 8)] + [on(338.5, f * y) for y in range(68, 145, 11)], 0.5 * S, "RunnerDull", 0.0029, 8)
            fasteners(g, top, [on(hinge(y) + 7.5, f * y) for y in (10, 22, 34, 46)] + [on(d, f * 53) for d in (384, 394, 404)], 0.6 * S, "RunnerDull", 0.0029, 8)
            # Marks at the elevons' tips and by their hinges.
            for i in range(7):
                d = 359 + 4.3 * i
                at = spot(top, d, f * 143.3, up)
                s = 1 if f * up > 0 else -1
                sheet_on(g, at, [(-2.7, 1.7 + s * 1.5), (-2.7, -0.7 + s * 1.5), (2.7, -0.7 - s * 1.5), (2.7, 1.7 - s * 1.5)], "RunnerWhite", m=2)
            at = spot(top, 326.5, f * 142, up)
            sheet_on(g, at, [(-1.6, -2.6 if f * up > 0 else 2.6), (-0.2, -3.0 if f * up > 0 else 3.0), (1.6, 2.6 if f * up > 0 else -2.6), (0.2, 3.0 if f * up > 0 else -3.0)], "RunnerWhite", m=2)
            at = spot(top, 330.0, f * 103, up)
            words(g, at, "NO STEP", 2, 0, 11)
            sheet_on(g, at, [(-8.5, -1.2), (-5.5, -1.2), (-7, 1.5)], "RunnerWhite", m=2)
            chevrons(g, spot(top, 157, f * DUCT, up), 3, 4.2, "RunnerWhite")
            chevrons(g, spot(top, 387, f * ENGINE, up), 3, 5.0, "RunnerYellow")
            tri = spot(top, 396, f * 50, up)
            sheet_on(g, tri, [(-7, -5), (7, -5), (0, 7.2)], "RunnerYellow", 0.0036)
            sheet_on(g, tri, [(-4.9, -3.8), (4.9, -3.8), (0, 4.8)], "RunnerDeep", 0.0046)
            sheet_on(g, tri, [(-0.5, -0.9), (0.5, -0.9), (0.8, 2.3), (-0.8, 2.3)], "RunnerYellow", 0.0056)
            sheet_on(g, tri, [(-0.6, -2.7), (0.6, -2.7), (0.6, -1.6), (-0.6, -1.6)], "RunnerYellow", 0.0056)
        left = up  # the number is on the left wing as one sees it with the nose up
        number(g, spot(top, 283, left * 79.3, up, True))
        at = spot(top, 224.5, -left * 72.5, up)
        bars(g, at, -11.5, 11.5, -4.4, 4.4, 12, -4.5)
        words(g, at, "TOP" if up > 0 else "BELLY", -6.8 if up > 0 else -4.6, -8.5, 9 if up > 0 else 13.4)
        at = spot(top, 300, -left * 93, up)
        words(g, at, "ANDURIL", -17, 3.6, 12)
        words(g, at, "ROADRUNNER", -15.2, 0.6, 15.6)
        words(g, at, "VTOL  AAV", -17.6, -2.4, 10.8)
        sheet_on(g, at, [(-6.5, 0.2), (22, 0.2), (22, 1.0), (-6.5, 1.0)], "RunnerWhite")
        sheet_on(g, at, [(21.2, -0.9), (22, -0.9), (22, 2.1), (21.2, 2.1)], "RunnerWhite")
        at = spot(top, 271, -left * 57.0, up)  # a white target over the duct
        for r, paint, gap in ((2.9, "RunnerWhite", 0.0036), (1.0, "RunnerPit", 0.0046)):
            k.disc(g, at, r * S, paint, gap, 24)
        at = spot(top, 386, -left * 30, up, True)
        words(g, at, "DANGER", 0, 4.2, 19)
        words(g, at, "JET BLAST", 0, -3.6, 19)


def spine(g, smooth):
    """What the open legs bare: troughs for the struts, latches, a battery box, grab handles and the struts' yoke."""
    for up in (1, -1):
        base = smooth[up]
        z = lambda d, y: Vector(base(*on(d, y), 0)).z * up
        with placed(g, Matrix.Diagonal((1, up, up, 1))):
            at = lambda d, y, drop=0.0: Vector((X(d), y * S, z(d, up * y) - drop * S))
            for y in (17.6, 6.4):
                for f in (1, -1):
                    g.line("Spine rail", [at(d, f * y, 3.4 if y > 10 else 1.2) for d in range(182, 318, 9)], (1.5 if y > 10 else 1.1) * S, "RunnerCarbon" if y > 10 else "RunnerBlack", 12)
            g.line("Spine seam", [at(d, 0, -0.02) for d in range(176, 313, 8)], 0.28 * S, "RunnerSeam", 6)
            for d in (192, 214, 236, 258, 280):
                for f in (1, -1):
                    g.tube("Spine screw", at(d, f * 2.9, 0.2), at(d, f * 2.9, -0.25), 0.75 * S, "RunnerDull", n=10)
            for f in (1, -1):  # clips along the troughs
                for d in (205, 240, 275):
                    g.box("Trough clip", P(d, f * 12, 13.1), (3.5 * S, 8.4 * S, 1.2 * S), "RunnerDull")
                    g.line("Trough cable", curve([P(184, f * 9.4, 13.3), P(d, f * 9.2, 14.2), P(314, f * 9.4, 13.3)], 5), 0.55 * S, "Hose", 6)
                # The latch that holds the foot, at the front.
                c = at(181, f * 12, 2.2)
                g.box("Latch", c, (7 * S, 7 * S, 3.0 * S), "RunnerDull", 0.6 * S)
                g.tube("Latch pin", c + Vector((0, -4.6 * S, 0.7 * S)), c + Vector((0, 4.6 * S, 0.7 * S)), 1.0 * S, "RunnerSteel", n=14)
                for q in (-2.2, 2.2):
                    g.tube("Latch bolt", c + Vector((q * S, 0, 1.2 * S)), c + Vector((q * S, 0, 1.9 * S)), 0.8 * S, "RunnerSteel", n=6)
            # The yoke that the struts are pinned to.
            d, y, h = BRACKET
            g.tube("Yoke shaft", P(d, -18, h), P(d, 18, h), 1.9 * S, "RunnerSteel", n=20)
            k.prism(g, "Yoke", [(-6.5 * S, 15 * S), (6.5 * S, 15 * S), (6.5 * S, 23 * S), (3.6 * S, 26.4 * S), (-3.6 * S, 26.4 * S), (-6.5 * S, 23 * S)], X(d - 6), X(d + 5.5), "RunnerDull", r=1.2 * S, trim=0.8 * S)
            for f in (1, -1):
                k.prism(g, "Yoke cheek", [(f * 15.6 * S, 12 * S), (f * 18.2 * S, 12 * S), (f * 18.2 * S, 22.6 * S), (f * 16.9 * S, 23.8 * S), (f * 15.6 * S, 22.6 * S)], X(d - 5), X(d + 5), "RunnerDull", r=0.6 * S, trim=0.6 * S)
                for q in (-3.4, 3.4):
                    g.tube("Yoke bolt", P(d + q, f * 3.4, 26), P(d + q, f * 3.4, 27.4), 1.1 * S, "RunnerSteel", n=6)
                g.tube("Yoke nut", P(d, f * 18, h), P(d, f * 19.8, h), 2.5 * S, "RunnerSteel", 2.3 * S, 6)
                g.tube("Release lever", P(326, f * 20, 19.5), P(343, f * 7.5, 21.5), 1.1 * S, "RunnerBlack", 1.6 * S, 10)
                g.ball("Lever knob", P(326, f * 20, 20), (1.7 * S,) * 3, "RunnerSteel", 12, 8)
            # A black box in the bay on the left, and four grab handles over a grille on the right.
            turn = lambda d, y: Matrix.Translation(at(d, y, 3.4)) @ Matrix.Rotation(math.atan2(z(d, up * (y + 4)) - z(d, up * (y - 4)), 8 * S), 4, "X")
            with placed(g, turn(293, 32.5)):
                g.box("Battery box", (0, 0, 0.3 * S), (42 * S, 19 * S, 2.6 * S), "RunnerBlack", 1.2 * S)
                g.box("Battery lid", (0, 0, 1.6 * S), (34 * S, 13.5 * S, 0.7 * S), "RunnerDeep", 0.3 * S)
                for a, b in itertools.product((-19, 19), (-7.8, 7.8)):
                    g.tube("Box screw", (a * S, b * S, 1.5 * S), (a * S, b * S, 1.9 * S), 0.8 * S, "RunnerSteel", n=10)
                g.line("Box lead", curve([(-20 * S, -6 * S, 1 * S), (-25 * S, -8 * S, 1.2 * S), (-28 * S, -14 * S, 0.8 * S)], 5), 0.7 * S, "Hose", 8)
            with placed(g, turn(294, -31)):
                g.box("Handle tray", (0, 0, 0.2 * S), (44 * S, 21 * S, 1.6 * S), "RunnerPit", 0.5 * S)
                for i in range(5):
                    c = (16 - 8 * i) * S
                    g.line("Grab handle", curve([(c, -8.6 * S, 0.4 * S), (c, -7.6 * S, 1.5 * S), (c, 0, 1.9 * S), (c, 7.6 * S, 1.5 * S), (c, 8.6 * S, 0.4 * S)], 4), 1.2 * S, "RunnerBlack", 10)
                for a, b in itertools.product((-20.5, 20.5), (-8.5, 8.5)):
                    g.tube("Tray screw", (a * S, b * S, 0.9 * S), (a * S, b * S, 1.5 * S), 0.8 * S, "RunnerSteel", n=10)
            for f in (1, -1):  # joints and screws across the bays' floors
                floor = lambda x, yy, gap: Vector((x, yy, Vector(base(x, up * yy, 0)).z * up - 3.6 * S + gap))
                seams(g, floor, [[on(354, f * 8), on(354, f * 54)], [on(262, f * 20), on(262, f * 45)]], 0.6 * S, "RunnerSeam", 0.0026, 5 * S)
                fasteners(g, floor, [on(357, f * y) for y in (12, 22, 32, 42, 51)] + [on(d, f * (reach(d) - 3.5)) for d in range(196, 262, 13)] + [on(d, f * 20.5) for d in range(190, 268, 13)], 0.6 * S, "RunnerDull", 0.0029, 8)


def strut(g, a, b):
    """A telescopic strut: a thin rod, a middle stage, a collar and the thick barrel that ends at the foot."""
    stage = lambda name, t0, t1, r, paint, end=None, n=24: g.tube(name, a.lerp(b, t0), a.lerp(b, t1), r * S, paint, None if end is None else end * S, n)
    way = b - a
    stage("Strut eye", -0.008, 0.045, 2.7, "RunnerDull", 2.5)
    stage("Strut rod", 0.03, 0.30, 2.6, "RunnerBlack")
    stage("Strut stage", 0.285, 0.46, 3.9, "RunnerTube")
    stage("Strut collar", 0.44, 0.545, 4.5, "RunnerBlack")
    stage("Strut barrel", 0.53, 0.925, 4.7, "RunnerTube", n=28)
    stage("Strut end", 0.90, 0.985, 4.95, "RunnerBlack", 3.6, 28)
    for t, r, paint in ((0.045, 2.6, "RunnerSteel"), (0.285, 3.8, "RunnerBlack"), (0.445, 4.5, "RunnerDull"), (0.49, 4.5, "RunnerDull"), (0.54, 4.6, "RunnerDull"), (0.905, 4.9, "RunnerSteel"), (0.94, 4.4, "RunnerDull")):
        g.torus("Strut ring", a.lerp(b, t), way, r * S, 0.42 * S, paint, 20, 5)
    side = way.orthogonal().normalized()
    for t in (0.20, 0.235):
        g.tube("Strut button", a.lerp(b, t) - side * 2.9 * S, a.lerp(b, t) + side * 2.9 * S, 0.7 * S, "RunnerSteel", n=10)


def fairing(g, smooth, frame, hinge, opened):
    """One leg's flat carbon fairing, built in its bay, flush with the skin, and swung open about its skewed hinge. The port upper leg."""
    top = smooth[1]
    p, axis, angle = frame
    start = len(g.parts)
    m, n = 34, 12
    tip = lambda t: 179.2 + 9.5 * abs(2 * t - 1) ** 2.6

    def plan(s, t):
        y = lerp(RIB + 0.5, reach(lerp(366, 182, s)) - 0.6, t)
        return lerp(hinge(y) - 1.2, tip(t), s), y

    deep = lambda s, t: 1.3 + 1.9 * max(abs(2 * t - 1), 2 * s - 1, 1 - 9 * s) ** 9  # thicker at its rim
    verts = [Vector(top(*on(*plan(i / m, j / n)), 0)) - Vector((0, 0, low * deep(i / m, j / n) * S)) for low in (0, 1) for i in range(m + 1) for j in range(n + 1)]
    q, c = (m + 1) * (n + 1), m * (n + 1)
    rim = [i * (n + 1) for i in range(m)] + [c + j for j in range(n)] + [i * (n + 1) + n for i in range(m, 0, -1)] + [j for j in range(n, 0, -1)]
    faces = [(i * (n + 1) + j, i * (n + 1) + j + 1, (i + 1) * (n + 1) + j + 1, (i + 1) * (n + 1) + j) for i in range(m) for j in range(n)]
    faces += [tuple(q + v for v in t) for t in faces] + [(a, b, q + b, q + a) for a, b in zip(rim, rim[1:] + rim[:1])]
    k.crisp(k.recalc(g.mesh("Leg fairing", verts, faces, "RunnerCarbon", True)), 40)
    shape = [plan(i / 24, 0) for i in range(25)] + [plan(1, j / 10) for j in range(1, 10)] + [plan(i / 24, 1) for i in range(24, -1, -1)]
    mid = [sum(v[i] for v in shape) / len(shape) for i in (0, 1)]
    inner = [(lerp(mid[0], d, 0.975), lerp(mid[1], y, 0.90)) for d, y in shape]
    weave(g, top, (178, 388, 4, 58), lambda d, y: inside(inner, d, y), bend=top.normal)
    under = lambda x, y, gap: Vector(top(x, y, 0)) - Vector((0, 0, 1.3 * S + gap))
    line = lambda surface, *paths, paint="RunnerGold", wide=0.6: seams(g, surface, [[on(*v) for v in path] for path in paths], wide * S, paint, 0.0026, 5 * S)
    line(top, inner[2:-2], wide=0.45)
    fasteners(g, top, [on(*plan(s, t)) for s in (0.06, 0.16, 0.30, 0.46, 0.62, 0.78, 0.92) for t in (0.10, 0.90)], 0.6 * S, "RunnerDull", 0.0029, 8)
    # A wear plate along the outer face.
    c = [Vector(top(*on(*plan(s, 0.78)), 0)) for s in (0.34, 0.56)]
    g.line("Wear plate", [c[0], c[0].lerp(c[1], 0.5), c[1]], 1.3 * S, "RunnerDeep", 4)
    # The hinge's knuckles.
    for y0, y1 in ((8, 15), (22, 33), (40, 50)):
        a, b = (Vector(top(*on(hinge(y) - 0.2, y), 0)) - Vector((0, 0, 1.6 * S)) for y in (y0, y1))
        g.tube("Leg hinge", a, b, 1.5 * S, "RunnerDull", n=14)
    foot = Vector(top(*on(190.5, 15.4), 0)) - Vector((0, 0, 4.6 * S))
    if opened:
        weave(g, under, (186, 380, 8, 54), lambda d, y: inside([(lerp(mid[0], d_, 0.95), lerp(mid[1], y_, 0.80)) for d_, y_ in shape], d, y), bend=lambda x, y: -top.normal(x, y))
        # Stiffeners and the cleat that the strut is pinned to.
        for t in (0.30, 0.70):
            path = [on(*plan(s, t)) for s in np.linspace(0.08, 0.80, 14)]
            g.line("Stiffener", [under(*v, 0) for v in path], 0.8 * S, "RunnerDeep", 8)
        for s in (-1, 1):
            g.box("Foot cleat", foot + Vector((0, s * 5.3 * S, 1.3 * S)), (11 * S, 1.7 * S, 7.0 * S), "RunnerBlack", 0.5 * S)
            g.tube("Foot nut", foot + Vector((0, s * 6.0 * S, 0)), foot + Vector((0, s * 7.6 * S, 0)), 1.9 * S, "RunnerSteel", n=6)
        g.tube("Foot pin", foot - Vector((0, 6.4 * S, 0)), foot + Vector((0, 6.4 * S, 0)), 1.5 * S, "RunnerSteel", n=16)
        g.box("Foot block", foot + Vector((3.5 * S, 0, 2.2 * S)), (12 * S, 9 * S, 3.0 * S), "RunnerBlack", 0.8 * S)
        for a, b in ((7.5, 3.0), (7.5, -3.0)):
            c = foot + Vector((a * S, b * S, 0.8 * S))
            g.tube("Foot bolt", c, c - Vector((0, 0, 1.1 * S)), 1.1 * S, "RunnerSteel", n=8)
    # A rubber sole round the tip.
    sole = [Vector(top(*on(*plan(1, t)), 0)) + Vector((0.15 * S, 0, -1.5 * S)) for t in np.linspace(0.05, 0.95, 15)]
    g.line("Foot sole", sole, 1.75 * S, "Rubber", 10)
    if opened:
        turn = Matrix.Translation(p) @ Matrix.Rotation(angle, 4, axis) @ Matrix.Translation(-p)
        for obj in g.parts[start:]:
            obj.data.transform(turn)
        strut(g, P(*BRACKET), turn @ foot)


def legs(g, smooth, frame, hinge):
    for opened in (True, False):
        with g.gear(up=not opened):
            for f, up in itertools.product((1, -1), (1, -1)):
                with placed(g, Matrix.Diagonal((1, f, up, 1))):
                    fairing(g, smooth, frame, hinge, opened)


def fins(g):
    out = {}
    rows = [(15.3, 315, 94, 3.5), (22, 324, 85, 3.3), (62, 361.0, 48, 2.0), (66, 364.5, 44.5, 1.6), (67.6, 367, 42, 0.8)]
    for up in (1, -1):
        fin = g.wing([(h * S, X(d), c * S, 0, t * S) for h, d, c, t in rows], "RunnerCarbon", up, "Fin", None, True)
        k.recalc(fin.obj)
        fin_lead = lambda h, fin=fin: sample(fin.rows, h * S)[0] / S
        k.drill(g, fin.obj, [[(X(380), up * 21.5 * S), (X(380), up * 75 * S), (X(381.3), up * 75 * S), (X(381.3), up * 22.8 * S), (X(415), up * 22.8 * S), (X(415), up * 21.5 * S)]], lambda x, z, y: (x, y, z), -0.1, 0.1, "RunnerDeep")
        for face in (1, -1):
            side = lambda d, h, gap: fin.at(h * S, (d - MID + fin_lead(h)) / sample(fin.rows, h * S)[1] * S, face, gap)
            on_fin = lambda x, h, gap: side(MID - x / S, h / S, gap)
            weave(g, on_fin, (318, 408, 22, 65), lambda d, h: MID - fin_lead(h) + 1.5 < d < 407.5 and 20 < h < 66 and not 379 < d < 382.2, axis=1)
            paint = lambda outline, colour: k.tile(g, "Mark", side, outline, colour, 0.0026, (0, face, 0), 3, 4)
            paint([(402.6, 27.5), (408.7, 24.0), (408.7, 64.5), (402.6, 62.0)], "RunnerYellow")
            for i in range(2):
                paint([(371.5 + 3.6 * i, 60), (373.5 + 3.6 * i, 60), (372.2 + 3.6 * i, 65.4), (370.2 + 3.6 * i, 65.4)], "RunnerWhite")
            for i in range(3):
                paint([(387.0 + 3.6 * i, 60), (389.0 + 3.6 * i, 60), (387.7 + 3.6 * i, 65.4), (385.7 + 3.6 * i, 65.4)], "RunnerWhite")
            number(g, lambda a, b, gap: side(360 - a / S, 30 - up * face * b / S, gap), 0.46)
            fasteners(g, side, [(376.5, h) for h in (27, 37, 47, 57)] + [(384.5, h) for h in (27, 37, 47, 57)], 0.5 * S, "RunnerDull", 0.0029, 8)
            seams(g, side, [[(330, 24.5), (377, 24.5)]], 0.5 * S, "RunnerSeam", 0.0026, 5)
            for h in (28, 46, 60):
                c = Vector(side(380.6, h, 0))
                g.box("Rudder hinge", c, (7 * S, 1.3 * S, 2.2 * S), "RunnerBlack")


def nozzles(g):
    """Two swivelling tailpipes of bare metal, tinted by heat, on their gimbals."""
    for f in (1, -1):
        c = (0, f * ENGINE * S, 0)
        lathe = lambda name, rows, paint: turned(g, name, [(X(d), r * S) for d, r in rows], paint, 64, c, False)
        lathe("Engine case", [(387, 15.5), (392, 15.5), (394.5, 14.6), (395, 12)], "RunnerDull")
        bands = [(393, 12.2), (396, 13.2), (399.5, 13.3), (404, 13.0), (410, 12.7), (417, 12.4), (423.3, 12.15), (424, 12.05)]
        for i, paint in enumerate(("RunnerSoot", "RunnerHeatA", "RunnerHeatA", "RunnerHeatB", "RunnerHeatC", "RunnerHeatD", "RunnerHeatD")):
            lathe("Nozzle", bands[i:i + 2], paint)
        lathe("Nozzle lip", [(424, 12.05), (424.3, 11.85), (424, 11.6)], "RunnerLip")
        k.bore(g, "Nozzle bore", [[(X(d), (f * ENGINE + r * cos(t)) * S, r * S * sin(t)) for t in (i * tau / 64 for i in range(64))] for d, r in ((424, 11.6), (414, 11.7), (404, 11.9))], "RunnerHeatA")
        k.bore(g, "Nozzle throat", [[(X(d), (f * ENGINE + r * cos(t)) * S, r * S * sin(t)) for t in (i * tau / 64 for i in range(64))] for d, r in ((404, 11.9), (396, 11.6), (389, 11.2))], "RunnerSoot")
        k.fan(g, X(390), (f * ENGINE * S, 0), 11.1 * S, 19, "RunnerHeatA", "RunnerDull", -1)


def tail_fittings(g):
    """The links that swing the nozzles, and the pipes and wires behind the bulkhead."""
    for f, up in itertools.product((1, -1), (1, -1)):
        a, b = P(389, f * 4.2, up * 7.5), P(411, f * 6.4, up * 4.5)
        g.tube("Nozzle link", a.lerp(b, 0.45), b, 0.75 * S, "RunnerLip", n=12)
        g.tube("Link barrel", a, a.lerp(b, 0.55), 1.35 * S, "RunnerDull", n=16)
        g.ball("Link end", b, (1.5 * S,) * 3, "RunnerSteel", 14, 8)
        g.box("Nozzle lug", P(411.5, f * 7.3, up * 3.6), (4 * S, 2.2 * S, 2.4 * S), "RunnerHeatC", 0.4 * S)
        a, b = P(389, f * 36.5, up * 6.5), P(408, f * 32.6, up * 4.0)
        g.tube("Nozzle link", a.lerp(b, 0.45), b, 0.75 * S, "RunnerLip", n=12)
        g.tube("Link barrel", a, a.lerp(b, 0.55), 1.35 * S, "RunnerDull", n=16)
        g.ball("Link end", b, (1.4 * S,) * 3, "RunnerSteel", 14, 8)
        g.box("Nozzle lug", P(408.5, f * 31.8, up * 3.0), (4 * S, 2.2 * S, 2.4 * S), "RunnerHeatC", 0.4 * S)
        for i, paint in enumerate(("Wire", "Hose", "Hose")):
            g.line("Tail wire", curve([P(387, f * (40 + 3 * i), up * 7), P(392, f * (40 + 3 * i), up * 7.5), P(396, f * (42 + 3 * i), up * 4), P(393, f * (45 + 3 * i), up * 1), P(387, f * (46 + 3 * i), up * 0.5)], 5), 0.5 * S, paint, 6)
        g.tube("Bulkhead boss", P(387.5, f * 48, up * 5), P(390.5, f * 48, up * 5), 2.2 * S, "RunnerDull", n=14)
    for f in (1, -1):
        g.torus("Gimbal ring", P(400.5, f * ENGINE, 0), (1, 0, 0), 13.5 * S, 0.55 * S, "RunnerSteel", 56, 8)
        g.torus("Clamp ring", P(394, f * ENGINE, 0), (1, 0, 0), 14.4 * S, 0.8 * S, "RunnerSteel", 56, 8)


def gather(g, size=0.45):
    """Join the small parts of one paint: 800 loose ones would cost more in names than in triangles."""
    groups = {}
    for obj in g.parts:
        if len(obj.data.materials) == 1 and max(obj.dimensions) < size and not obj.name.startswith("Carbon weave"):
            state = obj.name.split("_")[0] if obj.name.startswith(("Gear_", "Stowed_")) else ""
            groups.setdefault((state, obj.data.materials[0].name, bool(obj.get("flat"))), []).append(obj)
    for objs in groups.values():
        if len(objs) > 1:
            gone = objs[1:]
            g.parts[:] = [obj for obj in g.parts if obj not in gone]
            with bpy.context.temp_override(active_object=objs[0], object=objs[0], selected_objects=objs, selected_editable_objects=objs):
                bpy.ops.object.join()


def roadrunner(g):
    obj, wings, smooth, frame, hinge = carcass(g)
    nose(g)
    first = len(g.parts)
    intakes(g)
    tubes = [part for part in g.parts[first:] if part.name.startswith("Intake tube")]
    first = len(g.parts)
    saddle(g, smooth)
    solid = [obj, *(w.obj for w in wings.values()), *tubes, *g.parts[first:]]
    skins = {up: skin(solid, up) for up in (1, -1)}
    eye(g, skins[1])
    for top in skins.values():
        weave(g, top, (150, 414, -147, 147), lambda d, y: (d > 176 or d > 163 and abs(y) > 17 or abs(y) > 36) and abs(y) < 146.2 and (abs(y) < 60 or d < 399.5 and not (331.8 < d < 334.8 or d > 331 and abs(y) < 63)), bend=top.normal)
    markings(g, skins, smooth, wings, hinge)
    spine(g, smooth)
    fins(g)
    nozzles(g)
    tail_fittings(g)
    legs(g, smooth, frame, hinge)
    k.quiet(g, 0.045)
    for obj in g.parts:
        obj.visible_shadow = not obj.get("flat")  # paint throws no shadow in Blender's renders
    gather(g)


EXHIBITS = {"roadrunner": ("Roadrunner", roadrunner)}
