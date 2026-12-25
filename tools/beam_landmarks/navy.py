"""The Navy's ships by class: warships and submarines. Each is built round the middle of its waterline, bow to +x and port to +y, from
the class's published sizes and the plan the 2024 aerial photo shows. harbor.py lays them at their berths."""
import math

import numpy as np

from . import kit
from .civic import flag
from .kit import circle
from .ships import DIGITS, dish, stripe  # noqa: F401  wide.py takes stripe from here

kit.MATERIALS.update({
    "haze": (164, 172, 176, kit.PAINT), "hazedark": (118, 126, 131, kit.PAINT), "deckgrey": (92, 98, 101, kit.PAINT), "landing": (74, 79, 83, kit.PAINT), "wornlane": (84, 87, 88, kit.PAINT),
    "aluminium": (172, 176, 176, kit.PAINT), "pontoon": (128, 134, 136, kit.PAINT), "vlsgrid": (166, 170, 168, kit.PAINT), "deckwhite": (198, 200, 198, kit.PAINT), "deckyellow": (196, 156, 40, kit.PAINT),
    "domewhite": (186, 190, 190, kit.PAINT), "rustdeck": (132, 92, 50, kit.PAINT), "lifeboat": (206, 96, 34, kit.PAINT), "aegis": (124, 132, 136, kit.PAINT), "stackblack": (34, 35, 37, kit.PAINT),
})


def hullform(m, line, paint="haze", deck="deckgrey", flare=1.5, boot=1.0, transom=True):
    """A ship's hull from stations, stern to bow: (x, half width and height at the deck's edge, then x and half width at the water).
    Gives back the deck's height at any x, and the half width of the side at any x and height."""
    s = np.array(line, float)

    def ring(z):
        t = np.clip(z / s[:, 2], 0, 1)
        x, h = s[:, 3] + (s[:, 0] - s[:, 3]) * t, s[:, 4] + (s[:, 1] - s[:, 4]) * t ** flare
        up = np.minimum(z, s[:, 2])
        return np.concatenate([np.column_stack([x, -h, up]), np.column_stack([x, h, up])[::-1]])
    top = float(s[:, 2].max())
    low = ring(0.0) - [0, 0, 1.2]
    m.loft([low, ring(boot)], "black", smooth=True, closed=False)
    m.loft([ring(boot), ring(top * 0.4), ring(top * 0.72), ring(top)], paint, smooth=True, closed=False)
    n = len(s)
    edge = ring(top)
    m.faces([[edge[k], edge[k + 1], edge[2 * n - 2 - k], edge[2 * n - 1 - k]] for k in range(n - 1)], deck)
    if transom:
        a, b, c, d = low[0], low[-1], edge[-1], edge[0]
        m.faces([[b, a, d, c]], paint)
    m.solid(np.array([(p[0], p[1]) for p in edge]), -1, float(np.median(s[:, 2])))
    deckz = lambda x: float(np.interp(x, s[:, 0], s[:, 2]))

    def side(x, z):
        r = ring(z)[:n]
        return float(np.interp(x, r[:, 0], -r[:, 1]))
    return deckz, side


def outline(line, z):
    """A house's corners from (x, half width) pairs, aft to fore."""
    return np.array([(x, -h, z) for x, h in line] + [(x, h, z) for x, h in line[::-1]], float)


def house(m, low, high, z0, z1, paint="haze", top="deckgrey", solid=True):
    """A deckhouse whose sides lean in, as on every ship built since the 1980s."""
    a, b = outline(low, z0), outline(high, z1)
    m.loft([a, b], paint)
    m.poly(b, top)
    if solid:
        m.solid(a[:, :2], z0, z1)


def box(m, x0, x1, half, z0, z1, lean=0.1, paint="haze", top="deckgrey", y=0.0):
    d = (z1 - z0) * lean
    with m.at(0, y, 0):
        house(m, [(x0, half), (x1, half)], [(x0 + d, half - d), (x1 - d, half - d)], z0, z1, paint, top, half > 1.5)


def panes(m, line, z0, z1, material="cockpit", out=0.08):
    """A band of windows right round a wheelhouse."""
    with m.detail(1):
        grow = [(x + (out if k == len(line) - 1 else -out if k == 0 else 0), h + out) for k, (x, h) in enumerate(line)]
        m.loft([outline(grow, z0), outline(grow, z1)], material)
        with m.detail(2):
            ring = outline(grow, z0)
            for a, b in zip(ring, np.roll(ring, -1, 0)):
                n = int(np.linalg.norm(b - a) / 1.3)
                for k in range(1, n):
                    p = a + (b - a) * k / n
                    m.beam(p, p + (0, 0, z1 - z0), 0.14, 0.14, "haze")


def mark(m, a, b, wide, deckz, colour="deckwhite", dash=0.0, gap=0.0):
    """A painted line on a deck that may rise towards the bow."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    long = np.linalg.norm(b - a)
    ahead = (b - a) / long
    side = np.array([-ahead[1], ahead[0]]) * wide / 2
    step = dash + gap if dash else 12.0
    quads = []
    for u in np.arange(0, long - 1e-6, step):
        p, q = a + ahead * u, a + ahead * min(long, u + (dash or step))
        quads.append([(*r, deckz(r[0]) + 0.06) for r in (p - side, q - side, q + side, p + side)])
    m.faces(quads, colour)


def ringmark(m, x, y, r, deckz, wide=0.35, colour="deckwhite", n=20):
    a = circle(r - wide / 2, n, x, y)
    b = circle(r + wide / 2, n, x, y)
    m.faces([[(*a[k], deckz(a[k][0]) + 0.06), (*b[k], deckz(b[k][0]) + 0.06), (*b[(k + 1) % n], deckz(b[(k + 1) % n][0]) + 0.06), (*a[(k + 1) % n], deckz(a[(k + 1) % n][0]) + 0.06)] for k in range(n)], colour)


def frame(m, x0, x1, half, deckz, wide=0.4, colour="deckwhite"):
    for a, b in (((x0, -half), (x1, -half)), ((x1, -half), (x1, half)), ((x1, half), (x0, half)), ((x0, half), (x0, -half))):
        mark(m, a, b, wide, deckz, colour)


def numeral(m, text, x, z, high, side, colour="deckwhite"):
    """The hull number on both bows, lying on the flare."""
    k = high / 5
    with m.detail(1):
        for f in (-1, 1):
            quads = []
            for i, c in enumerate(text):
                for x0, y0, x1, y1 in DIGITS[c]:
                    at = [(x - f * (u + 4 * i - 2 * len(text)) * k, z + v * k) for u, v in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
                    quads.append([(p, f * (side(p, q) + 0.07), q) for p, q in at])
            m.faces(quads, colour)


def lines(m, points, high=1.1, every=4.0):
    """Lifelines along a deck's edge: flat strips, for there are kilometres of them."""
    points = np.asarray(points, float)
    quads = []
    for a, b in zip(points, points[1:]):
        long = np.linalg.norm(b - a)
        ahead = (b - a) / max(long, 1e-6) * 0.06
        for k in (1, 2, 3):
            z = np.array([0, 0, high * k / 3])
            quads.append([a + z - (0, 0, 0.03), b + z - (0, 0, 0.03), b + z + (0, 0, 0.03), a + z + (0, 0, 0.03)])
        for k in range(max(1, round(long / every))):
            p = a + (b - a) * k / max(1, round(long / every))
            quads.append([p, p + ahead, p + ahead + (0, 0, high), p + (0, 0, high)])
    with m.detail(2):
        m.faces(quads, "haze")


