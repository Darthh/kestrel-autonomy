"""Florida Sim's landmarks, from Homestead to Havana. build_florida.py packs them into landmarks.bin. Places and outlines are the map's, what
stands on the Florida side was placed on the photos of 2025, and heights are published figures or estimates."""
import math

import numpy as np
import shapely

from . import floridabases, havanaport, planes, props, ships, skyline, squadrons, wide, yard  # noqa: F401 (the paints of the props come before any of this file's)
from .civic import cornice, flag, parapet, rect
from .kit import Model, area, ccw, circle, shrink
from .pieces import block, box_of, fine, halves, hipped, seats, tiled

LEVEL = lambda ring, z: np.column_stack([ring, np.full(len(ring), z)])


# Florida.

def falcon(s):
    """An F-16C of the 482nd Fighter Wing, 15 m by 9.9 m, nose to +x."""
    top, low = "ghosttop", "ghostlow"
    squadrons.skin(s, [(-6.6, 0.55, 0.55, 2.0), (-4.5, 0.85, 0.75, 2.0), (-1.0, 1.05, 0.85, 1.95, 0.3), (2.0, 0.95, 0.85, 2.0, 0.3), (4.4, 0.62, 0.6, 2.2), (6.3, 0.35, 0.32, 2.15), (7.6, 0.03, 0.03, 2.1)], top, low, 10)
    s.tube([(-7.3, 0, 2.0), (-6.4, 0, 2.0)], [0.45, 0.58], "nozzle", 10)
    s.box(1.0, 3.4, -0.55, 0.55, 0.75, 1.5, low)
    squadrons.foil(s, [((1.6, 0.9, 2.1), (-3.3, 0.9, 2.1)), ((-1.9, 4.75, 2.05), (-3.2, 4.75, 2.05))], top, 0.05)
    squadrons.foil(s, [((3.8, 0.5, 2.3), (1.6, 0.5, 2.3)), ((1.6, 1.3, 2.15), (1.2, 1.3, 2.15))], top, 0.04)
    squadrons.foil(s, [((-4.4, 0.8, 1.95), (-6.9, 0.8, 1.95)), ((-6.3, 2.8, 1.7), (-7.2, 2.8, 1.7))], top, 0.05)
    s.faces([[(-2.9, 0, 2.7), (-6.6, 0, 2.7), (-7.3, 0, 5.0), (-5.6, 0, 5.0)], [(-5.6, 0, 5.0), (-7.3, 0, 5.0), (-6.6, 0, 2.7), (-2.9, 0, 2.7)]], top)
    squadrons.skin(s, [(1.7, 0.2, 0.1, 2.85), (3.0, 0.42, 0.5, 2.85), (4.2, 0.4, 0.45, 2.75), (5.4, 0.08, 0.05, 2.5)], "goldpane", None, 8, (False, False))
    s.box(-7.2, -5.7, -0.05, 0.05, 4.55, 4.9, "red")
    squadrons.wheels(s, [(3.0, 0.1), (3.0, -0.1), (-1.2, 1.1), (-1.2, -1.1)], 1.3, 0.34)
    with s.detail(1):
        s.box(3.4, 3.42, -0.45, 0.45, 0.85, 1.42, "black")  # the mouth of its intake
        for f in (-1, 1):
            squadrons.tank(s, -1.0, f * 2.0, 1.35, 5.2, 0.33, low)
            s.beam((-1.0, f * 2.0, 1.6), (-1.0, f * 2.0, 2.05), 1.6, 0.08, low)
            s.tube([(-3.9, f * 4.85, 2.05), (-0.9, f * 4.85, 2.05)], 0.07, "white", 6, True)
            s.faces([[(-4.2, f * 4.6, 2.05), (-3.6, f * 4.6, 2.05), (-3.6, f * 5.1, 2.05), (-4.2, f * 5.1, 2.05)]], low)
        s.tube([(7.6, 0, 2.1), (8.4, 0, 2.1)], 0.02, "steel", 4)
        squadrons.ladder(s, 4.2, 0.75)


squadrons.FLEET["falcon"] = (falcon, 7.5, 4.9, 5.0)


def shed(m, city, ring, high, wall="shed", roof="whiteroof", rise=1.2):
    """A long roof on its mapped or photographed outline."""
    (x, y), turn, long, deep = box_of(ring)
    g = city.ground(x, y)
    m.clear.append(ccw(ring))
    with m.at(x, y, g, turn):
        m.box(-long / 2, long / 2, -deep / 2, deep / 2, -0.5, high, wall, roof)
        m.gable(-long / 2, long / 2, -deep / 2, deep / 2, high, rise, roof, wall, 0.3)
        m.solid(rect(-long / 2, long / 2, -deep / 2, deep / 2), -0.5, high + rise)


def homestead(city, *_):
    """Homestead Air Reserve Base: the two long shelters of the F-16s, the flight line, the hangars and the tower."""
    x, y = city.spot(25.4905, -80.3905)
    at = lambda u, v: (x + u, y + v)
    m = Model("Homestead flight line", near=3000)
    for a, b in ((at(-752, -190), at(-632, -98)), (at(-722, -238), at(-604, -146))):
        ring = yard.strip(a, b, 20)
        yard.sunshade(m, city, ring, 7.4)
        a, b = np.array(a), np.array(b)
        way = math.degrees(math.atan2(*(b - a)[::-1]))
        for k in range(9):
            squadrons.park(m, city, "falcon", *(a + (b - a) * (k + 0.5) / 9), way - 90)
    yield m
    m = Model("Homestead old shelters", near=3000)
    for a, b in ((at(-847, -92), at(-791, -44.5)), (at(-824.5, -133), at(-756.5, -73.5))):
        yard.sunshade(m, city, yard.strip(a, b, 19.5), 6.8)
        a, b = np.array(a), np.array(b)
        for k in range(1, 5, 2):
            squadrons.park(m, city, "falcon", *(a + (b - a) * (k + 0.5) / 5), math.degrees(math.atan2(*(b - a)[::-1])) - 90)
    yield m
    m = Model("Homestead alert ramp", near=3000)
    ahead = np.array([math.cos(math.radians(41)), math.sin(math.radians(41))])
    for k in range(8):
        squadrons.park(m, city, "falcon", *(np.array(at(-330, -300)) + ahead * 24 * k), -49)
    for k in range(4):
        squadrons.park(m, city, "falcon", *(np.array(at(-255, -392)) + ahead * 30 * k), 131)
    squadrons.park(m, city, "hercules", *at(-22, -20), 60)
    squadrons.park(m, city, "hercules", *at(170, 160), -49)
    squadrons.park(m, city, "seahawk", *at(80, 60), 41)
    yield m
    for name, corners, front, high in (("Homestead big hangar", [(330, 610), (412, 686), (498, 582), (416, 506)], (600, 450), 21.0), ("Homestead west hangar", [(-692, 42), (-672, 60), (-586, -12), (-606, -34)], (-740, -60), 12.0),
                                       ("Homestead engine shop", [(-548, -194), (-548, -124), (-506, -124), (-506, -194)], (-600, -160), 11.0)):
        m = Model(name, near=2600)
        yard.hangar(m, city, np.array([at(*p) for p in corners], float), at(*front), high)
        yield m
    m = Model("Homestead tower", near=3000)
    yard.tower(m, city, *at(-190, -62), 27.0)
    yield m
    yield from floridabases.homestead(city, at)


def speedway(city, *_):
    """Homestead-Miami Speedway: the grandstand along the front stretch, the garages, the pagoda and the fence round the oval."""
    x, y = city.spot(25.45185, -80.40956)
    turn = 25.5
    u, v = (np.array([math.cos(math.radians(turn + a)), math.sin(math.radians(turn + a))]) for a in (0, 90))
    g = city.ground(x, y)
    a, b = np.array([x - 334, y + 106.0]), np.array([x + 226, y + 372.0])
    parts = 4
    for k in range(parts):
        p, q = a + (b - a) * k / parts, a + (b - a) * (k + 1) / parts
        m = Model(f"Homestead-Miami Speedway grandstand {k + 1}", near=5000, clear=[np.array([p - v * 4, q - v * 4, q + v * 46, p + v * 46])])
        n = 12
        path = [p + (q - p) * i / n for i in range(n + 1)]
        seats(m, path, [v] * (n + 1), 34, g + 2.2, "tealseat", 0.55, 0.95)
        high = g + 2.2 + 34 * 0.55
        for i in range(n):
            s = p + (q - p) * (i + 0.5) / n
            m.beam((*(s + v * 32), g), (*(s + v * 32), high), 0.6, 0.6, "steel")
            with m.detail(1):
                m.beam((*(s + v * 33), g), (*(s + v * 12), g + 8), 0.3, 0.3, "steel")
        if k in (1, 2):
            ring = np.array([p + v * 34, q + v * 34, q + v * 44, p + v * 44])
            m.prism(ring, g, high + 9, "clearoffice", "white", foot=g)
            parapet(m, ring, high + 9, 1.2, "white")
            m.solid(ring, g, high + 10)
        for z in (0, 0.33, 0.66):
            m.solid(np.array([p + v * 32 * z, q + v * 32 * z, q + v * 32, p + v * 32]), g, g + 2.2 + (high - g - 2.2) * (z + 0.17))
        yield m
    m = Model("Homestead-Miami Speedway garages", near=4000)
    ring = yard.strip((x - 168, y + 62), (x + 212, y + 246), 17)
    for piece in halves(ring, 260):
        m.prism(piece, g - 0.5, g + 6.5, "white", "whiteroof")
        m.solid(piece, g, g + 6.5)
    m.clear.append(ccw(ring))
    s = np.array([x + 22, y + 160.0])
    with m.at(*s, g, turn):
        m.box(-5, 5, -5, 5, 0, 26, "clearoffice", "white")
        for z in (8, 14, 20, 26):
            m.box(-6.5, 6.5, -6.5, 6.5, z, z + 0.6, "tealseat")
        m.box(-3.6, 3.6, -0.6, 0.6, 27, 37, "screen")
        m.solid(rect(-6, 6, -6, 6), 0, 37)
    yield m
    # The oval's outer wall and its catch fence, on the photo's own line.
    line = np.array([(-330, 95), (-384, 20), (-396, -90), (-372, -190), (-310, -275), (-222, -330), (-130, -338), (-20, -290), (380, -78), (470, -10), (522, 90), (528, 190), (490, 280), (420, 335), (330, 352), (250, 342)], float) + (x, y)
    spline = np.concatenate([_curve(line, i) for i in range(len(line) - 1)] + [line[-1:]])
    for k, some in enumerate(np.array_split(np.arange(len(spline) - 1), 6)):
        m = Model(f"Homestead-Miami Speedway wall {k + 1}", near=1800)
        part = spline[some[0]:some[-1] + 2]
        for p, q in zip(part, part[1:]):
            m.beam((*p, g + 0.6), (*q, g + 0.6), 0.35, 1.3, "pale")
            with m.detail(1):
                m.beam((*p, g + 1.2), (*p, g + 6.4), 0.14, 0.14, "steel")
                m.faces([[(*p, g + 1.2), (*q, g + 1.2), (*q, g + 6.2), (*p, g + 6.2)], [(*q, g + 1.2), (*p, g + 1.2), (*p, g + 6.2), (*q, g + 6.2)]], "net")
        yield m


