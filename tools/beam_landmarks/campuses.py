"""UC San Diego with its outdoor art, the theatres and Birch Aquarium, the Torrey Pines lodge and gliderport, San Diego State and the
University of San Diego. Buildings stand on the survey's outlines at the lidar's heights."""
import math

import numpy as np

from . import rides, skyline
from .civic import cornice, rect
from .kit import Model, ccw, circle
from .pieces import about, block, box_of, hipped, line, mast, pool, put, words


def boulder(m, x, y, z, long, wide, high, turn=0.0, seed=1, material="rock"):
    """A rounded stone."""
    rng = np.random.default_rng(seed)
    a = np.radians(np.arange(9) * 40 + turn)
    out = rng.uniform(0.88, 1.06, 9)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    rows = []
    for f, h in ((0.55, 0), (0.95, 0.24), (1.0, 0.5), (0.72, 0.82), (0.2, 1.0)):
        u, v = long / 2 * f * out * np.cos(a), wide / 2 * f * out * np.sin(a)
        rows.append(np.column_stack([x + u * c - v * s, y + u * s + v * c, np.full(9, z + high * h)]))
    m.loft(rows, material, smooth=True)
    m.poly(rows[-1], material)
    m.poly(rows[0][::-1], material)


def many(m, city, spots, wall="campuswall", roof="photo", trim="pale", band=None, entry=2, base=None):
    """Buildings by a point in each; a point may bring its own wall."""
    done = {tuple(np.round(c[0], 1)) + (len(c),) for c in m.clear}
    for x, y, *own in spots:
        ring = ccw(city.outline(x, y, 0.5))
        key = tuple(np.round(ring[0], 1)) + (len(ring),)
        if key not in done:
            done.add(key)
            block(m, city, x, y, own[0] if own else wall, roof, own[1] if len(own) > 1 else None, trim, entry, True, base, 1.0, band, ring)


