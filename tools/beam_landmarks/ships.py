"""USS Midway, and the ships of the Maritime Museum."""
import math

import numpy as np

from .aircraft import KINDS
from .kit import Model, area, ccw, circle, shrink

DIGITS = {  # strokes on a 3 x 5 grid: (x0, y0, x1, y1)
    "0": [(0, 0, 3, 1), (0, 4, 3, 5), (0, 1, 1, 4), (2, 1, 3, 4)], "1": [(1, 0, 2, 5), (0.3, 3.6, 1, 4.4)],
    "2": [(0, 4, 3, 5), (2, 3, 3, 4), (0, 2, 3, 3), (0, 1, 1, 2), (0, 0, 3, 1)], "3": [(0, 4, 3, 5), (2, 3, 3, 4), (0.6, 2, 3, 3), (2, 1, 3, 2), (0, 0, 3, 1)],
    "4": [(0, 2.2, 1, 5), (0, 1.4, 3, 2.2), (2, 0, 3, 1.4), (2, 2.2, 3, 5)], "7": [(0, 4, 3, 5), (2, 0, 3, 4)],
    "5": [(0, 4, 3, 5), (0, 2, 1, 4), (1, 2, 3, 3), (2, 1, 3, 2), (0, 0, 3, 1)], "6": [(0, 4, 3, 5), (0, 0, 1, 4), (1, 2, 3, 3), (2, 0, 3, 2), (1, 0, 2, 1)],
    "8": [(0, 0, 1, 5), (2, 0, 3, 5), (1, 0, 2, 1), (1, 2, 2, 3), (1, 4, 2, 5)], "9": [(2, 0, 3, 5), (0, 4, 2, 5), (0, 2, 1, 4), (1, 2, 2, 3), (0, 0, 2, 1)],
    "A": [(0, 0, 1, 5), (2, 0, 3, 5), (1, 4, 2, 5), (1, 2, 2, 3)], "B": [(0, 0, 1, 5), (1, 0, 2.6, 1), (1, 2, 2.6, 3), (1, 4, 2.6, 5), (2, 0.6, 3, 2.3), (2, 2.7, 3, 4.4)],
    "C": [(0, 0, 1, 5), (1, 0, 3, 1), (1, 4, 3, 5)], "D": [(0, 0, 1, 5), (1, 0, 2.6, 1), (1, 4, 2.6, 5), (2, 0.6, 3, 4.4)], "E": [(0, 0, 1, 5), (1, 0, 3, 1), (1, 2, 2.6, 3), (1, 4, 3, 5)],
    "F": [(0, 0, 1, 5), (1, 2, 2.6, 3), (1, 4, 3, 5)], "G": [(0, 0, 1, 5), (1, 0, 3, 1), (1, 4, 3, 5), (2, 1, 3, 2.6)], "H": [(0, 0, 1, 5), (2, 0, 3, 5), (1, 2, 2, 3)],
    "I": [(1, 0, 2, 5)], "J": [(2, 0, 3, 5), (0, 0, 2, 1), (0, 1, 1, 2)], "K": [(0, 0, 1, 5), (1, 2, 2, 3), (2, 0, 3, 2.2), (2, 2.8, 3, 5)], "L": [(0, 0, 1, 5), (1, 0, 3, 1)],
    "M": [(0, 0, 0.8, 5), (2.2, 0, 3, 5), (0.8, 3, 1.3, 4.6), (1.3, 2.2, 1.7, 4), (1.7, 3, 2.2, 4.6)], "N": [(0, 0, 0.8, 5), (2.2, 0, 3, 5), (0.8, 2.8, 1.5, 4.4), (1.5, 1.2, 2.2, 3)],
    "O": [(0, 0, 3, 1), (0, 4, 3, 5), (0, 1, 1, 4), (2, 1, 3, 4)], "P": [(0, 0, 1, 5), (1, 4, 3, 5), (2, 3, 3, 4), (1, 2, 3, 3)], "Q": [(0, 0.6, 3, 1.5), (0, 4, 3, 5), (0, 1, 1, 4), (2, 1, 3, 4), (1.6, 0, 3, 0.6)],
    "R": [(0, 0, 1, 5), (1, 4, 3, 5), (2, 3, 3, 4), (1, 2, 2.6, 3), (2, 0, 3, 2)], "S": [(0, 4, 3, 5), (0, 2, 1, 4), (1, 2, 3, 3), (2, 1, 3, 2), (0, 0, 3, 1)], "T": [(0, 4, 3, 5), (1, 0, 2, 4)],
    "U": [(0, 0, 1, 5), (2, 0, 3, 5), (1, 0, 2, 1)], "V": [(0, 1.8, 0.9, 5), (2.1, 1.8, 3, 5), (0.5, 0.8, 1.3, 1.8), (1.7, 0.8, 2.5, 1.8), (1, 0, 2, 0.8)],
    "W": [(0, 0, 0.8, 5), (2.2, 0, 3, 5), (0.8, 0, 1.2, 1.4), (1.2, 0.8, 1.8, 2.8), (1.8, 0, 2.2, 1.4)], "X": [(0, 0, 0.9, 1.8), (2.1, 0, 3, 1.8), (0.9, 1.8, 2.1, 3.2), (0, 3.2, 0.9, 5), (2.1, 3.2, 3, 5)],
    "Y": [(0, 3, 0.9, 5), (2.1, 3, 3, 5), (0.9, 2.2, 2.1, 3.2), (1, 0, 2, 2.2)], "Z": [(0, 4, 3, 5), (0, 0, 3, 1), (1.8, 2.8, 2.8, 4), (1, 1.8, 2, 2.9), (0.2, 1, 1.2, 1.9)], "-": [(0.3, 2, 2.7, 3)], " ": [],
}


