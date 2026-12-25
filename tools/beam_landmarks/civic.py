"""Public buildings along the bay and downtown: the County building, Santa Fe Depot, the Convention Center, the Rady Shell,
the Central Library, Petco Park, Seaport Village, the pier terminals and the statue by the Midway."""
import math

import numpy as np

from .kit import Model, ccw, circle, shrink


def cornice(m, ring, z, out=0.45, high=0.6, material="cream"):
    """A band that stands out from the wall."""
    with m.detail(1):
        ring = ccw(ring)
        big = shrink(ring, -out)
        rows = [np.column_stack([r, np.full(len(r), h)]) for r, h in ((ring, z), (big, z), (big, z + high), (ring, z + high))]
        for low, up in zip(rows, rows[1:]):
            m.loft([low, up], material)


def parapet(m, ring, z, high=1.0, wall="cream", thick=0.35):
    inner = shrink(ring, thick)
    m.loft([np.column_stack([ccw(ring), np.full(len(ring), h)]) for h in (z, z + high)], wall)
    m.loft([np.column_stack([inner[::-1], np.full(len(inner), z)]), np.column_stack([inner[::-1], np.full(len(inner), z + high)])], wall)
    m.faces([[(*a, z + high), (*b, z + high), (*c, z + high), (*d, z + high)] for a, b, c, d in zip(ccw(ring), np.roll(ccw(ring), -1, 0), np.roll(inner, -1, 0), inner)], wall)


def flag(m, x, y, z, high):
    """The Stars and Stripes flying from a mast, with its top at z."""
    wide, way = high * 1.9, np.array([0.98, -0.2])
    wave = lambda f: 0.05 * high * math.sin(5.5 * f)
    at = lambda f, v: (x + way[0] * wide * f + 0.2 * wave(f), y + way[1] * wide * f + wave(f), z - high * v)
    for k in range(13):
        for f0, f1 in zip(np.linspace(0, 1, 6), np.linspace(0, 1, 6)[1:]):
            if k < 7 and f1 <= 0.41:
                continue
            quad = [at(f0, (k + 1) / 13), at(f1, (k + 1) / 13), at(f1, k / 13), at(f0, k / 13)]
            m.faces([quad, quad[::-1]], "white" if k % 2 else "red")
    for f0, f1 in ((0, 0.2), (0.2, 0.4)):
        quad = [at(f0, 7 / 13), at(f1, 7 / 13), at(f1, 0), at(f0, 0)]
        m.faces([quad, quad[::-1]], "navyblue")


def rect(x0, x1, y0, y1):
    return np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float)


def dormer(m, x, y, z, wide, high, wall="cream"):
    m.box(x - wide / 2, x + wide / 2, y - wide / 2, y + wide / 2, z, z + high, wall)


def county(city):
    """The County Administration Center (1938): granite wings under tile roofs and a stepped 46 m tower, facing the bay."""
    g = city.ground(-945, 1446)
    m = Model("County Administration Center", clear=[rect(-968, -884, 1360, 1534)])
    for y0, y1, tail in ((1376.5, 1398, 1362.5), (1496, 1516, 1530)):  # the wings, with their return to the street
        ring = rect(-963, -888, y0, y1)
        m.prism(ring, g - 1, g + 17.2, "countywall", foot=g + 0.8)
        m.flat(shrink(ring, 0.3), g + 17.2, "gravel")
        parapet(m, ring, g + 17.2, 1.1)
        cornice(m, ring, g + 16.4)
        cornice(m, ring, g + 3.6, 0.25, 0.4)
        back = rect(-905, -888, min(tail, y0), max(tail, y1))
        m.prism(back, g - 1, g + 17.2, "countywall", foot=g + 0.8)
        m.flat(back, g + 17.25, "gravel")
        parapet(m, back, g + 17.2, 1.1)
        cornice(m, back, g + 16.4)
        with m.detail(1):  # tall pilasters and entrance on the bay front
            for y in np.linspace(y0 + 1.5, y1 - 1.5, 6):
                m.box(-963.5, -963, y - 0.5, y + 0.5, g, g + 16.4, "cream")
            for x, y, s in ((-920, (y0 + y1) / 2, 4), (-935, (y0 + y1) / 2 - 3, 3), (-900, (y0 + y1) / 2 + 2, 3.4)):
                m.box(x - s, x + s, y - s * 0.7, y + s * 0.7, g + 17.2, g + 20, "pale")
        m.solid(ring, g - 1, g + 18.3)
        m.solid(back, g - 1, g + 18.3)
    for y0, y1 in ((1398, 1437), (1455, 1496)):  # the centre wings, with their long tile roofs
        ring = rect(-957, -935, y0, y1)
        m.prism(ring, g - 1, g + 17.6, "countywall", foot=g + 0.8)
        cornice(m, ring, g + 16.8, 0.6, 0.8)
        with m.at(-946, (y0 + y1) / 2, 0, 90):
            half = (y1 - y0) / 2
            m.gable(-half, half, -11, 11, g + 17.6, 4.6, "clay", "cream", 0.9)
        with m.detail(1):
            for y in np.arange(y0 + 2, y1 - 1, 4.1):
                for x, f in ((-957, -1), (-935, 1)):
                    m.box(min(x, x + 0.5 * f), max(x, x + 0.5 * f), y - 0.4, y + 0.4, g, g + 16.8, "cream")
        m.solid(ring, g - 1, g + 21)
    # The tower: four stages, each smaller, with a colonnade under a tile cap.
    base = rect(-959.5, -934, 1436, 1456.5)
    m.prism(base, g - 1, g + 21, "countywall", "gravel", foot=g + 0.8)
    parapet(m, base, g + 21, 1.0)
    cornice(m, base, g + 20.2, 0.5, 0.8)
    for z0, z1, d in ((21, 33.5, 4.2), (33.5, 40.5, 5.6), (40.5, 44.6, 7.0)):
        ring = shrink(base, d)
        m.prism(ring, g + z0, g + z1, "countytower" if z1 < 40 else "cream", "gravel", foot=g + z0)
        cornice(m, ring, g + z1 - 0.7, 0.4, 0.7)
        m.solid(ring, g + z0, g + z1)
    top = shrink(base, 5.6)
    x0, y0 = top.min(0)
    x1, y1 = top.max(0)
    with m.detail(1):
        for x in np.linspace(x0, x1, 6):
            for y in (y0 - 0.35, y1 + 0.35):
                m.tube([(x, y, g + 34.2), (x, y, g + 39.8)], 0.32, "cream", 8)
        for y in np.linspace(y0, y1, 5):
            for x in (x0 - 0.35, x1 + 0.35):
                m.tube([(x, y, g + 34.2), (x, y, g + 39.8)], 0.32, "cream", 8)
    x0, y0 = shrink(base, 7.0).min(0)
    x1, y1 = shrink(base, 7.0).max(0)
    m.hip(x0, x1, y0, y1, g + 44.6, 2.6, "clay")
    m.tube([(-946.7, 1446.2, g + 46.5), (-946.7, 1446.2, g + 55)], 0.09, "white", 6)
    m.solid(base, g - 1, g + 22)
    # The west door: steps and three tall bays; and the fountain on the walk to the bay.
    with m.detail(1):
        for k in range(8):
            m.box(-959.5 - 0.45 * (8 - k), -959.4, 1440, 1452.5, g + 0.2 * k - 0.4, g + 0.2 * k + 0.2, "pale")
        m.wall((-959.7, 1453.5), (-959.7, 1439), g + 1.4, g + 15, "cream", [(1.4 + 4.3 * k, 4.6 + 4.3 * k, 0, 11.5, True) for k in range(3)], deep=0.8)
    with m.at(-1001.5, 1447, city.ground(-1001.5, 1447)):  # Guardian of Water
        m.lathe([(5.2, -0.5), (5.2, 0.6), (4.7, 0.6), (4.7, 0.3)], "stone", 28)
        m.flat(circle(4.75, 28), 0.4, "pool")
        m.lathe([(1.1, 0.3), (0.9, 2.6), (0.45, 2.9), (0.55, 4.4), (0.4, 5.4), (0.2, 6.1), (0.05, 6.6)], "stone", 10)
    yield m


