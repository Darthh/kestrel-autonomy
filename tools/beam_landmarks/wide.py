"""What the two wide squares add: San Diego's old neighborhoods and their signs, Point Loma, Mission Valley, San Diego State,
the Navy's ships and shipyards and the bayfront at Chula Vista; and round University City the Aventine, LPL Financial and
Qualcomm. Towers without a model of their own get a facade, balconies and a roof on the survey's outlines."""
import math

import numpy as np
import shapely

from . import navy, skyline
from .civic import cornice, flag, parapet, rect
from .kit import Model, area, ccw, circle, shrink


def oval(x, y, long, short, turn=0.0, n=48, square=0.8):
    """A rounded rectangle or an ellipse, `square` from 0.3 (nearly a rectangle) to 1 (an ellipse)."""
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    p = np.column_stack([long * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** square, short * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** square])
    a = math.radians(turn)
    return ccw(p @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]) + (x, y))


def level(ring, z):
    return np.column_stack([ring, np.full(len(ring), z)])


# The signs that hang over the main street of each neighborhood: where, which way the street runs and how far the posts stand apart.
SIGNS = {
    "HILLCREST": (110, 4361.7, 0, 20), "NORTH PARK": (2890, 4381.8, 0, 22), "KENSINGTON": (5200, 6025, 0, 20),
    "NORMAL HEIGHTS": (3900, 6034.9, 0, 20), "UNIVERSITY HEIGHTS": (1474.7, 5706, 90, 24), "CITY HEIGHTS": (5741, 4512, 0, 24),
    "LITTLE ITALY": (-598, 1625, 100, 18), "THE BOULEVARD": (2719, 5142.3, 0, 30), "BARRIO LOGAN": (1766, -1068, -39.5, 18),
}


def neighborhood(city, name):
    x, y, turn, wide = SIGNS[name]
    g = city.ground(x, y)
    m = Model(name.title() + " sign", near=1200)
    half = wide / 2
    colour, letters = {"HILLCREST": ("pale", "redlamp"), "LITTLE ITALY": ("navyblue", "lamp"), "BARRIO LOGAN": ("terracotta", "yellow")}.get(name, ("navyblue", "lamp"))
    with m.at(x, y, g, turn + 90):  # x runs across the street now
        for f in (-1, 1):
            m.lathe([(0.55, 0), (0.55, 1.0), (0.22, 1.2), (0.2, 7.6), (0.34, 7.8), (0.05, 8.6)], "steel", 8, f * half, 0)
            m.solid(rect(f * half - 0.5, f * half + 0.5, -0.5, 0.5), 0, 8)
        for lift, thick in ((5.6, 0.16), (7.7, 0.12)):
            m.tube([(half * u, 0, lift + 0.8 * (1 - u * u)) for u in np.linspace(-1, 1, 13)], thick, "steel", 6)
        k = min(0.42, (wide - 5) / (4 * len(name)))  # the size of a dot of its letters
        board = (4 * len(name) * k) / 2 + 0.7
        m.box(-board, board, -0.12, 0.12, 6.35, 6.35 + 5 * k + 0.9, colour)
        for s in (-90, 90):
            skyline.sign(m, name, (0, 0.13 * math.sin(math.radians(s)), 6.8), s, 5 * k, letters)
    return m


def watertower(city):
    """The North Park water tower (1924): 1.2 million gallons on a ring of steel legs."""
    x, y = 2597, 5035
    g = city.ground(x, y)
    m = Model("North Park water tower", clear=[circle(12, 16, x, y)], near=3500)
    with m.at(x, y, g):
        for k in range(12):
            a = math.radians(30 * k + 15)
            u = np.array([math.cos(a), math.sin(a)])
            m.beam((*(u * 9.4), 0), (*(u * 8.9), 21), 0.7, 0.7, "steel")
            b = a + math.radians(30)
            v = np.array([math.cos(b), math.sin(b)])
            with m.detail(1):
                for low, up in ((0.5, 7), (7, 14), (14, 21)):
                    m.beam((*(u * 9.2), low), (*(v * 9.2), up), 0.12, 0.12, "steel")
                    m.beam((*(v * 9.2), low), (*(u * 9.2), up), 0.12, 0.12, "steel")
                    m.beam((*(u * 9.2), up), (*(v * 9.2), up), 0.3, 0.3, "steel")
        m.lathe([(0.1, 16.5), (4.5, 17.4), (7.6, 19.4), (9.2, 22.5)], "silver", 32)
        m.lathe([(9.2, 22.5), (9.2, 35.5)], "silver", 32)
        m.lathe([(9.5, 35.4), (9.5, 35.8), (5, 38.6), (0.6, 40), (0.1, 41.2)], "silver", 32)
        m.tube([(0, 0, 0), (0, 0, 17)], 0.7, "steel", 10)
        m.tube([(10.4 * math.cos(a), 10.4 * math.sin(a), 23.4) for a in np.linspace(0, 2 * math.pi, 33)], 0.08, "steel", 4)
        m.solid(circle(9.4, 12), 17, 40)
        m.solid(circle(1, 6), 0, 17)
    return m


