"""Detailed builders for the Russian aircraft. Measured in metres from drawings and photographs, then scaled to hangar units.
Exterior art only: they carry nothing."""

from math import atan2, cos, pi, sin

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import Hull, drawn, fasteners, hatch, joints, panelled, rounded, seams, tip_light, turned, wicks
from fleet_geometry import lerp, sample

PALETTE = {
    "LanSkin": "a6acb0", "LanSeam": "687075", "LanBand": "d8b03a", "LanRing": "c4472f",
}


class Facet:
    """An eight-sided body from (distance behind the nose, radius, roundness) rows; roundness 1 is a circle."""
    faces = [(0, 1.0), (0.436, 1.033), (pi / 2, 1.0), (pi - 0.436, 1.033), (pi, 1.0), (pi + 0.436, 1.033), (1.5 * pi, 1.0), (2 * pi - 0.436, 1.033)]

    def __init__(self, g, name, rows, paint, steps=4, sides=128):
        self.rows = k.smooth_rows(rows, steps)
        rings = [[self.point(r[0], i * 2 * pi / sides) for i in range(sides)] for r in self.rows]
        self.obj = k.crisp(k.recalc(g.loft(name, rings, paint)), 50)

    def point(self, x, a, gap=0):
        r, t = sample(self.rows, x)[:2]
        q = lerp(sum(max(0.0, cos(a - n) / c) ** 34 for n, c in self.faces) ** (-1 / 34), 1, t) * r + gap
        return (x, q * cos(a), q * sin(a))

    def flank(self, side):
        """One side as a surface of (x, height)."""
        def at(x, up, gap):
            a = atan2(up, sample(self.rows, x)[0])
            return self.point(x, a if side > 0 else pi - a, gap)
        return at


