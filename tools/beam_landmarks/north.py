"""La Jolla, Miramar and Oceanside: Scripps Pier, Geisel Library, the Salk Institute, Mount Soledad, the San Diego Temple
and La Valencia; the flight line at Miramar; Oceanside Pier, Mission San Luis Rey and the Top Gun House; San Onofre's domes."""
import math

import numpy as np

from . import skyline
from .aircraft import body, fin, helicopter, pair
from .bay import pier
from .civic import cornice, flag, parapet, rect
from .kit import Model, ccw, circle, shrink
from .places import arcade, finials


def rounded(ring, times=2):
    """An outline with its corners cut off, again and again."""
    p = np.asarray(ring, float)
    for _ in range(times):
        q = np.roll(p, -1, 0)
        p = np.stack([0.78 * p + 0.22 * q, 0.22 * p + 0.78 * q], 1).reshape(-1, 2)
    return ccw(p)


def notched(w, arm):
    """A square of half width w whose corners step in twice."""
    b = (w + arm) / 2
    quarter = [(w, -arm), (w, arm), (b, arm), (b, b), (arm, b), (arm, w)]
    out, spin = [], np.eye(2)
    for _ in range(4):
        out += [spin @ p for p in quarter[1:]]
        spin = spin @ np.array([[0, -1], [1, 0]])
    return ccw(np.array(out))


def scripps(city):
    """The Ellen Browning Scripps Memorial Pier (1988): 330 m of concrete with a wide head for the instruments."""
    m = Model("Scripps Pier", near=3500)
    pier(m, [(-664, 570.5, 9.2), (-800, 616, 9.6), (-935, 661.5, 10.0)], 7.2, "concrete", "concrete", 10.5, 2, "steel", 0)
    pier(m, [(-935, 661.5, 10.0), (-980, 676.5, 10.0)], 14.5, "concrete", "concrete", 9, 3, "steel", 0)
    turn = math.degrees(math.atan2(-15, 45)) + 180
    with m.at(-958, 669, 10, turn):
        m.prism(rect(-12, -5, -6, 0), 0, 3.4, "pale", "white")
        m.prism(rect(10, 15, -4, 1), 0, 3.0, "pale", "white")
        m.tube([(4, 4, 0), (4, 4, 9)], [0.2, 0.08], "steel", 5)
        m.beam((17, 5, 0.4), (22, 9, 5), 0.3, 0.3, "orange")
        m.solid(rect(-12, 15, -6, 4), 0, 3.4)
    return m


def geisel(city):
    """Geisel Library (1970): six floors of glass held up like a lantern by sloping concrete piers."""
    x, y = 882, 2236
    g = city.top(x + 60, y + 20, 2) or city.ground(x, y)
    g = min(g, city.ground(x, y))
    m = Model("Geisel Library", clear=[circle(48, 16, x, y - 2)], near=5000)
    with m.at(x, y, g):
        # The forum deck, and the glass core that carries the lantern.
        deck = rect(-37, 37, -31, 31)
        m.prism(deck, -8, 5.4, "concrete", "stone")
        parapet(m, deck, 5.4, 1.0, "concrete", 0.4)
        m.solid(deck, -8, 6)
        m.prism(notched(13, 8), 5.4, 16, "clearoffice", foot=5.4)
        m.solid(notched(13, 8), 5.4, 16)
        for w, z in ((19, 14.6), (26, 18.4), (33, 22.2), (29.5, 26.2), (26, 30.0), (22, 33.8)):
            arm = w * 0.62
            slab, glass = notched(w, arm), notched(w - 1.5, arm - 1.0)
            m.prism(slab, z - 1.1, z, "concrete", "concrete", "concrete")
            m.prism(glass, z, z + 2.9, "clearglass", foot=z)
            m.solid(slab, z - 1.1, z + 2.9)
        top = notched(20.5, 12.7)
        m.prism(top, 36.6, 37.6, "concrete", "gravel", "concrete")
        parapet(m, top, 37.6, 0.7, "concrete", 0.6)
        m.prism(rect(-7, 7, -9, 9), 37.6, 40, "louvre", "gravel")
        for k in range(4):  # the sloping piers, four to a side, with their feet by the core
            with m.at(0, 0, 0, 90 * k):
                for v in (-15.5, -5.4, 5.4, 15.5):
                    low, high = 12.5, 31.5
                    side = np.array([[low, v, 5.4], [high, v, 21.4], [high + 1.4, v, 21.4], [high + 1.4, v, 24.6], [high - 1.0, v, 24.6], [low - 3.4, v, 9.4], [low - 3.4, v, 5.4]])
                    a, b = side + [0, 0.75, 0], side - [0, 0.75, 0]
                    m.poly(a[::-1], "concrete")
                    m.poly(b, "concrete")
                    m.faces(np.stack([a, np.roll(a, -1, 0), np.roll(b, -1, 0), b], 1)[:, ::-1], "concrete")
        with m.detail(1):
            m.box(-6, 6, -44, -31, -8, 4.8, "concrete", "stone")
            m.box(-3, 3, -52, -31, -7.8, -7.2, "stone")
    return m


