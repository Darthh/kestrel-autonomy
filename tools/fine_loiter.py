"""Detailed builders for the Switchblade 600, HX-2, Warmate, Hornet and Harop, undersides included. Measured in metres from published sizes
and photographs, then scaled to hangar units. Exterior art only: they carry nothing."""

from math import cos, pi, sin

from mathutils import Matrix, Vector

import fine_cameras as cam
import fine_kit as k
from fine_deltas import half, panel
from fine_kit import DOWN, Hull, drawn, fasteners, hatch, joints, round_seams, rounded, seams, stencil, tip_light, turned
from fleet_geometry import lerp, sample

PALETTE = {
    "SwbBody": "34373b", "SwbPanel": "3f4347", "SwbSeam": "686d72", "SwbWing": "918e80", "SwbWingSeam": "5d5b51", "SwbInk": "a9adb0", "SwbDark": "1b1d20", "SwbBlade": "2b2d30",
    "HxSkin": "4b5055", "HxPanel": "565b61", "HxSeam": "2a2d31", "HxInk": "c3c7ca", "HxDark": "1c1e21", "HxRing": "8d3f7c", "HxHorn": "a5342f", "HxBlade": "35383c",
    "WmtSkin": "bcc4ca", "WmtPanel": "c9d0d5", "WmtSeam": "747d85", "WmtBrass": "b89a58", "WmtDark": "24272b", "WmtBlade": "26282b",
    "HrnFoam": "868a8d", "HrnSeam": "5b5f63", "HrnPlastic": "5f656a", "HrnFlap": "6d7378", "HrnTail": "9da2a5", "HrnTape": "bcc0c1", "HrnBlade": "a3a8ab", "HrnBrass": "c08a3a", "HrnPink": "b8405c",
    "HopSkin": "9ca3aa", "HopPanel": "a8aeb5", "HopSeam": "6b7279", "HopDark": "24272b", "HopBlade": "3f3b37", "HopBrass": "a88d55",
}
UP, LOW = Vector((0, 0, 1)), Vector((0, 0, -1))


def vents(g, on, u0, u1, v0, v1, n, lip, up, gap=0.0014, step=0.012):
    """Dark slots across `u`, each with a raised lip behind it."""
    q = (u1 - u0) / n
    for i in range(n):
        a = u0 + q * i
        k.tile(g, "Vent", on, rounded(a + 0.30 * q, a + 0.95 * q, v0, v1, 0.3)[:-1], "MissileBlack", gap, up, 3, step)
        seams(g, on, [[(a + 0.22 * q, v0), (a + 0.22 * q, v1)]], 0.30 * q, lip, 3 * gap, step, "Vent lip")