def depot(city):
    """Santa Fe Depot (1915): the waiting hall, its two towers with tiled domes, arcades and the baggage building."""
    g = city.ground(-711, 880)
    m = Model("Santa Fe Depot", clear=[rect(-731, -690, 822, 906), rect(-731, -690, 906, 977)])
    hall = rect(-722.5, -699, 832, 905)
    side = lambda a, b, n, wide, low, high, arch=True: [(a + (b - a) * (k + 0.5) / n - wide / 2, a + (b - a) * (k + 0.5) / n + wide / 2, low, high, arch) for k in range(n)]
    for x, way in ((-722.5, 1), (-699, -1)):  # long walls with high arched windows
        p, q = ((x, 905), (x, 832)) if way > 0 else ((x, 832), (x, 905))
        m.wall(p, q, g, g + 11.5, "stucco", side(0, 73, 9, 3.6, 5.6, 10.4), deep=0.5)
    m.wall((-699, 905), (-722.5, 905), g, g + 11.5, "stucco", side(0, 23.5, 3, 3.4, 4.5, 9.6), deep=0.5)
    m.wall((-722.5, 832), (-699, 832), g, g + 11.5, "stucco")
    with m.at(-710.75, 868.5, 0, 90):
        m.gable(-36.5, 36.5, -11.75, 11.75, g + 11.5, 5.4, "clay", "stucco", 1.0)
    # The south front: one great arch between the towers.
    m.wall((-720.5, 827.5), (-701, 827.5), g, g + 14.2, "stucco", [(4.6, 14.9, 0, 11.2, True), (1.0, 3.2, 0, 4.4, True), (16.3, 18.5, 0, 4.4, True)], deep=1.2)
    m.wall((-701, 832), (-701, 827.5), g, g + 14.2, "stucco")
    m.wall((-720.5, 827.5), (-720.5, 832), g, g + 14.2, "stucco")
    curve = np.linspace(-1, 1, 15)
    gable = [(-720.5 + 9.75 * (1 + c), g + 14.2 + 3.4 * math.cos(c * math.pi / 2) ** 0.7 if abs(c) < 1 else g + 14.2) for c in curve]
    front = [(-720.5, 827.5, g + 14.0), (-701, 827.5, g + 14.0)] + [(x, 827.5, z) for x, z in gable[::-1]]
    m.poly(front, "stucco")
    m.poly([(x, y + 1.0, z) for x, y, z in front[::-1]], "stucco")
    m.box(-720.5, -701, 827.6, 832, g + 14.0, g + 14.3, "stucco", "gravel")
    with m.detail(1):
        write_sign(m, (-716.2, 827.3, g + 12.2), 10.8, 1.0, "blue")
    for cx in (-725.2, -697.4):
        with m.at(cx, 829.5, g):
            half = 4.4
            for a, b in (((-half, -half), (half, -half)), ((half, -half), (half, half)), ((half, half), (-half, half)), ((-half, half), (-half, -half))):
                m.wall(a, b, 0, 14.5, "stucco", [(3.0, 5.8, 0, 5.2, True), (3.5, 5.3, 8.4, 12.2, True)], deep=0.5)
                m.wall(a, b, 15.2, 21.4, "stucco", [(1.5, 3.9, 0.6, 5.2, True), (4.9, 7.3, 0.6, 5.2, True)], pane=None, deep=0.7)
            cornice(m, rect(-half, half, -half, half), 14.5, 0.5, 0.7, "cream")
            m.flat(rect(-half + 0.3, half - 0.3, -half + 0.3, half - 0.3), 15.25, "gravel")
            cornice(m, rect(-half, half, -half, half), 21.4, 0.5, 0.7, "cream")
            m.flat(rect(-half, half, -half, half), 22.0, "cream")
            for x in (-3.6, 3.6):
                for y in (-3.6, 3.6):
                    m.lathe([(0.55, 22), (0.55, 23.4), (0.75, 23.6), (0.1, 25)], "cream", 8, x, y)
            m.lathe([(3.5, 22), (3.5, 23.6)], "cream", 16)
            m.dome(3.7, 3.9, 23.6, "domeblue", 20)
            with m.detail(1):
                for k in range(8):  # yellow ribs over the blue tiles
                    a = math.radians(45 * k)
                    pts = [(3.78 * math.cos(t) * math.cos(a), 3.78 * math.cos(t) * math.sin(a), 23.6 + 3.98 * math.sin(t)) for t in np.linspace(0, 1.45, 7)]
                    m.tube(pts, 0.16, "yellow", 5)
            m.lathe([(0.9, 27.3), (0.9, 28.8), (1.1, 29), (0.1, 30.2)], "cream", 10)
            m.tube([(0, 0, 30), (0, 0, 32)], 0.07, "gold", 5)
            m.solid(rect(-half, half, -half, half), 0, 24)
            m.solid(circle(3.5, 8), 24, 30)
    # Arcades down both sides, under lean-to tile roofs.
    for x0, x1, way in ((-729, -722.5, -1), (-699, -692.4, 1)):
        outer = x0 if way < 0 else x1
        p, q = ((outer, 905), (outer, 836)) if way < 0 else ((outer, 836), (outer, 905))
        m.wall(p, q, g, g + 5.2, "stucco", side(0, 69, 14, 3.5, 0, 4.1), pane=None, deep=0.6)
        inner = x1 if way < 0 else x0
        slope = [(outer + 0.7 * way, 836, g + 5.0), (outer + 0.7 * way, 905, g + 5.0), (inner, 905, g + 7.6), (inner, 836, g + 7.6)]
        m.faces([slope[::1 if way > 0 else -1]], "clay")
        m.faces([slope[::-1 if way > 0 else 1]], "wood")
    # The baggage building to the north, now the Museum of Contemporary Art.
    ring = rect(-728, -691.5, 906, 956)
    m.wall((-728, 956), (-728, 906), g, g + 9.4, "stucco", side(0, 50, 9, 3.4, 0.4, 6.4), deep=0.4)
    m.wall((-691.5, 906), (-691.5, 956), g, g + 9.4, "stucco", side(0, 50, 9, 3.4, 0.4, 6.4), deep=0.4)
    m.wall((-728, 906), (-691.5, 906), g, g + 9.4, "stucco")
    m.wall((-691.5, 956), (-728, 956), g, g + 9.4, "stucco")
    with m.at(-709.75, 931, 0, 90):
        m.gable(-25, 25, -18.25, 18.25, g + 9.4, 6.4, "clay", "stucco", 0.8)
    m.prism(rect(-717, -690.5, 956, 976), g, g + 12.5, "metalwall", "gravel", foot=g)
    m.solid(hall, g, g + 15)
    m.solid(ring, g, g + 14)
    m.solid(rect(-729, -692.4, 836, 905), g, g + 6)
    m.solid(rect(-717, -690.5, 956, 976), g, g + 12.5)
    yield m