def write(s, text, origin, right, up, high, material, thick=0.12):
    """Block letters and numerals standing out of a surface: `right` and `up` are unit vectors in it."""
    origin, right, up = (np.asarray(v, float) for v in (origin, right, up))
    out, k = np.cross(right, up), high / 5
    for i, c in enumerate(text):
        for x0, y0, x1, y1 in DIGITS[c]:
            p = [origin + (right * (x + 4 * i) + up * y) * k + out * thick for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
            s.faces([p], material)


def stripe(s, a, b, wide, z, material, dash=0.0, gap=0.0):
    """A painted line on a deck."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    length = np.linalg.norm(b - a)
    ahead = (b - a) / length
    side = np.array([-ahead[1], ahead[0]]) * wide / 2
    starts = np.arange(0, length, dash + gap) if dash else [0.0]
    for u in starts:
        p, q = a + ahead * u, a + ahead * min(length, u + (dash or length))
        s.faces([[(*(p - side), z), (*(q - side), z), (*(q + side), z), (*(p + side), z)]], material)


def hull(s, sections, material, stem=0.0):
    """A ship's side from outlines at several heights: (z, [(x, half width), ...] from stern to bow)."""
    rings = []
    for z, line in sections:
        line = np.asarray(line, float)
        ring = np.concatenate([line * [1, -1], line[::-1]])
        rings.append(np.column_stack([ring, np.full(len(ring), z)]))
    s.loft(rings, material)
    return rings


def dish(s, x, y, z, wide, high, material="steel", tilt=20.0, turn=0.0):
    """A radar antenna: a curved mesh on a pedestal."""
    with s.at(x, y, z, turn):
        s.tube([(0, 0, 0), (0, 0, 0.9)], 0.22, material, 8)
        u = np.linspace(-0.5, 0.5, 7)
        rows = []
        for v in (0, 0.5, 1.0):
            rows.append(np.column_stack([0.25 * wide * (4 * u * u) * 0.6 + v * high * math.sin(math.radians(tilt)) * 0.4, u * wide, 0.9 + v * high * np.ones(7)]))
        for low, up in zip(rows, rows[1:]):
            s.faces(np.stack([low[:-1], low[1:], up[1:], up[:-1]], 1), material)
            s.faces(np.stack([low[:-1], up[:-1], up[1:], low[1:]], 1), material)


def midway(ground):
    """The aircraft carrier (CV-41) as she lies at Navy Pier: bow to the west, island to the north. Measured on the aerial
    photo; heights from her published 16 m of freeboard to the flight deck and 68 m to the masthead."""
    outline = np.array([(-1393, 534), (-1386, 529), (-1317, 525), (-1290, 497), (-1265, 497), (-1182, 514), (-1163, 504), (-1133, 504), (-1128, 519),
                        (-1086, 528), (-1094, 569), (-1142, 561), (-1146, 566), (-1176, 566), (-1179, 574), (-1208, 574), (-1240, 572),
                        (-1268, 564), (-1273, 575), (-1300, 575), (-1308, 559), (-1386, 555), (-1393, 550)], float)
    m = Model("USS Midway", "boat", [shrink(outline, -9)], wash=[np.minimum(shrink(outline, -5), [9e9, 575.5])])
    D = 16.8  # the flight deck above NAVD 88
    with m.at(-1240, 542):
        deck = [(-146, -13), (-77, -17), (-50, -45), (-25, -45), (58, -28), (77, -38), (82, -38), (82, -21.5), (98, -21.5), (98, -38), (107, -38), (112, -23),
                (148, -16), (154, -14), (146, 27), (98, 19), (94, 24), (64, 24), (61, 32), (52, 32), (52, 16.5), (33, 16.5), (33, 32), (25, 29),
                (13, 28), (-28, 28), (-28, 22), (-33, 33), (-44, 33), (-44, 16.5), (-60, 16.5), (-60, 33), (-62, 31), (-68, 17), (-146, 13)]
        m.prism(deck, D - 1.1, D, "hull", "flightdeck", "dark")
        # The hull: narrow at the water, a flared bow closed up to the flight deck, and blisters amidships.
        fore = lambda tip, half, blunt: [(-60, half), (-90, half * 0.93), (-112, half * 0.72), (-128, half * 0.42 + blunt * 0.35), (tip + 4, half * 0.12 + blunt * 0.8), (tip, blunt)]
        hull(m, [(-1.0, [(140, 11), (128, 15.5), (90, 18), (40, 18.8), *fore(-132, 18.5, 0.3)]),
                 (3.0, [(143, 12), (130, 16), (90, 18.4), (40, 19.0), *fore(-134, 18.7, 0.4)]),
                 (7.0, [(146, 14), (132, 16.6), (90, 18.4), (40, 18.8), *fore(-137, 18.4, 1.2)]),
                 (12.0, [(147, 15), (133, 17), (90, 18.0), (40, 18.4), *fore(-142, 18.0, 5.0)]),
                 (D - 1.1, [(147, 15), (133, 17), (90, 17.8), (40, 18.2), *fore(-145.5, 17.6, 12.4)])], "hull")
        m.poly([(140, -11, -1), (140, 11, -1), (143, 12, 3), (146, 14, 7), (147, 15, D - 1.1), (147, -15, D - 1.1), (146, -14, 7), (143, -12, 3)][::1], "hull")
        with m.detail(1):
            m.faces([[(147.1, -10, 7.4), (147.1, 10, 7.4), (147.1, 10, 12.4), (147.1, -10, 12.4)]], "black")  # the fantail
            for y in (-7, 0, 7):
                m.beam((147.2, y, 7.4), (147.2, y, 12.4), 0.4, 0.4, "hull")
            # Waterline and a boot stripe.
            for side in (-1, 1):
                pts = np.array([(140, 11.2), (128, 15.7), (90, 18.2), (40, 19.0), (-60, 18.7), (-90, 17.4), (-112, 13.5), (-128, 8.0), (-132.2, 0.4)]) * [1, side]
                quads = [[(*p, -0.9), (*q, -0.9), (*q, 0.9), (*p, 0.9)] for p, q in zip(pts, pts[1:])]
                m.faces([q if side < 0 else q[::-1] for q in quads][::1], "black")
                m.faces([q[::-1] if side < 0 else q for q in quads][::1], "black")
        # Deck-edge lifts, all standing at the hangar deck, with the hangar dark behind them.
        for x0, x1, side in ((-60, -44, 1), (33, 52, 1), (82, 98, -1)):
            y0, y1 = (17.5, 33) if side > 0 else (-38, -21.5)
            m.box(x0 + 0.3, x1 - 0.3, y0, y1, 7.2, 8.2, "hull", "flightdeck", "dark")
            y = side * 18.6
            m.faces([[(x0, y, 8.2), (x1, y, 8.2), (x1, y, 15.2), (x0, y, 15.2)][::1 if side < 0 else -1]], "black")
            with m.detail(1):
                for x in (x0 + 0.3, x1 - 0.3):
                    m.beam((x, side * 19, 8), (x, side * 19, D), 0.8, 0.8, "hull")
                    m.beam((x, y0 if side < 0 else y1, 8.0), (x, side * 19, 15.0), 0.35, 0.5, "hull")
                for x in np.arange(x0 + 2, x1, 2.6):
                    stripe(m, (x, y0 + 0.4), (x, y1 - 0.4), 0.15, 8.23, "yellow")
        # Sponsons and the catwalk that runs round the deck, a step below it.
        for x0, x1, y0, y1 in ((-130, -112, 13, 17), (-108, -84, -18.5, -14), (-20, 18, 19, 27.5), (64, 92, 18, 23), (-72, -52, -30, -17), (-46, 50, -33, -18), (108, 126, -22, -16), (110, 132, 16, 21)):
            m.box(x0, x1, y0, y1, 9.4, D - 1.1, "hull", bottom="dark")
            with m.detail(1):
                for x in np.arange(x0 + 2, x1 - 1, 3.4):
                    for y, flip in ((y0 - 0.05, 1), (y1 + 0.05, -1)):
                        m.faces([[(x, y, 11.2), (x + 1.1, y, 11.2), (x + 1.1, y, 13.2), (x, y, 13.2)][::flip]], "black")
        edge = ccw(deck)
        walk = shrink(edge, -1.3)
        with m.detail(1):
            q = np.roll(edge, -1, 0)
            r = np.roll(walk, -1, 0)
            z = D - 1.25
            long = np.linalg.norm(q - edge, axis=1) > 6
            m.faces([[(*a, z), (*d, z), (*c, z), (*b, z)] for a, b, c, d, l in zip(edge, q, r, walk, long) if l], "steel")
            m.faces([[(*a, z - 0.1), (*b, z - 0.1), (*c, z - 0.1), (*d, z - 0.1)] for a, b, c, d, l in zip(edge, q, r, walk, long) if l], "dark")
            for a, b, l in zip(walk, r, long):
                if l:
                    m.rail([(*a, z), (*b, z)], 1.1, "hull", 2.5, 3)
        # Bridle catchers over the bow.
        for y in (-6.7, 8.2):
            m.beam((-146, y, D - 0.7), (-153, y, D - 1.6), 2.4, 1.0, "hull")
        paint = D + 0.03
        with m.detail(1):
            # The angled landing deck, 13 degrees off the ship.
            a, b = np.array([147.0, 7.5]), np.array([-58.0, -36.0])
            ahead = (b - a) / np.linalg.norm(b - a)
            side = np.array([-ahead[1], ahead[0]])
            for off, wide, colour in ((-12.2, 0.9, "white"), (12.2, 0.9, "white"), (-10.2, 0.35, "white"), (10.2, 0.35, "white")):
                stripe(m, a + side * off, b + side * off, wide, paint, colour)
            stripe(m, a, b, 0.9, paint, "yellow", 10, 8)
            stripe(m, a + side * 0.9 + ahead * 10, b + side * 0.9, 0.35, paint, "white", 10, 8)
            for off in np.linspace(-11, 11, 12):  # the round-down
                stripe(m, a + side * off - ahead * 1, a + side * off + ahead * 7, 1.1, paint, "white")
            for u in (52, 64, 76):  # arresting wires
                p = a + ahead * u
                m.tube([(*(p - side * 13), D + 0.1), (*(p + side * 13), D + 0.1)], 0.05, "black", 4)
            # Two bow catapults.
            for y0, y1 in ((-6.7, -7.6), (8.2, 7.4)):
                stripe(m, (-70, y1), (-145, y0), 1.3, paint, "dark")
                stripe(m, (-70, y1), (-145, y0), 0.2, paint + 0.02, "black")
                stripe(m, (-72, y1 - 1.6), (-145, y0 - 1.6), 0.15, paint, "white")
                stripe(m, (-72, y1 + 1.6), (-145, y0 + 1.6), 0.15, paint, "white")
                for k in range(6):  # the blast deflector, folded flat
                    m.faces([[(-67.5, y1 - 4.4 + 1.5 * k, paint), (-63.5, y1 - 4.4 + 1.5 * k, paint), (-63.5, y1 - 3.1 + 1.5 * k, paint), (-67.5, y1 - 3.1 + 1.5 * k, paint)]], "steel")
            # Lift outlines and the foul line.
            for ring in ([(-44, 16.5), (-60, 16.5)], [(33, 16.5), (52, 16.5)], [(82, -21.5), (98, -21.5)]):
                stripe(m, ring[0], ring[1], 0.5, paint, "yellow", 1.5, 1.0)
            stripe(m, (-70, 12.6), (110, 15.6), 0.25, paint, "red", 3, 2)
        for ring in (deck,):
            m.solid(ring, 9.0, D)
        m.solid([(-136, -8), (-90, -18), (140, -18), (147, -14), (147, 14), (140, 18), (-90, 18), (-136, 8)], -1, D - 0.5)
        island(m, D)
        crowd(m, D)
    return m


def island(m, D):
    """The island as rebuilt in 1970: bridges forward, the funnel aft of them, the 41, and the radar mast."""
    with m.at(0, 0, D):
        def band(x0, x1, y0, y1, z, high=1.05, pane="canopy"):
            """A row of bridge windows standing just proud of the plating."""
            with m.detail(1):
                m.box(x0 - 0.04, x1 + 0.04, y0 - 0.04, y1 + 0.04, z, z + high, pane)
                for x in np.arange(x0, x1 + 0.1, 1.25):
                    for y in (y0 - 0.06, y1 + 0.06):
                        m.beam((x, y, z), (x, y, z + high), 0.14, 0.14, "gull")
                for y in np.arange(y0, y1 + 0.1, 1.25):
                    for x in (x0 - 0.06, x1 + 0.06):
                        m.beam((x, y, z), (x, y, z + high), 0.14, 0.14, "gull")
        m.box(-24, 17, 17.0, 26.6, 0, 3.0, "gull")
        m.box(-22.5, 15, 17.4, 26.8, 3.0, 8.6, "gull")
        m.box(-23.4, -5, 16.6, 27.4, 8.6, 9.0, "steel")
        m.box(-22.4, -6, 17.6, 26.4, 9.0, 11.8, "gull")   # flag bridge
        band(-22.4, -14, 17.6, 26.4, 10.1)
        m.box(-23.8, -4.6, 16.2, 27.8, 11.8, 12.2, "steel")
        m.box(-22.8, -8, 17.2, 26.8, 12.2, 15.2, "gull")  # pilot house
        band(-22.8, -13, 17.2, 26.8, 13.4, 1.2)
        m.box(-23.4, -7.4, 16.6, 27.4, 15.2, 15.5, "steel")
        m.box(-8.5, -2.5, 13.6, 18, 15.2, 18.4, "gull")   # primary flight control, out over the deck
        band(-8.5, -2.5, 13.6, 18, 16.5, 1.5)
        m.box(-9.1, -1.9, 13.0, 18.6, 18.4, 18.7, "steel")
        for x in (-8, -3):
            m.beam((x, 14, 15.2), (x, 17.4, 11.6), 0.25, 0.25, "gull")
        m.box(-17, -8, 18.6, 25.4, 15.5, 18.6, "gull")
        m.box(-17.6, -7.4, 18, 26, 18.6, 18.9, "steel")
        for z in (9.0, 12.2, 15.5, 18.9):
            x0, x1, y0, y1 = (-17.6, -7.4, 18, 26) if z > 18 else (-23.6, -5, 16.4, 27.6)
            m.rail([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), (x0, y0, z)], 1.05, "gull", 2.0, 3)
        # The funnel, with a raked black cap.
        rings = [np.column_stack([circle(1, 20, ry=1) * [6.6 - 0.05 * z, 4.3 - 0.02 * z] + [5.4 + 0.10 * z, 22.2], np.full(20, z)]) for z in (8.6, 14.0, 19.5)]
        m.loft(rings, "gull", smooth=True)
        cap = [rings[-1], rings[-1] + [0.4, 0, 2.6]]
        m.loft(cap, "black", smooth=True)
        m.poly(cap[-1] - [0, 0, 0.4], "black")
        with m.detail(1):
            for k in range(3):
                m.tube([(3.6 + 2.4 * k, 22.2, 20), (3.9 + 2.4 * k, 22.2, 23.2)], 0.7, "black", 10)
        # 41, lit at night, on both sides of the funnel housing.
        m.box(-3.5, 13.5, 18.2, 26.0, 8.6, 14.8, "gull")
        for x, y, way in ((1.2, 18.2, 1), (10.4, 26.0, -1)):
            write(m, "41", (x - 0.25 * way, y, 9.0), (way, 0, 0), (0, 0, 1), 5.5, "black", 0.08)
            write(m, "41", (x, y, 9.2), (way, 0, 0), (0, 0, 1), 5.0, "bulbs", 0.14)
        with m.detail(1):
            for x in np.arange(-20, 14, 4.2):  # doors, vents and portholes on the deck side
                m.box(x, x + 0.95, 16.9, 17.05, 0.25, 2.3, "steel")
                m.box(x + 1.8, x + 3.0, 17.3, 17.45, 5.2, 6.2, "black")
            for x0, z in ((-12, 3.0), (-2, 3.0)):  # ladders
                for k in range(9):
                    m.box(x0 + 0.33 * k, x0 + 0.33 * k + 0.3, 16.2, 17.0, 0.34 * k, 0.34 * k + 0.06, "steel")
        # The mast: a tapering lattice, with platforms, yards and radars.
        base, top, legs = 18.9, 44.0, []
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            foot, head = np.array([-12.5 + 2.4 * sx, 22 + 2.4 * sy, base]), np.array([-12.5 + 0.55 * sx, 22 + 0.55 * sy, top])
            legs.append((foot, head))
            m.beam(foot, head, 0.34, 0.34, "gull")
        with m.detail(1):
            for k in range(9):
                lo, hi = k / 9, (k + 1) / 9
                for (a, b), (c, d) in zip(legs, legs[1:] + legs[:1]):
                    p, q, r = a + (b - a) * lo, c + (d - c) * hi, c + (d - c) * lo
                    m.beam(p, q, 0.12, 0.12, "gull")
                    m.beam(p, r, 0.12, 0.12, "gull")
        for z, half in ((26.0, 3.2), (33.5, 2.8), (40.0, 2.2), (44.0, 1.6)):
            m.box(-12.5 - half, -12.5 + half, 22 - half, 22 + half, z, z + 0.25, "steel")
            m.rail([(-12.5 - half, 22 - half, z + 0.25), (-12.5 + half, 22 - half, z + 0.25), (-12.5 + half, 22 + half, z + 0.25), (-12.5 - half, 22 + half, z + 0.25), (-12.5 - half, 22 - half, z + 0.25)], 1.0, "gull", 1.6, 2)
        m.tube([(-12.5, 22, 44), (-12.5, 22, 51.2)], [0.3, 0.12], "gull", 8)
        m.lathe([(0.1, 48.8), (0.75, 49.0), (0.75, 50.2), (0.1, 50.4)], "gull", 12, -12.5, 22)  # TACAN
        with m.detail(1):
            for z, half in ((37.0, 7.0), (42.0, 5.0)):
                m.beam((-12.5, 22 - half, z), (-12.5, 22 + half, z), 0.22, 0.22, "gull")
                for y in np.linspace(-half, half, 5):
                    m.tube([(-12.5, 22 + y, z), (-12.5, 22 + y, z + 2.0)], 0.05, "gull", 4)
        dish(m, -15.2, 22, 33.75, 7.4, 3.0, "steel", 25, 160)   # air search
        dish(m, -9.8, 22, 26.25, 5.0, 2.2, "steel", 25, 30)
        with m.at(-3.0, 22, 15.0):                               # the square height finder on its own tower
            m.box(-1.6, 1.6, -1.6, 1.6, 0, 6.5, "gull")
            with m.at(0, 0, 6.5, 200):
                m.poly([(0.4, -2.6, 0.6), (0.4, 2.6, 0.6), (-1.0, 2.6, 5.6), (-1.0, -2.6, 5.6)], "steel")
                m.poly([(0.2, 2.6, 0.6), (0.2, -2.6, 0.6), (-1.2, -2.6, 5.6), (-1.2, 2.6, 5.6)], "dark")
        m.lathe([(0.1, 3.0), (1.6, 3.2), (1.9, 4.6), (1.5, 6.0), (0.1, 6.7)], "white", 16, 14.6, 21.8)  # landing-radar domes
        m.lathe([(0.1, 15.5), (0.9, 15.6), (1.1, 16.4), (0.8, 17.2), (0.1, 17.5)], "white", 14, -20.5, 25.2)
        m.lathe([(0.1, 15.5), (0.9, 15.6), (1.1, 16.4), (0.8, 17.2), (0.1, 17.5)], "white", 14, -20.5, 18.6)
        for x, y in ((-19, 27.2), (9, 27.0), (12, 17.6)):
            m.tube([(x, y, 8), (x, y, 19)], 0.06, "gull", 4)
        # The flag, and lights at the masthead.
        m.lathe([(0.2, 51.2), (0.3, 51.4), (0.2, 51.7)], "redlamp", 8, -12.5, 22)
        m.solid([(-24, 17), (17, 17), (17, 27), (-24, 27)], 0, 15.4)
        m.solid(circle(5.5, 10, 6, 22), 0, 22)
        m.solid([(-15.5, 19), (-9.5, 19), (-9.5, 25), (-15.5, 25)], 15, 51)


