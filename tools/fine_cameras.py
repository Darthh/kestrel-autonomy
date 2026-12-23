"""The detailed folding quadcopters: DJI Mavic 3, Autel EVO Max 4T and Anduril Bolt, undersides included, unarmed.

Built in millimetres from published dimensions and photographs: x runs from midway between the front and rear motors to the
nose, and z up from the feet. Each is scaled so that its widest side, rotors included, suits the hangar.
"""

from math import cos, copysign, pi, sin, tau

from mathutils import Matrix, Vector

import fine_kit as k
from fine_kit import fasteners, outward, rounded, seams, turned
from fleet_geometry import lerp, smooth_rows

PALETTE = {
    "MavGrey": "7f8389", "MavTop": "8f9398", "MavCap": "3a3d43", "MavSeam": "4c5056", "MavDark": "1d2024", "MavMetal": "8b9095", "MavTip": "e8702a", "MavBlade": "3c3f44", "MavAmber": "d99a3a",
    "BoltShell": "dad9d1", "BoltSeam": "9b9b95", "BoltDark": "25272b", "BoltPanel": "3a3d42", "BoltMetal": "70757b", "BoltLamp": "d9cf5e", "BoltProp": "35383c",
    "EvoGrey": "b9bec1", "EvoLight": "c7cbcd", "EvoSeam": "868c91", "EvoDark": "25282c", "EvoMetal": "9aa1a6", "EvoOrange": "ef7a26", "EvoBlade": "33363a", "EvoGreen": "1f5a4c", "EvoHeat": "c9a85c", "EvoText": "3b4045",
}


def moulded(g, name, rows, paint, crown, r, steps=4, sharp=40):
    """A shell drawn along x. Each row is x, then the (y, z) corners of its port half from the middle of the top round to the
    middle of the underside; `r` rounds them. The paint above its second corner is `crown`, and edges over `sharp` degrees stay
    crisp."""
    rings = []
    for x, *flat in smooth_rows([(x, *(v for p in half for v in p)) for x, *half in rows], steps):
        half = list(zip(flat[::2], flat[1::2]))
        rings.append([(x, *p) for p in k.eased(half + [(-y, z) for y, z in reversed(half[1:-1])], r)])
    obj = k.crisp(k.recalc(g.loft(name, rings, paint)), sharp)
    obj.data.materials.append(g.materials[crown])
    n = len(rings[0])
    for f in list(obj.data.polygons)[:-2]:
        if f.index % n < 10 or f.index % n >= n - 7:  # three points to each corner's curve
            f.material_index = 1
    return obj


def seat(shell, at, way):
    """Where a line through `at` along `way` leaves a shell."""
    way = Vector(way).normalized()
    u = way.orthogonal().normalized()
    return k.cast(shell, Vector(at) + 300 * way, u, way.cross(u))(0, 0, 0)


def limb(g, name, stations, paint, up=(0, 0, 1), e=0.5, steps=4, n=36):
    """A tapering bar with rounded edges through (x, y, z, half width, half height) stations."""
    soft = lambda v: copysign(abs(v) ** e, v)
    rows = [q[1:] for q in smooth_rows([(i, *q) for i, q in enumerate(stations)], steps)]
    rings = []
    for i, (x, y, z, w, h) in enumerate(rows):
        way = (Vector(rows[min(i + 1, len(rows) - 1)][:3]) - Vector(rows[max(i - 1, 0)][:3])).normalized()
        side = way.cross(Vector(up)).normalized()
        top = side.cross(way)
        rings.append([Vector((x, y, z)) + side * w * soft(cos(j * tau / n)) + top * h * soft(sin(j * tau / n)) for j in range(n)])
    return k.crisp(k.recalc(g.loft(name, rings, paint)), 40)


def eye(g, at, way, r, rim, glass="LensBlue", proud=0.25, ring=None):
    """A wide lens in a stepped seat, looking along `way`."""
    with k.placed(g, Matrix.Translation(at) @ Vector(way).to_track_quat("X", "Z").to_matrix().to_4x4()):
        p = proud * r
        turned(g, "Lens seat", [(-1.3 * r, 1.12 * r), (p - 0.10 * r, 1.12 * r), (p, 1.04 * r), (p, 0.90 * r)], rim, 40)
        if ring:
            turned(g, "Lens ring", [(p - 0.02 * r, 1.03 * r), (p + 0.07 * r, 1.00 * r), (p + 0.07 * r, 0.88 * r), (p - 0.02 * r, 0.86 * r)], ring, 40)
        turned(g, "Lens barrel", [(p + 0.04 * r, 0.90 * r), (p + 0.04 * r, 0.82 * r), (p - 0.06 * r, 0.66 * r), (p - 0.06 * r, 0.02 * r)], "MissileBlack", 36)
        g.torus("Lens thread", (p + 0.01 * r, 0, 0), (1, 0, 0), 0.74 * r, 0.022 * r, "Launcher", 36, 4)
        g.ball("Lens glass", (p - 0.10 * r, 0, 0), (0.24 * r, 0.60 * r, 0.60 * r), glass, 24, 12)
        g.ball("Lens iris", (p + 0.02 * r, 0, 0), (0.135 * r, 0.26 * r, 0.26 * r), "MissileBlack", 16, 8)


def lamp(g, at, way, wide, high, glass, rim="MissileBlack"):
    """A flush lamp behind a clear window."""
    with k.placed(g, Matrix.Translation(at) @ Vector(way).to_track_quat("X", "Z").to_matrix().to_4x4()):
        g.box("Lamp frame", (0, 0, 0), (2.4, wide * 1.24, high * 1.24), rim, 0.9)
        g.box("Lamp window", (0.8, 0, 0), (2.0, wide, high), glass, 0.7)
        for i in range(3):
            g.box("Lamp rib", (1.9, wide * (i - 1) * 0.27, 0), (0.3, 0.35, high * 0.84), rim)


def motor(g, at, r, high, paint, ring=None):
    """A rotor's motor standing at `at`: a finned seat, windings that show through its slots, and a capped bell."""
    x, y, z = at
    up = lambda a, b, q, m, end=None, n=44, name="Motor bell": g.tube(name, (x, y, z + a), (x, y, z + b), q, m, end, n)
    up(0, 2.2, r * 0.96, "Launcher", name="Motor seat")
    if ring:
        up(2.2, 4.0, r * 1.05, ring, r * 1.03, name="Motor ring")
    for i in range(3):
        g.torus("Seat fin", (x, y, z + (4.7 if ring else 2.8) + 1.5 * i), (0, 0, 1), r * 0.94, 0.46, paint, 36, 4)
    up(2.2, 8.6, r * 0.90, "MissileBlack", name="Motor core")
    for i in range(12):
        a = i * tau / 12
        g.box("Motor winding", (x + r * 0.84 * cos(a), y + r * 0.84 * sin(a), z + 7.6), (2.6, 3.4, 2.0), "CopperPipe", 0, Matrix.Rotation(a, 4, "Z"))
    up(8.8, high - 3.2, r, paint)
    up(high - 3.2, high - 1.2, r, paint, r * 0.90)
    up(high - 1.2, high, r * 0.90, "Launcher", r * 0.66, name="Motor cap")
    for q in (10.0, high - 4.4):
        g.torus("Bell line", (x, y, z + q), (0, 0, 1), r, 0.22, "Pewter", 44, 4)
    for i in range(18):
        a = i * tau / 18
        g.box("Bell slot", (x + r * 0.84 * cos(a), y + r * 0.84 * sin(a), z + high - 1.0), (r * 0.17, 1.3, 1.2), "MissileBlack", rotation=Matrix.Rotation(a, 4, "Z"))


def folding(g, centre, r, chord, sign, offset, paint, tip=None, hub="MissileBlack"):
    """A rotor of two hinged blades on a quick-release hub, in hangar units."""
    start = len(g.parts)
    rows = [(r * t, chord * a, chord * c, 0, chord * w) for t, a, c, w in ((0.085, 0.24, 0.48, 0.22), (0.14, 0.32, 0.60, 0.17), (0.24, 0.50, 0.92, 0.12), (0.36, 0.55, 1.00, 0.095), (0.55, 0.47, 0.90, 0.080), (0.75, 0.33, 0.72, 0.070), (0.90, 0.18, 0.54, 0.060), (0.97, 0.06, 0.38, 0.050), (1.0, -0.06, 0.18, 0.030))]

    def finish(w):
        for face in (1, -1):
            if tip:
                w.stripe(0.955 * r, 0.997 * r, 0.0, 0.99, tip, face, 0.0005, "Tip band")
            w.stripe(0.20 * r, 0.90 * r, 0.40, 0.425, "Launcher", face, 0.0004, "Blade crease")

    k.vanes(g, r, rows, 2, sign, paint, offset, 0.80, 18, finish)
    q = 0.075 * r
    up = lambda name, a, b, w, m, end=None, n=28, at=(0, 0): g.tube(name, (*at, q * a), (*at, q * b), q * w, m, q * (end or w), n)
    up("Rotor hub", -0.52, 0.30, 0.98, hub)
    up("Rotor hub", 0.30, 0.46, 0.98, hub, 0.80)
    up("Hub cap", 0.46, 0.62, 0.52, "Launcher", 0.44)
    for i in range(3):  # the twist lock's grips
        a = offset + 0.5 + i * tau / 3
        g.box("Lock grip", (q * 0.70 * cos(a), q * 0.70 * sin(a), q * 0.44), (q * 0.34, q * 0.24, q * 0.12), "Pewter", rotation=Matrix.Rotation(a, 4, "Z"))
    for a in (offset + pi / 2, offset - pi / 2):
        at = (q * 1.22 * cos(a), q * 1.22 * sin(a))
        g.box("Blade clevis", (q * 0.8 * cos(a), q * 0.8 * sin(a), 0), (q * 1.0, q * 0.92, q * 0.86), hub, q * 0.1, Matrix.Rotation(a, 4, "Z"))
        up("Blade pivot", -0.50, 0.44, 0.52, hub, at=at)
        up("Pivot screw", 0.44, 0.56, 0.30, "Bolt", 0.26, 18, at)
        up("Screw socket", 0.55, 0.575, 0.14, "MissileBlack", n=6, at=at)
        up("Pivot screw", -0.62, -0.50, 0.30, "Bolt", n=18, at=at)
    g.rotor(start, centre, "Z", sign)


