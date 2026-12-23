"""Detailed builders for the Elbit Hermes 900, the Textron RQ-7B Shadow and the Boeing MQ-28A Ghost Bat.

Measured in metres from published dimensions, drawings and photographs, then scaled to hangar units. Like the rest of the
fleet they carry nothing: exterior art only.
"""

from math import cos, pi, sin, tau

import bmesh
from mathutils import Vector

import fine_kit as k
from fine_kit import DOWN, Hull, blade, both_sides, dome, door, drains, drawn, facing, fairing, fasteners, hatch, joints, leg, louvres, on_fin, on_wing, open_root, outward, panelled, probe, propeller, round_seams, rounded, seams, spinner, spring_leg, stencil, strap, strobe, stub, tile, tip_light, turned, turret, wheel, wicks, wing_text
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "HerSkin": "b6bcbe", "HerDome": "c2c7c8", "HerPanel": "a3a9ac", "HerSeam": "767d81", "HerDark": "2c3034", "HerBlue": "2b47a0", "HerGold": "e2b22c", "HerRed": "c23a30", "HerWhite": "eeeeea", "HerGreen": "2f9a62",
    "ShdSkin": "b3bbc0", "ShdPanel": "9fa8ae", "ShdSeam": "666f75", "ShdDark": "262a2e", "ShdRed": "b8302a", "ShdGold": "d9a72a",
    "GhoSkin": "4b545e", "GhoPanel": "434b54", "GhoSeam": "2b3138", "GhoDark": "181b1f", "GhoEdge": "d8492b", "GhoMark": "c9ced2", "GhoGold": "c79a48",
}