def oldlighthouse(city):
    """The Old Point Loma Lighthouse (1855): a sandstone cottage with its light on the roof, 128 m above the sea."""
    x, y = -7406, -4098
    g = city.ground(x, y)
    m = Model("Old Point Loma Lighthouse", clear=[circle(9, 12, x, y)], near=2500)
    with m.at(x, y, g, 12):
        m.box(-6.1, 6.1, -4, 4, 0, 5.6, "white")
        for f in (-1, 1):
            for x0 in (-4, 0, 4):
                for z in (1.1, 3.7):
                    m.box(x0 - 0.45, x0 + 0.45, f * 4.02 - 0.04, f * 4.02 + 0.04, z, z + 1.5, "pane")
        m.gable(-6.1, 6.1, -4, 4, 5.6, 2.9, "shingle", "white", 0.5)
        for f in (-1, 1):
            m.box(f * 5.2 - 0.5, f * 5.2 + 0.5, -0.5, 0.5, 5.6, 9.6, "brick")
        m.lathe([(1.65, 5.6), (1.6, 10.2)], "white", 16)
        m.lathe([(2.3, 10.2), (2.3, 10.5)], "black", 16)
        m.flat(circle(2.3, 16), 10.5, "black")
        m.lathe([(1.35, 10.5), (1.35, 12.7)], "lampglass", 12)
        m.lathe([(1.6, 12.7), (1.1, 13.5), (0.25, 13.9), (0.1, 14.6)], "black", 12)
        with m.detail(1):
            m.tube([(2.2 * math.cos(a), 2.2 * math.sin(a), 11.4) for a in np.linspace(0, 2 * math.pi, 17)], 0.04, "black", 4)
        m.box(-11, -7.5, -2.5, 2.5, 0, 2.8, "white", "shingle")
        m.solid(rect(-6.1, 6.1, -4, 4), 0, 8.5)
        m.solid(circle(1.7, 8), 8.5, 13.8)
    return m


def cabrillo(city):
    """Cabrillo's statue over the harbour, and the new lighthouse at the foot of Point Loma."""
    x, y = city.spot(32.67336, -117.23935)
    g = city.ground(x, y)
    m = Model("Cabrillo statue", near=1200)
    with m.at(x, y, g):
        m.prism(circle(6, 24), 0, 0.5, "stone", "stone")
        m.box(-1.3, 1.3, -1.3, 1.3, 0.5, 2.1, "stone")
        m.lathe([(0.95, 2.1), (0.8, 3.6), (0.62, 4.6), (0.78, 5.5), (0.35, 6.0), (0.3, 6.2), (0.36, 6.5), (0.05, 6.8)], "sandpale", 10)
        m.solid(circle(1.3, 8), 0, 6.8)
    yield m
    x, y = city.spot(32.66516, -117.24268)
    g = city.ground(x, y)
    m = Model("New Point Loma Lighthouse", clear=[circle(7, 12, x, y)], near=2500)
    with m.at(x, y, g):
        for f in range(4):
            with m.at(0, 0, 0, 90 * f + 45):
                m.beam((4.6, 0, 0), (1.5, 0, 17), 0.3, 0.3, "white")
            with m.at(0, 0, 0, 90 * f), m.detail(1):
                for low, up in ((0, 6), (6, 11.5), (11.5, 17)):
                    w = lambda z: 3.25 - 2.2 * z / 17
                    m.beam((w(low), -w(low), low), (w(up), w(up), up), 0.12, 0.12, "white")
                    m.beam((w(low), w(low), low), (w(up), -w(up), up), 0.12, 0.12, "white")
                    m.beam((w(up), -w(up), up), (w(up), w(up), up), 0.16, 0.16, "white")
        m.lathe([(1.0, 0), (1.0, 17)], "white", 12)
        m.lathe([(2.4, 17), (2.4, 17.3)], "white", 16)
        m.flat(circle(2.4, 16), 17.3, "white")
        m.lathe([(1.3, 17.3), (1.3, 19.7)], "lampglass", 12)
        m.lathe([(1.6, 19.7), (0.3, 21), (0.05, 22)], "black", 12)
        m.solid(circle(3, 8), 0, 21)
    yield m


