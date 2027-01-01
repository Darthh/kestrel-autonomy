"""The detailed ALTIUS-600 in its reconnaissance fit, with a camera ball for a nose: a tube-launched aircraft whose wings, tails and propeller unfold.

Sizes follow the published 1.0 m length and 2.54 m span. The profile was measured from the U.S. Army's side view after its
perspective was worked out from the two wing tips, and the nose from Anduril's own film. Lengths here are in metres: `d` behind
the nose, `y` to port and `h` above the axis of the round fore body. 1 unit is 0.71 m.
Seen in photographs: every outline, the camera's notched window, collar and its lock slots, "600", the white lettering under the belly, the wing
slot, the step in each half, the tails with their caps and black joints, the hinged blades. Seen only on the larger 700: the round port, the
yellow triangles and the stencils. Plausible only: what lies behind the camera's window, the flaperons, hatches, aerials, pitot tube, drain holes, lights and what the small print says.
"""

import itertools
import math
from bisect import bisect_right
from math import cos, pi, sin, tau

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import curve, fasteners, hatch, placed, seams, stencil, tile, turned
from fine_reaper import disc_on, paint_age
from fleet_geometry import lerp, smooth_rows

PALETTE = {
    "AltiusGrey": "a4aaab", "AltiusWing": "abb1b2", "AltiusSeam": "5c6466", "AltiusScrew": "858d8f", "AltiusDark": "24282a", "AltiusBlack": "191a1b",
    "AltiusBall": "202123", "AltiusBezel": "333436", "AltiusGlass": "07090d", "AltiusIris": "0f1a2c", "AltiusIrisWarm": "1f1418", "AltiusSteel": "b0b4b6", "AltiusAlloy": "8f9496",
    "AltiusBlade": "131416", "AltiusWhite": "e6e9e8", "AltiusYellow": "e3cf2e", "AltiusPatch": "959b9c", "AltiusVoid": "0c0d0e",
}
# Metalness, roughness and the weight of a clear coat.
FINISH = {
    "AltiusGrey": (0.05, 0.42, 0.35), "AltiusWing": (0.05, 0.40, 0.40), "AltiusPatch": (0.05, 0.46, 0.30), "AltiusBlack": (0.0, 0.40, 0.35), "AltiusBall": (0.05, 0.44, 0.25),
    "AltiusBezel": (0.05, 0.45, 0.3), "AltiusGlass": (0.0, 0.05, 1.0), "AltiusIris": (0.0, 0.06, 1.0), "AltiusIrisWarm": (0.0, 0.06, 1.0), "AltiusSteel": (1, 0.24, 0), "AltiusAlloy": (1, 0.38, 0),
    "AltiusBlade": (0.0, 0.16, 1.0), "AltiusWhite": (0.0, 0.45, 0.3), "AltiusYellow": (0.0, 0.42, 0.3), "AltiusVoid": (0.0, 0.8, 0.0), "AltiusDark": (0.0, 0.5, 0.2),
}

M = 1.40  # units to a metre
X = lambda d: (0.455 - d) * M
Z = lambda h: (h + 0.05) * M
P = lambda d, y, h: Vector((X(d), y * M, Z(h)))
ease = k.k_ease
ROOT_EDGE = 0.3255  # of the wing's leading edge at the body
INCIDENCE = math.tan(math.radians(5.5))  # the wing sits nose up on the body


def wing_height(y, f):
    """Middle of a wing half: the starboard root lies over the port one, as both do when they are folded back along the boom."""
    return lerp(0.0340, 0.1250, (y - 0.05) / 1.22) + (0 if f > 0 else 0.0085)


SEAM, SCREW, DARK = "AltiusSeam", "AltiusScrew", "AltiusDark"

# d, half width above, half width below, top, bottom, middle, how square
BODY = [
    (0.1795, 0.0685, 0.0685, 0.0685, -0.0685, 0.0, 0), (0.25, 0.0685, 0.0685, 0.0685, -0.0685, 0.0, 0), (0.34, 0.0685, 0.0685, 0.0685, -0.0685, 0.0, 0), (0.375, 0.0685, 0.0685, 0.0678, -0.0685, 0.0, 0),
    (0.400, 0.0683, 0.0685, 0.0654, -0.0685, 0.0, 0), (0.423, 0.0672, 0.0684, 0.0617, -0.0685, -0.001, 0.03), (0.446, 0.0640, 0.0678, 0.0566, -0.0683, -0.003, 0.10), (0.470, 0.0580, 0.0658, 0.0507, -0.0672, -0.006, 0.24),
    (0.494, 0.0505, 0.0620, 0.0446, -0.0650, -0.010, 0.43), (0.518, 0.0430, 0.0560, 0.0382, -0.0630, -0.0145, 0.64), (0.542, 0.0373, 0.0483, 0.0313, -0.0622, -0.0185, 0.82), (0.565, 0.0336, 0.0412, 0.0243, -0.0620, -0.0215, 0.94),
    (0.589, 0.0318, 0.0356, 0.0176, -0.0620, -0.0235, 1), (0.613, 0.0312, 0.0326, 0.0135, -0.0620, -0.0245, 1), (0.640, 0.0310, 0.0313, 0.0125, -0.0620, -0.0247, 1), (0.72, 0.0310, 0.0310, 0.0125, -0.0620, -0.0247, 1),
    (0.80, 0.0310, 0.0310, 0.0125, -0.0620, -0.0247, 1), (0.868, 0.0310, 0.0310, 0.0125, -0.0620, -0.0247, 1), (0.885, 0.0309, 0.0309, 0.0124, -0.0619, -0.0247, 0.93), (0.905, 0.0302, 0.0302, 0.0115, -0.0610, -0.0247, 0.68),
    (0.925, 0.0289, 0.0289, 0.0091, -0.0586, -0.0247, 0.34), (0.942, 0.0269, 0.0269, 0.0051, -0.0546, -0.0247, 0.10), (0.9555, 0.0250, 0.0250, 0.0003, -0.0497, -0.0247, 0),
]


