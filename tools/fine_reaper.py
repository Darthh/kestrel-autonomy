"""The detailed MQ-9A Reaper, Block 5, undersides included, unarmed.

Sizes follow the dimensioned drawing of the MQ-9A (66.0 ft span, 36.2 ft long, 22.4 ft across the tail, 12.0 ft between
the main wheels), and shapes follow U.S. Air Force photographs. Lengths here are in feet: `d` behind the nose, `y` to
port and `h` above the ground. 1 unit is 5.2 m.
"""

import itertools
import math
from bisect import bisect_right
from math import cos, pi, sin, tau

from mathutils import Matrix, Vector, noise

import fine_kit as k
from fine_kit import Hull, blade, curve, fasteners, hatch, placed, plate, seams, stencil, tile, turned, wheel
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "ReaperTop": "a9aeb0", "ReaperBelly": "737b82", "ReaperPanel": "9ea4a7", "ReaperSeam": "59636b", "ReaperBolt": "7f898f", "ReaperDark": "33393e",
    "SpunMetal": "c3c7ca", "PolishedMetal": "dcdfe1", "HotMetal": "7d736a", "BrightSteel": "a9adb0", "Bronze": "8d7850",
    "GearSteel": "7d766c", "GearBlack": "1d2023", "RimWhite": "d3d7d8", "BayDark": "4b5054", "BayWall": "868d90",
    "MtsGrey": "85898a", "MtsGlass": "17131f", "MtsViolet": "4b3a78", "ReaperBlade": "1a1c1f", "ReaperGold": "d9981f", "Placard": "d9b62c",
}
# Metalness, roughness and the weight of a clear coat. Kestrel's renderer reflects the sky in bare metal and coated paint.
FINISH = {
    "ReaperTop": (0.12, 0.40, 0.45), "ReaperBelly": (0.12, 0.40, 0.45), "ReaperPanel": (0.12, 0.42, 0.45),
    "SpunMetal": (1, 0.24, 0), "PolishedMetal": (1, 0.10, 0), "HotMetal": (1, 0.36, 0), "BrightSteel": (1, 0.22, 0), "Bronze": (1, 0.34, 0),
    "GearSteel": (1, 0.38, 0), "GearBlack": (0.1, 0.30, 0.6), "RimWhite": (0.1, 0.30, 0.6), "ReaperBlade": (0.0, 0.34, 0.5), "ReaperGold": (0.0, 0.38, 0.4),
    "MtsGrey": (0.35, 0.32, 0.6), "MtsGlass": (0.0, 0.05, 1.0), "MtsViolet": (0.0, 0.05, 1.0),
}

F = 0.3048 / 5.2  # units to a foot
NOSE, GROUND = 1.032, -0.345
X = lambda d: NOSE - d * F
Z = lambda h: GROUND + h * F
P = lambda d, y, h: Vector((X(d), y * F, Z(h)))
ease = k.k_ease

# d, half width, top, belly, chine, roundness of the back, width of the flat belly, how far the chine has faded out
FUSELAGE = [
    (0.00, 0.10, 4.72, 4.36, 4.55, 1.0, 0.70, 0), (0.05, 0.36, 4.83, 4.23, 4.55, 1.0, 0.70, 0), (0.16, 0.62, 4.95, 4.08, 4.55, 1.0, 0.69, 0),
    (0.40, 0.90, 5.14, 3.84, 4.56, 1.0, 0.67, 0), (0.80, 1.16, 5.40, 3.62, 4.57, 0.98, 0.64, 0), (1.30, 1.38, 5.78, 3.48, 4.59, 0.97, 0.61, 0),
    (2.00, 1.58, 6.35, 3.43, 4.61, 0.95, 0.58, 0), (3.00, 1.75, 7.03, 3.44, 4.64, 0.93, 0.56, 0), (4.00, 1.83, 7.45, 3.47, 4.66, 0.92, 0.55, 0),
    (5.00, 1.85, 7.60, 3.50, 4.69, 0.91, 0.55, 0), (6.00, 1.85, 7.52, 3.53, 4.72, 0.90, 0.55, 0), (7.00, 1.85, 7.33, 3.57, 4.75, 0.89, 0.55, 0),
    (8.00, 1.85, 7.11, 3.61, 4.78, 0.88, 0.55, 0), (9.00, 1.85, 6.93, 3.66, 4.81, 0.86, 0.55, 0), (10.0, 1.85, 6.82, 3.71, 4.84, 0.84, 0.55, 0),
    (11.4, 1.84, 6.79, 3.78, 4.88, 0.82, 0.55, 0), (13.8, 1.82, 6.86, 3.89, 4.95, 0.81, 0.55, 0), (14.5, 1.82, 6.88, 3.92, 5.02, 0.81, 0.55, 0),
    (15.4, 1.81, 6.91, 3.96, 5.36, 0.81, 0.55, 0), (16.4, 1.80, 6.94, 4.00, 5.44, 0.81, 0.55, 0), (18.5, 1.78, 7.00, 4.09, 5.50, 0.81, 0.55, 0),
    (21.0, 1.72, 7.08, 4.22, 5.55, 0.81, 0.55, 0), (24.0, 1.64, 7.17, 4.42, 5.60, 0.82, 0.56, 0), (26.0, 1.60, 7.30, 4.60, 5.64, 0.84, 0.58, 0.04),
    (27.2, 1.58, 8.00, 4.71, 5.67, 0.88, 0.60, 0.14), (28.2, 1.57, 8.62, 4.81, 5.71, 0.92, 0.62, 0.27), (29.2, 1.55, 8.84, 4.92, 5.75, 0.95, 0.63, 0.43), (30.2, 1.50, 8.74, 5.05, 5.79, 0.97, 0.65, 0.63),
    (31.2, 1.42, 8.50, 5.22, 5.86, 0.98, 0.66, 0.80), (32.2, 1.31, 8.29, 5.43, 5.95, 1.0, 0.68, 0.93), (33.3, 1.17, 8.14, 5.70, 6.10, 1.0, 0.70, 1),
    (34.3, 1.02, 8.02, 5.98, 6.28, 1.0, 0.70, 1),
]
NOSE_BAY = (10.15, 15.0, 0.40)
MAIN_BAY = (18.0, 26.5, 0.10, 0.50)  # and its reach down the lower side, from the chine (0) to the keel (1)


class Fuselage(Hull):
    """A domed back over a flat-sided keel that meet in a sharp chine. Towards the propeller the section turns into a circle.
    As on any Hull the angle runs from the port chine (0) over the back to starboard (pi), and round the keel (1.5 pi)."""

    def __init__(self, g, table):
        self.g, self.y = g, 0
        self.rows = smooth_rows([(X(r[0]), *r[1:]) for r in reversed(table)], 6)
        self.xs = [r[0] for r in self.rows]
        self.nose, self.tail = self.xs[-1], self.xs[0]

    def row(self, x):
        i = min(max(bisect_right(self.xs, x) - 1, 0), len(self.xs) - 2)
        a, b = self.rows[i], self.rows[i + 1]
        t = min(1, max(0, (x - a[0]) / (b[0] - a[0])))
        return [lerp(p, q, t) for p, q in zip(a[1:], b[1:])]

    def outline(self, x, a):
        w, top, low, chine, e, flat, round_ = self.row(x)
        a %= tau
        t = (a - pi) / pi
        if a <= pi:
            y, h = w * math.copysign(abs(cos(a)) ** e, cos(a)), chine + (top - chine) * sin(a) ** e
        else:
            s, side = 1 - abs(2 * t - 1), math.copysign(1, t - 0.5)
            A, B, C = Vector((w, chine)), Vector((flat * w, low + 0.05 * (chine - low))), Vector((0, low))
            if s < 0.42:
                q = A.lerp(B, 0.80 * s / 0.42)
            elif s < 0.64:
                u = (s - 0.42) / 0.22
                q = A.lerp(B, 0.80).lerp(B, u).lerp(B.lerp(C, 0.34), u)
            else:
                q = B.lerp(C, 0.34 + 0.66 * (s - 0.64) / 0.36)
            y, h = side * q.x, q.y
        if round_ > 0:
            mid, high = (top + low) / 2, (top - low) / 2
            dip = math.asin(max(-1, min(1, (chine - mid) / high)))
            turn = dip + (pi - 2 * dip) * a / pi if a <= pi else pi - dip + (pi + 2 * dip) * t
            y, h = lerp(y, w * cos(turn), round_), lerp(h, mid + high * sin(turn), round_)
        return y, h

    def point(self, x, a, gap=0):
        y, h = self.outline(x, a)
        if gap:
            a %= tau  # stay on this side of the chine
            lo, hi = (0, pi) if a <= pi else (pi + 1e-6, tau - 1e-6)
            p, q = (Vector(self.outline(x, min(hi, max(lo, a + s)))) for s in (-0.004, 0.004))
            out = (q - p).normalized()
            y, h = y + out.y * gap / F, h - out.x * gap / F
        return (x, y * F, Z(h))

    def find(self, x, lo, hi, axis, value):
        """The angle between `lo` and `hi` where the outline's y (0) or h (1) takes a value."""
        up = self.outline(x, hi)[axis] > self.outline(x, lo)[axis]
        for _ in range(26):
            mid = (lo + hi) / 2
            if (self.outline(x, mid)[axis] < value) == up:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    def flank(self, side):
        """The port (1) or starboard (-1) side as a surface of (x, height above the ground in units)."""
        def at(x, z, gap):
            h = (z - GROUND) / F
            chine = self.row(x)[3]
            a = self.find(x, 0, pi / 2, 1, h) if h >= chine else self.find(x, 1.5 * pi, tau - 1e-6, 1, h)
            return self.point(x, a if side > 0 else (pi - a) % tau, gap)
        return at

    def face(self, up):
        """The back (1) or belly (-1) as a surface of (x, y)."""
        def at(x, y, gap):
            half = (0, pi) if up > 0 else (pi + 1e-6, tau - 1e-6)
            return self.point(x, self.find(x, *half, 0, y / F), gap)
        return at

    def shell(self, name, paint, a0, a1, sides, xs, holes=()):
        """One half of the skin, open along the chine. `holes` are bays (x0, x1, first side, last side, depth, liner)."""
        angles = [lerp(a0, a1, i / sides) for i in range(sides + 1)]
        n = sides + 1
        faces = [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i) for j, (p, q) in enumerate(itertools.pairwise(xs)) for i in range(sides)
                 if not any(h[0] - 1e-6 <= p and q <= h[1] + 1e-6 and h[2] <= i < h[3] for h in holes)]
        obj = self.g.mesh(name, [self.point(x, a) for x in xs for a in angles], faces, paint, True)
        for x0, x1, i0, i1, depth, liner in holes:
            inside = [x for x in xs if x0 - 1e-6 <= x <= x1 + 1e-6]
            rim = [(x, i0) for x in inside] + [(x1, i) for i in range(i0 + 1, i1)] + [(x, i1) for x in reversed(inside)] + [(x0, i) for i in range(i1 - 1, i0, -1)]
            low = [Vector(self.point(x, angles[i])) for x, i in rim]
            middle = sum(low, Vector()) / len(low)
            up = Vector((0, -middle.y, Z(6.4) - middle.z)).normalized() * depth
            m = len(low)
            k.recalc(self.g.mesh("Bay liner", low + [p + up for p in low], [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)] + [tuple(range(2 * m - 1, m - 1, -1))], liner)).data.flip_normals()
        return obj