def write_sign(m, at, long, high, material):
    """A row of raised letters too small to read from the air."""
    x, y, z = at
    for k, wide in enumerate((0.7, 0.6, 0.65, 0.5, 0.7, 0.3, 0.7, 0.6, 0.65, 0.6, 0.55, 0.7, 0.6)):
        u = x + long * k / 13
        m.box(u, u + wide * long / 13, y - 0.08, y, z, z + high, material)


def convention(city):
    """The Convention Center: the Sails Pavilion under its fabric peaks, barrel-vaulted glass galleries between concrete
    fins along both sides, and the great stair to the bay."""
    g = 4.0
    turn = -36.3  # the long axis runs south-east, along Harbor Drive
    outline = city.outline(0, -280, 1.0)
    models = []
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    local = lambda p: ((np.asarray(p) - (20, -262)) @ np.array([[c, -s], [s, c]]))
    flat = local(outline)
    x0, x1 = flat[:, 0].min(), flat[:, 0].max()
    y0, y1 = -98.0, 82.0
    for k, (a, b) in enumerate(((x0 + 14, -58), (-58, 52), (52, 212), (212, x1 - 10))):
        corners = lambda *box: np.array([(20 + c * x - s * y, -262 + s * x + c * y) for x, y in rect(*box)])
        m = Model(f"San Diego Convention Center {k + 1}", clear=[outline] if k == 0 else [], near=2500)
        with m.at(20, -262, g, turn):
            sails = k == 1
            m.prism(rect(a, b, y0 + 26, y1 - 20), 0, 15.5 if sails else 23, "hallwall", None if sails else "gravel", foot=0)
            if sails:
                m.flat(rect(a, b, y0 + 26, y1 - 20), 15.5, "pale")
            # Glass galleries: quarter vaults between fins, on the city side and the bay side.
            for edge, way in ((y1 - 20, 1), (y0 + 26, -1)):
                t = np.linspace(0, np.pi / 2, 7)
                arc = [(edge + way * 19 * math.cos(u), 5.5 + 16 * math.sin(u)) for u in t]
                quads = [[(a, p[0], p[1]), (b, p[0], p[1]), (b, q[0], q[1]), (a, q[0], q[1])][::-way] for p, q in zip(arc, arc[1:])]
                m.faces(quads, "greenglass")
                m.faces([[(a, edge + 19 * way, 0), (b, edge + 19 * way, 0), (b, edge + 19 * way, 5.5), (a, edge + 19 * way, 5.5)][::-way]], "shopglass")
                for x in np.arange(a + 4.5, b, 9.15):  # raking concrete fins
                    shape = [(edge + way * 24, 0), (edge + way * 24, 3), (edge + way * 20.5, 9.5), (edge + way * 13, 18.6), (edge + way * 3, 23.6), (edge - way * 1, 23.6), (edge - way * 1, 21.8), (edge + way * 11.5, 16.4), (edge + way * 18.6, 6.5), (edge + way * 18.6, 0)]
                    for off, f in ((-0.55, 1), (0.55, -1)):
                        m.poly([(x + off, y, z) for y, z in shape][::f * -way], "pale")
                    ring = np.array(shape)
                    after = np.roll(ring, -1, 0)
                    m.faces([[(x - 0.55, *p), (x + 0.55, *p), (x + 0.55, *q), (x - 0.55, *q)][::-way] for p, q in zip(ring, after)], "pale")
            for y in (y0 + 26, y1 - 20):
                m.solid(rect(a, b, min(y, y + (19 if y > 0 else -19)), max(y, y + (19 if y > 0 else -19))), -1, 18)
            m.solid(rect(a, b, y0 + 26, y1 - 20), -1, 23)
            if sails:
                pavilion(m, a, b, y0 + 28, y1 - 22)
            else:
                with m.detail(1):
                    rng = np.random.default_rng(k)
                    for x in np.arange(a + 12, b - 8, 21):
                        for y in (-40, 0, 40):
                            w, d = rng.uniform(3, 7, 2)
                            m.box(x - w, x + w, y - d / 2, y + d / 2, 23, 23 + rng.uniform(1.6, 3.4), "pale")
        models.append(m)
    yield from models


