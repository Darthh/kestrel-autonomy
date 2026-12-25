"""The Navy's big decks and the harbour's working craft: aircraft carrier, amphibious assault ships, expeditionary sea base and oilers,
then barges, landing craft, hovercraft, patrol boats, cutters and the submarines' dry dock. Bow to +x and port to +y, as in navy.py."""
import math

import numpy as np

from . import kit
from .civic import rect
from .kit import ccw
from .navy import (anchors, box, colours, dome, fittings, frame, house, hullform, lines, mark, mast, numeral, outline, panes, phalanx, rafts, ribboat, ringmark, stacks)
from .ships import DIGITS, dish
from .squadrons import FLEET

kit.MATERIALS.update({
    "coastwhite": (196, 198, 196, kit.PAINT), "coastorange": (206, 74, 34, kit.PAINT), "skirt": (44, 46, 48, kit.PAINT), "deckred": (116, 60, 48, kit.PAINT), "bargewhite": (184, 186, 182, kit.WINDOWS, 2.6, 2.9, 0.42, 0.34),
    "bullnose": (150, 148, 140, kit.PAINT),
})


def digits(m, text, x, y, z, high, turn, colour="deckwhite"):
    """Big numerals painted on a deck; `turn` 0 reads with its foot towards -y."""
    k = high / 5
    with m.at(x, y, z, turn):
        quads = []
        for i, c in enumerate(text):
            for x0, y0, x1, y1 in DIGITS[c]:
                u = lambda a: (a + 4 * i - 2 * len(text) + 0.5) * k
                quads.append([(u(x0), (y0 - 2.5) * k, 0), (u(x1), (y0 - 2.5) * k, 0), (u(x1), (y1 - 2.5) * k, 0), (u(x0), (y1 - 2.5) * k, 0)])
        m.faces(quads, colour)


def catwalk(m, deck, z, paint="haze"):
    """The gallery a step below a flight deck's edge, with its rails and life rafts."""
    edge = ccw(np.asarray(deck, float))
    long = np.linalg.norm(np.roll(edge, -1, 0) - edge, axis=1)
    with m.detail(1):
        for a, b, l in zip(edge, np.roll(edge, -1, 0), long):
            if l < 9:
                continue
            u = (b - a) / l
            n = np.array([u[1], -u[0]]) * 1.3
            m.faces([[(*a, z - 1.1), (*(a + n), z - 1.1), (*(b + n), z - 1.1), (*b, z - 1.1)]], "hazedark")
            m.beam((*(a + n), z - 0.35), (*(b + n), z - 0.35), 0.07, 0.07, paint)
            m.beam((*(a + n), z - 0.75), (*(b + n), z - 0.75), 0.05, 0.05, paint)
            with m.detail(2):
                for k in range(int(l / 4.5)):
                    p = a + u * (4.5 * k + 1) + n
                    m.faces([[(*p, z - 1.1), (*(p + u * 0.08), z - 1.1), (*(p + u * 0.08), z - 0.35), (*p, z - 0.35)]], paint)
                    if k % 3 == 1:
                        q = p + n * 0.35
                        m.tube([(*q, z - 1.3), (*(q + u * 1.4), z - 1.3)], 0.36, "domewhite", 6, True)


def aboard(m, stands, z):
    """Aircraft on a flight deck: (type, x, y, heading)."""
    for kind, x, y, turn in stands:
        m.place(m.part(kind, FLEET[kind][0]), x, y, z, turn)


def tractors(m, spots, z):
    from .yard import GEAR
    with m.detail(1):
        for kind, x, y, turn in spots:
            m.place(m.part(kind, GEAR[kind]), x, y, z, turn)


