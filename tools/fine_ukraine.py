"""Detailed builders for the Ukrainian aircraft. Measured in metres from drawings and photographs, then scaled to hangar units.
Exterior art only: they carry nothing."""

from math import acos, cos, pi, sin

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import DOWN, Hull, both_sides, drawn, fasteners, hatch, joints, leg, on_wing, panelled, plate, round_seams, rounded, seams, stack, stencil, tip_light, turned, turret, wicks, wing_text
from fleet_geometry import lerp, sample

PALETTE = {
    "FlagBlue": "2f62b5", "FlagYellow": "e3bd3a",
    "LiuSkin": "9da3a7", "LiuSeam": "5f676c", "LiuDark": "31373b", "LiuLeg": "50585d", "LiuTape": "b4babd",
    "FireSkin": "8b9195", "FireSeam": "545b60", "FireDark": "2b3034",
    "RamSkin": "a7adb0", "RamSeam": "687075", "RamTape": "a98f5e", "RamGreen": "3f7a44", "RamOrange": "d2743a",
    "LelSkin": "adb3b6", "LelSeam": "6f777b", "LelInk": "33383c",
    "ShaSkin": "a3a9ac", "ShaSeam": "656d71", "ShaRed": "b23a34", "ShaTooth": "d5d8d6",
    "VamBody": "343a40", "VamPlate": "272c31", "VamTube": "3f464c", "VamPack": "7c8388", "VamMetal": "596167",
}
UKRAINE = ("FlagBlue", "FlagYellow")


def liutyi(g):
    s, nose = 4.05 / 6.78, 2.55
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark, legs = "LiuSkin", "LiuSeam", "LiuDark", "LiuLeg"
    # A broad, flat-bellied body that droops to its nose and ends in a round engine bay.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.02, -0.10, -0.15, -0.125, 1, 1), (0.03, 0.09, -0.045, -0.185, -0.12, 1, 1), (0.10, 0.165, 0.010, -0.210, -0.115, 1, 0.95), (0.28, 0.255, 0.085, -0.232, -0.105, 1, 0.86), (0.60, 0.325, 0.185, -0.238, -0.095, 0.98, 0.78),
        (0.95, 0.360, 0.262, -0.228, -0.085, 0.96, 0.74), (1.48, 0.375, 0.325, -0.205, -0.070, 0.94, 0.72), (2.00, 0.370, 0.355, -0.185, -0.055, 0.94, 0.72), (2.50, 0.350, 0.367, -0.170, -0.040, 0.95, 0.76), (2.80, 0.325, 0.363, -0.160, -0.020, 0.97, 0.82), (2.98, 0.300, 0.345, -0.150, 0.000, 1, 0.88), (3.03, 0.275, 0.320, -0.135, 0.010, 1, 0.92)]), skin, 5, 80)
    body = hull.point
    k.second_paint(g, hull.obj, "MissileBlack", lambda c: c.x < X(3.0299))
    round_seams(g, hull, [X(2.56)], seam, bolts=44)
    round_seams(g, hull, [X(1.50)], seam, 0.10, pi - 0.10, 26)
    round_seams(g, hull, [X(d) for d in (0.62, 1.30, 1.98)], seam, pi + 0.08, 2 * pi - 0.08, 30)
    seams(g, body, [[(X(0.10), a), (X(2.98), a)] for a in (-0.05, pi + 0.05)], 0.0022, seam)
    fasteners(g, body, [(X(lerp(0.2, 2.95, i / 80)), a) for i in range(81) for a in (-0.12, pi + 0.12)], 0.0015)
    # The long cover over the nose, with its rounded front, and a second behind it.
    edge = k.curve([(X(0.33), pi / 2, 0), (X(0.36), 1.02, 0), (X(0.52), 0.58, 0), (X(0.84), 0.40, 0), (X(1.18), 0.40, 0), (X(1.34), 0.62, 0), (X(1.42), 1.00, 0), (X(1.44), pi / 2, 0)], 6)
    seams(g, body, [[(p.x, p.y) for p in edge], [(p.x, pi - p.y) for p in edge]], 0.0030, dark)
    fasteners(g, body, [(p.x, q) for p in edge[4:-3:2] for q in (p.y + 0.06, pi - p.y - 0.06)], 0.0018)
    for d0, d1, w in ((1.60, 1.94, 0.50), (2.08, 2.46, 0.50)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (7, 6), 0.10, 0.0022, r=0.0018)
    for d0, d1, w in ((0.40, 0.58, 0.55), (0.72, 1.22, 0.62), (1.38, 1.90, 0.62), (2.10, 2.22, 0.40), (2.42, 2.52, 0.5)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (8, 6), 0.10, 0.0022, r=0.0018)
    crown = lambda d: body(X(d), pi / 2)[2]
    keel = lambda d: body(X(d), DOWN)[2]

    for f, a0, a1 in both_sides(0.0, 1.0):
        flank = hull.flank(f)
        for d, up, r in ((0.87, 0.010, 0.0085), (0.94, 0.010, 0.0045)):
            c = Vector(flank(X(d), up, 0))
            g.tube("Port rim", c, c + Vector((0, f * 0.0022, 0)), r * 1.45, "Pewter", n=24)
            g.tube("Port", c + Vector((0, f * 0.0022, 0)), c + Vector((0, f * 0.0028, 0)), r, "MissileBlack", n=20)
        k.flag(g, lambda a, b, gap, f=f, flank=flank: flank(X(1.16) - f * a, 0.040 + b, gap), 0.070, 0.044, UKRAINE)
        stencil(g, flank, "142", X(0.66), 0.020, 0.074, dark, True, 1.0, f > 0)
        stencil(g, flank, "Liutyi", X(1.76), 0.122, 0.170, dark, True, 1.0, f > 0)
        for d, up in ((1.30, 0.010), (2.44, 0.120), (0.52, 0.055)):
            stencil(g, flank, "NO STEP", X(d), up, 0.030, "Red", True, 1.0, f > 0)
        for d0, d1, u0, u1 in ((1.56, 1.72, 0.010, 0.055), (2.18, 2.42, 0.060, 0.130), (0.98, 1.08, 0.016, 0.052)):
            seams(g, flank, [rounded(X(d1), X(d0), u0, u1, 0.2)], 0.0020, seam)
            fasteners(g, flank, [(lerp(X(d1) + 0.008, X(d0) - 0.008, i / 4), v) for i in range(5) for v in (u0 + 0.007, u1 - 0.007)], 0.0016)
        # Round intakes stand off the engine bay, one a side, over ribbed exhaust cans.
        at = (0, f * 0.335 * s, 0.075 * s)
        r = 0.088 * s
        turned(g, "Side intake", [(X(3.03), 0.0005), (X(3.02), r * 0.30), (X(2.98), r * 0.62), (X(2.90), r * 0.92), (X(2.76), r * 1.02), (X(2.60), r), (X(2.585), r * 0.93), (X(2.60), r * 0.84), (X(2.66), r * 0.80)], skin, 36, at, caps=False)
        turned(g, "Intake throat", [(X(2.655), r * 0.81), (X(2.66), 0.0005)], "MissileBlack", 32, at, caps=False)
        g.torus("Intake lip", (X(2.588), *at[1:]), (1, 0, 0), r * 0.92, r * 0.055, "LiuTape", 36, 8)
        for i in range(-2, 3):
            h = i * r * 0.30
            half = (max(0.0, (r * 0.80) ** 2 - h * h)) ** 0.5
            g.tube("Intake screen", (X(2.625), at[1] - half, at[2] + h), (X(2.625), at[1] + half, at[2] + h), 0.0011, "Steel", n=6)
        at = (0, f * 0.205 * s, -0.150 * s)
        turned(g, "Exhaust can", [(X(2.66), 0.016), (X(2.68), 0.031), (X(3.02), 0.031), (X(3.04), 0.016)], "Launcher", 28, at)
        for i in range(9):
            g.torus("Can rib", (X(2.71 + 0.036 * i), *at[1:]), (1, 0, 0), 0.0310, 0.0028, "Seal", 28, 6)
        g.tube("Tail pipe", (X(3.03), at[1], at[2]), (X(3.11), at[1], at[2] - 0.010), 0.0105, "Burnt", n=20)
        g.tube("Tail pipe bore", (X(3.1101), at[1], at[2] - 0.010), (X(3.1106), at[1], at[2] - 0.010), 0.0080, "MissileBlack", n=18)
        # A blister over each cylinder.
        c = Vector(body(X(2.80), pi / 2 - f * 0.52))
        g.ball("Cylinder blister", c, (0.052, 0.036, 0.022), skin, 32, 14)
        g.tube("Blister cap", c + Vector((0, f * 0.004, 0.017)), c + Vector((0, f * 0.006, 0.0245)), 0.012, "Pewter", 0.010, 20)
        for i in range(4):
            k.tile(g, "Cooling slot", body, [(X(2.63 + 0.030 * i + dx), pi / 2 - f * (0.98 + da)) for dx, da in ((0, -0.13), (0.013, -0.13), (0.013, 0.13), (0, 0.13))], "MissileBlack", 0.0010, (0, f, 1), 2, 0.05)

    # Slender wings that flare into the body, a slim plate on each tip.
    rows = panelled(s, nose, [(0.24, 1.38, 1.22, -0.085, 0.215), (0.36, 1.53, 1.06, -0.085, 0.190), (0.46, 1.70, 0.88, -0.080, 0.150), (0.58, 1.82, 0.745, -0.075, 0.118), (0.74, 1.865, 0.680, -0.070, 0.105), (0.90, 1.885, 0.640, -0.066, 0.098), (2.10, 1.935, 0.475, -0.032, 0.068), (3.20, 1.985, 0.340, 0.000, 0.045), (3.33, 2.000, 0.315, 0.004, 0.036), (3.36, 2.020, 0.275, 0.004, 0.022)])
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    for f in (1, -1):
        w = g.wing(k.smooth_rows(rows, 3), skin, f, "Wing", None, borders=[s * (0.3 + 0.11 * i) for i in range(28)])
        w.obj["flat"] = True  # its shadow would smear over the body
        joints(g, w, seam, dark, [m(2.18, 3.18, 0.74)], [m(0.92, 3.28, 0.16), m(0.92, 2.14, 0.66)], [(y * s, 0.02, u) for y, u in ((0.90, 0.985), (1.45, 0.985), (2.10, 0.985), (2.70, 0.74), (3.26, 0.98))], [m(0.95, 3.26, 0.185, 50), m(0.95, 2.12, 0.635, 28), m(0.93, 2.1, 0.96, 26)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            fasteners(g, on, [((0.90 + e) * s, lerp(0.04, 0.95, i / 18)) for e in (0.02, -0.02) for i in range(19)], 0.0016)
            for y0, y1, u0, u1 in ((1.02, 1.30, 0.30, 0.56), (1.62, 1.90, 0.30, 0.56), (2.56, 2.80, 0.50, 0.68)):
                hatch(g, on, y0 * s, y1 * s, u0, u1, seam, "Bolt", (6, 4), 0.12, 0.0019, r=0.0015)
            w.stripe(0.95 * s, 3.3 * s, 0.0, 0.040, "LiuTape", face, 0.0008, "Leading edge tape")
            k.linkage(g, w, 2.68 * s, 0.74, 0.030, 0.014, face, dark)
        k.flag(g, on_wing(w, 1.46 * s, 0.34, 1), 0.110, 0.070, UKRAINE)
        k.flag(g, on_wing(w, 1.46 * s, 0.34, -1), 0.110, 0.070, UKRAINE)
        for face in (1, -1):
            wing_text(g, w, "142", 2.36 * s, 0.42, 0.130, dark, face)
        wicks(g, w, [s * (2.3 + 0.24 * i) for i in range(4)], 0.022)
        tip_light(g, w, 3.33 * s, 0.22, 0.9)
        with k.placed(g, Matrix.Translation((0, f * 3.372 * s, 0))):
            plate(g, "Tip plate", [(X(2.03), 0.010), (X(2.09), 0.105), (X(2.17), 0.112), (X(2.25), 0.010), (X(2.19), -0.080), (X(2.11), -0.074)], 0.0075, "LiuTape", 0.18)
        # A blister covers the boom's root.
        c = Vector(w.at(0.70 * s, 0.50, 1, 0))
        g.ball("Boom blister", c, (0.115, 0.024, 0.020), skin, 32, 12)

        # The booms climb to the tail.
        tilt = 0.198
        with k.placed(g, Matrix.Translation(P(2.10, f * 0.70, -0.090)) @ Matrix.Rotation(tilt, 4, "Y")):
            r = lambda x: lerp(0.0275, 0.0195, min(1, max(0, -x / 1.72)))
            turned(g, "Tail boom", [(0.16, 0.0015), (0.12, 0.0105), (0.05, 0.0215), (-0.03, 0.0272), (-0.40, r(-0.40)), (-0.90, r(-0.90)), (-1.74, r(-1.74)), (-1.775, 0.0125), (-1.79, 0.002)], skin, 28)
            tube = lambda x, a, gap: (x, (r(x) + gap) * cos(a), (r(x) + gap) * sin(a))
            seams(g, tube, [[(x, i * 2 * pi / 30) for i in range(31)] for x in (-0.30, -0.86, -1.42)], 0.0020, seam)
            fasteners(g, tube, [(x + d, i * pi / 5) for x in (-0.30, -0.86, -1.42) for d in (0.010, -0.010) for i in range(10)], 0.0015)
            stencil(g, tube, "DANGER PROPELLER", -0.58, 0.0 if f > 0 else pi, 0.150, "Red", True, 38.0 * f, f > 0, 0.0010)
            for x in (-0.20, -0.70, -1.20):
                g.tube("Cable clip", tube(x, DOWN, -0.001), tube(x, DOWN, 0.004), 0.0045, "Pewter", n=10)
            g.line("Tail loom", [tube(-0.05 - 0.05 * i, DOWN, 0.0030) for i in range(30)], 0.0018, "Hose", 6)
        # Two panels lean together into an upturned V.
        tail = g.wing(panelled(s, nose, [(0.02, 5.03, 0.385, 1.150, 0.046), (0.25, 5.03, 0.385, 0.938, 0.050), (0.60, 5.03, 0.385, 0.614, 0.050), (0.70, 5.03, 0.385, 0.522, 0.046), (0.715, 5.05, 0.340, 0.508, 0.028)]), skin, f, "Tail panel", None, borders=[s * (0.05 + 0.05 * i) for i in range(13)])
        joints(g, tail, seam, dark, [m(0.09, 0.62, 0.62)], [m(0.05, 0.68, 0.14)], [(y * s, 0.02, 0.62) for y in (0.22, 0.48)], [m(0.07, 0.68, 0.18, 14), m(0.10, 0.62, 0.59, 12)])
        for face in (1, -1):
            k.linkage(g, tail, 0.40 * s, 0.62, 0.030, 0.012, face, dark)
        # The flag lies level across each outer face.
        c = Vector(tail.at(0.32 * s, 0.34, 1, 0))
        for i, paint in enumerate(UKRAINE):
            tail.stripe((0.24 + 0.08 * i) * s, (0.32 + 0.08 * i) * s, 0.12, 0.54, paint, 1, 0.0016, "Flag")
        wicks(g, tail, [s * (0.2 + 0.2 * i) for i in range(3)], 0.020)
        g.ball("Tail light", Vector(tail.at(0.69 * s, 0.99, 1, 0)), (0.007, 0.006, 0.006), "Ice", 14, 8)
        g.tube("Boom socket", P(5.02, f * 0.70, 0.505), P(5.16, f * 0.70, 0.520), 0.024, skin, 0.021, 24)
    with k.placed(g, Matrix.Translation((0, 0, 1.160 * s))):
        k.prism(g, "Tail cap", [(-0.050, -0.012), (0.050, -0.012), (0.026, 0.012), (-0.026, 0.012)], X(5.42), X(5.02), skin, r=0.006)
    g.tube("Beacon base", P(5.20, 0, 1.175), P(5.20, 0, 1.192), 0.0095, "Alloy", n=18)
    g.ball("Beacon", P(5.20, 0, 1.194), (0.0080, 0.0080, 0.0095), "Red", 18, 10)

    # Aerials along the spine, the nose probe and a small eye under the chin.
    g.tube("Puck base", (X(1.49), 0, crown(1.49) - 0.004), (X(1.49), 0, crown(1.49) + 0.004), 0.0215, "Pewter", n=32)
    g.tube("Navigation puck", (X(1.49), 0, crown(1.49) + 0.004), (X(1.49), 0, crown(1.49) + 0.026), 0.0165, dark, 0.0150, 32)
    for d, r in ((1.76, 0.019), (2.27, 0.015)):
        g.ball("Aerial dome", (X(d), 0, crown(d) - 0.001), (r, r, r * 0.6), "BatWhite", 24, 10)
    a = Vector(body(X(2.36), pi / 2 - 0.62))
    g.tube("Whip base", a - Vector((0, 0, 0.003)), a + Vector((0, 0, 0.016)), 0.0070, dark, 0.0050, 16)
    g.tube("Whip aerial", a + Vector((0, 0, 0.012)), a + Vector((-0.020, 0, 0.215)), 0.0026, dark, 0.0020, 10)
    g.tube("Whip tip", a + Vector((-0.020, 0, 0.215)), a + Vector((-0.022, 0, 0.240)), 0.0052, dark, n=14)
    root = P(0.02, 0.0, -0.125)
    g.tube("Probe base", root - Vector((0.008, 0, 0)), root + Vector((0.030, 0, 0)), 0.0085, "Pewter", 0.0060, 18)
    g.tube("Air-data probe", root + Vector((0.026, 0, 0)), root + Vector((0.150, 0, -0.001)), 0.0044, dark, 0.0024, 14)
    g.tube("Probe tip", root + Vector((0.150, 0, -0.001)), root + Vector((0.166, 0, -0.001)), 0.0024, "Alloy", 0.0014, 10)
    c = Vector((X(0.24), 0, keel(0.24)))
    g.tube("Eye mount", c + Vector((0, 0, 0.006)), c - Vector((0, 0, 0.010)), 0.0260, "Pewter", 0.0230, 32)
    g.ball("Eye", c - Vector((0, 0, 0.018)), (0.0215, 0.0215, 0.0215), dark, 32, 16)
    with k.placed(g, Matrix.Translation(c - Vector((0, 0, 0.018))) @ Matrix.Rotation(0.45, 4, "Y")):
        turned(g, "Eye rim", [(0.016, 0.0135), (0.0225, 0.0125), (0.0225, 0.0105)], "Pewter", 28, caps=False)
        turned(g, "Eye glass", [(0.019, 0.0105), (0.0215, 0.007), (0.0225, 0.0004)], "Lens", 28)
    for d, y, h in ((1.02, 0.0, 0.050), (2.06, 0.0, 0.040)):
        k.blade(g, X(d), y, keel(d) + 0.001, h, 0.034, dark, 0.35, False)
    for d in (1.32, 1.96):
        for f in (1, -1):
            c = Vector(body(X(d), DOWN + f * 0.42))
            g.tube("Drain mast", c, c + Vector((-0.010, 0, -0.016)), 0.0024, "Alloy", 0.0018, 8)
    c = Vector((X(2.0), 0, keel(2.0)))
    g.tube("Strobe base", c + Vector((0, 0, 0.003)), c - Vector((0, 0, 0.004)), 0.0085, "Alloy", n=16)
    g.ball("Strobe", c - Vector((0, 0, 0.004)), (0.0068, 0.0068, 0.0075), "Red", 16, 8)

    # The engine's rear face, then a three-blade propeller.
    hub = Vector((X(3.17), 0, 0.165 * s))
    ring = [Vector(body(X(3.03), i * 2 * pi / 80)) for i in range(80)]
    mid = sum(ring, Vector()) / 80
    g.loft("Bay lip", [[mid + (p - mid) * t + Vector((dx, 0, 0)) for p in ring] for t, dx in ((1.0, 0.002), (1.0, -0.005), (0.90, -0.005), (0.88, 0.004))], "LiuTape", False, True)
    turned(g, "Crankcase", [(X(3.02), 0.092), (X(3.06), 0.086), (X(3.08), 0.056), (X(3.13), 0.044), (X(3.15), 0.034)], "Alloy", 40, (0, 0, hub.z))
    for i in range(10):
        a = i * pi / 5
        turned(g, "Case bolt", [(X(3.058), 0.0046), (X(3.076), 0.0042)], "Bolt", 6, (0, 0.074 * cos(a), hub.z + 0.074 * sin(a)))
    for i in range(12):
        a = i * pi / 6
        g.box("Case rib", (X(3.045), 0.090 * cos(a), hub.z + 0.090 * sin(a)), (0.012, 0.018, 0.006), "Pewter", rotation=Matrix.Rotation(a, 4, "X"))
    for f in (1, -1):
        g.box("Coil pack", (X(3.045), f * 0.052, 0.012), (0.018, 0.052, 0.030), "Launcher", 0.003)
        g.line("Coil lead", k.curve([(X(3.05), f * 0.052, 0.024), (X(3.07), f * 0.105, 0.060), (X(3.05), f * 0.128, 0.110), (X(3.03), f * 0.110, 0.150)], 5), 0.0032, "RedTag", 7)
    k.propeller(g, hub, 0.585 * s, 0.062, 3, 1, "Carbon", "Steel", "X", 0.52, 0.9, "Alloy")

    # One bowed spring carries both main wheels; the nose leg trails its wheel in a fork.
    with g.gear():
        path = k.curve([(0, 0, -0.150), (0, 0.18, -0.165), (0, 0.38, -0.300), (0, 0.66, -0.700), (0, 0.735, -0.795)], 8)
        d0 = 2.31
        for f in (1, -1):
            rings = []
            for i, p in enumerate(path):
                q0, q1 = path[max(0, i - 1)], path[min(len(path) - 1, i + 1)]
                way = Vector((0, q1.y - q0.y, q1.z - q0.z)).normalized()
                n = Vector((0, -way.z, way.y))
                t = i / (len(path) - 1)
                wide, thick = lerp(0.090, 0.034, t), lerp(0.017, 0.013, t)
                ring = [p + Vector((wide * c, 0, 0)) + n * (thick * v) for c, v in ((-1, 0), (-0.9, 0.8), (-0.5, 1), (0.5, 1), (0.9, 0.8), (1, 0), (0.9, -0.8), (0.5, -1), (-0.5, -1), (-0.9, -0.8))]
                rings.append([(X(d0) + v.x * s, f * v.y * s, v.z * s) for v in ring])
            g.loft("Spring leg", rings, legs, True, f < 0)
            foot = P(d0, f * 0.735, -0.795)
            g.box("Axle block", foot, (0.048, 0.024, 0.036), "Alloy", 0.004)
            for dx in (0.013, -0.013):
                g.tube("Axle bolt", foot + Vector((dx, f * 0.010, 0.008)), foot + Vector((dx, f * 0.016, 0.008)), 0.0038, "Bolt", n=6)
            hubc = P(d0, f * 0.855, -0.795)
            g.tube("Axle", foot, hubc, 0.0085, "Steel", n=16)
            k.wheel(g, hubc, 0.150 * s, 0.050, f, 8)
            for q, off, m0 in ((0.050, 0.030, "Titanium"), (0.036, 0.034, "Steel")):
                g.tube("Brake disc", hubc - Vector((0, f * off, 0)), hubc - Vector((0, f * (off + 0.003), 0)), q, m0, n=32)
            g.box("Brake caliper", hubc + Vector((0.030, -f * 0.031, 0.026)), (0.030, 0.014, 0.026), "Launcher", 0.003)
            g.line("Brake line", [(X(d0 + 0.055), f * p.y * s, (p.z + 0.022) * s) for p in path[8:]], 0.0020, "Hose", 7)
            for i in (12, 20, 27):
                p = path[i]
                g.box("Line clip", (X(d0 + 0.045), f * p.y * s, (p.z + 0.018) * s), (0.020, 0.008, 0.007), "Pewter", 0.001)
        g.box("Spring clamp", P(d0, 0, -0.178), (0.110, 0.150, 0.016), "Pewter", 0.004)
        for x in (0.042, -0.042):
            for y in (0.060, 0.0, -0.060):
                g.tube("Clamp bolt", P(d0, 0, -0.190) + Vector((x, y, 0.002)), P(d0, 0, -0.190) + Vector((x, y, -0.005)), 0.0048, "Bolt", n=6)
    leg(g, P(0.50, 0, -0.215), P(0.36, 0, -0.810), 0.130 * s, 0.036, "Alloy", braces=((P(0.78, 0, -0.232), 0.42),), thick=0.95, spokes=8)
    with g.gear():
        g.box("Leg collar plate", (X(0.50), 0, keel(0.50) - 0.003), (0.070, 0.060, 0.010), "Pewter", 0.003)
    k.quiet(g)


def camera_bay(g, hull, x0, x1, steps=10):
    """Darkens a hull's underside between two stations, along whole rows of its mesh so that the edge stays clean."""
    k.second_paint(g, hull.obj, "MissileBlack", lambda c: x0 < c.x < x1 and c.z < 0 and abs(c.y) < -hull.point(c.x, pi + steps * 2 * pi / hull.sides)[1])


def knob(g, surface, u, v, r=0.007, high=0.008, paint="Seal", cap=None):
    """A round fastener that stands on a surface, slotted or with a smaller cap."""
    c, n = k.normal(surface, u, v)
    g.tube("Knob base", c - n * 0.001, c + n * high * 0.35, r * 1.25, paint, r * 1.15, 18)
    g.tube("Knob", c + n * high * 0.35, c + n * high, r, paint, r * 0.85, 16)
    if cap:
        g.tube("Knob cap", c + n * high, c + n * high * 1.12, r * 0.45, cap, n=10)


def roundel(g, at, r):
    """Ukraine's blue disc in a yellow ring on a surface at(across, up, gap)."""
    face = Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))
    for q, gap, paint in ((r, 0.0016, "FlagYellow"), (r * 0.55, 0.0024, "FlagBlue")):
        k.outward(g.patch("Roundel", lambda u, v: at(q * v * cos(u * 2 * pi), q * v * sin(u * 2 * pi), gap), paint, 40, 3), face)["flat"] = True


