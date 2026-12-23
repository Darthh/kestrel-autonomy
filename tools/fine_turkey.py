"""Detailed builders for the Bayraktar TB2, the Bayraktar Akinci and the TAI Aksungur.

Measured in metres from published three-view drawings and photographs, then scaled to hangar units. Like the rest of the
fleet they carry nothing: exterior art only, with bare pylons.
"""

from math import cos, pi, sin, tau

import bmesh
from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import DOWN, Hull, blade, both_sides, door, drawn, fasteners, hatch, joints, leg, louvres, on_wing, outward, panelled, propeller, round_seams, rounded, seams, stencil, tile, tip_light, turned, turret, wicks, wing_text
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "TurkRed": "c3222f", "TurkWhite": "eceeee",
    "Tb2Skin": "a6adb0", "Tb2Panel": "979fa3", "Tb2Seam": "656e74", "Tb2Dark": "31383d", "Tb2Ball": "8b9498",
    "AkiSkin": "b4babd", "AkiPanel": "a4abaf", "AkiSeam": "6f787e", "AkiDark": "32393e", "AkiDome": "c2c7c9", "AkiSoot": "8d9498",
    "AksSkin": "97a4ae", "AksPanel": "8995a0", "AksSeam": "5b6771", "AksDark": "2d353c", "AksRim": "b0372d", "AksSoot": "717d87",
    "BladeBlack": "23272b", "BladeTip": "d9dcdc",
}


def facing(at):
    return (Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))).normalized()


def roundel(g, at, r):
    """The red, white and red roundel on a surface at(across, up, gap)."""
    for i, (q, paint) in enumerate(((1.0, "TurkRed"), (0.74, "TurkWhite"), (0.40, "TurkRed"))):
        k.disc(g, at, q * r, paint, 0.0016 + 0.0005 * i)


def crescent(g, at, high):
    """The Turkish flag on a surface at(aft, up, gap), its crescent forward."""
    face = facing(at)
    spot = lambda x, y, gap: at((x - 0.75) * high, y * high, gap)  # x is measured from the hoist, in flag heights
    outward(g.patch("Flag", lambda u, v: spot(1.5 * u, v - 0.5, 0.0016), "TurkRed", 9, 6), face)["flat"] = True
    n, a0, b0 = 30, 0.564, 0.731
    rim = [spot(0.5 + 0.25 * cos(lerp(a0, tau - a0, i / n)), 0.25 * sin(lerp(a0, tau - a0, i / n)), 0.0022) for i in range(n + 1)]
    rim += [spot(0.5625 + 0.2 * cos(lerp(b0, tau - b0, i / n)), 0.2 * sin(lerp(b0, tau - b0, i / n)), 0.0022) for i in range(n + 1)]
    outward(g.mesh("Crescent", rim, [(i, i + 1, n + 2 + i, n + 1 + i) for i in range(n)], "TurkWhite"), face)["flat"] = True
    star = [spot(0.821 - q * cos(i * pi / 5), q * sin(i * pi / 5), 0.0022) for i in range(10) for q in (0.048 if i % 2 else 0.125,)]
    outward(g.mesh("Star", [spot(0.821, 0, 0.0022), *star], [(0, 1 + i, 1 + (i + 1) % 10) for i in range(10)], "TurkWhite"), face)["flat"] = True


def spinner(g, x0, x1, r, y, z, paint, blades, offset):
    """A pointed spinner from the propeller plane x0 to its tip x1, with a collar where each blade leaves it."""
    long = x1 - x0
    turned(g, "Spinner", [(x0 - long * 0.10, r * 0.98), (x0, r), (x0 + long * 0.22, r * 0.93), (x0 + long * 0.50, r * 0.70), (x0 + long * 0.78, r * 0.38), (x0 + long * 0.95, r * 0.12), (x1, 0.0005)], paint, 36, (0, y, z))
    g.torus("Spinner joint", (x0 - long * 0.04, y, z), (1, 0, 0), r * 1.0, r * 0.022, "Steel", 40, 5)
    for i in range(blades):
        a = offset + i * tau / blades
        c = Vector((x0 + long * 0.10, y + r * 0.90 * cos(a), z + r * 0.90 * sin(a)))
        g.tube("Blade collar", c, c + Vector((0, cos(a), sin(a))) * r * 0.24, r * 0.22, "Steel", n=18)


def stub(g, a, way, r, long, paint="Burnt"):
    """An exhaust stub that opens along `way`."""
    a, way = Vector(a), Vector(way).normalized()
    u = way.orthogonal().normalized()
    v = way.cross(u)
    rings = [[a + way * d + q * (cos(i * tau / 24) * u + sin(i * tau / 24) * v) for i in range(24)] for d, q in ((-long * 0.4, r), (long, r), (long * 1.03, r * 0.86), (long * 0.1, r * 0.84))]
    g.loft("Exhaust stub", rings, paint, False, False)
    g.mesh("Exhaust throat", rings[-1], [tuple(range(24)), tuple(range(23, -1, -1))], "MissileBlack")
    g.torus("Exhaust collar", a + way * long * 0.12, way, r * 1.04, r * 0.10, "Steel", 24, 6)


def probe(g, a, b, r, paint, vane=0.5):
    """An air-data boom from `a` to its tip `b`, with a pair of vanes on it."""
    a, b = Vector(a), Vector(b)
    g.tube("Air-data boom", a, a.lerp(b, 0.62), r, paint, r * 0.72, 16)
    g.tube("Air-data probe", a.lerp(b, 0.62), b, r * 0.66, "Alloy", r * 0.28, 12)
    for t, axis in ((vane, Vector((0, 0, 1))), (vane + 0.12, Vector((0, 1, 0)))):
        c = a.lerp(b, t)
        g.torus("Vane collar", c, b - a, r * 1.0, r * 0.25, "Steel", 16, 5)
        g.tube("Vane shaft", c, c + axis * r * 3.6, r * 0.24, "Alloy", n=8)
        g.box("Vane", c + axis * r * 3.6 - Vector((r * 1.7, 0, 0)), (r * 4.4, r * 0.3 if axis.z else r * 1.9, r * 1.9 if axis.z else r * 0.3), "Seal")


def dome(g, c, r, paint="BatWhite", flat=0.62):
    g.tube("Antenna plate", Vector(c) - Vector((0, 0, 0.0015)), Vector(c) + Vector((0, 0, 0.0008)), r * 1.18, "Pewter", n=26)
    g.ball("Antenna dome", c, (r, r, r * flat), paint, 18, 8)


def strobe(g, c, up=1, r=0.0062, paint="Red"):
    c = Vector(c)
    g.tube("Strobe base", c - Vector((0, 0, up * 0.003)), c + Vector((0, 0, up * 0.003)), r * 1.25, "Alloy", n=16)
    g.ball("Strobe", c + Vector((0, 0, up * 0.003)), (r, r, r * 1.15), paint, 12, 6)


def fairing(g, c, long, r, paint, name="Actuator fairing"):
    """A teardrop along the flow, over a hinge or an actuator."""
    Hull(g, name, [(c[0] + long * t, r * q, r * q, r * q, c[2], 1, 1) for t, q in ((-0.55, 0.08), (-0.40, 0.45), (-0.12, 0.85), (0.15, 1), (0.36, 0.80), (0.50, 0.08))], paint, 2, 12, c[1]).obj["flat"] = True


def open_root(wing):
    """Take the cap off the root of a half that meets its twin, so the skin runs on across the join."""
    mesh = wing.obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(abs(v.co.y) < 1e-6 for v in f.verts)], context="FACES_ONLY")
    bm.to_mesh(mesh)
    bm.free()


def on_fin(fin, z, u, face):
    """A fin's skin as a surface of (aft, up) about height z and chord u."""
    chord = sample(fin.rows, z)[1]
    return lambda a, b, gap: fin.at(z + b, u + a / chord, face, gap)


def drains(g, body, spots):
    for x, a in spots:
        c = Vector(body(x, a))
        g.tube("Drain mast", c + Vector((0, 0, 0.002)), c + Vector((-0.009, 0, -0.014)), 0.0021, "Alloy", 0.0015, 8)