def assault(m, text="4", stands=(), stern_lift=True):
    """Wasp and America class, 257 m by 32 m: a straight flight deck, the long island to starboard, a lift on each side."""
    line = [(-124, 15.6, 19.0, -120, 14.6), (-90, 16.0, 19.0, -88, 15.8), (20, 16.0, 19.0, 18, 15.8), (60, 15.6, 19.0, 50, 13.2), (90, 13.4, 19.0, 76, 7.4), (112, 9.4, 19.0, 94, 3.0), (126, 4.6, 19.0, 111, 0.3)]
    _, side = hullform(m, line, "haze", "dark", 1.9)
    z = 20.0
    deck = [(-119, -18.6), (100, -18.6), (128, -18.0), (128, 17.6), (100, 18.2), (-118, 18.2), (-125, 12), (-125, -11)]
    m.prism(deck, z - 1.0, z, "haze", "landing", "dark")
    m.solid(deck, 12, z)
    up = lambda x: z
    m.box(-134, -124, -14, 13.5, 11.5, 12.4, "haze", "deckgrey", "dark")  # the gallery at the stern, over the well deck's gate
    with m.detail(1):
        m.box(-124.6, -123.9, -7.6, 7.6, 0.8, 10.0, "hazedark")
        lines(m, [(-133.5, -13.6, 12.4), (-133.5, 13.2, 12.4)])
        for y in (-13, 13):
            m.beam((-133, y, 12.2), (-125, y, 18.8), 0.5, 0.5, "haze")
    phalanx(m, -129, 9.5, 12.4)
    phalanx(m, -129, -10.5, 12.4)
    for x0, y0, y1, there in ((-52, 18.2, 32.5, True), (-103.5, -33, -18.6, stern_lift)):  # the lifts, level with the deck
        if there:
            m.box(x0, x0 + 15.5, y0, y1, z - 1.7, z - 0.02, "haze", "deckgrey", "dark")
            s = 1 if y0 > 0 else -1
            far = y1 if s > 0 else y0
            for x in (x0 + 1, x0 + 14.5):
                m.beam((x, far, z - 1.6), (x, s * 16.4, z - 9), 0.5, 0.7, "haze")
            with m.detail(1):
                frame_z = lambda x: z
                for a, b in (((x0, y0 if s > 0 else y1), (x0, far)), ((x0 + 15.5, y0 if s > 0 else y1), (x0 + 15.5, far)), ((x0, far), (x0 + 15.5, far))):
                    mark(m, a, b, 0.35, frame_z, "deckyellow", 1.6, 1.0)
        s = 1 if y0 > 0 else -1
        m.faces([[(x0, s * 16.1, 9.2), (x0 + 15.5, s * 16.1, 9.2), (x0 + 15.5, s * 16.1, 16.4), (x0, s * 16.1, 16.4)]], "black")
    # Sponsons and the sides' openings.
    for x0, x1, s in ((-86, -66, 1), (64, 88, 1), (30, 46, -1), (-78, -60, -1), (92, 108, -1)):
        m.box(x0, x1, min(s * 15, s * 18.8), max(s * 15, s * 18.8), 13.6, z - 1, "haze", bottom="dark")
    with m.detail(1):
        for f in (-1, 1):
            for x in np.arange(-112, 96, 8.4):
                m.box(x, x + 1.6, min(f * 15.6, f * 16.12), max(f * 15.6, f * 16.12), 13.8, 15.4, "hazedark")
            for x in np.arange(-108, 40, 13.0):
                m.box(x, x + 1.1, min(f * 15.6, f * 16.1), max(f * 15.6, f * 16.1), 7.6, 8.7, "hazedark")
    # The island.
    with m.at(-10, -8.6, z):
        house(m, [(-38, 5.2), (34, 5.2), (36, 4.4)], [(-37.6, 5.0), (33.6, 5.0), (35.4, 4.2)], 0, 7.0)
        house(m, [(-34, 4.8), (30, 4.8), (32.4, 3.8)], [(-33.6, 4.5), (29.6, 4.5), (31.8, 3.6)], 7.0, 11.4)
        house(m, [(4, 5.0), (30, 5.0), (32.8, 3.8)], [(4.4, 4.7), (29.6, 4.7), (32.2, 3.6)], 11.4, 15.2)
        panes(m, [(8, 4.95), (30.2, 4.95), (32.7, 3.8)], 13.0, 14.2)
        house(m, [(-30, 4.2), (-14, 4.2)], [(-29, 3.7), (-15, 3.7)], 11.4, 18.0)
        house(m, [(-4, 3.8), (6, 3.8)], [(-3.4, 3.4), (5.4, 3.4)], 11.4, 18.6)
        stacks(m, [(x, y) for x in (-26, -22, -18) for y in (-1.5, 1.5)], 18.0, 0.9, 1.6)
        stacks(m, [(-1, -1.4), (-1, 1.4), (3, -1.4), (3, 1.4)], 18.6, 0.9, 1.6)
        mast(m, 15, 15.2, 22, 1.0, ((0.35, 7), (0.6, 10), (0.82, 6)), 2.2)
        mast(m, -10, 11.4, 24, 0.6, ((0.4, 7), (0.7, 9)), 2.2)
        dish(m, -10.6, 0, 28.5, 7.0, 3.4, "haze", 20, 40)
        dish(m, 23, 0, 15.2, 5.4, 2.4, "haze", 20, 160)
        for x, y, q, r in ((35.6, 2.0, 7.0, 1.8), (-37, -2, 7.0, 2.0), (-30, 3.4, 11.4, 1.3), (28, -3, 15.2, 1.2), (-8, 3.6, 11.4, 1.0), (9, 3.2, 15.2, 0.9)):
            dome(m, x, y, q, r)
        with m.detail(1):
            m.box(8, 14, 4.6, 6.6, 10.6, 13.6, "haze")
            m.box(7.9, 14.1, 6.55, 6.7, 11.6, 12.9, "cockpit")
            for x in np.arange(-34, 32, 5.6):
                for y in (-5.12, 5.12):
                    m.box(x, x + 1.0, y - 0.1, y + 0.1, 0.3, 2.4, "hazedark")
                    m.box(x + 2.4, x + 3.6, y - 0.1, y + 0.1, 4.2, 5.4, "hazedark")
            for q, line_ in ((7.0, [(-38, 5.1), (34, 5.1)]), (11.4, [(-34, 4.7), (31, 4.7)]), (15.2, [(4, 4.9), (31, 4.9)])):
                ring = outline(line_, q)
                lines(m, [*ring, ring[0]])
        for f, y in ((-1, -5.25), (1, 5.25)):
            with m.detail(1):
                quads = [[(18 - f * (u + 4 * i) * 0.8, y, 1.6 + v * 0.8) for u, v in ((a, b), (c, b), (c, d), (a, d))] for i, ch in enumerate(text) for a, b, c, d in DIGITS[ch]]
                m.faces(quads, "deckwhite")
        m.solid(rect(-38, 36, -5.2, 5.2), 0, 11)
        m.solid(rect(-30, 30, -4, 4), 11, 18)
    phalanx(m, 30, -11.5, z)
    # Paint: the tramline, the foul line, nine spots and the numbers.
    mark(m, (-124, 11), (127, 11), 0.55, up, "deckyellow")
    mark(m, (-124, 0.4), (126, 0.4), 0.3, up, "deckwhite", 2.0, 1.4)
    with m.detail(1):
        mark(m, (127.2, -17.6), (127.2, 17.2), 0.5, up)
        mark(m, (56.5, 0.4), (56.5, 17), 0.6, up, "deckyellow")
        for x in (-97, -58, -7, 28, 63, 98):
            mark(m, (x, 4), (x, 17.6), 0.6, up)
            mark(m, (x + 4, 9), (x + 10, 3.6), 0.5, up)
            mark(m, (x + 1, 14), (x + 21, 14), 0.4, up, "deckwhite", 6.5, 4.0)
        for x in (-68, 77, 112):
            mark(m, (x, -17.8), (x, -4.4), 0.6, up)
            mark(m, (x, -12), (x + 8, -4.6), 0.5, up)
            mark(m, (x, -12), (x + 8, -17.6), 0.5, up)
        digits(m, text, 116, 6.5, z + 0.05, 7.5, 90)
        digits(m, text, -112, -3, z + 0.05, 8.5, 90)
        for x0, x1, y0, y1 in ((-20, -8, 3, 14), (18, 27, 3, 14), (-90, -78, 4, 15), (66, 80, 2, 13)):  # where jets have scorched it, and new non-skid
            m.faces([[(x0, y0, z + 0.03), (x1, y0, z + 0.03), (x1, y1, z + 0.03), (x0, y1, z + 0.03)]], "wornlane")
    catwalk(m, deck, z)
    numeral(m, text, 96, 11.0, 5.5, side)
    anchors(m, 104, 12.4, side)
    aboard(m, stands, z)
    tractors(m, (("tow", -60, -13, 20), ("tow", -44, 5, 90), ("forklift", 50, -12, 10), ("tow", 40, -14, 0), ("generator", -76, -14, 0)), z)
    colours(m, -133, 126, 12.4, z)


DECK = np.array([(-165.5, -23.5), (-157.5, -25.2), (-140, -28), (-116, -36), (-88, -36.6), (-35, -37.3), (10, -38), (34, -38), (63.5, -37.3), (89.5, -20.5), (127.5, -16.3), (165.5, -13.1), (165.5, 12.9), (127.5, 15.7), (81.5, 18.3), (57.5, 38.3),
                 (-2.5, 36.1), (-62.5, 37.2), (-124, 40.4), (-124.5, 22.3), (-165.5, 21.5)], float)


