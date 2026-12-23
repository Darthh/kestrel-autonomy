"""The Navy's ships as they lie in the 2024 aerial photo: Naval Base San Diego, North Island and Point Loma. Each is built round
the middle of its waterline, bow to +x, from its class's published sizes."""
import math

import numpy as np

from .aircraft import KINDS, helicopter, hornet
from .kit import Model, circle
from .ships import dish, stripe, write


def plan(aft, fore, half, nose, stern=0.9, z=0.0, tip=0.25):
    """A ship's outline at one height, counter-clockwise from the port quarter's far side: `nose` metres of it narrow to the bow."""
    t = np.linspace(0, 1, 9)
    line = [(aft, half * stern), (aft + (fore - aft) * 0.18, half), *[(fore - nose * (1 - s), max(tip, half * (1 - s ** 1.8))) for s in t]]
    return np.array([(x, -y, z) for x, y in line] + [(x, y, z) for x, y in line[::-1]])


def sides(m, rows, deck, high, material="hull"):
    """The hull from its outlines, with a boot stripe, and a deck on top."""
    m.loft(rows, material, smooth=True)
    m.poly(rows[-1], deck)
    low, up = rows[0], rows[1]
    with m.detail(1):
        grow = np.sign(low[:, 1:2]) * [[0, 0.12, 0]]
        m.loft([low * [1, 1, 0] + grow + [0, 0, -0.9], low * [1, 1, 0] + (up - low) * [1, 1, 0] * 0.25 + grow + [0, 0, 0.8]], "black")
    m.solid(rows[-1][:, :2], -1, high)


def block(m, x0, x1, half, z0, z1, lean=0.12, material="hull", top="flightdeck", nose=0.0):
    """A deckhouse whose sides lean in, as on every ship built since the 1980s."""
    d = (z1 - z0) * lean
    ring = lambda a, b, h, z: np.array([(a, -h, z), (b, -h, z), (b + nose, -h * 0.45, z), (b + nose, h * 0.45, z), (b, h, z), (a, h, z)])
    rows = [ring(x0, x1, half, z0), ring(x0 + d, x1 - d, half - d, z1)]
    m.loft(rows, material)
    m.poly(rows[1], top)
    m.solid(rows[0][:, :2], z0, z1)


def windows(m, x, half, z, high=1.1):
    with m.detail(1):
        m.box(x - 0.1, x + 0.12, -half, half, z, z + high, "canopy")


def number(m, text, x, half, z, high=3.2):
    """The hull number on both bows."""
    with m.detail(1):
        write(m, text, (x - 1.4 * len(text), -half, z), (1, 0, 0), (0, 0, 1), high, "white", 0.15)
        write(m, text, (x + 1.4 * len(text), half, z), (-1, 0, 0), (0, 0, 1), high, "white", 0.15)


def pad(m, x0, x1, half, z):
    """A helicopter's landing spot."""
    with m.detail(1):
        for a, b in (((x0, -half), (x1, -half)), ((x1, -half), (x1, half)), ((x1, half), (x0, half)), ((x0, half), (x0, -half)), ((x0, 0), (x1, 0))):
            stripe(m, a, b, 0.25, z + 0.04, "white")
        c = np.linspace(0, 2 * math.pi, 25)
        r = min(half, (x1 - x0) / 2) * 0.62
        for a, b in zip(c, c[1:]):
            mid = (x0 + x1) / 2
            stripe(m, (mid + r * math.cos(a), r * math.sin(a)), (mid + r * math.cos(b), r * math.sin(b)), 0.25, z + 0.04, "white")