def tb2(g):
    s, nose = 4.0 / 12.0, 3.0
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, panel, seam, dark = "Tb2Skin", "Tb2Panel", "Tb2Seam", "Tb2Dark"
    step = tau / 72
    # A broad body that spreads into the wing, under a ridge that grows into the engine's cowl.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.02, -0.07, -0.13, -0.10, 1, 1), (0.04, 0.10, -0.010, -0.160, -0.10, 1, 1), (0.12, 0.18, 0.050, -0.183, -0.10, 1, 0.95), (0.30, 0.29, 0.150, -0.200, -0.10, 1, 0.86), (0.55, 0.38, 0.255, -0.205, -0.10, 1, 0.80),
        (0.90, 0.455, 0.355, -0.205, -0.095, 1, 0.76), (1.30, 0.485, 0.425, -0.195, -0.085, 1, 0.76), (1.75, 0.50, 0.465, -0.180, -0.070, 1, 0.78), (2.20, 0.50, 0.485, -0.150, -0.050, 1, 0.80), (2.70, 0.47, 0.480, -0.110, -0.020, 1, 0.84),
        (3.20, 0.40, 0.400, -0.050, 0.040, 1, 0.90), (3.55, 0.30, 0.340, 0.010, 0.100, 1, 0.95), (3.72, 0.20, 0.280, 0.060, 0.140, 1, 1)]),
        skin, 4, 72, holes=[(X(1.10), X(0.34), DOWN - 3 * step, DOWN + 3 * step, 0.040, "Bay")])
    body = hull.point
    crown, keel = (lambda d: body(X(d), pi / 2)[2]), (lambda d: body(X(d), DOWN)[2])
    seams(g, body, [[(X(0.12), a), (X(1.9), a)] for a in (0.02, pi - 0.02)], 0.0026, seam)
    round_seams(g, hull, [X(0.24), X(1.42)], seam, 0.02, pi - 0.02, 28)
    round_seams(g, hull, [X(d) for d in (0.26, 1.18, 1.80, 2.45)], seam, pi + 0.10, tau - 0.10, 24)
    # The nose hatch, wide at its rear, then small covers along the back.
    lid = [(X(0.30), pi / 2 - 0.55), (X(0.34), pi / 2 - 0.72), (X(0.76), pi / 2 - 0.86), (X(0.82), pi / 2 - 0.74)]
    lid += [(x, pi - a) for x, a in reversed(lid)]
    seams(g, body, [[*lid, lid[0]]], 0.0028, seam)
    fasteners(g, body, [(lerp(p[0], q[0], i / 6), lerp(p[1], q[1], i / 6) + (0.05 if p[1] < pi / 2 else -0.05)) for p, q in zip(lid, lid[1:]) for i in range(6)], 0.0018)
    hatch(g, body, X(1.18), X(1.06), pi / 2 - 0.20, pi / 2 + 0.20, seam, "Bolt", (3, 4), 0.16, 0.0020, panel, r=0.0016)
    for d, r in ((0.17, 0.0075), (1.30, 0.0140)):
        dome(g, (X(d), 0, crown(d) - 0.001), r)

    # The ridge and the cowl, with an intake sunk into the top and the propeller's shaft behind.
    cowl = Hull(g, "Engine cowl", drawn(s, nose, [
        (1.42, 0.03, 0.450, 0.40, 0.43, 1, 1), (1.55, 0.105, 0.482, 0.36, 0.42, 1, 1), (1.90, 0.150, 0.520, 0.36, 0.42, 1, 1), (2.50, 0.195, 0.562, 0.34, 0.42, 0.96, 1), (2.95, 0.235, 0.588, 0.30, 0.41, 0.90, 0.95), (3.10, 0.290, 0.598, 0.22, 0.38, 0.80, 0.88),
        (3.25, 0.355, 0.606, 0.14, 0.35, 0.72, 0.80), (3.48, 0.385, 0.610, 0.08, 0.33, 0.68, 0.76), (3.68, 0.365, 0.600, 0.07, 0.32, 0.70, 0.78), (3.79, 0.320, 0.570, 0.09, 0.32, 0.78, 0.84), (3.84, 0.275, 0.535, 0.12, 0.32, 0.85, 0.9)]), skin, 4, 72)
    k.second_paint(g, cowl.obj, "MissileBlack", lambda c: c.x < X(3.8399))
    cowl.obj["flat"] = True  # its shadow would break up on the wide back it lies on
    top = cowl.point
    k.drill(g, cowl.obj, [[(X(2.70), 0.030 * s), (X(2.86), 0.075 * s), (X(3.03), 0.165 * s), (X(3.03), -0.165 * s), (X(2.86), -0.075 * s), (X(2.70), -0.030 * s)]], lambda x, y, z: (x, y, z), 0.505 * s, 0.70 * s, dark)
    g.box("Intake mouth", (X(3.026), 0, 0.545 * s), (0.003, 0.300 * s, 0.075 * s), "MissileBlack")
    for y in (-0.10, -0.05, 0, 0.05, 0.10):
        g.box("Intake vane", (X(3.018), y * s, 0.545 * s), (0.006, 0.0014, 0.070 * s), "Steel")
    round_seams(g, cowl, [X(3.14), X(3.74)], seam, -0.35, pi + 0.35, 30)
    seams(g, top, [[(X(3.14), a), (X(3.74), a)] for a in (0.62, pi - 0.62)] + [[(X(1.50), a), (X(2.98), a)] for a in (0.12, pi - 0.12)], 0.0022, seam)
    fasteners(g, top, [(X(lerp(1.60, 2.94, i / 26)), a) for i in range(27) for a in (0.24, pi - 0.24)], 0.0016)
    for d0, d1, w in ((1.66, 1.98, 0.62), (2.08, 2.62, 0.62), (3.22, 3.66, 0.50)):
        hatch(g, top, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (6, 5), 0.12, 0.0020, r=0.0016)
    dome(g, (X(2.24), 0, top(X(2.24), pi / 2)[2] - 0.001), 0.0145)
    strobe(g, (X(3.44), 0, top(X(3.44), pi / 2)[2]), 1)
    blade(g, X(1.52), 0, crown(1.52) + 0.004, 0.034, 0.030, skin, 0.4)
    x, z = X(3.84), 0.325 * s
    turned(g, "Cooling ring", [(x + 0.012, 0.086), (x - 0.004, 0.083), (x - 0.005, 0.075), (x + 0.014, 0.072)], dark, 44, (0, 0, z), caps=False)
    for i in range(12):  # what shows of the engine through the cooling gap
        a = i * tau / 12
        g.box("Cooling fin", (x - 0.001, 0.060 * cos(a), z + 0.060 * sin(a)), (0.004, 0.020, 0.0030), "Titanium", rotation=None)
    turned(g, "Gearbox", [(x + 0.004, 0.046), (x - 0.016, 0.044), (x - 0.020, 0.036), (X(3.94), 0.034)], "Pewter", 32, (0, 0, z))
    for i in range(8):
        a = i * tau / 8
        turned(g, "Gearbox bolt", [(x - 0.016, 0.003), (x - 0.021, 0.003)], "Bolt", 6, (0, 0.040 * cos(a), z + 0.040 * sin(a)))
    long = X(3.98) - X(4.26)
    turned(g, "Spinner", [(X(3.94), 0.0385), (X(3.98), 0.0400), (X(3.98) - long * 0.3, 0.0365), (X(3.98) - long * 0.62, 0.0250), (X(3.98) - long * 0.88, 0.0105), (X(4.26), 0.0006)], "TurkWhite", 36, (0, 0, z))
    g.torus("Spinner joint", (X(3.955), 0, z), (1, 0, 0), 0.0392, 0.0011, "Steel", 36, 5)
    propeller(g, (X(3.98), 0, z), 0.87 * s, 0.128 * s, 2, 1, "BladeBlack", "BladeTip", "X", 0.75, 0.9)

    for f, a0, a1 in both_sides(0.0, 1.0):
        flank, side = hull.flank(f), cowl.flank(f)
        stencil(g, flank, "BAYRAKTAR", X(1.03), 0.030, 0.190, dark, True, 1.0, f > 0)
        stencil(g, flank, "TB2", X(1.52), 0.030, 0.062, "TurkRed", True, 1.0, f > 0)
        for d, up in ((0.40, -0.012), (1.86, 0.045)):
            stencil(g, flank, "NO STEP", X(d), up, 0.030, "Red", True, 1.0, f > 0)
        for d0, d1, u0, u1 in ((0.50, 0.66, 0.012, 0.044), (1.60, 1.76, 0.050, 0.085)):
            seams(g, flank, [rounded(X(d1), X(d0), u0, u1, 0.25)], 0.0020, seam)
            fasteners(g, flank, [(lerp(X(d1) + 0.007, X(d0) - 0.007, i / 3), v) for i in range(4) for v in (u0 + 0.006, u1 - 0.006)], 0.0015)
        fasteners(g, flank, [(X(0.34), 0.012), (X(0.40), 0.020)], 0.0042, "Seal")
        roundel(g, lambda a, b, gap, side=side: side(X(3.42) - a, 0.020 + b, gap), 0.034)
        louvres(g, side, X(3.70), X(3.56), 0.010, 0.062, 5, dark, 0.0030)
        louvres(g, side, X(3.34), X(3.20), -0.030, -0.006, 5, dark, 0.0030)
        # A radiator scoop on each side of the exhaust, under the cowl.
        a, b = P(3.30, f * 0.32, -0.045), P(3.70, f * 0.30, 0.035)
        with k.placed(g, Matrix.Translation(a.lerp(b, 0.5)) @ Matrix.Rotation(-0.20, 4, "Y")):
            g.box("Radiator scoop", (0, 0, 0), (0.125, 0.066, 0.044), skin, 0.009)
            for t, q in ((0.0628, "MissileBlack"), (-0.0628, "MissileBlack")):
                g.box("Scoop mouth", (t, 0, -0.003), (0.0012, 0.054, 0.028), q)
            for i in range(9):
                g.box("Radiator fin", (0.0636, (i - 4) * 0.0062, -0.003), (0.0010, 0.0010, 0.027), "Titanium")
            for i in range(3):
                g.box("Scoop slat", (-0.030 - 0.012 * i, 0, -0.0222), (0.006, 0.046, 0.0016), dark)
    stub(g, P(3.40, 0, -0.030), (-1, 0, -0.42), 0.0135, 0.050)
    g.box("Exhaust shield", P(3.42, 0, -0.012), (0.105, 0.052, 0.006), "Burnt", 0.002)

    # Belly: the camera ball, covers, aerials, drains.
    turret(g, (X(1.48), 0, -0.262 * s), 0.233 * s, "Tb2Ball", 0.30, 0.012)
    seams(g, body, [[(X(1.48) + 0.094 * cos(i * tau / 40), DOWN + 0.62 * sin(i * tau / 40)) for i in range(41)]], 0.0022, seam)
    for d0, d1, w in ((1.86, 2.36, 0.62), (2.52, 2.80, 0.28), (2.86, 3.16, 0.28)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (6, 7), 0.10, 0.0022, r=0.0018)
    for d, h, w in ((1.98, 0.040, 0.034), (2.66, 0.032, 0.030)):
        blade(g, X(d), 0, keel(d) + 0.001, h, w, "Tb2Panel", 0.4, False)
    dome(g, (X(2.28), 0, keel(2.28) + 0.001), 0.015)
    strobe(g, (X(3.05), 0, keel(3.05)), -1)
    drains(g, body, [(X(2.46), DOWN - 0.5), (X(2.46), DOWN + 0.5), (X(3.22), DOWN + 0.2)])
    probe(g, P(0.02, 0, -0.10), P(-0.95, 0, -0.10), 0.0048, "BatWhite", 0.42)
    turned(g, "Boom socket", [(X(0.06), 0.0140), (X(-0.03), 0.0090), (X(-0.05), 0.0052)], "Steel", 20, (0, 0, -0.10 * s))

    # The wing grows out of the body, kinks up to the booms, then runs straight to square tips.
    rows = smooth_rows(panelled(s, nose, [(0.28, 1.42, 2.18, 0.020, 0.200), (0.50, 1.68, 1.86, 0.040, 0.165), (0.65, 1.92, 1.56, 0.075, 0.135), (0.80, 2.13, 1.31, 0.118, 0.112), (0.98, 2.31, 1.09, 0.170, 0.092), (1.14, 2.43, 0.95, 0.212, 0.080), (1.30, 2.52, 0.850, 0.243, 0.073),
        (1.65, 2.555, 0.815, 0.264, 0.070), (3.60, 2.67, 0.735, 0.366, 0.061), (5.60, 2.79, 0.655, 0.472, 0.050), (5.92, 2.81, 0.638, 0.489, 0.044), (6.00, 2.835, 0.585, 0.493, 0.022)]), 3)
    boom_y = 1.14
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[s * (1.4 + 0.25 * i) for i in range(18)])
        m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
        joints(g, w, seam, dark, [m(3.74, 4.99, 0.76), m(5.01, 5.86, 0.76), m(1.44, 3.60, 0.76)], [m(1.24, 5.9, 0.11), m(1.24, 5.7, 0.40)], [(y * s, 0.02, 0.76) for y in (1.24, 1.9, 2.6, 3.65, 4.4, 5.3)] + [(1.265 * s, 0.02, 0.98)], [m(1.3, 5.85, 0.135, 62), m(1.35, 5.7, 0.425, 58), m(1.3, 5.8, 0.735, 60)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (1.45, 2.05, 2.8, 3.85, 4.65):
                hatch(g, on, y * s, (y + 0.36) * s, 0.47, 0.69, seam, "Bolt", (4, 3), 0.14, 0.0017, r=0.0013)
            w.stripe(1.35 * s, 5.88 * s, 0.0, 0.030, panel, face, 0.0008, "Leading edge strip")
            # Covers on the blended root.
            hatch(g, on, 0.58 * s, 0.74 * s, 0.30, 0.46, seam, "Bolt", (3, 4), 0.14, 0.0020, r=0.0016)
            hatch(g, on, 0.60 * s, 0.84 * s, 0.54, 0.74, seam, "Bolt", (4, 4), 0.14, 0.0020, r=0.0016)
        seams(g, lambda y, u, gap: w.at(y, u, 1, gap), [[(0.52 * s, 0.24), (0.92 * s, 0.10)], [(0.52 * s, 0.80), (0.98 * s, 0.86)]], 0.0022, seam)
        g.tube("Lifting point", Vector(w.at(1.0 * s, 0.30, 1, -0.001)), Vector(w.at(1.0 * s, 0.30, 1, 0.0014)), 0.0085, "TurkWhite", n=24)
        g.tube("Lifting eye", Vector(w.at(1.0 * s, 0.30, 1, 0.0014)), Vector(w.at(1.0 * s, 0.30, 1, 0.0018)), 0.0040, "Seal", n=16)
        for y in (3.80, 4.92, 5.10, 5.80):
            c = Vector(w.at(y * s, 0.78, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.0015), 0.085, 0.0068, skin)
        for y in (1.62, 2.05):
            low = w.at(y * s, 0.4, -1, 0)[2]
            k.pylon(g, X(2.62), X(3.12), low + 0.006, low - 0.036, f * y * s, 0.018, panel, seam)
        c = Vector(w.at(2.62 * s, 0.02, 1, 0))
        g.tube("Pitot tube", c, c + Vector((0.050, 0, 0)), 0.0022, "Alloy", 0.0012, 10)
        wicks(g, w, [s * (4.3 + 0.38 * i) for i in range(5)], 0.024)
        tip_light(g, w, 5.96 * s, 0.22, 0.9)
        at = on_wing(w, 3.45 * s, 0.42, 1)
        roundel(g, at, 0.040)
        roundel(g, on_wing(w, 3.45 * s, 0.42, -1), 0.040)

        # A slim boom from the wing to each foot of the tail, with its red bands.
        boom = Hull(g, "Tail boom", drawn(s, nose, [(2.72, 0.005, 0.26, 0.24, 0.250, 1, 1), (2.84, 0.045, 0.300, 0.200, 0.250, 1, 1), (3.05, 0.066, 0.318, 0.184, 0.251, 1, 1), (3.60, 0.066, 0.320, 0.186, 0.253, 1, 1), (5.40, 0.056, 0.334, 0.222, 0.278, 1, 1), (6.40, 0.050, 0.342, 0.242, 0.292, 1, 1), (6.56, 0.036, 0.330, 0.258, 0.294, 1, 1), (6.60, 0.008, 0.300, 0.286, 0.294, 1, 1)]), skin, 3, 32, f * boom_y * s)
        for d in (3.74, 4.35):
            boom.band(X(d), 0.030, "TurkRed", 0.0009, "Boom band")
        for d in (3.46, 5.58):
            boom.band(X(d), 0.0026, seam, 0.0010, "Boom joint")
            fasteners(g, boom.point, [(X(d) + e, i * tau / 10) for i in range(10) for e in (-0.008, 0.008)], 0.0015)
        flank = boom.flank(f)
        stencil(g, flank, "BAYRAKTAR TB2", X(4.96), 0.0, 0.310, dark, True, 1.0, f > 0)
        hatch(g, boom.point, X(4.24), X(3.92), pi / 2 - 0.5, pi / 2 + 0.5, seam, "Bolt", (4, 2), 0.16, 0.0016, r=0.0012)

        # Half of the tail: an upturned V whose top joins the other half.
        tail = g.wing(panelled(s, nose, [(0.0, 5.78, 0.55, 1.405, 0.050), (0.06, 5.775, 0.56, 1.350, 0.056), (1.06, 5.70, 0.865, 0.385, 0.066), (1.17, 5.69, 0.895, 0.275, 0.064), (1.205, 5.71, 0.86, 0.240, 0.030)]), skin, f, "Tail", None, borders=[s * (0.1 + 0.08 * i) for i in range(12)])
        joints(g, tail, seam, dark, [(0.12 * s, 0.98 * s, 0.68)], [(0.08 * s, 1.08 * s, 0.13)], [(y * s, 0.03, 0.68) for y in (0.36, 0.76)], [(0.1 * s, 1.0 * s, 0.155, 20), (0.12 * s, 0.98 * s, 0.655, 20)])
        for face in (1, -1):
            chord = lambda y: sample(tail.rows, y)[1]
            on = lambda y, u, face=face: lambda a, b, gap: tail.at(y * s - b * 0.707, u + a / chord(y * s), face, gap)
            crescent(g, on(0.42, 0.36), 0.058)
            for y, text, wide in ((0.66, "TB2-07", 0.070), (0.88, "BAYKAR", 0.080)):
                read = lambda a, b, y=y, face=face: tail.at(y * s - b * 0.707, 0.36 + f * face * a / chord(y * s), face, 0.0020)
                outward(k.letters(g, text, wide, read, dark), Vector(tail.at(y * s, 0.36, face, 0.01)) - Vector(tail.at(y * s, 0.36, face, 0)))
        for y in (0.34, 0.80):
            c = Vector(tail.at(y * s, 0.66, 1, 0))
            fairing(g, (c.x, c.y, c.z + 0.002), 0.080, 0.0066, skin)
        wicks(g, tail, [s * (0.3 + 0.22 * i) for i in range(4)], 0.020)
        foot = P(6.02, f * boom_y, 0.300)
        g.ball("Tail foot", foot, (0.140, 0.0205, 0.0205), skin, 32, 12)

        # Main legs lean out of the wing roots; each has a small door on its strut.
        slot = [(X(3.20), DOWN + f * 0.34), (X(2.62), DOWN + f * 0.34), (X(2.62), DOWN + f * 0.66), (X(3.20), DOWN + f * 0.66)]
        with g.gear():
            tile(g, "Gear slot", body, slot, "MissileBlack", 0.0014, (0, 0, -1), 4, 0.04)
        k.shut(g, body, slot, skin, seam)
        leg(g, P(2.98, f * 0.23, -0.06), P(2.80, f * 1.0, -0.645), 0.145 * s, 0.078 * s, skin, side=f, braces=((P(3.14, f * 0.22, -0.04), 0.44), (P(2.72, f * 0.22, -0.09), 0.36)), thick=0.66, spokes=5)
        q = Vector(body(X(2.9), DOWN + f * 0.34))
        door(g, (X(3.18), q.y, q.z), (X(2.64), q.y, q.z), (0, f * 0.006, -0.040), skin, f, 3, 0.0024)
        c = Vector(body(X(0.72), DOWN + f * 3 * step))
        door(g, (X(1.08), c.y, c.z), (X(0.36), c.y, c.z), (0, f * 0.034, -0.026), skin, -f, 5, 0.0024)
    g.tube("Tail joint", P(5.80, 0, 1.412), P(6.33, 0, 1.392), 0.0105, dark, 0.0085, 20)
    strobe(g, P(5.95, 0, 1.43), 1, 0.0052)
    # The nose wheel folds back into the bay behind it.
    a0, a1 = DOWN - 3 * step, DOWN + 3 * step
    k.shut(g, body, [(X(1.10), a0), (X(0.34), a0), (X(0.34), a1), (X(1.10), a1)], skin, seam, [[(X(1.10), DOWN), (X(0.34), DOWN)]])
    leg(g, P(0.62, 0, -0.10), P(0.80, 0, -0.655), 0.132 * s, 0.072 * s, skin, braces=((P(0.98, 0.05, -0.12), 0.62), (P(0.98, -0.05, -0.12), 0.62)), thick=0.72, spokes=5, lamp=True)
    for f in (1, -1):
        g.line("Bay pipe", [P(0.40, f * 0.07, -0.09), P(0.72, f * 0.085, -0.085), P(1.05, f * 0.07, -0.09)], 0.0014, "Wire" if f > 0 else "Alloy", 6)
    k.quiet(g)


def akinci(g):
    s, nose = 4.28 / 20.0, 5.4
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, panel, seam, dark = "AkiSkin", "AkiPanel", "AkiSeam", "AkiDark"
    step = tau / 80
    # A whale-shaped body: a drooped radar nose, a high back over the satellite dish, a long tapering tail.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.015, -0.44, -0.50, -0.470, 1, 1), (0.05, 0.100, -0.365, -0.545, -0.465, 1, 1), (0.15, 0.180, -0.268, -0.570, -0.450, 1, 1), (0.34, 0.265, -0.140, -0.585, -0.415, 1, 0.98), (0.75, 0.385, 0.130, -0.578, -0.320, 1, 0.94), (1.23, 0.490, 0.355, -0.550, -0.230, 1, 0.90),
        (1.80, 0.565, 0.505, -0.545, -0.165, 1, 0.84), (2.30, 0.610, 0.605, -0.548, -0.125, 1, 0.80), (3.20, 0.670, 0.705, -0.556, -0.085, 1, 0.76), (4.30, 0.715, 0.775, -0.568, -0.060, 1, 0.74), (5.20, 0.695, 0.775, -0.570, -0.055, 1, 0.74), (5.80, 0.625, 0.715, -0.570, -0.045, 1, 0.76),
        (6.40, 0.550, 0.625, -0.568, -0.035, 1, 0.78), (7.15, 0.490, 0.530, -0.552, -0.020, 1, 0.80), (8.00, 0.435, 0.445, -0.510, 0.000, 1, 0.84), (8.86, 0.385, 0.370, -0.435, 0.010, 1, 0.88), (9.90, 0.310, 0.300, -0.300, 0.030, 1, 0.94), (10.60, 0.250, 0.280, -0.160, 0.070, 1, 1), (11.30, 0.185, 0.250, -0.040, 0.110, 1, 1), (11.95, 0.110, 0.215, 0.080, 0.150, 1, 1), (12.10, 0.040, 0.175, 0.125, 0.150, 1, 1)]),
        skin, 2, 80, holes=[(X(2.52), X(1.52), DOWN - 3 * step, DOWN + 3 * step, 0.055, "Bay")])
    body = hull.point
    crown, keel = (lambda d: body(X(d), pi / 2)[2]), (lambda d: body(X(d), DOWN)[2])
    height = lambda x, z, gap, f: hull.flank(f)(x, z - sample(hull.rows, x)[3], gap)  # the side by its true height
    k.second_paint(g, hull.obj, panel, lambda c: c.x > X(1.20))
    round_seams(g, hull, [X(d) for d in (1.22, 2.95, 5.55, 7.00, 8.72, 9.80)], seam, bolts=44)
    seams(g, body, [[(X(1.24), a), (X(9.8), a)] for a in (0.0, pi)], 0.0024, seam)
    seams(g, body, [[(X(7.1), pi / 2), (X(9.8), pi / 2)], [(X(1.3), pi / 2), (X(3.2), pi / 2)]], 0.0020, seam)
    cover = Hull(g, "Dish cover", drawn(s, nose, [(3.32, 0.02, 0.722, 0.62, 0.706, 1, 1), (3.42, 0.14, 0.760, 0.55, 0.696, 1, 1), (3.70, 0.29, 0.806, 0.50, 0.660, 1, 1), (4.10, 0.4, 0.838, 0.50, 0.608, 1, 1), (4.45, 0.435, 0.848, 0.50, 0.588, 1, 1), (4.80, 0.37, 0.846, 0.50, 0.640, 1, 1), (5.10, 0.23, 0.825, 0.55, 0.716, 1, 1), (5.32, 0.03, 0.775, 0.65, 0.756, 1, 1)]), "AkiDome", 4, 56)
    cover.obj["flat"] = True
    ledge = [(X(lerp(3.36, 5.29, i / 30)), f) for f in (1, -1) for i in (range(31) if f > 0 else range(30, -1, -1))]
    edge = []
    for x, f in ledge:  # where the cover meets the back, by its width there
        wide = sample(cover.rows, x)[0] * 0.97
        edge.append((x, pi / 2 - f * min(1.2, wide / sample(hull.rows, x)[0])))
    fasteners(g, body, edge[::2], 0.0018, lift=0.004)
    round_seams(g, cover, [X(4.45)], seam, 0.35, pi - 0.35, 18)

    # Covers along the back and the belly.
    for d0, d1, w in ((5.70, 6.30, 0.42), (6.40, 6.90, 0.42), (9.00, 9.25, 0.40), (9.32, 9.58, 0.40)):
        for f in (1, -1):
            a, b = pi / 2 - f * 0.10, pi / 2 - f * (0.10 + w)
            hatch(g, body, X(d1), X(d0), min(a, b), max(a, b), seam, "Bolt", (5, 4), 0.12, 0.0020, r=0.0016)
    for d0, d1, w in ((1.62, 2.18, 0.50), (2.36, 2.86, 0.50)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (6, 6), 0.10, 0.0022, r=0.0017)
    for d0, d1, w in ((2.66, 2.90, 0.52), (3.10, 3.90, 0.60), (4.05, 4.80, 0.60), (4.95, 5.45, 0.60), (5.66, 6.30, 0.58), (6.42, 6.92, 0.56), (7.12, 7.62, 0.50), (8.84, 9.26, 0.50), (9.92, 10.40, 0.50)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (7, 7), 0.10, 0.0022, r=0.0017)
    seams(g, body, [[(X(3.02), DOWN + f * 0.98), (X(6.92), DOWN + f * 0.98)] for f in (1, -1)], 0.0020, seam)
    fasteners(g, body, [(X(lerp(3.05, 6.90, i / 60)), DOWN + f * 1.03) for f in (1, -1) for i in range(61)], 0.0014)
    for d, r in ((2.60, 0.0125), (3.10, 0.0160), (5.52, 0.0125), (5.62 + 0.42, 0.0125)):
        dome(g, (X(d), 0, crown(d) - 0.001), r)
    for d, h in ((2.02, 0.040), (6.62, 0.034)):
        blade(g, X(d), 0, crown(d) - 0.001, h, 0.030, skin, 0.42)
    strobe(g, (X(6.96), 0, crown(6.96)), 1)

    for f, a0, a1 in both_sides(0.0, 1.0):
        side = lambda x, z, gap, f=f: height(x, z, gap, f)
        flank = hull.flank(f)
        # The maker's name in its frame, fore and aft, and the round windows by the tail.
        for d0, d1, z0, z1, wide in ((1.42, 2.02, -0.30, 0.10, 0.092), (7.12, 8.58, -0.24, 0.16, 0.230)):
            seams(g, side, [rounded(X(d1), X(d0), z0 * s, z1 * s, 0.18)], 0.0026, seam)
            fasteners(g, side, [(lerp(X(d1) + 0.010, X(d0) - 0.010, i / 9), v) for i in range(10) for v in (z0 * s + 0.006, z1 * s - 0.006)], 0.0016)
            stencil(g, side, "AKINCI", X((d0 + d1) / 2), lerp(z0, z1, 0.32) * s, wide, dark, True, 1.0, f > 0)
            for t in (1, -1):  # the spread wings above the name
                c = X((d0 + d1) / 2)
                seams(g, side, [[(c, lerp(z0, z1, 0.84) * s), (c + t * wide * 0.14, lerp(z0, z1, 0.74) * s), (c + t * wide * 0.52, lerp(z0, z1, 0.66) * s)]], 0.0030, dark, 0.0018)
        for d0, d1, z0, z1 in ((8.86, 9.12, -0.03, 0.12), (9.24, 9.50, -0.02, 0.12), (6.05, 6.92, 0.10, 0.42), (2.10, 2.28, -0.42, -0.28), (3.05, 3.42, -0.42, -0.18)):
            seams(g, side, [rounded(X(d1), X(d0), z0 * s, z1 * s, 0.24)], 0.0022, seam)
            fasteners(g, side, [(lerp(X(d1) + 0.008, X(d0) - 0.008, i / 4), v) for i in range(5) for v in (z0 * s + 0.006, z1 * s - 0.006)], 0.0015)
        roundel(g, lambda a, b, gap, side=side: side(X(10.10) - a, 0.070 * s + b, gap), 0.024)
        stencil(g, side, "BAYRAKTAR", X(3.18), -0.02 * s, 0.150, dark, True, 1.0, f > 0)
        for d, z in ((1.62, -0.36), (6.60, -0.02), (8.30, -0.30)):
            stencil(g, side, "NO STEP", X(d), z * s, 0.028, "Red", True, 1.0, f > 0)
        fasteners(g, side, [(X(1.38), -0.22 * s), (X(1.38), -0.30 * s), (X(1.92), -0.34 * s)], 0.0042, "Seal")
        louvres(g, side, X(6.02), X(5.74), 0.12 * s, 0.32 * s, 6, dark, 0.0032)
        c = Vector(side(X(2.46), -0.02 * s, 0))
        g.ball("Ice detector", c, (0.0120, 0.0040, 0.0070), "Steel", 16, 8)
        # A keyhole bay takes each main leg and its wheel as they swing aft.
        slot = [(X(6.32), -0.22 * s), (X(5.34), -0.20 * s), (X(5.34), -0.36 * s), (X(6.32), -0.38 * s)]
        c = Vector((X(6.54), -0.300 * s))
        ring = [(c.x + 0.275 * s * cos(t), c.y + 0.235 * s * sin(t)) for t in (lerp(0.40, tau - 0.40, i / 26) for i in range(27))]
        keyhole = [slot[1], slot[0], *ring, slot[3], slot[2]]
        k.drill(g, hull.obj, [keyhole], lambda x, z, y, f=f: (x, f * y, z), 0.24 * s, 0.90 * s, "Bay")
        for i in range(5):
            g.box("Bay rib", (X(5.52 + 0.17 * i), f * 0.27 * s, -0.29 * s), (0.0030, 0.012, 0.030), "BayRib")
        g.line("Bay pipe", [P(5.40, f * 0.29, -0.23), P(6.0, f * 0.29, -0.245), P(6.6, f * 0.29, -0.16)], 0.0016, "Wire", 6)
        with g.gear(up=True):
            for shape in (slot, ring):
                tile(g, "Shut gear door", side, shape, skin, 0.0010, (0, f, 0))
            seams(g, side, [[*keyhole, keyhole[0]]], 0.0026, seam, 0.0022)
            fasteners(g, side, [(lerp(c.x, p[0], 0.86), lerp(c.y, p[1], 0.86)) for p in ring[::2]], 0.0015, "Bolt", 0.0022)

    # Below: the camera ball in its fairing, two big blades, small aerials.
    g.ball("Turret fairing", (X(8.10), 0, keel(8.1) + 0.012), (0.110, 0.066, 0.030), skin, 40, 14)
    turret(g, (X(8.12), 0, -0.560 * s), 0.215 * s, "AkiPanel", 0.30, 0.012)
    for d in (9.42, 10.20):
        blade(g, X(d), 0, keel(d) + 0.003, 0.092, 0.078, skin, 0.40, False, 0.008)
    for d, h in ((3.02, 0.036), (6.36, 0.032), (7.02, 0.032)):
        blade(g, X(d), 0, keel(d) + 0.001, h, 0.028, panel, 0.4, False)
    for d in (4.92, 7.70):
        dome(g, (X(d), 0, keel(d) + 0.001), 0.0150)
    strobe(g, (X(5.56), 0, keel(5.56)), -1)
    drains(g, body, [(X(2.98), DOWN - 0.5), (X(2.98), DOWN + 0.5), (X(7.06), DOWN + 0.3), (X(8.76), DOWN - 0.3)])

    # The wing rises to its engines, then runs long and flat to an upswept tip.
    rows = smooth_rows(panelled(s, nose, [(0.42, 3.66, 2.68, 0.080, 0.205), (0.74, 3.60, 2.55, 0.175, 0.195), (1.20, 3.52, 2.34, 0.345, 0.178), (1.60, 3.46, 2.15, 0.500, 0.162), (1.90, 3.42, 2.02, 0.590, 0.152), (2.25, 3.43, 1.94, 0.628, 0.145), (2.60, 3.47, 1.885, 0.636, 0.140), (5.00, 3.97, 1.48, 0.560, 0.108), (9.20, 4.85, 0.76, 0.400, 0.055),
        (9.42, 5.02, 0.665, 0.450, 0.049), (9.62, 5.32, 0.475, 0.545, 0.036), (9.82, 5.63, 0.255, 0.665, 0.021), (10.0, 5.90, 0.070, 0.780, 0.007)]), 3)
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[s * (2.8 + 0.35 * i) for i in range(19)])
        m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
        joints(g, w, seam, dark, [m(2.78, 4.32, 0.785), m(4.34, 6.30, 0.785), m(6.32, 9.02, 0.785), m(0.80, 1.86, 0.81)], [m(3.25, 9.02, 0.22), m(3.25, 9.0, 0.42), m(2.72, 9.05, 0.60)], [(y * s, 0.02, 0.785) for y in (2.70, 3.25, 4.33, 5.4, 6.31, 7.4, 8.4, 9.06)] + [(1.30 * s, 0.04, 0.81)], [m(3.3, 9.0, 0.24, 66), m(3.3, 8.9, 0.44, 58), m(2.8, 9.0, 0.76, 66)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (3.40, 4.50, 5.60, 6.60, 7.60):
                hatch(g, on, y * s, (y + 0.60) * s, 0.46, 0.57, seam, "Bolt", (5, 2), 0.16, 0.0017, r=0.0013)
            for y in (3.00, 5.0, 7.0):
                hatch(g, on, y * s, (y + 0.35) * s, 0.64, 0.74, seam, "Bolt", (3, 2), 0.16, 0.0016, r=0.0012)
            hatch(g, on, 0.86 * s, 1.24 * s, 0.14, 0.40, seam, "Bolt", (4, 6), 0.12, 0.0020, r=0.0016)
            hatch(g, on, 0.86 * s, 1.24 * s, 0.46, 0.74, seam, "Bolt", (4, 6), 0.12, 0.0020, r=0.0016)
            w.stripe(3.27 * s, 9.02 * s, 0.0, 0.040, panel, face, 0.0008, "De-icing boot")
        for y in (2.92, 4.10, 4.55, 6.10, 6.55, 8.75):
            c = Vector(w.at(y * s, 0.80, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.0015), 0.095, 0.0070, skin)
        for y, a, b in ((1.16, 3.95, 5.00), (3.68, 3.95, 4.95), (4.65, 4.12, 5.02), (5.56, 4.28, 5.06)):
            low = min(w.at(y * s, u, -1, 0)[2] for u in (0.25, 0.5))
            k.pylon(g, X(a), X(b), low + 0.008, low - 0.034, f * y * s, 0.018, panel, seam)
        # A slim pod with a long probe near each tip, and two camera-sized blisters outboard of it.
        c = Vector(w.at(9.13 * s, 0.35, 1, 0))
        fairing(g, (c.x, c.y, c.z + 0.002), 0.105, 0.0078, skin, "Probe pod")
        g.tube("Tip probe", c + Vector((0.045, 0, 0.002)), c + Vector((0.150, 0, 0.002)), 0.0026, "Alloy", 0.0012, 10)
        g.ball("Tip blister", w.at(9.36 * s, 0.32, 1, 0), (0.016, 0.010, 0.006), dark, 18, 8)
        wicks(g, w, [s * (6.6 + 0.5 * i) for i in range(6)], 0.026)
        tip_light(g, w, 9.40 * s, 0.06, 0.8)
        roundel(g, on_wing(w, 7.75 * s, 0.42, 1), 0.040)
        roundel(g, on_wing(w, 7.75 * s, 0.42, -1), 0.040)
        wing_text(g, w, "AKINCI", 5.35 * s, 0.42, 0.250, dark, 1)
        wing_text(g, w, "BAYRAKTAR", 6.62 * s, 0.42, 0.250, dark, -1)

        # An engine on each wing: a pointed spinner, a chin intake and a pipe on either side.
        y = f * 2.25
        pod = Hull(g, "Engine pod", drawn(s, nose, [
            (2.80, 0.205, 0.450, 0.040, 0.240, 1, 1), (2.84, 0.228, 0.480, -0.020, 0.235, 1, 1), (3.00, 0.270, 0.555, -0.170, 0.215, 0.98, 0.92), (3.30, 0.325, 0.665, -0.290, 0.190, 0.94, 0.84), (3.70, 0.385, 0.745, -0.335, 0.175, 0.92, 0.80), (4.20, 0.430, 0.785, -0.325, 0.180, 0.92, 0.80),
            (4.65, 0.390, 0.775, -0.225, 0.230, 0.94, 0.86), (5.05, 0.270, 0.735, -0.030, 0.340, 0.98, 0.94), (5.42, 0.125, 0.675, 0.230, 0.470, 1, 1), (5.66, 0.015, 0.600, 0.460, 0.530, 1, 1)]), skin, 3, 52, y * s)
        shell = pod.point
        round_seams(g, pod, [X(2.94), X(3.52)], seam, bolts=30)
        round_seams(g, pod, [X(4.38)], seam, pi, tau, 20)
        seams(g, shell, [[(X(2.95), a), (X(4.5), a)] for a in (0.04, pi - 0.04)] + [[(X(3.52), a), (X(5.2), a)] for a in (pi / 2,)], 0.0022, seam)
        for d0, d1, a0, a1 in ((3.02, 3.44, 0.35, 1.15), (3.02, 3.44, pi - 1.15, pi - 0.35), (3.62, 4.30, DOWN - 0.70, DOWN - 0.10), (3.62, 4.30, DOWN + 0.10, DOWN + 0.70), (4.44, 4.80, DOWN - 0.5, DOWN + 0.5), (3.62, 4.10, pi + 0.14, pi + 0.66), (3.62, 4.10, tau - 0.66, tau - 0.14)):
            hatch(g, shell, X(d1), X(d0), a0, a1, seam, "Bolt", (5, 5), 0.11, 0.0021, r=0.0016)
        x0 = X(2.84)
        mouth = lambda q, dx: [(x0 + dx, y * s + 0.150 * s * q * cos(i * tau / 36), -0.075 * s + 0.085 * s * q * sin(i * tau / 36)) for i in range(36)]
        g.loft("Chin intake", [mouth(1.90, -0.160), mouth(1.52, -0.075), mouth(1.32, -0.032), mouth(1.22, 0.000), mouth(1.12, 0.012), mouth(0.96, 0.010), mouth(0.90, -0.004)], skin, False, True)
        g.mesh("Intake throat", mouth(0.94, 0.001), [tuple(range(36)), tuple(range(35, -1, -1))], "MissileBlack")
        for i in range(-2, 3):
            h = 0.080 * s * (1 - (i / 3.2) ** 2) ** 0.5
            g.tube("Intake guard", (x0 + 0.004, (y + 0.050 * i) * s, -0.075 * s - h), (x0 + 0.004, (y + 0.050 * i) * s, -0.075 * s + h), 0.0009, "Steel", n=6)
        for t in (1, -1):
            a = 0.30 if t > 0 else pi - 0.30
            stub(g, shell(X(3.36), a, -0.010), (-0.86, t * 0.62, 0.12), 0.0150, 0.034)
            outward(g.patch("Exhaust stain", lambda u, v, a=a: shell(X(lerp(3.42, 4.30, v)), a + (u - 0.5) * lerp(0.16, 0.34, v), 0.0009), "AkiSoot", 5, 9), k.normal(shell, X(3.8), a)[1])["flat"] = True
            louvres(g, shell, X(4.62), X(4.44), -0.30 if t > 0 else pi + 0.02, -0.02 if t > 0 else pi + 0.30, 5, dark, 0.0030)
            side = pod.flank(t)
            c = Vector(side(X(3.20), -0.055 * s, 0))
            g.box("Cooling scoop", c, (0.030, 0.012, 0.020), skin, 0.004)
            g.box("Scoop mouth", c + Vector((0.0152, 0, 0)), (0.0008, 0.0085, 0.0140), "MissileBlack")
            stencil(g, side, "DANGER  PROPELLER", X(3.10), 0.055 * s, 0.062, "Red", True, 1.0, t > 0)
        dome(g, (X(3.28), y * s, shell(X(3.28), pi / 2)[2] - 0.001), 0.0085, "Steel")
        drains(g, shell, [(X(3.56), DOWN - 0.25), (X(3.56), DOWN + 0.25), (X(4.34), DOWN)])
        offset = 0.5
        spinner(g, X(2.76), X(2.34), 0.198 * s, y * s, 0.240 * s, "BladeTip", 5, offset)
        propeller(g, (X(2.74), y * s, 0.240 * s), 1.16 * s, 0.150 * s, 5, f, "BladeBlack", "BladeTip", "X", offset, 1.2, front=1, stations=7)

        # The swept tailplane.
        t = g.wing(panelled(s, nose, [(0.08, 10.42, 1.52, 0.165, 0.070), (0.25, 10.55, 1.42, 0.155, 0.066), (2.52, 11.63, 0.675, 0.000, 0.030), (2.62, 11.70, 0.600, -0.006, 0.020), (2.66, 11.78, 0.47, -0.008, 0.008)]), skin, f, "Tailplane", None, borders=[s * (0.4 + 0.2 * i) for i in range(11)])
        joints(g, t, seam, dark, [m(0.34, 2.46, 0.68)], [m(0.28, 2.55, 0.14)], [(q * s, 0.03, 0.68) for q in (0.9, 1.6)], [m(0.3, 2.5, 0.165, 34), m(0.36, 2.44, 0.655, 32)])
        for q in (0.75, 1.55, 2.20):
            c = Vector(t.at(q * s, 0.68, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.001), 0.070, 0.0056, skin)
        for face in (1, -1):
            t.stripe(0.40 * s, 2.52 * s, 0.0, 0.050, panel, face, 0.0008, "De-icing boot")
        wicks(g, t, [s * (1.3 + 0.3 * i) for i in range(4)], 0.022)

        # The main leg swings out of its keyhole to a single wheel, carrying the slot's door.
        leg(g, P(5.36, f * 0.55, -0.27), P(5.30, f * 1.37, -1.290), 0.240 * s, 0.150 * s, "BatWhite", side=f, braces=((P(5.84, f * 0.50, -0.31), 0.44),), thick=0.95, spokes=8)
        a, b = P(5.46, f * 0.66, -0.36), P(5.42, f * 1.08, -0.86)
        door(g, a, b, (-0.030, 0, 0), skin, 1, 4, 0.0026)

    # The tall fin with its fillet, a rear camera and a long probe at the top.
    fin = g.wing(smooth_rows([(z * s, (nose - d) * s, c * s, 0.0, t * s) for z, d, c, t in ((0.20, 9.72, 2.14, 0.090), (0.32, 10.08, 1.88, 0.086), (0.55, 10.37, 1.61, 0.080), (0.92, 10.63, 1.37, 0.071), (1.50, 10.87, 1.19, 0.060), (2.50, 11.25, 0.92, 0.046), (2.78, 11.36, 0.84, 0.041), (2.85, 11.43, 0.74, 0.020))], 3), skin, 1, "Fin", None, True, borders=[s * (0.6 + 0.2 * i) for i in range(11)])
    joints(g, fin, seam, dark, [(0.46 * s, 1.08 * s, 0.67), (1.10 * s, 1.86 * s, 0.65), (1.88 * s, 2.72 * s, 0.63)], [(0.50 * s, 2.74 * s, 0.12)], [(q * s, 0.02, 0.64) for q in (0.92, 1.48, 2.10)], [(0.55 * s, 2.70 * s, 0.145, 34), (0.5 * s, 2.7 * s, 0.61, 34)])
    for face in (1, -1):
        fin.stripe(0.95 * s, 2.70 * s, 0.0, 0.060, dark, face, 0.0009, "De-icing boot")
        crescent(g, on_fin(fin, 1.98 * s, 0.34, face), 0.066)
        for z, text, wide in ((1.50, "B", 0.030), (1.08, "AKINCI", 0.110)):
            read = on_fin(fin, z * s, 0.36, face)
            outward(k.letters(g, text, wide, lambda a, b, read=read, face=face: read(a * face, b, 0.0020), dark), Vector((0, face, 0)))
        for z in (0.72, 1.46, 2.30):
            c = Vector(fin.at(z * s, 0.62, face, 0))
            fairing(g, (c.x, c.y + face * 0.0010, c.z), 0.105, 0.0062, skin)
    c = P(11.18, 0, 2.60)
    turned(g, "Tail camera", [(c.x - 0.030, 0.006), (c.x - 0.020, 0.0125), (c.x + 0.022, 0.0135), (c.x + 0.034, 0.0120)], panel, 28, (0, 0, c.z))
    turned(g, "Tail camera glass", [(c.x + 0.0342, 0.0100), (c.x + 0.0372, 0.0050), (c.x + 0.0380, 0.0005)], "Cobalt", 24, (0, 0, c.z))
    g.tube("Fin probe", P(11.55, 0, 2.845), P(10.92, 0, 2.830), 0.0030, "Alloy", 0.0014, 12)
    g.box("Fin cap", P(11.80, 0, 2.86), (0.120, 0.012, 0.006), panel, 0.002)
    strobe(g, P(11.70, 0, 2.875), 1, 0.0060)
    g.ball("Tail light", P(12.12, 0, 0.150), (0.0060, 0.0050, 0.0050), "TurkWhite", 16, 8)
    wicks(g, fin, [s * (1.5 + 0.35 * i) for i in range(4)], 0.022)

    # The nose leg, its bay and doors.
    a0, a1 = DOWN - 3 * step, DOWN + 3 * step
    k.shut(g, body, [(X(2.52), a0), (X(1.52), a0), (X(1.52), a1), (X(2.52), a1)], skin, seam, [[(X(2.52), DOWN), (X(1.52), DOWN)]])
    leg(g, P(1.98, 0, -0.42), P(2.29, 0, -1.360), 0.170 * s, 0.085 * s, "BatWhite", twin=0.075 * s, braces=((P(2.42, 0.07, -0.44), 0.62), (P(2.42, -0.07, -0.44), 0.62)), thick=0.86, spokes=6, lamp=True)
    for f in (1, -1):
        c = Vector(body(X(2.0), DOWN + f * 3 * step))
        door(g, (X(2.50), c.y, c.z), (X(1.54), c.y, c.z), (0, f * 0.014, -0.050), skin, -f, 5, 0.0026)
        g.line("Bay pipe", [P(1.58, f * 0.10, -0.36), P(2.0, f * 0.115, -0.35), P(2.46, f * 0.10, -0.36)], 0.0016, "Wire" if f > 0 else "Alloy", 6)
    k.quiet(g)


def aksungur(g):
    s, nose = 4.80 / 24.2, 5.0
    X = lambda d: (nose - d) * s
    P = lambda d, y, z: Vector((X(d), y * s, z * s))
    skin, panel, seam, dark = "AksSkin", "AksPanel", "AksSeam", "AksDark"
    step = tau / 72
    # A short pod: a blunt nose, a hump over the satellite dish, a pointed rear, slung under one long wing.
    hull = Hull(g, "Fuselage", drawn(s, nose, [
        (0.00, 0.020, 0.000, -0.060, -0.030, 1, 1), (0.05, 0.130, 0.105, -0.170, -0.020, 1, 1), (0.15, 0.225, 0.190, -0.275, -0.010, 1, 0.94), (0.35, 0.315, 0.300, -0.365, 0.000, 1, 0.86), (0.70, 0.390, 0.430, -0.425, 0.000, 0.98, 0.78), (1.20, 0.435, 0.565, -0.452, 0.000, 0.96, 0.72),
        (1.80, 0.455, 0.660, -0.466, 0.000, 0.94, 0.70), (2.30, 0.458, 0.682, -0.470, 0.000, 0.92, 0.70), (2.75, 0.456, 0.650, -0.470, 0.000, 0.90, 0.70), (3.15, 0.452, 0.585, -0.470, 0.000, 0.86, 0.70), (4.70, 0.442, 0.545, -0.460, 0.000, 0.84, 0.72),
        (5.25, 0.410, 0.510, -0.415, 0.010, 0.88, 0.76), (5.80, 0.325, 0.425, -0.300, 0.030, 0.94, 0.86), (6.35, 0.185, 0.280, -0.120, 0.060, 1, 0.96), (6.65, 0.070, 0.155, 0.010, 0.080, 1, 1), (6.76, 0.012, 0.095, 0.072, 0.084, 1, 1)]),
        skin, 3, 72, holes=[(X(2.62), X(1.48), DOWN - 3 * step, DOWN + 3 * step, 0.050, "Bay")])
    body = hull.point
    crown, keel = (lambda d: body(X(d), pi / 2)[2]), (lambda d: body(X(d), DOWN)[2])
    seams(g, body, [[(X(0.06), a), (X(6.5), a)] for a in (0.0, pi)], 0.0026, seam)
    fasteners(g, body, [(X(lerp(0.4, 6.2, i / 84)), a) for i in range(85) for a in (0.07, pi - 0.07)], 0.0014)
    round_seams(g, hull, [X(0.92)], seam, pi, tau, 26)
    round_seams(g, hull, [X(2.72)], seam, 0.02, pi - 0.02, 26)
    round_seams(g, hull, [X(d) for d in (3.02, 4.88, 5.70)], seam, bolts=40)
    for d0, d1, w in ((4.98, 5.58, 0.72), (5.78, 6.10, 0.72)):
        hatch(g, body, X(d1), X(d0), pi / 2 - w, pi / 2 + w, seam, "Bolt", (6, 6), 0.10, 0.0022, r=0.0018)
    for d0, d1, w in ((0.98, 1.40, 0.60), (2.72, 2.96, 0.62), (3.10, 3.70, 0.66), (3.82, 4.36, 0.66), (4.44, 4.82, 0.66), (5.80, 6.10, 0.55)):
        hatch(g, body, X(d1), X(d0), DOWN - w, DOWN + w, seam, "Bolt", (6, 7), 0.10, 0.0022, r=0.0018)
    blade(g, X(0.52), 0, crown(0.52) - 0.001, 0.040, 0.030, skin, 0.35)
    g.box("Friend-or-foe foot", (X(0.50), 0, crown(0.5) + 0.0005), (0.050, 0.018, 0.0026), "Pewter", 0.001)
    blade(g, X(1.92), 0, crown(1.92) - 0.001, 0.072, 0.036, skin, 0.30, thick=0.006)
    for d, r in ((5.08, 0.0110), (5.64, 0.0130), (2.92, 0.0105)):
        dome(g, (X(d), 0, crown(d) - 0.001), r)
    strobe(g, (X(6.02), 0, crown(6.02)), 1)
    probe(g, P(0.03, 0, -0.030), P(-1.02, 0, -0.030), 0.0048, "BatWhite", 0.70)
    g.torus("Boom flag", P(-0.80, 0, -0.030), (1, 0, 0), 0.0050, 0.0022, "RedTag", 16, 6)

    for f in (1, -1):
        flank = hull.flank(f)
        stencil(g, flank, "AKSUNGUR", X(1.40), 0.030, 0.240, dark, True, 1.0, f > 0)
        stencil(g, flank, "TURKISH AEROSPACE", X(4.02), 0.030, 0.215, dark, True, 1.0, f > 0)
        for d, up in ((0.66, -0.020), (3.32, -0.020), (5.40, 0.030)):
            stencil(g, flank, "NO STEP", X(d), up, 0.028, "Red", True, 1.0, f > 0)
        crescent(g, lambda a, b, gap, flank=flank: flank(X(2.44) - a, 0.040 + b, gap), 0.042)
        for d0, d1, u0, u1 in ((0.98, 1.24, -0.066, -0.020), (2.24, 2.56, -0.066, -0.016), (3.20, 3.56, -0.070, -0.018), (4.44, 4.80, -0.066, -0.016), (3.20, 3.50, 0.018, 0.064), (5.02, 5.40, -0.052, -0.012)):
            seams(g, flank, [rounded(X(d1), X(d0), u0, u1, 0.22)], 0.0021, seam)
            fasteners(g, flank, [(lerp(X(d1) + 0.008, X(d0) - 0.008, i / 4), v) for i in range(5) for v in (u0 + 0.006, u1 - 0.006)], 0.0015)
        # A flush wedge-shaped intake on each cheek, and a static port plate.
        wedge = [(X(1.94), -0.014), (X(2.12), 0.004), (X(2.12), -0.046)]
        tile(g, "Flush intake", flank, wedge, "MissileBlack", 0.0016, (0, f, 0), 4, 0.02)
        seams(g, flank, [[*wedge, wedge[0]]], 0.0030, dark, 0.0018)
        for up in (-0.018, -0.030, -0.042):
            c = Vector(flank(X(2.105), up + 0.004, 0.002))
            g.box("Intake slat", c, (0.010, 0.0014, 0.0016), "Steel")
        fasteners(g, flank, [(X(0.78), 0.010), (X(0.84), 0.010)], 0.0042, "Seal")
        c = Vector(flank(X(0.86), 0.006, 0))
        g.line("Air temperature probe", [c, c + Vector((0.004, f * 0.012, 0)), c + Vector((0.020, f * 0.014, 0))], 0.0018, "Alloy", 8)
        louvres(g, flank, X(3.02), X(2.80), 0.060, 0.088, 5, dark, 0.0030)

    # Below: the camera ball under the chin, blades, and a dome on a stalk.
    turret(g, (X(0.62), 0, -0.560 * s), 0.215 * s, "BatWhite", 0.25, 0.016)
    for d, h, w in ((3.76, 0.056, 0.036), (3.04, 0.034, 0.028), (4.86, 0.034, 0.028)):
        blade(g, X(d), 0, keel(d) + 0.001, h, w, panel, 0.35, False)
    x, z = X(5.34), keel(5.34)
    turned_down = lambda name, rows, paint: g.loft(name, [[(x + q * cos(i * tau / 32), q * sin(i * tau / 32), z - h) for i in range(32)] for h, q in rows], paint, True, True)
    turned_down("Datalink stalk", [(-0.006, 0.020), (0.010, 0.0165), (0.026, 0.0145), (0.034, 0.0190)], skin)
    turned_down("Datalink dome", [(0.034, 0.0260), (0.042, 0.0300), (0.052, 0.0280), (0.062, 0.0180), (0.067, 0.0040)], "BatWhite")
    strobe(g, (X(2.68), 0, keel(2.68)), -1)
    drains(g, body, [(X(3.00), DOWN - 0.5), (X(3.00), DOWN + 0.5), (X(4.90), DOWN + 0.4), (X(5.72), DOWN)])

    # The saddle that carries the wing over the back.
    saddle = Hull(g, "Wing saddle", drawn(s, nose, [(2.70, 0.03, 0.645, 0.50, 0.60, 1, 1), (2.86, 0.15, 0.690, 0.45, 0.58, 1, 1), (3.15, 0.215, 0.760, 0.45, 0.58, 0.8, 1), (4.00, 0.230, 0.800, 0.45, 0.58, 0.7, 1), (4.72, 0.205, 0.720, 0.45, 0.56, 0.8, 1), (5.02, 0.12, 0.610, 0.42, 0.52, 1, 1), (5.18, 0.02, 0.540, 0.42, 0.50, 1, 1)]), skin, 4, 48)
    seams(g, saddle.point, [[(X(2.80), a), (X(5.08), a)] for a in (0.12, pi - 0.12)], 0.0022, seam)
    fasteners(g, saddle.point, [(X(lerp(2.86, 5.0, i / 26)), a) for i in range(27) for a in (0.26, pi - 0.26)], 0.0015)

    rows = panelled(s, nose, [(0.0, 3.13, 1.60, 0.760, 0.135), (1.72, 3.13, 1.60, 0.785, 0.135), (4.00, 3.135, 1.585, 0.835, 0.131), (6.20, 3.16, 1.52, 0.905, 0.122), (9.00, 3.355, 1.145, 1.050, 0.088), (11.50, 3.54, 0.810, 1.200, 0.058), (11.90, 3.58, 0.735, 1.226, 0.046), (12.02, 3.64, 0.62, 1.233, 0.022)])
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[s * (0.4 + 0.4 * i) for i in range(29)])
        open_root(w)
        m = lambda *v: tuple(q * s for q in v[:2]) + v[2:]
        joints(g, w, seam, dark, [m(0.55, 1.30, 0.76), m(2.20, 4.60, 0.76), m(4.62, 7.10, 0.76), m(7.12, 9.30, 0.76), m(9.32, 11.55, 0.76)], [m(0.1, 11.7, 0.10), m(0.1, 11.6, 0.40)], [(y * s, 0.02, 0.76) for y in (0.50, 2.15, 3.4, 4.61, 6.20, 7.11, 8.2, 9.31, 10.4)] + [(6.23 * s, 0.02, 0.98)], [m(0.6, 11.6, 0.125, 76), m(0.6, 11.4, 0.425, 70), m(2.2, 11.5, 0.735, 66)])
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            for y in (2.50, 3.70, 4.90, 6.50, 7.70, 8.80, 10.0):
                hatch(g, on, y * s, (y + 0.55) * s, 0.48, 0.68, seam, "Bolt", (5, 3), 0.14, 0.0018, r=0.0014)
            w.stripe(2.20 * s, 11.70 * s, 0.0, 0.034, panel, face, 0.0008, "De-icing boot")
        w.stripe(2.30 * s, 3.10 * s, 0.10, 0.38, panel, 1, 0.0009, "Walkway")
        for y in (2.40, 4.40, 4.82, 6.90, 7.32, 9.10, 9.52, 11.30):
            c = Vector(w.at(y * s, 0.78, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.0015), 0.090, 0.0066, skin)
        for y in (3.00, 4.25, 5.50):
            low = min(w.at(y * s, u, -1, 0)[2] for u in (0.25, 0.5))
            k.pylon(g, X(3.42), X(4.18), low + 0.007, low - 0.032, f * y * s, 0.018, panel, seam)
        for y in (3.10, 6.05):
            dome(g, Vector(w.at(y * s, 0.34, 1, 0)) - Vector((0, 0, 0.001)), 0.0100)
        for y in (7.80, 9.90):
            c = Vector(w.at(y * s, 0.30, 1, 0))
            blade(g, c.x, c.y, c.z - 0.001, 0.026, 0.022, skin, 0.4)
        wicks(g, w, [s * (8.6 + 0.5 * i) for i in range(6)], 0.024)
        roundel(g, on_wing(w, 8.45 * s, 0.42, 1), 0.044)
        roundel(g, on_wing(w, 8.45 * s, 0.42, -1), 0.044)
        wing_text(g, w, "AKSUNGUR", 5.62 * s, 0.42, 0.330, dark, 1)
        wing_text(g, w, "TAI", 7.00 * s, 0.42, 0.100, dark, -1)
        # A small upright plate closes each tip and carries its lights.
        c = P(3.95, f * 12.02, 1.235)
        with k.placed(g, Matrix.Translation(c)):
            k.plate(g, "Tip plate", [(0.070, 0.004), (0.036, 0.058), (0.006, 0.066), (-0.030, 0.062), (-0.052, 0.004), (-0.034, -0.044), (0.008, -0.048), (0.046, -0.036)], 0.0080, dark, 0.22)
        g.ball("Navigation light", c + Vector((0.058, f * 0.003, 0.004)), (0.012, 0.0062, 0.0062), "Red" if f > 0 else "Jade", 18, 10)
        strobe(g, c + Vector((-0.012, 0, 0.064)), 1, 0.0044, "TurkWhite")

        # Engine and tail boom in one long shape: deep and slab-sided under the wing, slim at the tail.
        y = f * 1.72
        pod = Hull(g, "Engine pod and boom", drawn(s, nose, [
            (2.20, 0.205, 0.490, 0.075, 0.280, 1, 1), (2.24, 0.240, 0.535, 0.020, 0.280, 1, 1), (2.45, 0.320, 0.665, -0.140, 0.260, 0.94, 0.88), (2.80, 0.380, 0.795, -0.285, 0.240, 0.86, 0.78), (3.30, 0.400, 0.865, -0.352, 0.225, 0.80, 0.70), (4.20, 0.400, 0.800, -0.372, 0.225, 0.76, 0.66), (4.90, 0.365, 0.750, -0.340, 0.235, 0.74, 0.66), (5.70, 0.290, 0.720, -0.200, 0.275, 0.74, 0.70),
            (6.60, 0.215, 0.690, 0.010, 0.340, 0.76, 0.76), (7.80, 0.168, 0.640, 0.150, 0.390, 0.80, 0.80), (9.30, 0.140, 0.590, 0.215, 0.400, 0.84, 0.84), (10.40, 0.118, 0.555, 0.225, 0.390, 0.90, 0.90), (11.10, 0.080, 0.500, 0.275, 0.385, 1, 1), (11.36, 0.020, 0.420, 0.350, 0.385, 1, 1)]),
            skin, 2, 72, y * s, holes=[(X(5.50), X(4.36), DOWN - 5 * step, DOWN + 5 * step, 0.050, "Bay")])
        shell = pod.point
        round_seams(g, pod, [X(2.40)], seam, bolts=30)
        round_seams(g, pod, [X(3.18)], seam, pi - 0.3, tau + 0.3, 24)
        round_seams(g, pod, [X(d) for d in (5.62, 7.30, 9.25)], seam, bolts=26)
        seams(g, shell, [[(X(2.42), a), (X(5.60), a)] for a in (0.0, pi)] + [[(X(5.64), a), (X(9.6), a)] for a in (0.05, pi - 0.05)], 0.0022, seam)
        for d0, d1, a0, a1 in ((2.48, 3.10, 0.30, 1.10), (2.48, 3.10, pi - 1.10, pi - 0.30), (3.28, 4.20, -0.62, -0.12), (3.28, 4.20, pi + 0.12, pi + 0.62), (3.26, 3.86, DOWN - 0.6, DOWN + 0.6), (5.74, 6.40, DOWN - 0.6, DOWN + 0.6), (7.44, 7.90, pi / 2 - 0.6, pi / 2 + 0.6), (7.44, 7.90, DOWN - 0.6, DOWN + 0.6), (9.36, 9.70, DOWN - 0.6, DOWN + 0.6)):
            hatch(g, shell, X(d1), X(d0), a0, a1, seam, "Bolt", (6, 5), 0.11, 0.0021, r=0.0016)
        # A wide mouth under the spinner feeds the radiator; warm air and exhaust leave behind it.
        x0 = X(2.36)
        mouth = lambda q, dx, rake=0.35: [(x0 + dx + rake * 0.095 * s * q * sin(i * tau / 36), y * s + 0.225 * s * q * cos(i * tau / 36), -0.055 * s + 0.095 * s * q * sin(i * tau / 36)) for i in range(36)]
        g.loft("Radiator lip", [mouth(1.55, -0.105), mouth(1.32, -0.050), mouth(1.20, -0.018), mouth(1.16, 0.000), mouth(1.08, 0.010), mouth(0.96, 0.008), mouth(0.92, -0.004)], skin, False, True)
        g.mesh("Radiator mouth", mouth(0.95, 0.000), [tuple(range(36)), tuple(range(35, -1, -1))], "MissileBlack")
        for i in range(-6, 7):
            h = 0.088 * s * (1 - (i / 7.0) ** 2) ** 0.5
            g.tube("Radiator fin", (x0 + 0.002 - 0.35 * h, (y + 0.030 * i) * s, -0.055 * s - h), (x0 + 0.002 + 0.35 * h, (y + 0.030 * i) * s, -0.055 * s + h), 0.0008, "Titanium", n=6)
        for t in (1, -1):
            side = pod.flank(t)
            wedge = [(X(2.92), -0.040), (X(3.06), -0.026), (X(3.06), -0.056)]
            tile(g, "Cooling exit", side, wedge, "MissileBlack", 0.0016, (0, t, 0), 4, 0.02)
            seams(g, side, [[*wedge, wedge[0]]], 0.0028, dark, 0.0018)
            stencil(g, side, "DANGER  PROPELLER", X(2.72), 0.012, 0.064, "Red", True, 1.0, t > 0)
            louvres(g, side, X(3.14), X(2.98), 0.018, 0.052, 5, dark, 0.0030)
        stub(g, shell(X(3.24), DOWN + f * 0.62, -0.006), (-0.90, f * 0.18, -0.42), 0.0125, 0.032)
        outward(g.patch("Exhaust stain", lambda u, v: shell(X(lerp(3.32, 4.24, v)), DOWN + f * (0.62 + (u - 0.5) * lerp(0.12, 0.26, v)), 0.0009), "AksSoot", 5, 9), Vector((0, 0, -1)))["flat"] = True
        flank = pod.flank(f)
        stencil(g, flank, "TURKISH AEROSPACE", X(6.70), 0.024, 0.200, dark, True, 1.0, f > 0)
        roundel(g, lambda a, b, gap, flank=flank: flank(X(5.20) - a, 0.030 + b, gap), 0.030)
        drains(g, shell, [(X(3.90), DOWN - 0.3), (X(5.66), DOWN)])
        blade(g, X(6.90), y * s, shell(X(6.90), DOWN)[2] + 0.001, 0.034, 0.028, panel, 0.4, False)
        spinner(g, X(2.17), X(1.74), 0.200 * s, y * s, 0.280 * s, "BatWhite", 3, 0.5)
        propeller(g, (X(2.15), y * s, 0.280 * s), 1.02 * s, 0.165 * s, 3, f, "BladeBlack", "BladeTip", "X", 0.5, 1.0, front=1, stations=8)

        # A swept fin above and below each boom, joined by the tailplane.
        fin = g.wing(smooth_rows([(z * s, (nose - d) * s, c * s, y * s, t * s) for z, d, c, t in ((-0.30, 10.74, 0.52, 0.014), (-0.24, 10.62, 0.70, 0.030), (0.02, 10.32, 1.06, 0.050), (0.28, 9.86, 1.55, 0.064), (0.52, 9.98, 1.45, 0.064), (0.72, 10.28, 1.17, 0.056), (1.05, 10.50, 0.98, 0.047), (1.60, 10.73, 0.80, 0.035), (1.84, 10.83, 0.715, 0.028), (1.90, 10.90, 0.60, 0.012))], 3), skin, 1, "Fin", None, True, borders=[s * (0.6 + 0.12 * i) for i in range(11)])
        joints(g, fin, seam, dark, [(0.62 * s, 1.20 * s, 0.66), (1.22 * s, 1.78 * s, 0.66)], [(0.76 * s, 1.80 * s, 0.13)], [(1.21 * s, 0.02, 0.66), (0.62 * s, 0.10, 0.66)], [(0.8 * s, 1.78 * s, 0.155, 22), (0.65 * s, 1.76 * s, 0.63, 22)])
        for face in (1, -1):
            fin.stripe(0.74 * s, 1.80 * s, 0.0, 0.055, panel, face, 0.0008, "De-icing boot")
            crescent(g, on_fin(fin, 1.50 * s, 0.34, face), 0.050)
            read = on_fin(fin, 1.02 * s, 0.36, face)
            outward(k.letters(g, "TAI-07", 0.088, lambda a, b, read=read, face=face: read(a * face, b, 0.0020), dark), Vector((0, face, 0)))
            for z in (0.92, 1.52):
                c = Vector(fin.at(z * s, 0.62, face, 0))
                fairing(g, (c.x, c.y + face * 0.0008, c.z), 0.080, 0.0052, skin)
        wicks(g, fin, [s * (0.9 + 0.28 * i) for i in range(4)], 0.020)
        strobe(g, P(11.15, f * 1.72, 1.905), 1, 0.0050)
        plane = g.wing(panelled(s, nose, [(0.0, 10.16, 1.00, 0.430, 0.066), (1.62, 10.16, 1.00, 0.430, 0.062)]), skin, f, "Tailplane", None, borders=[s * 0.2 * i for i in range(1, 8)])
        open_root(plane)
        joints(g, plane, seam, dark, [m(0.03, 1.50, 0.68)], [m(0.0, 1.6, 0.14)], [(q * s, 0.03, 0.68) for q in (0.55, 1.10)], [m(0.05, 1.55, 0.165, 22), m(0.06, 1.48, 0.655, 22)])
        for q in (0.40, 1.20):
            c = Vector(plane.at(q * s, 0.68, -1, 0))
            fairing(g, (c.x, c.y, c.z - 0.001), 0.070, 0.0054, skin)
        wicks(g, plane, [s * (0.4 + 0.45 * i) for i in range(3)], 0.020)

        # Each main wheel trails on a short leg under its engine, and folds back into the boom.
        a0, a1 = DOWN - 5 * step, DOWN + 5 * step
        k.shut(g, shell, [(X(5.50), a0), (X(4.36), a0), (X(4.36), a1), (X(5.50), a1)], skin, seam, [[(X(5.50), DOWN), (X(4.36), DOWN)]])
        leg(g, P(4.52, y, -0.24), P(4.74, y + f * 0.12, -1.225), 0.225 * s, 0.130 * s, dark, side=f, braces=((P(5.16, y, -0.26), 0.52),), thick=0.95, spokes=8, rim="AksRim")
        for t in (1, -1):
            c = Vector(shell(X(4.9), DOWN + t * 5 * step))
            door(g, (X(5.48), c.y, c.z), (X(4.38), c.y, c.z), (0, t * 0.012, -0.052), skin, -t, 5, 0.0026)

    a0, a1 = DOWN - 3 * step, DOWN + 3 * step
    k.shut(g, body, [(X(2.62), a0), (X(1.48), a0), (X(1.48), a1), (X(2.62), a1)], skin, seam, [[(X(2.62), DOWN), (X(1.48), DOWN)]])
    leg(g, P(1.66, 0, -0.34), P(1.62, 0, -1.275), 0.172 * s, 0.095 * s, dark, braces=((P(2.16, 0.05, -0.36), 0.60), (P(2.16, -0.05, -0.36), 0.60)), thick=0.88, spokes=7, lamp=True, rim="AksRim")
    for f in (1, -1):
        c = Vector(body(X(2.0), DOWN + f * 3 * step))
        door(g, (X(2.60), c.y, c.z), (X(1.50), c.y, c.z), (0, f * 0.012, -0.046), skin, -f, 5, 0.0026)
        g.line("Bay pipe", [P(1.54, f * 0.08, -0.30), P(2.0, f * 0.095, -0.29), P(2.56, f * 0.08, -0.30)], 0.0016, "Wire" if f > 0 else "Alloy", 6)
    k.quiet(g)


EXHIBITS = {
    "tb2": ("Bayraktar-TB2", tb2),
    "akinci": ("Bayraktar-Akinci", akinci),
    "aksungur": ("TAI-Aksungur", aksungur),
}
