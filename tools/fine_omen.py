"""The detailed Omen, a hybrid-electric aircraft that stands on its tail to take off and land, undersides included, unarmed.

Measured from three photographs of the aircraft standing (one square on, one from each front quarter): their cameras were solved
together from 26 points that the pictures share, mirrored about the middle, which puts most of them within 4 pixels and all within 7. Only the
height is published, about 3 m standing, so every length here is in metres on that scale; the span comes out at 7.3 m. `x` runs forward
from the wing's tip, `y` to port and `z` up. 1 unit is 2.02 m.

Which way up: the gold, deep-browed side of the body is its back. The box tail is on that side, a high tail joining two fins as on any
twin boom; the "NO STEP" marks and the wing's fuller camber are there too; and the legs that fold are on the other side, the belly.
Estimated: the belly and the wing's underside, which no photograph shows, the thickness of the wing, the propellers' twist, small text.
"""

import itertools
import math
from bisect import bisect_right
from math import cos, pi, sin, tau

from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import fine_kit as k
from fine_kit import Hull, fasteners, hatch, placed, seams, tile, turned
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "OmenGraphite": "4b4b53", "OmenBlack": "26272b", "OmenGloss": "141518", "OmenBelly": "303137", "OmenPale": "63636c", "OmenSeam": "17181b", "OmenLine": "8b8c93",
    "OmenGold": "cba04a", "OmenGoldDark": "a98336", "OmenGoldTrim": "d09a35", "OmenText": "e9eaec", "OmenLeaf": "d5d7d8", "OmenTag": "a9abb0", "OmenSteel": "a6a9ad", "OmenLamp": "ffe6a0",
    "OmenGreen": "2f8a55", "OmenRed": "c9413a", "OmenVoid": "0b0c0e", "OmenLens": "141a24", "OmenPad": "1c1d1f",
}
# Metalness, roughness and the weight of a clear coat.
FINISH = {
    "OmenGraphite": (0.05, 0.36, 0.40), "OmenBlack": (0.05, 0.36, 0.40), "OmenBelly": (0.05, 0.38, 0.40), "OmenPale": (0.05, 0.36, 0.40), "OmenGloss": (0.05, 0.24, 0.50),
    "OmenGold": (0.55, 0.32, 0.45), "OmenGoldDark": (0.55, 0.36, 0.40), "OmenGoldTrim": (0.35, 0.34, 0.45), "OmenLeaf": (0.0, 0.42, 0.30), "OmenSteel": (1, 0.28, 0), "OmenLens": (0, 0.08, 1),
}

S, MID = 0.495, Vector((0.19, 0, -0.19))  # units to a metre, and the point that becomes the origin
UNITS = Matrix.Scale(S, 4) @ Matrix.Translation(-MID)
NACELLE, AXIS, DISC, RADIUS = 1.350, -0.258, 0.335, 0.830  # the propellers' shafts, discs and reach
ease = k.k_ease

# x, half width of the flat back, top, half width at the chine, chine, half width of the flat belly, bottom, softness of the back's edge
BODY = [
    (-0.852, 0.004, -0.132, 0.008, -0.146, 0.004, -0.215, 0.5), (-0.835, 0.010, -0.126, 0.026, -0.144, 0.010, -0.300, 0.5), (-0.800, 0.022, -0.116, 0.066, -0.140, 0.022, -0.368, 0.5), (-0.740, 0.040, -0.099, 0.140, -0.134, 0.036, -0.412, 0.5),
    (-0.680, 0.058, -0.082, 0.215, -0.128, 0.052, -0.436, 0.5), (-0.600, 0.085, -0.058, 0.312, -0.120, 0.074, -0.458, 0.5), (-0.500, 0.105, -0.028, 0.412, -0.112, 0.100, -0.482, 0.5), (-0.400, 0.118, 0.004, 0.440, -0.106, 0.124, -0.504, 0.5),
    (-0.200, 0.115, 0.054, 0.412, -0.101, 0.155, -0.542, 0.5), (0.000, 0.120, 0.076, 0.400, -0.100, 0.172, -0.568, 0.48), (0.100, 0.134, 0.074, 0.392, -0.106, 0.180, -0.586, 0.42), (0.200, 0.150, 0.067, 0.358, -0.117, 0.182, -0.594, 0.34),
    (0.300, 0.150, 0.063, 0.325, -0.131, 0.184, -0.598, 0.26), (0.400, 0.148, 0.061, 0.307, -0.146, 0.184, -0.600, 0.20), (0.550, 0.147, 0.058, 0.301, -0.166, 0.183, -0.600, 0.18), (0.710, 0.145, 0.051, 0.297, -0.190, 0.181, -0.600, 0.18),
    (0.870, 0.143, 0.037, 0.287, -0.221, 0.176, -0.598, 0.20), (1.030, 0.139, 0.012, 0.269, -0.255, 0.168, -0.594, 0.22), (1.190, 0.133, -0.031, 0.246, -0.298, 0.156, -0.586, 0.25), (1.350, 0.123, -0.098, 0.211, -0.338, 0.136, -0.573, 0.28),
    (1.500, 0.108, -0.204, 0.160, -0.385, 0.110, -0.553, 0.32), (1.585, 0.096, -0.303, 0.132, -0.418, 0.092, -0.538, 0.36), (1.645, 0.080, -0.392, 0.107, -0.444, 0.074, -0.523, 0.40), (1.680, 0.062, -0.440, 0.084, -0.462, 0.056, -0.508, 0.45), (1.696, 0.040, -0.466, 0.056, -0.473, 0.032, -0.484, 0.5),
]


def bend(a, p, b, share):
    """A corner rounded off over a share of both its sides, as three control points."""
    return p.lerp(a, share), p, p.lerp(b, share)


class Shark(Hull):
    """A body with a flat back and belly, sides that fall to a chine, and a soft edge between them. As on any Hull the angle runs
    from the port chine (0) over the back to starboard (pi), and round the keel (1.5 pi)."""

    def __init__(self, g, name, rows, paint, steps, sides):
        self.fine = smooth_rows(rows, steps)
        self.xs = [r[0] for r in self.fine]
        super().__init__(g, name, rows, paint, steps, sides)

    def row(self, x):
        i = min(max(bisect_right(self.xs, x) - 1, 0), len(self.xs) - 2)
        a, b = self.fine[i], self.fine[i + 1]
        t = min(1, max(0, (x - a[0]) / (b[0] - a[0])))
        return [lerp(p, q, t) for p, q in zip(a[1:], b[1:])]

    def outline(self, x, t):
        """The port half from the back's middle (t = 0) by the chine (0.5) to the keel (1)."""
        flat, top, wide, chine, low, bottom, soft = self.row(x)
        crown = 0.05 * flat
        pts = [Vector((0, top)), Vector((flat, top - crown)), Vector((wide, chine)), Vector((low, bottom + 0.06 * low)), Vector((0, bottom))]
        shares = [min(0.48, soft), 0.10 if x < 0.1 else 0.10 + 0.14 * ease((x - 1.2) / 0.4), 0.42]
        cuts = [(0.20, 0.36), (0.46, 0.54), (0.70, 0.88)]
        corners = [bend(pts[i], pts[i + 1], pts[i + 2], shares[i]) for i in range(3)]
        t = min(1, max(0, t))
        before, last = pts[0], 0.0
        for (t0, t1), (a, p, b) in zip(cuts, corners):
            if t < t0:
                return before.lerp(a, (t - last) / (t0 - last))
            if t <= t1:
                u = (t - t0) / (t1 - t0)
                return a.lerp(p, u).lerp(p.lerp(b, u), u)
            before, last = b, t1
        return before.lerp(pts[4], (t - last) / (1 - last))

    def point(self, x, a, gap=0):
        a %= tau
        side = 1 if a <= pi / 2 or a > 1.5 * pi else -1
        t = 0.5 - (a if a <= pi / 2 else a - tau if a > 1.5 * pi else pi - a) / pi
        p = self.outline(x, t)
        if gap:
            way = self.outline(x, min(1, t + 0.004)) - self.outline(x, max(0, t - 0.004))
            p = p + Vector((-way.y, way.x)).normalized() * gap if way.length > 1e-9 else p
        return (x, side * p.x, p.y)


