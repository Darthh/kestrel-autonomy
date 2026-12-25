"""Along the water: lifeguards' towers and people on the beaches, the ends of the piers, Shelter and Harbor Islands, the Embarcadero's
park and restaurants, the ferry landing at Coronado, Chicano Park's painted columns, and the shops of the valley and the south bay."""
import math

import numpy as np

from .airports import by_square
from .bay import pier
from .campuses import many
from .civic import rect
from .kit import Model, ccw, circle, shrink
from .pieces import about, block, hipped, line, pool, put, words


def dry(city, x, y, way, low=2.7, reach=1300):
    """Where the dry sand starts, going from a point in the surf inland along `way`, or None."""
    way = np.asarray(way, float) / np.hypot(*way)
    wet = False
    for d in range(0, reach, 3):
        p = (x + way[0] * d, y + way[1] * d)
        z = city.ground(*p)
        wet = wet or z < 1.2
        if wet and z > low:
            return p if z < low + 1.6 else None
    return None


def blanket(s):
    """People on the sand: umbrellas, towels, a volleyball net's worth of bathers."""
    rng = np.random.default_rng(8)
    with s.detail(1):
        for k in range(7):
            x, y = rng.uniform(-13, 13), rng.uniform(-16, 16)
            paint = ("flag", "bluesail", "yellowsail", "sail")[k % 4]
            s.lathe([(1.15, 1.7), (0.03, 2.25)], paint, 7, x, y)
            s.lathe([(0.03, 2.22), (1.15, 1.67)], paint, 7, x, y)
            s.box(x - 0.03, x + 0.03, y - 0.03, y + 0.03, -0.3, 2.2, "white")
            for j in range(2):
                with s.at(x + 1.4 * j - 1.2, y + 1.4, 0.03, rng.uniform(-30, 30)):
                    s.faces([[(-0.45, -0.95, 0), (0.45, -0.95, 0), (0.45, 0.95, 0), (-0.45, 0.95, 0)]], ("white", "flowerpink", "skyblue", "legoyellow")[(k + j) % 4])


PAD = 33.1946, -117.3850  # the simulator's flights start here on Oceanside's beach: nothing may stand on it


def strand(city, name, places, way, blankets=2, low=2.7):
    """Lifeguards' towers where the dry sand starts, facing the sea, with beachgoers in front."""
    face = math.degrees(math.atan2(-way[1], -way[0])) + 90
    back = np.asarray(way, float) / np.hypot(*way)
    along = np.array([-back[1], back[0]])
    found = [(x, y, p) for x, y in places for p in [dry(city, x, y, way, low)] if p and math.dist(p, city.spot(*PAD)) > 40]
    for k, cell in enumerate(by_square([(*p, 0) for _, _, p in found], 560)):
        m = Model(f"{name} lifeguards {k + 1}", near=1500)
        for x, y, _ in cell:
            put(m, city, "lifeguard", x + back[0] * 5, y + back[1] * 5, face)
            m.solid(rect(x - 2, x + 2, y - 2, y + 2) + back * 5, city.ground(x, y), city.ground(x, y) + 4.4)
            for j in range(blankets):
                p = np.array([x, y]) + along * (45 + 60 * j) * (1 if j % 2 else -1) + back * 2
                if 1.6 < city.ground(*p) < 5:
                    m.place(m.part("blanket", blanket), *p, city.ground(*p), face)
        yield m


def beaches(city):
    ys = lambda x, y0, y1, step: [(x, y) for y in np.arange(y0, y1, step)]
    yield from strand(city, "Mission Beach", ys(60, -3700, -300, 340), (1, 0))
    yield from strand(city, "Pacific Beach", ys(60, -200, 900, 280), (1, 0.05))
    yield from strand(city, "Ocean Beach", ys(300, -5050, -4300, 230), (1, 0))
    yield from strand(city, "La Jolla Shores", ys(700, 6900, 8000, 270), (1, 0))
    yield from strand(city, "Torrey Pines", ys(200, 12600, 15400, 560), (1, 0.05), 1)
    yield from strand(city, "Del Mar", ys(-900, 17400, 20200, 330), (1, 0.2))
    a, b = np.array([7000.0, -12350.0]), np.array([9000.0, -14000.0])
    yield from strand(city, "Coronado", [tuple(a + (b - a) * t) for t in np.linspace(0, 1, 9)], (0.6, 0.8))