def _curve(points, i, n=5):
    """A smooth line from one of some points to the next (Catmull-Rom)."""
    p = [points[max(0, min(len(points) - 1, i + k))] for k in (-1, 0, 1, 2)]
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    return 0.5 * (2 * p[1] + (p[2] - p[0]) * t + (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3]) * t ** 2 + (3 * p[1] - p[0] - 3 * p[2] + p[3]) * t ** 3)


def turkeypoint(city, *_):
    """Turkey Point: the containment domes of units 3 and 4, their turbine deck, and the stacks of the gas plant north of them."""
    x, y = city.spot(25.4345, -80.3318)
    g = city.ground(x + 55, y + 35)
    m = Model("Turkey Point reactors", near=6000, clear=[circle(24, 24, x + 55, y + 35), circle(24, 24, x + 55, y - 35), rect(x - 40, x + 30, y - 70, y + 95),
                                                           rect(x - 30, x + 150, y + 100, y + 225)])  # where units 1 and 2 stood, which the map still has
    for v in (35, -35):
        m.lathe([(21.5, g - 0.5), (21.5, g + 41), (22.4, g + 41), (22.4, g + 43.5), (21, g + 43.5)], "concrete", 40, x + 55, y + v)
        m.dome(21, 10, g + 43.5, "pale", 40, x + 55, y + v)
        with m.detail(1):
            for k in range(6):  # the buttresses of its tendons
                with m.at(x + 55, y + v, g, 60 * k):
                    m.box(21.2, 22.6, -1.6, 1.6, 0, 41, "concrete")
        m.solid(circle(21.5, 20, x + 55, y + v), g, g + 50)
    m.box(x - 32, x + 20, y - 66, y + 90, g, g + 13, "metalwall", "gravel")
    for v in np.linspace(y - 50, y + 74, 5):
        m.box(x - 22, x - 8, v - 7, v + 7, g + 13, g + 18, "steel", "pale")
    for v in (y - 58, y + 12):
        m.beam((x - 36, v, g + 26), (x + 26, v, g + 26), 2.2, 2.4, "craneyellow")
        for u in (x - 36, x + 26):
            m.beam((u, v, g), (u, v, g + 26), 1.2, 1.2, "craneyellow")
    m.solid(rect(x - 32, x + 20, y - 66, y + 90), g, g + 18)
    yield m
    m = Model("Turkey Point tanks", near=3000)
    for u, v, r, high in ((82, 368, 20.5, 14), (-232, 398, 19, 13), (148, 400, 14, 11), (152, 370, 13, 10), (194, 132, 9, 12), (213, 132, 9, 12), (125, 22, 6, 11), (125, -18, 7, 11), (-32, -58, 9, 12)):
        yard.storage(m, x + u, y + v, city.ground(x + u, y + v), r, high)
    yield m
    m = Model("Turkey Point gas units", near=5000, clear=[rect(x - 215, x + 12, y + 440, y + 560)])
    for k in range(4):
        u, h = x - 185 + 57 * k, city.ground(x - 100, y + 470)
        m.box(u - 11, u + 11, y + 455, y + 495, h, h + 27, "metalwall", "gravel")
        m.lathe([(3.4, h), (3.1, h + 40)], "steel", 16, u, y + 505)
        m.lathe([(3.2, h + 40), (3.2, h + 40.5)], "redlamp", 12, u, y + 505)
        m.solid(rect(u - 11, u + 11, y + 455, y + 495), h, h + 27)
        m.solid(circle(3.4, 8, u, y + 505), h, h + 40)
    yield m


def coralcastle(city, x, y):
    """Coral Castle: Ed Leedskalnin's walls of oolite, his tower and his moons on their pillars."""
    g = city.ground(x, y)
    m = Model("Coral Castle", near=900, clear=[rect(x - 22, x + 22, y - 16, y + 16)])
    rng = np.random.default_rng(3)
    for a, b in (((-20, -14), (20, -14)), ((20, -14), (20, 14)), ((20, 14), (-20, 14)), ((-20, 14), (-20, -14))):
        a, b = np.array(a, float), np.array(b, float)
        n = round(np.linalg.norm(b - a) / 1.35)
        for k in range(n):
            if k == n // 2:
                continue
            p, q = a + (b - a) * k / n, a + (b - a) * (k + 0.93) / n
            m.beam((x + p[0], y + p[1], g + 1.2), (x + q[0], y + q[1], g + 1.2), 0.95, 2.4 + rng.uniform(-0.25, 0.4), "rock")
    m.box(x - 17, x - 10, y - 11, y - 4, g, g + 6.2, "rock", "sandpale")
    for u, v, h in ((12, 9, 7.6), (15, 5, 6.1), (17, 0, 5.8)):
        m.box(x + u - 0.7, x + u + 0.7, y + v - 0.5, y + v + 0.5, g, g + h - 1.4, "rock")
        m.tube([(x + u - 0.3, y + v, g + h - 0.5), (x + u + 0.3, y + v, g + h - 0.5)], 1.1, "sandpale", 14, True)
    m.solid(rect(x - 17, x - 10, y - 11, y - 4), g, g + 6)
    yield m


def bocachita(city, x, y):
    """The ornamental lighthouse of Boca Chita Key (1937), 20 m of coral stone."""
    g = city.ground(x, y)
    m = Model("Boca Chita Lighthouse", near=3500, clear=[circle(6, 12, x, y)])
    m.lathe([(3.7, g - 0.5), (3.1, g + 14.5)], "sandpale", 20, x, y)
    m.lathe([(3.9, g + 14.5), (3.9, g + 15.0)], "white", 20, x, y)
    m.flat(circle(3.9, 20, x, y), g + 15.0, "white")
    m.lathe([(2.0, g + 15.0), (2.0, g + 17.4)], "lampglass", 12, x, y)
    m.lathe([(2.5, g + 17.4), (1.4, g + 18.9), (0.1, g + 19.8)], "white", 16, x, y)
    with m.detail(1):
        m.rail([(*p, g + 15.0) for p in circle(3.7, 13, x, y, 0, 359.9)], 1.0, "white", 1.2)
    m.solid(circle(3.4, 10, x, y), g, g + 19)
    yield m


def reeflight(name, high, wide_, iron, lantern="black", house="white", sides=8, cylinder=0.42):
    """One of the iron lighthouses that stand in the sea on the reef: screw piles, the keepers' house on its deck, the stairs' tube and the
    lantern."""
    def build(city, x, y):
        g = 0.0
        m = Model(name, near=5000, clear=[circle(wide_, 12, x, y)])
        a = 2 * np.pi * (np.arange(sides) + 0.5) / sides
        r = lambda z: wide_ / 2 * (1 - 0.72 * max(0.0, z) / high)
        levels = np.linspace(-1.5, high - 5.5, 7)
        put = lambda k, z: (x + r(z) * math.cos(a[k % sides]), y + r(z) * math.sin(a[k % sides]), g + z)
        for k in range(sides):
            for low, up in zip(levels, levels[1:]):
                m.beam(put(k, low), put(k, up), 0.34, 0.34, iron)
                m.beam(put(k, up), put(k + 1, up), 0.2, 0.2, iron)
                with m.detail(1):
                    m.beam(put(k, low), put(k + 1, up), 0.09, 0.09, iron)
                    m.beam(put(k + 1, low), put(k, up), 0.09, 0.09, iron)
        deck = levels[1]
        big = np.column_stack([x + r(deck) * 1.25 * np.cos(a), y + r(deck) * 1.25 * np.sin(a)])
        m.prism(big, deck, deck + 0.4, iron, "deckway", iron)
        m.prism(np.column_stack([x + r(deck) * 0.72 * np.cos(a), y + r(deck) * 0.72 * np.sin(a)]), deck + 0.4, deck + 5.6, house, None)
        m.loft([LEVEL(np.column_stack([x + r(deck) * s * np.cos(a), y + r(deck) * s * np.sin(a)]), z) for s, z in ((0.86, deck + 5.5), (0.2, deck + 7.6))], "tile" if house != "white" else "steel")
        with m.detail(1):
            m.rail([(*p, deck + 0.4) for p in np.vstack([big, big[:1]])], 1.1, iron, 1.5)
        m.lathe([(cylinder * 2.4, deck + 5), (cylinder * 2.4, high - 5.4)], house, 12, x, y)
        m.prism(circle(r(high - 5.4) + 1.3, 16, x, y), high - 5.5, high - 5.1, iron, "deckway", iron)
        m.lathe([(1.75, high - 5.1), (1.75, high - 2.1)], "lampglass", 12, x, y)
        m.lathe([(2.2, high - 2.1), (1.2, high - 0.9), (0.1, high)], lantern, 12, x, y)
        with m.detail(1):
            m.rail([(*p, high - 5.1) for p in circle(r(high - 5.4) + 1.2, 13, x, y, 0, 359.9)], 1.0, iron, 1.2)
        m.solid(circle(r(deck), 8, x, y), 0, deck + 6)
        m.solid(circle(2.4, 8, x, y), deck + 6, high)
        yield m
    return build