def dome(m, x, y, z, r, foot=0.8, material="domewhite"):
    """A radome on its pedestal."""
    m.lathe([(r * 0.45, z), (r * 0.45, z + foot), (r * 0.86, z + foot + r * 0.5), (r, z + foot + r), (r * 0.8, z + foot + r * 1.6), (r * 0.36, z + foot + r * 1.94), (0.02, z + foot + r * 2)], material, 10, x, y)


def phalanx(m, x, y, z):
    """The close-in gun under its white dome."""
    with m.detail(1):
        m.box(x - 0.9, x + 0.9, y - 0.9, y + 0.9, z, z + 1.3, "haze")
        m.lathe([(0.62, z + 1.3), (0.62, z + 2.9), (0.4, z + 3.4), (0.02, z + 3.6)], "domewhite", 8, x, y)
        m.tube([(x + 0.5, y, z + 1.5), (x + 2.1, y, z + 1.6)], 0.12, "dark", 5)


def gun(m, x, z, turn=0.0):
    """The five-inch gun."""
    with m.at(x, 0, z, turn):
        house(m, [(-2.6, 1.7), (1.0, 1.9), (2.5, 0.9)], [(-2.0, 1.1), (0.6, 1.2), (1.5, 0.6)], 0.2, 2.7, "haze", "haze", False)
        m.lathe([(2.4, 0), (2.4, 0.25)], "haze", 12)
        m.tube([(1.6, 0, 1.5), (3.2, 0, 1.65), (8.6, 0, 2.1)], [0.32, 0.2, 0.12], "haze", 6)


def cells(m, x0, x1, half, z, rows=4):
    """Hatches of vertical launchers, flush with the deck."""
    m.box(x0, x1, -half, half, z - 0.3, z + 0.35, "vlsgrid")
    with m.detail(1):
        for x in np.linspace(x0, x1, rows + 1):
            m.beam((x, -half, z + 0.37), (x, half, z + 0.37), 0.16, 0.05, "deckgrey")
        for y in np.linspace(-half, half, 5):
            m.beam((x0, y, z + 0.37), (x1, y, z + 0.37), 0.16, 0.05, "deckgrey")


def rafts(m, x0, x1, y, z, every=1.7):
    """White life-raft canisters in their racks."""
    with m.detail(1):
        for x in np.arange(x0, x1, every):
            m.tube([(x, y, z + 0.6), (x + 1.35, y, z + 0.6)], 0.36, "domewhite", 6, True)


def ribboat(m, x, y, z, turn=0.0, colour="hazedark"):
    """A rigid inflatable in its cradle."""
    with m.at(x, y, z, turn), m.detail(1):
        rows = [np.array([(-3.4, -h, q), (1.8, -h, q), (3.4, -0.3, q + 0.3), (3.4, 0.3, q + 0.3), (1.8, h, q), (-3.4, h, q)]) for h, q in ((0.7, 0.5), (1.25, 1.2))]
        m.loft(rows, colour)
        m.poly(rows[1], "deckgrey")
        m.box(-1.0, 0.3, -0.5, 0.5, 1.2, 2.1, "haze")


def stacks(m, spots, z, r=0.85, high=1.5):
    """Black mouths of the gas turbines' exhausts."""
    for x, y in spots:
        m.lathe([(r, z - 0.2), (r * 0.94, z + high)], "stackblack", 8, x, y)
        m.poly([(x + r * 0.9 * math.cos(t), y + r * 0.9 * math.sin(t), z + high - 0.15) for t in np.linspace(0, 2 * math.pi, 8, endpoint=False)], "black")


def mast(m, x, z, high, rake, yards, legs=2.2, thick=0.42):
    """A raked tripod with yards, radars and aerials."""
    top = np.array([x - rake, 0, z + high])
    m.beam((x, 0, z), top, thick * 1.5, thick * 1.5, "haze")
    for f in (-1, 1):
        m.beam((x + legs * 1.8, f * legs, z), (x - rake * 0.62, 0, z + high * 0.62), thick, thick, "haze")
    for share, wide in yards:
        c = np.array([x - rake * share, 0, z + high * share])
        m.beam(c - (0, wide / 2, 0), c + (0, wide / 2, 0), 0.32, 0.32, "haze")
        with m.detail(1):
            for v in (-0.5, -0.28, 0.28, 0.5):
                m.beam(c + (0, wide * v, 0), c + (0, wide * v, 1.6), 0.12, 0.12, "haze")
            m.box(c[0] - 1.0, c[0] + 1.0, -1.1, 1.1, c[2] - 0.2, c[2], "hazedark")
    with m.detail(1):
        m.lathe([(0.7, top[2]), (0.7, top[2] + 1.3), (0.1, top[2] + 1.8)], "domewhite", 8, top[0], 0)
        m.beam((top[0], 0, top[2] + 1.6), (top[0], 0, top[2] + 4.5), 0.08, 0.08, "haze")