def pavilion(m, a, b, y0, y1):
    """White fabric slung from flying masts: valleys at the frames, a row of peaks between them."""
    nx, ny = 40, 24
    xs, ys = np.linspace(a, b, nx + 1), np.linspace(y0 - 4, y1 + 4, ny + 1)

    def height(x, y):
        u, v = (x - a) / (b - a) * 5, (y - y0) / (y1 - y0)
        ridge = 1 - abs(2 * (u - math.floor(u)) - 1)
        peaks = sum(math.exp(-(((u - k - 0.5) * 2.6) ** 2 + ((v - p) * 7.5) ** 2)) for k in range(5) for p in (0.3, 0.7))
        return 21 + 5.2 * ridge * (0.65 + 0.35 * math.sin(math.pi * min(1, max(0, v)))) + 6.0 * peaks
    z = [[height(x, y) for y in ys] for x in xs]
    m.faces([[(xs[i], ys[j], z[i][j]), (xs[i + 1], ys[j], z[i + 1][j]), (xs[i + 1], ys[j + 1], z[i + 1][j + 1]), (xs[i], ys[j + 1], z[i][j + 1])] for i in range(nx) for j in range(ny)], "sail", smooth=True)
    for k in range(6):  # concrete triangles that anchor each frame
        x = a + (b - a) * k / 5
        for y, way in ((y0 - 6, 1), (y1 + 6, -1)):
            m.beam((x, y, 14), (x, y + 13 * way, 24), 1.0, 1.4, "pale")
            m.beam((x, y - 2 * way, 14), (x, y + 1 * way, 25.5), 1.0, 1.4, "pale")
        with m.detail(1):
            m.tube([(x, y0 - 6, 25), (x, (y0 + y1) / 2, 20.6), (x, y1 + 6, 25)], 0.12, "steel", 5)
    m.solid(rect(a, b, y0, y1), 20, 28)


def shell(city):
    """The Rady Shell at Jacobs Park: white shells, one inside the other, round the stage at the water's edge."""
    g = city.ground(-352, -465)
    m = Model("Rady Shell", clear=[rect(-394, -336, -487, -430)], near=3000)
    turn = -38.0  # the mouth faces south-east, over the lawn
    with m.at(-352, -468, g, turn):
        m.prism(np.concatenate([circle(21, 20, 0, 0, -78, 78), [(-20, 20), (-20, -20)]]), -0.6, 1.3, "pale", "teak")
        rings = 9
        for k in range(rings):  # arches from the mouth back to the wall, each a band of fabric with a lip
            x0, x1 = 14 - 3.4 * k, 14 - 3.4 * (k + 1) + 0.35
            r0, r1 = 24.5 - 0.62 * k ** 1.28, 24.5 - 0.62 * (k + 1) ** 1.28 - 0.5
            lean0, lean1 = 6.5 - 1.3 * k, 6.5 - 1.3 * (k + 1)
            t = np.linspace(0, np.pi, 25)
            hoop = lambda x, r, lean: np.column_stack([x + lean * np.sin(t), r * np.cos(t), 0.9 + 0.74 * r * np.sin(t)])
            front, back = hoop(x0, r0, lean0), hoop(x1, r1, lean1)
            m.faces(np.stack([front[:-1], front[1:], back[1:], back[:-1]], 1)[:, ::-1], "sail", smooth=True)
            inner = hoop(x0, r0 - 0.35, lean0)
            m.faces(np.stack([front[:-1], inner[:-1], inner[1:], front[1:]], 1)[:, ::-1], "white")
            deep = hoop(x1, r1 - 0.35, lean1)
            m.faces(np.stack([inner[:-1], deep[:-1], deep[1:], inner[1:]], 1)[:, ::-1], "sail", smooth=True)
            with m.detail(1):
                m.tube(inner - [0.2, 0, 0.1], 0.13, "lamp", 5)
        wall = hoop(x1, r1, lean1)
        m.poly(wall[::-1], "sail")
        m.poly(wall, "white")
        with m.detail(1):  # the lighting truss, and risers
            for x in (2, 8):
                m.tube([(x, -16, 13.4), (x, 0, 15.6), (x, 16, 13.4)], 0.22, "steel", 6)
            for k in range(4):
                m.prism(circle(15 - 2.4 * k, 18, -6, 0, 100, 260), 1.3 + 0.35 * k, 1.65 + 0.35 * k, "teak", "teak")
        for f in (-1, 1):  # the two shells behind, over the dressing rooms
            for k in range(4):
                a0, a1 = math.radians(118 + 22 * k), math.radians(118 + 22 * (k + 1) - 1)
                for r0, r1, z0, z1 in ((24.5, 33, 7.2, 6.6), (33, 38.5, 6.6, 2.4)):
                    q = [(r * math.cos(a) + 2, f * r * math.sin(a), z) for r, a, z in ((r0, a0, z0), (r0, a1, z0), (r1, a1, z1 - 0.4 * k), (r1, a0, z1 - 0.4 * k))]
                    m.faces([q[::f]], "sail")
            back = np.array([(r * math.cos(a) + 2, f * r * math.sin(a)) for r, a in [(25.5, math.radians(v)) for v in range(118, 206, 11)] + [(36, math.radians(v)) for v in range(205, 117, -11)]])
            m.prism(back, 0, 3.6, "metalwall", foot=0)
            m.solid(back, 0, 7)
        m.solid(np.array([(16, -23), (18, 0), (16, 23), (-14, 17), (-18, 0), (-14, -17)]), 0, 17)

    def mast(s):  # light and sound towers along the lawn
        for x in (-0.6, 0.6):
            s.beam((x, 0, 0), (x * 0.4, 0, 15), 0.25, 0.25, "white")
        s.box(-1.2, 1.2, -0.5, 0.5, 13.2, 15.6, "white")
        with s.detail(1):
            s.box(-1.0, 1.0, -0.62, -0.5, 13.5, 15.3, "lamp")
    for x, y, t in ((-318, -462, 60), (-354, -506, 20), (-292, -492, 60), (-325, -533, 20)):
        m.place(m.part("mast", mast), x, y, city.ground(x, y), t)
    yield m