def fortrosecrans(city):
    """Fort Rosecrans National Cemetery: rows of white marble on both sides of the road along the spine of Point Loma."""
    m = Model("Fort Rosecrans National Cemetery", near=700)

    def stones(s):
        for row in range(4):
            for k in range(12):
                x, y = 1.55 * k - 8.5, 3.1 * row - 4.6
                s.box(x - 0.17, x + 0.17, y - 0.06, y + 0.06, -0.3, 0.72, "white")
    m.part("stones", stones)
    lawns = [shapely.Polygon(p) for p in ([(-7905, -2260), (-7805, -2260), (-7785, -2700), (-7745, -3050), (-7790, -3050), (-7880, -2700)],
                                          [(-7740, -2320), (-7685, -2420), (-7610, -2580), (-7600, -2900), (-7690, -2850), (-7745, -2560)])]
    lanes = shapely.union_all([shapely.LineString(p) for p in ([(-7845, -2160), (-7819, -2680), (-7784, -2890), (-7700, -3060)], [(-7745, -2300), (-7718, -2430), (-7662, -2570), (-7690, -2670), (-7745, -2690)],
                                                               [(-7690, -2890), (-7680, -2830), (-7635, -2830), (-7625, -2930), (-7650, -2950), (-7690, -2890)], [(-7785, -2900), (-7690, -2880)])]).buffer(9)
    for x, y in ((x, y) for x in np.arange(-7900, -7590, 20.5) for y in np.arange(-3045, -2260, 14.0)):
        plot = shapely.box(x - 9, y - 6, x + 9, y + 6)
        if any(lawn.contains(plot) for lawn in lawns) and not lanes.intersects(plot):
            m.place("stones", x, y, city.ground(x, y), 0)
    x, y = -7722, -2262
    g = city.ground(x, y)
    m.tube([(x, y, g), (x, y, g + 24)], [0.22, 0.1], "white", 8)
    flag(m, x, y, g + 23.6, 5)
    x, y = -7650, -2880  # the obelisk to the men of the USS Bennington
    g = city.ground(x, y)
    m.loft([level(np.array([(x - h, y - h), (x + h, y - h), (x + h, y + h), (x - h, y + h)]), g + z) for z, h in ((-0.5, 1.5), (20, 0.9), (22, 0.05))], "stone")
    return m


def serra(city):
    """The Junipero Serra Museum (1929) on Presidio Hill: white walls, arches and a tower over Old Town."""
    x, y = -2947, 5613
    ring = city.outline(x, y, 0.8)
    g = city.ground(x, y)
    m = Model("Junipero Serra Museum", clear=[ring], near=3500)
    a, b = max(zip(ring, np.roll(ring, -1, 0)), key=lambda e: np.linalg.norm(e[1] - e[0]))
    turn = math.degrees(math.atan2(*(b - a)[::-1]))
    c = ring.mean(0)
    with m.at(*c, g, turn):
        m.wall((-20, -5.5), (20, -5.5), 0, 9.5, "white", [(3 + 5.8 * k, 6.4 + 5.8 * k, 1.0, 6.6, True) for k in range(6)], "pane", 0.6)
        m.wall((20, 5.5), (-20, 5.5), 0, 9.5, "white", [(3 + 5.8 * k, 5 + 5.8 * k, 3.4, 6.4, True) for k in range(6)], "pane", 0.6)
        for f in (-1, 1):
            m.faces([[(20 * f, -5.5 * f, 0), (20 * f, 5.5 * f, 0), (20 * f, 5.5 * f, 9.5), (20 * f, -5.5 * f, 9.5)]], "white")
        m.gable(-20, 20, -5.5, 5.5, 9.5, 2.4, "tile", "white", 0.6)
        m.box(-30, -20, -4.5, 6.5, 0, 6.2, "white")
        m.gable(-30, -20, -4.5, 6.5, 6.2, 1.8, "tile", "white", 0.5)
        tower = rect(20, 28, -4, 4)
        m.prism(tower, 0, 15.4, "white")
        for p, q in zip(tower, np.roll(tower, -1, 0)):
            m.wall(p, q, 15.4, 20.6, "white", [(0.9, 3.4, 0.7, 4.2, True), (4.6, 7.1, 0.7, 4.2, True)], None, 0.5)
        cornice(m, tower, 15.1, 0.3, 0.4, "white")
        m.hip(20, 28, -4, 4, 20.6, 2.2, "tile", 0.6)
        m.solid(rect(-30, 20, -5.5, 6.5), 0, 11)
        m.solid(tower, 0, 22)
    fx, fy = c + np.array([34, -30])
    fg = city.ground(fx, fy)
    m.tube([(fx, fy, fg), (fx, fy, fg + 28)], [0.25, 0.1], "white", 8)
    flag(m, fx, fy, fg + 27.6, 4.6)
    return m