def wing_rows():
    """Span, leading edge, chord, height and thickness. The root flares forward in the sweep that joins it to the body."""
    out = []
    for y, front, back, z, t in (
        (0.240, 0.420, -0.560, -0.170, 0.040), (0.300, 0.345, -0.545, -0.150, 0.058), (0.345, 0.240, -0.535, -0.132, 0.070), (0.408, 0.156, -0.522, -0.116, 0.072), (0.480, 0.108, -0.507, -0.107, 0.067), (0.580, 0.080, -0.496, -0.102, 0.061),
        (0.750, 0.066, -0.483, -0.102, 0.055), (1.000, 0.060, -0.463, -0.103, 0.050), (1.350, 0.050, -0.432, -0.101, 0.046), (2.000, 0.033, -0.376, -0.072, 0.037), (2.760, 0.018, -0.317, -0.037, 0.028), (3.300, 0.006, -0.276, -0.013, 0.021),
        (3.600, 0.000, -0.254, 0.000, 0.0175), (3.638, -0.004, -0.250, 0.001, 0.0155), (3.648, -0.014, -0.246, 0.001, 0.0110)):
        out.append((y, front, front - back, z, t))
    return out


def side_of(obj, want):
    """Turn a flat mark's faces towards `want`."""
    return k.outward(obj, Vector(want))


def skin(objects):
    """What a ray from above (or any other way) meets first on several parts, as a surface."""
    verts, faces = [], []
    for o in objects:
        first = len(verts)
        verts += [v.co.copy() for v in o.data.vertices]
        faces += [[first + i for i in f.vertices] for f in o.data.polygons]
    tree = BVHTree.FromPolygons(verts, faces)

    def over(x, y, gap):
        p = tree.ray_cast(Vector((x, y, 1)), Vector((0, 0, -1)))[0]
        return p + Vector((0, 0, gap))
    return over


def upward(g, over, text, x, y, width, paint="OmenText", gap=0.003):
    """Lettering on the back that climbs towards the nose."""
    side_of(k.letters(g, text, width, lambda a, b: over(x + a, y + b, gap), paint), (0, 0, 1))


def level(g, over, text, x, y, width, paint="OmenText", gap=0.003):
    """Lettering on the back that reads level while the aircraft stands."""
    side_of(k.letters(g, text, width, lambda a, b: over(x + b, y - a, gap), paint), (0, 0, 1))


