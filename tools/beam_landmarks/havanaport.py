"""The port of Havana: the piers, the shipyard in Casablanca, the container terminal, the refinery's tanks and the ferries to Regla.

The piers, basins, halls and tanks lie where OpenStreetMap has them. Which ships, cranes and gear stand there is made up, as no open photo is sharp
enough to show them. The shipyard is drawn as it was mapped before the American strike of December 28, 2026: how much it damaged was not known."""
import math

import numpy as np
import shapely

from . import flattops, navy, yard
from .civic import rect
from .kit import Model, ccw, circle
from .pieces import box_of

ORIGIN = (23.1290, -82.3370)  # what the numbers below are measured from, in metres east and north
YARD = np.array([542.0, 1491.0])  # and those of the shipyard
PIERS = [
    [(-1096, 1010), (-1094, 944), (-891, 961), (-896, 1026)], [(-1068, 880), (-1045, 820), (-866, 833), (-860, 843), (-867, 900)], [(-1015, 753), (-992, 693), (-822, 706), (-808, 764), (-810, 773)],
    [(-822, 706), (-696, 718), (-696, 726), (-822, 714)], [(-2131, -1007), (-2119, -1004), (-2238, -603), (-2261, -609)], [(-1932, -800), (-1622, -837), (-1600, -823), (-1931, -783)], [(-1622, -837), (-1643, -1038), (-1625, -1041), (-1600, -823)],
    [(-224, -976), (-117, -1151), (-103, -1152), (-108, -1130), (-211, -968)], [(-117, -1151), (24, -1623), (35, -1620), (-103, -1152)], [(-732, -1010), (-749, -1017), (-576, -1437), (-560, -1430)],
    [(-1457, -123), (-1586, -201), (-1581, -209), (-1459, -132)], [(-1341, -241), (-1316, -214), (-1432, -106), (-1459, -132)], [(-1217, 1715), (-884, 1490), (-876, 1501), (-1209, 1726)], [(-1433, -812), (-1464, -1068), (-1442, -1072), (-1412, -814)],
    [(-300, 1401), (-280, 1295), (-265, 1299), (-279, 1388), (-210, 1403), (-125, 1418), (-105, 1324), (-95, 1326), (-118, 1435)], [(-1273, 0), (-1176, -123), (-1152, -104), (-1252, 19)], [(-1904, -803), (-1918, -802), (-1932, -936), (-1918, -941)],
    [(-1932, -936), (-2085, -1048), (-2077, -1058), (-1918, -941)], [(1031, 751), (1023, 755), (982, 635), (987, 624)], [(982, 635), (808, 698), (804, 688), (987, 624)], [(-1426, -110), (-1300, -23), (-1273, 0), (-1309, -1), (-1437, -101)],
    [(-1710, -809), (-1690, -812), (-1666, -689), (-1684, -686)], [(-1064, 296), (-1056, 293), (-1005, 424), (-1013, 427)], [(972, 476), (975, 485), (829, 535), (832, 545), (808, 555), (799, 527), (824, 519)], [(99, -167), (45, -109), (27, -122), (74, -187)],
    [(-1620, -224), (-1575, -327), (-1558, -321), (-1604, -217)], [(-23, 1424), (-1, 1331), (8, 1333), (3, 1349), (13, 1352), (-1, 1435)], [(452, 145), (412, 235), (400, 229), (437, 137)], [(415, 1421), (414, 1362), (404, 1363), (403, 1336), (423, 1337), (426, 1422)],
    [(666, 318), (711, 264), (718, 273), (675, 325)], [(336, 1387), (338, 1331), (350, 1332), (351, 1388)], [(219, 1426), (210, 1425), (184, 1351), (191, 1348)], [(-1106, 1217), (-1047, 1221), (-1047, 1233), (-1107, 1229)], [(-464, 1409), (-357, 1384), (-356, 1389), (-463, 1415)],
    [(265, 1401), (256, 1405), (236, 1349), (245, 1345)], [(274, 274), (285, 264), (314, 287), (306, 298)], [(557, 197), (526, 258), (520, 255), (551, 194)], [(751, 1403), (751, 1360), (757, 1358), (757, 1403)], [(-1002, 544), (-977, 537), (-975, 541), (-1001, 549)],
    [(-44, 436), (-38, 440), (-57, 470), (-63, 466)], [(-769, 1424), (-751, 1455), (-759, 1460), (-775, 1435)],
]
TERMINAL = [(-462, -643), (61, -207), (29, -201), (-482, -620)]  # the quay of the container terminal
WHARF = [(-762, -261), (-766, -251), (-986, -315), (-1391, -657), (-1362, -662), (-983, -334)]  # and the one across the water