def label(g, at, text, wide, high, ink="Seal", paint="FlagYellow", size=0.86):
    """A sticker with lettering on a surface at(across, up, gap)."""
    face = Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))
    k.outward(g.patch("Sticker", lambda u, v: at((u - 0.5) * wide, (v - 0.5) * high, 0.0016), paint, 10, 2), face)["flat"] = True
    if text:
        k.outward(k.letters(g, text, wide * size, lambda a, b: at(a, b, 0.0024), ink), face)


def fp1(g):
    s, nose, w0 = 0.6, 1.95, 0.10  # w0 is the wing's height
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark = "FireSkin", "FireSeam", "FireDark"
    # A plain box of a body with a rounded nose; its deck and floor are flat.
    deck, floor = 0.070, -0.255
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.03, -0.070, -0.125, -0.095, 0.90, 0.90), (0.02, 0.075, -0.030, -0.160, -0.095, 0.75, 0.75), (0.06, 0.112, 0.005, -0.195, -0.094, 0.60, 0.60), (0.12, 0.142, 0.033, -0.222, -0.093, 0.48, 0.48), (0.22, 0.168, 0.054, -0.242, -0.092, 0.38, 0.38),
        (0.36, 0.186, 0.066, -0.252, -0.091, 0.30, 0.30), (0.47, 0.193, deck, floor, -0.090, 0.26, 0.26), (1.20, 0.197, deck, floor, -0.090, 0.24, 0.24), (2.08, 0.197, deck, floor, -0.090, 0.24, 0.24), (2.17, 0.160, 0.058, -0.220, -0.085, 0.26, 0.26)]), skin, 5, 96)
    k.second_paint(g, hull.obj, "MissileBlack", lambda c: c.x < X(2.1699))
    top = lambda x, y, gap: (x, y, deck * s + gap)
    belly = lambda x, y, gap: (x, y, floor * s - gap)
    round_seams(g, hull, [X(0.47)], dark, bolts=0, width=0.0030)
    round_seams(g, hull, [X(2.075)], seam, bolts=0)
    # The long cover on the deck runs back under the wing.
    cover = Hull(g, "Spine cover", drawn(s, nose, [
        (0.545, 0.020, 0.074, 0.050, 0.060, 0.8, 0.8), (0.565, 0.070, 0.090, 0.050, 0.060, 0.7, 0.8), (0.600, 0.104, 0.118, 0.050, 0.060, 0.6, 0.8), (0.660, 0.128, 0.146, 0.050, 0.060, 0.52, 0.8), (0.740, 0.138, 0.151, 0.050, 0.060, 0.48, 0.8), (1.200, 0.140, 0.151, 0.050, 0.060, 0.46, 0.8), (1.300, 0.140, 0.146, 0.050, 0.060, 0.46, 0.8)]), skin, 4, 64)
    round_seams(g, cover, [X(1.06)], seam, 0.05, pi - 0.05, 0)
    seams(g, top, [[(X(0.52), 0.0)] + [(X(d), f * y * s) for d, y in ((0.53, 0.05), (0.57, 0.105), (0.64, 0.140), (0.74, 0.149), (1.15, 0.149))] for f in (1, -1)], 0.0022, seam)
    fasteners(g, top, [(X(lerp(0.76, 1.12, i / 7)), f * 0.157 * s) for i in range(8) for f in (1, -1)], 0.0020)
    for d0, d1 in ((1.86, 2.03),):
        hatch(g, top, X(d1), X(d0), -0.125 * s, 0.125 * s, seam, "Bolt", (5, 5), 0.10, 0.0022, r=0.0018)
    for d0, d1, w in ((0.58, 0.92, 0.135), (1.00, 1.42, 0.135), (1.52, 1.80, 0.120)):
        hatch(g, belly, X(d1), X(d0), -w * s, w * s, seam, "Bolt", (9, 6), 0.08, 0.0022, r=0.0019)
    seams(g, belly, [[(X(d), -0.146 * s), (X(d), 0.146 * s)] for d in (0.96, 1.47, 1.86)] + [[(X(0.50), f * 0.146 * s), (X(2.05), f * 0.146 * s)] for f in (1, -1)], 0.0020, seam)
    fasteners(g, belly, [(X(lerp(0.52, 2.04, i / 44)), f * 0.153 * s) for i in range(45) for f in (1, -1)], 0.0016)
    for d in (1.90, 2.02):  # lugs that held it on its launch rail
        for f in (1, -1):
            g.box("Rail lug", P(d, f * 0.055, floor - 0.012), (0.030, 0.007, 0.018), "Alloy", 0.002)
            g.tube("Lug pin", P(d, f * 0.046, floor - 0.014), P(d, f * 0.066, floor - 0.014), 0.0034, "Steel", n=10)

    def strap(surface, u0, u1, v):
        """An elastic loop between two buttons that holds a joint shut."""
        for u in (u0, u1):
            knob(g, surface, u, v, 0.0070, 0.0090, "Alloy", "Steel")
        for dv in (0.0034, -0.0034):
            g.line("Strap", [surface(lerp(u0, u1, i / 6), v + dv * (1 - (2 * i / 6 - 1) ** 6), 0.0055) for i in range(7)], 0.0016, "Hose", 6)

    strap(belly, X(0.42), X(0.52), 0.075 * s)
    strap(belly, X(0.42), X(0.52), -0.075 * s)
    for f in (1, -1):
        flank = hull.flank(f)
        for up in (0.080, -0.075):
            strap(flank, X(0.42), X(0.52), up * s)
        strap(lambda u, v, gap, flank=flank: flank(v, u, gap), 0.075 * s, 0.128 * s, X(1.02))
        # An air inlet, a data plate and three fuel gauges on each side.
        g.box("Side inlet", P(0.615, f * 0.200, -0.100), (0.078, 0.014, 0.032), dark, 0.003)
        for i in range(4):
            g.box("Inlet slat", P(0.615, f * 0.2125, -0.1185 + 0.0125 * i), (0.066, 0.0022, 0.0030), "Launcher")
        for dx in (0.034, -0.034):
            g.tube("Inlet screw", P(0.615, f * 0.211, -0.100) + Vector((dx, 0, 0)), P(0.615, f * 0.2145, -0.100) + Vector((dx, 0, 0)), 0.0024, "Bolt", n=6)
        at = lambda d, up, flank=flank, f=f: lambda a, b, gap: flank(X(d) - f * a, up * s + b, gap)
        label(g, at(1.23, 0.040), "", 0.095, 0.026, paint="LiuTape")
        label(g, at(1.23, 0.002), "", 0.050, 0.010, paint="LiuTape")
        k.flag(g, at(0.84, -0.090), 0.072, 0.046, UKRAINE)
        stencil(g, flank, "FP-1", X(1.50), -0.020 * s, 0.120, dark, True, 1.0, f > 0)
        stencil(g, flank, "FIRE POINT", X(1.50), -0.095 * s, 0.120, dark, True, 1.0, f > 0)
        for i in range(3):
            d = 1.875 + 0.046 * i
            label(g, at(d, -0.045), "", 0.012, 0.056, paint="Ice")
            g.box("Gauge fitting", flank(X(d), 0.012 * s, 0.003), (0.020, 0.008, 0.008), "Gold", 0.0015)
            g.ball("Gauge nut", flank(X(d), 0.012 * s, 0.007), (0.0035, 0.003, 0.0035), "Steel", 10, 6)
        fasteners(g, flank, [(X(lerp(0.52, 2.04, i / 40)), up * s) for i in range(41) for up in (-0.150, 0.146)], 0.0016)
        hatch(g, flank, X(1.80), X(1.66), -0.080 * s, 0.060 * s, seam, "Bolt", (4, 4), 0.12, 0.0020, r=0.0016)
        c = Vector(flank(X(0.76), 0.020 * s, 0))
        g.tube("Whip base", c, c + Vector((0, f * 0.012, 0)), 0.0070, dark, 0.0055, 14)
        g.line("Whip aerial", k.curve([c + Vector((0, f * 0.010, 0)), c + Vector((-0.020, f * 0.020, 0.010)), c + Vector((-0.110, f * 0.026, 0.050))], 5), 0.0022, dark, 7)
    # The probe, and a small eye under the chin.
    g.tube("Probe root", P(0.004, 0, -0.095), P(-0.02, 0, -0.095), 0.0085, "Pewter", 0.0060, 16)
    g.tube("Air-data probe", P(-0.018, 0, -0.095), P(-0.16, 0, -0.095), 0.0036, "Steel", 0.0024, 12)
    c = P(0.20, 0, -0.243)
    g.tube("Eye mount", c + Vector((0, 0, 0.006)), c - Vector((0, 0, 0.007)), 0.0200, "Pewter", 0.0180, 28)
    g.ball("Eye", c - Vector((0, 0, 0.012)), (0.0165, 0.0165, 0.0165), dark, 28, 14)
    with k.placed(g, Matrix.Translation(c - Vector((0, 0, 0.012))) @ Matrix.Rotation(0.6, 4, "Y")):
        turned(g, "Eye glass", [(0.0125, 0.0115), (0.0160, 0.0085), (0.0175, 0.0004)], "Lens", 24)

    # One long slab of a wing, bound to the body and booms by cords, a swallow-tailed plate on each tip.
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    span = [(0.0, 1.17, 0.640, w0, 0.080), (0.30, 1.17, 0.640, w0, 0.080), (2.90, 1.17, 0.640, w0, 0.078), (2.985, 1.17, 0.640, w0, 0.076)]
    boom = 0.747
    for f in (1, -1):
        w = g.wing(panelled(s, nose, span), skin, f, "Wing", None, borders=[s * 0.1 * i for i in range(1, 30)])
        w.obj["flat"] = True
        joints(g, w, seam, dark, [m(1.866, 2.857, 0.727)], [m(0.24, 2.94, 0.27), m(0.24, 1.84, 0.70)], [(y * s, 0.02, 0.985) for y in (0.150, 0.205, boom - 0.030, boom + 0.030, 1.55, 2.92)] + [(2.36 * s, 0.02, 0.70)], [m(0.26, 2.90, 0.295, 60), m(0.26, 1.82, 0.675, 32), m(0.26, 1.82, 0.955, 32), m(1.90, 2.82, 0.700, 20)])
        for face in (1, -1):
            on = lambda y, u, gap, w=w, face=face: w.at(y, u, face, gap)
            fasteners(g, on, [((y + e) * s, lerp(0.05, 0.95, i / 14)) for y in (1.55, 2.92) for e in (0.022, -0.022) for i in range(15)], 0.0016)
            for y0, y1, u0, u1 in ((0.92, 1.24, 0.36, 0.60), (2.02, 2.26, 0.42, 0.62)):
                hatch(g, on, y0 * s, y1 * s, u0, u1, seam, "Bolt", (6, 4), 0.12, 0.0020, r=0.0016)
            w.stripe(0.24 * s, 2.96 * s, 0.0, 0.035, "LiuTape", face, 0.0008, "Leading edge tape")
            roundel(g, on_wing(w, 1.80 * s if face < 0 else 1.42 * s, 0.44, face), 0.070)
            k.linkage(g, w, 2.14 * s, 0.727, 0.036, 0.018, face, dark)
        wing_text(g, w, "FP-1", 2.60 * s, 0.42, 0.150, dark, 1)
        wing_text(g, w, "073", 2.55 * s, 0.42, 0.140, dark, -1)
        tip_light(g, w, 2.975 * s, 0.10, 0.8)
        wicks(g, w, [s * (1.95 + 0.27 * i) for i in range(4)], 0.024)
        shape = [(1.135, 0.0), (1.20, 0.045), (1.30, 0.078), (1.44, 0.100), (1.60, 0.104), (1.74, 0.098), (1.88, 0.112), (1.815, 0.040), (1.855, 0.012), (1.855, -0.012), (1.815, -0.040), (1.88, -0.112), (1.74, -0.098), (1.60, -0.104), (1.44, -0.100), (1.30, -0.078), (1.20, -0.045)]
        with k.placed(g, Matrix.Translation(P(0, f * 2.992, w0) - Vector((X(0), 0, 0)))):
            plate(g, "Tip plate", [(X(d), z * s) for d, z in shape], 0.0100, "FlagYellow", 0.05)
        for d in (1.26, 1.42, 1.58, 1.72):
            g.tube("Plate screw", P(d, f * 2.997, w0), P(d, f * 3.008, w0), 0.0036, "Seal", n=10)
        # The booms: carbon tubes in sleeves under the wing, clamped at both ends.
        y, z = f * boom, w0 - 0.052
        turned(g, "Boom sleeve", [(X(1.055), 0.0010), (X(1.075), 0.0080), (X(1.12), 0.0150), (X(1.18), 0.0185), (X(1.82), 0.0185), (X(1.835), 0.0140)], skin, 28, (0, y * s, z * s))
        g.tube("Tail boom", P(1.80, y, z), P(3.93, y, z), 0.0122, "Carbon", n=28)
        tube = lambda x, a, gap, y=y, z=z: (x, y * s + (0.0122 + gap) * cos(a), z * s + (0.0122 + gap) * sin(a))
        g.tube("Boom band", P(2.66, y, z), P(2.84, y, z), 0.0129, "LiuTape", n=28)
        stencil(g, tube, "FP-1 073", X(2.75), 0.0 if f > 0 else pi, 0.075, dark, True, 55.0 * f, f > 0, 0.0014)
        g.tube("Boom end", P(3.93, y, z), P(3.945, y, z), 0.0126, dark, 0.0100, 24)
        for d in (1.862, 1.885, 3.520, 3.545):
            g.torus("Boom clamp", P(d, y, z), (1, 0, 0), 0.0128, 0.0026, "Alloy", 28, 7)
        for d in (1.873, 3.532):
            g.box("Clamp screw", P(d, y, z) + Vector((0, 0, 0.0165)), (0.016, 0.010, 0.007), "Steel", 0.001)
            g.tube("Clamp bolt", P(d, y, z) + Vector((0, -0.010, 0.0165)), P(d, y, z) + Vector((0, 0.010, 0.0165)), 0.0022, "Bolt", n=8)
        for e in (1, -1):
            g.line("Wing cord", k.curve([P(1.150, y - e * 0.040, w0 - 0.006), P(1.185, y - e * 0.040, w0 - 0.034), P(1.32, y - e * 0.026, z - 0.026), P(1.50, y, z - 0.034), P(1.68, y + e * 0.026, z - 0.026), P(1.795, y + e * 0.034, w0 - 0.014), P(1.822, y + e * 0.034, w0 + 0.004)], 5), 0.0019, "Hose", 6)
            for d, lift in ((1.165, 0.018), (1.80, 0.008)):
                g.ball("Cord knot", P(d, y - e * 0.040 * (1 if d < 1.5 else -0.85), w0 + lift - 0.012), (0.0042, 0.0042, 0.0042), "Hose", 10, 6)
        # Cords at the body, and the black sockets they pull on.
        for d in (1.135, 1.850):
            g.box("Wing socket", P(d, f * 0.178, w0 - 0.020), (0.030, 0.034, 0.024), dark, 0.003)
            g.tube("Socket bolt", P(d, f * 0.178, w0 - 0.002), P(d, f * 0.178, w0 + 0.008), 0.0045, "Bolt", n=8)
        # The tail panels lean together over the propeller's wash.
        tail = g.wing(panelled(s, nose, [(0.012, 3.640, 0.420, w0 + 0.460, 0.046), (0.50, 3.610, 0.415, w0 + 0.109, 0.046), (0.985, 3.580, 0.410, w0 - 0.240, 0.046)]), skin, f, "Tail panel", None, borders=[s * 0.05 * i for i in range(1, 20)])
        joints(g, tail, seam, dark, [m(0.05, 0.95, 0.700)], [m(0.03, 0.96, 0.22)], [(y1 * s, 0.02, 0.70) for y1 in (0.30, 0.62, 0.86)], [m(0.05, 0.95, 0.25, 22), m(0.07, 0.93, 0.665, 18)])
        for face in (1, -1):
            tail.stripe(0.03 * s, 0.97 * s, 0.0, 0.045, "LiuTape", face, 0.0008, "Leading edge tape")
            k.linkage(g, tail, 0.86 * s, 0.700, 0.036, 0.016, face, dark)
        k.flag(g, on_wing(tail, 0.45 * s, 0.40, 1), 0.100, 0.064, UKRAINE)
        wing_text(g, tail, "073", 0.45 * s, 0.40, 0.095, dark, -1)
        for e in (1, -1):
            for face in (1, -1):
                g.line("Tail cord", k.curve([P(3.555, y + f * e * 0.012, z + face * 0.018)] + [tail.at((boom + e * q) * s, u, face, 0.0016) for q, u in ((0.024, 0.03), (0.040, 0.20), (0.050, 0.48))], 6), 0.0016, "Hose", 6)
        wicks(g, tail, [s * (0.2 + 0.3 * i) for i in range(3)], 0.020)
    g.tube("Tail hinge", P(3.66, 0, w0 + 0.462), P(4.05, 0, w0 + 0.462), 0.0085, "Pewter", n=20)
    g.ball("Tail light", P(4.055, 0, w0 + 0.462), (0.008, 0.007, 0.007), "Ice", 14, 8)
    g.tube("Beacon base", P(3.86, 0, w0 + 0.475), P(3.86, 0, w0 + 0.492), 0.0085, "Alloy", n=16)
    g.ball("Beacon", P(3.86, 0, w0 + 0.494), (0.0070, 0.0070, 0.0085), "Red", 16, 10)

    # A flat twin turns the propeller; its silencers lie on the wing.
    hub = P(2.30, 0, w0 - 0.130)
    k.boxer(g, hub, 0.235 * s, pi, False)
    g.box("Engine bearer", P(2.245, 0, w0 - 0.250), (0.085, 0.120, 0.070), dark, 0.004)
    for y in (0.045, -0.045):
        g.tube("Breather pipe", P(2.265, y, w0 - 0.30), P(2.275, y, w0 - 0.40), 0.0068, dark, n=14)
        g.tube("Breather bore", P(2.275, y, w0 - 0.4002), P(2.275, y, w0 - 0.4012), 0.0050, "MissileBlack", n=12)
    turned(g, "Shaft housing", [(X(2.43), 0.022), (X(2.46), 0.022), (X(2.46), 0.018), (X(2.50), 0.018)], "Alloy", 28, (0, 0, hub.z))
    turned(g, "Shaft ring", [(X(2.475), 0.0195), (X(2.490), 0.0195)], "Gold", 28, (0, 0, hub.z))
    for f in (1, -1):
        a, b = P(1.45, f * 0.092, w0 + 0.128), P(2.06, f * 0.092, w0 + 0.040)
        way = (b - a).normalized()
        g.tube("Silencer", a, b, 0.0235, "Alloy", n=32)
        g.tube("Silencer front", a - way * 0.006, a, 0.0185, "Alloy", 0.0235, 32)
        g.tube("Silencer rear", b, b + way * 0.016, 0.0235, "Alloy", 0.0110, 32)
        for t in (0.0, 0.52, 1.0):
            g.torus("Silencer weld", a.lerp(b, t), way, 0.0236, 0.0012, "Pewter", 32, 5)
        for t in (0.16, 0.34):
            c = a.lerp(b, t)
            g.torus("Silencer clamp", c, way, 0.0246, 0.0022, "Steel", 32, 6)
            g.box("Clamp ear", c + Vector((0, 0, 0.0285)), (0.007, 0.012, 0.010), "Steel", 0.001)
            g.tube("Clamp stud", c + Vector((0, -0.010, 0.030)), c + Vector((0, 0.010, 0.030)), 0.0018, "Bolt", n=8)
            g.tube("Silencer post", (c.x, c.y, (w0 + 0.030) * s), c - Vector((0, 0, 0.022)), 0.0040, "Steel", n=10)
        g.tube("Outlet", b - way * 0.028 + Vector((0, 0, 0.018)), b - way * 0.040 + Vector((0, 0, 0.066)), 0.0062, "Burnt", n=14)
        g.tube("Outlet bore", b - way * 0.0400 + Vector((0, 0, 0.0661)), b - way * 0.0402 + Vector((0, 0, 0.0668)), 0.0046, "MissileBlack", n=12)
        e = b + way * 0.014
        g.tube("Exhaust joint", e, e + way * 0.022, 0.0105, "Steel", n=18)
        g.line("Exhaust pipe", k.curve([e + way * 0.018, e + way * 0.040 + Vector((0, f * 0.006, 0)), P(2.275, f * 0.125, w0 - 0.020), P(2.300, f * 0.148, w0 - 0.090)], 6), 0.0088, "Burnt", 14)
    k.propeller(g, P(2.555, 0, w0 - 0.130), 0.365 * s, 0.050, 2, 1, "PropWood", "PropDark", "X", 1.05, 0.9)
    k.quiet(g)


