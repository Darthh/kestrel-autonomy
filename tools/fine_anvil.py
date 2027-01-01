"""The Anduril Anvil, the quadcopter that stops small drones by flying into them: the plain aircraft, undersides included, unarmed.

Measured from four frames of Anduril's own video. The maker publishes a weight of about 5.3 kg but no size, so the scale rests on
propellers taken to be 13 inches across: then the motors stand 244 mm from the middle, and the body is about 104 mm wide and 237 mm
tall. Built in millimetres about the crossing of the arms: x to the front, y to port, z up along the rotors' axes. It is posed in
level flight. It attacks nose down, so the face with the cameras looks up here, and the camera bar sits at the front of that face.
The underside, the port flank's fittings and the words on the collar and the propellers are not legible in the photographs: those are guesses.
"""

from math import atan2, cos, pi, sin, tau

from mathutils import Matrix, Vector

import fine_kit as k
from fine_cameras import line, limb, motor, screws, text, tile
from fine_kit import rounded, turned
from fleet_geometry import lerp, smooth_rows

PALETTE = {
    "AnvilBody": "4b4b4d", "AnvilPack": "434446", "AnvilPod": "5d5c5f", "AnvilPodPanel": "4c4b4e", "AnvilSeam": "232427", "AnvilGloss": "17191b", "AnvilCover": "303135", "AnvilWell": "0d0e10",
    "AnvilSink": "d3d5d4", "AnvilBar": "cfd1d3", "AnvilBell": "a9abad", "AnvilCan": "a5a6a6", "AnvilFoil": "c6c8c6", "AnvilCoil": "a8562a", "AnvilGold": "c79a3f", "AnvilBlue": "2c55b4", "AnvilYellow": "f0dc3a",
    "AnvilTube": "3a3a3d", "AnvilProp": "1c1d20", "AnvilMark": "9fa3a6", "AnvilLens": "101a2c", "AnvilWindow": "0a0c10",
}
FINISH = {
    "AnvilBody": (0.05, 0.42, 0.35), "AnvilPack": (0.05, 0.45, 0.30), "AnvilPod": (0.0, 0.50, 0.20), "AnvilPodPanel": (0.0, 0.46, 0.25), "AnvilGloss": (0.05, 0.30, 0.50), "AnvilCover": (0.05, 0.32, 0.50),
    "AnvilSink": (1, 0.34, 0), "AnvilBar": (1, 0.24, 0), "AnvilBell": (1, 0.32, 0), "AnvilCan": (1, 0.36, 0), "AnvilFoil": (1, 0.40, 0), "AnvilCoil": (1, 0.34, 0), "AnvilGold": (1, 0.26, 0), "AnvilBlue": (1, 0.30, 0),
    "AnvilYellow": (0.0, 0.34, 0.50), "AnvilTube": (0.0, 0.34, 0.50), "AnvilProp": (0.0, 0.30, 0.50), "AnvilLens": (0, 0.08, 1), "AnvilWindow": (0, 0.10, 1),
}

S = 2.9 / 675  # units to a millimetre, for 675 mm across the turning rotors
REACH, BLADE, DISC = 244, 165, -45.5  # middle to motor, rotor radius, height of the rotors


def trunk(g, name, rows, paint, steps=3, sharp=30):
    """An upright box with rounded corners, from (z, rear, front, half width, corner radius) rows. Its flats are cut finely so that shade falls softly."""
    rings = []
    for z, rear, front, half, r in smooth_rows(rows, steps):
        ring, corners = [], ((front - r, half - r, 0), (rear + r, half - r, 1), (rear + r, r - half, 2), (front - r, r - half, 3))
        for (x, y, a), (u, v, _) in zip(corners, corners[1:] + corners[:1]):
            ring += [(x + r * cos((a + i / 8) * pi / 2), y + r * sin((a + i / 8) * pi / 2), z) for i in range(9)]
            end, start = ring[-1], (u + r * cos((a + 1) * pi / 2), v + r * sin((a + 1) * pi / 2))
            n = 12 if a % 2 else 8
            ring += [(lerp(end[0], start[0], i / n), lerp(end[1], start[1], i / n), z) for i in range(1, n)]
        rings.append(ring)
    return k.crisp(k.recalc(g.loft(name, rings, paint)), sharp)