def alcala(city):
    """Mission San Diego de Alcala (1769, rebuilt in 1931): the white front and the bell wall with its five bells."""
    x, y = 5221, 8420
    ring = city.outline(x, y, 0.8)
    g = city.ground(x, y)
    m = Model("Mission San Diego de Alcala", clear=[ring], near=3000)
    a, b = max(zip(ring, np.roll(ring, -1, 0)), key=lambda e: np.linalg.norm(e[1] - e[0]))
    ahead = (b - a) / np.linalg.norm(b - a)
    turn = math.degrees(math.atan2(ahead[1], ahead[0]))
    if math.cos(math.radians(turn)) > 0:  # the front faces south-west, down the valley
        turn += 180
    c = ring.mean(0)
    with m.at(*c, g, turn):
        m.box(-23, 21, -5.8, 5.8, 0, 8.6, "white")
        m.gable(-23, 21, -5.8, 5.8, 8.6, 2.5, "tile", "white", 0.5)
        for f in (-1, 1):
            for x0 in np.arange(-18, 18, 7.0):
                m.box(x0, x0 + 1.6, f * 5.82 - 0.05, f * 5.82 + 0.05, 4.6, 6.8, "pane")
                with m.detail(1):
                    m.box(x0 + 3, x0 + 4.6, min(f * 5.8, f * 7.2), max(f * 5.8, f * 7.2), 0, 5.2, "white")
        front = [(21.6, -7.4, 0), (21.6, 7.4, 0), (21.6, 7.4, 8.4), (21.6, 6.4, 9.4), (21.6, 4.6, 9.8), (21.6, 3.8, 11.4), (21.6, 1.8, 12.6), (21.6, 0, 13.0),
                 (21.6, -1.8, 12.6), (21.6, -3.8, 11.4), (21.6, -4.6, 9.8), (21.6, -6.4, 9.4), (21.6, -7.4, 8.4)]
        m.poly(front, "white")
        m.poly([(20.6, p[1], p[2]) for p in front][::-1], "white")
        m.faces([[(20.6, *p[1:]), (20.6, *q[1:]), q, p] for p, q in zip(front, front[1:] + front[:1])][:], "white")
        m.poly([(21.66, 1.5 * u, 0.1 + v) for u, v in ((-1, 0), (1, 0), (1, 3.4), (0.7, 4.3), (0, 4.7), (-0.7, 4.3), (-1, 3.4))], "redwood")
        m.poly([(21.66, 0.8 * u, 6.8 + 0.9 * v) for u, v in ((-1, 0), (1, 0), (1, 1.6), (0, 2.4), (-1, 1.6))], "pane")
        m.solid(rect(-23, 21.6, -5.8, 5.8), 0, 11)
        # The campanario, 14 m high, with its bells in three rows of arches.
        for z0, z1, w, holes in ((0, 5.8, 4.6, ()), (5.8, 9.0, 4.6, (-2.1, 2.1)), (9.0, 12.0, 3.6, (-1.6, 1.6)), (12.0, 14.6, 1.9, (0,))):
            y0 = -12.6
            for s in (1, -1):
                p, q = ((20.6 + 0.7 * s, y0 - w * s), (20.6 + 0.7 * s, y0 + w * s))
                m.wall(p, q, z0, z1, "white", [(w + h * s - 0.95, w + h * s + 0.95, 0.4, 2.4, True) for h in sorted(holes, key=lambda h: h * s)], None, 1.4)
            for f in (-1, 1):
                m.faces([[(20.6 - 0.7 * f, y0 + w * f, z0), (20.6 + 0.7 * f, y0 + w * f, z0), (20.6 + 0.7 * f, y0 + w * f, z1), (20.6 - 0.7 * f, y0 + w * f, z1)][::-1]], "white")
            m.flat(rect(19.9, 21.3, y0 - w, y0 + w), z1, "white")
            with m.detail(1):
                for h in holes:
                    m.lathe([(0.62, z0 + 1.0), (0.42, z0 + 1.35), (0.34, z0 + 1.9), (0.05, z0 + 2.1)], "bronze", 10, 20.6, y0 + h)
        m.solid(rect(19.9, 21.3, -17.2, -8), 0, 14)
        m.box(20.45, 20.75, -12.7, -12.5, 14.6, 16.6, "iron")
        m.box(20.45, 20.75, -13.2, -12.0, 15.6, 15.8, "iron")
        # The quadrangle behind the church.
        for box in ((-23, 17, -30, -24), (-23, -17, -24, -6)):
            x0, x1, y0, y1 = box
            m.box(x0, x1, y0, y1, 0, 4.2, "white")
            (m.gable if x1 - x0 > y1 - y0 else m.hip)(x0, x1, y0, y1, 4.2, 1.5, "tile")
            m.solid(rect(*box), 0, 5.4)
    return m


