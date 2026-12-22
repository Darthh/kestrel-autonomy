"""The detailed MQ-9, X-BAT and V-BAT, undersides included, with inert stores on their pylons and in their bays.

Shapes follow published dimensions and photographs. Every model is scaled so that its span suits the hangar: 1 unit is
5.2 m for the MQ-9, 3.24 m for the X-BAT and 1.24 m for the V-BAT.
"""

import itertools
import math
import random
from math import cos, pi, sin, tau

from mathutils.bvhtree import BVHTree
from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import Hull, Pile, blade, fasteners, hatch, placed, plate, pylon, seams, stencil, turned, turret, wheel
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    **k.PALETTE,
    "ReaperGrey": "959ea4", "ReaperPale": "a9b1b6", "ReaperSeam": "66717a", "ReaperDark": "454f57", "ReaperBelly": "8a949a",
    "CamoLight": "98a2aa", "CamoMid": "7c8790", "CamoDark": "5f6a74", "XEdge": "2d343b", "XBelly": "79838c", "XSpine": "24292f", "XSeam": "4a545d", "XText": "c9d0d5",
    "BatWhite": "c6cacc", "BatShade": "adb3b7", "BatSeam": "7d868c",
}


def reaper(g):
    s = 1 / 5.2  # units to a metre
    skin, seam, dark = "ReaperGrey", "ReaperSeam", "ReaperDark"
    down = 1.5 * pi
    rows = [
        # x, half width, above, below, z of the chine, roundness above and below
        (-0.965, 0.040, 0.040, 0.040, 0.030, 1.0, 1.0),
        (-0.900, 0.052, 0.050, 0.050, 0.028, 1.0, 1.0),
        (-0.780, 0.066, 0.058, 0.060, 0.022, 0.95, 0.95),
        (-0.600, 0.078, 0.060, 0.068, 0.014, 0.88, 0.86),
        (-0.400, 0.084, 0.058, 0.070, 0.006, 0.82, 0.80),
        (-0.150, 0.086, 0.056, 0.070, 0.000, 0.80, 0.76),
        (0.100, 0.086, 0.060, 0.068, 0.000, 0.82, 0.76),
        (0.300, 0.088, 0.082, 0.066, 0.004, 0.90, 0.78),
        (0.480, 0.096, 0.118, 0.064, 0.012, 0.98, 0.80),
        (0.640, 0.106, 0.142, 0.064, 0.018, 1.0, 0.82),
        (0.780, 0.106, 0.138, 0.064, 0.018, 1.0, 0.84),
        (0.890, 0.090, 0.108, 0.058, 0.014, 1.0, 0.88),
        (0.970, 0.062, 0.068, 0.044, 0.008, 1.0, 0.94),
        (1.015, 0.034, 0.036, 0.026, 0.004, 1.0, 1.0),
        (1.032, 0.008, 0.009, 0.008, 0.002, 1.0, 1.0),
    ]
    step = tau / 72
    nose_bay = (0.36, 0.60, down - 3 * step, down + 3 * step, 0.052, "Bay")
    main_bays = [(-0.245, -0.03, down + 3 * step, down + 11 * step, 0.05, "Bay"), (-0.245, -0.03, down - 11 * step, down - 3 * step, 0.05, "Bay")]
    hull = Hull(g, "Fuselage", rows, skin, 5, 72, holes=[nose_bay, *main_bays])
    body = lambda x, a, gap: hull.point(x, a, gap)
    circle = lambda x, a0=0.0, a1=tau, n=48: [(x, lerp(a0, a1, i / n)) for i in range(n + 1)]
    seams(g, body, [circle(x) for x in (-0.905, -0.79, -0.655, -0.505, 0.715, 0.905)] + [circle(x, -0.62, pi + 0.62) for x in (-0.29, 0.035, 0.21, 0.335, 0.62)], 0.0026, seam)
    seams(g, body, [[(-0.90, a), (0.98, a)] for a in (0.0, pi)], 0.0022, seam)  # the chine where the shells join
    seams(g, body, [[(-0.75, a), (0.30, a)] for a in (0.62, pi - 0.62)] + [[(0.21, a), (0.90, a)] for a in (0.34, pi - 0.34)], 0.0018, seam)
    for x in (-0.905, -0.79, -0.655, -0.505, 0.715, 0.905):
        fasteners(g, body, [(x + 0.008, i * tau / 40) for i in range(40)], 0.0016, "Bolt")
    # Access panels over the top, the sides and the belly.
    for x0, x1, a0, a1 in ((-0.47, -0.32, 1.12, pi - 1.12), (-0.26, -0.08, 1.05, pi - 1.05), (0.06, 0.19, 1.05, pi - 1.05), (0.24, 0.32, 1.15, pi - 1.15)):
        hatch(g, body, x0, x1, a0, a1, seam, "Bolt", (6, 5))
    for side in (0, pi):
        f = 1 if side == 0 else -1
        at = lambda a, side=side, f=f: side + f * a
        for x0, x1, a0, a1 in ((-0.62, -0.53, -0.42, 0.34), (-0.49, -0.42, -0.36, 0.30), (0.09, 0.19, -0.42, 0.28), (0.40, 0.50, -0.30, 0.26), (0.55, 0.66, -0.32, 0.22), (0.76, 0.86, -0.36, 0.24)):
            hatch(g, body, x0, x1, min(at(a0), at(a1)), max(at(a0), at(a1)), seam, "Bolt", (4, 3))
        # Engine bay: louvres, a cooling scoop, and the exhaust low on the side with its soot.
        pile = Pile()
        for i in range(9):
            x = -0.775 + 0.011 * i
            pts = [Vector(hull.point(x + dx, at(a), gap)) for dx, gap in ((0, 0.0006), (0.006, 0.0036)) for a in (0.02, 0.16, 0.30)]
            pile.add(pts, [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 1, 0), (4, 5, 2, 1)])
        pile.done(g, "Cooling louvres", dark)
        g.patch("Exhaust soot", lambda u, v: hull.point(lerp(-0.60, -0.93, v), at(lerp(-0.62, -0.18, u) + 0.10 * v), 0.0009), "Soot", 6, 14, f < 0)
        e = Vector(hull.point(-0.585, at(-0.40), 0))
        out = Vector((-0.55, 0.78 * f, -0.30)).normalized()
        r1 = out.orthogonal().normalized()
        r2 = out.cross(r1)
        rings = [[e + out * d + q * (cos(i * tau / 24) * r1 * 0.72 + sin(i * tau / 24) * r2 * 1.1) for i in range(24)] for d, q in ((-0.012, 0.031), (0.016, 0.030), (0.017, 0.026), (-0.010, 0.024))]
        g.loft("Exhaust stack", rings, "Burnt", False, False)
        g.mesh("Exhaust throat", rings[-1], [tuple(range(24)), tuple(range(23, -1, -1))], "MissileBlack")
        flank = hull.flank(f)
        stencil(g, flank, "U.S. AIR FORCE", 0.225, 0.030, 0.235, "ReaperDark", True, 1.0, f > 0, 0.0018)
        stencil(g, flank, "AF 26-009", -0.455, 0.020, 0.085, "ReaperDark", True, 1.0, f > 0, 0.0018)
        for x, up in ((0.72, 0.045), (0.545, 0.050), (-0.36, 0.020)):
            stencil(g, flank, "NO STEP", x, up, 0.032, "Red", True, 1.0, f > 0, 0.0020)
        fasteners(g, body, [(0.93, at(-0.10)), (0.93, at(0.12)), (0.86, at(0.42))], 0.005, "Seal")  # static ports

    # Nose: a camera behind glass, the air-data boom with its vane, a pitot and a landing light.
    turned(g, "Nose camera", [(1.030, 0.016), (1.038, 0.015), (1.040, 0.011)], "Seal", 24, (0, 0, 0.003))
    turned(g, "Nose camera glass", [(1.037, 0.0115), (1.041, 0.006), (1.042, 0.0006)], "Cobalt", 20, (0, 0, 0.003))
    root = Vector(hull.point(0.965, 2.1, -0.002))
    tip = root + Vector((0.175, -0.008, 0.030))
    g.tube("Air-data boom", root, root.lerp(tip, 0.55), 0.0062, "ReaperPale", 0.0042, 14)
    g.tube("Air-data probe", root.lerp(tip, 0.55), tip, 0.0042, "Alloy", 0.0017, 12)
    for t, axis in ((0.52, (0, 0, 1)), (0.64, (0, 1, 0))):
        c = root.lerp(tip, t)
        g.tube("Vane shaft", c, c + 0.020 * Vector(axis), 0.0014, "Alloy", n=8)
        g.box("Vane", c + 0.020 * Vector(axis) - Vector((0.010, 0, 0)), (0.026, 0.0016 if axis[2] else 0.010, 0.010 if axis[2] else 0.0016), "Seal")
    for f in (1, -1):
        c = Vector(hull.point(0.86, down + f * 0.62, 0))
        g.line("Pitot", [c, c + Vector((0.004, f * 0.010, -0.014)), c + Vector((0.034, f * 0.012, -0.016))], 0.0019, "Alloy", 8)

    # The camera ball, with its fairing, and the synthetic-aperture radar's window behind it.
    turret(g, (0.785, 0, -0.118), 0.070, "ReaperPale", 0.30, 0.018)
    g.ball("Turret fairing", (0.775, 0, -0.045), (0.110, 0.082, 0.026), skin, 36, 12)
    g.patch("Radar window", lambda u, v: hull.point(lerp(0.695, 0.625, v), down + lerp(-0.62, 0.62, u), 0.0012), "ReaperBelly", 12, 6, True)
    hatch(g, body, 0.625, 0.695, down - 0.62, down + 0.62, seam, "Bolt", (4, 7), 0.10)

    # Antennas: satellite and GPS domes and T-shaped blades on top; datalink dome and blades below.
    crown = lambda x: hull.point(x, pi / 2)[2]
    belly = lambda x: hull.point(x, down)[2]
    for x, y, r, h in ((0.285, 0.0, 0.020, 0.013), (0.02, 0.026, 0.013, 0.008), (0.02, -0.026, 0.013, 0.008)):
        g.ball("Antenna dome", (x, y, crown(x) - 0.001), (r, r, h), "BatWhite", 22, 10)
    for x in (0.165, -0.035):
        blade(g, x, 0, crown(x) - 0.001, 0.052, 0.034, skin, 0.4)
        g.box("Antenna plate", (x - 0.020, 0, crown(x) + 0.0525), (0.048, 0.060, 0.0032), skin, 0.001)
    for x, h in ((0.245, 0.034), (-0.275, 0.028), (-0.345, 0.028)):
        blade(g, x, 0.0, belly(x) + 0.001, h, 0.028, "ReaperPale", 0.45, False)
    g.tube("Datalink base", (0.110, 0, belly(0.11) + 0.004), (0.110, 0, belly(0.11) - 0.006), 0.027, "Pewter", n=28)
    g.ball("Datalink dome", (0.110, 0, belly(0.11) - 0.006), (0.024, 0.024, 0.026), "BatWhite", 26, 12)
    for x, f in ((-0.43, 1), (-0.43, -1), (0.325, 1), (0.325, -1)):
        c = Vector(hull.point(x, down + 0.5 * f, 0))
        g.tube("Drain mast", c, c + Vector((-0.010, 0, -0.016)), 0.0024, "Alloy", 0.0018, 8)
    for x0, x1, w in ((-0.62, -0.50, 0.42), (-0.485, -0.385, 0.42), (-0.375, -0.265, 0.36), (0.02, 0.075, 0.5), (0.15, 0.225, 0.5), (0.265, 0.345, 0.5)):
        hatch(g, body, x0, x1, down - w, down + w, seam, "Bolt", (5, 6), 0.10)
    for x, rgb in ((-0.70, "Red"), (0.255, "Red")):  # strobes
        g.tube("Strobe base", (x, 0.022, belly(x) + 0.004), (x, 0.022, belly(x) - 0.003), 0.007, "Alloy", n=14)
        g.ball("Strobe", (x, 0.022, belly(x) - 0.003), (0.006, 0.006, 0.007), rgb, 14, 8)

    # Dorsal engine intake.
    hump = Hull(g, "Intake cowl", [
        (-0.880, 0.030, 0.012, 0.03, 0.062, 1, 1), (-0.800, 0.048, 0.030, 0.03, 0.066, 1, 1), (-0.680, 0.060, 0.050, 0.04, 0.066, 0.96, 1),
        (-0.560, 0.064, 0.062, 0.05, 0.066, 0.92, 1), (-0.470, 0.063, 0.064, 0.05, 0.066, 0.90, 1), (-0.425, 0.060, 0.062, 0.045, 0.068, 0.90, 1)], skin, 4, 48)
    cowl = lambda x, a, gap: hump.point(x, a, gap)
    seams(g, cowl, [[(x, lerp(0.05, pi - 0.05, i / 24)) for i in range(25)] for x in (-0.50, -0.62, -0.76)], 0.0024, seam)
    fasteners(g, cowl, [(x, lerp(0.15, pi - 0.15, i / 16)) for x in (-0.508, -0.628) for i in range(17)], 0.0015)
    hatch(g, cowl, -0.605, -0.52, 0.42, 1.15, seam, "Bolt", (4, 4))
    hatch(g, cowl, -0.605, -0.52, pi - 1.15, pi - 0.42, seam, "Bolt", (4, 4))
    lip = [[(x, w * cos(i * tau / 48), 0.080 + h * sin(i * tau / 48)) for i in range(48)] for x, w, h in ((-0.425, 0.0575, 0.047), (-0.412, 0.0560, 0.0455), (-0.410, 0.0520, 0.0415), (-0.422, 0.0480, 0.0380), (-0.50, 0.0420, 0.0330))]
    g.loft("Intake lip", lip, "ReaperPale", False, False)
    g.mesh("Intake throat", lip[-1], [tuple(range(48)), tuple(range(47, -1, -1))], "MissileBlack")
    g.box("Intake splitter", (-0.455, 0, 0.080), (0.075, 0.0045, 0.074), "Seal", 0.001)
    for i in range(1, 6):
        z = 0.080 - 0.034 + 0.0115 * i
        w = 0.042 * math.sqrt(max(0, 1 - ((z - 0.080) / 0.036) ** 2))
        if w > 0.006:
            g.box("Intake screen", (-0.487, 0, z), (0.002, 2 * w, 0.0016), "Bolt")

    # Propeller, spinner and its backplate.
    turned(g, "Spinner", [(-1.090, 0.0015), (-1.070, 0.013), (-1.030, 0.028), (-0.985, 0.037), (-0.966, 0.039)], "Burnt", 32, (0, 0, 0.030))
    g.torus("Spinner ring", (-0.966, 0, 0.030), (1, 0, 0), 0.0385, 0.0022, "Alloy", 36, 6)
    g.prop((-1.000, 0, 0.030), 0.285, "X", 1, 3, offset=0.35)

    # Wings: skins, spars' fasteners, flaps and ailerons, actuator fairings, lights, wicks and stencils.
    wing_rows = [(0.050, 0.060, 0.345, -0.012, 0.031), (0.22, 0.050, 0.325, -0.004, 0.028), (0.65, 0.026, 0.278, 0.020, 0.022), (1.20, -0.010, 0.220, 0.052, 0.0165), (1.72, -0.044, 0.170, 0.083, 0.0118), (1.880, -0.060, 0.148, 0.093, 0.0098), (1.920, -0.076, 0.106, 0.096, 0.0070), (1.932, -0.094, 0.066, 0.097, 0.0045)]
    borders = [0.05 + 0.0375 * i for i in range(50)]
    for f in (1, -1):
        w = g.wing(wing_rows, skin, f, "Wing", None, borders=borders)
        for face in (1, -1):
            skin_at = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            flap = 0.76
            seams(g, skin_at, [[(0.16, flap), (1.80, flap)]], 0.0032, dark, 0.0012, 0.05)
            seams(g, skin_at, [[(y, flap), (y, 0.985)] for y in (0.16, 0.60, 0.98, 1.36, 1.80)], 0.0030, dark)
            seams(g, skin_at, [[(0.12, 0.13), (1.86, 0.13)], [(0.12, 0.40), (1.70, 0.40)]], 0.0018, seam, 0.0010, 0.05)
            seams(g, skin_at, [[(y, 0.02), (y, flap)] for y in (0.30, 0.52, 0.78, 1.04, 1.30, 1.56, 1.76)], 0.0018, seam)
            fasteners(g, skin_at, [(0.16 + 0.036 * i, u) for u in (0.155, 0.425) for i in range(45)], 0.00135, "Bolt", 0.0011)
            fasteners(g, skin_at, [(y + 0.006, 0.10 + 0.075 * i) for y in (0.30, 0.78, 1.30) for i in range(9)], 0.00135, "Bolt", 0.0011)
            for y0, y1 in ((0.34, 0.46), (0.60, 0.70), (0.86, 0.96), (1.12, 1.22), (1.38, 1.48)) if face < 0 else ((0.36, 0.46), (0.88, 0.98), (1.40, 1.48)):
                hatch(g, skin_at, y0, y1, 0.47, 0.68, seam, "Bolt", (4, 3), 0.14, 0.0018, r=0.0013)
            w.stripe(0.10, 1.86, 0.0, 0.035, "ReaperPale", face, 0.0008, "De-icing boot")
        under = lambda y, u, gap: w.at(y, u, -1, gap)
        for y, long in ((0.27, 0.11), (0.74, 0.10), (1.17, 0.085), (1.62, 0.070)):  # actuator fairings below the hinge line
            c = Vector(w.at(y, 0.74, -1, 0))
            rows2 = [(c.x + long * t, r * 0.011, r * 0.011, r * 0.011, c.z - 0.004, 1, 1) for t, r in ((-0.55, 0.08), (-0.4, 0.6), (-0.1, 1), (0.2, 0.95), (0.42, 0.55), (0.5, 0.08))]
            Hull(g, "Actuator fairing", rows2, skin, 3, 16, f * y)
        for i in range(7):
            y = 1.42 + 0.065 * i
            c = Vector(w.at(y, 0.995, 1, 0))
            g.tube("Static wick", c, c + Vector((-0.030, 0, -0.001)), 0.0010, "Seal", 0.0006, 6)
        c = Vector(w.at(1.925, 0.30, 1, 0))
        g.ball("Navigation light", (c.x, c.y + f * 0.006, c.z), (0.020, 0.009, 0.006), "Red" if f > 0 else "Jade", 18, 10)
        c = Vector(w.at(0.98, 0.0, 1, 0))
        g.ball("Leading-edge light", (c.x - 0.004, c.y, c.z), (0.008, 0.022, 0.006), "Glass", 18, 10)
        for y in (0.40, 0.92):
            c = Vector(w.at(y, 0.30, 1, 0.0012))
            g.tube("Fuel cap", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.0010)), 0.0125, "Steel", n=24)
            g.tube("Fuel cap latch", c, c + Vector((0, 0, 0.0018)), 0.0045, "Seal", n=12)
        if f == 1:
            g.roundel(w, 1.22, 0.050, "Trim", "ReaperPale")
        else:
            g.logo(w, 1.22, 0.170, "USAF", "Trim", 0.44, False)
        # Three pylons a side: the bomb's, the missiles', and an empty one.
        tops = lambda y: w.at(y, 0.35, -1, 0)[2] + 0.004
        y1, y2, y3 = 0.335, 0.585, 1.02
        pylon(g, 0.040, -0.190, tops(y1), tops(y1) - 0.052, f * y1, 0.026, skin, seam)
        with placed(g, Matrix.Translation((-0.055, f * y1, tops(y1) - 0.052 - 0.172 * s)) @ Matrix.Scale(s, 4)):
            k.paveway(g)
        g.box("Bomb rack", (-0.070, f * y1, tops(y1) - 0.0515), (0.205, 0.017, 0.008), "Launcher", 0.001)
        pylon(g, 0.020, -0.170, tops(y2), tops(y2) - 0.040, f * y2, 0.022, skin, seam)
        z = tops(y2) - 0.040
        g.box("Launcher beam", (-0.062, f * y2, z - 0.007), (0.230, 0.086, 0.012), "Launcher", 0.002)
        for d in (1, -1):
            yy = f * y2 + d * 0.0365
            g.box("Launch rail", (-0.058, yy, z - 0.019), (0.300, 0.0115, 0.013), "Launcher", 0.0015)
            for x in (0.055, -0.045, -0.150):
                g.box("Rail clamp", (x, yy, z - 0.018), (0.012, 0.0165, 0.017), "Steel", 0.001)
            g.line("Umbilical", [(0.050, f * y2 + d * 0.012, z - 0.013), (0.075, f * y2 + d * 0.020, z - 0.024), (0.070, yy, z - 0.028)], 0.0016, "Wire", 6)
            with placed(g, Matrix.Translation((-0.045, yy, z - 0.0265 - 0.108 * s)) @ Matrix.Scale(s, 4)):
                k.hellfire(g)
        pylon(g, 0.000, -0.135, tops(y3), tops(y3) - 0.030, f * y3, 0.017, skin, seam)
        # Remove-before-flight streamer on the empty pylon.
        c = Vector((-0.05, f * y3, tops(y3) - 0.033))
        g.mesh("Safety streamer", [c + Vector((0, 0, 0)), c + Vector((0.012, 0, 0)), c + Vector((0.004, 0.003, -0.055)), c + Vector((-0.008, 0.003, -0.055))], [(0, 1, 2, 3), (3, 2, 1, 0)], "RedTag")

        # Tail surfaces.
        fin = g.wing([(0.022, -0.585, 0.292, 0.040, 0.020), (0.10, -0.625, 0.268, 0.118, 0.018), (0.24, -0.700, 0.222, 0.262, 0.0145), (0.36, -0.766, 0.180, 0.386, 0.0112), (0.392, -0.790, 0.150, 0.418, 0.0090), (0.400, -0.812, 0.106, 0.426, 0.0055)], skin, f, "Tail", None, borders=[0.05 + 0.028 * i for i in range(12)])
        for face in (1, -1):
            tail_at = lambda y, u, gap, face=face: fin.at(y, u, face, gap)
            seams(g, tail_at, [[(0.055, 0.66), (0.375, 0.66)], [(0.055, 0.66), (0.055, 0.985)], [(0.375, 0.66), (0.375, 0.985)]], 0.0030, dark)
            seams(g, tail_at, [[(0.05, 0.14), (0.385, 0.14)], [(0.13, 0.03), (0.13, 0.66)], [(0.25, 0.03), (0.25, 0.66)]], 0.0018, seam)
            fasteners(g, tail_at, [(0.06 + 0.022 * i, u) for u in (0.17, 0.62) for i in range(15)], 0.0013)
            fin.stripe(0.362, 0.380, 0.04, 0.97, "Caution", face, 0.0015)
            fin.stripe(0.340, 0.356, 0.04, 0.97, "Seal", face, 0.0015)
        c = Vector(fin.at(0.205, 0.66, 1, 0))
        Hull(g, "Rudder actuator", [(c.x + 0.052 * t, 0.007 * r, 0.007 * r, 0.007 * r, c.z + 0.004, 1, 1) for t, r in ((-1.1, 0.1), (-0.7, 0.75), (0, 1), (0.7, 0.75), (1.1, 0.1))], skin, 3, 14, c.y)
        for i in range(4):
            c = Vector(fin.at(0.25 + 0.035 * i, 0.995, 1, 0))
            g.tube("Static wick", c, c + Vector((-0.026, 0, 0)), 0.0009, "Seal", 0.0006, 6)

    ventral = g.wing([(0.040, -0.640, 0.238, 0, 0.017), (0.15, -0.700, 0.200, 0, 0.0145), (0.255, -0.756, 0.160, 0, 0.0115), (0.278, -0.782, 0.120, 0, 0.0075), (0.284, -0.800, 0.080, 0, 0.0045)], skin, -1, "Ventral fin", None, True, [0.06 + 0.03 * i for i in range(7)])
    for face in (1, -1):
        keel = lambda z, u, gap, face=face: ventral.at(z, u, face, gap)
        seams(g, keel, [[(0.085, 0.66), (0.262, 0.66)], [(0.085, 0.66), (0.085, 0.985)], [(0.12, 0.05), (0.12, 0.66)], [(0.20, 0.05), (0.20, 0.66)]], 0.0026, dark)
        fasteners(g, keel, [(0.09 + 0.02 * i, 0.62) for i in range(9)], 0.0014)
        c = Vector(ventral.at(0.165, 0.30, face, 0.0012))
        g.tube("Squadron badge", c - Vector((0, face * 0.001, 0)), c + Vector((0, face * 0.0004, 0)), 0.020, "Training", n=28)
        g.tube("Squadron badge centre", c, c + Vector((0, face * 0.0008, 0)), 0.013, "Ice", n=24)
        g.side_text("KS 009", 0.095, (-0.742, c.y + face * 0.0042, -0.105), face, "ReaperDark")

    # Landing gear, down and locked, with its open bays, doors, links and lines.
    level = -0.405
    hub, r = Vector((0.505, 0, level + 0.052)), 0.052
    wheel(g, hub, r, 0.040)
    top = Vector((0.475, 0, -0.018))
    knee = Vector((0.500, 0, level + 0.150))
    g.tube("Nose leg", top, knee, 0.0150, "BatWhite", 0.0145, 20)
    g.tube("Oleo", knee, knee + Vector((0.003, 0, -0.034)), 0.0100, "Alloy", n=20)
    for q in (0.05, 0.45, 0.92):
        c = top.lerp(knee, q)
        g.torus("Leg collar", c, knee - top, 0.0158, 0.0026, "Steel", 22, 6)
    fork = knee + Vector((0.003, 0, -0.034))
    g.box("Fork crown", fork, (0.030, 0.060, 0.014), "BatWhite", 0.003)
    for d in (1, -1):
        g.line("Fork", [fork + Vector((0, d * 0.025, 0)), hub + Vector((0.004, d * 0.027, 0.035)), hub + Vector((0, d * 0.027, 0))], 0.0058, "BatWhite", 12)
        g.tube("Axle nut", hub + Vector((0, d * 0.026, 0)), hub + Vector((0, d * 0.034, 0)), 0.0085, "Bolt", n=6)
        g.line("Drag brace", [(0.375, d * 0.016, -0.030), (0.440, d * 0.014, -0.110), top.lerp(knee, 0.62) + Vector((0, d * 0.012, 0))], 0.0052, "Alloy", 10)
        g.line("Torque link", [knee + Vector((-0.012, d * 0.006, 0.010)), knee + Vector((-0.036, d * 0.005, -0.012)), fork + Vector((-0.010, d * 0.006, 0.002))], 0.0036, "Steel", 8)
        with placed(g, Matrix.Translation((0.48, d * 0.028, hull.point(0.48, down - 0.26)[2] + 0.002)) @ Matrix.Rotation(-d * 0.10, 4, "X")):
            g.box("Nose gear door", (0, 0, -0.027), (0.232, 0.0030, 0.054), skin, 0.0008)
            g.box("Door stiffener", (0, -d * 0.0026, -0.027), (0.210, 0.0024, 0.006), "Bay")
            for x in (-0.08, 0.0, 0.08):
                g.box("Door rib", (x, -d * 0.0026, -0.027), (0.006, 0.0024, 0.046), "Bay")
                g.tube("Door hinge", (x - 0.008, 0, 0.0), (x + 0.008, 0, 0.0), 0.0028, "Alloy", n=8)
    g.line("Brake hose", [top + Vector((-0.014, 0.006, -0.02)), top.lerp(knee, 0.4) + Vector((-0.020, 0.007, 0)), top.lerp(knee, 0.8) + Vector((-0.017, 0.008, 0)), hub + Vector((-0.012, 0.022, 0.030))], 0.0021, "Hose", 8)
    c = top.lerp(knee, 0.50)
    g.tube("Taxi light", c + Vector((0.012, 0, 0)), c + Vector((0.034, 0, -0.002)), 0.0150, "Alloy", 0.0175, 24)
    g.tube("Taxi light glass", c + Vector((0.033, 0, -0.002)), c + Vector((0.036, 0, -0.002)), 0.0155, "Frost", n=24)
    for d in (1, -1):
        hub = Vector((-0.170, d * 0.300, level + 0.060))
        wheel(g, hub, 0.060, 0.050, d, 8)
        for i, q in enumerate((0.030, 0.024)):  # brake stack
            g.tube("Brake disc", hub + Vector((0, -d * (0.022 + 0.004 * i), 0)), hub + Vector((0, -d * (0.0245 + 0.004 * i), 0)), q, "Titanium" if i else "Steel", n=28)
        g.box("Brake caliper", hub + Vector((0.020, -d * 0.026, 0.016)), (0.022, 0.012, 0.018), "Launcher", 0.002)
        a, b = Vector((-0.105, d * 0.052, -0.040)), hub + Vector((0.004, -d * 0.040, 0.014))
        way = (b - a).normalized()
        across = way.cross(Vector((1, 0, 0))).normalized()
        rings = []
        for q in range(9):  # a flat spring leg, thick at the root
            t = q / 8
            c = a.lerp(b, t) + Vector((0, d * 0.012 * sin(pi * t), 0))
            wide, deep = lerp(0.026, 0.0135, t), lerp(0.0105, 0.0062, t)
            rings.append([c + Vector((1, 0, 0)) * wide * cos(i * tau / 20) + across * deep * sin(i * tau / 20) for i in range(20)])
        g.loft("Main leg", rings, "BatWhite", True, d > 0)
        g.tube("Axle", b, hub + Vector((0, d * 0.008, 0)), 0.0085, "Steel", n=16)
        g.line("Retraction jack", [(-0.045, d * 0.050, -0.030), (-0.062, d * 0.085, -0.092), a.lerp(b, 0.42)], 0.0050, "Alloy", 10)
        g.line("Side brace", [(-0.225, d * 0.050, -0.030), (-0.195, d * 0.096, -0.108), a.lerp(b, 0.45)], 0.0044, "Alloy", 10)
        g.line("Brake line", [a + Vector((-0.020, 0, 0.004)), a.lerp(b, 0.3) + Vector((-0.024, d * 0.012, 0)), a.lerp(b, 0.7) + Vector((-0.017, d * 0.012, 0)), hub + Vector((-0.004, -d * 0.030, 0.022))], 0.0019, "Hose", 8)
        for q in (0.3, 0.7):
            g.torus("Line clamp", a.lerp(b, q) + Vector((-0.021 + 0.007 * (q > 0.5), d * 0.012, 0)), way, 0.0034, 0.0010, "Alloy", 10, 5)
        with placed(g, Matrix.Translation((-0.138, d * 0.079, -0.034)) @ Matrix.Rotation(d * 0.72, 4, "X")):
            g.box("Main gear door", (0, 0, -0.034), (0.208, 0.0032, 0.068), skin, 0.0008)
            for x in (-0.07, 0, 0.07):
                g.box("Door rib", (x, -d * 0.0028, -0.034), (0.006, 0.0026, 0.058), "Bay")
            g.box("Door stiffener", (0, -d * 0.0028, -0.034), (0.190, 0.0026, 0.006), "Bay")
        # What fills the wells: frames, a bottle and pipes.
        for x in (-0.205, -0.140, -0.075):
            g.box("Bay frame", (x, d * 0.052, -0.026), (0.0045, 0.052, 0.040), "BayRib")
        g.tube("Hydraulic bottle", (-0.215, d * 0.040, -0.014), (-0.165, d * 0.040, -0.014), 0.0085, "Training", n=16)
        for i in range(3):
            g.line("Bay pipe", [(-0.235, d * (0.030 + 0.007 * i), -0.010), (-0.14, d * (0.032 + 0.007 * i), -0.007), (-0.040, d * (0.030 + 0.007 * i), -0.010)], 0.0016, ("Alloy", "Wire", "Hose")[i], 6)
    for x in (0.39, 0.45, 0.555):
        g.box("Bay frame", (x, 0, -0.020), (0.004, 0.044, 0.026), "BayRib")
    for i in (-1, 0, 1):
        g.line("Bay pipe", [(0.37, 0.007 * i, -0.004), (0.47, 0.009 * i, -0.002), (0.59, 0.007 * i, -0.004)], 0.0015, ("Alloy", "Wire", "Hose")[i + 1], 6)


