"""Mission Bay and Pacific Beach: SeaWorld's Skytower and Manta, the Giant Dipper, the two piers, Pechanga Arena and
the Immaculata. The coasters' tracks are OpenStreetMap's, at the heights the lidar measured (tracks.json)."""
import json
import math
from pathlib import Path

import numpy as np

from . import skyline
from .civic import cornice, flag, parapet, rect
from .kit import Model, ccw, circle, shrink
from .places import finials

TRACKS = json.loads((Path(__file__).parent / "tracks.json").read_text(encoding="utf-8"))


def along(points, every):
    """Points every so many metres along a line, with the way it goes at each."""
    p = np.asarray(points, float)
    far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1))])
    at = np.linspace(0, far[-1], max(2, round(far[-1] / every) + 1))
    q = np.column_stack([np.interp(at, far, column) for column in p.T])
    way = np.gradient(q[:, :2], axis=0)
    return q, way / np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]


def corridor(q, way, wide):
    side = np.column_stack([-way[:, 1], way[:, 0]]) * wide / 2
    return q[:, :2] + side, q[:, :2] - side


def pier(m, points, wide, deck="wood", pile="redwood", every=9.0, across=2, rail="white", lamps=3, thick=0.9, bed=-3.0):
    """A pier on piles. `points` run from the shore, each with the height of the deck."""
    q, way = along(points, every)
    left, right = corridor(q, way, wide)
    m.clear.append(np.concatenate([left, right[::-1]]))
    z = q[:, 2]
    rows = [np.column_stack([a, z + dz]) for a, dz in ((left, 0), (right, 0), (right, -thick), (left, -thick))]
    m.faces(np.stack([rows[1][:-1], rows[1][1:], rows[0][1:], rows[0][:-1]], 1), deck)
    for a, b in ((1, 2), (2, 3), (3, 0)):
        m.faces(np.stack([rows[a][:-1], rows[b][:-1], rows[b][1:], rows[a][1:]], 1), pile)
    m.faces([[rows[0][-1], rows[3][-1], rows[2][-1], rows[1][-1]]], pile)
    for i, (p, w) in enumerate(zip(q, way)):
        side = np.array([-w[1], w[0]])
        for k in np.linspace(-0.42, 0.42, across):
            foot = p[:2] + side * wide * k
            m.beam((*(foot + side * k * 1.4), bed), (*foot, p[2] - thick), 0.45, 0.45, pile)
        with m.detail(1):
            m.beam((*(p[:2] - side * wide * 0.52), p[2] - thick - 0.3), (*(p[:2] + side * wide * 0.52), p[2] - thick - 0.3), 0.4, 0.5, pile)
            if across > 1 and i % 2:
                m.beam((*(p[:2] - side * wide * 0.42), 0.8), (*(p[:2] + side * wide * 0.42), p[2] - thick - 0.6), 0.18, 0.3, pile)
        if lamps and i % lamps == 1:
            for s in (1, -1):
                foot = p[:2] + side * wide * 0.46 * s
                m.tube([(*foot, p[2]), (*foot, p[2] + 4.6)], 0.08, "iron", 5)
                m.lathe([(0.05, p[2] + 4.5), (0.28, p[2] + 4.75), (0.05, p[2] + 5.0)], "lamp", 6, *foot)
    with m.detail(1):
        for edge in (rows[0], rows[1]):
            m.rail(edge, 1.05, rail, 3.0, 3, 0.09)
    for a, b, c, d, z0, z1 in zip(left, left[1:], right[1:], right, z, z[1:]):
        m.solid([a, b, c, d], min(z0, z1) - thick, max(z0, z1) + 1.0)


