"""Detailed builders for the Switchblade 600, HX-2 and Warmate, undersides included. Measured in metres from published sizes
and photographs, then scaled to hangar units. Exterior art only: they carry nothing."""

from math import cos, pi, sin

from mathutils import Matrix, Vector

import fine_cameras as cam
import fine_kit as k
from fine_deltas import half
from fine_kit import DOWN, Hull, drawn, fasteners, hatch, joints, round_seams, rounded, seams, stencil, tip_light, turned
from fleet_geometry import lerp

PALETTE = {
    "SwbBody": "34373b", "SwbPanel": "3f4347", "SwbSeam": "686d72", "SwbWing": "918e80", "SwbWingSeam": "5d5b51", "SwbInk": "a9adb0", "SwbDark": "1b1d20", "SwbBlade": "2b2d30",
    "HxSkin": "4b5055", "HxPanel": "565b61", "HxSeam": "2a2d31", "HxInk": "c3c7ca", "HxDark": "1c1e21", "HxRing": "8d3f7c", "HxHorn": "a5342f", "HxBlade": "35383c",
    "WmtSkin": "bcc4ca", "WmtPanel": "c9d0d5", "WmtSeam": "747d85", "WmtBrass": "b89a58", "WmtDark": "24272b", "WmtBlade": "26282b",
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


EXHIBITS = {
    "switchblade600": ("Switchblade-600", switchblade),
    "hx2": ("Helsing-HX-2", hx2),
    "warmate": ("Warmate", warmate),
}