def carrier(m, text="70", stands=()):
    """Nimitz class, 333 m long and 77 m across the flight deck: the angled landing deck, four catapults and lifts, and the island aft to starboard."""
    line = [(-158, 18.4, 17.6, -152, 15.6), (-130, 20.2, 17.6, -124, 18.8), (-60, 20.6, 17.6, -58, 20.2), (40, 20.6, 17.6, 36, 20.0), (80, 18.6, 17.6, 70, 14.4), (112, 14.4, 17.6, 98, 8.0), (138, 10.6, 17.6, 122, 3.0), (158, 7.4, 17.6, 142, 0.4)]
    _, side = hullform(m, line, "haze", "dark", 2.1)
    z = 19.6
    m.prism(DECK, z - 1.6, z, "haze", "landing", "dark")
    m.solid(DECK, 11, z)
    up = lambda x: z
    m.box(-166, -157, -14, 14, 9.5, 10.4, "haze", "deckgrey", "dark")
    # Sponsons under the overhanging deck, stepping in to the hull.
    for low, high, z0 in (([(-60, -20.4), (52, -20.4), (62, -19), (62, -19)], [(-60, -35), (52, -35), (62, -28), (70, -22)], 9.0), ([(-118, 20.4), (50, 20.4), (62, 19), (66, 18.6)], [(-118, 36), (50, 34), (58, 30), (74, 20)], 9.0),
                          ([(-150, -19.6), (-120, -20.4), (-116, -20.4), (-114, -20.4)], [(-150, -24), (-122, -30), (-116, -31), (-114, -31)], 10.0)):
        a, b = (np.column_stack([np.array(p, float), np.full(4, q)]) for p, q in ((low, z0), (high, z - 1.6)))
        m.faces([[a[k], a[k + 1], b[k + 1], b[k]] for k in range(3)], "haze")
        for k in (0, 3):
            m.faces([[a[k], b[k], (b[k][0], a[k][1], z - 1.6), (b[k][0], a[k][1], z - 1.6)]], "haze")
    m.box(88, 104, -23.5, -17, 12.6, 16.2, "haze", "deckgrey", "dark")
    m.box(-150, -127, 21, 34, 9.2, 10.4, "haze", "deckgrey", "dark")
    dome(m, -134, 30, 10.4, 2.6, 2.0)
    with m.detail(1):
        for x0, y in ((-112, -20.6), (-32, -20.8), (10, -20.8), (-150, 20.3)):
            s = -1 if y < 0 else 1
            m.faces([[(x0, y + s * 0.3, 8.4), (x0 + 21, y + s * 0.3, 8.4), (x0 + 21, y + s * 0.3, 16.8), (x0, y + s * 0.3, 16.8)]], "black")
        for f in (-1, 1):
            for x in np.arange(-140, 100, 9.0):
                m.box(x, x + 1.3, min(f * 19.6, f * 20.75), max(f * 19.6, f * 20.75), 6.0, 7.2, "hazedark")
        for x in range(-104, 40, 15):  # boats, vents and gear on the port gallery
            m.box(x, x + 4, 36.4, 38.6, z - 4.6, z - 2.2, "haze", bottom="dark")
        for x0, y0, y1 in ((-112, -36.4, -20.6), (-32.5, -37.2, -20.8), (10, -38, -20.8)):  # the lifts
            for a, b in (((x0, y0), (x0, y1)), ((x0 + 21, y0), (x0 + 21, y1)), ((x0, y1), (x0 + 21, y1))):
                mark(m, a, b, 0.4, up, "deckyellow", 1.8, 1.0)
    # The landing deck, eight degrees off the bow, with its wires.
    a, b = np.array([-163.5, -4.8]), np.array([62.0, 27.0])
    ahead = (b - a) / np.linalg.norm(b - a)
    out = np.array([-ahead[1], ahead[0]])
    m.faces([[(*(p + out * w), z + 0.03) for p, w in ((a, -12), (b, -12), (b, 9.5), (a, 12))]], "wornlane")
    for w, far in ((-12.4, 1.0), (12.4, 0.8)):
        mark(m, a + out * w, a + (b - a) * far + out * w, 0.95, up)
    mark(m, a, b, 0.9, up, "deckyellow", 9, 7)
    mark(m, a + out * -10.4, b + out * -10.4, 0.3, up)
    m.prism([tuple(a + out * w) for w in (-13, 13)] + [tuple(a - ahead * 2 + out * w) for w in (13, -13)], z - 0.6, z + 0.05, "bullnose")
    with m.detail(1):
        for u in np.linspace(-11, 11, 12):
            mark(m, a + out * u + ahead * 0.5, a + out * u + ahead * 8, 0.8, up)
        for u in (52, 64, 76, 88):
            p = a + ahead * u
            m.tube([(*(p - out * 15), z + 0.1), (*(p + out * 15), z + 0.1)], 0.07, "black", 4)
        for p, q in (((62, -9.6), (164, -7.2)), ((62, 4.4), (164, 5.4)), ((-26, 22.6), (68, 31.0)), ((-26, 29.4), (56, 36.6))):  # catapults
            p, q = np.array(p), np.array(q)
            mark(m, p, q, 1.5, up, "dark")
            mark(m, p, q, 0.22, lambda x: z + 0.03, "black")
            u = (q - p) / np.linalg.norm(q - p)
            n = np.array([-u[1], u[0]])
            for w in (-1.7, 1.7):
                mark(m, p + n * w, q + n * w, 0.16, up)
            c = p - u * 6
            quad = [c + n * 5.4, c - n * 5.4, c - n * 5.4 - u * 4.4, c + n * 5.4 - u * 4.4]
            m.faces([[(*r, z + 0.05) for r in quad]], "vlsgrid")  # the blast deflector, folded flat
            for w in np.linspace(-3.6, 3.6, 5):
                mark(m, c + n * w, c + n * w - u * 4.4, 0.14, lambda x: z + 0.03, "hazedark")
        digits(m, text, 151, -2.5 + 1.6, z + 0.06, 12, -90)
        mark(m, (-108, -14), (60, -14.6), 0.3, up, "deckyellow", 3, 2)
    # The island.
    with m.at(-58.5, -26.8, z):
        house(m, [(-17, 5.0), (15, 5.0)], [(-17, 4.9), (15, 4.9)], 0, 9.4)
        house(m, [(-15, 6.2), (16, 6.2), (18.5, 4.8)], [(-15, 6.1), (16, 6.1), (18.3, 4.7)], 9.4, 12.6)
        house(m, [(-13, 5.8), (15, 5.8), (17.4, 4.4)], [(-13, 5.7), (15, 5.7), (17.2, 4.3)], 12.6, 16.0)
        house(m, [(-10, 5.4), (13, 5.4), (15.6, 4.2)], [(-9.7, 5.2), (12.8, 5.2), (15.2, 4.0)], 16.0, 19.8)
        house(m, [(-6, 4.2), (8, 4.2)], [(-5.6, 4.0), (7.6, 4.0)], 19.8, 23.0)
        for q0, q1, l in ((10.5, 11.7, [(-15, 6.25), (16, 6.25), (18.45, 4.8)]), (13.8, 15.0, [(-13, 5.85), (15, 5.85), (17.35, 4.4)]), (17.4, 18.7, [(-9.9, 5.4), (13, 5.4), (15.5, 4.2)])):
            panes(m, l, q0, q1)
        mast(m, 1.5, 23.0, 25, 0.6, ((0.3, 11), (0.52, 8), (0.74, 6)), 2.2, 0.5)
        dish(m, -8.5, 0, 19.8, 6.4, 5.0, "haze", 10, 190)
        dish(m, 5.0, 0, 23.0, 6.4, 2.8, "haze", 20, 20)
        for x, y, q, r in ((16, 0, 16.0, 1.2), (-12.5, 3.4, 16.0, 1.3), (-12.5, -3.4, 16, 1.3), (11, 3, 19.8, 1.0), (-3.0, -3, 23, 1.0), (11, -3, 19.8, 1.0)):
            dome(m, x, y, q, r)
        with m.detail(1):
            for f in (-1, 1):
                quads = [[(1.5 - f * (u + 4 * i - 2 * len(text) + 0.5) * 1.2, f * 5.08, 2.0 + v * 1.2) for u, v in ((p, q), (r, q), (r, s), (p, s))] for i, ch in enumerate(text) for p, q, r, s in DIGITS[ch]]
                m.faces(quads, "deckwhite")
                for x in np.arange(-15, 14, 4.6):
                    m.box(x, x + 1.0, min(f * 4.9, f * 5.06), max(f * 4.9, f * 5.06), 0.3, 1.7, "hazedark")
            for q, l in ((9.4, [(-17, 5), (15, 5)]), (12.6, [(-15, 6.1), (17, 6.1)]), (16, [(-13, 5.7), (16, 5.7)]), (19.8, [(-9.7, 5.2), (14, 5.2)])):
                ring = outline(l, q)
                lines(m, [*ring, ring[0]])
        m.solid(rect(-17, 18, -6, 6), 0, 19.8)
        m.solid(rect(-3, 5, -2, 2), 19.8, 46)
    # The second mast behind the island, and the ship's crash crane.
    with m.at(-84, -31, z):
        m.beam((0, 0, 0), (0, 0, 23), 1.5, 1.5, "haze")
        for q, w in ((10, 4), (17, 5), (22, 4)):
            m.box(-w / 2, w / 2, -w / 2, w / 2, q, q + 0.4, "haze")
        dish(m, 0, 0, 23, 6.0, 3.0, "haze", 20, 80)
    with m.at(-104, -29, z, 20):
        m.box(-4.6, 4.6, -1.7, 1.7, 0.7, 2.2, "gearyellow")
        m.box(-4.2, -1.4, -1.4, 1.4, 2.2, 3.8, "gearyellow")
        for f in (-0.7, 0.7):
            m.beam((-3, f, 2.8), (9.5, f * 0.3, 9.6), 0.35, 0.5, "gearyellow")
        with m.detail(1):
            m.tube([(9.5, 0, 9.6), (9.5, 0, 3.4)], 0.05, "black", 4)
            for x in (-3.4, 0, 3.4):
                m.tube([(x, -2.0, 0.8), (x, 2.0, 0.8)], 0.8, "rubber", 10, True)
    for x, y in ((-148, 28), (92, -20), (-160, -8)):
        phalanx(m, x, y, 10.4 if x < 0 else 16.2)
    catwalk(m, DECK, z)
    numeral(m, text, 124, 11.0, 6.0, side)
    anchors(m, 134, 11.6, side)
    aboard(m, stands, z)
    tractors(m, (("tow", -46, -10, 10), ("tow", 0, -6, 90), ("tow", 40, 2, 0), ("tow", -96, 6, 30), ("forklift", -70, -16, 0), ("tow", 6, -28, 40), ("generator", -40, -17, 0)), z)
    colours(m, -164, 164, 10.4, z)