def destroyer(m, text="59"):
    """Arleigh Burke class: 155 m by 20 m."""
    sides(m, [plan(-73, 70, 8.6, 58, z=-1), plan(-74, 73, 9.4, 56, z=3), plan(-75.5, 76, 10, 50, z=6.0), plan(-75.5, 77.5, 10, 46, z=8.6)], "flightdeck", 8.6)
    z = 8.6
    block(m, -46, 36, 9.0, z, z + 5.4, nose=4)
    block(m, 8, 33, 8.2, z + 5.4, z + 12.5, nose=5)
    windows(m, 36.6, 5.4, z + 9.8)
    for f in (-1, 1):  # the four flat radars
        for x, turn in ((30, 45), (11, 135)):
            with m.at(x, f * 7.2, z + 8.8, f * turn), m.detail(1):
                m.poly([(0.9, *p) for p in circle(1.9, 8, start=22.5, end=382.5)], "pale")
    for x in (2, -24):
        block(m, x - 5, x + 5, 3.4, z + 5.4, z + 13.0)
        with m.detail(1):
            for y in (-1.2, 1.2):
                m.tube([(x, y, z + 12.8), (x - 0.4, y, z + 14.4)], 0.7, "black", 8)
    with m.at(17, 0, z + 12.5):  # the raked mast
        for y in (-2.2, 2.2):
            m.beam((3, y, 0), (-5.5, 0, 17), 0.45, 0.45, "hull")
        m.beam((-6, 0, 0), (-5.5, 0, 21), 0.5, 0.5, "hull")
        for h, wide in ((6, 7), (10, 9), (14, 5)):
            m.beam((-2.5 - h * 0.2, -wide / 2, h), (-2.5 - h * 0.2, wide / 2, h), 0.3, 0.3, "hull")
        m.lathe([(0.9, 17), (0.9, 18.6), (0.1, 19.4)], "pale", 10, -5.5, 0)
    m.box(-45.5, -33, -8.4, 8.4, z + 5.4, z + 6.0, "hull", "flightdeck")
    with m.detail(1):
        m.box(-46.4, -45.9, -7.4, -1, z + 0.2, z + 4.8, "steel")
        m.box(-46.4, -45.9, 1, 7.4, z + 0.2, z + 4.8, "steel")
        m.box(41, 48, -3.4, 3.4, z, z + 0.6, "steel")
        for x in np.arange(41.5, 48, 1.3):
            stripe(m, (x, -3.2), (x, 3.2), 0.08, z + 0.63, "black")
        for x, y in ((-30, 0), (38, 0)):  # the close-in gun
            m.box(x - 1, x + 1, y - 1, y + 1, z + 5.4, z + 6.8, "hull")
            m.lathe([(0.8, z + 6.8), (0.8, z + 8.4), (0.1, z + 9.2)], "white", 10, x, y)
        for f in (-1, 1):
            m.rail([(-75, f * 9, z), (-48, f * 9.6, z)], 1.1, "steel", 2.4, 3)
    m.lathe([(2.4, z), (2.2, z + 2.6), (0.6, z + 3.4)], "hull", 10, 54, 0)
    m.tube([(55, 0, z + 2), (62, 0, z + 2.7)], 0.14, "steel", 6)
    pad(m, -73, -49, 7.6, z)
    number(m, text, 56, 6.6, 4.2)
    m.solid([(10, -3), (20, -3), (20, 3), (10, 3)], z + 12, z + 28)