def crowd(m, D):
    """The aircraft, where they stood when the aerial photo was taken, and the deck's yellow gear."""
    stand = [("hornet", -54, 11, 205), ("tomcat", -58, -13, 160), ("hawkeye", -32, 5, 95), ("corsair", 31, 4, 90), ("phantom", 62, -7, 175),
             ("skyhawk", 73, -8, 170), ("intruder", 74, 19, 250), ("viking", 82, 15, 215), ("phantom", 100, 17, 230), ("corsair", 110, 13.5, 235), ("hawkeye", 131, 9.5, 200),
             ("seaking", -22, -37, 10), ("huey", -7, -36, 15), ("seaking", 20, -30, 20), ("seaking", 38, -26, 100), ("skyhawk", 98, -10, 30),
             ("corsair", 109, -13, 60), ("intruder", 118, -11, 70), ("skyhawk", 128, -12, 75), ("hornet", 138, -9, 100), ("viking", 64, -20, 80)]
    for kind, x, y, turn in stand:
        m.place(m.part(kind, KINDS[kind]), x, y, D, turn)

    def tractor(s):
        s.box(-1.6, 1.6, -0.8, 0.8, 0.35, 1.1, "yellow")
        s.box(-1.4, -0.4, -0.7, 0.7, 1.1, 1.7, "yellow")
        for x in (-1.0, 1.0):
            s.tube([(x, -0.95, 0.4), (x, 0.95, 0.4)], 0.4, "black", 10, True)

    def awning(s):
        for x in (-1.6, 1.6):
            for y in (-1.6, 1.6):
                s.beam((x, y, 0), (x, y, 2.3), 0.07, 0.07, "silver")
        s.faces([[(-2, -2, 2.3), (2, -2, 2.3), (0, 0, 3.2), (0, 0, 3.2)], [(2, -2, 2.3), (2, 2, 2.3), (0, 0, 3.2), (0, 0, 3.2)],
                 [(2, 2, 2.3), (-2, 2, 2.3), (0, 0, 3.2), (0, 0, 3.2)], [(-2, 2, 2.3), (-2, -2, 2.3), (0, 0, 3.2), (0, 0, 3.2)]], "sail")
    with m.detail(1):
        for x, y, t in ((-38, 14, 20), (22, 12, 100), (46, 10, 200), (-20, 13, 0), (88, 6, 40)):
            m.place(m.part("tractor", tractor), x, y, D, t)
        for x, y in ((-80, 10), (-80, 5), (-80, -9), (-28, 14), (28, 14.5), (58, 20)):
            m.place(m.part("awning", awning), x, y, D)
    # Tilly, the crash crane.
    with m.at(-30, 20, D, 200):
        m.box(-4, 4, -1.6, 1.6, 0.7, 2.0, "yellow")
        m.box(-3.6, -1.2, -1.3, 1.3, 2.0, 3.4, "yellow")
        for x in (-3, 0, 3):
            m.tube([(x, -1.9, 0.7), (x, 1.9, 0.7)], 0.7, "black", 12, True)
        for y in (-0.6, 0.6):
            m.beam((-2.5, y, 2.4), (8.5, y * 0.3, 8.2), 0.3, 0.4, "yellow")
        m.tube([(8.5, 0, 8.2), (8.5, 0, 3.0)], 0.05, "black", 4)


