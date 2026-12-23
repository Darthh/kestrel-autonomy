"""The detailed RQ-4B Global Hawk, MQ-20 Avenger, X-47B and nEUROn, undersides included, unarmed.

Shapes follow published dimensions, three-view drawings and photographs. Lengths are in metres behind the nose or from the
middle, scaled so that each span suits the hangar: 1 unit is 8.2 m for the RQ-4B, 4.8 m for the Avenger, 4.7 m for the X-47B
and 3.1 m for the nEUROn.
"""

import math
from math import cos, pi, sin, tau

import bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import fine_kit as k
from fine_kit import DOWN, Hull, Pile, blade, blotch, bore, both_sides, door, drawn, fasteners, hatch, insignia, joints, k_ease, leg, on_wing, outward, panelled, plate, probe, ring_of, round_seams, seams, shut, stencil, tip_light, turned, turret, w_below, wicks, wing_text
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "HawkGrey": "565f64", "HawkDome": "5f686c", "HawkSeam": "383f44", "HawkDark": "2c3236", "HawkWing": "c4c9ca", "HawkEdge": "a3aaad", "HawkBand": "e07a2c",
    "AvGrey": "a4abaf", "AvPatch": "8a9398", "AvBlend": "979fa4", "AvBelly": "667077", "AvSeam": "6b757b", "AvDark": "3b444a",
    "UcasGrey": "8b9499", "UcasEdge": "747d83", "UcasBelly": "99a1a5", "UcasSeam": "596268", "UcasDark": "363d42", "UcasText": "444c52", "UcasDeck": "1f2224", "DoorEdge": "b3322c",
    "NeuSkin": "a6abad", "NeuBelly": "8f969a", "NeuEdge": "989ea1", "NeuSeam": "6d7479", "NeuDark": "2f3438", "NeuMark": "f0f1ee", "NeuBlue": "2c4d92", "NeuOrange": "eaa224", "NeuGreen": "2f8a55",
}