class Body:
    """A round fore body that turns into a flat-sided boom with bevelled lower edges. A surface point is a ray from the middle: the angle runs
    from port (0) over the back (pi / 2) to starboard (pi) and round the keel (1.5 pi)."""

    def __init__(self, g, xs, sides=144):
        self.rows = smooth_rows([(X(r[0]), *r[1:]) for r in reversed(BODY)], 6)
        self.at = [r[0] for r in self.rows]
        # Angles lie closer together at the boom's corners.
        n = sides // 2
        weight = lambda a: 1 + 1.6 * sum(math.exp(-((a - c) / 0.13) ** 2) for c in (0.88, pi - 0.88, pi + 0.42, pi + 0.98, tau - 0.98, tau - 0.42))
        fine = [i * tau / 4000 for i in range(4001)]
        total = list(itertools.accumulate((weight(a) for a in fine), initial=0))
        self.angles = [fine[min(4000, bisect_right(total, total[4001] * i / (2 * n)) - 1)] for i in range(2 * n)]
        m = len(self.angles)
        verts = [self(x, a) for x in xs for a in self.angles]
        faces = [(j * m + i, j * m + (i + 1) % m, (j + 1) * m + (i + 1) % m, (j + 1) * m + i) for j in range(len(xs) - 1) for i in range(m)]
        faces += [tuple(reversed(range(m))), tuple(range(m * (len(xs) - 1), m * len(xs)))]
        self.obj = k.recalc(g.mesh("Fuselage", verts, faces, "AltiusGrey", True))

    def row(self, x):
        i = min(max(bisect_right(self.at, x) - 1, 0), len(self.at) - 2)
        a, b = self.rows[i], self.rows[i + 1]
        t = min(1, max(0, (x - a[0]) / (b[0] - a[0])))
        return [lerp(p, q, t) for p, q in zip(a[1:], b[1:])]

    def outline(self, x, a, gap=0.0):
        up, low, top, bottom, c, square = self.row(x)
        u, v = cos(a), sin(a)
        w = lerp(up, low, ease(0.5 - 1.1 * v))
        high = top - c if v > 0 else c - bottom
        r = 1 / math.hypot(u / w, v / high)
        if square > 0:
            # The far side of a few flat faces; the power rounds the edge between them.
            q = 15
            flat = [abs(u) / w, max(0, v) / (top - c), max(0, -v) / (c - bottom), (0.56 * abs(u) + 0.83 * max(0, -v)) / (0.56 * w + 0.83 * (c - bottom) - 0.0135)]
            r = lerp(r, sum(f ** q for f in flat) ** (-1 / q), square)
        r += gap
        return r * u, c + r * v

    def __call__(self, x, a, gap=0.0):
        y, h = self.outline(x, a, gap / M)
        return (x, y * M, Z(h))

    def find(self, x, lo, hi, axis, value):
        rising = self.outline(x, hi)[axis] > self.outline(x, lo)[axis]
        for _ in range(30):
            mid = (lo + hi) / 2
            if (self.outline(x, mid)[axis] < value) == rising:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    def flank(self, side):
        """The port (1) or starboard (-1) side as a surface of (x, height in units)."""
        def at(x, z, gap):
            a = self.find(x, -pi / 2, pi / 2, 1, z / M - 0.05)
            return self(x, a if side > 0 else pi - a, gap)
        return at

    def face(self, up):
        """The back (1) or belly (-1) as a surface of (x, y)."""
        def at(x, y, gap):
            lo, hi = (0, pi) if up > 0 else (pi, tau)
            return self(x, self.find(x, lo, hi, 0, y / M), gap)
        return at


def ribbon(g, on, paths, width, paint="AltiusWhite", gap=0.0009):
    """Bold strokes laid on a surface."""
    return seams(g, on, paths, width, paint, gap, 0.0035, "Number stroke")


def number(g, on, x, z, high, f):
    """The type number in round strokes, as Anduril draws it, reading from the nose on port."""
    w, pen = high * 0.55, high * 0.165
    step = w + pen * 1.75
    arc = lambda cx, cy, rx, ry, a0, a1, n=14: [(cx + rx * cos(lerp(a0, a1, i / n)), cy + ry * sin(lerp(a0, a1, i / n))) for i in range(n + 1)]
    h, b = (high - pen) / 2, (w - pen * 0.2) / 2
    ring = arc(0, h - b, b, b, 0, pi) + arc(0, -h + b, b, b, pi, tau)
    six = arc(0, h - b, b, b, 0.42, pi) + [(-b, 0), (-b, -h + b)] + arc(0, -h + b, b, b, pi, tau + pi, 26)
    for i, path in enumerate((six, [*ring, ring[0]], [*ring, ring[0]])):
        ribbon(g, on, [[(x - f * ((i - 1) * step + u), z + v) for u, v in path]], pen)