def coaster(m, city, tracks, rail, ties, wooden, every=3.4):
    """Track on its supports: a timber trestle, or steel columns."""
    for track in tracks:
        q, way = along([(x, y, z + city.ground(x, y)) for x, y, z in track], every if wooden else 2.4)
        n = len(q)
        side = np.column_stack([-way[:, 1], way[:, 0]])
        for s in (0.55, -0.55):
            m.tube([(*(p[:2] + v * s), p[2]) for p, v in zip(q, side)], 0.14 if wooden else 0.12, rail, 4)
        if wooden:  # the plank walks beside the rails
            for s in (1.0, -1.0):
                e, f = q[:, :2] + side * 0.75 * s, q[:, :2] + side * 1.7 * s
                a, b = np.column_stack([e, q[:, 2] - 0.3]), np.column_stack([f, q[:, 2] - 0.3])
                m.faces(np.stack([a[:-1], a[1:], b[1:], b[:-1]], 1)[:, ::1 if s < 0 else -1], ties)
        else:
            m.tube([(*p[:2], p[2] - 0.7) for p in q], 0.32, rail, 6)
        for i in range(0, n, 1 if wooden else 4):
            p, v = q[i], side[i]
            g = city.ground(*p[:2])
            if p[2] - g < 1.2:
                continue
            if not wooden:
                m.tube([(*p[:2], g), (*p[:2], p[2] - 0.7)], 0.3, "steel", 6)
                continue
            feet = [p[:2] + v * s for s in (1.75, -1.75)]
            for foot in feet:
                m.beam((*foot, g), (*foot, p[2] - 0.3), 0.22, 0.22, ties)
            with m.detail(1):
                for z in np.arange(g + 2.6, p[2] - 0.5, 2.6):
                    m.beam((*feet[0], z), (*feet[1], z), 0.12, 0.2, ties)
                    m.beam((*feet[0], z - 2.6), (*feet[1], z), 0.08, 0.16, ties)
                if i + 1 < n:  # ledgers along the track, and a brace in every panel
                    w = side[i + 1]
                    top = min(p[2], q[i + 1][2]) - 0.5
                    for s in (1.75, -1.75):
                        a, b = p[:2] + v * s, q[i + 1][:2] + w * s
                        for z in np.arange(g + 2.6, top, 2.6):
                            m.beam((*a, z), (*b, z), 0.1, 0.2, ties)
                        if top - g > 3:
                            m.beam((*a, g), (*b, top), 0.08, 0.18, ties)
        for i in range(0, n - 1, 4):
            j = min(n - 1, i + 4)
            a, b = corridor(q[[i, j]], way[[i, j]], 4.0)
            m.solid([a[0], a[1], b[1], b[0]], min(q[i:j + 1, 2]) - (3 if wooden else 1), max(q[i:j + 1, 2]) + 1)


def dipper(city):
    """The Giant Dipper at Belmont Park (1925), a wooden coaster 22 m high."""
    m = Model("Giant Dipper", near=2600)
    coaster(m, city, TRACKS["giant dipper"], "red", "white", True)
    g = city.ground(-3144, -520)
    station = city.outline(-3144, -520, 0.6)
    m.clear.append(station)
    m.prism(station, g, g + 4.4, "white")
    m.prism(shrink(station, -1.0), g + 4.4, g + 5.2, "red", "shingle", "white")
    for f in np.linspace(0, 1, 9):
        m.lathe([(0.2, g + 5.2), (0.28, g + 5.5), (0.02, g + 5.9)], "bulbs", 6, *(np.array([-3154, -530]) * (1 - f) + np.array([-3134, -508]) * f))
    skyline.sign(m, "GIANT DIPPER", (-3137.5, -520, g + 5.4), -35, 2.6, "redlamp")
    m.solid(station, g, g + 6)
    return m


def skytower(city):
    """SeaWorld's Skytower (1969): a 98 m mast with a ring cabin that turns as it climbs."""
    x, y = -793, -1174
    g = city.ground(x, y)
    m = Model("Skytower", clear=[circle(9, 12, x, y)], near=6000)
    m.lathe([(8, g - 0.5), (8, g + 3.6), (7.4, g + 3.9), (1.6, g + 4.6)], "pale", 24, x, y)
    m.lathe([(1.5, g), (1.5, g + 30), (1.15, g + 64), (0.9, g + 86)], "white", 16, x, y)
    with m.detail(1):
        for k in range(4):
            a = math.radians(45 + 90 * k)
            m.tube([(x + 1.6 * math.cos(a), y + 1.6 * math.sin(a), g + 4), (x + 1.25 * math.cos(a), y + 1.25 * math.sin(a), g + 64), (x + math.cos(a), y + math.sin(a), g + 86)], 0.1, "steel", 4)
    z = g + 41
    m.lathe([(1.7, z), (5.2, z + 0.2), (5.7, z + 0.9)], "blue", 24, x, y)
    m.lathe([(5.7, z + 0.9), (5.5, z + 3.0)], "clearglass", 24, x, y)
    m.lathe([(5.8, z + 3.0), (5.6, z + 3.7), (1.7, z + 4.4)], "white", 24, x, y)
    m.lathe([(1.9, g + 85.4), (1.9, g + 87), (0.5, g + 88)], "white", 16, x, y)
    m.tube([(x, y, g + 88), (x, y, g + 98)], [0.2, 0.1], "white", 6)
    flag(m, x, y, g + 97.4, 5.2)
    m.lathe([(0.3, g + 97.9), (0.5, g + 98.2), (0.1, g + 98.6)], "redlamp", 6, x, y)
    m.solid(circle(2, 8, x, y), g, g + 98)
    m.solid(circle(5.8, 10, x, y), z, z + 4.4)
    return m