def freedom(m, text="21"):
    """Freedom class, 118 m by 17.5 m: the other littoral ship, with one hull and a broad flight deck aft."""
    line = [(-58.5, 8.0, 6.4, -56, 7.0), (-30, 8.7, 6.6, -30, 7.9), (15, 8.7, 7.0, 12, 7.2), (32, 7.2, 7.8, 26, 4.6), (46, 4.0, 8.6, 38, 1.9), (55, 1.5, 9.2, 46, 0.6), (59, 0.3, 9.5, 50, 0.15)]
    deckz, side = hullform(m, line, "haze", "deckgrey")
    house(m, [(-31, 8.5), (24, 8.4), (29, 3.4)], [(-30, 7.0), (20, 6.8), (24, 2.8)], 6.6, 13.6)
    house(m, [(-8, 6.4), (17, 6.4), (21.4, 2.6)], [(-7, 5.4), (15.4, 5.4), (18.6, 2.2)], 13.6, 18.4)
    panes(m, [(3, 6.0), (16.4, 6.0), (20.2, 2.5)], 15.6, 16.9)
    stacks(m, [(-13, -2.6), (-13, 2.6), (-17, -2.6), (-17, 2.6)], 13.6, 0.8, 1.6)
    house(m, [(4, 2.4), (11, 2.4)], [(5.4, 1.4), (9.6, 1.4)], 18.4, 25.0)
    mast(m, 7.5, 25.0, 10, 0.3, ((0.4, 6), (0.8, 4)), 1.2, 0.3)
    phalanx(m, -24, 0, 13.6)
    up = lambda x: 6.62
    with m.detail(1):
        m.faces([[(-58, -7.7, 6.5), (-31.5, -8.4, 6.62), (-31.5, 8.4, 6.62), (-58, 7.7, 6.5)]], "landing")
        frame(m, -56, -34, 6.6, up)
        mark(m, (-57, 0), (-32, 0), 0.4, up)
        mark(m, (-49, -6.6), (-49, 6.6), 0.4, up)
        ringmark(m, -43, 0, 3.4, up, 0.45)
        for f in (-1, 1):
            m.box(-31.4, -30.6, min(f * 0.6, f * 6.8), max(f * 0.6, f * 6.8), 6.8, 11.8, "vlsgrid")
        m.lathe([(1.4, 8.2), (1.3, 9.6), (0.5, 10.4), (0.05, 10.5)], "haze", 10, 37, 0)
        m.beam((37.6, 0, 9.7), (41, 0, 10.0), 0.18, 0.18, "dark")
    anchors(m, 46, 6.4, side)
    numeral(m, text, 40, 4.4, 2.6, side)
    for f in (-1, 1):
        lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in line[3:]])
    colours(m, -58, 58, 6.4, 9.5)


