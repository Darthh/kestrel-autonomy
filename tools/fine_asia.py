"""Detailed builders for the Qods Mohajer-6, the AVIC Wing Loong II and the CASC CH-95.

Measured in metres from published dimensions, drawings and photographs, then scaled to hangar units. Like the rest of the
fleet they carry nothing: exterior art only, with bare pylons.
"""

from math import cos, pi, sin, tau

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import DOWN, Hull, blade, both_sides, dome, door, drains, drawn, facing, fairing, fasteners, hatch, joints, leg, louvres, on_fin, on_wing, open_root, outward, panelled, probe, propeller, round_seams, rounded, seams, spinner, spring_leg, stencil, strobe, stub, tile, tip_light, turned, turret, wicks, wing_text
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "MohSkin": "cbc6b6", "MohPanel": "bbb6a5", "MohSeam": "8a8576", "MohDark": "30322f", "MohRed": "b32b26", "MohGreen": "2c8a4b", "MohWhite": "efeee8", "MohAmber": "d8912c",
    "WloSkin": "9aa1a6", "WloDome": "a9afb3", "WloPanel": "8b9298", "WloSeam": "5e666c", "WloDark": "2a2f34",
    "ChiTop": "c6c9ca", "ChiSaddle": "9da2a6", "ChiBelly": "6394b8", "ChiPanel": "b4b8ba", "ChiSeam": "6d767c", "ChiDark": "2c3238", "ChiRed": "b83229",
}


def iran(g, at, high, oval=False):
    """The Iranian flag, or an oval of it, on a surface at(aft, up, gap)."""
    face = facing(at)
    wide = 0.875 * high
    reach = lambda v: wide * (max(0.0, 1 - (2 * v / high) ** 2) ** 0.5 if oval else 1)
    for i, paint in enumerate(("MohGreen", "MohWhite", "MohRed")):
        def band(u, v, i=i):
            up = high * (0.5 - (i + v) / 3)
            return at(lerp(-1, 1, u) * reach(up), up, 0.0016)
        outward(g.patch("Flag", band, paint, 12, 4), face)["flat"] = True
    for a, r in ((0.0, 0.0), (0.075, 1), (-0.075, 1), (0.130, 1), (-0.130, 1)):  # the emblem's sword and four crescents
        spine = [(a * high * cos(t * 1.1) if r else 0.0, 0.115 * high * t) for t in (-1, -0.5, 0, 0.5, 1)]
        half = high * (0.014 if r else 0.018)
        points = [at(x + d * half, y, 0.0022) for x, y in spine for d in (-1, 1)]
        outward(g.mesh("Flag emblem", points, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(4)], "MohRed"), face)["flat"] = True


def upright(g, fin, text, z, u, wide, paint, spin=False):
    """Lettering on both faces of a fin, readable from either side; `spin` runs it down the fin."""
    for face in (1, -1):
        read = on_fin(fin, z, u, face)
        place = (lambda a, b, read=read, face=face: read(b * face, -a, 0.0020)) if spin else (lambda a, b, read=read, face=face: read(a * face, b, 0.0020))
        outward(k.letters(g, text, wide, place, paint), Vector((0, face, 0)))