def piers(city):
    """Crystal Pier's wide end, with its benches, and Ocean Beach's shops and foot of the pier."""
    m = Model("Crystal Pier end", near=2600)
    ring = np.array([(171.7, -78.5), (184, -74.5), (190.5, -82.2), (187, -91.5), (175, -93.5)], float)
    ring = ccw(ring)
    m.clear.append(shrink(ring, -4))
    z = 8.8
    m.prism(ring, z - 0.9, z, "redwood", "wood", "redwood")
    for p in [*shrink(ring, 1.2), *shrink(ring, 6.0)]:
        m.beam((*p, -3.5), (*p, z - 0.9), 0.45, 0.45, "redwood")
    with m.detail(1):
        m.rail([(*p, z) for p in np.vstack([ring, ring[:1]])], 1.05, "white", 2.4, 3, 0.09)
        for p in shrink(ring, 2.2):
            m.tube([(*p, z), (*p, z + 4.6)], 0.08, "iron", 5)
            m.lathe([(0.05, z + 4.5), (0.28, z + 4.75), (0.05, z + 5.0)], "lamp", 6, *p)
    about(m, city, "bench", [tuple(p) for p in shrink(ring, 3.4)], z=z)
    about(m, city, "folk", [tuple(ring.mean(0))], z=z)
    m.solid(ring, z - 0.9, z + 1)
    yield m


def shelter(city):
    """Shelter Island: the hotels under Polynesian and tile roofs, the fishing pier, the Friendship Bell, and the Tunaman's Memorial."""
    m = Model("Shelter Island pier", near=2200)
    z = 4.6
    pier(m, [(3080, -9376, z), (3131, -9428, z)], 5.5, "concrete", "concrete", 9, 2, "steel", 3)
    pier(m, [(3102, -9457, z), (3172, -9388, z)], 7.5, "concrete", "concrete", 9, 2, "steel", 3)
    block(m, city, 3063, -9402, "shopwall", "shingle", 4.0)
    x, y = 2955, -9519
    g = city.ground(x, y)
    m.prism(circle(5, 14, x, y), g - 0.3, g + 0.7, "stone", "stone")
    for k in range(3):  # three fishermen hauling on their poles, each by himself
        px, py = x - 1.8 + 1.8 * k, y
        m.tube([(px, py, g + 0.7), (px, py + 0.1, g + 2.2), (px - 0.1, py - 0.1, g + 3.6)], [0.42, 0.5, 0.3], "bronze", 7)
        m.lathe([(0.1, g + 3.6), (0.24, g + 3.85), (0.1, g + 4.15)], "bronze", 7, px - 0.1, py - 0.1)
        m.tube([(px, py - 0.2, g + 2.9), (px + 0.2, py - 1.6, g + 3.6), (px + 0.3, py - 3.8, g + 5.4)], [0.12, 0.06, 0.02], "bronze", 4)
    about(m, city, "folk2", ((3110, -9408), (3090, -9390)), z=z)
    about(m, city, "umbrellablue", [(3052 + 4 * i, -9412 - 3 * i) for i in range(3)])
    yield m
    m = Model("Shelter Island hotels", near=1800)
    for x, y, high, roof in ((3085, -9275, 8, "clay"), (3040, -9330, 8, "clay"), (2995, -9365, 9, "whiteroof"), (3205, -9160, 7, "shingle"), (3130, -9230, 6, "shingle"), (3155, -9212, 6, "shingle"), (3175, -9195, 6, "shingle"), (3240, -9125, 6, "shingle"), (3255, -9110, 6, "shingle"), (3270, -9095, 6, "shingle"), (3285, -9080, 6, "shingle")):
        ring = ccw(city.outline(x, y, 0.8))
        if any(len(c) == len(ring) and np.allclose(c, ring) for c in m.clear):
            continue
        m.clear.append(ring)
        g = min(city.ground(*p) for p in ring)
        m.prism(ring, g - 0.5, g + high, "hotelwhite", foot=g)
        hipped(m, ring, g + high, 2.6, roof, 1.0)
        m.solid(ring, g, g + high + 1.5)
    yield m
    m = Model("Shelter Island bell and Kona Kai", near=1800)
    ring, g, z = block(m, city, 2780, -9620, "missionwall", "clay", 7.5, "cream", 3)
    for x, y in ((2746, -9640), (2795, -9612)):
        m.box(x - 4, x + 4, y - 4, y + 4, z - 1, z + 6, "missionwall", "cream")
        m.hip(x - 4, x + 4, y - 4, y + 4, z + 6, 3, "clay", 1.0)
    for x, y in ((2860, -9550), (2840, -9575), (2845, -9520), (2872, -9490)):
        block(m, city, x, y, "hotelwhite", "photo", 7)
    x, y = 2601, -9757  # the Yokohama Friendship Bell (1960): 2.5 tons of bronze under a curved temple roof
    g = city.ground(x, y)
    m.clear.append(circle(8, 10, x, y))
    with m.at(x, y, g, 30):
        m.prism(rect(-5, 5, -5, 5), -0.6, 0.9, "stone", "stone")
        for i in (-3, 3):
            for j in (-3, 3):
                m.tube([(i, j, 0.9), (i * 0.94, j * 0.94, 5.2)], 0.24, "legored", 7)
        for lift, h in ((5.2, 0.45), (4.2, 0.25)):
            m.box(-3.4, 3.4, -3.2, -2.8, lift, lift + h, "legored")
            m.box(-3.4, 3.4, 2.8, 3.2, lift, lift + h, "legored")
            m.box(-3.2, -2.8, -3.4, 3.4, lift, lift + h, "legored")
            m.box(2.8, 3.2, -3.4, 3.4, lift, lift + h, "legored")
        rows = []
        for w, h, lift in ((5.2, 5.6, 0.7), (3.8, 6.1, 0.2), (2.3, 7.2, 0), (0.5, 9.0, 0)):  # eaves that turn up at the corners
            r = np.array([(-w, -w), (0, -w * 0.94), (w, -w), (w * 0.94, 0), (w, w), (0, w * 0.94), (-w, w), (-w * 0.94, 0)])
            rows.append(np.column_stack([r, h + lift * np.array([1, 0, 1, 0, 1, 0, 1, 0])]))
        m.loft(rows, "shingle")
        m.loft([q[::-1] for q in rows[:2]], "legored")
        m.box(-1.8, 1.8, -0.2, 0.2, 9.0, 9.5, "copper")
        m.lathe([(0.75, 1.9), (0.72, 2.4), (0.62, 3.6), (0.3, 4.1), (0.1, 4.3)], "bronze", 14)
        m.solid(rect(-5, 5, -5, 5), 0, 8)
    yield m