def disc_on(g, surface, u, v, layers):
    """Round fittings that stand on a surface: (paint, lower height, upper height, lower radius, upper radius)."""
    c, n = k.normal(surface, u, v)
    for paint, a, b, r0, r1 in layers:
        g.tube("Round fitting", c + n * a, c + n * b, r0, paint, r1, 28)


def body(g):
    hull = Fuselage(g, FUSELAGE)
    skin = hull.point
    down = k.DOWN
    stations = {round(X(d), 5) for d in (0, 0.02, 0.05, 0.1, 0.16, 0.25, 0.4, 0.55, *(0.8 + 0.36 * i for i in range(93)), 34.3)}
    low, sides = 72, 60
    step = pi / low
    slot = [round((0.5 + f * NOSE_BAY[2] / 1.01 * 0.115) * low) for f in (-1, 1)]
    a0, a1 = (round(q / 2 * low) for q in MAIN_BAY[2:])
    bays = [(X(NOSE_BAY[1]), X(NOSE_BAY[0]), *slot, 1.15 * F, "BayDark"), (X(MAIN_BAY[1]), X(MAIN_BAY[0]), a0, a1, 1.0 * F, "BayDark"), (X(MAIN_BAY[1]), X(MAIN_BAY[0]), low - a1, low - a0, 1.0 * F, "BayDark")]
    bays = [(round(b[0], 5), round(b[1], 5), *b[2:]) for b in bays]
    edges = {x for b in bays for x in b[:2]}
    xs = sorted({x for x in stations if all(abs(x - e) > 0.05 * F for e in edges)} | edges)
    back = hull.shell("Fuselage back", "ReaperTop", 0, pi, sides, xs)
    keel = hull.shell("Fuselage keel", "ReaperBelly", pi + 1e-6, tau - 1e-6, low, xs, bays)
    for x, flip in ((hull.nose, False), (hull.tail, True)):  # close both ends
        ring = [skin(x, i * tau / 72) for i in range(72)]
        g.mesh("Fuselage end", ring, [tuple(range(72))[::-1 if flip else 1]], "ReaperBelly" if flip else "ReaperTop")
    paint_age(back, 0.05)
    paint_age(keel, 0.09)

    flank = {f: hull.flank(f) for f in (1, -1)}
    seam, dark, bolt = "ReaperSeam", "ReaperDark", "ReaperBolt"
    arc = lambda d, a, b, n=40: [(X(d), lerp(a, b, i / n)) for i in range(n + 1)]
    # The satellite dome's joint sweeps back from the nose, dips and climbs over the back, with a screw every few inches.
    joint = curve([(X(d), Z(h), 0) for d, h in ((0.30, 4.88), (1.2, 4.92), (3.0, 4.99), (4.8, 5.00), (6.2, 4.93), (7.2, 5.02), (8.2, 5.34), (9.0, 5.80), (9.5, 6.35))], 6)
    for f in (1, -1):
        seams(g, flank[f], [[(p.x, p.y) for p in joint]], 0.0021, seam)
        fasteners(g, flank[f], [(p.x, p.y + 0.0045) for p in joint[1::2]], 0.0014, bolt)
        # The radar bay's cover under the nose.
        low_seam = [(X(d), Z(h)) for d, h in ((0.7, 4.36), (2.0, 4.40), (4.6, 4.46), (5.5, 4.02))]
        seams(g, flank[f], [low_seam], 0.0019, dark)
        fasteners(g, flank[f], [(lerp(a[0], b[0], t), lerp(a[1], b[1], t) - 0.004) for a, b in itertools.pairwise(low_seam) for t in (0.1, 0.35, 0.6, 0.85)], 0.0014, bolt)
    seams(g, skin, [arc(9.62, 0.95, pi - 0.95)], 0.0021, seam)
    fasteners(g, skin, [(X(9.72), a) for _, a in arc(9.62, 1.0, pi - 1.0, 14)], 0.0014, bolt)
    # Joints round the back and the keel, and access panels.
    seams(g, skin, [arc(d, 0.02, pi - 0.02) for d in (14.1, 21.9, 24.0, 28.9)] + [arc(33.0, 0.02, 1.02), arc(33.0, pi - 1.02, pi - 0.02)], 0.0017, seam)
    seams(g, skin, [arc(d, pi + 0.03, tau - 0.03) for d in (6.1, 27.3, 30.6, 33.0)] + [arc(d, pi + 1.0, tau - 1.0) for d in (16.6, 17.6)], 0.0017, dark)
    for d in (28.9, 33.0):
        fasteners(g, skin, [(X(d) - 0.006, lerp(0.05, 0.95, i / 11) if s else pi - lerp(0.05, 0.95, i / 11)) for i in range(12) for s in (0, 1)], 0.0014, bolt)
    for f in (1, -1):
        on = flank[f]
        for d0, d1, h0, h1 in ((10.35, 11.35, 5.30, 6.05), (15.2, 16.0, 6.48, 6.78), (22.3, 23.3, 6.30, 6.85), (29.6, 30.9, 6.10, 6.75), (31.4, 32.7, 6.35, 6.95)):
            hatch(g, on, X(d0), X(d1), Z(h0), Z(h1), seam, bolt, (5, 3), 0.14, 0.0017, r=0.0013)
        for d0, d1, h0, h1 in ((7.3, 8.3, 3.95, 4.35), (11.6, 12.5, 4.05, 4.45), (13.0, 14.0, 4.15, 4.65), (28.2, 29.3, 5.10, 5.50)):
            hatch(g, on, X(d0), X(d1), Z(h0), Z(h1), dark, bolt, (5, 3), 0.14, 0.0017, r=0.0013)
        for d, h in ((9.15, 4.56), (31.2, 6.05), (30.0, 5.32)):  # flush scoops
            tile(g, "Flush scoop", on, [(X(d), Z(h)), (X(d + 0.42), Z(h + 0.13)), (X(d + 0.42), Z(h - 0.09))], "MissileBlack", 0.0012, (0, f, 0), 3)
        tile(g, "Placard", on, k.rounded(X(11.15), X(10.72), Z(4.28), Z(4.42), 0.1, 2)[:-1], "Placard", 0.0012, (0, f, 0), 3)
        for d, h in ((1.0, 4.74), (1.9, 4.76)):
            disc_on(g, on, X(d), Z(h), [("BrightSteel", -0.001, 0.0010, 0.0032, 0.0030), ("MissileBlack", 0.0010, 0.0013, 0.0014, 0.0013)])
        c, n = k.normal(on, X(27.5), Z(5.28))  # red anti-collision light in the lower side
        g.tube("Beacon rim", c - n * 0.002, c + n * 0.0014, 0.0165, "BrightSteel", 0.0155, 28)
        g.ball("Beacon", c, (0.0135, 0.0045, 0.0100), "Red", 22, 10)
        for i, (d, h) in enumerate(((25.75, 6.42), (26.15, 6.52), (26.10, 6.28))):  # static ports
            disc_on(g, on, X(d), Z(h), [("BrightSteel", -0.001, 0.0008, 0.0052, 0.0050), ("Seal", 0.0008, 0.0010, 0.0010, 0.0010)])
        at = lambda a, b, gap, f=f: on(X(24.75) - f * a, Z(6.32) + b, gap)
        k.insignia(g, at, 0.40 * F, "Ink", "Ice", gap=0.0014, bend=3)
        shield(g, lambda a, b, gap, f=f: on(X(12.7) - f * a, Z(5.88) + b, gap), 0.36 * F)
        stencil(g, on, "NO STEP", X(16.9), Z(6.72), 0.036, "Red", True, 1.0, f > 0, 0.0016)
        stencil(g, on, "COMMANDER KESTREL ONE", X(7.75), Z(4.55), 2.3 * F, "Trim", True, 1.0, f > 0, 0.0014, 1)
        stencil(g, on, "GROUND HERE", X(9.0), Z(4.18), 0.036, "ReaperDark", True, 1.0, f > 0, 0.0016)
    under = hull.face(-1)
    for d0, d1, w in ((6.3, 7.2, 0.62), (7.5, 8.4, 0.62), (15.4, 16.4, 0.70), (16.8, 17.5, 0.55), (20.4, 22.0, 0.50), (23.0, 24.4, 0.50), (25.2, 26.4, 0.48)):
        hatch(g, under, X(d1), X(d0), -w * F, w * F, dark, bolt, (6, 5), 0.10, 0.0017, r=0.0014)
    return hull


