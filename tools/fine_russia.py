"""Detailed builders for the Russian aircraft. Measured in metres from drawings and photographs, then scaled to hangar units.
Exterior art only: they carry nothing."""

from math import atan2, cos, pi, sin

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import DOWN, Hull, drawn, fasteners, hatch, joints, knob, panelled, plate, round_seams, rounded, seams, stack, stencil, tip_light, turned, turret, wicks, wing_text
from fleet_geometry import lerp, sample

PALETTE = {
    "RusBlue": "2547a0", "RusRed": "c4342b",
    "LanSkin": "a6acb0", "LanSeam": "687075", "LanBand": "d8b03a", "LanRing": "c4472f",
    "OrlSkin": "a0a9b1", "OrlSeam": "636d76", "OrlTape": "b2b9bd", "OrlCord": "8f2b2a",
    "MolSkin": "adb2b3", "MolSeam": "737a7c", "MolCowl": "6b7276", "MolCowlSeam": "3f4549", "MolInside": "50575b", "MolPly": "b08b5a", "MolGrain": "8a683f", "MolBattery": "24508f", "MolBatten": "bfae87", "MolTape": "8d9497",
    "FpvRed": "a8322d", "FpvThread": "30363d", "FpvPack": "20262b", "FpvWrap": "2c5a43", "FpvBoard": "1f4038", "FpvStrap": "7d2227",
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


def wrap(g, wing, y0, y1, paint):
    """Tape right round a wing, as fine as the skin where it turns over the leading edge."""
    n = 60
    ring = lambda y: [wing.at(y, (1 - cos(2 * pi * i / n)) / 2, 1 if i < n / 2 else -1, 0.0012) for i in range(n)]
    g.loft("Tape", [ring(y0), ring(y1)], paint, caps=False, flip=wing.sign > 0)


def pack(g, name, x0, x1, wide, low, high, paint, r, trim):
    """A block along x with rounded long edges."""
    half = wide / 2
    return k.prism(g, name, [(half, low), (half, high), (-half, high), (-half, low)], x0, x1, paint, r=r, n=5, trim=trim)


def flush(g):
    """Tape and battens lie on the skin, so they cast no shadow on it."""
    for obj in g.parts:
        if "ape" in obj.name or obj.name.startswith("Batten"):
            obj["flat"] = True
    k.quiet(g)


def orlan10(g):
    """Drawn at one hangar unit to a metre."""
    X = lambda d: 0.95 - d
    P = lambda d, y, z: Vector((X(d), y, z))
    skin, seam, dark = "OrlSkin", "OrlSeam", "Seal"
    # A deep square nose that tapers all the way to the tail.
    hull = Hull(g, "Fuselage", drawn(1, 0.95, [(d, w, top, low, (top + low) / 2, e, e) for d, w, top, low, e in (
        (0.0780, 0.052, 0.040, -0.094, 0.60), (0.0788, 0.066, 0.054, -0.112, 0.58), (0.0820, 0.079, 0.064, -0.128, 0.56), (0.0900, 0.090, 0.074, -0.143, 0.55), (0.1060, 0.099, 0.083, -0.155, 0.54), (0.1400, 0.106, 0.090, -0.164, 0.54), (0.2200, 0.110, 0.095, -0.168, 0.54), (0.3300, 0.111, 0.098, -0.166, 0.55), (0.4700, 0.110, 0.101, -0.158, 0.57), (0.6200, 0.107, 0.101, -0.146, 0.60),
        (0.7700, 0.101, 0.099, -0.130, 0.64), (0.9300, 0.090, 0.094, -0.108, 0.70), (1.1000, 0.074, 0.087, -0.082, 0.76), (1.3000, 0.057, 0.077, -0.054, 0.82), (1.5000, 0.043, 0.067, -0.030, 0.88), (1.7000, 0.031, 0.058, -0.010, 0.94), (1.8400, 0.024, 0.051, 0.002, 1), (1.8850, 0.018, 0.046, 0.010, 1), (1.8950, 0.010, 0.040, 0.018, 1))]), skin, 6, 96)
    body, deck, belly = hull.point, hull.face(1), hull.face(-1)
    crown = lambda d: body(X(d), pi / 2)[2]
    keel = lambda d: body(X(d), DOWN)[2]
    # The engine hangs in a bay that opens in front, under the spinner, and on both sides.
    mouth = rounded(-0.050, 0.050, -0.134, -0.046, 0.42)[:-1]
    port = k.curve([(X(d), z, 0) for d, z in ((0.232, -0.042), (0.232, -0.092), (0.226, -0.126), (0.196, -0.138), (0.166, -0.132), (0.152, -0.108), (0.156, -0.070), (0.178, -0.042), (0.206, -0.031), (0.232, -0.042))], 4)[:-1]
    k.drill(g, hull.obj, [mouth], lambda y, z, x: (x, y, z), X(0.250), X(0.060), "MissileBlack")
    k.drill(g, hull.obj, [[(p.x, p.y) for p in port]], lambda x, z, y: (x, y, z), -0.2, 0.2, "MissileBlack")
    front = k.cast(hull.obj, (1.1, 0, 0), (0, 1, 0), (0, 0, 1))
    seams(g, front, [rounded(-0.053, 0.053, -0.137, -0.043, 0.42)], 0.0030, seam, 0.0008, 0.01)
    g.box("Engine baffle", P(0.200, 0, -0.084), (0.110, 0.004, 0.112), "MissileBlack")
    g.tube("Cylinder", P(0.190, 0, -0.040), P(0.190, 0, -0.112), 0.0200, "Pewter", n=24)
    for i in range(9):
        z = -0.047 - 0.0068 * i
        g.tube("Cooling fin", P(0.190, 0, z), P(0.190, 0, z - 0.0030), 0.0310, "Alloy", n=32)
    g.tube("Cylinder head", P(0.190, 0, -0.109), P(0.190, 0, -0.128), 0.0290, "Alloy", 0.0220, 28)
    for i in range(5):
        g.box("Head fin", P(0.190 + (i - 2) * 0.0095, 0, -0.121), (0.0026, 0.050, 0.018), "Alloy")
    g.tube("Spark plug", P(0.168, 0.004, -0.116), P(0.138, 0.012, -0.124), 0.0052, "Ice", n=12)
    g.tube("Plug cap", P(0.142, 0.011, -0.123), P(0.120, 0.016, -0.128), 0.0072, "Seal", 0.0060, 14)
    g.line("Plug lead", k.curve([P(0.122, 0.016, -0.127), P(0.112, 0.022, -0.108), P(0.130, 0.032, -0.078), P(0.170, 0.034, -0.050)], 5), 0.0030, "RedTag", 8)
    g.box("Carburettor", P(0.226, 0, -0.078), (0.030, 0.034, 0.030), "Titanium", 0.004)
    # Its silver exhaust can pokes out on the port side.
    c = Vector((X(0.190), 0, -0.082))
    side = lambda q, dx=0.0, dz=0.0: c + Vector((dx, q, dz))
    g.tube("Exhaust can", side(0.030), side(0.092), 0.0220, "Alloy", n=36)
    g.tube("Can flange", side(0.092), side(0.097), 0.0270, "Alloy", n=36)
    g.tube("Can neck", side(0.097), side(0.116), 0.0085, "Titanium", n=18)
    g.tube("Can collar", side(0.116), side(0.128), 0.0135, "Alloy", n=24)
    g.tube("Can mouth", side(0.128), side(0.1286), 0.0090, "MissileBlack", n=18)
    for i in range(4):
        a = (i + 0.5) * pi / 2
        q = (0.0195 * cos(a), 0.0195 * sin(a))
        g.tube("Can stay", side(0.095, *q), side(0.114, *q), 0.0022, "Steel", n=8)
        g.tube("Can nut", side(0.097, *q), side(0.1005, *q), 0.0040, "Bolt", n=6)
    g.tube("Can plate", side(0.112), side(0.115), 0.0240, "Alloy", n=32)
    g.tube("Muffler", P(0.190, -0.030, -0.084), P(0.190, -0.078, -0.084), 0.0180, "Titanium", 0.0150, 28)

    # A bright spinner, open at the tip, and a dark two-blade propeller that pulls.
    turned(g, "Spinner back", [(X(0.0830), 0.0440), (X(0.0800), 0.0485), (X(0.0770), 0.0485)], "Pewter", 48)
    turned(g, "Spinner", [(X(0.0765), 0.0480), (X(0.0700), 0.0478), (X(0.0450), 0.0410), (X(0.0200), 0.0310), (X(0.0030), 0.0238), (X(0.0000), 0.0220), (X(0.0004), 0.0190), (X(0.0180), 0.0175), (X(0.0184), 0.0010)], "Alloy", 56)
    turned(g, "Spinner washer", [(X(0.0184), 0.0135), (X(0.0130), 0.0135)], "Steel", 28)
    turned(g, "Spinner nut", [(X(0.0130), 0.0100), (X(0.0050), 0.0100)], "Bolt", 6)
    turned(g, "Crank end", [(X(0.0060), 0.0052), (X(0.0010), 0.0045)], "Steel", 16)
    k.propeller(g, (X(0.0560), 0, 0), 0.250, 0.036, 2, 1, "Carbon", "Trim", "X", 1.15, 0.75, "Pewter", 1, bolts=0)

    # Joints, the engine's side panel with its brass grille, and the numbers.
    round_seams(g, hull, [X(0.300)], seam, bolts=28, width=0.0020)
    round_seams(g, hull, [X(1.115)], seam, bolts=20, width=0.0026)
    round_seams(g, hull, [X(1.560)], seam, bolts=12, width=0.0018)
    for f in (1, -1):
        flank = hull.flank(f)
        panel = [(X(d), up) for d, up in ((0.318, 0.060), (0.318, -0.040), (0.336, -0.056), (0.400, -0.056), (0.414, -0.036), (0.414, 0.004), (0.440, 0.022), (0.440, 0.052), (0.424, 0.066), (0.330, 0.068), (0.318, 0.060))]
        seams(g, flank, [panel], 0.0022, seam, step=0.012)
        fasteners(g, flank, [(X(d), up) for d, up in ((0.327, 0.056), (0.327, 0.010), (0.327, -0.036), (0.368, -0.049), (0.405, -0.030), (0.431, 0.044), (0.380, 0.060))], 0.0034, "Bolt", sides=12)
        k.tile(g, "Grille", flank, [(X(0.388), -0.028), (X(0.348), -0.028), (X(0.348), 0.022), (X(0.388), 0.022)], "MissileBlack", 0.0010, (0, f, 0), 3, 0.02)
        for i in range(9):
            up = lerp(-0.0255, 0.0195, i / 8)
            g.line("Grille slat", [flank(x, up, q) for x, q in ((X(0.390), 0.0004), (X(0.386), 0.0040), (X(0.350), 0.0040), (X(0.346), 0.0004))], 0.0018, "Gold", 6)
        seams(g, flank, [[(X(0.300), -0.075), (X(0.430), -0.075), (X(0.460), -0.040), (X(1.100), -0.024)], [(X(0.300), -0.095), (X(0.560), -0.090)]], 0.0018, seam)
        knob(g, flank, X(0.272), -0.052, 0.0115, 0.0100, dark, "Launcher")
        disc = lambda a, b, gap, f=f, flank=flank: flank(X(0.505) - f * a, 0.030 + b, gap)
        k.tile(g, "Number disc", disc, [(0.0240 * cos(i * pi / 16), 0.0240 * sin(i * pi / 16)) for i in range(32)], "Launcher", 0.0012, (0, f, 0), 4, 0.02)
        k.outward(k.letters(g, "10264", 0.036, lambda a, b, disc=disc: disc(a, b, 0.0020), "Fog", 4), Vector((0, f, 0)))
        stencil(g, flank, "ОРЛАН-10", X(0.985), 0.018, 0.150, dark, True, 1.0, f > 0, curve=4)
        fasteners(g, flank, [(X(lerp(0.52, 1.08, i / 20)), -0.050) for i in range(21)], 0.0015)
        hatch(g, flank, X(0.760), X(0.660), -0.012, 0.040, seam, "Bolt", (5, 3), 0.12, 0.0020, r=0.0018)
        # The parachute's cords run from eyes on the shoulders over the wing to the back.
        eye = Vector(flank(X(0.306), 0.088, 0))
        g.tube("Cord eye", eye - Vector((0, f * 0.002, 0)), eye + Vector((0, f * 0.007, 0)), 0.0062, "Steel", n=16)
        g.torus("Eye ring", eye + Vector((0, f * 0.005, 0)), (0, 1, 0), 0.0072, 0.0020, "Alloy", 20, 6)
        rear = Vector(deck(X(0.900), f * 0.046, 0.004))
        for q, sag in ((0.0, 0.0), (0.006, 0.010)):
            g.line("Parachute cord", k.curve([eye + Vector((0, f * 0.007, 0)), P(0.375 + q, f * (0.090 - sag), 0.1130), P(0.455, f * (0.062 - q), 0.1360), P(0.585, f * (0.012 + q), 0.1480), P(0.700, f * (0.022 + sag * 2), 0.1420), P(0.790, f * (0.042 + sag * 2), 0.1200), rear], 6), 0.0024, "OrlCord", 8)
        g.tube("Rear eye", rear - Vector((0, 0, 0.006)), rear + Vector((0, 0, 0.004)), 0.0058, "Steel", n=14)
    g.torus("Cord ring", P(0.585, 0, 0.1480), (0, 0, 1), 0.0120, 0.0024, "Alloy", 24, 6)
    # On the nose: a rubber filler cap, a switch and an air vent; behind the wing, the parachute's lid.
    knob(g, deck, X(0.262), 0.012, 0.0150, 0.0160, "Rubber", "Steel")
    g.box("Switch plate", P(0.190, 0, crown(0.190) + 0.002), (0.034, 0.044, 0.005), dark, 0.0015)
    g.box("Switch", P(0.190, 0, crown(0.190) + 0.007), (0.012, 0.022, 0.007), "Launcher", 0.002)
    for y in (0.030, -0.030):
        g.tube("Vent pipe", deck(X(0.235), y, -0.002), Vector(deck(X(0.235), y, 0.010)), 0.0036, "Alloy", n=12)
    lid = rounded(X(1.075), X(0.835), -0.056, 0.056, 0.30)
    seams(g, deck, [lid], 0.0030, dark, step=0.012)
    fasteners(g, deck, [(X(lerp(0.855, 1.055, i / 8)), y) for i in range(9) for y in (0.049, -0.049)], 0.0020)
    for d in (0.838, 1.072):
        g.box("Lid latch", P(d, 0, crown(d) + 0.002), (0.018, 0.026, 0.005), "Alloy", 0.0015)
        g.tube("Latch pin", P(d, -0.017, crown(d) + 0.0045), P(d, 0.017, crown(d) + 0.0045), 0.0024, "Steel", n=10)
    for d, high in ((1.205, 0.120), (1.390, 0.095)):
        c = P(d, 0, crown(d))
        g.tube("Aerial foot", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.012)), 0.0085, dark, 0.0055, 18)
        g.tube("Whip aerial", c + Vector((0, 0, 0.010)), c + Vector((-0.020, 0, high)), 0.0024, dark, 0.0014, 10)

    # Underneath: a stabilised camera, a round plate of survey cameras, the landing cushion's cover and two launch hooks.
    turret(g, P(0.408, 0, keel(0.408) - 0.030), 0.0370, "Launcher", 0.40, 0.010, "Lens")
    c = P(0.600, 0, keel(0.600))
    plate_at = lambda x, y, gap: belly(x, y, gap)
    circle = lambda r, x=0.0, y=0.0, n=40: [(c.x + x + r * cos(i * 2 * pi / n), y + r * sin(i * 2 * pi / n)) for i in range(n)]
    k.tile(g, "Camera plate", plate_at, circle(0.074), "Pewter", 0.0020, (0, 0, -1), 6, 0.02)
    seams(g, plate_at, [circle(0.0755) + circle(0.0755)[:1]], 0.0036, dark, 0.0026, 0.02)
    fasteners(g, plate_at, circle(0.069, n=16), 0.0028, "Bolt", 0.0030, 10)
    for x, y, r, glass in ((0.032, 0.026, 0.0200, "Lens"), (0.032, -0.026, 0.0200, "LensBlue"), (-0.022, 0.030, 0.0150, "Cobalt"), (-0.026, -0.024, 0.0230, "Lens"), (-0.054, 0.004, 0.0080, "Gold")):
        m = Vector(belly(c.x + x, y, 0))
        g.tube("Lens barrel", m, m - Vector((0, 0, 0.0090)), r * 1.14, "Launcher", r * 1.06, 32)
        g.tube("Lens glass", m - Vector((0, 0, 0.0088)), m - Vector((0, 0, 0.0096)), r * 0.86, glass, n=28)
        g.torus("Lens lip", m - Vector((0, 0, 0.0090)), (0, 0, 1), r * 0.96, r * 0.08, "Alloy", 32, 6)
    cover = rounded(X(1.060), X(0.740), -0.058, 0.058, 0.35)
    seams(g, belly, [cover, [(X(1.060), 0), (X(0.740), 0)]], 0.0028, dark, step=0.012)
    fasteners(g, belly, [(X(lerp(0.765, 1.035, i / 9)), y) for i in range(10) for y in (0.050, -0.050, 0.009, -0.009)], 0.0020)
    for d in (0.355, 1.140):
        c = P(d, 0, keel(d))
        g.box("Launch shoe", c - Vector((0, 0, 0.005)), (0.052, 0.040, 0.014), "Launcher", 0.004)
        g.tube("Launch pin", c + Vector((0.010, -0.032, -0.010)), c + Vector((0.010, 0.032, -0.010)), 0.0042, "Steel", n=14)
    hatch(g, belly, X(1.300), X(1.180), -0.024, 0.024, seam, "Bolt", (5, 2), 0.12, 0.0020, r=0.0018)
    k.blade(g, X(1.420), 0, keel(1.420) + 0.002, 0.058, 0.040, dark, up=False)
    for d in (0.262, 0.284, 0.700, 1.350):
        fasteners(g, belly, [(X(d), 0)], 0.0042, "MissileBlack", 0.0012, 14)

    # The wing: a flat centre section taped to outer panels that sweep back at the tips.
    rows = panelled(1, 0.95, [(0, 0.470, 0.305, 0.0990, 0.040), (0.360, 0.470, 0.305, 0.1000, 0.039), (0.800, 0.477, 0.286, 0.1050, 0.035), (1.150, 0.490, 0.256, 0.1090, 0.030), (1.350, 0.508, 0.224, 0.1120, 0.025), (1.450, 0.532, 0.190, 0.1135, 0.020), (1.510, 0.565, 0.150, 0.1145, 0.014), (1.540, 0.598, 0.112, 0.1150, 0.009), (1.550, 0.622, 0.085, 0.1150, 0.005)])
    for f in (1, -1):
        w = g.wing(k.smooth_rows(rows, 4), skin, f, "Wing", None, borders=[0.05 * i for i in range(1, 31)])
        w.obj["flat"] = True
        wrap(g, w, 0.342, 0.384, "OrlTape")
        joints(g, w, seam, dark, [(0.450, 0.860, 0.76), (0.880, 1.400, 0.76)], [(0.010, 1.480, 0.26), (0.385, 1.420, 0.56)], [(y, 0.07, 0.74) for y in (0.620, 0.870, 1.130)], [(0.390, 1.430, 0.285, 60), (0.390, 1.400, 0.74, 52)])
        for face in (1, -1):
            on = lambda y, u, gap, w=w, face=face: w.at(y, u, face, gap)
            seams(g, on, [[(0.363, 0.07), (0.363, 0.98)]], 0.0022, dark, 0.0020)
            seams(g, on, [[(y, 0.07), (y, 0.98)] for y in (0.342, 0.384)], 0.0012, seam, 0.0018)
            fasteners(g, on, [(y, u) for y in (0.330, 0.396) for u in (0.12, 0.30, 0.50, 0.70)], 0.0030, "Bolt", sides=12)
        top = lambda y, u, gap, w=w: w.at(y, u, 1, gap)
        c = Vector(top(0.285, 0.22, 0))
        g.box("Panel latch", c + Vector((0, 0, 0.004)), (0.034, 0.012, 0.009), dark, 0.002)
        g.box("Latch lever", c + Vector((0.004, 0, 0.010)), (0.016, 0.007, 0.005), "Launcher", 0.001)
        hatch(g, top, 0.140, 0.240, 0.36, 0.62, seam, "Bolt", (5, 4), 0.12, 0.0018, r=0.0018)
        for y, hinge in ((0.655, 0.76), (1.140, 0.76)):  # servo fairings below, with their rods
            m = Vector(w.at(y + 0.030, 0.52, -1, 0))
            g.ball("Servo fairing", m, (0.044, 0.0115, 0.0110), skin, 24, 12)
            k.linkage(g, w, y, hinge, 0.050, 0.018, -1, dark)
        hatch(g, lambda y, u, gap, w=w: w.at(y, u, -1, gap), 0.640, 0.735, 0.40, 0.64, seam, "Bolt", (4, 3), 0.12, 0.0018, r=0.0018)
        m = Vector(w.at(0.950, 0.40, -1, 0))
        g.tube("Aerial foot", m + Vector((0, 0, 0.002)), m - Vector((0, 0, 0.008)), 0.0075, dark, 0.0050, 16)
        g.tube("Wing aerial", m - Vector((0, 0, 0.007)), m - Vector((0.010, 0, 0.082)), 0.0022, dark, 0.0014, 10)
        wing_text(g, w, "10264", 0.838, 0.50, 0.140, dark, -1, curve=5)
        wicks(g, w, [1.18, 1.28, 1.38], 0.030)
        tip_light(g, w, 1.545, 0.35, 1.0)
        if f > 0:
            m = Vector(w.at(1.020, 0.0, 1, 0))
            g.tube("Pitot arm", m - Vector((0.010, 0, 0)), m + Vector((0.075, 0, 0)), 0.0040, "Alloy", 0.0032, 14)
            g.tube("Pitot tip", m + Vector((0.075, 0, 0)), m + Vector((0.098, 0, 0)), 0.0022, "Steel", n=10)
        else:
            m = Vector(w.at(0.425, 0.0, 1, 0))
            g.torus("Tow ring", m + Vector((0.015, 0, -0.002)), (0, 0, 1), 0.0200, 0.0034, "Alloy", 32, 8)
            g.box("Ring clamp", m + Vector((-0.004, 0, -0.002)), (0.014, 0.030, 0.012), "Steel", 0.002)

    # The tail: a swept fin above a low tailplane.
    fin = g.wing(k.smooth_rows(panelled(1, 0.95, [(0.038, 1.520, 0.370, 0, 0.030), (0.070, 1.570, 0.320, 0, 0.026), (0.110, 1.614, 0.276, 0, 0.023), (0.200, 1.690, 0.200, 0, 0.019), (0.290, 1.758, 0.133, 0, 0.015), (0.328, 1.790, 0.101, 0, 0.011), (0.343, 1.812, 0.076, 0, 0.007), (0.347, 1.830, 0.054, 0, 0.004)]), 4), skin, 1, "Fin", None, True)
    fin.obj["flat"] = True
    joints(g, fin, seam, dark, [(0.075, 0.310, 0.66)], [(0.075, 0.300, 0.30)], [(0.180, 0.04, 0.64)], [(0.085, 0.300, 0.62, 16)])
    for face in (1, -1):
        at = lambda a, b, gap, face=face: fin.at(0.235 + b, (sample(fin.rows, 0.235 + b)[0] - X(1.785) - a) / sample(fin.rows, 0.235 + b)[1], face, gap)
        k.flag(g, at, 0.054, 0.036, ("Ice", "RusBlue", "RusRed"))
    for f in (1, -1):
        w = g.wing(k.smooth_rows(panelled(1, 0.95, [(0.004, 1.708, 0.176, 0.030, 0.022), (0.100, 1.712, 0.172, 0.030, 0.020), (0.280, 1.724, 0.158, 0.030, 0.016), (0.350, 1.738, 0.138, 0.030, 0.013), (0.378, 1.756, 0.110, 0.030, 0.009), (0.388, 1.778, 0.080, 0.030, 0.005)]), 4), skin, f, "Tailplane", None, borders=[0.04 * i for i in range(1, 9)])
        w.obj["flat"] = True
        joints(g, w, seam, dark, [(0.045, 0.345, 0.68)], [(0.030, 0.350, 0.28)], [(0.180, 0.03, 0.66)], [(0.050, 0.340, 0.65, 18)])
        k.linkage(g, w, 0.075, 0.68, 0.040, 0.016, -1, dark)
    m = P(1.893, 0, 0.029)
    g.tube("Tail lamp", m, m - Vector((0.010, 0, 0)), 0.0070, "Frost", 0.0035, 16)
    flush(g)