def ucsd(city):
    m = Model("UC San Diego Warren College", near=2200)
    many(m, city, [(2520, 9440, "greytower"), (2595, 9440, "librarywall"), (2500, 9560, "silverglass"), (2640, 9390, "campuswall"), (2445, 9340, "rosegranite"), (2480, 9350, "greytower"), (2540, 9330, "greytower"), (2585, 9330, "campuswall"), (2620, 9250, "clearoffice")], band=(4.2, "pale"))
    # Jacobs Hall steps up from the mall in bays of concrete and blue glass.
    ring, g, z = block(m, city, 2445, 9440, "greytower", "photo", None, "pale", 3, True, None, 1.0, (4.2, "concrete"))
    # Fallen Star (Do Ho Suh, 2012): a pale blue cottage that seems to have crashed onto the roof's edge, seven floors up.
    m.clear.append(circle(7, 8, 2447, 9422))
    x, y = min(ring, key=lambda p: np.hypot(p[0] - 2447, p[1] - 9416))
    m.prism([(x - 7, y + 1), (x + 7, y + 1), (x + 7, y + 12), (x - 7, y + 12)], z, z + 0.5, "stone", "turf2")
    with m.at(x, y + 0.6, z + 0.7, -78, 5, 4):
        m.box(-3.6, 3.6, -2.5, 2.5, -0.3, 0.1, "pale")
        m.box(-3.5, 3.5, -2.4, 2.4, 0.1, 3.0, "cottage")
        m.gable(-3.5, 3.5, -2.4, 2.4, 3.0, 2.1, "shingle", "cottage", 0.4)
        m.box(-1.2, -0.5, 0.6, 1.3, 3.6, 6.3, "brick")
        with m.detail(1):
            for u in (-2.2, 2.0):
                for f in (-1, 1):
                    m.box(u - 0.5, u + 0.5, min(2.4 * f, 2.46 * f), max(2.4 * f, 2.46 * f), 1.0, 2.3, "pane")
            m.box(-0.45, 0.45, -2.48, -2.4, 0.1, 2.2, "redwood")
            m.box(-1.0, 1.0, -3.5, -2.4, 0, 0.2, "wood")
        m.solid(rect(-3.6, 3.6, -2.5, 2.5), 0, 4.5)
    # Bear (Tim Hawkinson, 2005): eight granite boulders, 180 tons of teddy bear.
    x, y = 2563, 9486
    g = city.ground(x, y)
    m.clear.append(circle(5, 8, x, y))
    for u, v, h, long, wide, high in ((0, 0, 0, 3.8, 3.4, 4.6), (0.2, 0, 4.3, 2.8, 2.6, 2.7), (0.1, 1.0, 6.5, 0.9, 0.7, 0.9), (0.1, -1.0, 6.5, 0.9, 0.7, 0.9), (1.7, 1.5, 0, 2.6, 1.4, 1.5), (1.7, -1.5, 0, 2.6, 1.4, 1.5), (0.9, 1.9, 2.3, 1.5, 1.2, 1.7), (0.9, -1.9, 2.3, 1.5, 1.2, 1.7)):
        boulder(m, x + u, y + v, g + h - 0.1, long, wide, high, 0, int(10 * long + v), "rock")
    m.solid(circle(2.2, 8, x, y), g, g + 7)
    about(m, city, "lantern", line((2400, 9395), (2600, 9395), 9))
    about(m, city, "folk3", ((2430, 9395), (2500, 9395), (2560, 9400), (2560, 9470)))
    # Geisel's own neighbours: the Snake Path, a slate-scaled snake up the slope to the library.
    t = np.linspace(0, 1, 40)
    path = np.column_stack([2290 + 95 * t, 9360 + 16 * np.sin(t * 9.5)])
    zs = [city.ground(*p) + 0.15 for p in path]
    way = np.gradient(path, axis=0)
    side = np.column_stack([-way[:, 1], way[:, 0]]) / np.linalg.norm(way, axis=1)[:, None] * 1.5
    m.faces([[(*(path[i] - side[i]), zs[i]), (*(path[i + 1] - side[i + 1]), zs[i + 1]), (*(path[i + 1] + side[i + 1]), zs[i + 1]), (*(path[i] + side[i]), zs[i])] for i in range(39)], "hull")
    yield m

    m = Model("UC San Diego Price Center", near=2200)
    many(m, city, [(2320, 9270), (2370, 9240, "clearoffice"), (2480, 9250, "greytower"), (2540, 9240, "librarywall"), (2440, 9180, "campuswall"), (2440, 9120, "campuswall"), (2500, 9165, "greytower"), (2280, 9140, "campuswall"), (2320, 9140, "campuswall"), (2520, 9180, "clearoffice"), (2545, 9160, "campuswall"), (2560, 9200, "campuswall"), (2540, 9120, "clearoffice"), (2580, 9085, "greytower"), (2195, 9205, "campuswall"), (2200, 9090, "campuswall"), (2400, 9040, "clearoffice"), (2510, 9050, "campuswall"), (2590, 9000, "blankwall")])
    about(m, city, "umbrellablue", [(2392 + 5 * i, 9212 - 5 * j) for i in range(5) for j in range(3)])
    about(m, city, "umbrella", [(2340 + 5 * i, 9200 + 1.5 * i) for i in range(6)])
    about(m, city, "folk3", ((2400, 9205), (2380, 9190), (2360, 9185), (2470, 9200), (2420, 9290)))
    # The Epstein amphitheatre (2022): stone terraces and a lens of a roof over the stage.
    x, y = 2642, 9160
    g = city.ground(2650, 9190)
    rides.bowl(m, x, y, g, 14, 40, 20, 150, 12, "stone", 0.5, step="stone")
    m.clear.append(circle(16, 12, 2640, 9150))
    t = np.linspace(0, 2 * math.pi, 28, endpoint=False)
    lens = lambda f, h: np.column_stack([2640 + 16 * f * np.cos(t), 9150 + 8.5 * f * np.sin(t), np.full(28, g + h)])
    m.loft([lens(1, 11), lens(0.75, 12.6), lens(0.4, 13.4), lens(0.02, 13.6)], "silver", smooth=True)
    m.loft([lens(0.02, 10.2)[::1], lens(1, 11)], "pale", smooth=True)
    for a in (0.5, 1.4, 2.6, 3.7, 4.7, 5.8):
        m.tube([(2640 + 13 * math.cos(a), 9150 + 6.8 * math.sin(a), g), (2640 + 14.5 * math.cos(a), 9150 + 7.7 * math.sin(a), g + 10.9)], 0.22, "white", 6)
    m.box(2629, 2651, 9144, 9156, g, g + 1.1, "teak")
    m.solid(circle(12, 10, 2640, 9150), g + 10, g + 13)
    yield m

    m = Model("UC San Diego Marshall and Revelle", near=2000)
    many(m, city, [(2040, 9370), (2070, 9330), (2060, 9210, "librarywall")])
    # What Hath God Wrought: a 60 m steel mast that blinks Morse code.
    x, y = 1943, 8781
    g = city.ground(x, y)
    m.tube([(x, y, g), (x, y, g + 60)], [0.6, 0.16], "steel", 8)
    m.lathe([(0.3, g + 60), (0.7, g + 60.6), (0.1, g + 61.4)], "lamp", 8, x, y)
    m.solid(circle(0.6, 6, x, y), g, g + 60)
    # Two Running Violet V Forms: a band of violet fence among the eucalyptus.
    for x0, y0, a in ((2122, 9120, 30), (2112, 9148, 60)):
        for f in (-1, 1):
            q = np.array([x0, y0]) + 30 * np.array([math.cos(math.radians(a + 14 * f)), math.sin(math.radians(a + 14 * f))])
            n = 8
            for k in range(n):
                p0, p1 = np.array([x0, y0]) + (q - (x0, y0)) * k / n, np.array([x0, y0]) + (q - (x0, y0)) * (k + 1) / n
                z0, z1 = city.ground(*p0) + 4, city.ground(*p1) + 4
                face = [(*p0, z0), (*p1, z1), (*p1, z1 + 1.6), (*p0, z0 + 1.6)]
                m.faces([face, face[::-1]], "purple")
                with m.detail(1):
                    m.tube([(*p0, z0 - 4), (*p0, z0 + 1.6)], 0.05, "steel", 4)
    yield m

    m = Model("UC San Diego RIMAC and Eleanor Roosevelt College", near=2000)
    many(m, city, [(2040, 9860, "greytower"), (1965, 9930, "campuswall"), (1880, 9890, "brickwall"), (1880, 9825, "brickwall"), (1920, 9850, "brickwall"), (1885, 9935), (1830, 9950, "campuswall"), (1745, 9950, "clearoffice"), (1755, 9890), (1755, 9815), (1770, 9895), (1770, 9820), (1820, 9890), (1825, 9820), (1840, 9770), (1900, 9770), (1925, 9760), (1910, 9720), (1980, 9790), (2030, 9760),
                   (2080, 9755), (2000, 9720), (1730, 9730, "blankwall"), (2070, 9690, "blankwall"), (1890, 9990, "librarywall"), (1920, 10030, "librarywall"), (1840, 10040, "librarywall"), (1760, 10105), (1770, 10170), (1720, 10165), (1745, 10230), (1725, 10105)], band=None, entry=1)
    words(m, "LIONTREE ARENA", (1984, 9845, city.ground(1975, 9845) + 9), 180, 2.2, "white")
    # The ball fields: backstop, dugouts and lights.
    for x, y in ((1985, 10190), (2108, 10190), (1985, 10040), (2108, 10040)):
        g = city.ground(x, y)
        m.tube([(x, y, g), (x, y, g + 24)], [0.4, 0.2], "steel", 6)
        m.box(x - 2.4, x + 2.4, y - 0.3, y + 0.3, g + 22, g + 24.4, "steel")
    yield m