def switchblade(g):
    s, nose = 2.05, 0.66
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, fill, seam, dark, ink, foil, foilseam = "SwbBody", "SwbPanel", "SwbSeam", "SwbDark", "SwbInk", "SwbWing", "SwbWingSeam"
    # A round-backed, flat-bellied front body that steps down to a slim tail.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.108, 0.0640, 0.064, -0.064, 0, 1, 1), (0.116, 0.0720, 0.072, -0.072, 0, 1, 0.92), (0.135, 0.0790, 0.079, -0.079, 0, 0.96, 0.78), (0.170, 0.0820, 0.082, -0.082, 0, 0.92, 0.64), (0.400, 0.0820, 0.082, -0.082, 0, 0.90, 0.60), (0.424, 0.0815, 0.082, -0.079, 0, 0.90, 0.60),
        (0.436, 0.0805, 0.082, -0.066, 0, 0.90, 0.62), (0.448, 0.0795, 0.082, -0.056, 0, 0.90, 0.64), (0.500, 0.0780, 0.081, -0.052, 0, 0.90, 0.64), (0.545, 0.0710, 0.079, -0.051, 0, 0.90, 0.66), (0.600, 0.0560, 0.074, -0.050, 0, 0.92, 0.68), (0.650, 0.0520, 0.071, -0.049, 0, 0.92, 0.70),
        (1.080, 0.0480, 0.056, -0.046, 0, 0.94, 0.74), (1.130, 0.0470, 0.054, -0.046, 0, 0.96, 0.84), (1.185, 0.0410, 0.046, -0.042, 0, 1, 1), (1.210, 0.0350, 0.038, -0.037, 0, 1, 1)]), skin, 5, 88)
    body = hull.point
    top, belly = hull.face(1), hull.face(-1)
    round_seams(g, hull, [X(0.148), X(0.410)], seam, bolts=22)
    round_seams(g, hull, [X(0.612), X(1.078), X(1.172)], seam, bolts=14)
    seams(g, body, [[(X(0.165), a), (X(0.400), a)] for a in (0.36, pi - 0.36, -0.52, pi + 0.52)] + [[(X(0.625), a), (X(1.065), a)] for a in (0.0, pi)], 0.0020, seam)
    fasteners(g, body, [(X(d), a) for a in (0.44, pi - 0.44, -0.44, pi + 0.44) for d in (0.185, 0.230, 0.275, 0.320, 0.365)], 0.0048, "Alloy", sides=14)
    fasteners(g, body, [(X(d), a) for a in (0.30, pi - 0.30, -0.42, pi + 0.42) for d in (0.660, 0.760, 0.940, 1.040)], 0.0040, "Alloy", sides=14)
    for d0, d1, w in ((0.185, 0.385, 0.46), (0.640, 0.800, 0.50), (0.870, 1.050, 0.50)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Alloy", (5, 3), 0.10, 0.0024, r=0.0034)
    c = Vector(top(X(0.505), 0, 0))  # the satellite aerial under its round cover
    g.tube("Aerial cover", c - UP * 0.004, c + UP * 0.0035, 0.0450, fill, 0.0430, 40)
    g.torus("Aerial ring", c + UP * 0.0022, UP, 0.0440, 0.0016, "Red", 44, 5)
    fasteners(g, top, [(X(0.505) + 0.036 * cos(i * pi / 3), 0.036 * sin(i * pi / 3)) for i in range(6)], 0.0032, lift=0.0046, sides=10)
    for f in (1, -1):
        flank = hull.flank(f)
        stencil(g, flank, "SWITCHBLADE 600", X(0.850), 0.012 * s, 0.360 * s, ink, True, 1.0, f > 0)
        # The two housings that stand on the shoulders behind the gimbal.
        a = pi / 2 - f * 0.62
        c, n = Vector(body(X(0.128), a)), Vector((0.55, sin(f * 0.62), cos(0.62))).normalized()
        g.tube("Shoulder housing", c - n * 0.018, c + n * 0.014, 0.0190, skin, 0.0165, 30)
        g.torus("Housing ring", c + n * 0.013, n, 0.0160, 0.0016, "Steel", 28, 5)
        g.ball("Housing window", c + n * 0.012, (0.0115, 0.0115, 0.0085), "MissileBlack", 20, 10)
        vents(g, flank, X(1.028), X(0.973), -0.024 * s, -0.006 * s, 6, fill, (0, f, 0))
        k.tile(g, "Data port", flank, rounded(X(0.560), X(0.532), -0.016 * s, 0.008 * s, 0.2)[:-1], dark, 0.0016, (0, f, 0), 3)

    # The gimbal: a ball between two bearings, with its cameras behind a flat face.
    neck = [(0.119, 0.0610), (0.105, 0.0600), (0.098, 0.0565), (0.094, 0.0500)]
    turned(g, "Gimbal neck", [(X(d), r * s) for d, r in reversed(neck)], dark, 64)
    turned(g, "Gimbal collar", [(X(0.1040), 0.0625 * s), (X(0.1040), 0.0655 * s), (X(0.1100), 0.0665 * s), (X(0.1120), 0.0650 * s)], "Pewter", 64, caps=False)
    r = 0.0610 * s
    with k.placed(g, Matrix.Translation(P(0.0630, 0, 0)) @ Matrix.Rotation(0.30, 4, "Y")):
        cut = 0.66
        turned(g, "Gimbal ball", [(r * cos(lerp(cut, pi, i / 22)), max(0.0005, r * sin(lerp(cut, pi, i / 22)))) for i in range(23)], skin, 64)
        face = r * cos(cut)
        turned(g, "Gimbal face", [(face - 0.002, r * sin(cut)), (face + 0.004, r * sin(cut) * 0.97), (face + 0.005, r * sin(cut) * 0.90)], dark, 56)
        for y, z, q, glass, ring in ((-0.017, 0.010, 0.0150, "LensBlue", "Pewter"), (0.0175, 0.012, 0.0115, "Gold", "Pewter"), (0.013, -0.0165, 0.0075, "Lens", None), (-0.009, -0.0215, 0.0055, "Red", None)):
            cam.eye(g, (face + 0.005, y * s, z * s), (1, 0, 0), q * s, dark, glass, 0.12, ring)
        for i in range(12):
            a = (i + 0.5) * pi / 6
            turned(g, "Face screw", [(face + 0.0046, 0.0030), (face + 0.0062, 0.0027)], "Alloy", 8, (0, r * sin(cut) * 0.93 * cos(a), r * sin(cut) * 0.93 * sin(a)))
        ball = lambda u, v, gap: ((r + gap) * cos(u), (r + gap) * sin(u) * cos(v), (r + gap) * sin(u) * sin(v))
        seams(g, ball, [[(1.05, i * pi / 24) for i in range(49)]], 0.0030, seam, 0.0010, 1)
        for f in (1, -1):
            g.tube("Tilt bearing", (0, f * r * 0.90, 0), (0, f * r * 1.045, 0), r * 0.52, fill, r * 0.50, 48)
            g.torus("Bearing ring", (0, f * r * 1.035, 0), (0, 1, 0), r * 0.44, r * 0.018, "Steel", 44, 5)
            g.tube("Bearing cap", (0, f * r * 1.04, 0), (0, f * r * 1.07, 0), r * 0.20, dark, r * 0.18, 30)
            for i in range(6):
                a = i * pi / 3
                g.tube("Bearing screw", (r * 0.33 * cos(a), f * r * 1.04, r * 0.33 * sin(a)), (r * 0.33 * cos(a), f * r * 1.056, r * 0.33 * sin(a)), r * 0.034, "Alloy", n=10)
    a = P(0.150, 0.026, -0.0815)  # the air-data tube under the chin
    g.box("Tube foot", a + Vector((0, 0, -0.004)), (0.050, 0.016, 0.016), dark, 0.003)
    g.tube("Air-data tube", a + Vector((0.010, 0, -0.012)), a + Vector((0.170, 0, -0.012)), 0.0062, "Pewter", 0.0056, 16)
    g.tube("Air-data tip", a + Vector((0.170, 0, -0.012)), a + Vector((0.235, 0, -0.012)), 0.0042, "Alloy", 0.0022, 14)

    # Two pairs of wings that swing out from pivots under the body, the front pair longer.
    for d, z, hw, chord, thick, moving in ((0.476, -0.0630, 0.750, 0.106, 0.0080, False), (1.118, -0.0585, 0.450, 0.096, 0.0074, True)):
        lead = d - 0.48 * chord
        rows = [(0.022, lead + 0.006, chord - 0.012, z, thick), (0.050, lead, chord, z, thick), (hw - 0.040, lead, chord, z, thick * 0.80), (hw - 0.010, lead + 0.002, chord - 0.004, z, thick * 0.72), (hw, lead + 0.008, chord - 0.016, z, thick * 0.35)]
        for f in (1, -1):
            w, over, under = half(g, s, nose, rows, foil, f)
            joints(g, w, foilseam, dark, [(0.120 * s, (hw - 0.045) * s, 0.72)] if moving else [], [(0.095 * s, (hw - 0.018) * s, 0.30)], [((hw - 0.016) * s, 0.02, 0.98), (0.095 * s, 0.02, 0.98)], [(0.120 * s, (hw - 0.050) * s, 0.34, 26 if hw > 0.5 else 16)], width=0.0024)
            for face, on in ((1, over), (-1, under)):
                k.tile(g, "Root clamp", on, rounded(0.040, 0.088, lead + 0.016, lead + chord - 0.020, 0.16)[:-1], dark, 0.0030, UP * face, 5)
                fasteners(g, on, [(y, lead + q * chord) for y in (0.050, 0.078) for q in (0.24, 0.42, 0.60, 0.74)], 0.0060, "Alloy", 0.0052, 14)
            if moving:
                k.linkage(g, w, 0.165 * s, 0.72, 0.070, 0.026, -1, dark)
            tip_light(g, w, (hw - 0.006) * s, 0.30, 0.8)
        for z0, z1, q, paint in ((z + 0.022, z - 0.0085, 0.0400, dark), (z - 0.0085, z - 0.0115, 0.0360, fill), (z - 0.0115, z - 0.0145, 0.0150, "Steel")):
            g.tube("Wing pivot", P(d, 0, z0), P(d, 0, z1), q * s, paint, q * s * 0.96, 48)
        for i in range(8):
            a = (i + 0.5) * pi / 4
            c = P(d + 0.0270 * cos(a), 0.0270 * sin(a), z - 0.0115)
            g.tube("Pivot bolt", c, c - UP * 0.005, 0.0072, "Alloy", n=6)
    # The fin swings up on the starboard side of the tail.
    y = -0.0560
    fin = g.wing(k.smooth_rows([(z * s, X(d), c * s, y * s, t * s) for z, d, c, t in ((-0.022, 1.076, 0.084, 0.0070), (0.010, 1.070, 0.096, 0.0074), (0.380, 1.070, 0.096, 0.0060), (0.410, 1.072, 0.092, 0.0054), (0.420, 1.080, 0.078, 0.0028))], 3), foil, 1, "Fin", None, vertical=True)
    fin.obj["flat"] = True
    for face in (1, -1):
        on = lambda z, u, gap, face=face: fin.at(z * s, u, face, gap)
        seams(g, on, [[(0.090, 0.98), (0.090, 0.70), (0.385, 0.70), (0.385, 0.98)]], 0.0040, dark, 0.0012, 0.05, "Hinge line")
        seams(g, on, [[(0.400, 0.02), (0.400, 0.98)], [(0.075, 0.30), (0.395, 0.30)]], 0.0024, foilseam)
        fasteners(g, on, [(lerp(0.095, 0.385, i / 14), 0.34) for i in range(15)], 0.0022)
        fasteners(g, on, [(z, u) for z in (0.045, 0.065) for u in (0.24, 0.42, 0.60)], 0.0058, "Alloy", 0.0030, 14)
    for y0, y1, q, paint in ((-0.0420, -0.0640, 0.0300, dark), (-0.0640, -0.0665, 0.0265, fill), (-0.0665, -0.0690, 0.0120, "Steel")):
        g.tube("Fin pivot", P(1.118, y0, 0.004), P(1.118, y1, 0.004), q * s, paint, q * s * 0.95, 40)
    for i in range(6):
        a = i * pi / 3
        c = P(1.118 + 0.0195 * cos(a), -0.0665, 0.004 + 0.0195 * sin(a))
        g.tube("Pivot bolt", c, c - Vector((0, 0.005, 0)), 0.0060, "Alloy", n=6)
    g.box("Fin stop", P(1.030, -0.0490, 0.030), (0.040, 0.024, 0.030), dark, 0.004)

    # Underneath: covers on the flat belly, launch pads, a charging port and drains.
    for d0, d1, wide in ((0.180, 0.290, 0.046), (0.300, 0.395, 0.046), (0.640, 0.800, 0.026), (0.850, 1.030, 0.026)):
        k.hatch(g, belly, X(d1), X(d0), -wide * s, wide * s, seam, "Alloy", (4, 3), 0.10, 0.0026, r=0.0036)
    for f in (1, -1):
        for d in (0.215, 0.365):
            c = Vector(belly(X(d), f * 0.058 * s, 0))
            g.box("Launch pad", c - UP * 0.002, (0.070, 0.022, 0.012), dark, 0.004)
        c = Vector(belly(X(0.915), f * 0.034 * s, 0))
        g.box("Launch pad", c - UP * 0.001, (0.060, 0.014, 0.010), dark, 0.003)
    c = Vector(belly(X(0.345), 0, 0))
    g.tube("Charging port", c + UP * 0.002, c - UP * 0.005, 0.0200, dark, 0.0190, 32)
    for i in range(5):
        q = c + Vector((0.0105 * cos(i * 0.4 * pi), 0.0105 * sin(i * 0.4 * pi), -0.005))
        g.tube("Contact", q, q - UP * 0.0012, 0.0024, "Gold", n=10)

    # The motor and a folding two-blade propeller behind the tail.
    turned(g, "Motor", [(X(d), r * s) for d, r in ((1.206, 0.0330), (1.216, 0.0335), (1.246, 0.0320), (1.250, 0.0290))], dark, 48)
    for i in range(18):
        a = i * pi / 9
        g.box("Motor rib", P(1.231, 0.0328 * cos(a), 0.0328 * sin(a)), (0.026 * s, 0.0016 * s, 0.0030 * s), "Pewter", 0, Matrix.Rotation(a, 4, "X"))
    g.torus("Motor ring", P(1.249, 0, 0), (1, 0, 0), 0.0300 * s, 0.0012 * s, "Steel", 44, 5)
    turned(g, "Propeller cone", [(X(d), max(0.0004, r * s)) for d, r in ((1.254, 0.0170), (1.276, 0.0165), (1.288, 0.0130), (1.297, 0.0070), (1.301, 0))], "SwbBlade", 36)
    k.propeller(g, P(1.266, 0, 0), 0.165 * s, 0.026 * s, 2, 1, "SwbBlade", "Pewter", "X", 0.75)
    k.quiet(g)


def wrapped(shell):
    """A moulded shell's skin as a surface of (x, turn): how far round from the middle of the top, port side first, in 400ths."""
    v = [p.co.copy() for p in shell.data.vertices]
    n = next(i for i, p in enumerate(v) if abs(p.x - v[0].x) > 1e-4)
    rings = sorted((v[i:i + n] for i in range(0, len(v), n)), key=lambda r: r[0].x)

    def walk(ring, t):
        gaps = [(ring[(i + 1) % n] - p).length for i, p in enumerate(ring)]
        far = t % 1 * sum(gaps)
        for i, q in enumerate(gaps):
            if far <= q and q:
                return ring[i].lerp(ring[(i + 1) % n], far / q)
            far -= q
        return ring[0]

    def at(x, t, gap):
        j = next((i for i in range(1, len(rings) - 1) if rings[i][0].x >= x), len(rings) - 1)
        a, b = rings[j - 1], rings[j]
        f = min(1, max(0, (x - a[0].x) / (b[0].x - a[0].x)))
        way = lambda t: walk(a, t / 400).lerp(walk(b, t / 400), f)
        out = (way(t + 1.6) - way(t - 1.6)).cross(Vector((1, 0, 0)))
        out = out if out.dot(way(t) - Vector((x, 0, way(0).z / 2 + way(200).z / 2))) > 0 else -out
        return way(t) + out.normalized() * gap
    return at


def hx2(g):
    s, nose = 2.15, 0.56
    X = lambda d: (nose - d) * s
    skin, fill, seam, dark, ink = "HxSkin", "HxPanel", "HxSeam", "HxDark", "HxInk"
    S = lambda d: 1000 * (nose - d)  # the body is built in millimetres
    with k.placed(g, Matrix.Scale(s / 1000, 4)):
        half_ring = lambda d, top, a, b, c, e: (S(d), (0, top), (a, top), b, c, (e[0], e[1]), (0, e[1]))
        # A bevelled body: a narrow flat back and belly, and a keen edge down each side.
        shell = cam.moulded(g, "Fuselage", [
            half_ring(0.945, 47, 30, (52, 13), (53, -8), (36, -42)), half_ring(0.938, 51, 32, (57, 14), (58, -8), (39, -46)), half_ring(0.860, 61, 36, (67, 16), (69, -8), (45, -54)), half_ring(0.740, 69, 38, (74, 18), (76, -8), (48, -61)), half_ring(0.500, 70, 38, (75, 18), (77, -8), (48, -62)),
            half_ring(0.220, 70, 38, (75, 18), (77, -8), (48, -62)), half_ring(0.150, 67, 38, (74, 18), (76, -8), (48, -61)), half_ring(0.090, 59, 37, (70, 17), (72, -9), (46, -56)), half_ring(0.034, 44, 34, (59, 14), (60, -12), (40, -43)), half_ring(0.010, 33, 30, (49, 12), (50, -14), (34, -31)), half_ring(0.000, 25, 25, (41, 11), (42, -12), (29, -23))], skin, skin, 6, 5, 28)
        on = wrapped(shell)
        top, under, _, flank = cam.looks(shell)
        side = lambda d, z, f=1: next(f * i for i in range(4, 200) if on(S(d), i, 0).z <= z)  # the turn at a height on one side
        round_line = lambda d: [(S(d), 4 * i) for i in range(101)]
        cam.line(g, on, [round_line(d) for d in (0.098, 0.335, 0.560, 0.722, 0.862)], seam, 0.9, 0.35)
        for f in (1, -1):
            edge = [(S(d), side(d, 5, f)) for d in (0.105, 0.20, 0.33, 0.44, 0.555)]
            cam.line(g, on, [edge], seam, 0.8, 0.35)
            for d in (0.110, 0.322, 0.348, 0.547, 0.573, 0.709, 0.735, 0.850):
                cam.screws(g, on, [(S(d), side(d, z, f)) for z in (58, 34, -26, -48)], 1.9)
            cam.screws(g, on, [(S(d), side(d, 13, f)) for d in (0.150, 0.200, 0.250, 0.300, 0.400, 0.450, 0.500)], 1.6)
            cam.text(g, "HX-2", 88, flank(f), ink, (0, f, 0), (-f * S(0.262), 45), 0.5)
            # Cooling louvres and the servos that work the tail through open rods.
            t0, t1 = sorted((side(0.800, 30, f), side(0.800, 8, f)))
            vents(g, on, S(0.836), S(0.752), t0, t1, 9, skin, (0, f, 0), 0.4, 4)
            seams(g, on, [rounded(S(0.840), S(0.746), t0 - 4, t1 + 4, 0.15)], 0.9, seam, 0.35, 4)
            box = sorted((side(0.900, 24, f), side(0.900, -26, f)))
            k.tile(g, "Servo bay", on, rounded(S(0.926), S(0.880), *box, 0.12)[:-1], dark, 0.5, (0, f, 0), 6, 4)
            for z in (13, -15):
                c = Vector(on(S(0.900), side(0.900, z, f), 0))
                g.box("Servo", c + Vector((0, f * 1.5, 0)), (20, 9, 15), "MissileBlack", 1)
                g.tube("Servo wheel", c + Vector((0, f * 5, 0)), c + Vector((0, f * 9, 0)), 6.4, "HxHorn", n=22)
                g.tube("Servo screw", c + Vector((0, f * 9, 0)), c + Vector((0, f * 10.2, 0)), 2.2, "Bolt", n=12)
            # Slots beside the wing roots, where the panels lock.
            for z in (40, -36):
                for d in (0.566, 0.716):
                    t = side(d, z, f)
                    k.tile(g, "Root slot", on, rounded(S(d) - 5, S(d) + 5, t - 6, t + 6, 0.2)[:-1], dark, 0.5, (0, f, 0), 3, 8)
        # The nose: two cameras in front, two more looking down past the chin, one to starboard, and the air-data tube.
        for f in (1, -1):
            cam.eye(g, cam.seat(shell, (S(0) - 6, f * 22, 9), (1, 0, 0.10)), (1, f * 0.03, 0.10), 8.0, dark, "LensBlue", 0.10, "Pewter")
            cam.eye(g, cam.seat(shell, (S(0.030), f * 22, -20), (0.62, 0, -1)), (0.62, 0, -1), 5.0, dark, "Lens", 0.15)
            cam.screws(g, top, [(-f * 28, S(d)) for d in (0.030, 0.062, 0.090)], 1.8)
        cam.line(g, on, [[(S(0.024), 4 * i) for i in range(101)]], seam, 0.8, 0.35)
        t0, t1 = side(0.066, 2, -1), side(0.066, -30, -1)
        k.tile(g, "Side window frame", on, [(S(0.046), (t0 + t1) / 2), (S(0.053), t1), (S(0.079), t1), (S(0.086), (t0 + t1) / 2), (S(0.079), t0), (S(0.053), t0)], dark, 0.6, (0, -1, 0), 4, 8)
        way = (0.10, -1, -0.45)
        cam.eye(g, cam.seat(shell, (S(0.066), 0, -4), way), way, 9.0, dark, "LensBlue", 0.10)
        c = Vector(cam.seat(shell, (S(0.080), 40, 0), (0, 0.45, -1)))
        g.box("Tube bracket", c + Vector((0, 4, -7)), (24, 11, 20), dark, 2)
        g.tube("Air-data tube", c + Vector((-8, 6, -14)), c + Vector((44, 6, -14)), 5.0, "MissileBlack", 4.6, 22)
        g.tube("Air-data tip", c + Vector((44, 6, -14)), c + Vector((62, 6, -14)), 2.6, "Alloy", 1.6, 14)
        g.torus("Tube ring", c + Vector((40, 6, -14)), (1, 0, 0), 4.8, 0.7, "Steel", 24, 5)
        # Along the back: covers, the satellite aerial and a pair of stubs.
        for d0, d1 in ((0.130, 0.315), (0.355, 0.540), (0.742, 0.850)):
            cam.line(g, top, [rounded(-29, 29, S(d1), S(d0), 0.12)], seam, 0.9, 0.35)
            cam.screws(g, top, [(y, lerp(S(d1) + 7, S(d0) - 7, i / 3)) for y in (-24, 24) for i in range(4)], 1.8)
        c = Vector(top(0, S(0.640), 0))
        k.stack(g, "Navigation aerial", [(S(0.640) + x, y) for x, y in ((24, 15), (15, 24), (-15, 24), (-24, 15), (-24, -15), (-15, -24), (15, -24), (24, -15))], [(c.z - 2, 1), (c.z + 5, 1), (c.z + 7, 0.90)], fill)
        for y in (18, -18):
            c = Vector(top(y, S(0.795), 0))
            g.tube("Aerial foot", c - Vector((0, 0, 1)), c + Vector((0, 0, 4)), 6.0, dark, 5.0, 22)
            g.tube("Aerial stub", c + Vector((0, 0, 4)), c + Vector((-4, 0, 38)), 2.6, "MissileBlack", 2.2, 14)
        # Underneath: a bolted keel plate, a camera window and drains.
        low = lambda d: under(0, S(d), 0)[2]
        g.box("Keel plate", (S(0.350), 0, low(0.350) - 1.0), (390, 70, 5), fill, 2.0)
        cam.screws(g, lambda y, x, gap: (x, y, low(0.350) - 3.5 - gap), [(y, S(d)) for y in (29, -29) for d in (0.170, 0.230, 0.290, 0.350, 0.410, 0.470, 0.530)], 2.2)
        cam.line(g, lambda y, x, gap: (x, y, low(0.350) - 3.5 - gap), [rounded(-24, 24, S(0.440), S(0.250), 0.12)], seam, 0.9, 0.2)
        cam.eye(g, (S(0.128), 0, low(0.128)), (0, 0, -1), 10.0, dark, "LensBlue", 0.10)
        cam.line(g, under, [rounded(-26, 26, S(0.850), S(0.740), 0.12)], seam, 0.9, 0.35)
        cam.screws(g, under, [(y, S(d)) for y in (21, -21) for d in (0.750, 0.795, 0.840)], 2.0)
        for d in (0.590, 0.700):
            c = Vector(under(0, S(d), 0))
            g.tube("Drain", c, c - Vector((0, 0, 0.5)), 2.6, "MissileBlack", n=14)
        g.box("Tail plate", (S(0.947), 0, 3), (5, 60, 56), dark, 2)
        cam.screws(g, lambda y, z, gap: (S(0.9495) - gap, y, z), [(f * 23, z) for f in (1, -1) for z in (-18, 3, 24)], 2.2)
        g.tube("Charging port", (S(0.948), 0, 3), (S(0.954), 0, 3), 9.0, "Pewter", 8.4, 28)

    # Four straight wings in a flat X, and four small fins that each carry a motor.
    fore = [(0.062, 0.588, 0.112, 0, 0.0109), (0.090, 0.584, 0.118, 0, 0.0093), (0.300, 0.586, 0.114, 0, 0.0081), (0.600, 0.590, 0.108, 0, 0.0065), (0.640, 0.593, 0.104, 0, 0.0061), (0.668, 0.601, 0.094, 0, 0.0053), (0.686, 0.616, 0.076, 0, 0.0041), (0.694, 0.634, 0.054, 0, 0.0022)]
    rear = [(0.045, 0.882, 0.130, 0, 0.0099), (0.100, 0.905, 0.124, 0, 0.0086), (0.215, 0.950, 0.126, 0, 0.0073), (0.258, 0.972, 0.118, 0, 0.0059), (0.272, 0.990, 0.094, 0, 0.0033)]
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    for i, (f, up) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        with k.placed(g, Matrix.Rotation(f * up * 33 * pi / 180, 4, "X")):
            w, over, below = half(g, s, nose, fore, skin, f)
            joints(g, w, seam, dark, [], [m(0.118, 0.640, 0.26), m(0.118, 0.600, 0.70)], [(0.112 * s, 0.02, 0.98), (0.600 * s, 0.03, 0.97)], [m(0.125, 0.595, 0.29, 24)], width=0.0024)
            for side_up, on in ((1, over), (-1, below)):
                k.tile(g, "Root clamp", on, rounded(0.082, 0.104, 0.602, 0.684, 0.2)[:-1], dark, 0.0028, UP * side_up, 4)
                fasteners(g, on, [(0.093, d) for d in (0.612, 0.630, 0.648, 0.666, 0.677)], 0.0056, "Bolt", 0.0046, 14)
            tip_light(g, w, 0.676 * s, 0.30, 0.8)
        turn = f * up * 31 * pi / 180
        with k.placed(g, Matrix.Rotation(turn, 4, "X")):
            w, over, below = half(g, s, nose, rear, skin, f)
            joints(g, w, seam, dark, [m(0.080, 0.250, 0.66)], [], [(0.255 * s, 0.04, 0.96)], [m(0.085, 0.245, 0.60, 12)], width=0.0024)
            y = f * 0.215 * s
            cam.limb(g, "Motor arm", [(X(0.905), f * 0.045 * s, 0, 0.0115 * s, 0.0105 * s), (X(0.925), f * 0.110 * s, 0, 0.0095 * s, 0.0085 * s), (X(0.948), f * 0.185 * s, 0, 0.0100 * s, 0.0090 * s), (X(0.955), y, 0, 0.0120 * s, 0.0110 * s)], skin, e=0.8)
            at = lambda name, rows, paint, n=44, caps=True: turned(g, name, [(X(d), max(0.0004, r * s)) for d, r in rows], paint, n, (0, y, 0), caps)
            # The pod: a spinner, the blades, an open cowl with the motor inside, and a tail that fairs into the fin.
            at("Spinner", ((0.876, 0), (0.879, 0.0050), (0.886, 0.0105), (0.896, 0.0160), (0.906, 0.0190), (0.910, 0.0194)), skin)
            at("Spinner joint", ((0.910, 0.0180), (0.918, 0.0180)), dark)
            at("Cowl front", ((0.918, 0.0196), (0.921, 0.0206), (0.931, 0.0212), (0.934, 0.0212), (0.934, 0.0180)), skin, caps=False)
            at("Motor", ((0.930, 0.0165), (0.962, 0.0168), (0.964, 0.0150)), "MissileBlack")
            for j in range(9):
                g.torus("Motor winding", (X(0.9345 + 0.0022 * j), y, 0), (1, 0, 0), 0.0166 * s, 0.0007 * s, "Pewter", 34, 4)
            at("Motor ring", ((0.955, 0.0178), (0.956, 0.0188), (0.961, 0.0188), (0.962, 0.0178)), "HxRing", caps=False)
            for a in (0.25 * pi, 0.75 * pi, 1.25 * pi, 1.75 * pi):
                g.tube("Cowl strut", (X(0.932), y + 0.0195 * s * cos(a), 0.0195 * s * sin(a)), (X(0.970), y + 0.0180 * s * cos(a), 0.0180 * s * sin(a)), 0.0036 * s, skin, n=14)
            at("Cowl rear", ((0.966, 0.0165), (0.968, 0.0198), (0.978, 0.0190), (0.995, 0.0150), (1.015, 0.0085), (1.030, 0.0004)), skin)
            c = Vector((over if up > 0 else below)(0.120, 0.995, 0))
            g.box("Fin horn", c + Vector((0, 0, up * 0.010)), (0.020, 0.005, 0.024), dark, 0.002)
            horn = Matrix.Rotation(turn, 4, "X") @ (c + Vector((0, 0, up * 0.018)))
        servo = Vector((X(0.900), f * 0.0660 * s, up * 0.014 * s))
        g.tube("Control rod", servo, horn, 0.0036, "MissileBlack", n=10)
        for q in (servo, horn):
            g.ball("Rod end", q, (0.0066, 0.0066, 0.0066), "Steel", 14, 8)
        k.propeller(g, (X(0.914), y * cos(turn), y * sin(turn)), 0.092 * s, 0.0185 * s, 2, 1 if i % 2 else -1, "HxBlade", "HxPanel", "X", 0.5 + 0.7 * i, front=1, bolts=0)
    k.quiet(g)


def warmate(g):
    s, nose = 2.0, 0.53
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, fill, seam, dark, brass = "WmtSkin", "WmtPanel", "WmtSeam", "WmtDark", "WmtBrass"
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.0080, 0.0200, 0.0200, -0.0200, 0, 1, 1), (0.0130, 0.0265, 0.0265, -0.0265, 0, 1, 1), (0.0280, 0.0380, 0.0380, -0.0380, 0, 1, 1), (0.0550, 0.0490, 0.0490, -0.0490, 0, 1, 1), (0.0900, 0.0555, 0.0555, -0.0555, 0, 1, 1), (0.1400, 0.0590, 0.0590, -0.0590, 0, 1, 1), (0.2000, 0.0600, 0.0600, -0.0600, 0, 1, 1),
        (0.3400, 0.0600, 0.0610, -0.0600, 0, 1, 1), (0.5000, 0.0590, 0.0610, -0.0585, 0, 1, 1), (0.6000, 0.0560, 0.0590, -0.0550, 0, 0.98, 1), (0.7200, 0.0510, 0.0540, -0.0490, 0, 0.97, 1), (0.8500, 0.0450, 0.0490, -0.0420, 0, 0.96, 1), (0.9700, 0.0400, 0.0440, -0.0360, 0, 0.98, 1), (1.0180, 0.0370, 0.0400, -0.0330, 0, 1, 1), (1.0320, 0.0330, 0.0350, -0.0300, 0, 1, 1)]), skin, 5, 88)
    body, top, belly = hull.point, hull.face(1), hull.face(-1)
    round_seams(g, hull, [X(0.088)], seam, bolts=0)
    round_seams(g, hull, [X(0.545), X(0.940)], seam, bolts=20)
    # The nose camera, and the brass clamp that holds the nose on.
    cam.eye(g, (X(0.0085), 0, 0), (1, 0, 0), 0.0168 * s, dark, "LensBlue", 0.14, "Pewter")
    for i in range(6):
        a = (i + 0.5) * pi / 3
        turned(g, "Lens screw", [(X(0.0082), 0.0024), (X(0.0070), 0.0021)], "Bolt", 8, (0, 0.0190 * s * cos(a), 0.0190 * s * sin(a)))
    turned(g, "Nose clamp", [(X(0.1760), 0.0596 * s), (X(0.1765), 0.0614 * s), (X(0.1985), 0.0616 * s), (X(0.1990), 0.0598 * s)], brass, 88, caps=False)
    for d in (0.1735, 0.2015):
        turned(g, "Clamp seal", [(X(d - 0.0015), 0.0597 * s), (X(d - 0.0010), 0.0606 * s), (X(d + 0.0010), 0.0606 * s), (X(d + 0.0015), 0.0598 * s)], dark, 88, caps=False)
    fasteners(g, body, [(X(0.1875), (i + 0.5) * pi / 9) for i in range(18)], 0.0040, "Steel", 0.0036, 14)
    for a in (pi / 2, DOWN):
        k.knob(g, body, X(0.2140), a, 0.0130, 0.012, dark, "Steel")
    c = Vector(body(X(0.1875), DOWN))
    g.box("Clamp screw block", c - UP * 0.006, (0.036, 0.040, 0.016), brass, 0.004)
    g.tube("Clamp screw", c + Vector((0, -0.028, -0.008)), c + Vector((0, 0.028, -0.008)), 0.0046, "Steel", n=12)

    # Two lids on the back: the front one with its latches, the rear one with cooling slots.
    across = lambda d, w: [(X(d), pi / 2 + w * i / 12) for i in range(-12, 13)]
    lid = lambda d0, d1, w, cut: [*across(d0, w)[::-1], (X(d1 - cut), pi / 2 - w), *across(d1, w * 0.70), (X(d1 - cut), pi / 2 + w), (X(d0), pi / 2 + w)]
    seams(g, body, [lid(0.2280, 0.3420, 0.98, 0.010), lid(0.5640, 0.7060, 0.86, 0.034)], 0.0052, dark, 0.0026)
    fasteners(g, body, [(X(d), pi / 2 + f * 0.88) for f in (1, -1) for d in (0.236, 0.265, 0.300, 0.328)] + [(X(d), pi / 2 + f * 0.76) for f in (1, -1) for d in (0.573, 0.605, 0.640, 0.666)], 0.0042, "Steel", sides=14)
    vents(g, top, X(0.632), X(0.578), -0.022 * s, 0.022 * s, 6, fill, UP)
    seams(g, top, [rounded(X(0.640), X(0.570), -0.028 * s, 0.028 * s, 0.10)], 0.0026, seam)
    k.knob(g, top, X(0.668), 0.0, 0.0150, 0.010, dark, "Steel")
    k.dome(g, Vector(top(X(0.745), 0, 0.002)), 0.026, dark)
    c = Vector(body(X(0.330), pi / 2 - 0.80))
    n = Vector((0, sin(0.80), cos(0.80)))
    g.box("Safety plug", c + n * 0.006, (0.034, 0.024, 0.018), dark, 0.004, Matrix.Rotation(-0.80, 4, "X"))
    g.tube("Plug cap", c + n * 0.014, c + n * 0.023, 0.0085, "MissileBlack", 0.0075, 22)
    k.tile(g, "Serial plate", hull.flank(-1), rounded(X(0.342), X(0.306), 0.018 * s, 0.027 * s, 0.1)[:-1], "Ice", 0.0014, (0, -1, 0), 3)

    # High wings with a straight rear edge and a front edge that curves away at the tips.
    rows = [(0.036, 0.330, 0.186, 0.034, 0.0150), (0.062, 0.336, 0.179, 0.034, 0.0140), (0.300, 0.351, 0.161, 0.034, 0.0115), (0.500, 0.364, 0.145, 0.034, 0.0095), (0.640, 0.379, 0.127, 0.034, 0.0078), (0.715, 0.398, 0.105, 0.034, 0.0064), (0.765, 0.424, 0.077, 0.034, 0.0049), (0.790, 0.448, 0.051, 0.034, 0.0034), (0.800, 0.468, 0.028, 0.034, 0.0017)]
    m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
    for f in (1, -1):
        w, over, under = half(g, s, nose, rows, skin, f)
        joints(g, w, seam, dark, [m(0.095, 0.392, 0.74), m(0.398, 0.725, 0.74)], [m(0.085, 0.700, 0.24)], [(0.085 * s, 0.03, 0.97)], [m(0.100, 0.690, 0.28, 30)], width=0.0022)
        for y in (0.215, 0.500):
            k.linkage(g, w, y * s, 0.74, 0.080, 0.026, 1, dark)
            c = Vector(under(y, 0.455, 0))
            g.box("Servo cover", c - UP * 0.0010, (0.074, 0.044, 0.006), fill, 0.002)
            fasteners(g, under, [(y + a, 0.455 + b) for a in (-0.0085, 0.0085) for b in (-0.0145, 0.0145)], 0.0030, lift=0.0046)
        for on, up in ((over, 1), (under, -1)):
            fasteners(g, on, [(0.074, d) for d in (0.365, 0.400, 0.435, 0.470)], 0.0048, "Steel", sides=14)
        c = Vector(over(0.074, 0.350, 0))
        g.tube("Wing lock", c - UP * 0.002, c + UP * 0.007, 0.0110, dark, 0.0095, 24)
        tip_light(g, w, 0.770 * s, 0.45, 0.8)
        # The butterfly tail.
        with k.placed(g, Matrix.Translation((0, 0, 0.012 * s)) @ Matrix.Rotation(f * 40 * pi / 180, 4, "X")):
            t, high, below = half(g, s, nose, [(0.026, 0.802, 0.190, 0, 0.0122), (0.060, 0.812, 0.181, 0, 0.0108), (0.180, 0.850, 0.150, 0, 0.0086), (0.300, 0.888, 0.118, 0, 0.0066), (0.340, 0.905, 0.099, 0, 0.0056), (0.362, 0.924, 0.074, 0, 0.0040), (0.372, 0.944, 0.046, 0, 0.0020)], skin, f)
            joints(g, t, seam, dark, [m(0.078, 0.335, 0.70)], [m(0.070, 0.330, 0.24)], [(0.066 * s, 0.03, 0.97)], [m(0.080, 0.325, 0.28, 14)], width=0.0022)
            k.linkage(g, t, 0.112 * s, 0.70, 0.072, 0.024, -1, dark)
    a = Vector(w.at(0.610 * s, 0.0, 1, 0))
    a.y = -a.y  # the air-data tube stands on the port wing
    g.tube("Air-data tube", a - Vector((0.010, 0, 0)), a + Vector((0.050, 0, 0)), 0.0068, "Ice", 0.0062, 16)
    g.tube("Air-data tip", a + Vector((0.050, 0, 0)), a + Vector((0.082, 0, 0)), 0.0056, brass, 0.0046, 16)

    for f in (1, -1):
        flank = hull.flank(f)
        k.tile(g, "Status window", flank, rounded(X(0.536), X(0.508), -0.0225 * s, -0.0105 * s, 0.25)[:-1], "MissileBlack", 0.0018, (0, f, 0), 3)
        fasteners(g, flank, [(X(d), -0.0165 * s) for d in (0.516, 0.522, 0.528)], 0.0034, "Red", 0.0030, 12)
        k.tile(g, "Launch latch", flank, rounded(X(0.900), X(0.872), -0.0200 * s, -0.0060 * s, 0.2)[:-1], dark, 0.0016, (0, f, 0), 3)
        c = Vector(flank(X(0.886), -0.0130 * s, 0))
        g.box("Latch bar", c + Vector((0, f * 0.002, 0)), (0.030, 0.006, 0.008), "Steel", 0.002)

    # Underneath: the belly camera, covers, the launcher's saddle blocks and drains.
    c = Vector(belly(X(0.268), 0, 0))
    g.ball("Camera fairing", c + UP * 0.012, (0.062, 0.044, 0.030), skin, 40, 20)["flat"] = True
    cam.eye(g, c + Vector((0.051, 0, -0.010)), (0.62, 0, -1), 0.0190, dark, "LensBlue", 0.15, "Pewter")
    for d0, d1, w in ((0.325, 0.500, 0.60), (0.580, 0.720, 0.56), (0.750, 0.930, 0.52)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Steel", (5, 3), 0.10, 0.0026, r=0.0032)
    for d in (0.412, 0.650):
        for f in (1, -1):
            c = Vector(body(X(d), DOWN + f * 0.46))
            g.box("Saddle block", c - UP * 0.003, (0.074, 0.022, 0.018), dark, 0.004)
            for dx in (0.022, -0.022):
                g.tube("Block screw", c + Vector((dx, 0, -0.012)), c + Vector((dx, 0, -0.0132)), 0.0046, "Bolt", n=12)
    c = Vector(belly(X(0.836), 0, 0))
    g.tube("Charging port", c + UP * 0.002, c - UP * 0.004, 0.0170, dark, 0.0160, 30)
    for i in range(4):
        q = c + Vector((0.0085 * cos(i * pi / 2), 0.0085 * sin(i * pi / 2), -0.004))
        g.tube("Contact", q, q - UP * 0.0012, 0.0024, "Gold", n=10)

    # The motor behind its ring, and a broad two-blade propeller.
    z = 0.0025 * s
    turned(g, "Tail ring", [(X(1.0315), 0.0325 * s), (X(1.0330), 0.0335 * s), (X(1.0390), 0.0330 * s), (X(1.0400), 0.0300 * s)], dark, 56, (0, 0, z))
    turned(g, "Motor", [(X(1.0390), 0.0240 * s), (X(1.0540), 0.0240 * s), (X(1.0560), 0.0210 * s)], "MissileBlack", 44, (0, 0, z))
    for i in range(14):
        a = i * pi / 7
        g.box("Motor rib", (X(1.0470), 0.0240 * s * cos(a), z + 0.0240 * s * sin(a)), (0.012 * s, 0.0016 * s, 0.0030 * s), "Pewter", 0, Matrix.Rotation(a, 4, "X"))
    k.propeller(g, (X(1.0660), 0, z), 0.178 * s, 0.029 * s, 2, 1, "WmtBlade", "Ice", "X", 1.0)
    k.quiet(g)


def hornet(g):
    """Its maker publishes no dimensions, so these come from press reports of its span and length and from photographs."""
    s, nose = 1.6, 0.72
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    foam, seam, plastic, flap, tail, tape = "HrnFoam", "HrnSeam", "HrnPlastic", "HrnFlap", "HrnTail", "HrnTape"
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.0040, 0.0125, 0.0050, -0.0200, -0.0075, 1, 1), (0.0120, 0.0195, 0.0130, -0.0280, -0.0070, 1, 1), (0.0280, 0.0275, 0.0225, -0.0355, -0.0060, 1, 1), (0.0500, 0.0350, 0.0310, -0.0415, -0.0040, 1, 1), (0.0780, 0.0425, 0.0400, -0.0470, -0.0020, 1, 1), (0.1500, 0.0570, 0.0560, -0.0590, 0, 1, 1),
        (0.2500, 0.0690, 0.0680, -0.0700, 0, 0.98, 1), (0.3800, 0.0780, 0.0770, -0.0790, 0, 0.97, 0.98), (0.5400, 0.0815, 0.0820, -0.0830, 0, 0.96, 0.97), (0.7000, 0.0810, 0.0830, -0.0820, 0, 0.96, 0.97), (0.8500, 0.0770, 0.0810, -0.0750, 0, 0.97, 0.98), (0.9500, 0.0710, 0.0755, -0.0650, 0, 0.98, 1),
        (1.0500, 0.0610, 0.0655, -0.0530, 0, 1, 1), (1.1500, 0.0490, 0.0530, -0.0420, 0, 1, 1), (1.2500, 0.0370, 0.0405, -0.0340, 0, 1, 1), (1.3300, 0.0295, 0.0310, -0.0285, 0, 1, 1), (1.3580, 0.0270, 0.0275, -0.0265, 0, 1, 1)]), foam, 5, 80)
    body, top = hull.point, hull.face(1)
    k.second_paint(g, hull.obj, plastic, lambda c: c.x > X(0.078))
    round_seams(g, hull, [X(0.078)], "MissileBlack", bolts=0)
    round_seams(g, hull, [X(1.165)], seam, bolts=0)
    # The nose cap: a camera at the tip, a cooling slot on each side, and the brass air-data tube on its hump.
    cam.eye(g, (X(0.0050), 0, -0.0075 * s), (1, 0, -0.06), 0.0105 * s, plastic, "LensBlue", 0.10)
    g.ball("Tube hump", P(0.040, 0, 0.0255), (0.030 * s, 0.0105 * s, 0.0110 * s), plastic, 36, 18)["flat"] = True
    g.tube("Air-data tube", P(0.030, 0, 0.0310), P(-0.030, 0, 0.0350), 0.0024 * s, "HrnBrass", 0.0021 * s, 14)
    g.tube("Air-data tip", P(-0.030, 0, 0.0350), P(-0.038, 0, 0.0355), 0.0013 * s, "Alloy", n=10)
    for f in (1, -1):
        flank = hull.flank(f)
        k.tile(g, "Cooling slot", flank, rounded(X(0.066), X(0.030), 0.0015 * s, 0.0065 * s, 0.4)[:-1], "MissileBlack", 0.0014, (0, f, 0), 3)
        # Bolts through the foam, and the tape that wraps the belly.
        for d, z in ((0.700, -0.020), (0.930, -0.010), (0.985, -0.010)):
            k.knob(g, flank, X(d), z * s, 0.0068 * s, 0.0040 * s, "Alloy", "Steel")
    # One long lid reaches from the nose cap to the wing.
    edge = [(0.098 + 0.040 * (i / 12) ** 4, 0.85 * i / 12) for i in range(13)] + [(0.200, 0.90), (0.420, 0.98), (0.690, 1.02)]
    seams(g, body, [[(X(d), pi / 2 + f * a) for d, a in edge] for f in (1, -1)], 0.0036, "MissileBlack", 0.0012)
    wrap = [(X(d), a) for d, a in ((0.385, pi + 0.16), (0.300, pi + 0.16), (0.300, 2 * pi - 0.16), (0.385, 2 * pi - 0.16))]
    k.tile(g, "Tape wrap", body, wrap, tape, 0.0012, LOW, 6, 0.05)
    seams(g, body, [[(X(0.304 + 0.0077 * i), pi + 0.16), (X(0.304 + 0.0077 * i), 2 * pi - 0.16)] for i in range(11)], 0.0016, tail, 0.0030)
    k.tile(g, "Tape", body, [(X(d), a) for d, a in ((0.268, DOWN + 0.62), (0.232, DOWN + 0.62), (0.232, DOWN + 0.80), (0.268, DOWN + 0.80))], "Ice", 0.0014, LOW, 4)
    k.tile(g, "Marker tape", body, [(X(d), a) for d, a in ((0.610, DOWN + 0.62), (0.505, DOWN + 0.62), (0.505, DOWN + 0.86), (0.610, DOWN + 0.86))], "HrnPink", 0.0014, LOW, 4)
    c = Vector(top(X(0.170), 0, 0))  # a white filler plug with a cross grip
    g.tube("Plug", c - UP * 0.002, c + UP * 0.007, 0.0125, "Ice", 0.0105, 24)
    for a in (0.5, 0.5 + pi / 2):
        g.box("Plug grip", c + UP * 0.012, (0.026, 0.0058, 0.012), "Ice", 0.002, Matrix.Rotation(a, 4, "Z"))
    # The satellite aerial in its wedge-shaped housing behind the wing.
    tilt = Matrix.Rotation(-0.115, 4, "Y")
    g.box("Aerial housing", P(1.075, 0, 0.0665), (0.082 * s, 0.050 * s, 0.018 * s), plastic, 0.005, tilt)
    g.box("Aerial patch", P(1.075, 0, 0.0760), (0.040 * s, 0.036 * s, 0.004 * s), "Ice", 0.003, tilt)
    g.box("Aerial shoe", P(1.030, 0, 0.0690), (0.026 * s, 0.060 * s, 0.010 * s), plastic, 0.004, tilt)
    g.line("Aerial lead", k.curve([P(1.112, 0.012, 0.0610), P(1.135, 0.018, 0.0555), P(1.160, 0.016, 0.0500)], 4), 0.0028, "MissileBlack", 8)

    # Shoulder wings with a straight rear edge; hinge tapes hold the ailerons.
    rows = [(0.045, 0.690, 0.262, 0.046, 0.0260), (0.100, 0.692, 0.257, 0.047, 0.0245), (0.300, 0.695, 0.251, 0.049, 0.0220), (0.500, 0.702, 0.240, 0.051, 0.0195), (0.680, 0.722, 0.216, 0.053, 0.0170), (0.840, 0.757, 0.176, 0.055, 0.0138), (0.960, 0.797, 0.131, 0.056, 0.0104), (1.050, 0.833, 0.090, 0.057, 0.0072), (1.088, 0.853, 0.068, 0.057, 0.0052), (1.100, 0.866, 0.052, 0.057, 0.0024)]
    back = lambda y: 0.9435 - 0.0195 * (y - 0.3)
    for f in (1, -1):
        w, over, under = half(g, s, nose, rows, foam, f)
        for on, up in ((over, 1), (under, -1)):
            k.tile(g, "Aileron", on, [(0.520, 0.888), (0.915, 0.888), (0.915, back(0.915)), (0.520, back(0.520))], flap, 0.0012, UP * up, 5)
            seams(g, on, [[(0.520, back(0.520)), (0.520, 0.888), (0.915, 0.888), (0.915, back(0.915))]], 0.0040, "MissileBlack", 0.0020, 0.05)
            seams(g, on, [[(0.105, 0.700), (0.105, 0.946)]], 0.0026, seam)
            for y in (0.555, 0.675, 0.795) if up > 0 else (0.600, 0.830):
                k.tile(g, "Hinge tape", on, [(y, 0.870), (y + 0.080, 0.870), (y + 0.080, 0.912), (y, 0.912)], tape, 0.0028, UP * up, 3)
        # The spar's line under the skin, a bolted servo tray and the aileron's rod.
        seams(g, under, [[(0.110, 0.762), (0.700, 0.775)]], 0.0100, seam, 0.0011, 0.05)
        k.tile(g, "Servo tray", under, rounded(0.440, 0.500, 0.800, 0.860, 0.15)[:-1], plastic, 0.0016, LOW, 4)
        fasteners(g, under, [(y, d) for y in (0.446, 0.494) for d in (0.806, 0.854)], 0.0030, lift=0.0026)
        k.linkage(g, w, 0.535 * s, (0.888 - 0.704) / 0.238, 0.095, 0.026, -1, "MissileBlack")
        tip_light(g, w, 1.070 * s, 0.35, 0.7)
        # The tailplane, with the elevator along its whole rear edge.
        t, high, low = half(g, s, nose, [(0.018, 1.205, 0.152, -0.004, 0.0130), (0.050, 1.212, 0.146, -0.004, 0.0120), (0.235, 1.246, 0.112, -0.004, 0.0090), (0.256, 1.251, 0.106, -0.004, 0.0066), (0.262, 1.257, 0.097, -0.004, 0.0030)], tail, f)
        for on, up in ((high, 1), (low, -1)):
            k.tile(g, "Elevator", on, [(0.036, 1.312), (0.259, 1.312), (0.259, 1.3535), (0.036, 1.3560)], flap, 0.0012, UP * up, 5)
            seams(g, on, [[(0.036, 1.356), (0.036, 1.312), (0.259, 1.312)]], 0.0040, "MissileBlack", 0.0020, 0.05)
        k.tile(g, "Label", high, [(0.150, 1.324), (0.190, 1.324), (0.190, 1.336), (0.150, 1.336)], "Ice", 0.0022, UP, 3)
        k.linkage(g, t, 0.056 * s, 0.725, 0.080, 0.022, -1, "MissileBlack")
    fin = g.wing(k.smooth_rows([(z * s, X(d), c * s, 0, q * s) for z, d, c, q in ((0.018, 1.160, 0.166, 0.0110), (0.040, 1.166, 0.160, 0.0108), (0.225, 1.231, 0.095, 0.0082), (0.234, 1.235, 0.091, 0.0060), (0.238, 1.240, 0.084, 0.0030))], 3), tail, 1, "Fin", None, vertical=True)
    fin.obj["flat"] = True
    for face in (1, -1):
        def on(z, d, gap, face=face):
            front, chord = sample(fin.rows, z * s)[:2]
            return fin.at(z * s, (front - X(d)) / chord, face, gap)
        way = Vector(on(0.12, 1.28, 0.01)) - Vector(on(0.12, 1.28, 0))
        k.tile(g, "Rudder", on, [(0.046, 1.281), (0.234, 1.281), (0.234, 1.3235), (0.046, 1.3235)], flap, 0.0012, way, 5)
        seams(g, on, [[(0.046, 1.3235), (0.046, 1.281), (0.236, 1.281)]], 0.0040, "MissileBlack", 0.0020, 0.05)
        for z in (0.075, 0.135, 0.195):
            k.tile(g, "Hinge tape", on, [(z, 1.273), (z + 0.016, 1.273), (z + 0.016, 1.289), (z, 1.289)], tape, 0.0026, way, 2)
    a = P(1.232, 0.0185, 0.0520)  # the rudder's servo beside the fin
    g.box("Servo", a, (0.024 * s, 0.013 * s, 0.022 * s), "MissileBlack", 0.003)
    g.tube("Servo shaft", a + Vector((-0.010, 0, 0.016)), a + Vector((-0.010, 0, 0.026)), 0.0050, "Ice", n=14)
    g.box("Servo arm", a + Vector((-0.010, 0.008, 0.026)), (0.007, 0.028, 0.003), "Ice", 0.001)
    g.tube("Rudder rod", a + Vector((-0.010, 0.020, 0.028)), P(1.292, 0.0190, 0.0690), 0.0022, "Alloy", n=8)
    g.box("Rudder horn", P(1.293, 0.0110, 0.0690), (0.008, 0.028, 0.004), "Ice", 0.001)

    # Underneath: the look-down camera, a battery door, cooling slots and the seam where the two foam halves meet.
    cam.eye(g, body(X(0.165), DOWN), (0, 0, -1), 0.0085 * s, plastic, "Lens", 0.12)
    hatch(g, body, X(0.690), X(0.430), DOWN - 0.46, DOWN + 0.46, seam, "Alloy", (5, 2), 0.10, 0.0030, r=0.0036)
    vents(g, body, X(0.860), X(0.780), DOWN - 0.34, DOWN + 0.34, 6, foam, LOW, 0.0014, 0.04)
    seams(g, body, [[(X(0.090), DOWN), (X(0.150), DOWN)], [(X(0.180), DOWN), (X(0.298), DOWN)], [(X(0.880), DOWN), (X(1.340), DOWN)]], 0.0024, seam)
    c = Vector(body(X(0.985), DOWN))
    g.tube("Charging port", c + UP * 0.002, c - UP * 0.004, 0.0160, "MissileBlack", 0.0150, 28)
    for i in range(4):
        q = c + Vector((0.0080 * cos(i * pi / 2), 0.0080 * sin(i * pi / 2), -0.004))
        g.tube("Contact", q, q - UP * 0.0012, 0.0024, "Gold", n=10)

    # An open motor, its copper windings in view, and a broad two-blade propeller.
    at = lambda name, rows, paint, n=48: turned(g, name, [(X(d), max(0.0004, r * s)) for d, r in rows], paint, n)
    at("Motor mount", ((1.3560, 0.0262), (1.3580, 0.0275), (1.3650, 0.0275), (1.3670, 0.0250)), plastic)
    at("Motor core", ((1.3660, 0.0175), (1.3840, 0.0175)), "MissileBlack")
    for i in range(12):
        a = i * pi / 6
        g.box("Motor winding", P(1.3745, 0.0190 * cos(a), 0.0190 * sin(a)), (0.0135 * s, 0.0070 * s, 0.0056 * s), "CopperPipe", 0.003, Matrix.Rotation(a, 4, "X"))
    at("Motor bell", ((1.3830, 0.0215), (1.3835, 0.0245), (1.4020, 0.0245), (1.4060, 0.0205), (1.4075, 0.0120)), "MissileBlack")
    for d in (1.3870, 1.3990):
        g.torus("Bell line", P(d, 0, 0), (1, 0, 0), 0.0245 * s, 0.0005 * s, "Steel", 44, 5)
    at("Motor shaft", ((1.4070, 0.0060), (1.4170, 0.0060)), "Alloy", 20)
    k.propeller(g, P(1.4240, 0, 0), 0.185 * s, 0.0300 * s, 2, 1, "HrnBlade", "HrnTape", "X", 0.75, bolts=4)
    k.quiet(g)