def views(shell):
    """A part's skin from the front, the rear and each side as surfaces of (across, z), and from below as one of (y, x)."""
    flank = lambda f: k.cast(shell, (0, f * 400, 0), (-f, 0, 0), (0, 0, 1))
    return k.cast(shell, (400, 0, 0), (0, 1, 0), (0, 0, 1)), k.cast(shell, (-400, 0, 0), (0, -1, 0), (0, 0, 1)), flank, k.cast(shell, (0, 0, -400), (0, 1, 0), (1, 0, 0))


def blades(g, centre, sign, offset):
    """A pusher propeller in one piece, two blades under the motor on a blue adapter, in hangar units."""
    start, r, chord, q = len(g.parts), BLADE * S, 28.5 * S, S
    rows = smooth_rows([(r * t, chord * a, chord * c, 0, chord * w) for t, a, c, w in (
        (0.050, 0.20, 0.40, 0.20), (0.12, 0.28, 0.55, 0.15), (0.22, 0.44, 0.86, 0.105), (0.34, 0.52, 1.00, 0.085), (0.50, 0.49, 0.91, 0.072), (0.68, 0.40, 0.70, 0.062),
        (0.84, 0.28, 0.48, 0.052), (0.94, 0.18, 0.34, 0.044), (0.985, 0.09, 0.22, 0.034), (1.0, 0.0, 0.08, 0.016))], 3)

    def finish(w):
        at = k.on_wing(w, 0.46 * r, 0.47)
        k.outward(k.letters(g, "FALCON", 20 * q, lambda a, b: at(sign * a, b, 0.0005), "AnvilMark", 3), Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0)))
        for face in (1, -1):
            w.stripe(0.16 * r, 0.95 * r, 0.035, 0.055, "AnvilCover", face, 0.0004, "Blade crease")

    k.vanes(g, r, rows, 2, sign, "AnvilProp", offset, 0.78, 16, finish)
    for a, b, w, m, end, n in ((6.5, 4.2, 9.5, "AnvilBlue", 9.5, 36), (4.2, -4.2, 11.0, "AnvilProp", 11.0, 40),
                              (-4.2, -6.0, 9.0, "AnvilBlue", 8.4, 36), (-6.0, -7.0, 6.4, "AnvilBar", 6.4, 30), (-7.0, -11.5, 4.9, "AnvilBar", 4.9, 6), (-11.5, -16.5, 3.6, "AnvilBar", 1.2, 24)):
        g.tube("Rotor hub", (0, 0, a * q), (0, 0, b * q), w * q, m, end * q, n)
    for i in range(4):
        a = offset + pi / 4 + i * pi / 2
        g.tube("Hub screw", (7.2 * q * cos(a), 7.2 * q * sin(a), -5 * q), (7.2 * q * cos(a), 7.2 * q * sin(a), -7.2 * q), 1.3 * q, "Bolt", n=10)
    g.rotor(start, centre, "Z", sign)