def ram2x(g):
    s, nose = 1.03, 0.80
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark = "RamSkin", "RamSeam", "Seal"
    # A tear-drop whose nose overhangs a camera ball.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.000, 0.006, -0.004, -0.014, -0.009, 1, 1), (0.015, 0.034, 0.014, -0.024, -0.008, 1, 1), (0.050, 0.064, 0.036, -0.030, -0.006, 0.95, 0.9), (0.100, 0.088, 0.057, -0.036, -0.004, 0.92, 0.8), (0.148, 0.101, 0.069, -0.040, -0.003, 0.9, 0.7),
        (0.156, 0.1025, 0.071, -0.086, -0.002, 0.9, 0.85), (0.210, 0.112, 0.081, -0.100, 0.0, 0.9, 0.9), (0.350, 0.124, 0.098, -0.112, 0.0, 0.9, 0.9), (0.500, 0.128, 0.104, -0.114, 0.0, 0.9, 0.9), (0.650, 0.122, 0.100, -0.104, 0.0, 0.9, 0.9),
        (0.850, 0.103, 0.086, -0.080, 0.0, 0.9, 0.9), (1.050, 0.086, 0.072, -0.060, 0.0, 0.88, 0.88), (1.250, 0.080, 0.064, -0.052, 0.002, 0.85, 0.85), (1.450, 0.081, 0.062, -0.055, 0.002, 0.85, 0.85), (1.560, 0.076, 0.057, -0.053, 0.002, 0.88, 0.88), (1.600, 0.062, 0.046, -0.044, 0.002, 0.95, 0.95)]), skin, 5, 80)
    body = hull.point
    camera_bay(g, hull, X(0.1559), X(0.0501))
    turret(g, P(0.100, 0, -0.068), 0.050 * s, "Launcher", 0.35, 0.010, "Lens")
    # The lid over the front of the body, and the joints behind it.
    lid = [(0.030, 0.36), (0.120, 0.40), (0.300, 0.42), (0.700, 0.42), (0.800, 0.52), (0.860, 0.80), (0.885, 1.20), (0.892, pi / 2)]
    edge = k.curve([(X(d), a, 0) for d, a in lid], 5)
    seams(g, body, [[(p.x, p.y) for p in edge], [(p.x, pi - p.y) for p in edge]], 0.0030, dark)
    fasteners(g, body, [(p.x, q) for p in edge[4:-3:2] for q in (p.y - 0.07, pi - p.y + 0.07)], 0.0019)
    seams(g, body, [[(X(0.90), pi / 2), (X(1.58), pi / 2)]], 0.0022, seam)
    round_seams(g, hull, [X(1.215)], seam, bolts=32)
    round_seams(g, hull, [X(0.300), X(0.720)], seam, pi + 0.36, 2 * pi - 0.36, 22)
    round_seams(g, hull, [X(1.575)], seam, bolts=24)
    for d0, d1, w in ((0.32, 0.46, 0.46), (0.52, 0.70, 0.50), (0.76, 0.92, 0.50), (1.26, 1.42, 0.55)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (7, 6), 0.10, 0.0021, r=0.0018)
    hatch(g, body, X(1.18), X(1.04), pi / 2 - 0.5, pi / 2 + 0.5, seam, "Bolt", (6, 5), 0.10, 0.0021, r=0.0018)
    crown = lambda d: body(X(d), pi / 2)[2]
    keel = lambda d: body(X(d), DOWN)[2]
    for d in (0.24, 0.40, 0.62):
        knob(g, body, X(d), pi / 2, 0.0060, 0.0050)
    for f in (1, -1):
        flank = hull.flank(f)
        at = lambda d, up, flank=flank, f=f: lambda a, b, gap: flank(X(d) - f * a, up * s + b, gap)
        for d in (0.27, 0.36):
            knob(g, flank, X(d), 0.012, 0.0055, 0.0040)
        label(g, at(0.80, 0.020), "ВГОРУ", 0.046, 0.018, paint="RamOrange")
        label(g, at(1.46, 0.014), "ОБЕРЕЖНО", 0.120, 0.022)
        # The sticker ends in an arrowhead that points at the propeller.
        tip = [(X(1.519), 0.030), (X(1.519), -0.002), (X(1.545), 0.014)]
        k.tile(g, "Arrowhead", flank, tip, "FlagYellow", 0.0016, (0, f, 0), 5, 0.02)
        k.flag(g, at(0.955, 0.012), 0.060, 0.038, UKRAINE)
        stencil(g, flank, "RAM-2X", X(1.110), 0.012, 0.110, dark, True, 1.0, f > 0)
        for d in (0.235, 0.420):  # hooks for the catapult's cradle
            c = Vector(body(X(d), DOWN + f * 0.62))
            g.box("Cradle hook", c + Vector((0, f * 0.004, -0.006)), (0.030, 0.010, 0.016), skin, 0.002)
            g.tube("Hook pin", c + Vector((0.016, f * 0.004, -0.011)), c + Vector((-0.016, f * 0.004, -0.011)), 0.0032, "Steel", n=10)

    # Four slim wings and four fins, each set crossed as an X.
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    span = [(0.050, 0.370, 0.270, 0.0, 0.034), (0.130, 0.378, 0.258, 0.0, 0.032), (0.60, 0.402, 0.224, 0.0, 0.026), (1.055, 0.427, 0.190, 0.0, 0.020), (1.085, 0.437, 0.172, 0.0, 0.016), (1.100, 0.455, 0.125, 0.0, 0.008)]
    rear = [(0.040, 1.285, 0.262, 0.0, 0.024), (0.080, 1.298, 0.246, 0.0, 0.023), (0.520, 1.415, 0.152, 0.0, 0.014), (0.565, 1.435, 0.124, 0.0, 0.010), (0.582, 1.462, 0.070, 0.0, 0.005)]
    for f, turn in ((1, 35), (1, -35), (-1, 35), (-1, -35)):
        high = turn * f > 0
        with k.placed(g, Matrix.Rotation(turn * pi / 180, 4, "X")):
            w = g.wing(k.smooth_rows(panelled(s, nose, span), 3), skin, f, "Wing", None, borders=[s * 0.05 * i for i in range(2, 22)])
            w.obj["flat"] = True
            joints(g, w, seam, "RamTape", [m(0.17, 0.90, 0.740)], [m(0.14, 1.04, 0.24)], [(y * s, 0.02, 0.72) for y in (0.150, 0.52, 0.90)] + [(1.050 * s, 0.02, 0.985)], [m(0.16, 1.02, 0.27, 38), m(0.18, 0.89, 0.710, 26)], width=0.0017)
            for face in (1, -1):
                on = lambda y, u, gap, w=w, face=face: w.at(y, u, face, gap)
                w.stripe(0.17 * s, 0.90 * s, 0.732, 0.750, "RamTape", face, 0.0009, "Hinge tape")
                roundel(g, on_wing(w, 0.66 * s, 0.44, face), 0.050)
                turnabout = on_wing(w, 0.255 * s, 0.86, face)
                label(g, turnabout, "НЕ БРАТИСЯ", 0.120, 0.021)
                knob(g, on, 0.155 * s, 0.30, 0.0060, 0.0050)
                knob(g, on, 0.155 * s, 0.62, 0.0060, 0.0050)
                k.linkage(g, w, 0.40 * s, 0.740, 0.030, 0.013, face, dark)
                hatch(g, on, 0.34 * s, 0.46 * s, 0.42, 0.62, seam, "Bolt", (4, 3), 0.12, 0.0016, r=0.0014)
            c = on_wing(w, 0.215 * s, 0.13, 1)
            k.outward(g.patch("Green sticker", lambda u, v, c=c: c(0.013 * v * cos(u * 2 * pi), 0.013 * v * sin(u * 2 * pi), 0.0016), "RamGreen", 24, 2), Vector(c(0, 0, 0.01)) - Vector(c(0, 0, 0)))["flat"] = True
            if high:
                wing_text(g, w, "2X", 0.90 * s, 0.40, 0.060, dark, 1)
            tip_light(g, w, 1.090 * s, 0.30, 0.6)
            wicks(g, w, [s * (0.94 + 0.05 * i) for i in range(2)], 0.018)
        with k.placed(g, Matrix.Translation((0, 0, 0.003)) @ Matrix.Rotation(turn * 1.12 * pi / 180, 4, "X")):
            fin = g.wing(k.smooth_rows(panelled(s, nose, rear), 3), skin, f, "Tail fin", None, borders=[s * 0.04 * i for i in range(2, 15)])
            joints(g, fin, seam, dark, [m(0.115, 0.50, 0.700)], [m(0.10, 0.52, 0.26)], [(y * s, 0.02, 0.68) for y in (0.105, 0.31)], [m(0.12, 0.51, 0.30, 16), m(0.13, 0.49, 0.665, 14)], width=0.0017)
            for face in (1, -1):
                on = lambda y, u, gap, w=fin, face=face: w.at(y, u, face, gap)
                label(g, on_wing(fin, 0.200 * s, 0.83, face), "НЕ БРАТИСЯ", 0.112, 0.019)
                label(g, on_wing(fin, 0.155 * s, 0.20, face), "ВЕРХ" if high else "НИЗ", 0.044, 0.015)
                knob(g, on, 0.118 * s, 0.30, 0.0055, 0.0045)
                k.linkage(g, fin, 0.34 * s, 0.700, 0.026, 0.011, face, dark)
            c = on_wing(fin, 0.175 * s, 0.42, 1)
            k.outward(g.patch("Green sticker", lambda u, v, c=c: c(0.015 * v * cos(u * 2 * pi), 0.015 * v * sin(u * 2 * pi), 0.0016), "RamGreen", 24, 2), Vector(c(0, 0, 0.01)) - Vector(c(0, 0, 0)))["flat"] = True

    # Aerials above and below, and the yellow release arm under the belly.
    c = Vector((X(1.02), 0, crown(1.02)))
    g.tube("Aerial base", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.012)), 0.0230, "Pewter", 0.0205, 30)
    g.tube("Aerial", c + Vector((0, 0, 0.012)), c + Vector((0, 0, 0.044)), 0.0115, "Steel", 0.0105, 24)
    for i in range(4):
        a = i * pi / 2 + pi / 4
        g.tube("Aerial screw", c + Vector((0.017 * cos(a), 0.017 * sin(a), 0.011)), c + Vector((0.017 * cos(a), 0.017 * sin(a), 0.0145)), 0.0022, "Bolt", n=6)
    c = Vector((X(1.22), 0, keel(1.22)))
    g.tube("Lower aerial base", c + Vector((0, 0, 0.002)), c - Vector((0, 0, 0.008)), 0.0110, dark, n=18)
    g.tube("Lower aerial", c - Vector((0, 0, 0.008)), c - Vector((0, 0, 0.036)), 0.0070, dark, 0.0060, 16)
    c = Vector((X(0.90), 0, keel(0.90)))
    with k.placed(g, Matrix.Translation(c)):
        plate(g, "Release arm", [(0.026, 0.004), (-0.100, -0.108), (-0.118, -0.112), (-0.124, -0.098), (-0.030, 0.004)], 0.0085, "FlagYellow", 0.10)
        g.tube("Arm pivot", (0.004, -0.012, -0.004), (0.004, 0.012, -0.004), 0.0055, "Steel", n=14)
        g.box("Arm bracket", (0.002, 0, -0.001), (0.040, 0.022, 0.008), "Pewter", 0.002)
    for d in (0.50, 1.40):
        c = Vector((X(d), 0, keel(d)))
        g.tube("Belly lamp base", c + Vector((0, 0, 0.002)), c - Vector((0, 0, 0.003)), 0.0080, "Alloy", n=16)
        g.ball("Belly lamp", c - Vector((0, 0, 0.003)), (0.0062, 0.0062, 0.0060), "Red" if d < 1 else "Ice", 16, 8)
    root = P(0.004, 0, -0.008)
    g.tube("Probe base", root - Vector((0.004, 0, 0)), root + Vector((0.014, 0, 0)), 0.0060, "Red", 0.0045, 14)
    g.tube("Air-data probe", root + Vector((0.012, 0, 0)), root + Vector((0.070, 0, 0)), 0.0026, "Steel", 0.0018, 10)

    # An electric motor with its cooling slots, then a two-blade propeller.
    z = 0.002 * s
    turned(g, "Motor mount", [(X(1.598), 0.046), (X(1.608), 0.044), (X(1.612), 0.034)], "Pewter", 36, (0, 0, z))
    turned(g, "Motor", [(X(1.610), 0.030), (X(1.616), 0.0345), (X(1.668), 0.0345), (X(1.676), 0.028), (X(1.682), 0.014)], "Launcher", 36, (0, 0, z))
    for i in range(12):
        a = i * pi / 6
        g.box("Motor slot", (X(1.642), 0.0345 * cos(a), z + 0.0345 * sin(a)), (0.034, 0.0022, 0.0060), "MissileBlack", rotation=Matrix.Rotation(a, 4, "X"))
    turned(g, "Motor ring", [(X(1.622), 0.0353), (X(1.628), 0.0353)], "Alloy", 36, (0, 0, z))
    turned(g, "Motor ring", [(X(1.657), 0.0353), (X(1.663), 0.0353)], "Alloy", 36, (0, 0, z))
    k.propeller(g, (X(1.706), 0, z), 0.225 * s, 0.040, 2, 1, "Carbon", "Steel", "X", 1.2, 0.9, "Launcher")
    k.quiet(g)