def harborisland(city):
    """Harbor Island: Tom Ham's Lighthouse at the west end, whose light is a real aid to ships, and the restaurants and hotels."""
    x, y = 4520, -8010
    ring = ccw(city.outline(x, y, 0.8))
    c = ring.mean(0)
    m = Model("Tom Ham's Lighthouse", near=2600, clear=[ring])
    g = min(city.ground(*p) for p in ring)
    m.prism(ring, g - 0.5, g + 6.0, "sandwall", foot=g)
    hipped(m, ring, g + 6.0, 3.4, "shingle", 1.2, 6.0)
    m.solid(ring, g, g + 8)
    p = max(ring, key=lambda q: -q[0])  # its western corner, on the point
    p = p + (c - p) / np.linalg.norm(c - p) * 6
    with m.at(*p, g):
        m.loft([np.column_stack([circle(r, 8, start=22.5, end=382.5), np.full(8, h)]) for r, h in ((3.6, 0), (2.5, 12.5))], "white")
        m.prism(circle(3.3, 8, start=22.5, end=382.5), 12.5, 12.9, "legored", "legored", "legored")
        m.prism(circle(1.7, 8, start=22.5, end=382.5), 12.9, 15.3, "lampglass", foot=0)
        m.lathe([(2.2, 15.3), (0.3, 17.0), (0.05, 18.0)], "legored", 8)
        with m.detail(1):
            m.rail([(*q, 12.9) for q in circle(3.2, 9, start=22.5, end=382.4)], 1.0, "legored", 1.4, 2)
            for z0 in (3.5, 7.5):
                m.box(-0.4, 0.4, -3.3, -2.8, z0, z0 + 1.4, "pane")
        m.solid(circle(3, 8), 0, 17)
    yield m
    for name, spots in (("Harbor Island west", [(4760, -7895, "sandwall"), (4775, -7925, "sandwall"), (4920, -7895, "hotelwhite")]), ("Harbor Island hotels", [(5470, -7830, "hotelwhite"), (5550, -7830, "hotelwhite"), (5675, -7825, "shopwall"), (5865, -7850, "blankwall")])):
        m = Model(name, near=2200)
        many(m, city, spots)
        yield m