def seabase(m, text="4", rust=False):
    """Expeditionary Sea Base, 239 m by 50 m, built from a tanker: a wide flight deck on legs over an open mission deck, the hangar
    forward of it and the engine house aft."""
    line = [(-119, 11.0, 13.6, -114, 8.0), (-104, 19.0, 13.6, -96, 15.0), (-84, 23.6, 13.0, -76, 21.6), (-60, 25.0, 9.2, -58, 25.0), (60, 25.0, 9.2, 60, 25.0), (90, 25.0, 13.4, 88, 24.6), (102, 21.8, 14.2, 100, 20.6), (112, 14.4, 14.6, 110, 13.4), (118.5, 5.4, 14.8, 116.5, 4.8), (120, 1.5, 14.8, 118, 1.2)]
    _, side = hullform(m, line, "haze", "deckgrey", 1.0, 1.4)
    z = 19.2
    m.box(-55, 52, -21, 21, 9.2, 18.0, "dark")
    ring = [(-57, -24.6), (51, -24.6), (51, 24.6), (-42, 24.6), (-42, 13), (-57, 13)]
    m.prism(ring, z - 1.3, z, "haze", "landing", "dark")
    m.solid(ring, 9, z)
    for f in (-1, 1):
        for x in np.arange(-52, 50, 9.2):
            m.beam((x, f * 24.0, 9.2), (x, f * 24.0, z - 1.3), 0.8, 0.8, "haze")
            with m.detail(1):
                m.beam((x, f * 24.0, 9.4), (min(51, x + 9.2), f * 24.0, z - 1.4), 0.3, 0.3, "haze")
    house(m, [(51, 24.8), (91, 24.8)], [(51, 24.0), (90, 24.0)], 9.2, 24.6)
    m.box(51, 91, -4.6, 4.8, 24.6, 30.5, "haze", "sail")
    house(m, [(72, 14), (90.5, 14)], [(72.5, 13), (89, 13)], 24.6, 29.0)
    panes(m, [(73, 13.6), (90.2, 13.6)], 26.4, 27.6)
    house(m, [(-105, 15.0), (-62, 21.0)], [(-104, 14.4), (-62.4, 20.0)], 13.4, 24.0)
    house(m, [(-88, 14.0), (-66, 14.0)], [(-87, 13.4), (-66.4, 13.4)], 24.0, 33.5)
    house(m, [(-82, 18.5), (-66, 18.5)], [(-82, 18.5), (-66, 18.5)], 33.5, 36.8)
    panes(m, [(-82, 18.6), (-65.8, 18.6)], 34.6, 36.0)
    house(m, [(-104, 4.6), (-93, 4.6)], [(-103, 4.0), (-94, 4.0)], 24.0, 39.0)
    stacks(m, [(-101, -1.6), (-101, 1.6), (-97.6, 0)], 39.0, 0.9, 1.6)
    mast(m, -76, 36.8, 14, 0.4, ((0.5, 7), (0.85, 4)), 1.6, 0.35)
    mast(m, 80, 29.0, 14, 0.4, ((0.5, 6), (0.85, 4)), 1.6, 0.35)
    for x, y, q, r in ((-70, 14, 36.8, 1.4), (-70, -14, 36.8, 1.4), (60, 14, 24.6, 1.5), (58, -14, 24.6, 1.2)):
        dome(m, x, y, q, r)
    with m.at(-50, 19, 9.2):  # the crane for boats in the notch to port
        m.lathe([(1.4, 0), (1.2, 13)], "haze", 8)
        m.beam((0, 0, 12.5), (13, -2, 17), 0.9, 1.2, "haze")
    up = lambda x: z
    with m.detail(1):
        if rust:  # one stretch of deck bare for new non-skid
            m.faces([[(-7, -24, z + 0.03), (24, -24, z + 0.03), (24, 24, z + 0.03), (-7, 24, z + 0.03)]], "rustdeck")
            m.faces([[(24, -24, z + 0.03), (50.5, -24, z + 0.03), (50.5, 24, z + 0.03), (24, 24, z + 0.03)]], "vlsgrid")
        else:
            for f in (-1, 1):
                mark(m, (-52, f * 20.5), (48, f * 20.5), 0.45, up, "deckwhite", 7, 3)
            for x in (-15, 13):
                mark(m, (x, -24), (x, 24), 0.6, up)
            for x in (-6, 32):
                for a, b in (((x - 9, -9), (x - 3, -3)), ((x + 3, 3), (x + 9, 9)), ((x - 9, 9), (x - 3, 3)), ((x + 3, -3), (x + 9, -9))):
                    mark(m, a, b, 0.7, up)
            for x in (-22, 16):
                mark(m, (x, 15), (x + 6, 21), 0.6, up)
                mark(m, (x, -15), (x + 6, -21), 0.6, up)
        for f in (-1, 1):
            m.beam((-57, f * 25.2, z - 0.5), (51, f * 25.2, z - 0.5), 1.2, 0.14, "vlsgrid")
            for x in np.arange(53, 90, 6):
                m.box(x, x + 1.2, min(f * 24.3, f * 24.95), max(f * 24.3, f * 24.95), 17, 18.4, "hazedark")
            m.box(-84, -75, min(f * 20.5, f * 23), max(f * 20.5, f * 23), 17, 19.6, "lifeboat")
        for y in (-3, 3):
            m.lathe([(1.0, 14.4), (1.0, 15.8)], "hazedark", 8, 106, y)
        m.box(50.5, 51.0, -20, -6, z + 0.1, 24, "vlsgrid")
        m.box(50.5, 51.0, 6.4, 20, z + 0.1, 24, "vlsgrid")
    numeral(m, text, 100, 9.0, 4.2, side)
    fittings(m, [(98, 10), (98, -10), (110, 5), (110, -5), (104, 8), (-112, 5), (-112, -5), (-108, 0), (66, 18), (66, -18)], lambda x: 14.4 if x > 92 else 13.6 if x < -90 else 24.6)
    colours(m, -118, 119, 13.6, 14.8)


