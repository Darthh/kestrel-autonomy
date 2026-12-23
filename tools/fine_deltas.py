"""Detailed builders for the Shahed-136, Shahed-238 and Gerbera, undersides included. Measured in metres from published sizes
and photographs, then scaled to hangar units. Exterior art only: they carry nothing."""

from math import cos, pi, sin

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import DOWN, Hull, drawn, fasteners, hatch, louvres, outward, panelled, round_seams, rounded, seams, stencil, tip_light, turned
from fleet_geometry import lerp, sample

PALETTE = {
    "ShhCream": "dcd8c5", "ShhPanel": "cdc8b3", "ShhSeam": "928d78", "ShhDark": "2d2d2b", "ShhBlade": "e4dfcf", "ShhStack": "e9e7da", "ShhFuel": "d9d23c",
    "ShhBlack": "2d2f33", "ShhBlackPanel": "383b40", "ShhBlackSeam": "565a60", "ShhBrass": "b3954f", "ShhSealant": "d3d1c6", "ShhSeeker": "8e1f28",
    "GerFoam": "e6e5df", "GerSeam": "aeada6", "GerTape": "8e9498", "GerBlack": "26282c", "GerPly": "b88f5e", "GerPencil": "4b5663",
}
UP, LOW = Vector((0, 0, 1)), Vector((0, 0, -1))


def half(g, s, nose, rows, paint, f, steps=3):
    """One half of a delta from (span, distance behind the nose, chord, height, thickness) rows, and its two faces as
    surfaces of (span, distance behind the nose), in metres. One step keeps every edge between rows straight."""
    rows = k.smooth_rows(panelled(s, nose, rows), steps)
    w = g.wing(rows, paint, f, "Delta wing", None, borders=[lerp(rows[0][0], rows[-1][0], i / 34) for i in range(1, 34)])
    w.obj["flat"] = True  # its shadow would smear over the body

    def face(side):
        def at(y, d, gap):
            front, chord = sample(w.rows, y * s)[:2]
            return w.at(y * s, (front - (nose - d) * s) / chord, side, gap)
        return at
    return w, face(1), face(-1)


def panel(g, on, outline, seam, r=0.0017):
    """An access panel of any outline, with a screw inside each corner and halfway along each side."""
    seams(g, on, [[*outline, outline[0]]], 0.0022, seam)
    c = [sum(p[i] for p in outline) / len(outline) for i in (0, 1)]
    spots = [q for a, b in zip(outline, outline[1:] + outline[:1]) for q in (a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))]
    fasteners(g, on, [(lerp(u, c[0], 0.09), lerp(v, c[1], 0.09)) for u, v in spots], r)


def elevons(g, on, spans, hinge, back, paint):
    """The joints round moving surfaces on a wing's trailing edge."""
    seams(g, on, [[(a, back(a)), (a, hinge(a)), (b, hinge(b)), (b, back(b))] for a, b in spans], 0.0040, paint, 0.0012, 0.05, "Elevon hinge")
    fasteners(g, on, [(lerp(a, b, (i + 0.5) / 9), hinge(lerp(a, b, (i + 0.5) / 9)) - 0.020) for a, b in spans for i in range(9)], 0.0015)


def words(g, on, text, y, d, wide, s, f, side, paint):
    """Lettering on a wing that reads with the nose up."""
    way = -f * side
    outward(k.letters(g, text, wide * s, lambda a, b: on(y + way * a / s, d - b / s, 0.0022), paint, 3), UP * side)


