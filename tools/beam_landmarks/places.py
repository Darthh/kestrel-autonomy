"""Balboa Park's exposition buildings, Coronado's Hotel del Coronado and Shores towers, and the airport."""
import math

import numpy as np

from .aircraft import body, fin, gear, pair
from .civic import cornice, flag, parapet, rect
from .kit import Model, area, ccw, circle, shrink
from .skyline import balconies, edges, plant


def finials(m, ring, z, every=5.0, high=2.2, material="cream"):
    """A row of urns along the top of a wall, as on the exposition's buildings."""
    with m.detail(1):
        for a, b, ahead, _, length in edges(ring, 4):
            for k in range(int(length // every) + 1):
                p = a + ahead * min(length, every * k)
                m.lathe([(0.28, z), (0.42, z + high * 0.35), (0.16, z + high * 0.6), (0.26, z + high * 0.75), (0.02, z + high)], material, 6, *p)


def arcade(m, a, b, z, high, wide=4.0, span=3.4, material="cream"):
    """A covered walk with arches along both sides and a tile roof."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    length = np.linalg.norm(b - a)
    with m.at(*a, z, math.degrees(math.atan2(*(b - a)[::-1]))):
        n = max(1, int(length // span))
        s = length / n
        arches = [(s * k + 0.5, s * (k + 1) - 0.5, 0.0, high - 0.9, True) for k in range(n)]
        for p, q in (((0, -wide / 2), (length, -wide / 2)), ((length, wide / 2), (0, wide / 2))):
            m.wall(p, q, 0, high, material, arches, pane=None, deep=0.5)
        m.flat(rect(0, length, -wide / 2, wide / 2), high, "sand", down=True)
        m.gable(0, length, -wide / 2, wide / 2, high, 1.1, "tile", material, 0.5)
        m.solid(rect(0, length, -wide / 2, wide / 2), high - 0.8, high + 1.1)


def california(city):
    """The California Building (1915): the blue and gold tiled dome and the 61 m tower beside it."""
    g = city.ground(903, 2512)
    m = Model("California Tower", clear=[rect(884, 928, 2512, 2553), rect(921, 941, 2511, 2527)], near=4500)
    x, y = 903.5, 2534.0
    # The church: a cross of vaulted arms round the dome.
    for ring in (rect(x - 9, x + 9, 2513, 2553), rect(886, 921, y - 9, y + 9)):
        m.prism(ring, g - 1, g + 16, "cream", "gravel")
        parapet(m, ring, g + 16, 1.2)
        cornice(m, ring, g + 15.2, 0.5, 0.8)
        finials(m, ring, g + 17.2, 4.5, 2.0)
        m.solid(ring, g - 1, g + 17)
    for f in (-1, 1):  # small tiled half domes in the corners
        for e in (-1, 1):
            m.lathe([(5.4, g - 1), (5.4, g + 12)], "cream", 16, x + 9.5 * f, y + 9.5 * e)
            m.dome(5.4, 3.6, g + 12, "bluetile", 16, x + 9.5 * f, y + 9.5 * e)
    m.lathe([(10.6, g + 16), (10.6, g + 21.5)], "cream", 32, x, y)
    with m.detail(1):
        for k in range(16):
            a = math.radians(22.5 * k)
            m.box(x + 10.7 * math.cos(a) - 0.5, x + 10.7 * math.cos(a) + 0.5, y + 10.7 * math.sin(a) - 0.5, y + 10.7 * math.sin(a) + 0.5, g + 17, g + 20.5, "pane")
    m.lathe([(11.2, g + 21.5), (11.2, g + 22.2), (10.6, g + 22.4)], "sand", 32, x, y)
    t = np.linspace(0, math.pi / 2, 9)
    shape = lambda a, r=10.5, h=8.6: (r * math.cos(a), g + 22.2 + h * math.sin(a))
    m.lathe([shape(a) for a in t], "bluetile", 48, x, y)
    for k in range(8):  # gold starbursts and ribs in the tiles
        a = math.radians(45 * k)
        for spread in (-0.16, 0.0, 0.16):
            line = [(x + (shape(b)[0] + 0.12) * math.cos(a + spread * math.cos(b)), y + (shape(b)[0] + 0.12) * math.sin(a + spread * math.cos(b)), shape(b)[1] + 0.05) for b in t[:-1]]
            m.tube(line, 0.2, "goldtile", 4)
        for size in (1.5,):
            b = 0.55
            r, z = shape(b)
            m.lathe([(size, z + 0.05), (0.1, z + 0.5)], "goldtile", 8, x + (r - 0.2) * math.cos(a + 0.39), y + (r - 0.2) * math.sin(a + 0.39))
    m.lathe([(2.2, g + 30.2), (2.0, g + 33), (2.4, g + 33.2), (0.1, g + 36)], "cream", 12, x, y)
    m.solid(circle(10, 12, x, y), g + 16, g + 28)
    m.solid(circle(5, 8, x, y), g + 28, g + 35)
    # The south front: a tall panel of carved stone round the door.
    m.box(x - 6, x + 6, 2511.6, 2513, g - 1, g + 19, "sand")
    m.poly([(x + 5 * math.cos(a), 2511.6, g + 19 + 3.4 * math.sin(a)) for a in np.linspace(0, math.pi, 13)], "sand")
    m.wall((x - 2.4, 2511.5), (x + 2.4, 2511.5), g, g + 6.5, "sand", [(0.7, 4.1, 0, 5.4, True)], "bronze", 0.8)
    with m.detail(1):
        for z in (7.5, 12, 16.5):
            for f in (-4.3, -2.9, 2.9, 4.3):
                m.lathe([(0.3, g + z - 3.5), (0.42, g + z - 3.2), (0.3, g + z), (0.45, g + z + 0.3)], "cream", 8, x + f, 2511.3)
            m.box(x - 5.6, x + 5.6, 2511.0, 2511.7, g + z + 0.3, g + z + 0.8, "cream")
        m.wall((x - 1.6, 2511.4), (x + 1.6, 2511.4), g + 9, g + 14.5, "sand", [(0.6, 2.6, 0.4, 5, True)], "pane", 0.4)
    # The tower: a plain shaft, three belfries, and a tiled cap with a weather vane.
    with m.at(916.5, 2521.5, g):
        side = 5.4
        m.prism(rect(-side, side, -side, side), -1, 32, "cream", foot=0)
        for k, (h, d, z0) in enumerate(((9.6, side, 32), (7.0, 4.0, 42.6), (4.6, 2.7, 50.4))):
            m.prism(rect(-d - 0.7, d + 0.7, -d - 0.7, d + 0.7), z0, z0 + 0.9, "sand", "sand", "sand")
            ring = rect(-d, d, -d, d)
            for a, b in zip(ring, np.roll(ring, -1, 0)):
                w = 2 * d
                holes = [(w * 0.12, w * 0.44, 0.6, h * 0.86, True), (w * 0.56, w * 0.88, 0.6, h * 0.86, True)] if k < 2 else [(w * 0.24, w * 0.76, 0.4, h * 0.86, True)]
                m.wall(a, b, z0 + 0.9, z0 + 0.9 + h, "cream", holes, pane=None, deep=0.6)
            m.flat(ring, z0 + 0.9 + h, "bluetile")
            with m.detail(1):
                for a in ring:
                    m.lathe([(0.45, z0 + 0.9), (0.45, z0 + h), (0.65, z0 + h + 0.4), (0.3, z0 + h + 1.6), (0.02, z0 + h + 3)], "goldtile" if k else "cream", 8, *(a * 1.06))
                m.lathe([(0.9, z0 + 2.2), (0.7, z0 + 3.2), (0.1, z0 + 3.6)], "bronze", 10)
        m.box(-1.2, 1.2, -5.55, -5.4, 20, 26, "pane")
        with m.detail(1):
            for a in range(4):
                with m.at(0, 0, 0, 90 * a):
                    m.box(5.4, 6.4, -2, 2, 27, 27.4, "sand")
                    m.rail([(6.3, -2, 27.4), (6.3, 2, 27.4)], 1.0, "iron")
                    m.wall((5.45, -0.9), (5.45, 0.9), 27.4, 31, "cream", [(0.3, 1.5, 0, 2.8, True)], "pane", 0.3)
        m.lathe([(2.5, 55.9), (2.5, 56.6), (2.2, 57.6), (1.2, 58.8), (0.3, 59.6)], "bluetile", 16)
        m.tube([(0, 0, 59.4), (0, 0, 62.4)], 0.07, "iron", 5)
        m.box(-0.9, 0.9, -0.03, 0.03, 61.0, 61.7, "bronze")
        m.solid(rect(-side, side, -side, side), -1, 43)
        m.solid(rect(-4, 4, -4, 4), 43, 59)
    return m


def prado(city):
    """The Spanish Colonial museums along El Prado, with their arcades, cornices and tile roofs."""
    m = Model("El Prado", near=2600)
    for x, y, high, corners in ((1027, 2458, 13, 1), (1154, 2464, 12, 1), (1256, 2459, 13, 0), (1260, 2535, 12, 1), (1275, 2615, 11, 0), (856, 2523, 12, 0), (1090, 2575, 12, 0)):
        ring = city.outline(x, y, 0.8)
        m.clear.append(ring)
        g = city.ground(x, y)
        m.prism(ring, g - 1, g + high, "pradowall", "gravel", foot=g)
        parapet(m, ring, g + high, 1.3)
        cornice(m, ring, g + high - 0.6, 0.55, 0.9)
        cornice(m, ring, g + 4.8, 0.25, 0.4)
        finials(m, ring, g + high + 1.3, 6.0)
        m.solid(ring, g - 1, g + high + 1.3)
        with m.detail(1):
            for a, b, ahead, out, length in edges(ring, 14):  # a strip of tile roof inside every long wall
                p, q = a + ahead * 1.5 - out * 0.5, b - ahead * 1.5 - out * 0.5
                r, s = q - out * 3.4, p - out * 3.4
                m.faces([[(*p, g + high + 0.6), (*q, g + high + 0.6), (*r, g + high + 2.6), (*s, g + high + 2.6)], [(*r, g + high), (*s, g + high), (*s, g + high + 2.6), (*r, g + high + 2.6)]], "tile")
        if corners:  # a small belvedere where the walks meet
            c = ring.mean(0)
            spot = min(ring, key=lambda p: np.hypot(*(p - (1090, 2500))))
            spot = spot + (c - spot) / np.linalg.norm(c - spot) * 6
            with m.at(*spot, g + high):
                box = rect(-3.4, 3.4, -3.4, 3.4)
                for a, b in zip(box, np.roll(box, -1, 0)):
                    m.wall(a, b, 0, 6.4, "cream", [(0.7, 3.0, 1.4, 5.4, True), (3.8, 6.1, 1.4, 5.4, True)], None, 0.5)
                cornice(m, box, 6.1, 0.6, 0.6)
                m.hip(-3.4, 3.4, -3.4, 3.4, 6.7, 2.4, "tile", 0.8)
                m.solid(box, 0, 8.5)
    for a, b in (((942, 2514.6), (1046, 2514.6)), ((930, 2484.6), (1011, 2484.6)), ((1121, 2517), (1183, 2517)), ((1121, 2488.2), (1185, 2488.2)), ((1048, 2436.4), (1066, 2436.4)), ((1100, 2436.4), (1120, 2436.4))):
        arcade(m, a, b, city.ground((a[0] + b[0]) / 2, a[1]) - 0.2, 5.2)
    m.clear += [rect(940, 1049, 2508, 2519), rect(928, 1014, 2480, 2489), rect(1119, 1185, 2512, 2520), rect(1047, 1068, 2432, 2440), rect(1098, 1121, 2432, 2440)]
    # The great entrance of the House of Hospitality's neighbour, the Casa del Prado: carved bays on the street.
    for x, y, f in ((1228, 2517, -1), (1292, 2517, -1), (1240, 2488, 1), (1287, 2488, 1)):
        g = city.ground(x, y)
        with m.at(x, y, g, 0 if f < 0 else 180):
            m.box(-5, 5, -1.2, 0.5, -1, 14.5, "sand")
            m.poly([(4 * math.cos(a), -1.2, 14.5 + 3 * math.sin(a)) for a in np.linspace(0, math.pi, 13)], "sand")
            m.wall((-3, -1.25), (3, -1.25), 0, 7.4, "cream", [(1.4, 4.6, 0, 6.4, True)], "pane", 0.5)
            with m.detail(1):
                for px in (-4.2, -3.2, 3.2, 4.2):
                    m.lathe([(0.3, 0), (0.24, 7), (0.42, 7.4), (0.24, 7.8), (0.24, 13.6), (0.45, 14)], "cream", 8, px, -1.6)
    # Fountains: the Plaza de Panama's and the great Bea Evenson jet.
    for x, y, r, jet in ((1081, 2500.5, 5.5, 3.2), (1417.5, 2502.5, 15.5, 15.0)):
        g = city.ground(x, y)
        m.lathe([(r, g - 0.4), (r, g + 0.7), (r - 0.5, g + 0.7), (r - 0.5, g + 0.3)], "stone", 32, x, y)
        m.flat(circle(r - 0.4, 32, x, y), g + 0.4, "pool")
        m.lathe([(0.7, g + 0.3), (0.5, g + 1.2), (1.6, g + 1.5), (0.2, g + 1.6)], "stone", 12, x, y)
        m.lathe([(0.25, g + 1), (0.35, g + jet * 0.7), (0.9, g + jet * 0.92), (0.1, g + jet)], "spray", 8, x, y)
        with m.detail(1):
            for k in range(8):
                a = math.radians(45 * k)
                arc = [(x + (r * 0.8 - r * 0.7 * f) * math.cos(a), y + (r * 0.8 - r * 0.7 * f) * math.sin(a), g + 0.4 + jet * 0.9 * f * (1.15 - f)) for f in np.linspace(0, 1, 6)]
                m.tube(arc, 0.07, "spray", 4)
    return m


def botanical(city):
    """The Botanical Building (1915): an arched lath house of redwood behind the lily pond."""
    g = city.ground(1197, 2590)
    m = Model("Botanical Building", clear=[rect(1160, 1236, 2602, 2634)], near=2200)
    x, y = 1196.5, 2616.5
    arc = lambda r, z0, n=13: [(r * math.cos(t), z0 + r * math.sin(t)) for t in np.linspace(0, math.pi, n)]
    for x0, x1 in ((x - 36, x - 12), (x + 12, x + 36)):  # the two barrel vaults
        line = [(9.2, 0), *[(a, 4 + b * 0.98) for a, b in arc(9.2, 0)], (-9.2, 0)]
        rings = [np.array([(px, y + u, g + v) for u, v in line]) for px in (x0, x1)]
        m.faces(np.stack([rings[1][:-1], rings[0][:-1], rings[0][1:], rings[1][1:]], 1)[:, ::-1], "lath")
        m.faces(np.stack([rings[1][:-1], rings[0][:-1], rings[0][1:], rings[1][1:]], 1), "lath")
        for ring, order in ((rings[0], 1), (rings[1], -1)):
            m.poly(ring[::-order], "lath")
        with m.detail(1):
            for px in np.linspace(x0, x1, 9):
                m.tube([(px, y + u * 1.01, g + v + 0.05) for u, v in line], 0.12, "redwood", 4)
        m.solid(rect(x0, x1, y - 9, y + 9), g - 1, g + 10)
    m.lathe([(12, g - 1), (12, g + 7), (11.6, g + 9.6), (10, g + 12.6), (7, g + 15.2), (3.4, g + 16.6)], "lath", 32, x, y)
    with m.detail(1):
        for k in range(24):
            a = math.radians(15 * k)
            m.tube([(x + r * math.cos(a), y + r * math.sin(a), g + z) for r, z in ((12.1, 0), (12.1, 7), (11.7, 9.6), (10.1, 12.7), (7.1, 15.3), (3.4, 16.7))], 0.12, "redwood", 4)
    m.lathe([(3.4, g + 16.5), (3.4, g + 18.4), (3.9, g + 18.6), (2.6, g + 19.8), (0.1, g + 20.6)], "redwood", 16, x, y)
    m.solid(circle(11, 12, x, y), g - 1, g + 15)
    m.wall((x - 36.5, y - 9.6), (x - 11, y - 9.6), g - 0.5, g + 5.2, "cream", [(1.2 + 4.1 * k, 4.3 + 4.1 * k, 0.5, 4.6, True) for k in range(6)], "lath", 0.5)
    m.wall((x + 11, y - 9.6), (x + 36.5, y - 9.6), g - 0.5, g + 5.2, "cream", [(1.0 + 4.1 * k, 4.1 + 4.1 * k, 0.5, 4.6, True) for k in range(6)], "lath", 0.5)
    m.wall((x - 11, y - 12.6), (x + 11, y - 12.6), g - 0.5, g + 7.5, "cream", [(1.4, 5.4, 0.5, 6, True), (7.6, 14.4, 0.5, 7, True), (16.6, 20.6, 0.5, 6, True)], "lath", 0.6)
    m.faces([[(1190.5, 2524, g + 0.05), (1204, 2524, g + 0.05), (1204, 2587, g + 0.05), (1190.5, 2587, g + 0.05)]], "pond")
    with m.detail(1):
        rng = np.random.default_rng(3)
        for px, py in zip(rng.uniform(1191.5, 1203, 40), rng.uniform(2526, 2586, 40)):
            m.flat(circle(rng.uniform(0.4, 0.9), 8, px, py), g + 0.1, "pine")
    return m


def organ(city):
    """The Spreckels Organ Pavilion (1914): the ornate organ house between two curving colonnades."""
    g = city.ground(1085, 2300)
    m = Model("Spreckels Organ Pavilion", clear=[rect(1040, 1132, 2262, 2302)], near=2500)
    x, y = 1087.5, 2272.5
    m.box(x - 12, x + 12, y - 6.5, y + 6.5, g - 2, g + 2, "stone")
    side = [(x - 12, y + 6.5), (x - 12, y - 6.5), (x + 12, y - 6.5), (x + 12, y + 6.5)]
    m.prism(rect(x - 12, x + 12, y - 6.5, y + 4.5), g + 2, g + 16, "cream", "gravel")
    # The front faces north, seen from the benches: b is east of a from behind.
    m.wall((x + 12, y + 6.5), (x - 12, y + 6.5), g + 2, g + 16, "cream", [(5.4, 18.6, 0, 12.2, True)], None, 2.0, "goldtile")
    m.box(x - 6.6, x + 6.6, y + 4.4, y + 4.55, g + 2, g + 14, "bronze")
    with m.detail(1):
        for k in range(23):
            px = x + (k - 11) * 0.55
            high = 4.2 + 5.4 * (1 - abs(k - 11) / 13) + 0.8 * (k % 2)
            m.lathe([(0.22, g + 4.0), (0.22, g + 3.6 + high), (0.05, g + 3.8 + high)], "goldtile", 8, px, y + 5.0)
        m.lathe([(1.2, g + 2), (1.2, g + 3.6)], "bronze", 8, x, y + 6)
    ring = rect(x - 12, x + 12, y - 6.5, y + 6.5)
    cornice(m, ring, g + 15.4, 0.8, 1.0)
    parapet(m, ring, g + 16.4, 1.2)
    finials(m, ring, g + 17.6, 4.0, 2.6)
    m.poly([(x - 7.5 * math.cos(a), y + 6.6, g + 16.4 + 5.4 * math.sin(a)) for a in np.linspace(0, math.pi, 15)], "cream")
    m.poly([(x + 7.5 * math.cos(a), y + 6.0, g + 16.4 + 5.4 * math.sin(a)) for a in np.linspace(0, math.pi, 15)], "cream")
    m.lathe([(0.9, g + 21), (0.5, g + 22), (0.8, g + 23), (0.05, g + 24.4)], "goldtile", 8, x, y + 6.3)
    m.solid(ring, g - 1, g + 19)
    for f in (-1, 1):
        a = np.radians(np.linspace(0, 90, 15))
        c = np.array([x + 13.5 * f, 2297.0])
        path = [c + np.array([f * 24.5 * math.sin(t), -23.5 * math.cos(t)]) for t in a]
        path = [np.array([x + 12 * f, 2273.4]), *path]
        for p, q in zip(path, path[1:]):
            d = (q - p) / np.linalg.norm(q - p)
            n = np.array([-d[1], d[0]]) * 2.3
            m.prism([p - n, q - n, q + n, p + n], g - 0.5, g + 0.7, "stone")
            m.prism([p - n * 1.2, q - n * 1.2, q + n * 1.2, p + n * 1.2], g + 6.2, g + 7.6, "cream", "gravel", "cream")
            m.solid([p - n, q - n, q + n, p + n], g + 5.8, g + 7.6)
        for p in path[1:]:
            t = np.array([p[0] - c[0], p[1] - c[1]])
            t = t / np.linalg.norm(t) * 1.9
            for e in (-1, 1):
                m.lathe([(0.42, g + 0.6), (0.34, g + 1.0), (0.3, g + 5.6), (0.48, g + 6.2)], "cream", 10, *(p + e * t))
        end = path[-1]
        box = rect(end[0] - 3.6, end[0] + 3.6, end[1] - 1.5, end[1] + 4.5)
        m.prism(box, g - 0.5, g + 9.0, "cream", "gravel")
        cornice(m, box, g + 8.4, 0.5, 0.8)
        finials(m, box, g + 9.2, 3.6, 2.0)
        m.solid(box, g - 1, g + 10)
    with m.detail(1):
        for x0, x1 in ((1057, 1063), (1064, 1074), (1074.7, 1084), (1087.5, 1097.5), (1098, 1107.5), (1108.7, 1115)):
            for r in np.concatenate([np.arange(2290.5, 2300, 1.15), np.arange(2304, 2318.5, 1.15) if 1063 < x0 < 1108 else []]):
                m.box(x0, x1, r, r + 0.4, g + 0.35, g + 0.45, "bench")
    return m


def globe(city):
    """The Old Globe's festival stage is open air; its neighbour the Fleet Science Center has the dome and two tile caps."""
    m = Model("Fleet Science Center roofs", near=1800)
    for x, y, r in ((1364.5, 2447, 14), (1400.5, 2408, 8.5)):
        z = max(city.top(x, y, 3) or 0, city.ground(x, y) + 7) - 3.5
        m.lathe([(r, z - 1.5), (r + 0.8, z), (r * 0.42, z + r * 0.36), (r * 0.42, z + r * 0.36 + 1.4), (0.1, z + r * 0.62)], "tile", 8, x, y, 22.5, 382.5, smooth=False)
    return m


def wing(m, a, b, wide, z, eave, rise, floors=4, dormers=True):
    """A white timber wing under a steep red shingle roof, with a row of dormers."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    length = np.linalg.norm(b - a)
    with m.at(*a, z, math.degrees(math.atan2(*(b - a)[::-1]))):
        ring = rect(0, length, -wide / 2, wide / 2)
        m.prism(ring, -1, eave, "delwall", foot=0)
        m.gable(0, length, -wide / 2, wide / 2, eave, rise, "delroof", "white", 0.8)
        cornice(m, ring, eave - 0.5, 0.5, 0.5, "white")
        with m.detail(1):
            for y in (-wide / 2 - 1.6, wide / 2 + 1.6):  # galleries along both sides
                for h in np.arange(3.4, eave - 1, 3.4):
                    m.box(0, length, min(y, y - 1.6 * np.sign(y)), max(y, y - 1.6 * np.sign(y)), h - 0.15, h, "white")
                    m.rail([(0, y, h), (length, y, h)], 1.0, "white", 3.4, 2, 0.06)
                for k in np.arange(0, length + 0.1, 3.4):
                    m.box(k - 0.08, k + 0.08, y - 0.08, y + 0.08, 0, eave - 0.4, "white")
            if dormers:
                for k in np.arange(4.5, length - 3, 6.8):
                    for f in (-1, 1):
                        y = f * wide * 0.3
                        h = eave + rise * 0.4
                        with m.at(k, y, h, 90 * f):
                            m.box(-2.2, 2.4, -1.2, 1.2, -1.4, 1.5, "white")
                            m.box(2.4, 2.46, -0.8, 0.8, -0.4, 1.1, "pane")
                            m.gable(-2.8, 2.5, -1.2, 1.2, 1.5, 1.2, "delroof", "white", 0.3)
        m.solid(ring, -1, eave + rise * 0.5)
        m.solid(rect(0, length, -wide / 5, wide / 5), eave + rise * 0.5, eave + rise)


def delcoronado(city):
    """Hotel del Coronado (1888): white timber, red shingles, the great cone over the ballroom end and turrets all round."""
    outline, ball = city.outline(-1590, -3100, 0.5), city.outline(-1497, -3035, 0.5)
    m = Model("Hotel del Coronado", clear=[outline, ball], near=4500)
    x, y = -1522.5, -3163.5
    g = city.ground(x, y)
    # The wings round the garden court.
    wing(m, (-1606, -3098), (-1545, -3145), 19, g, 14.5, 7.5)
    wing(m, (-1604, -3094), (-1560, -3044), 18, g, 14.5, 7.5)
    wing(m, (-1560, -3049), (-1506, -3092), 17, g, 14.5, 7.0)
    wing(m, (-1502, -3066), (-1500, -3140), 18, g, 14.5, 7.0)
    wing(m, (-1478, -3064), (-1470, -3128), 15, g, 12.0, 6.0)
    wing(m, (-1500, -3078), (-1470, -3074), 13, g, 12.0, 6.0, dormers=False)
    wing(m, (-1512, -3150), (-1480, -3118), 20, g, 12.0, 6.5)
    low = [(-1500, -3150), (-1474, -3126), (-1470, -3066), (-1500, -3070)]
    m.prism(low, g - 1, g + 9, "delwall", "gravel", foot=g)
    # The great tower at the sea end.
    m.lathe([(23, g - 1), (23, g + 8.4)], "delwall", 40, x, y, foot=g)
    m.lathe([(26.2, g + 7.4), (22.6, g + 9.6)], "delroof", 40, x, y)
    m.lathe([(21.5, g + 8), (21.5, g + 15.2)], "delwall", 40, x, y, foot=g)
    m.lathe([(23, g + 14.8), (18, g + 18.6), (11.8, g + 25), (5.6, g + 32.2)], "delroof", 40, x, y)
    m.lathe([(5.6, g + 32), (6.4, g + 32.3), (6.4, g + 32.6)], "white", 24, x, y)
    m.lathe([(4.4, g + 32.6), (4.4, g + 36.2)], "clearglass", 16, x, y)
    m.lathe([(5.4, g + 36), (3.0, g + 38.4), (0.3, g + 42)], "delroof", 24, x, y)
    m.tube([(x, y, g + 41.5), (x, y, g + 50)], [0.13, 0.06], "white", 6)
    flag(m, x, y, g + 49.8, 2.8)
    with m.detail(1):
        for k in range(36):  # posts of the verandah
            a = math.radians(10 * k)
            m.box(x + 25.8 * math.cos(a) - 0.12, x + 25.8 * math.cos(a) + 0.12, y + 25.8 * math.sin(a) - 0.12, y + 25.8 * math.sin(a) + 0.12, g - 0.5, g + 7.5, "white")
        for r, z, n, s in ((18.4, 18.8, 14, 1.0), (12.4, 24.8, 10, 0.75)):  # two rings of dormers in the cone
            for k in range(n):
                a = 360 * k / n
                with m.at(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)), g + z, a, scale=s):
                    m.box(-2.6, 1.6, -1.2, 1.2, -1.6, 1.4, "white")
                    m.box(1.6, 1.66, -0.8, 0.8, -0.6, 1.0, "pane")
                    m.gable(-3.2, 1.7, -1.2, 1.2, 1.4, 1.3, "delroof", "white", 0.3)
        m.rail([(x + 6.3 * math.cos(a), y + 6.3 * math.sin(a), g + 32.6) for a in np.linspace(0, 2 * math.pi, 17)], 1.0, "white", 2, 2)
    m.solid(circle(24, 16, x, y), g - 1, g + 17)
    m.solid(circle(14, 12, x, y), g + 17, g + 26)
    m.solid(circle(6.5, 8, x, y), g + 26, g + 41)
    # Turrets on the corners, each with a candle-snuffer roof.
    for tx, ty, r, h in ((-1606, -3099, 5.2, 21), (-1561, -3042, 4.6, 20), (-1463, -3101, 9.6, 13), (-1479, -3062, 4.6, 17), (-1494, -3142, 4.2, 22), (-1546, -3146, 4.0, 21), (-1504, -3104, 4.8, 25)):
        m.lathe([(r, g - 1), (r, g + h)], "delwall", 20, tx, ty, foot=g)
        m.lathe([(r + 1.0, g + h - 0.4), (r * 0.55, g + h + r * 0.75), (0.15, g + h + r * 1.9)], "delroof", 20, tx, ty)
        m.tube([(tx, ty, g + h + r * 1.8), (tx, ty, g + h + r * 1.8 + 3.5)], 0.06, "white", 5)
        m.solid(circle(r, 10, tx, ty), g - 1, g + h + r)
    # The round Crown Room's neighbour, the ballroom.
    bx, by = -1497, -3035.5
    m.lathe([(21.5, g - 1), (21.5, g + 8.2)], "delwall", 12, bx, by, foot=g, smooth=False)
    m.lathe([(23.6, g + 7.8), (11, g + 16.4)], "delroof", 12, bx, by, smooth=False)
    m.lathe([(9.6, g + 15.6), (9.6, g + 20.4)], "delwall", 12, bx, by, foot=g + 16.4, smooth=False)
    m.lathe([(11.2, g + 20.0), (4.6, g + 25.0)], "delroof", 12, bx, by, smooth=False)
    m.lathe([(4.2, g + 24.6), (4.2, g + 27.4)], "white", 12, bx, by, smooth=False)
    m.lathe([(5.0, g + 27.2), (0.2, g + 32)], "delroof", 12, bx, by, smooth=False)
    m.tube([(bx, by, g + 31.6), (bx, by, g + 36)], 0.08, "white", 5)
    m.solid(circle(22, 12, bx, by), g - 1, g + 12)
    m.solid(circle(10, 10, bx, by), g + 12, g + 30)
    # The porch over the front door.
    wing(m, (-1490, -3136), (-1465, -3155), 9, g, 4.6, 2.6, dormers=False)
    m.box(-1541.5, -1537, -3197, -3191, g - 1, g + 4, "white", "delroof")
    return m


def shores(city):
    """The Coronado Shores: ten 15-storey blocks along the beach (1970 to 1978)."""
    m = Model("Coronado Shores", near=2600)
    rng = np.random.default_rng(5)
    for x, y in ((-1287, -3350), (-1339, -3431), (-1266, -3475), (-1157, -3500), (-1203, -3575), (-1041, -3554), (-1104, -3632), (-965, -3647), (-892, -3697), (-968, -3788)):
        ring = city.outline(x, y, 0.8)
        g = city.ground(x, y)
        m.clear.append(ring)
        m.prism(shrink(ring, 1.8), g - 1, g + 46, "shoreswall", "gravel", foot=g)
        with m.detail(1):  # deep balconies on every floor, all the way round
            big, small = ring, shrink(ring, 1.8)
            n = len(ring)
            for z in np.arange(g + 5, g + 45, 2.95):
                rows = [np.column_stack([r, np.full(n, h)]) for r, h in ((small, z), (big, z), (big, z + 0.25), (small, z + 0.25))]
                m.faces(np.stack([rows[0], np.roll(rows[0], -1, 0), np.roll(rows[1], -1, 0), rows[1]], 1)[:, ::-1], "white")
                m.loft([rows[1], rows[2]], "white")
                m.loft([rows[2], np.column_stack([big, np.full(n, z + 1.2)])], "railglass")
        m.prism(ring, g + 46, g + 47.2, "white", "gravel", "white")
        plant(m, shrink(ring, 5), g + 47.2, rng)
        m.solid(ring, g - 1, g + 48)
    return m


def airliner(s, tail="blue", paint="white", belly="white"):
    """A Boeing 737 or Airbus A320 at its gate: 38 m long, 35 m across, nose to +x."""
    body(s, [(-19, 0.12, 0.2, 5.2), (-15.5, 0.85, 0.95, 4.75), (-11, 1.7, 1.75, 4.05), (-7, 1.95, 2.0, 3.8), (11.5, 1.95, 2.0, 3.8), (15, 1.75, 1.8, 3.65), (17.4, 1.1, 1.15, 3.35), (18.9, 0.12, 0.14, 3.1)], paint, 16)
    pair(s, [(-4.6, 1.6, 2.7), (3.4, 1.6, 2.7), (-1.6, 9.0, 3.1), (-3.6, 16.6, 3.8), (-5.3, 16.6, 3.8), (-4.4, 8.6, 3.1)], 0.4, "silver")
    pair(s, [(-5.3, 16.6, 3.85), (-3.7, 16.6, 3.85), (-4.8, 17.2, 6.0), (-5.7, 17.2, 6.0)], 0.12, tail)
    pair(s, [(-18.2, 0.5, 5.1), (-14.6, 0.5, 5.0), (-17.2, 6.6, 5.6), (-18.7, 6.6, 5.6)], 0.22, "silver")
    fin(s, [(-18.4, 0, 5.4), (-12.6, 0, 5.4), (-17.3, 0, 11.8), (-19.4, 0, 11.8)], 0.3, tail)
    for y in (-5.6, 5.6):
        with s.at(1.7, y, 1.9, 0, 0):
            body(s, [(-2.4, 0.55, 0.55, 0.0), (-1.2, 0.95, 0.95, 0.0), (1.4, 1.08, 1.05, 0.0), (2.2, 0.95, 0.95, 0.0)], tail, 14)
            s.poly([(2.21, 0.8 * math.cos(a), 0.8 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)], "black")
        fin(s, [(-1.5, y, 2.7), (2.4, y, 2.6), (1.0, y, 3.2), (-2.6, y, 3.1)], 0.3, "silver")
    with s.detail(1):
        for y in (-1.97, 1.97):
            for k in np.arange(-11, 13.6, 0.72):
                s.box(k, k + 0.3, min(y, y * 0.985), max(y, y * 0.985), 4.05, 4.5, "pane")
        s.poly([(16.75, -0.95, 4.35), (17.1, 0, 4.28), (16.75, 0.95, 4.35), (16.0, 0.98, 4.95), (16.2, 0, 5.05), (16.0, -0.98, 4.95)], "canopy")
    gear(s, 13.2, -1.8, 2.8, 2.2)


def airport(city):
    """San Diego International: the airliners at its stands, where the photo shows them."""
    m = Model("San Diego International", near=2600)
    for name, tail in (("southwest", "southwest"), ("alaska", "navyblue"), ("delta", "red"), ("united", "blue")):
        m.part(name, lambda s, tail=tail: airliner(s, tail, "southwest" if tail == "southwest" else "white"))
    for name, x, y, turn in (("united", -3910.5, 2863, -97), ("alaska", -3950.2, 2867, -88), ("delta", -3871.7, 2807, 192), ("united", -3869.8, 2623, 233), ("southwest", -3812.6, 2725, 105),
                             ("delta", -3742.5, 2714, 5), ("united", -3717.5, 2665, -4), ("alaska", -3607.7, 2725, 185), ("alaska", -3597.5, 2779, 184), ("alaska", -3580.0, 2813, 206),
                             ("united", -3626.2, 2621, 206), ("southwest", -3261, 2686, -45), ("southwest", -3156, 2688, 227), ("southwest", -3283, 2645, -47)):
        g = city.ground(x, y)
        m.place(name, x, y, g, turn)
        a = math.radians(turn)
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        m.clear.append(circle(24, 12, x, y))  # the photo's blue tails pass for trees
        m.solid([(x, y) + u * p + v * q for p, q in ((-19, -2), (19, -2), (19, 2), (-19, 2))], g, g + 6)
        m.solid([(x, y) + u * p + v * q for p, q in ((-5, -17), (2, -17), (2, 17), (-5, 17))], g + 1, g + 4)
    return m


def everything(city):
    for build in (california, prado, botanical, organ, globe, delcoronado, shores, airport):
        yield build(city)