def library(city):
    """The Central Library (2013): concrete terraces round a reading room under an open steel dome 42 m across."""
    g = city.ground(745, 0)
    m = Model("Central Library", clear=[city.outline(740, 0, 0.5), rect(700, 776, -50, 45)])
    blocks = [((722, 770, 13, 43), 34.5), ((712, 776, -4, 34), 30), ((708, 722, -27, 12), 26), ((709, 729, -48, -32), 22), ((722, 766, -30, 14), 27), ((765, 773, -6, 5), 41)]
    for box, high in blocks:
        ring = rect(*box)
        m.prism(ring, g - 1, g + high, "librarywall", "gravel", foot=g)
        parapet(m, ring, g + high, 1.1, "pale")
        with m.detail(1):
            for z in np.arange(4.4, high - 1, 4.4):
                m.prism(shrink(ring, -0.35), g + z - 0.25, g + z + 0.1, "pale", "pale", "pale")
        m.solid(ring, g - 1, g + high + 1)
    # The arch to the garden court on the south side.
    m.wall((722, -30.4), (758, -30.4), g, g + 24, "pale", [(7, 29, 0, 20.5, True)], deep=1.6)
    # Glazed reading room, and over it eight steel sails that make the dome.
    cx, cy, r = 743.5, -10.5, 21.5
    z = g + 27
    m.prism(circle(15.5, 24, cx, cy), z, z + 11, "clearglass", "steel", foot=z)
    for k in range(8):
        a0 = math.radians(45 * k + 4)
        a1 = math.radians(45 * k + 41)
        steps = np.linspace(0, 1, 9)
        edge = lambda a, inward: [np.array([cx + (r * math.cos(u * 1.36) + inward) * math.cos(a), cy + (r * math.cos(u * 1.36) + inward) * math.sin(a), z - 3 + 24.5 * math.sin(u * 1.36)]) for u in steps]
        left, right = edge(a0, 0), edge(a1, 0)
        rows = 5
        panel = [[l + (q - l) * t for t in np.linspace(0, 1, rows + 1)] for l, q in zip(left, right)]
        m.faces([[panel[i][j], panel[i][j + 1], panel[i + 1][j + 1], panel[i + 1][j]] for i in range(8) for j in range(rows)], "mesh")
        for line in (left, right):
            m.tube(line, 0.28, "steel", 6)
        with m.detail(1):
            for i in range(0, 9):
                m.tube([panel[i][0], panel[i][-1]], 0.09, "steel", 4)
            for j in range(1, rows):
                m.tube([p[j] for p in panel], 0.09, "steel", 4)
            for i in range(0, 8, 2):
                m.tube([panel[i][0], panel[i + 1][2], panel[i][5]], 0.08, "steel", 4)
        a = (a0 + a1) / 2
        m.beam((cx + 15.6 * math.cos(a), cy + 15.6 * math.sin(a), z), (cx + 20.6 * math.cos(a), cy + 20.6 * math.sin(a), z + 4), 0.4, 0.4, "steel")
    m.lathe([(4.2, z + 20.6), (4.0, z + 21.2), (3.4, z + 21.4)], "steel", 24, cx, cy)
    m.solid(circle(20, 12, cx, cy), z, z + 14)
    m.solid(circle(12, 10, cx, cy), z + 14, z + 21)
    yield m


