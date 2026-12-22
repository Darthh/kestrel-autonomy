"""The museum aircraft on USS Midway's deck. Each is built round the point on the deck below its middle, nose to +x."""
import math

import numpy as np

from .kit import circle


def body(s, stations, material, sides=10):
    """A fuselage through ellipses: (x, half width, half height, middle height), tail to nose."""
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    rings = [np.column_stack([np.full(sides, x), w * np.cos(a), z + h * np.sin(a)]) for x, w, h, z in stations]
    for low, high in zip(rings, rings[1:]):
        s.faces(np.stack([low, np.roll(low, -1, 0), np.roll(high, -1, 0), high], 1)[:, ::-1], material, smooth=True)
    s.poly(rings[0], material)
    s.poly(rings[-1][::-1], material)


def fin(s, points, thick, material):
    """A flat plate, such as a wing: its outline in space, given thickness along its own normal."""
    p = np.asarray(points, float)
    n = np.cross(p[1] - p[0], p[2] - p[0])
    n *= 0.5 * thick / np.linalg.norm(n)
    s.poly(p + n, material)
    s.poly((p - n)[::-1], material)
    q = np.roll(p, -1, 0)
    s.faces(np.stack([p - n, q - n, q + n, p + n], 1), material)


def pair(s, points, thick, material):
    """The same plate on both sides."""
    p = np.asarray(points, float)
    fin(s, p, thick, material)
    fin(s, (p * [1, -1, 1])[::-1], thick, material)


def gear(s, nose, main, wide, high):
    with s.detail(2):
        for x, y in ((nose, 0), (main, wide), (main, -wide)):
            s.beam((x, y, 0.35), (x, y, high), 0.14, 0.14, "silver")
            s.tube([(x, y - 0.13, 0.36), (x, y + 0.13, 0.36)], 0.36, "black", 10, True)


def canopy(s, x0, x1, half, z, high):
    body(s, [(x0, 0.1, 0.05, z), (x0 + 0.25 * (x1 - x0), half, high, z), (x0 + 0.65 * (x1 - x0), half * 0.95, high * 0.92, z), (x1, 0.1, 0.05, z - 0.1)], "canopy", 8)


def star(s, x, y, z, r=0.55):
    """The national insignia, lying on a wing."""
    with s.detail(2):
        s.flat(circle(r, 14, x, y), z, "blue")
        a = np.radians(90 + 36 * np.arange(10))
        s.flat(np.column_stack([x + r * 0.95 * np.where(np.arange(10) % 2, 0.4, 1) * np.cos(a), y + r * 0.95 * np.where(np.arange(10) % 2, 0.4, 1) * np.sin(a)]), z + 0.02, "white")


def hornet(s, paint="ghost"):
    body(s, [(-8.2, 0.9, 0.5, 2.0), (-6.5, 1.15, 0.62, 2.0), (-1.0, 1.25, 0.8, 2.0), (2.5, 0.8, 0.8, 2.1), (5.2, 0.55, 0.62, 2.1), (8.4, 0.06, 0.06, 1.9)], paint)
    pair(s, [(-3.2, 1.0, 2.15), (0.7, 1.0, 2.15), (-1.0, 4.2, 2.1), (-3.0, 4.2, 2.1)], 0.14, paint)
    pair(s, [(-3.0, 4.2, 2.1), (-1.0, 4.2, 2.1), (-1.5, 4.25, 4.0), (-3.0, 4.25, 4.0)], 0.1, paint)  # folded tips
    pair(s, [(0.7, 0.9, 2.2), (5.0, 0.45, 2.3), (1.6, 1.4, 2.2)], 0.08, paint)
    pair(s, [(-8.8, 1.0, 1.9), (-6.6, 1.0, 1.9), (-8.0, 3.2, 1.8), (-9.0, 3.2, 1.8)], 0.1, paint)
    pair(s, [(-6.6, 0.9, 2.5), (-3.9, 0.9, 2.5), (-6.0, 1.75, 5.0), (-7.4, 1.75, 5.0)], 0.1, paint)
    canopy(s, 2.4, 6.2, 0.45, 2.7, 0.55)
    for y in (-0.5, 0.5):
        s.tube([(-8.7, y, 2.0), (-8.0, y, 2.0)], [0.36, 0.48], "dark", 10)
    star(s, -1.6, 2.9, 2.24)
    gear(s, 5.0, -1.6, 1.4, 1.7)