def aerial(g):
    """A yellow-banded aerial: a split clamp round the arm, a neck that widens, and an eight-sided head under a dark cap."""
    def ring(z, size, square):
        out = []
        for i in range(72):
            a = i * tau / 72
            c, s = abs(cos(a)), abs(sin(a))
            r = size * lerp(1, (c**22 + s**22 + ((c + s) / 1.56) ** 22) ** (-1 / 22), square)  # flats that meet in soft corners
            out.append((r * cos(a), r * sin(a), z))
        return out
    part = lambda name, rows, paint: k.crisp(k.recalc(g.loft(name, [ring(*q) for q in rows], paint)), 24)
    part("Aerial clamp", [(-23, 12.4, 0), (-22, 13.8, 0), (16, 13.8, 0), (17, 13.4, 0)], "AnvilCover")
    part("Aerial neck", [(16, 12.9, 0), (20, 13.2, 0.1), (24, 14.4, 0.35), (30, 18.0, 0.7), (36, 22.2, 0.95), (39, 23.2, 1), (42, 23.4, 1)], "AnvilCover")
    part("Yellow band", [(41.4, 22.8, 1), (41.9, 24.4, 1), (43.2, 25.3, 1), (45, 25.6, 1), (51, 25.6, 1), (52.6, 25.1, 1), (55.4, 22.9, 1), (56.4, 21.6, 1), (56.6, 20.2, 1)], "AnvilYellow")
    part("Cap gasket", [(55.5, 20.3, 1), (57.0, 20.3, 1)], "AnvilWell")
    part("Aerial cap", [(56, 19.4, 1), (58.6, 19.4, 1), (59.6, 18.9, 1), (60.0, 17.8, 1)], "AnvilCover")
    g.torus("Clamp joint", (0, 0, -9), (0, 0, 1), 13.75, 0.35, "AnvilWell", 44, 4)
    for f in (1, -1):
        g.box("Clamp split", (0, f * 13.6, -3), (1.0, 0.9, 38), "AnvilWell")
        for d in (1, -1):
            g.box("Clamp ear", (d * 3.6, f * 13.8, -3), (5.6, 4.6, 33), "AnvilCover", 1.0)
        for z in (-16, 8):
            g.tube("Clamp bolt", (-7.4, f * 14.2, z), (7.4, f * 14.2, z), 1.5, "Bolt", n=12)
            g.tube("Bolt head", (6.2, f * 14.2, z), (8.6, f * 14.2, z), 2.3, "Bolt", n=16)
        for d in (1, -1):  # webs under the head
            g.box("Neck rib", (d * 15.8, f * 4, 30), (1.4, 1.4, 13), "AnvilCover", 0.4, Matrix.Rotation(d * 0.62, 4, "Y"))


def sensor_can(g):
    """The pale metal can on the front port arm, its cone wrapped round the tube."""
    with k.placed(g, Matrix.Rotation(-pi / 2, 4, "Y")):  # turned parts run along x: up
        turned(g, "Sensor cone", [(-15, 0.5), (-14.6, 2.0), (-13, 3.4), (-8, 6.6), (8, 13.6), (18, 16.2), (23.4, 16.6)], "AnvilPod", 48)
        turned(g, "Cone joint", [(23.0, 16.9), (24.8, 16.9)], "AnvilSeam", 48)
        k.crisp(turned(g, "Sensor can", [(24.6, 16.4), (25.1, 17.2), (76.4, 17.2), (77.4, 16.2), (77.4, 0.4)], "AnvilCan", 64), 30)
        g.torus("Can lip", (77.2, 0, 0), (1, 0, 0), 14.2, 0.30, "AnvilBell", 56, 5)
        g.tube("Can port", (77.0, 0, 0), (77.7, 0, 0), 1.0, "AnvilWell", n=16)
        for i in range(3):
            a = i * tau / 3 + 0.4
            g.tube("Can screw", (29, 16.6 * cos(a), 16.6 * sin(a)), (29, 17.7 * cos(a), 17.7 * sin(a)), 1.3, "Bolt", n=12)