def littoral(m, text="28"):
    """Independence class: a trimaran, 128 m by 31.6 m."""
    centre = [plan(-62, 56, 4.2, 58, z=-1), plan(-62, 60, 5.4, 58, z=3), plan(-62, 64, 8, 58, z=7.4)]
    sides(m, centre, "hull", 7.4)
    for f in (-1, 1):
        with m.at(-34, f * 12.6):
            m.loft([plan(-28, 28, 1.3, 26, z=-1), plan(-28, 28, 2.4, 26, z=5)], "hull")
    deck = plan(-63, 40, 15.4, 62, 0.98, 7.4)
    top = deck + [0, 0, 4.0]
    m.loft([plan(-62, 32, 14.4, 60, 0.98, 4.6), deck, top], "hull")
    m.poly(plan(-62, 32, 14.4, 60, 0.98, 4.6)[::-1], "dark")
    m.poly(top, "flightdeck")
    m.solid(deck[:, :2], 4.6, 11.4)
    z = 11.4
    block(m, -26, 26, 11.4, z, z + 6.4, 0.3, nose=9)
    block(m, -2, 22, 7.4, z + 6.4, z + 10.4, 0.3, nose=4)
    windows(m, 25.2, 3.2, z + 7.4)
    m.beam((4, 0, z + 10), (0, 0, z + 23), 1.0, 1.0, "hull")
    for h, wide in ((15, 6), (18.5, 4)):
        m.beam((2, -wide / 2, z + h), (2, wide / 2, z + h), 0.3, 0.3, "hull")
    m.lathe([(0.2, z + 6.4), (1.7, z + 7.4), (1.7, z + 9), (0.1, z + 10.4)], "pale", 12, -14, 0)
    pad(m, -60, -30, 12, z)
    m.lathe([(1.4, 7.4), (1.2, 9.4), (0.3, 10)], "hull", 10, 50, 0)
    number(m, text, 34, 13.2, 7.2, 3.0)


def dock(m, text="25"):
    """San Antonio class: a dock landing ship, 208 m by 32 m, with two enclosed masts."""
    sides(m, [plan(-98, 90, 14, 52, 0.98, -1), plan(-101, 96, 15.4, 52, 0.98, 6), plan(-104, 104, 15.9, 44, 0.98, 13)], "flightdeck", 13)
    z = 13.0
    block(m, -46, 48, 15.4, z, z + 9.5, 0.16, nose=7)
    block(m, 6, 44, 13.4, z + 9.5, z + 16.5, 0.16, nose=5)
    windows(m, 48.0, 5.4, z + 12.8, 1.4)
    for x, foot in ((22, z + 16.5), (-26, z + 9.5)):
        m.lathe([(4.4, foot), (4.9, foot + 7), (2.4, foot + 19)], "hull", 8, x, 0, smooth=False)
        m.flat(circle(2.4, 8, x, 0), foot + 19, "flightdeck")
        m.solid(circle(4.4, 8, x, 0), foot, foot + 17)
    for x, y in ((-10, 6), (-40, -6)):
        block(m, x - 5, x + 5, 3, z + 9.5, z + 16)
        with m.detail(1):
            m.tube([(x, 0, z + 15.8), (x - 0.6, 0, z + 18)], 1.1, "black", 8)
    with m.detail(1):
        m.box(-104.3, -103.8, -11, 11, 1.2, 11.5, "steel")  # the stern gate
        for f in (-1, 1):
            for x in np.arange(-40, 40, 8):
                m.box(x, x + 2.2, min(f * 15.2, f * 15.5), max(f * 15.2, f * 15.5), z + 1.2, z + 3.4, "dark")
        for x in (-8, 4):
            m.tube([(x - 4, 14.4, z + 5.6), (x + 4, 14.4, z + 5.6)], [0.5, 1.2], "orange", 8)
    pad(m, -100, -76, 11, z)
    pad(m, -73, -50, 11, z)
    number(m, text, 76, 12.6, 6.2, 4.2)