def panel(m, x, y, z, turn, r=1.95, lean=14.0):
    """One flat face of the Aegis radar: an octagon that looks out and a little up."""
    with m.at(x, y, z, turn, lean), m.detail(1):
        m.poly([(0.12, *p) for p in circle(r, 8, start=22.5, end=382.5)], "aegis")
        m.poly([(0.08, *p) for p in circle(r * 1.12, 8, start=22.5, end=382.5)], "deckwhite")


def fittings(m, spots, deckz):
    """Hatches, bitts and vents that keep a deck from looking bare."""
    with m.detail(2):
        for k, (x, y) in enumerate(spots):
            z = deckz(x)
            if k % 3 == 0:
                m.box(x - 0.6, x + 0.6, y - 0.5, y + 0.5, z, z + 0.5, "haze")
            elif k % 3 == 1:
                for f in (-0.5, 0.5):
                    m.lathe([(0.2, z), (0.2, z + 0.6)], "hazedark", 6, x + f, y)
            else:
                m.lathe([(0.25, z), (0.25, z + 0.9), (0.45, z + 1.0), (0.02, z + 1.2)], "haze", 6, x, y)


def anchors(m, x, z, side):
    with m.detail(1):
        for f in (-1, 1):
            y = f * (side(x, z) + 0.25)
            m.beam((x, y, z + 0.9), (x - 0.3, y, z - 0.8), 0.3, 0.35, "dark")
            m.beam((x - 1.0, y, z - 0.7), (x + 0.6, y, z - 0.9), 0.35, 0.5, "dark")


def colours(m, stern, bow, z0, z1):
    """The ensign at the stern and the jack at the bow, which ships fly in port."""
    with m.detail(1):
        m.beam((stern, 0, z0), (stern - 0.8, 0, z0 + 5.5), 0.1, 0.1, "haze")
        flag(m, stern - 0.8, 0, z0 + 5.4, 1.5)
        m.beam((bow, 0, z1), (bow + 0.4, 0, z1 + 4), 0.1, 0.1, "haze")


BURKE = [(-77.5, 7.2, 6.2, -74, 6.2), (-60, 8.6, 6.2, -58, 7.6), (-53, 9.2, 6.3, -50, 8.2), (-44, 9.7, 7.2, -42, 8.6), (-10, 10.1, 7.5, -10, 9.2), (22, 10.1, 8.2, 18, 9.0), (40, 9.3, 9.2, 35, 7.3), (54, 7.4, 10.1, 47, 5.2), (66, 4.4, 10.9, 57.5, 2.8),
         (73, 2.1, 11.4, 64, 1.2), (77.7, 0.25, 11.8, 69, 0.15)]


def destroyer(m, text="59", tent=False):
    """Arleigh Burke class, 155 m by 20 m: the flight deck and hangars aft, two pairs of funnels, and the eight-sided bridge with its flat radars."""
    deckz, side = hullform(m, BURKE)
    house(m, [(-53, 9.2), (-30, 9.8)], [(-52.4, 8.5), (-30, 8.9)], 6.2, 12.4)
    m.box(-46, -35.5, -4.2, 4.2, 12.4, 12.9, "haze", "deckgrey")
    cells(m, -45, -36.5, 3.7, 13.0, 8)
    house(m, [(-30, 8.0), (12, 8.0)], [(-30, 7.4), (12, 7.4)], 7.2, 10.4)
    box(m, -29, -4.5, 4.3, 10.4, 17.4, 0.13)
    box(m, 1.5, 13.5, 4.2, 10.4, 18.4, 0.11)
    stacks(m, [(-8.2, -1.35), (-8.2, 1.35), (-12.4, -1.35), (-12.4, 1.35)], 17.4)
    stacks(m, [(4.6, -1.35), (4.6, 1.35), (8.6, -1.35), (8.6, 1.35)], 18.4)
    house(m, [(11.5, 6.0), (16, 9.8), (29, 9.8), (35.5, 4.4)], [(13.4, 5.0), (17.2, 8.0), (27.8, 8.0), (33.2, 3.6)], 8.0, 17.8)
    low, high = [(18.5, 6.4), (28.2, 6.4), (32.2, 3.4)], [(18.9, 6.0), (27.9, 6.0), (31.7, 3.2)]
    house(m, low, high, 17.8, 20.8)
    panes(m, [(18.6, 6.3), (28.1, 6.3), (32.05, 3.35)], 19.0, 20.1)
    for f in (-1, 1):
        panel(m, 31.7, f * 6.6, 13.4, f * 40)
        panel(m, 13.9, f * 7.0, 13.4, f * 131)
    mast(m, 21, 20.8, 21, 6.0, ((0.42, 9), (0.62, 12), (0.82, 6)))
    for x, y, z, r in ((23.5, -7.0, 17.8, 1.2), (23.5, 7.0, 17.8, 1.2), (-27, 5.6, 10.4, 1.2), (-27, -5.6, 10.4, 1.0)):
        dome(m, x, y, z, r)
    with m.detail(1):
        for x, z in ((27.5, 20.8), (-2.2, 14.0), (-31.5, 13.4)):  # the illuminators that guide its missiles
            m.box(x - 0.6, x + 0.6, -0.6, 0.6, z - 1, z + 1.2, "haze")
            m.lathe([(0.1, z + 1.1), (1.05, z + 1.6), (1.1, z + 1.8)], "domewhite", 10, x, 0)
        for f in (-1, 1):  # the hangars' doors, and the row of vents on the funnels
            m.box(-53.2, -52.7, min(f * 1.4, f * 6.8), max(f * 1.4, f * 6.8), 6.4, 11.4, "vlsgrid")
            for x in (-27, -23, -19, 3.2):
                m.box(x, x + 2.6, min(f * 3.0, f * 4.05), max(f * 3.0, f * 4.05), 12.0, 14.6, "hazedark")
            for x in np.arange(-24, 10, 6.5):
                m.box(x, x + 0.9, min(f * 7.5, f * 7.98), max(f * 7.5, f * 7.98), 7.6, 9.6, "hazedark")
            m.box(-24, 8, min(f * 7.9, f * 9.7), max(f * 7.9, f * 9.7), 7.4, 7.5, "deckgrey")
        for x in (-42, -26, -14, 4):
            for f in (-1, 1):
                m.box(x, x + 1.0, f * 0.8 - 0.4, f * 0.8 + 0.4, 12.4 if x < -30 else 10.4, 13.3 if x < -30 else 11.4, "hazedark")
        m.beam((-1.5, -5, 10.4), (-1.5, -9.6, 14), 0.4, 0.4, "haze")
    phalanx(m, -49.5, 0, 12.4)
    rafts(m, -28, -10, -8.9, 7.4)
    rafts(m, 2, 9, 8.9, 7.5)
    ribboat(m, -1.5, -7.0, 10.4, 180)
    ribboat(m, -1.5, -4.2, 10.4, 180)
    cells(m, 38.4, 44, 3.6, 9.45, 4)
    gun(m, 49, 9.8)
    with m.detail(1):
        frame(m, 52.5, 62, 5.0, deckz)
        mark(m, (57.2, -6.4), (57.2, 6.4), 0.4, deckz)
        frame(m, -75.4, -58.5, 6.3, deckz)
        mark(m, (-76.5, 0), (-53.5, 0), 0.4, deckz)
        mark(m, (-71, -6.3), (-71, 6.3), 0.4, deckz)
        ringmark(m, -67, 0, 3.4, deckz, 0.45)
        mark(m, (64, -0.8), (74, -0.3), 0.3, deckz, "dark")
        mark(m, (64, 0.8), (74, 0.3), 0.3, deckz, "dark")
        for f in (-1, 1):  # nets folded round the flight deck
            m.beam((-76.5, f * 7.5, 6.1), (-54, f * 9.3, 6.2), 0.7, 0.14, "vlsgrid")
    anchors(m, 63, 7.8, side)
    numeral(m, text, 57, 5.6, 3.0, side)
    fittings(m, [(66, 1.6), (67, -1.6), (70, 0), (48, 6.5), (44, -7), (37, 7.5), (-56, 5), (-56, -6), (-34, 6), (-40, -6.4)], deckz)
    for f in (-1, 1):
        lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in BURKE[4:]])
    colours(m, -77, 77, 6.2, 11.8)
    if tent:  # white plastic round a job of work
        m.box(-34, -26, -6.5, 6.5, 12.4, 17, "sail")