def mohajer6(g):
    s, nose = 3.65 / 10.0, 2.85
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    skin, panel, seam, dark = "MohSkin", "MohPanel", "MohSeam", "MohDark"
    # A boxy body with rounded corners behind a low, drooped nose.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.015, -0.205, -0.235, -0.220, 1, 1), (0.04, 0.085, -0.145, -0.280, -0.215, 1, 1), (0.14, 0.160, -0.070, -0.305, -0.195, 1, 0.96), (0.35, 0.235, 0.030, -0.322, -0.155, 0.92, 0.84), (0.65, 0.295, 0.130, -0.330, -0.105, 0.82, 0.72),
        (1.05, 0.332, 0.215, -0.330, -0.060, 0.72, 0.64), (1.50, 0.346, 0.270, -0.326, -0.035, 0.66, 0.60), (2.00, 0.350, 0.300, -0.322, -0.015, 0.64, 0.58), (2.60, 0.348, 0.306, -0.320, 0.000, 0.64, 0.58), (3.05, 0.336, 0.300, -0.314, 0.005, 0.66, 0.60),
        (3.38, 0.315, 0.285, -0.285, 0.015, 0.74, 0.70), (3.62, 0.275, 0.250, -0.215, 0.025, 0.86, 0.84), (3.78, 0.215, 0.200, -0.135, 0.035, 0.96, 0.96), (3.85, 0.165, 0.165, -0.090, 0.038, 1, 1)]), skin, 3, 80)
    body, crest = hull.point, hull.face(1)
    crown, keel = (lambda d: body(X(d), pi / 2)[2]), (lambda d: body(X(d), DOWN)[2])
    k.second_paint(g, hull.obj, dark, lambda c: c.x < X(3.8499))
    round_seams(g, hull, [X(0.12)], seam, bolts=20)
    round_seams(g, hull, [X(d) for d in (1.92, 3.10)], seam, bolts=44)
    round_seams(g, hull, [X(d) for d in (0.62, 1.30, 2.45)], seam, pi + 0.05, tau - 0.05, 26)
    seams(g, body, [[(X(0.13), a), (X(3.6), a)] for a in (0.0, pi)], 0.0026, seam)
    # The equipment lid behind the nose, its two seals, and what stands on it.
    lid = [(X(0.16), pi / 2 - 0.62), (X(0.24), pi / 2 - 0.95), (X(0.95), pi / 2 - 1.02), (X(1.14), pi / 2 - 0.80), (X(1.22), pi / 2 - 0.42)]
    lid += [(x, pi - a) for x, a in reversed(lid)]
    seams(g, body, [[*lid, lid[0]]], 0.0030, seam)
    fasteners(g, body, [(lerp(p[0], q[0], i / 6), lerp(p[1], q[1], i / 6) + (0.05 if p[1] < pi / 2 else -0.05)) for p, q in zip(lid, lid[1:]) for i in range(6)], 0.0018)
    seams(g, crest, [[(X(1.30), f * 0.185 * s), (X(1.82), f * 0.200 * s)] for f in (1, -1)], 0.0085, dark, 0.0022)
    hatch(g, crest, X(1.80), X(1.32), -0.165 * s, 0.165 * s, seam, "Bolt", (7, 5), 0.10, 0.0022, r=0.0018)
    iran(g, lambda a, b, gap: crest(X(0.52) + b, a, gap), 0.055, True)
    g.box("Top camera", (X(1.08), 0, crown(1.08) + 0.007), (0.026, 0.020, 0.014), dark, 0.002)
    turned(g, "Top camera lens", [(X(1.08) + 0.013, 0.0052), (X(1.08) + 0.0152, 0.0030), (X(1.08) + 0.0155, 0.0004)], "Cobalt", 18, (0, 0, crown(1.08) + 0.008))
    for d, y in ((1.24, 0), (1.42, 0.09), (1.42, -0.09)):
        dome(g, (X(d), y * s, crest(X(d), y * s, 0)[2] - 0.001), 0.0105)
    probe(g, P(0.02, 0, -0.22), P(-0.62, 0, -0.22), 0.0046, "Alloy", 0.40)
    turned(g, "Boom socket", [(X(0.05), 0.0150), (X(-0.03), 0.0100), (X(-0.06), 0.0054)], "Steel", 20, (0, 0, -0.22 * s))
    g.tube("Outside air probe", body(X(0.42), pi / 2 - 0.5), Vector(body(X(0.42), pi / 2 - 0.5)) + Vector((0.030, 0.006, 0.040)), 0.0020, "Alloy", 0.0012, 10)

    # The wing's centre section grows out of the back, with the engine's air box behind it.
    saddle = Hull(g, "Wing saddle", drawn(s, nose, [
        (1.86, 0.03, 0.306, 0.22, 0.27, 1, 1), (1.96, 0.17, 0.332, 0.20, 0.27, 0.9, 1), (2.10, 0.245, 0.382, 0.20, 0.27, 0.72, 1), (2.32, 0.265, 0.420, 0.20, 0.28, 0.58, 1), (2.60, 0.265, 0.418, 0.20, 0.28, 0.58, 1), (2.90, 0.250, 0.385, 0.20, 0.27, 0.62, 1),
        (3.10, 0.205, 0.362, 0.20, 0.26, 0.66, 1), (3.24, 0.150, 0.366, 0.18, 0.25, 0.52, 1), (3.34, 0.128, 0.385, 0.16, 0.24, 0.42, 1), (3.60, 0.120, 0.378, 0.14, 0.22, 0.42, 1)]), skin, 3, 64)
    saddle.obj["flat"] = True
    over = saddle.face(1)
    seams(g, over, [[(X(1.98), f * 0.150 * s), (X(2.12), f * 0.205 * s), (X(2.35), f * 0.225 * s), (X(2.86), f * 0.215 * s), (X(2.98), f * 0.205 * s)] for f in (1, -1)], 0.0085, dark, 0.0022)
    hatch(g, over, X(2.78), X(2.38), -0.16 * s, 0.16 * s, seam, "Bolt", (6, 5), 0.10, 0.0022, r=0.0018)
    seams(g, over, [[(X(3.14), -0.17 * s), (X(3.14), 0.17 * s)]], 0.0022, seam)
    g.box("Air box mouth", (X(3.6005), 0, 0.312 * s), (0.0016, 0.186 * s, 0.092 * s), "MissileBlack")
    for i in range(5):
        g.box("Air box vane", (X(3.603), 0, (0.276 + 0.018 * i) * s), (0.0020, 0.184 * s, 0.0012), "Steel")
    strobe(g, (X(3.44), 0, over(X(3.44), 0, 0)[2]), 1)

    for f, a0, a1 in both_sides(0.0, 1.0):
        flank = hull.flank(f)
        stencil(g, flank, "P071A-020", X(1.62), 0.052, 0.170, dark, True, 1.0, f > 0)
        louvres(g, flank, X(1.27), X(1.09), 0.020, 0.052, 6, "Pewter", 0.0040)
        seams(g, flank, [rounded(X(1.29), X(1.07), 0.014, 0.058, 0.2)], 0.0020, seam)
        tile(g, "Placard", flank, [(X(1.21), -0.032), (X(1.13), -0.032), (X(1.13), -0.004), (X(1.21), -0.004)], "MohAmber", 0.0012, (0, f, 0))
        stencil(g, flank, "!", X(1.17), -0.018, 0.0036, dark, True, 1.0, f > 0)
        for d0, d1, u0, u1 in ((0.76, 0.98, 0.012, 0.046), (2.10, 2.40, 0.030, 0.075), (2.62, 2.92, -0.050, 0.030), (0.50, 0.66, -0.050, -0.018)):
            seams(g, flank, [rounded(X(d1), X(d0), u0, u1, 0.22)], 0.0021, seam)
            fasteners(g, flank, [(lerp(X(d1) + 0.008, X(d0) - 0.008, i / 4), v) for i in range(5) for v in (u0 + 0.006, u1 - 0.006)], 0.0016)
        iran(g, lambda a, b, gap, flank=flank: flank(X(0.87) - a, 0.056 + b, gap), 0.010)
        for d, up in ((2.24, 0.014), (3.18, -0.050)):
            stencil(g, flank, "NO STEP", X(d), up, 0.032, "Red", True, 1.0, f > 0)
        fasteners(g, flank, [(X(0.30), 0.006), (X(0.36), 0.012), (X(1.02), 0.026), (X(1.02), 0.036)], 0.0036, "Seal")
        # Engine bay: two flush scoops, the oil filler and a bank of louvres.
        for d, up in ((3.20, 0.012), (3.20, 0.050)):
            tile(g, "Flush intake", flank, [(X(d), up), (X(d + 0.17), up + 0.013), (X(d + 0.17), up - 0.013)], "MissileBlack", 0.0014, (0, f, 0), 4)
        g.tube("Oil filler", flank(X(3.44), 0.040, -0.004), flank(X(3.44), 0.040, 0.0036), 0.0090, dark, n=24)
        louvres(g, flank, X(3.62), X(3.46), -0.036, 0.006, 6, dark, 0.0032)

    # A radiator pod slung under the engine, open at both ends, with the exhausts beside it.
    pod = Hull(g, "Radiator pod", drawn(s, nose, [(2.92, 0.225, -0.24, -0.372, -0.300, 0.6, 0.46), (3.02, 0.240, -0.20, -0.405, -0.300, 0.6, 0.48), (3.22, 0.250, -0.18, -0.425, -0.290, 0.6, 0.52), (3.42, 0.245, -0.15, -0.412, -0.275, 0.6, 0.56), (3.58, 0.225, -0.12, -0.368, -0.250, 0.6, 0.60)]), skin, 4, 48)
    round_seams(g, pod, [X(3.10), X(3.46)], seam, pi, tau, 22)
    for x, out in ((X(2.92), 1), (X(3.58), -1)):
        z = (-0.300 if out > 0 else -0.262) * s
        for y in (0.108, -0.108):
            g.box("Radiator mouth", (x + out * 0.0008, y * s, z), (0.0016, 0.170 * s, (0.098 if out > 0 else 0.150) * s), "MissileBlack")
            for i in range(11):
                g.box("Radiator fin", (x + out * 0.0018, (y + (i - 5) * 0.0145) * s, z), (0.0014, 0.0010, (0.094 if out > 0 else 0.146) * s), "Titanium")
        g.box("Radiator divider", (x + out * 0.0020, 0, z), (0.004, 0.018 * s, 0.11 * s), skin)
    for f in (1, -1):
        stub(g, P(3.30, f * 0.285, -0.265), (-0.62, f * 0.18, -0.76), 0.0115, 0.050)
    hatch(g, pod.point, X(3.42), X(3.14), DOWN - 0.5, DOWN + 0.5, seam, "Bolt", (5, 6), 0.12, 0.0021, r=0.0017)

    # Belly: the camera ball, covers, rod aerials, drains.
    turret(g, (X(0.46), 0, -0.430 * s), 0.135 * s, "MohPanel", 0.30, 0.012)
    seams(g, body, [[(X(0.46) + 0.066 * cos(i * tau / 40), DOWN + 0.55 * sin(i * tau / 40)) for i in range(41)]], 0.0022, seam)
    for d0, d1, w in ((1.02, 1.26, 0.44), (1.36, 1.80, 0.60), (1.86, 2.36, 0.60)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (6, 8), 0.10, 0.0023, r=0.0018)
    for d, y, long in ((1.31, 0.12, 0.30), (1.62, -0.12, 0.24)):
        c = Vector((X(d), y * s, keel(d)))
        g.tube("Rod aerial socket", c + Vector((0, 0, 0.002)), c - Vector((0, 0, 0.010)), 0.0060, "Steel", 0.0046, 16)
        g.tube("Rod aerial", c - Vector((0, 0, 0.008)), c + Vector((-0.010, 0, -long * s)), 0.0030, skin, 0.0024, 12)
        g.ball("Rod aerial tip", c + Vector((-0.010, 0, -long * s)), (0.0036, 0.0036, 0.0045), "Seal", 12, 8)
    for d in (2.10, 2.58):
        blade(g, X(d), 0, keel(d) + 0.001, 0.034, 0.030, panel, 0.4, False)
    strobe(g, (X(2.44), 0, keel(2.44)), -1)
    drains(g, body, [(X(1.84), DOWN - 0.6), (X(1.84), DOWN + 0.6), (X(2.80), DOWN)])

    # The pusher engine's cooling gap, spinner and propeller.
    x, z = X(3.85), 0.038 * s
    turned(g, "Engine face", [(x - 0.001, 0.046), (x - 0.002, 0.0005)], "MissileBlack", 32, (0, 0, z), caps=False)
    turned(g, "Gearbox", [(x + 0.004, 0.034), (x - 0.012, 0.033), (X(3.90), 0.028)], "Pewter", 28, (0, 0, z))
    spinner(g, X(3.96), X(4.17), 0.120 * s, 0, z, "MohWhite", 3, 0.95)
    propeller(g, (X(3.965), 0, z), 0.74 * s, 0.105 * s, 3, 1, "MohWhite", "MohAmber", "X", 0.95, 0.9, stations=10)

    # A plain wing with square red tips, a slim boom on each half and a twin fin.
    rows = smooth_rows(panelled(s, nose, [(0.00, 2.10, 0.86, 0.330, 0.086), (0.60, 2.10, 0.86, 0.338, 0.084), (1.30, 2.10, 0.86, 0.350, 0.082), (3.20, 2.14, 0.77, 0.384, 0.070), (4.84, 2.18, 0.69, 0.413, 0.058), (4.94, 2.19, 0.67, 0.415, 0.050), (5.00, 2.23, 0.60, 0.416, 0.026)]), 3)
    boom_y = 1.30
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", "MohRed", borders=[s * (0.2 + 0.3 * i) for i in range(16)] + [4.8 * s])
        open_root(w)
        k.second_paint(g, w.obj, "MohRed", lambda c: abs(c.y) > 4.8 * s)
        joints(g, w, seam, dark, [m(1.50, 2.86, 0.76), m(2.90, 4.62, 0.76)], [m(0.36, 4.8, 0.11), m(0.36, 4.7, 0.40)], [(y * s, 0.02, 0.76) for y in (0.62, 1.60, 2.88, 3.80, 4.72)], [m(0.4, 4.78, 0.135, 64), m(0.4, 4.7, 0.425, 58), m(1.5, 4.7, 0.735, 50)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (1.75, 2.35, 3.10, 3.95):
                hatch(g, on, y * s, (y + 0.40) * s, 0.47, 0.69, seam, "Bolt", (5, 3), 0.14, 0.0019, r=0.0015)
            hatch(g, on, 0.70 * s, 1.08 * s, 0.16, 0.36, seam, "Bolt", (5, 3), 0.14, 0.0019, r=0.0015)
        for y in (1.72, 2.62, 3.12, 4.40):
            c = Vector(w.at(y * s, 0.78, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.0015), 0.095, 0.0078, skin)
        low = w.at(1.95 * s, 0.4, -1, 0)[2]
        k.pylon(g, X(2.26), X(2.78), low + 0.006, low - 0.040, f * 1.95 * s, 0.020, panel, seam)
        root = Vector(w.at(2.78 * s, 0.34, 1, 0))
        g.tube("Whip aerial base", root - Vector((0, 0, 0.002)), root + Vector((0, 0, 0.008)), 0.0050, "Seal", 0.0036, 14)
        g.tube("Whip aerial", root + Vector((0, 0, 0.006)), root + Vector((-0.012, 0, 0.150)), 0.0018, dark, 0.0010, 8)
        g.tube("Fuel cap", Vector(w.at(0.88 * s, 0.52, 1, -0.001)), Vector(w.at(0.88 * s, 0.52, 1, 0.0016)), 0.0105, "Steel", n=24)
        g.tube("Fuel cap latch", Vector(w.at(0.88 * s, 0.52, 1, 0.0016)), Vector(w.at(0.88 * s, 0.52, 1, 0.0022)), 0.0040, "Seal", n=12)
        c = P(2.42, f * 5.00, 0.416)
        g.box("Tip light bed", c, (0.080, 0.006, 0.016), dark, 0.0025)
        g.ball("Navigation light", c + Vector((0.018, f * 0.004, 0)), (0.012, 0.007, 0.0065), "Red" if f > 0 else "Jade", 18, 10)
        g.ball("Strobe", c + Vector((-0.014, f * 0.004, 0)), (0.007, 0.005, 0.005), "Frost", 14, 8)
        wicks(g, w, [s * (3.3 + 0.36 * i) for i in range(4)], 0.024)
        if f > 0:
            iran(g, on_wing(w, 3.55 * s, 0.36, 1), 0.070)
        else:
            wing_text(g, w, "P071A-020", 3.55 * s, 0.36, 0.270, dark, 1)
        wing_text(g, w, "P071A-020", 3.55 * s, 0.36, 0.270, dark, -1)

        y = f * boom_y
        boom = Hull(g, "Tail boom", drawn(s, nose, [(2.16, 0.006, 0.415, 0.395, 0.405, 1, 1), (2.24, 0.060, 0.452, 0.350, 0.400, 1, 1), (2.42, 0.088, 0.476, 0.318, 0.395, 1, 1), (2.80, 0.084, 0.470, 0.310, 0.390, 1, 1), (3.20, 0.074, 0.462, 0.314, 0.388, 1, 1), (4.70, 0.078, 0.480, 0.324, 0.402, 1, 1), (5.52, 0.080, 0.488, 0.328, 0.408, 1, 1), (5.66, 0.062, 0.470, 0.346, 0.408, 1, 1), (5.72, 0.012, 0.420, 0.396, 0.408, 1, 1)]), skin, 3, 32, y * s)
        for d in (3.96, 4.42):
            boom.band(X(d), 0.0070, "MohRed", 0.0009, "Boom band")
        for d in (3.10, 4.62):
            boom.band(X(d), 0.0026, seam, 0.0010, "Boom joint")
            fasteners(g, boom.point, [(X(d) + e, i * tau / 12) for i in range(12) for e in (-0.008, 0.008)], 0.0016)
        for t in (1, -1):
            stencil(g, boom.flank(t), "DANGER PROPELLER", X(4.19), 0.0, 0.130, "MohRed", True, 1.0, t > 0)
        hatch(g, boom.point, X(3.72), X(3.36), pi / 2 - 0.5, pi / 2 + 0.5, seam, "Bolt", (4, 2), 0.16, 0.0018, r=0.0014)

        fin = g.wing(smooth_rows([(z_ * s, (nose - d) * s, c_ * s, y * s, t_ * s) for z_, d, c_, t_ in ((0.42, 4.70, 0.96, 0.050), (0.50, 4.86, 0.81, 0.044), (0.62, 4.97, 0.71, 0.040), (0.85, 5.09, 0.60, 0.036), (1.17, 5.25, 0.455, 0.030), (1.20, 5.28, 0.415, 0.016))], 3), skin, 1, "Fin", None, True, borders=[s * (0.55 + 0.1 * i) for i in range(7)])
        joints(g, fin, seam, dark, [m(0.56, 1.13, 0.70)], [m(0.52, 1.16, 0.13)], [(q * s, 0.03, 0.70) for q in (0.66, 0.98)], [m(0.55, 1.14, 0.165, 16), m(0.55, 1.12, 0.66, 14)])
        for face in (1, -1):
            iran(g, on_fin(fin, 1.04 * s, 0.38, face), 0.046)
            hatch(g, lambda a, b, gap, face=face: on_fin(fin, 0.80 * s, 0.52, face)(a, b, gap), -0.020, 0.020, -0.026, 0.026, seam, "Bolt", (3, 4), 0.16, 0.0019, r=0.0015)
            c = Vector(fin.at(0.80 * s, 0.68, face, 0))
            g.box("Rudder actuator", c + Vector((0.006, face * 0.0022, 0)), (0.030, 0.0050, 0.010), panel, 0.0012)
            g.tube("Rudder rod", c + Vector((-0.008, face * 0.0042, 0)), c + Vector((-0.034, face * 0.0030, 0)), 0.0012, "Alloy", n=8)
        upright(g, fin, "NO HAND HOLD", 0.86 * s, 0.85, 0.150, dark, True)
        tip_light(g, fin, 1.18 * s, 0.5, 0.5)
        wicks(g, fin, [s * (0.72 + 0.16 * i) for i in range(3)], 0.020)

        # Half of the tailplane that joins the fins' tips, its front edge drawn forward to the middle.
        t = g.wing(panelled(s, nose, [(0.0, 5.10, 0.575, 1.190, 0.040), (0.10, 5.12, 0.555, 1.190, 0.040), (1.26, 5.28, 0.400, 1.190, 0.034), (1.34, 5.32, 0.350, 1.190, 0.018)]), skin, f, "Tailplane", None, borders=[s * 0.2 * i for i in range(1, 6)])
        open_root(t)
        joints(g, t, seam, dark, [m(0.16, 1.20, 0.68)], [m(0.02, 1.24, 0.14)], [(q * s, 0.03, 0.68) for q in (0.05, 0.62)], [m(0.05, 1.2, 0.17, 22), m(0.18, 1.18, 0.645, 20)])
        c = Vector(t.at(0.52 * s, 0.62, -1, 0))
        g.box("Elevator actuator", c - Vector((0, 0, 0.007)), (0.044, 0.018, 0.014), panel, 0.002)
        g.line("Elevator horn", [c + Vector((-0.020, 0, -0.008)), c + Vector((-0.040, 0, -0.014)), c + Vector((-0.040, 0, 0.004))], 0.0016, "Alloy", 8)
        wicks(g, t, [s * (0.4 + 0.3 * i) for i in range(3)], 0.020)

        # Fixed gear: a sprung strap each side, tied together by a wire between the wheels.
        spring_leg(g, [P(2.72, f * 0.20, -0.305), P(2.74, f * 0.36, -0.325), P(2.78, f * 0.52, -0.455), P(2.82, f * 0.80, -0.780), P(2.82, f * 0.83, -0.850)], P(2.82, f * 0.935, -0.850), 0.160 * s, 0.100 * s, f, (0.050 * s, 0.022 * s), (0.034 * s, 0.017 * s), skin, 5)
        with g.gear():
            g.box("Leg clamp", P(2.725, f * 0.24, -0.318), (0.058, 0.030, 0.012), "Steel", 0.002)
            for a in (-0.022, 0.022):
                g.tube("Clamp bolt", P(2.725, f * 0.24, -0.330) + Vector((a, 0, 0)), P(2.725, f * 0.24, -0.352) + Vector((a, 0, 0)), 0.0030, "Bolt", n=6)
    with g.gear():
        g.tube("Bracing wire", P(2.80, 0.83, -0.835), P(2.80, -0.83, -0.835), 0.0013, "Steel", n=8)
    c = P(5.40, 0, 1.150)
    g.box("Tail camera mount", c + Vector((0, 0, 0.004)), (0.018, 0.010, 0.010), "Steel")
    turned(g, "Tail camera", [(c.x + 0.016, 0.0056), (c.x + 0.014, 0.0072), (c.x - 0.018, 0.0072), (c.x - 0.020, 0.0050)], dark, 20, (0, 0, c.z - 0.005))
    leg(g, P(0.88, 0, -0.300), P(0.92, 0, -0.862), 0.145 * s, 0.085 * s, "MohAmber", thick=0.82, spokes=5)
    with g.gear():
        g.box("Nose leg collar", P(0.88, 0, -0.335), (0.040, 0.034, 0.010), "Steel", 0.002)
    k.quiet(g)


def eagle(g, at, wide, paint):
    """The maker's eagle on a surface at(forward, up, gap): a hooked head, then a wing that streams back in long feathers."""
    face = facing(at)
    spot = lambda x, y: at(x * wide, y * wide, 0.0020)
    head = [(0.50, 0.015), (0.478, 0.052), (0.43, 0.090), (0.36, 0.108), (0.27, 0.104), (0.21, 0.082), (0.20, 0.030), (0.25, 0.008), (0.31, 0.012), (0.36, 0.034), (0.41, 0.040), (0.45, 0.020), (0.482, -0.024)]
    outward(g.mesh("Eagle", [spot(*p) for p in head], [(0, 1, 12), (1, 11, 12), (1, 2, 11), (2, 10, 11), (2, 3, 10), (3, 9, 10), (3, 4, 9), (4, 8, 9), (4, 5, 8), (5, 6, 7), (5, 7, 8)], paint), face)["flat"] = True
    for i in range(6):
        t = i / 5
        x0, y0 = 0.255 - 0.045 * i, 0.104 - 0.010 * i
        x1, y1 = lerp(-0.50, -0.12, t), lerp(0.128, -0.085, t ** 0.8)
        n, verts = 8, []
        for j in range(n + 1):
            q = j / n
            x, y = lerp(x0, x1, q), lerp(y0, y1, q) + 0.040 * sin(pi * q) * (1 - t * 0.6)
            half = 0.0185 * (1 - q ** 2.2) + 0.0012
            verts += [spot(x, y + half), spot(x, y - half)]
        outward(g.mesh("Eagle", verts, [(2 * j, 2 * j + 1, 2 * j + 3, 2 * j + 2) for j in range(n)], paint), face)["flat"] = True


def wingloong2(g):
    s, nose = 4.30 / 20.5, 5.1
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    skin, panel, seam, dark = "WloSkin", "WloPanel", "WloSeam", "WloDark"
    step = tau / 80
    # A pointed nose under a high dome for the satellite dish, a slim waist, then the turboprop's cowl.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.020, -0.095, -0.135, -0.115, 1, 1), (0.05, 0.100, -0.045, -0.170, -0.112, 1, 1), (0.18, 0.200, 0.040, -0.225, -0.105, 1, 1), (0.45, 0.325, 0.190, -0.295, -0.090, 1, 1), (0.85, 0.425, 0.390, -0.350, -0.065, 1, 1), (1.30, 0.480, 0.525, -0.378, -0.040, 1, 0.98),
        (1.75, 0.500, 0.578, -0.385, -0.020, 1, 0.96), (2.20, 0.490, 0.545, -0.385, -0.010, 1, 0.94), (2.75, 0.455, 0.430, -0.385, 0.000, 1, 0.92), (3.25, 0.425, 0.365, -0.385, 0.000, 0.94, 0.90), (4.00, 0.412, 0.345, -0.385, 0.000, 0.88, 0.88), (5.80, 0.410, 0.345, -0.380, 0.005, 0.88, 0.88),
        (6.80, 0.400, 0.350, -0.350, 0.020, 0.90, 0.90), (7.60, 0.395, 0.390, -0.290, 0.060, 0.94, 0.94), (8.40, 0.385, 0.450, -0.225, 0.110, 1, 1), (9.10, 0.365, 0.500, -0.170, 0.160, 1, 1), (9.50, 0.340, 0.505, -0.150, 0.178, 1, 1), (9.57, 0.325, 0.500, -0.142, 0.180, 1, 1)]),
        skin, 2, 80, holes=[(X(3.30), X(2.18), DOWN - 3 * step, DOWN + 3 * step, 0.052, "Bay"), (X(6.42), X(5.22), DOWN + 3 * step, DOWN + 10 * step, 0.048, "Bay"), (X(6.42), X(5.22), DOWN - 10 * step, DOWN - 3 * step, 0.048, "Bay")])
    body = hull.point
    crown, keel = (lambda d: body(X(d), pi / 2)[2]), (lambda d: body(X(d), DOWN)[2])
    height = lambda x, z, gap, f: hull.flank(f)(x, z - sample(hull.rows, x)[3], gap)
    k.second_paint(g, hull.obj, panel, lambda c: c.z < sample(hull.rows, c.x)[3])
    k.second_paint(g, hull.obj, "WloDome", lambda c: c.x > X(3.25) and c.z > sample(hull.rows, c.x)[3])
    round_seams(g, hull, [X(3.25)], seam, 0, pi, 26)
    round_seams(g, hull, [X(0.32)], seam, bolts=20)
    round_seams(g, hull, [X(d) for d in (4.22, 6.62, 7.55, 8.55, 9.45)], seam, bolts=44)
    round_seams(g, hull, [X(d) for d in (1.62, 3.55)], seam, pi, tau, 24)
    seams(g, body, [[(X(0.10), a), (X(9.5), a)] for a in (0.0, pi)], 0.0027, seam)
    fasteners(g, body, [(X(lerp(0.40, 3.20, i / 46)), a) for i in range(47) for a in (0.075, pi - 0.075)], 0.0016)
    seams(g, body, [[(X(3.3), a), (X(7.5), a)] for a in (0.70, pi - 0.70)], 0.0019, seam)

    # Covers, domes and aerials along the back and the belly.
    for d0, d1, w in ((3.45, 4.02, 0.44), (4.40, 5.05, 0.44), (5.20, 5.85, 0.44), (6.00, 6.48, 0.44)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (7, 6), 0.10, 0.0022, r=0.0017)
    for d0, d1, w in ((1.70, 2.05, 0.46), (3.62, 4.12, 0.54), (4.34, 5.02, 0.54), (6.72, 7.40, 0.52), (7.66, 8.05, 0.52), (8.96, 9.30, 0.54)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (6, 7), 0.10, 0.0022, r=0.0017)
    for d, y, r in ((3.40, 0, 0.0140), (4.12, 0.09, 0.0120), (4.12, -0.09, 0.0120), (5.94, 0, 0.0140)):
        dome(g, (X(d), y * s, crown(d) - 0.0012), r)
    for d, h in ((5.12, 0.046), (6.56, 0.036)):
        blade(g, X(d), 0, crown(d) - 0.001, h, 0.032, skin, 0.42)
    for d, h in ((3.58, 0.036), (6.62, 0.032), (7.52, 0.030)):
        blade(g, X(d), 0, keel(d) + 0.001, h, 0.030, panel, 0.4, False)
    strobe(g, (X(4.28), 0, crown(4.28)), 1)
    strobe(g, (X(5.10), 0, keel(5.10)), -1)
    drains(g, body, [(X(3.34), DOWN - 0.5), (X(3.34), DOWN + 0.5), (X(6.58), DOWN + 0.4), (X(8.2), DOWN)])
    c = Vector((X(4.18), 0, keel(4.18)))  # the datalink's flat disc on its stalk
    g.tube("Datalink stalk", c + Vector((0, 0, 0.004)), c - Vector((0, 0, 0.022)), 0.0090, panel, 0.0075, 20)
    g.ball("Datalink disc", c - Vector((0, 0, 0.030)), (0.034, 0.034, 0.0105), "WloDome", 32, 10)
    g.torus("Datalink joint", c - Vector((0, 0, 0.030)), (0, 0, 1), 0.0340, 0.0010, seam, 36, 5)

    # Nose: the long probe, a pilot's camera under it, then the camera ball in its collar.
    probe(g, P(0.02, 0, -0.112), P(-0.66, 0, -0.105), 0.0042, "BatWhite", 0.52)
    turned(g, "Boom socket", [(X(0.05), 0.0135), (X(-0.03), 0.0090), (X(-0.06), 0.0050)], panel, 20, (0, 0, -0.114 * s))
    for f in (1, -1):
        q = Vector(body(X(0.30), DOWN + f * 0.62))
        g.tube("Pilot camera", q + Vector((-0.006, 0, 0.004)), q + Vector((0.012, f * 0.002, -0.002)), 0.0075, dark, n=20)
        g.tube("Pilot camera glass", q + Vector((0.0118, f * 0.002, -0.002)), q + Vector((0.0126, f * 0.002, -0.002)), 0.0058, "Cobalt", n=18)
    turret(g, (X(1.12), 0, -0.610 * s), 0.265 * s, panel, 0.28, 0.022)
    g.ball("Turret fairing", (X(1.14), 0, keel(1.14) + 0.006), (0.086, 0.068, 0.022), skin, 36, 12)

    for f, a0, a1 in both_sides(0.0, 1.0):
        side = lambda x, z, gap, f=f: height(x, z, gap, f)
        eagle(g, lambda a, b, gap, side=side: side(X(1.62) + a, 0.235 * s + b, gap), 0.185, dark)
        stencil(g, side, "WING LOONG II", X(2.28), 0.075 * s, 0.150, dark, True, 1.0, f > 0)
        stencil(g, side, "DO NOT TOUCH", X(0.62), 0.030 * s, 0.050, dark, True, 1.0, f > 0)
        for d, z in ((3.42, -0.12), (6.90, 0.16)):
            stencil(g, side, "NO STEP", X(d), z * s, 0.028, "Red", True, 1.0, f > 0)
        for d0, d1, z0, z1 in ((0.72, 1.02, -0.26, -0.12), (1.82, 2.14, -0.26, -0.08), (3.42, 3.80, 0.04, 0.24), (3.64, 4.06, -0.24, -0.06), (6.70, 7.18, -0.12, 0.12), (7.70, 8.30, -0.04, 0.26)):
            seams(g, side, [rounded(X(d1), X(d0), z0 * s, z1 * s, 0.22)], 0.0022, seam)
            fasteners(g, side, [(lerp(X(d1) + 0.008, X(d0) - 0.008, i / 5), v) for i in range(6) for v in (z0 * s + 0.006, z1 * s - 0.006)], 0.0015)
        fasteners(g, side, [(X(0.56), -0.02 * s), (X(0.56), -0.14 * s), (X(3.10), -0.16 * s)], 0.0042, "Seal")
        # The turboprop's flat exhaust, let into the side ahead of the propeller.
        mouth = rounded(X(9.38), X(9.08), 0.05 * s, 0.33 * s, 0.35)
        tile(g, "Exhaust well", side, mouth[:-1], "MissileBlack", 0.0012, (0, f, 0), 5)
        seams(g, side, [mouth], 0.0048, "Burnt", 0.0020)
        louvres(g, side, X(9.35), X(9.11), 0.08 * s, 0.30 * s, 5, "Burnt", 0.0044)
        louvres(g, side, X(8.84), X(8.64), -0.10 * s, 0.04 * s, 5, dark, 0.0032)

    # The intake stands on the back between the tails.
    cowl = Hull(g, "Intake cowl", drawn(s, nose, [
        (7.17, 0.235, 0.775, 0.34, 0.54, 0.86, 0.9), (7.32, 0.255, 0.792, 0.30, 0.52, 0.88, 0.9), (7.70, 0.262, 0.790, 0.26, 0.48, 0.92, 1), (8.30, 0.250, 0.745, 0.26, 0.42, 0.96, 1), (8.80, 0.215, 0.675, 0.28, 0.430, 0.9, 1), (9.16, 0.150, 0.610, 0.30, 0.470, 0.8, 1), (9.34, 0.085, 0.565, 0.34, 0.490, 0.8, 1), (9.42, 0.020, 0.520, 0.40, 0.490, 1, 1)]), skin, 2, 72)
    shell = cowl.point
    ring = lambda q, d: [Vector((X(d), (p := Vector(shell(X(7.17), i * tau / 48))).y * q, 0.565 * s + (p.z - 0.565 * s) * q)) for i in range(48)]
    k.recalc(g.loft("Intake lip", [ring(1.0, 7.17), ring(1.03, 7.12), ring(0.99, 7.075), ring(0.88, 7.08), ring(0.80, 7.16)], "WloDome", False))
    k.bore(g, "Intake duct", [ring(0.80, 7.16), ring(0.74, 7.42)], dark)
    g.mesh("Intake throat", ring(0.76, 7.36), [tuple(range(48)), tuple(range(47, -1, -1))], "MissileBlack")
    for i in range(-3, 4):
        g.box("Intake screen", (X(7.24), i * 0.050 * s, 0.560 * s), (0.0020, 0.0012, 0.290 * s * (1 - (i / 4.6) ** 2)), "Steel")
    for d in (7.40, 8.00, 8.62):
        seams(g, shell, [[(X(d), lerp(0.15, pi - 0.15, i / 24)) for i in range(25)]], 0.0024, seam)
        fasteners(g, shell, [(X(d) - 0.007, lerp(0.25, pi - 0.25, i / 14)) for i in range(15)], 0.0015)
    for a, b in ((0.42, 1.25), (pi - 1.25, pi - 0.42)):
        hatch(g, shell, X(7.92), X(7.50), a, b, seam, "Bolt", (4, 4), 0.12, 0.0020, r=0.0016)
    z = 0.180 * s
    turned(g, "Propeller gap", [(X(9.572), 0.320 * s), (X(9.60), 0.300 * s), (X(9.62), 0.300 * s)], dark, 40, (0, 0, z))
    spinner(g, X(9.72), X(10.35), 0.318 * s, 0, z, "WloDome", 3, 0.6)
    propeller(g, (X(9.74), 0, z), 1.16 * s, 0.165 * s, 3, 1, "BladeBlack", "MohAmber", "X", 0.6, 1.1, stations=10)

    # A long tapered wing on a flared root, with tall winglets.
    rows = smooth_rows(panelled(s, nose, [(0.34, 4.22, 2.02, -0.010, 0.175), (0.55, 4.36, 1.78, 0.000, 0.160), (0.90, 4.47, 1.58, 0.012, 0.146), (1.40, 4.53, 1.48, 0.028, 0.136), (5.00, 4.80, 1.11, 0.140, 0.096), (9.60, 5.15, 0.640, 0.285, 0.052), (9.96, 5.20, 0.600, 0.302, 0.046), (10.06, 5.27, 0.560, 0.330, 0.040)]), 3)
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[s * (1.8 + 0.4 * i) for i in range(20)])
        joints(g, w, seam, dark, [m(1.30, 3.60, 0.765), m(3.64, 6.20, 0.765), m(6.24, 9.40, 0.765)], [m(1.2, 9.6, 0.12), m(1.2, 9.4, 0.42), m(1.2, 9.3, 0.60)], [(y * s, 0.02, 0.765) for y in (1.18, 2.4, 3.62, 4.9, 6.22, 7.6, 8.8)], [m(1.3, 9.5, 0.145, 84), m(1.3, 9.3, 0.445, 72), m(1.3, 9.3, 0.74, 76)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (1.55, 2.75, 4.05, 5.30, 6.70, 8.00):
                hatch(g, on, y * s, (y + 0.60) * s, 0.46, 0.57, seam, "Bolt", (6, 2), 0.15, 0.0018, r=0.0013)
            hatch(g, on, 0.62 * s, 1.02 * s, 0.22, 0.44, seam, "Bolt", (4, 6), 0.12, 0.0020, r=0.0016)
            w.stripe(1.3 * s, 9.7 * s, 0.0, 0.036, panel, face, 0.0008, "De-icing boot")
        for y in (1.55, 3.35, 3.90, 6.00, 6.50, 9.00):
            c = Vector(w.at(y * s, 0.78, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.0015), 0.098, 0.0072, skin)
        for y in (1.70, 2.55, 3.40):
            low = min(w.at(y * s, u, -1, 0)[2] for u in (0.25, 0.5))
            k.pylon(g, X(4.84), X(5.66), low + 0.007, low - 0.046, f * y * s, 0.020, panel, seam)
        for y in (2.10, 4.55):
            c = Vector(w.at(y * s, 0.32, 1, 0.0010))
            g.tube("Fuel cap", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.0008)), 0.0095, "Steel", n=22)
            g.tube("Fuel cap latch", c, c + Vector((0, 0, 0.0014)), 0.0036, "Seal", n=12)
        wicks(g, w, [s * (6.6 + 0.5 * i) for i in range(6)], 0.026)
        wing_text(g, w, "WING LOONG II", 6.30 * s, 0.36, 0.330, dark, 1)
        wing_text(g, w, "WL-II", 6.30 * s, 0.36, 0.150, dark, -1)
        lights = Vector(w.at(5.6 * s, 0.0, 1, 0))
        g.ball("Landing light", lights - Vector((0.004, 0, 0)), (0.007, 0.022, 0.0055), "Glass", 18, 10)

        winglet = g.wing(smooth_rows([(z_ * s, (nose - d) * s, c_ * s, f * y_ * s, t_ * s) for z_, d, c_, y_, t_ in ((0.310, 5.215, 0.600, 10.03, 0.050), (0.40, 5.30, 0.570, 10.090, 0.046), (0.60, 5.42, 0.530, 10.125, 0.038), (1.45, 5.88, 0.360, 10.225, 0.022), (1.58, 5.97, 0.310, 10.240, 0.017), (1.62, 6.04, 0.230, 10.245, 0.008))], 3), skin, 1, "Winglet", None, True, borders=[s * (0.7 + 0.15 * i) for i in range(5)])
        joints(g, winglet, seam, dark, (), [m(0.50, 1.52, 0.14)], [(0.52 * s, 0.03, 0.97)], [m(0.55, 1.5, 0.18, 18), m(0.55, 1.5, 0.80, 16)])
        tip_light(g, w, 10.04 * s, 0.10, 0.8)

        # Half of the V tail, its ruddervator split in two.
        tail = g.wing(panelled(s, nose, [(0.20, 7.55, 1.50, 0.060, 0.125), (0.45, 7.64, 1.42, 0.205, 0.112), (1.80, 8.13, 1.06, 0.985, 0.078), (3.16, 8.63, 0.715, 1.770, 0.048), (3.27, 8.69, 0.640, 1.835, 0.034), (3.30, 8.76, 0.520, 1.852, 0.016)]), skin, f, "Tail", None, borders=[s * (0.6 + 0.2 * i) for i in range(13)])
        joints(g, tail, seam, dark, [m(0.62, 1.86, 0.68), m(1.90, 3.12, 0.68)], [m(0.5, 3.2, 0.13), m(0.5, 3.1, 0.40)], [(q * s, 0.03, 0.68) for q in (0.88, 1.88, 2.55)], [m(0.6, 3.15, 0.155, 34), m(0.65, 3.1, 0.65, 32)])
        for face in (1, -1):
            tail.stripe(0.70 * s, 3.18 * s, 0.0, 0.050, panel, face, 0.0008, "De-icing boot")
            chord = sample(tail.rows, 2.2 * s)[1]
            read = lambda a, b, face=face: tail.at(2.2 * s + b * 0.86, 0.36 - f * face * a / chord, face, 0.0020)
            outward(k.letters(g, "WL-II", 0.100, read, dark), Vector(tail.at(2.2 * s, 0.36, face, 0.01)) - Vector(tail.at(2.2 * s, 0.36, face, 0)))
        for q in (1.20, 2.50):
            c = Vector(tail.at(q * s, 0.68, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.002), 0.085, 0.0066, skin)
        c = Vector(tail.at(3.28 * s, 0.35, 1, 0))
        g.tube("Tail aerial", c, c + Vector((0, 0, 0.026)), 0.0030, "BatWhite", 0.0022, 12)
        wicks(g, tail, [s * (1.9 + 0.32 * i) for i in range(4)], 0.022)

        # The main leg: an arm out from the body's corner, then an upright strut to its wheel.
        knee, hub = P(5.72, f * 1.20, -0.985), P(5.80, f * 1.385, -1.315)
        with g.gear():
            top = P(5.46, f * 0.27, -0.255)
            g.tube("Leg arm", top, knee, 0.0125, "BatWhite", 0.0105, 20)
            g.box("Leg knee", knee, (0.032, 0.024, 0.034), "BatWhite", 0.004)
            for t in (0.12, 0.92):
                g.torus("Leg collar", top.lerp(knee, t), knee - top, 0.0132, 0.0024, "Steel", 22, 6)
            g.tube("Retraction jack", P(6.20, f * 0.24, -0.27), top.lerp(knee, 0.46), 0.0055, "Alloy", n=14)
            g.tube("Jack sleeve", P(6.20, f * 0.24, -0.27), P(6.20, f * 0.24, -0.27).lerp(top.lerp(knee, 0.46), 0.55), 0.0082, "Steel", n=16)
            g.line("Brake line", [top.lerp(knee, t) + Vector((-0.0135, 0, 0.002)) for t in (0.05, 0.5, 0.96)], 0.0018, "Hose", 7)
        leg(g, knee + Vector((0, 0, 0.012)), hub, 0.235 * s, 0.150 * s, "BatWhite", side=f, thick=0.86, spokes=8)
        q = Vector(body(X(5.8), DOWN + f * 10 * step))
        door(g, (X(6.40), q.y, q.z), (X(5.24), q.y, q.z), (0, f * 0.040, -0.034), skin, -f, 5, 0.0026)
        slot = [(X(6.42), DOWN + f * 3 * step), (X(5.22), DOWN + f * 3 * step), (X(5.22), DOWN + f * 10 * step), (X(6.42), DOWN + f * 10 * step)]
        k.shut(g, body, slot, skin, seam)
        for d in (5.45, 5.80, 6.15):
            g.box("Bay frame", P(d, f * 0.22, -0.255), (0.0045, 0.046, 0.032), "BayRib")
        g.line("Bay pipe", [P(5.28, f * 0.17, -0.21), P(5.8, f * 0.18, -0.20), P(6.36, f * 0.17, -0.21)], 0.0016, "Wire" if f > 0 else "Alloy", 6)

    ventral = g.wing([(z_ * s, (nose - d) * s, c_ * s, 0, t_ * s) for z_, d, c_, t_ in ((0.14, 7.98, 0.90, 0.066), (0.60, 8.10, 0.78, 0.056), (1.12, 8.22, 0.655, 0.044), (1.19, 8.27, 0.585, 0.030), (1.21, 8.33, 0.47, 0.014))], skin, -1, "Ventral fin", None, True, [s * (0.3 + 0.12 * i) for i in range(7)])
    joints(g, ventral, seam, dark, [m(0.40, 1.10, 0.68)], [m(0.36, 1.15, 0.14)], [(0.76 * s, 0.04, 0.68)], [m(0.4, 1.12, 0.17, 14), m(0.42, 1.08, 0.64, 12)])
    strobe(g, P(8.62, 0, -1.205), -1, 0.0052)

    # The nose wheel folds back into its bay; a fairing plate rides on the leg.
    a0, a1 = DOWN - 3 * step, DOWN + 3 * step
    k.shut(g, body, [(X(3.30), a0), (X(2.18), a0), (X(2.18), a1), (X(3.30), a1)], skin, seam, [[(X(3.30), DOWN), (X(2.18), DOWN)]])
    leg(g, P(2.36, 0, -0.24), P(2.46, 0, -1.360), 0.190 * s, 0.105 * s, "BatWhite", braces=((P(3.10, 0.06, -0.26), 0.60), (P(3.10, -0.06, -0.26), 0.60)), thick=0.90, spokes=6, lamp=True)
    for f in (1, -1):
        c = Vector(body(X(2.7), DOWN + f * 3 * step))
        door(g, (X(3.28), c.y, c.z), (X(2.20), c.y, c.z), (0, f * 0.014, -0.050), skin, -f, 5, 0.0026)
        g.line("Bay pipe", [P(2.24, f * 0.09, -0.19), P(2.7, f * 0.10, -0.18), P(3.24, f * 0.09, -0.19)], 0.0016, "Wire" if f > 0 else "Alloy", 6)
    k.quiet(g)