def manta(city):
    m = Model("Manta", near=1800)
    coaster(m, city, TRACKS["manta"], "blue", "steel", False)
    return m


def crystal(city):
    """Crystal Pier in Pacific Beach (1927), with its white and blue cottages and the arch on the boardwalk."""
    m = Model("Crystal Pier", near=3000)
    shore, end = np.array([-3622.0, 2251.0]), np.array([-3866.0, 2185.0])
    way = (end - shore) / np.linalg.norm(end - shore)
    at = lambda d: (*(shore + way * d), 7.4 if d < 130 else 7.5 + 1.4 * min(1, (d - 130) / 60))
    # Wide under the cottages, narrow out to sea.
    pier(m, [at(0), at(62), at(118)], 23, across=5, lamps=0)
    pier(m, [at(118), at(180), at(252)], 6.4, lamps=3)
    with m.at(*shore, 7.4, math.degrees(math.atan2(way[1], way[0]))):
        def cottage(s):
            s.prism(rect(-3.3, 3.3, -2.7, 2.7), 0, 2.9, "white")
            s.gable(-3.3, 3.3, -2.7, 2.7, 2.9, 1.7, "shingle", "white", 0.45)
            with s.detail(1):
                for px in (-1.7, 1.7):
                    for f in (-1, 1):
                        s.box(px - 0.6, px + 0.6, min(2.7 * f, 2.76 * f), max(2.7 * f, 2.76 * f), 1.0, 2.1, "pane")
                        for q in (-0.95, 0.95):
                            s.box(px + q - 0.22, px + q + 0.22, min(2.7 * f, 2.78 * f), max(2.7 * f, 2.78 * f), 0.9, 2.2, "blue")
                s.box(-0.4, 0.4, 2.7, 2.77, 0, 2.1, "blue")
                s.rail([(-3.3, -4.2, 0), (3.3, -4.2, 0)], 0.9, "white", 1.4, 2)
        m.part("cottage", cottage)
    turn = math.degrees(math.atan2(way[1], way[0]))
    out = np.array([-way[1], way[0]])
    m.clear.append(np.array([shore + way * u + out * v for u, v in ((-2, -17), (132, -17), (132, 17), (-2, 17))]))  # the survey's cottages
    for k in range(12):
        for f in (-1, 1):
            p = shore + way * (12 + 8.9 * k) + out * 8.1 * f
            m.place("cottage", *p, 7.4, turn + (180 if f < 0 else 0))
            a = [p + way * u + out * v for u, v in ((-3.3, -2.7), (3.3, -2.7), (3.3, 2.7), (-3.3, 2.7))]
            m.solid(a, 7.4, 11)
    # The entrance building, seen end-on from Garnet Avenue.
    office = [shore - way * 9 + out * v + way * u for u, v in ((0, -10), (9, -10), (9, 10), (0, 10))]
    m.clear.append(np.array(office))
    g = min(city.ground(*p) for p in office)
    with m.at(*(shore - way * 9), max(g, 4.0), turn):
        for a, b in ((-10, -3.4), (3.4, 10)):
            m.prism(rect(0, 9, a, b), 0, 6.6, "white", "gravel")
        m.wall((0, 3.4), (0, -3.4), 0, 9.6, "white", [(0.6, 6.2, 0, 6.2, True)], None, 9.0)
        m.wall((9, -3.4), (9, 3.4), 0, 9.6, "white", [(0.6, 6.2, 0, 6.2, True)], None, 0.3)
        m.gable(-0.4, 9.4, -3.4, 3.4, 9.4, 2.4, "shingle", "white", 0.4)
        for y in (-6.7, 6.7):
            with m.at(0, y, 0):
                m.gable(-0.4, 9.4, -3.3, 3.3, 6.6, 1.8, "shingle", "white", 0.4)
        skyline.sign(m, "CRYSTAL PIER", (-0.35, 0, 7.2), 180, 1.3, "blue")
        m.solid(rect(0, 9, -10, 10), 0, 11)
    return m