# The X-BAT's half planform: (distance from the middle, trailing edge, leading edge).
X_NOSE, X_TIP = 1.215, (1.835, -0.800)
X_REAR = [(0.0, -1.030), (0.190, -1.030), (0.300, -1.165), (0.690, -0.640), (1.785, -0.945), (1.835, -0.830)]


def x_edges(y):
    y = min(abs(y), X_TIP[0])
    front = X_NOSE if y < 0.022 else lerp(X_NOSE, X_TIP[1], (y - 0.022) / (X_TIP[0] - 0.022))
    for a, b in itertools.pairwise(X_REAR):
        if y <= b[0] + 1e-9:
            return lerp(a[1], b[1], (y - a[0]) / (b[0] - a[0])), front
    return X_REAR[-1][1], front


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def x_skin(x, y, side=1):
    """Height of the upper (1) or lower (-1) skin: a thin sharp-edged wing with a spine that swells to the engine."""
    d = abs(y)
    rear, front = x_edges(d)
    chord = max(1e-6, front - rear)
    u = max(0.0, min(1.0, (front - x) / chord))
    thin = lerp(0.060, 0.013, ease(d / 1.5)) * min(1, chord / 0.35)
    wing = thin * (4 * u * (1 - u)) ** 0.62
    if side < 0:
        return -0.004 - 0.45 * wing
    body = 0.046 * math.exp(-((d / 0.50) ** 4)) * ease((front - x) / 0.45) * ease((x - rear) / 0.16)
    wide = lerp(0.150, 0.215, ease((0.95 - x) / 1.0))
    high = 0.112 * ease((1.08 - x) / 0.95) - 0.012 * ease((-0.55 - x) / 0.5)
    spine = high * math.exp(-((d / wide) ** 2.7)) * ease((front - x) / 0.20)
    return 0.004 + wing + body + spine