def railbridge(city, x, y):
    """The old rail bridge at Bahia Honda (1912): camelback trusses on stone piers, with the road that was laid on top of them in 1938 and the
    span that was taken out for boats."""
    a, b = np.array([x - 690, y + 31.0]), np.array([x + 690, y - 31.0])
    ahead = (b - a) / np.linalg.norm(b - a)
    left, long, base = np.array([-ahead[1], ahead[0]]), np.linalg.norm(b - a), 7.0
    spans, k = [56.7] * 13 + [38.0] * 13, 0
    spans = np.array(spans) * (long / sum(spans))
    starts = np.concatenate([[0], np.cumsum(spans)])
    put = lambda s, off, z: (*(a + ahead * s + left * off), z)
    for first in range(0, len(spans), 4):
        m = Model(f"Bahia Honda Rail Bridge {first // 4 + 1}", "bridge", near=6000, clear=[np.array([a + ahead * starts[first] + left * 6, a + ahead * starts[first] - left * 6, a + ahead * starts[min(len(spans), first + 4)] - left * 6, a + ahead * starts[min(len(spans), first + 4)] + left * 6])])
        for k in range(first, min(len(spans), first + 4)):
            s0, s1 = starts[k], starts[k + 1]
            with m.at(*(a + ahead * s0), 0, math.degrees(math.atan2(ahead[1], ahead[0]))):
                m.box(-1.6, 1.6, -5.4, 5.4, -1.5, base - 0.8, "sandpale", "concrete")
                m.solid(rect(-1.6, 1.6, -5.4, 5.4), -1, base)
            if k == 2:
                continue  # taken out for boats
            n, wide_span = 8, spans[k] > 45
            rise = (lambda t: 7.2 + 3.6 * math.sin(math.pi * t)) if wide_span else (lambda t: 5.2)
            at = [(s0 + (s1 - s0) * i / n, base + rise(i / n)) for i in range(n + 1)]
            top = max(z for _, z in at) + 0.9
            for off in (-2.9, 2.9):
                for (p, zp), (q, zq) in zip(at, at[1:]):
                    m.beam(put(p, off, base), put(q, off, base), 0.4, 0.55, "rust")
                    m.beam(put(p, off, zp), put(q, off, zq), 0.4, 0.5, "rust")
                for i, (p, zp) in enumerate(at):
                    m.beam(put(p, off, base), put(p, off, zp), 0.28, 0.28, "rust")
                    if i < n:
                        q, zq = at[i + 1]
                        with m.detail(1):
                            m.beam(put(p, off, base), put(q, off, zq), 0.2, 0.2, "rust") if i < n / 2 else m.beam(put(p, off, zp), put(q, off, base), 0.2, 0.2, "rust")
            for p, zp in at:
                m.beam(put(p, -2.9, base), put(p, 2.9, base), 0.35, 0.35, "rust")
                for off in (-2.9, 2.9):
                    m.beam(put(p, off, zp), put(p, off, top), 0.3, 0.3, "rust")
                m.beam(put(p, -3.6, top), put(p, 3.6, top), 0.3, 0.4, "rust")
            corners = [put(s0, 3.7, top + 0.45), put(s0, -3.7, top + 0.45), put(s1, -3.7, top + 0.45), put(s1, 3.7, top + 0.45)]
            m.poly(corners, "deckway")
            m.poly([(px, py, pz - 0.45) for px, py, pz in corners][::-1], "deckway")
            for off in (-3.7, 3.7):
                m.beam(put(s0, off, top + 0.6), put(s1, off, top + 0.6), 0.25, 1.1, "concrete")
            m.solid([p[:2] for p in corners], base - 0.5, top + 0.6)
        yield m


def aerostat(city, x, y):
    """Fat Albert, the radar balloon of Cudjoe Key, at work on its tether."""
    g, up = city.ground(x, y), 270.0
    m = Model("Fat Albert", near=9000)
    with m.at(x, y, g + up, 100, 4):
        rings = [(-27, 1.2), (-24, 3.4), (-17, 6.6), (-8, 8.8), (2, 9.6), (12, 9.0), (20, 7.0), (26, 4.2), (29.5, 1.8), (31, 0.1)]
        a = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        m.loft([[(u, r * math.cos(t), r * math.sin(t)) for t in a] for u, r in rings][::-1], "white", True)
        for t in (90, 215, 325):  # its three fins
            c, s = math.cos(math.radians(t)), math.sin(math.radians(t))
            for f in (1, -1):
                fin = [(-14, 6.5), (-30, 3.0), (-34, 14.0), (-26, 15.5)]
                m.poly([(u, r * c, r * s) for u, r in fin][::f], "white")
        m.dome(5.2, -7.5, -7.6, "pale", 20, 2, 0)
        m.solid(rect(-28, 30, -8, 8), -9, 9)
    m.tube([(x, y, g + 4), (x, y, g + up - 14)], 0.16, "black", 5)
    m.lathe([(24, g - 0.3), (24, g + 0.15)], "concrete", 40, x, y)
    m.flat(circle(24, 40, x, y), g + 0.15, "deckway")
    m.box(x - 3, x + 3, y - 2, y + 2, g, g + 4.5, "white")
    m.solid(rect(x - 3, x + 3, y - 2, y + 2), g, g + 4.5)
    yield m


def keywestnas(city, *_):
    """Naval Air Station Key West on Boca Chica Key: jets on the ramp, their shelters, the hangars and the tower."""
    x, y = city.spot(24.5745, -81.6930)
    at = lambda u, v: (x + u, y + v)
    m = Model("Boca Chica shelters", near=3000)
    for u, v in ((-768, 200), (-740, 214), (-712, 228), (-770, 142), (-742, 156), (-715, 172), (-688, 186)):
        c, ahead = np.array(at(u, v)), np.array([math.cos(math.radians(27)), math.sin(math.radians(27))])
        side = np.array([-ahead[1], ahead[0]])
        yard.sunshade(m, city, np.array([c - ahead * 11 - side * 9, c + ahead * 11 - side * 9, c + ahead * 11 + side * 9, c - ahead * 11 + side * 9]), 7.2)
        squadrons.park(m, city, "super spread" if u % 3 else "hornet red", *c, 117)
    yield m
    m = Model("Boca Chica ramp", near=3000)
    kinds = ("super spread", "hornet", "growler", "hornet red", "super", "falcon")
    for k in range(12):
        squadrons.park(m, city, kinds[k % len(kinds)], *at(-775 + 21 * k, 268 + 10.7 * k), -63)
    for k in range(6):
        squadrons.park(m, city, kinds[(k * 2 + 1) % len(kinds)], *at(-660 + 21 * k, 212 + 10.7 * k), 117)
    yield m
    m = Model("Boca Chica north ramp", near=3000)
    for u, v, kind, turn in ((420, 535, "jetliner", 130), (330, 560, "hercules", 60), (255, 590, "seahawk", 20), (285, 600, "seahawk two", 20), (500, 640, "hawkeye", 200), (540, 600, "greyhound", 200)):
        squadrons.park(m, city, kind, *at(u, v), turn)
    yield m
    for name, corners, front, high in (("Boca Chica long hangar", [(-748, 352), (-610, 424), (-598, 402), (-736, 332)], (-650, 330), 12.0), ("Boca Chica hangar", [(372, 645), (380, 680), (424, 668), (416, 634)], (400, 600), 13.0)):
        m = Model(name, near=2600)
        yard.hangar(m, city, np.array([at(*p) for p in corners], float), at(*front), high, stripe="navyblue")
        yield m
    m = Model("Boca Chica tower", near=3000)
    yard.tower(m, city, *at(300, 690), 28.0)
    yield m
    yield from floridabases.bocachica(city, at)


def keywestairport(city, *_):
    """Key West International Airport: the concourse of 2025, the older terminal, the tower, airliners and light aircraft."""
    x, y = city.spot(24.5550, -81.7580)
    at = lambda u, v: (x + u, y + v)
    yield from floridabases.field(city, "Key West", at, [((-888, 119), (576, 131), 30.5)])
    m = Model("Key West International Airport", near=3000)
    for (x0, x1, y0, y1), high, wall in (((235, 418, -126, -96), 13, "clearoffice"), ((264, 356, -200, -172), 9, "adobe"), ((265, 300, -160, -128), 8, "adobe"), ((365, 415, -156, -128), 8, "adobe")):
        block(m, city, 0, 0, wall, "whiteroof", high, "white", ring=rect(x + x0, x + x1, y + y0, y + y1))
    for k, kind in enumerate(("regional", "american", "delta", "regional", "united")):
        planes.park(m, city, kind, x + 222 + 48 * k, y - 66, -90)
    yield m
    m = Model("Key West light aircraft", near=1800)
    planes.row(m, city, at(-415, -14), at(-190, -11), 20, 90, ("high", "low", "twin"))
    planes.row(m, city, at(-118, -5), at(-5, -5), 9, 90, ("high", "low", "twin"), seed=2)
    for u, v, kind, turn in ((102, -18, "gulfstream", 90), (130, -18, "gulfstream", 90), (155, -18, "gulfstream", 90), (96, -61, "caravan", 0), (116, -62, "gulfstream", 0), (134, -62, "caravan", 0)):
        planes.park(m, city, kind, *at(u, v), turn)
    yield m
    m = Model("Key West tower", near=3000)
    yard.tower(m, city, *at(206, -133), 25.0)
    yield m


def southernmost(city, x, y):
    """The buoy that marks the southernmost point of the continental United States, 90 miles from Cuba."""
    g = max(city.ground(x, y), 0.8)
    m = Model("Southernmost Point", near=900)
    for r0, z0, r1, z1, paint in ((1.25, 0.0, 1.25, 0.8, "black"), (1.25, 0.8, 1.25, 1.35, "yellow"), (1.25, 1.35, 1.25, 1.95, "black"), (1.25, 1.95, 1.22, 2.55, "red"), (1.22, 2.55, 0.85, 3.05, "black"), (0.85, 3.05, 0.3, 3.65, "red")):
        m.lathe([(r0, g + z0), (r1, g + z1)], paint, 20, x, y)
    m.flat(circle(0.3, 10, x, y), g + 3.65, "yellow")
    m.prism(circle(3.4, 20, x, y), g - 1.0, g, "concrete", "brick")
    m.solid(circle(1.25, 10, x, y), g, g + 3.6)
    yield m