def salk(city):
    """The Salk Institute (1965): two laboratories facing each other across a bare travertine court with a line of water."""
    g = city.ground(80, 2894)
    m = Model("Salk Institute", clear=[rect(20, 138, 2838, 2950)], near=3000)
    m.flat(rect(22, 134, 2869, 2919), g + 0.35, "stone")
    m.flat(rect(44, 122, 2893.6, 2894.2), g + 0.42, "pool")
    m.box(42, 45, 2890, 2898, g, g + 0.8, "stone", "pool")
    for f, base in ((1, 2920.0), (-1, 2867.0)):
        lab = rect(41, 121, min(base, base + 23 * f), max(base, base + 23 * f))
        for k in range(3):
            z = g + 5.4 * k
            m.prism(lab, z, z + 3.1, "clearglass", foot=z)
            m.prism(shrink(lab, -1.2), z + 3.1, z + 5.4, "concrete", "concrete", "concrete")
        m.flat(shrink(lab, 1), g + 16.25, "solar")
        parapet(m, shrink(lab, -1.2), g + 16.2, 1.0, "concrete", 0.4)
        m.solid(lab, g - 1, g + 17)
        for x0, x1 in ((24, 40), (122, 134)):  # offices to the west, plant to the east
            end = rect(x0, x1, min(base, base + 24 * f), max(base, base + 24 * f))
            m.prism(end, g - 1, g + 16.6, "concrete" if x0 > 100 else "sandwall", "gravel", foot=g)
            m.solid(end, g - 1, g + 16.6)
        for k in range(5):
            x = 42 + 18.2 * k
            # The study towers: teak screens between fins of concrete, turned to the ocean.
            near, far = base - 6.4 * f, base - 14.2 * f
            for a in (x, x + 11.2):
                m.box(a - 0.25, a + 0.25, min(near, far), max(near, far), g, g + 15.6, "concrete")
            m.box(x, x + 11.2, min(near, near + 0.4 * f), max(near, near + 0.4 * f), g, g + 15.6, "concrete")
            for lv in range(4):
                z = g + 0.2 + 3.9 * lv
                m.box(x, x + 11.2, min(near, far), max(near, far), z + 3.4, z + 3.9, "concrete")
                if lv in (0, 2):
                    continue
                with m.detail(1):  # two rooms a floor, each with a sawtooth of windows
                    for r in (0.6, 6.0):
                        wall = [(x + r, near - 0.3 * f), (x + r, far + 2.6 * f), (x + r + 2.6, far + 0.4 * f), (x + r + 4.6, far + 0.4 * f), (x + r + 4.6, near - 0.3 * f)]
                        m.prism(wall, z, z + 3.4, "teak")
                        m.faces([[(x + r - 0.02, far + 2.65 * f, z + 0.7), (x + r + 2.58, far + 0.42 * f, z + 0.7), (x + r + 2.58, far + 0.42 * f, z + 3.0), (x + r - 0.02, far + 2.65 * f, z + 3.0)][::o] for o in (1, -1)], "pane")
            m.box(x + 4.4, x + 6.8, min(near, base), max(near, base), g, g + 15.6, "concrete")  # bridge and stairs
            m.solid(rect(x, x + 11.2, min(near, far), max(near, far)), g, g + 16)
            back = base + 23 * f
            m.box(x + 1.5, x + 9.5, min(back, back + 5.5 * f), max(back, back + 5.5 * f), g - 1, g + 17.6, "concrete")
            m.solid(rect(x + 1.5, x + 9.5, min(back, back + 5.5 * f), max(back, back + 5.5 * f)), g - 1, g + 17.6)
    return m