def assault(m, text="6"):
    """America and Wasp class: a flat deck of 257 m by 32 m, the island on the starboard side."""
    sides(m, [plan(-121, 112, 14.5, 62, 0.97, -1), plan(-124, 118, 15.8, 58, 0.97, 7), plan(-126, 124, 16.2, 44, 0.98, 15), plan(-128, 126, 16.4, 20, 0.98, 19.4, 9)], "flightdeck", 19.4)
    z = 19.4
    deck = [(-128.5, -17.5), (110, -17.5), (127, -11), (128.5, 0), (127, 11), (118, 17.5), (-128.5, 17.5)]
    m.prism(deck, z - 0.7, z + 0.3, "hull", "flightdeck", "dark")
    m.solid(deck, 10, z + 0.3)
    z += 0.3
    with m.at(8, -12.2, z):
        block(m, -34, 30, 4.6, 0, 8.0, 0.04, nose=2)
        block(m, -4, 28, 4.2, 8.0, 14.6, 0.04, nose=2)
        block(m, -30, -14, 3.8, 8.0, 15.0, 0.08)
        windows(m, 30.6, 2.6, 10.8, 1.2)
        with m.detail(1):
            for y in (-4.15, 4.15):
                m.box(4, 27, y - 0.08, y + 0.08, 11, 12.2, "canopy")
            for x in (-26, -19):
                m.tube([(x, 0, 14.8), (x - 0.8, 0, 17)], 1.0, "black", 8)
        for x, high in ((12, 16), (-9, 14)):
            for y in (-1.8, 1.8):
                m.beam((x + 1.8, y, 8), (x, 0, 14.6 + high), 0.4, 0.4, "hull")
            m.beam((x - 2.4, 0, 8), (x, 0, 14.6 + high), 0.4, 0.4, "hull")
            for h, wide in ((8, 8), (12, 5)):
                m.beam((x, -wide / 2, 14.6 + h), (x, wide / 2, 14.6 + h), 0.3, 0.3, "hull")
        dish(m, 20, 0, 14.6, 5, 2.4, "steel", 20, 40)
        with m.detail(1):
            write(m, text, (18, 4.7, 3.0), (-1, 0, 0), (0, 0, 1), 4.0, "white", 0.1)
            write(m, text, (14, -4.7, 3.0), (1, 0, 0), (0, 0, 1), 4.0, "white", 0.1)
    with m.detail(1):
        stripe(m, (-126, 5.5), (124, 5.5), 0.5, z + 0.04, "yellow", 9, 4)
        stripe(m, (-126, -6.6), (112, -6.6), 0.3, z + 0.04, "white")
        for x in range(-108, 110, 27):
            c = np.linspace(0, 2 * math.pi, 17)
            for a, b in zip(c, c[1:]):
                stripe(m, (x + 6 * math.cos(a), 5.5 + 6 * math.sin(a)), (x + 6 * math.cos(b), 5.5 + 6 * math.sin(b)), 0.25, z + 0.05, "white")
        for x0, y0, y1 in ((-124, -17.5, -30), (18, 17.5, 30)):  # the lifts, at the deck
            m.box(x0, x0 + 14, min(y0, y1), max(y0, y1), z - 1.2, z - 0.05, "hull", "flightdeck", "dark")
    m.part("helicopter", lambda s: helicopter(s, "gull", 17, 4, 7.6))
    m.part("jet", lambda s: hornet(s, "ghost"))
    for k, (kind, x, y, turn) in enumerate((("helicopter", -100, 10, 172), ("helicopter", -76, 10, 172), ("helicopter", -50, 10, 172), ("jet", 52, 11, 205), ("jet", 64, 11, 205), ("jet", 76, 11, 205), ("helicopter", 100, -8, 15))):
        m.place(kind, x, y, z + 0.05, turn)