def flat_four(g, centre, s):
    """The Shahed's four-cylinder engine: two finned pairs, a toothed flywheel, intake stacks, starter and exhausts."""
    metal, dark = "Alloy", "ShhDark"
    with k.placed(g, Matrix.Translation(centre) @ Matrix.Scale(s, 4)):
        g.box("Crankcase", (0.045, 0, 0), (0.215, 0.116, 0.116), "Titanium", 0.012)
        for x in (-0.010, 0.045, 0.100):
            g.box("Case rib", (x, 0, 0), (0.006, 0.126, 0.126), "Pewter", 0.004)
        for x in (0.095, -0.012):
            for y in (1, -1):
                g.tube("Cylinder", (x, y * 0.050, 0), (x, y * 0.190, 0), 0.036, "Pewter", n=24)
                for i in range(9):
                    g.box("Cooling fin", (x, y * (0.084 + 0.0112 * i), 0), (0.094, 0.0042, 0.112 - 0.0012 * i), metal, 0.0018)
                g.box("Cylinder head", (x, y * 0.189, 0), (0.086, 0.016, 0.098), dark, 0.006)
                for i in range(7):
                    g.box("Head fin", (x, y * 0.199, -0.039 + 0.013 * i), (0.082, 0.014, 0.0044), metal)
                g.tube("Spark plug", (x, y * 0.198, 0), (x, y * 0.226, 0), 0.0115, "Ice", n=16)
                g.tube("Plug cap", (x, y * 0.224, 0), (x - 0.006, y * 0.238, -0.012), 0.0095, metal, 0.007, 14)
                g.line("Plug lead", k.curve([(x - 0.006, y * 0.236, -0.012), (x - 0.02, y * 0.225, -0.062), (x, y * 0.14, -0.078), (0.04, y * 0.05, -0.066)], 5), 0.0035, dark, 7)
                # A carburettor and a tall white intake on each, and an exhaust pipe straight down.
                g.tube("Inlet foot", (x, y * 0.062, 0.045), (x, y * 0.062, 0.074), 0.021, "Pewter", n=24)
                g.box("Carburettor", (x, y * 0.062, 0.093), (0.042, 0.040, 0.036), "Titanium", 0.004)
                g.tube("Throttle shaft", (x - 0.028, y * 0.062, 0.094), (x + 0.028, y * 0.062, 0.094), 0.0050, "Steel", n=10)
                g.box("Throttle arm", (x + 0.027, y * 0.062, 0.101), (0.003, 0.010, 0.022), "Steel", 0.001)
                g.box("Stack foot", (x, y * 0.062, 0.114), (0.046, 0.044, 0.007), "ShhStack", 0.003)
                g.tube("Intake stack", (x, y * 0.062, 0.117), (x, y * 0.062, 0.204), 0.0175, "ShhStack", 0.0185, 28)
                g.tube("Stack lip", (x, y * 0.062, 0.202), (x, y * 0.062, 0.209), 0.0240, "ShhStack", n=28)
                g.ball("Stack gauze", (x, y * 0.062, 0.209), (0.0170, 0.0170, 0.0070), "Steel", 20, 8)
                for a in (0.8, 2.4, 3.9, 5.5):
                    g.tube("Carburettor bolt", (x + 0.021 * cos(a), y * 0.062 + 0.018 * sin(a), 0.110), (x + 0.021 * cos(a), y * 0.062 + 0.018 * sin(a), 0.1215), 0.0028, "Bolt", n=6)
                g.line("Exhaust pipe", k.curve([(x, y * 0.080, -0.044), (x, y * 0.078, -0.085), (x - 0.004, y * 0.072, -0.150)], 4), 0.0150, "Burnt", 18)
                g.tube("Exhaust mouth", (x - 0.004, y * 0.072, -0.1498), (x - 0.004, y * 0.072, -0.1506), 0.0122, "MissileBlack", n=18)
                g.torus("Exhaust flange", (x, y * 0.080, -0.060), LOW, 0.0170, 0.0035, "Steel", 20, 6)
        for y in (1, -1):
            g.line("Fuel line", k.curve([(0.075, y * 0.048, 0.098), (0.0415, y * 0.030, 0.112), (0.008, y * 0.048, 0.098)], 5), 0.0036, "ShhFuel", 8)
        g.line("Fuel line", k.curve([(0.040, 0.030, 0.112), (0.044, 0, 0.122), (0.040, -0.030, 0.112)], 5), 0.0036, "ShhFuel", 8)
        g.box("Ignition unit", (0.030, 0, 0.083), (0.052, 0.040, 0.046), "Gold", 0.004)
        for y in (0.013, -0.013):
            g.box("Coil boot", (-0.045, y, 0.079), (0.028, 0.020, 0.020), "Red", 0.005)
        # The toothed flywheel, with its holes, and the starter that turns it.
        turned(g, "Flywheel", [(-0.076, 0.030), (-0.078, 0.098), (-0.088, 0.098), (-0.090, 0.030)], metal, 72)
        for i in range(72):
            a = i * pi / 36
            g.box("Flywheel tooth", (-0.083, 0.0995 * cos(a), 0.0995 * sin(a)), (0.010, 0.0060, 0.0040), metal, 0, Matrix.Rotation(a, 4, "X"))
        for i in range(10):
            a = i * pi / 5
            turned(g, "Flywheel hole", [(-0.0885, 0.0110), (-0.0893, 0.0105)], "MissileBlack", 18, (0, 0.074 * cos(a), 0.074 * sin(a)))
        turned(g, "Flywheel boss", [(-0.086, 0.052), (-0.112, 0.050), (-0.116, 0.044)], "Titanium", 40)
        g.tube("Starter", (0.060, 0.034, -0.086), (-0.066, 0.034, -0.086), 0.0260, "Pewter", n=30)
        g.tube("Starter nose", (-0.064, 0.034, -0.086), (-0.080, 0.034, -0.086), 0.0170, metal, 0.0140, 24)
        for x in (0.045, -0.045):
            g.torus("Starter band", (x, 0.034, -0.086), (1, 0, 0), 0.0262, 0.0020, "Steel", 28, 6)
        for i in range(8):  # rods carry the propeller clear of the engine
            a = (i + 0.5) * pi / 4
            y, z = 0.036 * cos(a), 0.036 * sin(a)
            g.tube("Propeller rod", (-0.112, y, z), (-0.196, y, z), 0.0038, "Ice", n=10)
        turned(g, "Rod plate", [(-0.190, 0.047), (-0.197, 0.047)], "Steel", 36)
        for y in (1, -1):
            for z in (1, -1):
                g.tube("Engine mount", (0.120, y * 0.048, z * 0.048), (0.176, y * 0.082, z * 0.074), 0.0085, "Steel", n=14)
                g.tube("Mount rubber", (0.158, y * 0.071, z * 0.066), (0.178, y * 0.083, z * 0.075), 0.0160, "Rubber", n=20)
        g.line("Wiring loom", k.curve([(-0.040, -0.040, 0.060), (0.010, -0.034, 0.070), (0.080, -0.040, 0.066), (0.170, -0.060, 0.050)], 5), 0.0048, "Wire", 8)


def hexagon(g, X, s, f, y, outline, paint, seam, mark, ink):
    """A tip plate in the x-z plane from (distance behind the nose, height) corners, with its number on both sides."""
    shape = [(X(d), z * s) for d, z in outline]
    with k.placed(g, Matrix.Translation((0, y, 0))):
        k.plate(g, "Tip plate", shape, 0.015 * s, paint, 0.045)
    d0, d1 = min(p[0] for p in outline), max(p[0] for p in outline)
    for side in (1, -1):
        wall = k.sheet((0, y + side * 0.0076 * s, 0), (-side, 0, 0), UP)
        at = lambda d, z, side=side: (-side * X(d), z * s)
        c = (lerp(d0, d1, 0.56), sum(p[1] for p in outline) / len(outline))
        ring = [(lerp(d, c[0], 0.10), lerp(z, c[1], 0.10)) for d, z in outline]
        seams(g, wall, [[at(*p) for p in [*ring, ring[0]]]], 0.0018, seam)
        fasteners(g, wall, [at(lerp(a[0], b[0], t), lerp(a[1], b[1], t)) for a, b in zip(ring, ring[1:] + ring[:1]) for t in (0.04, 0.5)] + [at(d, 0) for d in (lerp(d0, d1, t) for t in (0.30, 0.45, 0.60, 0.75))], 0.0024)
        u, v = at(lerp(d0, d1, 0.62), 0.125)
        outward(k.letters(g, mark, 0.215 * s, lambda a, b: wall(u + a, v + b, 0.0014), ink), Vector((0, side, 0)))
    for z in (0.012, -0.012):
        g.box("Plate bracket", (X(lerp(d0, d1, 0.62)), y - f * 0.016 * s, z * s), (0.150 * s, 0.022 * s, 0.006 * s), "Pewter", 0.002)


def shoes(g, body, X, spots, paint):
    """The blocks under a hull that ride its launch rail."""
    for d in spots:
        for f in (1, -1):
            c = Vector(body(X(d), DOWN + f * 0.42))
            g.box("Launch shoe", c - Vector((0, 0, 0.006)), (0.078, 0.020, 0.026), "Steel", 0.004)
            g.box("Shoe pad", c - Vector((0, 0, 0.021)), (0.070, 0.024, 0.006), paint, 0.002)
            for dx in (0.026, -0.026):
                g.tube("Shoe bolt", c + Vector((dx, f * 0.0095, -0.006)), c + Vector((dx, f * 0.0135, -0.006)), 0.0040, "Bolt", n=6)