def soledad(city):
    """The Mount Soledad Veterans Memorial: a 9 m cross over curving walls of black granite, and the television masts."""
    x, y = 217.5, -2350.0
    g = city.ground(x, y)
    m = Model("Mount Soledad cross", near=5000)
    for k, high in enumerate((0.6, 1.2, 1.8, 2.4)):
        m.box(x - 5 + k, x + 5 - k, y - 5 + k, y + 5 - k, g + high - 0.6, g + high, "stone")
    m.box(x - 1.5, x + 1.5, y - 1.5, y + 1.5, g + 2.4, g + 4.2, "stone")
    m.box(x - 0.55, x + 0.55, y - 0.45, y + 0.45, g + 4.2, g + 13, "white")
    m.box(x - 2.4, x + 2.4, y - 0.45, y + 0.45, g + 9.4, g + 10.6, "white")
    m.solid(circle(3, 8, x, y), g, g + 13)
    for r, a0, a1 in ((10.5, 100, 250), (13, 95, 262), (15.5, 60, 275), (18, 40, 290), (20.5, 30, 300), (23, 20, 310)):
        for s in np.arange(a0, a1, 24):
            t = np.radians(np.linspace(s, min(a1, s + 19), 6))
            ring = np.concatenate([np.column_stack([x + r * np.cos(t), y + r * np.sin(t)]), np.column_stack([x + (r + 0.5) * np.cos(t[::-1]), y + (r + 0.5) * np.sin(t[::-1])])])
            low = min(city.ground(*p) for p in ring)  # the walls step down with the hill
            m.prism(ring, low - 0.5, low + 1.7, "black", "stone")
    fx, fy = x + 14, y + 3
    foot = city.ground(fx, fy) - 0.3  # the hill falls away beside the cross
    m.tube([(fx, fy, foot), (fx, fy, g + 21)], [0.2, 0.1], "white", 8)
    flag(m, fx, fy, g + 20.6, 4.4)
    yield m
    mx, my = -268, -2432
    g = city.ground(mx, my)
    m = Model("Mount Soledad mast", near=6000)
    lattice(m, mx, my, g, 77, 3.4, 0.8)
    yield m


def lattice(m, x, y, g, high, wide, top):
    """A three-legged mast in red and white bands, with a light on it."""
    legs = lambda z: [(x + r * math.cos(a), y + r * math.sin(a), g + z) for r in [wide + (top - wide) * z / high] for a in (0.4, 0.4 + 2 * math.pi / 3, 0.4 + 4 * math.pi / 3)]
    steps = np.linspace(0, high, 23)
    for k, (z0, z1) in enumerate(zip(steps, steps[1:])):
        a, b = legs(z0), legs(z1)
        paint = "red" if k // 3 % 2 == 0 else "white"
        for i in range(3):
            m.beam(a[i], b[i], 0.28, 0.28, paint)
            m.beam(a[i], b[(i + 1) % 3], 0.13, 0.13, paint)
            with m.detail(1):
                m.beam(b[i], b[(i + 1) % 3], 0.13, 0.13, paint)
    with m.detail(1):
        for z, a in ((58, 0.8), (52, 2.6), (64, 4.4)):
            m.box(x + 1.6 * math.cos(a) - 0.7, x + 1.6 * math.cos(a) + 0.7, y + 1.6 * math.sin(a) - 0.7, y + 1.6 * math.sin(a) + 0.7, g + z, g + z + 1.6, "white")
    m.tube([(x, y, g + high), (x, y, g + high + 6)], 0.1, "white", 5)
    m.lathe([(0.2, g + high + 6), (0.4, g + high + 6.4), (0.1, g + high + 6.8)], "redlamp", 6, x, y)
    m.solid(circle(wide, 6, x, y), g, g + high * 0.45)
    m.solid(circle(wide * 0.6, 6, x, y), g + high * 0.45, g + high)


def temple(city):
    """The San Diego California Temple (1993): white walls and two clusters of spires, 58 m high."""
    ring = city.outline(1713, 598, 0.8)
    g = city.ground(1713, 585)
    m = Model("San Diego California Temple", clear=[ring], near=7000)
    m.prism(ring, g - 2, g + 13, "templewall", "pale", foot=g)
    parapet(m, ring, g + 13, 1.2, "white")
    cornice(m, ring, g + 12.2, 0.5, 0.8, "white")
    m.solid(ring, g - 2, g + 14)
    for x, y in ((1702, 609), (1724, 609), (1702, 586), (1724, 586)):
        d = rect(-7, 7, -7, 7) @ (np.array([[1, 1], [-1, 1]]) / math.sqrt(2)) + (x, y)
        m.prism(d, g + 13, g + 17, "templewall", "gravel", foot=g + 13)
        parapet(m, d, g + 17, 0.8, "white", 0.4)
    m.lathe([(5, g + 13), (5, g + 17.6), (0.3, g + 20)], "clearglass", 8, 1713, 597.5, smooth=False)
    for x, statue in ((1733, True), (1692.5, False)):
        y = 597.0
        def star(r):  # two squares, one turned: an eight-pointed star
            a = np.radians(np.arange(0, 360, 22.5))
            q = np.where(np.arange(16) % 2, 0.72, 1.0) * r
            return np.column_stack([x + q * np.cos(a), y + q * np.sin(a)])
        for r, z0, z1 in ((9.5, -2, 23), (7.0, 23, 28), (4.6, 28, 34)):
            s = star(r)
            m.prism(s, g + z0, g + z1, "templewall", "white", foot=g)
            parapet(m, s, g + z1, 0.9, "white", 0.4)
            m.solid(circle(r, 8, x, y), g + z0, g + z1)
        spike = lambda px, py, r, z0, z1: m.lathe([(r, g + z0), (r * 0.8, g + z0 + 0.45 * (z1 - z0)), (0.06, g + z1)], "white", 8, px, py, smooth=False)
        spike(x, y, 2.3, 33, 57 if statue else 56)
        for k in range(4):
            a = math.radians(90 * k)
            spike(x + 6.4 * math.cos(a), y + 6.4 * math.sin(a), 1.15, 23, 42)
            b = math.radians(90 * k + 45)
            spike(x + 5.4 * math.cos(b), y + 5.4 * math.sin(b), 0.9, 27, 38)
            with m.detail(1):
                spike(x + 9.0 * math.cos(a), y + 9.0 * math.sin(a), 0.7, 22, 31)
        if statue:  # the angel with a trumpet
            m.lathe([(0.35, g + 56.6), (0.5, g + 57.4), (0.3, g + 58.6), (0.38, g + 59.2), (0.2, g + 59.7), (0.24, g + 60), (0.02, g + 60.4)], "gold", 8, x, y)
            m.beam((x, y, g + 59.6), (x + 1.5, y, g + 60), 0.1, 0.1, "gold")
        m.solid(circle(3, 8, x, y), g + 34, g + 56)
    return m