def looks(shell):
    """A shell's skin seen from above, below, behind and each side, as surfaces of (across, up) that read the right way round."""
    top = k.cast(shell, (0, 0, 400), (0, -1, 0), (1, 0, 0))
    under = k.cast(shell, (0, 0, -400), (0, 1, 0), (1, 0, 0))
    back = k.cast(shell, (-400, 0, 0), (0, -1, 0), (0, 0, 1))
    flank = lambda f: k.cast(shell, (0, f * 400, 0), (-f, 0, 0), (0, 0, 1))
    return top, under, back, flank


def line(g, surface, paths, paint, width=0.55, lift=0.20):
    seams(g, surface, paths, width, paint, lift, 4)


def tile(g, name, surface, outline, paint, up, gap=0.18):
    return k.tile(g, name, surface, outline, paint, gap, up, 4, 8)


def text(g, words, wide, surface, paint, up, at, gap=0.30):
    return outward(k.letters(g, words, wide, lambda a, b: surface(at[0] + a, at[1] + b, gap), paint, 4), Vector(up))


def screws(g, surface, points, r=1.5):
    """Countersunk screws, each with its socket."""
    fasteners(g, surface, points, r * 1.35, "MissileBlack", 0.16, 16, "Screw well")
    fasteners(g, surface, points, r, "Bolt", 0.24, 16)
    fasteners(g, surface, points, r * 0.42, "MissileBlack", 0.32, 6, "Screw socket")


MAVIC_MOTORS = [(sx, f, (120 if sx > 0 else -120, f * (163 if sx > 0 else 128), 78 if sx > 0 else 50)) for sx in (1, -1) for f in (1, -1)]