def xbat(g):
    s = 1 / 3.243
    rng = random.Random(7)
    top = lambda x, y, gap=0: (x, y, x_skin(x, y, 1) + gap)
    under = lambda x, y, gap=0: (x, y, x_skin(x, y, -1) - gap)

    # The skin, as one closed shell.
    half = [0.022 * i / 2 for i in range(2)] + [0.022 + 0.0245 * i for i in range(0, 32)] + [0.80 + 0.052 * i for i in range(20)] + [1.785, 1.81, 1.835]
    half = sorted(set(round(v, 5) for v in half) | {0.19, 0.30, 0.69})
    columns = [-v for v in reversed(half[1:])] + half
    steps = 64
    verts, faces, paint = [], [], []
    for side in (1, -1):
        first = len(verts)
        for i, y in enumerate(columns):
            rear, front = x_edges(y)
            for j in range(steps + 1):
                t = 0.5 - 0.5 * cos(pi * j / steps)
                x = lerp(rear, front, t)
                verts.append((x, y, x_skin(x, y, side)))
                if i and j:
                    a = first + i * (steps + 1) + j
                    f = (a - steps - 2, a - steps - 1, a, a - 1)
                    faces.append(f if side > 0 else f[::-1])
                    ym = abs(columns[i] + columns[i - 1]) / 2
                    edge = (front - x) * 0.67  # the dark band follows the leading edge at an even width
                    paint.append("XEdge" if edge < 0.052 or ym > 1.775 else "CamoLight" if side > 0 else "XBelly")
    n = steps + 1
    size = len(columns) * n
    rim = list(range(n)) + list(range(2 * n - 1, size, n)) + list(range(size - 2, size - n - 1, -1)) + list(range(size - 2 * n, 0, -n))
    for a, b in zip(rim, rim[1:] + rim[:1]):
        faces.append((b, a, a + size, b + size))
        paint.append("XEdge")
    shell = g.mesh("Blended skin", verts, faces, "CamoLight", True)
    slots = ["CamoLight", "XEdge", "XBelly"]
    for name in slots[1:]:
        shell.data.materials.append(g.materials[name])
    for f, p in zip(shell.data.polygons, paint):
        f.material_index = slots.index(p)
        if f.index >= len(faces) - len(rim):
            f.use_smooth = False

    # Digital camouflage: square pixels from two octaves of noise, laid on the skin in runs.
    cell = 0.030
    coarse = {}

    def value(i, j, scale, seed):
        u, v = i / scale, j / scale
        a, b = math.floor(u), math.floor(v)
        pick = lambda p, q: coarse.setdefault((p, q, seed), random.Random(p * 7919 + q * 104729 + seed).random())
        fu, fv = ease(u - a), ease(v - b)
        return lerp(lerp(pick(a, b), pick(a + 1, b), fu), lerp(pick(a, b + 1), pick(a + 1, b + 1), fu), fv)

    drawn = BVHTree.FromPolygons(verts, faces)

    def on_skin(x, y, gap):  # the skin as its facets lie, which the hollows beside the engine need
        return (x, y, drawn.ray_cast(Vector((x, y, 2)), Vector((0, 0, -1)))[0].z + gap)

    def patch(surface, x0, x1, y0, y1):
        """One flat pixel, or a fine grid where the skin curves up through it."""
        flat = lambda nx, ny: [[surface(lerp(x0, x1, i / nx), lerp(y0, y1, j / ny), 0.0011) for i in range(nx + 1)] for j in range(ny + 1)]
        (a, b), (d, c) = flat(1, 1)
        rows = flat(4 * round((x1 - x0) / cell), 4)
        n, m = len(rows[0]) - 1, 4
        sunk = max(p[2] - lerp(lerp(a[2], b[2], i / n), lerp(d[2], c[2], i / n), j / m) for j, row in enumerate(rows) for i, p in enumerate(row))
        if sunk < 0.0007:
            return [a, b, c, d], [(0, 1, 2, 3)]
        return [p for row in rows for p in row], [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(m) for i in range(n)]

    def camo(surface, inside, tones, seed, flip):
        piles = {tone: Pile() for tone, _ in tones}
        for j in range(-62, 63):
            run = None
            for i in range(-42, 43):
                x, y = i * cell, j * cell
                noise = 0.62 * value(i, j, 7.0, seed) + 0.38 * value(i, j, 2.4, seed + 1)
                tone = next((name for name, level in tones if noise > level), None) if inside(x, y) and inside(x + cell, y + cell) and inside(x, y + cell) and inside(x + cell, y) else None
                if run and (tone != run[0] or i - run[1] >= 3):
                    q, quads = patch(surface, run[1] * cell, i * cell, y, y + cell)
                    piles[run[0]].add(q, [f[::-1] if flip else f for f in quads])
                    run = None
                if tone and not run:
                    run = (tone, i)
        for tone, pile in piles.items():
            pile.done(g, "Camouflage", tone, True, True)

    def on_top(x, y):
        rear, front = x_edges(y)
        return rear + 0.012 < x < front - 0.088 and abs(y) < 1.755 and not (abs(y) < 0.088 and -0.60 < x < 0.86)

    camo(on_skin, on_top, [("CamoDark", 0.655), ("CamoMid", 0.515)], 3, False)

    # The spine: dark serrated panels, the name, two flush vents and the round blister beside them.
    def panel(name, outline, color, lift, surface=top, flip=False):
        cx = sum(p[0] for p in outline) / len(outline)
        cy = sum(p[1] for p in outline) / len(outline)
        pile = Pile()
        m = 7
        for a, b in zip(outline, outline[1:] + outline[:1]):
            n = max(1, math.ceil(math.dist(a, b) / 0.03))
            for q in range(n):
                p0, p1 = (tuple(lerp(u, v, t / n) for u, v in zip(a, b)) for t in (q, q + 1))
                strip = [surface(lerp(cx, p[0], r / m), lerp(cy, p[1], r / m), lift) for r in range(m + 1) for p in (p0, p1)]
                pile.add(strip, [((2 * r, 2 * r + 2, 2 * r + 3, 2 * r + 1) if not flip else (2 * r + 1, 2 * r + 3, 2 * r + 2, 2 * r)) for r in range(m)])
        obj = pile.done(g, name, color, True, True)
        obj.data.update()
        if (sum(f.normal.z * f.area for f in obj.data.polygons) < 0) != flip:
            obj.data.flip_normals()

    spine = [(0.84, 0.030), (0.70, 0.080), (0.20, 0.080), (0.13, 0.052), (-0.02, 0.052), (-0.09, 0.080), (-0.50, 0.080), (-0.58, 0.030)]
    panel("Spine panel", spine + [(x, -y) for x, y in reversed(spine)], "XSpine", 0.0016)
    for x0, x1, w in ((0.66, 0.24, 0.044), (-0.14, -0.46, 0.044)):
        panel("Spine inset", [(x0 + 0.03, 0), (x0, w), (x1, w), (x1 - 0.03, 0), (x1, -w), (x0, -w)], "XEdge", 0.0024)
    stencil(g, top, "X-BAT", 0.455, 0, 0.250, "XText", True, -1.0, True, 0.0036)
    for x in (0.115, 0.0):
        c = Vector(top(x, 0, 0.0020))
        g.tube("Flush vent rim", c - Vector((0, 0, 0.003)), c + Vector((0, 0, 0.0012)), 0.043, "Steel", n=40)
        g.tube("Flush vent", c, c + Vector((0, 0, 0.0016)), 0.038, "MissileBlack", n=40)
        pile = Pile()
        for i in range(-7, 8):
            q = 0.005 * i
            w = math.sqrt(max(0, 0.0375**2 - q * q))
            for a, b in (((q - 0.0008, -w), (q + 0.0008, w)), ((-w, q - 0.0008), (w, q + 0.0008))):
                pile.add([c + Vector((u, v, 0.0021)) for u, v in ((a[0], a[1]), (b[0], a[1]), (b[0], b[1]), (a[0], b[1]))], [(0, 1, 2, 3)])
        pile.done(g, "Vent mesh", "Steel")
    c = Vector(top(-0.215, -0.135, 0))
    slope = (Vector(top(-0.275, -0.135)) - Vector(top(-0.155, -0.135))).normalized()
    turned_blister = [(c + slope * (0.085 * t) + Vector((0, 0, 0)), q) for t, q in ((-1.0, 0.02), (-0.8, 0.55), (-0.4, 0.9), (0.1, 1.0), (0.6, 0.75), (1.0, 0.15))]
    g.loft("Dorsal blister", [[p + Vector((0, 0.038 * q * cos(i * tau / 28), 0.026 * q * sin(i * tau / 28))) for i in range(28)] for p, q in turned_blister], "CamoLight", True, True)
    p, q = turned_blister[1]
    ring = [[p + Vector((dx, 0.038 * q * h * cos(i * tau / 28), 0.004 + 0.026 * q * h * sin(i * tau / 28))) for i in range(28)] for dx, h in ((0.006, 1.10), (0.012, 1.02), (0.004, 0.82), (-0.012, 0.74))]
    g.loft("Blister lip", ring, "Alloy", False, False)
    g.mesh("Blister throat", ring[-1], [tuple(range(28)), tuple(range(27, -1, -1))], "MissileBlack")

    # Joints: serrated panels, hinge lines, the wing fold and the edge treatment.
    def zigzag(x0, x1, y0, y1, teeth, deep):
        front = [(x1 + (deep if i % 2 else 0), lerp(y0, y1, i / (2 * teeth))) for i in range(2 * teeth + 1)]
        back = [(x0 - (deep if i % 2 else 0), lerp(y1, y0, i / (2 * teeth))) for i in range(2 * teeth + 1)]
        return front + back + [front[0]]

    for f in (1, -1):
        m = lambda path, f=f: [(x, f * y) for x, y in path]
        for surface in (top, under):
            hinge = lambda y: x_edges(y)[0] + 0.135
            seams(g, surface, [m([(hinge(y), y) for y in (0.80, 1.05, 1.30)]), m([(hinge(y), y) for y in (1.32, 1.50, 1.70)])], 0.0040, "XEdge")
            seams(g, surface, [m([(hinge(y), y), (x_edges(y)[0] + 0.004, y)]) for y in (0.80, 1.31, 1.70)], 0.0036, "XEdge")
            seams(g, surface, [m([(x_edges(1.02)[1] - 0.09, 1.02), (x_edges(1.02)[0] + 0.14, 1.02)])], 0.0050, "XEdge")  # the fold
            fasteners(g, surface, m([(lerp(x_edges(1.02)[1] - 0.10, x_edges(1.02)[0] + 0.15, i / 22), 1.02 + dy) for i in range(23) for dy in (-0.012, 0.012)]), 0.0022, "Bolt")
            band = [(x_edges(y)[1] - 0.0785, y) for y in (0.05, 0.30, 0.60, 0.90, 1.20, 1.50, 1.75)]
            seams(g, surface, [m(band)], 0.0028, "XSeam")
        seams(g, top, [m(zigzag(-0.02, 0.24, 0.20, 0.36, 2, 0.022)), m(zigzag(-0.42, -0.10, 0.24, 0.42, 3, 0.020)), m(zigzag(-0.40, -0.22, 0.56, 0.72, 2, 0.018)), m(zigzag(0.42, 0.62, 0.11, 0.23, 2, 0.018)), m(zigzag(-0.62, -0.48, 1.16, 1.30, 2, 0.014))], 0.0026, "XSeam")
        seams(g, top, [m([(0.86, 0.12), (0.30, 0.42), (-0.20, 0.56), (-0.62, 0.62), (-1.10, 0.31)]), m([(-0.62, 0.14), (-1.02, 0.17)]), m([(-0.70, 0.40), (-1.00, 0.27)])], 0.0026, "XSeam")
        fasteners(g, top, m([(lerp(-0.42, -0.10, i / 9), y) for y in (0.25, 0.41) for i in range(10)] + [(lerp(-0.02, 0.24, i / 8), y) for y in (0.21, 0.35) for i in range(9)]), 0.0020, "Bolt")
        for x, y in ((0.05, 0.47), (-0.52, 0.50), (-0.36, 0.86), (-0.50, 1.10)):  # small arrowhead stencils
            pile = Pile()
            pile.add([top(x + 0.017, f * y, 0.0022), top(x - 0.013, f * (y + 0.013), 0.0022), top(x - 0.013, f * (y - 0.013), 0.0022)], [(0, 1, 2) if f > 0 else (2, 1, 0)])
            pile.done(g, "Service arrow", "RedTag")
        c = Vector(top(x_edges(1.80)[1] - 0.040, f * 1.80, 0))
        g.ball("Tip light", c, (0.016, 0.006, 0.004), "Red" if f > 0 else "Jade", 14, 8)
        for i in range(5):
            y = 1.36 + 0.075 * i
            c = Vector((x_edges(y)[0] + 0.002, f * y, 0.001))
            g.tube("Static wick", c, c + Vector((-0.034, 0, 0)), 0.0012, "Seal", 0.0007, 6)
        for y in (0.95, 1.20, 1.45):  # elevon actuator humps, below
            x = x_edges(y)[0] + 0.140
            z = x_skin(x, y, -1)
            Hull(g, "Elevon actuator", [(x + 0.075 * t, 0.013 * r, 0.013 * r, 0.013 * r, z, 1, 1) for t, r in ((-1.0, 0.1), (-0.6, 0.8), (0.0, 1.0), (0.6, 0.7), (1.0, 0.1))], "XBelly", 3, 16, f * y)
    # Lettering along the edge of each boom, its feet to the edge, as on the prototype.
    for f in (1, -1):
        way = Vector((0.525, -0.39)).normalized() if f < 0 else Vector((-0.525, -0.39)).normalized()
        up = Vector((-way.y, way.x))
        c = Vector((-0.900, f * 0.495)) + up * 0.055
        k.letters(g, "HIVEMIND", 0.34, lambda a, b: top(c.x + way.x * a + up.x * b, c.y + way.y * a + up.y * b, 0.0024), "XSpine")
    for f, text in ((-1, "Shield AI"), (1, None)):
        cx, cy = -0.605, f * 1.405
        if text:
            k.letters(g, text, 0.180, lambda a, b: top(cx + b, cy - a, 0.0024), "XText")
        else:
            disc = lambda r, z: [top(cx + r * cos(i * tau / 40), cy + r * sin(i * tau / 40), z) for i in range(40)]
            for dx in (1, -1):
                g.mesh("Insignia bar", [top(cx + b, cy + dx * a, 0.0022) for a, b in ((0.036, -0.013), (0.086, -0.013), (0.086, 0.013), (0.036, 0.013))], [(0, 1, 2, 3) if dx < 0 else (3, 2, 1, 0)], "XText")
            g.mesh("Insignia disc", disc(0.043, 0.0026), [tuple(range(40))], "XText")
            star = [top(cx + r * cos(i * pi / 5), cy + r * sin(i * pi / 5), 0.0032) for i in range(10) for r in [0.041 if i % 2 == 0 else 0.0160]]
            g.mesh("Insignia star", star, [tuple(range(10))], "CamoDark")
    for obj in g.parts:
        if obj.name.startswith("Insignia"):
            obj.data.update()
            if obj.data.polygons[0].normal.z < 0:
                obj.data.flip_normals()

    # The belly: a deep keel that begins with the intake and holds a bay on each side of the engine.
    keel_rows = smooth_rows([
        # x, half width at the wing, half width at the bottom, depth
        (-1.050, 0.205, 0.120, 0.160), (-0.900, 0.265, 0.170, 0.186), (-0.660, 0.390, 0.300, 0.216), (-0.300, 0.480, 0.375, 0.236), (0.100, 0.490, 0.385, 0.240),
        (0.450, 0.440, 0.352, 0.232), (0.660, 0.375, 0.318, 0.214), (0.860, 0.312, 0.270, 0.186), (0.940, 0.285, 0.248, 0.172)], 6)
    bay_x, bay_y = (-0.600, 0.610), (0.078, 0.268)
    lip = lambda x: 0.105 * ease((x - 0.72) / 0.22)  # the lower lip sits behind the upper

    def section(x):
        a, b, deep = sample(keel_rows, x)
        z0 = -0.012
        pts = [(a, z0), (lerp(a, b, 0.30), z0 - deep * 0.34), (lerp(a, b, 0.62), z0 - deep * 0.68)]
        corner = 0.030
        pts += [(b + 0.006 - corner * (1 - cos(t)) * 0.9, z0 - deep + corner * (1 - sin(t))) for t in (0.25, 0.75, 1.15, pi / 2)]
        pts += [(bay_y[1], z0 - deep), (bay_y[0], z0 - deep), (0.0, z0 - deep)]
        return [(x - lip(x) * (z0 - z) / deep, y, z) for y, z in pts], deep

    xs = sorted({round(-1.05 + 0.045 * i, 4) for i in range(45)} | {*bay_x, 0.940})
    xs = [x for i, x in enumerate(xs) if x <= 0.940 and (i == 0 or x in bay_x or x == 0.940 or min(abs(x - b) for b in bay_x) > 0.012)]
    rows = []
    for x in xs:
        right, _ = section(x)
        rows.append([Vector(p) for p in right] + [Vector((p[0], -p[1], p[2])) for p in reversed(right[:-1])])
    m = len(rows[0])
    faces = []
    in_bay = lambda x: bay_x[0] - 1e-6 <= x <= bay_x[1] + 1e-6
    for j in range(len(xs) - 1):
        for i in range(m - 1):
            if in_bay(xs[j]) and in_bay(xs[j + 1]) and i in (7, m - 9):
                continue
            faces.append((j * m + i, j * m + i + 1, (j + 1) * m + i + 1, (j + 1) * m + i))
    keel = g.mesh("Keel", [p for row in rows for p in row], faces, "XBelly", True)
    keel.data.update()
    if sum(f.normal.z * f.area for f in keel.data.polygons) > 0:
        keel.data.flip_normals()
    keel.data.set_sharp_from_angle(angle=0.6)

    def side(x, t, gap, f=1):  # the keel's flank: t from the wing (0) down to the corner (1)
        a, b, deep = sample(keel_rows, x)
        return (x - lip(x) * t, f * (lerp(a, b, t * 0.92) + gap), -0.012 - deep * t)

    bottom = lambda x, y, gap=0: (x - lip(x), y, -0.012 - sample(keel_rows, x)[2] - gap)
    camo(lambda x, y, gap: bottom(x, y, gap), lambda x, y: -0.98 < x < 0.78 and abs(y) < sample(keel_rows, x)[1] - 0.03 and not (in_bay(x) and abs(abs(y) - 0.173) < 0.125), [("CamoMid", 0.56)], 11, True)
    for f in (1, -1):
        flank = lambda x, t, gap, f=f: side(x, t, gap, f)
        seams(g, flank, [[(x, 0.08), (x, 0.96)] for x in (0.70, 0.36, 0.02, -0.34, -0.70, -0.92)] + [[(-1.0, 0.45), (0.72, 0.45)]], 0.0026, "XSeam")
        hatch(g, flank, 0.42, 0.62, 0.55, 0.88, "XSeam", "Bolt", (5, 3), 0.12)
        hatch(g, flank, 0.08, 0.28, 0.10, 0.38, "XSeam", "Bolt", (5, 3), 0.12)
        hatch(g, flank, -0.28, -0.08, 0.55, 0.88, "XSeam", "Bolt", (5, 3), 0.12)
        hatch(g, flank, -0.62, -0.42, 0.10, 0.38, "XSeam", "Bolt", (5, 3), 0.12)
        stencil(g, flank, "X-BAT 001", 0.20, 0.60, 0.26, "XText", True, 1 / 0.24 * -1, f > 0, 0.0030)
        stencil(g, flank, "HIVEMIND", 0.20, 0.80, 0.17, "XText", True, 1 / 0.24 * -1, f > 0, 0.0030)
        fasteners(g, flank, [(lerp(-0.95, 0.70, i / 48), 0.05) for i in range(49)], 0.0018)
        pile = Pile()  # bleed louvres behind the intake
        for i in range(8):
            q = [Vector(flank(0.755 - 0.013 * i - dx, t, gap)) for dx, gap in ((0, 0.0005), (0.007, 0.0045)) for t in (0.18, 0.40)]
            pile.add(q, [(0, 1, 3, 2), (2, 3, 1, 0)])
        pile.done(g, "Bleed louvres", "XEdge")
    seams(g, bottom, [[(x, -sample(keel_rows, x)[1] + 0.02), (x, sample(keel_rows, x)[1] - 0.02)] for x in (0.70, -0.68, -0.90)], 0.0028, "XSeam")
    hatch(g, bottom, -0.86, -0.71, -0.115, 0.115, "XSeam", "Bolt", (5, 6))
    for x0, x1 in ((0.40, 0.58), (0.10, 0.34), (-0.24, 0.02), (-0.56, -0.30)):
        hatch(g, bottom, x0, x1, -0.058, 0.058, "XSeam", "Bolt", (6, 4), 0.12)
    blade(g, 0.665, 0.0, bottom(0.665, 0)[2], 0.040, 0.040, "XEdge", 0.5, False)
    blade(g, -0.945, 0.06, bottom(-0.945, 0)[2], 0.034, 0.034, "XEdge", 0.5, False)
    for f in (1, -1):  # the lugs the launch cradle holds
        for x in (0.635, -0.655):
            c = Vector(bottom(x, f * 0.175, 0))
            g.box("Cradle lug", c - Vector((0, 0, 0.006)), (0.046, 0.030, 0.014), "Titanium", 0.003)
            g.torus("Cradle eye", c - Vector((0, 0, 0.019)), (0, 1, 0), 0.0085, 0.0034, "Alloy", 20, 8)

    # Intake: a thin lip, the bump that turns the slow air aside, and a short duct to the fan.
    front = rows[-1]
    duct, mid = [front], Vector((0, 0, -0.105))
    for x, scale in ((0.930, 0.955), (0.880, 0.90), (0.820, 0.78), (0.750, 0.60)):
        ref = [Vector(p) for p in section(min(x, 0.94))[0]]
        ref = ref + [Vector((p.x, -p.y, p.z)) for p in reversed(ref[:-1])]
        duct.append([Vector((p.x - 0.006, p.y * scale, mid.z + (p.z - mid.z) * lerp(scale, 1, 0.45))) for p in ref])
    fan = 0.092
    turns = [math.atan2(p.z - mid.z, p.y) for p in duct[-1]]
    circle = [Vector((0.655, fan * cos(a), mid.z + fan * sin(a))) for a in turns]
    duct.append(circle)
    pile = Pile()
    pile.add([p for row in duct for p in row], [(j * m + i, j * m + (i + 1) % m, (j + 1) * m + (i + 1) % m, (j + 1) * m + i) for j in range(len(duct) - 1) for i in range(m)])
    pile.done(g, "Intake duct", "BayRib", True)
    g.mesh("Intake back", circle, [tuple(range(m)), tuple(range(m - 1, -1, -1))], "MissileBlack")
    g.line("Intake lip", [*front, front[0]], 0.0044, "XEdge", 8)
    g.ball("Boundary-layer bump", (0.895, 0, -0.012), (0.105, 0.120, 0.024), "XBelly", 40, 14)
    hub = Vector((0.664, 0, mid.z))
    for i in range(24):
        with placed(g, Matrix.Translation(hub) @ Matrix.Rotation(i * tau / 24, 4, "X") @ Matrix.Translation((0, 0, 0.016)) @ Matrix.Rotation(0.6, 4, "Z")):
            g.mesh("Fan blade", [(0, -0.004, 0), (0, 0.004, 0), (0.004, 0.0085, 0.073), (0.004, -0.0085, 0.073)], [(0, 1, 2, 3), (3, 2, 1, 0)], "Alloy")
    turned(g, "Fan spinner", [(0.036, 0.001), (0.022, 0.010), (0.0, 0.018)], "Ice", 24, hub)
    g.torus("Fan case", hub + Vector((0.004, 0, 0)), (1, 0, 0), fan, 0.0035, "Alloy", 40, 6)

    # Eyes: a faceted window under the chin and flush apertures along the edges.
    base = [(1.125, 0.0), (1.090, 0.032), (1.045, 0.038), (1.018, 0.0), (1.045, -0.038), (1.090, -0.032)]
    ring = [Vector(under(x, y, 0.0005)) for x, y in base]
    low = [Vector((lerp(p.x, 1.070, 0.42), p.y * 0.55, p.z - 0.021)) for p in ring]
    g.mesh("Sensor window", ring + low, [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)] + [tuple(range(6, 12))], "Gold")
    for a, b in list(zip(ring, ring[1:] + ring[:1])) + list(zip(low, low[1:] + low[:1])) + list(zip(ring, low)):
        g.tube("Window frame", a, b, 0.0022, "XEdge", n=6)
    for f in (1, -1):
        for x, y in ((0.60, 0.40), (-0.30, 1.20)):
            c = [(x_edges(y + d)[1] - e, f * (y + d)) for d, e in ((-0.05, 0.012), (0.05, 0.012), (0.05, 0.040), (-0.05, 0.040))]
            for surface in (top, under):
                q = [surface(*p, 0.0016) for p in c]
                g.mesh("Flush aperture", q, [(0, 1, 2, 3), (3, 2, 1, 0)], "Cobalt")

    # Weapon bays, open, each with one missile shape lowered on its trapeze.
    for f in (1, -1):
        y0, y1 = f * bay_y[0], f * bay_y[1]
        floor = bottom(0, 0)[2]
        roof = -0.075
        x0, x1 = bay_x
        inside = [x for x in xs if in_bay(x)]
        rim = [Vector(bottom(x, y0)) for x in inside] + [Vector(bottom(x, y1)) for x in reversed(inside)]
        up = [Vector((p.x, p.y, roof)) for p in rim]
        q = len(rim)
        liner = g.mesh("Bay liner", rim + up, [(i, (i + 1) % q, q + (i + 1) % q, q + i) for i in range(q)] + [tuple(range(q, 2 * q))], "Bay")
        liner.data.update()
        middle = Vector((0, (y0 + y1) / 2, (floor + roof) / 2))
        for face in liner.data.polygons:  # seen from inside
            if (Vector(face.center) - middle).dot(face.normal) > 0:
                face.flip()
        for i in range(12):
            x = lerp(x0 + 0.05, x1 - 0.05, i / 11)
            z = bottom(x, 0)[2]
            g.box("Bay frame", (x, (y0 + y1) / 2, roof - 0.004), (0.009, abs(y1 - y0), 0.010), "BayRib")
            for y in (y0 + f * 0.004, y1 - f * 0.004):
                g.box("Bay frame", (x, y, (roof + z) / 2 - 0.004), (0.009, 0.007, abs(roof - z) - 0.012), "BayRib")
        for i, (color, r) in enumerate((("Alloy", 0.0034), ("Wire", 0.0024), ("Hose", 0.0040), ("RedTag", 0.0022), ("Alloy", 0.0028))):
            y = lerp(y0, y1, 0.16 + 0.055 * i)
            g.line("Bay pipe", [(x0 + 0.02, y, roof - 0.012), (x0 + 0.30, y + f * 0.004, roof - 0.013), (0.1, y - f * 0.003, roof - 0.012), (x1 - 0.25, y + f * 0.004, roof - 0.013), (x1 - 0.02, y, roof - 0.012)], r, color, 8)
        for x, wide in ((-0.44, 0.09), (0.30, 0.12), (0.47, 0.07)):
            g.box("Avionics box", (x, lerp(y0, y1, 0.83), roof - 0.018), (wide, 0.040, 0.026), "Launcher", 0.002)
            for d in (-0.3, 0.3):
                g.tube("Connector", (x + wide * d, lerp(y0, y1, 0.83) - f * 0.020, roof - 0.018), (x + wide * d, lerp(y0, y1, 0.83) - f * 0.030, roof - 0.018), 0.0055, "Alloy", n=12)
        yc = (y0 + y1) / 2
        drop = floor - 0.034
        g.box("Launch rail", (0.02, yc, drop + 0.040), (0.62, 0.022, 0.020), "Launcher", 0.003)
        for x in (0.22, -0.20):
            for d in (1, -1):
                g.line("Trapeze arm", [(x + 0.085, yc + d * 0.016, roof - 0.010), (x, yc + d * 0.016, drop + 0.046)], 0.0050, "Alloy", 10)
            g.tube("Trapeze ram", (x - 0.10, yc, roof - 0.010), (x - 0.02, yc, drop + 0.050), 0.0075, "Titanium", 0.0045, 14)
            g.tube("Trapeze pin", (x, yc - 0.026, drop + 0.046), (x, yc + 0.026, drop + 0.046), 0.0060, "Bolt", n=12)
        with placed(g, Matrix.Translation((0.005, yc, drop)) @ Matrix.Scale(s, 4)):
            k.amraam(g)
        # Two doors a bay, with toothed ends, ribs, hinges and rams.
        for hinge, way in ((y0, -f), (y1, f)):
            wide = 0.094
            tilt = 1.36
            teeth = [(x0 + (0.0 if i % 2 else 0.026), wide * i / 4) for i in range(5)]
            nose = [(x1 - (0.0 if i % 2 else 0.026), wide * (4 - i) / 4) for i in range(5)]
            shape = teeth + nose
            nn = len(shape)
            with placed(g, Matrix.Translation((0, hinge, floor + 0.001)) @ Matrix.Rotation(way * (pi / 2 - tilt) * -1, 4, "X")):
                verts = [(x, way * t, -d) for t in (0.0, 0.0065) for x, d in shape]
                g.mesh("Bay door", verts, [tuple(range(nn)), tuple(range(2 * nn - 1, nn - 1, -1))] + [(i, (i + 1) % nn, nn + (i + 1) % nn, nn + i) for i in range(nn)] + [tuple(reversed((i, (i + 1) % nn, nn + (i + 1) % nn, nn + i))) for i in range(nn)], "XBelly")
                inner = -way * 0.0028
                g.box("Door liner", (0.005, inner * 0.6, -wide / 2), (1.12, 0.0020, wide * 0.80), "Bay")
                for i in range(9):
                    g.box("Door rib", (lerp(x0 + 0.07, x1 - 0.07, i / 8), inner, -wide / 2), (0.008, 0.0050, wide * 0.84), "BayRib")
                for d in (0.14, 0.86):
                    g.box("Door stringer", (0.005, inner, -wide * d), (1.13, 0.0050, 0.006), "BayRib")
                for i in range(5):
                    x = lerp(x0 + 0.08, x1 - 0.08, i / 4)
                    g.tube("Door hinge", (x - 0.022, 0, 0), (x + 0.022, 0, 0), 0.0050, "Alloy", n=10)
            for x in (-0.33, 0.35):
                a = Vector((x, hinge - way * 0.016, floor + 0.050))
                b = Vector((x, hinge - way * 0.004, floor - 0.040))
                g.tube("Door ram", a, b, 0.0050, "Titanium", 0.0034, 10)

    # Big stores outside, under the wings.
    for f in (1, -1):
        y = 0.830
        z = x_skin(-0.28, y, -1) + 0.004
        pylon(g, -0.02, -0.52, z, z - 0.070, f * y, 0.040, "XBelly", "XSeam")
        g.box("Ejector rack", (-0.27, f * y, z - 0.071), (0.36, 0.026, 0.012), "Launcher", 0.002)
        with placed(g, Matrix.Translation((-0.22, f * y, z - 0.078 - 0.170 * s)) @ Matrix.Scale(s, 4)):
            k.standoff(g)

    # Engine: the fairing, three rings of petals that steer the jet, the gold liner and the burner at the back of it.
    mid = Vector((0, 0, -0.012))
    turned(g, "Engine fairing", [(-0.80, 0.150), (-0.92, 0.176), (-1.02, 0.181), (-1.075, 0.178), (-1.078, 0.168)], "CamoMid", 64, mid, caps=False)
    for x in (-0.90, -0.985, -1.055):
        turned(g, "Engine band", [(x + 0.003, 0.1815 if x < -0.95 else 0.174), (x - 0.003, 0.1822 if x < -0.95 else 0.1758)], "XEdge", 64, mid, caps=False)
    petals = 15
    for name, stations, color, over, lift in (("Outer petal", ((-1.066, 0.171), (-1.15, 0.164), (-1.24, 0.150)), "Titanium", 0.88, 0.0035), ("Petal seal", ((-1.066, 0.1675), (-1.15, 0.160), (-1.225, 0.147)), "Launcher", 1.06, 0.0)):
        for i in range(petals):
            a = (i + (0.5 if name == "Petal seal" else 0)) * tau / petals
            half = tau / petals * over / 2
            outer = [[mid + Vector((x, (r + lift) * cos(a + half * t), (r + lift) * sin(a + half * t))) for t in (-1, -0.5, 0, 0.5, 1)] for x, r in stations]
            inner = [[mid + Vector((x, (r - 0.004) * cos(a + half * t), (r - 0.004) * sin(a + half * t))) for t in (-1, -0.5, 0, 0.5, 1)] for x, r in stations]
            g.loft(name, [o + n[::-1] for o, n in zip(outer, inner)], color, True, True)
            if name == "Outer petal":
                for t in (-0.62, 0.62):
                    p = [mid + Vector((x, (r + lift + 0.0015) * cos(a + half * t), (r + lift + 0.0015) * sin(a + half * t))) for x, r in stations]
                    g.line("Petal rib", p, 0.0018, "Launcher", 6)
                c = mid + Vector((-1.082, 0.177 * cos(a), 0.177 * sin(a)))
                g.tube("Petal link", c, c + Vector((-0.050, -0.004 * cos(a), -0.004 * sin(a))), 0.0038, "Alloy", 0.0030, 8)
    for i in range(petals):
        a = i * tau / petals
        half = tau / petals * 0.97 / 2
        strip = [[mid + Vector((x, r * cos(a + half * t), r * sin(a + half * t))) for t in (-1, 0, 1)] for x, r in ((-1.236, 0.1455), (-1.16, 0.128), (-1.085, 0.112), (-1.0, 0.130), (-0.86, 0.138))]
        obj = g.mesh("Inner petal", [p for row in strip for p in row], [(3 * j + q, 3 * j + q + 1, 3 * j + q + 4, 3 * j + q + 3) for j in range(4) for q in range(2)] + [(3 * j + q + 3, 3 * j + q + 4, 3 * j + q + 1, 3 * j + q) for j in range(4) for q in range(2)], "Liner")
    for r in (0.040, 0.075, 0.108):
        g.torus("Flame holder", mid + Vector((-0.90, 0, 0)), (1, 0, 0), r, 0.0045, "Burnt", 40, 6)
    for i in range(12):
        a = i * tau / 12
        g.tube("Flame-holder spoke", mid + Vector((-0.895, 0.022 * cos(a), 0.022 * sin(a))), mid + Vector((-0.895, 0.134 * cos(a), 0.134 * sin(a))), 0.0030, "Burnt", n=6)
    turned(g, "Turbine face", [(-0.868, 0.137), (-0.866, 0.0005)], "MissileBlack", 40, mid, caps=False)
    turned(g, "Tail cone", [(-0.868, 0.036), (-0.94, 0.022), (-0.985, 0.002)], "Titanium", 28, mid)