def omen_body(g):
    """The body with its gold brow, the raised cowl over the back, the nameplates and the nose's joint."""
    hull = Shark(g, "Body", BODY, "OmenGraphite", 5, 128)
    k.second_paint(g, hull.obj, "OmenBelly", lambda c: c.z < hull.row(min(1.69, max(-0.85, c.x)))[3] - 1e-4)
    hull.obj.data.polygons[-1].use_smooth = True
    on = hull.point
    top = lambda s, t, gap: on(s, pi * (0.5 - t) % tau, gap)  # t from -0.5 (starboard chine) over the back to 0.5 (port)
    # Gold from the nose back to a level edge over the back, whose ends run forward down the sides.
    stop = lambda t: lerp(0.598, 0.800, max(0, min(1, (abs(t) - 0.28) / 0.20)))
    reach = 0.476
    g.patch("Gold brow", lambda u, v: top(lerp(stop((u - 0.5) * 2 * reach), 1.6955, v), (u - 0.5) * 2 * reach, 0.0022), "OmenGold", 72, 84, True)["flat"] = True
    seams(g, top, [[(stop(t), t) for t in (lerp(-reach, reach, i / 72) for i in range(73))]], 0.004, "OmenGoldDark", 0.0030, 0.03)
    # The joint where the nose comes off: a grey band with a dark line in it.
    joint = lambda t: lerp(1.352, 1.168, max(0, min(1, (abs(t) - 0.22) / 0.27)))
    g.patch("Nose band", lambda u, v: top(joint(u - 0.5) + lerp(-0.019, 0.019, v), (u - 0.5) * 0.99, 0.0036), "OmenPale", 72, 2, True)["flat"] = True
    seams(g, top, [[(joint(t), t) for t in (lerp(-0.495, 0.495, i / 72) for i in range(73))]], 0.006, "OmenSeam", 0.0046, 0.03)
    for f, name in ((1, "ANDURIL"), (-1, "EDGE")):  # the plates the makers' names stand on
        plate = [(1.172, 0.418), (1.168, 0.490), (0.930, 0.490), (0.972, 0.450), (0.992, 0.424), (1.130, 0.418)]
        tile(g, "Nameplate", lambda x, t, gap: top(x, f * t, gap), plate, "OmenPale", 0.0036, (0, f, 0.4), 4)
        seams(g, lambda x, t, gap: top(x, f * t, gap), [plate[2:] + plate[:1]], 0.003, "OmenGoldDark", 0.0040)
        c = 0.452
        slant = (Vector(top(1.06, f * (c + 0.01), 0)) - Vector(top(1.06, f * (c - 0.01), 0))).length / 0.02
        side_of(k.letters(g, name, 0.130 if f > 0 else 0.100, lambda a, b: top(1.062 - f * a, f * (c - b / slant), 0.0050), "OmenText" if f > 0 else "OmenSeam"), (0, f, 0.4))
    # Rows of small dimples over the gold.
    fasteners(g, top, [(0.72 + 0.022 * i, -0.09 + 0.020 * j + (0.010 if i % 2 else 0)) for i in range(18) for j in range(10)], 0.0032, "OmenGoldDark", 0.0030, 6, "Dimples")
    # Joints of the skin.
    ring = [(0.268, lerp(-0.5, 0.5, i / 64)) for i in range(65)]
    seams(g, top, [[p for p in ring if p[1] <= -0.24], [p for p in ring if abs(p[1]) < 0.22], [p for p in ring if p[1] >= 0.24]], 0.0045, "OmenSeam", 0.0016)
    belly = lambda x, t, gap: on(x, (1.5 * pi + pi * t) % tau, gap)  # t from -0.5 (starboard chine) by the keel to 0.5 (port)
    seams(g, belly, [[(x, lerp(-0.49, 0.49, i / 48)) for i in range(49)] for x in (1.17, 0.268, -0.30)], 0.0045, "OmenSeam", 0.0016)
    fasteners(g, belly, [(x + d, lerp(-0.46, 0.46, i / 30)) for x in (1.17, 0.268, -0.30) for d in (0.016, -0.016) for i in range(31)], 0.0034, "OmenLine", 0.0018)
    # The belly: a payload bay's doors, a flat window for its sensor, a service hatch and drains, all estimated.
    flat = hull_face(hull)
    seams(g, flat, [k.rounded(0.33, 1.10, -0.125, 0.125, 0.14), [(0.33, 0), (1.10, 0)]], 0.0055, "OmenSeam", 0.0016)
    fasteners(g, flat, [(lerp(0.37, 1.06, i / 14), f * 0.112) for i in range(15) for f in (1, -1)], 0.0036, "OmenLine", 0.0020)
    for x in (0.48, 0.95):
        for f in (1, -1):
            tile(g, "Door latch", flat, k.rounded(x - 0.020, x + 0.020, f * 0.022 - 0.008, f * 0.022 + 0.008, 0.49)[:-1], "OmenSteel", 0.0026, (0, 0, -1), 2)
    pod = Hull(g, "Sensor fairing", [(1.010, 0.004, 0.02, 0.006, -0.580, 1, 1), (1.045, 0.048, 0.02, 0.080, -0.580, 0.9, 0.9), (1.072, 0.066, 0.02, 0.128, -0.580, 0.82, 0.82), (1.105, 0.080, 0.02, 0.172, -0.580, 0.76, 0.76), (1.160, 0.090, 0.02, 0.212, -0.580, 0.72, 0.72),
                                      (1.210, 0.092, 0.02, 0.222, -0.580, 0.72, 0.72), (1.255, 0.090, 0.02, 0.204, -0.580, 0.72, 0.72), (1.290, 0.084, 0.02, 0.168, -0.578, 0.76, 0.76), (1.330, 0.072, 0.02, 0.112, -0.574, 0.82, 0.82), (1.365, 0.050, 0.02, 0.060, -0.570, 0.9, 0.9), (1.395, 0.004, 0.02, 0.006, -0.566, 1, 1)], "OmenBlack", 5, 64)
    glass = [(1.340, k.DOWN - 0.66), (1.340, k.DOWN + 0.66), (1.262, k.DOWN + 0.78), (1.262, k.DOWN - 0.78)]
    tile(g, "Sensor window", pod.point, glass, "OmenLens", 0.0030, (0.6, 0, -1), 6)
    seams(g, pod.point, [[*glass, glass[0]]], 0.007, "OmenPale", 0.0040, 0.01)
    seams(g, pod.point, [[(1.160, lerp(pi + 0.1, tau - 0.1, i / 32)) for i in range(33)]], 0.0045, "OmenSeam", 0.0016, 0.01)
    hatch(g, flat, -0.02, 0.17, -0.09, 0.09, "OmenSeam", "OmenLine", (5, 5), 0.14, 0.0045, r=0.0034)
    for x, y in ((-0.16, 0.05), (-0.16, -0.05), (-0.42, 0)):
        c, n = k.normal(flat, x, y)
        g.tube("Drain", c - n * 0.004, c + n * 0.010, 0.007, "OmenSteel", 0.0055, 14)
    for x, text in ((0.215, "PAYLOAD BAY"), (-0.225, "DRAIN")):
        side_of(k.letters(g, text, 0.085 if x > 0 else 0.045, lambda a, b: flat(x + b, a, 0.003), "OmenTag"), (0, 0, -1))
    for f in (1, -1):  # small legends and a button low on each side
        side = lambda x, up, gap: on(x, (0 if f > 0 else pi) - f * up, gap)
        k.knob(g, side, 0.955, 0.50, 0.010, 0.008, "OmenTag", "OmenSeam")
        u, v = 0.855, 0.50
        rate = (Vector(side(u, v + 0.02, 0)) - Vector(side(u, v - 0.02, 0))).length / 0.04
        side_of(k.letters(g, "STATIC PORT", 0.120, lambda a, b: side(u - f * a, v - b / rate, 0.003), "OmenTag"), (0, f, -0.3))
    return hull, top


def hull_face(hull):
    """The belly as a surface of (x, y)."""
    def at(x, y, gap):
        lo, hi = 0.5, 1.0
        for _ in range(24):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if hull.outline(x, mid).x > abs(y) else (lo, mid)
        return (x, y, hull.outline(x, lo).y - gap)
    return at


def omen_cowl(g, hull, top):
    """The raised cowl over the back, which ends in a round lip over the wing, and the lit slot behind it."""
    edge = lambda u: 0.120 + 0.155 * (1 - math.sqrt(max(0, 1 - abs(2 * u - 1) ** 2.3)))
    spread = lambda i: 0.5 + 0.5 * sin(pi * (i - 0.5))  # closer together where the lip turns
    half = lambda x: lerp(0.335, 0.300, ease((x - 0.15) / 0.5))

    def over(i, v):
        u = spread(i)
        x = lerp(edge(u), 0.575, v)
        t = (2 * u - 1) * half(x) * lerp(0.92, 1, ease(v * 2))
        rise = 0.020 * (1 - ease((x - edge(u)) / 0.33)) * ease((0.5 - abs(u - 0.5)) / 0.5 * 2.2 + 0.25)
        return Vector(top(x, t, 0.0012 + rise))
    g.patch("Cowl", over, "OmenGraphite", 48, 26, True)["flat"] = True
    n = 48
    lip = [over(i / n, 0) for i in range(n + 1)]
    foot = [Vector(top(edge(u) - 0.004, (2 * u - 1) * half(edge(u)) * 0.92, -0.004)) for u in (spread(i / n) for i in range(n + 1))]
    wall = g.mesh("Cowl lip", lip + foot, [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], "OmenSeam", True)
    side_of(wall, (-1, 0, 0.2))["flat"] = True
    g.line("Cowl edge", [p + Vector((0, 0, -0.002)) for p in lip], 0.0042, "OmenPale", 8)["flat"] = True
    return over


def strokes(g, surface, paths, paint, width, lift):
    """Letters drawn as bands of one width, in the units of (across, up), with mitred corners. `surface` takes (across, up, gap)."""
    pile = k.Pile()
    for j, path in enumerate(paths):  # each a hair above the last, where they cross
        shut = math.dist(path[0], path[-1]) < 1e-6
        p = [Vector(q) for q in path]
        ways = [(b - a).normalized() for a, b in itertools.pairwise(p)]
        rails = []
        for i, q in enumerate(p):
            a = ways[i - 1] if i or shut else ways[0]
            b = ways[i] if i < len(ways) else ways[0] if shut else ways[-1]
            n = Vector((-a.y - b.y, a.x + b.x)).normalized()
            n *= width / 2 / max(0.5, n.dot(Vector((-b.y, b.x))))
            rails.append((q + n, q - n))
        for (a, b), (c, d) in itertools.pairwise(rails):
            m = max(1, math.ceil((c - a).length / 0.02))
            strip = [surface(*side[0].lerp(side[1], i / m).lerp(other[0].lerp(other[1], i / m), q), lift + 0.0002 * j) for i in range(m + 1) for side, other in (((a, c), (b, d)),) for q in (0, 0.5, 1)]
            pile.add(strip, [(3 * i + e, 3 * i + e + 1, 3 * i + e + 4, 3 * i + e + 3) for i in range(m) for e in (0, 1)])
    return k.outward(pile.done(g, "Lettering", paint, True, True), Vector(surface(0, 0, 0.01)) - Vector(surface(0, 0, 0)))