def harop(g):
    s, nose = 1.15, 1.27
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, fill, seam, dark = "HopSkin", "HopPanel", "HopSeam", "HopDark"
    # A deep head on a slim neck, whose spine runs back along the wing to the engine.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.0012, 0.0085, 0.0545, 0.0375, 0.046, 1, 1), (0.004, 0.0155, 0.0615, 0.0305, 0.046, 1, 1), (0.012, 0.0258, 0.0725, 0.0185, 0.0455, 1, 1), (0.030, 0.0400, 0.0875, 0.0030, 0.044, 1, 1), (0.060, 0.0550, 0.105, -0.017, 0.042, 1, 1), (0.110, 0.0750, 0.129, -0.042, 0.038, 1, 1), (0.170, 0.0930, 0.150, -0.066, 0.034, 1, 1),
        (0.250, 0.1080, 0.166, -0.088, 0.030, 1, 1), (0.350, 0.1150, 0.172, -0.101, 0.026, 1, 1), (0.450, 0.1120, 0.166, -0.105, 0.022, 1, 1), (0.550, 0.1010, 0.149, -0.100, 0.018, 1, 1), (0.650, 0.0870, 0.127, -0.089, 0.012, 1, 1), (0.750, 0.0760, 0.111, -0.078, 0.008, 1, 1),
        (0.900, 0.0680, 0.103, -0.062, 0.006, 1, 1), (1.050, 0.0620, 0.101, -0.045, 0.005, 1, 1), (1.200, 0.0570, 0.100, -0.034, 0.005, 1, 1), (1.500, 0.0510, 0.099, -0.028, 0.005, 1, 1), (1.700, 0.0480, 0.094, -0.028, 0.005, 1, 1), (1.780, 0.0400, 0.078, -0.026, 0.005, 1, 1)]), skin, 5, 88)
    body, top = hull.point, hull.face(1)
    turned(g, "Nose tip", [(X(d), max(0.0004, r * s)) for d, r in ((0.0013, 0.0086), (0.0003, 0.0046), (0, 0))], skin, 40, (0, 0, 0.046 * s))
    round_seams(g, hull, [X(0.130), X(0.490)], seam, bolts=18)
    seams(g, body, [[(X(0.830), a * pi / 40) for a in range(6, 35)], [(X(1.290), a * pi / 40) for a in range(8, 33)]], 0.0026, seam)
    fasteners(g, body, [(X(d), pi / 2 + f * a) for f in (1, -1) for d in (0.815, 0.845) for a in (0.3, 0.7, 1.05)], 0.0030, "Steel", sides=12)
    hatch(g, body, X(0.470), X(0.155), pi / 2 - 0.62, pi / 2 + 0.62, seam, "Steel", (6, 3), 0.08, 0.0026, r=0.0030)
    hatch(g, body, X(1.270), X(0.850), pi / 2 - 0.62, pi / 2 + 0.62, seam, "Steel", (7, 2), 0.08, 0.0026, r=0.0030)
    hatch(g, body, X(1.660), X(1.310), pi / 2 - 0.62, pi / 2 + 0.62, seam, "Steel", (6, 2), 0.08, 0.0026, r=0.0030)
    k.tile(g, "Service port", top, rounded(X(1.105), X(1.020), -0.024 * s, 0.024 * s, 0.35)[:-1], "Ice", 0.0024, UP, 4)
    seams(g, top, [rounded(X(1.108), X(1.017), -0.027 * s, 0.027 * s, 0.35)], 0.0030, dark, 0.0020)
    k.tile(g, "Port window", top, rounded(X(1.082), X(1.052), -0.012 * s, 0.012 * s, 0.2)[:-1], dark, 0.0036, UP, 3)
    fasteners(g, top, [(X(d), f * 0.015 * s) for f in (1, -1) for d in (1.032, 1.094)], 0.0034, "Steel", 0.0040, 12)
    k.knob(g, top, X(1.180), 0, 0.0085, 0.008, dark, "Steel")
    k.dome(g, Vector(top(X(0.900), 0, 0.002)), 0.026, fill, 0.40)

    # The camera ball under the head, in a dark socket.
    c, r = P(0.330, 0, -0.086), 0.098 * s
    g.ball("Camera socket", P(0.326, 0, -0.072), (0.114 * s, 0.108 * s, 0.040 * s), "MissileBlack", 48, 24)["flat"] = True
    g.ball("Camera ball", c, (r, r, r), skin, 56, 32)
    ball = lambda u, v, gap: tuple(c + (r + gap) * Vector((cos(u) * sin(v), sin(u) * sin(v), -cos(v))))
    seams(g, ball, [[(i * pi / 32, 1.16) for i in range(65)], [(i * pi / 32, 0.42) for i in range(65)]], 0.0030, seam, 0.0010, 0.02)
    fasteners(g, ball, [(i * pi / 9, 1.08) for i in range(18)], 0.0026, "Steel", 0.0012, 10)
    for way, q, glass in ((Vector((0.80, 0, -0.60)), 0.040, "LensBlue"), (Vector((0.62, 0.50, -0.60)), 0.018, "Lens"), (Vector((0.62, -0.50, -0.60)), 0.018, "Gold")):
        way.normalize()
        cam.eye(g, c + way * (r**2 - (q * s) ** 2) ** 0.5, way, q * s, dark, glass, 0.12, "Pewter")

    lead = lambda y: 0.720 + (y - 0.080) * 1.783
    bays = ((0.105, 0.374), (0.380, 0.678))
    ends = lambda y: 2.375 if y < 0.377 else 2.415
    hinge = 2.205
    for f in (1, -1):
        # Foreplanes on the head.
        t, high, low = half(g, s, nose, [(0.050, 0.052, 0.308, 0.058, 0.0240), (0.120, 0.064, 0.292, 0.058, 0.0215), (0.415, 0.139, 0.216, 0.058, 0.0155), (0.442, 0.148, 0.204, 0.058, 0.0120), (0.452, 0.160, 0.188, 0.058, 0.0060)], skin, f)
        for on in (high, low):
            seams(g, on, [[(0.128, 0.070), (0.128, 0.353)]], 0.0046, dark, 0.0012)
            seams(g, on, [[(0.436, 0.152), (0.436, 0.350)], [(0.136, 0.300), (0.430, 0.310)]], 0.0022, seam)
            fasteners(g, on, [(0.145, d) for d in (0.110, 0.165, 0.220, 0.275)], 0.0034, "Steel", sides=12)
        # The delta, with a step between its two elevons.
        rows = [(0.000, 0.590, 1.785, 0, 0.0840), *((y, lead(y), ends(y) - lead(y), 0, q) for y, q in ((0.080, 0.0790), (0.200, 0.0710), (0.300, 0.0640), (0.374, 0.0588), (0.380, 0.0584), (0.480, 0.0510), (0.580, 0.0440), (0.686, 0.0370)))]
        w, over, under = half(g, s, nose, rows, skin, f, 1)
        keel = under
        for on, up in ((over, 1), (under, -1)):
            seams(g, on, [[(a, ends(a) - 0.004), (a, hinge), (b, hinge), (b, ends(b) - 0.004)] for a, b in bays], 0.0050, dark, 0.0012, 0.05, "Elevon hinge")
            fasteners(g, on, [(lerp(a, b, (i + 0.5) / 7), hinge - 0.018) for a, b in bays for i in range(7)], 0.0026, "Steel", sides=10)
            k.tile(g, "Aerial slot", on, rounded(0.084, 0.099, 0.890, 1.430, 0.45)[:-1], "MissileBlack", 0.0016, UP * up, 5)
            seams(g, on, [rounded(0.079, 0.104, 0.882, 1.438, 0.45)], 0.0022, seam)
            seams(g, on, [[(0.106, 1.300), (0.392, 1.300)], [(0.110, 1.480), (0.110, hinge - 0.030)], [(0.676, lead(0.676) + 0.020), (0.676, hinge - 0.012)]], 0.0024, seam)
            seams(g, on, [[(lerp(0.115, 0.668, i / 12), lead(lerp(0.115, 0.668, i / 12)) + 0.075) for i in range(13)]], 0.0022, seam)
        panel(g, over, [(0.180, 1.530), (0.400, 1.530), (0.450, 1.610), (0.450, 1.830), (0.180, 1.830)], seam, 0.0030)
        panel(g, over, [(0.180, 1.860), (0.450, 1.860), (0.450, 2.120), (0.180, 2.120)], seam, 0.0030)
        panel(g, under, [(0.200, 1.560), (0.430, 1.560), (0.470, 1.640), (0.470, 1.960), (0.200, 1.960)], seam, 0.0030)
        panel(g, under, [(0.160, 1.080), (0.215, 1.080), (0.260, 1.170), (0.260, 1.260), (0.160, 1.260)], seam, 0.0030)
        k.linkage(g, w, 0.535 * s, (hinge - lead(0.535)) / (ends(0.535) - lead(0.535)), 0.090, 0.036, 1, dark)
        k.linkage(g, w, 0.300 * s, (hinge - lead(0.300)) / (ends(0.300) - lead(0.300)), 0.090, 0.030, -1, dark)
        # Outer panels that fold up for the launch box, with the hinge fairing under the joint.
        o, over, under = half(g, s, nose, [(0.692, 1.808, 0.590, 0, 0.0370), (0.800, 1.814, 0.555, 0.001, 0.0345), (1.100, 1.832, 0.460, 0.003, 0.0285), (1.400, 1.850, 0.364, 0.005, 0.0225), (1.480, 1.857, 0.336, 0.006, 0.0195), (1.500, 1.870, 0.314, 0.006, 0.0100)], skin, f)
        for on in (over, under):
            seams(g, on, [[(0.700, 1.815), (0.700, 2.385)]], 0.0056, dark, 0.0012)
            seams(g, on, [[(1.470, 1.866), (1.470, 2.186)], [(0.780, 1.945), (1.465, 1.945)], [(0.780, 2.200), (1.465, 2.120)]], 0.0022, seam)
            fasteners(g, on, [(lerp(0.80, 1.45, i / 20), 1.935) for i in range(21)], 0.0020)
        fasteners(g, over, [(0.790, d) for d in (1.86, 1.91, 1.96)] + [(0.664, d) for d in (1.86, 1.91, 1.96)], 0.0036, "Steel", sides=12)
        tip_light(g, o, 1.485 * s, 0.30, 1.1)
        turned(g, "Fold fairing", [(X(d), max(0.0004, q * s)) for d, q in ((1.690, 0), (1.700, 0.0085), (1.725, 0.0155), (1.770, 0.0205), (2.360, 0.0205), (2.410, 0.0160), (2.445, 0.0085), (2.458, 0))], skin, 36, (0, f * 0.690 * s, -0.026 * s))
        for d in (1.800, 2.080, 2.340):
            g.torus("Fairing joint", P(d, f * 0.690, -0.026), (1, 0, 0), 0.0207 * s, 0.0009 * s, seam, 36, 5)
        # An upright fin just outside each fold.
        y = f * 0.722
        fin = g.wing(k.smooth_rows([(z * s, X(d), q * s, y * s, h * s) for z, d, q, h in ((0.000, 2.022, 0.466, 0.0230), (0.030, 2.037, 0.451, 0.0220), (0.350, 2.200, 0.288, 0.0150), (0.366, 2.210, 0.278, 0.0110), (0.372, 2.222, 0.262, 0.0050))], 3), skin, 1, "Fin", None, vertical=True)
        fin.obj["flat"] = True
        for face in (1, -1):
            on = lambda z, u, gap, face=face: fin.at(z * s, u, face, gap)
            seams(g, on, [[(0.046, 0.03), (0.046, 0.98)], [(0.352, 0.03), (0.352, 0.98)], [(0.052, 0.30), (0.346, 0.30)]], 0.0024, seam)
            fasteners(g, on, [(0.034, u) for u in (0.16, 0.32, 0.48, 0.64, 0.80)], 0.0036, "Steel", sides=12)
            fasteners(g, on, [(lerp(0.065, 0.335, i / 11), 0.33) for i in range(12)], 0.0018)
    a = P(lead(0.455) + 0.050, -0.455, 0.004)  # the air-data boom on the starboard front edge
    g.tube("Air-data boom", a, a + Vector((0.300 * s, 0, 0)), 0.0110 * s, skin, 0.0085 * s, 24)
    g.tube("Air-data tube", a + Vector((0.300 * s, 0, 0)), a + Vector((0.425 * s, 0, 0)), 0.0060 * s, "Pewter", 0.0030 * s, 18)
    g.torus("Boom joint", a + Vector((0.300 * s, 0, 0)), (1, 0, 0), 0.0085 * s, 0.0010 * s, "Steel", 28, 5)

    # The engine sits in an open cowl on the back: a finned rotary with its plugs, leads and mounts.
    z = 0.150
    at = lambda name, rows, paint, n=56, caps=True: turned(g, name, [(X(d), q * s) for d, q in rows], paint, n, (0, 0, z * s), caps)
    at("Front cowl", ((1.735, 0.1130), (1.728, 0.1165), (1.735, 0.1200), (1.790, 0.1330), (1.880, 0.1440), (1.985, 0.1500), (1.985, 0.1450), (1.880, 0.1385), (1.790, 0.1275), (1.735, 0.1130)), skin, 80, False)["lit"] = True
    at("Rear cowl", ((1.970, 0.1545), (1.964, 0.1570), (1.975, 0.1595), (2.080, 0.1610), (2.220, 0.1580), (2.325, 0.1490), (2.331, 0.1465), (2.325, 0.1440), (2.220, 0.1525), (2.080, 0.1555), (1.970, 0.1545)), skin, 80, False)["lit"] = True
    at("Cowl liner", ((1.740, 0.1115), (1.790, 0.1262), (1.880, 0.1370), (1.985, 0.1435), (2.080, 0.1535), (2.220, 0.1505), (2.318, 0.1425)), "MissileBlack", 64, False)
    for a in (pi / 2, 0.12, pi - 0.12):  # scoops where the two halves of the cowl overlap
        c = P(1.925, 0.146 * cos(a), z + 0.146 * sin(a))
        g.ball("Cowl scoop", c, (0.085 * s, *((0.026 * s, 0.013 * s) if a == pi / 2 else (0.013 * s, 0.026 * s))), skin, 40, 20)["flat"] = True
    for f in (1, -1):
        for d, q in ((2.000, 0.1600), (2.060, 0.1609), (2.120, 0.1600)):
            for a in (0.42, 1.10):
                n = Vector((0, f * cos(a), sin(a)))
                b = P(d, 0, z) + n * q * s
                g.tube("Cowl screw", b - n * 0.002, b + n * 0.0014, 0.0038, "Steel", n=12)
    at("Rotor housing", ((1.800, 0.060), (1.812, 0.074), (2.190, 0.074), (2.202, 0.060)), "Pewter", 48)
    for i in range(16):
        at("Cooling fin", ((1.835 + 0.0215 * i, 0.0760), (1.8355 + 0.0215 * i, 0.0980), (1.8405 + 0.0215 * i, 0.0980), (1.841 + 0.0215 * i, 0.0760)), "Titanium", 48)
    at("End plate", ((1.796, 0.030), (1.798, 0.066), (1.806, 0.066)), "Alloy", 48)
    at("Rear plate", ((2.196, 0.070), (2.214, 0.070), (2.218, 0.050), (2.260, 0.044), (2.264, 0.030)), "Alloy", 48)
    at("Front shaft", ((1.770, 0.014), (1.775, 0.020), (1.800, 0.020)), "Steel", 30)
    at("Shaft", ((2.260, 0.0230), (2.400, 0.0200)), "HopBrass", 32)
    for i in range(8):
        a = (i + 0.5) * pi / 4
        for d, way, q in ((1.798, 1, 0.055), (2.214, -1, 0.060)):
            b = P(d, q * cos(a), z + q * sin(a))
            g.tube("Plate bolt", b, b + Vector((way * 0.007, 0, 0)), 0.0058, "Bolt", n=6)
    for i in range(4):
        a = (i + 0.5) * pi / 2
        for d, q in ((1.850, 0.134), (2.170, 0.152)):
            g.tube("Engine mount", P(d, 0.070 * cos(a), z + 0.070 * sin(a)), P(d, q * cos(a), z + q * sin(a)), 0.0085, "Steel", n=14)
    for f in (1, -1):
        g.tube("Spark plug", P(1.960, f * 0.070, z + 0.050), P(1.960, f * 0.092, z + 0.082), 0.0115, "Ice", n=16)
        g.line("Plug lead", k.curve([P(1.960, f * 0.092, z + 0.082), P(2.050, f * 0.085, z + 0.105), P(2.160, f * 0.060, z + 0.105), P(2.235, f * 0.030, z + 0.055)], 6), 0.0050, "Red", 10)
        g.tube("Exhaust pipe", P(2.120, f * 0.055, z - 0.060), P(2.300, f * 0.066, z - 0.072), 0.0215, "Burnt", 0.0200, 24)
        g.tube("Exhaust mouth", P(2.299, f * 0.066, z - 0.072), P(2.3012, f * 0.066, z - 0.072), 0.0165, "MissileBlack", n=20)
    k.propeller(g, P(2.428, 0, z), 0.335 * s, 0.050 * s, 2, 1, "HopBlade", "HopDark", "X", 1.15, hub="HopBrass", bolts=6)
    turned(g, "Propeller nut", [(X(2.445), 0.020), (X(2.485), 0.018), (X(2.492), 0.012)], "HopBrass", 6, (0, 0, z * s))

    # Underneath: the launch fitting's fairing, a cooling scoop, a charging port and covers along the keel.
    low = lambda d: Vector((X(d), 0, min(keel(0, d, 0)[2], hull.face(-1)(X(d), 0, 0)[2] if d < 1.76 else 0)))
    g.ball("Launch fairing", low(1.960) + UP * 0.004, (0.130 * s, 0.055 * s, 0.036 * s), skin, 48, 24)["flat"] = True
    c = low(1.990) - UP * 0.034 * s
    g.tube("Launch socket", c + UP * 0.006, c - UP * 0.0035, 0.0250, "Steel", 0.0240, 32)
    g.tube("Socket bore", c - UP * 0.0034, c - UP * 0.0040, 0.0175, "MissileBlack", n=28)
    c = low(1.650)
    g.ball("Cooling scoop", c, (0.075 * s, 0.030 * s, 0.022 * s), skin, 36, 18)["flat"] = True
    turned(g, "Scoop mouth", [(X(1.618), 0.0165 * s), (X(1.616), 0.0150 * s)], "MissileBlack", 28, (0, 0, c.z - 0.006 * s))
    hatch(g, body, X(0.720), X(0.560), DOWN - 0.50, DOWN + 0.50, seam, "Steel", (4, 3), 0.08, 0.0026, r=0.0030)
    c = low(1.330)
    g.tube("Charging port", c + UP * 0.003, c - UP * 0.004, 0.0200, dark, 0.0190, 30)
    for i in range(6):
        q = c + Vector((0.0110 * cos(i * pi / 3), 0.0110 * sin(i * pi / 3), -0.004))
        g.tube("Contact", q, q - UP * 0.0012, 0.0026, "Gold", n=10)
    k.quiet(g)


EXHIBITS = {
    "switchblade600": ("Switchblade-600", switchblade),
    "hx2": ("Helsing-HX-2", hx2),
    "warmate": ("Warmate", warmate),
    "hornet": ("Hornet", hornet),
    "harop": ("IAI-Harop", harop),
}
