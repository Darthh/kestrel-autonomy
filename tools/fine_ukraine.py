"""Detailed builders for the Ukrainian aircraft. Measured in metres from drawings and photographs, then scaled to hangar units.
Exterior art only: they carry nothing."""

from math import cos, pi, sin

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import DOWN, Hull, both_sides, drawn, fasteners, hatch, joints, leg, on_wing, panelled, plate, round_seams, rounded, seams, stencil, tip_light, turned, wicks, wing_text
from fleet_geometry import lerp

PALETTE = {
    "FlagBlue": "2f62b5", "FlagYellow": "e3bd3a",
    "LiuSkin": "9da3a7", "LiuSeam": "5f676c", "LiuDark": "31373b", "LiuLeg": "50585d", "LiuTape": "b4babd",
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


EXHIBITS = {
    "liutyi": ("Liutyi", liutyi),
}