def paint_age(obj, depth):
    """Faint unevenness of weathered paint, streaked along the airflow. contact_shadows() folds it into the exported shading."""
    grime = obj.data.attributes.new("Grime", "FLOAT", "POINT")
    for v in obj.data.vertices:
        p = v.co
        cloud = noise.fractal(Vector((p.x * 5, p.y * 9, p.z * 9)), 0.9, 2.1, 4)
        streak = noise.noise(Vector((p.x * 3, p.y * 70, p.z * 70)))
        grime.data[v.index].value = max(0.7, min(1.04, 1 - depth * (0.35 + 0.5 * cloud + 0.45 * streak)))


def shield(g, at, r):
    """A small unit badge: a shield, its pale field and a kestrel's wings."""
    outline = [(-0.72, 0.80), (0, 0.98), (0.72, 0.80), (0.74, 0.05), (0.42, -0.62), (0, -1.0), (-0.42, -0.62), (-0.74, 0.05)]
    up = Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))
    for q, paint, gap in ((1.0, "ReaperDark", 0.0012), (0.88, "ReaperPanel", 0.0017)):
        tile(g, "Badge", at, [(x * r * q, y * r * q) for x, y in outline], paint, gap, up, 4)
    wings = [[(0, 0.42), (0.52, 0.52), (0.40, 0.16), (0.10, -0.02)], [(0, 0.42), (-0.10, -0.02), (-0.40, 0.16), (-0.52, 0.52)], [(0, 0.10), (0.14, -0.44), (0, -0.56), (-0.14, -0.44)]]
    for w in wings:
        tile(g, "Badge kestrel", at, [(x * r, y * r) for x, y in w], "ReaperDark", 0.0022, up, 3)


def nacelle(g, hull):
    """The dorsal intake with its splitter, the cowl it runs into and the hooded exhaust above the spinner."""
    seam, bolt = "ReaperSeam", "ReaperBolt"
    skin = hull.point
    # d, half width, half height, middle of the snout
    snout = smooth_rows([(25.20, 0.90, 0.60, 7.93), (25.45, 1.00, 0.69, 7.95), (26.0, 1.10, 0.80, 8.00), (27.0, 1.22, 0.92, 8.02), (28.2, 1.32, 0.97, 7.98), (29.6, 1.42, 0.96, 7.90)], 4)
    end = 29.55

    def ring(d):
        w, high, mid = sample(snout, d)
        open_, join = ease((d - 25.20) / 0.75), ease((d - 27.2) / (end - 27.2))
        x, turn = X(d), 0.30
        pts = []
        for i in range(61):  # port foot, over the top, starboard foot
            t = i / 60
            a = lerp(-turn, pi + turn, (t - 0.15) / 0.70)
            shape = lambda a: Vector((w * math.copysign(abs(cos(a)) ** 0.92, cos(a)), mid + high * math.copysign(abs(sin(a)) ** 0.92, sin(a))))
            if 0.15 <= t <= 0.85:
                p = shape(a)
            else:
                s = (0.15 - t if t < 0.5 else t - 0.85) / 0.15
                side = 1 if t < 0.5 else -1
                closed = shape(-turn - (pi / 2 - turn) * s if side > 0 else pi + turn + (pi / 2 - turn) * s)
                a0 = shape(-turn if side > 0 else pi + turn)
                foot = 1.0 * w + 0.26
                ground = Vector((side * foot, (hull.face(1)(x, side * foot * F, 0)[2] - GROUND) / F - 0.02))
                hip = Vector((a0.x * 0.93, ground.y + 0.05))
                flare = a0.lerp(hip, s).lerp(hip.lerp(ground, s), s)
                p = closed.lerp(flare, open_)
            b = lerp(0.55, pi - 0.55, t)
            q = Vector(skin(x, b, 0.0012))
            q = Vector((q.y / F, (q.z - GROUND) / F))
            p = p.lerp(q, join)
            pts.append((x, p.x * F, Z(p.y)))
        return pts

    ds = [25.20, 25.24, 25.3, 25.4, 25.5, 25.6, 25.7, 25.8, 25.95, *(26.1 + 0.22 * i for i in range(16)), end]
    n = 61
    verts = [p for d in ds for p in ring(d)]
    cowl = g.mesh("Engine cowl", verts, [(j * n + i, (j + 1) * n + i, (j + 1) * n + i + 1, j * n + i + 1) for j in range(len(ds) - 1) for i in range(n - 1)], "ReaperTop", True)
    k.outward(cowl, Vector((0, 0, 1)))
    paint_age(cowl, 0.06)

    def on(d, t, gap):
        p, n = cowl_at(ring, d, t)
        return p + n * gap

    # A rolled lip and the duct behind it, split by a vane.
    w, high, mid = sample(snout, 25.20)
    oval = lambda d, q: [(X(d), q * w * F * math.copysign(abs(cos(a)) ** 0.92, cos(a)), Z(mid + q * high * math.copysign(abs(sin(a)) ** 0.92, sin(a)))) for a in (i * tau / 60 for i in range(60))]
    lip = g.loft("Intake lip", [oval(d, q) for d, q in ((25.20, 1.0), (25.145, 0.965), (25.12, 0.91), (25.14, 0.85), (25.22, 0.80), (25.40, 0.775))], "ReaperTop", False, False)
    k.outward(lip, Vector((1, 0, 0)))
    k.bore(g, "Intake duct", [oval(d, q) for d, q in ((25.40, 0.775), (25.9, 0.74), (26.6, 0.66), (27.4, 0.58))], "BayWall")
    k.outward(g.mesh("Intake throat", oval(27.35, 0.6), [tuple(range(60))], "MissileBlack"), Vector((1, 0, 0)))
    g.box("Intake vane", P(25.95, 0, mid), (1.3 * F, 0.085 * F, 1.5 * high * F), "ReaperTop", 0.0012)
    # The ejector scoop over the intake.
    scoop = [(26.35, 0.5), (26.75, 0.545), (26.75, 0.455)]
    tile(g, "Ejector scoop", on, scoop, "MissileBlack", 0.0012, (0, 0, 1), 5, 0.1)
    seams(g, on, [[scoop[1], scoop[2]], [scoop[0], scoop[1]], [scoop[0], scoop[2]]], 0.0030, "ReaperPanel", 0.0022, 0.05)
    seams(g, on, [[(28.35, lerp(0.10, 0.90, i / 40)) for i in range(41)], [(26.9, lerp(0.17, 0.83, i / 40)) for i in range(41)]], 0.0018, seam)
    fasteners(g, on, [(28.45, lerp(0.12, 0.88, i / 24)) for i in range(25)], 0.0014, bolt)

    # The exhaust: a hood that lifts off the skin and opens aft over a bare metal trough.
    half = 0.62
    rise = lambda d, t: 0.012 + 0.32 * ease((d - 29.5) / 2.2) * (1 - abs(2 * t - 1) ** 3.2)
    hood = lambda d, t, gap=0.0: skin(X(d), pi / 2 + half * (1 - 2 * t) * lerp(1.15, 0.92, ease((d - 29.5) / 2.2)), rise(d, t) * F + gap)
    hoods = [29.5 + 0.18 * i for i in range(13)]
    m = 25
    top = g.mesh("Exhaust hood", [hood(d, i / (m - 1)) for d in hoods for i in range(m)], [(j * m + i, (j + 1) * m + i, (j + 1) * m + i + 1, j * m + i + 1) for j in range(len(hoods) - 1) for i in range(m - 1)], "ReaperTop", True)
    k.outward(top, Vector((0, 0, 1)))
    last = hoods[-1]
    rim = [Vector(hood(last, i / (m - 1))) for i in range(m)] + [Vector(skin(X(last), pi / 2 - half * 0.92 * (1 - 2 * i / (m - 1)), 0.001)) for i in range(1, m - 1)]
    centre = sum(rim, Vector()) / len(rim)
    shrink = lambda q, back: [centre + (p - centre) * q + Vector((back * F, 0, 0)) for p in rim]
    k.recalc(g.loft("Exhaust lip", [shrink(1.03, 0.10), shrink(1.05, -0.03), shrink(0.93, -0.05), shrink(0.88, 0.06)], "HotMetal", False))
    k.bore(g, "Exhaust duct", [shrink(0.88, 0.06), shrink(0.80, 0.9)], "Soot")
    k.outward(g.mesh("Exhaust throat", shrink(0.82, 0.8), [tuple(range(len(rim)))], "MissileBlack"), Vector((-1, 0, 0)))
    trough = lambda u, v, gap=0.0: skin(X(lerp(last - 0.9, 34.27, v)), pi / 2 + half * (1 - 2 * u) * lerp(0.98, 1.12, v), 0.0012 + gap)
    metal = k.outward(g.patch("Exhaust trough", trough, "HotMetal", 20, 18), Vector((0, 0, 1)))
    metal["flat"] = True
    soot = metal.data.attributes.new("Grime", "FLOAT", "POINT")
    for v in metal.data.vertices:
        away, side = (X(last) - v.co.x) / (X(last) - X(34.27)), abs(v.co.y) / (0.62 * F)
        soot.data[v.index].value = lerp(0.16, 1.0, ease(0.9 * away + 0.55 * side ** 2))
    sheet = lambda v, u, gap: trough(u, v, gap)
    for u in (0.03, 0.97):
        seams(g, sheet, [[(0, u), (1, u)]], 0.0075, "BrightSteel", 0.0012, 0.02, "Heat shield strip")
        fasteners(g, sheet, [((i + 0.5) / 11, u) for i in range(11)], 0.0016, "Bolt", 0.0022)