def boom(g, i):
    """One arm along x: its root at the collar, the carbon tube, and the pod with the motor hung under it."""
    A = (1, 0, 0)
    limb(g, "Arm root", [(22, 0, 0, 9, 9), (31, 0, 0, 18, 14.6), (41, 0, 0, 20.4, 16.2), (52, 0, 0, 17.0, 14.9), (62, 0, 0, 13.6, 13.0), (74, 0, 0, 12.6, 12.4)], "AnvilBody", e=0.9, steps=6, n=44)
    g.torus("Root ring", (74, 0, 0), A, 12.0, 0.9, "AnvilFoil", 44, 6)
    g.tube("Root clamp", (74, 0, 0), (82, 0, 0), 11.4, "AnvilGloss", n=44)
    for f in (1, -1):
        g.box("Clamp lug", (76, f * 12.6, 0), (10, 5, 8), "AnvilGloss", 1.4)
        g.tube("Lug bolt", (70, f * 13.4, 0), (83, f * 13.4, 0), 1.5, "Bolt", n=12)
        g.tube("Lug nut", (81, f * 13.4, 0), (83.4, f * 13.4, 0), 2.5, "AnvilBar", n=6)
    g.tube("Arm tube", (80, 0, 0), (226, 0, 0), 9.1, "AnvilTube", n=44)
    g.tube("Tube sleeve", (203, 0, 0), (228, 0, 0), 10.2, "AnvilPodPanel", n=44)
    g.torus("Sleeve edge", (203, 0, 0), A, 9.8, 0.5, "AnvilSeam", 44, 5)
    with k.placed(g, Matrix.Translation((130, 0, 0))):
        aerial(g)
    if i == 0:
        g.tube("Can saddle", (178, 0, 0), (196, 0, 0), 10.8, "AnvilPodPanel", n=44)
        with k.placed(g, Matrix.Translation((187, -5, 0))):
            sensor_can(g)
    if i == 2:  # a cable tie on one rear arm, its tail left long
        g.torus("Cable tie", (195, 0, 0), A, 9.8, 0.7, "AnvilFoil", 40, 5)
        g.box("Tie lock", (195, 10.8, 2), (3.4, 2.6, 3.6), "AnvilFoil", 0.5)
        g.line("Tie tail", k.curve([(195, 11.4, 2), (196, 14, -4), (197, 13, -12), (194, 9, -18), (190, 7, -20)], 6), 0.7, "AnvilFoil", 6)

    # The pod: an oval bullet, a little pointed, with a cover low on its outer side.
    with k.placed(g, Matrix.Translation((REACH, 0, 0))):
        soft = lambda v, e=0.92: (1 if v >= 0 else -1) * abs(v) ** e
        rows = smooth_rows([(-15, 17.2, 18.0), (-13.6, 18.0, 18.8), (0, 17.6, 18.9), (22, 16.8, 18.8), (48, 16.1, 18.2), (70, 15.4, 17.2),
                            (85, 14.2, 15.4), (96, 12.0, 12.4), (104, 9.0, 8.8), (109, 5.7, 5.3), (111.6, 2.7, 2.4), (112.3, 0.3, 0.3)], 4)
        pod = k.crisp(k.recalc(g.loft("Motor pod", [[(a * soft(cos(j * tau / 44)), b * soft(sin(j * tau / 44)), z) for j in range(44)] for z, a, b in rows], "AnvilPod")), 50)
        ahead, behind, flank, _ = views(pod)
        limb(g, "Pod fairing", [(-25, 0, 0, 10.8, 10.8), (-21, 0, 0.6, 12.0, 12.4), (-15, 0, 1.6, 13.6, 14.4), (-8, 0, 2.5, 15.0, 15.4)], "AnvilPod", e=0.8, steps=4, n=40)
        g.tube("Fairing boss", (-19, 0, 10), (-19, 0, 15.6), 4.2, "AnvilPod", 3.6, 24)
        g.tube("Fairing screw", (-19, 0, 15.4), (-19, 0, 16.2), 2.3, "AnvilWell", n=18)
        g.tube("Fairing screw", (-19, 0, 15.8), (-19, 0, 16.5), 1.5, "Bolt", n=6)
        cover = [(-12.5, -12), (-12.5, 29), (9.5, 29), (9.5, -4), (12.8, -4), (12.8, -12)]
        k.tile(g, "Pod cover", ahead, [(-12.5, -12), (-12.5, 29), (9.5, 29), (9.5, -12)], "AnvilPodPanel", 0.35, A, 10, 3)
        line(g, ahead, [[*cover, cover[0]]], "AnvilSeam", 0.7, 0.55)
        for y, z, r in ((-8.4, -6, 1.5), (5.8, -6, 1.5)):
            k.fasteners(g, ahead, [(y, z)], r, "AnvilWell", 0.7, 14, "Pod hole")
        for f in (1, -1):
            side = flank(f)
            line(g, side, [[(0, z) for z in (-12, 0, 20, 40, 60, 78)]], "AnvilPack", 0.4, 0.16)
            k.fasteners(g, side, [(-6 * f, 42), (5 * f, -7)], 1.5, "AnvilWell", 0.2, 14, "Pod hole")
        k.fasteners(g, behind, [(0, 46)], 1.5, "AnvilWell", 0.2, 14, "Pod hole")
        with k.placed(g, Matrix.Translation((0, 0, -14.8)) @ Matrix.Rotation(pi, 4, "X")):
            motor(g, (0, 0, 0), 19, 24.5, "AnvilBell")
            for j in range(18):  # the windings, which show under the pod
                a = j * tau / 18
                turn = Matrix.Rotation(a, 4, "Z")
                g.box("Motor coil", (17.2 * cos(a), 17.2 * sin(a), 5.0), (4.0, 3.9, 5.8), "AnvilCoil", 1.3, turn)