def keywestlight(city, x, y):
    """The Key West Lighthouse (1848), a white brick tower of 26 m."""
    g = city.ground(x, y)
    m = Model("Key West Lighthouse", near=4000, clear=[circle(5, 12, x, y)])
    m.lathe([(3.9, g - 0.3), (2.35, g + 19.6)], "white", 24, x, y)
    m.lathe([(2.35, g + 19.6), (3.5, g + 20.4), (3.5, g + 20.8)], "black", 24, x, y)
    m.flat(circle(3.5, 24, x, y), g + 20.8, "black")
    m.lathe([(1.9, g + 20.8), (1.9, g + 22.0)], "black", 12, x, y)
    m.lathe([(1.9, g + 22.0), (1.9, g + 24.3)], "lampglass", 12, x, y)
    m.lathe([(2.2, g + 24.3), (1.1, g + 25.4), (0.3, g + 25.8), (0.05, g + 26.8)], "black", 12, x, y)
    with m.detail(1):
        m.rail([(*p, g + 20.8) for p in circle(3.4, 17, x, y, 0, 359.9)], 1.1, "black", 1.0)
        for z in (4, 9, 14):
            for f in (0, 180):
                with m.at(x, y, g, f):
                    m.box(3.9 - 0.078 * z - 0.2, 3.95 - 0.078 * z, -0.45, 0.45, z, z + 1.7, "pane")
    m.solid(circle(3.2, 10, x, y), g, g + 25)
    yield m


def hemingway(city, x, y):
    """The Hemingway Home (1851): two storeys behind iron verandas, yellow shutters."""
    ring = ccw(city.outline(x, y, 0.8))
    g = city.ground(x, y)
    m = Model("Hemingway Home", near=1200, clear=[ring])
    c, turn, long, deep = box_of(ring)
    with m.at(*c, g, turn):
        u, v = long / 2 - 2.0, deep / 2 - 2.0
        m.box(-u, u, -v, v, -0.3, 8.0, "cream")
        for z in (0.3, 4.1):
            m.box(-u - 2, u + 2, -v - 2, v + 2, z - 0.2, z, "white")
            with m.detail(1):
                m.rail([(-u - 1.9, -v - 1.9, z), (u + 1.9, -v - 1.9, z), (u + 1.9, v + 1.9, z), (-u - 1.9, v + 1.9, z), (-u - 1.9, -v - 1.9, z)], 1.0, "iron", 1.0, 2)
                for f, side in ((v, 1), (-v, -1)):
                    for w in np.linspace(-u + 1.4, u - 1.4, 5):
                        m.box(w - 0.6, w + 0.6, f - 0.05, f + 0.05, z + 0.1, z + 2.9, "pane")
                        for s in (-1, 1):
                            m.box(w + s * 0.95 - 0.3, w + s * 0.95 + 0.3, f - 0.09, f + 0.09, z + 0.1, z + 2.9, "yellow")
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (0, 1), (0, -1)):
            m.beam((a * (u + 1.9), b * (v + 1.9), 0), (a * (u + 1.9), b * (v + 1.9), 8.0), 0.16, 0.16, "white")
        m.hip(-u - 2, u + 2, -v - 2, v + 2, 8.0, 2.4, "steel", 0.3)
        m.solid(rect(-u - 2, u + 2, -v - 2, v + 2), 0, 9.6)
    yield m


def fort(m, city, ring, high, wall, base=None, batter=0.12, yard_=None, top="deckway", merlons=0.0, low=None):
    """The walls of a fortress on its outline: battered, with a cordon and a parapet, round an open yard."""
    ring = fine(ccw(ring), 60)
    g = min(city.ground(*p) for p in ring) if base is None else base
    m.clear.append(ring)
    foot, crown = (g - 1.0 if low is None else low), g + high
    m.loft([LEVEL(shrink(ring, -batter * (crown - foot)), foot), LEVEL(ring, crown)], wall, foot=g)
    cornice(m, ring, crown - 0.4, 0.35, 0.5, "stone")
    parapet(m, ring, crown, 1.6, wall, 1.4)
    holes = [] if yard_ is None else [ccw(yard_)]
    m.flat(ring, crown, top, holes)
    if holes:
        m.loft([LEVEL(holes[0][::-1], crown - 7.0), LEVEL(holes[0][::-1], crown)], wall)
        m.flat(holes[0], crown - 7.0, "sandpale")
    for part in halves(ring, 300):
        m.solid(part, foot, crown + 1.0)
    return g, crown


def zacharytaylor(city, x, y):
    """Fort Zachary Taylor (1866): brick walls round a parade ground, with the black concrete of the batteries of 1898."""
    ring = ccw(city.outline(x, y, 1.2))
    m = Model("Fort Zachary Taylor", near=3000)
    c, turn, long, deep = box_of(ring)
    g = city.ground(*c)
    m.clear.append(ring)
    with m.at(*c, g, turn):
        u, v = long / 2, deep / 2
        for x0, x1, y0, y1, h, paint in ((-u, u, -v, -v + 13, 6.5, "brickwall"), (-u, -u + 13, -v + 13, v, 6.5, "brickwall"), (u - 13, u, -v + 13, v, 6.5, "brickwall"), (-u * 0.55, u * 0.55, -v + 13, -v + 30, 7.6, "dark")):
            m.box(x0, x1, y0, y1, -1, h, paint, "deckway" if paint == "dark" else "grass")
            m.solid(rect(x0, x1, y0, y1), -1, h)
        for k in np.linspace(-u + 8, u - 8, 9):
            with m.detail(1):
                m.tube([(k, -v + 3, 7.4), (k, -v - 1.2, 7.6)], [0.42, 0.28], "black", 8, True)
    m.tube([(*c, g), (*c, g + 18)], [0.16, 0.08], "white", 6)
    flag(m, *c, g + 17.8, 3.2)
    yield m


def jefferson(city, x, y):
    """Fort Jefferson (1846 to 1875) in the Dry Tortugas: six sides of brick, 14 m high, round a parade ground."""
    ring = ccw(city.outline(x, y, 14))
    m = Model("Fort Jefferson", near=6000)
    m.clear.append(ring)
    middle, g = ring.mean(0), city.ground(x, y)
    inner = middle + (ring - middle) * (1 - 13 / np.hypot(*(ring - middle).T).mean())
    for k in range(len(ring)):
        j = (k + 1) % len(ring)
        side = np.array([ring[k], ring[j], inner[j], inner[k]])
        m.loft([LEVEL(side, g - 2), LEVEL(side, g + 13.7)], "brickwall")
        m.flat(side, g + 13.7, "grass")
        m.solid(side, g - 2, g + 13.7)
    yield m


def customhouse(city, x, y):
    """The Custom House (1891): red brick, round arches and a roof of red tiles."""
    ring = city.outline(x, y, 0.6)
    m = Model("Custom House", near=2600)
    ring, g, z = block(m, city, x, y, "brickwall", "clay", 14.5, "brick", entry=1, plant=False, ring=ring, edge=0)
    hipped(m, ring, z, 4.6, "tile", 0.9)
    c, turn, long, deep = box_of(ring)
    with m.at(*c, g, turn):
        for f in (-1, 1):
            m.box(f * long * 0.32 - 3, f * long * 0.32 + 3, -deep / 2 - 0.4, deep / 2 + 0.4, 0, 17, "brickwall", "tile")
            m.gable(f * long * 0.32 - 3, f * long * 0.32 + 3, -deep / 2 - 0.4, deep / 2 + 0.4, 17, 2.2, "tile", "brick", 0.4)
    yield m


def cruise(city, *_):
    """A cruise ship at the outer mole of Key West."""
    x, y = city.spot(24.5565, -81.8080)
    m = ships.liner(city)
    middle = m.middle()
    # The mole runs from (-330, -330) to (-215, -140) in the photo, and she lies along its seaward side.
    m.clear, m.wash = [], []
    yield m.moved(x - 322 - middle[0], y - 205 - middle[1], 61)


# Cuba.