def cowl_at(ring, d, t):
    """A point of the cowl and its outward normal, at station d and a share t of the way over."""
    def at(d, t):
        r = ring(d)
        q = max(0, min(0.99999, t)) * (len(r) - 1)
        i = int(q)
        return Vector(r[i]).lerp(Vector(r[i + 1]), q - i)
    p = at(d, t)
    n = (at(d + 0.05, t) - at(d - 0.05, t)).cross(at(d, t + 0.02) - at(d, t - 0.02)).normalized()
    return p, n if n.z >= 0 or n.dot(p - Vector(P(d, 0, 7.6))) > 0 else -n


def airscrew(g):
    """Four broad black blades with gold bands, in a spinner of spun aluminium that turns with them."""
    start = len(g.parts)
    r, d0 = 4.6 * F, 34.92
    chord = 0.92 * F
    rows = [(r * t, chord * a, chord * c, 0, chord * w) for t, a, c, w in (
        (0.10, 0.17, 0.34, 0.110), (0.20, 0.20, 0.40, 0.098), (0.28, 0.32, 0.62, 0.080), (0.40, 0.44, 0.88, 0.062), (0.55, 0.50, 1.00, 0.050),
        (0.70, 0.48, 1.00, 0.042), (0.84, 0.42, 0.92, 0.034), (0.94, 0.34, 0.78, 0.028), (0.985, 0.24, 0.58, 0.020), (1.0, 0.10, 0.32, 0.010))]

    def finish(w):
        for face in (1, -1):
            w.stripe(0.945 * r, 0.998 * r, 0.015, 0.985, "ReaperGold", face, 0.0006, "Tip band")
            w.stripe(0.845 * r, 0.895 * r, 0.015, 0.985, "ReaperGold", face, 0.0006, "Tip band")
            w.stripe(0.42 * r, 0.94 * r, 0.0, 0.055, "GearSteel", face, 0.0004, "Erosion strip")
        w.stripe(0.60 * r, 0.606 * r, 0.3, 0.7, "ReaperGold", 1, 0.0006, "Index mark")

    k.vanes(g, r, smooth_rows(rows, 2), 4, 1, "ReaperBlade", 0.35, 1.05, 14, finish)
    z = lambda d: (d0 - d) * F
    lathe = lambda name, profile, paint: k.crisp(k.recalc(g.loft(name, [[(q * F * cos(i * tau / 64), q * F * sin(i * tau / 64), z(d)) for i in range(64)] for d, q in profile], paint, False)), 25)
    lathe("Spinner", [(34.36, 0.90), (34.35, 1.005), (34.40, 1.02), (34.62, 0.995), (34.9, 0.945), (35.2, 0.865), (35.5, 0.755), (35.72, 0.655)], "SpunMetal")
    lathe("Spinner tip", [(35.72, 0.655), (35.735, 0.645), (35.9, 0.45), (36.06, 0.23), (36.16, 0.08), (36.2, 0.004)], "PolishedMetal")
    lathe("Spinner backplate", [(34.36, 0.90), (34.37, 0.02)], "GearSteel")
    for i in range(24):
        a = (i + 0.5) * tau / 24
        c = Vector((cos(a), sin(a), 0))
        g.tube("Spinner screw", c * 0.995 * F + Vector((0, 0, z(34.47))), c * 1.018 * F + Vector((0, 0, z(34.47))), 0.0014, "Bolt", n=6)
    for i in range(4):
        a = 0.35 + i * tau / 4
        out = Vector((-sin(a), cos(a), 0))
        at = Vector((0, 0, 0)) + out * 0.90 * F
        g.tube("Blade opening", at - out * 0.03 * F, at + out * 0.055 * F, 0.285 * F, "MissileBlack", 0.275 * F, 28)
        g.tube("Blade cuff", at, at + out * 0.34 * F, 0.170 * F, "ReaperBlade", 0.150 * F, 20)
        g.torus("Blade clamp", at + out * 0.14 * F, out, 0.172 * F, 0.014 * F, "BrightSteel", 24, 6)
    g.rotor(start, P(d0, 0, 7.0), "X", 1)
    g.torus("Spinner gap", P(34.32, 0, 7.0), (1, 0, 0), 0.985 * F, 0.022 * F, "MissileBlack", 64, 6)


def lift_fairing(g, c, long, wide, deep, paint, up=-1):
    """A half-moon actuator housing that hangs from a surface: round ahead, cut off behind."""
    rows = [(c.x + long * t, wide * q ** 0.6, *((0.002, deep * q) if up < 0 else (deep * q, 0.002)), c.z, 0.9, 0.9) for t, q in ((-0.62, 0.30), (-0.60, 0.42), (-0.40, 0.72), (-0.12, 0.95), (0.08, 1.0), (0.24, 0.85), (0.34, 0.58), (0.38, 0.28), (0.392, 0.04))]
    Hull(g, "Actuator fairing", rows, paint, 2, 16, c.y)


def wings(g, hull):
    seam, dark, bolt = "ReaperSeam", "ReaperDark", "ReaperBolt"
    edge = lambda y: (15.4 + 0.0384 * (y - 1.85), 5.4 - 0.0952 * (y - 1.85))
    rows = [(0.9, 13.9, 8.1, 6.06, 0.98), (1.5, 14.2, 7.5, 6.03, 0.92), (1.85, 14.6, 6.7, 5.99, 0.80), (2.25, 14.95, 6.05, 5.94, 0.68), (2.8, 15.25, 5.55, 5.90, 0.59)]
    rows += [(y, *edge(y), 5.88 + 0.002 * y, lerp(0.555, 0.200, (y - 3.5) / 28.1)) for y in (3.5, 6, 10, 15, 20, 25, 29, 31.4)]
    rows += [(32.1, 16.66, 2.42, 5.955, 0.180), (32.55, 16.90, 2.17, 5.975, 0.145), (32.85, 17.30, 1.76, 5.99, 0.100), (33.0, 17.85, 1.18, 6.0, 0.045)]
    rows = smooth_rows([(y * F, X(d), c * F, Z(h), t * F) for y, d, c, h, t in rows], 3)
    hinge = 0.795
    for f in (1, -1):
        w = g.wing(rows, "ReaperTop", f, "Wing", None, borders=[(1.0 + 0.8 * i) * F for i in range(40)])
        k.second_paint(g, w.obj, "ReaperBelly", lambda c: k.w_below(w, c) and abs(c.y) > 0.9 * F)
        paint_age(w.obj, 0.05)
        m = lambda *v: tuple(q * F for q in v[:2]) + v[2:]
        for face in (1, -1):
            line = seam if face > 0 else dark
            k.joints(g, w, line, dark, [m(2.7, 10.0, hinge), m(10.05, 19.8, hinge), m(19.85, 24.7, hinge), m(24.75, 31.3, hinge)], [m(2.9, 31.6, 0.10), m(2.9, 31.0, 0.45)],
                     [(y * F, 0.02, hinge) for y in (7.0, 11.5, 16.0, 20.5, 25.0, 31.4)], [m(3.1, 31.2, 0.125, 90), m(3.1, 30.8, 0.47, 80), m(3.1, 30.8, 0.765, 80)], (face,), 0.0016)
        over, under = (lambda y, u, gap, face=face: w.at(y, u, face, gap) for face in (1, -1))
        for y0, y1, u0, u1 in ((3.6, 4.6, 0.52, 0.72), (8.9, 9.8, 0.16, 0.36), (12.2, 13.1, 0.52, 0.70), (21.2, 22.0, 0.52, 0.70)):
            hatch(g, over, y0 * F, y1 * F, u0, u1, seam, bolt, (4, 4), 0.14, 0.0015, r=0.0011)
        for y0, y1, u0, u1 in ((9.2, 10.3, 0.16, 0.38), (12.2, 13.2, 0.52, 0.72), (15.0, 16.0, 0.16, 0.38), (18.0, 19.0, 0.52, 0.72), (21.5, 22.4, 0.16, 0.38), (26.0, 26.8, 0.18, 0.40)):
            hatch(g, under, y0 * F, y1 * F, u0, u1, dark, bolt, (4, 4), 0.14, 0.0015, r=0.0011)
        for y in (8.2, 16.6):  # fuel caps, ringed in red
            disc_on(g, over, y * F, 0.30, [("Red", -0.001, 0.0006, 0.0135, 0.0135), ("BrightSteel", 0.0006, 0.0011, 0.0098, 0.0094), ("Seal", 0.0011, 0.0014, 0.0030, 0.0028)])
        for face in (1, -1):  # the black ice sensor strip on the leading edge
            w.stripe(6.2 * F, 6.85 * F, 0.0, 0.055, "MissileBlack", face, 0.0009, "Ice sensor")
            w.stripe(3.0 * F, 32.0 * F, 0.0, 0.012, "ReaperPanel", face, 0.0005, "Leading edge")
        # Flap actuators bulge through the top of the inner wing, and aileron housings hang below the outer wing.
        for y in (5.1, 14.4):
            c = Vector(w.at(y * F, 0.70, 1, -0.0025))
            lift_fairing(g, c, 1.55 * F, 0.12 * F, 0.17 * F, "ReaperTop", 1)
            e = Vector(w.at(y * F, 0.90, 1, 0.002))
            g.line("Flap horn", [c + Vector((-0.62 * 1.5 * F, 0, 0.006)), e + Vector((0, 0, 0.004)), e], 0.0022, "GearBlack", 8)
        for y in (22.5, 28.6):
            lift_fairing(g, Vector(w.at(y * F, 0.70, -1, -0.002)), 1.7 * F, 0.115 * F, 0.44 * F, "ReaperBelly")
        lift_fairing(g, Vector(w.at(2.55 * F, 0.34, -1, -0.012)), 3.0 * F, 0.55 * F, 0.42 * F, "ReaperBelly")  # wing-root fairing
        for y in (24.72, 27.0, 30.2):
            for u in (hinge,):
                c = Vector(w.at(y * F, u, 1, 0.001))
                g.box("Hinge bracket", c, (0.024, 0.0030, 0.0030), "GearBlack")
        k.wicks(g, w, [(26.2 + 0.95 * i) * F for i in range(6)], 0.016)
        # Tip light behind glass, with a strobe behind it.
        c = Vector(w.at(32.72 * F, 0.16, 1, 0))
        g.ball("Navigation light", (c.x, c.y + f * 0.003, Z(5.985)), (0.024, 0.010, 0.0075), "Red" if f > 0 else "Jade", 20, 10)
        g.ball("Tip strobe", (c.x - 0.040, c.y + f * 0.008, Z(5.99)), (0.012, 0.006, 0.0055), "Frost", 16, 8)
        disc_on(g, under, 24.0 * F, 0.36, [("GearBlack", -0.001, 0.012, 0.0035, 0.0030)])
        if f > 0:
            k.insignia(g, k.on_wing(w, 22.4 * F, 0.40), 0.62 * F, "Trim", "ReaperPanel", gap=0.0012)
            k.wing_text(g, w, "USAF", 22.4 * F, 0.44, 2.6 * F, "ReaperDark", -1, 0.0014)
        else:
            k.wing_text(g, w, "USAF", 22.4 * F, 0.44, 2.6 * F, "Trim", 1, 0.0014)
            k.insignia(g, k.on_wing(w, 22.4 * F, 0.40, -1), 0.62 * F, "ReaperDark", "ReaperBelly", gap=0.0012)
        for y in (3.4, 12.0):
            k.wing_text(g, w, "NO STEP", y * F, 0.86, 0.62 * F, "Red", 1, 0.0014)
        for y in (4.25, 7.3):
            store_pylon(g, w, y * F, f)