def valencia(city):
    """La Valencia (1926), La Jolla's pink hotel, with its tiled tower."""
    m = Model("La Valencia Hotel", near=2600)
    ring = city.outline(-2490, -1372, 0.5)
    m.clear.append(ring)
    g = city.ground(-2490, -1372)
    m.prism(ring, g - 6, g + 21, "pinkwall", "terracotta", foot=g)
    m.solid(ring, g - 6, g + 22)
    parapet(m, ring, g + 21, 0.9, "pink")
    with m.detail(1):
        for a, b, ahead, out, length in skyline.edges(ring, 9):  # eaves of tile along the walls
            p, q = a + out * 0.8, b + out * 0.8
            r, s = b - out * 3, a - out * 3
            m.faces([[(*p, g + 20.6), (*q, g + 20.6), (*r, g + 23), (*s, g + 23)], [(*r, g + 21), (*s, g + 21), (*s, g + 23), (*r, g + 23)]], "tile")
    with m.at(-2488.5, -1359, g, -32):
        box = rect(-3.4, 3.4, -3.4, 3.4)
        m.prism(box, 20, 25, "pinkwall", foot=20)
        for a, b in zip(box, np.roll(box, -1, 0)):
            m.wall(a, b, 25, 29, "pink", [(0.9, 3.0, 0.5, 3.4, True), (3.8, 5.9, 0.5, 3.4, True)], None, 0.5)
        cornice(m, box, 28.6, 0.5, 0.6, "cream")
        m.dome(3.3, 2.8, 29.1, "goldtile", 16)
        m.lathe([(0.7, 31.8), (0.7, 33), (0.9, 33.1), (0.05, 34.4)], "bluetile", 8)
        m.solid(box, 20, 32)
    return m


def childrens(city):
    """The Children's Pool (1931): a curved sea wall round the seals' beach, and the lifeguards' station."""
    m = Model("Children's Pool", near=2200)
    line = np.array([(-2983.5, -1524), (-2985.8, -1508), (-2985.2, -1492), (-2980, -1478), (-2970, -1464.5), (-2956, -1455), (-2943, -1451.6), (-2934, -1450.8)])
    way = np.gradient(line, axis=0)
    side = np.column_stack([-way[:, 1], way[:, 0]]) / np.linalg.norm(way, axis=1)[:, None] * 1.5
    a, b = line + side, line - side
    m.clear.append(np.concatenate([a, b[::-1]]))
    for i in range(len(line) - 1):
        quad = [a[i], b[i], b[i + 1], a[i + 1]]
        m.prism(quad, -3, 4.8, "concrete", "stone")
        m.solid(quad, -3, 4.8)
    with m.detail(1):
        m.rail(np.column_stack([line + side * 0.8, np.full(len(line), 4.8)]), 1.0, "steel", 2.4, 2)
    g = city.ground(-2960, -1527)
    with m.at(-2960, -1527, g, 8):
        m.clear.append(np.array([(-2968, -1537), (-2952, -1537), (-2952, -1518), (-2968, -1518)], float))
        m.prism(rect(-5.5, 5.5, -4.5, 4.5), -2, 3.4, "sandwall", "gravel", foot=0)
        m.prism(rect(-3, 3, -3, 3), 3.4, 7.6, "clearglass", foot=3.4)
        m.prism(rect(-4.2, 4.2, -4.2, 4.2), 7.6, 8.2, "copper", "copper", "copper")
        m.solid(rect(-5.5, 5.5, -4.5, 4.5), -2, 7)
    return m