def mavic(g):
    grey, light, cap, seam, dark = "MavGrey", "MavTop", "MavCap", "MavSeam", "MavDark"
    s = 2.55 / 560
    T = Matrix.Scale(s, 4) @ Matrix.Translation((0, 0, -55))
    half = lambda x, top, deck, shoulder, waist, low, foot: (x, (0, top), deck, shoulder, waist, low, foot, (0, foot[1]))
    with k.placed(g, T):
        shell = moulded(g, "Body", [
            half(-58, 78, (18, 77), (27, 70), (28.5, 54), (27, 37), (20, 28)),
            half(-53, 84, (20, 83), (31, 74), (32.5, 54), (31, 32), (24, 23)),
            half(-44, 88.6, (22, 88), (34, 78), (35.5, 54), (33.5, 26), (26, 17)),
            half(-34, 90.2, (22.6, 89.6), (34.8, 79), (36.2, 54), (34.3, 24.4), (27, 15.4)),
            half(-14, 91, (23.2, 90.4), (35.8, 80), (37.2, 54), (35.2, 23), (28, 14)),
            half(22, 90.5, (24.5, 90), (37, 80), (38.5, 54), (36.5, 22), (29, 13)),
            half(70, 88.8, (25, 88.3), (38, 79), (39.5, 56), (37.5, 24), (30, 15)),
            half(84, 88, (25, 87.5), (38.3, 78.5), (40, 60), (38, 30), (31, 21)),
            half(93, 87.5, (24.7, 87), (38.4, 78), (40.5, 64), (38.5, 44), (31, 36)),
            half(100, 87, (24.5, 86.5), (38.5, 78), (41, 66), (39.5, 54), (31, 49)),
            half(118, 85.5, (24, 85), (38.5, 77), (42, 67), (39.5, 56), (30, 52)),
            half(138, 83, (23, 82.5), (38, 76), (42, 67), (39, 57), (28, 53)),
            half(149, 79, (22, 78.5), (36, 73.5), (40, 66), (37, 59), (26, 55)),
            half(153, 74, (20, 73.5), (30, 70), (33, 66), (31, 61), (22, 58)),
        ], grey, light, 4.0)
        k.second_paint(g, shell, cap, lambda c: c.x < -34)
        k.second_paint(g, shell, dark, lambda c: 84 < c.x < 100 and c.z < 47 and abs(c.y) < 30)
        top, under, back, flank = looks(shell)
        U, D, B = (0, 0, 1), (0, 0, -1), (-1, 0, 0)

        # Above: the deck's outline, a toothed air slot behind the brow, the rear grille and the name.
        line(g, top, [[(y, -33.5) for y in range(-34, 35, 4)]], dark, 0.9)
        line(g, top, [[(f * 25.5, -33), (f * 26.5, 20), (f * 27, 70), (f * 26.5, 112), (f * 24, 132)] for f in (1, -1)] + [[(-24, 132), (24, 132)]], seam)
        slot = rounded(-25, 25, 116, 125, 0.45)[:-1]
        tile(g, "Air slot", top, slot, "MissileBlack", U)
        line(g, top, [[*slot, slot[0]]], dark, 0.9, 0.3)
        for i in range(23):
            c = top(lerp(-22.5, 22.5, i / 22), 120.5, 0.4)
            g.box("Slot tooth", c, (7.4, 0.75, 1.0), cap)
        text(g, "dji", 15, top, "MavDark", U, (0, -18)).name = "Maker's mark"
        tile(g, "Rear grille", top, rounded(-13, 13, -51.5, -39, 0.25)[:-1], "MissileBlack", U)
        for i in range(8):
            a, b = (Vector(top(lerp(-11.4, 11.4, i / 7), x, 0.5)) for x in (-51, -39.5))
            g.line("Grille bar", [a, (a + b) / 2, b], 0.62, cap, 8)
        for f in (1, -1):
            eye(g, top(f * 21, -44, -0.6), (-0.35, -f * 0.12, 1), 5.4, cap, "LensBlue")
            way = (-1, f * 0.95, 0.10)
            eye(g, seat(shell, (-40, f * 20, 60), way), way, 6.4, cap, "LensBlue")
            way = (1, f * 0.90, 0.10)
            eye(g, seat(shell, (128, f * 19, 67), way), way, 7.4, grey, "LensBlue")
            for x in (-28, 102):
                screws(g, top, [(f * 30.5, x)], 1.2)

        # Behind: the battery, with its latch, charge lamps and power button.
        battery = rounded(-17.5, 17.5, 31, 70, 0.16)
        line(g, back, [battery, [(-17.4, 59.5), (17.4, 59.5)], rounded(-9.5, 9.5, 60.5, 69, 0.2)], "MissileBlack", 0.7)
        tile(g, "Latch grip", back, rounded(-5.5, 5.5, 58.8, 60.6, 0.4)[:-1], "MissileBlack", B, 0.35)
        line(g, back, [rounded(6.0, 14.5, 42.5, 50.0, 0.3)], "MissileBlack", 0.6)
        tile(g, "Power button", back, rounded(6.6, 13.9, 43.1, 49.4, 0.3)[:-1], "Launcher", B, 0.4)
        g.torus("Power mark", back(10.25, 46.25, 0.5), B, 1.7, 0.16, "Fog", 24, 5)
        for i in range(4):
            tile(g, "Charge lamp", back, rounded(-13.5 + 4.6 * i, -12.4 + 4.6 * i, 44.6, 47.8, 0.4)[:-1], "Jade" if i < 3 else "Fog", B, 0.35)
        for i in range(11):
            g.box("Tail tooth", (-56.6, lerp(-15, 15, i / 10), 29.2), (2.4, 1.1, 3.4), "Launcher", 0.3)

        # The flanks: the shell's joints, heat slots, the card and charging covers, and small screws.
        for f in (1, -1):
            side = flank(f)
            N = (0, f, 0)
            at = lambda x, z, f=f: (-f * x, z)
            line(g, side, [[at(x, 67.5) for x in (-33, 0, 40, 84, 100, 120, 138)], [at(x, z) for x, z in ((-33, 36), (30, 34), (74, 36), (84, 45), (92, 58), (100, 67.5))], [at(-33.5, z) for z in range(20, 86, 5)]], seam)
            for x in (-13, -23.5):
                hole = rounded(-3.4, 3.4, -7.6, 7.6, 0.42)
                hole = [at(x + u, 58.5 + v) for u, v in hole]
                tile(g, "Heat slot", side, hole[:-1], "MissileBlack", N)
                line(g, side, [hole], dark, 0.8, 0.3)
                for i in range(4):
                    g.box("Slot fin", side(*at(x, 53.4 + 3.4 * i), 0.3), (5.6, 0.8, 0.7), cap)
            cover = [at(*q) for q in rounded(2, 27, 42, 53, 0.28)]
            line(g, side, [cover], seam, 0.6)
            tile(g, "Cover grip", side, [at(*q) for q in rounded(22.4, 24.6, 44.5, 50.5, 0.45)[:-1]], cap, N, 0.25)
            for i in range(4):
                line(g, side, [[at(5 + 3.4 * i, 45), at(5 + 3.4 * i, 50)]], seam, 0.4)
            screws(g, side, [at(60, 28), at(-26, 29), at(128, 61), at(74, 73)], 1.3)
            tile(g, "Side mark", side, [at(*q) for q in rounded(42, 45, 72, 75, 0.45)[:-1]], cap, N)

        # Underneath: a finned metal heat sink, two round cameras and a pair of landing lamps ahead of it, and the infrared window.
        plate = rounded(-25, 25, 2, 62, 0.10)
        tile(g, "Heat sink", under, plate[:-1], "MavMetal", D)
        line(g, under, [plate], dark, 0.9, 0.3)
        for i in range(21):
            y = lerp(-21.5, 21.5, i / 20)
            for x0, x1 in ((5, 25), (39, 59)):
                g.box("Heat sink fin", under(y, (x0 + x1) / 2, 0.6), (x1 - x0, 0.85, 1.7), "MavMetal", 0.2)
        for f in (1, -1):
            eye(g, under(f * 13.5, 32, -1.0), D, 5.8, "Launcher", "LensBlue", 0.45, "Pewter")
            screws(g, under, [(f * 22, 32), (f * 22.3, 4.0), (f * 22.3, 60.2)], 1.3)
        g.torus("Compass ring", under(0, 32, 0.4), D, 3.0, 0.5, "MavSeam", 30, 6)
        pill = rounded(-13, 13, 66, 75, 0.5)
        tile(g, "Lamp bezel", under, pill[:-1], "MissileBlack", D)
        line(g, under, [pill], "Pewter", 0.8, 0.35)
        for f in (1, -1):
            c = Vector(under(f * 6.4, 70.5, 0))
            g.tube("Landing lamp", c, c + Vector((0, 0, -1.2)), 3.5, "Alloy", 3.2, 26)
            g.tube("Lamp cell", c, c + Vector((0, 0, -1.5)), 1.9, "Frost", 1.6, 18)
        window = rounded(-15, 15, -22, -9, 0.45)
        tile(g, "Infrared window", under, window[:-1], "Cobalt", D)
        line(g, under, [window], "MissileBlack", 1.1, 0.3)
        line(g, under, [[(0, -22), (0, -9)]], "MissileBlack", 1.3, 0.35)
        for f in (1, -1):
            g.ball("Range finder", under(f * 7.5, -15.5, 0.0), (3.2, 3.2, 0.9), "MissileBlack", 22, 8)
            c = Vector(under(f * 22, -21, 0))
            g.box("Rubber foot", c, (17, 6.0, 3.4), "Rubber", 1.4)
            for i in range(5):
                g.box("Foot rib", c + Vector((-6 + 3 * i, 0, -1.7)), (1.1, 5.0, 0.5), "Launcher", 0.2)
            screws(g, under, [(f * 13, -29), (f * 27.5, 76), (f * 26.8, 0)], 1.5)
        line(g, under, [[(-31, -3), (31, -3)], [(-30, 64), (30, 64)]], seam)
        text(g, "MAVIC 3", 17, under, "MavSeam", D, (0, -27.5))

        # The camera hangs from a damped plate under the brow: a yaw drum, one curved arm and a tilting box with two windows.
        g.box("Damper plate", (118, 0, 51.5), (34, 46, 3), dark, 1.2)
        for x in (106, 131):
            for f in (1, -1):
                g.tube("Damper", (x, f * 18.5, 53), (x, f * 18.5, 46.5), 3.2, "Rubber", 2.6, 18)
                g.torus("Damper waist", (x, f * 18.5, 49.6), U, 3.0, 0.5, "Launcher", 18, 5)
        g.tube("Yaw drum", (108, 0, 52), (108, 0, 36), 12.5, dark, 12.0, 36)
        for z in (39, 42, 45):
            g.torus("Drum rib", (108, 0, z), U, 12.4, 0.5, "Launcher", 36, 5)
        limb(g, "Gimbal arm", [(104, 0, 31, 6, 8), (101, 14, 31, 6, 8.5), (104, 25, 31, 5, 9), (114, 28.6, 31, 3.6, 9.4), (126, 28.6, 31, 3.4, 9.6)], dark)
        with k.placed(g, Matrix.Translation((127, 0, 31))):
            k.prism(g, "Camera body", [(y * 20.5, z * 21.5) for y, z in ((1, 1), (-1, 1), (-1, -1), (1, -1))], -18.5, 14.5, dark, r=8, n=7, trim=2.4)
            for f in (1, -1):
                for a, b, r, m in ((20, 22.4, 13.5, "Launcher"), (22.4, 25.6, 12.6, dark), (25.6, 29.6, 11.4, "Launcher"), (29.6, 31.2, 11.4, dark)):
                    if a < 25 or f > 0:
                        g.tube("Tilt drum", (-2, f * a, 0), (-2, f * b, 0), r, m, r * 0.97, 40)
                g.tube("Drum cap", (-2, f * (31.2 if f > 0 else 25.6), 0), (-2, f * (32.0 if f > 0 else 26.4), 0), 8.6, cap, 8.2, 36)
                for r in (12.9, 11.6):
                    g.torus("Drum rib", (-2, f * 24.0, 0), (0, 1, 0), r, 0.4, "Pewter" if r > 12 else "Launcher", 40, 5)
            for i in range(9):
                g.box("Camera fin", (-19.2, 0, -14 + 3.5 * i), (2.2, 30, 1.2), "Launcher", 0.3)
            face = k.sheet((14.4, 0, 0), (0, 1, 0), (0, 0, 1))
            tile(g, "Camera face", face, rounded(-18.6, 18.6, -19.6, 19.6, 0.24)[:-1], "MavCap", (1, 0, 0), 0.5)
            for z0, z1 in ((5.0, 17.6), (-15.2, 3.2)):
                pane = rounded(-16.4, 16.4, z0, z1, 0.22)
                tile(g, "Camera window", face, pane[:-1], "MissileBlack", (1, 0, 0), 0.9)
                line(g, face, [pane], "Launcher", 0.7, 1.1)
            for at, r, glass in (((7.6, 10.9), 5.0, "LensBlue"), ((4.4, -6.0), 8.6, "Cobalt")):
                for q, m, gap in ((1.0, "Launcher", 1.2), (0.90, "MissileBlack", 1.4), (0.66, glass, 1.6), (0.36, "MissileBlack", 1.8), (0.14, "Frost", 1.95)):
                    k.disc(g, lambda a, b, gap, at=at: face(at[0] + a, at[1] + b, gap), r * q, m, gap, 40)
            text(g, "H", 4.4, face, "Fog", (1, 0, 0), (-9.0, 11.0), 1.3)
            for words, wide, z in (("L2D-20c", 6.2, -1.2), ("24 mm", 5.0, -4.6), ("f/2.8-11", 6.4, -8.0)):
                text(g, words, wide, face, "Fog", (1, 0, 0), (-11.0, z), 1.3)
            text(g, "HASSELBLAD", 17, face, "Fog", (1, 0, 0), (0, -17.3), 0.8)
        g.line("Gimbal ribbon", k.curve([(97, -9, 45), (101, -16, 40), (108, -20, 34), (114, -19, 30)], 6), 1.7, "MissileBlack", 8)

        # The arms: the front pair high with tall legs under the motors, the rear pair low with short feet.
        for sx, f, (x, y, z) in MAVIC_MOTORS:
            if sx > 0:
                path = [(95, f * 32, 66, 9.5, 8.8), (98, f * 48, 66, 9, 8.2), (104, f * 78, 65.6, 8, 7), (112, f * 120, 65.2, 7.6, 6.7), (117, f * 146, 66, 8.4, 7.8), (119, f * 160, 67, 9.6, 9)]
                g.tube("Arm hinge", (96, f * 38, 55), (96, f * 38, 76.6), 10.2, grey, n=36)
                g.torus("Hinge joint", (96, f * 38, 76.6), U, 8.2, 0.35, seam, 36, 4)
                leg = [(x, y, 78, 14.4, 14.4), (x, y, 68, 14.6, 14.6), (x, y, 57, 13.2, 13.2), (x, y, 40, 10.0, 9.6), (x, y, 18, 7.6, 7.0), (x, y, 3, 6.6, 6.0), (x, y, 1.6, 5.8, 5.2)]
            else:
                path = [(-26, f * 22, 32, 11, 9), (-44, f * 36, 32.4, 10, 8.4), (-70, f * 66, 33.6, 8.2, 7), (-98, f * 101, 35.6, 7.8, 6.8), (-113, f * 119, 37.4, 8.8, 8), (-118, f * 126, 38.4, 9.8, 9)]
                leg = [(x, y, 50, 14.2, 14.2), (x, y, 41, 14.4, 14.4), (x, y, 31, 13.0, 13.0), (x, y, 22, 10.0, 10.0), (x, y, 10, 7.8, 7.8), (x, y, 4, 7.0, 7.0)]
            arm = limb(g, "Arm", path, grey)
            limb(g, "Motor leg", leg, grey, (1, 0, 0), 1)
            low = leg[-1][2]
            g.tube("Foot pad", (x, y, low + 0.4), (x, y, low - 1.6), leg[-1][3], "Rubber", leg[-1][3] * 0.9, 24)
            g.torus("Leg joint", (x, y, z - 1.4), U, 14.44, 0.28, seam, 48, 5)
            motor(g, (x, y, z), 14.2, 20, "MissileBlack")
            a, b = Vector(path[1][:3]), Vector(path[-2][:3])
            way = (b - a).normalized()
            over, below = k.cast(arm, (0, 0, 300), (0, -1, 0), (1, 0, 0)), k.cast(arm, (0, 0, -300), (0, 1, 0), (1, 0, 0))
            along = lambda t, w: a.lerp(b, t) + Vector((-way.y, way.x, 0)) * w
            on = lambda surface, sign: (lambda t, w, gap: surface(sign * along(t, w).y, along(t, w).x, gap))
            upper, lower = on(over, -1), on(below, 1)
            for t in (0.02, 0.88):
                line(g, upper, [[(t, w) for w in (-6.6, -3, 0, 3, 6.6)]], seam)
                line(g, lower, [[(t, w) for w in (-6.6, -3, 0, 3, 6.6)]], seam)
            line(g, lower, [[(0.18, -3.6), (0.62, -3.6), (0.62, 3.6), (0.18, 3.6), (0.18, -3.6)]], seam)
            screws(g, lower, [(0.10, 0), (0.70, 0), (0.80, 0)], 1.3)
            if sx > 0:
                fore = k.cast(arm, (400, 0, 0), (0, 1, 0), (0, 0, 1))
                text(g, "MAVIC 3", 38, fore, "Fog", (1, 0, 0), (f * 84, 65.3))
                lamp(g, (x + 13.2, y, 60), (1, 0, -0.10), 6.4, 9.0, "MavAmber")
                lamp(g, (x - 13.2, y, 60), (-1, 0, -0.10), 6.4, 9.0, "Red" if f > 0 else "Jade")
            else:
                tri = [(0.06, -5.2), (0.06, 5.2), (-0.16, 0.0)]
                tile(g, "Arm recess", lower, tri, seam, D, 0.12)
                lamp(g, (x - 13.4, y, 33), (-1, 0, -0.16), 6.0, 7.0, "Red" if f > 0 else "Jade")
                screws(g, over, [(-(f * 33), -39)], 1.6)
        k.quiet(g, 36)
    for i, (sx, f, (x, y, z)) in enumerate(MAVIC_MOTORS):
        folding(g, T @ Vector((x, y, z + 24.6)), 117 * s, 19 * s, f if sx > 0 else -f, (0.95, -0.62, 0.42, -1.15)[i], "MavBlade", "MavTip")