def store_pylon(g, wing, y, f):
    """A bare pylon: a deep slab with a raked nose, its panels, and the shoes and pads underneath that nothing hangs from."""
    skin, seam, bolt = "ReaperPanel", "ReaperDark", "ReaperBolt"
    x0, x1 = X(15.75), X(19.95)
    top = lambda x: wing.at(y, (sample(wing.rows, y)[0] - x) / sample(wing.rows, y)[1], -1, 0)[2]
    low, wide = Z(4.52), 0.36 * F
    rings = []
    for s in range(7):
        t = s / 6
        a, b = x0 - 0.62 * F * max(0, 1 - t / 0.42) - 0.04 * F * t, x1 + 0.10 * F * t
        if s == 6:
            a, b = a - 0.05 * F, b + 0.05 * F
        ring = []
        for i in range(48):
            q = i * tau / 48
            u = (1 - cos(q)) / 2
            x = lerp(a, b, u)
            half = wide / 2 * min(1, (u * (b - a) / -(0.42 * F)) ** 0.5 if u < 0.3 else ((1 - u) * (b - a) / -(0.30 * F)) ** 0.6 if u > 0.8 else 1) * (0.86 if s == 6 else 1)
            h = lerp(top(max(x1, min(x0, x))) + 0.004, low, t)
            ring.append((x, f * y + math.copysign(half, sin(q)) if u not in (0, 1) else f * y, h))
        rings.append(ring)
    k.crisp(k.recalc(g.loft("Pylon", rings, skin, True)), 40)
    for s in (1, -1):
        at = lambda u, v, gap, s=s: (u, f * y + s * (wide / 2 + gap), v)
        for a, b, z0, z1 in ((17.35, 18.25, 4.66, 5.02), (18.45, 19.45, 4.66, 5.02), (16.45, 17.15, 4.66, 5.02)):
            hatch(g, at, X(a), X(b), Z(z0), Z(z1), seam, bolt, (4, 2), 0.16, 0.0014, r=0.0012)
        fasteners(g, at, [(X(lerp(16.4, 19.6, i / 11)), Z(4.58)) for i in range(12)], 0.0014, bolt)
        for d in (17.2, 18.75):
            c = Vector((X(d), f * y + s * 0.16 * F, low))
            g.tube("Sway arm", c + Vector((0, 0, 0.006)), c + Vector((0, s * 0.10 * F, -0.10 * F)), 0.0026, "GearSteel", n=10)
            g.tube("Sway pad", c + Vector((0, s * 0.10 * F, -0.07 * F)), c + Vector((0, s * 0.10 * F, -0.14 * F)), 0.0044, "GearBlack", n=12)
    for d in (17.6, 18.35):
        g.box("Release shoe", (X(d), f * y, low - 0.001), (0.20 * F, 0.12 * F, 0.010), "BrightSteel")
    g.box("Release slot", (X(17.98), f * y, low), (0.40 * F, 0.10 * F, 0.0016), "MissileBlack")


def tails(g, hull):
    seam, dark, bolt = "ReaperSeam", "ReaperDark", "ReaperBolt"
    long, lean = 11.93, math.atan2(6.42, 10.05)
    front = lambda s: (26.72 + 2.28 * s / long, 4.28 - 2.28 * s / long)
    hinge = 0.735
    for f in (1, -1):
        with placed(g, Matrix.Translation(P(0, f * 1.15, 6.0) - Vector((X(0), 0, 0))) @ Matrix.Rotation(f * lean, 4, "X")):
            rows = [(s, *front(s), lerp(0.285, 0.145, s / long)) for s in (0.0, 4.0, 8.0, 11.7)] + [(11.85, 29.03, 1.96, 0.12), (11.93, 29.12, 1.84, 0.05)]
            fin = g.wing([(s * F, X(d), c * F, 0, t * F) for s, d, c, t in rows], "ReaperTop", f, "Tail", None, borders=[0.6 * i * F for i in range(1, 20)])
            k.second_paint(g, fin.obj, "ReaperBelly", lambda c: c.z < 0)
            paint_age(fin.obj, 0.06)
            for face in (1, -1):
                line = seam if face > 0 else dark
                at = lambda s, u, gap, face=face: fin.at(s, u, face, gap)
                seams(g, at, [[(0.8 * F, hinge), (11.9 * F, hinge)]], 0.0036, "MissileBlack", 0.0010, 0.05, "Hinge line")
                seams(g, at, [[(s * F, 0.02), (s * F, hinge)] for s in (3.2, 7.6)] + [[(0.9 * F, 0.12), (11.7 * F, 0.12)], [(3.9 * F, hinge), (3.9 * F, 0.985)]], 0.0015, line)
                fasteners(g, at, [(lerp(0.9, 11.6, i / 39) * F, u) for u in (0.145, 0.705) for i in range(40)], 0.0011, bolt)
                fin.stripe(11.05 * F, 11.55 * F, 0.004, 0.99, "ReaperDark", face, 0.0011, "Tip band")
                for s in (2.6, 3.3, 6.6) if face > 0 else (4.9, 5.4):  # hinge horns
                    c = Vector(fin.at(s * F, hinge + 0.03, face, 0.002))
                    g.box("Hinge horn", c, (0.020, 0.0034, 0.0044), "GearBlack")
            front_, chord_ = sample(fin.rows, 6.1 * F)[:2]

            def upright(a, b):
                s = 6.1 * F + b
                lead, chord = sample(fin.rows, s)[:2]
                return fin.at(s, (lead - (front_ - 0.40 * chord_ - f * a)) / chord, -1, 0.0012)
            k.outward(k.letters(g, "KS", 1.45 * F, upright, "ReaperDark"), Vector((0, 0, -1)))
            shield(g, k.on_wing(fin, 9.7 * F, 0.40, -1), 0.34 * F)
            for s in (2.4, 7.8):
                lift_fairing(g, Vector(fin.at(s * F, hinge - 0.02, -1, -0.002)), 1.55 * F, 0.075 * F, 0.26 * F, "ReaperPanel")
            k.wicks(g, fin, [s * F for s in (8.6, 9.6, 10.6, 11.4)], 0.014)

    # The ventral fin and its rudder.
    rows = [(4.95 - h, d, c, t) for h, d, c, t in ((5.45, 26.9, 4.55, 0.30), (4.0, 27.72, 3.73, 0.26), (2.4, 28.62, 2.83, 0.20), (1.72, 29.0, 2.45, 0.17), (1.62, 29.12, 2.3, 0.10))]
    with placed(g, Matrix.Translation((0, 0, Z(4.95)))):
        fin = g.wing([(s * F, X(d), c * F, 0, t * F) for s, d, c, t in rows], "ReaperBelly", -1, "Ventral fin", None, True, [0.3 * i * F for i in range(-1, 11)])
        paint_age(fin.obj, 0.06)
        for face in (1, -1):
            at = lambda s, u, gap, face=face: fin.at(s, u, face, gap)
            seams(g, at, [[(0.15 * F, 0.72), (3.28 * F, 0.72)]], 0.0034, "MissileBlack", 0.0010, 0.05, "Hinge line")
            seams(g, at, [[(0.15 * F, 0.10), (3.2 * F, 0.10)], [(1.75 * F, 0.02), (1.75 * F, 0.72)]], 0.0015, dark)
            fasteners(g, at, [(lerp(0.2, 3.15, i / 14) * F, u) for u in (0.13, 0.69) for i in range(15)], 0.0012, bolt)
            for s in (0.42, 2.9):
                c = Vector(fin.at(s * F, 0.76, face, 0.002))
                g.box("Hinge horn", c, (0.022, 0.0044, 0.0034), "GearBlack")
            c = Vector(fin.at(1.75 * F, 0.66, face, 0))
            Hull(g, "Rudder actuator", [(c.x + 0.8 * F * t, 0.075 * F * q, 0.075 * F * q, 0.075 * F * q, c.z, 1, 1) for t, q in ((-1, 0.1), (-0.6, 0.7), (0, 1), (0.6, 0.8), (0.95, 0.1))], "ReaperBelly", 3, 18, c.y)
            wide = lambda a, b, gap, face=face: fin.at(1.02 * F - b, 0.40 + face * a / (3.75 * F), face, gap)
            for word, a, b, size in (("AF", -0.92, 0.17, 0.32), ("26", -0.92, -0.17, 0.30), ("009", 0.12, 0, 1.45)):
                project = lambda p, q, a=a, b=b: wide(a * F + p, b * F + q, 0.0012)
                k.outward(k.letters(g, word, size * F, project, "ReaperDark"), Vector((0, face, 0)))
        foot = Vector(fin.at(3.33 * F, 0.5, 1, 0))
        g.box("Tail bumper", (foot.x - 0.01, 0, foot.z - 0.003), (0.040, 0.0075, 0.008), "GearBlack", 0.002)
        g.ball("Tail light", (X(31.4), 0, Z(1.9) - Z(4.95)), (0.006, 0.004, 0.006), "Frost", 12, 8)