def shahed136(g):
    s, nose = 0.86, 1.72
    X = lambda d: (nose - d) * s
    skin, fill, seam, dark = "ShhCream", "ShhPanel", "ShhSeam", "ShhDark"
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        *((0.075 * (1 - cos(a)), 0.088 * sin(a), 0.088 * sin(a), -0.088 * sin(a), 0, 1, 1) for a in (0.46, 0.62, 0.80, 1.00)), (0.110, 0.105, 0.105, -0.105, 0, 1, 1), (0.210, 0.130, 0.130, -0.130, 0, 1, 1), (0.360, 0.148, 0.148, -0.148, 0, 1, 1), (0.540, 0.156, 0.156, -0.156, 0, 1, 1),
        (0.980, 0.158, 0.157, -0.157, 0, 1, 1), (1.500, 0.161, 0.157, -0.157, 0, 1, 1), (2.000, 0.176, 0.157, -0.156, 0, 1, 1), (2.500, 0.192, 0.156, -0.152, 0, 1, 1), (2.900, 0.190, 0.151, -0.146, 0, 1, 1), (2.962, 0.182, 0.147, -0.142, 0, 1, 1)]), skin, 5, 80)
    body = hull.point
    turned(g, "Nose tip", [(X(0.075 * (1 - cos(a))), max(0.0004, 0.088 * s * sin(a))) for a in (i * 0.47 / 9 for i in range(10))], skin, 80)
    round_seams(g, hull, [X(0.17)], seam, bolts=10)
    round_seams(g, hull, [X(0.835)], seam, bolts=32)
    # Iran's colours and a black strap round the joint of the nose.
    for d, wide, paint in ((0.742, 0.016, "Jade"), (0.758, 0.016, "Ice"), (0.774, 0.016, "Red"), (0.806, 0.034, dark)):
        hull.band(X(d), wide * s, paint, 0.0011, "Nose band")
    g.box("Strap buckle", Vector(body(X(0.806), 0.62)) + Vector((0, 0.002, 0.002)), (0.026, 0.020, 0.012), "Steel", 0.003, Matrix.Rotation(0.62, 4, "X"))
    seams(g, body, [[(X(0.19), a), (X(0.72), a)] for a in (0.0, pi)], 0.0018, seam)
    for d0, d1 in ((0.87, 1.31), (1.42, 1.86), (2.19, 2.60), (2.68, 2.93)):
        w = 0.62 if d1 < 2 else 0.52
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (4, 3), 0.10, 0.0024, r=0.0020)
    seams(g, body, [[(X(1.36), lerp(0.35, pi - 0.35, i / 30)) for i in range(31)], [(X(2.64), lerp(0.55, pi - 0.55, i / 30)) for i in range(31)]], 0.0018, seam)

    back = lambda y: 3.18
    hinge = lambda y: 3.035
    edge = lambda y: 0.975 + (y - 0.158) * 1.477
    rows = [(y, edge(y), 3.18 - edge(y), 0, t) for y, t in ((0.100, 0.172), (0.160, 0.154), (0.230, 0.136), (0.320, 0.119), (0.440, 0.104), (0.650, 0.088), (0.950, 0.062), (1.180, 0.040), (1.236, 0.032), (1.248, 0.024))]
    for f in (1, -1):
        w, top, under = half(g, s, nose, rows, skin, f)
        k.well(g, w.obj, [(X(d), f * y * s) for d, y in ((2.985, 0.02), (3.300, 0.02), (3.300, 0.238), (2.985, 0.238))], -0.2, 0.2, fill)  # room for the engine
        w.obj["flat"] = w.obj["lit"] = True
        for on in (top, under):
            elevons(g, on, ((0.252, 0.735), (0.745, 1.195)), hinge, back, dark)
            seams(g, on, [[(0.740, edge(0.740) + 0.012), (0.740, 3.03)]], 0.0024, seam)
            fasteners(g, on, [(0.740 + q, lerp(1.90, 3.0, i / 18)) for q in (-0.012, 0.012) for i in range(19)], 0.0014)
        panel(g, top, [(0.43, 1.60), (0.48, 1.60), (0.680, 1.87), (0.680, 1.93), (0.43, 1.93)], seam)
        panel(g, top, [(0.47, 2.01), (0.680, 2.01), (0.680, 2.47), (0.47, 2.47)], seam)
        panel(g, top, [(0.780, 2.13), (0.825, 2.13), (1.035, 2.42), (1.035, 2.47), (0.780, 2.47)], seam)
        panel(g, top, [(0.27, 2.68), (0.615, 2.68), (0.615, 2.90), (0.27, 2.90)], seam)
        panel(g, top, [(0.835, 2.68), (1.090, 2.68), (1.090, 2.90), (0.835, 2.90)], seam)
        for y in (0.685, 0.805):
            k.linkage(g, w, y * s, (3.035 - edge(y)) / (3.18 - edge(y)), 0.090, 0.034, 1, "ShhBrass")
            fasteners(g, top, [(y + a, 2.86 + b) for a in (-0.022, 0.022) for b in (0, 0.028, 0.056)], 0.0024, dark)
        # A satellite aerial of four patches on one wing, its spare mount on the other.
        plate = rounded(0.505, 0.645, 2.27, 2.41, 0.12)[:-1]
        k.tile(g, "Aerial plate", top, plate, "ShhStack" if f > 0 else fill, 0.0014)
        seams(g, top, [[*plate, plate[0]]], 0.0020, seam, 0.0020)
        if f > 0:
            for y in (0.540, 0.610):
                for d in (2.305, 2.375):
                    c = Vector(top(y, d, 0.001))
                    g.tube("Aerial patch", c, c + UP * 0.0055, 0.0200, "ShhStack", 0.0190, 28)
                    g.tube("Patch pin", c + UP * 0.0055, c + UP * 0.0065, 0.0040, "Copper", n=10)
        c = Vector(top(0.575, 2.10, 0))
        g.tube("Filler cap", c, c + UP * 0.004, 0.0165, dark, 0.0150, 26)
        g.box("Cap slot", c + UP * 0.0043, (0.020, 0.004, 0.0014), "Steel")
        # Underneath: smooth panels, a round cover, drain holes and a lamp.
        panel(g, under, [(0.33, 2.35), (0.660, 2.35), (0.660, 2.86), (0.33, 2.86)], seam)
        panel(g, under, [(0.810, 2.50), (1.050, 2.50), (1.050, 2.86), (0.810, 2.86)], seam)
        c = Vector(under(0.55, 2.06, 0))
        g.tube("Round cover", c, c - UP * 0.0025, 0.0300, fill, 0.0290, 32)
        g.torus("Cover ring", c - UP * 0.002, UP, 0.0300, 0.0012, seam, 32, 5)
        fasteners(g, under, [(0.55 + 0.026 * cos(i * pi / 3), 2.06 + 0.026 * sin(i * pi / 3)) for i in range(6)], 0.0020, lift=0.0034)
        fasteners(g, under, [(y, 2.98) for y in (0.30, 0.45, 0.60, 0.88, 1.05)], 0.0036, "MissileBlack")
        tip_light(g, w, 1.205 * s, 0.30, 0.7)
        hexagon(g, X, s, f, f * 1.250 * s, [(3.300, -0.205), (3.300, 0.245), (2.965, 0.225), (2.820, 0.010), (2.935, -0.190)], skin, seam, "A136", dark)
    a = Vector(w.at(0.70 * s, 0.0, 1, 0))  # the wing built last is the starboard one
    a.y = -a.y
    k.probe(g, a + Vector((-0.020, 0, 0)), a + Vector((0.300, 0, 0)), 0.0068, "Pewter")
    g.tube("Vent pipe", (a.x - 0.010, -a.y, a.z), (a.x + 0.070, -a.y, a.z), 0.0052, "Pewter", n=16)

    # Along the spine: aerials, and a flush satellite puck.
    crown = lambda d: body(X(d), pi / 2)[2]
    for d in (1.365, 2.640):
        k.knob(g, body, X(d), pi / 2, 0.0095, 0.012, dark, "Steel")
    g.tube("Whip aerial", (X(1.365), 0, crown(1.365) + 0.010), (X(1.365), 0, crown(1.365) + 0.085), 0.0032, "ShhBrass", 0.0026, 12)
    g.box("Navigation aerial", (X(2.03), 0, crown(2.03) + 0.004), (0.066, 0.070, 0.014), dark, 0.004)
    g.box("Aerial lid", (X(2.03), 0, crown(2.03) + 0.0115), (0.050, 0.054, 0.003), "Launcher", 0.001)
    for f in (1, -1):
        flank = hull.flank(f)
        for d, up in ((0.33, 0.0), (0.66, -0.055)):
            c = Vector(flank(X(d), up * s, 0.0004))
            g.tube("Port ring", c, c + Vector((0, f * 0.0016, 0)), 0.0100, "Pewter", n=24)
            g.tube("Port", c + Vector((0, f * 0.0016, 0)), c + Vector((0, f * 0.0022, 0)), 0.0062, "MissileBlack", n=20)

    # Underneath: a small window, the rail shoes and the booster's bracket.
    for d0, d1, w in ((0.90, 1.32, 0.62), (1.40, 1.78, 0.62), (2.05, 2.50, 0.60)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (6, 4), 0.10, 0.0024, r=0.0018)
    seams(g, body, [[(X(2.62), DOWN - 0.90), (X(2.62), DOWN + 0.90), (X(2.93), DOWN + 0.55), (X(2.93), DOWN - 0.55), (X(2.62), DOWN - 0.90)]], 0.0028, seam)
    keel = lambda d: body(X(d), DOWN)[2]
    g.box("Belly window frame", (X(1.90), 0, keel(1.90)), (0.112, 0.082, 0.008), dark, 0.003)
    g.box("Belly window", (X(1.90), 0, keel(1.90) - 0.0035), (0.092, 0.062, 0.004), "LensBlue", 0.002)
    shoes(g, body, X, (1.36, 2.56), dark)
    g.box("Booster bracket", (X(2.76), 0, keel(2.76) - 0.012), (0.110, 0.060, 0.030), "Steel", 0.004)
    g.tube("Bracket pin", (X(2.76), -0.044, keel(2.76) - 0.017), (X(2.76), 0.044, keel(2.76) - 0.017), 0.0085, "Bolt", n=16)
    k.drains(g, body, [(X(2.88), DOWN + 0.35), (X(2.88), DOWN - 0.35)])

    ring = lambda d, q: [(X(d), y * q, z * q) for _, y, z in (body(X(2.962), i * pi / 40) for i in range(80))]
    k.recalc(g.loft("Firewall", [ring(2.958, 0.985), ring(2.970, 0.985), ring(2.971, 0.94)], "Steel"))
    k.recalc(g.loft("Firewall lining", [ring(2.9712, 0.90), ring(2.9722, 0.90)], "MissileBlack"))
    fasteners(g, lambda a, q, gap: (X(2.9712) - gap, body(X(2.962), a)[1] * q, body(X(2.962), a)[2] * q), [((i + 0.5) * pi / 10, 0.95) for i in range(20)], 0.0036)
    flat_four(g, (X(3.150), 0, 0.012 * s), s)
    k.propeller(g, (X(3.366), 0, 0.012 * s), 0.375 * s, 0.072 * s, 2, 1, "ShhBlade", dark, "X", 1.05)
    k.quiet(g)