def ch95(g):
    s, nose = 4.10 / 12.0, 3.35
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    top, belly, panel, seam, dark = "ChiTop", "ChiBelly", "ChiPanel", "ChiSeam", "ChiDark"
    # A beaked nose, a domed back, and shoulders that melt into the wing.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.025, -0.205, -0.245, -0.225, 1, 1), (0.05, 0.125, -0.145, -0.275, -0.222, 1, 1), (0.18, 0.225, -0.035, -0.310, -0.212, 1, 0.96), (0.45, 0.330, 0.135, -0.350, -0.185, 0.96, 0.90), (0.85, 0.415, 0.300, -0.385, -0.145, 0.92, 0.86), (1.30, 0.465, 0.400, -0.408, -0.105, 0.88, 0.84),
        (1.90, 0.490, 0.445, -0.420, -0.060, 0.86, 0.82), (2.50, 0.490, 0.425, -0.420, -0.030, 0.86, 0.82), (3.10, 0.480, 0.380, -0.412, -0.005, 0.84, 0.82), (3.80, 0.455, 0.345, -0.392, 0.005, 0.84, 0.82), (4.40, 0.410, 0.325, -0.350, 0.010, 0.86, 0.85), (4.95, 0.340, 0.300, -0.275, 0.020, 0.92, 0.92),
        (5.32, 0.260, 0.255, -0.195, 0.028, 1, 1), (5.46, 0.200, 0.215, -0.145, 0.030, 1, 1)]), top, 3, 80)
    body = hull.point
    crown, keel = (lambda d: body(X(d), pi / 2)[2]), (lambda d: body(X(d), DOWN)[2])
    k.second_paint(g, hull.obj, belly, lambda c: c.z < sample(hull.rows, c.x)[3])
    k.second_paint(g, hull.obj, "ChiSaddle", lambda c: c.x < X(1.90) and c.z > sample(hull.rows, c.x)[3])
    k.second_paint(g, hull.obj, dark, lambda c: c.x < X(5.4599))
    round_seams(g, hull, [X(1.90)], seam, 0, pi, 28)
    round_seams(g, hull, [X(d) for d in (0.30, 1.62, 3.02)], seam, pi, tau, 26)
    round_seams(g, hull, [X(d) for d in (4.42, 5.24)], seam, bolts=40)
    seams(g, body, [[(X(0.08), a), (X(5.4), a)] for a in (0.0, pi)], 0.0026, seam)
    fasteners(g, body, [(X(lerp(0.30, 1.85, i / 26)), a) for i in range(27) for a in (0.09, pi - 0.09)], 0.0017)
    lid = [(X(0.36), pi / 2 - 0.55), (X(0.44), pi / 2 - 0.80), (X(1.28), pi / 2 - 0.86), (X(1.40), pi / 2 - 0.66)]
    lid += [(x, pi - a) for x, a in reversed(lid)]
    seams(g, body, [[*lid, lid[0]]], 0.0028, seam)
    fasteners(g, body, [(lerp(p[0], q[0], i / 6), lerp(p[1], q[1], i / 6) + (0.05 if p[1] < pi / 2 else -0.05)) for p, q in zip(lid, lid[1:]) for i in range(6)], 0.0018)
    for d0, d1, w in ((2.02, 2.42, 0.42), (3.00, 3.50, 0.46), (3.66, 4.20, 0.46)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (6, 6), 0.10, 0.0022, r=0.0018)

    # On the back: a blade, the datalink's drum on its stalk, domes, and the engine's round intake.
    blade(g, X(1.62), 0, crown(1.62) - 0.001, 0.056, 0.044, top, 0.42)
    c = Vector((X(2.62), 0, crown(2.62)))
    g.tube("Datalink stalk", c - Vector((0, 0, 0.004)), c + Vector((0, 0, 0.026)), 0.0135, panel, 0.0110, 22)
    turned(g, "Datalink drum", [(0, 0.0005), (0.001, 0.030), (0.006, 0.0350), (0.017, 0.0355), (0.024, 0.0320), (0.028, 0.0200), (0.029, 0.0005)], "ChiSaddle", 36)
    drum = g.parts[-1]
    drum.data.transform(Matrix.Translation(c + Vector((0, 0, 0.024))) @ Matrix.Rotation(-pi / 2, 4, "Y"))
    g.torus("Datalink joint", c + Vector((0, 0, 0.0355)), (0, 0, 1), 0.0355, 0.0010, seam, 36, 5)
    for d, y in ((1.44, 0), (2.90, 0.12), (2.90, -0.12)):
        dome(g, (X(d), y * s, body(X(d), pi / 2 - y * 2.2)[2] - 0.0012), 0.0125)
    pipe = Hull(g, "Intake pipe", drawn(s, nose, [(4.20, 0.115, 0.500, 0.26, 0.385, 1, 1), (4.34, 0.118, 0.502, 0.24, 0.380, 1, 1), (4.70, 0.112, 0.470, 0.22, 0.350, 1, 1), (5.05, 0.085, 0.390, 0.20, 0.290, 1, 1), (5.22, 0.020, 0.300, 0.20, 0.250, 1, 1)]), dark, 4, 40)
    ring = lambda q, d: [Vector((X(d), (p := Vector(pipe.point(X(4.20), i * tau / 40))).y * q, 0.385 * s + (p.z - 0.385 * s) * q)) for i in range(40)]
    k.recalc(g.loft("Intake lip", [ring(1.0, 4.20), ring(1.05, 4.175), ring(1.0, 4.15), ring(0.86, 4.165), ring(0.80, 4.22)], "Alloy", False))
    g.mesh("Intake throat", ring(0.82, 4.205), [tuple(range(40)), tuple(range(39, -1, -1))], "MissileBlack")
    for i in range(-3, 4):
        g.box("Intake screen", (X(4.185), i * 0.026 * s, 0.385 * s), (0.0018, 0.0011, 0.196 * s * (1 - (i / 4.2) ** 2) ** 0.5), "Steel")
    pipe.band(X(4.52), 0.0050, "Steel", 0.0010, "Intake clamp")
    strobe(g, (X(4.32), 0, 0.502 * s), 1)

    probe(g, P(0.02, 0, -0.222), P(-0.82, 0, -0.222), 0.0050, "ChiRed", 0.36)
    turned(g, "Boom socket", [(X(0.05), 0.0160), (X(-0.03), 0.0105), (X(-0.06), 0.0056)], "Steel", 20, (0, 0, -0.224 * s))
    c = Vector(body(X(0.17), DOWN))
    g.tube("Chin camera", c + Vector((-0.004, 0, 0.006)), c + Vector((0.004, 0, -0.012)), 0.0125, top, 0.0110, 6)
    g.tube("Chin camera glass", c + Vector((0.0040, 0, -0.0119)), c + Vector((0.0043, 0, -0.0126)), 0.0070, "Cobalt", n=20)
    turret(g, (X(0.98), 0, -0.630 * s), 0.212 * s, panel, 0.28, 0.016)
    seams(g, body, [[(X(0.98) + 0.086 * cos(i * tau / 40), DOWN + 0.52 * sin(i * tau / 40)) for i in range(41)]], 0.0022, seam)

    for f, a0, a1 in both_sides(0.0, 1.0):
        flank = hull.flank(f)
        stencil(g, flank, "CH-95", X(1.26), 0.062, 0.160, dark, True, 1.0, f > 0)
        for d, up in ((2.08, 0.036), (4.70, 0.020)):
            stencil(g, flank, "NO STEP", X(d), up, 0.032, "Red", True, 1.0, f > 0)
        for d0, d1, u0, u1 in ((0.72, 0.96, -0.050, -0.016), (1.72, 1.86, -0.062, -0.018), (2.02, 2.34, -0.080, -0.024), (1.97, 2.18, 0.058, 0.100), (4.52, 4.86, -0.052, 0.038)):
            seams(g, flank, [rounded(X(d1), X(d0), u0, u1, 0.22)], 0.0021, seam)
            fasteners(g, flank, [(lerp(X(d1) + 0.008, X(d0) - 0.008, i / 4), v) for i in range(5) for v in (u0 + 0.006, u1 - 0.006)], 0.0016)
        fasteners(g, flank, [(X(0.34), 0.010), (X(0.40), 0.018), (X(1.78), 0.050), (X(1.78), 0.062)], 0.0038, "Seal")
        louvres(g, flank, X(5.16), X(4.94), -0.014, 0.040, 6, dark, 0.0034)
        tile(g, "Flush intake", flank, [(X(4.10), -0.045), (X(4.34), -0.026), (X(4.34), -0.064)], "MissileBlack", 0.0014, (0, f, 0), 4)
        stub(g, P(5.02, f * 0.20, -0.215), (-0.70, f * 0.18, -0.68), 0.0120, 0.050)

    # Belly: covers, aerials and the radiator box behind the wheels.
    for d0, d1, w in ((1.70, 2.20, 0.60), (2.30, 2.92, 0.60), (3.12, 3.66, 0.56)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (6, 8), 0.10, 0.0023, r=0.0018)
    for d, h in ((2.24, 0.036), (3.06, 0.034)):
        blade(g, X(d), 0, keel(d) + 0.001, h, 0.032, belly, 0.4, False)
    dome(g, (X(1.66), 0, keel(1.66) + 0.001), 0.0150)
    strobe(g, (X(3.74), 0, keel(3.74)), -1)
    drains(g, body, [(X(2.96), DOWN - 0.5), (X(2.96), DOWN + 0.5), (X(3.80), DOWN + 0.4)])
    box = Hull(g, "Radiator box", drawn(s, nose, [(4.16, 0.205, -0.30, -0.465, -0.380, 0.4, 0.42), (4.28, 0.215, -0.28, -0.500, -0.380, 0.4, 0.42), (4.72, 0.210, -0.24, -0.480, -0.360, 0.4, 0.44), (4.92, 0.195, -0.22, -0.430, -0.330, 0.4, 0.46)]), belly, 4, 48)
    round_seams(g, box, [X(4.40)], seam, pi, tau, 20)
    hatch(g, box.point, X(4.82), X(4.48), DOWN - 0.4, DOWN + 0.4, seam, "Bolt", (5, 6), 0.12, 0.0021, r=0.0017)
    for x, z, h, out in ((X(4.16), -0.392, 0.118, 1), (X(4.92), -0.345, 0.130, -1)):
        g.box("Radiator mouth", (x + out * 0.0008, 0, z * s), (0.0016, 0.340 * s, h * s), "MissileBlack")
        for i in range(19):
            g.box("Radiator fin", (x + out * 0.0018, (i - 9) * 0.0178 * s, z * s), (0.0014, 0.0010, h * 0.96 * s), "Titanium")

    # The pusher engine's cooling gap, spinner and propeller.
    x, z = X(5.46), 0.033 * s
    turned(g, "Engine face", [(x - 0.001, 0.056), (x - 0.002, 0.0005)], "MissileBlack", 32, (0, 0, z), caps=False)
    turned(g, "Gearbox", [(x + 0.004, 0.044), (x - 0.014, 0.043), (X(5.53), 0.036)], "Pewter", 28, (0, 0, z))
    spinner(g, X(5.60), X(5.98), 0.148 * s, 0, z, top, 3, 0.9)
    propeller(g, (X(5.61), 0, z), 0.86 * s, 0.128 * s, 3, 1, "BladeBlack", "BladeTip", "X", 0.9, 0.9, stations=10)

    # The wing leaves the shoulders in a broad curve and ends in swept, upturned tips.
    rows = smooth_rows(panelled(s, nose, [(0.34, 1.95, 2.87, 0.100, 0.170), (0.46, 2.25, 2.52, 0.135, 0.170), (0.54, 2.56, 2.17, 0.162, 0.166), (0.66, 2.86, 1.80, 0.188, 0.156), (0.84, 3.08, 1.50, 0.212, 0.145), (1.05, 3.20, 1.33, 0.226, 0.135), (1.30, 3.27, 1.18, 0.240, 0.122), (1.70, 3.31, 1.10, 0.254, 0.112), (5.00, 3.56, 0.72, 0.368, 0.066),
        (5.30, 3.61, 0.68, 0.396, 0.064), (5.52, 3.70, 0.635, 0.462, 0.072), (5.70, 3.83, 0.585, 0.590, 0.092), (5.84, 4.00, 0.520, 0.780, 0.112), (5.94, 4.19, 0.440, 0.990, 0.110), (5.99, 4.32, 0.360, 1.130, 0.080), (6.00, 4.38, 0.260, 1.170, 0.030)]), 3)
    boom_y = 1.34
    for f in (1, -1):
        w = g.wing(rows, top, f, "Wing", None, borders=[s * (1.9 + 0.3 * i) for i in range(11)])
        k.second_paint(g, w.obj, belly, lambda c, w=w: k.w_below(w, c))
        joints(g, w, seam, dark, [m(1.60, 3.10, 0.765), m(3.14, 4.96, 0.765)], [m(1.2, 5.2, 0.12), m(1.2, 5.1, 0.42)], [(y * s, 0.02, 0.765) for y in (1.55, 2.3, 3.12, 4.1, 5.0)] + [(5.22 * s, 0.02, 0.98)], [m(1.25, 5.15, 0.145, 60), m(1.25, 5.1, 0.445, 54), m(1.6, 5.0, 0.74, 50)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (1.72, 2.45, 3.30, 4.25):
                hatch(g, on, y * s, (y + 0.44) * s, 0.48, 0.70, seam, "Bolt", (5, 3), 0.14, 0.0019, r=0.0015)
            hatch(g, on, 0.70 * s, 0.98 * s, 0.34, 0.54, seam, "Bolt", (4, 5), 0.13, 0.0020, r=0.0016)
        for y in (1.80, 2.85, 3.35, 4.70):
            c = Vector(w.at(y * s, 0.78, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.0015), 0.098, 0.0078, belly)
        for y in (1.95, 2.75):
            low = min(w.at(y * s, u, -1, 0)[2] for u in (0.25, 0.5))
            k.pylon(g, X(3.50), X(4.06), low + 0.006, low - 0.040, f * y * s, 0.020, belly, seam)
        c = Vector(w.at(1.04 * s, 0.30, 1, 0.0010))
        g.tube("Fuel cap", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.0010)), 0.0110, "Steel", n=22)
        g.tube("Fuel cap latch", c, c + Vector((0, 0, 0.0016)), 0.0042, "Seal", n=12)
        wicks(g, w, [s * (3.4 + 0.36 * i) for i in range(5)], 0.024)
        tip_light(g, w, 5.42 * s, 0.05, 0.9)
        wing_text(g, w, "CH-95", 3.70 * s, 0.36, 0.210, dark, 1)
        wing_text(g, w, "CH-95", 3.70 * s, 0.36, 0.210, dark, -1)

        # A boom under each half of the wing carries a fin that reaches above and below it.
        y = f * boom_y
        boom = Hull(g, "Tail boom", drawn(s, nose, [(3.44, 0.006, 0.215, 0.195, 0.205, 1, 1), (3.54, 0.052, 0.255, 0.150, 0.205, 1, 1), (3.80, 0.078, 0.285, 0.128, 0.207, 1, 1), (4.40, 0.076, 0.290, 0.138, 0.214, 1, 1), (5.80, 0.064, 0.302, 0.174, 0.238, 1, 1), (7.10, 0.054, 0.310, 0.202, 0.256, 1, 1), (7.26, 0.040, 0.296, 0.216, 0.256, 1, 1), (7.32, 0.008, 0.264, 0.248, 0.256, 1, 1)]), top, 3, 32, y * s)
        k.second_paint(g, boom.obj, belly, lambda c, boom=boom: c.z < sample(boom.rows, c.x)[3])
        for d in (4.62, 6.20):
            boom.band(X(d), 0.0026, seam, 0.0010, "Boom joint")
            fasteners(g, boom.point, [(X(d) + e, i * tau / 12) for i in range(12) for e in (-0.008, 0.008)], 0.0016)
        for t in (1, -1):
            stencil(g, boom.flank(t), "DANGER  PROPELLER", X(5.52), 0.006, 0.130, "ChiRed", True, 1.0, t > 0)
        hatch(g, boom.point, X(5.14), X(4.80), pi / 2 - 0.5, pi / 2 + 0.5, seam, "Bolt", (4, 2), 0.16, 0.0018, r=0.0014)
        fin = g.wing(smooth_rows([(z_ * s, (nose - d) * s, c_ * s, y * s, t_ * s) for z_, d, c_, t_ in ((-0.08, 6.62, 0.55, 0.016), (-0.05, 6.57, 0.64, 0.030), (0.24, 6.46, 0.80, 0.046), (0.60, 6.56, 0.70, 0.040), (1.18, 6.74, 0.535, 0.031), (1.23, 6.78, 0.48, 0.018))], 3), top, 1, "Fin", None, True, borders=[s * (0.3 + 0.12 * i) for i in range(8)])
        joints(g, fin, seam, dark, [m(0.36, 1.12, 0.68)], [m(0.34, 1.18, 0.13)], [(q * s, 0.03, 0.68) for q in (0.62, 0.90)], [m(0.36, 1.16, 0.165, 18), m(0.38, 1.1, 0.64, 16)])
        upright(g, fin, "CH-95", 0.80 * s, 0.37, 0.105, dark)
        for face in (1, -1):
            c = Vector(fin.at(0.56 * s, 0.64, face, 0))
            fairing(g, (c.x, c.y + face * 0.0012, c.z), 0.085, 0.0062, top)
        wicks(g, fin, [s * (0.6 + 0.2 * i) for i in range(3)], 0.020)

        t = g.wing(panelled(s, nose, [(0.0, 6.56, 0.60, 0.262, 0.040), (0.10, 6.56, 0.60, 0.262, 0.040), (1.34, 6.58, 0.57, 0.262, 0.036)]), top, f, "Tailplane", None, borders=[s * 0.2 * i for i in range(1, 7)])
        open_root(t)
        k.second_paint(g, t.obj, belly, lambda c, t=t: k.w_below(t, c))
        joints(g, t, seam, dark, [m(0.10, 1.24, 0.68)], [m(0.02, 1.28, 0.14)], [(q * s, 0.03, 0.68) for q in (0.05, 0.66)], [m(0.05, 1.25, 0.17, 22), m(0.12, 1.22, 0.645, 20)])
        c = Vector(t.at(0.62 * s, 0.68, -1, 0))
        fairing(g, (c.x, c.y, c.z - 0.001), 0.075, 0.0062, belly)
        wicks(g, t, [s * (0.4 + 0.3 * i) for i in range(3)], 0.020)

        # Fixed gear: one bowed spring from wheel to wheel, clamped under the belly.
        spring_leg(g, [P(3.92, 0, -0.402), P(3.92, f * 0.30, -0.420), P(3.93, f * 0.62, -0.540), P(3.95, f * 0.86, -0.800), P(3.97, f * 0.975, -1.170)], P(3.97, f * 1.085, -1.170), 0.205 * s, 0.120 * s, f, (0.090 * s, 0.026 * s), (0.044 * s, 0.018 * s), belly, 5)
        with g.gear():
            for a in (-0.024, 0.024):
                g.tube("Clamp bolt", P(3.92, f * 0.12, -0.426) + Vector((a, 0, 0)), P(3.92, f * 0.12, -0.452) + Vector((a, 0, 0)), 0.0034, "Bolt", n=6)
    with g.gear():
        g.box("Leg clamp", P(3.92, 0, -0.432), (0.074, 0.110, 0.009), "Steel", 0.002)
    leg(g, P(1.40, 0, -0.395), P(1.50, 0, -1.205), 0.165 * s, 0.092 * s, "BatWhite", braces=((P(1.92, 0.05, -0.41), 0.55), (P(1.92, -0.05, -0.41), 0.55)), thick=0.86, spokes=5, lamp=True)
    with g.gear():
        g.box("Nose leg collar", P(1.40, 0, -0.415), (0.046, 0.040, 0.010), "Steel", 0.002)
        g.box("Brace bracket", P(1.92, 0, -0.424), (0.026, 0.052, 0.010), "Steel", 0.002)
    k.quiet(g)


EXHIBITS = {
    "mohajer6": ("Mohajer-6", mohajer6),
    "wingloong2": ("Wing-Loong-II", wingloong2),
    "ch95": ("CH-95", ch95),
}