def freighter(m, long, wide, cargo="bulk", hull="navyblue", deck="deckred", seed=1):
    """A merchant ship with her bridge aft: a bulk carrier with cranes, a tanker, or one stacked with containers."""
    rng, a, b, up = np.random.default_rng(seed), long / 2, wide / 2, 5.5 + long * 0.022
    line = [(-a, b * 0.72, up + 0.8, -a * 0.95, b * 0.45), (-a * 0.8, b, up + 0.4, -a * 0.78, b * 0.9), (a * 0.55, b, up, a * 0.52, b * 0.98), (a * 0.8, b * 0.74, up + 1.8, a * 0.74, b * 0.55), (a * 0.95, b * 0.3, up + 3.4, a * 0.87, b * 0.12), (a, 0.3, up + 3.9, a * 0.9, 0.15)]
    navy.hullform(m, line, hull, deck, boot=1.6)
    x0, x1, floors = -a * 0.93, -a * 0.68, 4 if long < 150 else 5
    top = up + 0.6 + 2.9 * floors
    m.box(x0, x1, -b * 0.78, b * 0.78, up, top, "cabins", "deckgrey")
    m.box(x0 + (x1 - x0) * 0.35, x1 + 0.5, -b * 0.98, b * 0.98, top, top + 2.8, "coastwhite", "deckgrey")
    m.box(x1 + 0.5, x1 + 0.58, -b * 0.96, b * 0.96, top + 1.0, top + 2.2, "cockpit")
    m.box(x0 - a * 0.03, x0 + a * 0.05, -b * 0.3, b * 0.3, up, top + 4.5, hull if hull != "black" else "deckred", "stackblack")
    m.beam(((x0 + x1) / 2 + 1, 0, top + 2.8), ((x0 + x1) / 2 + 1, 0, top + 10), 0.5, 0.5, "coastwhite")
    m.beam((a * 0.86, 0, up + 3), (a * 0.86, 0, up + 13), 0.4, 0.4, "coastwhite")
    m.solid(rect(x0, x1, -b * 0.78, b * 0.78), up, top + 2.8)
    with m.detail(1):
        m.beam(((x0 + x1) / 2 + 1, -2.5, top + 7.5), ((x0 + x1) / 2 + 1, 2.5, top + 7.5), 0.3, 0.5, "steel")
        for f in (-1, 1):
            navy.lines(m, [(x, f * h * 0.97, z) for x, h, z, *_ in line])
            y0, y1 = sorted((f * b * 0.8, f * b * 0.96))
            m.box(x0 + 3, x0 + 9, y0, y1, up + 6, up + 8, "lifeboat")
    from_, to = x1 + 5, a * 0.72
    if cargo == "box":
        bays = int((to - from_) / 13.2)
        for k in range(bays):
            x = from_ + 13.2 * k
            rows = int((wide * (0.95 if x < a * 0.45 else 0.66)) / 2.5)
            for r in range(rows):
                tiers = int(rng.integers(1, 5)) if rng.random() > 0.12 else 0
                for t in range(tiers):
                    y = (r - (rows - 1) / 2) * 2.5
                    m.box(x, x + 12.2, y - 1.2, y + 1.2, up + 1.6 + 2.6 * t, up + 4.15 + 2.6 * t, ("boxred", "boxblue", "boxgreen", "boxtan", "boxgrey", "white")[rng.integers(6)])
            m.solid(rect(x, x + 12.2, -b * 0.9, b * 0.9), up, up + 9)
    elif cargo == "bulk":
        n = max(3, round((to - from_) / 26))
        step = (to - from_) / n
        for k in range(n):
            x = from_ + step * k
            m.box(x + 2, x + step - 5, -b * 0.62, b * 0.62, up, up + 2.2, "cranegreen", "rustdeck" if k % 2 else "deckgrey")
            if k and k % 2:  # a crane between the holds
                m.lathe([(1.5, up), (1.3, up + 11)], "craneyellow", 10, x - 1.5, 0)
                m.box(x - 3.5, x + 0.8, -1.8, 1.8, up + 11, up + 14, "craneyellow")
                m.beam((x + 0.5, 0, up + 12.5), (x + step * 0.75, 0, up + 17), 0.8, 1.1, "craneyellow")
                with m.detail(1):
                    m.beam((x - 1.5, 0, up + 18), (x + step * 0.75, 0, up + 17.4), 0.12, 0.12, "dark")
                    m.beam((x - 1.5, 0, up + 14), (x - 1.5, 0, up + 18), 0.5, 0.5, "craneyellow")
    else:
        for y in (-1.6, -0.6, 0.4, 1.4):
            m.tube([(from_, y, up + 1.4), (to, y, up + 1.4)], 0.28, "steel" if y < 0 else "rust", 6)
        for f in (-1, 1):
            m.beam((0, 0, up + 1.8), (0, f * b * 0.94, up + 1.8), 1.0, 0.5, "steel")
        with m.detail(1):
            for x in np.arange(from_, to, 9.0):
                m.box(x, x + 0.4, -2.4, 2.4, up, up + 1.1, "steel")
                for f in (-1, 1):
                    m.lathe([(0.7, up), (0.7, up + 1.0), (0.1, up + 1.1)], "pale", 8, x + 4, f * b * 0.5)
            m.beam((4, -b * 0.5, up), (4, -b * 0.5, up + 9), 0.5, 0.5, "white")
            m.beam((4, -b * 0.5, up + 9), (12, -b * 0.9, up + 11), 0.4, 0.4, "white")