def shahed238(g):
    s, nose = 0.86, 1.75
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, fill, seam, dark, ink = "ShhBlack", "ShhBlackPanel", "ShhBlackSeam", "MissileBlack", "ShhSealant"
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.070, 0.076, 0.046, -0.106, -0.030, 1, 1), (0.120, 0.096, 0.064, -0.122, -0.029, 1, 1), (0.220, 0.126, 0.094, -0.148, -0.027, 1, 1), (0.380, 0.160, 0.126, -0.172, -0.023, 1, 1), (0.600, 0.190, 0.154, -0.186, -0.016, 1, 1), (0.850, 0.208, 0.172, -0.188, -0.008, 1, 1),
        (1.150, 0.214, 0.180, -0.184, 0, 1, 1), (1.900, 0.214, 0.180, -0.180, 0, 1, 0.98), (2.500, 0.204, 0.174, -0.170, 0, 1, 0.98), (2.950, 0.172, 0.156, -0.140, 0.008, 1, 1), (3.250, 0.136, 0.140, -0.098, 0.022, 1, 1), (3.420, 0.104, 0.130, -0.072, 0.030, 1, 1)]), skin, 5, 80)
    body = hull.point
    # A heat seeker looks out of the nose through a dark dome.
    c = P(0.092, 0, -0.030)
    r = 0.0745 * s
    turned(g, "Seeker ring", [(X(0.092), r * 1.10), (X(0.066), r * 1.08), (X(0.060), r * 1.00), (X(0.070), r * 0.92)], fill, 48, (0, 0, c.z), caps=False)
    dome = lambda a0, a1, n: [(c.x + 1.15 * r * cos(lerp(a0, a1, i / n)), max(0.0004, r * sin(lerp(a0, a1, i / n)))) for i in range(n + 1)]
    turned(g, "Seeker dome", dome(1.45, 0.60, 12), "MissileBlack", 48, (0, 0, c.z), caps=False)
    turned(g, "Seeker window", dome(0.60, 0.0, 9), "ShhSeeker", 48, (0, 0, c.z))
    g.torus("Window edge", (c.x + 1.15 * r * cos(0.60), 0, c.z), (1, 0, 0), r * sin(0.60), 0.0016, "Steel", 40, 6)
    for i in range(8):
        a = (i + 0.5) * pi / 4
        turned(g, "Ring screw", [(X(0.0635), 0.0034), (X(0.0585), 0.0030)], "Bolt", 8, (0, r * 1.04 * cos(a), c.z + r * 1.04 * sin(a)))
    round_seams(g, hull, [X(0.30), X(0.62)], seam, bolts=30)
    hull.band(X(0.960), 0.013, ink, 0.0016, "Sealant")
    round_seams(g, hull, [X(0.985)], seam, bolts=36)
    seams(g, body, [[(X(0.32), a), (X(0.94), a)] for a in (0.0, pi)], 0.0018, seam)
    for d0, d1, w in ((1.05, 1.36, 0.60), (1.44, 1.84, 0.60), (0.66, 0.90, 0.50)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (5, 4), 0.10, 0.0024, r=0.0020)

    back = lambda y: 3.20
    hinge = lambda y: 3.045
    edge = lambda y: sample([(0.12, 0.72), (0.20, 0.87), (0.28, 1.03), (0.38, 1.19), (0.52, 1.37), (1.50, 2.62)], y)[0]
    rows = [(y, edge(y), 3.20 - edge(y), 0, t) for y, t in ((0.12, 0.178), (0.20, 0.140), (0.28, 0.118), (0.38, 0.104), (0.52, 0.092), (0.80, 0.070), (1.15, 0.046), (1.42, 0.030), (1.486, 0.027), (1.500, 0.020))]
    for f in (1, -1):
        w, top, under = half(g, s, nose, rows, skin, f)
        for on in (top, under):
            elevons(g, on, ((0.360, 0.895), (0.905, 1.430)), hinge, back, dark)
            seams(g, on, [[(0.900, edge(0.900) + 0.012), (0.900, 3.04)], [(0.30, 1.90), (0.900, 1.90)], [(0.30, 2.62), (1.42, 2.62)]], 0.0024, seam)
            fasteners(g, on, [(0.900 + q, lerp(1.95, 3.0, i / 18)) for q in (-0.012, 0.012) for i in range(19)] + [(lerp(0.32, 1.40, i / 30), 2.632) for i in range(31)], 0.0015)
        panel(g, top, [(0.42, 1.52), (0.47, 1.52), (0.700, 1.80), (0.700, 1.86), (0.42, 1.86)], seam)
        panel(g, top, [(0.42, 2.02), (0.760, 2.02), (0.760, 2.50), (0.42, 2.50)], seam)
        panel(g, top, [(0.960, 2.18), (1.010, 2.18), (1.240, 2.48), (1.240, 2.54), (0.960, 2.54)], seam)
        panel(g, top, [(0.42, 2.72), (0.800, 2.72), (0.800, 2.92), (0.42, 2.92)], seam)
        panel(g, top, [(1.000, 2.72), (1.300, 2.72), (1.300, 2.92), (1.000, 2.92)], seam)
        for y in (0.480, 0.800, 1.000, 1.260):
            k.linkage(g, w, y * s, (3.045 - edge(y)) / (3.20 - edge(y)), 0.105, 0.040, 1, "ShhBrass")
            fasteners(g, top, [(y + a, 2.845 + b) for a in (-0.022, 0.022) for b in (0, 0.03, 0.06)], 0.0022)
        plate = rounded(0.52, 0.66, 2.18, 2.32, 0.12)[:-1]
        k.tile(g, "Aerial plate", top, plate, fill, 0.0014)
        seams(g, top, [[*plate, plate[0]]], 0.0020, seam, 0.0020)
        if f > 0:
            for y in (0.555, 0.625):
                for d in (2.215, 2.285):
                    c = Vector(top(y, d, 0.001))
                    g.tube("Aerial patch", c, c + UP * 0.0055, 0.0200, "Launcher", 0.0190, 28)
                    g.tube("Patch pin", c + UP * 0.0055, c + UP * 0.0065, 0.0040, "Copper", n=10)
        panel(g, under, [(0.40, 2.08), (0.760, 2.08), (0.760, 2.52), (0.40, 2.52)], seam)
        panel(g, under, [(0.40, 2.72), (0.800, 2.72), (0.800, 2.92), (0.40, 2.92)], seam)
        panel(g, under, [(1.000, 2.72), (1.300, 2.72), (1.300, 2.92), (1.000, 2.92)], seam)
        fasteners(g, under, [(y, 2.99) for y in (0.45, 0.62, 0.78, 1.02, 1.18, 1.34)], 0.0036, dark)
        tip_light(g, w, 1.440 * s, 0.30, 0.7)
        hexagon(g, X, s, f, f * 1.502 * s, [(3.310, -0.300), (3.310, 0.290), (2.930, 0.270), (2.760, 0.030), (3.020, -0.285)], skin, seam, "J 238", ink)
    a = Vector(w.at(1.12 * s, 0.0, 1, 0))
    k.probe(g, a + Vector((-0.020, 0, 0)), a + Vector((0.230, 0, 0)), 0.0068, "ShhBrass")

    # The jet sits on the back behind a round-lipped intake, and its cowl runs down into the wing and shares the body's tail.
    def cowl(x, w, high, z, low, e, gap=0):
        ring = []
        for i in range(64):
            c, q = cos(i * pi / 32), sin(i * pi / 32)
            wide = abs(c) ** (0.94 if q >= 0 else e) * (1 if c >= 0 else -1)
            ring.append((x, (w * s + gap) * wide, z * s + ((high * s + gap) * q ** 0.94 if q >= 0 else -(low * s + gap) * (-q) ** e)))
        return ring
    duct = [(2.330, 0.086, 0.086, 0.232), (2.200, 0.096, 0.090, 0.255), (2.060, 0.106, 0.088, 0.284), (1.975, 0.112, 0.086, 0.296), (1.945, 0.119, 0.092, 0.298), (1.934, 0.128, 0.101, 0.298)]
    pod = k.smooth_rows([(-X(d), *q) for d, *q in (
        (1.945, 0.138, 0.110, 0.296, 0.110, 0.94), (1.985, 0.151, 0.123, 0.290, 0.123, 0.90), (2.060, 0.166, 0.140, 0.278, 0.150, 0.84), (2.180, 0.180, 0.154, 0.260, 0.200, 0.78), (2.350, 0.190, 0.164, 0.238, 0.215, 0.74), (2.550, 0.192, 0.166, 0.210, 0.205, 0.74),
        (2.800, 0.180, 0.158, 0.170, 0.180, 0.78), (3.000, 0.162, 0.144, 0.134, 0.150, 0.84), (3.200, 0.136, 0.122, 0.096, 0.115, 0.90), (3.400, 0.104, 0.098, 0.056, 0.090, 0.94))], 5)
    k.recalc(g.loft("Engine cowl", [cowl(X(d), w, h, z, h, 0.94) for d, w, h, z in duct] + [cowl(-x, *q) for x, *q in pod], skin))
    k.second_paint(g, g.parts[-1], dark, lambda c: c.x < X(1.965) and (c.y / (0.120 * s)) ** 2 + ((c.z - lerp(0.297, 0.230, (X(1.945) - c.x) / (0.385 * s)) * s) / (0.096 * s)) ** 2 < 1 and c.x > X(2.332))
    k.fan(g, X(2.322), (0, 0.232 * s), 0.084 * s, 13, "Titanium", "Launcher", 1)
    k.prism(g, "Intake keel", [(-0.070 * s, 0.140 * s), (0.070 * s, 0.140 * s), (0.100 * s, 0.200 * s), (-0.100 * s, 0.200 * s)], X(2.30), X(1.985), dark, (0, -0.7), 0.008)

    def pod_skin(d, a, gap):
        w, h, z, *_ = sample(pod, -X(d))
        c, q = cos(a), max(0.0, sin(a))
        return (X(d), (w * s + gap) * abs(c) ** 0.94 * (1 if c >= 0 else -1), z * s + (h * s + gap) * q ** 0.94)
    seams(g, pod_skin, [[(d, lerp(0.10, pi - 0.10, i / 36)) for i in range(37)] for d in (2.12, 2.44, 2.80)] + [[(3.12, lerp(0, pi, i / 36)) for i in range(37)]], 0.0024, seam)
    fasteners(g, pod_skin, [(d, lerp(0.14, pi - 0.14, i / 20)) for d in (2.107, 2.453, 2.813) for i in range(21)], 0.0017)
    seams(g, pod_skin, [[(2.45, a), (2.79, a)] for a in (0.45, pi - 0.45)] + [[(d, a) for d in (2.16, 2.30, 2.40)] for a in (0.60, pi - 0.60)], 0.0022, seam)
    for a0, a1 in ((0.50, 0.95), (pi - 0.95, pi - 0.50)):
        louvres(g, pod_skin, 2.86, 3.04, a0, a1, 8, dark)
    k.knob(g, pod_skin, 2.68, pi / 2, 0.0150, 0.007, "Pewter", "Steel")
    k.dome(g, pod_skin(2.24, pi / 2, 0), 0.020, dark)
    turned(g, "Jet pipe", [(X(3.395), 0.094 * s), (X(3.440), 0.090 * s), (X(3.500), 0.074 * s), (X(3.502), 0.069 * s), (X(3.440), 0.068 * s), (X(3.34), 0.066 * s)], "Burnt", 44, (0, 0, 0.040 * s), caps=False)
    turned(g, "Jet pipe throat", [(X(3.385), 0.068 * s), (X(3.386), 0.0005)], dark, 40, (0, 0, 0.040 * s), caps=False)
    turned(g, "Exhaust cone", [(X(3.386), 0.034 * s), (X(3.430), 0.024 * s), (X(3.470), 0.0005)], "Titanium", 28, (0, 0, 0.040 * s))
    for i in range(12):
        a = i * pi / 6
        turned(g, "Pipe bolt", [(X(3.398), 0.0032), (X(3.410), 0.0030)], "Bolt", 6, (0, 0.0935 * s * cos(a), 0.040 * s + 0.0935 * s * sin(a)))

    crown = lambda d: body(X(d), pi / 2)[2]
    for d, h in ((1.40, 0.060), (0.94, 0.0)):
        k.knob(g, body, X(d), pi / 2 + (0 if h else 0.4), 0.0095, 0.012, dark, "Steel")
        if h:
            g.tube("Whip aerial", (X(d), 0, crown(d) + 0.010), (X(d), 0, crown(d) + 0.010 + h), 0.0032, "ShhBrass", 0.0026, 12)
    g.box("Navigation aerial", (X(1.20), 0, crown(1.20) + 0.004), (0.066, 0.070, 0.014), dark, 0.004)
    g.box("Aerial lid", (X(1.20), 0, crown(1.20) + 0.0115), (0.050, 0.054, 0.003), "Launcher", 0.001)
    for f in (1, -1):
        flank = hull.flank(f)
        for d, up in ((0.36, 0.0), (0.52, -0.045)):
            c = Vector(flank(X(d), up, 0.0004))
            g.tube("Port ring", c, c + Vector((0, f * 0.0016, 0)), 0.0100, "Pewter", n=24)
            g.tube("Port", c + Vector((0, f * 0.0016, 0)), c + Vector((0, f * 0.0022, 0)), 0.0062, dark, n=20)

    # Underneath: covers, a window, the rail shoes and the booster's bracket.
    keel = lambda d: body(X(d), DOWN)[2]
    for d0, d1, w in ((0.66, 0.90, 0.50), (1.06, 1.38, 0.62), (1.50, 1.86, 0.62), (2.04, 2.52, 0.60), (2.68, 3.05, 0.55)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (6, 4), 0.10, 0.0024, r=0.0018)
    g.box("Belly window frame", (X(1.95), 0, keel(1.95)), (0.112, 0.082, 0.008), dark, 0.003)
    g.box("Belly window", (X(1.95), 0, keel(1.95) - 0.0035), (0.092, 0.062, 0.004), "LensBlue", 0.002)
    shoes(g, body, X, (1.44, 2.60), dark)
    g.box("Booster bracket", (X(2.86), 0, keel(2.86) - 0.012), (0.110, 0.060, 0.030), "Steel", 0.004)
    g.tube("Bracket pin", (X(2.86), -0.044, keel(2.86) - 0.017), (X(2.86), 0.044, keel(2.86) - 0.017), 0.0085, "Bolt", n=16)
    k.drains(g, body, [(X(3.12), DOWN + 0.35), (X(3.12), DOWN - 0.35)])
    k.quiet(g)