def flag_mark(g, on, x, z, size, f, text=(), paint="AltiusWhite", turn=1):
    """A yellow corner mark with two lines of small print beside it."""
    tile(g, "Yellow mark", on, [(x, z), (x - f * size, z), (x, z - turn * size)], "AltiusYellow", 0.0011, Vector(on(x, z, 0.01)) - Vector(on(x, z, 0)), 3, 0.01)
    for i, t in enumerate(text):
        stencil(g, on, t, x - f * size * (1.5 + 0.11 * len(t)), z - turn * size * (0.18 + 0.52 * i), size * 0.22 * len(t), paint, True, 1.0, f > 0, 0.0008, 1)


def fuselage(g):
    edges = [0.1795, 0.1815]
    xs = sorted({round(X(d), 5) for d in [*edges, *(0.19 + 0.0125 * i for i in range(18)), *(0.415 + 0.0045 * i for i in range(50)), *(0.64 + 0.02 * i for i in range(12)), *(0.871 + 0.0035 * i for i in range(24)), 0.9555]})
    body = Body(g, xs)
    flank = {f: body.flank(f) for f in (1, -1)}
    # Each wing root leaves through a slot that fits round it and runs on aft, where the half swings when it folds.
    for f in (1, -1):
        u = [0.0, 0.03, 0.10, 0.20, 0.35, 0.50, 0.70]
        thick = [0.0915 * 0.080 * 2 * math.sqrt(q * (1 - q)) * (1 - 0.62 * q) for q in u]
        mid = lambda d: wing_height(0.057, f) + (0.378 - d) * INCIDENCE
        edge = [(ROOT_EDGE + 0.0915 * q, t) for q, t in zip(u, thick)]
        upper = [(d - 0.0030 * (1 - q), mid(d) + t + 0.0022) for (d, t), q in zip(edge, u)]
        lower = [(d - 0.0030 * (1 - q), mid(d) - t - 0.0034) for (d, t), q in zip(edge, u)]
        outline = [*upper, (0.425, mid(0.425) + 0.0032), (0.4475, 0.0305), (0.4470, 0.0268), *reversed(lower)]
        slot = [tuple(q) for q in k.eased([(X(d), Z(h)) for d, h in outline], 0.004, 3)]
        body.obj = k.drill(g, body.obj, [slot], lambda u, v, t: (u, t, v), *sorted((f * 0.016, f * 0.14)), "AltiusVoid")
    paint_age(body.obj, 0.05)
    arc = lambda d, a, b, n=48: [(X(d), lerp(a, b, i / n)) for i in range(n + 1)]

    # Joints: behind the nose section, round the hood over the wing and across the boom.
    seams(g, body, [arc(0.1835, 0, tau, 96)], 0.0016, SEAM)
    fasteners(g, body, [(X(0.1885), (i + 0.5) * tau / 12) for i in range(12)], 0.0026, SCREW, sides=12)
    fasteners(g, body, [(X(0.1885), (i + 0.5) * tau / 12) for i in range(12)], 0.0011, DARK, 0.0019)
    for f in (1, -1):
        on = flank[f]
        hood = curve([(X(d), Z(h), 0) for d, h in ((0.4455, 0.0285), (0.458, 0.0205), (0.475, 0.0145), (0.500, 0.0118), (0.545, 0.0112), (0.580, 0.0110))], 6)
        seams(g, on, [[(p.x, p.y) for p in hood]], 0.0020, DARK)
        fasteners(g, on, [(p.x, p.y + 0.0062) for p in hood[3::5]], 0.0015, SCREW, sides=10)
        a = body.find(X(0.306), 0, pi / 2, 1, 0.0395)
        seams(g, body, [[(X(0.3065), lerp(a, pi / 2, i / 20) if f > 0 else pi - lerp(a, pi / 2, i / 20)) for i in range(21)]], 0.0016, SEAM)
        fasteners(g, body, [(X(0.3125), q if f > 0 else pi - q) for q in (0.95, 1.2, 1.45)], 0.0015, SCREW, sides=10)
    seams(g, body, [arc(0.5835, 0.95, pi - 0.95, 24)], 0.0016, SEAM)
    seams(g, body, [arc(0.868, 0, tau, 96), arc(0.9465, 0, tau, 64)], 0.0015, SEAM)

    # The pivot both halves turn on, under its cap.
    back, belly = body.face(1), body.face(-1)
    c = X(0.3745)
    top = lambda a, b, gap: back(c + a, b, gap)
    for q, paint, gap in ((0.0262, SEAM, 0.0005), (0.0250, "AltiusPatch", 0.0008), (0.0150, DARK, 0.0011), (0.0140, "AltiusSteel", 0.0014), (0.0060, "AltiusVoid", 0.0017)):
        k.disc(g, top, q, paint, gap, 48)
    fasteners(g, top, [(0.0100 * cos((i + 0.5) * tau / 6), 0.0100 * sin((i + 0.5) * tau / 6)) for i in range(6)], 0.0016, DARK, 0.0017, 8)
    fasteners(g, top, [(0.0200 * cos((i + 0.5) * tau / 8), 0.0200 * sin((i + 0.5) * tau / 8)) for i in range(8)], 0.0016, SCREW, 0.0011, 10)
    g.tube("Wing pivot", P(0.3745, 0, 0.024), P(0.3745, 0, 0.0555), 0.019 * M, "AltiusSteel", n=40)
    for h in (0.0315, 0.0395, 0.0475):
        g.torus("Pivot washer", P(0.3745, 0, h), (0, 0, 1), 0.0195 * M, 0.0011 * M, "AltiusAlloy", 40, 6)

    # Hatches and round fittings.
    hatch(g, belly, X(0.455), X(0.345), -0.032 * M, 0.032 * M, SEAM, SCREW, (7, 4), 0.10, 0.0016, r=0.0015)
    hatch(g, belly, X(0.655), X(0.575), -0.0165 * M, 0.0165 * M, SEAM, SCREW, (5, 2), 0.13, 0.0014, r=0.0014)
    hatch(g, belly, X(0.845), X(0.775), -0.0165 * M, 0.0165 * M, SEAM, SCREW, (5, 2), 0.13, 0.0014, r=0.0014)
    hatch(g, back, X(0.845), X(0.690), -0.0195 * M, 0.0195 * M, SEAM, SCREW, (8, 2), 0.13, 0.0014, r=0.0014)
    for d, y in ((0.335, 0), (0.470, 0.012), (0.470, -0.012), (0.560, 0), (0.668, 0), (0.765, 0), (0.852, 0)):
        disc_on(g, belly, X(d), y * M, [("AltiusSteel", -0.001, 0.0005, 0.0030, 0.0029), ("AltiusVoid", 0.0005, 0.0006, 0.0018, 0.0018)])  # drain holes
    for q, paint, gap in ((0.0300, SEAM, 0.0005), (0.0288, "AltiusPatch", 0.0008)):  # the satellite aerial under its flush cover
        k.disc(g, lambda a, b, gap: back(X(0.252) + a, b, gap), q, paint, gap, 56)
    for i in range(8):
        a = i * tau / 8
        fasteners(g, back, [(X(0.252) + 0.0252 * cos(a), 0.0252 * sin(a))], 0.0013, SCREW, 0.0014)
    for f in (1, -1):
        on = flank[f]
        # The round port near the tail and its print.
        x, z = X(0.797), Z(-0.0135)
        disc_on(g, on, x, z, [(DARK, -0.001, 0.0010, 0.0098, 0.0096), ("AltiusPatch", 0.0010, 0.0015, 0.0062, 0.0060), ("AltiusVoid", 0.0015, 0.0016, 0.0042, 0.0042)])
        stencil(g, on, "GROUND POWER", x - f * 0.004, z + 0.0165, 0.040, "AltiusWhite", True, 1.0, f > 0, 0.0008, 1)
        fasteners(g, on, [(X(0.783), Z(-0.0262)), (X(0.811), Z(-0.0262)), (X(0.696), Z(-0.0195)), (X(0.640), Z(-0.0030)), (X(0.856), Z(0.0040)), (X(0.856), Z(-0.0340))], 0.0019, SCREW, sides=12)
        fasteners(g, on, [(X(0.783), Z(-0.0262)), (X(0.811), Z(-0.0262)), (X(0.696), Z(-0.0195)), (X(0.640), Z(-0.0030)), (X(0.856), Z(0.0040)), (X(0.856), Z(-0.0340))], 0.0008, DARK, 0.0019)
        flag_mark(g, on, X(0.713 if f > 0 else 0.727), Z(0.0035), 0.0100, f, ("REMOVE BEFORE", "LAUNCH TUBE"))
        flag_mark(g, on, X(0.655 if f > 0 else 0.669), Z(-0.0395), 0.0070, f, ("LIFT POINT",))
        flag_mark(g, on, X(0.462 if f > 0 else 0.470), Z(-0.0220), 0.0080, f, ("NO HANDLING",  "SERVICE PANEL"))
        number(g, on, X(0.2218), Z(-0.0195), 0.0252 * M, f)
        stencil(g, on, "ANDURIL", X(0.742), Z(-0.0245), 0.062, "AltiusWhite", True, 1.0, f > 0, 0.0011, 2)
        for d, h in ((0.268, 0.0330), (0.276, 0.0330)):  # static ports
            disc_on(g, on, X(d), Z(h), [("AltiusSteel", -0.001, 0.0006, 0.0032, 0.0031), ("AltiusVoid", 0.0006, 0.0007, 0.0009, 0.0009)])
        stencil(g, on, "STATIC", X(0.272), Z(0.0385), 0.017, DARK, True, 1.0, f > 0, 0.0008, 1)
        # A skid-proof stop for the folded tail.
        disc_on(g, on, X(0.668), Z(-0.0195), [(DARK, -0.001, 0.0024, 0.0042, 0.0038)])
    stencil(g, belly, "ANDURIL", X(0.258), 0, 0.150, "AltiusWhite", True, 1.0, True, 0.0011, 3)
    stencil(g, belly, "ALTIUS-600   SN 0417", X(0.512), 0.0, 0.062, DARK, True, 1.0, True, 0.0008, 1)
    return body