def hull_lines(length, beam, high, sheer=1.2, full=0.55, stern=0.62):
    """Outlines of a wooden or iron sailing hull at several heights, bow to -x: [(z, [(x, half width), ...] stern to bow)]."""
    out = []
    for f, wide, rake in ((0.0, 0.80, 0.93), (0.35, 0.97, 0.965), (0.7, 1.0, 0.985), (1.0, 0.97, 1.0)):
        half = beam / 2 * wide
        x = np.linspace(0, 1, 13)
        shape = np.where(x < 0.25, stern + (1 - stern) * np.sin(np.clip(x / 0.25, 0, 1) * np.pi / 2), 1.0) * np.where(x > full, np.sqrt(np.clip(1 - ((x - full) / (1 - full)) ** 2, 0, 1)), 1.0)
        line = [(length * (0.5 - (rake * t + (1 - rake) * 0.5)), max(0.12, half * s)) for t, s in zip(x, shape)]
        out.append((f * high, line))
    return out


def sailing_ship(m, length, beam, high, colours, masts, bowsprit, furled="sail", guns=0):
    """A square-rigged ship round the origin, bow to -x. `masts`: (x, height, yards as (height, length))."""
    side, band, boot = colours
    lines = hull_lines(length, beam, high)
    sheer = lambda x: 0.9 * (2 * x / length) ** 2 * (1.6 if x < 0 else 1.0)
    rings = []
    for z, line in [(-1.0, lines[0][1])] + lines:
        line = np.asarray(line)
        ring = np.concatenate([line * [1, -1], line[::-1]])
        lift = np.array([sheer(x) for x in ring[:, 0]]) * max(z, 0) / high
        rings.append(np.column_stack([ring, z + lift]))
    m.loft(rings[:3], boot, smooth=True)
    m.loft(rings[2:4], band, smooth=True)
    m.loft(rings[3:], side, smooth=True)
    top = rings[-1]
    n = len(top) // 2
    deck = [np.stack([top[k] - [0, 0, 0.9], top[k + 1] - [0, 0, 0.9], top[2 * n - 2 - k] - [0, 0, 0.9], top[2 * n - 1 - k] - [0, 0, 0.9]]) for k in range(n - 1)]
    m.faces(deck, "teak")
    with m.detail(1):
        for a, b in zip(top, np.roll(top, -1, 0)):
            m.beam(a, b, 0.25, 0.18, "wood")
        for k in range(guns):
            x = length * (0.32 - 0.64 * k / max(1, guns - 1))
            y = beam / 2 * 0.99
            for f in (-1, 1):
                m.box(x - 0.45, x + 0.45, f * y - 0.12, f * y + 0.12, high * 0.62, high * 0.62 + 0.85, "black")
        for x, wide, long, up in ((0.30 * length, 0.55, 7.0, 2.1), (-0.05 * length, 0.4, 6.0, 1.9), (-0.30 * length, 0.42, 5.0, 1.9)):
            z = high - 0.9 + sheer(x)
            m.box(x - long / 2, x + long / 2, -beam * wide / 2, beam * wide / 2, z, z + up, "white", "teak")
        for x in (0.1 * length, 0.18 * length, -0.18 * length):
            for f in (-1, 1):
                m.tube([(x - 2.6, f * beam * 0.36, high + 1.0), (x, f * beam * 0.36, high + 0.8), (x + 2.6, f * beam * 0.36, high + 1.0)], [0.15, 0.75, 0.15], "white", 8)
    heads = []
    for x, tall, yards in masts:
        z = high - 1 + sheer(x)
        m.tube([(x, 0, z), (x + 0.02 * tall, 0, z + 0.55 * tall), (x + 0.035 * tall, 0, z + tall)], [0.42, 0.3, 0.1], "mast", 8)
        heads.append((x, z, tall))
        for up, long in yards:
            px = x + 0.036 * up - 0.45
            m.tube([(px, -long / 2, z + up), (px, 0, z + up), (px, long / 2, z + up)], [0.09, 0.2, 0.09], "mast", 6)
            if furled:  # the sail, rolled along its yard
                m.tube([(px, -long * 0.46, z + up + 0.28), (px, 0, z + up + 0.38), (px, long * 0.46, z + up + 0.28)], [0.12, 0.34, 0.12], furled, 6)
        with m.detail(1):
            m.box(x + 0.4, x + 2.0, -1.2, 1.2, z + 0.42 * tall, z + 0.42 * tall + 0.15, "wood")
            for f in (-1, 1):
                for k in range(6):  # shrouds, with ratlines across them
                    m.beam((x + 0.5 + 0.8 * k, f * beam * 0.49, high + 0.2), (x + 0.02 * tall, f * 0.3, z + 0.43 * tall), 0.05, 0.05, "black")
                for h in np.arange(0.12, 0.92, 0.09):
                    a, b = (np.array([x + 0.5 + 0.8 * k, f * beam * 0.49, high + 0.2]) * (1 - h) + np.array([x + 0.02 * tall, f * 0.3, z + 0.43 * tall]) * h for k in (0, 5))
                    m.beam(a, b, 0.03, 0.03, "black")
                m.beam((x + 5, f * beam * 0.48, high), (x + 0.034 * tall, 0, z + 0.93 * tall), 0.04, 0.04, "black")
    tip = np.array([-length / 2 - bowsprit, 0, high + 0.38 * bowsprit])
    m.tube([(-length / 2 + 3, 0, high + 0.4), tuple(tip)], [0.35, 0.12], "mast", 8)
    with m.detail(1):
        x, z, tall = heads[-1] if heads[-1][0] < heads[0][0] else heads[0]
        for h, s in ((0.95, 1.0), (0.8, 0.75), (0.6, 0.5)):
            m.beam((x + 0.03 * tall, 0, z + h * tall), np.array([-length / 2, 0, high + 0.4]) * (1 - s) + tip * s, 0.05, 0.05, "black")
        order = sorted(heads)
        for (x0, z0, t0), (x1, z1, t1) in zip(order, order[1:]):
            m.beam((x0 + 0.03 * t0, 0, z0 + 0.92 * t0), (x1 + 0.02 * t1, 0, z1 + 0.6 * t1), 0.04, 0.04, "black")
    ring = np.concatenate([np.asarray(lines[-1][1]) * [1, -1], np.asarray(lines[-1][1])[::-1]])
    m.solid(ring, -1, high)
    for x, tall, yards in masts:
        m.solid([(x - 1, -1), (x + 1.8, -1), (x + 1.8, 1), (x - 1, 1)], high, high + tall)