def morro(city, x, y):
    """The Castillo del Morro (1630) on its rock at the mouth of the harbour, and its lighthouse of 1845."""
    ring = ccw(city.outline(x, y, 1.0))
    m = Model("Castillo del Morro", near=6000)
    g, top = fort(m, city, ring, 13.0, "sandpale", base=18.0, batter=0.16, low=0.5)
    c = ring.mean(0)
    for u, v, long, deep, turn, high in ((-8, 2, 44, 16, 26, 6.5), (24, -22, 34, 12, -61, 5.0)):
        with m.at(c[0] + u, c[1] + v, top, turn):
            m.box(-long / 2, long / 2, -deep / 2, deep / 2, -0.3, high, "sandwall", "sandpale")
            parapet(m, rect(-long / 2, long / 2, -deep / 2, deep / 2), high, 0.8, "sandpale")
            m.solid(rect(-long / 2, long / 2, -deep / 2, deep / 2), 0, high)
    with m.detail(1):  # a sentry box on every corner
        for p in shrink(ring, 0.6)[:: max(1, len(ring) // 10)]:
            m.lathe([(1.1, top), (1.1, top + 3.2), (1.3, top + 3.3), (0.1, top + 4.8)], "sandpale", 10, *p)
        for k in range(6):
            p, q = ring[k % len(ring)], c
            way = (p - q) / np.linalg.norm(p - q)
            m.tube([(*(p - way * 6), top + 1.2), (*(p - way * 2), top + 1.5)], [0.4, 0.26], "black", 8, True)
    yield m
    lx, ly = city.spot(23.150229, -82.357202)
    m = Model("Faro Castillo del Morro", near=9000)
    m.lathe([(3.6, 0.5), (3.0, top), (2.5, top + 18.5)], "sandpale", 24, lx, ly)
    m.lathe([(2.5, top + 18.5), (3.6, top + 19.5), (3.6, top + 20.0)], "stone", 24, lx, ly)
    m.flat(circle(3.6, 24, lx, ly), top + 20.0, "stone")
    m.lathe([(1.9, top + 20.0), (1.9, top + 23.2)], "lampglass", 12, lx, ly)
    m.lathe([(2.2, top + 23.2), (1.5, top + 24.6), (0.2, top + 25.4), (0.05, top + 26.6)], "white", 16, lx, ly)
    with m.detail(1):
        m.rail([(*p, top + 20.0) for p in circle(3.5, 17, lx, ly, 0, 359.9)], 1.1, "steel", 1.0)
    m.solid(circle(3.0, 10, lx, ly), top - 6, top + 25)
    yield m


# The walls of La Cabaña as OpenStreetMap has them, in metres from 23.1470 N, 82.3500 W: the fortress and the works before its gate.
CABANA = [(34, -93), (54, -120), (73, -130), (70, -134), (137, -186), (181, -215), (188, -238), (279, -251), (330, -244), (309, -221), (243, -149), (234, -155), (226, -170), (212, -174), (203, -160),
          (144, -24), (125, -19), (147, -5), (161, 1), (176, -9), (180, 1), (170, 83), (168, 97), (69, 86), (65, 75), (76, 68), (75, 54), (62, 37), (53, 45), (-16, 55), (-90, 70), (-103, 67), (-104, 81), (-100, 97), (-85, 107), (-87, 113),
          (-221, 177), (-218, 124), (-228, 111), (-216, 99), (-197, 78), (-189, 33), (-171, 18), (-160, 22), (-148, 12), (-79, -29), (-11, -36), (30, -83)]


def cabana(city, x, y):
    """The Fortaleza de San Carlos de la Cabaña (1774), 700 m of walls over the harbour."""
    ring = np.array(CABANA, float) + (x, y)
    g = float(np.median([city.ground(*p) for p in ring]))
    for k, part in enumerate(halves(ring, 230)):
        m = Model(f"La Cabaña {k + 1}", near=6000)
        part = fine(part, 60)
        m.clear.append(shrink(part, -1.0))
        m.loft([LEVEL(part, g - 9), LEVEL(part, g + 5)], "sandpale")
        m.flat(part, g + 5, "sandpale")
        parapet(m, part, g + 5, 1.4, "sandpale", 1.2)
        for piece in halves(part, 280):
            m.solid(piece, g - 9, g + 6)
        yield m
    m = Model("La Cabaña barracks", near=4000)
    for u, v, long, deep, turn in ((5, 9, 55, 26, 171), (-86, 20, 104, 28, -9), (100, 20, 84, 14, -9), (95, -70, 90, 14, -52), (20, -40, 70, 12, 150), (150, -110, 74, 14, -66)):
        with m.at(x + u, y + v, g + 5, turn):
            m.box(-long / 2, long / 2, -deep / 2, deep / 2, -8, 6.0, "missionwall")
            m.gable(-long / 2, long / 2, -deep / 2, deep / 2, 6.0, 2.4, "tile", "stucco", 0.6)
            m.solid(rect(-long / 2, long / 2, -deep / 2, deep / 2), 0, 7.4)
    yield m


def cristo(city, x, y):
    """The Cristo de La Habana (1958) by Jilma Madera: 20 m of white marble over the harbour."""
    g = city.ground(x, y)
    m = Model("Cristo de La Habana", near=7000, clear=[circle(12, 12, x, y)])
    m.prism(circle(11, 32, x, y), g - 1, g + 0.6, "stone", "stone")
    m.prism(circle(3.4, 24, x, y), g + 0.6, g + 3.4, "stone", "stone")
    with m.at(x, y, g + 3.4, 215):  # he looks over the bay to the city
        m.loft([[(1.0 * a * math.cos(t), b * math.sin(t), z) for t in np.linspace(0, 2 * np.pi, 20, endpoint=False)] for z, a, b in ((0, 2.3, 2.8), (2, 1.9, 2.4), (6, 1.55, 2.1), (10.5, 1.5, 2.3), (13.4, 1.35, 2.75), (14.6, 1.0, 2.1), (15.3, 0.6, 0.8), (15.8, 0.55, 0.6))], "white", True)
        m.lathe([(0.55, 15.8), (0.95, 16.6), (1.05, 17.6), (0.9, 18.6), (0.4, 19.4), (0.05, 19.6)], "white", 14, 0.1, 0)
        m.tube([(0.1, -2.5, 13.4), (0.9, -3.0, 10.9), (2.0, -1.9, 11.7), (2.3, -1.6, 13.4)], [0.75, 0.7, 0.55, 0.34], "white", 8, True)  # the hand that blesses
        m.tube([(0.1, 2.5, 13.4), (0.9, 2.9, 10.7), (1.8, 0.9, 10.9)], [0.75, 0.7, 0.45], "white", 8, True)
        m.solid(circle(2.3, 8), -3, 19.5)
    yield m


def capitolio(city, x, y):
    """El Capitolio (1929): 207 m of limestone, its portico over the great stairs, and the gilded dome, 92 m to the lantern's top."""
    ring = ccw(city.outline(x, y, 1.0))
    c, turn, long, deep = box_of(ring)
    if math.cos(math.radians(turn - 90)) < 0:
        turn += 180  # so that -y looks east, to the Prado
    g = city.ground(*c)
    wall, trim = "oldstone", "stone"
    m = Model("El Capitolio", near=9000, clear=[ring])
    with m.at(*c, g, turn):
        u = long / 2
        parts = [rect(-26, 26, -27, 27), rect(-u + 34, -26, -17, 17), rect(26, u - 34, -17, 17), rect(-u + 4, -u + 34, -25, 25), rect(u - 34, u - 4, -25, 25)]
        heights = [27, 21, 21, 23, 23]
        for part, high in zip(parts, heights):
            m.prism(part, -1, high, wall, "gravel", foot=0)
            for z in (6.0, high - 1.4):
                cornice(m, part, z, 0.8, 0.9, trim)
            parapet(m, part, high, 1.5, trim, 0.6)
            m.solid(part, -1, high + 1.5)
        for f in (-1, 1):  # the chambers' round ends
            half = circle(17, 13, f * (u - 5), 0, -90 if f > 0 else 90, 90 if f > 0 else 270)
            m.prism(half, -1, 21, wall, "gravel", foot=0)
            cornice(m, half, 19.6, 0.7, 0.9, trim)
            m.solid(half, -1, 21)
        # The portico: twelve columns, 14 m tall, over 55 steps.
        m.box(-18, 18, -35, -27, 0, 6.4, wall, trim)
        for k in range(11):
            m.box(-18, 18, -35 - 1.5 * (k + 1), -35 - 1.5 * k, -1, 6.4 - 0.58 * (k + 1), trim)
        for f in (-1, 1):
            m.box(f * 21 - 3, f * 21 + 3, -50, -27, -1, 5.0, trim)
            m.lathe([(1.0, 5.0), (0.8, 8.6), (0.5, 10.4), (0.1, 11.4)], "bronze", 8, f * 21, -46)
        for row in (-33.6, -29.6):
            for k in range(6):
                w = -15 + 6 * k
                m.lathe([(0.95, 6.4), (0.92, 7.2), (0.78, 7.4), (0.7, 19.2), (1.0, 20.4)], trim, 12, w, row)
        m.box(-18, 18, -35, -27, 20.4, 24.2, trim)
        m.faces([[(-18, -35.05, 20.6), (18, -35.05, 20.6), (18, -35.05, 24.0), (-18, -35.05, 24.0)]], "sandpale")
        with m.detail(1):
            for part in (parts[1], parts[2]):  # pilasters along the wings
                x0, x1 = part[:, 0].min(), part[:, 0].max()
                for w in np.arange(x0 + 2, x1 - 1, 4.6):
                    for y0 in (-17.5, 17.0):
                        m.box(w - 0.5, w + 0.5, y0, y0 + 0.5, 6.8, 19.2, trim)
        # The dome.
        m.box(-19, 19, -19, 19, 27, 33, wall, trim)
        cornice(m, rect(-19, 19, -19, 19), 32, 0.8, 1.0, trim)
        m.lathe([(16.6, 33), (16.6, 36), (15.2, 36), (15.2, 53)], wall, 40, foot=33)
        for k in range(32):
            a = 2 * math.pi * k / 32
            m.lathe([(0.62, 36), (0.55, 50)], trim, 6, 17.2 * math.cos(a), 17.2 * math.sin(a))
        m.lathe([(18.2, 50), (18.2, 52), (16.6, 52), (16.6, 56.5)], trim, 40)
        m.lathe([(18.2, 36), (18.2, 36.01)], trim, 40)
        m.flat(circle(18.2, 40), 52, trim)
        m.dome(16.0, 19.5, 56.5, "gold", 48, steps=10)
        with m.detail(1):
            for k in range(16):  # its ribs
                a = 2 * math.pi * k / 16
                m.tube([(16.15 * math.cos(t) * math.cos(a), 16.15 * math.cos(t) * math.sin(a), 56.5 + 19.7 * math.sin(t)) for t in np.linspace(0, 1.36, 9)], 0.34, "goldtile", 5)
        m.lathe([(3.6, 75.4), (3.6, 76.4)], trim, 20)
        for k in range(10):
            a = 2 * math.pi * k / 10
            m.lathe([(0.28, 76.4), (0.25, 82)], trim, 6, 2.6 * math.cos(a), 2.6 * math.sin(a))
        m.lathe([(1.6, 76.4), (1.6, 82)], "lampglass", 10)
        m.lathe([(3.3, 82), (3.3, 83), (2.2, 84.5), (0.6, 87.5), (0.12, 91.7)], "gold", 16)
        m.solid(rect(-19, 19, -19, 19), 27, 33)
        m.solid(circle(17.6, 16), 33, 58)
        m.solid(circle(12.5, 12), 58, 70)
        m.solid(circle(4, 8), 70, 90)
        m.solid(rect(-18, 18, -42, -27), 0, 24)
    yield m


def cathedral(city, x, y):
    """The cathedral of Havana (1777): a baroque front of coral stone between two unequal towers."""
    ring = ccw(city.outline(x, y, 0.8))
    c, turn, long, deep = box_of(ring)
    square = np.array(city.spot(23.140885, -82.351676))
    ahead = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
    if (square - c) @ ahead < 0:
        turn += 180
    g = city.ground(*c)
    m = Model("Catedral de La Habana", near=3500, clear=[ring])
    with m.at(*c, g, turn):  # the front looks along +x
        u, v = long / 2, deep / 2
        m.box(-u, u - 5, -v, v, -0.5, 11, "stucco", "clay")
        m.gable(-u, u - 6, -v * 0.45, v * 0.45, 11, 5.5, "tile", "stucco", 0.5)
        m.box(u - 6, u, -v * 0.62, v * 0.62, -0.5, 15.5, "sandpale")
        t = np.linspace(-1, 1, 15)
        m.prism([(u - 3, v * 0.62 * w) for w in (1, -1)] + [(u, v * 0.62 * w) for w in (-1, 1)], 15.5, 16.0, "sandpale", "sandpale")
        m.poly([(u + 0.02, v * 0.6 * w, 15.8 + 5.2 * (1 - abs(w) ** 1.6)) for w in t], "sandpale")
        for side, wide_, high in ((-1, 5.2, 27.0), (1, 6.8, 26.0)):
            y0 = side * (v * 0.62 + wide_ / 2)
            m.box(u - wide_, u, y0 - wide_ / 2, y0 + wide_ / 2, -0.5, high - 7.5, "sandpale")
            ring_ = rect(u - wide_, u, y0 - wide_ / 2, y0 + wide_ / 2)
            for p, q in zip(ring_, np.roll(ring_, -1, 0)):
                m.wall(p, q, high - 7.5, high - 1.5, "sandpale", [(wide_ / 2 - 1.0, wide_ / 2 + 1.0, 0.8, 4.8, True)], None, 0.6)
            cornice(m, ring_, high - 8.0, 0.4, 0.6, "stone")
            cornice(m, ring_, high - 1.6, 0.4, 0.5, "stone")
            m.hip(u - wide_, u, y0 - wide_ / 2, y0 + wide_ / 2, high - 1.1, 2.2, "clay", 0.3)
            m.solid(ring_, 0, high)
        with m.detail(1):
            for w in (-0.5, -0.24, 0.24, 0.5):
                m.lathe([(0.5, 0), (0.42, 8.6), (0.6, 9.2)], "stone", 10, u + 0.5, v * w)
                m.lathe([(0.4, 9.6), (0.34, 14.4), (0.5, 14.9)], "stone", 10, u + 0.4, v * w)
            m.box(u - 0.1, u + 0.06, -1.6, 1.6, 0, 6.0, "wood")
            for f in (-1, 1):
                m.box(u - 0.1, u + 0.06, f * v * 0.37 - 1.0, f * v * 0.37 + 1.0, 0, 4.4, "wood")
        m.solid(rect(-u, u, -v * 0.6, v * 0.6), 0, 15)
        m.solid(rect(-u, u - 5, -v, v), 0, 11)
    yield m


def realfuerza(city, x, y):
    """The Castillo de la Real Fuerza (1577): four pointed bastions in a moat, and the bell tower with the Giraldilla."""
    ring = ccw(city.outline(x, y, 0.4))
    m = Model("Castillo de la Real Fuerza", near=3000)
    g, top = fort(m, city, ring, 9.5, "sandpale", batter=0.1)
    c, turn, long, _ = box_of(ring)
    grown = shrink(ring, -9)
    m.flat(grown, g + 0.12, "pond", [shrink(ring, -1.6)])
    with m.at(*c, top, turn):
        m.lathe([(2.4, 0), (2.4, 7.5)], "sandpale", 16, -long * 0.18, long * 0.18)
        m.lathe([(2.8, 7.5), (2.8, 8.0), (1.9, 8.0), (1.9, 11.0), (2.3, 11.1), (0.3, 13.0), (0.12, 14.2)], "sandpale", 16, -long * 0.18, long * 0.18)
        m.box(-long * 0.18 - 0.25, -long * 0.18 + 0.25, long * 0.18 - 0.2, long * 0.18 + 0.2, 14.0, 15.6, "bronze")
        m.solid(circle(2.4, 8, -long * 0.18, long * 0.18), 0, 14)
    yield m


def lapunta(city, x, y):
    """The Castillo de San Salvador de la Punta (1600), across the channel from the Morro."""
    m = Model("Castillo de la Punta", near=3000)
    ring = ccw(city.outline(x, y, 1.0))
    g, top = fort(m, city, ring, 6.0, "sandpale", batter=0.14)
    c, turn, long, _ = box_of(ring)
    with m.at(*c, top, turn):
        m.box(-long * 0.16, long * 0.16, -7, 7, 0, 5, "missionwall", "clay")
        m.solid(rect(-long * 0.16, long * 0.16, -7, 7), 0, 5)
    yield m


def revolution(city, x, y):
    """The Museo de la Revolución, the presidential palace of 1920: a tiled dome over a front of white stone."""
    ring = ccw(city.outline(x, y, 0.8))
    m = Model("Museo de la Revolución", near=4000)
    ring, g, z = block(m, city, x, y, "oldcream", "gravel", 21.0, "cream", ring=ring, base="stone")
    cornice(m, ring, g + 7, 0.6, 0.8, "cream")
    c, turn, long, deep = box_of(ring)
    south = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))]) * -long * 0.26 * (1 if math.sin(math.radians(turn)) > 0 else -1)
    if abs(south[1]) < abs(south[0]):
        side = np.array([-math.sin(math.radians(turn)), math.cos(math.radians(turn))])
        south = -side * deep * 0.26 * np.sign(side[1])
    cx, cy = c + south
    m.box(cx - 8, cx + 8, cy - 8, cy + 8, z, z + 5, "oldcream", "cream")
    m.lathe([(7.2, z + 5), (7.2, z + 14), (7.9, z + 14), (7.9, z + 15)], "oldcream", 32, cx, cy, foot=z + 5)
    with m.detail(1):
        for k in range(16):
            a = 2 * math.pi * k / 16
            m.lathe([(0.35, z + 5), (0.3, z + 14)], "white", 6, cx + 7.6 * math.cos(a), cy + 7.6 * math.sin(a))
    m.dome(7.4, 8.6, z + 15, "goldtile", 32, cx, cy)
    m.lathe([(1.5, z + 23.3), (1.5, z + 26.5), (1.8, z + 26.6), (0.1, z + 29.5)], "cream", 12, cx, cy)
    for u in (-1, 1):
        for p in (ring[np.argmax(ring @ np.array([u, -1]))],):
            m.lathe([(2.2, z), (2.2, z + 5), (2.5, z + 5.1), (0.1, z + 8)], "cream", 12, *(p + (c - p) * 0.1))
    m.solid(circle(7.6, 12, cx, cy), z, z + 24)
    yield m