def anvil(g):
    """Anduril's Anvil as flown in its maker's video, with the aerials and the can on its arms."""
    U, D, F, B = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
    body, seam, gloss, well = "AnvilBody", "AnvilSeam", "AnvilGloss", "AnvilWell"
    ring = lambda u, v, r, n=28: [(u + r * cos(i * tau / n), v + r * sin(i * tau / n)) for i in range(n + 1)]
    motors = [(f * sx, atan2(f, sx)) for sx in (1, -1) for f in (1, -1)]  # front port, front starboard, rear port, rear starboard
    with k.placed(g, Matrix.Scale(S, 4)):
        # The battery under the collar: smooth in front, three long grooves down each side, drawn in at its end.
        pack = trunk(g, "Battery", [(-124.5, -25.6, 27.0, 39.4, 7), (-123.6, -27.4, 28.9, 41.2, 8.5), (-121, -28.4, 30.0, 42.2, 9.5), (-69, -30.4, 32.4, 46.0, 11), (-17, -31.5, 34, 49.5, 12)], "AnvilPack", 6)
        half = lambda z: lerp(42.2, 49.5, (z + 121) / 104)
        for f in (1, -1):
            shapes = [[(x - 2.7, -38), (x - 0.5, -102), (x + 0.5, -102), (x + 2.7, -38)] for x in (-16, 1, 18)]
            pack = k.drill(g, pack, shapes, lambda x, z, t, f=f: (x, f * (half(z) - 3.0 if t == 0 else 60), z), 0, 1, well)
        front, back, flank, under = views(pack)
        for f in (1, -1):
            side, N, at = flank(f), (0, f, 0), lambda x, z, f=f: (-f * x, z)
            plate = [at(-18.5, -22), at(-18.5, -35.5), at(21, -35.5), at(21, -22)]
            tile(g, "Battery label", side, plate, "AnvilFoil", N, 0.22)
            line(g, side, [[*plate, plate[0]]], seam, 0.7, 0.36)
            text(g, "BATTERY PACK", 20, side, gloss, N, at(-7, -25.4), 0.45)
            text(g, "RECHARGEABLE", 15, side, gloss, N, at(-9.5, -31.6), 0.45)
            for j in range(14):
                u = 1 + 1.35 * j
                tile(g, "Bar code", side, [at(u, -33.8), at(u + 0.4 + 0.2 * (j % 3), -33.8), at(u + 0.4 + 0.2 * (j % 3), -28.5), at(u, -28.5)], gloss, N, 0.45)
            screws(g, front, [(f * 36, -24)], 1.7)
            screws(g, back, [(f * 34, -24), (f * 32, -100)], 1.7)
            screws(g, under, [(f * 29, x) for x in (-15, 17)], 1.8)
            g.box("Release catch", (1, f * 48.6, -17.5), (17, 4.6, 5.0), gloss, 1.3)
            for j in range(5):
                g.box("Catch grip", (-5 + 3 * j, f * 51.0, -17.5), (1.1, 0.8, 3.8), "AnvilBody")
        line(g, back, [rounded(-30, 30, -106, -36, 0.10)], seam, 0.6, 0.2)
        line(g, front, [[(-31, -108), (31, -108)]], seam, 0.5, 0.2)
        line(g, under, [rounded(-24, 24, -17, 19, 0.16)], seam, 0.7, 0.25)
        tile(g, "Charge socket", under, rounded(-13, 13, -6, 8, 0.3)[:-1], well, D, 0.3)
        for j in range(8):
            g.tube("Charge pin", Vector(under(-9.6 + 6.4 * (j % 4), -2 + 6 * (j // 4), 0.2)), Vector(under(-9.6 + 6.4 * (j % 4), -2 + 6 * (j // 4), 1.1)), 1.5, "AnvilGold", n=16)
        text(g, "CHARGE", 13, under, "AnvilMark", D, (0, 12.5), 0.4)

        # The collar that carries the arms: gloss plates on its flanks, with lettering that reads along the body's side.
        collar = trunk(g, "Arm collar", [(-18.5, -33, 35, 50.5, 13), (-17, -34.5, 36.5, 52, 14), (17, -34.5, 36.5, 52, 14), (18.5, -33, 35, 50.5, 13)], body, 3)
        ahead, behind, flank, _ = views(collar)
        for f in (1, -1):
            side, N, at = flank(f), (0, f, 0), lambda x, z, f=f: (-f * x, z)
            plate = [at(-20, -16), at(-20, 16), at(22, 16), at(22, -16)]
            tile(g, "Collar plate", side, plate, gloss, N, 0.25)
            line(g, side, [[*plate, plate[0]]], seam, 0.8, 0.4)
            text(g, "ANVIL", 24, side, "AnvilMark", N, at(1, 0), 0.5)
            screws(g, lambda u, v, gap, side=side: side(u, v, gap + 0.3), [at(x, z) for x in (-17, 19) for z in (-12, 12)], 1.3)
        line(g, ahead, [[(-16, -14), (-22, 14), (22, 14), (16, -14), (-16, -14)]], seam, 0.6, 0.2)
        line(g, behind, [rounded(-13, 13, -13, 13, 0.2)], seam, 0.6, 0.2)
        screws(g, behind, [(a * 9.5, b * 9.5) for a in (1, -1) for b in (1, -1)], 1.5)

        # The smooth electronics case above it.
        case = trunk(g, "Body", [(18, -32, 33.5, 50, 11), (19.6, -33.5, 35, 51.5, 11), (50, -33.5, 35, 51.8, 11), (86, -33.5, 35, 52, 11)], body, 7)
        ahead, behind, flank, _ = views(case)
        for f in (1, -1):
            side, N, at = flank(f), (0, f, 0), lambda x, z, f=f: (-f * x, z)
            line(g, side, [[at(-20, 28), at(-20, 82)], [at(-20, 28), at(-15, 28), at(-15, 23)]], seam, 1.1, 0.2)
            screws(g, side, [at(-25.5, 78), at(-16, 21.5) if f < 0 else at(24, 24)], 1.5)
            # a paddle aerial on a hinge at the rear edge, pointing back, out and a little up
            root = Vector((-27, f * 50, 58))
            way = Vector((-50, f * 25, 13)).normalized()
            g.box("Paddle foot", (-24, f * 51.6, 58), (17, 3.6, 25), body, 1.6)
            screws(g, lambda a, b, gap, f=f: Vector((-f * a, f * (53.4 + gap), b)), [at(-19, 49), at(-19, 67)], 1.4)
            out = [root + way * d for d in (-3, 6, 14, 26, 48, 62, 66.5, 68)]
            limb(g, "Paddle aerial", [(*p, w, h) for p, w, h in zip(out, (4.6, 4.6, 3.9, 3.6, 3.2, 3.0, 2.6, 1.2), (11.5, 11.2, 10.4, 10.0, 9.2, 8.6, 7.0, 3.6))], body, (0, 0, 1), 0.6, 4, 36)
            g.torus("Paddle joint", root + way * 9, way, 4.0, 0.01, seam, 12, 3)
        side, N = flank(-1), (0, -1, 0)
        for z, w, h, paint in ((0, 8.0, 7.0, "AnvilFoil"), (0.6, 5.2, 4.2, well)):  # the small socket on the starboard side
            g.box("Side socket", (3, -51.6 - z, 34), (h, 1.6, w), paint, 0.5)
        line(g, flank(1), [[(-u, v) for u, v in rounded(-8, 16, 27, 44, 0.16)]], seam, 0.7, 0.2)  # port: a small service hatch
        screws(g, flank(1), [(-u, v) for u in (-5, 13) for v in (30, 41)], 1.2)

        # Its front: two rows of pinholes, a screw, and the coaxial plug with its short lead.
        k.fasteners(g, ahead, [(-16, 42), (19, 42), (-19, 35.5), (3, 35.5)], 1.15, well, 0.2, 12, "Pinhole")
        k.fasteners(g, ahead, [(-33, 42.5), (1.5, 42.5), (35, 42)], 0.9, "AnvilFoil", 0.2, 12, "Pinhole")
        screws(g, ahead, [(-39, 23.5), (39, 76), (-39, 76)], 1.5)
        line(g, ahead, [[(-41, 20.5), (41, 20.5)]], seam, 0.5, 0.2)
        c = Vector(ahead(31, 27, 0))
        for a, b, w, m, n in ((-0.5, 1.4, 4.6, "AnvilGold", 6), (1.4, 4.0, 3.2, "AnvilGold", 28), (3.0, 6.0, 3.9, "AnvilGold", 6)):
            g.tube("Coaxial plug", c + a * Vector(F), c + b * Vector(F), w, m, n=n)
        g.ball("Plug elbow", c + Vector((7.0, 0, 0)), (4.0, 4.0, 4.0), well, 24, 12)
        g.line("Aerial lead", k.curve([c + Vector(p) for p in ((7, 0, 0), (7.8, 0.5, -5), (7, 1.6, -12), (3.0, 2.6, -17), (-4, 3.2, -19.5))], 6), 2.1, well, 12)

        # Behind: a ribbed box, its frame standing round one wide and four square recesses.
        shell = k.prism(g, "Rear module", [(-29, 30), (-23, 24), (23, 24), (29, 30), (29, 82), (23, 88), (-23, 88), (-29, 82)], -30, -56, body, r=2, n=3, trim=2.0)
        pockets = [rounded(-21, 21, 69, 80, 0.16)[:-1]] + [rounded(u, u + 19, z, z + 16.5, 0.14)[:-1] for u in (-21, 2) for z in (31, 50)]
        shell = k.drill(g, shell, pockets, lambda y, z, t: (t, y, z), -60, -53.6, body)
        for f in (1, -1):
            g.box("Module lug", (-36, f * 31, 30), (7, 6, 8), gloss, 1.2)
            g.tube("Lug screw", (-36, f * 33.6, 30), (-36, f * 35, 30), 1.8, "Bolt", n=12)
            wall = k.sheet((0, f * 29, 0), (-f, 0, 0), (0, 0, 1))
            line(g, wall, [[(f * 46, 29), (f * 46, 83)]], seam, 0.6, 0.15)
        g.box("Module bracket", (-38, 0, 90.5), (14, 40, 6), gloss, 1.2)

        # The face that looks where it flies: a dark frame, a screwed cover with a raised square, and the heat sink at its rear edge.
        frame = trunk(g, "Face frame", [(84.5, -33.5, 35.4, 52.4, 9), (85.5, -34, 36, 53, 9), (103.4, -34, 36, 53, 9), (105, -32.6, 34.6, 51.6, 8)], gloss, 3)
        line(g, views(frame)[2](-1), [[(-28, 88.5), (30, 88.5)]], "AnvilCover", 0.5, 0.2)
        trunk(g, "Face cover", [(104.6, -28, 34.2, 51, 7), (106.4, -28, 34.2, 51, 7), (107, -27.4, 33.6, 50.4, 7)], "AnvilCover", 1)
        face = k.sheet((0, 0, 107), (0, -1, 0), (1, 0, 0))  # across from port to starboard, then forward
        line(g, face, [[(-29.5, 29), (-29.5, -23), (-27.5, -25), (27.5, -25), (29.5, -23), (29.5, 29)]], well, 1.2, 0.10)
        trunk(g, "Face square", [(106.4, -23.6, 30, 28.2, 2.5), (107.3, -23.6, 30, 28.2, 2.5), (107.6, -23.2, 29.6, 27.8, 2.5)], "AnvilCover", 1)
        for r, paint, lift in ((3.3, well, 0.12), (2.2, gloss, 0.2), (1.0, well, 0.28)):
            k.fasteners(g, face, [(a * 44.5, x) for a in (1, -1) for x in (-21, 27.5)], r, paint, lift, 20 if r > 1 else 6, "Cover screw")
        bow = lambda y: -54 + 11 * (y / 52) ** 2
        plan = [(-28.5, 52), (-28.5, -52)] + [(bow(y), y) for y in range(-52, 53, 4)]
        k.crisp(k.recalc(g.loft("Heat sink base", [[(x, y, z) for x, y in plan] for z in (94, 103)], "AnvilSink")), 30)
        for j in range(27):
            y = -51 + 102 * j / 26
            if abs(y) < 7:
                continue
            for x0, x1 in ((-28.5, -32.0), (-33.6, -37.0), (-38.6, bow(y) - 2.5)):  # pins in front, longer fins behind
                g.box("Heat sink fin", ((x0 + x1) / 2, y, 103.5 if x1 < -40 else 108), (abs(x1 - x0), 1.7 if x1 < -40 else 2.7, 20 if x1 < -40 else 11), "AnvilSink", 0.35)
        g.box("Heat sink boss", (-41.5, 0, 103.5), (25, 14, 19), "AnvilSink", 1.0)
        g.box("Boss slot", (-44, 0, 112.9), (4.4, 10.5, 0.8), well, 0.3)
        g.box("Boss slot", (-54.4, 0, 105), (0.8, 9, 4.0), well, 0.3)
        g.box("Boss notch", (-30.5, 0, 112.9), (2.2, 8, 0.8), well, 0.3)

        # The stereo camera: a bright bar with round ends on a dark housing ahead of the cover, light slots under it.
        pill = lambda x, half, r: [(x + r * cos(a), c + r * sin(a)) for c, lo in ((half - r, 0), (r - half, pi)) for a in (lo + j * pi / 14 for j in range(15))]
        def bar(name, levels, paint, degrees=30):
            return k.crisp(k.recalc(g.loft(name, [[(x, y, z) for x, y in pill(46, h, r)] for z, h, r in levels], paint)), degrees)
        housing = trunk(g, "Camera housing", [(83, 28, 50, 36, 6), (86, 28, 55, 39.5, 8), (102, 28, 57.5, 41, 9), (103, 28, 56.5, 40, 9)], gloss, 3)
        bar("Camera bar", [(102, 37.0, 10.6), (107.0, 38.0, 11.6), (110.8, 36.0, 9.6), (111.0, 33.6, 7.2), (109.4, 33.4, 7.0)], "AnvilBar")
        bar("Camera window", [(108, 33.2, 6.8), (109.9, 33.2, 6.8)], "AnvilWindow")
        for y, r, glass in ((-26.2, 4.0, "AnvilLens"), (-13.5, 4.0, "AnvilLens"), (4.0, 4.6, "AnvilLens"), (13.0, 2.0, "AnvilLens"), (26.2, 4.0, "AnvilLens")):
            with k.placed(g, Matrix.Translation((46, y, 109.8)) @ Matrix.Rotation(-pi / 2, 4, "Y")):
                turned(g, "Lens rim", [(-0.4, r * 1.14), (0.5, r * 1.10), (0.5, r * 0.90), (0.25, r * 0.86)], "AnvilCover", 36)
                turned(g, "Lens glass", [(0.25, r * 0.88), (0.75, r * 0.60), (1.0, r * 0.05)], glass, 32)
                turned(g, "Lens iris", [(0.80, r * 0.42), (1.15, r * 0.34), (1.18, 0.05)], "AnvilWindow", 24)
        chin = views(housing)[0]
        for y in (-20.5, -9, 9, 20.5):
            slot = rounded(y - 4.6, y + 4.6, 92.5, 97.5, 0.3)
            tile(g, "Light slot", chin, slot[:-1], "Mark", F, 0.2)
            line(g, chin, [slot], well, 0.7, 0.3)
            line(g, chin, [[(y + d, 92.7), (y + d, 97.3)] for d in (-1.5, 1.5)], well, 0.9, 0.35)

        for i, (_, turn) in enumerate(motors):
            with k.placed(g, Matrix.Rotation(turn, 4, "Z")):
                boom(g, i)
        k.quiet(g, 40)
    for spin, turn in motors:  # the blades stopped square to their arms, as in the photographs
        blades(g, Vector((REACH * cos(turn), REACH * sin(turn), DISC)) * S, spin, turn + 0.05 * spin)


EXHIBITS = {"anvil": ("Anvil", anvil)}