TICO = [(-86, 7.0, 7.2, -83, 6.0), (-70, 7.9, 7.2, -67, 6.8), (-50, 8.4, 7.4, -48, 7.8), (-10, 8.5, 7.8, -8, 8.2), (30, 8.4, 8.2, 24, 7.4), (45, 7.8, 9.0, 38, 6.0), (60, 6.2, 9.8, 50, 3.6), (66, 5.4, 10.2, 56, 2.5), (74, 3.6, 11.4, 63, 1.4), (82, 1.5, 12.2, 70, 0.6), (86.5, 0.3, 12.6, 75, 0.15)]


def cruiser(m, text="54"):
    """Ticonderoga class, 173 m by 17 m: two tall slab-sided deckhouses, each with its funnels and mast, and a gun at either end."""
    deckz, side = hullform(m, TICO)
    box(m, -53, 38, 8.2, 7.6, 10.2, 0.02)
    cells(m, -66, -57.4, 3.7, 7.6, 8)
    house(m, [(-29, 8.1), (0, 8.1)], [(-28, 7.5), (-1, 7.5)], 10.2, 16.0)
    house(m, [(-27, 6.4), (-3, 6.4)], [(-26, 5.8), (-4, 5.8)], 16.0, 19.6)
    house(m, [(8, 8.1), (37.5, 8.1)], [(9, 7.6), (36.6, 7.6)], 10.2, 19.4)
    house(m, [(20, 6.9), (36.4, 6.9)], [(20.6, 6.5), (35.8, 6.5)], 19.4, 23.0)
    panes(m, [(24, 6.85), (36.3, 6.85)], 20.9, 22.1)
    for x0, x1, z in ((-21, -9, 19.6), (10, 19, 19.4)):
        for y in (-3.0, 3.0):
            with m.at(0, y, 0):
                box(m, x0, x1, 2.3, z, z + 5.0, 0.08, "haze")
        stacks(m, [(x, y) for x in (x0 + 3.5, x1 - 3.0) for y in (-3.0, 3.0)], z + 5.0, 1.0, 1.3)
    panel(m, 37.2, 0, 15.2, 0, 2.0, 4)
    panel(m, 28, -7.95, 15.2, -90, 2.0, 4)
    panel(m, -28.6, 0, 14.6, 180, 1.9, 4)
    panel(m, -14, 7.9, 13.4, 90, 2.0, 4)
    mast(m, 5, 16.0, 26, 1.2, ((0.45, 8), (0.65, 11), (0.85, 5)), 2.4)
    mast(m, 24, 23.0, 21, 1.0, ((0.4, 7), (0.65, 10), (0.85, 5)), 2.2)
    dish(m, 4.2, 0, 33.5, 7.2, 3.6, "haze", 20, 60)
    for x, y, z, r in ((-25, 5.0, 19.6, 1.5), (-25, -5.0, 19.6, 1.3), (32, 5.2, 23.0, 1.1), (32, -5.2, 23, 1.1), (-2.5, 4.4, 19.6, 1.0)):
        dome(m, x, y, z, r)
    with m.detail(1):
        for x, z in ((29, 23.0), (22, 23.0), (-24, 19.6), (-6, 19.6)):
            m.box(x - 0.6, x + 0.6, -0.6, 0.6, z, z + 1.2, "haze")
            m.lathe([(0.1, z + 1.1), (1.05, z + 1.6), (1.1, z + 1.8)], "domewhite", 10, x, 0)
        m.box(-29.3, -28.7, -5.6, 5.6, 10.4, 15.2, "vlsgrid")
        for f in (-1, 1):
            for x in np.arange(-26, 36, 5.2):
                if not 0 < x < 8:
                    m.box(x, x + 1.4, min(f * 7.9, f * 8.12), max(f * 7.9, f * 8.12), 11.2, 13.0, "hazedark")
            m.box(66, 86, min(f * 0.3, f * 0.5), max(f * 0.3, f * 0.5), 12, 12.1, "haze")
            for a, b in zip(TICO[7:], TICO[8:]):  # the bulwark that keeps spray off the bow
                m.faces([[(a[0], f * a[1], a[2]), (b[0], f * b[1], b[2]), (b[0], f * b[1] * 1.04, b[2] + 1.1), (a[0], f * a[1] * 1.04, a[2] + 1.1)]], "haze")
    phalanx(m, -4.5, -7.0, 16)
    phalanx(m, -4.5, 7.0, 16)
    rafts(m, 9, 20, -8.4, 10.2)
    rafts(m, -22, -10, 8.4, 10.2)
    ribboat(m, 3.8, -6.0, 10.2)
    ribboat(m, 3.8, 6.0, 10.2)
    cells(m, 38.8, 47.2, 3.7, 9.0, 8)
    gun(m, 54, 9.6)
    gun(m, -73, 7.4, 180)
    raised = lambda x: 10.2 if -53 < x < 38 else deckz(x)
    with m.detail(1):
        frame(m, -51.4, -34.4, 6.6, raised)
        mark(m, (-52.4, 0), (-29.6, 0), 0.4, raised)
        mark(m, (-47, -6.6), (-47, 6.6), 0.35, raised)
        ringmark(m, -42, 0, 3.2, raised, 0.45)
        frame(m, 59.4, 65.4, 3.0, deckz)
        frame(m, -82, -76.5, 3.0, deckz)
        for f in (-1, 1):
            m.box(-85, -81, min(f * 4.2, f * 6.2), max(f * 4.2, f * 6.2), 7.2, 9.0, "haze")
    anchors(m, 72, 8.8, side)
    numeral(m, text, 63, 6.0, 3.0, side)
    fittings(m, [(68, 1.6), (69, -2), (74, 0), (50, 5), (57, -5), (-54, 6.6), (-69, -5.4), (-79, 5), (-84, -2)], deckz)
    for f in (-1, 1):
        lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in TICO[:3]])
        lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in TICO[4:8]])
    colours(m, -86, 86, 7.2, 12.6)