def leleka(g):
    s, nose = 2.39 / 1.98, 0.56
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark = "LelSkin", "LelSeam", "Seal"
    # A slim body with a flat back whose nose cap overhangs the camera.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.000, 0.006, -0.002, -0.012, -0.007, 1, 1), (0.008, 0.026, 0.011, -0.016, -0.007, 1, 1), (0.030, 0.045, 0.029, -0.018, -0.007, 0.92, 0.9), (0.060, 0.055, 0.040, -0.020, -0.007, 0.86, 0.8), (0.092, 0.0595, 0.047, -0.022, -0.007, 0.82, 0.7),
        (0.098, 0.0600, 0.048, -0.066, -0.010, 0.82, 0.85), (0.125, 0.0620, 0.051, -0.076, -0.012, 0.80, 0.85), (0.200, 0.0655, 0.062, -0.082, -0.010, 0.76, 0.85), (0.315, 0.0680, 0.075, -0.085, -0.006, 0.70, 0.85), (0.420, 0.0685, 0.080, -0.082, -0.002, 0.66, 0.85), (0.550, 0.0670, 0.082, -0.073, 0.002, 0.64, 0.85),
        (0.786, 0.0560, 0.082, -0.0565, 0.010, 0.66, 0.85), (0.950, 0.0475, 0.078, -0.030, 0.022, 0.72, 0.85), (1.069, 0.0430, 0.069, -0.012, 0.029, 0.82, 0.9), (1.092, 0.0370, 0.062, -0.006, 0.029, 0.92, 0.95)]), skin, 5, 80)
    body = hull.point
    camera_bay(g, hull, X(0.0979), X(0.0301))
    turret(g, P(0.052, 0, -0.040), 0.0345 * s, skin, 0.30, 0.008, "Lens")
    crown = lambda d: body(X(d), pi / 2)[2]
    keel = lambda d: body(X(d), DOWN)[2]

    def back(x, y, gap):
        """The top of the hull as a surface of (x, y)."""
        wide, _, _, _, e, _ = sample(hull.rows, x)
        return (x, y, body(x, acos(min(1, abs(y) / wide) ** (1 / e)))[2] + gap)

    round_seams(g, hull, [X(0.112)], dark, bolts=0, width=0.0026)
    round_seams(g, hull, [X(0.130)], seam, 0.0, pi, 0, 0.0016)
    round_seams(g, hull, [X(1.050)], seam, bolts=20, width=0.0018)
    seams(g, body, [[(X(0.13), a), (X(1.05), a)] for a in (-0.10, pi + 0.10)], 0.0014, seam)
    # The long lid narrows behind the wings to a latch.
    half = [(0.215, 0.0), (0.216, 0.026), (0.222, 0.035), (0.236, 0.039), (0.40, 0.043), (0.47, 0.042), (0.56, 0.033), (0.68, 0.029), (0.700, 0.026), (0.706, 0.018), (0.707, 0.0)]
    edge = k.curve([(X(d), y * s, 0) for d, y in half], 5)
    outline = [(p.x, p.y) for p in edge] + [(p.x, -p.y) for p in reversed(edge)]
    seams(g, back, [outline], 0.0026, dark)
    k.tile(g, "Lid", back, [(X(0.46) + (x - X(0.46)) * 0.990, y * 0.955) for x, y in outline[:-1]], skin, 0.0030, (0, 0, 1), 9, 0.03)
    g.box("Latch plate", P(0.716, 0, 0.0) + Vector((0, 0, crown(0.716) + 0.002)), (0.036, 0.020, 0.004), dark, 0.001)
    knob(g, back, X(0.722), 0.0, 0.0065, 0.0110, dark, "Steel")
    g.box("Latch key", (X(0.728), 0.013, crown(0.728) + 0.011), (0.012, 0.030, 0.0026), "Alloy", 0.001)
    # A cooled electronics bay behind the lid, with a camera that looks up.
    c = [(X(0.735), -0.030 * s), (X(0.735), 0.030 * s), (X(0.835), 0.026 * s), (X(0.835), -0.026 * s)]
    seams(g, back, [[*c, c[0]]], 0.0020, seam)
    for i in range(9):
        y = (i - 4) * 0.0062
        g.box("Cooling rib", (X(0.758), y, crown(0.758) + 0.0022), (0.044, 0.0022, 0.0050), "Pewter")
    fasteners(g, back, [(X(d), f * 0.027 * s) for d in (0.739, 0.778, 0.828) for f in (1, -1)], 0.0021)
    c = Vector((X(0.806), 0, crown(0.806)))
    g.tube("Upper eye rim", c - Vector((0, 0, 0.001)), c + Vector((0, 0, 0.004)), 0.0215, "Pewter", 0.0190, 32)
    g.ball("Upper eye", c + Vector((0, 0, 0.002)), (0.0150, 0.0150, 0.0110), "MissileBlack", 28, 12)
    g.ball("Upper eye glass", c + Vector((0, 0, 0.009)), (0.0070, 0.0070, 0.0055), "LensBlue", 18, 8)
    for d in (0.868, 0.892):
        for f in (1, -1):
            knob(g, back, X(d), f * 0.021 * s, 0.0055, 0.0075, dark)
    # The front fairing carries a whip that points ahead; two stub aerials stand at the wing roots.
    base = crown(0.185)
    with k.placed(g, Matrix.Translation((X(0.185), 0, base))):
        fin = [[(x + 0.5 * z, w * q, z) for x, q in ((0.036, 0.0), (0.026, 0.8), (0.0, 1.0), (-0.030, 0.6), (-0.046, 0.0), (-0.030, -0.6), (0.0, -1.0), (0.026, -0.8))] for z, w in ((-0.006, 0.0135), (0.004, 0.0100), (0.018, 0.0075), (0.034, 0.0070), (0.040, 0.0045))]
        g.loft("Aerial fairing", fin, skin)
        g.tube("Whip root", (0.040, 0, 0.034), (0.066, 0, 0.034), 0.0058, dark, 0.0030, 16)
        g.tube("Whip aerial", (0.064, 0, 0.034), (0.112, 0, 0.032), 0.0018, dark, 0.0014, 8)
    for f in (1, -1):
        c = P(0.408, f * 0.057, 0.0) + Vector((0, 0, body(X(0.408), pi / 2 - f * 0.55)[2]))
        g.tube("Stub nut", c - Vector((0, 0, 0.004)), c + Vector((0, 0, 0.006)), 0.0115, "Gold", n=6)
        g.tube("Stub base", c + Vector((0, 0, 0.005)), c + Vector((0, 0, 0.018)), 0.0125, dark, 0.0115, 20)
        g.tube("Stub aerial", c + Vector((0, 0, 0.018)), c + Vector((0, 0, 0.054)), 0.0095, dark, 0.0078, 20)
        g.tube("Stub cap", c + Vector((0, 0, 0.054)), c + Vector((0, 0, 0.058)), 0.0078, dark, 0.0055, 20)
        flank = hull.flank(f)
        at = lambda d, up, flank=flank, f=f: lambda a, b, gap: flank(X(d) - f * a, up * s + b, gap)
        knob(g, flank, X(0.126), 0.004, 0.0085, 0.0060, dark, "Launcher")
        stencil(g, flank, "LELEKA-100", X(0.275), 0.006, 0.150, "LelInk", True, 1.0, f > 0)
        stencil(g, flank, "4649", X(0.80), 0.010, 0.062, "LelInk", True, 1.0, f > 0)
        k.flag(g, at(0.905, 0.010), 0.050, 0.030, UKRAINE)
        fasteners(g, flank, [(X(lerp(0.16, 1.03, i / 28)), -0.020) for i in range(29)], 0.0014)
        tip = Vector(flank(X(0.62), -0.012, 0))
        g.tube("Pressure port", tip, tip + Vector((0, f * 0.003, 0)), 0.0042, "Steel", n=14)

    # Fairings under the body: the launch shoe in front, a keel that guards the propeller behind.
    shoe = Hull(g, "Launch shoe", drawn(s, nose, [(0.150, 0.008, -0.060, -0.080, -0.070, 1, 0.9), (0.172, 0.030, -0.055, -0.106, -0.068, 1, 0.7), (0.200, 0.041, -0.050, -0.121, -0.068, 1, 0.6), (0.260, 0.044, -0.050, -0.127, -0.068, 1, 0.55), (0.330, 0.042, -0.050, -0.126, -0.068, 1, 0.55), (0.380, 0.033, -0.050, -0.113, -0.068, 1, 0.65), (0.426, 0.008, -0.055, -0.083, -0.068, 1, 0.9)]), skin, 5, 56)
    rail = Hull(g, "Keel", drawn(s, nose, [(0.720, 0.005, -0.040, -0.0605, -0.050, 1, 1), (0.780, 0.016, -0.030, -0.076, -0.046, 1, 0.9), (0.850, 0.021, -0.020, -0.102, -0.042, 1, 0.8), (0.915, 0.021, -0.010, -0.121, -0.040, 1, 0.75), (0.975, 0.019, 0.0, -0.122, -0.036, 1, 0.75), (1.000, 0.016, 0.0, -0.106, -0.030, 1, 0.8), (1.030, 0.011, 0.004, -0.066, -0.015, 1, 0.9), (1.058, 0.006, 0.006, -0.020, -0.002, 1, 1)]), skin, 5, 48)
    for part, d0, d1 in ((shoe, 0.200, 0.360), (rail, 0.86, 0.985)):
        part.obj["flat"] = part.obj["lit"] = True  # shadows would look ragged where it leaves the slim body
        seams(g, part.point, [[(X(d0), a), (X(d1), a)] for a in (DOWN - 0.85, DOWN + 0.85)], 0.0016, seam)
        fasteners(g, part.point, [(X(lerp(d0 + 0.008, d1 - 0.008, i / 6)), a) for i in range(7) for a in (DOWN - 1.0, DOWN + 1.0)], 0.0016)
    low = shoe.point(X(0.30), DOWN)[2]
    g.box("Hook plate", (X(0.300), 0, low - 0.0015), (0.074, 0.018, 0.005), "Alloy", 0.001)
    with k.placed(g, Matrix.Translation((X(0.312), 0, low - 0.003))):
        plate(g, "Launch hook", [(0.020, 0.0), (0.030, -0.010), (0.012, -0.016), (0.002, -0.024), (-0.016, -0.018), (-0.016, 0.0)], 0.0090, "Alloy", 0.12)
    for dx in (0.026, -0.026):
        g.tube("Hook screw", (X(0.300) + dx, 0, low - 0.004), (X(0.300) + dx, 0, low - 0.0062), 0.0034, "Bolt", n=6)
    low = rail.point(X(0.945), DOWN)[2]
    with k.placed(g, Matrix.Translation((X(0.945), 0, low))):
        plate(g, "Skid shoe", [(0.052, 0.003), (0.040, -0.009), (-0.018, -0.015), (-0.034, -0.012), (-0.040, 0.003)], 0.0120, "Launcher", 0.10)
    seams(g, body, [rounded(X(0.60), X(0.46), DOWN - 0.42, DOWN + 0.42, 0.3)], 0.0022, seam)
    fasteners(g, body, [(X(lerp(0.47, 0.59, i / 4)), a) for i in range(5) for a in (DOWN - 0.36, DOWN + 0.36)], 0.0018)
    c = Vector((X(0.655), 0, keel(0.655)))
    g.tube("Belly lamp base", c + Vector((0, 0, 0.002)), c - Vector((0, 0, 0.003)), 0.0085, "Alloy", n=16)
    g.ball("Belly lamp", c - Vector((0, 0, 0.003)), (0.0065, 0.0065, 0.0065), "Ice", 16, 8)

    # Broad wings with rounded tips, held on by black knobs.
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    z = 0.0565
    span = [(0.045, 0.4206, 0.3220, z, 0.044), (0.30, 0.4206, 0.3220, z, 0.043), (0.50, 0.4240, 0.3180, z + 0.001, 0.042), (0.641, 0.4320, 0.3085, z + 0.001, 0.040), (0.735, 0.4490, 0.2895, z + 0.002, 0.037), (0.839, 0.4860, 0.2470, z + 0.004, 0.032), (0.923, 0.5240, 0.2000, z + 0.008, 0.024), (0.965, 0.5660, 0.1420, z + 0.011, 0.015), (0.990, 0.6300, 0.0450, z + 0.013, 0.005)]
    for f in (1, -1):
        w = g.wing(k.smooth_rows(panelled(s, nose, span), 4), skin, f, "Wing", None, borders=[s * 0.04 * i for i in range(2, 25)])
        w.obj["flat"] = True
        joints(g, w, seam, dark, [m(0.460, 0.838, 0.800)], [m(0.08, 0.83, 0.26)], [(0.076 * s, 0.02, 0.985), (0.842 * s, 0.03, 0.985)], [m(0.10, 0.82, 0.29, 34), m(0.10, 0.44, 0.955, 16)], width=0.0016)
        for face in (1, -1):
            on = lambda y, u, gap, w=w, face=face: w.at(y, u, face, gap)
            hatch(g, on, 0.598 * s, 0.660 * s, 0.24, 0.46, seam, "Bolt", (3, 3), 0.14, 0.0017, r=0.0018)
            knob(g, on, 0.098 * s, 0.26, 0.0068, 0.0070, dark, "Launcher")
            knob(g, on, 0.098 * s, 0.62, 0.0068, 0.0070, dark, "Launcher")
        k.linkage(g, w, 0.630 * s, 0.800, 0.100, 0.016, -1, dark)
        hatch(g, lambda y, u, gap, w=w: w.at(y, u, 1, gap), 0.430 * s, 0.530 * s, 0.25, 0.47, seam, "Bolt", (5, 4), 0.12, 0.0017, r=0.0016)
        roundel(g, on_wing(w, 0.730 * s, 0.46, 1), 0.052)
        roundel(g, on_wing(w, 0.730 * s, 0.46, -1), 0.052)
        wing_text(g, w, "4649" if f > 0 else "6412", 0.150 * s, 0.46, 0.066, "LelInk", 1)
        wing_text(g, w, "ARMED FORCES", 0.295 * s, 0.39, 0.215, "LelInk", 1)
        wing_text(g, w, "OF UKRAINE", 0.295 * s, 0.53, 0.175, "LelInk", 1)
        wing_text(g, w, "4649" if f > 0 else "6412", 0.340 * s, 0.46, 0.150, "LelInk", -1)
        tip_light(g, w, 0.900 * s, 0.05, 0.55)
        wicks(g, w, [s * (0.50 + 0.14 * i) for i in range(3)], 0.018)
        # The V-tail and its two moving halves.
        tail = g.wing(k.smooth_rows(panelled(s, nose, [(0.030, 0.822, 0.1580, 0.050, 0.018), (0.068, 0.848, 0.1506, 0.0750, 0.0175), (0.160, 0.9195, 0.1330, 0.1335, 0.015), (0.245, 0.986, 0.1160, 0.1877, 0.012), (0.262, 1.004, 0.1060, 0.1985, 0.009), (0.270, 1.030, 0.0700, 0.2035, 0.004)]), 3), skin, f, "Tail", None, borders=[s * 0.02 * i for i in range(2, 14)])
        joints(g, tail, seam, dark, [m(0.078, 0.246, 0.680)], [], [(0.070 * s, 0.02, 0.985)], [m(0.085, 0.245, 0.27, 10)], width=0.0016)
        for face in (1, -1):
            on = lambda y, u, gap, w=tail, face=face: w.at(y, u, face, gap)
            hatch(g, on, 0.112 * s, 0.146 * s, 0.30, 0.52, seam, "Bolt", (3, 3), 0.14, 0.0015, r=0.0015)
            k.linkage(g, tail, 0.130 * s, 0.680, 0.050, 0.013, face, dark)
        wing_text(g, tail, "4647", 0.175 * s, 0.36, 0.050, "LelInk", 1)
        k.flag(g, on_wing(tail, 0.205 * s, 0.50, 1), 0.044, 0.028, UKRAINE)
        for d in (0.875, 0.985):
            knob(g, body, X(d), pi / 2 - f * 0.92, 0.0060, 0.0080, dark)
        g.ball("Tail light", Vector(tail.at(0.255 * s, 0.98, 1, 0)), (0.005, 0.004, 0.004), "Ice", 12, 8)
    # The video aerial near one tip.
    for up in (1, -1):
        c = P(0.575, -0.872, z + 0.006 + up * 0.012)
        g.tube("Video aerial base", c, c + Vector((0, 0, up * 0.010)), 0.0062, dark, 0.0050, 14)
        g.line("Video aerial", [c + Vector((0, 0, up * 0.008)), c + Vector((-0.004, -0.004, up * 0.050)), c + Vector((-0.012, -0.012, up * 0.086))], 0.0026, dark, 8)
        g.ball("Aerial tip", c + Vector((-0.0125, -0.0125, up * 0.089)), (0.0040, 0.0040, 0.0060), dark, 10, 8)

    # A small electric motor and its two-blade propeller.
    z = 0.029 * s
    turned(g, "Motor mount", [(X(1.090), 0.034), (X(1.097), 0.032), (X(1.099), 0.025)], "Pewter", 32, (0, 0, z))
    turned(g, "Motor", [(X(1.098), 0.022), (X(1.101), 0.0240), (X(1.116), 0.0240), (X(1.119), 0.019)], "Launcher", 32, (0, 0, z))
    for i in range(10):
        a = i * pi / 5
        g.box("Motor slot", (X(1.1085), 0.0240 * cos(a), z + 0.0240 * sin(a)), (0.012, 0.0020, 0.0044), "MissileBlack", rotation=Matrix.Rotation(a, 4, "X"))
    k.propeller(g, (X(1.130), 0, z), 0.149 * s, 0.027, 2, -1, "Carbon", "Steel", "X", 1.25, 0.9, "Launcher")
    k.quiet(g)