def oiler(m, text="205", deck="deckgrey"):
    """A fleet oiler, about 210 m by 32 m: the house, its boats and a helicopter's pad aft, and rows of masts for the hoses."""
    line = [(-112, 13.6, 13.0, -106, 9.0), (-96, 15.6, 13.0, -88, 13.6), (-60, 16.0, 12.4, -56, 15.8), (40, 16.0, 12.4, 36, 15.8), (64, 15.6, 12.8, 56, 13.2), (86, 11.6, 14.6, 74, 7.0), (100, 7.0, 15.6, 86, 3.0), (110, 2.4, 16.2, 96, 0.5), (112.5, 0.6, 16.4, 98, 0.2)]
    deckz, side = hullform(m, line, "haze", "deckgrey")
    m.faces([[(-40, -15.8, 12.46), (62, -15.4, 12.86), (62, 15.4, 12.86), (-40, 15.8, 12.46)]], deck)
    house(m, [(-87, 15.4), (-42, 15.6)], [(-86.4, 14.8), (-42.4, 15.0)], 12.6, 19.6)
    house(m, [(-80, 14.2), (-46, 14.2)], [(-79.6, 13.6), (-46.4, 13.6)], 19.6, 27.0)
    house(m, [(-60, 15.6), (-45, 15.6)], [(-60, 15.4), (-45.6, 15.4)], 27.0, 31.0)
    panes(m, [(-59.6, 15.6), (-45.2, 15.6)], 28.4, 29.7)
    house(m, [(-78, 4.4), (-66, 4.4)], [(-77.4, 3.8), (-67, 3.8)], 27.0, 36.0)
    stacks(m, [(-74.5, -1.5), (-74.5, 1.5), (-70.5, 0)], 36.0, 0.9, 1.5)
    mast(m, -52, 31.0, 13, 0.6, ((0.5, 8), (0.85, 5)), 1.8, 0.36)
    for x, y, q, r in ((-64, 10, 27.0, 1.5), (-64, -10, 27.0, 1.5), (-57, 9, 31.0, 1.0)):
        dome(m, x, y, q, r)
    for x in (-24, -2, 22, 46):  # the masts the hoses hang from
        for f in (-1, 1):
            m.beam((x, f * 9.5, 12.6), (x, f * 9.5, 31), 1.2, 1.2, "haze")
            m.beam((x, f * 9.5, 29), (x + 0.5, f * 16.2, 26.5), 0.7, 0.8, "haze")
            m.beam((x, f * 9.5, 18), (x, f * 14.6, 26.8), 0.4, 0.4, "haze")
            with m.detail(1):
                m.tube([(x + 0.8, f * 15.4, 26), (x + 0.8, f * 12.6, 17), (x + 0.8, f * 10.4, 15)], 0.22, "stackblack", 6)
                m.box(x - 2.4, x + 2.4, f * 9.5 - 1.6, f * 9.5 + 1.6, 12.6, 15.0, "haze")
        m.beam((x, -9.5, 30.6), (x, 9.5, 30.6), 1.0, 1.3, "haze")
        m.solid(rect(x - 1, x + 1, -10.5, 10.5), 12, 31)
    m.box(-38, 58, -4.6, 4.6, 12.6, 15.0, "haze", "vlsgrid")
    m.box(8, 16, -9, 9, 15.0, 19.6, "haze", "deckgrey")
    with m.detail(1):
        for y in (-7.4, -6.2, 6.2, 7.4):
            m.tube([(-39, y, 13.6), (60, y, 13.8)], 0.32, "vlsgrid", 6)
        for f in (-1, 1):
            for x in (-83, -72):  # orange lifeboats in davits
                m.tube([(x, f * 15.6, 17.6), (x + 1.2, f * 15.6, 17.6), (x + 7.4, f * 15.6, 17.6), (x + 8.6, f * 15.6, 17.6)], [0.4, 1.35, 1.35, 0.4], "lifeboat", 8, True)
            for x in np.arange(-40, 60, 5.5):
                m.box(x, x + 0.9, f * 12.4 - 0.4, f * 12.4 + 0.4, 12.5, 13.5, "vlsgrid")
            for q in (15.6, 22.0):
                for x in np.arange(-84 if q < 18 else -78, -48, 4.0):
                    m.box(x, x + 1.0, min(f * 13.9, f * (15.45 if q < 18 else 14.25)), max(f * 13.9, f * (15.45 if q < 18 else 14.25)), q, q + 1.0, "cockpit")
        up = lambda x: 13.02
        m.faces([[(-111, -13, 13.05), (-88, -15, 13.05), (-88, 15, 13.05), (-111, 13, 13.05)]], "landing")
        frame(m, -110, -89.5, 11.6, up)
        mark(m, (-110, -11.6), (-89.5, 11.6), 0.45, up)
        mark(m, (-110, 11.6), (-89.5, -11.6), 0.45, up)
        mark(m, (-99.7, -11.6), (-99.7, 11.6), 0.4, up)
        ringmark(m, -99.7, 0, 3.6, up, 0.5)
        for f in (-1, 1):
            m.lathe([(1.0, 14.8), (1.0, 16.2)], "hazedark", 8, 88, f * 4)
        m.box(93, 103, -0.8, 0.8, 15.4, 16.6, "deckyellow")
    anchors(m, 94, 11.4, side)
    numeral(m, text, 82, 7.6, 4.0, side)
    fittings(m, [(70, 8), (70, -8), (76, 3), (80, -6), (96, 2), (100, -1), (66, 0), (-20, 13), (12, -13), (34, 13)], deckz)
    for f in (-1, 1):
        lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in line[2:]])
    colours(m, -111, 111, 13.0, 16.4)


def barracks(m, long=80.0, wide=22.0):
    """A barge with bunks and offices for a crew whose ship is in the yard."""
    a, b = long / 2, wide / 2
    m.box(-a, a, -b, b, -1, 2.6, "pontoon", "deckgrey")
    m.box(-a + 3, a - 4, -b + 1.6, b - 1.6, 2.6, 11.6, "bargewhite", "aluminium")
    m.box(-a * 0.3, a * 0.5, -b * 0.4, b * 0.4, 11.6, 13.6, "aluminium", "deckwhite")
    m.solid(rect(-a, a, -b, b), -1, 11.6)
    with m.detail(1):
        lines(m, [(-a, -b, 2.6), (a, -b, 2.6), (a, b, 2.6), (-a, b, 2.6), (-a, -b, 2.6)])
        for z in (5.6, 8.6):
            m.box(-a + 2.4, a - 3.4, -b + 1.0, b - 1.0, z - 0.1, z, "haze")


def scow(m, long=30.0, wide=12.0, load=True):
    """A plain steel work barge, with a shed and gear on it."""
    a, b = long / 2, wide / 2
    m.box(-a, a, -b, b, -1, 1.8, "pontoon", "deckgrey")
    m.solid(rect(-a, a, -b, b), -1, 1.8)
    if load:
        m.box(-a * 0.5, a * 0.1, -b * 0.6, b * 0.5, 1.8, 4.8, "haze", "aluminium")
        with m.detail(1):
            m.box(a * 0.3, a * 0.6, -b * 0.5, b * 0.1, 1.8, 3.4, "boxgreen")
            lines(m, [(-a, -b, 1.8), (a, -b, 1.8), (a, b, 1.8), (-a, b, 1.8), (-a, -b, 1.8)])