ZUM = [(-91, 9.4, 8.6, -91, 11.2), (-60, 9.6, 8.6, -60, 12.2), (-10, 9.6, 8.6, -10, 12.3), (25, 8.4, 8.6, 25, 11.0), (45, 6.2, 8.6, 48, 8.2), (60, 4.2, 8.6, 66, 5.0), (72, 2.3, 8.4, 80, 2.4), (81, 0.5, 8.0, 91.5, 0.25)]


def stealth(m, text="1002"):
    """Zumwalt class, 186 m by 25 m: sides that lean inwards from the water, a bow that leans back, and one smooth deckhouse."""
    deckz, side = hullform(m, ZUM, "haze", "hazedark", 1.0, 0.8)
    low = [(-47, 9.0), (8, 9.2), (18, 3.0)]
    mid = [(-46, 7.6), (6.4, 7.7), (14.5, 2.4)]
    high = [(-28, 5.0), (0.5, 5.0), (5.5, 1.6)]
    house(m, low, mid, 8.6, 15.4, "haze", "hazedark")
    house(m, [(-30, 7.55), (6.2, 7.6), (14.0, 2.3)], high, 15.4, 27.2, "aluminium", "domewhite")
    with m.detail(1):
        m.box(-47.4, -46.5, -6.4, 6.4, 8.8, 14.4, "vlsgrid")
        panes(m, [(-10, 6.95), (4.9, 7.0), (11.6, 2.1)], 17.6, 18.6)
        m.lathe([(2.2, 27.2), (2.2, 27.8), (0.1, 28.8)], "domewhite", 12, -12, 0)
        for x in (-22, -3):
            m.box(x - 2.2, x + 2.2, -3, 3, 27.2, 27.7, "stackblack")
        for f in (-1, 1):
            panel(m, 9.4, f * 4.6, 21.5, f * 52, 1.8, 24)
            for x in (-34, -41):
                m.box(x, x + 4.5, min(f * 1.6, f * 5.6), max(f * 1.6, f * 5.6), 15.4, 15.8, "vlsgrid")
        for x in (21, 46):  # the two guns under their folded shields
            house(m, [(x, 2.3), (x + 9, 2.6), (x + 14, 0.7)], [(x + 1.4, 1.2), (x + 8, 1.4), (x + 12, 0.3)], 8.6, 11.6, "domewhite", "domewhite", False)
        frame(m, -87, -52, 7.8, deckz)
        mark(m, (-88, 0), (-48, 0), 0.4, deckz)
        mark(m, (-80, -7.8), (-80, 7.8), 0.4, deckz)
        ringmark(m, -61, 0, 3.6, deckz, 0.45)
        for f in (-1, 1):
            for x in np.arange(-42, 14, 8):
                m.box(x, x + 2.4, min(f * 9.35, f * 9.62), max(f * 9.35, f * 9.62), 8.7, 8.95, "vlsgrid")
    numeral(m, text, 52, 3.4, 2.6, side)
    colours(m, -91, 78, 8.6, 8.6)