def trawler(m, long=27.0, hull="blue"):
    """A fishing boat with her wheelhouse forward and her gear over the stern."""
    a = long / 2
    navy.hullform(m, [(-a, a * 0.22, 2.0, -a * 0.94, a * 0.18), (-a * 0.2, a * 0.27, 2.0, -a * 0.2, a * 0.25), (a * 0.5, a * 0.24, 2.7, a * 0.42, a * 0.16), (a * 0.86, a * 0.1, 3.6, a * 0.72, a * 0.04), (a, 0.15, 4.0, a * 0.8, 0.1)], hull, "wood", boot=0.4)
    m.box(a * 0.05, a * 0.5, -a * 0.17, a * 0.17, 2.2, 5.0, "white", "pale")
    m.box(a * 0.2, a * 0.48, -a * 0.15, a * 0.15, 5.0, 7.2, "white", "pale")
    m.box(a * 0.48, a * 0.485, -a * 0.14, a * 0.14, 5.9, 6.9, "pane")
    for y in (-a * 0.16, a * 0.16):
        m.beam((-a * 0.72, y, 2), (-a * 0.72, y * 0.6, 8.5), 0.25, 0.25, "rust")
    m.beam((-a * 0.72, -a * 0.1, 8.5), (-a * 0.72, a * 0.1, 8.5), 0.25, 0.25, "rust")
    m.beam((a * 0.25, 0, 7.2), (a * 0.25, 0, 12), 0.15, 0.15, "white")
    with m.detail(1):
        m.tube([(-a * 0.45, -a * 0.12, 2.7), (-a * 0.45, a * 0.12, 2.7)], 0.7, "cranegreen", 10, True)
        for f in (-1, 1):
            m.beam((a * 0.25, 0, 11.5), (-a * 0.72, f * a * 0.1, 8.5), 0.04, 0.04, "black")
            m.beam((-a * 0.1, f * a * 0.2, 2.4), (-a * 0.35, f * a * 0.7, 10), 0.14, 0.14, "steel")


def lanchita(s):
    """One of the little ferries to Regla and Casablanca, 17 m."""
    line = lambda k, z: np.array([(-8.4 * k, -2.5 * k, z), (5.0 * k, -2.5 * k, z), (8.6 * k, 0, z), (5.0 * k, 2.5 * k, z), (-8.4 * k, 2.5 * k, z)])
    s.loft([line(0.86, -0.4), line(1.0, 1.3)], "southwest")
    s.poly(line(0.99, 1.25), "deckgrey")
    s.box(-7.4, 4.8, -2.2, 2.2, 1.3, 3.6, "ferry", "white")
    s.box(-7.8, 5.6, -2.45, 2.45, 3.6, 3.75, "white")
    s.box(2.6, 4.6, -1.2, 1.2, 3.75, 5.3, "pane", "white")
    with s.detail(1):
        s.beam((1.5, 0, 3.7), (1.5, 0, 7.0), 0.1, 0.1, "white")
        for y in (-2.5, 2.5):
            for x in np.arange(-7, 5, 2.4):
                s.tube([(x, y, 0.4), (x, y, 1.2)], 0.3, "rubber", 6)


def quaycrane(m, x, y, g, turn, colour="craneyellow"):
    """A crane that lifts containers from a ship: it straddles its rails, and its boom reaches out over the water to +x."""
    with m.at(x, y, g, turn):
        for sy in (-8, 8):
            for sx in (-9, 9):
                m.beam((sx, sy, 0.8), (sx, sy, 32), 1.3, 1.5, colour)
            m.beam((-9, sy, 12), (9, sy, 12), 1.1, 1.4, colour)
            m.beam((-9, sy, 32), (9, sy, 32), 1.1, 1.4, colour)
            m.beam((-9, sy, 12), (9, sy, 32), 0.7, 0.7, colour)
            m.beam((9, sy, 32), (4, sy * 0.4, 49), 0.9, 0.9, colour)
            m.beam((-9, sy, 32), (4, sy * 0.4, 49), 0.7, 0.7, colour)
        for sx in (-9, 9):
            m.beam((sx, -8, 2), (sx, 8, 2), 1.0, 1.4, colour)
            m.beam((sx, -8, 32), (sx, 8, 32), 1.0, 1.4, colour)
        for f in (-2.4, 2.4):
            m.beam((-22, f, 34), (44, f, 34), 0.8, 1.8, colour)
            for reach in (24, 42):
                m.beam((4, f, 49), (reach, f, 35), 0.35, 0.35, colour)
            m.beam((4, f, 49), (-20, f, 35), 0.35, 0.35, colour)
        m.box(-21, -11, -3.4, 3.4, 35, 40, "coastwhite", "steel")
        m.box(17, 20, -2.8, 0.4, 29.6, 32.6, "pane", "white")
        m.box(16, 22, -2.6, 2.6, 33, 34.6, "dark")
        with m.detail(1):
            for sy in (-8, 8):
                for sx in (-9, 9):
                    m.box(sx - 1, sx + 1, sy - 3, sy + 3, 0, 1.2, "dark")
            for k in range(11):
                m.beam((-20 + 6 * k, -2.4, 34.6), (-20 + 6 * k, 2.4, 34.6), 0.3, 0.3, colour)
            for f in (-1.1, 1.1):
                for u in (17.5, 20.5):
                    m.beam((u, f, 22), (u, f, 33), 0.05, 0.05, "black")
            m.box(12.9, 25.1, -1.2, 1.2, 21.4, 22, "gearyellow")
            m.box(12.9, 25.1, -1.2, 1.2, 18.8, 21.4, "boxred")
            m.rail([(-8.2, 8.9, 12), (-8.2, 8.9, 31)], 0.1, colour, 2, 1)
        for sy in (-8, 8):
            m.solid(rect(-10, 10, sy - 1, sy + 1), 0, 33)
        m.solid(rect(-22, 44, -3, 3), 32, 37)


