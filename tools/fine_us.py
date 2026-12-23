"""Detailed builders for the MQ-1B Predator, the MQ-8B and MQ-8C Fire Scouts, Ghost-X and LUCAS.

Measured in metres from dimensioned drawings and photographs, then scaled to hangar units. Like the rest of the fleet they
carry nothing: exterior art only.
"""

from math import cos, pi, sin

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import DOWN, Hull, blade, both_sides, door, drawn, fasteners, hatch, insignia, joints, leg, louvres, on_wing, outward, panelled, plate, round_seams, rounded, seams, stencil, tip_light, turned, turret, wicks, wing_text
from fleet_geometry import lerp, sample

PALETTE = {
    "PredGrey": "8d969c", "PredDome": "aab1b5", "PredSeam": "5f696f", "PredDark": "3d464c",
    "ScoutGrey": "9ba3a8", "ScoutPanel": "8a9398", "ScoutSeam": "646d73", "ScoutDark": "3a4248",
    "GhostFrame": "454b51", "GhostPack": "3a3f45", "GhostPanel": "5a6168", "GhostDark": "1c2024", "GhostEye": "c3c9cb", "GhostBlade": "2a2e33",
    "LucasSkin": "9fabb7", "LucasPanel": "b9c2ca", "LucasTip": "6d757c", "LucasSeam": "5e6972", "LucasDark": "2d3338",
}