def littoral(m, text="28", covered=False):
    """Independence class, 128 m by 31.6 m: a slender middle hull with an outrigger each side, all under one wide deck."""
    centre = [(-60, 4.6, 6.0, -60, 3.8), (-20, 6.0, 6.0, -20, 4.8), (18, 5.6, 8.4, 16, 4.0), (35, 3.6, 8.7, 32, 2.6), (50, 1.9, 9.0, 45, 1.4), (66, 0.5, 9.4, 56, 0.2)]
    deckz, side = hullform(m, centre, "aluminium", "deckgrey", 1.2, 0.6)
    for f in (-1, 1):
        with m.at(-34, f * 12.8):
            hullform(m, [(-28, 1.9, 5.4, -28, 1.2), (6, 2.0, 5.4, 6, 1.3), (22, 1.2, 5.4, 20, 0.6), (32, 0.3, 5.4, 28, 0.1)], "aluminium", "deckgrey", 1.0, 0.6)
    wide = [(-63, 13.4), (-61.5, 14.8), (2.5, 15.3), (17.5, 5.7)]
    low = [(-61, 12.6), (-60, 13.8), (1, 14.0), (15, 5.0)]
    m.loft([outline(low, 4.4), outline(wide, 7.6), outline(wide, 10.2)], "aluminium")
    m.poly(outline(low, 4.4)[::-1], "dark")
    m.poly(outline(wide, 10.2), "deckgrey")
    m.solid(outline(wide, 0)[:, :2], 4.4, 10.2)
    house(m, [(-18, 14.0), (1.5, 14.6), (16.5, 5.2)], [(-17.4, 9.8), (-0.5, 10.4), (11.5, 4.0)], 10.2, 15.0, "aluminium")
    house(m, [(-9, 7.6), (3, 8.0), (11, 3.6)], [(-7.6, 5.4), (2, 5.8), (8.6, 2.8)], 15.0, 19.4, "aluminium", "vlsgrid")
    panes(m, [(-2, 6.95), (2.6, 7.25), (10.2, 3.4)], 16.5, 17.7)
    m.lathe([(4.6, 15.02), (4.6, 15.1)], "landing", 16, -12.6, 0)
    phalanx(m, -13, 0, 15.0)
    house(m, [(0.5, 2.0), (5.5, 1.6)], [(2.6, 0.5), (3.8, 0.4)], 19.4, 33.0, "aluminium", "deckgrey")
    for z, w in ((25.5, 6.5), (29.5, 4.5)):
        m.beam((3, -w / 2, z), (3, w / 2, z), 0.3, 0.3, "aluminium")
    with m.detail(1):
        for x in (-5.4, -3.6):
            for y in (-1.2, 1.2):
                m.lathe([(0.62, 19.3), (0.62, 20.0)], "stackblack", 8, x, y)
        for f in (-1, 1):
            dome(m, 6.0, f * 5.0, 15.0, 0.95)
            m.box(-18.3, -17.8, min(f * 0.8, f * 7.0), max(f * 0.8, f * 7.0), 10.4, 14.4, "vlsgrid")
            ribs = np.linspace(-56, -4, 9)
            for x in ribs:
                m.box(x, x + 1.8, min(f * 14.7, f * 15.05), max(f * 14.7, f * 15.05), 8.0, 9.4, "hazedark")
        if covered:
            m.box(-62, -20, -14, 14, 10.2, 11.6, "sail")
        else:
            m.faces([[(-62.4, -13.4, 10.24), (-18.4, -13.8, 10.24), (-18.4, 13.8, 10.24), (-62.4, 13.4, 10.24)]], "landing")
            up = lambda x: 10.25
            frame(m, -60.4, -25.4, 9.8, up)
            mark(m, (-61.5, 0), (-18.5, 0), 0.45, up)
            mark(m, (-48, -11.5), (-48, 11.5), 0.45, up)
            ringmark(m, -38.6, 0, 3.6, up, 0.5)
            for a, b in (((-31.5, -12), (-31.5, -2)), ((-31.5, -7), (-26, -3)), ((-46, 12), (-41, 6))):
                mark(m, a, b, 0.45, up)
        m.box(24, 31, -1.6, 1.6, 8.5, 9.6, "vlsgrid")
        m.lathe([(1.4, 8.7), (1.3, 10.3), (0.5, 11.1), (0.05, 11.2)], "aluminium", 10, 41, 0)
        m.tube([(41.6, 0, 10.3), (45, 0, 10.7)], 0.1, "dark", 5)
        m.box(19, 22, -2.4, 2.4, 8.4, 10.0, "aluminium")
    numeral(m, text, 30, 4.4, 2.6, side)
    lines(m, [(20, 5.0, 8.4), (35, 3.4, 8.7), (50, 1.8, 9.0)])
    lines(m, [(20, -5.0, 8.4), (35, -3.4, 8.7), (50, -1.8, 9.0)])
    colours(m, -62.5, 65, 10.2, 9.4)