def sensors(g, hull):
    """The camera ball, the nose cameras and air-data boom, and every aerial."""
    skin, on_top, under = hull.point, hull.face(1), hull.face(-1)
    c, r = P(3.75, 0, 2.91), 0.90 * F
    # A collar fairs the ball into the keel.
    plan = lambda q, back: [(c.x + (q * cos(a) - back * max(0, -cos(a)) ** 1.5) * F, c.y + q * F * sin(a)) for a in (i * tau / 56 for i in range(56))]
    rings = [[(x, y, Z(h)) for x, y in plan(q, b)] for h, q, b in ((3.80, 1.12, 0.62), (3.50, 1.08, 0.50), (3.37, 1.04, 0.36), (3.33, 1.00, 0.30), (3.35, 0.90, 0.18))]
    k.crisp(k.recalc(g.loft("Turret collar", rings, "ReaperPanel", True)), 40)
    collar = lambda a, z, gap: (c.x + (1.075 + gap / F) * F * cos(a), c.y + (1.075 + gap / F) * F * sin(a), z)
    fasteners(g, collar, [(a, Z(3.43)) for a in (i * tau / 18 for i in range(-4, 5))], 0.0016, "BrightSteel")
    ball = lambda u, v, gap: Vector(((r + gap) * cos(u), (r + gap) * sin(u) * cos(v), (r + gap) * sin(u) * sin(v)))
    with placed(g, Matrix.Translation(c) @ Matrix.Rotation(0.10, 4, "Y")):
        cut = math.acos(0.70)
        turned(g, "Camera ball", [(r * cos(lerp(cut, pi, i / 30)), max(0.0004, r * sin(lerp(cut, pi, i / 30)))) for i in range(31)], "MtsGrey", 56)
        face = r * 0.70
        turned(g, "Camera face", [(face, r * 0.714), (face + r * 0.012, r * 0.700)], "MtsGrey", 56)
        # Side covers with their ring of screws and a data plate.
        for s in (1, -1):
            cap = lambda a, b, gap, s=s: Vector((a, s * (math.sqrt(max(0, r * r - a * a - b * b)) + gap), b))
            ring = [(0.50 * r * cos(i * tau / 40), 0.50 * r * sin(i * tau / 40) + 0.12 * r) for i in range(40)]
            seams(g, cap, [[*ring, ring[0]]], r * 0.028, "ReaperDark", 0.0006, 0.02)
            wide = [(0.62 * r * cos(i * tau / 40), 0.62 * r * sin(i * tau / 40) + 0.12 * r) for i in range(40)]
            seams(g, cap, [wide[18:42]], r * 0.018, "ReaperDark", 0.0006, 0.02)
            fasteners(g, cap, [(0.56 * r * cos(i * tau / 14), 0.56 * r * sin(i * tau / 14) + 0.12 * r) for i in range(14)], r * 0.020, "BrightSteel", 0.0010)
            tile(g, "Data plate", cap, [(-0.12 * r, -0.33 * r), (0.12 * r, -0.33 * r), (0.12 * r, -0.24 * r), (-0.12 * r, -0.24 * r)], "Ice", 0.0008, (0, s, 0), 2)
        # The big eight-sided window, and the smaller ones over it, each in a bright frame.
        flat = lambda a, b, gap: Vector((face + r * 0.012 + gap, a, b))
        eight = lambda y, z, w, h, cut: [(y + a * w * r, z + b * h * r) for a, b in ((1, -1 + cut), (1, 1 - cut), (1 - cut, 1), (-1 + cut, 1), (-1, 1 - cut), (-1, -1 + cut), (-1 + cut, -1), (1 - cut, -1))]
        for outline, glass in ((eight(0, -0.18 * r, 0.52, 0.41, 0.42), "MtsGlass"), (eight(-0.21 * r, 0.385 * r, 0.17, 0.085, 0.35), "MtsViolet"), (eight(0.20 * r, 0.385 * r, 0.14, 0.085, 0.45), "MtsViolet"), (eight(-0.50 * r, 0.34 * r, 0.055, 0.055, 0.6), "Lens"), (eight(0.50 * r, 0.34 * r, 0.055, 0.055, 0.6), "Gold")):
            mid = Vector((sum(p[0] for p in outline) / 8, sum(p[1] for p in outline) / 8))
            grow = lambda q, outline=outline, mid=mid: [flat(*(mid + (Vector(p) - mid) * q), 0) for p in outline]
            up = lambda ring, h: [p + Vector((h * r, 0, 0)) for p in ring]
            k.recalc(g.loft("Window frame", [grow(1.12), up(grow(1.10), 0.028), up(grow(1.0), 0.028), up(grow(0.98), 0.004)], "BrightSteel", False))
            k.outward(g.mesh("Window", up(grow(1.0), 0.012), [tuple(range(8))], glass), Vector((1, 0, 0)))
        warn = [(-0.40 * r, -0.675 * r), (-0.24 * r, -0.675 * r), (-0.24 * r, -0.622 * r), (-0.40 * r, -0.622 * r)]
        k.outward(g.mesh("Laser placard", [flat(*p, 0.0006) for p in warn], [(0, 1, 2, 3)], "Red"), Vector((1, 0, 0)))
        for a in (2.2, 2.5):
            seams(g, ball, [[(a, i * tau / 60) for i in range(61)]], r * 0.014, "ReaperDark", 0.0005, 1)

    # The nose: one camera above the chine and one below it, and the boom with its vanes.
    for h, a in ((4.70, 1), (4.36, -1)):
        x = X(0.045)
        n = Vector((0.90, 0, 0.42 * a)).normalized()
        at = Vector((x, 0, Z(h)))
        for paint, p, q, r0, r1 in (("ReaperDark", -0.012, 0.0035, 0.158 * F, 0.150 * F), ("GearBlack", 0.0035, 0.0045, 0.138 * F, 0.132 * F), ("MtsGlass", 0.0045, 0.0052, 0.118 * F, 0.085 * F)):
            g.tube("Nose camera", at + n * p, at + n * q, r0, paint, r1, 32)
    a, b = P(0.42, 0, 5.02), P(-2.15, 0, 4.98)
    turned(g, "Boom fairing", [(a.x - 0.012, 0.215 * F), (X(0.22), 0.165 * F), (X(-0.05), 0.095 * F), (X(-0.32), 0.060 * F), (X(-0.42), 0.048 * F)], "ReaperTop", 28, (0, 0, a.z))
    g.tube("Air-data boom", P(-0.35, 0, 5.02), P(-1.35, 0, 5.0), 0.046 * F, "ReaperTop", 0.036 * F, 18)
    g.tube("Air-data probe", P(-1.35, 0, 5.0), b, 0.032 * F, "BrightSteel", 0.013 * F, 16)
    for d, way in ((-1.30, Vector((0, 0, 1))), (-1.52, Vector((0, 1, 0)))):
        q = P(d, 0, 5.0)
        g.tube("Vane hub", q + Vector((0.004, 0, 0)), q - Vector((0.004, 0, 0)), 0.060 * F, "GearBlack", n=18)
        for s in (1, -1):
            g.tube("Vane shaft", q, q + way * s * 0.17 * F, 0.011 * F, "BrightSteel", n=8)
            g.box("Vane", q + way * s * 0.17 * F - Vector((0.10 * F, 0, 0)), (0.27 * F, *((0.012 * F, 0.075 * F) if way.z else (0.075 * F, 0.012 * F))), "GearBlack")

    # Data link aerials: a mushroom on the back, and a drum on a pylon left of the nose leg.
    base = on_top(X(11.05), 0, 0)[2]
    stem = lambda name, rows, paint: g.loft(name, [[(X(d) + a * F * cos(t), y * F + b * F * sin(t), z) for t in (i * tau / 40 for i in range(40))] for d, y, a, b, z in rows], paint, True)
    k.crisp(k.recalc(stem("Data link dome", [(11.10, 0, 0.44, 0.30, base - 0.004), (11.08, 0, 0.36, 0.23, base + 0.10 * F), (11.05, 0, 0.30, 0.20, base + 0.24 * F), (11.0, 0, 0.36, 0.30, base + 0.33 * F), (10.97, 0, 0.54, 0.52, base + 0.42 * F),
          (10.95, 0, 0.66, 0.66, base + 0.54 * F), (10.95, 0, 0.67, 0.67, base + 0.60 * F), (10.95, 0, 0.61, 0.61, base + 0.72 * F), (10.95, 0, 0.46, 0.46, base + 0.83 * F), (10.95, 0, 0.24, 0.24, base + 0.90 * F), (10.95, 0, 0.09, 0.09, base + 0.915 * F)], "ReaperTop")), 50)
    g.tube("Dome cap", (X(10.95), 0, base + 0.90 * F), (X(10.95), 0, base + 1.0 * F), 0.075 * F, "ReaperPanel", 0.055 * F, 18)
    y = 0.88
    root = under(X(9.75), y * F, 0)[2]
    k.crisp(k.recalc(stem("Data link stem", [(9.80, y, 0.62, 0.30, root + 0.006), (9.80, y, 0.55, 0.23, root - 0.05 * F), (9.75, y, 0.42, 0.15, root - 0.16 * F), (9.70, y, 0.38, 0.13, root - 0.75 * F)], "ReaperBelly")), 40)
    drum = lambda q, z: [(X(9.90) + (0.62 * q * cos(t) - 0.50 * q * max(0, -cos(t)) ** 1.4) * F, y * F + 0.50 * q * F * sin(t), root - z * F) for t in (i * tau / 48 for i in range(48))]
    k.crisp(k.recalc(g.loft("Data link drum", [drum(q, z) for q, z in ((0.80, 0.60), (0.95, 0.63), (1.0, 0.70), (1.0, 1.38), (0.95, 1.47), (0.80, 1.52))], "ReaperBelly", True)), 40)
    seams(g, lambda t, z, gap: (lambda p, n: p + n * gap)(Vector(drum(1.0, z)[int(t) % 48]), Vector((cos(t * tau / 48), sin(t * tau / 48), 0))), [[(i, 1.05) for i in range(49)]], 0.0016, "ReaperDark", 0.0008, 1)
    foot = lambda t, z, gap: under(X(9.8) + 0.72 * F * cos(t), (y + 0.40 * sin(t)) * F, gap)
    fasteners(g, foot, [(i * tau / 14, 0) for i in range(14)], 0.0015, "BrightSteel")
    # Satellite navigation aerials, blades and whips along the back; blades and drains along the belly.
    for d, y, paint in ((13.8, 0.30, "RimWhite"), (14.7, -0.30, "RimWhite"), (15.6, 0.30, "RimWhite"), (18.9, 0, "RimWhite"), (20.3, 0.35, "RimWhite"), (22.6, 0, "RimWhite")):
        disc_on(g, on_top, X(d), y * F, [("BrightSteel", -0.001, 0.0012, 0.0170, 0.0165), (paint, 0.0012, 0.0052, 0.0150, 0.0118), (paint, 0.0052, 0.0070, 0.0118, 0.0050)])
    for d, y in ((14.2, 0.05), (16.6, -0.1), (21.4, 0.2)):
        c = on_top(X(d), y * F, 0)
        g.box("Aerial block", (c[0], c[1], c[2] + 0.004), (0.022, 0.016, 0.010), "GearBlack", 0.002)
    blade(g, X(12.75), 0, on_top(X(12.75), 0, 0)[2] - 0.001, 0.46 * F, 0.36 * F, "ReaperTop", 0.35)
    for d in (17.6, 23.4):
        c = Vector(on_top(X(d), 0.12 * F, 0))
        g.tube("Whip foot", c, c + Vector((0, 0, 0.008)), 0.0042, "Bronze", 0.0034, 12)
        g.tube("Whip aerial", c + Vector((0, 0, 0.008)), c + Vector((-0.001, 0, 0.034)), 0.0026, "GearBlack", 0.0022, 10)
    for d, y in ((16.1, 0.55), (17.1, -0.5), (22.7, 0.0), (24.8, 0.35)):
        blade(g, X(d), y * F, under(X(d), y * F, 0)[2] + 0.001, 0.32 * F, 0.30 * F, "ReaperBelly", 0.5, False)
    k.drains(g, skin, [(X(d), k.DOWN + s) for d, s in ((6.9, 0.35), (16.7, -0.3), (28.0, 0.25), (29.4, -0.2), (31.6, 0.15))])
    for d, up in ((20.9, 1), (8.6, -1)):
        z = (on_top if up > 0 else under)(X(d), -0.35 * F, 0)[2]
        k.strobe(g, (X(d), -0.35 * F, z), up, 0.0075)