def embarcadero(city):
    """Waterfront Park (2014): pools the length of the County building with rows of arching jets, the play gardens and pergolas; and the
    restaurants on Portside Pier."""
    m = Model("Waterfront Park", near=1700)
    for y0, y1 in ((-8447, -8375), (-8362, -8318), (-8176, -8110)):
        g = city.ground(8363, (y0 + y1) / 2)
        pool(m, rect(8357, 8369, y0, y1), g, "stone", "water", 0.8)
        with m.detail(1):
            for y in np.arange(y0 + 3, y1 - 2, 3.4):
                for x, f in ((8357.6, 1), (8368.4, -1)):
                    arc = [(x + f * 5.2 * t, y, g + 0.2 + 4.0 * 4 * t * (1 - t) * 0.8) for t in np.linspace(0, 1, 7)]
                    m.tube(arc, [0.05, 0.07, 0.09, 0.11, 0.12, 0.12, 0.16], "spray", 4)
    # The playground on blue hills, under masts and nets.
    for x, y, r, paint in ((8405, -8392, 9, "southwest"), (8408, -8428, 13, "southwest"), (8426, -8384, 8, "skyblue")):
        g = city.ground(x, y)
        m.lathe([(r, g + 0.05), (r * 0.6, g + 0.5), (r * 0.2, g + 0.9), (0.1, g + 1.0)], paint, 18, x, y)
        m.tube([(x, y, g), (x + 0.6, y, g + 6.5)], 0.14, "legored", 6)
        for a in range(0, 360, 60):
            m.beam((x + 0.6, y, g + 6.3), (x + 0.62 * r * math.cos(math.radians(a)), y + 0.62 * r * math.sin(math.radians(a)), g + 0.4), 0.05, 0.05, "legoyellow")
    for x, y in ((8401, -8360), (8393, -8460)):
        ring = ccw(city.outline(x, y, 0.4))
        g = city.ground(x, y)
        m.clear.append(ring)
        m.prism(ring, g + 3.2, g + 3.5, "teak", "teak", "teak")
        for p in shrink(ring, 0.6):
            m.box(p[0] - 0.12, p[0] + 0.12, p[1] - 0.12, p[1] + 0.12, g, g + 3.2, "steel")
    about(m, city, "folk3", ((8363, -8335), (8380, -8400), (8330, -8300), (8330, -8420), (8410, -8410), (8440, -8250), (8270, -8380), (8268, -8480), (8266, -8300)))
    about(m, city, "bench", line((8350, -8440), (8350, -8330), 8), 90)
    about(m, city, "lantern", line((8262, -8480), (8262, -8230), 11))
    about(m, city, "umbrellablue", [(8385 + 5 * i, -8452) for i in range(6)])
    yield m
    m = Model("Portside Pier", near=2000)  # 2020: four restaurants under roofs that fold like waves, on the old Anthony's pier
    x0, x1, y0, y1 = 8219, 8252, -8566, -8504
    m.clear += [rect(x0 - 3, x1 + 1, y0 - 8, y1 + 3)]
    z = 4.2
    m.prism(rect(x0, x1, y0, y1), z - 1.2, z, "concrete", "concrete", "dark")
    for x in np.arange(x0 + 2, x1, 7.2):
        for y in np.arange(y0 + 3, y1, 9.4):
            m.tube([(x, y, -4), (x, y, z - 1.2)], 0.35, "concrete", 7)
    m.box(x0 + 4, x1 - 1, y0 + 6, y1 - 6, z, z + 4.6, "shopglass")
    m.box(x0 + 9, x1 - 1, y0 + 10, y1 - 16, z + 4.6, z + 8.6, "clearoffice")
    m.box(x0 + 2.5, x1, y0 + 4, y1 - 4, z + 4.4, z + 4.9, "white", "concrete", "teak")
    ridge = [(y0 + 6 + (y1 - y0 - 20) * t, z + 9.0 + (2.4 if k % 2 else 0)) for k, t in enumerate(np.linspace(0, 1, 9))]
    for (ya, za), (yb, zb) in zip(ridge, ridge[1:]):
        q = [(x0 + 6, ya, za), (x1 + 0.5, ya, za), (x1 + 0.5, yb, zb), (x0 + 6, yb, zb)]
        m.faces([q, q[::-1]], "white")
    m.solid(rect(x0 + 4, x1, y0 + 6, y1 - 6), z, z + 9)
    m.solid(rect(x0, x1, y0, y1), z - 1.2, z)
    about(m, city, "umbrella", [(x0 + 5 + 4.5 * i, y1 - 10 - 5 * j) for i in range(5) for j in range(2)], z=z + 4.9)
    m.prism(circle(9, 20, 8246, -8566), z - 1.2, z, "concrete", "wood", "dark")
    m.lathe([(5, z), (5, z + 4.2)], "shopglass", 20, 8246, -8566)
    m.lathe([(6.5, z + 4.2), (0.3, z + 6.4)], "white", 20, 8246, -8566)
    with m.detail(1):
        m.rail([(x1, y1, z), (x0, y1, z), (x0, y0, z), (x1 - 12, y0, z)], 1.1, "steel", 2.4, 3)
    words(m, "PORTSIDE PIER", (x1 + 0.6, -8535, z + 5.1), 0, 1.6, "southwest")
    yield m