def transport(m, text="25", work=False):
    """San Antonio class, 208 m by 32 m: a flight deck for two Ospreys, a slab-sided house, and two enclosed eight-sided masts."""
    line = [(-104, 15.6, 13.6, -101, 14.2), (-60, 15.9, 13.6, -58, 15.2), (10, 15.9, 13.8, 8, 15.4), (50, 15.6, 14.2, 44, 13.4), (68, 14.0, 14.6, 60, 9.6), (84, 9.6, 15.2, 74, 5.0), (96, 5.0, 15.8, 84, 2.0), (106.5, 0.6, 16.4, 94, 0.3)]
    deckz, side = hullform(m, line, flare=1.7)
    house(m, [(-38, 15.5), (3, 15.5)], [(-37.4, 14.4), (2.4, 14.4)], 13.6, 22.6)
    house(m, [(3, 15.3), (20, 15.3)], [(3, 14.6), (20, 14.6)], 13.6, 17.4)
    house(m, [(20, 15.5), (58, 15.5), (66, 12.0)], [(20.8, 14.2), (57, 14.2), (63.6, 10.8)], 13.8, 24.6)
    house(m, [(46, 14.6), (56.6, 14.6), (63.2, 10.6)], [(46.8, 13.8), (56, 13.8), (61.8, 10.0)], 24.6, 28.2)
    panes(m, [(47, 14.35), (56.6, 14.35), (62.8, 10.45)], 26.0, 27.3)
    for x, z, y in ((-8, 22.6, 0), (50, 28.2, 0)):
        rings = [np.array([(x + r * math.cos(t) * 1.15, y + r * math.sin(t), q) for t in np.linspace(math.pi / 8, 2 * math.pi + math.pi / 8, 8, endpoint=False)]) for r, q in ((5.0, z), (5.3, z + 7), (3.4, z + 14.5), (1.5, z + 17))]
        m.loft(rings, "haze")
        m.poly(rings[-1], "deckgrey")
        m.solid(circle(4.6, 8, x, y), z, z + 15)
        with m.detail(1):
            m.beam((x, 0, z + 17), (x, 0, z + 21), 0.18, 0.18, "haze")
            m.loft([rings[1] * [1, 1, 1] + [0, 0, 0.4], rings[1] + [0, 0, 1.0]], "hazedark")
    for x, y, high in ((-24, 9.5, 27.4), (12.5, -9.5, 27.4)):  # the funnels, one to port aft and one to starboard forward
        with m.at(0, y, 0):
            box(m, x - 5, x + 5, 3.2, 22.6 if x < 0 else 17.4, high, 0.07)
        stacks(m, [(x + d, y) for d in (-2.4, 0, 2.4)], high, 0.75, 1.4)
    for x, y, z, r in ((33, 0, 24.6, 2.0), (42, -8.6, 24.6, 1.5), (30, 9, 24.6, 1.2), (-31, -9, 22.6, 1.3), (57, 8.0, 28.2, 1.0)):
        dome(m, x, y, z, r)
    with m.detail(1):
        m.box(36, 45, -2.2, 2.2, 24.6, 26.6, "haze")
        m.box(-38.3, -37.6, -11, 11, 13.8, 21.2, "vlsgrid")  # the hangar's doors
        for y in (-7.4, -3.7, 0, 3.7, 7.4):
            m.beam((-38.35, y, 13.8), (-38.35, y, 21.2), 0.15, 0.15, "hazedark")
        m.box(-104.4, -103.8, -10.5, 10.5, 1.0, 12.4, "hazedark")  # the stern gate
        m.box(-108.5, -104, -11.5, 11.5, 2.0, 3.0, "haze", "deckgrey")
        for f in (-1, 1):
            for x in np.arange(-33, 58, 7.6):
                m.box(x, x + 1.5, min(f * 15.0, f * 15.55), max(f * 15.0, f * 15.55), 15.4, 17.2, "hazedark")
            m.beam((-101.5, f * 16.1, 13.5), (-39, f * 16.3, 13.5), 1.1, 0.16, "vlsgrid")
        for x, y, t in ((8, -4, 0), (8, 1, 0), (15, 5, 0)):
            ribboat(m, x, y, 17.4, t)
        m.beam((14, 10, 17.4), (14, 10, 23), 1.1, 1.1, "haze")  # the boat crane
        m.beam((14, 10, 22.6), (5.5, -6, 24.4), 0.8, 1.0, "haze")
        frame(m, -101, -40, 13.4, deckz)
        for x0, x1 in ((-101, -72), (-66, -40)):
            mark(m, (x0, -13.4), (x1, 13.4), 0.45, deckz)
            mark(m, (x0, 13.4), (x1, -13.4), 0.45, deckz)
        for x in (-86.5, -52.5):
            ringmark(m, x, 0, 3.6, deckz, 0.5)
        for x in (-92, -83, -61, -51):
            mark(m, (x, -13.4), (x, 13.4), 0.4, deckz)
        m.box(90, 92, -3, 3, 15.4, 16.4, "haze")
        for f in (-1, 1):
            m.lathe([(0.9, 15.3), (0.9, 16.6)], "hazedark", 8, 86, f * 3)
    anchors(m, 90, 11.4, side)
    numeral(m, text, 78, 6.6, 4.6, side)
    fittings(m, [(72, 6), (75, -7), (80, 5), (84, -3), (94, 2), (98, -1), (-30, 11), (-20, -11), (-12, 11), (26, -12), (36, 11), (44, 12)], lambda x: 22.6 if x < 3 else 24.6 if x < 60 else deckz(x))
    for f in (-1, 1):
        lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in line[4:]])
    colours(m, -103, 105, 13.6, 16.4)
    if work:  # scaffolding under white plastic round the after mast
        m.lathe([(8.5, 22.6), (8.5, 34), (6.0, 41)], "sail", 8, -4, 1, smooth=False)
        m.box(8, 28, -15.5, 15, 24.4, 27.5, "sail")