def maritime():
    """The Maritime Museum on the Embarcadero: Star of India (1863), HMS Surprise, the ferry Berkeley (1898), the submarine
    Dolphin and the schooner Californian, where the aerial photo shows them."""
    grow = lambda x0, x1, y0, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    m = Model("Star of India", "boat", [grow(-1090, -1078.5, 1226, 1295)], wash=[grow(-1097, -1077.5, 1210, 1296)])
    with m.at(-1084.4, 1260.5, 0.6, 90):  # her bow points south
        yards = lambda top: [(0.40 * top, 21.5), (0.55 * top, 19), (0.66 * top, 16), (0.78 * top, 13)]
        sailing_ship(m, 65, 10.7, 6.2, ("black", "white", "red"), [(-17.5, 38, yards(38)), (2.5, 40, yards(40)), (21.5, 33, [])], 15)
        m.beam((21.5, 0, 9), (33, 0, 11.5), 0.3, 0.3, "mast")  # the spanker's boom and gaff
        m.beam((21.8, 0, 19), (30, 0, 24), 0.25, 0.25, "mast")
        m.tube([(22.2, 0, 11), (32, 0, 12.6)], [0.3, 0.45], "sail", 6)
    yield m
    m = Model("HMS Surprise", "boat", [grow(-1127, -1082, 1307, 1318)], wash=[grow(-1129, -1081, 1303, 1317.8)])
    with m.at(-1103.5, 1312.2, 0.6):
        yards = lambda top: [(0.36 * top, 19), (0.56 * top, 15), (0.74 * top, 11)]
        sailing_ship(m, 41, 9.6, 6.6, ("black", "ochre", "copper"), [(-11, 34, yards(34)), (3, 37, yards(37)), (14, 27, [(0.4 * 27, 11), (0.6 * 27, 8)])], 12, guns=9)
        with m.detail(1):
            for y in np.linspace(-2.7, 2.7, 6):  # the stern windows
                m.box(20.3, 20.9, y - 0.35, y + 0.35, 5.0, 6.3, "pane")
            for f in (-1, 1):
                m.lathe([(0.1, 6.9), (0.3, 7.1), (0.3, 7.7), (0.1, 8.0)], "lamp", 8, 20.6, 2.6 * f)
    yield m
    m = Model("Berkeley", "boat", [grow(-1168, -1081, 1325, 1345.5)], wash=[grow(-1168.5, -1081, 1324.5, 1345.5)])
    with m.at(-1124.5, 1335):
        x = np.linspace(-1, 1, 25)
        outline = lambda half, wide, p: np.concatenate([np.column_stack([half * x, -wide * (1 - np.abs(x) ** p) ** (1 / 1.7)]), np.column_stack([half * x[::-1], wide * (1 - np.abs(x[::-1]) ** p) ** (1 / 1.7)])[1:-1]])
        m.loft([np.column_stack([outline(h, w, 2.4), np.full(48, z)]) for h, w, z in ((38, 6.5, -1), (40, 8.0, 1.6), (42.3, 9.8, 2.6))], "black", smooth=True)
        m.prism(outline(42.5, 10.0, 2.6), 2.6, 3.2, "white", "teak")
        m.prism(outline(34, 8.6, 5), 3.2, 7.0, "ferry", foot=3.2)
        m.prism(outline(37.5, 9.7, 3.4), 7.0, 7.4, "white", "teak")
        m.prism(outline(30.5, 7.6, 6), 7.4, 11.2, "ferry", foot=7.4)
        m.prism(outline(32.5, 9.0, 4.5), 11.2, 11.6, "white", "cream")
        m.box(-21, 21, -3.4, 3.4, 11.6, 13.4, "ferry", "cream")
        for f in (-1, 1):  # a wheelhouse at each end
            m.prism(circle(2.6, 10, 26 * f, 0), 11.6, 15.0, "ferry", "white")
            m.lathe([(3.0, 15.0), (1.8, 15.7), (0.1, 16.1)], "white", 10, 26 * f, 0)
        m.tube([(1.5, 0, 13), (1.5, 0, 24)], [1.35, 1.2], "black", 16)
        m.tube([(1.5, 0, 21.4), (1.5, 0, 22.4)], 1.34, "red", 16)
        with m.detail(1):
            for f in (-1, 1):
                m.rail([(-36, 9.0 * f, 7.4), (0, 9.7 * f, 7.4), (36, 9.0 * f, 7.4)], 1.0, "white", 2, 2)
                for px in np.linspace(-24, 24, 5):
                    m.tube([(px - 2.8, 6.6 * f, 13.0), (px, 6.6 * f, 12.7), (px + 2.8, 6.6 * f, 13.0)], [0.15, 0.8, 0.15], "white", 8)
            for px in (-34, 34):
                m.tube([(px, 0, 7), (px, 0, 20)], 0.12, "wood", 6)
        m.solid(outline(42, 9.8, 2.6), -1, 13)
        m.solid(circle(1.6, 8, 1.5, 0), 13, 24)
    yield m
    m = Model("USS Dolphin", "boat", [grow(-1126, -1079, 1344.8, 1353)], wash=[grow(-1128, -1079.5, 1345.8, 1353.5)])
    with m.at(-1102.5, 1349.3, 0.6, -3):
        m.tube([(-23, 0, 0.1), (-21.5, 0, 0.2), (-17, 0, 0.3), (14, 0, 0.3), (19, 0, 0.1), (23, 0, -0.1)], [0.2, 1.5, 2.6, 2.7, 1.8, 0.3], "black", 16)
        m.box(-17, 13, -0.9, 0.9, 2.6, 3.2, "black", "dark")
        m.prism([(-7.5, 0), (-6, -0.9), (-0.5, -0.9), (2, 0), (-0.5, 0.9), (-6, 0.9)], 3, 7.2, "black", "dark")
        for x, h in ((-4.5, 9.6), (-3.3, 10.4), (-2.0, 8.8)):
            m.tube([(x, 0, 7), (x, 0, h)], 0.12, "steel", 6)
        m.solid(circle(23, 14, ry=2.7), -1, 3)
    yield m
    m = Model("Californian", "boat", [grow(-1166, -1126, 1343.5, 1352)], wash=[grow(-1166, -1126.5, 1346, 1352)])
    with m.at(-1147, 1347.5, 0.5, 187):
        sailing_ship(m, 29, 7.0, 3.6, ("black", "ochre", "copper"), [(-6.5, 27, [(15, 11), (20, 8)]), (4.5, 28, [])], 9)
        m.beam((4.7, 0, 5.2), (16.5, 0, 6.0), 0.25, 0.25, "mast")
        m.tube([(5.2, 0, 5.8), (15.8, 0, 6.6)], [0.4, 0.25], "sail", 6)
    yield m