def nacional(city, x, y):
    """The Hotel Nacional (1930) by McKim, Mead and White, on its bluff over the Malecón: two towers with belvederes."""
    ring = ccw(city.outline(x - 9, y + 33, 0.8))
    m = Model("Hotel Nacional de Cuba", near=7000)
    ring, g, z = block(m, city, x, y, "adobe", "clay", 31.0, "cream", ring=ring, base="stone", plant=False)
    c, turn, long, deep = box_of(ring)
    cornice(m, ring, g + 7, 0.5, 0.7, "cream")
    with m.at(*c, 0, turn):
        for f in (-1, 1):
            at = f * long * 0.14
            tower = rect(at - 5.2, at + 5.2, -5.2, 5.2)
            m.prism(tower, z, z + 13, "adobe", "clay", foot=z)
            cornice(m, tower, z + 12.4, 0.6, 0.7, "cream")
            small = rect(at - 3.6, at + 3.6, -3.6, 3.6)
            for p, q in zip(small, np.roll(small, -1, 0)):
                m.wall(p, q, z + 13, z + 19.5, "cream", [(1.0, 3.2, 0.6, 5.4, True), (4.0, 6.2, 0.6, 5.4, True)], None, 0.5)
            m.lathe([(4.6, z + 19.5), (3.2, z + 21.5), (1.1, z + 23.0), (1.1, z + 25.5), (1.3, z + 25.6), (0.1, z + 28.5)], "clay", 8, at, 0, smooth=False)
            m.solid(tower, z, z + 24)
    yield m


def smallest(city, x, y):
    """The outline of the building over a point: of a tower that stands on a mapped podium, the tower's."""
    found = [ring for ring, _, _ in city.parts(x, y) if shapely.Polygon(ring).buffer(1).contains(shapely.Point(x, y))]
    return ccw(min(found, key=lambda ring: abs(area(ring)))) if found else ccw(city.outline(x, y, 0.8))


def highrise(name, high, facade, base="podium", how=(), text="", at=(0.0, 0.0), crown=0.0):
    """A tower on its mapped outline at its published height."""
    def build(city, x, y):
        ring = smallest(city, x + at[0], y + at[1])
        g = min(city.ground(*p) for p in ring)
        extra = dict(how)
        m = Model(name, near=9000, clear=[ring])
        shape = fine(ring, 120)
        m.prism(shape, g - 1, g + 9, base, None, foot=g)
        m.prism(shape, g + 9, g + high, facade, None, foot=g)
        for part in halves(shape):
            m.flat(part, g + high, "gravel")
            m.solid(part, g - 1, g + high)
        parapet(m, shape, g + high, 1.4, "pale")
        if "bands" in extra:
            skyline.bands(m, shape, g + 9, g + high, extra["bands"][0], 0.4, 0.6, extra["bands"][1])
        if "balcony" in extra:
            skyline.balconies(m, shape, g + 9, g + high, extra["balcony"])
        if "fins" in extra:
            skyline.fins(m, shape, g + 9, g + high, extra["fins"][0], 0.6, extra["fins"][1])
        skyline.plant(m, shape, g + high, np.random.default_rng(len(name)))
        if crown:
            c = shape.mean(0)
            m.tube([(*c, g + high), (*c, g + high + crown)], [0.3, 0.08], "red", 6)
            m.lathe([(0.3, g + high + crown), (0.1, g + high + crown + 0.8)], "redlamp", 6, *c)
        if text:
            wide.crest(m, ring, g + high - 6.0, text, 5.0)
        yield m
    return build