def hermes900(g):
    s, nose = 4.05 / 15.0, 3.95
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    skin, panel, seam, dark = "HerSkin", "HerPanel", "HerSeam", "HerDark"
    step = tau / 80
    # A drooped nose under the satellite dish's tall dome, then a plain round tube to the engine.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.025, -0.140, -0.215, -0.180, 1, 1), (0.05, 0.140, -0.035, -0.295, -0.178, 1, 1), (0.20, 0.260, 0.120, -0.360, -0.160, 1, 0.98), (0.50, 0.375, 0.380, -0.412, -0.120, 1, 0.95), (0.90, 0.450, 0.585, -0.442, -0.080, 1, 0.92),
        (1.35, 0.490, 0.680, -0.458, -0.050, 1, 0.92), (1.80, 0.485, 0.635, -0.455, -0.030, 1, 0.92), (2.30, 0.445, 0.480, -0.430, -0.010, 1, 0.94), (2.80, 0.398, 0.385, -0.400, 0.000, 0.98, 0.96), (3.25, 0.378, 0.372, -0.380, 0.000, 0.96, 0.96),
        (6.30, 0.376, 0.372, -0.380, 0.000, 0.96, 0.96), (6.85, 0.360, 0.360, -0.365, 0.005, 1, 1), (7.25, 0.318, 0.325, -0.310, 0.018, 1, 1), (7.55, 0.268, 0.285, -0.235, 0.028, 1, 1), (7.62, 0.255, 0.272, -0.222, 0.028, 1, 1)]),
        skin, 3, 80, holes=[(X(2.72), X(1.88), DOWN - 3 * step, DOWN + 3 * step, 0.056, "Bay")])
    body = hull.point
    crown, keel = (lambda d: body(X(d), pi / 2)[2]), (lambda d: body(X(d), DOWN)[2])
    low = lambda x, z, gap, f: hull.flank(f)(x, z - sample(hull.rows, x)[3], gap)
    # The dome's skirt: a long seam that drops from the brow and climbs over the back.
    skirt = lambda d: 0.30 + 0.32 * max(0.0, (d - 1.9) / 0.9) ** 2
    k.second_paint(g, hull.obj, dark, lambda c: c.x < X(7.6199))
    rim = [(X(lerp(0.62, 2.80, i / 40)), lerp(skirt(lerp(0.62, 2.80, i / 40)), pi / 2, max(0.0, (i - 30) / 10) ** 2)) for i in range(41)]
    seams(g, body, [rim, [(x, pi - a) for x, a in rim]], 0.0026, seam)
    fasteners(g, body, [(x, a + e) for x, a in rim[1:34] for e in (0.045,)] + [(x, pi - a - 0.045) for x, a in rim[1:34]], 0.0018)
    seams(g, body, [[(X(0.62), lerp(0.30, pi - 0.30, i / 24)) for i in range(25)]], 0.0024, seam)
    round_seams(g, hull, [X(0.62)], seam, pi - 0.30, tau + 0.30, 26)
    round_seams(g, hull, [X(d) for d in (2.98, 5.16, 6.30)], seam, bolts=40)
    round_seams(g, hull, [X(7.10)], seam, bolts=30)
    round_seams(g, hull, [X(d) for d in (1.52, 3.40)], seam, pi, tau, 26)
    seams(g, body, [[(X(3.0), a), (X(6.28), a)] for a in (pi / 2 - 0.62, pi / 2 + 0.62)], 0.0019, seam)

    # Nose: a camera behind glass in the brow, two probes on the cheeks and a landing camera under the chin.
    for f in (1, -1):
        a = Vector(body(X(0.20), -0.05 if f > 0 else pi + 0.05, -0.002))
        probe(g, a, a + Vector((0.42 * s, f * 0.012 * s, 0)), 0.0036, "Alloy", 0.99)
        g.tube("Probe socket", a, a + Vector((0.030, f * 0.0010, 0)), 0.0068, panel, 0.0045, 16)
    tile(g, "Brow camera frame", body, [(X(0.245), pi / 2 - 0.42), (X(0.245), pi / 2 + 0.42), (X(0.145), pi / 2 + 0.50), (X(0.145), pi / 2 - 0.50)], dark, 0.0016, (1, 0, 1))
    tile(g, "Brow camera glass", body, [(X(0.232), pi / 2 - 0.33), (X(0.232), pi / 2 + 0.33), (X(0.160), pi / 2 + 0.38), (X(0.160), pi / 2 - 0.38)], "Cobalt", 0.0024, (1, 0, 1))
    c = P(0.42, 0, -0.45)
    g.ball("Landing camera pod", c, (0.040, 0.024, 0.020), skin, 28, 14)
    turned(g, "Landing camera", [(c.x + 0.033, 0.0112), (c.x + 0.041, 0.0106), (c.x + 0.042, 0.0085)], dark, 22, (0, 0, c.z - 0.003))
    turned(g, "Landing camera glass", [(c.x + 0.0405, 0.0086), (c.x + 0.0436, 0.0044), (c.x + 0.0442, 0.0004)], "Cobalt", 20, (0, 0, c.z - 0.003))
    turret(g, (X(1.60), 0, -0.560 * s), 0.158 * s, "HerDome", 0.30, 0.014)
    seams(g, body, [[(X(1.60) + 0.062 * cos(i * tau / 40), DOWN + 0.40 * sin(i * tau / 40)) for i in range(41)]], 0.0022, seam)

    for f, a0, a1 in both_sides(0.0, 1.0):
        side = lambda x, z, gap, f=f: low(x, z, gap, f)
        stencil(g, side, "HERMES 900", X(2.42), -0.055 * s, 0.350, "HerBlue", True, 1.0, f > 0)
        for i in range(4):  # speed stripes that lead into the name, on the nose side
            z = (0.012 - 0.044 * i) * s
            ahead = X(1.30 + 0.050 * i)
            outward(g.patch("Speed stripe", lambda u, v, z=z, ahead=ahead, side=side: side(lerp(ahead, X(1.72), u), z + (v - 0.5) * 0.0055, 0.0016), "HerBlue", 8, 1), Vector((0, f, 0)))["flat"] = True
        stencil(g, side, "902", X(0.86), -0.160 * s, 0.078, dark, True, 1.0, f > 0)
        stencil(g, side, "4X-UEB", X(4.88), 0.130 * s, 0.150, dark, True, 1.0, f > 0)
        stencil(g, side, "902", X(6.02), 0.130 * s, 0.080, dark, True, 1.0, f > 0)
        for i, text in enumerate(("DANGER", "PROPELLER")):
            stencil(g, side, text, X(6.42), (0.150 - 0.075 * i) * s, 0.060 if i else 0.048, "HerRed", True, 1.0, f > 0)
        wedge = lambda u, v, side=side: side(X(lerp(3.15, 3.53, u)), (-0.075 + 0.085 * v * (1 - abs(2 * u - 1.24) ** 1.0 * 0.8)) * s, 0.0015)
        outward(g.patch("Maker's wedge", wedge, "HerGold", 12, 3), Vector((0, f, 0)))["flat"] = True
        # Doors and covers, and the long payload bay along the lower corner.
        for d0, d1, z0, z1 in ((5.38, 6.10, -0.26, 0.22), (3.46, 3.86, 0.19, 0.30), (4.98, 5.10, -0.18, -0.02), (1.02, 1.32, -0.10, 0.04)):
            seams(g, side, [rounded(X(d1), X(d0), z0 * s, z1 * s, 0.25)], 0.0023, seam)
            fasteners(g, side, [(lerp(X(d1) + 0.010, X(d0) - 0.010, i / 6), v) for i in range(7) for v in (z0 * s + 0.007, z1 * s - 0.007)], 0.0017)
        seams(g, body, [[(X(5.10), DOWN + f * q), (X(2.86), DOWN + f * q)] for q in (0.42, 1.22)] + [[(X(d), DOWN + f * lerp(0.42, 1.22, i / 10)) for i in range(11)] for d in (2.86, 5.10)], 0.0034, dark)
        fasteners(g, body, [(X(lerp(2.92, 5.04, i / 26)), DOWN + f * q) for i in range(27) for q in (0.48, 1.16)], 0.0016)
        for d, z in ((1.12, -0.225), (1.62, 0.045), (2.06, 0.120)):
            tile(g, "Vent slot", side, [(X(d), (z - 0.016) * s), (X(d + 0.20 if d < 1.5 else d + 0.10), (z - 0.016) * s), (X(d + 0.20 if d < 1.5 else d + 0.10), (z + 0.016) * s), (X(d), (z + 0.016) * s)], dark, 0.0016, (0, f, 0), 4)
        for d, z in ((1.40, -0.02), (3.98, 0.24), (5.24, 0.20), (6.18, -0.20)):
            stencil(g, side, "NO STEP", X(d), z * s, 0.026, "HerGold" if d < 2 else "HerRed", True, 1.0, f > 0)
        fasteners(g, side, [(X(0.98), 0.02 * s), (X(1.50), -0.02 * s), (X(3.06), 0.10 * s)], 0.0036, "Seal")
        # Ram-air pods on the engine's flanks, open to the front.
        pod = Hull(g, "Cooling pod", drawn(s, nose, [(6.58, 0.100, 0.205, -0.215, -0.005, 0.8, 0.8), (6.70, 0.118, 0.225, -0.235, -0.005, 0.86, 0.86), (6.95, 0.118, 0.218, -0.230, -0.005, 0.92, 0.92), (7.30, 0.080, 0.170, -0.170, 0.000, 1, 1), (7.58, 0.012, 0.050, -0.050, 0.010, 1, 1)]), skin, 3, 40, f * 0.335 * s)
        ring = lambda q, d, pod=pod: [Vector((X(d), f * 0.335 * s + (p := Vector(pod.point(X(6.58), i * tau / 40))).y * q - f * 0.335 * s * q, p.z * q)) for i in range(40)]
        k.recalc(g.loft("Pod lip", [ring(1.0, 6.58), ring(0.99, 6.545), ring(0.86, 6.55), ring(0.80, 6.575)], "HerDome", False))
        g.mesh("Pod throat", ring(0.84, 6.572), [tuple(range(40)), tuple(range(39, -1, -1))], "MissileBlack")
        seams(g, pod.point, [[(X(6.98), i * tau / 30) for i in range(31)]], 0.0020, seam)
        stub(g, P(7.30, f * 0.215, -0.265), (-0.80, f * 0.34, -0.42), 0.0125, 0.034)

    # The chin duct under the engine, its lip and its outlet behind.
    chin = Hull(g, "Chin duct", drawn(s, nose, [(6.46, 0.170, -0.30, -0.470, -0.390, 0.9, 0.86), (6.62, 0.200, -0.28, -0.520, -0.390, 0.9, 0.90), (6.86, 0.205, -0.24, -0.535, -0.370, 0.9, 0.94), (7.20, 0.180, -0.18, -0.440, -0.300, 1, 1), (7.50, 0.130, -0.12, -0.295, -0.215, 1, 1), (7.62, 0.095, -0.10, -0.240, -0.180, 1, 1)]), skin, 3, 44)
    ring = lambda q, d: [Vector((X(d), (p := Vector(chin.point(X(6.46), i * tau / 44))).y * q, -0.385 * s + (p.z + 0.385 * s) * q)) for i in range(44)]
    k.recalc(g.loft("Chin lip", [ring(1.0, 6.46), ring(0.99, 6.425), ring(0.86, 6.43), ring(0.80, 6.455)], "HerDome", False))
    g.mesh("Chin throat", ring(0.84, 6.452), [tuple(range(44)), tuple(range(43, -1, -1))], "MissileBlack")
    round_seams(g, chin, [X(7.02)], seam, pi, tau, 20)
    hatch(g, chin.point, X(6.98), X(6.70), DOWN - 0.6, DOWN + 0.6, seam, "Bolt", (4, 6), 0.12, 0.0021, r=0.0017)
    g.box("Radiator outlet", P(7.628, 0, -0.145), (0.0030, 0.050, 0.030), "MissileBlack")
    for i in range(7):
        g.box("Outlet vane", P(7.634, 0, -0.145) + Vector((0, (i - 3) * 0.0070, 0)), (0.0030, 0.0011, 0.028), "Titanium")
    x, z = X(7.62), 0.026 * s
    turned(g, "Cooling ring", [(x + 0.010, 0.0725), (x - 0.008, 0.0700), (x - 0.009, 0.0610), (x + 0.010, 0.0590)], dark, 40, (0, 0, z), caps=False)
    turned(g, "Engine face", [(x - 0.001, 0.0610), (x - 0.002, 0.0005)], "MissileBlack", 32, (0, 0, z), caps=False)
    for i in range(16):
        t = i * tau / 16
        g.tube("Cooling vane", (x - 0.004, 0.030 * cos(t), z + 0.030 * sin(t)), (x - 0.004, 0.060 * cos(t), z + 0.060 * sin(t)), 0.0014, "Launcher", n=6)
    turned(g, "Gearbox", [(x + 0.004, 0.030), (x - 0.014, 0.028), (X(7.69), 0.024)], "Pewter", 28, (0, 0, z))
    spinner(g, X(7.71), X(7.95), 0.112 * s, 0, z, "HerWhite", 3, 0.55)
    propeller(g, (X(7.735), 0, z), 0.80 * s, 0.110 * s, 3, 1, "HerWhite", "HerRed", "X", 0.55, 0.9, stations=10)

    # Aerials, domes, covers and lights along the back and belly.
    for d, h in ((3.12, 0.052), (5.24, 0.042), (5.72, 0.050)):
        blade(g, X(d), 0, crown(d) - 0.001, h, 0.034, skin, 0.36)
    for d, h in ((0.86, 0.044), (1.10, 0.030), (3.02, 0.032), (5.30, 0.036), (6.30, 0.040)):
        blade(g, X(d), 0, keel(d) + 0.001, h, 0.030, panel, 0.4, False)
    for d, y in ((3.44, 0.0), (4.86, 0.10), (4.86, -0.10), (6.06, 0.0)):
        dome(g, (X(d), y * s, body(X(d), pi / 2 - y * 2.8)[2] - 0.0012), 0.0130)
    for d0, d1, w in ((3.54, 3.92, 0.40), (4.06, 4.66, 0.44), (5.36, 5.62, 0.40)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (7, 6), 0.10, 0.0022, r=0.0018)
    for d0, d1, w in ((1.06, 1.34, 0.44), (3.16, 3.96, 0.34), (4.10, 4.96, 0.34), (5.42, 6.10, 0.50)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (7, 6), 0.10, 0.0022, r=0.0018)
    strobe(g, (X(4.78), 0, crown(4.78)), 1)
    strobe(g, (X(5.18), 0, keel(5.18)), -1)
    drains(g, body, [(X(2.80), DOWN - 0.4), (X(2.80), DOWN + 0.4), (X(6.20), DOWN + 0.4), (X(6.20), DOWN - 0.4)])

    # A long straight wing with rounded tips, each half with a fairing for the wheel it swallows.
    rows = smooth_rows(panelled(s, nose, [(0.28, 3.38, 1.30, 0.110, 0.165), (0.42, 3.50, 1.10, 0.122, 0.135), (0.62, 3.545, 1.035, 0.130, 0.118), (3.60, 3.70, 0.86, 0.165, 0.094), (7.22, 3.875, 0.665, 0.205, 0.066), (7.42, 3.905, 0.610, 0.208, 0.050), (7.50, 3.965, 0.480, 0.210, 0.018)]), 3)
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[s * (0.7 + 0.3 * i) for i in range(23)])
        joints(g, w, seam, dark, [m(0.82, 2.58, 0.745), m(2.62, 4.86, 0.745), m(4.90, 7.02, 0.745)], [m(0.6, 7.2, 0.12), m(0.6, 7.1, 0.42)], [(y * s, 0.02, 0.745) for y in (0.80, 1.70, 2.60, 3.75, 4.88, 6.0, 7.04)], [m(0.8, 7.1, 0.145, 76), m(0.8, 7.0, 0.445, 68), m(0.9, 6.9, 0.72, 64)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (1.85, 2.85, 4.00, 5.15, 6.25) if face > 0 else (2.75, 4.00, 5.15, 6.25):
                hatch(g, on, y * s, (y + 0.52) * s, 0.48, 0.68, seam, "Bolt", (5, 3), 0.14, 0.0019, r=0.0015)
            w.stripe(0.75 * s, 7.2 * s, 0.0, 0.040, panel, face, 0.0008, "De-icing boot")
            w.stripe(6.62 * s, 7.02 * s, 0.045, 0.30, "HerRed" if f > 0 else "HerGreen", face, 0.0010, "Tip marking")
            g.parts[-1]["flat"] = True
        for y in (1.05, 2.40, 2.84, 3.85, 4.68, 5.12, 6.85):
            c = Vector(w.at(y * s, 0.76, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.0015), 0.090, 0.0070, skin)
        for y in (1.42, 3.30):
            c = Vector(w.at(y * s, 0.50, 1, 0.0010))
            g.tube("Fuel cap", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.0010)), 0.0105, "Steel", n=22)
            g.tube("Fuel cap latch", c, c + Vector((0, 0, 0.0016)), 0.0040, "Seal", n=12)
        wicks(g, w, [s * (4.8 + 0.44 * i) for i in range(5)], 0.026)
        tip_light(g, w, 7.40 * s, 0.22, 1.0)
        wing_text(g, w, "4X-UEB", 5.60 * s, 0.36, 0.250, dark, 1)
        wing_text(g, w, "4X-UEB", 4.60 * s, 0.36, 0.250, dark, -1)

        under = lambda y, u, gap, w=w: w.at(y, u, -1, gap)
        base = under(1.24 * s, 0.5, 0)[2] / s
        nest = Hull(g, "Wheel fairing", drawn(s, nose, [(3.88, 0.03, base + 0.03, base - 0.010, base, 1, 1), (3.98, 0.15, base + 0.03, base - 0.075, base, 1, 0.9), (4.16, 0.215, base + 0.03, base - 0.125, base, 1, 0.8), (4.40, 0.205, base + 0.03, base - 0.110, base, 1, 0.8), (4.62, 0.09, base + 0.03, base - 0.040, base, 1, 0.9), (4.72, 0.02, base + 0.03, base - 0.005, base, 1, 1)]), skin, 4, 48, f * 1.24 * s)
        nest.obj["flat"] = True
        well = [(X(4.22) + 0.170 * s * cos(t), DOWN + 0.86 * sin(t)) for t in (i * tau / 28 for i in range(28))]
        slot = [(0.44 * s, 0.60), (1.04 * s, 0.60), (1.04 * s, 0.76), (0.44 * s, 0.76)]
        with g.gear():
            tile(g, "Wheel well", nest.point, well, "MissileBlack", 0.0016, (0, 0, -1), 7)
            tile(g, "Leg slot", under, slot, "MissileBlack", 0.0016, (0, 0, -1), 4)
        k.shut(g, nest.point, well, skin, seam)
        k.shut(g, under, slot, skin, seam)
        leg(g, P(4.26, f * 0.40, -0.10), P(4.22, f * 1.20, -1.050), 0.185 * s, 0.110 * s, "Launcher", side=f, braces=((P(4.02, f * 0.36, -0.22), 0.40),), thick=0.92, spokes=6)
        q = Vector(under(1.04 * s, 0.68, 0))
        door(g, (X(4.44), q.y, q.z), (X(4.10), q.y, q.z), (0, f * 0.010, -0.036), skin, -f, 3, 0.0024)

        # Half of the V tail, squared off at its tip and marked in yellow.
        t = g.wing(panelled(s, nose, [(0.12, 6.52, 1.00, 0.180, 0.080), (0.32, 6.58, 0.945, 0.340, 0.074), (2.04, 7.14, 0.655, 1.730, 0.042), (2.13, 7.18, 0.610, 1.800, 0.030), (2.16, 7.24, 0.500, 1.822, 0.012)]), skin, f, "Tail", None, borders=[s * (0.4 + 0.2 * i) for i in range(9)])
        joints(g, t, seam, dark, [m(0.52, 1.96, 0.70)], [m(0.4, 2.1, 0.14)], [(q * s, 0.03, 0.70) for q in (0.50, 1.25, 1.98)], [m(0.5, 2.0, 0.17, 26), m(0.55, 1.95, 0.665, 24)])
        for face in (1, -1):
            for u0, u1 in ((0.0, 0.16), (0.84, 0.99)):
                t.stripe(1.86 * s, 1.98 * s, u0, u1, "HerGold", face, 0.0012, "Tip marking")
            chord = sample(t.rows, 0.9 * s)[1]
            read = lambda a, b, face=face: t.at(0.9 * s + b * 0.80, 0.38 - f * face * a / chord, face, 0.0020)
            outward(k.letters(g, "900", 0.085, read, dark), Vector(t.at(0.9 * s, 0.38, face, 0.01)) - Vector(t.at(0.9 * s, 0.38, face, 0)))
        for q in (0.85, 1.62):
            c = Vector(t.at(q * s, 0.70, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.002), 0.080, 0.0062, skin)
        wicks(g, t, [s * (1.1 + 0.26 * i) for i in range(4)], 0.020)

    # The nose leg folds back under its two doors.
    a0, a1 = DOWN - 3 * step, DOWN + 3 * step
    k.shut(g, body, [(X(2.72), a0), (X(1.88), a0), (X(1.88), a1), (X(2.72), a1)], skin, seam, [[(X(2.72), DOWN), (X(1.88), DOWN)]])
    leg(g, P(2.02, 0, -0.30), P(1.96, 0, -1.105), 0.130 * s, 0.075 * s, "Launcher", braces=((P(2.52, 0.05, -0.34), 0.55), (P(2.52, -0.05, -0.34), 0.55)), thick=0.76, spokes=5, lamp=True)
    for f in (1, -1):
        c = Vector(body(X(2.3), DOWN + f * 3 * step))
        door(g, (X(2.70), c.y, c.z), (X(1.90), c.y, c.z), (0, f * 0.012, -0.044), skin, -f, 4, 0.0026)
        g.line("Bay pipe", [P(1.94, f * 0.075, -0.27), P(2.3, f * 0.085, -0.26), P(2.68, f * 0.075, -0.26)], 0.0016, "Wire" if f > 0 else "Alloy", 6)
    k.quiet(g)