def oceanbeach(city):
    """The Ocean Beach Municipal Pier (1966): 600 m of concrete with a T at its end."""
    m = Model("Ocean Beach Pier", near=4000)
    fork = (-3783.0, -2858.0, 8.4)
    pier(m, [(-3414, -3136, 6.0), (-3600, -2996, 6.9), fork], 6.2, "concrete", "concrete", 10, 2, "steel")
    pier(m, [fork, (-3769, -2803, 8.6)], 6.2, "concrete", "concrete", 10, 2, "steel")
    pier(m, [fork, (-3826, -2887, 8.6), (-3847, -2946, 8.6)], 6.2, "concrete", "concrete", 10, 2, "steel")
    a = math.degrees(math.atan2(273, -363))
    with m.at(-3682, -2924, 7.4, a):
        ring = rect(-17, 17, -5.6, 5.6)
        m.prism(ring, 0, 4.2, "shopwall", foot=0)
        m.hip(-17, 17, -5.6, 5.6, 4.2, 1.8, "blue", 0.9)
        for x in range(-15, 16, 6):
            for y in (-5, 5):
                m.beam((x, y, -10), (x, y, 0), 0.5, 0.5, "concrete")
        m.solid(ring, -1, 6)
    return m


def arena(city):
    """The Sports Arena (1966, now Pechanga Arena): an oval drum of concrete ribs."""
    ring = city.outline(558, -2291, 1.2)
    g = city.ground(558, -2291)
    m = Model("Pechanga Arena", clear=[ring], near=3000)
    c = np.array([561.0, -2289.0])
    t = np.radians(np.arange(0, 360, 6))
    # A rounded rectangle, 132 m by 104 m.
    oval = lambda r: ccw(np.column_stack([c[0] + (66 + r) * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** 0.72, c[1] + (52 + r) * np.sign(np.sin(t)) * np.abs(np.sin(t)) ** 0.72]))
    turn = math.radians(-8)
    spin = np.array([[math.cos(turn), math.sin(turn)], [-math.sin(turn), math.cos(turn)]])
    oval_ = lambda r: (oval(r) - c) @ spin + c
    m.prism(oval_(-4), g, g + 6, "shopglass", foot=g)
    m.prism(oval_(0), g + 6, g + 17, "sandwall", foot=g + 6)
    cornice(m, oval_(0), g + 16.4, 1.4, 1.6, "pale")
    m.loft([np.column_stack([oval_(0), np.full(60, g + 18)]), np.column_stack([oval_(-24), np.full(60, g + 21.4)])], "white", smooth=True)
    m.flat(oval_(-24), g + 21.4, "white")
    with m.detail(1):
        for p, q in zip(oval_(0), oval_(2.2)):
            m.beam((*q, g), (*p, g + 16.8), 0.6, 0.9, "pale")
        rng = np.random.default_rng(2)
        for _ in range(9):
            x, y = c + rng.uniform(-32, 32, 2) * (1, 0.6)
            m.box(x - 2, x + 2, y - 1.5, y + 1.5, g + 21.4, g + 23.2, "pale")
    skyline.sign(m, "ARENA", (*(c + [0, -54]), g + 9), -90, 3.6, "redlamp")
    m.solid(oval_(1), g, g + 21)
    return m