def memorial(city, x, y):
    """The José Martí Memorial (1958): a star of grey marble, 109 m tall, behind the seated Martí."""
    tx, ty = x + 12, y - 28
    g = city.ground(tx, ty)
    m = Model("José Martí Memorial", near=12000, clear=[circle(46, 20, tx, ty)])
    face = math.degrees(math.atan2(*(np.array(city.spot(23.12455, -82.385945)) - (tx, ty))[::-1]))
    star = lambda r, inner=0.56: np.array([((r if k % 2 == 0 else r * inner) * math.cos(math.radians(face + 36 * k + 36)), (r if k % 2 == 0 else r * inner) * math.sin(math.radians(face + 36 * k + 36))) for k in range(10)]) + (tx, ty)
    m.prism(circle(42, 40, tx, ty), g - 2, g + 3, "stone", "sandpale")
    m.prism(star(30, 0.7), g + 3, g + 7, "stone", "sandpale")
    levels = [(7, 14.6), (40, 13.4), (66, 12.0), (88, 10.4), (104, 8.6), (109, 7.6)]
    for (z0, r0), (z1, r1) in zip(levels, levels[1:]):
        m.loft([LEVEL(star(r0), g + z0), LEVEL(star(r0 * 0.985), g + z1)], "pale", foot=g)
        m.flat(star(r0 * 0.985), g + z1, "stone")
        m.solid(circle(r0 * 0.8, 10, tx, ty), g + z0, g + z1)
    with m.detail(1):
        for k in range(0, 10, 2):  # the dark line of windows down each fold
            p = star(14.7)[(k + 1) % 10]
            way = (p - (tx, ty)) / np.linalg.norm(p - (tx, ty))
            m.beam((*(p + way * 0.12), g + 9), (*(p + way * 0.12 - way * 2.4), g + 102), 0.9, 0.2, "pane")
    m.tube([(tx, ty, g + 109), (tx, ty, g + 128)], [0.5, 0.12], "steel", 8)
    m.lathe([(0.4, g + 128), (0.1, g + 129)], "redlamp", 6, tx, ty)
    with m.at(tx, ty, g, face):
        m.box(38, 47, -5, 5, 0, 6, "stone")
        m.loft([[(41.5 + a * math.cos(t), b * math.sin(t), z) for t in np.linspace(0, 2 * np.pi, 14, endpoint=False)] for z, a, b in ((6, 3.6, 4.4), (10, 3.0, 4.0), (14.5, 2.2, 3.4), (18.5, 1.8, 3.6), (20, 0.9, 1.1))], "white", True)
        m.lathe([(0.9, 20), (1.5, 21.4), (1.4, 23), (0.4, 24.2)], "white", 12, 41.8, 0)
        m.solid(rect(38, 47, -5, 5), 0, 23)
    yield m


def embassy(city, x, y):
    """The Russian embassy (1987) by Aleksandr Rochegov: a concrete sword stuck in Miramar."""
    tx, ty = city.outline(x + 23, y + 18, 0.6).mean(0)
    g = city.ground(tx, ty)
    m = Model("Russian Embassy", near=9000, clear=[circle(16, 12, tx, ty)])
    with m.at(tx, ty, g, 45):
        for x0, x1, y0, y1, z0, z1 in ((-7, 7, -7, 7, -1, 40), (-10, 10, -10, 10, 40, 44), (-12.5, 12.5, -7.5, 7.5, 44, 60), (-7.5, 7.5, -12.5, 12.5, 44, 57), (-6.5, 6.5, -6.5, 6.5, 60, 68), (-4, 4, -4, 4, 68, 76)):
            m.box(x0, x1, y0, y1, z0, z1, "slitwall", "concrete", "concrete")
            m.solid(rect(x0, x1, y0, y1), z0, z1)
        with m.detail(1):
            for f in range(4):
                with m.at(0, 0, 0, 90 * f):
                    m.box(6.9, 8.6, -2.2, 2.2, 0, 40, "concrete")
                    m.box(3.9, 4.6, -1.2, 1.2, 68, 74, "darkglass")
        m.tube([(0, 0, 76), (0, 0, 88)], [0.25, 0.06], "red", 6)
    yield m


# The stands of the stadium in metres from its middle, from the third-base side round home plate to right field, and their outer edge.
STANDS = [(-61, 50), (-55, 8), (-49, -35), (-45, -45), (-39, -51), (-28, -57), (-18, -58), (-5, -55), (30, -33), (68, -9)]


def latino(city, x, y):
    """The Estadio Latinoamericano (1946), home of Industriales: blue seats under a cantilevered roof, and six masts of lights."""
    g = city.ground(x, y)
    line = np.array(STANDS, float)
    out = np.gradient(line, axis=0)
    out = np.column_stack([out[:, 1], -out[:, 0]]) / np.linalg.norm(out, axis=1)[:, None]
    out *= np.sign((out * (line - (0, 5))).sum(1))[:, None]
    m = Model("Estadio Latinoamericano", near=7000, clear=[np.vstack([line, (line + out * 46)[::-1]]) + (x, y)])
    seats(m, line + (x, y), out, 26, g + 1.5, "bluetile", 0.5, 0.95)
    seats(m, line + out * 26 + (x, y), out, 14, g + 14, "bluetile", 0.62, 0.95)
    outer, eave = line + out * 42 + (x, y), line + out * 17 + (x, y)
    for flip in (1, -1):
        m.faces(np.stack([LEVEL(eave[:-1], g + 27.5), LEVEL(eave[1:], g + 27.5), LEVEL(outer[1:], g + 25.5), LEVEL(outer[:-1], g + 25.5)], 1)[:, ::flip], "domeblue")
        m.faces(np.stack([LEVEL(outer[:-1], g - 5), LEVEL(outer[1:], g - 5), LEVEL(outer[1:], g + 24), LEVEL(outer[:-1], g + 24)], 1)[:, ::flip], "blankwall")
    for p, q in zip(outer, eave):
        m.beam((*p, g - 5), (*p, g + 25.5), 0.8, 0.8, "concrete")
        m.beam((*p, g + 24.5), (*q, g + 27), 0.6, 0.8, "concrete")
    for k in range(len(line) - 1):
        m.solid([p for p in (line[k] + (x, y), line[k + 1] + (x, y), outer[k + 1], outer[k])], g, g + 12)
        m.solid([p for p in (eave[k], eave[k + 1], outer[k + 1], outer[k])], g + 12, g + 27)
    # The bleachers behind the outfield.
    low = np.array([(-58, 56), (-1, 75), (15, 74), (36, 66), (47, 54), (70, -4)], float)
    back = np.array([(-0.32, 0.95), (0.05, 1.0), (0.2, 0.98), (0.6, 0.8), (0.82, 0.57), (0.94, 0.34)])
    seats(m, low + (x, y), back, 20, g + 2, "bluetile", 0.42, 0.95)
    for u, v in ((-112, 40), (-92, -72), (-20, -112), (62, -72), (112, 12), (52, 100), (-52, 98)):
        m.beam((x + u, y + v, g - 6), (x + u, y + v, g + 46), 1.4, 1.4, "steel")
        way = np.array([-u, -v]) / math.hypot(u, v)
        with m.at(x + u, y + v, g + 46, math.degrees(math.atan2(way[1], way[0]))):
            m.box(-0.4, 0.4, -6, 6, -4, 5, "steel")
            m.faces([[(0.45, -5.6, -3.6), (0.45, 5.6, -3.6), (0.45, 5.6, 4.6), (0.45, -5.6, 4.6)]], "bulbs")
        m.solid(circle(1.0, 6, x + u, y + v), g, g + 50)
    yield m


def bacardi(city, x, y):
    """The Edificio Bacardí (1930): art deco in red granite and gold terracotta, with the bat on its tower."""
    ring = ccw(city.outline(x, y, 0.6))
    m = Model("Edificio Bacardí", near=5000)
    ring, g, z = block(m, city, x, y, "brickwall", "gravel", 28.0, "ochre", ring=ring, base="rosegranite", plant=False)
    skyline.bands(m, ring, g, z, 9.0, 0.4, 0.7, "ochre")
    c, turn, long, _ = box_of(ring)
    with m.at(*c, z, turn):
        for half, z0, z1 in ((5.6, 0, 8), (4.4, 8, 13), (3.0, 13, 16.5)):
            m.box(-half, half, -half, half, z0, z1, "ochre" if z0 else "brickwall", "ochre")
            cornice(m, rect(-half, half, -half, half), z1 - 0.8, 0.35, 0.6, "bluetile")
        m.lathe([(2.6, 16.5), (1.7, 18.6), (0.4, 19.6), (0.4, 20.4)], "goldtile", 8, smooth=False)
        m.poly([(0, -1.6, 21.2), (0, 0, 20.2), (0, 1.6, 21.2), (0, 0.4, 21.6), (0, -0.4, 21.6)], "bronze")
        m.poly([(0, -1.6, 21.2), (0, 0, 20.2), (0, 1.6, 21.2), (0, 0.4, 21.6), (0, -0.4, 21.6)][::-1], "bronze")
        m.solid(rect(-5.6, 5.6, -5.6, 5.6), 0, 13)
    yield m