def nose(g):
    """The camera ball, the neck it rolls on and the black collar."""
    n = 96
    r, c = 0.0640, 0.0640
    lathe = lambda name, rows, paint, caps=True, m=n: k.crisp(k.recalc(turned(g, name, [(X(d), q * M) for d, q in rows], paint, m, (0, 0, Z(0)), caps)), 30)
    dome = [(c - r * cos(a), max(1e-4, r * sin(a))) for a in (i * pi / 2 / 30 for i in range(31))] + [(0.078, r), (0.092, r), (0.1040, r), (0.1075, r * 0.988), (0.1095, r * 0.955), (0.1100, r * 0.90)]
    ball = lathe("Camera ball", dome, "AltiusBall")
    # A notch with sloping walls, its floor one flat window that looks ahead and down.
    at = lambda u, v, w: (X(c - u * r), v * r * M, Z(w * r))
    top, low = (0.820, -0.105), (0.345, -0.870)  # the window's upper and lower edges, in radii ahead of and above the ball's centre
    up = Vector((top[0] - low[0], 0, top[1] - low[1])).normalized()
    face = Vector((top[1] - low[1], 0, -(top[0] - low[0]))).normalized()
    half, out = 0.41, 0.60
    wall = lambda p, lift: (p[0] + out, half + out * 0.55, p[1] + lift)
    inner = [(q[0], f * half, q[1]) for q, f in ((top, 1), (top, -1), (low, -1), (low, 1))]
    far = [(a, f * b, c_) for (a, b, c_), f in ((wall(top, 0.50), 1), (wall(top, 0.50), -1), (wall(low, -0.28), -1), (wall(low, -0.28), 1))]
    ball = k.carve(g, ball, "Window notch", [at(*p) for p in inner + far], [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "AltiusBezel")
    mid = Vector(at((top[0] + low[0]) / 2, 0, (top[1] + low[1]) / 2))
    k.second_paint(g, ball, "AltiusGlass", lambda p: abs((p - mid).dot(face)) < 2e-5 * M and abs(p.y) < half * r * M and abs((p - mid).dot(up)) < 0.5 * r * M)
    glass = lambda a, b, gap: mid + Vector((0, a, 0)) + b * up + face * gap
    for a, b, q, paint in ((0.0115, 0.008, 0.0155, "AltiusIris"), (-0.0190, 0.010, 0.0100, "AltiusIrisWarm"), (-0.0190, -0.016, 0.0055, "AltiusIris")):
        for share, tint, gap in ((1.08, "AltiusBall", 0.0004), (1.0, "AltiusGlass", 0.0007), (0.90, paint, 0.0010), (0.42, "AltiusGlass", 0.0013)):
            k.disc(g, lambda u, v, gap: glass(a + u, b + v, gap), q * share, tint, gap, 40)
    lathe("Neck", [(0.1085, 0.0565), (0.1290, 0.0565)], "AltiusVoid", False)
    collar = [(0.1290, 0.0560), (0.1275, 0.0585), (0.1245, 0.0625), (0.1222, 0.0650), (0.1213, 0.0662), (0.1211, 0.0673), (0.1216, 0.0681), (0.1230, 0.0687), (0.1260, 0.0689), (0.1792, 0.0689), (0.1799, 0.0680), (0.1799, 0.0600)]
    lathe("Collar", collar, "AltiusBlack", False)
    skin = lambda x, a, gap=0.0: (x, (0.0689 * M + gap) * cos(a), Z(0) + (0.0689 * M + gap) * sin(a))
    seams(g, skin, [[(X(0.1300), i * tau / 96) for i in range(97)]], 0.0014, "AltiusVoid", 0.0006, 1, "Collar joint")
    for i in range(4):  # the hooked slots that lock the nose on, each with its index dot
        a = 0.95 + i * pi / 2
        seams(g, skin, [[(X(d), a + t) for d, t in ((0.1798, 0.0), (0.1735, 0.0), (0.1700, 0.03), (0.1690, 0.08), (0.1690, 0.17), (0.1672, 0.215))]], 0.0052, "AltiusVoid", 0.0009, 0.005, "Lock slot")
        fasteners(g, skin, [(X(0.1690), a + 0.17)], 0.0040, "AltiusVoid", 0.0010, 14)
        fasteners(g, skin, [(X(0.1640), a - 0.12)], 0.0021, "AltiusWhite", 0.0008, 12)
    for i in range(8):
        a = (i + 0.5) * tau / 8 + 0.2
        fasteners(g, skin, [(X(0.1365), a)], 0.0029, "AltiusAlloy", 0.0007, 14)
        fasteners(g, skin, [(X(0.1365), a)], 0.0013, "AltiusVoid", 0.0010, 6)
    # Ridges either side of the camera run from the window under the ball's chin.
    under = lambda a, v, gap: (X(c) + math.sqrt(1 - v * v) * (r * M + gap) * cos(a), v * (r * M + gap), Z(0) - math.sqrt(1 - v * v) * (r * M + gap) * sin(a))
    for f in (1, -1):
        for v, a0, wide, paint, gap in ((0.505, 1.25, 0.0011, "AltiusVoid", 0.0005), (0.615, 0.22, 0.0013, "AltiusVoid", 0.0005), (0.640, 0.22, 0.0024, "AltiusBezel", 0.0006)):
            # Each fades in; behind the ball's middle it runs on along the cylinder.
            def ridge(a, b, f=f, v=v, a0=a0, wide=wide, gap=gap):
                t = f * v + (a - 0.5) * wide / (r * M) * min(1, 3.5 * b)
                return under(lerp(a0, pi / 2, b / 0.6), t, gap) if b < 0.6 else (X(c + 0.038 * (b - 0.6) / 0.4), t * (r * M + gap), Z(0) - math.sqrt(1 - t * t) * (r * M + gap))
            k.outward(g.patch("Chin ridge", ridge, paint, 1, 40), Vector((0, 0, -1)))["flat"] = True


def half(g, f):
    """One wing half: a metal root on the pivot, an inner panel and the longer outer one that sleeves over it."""
    high = lambda y: wing_height(y, f)
    unit = lambda rows: [(y * M, X(d), c * M, Z(high(y)), t * c * M) for y, d, c, t in rows]
    tilt = Matrix.Identity(4)
    tilt[2][0] = INCIDENCE
    tilt[2][3] = -tilt[2][0] * X(0.378)
    with placed(g, tilt):
        inner = g.wing(unit([(0.036, 0.3275, 0.088, 0.078), (0.050, ROOT_EDGE, 0.0915, 0.080), (0.377, ROOT_EDGE, 0.0915, 0.080)]), "AltiusWing", f, "Inner wing", borders=[y * M for y in (0.10, 0.17, 0.24, 0.30, 0.34)])
        outer = g.wing(unit([(0.362, 0.3245, 0.1005, 0.0875), (1.245, 0.3245, 0.1005, 0.080), *((1.246 + 0.024 * sin(q), 0.3245 + 0.0070 * (1 - cos(q)), 0.1005 - 0.0130 * (1 - cos(q)), 0.080 * max(0.22, cos(q)) ** 0.7) for q in (i * pi / 18 for i in range(1, 10)))]),
                       "AltiusWing", f, "Outer wing", borders=[(0.45 + 0.08 * i) * M for i in range(10)])
        for w in (inner, outer):
            paint_age(w.obj, 0.03)
        g.box("Root fitting", (X(0.3745), f * 0.030 * M, Z(high(0.03))), (0.052 * M, 0.030 * M, 0.0075 * M), "AltiusSteel", 0.0016)
        m = lambda *v: tuple(q * M for q in v[:2]) + v[2:]
        for face in (1, -1):
            on, off = (lambda y, u, gap, face=face, w=w: w.at(y, u, face, gap) for w in (inner, outer))
            # The sleeve: its dark mouth, a band behind it and the pins that lock the halves straight.
            seams(g, on, [[(0.3605 * M, u / 24) for u in range(1, 24)]], 0.0040, "AltiusVoid", 0.0005, 1, "Sleeve mouth")
            seams(g, off, [[(0.3860 * M, 0.02 + 0.95 * u / 24) for u in range(25)]], 0.0015, SEAM, 0.0007, 1)
            fasteners(g, off, [(0.3740 * M, u) for u in (0.12, 0.24, 0.36, 0.48, 0.60, 0.72)], 0.0019, SCREW, 0.0007, 12)
            fasteners(g, off, [(0.3740 * M, u) for u in (0.12, 0.24, 0.36, 0.48, 0.60, 0.72)], 0.0008, DARK, 0.0010, 6)
            fasteners(g, on, [(0.346 * M, u) for u in (0.30, 0.58)], 0.0036, "AltiusSteel", 0.0007, 16)
            fasteners(g, on, [(0.346 * M, u) for u in (0.30, 0.58)], 0.0020, "AltiusVoid", 0.0010, 16)
            k.joints(g, outer, SEAM, DARK, [m(0.900, 1.225, 0.765)], [m(0.386, 1.245, 0.30)], [(y * M, 0.02, u) for y, u in ((0.66, 0.97), (0.90, 0.765), (1.245, 0.97))], [], (face,), 0.0013)
            k.joints(g, inner, SEAM, DARK, [], [m(0.085, 0.355, 0.30)], [(y * M, 0.02, 0.97) for y in (0.085,)], [], (face,), 0.0013)
            fasteners(g, off, [(y * M, u) for y in (0.652, 0.668) for u in (0.10, 0.22, 0.40, 0.55, 0.70, 0.85)], 0.0014, SCREW, 0.0008, 10)
            fasteners(g, on, [(0.078 * M, u) for u in (0.10, 0.22, 0.40, 0.55, 0.70, 0.85)], 0.0014, SCREW, 0.0008, 10)
        under = lambda y, u, gap: outer.at(y, u, -1, gap)
        hatch(g, under, 1.035 * M, 1.085 * M, 0.42, 0.68, SEAM, SCREW, (4, 3), 0.16, 0.0013, r=0.0013)  # the flaperon's servo
        k.linkage(g, outer, 1.060 * M, 0.765, 0.018 * M, 0.0085 * M, -1, DARK)
        for y in (0.935, 1.185):
            k.fairing(g, Vector(under(y * M, 0.775, 0)), 0.030, 0.0030, "AltiusWing", "Flaperon hinge")
        for y in (0.60, 1.20):
            disc_on(g, under, y * M, 0.86 if y < 1 else 0.60, [("AltiusSteel", -0.001, 0.0005, 0.0024, 0.0023), ("AltiusVoid", 0.0005, 0.0006, 0.0013, 0.0013)])
        # Print, and corner marks at the sleeve and the tip.
        for w, y, u, text, wide in ((outer, 0.455, 0.14, "WING LOCK  PUSH TO RELEASE", 0.120), (outer, 1.060, 0.86, "NO PUSH", 0.040), (inner, 0.140, 0.14, "FOLD AFT", 0.034)):
            k.wing_text(g, w, text, y * M, u, wide, DARK, 1, 0.0008, 1)
        for w, y, u, face in ((outer, 0.396, 0.05, 1), (outer, 1.236, 0.05, 1), (outer, 0.396, 0.05, -1)):
            top = lambda a, b, gap, w=w, face=face: w.at(a, b, face, gap)
            tile(g, "Yellow mark", top, [(y * M, u), ((y + (0.008 if y < 1 else -0.008)) * M, u), (y * M, u + 0.085)], "AltiusYellow", 0.0011, (0, 0, face), 3, 0.01)
        # A thin light let into each tip, and a tail light of the same make behind it.
        for u, paint, long in ((0.16, "Red" if f > 0 else "Jade", 0.0110), (0.80, "Ice", 0.0070)):
            p = Vector(outer.at(1.2685 * M, u, 1, 0)).lerp(Vector(outer.at(1.2685 * M, u, -1, 0)), 0.5)
            g.ball("Tip light", p, (long, 0.0040, 0.0030), paint, 18, 8)
        for y in (1.14, 1.19, 1.235):
            g.tube("Static wick", outer.at(y * M, 0.990, 1, 0), Vector(outer.at(y * M, 0.990, 1, 0)) - Vector((0.018, 0, 0)), 0.0007, DARK, 0.0004, 6)
        if f < 0:  # the pitot tube, on the half that lies on top
            p = Vector(inner.at(0.270 * M, 0.0, 1, 0))
            g.tube("Pitot foot", p - Vector((0.012, 0, 0)), p + Vector((0.004, 0, 0)), 0.0042, "AltiusWing", 0.0030, 16)
            g.tube("Pitot tube", p, p + Vector((0.040, 0, 0)), 0.0020, "AltiusSteel", 0.0016, 14)
            g.tube("Pitot mouth", p + Vector((0.040, 0, 0)), p + Vector((0.0403, 0, 0)), 0.0010, "AltiusVoid", n=10)


LEAN = math.radians(37.3)  # of each tail surface from the vertical


def tail(g, f):
    """A cap on the boom's side, a black joint and the long flat surface that swings down from it, drawn for port and mirrored."""
    mirror = Matrix.Diagonal((1, f, 1, 1))
    with placed(g, mirror):
        # Middle of the cap (y, h), half its chord, half its thickness, from its rounded top down to the joint.
        path = [(0.0290, 0.0045, 0.0060, 0.0020), (0.0296, 0.0030, 0.0125, 0.0042), (0.0302, -0.0010, 0.0172, 0.0058), (0.0306, -0.0090, 0.0212, 0.0066), (0.0309, -0.0200, 0.0243, 0.0070), (0.0315, -0.0300, 0.0268, 0.0073), (0.0338, -0.0390, 0.0288, 0.0071), (0.0388, -0.0467, 0.0303, 0.0062)]
        path = smooth_rows([(i, *p) for i, p in enumerate(path)], 5)
        rings = []
        for i, (_, y, h, long, thick) in enumerate(path):
            a, b = (Vector(path[j][1:3]) for j in (max(0, i - 1), min(len(path) - 1, i + 1)))
            way = (b - a).normalized()
            out = Vector((-way.y, way.x))
            shape = lambda q, e: math.copysign(abs(q) ** e, q)
            rings.append([P(0.9000 - long * shape(cos(t), 0.85), *(Vector((y, h)) + out * thick * shape(sin(t), 0.75))) for t in (j * tau / 44 for j in range(44))])
        cap = k.crisp(k.recalc(g.loft("Tail cap", rings, "AltiusGrey")), 50)
        cap["lit"] = True
        g.tube("Hinge pin", P(0.9000, 0.0350, -0.0240), P(0.9000, 0.0392, -0.0240), 0.0058, "AltiusSteel", 0.0052, 24)
        g.tube("Hinge socket", P(0.9000, 0.0392, -0.0240), P(0.9000, 0.0394, -0.0240), 0.0028, "AltiusVoid", n=6)
        for d, h in ((0.884, -0.0335), (0.916, -0.0335)):
            g.tube("Cap screw", P(d, 0.0370, h), P(d, 0.0396, h), 0.0026, SCREW, n=14)
            g.tube("Cap screw slot", P(d, 0.0396, h), P(d, 0.0398, h), 0.0012, DARK, n=6)
    s, c = sin(LEAN), cos(LEAN)
    turn = Matrix(((1, 0, 0, 0), (0, s, c, 0.0388 * M), (0, -c, s, Z(-0.0467)), (0, 0, 0, 1)))
    with placed(g, mirror @ turn):
        row = lambda y, d, c, t: (y * M, X(d), c * M, 0.0, t * c * M)
        g.wing([row(-0.0010, 0.8690, 0.0620, 0.085), row(0.0125, 0.8686, 0.0620, 0.080)], "AltiusVoid", 1, "Tail joint")
        fin = g.wing([row(0.0120, 0.8692, 0.0600, 0.062), row(0.265, 0.8640, 0.0570, 0.055), row(0.270, 0.8648, 0.0560, 0.046), row(0.2735, 0.8670, 0.0520, 0.022)], "AltiusGrey", 1, "Tail surface", borders=[(0.03 + 0.025 * i) * M for i in range(9)])
        paint_age(fin.obj, 0.03)
        for face in (1, -1):
            on = lambda y, u, gap, face=face: fin.at(y, u, face, gap)
            seams(g, on, [[(0.0250 * M, 0.02 + 0.95 * u / 20) for u in range(21)], [(0.2640 * M, 0.02 + 0.95 * u / 20) for u in range(21)], [(0.0250 * M, 0.27), (0.2640 * M, 0.27)]], 0.0012, SEAM, 0.0007, 0.05)
            fasteners(g, on, [(0.0190 * M, u) for u in (0.15, 0.35, 0.55, 0.75)], 0.0019, SCREW, 0.0007, 12)
            fasteners(g, on, [(0.0190 * M, u) for u in (0.15, 0.35, 0.55, 0.75)], 0.0008, DARK, 0.0010, 6)
            at = k.on_wing(fin, 0.082 * M, 0.34, face)
            for b, text, wide in ((0.0, "CAUTION  SPRING LOADED", 0.118), (-0.0085, "KEEP CLEAR WHEN ARMED TO UNFOLD", 0.118)):
                k.outward(k.letters(g, text, wide, lambda u, v: at(f * u, v + b, 0.0008), "AltiusWhite", 1), Vector((0, 0, face)))
            tile(g, "Yellow mark", on, [(0.0300 * M, 0.30), (0.0385 * M, 0.30), (0.0385 * M, 0.50), (0.0300 * M, 0.50)], "AltiusYellow", 0.0011, (0, 0, face), 3, 0.01)
            box = k.on_wing(fin, 0.03425 * M, 0.40, face)
            k.outward(k.letters(g, "P1" if f > 0 else "S2", 0.0075, lambda u, v: box(f * u, v, 0.0015), DARK, 1), Vector((0, 0, face)))
            tile(g, "Yellow mark", on, [(0.2625 * M, 0.94), (0.2520 * M, 0.94), (0.2625 * M, 0.76)], "AltiusYellow", 0.0011, (0, 0, face), 3, 0.01)
            tip = k.on_wing(fin, 0.2360 * M, 0.84, face)
            k.outward(k.letters(g, "NO STEP", 0.026, lambda u, v: tip(f * u, v, 0.0008), "AltiusWhite", 1), Vector((0, 0, face)))


def airscrew(g):
    """Two glossy carbon blades that fold on pins, and the pointed spinner that turns with them."""
    start = len(g.parts)
    at, r, chord = 0.9665, 0.245 * M, 0.0360 * M
    rows = [(r * t, chord * a, chord * c, 0, chord * w) for t, a, c, w in (
        (0.085, 0.16, 0.32, 0.120), (0.13, 0.17, 0.35, 0.105), (0.19, 0.27, 0.56, 0.085), (0.28, 0.41, 0.86, 0.072), (0.40, 0.47, 1.00, 0.062), (0.55, 0.44, 0.95, 0.050),
        (0.70, 0.37, 0.80, 0.040), (0.84, 0.28, 0.59, 0.030), (0.94, 0.19, 0.38, 0.021), (0.985, 0.11, 0.22, 0.013), (1.0, 0.04, 0.09, 0.006))]
    offset = math.radians(-36)

    def finish(w):
        k.outward(k.letters(g, "19 x 12 F", 0.026, lambda a, b: w.at(0.36 * r - a, 0.45 - b / chord, 1, 0.0007), "AltiusWhite", 1), Vector((0, 0, 1)))

    k.vanes(g, r, smooth_rows(rows, 5), 2, 1, "AltiusBlade", offset, 1.30, 18, finish)
    for obj in g.parts[start:]:  # the blades trail a little
        for v in obj.data.vertices:
            v.co.z -= 0.085 * max(0, math.hypot(v.co.x, v.co.y) - 0.02 * M)
    z = lambda d: (at - d) * M
    lathe = lambda name, rows, paint: k.crisp(k.recalc(g.loft(name, [[(q * M * cos(i * tau / 64), q * M * sin(i * tau / 64), z(d)) for i in range(64)] for d, q in rows], paint, False)), 25)
    lathe("Spinner backplate", [(0.9572, 0.0010), (0.9572, 0.0236), (0.9578, 0.0244), (0.9612, 0.0243), (0.9617, 0.0237)], "AltiusAlloy")
    lathe("Spinner", [(0.9617, 0.0225), (0.9619, 0.0236), (0.9645, 0.0229), (0.9680, 0.0212), (0.9730, 0.0183), (0.9790, 0.0144), (0.9850, 0.0103), (0.9910, 0.0063), (0.9955, 0.0034), (0.9985, 0.0016), (0.9998, 0.0006), (1.0, 0.0001)], "AltiusGrey")
    for i in range(6):
        a = (i + 0.5) * tau / 6 + offset
        g.tube("Spinner screw", (0.0235 * M * cos(a), 0.0235 * M * sin(a), z(0.9595)), (0.0247 * M * cos(a), 0.0247 * M * sin(a), z(0.9595)), 0.0016, SCREW, n=10)
    for i in range(2):
        with placed(g, Matrix.Rotation(offset + i * pi, 4, "Z")):
            q = lambda y, h=0.0, x=0.0: (x * M, y * M, h * M)
            g.tube("Blade opening", q(0.010), q(0.0222), 0.0082 * M, "AltiusVoid", 0.0080 * M, 28)
            for s in (1, -1):  # the fork and the pin the blade folds back on
                g.box("Blade fork", q(0.0240, 0, s * 0.0047), (0.0020 * M, 0.0150 * M, 0.0088 * M), "AltiusBlade", 0.0010)
                g.tube("Pin head", q(0.0268, 0, s * 0.0055), q(0.0268, 0, s * 0.0070), 0.0027 * M, "AltiusSteel", 0.0023 * M, 16)
            g.tube("Blade lug", q(0.0268, 0, -0.0036), q(0.0268, 0, 0.0036), 0.0046 * M, "AltiusBlade", n=24)
            g.box("Blade root", q(0.0312), (0.0052 * M, 0.0110 * M, 0.0098 * M), "AltiusBlade", 0.0022, Matrix.Rotation(math.radians(26), 4, "Y"))
    g.rotor(start, P(at, 0, -0.0247), "X", 1)
    g.torus("Spinner gap", P(0.9563, 0, -0.0247), (1, 0, 0), 0.0225 * M, 0.0014 * M, "AltiusVoid", 56, 6)


def altius(g):
    fuselage(g)
    nose(g)
    for f in (1, -1):
        half(g, f)
        tail(g, f)
    airscrew(g)
    k.quiet(g, 0.05)


EXHIBITS = {"altius600": ("Altius-600", altius)}