def arc(x, y, rx, ry, a, b, n=18):
    return [(x + rx * cos(lerp(a, b, i / n)), y + ry * sin(lerp(a, b, i / n))) for i in range(n + 1)]


def wordmark():
    """"Omen" in plain round letters, 1 high (its O) and centred, and its length."""
    t, low = 0.085, 0.69 - 0.085  # half a stroke, and the top of a small letter's stroke
    n = lambda x, w: [[(x, 0), (x, 0.69)], [*arc(x + w / 2, low - w * 0.52, w / 2, w * 0.52, pi, 0), (x + w, 0)]]
    o = [arc(0.50, 0.50, 0.42, 0.42, 0, tau, 40)]
    m = n(1.19, 0.36) + [[*arc(1.19 + 0.54, low - 0.19, 0.18, 0.19, pi, 0), (1.91, 0)]]
    e = [[(2.15, 0.345), (2.68, 0.345)], arc(2.42, 0.345, 0.27, 0.262, -0.33, 1.70 * pi, 36)]
    return [[(x - 1.69, y - 0.5) for x, y in path] for path in o + m + e + n(2.99, 0.36)], 3.38 + t


def block(text):
    """Numerals with cut corners, 1 high and centred, and their length."""
    w, h, c = 0.60, 1.0, 0.17
    ring = lambda y0, y1: [(c, y0), (w - c, y0), (w, y0 + c), (w, y1 - c), (w - c, y1), (c, y1), (0, y1 - c), (0, y0 + c), (c, y0)]
    mid = h / 2
    shapes = {"0": [ring(0, h)], "8": [[(c, mid), (0, mid + c * 0.8), (0, h - c), (c, h), (w - c, h), (w, h - c), (w, mid + c * 0.8), (w - c, mid), (w, mid - c * 0.8), (w, c), (w - c, 0), (c, 0), (0, c), (0, mid - c * 0.8), (c, mid), (w - c, mid)]],
              "3": [[(0, h - c * 1.3), (0, h - c), (c, h), (w - c, h), (w, h - c), (w, mid + c * 0.8), (w - c, mid), (w, mid - c * 0.8), (w, c), (w - c, 0), (c, 0), (0, c), (0, c * 1.3)], [(0.20, mid), (w - c, mid)]],
              "2": [[(0, h - c * 1.3), (0, h - c), (c, h), (w - c, h), (w, h - c), (w, mid + c * 0.9), (w - c, mid), (c, mid - 0.06), (0, mid - c - 0.06), (0, 0), (w, 0)]]}
    step = 0.86
    long = step * (len(text) - 1) + w
    return [[(x + i * step - long / 2, y - 0.5) for x, y in path] for i, d in enumerate(text) for path in shapes[d]], long


class Box:
    """The box tail as one skin: a section carried along a path from the port nacelle up the fin, over the tailplane and down."""

    def __init__(self):
        r, n = 0.085, 8
        fin = [(1.381, -0.160, -0.424, -1.176, 0.062), (1.347, -0.040, -0.506, -1.182, 0.050), (1.325, 0.040, -0.560, -1.187, 0.040), (1.2475, 0.320, -0.742, -1.212, 0.034)]
        a, p, b = Vector((1.172, 0.585)), Vector((1.150, 0.668)), Vector((1.065, 0.672))
        arc = []
        for i in range(n + 1):
            t = i / n
            q = a.lerp(p, t).lerp(p.lerp(b, t), t)
            arc.append((q.x, q.y, lerp(-0.918, -0.948, t), lerp(-1.236, -1.246, t), 0.033))
        half = fin + arc + [(0.60, 0.673, -0.956, -1.246, 0.032), (0.0, 0.674, -0.958, -1.246, 0.032)]
        self.rows = half + [(-y, *rest) for y, *rest in reversed(half[:-1])]
        s, self.s = 0.0, [0.0]
        for p, q in itertools.pairwise(self.rows):
            s += math.dist(p[:2], q[:2])
            self.s.append(s)
        self.long = s

    def frame(self, s):
        i = min(max(bisect_right(self.s, s) - 1, 0), len(self.s) - 2)
        t = (s - self.s[i]) / (self.s[i + 1] - self.s[i])
        row = [lerp(a, b, t) for a, b in zip(self.rows[i], self.rows[i + 1])]
        tangent = lambda j: (Vector(self.rows[min(j + 1, len(self.rows) - 1)][:2]) - Vector(self.rows[max(j - 1, 0)][:2])).normalized()
        way = tangent(i).lerp(tangent(i + 1), t).normalized()
        return row, Vector((way.y, -way.x))  # the way out of the box

    def at(self, s, u, face=1, gap=0.0):
        (y, z, front, back, thick), out = self.frame(s)
        d = face * (thick * 0.66 * 2 * math.sqrt(max(0, u * (1 - u))) * (1 - 0.62 * u) + gap)
        return (front + (back - front) * u, y + out.x * d, z + out.y * d)

    def height(self, z, side=1):
        """How far along the path the port (or starboard) fin reaches a height."""
        for i in range(12):
            (_, a, *_), (_, b, *_) = self.rows[i], self.rows[i + 1]
            if a <= z <= b:
                s = lerp(self.s[i], self.s[i + 1], (z - a) / (b - a))
                return s if side > 0 else self.long - s
        raise ValueError(z)