EVO_MOTORS = [(sx, f, (148.5 * sx, f * (194 if sx > 0 else 166), 112 if sx > 0 else 68)) for sx in (1, -1) for f in (1, -1)]


def evomax(g):
    grey, light, seam, dark, metal, orange = "EvoGrey", "EvoLight", "EvoSeam", "EvoDark", "EvoMetal", "EvoOrange"
    s = 2.86 / 651
    T = Matrix.Scale(s, 4) @ Matrix.Translation((0, 0, -65))
    half = lambda x, top, deck, shoulder, waist, low, foot: (x, (0, top), deck, shoulder, waist, low, foot, (0, foot[1]))
    with k.placed(g, T):
        shell = moulded(g, "Body", [
            half(-71, 97, (21, 96), (31, 89), (33, 65), (31.5, 33), (25, 22)),
            half(-66, 102, (23, 101), (34, 93), (36, 66), (34.5, 29), (28, 17)),
            half(-54, 106.6, (24, 105.6), (36, 96.6), (37.5, 68), (36, 26), (30, 13.4)),
            half(-20, 111, (24, 110), (36, 100), (37.5, 70), (36, 25), (31, 12)),
            half(40, 117, (24, 116), (36.5, 106), (38, 74), (36.5, 25), (31, 12)),
            half(95, 122, (25, 121), (38.5, 111), (40, 78), (38, 28), (32, 15)),
            half(114, 123.5, (26, 122.5), (40, 113), (41.5, 84), (39.5, 36), (33, 24)),
            half(126, 124, (26, 123), (41, 114), (43, 94), (41, 62), (33, 48)),
            half(138, 124, (26, 123), (42, 114), (45, 98), (43, 84), (32, 78)),
            half(158, 122, (26, 121), (42, 113), (46, 100), (43, 88), (30, 82)),
            half(172, 118, (26, 117), (41, 111), (45, 101), (42, 90), (28, 84)),
            half(176, 113, (24, 112), (36, 108), (40, 101), (38, 93), (26, 87)),
        ], grey, light, 5.0)
        k.second_paint(g, shell, dark, lambda c: 110 < c.x < 138 and c.z < 78 and abs(c.y) < 32)
        top, under, back, flank = looks(shell)
        U, D, B = (0, 0, 1), (0, 0, -1), (-1, 0, 0)

        # Above: the aerial's hump on the brow, a round silver lamp behind it, and two cameras along the spine.
        ring = lambda y, x, r, n=36: [(y + r * cos(i * tau / n), x + r * sin(i * tau / n)) for i in range(n + 1)]
        line(g, top, [[(f * 27, -62), (f * 27.5, 0), (f * 28.5, 80), (f * 30, 130), (f * 27, 160)] for f in (1, -1)] + [[(-27, 160), (27, 160)], [(-37, 104), (37, 104)], [(-35, -48), (35, -48)]], seam)
        c = Vector(top(0, 145, 0))
        for r, z0, z1, r1, m in ((16.5, 0.0, 3.0, 15.0, light), (15.0, 3.0, 5.6, 11.5, light), (11.5, 5.6, 6.8, 8.0, light)):
            g.tube("Aerial hump", c + Vector((0, 0, z0 - 1)), c + Vector((0, 0, z1 - 1)), r, m, r1, 44)
        g.torus("Hump joint", c + Vector((0, 0, 0.4)), U, 16.6, 0.35, seam, 44, 5)
        c = Vector(top(0, 88, 0))
        g.tube("Beacon seat", c - Vector((0, 0, 2)), c + Vector((0, 0, 1.0)), 11.0, dark, 10.6, 44)
        g.tube("Beacon ring", c, c + Vector((0, 0, 1.8)), 9.6, "Alloy", 9.0, 44)
        g.ball("Beacon dome", c + Vector((0, 0, 1.2)), (7.6, 7.6, 3.4), "Ice", 32, 12)
        for i in range(8):
            a = i * tau / 8
            g.tube("Beacon cell", c + Vector((5.0 * cos(a), 5.0 * sin(a), 3.2)), c + Vector((5.0 * cos(a), 5.0 * sin(a), 4.0)), 0.9, "Gold", n=10)
        for x in (30, -28):
            oval = [(v * 0.78, x + (u - x) * 1.25) for v, u in ring(0, x, 10)]
            tile(g, "Camera seat", top, oval[:-1], dark, U, 0.2)
            line(g, top, [oval], seam, 0.8, 0.35)
            eye(g, top(0, x, -1.4), U, 5.8, dark, "LensBlue", 0.40, "Pewter")
        screws(g, top, [(f * y, x) for f in (1, -1) for y, x in ((12, 62), (31, 112), (30.5, -40))], 1.5)
        for f in (1, -1):
            tile(g, "Status lamp", top, ring(f * 5, 2, 1.3, 14)[:-1], "Jade" if f > 0 else "Fog", U, 0.3)
            way = (1, f * 0.50, 0.04)
            eye(g, seat(shell, (140, f * 19, 101), way), way, 9.2, grey, "LensBlue", 0.30, orange)
            way = (-1, f * 0.34, 0.10)
            eye(g, seat(shell, (-40, f * 16, 88), way), way, 7.8, grey, "EvoGreen", 0.30, orange)

        # Behind: the battery with its lamps and power button, a row of grilles and the covered sockets.
        text(g, "AUTEL", 26, back, "EvoText", B, (0, 90.5))
        line(g, back, [[(-26, 82), (26, 82)], [(-26, 82), (-26, 38), (-24, 34), (24, 34), (26, 38), (26, 82)]], seam, 0.9)
        for i in range(4):
            tile(g, "Charge lamp", back, rounded(-9.8 + 6 * i, -8.4 + 6 * i, 69.4, 73, 0.45)[:-1], "Jade" if i < 3 else dark, B, 0.35)
        line(g, back, [ring(0, 57, 7.2)], seam, 0.9, 0.3)
        line(g, back, [[(3.2 * sin(a), 57 + 3.2 * cos(a)) for a in (lerp(0.55, tau - 0.55, i / 20) for i in range(21))], [(0, 57), (0, 61)]], "EvoText", 0.6, 0.4)
        for i in range(4):
            y = -16.8 + 11.2 * i
            tile(g, "Rear grille", back, rounded(y - 4.9, y + 4.9, 25.6, 31.6, 0.25)[:-1], "MissileBlack", B, 0.3)
            for a in range(5):
                for b in range(3):
                    g.tube("Grille stud", back(y - 3.6 + 1.8 * a, 26.9 + 1.7 * b, 0.3), back(y - 3.6 + 1.8 * a, 26.9 + 1.7 * b, 0.8), 0.45, "Launcher", n=6)
        screws(g, back, [(f * 28.5, 40) for f in (1, -1)], 1.5)

        # The flanks: joints, finned heat sinks low down, a covered port, and vents.
        for f in (1, -1):
            side = flank(f)
            N = (0, f, 0)
            at = lambda x, z, f=f: (-f * x, z)
            line(g, side, [[at(x, z) for x, z in ((-66, 80), (0, 86), (60, 92), (104, 96), (130, 99), (168, 101))], [at(x, z) for x, z in ((-66, 40), (0, 40), (84, 44), (104, 60), (116, 97.6))], [at(-52, z) for z in range(18, 100, 6)]], seam, 0.7)
            sink = [at(*q) for q in rounded(20, 78, 20, 36, 0.2)]
            tile(g, "Heat sink", side, sink[:-1], metal, N, 0.2)
            line(g, side, [sink], dark, 0.8, 0.35)
            for i in range(17):
                g.box("Heat sink fin", side(*at(23 + 3.25 * i, 28), 0.8), (1.0, 2.2, 13), metal, 0.25)
            port = [at(*q) for q in rounded(-40, -10, 52, 66, 0.3)]
            line(g, side, [port], seam, 0.7)
            tile(g, "Cover grip", side, [at(*q) for q in rounded(-37.5, -35, 55, 63, 0.45)[:-1]], seam, N, 0.25)
            for i in range(7):
                hole = [at(8 + 5.2 * i + u, 56 + v) for u, v in rounded(-1.5, 1.5, -6, 6, 0.48)[:-1]]
                tile(g, "Side vent", side, hole, "MissileBlack", N, 0.25)
            screws(g, side, [at(-58, 30), at(88, 30), at(150, 96), at(-58, 88), at(64, 84)], 1.5)
            tile(g, "Orange tab", side, [at(*q) for q in rounded(70, 82, 86.5, 89, 0.45)[:-1]], orange, N, 0.25)

        # Underneath: a metal plate with ribbed fields, a square fan grille, two round cameras and two landing lamps.
        plate = rounded(-27, 27, -44, 94, 0.08)
        tile(g, "Belly plate", under, plate[:-1], metal, D, 0.2)
        line(g, under, [plate], dark, 0.9, 0.35)
        for f in (1, -1):
            for x0, x1 in ((-38, -16), (52, 72)):
                field = rounded(f * 5, f * 24, x0, x1, 0.12)
                line(g, under, [field], seam, 0.6, 0.4)
                for i in range(6):
                    g.box("Plate rib", under(f * (7.4 + 2.9 * i), (x0 + x1) / 2, 0.6), (x1 - x0 - 4, 1.1, 1.3), metal, 0.25)
            eye(g, under(f * 14.5, 41, -1.4), D, 6.8, "Launcher", "LensBlue", 0.45, "Pewter")
            c = Vector(under(f * 9, 83, 0))
            g.box("Lamp bezel", c, (12, 15, 1.6), "MissileBlack", 0.6)
            g.box("Landing lamp", c - Vector((0, 0, 0.7)), (8.6, 11.6, 1.4), "Alloy", 0.5)
            for i in range(2):
                g.tube("Lamp cell", c + Vector((0, 2.9 * (2 * i - 1), -1.2)), c + Vector((0, 2.9 * (2 * i - 1), -1.9)), 2.2, "Frost", n=20)
            screws(g, under, [(f * 24, x) for x in (-41, -10, 34, 48, 76, 91)] + [(f * 28.8, 100)], 1.6)
            c = Vector(under(f * 25.5, -54, 0))
            g.box("Rubber foot", c, (14, 7, 4), "Rubber", 1.6)
        fan = rounded(-17, 17, -10, 29, 0.12)
        tile(g, "Fan opening", under, fan[:-1], "MissileBlack", D, 0.35)
        line(g, under, [fan], dark, 1.2, 0.5)
        c = Vector(under(0, 9.5, 0.4))
        for i in range(9):
            a = i * tau / 9
            g.box("Fan blade", c + Vector((9 * cos(a), 9 * sin(a), 0)), (10, 3.4, 0.5), "Launcher", rotation=Matrix.Rotation(a + 0.4, 4, "Z"))
        g.tube("Fan hub", c, c - Vector((0, 0, 0.8)), 5.0, "Launcher", 4.6, 28)
        for i in range(8):
            g.box("Fan guard", under(0, -7 + 4.72 * i, 1.0), (1.3, 33, 1.2), metal, 0.3)
        for y in (-8.5, 8.5):
            g.box("Fan guard", under(y, 9.5, 1.2), (38, 1.3, 1.2), metal, 0.3)
        text(g, "EVO MAX 4T", 26, under, "EvoText", D, (0, 100.5), 0.45)
        line(g, under, [[(-4, x), (4, x)] for x in (-36, -32, -28, -24, -20)], seam, 0.5, 0.4)

        # The camera: a metal yaw motor under the brow, an arm down one side, and a box with a rangefinder, thermal, zoom and wide lens.
        g.tube("Yaw mount", (154, 0, 86), (154, 0, 80), 22, dark, 21, 44)
        for i in range(6):
            a = (i + 0.5) * tau / 6
            g.tube("Mount damper", (154 + 18 * cos(a), 18 * sin(a), 81), (154 + 18 * cos(a), 18 * sin(a), 77), 2.6, "Rubber", 2.2, 16)
        g.tube("Yaw motor", (154, 0, 80), (154, 0, 72.6), 15.5, metal, 15.0, 44)
        for z in (74, 76, 78):
            g.torus("Motor rib", (154, 0, z), U, 15.4, 0.45, "Pewter", 44, 5)
        limb(g, "Gimbal arm", [(148, 0, 72, 9, 4.2), (145, 18, 72, 9, 4.4), (144, 32, 68, 9, 4.6), (145, 37.4, 58, 9.6, 3.8), (148, 37.6, 46, 10.6, 3.6)], metal, e=0.6)
        with k.placed(g, Matrix.Translation((154, 0, 44))):
            k.prism(g, "Camera body", [(y * 31, z * 26) for y, z in ((1, 1), (-1, 1), (-1, -1), (1, -1))], -20, 20, light, r=9, n=7, trim=2.6)
            k.prism(g, "Camera waist", [(y * 31.5, z * 26.5) for y, z in ((1, 1), (-1, 1), (-1, -1), (1, -1))], -15, 9, metal, r=9, n=7, trim=0.8)
            for f in (1, -1):
                g.tube("Tilt motor", (-6, f * 30, 2), (-6, f * 35.4, 2), 14.5, metal, 14.0, 44)
                g.torus("Motor rib", (-6, f * 33.0, 2), (0, 1, 0), 14.4, 0.5, "Pewter", 44, 5)
                g.tube("Motor cap", (-6, f * (41.4 if f > 0 else 35.4), 2), (-6, f * (42.6 if f > 0 else 36.6), 2), 10.5, dark, 10.0, 40)
                for i in range(6):
                    a = i * tau / 6
                    q = (41.4 if f > 0 else 35.4)
                    g.tube("Cap screw", (-6 + 8 * cos(a), f * q, 2 + 8 * sin(a)), (-6 + 8 * cos(a), f * (q + 1.7), 2 + 8 * sin(a)), 0.9, "Bolt", n=8)
            g.tube("Tilt motor", (-6, 35, 2), (-6, 41.4, 2), 12.4, light, 12.4, 44)
            for i in range(11):
                g.box("Camera fin", (-20.6, 0, -18 + 3.6 * i), (2.6, 46, 1.3), metal, 0.3)
            face = k.sheet((20, 0, 0), (0, 1, 0), (0, 0, 1))
            N = (1, 0, 0)
            line(g, face, [rounded(-27, 27, -22.6, 22.6, 0.2), [(-27, 2.0), (27, 2.0)]], "Pewter", 0.9, 0.3)
            pane = rounded(-24.5, -3.0, 4.6, 20.6, 0.18)
            tile(g, "Rangefinder window", face, pane[:-1], "Ice", N, 0.4)
            line(g, face, [pane], dark, 0.9, 0.6)
            tile(g, "Rangefinder cell", face, rounded(-21, -6.6, 7.2, 18, 0.3)[:-1], "Cobalt", N, 0.7)
            for at, r, glass, rim in (((13.4, 12.4), 9.0, "EvoHeat", "Launcher"), ((10.4, -10.4), 11.4, "EvoGreen", dark), ((-14.8, -10.6), 7.0, "LensBlue", dark)):
                with k.placed(g, Matrix.Translation((20, at[0], at[1]))):
                    turned(g, "Lens rim", [(-1, r * 1.06), (1.5, r * 1.02), (1.5, r * 0.90), (0.5, r * 0.84), (0.5, 0.1)], rim, 44)
                    turned(g, "Lens glass", [(0.6, r * 0.82), (1.3, r * 0.55), (1.6, r * 0.05)], glass, 40)
                    if glass != "EvoHeat":
                        g.torus("Lens thread", (1.2, 0, 0), (1, 0, 0), r * 0.70, 0.22, "Launcher", 40, 5)
                        turned(g, "Lens iris", [(1.2, r * 0.36), (1.75, r * 0.30), (1.8, 0.05)], "MissileBlack", 30)
        g.line("Gimbal ribbon", k.curve([(134, -9, 78), (131, -18, 70), (134, -24, 58), (138, -24, 50)], 6), 2.0, "MissileBlack", 8)

        # The arms: the front pair high on tall legs, the rear pair low.
        for sx, f, (x, y, z) in EVO_MOTORS:
            if sx > 0:
                path = [(118, f * 34, 99, 10.5, 9.6), (121, f * 52, 99, 10, 9), (128, f * 88, 98.6, 9, 7.8), (139, f * 146, 98.4, 8.8, 7.6), (145, f * 176, 99.4, 9.8, 9), (147.5, f * 190, 100, 11, 10)]
                g.tube("Arm hinge", (119, f * 40, 87), (119, f * 40, 111), 11.6, grey, n=40)
                g.torus("Hinge joint", (119, f * 40, 111), U, 9.4, 0.4, seam, 36, 4)
                leg = [(x, y, 112, 15.6, 15.6), (x, y, 100, 15.8, 15.8), (x, y, 88, 14.4, 14.4), (x, y, 66, 11.4, 10.8), (x, y, 34, 9.0, 8.4), (x, y, 4, 7.6, 7.0), (x, y, 2, 6.8, 6.2)]
            else:
                path = [(-36, f * 24, 42, 12, 10), (-54, f * 42, 43, 11, 9.4), (-84, f * 80, 46.6, 9.4, 8), (-122, f * 131, 52.4, 9.0, 7.8), (-140, f * 155, 55.4, 10, 9), (-146, f * 163, 56.4, 11.2, 10)]
                leg = [(x, y, 68, 15.4, 15.4), (x, y, 57, 15.6, 15.6), (x, y, 46, 14.2, 14.2), (x, y, 30, 10.8, 10.4), (x, y, 6, 8.0, 7.6), (x, y, 2, 7.0, 6.6)]
            arm = limb(g, "Arm", path, grey)
            pod = limb(g, "Motor leg", leg, grey, (1, 0, 0), 0.80)
            low = leg[-1][2]
            g.tube("Foot pad", (x, y, low + 0.4), (x, y, low - 1.8), leg[-1][3], "Rubber", leg[-1][3] * 0.9, 24)
            motor(g, (x, y, z), 15.6, 22, "MissileBlack", orange)
            a, b = Vector(path[1][:3]), Vector(path[-2][:3])
            way = (b - a).normalized()
            over, below = k.cast(arm, (0, 0, 300), (0, -1, 0), (1, 0, 0)), k.cast(arm, (0, 0, -300), (0, 1, 0), (1, 0, 0))
            along = lambda t, w: a.lerp(b, t) + Vector((-way.y, way.x, 0)) * w
            on = lambda surface, sign: (lambda t, w, gap: surface(sign * along(t, w).y, along(t, w).x, gap))
            upper, lower = on(over, -1), on(below, 1)
            for surface in (upper, lower):
                line(g, surface, [[(t, w) for w in (-7.4, -3.5, 0, 3.5, 7.4)] for t in (0.02, 0.88)], seam, 0.7)
            line(g, lower, [[(0.18, -4.2), (0.64, -4.2), (0.64, 4.2), (0.18, 4.2), (0.18, -4.2)]], seam)
            screws(g, lower, [(0.10, 0), (0.71, 0), (0.80, 0)], 1.5)
            if sx > 0:
                fore, aft = k.cast(arm, (500, 0, 0), (0, 1, 0), (0, 0, 1)), k.cast(arm, (-500, 0, 0), (0, -1, 0), (0, 0, 1))
                text(g, "EVO MAX", 44, fore, orange, (1, 0, 0), (f * 104, 98.6))
                tile(g, "Orange stripe", fore, [(f * u, v) for u, v in rounded(134, 158, 97.2, 100.0, 0.45)[:-1]], orange, (1, 0, 0))
                tile(g, "Orange stripe", aft, [(-f * u, v) for u, v in rounded(80, 158, 97.4, 99.8, 0.45)[:-1]], orange, (-1, 0, 0))
            else:
                tile(g, "Arm recess", lower, [(0.05, -5.8), (0.05, 5.8), (-0.12, 0.0)], seam, D, 0.12)
                screws(g, over, [(-(f * 42), -54)], 1.8)
            for way in (1, -1):
                lamp(g, (x + way * 14.6, y, z - 19), (way, 0, -0.10), 9.0, 7.0, "Red" if f > 0 else "Jade", "EvoSeam")
            shin = k.cast(pod, (x + 300 * sx, y, 0), (0, sx, 0), (0, 0, 1))
            line(g, shin, [rounded(-2.6, 2.6, 14, z - 34, 0.45)], seam, 0.6)
        k.quiet(g, 36)
    for i, (sx, f, (x, y, z)) in enumerate(EVO_MOTORS):
        folding(g, T @ Vector((x, y, z + 27)), 131.5 * s, 21 * s, f if sx > 0 else -f, (1.02, -0.70, 0.36, -1.22)[i], "EvoBlade")