def hospital(city):
    """Jacobs Medical Center (2016): curving white and blue floors, one wing over another."""
    outline = city.outline(1925, 1858, 1.0)
    m = Model("Jacobs Medical Center", near=3500, clear=[outline])
    g = min(city.ground(1925, 1858), city.ground(1880, 1840))
    m.prism(outline, g, g + 9, "clearoffice", "gravel", foot=g)
    m.solid(outline, g, g + 9)
    main = rounded([(1871, 1846), (1926, 1893), (1944, 1878), (1948, 1860), (1932, 1832), (1884, 1828)])
    wing_ = rounded([(1875, 1838), (1958, 1826), (1962, 1812), (1954, 1807), (1903, 1815), (1878, 1826)])
    for ring, z0, z1 in ((wing_, 9, 34), (main, 9, 52)):
        m.prism(ring, g + z0, g + z1, "bayblue", "gravel", smooth=True, foot=g)
        skyline.bands(m, ring, g + z0, g + z1 + 0.6, 4.3, 1.1, 1.5, "white")
        parapet(m, ring, g + z1, 1.6, "white", 0.5)
        m.solid(ring, g + z0, g + z1 + 1.5)
    x, y = 1901, 1858
    m.lathe([(9, g + 52), (9.6, g + 54.4)], "pale", 8, x, y, smooth=False)
    m.flat(circle(9.6, 8, x, y), g + 54.4, "brick")
    m.flat(circle(6, 24, x, y), g + 54.45, "pale")
    for bar in (rect(-2.6, -1.5, -3, 3), rect(1.5, 2.6, -3, 3), rect(-1.5, 1.5, -0.6, 0.6)):
        m.flat(bar + (x, y), g + 54.5, "red")
    m.prism(rounded([(1926, 1862), (1940, 1872), (1942, 1858), (1932, 1850)]), g + 52, g + 58, "louvre", "gravel")
    return m


def palisade(city):
    """The Palisade (2019): University City's 23-storey tower, newer than the lidar."""
    outline = city.outline(3263, 731, 1.0)
    m = Model("Palisade tower", clear=[outline], near=4000)
    g = city.ground(3285, 715)
    ring = ccw(np.array([(3253, 755.6), (3270.5, 775), (3300.5, 750), (3301.6, 689), (3273.7, 689), (3273.7, 706.4), (3278, 711.7), (3278, 731)]))
    m.prism(outline, g, g + 8, "podium", "gravel", foot=g)
    m.solid(outline, g, g + 8)
    m.prism(ring, g + 8, g + 76, "resident", "white", foot=g)
    parapet(m, ring, g + 76, 1.3, "white")
    skyline.balconies(m, ring, g + 10, g + 75, 3.1)
    skyline.plant(m, ring, g + 76, np.random.default_rng(7))
    m.faces([[(3246, 712, g + 8.1), (3254, 712, g + 8.1), (3254, 736, g + 8.1), (3246, 736, g + 8.1)]], "pool")
    m.solid(ring, g + 8, g + 78)
    return m


def osprey(s, paint="gull"):
    """An MV-22 with its rotors up, nose to +x."""
    body(s, [(-8.4, 0.3, 0.3, 2.9), (-5.5, 0.95, 0.9, 2.3), (-3, 1.25, 1.25, 1.9), (4.8, 1.25, 1.25, 1.9), (7.0, 0.95, 0.95, 1.7), (8.6, 0.15, 0.15, 1.5)], paint, 12)
    pair(s, [(-1.6, 1.0, 3.3), (0.9, 1.0, 3.3), (0.6, 7.0, 3.6), (-1.6, 7.0, 3.6)], 0.4, paint)
    pair(s, [(-9.0, 0.2, 3.3), (-7.2, 0.2, 3.3), (-7.4, 2.8, 3.4), (-8.9, 2.8, 3.4)], 0.2, paint)
    pair(s, [(-9.1, 2.8, 2.6), (-7.4, 2.8, 2.6), (-8.0, 2.8, 5.4), (-9.3, 2.8, 5.4)], 0.14, paint)
    for f in (-1, 1):
        y = 7.4 * f
        s.lathe([(0.35, 1.7), (0.75, 2.4), (0.8, 4.2), (0.55, 5.6), (0.2, 6.1)], paint, 10, -0.4, y)
        for k in range(3):
            a = math.radians(120 * k + 20 * f)
            u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
            c = np.array([-0.4, y])
            fin(s, [(*(c + u * 0.3 - v * 0.35), 5.95), (*(c + u * 5.7 - v * 0.22), 5.85), (*(c + u * 5.7 + v * 0.22), 5.95), (*(c + u * 0.3 + v * 0.35), 6.1)], 0.08, "dark")
    with s.detail(1):
        s.poly([(7.1, -0.85, 2.1), (7.9, 0, 1.95), (7.1, 0.85, 2.1), (6.2, 0.9, 2.75), (6.2, -0.9, 2.75)], "canopy")
        for x, y in ((5.4, 0), (-0.6, 1.5), (-0.6, -1.5)):
            s.tube([(x, y - 0.15, 0.4), (x, y + 0.15, 0.4)], 0.4, "black", 8, True)
            s.beam((x, y, 0.4), (x, y * 0.7, 1.4), 0.16, 0.16, "steel")