def gerbera(g):
    s, nose = 0.97, 1.02
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, tape, dark, pencil = "GerFoam", "GerSeam", "GerTape", "GerBlack", "GerPencil"
    hull = Hull(g, "Foam fuselage", drawn(s, nose, [
        (0.000, 0.006, -0.012, -0.024, -0.018, 1, 1), (0.010, 0.036, 0.016, -0.050, -0.018, 1, 1), (0.040, 0.068, 0.047, -0.078, -0.017, 1, 0.96), (0.100, 0.103, 0.083, -0.106, -0.015, 0.97, 0.90), (0.200, 0.142, 0.120, -0.130, -0.012, 0.94, 0.80), (0.340, 0.174, 0.148, -0.145, -0.008, 0.90, 0.70),
        (0.520, 0.188, 0.163, -0.148, -0.005, 0.86, 0.64), (0.800, 0.186, 0.168, -0.146, 0, 0.84, 0.62), (1.150, 0.172, 0.164, -0.138, 0, 0.84, 0.64), (1.500, 0.152, 0.152, -0.124, 0, 0.86, 0.68), (1.760, 0.136, 0.140, -0.112, 0, 0.90, 0.74), (1.815, 0.128, 0.132, -0.104, 0, 0.92, 0.78), (1.830, 0.112, 0.118, -0.090, 0, 0.94, 0.80)]), skin, 5, 80)
    body = hull.point
    k.second_paint(g, hull.obj, dark, lambda c: c.x > X(0.112))  # a gloss cap over the nose camera
    seams(g, body, [[(X(0.112), i * pi / 40) for i in range(81)]], 0.0040, seam, 0.0006)
    seams(g, body, [[(X(0.14), a), (X(1.81), a)] for a in (0.02, pi - 0.02)] + [[(X(d), lerp(0.02, pi - 0.02, i / 40)) for i in range(41)] for d in (0.56, 1.22)], 0.0022, seam)

    edge = lambda y: sample([(0.10, 0.42), (0.18, 0.505), (0.34, 0.710), (0.64, 1.130), (1.10, 1.385), (1.25, 1.468)], y)[0]
    back = lambda y: sample([(0.10, 1.755), (0.66, 1.780), (1.18, 1.735), (1.25, 1.655)], y)[0]
    hinge = lambda y: back(y) - 0.120
    rows = [(y, edge(y), back(y) - edge(y), -0.030, t) for y, t in ((0.10, 0.064), (0.18, 0.058), (0.258, 0.053), (0.34, 0.049), (0.48, 0.044), (0.64, 0.039), (0.85, 0.032), (1.10, 0.025), (1.20, 0.022), (1.25, 0.014))]
    for f in (1, -1):
        w, top, under = half(g, s, nose, rows, skin, f)
        for side, on in ((1, top), (-1, under)):
            up = UP * side
            strip = lambda y0, y1, d0, d1, paint, gap=0.0014, name="Tape", on=on, up=up: k.tile(g, name, on, [(y0, d0), (y1, d0), (y1, d1), (y0, d1)], paint, gap, up, 4)
            # The wing panel meets the body along a taped joint, with gaps where the foam shows.
            for i, (d0, d1) in enumerate(((0.66, 0.93), (0.965, 1.20), (1.235, 1.46), (1.495, 1.755))):
                strip(0.246 + 0.002 * (i % 2), 0.272, d0, d1, dark)
            seams(g, on, [[(0.259, 0.64), (0.259, 1.76)]], 0.0026, seam, 0.0020)
            # Film over the leading edge, the elevon, its hinge tapes and the tip's strip.
            spots = [0.275, 0.34, 0.44, 0.54, 0.64, 0.76, 0.88, 1.00, 1.10]
            for a, b in zip(spots, spots[1:]):
                k.tile(g, "Leading edge film", on, [(a, edge(a) + 0.001), (b, edge(b) + 0.001), (b, edge(b) + 0.046), (a, edge(a) + 0.046)], dark, 0.0020, up, 9, 0.02)
            seams(g, on, [[(0.660, back(0.660)), (0.660, hinge(0.660)), (1.170, hinge(1.170)), (1.170, back(1.170))]], 0.0062, dark, 0.0012, 0.05, "Elevon hinge")
            for y in (0.705, 0.805, 0.920, 1.035, 1.130):
                strip(y - 0.024, y + 0.024, hinge(y) - 0.020, hinge(y) + 0.020, "Ice", 0.0022, "Hinge tape")
            seams(g, on, [[(0.30, 0.90 + 0.02 * f), (0.52, 1.35)], [(0.45, 1.68), (0.62, 1.52)], [(0.86, 1.40), (1.12, 1.56)]], 0.0010, seam)  # scuffs in the foam
        k.second_paint(g, w.obj, dark, lambda c: 0.285 * s < abs(c.y) < 1.09 * s and X(edge(abs(c.y) / s)) - c.x < 0.040 * s)  # the film wraps round the edge
        for y in (0.42, 0.98):
            k.tile(g, "Repair tape", top, [(y - 0.032, edge(y) + 0.10), (y + 0.034, edge(y) + 0.13), (y + 0.024, edge(y) + 0.17), (y - 0.040, edge(y) + 0.14)], tape, 0.0013)
        # A servo under a black cover, with the rod to its elevon, and spare plywood pads beside it.
        k.tile(g, "Servo cover", top, rounded(0.838, 0.922, 1.425, 1.510, 0.18)[:-1], dark, 0.0020)
        seams(g, top, [rounded(0.846, 0.914, 1.433, 1.502, 0.18)], 0.0016, "Launcher", 0.0028)
        fasteners(g, top, [(y, d) for y in (0.848, 0.912) for d in (1.436, 1.500)], 0.0028, "Bolt", 0.0032)
        for y in (0.765, 0.995):
            k.tile(g, "Plywood pad", top, rounded(y - 0.032, y + 0.032, 1.428, 1.492, 0.10)[:-1], "GerPly", 0.0016)
            seams(g, top, [rounded(y - 0.036, y + 0.036, 1.424, 1.496, 0.10)], 0.0020, seam, 0.0014)
        k.linkage(g, w, 0.880 * s, (hinge(0.880) - edge(0.880)) / (back(0.880) - edge(0.880)), 0.150, 0.034, 1, dark)
        words(g, top, "ЛЕВ" if f > 0 else "ПРАВ", 0.46, 1.45, 0.070, s, f, 1, pencil)
        words(g, under, "214", 0.62, 1.52, 0.150, s, f, -1, dark)
        words(g, top, "+", 0.33, 1.62, 0.022, s, f, 1, pencil)
        c = Vector(top(1.215, edge(1.215) + 0.045, 0.002))
        g.ball("Tip light", c, (0.012, 0.010, 0.007), "Red" if f > 0 else "Jade", 16, 8)
        g.box("Tip block", P(1.560, f * 1.252, -0.030), (0.150 * s, 0.010 * s, 0.022 * s), "GerPly", 0.002)

    # One tall fin on the back, with the number down it.
    fin = g.wing(k.smooth_rows([(z * s, X(d), c * s, 0, t * s) for z, d, c, t in ((0.110, 1.150, 0.665, 0.026), (0.200, 1.262, 0.560, 0.023), (0.360, 1.440, 0.400, 0.018), (0.500, 1.590, 0.268, 0.014), (0.532, 1.640, 0.200, 0.008))], 3), skin, 1, "Fin", None, vertical=True)
    fin.obj["flat"] = True
    for face in (1, -1):
        on = lambda z, u, gap, face=face: fin.at(z * s, u, face, gap)
        seams(g, on, [[(0.150, 0.045), (0.505, 0.060)], [(0.215, 0.10), (0.215, 0.96)]], 0.0018, seam)
        k.tile(g, "Fin tape", on, [(0.440, 0.30), (0.480, 0.30), (0.480, 0.48), (0.440, 0.48)], tape, 0.0014, (0, face, 0), 3)
        side = 1 if fin.at(0.3 * s, 0.4, face, 0.01)[1] > 0 else -1
        outward(k.letters(g, "ЬIЬI2140", 0.290 * s, lambda a, b: on((0.262 * s + b) / s, 0.52 + side * a / (0.47 * s), 0.0022), dark, 3), Vector((0, side, 0)))
    for f in (1, -1):
        for d in (1.32, 1.50, 1.68):
            g.box("Fin bracket", P(d, f * 0.018, sample(hull.rows, X(d))[1] / s + 0.004), (0.046 * s, 0.026 * s, 0.006 * s), "GerPly", 0.001)

    # Tape round the lids, the navigation aerial, and pencil marks from the workshop.
    def strap(d, a0, a1):
        outward(g.patch("Tape", lambda a, b: body(X(d + 0.034 * b), lerp(a0, a1, a), 0.0013), tape, 44, 2), Vector((0, 0, sin((a0 + a1) / 2))))["flat"] = True
    for d in (0.500, 0.790, 1.030, 1.180):
        strap(d, 0.10, pi - 0.10)
    lid = hull.face(1)
    for a, b in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        c = Vector(lid(X(0.655 + a * 0.036), b * 0.036 * s, 0))
        g.box("Aerial patch", c + UP * 0.003, (0.060 * s, 0.060 * s, 0.009), "Ice", 0.002)
        g.tube("Patch pin", c + UP * 0.007, c + UP * 0.0085, 0.0045, "Copper", n=12)
    seams(g, lid, [rounded(X(0.735), X(0.575), -0.080 * s, 0.080 * s, 0.08)], 0.0020, pencil)
    c = Vector(lid(X(0.300), 0.050 * s, 0))
    tilt = Matrix.Rotation(-0.20, 4, "Y")
    g.box("Navigation puck", c + UP * 0.006, (0.062 * s, 0.050 * s, 0.020), dark, 0.005, tilt)
    g.box("Puck lid", c + UP * 0.0165, (0.044 * s, 0.034 * s, 0.003), "Launcher", 0.001, tilt)
    g.line("Puck lead", k.curve([c + Vector((-0.028, 0, 0.004)), Vector(lid(X(0.36), 0.044 * s, 0.004)), Vector(lid(X(0.42), 0.020 * s, 0.003)), Vector(lid(X(0.49), 0.016 * s, 0.002))], 5), 0.0026, dark, 7)
    for text, d, y, wide in (("214", 0.40, -0.045, 0.070), ("5Г", 0.225, -0.030, 0.045), ("ОК", 0.905, 0.040, 0.050), ("+", 0.44, 0.085, 0.020), ("АКБ", 0.955, -0.050, 0.060)):
        outward(k.letters(g, text, wide * s, lambda a, b, d=d, y=y: lid(X(d) + b, y * s - a, 0.0020), pencil), UP)
    k.hatch(g, lid, X(1.165), X(0.835), -0.100 * s, 0.100 * s, seam, "Bolt", (4, 2), 0.10, 0.0026, r=0.0034)
    for f in (1, -1):
        flank = hull.flank(f)
        for d in (0.610, 0.700, 0.900):  # cut-outs that vent the bay
            k.tile(g, "Vent", flank, rounded(X(d + 0.045), X(d), 0.064 * s, 0.092 * s, 0.12)[:-1], "Launcher", 0.0012, (0, f, 0), 3)
            seams(g, flank, [rounded(X(d + 0.045), X(d), 0.064 * s, 0.092 * s, 0.12)], 0.0022, seam, 0.0018)
        stencil(g, flank, "ЬIЬI2140", X(0.400), 0.040 * s, 0.110, dark, True, 1.0, f > 0)
        c = Vector(flank(X(1.79), 0.030 * s, 0))
        g.tube("Fuel vent", c, c + Vector((-0.004, f * 0.016, 0.004)), 0.0040, dark, n=10)
    a = P(0.700, -0.268, -0.030)
    k.probe(g, a, a + Vector((0.350 * s, 0, 0)), 0.0095, "Pewter", 0.40)

    # Underneath: a camera window, a taped belly lid, plywood skids for the launcher and the workshop's number.
    belly = hull.face(-1)
    keel = lambda d: belly(X(d), 0, 0)[2]
    c = Vector((X(0.300), 0, keel(0.300)))
    g.tube("Camera ring", c + UP * 0.004, c - UP * 0.008, 0.036 * s, dark, 0.033 * s, 36)
    g.ball("Camera window", c - UP * 0.006, (0.027 * s, 0.027 * s, 0.013 * s), "LensBlue", 28, 12)
    for i in range(6):
        q = c + Vector((0.0305 * s * cos(i * pi / 3), 0.0305 * s * sin(i * pi / 3), -0.0075))
        g.tube("Ring screw", q, q - UP * 0.0016, 0.0028, "Bolt", n=8)
    seams(g, belly, [rounded(X(0.780), X(0.470), -0.110 * s, 0.110 * s, 0.08), rounded(X(1.300), X(0.900), -0.100 * s, 0.100 * s, 0.08)], 0.0028, seam)
    for d in (0.500, 0.735, 0.930, 1.255):
        strap(d, DOWN - 0.85, DOWN + 0.85)
    for f in (1, -1):
        k.prism(g, "Launch skid", [(f * 0.070 * s + a, keel(1.0) + b) for a, b in ((-0.010, 0.010), (0.010, 0.010), (0.008, -0.014), (-0.008, -0.014))], X(1.480), X(0.830), "GerPly", (1.0, -1.0), 0.002)
        for d in (0.90, 1.05, 1.20, 1.40):
            g.tube("Skid screw", P(d, f * 0.070, 0) + UP * (keel(1.0) - 0.0135), P(d, f * 0.070, 0) + UP * (keel(1.0) - 0.0152), 0.0042, "Bolt", n=10)
    outward(k.letters(g, "ЬIЬI2140", 0.200 * s, lambda a, b: belly(X(0.625) + b, a, 0.0022), dark), LOW)
    outward(k.letters(g, "214", 0.110 * s, lambda a, b: belly(X(1.10) + b, a, 0.0022), pencil), LOW)

    # A small flat twin on a plywood firewall, its exhausts standing up behind the fin, turns a wooden propeller.
    ring = lambda d, q: [(X(d), y * q, z * q) for _, y, z in (body(X(1.815), i * pi / 40) for i in range(80))]
    k.recalc(g.loft("Firewall", [ring(1.812, 0.90), ring(1.842, 0.90)], "GerPly"))
    fasteners(g, lambda a, q, gap: (X(1.842) - gap, body(X(1.815), a)[1] * q, body(X(1.815), a)[2] * q), [((i + 0.5) * pi / 5, 0.80) for i in range(10)], 0.0048)
    z = 0.010 * s
    k.boxer(g, (X(1.952), 0, z), 0.150 * s, 0.0, False)
    for f in (1, -1):
        g.line("Exhaust stack", k.curve([(X(1.958), f * 0.092 * s, z + 0.020 * s), (X(1.952), f * 0.092 * s, z + 0.060 * s), (X(1.940), f * 0.088 * s, z + 0.165 * s)], 5), 0.0125 * s, "GerBlack", 16)
        g.tube("Stack mouth", (X(1.940), f * 0.088 * s, z + 0.1648 * s), (X(1.940), f * 0.088 * s, z + 0.1660 * s), 0.0100 * s, "MissileBlack", n=16)
        g.torus("Stack clamp", (X(1.9535), f * 0.0922 * s, z + 0.050 * s), UP, 0.0140 * s, 0.0024 * s, "Steel", 20, 6)
    k.propeller(g, (X(2.065), 0, z), 0.290 * s, 0.056 * s, 2, 1, "PropWood", "PropDark", "X", 1.10)
    k.quiet(g)


EXHIBITS = {
    "shahed136": ("Shahed-136", shahed136),
    "shahed238": ("Shahed-238", shahed238),
    "gerbera": ("Gerbera", gerbera),
}