def ferry(city):
    """Coronado Ferry Landing: red-roofed shops, the pier with the ferry from Broadway, the dinghy dock, and Peohe's on the point."""
    m = Model("Coronado Ferry Landing", near=2000)
    z = 3.4
    pier(m, [(8604, -10778, 3.6), (8583, -10712, z)], 5.0, "wood", "redwood", 8, 2, "white", 3)
    pier(m, [(8583, -10712, z), (8554, -10691, z)], 6.0, "wood", "redwood", 8, 2, "white", 0)
    with m.at(8600, -10703, 0, 40):
        m.box(-9, 9, -6, 6, 0.2, 1.1, "concrete", "seatgrey")
        m.beam((-16, -8, z), (-8, 0, 1.3), 2.0, 0.25, "steel")
    with m.at(8606, -10691, 0, -22):  # the ferry Cabrillo, 1990
        hull_ = lambda f, h: np.array([(-10 * f, -3.3 * f, h), (6 * f, -3.3 * f, h), (10.5 * f, 0, h), (6 * f, 3.3 * f, h), (-10 * f, 3.3 * f, h)])
        m.loft([hull_(0.86, -0.4), hull_(1, 1.6)], "white")
        m.loft([hull_(1.004, 1.0), hull_(1.006, 1.3)], "southwest")
        m.flat(hull_(1, 1.6)[:, :2], 1.6, "teak")
        m.box(-8.6, 5.0, -2.8, 2.8, 1.6, 3.9, "ferry", "white")
        m.box(-7.0, 2.0, -2.6, 2.6, 6.0, 6.15, "southwest", "southwest")
        m.box(2.0, 5.0, -2.0, 2.0, 3.9, 6.2, "ferry", "white")
        with m.detail(1):
            for u in (-6.8, -2.6, 1.6):
                for v in (-2.5, 2.5):
                    m.box(u - 0.05, u + 0.05, v - 0.05, v + 0.05, 3.9, 6.0, "white")
            m.rail([(2, -2.7, 3.9), (-8.5, -2.7, 3.9), (-8.5, 2.7, 3.9), (2, 2.7, 3.9)], 1.0, "white", 1.6, 2)
        m.tube([(3.2, 0, 6.2), (3.0, 0, 8.6)], 0.06, "white", 5)
        m.solid(hull_(1, 0)[:, :2], 0, 5)
    pier(m, [(8702, -10802, 2.8), (8712, -10776, 1.6)], 3.0, "concrete", "concrete", 9, 2, "steel", 0)
    pier(m, [(8690, -10748, 1.0), (8734, -10773, 1.0)], 5.0, "wood", "concrete", 9, 2, "steel", 0)
    for x, y, high in ((8565, -10815, 5.5), (8597, -10800, 4.5), (8595, -10828, 4.2), (8585, -10850, 5.0)):
        ring = ccw(city.outline(x, y, 0.6))
        g = min(city.ground(*p) for p in ring)
        m.clear.append(ring)
        m.prism(ring, g - 0.5, g + high, "delwall", foot=g)
        hipped(m, ring, g + high, 2.6, "brickred", 1.0, 4.5)
        c = ring.mean(0)
        m.lathe([(1.6, g + high + 2.4), (1.6, g + high + 4.4), (2.3, g + high + 4.4), (0.05, g + high + 6.6)], "brickred", 8, *c, smooth=False)
        m.solid(ring, g, g + high + 2)
    ring = ccw(city.outline(8690, -10845, 0.6))  # Peohe's: a fan of steep red roofs
    c, g = ring.mean(0), city.ground(8690, -10845)
    m.clear.append(ring)
    m.prism(ring, g - 0.5, g + 4.6, "shopglass", foot=g)
    for k in range(10):
        a0, a1 = math.radians(36 * k), math.radians(36 * k + 18)
        p, q, r = (c + 19 * np.array([math.cos(a), math.sin(a)]) for a in (a0 - 0.31, a1 - 0.31, a0 + 0.31))
        top = (*c, g + 10.5)
        m.triangles([[(*p, g + 4.2), (*q, g + 6.6), top], [(*q, g + 6.6), (*r, g + 4.2), top]], "brickred")
    m.solid(ring, g, g + 7)
    about(m, city, "umbrellared", [(8668 + 5 * i, -10815 - 4 * j) for i in range(3) for j in range(3)])
    about(m, city, "folk3", ((8600, -10790), (8580, -10800), (8560, -10770), (8640, -10800)))
    about(m, city, "lantern", line((8500, -10770), (8690, -10825), 9))
    yield m