def global_hawk(g):
    s = 4.90 / 39.9
    nose = 7.35
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark = "HawkGrey", "HawkSeam", "HawkDark"
    step = tau / 72
    bay = (X(4.55), X(3.05), DOWN - 4 * step, DOWN + 4 * step, 0.045, "Bay")
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.03, 0.02, -0.14, -0.06, 1, 1), (0.08, 0.21, 0.30, -0.36, -0.04, 1, 1), (0.37, 0.43, 0.70, -0.60, 0.00, 1, 0.95),
        (0.80, 0.57, 1.04, -0.76, 0.02, 1, 0.88), (1.40, 0.67, 1.34, -0.85, 0.05, 1, 0.80), (2.20, 0.72, 1.53, -0.90, 0.06, 1, 0.74),
        (3.00, 0.73, 1.57, -0.92, 0.06, 1, 0.70), (3.90, 0.73, 1.44, -0.94, 0.05, 1, 0.66), (4.80, 0.725, 1.15, -0.98, 0.03, 0.92, 0.62),
        (5.80, 0.72, 0.91, -1.03, 0.00, 0.82, 0.58), (7.00, 0.715, 0.82, -1.05, 0.00, 0.74, 0.56), (8.20, 0.70, 0.82, -0.95, 0.00, 0.70, 0.58),
        (9.50, 0.68, 0.80, -0.72, 0.00, 0.70, 0.62), (10.80, 0.64, 0.76, -0.48, 0.02, 0.70, 0.66), (12.00, 0.57, 0.66, -0.24, 0.06, 0.70, 0.72),
        (13.00, 0.46, 0.50, -0.03, 0.12, 0.75, 0.80), (13.70, 0.35, 0.36, 0.08, 0.18, 0.85, 0.88), (14.10, 0.26, 0.27, 0.13, 0.20, 1, 1)]), skin, 4, 72, holes=[bay])
    body = hull.point
    k.second_paint(g, hull.obj, "HawkDome", lambda c: c.x > X(4.3) and c.z > sample(hull.rows, c.x)[3])
    # The radome that hides the satellite dish, the panel joints, and rows of fasteners.
    seams(g, body, [[(X(0.55), 0.18), (X(1.2), 0.06), (X(4.3), 0.02), (X(4.9), 0.20), (X(5.1), 0.8), (X(5.15), pi / 2)], [(X(0.55), pi - 0.18), (X(1.2), pi - 0.06), (X(4.3), pi - 0.02), (X(4.9), pi - 0.20), (X(5.1), pi - 0.8), (X(5.15), pi / 2)]], 0.0030, seam)
    fasteners(g, body, [(X(lerp(1.3, 4.2, i / 24)), a) for i in range(25) for a in (-0.02, pi + 0.02)], 0.0016)
    round_seams(g, hull, [X(d) for d in (5.45, 6.2, 9.6, 10.9, 12.3)], seam)
    round_seams(g, hull, [X(d) for d in (1.0, 2.75, 4.75)], seam, pi + 0.05, tau - 0.05, 22)
    round_seams(g, hull, [X(d) for d in (7.4, 8.6)], seam, pi - 0.35, tau + 0.35, 26)
    seams(g, body, [[(X(5.5), a), (X(13.4), a)] for a in (-0.30, pi + 0.30)] + [[(X(1.0), a), (X(9.4), a)] for a in (-0.95, pi + 0.95)] + [[(X(5.2), a), (X(7.1), a)] for a in (0.72, pi - 0.72)], 0.0017, seam)
    for f, a0, a1 in both_sides(-0.28, 0.42):
        for d0, d1, lo, hi in ((5.55, 6.1, 0.1, 0.9), (10.0, 10.75, 0.0, 0.5), (11.1, 11.7, 0.1, 0.7), (11.8, 12.2, 0.1, 0.7), (12.45, 12.95, 0.1, 0.8)):
            hatch(g, body, X(d1), X(d0), lerp(a0, a1, lo), lerp(a0, a1, hi), seam, "Bolt", (5, 3), 0.14, 0.0017, r=0.0014)
    for f, a0, a1 in both_sides(-0.92, -0.34):
        for d0, d1, lo, hi in ((1.15, 1.75, 0.1, 0.9), (1.85, 2.6, 0.1, 0.9), (5.55, 6.1, 0.05, 0.95), (6.35, 7.2, 0.3, 0.95), (7.55, 8.4, 0.2, 0.95), (8.75, 9.4, 0.15, 0.95), (9.8, 10.7, 0.15, 0.95)):
            hatch(g, body, X(d1), X(d0), lerp(a0, a1, lo), lerp(a0, a1, hi), seam, "Bolt", (5, 4), 0.12, 0.0017, r=0.0014)
    for f, a0, a1 in both_sides(-0.16, -0.02):  # louvres that cool the avionics
        pile = Pile()
        for i in range(8):
            x = X(9.35) + 0.0085 * i
            pts = [Vector(body(x + dx, a, gap)) for dx, gap in ((0, 0.0004), (0.0048, 0.0032)) for a in (a0, (a0 + a1) / 2, a1)]
            pile.add(pts, [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 1, 0), (4, 5, 2, 1)])
        pile.done(g, "Cooling louvres", dark)
    for f in (1, -1):
        flank = hull.flank(f)
        stencil(g, flank, "U.S. AIR FORCE", X(6.15), 0.028, 0.275, dark, True, 1.0, f > 0)
        for d, up in ((3.05, 0.012), (5.35, -0.040), (10.45, -0.034), (12.55, 0.010)):  # hoist and hazard triangles
            t = [(X(d) + 0.011, up * 1), (X(d) - 0.011, up), (X(d), up + 0.018), (X(d) + 0.011, up)]
            seams(g, flank, [t], 0.0026, "Caution", 0.0018)
        for d, up in ((4.95, 0.050), (10.75, 0.038)):
            stencil(g, flank, "NO STEP", X(d), up, 0.030, "Caution", True, 1.0, f > 0)
        for d, up, r in ((0.62, -0.018, 0.0065), (0.78, -0.018, 0.0045), (2.3, -0.055, 0.0045), (6.28, -0.02, 0.0055)):  # static ports
            c = Vector(flank(X(d), up, 0))
            g.tube("Static port", c - Vector((0, f * 0.002, 0)), c + Vector((0, f * 0.0016, 0)), r, "Seal", n=18)
        c = Vector(flank(X(0.55), 0.02, 0))
        g.line("Pitot", [c, c + Vector((0.002, f * 0.016, 0)), c + Vector((0.030, f * 0.018, 0))], 0.0018, "Alloy", 8)

    # The chin: a narrow housing with the camera's window in front and the radar behind it, as wide as the belly allows.
    chin = Hull(g, "Sensor chin", drawn(s, nose, [
        (0.22, 0.10, -0.45, -0.66, -0.55, 1, 1), (0.30, 0.24, -0.36, -0.86, -0.60, 1, 1), (0.50, 0.32, -0.34, -0.98, -0.62, 1, 0.95), (0.90, 0.35, -0.34, -1.03, -0.62, 1, 0.80),
        (2.10, 0.35, -0.34, -1.04, -0.62, 1, 0.70), (2.60, 0.33, -0.40, -1.03, -0.64, 1, 0.70), (2.72, 0.31, -0.45, -0.98, -0.66, 1, 0.75)]), skin, 4, 48)
    round_seams(g, chin, [X(d) for d in (0.62, 1.35, 2.45)], seam, pi, tau, 20)
    for d in (1.02, 2.05):
        seams(g, chin.point, [[(X(d), lerp(pi + 0.35, tau - 0.35, i / 24)) for i in range(25)]], 0.0085, "Ice", 0.0016, name="Hoist stripe")
    hatch(g, chin.point, X(2.0), X(1.45), DOWN - 0.75, DOWN + 0.75, seam, "Bolt", (6, 7), 0.10, 0.0017)
    c = P(0.235, 0, -0.60)
    turned(g, "Camera window rim", [(-0.012, 0.0190), (0.010, 0.0185), (0.0115, 0.0160), (0.0095, 0.0150)], "Launcher", 32, c)
    turned(g, "Camera window", [(0.0090, 0.0152), (0.0110, 0.0100), (0.0118, 0.0006)], "LensBlue", 28, c)
    for i in range(10):
        turned(g, "Rim bolt", [(0.0112, 0.0010), (0.0124, 0.0008)], "Alloy", 6, c + 0.0172 * Vector((0, cos(i * tau / 10), sin(i * tau / 10))))
    for f in (1, -1):
        p, n = k.normal(chin.point, X(0.72), DOWN + f * 0.95)
        g.tube("Laser window", p - 0.002 * n, p + 0.0016 * n, 0.0095, "Lens", n=22)
        hatch(g, body, X(2.62), X(1.15), DOWN + (0.62 if f > 0 else -0.98), DOWN + (0.98 if f > 0 else -0.62), "HawkDome", None, width=0.0030, fill="HawkDome")

    # The engine nacelle rides on the back, its flat sides flush with the body. The intake leans back from its lower lip.
    pod = Hull(g, "Engine nacelle", drawn(s, nose, [
        (7.45, 0.56, 1.78, 0.72, 1.05, 0.72, 0.55), (7.60, 0.61, 1.88, 0.70, 1.05, 0.70, 0.55), (8.00, 0.645, 1.94, 0.66, 1.05, 0.68, 0.55), (9.00, 0.665, 1.96, 0.40, 1.02, 0.66, 0.55),
        (10.40, 0.665, 1.93, 0.30, 1.00, 0.68, 0.55), (11.30, 0.63, 1.74, 0.30, 0.95, 0.74, 0.60), (12.10, 0.56, 1.48, 0.30, 0.86, 0.82, 0.70), (12.80, 0.45, 1.23, 0.32, 0.76, 0.92, 0.86), (13.25, 0.375, 1.08, 0.34, 0.71, 1, 1)]), skin, 4, 64)
    lean = lambda p: Vector((p[0] - 0.42 * (p[2] - 0.72 * s) * k_ease((p[0] - X(9.2)) / (1.6 * s)), p[1], p[2]))
    ends = [f for f in pod.obj.data.polygons if len(f.vertices) > 4]
    assert len(ends) == 2
    bm = bmesh.new()
    bm.from_mesh(pod.obj.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if len(f.verts) > 4], context="FACES_ONLY")
    for v in bm.verts:
        v.co = lean(v.co)
    bm.to_mesh(pod.obj.data)
    bm.free()
    cowl = lambda x, a, gap: tuple(lean(pod.point(x, a, gap)))
    round_top = lambda d, n=30: [(X(d), lerp(0.02, pi - 0.02, i / n)) for i in range(n + 1)]
    seams(g, cowl, [round_top(d) for d in (7.95, 9.1, 10.5, 11.6, 12.5)], 0.0024, seam)
    fasteners(g, cowl, [(X(d + 0.06), lerp(0.05, pi - 0.05, i / 26)) for d in (7.95, 9.1, 10.5, 11.6, 12.5) for i in range(27)], 0.0015)
    seams(g, cowl, [[(X(8.0), a), (X(12.9), a)] for a in (0.10, pi - 0.10, 0.95, pi - 0.95)], 0.0018, seam)
    for f, a0, a1 in both_sides(0.16, 0.62):
        for d0, d1, lo, hi in ((8.1, 9.0, 0.0, 1.0), (9.25, 9.85, 0.1, 0.9), (10.65, 11.45, 0.05, 0.8), (11.75, 12.35, 0.1, 0.8)):
            hatch(g, cowl, X(d1), X(d0), lerp(a0, a1, lo), lerp(a0, a1, hi), seam, "Bolt", (6, 4), 0.10, 0.0018, r=0.0014)
    front = [Vector(cowl(X(7.4501), i * tau / 64, 0)) for i in range(64)]
    mid = sum(front, Vector()) / 64
    shrink = lambda t, back: [mid + (p - mid) * t + Vector((back, 0, 0)) for p in front]
    k.outward(g.loft("Intake lip", [front, shrink(0.985, 0.006), shrink(0.950, 0.007), shrink(0.915, 0.0)], skin, False), Vector((1, 0, 0)))
    core = Vector((X(8.9), 0, 1.10 * s))
    end = [core + 0.50 * s * Vector((0, cos(i * tau / 64), sin(i * tau / 64))) for i in range(64)]
    inner = shrink(0.915, 0.0)
    duct = [[a.lerp(b, k_ease(t)) for a, b in zip(inner, end)] for t in (0, 0.12, 0.25, 0.5, 0.75, 1.0)]
    bore(g, "Intake duct", duct[:3], "HawkSeam")
    bore(g, "Intake duct", duct[2:], "MissileBlack")
    k.fan(g, core.x + 0.002, (0, core.z), 0.50 * s, 24)
    for f in (1, -1):  # the plate that keeps the slow air over the body out of the intake
        g.tube("Intake drain", P(7.75, f * 0.35, 0.80), P(7.62, f * 0.36, 0.78), 0.0028, "Alloy", n=8)
    # Exhaust: a round nozzle in a scorched shroud, with the mixer's lobes inside.
    c = Vector((0, 0, 0.71 * s))
    x = X(13.25)
    turned(g, "Exhaust shroud", [(x - 0.030, 0.0400), (x - 0.022, 0.0445), (x + 0.004, 0.0462)], "Burnt", 40, c, caps=False)
    bore(g, "Exhaust duct", [ring_of(x - 0.030, 0.0400, 0.0400, c.z, 40), ring_of(x - 0.010, 0.0385, 0.0385, c.z, 40), ring_of(x + 0.070, 0.0400, 0.0400, c.z, 40)], "Soot")
    lobes = [[(x + dx, r * (1 + depth * cos(12 * a)) * cos(a), c.z + r * (1 + depth * cos(12 * a)) * sin(a)) for a in (i * tau / 96 for i in range(96))] for dx, r, depth in ((0.050, 0.026, 0.02), (0.010, 0.027, 0.16), (-0.004, 0.0275, 0.22))]
    g.loft("Exhaust mixer", lobes, "Titanium", False)
    bore(g, "Mixer inside", [[(p[0], p[1] * 0.97, c.z + (p[2] - c.z) * 0.97) for p in row] for row in reversed(lobes)], "MissileBlack")
    turned(g, "Exhaust cone", [(x + 0.045, 0.014), (x + 0.010, 0.011), (x - 0.020, 0.001)], "Burnt", 24, c)
    # On the nacelle: the star on each side, a satellite antenna and beacons on top.
    for f in (1, -1):
        side = pod.flank(f)
        insignia(g, lambda a, b, gap, f=f: tuple(lean(side(X(9.95) - f * a, b + 0.022, gap))), 0.030, dark, "HawkEdge")
    top = lambda d: cowl(X(d), pi / 2, 0)[2]
    g.box("Satellite antenna", (X(9.3), 0, top(9.3) + 0.0075), (0.052, 0.036, 0.018), "HawkWing", 0.005)
    g.box("Antenna foot", (X(9.3), 0, top(9.3) + 0.0008), (0.066, 0.048, 0.0040), skin, 0.001)
    for d, y in ((10.2, 0.16), (10.2, -0.16)):
        g.ball("GPS antenna", (X(d), y * s, top(d) - 0.001), (0.013, 0.013, 0.006), "HawkWing", 22, 8)
    g.tube("Beacon base", (X(10.9), 0, top(10.9) - 0.002), (X(10.9), 0, top(10.9) + 0.004), 0.008, "Alloy", n=18)
    g.ball("Beacon", (X(10.9), 0, top(10.9) + 0.004), (0.0065, 0.0065, 0.0075), "Red", 16, 8)
    for d, h in ((5.0, 0.030), (6.5, 0.034)):
        blade(g, X(d), 0, body(X(d), pi / 2)[2], h, 0.030, skin, 0.4)

    # Belly: aerials, the steerable dish's blister towards the tail, drains, and an air conditioning exhaust.
    belly = lambda d: body(X(d), DOWN)[2]
    blister = Hull(g, "Datalink blister", drawn(s, nose, [(10.25, 0.05, -0.5, -0.58, -0.52, 1, 1), (10.45, 0.24, -0.4, -0.74, -0.5, 1, 1), (10.90, 0.30, -0.4, -0.88, -0.5, 1, 0.95), (11.35, 0.27, -0.3, -0.84, -0.45, 1, 0.95), (11.70, 0.14, -0.2, -0.60, -0.4, 1, 1), (11.85, 0.03, -0.2, -0.40, -0.35, 1, 1)]), "HawkDome", 4, 36)
    round_seams(g, blister, [X(10.62)], seam, pi, tau, 18)
    for d, h, c0 in ((5.0, 0.034, 0.028), (6.6, 0.030, 0.026), (9.0, 0.036, 0.030)):
        blade(g, X(d), 0, belly(d) + 0.001, h, c0, skin, 0.4, False)
    for d, w in ((4.95, 0.42), (6.05, 0.46), (7.15, 0.46), (8.75, 0.42), (9.75, 0.36)):
        hatch(g, body, X(d + 0.75), X(d + 0.1), DOWN - w, DOWN + w, seam, "Bolt", (5, 7), 0.10, 0.0018)
    for d, f in ((8.4, 1), (8.4, -1), (12.6, 1), (12.6, -1), (4.9, 1), (4.9, -1)):
        c = Vector(body(X(d), DOWN + 0.55 * f, 0))
        g.tube("Drain mast", c, c + Vector((-0.008, 0, -0.012)), 0.0020, "Alloy", 0.0015, 8)
    g.tube("Beacon base", (X(8.55), 0, belly(8.55) + 0.002), (X(8.55), 0, belly(8.55) - 0.003), 0.008, "Alloy", n=16)
    g.ball("Beacon", (X(8.55), 0, belly(8.55) - 0.003), (0.0065, 0.0065, 0.007), "Red", 16, 8)

    # The long white wings, 35 times as long as they are wide, with spoilers, flaps, ailerons and fuel panels.
    rows = panelled(s, nose, [(0.55, 6.32, 2.58, -0.14, 0.255), (2.0, 6.45, 2.36, -0.11, 0.225), (5.0, 6.70, 2.06, -0.05, 0.185), (10.0, 7.11, 1.62, 0.09, 0.140), (15.0, 7.52, 1.22, 0.30, 0.100), (19.0, 7.85, 0.90, 0.55, 0.068), (19.72, 7.92, 0.83, 0.60, 0.058), (19.95, 8.10, 0.52, 0.62, 0.030)])
    for f in (1, -1):
        w = g.wing(rows, "HawkWing", f, "Wing", None, borders=[s * (0.6 + 0.4 * i) for i in range(48)])
        m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
        joints(g, w, "HawkEdge", seam, [m(2.9, 5.7, 0.76), m(5.8, 8.5, 0.76), m(10.6, 13.9, 0.75), m(14.0, 17.2, 0.74)],
               [m(0.9, 19.5, 0.13), m(0.9, 19.0, 0.56)], [(y * s, 0.02, 0.985) for y in (2.4, 9.6, 18.2)] + [(y * s, 0.13, 0.56) for y in (4.2, 6.0, 7.8, 11.4, 13.2, 15.0, 16.8)], [m(1.0, 19.3, 0.155, 90), m(1.0, 18.8, 0.535, 80)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in ((3.2, 5.2, 7.2, 12.0, 14.2) if face > 0 else (3.2, 5.0, 6.8, 8.6, 10.8, 12.6, 14.4, 16.2)):
                hatch(g, on, y * s, (y + 0.62) * s, 0.24, 0.46, "HawkEdge", "Bolt", (4, 4), 0.14, 0.0016, r=0.0012)
            w.stripe(0.9 * s, 19.6 * s, 0.0, 0.030, "HawkEdge", face, 0.0006, "Leading edge")
        on = lambda y, u, gap: w.at(y, u, 1, gap)
        for a, b in ((3.0, 4.3), (4.4, 5.7), (10.7, 12.2), (12.3, 13.8)):  # spoilers
            hatch(g, on, a * s, b * s, 0.62, 0.745, seam, None, width=0.0022)
        for y in (3.6, 4.9, 6.6, 7.9, 11.4, 13.1, 14.8, 16.4):  # flap and aileron hinge fairings
            c = Vector(w.at(y * s, 0.77, -1, 0))
            Hull(g, "Hinge fairing", [(c.x + 0.036 * t, 0.0055 * r, 0.0055 * r, 0.0055 * r, c.z, 1, 1) for t, r in ((-1.0, 0.1), (-0.6, 0.7), (0, 1), (0.6, 0.8), (1.0, 0.1))], "HawkWing", 3, 14, f * y * s).obj["flat"] = True
        wicks(g, w, [s * (17.4 + 0.42 * i) for i in range(5)], 0.024)
        tip_light(g, w, 19.8 * s, 0.25, 0.8)
        if f > 0:
            insignia(g, on_wing(w, 15.6 * s, 0.40), 0.040, dark, "HawkWing")
            insignia(g, on_wing(w, 15.6 * s, 0.40, -1), 0.040, dark, "HawkWing")
        else:
            wing_text(g, w, "USAF", 15.6 * s, 0.42, 0.150, dark)
            wing_text(g, w, "USAF", 15.6 * s, 0.42, 0.150, dark, -1)
        # A fillet where the wing meets the body, and the pod that takes the main wheel.
        g.wing(panelled(s, nose, [(0.50, 6.00, 3.10, -0.13, 0.34), (0.78, 6.12, 2.92, -0.13, 0.30), (0.98, 6.28, 2.66, -0.13, 0.262)]), skin, f, "Wing root fairing")
        pod_rows = drawn(s, nose, [(6.55, 0.04, -0.15, -0.26, -0.20, 1, 1), (6.85, 0.20, 0.0, -0.40, -0.2, 1, 0.9), (7.40, 0.29, 0.05, -0.50, -0.2, 1, 0.75), (8.40, 0.30, 0.10, -0.50, -0.2, 1, 0.70), (9.20, 0.24, 0.05, -0.38, -0.15, 1, 0.80), (9.75, 0.12, -0.02, -0.22, -0.1, 1, 0.95), (10.05, 0.02, -0.06, -0.10, -0.08, 1, 1)])
        gear = Hull(g, "Gear pod", pod_rows, skin, 4, 48, f * 1.95 * s, holes=[(X(8.75), X(7.15), DOWN - 5 * tau / 48, DOWN + 5 * tau / 48, 0.030, "Bay")])
        round_seams(g, gear, [X(7.0), X(9.15)], seam, pi, tau, 18)
        for e in (1, -1):
            a = DOWN + e * 5.2 * tau / 48
            p0, p1 = Vector(gear.point(X(8.72), a)), Vector(gear.point(X(7.18), a))
            door(g, p0, p1, (0, e * 0.010, -0.036), skin, -e, 4, 0.0026)
        a0, a1 = DOWN - 5 * tau / 48, DOWN + 5 * tau / 48
        shut(g, gear.point, [(X(8.75), a0), (X(7.15), a0), (X(7.15), a1), (X(8.75), a1)], skin, seam, [[(X(8.75), DOWN), (X(7.15), DOWN)]])
        leg(g, P(7.55, f * 1.95, -0.22), P(7.95, f * 2.05, -1.53), 0.0385, 0.022, side=f, braces=((P(8.6, f * 1.95, -0.30), 0.7), (P(7.2, f * 1.88, -0.32), 0.45)), thick=0.92, spokes=8)
        for i in range(3):
            g.line("Bay pipe", [P(7.2, f * (1.80 + 0.12 * i), -0.27), P(8.0, f * (1.83 + 0.11 * i), -0.25), P(8.7, f * (1.80 + 0.12 * i), -0.27)], 0.0014, ("Alloy", "Wire", "Hose")[i], 6)

        # The V tail, its ruddervators, the squadron's band and the serial.
        tail = g.wing([(y * s, (nose - d) * s, c * s, z * s, t * s) for y, d, c, z, t in ((0.30, 12.72, 1.62, 0.22, 0.135), (0.60, 12.84, 1.53, 0.52, 0.120), (2.0, 13.22, 1.16, 1.98, 0.085), (3.05, 13.51, 0.90, 3.08, 0.062), (3.24, 13.57, 0.83, 3.28, 0.050), (3.29, 13.66, 0.66, 3.33, 0.026))], skin, f, "V tail", None, borders=[s * (0.35 + 0.12 * i) for i in range(25)])
        joints(g, tail, seam, dark, [(0.75 * s, 3.12 * s, 0.70)], [(0.5 * s, 3.15 * s, 0.14)], [(y * s, 0.03, 0.70) for y in (0.95, 1.65, 2.35, 2.95)], [(0.6 * s, 3.1 * s, 0.17, 28), (0.8 * s, 3.1 * s, 0.665, 26)])
        for face in (1, -1):
            tail.stripe(2.98 * s, 3.20 * s, 0.03, 0.97, "HawkBand", face, 0.0012, "Squadron band")
            tail.stripe(0.80 * s, 2.95 * s, 0.665, 0.690, "HawkEdge", face, 0.0013, "Tail stripe")
            up = lambda a, b, gap, f=f, face=face: tail.at(sample_y(tail, b), 0.42 - face * f * a / sample(tail.rows, sample_y(tail, b))[1], face, gap)
            for text, b, wide in (("BB", 0.250, 0.052), ("04 2015", 0.135, 0.090)):
                obj = k.letters(g, text, wide, lambda a, v, b=b: up(a, b + v, 0.0022), dark)
                outward(obj, Vector(up(0, b, 0.01)) - Vector(up(0, b, 0)))
        wicks(g, tail, [s * (1.9 + 0.35 * i) for i in range(4)], 0.020)
        c = Vector(tail.at(2.35 * s, 0.0, 1, 0))
        g.tube("Air-data probe", c + Vector((-0.010, 0, 0)), c + Vector((0.052, 0, 0)), 0.0026, "Alloy", 0.0010, 10)
        c = Vector(tail.at(3.27 * s, 0.5, 1, 0))
        g.ball("Tail light", c, (0.012, 0.005, 0.005), "Frost", 14, 8)
        # A small fixed strake under the tail.
        with k.placed(g, Matrix.Translation(P(13.3, f * 0.30, 0.10)) @ Matrix.Rotation(f * 0.62, 4, "X")):
            plate(g, "Ventral strake", [(0.080, 0), (0.030, -0.050), (-0.085, -0.050), (-0.095, 0)], 0.007, "HawkEdge", 0.2)

    # Nose gear in its open bay.
    leg(g, P(3.75, 0, -0.62), P(3.42, 0, -1.60), 0.0270, 0.019, braces=((P(4.35, 0.10, -0.80), 0.75), (P(4.35, -0.10, -0.80), 0.75)), thick=0.80, lamp=True)
    for f in (1, -1):
        a = DOWN + f * 4.1 * step
        door(g, body(X(4.52), a), body(X(3.08), a), (0, f * 0.006, -0.032), skin, -f, 4, 0.0026)
        g.line("Bay pipe", [P(3.1, f * 0.12, -0.60), P(3.8, f * 0.13, -0.58), P(4.5, f * 0.12, -0.60)], 0.0014, "Alloy" if f > 0 else "Wire", 6)
    shut(g, body, [(bay[0], bay[2]), (bay[1], bay[2]), (bay[1], bay[3]), (bay[0], bay[3])], skin, seam, [[(bay[0], DOWN), (bay[1], DOWN)]])
    for d in (3.35, 3.95, 4.3):
        g.box("Bay frame", P(d, 0, -0.63), (0.004, 0.044, 0.016), "BayRib")
    k.quiet(g)


def avenger(g):
    s = 4.26 / 20.1
    nose = 6.75
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark, under = "AvGrey", "AvSeam", "AvDark", "AvBelly"
    step = tau / 72
    # A flattened body with a sharp chine; the nose swells over the satellite dish. Weapons bay doors stay shut.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.03, 0.02, -0.06, -0.02, 1, 1), (0.10, 0.24, 0.17, -0.17, -0.02, 1, 1), (0.40, 0.50, 0.42, -0.33, 0.00, 1, 1), (0.90, 0.72, 0.66, -0.48, 0.02, 1, 1.0),
        (1.60, 0.86, 0.83, -0.60, 0.03, 1, 0.96), (2.40, 0.91, 0.86, -0.66, 0.04, 1, 0.92), (3.20, 0.91, 0.76, -0.70, 0.04, 1, 0.88), (4.10, 0.90, 0.60, -0.72, 0.04, 0.96, 0.84),
        (5.20, 0.90, 0.53, -0.73, 0.03, 0.90, 0.82), (6.50, 0.90, 0.53, -0.73, 0.02, 0.88, 0.82), (8.00, 0.89, 0.54, -0.72, 0.02, 0.88, 0.82), (9.50, 0.87, 0.52, -0.66, 0.02, 0.88, 0.84),
        (11.00, 0.82, 0.44, -0.52, 0.03, 0.90, 0.86), (12.20, 0.74, 0.32, -0.34, 0.04, 0.92, 0.90), (13.05, 0.66, 0.22, -0.16, 0.05, 0.94, 0.94)]), skin, 4, 72,
        holes=[(X(2.95), X(1.45), DOWN - 5 * step, DOWN + 5 * step, 0.055, "Bay")])
    body = hull.point
    k.second_paint(g, hull.obj, under, lambda c: c.z < sample(hull.rows, c.x)[3])
    seams(g, body, [[(X(0.2), a), (X(13.0), a)] for a in (0.0, pi)], 0.0030, seam)
    seams(g, body, [[(X(1.0), a), (X(5.4), a)] for a in (0.62, pi - 0.62)] + [[(X(1.0), a), (X(12.8), a)] for a in (-0.60, pi + 0.60)], 0.0018, seam)
    round_seams(g, hull, [X(d) for d in (0.95, 3.55, 5.05)], seam, bolts=44)
    round_seams(g, hull, [X(d) for d in (8.9, 10.2, 11.6)], seam, pi - 0.3, tau + 0.3, 34)
    for sx in (1, -1):
        for d, a, rd, ra, q in ((1.55, 1.05 if sx > 0 else 0.55, 0.85, 0.50, 1), (3.3, 0.60 if sx > 0 else 1.05, 1.05, 0.42, 2), (4.75, 1.2, 0.55, 0.30, 3)):
            blotch(g, body, X(d), a if sx > 0 else pi - a, rd * s, ra, "AvPatch", q + (4 if sx > 0 else 0), halo="AvBlend")
    for f, a0, a1 in both_sides(0.10, 0.55):
        for d0, d1, lo, hi in ((1.15, 1.75, 0, 0.8), (2.0, 2.7, 0, 0.8), (3.7, 4.2, 0, 1), (9.1, 9.9, 0, 0.7), (10.4, 11.2, 0, 0.7), (11.75, 12.4, 0, 0.7)):
            hatch(g, body, X(d1), X(d0), lerp(a0, a1, lo), lerp(a0, a1, hi), seam, "Bolt", (6, 3), 0.12, 0.0018, r=0.0015)
    for f, a0, a1 in both_sides(-0.54, -0.08):
        for d0, d1 in ((1.1, 1.8), (2.1, 2.9), (3.7, 4.5), (9.1, 9.9), (10.4, 11.3), (11.75, 12.5)):
            hatch(g, body, X(d1), X(d0), a0, a1, dark, "Bolt", (6, 3), 0.12, 0.0018, r=0.0015)
        pile = Pile()
        for i in range(9):
            x = X(10.15) + 0.0098 * i
            pts = [Vector(body(x + dx, a, gap)) for dx, gap in ((0, 0.0004), (0.0056, 0.0036)) for a in (lerp(a0, a1, 0.35), lerp(a0, a1, 0.6), lerp(a0, a1, 0.9))]
            pile.add(pts, [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 1, 0), (4, 5, 2, 1)])
        pile.done(g, "Cooling louvres", dark)
    for f in (1, -1):
        flank = hull.flank(f)
        stencil(g, flank, "N903PC", X(9.75), 0.030, 0.235, dark, True, 1.0, f > 0)
        stencil(g, flank, "EXPERIMENTAL", X(4.55), 0.040, 0.105, dark, True, 1.0, f > 0)
        for d, up in ((3.35, 0.05), (8.45, 0.03), (11.4, 0.06)):
            stencil(g, flank, "NO STEP", X(d), up, 0.034, "Red", True, 1.0, f > 0)
        for d, up, r in ((0.55, 0.012, 0.010), (0.72, -0.030, 0.0055), (3.3, 0.018, 0.0055)):
            c = Vector(flank(X(d), up, 0))
            g.ball("Port", c, (r, 0.003, r), "MissileBlack" if r > 0.009 else "Seal", 18, 8)
    # Nose: the long air-data boom, a camera window and pitots.
    g.tube("Boom socket", P(0.30, 0, 0.02), P(-0.02, 0, 0.005), 0.0150, "AvPatch", 0.0095, 20)
    g.tube("Air-data boom", P(0.0, 0, 0.005), P(-0.95, 0, 0.0), 0.0072, "BatWhite", 0.0046, 16)
    g.tube("Air-data probe", P(-0.95, 0, 0.0), P(-1.45, 0, 0.0), 0.0044, "Alloy", 0.0014, 12)
    for d, axis in ((-0.80, (0, 0, 1)), (-0.98, (0, 1, 0))):
        c = P(d, 0, 0)
        g.tube("Vane shaft", c, c + 0.021 * Vector(axis), 0.0014, "Alloy", n=8)
        g.box("Vane", c + 0.021 * Vector(axis) - Vector((0.010, 0, 0)), (0.028, 0.0016 if axis[2] else 0.011, 0.011 if axis[2] else 0.0016), "Seal")
    p, n = k.normal(body, X(0.42), pi / 2)
    g.ball("Nose camera", p, (0.022, 0.017, 0.008), "Cobalt", 20, 10)
    for f in (1, -1):
        c = Vector(body(X(1.25), DOWN + f * 0.9, 0))
        g.line("Pitot", [c, c + Vector((0.004, f * 0.012, -0.016)), c + Vector((0.040, f * 0.014, -0.018))], 0.0020, "Alloy", 8)

    # The engine's intake opens over the shoulders and its cowl runs into the tail.
    pod = Hull(g, "Engine cowl", drawn(s, nose, [
        (5.55, 0.54, 1.10, 0.35, 0.62, 0.80, 1), (5.75, 0.60, 1.19, 0.35, 0.60, 0.80, 1), (6.30, 0.68, 1.27, 0.30, 0.56, 0.84, 1), (7.20, 0.75, 1.28, 0.30, 0.50, 0.90, 1), (8.40, 0.79, 1.20, 0.25, 0.42, 0.94, 1),
        (9.80, 0.80, 1.00, 0.20, 0.34, 0.98, 1), (11.20, 0.76, 0.74, 0.10, 0.24, 1, 1), (12.40, 0.68, 0.46, 0.05, 0.14, 1, 1), (13.05, 0.62, 0.30, 0.0, 0.10, 1, 1)]), skin, 4, 64)
    bm = bmesh.new()
    bm.from_mesh(pod.obj.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if len(f.verts) > 4 and f.calc_center_median().x > 0], context="FACES_ONLY")
    bm.to_mesh(pod.obj.data)
    bm.free()
    cowl = pod.point
    arch = lambda d, n=28: [(X(d), lerp(0.05, pi - 0.05, i / n)) for i in range(n + 1)]
    seams(g, cowl, [arch(d) for d in (6.05, 7.3, 8.7, 10.1, 11.6)], 0.0024, seam)
    fasteners(g, cowl, [(X(d + 0.05), lerp(0.1, pi - 0.1, i / 26)) for d in (6.05, 7.3, 8.7, 10.1, 11.6) for i in range(27)], 0.0016)
    seams(g, cowl, [[(X(6.1), a), (X(12.6), a)] for a in (0.50, pi - 0.50)], 0.0018, seam)
    for d0, d1, w in ((6.3, 7.1, 0.5), (7.5, 8.5, 0.55), (8.9, 9.9, 0.55), (10.3, 11.3, 0.5)):
        hatch(g, cowl, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (7, 7), 0.10, 0.0020)
    for f, a0, a1 in both_sides(0.22, 0.46):
        for d0, d1 in ((6.3, 7.0), (7.6, 8.4), (9.0, 9.7)):
            hatch(g, cowl, X(d1), X(d0), a0, a1, seam, "Bolt", (6, 3), 0.12, 0.0018, r=0.0015)
        blotch(g, cowl, X(7.9), lerp(a0, a1, 2.4), 0.95 * s, 0.34, "AvPatch", 9 + f, halo="AvBlend")
        blotch(g, cowl, X(11.0), lerp(a0, a1, 2.2), 0.8 * s, 0.40, "AvPatch", 5 + f, halo="AvBlend")
    front = [Vector(cowl(X(5.5501), i * tau / 64)) for i in range(64)]
    mid = sum(front, Vector()) / 64
    shrink = lambda t, back: [mid + (p - mid) * t + Vector((back, 0, 0)) for p in front]
    outward(g.loft("Intake lip", [front, shrink(0.975, 0.010), shrink(0.930, 0.011), shrink(0.89, 0.0)], "AvPatch", False), Vector((1, 0, 0)))
    core = Vector((X(7.1), 0, 0.72 * s))
    end = [core + 0.42 * s * Vector((0, cos(i * tau / 64), sin(i * tau / 64))) for i in range(64)]
    duct = [[a.lerp(b, k_ease(t)) for a, b in zip(shrink(0.89, 0.0), end)] for t in (0, 0.12, 0.25, 0.5, 0.75, 1.0)]
    bore(g, "Intake duct", duct[:3], "AvBelly")
    bore(g, "Intake duct", duct[2:], "MissileBlack")
    k.fan(g, core.x + 0.002, (0, core.z), 0.42 * s, 20)
    # A flat exhaust between the tails hides the hot engine.
    x = X(13.05)
    slot = lambda dx, w, h, z: [(x + dx, 0.0 + q[1], q[2]) for q in ring_of(0, w * s, h * s, z * s, 48, 0.55)]
    outward(g.loft("Exhaust frame", [slot(0.030, 0.68, 0.225, 0.07), slot(-0.050, 0.63, 0.175, 0.07), slot(-0.056, 0.60, 0.150, 0.07)], "AvDark", False), Vector((-1, 0, 0)))
    bore(g, "Exhaust duct", [slot(-0.056, 0.60, 0.150, 0.07), slot(-0.02, 0.58, 0.140, 0.07), slot(0.13, 0.46, 0.17, 0.12)], "Soot")
    g.mesh("Exhaust back", slot(0.129, 0.46, 0.17, 0.12), [tuple(range(48)), tuple(range(47, -1, -1))], "MissileBlack")
    for y in (-0.36, -0.12, 0.12, 0.36):
        g.box("Exhaust vane", P(12.95, y, 0.075), (0.085, 0.0035, 0.052), "Burnt")
    k.outward(g.patch("Exhaust deck", lambda u, v: (x + lerp(-0.050, -0.112, v), lerp(-0.56, 0.56, u) * s * (1 - 0.35 * v), (-0.075 + 0.02 * v) * s), "Titanium", 14, 4), Vector((0, 0, 1)))
    k.outward(g.patch("Exhaust deck", lambda u, v: (x + lerp(-0.040, -0.112, v), lerp(-0.60, 0.60, u) * s * (1 - 0.35 * v), (-0.10 + 0.04 * v) * s), "AvDark", 14, 4), Vector((0, 0, -1)))

    # On its back: satellite and GPS antennas, blades and a beacon.
    top = lambda d: body(X(d), pi / 2)[2]
    crest = lambda d: cowl(X(d), pi / 2)[2]
    for d, h in ((3.95, 0.036), (4.75, 0.036)):
        blade(g, X(d), 0, top(d), h, 0.032, skin, 0.4)
    for y in (0.24, -0.24):
        g.ball("GPS antenna", (X(5.15), y * s, top(5.15) - 0.002), (0.016, 0.016, 0.007), "BatWhite", 22, 8)
    blade(g, X(8.7), 0, crest(8.7), 0.044, 0.040, skin, 0.45)
    g.tube("Beacon base", (X(9.95), 0, crest(9.95) - 0.002), (X(9.95), 0, crest(9.95) + 0.004), 0.010, "Alloy", n=18)
    g.ball("Beacon", (X(9.95), 0, crest(9.95) + 0.004), (0.008, 0.008, 0.009), "Red", 16, 8)

    # Belly: the camera ball, the long bay behind its shut doors, aerials and drains.
    belly = lambda d: body(X(d), DOWN)[2]
    turret(g, (X(0.95), 0, belly(0.95) - 0.052), 0.046, "AvPatch", 0.30, 0.012)
    bx0, bx1 = X(8.35), X(4.35)
    bw = 0.60
    tooth = lambda i: 0.020 if i % 2 else 0.0
    ends = [lerp(-bw, bw, i / 12) for i in range(13)]
    rear, fore = [(bx0 + tooth(i), DOWN + a) for i, a in enumerate(ends)], [(bx1 - tooth(i), DOWN + a) for i, a in enumerate(ends)]
    seams(g, body, [rear, fore, [rear[0], fore[0]], [rear[-1], fore[-1]], [rear[6], fore[6]]], 0.0046, dark)
    fasteners(g, body, [(lerp(bx0 + 0.04, bx1 - 0.04, i / 34), DOWN + a) for a in (-bw + 0.04, bw - 0.04, -0.03, 0.03) for i in range(35)], 0.0017)
    for i in range(6):
        for f in (1, -1):
            c = Vector(body(lerp(bx0 + 0.08, bx1 - 0.08, i / 5), DOWN + f * bw))
            g.ball("Hinge cover", c, (0.026, 0.0055, 0.0050), under, 16, 8)
    for d, h, f in ((3.45, 0.040, 0), (8.75, 0.040, 0), (9.55, 0.034, 0.3), (9.55, 0.034, -0.3)):
        c = body(X(d), DOWN + f)
        blade(g, X(d), c[1], c[2] + 0.001, h, 0.030, "AvPatch", 0.4, False)
    g.tube("Datalink base", (X(10.7), 0, belly(10.7) + 0.003), (X(10.7), 0, belly(10.7) - 0.006), 0.030, "Pewter", n=28)
    g.ball("Datalink dome", (X(10.7), 0, belly(10.7) - 0.006), (0.027, 0.027, 0.024), "BatWhite", 26, 12)
    for d, w in ((3.05, 0.5), (8.9, 0.46), (9.9, 0.42), (11.2, 0.42), (12.1, 0.36)):
        hatch(g, body, X(d + 0.75), X(d + 0.12), DOWN - w, DOWN + w, dark, "Bolt", (5, 7), 0.10, 0.0018)
    for d, f in ((3.3, 1), (3.3, -1), (8.65, 1), (8.65, -1), (11.0, 1), (11.0, -1)):
        c = Vector(body(X(d), DOWN + 0.62 * f))
        g.tube("Drain mast", c, c + Vector((-0.010, 0, -0.015)), 0.0024, "Alloy", 0.0018, 8)

    # Wings: a broad glove that blends into the body, then a long swept panel with a turned-up tip.
    rows = smooth_rows(panelled(s, nose, [(0.60, 3.55, 5.55, 0.02, 0.36), (1.00, 4.02, 4.70, 0.03, 0.34), (1.60, 4.62, 3.72, 0.04, 0.29), (2.40, 5.22, 2.88, 0.05, 0.235), (3.40, 5.75, 2.30, 0.06, 0.190), (4.60, 6.16, 1.98, 0.08, 0.158), (7.00, 6.86, 1.63, 0.14, 0.120), (9.20, 7.50, 1.32, 0.21, 0.090), (9.70, 7.66, 1.22, 0.26, 0.078), (9.95, 7.80, 1.06, 0.34, 0.060), (10.05, 7.98, 0.80, 0.40, 0.034)]), 4)
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[s * (0.7 + 0.2 * i) for i in range(47)])
        k.second_paint(g, w.obj, under, lambda c: w_below(w, c))
        m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
        joints(g, w, seam, dark, [m(2.6, 5.4, 0.78), m(5.5, 7.3, 0.76), m(7.4, 9.45, 0.76)], [m(1.6, 9.6, 0.12), m(2.2, 9.4, 0.42)],
               [(y * s, 0.03, 0.985) for y in (2.4,)] + [(y * s, 0.03, 0.77) for y in (3.4, 4.6, 5.8, 7.0, 8.2, 9.3)], [m(1.8, 9.5, 0.145, 70), m(2.5, 9.3, 0.445, 64), m(2.7, 9.3, 0.74, 60)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (3.6, 4.8, 6.0, 7.2, 8.4):
                hatch(g, on, y * s, (y + 0.7) * s, 0.50, 0.70, seam if face > 0 else dark, "Bolt", (5, 3), 0.14, 0.0018, r=0.0014)
        on = lambda y, u, gap: w.at(y, u, 1, gap)
        for y, u, ry, ru, q in ((2.3, 0.36, 0.75, 0.25, 1), (4.7, 0.52, 1.15, 0.30, 2), (7.6, 0.45, 1.25, 0.32, 3)):
            blotch(g, on, y * s, u, ry * s, ru, "AvPatch", q + (3 if f > 0 else 0), halo="AvBlend")
        for y in (3.3, 4.7, 6.1, 7.0, 8.0, 9.0):
            c = Vector(w.at(y * s, 0.79, -1, 0))
            Hull(g, "Actuator fairing", [(c.x + 0.055 * t, 0.0085 * r, 0.0085 * r, 0.0085 * r, c.z, 1, 1) for t, r in ((-1.0, 0.1), (-0.6, 0.7), (0, 1), (0.6, 0.8), (1.0, 0.1))], under, 3, 16, f * y * s).obj["flat"] = True
        wicks(g, w, [s * (7.7 + 0.35 * i) for i in range(6)], 0.028)
        tip_light(g, w, 9.9 * s, 0.22, 1.0)
        for y in (5.3,):
            c = Vector(w.at(y * s, 0.0, 1, 0))
            g.ball("Landing light", c - Vector((0.005, 0, 0)), (0.008, 0.024, 0.007), "Glass", 18, 10)
        # Main gear folds out of the glove, outboard of the bay.
        gx0, gx1 = X(7.45), X(5.95)
        low = lambda x, y: w.at(y, (sample(w.rows, y)[0] - x) / sample(w.rows, y)[1], -1, 0)[2]
        cut = [(gx0, f * 1.18 * s), (gx1, f * 1.18 * s), (gx1, f * 1.78 * s), (gx0, f * 1.78 * s)]
        k.well(g, w.obj, cut, -0.35 * s, 0.02 * s)
        leg(g, P(6.35, f * 1.45, -0.02), P(6.62, f * 1.62, -1.62), 0.075, 0.050, side=f, braces=((P(7.25, f * 1.42, -0.05), 0.72), (P(6.05, f * 1.30, -0.05), 0.5), (P(6.35, f * 1.18, -0.10), 0.62)), thick=1.15, spokes=8)
        shut(g, lambda x, y, gap, w=w: w.at(abs(y), (sample(w.rows, abs(y))[0] - x) / sample(w.rows, abs(y))[1], -1, gap), cut, under, dark, [[(gx0, f * 1.48 * s), (gx1, f * 1.48 * s)]])
        for y, out in ((1.20, -0.35), (1.76, 0.35)):
            z = low(X(6.7), y * s)
            door(g, (gx0 + 0.006, f * y * s, z), (gx1 - 0.006, f * y * s, z), (0, f * out * 0.045, -0.062), under, 1 if f * out > 0 else -1, 4, 0.0030)
        for i in range(3):
            g.line("Bay pipe", [P(6.0, f * (1.30 + 0.14 * i), 0.0), P(6.7, f * (1.33 + 0.13 * i), 0.01), P(7.4, f * (1.30 + 0.14 * i), 0.0)], 0.0017, ("Alloy", "Wire", "Hose")[i], 6)

        # Canted tails with rudders, set at the very back.
        tail = g.wing([(y * s, (nose - d) * s, c * s, z * s, t * s) for y, d, c, z, t in ((0.52, 11.35, 1.72, 0.12, 0.150), (0.80, 11.52, 1.52, 0.40, 0.130), (1.80, 12.02, 1.24, 1.42, 0.098), (3.05, 12.62, 1.02, 2.70, 0.074), (3.32, 12.75, 0.96, 2.98, 0.060), (3.40, 12.86, 0.80, 3.06, 0.030))], skin, f, "V tail", None, borders=[s * (0.55 + 0.12 * i) for i in range(24)])
        k.second_paint(g, tail.obj, dark, lambda c: w_below(tail, c) or c.z < 0)
        joints(g, tail, seam, dark, [(0.95 * s, 3.18 * s, 0.68)], [(0.8 * s, 3.2 * s, 0.13)], [(y * s, 0.03, 0.68) for y in (1.2, 1.9, 2.6)], [(0.85 * s, 3.2 * s, 0.155, 26), (1.0 * s, 3.1 * s, 0.645, 24)])
        on = lambda y, u, gap: tail.at(y, u, 1, gap)
        blotch(g, on, 2.0 * s, 0.35, 0.5 * s, 0.24, "AvPatch", 6, halo="AvBlend")
        blotch(g, on, 2.9 * s, 0.7, 0.3 * s, 0.20, "AvPatch", 8, halo="AvBlend")
        wicks(g, tail, [s * (1.9 + 0.35 * i) for i in range(4)], 0.026)
        c = Vector(tail.at(1.1 * s, 0.68, 1, 0))
        Hull(g, "Rudder actuator", [(c.x + 0.050 * t, 0.008 * r, 0.008 * r, 0.008 * r, c.z + 0.003, 1, 1) for t, r in ((-1.1, 0.1), (-0.7, 0.75), (0, 1), (0.7, 0.75), (1.1, 0.1))], skin, 3, 14, c.y)
        g.ball("Tail light", tail.at(3.38 * s, 0.6, 1, 0), (0.014, 0.006, 0.005), "Frost", 14, 8)
    insignia(g, on_wing(w, 7.4 * s, 0.42), 0.050, dark, skin)

    # Nose gear in its open bay.
    leg(g, P(1.85, 0, -0.42), P(1.98, 0, -1.68), 0.056, 0.034, braces=((P(2.80, 0.12, -0.50), 0.72), (P(2.80, -0.12, -0.50), 0.72)), thick=1.05, lamp=True)
    for f in (1, -1):
        a = DOWN + f * 5.1 * step
        door(g, body(X(2.92), a), body(X(1.48), a), (0, f * 0.012, -0.056), under, -f, 4, 0.0030)
        g.line("Bay pipe", [P(1.5, f * 0.22, -0.36), P(2.2, f * 0.23, -0.34), P(2.9, f * 0.22, -0.36)], 0.0016, "Alloy" if f > 0 else "Wire", 6)
    a0, a1 = DOWN - 5 * step, DOWN + 5 * step
    shut(g, body, [(X(2.95), a0), (X(1.45), a0), (X(1.45), a1), (X(2.95), a1)], under, dark, [[(X(2.95), DOWN), (X(1.45), DOWN)]])
    for d in (1.55, 2.2, 2.6):
        g.box("Bay frame", P(d, 0, -0.40), (0.005, 0.090, 0.022), "BayRib")
    k.quiet(g)


# The X-47B's half planform in metres, measured from a plan drawing: (distance from the middle, edge).
UCAS_FRONT = [(0.0, 5.80), (4.53, -0.80), (8.53, -3.08), (9.40, -4.38)]
UCAS_REAR = [(0.0, -5.80), (4.53, -3.37), (8.03, -5.33), (9.40, -4.44)]


def ucas_edges(y):
    y = min(abs(y), 9.40)
    return tuple(sample(edge, y)[0] for edge in (UCAS_REAR, UCAS_FRONT))


def ucas_skin(x, y, side):
    """Height in metres of the upper (1) or lower (-1) skin, without the engine's cowl: sharp edges and a deep, flat belly."""
    d = abs(y)
    rear, front = ucas_edges(d)
    t = max(0.0, min(1.0, (x - rear) / (front - rear)))
    edge = (4 * t * (1 - t)) ** 0.62
    thick = sample([(0, 0.30), (2.0, 0.30), (4.53, 0.25), (6.0, 0.19), (8.5, 0.12), (9.4, 0.02)], d)[0]
    if side > 0:
        swell = sample([(-5.8, 0.0), (-4.3, 0.03), (-3.0, 0.14), (-1.0, 0.24), (1.0, 0.25), (2.6, 0.24), (3.4, 0.21), (4.3, 0.13), (5.2, 0.04), (5.8, 0.0)], x)[0]
        return edge * thick + swell * math.exp(-((d / 1.75) ** 3))
    depth = sample([(-5.8, 0.0), (-4.5, 0.09), (-3.2, 0.34), (-2.0, 0.51), (0.0, 0.58), (1.4, 0.56), (2.6, 0.45), (3.8, 0.27), (4.9, 0.09), (5.8, 0.0)], x)[0]
    return -edge * thick * 0.75 - depth * math.exp(-((d / 2.45) ** 4)) * min(1.0, edge * 1.6)


def blended(g, s, half, edges, height, paint, belly, steps=72):
    """A flying wing's skin as one closed shell, `s` units per metre. `half` lists the distances from the middle to cut it
    at, `edges(y)` gives its rear and front and `height(x, y, side)` its surface. Returns the shell, and its top and
    underside as surfaces of (x, y) in metres."""
    P = lambda x, y, z: Vector((x, y, z)) * s
    columns = [-v for v in reversed(half[1:])] + half
    n = steps + 1
    size = len(columns) * n
    verts, faces = [], []
    for side in (1, -1):
        first = len(verts)
        for i, y in enumerate(columns):
            rear, front = edges(y)
            for j in range(n):
                x = lerp(rear, front, 0.5 - 0.5 * cos(pi * j / steps))
                verts.append(P(x, y, height(x, y, side)))
                if i and j:
                    a = first + i * n + j
                    f = (a - n - 1, a - n, a, a - 1)
                    faces.append(f if side > 0 else f[::-1])
    lower, skins = len(faces) // 2, len(faces)
    faces += [(i * n + j, (i + 1) * n + j, (i + 1) * n + j + size, i * n + j + size) if j else ((i + 1) * n, i * n, i * n + size, (i + 1) * n + size) for i in range(len(columns) - 1) for j in (0, steps)]
    faces += [(j + 1, j, j + size, j + 1 + size) if i else (j, j + 1, j + 1 + size, j + size) for i in (0, len(columns) - 1) for j in range(steps) for j in (j + i * n,)]
    shell = g.mesh("Blended skin", verts, faces, paint, True)
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(shell.data)
    bm.free()
    shell.data.materials.append(g.materials[belly])
    for f in shell.data.polygons:
        f.use_smooth = True
        f.material_index = 1 if lower <= f.index < skins else 0
    drawn_skin = BVHTree.FromPolygons([v.co for v in shell.data.vertices], [p.vertices for p in shell.data.polygons])

    def lay(side):  # the skin as its facets lie
        def at(x, y, gap=0):
            hit = drawn_skin.ray_cast(Vector((x * s, y * s, side * 2)), Vector((0, 0, -side)))[0]
            z = hit.z if hit else height(x, y, side) * s
            return (x * s, y * s, z + side * gap)
        return at

    return shell, lay(1), lay(-1)


def edge_bands(g, surface, up, edges, spans, tip, paint):
    """Radar-absorbing edges on one face of a flying wing. `spans` are (ends, on the front edge, width, pieces), and `tip`
    the distances out where the cut tip starts at the rear, ends, and starts at the front."""
    for f in (1, -1):
        for ends, front_edge, wide, count in spans:
            def band(u, v, f=f, ends=ends, front_edge=front_edge, wide=wide):
                y = lerp(*ends, u)
                rear, front = edges(y)
                w = min(wide * v * v + 0.004, (front - rear) * 0.45)
                return surface(front - w if front_edge else rear + w, f * y, 0.0016)
            outward(g.patch("Edge treatment", band, paint, count, 9), Vector((0, 0, up)))["flat"] = True
        a, end, b = tip
        tips = [(edges(y)[0] + 0.02, f * y) for y in (a, end)] + [(edges(y)[1] - 0.02, f * y) for y in (end, b)]
        k.tile(g, "Tip treatment", surface, tips, paint, 0.0018, (0, 0, up), 6, 0.15)


def dorsal(g, s, height, wide, high, lip, power, rear, end, skin, edge, seam):
    """An engine's cowl on a flying wing's back, from its flat exhaust at x = `rear` to its intake's lip at x = lip(v),
    where v runs from -1 to 1 across it. The duct goes dark by x = `end`. Returns the cowl as a surface of (x, v)."""
    P = lambda x, y, z: Vector((x, y, z)) * s

    def cowl(x, v, gap=0, inset=0.0):
        y = v * (wide(x) - inset)
        return Vector((x * s, y * s, (height(x, y, 1) - 0.012 - 0.07 * abs(v) ** 14 + (high(x) - inset) * max(0.0, 1 - v * v) ** power(x)) * s + gap))

    across = [sin(pi / 2 * (2 * i / 56 - 1)) for i in range(57)]
    along = [i / 46 for i in range(47)]
    rows = [[cowl(lerp(rear, lip(v), t), v) for v in across] for t in along]
    outward(g.mesh("Engine cowl", [p for row in rows for p in row], [(j * 57 + i, j * 57 + i + 1, (j + 1) * 57 + i + 1, (j + 1) * 57 + i) for j in range(46) for i in range(56)], skin, True), Vector((0, 0, 1)))["flat"] = True  # its shadow would smear over the skin
    sheet = lambda name, rows, paint, face, smooth=True: outward(g.mesh(name, [p for row in rows for p in row], [(j * 57 + i, j * 57 + i + 1, (j + 1) * 57 + i + 1, (j + 1) * 57 + i) for j in range(len(rows) - 1) for i in range(56)], paint, smooth), Vector(face))
    outer = rows[-1]
    inner = [cowl(lip(v), v, 0, 0.055) for v in across]
    sheet("Intake lip", [outer, [p + P(0.035, 0, -0.012) for p in outer], [p + P(0.030, 0, 0) for p in inner], inner], edge, (1, 0, 0.1))
    floor = lambda x, y, gap: P(x, y, height(x, y, 1)) + Vector((0, 0, gap))
    roof = lambda t: [Vector((lerp(p.x, end * s, t), p.y * lerp(1, 0.55, t), lerp(p.z, max(p.z - 0.10 * s, height(end, 0, 1) * s), t))) for p in inner]
    sheet("Intake roof", [roof(t) for t in (0, 0.15, 0.3)], seam, (0, 0, -1))
    sheet("Intake roof", [roof(t) for t in (0.3, 0.6, 1.0)], "MissileBlack", (0, 0, -1))
    for a, b, paint in ((0.0, 0.32, seam), (0.32, 1.0, "MissileBlack")):
        base = [[floor(lerp(lip(v), end, t), v * (wide(lip(1)) - 0.04) * lerp(1, 0.6, t), 0.0022) for v in across] for t in (a, (a + b) / 2, b)]
        sheet("Intake floor", base, paint, (0, 0, 1))["flat"] = True
    back = roof(1.0)
    g.mesh("Intake end", back + [Vector((p.x, p.y, height(end, 0, 1) * s)) for p in back], [(i, i + 1, 58 + i, 57 + i) for i in range(56)] + [(57 + i, 58 + i, i + 1, i) for i in range(56)], "MissileBlack")
    rear_edge = rows[0]
    low = [floor(rear, v * wide(rear), 0.002) for v in across]
    sheet("Exhaust rim", [rear_edge, [p.lerp(q, 0.12) + P(-0.02, 0, 0) for p, q in zip(rear_edge, low)], [p.lerp(q, 0.16) + P(0.06, 0, 0) for p, q in zip(rear_edge, low)]], "Titanium", (-1, 0, 0))
    sheet("Exhaust mouth", [[p.lerp(q, 0.14) + P(0.05, 0, 0) for p, q in zip(rear_edge, low)], [q + P(0.05, 0, 0) for q in low]], "MissileBlack", (-1, 0, 0))
    return cowl


def x47b(g):
    s = 4.05 / 18.92
    skin, edge, seam, dark = "UcasGrey", "UcasEdge", "UcasSeam", "UcasDark"
    P = lambda x, y, z: Vector((x, y, z)) * s
    # The skin, as one closed shell.
    half = [0.09 * i for i in range(24)] + [2.10 + 0.17 * i for i in range(15)] + [4.80 + 0.28 * i for i in range(17)]
    corners = [4.53, 8.03, 8.53, 9.40]
    half = sorted([v for v in half if v < 9.3 and min(abs(v - c) for c in corners) > 0.06] + corners)
    shell, top, under = blended(g, s, half, ucas_edges, ucas_skin, skin, "UcasBelly")
    mirror = lambda path, f: [(x, f * y) for x, y in path]
    # Radar-absorbing edges: a darker band that follows the outline, above and below.
    outer = [((0.0, 4.53), True, 0.52, 40), ((4.53, 8.53), True, 0.40, 30)], ((4.53, 8.03), False, 0.34, 28)
    for surface, up in ((top, 1), (under, -1)):
        edge_bands(g, surface, up, ucas_edges, [*outer[0], ((0.95 if up > 0 else 0.0, 4.53), False, 0.36, 34), outer[1]], (8.03, 9.38, 8.53), edge)

    # The engine's cowl: a raked intake with a notched lip, a broad back, and a flat exhaust that ends short of the tail.
    wide = lambda x: sample([(-4.3, 0.82), (-3.2, 1.14), (-2.0, 1.42), (-0.6, 1.60), (0.6, 1.60), (1.76, 1.44), (2.67, 1.16)], x)[0]
    high = lambda x: sample([(-4.3, 0.23), (-3.2, 0.35), (-2.0, 0.47), (-1.0, 0.57), (0.0, 0.62), (1.0, 0.61), (1.76, 0.54), (2.67, 0.36)], x)[0]
    lip = lambda v: 1.76 + 0.91 * abs(v)
    power = lambda x: lerp(1.45, 0.50, k_ease((x - 0.2) / 1.7))
    cowl = dorsal(g, s, ucas_skin, wide, high, lip, power, -4.3, 0.05, skin, edge, seam)
    for y in (-0.5, -0.25, 0.0, 0.25, 0.5):
        g.box("Exhaust vane", P(-4.30, y, ucas_skin(-4.3, y, 1) + 0.085), (0.026, 0.0035, 0.034), "Burnt")
    k.tile(g, "Exhaust deck", top, [(-4.31, 0.84), (-4.60, 0.98), (-5.24, 0.92), (-5.72, 0.06), (-5.72, -0.06), (-5.24, -0.92), (-4.60, -0.98), (-4.31, -0.84)], "UcasDeck", 0.0024, m=9, step=0.12)
    seams(g, top, [[(lerp(-4.4, -5.2, i / 5), -0.85), (lerp(-4.4, -5.2, i / 5), 0.85)] for i in range(1, 5)] + [[(-4.4, y), (-5.25, y)] for y in (-0.45, 0, 0.45)], 0.0022, "Soot", 0.0032, 0.03)

    # The cowl's joints and hatches, in its own (x, across) terms.
    on = lambda x, v, gap: cowl(x, v, gap)
    bend = lambda x, a=0.93: [(x, lerp(-a, a, i / 30)) for i in range(31)]
    seams(g, on, [bend(x) for x in (0.95, -0.35, -1.75, -3.05)], 0.0030, seam)
    fasteners(g, on, [(x - 0.05, lerp(-0.88, 0.88, i / 30)) for x in (0.95, -0.35, -1.75, -3.05) for i in range(31)], 0.0019)
    seams(g, on, [[(1.4 if abs(v) < 0.5 else 1.9, v), (-4.2, v)] for v in (-0.66, 0.66)], 0.0022, seam)
    for x0, x1, v0, v1 in ((-0.25, 0.75, -0.17, 0.17), (-1.6, -0.5, -0.30, 0.30), (-2.9, -1.9, -0.28, 0.28), (-0.2, 0.7, 0.30, 0.58), (-0.2, 0.7, -0.58, -0.30), (-1.6, -0.5, 0.36, 0.60), (-1.6, -0.5, -0.60, -0.36), (-2.9, -1.9, 0.34, 0.60), (-2.9, -1.9, -0.60, -0.34)):
        hatch(g, on, x0, x1, v0, v1, seam, "Bolt", (6, 4), 0.12, 0.0024, r=0.0018)
    hexagon = [(0.62, 0.0), (0.42, 0.115), (-0.02, 0.115), (-0.20, 0.0), (-0.02, -0.115), (0.42, -0.115), (0.62, 0.0)]
    seams(g, on, [hexagon, [(1.05, 0.0), (0.62, 0.0)], [(1.05, -0.075), (1.05, 0.075)], [(0.90, -0.075), (0.90, 0.075)]], 0.0040, "Ice", 0.0024)
    for x, v, r in ((-1.80, 0.42, 0.012), (-1.80, -0.42, 0.012), (-0.42, 0.0, 0.010), (-3.3, 0.0, 0.014)):
        p, d = k.normal(on, x, v, 0.01, 0.01)
        g.tube("Service port", p - 0.003 * d, p + 0.0016 * d, r, "MissileBlack", n=24)
    for x, y in ((-3.45, 1.25), (-3.45, -1.25)):  # cooling scoops beside the exhaust
        k.tile(g, "Cooling scoop", top, [(x + 0.32, y), (x + 0.05, y + 0.16), (x - 0.30, y + 0.10), (x - 0.30, y - 0.10), (x + 0.05, y - 0.16)], "MissileBlack", 0.0026, m=4, step=0.1)
        seams(g, top, [[(x + 0.32, y), (x + 0.05, y + 0.16), (x - 0.30, y + 0.10), (x - 0.30, y - 0.10), (x + 0.05, y - 0.16), (x + 0.32, y)]], 0.0044, "Alloy", 0.0034)

    # Joints on the wings and the body, above.
    box = lambda *q: [(q[0], q[2]), (q[1], q[2]), (q[1], q[3]), (q[0], q[3]), (q[0], q[2])]
    for f in (1, -1):
        for surface in (top, under):
            hinge = lambda y: ucas_edges(y)[0] + (0.80 if y < 4.53 else 0.72)
            for a, b in ((1.55, 4.40), (4.75, 7.55)):  # elevons, inner and outer
                seams(g, surface, [mirror([(hinge(lerp(a, b, i / 10)), lerp(a, b, i / 10)) for i in range(11)], f)] + [mirror([(hinge(y), y), (ucas_edges(y)[0] + 0.03, y)], f) for y in (a, b)], 0.0056, dark, 0.0024, 0.05)
                for y in (lerp(a, b, 0.33), lerp(a, b, 0.66)):
                    seams(g, surface, [mirror([(hinge(y), y), (ucas_edges(y)[0] + 0.40, y)], f)], 0.0026, seam, 0.0022)
            seams(g, surface, [mirror([(ucas_edges(4.53)[1] - 0.02, 4.53), (ucas_edges(4.53)[0] + 0.02, 4.53)], f)], 0.0060, dark, 0.0026, 0.05)  # where the wings fold
            fasteners(g, surface, [(lerp(-1.0, -3.2, i / 26), f * (4.53 + e)) for i in range(27) for e in (0.07, -0.07)], 0.0019, "Bolt", 0.0024)
            seams(g, surface, [mirror([(ucas_edges(y)[1] - 0.95, y) for y in (4.75, 6.0, 7.2, 8.0)], f)] + [mirror([(ucas_edges(y)[1] - 0.42, y), (hinge(y) if y < 7.6 else ucas_edges(y)[0] + 0.36, y)], f) for y in (5.7, 6.7, 7.7)], 0.0022, seam, 0.0020, 0.05)
            fasteners(g, surface, [(ucas_edges(y)[1] - 1.01, f * y) for y in (4.75 + 0.085 * i for i in range(38))], 0.0016, "Bolt", 0.0022)
        for q in (box(-2.6, -1.9, 2.1, 2.75), box(-1.6, -0.9, 2.45, 3.1), box(-0.6, 0.3, 3.05, 3.65), box(-2.5, -1.8, 3.1, 3.8), box(-1.4, -0.8, 3.4, 4.0)):
            seams(g, top, [mirror(q, f)], 0.0028, seam, 0.0020)
            (x0, y0), (x1, _), (_, y1) = q[0], q[1], q[2]
            fasteners(g, top, [(lerp(x0 + 0.06, x1 - 0.06, i / 7), f * y) for i in range(8) for y in (y0 + 0.06, y1 - 0.06)] + [(x, f * lerp(y0 + 0.06, y1 - 0.06, i / 6)) for i in range(1, 6) for x in (x0 + 0.06, x1 - 0.06)], 0.0017, "Bolt", 0.0020)
        seams(g, top, [mirror([(-2.75, 1.75), (-3.1, 2.6), (-2.9, 3.6), (-2.85, 4.45)], f)], 0.0030, seam, 0.0020)
        c = P(*(lambda x, y: (x, f * y, 0))(ucas_edges(9.0)[1] - 0.25, 9.0)) + Vector((0, 0, top(ucas_edges(9.0)[1] - 0.25, f * 9.0)[2]))
        g.ball("Tip light", c, (0.020, 0.008, 0.005), "Red" if f > 0 else "Jade", 16, 8)
        for i in range(6):
            y = 5.4 + 0.42 * i
            c = Vector((ucas_edges(y)[0] * s + 0.004, f * y * s, 0.0))
            g.tube("Static wick", c, c + Vector((-0.032, 0, 0)), 0.0012, "Seal", 0.0007, 6)
        # The dark triangle that warns of the intake, and small sensor windows along the leading edge.
        seams(g, top, [mirror([(3.25, 1.35), (2.55, 1.75), (2.45, 1.35), (3.25, 1.35)], f)], 0.0060, dark, 0.0024)
        for y in (3.0, 4.2):
            x = ucas_edges(y)[1] - 0.75
            k.tile(g, "Flush aperture", top, mirror([(x + 0.12, y - 0.10), (x - 0.02, y + 0.10), (x - 0.14, y + 0.10), (x, y - 0.10)], f), dark, 0.0024, m=3, step=0.1)
    # Names and numbers read from each side, with their tops towards the spine.
    def label(text, x, y, wide_, f, paint="UcasText", surface=top, up=1):
        at = lambda a, b: surface(x - f * up * a / s, f * (y - b / s), 0.0030)
        outward(k.letters(g, text, wide_, at, paint), Vector((0, 0, up)))
    for f in (1, -1):
        label("NAVY", -0.95, 1.90, 0.230, f)
        label("501", 1.55, 2.05, 0.150, f)
        label("501", -3.60, 6.15, 0.125, f)
        label("DANGER", 2.92, 1.18, 0.090, f, "Red")
        label("NO STEP", -2.72, 3.4, 0.080, f, "Red")
        label("X-47B", -3.05, 5.35, 0.110, f)
    star = lambda x, y, surface=top, up=1: (lambda a, b, gap: surface(x + b / s, y - up * a / s, gap))
    insignia(g, star(0.15, 2.52), 0.058, "UcasText", skin)
    insignia(g, star(-3.35, 7.15), 0.055, "UcasText", skin)
    outward(k.letters(g, "NG", 0.150, lambda a, b: top(-3.45 + b / s, -7.15 - a / s, 0.0030), "UcasText"), Vector((0, 0, 1)))

    # Underneath: wells for the gear, the shut weapon bays, the hook, hatches and aerials.
    nose_bay = [(1.55, -0.35), (4.05, -0.35), (4.05, 0.35), (1.55, 0.35)]
    k.well(g, shell, [(x * s, y * s) for x, y in nose_bay], -2 * s, -0.02 * s)
    shut(g, under, nose_bay, "UcasBelly", dark, [[(1.55, 0), (4.05, 0)]])
    for f in (1, -1):
        main_bay = [(x, f * y) for x, y in ((-1.80, 1.86), (0.55, 1.86), (0.90, 2.15), (0.55, 2.60), (-1.80, 2.60))]
        k.well(g, shell, [(x * s, y * s) for x, y in main_bay], -2 * s, -0.10 * s)
        shut(g, under, main_bay, "UcasBelly", dark, [[(-1.80, f * 2.15), (0.90, f * 2.15)]])
        for y0, y1 in ((0.64, 1.68),):
            tooth = lambda i: 0.13 if i % 2 else 0.0
            ends = [lerp(y0, y1, i / 8) for i in range(9)]
            rear = [(-2.60 + tooth(i), f * y) for i, y in enumerate(ends)]
            fore = [(2.25 - tooth(i), f * y) for i, y in enumerate(ends)]
            seams(g, under, [rear, fore, [rear[0], fore[0]], [rear[-1], fore[-1]], [rear[4], fore[4]]], 0.0050, dark, 0.0018)
            for y, d in ((y0, 1), (y1, -1)):
                fasteners(g, under, [(lerp(-2.35, 2.0, i / 34), f * (y + d * 0.06)) for i in range(35)], 0.0020, "Bolt", 0.0018)
                for i in range(6):
                    g.ball("Hinge cover", under(lerp(-2.1, 1.8, i / 5), f * y), (0.030, 0.0055, 0.0045), "UcasBelly", 16, 8)
            fasteners(g, under, [(lerp(-2.35, 2.0, i / 34), f * ((y0 + y1) / 2 + dy)) for i in range(35) for dy in (-0.05, 0.05)], 0.0017, "Bolt", 0.0018)
        for q in (box(-2.9, -2.2, 1.95, 2.6), box(1.1, 1.75, 1.85, 2.4), box(-0.9, -0.2, 2.8, 3.4), box(-2.2, -1.5, 3.0, 3.6), box(2.45, 3.1, 0.55, 1.2), box(-3.5, -2.9, 0.6, 1.3)):
            seams(g, under, [mirror(q, f)], 0.0028, seam, 0.0016)
            (x0, y0), (x1, _), (_, y1) = q[0], q[1], q[2]
            fasteners(g, under, [(lerp(x0 + 0.06, x1 - 0.06, i / 7), f * y) for i in range(8) for y in (y0 + 0.06, y1 - 0.06)], 0.0017, "Bolt", 0.0018)
        for x, y in ((3.15, 0.75), (-2.75, 0.45), (1.9, 1.95)):
            c = Vector(under(x, f * y))
            g.tube("Drain mast", c, c + Vector((-0.010, 0, -0.014)), 0.0024, "Alloy", 0.0018, 8)
        label("NAVY", -1.3, 3.55, 0.170, f, surface=under, up=-1)
        for y in (2.4, 3.6, 5.3, 6.6):  # elevon actuator humps
            x = ucas_edges(y)[0] + 0.82
            z = ucas_skin(x, y, -1) * s
            Hull(g, "Elevon actuator", [(x * s + 0.070 * t, 0.012 * r, 0.012 * r, 0.012 * r, z, 1, 1) for t, r in ((-1.0, 0.1), (-0.6, 0.8), (0.0, 1.0), (0.6, 0.7), (1.0, 0.1))], "UcasBelly", 3, 16, f * y * s)
    seams(g, under, [box(-2.55, 1.2, -0.55, 0.55)], 0.0032, seam, 0.0016)
    for x, y, r in ((-0.35, 0.18, 0.032), (0.18, -0.20, 0.032), (1.32, 0.0, 0.022)):
        c = Vector(under(x, y))
        g.tube("Antenna base", c + Vector((0, 0, 0.003)), c - Vector((0, 0, 0.003)), r, "Pewter", n=30)
        g.ball("Antenna dome", c - Vector((0, 0, 0.002)), (r * 0.86, r * 0.86, r * 0.42), "UcasGrey", 26, 10)
    for x, y in ((-1.2, 0.0), (-1.95, 0.0)):
        c = under(x, y)
        blade(g, c[0], c[1], c[2] + 0.001, 0.036, 0.030, "UcasGrey", 0.4, False)
    # The arresting hook lies in its slot under the tail, in its barber stripes.
    k.tile(g, "Hook slot", under, [(-2.75, 0.17), (-4.95, 0.10), (-4.95, -0.10), (-2.75, -0.17)], dark, 0.0014, (0, 0, -1), 4, 0.1)
    a, b = Vector(under(-2.95, 0)) - Vector((0, 0, 0.012)), Vector(under(-4.85, 0)) - Vector((0, 0, 0.022))
    for i in range(12):
        g.tube("Hook shank", a.lerp(b, i / 12), a.lerp(b, (i + 1) / 12), 0.0088, "Ice" if i % 2 else "MissileBlack", 0.0086, 16)
    g.box("Hook pivot", a, (0.050, 0.046, 0.020), "BatWhite", 0.004)
    g.line("Hook point", k.curve([b + Vector((0.004, 0, 0)), b + Vector((-0.026, 0, -0.004)), b + Vector((-0.040, 0, -0.018)), b + Vector((-0.028, 0, -0.030))], 4), 0.0095, "Steel", 14)
    g.box("Hook shoe", b + Vector((-0.024, 0, -0.024)), (0.026, 0.034, 0.014), "Steel", 0.004)

    # Carrier landing gear: twin nosewheels with a launch bar, tall main legs, white wells and red-edged doors.
    top_n, hub_n = P(2.95, 0, -0.35), P(3.00, 0, -1.71)
    leg(g, top_n, hub_n, 0.0555, 0.036, twin=0.046, braces=((P(1.80, 0.16, -0.40), 0.72), (P(1.80, -0.16, -0.40), 0.72)), thick=1.45, lamp=True)
    for f in (1, -1):  # the launch bar's two arms and its head
        with g.gear():
            g.line("Launch bar", [hub_n + Vector((0.010, f * 0.016, 0.050)), hub_n + Vector((0.062, f * 0.012, 0.012)), hub_n + Vector((0.088, 0, -0.004))], 0.0042, "BatWhite", 10)
        door(g, under(1.60, f * 0.35), under(4.0, f * 0.35), (0, f * 0.030, -0.092), "UcasBelly", -f, 7, 0.0034)
        edge_rim = [Vector(under(x, f * 0.35)) + Vector((0, f * 0.030, -0.092)) for x in (1.60, 4.0)]
        with g.gear():
            g.tube("Door edge", *edge_rim, 0.0036, "DoorEdge", n=8)
        g.line("Bay pipe", [P(1.6, f * 0.26, -0.10), P(2.8, f * 0.28, -0.08), P(4.0, f * 0.26, -0.10)], 0.0022, "Alloy" if f > 0 else "Wire", 6)
    for x in (1.9, 2.4, 3.5):
        g.box("Bay frame", P(x, 0, -0.12), (0.006, 0.140, 0.030), "BayRib")
    with g.gear():
        g.box("Launch bar head", hub_n + Vector((0.092, 0, -0.005)), (0.016, 0.030, 0.012), "Steel", 0.003)
        for i, paint in enumerate(("Red", "Caution", "Jade")):  # lights that tell the deck crew the approach
            g.tube("Approach light", hub_n + Vector((0.016, 0.022 - 0.0, 0.175 - 0.016 * i)), hub_n + Vector((0.024, 0.022, 0.175 - 0.016 * i)), 0.0062, paint, n=14)
    for f in (1, -1):
        leg(g, P(-0.85, f * 2.18, -0.28), P(-1.28, f * 2.62, -1.58), 0.082, 0.056, side=f, braces=((P(0.35, f * 2.10, -0.30), 0.74), (P(-1.65, f * 2.05, -0.30), 0.45), (P(-0.8, f * 1.90, -0.42), 0.62)), thick=1.7, spokes=8)
        door(g, under(-1.75, f * 1.86), under(0.50, f * 1.86), (0, -f * 0.045, -0.105), "UcasBelly", f, 6, 0.0034)
        door(g, under(-1.75, f * 2.60), under(0.50, f * 2.60), (0, f * 0.075, -0.075), "UcasBelly", -f, 6, 0.0034)
        for y, out in ((1.86, Vector((0, -f * 0.045, -0.105))), (2.60, Vector((0, f * 0.075, -0.075)))):
            with g.gear():
                g.tube("Door edge", Vector(under(-1.75, f * y)) + out, Vector(under(0.50, f * y)) + out, 0.0036, "DoorEdge", n=8)
        for x in (-1.4, -0.3, 0.3):
            g.box("Bay frame", P(x, f * 2.23, -0.18), (0.006, 0.150, 0.030), "BayRib")
        for i in range(3):
            g.line("Bay pipe", [P(-1.7, f * (1.98 + 0.20 * i), -0.17), P(-0.6, f * (2.02 + 0.18 * i), -0.15), P(0.5, f * (1.98 + 0.18 * i), -0.17)], 0.0022, ("Alloy", "Wire", "Hose")[i], 6)
    g.tube("Air-data boom", P(5.72, 0, 0.0), P(6.35, 0, 0.0), 0.0060, "Ice", 0.0030, 12)
    k.quiet(g)


# The nEUROn's half planform in metres, measured from a published plan view: (distance from the middle, edge).
NEURON_FRONT = [(0.0, 5.10), (6.25, -4.14)]
NEURON_REAR = [(0.0, -4.40), (2.24, -2.58), (5.17, -5.09), (6.25, -4.20)]


def neuron_edges(y):
    y = min(abs(y), 6.25)
    return tuple(sample(edge, y)[0] for edge in (NEURON_REAR, NEURON_FRONT))


def neuron_skin(x, y, side):
    """Height in metres of the upper (1) or lower (-1) skin, without the engine's cowl: a thin wing swelling into a keel."""
    d = abs(y)
    rear, front = neuron_edges(d)
    t = max(0.0, min(1.0, (x - rear) / max(front - rear, 1e-6)))
    edge = (4 * t * (1 - t)) ** 0.62
    thick = sample([(0, 0.25), (1.6, 0.25), (2.24, 0.235), (3.6, 0.185), (5.17, 0.12), (6.0, 0.06), (6.25, 0.012)], d)[0]
    if side > 0:
        swell = sample([(-4.4, 0.0), (-3.8, 0.04), (-2.6, 0.13), (-1.0, 0.24), (0.8, 0.28), (2.0, 0.26), (3.0, 0.17), (3.8, 0.07), (4.6, 0.01), (5.1, 0.0)], x)[0]
        return edge * thick + swell * math.exp(-((d / 1.55) ** 3))
    depth = sample([(-4.4, 0.0), (-3.7, 0.04), (-2.8, 0.14), (-1.6, 0.25), (0.0, 0.29), (1.6, 0.28), (2.8, 0.22), (3.8, 0.11), (4.6, 0.02), (5.1, 0.0)], x)[0]
    return -edge * thick * 0.75 - depth * math.exp(-((d / 2.1) ** 4)) * min(1.0, edge * 1.6)


def neuron(g):
    s = 3.98 / 12.5
    skin, belly, edge, seam, dark, mark = "NeuSkin", "NeuBelly", "NeuEdge", "NeuSeam", "NeuDark", "NeuMark"
    P = lambda x, y, z: Vector((x, y, z)) * s
    corners = [2.24, 5.17, 6.25]
    half = sorted([v for v in [0.075 * i for i in range(34)] + [2.60 + 0.15 * i for i in range(25)] if min(abs(v - c) for c in corners) > 0.05] + corners)
    shell, top, under = blended(g, s, half, neuron_edges, neuron_skin, skin, belly)
    mirror = lambda path, f: [(x, f * y) for x, y in path]
    for surface, up in ((top, 1), (under, -1)):
        edge_bands(g, surface, up, neuron_edges, [((0.0, 5.60), True, 0.30, 60), ((0.62 if up > 0 else 0.0, 2.24), False, 0.22, 20), ((2.24, 5.17), False, 0.22, 26)], (5.17, 6.23, 5.60), edge)

    # The back: a hood over the intake with a notched lip, then a long hump down to a slot of an exhaust.
    wide = lambda x: sample([(-3.80, 0.50), (-3.10, 0.92), (-1.90, 1.42), (-0.40, 1.72), (0.90, 1.66), (2.10, 1.28), (3.00, 0.84), (3.65, 0.66)], x)[0]
    high = lambda x: sample([(-3.80, 0.15), (-3.10, 0.27), (-1.90, 0.47), (-0.40, 0.65), (0.90, 0.71), (2.10, 0.66), (2.80, 0.56), (3.20, 0.49), (3.65, 0.43)], x)[0]
    lip = lambda v: lerp(3.55, 3.16, abs(v) / 0.52) if abs(v) < 0.52 else lerp(3.16, 3.62, (abs(v) - 0.52) / 0.48)
    cowl = dorsal(g, s, neuron_skin, wide, high, lip, lambda x: lerp(1.85, 0.58, k_ease((x - 1.4) / 1.8)), -3.80, 1.10, skin, edge, seam)
    crest = lambda x, y, gap: cowl(x, y / wide(x), gap)
    for y in (-0.30, -0.10, 0.10, 0.30):
        g.box("Exhaust vane", P(-3.79, y, neuron_skin(-3.8, y, 1) + 0.060), (0.026, 0.0030, 0.030), "Burnt")
    k.tile(g, "Exhaust deck", top, [(-3.81, 0.50), (-3.97, 0.47), (-4.34, 0.05), (-4.34, -0.05), (-3.97, -0.47), (-3.81, -0.50)], "UcasDeck", 0.0022, m=7, step=0.1)
    seams(g, top, [[(x, -w), (x, w)] for x, w in ((-3.92, 0.46), (-4.04, 0.36), (-4.16, 0.23))] + [[(-3.84, y), (-4.10, y)] for y in (-0.22, 0, 0.22)], 0.0020, "Soot", 0.0030, 0.03)

    # Joints and hatches on the hump, in (x, across) terms.
    bend = lambda x, a=0.93: [(x, lerp(-a, a, i / 30)) for i in range(31)]
    joins = (2.35, 1.15, -0.15, -1.45, -2.70)
    seams(g, cowl, [bend(x) for x in joins], 0.0030, seam)
    fasteners(g, cowl, [(x - 0.05, lerp(-0.88, 0.88, i / 34)) for x in joins for i in range(35)], 0.0018)
    seams(g, cowl, [[(2.7, v), (-3.6, v)] for v in (-0.62, 0.62)], 0.0022, seam)
    for x0, x1, v0, v1 in ((1.30, 2.15, -0.34, -0.10), (-1.30, -0.35, 0.28, 0.54), (-1.30, -0.35, -0.54, -0.28), (-2.55, -1.65, -0.24, 0.24), (0.05, 0.95, 0.36, 0.56), (0.05, 0.95, -0.56, -0.36), (-3.45, -2.90, -0.30, 0.30)):
        hatch(g, cowl, x0, x1, v0, v1, seam, "Bolt", (7, 4), 0.12, 0.0024, r=0.0018)
    # The formation markings that its chase aircraft read: a comb of bars, a framed honeycomb and two open hexagons.
    ring = lambda x, y, r, n=6: [(x + r * cos(i * tau / n), y + r * sin(i * tau / n)) for i in range(n + 1)]
    paint_line = lambda surface, paths, width=0.0105: seams(g, surface, paths, width, mark, 0.0024, 0.03, "White marking")
    paint_line(crest, [[(2.42, -0.42), (1.55, -0.62), (1.55, 0.62), (2.42, 0.42)], [(2.42, -0.42), (2.42, 0.42)], [(2.12, -0.49), (2.12, 0.49)]])
    paint_line(crest, [[(0.38, -0.46), (-0.52, -0.46), (-0.52, 0.46), (0.38, 0.46), (0.38, -0.46)], ring(-1.12, 0, 0.36), ring(-2.28, 0, 0.27)])
    for a, b in ((0.0, 0.0), (0.0, 0.30), (0.0, -0.30), (0.26, 0.15), (0.26, -0.15), (-0.26, 0.15), (-0.26, -0.15)):
        k.tile(g, "Honeycomb cell", crest, ring(-0.07 + a, b, 0.150)[:6], mark, 0.0024, m=3, step=0.1)
    k.tile(g, "Yellow panel", crest, [(-1.78, 0.02), (-1.78, 0.22), (-1.98, 0.22), (-1.98, 0.02)], "NeuOrange", 0.0026, m=3, step=0.1)
    c = crest(-1.52, 0, 0)
    blade(g, c[0], c[1], c[2] - 0.001, 0.036, 0.030, "NeuOrange", 0.5)
    for x, y in ((2.75, 0.0), (0.72, 0.0), (-1.98, -0.20), (-3.0, 0.0)):
        q, n = k.normal(crest, x, y, 0.01, 0.01)
        g.tube("Flush aerial", q - 0.003 * n, q + 0.0018 * n, 0.0165, "BatWhite", n=28)
        g.tube("Aerial seat", q - 0.003 * n, q + 0.0012 * n, 0.0195, seam, n=28)
    for x, v in ((1.72, 0.55), (1.72, -0.55), (-0.62, 0.0), (-2.62, 0.45), (-2.62, -0.45)):
        q, n = k.normal(cowl, x, v, 0.01, 0.01)
        g.tube("Service port", q - 0.003 * n, q + 0.0016 * n, 0.0095, "MissileBlack", n=22)

    box = lambda *q: [(q[0], q[2]), (q[1], q[2]), (q[1], q[3]), (q[0], q[3]), (q[0], q[2])]
    hinge = lambda y: -1.72 - 0.907 * (y - 2.24)
    def label(text, x, y, width, f, paint=dark, surface=top, up=1):
        outward(k.letters(g, text, width, lambda a, b: surface(x - f * up * a / s, f * (y - b / s), 0.0030), paint), Vector((0, 0, up)))
    for f in (1, -1):
        for surface in (top, under):
            for a, b in ((2.42, 3.86), (3.92, 5.30)):  # elevons, inner and outer
                seams(g, surface, [mirror([(hinge(lerp(a, b, i / 8)), lerp(a, b, i / 8)) for i in range(9)], f)] + [mirror([(hinge(y), y), (neuron_edges(y)[0] + 0.02, y)], f) for y in (a, b)], 0.0056, dark, 0.0024, 0.05)
                fasteners(g, surface, [(hinge(y) - 0.07, f * y) for y in (lerp(a + 0.06, b - 0.06, i / 15) for i in range(16))], 0.0017, "Bolt", 0.0022)
            # The dark slot where the outer wing joins the body.
            seams(g, surface, [mirror([(1.10, 2.29), (-2.42, 2.29)], f)], 0.0200, dark, 0.0020, 0.05, "Wing joint")
            fasteners(g, surface, [(lerp(1.0, -2.35, i / 30), f * (2.29 + e)) for i in range(31) for e in (0.09, -0.09)], 0.0018, "Bolt", 0.0024)
            front = lambda y: neuron_edges(y)[1]
            seams(g, surface, [mirror([(front(y) - 0.62, y) for y in (2.40, 3.4, 4.4, 5.2)], f)] + [mirror([(front(y) - 0.34, y), (hinge(y) + 0.02, y)], f) for y in (3.10, 3.86, 4.62)], 0.0022, seam, 0.0020, 0.05)
            fasteners(g, surface, [(front(y) - 0.67, f * y) for y in (2.45 + 0.085 * i for i in range(33))], 0.0015, "Bolt", 0.0020)
        # White bars along the hinges with a hook at the tip, and boxes that mark where to lift the wing.
        paint_line(top, [mirror([(hinge(y) + 0.10, y) for y in (2.40, 3.3, 4.2, 5.46)] + [(hinge(5.46) + 0.42, 5.62), (hinge(5.46) + 0.30, 5.76)], f)], 0.0125)
        for y in (3.42, 4.86):
            x = hinge(y) + 0.46
            paint_line(top, [mirror([(x + 0.15, y - 0.10), (x + 0.02, y + 0.16), (x - 0.15, y + 0.10), (x - 0.02, y - 0.16), (x + 0.15, y - 0.10)], f)], 0.0090)
        paint_line(top, [mirror([(1.92, 1.92), (1.55, 1.92), (1.40, 2.12)], f), mirror([(4.18, 0.34), (3.70, 0.66), (3.62, 0.52)], f)], 0.0070)
        for x, y in ((2.62, 1.30), (2.30, 1.52)):  # round blue tracking targets
            at = lambda a, b, gap, x=x, y=y: top(x + a / s, f * y + b / s, gap)
            k.disc(g, at, 0.0215, "NeuBlue", 0.0020)
            for quarter in (0, pi):
                fan = [at(0, 0, 0.0028)] + [at(0.0200 * cos(quarter + i * pi / 16), 0.0200 * sin(quarter + i * pi / 16), 0.0028) for i in range(9)]
                outward(g.mesh("Target quarter", fan, [(0, i, i + 1) for i in range(1, 9)], mark), Vector((0, 0, 1)))["flat"] = True
        for q in (box(0.10, 0.80, 1.86, 2.14), box(-1.60, -0.95, 1.72, 2.10), box(-0.62, -0.05, 2.56, 2.98), box(-1.55, -1.00, 2.75, 3.20)):
            seams(g, top, [mirror(q, f)], 0.0026, seam, 0.0020)
            (x0, y0), (x1, _), (_, y1) = q[0], q[1], q[2]
            fasteners(g, top, [(lerp(x0 + 0.05, x1 - 0.05, i / 6), f * y) for i in range(7) for y in (y0 + 0.05, y1 - 0.05)], 0.0016, "Bolt", 0.0020)
        # The partners' names run along the hump, each side the right way up.
        side = lambda x, a, b, f=f: cowl(x - f * a / s, f * (0.66 - b / s / 1.5), 0.0026)
        for text, x, width in (("DASSAULT", 1.62, 0.115), ("SAAB", 0.86, 0.060), ("ALENIA", 0.30, 0.076), ("CASA", -0.26, 0.058), ("HAI", -0.74, 0.040), ("RUAG", -1.22, 0.058), ("THALES", -1.82, 0.076)):
            outward(k.letters(g, text, width, lambda a, b, x=x: side(x, a, b), "NeuBlue"), Vector((0, f * 0.7, 0.7)))
        delta = [(2.52, 0.50), (2.26, 0.42), (2.26, 0.60)]
        k.tile(g, "Maker's delta", lambda x, v, gap: cowl(x, f * v, gap), delta, dark, 0.0024, (0, f * 0.7, 0.7), 4, 0.08)
        label("NO STEP", -2.05, 3.05, 0.070, f, "Red")
        label("DANGER", 3.55, 0.92, 0.070, f, "Red")
        c = Vector(top(neuron_edges(6.05)[1] - 0.10, f * 6.05))
        g.ball("Tip light", c, (0.020, 0.007, 0.0045), "Red" if f > 0 else "Jade", 16, 8)
        for i in range(5):
            y = 3.2 + 0.42 * i
            c = Vector((neuron_edges(y)[0] * s + 0.004, f * y * s, 0.0))
            g.tube("Static wick", c, c + Vector((-0.030, 0, 0)), 0.0012, "Seal", 0.0007, 6)

    # Underneath: wells for the gear, the shut bays between them, hatches, windows and aerials.
    nose_bay = [(2.12, -0.24), (2.24, -0.34), (3.92, -0.34), (4.02, -0.24), (4.02, 0.24), (3.92, 0.34), (2.24, 0.34), (2.12, 0.24)]
    k.well(g, shell, [(x * s, y * s) for x, y in nose_bay], -2 * s, 0.02 * s)
    shut(g, under, nose_bay, belly, dark)
    for f in (1, -1):
        main_bay = [(x, f * y) for x, y in ((-0.98, 1.60), (-0.74, 1.30), (0.76, 1.30), (0.98, 1.60), (0.76, 1.92), (-0.74, 1.92))]
        k.well(g, shell, [(x * s, y * s) for x, y in main_bay], -2 * s, 0.03 * s)
        shut(g, under, main_bay, belly, dark)
        # The long bay doors stay shut: they meet beside the keel, their ends in sawteeth.
        tooth = lambda i: 0.14 if i % 2 else 0.0
        ends = [lerp(0.26, 1.02, i / 6) for i in range(7)]
        rear, fore = [(-2.05 + tooth(i), f * y) for i, y in enumerate(ends)], [(1.60 - tooth(i), f * y) for i, y in enumerate(ends)]
        seams(g, under, [rear, fore, [rear[0], fore[0]], [rear[-1], fore[-1]], [rear[3], fore[3]]], 0.0048, dark, 0.0018)
        for y, d in ((0.26, 1), (1.02, -1), (0.64, 1), (0.64, -1)):
            fasteners(g, under, [(lerp(-1.82, 1.38, i / 34), f * (y + d * 0.05)) for i in range(35)], 0.0018, "Bolt", 0.0018)
        for i in range(5):
            g.ball("Hinge cover", under(lerp(-1.65, 1.20, i / 4), f * 1.06), (0.030, 0.0055, 0.0045), belly, 16, 8)
        hexagon = lambda x, y, a, b: [(x + a, y), (x + a * 0.5, y + b), (x - a * 0.5, y + b), (x - a, y), (x - a * 0.5, y - b), (x + a * 0.5, y - b), (x + a, y)]
        for q in (hexagon(-1.45, 1.62, 0.36, 0.22), hexagon(1.70, 1.20, 0.34, 0.20), hexagon(-2.60, 0.62, 0.34, 0.22), hexagon(-0.45, 2.72, 0.36, 0.20), hexagon(-1.75, 2.90, 0.30, 0.18)):
            seams(g, under, [mirror(q, f)], 0.0030, seam, 0.0016)
            x, y = (q[0][0] + q[3][0]) / 2, q[0][1]
            fasteners(g, under, [(x + (a - x) * 0.82, f * (y + (b - y) * 0.82)) for (a, b), (c, d) in zip(q, q[1:]) for a, b in ((a, b), ((a + c) / 2, (b + d) / 2))], 0.0016, "Bolt", 0.0018)
        label("F-ZWLO", -0.72, 3.62, 0.170, f, surface=under, up=-1)
        for y in (2.75, 3.55, 4.25, 4.95):  # elevon actuator humps
            x = hinge(y) + 0.02
            Hull(g, "Elevon actuator", [(x * s + 0.060 * t, 0.010 * r, 0.010 * r, 0.010 * r, neuron_skin(x, y, -1) * s, 1, 1) for t, r in ((-1.0, 0.1), (-0.6, 0.8), (0.0, 1.0), (0.6, 0.7), (1.0, 0.1))], belly, 3, 16, f * y * s)
        for x, y in ((2.55, 0.62), (-2.35, 0.30), (1.15, 1.55)):
            c = Vector(under(x, f * y))
            g.tube("Drain mast", c, c + Vector((-0.010, 0, -0.014)), 0.0024, "Alloy", 0.0018, 8)
    seams(g, under, [box(-2.35, 1.90, -0.20, 0.20)], 0.0030, seam, 0.0016)
    # Its infrared eye sits off-centre behind the nose, under faceted glass.
    eye = [(3.10, 0.78), (2.92, 0.98), (2.58, 0.98), (2.40, 0.78), (2.58, 0.58), (2.92, 0.58)]
    k.tile(g, "Window frame", under, [(2.75 + (x - 2.75) * 1.16, 0.78 + (y - 0.78) * 1.20) for x, y in eye], dark, 0.0016, (0, 0, -1), 4, 0.1)
    k.tile(g, "Sensor window", under, eye, "Cobalt", 0.0026, (0, 0, -1), 4, 0.1)
    seams(g, under, [[(2.75, 0.58), (2.75, 0.98)], [(3.10, 0.78), (2.40, 0.78)]], 0.0022, dark, 0.0032)
    for x, y, r in ((0.95, 0.0, 0.026), (-0.30, 0.0, 0.026), (-1.40, 0.0, 0.020)):
        c = Vector(under(x, y))
        g.tube("Antenna base", c + Vector((0, 0, 0.003)), c - Vector((0, 0, 0.003)), r, "Pewter", n=30)
        g.ball("Antenna dome", c - Vector((0, 0, 0.002)), (r * 0.86, r * 0.86, r * 0.42), skin, 26, 10)
    for x in (1.45, 0.35, -2.0):
        c = under(x, 0)
        blade(g, c[0], c[1], c[2] + 0.001, 0.034, 0.028, skin, 0.4, False)

    # Twin nosewheels behind one deep door; single main wheels that swing forward beside doors bearing the partners' flags.
    leg(g, P(3.42, 0, -0.02), P(3.72, 0, -1.66), 0.190 * s, 0.115 * s, twin=0.145 * s, braces=((P(2.50, 0.13, -0.04), 0.66), (P(2.50, -0.13, -0.04), 0.66)), thick=1.25, lamp=True)
    door(g, under(2.24, -0.34), under(3.90, -0.34), (0, -0.018, -0.160), belly, 1, 6, 0.0034)
    door(g, under(3.45, 0.34), under(3.90, 0.34), (0, 0.022, -0.060), belly, -1, 2, 0.0034)
    for f in (1, -1):
        leg(g, P(-0.62, f * 1.58, -0.04), P(-0.40, f * 1.78, -1.72), 0.300 * s, 0.200 * s, side=f, braces=((P(0.55, f * 1.52, -0.05), 0.60), (P(-0.55, f * 1.34, -0.10), 0.48)), thick=1.55, spokes=8)
        a, b, out = Vector(under(-0.72, f * 1.92)), Vector(under(0.74, f * 1.92)), Vector((0, f * 0.030, -0.158))
        door(g, a, b, out, belly, -f, 5, 0.0034)
        door(g, under(-0.72, f * 1.30), under(0.74, f * 1.30), (0, -f * 0.034, -0.070), belly, f, 5, 0.0034)
        inner = Vector((0, -f * 0.0105, 0))  # what is painted on the door's inside, clear of its ribs
        inside = lambda u, v: a.lerp(b, u) + out * v + inner
        with g.gear():
            outward(k.letters(g, "F-ZWLO", 0.170, lambda p, q: inside(0.36 + f * p / (b - a).length, 0.48 - q / out.length), dark), Vector((0, -f, 0)))
            for i, paints in enumerate((("NeuBlue", mark, "Red"), ("NeuGreen", mark, "Red"), ("NeuBlue", "NeuOrange", "NeuBlue"), ("Red", "NeuOrange", "Red"), ("NeuBlue", mark, "NeuBlue"), ("Red", mark, "Red"))):
                u0, v0 = 0.66 + 0.10 * (i % 3), 0.24 + 0.34 * (i // 3)
                for j, paint in enumerate(paints):
                    u, w = u0 + 0.027 * (j if f > 0 else 2 - j), 0.026
                    outward(g.mesh("Partner flag", [inside(u, v0), inside(u + w, v0), inside(u + w, v0 + 0.22), inside(u, v0 + 0.22)], [(0, 1, 2, 3)], paint), Vector((0, -f, 0)))
        for x in (-0.5, 0.1, 0.6):
            g.box("Bay frame", P(x, f * 1.61, 0.0), (0.006, 0.170, 0.026), "BayRib")
        for i in range(3):
            g.line("Bay pipe", [P(-0.7, f * (1.42 + 0.18 * i), 0.0), P(0.0, f * (1.44 + 0.17 * i), 0.01), P(0.7, f * (1.42 + 0.18 * i), 0.0)], 0.0022, ("Alloy", "Wire", "Hose")[i], 6)
        g.line("Bay pipe", [P(2.3, f * 0.22, -0.01), P(3.0, f * 0.24, 0.0), P(3.85, f * 0.22, -0.01)], 0.0020, "Alloy" if f > 0 else "Wire", 6)
    for x in (2.6, 3.1, 3.7):
        g.box("Bay frame", P(x, 0, -0.01), (0.006, 0.190, 0.026), "BayRib")

    # The long flight-test boom on its nose.
    tip = P(5.02, 0, 0.0)
    g.tube("Boom root", tip, tip + Vector((0.050, 0, 0)), 0.0115, "BatWhite", 0.0078, 24)
    probe(g, tip + Vector((0.040, 0, 0)), P(6.48, 0, 0.0), 0.0066, "BatWhite", 0.80)
    k.quiet(g)


def sample_y(wing, up):
    """The span at which a canted tail has risen `up` from its root."""
    y0, y1 = wing.rows[0][0], wing.rows[-1][0]
    z0 = wing.rows[0][3]
    return y0 + max(0.0, min(1.0, up / (wing.rows[-1][3] - z0))) * (y1 - y0)


EXHIBITS = {
    "rq4b": ("RQ-4B", global_hawk),
    "avenger": ("Avenger", avenger),
    "x47b": ("X-47B", x47b),
    "neuron": ("nEUROn", neuron),
}