def supplyship(m, long=96.0, wide=19.0, hull="domewhite", deckhouse=1):
    """A chartered support ship: the bridge at one end and a long flat cargo deck."""
    a, b = long / 2, wide / 2
    line = [(-a, b * 0.96, 7.0, -a + 1, b * 0.9), (-a * 0.5, b, 7.0, -a * 0.5, b * 0.97), (a * 0.5, b, 7.4, a * 0.45, b * 0.94), (a * 0.78, b * 0.72, 8.6, a * 0.7, b * 0.5), (a * 0.94, b * 0.34, 9.6, a * 0.84, b * 0.16), (a, 0.3, 10.0, a * 0.9, 0.15)]
    deckz, side = hullform(m, line, hull, "aluminium")
    x0 = -a + 8 if deckhouse < 0 else a * 0.25
    house(m, [(x0, b * 0.9), (x0 + long * 0.2, b * 0.9)], [(x0, b * 0.86), (x0 + long * 0.2 - 1, b * 0.86)], 7.0, 14.6, "coastwhite", "aluminium")
    house(m, [(x0 + 2, b * 0.8), (x0 + long * 0.17, b * 0.8)], [(x0 + 2, b * 0.8), (x0 + long * 0.17, b * 0.8)], 14.6, 18.2, "coastwhite", "aluminium")
    panes(m, [(x0 + 2, b * 0.81), (x0 + long * 0.17, b * 0.81)], 15.8, 17.2)
    mast(m, x0 + 7, 18.2, 9, 0.3, ((0.5, 5), (0.85, 3)), 1.2, 0.28)
    with m.detail(1):
        for f in (-1, 1):
            m.box(x0 + 1, x0 + 3.4, f * b * 0.62 - 0.9, f * b * 0.62 + 0.9, 14.6, 18.8, "coastorange" if hull == "domewhite" else "stackblack")
            lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in line])


def cutter(m, text="", long=47.0):
    """A Coast Guard fast-response cutter: white, with the slanted red stripe on her bow."""
    k = long / 47.0
    line = [(-23.4 * k, 3.6 * k, 2.6, -22.6 * k, 3.2 * k), (-8 * k, 3.9 * k, 3.0, -8 * k, 3.6 * k), (8 * k, 3.7 * k, 3.6, 6 * k, 2.9 * k), (17 * k, 2.2 * k, 4.3, 13.5 * k, 1.2 * k), (23.5 * k, 0.2, 5.0, 19 * k, 0.1)]
    deckz, side = hullform(m, line, "coastwhite", "deckgrey", 1.4, 0.4)
    house(m, [(-9 * k, 3.0 * k), (8 * k, 3.0 * k), (10 * k, 2.0 * k)], [(-8.6 * k, 2.7 * k), (6.4 * k, 2.7 * k), (8 * k, 1.8 * k)], 3.0, 6.2, "coastwhite", "aluminium")
    house(m, [(-3 * k, 2.4 * k), (4.6 * k, 2.4 * k), (6.0 * k, 1.6 * k)], [(-2.6 * k, 2.3 * k), (3.8 * k, 2.3 * k), (5.2 * k, 1.5 * k)], 6.2, 8.8, "coastwhite", "aluminium")
    panes(m, [(-2.9 * k, 2.38 * k), (4.4 * k, 2.38 * k), (5.8 * k, 1.6 * k)], 7.1, 8.1)
    mast(m, -0.5 * k, 8.8, 8.5 * k, 0.8, ((0.5, 4), (0.85, 2.4)), 1.0, 0.24)
    with m.detail(1):
        for f in (-1, 1):  # the racing stripe
            quad = [(12.6 * k, 0.5), (14.6 * k, 0.5), (12.2 * k, 3.7), (9.4 * k, 3.6)]
            m.faces([[(x, f * (side(x, z) + 0.06), z) for x, z in quad]], "coastorange")
            quad = [(12.0 * k, 0.5), (12.5 * k, 0.5), (9.3 * k, 3.6), (8.7 * k, 3.6)]
            m.faces([[(x, f * (side(x, z) + 0.06), z) for x, z in quad]], "navyblue")
            lines(m, [(x, f * h * 0.96, z) for x, h, z, *_ in line])
        m.lathe([(0.8, 4.0), (0.7, 5.0), (0.2, 5.4)], "coastwhite", 8, 13.5 * k, 0)
        m.beam((13.5 * k, 0, 5.0), (16.5 * k, 0, 5.3), 0.12, 0.12, "dark")
    ribboat(m, -17 * k, 0, 2.6, 180, "coastorange")


def patrol(s, colour="hazedark"):
    """A Mark VI patrol boat or a boat much like it, 26 m."""
    line = lambda f, z: np.array([(-12.6 * f, -3.0 * f, z), (2, -3.1 * f, z), (8 * f, -2.2 * f, z), (12.8 * f, 0, z + 0.5 * (f > 0.95)), (8 * f, 2.2 * f, z), (2, 3.1 * f, z), (-12.6 * f, 3.0 * f, z)])
    s.loft([line(0.86, -0.4), line(1.0, 2.0)], colour)
    s.poly(line(1.0, 2.0), "deckgrey")
    ring = lambda x0, x1, h, z: [(x0, -h, z), (x1, -h * 0.8, z), (x1, h * 0.8, z), (x0, h, z)]
    s.loft([ring(-6.5, 4.6, 2.3, 2.0), ring(-6.0, 2.0, 1.9, 4.4)], colour)
    s.poly(ring(-6.0, 2.0, 1.9, 4.4), colour)
    with s.detail(1):
        s.loft([ring(-5.9, 3.6, 2.2, 3.0), ring(-5.7, 2.5, 2.06, 3.9)], "cockpit")
        s.beam((-3.5, 0, 4.4), (-4.4, 0, 7.4), 0.2, 0.2, colour)
        s.beam((-4.1, -1.4, 6.2), (-4.1, 1.4, 6.2), 0.12, 0.12, colour)
        s.box(6.4, 7.4, -0.5, 0.5, 2.0, 3.0, colour)
        s.box(-11, -8, -1.6, 1.6, 2.0, 2.7, "dark")