def molniya(g):
    s, nose = 2.06 / 1.5, 0.51
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    size = lambda *v: tuple(q * s for q in v)
    skin, seam, ply, grain, dark = "MolSkin", "MolSeam", "MolPly", "MolGrain", "Seal"
    tube, low = 0.055, -0.010
    # A moulded cowl, open underneath, sits on a frame of two alloy tubes.
    cowl = Hull(g, "Cowl", drawn(s, nose, [
        (0.000, 0.012, 0.048, 0.028, 0.038, 1, 1), (0.004, 0.026, 0.058, 0.018, 0.037, 1, 1), (0.018, 0.042, 0.073, 0.008, 0.034, 0.96, 0.7), (0.050, 0.059, 0.090, 0.003, 0.030, 0.93, 0.42), (0.110, 0.074, 0.105, -0.003, 0.026, 0.90, 0.36), (0.210, 0.082, 0.114, -0.006, 0.024, 0.88, 0.34), (0.350, 0.082, 0.117, -0.006, 0.024, 0.88, 0.34), (0.500, 0.077, 0.112, -0.006, 0.024, 0.88, 0.34), (0.640, 0.068, 0.102, -0.006, 0.022, 0.90, 0.45),
        (0.780, 0.055, 0.087, -0.005, 0.020, 0.92, 0.5), (0.900, 0.043, 0.073, -0.004, 0.018, 0.94, 0.55), (0.965, 0.036, 0.064, -0.002, 0.018, 0.96, 0.6), (0.978, 0.031, 0.058, 0.002, 0.020, 1, 0.8), (0.982, 0.022, 0.050, 0.010, 0.026, 1, 1)]), "MolCowl", 5, 88)
    shell = cowl.point
    rings = []
    for i in range(33):
        x = lerp(X(0.955), X(0.052), i / 32)
        inner = [shell(x, j * pi / 24, -0.0060) for j in range(25)]
        rings.append(inner + [(x, inner[-1][1], -0.040), (x, inner[0][1], -0.040)])
    n = len(rings[0])
    k.carve(g, cowl.obj, "Cowl inside", [p for r in rings for p in r], [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(len(rings) - 1) for i in range(n)] + [tuple(range(n)), tuple(range(len(rings) * n - n, len(rings) * n))], "MolInside")
    back = cowl.face(1)
    seams(g, shell, [[(X(0.560), i * pi / 32) for i in range(33)]], 0.0030, "MolCowlSeam")
    seams(g, back, [[(X(0.030), 0), (X(0.970), 0)]], 0.0014, "MolCowlSeam")
    for d, high in ((0.300, 0.55), (0.840, 0.55)):  # tape that holds it down
        g.patch("Tape", lambda a, b, d=d: shell(X(d + 0.034 * b), lerp(0.02, pi - 0.02, a), 0.0012), "MolTape", 40, 2)["flat"] = True
    lid = rounded(X(0.505), X(0.375), -0.036 * s, 0.036 * s, 0.25)
    seams(g, back, [lid], 0.0030, "MolCowlSeam", step=0.012)
    fasteners(g, back, [(X(d), y * s) for d in (0.385, 0.440, 0.495) for y in (0.031, -0.031)], 0.0040, sides=12)
    knob(g, back, X(0.395), 0, 0.0085, 0.0070, dark, "Steel")
    for f in (1, -1):
        flank = cowl.flank(f)
        fasteners(g, flank, [(X(d), -0.012 * s) for d in (0.10, 0.20, 0.30, 0.68, 0.78, 0.88)], 0.0052, sides=14)
        stencil(g, flank, "МОЛНИЯ-2", X(0.700), 0.026 * s, 0.170, "Fog", True, 1.0, f > 0, curve=5)
        stencil(g, flank, "047", X(0.165), 0.028 * s, 0.066, "Fog", True, 1.0, f > 0, curve=5)
        for i in range(4):
            k.tile(g, "Cooling slot", flank, [(X(0.245 + 0.016 * i), 0.020 * s), (X(0.238 + 0.016 * i), 0.020 * s), (X(0.238 + 0.016 * i), 0.046 * s), (X(0.245 + 0.016 * i), 0.046 * s)], "MissileBlack", 0.0012, (0, f, 0), 2, 0.02)
    # A camera looks out of the nose.
    g.tube("Camera ring", P(0.012, 0, 0.038), P(-0.004, 0, 0.038), 0.0150 * s, dark, 0.0138 * s, 32)
    g.tube("Camera lens", P(-0.0035, 0, 0.038), P(-0.0060, 0, 0.038), 0.0100 * s, "Launcher", 0.0090 * s, 28)
    g.ball("Camera glass", P(-0.0050, 0, 0.038), size(0.0040, 0.0078, 0.0078), "LensBlue", 24, 12)
    for i in range(4):
        a = (i + 0.5) * pi / 2
        g.tube("Ring screw", P(-0.0036, 0.0118 * cos(a), 0.038 + 0.0118 * sin(a)), P(-0.0052, 0.0118 * cos(a), 0.038 + 0.0118 * sin(a)), 0.0018 * s, "Bolt", n=8)

    # The frame, with everything on it tied or taped by hand.
    def board(name, outline, z, thick, holes=()):
        """A plywood sheet with its grain on both faces."""
        obj = stack(g, name, [(X(d), y * s) for d, y in outline], [((z - thick / 2) * s, 1), ((z + thick / 2) * s, 1)], ply)
        if holes:
            k.drill(g, obj, [[(X(d), y * s) for d, y in h] for h in holes], lambda x, y, t: (x, y, t), (z - thick) * s, (z + thick) * s, grain)
        d0, d1, y0, y1 = (fn(p[i] for p in outline) for i in (0, 1) for fn in (min, max))
        for up in (1, -1):
            flat = lambda x, y, gap: (x, y, (z + up * thick / 2) * s + up * gap)
            lines = []
            for i in range(1, 15):
                y = lerp(y0, y1, i / 15) + 0.0016 * sin(i * 2.4)
                for a, b in ((0.02, 0.20 + 0.10 * sin(i)), (0.36 + 0.08 * sin(i * 1.7), 0.66), (0.72 + 0.05 * sin(i * 3.1), 0.98)):
                    a, b = lerp(d0, d1, a), lerp(d0, d1, b)
                    if not any(min(p[1] for p in h) < y < max(p[1] for p in h) and a < max(p[0] for p in h) and b > min(p[0] for p in h) for h in holes):
                        lines.append([(X(a), y * s), (X(b), y * s)])
            seams(g, flat, lines, 0.0011, grain, 0.0006, 0.2, "Wood grain")
        return obj

    box = lambda d0, d1, y0, y1: [(d0, y0), (d1, y0), (d1, y1), (d0, y1)]
    tie = lambda d, y: g.torus("Cable tie", P(d, y, low), (1, 0, 0), 0.0122 * s, 0.0016 * s, dark, 24, 6)
    for f in (1, -1):
        y = f * tube
        g.tube("Frame tube", P(0.030, y, low), P(1.232, y, low), 0.0112 * s, "Alloy", n=28)
        for d, way in ((0.030, -1), (1.232, 1)):
            g.tube("Tube bore", P(d, y, low), P(d + way * 0.0004, y, low), 0.0092 * s, "MissileBlack", n=24)
        for d in (0.062, 0.205, 0.300, 0.420, 0.540, 0.650, 0.930, 1.055, 1.105, 1.180):
            tie(d, y)
            g.box("Tie lock", P(d, y + f * 0.0125, low - 0.004), size(0.0050, 0.0050, 0.0055), dark, 0.001)
        for d in (0.355, 0.600, 1.150):
            g.tube("Frame tape", P(d, y, low), P(d + 0.026, y, low), 0.0121 * s, "MolTape", n=28)
    main = [(0.285, 0.076), (0.660, 0.076), (0.660, -0.076), (0.285, -0.076)]
    board("Wing board", main, 0.0035, 0.0045, [rounded(a, a + 0.070, -0.026, 0.026, 0.25)[:-1] for a in (0.315, 0.415, 0.515)])
    fasteners(g, lambda x, y, gap: (x, y, 0.00125 * s - gap), [(X(d), y * s) for d in (0.300, 0.400, 0.500, 0.600, 0.645) for y in (0.068, -0.068, 0.034, -0.034)], 0.0050, sides=12)
    for d in (0.070, 0.190):
        board("Cross board", box(d - 0.014, d + 0.014, -0.070, 0.070), 0.0035, 0.0045)
        for y in (0.030, -0.030):
            g.tube("Board screw", P(d, y, 0.0012), P(d, y, -0.0012), 0.0036 * s, "Bolt", n=12)
    g.box("Camera block", P(0.036, 0, 0.034), size(0.040, 0.034, 0.030), "Launcher", 0.004)
    g.box("Video sender", P(0.128, 0, 0.016), size(0.058, 0.044, 0.016), "Launcher", 0.003)
    g.box("Sender shelf", P(0.130, 0, 0.0055), size(0.100, 0.052, 0.003), ply, 0.0005)
    for i in range(7):
        g.box("Sender fin", P(0.128, -0.018 + 0.006 * i, 0.0265), size(0.054, 0.0022, 0.006), "Pewter")
    # Battery in blue shrink-wrap between the tubes, taped round, with its leads.
    pack(g, "Battery", X(0.815), X(0.675), 0.074 * s, -0.019 * s, 0.031 * s, "MolBattery", 0.011, 0.004)
    g.box("Battery shelf", P(0.745, 0, 0.0325), size(0.170, 0.086, 0.004), ply, 0.001)
    for d in (0.700, 0.790):
        pack(g, "Battery tape", X(d + 0.011), X(d - 0.011), 0.0752 * s, -0.0197 * s, 0.0317 * s, "MolTape", 0.0115, 0.0004)
    under = lambda x, y, gap: (x, y, (0.006 - 0.025) * s - gap)
    k.tile(g, "Battery label", under, [(X(0.772), -0.024 * s), (X(0.718), -0.024 * s), (X(0.718), 0.024 * s), (X(0.772), 0.024 * s)], "Fog", 0.0012, (0, 0, -1), 2, 0.05)
    for text, wide, d in (("6S2P", 0.032, 0.734), ("22.2 V", 0.038, 0.757)):
        k.outward(k.letters(g, text, wide * s, lambda a, b, d=d: under(X(d) + b, a, 0.0020), dark, 5), Vector((0, 0, -1)))
    for y, paint in ((0.012, "Red"), (-0.012, "Sole")):
        g.line("Battery lead", k.curve([P(0.678, y, 0.004), P(0.658, y * 1.2, -0.012), P(0.620, y * 1.3, -0.014), P(0.585, y, -0.006), P(0.560, y, 0.010)], 6), 0.0036 * s, paint, 10)
    g.box("Lead plug", P(0.634, 0, -0.0145), size(0.026, 0.040, 0.014), "FlagYellow", 0.003)
    for i, paint in enumerate(("Red", "Sole", "MolTape")):  # servo leads twist back along a tube
        g.line("Tail lead", [P(lerp(0.665, 1.070, j / 40), -tube + 0.0142 * cos(j * 0.62 + i * 0.5), low + 0.0142 * sin(j * 0.62 + i * 0.5)) for j in range(41)], 0.0015 * s, paint, 6)

    # Foam wings in a white moulded skin, with plywood ailerons and a motor under each.
    rows = panelled(s, nose, [(0.058, 0.330, 0.286, 0.0195, 0.0260), (0.100, 0.330, 0.286, 0.0195, 0.0260), (0.560, 0.330, 0.286, 0.0195, 0.0260), (0.680, 0.331, 0.284, 0.0200, 0.0250), (0.722, 0.336, 0.275, 0.0212, 0.0205), (0.742, 0.345, 0.258, 0.0228, 0.0130), (0.750, 0.356, 0.238, 0.0240, 0.0060)])
    for f in (1, -1):
        w = g.wing(k.smooth_rows(rows, 4), skin, f, "Foam wing", None, borders=[0.05 * s * i for i in range(2, 15)])
        w.obj["flat"] = True
        top, bottom = (lambda y, u, gap, w=w, face=face: w.at(y * s, u, face, gap) for face in (1, -1))
        seams(g, top, [[(0.085, 0.30), (0.725, 0.30)], [(0.085, 0.33), (0.725, 0.33)]], 0.0020, seam)
        seams(g, top, [[(y, 0.03), (y, 0.97)] for y in (0.330, 0.560)], 0.0014, seam)
        for y, wide in ((0.090, 0.030), (0.690, 0.018)):
            wrap(g, w, y * s, (y + wide) * s, "MolTape")
        for u in (0.31, 0.64):  # two wooden battens stiffen the underside
            w.stripe(0.070 * s, 0.735 * s, u, u + 0.030, "MolBatten", -1, 0.0018, "Batten")
            seams(g, bottom, [[(0.070, u + d), (0.735, u + d)] for d in (0, 0.030)], 0.0010, grain, 0.0022)
        for y in (0.200, 0.460):
            w.stripe(y * s, (y + 0.018) * s, 0.02, 0.97, "MolTape", -1, 0.0024, "Tape")
        wing_text(g, w, "047", 0.560 * s, 0.17, 0.110, dark, -1, 0.0030, 5)
        # The aileron, its servo sunk in the foam and the rod between them.
        edge = w.at(0.500 * s, 0.985, 1, 0)
        g.box("Aileron", (edge[0] - 0.021 * s, f * 0.500 * s, 0.0205 * s), size(0.050, 0.330, 0.0050), ply, 0.0015)
        for i in range(5):
            for face in (1, -1):
                g.box("Wood grain", (edge[0] - (0.006 + 0.008 * i) * s, f * (0.500 + 0.012 * sin(i * 2)) * s, (0.0205 + face * 0.00255) * s), size(0.0009, 0.300 - 0.03 * (i % 3), 0.0002), grain)
        for y in (0.350, 0.450, 0.550, 0.650):
            g.box("Hinge tape", (edge[0] + 0.002 * s, f * y * s, 0.0236 * s), size(0.030, 0.026, 0.0008), "MolTape")
        c = Vector(top(0.420, 0.50, 0))
        g.box("Servo", c + Vector((0, 0, -0.002)), size(0.027, 0.032, 0.0110), "MissileBlack", 0.002)
        g.box("Servo label", c + Vector((0, 0, 0.0056 * s)), size(0.016, 0.018, 0.0008), "Launcher")
        g.tube("Servo wheel", c + Vector((-0.006 * s, f * 0.008 * s, 0.005 * s)), c + Vector((-0.006 * s, f * 0.008 * s, 0.0092 * s)), 0.0042 * s, "Ice", n=16)
        g.box("Servo arm", c + Vector((-0.006 * s, f * 0.014 * s, 0.0100 * s)), size(0.0050, 0.020, 0.0018), "Ice", 0.0006)
        horn = Vector((edge[0] - 0.012 * s, f * 0.442 * s, 0.0225 * s))
        with k.placed(g, Matrix.Translation(horn)):
            plate(g, "Aileron horn", [(0.012, 0), (0.004, 0.022), (-0.004, 0.022), (-0.010, 0)], 0.0030, dark, 0.1)
        end = horn + Vector((0, 0, 0.018))
        g.tube("Aileron rod", c + Vector((-0.006 * s, f * 0.022 * s, 0.0105 * s)), end, 0.0012 * s, "Steel", n=8)
        g.ball("Rod end", end, (0.0040,) * 3, "Steel", 10, 6)
        g.line("Servo lead", k.curve([c + Vector((0.012 * s, 0, 0.003 * s)), Vector(top(0.360, 0.44, 0.0030)), Vector(top(0.250, 0.47, 0.0030)), Vector(top(0.140, 0.45, 0.0030)), Vector(top(0.082, 0.47, 0.0030))], 6), 0.0014 * s, "Sole", 6)
        # A printed bracket grips the leading edge and carries the motor.
        y, z = f * 0.300, 0.0040
        k.prism(g, "Motor bracket", [(y * s + a * s, b * s) for a, b in ((-0.017, -0.014), (0.017, -0.014), (0.020, 0.010), (-0.020, 0.010))], X(0.290), X(0.440), "Launcher", r=0.006)
        g.box("Bracket lip", P(0.336, y, 0.0215), size(0.036, 0.034, 0.030), "Launcher", 0.006)
        for d, q in ((0.360, 0.011), (0.360, -0.011), (0.420, 0.011), (0.420, -0.011)):
            g.tube("Bracket screw", P(d, y + q, -0.0135), P(d, y + q, -0.0160), 0.0030 * s, "Bolt", n=10)
        g.box("Speed controller", P(0.478, y, 0.0045), size(0.052, 0.028, 0.0100), "MissileBlack", 0.003)
        g.box("Controller label", P(0.478, y, -0.0008), size(0.030, 0.018, 0.0008), "Fog")
        for i, paint in enumerate(("Red", "Sole", "MolTape")):
            q = 0.007 * (i - 1)
            g.line("Motor lead", k.curve([P(0.452, y + q, 0.003), P(0.430, y + q, -0.0175), P(0.340, y + q, -0.0175), P(0.296, y + q * 0.8, -0.0110)], 6), 0.0019 * s, paint, 8)
        for q, paint in ((0.004, "Red"), (-0.004, "Sole")):
            g.line("Supply lead", k.curve([P(0.504, y + q, 0.0045), P(0.520, y - f * 0.030 + q, 0.0045), P(0.525, f * 0.180, 0.0045 + q * 0.3), P(0.515, f * 0.095, 0.0030), P(0.505, f * 0.040, -0.0040)], 7), 0.0022 * s, paint, 8)
        for q in (0.240, 0.170):
            g.box("Lead tape", P(0.524, f * q, 0.0040), size(0.032, 0.012, 0.0105), "MolTape", 0.003)
        at = lambda *profile: [(X(d), r * s) for d, r in profile]
        hub = (0, y * s, z * s)
        turned(g, "Motor plate", at((0.290, 0.0160), (0.286, 0.0160)), "Steel", 32, hub)
        turned(g, "Motor stator", at((0.286, 0.0118), (0.278, 0.0118)), "CopperPipe", 24, hub)
        turned(g, "Motor bell", at((0.2805, 0.0165), (0.2800, 0.0175), (0.2600, 0.0175), (0.2550, 0.0140), (0.2520, 0.0060)), "MissileBlack", 40, hub)
        turned(g, "Bell band", at((0.2795, 0.0178), (0.2775, 0.0178)), "Alloy", 40, hub)
        for i in range(9):
            a = i * 2 * pi / 9
            g.box("Bell vent", (X(0.2572), (y + 0.0148 * cos(a)) * s, (z + 0.0148 * sin(a)) * s), size(0.0050, 0.0042, 0.0042), "Pewter", rotation=Matrix.Rotation(a, 4, "X"))
        turned(g, "Motor shaft", at((0.254, 0.0030), (0.222, 0.0030)), "Steel", 14, hub)
        k.propeller(g, (X(0.2400), y * s, z * s), 0.127 * s, 0.024 * s, 2, f, "Weave", "Launcher", "X", 0.75 + 0.5 * f, 0.75, "Pewter", 1, bolts=0)
        turned(g, "Propeller nut", at((0.2300, 0.0050), (0.2220, 0.0046)), "RedTag", 6, hub)

    # The tail: a foam panel on a plywood plate, plywood elevators, and a fin with its rudder.
    board("Tail board", [(1.030, 0.066), (1.200, 0.066), (1.200, -0.066), (1.030, -0.066)], 0.0032, 0.0042, [rounded(1.065, 1.165, -0.024, 0.024, 0.3)[:-1]])
    for f in (1, -1):
        w = g.wing(k.smooth_rows(panelled(s, nose, [(0.0, 1.030, 0.172, 0.0120, 0.0130), (0.200, 1.030, 0.172, 0.0120, 0.0130), (0.226, 1.034, 0.164, 0.0125, 0.0100), (0.235, 1.041, 0.150, 0.0130, 0.0050)]), 3), skin, f, "Tailplane", None, borders=[0.04 * s * i for i in range(1, 5)])
        w.obj["flat"] = True
        wrap(g, w, 0.180 * s, 0.198 * s, "MolTape")
        for face in (1, -1):
            on = lambda y, u, gap, w=w, face=face: w.at(y * s, u, face, gap)
            seams(g, on, [[(0.030, 0.30), (0.222, 0.30)], [(0.120, 0.03), (0.120, 0.97)]], 0.0016, seam)
        g.box("Elevator", P(1.222, f * 0.128, 0.0125), size(0.046, 0.200, 0.0045), ply, 0.0015)
        for i in range(5):
            for face in (1, -1):
                g.box("Wood grain", P(1.206 + 0.008 * i, f * (0.128 + 0.008 * sin(i * 2)), 0.0125 + face * 0.0023), size(0.0009, 0.178 - 0.02 * (i % 3), 0.0002), grain)
        for y in (0.050, 0.130, 0.205):
            g.box("Hinge tape", P(1.200, f * y, 0.0156), size(0.026, 0.022, 0.0008), "MolTape")
    fin = g.wing(panelled(s, nose, [(0.012, 0.985, 0.232, 0, 0.0070), (0.050, 1.022, 0.195, 0, 0.0070), (0.110, 1.080, 0.137, 0, 0.0070), (0.160, 1.122, 0.095, 0, 0.0065), (0.170, 1.134, 0.078, 0, 0.0045)]), "MolCowl", 1, "Fin", None, True)
    fin.obj["flat"] = True
    joints(g, fin, "MolCowlSeam", "MissileBlack", [(0.020 * s, 0.166 * s, 0.70)], [], [], [], width=0.0020)
    for face in (1, -1):
        for z in (0.045, 0.085, 0.125):
            c = Vector(fin.at(z * s, 0.70, face, 0.0004))
            g.box("Rudder hinge", c, size(0.022, 0.0010, 0.010), "MolTape")
        at = lambda a, b, gap, face=face: fin.at(0.062 * s + b, (sample(fin.rows, 0.062 * s + b)[0] - X(1.105) - a) / sample(fin.rows, 0.062 * s + b)[1], face, gap)
        k.flag(g, at, 0.054, 0.034, ("Ice", "RusBlue", "RusRed"))
    for f, d, paint in ((1, 1.085, dark), (-1, 1.100, dark)):  # elevator and rudder servos, with their rods
        c = P(d, f * 0.030, 0.0235)
        g.box("Tail servo", c, size(0.026, 0.013, 0.020), "MissileBlack", 0.002)
        g.tube("Servo wheel", c + Vector((-0.004 * s, 0, 0.010 * s)), c + Vector((-0.004 * s, 0, 0.0135 * s)), 0.0040 * s, "Ice", n=14)
        end = P(1.212, f * 0.040, 0.030) if f > 0 else P(1.176, -0.006, 0.034)
        g.tube("Tail rod", c + Vector((-0.004 * s, f * 0.008 * s, 0.0130 * s)), end, 0.0012 * s, "Steel", n=8)
        g.box("Tail horn", end - Vector((0, 0, 0.008 * s)) if f > 0 else end + Vector((0, 0.003 * s, 0)), size(0.008, 0.002, 0.018) if f > 0 else size(0.010, 0.014, 0.003), dark, 0.0006)
    g.box("Receiver", P(0.985, 0, 0.0010), size(0.040, 0.026, 0.011), "MissileBlack", 0.002)
    g.box("Receiver shelf", P(0.985, 0, -0.0062), size(0.052, 0.120, 0.003), ply, 0.0005)
    for f in (1, -1):
        a, b = P(0.880, f * 0.034, 0.060), P(0.925, f * 0.072, 0.150)
        g.tube("Aerial tube", a, b, 0.0021 * s, "Ice", 0.0018 * s, 10)
        g.tube("Aerial tip", b, b + (b - a) * 0.16, 0.0011 * s, dark, n=8)
    c = P(0.655, 0, back(X(0.655), 0, 0)[2] / s)
    g.tube("Mast foot", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.010 * s)), 0.0085 * s, dark, 0.0050 * s, 20)
    g.tube("Video mast", c + Vector((0, 0, 0.009 * s)), c + Vector((-0.012 * s, 0, 0.074 * s)), 0.0022 * s, dark, n=10)
    g.tube("Video aerial", c + Vector((-0.012 * s, 0, 0.072 * s)), c + Vector((-0.015 * s, 0, 0.090 * s)), 0.0085 * s, "MissileBlack", 0.0080 * s, 24)
    flush(g)