def miramar(city):
    """The flight line at Marine Corps Air Station Miramar, with its helicopters and tiltrotors where the photo shows them."""
    m = Model("Miramar flight line", near=2400)
    m.part("stallion", lambda s: helicopter(s, "gull", 21.0, 7, 11.5))
    m.part("osprey", osprey)
    spot = lambda px, py: (-600 + px * 0.857, -332 - py * 0.857)
    heavy = ((830, 242), (845, 288), (855, 332), (868, 375), (880, 418), (892, 462), (740, 268), (752, 313), (764, 356), (776, 400), (789, 444), (800, 487), (811, 530),
             (660, 337), (672, 382), (685, 425), (697, 469), (582, 407), (603, 494), (615, 537), (627, 581), (505, 475), (513, 520), (525, 563), (537, 606), (430, 425),
             (413, 466), (381, 553), (367, 595), (947, 241), (937, 205))
    tilt = ((95, 230), (78, 271), (62, 315), (47, 357), (20, 154), (200, 220), (185, 262), (168, 305), (152, 349), (136, 391), (120, 434), (289, 254), (273, 297), (258, 340),
            (242, 382), (226, 424), (210, 466), (180, 551), (163, 593), (380, 288), (333, 369), (110, 188))
    for name, places, turn, long, wide in (("stallion", heavy, 199, 10, 2.5), ("osprey", tilt, 160.5, 8.5, 8)):
        a = math.radians(turn)
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        for p in places:
            x, y = spot(*p)
            g = city.ground(x, y)
            m.place(name, x, y, g, turn)
            m.clear.append(circle(11, 8, x, y))
            m.solid([(x, y) + u * i + v * j for i, j in ((-long, -wide), (long, -wide), (long, wide), (-long, wide))], g, g + 5.5)
    return m


def oceanside(city):
    """Oceanside Pier (1987): 590 m of timber, the longest wooden pier on the west coast. Its restaurant burned in 2024."""
    m = Model("Oceanside Pier", near=4500)
    line = [(-2222, -1141, 13.0), (-2262, -1172, 10.4), (-2301, -1203, 9.8), (-2480, -1327, 9.8), (-2672, -1469, 9.8)]
    pier(m, line, 7.4, "wood", "redwood", 9, 3, "white", 2)
    a = math.degrees(math.atan2(-142, -192))
    for px, py in ((715, 312), (615, 382), (520, 460), (418, 530), (320, 597), (218, 672)):  # the bays for anglers
        m.clear.append(circle(11, 8, -2740 + px * 0.5383, -1070 - py * 0.5383))
        with m.at(-2740 + px * 0.5383, -1070 - py * 0.5383, 9.8, a):
            for f in (-1, 1):
                box = rect(-3.6, 3.6, min(3.6 * f, 6.8 * f), max(3.6 * f, 6.8 * f))
                m.prism(box, -0.9, 0, "redwood", "wood", "redwood")
                for x in (-3, 3):
                    m.beam((x, 6.2 * f, -12.5), (x, 6.2 * f, -0.9), 0.45, 0.45, "redwood")
                with m.detail(1):
                    m.rail([(-3.6, 3.7 * f, 0), (-3.6, 6.8 * f, 0), (3.6, 6.8 * f, 0), (3.6, 3.7 * f, 0)], 1.05, "white", 2.4, 3, 0.09)
                    m.prism(rect(-1.8, 1.8, min(4.4 * f, 6.2 * f), max(4.4 * f, 6.2 * f)), 0, 2.4, "blue", "white")
    with m.at(-2686, -1479, 9.8, a):
        head = ccw(np.array([(-17, -17), (17, -17), (17, 17), (-17, 17)], float))
        m.prism(head, -0.9, 0, "redwood", "wood", "redwood")
        for x in np.linspace(-15, 15, 5):
            for y in np.linspace(-15, 15, 5):
                m.beam((x, y, -13), (x, y, -0.9), 0.5, 0.5, "redwood")
        with m.detail(1):
            m.rail([(-17, 4, 0), (-17, 17, 0), (17, 17, 0), (17, -17, 0), (-17, -17, 0), (-17, -4, 0)], 1.05, "white", 3, 3, 0.09)
        m.solid(head, -1, 1)
        m.clear.append(circle(26, 12, -2686, -1479))
    return m