def strut(g, name, a, b, r, paint, end=None, n=20):
    g.tube(name, a, b, r * F, paint, None if end is None else end * F, n)


def main_wheel(g, f, hub):
    """A tyre on a white bolted hub, with its brake inboard."""
    wheel(g, hub, 0.72 * F, 0.46 * F, f, 0, "RimWhite")
    turned_y = lambda name, out, in_, r0, r1, paint, at=(0, 0), n=32: g.tube(name, hub + Vector((at[0], f * in_ * F, at[1])), hub + Vector((at[0], f * out * F, at[1])), r0 * F, paint, r1 * F, n)
    turned_y("Hub cover", 0.185, 0.150, 0.352, 0.300, "RimWhite")
    turned_y("Hub cap", 0.235, 0.180, 0.105, 0.075, "RimWhite", n=20)
    for i in range(8):
        a = i * tau / 8
        turned_y("Hub bolt", 0.202, 0.180, 0.024, 0.024, "Bolt", (0.21 * F * cos(a), 0.21 * F * sin(a)), 6)
        turned_y("Hub vent", 0.176, 0.150, 0.026, 0.026, "MissileBlack", (0.322 * F * cos(a + 0.39), 0.322 * F * sin(a + 0.39)), 8)
    for i, q in enumerate((0.36, 0.33, 0.30)):
        y = -f * (0.24 + 0.055 * i) * F
        g.tube("Brake disc", hub + Vector((0, y, 0)), hub + Vector((0, y - f * 0.030 * F, 0)), q * F, "HotMetal" if i % 2 else "BrightSteel", n=36)
    for t in (0.6, 2.5):
        g.box("Brake caliper", hub + Vector((0.31 * F * cos(t), -f * 0.31 * F, 0.31 * F * sin(t))), (0.20 * F, 0.17 * F, 0.15 * F), "GearBlack", 0.02 * F)


def main_leg(g, f):
    """A tapered metal leg, with the black damper that works between its middle and the axle casting."""
    top, foot = P(18.15, f * 1.02, 4.45), P(18.55, f * 5.28, 0.86)
    way = (foot - top).normalized()
    fore = Vector((1, 0, 0))
    across = way.cross(fore).normalized()
    fore = across.cross(way).normalized()
    rings = []
    for i in range(25):
        t = i / 24
        flare = max(0, 1 - t / 0.16)
        wide, deep = (lerp(0.215, 0.150, t) + 0.20 * flare ** 1.6) * F, (lerp(0.155, 0.115, t) + 0.05 * flare) * F
        c = top.lerp(foot, t)
        rings.append([c + fore * wide * math.copysign(abs(cos(a)) ** 0.8, cos(a)) + across * deep * math.copysign(abs(sin(a)) ** 0.8, sin(a)) for a in (j * tau / 28 for j in range(28))])
    k.recalc(g.loft("Main leg", rings, "GearSteel", True))
    out = across if across.z > 0 else -across
    aft = -fore
    g.tube("Leg pivot", top - Vector((0.42 * F, 0, 0)), top + Vector((0.42 * F, 0, 0)), 0.155 * F, "BrightSteel", n=24)
    # Damper: lug, barrel, chromed rod.
    a, b = top.lerp(foot, 0.46) + out * 0.10 * F + aft * 0.20 * F, foot + out * 0.16 * F + aft * 0.30 * F
    for p in (a, b):
        g.tube("Damper pin", p - aft * 0.17 * F, p + aft * 0.13 * F, 0.062 * F, "BrightSteel", n=16)
    strut(g, "Damper rod", a, a.lerp(b, 0.34), 0.062, "PolishedMetal")
    strut(g, "Damper", a.lerp(b, 0.30), a.lerp(b, 0.94), 0.145, "GearBlack", n=26)
    for t in (0.31, 0.60, 0.92):
        g.torus("Damper band", a.lerp(b, t), b - a, 0.146 * F, 0.013 * F, "BrightSteel" if t < 0.9 else "GearSteel", 28, 6)
    g.box("Axle casting", foot, (0.40 * F, 0.26 * F, 0.36 * F), "GearSteel", 0.05 * F)
    g.box("Torque arm", foot + aft * 0.22 * F, (0.32 * F, 0.12 * F, 0.16 * F), "GearBlack", 0.03 * F)
    side = lambda t, q=0.21: top.lerp(foot, t) + aft * q * F - out * 0.03 * F
    for i, q in enumerate((0.20, 0.25)):
        g.line("Brake line", curve([side(0.06, q), side(0.35, q), side(0.7, q), side(0.96, q + 0.05)], 5), 0.0014, "Hose" if i else "BrightSteel", 7)
    for t in (0.14, 0.34, 0.56, 0.78):
        g.box("Line clamp", side(t, 0.22), (0.10 * F, 0.05 * F, 0.05 * F), "BrightSteel")
    g.box("Data plate", top.lerp(foot, 0.40) + fore * 0.185 * F, (0.004, 0.10 * F, 0.16 * F), "BrightSteel", 0.0006)
    return top, foot