def bolt(g):
    """The reconnaissance version, its accessory rail bare. Its maker publishes no dimensions, so these come from photographs."""
    white, seam, dark, panel, metal, lampy = "BoltShell", "BoltSeam", "BoltDark", "BoltPanel", "BoltMetal", "BoltLamp"
    s = 2.4 / 1020
    T = Matrix.Scale(s, 4) @ Matrix.Translation((0, 0, -75))
    motors = [(sx, f, Vector((250 * sx, f * 320, 122 if sx > 0 else 142))) for sx in (1, -1) for f in (1, -1)]
    half = lambda x, top, deck, shoulder, waist, low, foot: (x, (0, top), deck, shoulder, waist, low, foot, (0, foot[1]))
    ring = lambda u, v, r, n=28: [(u + r * cos(i * tau / n), v + r * sin(i * tau / n)) for i in range(n + 1)]
    U, D, B, A = (0, 0, 1), (0, 0, -1), (-1, 0, 0), (1, 0, 0)
    with k.placed(g, T):
        # A white faceted shell: broad shoulders that carry the arms, a ribbed waist, and cheeks that run down to the keel.
        shell = moulded(g, "Body", [
            half(-162, 70, (34, 70), (47, 68), (56, 64), (53, 52), (40, 49)),
            half(-142, 118, (34, 118), (47, 108), (62, 90), (54, 50), (40, 48)),
            half(-125, 121, (35, 121), (49, 111), (65, 92), (56, 49), (40, 48)),
            half(-95, 120, (35, 120), (46, 111), (64, 92), (56, 49), (40, 48)),
            half(-78, 116, (34, 116), (44, 107), (58, 91), (55, 49), (40, 48)),
            half(6, 112, (33, 112), (43, 103), (57, 87), (55, 49), (40, 48)),
            half(53, 109, (32, 109), (42, 100), (57, 84), (50, 8), (38, 4)),
            half(75, 107, (32, 107), (43, 98), (60, 82), (49, 6), (37, 2)),
            half(112, 103, (31, 103), (43, 94), (62, 77), (47, 5), (36, 1)),
            half(130, 100, (30, 100), (41, 91), (58, 73), (45, 12), (35, 8)),
            half(160, 94, (28, 94), (38, 86), (52, 70), (42, 25), (33, 21)),
            half(166, 90, (26, 90), (35, 83), (48, 69), (40, 29), (31, 26)),
        ], white, white, 2.2, 1, 17)
        top, under, back, flank = looks(shell)

        # The deck: ribs down both edges, the navigation box, the bare accessory rail and the hinged aerials.
        for i in range(37):
            x = -84 + 5 * i
            line(g, top, [[(f * y, x) for y in (20, 32, 38, 41, 44, 47, 50)] for f in (1, -1)], dark, 2.1, 0.3)
            for f in (1, -1):
                g.box("Deck rib", Vector(top(f * 25.5, x + 2.5, 0.7)), (2.7, 12, 2.0), white, 0.5)
        with k.placed(g, Matrix.Translation((50, 0, 108))):
            plan = [(32, 17), (24, 25), (-24, 25), (-32, 17), (-32, -17), (-24, -25), (24, -25), (32, -17)]
            k.stack(g, "Navigation box", plan, [(-4, 1), (12, 1), (21, 0.80), (22.4, 0.76)], dark)
            k.stack(g, "Box gasket", plan, [(2.4, 1.02), (3.6, 1.02)], "MissileBlack")
            lid = k.sheet((0, 0, 22.4), (0, -1, 0), (1, 0, 0))
            line(g, lid, [ring(0, 0, 6.5), rounded(-15, 15, -20, 20, 0.2)], panel, 0.7, 0.35)
            screws(g, lid, [(f * 15.5, a * 21) for f in (1, -1) for a in (1, -1)], 1.4)
            k.disc(g, lambda a, b, gap: lid(a, b, gap), 3.0, lampy, 0.5, 24)
        for f in (1, -1):
            k.prism(g, "Accessory rail", [(f * 9 + y, 113.5 + z) for y, z in ((-3.4, -3), (3.4, -3), (3.4, 5), (4.6, 7), (-4.6, 7), (-3.4, 5))], -92, 6, dark, r=0.6)
            for i in range(9):
                g.box("Rail notch", (lerp(-84, -2, i / 8), f * 9, 120.6), (3.6, 9.6, 1.0), "MissileBlack")
        g.box("Rail socket", (-20, 0, 115.6), (16, 9, 6), "MissileBlack", 1)
        for i in range(8):
            g.tube("Socket pin", (-26 + 4 * (i % 4), 2 * (2 * (i // 4) - 1), 118.4), (-26 + 4 * (i % 4), 2 * (2 * (i // 4) - 1), 119.6), 0.8, "Gold", n=8)
        screws(g, top, [(0, -88), (0, -60), (0, 10), (0, 92)], 2.0)
        k.prism(g, "Aerial mount", [(-31, 117), (-31, 133), (-27, 137), (27, 137), (31, 133), (31, 117)], -150, -124, dark, (0.10, 0), 2.0)
        g.box("Mount bridge", (-137, 0, 136), (24, 15, 6), panel, 1.6)
        rear = k.sheet((-150.6, 0, 128), (0, -1, 0), (0, 0, 1))
        for f in (1, -1):
            for words, wide, z in (("POSITION", 13, 3.4), ("BEFORE FLIGHT", 18, -0.6)):
                text(g, words, wide, rear, "Fog", B, (f * 18, z), 0.5)
            tile(g, "Mount arrow", rear, [(f * 28.6, 6.0), (f * 28.6, 2.8), (f * 25.4, 6.0)], "Fog", B, 0.5)
            g.tube("Aerial hinge", (-137, f * 30, 128), (-137, f * 38, 128), 5.4, dark, 5.0, 26)
            g.tube("Hinge screw", (-137, f * 38, 128), (-137, f * 39.2, 128), 2.6, "Bolt", n=16)
            with k.placed(g, Matrix.Translation((-137, f * 35, 128)) @ Matrix.Rotation(-f * 0.09, 4, "X") @ Matrix.Rotation(-0.05, 4, "Y")):
                g.box("Aerial foot", (0, 0, 7), (9.5, 5.4, 14), dark, 1.2)
                g.box("Whip aerial", (0, 0, 42), (8.0, 3.6, 62), panel, 1.4)
                g.box("Aerial mark", (0, 0, 60), (8.3, 3.9, 2.2), "Fog", 0.4)
        tile(g, "Mount lamp", rear, rounded(-5.5, 5.5, -8.6, -6.8, 0.4)[:-1], lampy, B, 0.5)

        # Behind: the status panel on the sloping tail, with the number under it and two corner vents.
        plan = [(29, 86), (31, 88.5), (31, 104), (27, 108), (-29, 108), (-31, 105.5), (-31, 90), (-27, 86)]
        tile(g, "Status panel", back, plan, panel, B, 0.4)
        line(g, back, [[*plan, plan[0]]], "MissileBlack", 0.9, 0.55)
        for u, z, paint in ((-17, 103, "Fog"), (-2, 103, "Fog"), (9, 103, "LensBlue"), (-17, 91, lampy), (-9, 97, "Fog"), (-2, 91, "Fog")):
            tile(g, "Status lamp", back, ring(u, z, 1.7, 14)[:-1], paint, B, 0.7)
            line(g, back, [ring(u, z, 2.3, 16)], "MissileBlack", 0.6, 0.8)
        for words, wide, u, z in (("SYSTEM", 8, -24, 103), ("LINK", 5, -8, 103), ("PWR", 4.4, 4, 103), ("BATT", 5.4, -24, 92.4), ("STATUS", 7, -24, 89.4)):
            text(g, words, wide, back, "Fog", B, (u, z), 0.7)
        c, n = k.normal(back, 21, 96.5, 0.5, 0.5)
        g.tube("Power button", c, c + n * 2.4, 6.2, "MissileBlack", 5.8, 32)
        g.torus("Button ring", c + n * 1.0, n, 6.6, 0.6, metal, 32, 5)
        text(g, "007", 18, back, "MissileBlack", B, (18, 77), 0.4)
        text(g, "AI", 4.6, back, "MissileBlack", B, (5.4, 75), 0.4)
        for f in (1, -1):
            tile(g, "Corner vent", back, [(f * 50, 54), (f * 50, 64), (f * 43, 54)], "MissileBlack", B, 0.4)
        line(g, back, [[(-46, 70.5), (46, 70.5)]], seam, 0.6)

        # The battery slides in from behind, under the shell: ribbed flanks, a release at the tail and a taped keel.
        pack = k.prism(g, "Battery", [(-38, 4), (-35, 1), (35, 1), (38, 4), (38, 60), (-38, 60)], -159, 48, dark, (0.12, 0), 2.6)
        _, keel, tail, wall = looks(pack)
        for f in (1, -1):
            N, side = (0, f, 0), wall(f)
            at = lambda x, z, f=f: (-f * x, z)
            line(g, side, [[at(*q) for q in ((-150, 7), (-150, 45), (4, 45), (34, 7), (-150, 7))]], "MissileBlack", 1.0, 0.35)
            for i in range(47):  # its diagonal ribs, cut to the panel
                x = -184 + 4.6 * i
                t0, t1 = max(0, (-147 - x) / 34), min(1, (31 - x) / 62)
                if t1 - t0 > 0.05:
                    line(g, side, [[at(x + 34 * t, 9 + 34 * t) for t in (t0, (t0 + t1) / 2, t1)]], panel, 1.7, 0.4)
            tile(g, "Battery label", side, [at(*q) for q in ((-146, 28), (-146, 42), (-102, 42), (-102, 28))], dark, N, 0.6)
            for words, wide, z in (("BATTERY", 17, 38.4), ("RELEASE", 17, 34.4)):
                text(g, words, wide, side, "Fog", N, at(-130, z), 0.9)
            for i in range(3):
                tile(g, "Label bar", side, [at(-116 + 4.4 * i + u, 36 + v) for u, v in ((-1.6, -3), (0.6, -3), (2.0, 3), (-0.2, 3))], "Fog", N, 0.9)
            tile(g, "Charge strip", side, [at(*q) for q in rounded(-96, -20, 11, 13.4, 0.45)[:-1]], metal, N, 0.9)
            g.box("Release tab", (-151, f * 39.5, 40), (15, 6, 11), dark, 1.4)
            for i in range(4):
                g.box("Tab grip", (-155.5 + 3 * i, f * 42.6, 40), (1.2, 0.9, 8.6), "Launcher")
            k.prism(g, "Keel strip", [(f * 27, 1.6), (f * 34, 1.6), (f * 33, -2.6), (f * 28, -2.6)], -150, 46, "Rubber", r=0.8)
            tile(g, "Release arrow", tail, [(f * 17, 40.4), (f * 17, 44.6), (f * 12.8, 40.4)], "Fog", B, 0.4)
        text(g, "RELEASE", 14, tail, "Fog", B, (0, 42.4), 0.4)
        line(g, tail, [rounded(-31, 31, 8, 36, 0.12)], "MissileBlack", 0.8, 0.35)
        for i in range(6):
            line(g, tail, [[(-25, 12 + 4 * i), (25, 12 + 4 * i)]], panel, 1.4, 0.35)
        for x0, x1 in ((-148, -104), (-98, -54), (-48, -4), (2, 40)):
            field = rounded(-23, 23, x0, x1, 0.12)
            line(g, keel, [field], "MissileBlack", 1.0, 0.4)
            for i in range(9):
                line(g, keel, [[(-20 + 5 * i, x0 + 3), (-20 + 5 * i, x1 - 3)]], panel, 1.8, 0.45)
        tile(g, "Keel label", keel, rounded(-17, 17, -92, -60, 0.1)[:-1], "Fog", D, 0.9)
        for words, wide, x in (("BATTERY PACK", 27, -67), ("LI-ION", 13, -73.5), ("RECHARGEABLE", 24, -80)):
            text(g, words, wide, keel, "MissileBlack", D, (0, x), 1.3)
        for i in range(17):
            tile(g, "Bar code", keel, [(-14 + 1.7 * i + u, x) for u, x in ((0, -89), (0.5 + 0.25 * (i % 3), -89), (0.5 + 0.25 * (i % 3), -84), (0, -84))], "MissileBlack", D, 1.3)

        # Flanks: joints, the number and marks, screws, and a round camera on each cheek.
        for f in (1, -1):
            N, side = (0, f, 0), flank(f)
            at = lambda x, z, f=f: (-f * x, z)
            line(g, side, [[at(x, z) for x, z in ((-140, 87), (-96, 88.5), (-79, 87.5), (6, 83.5), (52, 80.5))], [at(-92, z) for z in (52, 64, 76, 88)], [at(x, z) for x, z in ((58, 20), (64, 50), (72, 78))], [at(x, z) for x, z in ((146, 24), (140, 48), (144, 72))]], seam, 0.6, 0.3)
            text(g, "007", 25, side, "MissileBlack", N, at(-64, 68), 0.4)
            text(g, "AI", 5, side, "MissileBlack", N, (64 * f - 9.4, 78), 0.4)
            text(g, "ANDURIL", 24, side, "MissileBlack", N, at(92, 58), 0.4)
            line(g, side, [[at(78, 40), at(112, 52)]], "MissileBlack", 0.9, 0.4)
            for i in range(9):
                tile(g, "Data block", side, [at(-4 + 2.3 * i + u, z) for u, z in ((0, 72), (1.3, 72), (1.3, 79), (0, 79))], seam, N, 0.4)
            screws(g, side, [at(x, z) for x, z in ((-84, 80), (24, 77), (-86, 56), (-20, 56), (106, 24), (68, 14), (148, 62))], 1.9)
            eye(g, side(*at(124, 56), 0.4), N, 6.8, dark, "LensBlue", 0.55, metal)
            for i in range(5):
                tile(g, "Shoulder vent", side, [at(-121 + 4.6 * i + u, z) for u, z in ((0, 60), (2.2, 60), (5.2, 74), (3.0, 74))], "MissileBlack", N, 0.9)

        # The nose: a camera turret recessed between two cheek plates, under a dark hood.
        k.prism(g, "Turret bay", [(-38, 36), (-38, 84), (38, 84), (38, 36)], 158, 184, "MissileBlack", r=3)
        k.prism(g, "Nose hood", [(-39, 82), (-30, 90.5), (30, 90.5), (39, 82)], 158, 199, dark, (0, -0.5), 1.4)
        k.prism(g, "Nose chin", [(-33, 38), (33, 38), (27, 28), (-27, 28)], 158, 196, white, (0, 0.5), 1.4)
        hood = k.sheet((180, 0, 90.5), (0, -1, 0), (1, 0, 0))
        line(g, hood, [[(-24, -10), (24, -10), (20, 12), (-20, 12), (-24, -10)]], panel, 0.8, 0.35)
        screws(g, hood, [(f * 26, 10) for f in (1, -1)], 1.6)
        for f in (1, -1):
            with k.placed(g, Matrix.Translation((150, f * 48.5, 0)) @ Matrix.Rotation(-f * 0.10, 4, "Z")):
                k.plate(g, "Cheek plate", [(-6, 90), (42, 88), (61, 74), (63, 58), (47, 38), (-6, 22)], 7, white, 0.07)
                face = k.sheet((0, f * 3.5, 0), (-f, 0, 0), (0, 0, 1))
                line(g, face, [[(-f * x, z) for x, z in ((2, 80), (38, 79), (52, 69), (54, 59), (42, 45), (2, 33), (2, 80))]], seam, 0.6, 0.4)
                screws(g, face, [(-f * x, z) for x, z in ((7, 74), (7, 40), (45, 66))], 1.7)
            for i in range(5):
                g.box("Turret louvre", (185, f * 31, 44 + 7.6 * i), (3, 11, 3.0), panel, 0.6)
        g.tube("Tilt axle", (184, -27, 61), (184, 27, 61), 7.5, metal, n=28)
        with k.placed(g, Matrix.Translation((188, 0, 61)) @ Matrix.Rotation(0.12, 4, "Y")):
            k.prism(g, "Camera", [(-21, -17), (-21, 17), (21, 17), (21, -17)], -12, 12, dark, r=4, n=5, trim=1.4)
            k.prism(g, "Camera bezel", [(-18.5, -14.5), (-18.5, 14.5), (18.5, 14.5), (18.5, -14.5)], 11, 13.4, panel, r=3, n=5, trim=0.7)
            for y, z, r, glass, rim in ((-6.4, 0.4, 10.6, "Gold", metal), (10.8, 6.6, 5.4, "LensBlue", "MissileBlack"), (10.8, -6.4, 5.4, "Lens", "MissileBlack")):
                with k.placed(g, Matrix.Translation((13.2, y, z))):
                    turned(g, "Lens rim", [(-1, r * 1.06), (2.0, r * 1.02), (2.0, r * 0.88), (0.8, r * 0.82), (0.8, 0.1)], rim, 40)
                    turned(g, "Lens glass", [(0.9, r * 0.80), (1.8, r * 0.52), (2.1, r * 0.05)], glass, 36)
                    if r < 8:
                        turned(g, "Lens iris", [(1.6, r * 0.36), (2.3, r * 0.30), (2.35, 0.05)], "MissileBlack", 24)
            for f in (1, -1):
                g.tube("Tilt cap", (0, f * 21, 0), (0, f * 23.4, 0), 8.6, metal, 8.0, 32)
                g.tube("Cap screw", (0, f * 23.4, 0), (0, f * 24.2, 0), 2.4, "Bolt", n=6)
        label = rounded(-12, 12, 128, 135, 0.2)
        tile(g, "Caution label", top, label[:-1], "MissileBlack", U, 0.4)
        line(g, top, [label], lampy, 0.5, 0.6)
        tile(g, "Caution mark", top, [(-9.6, 129.4), (-5.4, 129.4), (-7.5, 133.6)], lampy, U, 0.7)
        text(g, "BOLT", 10, top, lampy, U, (4, 131.5), 0.7)
        line(g, top, [[(-30, 118), (30, 118)], [(-34, -108), (34, -108)]], seam, 0.6, 0.3)

        # Underneath the nose: a downward camera, a range finder and small covers.
        eye(g, under(0, 126, 0.3), D, 7.5, dark, "LensBlue", 0.40, metal)
        for f in (1, -1):
            c = Vector(under(f * 17, 126, 0))
            g.tube("Range finder", c, c - Vector((0, 0, 1.6)), 3.6, "MissileBlack", 3.3, 24)
            g.tube("Finder glass", c - Vector((0, 0, 1.4)), c - Vector((0, 0, 2.0)), 2.4, "Cobalt", n=20)
        for x0, x1 in ((62, 82), (88, 110)):
            line(g, under, [rounded(-26, 26, x0, x1, 0.12)], seam, 0.7, 0.35)
            screws(g, under, [(f * 22.5, x) for f in (1, -1) for x in (x0 + 4, x1 - 4)], 1.7)
        text(g, "ANDURIL", 30, under, "MissileBlack", D, (0, 72), 0.4)

        # Each arm folds at a latched hinge: a cast knuckle and lever, a woven carbon tube, and a clamp under the motor.
        for i, (sx, f, m) in enumerate(motors):
            root = Vector((100, f * 46, 107)) if sx > 0 else Vector((-112, f * 46, 127))
            way, long = (m - root).normalized(), (m - root).length
            g.tube("Arm hinge", root - Vector((0, 0, 24)), root + Vector((0, 0, 13)), 14.5, dark, 13.8, 40)
            g.torus("Hinge joint", root + Vector((0, 0, 13)), U, 11.5, 0.7, metal, 36, 5)
            g.tube("Hinge pin", root + Vector((0, 0, 12)), root + Vector((0, 0, 14.6)), 5.0, "Bolt", n=6)
            with k.placed(g, Matrix.Translation(root) @ way.to_track_quat("X", "Z").to_matrix().to_4x4()):
                limb(g, "Arm knuckle", [(0, 0, 0, 12, 11), (18, 0, 0, 14, 12.5), (34, 0, 0, 15.6, 14.4), (46, 0, 0, 16, 15.4)], dark, e=0.45, steps=3)
                g.tube("Arm collar", (45, 0, 0), (86, 0, 0), 16.2, dark, n=40)
                for x in (50, 80):
                    g.torus("Collar groove", (x, 0, 0), A, 16.2, 0.6, "MissileBlack", 40, 5)
                limb(g, "Latch lever", [(8, 0, 13, 9.5, 3.4), (24, 0, 19.5, 9.5, 3.0), (52, 0, 20, 8.0, 2.6), (72, 0, 22, 6.4, 2.2)], metal, e=0.45, steps=3, n=28)
                g.tube("Latch pin", (15, -11.5, 15), (15, 11.5, 15), 3.0, "Bolt", n=18)
                for y in (1, -1):
                    g.tube("Knuckle bolt", (30, y * 14.4, 0), (30, y * 17.2, 0), 3.4, "Bolt", n=6)
                    g.tube("Clamp bolt", (long - 24, y * 14, -9), (long - 24, y * 14, 9), 2.4, "Bolt", n=10)
                    g.box("Clamp ear", (long - 24, y * 14, 0), (18, 8, 11), dark, 1.4)
                g.tube("Arm tube", (84, 0, 0), (long - 34, 0, 0), 12.6, "Carbon", n=40)
                skin = lambda u, v, gap: Vector((u, (12.6 + gap) * cos(v / 12.6), (12.6 + gap) * sin(v / 12.6)))
                k.twill(g, skin, [(89, -39.4), (long - 38, -39.4), (long - 38, 39.4), (89, 39.4)], size=8.4, paint=panel, lift=0.3)
                over = lambda u, v, gap: skin(u, 12.6 * pi / 2 + v, gap)
                for j in range(8):  # narrow strips, to follow the round tube
                    tile(g, "Arm label", over, [(94, 1.5 * j - 6), (116, 1.5 * j - 6), (116, 1.5 * j - 4.5), (94, 1.5 * j - 4.5)], "Fog", U, 0.55)
                k.outward(k.letters(g, f"M{i + 1}", 10, lambda a, b: over(105 + a, -b, 0.9), "MissileBlack", 4), Vector(U))
                g.tube("Motor clamp", (long - 38, 0, 0), (long - 6, 0, 0), 15.4, dark, n=40)
                g.torus("Clamp lip", (long - 38, 0, 0), A, 15.2, 0.8, "MissileBlack", 40, 5)
            up = lambda a, b, q, paint, name, end=None, m=m: g.tube(name, m + Vector((0, 0, a)), m + Vector((0, 0, b)), q, paint, end, 40)
            up(-13, 12, 18, dark, "Motor mount")
            up(-18, -13, 13, dark, "Mount cap", 17.4)
            up(8, 12.4, 22.6, "Launcher", "Motor plate")
            for j in range(6):
                a = j * tau / 6
                spot = m + Vector((18.6 * cos(a), 18.6 * sin(a), 0))
                g.box("Mount rib", spot, (4.4, 3.0, 21), dark, 0.8, Matrix.Rotation(a, 4, "Z"))
                g.tube("Mount screw", m + Vector((9 * cos(a), 9 * sin(a), -17)), m + Vector((9 * cos(a), 9 * sin(a), -19)), 1.8, "Bolt", n=8)
            motor(g, (m.x, m.y, m.z + 12), 25, 18, "MissileBlack")
        k.quiet(g, 40)
    for i, (sx, f, m) in enumerate(motors):
        folding(g, T @ (m + Vector((0, 0, 37.5))), 190 * s, 33 * s, f if sx > 0 else -f, (0.80, -0.55, 0.30, -1.05)[i], "BoltProp")


EXHIBITS = {
    "bolt": ("Bolt", bolt),
    "mavic3": ("DJI-Mavic-3", mavic),
    "evomax": ("Autel-EVO-Max", evomax),
}