def theatres(city):
    """The theatres of La Jolla Playhouse, the Stonehenge-like La Jolla Project, and Birch Aquarium on its bluff."""
    m = Model("UC San Diego Theatre District", near=2000)
    many(m, city, [(1920, 8380, "greytower"), (1930, 8410, "greytower"), (1895, 8270, "librarywall"), (1960, 8290, "blankwall"), (2000, 8370, "campuswall"), (1825, 8450, "clearoffice")])
    x, y = 1965, 8462
    for k in range(18):  # posts, lintels and tables of pink and grey granite on the lawn
        a, r = k * 2.399, 5 + 1.55 * k
        px, py = x + r * math.cos(a), y + 0.6 * r * math.sin(a)
        g = city.ground(px, py)
        with m.at(px, py, g, 47 * k):
            if k % 3 == 0:
                m.box(-0.45, 0.45, -0.35, 0.35, -0.3, 2.5, "sandpale")
            elif k % 3 == 1:
                for u in (-1.2, 1.2):
                    m.box(u - 0.35, u + 0.35, -0.35, 0.35, -0.3, 2.0, "stone")
                m.box(-1.8, 1.8, -0.4, 0.4, 2.0, 2.6, "sandpale")
            else:
                m.box(-1.5, 1.5, -0.8, 0.8, -0.3, 0.9, "stone")
    x, y = 1768, 8268  # Red Shoe
    g = city.ground(x, y)
    with m.at(x, y, g, 40):
        m.loft([np.column_stack([circle(r, 12, u, 0, ry=r * 0.42), np.full(12, h)]) for r, u, h in ((2.0, 0, 0), (2.1, 0, 0.7), (1.5, -0.4, 1.3), (0.8, -1.0, 1.8))], "legored", smooth=True)
        m.tube([(-1.6, 0, 0.4), (-1.9, 0, 0)], 0.25, "legored", 6)
    yield m

    m = Model("Birch Aquarium", near=2000)
    ring, g, z = block(m, city, 1010, 7705, "missionwall", "photo", 7.5, "pale", 2)
    m.clear += [city.outline(1020, 7655), city.outline(1000, 7640), city.outline(995, 7752), city.outline(1035, 7750)]
    with m.at(1012, 7695, z, 90):  # the great hall's roof of slate
        m.hip(-13.5, 13.5, -9, 9, 0.4, 5.2, "shingle", 0.6)
    with m.at(1040, 7682, z - 2.2, 90):
        m.hip(-6, 6, -6, 6, 0, 3.0, "shingle", 0.5)
        m.box(-6, 6, -6, 6, -6, 0, "missionwall")
    for x, y, high in ((1020, 7655, 4.5), (995, 7752, 4.5), (1035, 7750, 4.5)):
        block(m, city, x, y, "missionwall", "photo", high, entry=0)
    t = np.linspace(0, 2 * math.pi, 26, endpoint=False)  # the tide pool plaza over the ocean
    deck = np.column_stack([990 + 9 * np.cos(t), 7695 + 17 * np.sin(t)])
    zd = max(city.ground(*p) for p in deck)
    m.prism(deck, zd - 7, zd + 0.2, "stucco", "stone")
    m.rail([(*p, zd + 0.2) for p in np.vstack([deck, deck[:1]])], 1.1, "steel", 2.5, 3)
    for x, y, r in ((993, 7684, 3.2), (993, 7703, 3.6), (988, 7694, 3.0)):
        boulder(m, x, y, zd, r * 2, r * 1.7, 1.2, 20, int(y), "rock")
        m.flat(circle(r * 0.62, 12, x, y), zd + 1.22, "water")
    pool(m, [(985, 7643), (1003, 7643), (1003, 7657), (985, 7657)], city.ground(995, 7650), "pale", "pool")
    # The Legacy (Randy Puckett, 1996): two breaching gray whales and a diving fluke, in bronze, life size.
    x, y = 1062, 7738
    g = city.ground(x, y)
    pool(m, circle(7, 20, x, y), g, "stone", "water")
    for dx, dy, a, h in ((-2.2, 0.5, 30, 9.5), (2.0, -1.4, 200, 7.5)):
        with m.at(x + dx, y + dy, g, a):
            m.tube([(0, 0, -0.3), (0.2, 0, h * 0.35), (0.7, 0, h * 0.7), (1.7, 0, h)], [1.0, 1.25, 1.0, 0.15], "bronze", 9)
            for f in (-1, 1):
                q = [(0.4, 0.9 * f, h * 0.5), (0.0, 2.8 * f, h * 0.42), (-0.4, 2.7 * f, h * 0.36), (-0.1, 0.8 * f, h * 0.36)]
                m.faces([q, q[::-1]], "bronze")
    with m.at(x, y + 3.6, g, 0):
        m.tube([(0, 0, -0.2), (0, 0, 2.4)], [0.5, 0.2], "bronze", 7)
        for f in (-1, 1):
            q = [(0, 0, 2.3), (0, 2.4 * f, 3.4), (0, 2.0 * f, 2.6), (0, 0.3 * f, 2.0)]
            m.faces([q, q[::-1]], "bronze")
    about(m, city, "folk2", ((1056, 7712), (1052, 7690), (1050, 7670)))
    yield m