def omen_tail(g):
    box = Box()
    n = 44
    stations = sorted({*box.s, *(lerp(0, box.long, i / 40) for i in range(41))})
    stations = [s for i, s in enumerate(stations) if i == 0 or s - stations[i - 1] > 1e-4]
    shell = k.recalc(g.loft("Box tail", [[box.at(s, (1 - cos(tau * i / n)) / 2, 1 if i < n / 2 else -1) for i in range(n)] for s in stations], "OmenBlack"))
    k.crisp(shell, 50)
    middle = box.long / 2
    for face in (1, -1):
        on = lambda s, u, gap: box.at(s, u, face, gap)
        up = (0, 0, face)
        # Gold along the tailplane's trailing edge, with its ends cut off at a slant.
        tile(g, "Gold edge", on, [(middle - 0.855, 0.930), (middle + 0.855, 0.930), (middle + 0.895, 0.999), (middle - 0.895, 0.999)], "OmenGoldTrim", 0.0022, up, 3, 0.06)
        seams(g, on, [[(middle - 0.895, 0.74), (middle + 0.895, 0.74)], [(middle, 0.74), (middle, 0.98)], *([(middle + f * 0.895, 0.74), (middle + f * 0.895, 0.985)] for f in (1, -1))], 0.0045, "OmenSeam", 0.0014, 0.05)
        for f in (1, -1):
            low, high = box.height(0.05, f), box.height(0.56, f)
            seams(g, on, [[(low, 0.79), (high, 0.79)], [(high, 0.79), (high, 0.985)], [(low, 0.79), (low, 0.985)]], 0.0045, "OmenSeam", 0.0014, 0.05)
            if face < 0:
                fasteners(g, on, [(lerp(low, high, i / 12), 0.20) for i in range(13)], 0.0032, "OmenLine", 0.0016)
        for s, text, u, w in ((-0.755, "NO STEP", 0.10, 0.098), (0.755, "NO STEP", 0.10, 0.098), (0, "NO LIFT", 0.68, 0.100)):
            side_of(k.letters(g, text, w, lambda a, b: on(middle + s + face * a, u - b / 0.29, 0.003), "OmenTag"), up)
    for f in (1, -1):  # the number on the outside of each fin, its lines parallel to the trailing edge
        c = Vector((-0.914, box.height(0.193, f)))
        lean = math.radians(11.5)

        def mark(a, b, gap=0.003):
            # As the aircraft stands, "up" is forward and the far end of a line lies towards the nacelle (starboard) or the box (port).
            a, b = a * cos(lean) + b * f * sin(lean), b * cos(lean) - a * f * sin(lean)
            s, x = c.y + a, c.x + b
            (_, _, front, back, _), _ = box.frame(s)
            return box.at(s, (front - x) / (front - back), 1, gap)
        digits, long = block("3028")
        high = 0.345 / (long + 0.2)
        strokes(g, mark, [[(a * high, b * high) for a, b in path] for path in digits], "OmenText", 0.021, 0.003)
        # A foot at each corner: a pointed fairing, a gold band and a rubber pad.
        y, z = f * 1.196, 0.612
        turned(g, "Foot fairing", [(-1.268, 0.040), (-1.150, 0.042), (-1.085, 0.037), (-1.030, 0.024), (-0.985, 0.009), (-0.970, 0.001)], "OmenBlack", 28, (0, y, z))
        turned(g, "Foot band", [(-1.292, 0.041), (-1.268, 0.0415)], "OmenGoldTrim", 28, (0, y, z))
        turned(g, "Foot pad", [(-1.311, 0.026), (-1.304, 0.035), (-1.292, 0.036)], "OmenPad", 28, (0, y, z))
        g.torus("Foot joint", (-1.268, y, z), (1, 0, 0), 0.0405, 0.0022, "OmenSeam", 28, 6)
        s0 = box.height(0.49, f)
        side_of(k.letters(g, "NO LIFT", 0.072, lambda a, b: box.at(s0 - b, 0.895 - a / 0.34, 1, 0.003), "OmenTag"), (0, f, 0.3))
    return box


# x, half width, height above and depth below the shaft's height, and the roundness above and below
POD = [
    (-1.184, 0.030, 0.150, 0.022, AXIS, 0.72, 0.9), (-1.120, 0.046, 0.158, 0.045, AXIS, 0.76, 0.9), (-1.000, 0.078, 0.172, 0.078, AXIS, 0.84, 0.9), (-0.880, 0.110, 0.186, 0.104, AXIS, 0.90, 0.92), (-0.740, 0.143, 0.200, 0.130, AXIS, 0.94, 0.94),
    (-0.600, 0.172, 0.212, 0.158, AXIS, 0.96, 0.95), (-0.450, 0.191, 0.226, 0.190, AXIS, 0.98, 0.95), (-0.250, 0.203, 0.243, 0.230, AXIS, 1, 0.94), (-0.050, 0.206, 0.247, 0.250, AXIS, 1, 0.93), (0.080, 0.205, 0.238, 0.250, AXIS, 1, 0.93),
    (0.170, 0.202, 0.221, 0.243, AXIS, 1, 0.94), (0.225, 0.198, 0.205, 0.232, AXIS, 1, 0.96), (0.243, 0.195, 0.197, 0.224, AXIS, 1, 0.97), (0.248, 0.190, 0.191, 0.215, AXIS, 1, 0.97),
]


def omen_nacelle(g, f):
    """A nacelle with its chin inlet, roundel, legends and gold heel."""
    y = f * NACELLE
    pod = Hull(g, "Nacelle", POD, "OmenBlack", 5, 72, y)
    on, down = pod.point, k.DOWN
    turned(g, "Shaft well", [(0.2485, 0.187), (0.2495, 0.160), (0.246, 0.02)], "OmenVoid", 48, (0, y, AXIS), caps=False)
    g.torus("Spinner gap ring", (0.245, y, AXIS), (1, 0, 0), 0.1905, 0.0035, "OmenSteel", 64, 8)
    # The chin inlet under the spinner: a gold lip round a dark mouth, and the fairing that runs back from it.
    w, mouth = 0.120, Vector((0.262, y, AXIS - 0.226))
    oval = lambda x, q, dz=0.0: [(x, y + w * q * math.copysign(abs(cos(a)) ** 0.8, cos(a)), mouth.z + dz + 0.036 * (q if q > 0.5 else 0.5) * math.copysign(abs(sin(a)) ** 0.85, sin(a))) for a in (i * tau / 48 for i in range(48))]
    k.recalc(g.loft("Chin fairing", [oval(-0.34, 0.50, 0.030), oval(-0.20, 0.78, 0.014), oval(-0.05, 0.94, 0.004), oval(0.10, 1.0), oval(0.235, 1.0)], "OmenBlack"))
    lip = [(0.235, 1.0), (0.250, 1.01), (0.259, 0.985), (0.262, 0.95), (0.259, 0.905), (0.235, 0.88)]
    k.recalc(g.loft("Inlet lip", [[(x, y + (p[1] - y) * q, mouth.z + (p[2] - mouth.z) * (1 - (1 - q) * 3.2)) for p in oval(x, 1.0)] for x, q in lip], "OmenGoldTrim", False))
    k.bore(g, "Inlet duct", [[(x, y + (p[1] - y) * 0.88, mouth.z + (p[2] - mouth.z) * 0.62) for p in oval(x, 1.0)] for x in (0.100, 0.240)], "OmenVoid")
    g.box("Inlet vane", (0.215, y, mouth.z), (0.050, 0.006, 0.046), "OmenSteel")
    k.tile(g, "Inlet wall", lambda a, b, gap: (0.150 + gap, y + a, mouth.z + b), [(-0.108, -0.022), (0.108, -0.022), (0.108, 0.022), (-0.108, 0.022)], "OmenVoid", 0, (1, 0, 0), 1)
    # The cover under the engine bay, with a cooling grille each side.
    seams(g, on, [[(0.160, a), (-0.380, a), (-0.380, 2 * down - a), (0.160, 2 * down - a), (0.160, a)] for a in (down - 1.05,)], 0.0045, "OmenSeam", 0.0014)
    fasteners(g, on, [(lerp(0.140, -0.360, i / 12), down + s * 1.00) for i in range(13) for s in (1, -1)], 0.0036, "OmenLine", 0.0018)
    for a in (down - 0.62, down + 0.62):
        k.louvres(g, on, -0.300, -0.060, a - 0.24, a + 0.24, 9, "OmenBlack", 0.0045)
        seams(g, on, [[(p, q) for p, q in k.rounded(-0.315, -0.045, a - 0.28, a + 0.28, 0.2)]], 0.0045, "OmenSeam", 0.0016)
    # A pill on the back with its legend, and a button under it.
    back = lambda x, v, gap: on(x, pi / 2 - v / 0.205, gap)  # v to port
    tile(g, "Legend pill", back, k.rounded(-0.030, 0.135, -0.021, 0.021, 0.49)[:-1], "OmenPale", 0.0024, (0, 0, 1), 3)
    side_of(k.letters(g, "ROTOR", 0.080, lambda a, b: back(0.035 + a, b, 0.0040), "OmenText"), (0, 0, 1))
    k.disc(g, lambda a, b, gap: back(0.105 + b, a, gap), 0.009, "OmenText", 0.0040, 16)
    k.knob(g, back, -0.085, 0, 0.010, 0.007, "OmenPale", "OmenSeam")
    # The roundel on the outside, with the red at its leading side.
    flat = (0 if f > 0 else pi) + f * 0.46
    rate = (Vector(on(-0.68, flat + 0.05, 0)) - Vector(on(-0.68, flat - 0.05, 0))).length / 0.1
    side = lambda a, b, gap: on(-0.680 + b, flat + a / rate, gap)
    for r, paint, gap in ((0.060, "OmenGreen", 0.0022), (0.045, "OmenText", 0.0032), (0.019, "OmenVoid", 0.0050)):
        k.disc(g, side, r, paint, gap, 40)
    tile(g, "Roundel bar", side, [(0.014, 0.014), (0.059, 0.017), (0.059, -0.017), (0.014, -0.014)], "OmenRed", 0.0042, (0, f, 0), 2)
    k.knob(g, side, 0.0, -0.205, 0.007, 0.006, "OmenText")
    side_of(k.letters(g, "GND", 0.050, lambda a, b: side(-0.01 - b, -0.262 + a, 0.003), "OmenText"), (0, f, 0))
    # A gold corner at the heel, and a white light in the end.
    for s in (1, -1):
        skin_ = lambda x, v, gap: on(x, (0 if s > 0 else pi) - s * v, gap)
        tile(g, "Gold heel", skin_, [(-1.1835, -0.30), (-1.1835, 1.45), (-1.135, 1.45), (-1.100, 1.20)], "OmenGoldTrim", 0.0024, (0, s, -0.2), 4)
    g.ball("Tail light", (-1.184, y, AXIS + 0.085), (0.010, 0.012, 0.020), "OmenLamp", 18, 10)
    return pod