def shadow(g):
    s, nose = 3.16 / 4.27, 1.60
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    skin, panel, seam, dark = "ShdSkin", "ShdPanel", "ShdSeam", "ShdDark"
    # A flat-decked box behind a rounded beak.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.000, 0.012, -0.036, -0.058, -0.047, 1, 1), (0.015, 0.045, -0.008, -0.085, -0.046, 1, 1), (0.055, 0.086, 0.016, -0.108, -0.043, 0.96, 0.80), (0.145, 0.122, 0.046, -0.117, -0.036, 0.84, 0.62), (0.270, 0.146, 0.088, -0.119, -0.022, 0.70, 0.52),
        (0.420, 0.159, 0.113, -0.119, -0.010, 0.58, 0.46), (0.600, 0.164, 0.117, -0.119, 0.000, 0.52, 0.44), (1.000, 0.166, 0.117, -0.119, 0.004, 0.50, 0.44), (1.480, 0.166, 0.117, -0.119, 0.004, 0.50, 0.44), (1.600, 0.158, 0.112, -0.114, 0.004, 0.56, 0.50), (1.640, 0.150, 0.106, -0.108, 0.004, 0.60, 0.56)]), skin, 3, 80)
    body, crest = hull.point, hull.face(1)
    crown, keel = (lambda d: body(X(d), pi / 2)[2]), (lambda d: body(X(d), DOWN)[2])
    k.second_paint(g, hull.obj, dark, lambda c: c.x < X(1.6399))
    round_seams(g, hull, [X(0.145)], seam, bolts=26)
    round_seams(g, hull, [X(0.985)], seam, bolts=48, width=0.0034)
    round_seams(g, hull, [X(1.50)], seam, pi, tau, 26)
    # The deck over the electronics is one long lid held by rows of screws.
    lid = [(X(0.985), -0.138 * s), (X(0.34), -0.130 * s), (X(0.20), -0.100 * s), (X(0.165), -0.050 * s), (X(0.165), 0.050 * s), (X(0.20), 0.100 * s), (X(0.34), 0.130 * s), (X(0.985), 0.138 * s)]
    seams(g, crest, [lid], 0.0034, seam)
    fasteners(g, crest, [(X(lerp(0.36, 0.95, i / 9)), f * y * s) for i in range(10) for f in (1, -1) for y in (0.122, 0.062)], 0.0024)
    hatch(g, crest, X(0.80), X(0.70), -0.110 * s, -0.020 * s, seam, "Bolt", (3, 3), 0.16, 0.0024, r=0.0019)
    for f in (1, -1):
        for d in (0.955, 1.015):
            g.box("Hinge clamp", (X(d), f * 0.100 * s, crest(X(d), 0.10 * s * f, 0)[2] + 0.0015), (0.026, 0.046, 0.007), panel, 0.0015)
        g.tube("Hinge pin", (X(0.985), f * 0.062 * s, crown(0.985) + 0.002), (X(0.985), f * 0.134 * s, crown(0.985) + 0.0005), 0.0042, "Steel", n=14)

    # What stands on the deck: two datalink aerials, a whip, the dark navigation window, a beacon.
    drum = P(0.215, 0, 0.066)
    g.tube("Aerial base", drum - Vector((0, 0, 0.012)), drum + Vector((0, 0, 0.054)), 0.0390, panel, 0.0370, 36)
    g.tube("Aerial base lid", drum + Vector((0, 0, 0.054)), drum + Vector((0, 0, 0.059)), 0.0385, "Steel", 0.0360, 36)
    g.tube("Aerial drum", drum + Vector((0, 0, 0.058)), drum + Vector((0, 0, 0.088)), 0.0175, skin, 0.0160, 24)
    post = P(0.335, -0.072, 0.096)
    g.tube("Aerial mast", post, post + Vector((0, 0, 0.066)), 0.0150, skin, 0.0125, 22)
    g.tube("Aerial collar", post + Vector((0, 0, 0.066)), post + Vector((0, 0, 0.072)), 0.0165, "Steel", 0.0165, 22)
    g.tube("Aerial head", post + Vector((0, 0, 0.072)), post + Vector((0, 0, 0.142)), 0.0145, "BatWhite", 0.0135, 22)
    g.ball("Aerial cap", post + Vector((0, 0, 0.142)), (0.0135, 0.0135, 0.006), "BatWhite", 22, 8)
    g.tube("Whip socket", P(0.664, 0.05, 0.114), P(0.664, 0.05, 0.126), 0.0060, "Steel", 0.0040, 14)
    g.tube("Whip aerial", P(0.664, 0.05, 0.120), P(0.672, 0.05, 0.215), 0.0017, dark, 0.0011, 8)
    c = P(0.755, 0.045, 0.118)
    g.box("Navigation unit", c + Vector((0, 0, 0.002)), (0.086, 0.066, 0.012), panel, 0.003)
    g.box("Navigation window", c + Vector((0, 0, 0.0085)), (0.070, 0.050, 0.0016), dark, 0.0006)
    for y in (0.075, -0.045):
        dome(g, (X(0.560), y * s, crest(X(0.56), y * s, 0)[2] - 0.001), 0.0120)
    g.tube("Beacon base", P(0.905, -0.020, 0.113), P(0.905, -0.020, 0.128), 0.0165, "Steel", 0.0150, 24)
    g.tube("Beacon", P(0.905, -0.020, 0.128), P(0.905, -0.020, 0.152), 0.0130, "Red", 0.0110, 22)
    g.ball("Beacon top", P(0.905, -0.020, 0.152), (0.0110, 0.0110, 0.0045), "Red", 22, 8)
    probe(g, P(0.02, 0, -0.047), P(-0.105, 0, -0.047), 0.0046, "Alloy", 0.99)
    turned(g, "Boom socket", [(X(0.012), 0.0130), (X(-0.012), 0.0092), (X(-0.022), 0.0052)], "Steel", 20, (0, 0, -0.047 * s))

    for f, a0, a1 in both_sides(0.0, 1.0):
        flank = hull.flank(f)
        stencil(g, flank, "4104", X(0.60), -0.010, 0.068, dark, True, 1.1, f > 0)
        seams(g, flank, [[(X(0.33), 0.012), (X(0.98), 0.012)]], 0.0028, seam)
        seams(g, flank, [[(X(0.150), 0.004), (X(0.33), 0.012)]], 0.0028, seam)
        fasteners(g, flank, [(X(d), z) for d in (0.40, 0.55, 0.70, 0.85) for z in (0.022, -0.060)], 0.0022)
        for d0, d1, z0, z1 in ((0.73, 0.90, -0.062, -0.022), (0.20, 0.32, -0.058, -0.014)):
            seams(g, flank, [rounded(X(d1), X(d0), z0, z1, 0.22)], 0.0024, seam)
            fasteners(g, flank, [(lerp(X(d1) + 0.008, X(d0) - 0.008, i / 3), v) for i in range(4) for v in (z0 + 0.007, z1 - 0.007)], 0.0018)
        for d, z in ((0.42, -0.034), (0.46, -0.034)):
            q = Vector(flank(X(d), z, 0))
            g.tube("Umbilical plug", q - Vector((0, f * 0.002, 0)), q + Vector((0, f * 0.012, 0)), 0.0085, "Steel", 0.0075, 18)
            g.tube("Umbilical cap", q + Vector((0, f * 0.012, 0)), q + Vector((0, f * 0.016, 0)), 0.0090, dark, 0.0090, 18)
        stencil(g, flank, "NO STEP", X(1.20), -0.050, 0.044, "Red", True, 1.0, f > 0)
        louvres(g, flank, X(1.60), X(1.50), -0.064, -0.010, 5, dark, 0.0040)

    # The camera ball, the launch and parachute fairing behind it, and the hook that catches the runway's wire.
    turret(g, (X(0.800), 0, -0.182 * s), 0.108 * s, panel, 0.30, 0.012)
    keelson = Hull(g, "Belly fairing", drawn(s, nose, [(1.000, 0.095, -0.100, -0.122, -0.112, 0.5, 0.5), (1.075, 0.110, -0.100, -0.190, -0.130, 0.5, 0.5), (1.180, 0.112, -0.100, -0.199, -0.130, 0.5, 0.5), (1.330, 0.110, -0.100, -0.199, -0.130, 0.5, 0.5), (1.440, 0.100, -0.095, -0.165, -0.120, 0.5, 0.5), (1.560, 0.080, -0.090, -0.122, -0.105, 0.6, 0.6)]), panel, 3, 48)
    hatch(g, keelson.point, X(1.30), X(1.10), DOWN - 0.62, DOWN + 0.62, seam, "Bolt", (5, 6), 0.12, 0.0024, r=0.0019)
    for f in (1, -1):
        g.box("Launch lug", P(1.045, f * 0.075, -0.178), (0.030, 0.012, 0.026), "Steel", 0.003)
        g.tube("Launch lug pin", P(1.045, f * 0.060, -0.184), P(1.045, f * 0.092, -0.184), 0.0045, "Alloy", n=12)
    hatch(g, body, X(0.58), X(0.30), DOWN - 0.62, DOWN + 0.62, seam, "Bolt", (5, 6), 0.12, 0.0024, r=0.0019)
    with g.gear():
        a, b = P(1.430, 0, -0.176), P(1.815, 0, -0.318)
        g.tube("Hook arm", a, b, 0.0052, "Steel", 0.0044, 14)
        g.box("Hook pivot", a, (0.020, 0.022, 0.018), "Launcher", 0.002)
        g.line("Hook", k.curve([b, P(1.845, 0, -0.322), P(1.850, 0, -0.350), P(1.800, 0, -0.366), P(1.765, 0, -0.356)], 5), 0.0048, "Steel", 10)

    # A rotary engine inside a finned shroud, its silencer slung below, and a two-blade pusher propeller.
    z = 0.024 * s
    turned(g, "Engine mount", [(X(1.62), 0.100 * s), (X(1.70), 0.096 * s)], "Launcher", 32, (0, 0, z))
    turned(g, "Fan shroud", [(X(1.660), 0.152 * s), (X(1.672), 0.158 * s), (X(1.835), 0.146 * s), (X(1.848), 0.141 * s), (X(1.848), 0.133 * s), (X(1.680), 0.143 * s), (X(1.660), 0.146 * s)], dark, 56, (0, 0, z), caps=False)
    for d in (1.700, 1.812):
        turned(g, "Shroud band", [(X(d), (0.1590 - 0.074 * (d - 1.672)) * s), (X(d + 0.012), (0.1582 - 0.074 * (d - 1.672)) * s)], "Steel", 48, (0, 0, z), caps=False)
    turned(g, "Rotor case", [(X(1.690), 0.082 * s), (X(1.760), 0.088 * s), (X(1.800), 0.078 * s), (X(1.838), 0.040 * s)], "Alloy", 36, (0, 0, z))
    for i in range(24):
        t = i * tau / 24
        a, b = (Vector((X(1.800), q * s * cos(t), z + q * s * sin(t))) for q in (0.086, 0.138))
        g.tube("Shroud vane", a, b + Vector((-0.012, 0, 0)), 0.0022, "Pewter", n=6)
    for i in range(3):
        turned(g, "Cooling fin", [(X(1.705 + 0.020 * i), 0.094 * s), (X(1.712 + 0.020 * i), 0.094 * s)], "Titanium", 32, (0, 0, z))
    g.line("Exhaust", k.curve([P(1.690, -0.085, -0.055), P(1.700, -0.110, -0.120), P(1.730, -0.085, -0.178), P(1.780, -0.030, -0.190)], 6), 0.0165, "Burnt", 16)
    turned(g, "Silencer", [(X(1.560), 0.012), (X(1.572), 0.0250), (X(1.720), 0.0265), (X(1.735), 0.0130)], "Burnt", 26, (0, -0.030 * s, -0.172 * s))
    g.tube("Tail pipe", P(1.735, -0.030, -0.172), P(1.800, -0.040, -0.186), 0.0095, "Burnt", 0.0095, 16)
    g.line("Fuel line", k.curve([P(1.63, 0.10, 0.06), P(1.70, 0.135, 0.13), P(1.76, 0.10, 0.10)], 5), 0.0030, "Hose", 8)
    g.line("Plug lead", k.curve([P(1.63, 0.05, -0.06), P(1.68, 0.09, -0.10), P(1.74, 0.07, -0.06)], 5), 0.0026, "Red", 8)
    for i, y in enumerate((0.060, -0.060)):
        g.box("Generator", P(1.665, y, -0.092), (0.040, 0.034, 0.030), "Launcher" if i else "Pewter", 0.004)
    turned(g, "Propeller hub", [(X(1.845), 0.0180), (X(1.905), 0.0180), (X(1.915), 0.0120)], "Steel", 24, (0, 0, z))
    propeller(g, (X(1.880), 0, z), 0.382 * s, 0.066 * s, 2, 1, "BatWhite", "ShdRed", "X", 0.9, 0.8, front=-1, stations=12)

    # An untapered wing in three parts; booms run back from under its joints to the inverted V.
    rows = panelled(s, nose, [(0.00, 1.005, 0.606, 0.026, 0.068), (0.69, 1.005, 0.606, 0.026, 0.068), (2.085, 1.005, 0.606, 0.026, 0.068), (2.125, 1.012, 0.590, 0.026, 0.058), (2.135, 1.030, 0.555, 0.026, 0.030)])
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[s * (0.15 * i) for i in range(1, 14)])
        open_root(w)
        joints(g, w, seam, dark, [m(0.72, 1.57, 0.71), m(1.60, 2.10, 0.71)], [m(0.18, 2.08, 0.11), m(0.18, 2.08, 0.40)], [(y * s, 0.02, 0.985) for y in (0.69,)] + [(y * s, 0.02, 0.71) for y in (1.13, 1.585, 1.90)], [m(0.72, 2.08, 0.14, 40), m(0.72, 2.08, 0.43, 34), m(0.2, 0.68, 0.14, 14), m(0.75, 2.05, 0.68, 34)], width=0.0024)
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            hatch(g, on, 1.68 * s, 1.90 * s, 0.46, 0.64, seam, "Bolt", (5, 3), 0.14, 0.0022, r=0.0017)
            hatch(g, on, 0.28 * s, 0.54 * s, 0.50, 0.76, seam, "Bolt", (4, 4), 0.14, 0.0022, r=0.0017)
            w.stripe(2.060 * s, 2.085 * s, 0.0, 1.0, panel, face, 0.0010, "Tip band")
        if f > 0:
            k.insignia(g, on_wing(w, 1.40 * s, 0.38, 1), 0.052, dark, panel)
            read = on_wing(w, 0.92 * s, 0.52, 1)
            for r, paint, gap in ((0.027, dark, 0.0016), (0.021, "ShdGold", 0.0022)):  # the unit's diamond
                outward(g.mesh("Unit diamond", [read(a * r, b * r, gap) for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1))], [(0, 1, 2, 3)], paint), Vector((0, 0, 1)))["flat"] = True
        else:
            wing_text(g, w, "U.S. ARMY", 1.36 * s, 0.36, 0.300, dark, 1)
        wing_text(g, w, "ARMY", 1.30 * s, 0.36, 0.220, dark, -1)
        for y in (0.82, 1.50, 1.66, 2.03):  # aileron horns and pushrods
            c = Vector(w.at(y * s, 0.70, -1, 0))
            g.box("Hinge bracket", c + Vector((0, 0, -0.005)), (0.034, 0.008, 0.012), panel, 0.0015)
            g.tube("Pushrod", c + Vector((0.024, 0, -0.008)), c + Vector((-0.036, 0, -0.012)), 0.0016, "Alloy", n=8)
            g.box("Control horn", c + Vector((-0.038, 0, -0.007)), (0.010, 0.003, 0.016), "Steel", 0.0008)
        low = lambda y, u: w.at(y * s, u, -1, 0)[2]
        blade(g, X(1.24), f * 1.94 * s, low(1.94, 0.38) + 0.001, 0.074, 0.038, skin, 0.10, False)
        c = Vector(w.at(0.94 * s, 0.30, 1, 0.0010))
        g.tube("Fuel cap", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.0012)), 0.0140, "Steel", n=24)
        g.tube("Fuel cap latch", c, c + Vector((0, 0, 0.0020)), 0.0052, "Seal", n=12)
        c = P(1.215, f * 2.137, 0.040)
        g.ball("Tip fairing", c, (0.050, 0.010, 0.016), skin, 24, 10)
        g.ball("Navigation light", c + Vector((0.030, f * 0.006, 0)), (0.012, 0.008, 0.008), "Red" if f > 0 else "Jade", 16, 8)
        g.ball("Tip strobe", c + Vector((-0.022, f * 0.006, 0)), (0.009, 0.007, 0.007), "Frost", 14, 8)

        y = f * 0.627
        shoe = Hull(g, "Boom shoe", drawn(s, nose, [(1.285, 0.012, 0.030, -0.040, -0.005, 0.7, 0.7), (1.300, 0.052, 0.040, -0.052, -0.005, 0.6, 0.6), (1.420, 0.056, 0.048, -0.050, 0.000, 0.6, 0.6), (1.470, 0.044, 0.060, -0.018, 0.020, 0.8, 0.8), (1.560, 0.036, 0.062, 0.002, 0.034, 1, 1), (1.600, 0.032, 0.064, 0.004, 0.034, 1, 1)]), panel, 3, 32, y * s)
        round_seams(g, shoe, [X(1.36)], seam, pi, tau, 12)
        boom = Hull(g, "Tail boom", drawn(s, nose, [(1.50, 0.030, 0.064, 0.004, 0.034, 1, 1), (3.26, 0.030, 0.064, 0.004, 0.034, 1, 1), (3.35, 0.027, 0.061, 0.007, 0.034, 1, 1), (3.39, 0.010, 0.044, 0.024, 0.034, 1, 1)]), skin, 2, 48, y * s)
        for d in (1.86, 2.26):
            boom.band(X(d), 0.0150, "ShdRed", 0.0009, "Warning band")
        for d in (1.62, 2.94):
            boom.band(X(d), 0.0060, "Steel", 0.0012, "Boom clamp")
        for t in (1, -1):
            stencil(g, boom.flank(t), "BEWARE OF PROPELLER", X(2.06), 0.0, 0.180, "ShdRed", True, 1.0, t > 0)

        t = g.wing(panelled(s, nose, [(0.0, 2.995, 0.385, 0.452, 0.030), (0.03, 2.995, 0.385, 0.434, 0.030), (0.600, 2.995, 0.385, 0.056, 0.030), (0.640, 2.995, 0.385, 0.030, 0.028)]), skin, f, "Tail", None, borders=[s * 0.08 * i for i in range(1, 8)])
        open_root(t)
        joints(g, t, seam, dark, [m(0.07, 0.56, 0.64)], [m(0.05, 0.6, 0.13)], [(q * s, 0.03, 0.64) for q in (0.06, 0.34)], [m(0.08, 0.58, 0.17, 14), m(0.1, 0.55, 0.60, 12)], width=0.0024)
        for face in (1, -1):
            hatch(g, lambda q, u, gap, face=face: t.at(q, u, face, gap), 0.36 * s, 0.50 * s, 0.24, 0.48, seam, "Bolt", (4, 4), 0.15, 0.0022, r=0.0018)
            chord = 0.385 * s
            read = lambda a, b, face=face: t.at(0.22 * s - b * 0.84, 0.36 + f * face * a / chord, face, 0.0022)
            outward(k.letters(g, "ARMY", 0.120, read, dark), Vector(t.at(0.22 * s, 0.36, face, 0.01)) - Vector(t.at(0.22 * s, 0.36, face, 0)))
        c = Vector(t.at(0.24 * s, 0.60, -1, 0))
        g.box("Tail servo", c + Vector((0, 0, -0.006)), (0.044, 0.016, 0.014), panel, 0.002)
        g.tube("Tail pushrod", c + Vector((-0.020, 0, -0.008)), c + Vector((-0.052, 0, -0.004)), 0.0018, "Alloy", n=8)

        # Fixed gear: one strap bowed from wheel to wheel under the fairing.
        spring_leg(g, [P(1.372, 0, -0.205), P(1.372, f * 0.10, -0.206), P(1.372, f * 0.240, -0.232), P(1.372, f * 0.330, -0.310), P(1.372, f * 0.352, -0.390)], P(1.372, f * 0.400, -0.390), 0.098 * s, 0.046 * s, f, (0.040 * s, 0.0085 * s), (0.026 * s, 0.0065 * s), panel, 5)
    with g.gear():
        g.box("Leg clamp", P(1.372, 0, -0.214), (0.070, 0.090, 0.007), "Steel", 0.0015)
        for a in (-0.024, 0.024):
            for y in (-0.030, 0.030):
                g.tube("Clamp bolt", P(1.372, 0, -0.216) + Vector((a, y, 0)), P(1.372, 0, -0.216) + Vector((a, y, -0.0065)), 0.0036, "Bolt", n=6)
    c = P(3.12, 0, 0.462)
    g.tube("Tail beacon base", c, c + Vector((0, 0, 0.016)), 0.0190, panel, 0.0160, 24)
    g.tube("Tail beacon", c + Vector((0, 0, 0.016)), c + Vector((0, 0, 0.036)), 0.0125, "BatWhite", 0.0110, 20)
    g.ball("Tail beacon top", c + Vector((0, 0, 0.036)), (0.0110, 0.0110, 0.005), "BatWhite", 20, 8)

    # The nose wheel rides on a strap that curls forward off the chin.
    path = strap(g, [P(0.110, 0, -0.121), P(0.045, 0, -0.130), P(-0.010, 0, -0.172), P(-0.012, 0, -0.226), P(0.030, 0, -0.268)], (0.026 * s, 0.0070 * s), (0.020 * s, 0.0060 * s), panel, (0, 1, 0))
    hub = P(0.092, 0, -0.335)
    wheel(g, hub, 0.063 * s, 0.036 * s, 1, 5)
    with g.gear():
        g.box("Fork head", path[-1], (0.024, 0.050, 0.014), "Steel", 0.002)
        for f in (1, -1):
            g.tube("Fork arm", path[-1] + Vector((0, f * 0.022, 0)), hub + Vector((0, f * 0.022, 0)), 0.0046, "Steel", 0.0038, 14)
        g.tube("Axle", hub + Vector((0, -0.026, 0)), hub + Vector((0, 0.026, 0)), 0.0050, "Alloy", n=14)
        g.box("Strap clamp", P(0.112, 0, -0.124), (0.040, 0.050, 0.008), "Steel", 0.0015)
    k.quiet(g)