def shark(g):
    s, nose = 3.48 / 3.40, 0.78
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark = "ShaSkin", "ShaSeam", "Seal"
    # A broad shark's head that overhangs the camera, then a long taper to the motor.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.000, 0.005, -0.005, -0.015, -0.010, 1, 1), (0.008, 0.021, 0.004, -0.021, -0.010, 1, 1), (0.035, 0.043, 0.018, -0.029, -0.009, 0.95, 0.9), (0.067, 0.058, 0.030, -0.033, -0.009, 0.92, 0.85), (0.105, 0.071, 0.040, -0.036, -0.008, 0.9, 0.75), (0.150, 0.081, 0.052, -0.036, -0.007, 0.9, 0.7), (0.202, 0.090, 0.063, -0.037, -0.006, 0.9, 0.65),
        (0.209, 0.091, 0.064, -0.077, -0.006, 0.9, 0.85), (0.272, 0.100, 0.076, -0.092, -0.005, 0.9, 0.9), (0.362, 0.108, 0.088, -0.100, -0.004, 0.9, 0.9), (0.515, 0.112, 0.099, -0.099, 0.0, 0.9, 0.9), (0.708, 0.107, 0.099, -0.088, 0.003, 0.9, 0.9), (0.919, 0.090, 0.093, -0.074, 0.008, 0.9, 0.9),
        (1.100, 0.073, 0.082, -0.056, 0.012, 0.9, 0.9), (1.260, 0.061, 0.071, -0.042, 0.014, 0.9, 0.9), (1.380, 0.054, 0.059, -0.036, 0.012, 0.92, 0.92), (1.480, 0.048, 0.048, -0.032, 0.008, 0.95, 0.95), (1.500, 0.043, 0.043, -0.028, 0.008, 1, 1)]), skin, 5, 80)
    body = hull.point
    camera_bay(g, hull, X(0.2089), X(0.1051))
    turret(g, P(0.156, 0, -0.077), 0.050 * s, "Launcher", 0.32, 0.012, "Lens")
    crown = lambda d: body(X(d), pi / 2)[2]
    keel = lambda d: body(X(d), DOWN)[2]
    # The lid runs back from the nose to a latch between the wings; two more covers follow it.
    lid = [(0.018, 0.30), (0.080, 0.40), (0.220, 0.50), (0.400, 0.58), (0.560, 0.66), (0.610, 0.92), (0.624, 1.25), (0.626, pi / 2)]
    edge = k.curve([(X(d), a, 0) for d, a in lid], 6)
    seams(g, body, [[(p.x, p.y) for p in edge], [(p.x, pi - p.y) for p in edge]], 0.0028, dark)
    fasteners(g, body, [(p.x, q) for p in edge[6:-3:2] for q in (p.y - 0.07, pi - p.y + 0.07)], 0.0018)
    seams(g, body, [[(X(0.626), pi / 2), (X(1.49), pi / 2)]], 0.0018, seam)
    round_seams(g, hull, [X(0.945)], seam, bolts=36, width=0.0022)
    round_seams(g, hull, [X(1.470)], seam, bolts=24, width=0.0022)
    round_seams(g, hull, [X(0.300)], seam, pi + 0.95, 2 * pi - 0.95, 12, 0.0020)
    for d0, d1, w in ((0.68, 0.86, 0.46), (1.02, 1.18, 0.50)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (7, 5), 0.10, 0.0020, r=0.0017)
    for d0, d1, w in ((0.315, 0.440, 0.55), (0.52, 0.68, 0.55), (0.74, 0.88, 0.50)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (6, 6), 0.10, 0.0021, r=0.0017)
    c = Vector((X(0.512), 0, crown(0.512)))
    g.box("Lid latch", c + Vector((0, 0, 0.0006)), (0.030, 0.034, 0.0036), "Pewter", 0.001)
    g.tube("Latch screw", c + Vector((0, 0, 0.002)), c + Vector((0, 0, 0.0038)), 0.0060, "Bolt", n=16)
    for d in (0.385, 0.655):
        knob(g, body, X(d), pi / 2, 0.0065, 0.0055)

    # Red lips, white teeth and an eye on each side.
    top = [(0.216, -0.43), (0.232, -0.345), (0.260, -0.305), (0.300, -0.310), (0.340, -0.350), (0.372, -0.405), (0.396, -0.470)]
    low = [(0.216, -0.43), (0.224, -0.66), (0.248, -0.82), (0.285, -0.86), (0.325, -0.76), (0.365, -0.62), (0.396, -0.470)]
    for f in (1, -1):
        flank = hull.flank(f)
        jaw = lambda x, a, gap, f=f: body(x, a if f > 0 else pi - a, gap)
        at = lambda d, up, flank=flank, f=f: lambda a, b, gap: flank(X(d) - f * a, up * s + b, gap)
        over, under = ([(p.x, p.y) for p in k.curve([(X(d), a, 0) for d, a in line], 5)] for line in (top, low))
        lips = over + under[-2:0:-1]
        k.tile(g, "Mouth", jaw, lips, "MissileBlack", 0.0010, (0, f, 0), 9, 0.02)
        seams(g, jaw, [lips + lips[:1]], 0.0070, "ShaRed", 0.0014, 0.01)
        for line, n, reach in ((over, 11, 0.52), (under, 10, 0.44)):
            other = under if line is over else over
            spot = lambda row, t: Vector(row[min(len(row) - 1, round(t * (len(row) - 1)))])
            for i in range(n):
                t0, t1 = 0.09 + 0.80 * i / n, 0.09 + 0.80 * (i + 0.90) / n
                a, b, c = spot(line, t0), spot(line, t1), spot(line, (t0 + t1) / 2).lerp(spot(other, (t0 + t1) / 2), reach)
                k.tile(g, "Tooth", jaw, [tuple(a), tuple(b), tuple(c)], "ShaTooth", 0.0020, (0, f, 0), 3, 0.02)
        white = at(0.236, 0.028)
        lens = lambda w, h, dx=0.0: [(dx + w * cos(q), h * sin(q)) for q in (i * pi / 10 for i in range(20))]
        k.tile(g, "Eye rim", white, lens(0.0165, 0.0100), "ShaRed", 0.0012, (0, f, 0), 3, 0.02)
        k.tile(g, "Eye", white, lens(0.0125, 0.0070), "ShaTooth", 0.0018, (0, f, 0), 3, 0.02)
        k.tile(g, "Pupil", white, lens(0.0044, 0.0056, f * 0.003), "MissileBlack", 0.0024, (0, f, 0), 3, 0.02)
        label(g, at(0.092, 0.002), "ОБЕРЕЖНО!", 0.036, 0.013)
        label(g, at(0.835, 0.046), "НЕ БРАТИСЯ", 0.056, 0.018)
        # A gold port near the nose, pairs of vents on the shoulder and a slot at the tail.
        tip = Vector(flank(X(0.045), 0.008 * s, 0))
        g.tube("Nose port", tip - Vector((0, f * 0.002, 0)), tip + Vector((0.002, f * 0.005, 0)), 0.0068, "Gold", 0.0055, 18)
        g.tube("Nose jet", tip + Vector((0, f * 0.004, 0)), tip + Vector((0.010, f * 0.009, 0)), 0.0026, dark, n=12)
        for a in (0.84, 1.10):
            a0, a1 = (a - 0.10, a + 0.10) if f > 0 else (pi - a - 0.10, pi - a + 0.10)
            k.tile(g, "Vent", body, [(X(0.518), a0), (X(0.462), a0), (X(0.462), a1), (X(0.518), a1)], "MissileBlack", 0.0010, (0, f, 1), 3, 0.02)
            for i in range(5):
                x = X(lerp(0.468, 0.512, i / 4))
                g.tube("Vent bar", body(x, a0, 0.0015), body(x, a1, 0.0015), 0.0013, "Pewter", n=6)
        k.tile(g, "Tail slot", flank, [(X(1.424), -0.024), (X(1.372), -0.024), (X(1.372), -0.012), (X(1.424), -0.012)], "MissileBlack", 0.0012, (0, f, 0), 2, 0.02)
        stencil(g, flank, "S16", X(1.318), 0.004, 0.028, "ShaRed", True, 1.0, f > 0)
        arrow = [(X(1.345), 0.014), (X(1.435), 0.014), (X(1.435), 0.006), (X(1.468), 0.022), (X(1.435), 0.038), (X(1.435), 0.030), (X(1.345), 0.030)]
        seams(g, flank, [arrow + arrow[:1]], 0.0022, "ShaRed", step=0.01)
        stencil(g, flank, "ОБЕРЕЖНО", X(1.392), 0.0215, 0.070, "ShaRed", True, 1.0, f > 0)
        stencil(g, flank, "SHARK", X(1.045), 0.012, 0.115, dark, True, 1.0, f > 0)
        k.flag(g, at(1.180, 0.016), 0.052, 0.032, UKRAINE)
        fasteners(g, flank, [(X(lerp(0.66, 1.44, i / 24)), -0.030 * s) for i in range(25)], 0.0014)
        for d in (0.470, 0.700):  # hooks for the catapult's cradle
            c = Vector(body(X(d), DOWN + f * 0.62))
            g.box("Cradle hook", c + Vector((0, 0, -0.005)), (0.032, 0.011, 0.016), "Launcher", 0.002)
            g.tube("Hook pin", c + Vector((0.017, 0, -0.010)), c + Vector((-0.017, 0, -0.010)), 0.0034, "Steel", n=10)

    # The fin under the body keeps the propeller off the ground.
    fin = Hull(g, "Keel", drawn(s, nose, [(0.895, 0.004, -0.040, -0.0765, -0.055, 1, 1), (0.960, 0.017, -0.040, -0.108, -0.050, 1, 0.9), (1.030, 0.022, -0.030, -0.146, -0.044, 1, 0.8), (1.075, 0.022, -0.020, -0.167, -0.040, 1, 0.75), (1.112, 0.021, -0.020, -0.163, -0.036, 1, 0.75), (1.142, 0.018, -0.010, -0.134, -0.032, 1, 0.8), (1.190, 0.014, -0.005, -0.088, -0.028, 1, 0.9), (1.260, 0.008, 0.0, -0.053, -0.024, 1, 1), (1.320, 0.004, 0.002, -0.037, -0.020, 1, 1)]), skin, 5, 48)
    fin.obj["flat"] = fin.obj["lit"] = True
    seams(g, fin.point, [[(X(0.99), a), (X(1.12), a)] for a in (DOWN - 0.95, DOWN + 0.95)], 0.0016, seam)
    foot = fin.point(X(1.090), DOWN)[2]
    with k.placed(g, Matrix.Translation((X(1.088), 0, foot))):
        plate(g, "Skid shoe", [(0.052, 0.016), (0.030, -0.004), (-0.022, -0.006), (-0.036, 0.004), (-0.040, 0.020)], 0.0170, "Launcher", 0.10)
    c = Vector((X(0.600), 0, keel(0.600)))
    g.tube("Belly lamp base", c + Vector((0, 0, 0.002)), c - Vector((0, 0, 0.003)), 0.0095, "Alloy", n=18)
    g.ball("Belly lamp", c - Vector((0, 0, 0.003)), (0.0072, 0.0072, 0.0070), "Ice", 16, 8)
    k.blade(g, X(0.710), 0, keel(0.710), 0.045, 0.040, dark, 0.35, False)

    # Long wings with a flared root and a swept, pointed tip.
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    span = [(0.060, 0.470, 0.340, -0.022, 0.054), (0.115, 0.485, 0.305, -0.021, 0.046), (0.200, 0.498, 0.256, -0.019, 0.039), (0.300, 0.503, 0.224, -0.016, 0.034), (0.440, 0.507, 0.194, -0.012, 0.029), (0.580, 0.511, 0.176, -0.008, 0.026), (0.820, 0.517, 0.162, -0.001, 0.023), (1.100, 0.524, 0.148, 0.007, 0.020), (1.400, 0.533, 0.133, 0.016, 0.017), (1.500, 0.546, 0.121, 0.019, 0.015), (1.580, 0.572, 0.101, 0.023, 0.012), (1.640, 0.607, 0.074, 0.027, 0.009), (1.680, 0.644, 0.043, 0.031, 0.006), (1.700, 0.676, 0.016, 0.033, 0.003)]
    for f in (1, -1):
        w = g.wing(k.smooth_rows(panelled(s, nose, span), 4), skin, f, "Wing", None, borders=[s * 0.06 * i for i in range(2, 28)])
        w.obj["flat"] = True
        joints(g, w, seam, dark, [m(0.830, 1.440, 0.735)], [m(0.150, 1.46, 0.28)], [(y * s, 0.02, 0.98) for y in (0.160, 0.815)] + [(1.455 * s, 0.02, 0.98)], [m(0.17, 1.44, 0.31, 52), m(0.18, 0.80, 0.90, 24)], width=0.0017)
        for face in (1, -1):
            on = lambda y, u, gap, w=w, face=face: w.at(y, u, face, gap)
            hatch(g, on, 0.980 * s, 1.080 * s, 0.38, 0.62, seam, "Bolt", (4, 3), 0.12, 0.0017, r=0.0016)
            hatch(g, on, 0.340 * s, 0.440 * s, 0.38, 0.62, seam, "Bolt", (4, 3), 0.12, 0.0017, r=0.0016)
            for u in (0.24, 0.66):
                knob(g, on, 0.178 * s, u, 0.0068, 0.0055)
            wing_text(g, w, "НЕ БРАТИСЯ", 1.250 * s, 0.86, 0.130, "FlagYellow", face)
            roundel(g, on_wing(w, 0.620 * s, 0.46, face), 0.050)
        k.linkage(g, w, 1.030 * s, 0.735, 0.036, 0.013, -1, dark)
        wing_text(g, w, "UKRSPECSYSTEMS", 0.400 * s, 0.26, 0.200, dark, 1)
        c = Vector(w.at(0.500 * s, 0.42, -1, 0))
        g.tube("Aerial base", c + Vector((0, 0, 0.002)), c - Vector((0, 0, 0.005)), 0.0120, dark, 0.0110, 20)
        k.blade(g, *(c - Vector((0, 0, 0.004))), 0.042, 0.026, dark, 0.10, False, 0.007)
        tip_light(g, w, 1.600 * s, 0.10, 0.6)
        wicks(g, w, [s * (1.47 + 0.05 * i) for i in range(3)], 0.018)
        # Tail surfaces droop at 32 degrees, each with a moving rear half.
        tail = g.wing(k.smooth_rows(panelled(s, nose, [(0.030, 1.316, 0.184, -0.014, 0.020), (0.060, 1.333, 0.167, -0.033, 0.0185), (0.160, 1.363, 0.137, -0.096, 0.0155), (0.262, 1.394, 0.106, -0.160, 0.012), (0.288, 1.409, 0.090, -0.176, 0.009), (0.300, 1.438, 0.056, -0.184, 0.004)]), 3), skin, f, "Tail", None, borders=[s * 0.02 * i for i in range(2, 15)])
        joints(g, tail, seam, dark, [m(0.074, 0.284, 0.640)], [m(0.070, 0.280, 0.27)], [(0.068 * s, 0.02, 0.98)], [m(0.080, 0.276, 0.31, 12)], width=0.0017)
        for face in (1, -1):
            on = lambda y, u, gap, w=tail, face=face: w.at(y, u, face, gap)
            hatch(g, on, 0.095 * s, 0.135 * s, 0.36, 0.56, seam, "Bolt", (3, 3), 0.14, 0.0015, r=0.0015)
            k.linkage(g, tail, 0.165 * s, 0.640, 0.036, 0.013, face, dark)
            wing_text(g, tail, "НЕ БРАТИСЯ", 0.200 * s, 0.84, 0.105, "FlagYellow", face)
            knob(g, on, 0.080 * s, 0.46, 0.0055, 0.0045)
        tip_light(g, tail, 0.286 * s, 0.50, 0.45)

    # The motor, its fins and a two-blade pusher propeller.
    z = 0.008 * s
    turned(g, "Motor mount", [(X(1.498), 0.0425), (X(1.506), 0.0405), (X(1.510), 0.0330)], "Pewter", 36, (0, 0, z))
    turned(g, "Motor", [(X(1.508), 0.028), (X(1.512), 0.0325), (X(1.545), 0.0325), (X(1.551), 0.026), (X(1.554), 0.012)], "Launcher", 36, (0, 0, z))
    for i in range(14):
        a = i * pi / 7
        g.box("Motor slot", (X(1.529), 0.0325 * cos(a), z + 0.0325 * sin(a)), (0.022, 0.0022, 0.0054), "MissileBlack", rotation=Matrix.Rotation(a, 4, "X"))
    turned(g, "Motor ring", [(X(1.513), 0.0332), (X(1.516), 0.0332)], "Alloy", 36, (0, 0, z))
    k.propeller(g, (X(1.570), 0, z), 0.190 * s, 0.032, 2, 1, "Carbon", "Steel", "X", 1.0, 0.9, "Launcher")
    k.quiet(g)


