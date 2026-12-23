"""Downtown's towers. Their outlines, setbacks and heights come from the survey (the lidar, or the map for newer ones);
the facades, balconies, crowns and roofs are modelled after the buildings."""
import math

import numpy as np
import shapely

from .civic import cornice, parapet, rect
from .kit import Model, area, ccw, circle, shrink

FONT = {"A": "010101111101101", "B": "110101110101110", "H": "101101111101101", "V": "101101101101010", "W": "101101101111101", "X": "101101010101101", "Y": "101101010010010", "C": "111100100100111", "D": "110101101101110", "E": "111100111100111", "F": "111100110100100", "G": "111100101101111",
        "I": "111010010010111", "K": "101101110101101", "L": "100100100100111", "M": "101111111101101", "N": "110101101101101", "O": "111101101101111", "P": "111101111100100",
        "Q": "111101101111001", "R": "110101110101101", "S": "111100111001111", "T": "111010010010010", "U": "101101101101111", "Z": "111001010100111", " ": "0" * 15}


def sign(m, text, at, turn, high, material):
    """Letters that stand on a roof or a wall, facing the way `turn` says, in degrees from east."""
    k = high / 5
    with m.at(*at, turn + 90):
        wide = (4 * len(text) - 1) * k
        for i, letter in enumerate(text):
            for j, on in enumerate(FONT[letter]):
                if on == "1":
                    x, z = (4 * i + j % 3) * k - wide / 2, (4 - j // 3) * k
                    m.box(x, x + k * 0.98, -0.15, 0.15, z, z + k * 0.98, material)


def merge(parts):
    """The survey lists some parts twice, once for the building and once for a part of it. Keep the taller of two alike,
    down to the foot of the lower one, and leave out steps too thin to see. What is left stands on the rest or on the ground."""
    kept = []
    for ring, z0, z1 in sorted(parts, key=lambda p: -p[2]):
        c, a = ring.mean(0), area(ccw(ring))
        for i, (r, low, high) in enumerate(kept):
            if abs(a - area(r)) < 0.12 * max(a, area(r)) and np.hypot(*(c - r.mean(0))) < 4:
                kept[i] = (r, min(low, z0), high)
                break
        else:
            kept.append((ccw(ring), z0, z1))
    foot = min((z0 for _, z0, _ in kept), default=0)
    kept = [part for part in kept if part[2] - part[1] >= 2.5]
    shapes = [shapely.make_valid(shapely.Polygon(r)) for r, _, _ in kept]
    for i, (ring, z0, z1) in sorted(enumerate(kept), key=lambda p: p[1][1]):
        under = [min(kept[j][2], z0) for j, other in enumerate(shapes) if j != i and kept[j][1] < z0 - 0.1
                 and shapely.intersection(shapes[i], other).area > 0.35 * shapes[i].area]
        kept[i] = (ring, max(under, default=foot), z1)
    return kept


def heart(ring):
    """The middle of a roof, and how far it is from there to the edge. On an L or a U that is the widest spot of an arm, as
    their middle lies over the yard."""
    shape = shapely.make_valid(shapely.Polygon(ring))
    spot = shapely.Point(ring.mean(0))
    deepest = shapely.maximum_inscribed_circle(shape, tolerance=0.5)  # a line from its middle to the edge
    if not shape.contains(spot) or shape.boundary.distance(spot) < 0.6 * deepest.length:
        spot = shapely.Point(deepest.coords[0])
    return np.array(spot.coords[0]), shape.boundary.distance(spot)


def inner(ring, share):
    """A smaller outline of the same shape round the middle of a roof, or a square where that shape would hang over the edge."""
    c, room = heart(ring)
    core = c + (ring - ring.mean(0)) * share
    if shapely.make_valid(shapely.Polygon(ring)).buffer(-0.5).contains(shapely.Polygon(core)):
        return core
    _, _, ahead, out, _ = max(edges(ring, 0), key=lambda e: e[4])
    return ccw(np.array([c + (ahead * i + out * j) * min(room * 0.68, math.sqrt(area(ring)) * share / 2) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))


def edges(ring, least):
    for a, b in zip(ring, np.roll(ring, -1, 0)):
        length = np.linalg.norm(b - a)
        if length >= least:
            ahead = (b - a) / length
            yield a, b, ahead, np.array([ahead[1], -ahead[0]]), length


def fins(m, ring, z0, z1, every, deep, material, wide=0.22):
    """Upright ribs on every long wall."""
    with m.detail(1):
        for a, b, ahead, out, length in edges(ring, 4):
            n = max(1, round(length / every))
            for k in range(n + 1):
                p = a + ahead * length * k / n
                q = [p - ahead * wide / 2, p + ahead * wide / 2, p + ahead * wide / 2 + out * deep, p - ahead * wide / 2 + out * deep]
                m.faces([[(*q[3], z0), (*q[2], z0), (*q[2], z1), (*q[3], z1)], [(*q[0], z0), (*q[3], z0), (*q[3], z1), (*q[0], z1)], [(*q[2], z0), (*q[1], z0), (*q[1], z1), (*q[2], z1)]], material)


def bands(m, ring, z0, z1, every, out, high, material):
    """A ledge round the building at every so many metres."""
    with m.detail(1):
        big = shrink(ring, -out)
        n = len(big)
        for z in np.arange(z0 + every, z1 - 0.5, every):
            low, up = np.column_stack([big, np.full(n, z - high)]), np.column_stack([big, np.full(n, z)])
            m.loft([low, up], material)
            inner = np.column_stack([ring, np.full(n, z)])
            m.faces(np.stack([up, np.roll(up, -1, 0), np.roll(inner, -1, 0), inner], 1), material)


def balconies(m, ring, z0, z1, floor, material="pale", deep=1.7, share=0.42, least=9.0, rail="railglass"):
    """Slabs with glass rails along part of every long wall, floor by floor."""
    with m.detail(1):
        for a, b, ahead, out, length in edges(ring, least):
            for f in ((0.06, 0.06 + share / 2), (0.94 - share / 2, 0.94)):
                p, q = a + ahead * length * f[0], a + ahead * length * f[1]
                r, s = q + out * deep, p + out * deep
                for z in np.arange(z0 + floor, z1 - 1, floor):
                    m.faces([[(*p, z), (*s, z), (*r, z), (*q, z)][::1], [(*p, z - 0.22), (*q, z - 0.22), (*r, z - 0.22), (*s, z - 0.22)], [(*s, z - 0.22), (*r, z - 0.22), (*r, z), (*s, z)]], material)
                    m.faces([[(*s, z), (*r, z), (*r, z + 1.05), (*s, z + 1.05)], [(*p, z), (*s, z), (*s, z + 1.05), (*p, z + 1.05)], [(*r, z), (*q, z), (*q, z + 1.05), (*r, z + 1.05)]], rail)


def plant(m, ring, z, rng, material="pale"):
    """The machine rooms on a flat roof."""
    size = math.sqrt(area(ring))
    if size < 12:
        return
    core = inner(ring, 0.42)
    c, room = heart(ring)
    high = rng.uniform(3.2, 5.0)
    m.prism(core, z, z + high, "louvre", "gravel", foot=z)
    with m.detail(1):
        for _ in range(4):
            p = c + rng.uniform(-0.6, 0.6, 2) * room
            w, d, h = rng.uniform(1.2, 2.6), rng.uniform(1.2, 2.6), rng.uniform(1.2, 2.4)
            m.box(p[0] - w, p[0] + w, p[1] - d, p[1] + d, z, z + h, material)
        for k in range(2):
            p = c + rng.uniform(-0.2, 0.2, 2) * room
            m.tube([(*p, z), (*p, z + high + rng.uniform(4, 8))], 0.07, "steel", 4)


# x, y: (name, facade, podium facade, and what makes it up)
TOWERS = {
    (-558, 101): ("Manchester Grand Hyatt", "hotelwhite", "podium", dict(bands=(16, "pale"), crown="steps")),
    (-655, 171): ("Manchester Grand Hyatt's lifts", "hotelwhite", "podium", dict()),
    (-656, 716): ("Koll Center's lifts", "silverglass", "podium", dict()),
    (1048, 117): ("Pinnacle on the Park", "resident", "podium", dict(balcony=3.1)),
    (1032, 144): ("Spire", "resident", "podium", dict(balcony=3.1)),
    (-706, 678): ("Electra", "bluegreen", "brickwall", dict(balcony=3.2, crown="frame")),
    (-804, 687): ("Pacific Gate", "palegate", "shopglass", dict(bands=(3.3, "white"), crown="frame")),
    (471, 785): ("800 Broadway", "resident2", "podium", dict(balcony=3.0)),
    (-551, 1067): ("Columbia and A Tower", "bluegreen", "podium", dict(balcony=3.1)),
    (388, 1015): ("Symphony Towers", "rosegranite", "podium", dict(fins=(6.0, "rose"), crown="notched")),
    (-295, 247): ("Pinnacle Museum Tower", "resident", "podium", dict(balcony=3.0, crown="drum")),
    (549, 1043): ("Vantage Pointe", "tanresident", "podium", dict(balcony=2.9)),
    (-708, 1158): ("Savina", "bluegreen", "podium", dict(balcony=3.2, crown="frame")),
    (649, -243): ("Park 12", "resident2", "podium", dict(balcony=3.0)),
    (473, 950): ("Andia", "resident", "podium", dict(balcony=3.0)),
    (-803, 940): ("The Grande South", "granderose", "podium", dict(balcony=3.1, crown="drum")),
    (-802, 1025): ("The Grande North", "granderose", "podium", dict(balcony=3.1, crown="drum")),
    (-301, 1251): ("Simone", "resident2", "podium", dict(balcony=3.0)),
    (-380, 927): ("San Diego Central Courthouse", "courtglass", "courtstone", dict(fins=(3.0, "white"), crown="visor")),
    (211, 1022): ("Union Bank of California Building", "darkglass", "podium", dict(fins=(3.0, "dark"))),
    (-802, 1136): ("Bosa tower", "bluegreen", "podium", dict(balcony=3.1)),
    (309, -222): ("Omni San Diego", "hotelwhite", "podium", dict(bands=(9.3, "pale"))),
    (-289, 482): ("Meridian", "tanresident", "podium", dict(balcony=3.0)),
    (342, -650): ("Hilton Bayfront", "bayblue", "podium", dict(bands=(3.4, "white"), crown="frame")),
    (-711, 1063): ("Sapphire Tower", "sapphire", "podium", dict(balcony=3.1, crown="frame")),
    (718, 349): ("Park and Market", "resident2", "podium", dict(balcony=3.0)),
    (-465, 1040): ("First National Bank Center", "silverglass", "podium", dict(bands=(3.9, "silver"), crown="notched")),
    (126, 936): ("Wells Fargo Plaza", "rosegranite", "podium", dict(fins=(4.4, "rose"), crown="hipped")),
    (-111, 793): ("Tower 180", "bronzeglass", "podium", dict(fins=(1.6, "dark"))),
    (385, 951): ("Imperial Bank Tower", "greytower", "podium", dict(bands=(4.0, "pale"))),
    (473, 247): ("The Mark", "resident", "podium", dict(balcony=3.0, crown="frame")),
    (-388, 681): ("Carter-Keep Federal Courthouse", "clearoffice", "courtstone", dict(fins=(1.5, "terracotta"), crown="frame")),
    (306, 1019): ("Sheraton tower", "hotelwhite", "podium", dict(bands=(6.2, "pale"))),
    (-720, 345): ("Park Place", "tanresident", "podium", dict(balcony=3.0, crown="drum")),
    (214, 959): ("Golden Eagle Plaza", "goldglass", "podium", dict(crown="hipped")),
    (719, 691): ("11th and Broadway", "resident2", "podium", dict(balcony=2.9)),
    (711, 726): ("Pinnacle Tower II", "resident2", "podium", dict(balcony=2.9)),
    (737, 669): ("Pinnacle Tower I", "resident2", "podium", dict(balcony=2.9)),
    (-49, 703): ("NBC Building", "bronzeglass", "podium", dict(bands=(4.0, "sand"))),
    (-625, 710): ("Advanced Equities Plaza", "silverglass", "podium", dict(bands=(4.0, "silver"), crown="notched")),
    (-212, 680): ("AT&T Building", "blankwall", "podium", dict(fins=(5.5, "pale"))),
    (-912, 576): ("RaDD tower", "clearoffice", "shopglass", dict(bands=(4.6, "white"))),
    (-129, 1152): ("101 Ash", "blackglass", "podium", dict(fins=(1.5, "black"))),
    (388, 1083): ("Marriott Vacation Club", "hotelwhite", "podium", dict(bands=(3.0, "pale"))),
    (-648, 1273): ("Allegro Towers", "tanresident", "podium", dict(balcony=2.9)),
    (454, 1049): ("The Rey", "resident", "podium", dict(balcony=3.0)),
    (125, 1071): ("Bank of America Building", "stonetower", "podium", dict(fins=(3.4, "stone"))),
    (-544, 684): ("Koll Center", "silverglass", "podium", dict(bands=(4.0, "pale"), crown="hipped")),
    (376, 721): ("707 Broadway", "greytower", "podium", dict(bands=(4.4, "pale"))),
    (-549, 917): ("Corporate Center", "blackglass", "podium", dict(bands=(4.0, "dark"))),
    (-51, 1026): ("Civic Center Plaza", "stonetower", "podium", dict(fins=(3.0, "stone"))),
    (548, 1266): ("Aria", "resident", "podium", dict(balcony=3.0)),
    (-382, 557): ("Metropolitan Correctional Center", "slitwall", "slitwall", dict()),
    (626, 3): ("Icon", "resident2", "podium", dict(balcony=3.0)),
    (-616, 1038): ("Treo", "tanresident", "podium", dict(balcony=2.9)),
    (566, 249): ("Strata", "resident2", "podium", dict(balcony=2.9)),
    (-533, 1250): ("Luma", "resident2", "podium", dict(balcony=2.9)),
    (199, 813): ("Alma", "hotelwhite", "podium", dict(bands=(3.2, "pale"))),
    (-44, 833): ("Westgate Hotel", "stonetower", "podium", dict(bands=(3.4, "cream"), crown="hipped")),
    (388, -28): ("The Legend", "resident", "podium", dict(balcony=3.0)),
    (-197, 902): ("Chamber Building", "greytower", "podium", dict(fins=(3.0, "pale"))),
    (302, 254): ("Alta", "resident2", "podium", dict(balcony=3.0)),
    (-224, 1143): ("110 Plaza", "bronzeglass", "podium", dict(bands=(4.0, "sand"))),
    (817, -16): ("K1", "resident2", "podium", dict(balcony=2.9)),
    (-193, 200): ("Horizons South", "granderose", "podium", dict(balcony=3.0, crown="drum")),
    (-226, 246): ("Horizons North", "granderose", "podium", dict(balcony=3.0, crown="drum")),
    (-707, 1302): ("Ariel Suites", "resident", "podium", dict(balcony=3.1)),
    (640, 1015): ("Ten Fifty B", "resident2", "podium", dict(balcony=2.9)),
    (453, 1192): ("Cortez Blu", "bluegreen", "podium", dict(balcony=2.9)),
    (25, 1152): ("Stanza", "resident2", "podium", dict(balcony=2.9)),
    (-381, 1362): ("La Vita", "tanresident", "podium", dict(balcony=2.9)),
    (-148, 1359): ("Ancora", "resident", "podium", dict(balcony=2.9)),
    (-918, 464): ("Navy headquarters", "stonetower", "podium", dict(fins=(3.0, "stone"))),
    (299, 730): ("John D. Spreckels Building", "oldstone", "oldstone", dict(cornices=True)),
    (-381, 805): ("Hall of Justice", "stonetower", "podium", dict(fins=(4.0, "stone"))),
    (470, 1378): ("Discovery at Cortez Hill", "tanresident", "podium", dict(balcony=2.9)),
    (-922, 823): ("InterContinental", "bayblue", "shopglass", dict(bands=(3.3, "white"))),
}


def crown(m, kind, ring, z, wall):
    """What stands on the tallest part."""
    c = ring.mean(0)
    size = math.sqrt(area(ring))
    if kind == "frame":  # the glass carried up past the roof as a screen, under a white rim
        m.prism(shrink(ring, 0.4), z, z + 6.4, wall, foot=z)
        big = shrink(ring, -1.0)
        hole = shrink(ring, min(4.0, size * 0.16))
        m.loft([np.column_stack([big, np.full(len(big), z + 6.2)]), np.column_stack([big, np.full(len(big), z + 7.0)])], "white")
        for h, order in ((z + 7.0, 1), (z + 6.2, -1)):
            m.faces([[(*a, h), (*b, h), (*d, h), (*e, h)][::order] for a, b, d, e in zip(big, np.roll(big, -1, 0), np.roll(hole, -1, 0), hole)], "white")
        return 7
    if kind == "steps":
        for k in range(3):
            step = inner(ring, 0.78 - 0.2 * k)
            m.prism(step, z + 3.4 * k, z + 3.4 * (k + 1), wall, "gravel", foot=z)
            cornice(m, step, z + 3.4 * (k + 1) - 0.4, 0.3, 0.5, "lamp")
        return 11
    if kind == "notched":
        step = inner(ring, 0.72)
        m.prism(step, z, z + 8.5, wall, "gravel", foot=z)
        step = inner(ring, 0.42)
        m.prism(step, z + 8.5, z + 13, "louvre", "gravel", foot=z)
        return 13
    if kind == "drum":
        c, room = heart(ring)
        r = min(size * 0.3, room - 1.4)
        m.lathe([(r, z), (r, z + 6.5)], "clearglass", 24, *c, foot=z)
        m.lathe([(r + 1.2, z + 6.5), (r + 1.2, z + 7.2)], "white", 24, *c)
        m.flat(circle(r + 1.2, 24, *c), z + 7.2, "white")
        m.flat(circle(r + 1.2, 24, *c), z + 6.5, "white", down=True)
        return 7
    if kind == "hipped":
        peak = c + (ring - c) * 0.16
        m.loft([np.column_stack([shrink(ring, 0.6), np.full(len(ring), z + 0.4)]), np.column_stack([peak, np.full(len(peak), z + size * 0.32)])], "copperglass")
        m.flat(peak, z + size * 0.32, "steel")
        return size * 0.32
    if kind == "visor":  # the courthouse's great soffit, reaching out over the street, lit from below
        big = shrink(ring, -7.5)
        m.prism(big, z + 5.0, z + 7.6, "white", "gravel", "soffit")
        m.prism(shrink(ring, 1.5), z, z + 5.0, "clearglass", foot=z)
        m.solid(big, z + 5.0, z + 7.6)
        return 7.6
    return 0


def tower(city, at, name, facade, base, extra):
    parts = merge(city.parts(*at))
    if not parts:
        return None
    m = Model(name, clear=[ring for ring, _, _ in parts], near=2600)
    rng = np.random.default_rng(int(abs(at[0] * 7 + at[1])))
    g = min(z0 for _, z0, _ in parts)
    top = max(z1 for _, _, z1 in parts)
    for ring, z0, z1 in parts:
        low = z1 - g < 32 and top - g > 60  # the podium
        wall = base if low else facade
        m.prism(ring, z0, z1, wall, "gravel", foot=g)
        parapet(m, ring, z1, 1.1, "pale" if low else m_trim(facade))
        m.solid(ring, z0, z1 + 1)
        if low:
            if z1 - z0 > 9:
                cornice(m, ring, z1 - 0.8, 0.3, 0.6, "pale")
            continue
        start = max(z0, g + 5)
        if "fins" in extra:
            fins(m, ring, start, z1 + 1, extra["fins"][0], 0.45, extra["fins"][1])
        if "bands" in extra:
            bands(m, ring, start, z1, extra["bands"][0], 0.35, 0.55, extra["bands"][1])
        if "balcony" in extra:
            balconies(m, ring, start, z1, extra["balcony"])
        if "cornices" in extra:
            cornice(m, ring, z1 - 1.6, 1.3, 1.4, "stone")
            cornice(m, ring, g + 9, 0.5, 0.7, "stone")
        if z1 > top - 6 and extra.get("crown"):
            up = crown(m, extra["crown"], ring, z1, facade)
            m.solid(inner(ring, 0.6), z1, z1 + up)
        elif area(ring) > 250:
            plant(m, ring, z1, rng)
        if z1 - g > 100:
            with m.detail(1):
                c, _ = heart(ring)
                m.tube([(*c, z1), (*c, z1 + 9)], 0.1, "steel", 4)
                m.lathe([(0.15, z1 + 9), (0.3, z1 + 9.3), (0.15, z1 + 9.7)], "redlamp", 6, *c)
    return m


def m_trim(facade):
    return {"blackglass": "black", "darkglass": "dark", "bronzeglass": "dark", "rosegranite": "rose", "granderose": "rose", "tanresident": "sand", "stonetower": "stone", "oldstone": "stone"}.get(facade, "pale")


def america(city):
    """One America Plaza (1991, 152 m): notched corners under the faceted crown that gave it the name of the screwdriver,
    and the glass crescent over the trolley at its foot."""
    x, y = -639, 800
    g = city.ground(x, y)
    m = Model("One America Plaza", clear=[city.outline(-631, 828, 0.5), rect(-665, -603, 777, 881)], near=4000)
    half = 20.5
    notch = lambda h, n: np.array([(h - n, -h), (h - n, -h + n), (h, -h + n), (h, h - n), (h - n, h - n), (h - n, h), (-h + n, h), (-h + n, h - n), (-h, h - n), (-h, -h + n), (-h + n, -h + n), (-h + n, -h)], float)
    with m.at(x, y, g):
        m.prism(notch(half + 2.5, 5), 0, 18, "podium", "gravel", foot=0)
        for z0, z1, n in ((18, 78, 3.2), (78, 100, 5.4), (100, 116, 7.6)):
            ring = notch(half, n)
            m.prism(ring, z0, z1, "americaglass", "pale", foot=0)
            fins(m, ring, z0, z1, 6.2, 0.35, "pale", 0.8)
            m.solid(ring, z0, z1)
        # The crown: four curved glass leaves that fold in to a point, with bright ridges between them.
        profile = [(0.0, 1.0), (0.2, 0.93), (0.4, 0.8), (0.6, 0.6), (0.8, 0.34), (1.0, 0.03)]
        for k in range(4):
            a = math.radians(90 * k)
            u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
            rows = []
            for f, r in profile:
                z = 116 + 36 * f
                out, wide = half * 0.98 * r, (half - 7.6) * (1 - 0.92 * f)
                rows.append([(*(u * out - v * wide), z), (*(u * out + v * wide), z)])
            m.faces([[p[0], p[1], q[1], q[0]] for p, q in zip(rows, rows[1:])], "americaglass")
            b = math.radians(90 * k + 45)
            w = np.array([math.cos(b), math.sin(b)])
            deep = [(*(w * ((half - 7.0) * 1.12 * (1 - f) + 0.2)), 116 + 34 * f) for f, _ in profile]
            nxt = np.array([math.cos(a + math.pi / 2), math.sin(a + math.pi / 2)])
            other = [(*(nxt * half * 0.98 * r + u * (half - 7.6) * (1 - 0.92 * f)), 116 + 36 * f) for f, r in profile]
            m.faces([[rows[i][1], deep[i], deep[i + 1], rows[i + 1][1]] for i in range(5)], "silverglass")
            m.faces([[deep[i], other[i], other[i + 1], deep[i + 1]] for i in range(5)], "silverglass")
            for line in ([r[0] for r in rows], [r[1] for r in rows]):
                m.tube(line, 0.32, "lamp", 6)
        m.tube([(0, 0, 150), (0, 0, 156)], [0.3, 0.08], "steel", 6)
        m.solid(circle(15, 8), 116, 134)
        m.solid(circle(7, 8), 134, 152)
    # The crescent: a curved glass roof over the platforms.
    t = np.radians(np.linspace(92, 208, 20))
    c, r0, r1 = np.array([-606.0, 828.0]), 36.0, 51.0
    z = lambda f: g + 10.5 + 4.5 * math.sin(math.pi * f)
    for i in range(5):
        f0, f1 = i / 5, (i + 1) / 5
        ring = lambda f: np.array([(*(c + (r0 + (r1 - r0) * f) * np.array([math.cos(a) * 1.02, math.sin(a)])), z(f)) for a in t])
        p, q = ring(f0), ring(f1)
        m.faces(np.stack([p[:-1], q[:-1], q[1:], p[1:]], 1), "railglass")
    for a in t[::2]:
        line = [(*(c + (r0 + (r1 - r0) * f) * np.array([math.cos(a) * 1.02, math.sin(a)])), z(f) - 0.2) for f in np.linspace(0, 1, 6)]
        m.tube(line, 0.2, "steel", 6)
        m.beam((*line[0][:2], g), line[0], 0.4, 0.4, "steel")
    m.prism([(-642, 822), (-606, 822), (-604, 864), (-622, 862), (-634, 850)], g, g + 11, "shopglass", "gravel", foot=g)
    m.prism(rect(-662, -648, 830, 864), g, g + 9, "podium", "gravel", foot=g)
    m.solid([(-642, 822), (-606, 822), (-604, 878), (-622, 876), (-645, 850)], g, g + 14)
    return m


def emerald(city):
    """Emerald Plaza (1990): eight hexagonal towers of green glass in steps, each edged in green light."""
    cells = [(-478.5, 842), (-456.5, 844), (-486.5, 826), (-467, 827), (-446, 827), (-483, 792), (-463, 791.5), (-443, 791.5)]
    g = city.ground(-465, 816)
    m = Model("Emerald Plaza", clear=[city.outline(-464, 816, 0.5), rect(-494, -433, 776, 856)], near=3500)
    m.prism(rect(-493, -434, 777, 855), g, g + 15, "podium", "gravel", foot=g)
    parapet(m, rect(-493, -434, 777, 855), g + 15)
    m.solid(rect(-493, -434, 777, 855), g, g + 16)
    seen = [city.top(x, y, 2) for x, y in cells]
    spare = (112, 134, 84, 122, 104, 78, 92, 86)
    for (x, y), z, usual in zip(cells, seen, spare):
        high = max(62.0, min(136.0, z - g)) if z else usual
        ring = circle(11.8, 6, x, y, 30, 390)
        m.prism(ring, g + 15, g + high, "emeraldglass", "gravel", foot=g)
        fins(m, ring, g + 15, g + high, 12, 0.5, "pale", 1.1)
        inner = circle(8.6, 6, x, y, 30, 390)
        m.prism(inner, g + high, g + high + 6.5, "emeraldglass", "steel", foot=g)
        for r, up in ((11.9, 0.1), (8.7, 6.5)):
            edge = [(*p, g + high + up) for p in circle(r, 6, x, y, 30, 390)]
            m.tube(edge + edge[:1], 0.3, "greenlamp", 6)
        m.solid(ring, g + 15, g + high + 6)
    m.faces([[(-476, 777.5, g + 15.15), (-452, 777.5, g + 15.15), (-452, 782, g + 15.15), (-476, 782, g + 15.15)]], "pool")
    return m


def harborclub(city):
    """The Harbor Club (1992): twin 41-storey towers with pointed, glazed tops."""
    parts = merge(city.parts(-51, 8))
    m = Model("Harbor Club", clear=[r for r, _, _ in parts], near=3500)
    g = min(z0 for _, z0, _ in parts)
    for ring, z0, z1 in parts:
        if z1 - g < 40:
            m.prism(ring, z0, z1, "podium", "gravel", foot=g)
            parapet(m, ring, z1)
            m.solid(ring, z0, z1)
            continue
        roof = z1 - 14
        m.prism(ring, z0, roof, "granderose", "gravel", foot=g)
        balconies(m, ring, max(z0, g + 18), roof, 3.05, "white", 1.8, 0.5, 7)
        c = ring.mean(0)
        for k, f in enumerate((0.8, 0.6, 0.4)):
            step = c + (ring - c) * f
            m.prism(step, roof + 4.4 * k, roof + 4.4 * (k + 1), "clearglass", "steel", foot=g)
            cornice(m, step, roof + 4.4 * (k + 1) - 0.4, 0.4, 0.5, "white")
        last = c + (ring - c) * 0.38
        m.loft([np.column_stack([last, np.full(len(last), roof + 13.2)]), np.column_stack([c + (last - c) * 0.05, np.full(len(last), roof + 23)])], "bluegreen")
        m.tube([(*c, roof + 22), (*c, roof + 30)], 0.12, "steel", 5)
        m.solid(ring, z0, roof)
        m.solid(c + (ring - c) * 0.6, roof, roof + 16)
    return m


def marquis(city):
    """The Marriott Marquis: two mirrored towers, each a sail in plan, over the marina."""
    g = 4.0
    m = Model("Marriott Marquis", clear=[city.outline(-314, -82, 0.5)], near=3500)
    t = np.linspace(0, 1, 17)

    def sail(a, b, bow_out, bow_in):
        """Two arcs between a and b."""
        a, b = np.array(a, float), np.array(b, float)
        n = np.array([(b - a)[1], -(b - a)[0]]) / np.linalg.norm(b - a)
        side = lambda bow: a + np.outer(t, b - a) + np.outer(4 * t * (1 - t) * bow, n)
        return np.concatenate([side(bow_out), side(-bow_in)[::-1][1:-1]])
    for a, b, one, two in (((-395, -78), (-324, -49), 9, 17), ((-287, -163), (-293, -72), 26, -4)):
        ring = ccw(sail(a, b, one, two))
        m.prism(ring, g, g + 76, "mirror", "gravel", smooth=True, foot=g)
        bands(m, ring, g + 6, g + 76, 3.05, 0.25, 0.8, "sandpale")
        parapet(m, ring, g + 76, 1.6, "sandpale", 0.6)
        c = ring.mean(0)
        m.prism(inner(ring, 0.55), g + 76, g + 80, "louvre", "gravel", foot=g)
        m.solid(ring, g, g + 78)
    hall = city.outline(-400, 20, 0.6)
    if area(hall) > 1500:
        m.clear.append(hall)
        m.prism(hall, g, g + 17, "hallwall", "photo", foot=g)
        parapet(m, hall, g + 17)
        m.solid(hall, g, g + 18)
    low = [(-452, -14), (-438, -24), (-433, -46), (-425, -52), (-398, -74), (-324, -50), (-296, -72), (-290, -58), (-322, -12), (-330, -14), (-350, -22)]
    m.prism(low, g, g + 13, "podium", "photo", foot=g)
    m.solid(low, g, g + 13)
    drum = circle(23, 24, -354, -130)
    m.prism(drum, g, g + 6.5, "shopglass", "pale", foot=g)
    m.lathe([(9.5, g + 6.5), (9.5, g + 9), (0.2, g + 12)], "railglass", 24, -354, -130)
    m.solid(drum, g, g + 9)
    return m


def cortez(city):
    """El Cortez (1927): the old hotel on the hill, with its ornate crown and the red sign on the roof."""
    parts = merge(city.parts(383, 1280))
    m = Model("El Cortez", clear=[r for r, _, _ in parts], near=3500)
    g = min(z0 for _, z0, _ in parts)
    for ring, z0, z1 in parts:
        if z1 - z0 < 2.5:
            continue
        m.prism(ring, z0, z1, "oldcream", "gravel", foot=g)
        parapet(m, ring, z1, 1.0, "cream")
        cornice(m, ring, z1 - 0.9, 0.5, 0.7, "cream")
        m.solid(ring, z0, z1)
        with m.detail(1):
            if z1 - g > 40:
                for a, b, ahead, out, length in edges(ring, 5):
                    for k in range(int(length // 3.2)):
                        p = a + ahead * (1.6 + 3.2 * k) + out * 0.15
                        m.lathe([(0.35, z1 + 1), (0.5, z1 + 1.4), (0.05, z1 + 2.8)], "cream", 6, *p)
    ring, _, z = max(parts, key=lambda p: p[2])
    c = ring.mean(0)
    for turn in (-90, 90):
        a = math.radians(turn)
        spot = c + np.array([math.cos(a), math.sin(a)]) * 3
        for k in range(-4, 5):  # its frame, from the highest roof under each post
            x, y = spot[0] + 3.4 * k, spot[1]
            foot = max((z1 for r, _, z1 in parts if shapely.Polygon(r).covers(shapely.Point(x, y))), default=z)
            m.beam((x, y, foot), (x, y, z + 5), 0.15, 0.15, "dark")
        sign(m, "EL CORTEZ", (*spot, z + 4.6), turn, 4.6, "redlamp")
    m.tube([(*c, z), (*c, z + 24)], [0.3, 0.1], "steel", 6)
    return m


def clocktower(city):
    """The MTS building's clock tower at 12th and Imperial, 64 m."""
    x, y = 776, -321
    g = city.ground(x, y)
    m = Model("MTS clock tower", clear=[rect(x - 7, x + 7, y - 7, y + 7)], near=2500)
    with m.at(x, y, g):
        m.prism(rect(-4.2, 4.2, -4.2, 4.2), 0, 46, "slitwall", foot=0)
        m.prism(rect(-4.8, 4.8, -4.8, 4.8), 46, 56, "sand", "gravel", "sand")
        for k in range(4):
            with m.at(0, 0, 51, 90 * k):
                m.poly([(4.85, y0, z0) for y0, z0 in circle(3.6, 24)], "lampglass")
                with m.detail(1):
                    m.beam((4.95, 0, 0), (4.95, 1.6, 1.8), 0.1, 0.35, "black")
                    m.beam((4.95, 0, 0), (4.95, -0.3, 3.0), 0.1, 0.25, "black")
                    for h in range(12):
                        a = math.radians(30 * h)
                        m.box(4.86, 4.95, 3.1 * math.cos(a) - 0.15, 3.1 * math.cos(a) + 0.15, 3.1 * math.sin(a) - 0.15, 3.1 * math.sin(a) + 0.15, "black")
        m.loft([np.column_stack([rect(-5.2, 5.2, -5.2, 5.2), np.full(4, 56)]), np.column_stack([rect(-0.2, 0.2, -0.2, 0.2), np.full(4, 64)])], "copper")
        m.solid(rect(-4.8, 4.8, -4.8, 4.8), 0, 62)
    return m


def gaslamp(city):
    """The Gaslamp Quarter arch over Fifth Avenue."""
    x, y = 205, -87
    g = city.ground(x, y)
    m = Model("Gaslamp Quarter sign", near=900)
    with m.at(x, y, g):
        for f in (-1, 1):
            m.box(8.4 * f - 0.6, 8.4 * f + 0.6, -0.6, 0.6, 0, 1.4, "brick")
            m.tube([(8.4 * f, 0, 1.4), (8.4 * f, 0, 6.6)], 0.18, "black", 8)
            m.lathe([(0.1, 6.6), (0.4, 7.0), (0.35, 7.6), (0.05, 8.0)], "lamp", 8, 8.4 * f, 0)
        arch = [(8.4 * math.cos(a), 0, 6.0 + 2.6 * math.sin(a)) for a in np.linspace(math.pi, 0, 15)]
        m.tube(arch, 0.14, "black", 6)
        m.box(-7.2, 7.2, -0.12, 0.12, 5.6, 7.0, "navyblue")
        for turn in (-90, 90):
            sign(m, "GASLAMP QUARTER", (0, 0.2 * math.sin(math.radians(turn)), 5.95), turn, 0.8, "lamp")
        sign(m, "SAN DIEGO", (0, -0.1, 7.3), -90, 0.6, "lamp")
    return m


def everything(city):
    yield america(city)
    yield emerald(city)
    yield harborclub(city)
    yield marquis(city)
    yield cortez(city)
    yield clocktower(city)
    yield gaslamp(city)
    for at, (name, facade, base, extra) in TOWERS.items():
        m = tower(city, at, name, facade, base, extra)
        if m:
            yield m