def chicano(city):
    """Chicano Park: the columns of the bridge's ramps painted by the neighborhood since 1973, the kiosko, and the fountain."""
    m = Model("Chicano Park", near=1500)
    g = city.ground(11167, -10745)
    m.flat(circle(14, 28, 11166, -10746, ry=17), g + 0.1, "redmetal", [circle(8, 20, 11166, -10746, ry=10)])
    x, y = 11181, -10730  # the kiosko, like a small Aztec temple
    z = city.ground(x, y)
    m.clear.append(circle(6, 8, x, y))
    for k in range(3):
        m.prism(circle(5.2 - 0.7 * k, 6, x, y), z + 0.45 * k - 0.3, z + 0.45 * (k + 1), "terracotta", "stone")
    for p in circle(3.4, 6, x, y):
        m.box(p[0] - 0.3, p[0] + 0.3, p[1] - 0.3, p[1] + 0.3, z + 1.3, z + 4.6, "legored")
    m.prism(circle(4.6, 6, x, y), z + 4.6, z + 5.5, "tealseat", "terracotta", "orange")
    m.lathe([(3.2, z + 5.5), (0.1, z + 7.0)], "terracotta", 6, x, y, smooth=False)
    m.solid(circle(4, 6, x, y), z, z + 6)
    # The columns: T-shaped bents of concrete under the ramps, painted edge to edge.
    paints = (("blue", "ochre", "court"), ("court", "copper", "ochre"), ("green", "terracotta", "sandpale"), ("ochre", "blue", "terracotta"), ("bridgeblue", "ochre", "court"), ("terracotta", "sandpale", "blue"))
    ramp = [(11062, -10560), (11068, -10590), (11070, -10620), (11066, -10650), (11054, -10685), (11036, -10715), (11016, -10745), (11117, -10570), (11126, -10600), (11124, -10630), (11110, -10660), (11088, -10685), (11066, -10708), (11040, -10735), (11092, -10716), (11120, -10700), (11150, -10691), (11180, -10689), (11074, -10738), (11050, -10762)]
    for k, (x, y) in enumerate(ramp):
        z = city.ground(x, y)
        q = ramp[min(k + 1, len(ramp) - 1)] if k not in (6, 13, 17) else ramp[k - 1]
        turn = math.degrees(math.atan2(q[1] - y, q[0] - x))
        top = city.top(x, y, 2) or z + 12
        high = min(18.0, max(5.0, top - z - 2.4))
        a, b, c = paints[k % len(paints)]
        with m.at(x, y, z, turn):
            m.box(-0.75, 0.75, -1.7, 1.7, -0.5, high, "concrete")
            m.loft([np.array([(-0.8, -1.75, high - 2.6), (0.8, -1.75, high - 2.6), (0.8, 1.75, high - 2.6), (-0.8, 1.75, high - 2.6)]), np.array([(-0.8, -3.4, high), (0.8, -3.4, high), (0.8, 3.4, high), (-0.8, 3.4, high)])], "concrete")
            up = high - 2.7
            for f in (-1, 1):  # the painting: a field of colour, a rayed sun, a stepped pyramid and a border of key patterns
                put_ = lambda points, paint, lift: m.poly([((0.77 + lift) * f, v * f, h) for v, h in points], paint)
                put_([(-1.66, 0), (1.66, 0), (1.66, up), (-1.66, up)], a, 0)
                sun = up * 0.66
                put_([(1.5 * r * math.cos(t), sun + 1.5 * r * math.sin(t)) for r, t in zip([1, 0.62] * 10, np.linspace(0, 2 * math.pi, 20, endpoint=False))], b, 0.02)
                put_([(0.72 * math.cos(t), sun + 0.72 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 12, endpoint=False)], c, 0.04)
                with m.detail(1):
                    for j in range(5):
                        w = 1.5 - 0.26 * j
                        put_([(-w, 0.2 + 0.42 * j), (w, 0.2 + 0.42 * j), (w, 0.6 + 0.42 * j), (-w, 0.6 + 0.42 * j)], (c, b)[j % 2], 0.02)
                    for j in range(6):
                        v = -1.4 + 0.56 * j
                        put_([(v - 0.2, up - 0.55), (v + 0.2, up - 0.55), (v + 0.2, up - 0.15), (v - 0.2, up - 0.15)], ("white", c)[j % 2], 0.02)
            m.solid(rect(-0.8, 0.8, -1.8, 1.8), 0, high)
    about(m, city, "folk3", ((11150, -10750), (11180, -10750), (11060, -10640)))
    yield m