def lancet(g):
    s, nose = 3.03 / 1.65, 0.80
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark = "LanSkin", "LanSeam", "Seal"
    # An eight-sided body that rounds off at both ends.
    hull = Facet(g, "Fuselage", [(X(d), r * s, t) for d, r, t in reversed([
        (0.150, 0.0585, 1), (0.158, 0.0605, 0.95), (0.200, 0.0650, 0.60), (0.245, 0.0675, 0.25), (0.300, 0.0680, 0), (0.700, 0.0680, 0), (1.160, 0.0680, 0), (1.250, 0.0665, 0.05), (1.350, 0.0610, 0.20), (1.430, 0.0520, 0.50), (1.480, 0.0410, 0.85), (1.497, 0.0360, 1), (1.500, 0.0340, 1)])], skin)
    body = hull.point
    top = lambda x, y, gap: (x, y, body(x, atan2(sample(hull.rows, x)[0], y))[2] + gap)
    low = lambda x, y, gap: (x, y, -body(x, atan2(sample(hull.rows, x)[0], y))[2] - gap)
    crown = lambda d: body(X(d), pi / 2)[2]
    ring = [i * 2 * pi / 96 for i in range(97)]
    for d in (0.240, 0.812):
        seams(g, body, [[(X(d), a) for a in ring]], 0.0095, "LanBand", 0.0009)
    for d in (0.196, 0.806, 1.405):
        seams(g, body, [[(X(d), a) for a in ring]], 0.0022, seam)
    fasteners(g, body, [(X(0.206), (i + 0.5) * pi / 8) for i in range(16)] + [(X(1.415), (i + 0.5) * pi / 8) for i in range(16)], 0.0030)

    # Lids on the back and belly, with a round front, and the screwed strip along each side.
    for surface in (top, low):
        front = k.curve([(X(0.520), 0.0405 * s, 0), (X(0.330), 0.0405 * s, 0), (X(0.285), 0.0370 * s, 0), (X(0.262), 0.0220 * s, 0), (X(0.256), 0, 0)], 7)
        seams(g, surface, [[(p.x, p.y) for p in front], [(p.x, -p.y) for p in front]], 0.0030, dark)
        rear = k.curve([(X(1.170), 0.0405 * s, 0), (X(0.900), 0.0405 * s, 0), (X(0.868), 0.0330 * s, 0), (X(0.858), 0.0160 * s, 0), (X(0.857), 0, 0)], 7)
        seams(g, surface, [[(p.x, p.y) for p in rear], [(p.x, -p.y) for p in rear]], 0.0030, dark)
        fasteners(g, surface, [(X(d), f * 0.0345 * s) for f in (1, -1) for d in (0.310, 0.372, 0.434, 0.496, 0.915, 0.985, 1.055, 1.125)], 0.0044, sides=12)
        hatch(g, surface, X(0.735), X(0.565), -0.026 * s, 0.026 * s, seam, "Bolt", (5, 3), 0.10, 0.0024, r=0.0030)
    under = k.tile(g, "Steel plate", low, rounded(X(1.385), X(1.265), -0.030 * s, 0.030 * s, 0.12)[:-1], "Alloy", 0.0030, (0, 0, -1), 5, 0.04)
    under["flat"] = True
    fasteners(g, low, [(X(d), f * w * s) for f in (1, -1) for d, w in ((1.275, 0.024), (1.375, 0.024), (1.300, 0.012), (1.350, 0.012))], 0.0048, lift=0.0042, sides=14)
    for f in (1, -1):
        flank = hull.flank(f)
        seams(g, flank, [[(X(0.250), up), (X(1.400), up)] for up in (0.0150 * s, -0.0150 * s)], 0.0020, seam)
        fasteners(g, flank, [(X(d), 0) for d in (0.287, 0.372, 0.457, 0.542, 0.697, 0.784, 0.891, 0.977, 1.062, 1.147, 1.232, 1.385)], 0.0052, sides=16)
        c = Vector(body(X(0.178), pi / 2 - f * 0.95))
        out = Vector((0, c.y, c.z)).normalized()
        g.tube("Arming plug", c - out * 0.002, c + out * 0.004, 0.0120, "Steel", 0.0110, 24)
        g.tube("Plug slot", c + out * 0.004, c + out * 0.0046, 0.0070, dark, n=20)
        shoulder = lambda x, up, gap, f=f: Vector(body(x, pi / 2 - f * (pi / 2 - 0.62) + f * up, gap))
        text = k.letters(g, "ZALA", 0.150, lambda a, b, shoulder=shoulder, f=f: shoulder(X(0.420) - f * a, b / 0.13, 0.0022), "Launcher")
        k.outward(text, Vector((0, f, 0.8)))
    for d, up in ((0.440, 1), (1.135, 1), (0.640, -1)):  # aerial stubs, two on the back and one below
        c = Vector((X(d), 0, up * crown(d)))
        g.tube("Stub base", c - Vector((0, 0, up * 0.002)), c + Vector((0, 0, up * 0.006)), 0.0275, dark, 0.0255, 32)
        g.tube("Stub aerial", c + Vector((0, 0, up * 0.006)), c + Vector((0, 0, up * 0.040)), 0.0200, "Launcher", 0.0185, 32)
        g.tube("Stub cap", c + Vector((0, 0, up * 0.040)), c + Vector((0, 0, up * 0.045)), 0.0185, "Launcher", 0.0140, 32)
        g.torus("Stub joint", c + Vector((0, 0, up * 0.012)), (0, 0, 1), 0.0200, 0.0012, "MissileBlack", 32, 5)

    # The seeker: a round-cheeked head on a black neck, cut away in front for its window.
    turned(g, "Neck", [(X(0.152), 0.0555 * s), (X(0.150), 0.0570 * s), (X(0.137), 0.0570 * s), (X(0.135), 0.0555 * s)], "MissileBlack", 64)
    for i in range(3):
        turned(g, "Neck rib", [(X(0.148 - 0.004 * i), 0.0577 * s), (X(0.1465 - 0.004 * i), 0.0577 * s)], "Seal", 64)
    head = Hull(g, "Seeker head", drawn(s, nose, [
        (0.000, 0.0040, 0.0030, -0.0030, 0.002, 0.70, 0.70), (0.0008, 0.0240, 0.0160, -0.0150, 0.002, 0.68, 0.68), (0.0030, 0.0400, 0.0270, -0.0260, 0.002, 0.66, 0.66), (0.0075, 0.0520, 0.0355, -0.0365, 0.002, 0.66, 0.66), (0.0150, 0.0615, 0.0435, -0.0480, 0.001, 0.68, 0.68), (0.030, 0.0705, 0.0530, -0.0620, -0.001, 0.70, 0.70), (0.052, 0.0755, 0.0620, -0.0755, -0.003, 0.80, 0.80), (0.075, 0.0755, 0.0665, -0.0775, -0.003, 0.86, 0.86),
        (0.098, 0.0690, 0.0660, -0.0690, -0.002, 0.94, 0.94), (0.120, 0.0605, 0.0605, -0.0600, 0.0, 1, 1), (0.134, 0.0560, 0.0560, -0.0560, 0.0, 1, 1), (0.137, 0.0550, 0.0550, -0.0550, 0.0, 1, 1)]), skin, 6, 96)
    slope = 0.62  # the window looks down by this much
    eye = k.cast(head.obj, P(0.028, 0, -0.012) + Vector((cos(slope), 0, -sin(slope))) * 0.6, (0, 1, 0), (sin(slope), 0, cos(slope)))
    pane = lambda y0, y1, q=0.0: rounded((y0 + q) * s, (y1 - q) * s, (-0.038 + q) * s, (0.036 - q) * s, 0.24)[:-1]
    k.tile(g, "Window frame", eye, pane(-0.0410, 0.0410), dark, 0.0022, (1, 0, -0.5), 20, 0.008)
    k.tile(g, "Window", eye, pane(-0.0385, 0.0060), "MissileBlack", 0.0034, (1, 0, -0.5), 20, 0.008)
    k.tile(g, "Side panel", eye, pane(0.0085, 0.0385), "Pewter", 0.0034, (1, 0, -0.5), 20, 0.008)
    spot = lambda y, z, r: [(y * s + r * s * cos(i * pi / 14), z * s + r * s * sin(i * pi / 14)) for i in range(28)]
    for y, z, r, glass in ((-0.0165, 0.012, 0.0125, "Lens"), (-0.0175, -0.018, 0.0085, "LensBlue"), (-0.0060, -0.006, 0.0040, "Gold")):
        k.tile(g, "Lens rim", eye, spot(y, z, r * 1.16), "Launcher", 0.0044, (1, 0, -0.5), 5, 0.02)
        k.tile(g, "Lens", eye, spot(y, z, r), glass, 0.0052, (1, 0, -0.5), 5, 0.02)
    fasteners(g, eye, [(0.0073 * s, lerp(-0.034, 0.032, i / 15) * s) for i in range(16)], 0.0026, lift=0.0040)
    turned(g, "Head joint", [(X(0.1215), 0.0612 * s), (X(0.1200), 0.0615 * s)], seam, 64)
    fasteners(g, head.point, [(X(0.1285), (i + 0.5) * pi / 5) for i in range(10)], 0.0034, sides=10)
    g.ball("Range finder", P(0.056, -0.0725, -0.002), (0.030, 0.014, 0.026), skin, 28, 14)
    g.tube("Range window", P(0.0470, -0.0740, -0.002), P(0.0425, -0.0740, -0.002), 0.0068, "MissileBlack", n=20)
    g.ball("Head fairing", P(0.088, 0, 0.0640), (0.026, 0.012, 0.012), skin, 24, 12)

    # Two sets of four wings, each crossed as an X; the rear ones have cut corners.
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    fore = [(0.040, 0.528, 0.242, 0, 0.040), (0.072, 0.532, 0.234, 0, 0.031), (0.110, 0.533, 0.232, 0, 0.027), (0.300, 0.527, 0.240, 0, 0.024), (0.470, 0.522, 0.247, 0, 0.020), (0.486, 0.524, 0.243, 0, 0.014), (0.492, 0.529, 0.232, 0, 0.007)]
    rear = [(0.040, 1.166, 0.272, 0, 0.040), (0.072, 1.174, 0.262, 0, 0.031), (0.110, 1.180, 0.260, 0, 0.027), (0.300, 1.193, 0.284, 0, 0.024), (0.418, 1.202, 0.300, 0, 0.021), (0.455, 1.219, 0.272, 0, 0.018), (0.484, 1.234, 0.246, 0, 0.012), (0.490, 1.242, 0.232, 0, 0.006)]
    for rows, hinge, y0, y1, d in ((fore, 0.880, 0.115, 0.330, 0.45), (rear, 0.800, 0.115, 0.350, 1.10)):
        for f, turn in ((1, 35.5), (1, -35.5), (-1, 35.5), (-1, -35.5)):
            with k.placed(g, Matrix.Rotation(turn * pi / 180, 4, "X")):
                w = g.wing(k.smooth_rows(panelled(s, nose, rows), 3), skin, f, "Wing", None, borders=[s * 0.03 * i for i in range(2, 17)])
                w.obj["flat"] = True
                joints(g, w, seam, dark, [m(y0, y1, hinge)], [m(0.085, 0.468, 0.24)], [(0.084 * s, 0.03, 0.97), (0.468 * s, 0.03, 0.97)], [m(0.095, 0.460, 0.28, 22)], width=0.0022)
                for face in (1, -1):
                    on = lambda y, u, gap, w=w, face=face: w.at(y, u, face, gap)
                    k.linkage(g, w, 0.165 * s, hinge, 0.052, 0.017, face, dark)
                    hatch(g, on, 0.205 * s, 0.255 * s, 0.42, 0.62, seam, "Bolt", (3, 3), 0.14, 0.0020, r=0.0022)
                    for u in (0.20, 0.52, 0.80):
                        c, n = Vector(on(0.092 * s, u, 0)), Vector((0, 0, face))
                        g.tube("Root screw", c - n * 0.001, c + n * 0.0026, 0.0060, "Bolt", n=14)
                wicks(g, w, [s * (0.36 + 0.04 * i) for i in range(3)], 0.024)
                tip_light(g, w, 0.476 * s, 0.35, 0.8)

    # The tail: a red ring, a square flange, the motor and a grey two-blade propeller.
    turned(g, "Tail ring", [(X(1.499), 0.0365 * s), (X(1.501), 0.0385 * s), (X(1.505), 0.0385 * s), (X(1.507), 0.0365 * s)], "LanRing", 56)
    turned(g, "Ring lip", [(X(1.4985), 0.0372 * s), (X(1.4965), 0.0372 * s)], "Ice", 56)
    g.box("Motor flange", (X(1.5105), 0, 0), (0.0110, 0.0600 * s, 0.0600 * s), "Launcher", 0.004, Matrix.Rotation(pi / 4, 4, "X"))
    for i in range(4):
        a = i * pi / 2
        g.tube("Flange screw", P(1.5130, 0.0355 * cos(a), 0.0355 * sin(a)), P(1.5165, 0.0355 * cos(a), 0.0355 * sin(a)), 0.0062, "LanRing", n=14)
    turned(g, "Motor", [(X(1.513), 0.0290 * s), (X(1.517), 0.0305 * s), (X(1.572), 0.0305 * s), (X(1.580), 0.0270 * s), (X(1.583), 0.0120 * s)], "Launcher", 48)
    for i in range(16):
        a = i * pi / 8
        g.box("Motor slot", (X(1.553), 0.0305 * s * cos(a), 0.0305 * s * sin(a)), (0.036, 0.0028, 0.0085), "MissileBlack", rotation=Matrix.Rotation(a, 4, "X"))
    for d in (1.524, 1.570):
        turned(g, "Motor ring", [(X(d), 0.0311 * s), (X(d + 0.003), 0.0311 * s)], "Pewter", 48)
    turned(g, "Motor shaft", [(X(1.580), 0.0065 * s), (X(1.612), 0.0065 * s)], "Steel", 20)
    k.propeller(g, (X(1.612), 0, 0), 0.162 * s, 0.060, 2, 1, "LanSkin", "Pewter", "X", 1.0, 0.9, "Launcher")
    k.quiet(g)


EXHIBITS = {"lancet": ("ZALA-Lancet", lancet)}