def carrier(m, text="70"):
    """Nimitz class: 333 m, the deck 77 m wide with its landing strip 9 degrees off the bow."""
    sides(m, [plan(-152, 146, 17.5, 82, 0.9, -1), plan(-156, 154, 19.6, 76, 0.92, 8), plan(-160, 160, 20.4, 66, 0.95, 15), plan(-162, 163, 21, 40, 0.98, 18.4, 8)], "dark", 18.4)
    z = 19.8
    deck = np.array([(-166, -20), (-150, -29), (-128, -36), (-20, -37), (26, -36), (44, -30), (58, -30), (72, -23), (166, -14.5), (166.5, 10), (92, 21), (76, 32), (52, 38), (-108, 38), (-134, 31), (-166, 21)], float)
    m.prism(deck, z - 1.4, z, "hull", "flightdeck", "dark")
    m.solid(deck, 11, z)
    for x0, x1, y0, y1 in ((-140, -112, 20, 29), (-60, 40, 20, 33), (50, 80, 19, 28), (-120, -60, -30, -20), (0, 40, -31, -20)):
        m.box(x0, x1, y0, y1, 11.5, z - 1.4, "hull", bottom="dark")
    with m.detail(1):
        for x0, y0, y1 in ((-116, -36, -20.4), (-6, -36.5, -20.6), (36, -36, -20.8), (-128, 20.4, 34)):  # the lifts, and the hangar's doors
            y = -20.9 if y0 < 0 else 20.9
            m.faces([[(x0, y, 8.6), (x0 + 22, y, 8.6), (x0 + 22, y, 16.6), (x0, y, 16.6)][::1 if y < 0 else -1]], "black")
            stripe(m, (x0, y0 if y0 < 0 else y1), (x0, y1 if y0 < 0 else y0), 0.3, z + 0.04, "yellow", 1.5, 1)
            stripe(m, (x0 + 22, y0 if y0 < 0 else y1), (x0 + 22, y1 if y0 < 0 else y0), 0.3, z + 0.04, "yellow", 1.5, 1)
        a, b = np.array([-164.0, 0.0]), np.array([64.0, 34.0])
        ahead = (b - a) / np.linalg.norm(b - a)
        side = np.array([-ahead[1], ahead[0]])
        for off in (-12.5, 12.5):
            stripe(m, a + side * off, b + side * min(off, 1), 0.8, z + 0.04, "white")
        stripe(m, a, b, 0.9, z + 0.04, "yellow", 10, 8)
        for u in (52, 64, 76, 88):
            p = a + ahead * u
            m.tube([(*(p - side * 15), z + 0.1), (*(p + side * 15), z + 0.1)], 0.06, "black", 4)
        for p, q in (((62, -8), (164, -7)), ((62, 9), (164, 4)), ((-20, 21), (66, 33)), ((-20, 27), (56, 36.5))):  # four catapults
            stripe(m, p, q, 1.2, z + 0.04, "dark")
            stripe(m, p, q, 0.2, z + 0.06, "black")
        write(m, text, (150, 9, z + 0.05), (0, -1, 0), (1, 0, 0), 11, "white", 0.02)
    with m.at(-38, -29.5, z):  # the island, set well aft
        block(m, -15, 15, 4.6, 0, 9, 0.02)
        block(m, -13, 15, 5.4, 9, 12.4, 0)
        block(m, -11, 14, 5.0, 12.4, 16, 0)
        block(m, -8, 12, 4.4, 16, 20, 0.04)
        with m.detail(1):
            for z0, x0, x1, half in ((10.4, -13, 15, 5.4), (13.6, -11, 14, 5.0), (17.4, -8, 12, 4.3)):
                m.box(x0 - 0.05, x1 + 0.05, -half - 0.05, half + 0.05, z0, z0 + 1.2, "canopy")
            write(m, text, (-2, -4.75, 2.2), (1, 0, 0), (0, 0, 1), 5.4, "white", 0.1)
            write(m, text, (6, 4.75, 2.2), (-1, 0, 0), (0, 0, 1), 5.4, "white", 0.1)
        for y in (-1.6, 1.6):
            m.beam((3, y, 20), (0.5, 0, 38), 0.5, 0.5, "hull")
        m.beam((-3.5, 0, 20), (0.5, 0, 42), 0.6, 0.6, "hull")
        for h, wide in ((26, 10), (31, 8), (36, 5)):
            m.beam((0, -wide / 2, h), (0, wide / 2, h), 0.35, 0.35, "hull")
        dish(m, 7, 0, 20, 7, 3, "steel", 20, 30)
        dish(m, -6, 0, 20, 5, 4, "steel", 10, 200)
        m.solid([(-3, -2), (4, -2), (4, 2), (-3, 2)], 20, 40)
    m.part("jet", lambda s: hornet(s, "ghost"))
    m.part("hawkeye", lambda s: KINDS["hawkeye"](s) if "hawkeye" in KINDS else hornet(s))
    m.part("helicopter", lambda s: helicopter(s, "gull", 17, 4, 7.6))
    for k in range(7):
        m.place("jet", -112 + 11.5 * k + (40 if k > 3 else 0), -29 if k < 4 else -30, z + 0.05, 60)
    for k in range(6):
        m.place("jet", 82 + 12.5 * k, -13 + 0.6 * k, z + 0.05, 62)
    for k in range(5):
        m.place("jet", 84 + 12.5 * k, 13.5 - 1.5 * k, z + 0.05, -70)
    m.place("hawkeye", -148, 14, z + 0.05, -30)
    m.place("helicopter", -140, -19, z + 0.05, 30)
    m.place("helicopter", -66, 30, z + 0.05, 190)