def fpv(g):
    """A seven-inch frame, built in millimetres: two plates that grip four arms, electronics between them, a battery on top."""
    scale = 1.09 / 404.8
    mirror = lambda half: half + [(x, -y) for x, y in reversed(half)]
    ring = lambda x, y, r, n=16: [(x + r * cos(i * 2 * pi / n), y + r * sin(i * 2 * pi / n)) for i in range(n)]
    hole = lambda *box: rounded(*box)[:-1]
    screw = lambda x, y, z, up, r=2.8: (g.tube("Screw head", (x, y, z), (x, y, z + up * 1.7), r, "Bolt", r * 0.86, 14), g.tube("Screw socket", (x, y, z + up * 1.7), (x, y, z + up * 1.8), r * 0.45, "MissileBlack", n=6))

    def carbon(name, outline, holes, low, high):
        obj = stack(g, name, outline, [(low, 1), (high, 1)], "Carbon")
        k.drill(g, obj, holes, lambda u, v, t: (u, v, t), low - 1, high + 1, "MissileBlack")
        for up, z in ((1, high), (-1, low)):
            k.twill(g, lambda u, v, gap: (u, v, z + up * gap), outline, holes, 5.2, "FpvThread")

    arms = [(sx, sy, atan2(sy * 113.5, sx * 94)) for sx in (1, -1) for sy in (1, -1)]
    span = Vector((94, 113.5)).length
    posts = [(x, sy * y) for x, y in ((86, 13), (31, 15.5), (-31, 15.5), (-90, 13)) for sy in (1, -1)]
    with k.placed(g, Matrix.Scale(scale, 4)):
        carbon("Bottom plate", mirror([(106, 6), (112, 7), (118, 12), (116, 18), (106, 20), (97, 17), (60, 17), (50, 20), (36, 23.5), (20, 25.5), (-20, 25.5), (-36, 23.5), (-50, 20), (-60, 17), (-88, 17), (-98, 20), (-108, 20), (-116, 15), (-112, 7), (-106, 6)]), [hole(56, 80, -9, 9, 0.4), ring(94, 0, 6), hole(-80, -56, -9, 9, 0.4), ring(-94, 0, 6), hole(-11, 11, -8, 8, 0.4)], -4.5, -2)
        carbon("Middle plate", mirror([(44, 6), (40, 17), (30, 21.5), (-30, 21.5), (-40, 17), (-44, 6)]), [ring(sx * 15.25, sy * 15.25, 2.2) for sx in (1, -1) for sy in (1, -1)], 3, 5.5)
        carbon("Top plate", mirror([(97, 10), (100, 14), (94, 18), (72, 16.5), (50, 16.5), (39, 19.5), (23, 19.5), (12, 16.5), (-12, 16.5), (-23, 19.5), (-39, 19.5), (-50, 16.5), (-76, 16.5), (-92, 18.5), (-102, 16), (-104, 9)]), [hole(x - 7.5, x + 7.5, -10, 10, 0.3) for x in (75, 53, 31, 9, -13, -35, -57, -79)], 33, 35.5)
        for x, y in posts:
            g.tube("Standoff", (x, y, -2 if abs(x) > 50 else 5.5), (x, y, 33), 2.9, "FpvRed", n=18)
            for z in (8, 28):
                g.torus("Standoff groove", (x, y, z), (0, 0, 1), 2.9, 0.35, "MissileBlack", 18, 5)
            screw(x, y, 35.5, 1)
            screw(x, y, -4.5, -1)

        # Arms, with the motor's three leads taped along the top.
        for sx, sy, a in arms:
            with k.placed(g, Matrix.Rotation(a, 4, "Z")):
                tip = [(157, -4), (157, 4), (163.5, 0)]
                carbon("Arm", mirror([(10, 9), (40, 7.6), (118, 6.8), *((span + 17 * cos(q), 17 * sin(q)) for q in (2.55 - 0.21 * i for i in range(10))), (168, 4)]), [ring(span, 0, 4.6), tip, *(ring(span + 9.5 * cos(q), 9.5 * sin(q), 1.7, 10) for q in (pi / 4, 3 * pi / 4, 5 * pi / 4, 7 * pi / 4))], -2, 3)
                for q in (pi / 4, 3 * pi / 4, 5 * pi / 4, 7 * pi / 4):
                    screw(span + 9.5 * cos(q), 9.5 * sin(q), -2, -1, 2.6)
                for x in (24, 36):
                    screw(x, 0, -4.5 if x < 30 else -2, -1)
                for i, y in enumerate((-3.4, 0, 3.4)):
                    g.line("Motor lead", k.curve([(134, y * 0.8, 6.0), (124, y, 4.7), (90, y, 4.6), (48, y, 4.6), (30, y * 1.2, 7.4), (24, y * 1.4, 9.5)], 5), 1.45, "Sole", 8)
                g.box("Lead sleeve", (78, 0, 4.0), (34, 12.5, 5.4), "Seal", 2.2)
                for i in range(8):
                    g.box("Sleeve rib", (64 + 4 * i, 0, 4.0), (1.0, 12.9, 5.8), "Launcher", 2.2)
                for x in (54, 112):
                    g.box("Arm tape", (x, 0, 1.4), (11, 15.6, 9.4), "FpvRed", 2.0)
                g.tube("Arm foot", (span, 0, -2), (span, 0, -5.4), 3.6, "Rubber", 3.0, 18)
                with k.placed(g, Matrix.Translation((span, 0, 3))):  # the motor
                    g.tube("Motor base", (0, 0, 0), (0, 0, 2.6), 14.2, "Launcher", 13.4, 36)
                    g.tube("Motor core", (0, 0, 2.6), (0, 0, 10), 8.0, "Pewter", n=24)
                    for i in range(12):
                        q = i * pi / 6
                        g.box("Motor winding", (11.2 * cos(q), 11.2 * sin(q), 6.2), (6.0, 3.9, 5.0), "CopperPipe", 1.2, Matrix.Rotation(q, 4, "Z"))
                    g.tube("Flux ring", (0, 0, 8.6), (0, 0, 18.6), 16.4, "Bolt", n=48)
                    g.tube("Motor bell", (0, 0, 18.6), (0, 0, 21.6), 16.9, "FpvRed", 16.6, 48)
                    g.tube("Bell shoulder", (0, 0, 21.6), (0, 0, 24.6), 16.6, "FpvRed", 12.0, 48)
                    g.torus("Bell lip", (0, 0, 8.8), (0, 0, 1), 16.2, 0.5, "FpvRed", 48, 6)
                    for i in range(8):
                        q = i * pi / 4
                        g.box("Bell window", (14.4 * cos(q), 14.4 * sin(q), 22.9), (4.8, 6.0, 1.0), "MissileBlack", 0.3, Matrix.Rotation(q, 4, "Z") @ Matrix.Rotation(0.58, 4, "Y"))
                        g.box("Magnet mark", (16.42 * cos(q + 0.4), 16.42 * sin(q + 0.4), 13.6), (0.3, 1.0, 9.0), "Launcher", 0, Matrix.Rotation(q + 0.4, 4, "Z"))
                    g.tube("Bell cap", (0, 0, 24.6), (0, 0, 26.0), 7.0, "Bolt", 6.4, 28)
                    g.tube("Motor shaft", (0, 0, 26.0), (0, 0, 42), 2.5, "Steel", n=16)
                    g.tube("Lock nut", (0, 0, 36.6), (0, 0, 41.0), 4.6, "FpvRed", n=6)
                    g.tube("Nut collar", (0, 0, 35.6), (0, 0, 36.6), 5.4, "FpvRed", n=24)

        # The electronics: a speed controller under a flight board, on rubber posts.
        for sx in (1, -1):
            for sy in (1, -1):
                x, y = sx * 15.25, sy * 15.25
                g.tube("Stack post", (x, y, 5.5), (x, y, 25.5), 1.5, "Steel", n=10)
                for z in (6.6, 13.6):
                    g.tube("Rubber grommet", (x, y, z), (x, y, z + 3.4), 3.0, "FpvRed", 2.7, 16)
                g.tube("Post nut", (x, y, 19.6), (x, y, 22.6), 2.8, "Bolt", n=6)
        g.box("Speed controller", (0, 0, 11.6), (43, 41, 1.6), "FpvBoard", 0.4)
        g.box("Flight board", (0, 0, 18.4), (37, 37, 1.6), "FpvBoard", 0.4)
        for i in range(4):
            for f in (1, -1):
                g.box("Power chip", (-13.5 + 9 * i, f * 17.4, 12.9), (5.6, 4.8, 1.2), "MissileBlack", 0.2)
                g.box("Solder pad", (-13.5 + 9 * i, f * 20.0, 12.5), (4.2, 1.6, 0.5), "Alloy")
        for x, y, w, h, t, paint in ((3, 2, 9, 9, 1.4, "MissileBlack"), (-8, -6, 4.5, 4.5, 1.2, "MissileBlack"), (-7, 7, 5, 3.4, 1.0, "Launcher"), (10, -9, 4, 3, 1.0, "MissileBlack"), (0, 17, 8.5, 5.5, 3.0, "Alloy"), (0, -16, 12, 4, 3.4, "Ice"), (17, 0, 4, 12, 3.4, "Ice"), (-17, 0, 4, 10, 3.4, "Ice")):
            g.box("Board part", (x, y, 19.2 + t / 2), (w, h, t), paint, 0.2)
        for i, paint in enumerate(("Red", "Sole", "FlagYellow", "Fog")):
            y = -3.6 + 2.4 * i
            g.line("Camera lead", k.curve([(18, y, 20.8), (34, y * 1.2, 22), (60, y * 0.8, 17), (86, y * 0.5, 15), (98, y * 0.4, 15)], 6), 0.75, paint, 6)
            g.line("Sender lead", k.curve([(-18, y, 20.8), (-30, y * 1.2, 23), (-44, y * 0.8, 19), (-52, y * 0.7, 15)], 6), 0.75, paint, 6)
        g.tube("Capacitor", (-29, -11, 13), (-29, 11, 13), 5.0, "LensBlue", n=24)
        g.tube("Capacitor end", (-29, 11, 13), (-29, 11.4, 13), 4.3, "Alloy", n=20)
        g.tube("Capacitor sleeve", (-29, -10.4, 13), (-29, -7.4, 13), 5.1, "Fog", n=24)
        g.box("Video sender", (-68, 0, 9.5), (31, 25, 10), "Launcher", 1.0)
        for i in range(8):
            g.box("Sender fin", (-68, -10.5 + 3 * i, 16.2), (29, 1.0, 4.2), "Pewter")

        # The camera tilts between two carbon cheeks.
        for f in (1, -1):
            with k.placed(g, Matrix.Translation((0, f * 13.2, 0))):
                plate(g, "Camera cheek", [(94, -2), (114, -2), (119, 8), (117, 24), (108, 33), (94, 33)], 2.4, "Carbon", 0.02)
            for x, z in ((102, 4), (109, 16), (101, 28)):
                g.tube("Cheek screw", (x, f * 14.4, z), (x, f * 16.0, z), 2.5, "Bolt", 2.1, 14)
        with k.placed(g, Matrix.Translation((108, 0, 16)) @ Matrix.Rotation(-0.42, 4, "Y")):
            g.box("Camera", (0, 0, 0), (17, 19.4, 19.4), "FpvRed", 1.6)
            g.box("Camera back", (-9.4, 0, 0), (3, 17, 17), "MissileBlack", 0.6)
            turned(g, "Lens barrel", [(8.4, 8.6), (12.0, 8.6), (12.4, 7.6), (19.0, 7.4), (19.6, 6.8), (19.2, 5.9), (17.4, 5.0), (17.2, 0.1)], "MissileBlack", 36)
            g.ball("Lens glass", (17.2, 0, 0), (2.0, 5.2, 5.2), "LensBlue", 24, 12)
            for z in (14.0, 15.6, 17.2):
                g.torus("Focus ring", (z, 0, 0), (1, 0, 0), 7.5, 0.35, "Launcher", 36, 5)
            for sy in (1, -1):
                for sz in (1, -1):
                    g.tube("Camera screw", (8.4, sy * 7.6, sz * 7.6), (9.0, sy * 7.6, sz * 7.6), 1.2, "Bolt", n=8)

        # A six-cell battery strapped to the top plate, its leads looped back to the plug.
        g.box("Battery pad", (-3, 0, 36.6), (118, 34, 2.2), "Rubber", 0.4)
        pack(g, "Battery", -72, 66, 44, 37.9, 80.9, "FpvPack", 5.5, 2.0)
        pack(g, "Battery wrap", -53, 47, 44.5, 37.65, 81.15, "FpvWrap", 5.5, 0.2)
        for f in (1, -1):
            wall = lambda a, b, gap, f=f: (-3 - f * a, f * (22.25 + gap), 59.4 + b)
            k.tile(g, "Battery label", wall, [(-20, -11), (20, -11), (20, 11), (-20, 11)], "Fog", 0.25, (0, f, 0), 2, 60)
            for text, wide, up in (("6S 3300", 33, 3.4), ("22.2 V  120C", 33, -5.4)):
                k.outward(k.letters(g, text, wide, lambda a, b, up=up, wall=wall: wall(a, b + up, 0.5), "MissileBlack", 5), Vector((0, f, 0)))
        roof = lambda a, b, gap: (-3 - b, a, 81.15 + gap)
        k.tile(g, "Battery label", roof, [(-15, -13), (15, -13), (15, 13), (-15, 13)], "Fog", 0.25, (0, 0, 1), 2, 60)
        k.outward(k.letters(g, "6S1P", 22, lambda a, b: roof(a, b + 5, 0.5), "MissileBlack", 5), Vector((0, 0, 1)))
        for i in range(4):
            k.tile(g, "Label line", roof, [(-11, -3.4 - 2.6 * i), (11 - 3 * (i % 2), -3.4 - 2.6 * i), (11 - 3 * (i % 2), -2.4 - 2.6 * i), (-11, -2.4 - 2.6 * i)], "Launcher", 0.5, (0, 0, 1), 1, 60)
        for x in (39, -44):
            pack(g, "Battery strap", x - 9.5, x + 9.5, 46, 33.2, 81.6, "FpvStrap", 5.5, 0.3)
            for f in (1, -1):
                pack(g, "Strap edge", x + f * 8.0, x + f * 8.9, 46.3, 33.05, 81.75, "MissileBlack", 5.5, 0.1)
            g.box("Strap buckle", (x, 13.5, 82.4), (22, 9, 2.6), "MissileBlack", 1.0)
            g.box("Strap end", (x, 1.0, 82.0), (18, 18, 1.4), "FpvStrap", 0.5)
        for y, paint in ((4.6, "Red"), (-4.6, "Sole")):
            g.line("Battery lead", k.curve([(-70, y, 70), (-80, y * 1.1, 73), (-95, y * 1.2, 70), (-106, y * 1.1, 59), (-107, y, 49), (-101, y, 43), (-95, y, 42.2)], 7), 2.4, paint, 12)
            g.line("Pigtail", k.curve([(-76, y, 42.2), (-72.5, y, 40), (-73, y * 0.9, 34), (-62, y * 0.9, 26), (-40, y, 20), (-22, y, 13)], 6), 2.0, paint, 10)
        g.box("Plug", (-90.5, 0, 42.4), (12, 16.4, 8.6), "FlagYellow", 1.2)
        g.box("Plug socket", (-80.5, 0, 42.4), (8.6, 15.4, 7.8), "FlagYellow", 1.0)
        g.box("Plug joint", (-84.6, 0, 42.4), (0.8, 15.0, 7.4), "MissileBlack")
        g.box("Balance plug", (-62, -14, 82.6), (9, 17, 4.4), "Ice", 0.6)
        for i in range(7):
            y = -20.0 + 2.0 * i
            g.line("Balance lead", k.curve([(-66, y, 82.6), (-73, y, 81.5), (-77.5, y * 0.94, 76), (-71.5, y * 0.9, 69)], 5), 0.65, ("Sole", "FlagYellow", "Fog", "LensBlue", "RusRed", "FlagYellow", "Red")[i], 6)

        # Aerials: the video mast leans back in a printed mount, the receiver's two stand in a V.
        g.box("Aerial mount", (-101, 0, 14), (12, 22, 24), "FpvRed", 2.5)
        base, way = Vector((-106, 0, 16)), Vector((-0.66, 0, 0.75)).normalized()
        g.tube("Aerial socket", base, base + way * 11, 4.2, "Gold", n=6)
        g.tube("Socket nut", base + way * 11, base + way * 17, 3.6, "Gold", 3.2, 16)
        g.tube("Video mast", base + way * 17, base + way * 66, 2.1, "MissileBlack", n=14)
        g.tube("Video aerial", base + way * 64, base + way * 67, 3.6, "MissileBlack", 8.2, 28)
        g.tube("Video aerial", base + way * 67, base + way * 82, 8.2, "MissileBlack", 7.6, 28)
        g.tube("Aerial cap", base + way * 82, base + way * 85, 7.6, "FpvRed", 4.0, 28)
        g.box("Receiver", (-46, 0, 29.4), (19, 13, 3.6), "MissileBlack", 0.6)
        for f in (1, -1):
            a, b = Vector((-94, f * 15, 36)), Vector((-118, f * 46, 84))
            g.box("Aerial clip", (-95, f * 15, 34), (8, 6.5, 7), "FpvRed", 1.2)
            g.tube("Receiver aerial", a, b, 1.5, "Ice", 1.4, 10)
            g.tube("Aerial wire", b, b.lerp(a, -0.14), 0.7, "MissileBlack", n=8)
    for i, (sx, sy, a) in enumerate(arms):
        k.propeller(g, Vector((sx * 94, sy * 113.5, 3 + 31.4)) * scale, 88.9 * scale, 19 * scale, 3, sx * sy, "Carbon", "Trim", "Z", 0.35 + 0.8 * i, 0.85, "Launcher", 1, bolts=0)
    k.quiet(g)


EXHIBITS = {
    "lancet": ("ZALA-Lancet", lancet), "orlan10": ("Orlan-10", orlan10), "molniya": ("Molniya", molniya), "fpv": ("FPV-Quad", fpv),
}