def tomcat(s, paint="gull"):
    body(s, [(1.0, 0.7, 0.8, 2.5), (4.5, 0.62, 0.8, 2.4), (7.0, 0.45, 0.5, 2.3), (9.5, 0.05, 0.05, 2.1)], paint)
    for y in (-1.45, 1.45):
        with s.at(0, y, 0):
            body(s, [(-9.0, 0.55, 0.55, 2.0), (-6.0, 0.72, 0.7, 2.0), (0.5, 0.65, 0.75, 1.95), (3.0, 0.55, 0.75, 2.0)], paint, 8)
        s.tube([(-9.6, y, 2.0), (-8.9, y, 2.0)], [0.4, 0.52], "dark", 10)
    s.box(-8.0, 3.0, -1.9, 1.9, 1.95, 2.55, paint)
    pair(s, [(-6.5, 1.8, 2.4), (1.8, 1.5, 2.4), (-5.2, 5.8, 2.4), (-6.8, 5.8, 2.4)], 0.16, paint)
    pair(s, [(-9.8, 1.8, 2.0), (-6.6, 1.8, 2.0), (-9.0, 4.4, 1.9), (-10.0, 4.4, 1.9)], 0.1, paint)
    pair(s, [(-8.8, 1.45, 2.6), (-5.4, 1.45, 2.6), (-7.6, 1.7, 5.0), (-9.0, 1.7, 5.0)], 0.12, paint)
    canopy(s, 2.8, 7.2, 0.5, 3.0, 0.62)
    star(s, -3.5, 3.4, 2.5)
    gear(s, 5.4, -2.0, 2.2, 1.6)


def phantom(s, paint="gull"):
    body(s, [(-7.6, 0.35, 0.4, 2.6), (-5.0, 1.0, 0.75, 2.2), (0, 1.35, 0.85, 2.1), (3.5, 1.1, 0.9, 2.2), (6.0, 0.6, 0.65, 2.3), (9.6, 0.05, 0.05, 2.0)], paint)
    pair(s, [(-4.6, 1.1, 1.7), (2.2, 1.1, 1.7), (-2.6, 4.2, 1.7), (-4.2, 4.2, 1.7)], 0.18, paint)
    pair(s, [(-4.2, 4.2, 1.7), (-2.4, 4.2, 1.7), (-3.8, 5.8, 2.1), (-4.8, 5.8, 2.1)], 0.12, paint)
    pair(s, [(-8.6, 0.3, 2.7), (-5.8, 0.4, 2.7), (-7.8, 2.8, 2.0), (-8.9, 2.8, 2.0)], 0.1, paint)
    fin(s, [(-8.8, 0, 2.9), (-3.6, 0, 2.9), (-7.4, 0, 5.0), (-9.0, 0, 5.0)], 0.14, "red")
    canopy(s, 2.2, 6.6, 0.45, 3.0, 0.5)
    for y in (-0.6, 0.6):
        s.tube([(-6.2, y, 1.9), (-4.8, y, 1.95)], [0.42, 0.55], "dark", 10)
    star(s, -1.4, 2.9, 1.82)
    gear(s, 5.4, -1.8, 2.6, 1.4)


def intruder(s, paint="gull"):
    body(s, [(-8.3, 0.2, 0.3, 2.6), (-3.0, 0.7, 0.8, 2.2), (2.0, 1.15, 1.1, 2.0), (5.0, 1.0, 1.0, 2.0), (7.4, 0.55, 0.6, 1.8), (8.3, 0.1, 0.1, 1.7)], paint)
    pair(s, [(-2.4, 0.9, 2.1), (1.8, 0.9, 2.1), (0.2, 4.0, 2.1), (-1.8, 4.0, 2.1)], 0.22, paint)
    pair(s, [(-1.8, 3.9, 2.2), (0.2, 3.9, 2.2), (-0.2, 1.2, 4.9), (-1.6, 1.2, 4.9)], 0.14, paint)  # wings folded over
    pair(s, [(-8.0, 0.2, 2.8), (-6.2, 0.2, 2.8), (-7.0, 3.1, 2.8), (-8.1, 3.1, 2.8)], 0.1, paint)
    fin(s, [(-8.2, 0, 2.9), (-5.2, 0, 2.9), (-7.2, 0, 4.9), (-8.4, 0, 4.9)], 0.14, paint)
    canopy(s, 3.2, 6.4, 0.8, 2.8, 0.6)
    gear(s, 5.2, -0.6, 1.6, 1.3)