def tanker(m, text="205"):
    """John Lewis class, built at NASSCO: a replenishment oiler, 227 m by 32 m."""
    sides(m, [plan(-108, 98, 14.6, 52, 0.8, -1), plan(-111, 104, 15.8, 50, 0.9, 6), plan(-113.5, 113, 16.1, 44, 0.95, 13.4)], "rust", 13.4)
    z = 13.4
    block(m, -96, -62, 15, z, z + 15, 0.02, "gull", "flightdeck")
    block(m, -88, -66, 9, z + 15, z + 21, 0.05, "gull")
    block(m, 66, 80, 14, z, z + 13, 0.02, "gull", "flightdeck")
    windows(m, 80.1, 11, z + 9.8, 1.4)
    m.loft([np.column_stack([circle(1, 14) * [5 - h, 3.4 - 0.4 * h] + [-76 - h, 0], np.full(14, z + 21 + 8 * h)]) for h in (0, 1)], "gull", smooth=True)
    for x in (-42, -18, 8, 34):  # the masts the hoses hang from
        for f in (-1, 1):
            m.beam((x, f * 9, z), (x, f * 9, z + 17), 1.0, 1.0, "gull")
            m.beam((x, f * 9, z + 16), (x, f * 15.4, z + 13), 0.6, 0.6, "gull")
        m.beam((x, -9, z + 17), (x, 9, z + 17), 0.9, 1.2, "gull")
        m.solid([(x - 1, -10), (x + 1, -10), (x + 1, 10), (x - 1, 10)], z, z + 17)
    m.box(-56, 60, -6, 6, z, z + 2.8, "gull", "steel")
    with m.detail(1):
        for y in (-3.6, -1.2, 1.2, 3.6):
            m.tube([(-56, y, z + 3.2), (60, y, z + 3.2)], 0.3, "steel", 6)
    pad(m, -112, -97.5, 11, z)


def submarine(m, text="768"):
    """Los Angeles class: 110 m by 10 m, most of it under the water."""
    x = np.array([-50, -36, -16, 14, 40, 50, 54.5])
    r = np.array([0.4, 3.0, 4.9, 5.0, 4.7, 3.0, 0.2])
    a = np.linspace(-0.15, math.pi + 0.15, 13)
    rows = [np.column_stack([np.full(13, x0), -r0 * np.cos(a), -2.6 + r0 * np.sin(a)]) for x0, r0 in zip(x, r)]
    m.faces(np.concatenate([np.stack([p[:-1], q[:-1], q[1:], p[1:]], 1)[:, ::-1] for p, q in zip(rows, rows[1:])]), "black", smooth=True)
    sail = lambda h, s: np.array([(12 + 4.6 * s * math.cos(t), 1.3 * s * math.sin(t), h) for t in np.linspace(0, 2 * math.pi, 14, endpoint=False)])
    m.loft([sail(1.6, 1), sail(7.4, 0.95)], "black", smooth=True)
    m.poly(sail(7.4, 0.95), "black")
    for x0, high in ((13, 10.5), (11.4, 12), (10.2, 9.6)):
        m.tube([(x0, 0, 7), (x0, 0, high)], 0.16, "steel", 6)
    m.beam((12, -4.6, 5.2), (12, 4.6, 5.2), 2.0, 0.3, "black")
    m.faces([[(-52, 0.2, -1), (-46, 0.2, -1), (-47, 0.2, 3.2), (-51, 0.2, 3.2)], [(-46, -0.2, -1), (-52, -0.2, -1), (-51, -0.2, 3.2), (-47, -0.2, 3.2)]], "black")
    with m.detail(1):
        m.box(24, 40, -0.8, 0.8, 2.36, 2.5, "dark")
        m.beam((-10, 2.0, 2.2), (-13, 9, 2.2), 1.2, 0.2, "steel")
    m.solid([(-50, -3), (54, -3), (54, 3), (-50, 3)], -1, 2.3)
    m.solid([(7.5, -1.3), (16.6, -1.3), (16.6, 1.3), (7.5, 1.3)], 2, 8)