def predator(g):
    s = 4.10 / 14.84
    nose = 4.25
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, seam, dark = "PredGrey", "PredSeam", "PredDark"
    step = 2 * pi / 72
    # A slim body behind a nose that swells over the satellite dish.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.03, -0.02, -0.08, -0.05, 1, 1), (0.10, 0.20, 0.13, -0.20, -0.05, 1, 1), (0.35, 0.36, 0.30, -0.29, -0.05, 1, 1), (0.80, 0.49, 0.47, -0.34, -0.05, 1, 0.96),
        (1.40, 0.555, 0.565, -0.36, -0.05, 1, 0.92), (2.00, 0.555, 0.57, -0.36, -0.05, 1, 0.90), (2.60, 0.50, 0.49, -0.36, -0.04, 1, 0.88), (3.20, 0.415, 0.375, -0.35, -0.03, 0.96, 0.84),
        (3.90, 0.365, 0.305, -0.34, -0.02, 0.86, 0.80), (5.20, 0.35, 0.300, -0.33, -0.01, 0.82, 0.80), (6.30, 0.34, 0.300, -0.31, 0.00, 0.84, 0.82), (6.95, 0.31, 0.280, -0.27, 0.00, 0.90, 0.90), (7.45, 0.25, 0.225, -0.215, 0.00, 1, 1), (7.62, 0.22, 0.20, -0.19, 0.00, 1, 1)]),
        skin, 4, 72, holes=[(X(2.35), X(1.42), DOWN - 3 * step, DOWN + 3 * step, 0.050, "Bay")])
    body = hull.point
    k.second_paint(g, hull.obj, "PredDome", lambda c: X(3.0) < c.x < X(0.12) and c.z > sample(hull.rows, c.x)[3] + 0.02 * s)
    seams(g, body, [[(X(0.15), a), (X(7.5), a)] for a in (0.03, pi - 0.03)], 0.0026, seam)
    seams(g, body, [[(X(3.4), a), (X(7.3), a)] for a in (0.72, pi - 0.72, -0.66, pi + 0.66)], 0.0018, seam)
    round_seams(g, hull, [X(3.0)], seam, 0.03, pi - 0.03, 30)
    round_seams(g, hull, [X(d) for d in (0.55, 2.62)], seam, pi, 2 * pi, 26)
    round_seams(g, hull, [X(d) for d in (3.45, 5.0, 5.95, 6.6, 7.25)], seam, bolts=38)
    for d0, d1 in ((3.55, 3.85), (4.95, 5.05), (5.1, 5.8), (6.05, 6.5)):
        if d1 - d0 > 0.2:
            hatch(g, body, X(d1), X(d0), pi / 2 - 0.55, pi / 2 + 0.55, seam, "Bolt", (6, 5), 0.12, 0.0020)
    for f, a0, a1 in both_sides(-0.48, 0.46):
        for d0, d1, lo, hi in ((0.75, 1.35, 0.04, 0.42), (1.55, 2.35, 0.04, 0.44), (5.15, 5.45, 0.05, 0.5), (6.05, 6.5, 0.10, 0.92)):
            lo, hi = (lo, hi) if f > 0 else (1 - hi, 1 - lo)
            hatch(g, body, X(d1), X(d0), lerp(a0, a1, lo), lerp(a0, a1, hi), seam, "Bolt", (5, 3), 0.13, 0.0018, r=0.0015)
        # The engine breathes through louvres and a scoop, and its pipe leaves low on the side.
        louvres(g, body, X(7.15), X(6.72), lerp(a0, a1, 0.30), lerp(a0, a1, 0.80), 9, dark)
        flank = hull.flank(f)
        stencil(g, flank, "U.S. AIR FORCE", X(3.56), 0.046, 0.235, dark, True, 1.0, f > 0)
        stencil(g, flank, "078", X(6.28), 0.030, 0.082, dark, True, 1.0, f > 0)
        for d, up in ((1.1, 0.018), (4.75, 0.045), (7.0, -0.045)):
            stencil(g, flank, "NO STEP", X(d), up, 0.030, "Red", True, 1.0, f > 0)
        insignia(g, lambda a, b, gap, f=f, flank=flank: flank(X(5.62) - f * a, 0.018 + b, gap), 0.034, dark, "PredDome", bend=4)
        fasteners(g, body, [(X(0.42), lerp(a0, a1, 0.5)), (X(0.62), lerp(a0, a1, 0.45))], 0.0046, "Seal")
        e = Vector(body(X(6.85), DOWN + f * 0.62))
        out = Vector((-0.75, 0.42 * f, -0.50)).normalized()
        r1 = out.orthogonal().normalized()
        r2 = out.cross(r1)
        rings = [[e + out * d + q * (cos(i * pi / 12) * r1 + sin(i * pi / 12) * r2) for i in range(24)] for d, q in ((-0.012, 0.0150), (0.022, 0.0150), (0.023, 0.0125), (-0.008, 0.0120))]
        g.loft("Exhaust pipe", rings, "Burnt", False, False)
        g.mesh("Exhaust throat", rings[-1], [tuple(range(24)), tuple(range(23, -1, -1))], "MissileBlack")
        g.patch("Exhaust soot", lambda u, v, f=f: body(X(lerp(6.9, 7.5, v)), DOWN + f * (lerp(0.45, 0.80, u) + 0.06 * v), 0.0009), "Soot", 5, 9, f > 0)["flat"] = True
    # Two flush intakes over the engine, and a hump for the cooling fan.
    for f in (1, -1):
        k.tile(g, "Flush intake", lambda x, a, gap: body(x, a, gap), [(X(6.72), pi / 2 + f * 0.42), (X(7.10), pi / 2 + f * 0.62), (X(7.10), pi / 2 + f * 0.24)], "MissileBlack", 0.0016, (0, 0, 1), 4, 0.05)
    fan = Hull(g, "Fan housing", drawn(s, nose, [(5.86, 0.02, 0.30, 0.24, 0.28, 1, 1), (5.98, 0.12, 0.36, 0.2, 0.28, 1, 1), (6.3, 0.17, 0.41, 0.2, 0.27, 1, 1), (6.62, 0.17, 0.41, 0.2, 0.26, 1, 1)]), skin, 4, 40)
    ring = [Vector(fan.point(X(6.62), i * 2 * pi / 40)) for i in range(40)]
    mid = sum(ring, Vector()) / 40
    g.loft("Fan lip", [ring, [mid + (p - mid) * 0.86 + Vector((-0.002, 0, 0)) for p in ring], [mid + (p - mid) * 0.80 + Vector((0.020, 0, 0)) for p in ring]], dark, False, True)
    g.mesh("Fan throat", [mid + (p - mid) * 0.80 + Vector((0.020, 0, 0)) for p in ring], [tuple(range(40)), tuple(range(39, -1, -1))], "MissileBlack")
    round_seams(g, fan, [X(6.2)], seam, 0.2, pi - 0.2, 12)

    # Nose: a pilot's camera behind glass and a long air-data boom with its vanes.
    turned(g, "Nose camera", [(X(0.02), 0.013), (X(-0.02), 0.012), (X(-0.03), 0.009)], "Seal", 24, (0, 0, -0.05 * s))
    turned(g, "Nose camera glass", [(X(-0.02), 0.0095), (X(-0.035), 0.005), (X(-0.04), 0.0006)], "Cobalt", 20, (0, 0, -0.05 * s))
    root, tip = P(0.10, 0.12, 0.02), P(-0.72, 0.13, 0.05)
    g.tube("Air-data boom", root, root.lerp(tip, 0.6), 0.0056, "PredDome", 0.0040, 14)
    g.tube("Air-data probe", root.lerp(tip, 0.6), tip, 0.0040, "Alloy", 0.0015, 12)
    for t, axis in ((0.55, (0, 0, 1)), (0.70, (0, 1, 0))):
        c = root.lerp(tip, t)
        g.tube("Vane shaft", c, c + 0.018 * Vector(axis), 0.0013, "Alloy", n=8)
        g.box("Vane", c + 0.018 * Vector(axis) - Vector((0.009, 0, 0)), (0.024, 0.0015 if axis[2] else 0.009, 0.009 if axis[2] else 0.0015), "Seal")

    # The camera ball under the chin, then the radar's window behind the nose gear.
    belly = lambda d: body(X(d), DOWN)[2]
    crown = lambda d: body(X(d), pi / 2)[2]
    turret(g, (X(0.98), 0, belly(0.98) - 0.060), 0.0525, "PredDome", 0.25, 0.014)
    g.ball("Turret fairing", (X(1.0), 0, belly(1.0) + 0.006), (0.088, 0.066, 0.020), skin, 32, 12)
    hatch(g, body, X(2.98), X(2.50), DOWN - 0.60, DOWN + 0.60, seam, "Bolt", (4, 8), 0.10, 0.0024, "ScoutPanel")

    # Aerials: a tall raked blade, a low one, domes and plates; more under the belly.
    blade(g, X(3.62), 0, crown(3.62) - 0.001, 0.105, 0.070, skin, 0.42, thick=0.008)
    blade(g, X(3.18), 0, crown(3.18) - 0.001, 0.034, 0.030, skin, 0.4)
    for d, y, r in ((3.38, 0, 0.0135), (4.25, 0.10, 0.012), (4.25, -0.10, 0.012), (5.5, 0, 0.0145)):
        g.ball("Antenna dome", (X(d), y * s, crown(d) - 0.0015), (r, r, r * 0.62), "BatWhite", 22, 10)
    for d, h in ((3.25, 0.036), (5.35, 0.034), (5.85, 0.028)):
        blade(g, X(d), 0, belly(d) + 0.001, h, 0.030, "PredDome", 0.4, False)
    g.tube("Datalink base", (X(5.55), 0.0, belly(5.6) + 0.004), (X(5.55), 0, belly(5.6) - 0.005), 0.024, "Pewter", n=28)
    g.ball("Datalink dome", (X(5.55), 0, belly(5.6) - 0.005), (0.021, 0.021, 0.021), "BatWhite", 24, 12)
    for d, w in ((3.5, 0.5), (4.95, 0.5), (6.05, 0.5)):
        hatch(g, body, X(d + 0.32), X(d), DOWN - w, DOWN + w, seam, "Bolt", (4, 6), 0.11, 0.0018)
    for d, z, up in ((4.7, crown(4.7), 1), (6.45, belly(6.45), -1)):
        g.tube("Strobe base", (X(d), 0, z - up * 0.003), (X(d), 0, z + up * 0.003), 0.0075, "Alloy", n=14)
        g.ball("Strobe", (X(d), 0, z + up * 0.003), (0.006, 0.006, 0.007), "Red", 14, 8)
    for d, f in ((3.1, 1), (6.25, -1), (6.25, 1)):
        c = Vector(body(X(d), DOWN + 0.5 * f))
        g.tube("Drain mast", c, c + Vector((-0.009, 0, -0.014)), 0.0022, "Alloy", 0.0016, 8)

    # The pusher propeller, on a spinner ringed by its cooling gap.
    x = X(7.62)
    turned(g, "Cooling ring", [(x + 0.010, 0.0560), (x - 0.006, 0.0545), (x - 0.007, 0.0480), (x + 0.012, 0.0460)], dark, 40, (0, 0, 0.005 * s), caps=False)
    turned(g, "Engine face", [(x + 0.004, 0.0500), (x + 0.003, 0.0005)], "MissileBlack", 32, (0, 0, 0.005 * s), caps=False)
    turned(g, "Spinner", [(X(8.22), 0.0012), (X(8.15), 0.013), (X(8.00), 0.027), (X(7.82), 0.038), (X(7.66), 0.043)], "PredDome", 32, (0, 0, 0.005 * s))
    g.torus("Spinner ring", (X(7.66), 0, 0.005 * s), (1, 0, 0), 0.0428, 0.0020, "Alloy", 36, 6)
    g.prop((X(7.76), 0, 0.005 * s), 0.92 * s, "X", 1, 2, offset=1.15)

    # Long thin wings, a bare pylon under each, and the tail that droops like an upturned V.
    rows = panelled(s, nose, [(0.28, 3.62, 1.20, -0.07, 0.175), (0.60, 3.63, 1.18, -0.07, 0.165), (2.00, 3.68, 1.07, -0.05, 0.145), (4.20, 3.77, 0.87, 0.00, 0.116), (6.40, 3.87, 0.63, 0.06, 0.086), (7.20, 3.92, 0.52, 0.085, 0.070), (7.36, 3.96, 0.42, 0.09, 0.050), (7.42, 4.02, 0.28, 0.09, 0.022)])
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[s * (0.4 + 0.3 * i) for i in range(24)])
        m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
        joints(g, w, seam, dark, [m(0.75, 3.85, 0.77), m(3.95, 7.05, 0.77)], [m(0.45, 7.2, 0.12), m(0.45, 6.9, 0.42)], [(y * s, 0.02, 0.77) for y in (1.1, 1.9, 2.8, 3.8, 4.7, 5.6, 6.5)], [m(0.6, 7.1, 0.145, 74), m(0.7, 6.8, 0.445, 66), m(0.9, 7.0, 0.745, 60)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (1.2, 2.9, 4.1, 5.7) if face > 0 else (1.2, 2.45, 3.0, 4.1, 5.0, 5.9):
                hatch(g, on, y * s, (y + 0.45) * s, 0.48, 0.70, seam, "Bolt", (4, 3), 0.14, 0.0017, r=0.0013)
            w.stripe(0.45 * s, 7.2 * s, 0.0, 0.035, "PredDome", face, 0.0008, "De-icing boot")
        for y in (1.0, 2.6, 4.4, 6.2):
            c = Vector(w.at(y * s, 0.77, -1, 0))
            Hull(g, "Actuator fairing", [(c.x + 0.050 * t, 0.0085 * r, 0.0085 * r, 0.0085 * r, c.z - 0.002, 1, 1) for t, r in ((-1.0, 0.1), (-0.6, 0.7), (0, 1), (0.6, 0.8), (1.0, 0.1))], skin, 3, 16, f * y * s)
        low = lambda y, u: w.at(y * s, u, -1, 0)[2]
        k.pylon(g, X(3.86), X(4.52), low(2.1, 0.4) + 0.004, low(2.1, 0.4) - 0.036, f * 2.1 * s, 0.020, skin, seam)
        wicks(g, w, [s * (5.5 + 0.35 * i) for i in range(5)], 0.026)
        tip_light(g, w, 7.38 * s, 0.25, 0.9)
        w.stripe(3.2 * s, 3.5 * s, 0.10, 0.36, "ScoutPanel", 1, 0.0009, "Walkway")
        insignia(g, on_wing(w, 5.2 * s, 0.42, f), 0.045, dark, "PredDome")  # on top to port, underneath to starboard
        wing_text(g, w, "USAF", 5.2 * s, 0.40, 0.160, dark, -f)

        tail = g.wing([(y * s, (nose - d) * s, c * s, z * s, t * s) for y, d, c, z, t in ((0.18, 6.50, 0.86, -0.10, 0.085), (0.40, 6.52, 0.84, -0.24, 0.080), (1.20, 6.60, 0.77, -0.75, 0.064), (2.05, 6.68, 0.70, -1.29, 0.050), (2.17, 6.71, 0.64, -1.365, 0.036), (2.20, 6.76, 0.52, -1.385, 0.018))], skin, f, "Tail", None, borders=[s * (0.3 + 0.1 * i) for i in range(19)])
        joints(g, tail, seam, dark, [(0.45 * s, 1.90 * s, 0.70)], [(0.4 * s, 2.05 * s, 0.14)], [(y * s, 0.03, 0.70) for y in (0.8, 1.35, 1.8)], [(0.45 * s, 2.0 * s, 0.165, 24), (0.5 * s, 1.85 * s, 0.665, 22)])
        for face in (1, -1):
            for i in range(6):  # the squadron's checkered band
                for j in range(2):
                    tail.stripe((1.93 + 0.09 * j) * s, (2.02 + 0.09 * j) * s, 0.02 + i * 0.16, 0.18 + i * 0.16, "MissileBlack" if (i + j) % 2 else "BatWhite", face, 0.0012, "Checker band")
            on = lambda a, b, face=face: tail.at(1.15 * s - b, 0.37 + f * face * a / (0.77 * s), face, 0.0022)  # reads upright from the side
            outward(k.letters(g, "CH", 0.098, on, dark), Vector(tail.at(1.15 * s, 0.37, face, 0.01)) - Vector(tail.at(1.15 * s, 0.37, face, 0)))
        wicks(g, tail, [s * (0.9 + 0.3 * i) for i in range(4)], 0.022)
        c = Vector(tail.at(0.75 * s, 0.70, 1, 0))
        g.box("Tail actuator", c, (0.046, 0.012, 0.014), skin, 0.004)

        # The main legs splay out from the body's corners on thin struts.
        a, b = P(4.12, f * 0.27, -0.25), P(4.28, f * 1.40, -1.52)
        leg(g, a, b, 0.053, 0.027, skin, side=f, braces=((P(4.75, f * 0.26, -0.27), 0.42),), thick=0.72, spokes=6)
        for d0, d1, gap in ((3.95, 4.95, 0.0),):
            slot = [(X(d1), DOWN + f * 0.36), (X(d0), DOWN + f * 0.36), (X(d0), DOWN + f * 0.82), (X(d1), DOWN + f * 0.82)]
            with g.gear():
                k.tile(g, "Gear slot", body, slot, "MissileBlack", 0.0014, (0, 0, -1), 4, 0.04)
            k.shut(g, body, slot, skin, seam)
            q = Vector(body(X(4.45), DOWN + f * 0.36))
            door(g, (X(d1), q.y, q.z), (X(d0), q.y, q.z), (0, f * 0.006, -0.045), skin, f, 4, 0.0026)

    # The nose leg rakes forward out of its bay to a wheel under the camera.
    a0, a1 = DOWN - 3 * step, DOWN + 3 * step
    k.shut(g, body, [(X(2.35), a0), (X(1.42), a0), (X(1.42), a1), (X(2.35), a1)], skin, seam, [[(X(2.35), DOWN), (X(1.42), DOWN)]])
    leg(g, P(1.95, 0, -0.22), P(1.18, 0, -1.55), 0.046, 0.026, skin, braces=((P(2.28, 0.05, -0.27), 0.60), (P(2.28, -0.05, -0.27), 0.60)), thick=0.78, lamp=True)
    for f in (1, -1):
        c = Vector(body(X(1.9), DOWN + f * 3 * step))
        door(g, (X(2.33), c.y, c.z), (X(1.44), c.y, c.z), (0, f * 0.016, -0.050), skin, -f, 4, 0.0026)
        g.line("Bay pipe", [P(1.5, f * 0.07, -0.22), P(1.9, f * 0.085, -0.21), P(2.3, f * 0.07, -0.22)], 0.0016, "Wire" if f > 0 else "Alloy", 6)
    k.quiet(g)


def pylon_skin(rows, e=0.8):
    """A mast fairing as rings at rising heights, (front, rear, half width, height at the front, height at the rear), and
    its side as a surface of (x, height)."""
    n = 56
    shape = lambda v: abs(v) ** e * (1 if v >= 0 else -1)
    ring = lambda a, b, w, z0, z1: [((a + b) / 2 + (a - b) / 2 * shape(cos(i * 2 * pi / n)), w * shape(sin(i * 2 * pi / n)), lerp(z0, z1, (1 - shape(cos(i * 2 * pi / n))) / 2)) for i in range(n)]
    rings = [ring(*r) for r in rows]

    def side(f):
        def at(x, z, gap=0.0):
            level = lambda r: lerp(r[3], r[4], max(0, min(1, (r[0] - x) / (r[0] - r[1]))))
            table = [(level(r), *r[:3]) for r in rows]
            a, b, w = sample(table, z)
            t = min(1.0, abs((x - (a + b) / 2) / ((a - b) / 2)))
            return (x, f * (w * (1 - t ** (2 / e)) ** (e / 2) + gap), z)
        return at

    return rings, side


def fire_scout_b(g):
    s = 2.82 / 8.40
    lift = 1.42
    P = lambda x, y, z: Vector((x * s, y * s, (z - lift) * s))
    skin, panel, seam, dark = "ScoutGrey", "ScoutPanel", "ScoutSeam", "ScoutDark"
    rows = [(2.24, 0.02, 1.17, 1.07, 1.12, 1, 1), (2.19, 0.13, 1.27, 0.97, 1.11, 1, 1), (2.05, 0.27, 1.41, 0.86, 1.09, 1, 1), (1.80, 0.38, 1.54, 0.78, 1.06, 1.02, 0.95), (1.40, 0.47, 1.62, 0.69, 1.02, 1.06, 0.90),
            (0.95, 0.535, 1.70, 0.60, 0.98, 1.10, 0.85), (0.40, 0.56, 1.76, 0.52, 0.96, 1.12, 0.82), (-0.20, 0.55, 1.79, 0.50, 0.96, 1.10, 0.82), (-0.70, 0.51, 1.80, 0.62, 1.02, 1.05, 0.84), (-1.20, 0.44, 1.79, 0.86, 1.17, 0.98, 0.86),
            (-1.70, 0.36, 1.77, 1.04, 1.30, 0.92, 0.88), (-2.20, 0.28, 1.76, 1.19, 1.42, 0.90, 0.90), (-2.80, 0.21, 1.78, 1.36, 1.55, 0.90, 0.92), (-3.30, 0.16, 1.81, 1.50, 1.65, 0.94, 0.95), (-3.75, 0.115, 1.84, 1.64, 1.74, 1, 1)]
    hull = Hull(g, "Fuselage", drawn(s, 0, [(-x, w, t - lift, b - lift, z - lift, e, q) for x, w, t, b, z, e, q in rows]), skin, 6, 72)
    body = hull.point
    boom = Hull(g, "Tail boom", drawn(s, 0, [(-x, w, t - lift, b - lift, (t + b) / 2 - lift, 1, 1) for x, w, t, b in ((-3.68, 0.085, 1.85, 1.65), (-4.3, 0.080, 1.86, 1.67), (-4.92, 0.075, 1.87, 1.70), (-5.0, 0.03, 1.82, 1.75))]), skin, 3, 40)
    round_seams(g, hull, [x * s for x in (1.42, -0.72, -1.36, -2.26)], seam, bolts=42)
    round_seams(g, hull, [x * s for x in (-2.75, -3.25, -3.70)], seam, bolts=26)
    round_seams(g, boom, [x * s for x in (-3.85, -4.45)], seam, bolts=18, width=0.0018)
    seams(g, body, [[(2.1 * s, a), (-3.7 * s, a)] for a in (-0.05, pi + 0.05)], 0.0022, seam)
    fasteners(g, body, [(lerp(1.35, -3.6, i / 76) * s, a) for i in range(77) for a in (0.02, pi - 0.02)], 0.0015)
    seams(g, body, [[(1.40 * s, a), (0.2 * s, a)] for a in (0.62, pi - 0.62)], 0.0018, seam)
    hatch(g, body, 1.50 * s, 2.0 * s, 0.55, pi - 0.55, seam, "Bolt", (5, 12), 0.08, 0.0022)
    for x0, x1, w in ((-2.7, -2.3, 0.6), (-3.2, -2.8, 0.6), (-1.95, -1.45, 0.7)):
        hatch(g, body, x0 * s, x1 * s, pi / 2 - w, pi / 2 + w, seam, "Bolt", (4, 4), 0.14, 0.0018)
    for x0, x1, w in ((1.45, 1.05, 0.5), (0.95, 0.35, 0.55), (0.25, -0.60, 0.55), (-1.45, -2.15, 0.6), (-2.35, -2.95, 0.6)):
        hatch(g, body, x1 * s, x0 * s, DOWN - w, DOWN + w, seam, "Bolt", (6, 6), 0.10, 0.0020)

    # The tall mast fairing flares out of the body; its flat top slopes down to the rear.
    m = lambda a, b, w, z0, z1: (a * s, b * s, w * s, (z0 - lift) * s, (z1 - lift) * s)
    fairing = [m(0.95, -0.96, 0.43, 1.25, 1.25), m(0.92, -0.945, 0.415, 1.54, 1.55), m(0.87, -0.92, 0.385, 1.75, 1.76), m(0.76, -0.87, 0.345, 2.10, 2.04), m(0.65, -0.81, 0.315, 2.50, 2.34), m(0.63, -0.80, 0.305, 2.56, 2.39)]
    rings, side = pylon_skin(fairing)
    g.loft("Mast fairing", rings, skin, True, False)["flat"] = True  # its shadow would smear over the coarser body
    lid = [Vector(p) for p in rings[-1]]
    mid = sum(lid, Vector()) / len(lid)
    grow = lambda t, up: [mid + (p - mid) * t + Vector((0, 0, up)) for p in lid]
    g.loft("Fairing cap", [grow(1.0, -0.002), grow(1.035, 0.000), grow(1.035, 0.007), grow(0.96, 0.009)], panel, True, False)
    for f in (1, -1):
        on = side(f)
        z = lambda v: (v - lift) * s
        seams(g, on, [[(0.98 * s, z(1.60)), (-0.94 * s, z(1.60))], [(0.13 * s, z(1.62)), (0.13 * s, z(2.44))], [(-0.13 * s, z(1.62)), (-0.13 * s, z(2.44))]], 0.0022, seam)
        fasteners(g, on, [(lerp(0.90, -0.88, i / 30) * s, z(1.64)) for i in range(31)] + [(x * s, z(lerp(1.7, 2.38, i / 12))) for x in (0.17, -0.17) for i in range(13)], 0.0015)
        hatch(g, on, 0.28 * s, 0.62 * s, z(1.75), z(2.25), seam, "Bolt", (4, 5), 0.12, 0.0018)
        hatch(g, on, -0.72 * s, -0.24 * s, z(1.72), z(1.98), seam, "Bolt", (5, 3), 0.12, 0.0018)
        stencil(g, on, "7792", -0.48 * s, z(2.18), 0.110, dark, True, 1.0, f > 0)
        for x, h in ((0.42, 2.36), (0.02, 1.68)):
            stencil(g, on, "DANGER", x * s, z(h), 0.040, "Red", True, 1.0, f > 0)
        # A T-shaped whisker on each side of the fairing.
        c = Vector(on(0.12 * s, z(2.20)))
        g.tube("Whisker arm", c, c + Vector((0, f * 0.090, 0)), 0.0034, "Alloy", n=10)
        g.tube("Whisker", c + Vector((-0.045, f * 0.090, 0)), c + Vector((0.045, f * 0.090, 0)), 0.0030, "BatWhite", n=10)
    ax = 1.03
    for z0, z1, r0, r1, paint in ((1.45, 1.92, 0.165, 0.160, skin), (1.92, 1.96, 0.180, 0.180, panel), (1.96, 1.99, 0.180, 0.120, panel)):
        g.tube("Intake drum", P(ax, 0, z0), P(ax, 0, z1), r0 * s, paint, r1 * s, 36)["flat"] = True
    g.torus("Drum band", P(ax, 0, 1.80), (0, 0, 1), 0.163 * s, 0.0024, seam, 36, 6)
    for i in range(9):
        a = lerp(-1.1, 1.1, i / 8)
        g.box("Intake slot", P(ax + 0.163 * cos(a), 0.163 * sin(a), 1.87), (0.0030, 0.0085, 0.016), "MissileBlack", rotation=Matrix.Rotation(a, 4, "Z"))

    # Sides: access doors, the engine's grille and vent, and the Navy's markings.
    for f, a0, a1 in both_sides(0.0, 1.0):
        flank = hull.flank(f)
        up = lambda x, z: (z - lift) * s - sample(hull.rows, x * s)[3]
        for x0, x1, z0, z1 in ((1.95, 1.55, 1.12, 1.40), (1.32, 0.98, 1.36, 1.55), (0.42, 0.06, 1.28, 1.46), (-0.78, -1.00, 1.05, 1.55), (-1.45, -2.18, 1.24, 1.62), (-2.35, -2.70, 1.44, 1.66), (-2.82, -3.2, 1.55, 1.72)):
            xm = (x0 + x1) / 2
            seams(g, flank, [rounded(x1 * s, x0 * s, up(xm, z0), up(xm, z1), 0.16)], 0.0022, seam)
            n = max(3, round(abs(x0 - x1) / 0.09))
            fasteners(g, flank, [(lerp(x0 - 0.03, x1 + 0.03, i / n) * s, up(xm, h)) for i in range(n + 1) for h in (z0 + 0.03, z1 - 0.03)], 0.0015)
        for x, z, q in ((0.30, 1.10, 0.075), (0.30, 0.93, 0.075)):
            seams(g, flank, [rounded((x - q) * s, (x + q) * s, up(x, z - 0.045), up(x, z + 0.045), 0.5)], 0.0024, dark)
        k.tile(g, "Vent", flank, [(-0.50 * s, up(-0.6, 1.17)), (-0.68 * s, up(-0.6, 1.15)), (-0.70 * s, up(-0.6, 1.23)), (-0.52 * s, up(-0.6, 1.25))], "MissileBlack", 0.0018, (0, f, 0), 4, 0.02)
        k.tile(g, "Grille", flank, [(-1.04 * s, up(-1.17, 1.00)), (-1.30 * s, up(-1.17, 1.06)), (-1.30 * s, up(-1.17, 1.66)), (-1.04 * s, up(-1.17, 1.66))], "MissileBlack", 0.0010, (0, f, 0), 6, 0.02)
        louvres(g, lambda v, u, gap: flank(u, v, gap), up(-1.17, 1.06), up(-1.17, 1.65), -1.29 * s, -1.05 * s, 17, "Pewter", 0.0032)
        seams(g, flank, [[(-1.03 * s, up(-1.17, 0.99)), (-1.31 * s, up(-1.17, 1.05)), (-1.31 * s, up(-1.17, 1.67)), (-1.03 * s, up(-1.17, 1.67)), (-1.03 * s, up(-1.17, 0.99))]], 0.0040, "Alloy", 0.0020)
        insignia(g, lambda a, b, gap, f=f, flank=flank: flank(0.92 * s - f * a, up(0.92, 1.15) + b, gap), 0.060, dark, skin, bend=5)
        stencil(g, flank, "NAVY", -2.52 * s, up(-2.52, 1.56), 0.115, dark, True, 1.0, f > 0)
        stencil(g, flank, "MQ-8B", -3.38 * s, up(-3.38, 1.72), 0.055, dark, True, 1.0, f > 0)
        for x, z in ((1.72, 1.20), (-0.62, 1.42), (-1.8, 1.15)):
            stencil(g, flank, "NO STEP", x * s, up(x, z), 0.040, "Red", True, 1.0, f > 0)

        # Stub wings, bare, with a walkway on top and lights and couplings below.
        stub = g.wing([(y * s, x * s, c * s, (z - lift) * s, t * s) for y, x, c, z, t in ((0.28, 1.16, 1.66, 0.76, 0.150), (0.55, 1.12, 1.60, 0.745, 0.140), (0.90, 1.04, 1.48, 0.72, 0.120), (0.96, 1.00, 1.40, 0.715, 0.095), (0.985, 0.92, 1.24, 0.715, 0.045))], skin, f, "Stub wing", None, borders=[s * (0.35 + 0.07 * i) for i in range(9)])
        joints(g, stub, seam, dark, (), [(0.45 * s, 0.94 * s, 0.10), (0.45 * s, 0.94 * s, 0.86)], [(0.55 * s, 0.03, 0.96), (0.90 * s, 0.05, 0.95)], [(0.50 * s, 0.93 * s, 0.13, 8), (0.50 * s, 0.93 * s, 0.83, 8)])
        fasteners(g, lambda y, u, gap: stub.at(y, u, 1, gap), [(y * s, lerp(0.06, 0.94, i / 26)) for y in (0.57, 0.885) for i in range(27)], 0.0015)
        stub.stripe(0.60 * s, 0.86 * s, 0.30, 0.62, "Seal", 1, 0.0012, "Walkway")
        for u in (0.28, 0.66):
            c = Vector(stub.at(0.80 * s, u, 1, 0))
            g.box("Hard point", c, (0.040, 0.026, 0.008), "Pewter", 0.002)
            for dx in (0.013, -0.013):
                g.tube("Hard point bolt", c + Vector((dx, 0, 0.003)), c + Vector((dx, 0, 0.0065)), 0.0032, "Bolt", n=6)
        for u, r, paint in ((0.12, 0.012, "LensBlue"), (0.24, 0.010, "Lens"), (0.92, 0.009, "Seal")):
            c = Vector(stub.at(0.75 * s, u, -1, 0))
            g.tube("Sensor", c + Vector((0, 0, 0.004)), c - Vector((0, 0, 0.012)), r, "Pewter", n=20)
            g.ball("Sensor glass", c - Vector((0, 0, 0.012)), (r * 0.85, r * 0.85, r * 0.45), paint, 18, 8)
        tip_light(g, stub, 0.97 * s, 0.2, 0.9)
        hatch(g, lambda y, u, gap: stub.at(y, u, -1, gap), 0.60 * s, 0.88 * s, 0.34, 0.60, seam, "Bolt", (4, 5), 0.12, 0.0018)
        g.line("Tie-down ring", [P(0.55, f * 0.99, 0.72) + Vector((0.008 * cos(i * pi / 6), f * 0.004, 0.008 * sin(i * pi / 6))) for i in range(13)], 0.0014, "Alloy", 6)

    # The camera ball, sensors under the nose, the exhaust, the datalink and other aerials.
    belly = lambda x: body(x * s, DOWN)[2]
    crown = lambda x: body(x * s, pi / 2)[2]
    turret(g, (1.62 * s, 0, belly(1.62) - 0.080), 0.070, skin, 0.22, 0.014)
    g.ball("Turret fairing", (1.60 * s, 0, belly(1.6) + 0.004), (0.100, 0.080, 0.020), skin, 32, 12)
    g.tube("Laser altimeter", (2.03 * s, 0, belly(2.03) + 0.010), (2.03 * s, 0, belly(2.03) - 0.018), 0.014, panel, n=22)
    g.ball("Altimeter glass", (2.03 * s, 0, belly(2.03) - 0.018), (0.011, 0.011, 0.004), "Lens", 18, 8)
    for x, r, long in ((0.52, 0.020, 0.040), (0.22, 0.013, 0.026), (-0.12, 0.013, 0.022)):
        g.tube("Probe collar", (x * s, 0, belly(x) + 0.004), (x * s, 0, belly(x) - 0.006), r * 1.35, "Pewter", n=24)
        g.tube("Belly probe", (x * s, 0, belly(x) - 0.006), (x * s, 0, belly(x) - long), r, panel, r * 0.55, 22)
    pipe = [P(-0.98, 0, 0.92), P(-1.03, 0, 0.74), P(-1.12, 0, 0.52)]
    oval = lambda c, a, b, lean: [c + Vector((a * cos(i * 2 * pi / 32), b * sin(i * 2 * pi / 32), lean * cos(i * 2 * pi / 32))) for i in range(32)]
    rims = [oval(pipe[0], 0.040, 0.048, 0.010), oval(pipe[1], 0.036, 0.044, 0.012), oval(pipe[2], 0.037, 0.045, 0.014)]
    inner = [oval(pipe[2] + Vector((0, 0, 0.001)), 0.033, 0.041, 0.0125), oval(pipe[1], 0.031, 0.039, 0.012)]
    g.loft("Exhaust duct", rims, "Burnt", False, True)
    g.loft("Exhaust liner", [rims[-1], *inner], "MissileBlack", False, True)
    g.mesh("Exhaust throat", inner[-1], [tuple(range(32)), tuple(range(31, -1, -1))], "MissileBlack")
    g.torus("Exhaust clamp", pipe[1], (0.35, 0, 1), 0.041, 0.0026, "Alloy", 32, 6)
    blade(g, -1.55 * s, 0, crown(-1.55) - 0.001, 0.36 * s, 0.30 * s, panel, 0.10, thick=0.012)
    blade(g, -2.70 * s, 0, belly(-2.70) + 0.001, 0.40 * s, 0.30 * s, panel, 0.12, False, 0.012)
    c = Vector(boom.point(-3.86 * s, DOWN))
    g.tube("Whip aerial", (-3.42 * s, 0, belly(-3.42) + 0.002), (-3.42 * s, 0, belly(-3.42) - 0.40 * s), 0.0022, "BatWhite", 0.0014, 8)
    for x in (-2.35, -3.05, -3.52):
        g.ball("Antenna dome", (x * s, 0, crown(x) - 0.001), (0.0140, 0.0140, 0.0100), "BatWhite", 22, 10)
    g.tube("Beacon base", (-3.62 * s, 0, crown(-3.62) - 0.003), (-3.62 * s, 0, crown(-3.62) + 0.004), 0.0085, "Alloy", n=16)
    g.ball("Beacon", (-3.62 * s, 0, crown(-3.62) + 0.004), (0.007, 0.007, 0.008), "Red", 16, 8)
    g.line("Pitot", k.curve([P(2.10, 0.12, 1.36), P(2.18, 0.13, 1.42), P(2.38, 0.13, 1.43)], 4), 0.0028, "Alloy", 8)
    for f in (1, -1):
        for x in (0.75, -0.95):
            c = Vector(body(x * s, DOWN + f * 0.75))
            g.line("Tie-down ring", [c + Vector((0.009 * cos(i * pi / 6), f * 0.002, -0.004 + 0.009 * sin(i * pi / 6))) for i in range(13)], 0.0014, "Alloy", 6)

    # Skids on bowed tubes.
    k.skids(g, -0.82 * s, 1.40 * s, 0.95 * s, (0.04 - lift) * s, [(0.80 * s, 0.34 * s, (0.60 - lift) * s), (-0.40 * s, 0.34 * s, (0.58 - lift) * s)], 0.040 * s, skin)

    # Fins above and below the boom, a small tailplane, and the tail rotor on the port side.
    z = lambda v: (v - lift) * s
    fin = g.wing([(z(h), x * s, c * s, 0, 0.060 * s * t) for h, x, c, t in ((1.12, -4.84, 0.16, 0.4), (1.17, -4.79, 0.22, 0.8), (1.40, -4.68, 0.29, 0.95), (1.70, -4.50, 0.36, 1.1), (1.86, -4.48, 0.40, 1.1), (2.30, -4.59, 0.39, 1.0), (2.74, -4.70, 0.37, 0.8), (2.80, -4.73, 0.30, 0.4))], skin, 1, "Fin", None, True, [z(1.25 + 0.1 * i) for i in range(16)])
    for face in (1, -1):
        on = lambda h, u, gap, face=face: fin.at(h, u, face, gap)
        seams(g, on, [[(z(1.22), 0.30), (z(1.62), 0.30)], [(z(1.98), 0.30), (z(2.72), 0.30)], [(z(1.98), 0.03), (z(1.98), 0.97)], [(z(2.72), 0.05), (z(2.72), 0.95)]], 0.0018, seam)
        fasteners(g, on, [(z(lerp(2.02, 2.70, i / 14)), u) for i in range(15) for u in (0.25, 0.36, 0.92)] + [(z(lerp(1.22, 1.6, i / 8)), u) for i in range(9) for u in (0.25, 0.9)], 0.0014)
        for i in range(7):  # lightening slots down the fin
            h = 2.06 + 0.095 * i
            seams(g, on, [rounded(z(h), z(h + 0.05), 0.46, 0.80, 0.5)], 0.0024, dark)
    g.box("Fin-top antenna", P(-4.86, 0, 2.92), (0.24 * s, 0.050 * s, 0.24 * s), "BatWhite", 0.004)
    for f in (1, -1):
        g.wing([(y * s, x * s, c * s, z(2.62), t * s) for y, x, c, t in ((0.0, -4.80, 0.24, 0.032), (0.42, -4.84, 0.20, 0.026), (0.45, -4.87, 0.14, 0.012))], skin, f, "Tailplane")
        with k.placed(g, Matrix.Translation((0, f * 0.45 * s, 0))):
            plate(g, "Tailplane end plate", [(-4.78 * s, z(2.74)), (-5.08 * s, z(2.74)), (-5.06 * s, z(2.50)), (-4.82 * s, z(2.50))], 0.006, skin, 0.2)
    g.line("Tail bumper", k.curve([P(-4.93, 0, 1.20), P(-5.00, 0, 1.08), P(-5.12, 0, 1.06)], 4), 0.0034, "Steel", 8)
    k.tail_rotor(g, P(-4.86, 0.19, 1.86), 0.66 * s, 0.155 * s, 1, "BatWhite", ("Red", "Steel"), 1, 1.15)
    # Four blades on a tall mast.
    g.tube("Mast base", P(0, 0, 2.44), P(0, 0, 2.56), 0.17 * s, "Seal", 0.13 * s, 32)
    g.tube("Mast boot", P(0, 0, 2.56), P(0, 0, 2.62), 0.12 * s, "Pewter", 0.10 * s, 32)
    k.rotor_head(g, P(0, 0, 2.86), 4.20 * s, 0.27 * s, 4, 1, 0.155, "Carbon", "Caution", "Alloy", True, 0.20 * s, pi / 4, 0.022)
    k.quiet(g)


def fire_scout_c(g):
    s = 2.82 / 10.67
    lift = 1.50
    P = lambda x, y, z: Vector((x * s, y * s, (z - lift) * s))
    z = lambda v: (v - lift) * s
    skin, panel, seam, dark = "ScoutGrey", "ScoutPanel", "ScoutSeam", "ScoutDark"
    rows = [(3.18, 0.03, 1.12, 1.02, 1.07, 1, 1), (3.12, 0.17, 1.22, 0.93, 1.06, 1, 1), (2.95, 0.34, 1.37, 0.82, 1.05, 1, 0.95), (2.60, 0.52, 1.60, 0.72, 1.06, 0.95, 0.85), (2.20, 0.64, 1.83, 0.66, 1.10, 0.88, 0.75), (1.80, 0.71, 1.97, 0.63, 1.14, 0.80, 0.66),
            (1.30, 0.735, 2.04, 0.62, 1.18, 0.74, 0.60), (0.60, 0.735, 2.06, 0.62, 1.20, 0.72, 0.58), (-0.20, 0.73, 2.06, 0.63, 1.20, 0.72, 0.58), (-0.70, 0.71, 2.05, 0.66, 1.22, 0.74, 0.60), (-1.20, 0.63, 2.04, 0.71, 1.27, 0.78, 0.66), (-1.70, 0.50, 2.02, 0.80, 1.34, 0.84, 0.74),
            (-2.20, 0.365, 1.99, 0.97, 1.44, 0.90, 0.84), (-2.60, 0.275, 1.95, 1.22, 1.57, 0.95, 0.92), (-3.00, 0.215, 1.92, 1.41, 1.66, 1, 1), (-4.50, 0.170, 1.92, 1.52, 1.72, 1, 1), (-6.20, 0.125, 1.92, 1.62, 1.77, 1, 1), (-6.70, 0.08, 1.86, 1.64, 1.75, 1, 1), (-6.95, 0.01, 1.76, 1.72, 1.74, 1, 1)]
    hull = Hull(g, "Fuselage", drawn(s, 0, [(-x, w, t - lift, b - lift, h - lift, e, q) for x, w, t, b, h, e, q in rows]), skin, 6, 72)
    body = hull.point
    round_seams(g, hull, [x * s for x in (2.55, -0.72, -1.75)], seam, bolts=46)
    round_seams(g, hull, [x * s for x in (-2.72, -3.9, -5.3, -6.15)], seam, bolts=26)
    # The windscreen is faired over: only its frame shows.
    seams(g, body, [[(2.62 * s, a), (1.72 * s, a)] for a in (0.62, pi - 0.62, pi / 2)] + [[(1.72 * s, lerp(0.62, pi - 0.62, i / 24)) for i in range(25)]], 0.0026, seam)
    fasteners(g, body, [(lerp(2.55, 1.78, i / 14) * s, a) for i in range(15) for a in (0.68, pi - 0.68, pi / 2 - 0.05, pi / 2 + 0.05)], 0.0015)
    seams(g, body, [[(3.05 * s, a), (-6.5 * s, a)] for a in (-0.42, pi + 0.42)], 0.0018, seam)
    hatch(g, body, 2.70 * s, 3.02 * s, 0.7, pi - 0.7, seam, "Bolt", (4, 9), 0.09, 0.0020)

    # The engine and gearbox cowl on the roof.
    cowl = Hull(g, "Engine cowl", drawn(s, 0, [(-x, w, t - lift, 1.86 - lift, 1.96 - lift, e, 1) for x, w, t, e in (
        (1.28, 0.05, 2.02, 1), (1.12, 0.25, 2.18, 0.9), (0.85, 0.335, 2.36, 0.8), (0.50, 0.385, 2.49, 0.72), (0.0, 0.41, 2.52, 0.68), (-0.55, 0.41, 2.50, 0.68), (-1.10, 0.40, 2.46, 0.70), (-1.70, 0.36, 2.38, 0.76), (-2.20, 0.29, 2.24, 0.84), (-2.60, 0.21, 2.07, 0.92), (-2.82, 0.10, 1.96, 1))]), skin, 4, 60)
    cowl.obj["flat"] = True  # its shadow would smear over the coarser roof
    top = cowl.point
    arch = lambda x: [(x * s, lerp(0.02, pi - 0.02, i / 32)) for i in range(33)]
    seams(g, top, [arch(x) for x in (0.72, -0.42, -1.30, -2.05)], 0.0024, seam)
    fasteners(g, top, [(x * s, lerp(0.1, pi - 0.1, i / 26)) for x in (0.68, -0.46, -1.34, -2.09) for i in range(27)], 0.0015)
    for x0, x1 in ((0.62, 0.32), (-0.55, -0.95), (-1.42, -1.95)):
        hatch(g, top, x1 * s, x0 * s, pi / 2 - 0.42, pi / 2 + 0.42, seam, "Bolt", (4, 5), 0.12, 0.0018)
    for f, a0, a1 in both_sides(0.16, 0.62):
        side = cowl.flank(f)
        rise = lambda v: (v - 1.96) * s
        for i in range(5):  # a row of screened windows cools the engine
            x0, x1 = (-0.52 - 0.17 * i) * s, (-0.66 - 0.17 * i) * s
            k.tile(g, "Cooling screen", side, [(x0, rise(2.10)), (x1, rise(2.10)), (x1, rise(2.30 - 0.012 * i)), (x0, rise(2.30 - 0.012 * i))], "MissileBlack", 0.0012, (0, f, 0), 3, 0.02)
            seams(g, side, [[(lerp(x0, x1, j / 4), rise(2.10)), (lerp(x0, x1, j / 4), rise(2.29))] for j in range(1, 4)] + [[(x0, rise(h)), (x1, rise(h))] for h in (2.15, 2.20, 2.25)], 0.0009, "Pewter", 0.0018)
            seams(g, side, [rounded(x1, x0, rise(2.09), rise(2.31 - 0.012 * i), 0.12)], 0.0024, "Alloy", 0.0020)
        k.tile(g, "Gearbox intake", side, [(0.62 * s, rise(2.08)), (0.30 * s, rise(2.08)), (0.30 * s, rise(2.30)), (0.50 * s, rise(2.30))], "MissileBlack", 0.0014, (0, f, 0), 4, 0.02)
        louvres(g, side, 0.31 * s, 0.56 * s, rise(2.09), rise(2.28), 7, "Pewter", 0.003)
        hatch(g, side, -0.36 * s, 0.18 * s, rise(2.06), rise(2.34), seam, "Bolt", (6, 3), 0.12, 0.0018)
        stencil(g, side, "168457", 0.86 * s, rise(2.12), 0.050, dark, True, 1.0, f > 0)
        stencil(g, side, "DANGER", -1.62 * s, rise(2.12), 0.045, "Red", True, 1.0, f > 0)
    # The exhaust stack bends up and back out of the cowl.
    path = k.curve([P(-0.98, 0, 2.36), P(-1.02, 0, 2.54), P(-1.14, 0, 2.66), P(-1.36, 0, 2.72)], 6)
    g.line("Exhaust stack", path, 0.135 * s, "Burnt", 28)
    g.torus("Exhaust rim", path[-1], path[-1] - path[-2], 0.132 * s, 0.0024, "Titanium", 30, 6)
    way = (path[-1] - path[-2]).normalized()
    g.tube("Exhaust throat", path[-1] - way * 0.001, path[-1] + way * 0.0008, 0.118 * s, "MissileBlack", n=28)
    g.torus("Exhaust collar", P(-0.985, 0, 2.47), (0, 0, 1), 0.155 * s, 0.0040, "Pewter", 30, 8)

    # Doors, markings and hatches down both sides.
    for f in (1, -1):
        flank = hull.flank(f)
        up = lambda x, h: z(h) - sample(hull.rows, x * s)[3]
        for x0, x1, h0, h1 in ((1.88, 1.20, 0.80, 1.80), (1.10, 0.64, 0.80, 1.80), (0.55, -0.62, 0.80, 1.80)):
            xm = (x0 + x1) / 2
            path = rounded(x1 * s, x0 * s, up(xm, h0), up(xm, h1), 0.16)
            seams(g, flank, [path], 0.0032, dark)
            inset = rounded((x1 + 0.09) * s, (x0 - 0.09) * s, up(xm, 1.22), up(xm, h1 - 0.10), 0.16)
            k.tile(g, "Window blank", flank, inset[:-1], panel, 0.0010, (0, f, 0), 5, 0.04)
            seams(g, flank, [inset], 0.0018, seam, 0.0018)
            n = round((x0 - x1) / 0.10)
            fasteners(g, flank, [(lerp(x0 - 0.045, x1 + 0.045, i / n) * s, up(xm, h)) for i in range(n + 1) for h in (h0 + 0.045, h1 - 0.045)] + [(x * s, up(xm, lerp(h0 + 0.1, h1 - 0.1, i / 8))) for x in (x0 - 0.045, x1 + 0.045) for i in range(9)], 0.0015)
            for h in (0.98, 1.62):
                g.box("Door hinge", Vector(flank((x0 + 0.025) * s, up(xm, h), 0.001)), (0.014, 0.005, 0.010), "Pewter", 0.001)
            c = Vector(flank((x1 + 0.10) * s, up(xm, 1.12), 0.001))
            g.box("Door handle", c, (0.024, 0.005, 0.007), "Seal", 0.001)
        for x0, x1, h0, h1 in ((-0.82, -1.55, 0.92, 1.72), (-1.85, -2.25, 1.30, 1.75), (2.45, 2.02, 0.82, 1.22)):
            xm = (x0 + x1) / 2
            hatch(g, flank, x1 * s, x0 * s, up(xm, h0), up(xm, h1), seam, "Bolt", (6, 6), 0.10, 0.0020)
        k.tile(g, "Vent", flank, [(-1.62 * s, up(-1.7, 1.18)), (-1.72 * s, up(-1.7, 1.18)), (-1.72 * s, up(-1.7, 1.30)), (-1.62 * s, up(-1.7, 1.30))], "MissileBlack", 0.0016, (0, f, 0), 3, 0.02)
        insignia(g, lambda a, b, gap, f=f, flank=flank: flank(-1.18 * s - f * a, up(-1.18, 1.32) + b, gap), 0.050, dark, skin, bend=4)
        stencil(g, flank, "NAVY", -3.45 * s, up(-3.45, 1.70), 0.125, dark, True, 1.0, f > 0)
        stencil(g, flank, "MQ-8C", -4.25 * s, up(-4.25, 1.70), 0.065, dark, True, 1.0, f > 0)
        for x, h in ((2.25, 1.35), (-0.95, 1.80), (-2.05, 1.18), (-5.6, 1.78)):
            stencil(g, flank, "NO STEP", x * s, up(x, h), 0.036, "Red", True, 1.0, f > 0)
        for x, h in ((1.55, 0.72), (-0.05, 0.72)):
            c = Vector(flank(x * s, up(x, h), 0))
            g.line("Tie-down ring", [c + Vector((0.008 * cos(i * pi / 6), f * 0.003, -0.004 + 0.008 * sin(i * pi / 6))) for i in range(13)], 0.0014, "Alloy", 6)
        # A swept tailplane with chevron end plates.
        tail = g.wing([(y * s, x * s, c * s, z(1.76), t * s) for y, x, c, t in ((0.10, -4.44, 0.52, 0.062), (0.60, -4.45, 0.51, 0.058), (1.10, -4.46, 0.50, 0.052))], skin, f, "Tailplane", None, borders=[s * (0.2 + 0.15 * i) for i in range(6)])
        joints(g, tail, seam, dark, (), [(0.22 * s, 1.08 * s, 0.14), (0.22 * s, 1.08 * s, 0.72)], [(0.62 * s, 0.03, 0.96)], [(0.24 * s, 1.06 * s, 0.18, 14), (0.24 * s, 1.06 * s, 0.68, 14)])
        with k.placed(g, Matrix.Translation((0, f * 1.115 * s, 0))):
            for outline in ([(-4.40, 2.02), (-4.72, 2.02), (-4.98, 1.58), (-4.62, 1.58)], [(-4.62, 1.58), (-4.98, 1.58), (-4.74, 1.14), (-4.44, 1.14)]):
                plate(g, "End plate", [(x * s, z(h)) for x, h in outline], 0.009, skin, 0.14)
        c = P(-4.70, f * 1.13, 1.58)
        g.ball("Navigation light", c, (0.010, 0.006, 0.006), "Red" if f > 0 else "Jade", 16, 8)

    # Underneath: oval access covers around the star, the cargo hook, sensors and aerials.
    belly = lambda x: body(x * s, DOWN)[2]
    low = lambda x, y, gap: (x, y, _keel(hull, x, y) - gap)
    for x in (1.55, 0.92, -0.10, -0.72):
        oval = [((x + 0.13 * cos(i * pi / 12)) * s, 0.21 * s * sin(i * pi / 12)) for i in range(25)]
        seams(g, low, [oval], 0.0024, seam)
        fasteners(g, low, [((x + 0.105 * cos(i * pi / 6)) * s, 0.18 * s * sin(i * pi / 6)) for i in range(12)], 0.0017)
    insignia(g, lambda a, b, gap: low(0.42 * s + b, a, gap), 0.040, dark, skin)
    seams(g, low, [[(2.25 * s, y * s), (-1.55 * s, y * s)] for y in (0.40, -0.40)] + [[(x * s, -0.40 * s), (x * s, 0.40 * s)] for x in (2.25, 1.25, 0.65, -0.42, -1.05)], 0.0018, seam, 0.0010, 0.05)
    outward(k.letters(g, "NAVY", 0.150, lambda a, b: low(-1.30 * s + b, a, 0.0026), dark), Vector((0, 0, -1)))
    for x, y, r in ((2.05, 0.20, 0.028), (2.05, -0.20, 0.028), (1.25, 0.5, 0.018), (-0.35, -0.48, 0.018)):
        c = Vector(low(x * s, y * s, 0))
        g.tube("Belly port", c + Vector((0, 0, 0.003)), c - Vector((0, 0, 0.003)), r * 0.8, "Pewter", n=26)
        g.tube("Belly port glass", c - Vector((0, 0, 0.003)), c - Vector((0, 0, 0.0036)), r * 0.62, "Lens" if r > 0.02 else "Seal", n=24)
    for x, h, w in ((0.98, 0.32, 0.17), (-1.45, 0.30, 0.17)):
        blade(g, x * s, 0.0, belly(x) + 0.001, h * s, w * s, panel, 0.10, False, 0.010)
    g.tube("Datalink base", (-2.0 * s, 0, belly(-2.0) + 0.006), (-2.0 * s, 0, belly(-2.0) - 0.012), 0.024, "Pewter", n=28)
    g.ball("Datalink dome", (-2.0 * s, 0, belly(-2.0) - 0.012), (0.022, 0.022, 0.020), "BatWhite", 26, 12)
    for f in (1, -1):
        c = Vector(low(0.22 * s, f * 0.5 * s, 0))
        g.tube("Drain mast", c, c + Vector((-0.010, 0, -0.016)), 0.0022, "Alloy", 0.0016, 8)

    # The camera ball hangs ahead of the nose; more aerials on top.
    turret(g, (3.10 * s, 0, z(0.60)), 0.062, skin, 0.18, 0.020)
    g.box("Turret bracket", P(2.93, 0, 0.90), (0.50 * s, 0.30 * s, 0.050 * s), panel, 0.004)
    g.tube("Nose aerial", P(2.92, 0, 1.36), P(2.92, 0, 1.62), 0.085 * s, panel, n=24)
    g.ball("Nose aerial cap", P(2.92, 0, 1.62), (0.085 * s, 0.085 * s, 0.030 * s), "BatWhite", 24, 10)
    g.line("Pitot", k.curve([P(2.78, 0.33, 1.33), P(2.86, 0.38, 1.36), P(3.12, 0.38, 1.36)], 4), 0.0026, "Alloy", 8)
    blade(g, 0.92 * s, 0, top(0.92 * s, pi / 2)[2] - 0.001, 0.30 * s, 0.17 * s, panel, 0.05, thick=0.012)
    for x in (-3.3, -4.0):
        g.ball("Antenna dome", (x * s, 0, body(x * s, pi / 2)[2] - 0.001), (0.0130, 0.0130, 0.0090), "BatWhite", 22, 10)
    c = Vector(top(-1.85 * s, pi / 2))
    g.tube("Beacon base", c - Vector((0, 0, 0.003)), c + Vector((0, 0, 0.004)), 0.0085, "Alloy", n=16)
    g.ball("Beacon", c + Vector((0, 0, 0.004)), (0.007, 0.007, 0.008), "Red", 16, 8)

    k.skids(g, -0.90 * s, 2.12 * s, 1.20 * s, z(0.05), [(1.46 * s, 0.55 * s, z(0.66)), (-0.12 * s, 0.55 * s, z(0.66))], 0.048 * s, skin)

    # A swept fin above and below the boom, and the tail rotor on the port side.
    fin = g.wing([(z(h), x * s, c * s, 0, t * s) for h, x, c, t in ((0.90, -6.68, 0.17, 0.020), (0.95, -6.64, 0.21, 0.036), (1.30, -6.44, 0.31, 0.050), (1.65, -6.22, 0.42, 0.062), (1.92, -6.20, 0.50, 0.066), (2.40, -6.47, 0.39, 0.056), (2.86, -6.74, 0.28, 0.042), (2.94, -6.80, 0.19, 0.018))], skin, 1, "Fin", None, True, [z(1.0 + 0.12 * i) for i in range(16)])
    for face in (1, -1):
        on = lambda h, u, gap, face=face: fin.at(h, u, face, gap)
        seams(g, on, [[(z(1.0), 0.26), (z(1.6), 0.26)], [(z(2.0), 0.26), (z(2.84), 0.26)]] + [[(z(h), 0.04), (z(h), 0.96)] for h in (1.15, 2.05, 2.45, 2.80)], 0.0018, seam)
        fasteners(g, on, [(z(lerp(2.08, 2.80, i / 14)), u) for i in range(15) for u in (0.20, 0.32, 0.90)] + [(z(lerp(1.02, 1.58, i / 10)), u) for i in range(11) for u in (0.20, 0.88)], 0.0014)
        fin.stripe(z(2.62), z(2.78), 0.02, 0.98, dark, face, 0.0010, "Fin band")
    g.line("Tail bumper", k.curve([P(-6.76, 0, 0.98), P(-6.82, 0, 0.88), P(-7.05, 0, 0.86)], 4), 0.0032, "Steel", 8)
    k.tail_rotor(g, P(-6.50, 0.25, 1.76), 0.825 * s, 0.165 * s, 1, "BatWhite", ("MissileBlack", "MissileBlack"), 1, 1.0)
    # Four blades on struts over an open mast well.
    g.tube("Mast well", (0, 0, top(0, pi / 2)[2] - 0.004), (0, 0, top(0, pi / 2)[2] + 0.004), 0.25 * s, "Seal", 0.23 * s, 36)
    g.tube("Mast well floor", (0, 0, top(0, pi / 2)[2] + 0.004), (0, 0, top(0, pi / 2)[2] + 0.0046), 0.20 * s, "MissileBlack", n=32)
    for i in range(4):
        a = pi / 4 + i * pi / 2
        g.tube("Gearbox strut", P(0.17 * cos(a), 0.17 * sin(a), 2.50), P(0.07 * cos(a), 0.07 * sin(a), 2.80), 0.0045, "Alloy", n=12)
    k.rotor_head(g, P(0, 0, 3.02), 5.335 * s, 0.27 * s, 4, 1, 0.135, "Carbon", "Caution", "Fog", False, 0.27 * s, pi / 4 + 0.12, 0.018)
    k.quiet(g)


def _keel(hull, x, y):
    """Height of a hull's lower skin at (x, y)."""
    w, _, below, z, _, e = sample(hull.rows, x)
    return z - below * max(0.0, 1 - min(1.0, abs(y) / w) ** (2 / e)) ** (e / 2)


def ghost(g):
    """Built in hangar units from photographs and line drawings: an open frame with a pack on each flank, on three legs."""
    frame, pack, panel, dark, tag = "GhostFrame", "GhostPack", "GhostPanel", "GhostDark", "Caution"
    mirror = lambda f, pts: [(f * y, z) for y, z in pts]
    # The backbone: six ribbed bays, finned on top, with a toothed rail along each lower edge.
    spine = [(-0.052, 0.066), (0.052, 0.066), (0.074, 0.040), (0.074, -0.030), (0.056, -0.050), (-0.056, -0.050), (-0.074, -0.030), (-0.074, 0.040)]
    k.prism(g, "Backbone", spine, -0.265, 0.500, frame, r=0.007)
    k.prism(g, "Nose block", [(y * 0.92, z * 0.88) for y, z in spine], 0.500, 0.540, dark, r=0.007)
    k.prism(g, "Tail block", [(y * 0.86, z * 0.80) for y, z in spine], -0.300, -0.265, dark, r=0.007)
    ends = [-0.265, -0.140, -0.015, 0.110, 0.235, 0.360, 0.500]
    for a, b in zip(ends, ends[1:]):
        for f in (1, -1):
            side = k.sheet(((a + b) / 2, f * 0.074, 0.005), (-f, 0, 0), (0, 0, 1))
            w = (b - a) / 2
            seams(g, side, [rounded(-w * 0.86, w * 0.86, -0.028, 0.030, 0.22)], 0.0024, dark)
            k.tile(g, "Bay panel", side, rounded(-w * 0.72, w * 0.72, -0.021, 0.023, 0.22)[:-1], panel, 0.0010, (0, f, 0), 2, 0.05)
            fasteners(g, side, [(u * w * 0.93, v) for u in (1, -1) for v in (-0.030, 0.032)], 0.0024)
            g.box("Frame rib", (a, f * 0.074, 0.005), (0.007, 0.006, 0.070), dark, 0.0015)
            slope = k.sheet(((a + b) / 2, f * 0.063, 0.053), (-f, 0, 0), (0, -f * 0.022, 0.026))
            for i in range(5):
                k.tile(g, "Vent", slope, [(u * 0.010 + (i - 2) * 0.018, v) for u, v in ((-0.3, -0.36), (0.3, -0.36), (0.3, 0.36), (-0.3, 0.36))], "MissileBlack", 0.0008, (0, f, 1), 1, 0.1)
    for i in range(62):  # cooling fins, clear of the mast
        x = -0.255 + i * 0.0122
        if not 0.045 < x < 0.165 and not -0.200 < x < -0.130:
            g.box("Cooling fin", (x, 0, 0.0695), (0.0046, 0.098, 0.009), dark)
    for x, long in ((-0.232, 0.030), (0.260, 0.050), (0.420, 0.060)):
        g.box("Deck cover", (x, 0, 0.074), (long, 0.070, 0.010), panel, 0.003)
        for dx in (-0.38, 0.38):
            for y in (0.027, -0.027):
                g.tube("Cover screw", (x + dx * long, y, 0.078), (x + dx * long, y, 0.0805), 0.0026, "Bolt", n=6)
    for f in (1, -1):
        g.box("Lower rail", (0.120, f * 0.050, -0.057), (0.760, 0.016, 0.012), dark, 0.003)
        for i in range(47):
            g.box("Rail tooth", (-0.252 + i * 0.0162, f * 0.059, -0.0585), (0.0075, 0.006, 0.009), "Seal")
    k.prism(g, "Belly tray", [(-0.044, -0.050), (0.044, -0.050), (0.034, -0.072), (-0.034, -0.072)], -0.240, 0.470, "Launcher", r=0.004)
    under = k.sheet((0, 0, -0.072), (0, 1, 0), (1, 0, 0))
    for x0, x1 in ((-0.22, -0.10), (-0.08, 0.02), (0.20, 0.32), (0.34, 0.45)):
        hatch(g, under, -0.026, 0.026, x0, x1, "Bolt", "Bolt", (2, 5), 0.10, 0.0016)
    for i in range(9):
        g.box("Belly fin", (0.045 + i * 0.016, 0, -0.077), (0.006, 0.056, 0.012), dark)
    outward(k.letters(g, "GHOST-X", 0.090, lambda a, b: under(b, 0.395 - a, 0.0016), "Ice"), Vector((0, 0, -1)))

    # A battery pack leans out on each flank, latched to the rail, with its label on the sloping front.
    for f in (1, -1):
        shape = mirror(f, [(0.084, -0.046), (0.140, -0.052), (0.182, -0.020), (0.172, 0.052), (0.106, 0.070), (0.084, 0.052)])
        k.prism(g, "Battery pack", shape, -0.235, 0.255, pack, (0.05, -0.32), 0.008)
        k.prism(g, "Pack nose", [(0.131 * f + (y - 0.131 * f) * 0.90, 0.007 + (z - 0.007) * 0.90) for y, z in shape], 0.250, 0.268, dark, (-0.32, -0.32), 0.008)
        k.prism(g, "Pack tail", [(0.131 * f + (y - 0.131 * f) * 0.90, 0.007 + (z - 0.007) * 0.90) for y, z in shape], -0.248, -0.232, dark, (0.05, 0.05), 0.008)
        out = k.sheet((0.010, f * 0.177, 0.016), (-f, 0, 0), (0, -f * 0.139, 0.990))
        seams(g, out, [rounded(-0.212, 0.205, -0.030, 0.030, 0.2)], 0.0020, dark)
        fasteners(g, out, [(lerp(-0.222, 0.215, i / 9), v) for i in range(10) for v in (-0.0245, 0.0245)], 0.0022)
        text = k.letters(g, "GHOST-X", 0.135, lambda a, b: out(a - 0.040 * f, b + 0.004, 0.0016), "Ice")
        outward(text, Vector((0, f, 0)))
        outward(k.letters(g, "ANDURIL", 0.070, lambda a, b: out(a + 0.130 * f, b + 0.012, 0.0016), "Fog"), Vector((0, f, 0)))
        for i, w in enumerate((0.066, 0.050, 0.060, 0.034)):
            k.tile(g, "Label line", out, [(0.130 * f + q * w / 2, -0.006 - 0.0075 * i + v) for q, v in ((-1, -0.0011), (1, -0.0011), (1, 0.0011), (-1, 0.0011))], "Fog", 0.0014, (0, f, 0), 1, 0.1)
        lid = k.sheet((0.010, f * 0.139, 0.061), (-f, 0, 0), (0, -f * 0.965, 0.262))
        seams(g, lid, [rounded(-0.200, 0.190, -0.020, 0.020, 0.25)], 0.0018, dark)
        lower = k.sheet((0.010, f * 0.161, -0.036), (f, 0, 0), (0, f * 0.795, 0.606))
        seams(g, lower, [[(-0.215, 0), (0.215, 0)]], 0.0018, dark)
        fasteners(g, lower, [(lerp(-0.2, 0.2, i / 8), v) for i in range(9) for v in (0.016, -0.016)], 0.0020)
        slope = k.sheet((0.2705, f * 0.131, 0.008), (0, f, 0), (-0.305, 0, 0.952))
        for i, w in enumerate((0.050, 0.030, 0.040, 0.026, 0.044)):
            k.tile(g, "Label line", slope, [(q * w / 2 - (0.05 - w) / 2, 0.026 - 0.011 * i + v) for q, v in ((-1, -0.0014), (1, -0.0014), (1, 0.0014), (-1, 0.0014))], "Ice", 0.0014, (1, 0, 0.3), 1, 0.1)
        for x in (-0.170, 0.030, 0.200):
            g.box("Pack bracket", (x, f * 0.080, -0.050), (0.030, 0.030, 0.012), dark, 0.003)
            g.box("Pack latch", (x, f * 0.096, -0.059), (0.024, 0.016, 0.008), tag, 0.002)
            g.torus("Latch ring", (x, f * 0.108, -0.062), (0, 0.3, 1), 0.0075, 0.0021, tag, 16, 6)
        # Looms loop out from under the pack to the tail block.
        for x, d, r in ((-0.120, 0.050, 0.0045), (-0.205, 0.062, 0.0052), (0.080, 0.036, 0.0036)):
            g.line("Loom", k.curve([(x + 0.044, f * 0.072, -0.052), (x + 0.034, f * 0.098, -0.052 - d * 0.7), (x, f * 0.104, -0.052 - d), (x - 0.034, f * 0.094, -0.052 - d * 0.7), (x - 0.044, f * 0.064, -0.050)], 6), r, "Rubber", 9)
            g.tube("Loom plug", (x + 0.044, f * 0.072, -0.060), (x + 0.044, f * 0.072, -0.044), r * 1.8, "Steel", n=12)

        # The two main legs, on hinges, splay out to rubber feet.
        top, foot = Vector((0.062, f * 0.084, -0.050)), Vector((0.098, f * 0.318, -0.352))
        g.box("Leg hinge", top + Vector((0, f * 0.004, 0.002)), (0.036, 0.030, 0.026), dark, 0.005)
        g.tube("Hinge pin", top + Vector((-0.024, 0, 0)), top + Vector((0.024, 0, 0)), 0.0060, "Bolt", n=12)
        with g.gear():
            g.torus("Leg lock", top.lerp(foot, 0.07), foot - top, 0.0115, 0.0036, tag, 20, 7)
            g.tube("Leg", top, foot, 0.0090, frame, 0.0078, 18)
            for t in (0.13, 0.52, 0.91):
                g.tube("Leg sleeve", top.lerp(foot, t), top.lerp(foot, t + 0.05), 0.0116, dark, n=18)
            g.ball("Foot", foot, (0.0165, 0.0165, 0.0190), "Sole", 20, 12)
            g.torus("Foot tread", foot - Vector((0, 0, 0.008)), (0, 0, 1), 0.0135, 0.0034, "Seal", 20, 6)
        # A stub aerial trails from each shoulder.
        a, b = Vector((-0.120, f * 0.066, 0.052)), Vector((-0.262, f * 0.205, -0.078))
        g.tube("Aerial socket", a, a.lerp(b, 0.20), 0.0088, "Pewter", n=16)
        g.tube("Aerial", a.lerp(b, 0.16), b, 0.0108, dark, 0.0098, 18)
        g.ball("Aerial tip", b, (0.0098,) * 3, dark, 16, 8)

    # The nose: a two-eyed gimbal under a forked bracket that carries a sensor disc on each side.
    c = Vector((0.612, 0, -0.082))
    eye = "GhostEye"
    g.tube("Gimbal cap", (c.x, 0, 0.050), (c.x, 0, 0.062), 0.050, "Pewter", 0.046, 36)
    g.tube("Gimbal motor", (c.x, 0, -0.004), (c.x, 0, 0.050), 0.047, eye, 0.050, 40)
    g.torus("Gimbal seam", (c.x, 0, 0.022), (0, 0, 1), 0.0487, 0.0014, "Seal", 40, 6)
    for i in range(8):
        a = i * pi / 4
        g.tube("Cap screw", (c.x + 0.038 * cos(a), 0.038 * sin(a), 0.062), (c.x + 0.038 * cos(a), 0.038 * sin(a), 0.0645), 0.0030, "Bolt", n=6)
    arm = [(c.x - 0.004, -0.030, 0.004), (c.x - 0.008, -0.070, -0.014), (c.x - 0.004, -0.092, -0.050), (c.x, -0.093, -0.088)]
    g.line("Gimbal arm", k.curve(arm, 7), 0.0205, eye, 20)["flat"] = True
    g.tube("Tilt motor", c + Vector((0, -0.112, -0.004)), c + Vector((0, -0.070, -0.004)), 0.040, eye, 0.042, 36)
    g.tube("Tilt cap", c + Vector((0, -0.116, -0.004)), c + Vector((0, -0.112, -0.004)), 0.032, "Pewter", n=32)
    for i in range(6):
        a = i * pi / 3
        g.tube("Tilt screw", c + Vector((0.034 * cos(a), -0.1125, -0.004 + 0.034 * sin(a))), c + Vector((0.034 * cos(a), -0.1145, -0.004 + 0.034 * sin(a))), 0.0026, "Bolt", n=6)
    with k.placed(g, Matrix.Translation(c) @ Matrix.Rotation(0.10, 4, "Y")):
        turned(g, "Camera drum", [(-0.066, 0.020), (-0.060, 0.046), (-0.040, 0.066), (-0.010, 0.0745), (0.030, 0.072), (0.052, 0.063), (0.060, 0.056)], eye, 44, (0, 0, 0.006))
        k.prism(g, "Lower housing", [(-0.042, -0.030), (0.042, -0.030), (0.036, -0.088), (0.018, -0.100), (-0.018, -0.100), (-0.036, -0.088)], -0.034, 0.050, eye, (0.10, 0.22), 0.014, 5)
        turned(g, "Main lens hood", [(0.056, 0.055), (0.068, 0.053), (0.068, 0.045), (0.052, 0.042)], dark, 44, (0, 0, 0.006), caps=False)
        turned(g, "Main lens", [(0.053, 0.0430), (0.060, 0.034), (0.064, 0.018), (0.0655, 0.0006)], "Cobalt", 40, (0, 0, 0.006))
        turned(g, "Lens ring", [(0.054, 0.0445), (0.0615, 0.0430), (0.0555, 0.0400)], "Pewter", 40, (0, 0, 0.006), caps=False)
        turned(g, "Second lens hood", [(0.044, 0.026), (0.063, 0.025), (0.063, 0.020), (0.050, 0.019)], dark, 32, (0, 0, -0.066), caps=False)
        turned(g, "Second lens", [(0.053, 0.0200), (0.058, 0.014), (0.0605, 0.0005)], "Gold", 28, (0, 0, -0.066))
        for i in range(10):
            a = i * 2 * pi / 10
            turned(g, "Housing screw", [(0.0575, 0.0022), (0.0615, 0.0020)], "Bolt", 6, (0, 0.0600 * cos(a), 0.006 + 0.0600 * sin(a)))
        for y in (0.044, -0.044):
            for z in (-0.045, -0.075):
                g.tube("Side screw", (0.005, y * 0.92, z), (0.005, y * 0.985, z), 0.0025, "Bolt", n=6)
        drum = lambda u, v, gap: (u, (0.0745 + gap) * cos(v), 0.006 + (0.0745 + gap) * sin(v))
        seams(g, drum, [[(-0.012, i * 2 * pi / 40) for i in range(41)]], 0.0018, "Seal", 0.0008, 1)
    for f in (1, -1):
        g.line("Sensor bracket", k.curve([(0.520, f * 0.046, 0.030), (0.556, f * 0.060, 0.070), (0.600, f * 0.082, 0.064), (0.650, f * 0.122, 0.022)], 6), 0.0085, dark, 10)
        g.line("Bracket brace", [(0.530, f * 0.056, -0.004), (0.590, f * 0.092, 0.012), (0.646, f * 0.120, 0.018)], 0.0056, dark, 10)
        g.box("Bracket root", (0.520, f * 0.050, 0.018), (0.030, 0.022, 0.050), dark, 0.004)
        for z0, z1, r, m in ((-0.002, 0.018, 0.0290, dark), (-0.006, -0.002, 0.0270, eye), (0.018, 0.022, 0.0245, "Pewter")):
            g.tube("Sensor disc", (0.656, f * 0.127, z0), (0.656, f * 0.127, z1), r, m, n=32)
        g.tube("Sensor glass", (0.656, f * 0.127, -0.0085), (0.656, f * 0.127, -0.006), 0.0180, "LensBlue", n=28)

    # Mast: three servos round the shaft push a swashplate, which feathers a two-blade head.
    mx = 0.105
    g.tube("Mast ring", (mx, 0, 0.062), (mx, 0, 0.082), 0.058, dark, 0.055, 40)
    for i in range(18):
        a = i * 2 * pi / 18
        g.box("Ring gear", (mx + 0.0580 * cos(a), 0.0580 * sin(a), 0.074), (0.006, 0.007, 0.010), "Seal", rotation=Matrix.Rotation(a, 4, "Z"))
    g.tube("Mast", (mx, 0, 0.070), (mx, 0, 0.296), 0.0105, "Alloy", n=22)
    for i in range(3):
        a = pi / 3 + i * 2 * pi / 3
        turn = Matrix.Rotation(a, 4, "Z")
        at = lambda r, z, t=0.0, turn=turn: Vector((mx, 0, z)) + turn @ Vector((r, t, 0))
        g.box("Servo", at(0.037, 0.120), (0.030, 0.046, 0.066), frame, 0.004, turn)
        g.box("Servo lid", at(0.037, 0.155), (0.032, 0.048, 0.006), dark, 0.002, turn)
        g.box("Servo flange", at(0.037, 0.106), (0.012, 0.062, 0.005), dark, 0.001, turn)
        for t in (-0.0265, 0.0265):
            g.tube("Servo screw", at(0.037, 0.1085, t), at(0.037, 0.112, t), 0.0026, "Bolt", n=6)
        for j in range(3):
            g.box("Servo mark", at(0.0528, 0.112 + 0.009 * j), (0.0008, 0.026 - 0.006 * j, 0.0024), "Ice", rotation=turn)
        g.tube("Servo horn hub", at(0.050, 0.140, -0.012), at(0.060, 0.140, -0.012), 0.0065, "Steel", n=14)
        g.box("Servo horn", at(0.058, 0.143, 0.002), (0.004, 0.034, 0.008), "Alloy", 0.001, turn)
        low, high = at(0.060, 0.144, 0.016), at(0.038, 0.206, 0.008)
        g.tube("Servo rod", low, high, 0.0024, "Alloy", n=8)
        for p in (low, high):
            g.ball("Rod end", p, (0.0044,) * 3, "Steel", 12, 8)
        g.line("Servo lead", k.curve([at(0.030, 0.090, 0.020), at(0.054, 0.080, 0.026), at(0.062, 0.070, 0.010)], 4), 0.0020, "Hose", 6)
    for z0, z1, r, m in ((0.198, 0.206, 0.034, "Steel"), (0.206, 0.210, 0.030, tag), (0.210, 0.218, 0.031, "Alloy")):
        g.tube("Swashplate", (mx, 0, z0), (mx, 0, z1), r, m, n=36)
    head = 0.300
    start, r = len(g.parts), 1.130
    for i in range(2):
        with k.placed(g, Matrix.Rotation(0.42 + i * pi, 4, "Z")):
            rows = [(0.165, 0.014, 0.028, 0, 0.0120), (0.210, 0.018, 0.034, 0.001, 0.0095), (0.300, 0.024, 0.046, 0.003, 0.0080), (0.400, 0.036, 0.074, 0.006, 0.0085), (0.480, 0.043, 0.092, 0.009, 0.0090), (0.640, 0.042, 0.094, 0.014, 0.0085), (0.820, 0.032, 0.084, 0.021, 0.0075), (0.960, 0.014, 0.070, 0.027, 0.0062), (1.060, -0.010, 0.054, 0.032, 0.0050), (1.110, -0.030, 0.036, 0.034, 0.0036), (r, -0.044, 0.016, 0.035, 0.0018)]
            w = g.wing(k.smooth_rows(rows, 4), "GhostBlade", 1, "Rotor blade")
            for face in (1, -1):
                seams(g, lambda y, u, gap, face=face: w.at(y, u, face, gap), [[(0.20, 0.10), (0.40, 0.10), (1.06, 0.10)], [(0.40, 0.80), (1.02, 0.80)]], 0.0016, "GhostPanel", 0.0008, 0.05)
                w.stripe(1.030, 1.058, 0.03, 0.97, tag, face, 0.0008, "Tip band")
            wing_text(g, w, "GX-114", 0.33, 0.50, 0.050, "Fog")
            axis = Matrix.Rotation(pi / 2, 4, "Z")  # turned parts lie along x; the grips lie along the blade
            with k.placed(g, axis):
                turned(g, "Blade grip", [(0.034, 0.012), (0.036, 0.0165), (0.058, 0.0165), (0.060, 0.0205), (0.076, 0.0205), (0.078, 0.0160), (0.116, 0.0150), (0.118, 0.0185), (0.130, 0.0185), (0.133, 0.0140), (0.150, 0.0130)], "Seal", 28)
                for x, q in ((0.047, 0.0170), (0.068, 0.0212), (0.097, 0.0160), (0.124, 0.0190)):
                    g.torus("Grip band", (x, 0, 0), (1, 0, 0), q, 0.0011, "Alloy", 28, 5)
            for z in (0.0085, -0.0085):
                g.box("Blade cheek", (0, 0.166, z), (0.022, 0.052, 0.0045), "Launcher", 0.0015)
            for y in (0.152, 0.182):
                g.tube("Blade bolt", (0, y, -0.0140), (0, y, 0.0140), 0.0036, "Bolt", n=6)
            g.box("Pitch arm", (0.021, 0.064, 0), (0.026, 0.011, 0.009), "Alloy", 0.002)
            low, high = Vector((0.030, 0.018, -0.082)), Vector((0.032, 0.064, 0))
            g.tube("Pitch link", low, high, 0.0023, "Alloy", n=8)
            for p in (low, high):
                g.ball("Rod end", p, (0.0045,) * 3, "Steel", 12, 8)
    g.box("Head yoke", (0, 0, 0), (0.030, 0.074, 0.024), "Seal", 0.005, Matrix.Rotation(0.42, 4, "Z"))
    for z0, z1, q, m in ((-0.022, 0.018, 0.0170, "Launcher"), (0.018, 0.024, 0.0140, tag), (0.024, 0.031, 0.0080, "Bolt"), (-0.080, -0.072, 0.0300, "Steel")):
        g.tube("Head cap", (0, 0, z0), (0, 0, z1), q, m, n=28)
    g.rotor(start, (mx, 0, head), "Z", 1)

    # Satellite puck behind the mast.
    for z0, z1, q, m in ((0.062, 0.074, 0.0320, dark), (0.074, 0.134, 0.0265, "Pewter"), (0.134, 0.139, 0.0245, "Steel")):
        g.tube("Navigation puck", (-0.166, 0, z0), (-0.166, 0, z1), q, m, n=36)

    # The boom, and a raked fin that carries the tail motor.
    g.tube("Boom socket", (-0.285, 0, 0.008), (-0.345, 0, 0.010), 0.0310, dark, 0.0270, 32)
    boom = lambda x, a, gap: (x, (0.0205 + gap) * cos(a), 0.010 + 0.008 * (-0.33 - x) / 0.7 + (0.0205 + gap) * sin(a))
    g.loft("Boom", [[boom(x, i * 2 * pi / 30, 0) for i in range(30)] for x in (-0.300, -0.520, -0.760, -1.000)], frame, True, True)
    for x in (-0.352, -0.640, -0.944):
        g.tube("Boom clamp", boom(x, 0, -0.0205), boom(x - 0.016, 0, -0.0205), 0.0238, dark, n=30)
        g.tube("Clamp screw", (x - 0.008, -0.010, boom(x, pi / 2, 0)[2] + 0.004), (x - 0.008, 0.010, boom(x, pi / 2, 0)[2] + 0.004), 0.0028, "Bolt", n=8)
    for f, a0 in ((1, 0.0), (-1, pi)):
        stencil(g, boom, "KEEP CLEAR OF TAIL ROTOR", -0.795, a0 + 0.10 * f, 0.170, "Ice", True, 49.0 * f, f > 0, 0.0008)
        seams(g, boom, [[(-0.36, a0 - 0.55 * f), (-0.93, a0 - 0.55 * f)]], 0.0014, dark)
    fin = [(-0.952, 0.034), (-1.008, 0.034), (-1.062, 0.150), (-1.050, 0.178), (-1.016, 0.178), (-1.002, 0.156)]
    for f in (1, -1):
        with k.placed(g, Matrix.Translation((0, f * 0.013, 0))):
            plate(g, "Tail cheek", fin, 0.0065, frame, 0.10)
        face = k.sheet((0, f * 0.0163, 0), (-f, 0, 0), (0, 0, 1))
        hole = lambda x, h, q, f=f: rounded(-f * x - q, -f * x + q, h - q * 1.3, h + q * 1.3, 0.5)
        for x, h in ((-0.990, 0.060), (-1.004, 0.090), (-1.018, 0.120)):
            k.tile(g, "Lightening hole", face, hole(x, h, 0.0085)[:-1], "MissileBlack", 0.0007, (0, f, 0), 1, 0.05)
            seams(g, face, [hole(x, h, 0.0095)], 0.0016, "Steel")
        fasteners(g, face, [(-f * x, h) for x, h in ((-0.965, 0.044), (-0.997, 0.042), (-1.014, 0.152), (-1.050, 0.150), (-1.036, 0.170))], 0.0026)
    for z0, z1, q, m in ((0.034, 0.046, 0.0190, dark), (0.046, 0.092, 0.0165, "Pewter"), (0.092, 0.096, 0.0150, "Steel")):
        g.tube("Tail aerial", (-0.918, 0, z0), (-0.918, 0, z1), q, m, n=28)
    tail = Vector((-1.034, 0, 0.158))
    for y0, y1, q, m in ((-0.052, -0.018, 0.0290, dark), (-0.056, -0.052, 0.0230, "Pewter"), (-0.018, 0.022, 0.0170, "Seal"), (0.022, 0.034, 0.0100, "Alloy")):
        g.tube("Tail motor", tail + Vector((0, y0, 0)), tail + Vector((0, y1, 0)), q, m, n=32)
    for i in range(14):
        a = i * 2 * pi / 14
        g.box("Motor fin", tail + Vector((0.0290 * cos(a), -0.035, 0.0290 * sin(a))), (0.0050, 0.026, 0.0030), "Pewter", rotation=Matrix.Rotation(-a, 4, "Y"))
    k.propeller(g, tail + Vector((0, 0.044, 0)), 0.158, 0.030, 3, -1, "GhostBlade", tag, "Y", 0.5, 0.8, "Seal")
    g.line("Motor lead", k.curve([tail + Vector((0.010, -0.040, -0.022)), (-1.006, -0.030, 0.090), (-0.972, -0.026, 0.040), (-0.950, -0.018, 0.026)], 5), 0.0028, "Hose", 7)
    # The tail leg folds on its own knuckle.
    top, foot = Vector((-0.968, 0, -0.010)), Vector((-1.012, 0, -0.350))
    g.box("Leg hinge", top + Vector((0, 0, -0.004)), (0.030, 0.034, 0.026), dark, 0.005)
    g.tube("Hinge pin", top + Vector((0, -0.024, -0.008)), top + Vector((0, 0.024, -0.008)), 0.0062, "Bolt", n=12)
    with g.gear():
        g.torus("Leg lock", top.lerp(foot, 0.10), foot - top, 0.0110, 0.0034, tag, 20, 7)
        g.tube("Leg", top, foot, 0.0082, frame, 0.0070, 18)
        for t in (0.16, 0.90):
            g.tube("Leg sleeve", top.lerp(foot, t), top.lerp(foot, t + 0.05), 0.0106, dark, n=18)
        g.ball("Foot", foot, (0.0145, 0.0145, 0.0165), "Sole", 20, 12)
    k.quiet(g)


def lucas(g):
    """A delta of about 2.5 m span, measured from photographs: tube body, twin-cylinder pusher, a plate on each tip."""
    s, nose = 1.0, 1.52
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, panel, seam, dark = "LucasSkin", "LucasPanel", "LucasSeam", "LucasDark"
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.085, 0.098, 0.098, -0.098, 0, 1, 1), (0.14, 0.113, 0.113, -0.113, 0, 1, 1), (0.25, 0.134, 0.134, -0.134, 0, 1, 1), (0.42, 0.150, 0.150, -0.150, 0, 1, 1), (0.62, 0.157, 0.157, -0.157, 0, 1, 1),
        (1.20, 0.158, 0.160, -0.158, 0, 1, 1), (1.90, 0.158, 0.164, -0.158, 0, 1, 1), (2.45, 0.156, 0.160, -0.156, 0, 1, 1), (2.70, 0.150, 0.150, -0.150, 0, 1, 1)]), skin, 5, 72)
    body = hull.point
    round_seams(g, hull, [X(d) for d in (0.30, 0.56, 0.92)], seam, bolts=34)
    round_seams(g, hull, [X(d) for d in (1.42, 2.02, 2.52)], seam, 0.62, pi - 0.62, 16)
    round_seams(g, hull, [X(d) for d in (1.42, 2.02, 2.52)], seam, pi + 0.62, 2 * pi - 0.62, 16)
    seams(g, body, [[(X(0.32), a), (X(0.92), a)] for a in (0.0, pi)], 0.0020, seam)
    # A camera ball looks out of the nose through a bolted ring.
    turned(g, "Nose ring", [(X(0.098), 0.1035), (X(0.074), 0.1015), (X(0.070), 0.0960), (X(0.078), 0.0880)], panel, 48, caps=False)
    for i in range(12):
        a = (i + 0.5) * pi / 6
        turned(g, "Ring bolt", [(X(0.076), 0.0032), (X(0.0685), 0.0028)], "Bolt", 6, (0, 0.0945 * cos(a), 0.0945 * sin(a)))
    ball = lambda u, v, gap: (X(0.105) + (0.0895 + gap) * cos(u), (0.0895 + gap) * sin(u) * cos(v), (0.0895 + gap) * sin(u) * sin(v))
    turned(g, "Camera ball", [(X(0.105) + 0.0895 * cos(t * pi / 28), max(0.0004, 0.0895 * sin(t * pi / 28))) for t in range(14, -1, -1)], "Fog", 44)
    seams(g, ball, [[(1.05, i * 2 * pi / 40) for i in range(41)]], 0.0022, dark, 0.0008, 1)
    for y, z, r, glass in ((-0.018, -0.012, 0.030, "Lens"), (0.034, 0.018, 0.015, "LensBlue"), (0.030, -0.030, 0.012, "Gold")):
        way = Vector(((0.0895 ** 2 - y * y - z * z) ** 0.5, y, z))
        rim = (0.0895 ** 2 - r * r) ** 0.5  # where the ball's surface meets the window
        with k.placed(g, Matrix.Translation((X(0.105), 0, 0)) @ way.to_track_quat("X", "Z").to_matrix().to_4x4()):
            turned(g, "Lens rim", [(rim - 0.010, r * 1.20), (rim + 0.005, r * 1.16), (rim + 0.005, r)], "Seal", 32, caps=False)
            turned(g, "Lens glass", [(rim, r), (rim + 0.0040, r * 0.7), (rim + 0.0058, 0.0005)], glass, 32)

    # The delta: thick where it fairs into the body, thin at its tips, elevons across the back.
    rows = [(0.105, 0.90, 1.880, 0.000, 0.205), (0.150, 0.955, 1.825, 0.000, 0.182), (0.205, 1.030, 1.752, 0.000, 0.146), (0.280, 1.135, 1.650, 0.000, 0.116), (0.420, 1.332, 1.458, 0.000, 0.096), (0.700, 1.726, 1.074, 0.002, 0.074), (1.000, 2.148, 0.662, 0.004, 0.050), (1.215, 2.450, 0.366, 0.006, 0.032), (1.232, 2.475, 0.340, 0.006, 0.026)]
    for f in (1, -1):
        w = g.wing(k.smooth_rows(panelled(s, nose, rows), 3), skin, f, "Delta wing", None, borders=[0.12 + 0.035 * i for i in range(32)])
        w.obj["flat"] = True  # its shadow would smear over the body
        hinge = lambda y: 1 - 0.120 / sample(w.rows, y)[1]
        chordwise = lambda y, d: (sample(w.rows, y)[0] - X(d)) / sample(w.rows, y)[1]
        across = lambda d, y0, y1: [(lerp(y0, y1, i / 12), chordwise(lerp(y0, y1, i / 12), d)) for i in range(13)]  # straight joints, whatever the taper
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            line = [(lerp(0.30, 1.17, i / 16), hinge(lerp(0.30, 1.17, i / 16))) for i in range(17)]
            seams(g, on, [line, [line[0], (0.30, 0.992)], [line[-1], (1.17, 0.988)], [(0.735, hinge(0.735)), (0.735, 0.992)]], 0.0034, dark, 0.0012, 0.05, "Elevon hinge")
            fasteners(g, on, [(y, u - 0.022) for y, u in line[1:-1]], 0.0015)
            seams(g, on, [[(y, 0.05), (y, hinge(y))] for y in (0.45, 0.735, 1.02)] + [across(d, y0, y1) for d, y0, y1 in ((1.42, 0.26, 0.44), (1.86, 0.26, 0.74), (2.36, 0.26, 1.10))], 0.0018, seam, 0.0010, 0.04)
            fasteners(g, on, [(y + d, lerp(0.09, hinge(y) - 0.04, i / 22)) for y in (0.45, 0.735, 1.02) for d in (-0.009, 0.009) for i in range(23)], 0.0013)
            for y, d, a, b in ((0.60, 2.10, 0.075, 0.085), (0.88, 2.48, 0.070, 0.060), (0.38, 2.12, 0.045, 0.080)):
                hatch(g, on_wing(w, y, chordwise(y, d), face), -a, a, -b, b, seam, "Bolt", (5, 4), 0.12, 0.0020, r=0.0016)
            w.stripe(0.24, 1.21, 0.0, 0.020, panel, face, 0.0008, "Leading edge tape")
            for y in (0.60, 0.80):
                k.linkage(g, w, y, hinge(y), 0.085, 0.030, face, dark)
        for d, y, u in ((1.62, 0.30, 0.30), (2.18, 0.30, 0.66)):  # drain and vent slots
            c = Vector(w.at(y, u, 1, 0))
            g.box("Flush aerial", c + Vector((0, 0, 0.001)), (0.052, 0.016, 0.005), dark, 0.002, Matrix.Rotation(-0.5 * f if d < 2 else 1.57, 4, "Z"))
        tip_light(g, w, 1.205, 0.30, 0.8)
        for y, d in ((0.60, 2.26), (0.88, 2.20)):
            wing_text(g, w, "NO STEP", y, chordwise(y, d), 0.075, dark)
        wing_text(g, w, "LUCAS" if f > 0 else "FLM 136", 0.57, chordwise(0.57, 1.80), 0.190, dark)
        insignia(g, on_wing(w, 0.66, 0.42, -1), 0.062, dark, panel)

        # Six-sided plates stand on the tips, taller above than below.
        y = f * 1.236
        outline = [(X(2.455), 0.000), (X(2.600), 0.405), (X(2.835), 0.375), (X(2.850), -0.215), (X(2.640), -0.165)]
        with k.placed(g, Matrix.Translation((0, y, 0))):
            plate(g, "Tip plate", outline, 0.014, "LucasTip", 0.055)
        for d in (1, -1):
            wall = k.sheet((0, y + d * 0.0072, 0), (-d, 0, 0), (0, 0, 1))
            line = [(-d * X(2.70), 0.350), (-d * X(2.72), -0.160)]
            seams(g, wall, [line, [(-d * X(2.535), 0.140), (-d * X(2.815), 0.140)], [(-d * X(2.560), -0.075), (-d * X(2.815), -0.075)]], 0.0020, dark)
            fasteners(g, wall, [(-d * X(2.690 + 0.004 * i), lerp(0.335, -0.150, i / 14)) for i in range(15)] + [(-d * X(q), 0.0) for q in (2.52, 2.60, 2.68, 2.76)], 0.0030)
        wall = k.sheet((0, y + f * 0.0072, 0), (-f, 0, 0), (0, 0, 1))
        outward(k.letters(g, "FLM-07", 0.125, lambda a, b: wall(a - f * X(2.755) + 0.0 * f, b + 0.215, 0.0016), "Ice"), Vector((0, f, 0)))
        g.box("Plate bracket", (X(2.62), f * 1.222, 0.012), (0.120, 0.020, 0.010), "Pewter", 0.002)
        g.box("Plate bracket", (X(2.62), f * 1.222, -0.006), (0.120, 0.020, 0.010), "Pewter", 0.002)

    # Along the spine: satellite pucks, a flat-panel aerial in a raised tray, whips and hatches.
    crown = lambda d: body(X(d), pi / 2)[2]
    k.prism(g, "Aerial tray", [(-0.120, 0.120), (0.120, 0.120), (0.104, 0.186), (-0.104, 0.186)], X(2.36), X(1.86), skin, (0.6, -0.6), 0.010, 4)
    k.prism(g, "Flat-panel aerial", [(-0.090, 0.184), (0.090, 0.184), (0.086, 0.200), (-0.086, 0.200)], X(2.31), X(1.91), "BatWhite", (0, 0), 0.006, 4)
    lid = k.sheet((X(2.11), 0, 0.200), (1, 0, 0), (0, 1, 0))
    seams(g, lid, [rounded(-0.185, 0.185, -0.074, 0.074, 0.16)], 0.0018, "Fog")
    fasteners(g, k.sheet((X(2.11), 0, 0.186), (1, 0, 0), (0, 1, 0)), [(lerp(-0.23, 0.23, i / 8), y) for i in range(9) for y in (0.097, -0.097)], 0.0028)
    outward(k.letters(g, "DO NOT PAINT", 0.120, lambda a, b: lid(-b, a, 0.0014), "Pewter"), Vector((0, 0, 1)))
    for d, r, h, m in ((1.28, 0.034, 0.026, dark), (1.60, 0.026, 0.018, "Pewter")):
        g.tube("Puck base", (X(d), 0, crown(d) - 0.004), (X(d), 0, crown(d) + 0.004), r * 1.22, panel, n=36)
        g.tube("Navigation puck", (X(d), 0, crown(d) + 0.004), (X(d), 0, crown(d) + h), r, m, r * 0.90, 36)
        for i in range(6):
            a = i * pi / 3
            g.tube("Puck bolt", (X(d) + r * 1.1 * cos(a), r * 1.1 * sin(a), crown(d) + 0.004), (X(d) + r * 1.1 * cos(a), r * 1.1 * sin(a), crown(d) + 0.0065), 0.0024, "Bolt", n=6)
    for f in (1, -1):
        a = Vector(body(X(0.80), pi / 2 - f * 0.62))
        b = a + Vector((-0.060, f * 0.085, 0.165))
        g.tube("Whip base", a - (b - a) * 0.03, a.lerp(b, 0.14), 0.0120, dark, 0.0085, 18)
        g.tube("Whip aerial", a.lerp(b, 0.12), b, 0.0046, dark, 0.0040, 12)
        g.ball("Whip tip", b, (0.0052,) * 3, dark, 12, 8)
    for d0, d1, w in ((0.62, 0.86, 0.40), (1.02, 1.20, 0.55), (1.46, 1.84, 0.50)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (7, 6), 0.10, 0.0022, r=0.0018)
    for f, a0, a1 in both_sides(-0.55, 0.55):
        flank = hull.flank(f)
        hatch(g, body, X(0.86), X(0.64), lerp(a0, a1, 0.18), lerp(a0, a1, 0.60) if f > 0 else lerp(a0, a1, 0.82), seam, "Bolt", (5, 4), 0.12, 0.0020, r=0.0018)
        for d, up in ((0.40, -0.03), (0.47, 0.045)):  # static ports
            c = Vector(flank(X(d), up, 0.0004))
            g.tube("Port ring", c, c + Vector((0, f * 0.0016, 0)), 0.0115, "Pewter", n=24)
            g.tube("Port", c + Vector((0, f * 0.0016, 0)), c + Vector((0, f * 0.0022, 0)), 0.0070, "MissileBlack", n=20)
        stencil(g, flank, "SPEKTREWORKS", X(0.72), 0.085, 0.190, dark, True, 1.0, f > 0)
        stencil(g, flank, "STATIC PORT", X(0.435), -0.062, 0.070, "Red", True, 1.0, f > 0)

    # Underneath: the launch rail's shoes, a long bay cover, belly aerials and a pitot under the wing.
    keel = lambda d: body(X(d), DOWN)[2]
    hatch(g, body, X(1.92), X(1.10), DOWN - 0.62, DOWN + 0.62, seam, "Bolt", (14, 6), 0.08, 0.0026, panel, r=0.0020)
    hatch(g, body, X(0.86), X(0.62), DOWN - 0.55, DOWN + 0.55, seam, "Bolt", (6, 5), 0.10, 0.0022, r=0.0018)
    hatch(g, body, X(2.48), X(2.10), DOWN - 0.55, DOWN + 0.55, seam, "Bolt", (8, 5), 0.10, 0.0022, r=0.0018)
    for d in (1.00, 2.04):
        for f in (1, -1):
            c = Vector(body(X(d), DOWN + f * 0.45))
            g.box("Launch shoe", c - Vector((0, 0, 0.006)), (0.090, 0.022, 0.026), "Steel", 0.004)
            g.box("Shoe pad", c - Vector((0, 0, 0.021)), (0.080, 0.026, 0.006), dark, 0.002)
            for dx in (0.030, -0.030):
                g.tube("Shoe bolt", c + Vector((dx, f * 0.0105, -0.006)), c + Vector((dx, f * 0.0145, -0.006)), 0.0045, "Bolt", n=6)
    blade(g, X(0.98), 0.075, keel(0.98) + 0.020, 0.075, 0.050, dark, 0.35, False)
    blade(g, X(2.30), 0, keel(2.30) + 0.001, 0.070, 0.050, dark, 0.35, False)
    g.tube("Altimeter", (X(0.50), 0, keel(0.50) + 0.004), (X(0.50), 0, keel(0.50) - 0.007), 0.030, "Pewter", 0.027, 32)
    g.tube("Altimeter glass", (X(0.50), 0, keel(0.50) - 0.007), (X(0.50), 0, keel(0.50) - 0.0085), 0.021, "LensBlue", n=28)
    outward(k.letters(g, "LIFT HERE", 0.085, lambda a, b: body(X(2.06) + b, DOWN + a / 0.158, 0.0024), "Red"), Vector((0, 0, -1)))
    outward(k.letters(g, "FLM 136", 0.160, lambda a, b: body(X(1.50) + b, DOWN + a / 0.158, 0.0030), dark), Vector((0, 0, -1)))
    a = P(1.62, 0.52, -0.030)
    g.line("Pitot mast", k.curve([a, a + Vector((0.004, 0, -0.040)), a + Vector((0.030, 0, -0.060)), a + Vector((0.170, 0, -0.060))], 6), 0.0050, "Alloy", 12)
    g.box("Pitot foot", a + Vector((0, 0, -0.004)), (0.036, 0.016, 0.006), "Pewter", 0.002)
    for f in (1, -1):
        c = P(1.35, f * 0.21, -0.105)
        g.tube("Drain mast", c, c + Vector((-0.014, 0, -0.026)), 0.0034, "Alloy", 0.0024, 10)

    # The engine hangs in the open behind a scalloped firewall and turns a wooden propeller.
    turned(g, "Firewall", [(X(2.700), 0.146), (X(2.712), 0.146), (X(2.714), 0.139)], "Steel", 48)
    turned(g, "Engine bay", [(X(2.7145), 0.128), (X(2.7150), 0.0005)], "MissileBlack", 48, caps=False)
    for i in range(10):
        a = (i + 0.5) * pi / 5
        turned(g, "Firewall bolt", [(X(2.713), 0.0042), (X(2.720), 0.0036)], "Bolt", 6, (0, 0.134 * cos(a), 0.134 * sin(a)))
    k.boxer(g, (X(2.838), 0, 0.012), 0.170, 0.0, True)
    k.propeller(g, (X(2.972), 0, 0.012), 0.360, 0.066, 2, 1, "PropWood", "PropDark", "X", 1.05)
    k.quiet(g)


EXHIBITS = {
    "mq1b": ("MQ-1B", predator),
    "mq8b": ("MQ-8B", fire_scout_b),
    "mq8c": ("MQ-8C", fire_scout_c),
    "ghostx": ("Ghost-X", ghost),
    "lucas": ("LUCAS", lucas),
}