def sanluisrey(city):
    """Mission San Luis Rey (1815), the King of the Missions: a white church with one bell tower and a cloister beside it."""
    g = city.ground(3790, 3020)
    m = Model("Mission San Luis Rey", near=4500, clear=[city.outline(3788, 3045, 0.5), rect(3776, 3806, 3017, 3076)])
    turn = -84.5  # from the altar to the door
    a = np.array([3784.0, 3072.0])
    with m.at(*a, g, turn):
        long, half = 52.5, 6.6
        m.prism(rect(0, long - 1, -half, half), -1, 9.2, "white")
        m.gable(0, long - 1, -half, half, 9.2, 3.6, "tile", "white", 0.5)
        m.solid(rect(0, long, -half, half), -1, 12)
        cross = rect(8, 20, -11, 11)
        m.prism(cross, -1, 8.6, "white")
        with m.at(14, 0, 0, 90):
            m.gable(-11, 11, -6, 6, 8.6, 3.2, "tile", "white", 0.5)
        m.solid(cross, -1, 11)
        m.lathe([(3.6, 9.6), (3.6, 13)], "white", 8, 14, 0, smooth=False)
        m.dome(3.6, 2.4, 13, "white", 16, 14, 0)
        m.lathe([(1.1, 15.2), (1.1, 17.2), (1.3, 17.3), (0.1, 18.4)], "clearglass", 8, 14, 0, smooth=False)
        with m.detail(1):
            for k in (25, 32, 39, 46):
                for f in (-1, 1):
                    m.box(k - 0.7, k + 0.7, min(half * f, (half + 0.06) * f), max(half * f, (half + 0.06) * f), 5.4, 7.6, "pane")
        # The front: a flat gable with curved shoulders, a niche, four half columns and a round window.
        front = [(-half - 0.6, 0), (half + 0.6, 0), (half + 0.6, 10)]
        front += [(4.9, 10.2), (4.3, 11.8), (2.8, 13.0), (1.6, 14.4), (0, 15.0), (-1.6, 14.4), (-2.8, 13.0), (-4.3, 11.8), (-4.9, 10.2), (-half - 0.6, 10)]
        z0 = np.array([(long, u, v) for u, v in front])
        m.poly(z0, "white")
        m.poly((z0 - [1.0, 0, 0])[::-1], "white")
        m.faces(np.stack([z0 - [1.0, 0, 0], np.roll(z0, -1, 0) - [1.0, 0, 0], np.roll(z0, -1, 0), z0], 1), "white")
        m.wall((long + 0.05, -1.7), (long + 0.05, 1.7), 0, 4.6, "stone", [(0.5, 2.9, 0, 4, True)], "teak", 0.5)
        m.poly([(long + 0.06, 1.1 * math.cos(t), 8.4 + 1.1 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 14, endpoint=False)], "pane")
        with m.detail(1):
            for u in (-5.6, -2.9, 2.9, 5.6):
                m.lathe([(0.42, 0), (0.32, 0.4), (0.3, 8.6), (0.5, 9)], "stone", 10, long + 0.2, u)
            m.box(long, long + 0.5, -6.6, 6.6, 9.0, 9.7, "stone")
            for u in (-4.2, 4.2):
                m.wall((long + 0.06, u - 0.8), (long + 0.06, u + 0.8), 4.2, 7.4, "white", [(0.3, 1.3, 0.3, 2.8, True)], "sand", 0.4)
            m.box(long - 0.6, long - 0.4, -0.08, 0.08, 15, 17.2, "iron")
            m.box(long - 0.6, long - 0.4, -0.6, 0.6, 16.2, 16.4, "iron")
        # The bell tower at the east corner of the front.
        with m.at(long - 4.0, half + 3.6, 0):
            m.prism(rect(-3.8, 3.8, -3.8, 3.8), -1, 11, "white")
            for h, d, z in ((4.8, 3.6, 11), (4.0, 2.9, 16.4)):
                cornice(m, rect(-d, d, -d, d), z, 0.5, 0.5, "stone")
                cut = d * 0.62  # corners cut off, as the tower's are
                box = ccw(np.array([(-d, -cut), (-cut, -d), (cut, -d), (d, -cut), (d, cut), (cut, d), (-cut, d), (-d, cut)]))
                for p, q in zip(box, np.roll(box, -1, 0)):
                    w = np.linalg.norm(q - p)
                    m.wall(p, q, z + 0.5, z + 0.5 + h, "white", [(w * 0.24, w * 0.76, 0.5, h * 0.84, True)] if w > 2.6 else [], None, 0.5)
                m.flat(box, z + 0.5 + h, "white")
                with m.detail(1):
                    m.lathe([(0.7, z + 1.6), (0.55, z + 2.4), (0.1, z + 2.8)], "bronze", 10)
            m.dome(2.7, 2.2, 20.9, "white", 16)
            m.lathe([(0.8, 22.9), (0.8, 24.2), (0.05, 25.2)], "white", 8)
            m.tube([(0, 0, 25), (0, 0, 26.6)], 0.06, "iron", 4)
            m.solid(rect(-3.8, 3.8, -3.8, 3.8), -1, 25)
        # The mortuary chapel, eight-sided, on the garden side.
        with m.at(33, half + 5.4, 0):
            m.lathe([(5.2, -1), (5.2, 7.4)], "white", 8, 0, 0, 22.5, 382.5, smooth=False)
            m.dome(4.6, 3.2, 7.4, "white", 16)
            m.lathe([(0.9, 10.4), (0.9, 11.8), (0.05, 12.8)], "white", 8)
            m.solid(circle(5, 8), -1, 10)
    # The convent's front walk: a row of arches facing the road.
    start, end = np.array([3727.0, 3005.0]), np.array([3778.0, 3016.5])
    arcade(m, start, end, city.ground(3750, 3008), 4.6, 4.4, 4.2, "white")
    m.clear.append(np.array([(3726, 3001), (3780, 3013), (3778.5, 3019), (3725, 3008)], float))
    f = np.array([3785.0, 2984.0])
    z = city.ground(*f)
    m.lathe([(4.2, z - 0.4), (4.2, z + 0.7), (3.7, z + 0.7), (3.7, z + 0.3)], "stone", 16, *f)
    m.flat(circle(3.8, 16, *f), z + 0.45, "pool")
    return m