def torrey(city):
    """The Lodge at Torrey Pines, a Greene and Greene hotel by the 18th green, and the gliderport on the cliffs."""
    x, y = city.spot(32.9043, -117.2452)
    m = Model("The Lodge at Torrey Pines", near=2200)
    done = []
    for dx, dy in ((0, 0), (50, 20), (-40, 30), (30, -50), (-30, -45), (60, 70), (0, 70), (-60, -10), (70, -30)):
        ring = ccw(city.outline(x + dx, y + dy, 0.8))
        c, turn, long, wide = box_of(ring)
        if np.hypot(*(c - (x, y))) > 130 or long < 12 or any(np.allclose(c, d) for d in done):
            continue
        done.append(c)
        m.clear.append(ring)
        g = min(city.ground(*p) for p in ring)
        high = max(4.0, min(12.0, max((z1 for _, _, z1 in city.parts(x + dx, y + dy)), default=g + 8) - g - 2))
        m.prism(ring, g - 1, g + 1.4, "rock")
        m.prism(ring, g + 1.4, g + high, "tanresident" if high > 6 else "sandwall", foot=g)
        hipped(m, ring, g + high, 3.0, "shingle", 1.6, 5.5)
        cornice(m, ring, g + high - 0.6, 0.25, 0.4, "redwood")
        for a, b, ahead, out, length in skyline.edges(ring, 10):  # balconies of redwood
            with m.detail(1):
                for z in np.arange(4.2, high - 1, 3.1):
                    p, q = a + ahead * length * 0.2, a + ahead * length * 0.8
                    m.prism([p, q, q + out * 1.5, p + out * 1.5], g + z - 0.2, g + z, "redwood")
                    m.rail([(*(p + out * 1.4), g + z), (*(q + out * 1.4), g + z)], 1.0, "redwood", 1.5, 3)
        m.solid(ring, g - 1, g + high + 2)
    yield m

    m = Model("Torrey Pines Gliderport", near=3000)

    def wing(paint, second):
        def build(s):
            """A paraglider: an arched canopy of cells, its lines, and a pilot in a harness."""
            t = np.linspace(-1.05, 1.05, 13)
            arc = lambda x, lift: np.column_stack([np.full(13, x), 5.6 * np.sin(t), 6.2 * np.cos(t) + lift])
            chord = 0.4 + 0.6 * np.sqrt(np.clip(1 - (t / 1.15) ** 2, 0, 1))
            front, back = arc(0, 0), arc(0, -0.1)
            front[:, 0], back[:, 0] = 1.3 * chord, -1.3 * chord
            mid = arc(0, 0.32)
            for k in range(12):
                for a, b in ((back, mid), (mid, front)):
                    q = [a[k], b[k], b[k + 1], a[k + 1]]
                    s.faces([q, q[::-1]], paint if k % 4 else second)
            with s.detail(1):
                for k in range(0, 13, 2):
                    s.beam(front[k], (0.1, 0.2 * np.sign(t[k]), 0.6), 0.02, 0.02, "steel")
                    s.beam(back[k], (-0.1, 0.2 * np.sign(t[k]), 0.6), 0.02, 0.02, "steel")
            s.box(-0.5, 0.4, -0.25, 0.25, -0.6, 0.1, "navyblue")
            s.box(-0.15, 0.15, -0.2, 0.2, 0.1, 0.6, "dark")
        return build
    kinds = {"glider red": ("flag", "yellowsail"), "glider blue": ("bluesail", "sail"), "glider yellow": ("yellowsail", "bluesail"), "glider white": ("sail", "flag")}
    for name, (a, b) in kinds.items():
        m.part(name, wing(a, b))
    g = city.ground(930, 10400)
    for k, (x, y, up, a) in enumerate(((870, 10460, 24, 80), (840, 10380, 42, 260), (850, 10300, 30, 95), (815, 10520, 60, 270), (880, 10250, 52, 100), (835, 10180, 38, 85), (860, 10610, 46, 265), (800, 10440, 18, 280))):
        m.place(m.part(list(kinds)[k % 4], wing(*kinds[list(kinds)[k % 4]])), x, y, g + up, a, 1.0)
    for x, y, a in ((915, 10425, 60), (922, 10410, 70), (905, 10372, 100)):  # wings laid out on the grass
        z = city.ground(x, y) + 0.12
        arc = [(x + 5.4 * math.cos(math.radians(a + t)), y + 5.4 * math.sin(math.radians(a + t)), z) for t in range(-60, 61, 20)]
        m.tube(arc, 0.8, "sail", 5)
    ring, z0, _ = block(m, city, 962, 10361, "redwood", "shingle", 3.4, "white", 1, False)
    m.box(948, 962, 10366, 10372, z0, z0 + 0.3, "wood")
    about(m, city, "umbrellablue", [(953, 10384), (959, 10380), (947, 10376), (965, 10385), (971, 10383)])
    about(m, city, "folk2", ((940, 10395), (930, 10415), (955, 10378)))
    x, y = 925, 10440
    z = city.ground(x, y)
    m.tube([(x, y, z), (x, y, z + 5)], 0.05, "steel", 5)
    m.tube([(x, y, z + 4.8), (x + 2.6, y + 0.4, z + 4.4)], [0.35, 0.15], "orange", 7)
    for k in range(9):
        t = k / 8
        p = (1005 + 95 * t, 10318 + 62 * t ** 0.6)
        put(m, city, ("cars", "cars2", "cars3")[k % 3], *p, 25 + 30 * t)
    yield m