def petco(city):
    """Petco Park (2004): three decks of blue seats round the field, white steel canopies, sandstone towers, the light
    standards, the scoreboard and the old Western Metal Supply building in the left-field corner."""
    g = 5.0
    m = Model("Petco Park", clear=[city.outline(470, -200, 0.8), rect(362, 392, -137, -103)], near=3000)
    home = np.array([460.5, -205.0])  # home plate; centre field lies due north
    field = np.array([(395, -135), (430, -92), (498, -92), (527, -130), (528, -145), (487, -205), (474, -216), (447, -216), (433, -205), (398, -160)], float)
    m.flat(field, g + 0.05, "infield")
    m.flat(shrink(field, 4.5), g + 0.12, "turf")
    with m.detail(1):
        for k in range(-7, 8):  # mowing stripes
            x = 462 + 8 * k
            strip = [(x, -200 + abs(k) * 9), (x + 4, -200 + abs(k) * 9), (x + 4, -100), (x, -100)]
            if abs(k) < 7:
                m.flat(strip, g + 0.15, "turf2")
    c, s = home
    arc = [(c + 29 * math.cos(t) * 1.02, s + 18 + 29 * math.sin(t)) for t in np.linspace(math.radians(-10), math.radians(190), 20)]
    m.flat([(c, s - 3), *arc], g + 0.18, "infield")
    m.flat([(c, s + 3), (c + 19, s + 22), (c, s + 41), (c - 19, s + 22)], g + 0.21, "turf")
    m.flat(circle(2.7, 14, c, s + 18.4), g + 0.4, "infield")
    with m.detail(1):
        for x, y in ((0, 0), (19.4, 19.4), (0, 38.8), (-19.4, 19.4)):
            m.flat(rect(c + x - 0.3, c + x + 0.3, s + y - 0.3, s + y + 0.3), g + 0.32, "white")
        for f in (-1, 1):
            m.faces([[(c, s, g + 0.24), (c + 0.15, s, g + 0.24), (c + 60 * f + 0.15, s + 61, g + 0.24), (c + 60 * f, s + 61, g + 0.24)]], "white")
    # The seating bowl: three decks along a horseshoe from left field, round home, to right field.
    path = np.array([(388, -104), (386, -140), (391, -166), (409, -192), (430, -219), (447, -233), (462, -236.5), (478, -233), (497, -219), (519, -190), (541, -158), (543, -128)], float)
    ahead = np.gradient(path, axis=0)
    ahead /= np.linalg.norm(ahead, axis=1)[:, None]
    out = np.column_stack([ahead[:, 1], -ahead[:, 0]])  # away from the field
    for near, far, z0, z1 in ((-6, 15, 1.2, 9.0), (11, 25, 12.5, 20.5), (19, 37, 23.5, 36.0)):
        a, b = path + out * near, path + out * far
        steps = 9 if z1 > 30 else 7
        for k in range(steps):
            f0, f1 = k / steps, (k + 1) / steps
            p, q = a + (b - a) * f0, a + (b - a) * f1
            h0, h1 = g + z0 + (z1 - z0) * f0, g + z0 + (z1 - z0) * f1
            tread = [[(*p[i], h0), (*q[i], h0 + 0.02), (*q[i + 1], h0 + 0.02), (*p[i + 1], h0)] for i in range(len(path) - 1)]
            riser = [[(*q[i], h0), (*q[i], h1), (*q[i + 1], h1), (*q[i + 1], h0)] for i in range(len(path) - 1)]
            m.faces([t[::-1] for t in tread], "seats")
            m.faces([r[::-1] for r in riser], "pale")
        m.faces([[(*a[i], g + z0 - 1.3), (*a[i + 1], g + z0 - 1.3), (*a[i + 1], g + z0 + 0.3), (*a[i], g + z0 + 0.3)][::-1] for i in range(len(path) - 1)], "white")
        m.faces([[(*a[i], g + z0 - 1.3), (*b[i], g + z1 - 3.0), (*b[i + 1], g + z1 - 3.0), (*a[i + 1], g + z0 - 1.3)] for i in range(len(path) - 1)], "dark")
        with m.detail(1):
            m.rail([(*p, g + z0 + 0.3) for p in a], 0.9, "white", 4, 1)
    back = path + out * 38
    for i in range(len(path) - 1):  # the outer frame: columns, beams and concourses
        for z in (0, 12, 23):
            m.faces([[(*(path[i] + out[i] * 30), g + z), (*(path[i + 1] + out[i + 1] * 30), g + z), (*(path[i + 1] + out[i + 1] * 30), g + z + 3.4), (*(path[i] + out[i] * 30), g + z + 3.4)]], "stucco2")
        for t in (0, 0.5):
            p = back[i] + (back[i + 1] - back[i]) * t
            m.beam((*p, g), (*(p + out[i] * -1), g + 39), 0.7, 0.7, "white")
        a, b = path + out * 24, path + out * 39.5
        m.faces([[(*a[i], g + 41.2), (*a[i + 1], g + 41.2), (*b[i + 1], g + 39.4), (*b[i], g + 39.4)][::-1]], "white")
        m.faces([[(*a[i], g + 41.0), (*a[i + 1], g + 41.0), (*b[i + 1], g + 39.2), (*b[i], g + 39.2)]], "pale")
        ring = np.array([path[i] + out[i] * 14, path[i] + out[i] * 38, path[i + 1] + out[i + 1] * 38, path[i + 1] + out[i + 1] * 14])
        m.solid(ring, g, g + 37)
        m.solid(np.array([path[i] - out[i] * 6, path[i] + out[i] * 14, path[i + 1] + out[i + 1] * 14, path[i + 1] - out[i + 1] * 6]), g, g + 9)
    # Sandstone garden towers behind home and at the corners.
    for x, y, w, high, turn in ((397, -247, 9, 41, 40), (552, -222, 9, 41, -52), (377, -205, 7, 38, 0), (559, -168, 7, 38, 0), (436, -272, 8, 30, 25), (520, -262, 8, 28, -30)):
        with m.at(x, y, g, turn):
            m.prism(rect(-w, w, -w * 0.62, w * 0.62), 0, high, "sandwall", "gravel", foot=0)
            cornice(m, rect(-w, w, -w * 0.62, w * 0.62), high - 1.2, 0.6, 1.2, "sand")
            m.solid(rect(-w, w, -w * 0.62, w * 0.62), 0, high)
    # Western Metal Supply (1909), whose corner is the left-field foul pole.
    ring = rect(363, 391, -136, -104)
    m.prism(ring, g, g + 20.5, "brickwall", "gravel", foot=g)
    parapet(m, ring, g + 20.5, 1.2, "brick")
    cornice(m, ring, g + 19.6, 0.4, 0.6, "sand")
    m.box(369, 385, -128, -112, g + 20.5, g + 23.2, "brick", "gravel")
    with m.detail(1):
        m.box(391, 391.12, -133, -107, g + 14.4, g + 16.4, "white")
        for z in (5, 9.5, 14):
            m.box(391, 394, -135, -105, g + z, g + z + 0.25, "steel")
            m.rail([(394, -135, g + z + 0.25), (394, -105, g + z + 0.25)], 1.0, "steel", 3, 2)
        m.tube([(391.6, -136.5, g + 5), (391.6, -136.5, g + 27)], 0.12, "yellow", 6)
    m.solid(ring, g, g + 22)
    # The big board in left centre, and the bleachers.
    m.box(394, 430, -78, -74, g + 12, g + 31, "dark")
    m.faces([[(429, -78.1, g + 13), (395, -78.1, g + 13), (395, -78.1, g + 30), (429, -78.1, g + 30)][::-1]], "screen")
    for x in (398, 412, 426):
        m.box(x - 0.6, x + 0.6, -77, -75, g, g + 12, "white")
    m.solid(rect(394, 430, -78, -74), g + 12, g + 31)
    for a, b in (((398, -98), (424, -78)), ((505, -88), (548, -122))):
        a, b = np.array(a, float), np.array(b, float)
        u = (b - a) / np.linalg.norm(b - a)
        v = np.array([-u[1], u[0]])
        for k in range(9):
            z = g + 3 + 0.9 * k
            p, q = a + v * (2.0 * k), b + v * (2.0 * k)
            m.faces([[(*p, z), (*q, z), (*(q + v * 2.0), z), (*(p + v * 2.0), z)]], "seats")
            m.faces([[(*p, z - 0.9), (*q, z - 0.9), (*q, z), (*p, z)]], "pale")

    def lights(s):
        for x in (-2.2, 2.2):
            s.beam((x, 0, 0), (x * 0.8, 0, 20), 0.5, 0.5, "white")
        with s.detail(1):
            for k in range(6):
                s.beam((-2.2, 0, 3 * k), (2.2, 0, 3 * k + 3), 0.16, 0.16, "white")
        s.box(-7, 7, -0.6, 0.6, 16, 22.5, "white")
        s.faces([[(-6.6, -0.65, 16.4), (6.6, -0.65, 16.4), (6.6, -0.65, 22.1), (-6.6, -0.65, 22.1)]], "lamp")
    for x, y, z, t in ((379, -170, 39, 118), (420, -236, 40, 155), (502, -237, 40, 205), (556, -170, 39, 242), (408, -70, 22, 40), (520, -72, 22, -40)):
        m.place(m.part("lights", lights), x, y, g + z, t - 180)
        if z < 30:  # the two behind the outfield stand on masts of their own
            m.box(x - 0.5, x + 0.5, y - 0.5, y + 0.5, g, g + z + 0.5, "white")
    yield m