def omen_leg(g, f):
    """A leg as it stands: a shell shaped like the nacelle's belly with a pale lining, two thin stays and a gold-heeled foot."""
    y = f * NACELLE
    hinge, toe = Vector((-0.440, 0, -0.350)), Vector((-1.272, 0, -1.004))
    way = (toe - hinge).normalized()
    out = Vector((way.z, 0, -way.x))  # away from the nacelle
    out = out if out.z < 0 else -out
    long = (toe - hinge).length
    rows = smooth_rows([(0.00, 0.150, 0.060), (0.10, 0.172, 0.110), (0.25, 0.186, 0.118), (0.45, 0.176, 0.106), (0.65, 0.148, 0.092), (0.82, 0.110, 0.078), (0.93, 0.080, 0.064), (1.0, 0.062, 0.048)], 4)

    def shell(t, a, gap=0.0):  # a from 0 (port edge) round the outside to pi (starboard edge)
        w, d = sample(rows, t)
        c, s = cos(a), sin(a)
        shape = lambda v, e: math.copysign(abs(v) ** e, v)
        p = hinge + way * (t * long) + out * ((d + gap) * shape(s, 0.62))
        return Vector((p.x, y + (w + gap) * shape(c, 0.62), p.z))

    n, m = 36, 40
    sheet_ = [[shell(j / m, pi * i / n) for i in range(n + 1)] for j in range(m + 1)]
    ring = lambda row, j: row + [Vector((p.x, lerp(row[-1].y, row[0].y, q), p.z)) + out * 0.014 for q in (0.06, 0.94) for p in (row[-1].lerp(row[0], q),)]
    body = k.recalc(g.loft("Leg", [ring(r, j) for j, r in enumerate(sheet_)], "OmenBlack"))
    k.crisp(body, 40)
    inner = lambda t, v, gap: hinge + way * (t * long) + Vector((0, y + v * sample(rows, t)[0], 0)) + out * (0.014 - gap)
    face = -out
    tile(g, "Leg lining", inner, [(0.02, -0.86), (0.985, -0.84), (0.985, 0.84), (0.02, 0.86)], "OmenLeaf", 0.003, face, 8, 0.05)
    for a, b in (((0.03, -0.86), (0.985, -0.84)), ((0.03, 0.86), (0.985, 0.84))):  # the shell's edge stands a little proud
        g.line("Leg edge", [inner(lerp(a[0], b[0], i / 20), lerp(a[1], b[1], i / 20) * 1.075, 0.014) for i in range(21)], 0.0075, "OmenBlack", 8)
    fasteners(g, inner, [(0.10 + 0.088 * i, s * 0.74) for i in range(10) for s in (1, -1)], 0.0048, "OmenSteel", 0.0046, 8)
    seams(g, inner, [[(t, -0.84), (t, 0.84)] for t in (0.34, 0.66)] + [k.rounded(0.40, 0.60, -0.50, 0.50, 0.2)], 0.0045, "OmenTag", 0.0046)
    side_of(k.letters(g, "FOLD", 0.075, lambda a, b: inner(0.27 - b / long, -a / sample(rows, 0.27)[0], 0.005), "OmenSeam"), face)
    on = lambda t, a, gap: shell(t, a, gap)
    seams(g, on, [[(t, pi * i / 32) for i in range(33)] for t in (0.16, 0.90)], 0.0045, "OmenSeam", 0.0014)
    fasteners(g, on, [(t, pi * (i + 0.5) / 14) for t in (0.18, 0.88) for i in range(14)], 0.0036, "OmenLine", 0.0018)
    t0, edge = 0.60, 0.22 if f > 0 else pi - 0.22
    rate = (on(t0, edge + 0.05, 0) - on(t0, edge - 0.05, 0)).length / 0.1
    side_of(k.letters(g, "KEEP CLEAR", 0.150, lambda a, b: on(t0 - f * a / long, edge + f * b / rate, 0.003), "OmenTag"), (0, f, -0.2))
    k.knob(g, on, 0.73, edge, 0.009, 0.007, "OmenTag")
    # The foot: a gold heel and a pad level with the other feet.
    c = Vector((toe.x, y, toe.z)) + out * 0.020
    g.box("Heel", c + Vector((-0.010, 0, 0)), (0.030, 0.104, 0.050), "OmenGoldTrim", 0.010)
    g.box("Foot pad", (-1.299, y, c.z), (0.024, 0.088, 0.042), "OmenPad", 0.006)
    # Two thin stays from the nacelle's heel, pinned at both ends.
    for s in (1, -1):
        a, b = Vector((-0.865, y + s * 0.050, AXIS - 0.070)), inner(0.675, s * 0.36, 0.006)
        g.tube("Stay", a, b, 0.0078, "OmenSteel", n=14)
        g.tube("Stay sleeve", a.lerp(b, 0.42), a.lerp(b, 0.58), 0.0115, "OmenSeam", n=14)
        g.box("Stay bracket", b + out * 0.002, (0.036, 0.026, 0.030), "OmenSteel", 0.004)
        g.tube("Stay pin", b - Vector((0, 0.020, 0)), b + Vector((0, 0.020, 0)), 0.0060, "OmenSeam", n=10)
    a = hinge + out * 0.03
    g.tube("Leg hinge", (a.x, y - 0.13, a.z), (a.x, y + 0.13, a.z), 0.020, "OmenSteel", n=20)