def straddler(m, x, y, g, turn):
    """A crane on tyres over the stacks of containers."""
    with m.at(x, y, g, turn):
        for sx in (-4.5, 4.5):
            for sy in (-11.5, 11.5):
                m.beam((sx, sy, 0.8), (sx, sy, 17), 0.8, 0.9, "white")
            m.beam((sx, -12, 17.4), (sx, 12, 17.4), 0.9, 1.5, "blue")
        for sy in (-11.5, 11.5):
            m.beam((-5.5, sy, 1.4), (5.5, sy, 1.4), 0.9, 1.0, "blue")
            m.beam((-4.5, sy, 17), (4.5, sy, 17), 0.7, 0.7, "white")
        m.box(-3, 3, 2, 6, 17.6, 19.6, "dark", "steel")
        with m.detail(1):
            m.box(-6.1, 6.1, 2.8, 5.2, 11.4, 14, "boxblue")
            for u in (-2, 2):
                m.beam((u, 4, 14), (u, 4, 17.6), 0.06, 0.06, "black")
            yard.tyres(m, (-4.5, -3.0, 3.0, 4.5), 11.9, 0.7, 0.5)


def hall(m, city, ring, high, bays=2, wall="shedwall", roof="shed", doors="door"):
    """A yard's work hall on its mapped outline: gables side by side, with a vent on each ridge and a tall door at both ends."""
    (x, y), turn, long, deep = box_of(ring)
    g = city.ground(x, y)
    m.clear.append(ccw(ring))
    with m.at(x, y, g, turn):
        m.box(-long / 2, long / 2, -deep / 2, deep / 2, -1, high, wall, roof)
        wide = deep / bays
        for k in range(bays):
            y0, rise = -deep / 2 + wide * k, wide * 0.17
            m.gable(-long / 2, long / 2, y0, y0 + wide, high, rise, roof, wall, 0.4 if bays == 1 else 0.0)
            m.box(-long * 0.42, long * 0.42, y0 + wide / 2 - 1.1, y0 + wide / 2 + 1.1, high + rise - 0.5, high + rise + 1.3, "louvre", roof)
            for f in (-1, 1):
                x0, x1 = sorted((f * long / 2, f * (long / 2 + 0.12)))
                half = min(wide * 0.3, 6.5)
                m.box(x0, x1, y0 + wide / 2 - half, y0 + wide / 2 + half, 0, high * 0.78, doors)
                with m.detail(1):
                    for s in np.linspace(-half, half, 5):
                        a, b = sorted((f * long / 2, f * (long / 2 + 0.25)))
                        m.box(a, b, y0 + wide / 2 + s - 0.12, y0 + wide / 2 + s + 0.12, 0, high * 0.78, "trim")
        with m.detail(1):
            for k in range(1, int(long // 9)):  # buttresses and downpipes
                for f in (-1, 1):
                    a, b = sorted((f * deep / 2, f * (deep / 2 + 0.35)))
                    u = -long / 2 + 9 * k
                    m.box(u - 0.2, u + 0.2, a, b, 0, high, "trim")
            for u in (-long * 0.3, 0.0, long * 0.3):
                for f in (-1, 1):
                    a, b = sorted((f * deep / 2, f * (deep / 2 + 0.1)))
                    m.box(u - 2.2, u + 2.2, a, b, 0, 4.6, doors)
        m.solid(rect(-long / 2, long / 2, -deep / 2, deep / 2), -1, high + deep / bays * 0.17)


def tanks(city, name):
    """Tanks in the place of the round buildings on the map, a model for each group of them."""
    groups, half = {}, len(city.terrain) / 2
    for shape, base, top, *_ in city.city:
        if len(shape.exterior.coords) > 8 and 40 < shape.area < 3500 and 4 * math.pi * shape.area / shape.length ** 2 > 0.95:
            x0, y0, x1, y1 = shape.bounds
            x, y, r = (x0 + x1) / 2 - half, half - (y0 + y1) / 2, (x1 - x0) / 2
            groups.setdefault((x // 450, y // 450), []).append((x, y, r, min(15.0, max(7.0, r * 0.75, top - base))))
    for k, some in enumerate(groups.values()):
        m = Model(f"{name} tanks {k + 1}", near=3000, clear=[circle(r + 0.5, 20, x, y) for x, y, r, _ in some])
        for x, y, r, high in some:
            g = city.ground(x, y)
            yard.storage(m, x, y, g, r, high, "tankwhite" if int(x + y) % 4 else "steel", r > 5)
            if r > 9:  # the bank round it, against spills
                with m.detail(1):
                    m.lathe([(r + 7.6, g - 0.6), (r + 6.8, g + 1.0), (r + 6.2, g + 1.0), (r + 5.6, g - 0.6)], "bund", 24, x, y)
        yield m


def refinery(city, at):
    """The heart of the Ñico López refinery: its columns, furnaces and pipe racks, and the flare."""
    x, y = at(1080, 1058)
    g = city.ground(x, y)
    m = Model("Ñico López Refinery", near=5000)
    rng = np.random.default_rng(3)
    with m.at(x, y, g, 3):
        for u, v, r, high in ((-60, 14, 2.6, 46), (-46, 14, 1.7, 34), (-34, 15, 1.4, 28), (-10, 14, 2.2, 40), (4, 14, 1.5, 31), (30, 15, 1.9, 36), (44, 14, 1.2, 25)):
            m.lathe([(r, 0), (r, high), (r * 0.6, high + r * 0.7), (0.1, high + r)], "silver" if r > 1.6 else "steel", 14, u, v)
            m.solid(circle(r, 8, u, v), 0, high)
            with m.detail(1):
                for z in np.arange(8, high, 7):
                    m.lathe([(r + 1.2, z), (r + 1.2, z + 0.15)], "steel", 14, u, v)
                    m.lathe([(r + 0.05, z + 0.1), (r + 1.2, z + 0.1)], "steel", 14, u, v)
                m.tube([(u + r + 0.4, v, high), (u + r + 0.4, v, 6), (u + r + 0.4, 0, 6)], 0.3, "silver", 6)
        for v in (-2.5, 2.5):  # the pipe rack
            for u in np.arange(-75, 76, 7.5):
                m.beam((u, v, 0), (u, v, 7), 0.35, 0.35, "rust")
        for z, count in ((4.6, 5), (7.0, 6)):
            for u in np.arange(-75, 76, 7.5):
                m.beam((u, -2.7, z), (u, 2.7, z), 0.3, 0.3, "rust")
            for k in range(count):
                m.tube([(-76, -2.2 + 4.4 * k / (count - 1), z + 0.35), (76, -2.2 + 4.4 * k / (count - 1), z + 0.35)], 0.22, ("silver", "rust", "steel")[k % 3], 6)
        for u in (-55, -30, 20):  # furnaces with their stacks
            m.box(u - 6, u + 6, -20, -11, 0, 12, "metalwall", "steel")
            m.lathe([(1.3, 12), (1.0, 38)], "rust", 12, u, -15.5)
            m.lathe([(1.05, 34), (1.05, 36)], "redlamp", 12, u, -15.5)
            m.solid(rect(u - 6, u + 6, -20, -11), 0, 12)
        for k in range(12):
            u = -5 + 5.4 * k
            m.tube([(u, -9, 1.6), (u, -5, 1.6)], 0.8, "silver", 8, True)
        for k in range(4):  # cooling towers
            m.box(50 + 9 * k, 58 + 9 * k, -20, -10, 0, 8, "louvre", "gravel")
            m.lathe([(2.8, 8), (2.4, 10.5)], "pale", 14, 54 + 9 * k, -15)
        with m.detail(1):
            for _ in range(14):
                yard_x, yard_y = rng.uniform(-70, 70), rng.uniform(20, 28)
                m.lathe([(1.0, 0), (1.0, 3.2), (0.1, 3.6)], "tankwhite", 10, yard_x, yard_y)
    yield m
    x, y = at(1290, 1120)
    g = city.ground(x, y)
    m = Model("Refinery flare", near=7000)
    m.lathe([(0.9, g), (0.55, g + 78)], "steel", 10, x, y)
    for z in (20, 42, 64):
        m.lathe([(1.0, g + z), (1.0, g + z + 3)], "red", 10, x, y)
    m.lathe([(0.3, g + 78), (1.3, g + 80.5), (0.9, g + 84), (0.05, g + 88)], "redlamp", 8, x, y)
    for t in (0, 120, 240):
        c, s = math.cos(math.radians(t)), math.sin(math.radians(t))
        m.beam((x, y, g + 70), (x + 42 * c, y + 42 * s, g), 0.08, 0.08, "dark")
    m.solid(circle(1, 6, x, y), g, g + 80)
    yield m


def silos(city, at):
    """The grain silos south of Regla."""
    for k, spots in enumerate(([(163, -1501), (146, -1500), (129, -1499), (112, -1498), (162, -1519), (145, -1518), (128, -1517), (111, -1516)], [(1593, -1473), (1604, -1446), (1612, -1464), (1621, -1437), (1585, -1455), (1575, -1482), (1568, -1464)])):
        m = Model(f"Grain silos {k + 1}", near=5000)
        r = 7.6 if k == 0 else 9.0
        for u, v in spots:
            x, y = at(u, v)
            g = city.ground(x, y)
            m.lathe([(r, g - 1), (r, g + 33), (0.1, g + 34)], "concrete", 20, x, y)
            m.solid(circle(r, 10, x, y), g, g + 34)
        a, b = np.array(at(*spots[0])), np.array(at(*spots[3 if k == 0 else 5]))
        g = city.ground(*a)
        long = np.linalg.norm(b - a)
        with m.at(*((a + b) / 2), g, math.degrees(math.atan2(*(b - a)[::-1]))):
            m.box(-long / 2 - 5, long / 2 + 5, -4, 4 if k else 14, 33, 39, "metalwall", "gravel")
            m.box(long / 2 + r, long / 2 + r + 9, -5, 5, 0, 46, "blankwall", "gravel")
            m.solid(rect(long / 2 + r, long / 2 + r + 9, -5, 5), 0, 46)
        yield m


def shipyard(city, at):
    """The naval shipyard in Casablanca, with its two basins: quays, a floating dock, cranes, work halls, and what stands about in a yard."""
    here = lambda u, v: at(YARD[0] + u, YARD[1] + v)
    quays = [((-113, 131), (-120, -68), 8), ((-30, 130), (-36, -92), 8), ((14, 127), (8, -58), 8), ((121, 125), (116, -84), 8), ((-109, 135), (-34, 134), 7), ((18, 132), (117, 129), 7), ((112, -84), (410, -92), 8)]
    for k, (a, b, wide) in enumerate(quays):
        m = Model(f"Shipyard quay {k + 1}", near=2200)
        ring = yard.strip(here(*a), here(*b), wide)
        yard.deckway(m, ring, level(city, ring), -1.2, pile=False, deck="deckway")
        yield m
    m = Model("Shipyard floating dock", "boat", near=2600)
    with m.at(*here(-75, 25), 0, 88.3):
        flattops.drydock(m, 152, 36, False, "rustdeck")
    yield m
    m = Model("Ship in the floating dock", "boat", near=2600)
    with m.at(*here(-75, 27), 7.4, 268.3):
        freighter(m, 118, 18, "bulk", "deckred", "rustdeck", 4)
        m.loft([navy.outline([(-52, 2.0), (-20, 7.6), (28, 7.4), (50, 0.4)], -5.6), navy.outline([(-55, 4.5), (-46, 8.0), (30, 8.8), (51, 0.8)], -0.9)], "deckred", smooth=True)
        for u in np.arange(-46, 44, 7.0):
            m.box(u, u + 1.4, -2.2, 2.2, -6.0, -4.8, "wood")
        with m.detail(1):  # staging along her sides
            for f in (-1, 1):
                for u in np.arange(-44, 34, 6.0):
                    m.beam((u, f * 10.4, -6), (u, f * 10.4, 9), 0.2, 0.2, "steel")
                for z in (-2, 2, 6):
                    m.beam((-44, f * 10.3, z), (30, f * 10.3, z), 0.9, 0.12, "wood")
    yield m
    ships = [("Ship at the shipyard's mole", 29, 30, 88.5, lambda m: freighter(m, 132, 20, "bulk", "black", "deckgrey", 7)), ("Ship at the shipyard's quay", 310, -106, 181.5, lambda m: freighter(m, 146, 22, "box", "navyblue", "deckred", 9)),
             ("Ship under repair", 105, 52, 268.5, lambda m: flattops.supplyship(m, 78, 16, "boxblue"))]
    for name, u, v, turn, build in ships:
        m = Model(name, "boat", near=2600)
        with m.at(*here(u, v), 0, turn):
            build(m)
        yield m
    m = Model("Patrol boats at the shipyard", "boat", near=2200)
    for u, v, turn, long in ((-350, -103, 250, 41), (-331, -109, 250, 41), (-283, -119, 250, 36), (-211, -132, 270, 41), (-186, -132, 90, 36), (-150, -112, 268, 36)):
        with m.at(*here(u, v), 0, turn):
            k = long / 41
            navy.hullform(m, [(-20 * k, 3.4 * k, 2.4, -19 * k, 3.0 * k), (-4 * k, 3.8 * k, 2.8, -4 * k, 3.4 * k), (9 * k, 3.2 * k, 3.6, 7 * k, 2.2 * k), (17 * k, 1.4 * k, 4.4, 14 * k, 0.6 * k), (20.5 * k, 0.15, 4.8, 17 * k, 0.1)], "haze", "deckgrey", boot=0.4)
            navy.house(m, [(-8 * k, 2.6 * k), (6 * k, 2.6 * k), (8 * k, 1.8 * k)], [(-7.6 * k, 2.4 * k), (5 * k, 2.4 * k), (6.6 * k, 1.6 * k)], 2.8, 5.6)
            navy.house(m, [(-1 * k, 2.1 * k), (4.4 * k, 2.1 * k)], [(-0.6 * k, 2.0 * k), (3.6 * k, 2.0 * k)], 5.6, 7.8)
            navy.panes(m, [(-0.8 * k, 2.08 * k), (4.0 * k, 2.08 * k)], 6.5, 7.4)
            navy.mast(m, -1.5 * k, 7.8, 7.5, 0.5, ((0.5, 3), (0.85, 2)), 1.0, 0.22)
    yield m
    for k, (u, v, turn, high, reach, colour) in enumerate(((-26, 78, 180, 34, 34, "craneyellow"), (-29, -30, 200, 30, 30, "cranegreen"), (5, -28, 10, 34, 34, "craneyellow"), (128, 70, 160, 36, 36, "cranegreen"), (124, -40, 200, 32, 32, "craneyellow"), (228, -74, 262, 34, 34, "craneyellow"), (-128, 60, 350, 32, 32, "craneyellow"))):
        m = Model(f"Casablanca shipyard crane {k + 1}", near=3200)
        x, y = here(u, v)
        yard.gantry(m, x, y, max(1.6, city.ground(x, y)), turn, high, 13, reach, colour)
        yield m
    for k, (u, v, high, bays, wall, roof) in enumerate(((-84, 208, 14, 3, "shedwall", "shed"), (62, 210, 15, 3, "hallwall", "whiteroof"), (34, 273, 11, 2, "shedwall", "tin"), (158, 205, 11, 2, "metalwall", "shed"), (160, 273, 10, 2, "shedwall", "tin"), (-203, 360, 13, 4, "hallwall", "shed"),
                                                        (-345, 206, 10, 2, "shedwall", "tin"), (-280, 285, 10, 2, "metalwall", "shed"), (-205, 232, 9, 1, "shedwall", "shed"), (43, 329, 9, 1, "shedwall", "tin"), (-14, 40, 8, 1, "metalwall", "shed"))):
        ring = city.outline(*here(u, v), 1.0)
        if not shapely.Polygon(ring).contains(shapely.Point(here(u, v))):
            raise ValueError(f"no hall at {u}, {v}")
        m = Model(f"Shipyard hall {k + 1}", near=2600)
        hall(m, city, ring, high, bays, wall, roof)
        yield m
    m = Model("Shipyard plates and sections", near=1600)
    rng = np.random.default_rng(28)
    for k, (u, v) in enumerate(((145, 40), (145, 12), (146, -12), (160, 100), (196, -30), (230, -40), (262, -36), (298, -50), (330, -44), (150, 128), (-150, 30), (-148, -10), (-146, -40), (360, -52))):
        x, y = here(u, v)
        long, wide, high = 6 + 2.5 * (k % 3), 4 + 1.5 * (k % 2), 2.5 + 2 * (k % 3)
        with m.at(x, y, city.ground(x, y), 90 * (k % 2) + 2):
            m.box(-long, long, -wide, wide, 0.7, high, ("haze", "rust", "deckred", "hazedark")[k % 4], "rustdeck" if k % 2 else "deckgrey")
            for f in (-0.7, 0.7):
                m.box(f * long - 0.5, f * long + 0.5, -wide, wide, 0, 0.7, "wood")
            if k % 3:
                m.box(-long * 0.5, long * 0.4, -wide * 0.7, wide * 0.5, high, high + 2.4, "haze", "deckgrey")
            m.solid(rect(-long, long, -wide, wide), 0, high)
    for u, v in ((176, 60), (178, 52), (176, 44), (188, 60), (190, 50), (-135, 88), (-134, 80)):  # plates and pipes
        x, y = here(u, v)
        with m.at(x, y, city.ground(x, y), rng.uniform(-6, 6)):
            m.box(-5, 5, -1.5, 1.5, 0, 0.4 + 0.3 * rng.random(), "rust", "rustdeck")
    kinds = ("boxgreen", "boxblue", "forklift", "boxtan", "pickup", "generator", "boxred", "van", "boxgrey", "office")
    for u, v in ((-128, 110), (-130, 20), (-127, -30), (-25, 110), (-24, 100), (4, 90), (5, 60), (3, -45), (-28, -72), (126, 100), (128, 20), (127, -10), (140, -76), (170, -78), (205, -72), (270, -78), (320, -80), (380, -82), (160, 160), (-20, 165), (90, 158), (-140, 168), (200, 0), (212, 20)):
        yard.put(m, city, kinds[rng.integers(len(kinds))], *here(u, v), 90 * rng.integers(4) + rng.normal(0, 6))
    yard.put(m, city, "crane", *here(168, -58), 250)
    yard.put(m, city, "crane low", *here(-140, 50), 20)
    yield m
    m = Model("Shipyard floodlights", near=1600)
    yard.masts(m, city, [here(*p) for p in ((-124, 140), (-22, 140), (128, 135), (-24, -52), (132, -78), (240, -70), (350, -76), (-150, -58), (0, 170), (140, 235))], 22)
    yield m


def terminal(city, at):
    """The container terminal on the harbour's south-east side: its cranes, a ship at the quay, and the stacks behind."""
    a, b = np.array(at(*TERMINAL[1])), np.array(at(*TERMINAL[0]))  # its landward edge, from the north-east to the south-west
    along = (b - a) / np.linalg.norm(b - a)
    land = np.array([-along[1], along[0]])  # away from the water
    turn = math.degrees(math.atan2(along[1], along[0]))
    top = level(city, yard.strip(a, b, 20))
    for k, d in enumerate((210, 330, 450)):
        m = Model(f"Container crane {k + 1}", near=5000)
        quaycrane(m, *(a + along * d - land * 14), top, turn + 270, ("craneyellow", "blue", "craneyellow")[k])
        yield m
    m = Model("Container ship", "boat", near=4000)
    with m.at(*(a + along * 330 - land * 41), 0, turn + 180):
        freighter(m, 184, 28, "box", "cranegreen", "deckred", 11)
    yield m
    m = Model("Bulk carrier at Regla", "boat", near=4000)
    with m.at(*at(-66, -1390), 0, 106):
        freighter(m, 172, 26, "bulk", "black", "deckred", 5)
    yield m
    rng = np.random.default_rng(6)
    for part in range(3):
        m = Model(f"Container stacks {part + 1}", near=2600)
        for block in range(2):
            for bay in range(18):
                c = a + along * (215 + 150 * part + 6.5 * bay) + land * (52 + 42 * block)
                for row in range(6):
                    p = c + land * 2.7 * row
                    for t in range(int(rng.integers(0, 4))):
                        yard.put(m, city, ("boxred", "boxblue", "boxgreen", "boxtan", "boxgrey")[rng.integers(5)], *p, turn, city.ground(*c) + 2.62 * t)
        spot = a + along * (255 + 150 * part) + land * 59
        straddler(m, *spot, city.ground(*spot), turn)
        for k in range(4):
            yard.put(m, city, ("forklift", "seventon tan", "pickup", "van")[k], *(a + along * (220 + 150 * part + 30 * k) + land * 38), turn + 180 * (k % 2))
        yield m
    m = Model("Terminal floodlights", near=2000)
    yard.masts(m, city, [tuple(a + along * d + land * e) for d in (150, 290, 430, 580) for e in (46, 128)], 30)
    yield m


def level(city, ring):
    """How high a pier's deck lies: with the ground where it meets the shore, but clear of the water."""
    around = np.asarray(shapely.Polygon(ring).buffer(12).exterior.segmentize(8).coords)
    return float(np.clip(np.percentile([city.ground(x, y) for x, y in around], 80) + 0.25, 1.4, 2.6))


def everything(city, *_):
    x, y = city.spot(*ORIGIN)
    at = lambda u, v: (x + u, y + v)
    for k, ring in enumerate([*PIERS, TERMINAL, WHARF]):
        ring = ccw(np.array([at(*p) for p in ring]))
        top = level(city, ring)
        for i, part in enumerate(yard.slices(ring, 400)):
            m = Model(f"Havana pier {k + 1}{'abc'[i]}", near=2200)
            yard.deckway(m, ccw(part), top, -1.2, deck="deckway")
            yield m
    yield from shipyard(city, at)
    yield from terminal(city, at)
    yield from tanks(city, "Havana")
    yield from refinery(city, at)
    yield from silos(city, at)
    m = Model("Tanker at the refinery", "boat", near=4000)
    with m.at(*at(788, 546), 0, 72):
        freighter(m, 176, 28, "tanker", "deckred", "deckred", 2)
    yield m
    m = Model("Fishing fleet", "boat", near=2200)
    for k, (u, v, turn) in enumerate(((-1672, -748, 79), (-1703, -748, 259), (-1666, -716, 79), (-1860, -786, 353), (-1822, -791, 353), (-1784, -795, 173), (-1603, -900, 84), (-1608, -940, 264), (-1612, -978, 84), (-1931, -870, 84))):
        with m.at(*at(u, v), 0, turn):
            trawler(m, 24 + 3 * (k % 3), ("blue", "cranegreen", "white", "red")[k % 4])
    yield m
    m = Model("Ferries of Regla and Casablanca", "boat", near=2000)
    m.part("lanchita", lanchita)
    m.part("tug", lambda s: yard.tugboat(s, "red"))
    for u, v, turn in ((-962, 546, 15), (-420, 505, 172), (-70, 452, 120), (-748, 1405, 60), (-690, 980, 100)):
        m.place("lanchita", *at(u, v), 0, turn)
    for u, v, turn in ((-1090, -250, 40), (-1112, -272, 40), (-560, 250, 200), (770, 660, 160)):
        m.place("tug", *at(u, v), 0, turn)
    yield m