def corsair(s, paint="gull"):
    body(s, [(-7.0, 0.45, 0.5, 2.3), (-3.0, 0.75, 0.85, 2.1), (3.0, 0.75, 0.95, 2.0), (5.8, 0.6, 0.75, 1.9), (7.0, 0.35, 0.3, 2.2)], paint)
    s.tube([(6.2, 0, 1.5), (6.9, 0, 1.5)], [0.5, 0.42], "dark", 10)
    pair(s, [(-2.4, 0.6, 2.9), (1.8, 0.6, 2.9), (-0.8, 3.7, 2.7), (-2.6, 3.7, 2.7)], 0.16, paint)
    pair(s, [(-2.6, 3.7, 2.7), (-0.8, 3.7, 2.7), (-1.2, 3.6, 4.5), (-2.6, 3.6, 4.5)], 0.1, paint)
    pair(s, [(-7.0, 0.4, 2.3), (-5.2, 0.5, 2.3), (-6.6, 2.8, 2.5), (-7.6, 2.8, 2.5)], 0.1, paint)
    fin(s, [(-7.0, 0, 2.7), (-3.4, 0, 2.8), (-6.0, 0, 4.9), (-7.4, 0, 4.9)], 0.13, "blue")
    canopy(s, 2.6, 5.4, 0.42, 2.9, 0.55)
    gear(s, 4.4, -1.4, 1.2, 1.3)


def skyhawk(s, paint="white"):
    body(s, [(-5.4, 0.4, 0.45, 2.3), (-1.0, 0.75, 0.75, 2.1), (2.0, 0.7, 0.75, 2.1), (4.4, 0.45, 0.5, 2.0), (6.2, 0.05, 0.05, 1.9)], paint)
    pair(s, [(-2.6, 0.5, 1.6), (2.0, 0.5, 1.6), (-1.6, 4.2, 1.7), (-2.6, 4.2, 1.7)], 0.15, paint)
    pair(s, [(-6.0, 0.3, 2.9), (-4.4, 0.3, 2.9), (-5.6, 1.8, 2.9), (-6.2, 1.8, 2.9)], 0.08, paint)
    fin(s, [(-5.8, 0, 2.6), (-2.4, 0, 2.7), (-4.9, 0, 4.6), (-6.0, 0, 4.6)], 0.12, "red")
    canopy(s, 1.0, 3.6, 0.38, 2.8, 0.5)
    gear(s, 3.0, -0.6, 1.2, 1.5)


def hawkeye(s, paint="gull"):
    body(s, [(-8.4, 0.3, 0.3, 2.6), (-3.0, 0.9, 1.0, 2.2), (4.0, 1.05, 1.15, 2.2), (6.8, 0.8, 0.85, 1.9), (8.4, 0.2, 0.2, 1.6)], paint)
    pair(s, [(-0.8, 0.8, 3.2), (2.4, 0.8, 3.2), (2.2, 3.4, 3.2), (-0.6, 3.4, 3.2)], 0.3, paint)
    for y in (-3.4, 3.4):
        s.tube([(-1.6, y, 2.6), (0.5, y, 2.6), (3.6, y, 2.6), (4.4, y, 2.6)], [0.25, 0.55, 0.55, 0.15], paint, 10, True)
        for k in range(4):
            a = math.radians(45 + 90 * k)
            s.beam((4.3, y, 2.6), (4.3, y + 1.8 * math.cos(a), 2.6 + 1.8 * math.sin(a)), 0.08, 0.28, "black")
    pair(s, [(-7.6, 3.6, 1.8), (-0.2, 3.7, 2.4), (-0.4, 3.75, 4.2), (-7.4, 3.7, 3.6)], 0.16, paint)  # wings turned back
    s.lathe([(0.1, 4.25), (3.2, 4.35), (3.66, 4.6), (3.2, 4.85), (0.1, 5.0)], "silver", 24, -0.6)
    for x, y in ((-1.4, 0.5), (-1.4, -0.5), (0.4, 0.5), (0.4, -0.5)):
        s.beam((x, y, 3.2), (-0.6, 0, 4.4), 0.12, 0.12, paint)
    pair(s, [(-8.6, 0.1, 3.2), (-7.0, 0.1, 3.2), (-7.0, 3.6, 3.7), (-8.4, 3.6, 3.7)], 0.12, paint)
    for y in (-3.6, -1.2, 1.2, 3.6):
        fin(s, [(-8.8, y, 2.6), (-7.0, y, 2.6), (-7.4, y, 4.8), (-8.8, y, 4.8)], 0.1, paint)
    canopy(s, 5.2, 7.4, 0.75, 2.5, 0.55)
    gear(s, 6.2, -0.4, 3.0, 1.9)