def colon(city, x, y):
    """The gate of the Colón cemetery (1871): three round arches of pale stone, 21 m tall, with Faith, Hope and Charity on top."""
    c, turn, long, deep = box_of(city.outline(x, y, 0.4))
    g = city.ground(*c)
    m = Model("Colón Cemetery gate", near=3000, clear=[ccw(city.outline(x, y, 0.4))])
    deep = max(deep, 5.0)
    with m.at(*c, g, turn):
        u, v = long / 2, deep / 2
        arches = [(u - 8.5, u - 3.5, 0, 9.0, True), (u + 3.5, u + 8.5, 0, 9.0, True), (u - 2.6, u + 2.6, 0, 11.0, True)]
        m.wall((-u, -v), (u, -v), 0, 14, "sandpale", arches, None, deep / 2)
        m.wall((u, v), (-u, v), 0, 14, "sandpale", arches, None, deep / 2)
        m.box(-u, -u + 6, -v, v, -0.5, 14, "sandpale")
        m.box(u - 6, u, -v, v, -0.5, 14, "sandpale")
        m.flat(rect(-u, u, -v, v), 14, "stone")
        cornice(m, rect(-u, u, -v, v), 13.4, 0.5, 0.8, "stone")
        m.box(-5.5, 5.5, -v, v, 14, 18.5, "sandpale", "stone")
        m.lathe([(1.2, 18.5), (0.8, 20.4), (0.4, 21.6), (0.05, 22.2)], "white", 10)
        m.solid(rect(-u, u, -v, v), 9, 14)
        m.solid(rect(-u, -u + 6, -v, v), 0, 14)
        m.solid(rect(u - 6, u, -v, v), 0, 14)
        m.solid(rect(-5.5, 5.5, -v, v), 14, 21)
    yield m


def bacunayagua(city, x, y):
    """The Bacunayagua bridge (1959), 313 m long and 103 m over its gorge: the highest in Cuba, on one arch of concrete."""
    a, b = np.array([x - 157, y + 42.5]), np.array([x + 157, y - 42.5])
    ahead = (b - a) / np.linalg.norm(b - a)
    left, long = np.array([-ahead[1], ahead[0]]), np.linalg.norm(b - a)
    z = max(city.ground(*a), city.ground(*b), 85.0) + 1.0
    m = Model("Puente de Bacunayagua", "bridge", near=9000, clear=[np.array([a + left * 11, a - left * 11, b - left * 11, b + left * 11])])
    put = lambda s, off, h: (*(a + ahead * s + left * off), h)
    n = 28
    for s0, s1 in zip(np.linspace(0, long, n + 1), np.linspace(0, long, n + 1)[1:]):
        m.faces([[put(s0, 8, z), put(s0, -8, z), put(s1, -8, z), put(s1, 8, z)]], "roadway", s0)
        m.faces([[put(s0, -8, z - 1.6), put(s0, 8, z - 1.6), put(s1, 8, z - 1.6), put(s1, -8, z - 1.6)]], "concrete")
        for off in (-8, 8):
            m.beam(put(s0, off, z - 0.4), put(s1, off, z - 0.4), 0.4, 2.6, "pale")
    # The arch, 114 m from foot to foot and twin-ribbed, and the columns that carry the road.
    s0, s1, rise = long / 2 - 57, long / 2 + 57, 44.0
    curve = lambda s: z - 3.0 - rise * ((s - long / 2) / 57) ** 2
    at = np.linspace(s0, s1, 25)
    for off in (-4.5, 4.5):
        for p, q in zip(at, at[1:]):
            m.beam(put(p, off, curve(p)), put(q, off, curve(q)), 2.6, 3.2, "concrete")
    for p in at[::2]:
        m.beam(put(p, -4.5, curve(p)), put(p, 4.5, curve(p)), 1.2, 1.2, "concrete")
    for s in np.arange(14, long - 8, 16.2):
        foot = curve(s) if s0 < s < s1 else city.ground(*(a + ahead * s)) - 2
        for off in (-4.5, 4.5):
            if z - foot > 3:
                m.beam(put(s, off, foot), put(s, off, z - 1.6), 1.3, 1.3, "pale")
    for p, q in zip(np.linspace(0, long, 9), np.linspace(0, long, 9)[1:]):
        m.solid([put(p, 8.2, 0)[:2], put(p, -8.2, 0)[:2], put(q, -8.2, 0)[:2], put(q, 8.2, 0)[:2]], z - 1.8, z + 0.9)
    yield m


def marti(city, x, y):
    """Terminal 3 of José Martí International Airport (1998): red steel over glass, with airliners at its gates."""
    ring = ccw(city.outline(x + 115, y - 64, 2.0))
    m = Model("José Martí Airport", near=4000)
    ring, g, z = block(m, city, x, y, "clearoffice", "whiteroof", 16.0, "red", ring=ring, entry=0)
    yield m
    # Its apron lies between it and the runway, which runs to the north-east.
    c, _, _, _ = box_of(ring)
    line = np.array([np.array(city.spot(22.99965, -82.39322)), np.array(city.spot(22.97862, -82.42494))])
    ahead = (line[0] - line[1]) / np.linalg.norm(line[0] - line[1])
    side = np.array([-ahead[1], ahead[0]])
    side = side if (line[0] - c) @ side > 0 else -side
    m = Model("José Martí airliners", near=4000)
    for k, kind in enumerate(("plain", "american", "wide", "southwest", "delta", "jetblue")):
        planes.park(m, city, kind, *(c + side * 165 + ahead * (60 * k - 150)), math.degrees(math.atan2(*-side[::-1])))
    yard.tower(m, city, *(c - ahead * 210), 34.0)
    yield m


def xanadu(city, x, y):
    """The Mansión Xanadú (1930), Irénée du Pont's house on the cliff at Varadero, under green tiles."""
    m = Model("Mansión Xanadú", near=3000)
    tiled(m, city, x, y, "oldcream", "copper", 11.5, 3.6)
    c = city.outline(x, y, 0.6).mean(0)
    g = city.ground(*c)
    m.box(c[0] - 3, c[0] + 3, c[1] - 3, c[1] + 3, g + 11, g + 17.5, "oldcream")
    m.hip(c[0] - 3, c[0] + 3, c[1] - 3, c[1] + 3, g + 17.5, 2.0, "copper", 0.7)
    yield m


HOMES, OFFICE = dict(balcony=3.0), dict(bands=(3.6, "white"))
# Where each stands and what builds it: build(city, x, y) in the metres of the square that is worked on.
PLACES = [
    ("Homestead Air Reserve Base", 25.4925, -80.3880, homestead), ("Homestead-Miami Speedway", 25.45185, -80.40956, speedway), ("Turkey Point", 25.43490, -80.33261, turkeypoint),
    ("Coral Castle", 25.50067, -80.44424, coralcastle), ("Boca Chita Lighthouse", 25.524725, -80.176066, bocachita),
    ("Carysfort Reef Light", 25.2217, -80.2111, reeflight("Carysfort Reef Light", 34.0, 15.0, "rust", house="rust", cylinder=0.5)),
    ("Alligator Reef Light", 24.851795, -80.618848, reeflight("Alligator Reef Light", 43.0, 17.0, "white", "black")),
    ("Sombrero Key Light", 24.627837, -81.11084, reeflight("Sombrero Key Light", 47.0, 17.5, "rust", house="rust", cylinder=0.6)),
    ("American Shoal Light", 24.525129, -81.51944, reeflight("American Shoal Light", 36.0, 15.5, "rust", house="white")),
    ("Sand Key Light", 24.455536, -81.877691, reeflight("Sand Key Light", 37.0, 15.0, "rust", house="rust", sides=4)),
    ("Bahia Honda Rail Bridge", 24.655107, -81.289688, railbridge), ("Fat Albert", 24.6975, -81.5050, aerostat),
    ("Naval Air Station Key West", 24.5745, -81.6890, keywestnas), ("Key West International Airport", 24.5545, -81.7570, keywestairport), ("Southernmost Point", 24.54654, -81.79747, southernmost),
    ("Key West Lighthouse", 24.550628, -81.800876, keywestlight), ("Hemingway Home", 24.551198, -81.80061, hemingway), ("Fort Zachary Taylor", 24.547916, -81.810018, zacharytaylor),
    ("Fort Jefferson", 24.62860, -82.87221, jefferson), ("Custom House", 24.558346, -81.806936, customhouse), ("Cruise ship", 24.5590, -81.8088, cruise),
    ("Castillo del Morro", 23.150625, -82.356574, morro), ("La Cabaña", 23.1470, -82.3500, cabana), ("Cristo de La Habana", 23.14399, -82.344949, cristo),
    ("El Capitolio", 23.13520, -82.35960, capitolio), ("Catedral", 23.14135, -82.351855, cathedral), ("Castillo de la Real Fuerza", 23.14110, -82.34968, realfuerza),
    ("Castillo de la Punta", 23.146189, -82.357499, lapunta), ("Museo de la Revolución", 23.141591, -82.356687, revolution), ("Hotel Nacional", 23.14320, -82.38060, nacional),
    ("FOCSA", 23.142932, -82.38427, highrise("Edificio FOCSA", 121.0, "resident", how=HOMES, at=(20, 1))),
    ("Habana Libre", 23.139488, -82.382446, highrise("Hotel Habana Libre", 100.0, "hotelwhite", how=dict(bands=(3.1, "skyblue")), text="HABANA LIBRE", at=(21, 13))),
    ("Torre K", 23.138302, -82.384191, highrise("Torre K", 154.0, "silverglass", how=dict(fins=(4.2, "white")), at=(1, 13))),
    ("Hospital Hermanos Ameijeiras", 23.139659, -82.371208, highrise("Hospital Hermanos Ameijeiras", 112.0, "greytower", how=OFFICE, at=(1, -22), crown=16.0)),
    ("Port of Havana", 23.1425, -82.3318, havanaport.everything), ("José Martí Memorial", 23.122887, -82.38665, memorial), ("Russian Embassy", 23.1131, -82.4355, embassy), ("Estadio Latinoamericano", 23.118385, -82.375999, latino),
    ("Edificio Bacardí", 23.138893, -82.357035, bacardi), ("Colón Cemetery", 23.125876, -82.398705, colon), ("Puente de Bacunayagua", 23.132345, -81.680148, bacunayagua),
    ("José Martí Airport", 22.99780, -82.40850, marti), ("Mansión Xanadú", 23.173413, -81.215247, xanadu),
    ("Hotel Habana Riviera", 23.139704, -82.403952, highrise("Hotel Habana Riviera", 64.0, "resident2", how=HOMES, text="RIVIERA", at=(-24, -5))),
]


def everything(city, half=4000):
    """The landmarks on one square of the map, and a facade for each of its other towers."""
    models = []
    for _, lat, lon, build in PLACES:
        x, y = city.spot(lat, lon)
        if abs(x) < half and abs(y) < half:
            models += build(city, x, y)
    return models + list(wide.towers(city, models, 32))