class Faceted(Hull):
    """A hull with an arched back above a sharp chine, then straight flanks down to a flat belly. In its rows the last
    number is the belly's share of the full width instead of a roundness."""

    def point(self, x, a, gap=0):
        w, above, below, z, et, flat = sample(self.rows, x)
        a %= tau
        if a <= pi:
            c = cos(a)
            return (x, self.y + (w + gap) * (1 if c > 0 else -1) * abs(c) ** et, z + (above + gap) * abs(sin(a)) ** et)
        side = 1 if a > DOWN else -1
        q = ((tau - a) if side > 0 else (a - pi)) / (pi / 2)  # 0 at the chine, 1 at the keel; the corner is at one half
        r = 0.07
        on = lambda q: (lerp(1, flat, 2 * q), -2 * q) if q < 0.5 else (flat * (2 - 2 * q), -1.0)
        if abs(q - 0.5) < r:
            t, p0, p2 = (q - 0.5 + r) / (2 * r), on(0.5 - r), on(0.5 + r)
            u, v = ((1 - t) ** 2 * p0[i] + 2 * t * (1 - t) * (flat, -1.0)[i] + t * t * p2[i] for i in (0, 1))
        else:
            u, v = on(q)
        return (x, self.y + side * (w + gap) * u, z + (below + gap) * v)

    def flank(self, side):
        above = super().flank(side)
        def at(x, up, gap):
            if up >= 0:
                return above(x, up, gap)
            w, _, below, z, _, flat = sample(self.rows, x)
            return (x, self.y + side * (w * (1 - (1 - flat) * min(1, -up / below)) + gap), z + up)
        return at