def vampire(g):
    """Built in hangar units from photographs: six folding arms on a hub, two packs across it, and bare rails below them."""
    shell, sheet, pipe, pack, metal = "VamBody", "VamPlate", "VamTube", "VamPack", "VamMetal"
    span, axis = 0.950, 0.012
    plan = [(0.250, 0.095), (0.180, 0.185), (0.070, 0.222), (-0.070, 0.222), (-0.180, 0.185), (-0.250, 0.095), (-0.250, -0.095), (-0.180, -0.185), (-0.070, -0.222), (0.070, -0.222), (0.180, -0.185), (0.250, -0.095)]
    grown = lambda q: [(x * q, y * q) for x, y in plan]
    screw = lambda x, y, z, r=0.0055, up=1: g.tube("Screw", (x, y, z), (x, y, z + up * r * 0.75), r, "Bolt", n=6)
    # The hub: two carbon plates that grip the arms, a faceted cover and the round aerial housing on it.
    stack(g, "Lower plate", grown(1.06), [(-0.037, 0.992), (-0.036, 1), (-0.031, 1), (-0.030, 0.992)], sheet)
    stack(g, "Upper plate", grown(1.06), [(0.053, 0.992), (0.054, 1), (0.059, 1), (0.060, 0.992)], sheet)
    stack(g, "Hub core", grown(0.80), [(-0.031, 1), (0.055, 1)], "MissileBlack")
    stack(g, "Hub cover", plan, [(0.060, 1), (0.108, 1), (0.142, 0.80), (0.146, 0.77)], shell)
    for i, (x, y) in enumerate(plan):
        u, v = plan[(i + 1) % len(plan)]
        for t in (0.15, 0.85):
            a, b = lerp(x, u, t) * 1.03, lerp(y, v, t) * 1.03
            screw(a, b, -0.037, 0.0060, -1)
            screw(a, b, 0.060, 0.0050)
        out = Vector((y - v, u - x, 0)).normalized() * (1 if (y - v) * (x + u) + (u - x) * (y + v) > 0 else -1)
        middle = Vector(((x + u) / 2, (y + v) / 2, 0.084))
        g.tube("Cover screw", middle - out * 0.001, middle + out * 0.0028, 0.0050, "Bolt", n=12)
        g.tube("Standoff", (lerp(x, u, 0.5) * 0.97, lerp(y, v, 0.5) * 0.97, -0.031), (lerp(x, u, 0.5) * 0.97, lerp(y, v, 0.5) * 0.97, 0.054), 0.0062, "Alloy", n=10)
    for i in range(10):
        a = (i + 0.5) * pi / 5
        screw(0.090 * cos(a), 0.090 * sin(a), -0.037, 0.0060, -1)
    dome = [(0.140, 0.086), (0.156, 0.088), (0.157, 0.106), (0.164, 0.110), (0.206, 0.110), (0.210, 0.108), (0.244, 0.088), (0.252, 0.078), (0.256, 0.060), (0.257, 0.001)]
    stack(g, "Aerial housing", [(cos(i * pi / 28), sin(i * pi / 28)) for i in range(56)], dome, shell, 24)
    for z in (0.1585, 0.2080):
        g.torus("Housing joint", (0, 0, z), (0, 0, 1), 0.1085, 0.0016, "MissileBlack", 56, 5)
    for i in range(8):
        a = (i + 0.5) * pi / 4
        g.tube("Housing screw", (0.109 * cos(a), 0.109 * sin(a), 0.180), (0.1125 * cos(a), 0.1125 * sin(a), 0.180), 0.0046, "Bolt", n=10)
    deck = lambda x, y, gap: (x, y, 0.146 + gap)
    k.outward(k.letters(g, "VAMPIRE", 0.115, lambda a, b: deck(0.154 - b, a, 0.0016), "Fog"), Vector((0, 0, 1)))
    k.flag(g, lambda a, b, gap: deck(-0.150 - b, a, gap), 0.060, 0.036, UKRAINE)
    for x, y, blue in ((-0.205, 0.165, False), (-0.205, -0.165, True), (0.205, 0.165, False), (0.205, -0.165, False)):
        with k.placed(g, Matrix.Translation((x, y, 0.060)) @ Matrix.Rotation(-0.12 if x > 0 else 0.12, 4, "Y")):
            g.box("Paddle clip", (0, 0, 0.012), (0.026, 0.034, 0.026), metal, 0.003)
            g.box("Paddle aerial", (0, 0, 0.092), (0.012, 0.030, 0.150), shell, 0.004)
            g.box("Paddle label", (0, 0, 0.120 if blue else 0.150), (0.0128, 0.0308, 0.034 if blue else 0.008), "FlagBlue" if blue else "Fog", 0.001)
    for f in (1, -1):  # ring pins that lock the side arms, and the power switches
        g.tube("Lock pin", (0.055, f * 0.228, 0.058), (0.055, f * 0.228, 0.078), 0.0045, "Steel", n=10)
        g.torus("Pin ring", (0.055, f * 0.236, 0.092), (0.4, 1, 0), 0.0150, 0.0022, "Steel", 24, 6)
        g.box("Power socket", (-0.120, f * 0.200, 0.012), (0.050, 0.030, 0.026), "Launcher", 0.003)
        for dx in (0.012, -0.012):
            g.tube("Socket contact", (-0.120 + dx, f * 0.214, 0.012), (-0.120 + dx, f * 0.217, 0.012), 0.0062, "Gold", n=12)

    # Each arm: a clamped root, a folding joint, a carbon tube and a caged motor.
    for i in range(6):
        a = pi / 6 + i * pi / 3
        with k.placed(g, Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((0, 0, axis))):
            g.tube("Arm root", (0.120, 0, 0), (0.400, 0, 0), 0.0245, pipe, n=28)
            g.box("Root clamp", (0.205, 0, 0), (0.050, 0.070, 0.080), metal, 0.006)
            g.tube("Root collar", (0.232, 0, 0), (0.262, 0, 0), 0.0320, sheet, 0.0295, 28)
            for x in (0.345, 0.392):
                g.tube("Fold collar", (x, 0, 0), (x + 0.030, 0, 0), 0.0350, metal, n=28)
                for f in (1, -1):
                    g.box("Collar ear", (x + 0.015, f * 0.038, 0), (0.024, 0.018, 0.026), metal, 0.003)
                    g.tube("Collar bolt", (x + 0.015, f * 0.041, -0.017), (x + 0.015, f * 0.041, 0.017), 0.0046, "Bolt", n=8)
            g.tube("Fold hinge", (0.381, -0.034, -0.026), (0.381, -0.034, 0.026), 0.0085, "Steel", n=16)
            g.box("Fold latch", (0.381, 0.044, 0.004), (0.060, 0.009, 0.018), "Alloy", 0.002)
            g.tube("Latch knob", (0.381, 0.046, 0.004), (0.381, 0.058, 0.004), 0.0085, "Launcher", n=14)
            g.tube("Arm tube", (0.400, 0, 0), (0.872, 0, 0), 0.0265, pipe, n=28)
            for x in (0.445, 0.560, 0.690):
                g.torus("Cable tie", (x, 0, 0), (1, 0, 0), 0.0268, 0.0016, "Seal", 28, 5)
                g.box("Tie lock", (x, 0, -0.0285), (0.0065, 0.0065, 0.0050), "Seal")
            g.line("Motor lead", [(0.430, 0.006, -0.0290), (0.560, -0.003, -0.0300), (0.690, 0.005, -0.0300), (0.830, 0, -0.0290)], 0.0042, "Sole", 8)
            g.box("Arm tag", (0.625, 0, 0.0262), (0.052, 0.020, 0.0016), "Fog", 0.0005)
            for x in (0.826, 0.866):
                g.tube("Motor clamp", (x, 0, 0), (x + 0.024, 0, 0), 0.0345, metal, n=28)
                for f in (1, -1):
                    g.tube("Clamp bolt", (x + 0.012, f * 0.034, -0.014), (x + 0.012, f * 0.034, 0.014), 0.0046, "Bolt", n=8)
            g.box("Lamp base", (0.846, 0, -0.0365), (0.052, 0.026, 0.008), metal, 0.002)
            g.ball("Arm lamp", (0.846, 0, -0.0420), (0.0230, 0.0110, 0.0085), "Red" if cos(a) > 0.1 else "Ice" if cos(a) > -0.1 else "Jade", 18, 8)
        c = Vector((span * cos(a), span * sin(a), axis))
        up = lambda z: c + Vector((0, 0, z))
        g.tube("Motor base", up(-0.030), up(-0.018), 0.0660, metal, n=36)
        g.tube("Motor stator", up(-0.018), up(0.002), 0.0600, "Launcher", n=36)
        g.tube("Motor bell", up(0.004), up(0.058), 0.0720, shell, n=44)
        g.tube("Motor cap", up(0.058), up(0.068), 0.0720, shell, 0.0560, 44)
        g.torus("Bell band", up(0.0065), (0, 0, 1), 0.0720, 0.0016, "Alloy", 44, 5)
        g.torus("Bell band", up(0.0560), (0, 0, 1), 0.0720, 0.0014, "Pewter", 44, 5)
        g.tube("Bearing cap", up(-0.030), up(-0.036), 0.0260, "Pewter", n=24)
        for j in range(18):
            q = j * pi / 9
            g.box("Bell slot", up(0.031) + Vector((0.0718 * cos(q), 0.0718 * sin(q), 0)), (0.0020, 0.0068, 0.032), "MissileBlack", rotation=Matrix.Rotation(q, 4, "Z"))
            if j % 3 == 0:
                g.box("Cap vent", up(0.0635) + Vector((0.0600 * cos(q), 0.0600 * sin(q), 0)), (0.0120, 0.0090, 0.0060), "MissileBlack", rotation=Matrix.Rotation(q, 4, "Z"))
                g.tube("Base bolt", up(-0.030) + Vector((0.050 * cos(q), 0.050 * sin(q), 0)), up(-0.034) + Vector((0.050 * cos(q), 0.050 * sin(q), 0)), 0.0046, "Bolt", n=6)
        for z in (-0.024, 0.052):  # the cage guards the outer side
            g.line("Cage hoop", [up(z) + Vector((0.0880 * cos(a + q), 0.0880 * sin(a + q), 0)) for q in (lerp(-2.1, 2.1, j / 24) for j in range(25))], 0.0036, metal, 8)
        for q in (-2.1, -1.4, -0.7, 0.0, 0.7, 1.4, 2.1):
            d = Vector((cos(a + q), sin(a + q), 0))
            g.tube("Cage bar", up(-0.024) + d * 0.0880, up(0.052) + d * 0.0880, 0.0036, metal, n=8)
            g.tube("Cage foot", up(-0.024) + d * 0.0600, up(-0.024) + d * 0.0880, 0.0036, metal, n=8)
        g.tube("Motor shaft", up(0.066), up(0.098), 0.0095, "Steel", n=16)
        k.propeller(g, up(0.092), 0.455, 0.056, 2, 1 if i % 2 else -1, "Carbon", "Trim", "Z", 0.55 + 0.9 * i, 0.55, "Pewter", 1)

    # Two taped battery packs lie across the hub in a truss-sided tray, with their leads looped up to it.
    tray = -0.156
    stack(g, "Tray floor", [(0.135, 0.330), (-0.135, 0.330), (-0.135, -0.330), (0.135, -0.330)], [(tray - 0.003, 1), (tray + 0.003, 1)], sheet)
    under = lambda y, x, gap: (x, y, tray - 0.003 - gap)
    for x in (0.066, -0.066):  # lightening holes show the packs above
        for y in (-0.262, -0.158, -0.053, 0.053, 0.158, 0.262):
            hole = rounded(y - 0.040, y + 0.040, x - 0.042, x + 0.042, 0.3)
            k.tile(g, "Tray hole", under, hole[:-1], pack, 0.0008, (0, 0, -1), 2, 0.2)
            seams(g, under, [hole], 0.0050, "MissileBlack")
    fasteners(g, under, [(lerp(-0.320, 0.320, i / 9), x) for i in range(10) for x in (-0.126, 0.0, 0.126)], 0.0042, sides=10)
    for f in (1, -1):
        for z in (tray + 0.005, tray + 0.046):
            g.box("Tray rail", (f * 0.137, 0, z), (0.005, 0.680, 0.008), metal, 0.001)
        for i in range(12):
            y0, y1 = lerp(-0.336, 0.336, i / 12), lerp(-0.336, 0.336, (i + 1) / 12)
            z0, z1 = (tray + 0.007, tray + 0.044) if i % 2 else (tray + 0.044, tray + 0.007)
            g.tube("Tray truss", (f * 0.137, y0, z0), (f * 0.137, y1, z1), 0.0030, metal, n=6)
        g.box("Tray end", (0, f * 0.334, tray + 0.014), (0.270, 0.005, 0.026), metal, 0.001)
        x = f * 0.064
        g.box("Battery pack", (x, 0, -0.108), (0.116, 0.610, 0.086), pack, 0.014)
        for y in (-0.232, -0.075, 0.082, 0.240):
            g.box("Pack tape", (x, y, -0.108), (0.1176, 0.030, 0.0876), "VamBody" if abs(y) > 0.2 else "Fog", 0.0145)
        g.box("Pack label", (x, -0.158, -0.0646), (0.070, 0.074, 0.0012), "Ice", 0.0004)
        for i in range(4):
            g.box("Label line", (x + 0.022 - 0.014 * i, -0.158, -0.0638), (0.0045, 0.056 - 0.010 * (i % 3), 0.0008), "Seal")
        for y in (0.160, -0.010):
            g.box("Strap", (x, y, -0.108), (0.1215, 0.022, 0.0915), "Seal", 0.0150)
            g.box("Strap buckle", (x + f * 0.020, y, -0.0605), (0.030, 0.028, 0.005), "Launcher", 0.001)
        for y in (0.150, -0.150):
            g.box("Tray hanger", (f * 0.150, y, -0.088), (0.012, 0.030, 0.110), metal, 0.002)
            g.box("Hanger foot", (f * 0.150, y, -0.039), (0.034, 0.030, 0.005), metal, 0.001)
            for z in (-0.120, -0.105):
                g.tube("Hanger bolt", (f * 0.155, y, z), (f * 0.160, y, z), 0.0050, "Bolt", n=6)
        # The leads come out at one end of each pack.
        for x, paint in ((0.030, "Red"), (0.052, "Sole"), (-0.030, "Red"), (-0.052, "Sole")):
            g.line("Power lead", k.curve([(x, f * 0.295, -0.098), (x, f * 0.345, -0.096), (x * 1.1, f * 0.385, -0.070), (x * 1.2, f * 0.350, -0.018), (x * 1.3, f * 0.270, -0.006), (x * 1.3, f * 0.200, -0.004)], 7), 0.0078, paint, 12)
            g.tube("Lead plug", (x, f * 0.300, -0.098), (x, f * 0.326, -0.0975), 0.0115, "FlagYellow", n=16)

    # Bare carbon rails under the tray; nothing hangs from them.
    rail = -0.222
    for x in (0.075, -0.075):
        g.tube("Rail", (x, -0.285, rail), (x, 0.285, rail), 0.0120, pipe, n=20)
        for f in (1, -1):
            g.tube("Rail plug", (x, f * 0.283, rail), (x, f * 0.292, rail), 0.0128, "Seal", n=20)
            g.box("Rail post", (x, f * 0.215, (tray + rail) / 2), (0.022, 0.012, tray - rail), metal, 0.002)
            g.box("Rail clamp", (x, f * 0.215, rail), (0.034, 0.024, 0.034), metal, 0.004)
            for dx in (0.011, -0.011):
                g.tube("Clamp screw", (x + dx, f * 0.215, rail - 0.017), (x + dx, f * 0.215, rail - 0.021), 0.0040, "Bolt", n=6)
    for y in (-0.120, -0.040, 0.040, 0.120):
        g.box("Rail tie", (0, y, rail), (0.176, 0.016, 0.010), sheet, 0.002)
        for x in (0.075, -0.075):
            g.tube("Tie band", (x, y - 0.010, rail), (x, y + 0.010, rail), 0.0150, metal, n=20)
            g.tube("Tie screw", (x, y, rail - 0.014), (x, y, rail - 0.0185), 0.0040, "Bolt", n=6)

    # The nose shelf holds the camera, its receiver and a mast.
    shelf = [(0.375, 0.050), (0.350, 0.075), (0.215, 0.090), (0.215, -0.090), (0.350, -0.075), (0.375, -0.050)]
    for z in (-0.034, 0.030):
        stack(g, "Nose shelf", shelf, [(z - 0.0025, 1), (z + 0.0025, 1)], sheet)
    for x, y in ((0.350, 0.056), (0.350, -0.056), (0.270, 0.068), (0.270, -0.068)):
        g.tube("Shelf post", (x, y, -0.032), (x, y, 0.028), 0.0050, "Alloy", n=10)
        screw(x, y, 0.0325, 0.0052)
        screw(x, y, -0.0365, 0.0052, -1)
    g.box("Video sender", (0.300, 0, -0.012), (0.074, 0.070, 0.034), "Launcher", 0.003)
    for i in range(6):
        g.box("Sender fin", (0.275 + 0.010 * i, 0, 0.007), (0.0035, 0.066, 0.008), "Pewter")
    g.tube("Mast foot", (0.310, 0, 0.032), (0.310, 0, 0.044), 0.0260, "Launcher", 0.0160, 24)
    g.tube("Mast", (0.310, 0, 0.044), (0.310, 0, 0.112), 0.0085, pipe, 0.0065, 14)
    g.tube("Mast cap", (0.310, 0, 0.112), (0.310, 0, 0.128), 0.0220, shell, 0.0190, 24)
    turret(g, (0.312, 0, -0.092), 0.040, "Launcher", 0.45, 0.014, "Lens")

    with g.gear():  # four splayed legs on two rubber-tipped skids
        floor = -0.560
        for f in (1, -1):
            g.tube("Skid", (0.440, f * 0.430, floor), (-0.440, f * 0.430, floor), 0.0180, pipe, n=20)
            for e in (1, -1):
                g.tube("Skid bumper", (e * 0.395, f * 0.430, floor), (e * 0.470, f * 0.430, floor), 0.0270, "Rubber", 0.0250, 24)
                for q in (0.410, 0.430, 0.450):
                    g.torus("Bumper rib", (e * q, f * 0.430, floor), (1, 0, 0), 0.0262, 0.0022, "Seal", 24, 5)
                a, b = Vector((e * 0.185, f * 0.190, -0.045)), Vector((e * 0.265, f * 0.430, floor))
                g.box("Leg bracket", a + Vector((0, 0, 0.002)), (0.052, 0.044, 0.022), metal, 0.004)
                g.tube("Leg socket", a, a.lerp(b, 0.10), 0.0215, metal, n=20)
                g.tube("Leg", a, b, 0.0155, pipe, n=20)
                g.tube("Leg pin", a.lerp(b, 0.06) - Vector((0.026, 0, 0)), a.lerp(b, 0.06) + Vector((0.026, 0, 0)), 0.0048, "Bolt", n=8)
                for t in (0.40, 0.58):
                    g.tube("Leg collar", a.lerp(b, t), a.lerp(b, t + 0.035), 0.0210, metal, n=20)
                g.tube("Foot socket", a.lerp(b, 0.92), b, 0.0215, metal, n=20)
                g.tube("Foot tee", b - Vector((0.036, 0, 0)), b + Vector((0.036, 0, 0)), 0.0235, metal, n=20)
                for dx in (0.024, -0.024):
                    g.tube("Tee screw", b + Vector((dx, 0, -0.022)), b + Vector((dx, 0, -0.0265)), 0.0042, "Bolt", n=6)
            t = 0.5975
            a, b = Vector((0.185, f * 0.190, -0.045)).lerp(Vector((0.265, f * 0.430, floor)), t), Vector((-0.185, f * 0.190, -0.045)).lerp(Vector((-0.265, f * 0.430, floor)), t)
            g.tube("Leg brace", a, b, 0.0085, pipe, n=14)
    k.quiet(g)


EXHIBITS = {
    "shark": ("Shark", shark), "vampire": ("Vampire", vampire),
    "liutyi": ("Liutyi", liutyi),
    "fp1": ("FP-1", fp1), "ram2x": ("RAM-2X", ram2x), "leleka": ("Leleka-100", leleka),
}