def sdsu(city):
    """San Diego State: the amphitheatre of 1936, Malcolm Love Library's glass dome, Aztec Student Union, and tile roofs round the quads."""
    m = Model("San Diego State University", near=2200)
    many(m, city, [(17690, -2010, "missionwall"), (17730, -2045, "missionwall"), (17605, -2030, "campuswall"), (17560, -2100, "campuswall"), (17680, -2105, "campuswall"), (17730, -2100, "missionwall"), (17860, -2130, "missionwall"), (17920, -2115, "missionwall"), (17930, -2155, "missionwall"), (17800, -2060, "greytower"), (17900, -2070, "campuswall"), (17855, -2030, "greytower"),
                   (17920, -2190, "campuswall"), (17850, -2235, "missionwall"), (17920, -2255, "campuswall"), (17945, -2300, "missionwall"), (18030, -2265, "campuswall"), (17970, -2350, "missionwall"), (17985, -2430, "missionwall"), (18060, -2395, "missionwall"), (17900, -2400, "campuswall"), (17680, -2350, "campuswall"), (17640, -2370, "missionwall")], base="stone")
    x, y = 17900, -2333  # the dome over the library's way in
    g = city.ground(x, y)
    m.clear.append(circle(17, 14, x, y))
    m.lathe([(15.5, g - 0.5), (15.5, g + 1.2), (14.8, g + 1.2)], "concrete", 32, x, y)
    m.dome(14.6, 8.6, g + 1.2, "copperglass", 32, x, y, 6)
    with m.detail(1):
        for k in range(16):
            a = math.radians(22.5 * k)
            m.tube([(x + 14.7 * math.cos(t) * math.cos(a), y + 14.7 * math.cos(t) * math.sin(a), g + 1.25 + 8.7 * math.sin(t)) for t in np.linspace(0, 1.5, 7)], 0.12, "white", 4)
    m.solid(circle(14, 12, x, y), g, g + 8)
    block(m, city, 17825, -2330, "librarywall", "photo", None, "pale", 2, True, None, 1.0, (4.4, "pale"))
    ring, g, z = block(m, city, 17960, -2490, "missionwall", "photo", 13, "cream", 3)
    with m.at(17995, -2452, g, 0):  # the union's bell tower
        m.box(-4, 4, -4, 4, 0, 21, "missionwall", "cream")
        box = rect(-3.6, 3.6, -3.6, 3.6)
        for a, b in zip(box, np.roll(box, -1, 0)):
            m.wall(a, b, 21, 26, "cream", [(0.8, 3.1, 0.6, 4.2, True), (4.1, 6.4, 0.6, 4.2, True)], None, 0.5)
        m.hip(-3.6, 3.6, -3.6, 3.6, 26, 2.6, "clay", 0.9)
        m.solid(box, 0, 28)
    yield m
    m = Model("Cal Coast Open Air Theatre", near=2200)
    x, y = 17826, -2368
    g = city.ground(17826, -2375)
    m.clear.append(city.outline(17825, -2415))
    rides.bowl(m, x, y, g, 16, 78, 218, 322, 34, "seatgrey", 0.34, aisles=6)
    m.box(17812, 17840, -2374, -2360, g, g + 1.4, "concrete", "teak")
    m.box(17811, 17841, -2362, -2356, g, g + 10, "stone", "hull")
    for u in (17813, 17839):
        m.box(u - 0.4, u + 0.4, -2374, -2373.2, g, g + 11, "steel")
    m.box(17810, 17842, -2376, -2356, g + 10, g + 11, "redmetal", "redmetal", "dark")
    m.solid(rect(17811, 17841, -2376, -2356), g + 9, g + 11)
    for k in range(3):  # the turf and track by the gym
        mast(m, 17620 + 60 * k, -2478, city.ground(17620 + 60 * k, -2478), 18)
    block(m, city, 17690, -2443, "campuswall", "photo", None)
    block(m, city, 17815, -2510, "campuswall", "photo", None)
    yield m