def split(obj, at, way):
    """Cut a mesh's faces along a plane, so that a paint line can run straight across them."""
    solid = bmesh.new()
    solid.from_mesh(obj.data)
    bmesh.ops.bisect_plane(solid, geom=[*solid.verts, *solid.edges, *solid.faces], plane_co=at, plane_no=way)
    solid.to_mesh(obj.data)
    solid.free()


KANGAROO = [(0.98, 0.10), (0.80, 0.30), (0.66, 0.34), (0.60, 0.46), (0.54, 0.34), (0.30, 0.16), (0.00, 0.26), (-0.26, 0.20), (-0.52, -0.04), (-1.00, -0.34), (-0.62, -0.26), (-0.34, -0.16), (-0.42, -0.44), (-0.10, -0.62), (0.16, -0.58), (-0.16, -0.46), (0.04, -0.20), (0.30, -0.10), (0.44, -0.30), (0.52, -0.28), (0.46, -0.02), (0.62, 0.14)]


def kangaroo(g, at, r, ink):
    """The air force's roundel in one ink: a ring around a leaping kangaroo, on a surface at(forward, up, gap)."""
    face, n = facing(at), 44
    ring = [at(q * r * cos(i * tau / n), q * r * sin(i * tau / n), 0.0020) for q in (1.0, 0.84) for i in range(n)]
    outward(g.mesh("Roundel", ring, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], ink), face)["flat"] = True
    outward(g.mesh("Kangaroo", [at(a * r * 0.68, b * r * 0.68, 0.0020) for a, b in KANGAROO], [tuple(range(len(KANGAROO)))], ink), face)["flat"] = True