def piers(city):
    """The Broadway Pier pavilion, the B Street cruise terminal and the kiosks of the promenade."""
    m = Model("Broadway Pier pavilion", clear=[rect(-1342, -1199, 740, 767)])
    g = city.ground(-1270, 753)
    ring = rect(-1341, -1200, 741.5, 765)
    m.prism(ring, g, g + 11, "metalwall", foot=g)
    m.prism(rect(-1341, -1296, 741.5, 765), g + 11, g + 16.5, "silverwall", "white", foot=g + 11)
    m.flat(rect(-1296, -1200, 741.5, 765), g + 11, "white")
    for k in range(9):  # sawtooth skylights
        x = -1291 + 9.6 * k
        m.faces([[(x, 743, g + 11), (x, 763.5, g + 11), (x + 0.4, 763.5, g + 14.2), (x + 0.4, 743, g + 14.2)][::-1]], "railglass")
        m.faces([[(x + 0.4, 743, g + 14.2), (x + 0.4, 763.5, g + 14.2), (x + 7.4, 763.5, g + 11.2), (x + 7.4, 743, g + 11.2)][::-1]], "solar")
    m.box(-1346, -1194, 738.5, 768, g + 6.2, g + 6.8, "white")
    m.solid(ring, g, g + 14)
    yield m
    m = Model("B Street cruise terminal", clear=[rect(-1354, -1083, 944, 998), rect(-1330, -1240, 900, 928)])
    ring, g = rect(-1352, -1084, 947, 993), city.ground(-1218, 970)
    m.prism(ring, g, g + 11.5, "shedwall", foot=g)
    with m.at(-1218, 970, 0):
        m.gable(-134, 134, -23, 23, g + 11.5, 4.2, "white", "pale", 0.8)
    with m.detail(1):
        for x in np.arange(-1344, -1088, 14.6):
            m.box(x, x + 9, 946.6, 947.1, g + 0.2, g + 6.2, "blue")
            m.box(x, x + 9, 992.9, 993.4, g + 0.2, g + 6.2, "blue")
    for box, h in (((-1327, -1310, 902, 925), 7), ((-1293, -1244, 903, 920.5), 8)):
        m.prism(rect(*box), g, g + h, "metalwall", "white", foot=g)
        m.solid(rect(*box), g, g + h)
    m.solid(ring, g, g + 14)
    # The gangway to the ship.
    m.box(-1262, -1234, 996, 1006, g + 6, g + 9.5, "railglass", "white")
    for x in (-1259, -1237):
        m.box(x - 0.5, x + 0.5, 998, 1003, g, g + 6, "steel")
    yield m


def statue(city):
    """Embracing Peace, the 7.6 m sailor and nurse on Tuna Harbor's lawn, and the Bob Hope tribute beside it."""
    x, y = -1183, 452
    g = city.ground(x, y)
    m = Model("Embracing Peace", near=900)
    with m.at(x, y, g, 200):
        m.prism(circle(3.2, 20), -0.4, 0.5, "pale", "pale")
        m.tube([(0.25, 0.35, 0.5), (0.3, 0.4, 2.2), (0.15, 0.3, 3.8)], [0.34, 0.42, 0.5], "navyblue", 10)      # his legs
        m.tube([(-0.45, 0.4, 0.5), (-0.2, 0.4, 2.2), (0.1, 0.3, 3.8)], [0.34, 0.42, 0.5], "navyblue", 10)
        m.tube([(0.1, 0.3, 3.7), (0.05, 0.2, 5.0), (-0.15, 0.1, 6.0)], [0.62, 0.78, 0.6], "navyblue", 12)
        m.dome(0.45, 0.55, 6.4, "skin", 12, -0.35, 0.05, 4)
        m.lathe([(0.3, 6.1), (0.45, 6.4)], "skin", 12, -0.35, 0.05)
        m.lathe([(0.5, 6.85), (0.6, 7.05), (0.45, 7.3), (0.1, 7.35)], "white", 12, -0.35, 0.1)
        m.tube([(-0.7, -0.5, 0.5), (-0.6, -0.4, 1.9)], [0.2, 0.28], "white", 8)                                 # hers
        m.tube([(-0.2, -0.75, 0.6), (-0.45, -0.45, 1.9)], [0.2, 0.28], "white", 8)
        m.tube([(-0.55, -0.4, 1.8), (-0.6, -0.35, 3.4), (-0.75, -0.3, 4.6), (-0.8, -0.15, 5.6)], [0.85, 0.62, 0.55, 0.45], "white", 12)
        m.dome(0.42, 0.45, 6.05, "skin", 12, -0.8, -0.05, 4)
        m.lathe([(0.35, 5.7), (0.42, 6.05)], "skin", 12, -0.8, -0.05)
        m.tube([(-0.1, 0.75, 5.7), (-0.9, 0.55, 5.2), (-1.35, -0.1, 5.1)], [0.3, 0.26, 0.2], "navyblue", 8)
        m.tube([(-0.5, -0.45, 5.6), (-0.7, -1.1, 4.9), (-0.3, -1.2, 4.0)], [0.2, 0.17, 0.13], "skin", 8)
        m.solid(circle(1.6, 8), 0, 7.6)
    yield m