def malls(city):
    """Fashion Valley, Westfield UTC, the Mission Valley centres, and the Gaylord Pacific's glass atrium and water park at Chula Vista."""
    m = Model("Fashion Valley", near=1800)
    spots = [(8650, -3190), (8740, -3200), (8830, -3180), (8900, -3190), (8980, -3200), (8700, -3280), (8800, -3290), (8900, -3290), (8980, -3290), (8620, -3260), (8850, -3240)]
    many(m, city, spots, "stucco2", "photo", "pale", entry=3)
    about(m, city, "folk3", ((8800, -3235), (8870, -3240), (8740, -3240)))
    yield m
    m = Model("Westfield UTC", near=1800)
    spots = [(4560, 8230), (4640, 8250), (4720, 8240), (4800, 8220), (4560, 8150), (4640, 8160), (4720, 8150), (4800, 8140), (4600, 8080), (4680, 8080), (4760, 8070), (4840, 8080), (4880, 8180)]
    many(m, city, spots, "shopwall", "photo", "pale", entry=3)
    about(m, city, "folk3", ((4650, 8200), (4720, 8195), (4780, 8180)))
    yield m
    m = Model("Mission Valley center", near=1800)
    many(m, city, [(10380, -3060), (10480, -3080), (10570, -3090), (10650, -3090), (10450, -3000), (10550, -3010), (10650, -3010), (10730, -3080)], "stucco2", "photo", "pale", entry=3)
    yield m
    m = Model("Gaylord Pacific grounds", near=2400)  # 2025: wave pool, slides and lazy river west of the towers, newer than the photo
    x, y = 14732, -18752
    g = city.ground(x, y)
    t = np.linspace(0, 2 * math.pi, 30, endpoint=False)
    wave = lambda r, k: np.column_stack([x + r * np.cos(t) * (1 + 0.12 * np.sin(3 * t + k)), y + 0.7 * r * np.sin(t)])
    pool(m, wave(26, 0), g + 0.2, "sand", "pool", 2.0)
    for k, paint in enumerate(("legoyellow", "skyblue", "legored")):
        a = np.linspace(0, 4.4 * math.pi, 44)
        px, py = x - 36 - 7 * k, y + 14 - 9 * k
        m.tube([(px + 5 * math.cos(u), py + 5 * math.sin(u), g + 14 - 13 * u / a[-1]) for u in a], 0.75, paint, 7)
        m.tube([(px, py, g), (px, py, g + 14)], 0.35, "steel", 7)
    m.box(x - 51, x - 35, y - 3, y + 13, g + 13.6, g + 14, "wood")
    about(m, city, "umbrellablue", [(x - 34 + 4.6 * i, y - 26 - 4 * j) for i in range(10) for j in range(2)])
    yield m