def ghost_bat(g):
    s, nose = 3.34 / 11.7, 5.85
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    skin, panel, seam, dark, edge, mark = "GhoSkin", "GhoPanel", "GhoSeam", "GhoDark", "GhoEdge", "GhoMark"
    step = tau / 80
    lip, back = 3.30, 4.12
    # The forebody runs on inside the shoulders, so the ducts have an inner wall.
    fore = Faceted(g, "Forebody", drawn(s, nose, [
        (0.00, 0.012, 0.010, -0.010, 0.000, 1.0, 0.5), (0.12, 0.070, 0.052, -0.046, 0.003, 1.0, 0.5), (0.45, 0.215, 0.158, -0.130, 0.014, 1.0, 0.5), (0.95, 0.395, 0.300, -0.255, 0.042, 1.05, 0.5), (1.55, 0.570, 0.460, -0.385, 0.084, 1.1, 0.5),
        (2.20, 0.715, 0.600, -0.490, 0.140, 1.15, 0.52), (2.85, 0.810, 0.690, -0.560, 0.200, 1.2, 0.54), (3.30, 0.850, 0.725, -0.590, 0.250, 1.2, 0.56), (4.00, 0.870, 0.735, -0.605, 0.290, 1.2, 0.58), (4.20, 0.870, 0.735, -0.605, 0.300, 1.2, 0.58)]),
        skin, 3, 80, holes=[(X(4.00), X(2.62), DOWN - 4 * step, DOWN + 4 * step, 0.060, "Bay")])
    main = Faceted(g, "Main body", drawn(s, nose, [
        (lip, 1.215, 0.735, -0.598, 0.285, 1.25, 0.60), (3.70, 1.235, 0.752, -0.606, 0.300, 1.25, 0.60), (back, 1.250, 0.758, -0.612, 0.312, 1.25, 0.60), (5.40, 1.260, 0.745, -0.620, 0.330, 1.25, 0.60), (6.80, 1.260, 0.690, -0.620, 0.338, 1.2, 0.60), (8.10, 1.245, 0.610, -0.600, 0.338, 1.1, 0.60),
        (8.90, 1.150, 0.570, -0.525, 0.325, 1.0, 0.60), (9.60, 0.930, 0.560, -0.405, 0.295, 1.0, 0.60), (10.20, 0.660, 0.550, -0.285, 0.240, 1.0, 0.62), (10.62, 0.470, 0.535, -0.195, 0.185, 1.0, 0.66)]),
        skin, 3, 80, holes=[(X(8.02), X(6.10), DOWN + 5 * step, DOWN + 12 * step, 0.066, "Bay"), (X(8.02), X(6.10), DOWN - 12 * step, DOWN - 5 * step, 0.066, "Bay")])
    solid = bmesh.new()  # the main body starts at the back of the ducts
    solid.from_mesh(main.obj.data)
    bmesh.ops.delete(solid, geom=[f for f in solid.faces if f.calc_center_median().x > X(back) + 1e-5], context="FACES")
    solid.to_mesh(main.obj.data)
    solid.free()
    nosey, skinned = fore.point, main.point
    body = lambda x, a, gap=0: (nosey if x > X(2.95) else skinned)(x, a, gap)
    ahead = Vector((1, 0, -1.15)).normalized()  # the nose colour ends on a raked line
    split(fore.obj, P(2.18, 0, 0), ahead)
    k.second_paint(g, fore.obj, edge, lambda c: (c - P(2.18, 0, 0)).dot(ahead) > 0)
    k.second_paint(g, main.obj, dark, lambda c: c.x < X(10.6199))
    # Above the chine the skin flares from the forebody out to the intake's lip.
    def flare(u, v):
        d, a = lerp(2.95, back, v), pi * u
        if d >= lip:
            return skinned(X(d), a)
        t = k.k_ease((d - 2.95) / (lip - 2.95))
        p, q = nosey(X(d), a), skinned(X(lip), a)
        return (X(d), lerp(p[1], q[1], t), lerp(p[2], q[2], t))
    outward(g.patch("Shoulder", flare, skin, 40, 20), Vector((0, 0, 1)))
    ring = [skinned(X(back), i * step) for i in range(80)]
    g.mesh("Duct end", ring, [tuple(range(80)), tuple(range(79, -1, -1))], "MissileBlack")
    for f in (1, -1):
        # Each duct: a wall from the chine round to the belly with a bright raked lip, and a roof under the shoulder.
        arc = [tau - lerp(0, pi / 2 - 0.42, i / 26) if f > 0 else pi + lerp(0, pi / 2 - 0.42, i / 26) for i in range(27)]
        section = lambda d, cut=0.0: [skinned(X(d), a) for a in arc] + [skinned(X(d), a, -0.0100 - cut) for a in reversed(arc)]
        wall = k.recalc(g.loft("Intake wall", [section(d) for d in (lip, lip + 0.16, 3.70, back)], skin))
        k.second_paint(g, wall, edge, lambda c: c.x > X(lip + 0.158))
        wall.data.materials.append(g.materials["MissileBlack"])
        for q in wall.data.polygons:  # the second half of each section is the duct's inside
            if q.center.x < X(lip + 0.158) and all(v % 54 >= 27 for v in q.vertices):
                q.material_index = 2
        roof = [(p, q) for p, q in ((flare(0 if f > 0 else 1, v), nosey(X(lerp(2.95, back, v)), 0 if f > 0 else pi, -0.004)) for v in (i / 14 for i in range(15)))]
        verts = [Vector(p) - Vector((0, 0, 0.0016)) for pair in roof for p in pair]
        outward(g.mesh("Duct roof", verts, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(14)], dark), Vector((0, 0, -1)))["flat"] = True

    # Seams, covers and markings.
    round_seams(g, fore, [X(0.62)], seam, bolts=22)
    round_seams(g, fore, [X(2.52)], seam, bolts=40)
    round_seams(g, main, [X(d) for d in (4.30, 5.72, 8.36, 9.70)], seam, bolts=52)
    round_seams(g, main, [X(7.10)], seam, 0.1, pi - 0.1, 30)
    seams(g, skinned, [[(X(4.4), a), (X(8.3), a)] for a in (0.95, pi - 0.95)], 0.0018, seam)
    top = main.face(1)
    for d0, d1, y0, y1 in ((4.60, 5.45, -0.30, 0.30), (5.95, 6.35, 0.20, 0.55), (6.62, 6.96, -0.62, -0.28), (7.34, 8.10, -0.34, 0.34), (8.60, 9.25, -0.30, 0.30)):
        hatch(g, top, X(d1), X(d0), y0 * s, y1 * s, seam, "Bolt", (6, 5), 0.10, 0.0021, r=0.0016)
    deck = fore.face(1)
    for d0, d1, y in ((2.05, 2.42, 0.22), (2.58, 2.90, 0.30)):
        hatch(g, deck, X(d1), X(d0), -y * s, y * s, seam, "Bolt", (4, 7), 0.12, 0.0021, r=0.0016)
    for f in (1, -1):  # covers whose zigzag ends match the edges of the wing
        for d0, d1, y0, y1 in ((4.62, 5.44, 0.46, 0.86), (6.60, 7.00, 0.72, 1.00), (7.40, 8.06, 0.50, 0.88)):
            c = [(X(d0), f * (y0 + y1) / 2 * s), (X(d0 + 0.12), f * y1 * s), (X(d1), f * y1 * s), (X(d1 - 0.12), f * (y0 + y1) / 2 * s), (X(d1), f * y0 * s), (X(d0 + 0.12), f * y0 * s)]
            seams(g, top, [[*c, c[0]]], 0.0022, seam)
            fasteners(g, top, [(lerp(X(d1 - 0.16), X(d0 + 0.16), i / 6), f * y * s) for i in range(7) for y in (y0 + 0.05, y1 - 0.05)], 0.0015)
        fasteners(g, skinned, [(X(lerp(4.4, 8.2, i / 40)), 0.10 if f > 0 else pi - 0.10) for i in range(41)], 0.0015)
    under = lambda x, y, gap: (x, y, (nosey if x > X(3.2) else skinned)(x, DOWN)[2] - gap)
    def lozenge(d0, d1, y, half, cut=0.14):
        """A six-sided belly cover whose slanted ends hide its edges from radar."""
        c = [(X(d0), y * s), (X(d0 + cut), (y + half) * s), (X(d1 - cut), (y + half) * s), (X(d1), y * s), (X(d1 - cut), (y - half) * s), (X(d0 + cut), (y - half) * s)]
        tile(g, "Belly cover", under, c, panel, 0.0011, (0, 0, -1), 3)
        seams(g, under, [[*c, c[0]]], 0.0032, dark, 0.0016)
        mid = Vector((sum(p[0] for p in c) / 6, sum(p[1] for p in c) / 6))
        fasteners(g, under, [tuple(mid + (Vector(lerp(a, b, i / 4) for a, b in zip(p, q)) - mid) * 0.86) for p, q in zip(c, c[1:] + c[:1]) for i in range(4)], 0.0016, lift=0.0022)
    for spec in ((4.30, 4.85, 0.36, 0.17), (4.30, 4.85, -0.36, 0.17), (5.05, 5.90, 0.0, 0.26), (6.25, 7.05, 0.0, 0.20), (7.25, 7.90, 0.0, 0.18), (8.45, 8.90, 0.30, 0.13), (8.45, 8.90, -0.30, 0.13)):
        lozenge(*spec)

    for f in (1, -1):
        near, far = fore.flank(f), main.flank(f)
        # A chevron behind each intake, a roundel, stencils and covers on the slanted flank.
        chevron = [(X(4.28), 0.00), (X(4.90), -0.115), (X(4.28), -0.190)]
        seams(g, far, [chevron], 0.0050, dark, 0.0015)
        kangaroo(g, lambda a, b, gap, far=far, f=f: far(X(5.18) + a, -0.085 + b, gap), 0.052, mark)
        stencil(g, near, "GHOST BAT", X(2.90), -0.072, 0.150, mark, True, 1.0, f > 0)
        stencil(g, far, "ATS-001", X(9.05), -0.055, 0.120, mark, True, 1.0, f > 0)
        for d, up in ((5.72, -0.045), (8.05, -0.045)):
            stencil(g, far, "NO STEP", X(d), up, 0.034, mark, True, 1.0, f > 0)
        for d0, d1, z0, z1 in ((5.60, 6.00, -0.200, -0.120), (7.36, 7.86, -0.120, -0.060), (8.50, 9.00, -0.130, -0.085)):
            six = [(X(d0), (z0 + z1) / 2), (X(d0 + 0.10), z1), (X(d1 - 0.10), z1), (X(d1), (z0 + z1) / 2), (X(d1 - 0.10), z0), (X(d0 + 0.10), z0)]
            seams(g, far, [[*six, six[0]]], 0.0030, dark, 0.0014)
            fasteners(g, far, [(lerp(X(d1 - 0.14), X(d0 + 0.14), i / 4), v) for i in range(5) for v in (z0 + 0.010, z1 - 0.010)], 0.0016)
        for d0, d1, z0, z1 in ((2.12, 2.42, -0.150, -0.095), (2.66, 2.98, -0.170, -0.112)):
            seams(g, near, [rounded(X(d1), X(d0), z0, z1, 0.2)], 0.0024, seam)
        fasteners(g, near, [(X(1.02), -0.030), (X(1.12), -0.030), (X(1.30), -0.050)], 0.0042, "Seal")
        q = Vector(near(X(0.78), -0.030, 0))
        g.tube("Air-data probe", q, q + Vector((0.024, f * 0.016, -0.004)), 0.0030, "Alloy", 0.0018, 12)
        tile(g, "Chine light", far, [(X(9.44), 0.008), (X(9.60), 0.008), (X(9.60), 0.020), (X(9.44), 0.020)], "Frost", 0.0016, (0, f, 0), 3)

    # The infrared eye in front of the back's crest, blade aerials, domes, lights.
    crown = lambda d: body(X(d), pi / 2)[2]
    g.ball("Sensor hump", (X(1.74), 0, crown(1.74) - 0.003), (0.066, 0.026, 0.017), skin, 32, 14)
    g.ball("Sensor window", (X(1.60), 0, crown(1.62) + 0.0040), (0.019, 0.0165, 0.0135), "GhoGold", 28, 14)
    g.torus("Sensor ring", (X(1.625), 0, crown(1.64) + 0.0030), (0.9, 0, 0.35), 0.0165, 0.0018, dark, 28, 6)
    for d, h in ((3.10, 0.074), (7.22, 0.066)):
        blade(g, X(d), 0, crown(d) - 0.001, h, 0.034, panel, 0.36)
    for d, y in ((3.62, 0.0), (5.70, 0.34), (5.70, -0.34), (6.52, 0.0), (8.34, 0.0)):
        c = Vector(top(X(d), y * s, 0))
        k.disc(g, lambda a, b, gap, c=c: (c.x + a, c.y + b, top(c.x + a, c.y + b, 0)[2] + gap), 0.0150, "BatWhite", 0.0016)
    for d, y, h in ((1.55, 0, 0.030), (5.98, 0.0, 0.048), (7.12, 0.0, 0.040), (9.10, 0, 0.040)):
        blade(g, X(d), y * s, body(X(d), DOWN)[2] + 0.001, h, 0.030, panel, 0.4, False)
    strobe(g, (X(4.44), 0, crown(4.44)), 1)
    strobe(g, (X(8.24), 0, body(X(8.24), DOWN)[2]), -1)
    drains(g, body, [(X(4.18), DOWN - 0.3), (X(4.18), DOWN + 0.3), (X(8.30), DOWN - 0.3), (X(8.30), DOWN + 0.3)])

    # A serrated nozzle around the jet pipe, with the turbine deep inside.
    z, n = 0.180 * s, 48
    turned(g, "Nozzle shroud", [(X(10.50), 0.395 * s), (X(10.66), 0.392 * s), (X(10.70), 0.372 * s)], dark, 44, (0, 0, z), caps=False)
    circle = lambda d, r, saw=0.0: [(X(d) - (saw * s * abs((i % 4) / 2 - 1)), r * s * cos(i * tau / n), z + r * s * sin(i * tau / n)) for i in range(n)]
    k.crisp(k.recalc(g.loft("Nozzle", [circle(10.60, 0.375), circle(10.84, 0.352), circle(10.98, 0.326, 0.10), circle(10.97, 0.312, 0.10), circle(10.84, 0.332), circle(10.60, 0.340)], "Titanium", False)))
    for i in range(12):
        t = (i + 0.5) * tau / 12
        g.line("Petal joint", [(X(d), r * s * cos(t), z + r * s * sin(t)) for d, r in ((10.62, 0.3755), (10.84, 0.3540), (10.97, 0.3300))], 0.0016, dark, 5)
    k.bore(g, "Jet pipe", [[Vector(p) for p in circle(d, r)] for d, r in ((10.90, 0.316), (10.62, 0.330), (10.24, 0.300))], "Burnt")
    k.fan(g, X(10.32), (0, z), 0.300 * s, 26, "Burnt", "Launcher", -1)

    for f in (1, -1):
        # A tapering tail boom each side that carries the canted fin.
        boom = Hull(g, "Tail boom", drawn(s, nose, [(8.10, 0.030, 0.360, 0.300, 0.330, 1, 1), (8.50, 0.190, 0.440, 0.020, 0.332, 1.2, 1.1), (9.10, 0.235, 0.470, -0.200, 0.330, 1.2, 1.2), (9.90, 0.225, 0.460, -0.150, 0.318, 1.2, 1.2), (10.70, 0.160, 0.390, -0.010, 0.275, 1.2, 1.2), (11.35, 0.070, 0.290, 0.110, 0.215, 1.1, 1.1), (11.70, 0.008, 0.196, 0.180, 0.188, 1, 1)]), skin, 3, 40, f * 1.0 * s)
        boom.obj["flat"] = True
        lean = 0.53
        fin = g.wing([(z_ * s, (nose - d) * s, c_ * s, f * (1.035 + (z_ - 0.18) * lean) * s, t_ * s) for z_, d, c_, t_ in ((0.18, 9.56, 2.10, 0.080), (0.42, 9.70, 1.905, 0.074), (1.00, 10.02, 1.375, 0.056), (1.62, 10.37, 0.795, 0.036), (1.70, 10.42, 0.710, 0.026), (1.73, 10.47, 0.610, 0.010))], skin, 1, "Fin", None, True, borders=[s * (0.5 + 0.15 * i) for i in range(8)])
        joints(g, fin, seam, dark, [m(0.56, 1.50, 0.76)], [m(0.5, 1.60, 0.16)], [(0.54 * s, 0.04, 0.76)], [m(0.55, 1.58, 0.19, 22), m(0.6, 1.48, 0.72, 18)])
        for face in (1, -1):
            fin.stripe(0.44 * s, 1.70 * s, 0.0, 0.085, edge, face, 0.0009, "Edge band")
            fin.stripe(1.60 * s, 1.715 * s, 0.0, 1.0, edge, face, 0.0011, "Tip band")
            for i, text in enumerate(("MQ-28A", "GHOST", "BAT")):
                read = on_fin(fin, (1.26 - 0.155 * i) * s, 0.40, face)
                outward(k.letters(g, text, 0.112 if i < 1 else 0.092 if i < 2 else 0.052, lambda a, b, read=read, face=face: read(a * face, b, 0.0020), mark), Vector((0, face, 0)))
        wicks(g, fin, [s * (0.9 + 0.22 * i) for i in range(4)], 0.020)
        c = Vector(fin.at(1.722 * s, 0.4, 1, 0))
        g.ball("Fin light", c + Vector((0, 0, 0.001)), (0.012, 0.006, 0.005), "Frost", 16, 8)

        # The wing sweeps back, kinks behind its flap, and ends in a broad square tip.
        w = g.wing(panelled(s, nose, [(0.90, 5.05, 3.15, 0.325, 0.110), (1.22, 5.26, 2.70, 0.325, 0.094), (1.90, 5.66, 1.86, 0.318, 0.070), (2.55, 6.04, 1.08, 0.308, 0.050), (3.45, 6.56, 1.12, 0.290, 0.036), (3.62, 6.66, 1.09, 0.286, 0.026), (3.65, 6.72, 0.98, 0.285, 0.010)]), skin, f, "Wing", None, borders=[s * (1.4 + 0.2 * i) for i in range(11)])
        joints(g, w, seam, dark, [m(1.36, 2.46, 0.84)], [m(1.3, 3.55, 0.13), m(1.3, 2.5, 0.48)], [(y * s, 0.04, 0.97) for y in (2.56,)] + [(y * s, 0.04, 0.84) for y in (1.92,)] + [(3.10 * s, 0.04, 0.97)], [m(1.35, 3.5, 0.155, 38), m(1.35, 2.45, 0.505, 22), m(2.6, 3.5, 0.70, 18), m(1.4, 2.45, 0.80, 20)])
        for face in (1, -1):
            w.stripe(1.27 * s, 3.60 * s, 0.0, 0.070, edge, face, 0.0009, "Edge band")
            w.stripe(3.50 * s, 3.635 * s, 0.0, 1.0, edge, face, 0.0011, "Tip band")
            w.stripe(1.38 * s, 2.44 * s, 0.832, 0.848, mark if face < 0 else dark, face, 0.0014, "Flap gap")
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            hatch(g, on, 1.52 * s, 1.86 * s, 0.56, 0.74, seam, "Bolt", (4, 4), 0.13, 0.0020, r=0.0015)
            hatch(g, on, 2.72 * s, 3.04 * s, 0.34, 0.60, seam, "Bolt", (4, 4), 0.13, 0.0020, r=0.0015)
        kangaroo(g, on_wing(w, 2.98 * s, 0.42, 1 if f > 0 else -1), 0.060, mark)
        for y in (1.62, 2.24):
            c = Vector(w.at(y * s, 0.84, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.0015), 0.090, 0.0066, skin)
        tip_light(g, w, 3.61 * s, 0.10, 0.9)
        wicks(g, w, [s * (2.70 + 0.2 * i) for i in range(5)], 0.022)

        # The main leg reaches forward and out of its bay; the long door hangs outside it.
        leg(g, P(6.42, f * 0.66, -0.44), P(6.05, f * 1.12, -1.400), 0.275 * s, 0.165 * s, "BatWhite", side=f, braces=((P(7.10, f * 0.62, -0.46), 0.46), (P(6.36, f * 0.36, -0.52), 0.40)), thick=1.0, spokes=8)
        a0, a1 = DOWN + f * 5 * step, DOWN + f * 12 * step
        k.shut(g, skinned, [(X(8.02), a0), (X(6.10), a0), (X(6.10), a1), (X(8.02), a1)], skin, seam)
        q = Vector(skinned(X(7.0), a1))
        door(g, (X(7.98), q.y, q.z), (X(6.30), q.y, q.z), (0, f * 0.018, -0.105), skin, -f, 6, 0.0032)
        for d in (6.55, 7.05, 7.55):
            g.box("Bay frame", P(d, f * 0.62, -0.43), (0.0050, 0.090, 0.028), "BayRib")
        g.line("Bay pipe", [P(6.2, f * 0.52, -0.40), P(7.0, f * 0.54, -0.39), P(7.95, f * 0.52, -0.40)], 0.0018, "Wire" if f > 0 else "Alloy", 6)

    a0, a1 = DOWN - 4 * step, DOWN + 4 * step
    k.shut(g, nosey, [(X(4.00), a0), (X(2.62), a0), (X(2.62), a1), (X(4.00), a1)], skin, seam, [[(X(4.00), DOWN), (X(2.62), DOWN)]])
    leg(g, P(3.02, 0, -0.42), P(2.86, 0, -1.435), 0.240 * s, 0.130 * s, "BatWhite", braces=((P(3.72, 0.06, -0.46), 0.55), (P(3.72, -0.06, -0.46), 0.55)), thick=0.95, spokes=6, lamp=True)
    for f in (1, -1):
        c = Vector(nosey(X(3.4), DOWN + f * 4 * step))
        door(g, (X(3.98), c.y, c.z), (X(2.95), c.y, c.z), (0, f * 0.014, -0.052), skin, -f, 5, 0.0028)
        g.line("Bay pipe", [P(2.72, f * 0.12, -0.40), P(3.3, f * 0.13, -0.41), P(3.94, f * 0.12, -0.42)], 0.0018, "Wire" if f > 0 else "Alloy", 6)
    k.quiet(g)


EXHIBITS = {
    "hermes900": ("Hermes-900", hermes900),
    "rq7b": ("RQ-7B", shadow),
    "mq28": ("MQ-28-Ghost-Bat", ghost_bat),
}