def usd(city):
    """The University of San Diego, all in the Spanish Renaissance of Alcala: long white walls, arcades, corner towers and tile roofs."""
    m = Model("University of San Diego", near=3000)
    many(m, city, [(6530, -2690, "missionwall"), (6760, -2660, "missionwall"), (6860, -2655, "missionwall"), (6940, -2665, "missionwall"), (6700, -2780, "missionwall"), (6735, -2800, "missionwall"), (6770, -2760, "missionwall"), (6810, -2770, "missionwall"), (6790, -2800, "missionwall"), (6910, -2760, "missionwall"), (7015, -2755, "missionwall"), (6560, -2800, "missionwall"), (6690, -2640, "missionwall")], trim="white", entry=2, base="stone")
    for x, y, high, r in ((6712, -2697, 17, 3.4), (6790, -2675, 17, 3.4), (6842, -2690, 15, 3.0), (6930, -2690, 15, 3.0), (6558, -2745, 14, 3.0), (7000, -2736, 17, 3.0)):
        g = city.ground(x, y)
        with m.at(x, y, g, 14):
            m.prism(rect(-r, r, -r, r), -1, high, "missionwall", foot=0)
            cornice(m, rect(-r, r, -r, r), high - 0.6, 0.5, 0.7, "white")
            m.lathe([(r * 0.86, high), (r * 0.86, high + 2.4)], "white", 12)
            m.dome(r * 0.9, r * 0.8, high + 2.4, "bluetile", 14)
            m.lathe([(0.3, high + 2.3 + r * 0.8), (0.4, high + 3 + r * 0.8), (0.03, high + 4.6 + r * 0.8)], "white", 6)
            m.solid(rect(-r, r, -r, r), 0, high + 5)
    for (x0, y0), (x1, y1) in (((6716, -2706), (6786, -2684)), ((6850, -2694), (6925, -2694))):  # arcades on the main street
        n = int(math.hypot(x1 - x0, y1 - y0) // 4)
        s = math.hypot(x1 - x0, y1 - y0) / n
        g = city.ground((x0 + x1) / 2, (y0 + y1) / 2)
        m.wall((x0, y0), (x1, y1), g - 1, g + 5.6, "white", [(s * k + 0.6, s * (k + 1) - 0.6, 1, 5.4, True) for k in range(n)], "pane", 0.5)
    x, y = 6602, -2762
    pool(m, circle(5, 18, x, y), city.ground(x, y), "stone")
    m.lathe([(0.5, city.ground(x, y)), (0.4, city.ground(x, y) + 2), (1.6, city.ground(x, y) + 2.3), (0.2, city.ground(x, y) + 3.4)], "stone", 12, x, y)
    pool(m, circle(4, 16, 6756, -2720), city.ground(6756, -2720), "stone")
    about(m, city, "lantern", line((6700, -2730), (6960, -2700), 12))
    about(m, city, "folk3", ((6756, -2712), (6640, -2740), (6890, -2704)))
    yield m


def san_diego(city):
    for build in (ucsd, theatres, torrey, sdsu, usd):
        yield from build(city)