def nose_leg(g):
    """A raked black barrel, a bronze knuckle that steers and a bright fork."""
    top, knee, foot = P(10.75, 0, 3.95), P(9.35, 0, 2.18), P(8.72, 0, 1.40)
    way = (foot - top).normalized()
    front = Vector((way.z, 0, -way.x)) * -1
    front = front if front.x > 0 else -front
    strut(g, "Nose leg", top, knee, 0.215, "GearBlack", 0.200, 32)
    strut(g, "Nose leg sleeve", knee, knee + way * 0.09 * F, 0.215, "BrightSteel", n=32)
    strut(g, "Nose leg barrel", knee, foot, 0.158, "Bronze", n=28)
    for t in (0.16, 0.55, 0.97):
        g.torus("Leg collar", top.lerp(knee, t), way, 0.212 * F, 0.016 * F, "GearBlack" if t < 0.9 else "BrightSteel", 32, 6)
    g.tube("Leg pivot", top + Vector((0, -0.34 * F, 0)), top + Vector((0, 0.34 * F, 0)), 0.12 * F, "BrightSteel", n=20)
    # Knuckle: a steering post that carries the fork.
    a, b = P(8.45, 0, 1.92), P(8.45, 0, 1.24)
    strut(g, "Steering post", a, b, 0.175, "Bronze", 0.165, 28)
    g.box("Knuckle", P(8.62, 0, 1.52), (0.42 * F, 0.25 * F, 0.36 * F), "Bronze", 0.05 * F)
    for h in (1.92, 1.30):
        g.torus("Post ring", P(8.45, 0, h), (0, 0, 1), 0.172 * F, 0.022 * F, "BrightSteel", 28, 6)
    strut(g, "Post cap", a, a + Vector((0, 0, 0.07 * F)), 0.10, "BrightSteel", 0.07)
    for i in range(6):
        t = i * tau / 6
        c = a + Vector((0.13 * F * cos(t), 0.13 * F * sin(t), 0))
        g.tube("Post bolt", c, c + Vector((0, 0, 0.035 * F)), 0.018 * F, "Bolt", n=6)
    # Scissor links ahead of the leg, and the steering damper.
    p = top.lerp(knee, 0.80) + front * 0.24 * F
    q = P(8.62, 0, 2.28) + front * 0.16 * F
    for s in (1, -1):
        y = Vector((0, s * 0.085 * F, 0))
        g.line("Scissor link", [p + y, q + y * 0.6], 0.036 * F, "GearBlack", 10)
        g.line("Scissor link", [q + y * 0.6, a + y * 1.2 + Vector((0.05 * F, 0, -0.04 * F))], 0.036 * F, "GearBlack", 10)
        g.line("Drag brace", [P(12.3, s * 0.26, 3.95), top.lerp(knee, 0.62) + Vector((0, s * 0.20 * F, 0))], 0.045 * F, "GearSteel", 12)
    for c in (p, q):
        g.tube("Link pin", c - Vector((0, 0.13 * F, 0)), c + Vector((0, 0.13 * F, 0)), 0.045 * F, "BrightSteel", n=14)
    hub, r = P(8.33, 0, 0.60), 0.60 * F
    wheel(g, hub, r, 0.34 * F, 1, 6, "RimWhite")
    g.box("Fork crown", P(8.44, 0, 1.26), (0.34 * F, 0.50 * F, 0.10 * F), "BrightSteel", 0.03 * F)
    for s in (1, -1):
        arm = [(0.17, 0), (-0.15, 0), (-0.13, -0.42), (-0.02, -0.72), (0.09, -0.78), (0.18, -0.70), (0.19, -0.40)]
        with placed(g, Matrix.Translation(P(8.44, s * 0.235, 1.26))):
            plate(g, "Fork arm", [(x * F, z * F) for x, z in arm], 0.055 * F, "BrightSteel", 0.10)
        g.tube("Axle nut", hub + Vector((0, s * 0.20 * F, 0)), hub + Vector((0, s * 0.31 * F, 0)), 0.070 * F, "GearSteel", 0.055 * F, 6)
    for s in (1, -1):
        g.line("Steering line", curve([top.lerp(knee, 0.2) + front * 0.23 * F + Vector((0, s * 0.10 * F, 0)), top.lerp(knee, 0.85) + front * 0.25 * F + Vector((0, s * 0.12 * F, 0)), P(8.75, s * 0.20, 2.05), P(8.6, s * 0.19, 1.62)], 5), 0.0014, "Hose", 7)
    c = top.lerp(knee, 0.62) + front * 0.22 * F
    g.tube("Taxi light", c, c + Vector((0.15 * F, 0, -0.02 * F)), 0.105 * F, "BrightSteel", 0.135 * F, 28)
    g.tube("Taxi light glass", c + Vector((0.148 * F, 0, -0.02 * F)), c + Vector((0.162 * F, 0, -0.022 * F)), 0.120 * F, "Frost", n=28)
    return top, foot


def undercarriage(g, hull):
    """The gear, down for the ground and folded aft into its open bays for flight."""
    with g.gear():
        for f in (1, -1):
            _, foot = main_leg(g, f)
            hub = P(18.62, f * 6.0, 0.72)
            g.tube("Axle", foot, hub, 0.095 * F, "BrightSteel", n=20)
            main_wheel(g, f, hub)
            strut(g, "Retraction jack", P(20.6, f * 0.95, 4.95), P(18.35, f * 1.85, 3.80), 0.075, "BrightSteel")
            strut(g, "Retraction barrel", P(20.6, f * 0.95, 4.95), P(19.4, f * 1.42, 4.34), 0.115, "GearBlack")
        nose_leg(g)

    def folded(build, args, aim, shift):
        first = len(g.parts)
        top, foot = build(g, *args)
        turn = Matrix.Translation(top + Vector(shift) * F) @ (foot - top).rotation_difference(Vector(aim)).to_matrix().to_4x4() @ Matrix.Translation(-top)
        for obj in g.parts[first:]:
            obj.data.transform(turn)
            obj.name = "Stowed_" + obj.name.removeprefix("Gear_")
    for f in (1, -1):  # the wheels turn as they fold, and hang a little below the belly
        folded(main_leg, (f,), (-1, 0, 0.01), (0, -f * 0.06, 0.25))
        first = len(g.parts)
        hub = P(24.35, f * 1.12, 4.62)
        main_wheel(g, f, hub)
        g.tube("Axle", hub + Vector((0.5 * F, -f * 0.30 * F, 0)), hub, 0.095 * F, "BrightSteel", n=16)
        for obj in g.parts[first:]:
            obj.name = "Stowed_" + obj.name.removeprefix("Gear_")
    folded(nose_leg, (), (-1, 0, 0.02), (0, 0, 0.50))

    # What the bays hold: frames, pipes, a bottle and wiring.
    for f in (1, -1):
        for i in range(6):
            d = 18.9 + 1.4 * i
            g.box("Bay frame", P(d, f * 0.80, 5.18), (0.05 * F, 0.10 * F, 0.55 * F), "BayWall")
        for i, paint in enumerate(("BrightSteel", "Wire", "Hose", "Bronze")):
            g.line("Bay pipe", curve([P(18.3, f * (0.70 + 0.05 * i), 5.30 + 0.05 * i), P(22, f * (0.66 + 0.05 * i), 5.34 + 0.05 * i), P(26.2, f * (0.64 + 0.05 * i), 5.36 + 0.05 * i)], 4), 0.0017, paint, 7)
        strut(g, "Hydraulic bottle", P(19.1, f * 0.92, 5.42), P(20.1, f * 0.92, 5.44), 0.12, "Bronze", n=22)
    for i in range(4):
        g.box("Bay frame", P(11.2 + 1.1 * i, 0, 4.72), (0.05 * F, 0.72 * F, 0.10 * F), "BayWall")
    for y, paint in ((-0.22, "BrightSteel"), (0.18, "Hose"), (0.25, "Wire")):
        g.line("Bay pipe", [P(10.3, y, 4.62), P(12.6, y * 1.05, 4.66), P(14.9, y, 4.68)], 0.0016, paint, 7)


def reaper(g):
    hull = body(g)
    nacelle(g, hull)
    airscrew(g)
    wings(g, hull)
    tails(g, hull)
    sensors(g, hull)
    undercarriage(g, hull)
    k.quiet(g, 0.045)


def weather(materials, finish):
    """Detail for Blender's renders that the web viewer does without: grime, uneven gloss and turning marks in the metal."""
    for paint, (metal, rough, _) in finish.items():
        tree = materials[paint].node_tree
        add, link, shader = tree.nodes.new, tree.links.new, tree.nodes["Principled BSDF"]
        shade, mix, where, cloud, gloss, bump = (add("ShaderNode" + kind) for kind in ("Attribute", "Mix", "TexCoord", "TexNoise", "MapRange", "Bump"))
        shade.attribute_name, mix.data_type, mix.blend_type = "Shade", "RGBA", "MULTIPLY"
        mix.inputs["Factor"].default_value = 0.6
        mix.inputs["A"].default_value = shader.inputs["Base Color"].default_value
        link(shade.outputs["Color"], mix.inputs["B"])
        link(mix.outputs["Result"], shader.inputs["Base Color"])
        cloud.inputs["Scale"].default_value, cloud.inputs["Detail"].default_value = 16, 6
        gloss.inputs["To Min"].default_value, gloss.inputs["To Max"].default_value = max(0.03, rough - 0.10), rough + 0.10
        link(where.outputs["Object"], cloud.inputs["Vector"])
        link(cloud.outputs["Fac"], gloss.inputs["Value"])
        link(gloss.outputs["Result"], shader.inputs["Roughness"])
        relief = cloud
        if paint == "SpunMetal":
            relief = add("ShaderNodeTexWave")
            relief.bands_direction, relief.inputs["Scale"].default_value, relief.inputs["Distortion"].default_value = "X", 190, 0.4
            link(where.outputs["Object"], relief.inputs["Vector"])
        bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = (0.10, 0.0004) if metal == 1 else (0.05, 0.0008)
        link(relief.outputs["Fac"], bump.inputs["Height"])
        link(bump.outputs["Normal"], shader.inputs["Normal"])