def omen_wing(g, side):
    wing = g.wing(smooth_rows(wing_rows(), 3), "OmenBlack", side, "Wing", "OmenGoldTrim", borders=[1.020, 1.800, 3.345, 3.620, *(lerp(1.6, 3.55, i / 12) for i in range(13))])
    nose = lambda c: (sample(wing.rows, max(0.24, abs(c.y)))[0] - c.x) < 0.009 * sample(wing.rows, max(0.24, abs(c.y)))[1]
    k.second_paint(g, wing.obj, "OmenGraphite", lambda c: abs(c.y) < 1.020 and nose(c))  # the very edge, between the patches of the two faces
    k.second_paint(g, wing.obj, "OmenPale", lambda c: 1.800 < abs(c.y) < 3.345 and nose(c))
    k.second_paint(g, wing.obj, "OmenGoldTrim", lambda c: abs(c.y) > 3.6385 or abs(c.y) > 3.62 and nose(c))
    for face in (1, -1):
        on = lambda y, u, gap: wing.at(y, u, face, gap)
        up = (0, 0, face)
        chord = lambda y, x: (sample(wing.rows, y)[0] - x) / sample(wing.rows, y)[1]
        spot = lambda y, x: (y, chord(y, x))
        # The pale middle and its slanting border, the pale leading edge further out.
        pale = "OmenGraphite" if face > 0 else "OmenBelly"
        round_ = lambda b: (1 - cos(pi * b)) / 2  # closer together round the leading edge, as the wing's own corners are
        g.patch("Pale root", lambda a, b: on(lerp(0.245, lerp(1.020, 0.718, min(1, round_(b) / 0.60)), a), round_(b) * 0.999, 0.0018), pale, 40, 40, side * face < 0)["flat"] = True
        g.patch("Pale edge", lambda a, b: on(lerp(lerp(1.80, 1.858, b * b), lerp(3.345, 3.160, b * b), a), b * b * 0.302, 0.0018), "OmenPale" if face > 0 else "OmenBelly", 40, 14, side * face < 0)["flat"] = True
        # Gold: along the trailing edge, round the tip, and a corner between them.
        g.patch("Gold trailing edge", lambda a, b: on(lerp(3.110, 3.640, a), lerp(0.925 + 0.05 * (1 - min(1, a * 14)), 0.999, b), 0.0024), "OmenGoldTrim", 20, 4, side * face < 0)["flat"] = True
        g.patch("Gold tip", lambda a, b: on(lerp(3.620 - 0.072 * max(0, (b - 0.78) / 0.22), 3.6385, a), round_(b) * 0.999, 0.0026), "OmenGoldTrim", 3, 40, side * face < 0)["flat"] = True
        # Flaps: one inside the nacelle and one outside, with a pale tag at the end of each hinge.
        seams(g, on, [[spot(0.492, -0.322), spot(1.10, -0.289)], [spot(0.492, -0.322), (0.492, 0.985)], [spot(1.60, -0.254), spot(2.760, -0.199)]], 0.0060, "OmenLine", 0.0032, 0.05, "Hinge line")
        seams(g, on, [[spot(2.760, -0.199), (2.760, 0.985)], [(2.785, 0.72), (3.100, 0.72)], [(3.100, 0.72), (3.100, 0.985)]], 0.0045, "OmenSeam", 0.0032, 0.05)
        for y0, y1, x in ((1.015, 1.100, -0.281), (1.605, 1.700, -0.243)):
            tile(g, "Flap tag", on, [spot(y0, x + 0.014), spot(y1, x + 0.014), spot(y1, x - 0.014), spot(y0, x - 0.014)], "OmenTag", 0.0042, up, 2)
        seams(g, on, [[(1.62, 0.30), (3.58, 0.30)], [(0.74, 0.30), (1.10, 0.30)], [(2.45, 0.04), (2.45, 0.58)]] if face < 0 else [], 0.0036, "OmenSeam", 0.0030, 0.05)
        fasteners(g, on, [(lerp(1.64, 3.55, i / 46), u) for i in range(47) for u in (0.325, 0.56) if face < 0], 0.0030, "OmenLine", 0.0032)
        # Root fairing where the outer wing plugs into the nacelle.
        seams(g, on, [[(1.580, u / 30) for u in range(1, 30)]], 0.0045, "OmenSeam", 0.0030)
        for text, y, u, w in (("NO STEP", 3.16, 0.155, 0.100), ("NO STEP", 0.955, 0.10, 0.075), ("NO LIFT", 2.80, 0.80, 0.055)):
            k.wing_text(g, wing, text, y, u, w, "OmenText", face, 0.0044)
        for y in (2.15, 2.60) if face < 0 else ():  # the horns that drive the flap, under the wing
            k.linkage(g, wing, y, chord(y, -0.225), 0.07, 0.030, face, "OmenSeam")
    return wing


def omen_canard(g, side):
    rows = [(0.120, 1.395, 0.315, -0.388, 0.032), (0.215, 1.370, 0.268, -0.390, 0.0275), (0.300, 1.366, 0.255, -0.391, 0.0245), (0.600, 1.349, 0.204, -0.395, 0.0190), (0.985, 1.325, 0.132, -0.400, 0.0120), (1.008, 1.322, 0.127, -0.400, 0.0110), (1.016, 1.314, 0.117, -0.400, 0.0080)]
    fin = g.wing(smooth_rows(rows, 3), "OmenGraphite", side, "Canard", "OmenGoldTrim")
    k.second_paint(g, fin.obj, "OmenGoldTrim", lambda c: abs(c.y) > 1.0081)
    for face in (1, -1):
        on = lambda y, u, gap: fin.at(y, u, face, gap)
        g.patch("Gold canard edge", lambda a, b: on(lerp(0.470, 1.010, a), lerp(0.935, 0.999, b), 0.0022), "OmenGoldTrim", 18, 3, side * face < 0)["flat"] = True
        g.patch("Gold canard tip", lambda a, b: on(lerp(0.999 - 0.055 * max(0, (b - 0.60) / 0.40), 1.0083, a), (1 - cos(pi * b)) / 2 * 0.999, 0.0024), "OmenGoldTrim", 3, 30, side * face < 0)["flat"] = True
        seams(g, on, [[(0.330, u / 24) for u in range(1, 24)], [(0.345, 0.66), (0.985, 0.66)]], 0.0040, "OmenSeam", 0.0014, 0.05)
        k.wing_text(g, fin, "NO STEP", 0.800 if face > 0 else 0.60, 0.25, 0.070, "OmenTag", face, 0.0030)
        k.wing_text(g, fin, "PIVOT", 0.385, 0.84, 0.050, "OmenText", face, 0.0030)
    return fin