def landing(m, text="45", deck="deckgrey", work=False):
    """Whidbey Island and Harpers Ferry class, 186 m by 26 m: a flight deck over the open dock, two big cranes and a tall bridge forward."""
    line = [(-93, 12.4, 12.6, -90, 11.2), (-60, 12.8, 12.6, -58, 12.2), (0, 12.8, 12.6, 0, 12.4), (40, 12.8, 12.8, 34, 11.2), (62, 11.4, 13.4, 52, 7.4), (76, 7.4, 14.2, 64, 3.6), (86, 3.8, 15.0, 72, 1.5), (93, 0.5, 15.6, 80, 0.25)]
    deckz, side = hullform(m, line, deck="deckgrey", flare=1.6)
    m.faces([[(-92, -12, 12.68), (-33, -12.3, 12.68), (-33, 12.3, 12.68), (-92, 12, 12.68)]], deck)
    house(m, [(8, 12.6), (61, 12.6)], [(8.6, 12.0), (60, 12.0)], 12.6, 19.0)
    house(m, [(22, 12.2), (60.4, 12.2)], [(23, 11.4), (59, 11.4)], 19.0, 25.0)
    house(m, [(46, 11.0), (59, 11.0)], [(46.8, 10.4), (58, 10.4)], 25.0, 28.4)
    panes(m, [(47, 10.9), (58.9, 10.9)], 26.3, 27.5)
    for x, y in ((14, 8.2), (27, -8.2)):
        z = 19.0 if x < 20 else 25.0
        with m.at(0, y, 0):
            box(m, x - 5.5, x + 5.5, 2.8, z, 29.5, 0.05)
        stacks(m, [(x + d, y) for d in (-2.6, 0, 2.6)], 29.5, 0.8, 1.5)
    mast(m, 38, 25.0, 22, 0.8, ((0.4, 9), (0.65, 12), (0.85, 6)), 2.4)
    dish(m, 37.4, 0, 39.6, 6.4, 3.0, "haze", 20, 30)
    for x, y, z, r in ((33.5, 1.5, 25.0, 1.9), (51, -7, 28.4, 1.1), (51, 7, 28.4, 1.1), (24.5, 7, 25, 1.2)):
        dome(m, x, y, z, r)
    # The dock's open top between the flight deck and the house, with its boats and cranes.
    m.faces([[(-19, -7.4, 12.72), (2, -7.4, 12.72), (2, 7.4, 12.72), (-19, 7.4, 12.72)]], "black")
    for y, x0, tip in ((-9.6, -22, (-6, 5.5)), (9.2, 4, (-17, 7.5))):
        m.lathe([(1.7, 12.6), (1.5, 18.6)], "haze", 8, x0, y)
        m.box(x0 - 2.4, x0 + 2.4, y - 2, y + 2, 18.6, 21.4, "haze")
        for f in (-0.9, 0.9):
            m.beam((x0, y + f, 20), (*tip, 22.5), 0.45, 0.8, "haze")
        with m.detail(1):
            for t in np.linspace(0.12, 0.9, 7):
                p = np.array([x0, y, 20.0]) + (np.array([*tip, 22.5]) - [x0, y, 20.0]) * t
                m.beam(p - (0, 0.9 * (1 - t), 0), p + (0.8, 0.9 * (1 - t), 0), 0.15, 0.15, "haze")
    with m.detail(1):
        m.box(-93.4, -92.9, -7.8, 7.8, 0.6, 9.6, "hazedark")
        for f in (-1, 1):
            for x in np.arange(-84, 58, 9.0):
                m.box(x, x + 1.4, min(f * 12.4, f * 12.86), max(f * 12.4, f * 12.86), 9.2, 11.0, "hazedark")
            for x in np.arange(12, 58, 6.4):
                m.box(x, x + 1.1, min(f * 12.0, f * 12.6), max(f * 12.0, f * 12.6), 14, 16, "hazedark")
        for x, y in ((-28, 8.6), (-28, -8.6), (4.5, -9.4)):
            ribboat(m, x, y, 12.7, 0)
        rafts(m, 10, 20, 12.2, 19.0)
        rafts(m, 10, 20, -12.2, 19.0)
        up = lambda x: 12.7
        if deck == "deckgrey":
            frame(m, -90.5, -35, 11.2, up)
            for x0, x1 in ((-90.5, -59.5), (-54, -30)):
                mark(m, (x0, -11.2), (x1, 11.2), 0.45, up)
                mark(m, (x0, 11.2), (x1, -11.2), 0.45, up)
            for x in (-75.5, -42):
                ringmark(m, x, 0, 3.4, up, 0.5)
            for x in (-81, -47.5):
                mark(m, (x, -11.2), (x, 11.2), 0.4, up)
        m.box(-31, -29, -10, 10, 12.7, 14.2, "haze")
    phalanx(m, 57.5, 0, 28.4)
    phalanx(m, 10, 0, 19.0)
    anchors(m, 78, 10.6, side)
    numeral(m, text, 68, 6.6, 4.2, side)
    fittings(m, [(66, 6), (68, -6), (74, 3), (80, -2), (84, 0), (30, 9), (42, -9), (44, 9), (-4, 10), (-10, -10)], lambda x: deckz(x) if x > 60 or x < 8 else 25.0)
    for f in (-1, 1):
        lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in line[4:]])
        lines(m, [(-90, f * 12.4, 12.6), (-33, f * 12.6, 12.6)])
    colours(m, -92, 92, 12.6, 15.6)
    if work:
        m.box(-91.5, -81, -4, 6, 12.7, 16, "sail")
        m.loft([[(-19, 5, 12.7), (1, 0, 12.7), (4, 6, 12.7), (-16, 12, 12.7)], [(-17, 6, 19), (0, 2, 16), (2, 5, 16), (-15, 10, 19)]], "sail")


def submarine(m, text="768"):
    """Los Angeles class, 110 m by 10 m, most of it under the water."""
    x = np.array([-52, -44, -34, -16, 14, 38, 48, 53, 55.2])
    r = np.array([0.6, 2.4, 3.8, 4.95, 5.0, 4.9, 4.0, 2.4, 0.2])
    a = np.linspace(0.02, math.pi - 0.02, 13)
    rows = [np.column_stack([np.full(13, x0), -r0 * np.cos(a), -2.4 + r0 * np.sin(a)]) for x0, r0 in zip(x, r)]
    m.faces(np.concatenate([np.stack([p[:-1], q[:-1], q[1:], p[1:]], 1)[:, ::-1] for p, q in zip(rows, rows[1:])]), "subblack", smooth=True)
    sail = lambda h, k: np.array([(20 + (4.4 if math.cos(t) > 0 else 5.2) * k * math.cos(t), 1.35 * k * math.sin(t), h) for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)])
    m.loft([sail(1.8, 1), sail(6.6, 0.97), sail(7.5, 0.86)], "subblack", smooth=True)
    m.poly(sail(7.5, 0.86), "subblack")
    for x0, high in ((21, 10.6), (19.4, 12.2), (18, 9.8)):
        m.tube([(x0, 0, 7), (x0, 0, high)], 0.16, "steel", 6)
    m.beam((20.6, -4.6, 5.0), (20.6, 4.6, 5.0), 2.0, 0.28, "subblack")
    m.loft([[(-54.5, -0.15, -1), (-47.5, -0.25, -1), (-47.5, 0.25, -1), (-54.5, 0.15, -1)], [(-54, -0.1, 3.4), (-50.4, -0.15, 3.4), (-50.4, 0.15, 3.4), (-54, 0.1, 3.4)]], "subblack")
    with m.detail(1):
        m.poly(sail(7.4, 0.5) + (1.6, 0, 0.15), "dark")
        for x0 in (-38, -22, 8, 34):  # hatches, and the safety line's posts along the walkway
            m.lathe([(0.5, 2.4 if x0 > -30 else 1.6), (0.5, 2.8 if x0 > -30 else 2.0), (0.05, 2.85 if x0 > -30 else 2.05)], "dark", 8, x0, 0)
        for x0 in np.arange(-30, 46, 6):
            if not 14 < x0 < 26:
                for f in (-1, 1):
                    m.beam((x0, f * 1.5, 2.1), (x0, f * 1.5, 3.3), 0.06, 0.06, "steel")
        flag(m, 15.2, 0, 10.6, 1.1)
        m.beam((15.2, 0, 7), (15.2, 0, 10.8), 0.08, 0.08, "steel")
    m.solid([(-50, -3), (54, -3), (54, 3), (-50, 3)], -1, 2.4)
    m.solid([(15, -1.3), (24.4, -1.3), (24.4, 1.3), (15, 1.3)], 2, 7.5)


kit.MATERIALS.update({"subblack": (44, 46, 49, kit.PAINT)})


def fleet():
    """The ships lie at their berths in harbor.py now, in the San Diego area's own metres."""
    return ()