KIND = {  # what builds it, its length and its beam at the water
    "destroyer": (destroyer, 155, 20), "littoral": (littoral, 128, 31), "dock": (dock, 208, 32), "assault": (assault, 257, 35),
    "carrier": (carrier, 333, 74), "tanker": (tanker, 227, 32), "submarine": (submarine, 110, 10),
}

# Kind, the ship's middle, the way her bow points in degrees from east, and her number. Measured on the photo.
BERTHS = [
    ("carrier", -2438, -295, -23, "70"), ("dock", -2162, -432, -21.5, "22"),
    ("assault", 2810, -2856, 214, "8"), ("dock", 2868, -2914, 214, "18"),
    ("destroyer", 3108, -2936, 214, "73"), ("destroyer", 3152, -2970, 214, "101"), ("littoral", 2944, -3034, 214, "10"), ("destroyer", 2968, -3088, 214, "104"),
    ("dock", 3084, -3224, 212, "23"), ("littoral", 3108, -3284, 212, "12"),
    ("littoral", 3394, -3292, 213, "14"), ("littoral", 3412, -3350, 213, "16"), ("littoral", 3246, -3398, 213, "18"), ("littoral", 3256, -3458, 213, "20"),
    ("dock", 3504, -3488, 214, "20"), ("destroyer", 3566, -3540, 214, "111"), ("dock", 3316, -3640, 214, "27"), ("destroyer", 3358, -3690, 214, "113"),
    ("destroyer", 3686, -3720, 214, "102"), ("destroyer", 3464, -3812, 214, "106"), ("assault", 3514, -3858, 34, "7"),
    ("assault", 3588, -3986, 34, "4"), ("destroyer", 3570, -4094, 214, "108"), ("dock", 3777, -3863, 214, "26"), ("dock", 3816, -3927, 214, "25"),
    ("destroyer", 3664, -4672, 186, "83"), ("destroyer", 3885, -4718, 186, "91"), ("destroyer", 3880, -4650, 186, "100"),
    ("destroyer", 3692, -4915, 184, "88"), ("destroyer", 3692, -4984, 184, "76"), ("destroyer", 3932, -4954, 4, "110"),
    ("destroyer", 3719, -5154, 184, "114"), ("destroyer", 3966, -5122, 184, "115"), ("destroyer", 3968, -5190, 184, "118"), ("assault", 3745, -5226, 184, "2"),
    ("tanker", 2450, -2474, 234, "206"), ("tanker", 2504, -2512, 234, "207"),
    ("submarine", -7130, -2112, 25, "770"), ("submarine", -7084, -2210, 25, "769"),
]


def fleet():
    names = {"carrier": "aircraft carrier", "littoral": "littoral combat ship", "assault": "amphibious assault ship", "dock": "amphibious transport dock", "tanker": "oiler"}
    for kind, x, y, turn, text in BERTHS:
        build, length, beam = KIND[kind]
        a = math.radians(turn)
        ring = np.array([(length / 2, beam / 2), (-length / 2, beam / 2), (-length / 2, -beam / 2), (length / 2, -beam / 2)]) @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]) + (x, y)
        m = Model(f"Navy {names.get(kind, kind)} {text}", "boat", [ring], near=3000)
        with m.at(x, y, 0, turn):
            build(m, text)
        yield m