def utility(s):
    """A landing craft (LCU), 41 m: an open tank deck with ramps at both ends and the wheelhouse to starboard."""
    s.box(-20.5, 18, -4.4, 4.4, -0.8, 1.5, "haze", "deckgrey")
    for y in (-4.4, 3.5):
        s.box(-20.5, 17, y, y + 0.9, 1.5, 3.5, "haze")
    s.loft([[(18, -4.4, -0.2), (18, 4.4, -0.2)], [(20.8, -4.0, 4.4), (20.8, 4.0, 4.4)]], "haze", closed=False)
    s.box(-13, -5, -4.4, -0.8, 1.5, 6.4, "haze", "deckgrey")
    s.box(-9.4, -5.4, -4.2, -1.0, 6.4, 8.8, "haze", "deckgrey")
    with s.detail(1):
        s.box(-9.5, -5.3, -4.3, -0.9, 7.3, 8.3, "cockpit")
        s.beam((-10.5, -2.6, 6.4), (-10.5, -2.6, 12.4), 0.2, 0.2, "haze")
        s.box(-20.7, -20.4, -3.4, 3.4, 0.6, 3.0, "hazedark")


def hovercraft(s, resting=True):
    """An LCAC, 26.4 m by 14.3 m: an open deck between two rows of engines, a cabin forward to starboard and two shrouded propellers aft."""
    z = 1.5 if resting else 2.6
    ring = lambda a, b, q: np.array([(-a, -b, q), (a - 2.4, -b, q), (a, -b + 2.4, q), (a, b - 2.4, q), (a - 2.4, b, q), (-a, b, q)])
    s.loft([ring(12.6, 6.7, 0.02), ring(13.2, 7.15, z * 0.55), ring(12.4, 6.6, z)], "skirt", smooth=True)
    s.poly(ring(12.4, 6.6, z), "deckgrey")
    for y in (-6.4, 3.9):
        s.box(-9.5, 8.5, y, y + 2.5, z, z + 2.3, "haze", "hazedark")
    s.box(6.6, 10.2, -6.4, -3.6, z, z + 3.5, "haze", "hazedark")
    s.box(6.6, 9.0, 3.8, 6.4, z, z + 3.0, "haze", "hazedark")
    for y in (-4.6, 4.6):  # propellers in their rings, with rudders behind
        a = np.linspace(0, 2 * math.pi, 14, endpoint=False)
        for r0, r1, x0, x1 in ((2.25, 2.25, -11.4, -9.8), (2.0, 2.0, -11.4, -9.8)):
            s.faces([[(x0, y + r0 * math.cos(p), z + 2.6 + r0 * math.sin(p)), (x1, y + r1 * math.cos(p), z + 2.6 + r1 * math.sin(p)), (x1, y + r1 * math.cos(q), z + 2.6 + r1 * math.sin(q)), (x0, y + r0 * math.cos(q), z + 2.6 + r0 * math.sin(q))] for p, q in zip(a, np.roll(a, -1))], "haze")
        s.box(-11.0, -9.6, y - 0.4, y + 0.4, z, z + 3.0, "haze")
        with s.detail(1):
            for k in range(4):
                t = math.radians(45 + 90 * k)
                s.beam((-10.8, y, z + 2.6), (-10.8, y + 1.9 * math.cos(t), z + 2.6 + 1.9 * math.sin(t)), 0.1, 0.34, "blade")
            for d in (-0.8, 0.8):
                s.box(-12.6, -11.6, y + d - 0.06, y + d + 0.06, z + 0.9, z + 4.4, "haze")
    with s.detail(1):
        s.box(8.0, 10.3, -6.5, -3.5, z + 2.2, z + 3.1, "cockpit")
        s.loft([[(11.6, -3.4, z), (11.6, 3.4, z)], [(12.8, -3.2, z + 1.5), (12.8, 3.2, z + 1.5)]], "haze", closed=False)
        for y in (-5.1, 5.1):
            s.tube([(9.6, y, z + 1.4), (11.4, y, z + 1.6)], [0.7, 0.55], "hazedark", 8, True)
        for x in np.arange(-8, 8, 3.4):
            for y in (-6.45, 6.45):
                s.box(x, x + 1.6, y - 0.06, y + 0.06, z + 0.6, z + 1.7, "hazedark")


def drydock(m, long=136.0, wide=28.0, boat=True, floor="deckgrey"):
    """A floating dry dock: two wing walls on a pontoon, a travelling crane, and the submarines' has a boat on the blocks inside."""
    a, b = long / 2, wide / 2
    m.box(-a, a, -b, b, -1, 1.4, "hazedark", floor)
    for f in (-1, 1):
        m.box(-a, a, min(f * (b - 4), f * b), max(f * (b - 4), f * b), 1.4, 14.5, "haze", "deckred")
        m.solid(rect(-a, a, min(f * (b - 4), f * b), max(f * (b - 4), f * b)), -1, 14.5)
        with m.detail(1):
            for x in np.arange(-a + 4, a - 3, 9):
                m.box(x, x + 1.6, min(f * (b - 0.2), f * (b + 0.12)), max(f * (b - 0.2), f * (b + 0.12)), 9.5, 11.0, "hazedark")
            for y in (b - 3.8, b - 0.2):
                lines(m, [(-a, f * y, 14.5), (a, f * y, 14.5)])
            m.box(-22, -16, min(f * (b - 3.6), f * (b - 0.6)), max(f * (b - 3.6), f * (b - 0.6)), 14.5, 18.5, "haze", "aluminium")
    with m.at(12, b - 2, 14.5):  # its travelling crane
        m.lathe([(1.4, 0), (1.2, 7)], "craneyellow", 8)
        m.box(-3.4, 2, -1.6, 1.6, 7, 10, "craneyellow")
        m.beam((1.5, 0, 8.6), (19, -7, 21), 0.8, 1.0, "craneyellow")
    if not boat:
        return
    with m.at(-2, 0, 8.4):  # the boat, under scaffolds and covers
        x = np.array([-52, -40, -30, -14, 16, 40, 50, 55])
        r = np.array([0.6, 2.8, 4.2, 4.95, 5.0, 4.9, 3.6, 0.3])
        t = np.linspace(0, 2 * math.pi, 14, endpoint=False)
        rings = [np.column_stack([np.full(14, x0), r0 * np.cos(t), r0 * np.sin(t)]) for x0, r0 in zip(x, r)]
        m.loft(rings, "subblack", smooth=True)
        m.box(14, 23, -1.3, 1.3, 4.6, 9.4, "subblack")
        for x0 in np.arange(-36, 48, 7):
            m.box(x0, x0 + 1.6, -2.4, 2.4, -7.0, -4.4, "wood")
        with m.detail(1):
            for x0, x1, h in ((-20, -8, 7), (30, 44, 7.4), (4, 12, 6.2)):
                m.box(x0, x1, -h, h, 1.0, 5.8, "sail")


CRAFT = {"patrol": patrol, "patrol tan": lambda s: patrol(s, "haze"), "utility": utility, "hovercraft": hovercraft}