def topgun(city):
    """The Graves House (1887), a Queen Anne cottage known as the Top Gun House."""
    ring = city.outline(-2163, -1176, 0.4)
    c = ring.mean(0)
    g = city.ground(*c)
    m = Model("Top Gun House", clear=[ring], near=1600)
    with m.at(*c, g, 35):
        m.prism(rect(-6, 6, -4.6, 4.6), -0.5, 0.7, "brick")
        m.prism(rect(-5.6, 5.6, -4.2, 4.2), 0.7, 4.4, "cottage", foot=0.7)
        m.hip(-5.6, 5.6, -4.2, 4.2, 4.4, 4.2, "shingle", 0.6)
        with m.at(-2.4, 0, 0, 90):  # the gable over the bay window
            m.prism(rect(-5.4, 4.2, -1.9, 1.9), 0.7, 5.2, "cottage", foot=0.7)
            m.gable(-5.4, 4.2, -1.9, 1.9, 5.2, 2.4, "shingle", "cottage", 0.35)
        m.box(-0.2, 5.8, -6.2, -4.2, 0.5, 0.7, "wood")
        m.faces([[(-0.4, -6.5, 3.4), (6.0, -6.5, 3.4), (6.0, -4.1, 4.3), (-0.4, -4.1, 4.3)], [(-0.4, -4.1, 4.2), (6.0, -4.1, 4.2), (6.0, -6.5, 3.3), (-0.4, -6.5, 3.3)]], "shingle")
        with m.detail(1):
            for x in (0, 1.9, 3.8, 5.6):
                m.box(x - 0.08, x + 0.08, -6.2, -6.04, 0.7, 3.4, "white")
            m.rail([(1.9, -6.1, 0.7), (5.6, -6.1, 0.7), (5.6, -4.2, 0.7)], 0.9, "white", 0.4, 2)
            m.box(0.6, 1.5, -4.28, -4.2, 0.7, 2.9, "white")
            m.box(3.2, 4.6, 0.6, 1.4, 5.5, 9.4, "brick")
        m.solid(rect(-5.6, 5.6, -4.2, 4.2), -0.5, 7)
    return m


def onofre(city):
    """San Onofre Nuclear Generating Station (1983, shut since 2013): the two containment domes. Their places and heights are the
    2016 coastal lidar's; the halls between them are the survey's own."""
    spots = [city.spot(33.369231, -117.555475), city.spot(33.368594, -117.55427)]
    m = Model("San Onofre Nuclear Generating Station", clear=[circle(26, 24, *spot) for spot in spots], near=4000)
    for spot in spots:
        g = city.ground(*spot)
        with m.at(*spot, 0, 45):
            m.lathe([(24, g - 1), (24, 35.8)], "concrete", 48)
            m.lathe([(24.6, 33.6), (24.6, 35.4), (24, 35.8)], "pale", 48)
            m.dome(24, 24, 35.8, "pale", 48, steps=10)
            arch = [(24.3 * math.cos(t), 0, 35.8 + 24.3 * math.sin(t)) for t in np.linspace(0, math.pi, 25)]
            m.tube(arch, 0.5, "concrete", 4)  # the walkway over the top
            with m.detail(1):
                m.lathe([(2.2, 59.6), (2.2, 60.6), (0.1, 60.8)], "steel", 12)
                for k in range(8):
                    a = math.radians(45 * k + 22.5)
                    m.beam((24.4 * math.cos(a), 24.4 * math.sin(a), g), (24.4 * math.cos(a), 24.4 * math.sin(a), 35.8), 1.6, 1.0, "pale")
            m.solid(circle(24, 20), g - 1, 36)
            m.solid(circle(19, 20), 36, 52)
            m.solid(circle(10, 16), 52, 60)
    return m


def la_jolla(city):
    for build in (scripps, geisel, salk, temple, valencia, childrens, hospital, palisade):
        yield build(city)
    yield from soledad(city)


def miramar_(city):
    yield miramar(city)


def oceanside_(city):
    for build in (oceanside, sanluisrey, topgun):
        yield build(city)