def viking(s, paint="gull"):
    body(s, [(-7.6, 0.25, 0.3, 2.8), (-3.0, 1.0, 1.0, 2.2), (4.0, 1.1, 1.15, 2.1), (6.6, 0.75, 0.75, 1.9), (7.8, 0.1, 0.1, 1.7)], paint)
    pair(s, [(-1.4, 0.8, 3.2), (2.2, 0.8, 3.2), (1.0, 4.4, 3.1), (-1.0, 4.4, 3.1)], 0.24, paint)
    pair(s, [(-1.0, 4.3, 3.2), (1.0, 4.3, 3.2), (0.4, 1.0, 5.4), (-0.9, 1.0, 5.4)], 0.14, paint)
    for y in (-2.5, 2.5):
        s.tube([(-1.4, y, 2.2), (0.0, y, 2.2), (2.6, y, 2.2)], [0.4, 0.68, 0.62], paint, 12)
        s.tube([(2.5, y, 2.2), (2.62, y, 2.2)], [0.5, 0.5], "black", 12, True)
    pair(s, [(-7.8, 0.2, 3.0), (-6.0, 0.2, 3.0), (-7.0, 4.0, 3.0), (-8.0, 4.0, 3.0)], 0.1, paint)
    fin(s, [(-7.8, 0, 3.1), (-4.4, 0, 3.2), (-6.4, 0, 6.6), (-7.8, 0, 6.6)], 0.16, paint)
    canopy(s, 4.2, 6.6, 0.8, 2.8, 0.5)
    gear(s, 5.4, -0.4, 1.9, 1.3)


def helicopter(s, paint="white", length=16.0, blades=5, reach=8.2, tail=True, turnover=0.0):
    k = length / 16.0
    body(s, [(-9.0 * k, 0.15, 0.2, 3.0), (-4.0 * k, 0.55, 0.6, 2.7), (-1.5 * k, 1.05, 1.25, 2.0), (4.0 * k, 1.1, 1.3, 1.9), (6.0 * k, 0.8, 0.9, 1.7), (6.8 * k, 0.2, 0.2, 1.5)], paint)
    s.box(-1.5 * k, 3.0 * k, -0.6, 0.6, 3.1, 3.9, paint)
    fin(s, [(-9.6 * k, 0, 2.8), (-8.0 * k, 0, 2.8), (-9.0 * k, 0, 4.9), (-9.9 * k, 0, 4.9)], 0.16, "red")
    canopy(s, 3.6 * k, 6.6 * k, 0.95, 2.3, 0.7)
    s.tube([(0.8 * k, 0, 3.8), (0.8 * k, 0, 4.7)], 0.16, "dark", 8)
    for i in range(blades):
        a = math.radians(turnover + 360 / blades * i)
        s.beam((0.8 * k, 0, 4.65), (0.8 * k + reach * math.cos(a), reach * math.sin(a), 4.35), 0.42, 0.06, "dark")
    for i in range(4):
        a = math.radians(45 + 90 * i)
        s.beam((-9.5 * k, 0.35, 4.6), (-9.5 * k + 1.4 * math.cos(a), 0.35, 4.6 + 1.4 * math.sin(a)), 0.06, 0.18, "dark")
    gear(s, 3.4 * k, -1.2 * k, 1.3, 1.0)


KINDS = {"hornet": hornet, "tomcat": tomcat, "phantom": phantom, "intruder": intruder, "corsair": corsair, "skyhawk": skyhawk,
         "hawkeye": hawkeye, "viking": viking, "seaking": helicopter, "huey": lambda s: helicopter(s, "navy", 13.0, 2, 7.2, turnover=20)}