def immaculata(city):
    """The Church of the Immaculata (1959) at the University of San Diego: a blue tiled dome and a 43 m bell tower."""
    ring = city.outline(2571, -414, 0.5)
    m = Model("The Immaculata", clear=[ring, circle(10, 12, 2587, -446)], near=5000)
    g = city.ground(2571, -414)
    x, y = 2570.5, -403.0
    a, b = np.array([x, y]), np.array([2583.0, -452.0])
    long = np.linalg.norm(b - a)
    turn = math.degrees(math.atan2(*(b - a)[::-1]))
    with m.at(x, y, g, turn):
        for y0, y1, z in ((-7.5, 7.5, 14.5), (-13, -7.5, 7), (7.5, 13, 7)):
            nave = rect(6, long, y0, y1)
            m.prism(nave, -1, z, "oldcream" if z < 10 else "cream", foot=0)
            m.solid(nave, -1, z + 2)
        m.gable(6, long, -7.5, 7.5, 14.5, 3.2, "clay", "cream", 0.5)
        for f in (-1, 1):
            p, q = (6, 13.4 * f, 6.6), (long, 13.4 * f, 6.6)
            r, s = (long, 7.5 * f, 9.6), (6, 7.5 * f, 9.6)
            m.faces([[p, q, r, s][::f * -1]], "clay")
        for ring_ in (rect(-9, 9, -17, 17), rect(-17, 9, -8, 8)):  # transepts and apse
            m.prism(ring_, -1, 14.5, "cream", "gravel")
            cornice(m, ring_, 13.9, 0.4, 0.7)
            m.solid(ring_, -1, 15)
        with m.detail(1):
            for k in np.arange(10, long - 2, 5.2):
                for f in (-1, 1):
                    m.box(k - 0.7, k + 0.7, min(7.5 * f, 7.6 * f), max(7.5 * f, 7.6 * f), 10.4, 13.2, "pane")
        m.wall((long + 0.1, -7.5), (long + 0.1, 7.5), 0, 15.5, "cream", [(5, 10, 0, 7.4, True)], "bronze", 0.6)
        m.poly([(long + 0.15, 2.2 * math.cos(t), 11.4 + 2.2 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 16, endpoint=False)], "pane")
    m.lathe([(8.6, g + 14.5), (8.6, g + 19.4)], "cream", 24, x, y)
    with m.detail(1):
        for k in range(12):
            t = math.radians(30 * k)
            m.box(x + 8.7 * math.cos(t) - 0.6, x + 8.7 * math.cos(t) + 0.6, y + 8.7 * math.sin(t) - 0.6, y + 8.7 * math.sin(t) + 0.6, g + 15.4, g + 18.4, "pane")
    m.dome(8.8, 7.6, g + 19.4, "bluetile", 32, x, y)
    m.lathe([(1.5, g + 26.6), (1.5, g + 29), (1.9, g + 29.2), (0.1, g + 31)], "cream", 10, x, y)
    m.tube([(x, y, g + 31), (x, y, g + 33.4)], 0.1, "goldtile", 4)
    m.box(x - 0.7, x + 0.7, y - 0.08, y + 0.08, g + 32.3, g + 32.6, "goldtile")
    m.solid(circle(8, 10, x, y), g + 14, g + 27)
    with m.at(2590, -446, g, turn):  # the campanile
        m.prism(rect(-3.1, 3.1, -3.1, 3.1), -1, 27, "cream", foot=0)
        for h, d, z0 in ((6.4, 3.1, 27), (4.0, 2.1, 35)):
            cornice(m, rect(-d, d, -d, d), z0, 0.5, 0.6)
            box = rect(-d, d, -d, d)
            for p, q in zip(box, np.roll(box, -1, 0)):
                m.wall(p, q, z0 + 0.6, z0 + 0.6 + h, "cream", [(d * 0.5, d * 1.5, 0.6, h * 0.86, True)], None, 0.5)
            m.flat(box, z0 + 0.6 + h, "sand")
            finials(m, box, z0 + 0.6 + h, 6, 1.6)
        m.lathe([(1.7, 39.6), (1.7, 40.2), (1.1, 41.4), (0.1, 42)], "bluetile", 12)
        m.tube([(0, 0, 42), (0, 0, 44.2)], 0.08, "goldtile", 4)
        m.solid(rect(-3.1, 3.1, -3.1, 3.1), -1, 41)
    return m


TOWERS = {
    (-2074, -1230): ("Hyatt Regency Mission Bay", "hotelwhite", "podium", dict(balcony=3.2)),
    (-3749, 2693): ("Capri by the Sea", "resident", "podium", dict(balcony=2.9)),
}


def everything(city):
    for build in (skytower, dipper, manta, crystal, oceanbeach, arena, immaculata):
        yield build(city)
    for at, (name, facade, base, extra) in TOWERS.items():
        yield skyline.tower(city, at, name, facade, base, extra)