def seaport(city):
    """Seaport Village: shingle and tile roofed shops round the plaza, the carousel, the Mukilteo-style lighthouse, and the
    pier. Outlines from the map, one or two floors each."""
    shops = [(-927, 60), (-918, 24), (-888, 22), (-882, 0), (-869, 20), (-860, -3), (-846, 20), (-840, -3), (-862, 43), (-838, 42), (-818, 20), (-816, -5), (-838, -26),
             (-794, -26), (-782, -4), (-752, 9), (-722, -34), (-688, 0), (-688, -22)]
    m = Model("Seaport Village", near=1500)
    rng = np.random.default_rng(5)
    for k, (x, y) in enumerate(shops):
        ring = city.outline(x, y, 0.8)
        if area_of(ring) > 1600 or np.abs(ring.mean(0) - (x, y)).max() > 25:
            continue
        g = min(city.ground(*p) for p in ring)
        high = 4.2 if k % 3 else 6.8
        m.clear.append(ring)
        m.prism(ring, g - 0.5, g + high, "shopwall", foot=g)
        roof = "clay" if k % 3 != 1 else "shingle"
        # A roof that rises from the eaves to a ridge a fixed way in.
        eave, ridge = shrink(ring, -0.9), shrink(ring, 2.6)
        m.loft([np.column_stack([eave, np.full(len(eave), g + high - 0.1)]), np.column_stack([ridge, np.full(len(ridge), g + high + 2.6)])], roof)
        m.flat(ridge, g + high + 2.6, roof)
        m.flat(eave, g + high - 0.12, "wood", down=True)
        with m.detail(1):
            c = ring.mean(0)
            if k % 2:  # a cupola with a vane
                m.box(c[0] - 1.1, c[0] + 1.1, c[1] - 1.1, c[1] + 1.1, g + high + 2.4, g + high + 4.6, "white", None)
                m.lathe([(2.0, g + high + 4.6), (0.05, g + high + 6.6)], "copper", 4, *c)
                m.tube([(*c, g + high + 6.4), (*c, g + high + 8)], 0.05, "black", 4)
            for p in ring[:: max(1, len(ring) // 4)]:
                out = p + (p - c) / np.linalg.norm(p - c) * 2.6
                m.box(out[0] - 0.7, out[0] + 0.7, out[1] - 0.7, out[1] + 0.7, g, g + 0.6, "wood", "green")
        m.solid(ring, g - 0.5, g + high + 2.4)
    del rng
    # The carousel (1895), in its eight-sided hall.
    ring = circle(12.4, 8, -881, 66, 22.5, 382.5)
    g = city.ground(-881, 66)
    m.clear.append(ring)
    for a, b in zip(ring, np.roll(ring, -1, 0)):
        m.wall(a, b, g, g + 5.4, "white", [(1.0, 8.4, 0.5, 4.6, False)], deep=0.3)
    m.loft([np.column_stack([ring + (ring - (-881, 66)) * 0.08, np.full(8, g + 5.3)]), np.column_stack([(ring - (-881, 66)) * 0.22 + (-881, 66), np.full(8, g + 9.6)])], "clay")
    lantern = (ring - (-881, 66)) * 0.22 + (-881, 66)
    m.prism(lantern, g + 9.6, g + 11.4, "clearglass", foot=g)
    m.loft([np.column_stack([lantern + (lantern - (-881, 66)) * 0.3, np.full(8, g + 11.4)]), np.column_stack([(lantern - (-881, 66)) * 0.02 + (-881, 66), np.full(8, g + 13.8)])], "clay")
    m.solid(ring, g, g + 10)
    # The lighthouse by the water.
    x, y = -911, 24
    g = city.ground(x, y)
    m.prism(circle(3.2, 8, x, y, 22.5, 382.5), g, g + 3.4, "white", "clay")
    m.loft([np.column_stack([circle(r, 8, x, y, 22.5, 382.5), np.full(8, g + z)]) for r, z in ((2.4, 3.4), (1.6, 12.6))], "white")
    m.prism(circle(2.4, 8, x, y, 22.5, 382.5), g + 12.6, g + 12.9, "red", "red", "red")
    m.rail([(*p, g + 12.9) for p in np.vstack([circle(2.3, 8, x, y, 22.5, 382.5), circle(2.3, 8, x, y, 22.5, 382.5)[:1]])], 0.9, "red", 1.2, 2)
    m.prism(circle(1.25, 8, x, y, 22.5, 382.5), g + 12.9, g + 14.9, "lampglass", foot=g)
    m.lathe([(1.7, g + 14.9), (0.25, g + 16.4), (0.05, g + 17.2)], "red", 8, x, y)
    m.solid(circle(2.4, 8, x, y), g, g + 16)
    yield m


def area_of(ring):
    x, y = ring.T
    return abs(0.5 * np.sum(x * np.roll(y, -1) - y * np.roll(x, -1)))


def everything(city):
    for build in (county, depot, convention, shell, library, petco, piers, statue, seaport):
        yield from build(city)