def vbat(g):
    s = 0.806  # units to a metre
    skin, shade, seam = "BatWhite", "BatShade", "BatSeam"
    down = 1.5 * pi
    # The nose pod, a neck, the payload bay and the long box of a body, nearly square with soft corners.
    nose = Hull(g, "Nose pod", [
        (0.640, 0.071, 0.071, 0.071, 0.000, 0.62, 0.62), (0.70, 0.076, 0.076, 0.076, 0, 0.60, 0.60), (0.84, 0.078, 0.078, 0.080, 0, 0.62, 0.62),
        (0.92, 0.076, 0.075, 0.078, 0, 0.70, 0.70), (0.965, 0.066, 0.063, 0.066, 0, 0.82, 0.82), (0.992, 0.044, 0.041, 0.043, 0, 0.94, 0.94), (1.003, 0.012, 0.011, 0.012, 0, 1, 1)], skin, 5, 64)
    bay = (0.115, 0.250, down - 5 * tau / 72, down + 5 * tau / 72, 0.030, "Bay")
    body = Hull(g, "Body", [
        (-0.470, 0.062, 0.066, 0.066, 0, 0.55, 0.55), (-0.400, 0.074, 0.078, 0.076, 0, 0.50, 0.50), (-0.300, 0.081, 0.082, 0.080, 0, 0.46, 0.46),
        (0.05, 0.081, 0.081, 0.080, 0, 0.44, 0.44), (0.30, 0.081, 0.081, 0.080, 0, 0.44, 0.44), (0.52, 0.080, 0.080, 0.080, 0, 0.46, 0.46), (0.600, 0.077, 0.077, 0.077, 0, 0.52, 0.52), (0.632, 0.071, 0.071, 0.071, 0, 0.60, 0.60)], skin, 5, 72, holes=[bay])
    pod = lambda x, a, gap: nose.point(x, a, gap)
    box = lambda x, a, gap: body.point(x, a, gap)
    whole = lambda x, a0=0.0, a1=tau, n=60: [(x, lerp(a0, a1, i / n)) for i in range(n + 1)]
    turned(g, "Nose joint", [(0.643, 0.070), (0.632, 0.066), (0.628, 0.070)], "Seal", 48, caps=False)
    seams(g, pod, [whole(x) for x in (0.655, 0.735, 0.905)], 0.0024, seam)
    seams(g, box, [whole(x) for x in (0.61, 0.505, 0.325, 0.075, -0.215, -0.395)], 0.0024, seam)
    seams(g, box, [[(-0.39, a), (0.60, a)] for a in (0.62, pi - 0.62, pi + 0.62, tau - 0.62)], 0.0018, seam)
    for x in (0.597, 0.338, 0.088, -0.228):
        fasteners(g, box, [(x, (i + 0.5) * tau / 28) for i in range(28)], 0.0019, "Bolt")
    fasteners(g, pod, [(x, (i + 0.5) * tau / 20) for x in (0.665, 0.893) for i in range(20)], 0.0017, "Bolt")

    # Raised payload hump, SATCOM fairing and antennas on the back.
    hump = Hull(g, "Payload hump", [(0.270, 0.044, 0.004, 0.02, 0.078, 0.6, 1), (0.310, 0.058, 0.024, 0.02, 0.078, 0.5, 1), (0.36, 0.061, 0.034, 0.02, 0.078, 0.45, 1), (0.50, 0.061, 0.034, 0.02, 0.078, 0.45, 1), (0.545, 0.057, 0.022, 0.02, 0.078, 0.5, 1), (0.585, 0.042, 0.003, 0.02, 0.077, 0.6, 1)], skin, 4, 48)
    top = lambda x, a, gap: hump.point(x, a, gap)
    hatch(g, top, 0.365, 0.495, 0.55, pi - 0.55, seam, "Bolt", (6, 6))
    seams(g, top, [[(x, lerp(0.1, pi - 0.1, i / 20)) for i in range(21)] for x in (0.335, 0.525)], 0.0020, seam)
    ridge = Hull(g, "Satellite antenna", [(-0.050, 0.020, 0.003, 0.01, 0.079, 0.8, 1), (0.00, 0.034, 0.014, 0.01, 0.079, 0.8, 1), (0.10, 0.036, 0.016, 0.01, 0.079, 0.8, 1), (0.17, 0.030, 0.012, 0.01, 0.079, 0.8, 1), (0.205, 0.014, 0.002, 0.01, 0.079, 0.9, 1)], "Ice", 4, 32)
    fasteners(g, lambda x, a, gap: ridge.point(x, a, gap), [(x, a) for x in (-0.01, 0.05, 0.11, 0.16) for a in (0.35, pi - 0.35)], 0.0018)
    for x, h, c in ((0.232, 0.045, 0.024), (-0.085, 0.040, 0.022)):
        blade(g, x, 0, body.point(x, pi / 2)[2], h, c, "Ice", 0.35)
    for x, y in ((0.262, 0.028), (0.262, -0.028)):
        g.tube("GPS puck", (x, y, body.point(x, pi / 2)[2] - 0.002), (x, y, body.point(x, pi / 2)[2] + 0.006), 0.013, "Ice", 0.011, 22)

    # Sides: grilles, ports, latches and stencils.
    for side in (0, pi):
        f = 1 if side == 0 else -1
        at = lambda a, side=side, f=f: side + f * a
        order = lambda a, b: (min(at(a), at(b)), max(at(a), at(b)))
        for x0, n, a0, a1, in ((0.335, 9, -0.30, 0.10), (0.520, 5, 0.12, 0.36), (-0.375, 6, -0.18, 0.24)):
            pile = Pile()
            for i in range(n):
                x = x0 + 0.0125 * i
                q = [Vector(body.point(x + dx, at(a), gap)) for dx, gap in ((0, 0.0004), (0.0078, 0.0040)) for a in (a0, (a0 + a1) / 2, a1)]
                pile.add(q, [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 1, 0), (4, 5, 2, 1)])
            pile.done(g, "Cooling grille", "Seal")
            hatch(g, box, x0 - 0.010, x0 + 0.0125 * n + 0.006, *order(a0 - 0.05, a1 + 0.05), seam, "Bolt", (4, 2), 0.05, 0.0016, r=0.0015)
        for x, a, r in ((0.285, 0.12, 0.0120), (0.285, -0.16, 0.0120), (0.555, -0.10, 0.0085)):
            p, n = k.normal(box, x, at(a))
            g.tube("Service port rim", p - 0.002 * n, p + 0.0022 * n, r * 1.25, "Steel", n=24)
            g.tube("Service port", p, p + 0.0030 * n, r, "MissileBlack", n=24)
        fasteners(g, box, [(0.185 + 0.016 * i, at(0.13)) for i in range(5)] + [(0.185 + 0.016 * i, at(-0.13)) for i in range(5)], 0.0024, "Seal")
        hatch(g, box, 0.415, 0.500, *order(0.16, 0.42), seam, "Bolt", (3, 3))
        flank = body.flank(f)
        stencil(g, flank, "V-BAT", 0.005, 0.030, 0.140, "Seal", True, 1.0, f > 0, 0.0016)
        stencil(g, flank, "SHIELD AI", 0.010, 0.002, 0.090, "BatSeam", True, 1.0, f > 0, 0.0016)
        stencil(g, flank, "INERT STORES", 0.200, -0.050, 0.070, "Training", True, 1.0, f > 0, 0.0016)
        for x in (0.70, 0.83):
            hatch(g, pod, x, x + 0.055, *order(-0.22, 0.22), seam, "Bolt", (3, 3))
        p, n = k.normal(pod, 0.80, at(0.40))
        g.box("Nose latch", p + 0.0015 * n, (0.030, 0.006, 0.010), "Steel", 0.001)
        p = Vector(nose.point(0.935, at(0.05), 0))
        g.ball("Forward camera", p, (0.013, 0.008, 0.013), "Cobalt", 18, 10)
        # Small blisters and a blade low on the flank, as on the side photographs.
        p = Vector(body.point(0.475, at(-0.44), 0))
        g.ball("Flank blister", p, (0.030, 0.012, 0.014), skin, 22, 10)
        g.ball("Flank lens", p + Vector((0.016, f * 0.008, -0.002)), (0.010, 0.008, 0.008), "Lens", 16, 8)

    # Turret under the nose, a second small ball, and the belly's fittings.
    turret(g, (0.805, 0, -0.118), 0.056, "Ice", 0.35, 0.016)
    g.patch("Turret footing", lambda u, v: nose.point(lerp(0.875, 0.735, v), down + lerp(-0.62, 0.62, u), 0.0016), shade, 12, 8, True)
    hatch(g, pod, 0.735, 0.875, down - 0.62, down + 0.62, seam, "Bolt", (6, 6), 0.08)
    belly = lambda x: body.point(x, down)[2]
    g.tube("Landing camera ring", (0.395, 0, belly(0.395) + 0.003), (0.395, 0, belly(0.395) - 0.005), 0.022, "Seal", n=28)
    g.ball("Landing camera", (0.395, 0, belly(0.395) - 0.004), (0.016, 0.016, 0.012), "LensBlue", 22, 10)
    blade(g, 0.320, 0, belly(0.32), 0.060, 0.026, "Ice", 0.2, False)
    blade(g, 0.040, 0.030, belly(0.04), 0.044, 0.022, "Ice", 0.35, False)
    blade(g, 0.040, -0.030, belly(0.04), 0.044, 0.022, "Ice", 0.35, False)
    for x0, x1 in ((0.44, 0.565), (-0.11, 0.015), (-0.34, -0.245)):
        hatch(g, box, x0, x1, down - 0.62, down + 0.62, seam, "Bolt", (6, 5), 0.10)
    for i in range(5):  # laser altimeter and drains
        g.tube("Belly drain", (-0.16 + 0.018 * i, 0.028, belly(-0.16) + 0.002), (-0.16 + 0.018 * i, 0.028, belly(-0.16) - 0.0035), 0.0032, "Steel", n=10)
    for y in (-0.014, 0.014):
        g.tube("Altimeter", (-0.200, y, belly(-0.20) + 0.002), (-0.200, y, belly(-0.20) - 0.004), 0.0095, "Seal", n=18)
        g.ball("Altimeter lens", (-0.200, y, belly(-0.20) - 0.004), (0.0065, 0.0065, 0.0025), "Lens", 14, 8)
    # The open belly bay shows its electronics.
    for x in (0.135, 0.180, 0.225):
        g.box("Circuit card", (x, 0, -0.058), (0.030, 0.046, 0.005), "Lens")
        for dx, dy in ((-0.008, -0.012), (0.007, 0.010), (0.0, -0.002)):
            g.box("Chip", (x + dx, dy, -0.0615), (0.009, 0.010, 0.003), "MissileBlack")
    for y in (-0.028, 0.028):
        g.line("Loom", [(0.120, y, -0.056), (0.18, y * 1.05, -0.060), (0.246, y, -0.056)], 0.0022, "Wire", 6)
    for f in (1, -1):
        with placed(g, Matrix.Translation((0.1825, f * 0.036, belly(0.18) + 0.001)) @ Matrix.Rotation(f * 0.42, 4, "X")):
            g.box("Bay door", (0, 0, -0.020), (0.130, 0.0026, 0.040), skin, 0.0006)
            for x in (-0.045, 0, 0.045):
                g.box("Door rib", (x, -f * 0.0022, -0.020), (0.004, 0.0022, 0.034), "BayRib")

    # Wing: square-cut, with flaperons, winglets, booms and two pylons a side.
    wing_rows = [(0.055, -0.100, 0.262, 0.030, 0.034), (0.20, -0.103, 0.252, 0.031, 0.032), (0.80, -0.113, 0.222, 0.036, 0.027), (1.40, -0.124, 0.192, 0.041, 0.022), (1.500, -0.128, 0.182, 0.042, 0.019), (1.522, -0.140, 0.150, 0.042, 0.012)]
    for f in (1, -1):
        w = g.wing(wing_rows, skin, f, "Wing", None, borders=[0.06 + 0.036 * i for i in range(40)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            seams(g, on, [[(0.13, 0.74), (1.44, 0.74)]], 0.0036, "Seal", 0.0012, 0.05)
            seams(g, on, [[(y, 0.74), (y, 0.985)] for y in (0.13, 0.76, 0.78, 1.44)], 0.0030, "Seal")
            seams(g, on, [[(0.10, 0.12), (1.47, 0.12)]] + [[(y, 0.02), (y, 0.74)] for y in (0.24, 0.62, 1.02, 1.30)], 0.0018, seam, 0.0010, 0.05)
            fasteners(g, on, [(0.12 + 0.042 * i, u) for u in (0.15, 0.70) for i in range(32)], 0.0016, "Bolt", 0.0011)
            hatch(g, on, 0.66, 0.76, 0.30, 0.56, seam, "Bolt", (4, 3), 0.12, 0.0018, r=0.0015)
            hatch(g, on, 1.08, 1.18, 0.30, 0.56, seam, "Bolt", (4, 3), 0.12, 0.0018, r=0.0015)
            for y in (0.28, 0.62, 0.92, 1.30):  # flaperon hinges
                w.stripe(y - 0.010, y + 0.010, 0.69, 0.80, "Pewter", face, 0.0030, "Hinge")
        for y in (0.45, 1.11):
            c = Vector(w.at(y, 0.72, -1, 0))
            Hull(g, "Servo fairing", [(c.x + 0.060 * t, 0.011 * r, 0.011 * r, 0.011 * r, c.z, 1, 1) for t, r in ((-1.0, 0.1), (-0.6, 0.8), (0, 1), (0.6, 0.7), (1.0, 0.1))], shade, 3, 16, f * y)
            g.tube("Servo rod", c + Vector((-0.030, 0, -0.012)), Vector(w.at(y, 0.90, -1, 0.004)), 0.0022, "Alloy", n=8)
        if f > 0:
            g.logo(w, 1.10, 0.30)
        else:
            g.logo(w, 1.12, 0.24, "V-BAT", icon=False)
        # Winglets turned down and out, with lights in their roots.
        with placed(g, Matrix.Translation((0, f * 1.505, 0.042)) @ Matrix.Rotation(-f * 0.35, 4, "X")):
            plate(g, "Winglet", [(-0.135, 0.0), (-0.215, 0.118), (-0.300, 0.128), (-0.318, 0.0)], 0.012, skin, 0.22)
        c = Vector(w.at(1.512, 0.20, 1, 0))
        g.ball("Navigation light", c + Vector((0, f * 0.008, 0)), (0.020, 0.009, 0.008), "Red" if f > 0 else "Jade", 18, 10)
        # An air-data boom on one side and a short antenna on the other.
        c = Vector(w.at(0.80, 0.0, 1, 0))
        long = 0.185 if f > 0 else 0.060
        g.tube("Wing boom", c + Vector((-0.030, 0, -0.002)), c + Vector((long * 0.6, 0, 0)), 0.0052, "Ice", 0.0042, 14)
        g.tube("Wing probe", c + Vector((long * 0.6, 0, 0)), c + Vector((long, 0, 0)), 0.0034, "Alloy", 0.0014, 12)
        if f > 0:
            g.box("Vane", c + Vector((long * 0.55, 0, 0.014)), (0.022, 0.0014, 0.012), "Seal")
        saddle = g.wing([(0.0, -0.075, 0.310, 0.046, 0.045), (0.075, -0.080, 0.300, 0.040, 0.041), (0.125, -0.092, 0.272, 0.034, 0.0355)], shade, f, "Wing saddle")
        fasteners(g, lambda y, u, gap: saddle.at(y, u, 1, gap), [(0.105, 0.08 + 0.085 * i) for i in range(11)], 0.0020)
        for y in (0.335, 0.520):
            z = w.at(y, 0.4, -1, 0)[2] + 0.003
            pylon(g, -0.130, -0.300, z, z - 0.040, f * y, 0.020, shade, seam)
            g.box("Micro rack", (-0.215, f * y, z - 0.0405), (0.130, 0.014, 0.008), "Launcher", 0.001)
            with placed(g, Matrix.Translation((-0.195, f * y, z - 0.047 - 0.042 * s)) @ Matrix.Scale(s, 4)):
                k.micro(g)

    # The engine sits bare between the body and the duct: two finned cylinders, carburettor, plugs, belts and looms.
    turned(g, "Engine mount", [(-0.462, 0.058), (-0.476, 0.062), (-0.482, 0.050)], "Launcher", 32)
    for a in range(4):
        q = pi / 4 + a * pi / 2
        g.tube("Mount stud", (-0.470, 0.046 * cos(q), 0.046 * sin(q)), (-0.530, 0.040 * cos(q), 0.040 * sin(q)), 0.0045, "Alloy", n=10)
    turned(g, "Crankcase", [(-0.495, 0.030), (-0.500, 0.044), (-0.565, 0.046), (-0.590, 0.038), (-0.610, 0.026)], "Titanium", 28)
    for f in (1, -1):
        for i in range(9):
            r = 0.031 - 0.0012 * abs(i - 4)
            g.tube("Cylinder fin", (-0.532, f * (0.046 + 0.0062 * i), 0.006), (-0.532, f * (0.0485 + 0.0062 * i), 0.006), r, "MissileBlack", n=22)
        g.tube("Cylinder", (-0.532, f * 0.040, 0.006), (-0.532, f * 0.104, 0.006), 0.022, "Launcher", n=20)
        g.tube("Cylinder head", (-0.532, f * 0.100, 0.006), (-0.532, f * 0.113, 0.006), 0.026, "Alloy", 0.020, 20)
        g.tube("Spark plug", (-0.526, f * 0.112, 0.008), (-0.526, f * 0.130, 0.010), 0.0055, "Ice", 0.0040, 12)
        g.line("Ignition lead", k.curve([(-0.526, f * 0.129, 0.010), (-0.505, f * 0.126, 0.030), (-0.480, f * 0.090, 0.050), (-0.468, f * 0.040, 0.052)]), 0.0030, "RedTag", 8)
        g.line("Fuel line", [(-0.470, f * 0.030, -0.040), (-0.505, f * 0.045, -0.058), (-0.545, f * 0.030, -0.052)], 0.0028, "Hose", 8)
        # Copper exhausts: a tight header, then a long tuned pipe that swells and runs forward to a point.
        header = [(-0.545, f * 0.074, -0.020), (-0.560, f * 0.092, -0.052), (-0.535, f * 0.112, -0.066), (-0.500, f * 0.116, -0.052), (-0.455, f * 0.110, -0.038)]
        g.line("Exhaust header", k.curve(header), 0.0120, "CopperPipe", 16)
        for p, q in ((header[1], header[2]), (header[3], header[4])):
            g.torus("Header clamp", p, Vector(q) - Vector(p), 0.0135, 0.0022, "Alloy", 18, 6)
        path = [(-0.455, 0.0125), (-0.38, 0.0160), (-0.28, 0.0225), (-0.17, 0.0250), (-0.06, 0.0190), (0.04, 0.0105), (0.115, 0.0062), (0.150, 0.0058)]
        rings = []
        for x, r in smooth_rows(path, 4):
            t = (x + 0.455) / 0.605
            c = Vector((x, f * (0.110 - 0.004 * t), -0.038 + 0.012 * t))
            rings.append([c + Vector((0, r * cos(i * tau / 24), r * sin(i * tau / 24))) for i in range(24)])
        g.loft("Tuned exhaust", rings, "CopperPipe", True, False)
        for x in (-0.33, -0.09):
            g.torus("Exhaust weld", (x, f * (0.110 - 0.004 * (x + 0.455) / 0.605), -0.038 + 0.012 * (x + 0.455) / 0.605), (1, 0, 0), 0.0200 if x < -0.2 else 0.0212, 0.0012, "CopperDark", 24, 5)
        g.tube("Exhaust tip", (0.146, f * 0.106, -0.026), (0.1505, f * 0.106, -0.026), 0.0050, "MissileBlack", n=14)
        for x in (-0.36, -0.04):
            g.box("Exhaust bracket", (x, f * 0.092, -0.034), (0.012, 0.026, 0.004), "Alloy")
    g.box("Carburettor", (-0.520, 0, 0.060), (0.046, 0.038, 0.030), "Alloy", 0.004)
    g.tube("Air filter", (-0.495, 0, 0.066), (-0.470, 0, 0.066), 0.020, "RedTag", n=24)
    g.tube("Throttle servo", (-0.550, 0.026, 0.060), (-0.550, 0.044, 0.060), 0.010, "MissileBlack", n=14)
    g.box("Ignition box", (-0.500, 0, -0.060), (0.055, 0.046, 0.024), "MissileBlack", 0.003)
    g.torus("Drive belt", (-0.606, 0, 0), (1, 0, 0), 0.034, 0.005, "Tyre", 32, 6)

    # Struts to the duct, the duct with its rolled lip and ribs, the hub, fan and stators.
    radius = 0.318
    x0, x1 = -0.605, -0.880
    rim = [(x0 + 0.014, radius - 0.006), (x0 + 0.020, radius + 0.004), (x0 + 0.012, radius + 0.016), (x0 - 0.02, radius + 0.022), (x0 - 0.10, radius + 0.022), (x1 + 0.02, radius + 0.012), (x1, radius + 0.004), (x1, radius - 0.002), (x1 + 0.05, radius - 0.006), (x0 - 0.06, radius - 0.010)]
    turned_ring = [[(x, r * cos(i * tau / 96), r * sin(i * tau / 96)) for i in range(96)] for x, r in rim]
    g.loft("Duct", turned_ring, skin, False, False, True)
    turned(g, "Duct liner", [(x0 - 0.045, radius - 0.0102), (x0 - 0.125, radius - 0.0095)], "Seal", 96, caps=False).data.flip_normals()
    outside = lambda x, a, gap: (x, (sample([(-0.880, radius + 0.004), (-0.860, radius + 0.012), (-0.705, radius + 0.022), (-0.625, radius + 0.022)], x)[0] + gap) * cos(a), (sample([(-0.880, radius + 0.004), (-0.860, radius + 0.012), (-0.705, radius + 0.022), (-0.625, radius + 0.022)], x)[0] + gap) * sin(a))
    seams(g, outside, [whole(x, n=96) for x in (-0.640, -0.850)] + [[(-0.862, i * tau / 8 + 0.2), (-0.630, i * tau / 8 + 0.2)] for i in range(8)], 0.0024, seam)
    fasteners(g, outside, [(x, i * tau / 48) for x in (-0.648, -0.842) for i in range(48)], 0.0020)
    for i in range(4):
        hatch(g, outside, -0.80, -0.72, i * pi / 2 + 0.55, i * pi / 2 + 0.82, seam, "Bolt", (3, 4))
    for i in range(4):
        a = pi / 4 + i * pi / 2
        c, d = cos(a), sin(a)
        # An airfoil strut from the body's corner to the lip, and a carbon rod behind it.
        root, tip = Vector((-0.330, 0.074 * c * 1.3, 0.074 * d * 1.3)), Vector((-0.640, (radius + 0.010) * c, (radius + 0.010) * d))
        axis = (tip - root).normalized()
        chordwise = Vector((1, 0, 0)) - axis * axis.x
        chordwise.normalize()
        thickwise = axis.cross(chordwise)
        rings = []
        for t, chord in ((0, 0.052), (0.5, 0.038), (1, 0.046)):
            p = root.lerp(tip, t)
            rings.append([p + chordwise * chord * 0.5 * cos(q * tau / 20) + thickwise * chord * 0.17 * sin(q * tau / 20) for q in range(20)])
        g.loft("Duct strut", rings, skin, True, False)
        g.torus("Strut boot", root.lerp(tip, 0.05), axis, 0.018, 0.004, shade, 20, 6)
        g.box("Strut foot", tip, (0.060, 0.020, 0.020), shade, 0.004)
        stator = [(0.050, -0.755, 0.075, 0, 0.012), (0.18, -0.760, 0.066, 0, 0.009), (radius - 0.008, -0.765, 0.062, 0, 0.008)]
        blade_ = g.wing(stator, shade, 1, "Stator")
        blade_.obj.data.transform(Matrix.Rotation(a, 4, "X"))
    turned(g, "Hub", [(-0.625, 0.020), (-0.640, 0.046), (-0.665, 0.054)], "Launcher", 32)
    turned(g, "Stator hub", [(-0.735, 0.052), (-0.850, 0.048), (-0.905, 0.030), (-0.935, 0.004)], shade, 32)
    g.prop((-0.695, 0, 0), radius - 0.016, "X", 1, 5, offset=0.28)

    # Four big vanes in the outflow steer it; carbon tripods carry it when it stands.
    for i in range(4):
        turn = Matrix.Rotation(i * pi / 2, 4, "X")
        with placed(g, turn):
            for y0, y1 in ((0.052, radius + 0.012),):
                vane = g.wing([(y0, -0.862, 0.172, 0, 0.017), ((y0 + y1) / 2, -0.862, 0.172, 0, 0.017), (y1, -0.862, 0.172, 0, 0.015)], shade, 1, "Steering vane", None)
                on = lambda y, u, gap, face=1: vane.at(y, u, face, gap)
                for face in (1, -1):
                    seams(g, lambda y, u, gap, face=face: vane.at(y, u, face, gap), [[(y0 + 0.02, 0.30), (y1 - 0.02, 0.30)], [(0.19, 0.03), (0.19, 0.97)]], 0.0022, seam)
                    fasteners(g, lambda y, u, gap, face=face: vane.at(y, u, face, gap), [(y0 + 0.02 + 0.03 * j, 0.36) for j in range(9)], 0.0018)
            g.tube("Vane shaft", (-0.905, 0.040, 0), (-0.905, radius + 0.026, 0), 0.0055, "Alloy", n=12)
            g.box("Vane servo", (-0.868, radius + 0.022, 0.0), (0.052, 0.022, 0.030), "Launcher", 0.003)
            g.tube("Servo horn", (-0.892, radius + 0.034, 0.004), (-0.916, radius + 0.024, 0.016), 0.0030, "Alloy", n=8)
        with placed(g, Matrix.Rotation(pi / 4 + i * pi / 2, 4, "X")):
            foot = Vector((-1.300, 0.690, 0))
            for base in ((-0.640, radius + 0.020, 0.0), (-0.862, radius + 0.004, 0.105), (-0.862, radius + 0.004, -0.105)):
                a = Vector(base)
                g.tube("Carbon leg", a, foot, 0.0092 if base[2] == 0 else 0.0072, "Weave", 0.0072 if base[2] == 0 else 0.0060, 14)
                g.tube("Leg socket", a, a.lerp(foot, 0.07), 0.0128, "Alloy", 0.0105, 14)
                g.tube("Leg ferrule", a.lerp(foot, 0.95), foot, 0.0095, "Alloy", 0.0100, 14)
                g.box("Leg bracket", a, (0.040, 0.016, 0.026), shade, 0.003)
            g.ball("Foot joint", foot, (0.017, 0.017, 0.017), "Alloy", 18, 10)
            g.tube("Foot shock", foot, foot + Vector((-0.036, 0.004, 0)), 0.0085, "Steel", n=14)
            g.tube("Foot pad", foot + Vector((-0.034, 0.004, 0)), foot + Vector((-0.048, 0.004, 0)), 0.026, "Tyre", 0.029, 24)