def omen_back(g, hull, wings):
    """What lies on the back behind the cowl, over the body and the wing's roots alike."""
    over = skin([hull.obj, *(w.obj for w in wings)])
    # A channel down the middle with a lit slot at its head.
    path = k.rounded(-0.475, 0.050, -0.036, 0.036, 0.49, 8)[:-1]
    tile(g, "Channel", over, path, "OmenBlack", 0.0022, (0, 0, 1), 5)
    seams(g, over, [[*path, path[0]]], 0.0036, "OmenSeam", 0.0030)
    tile(g, "Lit slot frame", over, k.rounded(-0.108, 0.042, -0.0125, 0.0125, 0.49)[:-1], "OmenGoldTrim", 0.0038, (0, 0, 1), 3)
    tile(g, "Lit slot", over, k.rounded(-0.102, 0.036, -0.0070, 0.0070, 0.49)[:-1], "OmenLamp", 0.0050, (0, 0, 1), 3)
    word, long = wordmark()
    high = 0.362 / long
    strokes(g, lambda a, b, gap: over(-0.250 + a * high, -0.298 + b * high, gap), word, "OmenText", 0.165, 0.0036)
    upward(g, over, "AUTONOMOUS AIR VEHICLE", 0.055, -0.243, 0.155, "OmenTag")
    upward(g, over, "SERIAL 3028", -0.005, -0.266, 0.052, "OmenTag")
    for y in (0.088, -0.088):
        upward(g, over, "NO LIFT", -0.190, y, 0.085, "OmenTag")
    for y in (0.452, -0.452):
        upward(g, over, "NO STEP", -0.420, y, 0.070, "OmenTag")
    # A plain pale placard to port and a small flag to starboard.
    for x, paint in ((-0.170, "OmenText"), (-0.208, "OmenTag")):
        tile(g, "Placard", over, [(x + 0.019, 0.450), (x + 0.019, 0.560), (x - 0.019, 0.560), (x - 0.019, 0.450)], paint, 0.0042, (0, 0, 1), 2)
    x0, y0, high, wide = -0.150, -0.470, 0.074, 0.122
    for i in range(0, 7, 2):
        a, b = x0 - high * i / 7, x0 - high * (i + 1) / 7
        tile(g, "Flag stripe", over, [(a, y0), (a, y0 - wide), (b, y0 - wide), (b, y0)], "OmenText", 0.0042, (0, 0, 1), 2)
    tile(g, "Flag canton", over, [(x0, y0), (x0, y0 - wide * 0.42), (x0 - high * 0.57, y0 - wide * 0.42), (x0 - high * 0.57, y0)], "OmenTag", 0.0050, (0, 0, 1), 2)
    for f in (1, -1):  # dark arrowheads by the slanting border
        tile(g, "Arrowhead", over, [(-0.135, f * 0.775), (-0.135, f * 0.715), (-0.150, f * 0.712), (-0.190, f * 0.742)], "OmenBlack", 0.0042, (0, 0, 1), 2)


def omen_cowl_mark(g, over):
    """A plain shield in outline on the cowl, where the maker's badge is."""
    shield = [(0.445, 0), (0.438, 0.018), (0.428, 0.030), (0.395, 0.026), (0.372, 0.012), (0.360, 0), (0.372, -0.012), (0.395, -0.026), (0.428, -0.030), (0.438, -0.018), (0.445, 0)]
    seams(g, over, [shield, [(0.420, -0.014), (0.390, 0), (0.420, 0.014)]], 0.0050, "OmenText", 0.0030, 0.01)


def omen_rotor(g, f):
    """A long pointed spinner and two thin twisted blades, which turn as one. Built in units around the shaft."""
    start = len(g.parts)
    r = RADIUS * S
    at = lambda x: (x - DISC) * S
    profile = smooth_rows([(0.249, 0.186), (0.262, 0.1895), (0.335, 0.184), (0.430, 0.170), (0.540, 0.143), (0.630, 0.108), (0.700, 0.070), (0.745, 0.039), (0.770, 0.016), (0.7785, 0.004)], 3)
    n = 56
    rings = [[(q * S * cos(i * tau / n), q * S * sin(i * tau / n), at(x)) for i in range(n)] for x, q in profile]
    g.loft("Spinner", rings, "OmenGloss")
    around = lambda x, a, gap: tuple(Vector((cos(a), sin(a), 0)) * (sample(profile, x)[0] * S + gap) + Vector((0, 0, at(x))))
    seams(g, around, [[(0.276, tau * i / 64) for i in range(65)]], 0.0022, "OmenSeam", 0.0007, 0.02)
    for i in range(2):  # the facetted cover over each blade's root
        mid = i * pi + pi / 2
        seams(g, around, [[(x, mid + a) for x, a in ((0.276, -0.62), (0.345, -0.50), (0.392, -0.16), (0.392, 0.20), (0.350, 0.52), (0.276, 0.62))]], 0.0020, "OmenLine", 0.0007, 0.02)
        fasteners(g, around, [(x, mid + a) for x, a in ((0.290, -0.52), (0.340, -0.42), (0.378, -0.10), (0.378, 0.14), (0.340, 0.44), (0.290, 0.52))], 0.0018, "OmenLine", 0.0009, 8)
    chord = 0.096 * S
    rows = [(r * t, chord * a, chord * c, 0, chord * w) for t, a, c, w in ((0.19, 0.22, 0.44, 0.300), (0.25, 0.24, 0.50, 0.270), (0.33, 0.33, 0.74, 0.150), (0.45, 0.42, 1.00, 0.095), (0.60, 0.42, 0.96, 0.075), (0.76, 0.38, 0.82, 0.062), (0.90, 0.34, 0.68, 0.052), (0.975, 0.30, 0.56, 0.042), (1.0, 0.22, 0.42, 0.022))]

    def finish(w):
        for face in (1, -1):
            w.stripe(0.45 * r, 0.985 * r, 0.0, 0.07, "OmenSteel", face, 0.0005, "Leading edge guard")
    k.vanes(g, r, smooth_rows(rows, 4), 2, -f, "OmenGloss", 0, 1.6, 20, finish)
    for s in (1, -1):  # bright cuffs where the blades leave the spinner
        g.torus("Blade cuff", (0, s * 0.1845 * S, 0), (0, 1, 0), 0.0245 * S, 0.0045 * S, "OmenSteel", 28, 8)
        g.tube("Blade shank", (0, s * 0.150 * S, 0), (0, s * 0.205 * S, 0), 0.0215 * S, "OmenSeam", 0.018 * S, 20)
    centre = UNITS @ Vector((DISC, f * NACELLE, AXIS))
    # Each stands turned as in the photographs.
    for o in g.parts[start:]:
        o.data.transform(Matrix.Rotation(-0.90 if f > 0 else 0.887, 4, "Z"))
    g.rotor(start, tuple(centre), "X", -f)


def omen(g):
    with placed(g, UNITS):
        hull, top = omen_body(g)
        omen_cowl(g, hull, top)
        wings = [omen_wing(g, side) for side in (1, -1)]
        omen_back(g, hull, wings)
        omen_cowl_mark(g, skin([p for p in g.parts if p.name.startswith("Cowl") and p.name[:6] not in ("Cowl l", "Cowl e")]))
        for side in (1, -1):
            omen_canard(g, side)
            omen_nacelle(g, side)
            omen_leg(g, side)
        omen_tail(g)
    for side in (1, -1):
        omen_rotor(g, side)
    k.quiet(g, 0.05)


EXHIBITS = {"omen": ("Omen", omen)}