def liner(city):
    """The cruise ship at the B Street terminal in the aerial photo: 285 m, bow to the east."""
    grow = lambda a: [(-1383, 1006.5 - a), (-1140, 1006.5 - a), (-1092, 1023), (-1140, 1041 + a), (-1383, 1041 + a)]
    m = Model("Cruise ship", "boat", [grow(0)], near=3000, wash=[grow(1.5)])
    with m.at(-1240, 1024):
        def plan(aft, fore, half, blunt):
            t = np.linspace(0, 1, 11)
            nose = [(fore - blunt * (1 - s), half * math.sqrt(max(0, 1 - s ** 2.2))) for s in t]
            line = [(aft, half * 0.93), (aft + 8, half), *[(x, y) for x, y in nose]]
            return np.array([(x, -y) for x, y in line] + [(x, y) for x, y in line[::-1][1:]])
        m.loft([np.column_stack([plan(a, f, w, b), np.full(25, z)]) for z, a, f, w, b in ((-1, -132, 124, 14.6, 40), (3, -136, 128, 15.6, 46), (8, -140, 136, 16.0, 54), (13.5, -142, 144, 16.1, 58))], "navyblue", smooth=True)
        m.loft([np.column_stack([plan(a, f, w, b), np.full(25, z)]) for z, a, f, w, b in ((13.5, -142, 144, 16.1, 58), (17.5, -142.5, 146.5, 16.1, 60))], "white", smooth=True)
        m.flat(plan(-142.5, 146.5, 16.1, 60), 17.5, "teak")
        # Cabin decks: a strip of balconies each, stepped back at both ends.
        for k in range(8):
            z = 17.5 + 2.9 * k
            aft, fore = -139 + 1.5 * k + (6 if k > 5 else 0), 96 - 2.4 * k
            ring = [(aft, -14.2), (fore, -14.2), (fore + 7, -8), (fore + 9.5, 0), (fore + 7, 8), (fore, 14.2), (aft, 14.2)]
            m.prism(ring, z, z + 2.9, "cabins", "teak", foot=z)
            with m.detail(1):
                for f in (-1, 1):
                    m.box(aft + 4, fore - 2, min(f * 14.2, f * 16.0), max(f * 14.2, f * 16.0), z, z + 0.14, "white")
                    y = f * 15.95
                    m.faces([[(aft + 4, y, z + 0.14), (fore - 2, y, z + 0.14), (fore - 2, y, z + 1.15), (aft + 4, y, z + 1.15)][::1 if f < 0 else -1]], "railglass")
                    for x in np.arange(aft + 4, fore - 1, 3.2):
                        m.box(x, x + 0.1, min(f * 14.2, f * 15.95), max(f * 14.2, f * 15.95), z, z + 2.9, "white")
        z = 17.5 + 2.9 * 8
        m.box(-118, 74, -13.6, 13.6, z, z + 0.3, "white", "teak")
        m.box(70, 90, -17.6, 17.6, z - 2.7, z, "white")  # the bridge, with wings over the side
        with m.detail(1):
            m.box(89.2, 90.15, -17.4, 17.4, z - 1.9, z - 0.7, "canopy")
        m.box(-10, 34, -9.5, 9.5, z + 0.3, z + 4.4, "ferry", "photo")
        m.prism([(-2, -8), (32, -8), (32, 8), (-2, 8)], z + 4.4, z + 6.2, "railglass", "solar")  # the pool's sliding roof
        m.box(38, 66, -8, 8, z + 0.3, z + 3.6, "ferry", "white")
        m.lathe([(2.6, z + 3.6), (3.1, z + 5.2), (2.4, z + 7.4), (0.1, z + 8.4)], "white", 16, 44, 0)
        m.lathe([(2.6, z + 3.6), (3.1, z + 5.2), (2.4, z + 7.4), (0.1, z + 8.4)], "white", 16, 58, 0)
        m.beam((51, 0, z + 3.6), (49, 0, z + 14), 0.9, 0.9, "white")
        for w, up in ((9, 7.6), (6, 10.4)):
            m.beam((50, -w / 2, z + up), (50, w / 2, z + up), 0.3, 0.3, "white")
        # The funnel, and the sports deck forward of the stern pool.
        m.loft([np.column_stack([circle(1, 20) * [8.5 - 1.5 * h, 4.6 - 0.8 * h] + [-58 - 5 * h, 0], np.full(20, z + 0.3 + 13 * h)]) for h in (0, 0.5, 1)], "navyblue", smooth=True)
        with m.detail(1):
            for x, y in ((-61, -1.5), (-61, 1.5), (-65, -1.5), (-65, 1.5)):
                m.tube([(x, y, z + 12), (x - 1.6, y, z + 15.6)], 0.75, "black", 10)
        m.box(-100, -76, -7, 7, z + 0.3, z + 0.5, "red", "court")
        m.box(-125, -112, -4.2, 4.2, z - 8.4, z - 8.1, "white", "pool")
        with m.detail(1):
            for f in (-1, 1):
                for x in np.linspace(-92, 58, 11):  # lifeboats in their davits
                    m.tube([(x - 5, 16.6 * f, 15.2), (x - 3.5, 16.6 * f, 14.6), (x + 3.5, 16.6 * f, 14.6), (x + 5, 16.6 * f, 15.2)], [0.3, 1.5, 1.5, 0.3], "orange", 8)
        m.solid(plan(-142, 144, 16.1, 58), -1, 17.5)
        m.solid([(-138, -16), (80, -16), (90, 0), (80, 16), (-138, 16)], 17.5, z + 4)
        m.solid(circle(6, 10, -61, 0), z, z + 14)
    return m