def sdsu(city):
    """San Diego State: Hepner Hall's bell tower (1931), the arena and the baseball stadium's lights."""
    x, y = 8464, 7476
    ring = city.outline(x, y, 0.8)
    g = city.ground(x, y)
    m = Model("Hepner Hall", clear=[ring], near=3000)
    m.prism(ring, g, g + 11.5, "delwall", foot=g)
    m.flat(ring, g + 11.5, "tile")
    parapet(m, ring, g + 11.5, 0.7, "white")
    cornice(m, ring, g + 10.9, 0.4, 0.5, "white")
    m.solid(ring, g, g + 12)
    c = ring.mean(0)
    with m.at(*c, g):
        for w, z0, z1 in ((4.2, 0, 21), (3.6, 21, 27.5), (2.6, 27.5, 31.5)):
            box = rect(-w, w, -w, w)
            for p, q in zip(box, np.roll(box, -1, 0)):
                m.wall(p, q, z0, z1, "white", [(w - 1.1, w + 1.1, (z1 - z0) * 0.3, (z1 - z0) * 0.82, True)] if z0 else [], None, 0.5)
            m.flat(box, z1, "white")
            cornice(m, box, z1 - 0.3, 0.35, 0.5, "white")
        m.dome(2.3, 2.2, 31.5, "bluetile", 16)
        m.tube([(0, 0, 33.6), (0, 0, 36)], 0.08, "goldtile", 4)
        m.solid(rect(-4.2, 4.2, -4.2, 4.2), 0, 33)
    yield m
    x, y = city.spot(32.77334, -117.07432)
    ring = city.outline(x, y, 1.2)
    g = city.ground(x, y)
    if 5000 < area(ring) < 16000:
        c, top = ring.mean(0), g + 13
        m = Model("Viejas Arena", clear=[ring], near=3000)
        m.prism(shrink(ring, 3), g - 2, top - 3, "shopglass", foot=g)
        m.prism(ring, top - 3, top, "white", bottom="white")
        steps = [level(c + (ring - c) * f, top + 5.0 * math.sqrt(max(0, 1 - f * f))) for f in (1.0, 0.85, 0.65, 0.42, 0.2)]
        m.loft(steps, "white", smooth=True)
        m.poly(steps[-1], "white")
        with m.detail(1):
            for p in ring[:: max(1, len(ring) // 24)]:
                m.beam((*p, g - 2), (*p, top - 3), 0.8, 0.8, "pale")
        m.solid(ring, g - 2, top + 3)
        yield m


def stadium(city):
    """Snapdragon Stadium (2022): a sunken bowl of 35,000 seats, the tall west stand with its suites, the upper deck in the
    east, and the open plazas at the corners. The survey is older and still has the stadium it replaced."""
    x, y = 3713, 8348
    g = city.ground(3713, 8180)  # the plaza's height
    old = circle(175, 40, 3905, 8290)
    m = Model("Snapdragon Stadium", clear=[old, circle(130, 40, x, y)], near=4000)
    ring = lambda long, short, z: level(oval(0, 0, long, short, 0, 64, 0.42), z)
    with m.at(x, y, g, -6.7):  # x runs east, y to the north
        m.flat(oval(0, 0, 46, 66, 0, 64, 0.3), 0.55, "turf")
        with m.detail(1):
            for k in range(-5, 6, 2):
                m.flat(rect(-34, 34, 9.1 * k - 4.55, 9.1 * k + 4.55), 0.6, "turf2")
            for a, b in (((-34, -52), (34, -52)), ((34, -52), (34, 52)), ((34, 52), (-34, 52)), ((-34, 52), (-34, -52)), ((-34, 0), (34, 0))):
                navy.stripe(m, a, b, 0.4, 0.66, "white")
        # The lower bowl, in steps of seats that rise all the way round.
        rows = 9
        for k in range(rows):
            a, b, z = 46 + 2.5 * k, 66 + 2.3 * k, 1.6 + 1.35 * k
            low, up = ring(a, b, z), ring(a + 2.5, b + 2.3, z)
            m.loft([low + [0, 0, -1.35], low], "pale")
            m.faces(np.stack([low, np.roll(low, -1, 0), np.roll(up, -1, 0), up], 1)[:, ::-1], "silver")
        a, b, z = 46 + 2.5 * rows, 66 + 2.3 * rows, 1.6 + 1.35 * (rows - 1)
        m.loft([ring(a, b, -1), ring(a, b, z)], "shopwall")
        m.loft([ring(a, b, z), ring(a, b, z + 1.1)], "dark")
        m.solid(oval(0, 0, a, b, 0, 32, 0.42), -1, 2)
        for x0, x1 in ((a - 16, a + 2), (-a - 2, -a + 16)):
            m.solid(rect(x0, x1, -60, 60), 0, z)
        # The upper deck in the east, on raking steel, and the suites, press box and loge in the west.
        for f, long, steps, z0 in ((1, 62, 13, 15.5), (-1, 56, 8, 22.0)):
            for k in range(steps):
                u, z1 = f * (66 + 1.7 * k), z0 + 0.95 * k
                m.box(min(u, u + f * 1.7), max(u, u + f * 1.7), -long, long, z1 - 0.95, z1, "pale", "silver" if f > 0 else "red")
            far, up = 66 + 1.7 * steps, z0 + 0.95 * steps
            under = [(f * 64, -long, z0 - 1.6), (f * far, -long, up - 2), (f * far, long, up - 2), (f * 64, long, z0 - 1.6)]
            m.poly(under if f < 0 else under[::-1], "steel")
            for y0 in np.linspace(-long + 2, long - 2, 13):
                m.beam((f * (far - 4), y0, -0.5), (f * (far - 1), y0, up - 1.5), 0.9, 0.9, "dark")
                m.beam((f * 70, y0, -0.5), (f * (far - 1), y0, up - 3), 0.5, 0.7, "dark")
            for e in (-1, 1):
                m.poly([(f * p, e * long, q) for p, q in ((66, z0 - 1.6), (far, up - 2), (far, up), (66, z0))][::e * f], "pale")
            m.solid(rect(min(f * 66, f * far), max(f * 66, f * far), -long, long), 0, up)
        m.box(-92, -67, -58, 58, 0, 20.5, "clearoffice", "gravel")
        for z in (5.2, 10.4, 15.6, 20.2):
            m.box(-92.6, -66.6, -58.6, 58.6, z, z + 0.7, "dark")
        m.box(-95, -80, -58, 58, 30.5, 36.5, "clearoffice", "gravel")  # press and club level under the roof
        m.box(-97, -62, -60, 60, 36.5, 37.6, "white", bottom="steel")
        for y0 in np.linspace(-56, 56, 9):
            m.beam((-94, y0, 0), (-94, y0, 36.5), 0.9, 0.9, "dark")
        m.solid(rect(-97, -67, -60, 60), 0, 37)
        with m.at(-97.2, 0, 27):
            skyline.sign(m, "SNAPDRAGON STADIUM", (0, 0, 0), 180, 5, "lamp")
        with m.at(92.5, 0, 17):
            skyline.sign(m, "SNAPDRAGON", (0, 0, 0), 0, 5, "redlamp")
        m.box(-22, 22, 92, 94, 14, 26, "dark")  # the big screen in the north
        m.faces([[(20.5, 91.9, 15), (-20.5, 91.9, 15), (-20.5, 91.9, 25), (20.5, 91.9, 25)]], "screen")
        for x0 in (-18, 18):
            m.beam((x0, 93, 0), (x0, 93, 14), 1.4, 1.4, "dark")
        for x0, y0 in ((-82, -76), (-82, 76), (84, -76), (84, 76)):
            m.lathe([(0.9, 0), (0.5, 46)], "steel", 8, x0, y0)
            m.solid(circle(1, 6, x0, y0), 0, 48)
            with m.at(x0, y0, 46, math.degrees(math.atan2(-y0, -x0))):
                m.box(-0.4, 0.4, -5, 5, -1, 5, "steel")
                m.faces([[(0.5, -4.7, -0.6), (0.5, 4.7, -0.6), (0.5, 4.7, 4.6), (0.5, -4.7, 4.6)]], "lamp")
        for x0, x1, y0, y1 in ((-60, -34, 98, 110), (-24, 6, 100, 111), (26, 52, 98, 109), (-70, -46, -112, -99), (-8, 30, -112, -100), (100, 112, -40, -16), (100, 112, 8, 34)):  # the food halls round it
            m.box(x0, x1, y0, y1, 0, 6.4, "shopwall", "gravel")
            m.solid(rect(x0, x1, y0, y1), 0, 6.4)
    return m


def crest(m, ring, z, text, high, material="lamp", both=True):
    """A company's name near the top of a building, on its longest wall and on the one across from it."""
    walls = sorted(skyline.edges(ring, 8), key=lambda e: -e[4])
    first = walls[0]
    for a, b, ahead, out, length in [first] + ([w for w in walls[1:] if w[3] @ first[3] < -0.8][:1] if both else []):
        size = min(high, 5 * (length * 0.86) / (4 * len(text) - 1))
        skyline.sign(m, text, (*((a + b) / 2 + out * 0.25), z), math.degrees(math.atan2(out[1], out[0])), size, material)


# Offices and hotels with a look or a name of their own: a point in each, its facade, its base and its extras, then the sign.
SAN_DIEGO = [
    ((424, 160), "Sempra headquarters", "silverglass", "podium", dict(bands=(3.9, "white")), ("SEMPRA", 4.6)),
    ((5422, -8937), "Gaylord Pacific Resort", "resident", "shopglass", dict(balcony=3.1), ("GAYLORD PACIFIC", 5.5)),
]
LA_JOLLA = [
    ((3933, 1675), "LPL Financial", "silverglass", "shopglass", dict(bands=(4.0, "white"), fins=(6.0, "pale")), ("LPL FINANCIAL", 4.6)),
    ((3946, 1550), "La Jolla Commons", "silverglass", "shopglass", dict(bands=(4.0, "white")), None),
    ((4030, 1555), "La Jolla Commons east", "clearoffice", "shopglass", dict(bands=(4.0, "white")), None),
    ((3837, 1699), "One La Jolla Center", "bayblue", "podium", dict(bands=(4.0, "pale")), None),
    ((3744, 1589), "The Plaza north", "bluegreen", "podium", dict(bands=(3.9, "silver")), None),
    ((3750, 1505), "The Plaza south", "bluegreen", "podium", dict(bands=(3.9, "silver")), None),
    ((4794, 3887), "Qualcomm headquarters", "silverglass", "podium", dict(bands=(4.0, "white")), ("QUALCOMM", 5.5)),
    ((5035, 4682), "Qualcomm Pacific Center", "bayblue", "podium", dict(bands=(4.0, "white")), ("QUALCOMM", 5.0)),
    ((2021, 1080), "Aventine offices", "copperglass", "rosegranite", dict(bands=(4.0, "rose")), None),
]


def named(city, places):
    for at, name, facade, base, extra, words in places:
        m = skyline.tower(city, at, name, facade, base, extra)
        if m:
            if words:
                ring, z1 = max(((r, z) for r, _, z in skyline.merge(city.parts(*at))), key=lambda p: p[1])
                crest(m, ring, z1 - words[1] - 1.2, *words)
            yield m


def hyatt(city):
    """The Hyatt Regency at the Aventine (1989), by Michael Graves: a rose tower with round windows and a stepped, vaulted
    top, its long wing, and the round health club behind."""
    x, y = 1861, 1085
    g = city.ground(1890, 1060)
    outline = city.outline(1890, 1106, 1.0)
    club = city.outline(1955, 1103, 0.6)
    m = Model("Hyatt Regency La Jolla", clear=[outline, club], near=3500)
    with m.at(1890, 1106, g, -2):
        m.box(-34, 36, -14, 14, 0, 31, "rosegranite", "gravel")
        cornice(m, rect(-34, 36, -14, 14), 30, 0.8, 1.0, "rose")
        cornice(m, rect(-34, 36, -14, 14), 7, 0.6, 0.8, "terracotta")
        parapet(m, rect(-34, 36, -14, 14), 31, 1.1, "rose")
        m.solid(rect(-34, 36, -14, 14), 0, 32)
    with m.at(x, y, g, 0):
        tower = rect(-15, 15, -15, 15)
        m.box(-17, 17, -17, 17, 0, 12, "terracotta", "gravel")
        m.prism(tower, 12, 49, "granderose", "rose")
        for z, out in ((12, 0.7), (45.4, 0.9), (48.6, 1.3)):
            cornice(m, tower, z, out, 1.0, "terracotta")
        for turn in (0, 90, 180, 270):
            with m.at(0, 0, 0, turn), m.detail(1):
                for h in np.linspace(-9, 9, 4):  # the round windows under the cornice
                    disc = circle(1.25, 14)
                    m.poly([(15.08, h + u, 42.6 + v) for u, v in disc], "pane")
                m.box(14.9, 15.7, -4.2, 4.2, 14, 40, "terracotta")
                m.faces([[(15.75, -3.2, 15), (15.75, 3.2, 15), (15.75, 3.2, 39), (15.75, -3.2, 39)]], "darkglass")
        m.box(-11, 11, -11, 11, 49.6, 54, "granderose", "rose")
        cornice(m, rect(-11, 11, -11, 11), 53.6, 0.8, 0.8, "terracotta")
        m.hip(-11, 11, -11, 11, 54.4, 6.6, "copper", 0.8)
        m.solid(rect(-17, 17, -17, 17), 0, 12)
        m.solid(tower, 12, 50)
        m.solid(rect(-11, 11, -11, 11), 50, 58)
        with m.at(0, -15.9, 36.5):
            skyline.sign(m, "HYATT", (0, 0, 0), -90, 3.6, "lamp")
    with m.at(1952, 1105, city.ground(1952, 1105)):
        m.lathe([(17.8, 0), (17.8, 14)], "rosegranite", 40)
        m.lathe([(18.6, 14), (18.6, 15.2)], "bluetile", 40)
        m.flat(circle(18.6, 40), 15.2, "bluetile")
        m.lathe([(14.2, 15.2), (14.2, 17)], "terracotta", 32)
        m.flat(circle(14.2, 32), 17, "court")
        m.solid(circle(17.8, 20), 0, 17)
    return m


def sungod(city):
    """Niki de Saint Phalle's Sun God (1983), the bird on its arch at UC San Diego."""
    x, y = city.spot(32.87863, -117.23975)
    g = city.ground(x, y)
    m = Model("Sun God", near=900)
    with m.at(x, y, g, -90):
        for f in (-1, 1):
            m.box(-0.8, 0.8, min(f * 1.0, f * 2.2), max(f * 1.0, f * 2.2), 0, 3.8, "concrete")
        m.box(-0.9, 0.9, -2.4, 2.4, 3.8, 4.7, "concrete")
        m.lathe([(0.7, 4.7), (1.3, 5.6), (1.0, 6.9), (0.6, 7.5)], "blue", 12)
        m.lathe([(0.65, 7.5), (0.7, 8.0), (0.1, 8.6)], "goldtile", 12)
        for f in (-1, 1):
            m.poly([(0.1, f * a, b) for a, b in ((0.9, 6.0), (3.0, 7.0), (3.3, 7.8), (2.2, 7.5), (0.9, 7.0))][::f], "red")
            m.poly([(0.0, f * a, b) for a, b in ((0.9, 6.0), (3.0, 7.0), (3.3, 7.8), (2.2, 7.5), (0.9, 7.0))][::-f], "green")
        m.poly([(0.75, 0, 7.6), (1.5, 0, 7.8), (0.75, 0, 8.1)], "yellow")
        m.poly([(0.75, 0, 8.1), (1.5, 0, 7.8), (0.75, 0, 7.6)], "yellow")
    return m


def towers(city, models, least):
    """A facade, balconies and a roof for every other building that stands `least` metres tall, chosen by where it stands."""
    taken = shapely.STRtree([shapely.make_valid(shapely.Polygon(r)) for m in models for r in m.clear])
    homes = [("resident", "podium", dict(balcony=3.0)), ("resident2", "podium", dict(balcony=2.9)), ("tanresident", "podium", dict(balcony=3.0)),
             ("hotelwhite", "podium", dict(bands=(3.1, "pale")))]
    offices = [("silverglass", "podium", dict(bands=(3.9, "silver"))), ("stonetower", "podium", dict(fins=(3.0, "stone"))),
               ("darkglass", "podium", dict(fins=(1.5, "dark"))), ("greytower", "podium", dict(bands=(4.0, "pale"))),
               ("clearoffice", "shopglass", dict(bands=(4.6, "white")))]
    for x, y, _ in city.tall(least):
        ring = city.outline(x, y)
        if len(taken.query(shapely.Polygon(ring), predicate="intersects")) or not 220 < area(ring) < 9000 or np.linalg.norm(np.ptp(ring, 0)) > 220:
            continue
        pick = int(abs(x)) * 31 + int(abs(y)) * 17
        kinds = offices if pick % 10 < 5 else homes
        m = skyline.tower(city, (x, y), f"Tower at {x:.0f}, {y:.0f}", *kinds[pick // 10 % len(kinds)])
        if m:
            yield m


def san_diego(city):
    for name in SIGNS:
        yield neighborhood(city, name)
    for build in (watertower, oldlighthouse, fortrosecrans, serra, alcala, stadium):
        yield build(city)
    for build in (cabrillo, sdsu):
        yield from build(city)
    yield from named(city, SAN_DIEGO)
    yield from navy.fleet()


def la_jolla(city):
    yield hyatt(city)
    yield sungod(city)
    yield from named(city, LA_JOLLA)