def resorts(city):
    """What stands about the older landmarks: the Hotel del Coronado's lawns, Belmont Park's midway, and the cafe on piles at Seaport Village."""
    m = Model("Hotel del Coronado grounds", near=1600)
    g = city.ground(7760, -12825)
    with m.at(7753, -12836, g, -41):  # the long white tent by the south wing
        m.prism(rect(-33, 33, -8, 8), 0, 4.2, "sail")
        m.gable(-33, 33, -8, 8, 4.2, 3.2, "sail", "sail", 0.3)
        with m.detail(1):
            for u in np.arange(-30, 33, 6):
                for f in (-1, 1):
                    m.box(u - 1.8, u + 1.8, min(8 * f, 8.05 * f), max(8 * f, 8.05 * f), 0.6, 3.2, "clearglass")
        m.solid(rect(-33, 33, -8, 8), 0, 6)
    for x, y in ((7801, -12681), (7881, -12861)):  # fountains on the drive
        g = city.ground(x, y)
        pool(m, circle(3.4, 16, x, y), g, "stone")
        m.lathe([(0.4, g), (0.3, g + 1.6), (1.5, g + 1.9), (0.3, g + 2.0), (0.2, g + 2.8), (0.05, g + 3.4)], "stone", 10, x, y)
    about(m, city, "umbrella", [(7736 + 5 * i + 2.5 * (j % 2), -12856 - 4.4 * j) for i in range(5) for j in range(4)] + [(7700 + 4.6 * i, -12905 + 3 * i - 5 * j) for i in range(7) for j in range(3)])
    about(m, city, "umbrellared", [(7682 + 5 * i, -12868 - 6 * j) for i in range(3) for j in range(6)])
    about(m, city, "folk3", ((7760, -12880), (7720, -12890), (7690, -12920), (7890, -12850), (7800, -12700)))
    about(m, city, "lantern", [(7758 + 26 * math.cos(a), -12876 + 20 * math.sin(a)) for a in np.linspace(0, 5.6, 9)])
    yield m

    m = Model("Belmont Park midway", near=1700)
    for x, y, r, h, paint, roof in ((957, -2896, 6.4, 4.2, "white", "flag"), (909.5, -2835, 6.4, 3.2, "legored", "yellowsail"), (905, -2858, 4.0, 3.0, "southwest", "bluesail")):  # the carousel and two spinning rides
        g = city.ground(x, y)
        m.lathe([(r, g - 0.3), (r, g + 0.6)], "wood", 18, x, y)
        m.lathe([(r * 0.24, g + 0.6), (r * 0.2, g + h)], paint, 10, x, y)
        m.lathe([(r * 1.05, g + h), (r * 1.05, g + h + 0.7)], paint, 18, x, y)
        for k in range(12):
            m.lathe([(r * 1.1, g + h + 0.7), (0.1, g + h + 0.7 + r * 0.42)], (roof, "sail")[k % 2], 3, x, y, 30 * k, 30 * (k + 1))
        with m.detail(1):
            for k in range(10):
                a = math.radians(36 * k)
                px, py = x + r * 0.8 * math.cos(a), y + r * 0.8 * math.sin(a)
                m.box(px - 0.5, px + 0.5, py - 0.3, py + 0.3, g + 1.0, g + 1.9, ("legored", "southwest", "legoyellow", "tealseat")[k % 4])
                m.tube([(px, py, g + 0.6), (px, py, g + h)], 0.04, "gold", 4)
        m.solid(circle(r, 8, x, y), g, g + h + 1)
    x, y = 917, -2870  # the Beach Blaster, a pendulum on its frame
    g = city.ground(x, y)
    for f in (-1, 1):
        m.tube([(x - 5, y + 2.6 * f, g), (x, y + 1.2 * f, g + 12)], 0.3, "southwest", 7)
        m.tube([(x + 5, y + 2.6 * f, g), (x, y + 1.2 * f, g + 12)], 0.3, "southwest", 7)
    m.tube([(x, y, g + 12), (x + 5.5, y, g + 4.2)], 0.22, "legoyellow", 6)
    m.lathe([(2.6, g + 3.3), (2.6, g + 4.0)], "legored", 14, x + 5.8, y)
    m.box(x - 0.6, x + 0.6, y - 1.6, y + 1.6, g + 11.4, g + 12.8, "legored")
    for x0, y0 in ((968, -2888),):  # the arch on Mission Boulevard
        g = city.ground(x0, y0)
        for f in (-1, 1):
            m.box(x0 - 0.4, x0 + 0.4, y0 + 8 * f - 0.4, y0 + 8 * f + 0.4, g, g + 6.4, "southwest")
        m.box(x0 - 0.3, x0 + 0.3, y0 - 9, y0 + 9, g + 5.4, g + 7.8, "southwest")
        words(m, "BELMONT PARK", (x0 - 0.32, y0, g + 5.9), 180, 1.4, "lamp")
        words(m, "BELMONT PARK", (x0 + 0.32, y0, g + 5.9), 0, 1.4, "lamp")
    about(m, city, "folk3", ((935, -2880), (905, -2890), (896, -2830), (893, -2900), (830, -2830), (806, -2850)))
    about(m, city, "lantern", line((893, -2935), (893, -2810), 8))
    # The Plunge (1925), rebuilt in 2019 under a white roof with a strip of glass, and the arcades round it.
    ring, g, z = block(m, city, 850, -2870, "missionwall", "photo", 10.5, "white", 2, False)
    m.box(852, 860, -2888, -2838, z + 0.4, z + 1.5, "clearglass", "clearglass")
    many(m, city, [(880, -2820, "adobe"), (882, -2900, "adobe"), (825, -2915, "adobe"), (912, -2920, "adobe"), (945, -2925, "adobe"), (945, -2880, "adobe")])
    pool(m, [(813, -2811), (828, -2811), (828, -2796), (813, -2796)], city.ground(820, -2803), "pale", "pool")
    about(m, city, "umbrellablue", [(812 + 4.4 * i, -2826 - 4.4 * j) for i in range(4) for j in range(4)])
    yield m

    m = Model("San Diego Pier Cafe", near=1500)
    ring = ccw(city.outline(8387, -9695, 0.5))
    m.clear += [ring, city.outline(8368, -9648), circle(3, 8, 8368, -9648)]
    z = 4.4
    deck = shrink(ring, -2.4)
    m.prism(deck, z - 0.7, z, "redwood", "wood", "redwood")
    m.prism(ring, z, z + 3.6, "brickwall", foot=z)
    hipped(m, ring, z + 3.6, 3.4, "brickred", 0.9, 5.0)
    for p in [*deck, *shrink(ring, 3)]:
        m.beam((*p, -4), (*p, z - 0.7), 0.45, 0.45, "redwood")
    with m.detail(1):
        m.rail([(*p, z) for p in np.vstack([deck, deck[:1]])], 1.05, "white", 2.2, 3)
    m.solid(ring, z, z + 6)
    pier(m, [(8387, -9702, z), (8392, -9722, 3.8)], 4.5, "wood", "redwood", 7, 2, "white", 1)
    yield m


def san_diego(city):
    for build in (beaches, piers, shelter, harborisland, embarcadero, ferry, chicano, malls, resorts):
        yield from build(city)
