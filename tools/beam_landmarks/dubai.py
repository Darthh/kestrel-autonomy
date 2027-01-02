"""Dubai's best-known buildings and those of its neighbours, modelled after photos on the map's outlines and at published heights, and the looks that
hormuz.py gives every other tower: which of them stands in which district follows photos of it too."""
import math

import numpy as np
import shapely
import shapely.affinity

from . import kit, skyline, wide
from .civic import cornice, parapet, rect
from .florida import smallest
from .kit import Model, area, ccw, circle, shrink, turned
from .pieces import box_of, fine, halves

G, W, P = kit.GLASS, kit.WINDOWS, kit.PAINT
kit.MATERIALS.update({
    "khalifaglass": (160, 176, 192, G, 1.3, 3.2, 0.9, 0.74), "khalifasteel": (196, 204, 212, kit.GLOSS), "arabglass": (66, 126, 150, G, 2.0, 3.6, 0.95, 0.8), "sailrib": (208, 206, 198, P),
    "jbhglass": (52, 100, 138, G, 3.2, 3.5, 0.96, 0.8), "palmwall": (228, 196, 162, W, 3.3, 3.4, 0.5, 0.56), "palmpink": (208, 138, 112, P), "palmroof": (176, 100, 76, kit.TILES, 0.5), "turquoise": (72, 156, 150, kit.GLOSS),
    "royalslab": (230, 224, 212, P), "royalglass": (62, 78, 88, G, 3.0, 3.6, 0.95, 0.86), "framegold": (226, 184, 96, W, 1.3, 1.3, 0.34, 0.34), "emwhite": (222, 226, 228, W, 60.0, 3.9, 0.99, 0.48), "emglass": (70, 104, 128, G, 1.6, 3.9, 0.95, 0.9),
    "azure": (70, 122, 170, G, 1.6, 3.5, 0.94, 0.76), "lagoon": (62, 134, 142, G, 1.6, 3.5, 0.94, 0.76), "smoke": (88, 102, 114, G, 1.6, 3.6, 0.94, 0.78), "tintbronze": (132, 100, 72, G, 1.6, 3.5, 0.94, 0.74), "seagreen": (82, 136, 118, G, 1.7, 3.4, 0.93, 0.72),
    "ice": (164, 188, 202, G, 1.5, 3.6, 0.93, 0.74), "midnight": (36, 52, 74, G, 1.5, 3.6, 0.95, 0.82), "beigewall": (222, 204, 174, W, 3.3, 3.2, 0.5, 0.56), "whitewall": (238, 236, 230, W, 3.2, 3.2, 0.56, 0.58), "peachwall": (228, 194, 162, W, 3.2, 3.2, 0.5, 0.56),
    "sandstone": (206, 180, 142, W, 3.4, 3.3, 0.42, 0.52), "greyrender": (186, 184, 180, W, 3.1, 3.2, 0.58, 0.6), "ribbon": (232, 228, 218, W, 40.0, 3.4, 0.98, 0.46), "ribbontan": (210, 190, 160, W, 40.0, 3.4, 0.98, 0.46), "jbrwall": (220, 188, 138, W, 3.0, 3.1, 0.42, 0.52),
    "jbrlight": (236, 216, 176, P), "trimwhite": (240, 240, 236, P), "trimsand": (218, 200, 168, P), "trimgrey": (150, 156, 160, P), "trimbrown": (134, 96, 70, P), "trimblue": (50, 92, 136, P), "trimgold": (214, 174, 98, kit.GLOSS),
    "rosegl": (58, 124, 142, G, 1.5, 3.5, 0.95, 0.84), "gevorawall": (202, 166, 104, W, 2.8, 3.6, 0.52, 0.62), "marriottglass": (62, 112, 158, G, 1.6, 3.5, 0.95, 0.84), "difcstone": (202, 196, 186, W, 1.4, 4.2, 0.28, 0.24),
    "nbdgold": (202, 168, 116, G, 1.5, 3.8, 0.98, 0.96), "granite": (196, 188, 178, P), "madinatwall": (212, 176, 128, W, 3.6, 3.5, 0.28, 0.42), "madinat": (206, 170, 122, P), "timber": (104, 72, 48, P), "souqwall": (228, 212, 176, W, 3.0, 4.2, 0.4, 0.5), "souqtile": (38, 92, 164, kit.GLOSS),
    "metrogold": (198, 156, 88, kit.GLOSS), "opusglass": (54, 74, 94, G, 1.5, 3.9, 0.96, 0.9), "voidglass": (28, 40, 56, G, 2.0, 2.0, 0.97, 0.97), "honeycomb": (232, 228, 216, W, 2.6, 3.8, 0.62, 0.7), "marble": (240, 236, 226, W, 3.8, 9.0, 0.3, 0.6), "marbleplain": (242, 239, 231, P),
    "terminalgreen": (64, 128, 132, G, 2.4, 2.4, 0.95, 0.92), "roofsilver": (190, 196, 200, kit.PLANKS, 1.2), "arenablack": (34, 36, 42, kit.GLOSS), "helipad": (92, 104, 96, P),
})
LEVEL = lambda ring, z: np.column_stack([ring, np.full(len(ring), z)])


def local(ring, c, turn):
    """An outline in the frame of a building."""
    return (np.asarray(ring) - c) @ turned(turn)[:2, :2]


def polygons(shape, least=6.0):
    return [p for p in shapely.get_parts(shapely.make_valid(shape)) if p.geom_type == "Polygon" and p.area > least]


def rim(p):
    return ccw(np.asarray(p.exterior.coords)[:-1])


def slices(flat, cuts):
    """An outline cut across its length: (from, to, outline) of each piece."""
    shape = shapely.make_valid(shapely.Polygon(flat))
    for a, b in zip(cuts, cuts[1:]):
        for p in polygons(shapely.intersection(shape, shapely.box(a, -999, b, 999))):
            yield a, b, rim(shapely.simplify(p, 0.3))


def panel(m, a, b, f0, f1, z0, z1, material, out=0.18, foot=None):
    """A piece of a wall from a to b in another material."""
    ahead = (b - a) / np.linalg.norm(b - a)
    side = np.array([ahead[1], -ahead[0]]) * out
    p, q = a + (b - a) * f0 + side, a + (b - a) * f1 + side
    m.faces([[(*p, z0), (*q, z0), (*q, z1), (*p, z1)]], material, 0.0, foot)


def turret(m, x, y, z0, z1, r, wall="palmpink", roof="palmroof", sides=8):
    """A round corner tower under an onion, with its spike."""
    m.lathe([(r, z0), (r, z1), (r * 1.25, z1 + r * 0.25), (r * 1.25, z1 + r * 0.5)], wall, sides, x, y, smooth=False)
    m.lathe([(r * 1.1, z1 + r * 0.5), (r * 1.22, z1 + r * 1.1), (r * 0.95, z1 + r * 1.9), (r * 0.45, z1 + r * 2.6), (r * 0.12, z1 + r * 3.2), (0.03, z1 + r * 4.6)], roof, 12, x, y)
    m.solid(circle(r, 6, x, y), z0, z1 + r * 2)


def pad(m, x, y, z, r=10.0):
    """A helicopter pad on a roof."""
    m.lathe([(r * 0.3, z), (r, z + 2.2), (r, z + 2.7)], "trimgrey", 24, x, y)
    m.flat(circle(r, 24, x, y), z + 2.7, "helipad")
    with m.detail(1):
        m.flat(circle(r * 0.86, 24, x, y), z + 2.74, "trimwhite", [circle(r * 0.78, 24, x, y)])
        for x0, x1, y0, y1 in ((-0.34, -0.2, -0.4, 0.4), (0.2, 0.34, -0.4, 0.4), (-0.2, 0.2, -0.08, 0.08)):
            m.flat(rect(x + r * x0, x + r * x1, y + r * y0, y + r * y1), z + 2.75, "trimwhite")


# The landmarks.

def khalifa(city, x, y):
    """Burj Khalifa (2010), 828 m: three wings of three lobes each round a core, each shorter at every ninth of its height, in turn."""
    shape = shapely.Polygon(city.outline(x, y, 1.0))
    c = np.array(shape.centroid.coords[0])
    reach = lambda d: shape.intersection(shapely.LineString([c, c + 200 * np.array([math.cos(math.radians(d)), math.sin(math.radians(d))])])).length
    first = max(range(0, 120, 3), key=lambda d: sum(reach(d + 120 * k) for k in range(3)))
    g = city.ground(*c)

    def wing(long, k, turn):
        core = shapely.LineString([(0, 0), (long - 6.6, 0)]).buffer(6.6 - 0.16 * k, quad_segs=5)
        sides = [shapely.LineString([(0, f * (6.4 - 0.2 * k)), (max(3, long - 17), f * (6.4 - 0.2 * k))]).buffer(4.6 - 0.14 * k, quad_segs=3) for f in (-1, 1)]
        whole = shapely.simplify(shapely.intersection(shapely.union_all([core, *sides]), shapely.box(0, -99, 99, 99)), 0.12)
        return rim(whole) @ turned(turn)[:2, :2].T + c
    low, high = (Model(f"Burj Khalifa {part}", near=60000, clear=[ccw(np.asarray(shape.exterior.coords)[:-1])] if part == "lower" else []) for part in ("lower", "upper"))
    for w in range(3):
        turn, tops = first + 120 * w, [g] + [g + 78 + 19.2 * (3 * k + w) for k in range(9)]
        for k, (z0, z1) in enumerate(zip(tops, tops[1:])):
            ring = wing(51 - 4.3 * k, k, turn)
            for m, a, b in ((low, z0, min(z1, g + 405)), (high, max(z0, g + 405), z1)):
                if b > a:
                    m.prism(ring, a, b, "khalifaglass", "khalifasteel", foot=g)
                    m.solid(ring[::3], a, b)
                    skyline.fins(m, ring, a, b + 1.2, 3.4, 0.42, "khalifasteel", 0.26)
                    with m.detail(1):
                        m.loft([LEVEL(shrink(ring, -0.1), b), LEVEL(shrink(ring, -0.1), b + 1.3)], "khalifaglass")
            for z in (76, 154, 232, 310, 388, 466):  # the dark belts of the floors with the machines
                if z0 < g + z < z1:
                    m = low if z < 405 else high
                    m.loft([LEVEL(shrink(ring, -0.3), g + z - 5), LEVEL(shrink(ring, -0.3), g + z + 4)], "midnight", foot=g)
    low.prism(circle(12.5, 18, *c, first), g, g + 405, "khalifaglass", foot=g)
    for r0, r1, z0, z1 in ((12.5, 12.0, 405, 598), (9.5, 9.0, 598, 636), (7.0, 6.4, 636, 676), (4.6, 4.0, 676, 714), (2.7, 2.2, 714, 760), (1.3, 0.35, 760, 826)):
        high.loft([LEVEL(circle(r0, 18, *c, first), g + z0), LEVEL(circle(r1, 18, *c, first), g + z1)], "khalifaglass" if z0 < 630 else "khalifasteel", z0 > 630, foot=g)
        high.flat(circle(r1, 18, *c, first), g + z1, "khalifasteel")
        high.solid(circle(max(r0, 1.5), 10, *c), g + z0, g + z1)
        if z0 < 700:
            skyline.fins(high, circle(r0, 12, *c, first), g + z0, g + z1, 4.0, 0.4, "khalifasteel", 0.3)
    high.lathe([(0.3, g + 826), (0.5, g + 827), (0.1, g + 828)], "redlamp", 8, *c)
    low.solid(circle(12.5, 10, *c), g, g + 405)
    low.prism(circle(60, 48, *c), g - 1, g + 4.5, "shopglass", "pale", foot=g)
    for w in range(3):  # the glass pavilions between the wings
        a = math.radians(first + 60 + 120 * w)
        px, py = c + 46 * np.array([math.cos(a), math.sin(a)])
        low.lathe([(13, g + 4), (13, g + 13), (12, g + 14)], "azure", 24, px, py, foot=g)
        low.dome(12, 3.4, g + 14, "khalifasteel", 24, px, py, 3)
        low.solid(circle(13, 10, px, py), g, g + 16)
    yield low
    yield high


def arab(city, x, y):
    """Burj Al Arab (1999), 321 m: two wings of blue glass and white floors that meet at the mast, a sail of ribbed cloth between them, and the white
    bows and trusses outside."""
    ring = city.outline(x, y, 1.0)
    c, g = ring.mean(0), city.ground(x, y)
    m = Model("Burj Al Arab", near=40000, clear=[ccw(ring)])
    with m.at(*c, g, -37):
        m.loft([LEVEL(circle(66, 40, 8, 0), -6), LEVEL(circle(60, 40, 8, 0), 3)], "sandpale")
        m.flat(circle(60, 40, 8, 0), 3, "deckway")
        m.prism([(40, -30), (58, -18), (62, 0), (58, 18), (40, 30), (26, 20), (26, -20)], 3, 11, "arabglass", "deckway", foot=3)
        front = lambda z: -30 + 74 * max(0.0, 1 - (z / 288) ** 2.3) ** 0.62
        half = lambda z: 4 + 0.47 * (front(z) + 30)
        zs = [3, 20, 45, 70, 95, 120, 145, 170, 195, 215, 232, 248, 262, 274, 282, 287]
        for f in (-1, 1):
            m.loft([np.array([(-30, f * 4, z), (front(z), f * half(z), z)][::f]) for z in zs], "arabglass", closed=False, foot=3)
            for k, z in enumerate(np.arange(10.2, 278, 7.2)):  # each pair of floors has a white edge
                m.beam((-30.2, f * 4.3, z), (front(z) + 0.3, f * (half(z) + 0.3), z), 0.9, 1.5, "white")
        belly = lambda z, out=0.0: np.array([(front(z) + 0.42 * half(z) * math.cos(math.radians(a)) + out, half(z) * 0.97 * math.sin(math.radians(a)), z) for a in np.linspace(-90, 90, 13)])
        m.loft([belly(z) for z in zs], "sailcloth", True, closed=False)
        for z in np.arange(16, 280, 13.5):  # the cloth is drawn in at every other floor
            m.tube([p + (0.1, 0, 0) for p in belly(z)], 0.55, "sailrib", 5)
        m.loft([np.array([(-30, 4, z), (-30, -4, z)]) for z in zs], "arabglass", closed=False, foot=3)
        bow = lambda z, f: (front(z) + 2.5 + 7.0 * math.sin(math.pi * min(1, z / 288)) ** 0.8, f * (half(z) + 4.5 + 2.5 * math.sin(math.pi * min(1, z / 288))), z)
        for f in (-1, 1):
            m.tube([bow(z, f) for z in zs], [2.1 - 0.05 * k for k in range(len(zs))], "white", 8)
            for z in np.arange(18, 270, 18):  # short struts tie the bow to the wing
                m.beam(bow(z, f), (front(z), f * half(z), z), 0.7, 0.7, "white")
                with m.detail(1):
                    m.beam(bow(z, f), (front(z + 9), f * half(z + 9), z + 9), 0.4, 0.4, "white")
            for z0, z1 in ((6, 78), (84, 152), (158, 218)):  # the three great crosses on each side
                m.beam((front(z0) + 1, f * (half(z0) + 3), z0), (-31, f * 6.5, z1), 2.4, 3.4, "white")
                m.beam((-31, f * 6.5, z0), (front(z1) + 1, f * (half(z1) + 3), z1), 2.0, 2.8, "white")
        m.tube([bow(282, -1), (front(286) + 3, 0, 290), bow(282, 1)], 1.3, "white", 8)
        m.tube([(-34, 0, 0), (-34, 0, 250), (-32, 0, 300), (-30, 0, 321)], [3.0, 2.5, 1.3, 0.4], "white", 12)
        for z in np.arange(20, 268, 20):
            m.beam((-34, 0, z), (-30, 4, z + 8), 0.8, 0.8, "white")
            m.beam((-34, 0, z), (-30, -4, z + 8), 0.8, 0.8, "white")
        m.lathe([(0.4, 320), (0.1, 321.5)], "redlamp", 6, -30, 0)
        m.prism([(-45, -24), (-30, -30), (-30, 30), (-45, 24)], 196, 203, "midnight", "white", "white")  # the restaurant over the sea
        m.beam((-34, 0, 176), (-44, 16, 196), 1.2, 1.2, "white")
        m.beam((-34, 0, 176), (-44, -16, 196), 1.2, 1.2, "white")
        at = front(212) + 17
        pad(m, at, 0, 208.5, 12.5)
        for f in (-1, 1):
            m.beam((front(196), f * 10, 196), (at, f * 6, 208.8), 1.4, 1.8, "white")
        for z0, z1 in zip(zs[::3], zs[3::3] + [287]):
            m.solid([(-32, -5), (front(z0), -half(z0)), (front(z0) + 0.35 * half(z0), 0), (front(z0), half(z0)), (-32, 5)], z0, z1)
        m.solid(circle(2, 6, -33, 0), 0, 320)
        m.solid(circle(12, 8, at, 0), 207, 212)
        m.solid(circle(62, 20, 8, 0), -6, 3)
    yield m


def wavehotel(city, x, y):
    """Jumeirah Beach Hotel (1997): a wave of blue glass and white floors, 104 m at its crest, whose face looks out to sea."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, _ = box_of(ring)
    if math.sin(math.radians(turn)) * -1 + -math.cos(math.radians(turn)) < 0:  # its front, -y, towards the north-west
        turn += 180
    # What stands against it has no height on the map: its foot, the conference centre and the tennis centre, all of them low.
    low = [(city.outline(x + u, y + v, 0.5), high) for u, v, high in ((-2, 23, 7.0), (8, -15, 9.0), (7, -93, 19.0), (107, 49, 11.0))]
    g, m = city.ground(x, y), Model("Jumeirah Beach Hotel", near=15000, clear=[ccw(ring), *(ccw(r) for r, _ in low)])
    for r, high in low:
        r = fine(ccw(r), 90)
        m.prism(r, g - 0.5, g + high, "whitewall", "deckway", foot=g)
        m.solid(r if len(r) < 24 else r[::2], g - 0.5, g + high)
    half = max(long, 230) / 2
    u = np.linspace(-half, half, 41)
    t = (u + half) / (2 * half)
    top = np.where(t < 0.52, 26 + 78 * np.sin(np.pi / 2 * np.clip(t / 0.52, 0, 1)) ** 1.1, 13 + 91 * np.clip(1 - (t - 0.52) / 0.48, 0, 1) ** 1.75)
    mid = 10 * np.sin(2.0 * np.pi * (t - 0.1))
    with m.at(*c, g, turn):
        for k in range(len(u) - 1):
            a, b = (u[k], mid[k]), (u[k + 1], mid[k + 1])
            for f, wall in ((-1, "jbhglass"), (1, "whitewall")):
                p, q = (a[0], a[1] + f * 9), (b[0], b[1] + f * 9)
                face = [(*p, 0), (*q, 0), (*q, top[k + 1]), (*p, top[k])]
                m.faces([face if f < 0 else [face[1], face[0], face[3], face[2]]], wall, u[k] + half, 0)
            m.faces([[(a[0], a[1] - 11, top[k] + 0.4), (b[0], b[1] - 11, top[k + 1] + 0.4), (b[0], b[1] + 10, top[k + 1] + 0.4), (a[0], a[1] + 10, top[k] + 0.4)]], "white")
            m.faces([[(a[0], a[1] - 11, top[k] - 1.6), (b[0], b[1] - 11, top[k + 1] - 1.6), (b[0], b[1] - 11, top[k + 1] + 0.4), (a[0], a[1] - 11, top[k] + 0.4)]], "white")
            for z in np.arange(3.5, min(top[k], top[k + 1]) - 1.5, 3.5):  # a white line for each floor
                m.faces([[(a[0], a[1] - 9.4, z - 0.45), (b[0], b[1] - 9.4, z - 0.45), (b[0], b[1] - 9.4, z + 0.35), (a[0], a[1] - 9.4, z + 0.35)]], "white")
            m.solid([(a[0], a[1] - 9), (b[0], b[1] - 9), (b[0], b[1] + 9), (a[0], a[1] + 9)], 0, float(max(top[k], top[k + 1])))
        for k, f in ((0, 1), (len(u) - 1, -1)):
            m.faces([[(u[k], mid[k] + 9 * f, 0), (u[k], mid[k] - 9 * f, 0), (u[k], mid[k] - 9 * f, top[k]), (u[k], mid[k] + 9 * f, top[k])]], "whitewall")
        peak = int(np.argmax(top))
        for d in (-7, 7):  # the white lift towers behind the crest
            m.lathe([(6, 0), (6, top[peak] + 5)], "trimwhite", 18, u[peak] + d, mid[peak] + 13)
            m.flat(circle(6, 18, u[peak] + d, mid[peak] + 13), top[peak] + 5, "white")
        m.tube([(u[peak], mid[peak] - 4, top[peak]), (u[peak], mid[peak] - 4, top[peak] + 16)], 0.25, "white", 6)
        m.box(-half * 0.5, half * 0.45, -26, -9, 0, 6, "shopglass", "deckway")
        m.solid(rect(-half * 0.5, half * 0.45, -26, -9), 0, 6)
    yield m


def palmhotel(city, x, y):
    """Atlantis, The Palm (2008): wings of sand and pink stone that step down from a gate in the shape of an onion, under terracotta roofs."""
    ring = city.outline(x, y, 0.8)
    c, turn, long, _ = box_of(ring)
    g, m = max(1.5, city.ground(x, y)), Model("Atlantis, The Palm", near=18000, clear=[ccw(ring)])
    flat, half = local(ring, c, turn), long / 2
    mid = {}
    with m.at(*c, g, turn):
        for a, b, piece in slices(flat, [-half - 1, -95, -62, -29, 29, 62, 95, half + 1]):
            far = (abs(a) + abs(b)) / 2
            if far < 30:
                mid["v"] = (piece[:, 1].min() + piece[:, 1].max()) / 2
                continue
            high = 78 if far < 50 else 62 if far < 82 else 46
            if area(piece) < 120:
                continue
            m.prism(piece, -1, 5, "palmpink", foot=0)
            m.prism(piece, 5, high, "palmwall", foot=0)
            big, top_ = shrink(piece, -1.0), shrink(piece, 3.4)
            m.loft([LEVEL(big, high - 0.6), LEVEL(big, high + 0.8)], "trimsand")
            if shapely.Polygon(top_).is_valid and area(top_) > 30:
                m.loft([LEVEL(shrink(piece, -0.4), high + 0.8), LEVEL(top_, high + 6.5)], "palmroof")
                m.flat(top_, high + 6.5, "palmroof")
            else:
                m.flat(piece, high + 0.8, "palmroof")
            for p, q, ahead, out, n in skyline.edges(piece, 9):  # pink piers, and a pale belt two floors below the eaves
                for k in range(1, max(2, round(n / 9.5))):
                    at = p + ahead * n * k / max(2, round(n / 9.5))
                    m.faces([[(*(at - ahead * 1.1 + out * 0.5), 5), (*(at + ahead * 1.1 + out * 0.5), 5), (*(at + ahead * 1.1 + out * 0.5), high), (*(at - ahead * 1.1 + out * 0.5), high)]], "palmpink")
                panel(m, p, q, 0, 1, high - 9.2, high - 7.6, "trimsand", 0.62)
            corners = sorted(piece, key=lambda p: -abs(p[0]))[:2]
            for p in corners:
                turret(m, *(p * (0.985, 0.985)), 0, high + 2, 3.3)
            m.solid(piece, -1, high + 4)
        # The gate. Its opening is widest a third of the way up.
        v = mid.get("v", 0.0)
        right = [(14, 0), (17.5, 14), (19.5, 27), (19, 38), (15.5, 48), (9.5, 56), (4, 62), (0, 71)]
        arch = [(-a, b) for a, b in right] + right[::-1][1:]
        for dv, f in ((-13, 1), (13, -1)):
            outer = [(-30, v + dv, 0), (30, v + dv, 0), (30, v + dv, 84), (12, v + dv, 92), (-12, v + dv, 92), (-30, v + dv, 84)]
            hole = [(a, v + dv, max(b, 0.01)) for a, b in arch]
            m.poly(outer[::f], "palmpink", [hole[::-1][::f]])
            for (a, za), (b, zb) in zip(arch, arch[1:]):  # a pale moulding round the opening
                m.beam((a, v + dv * 1.02, za), (b, v + dv * 1.02, zb), 1.6, 1.6, "trimsand")
            for s in (-25, 25):
                for z in range(10, 80, 7):
                    with m.detail(1):
                        m.box(s - 1.4, s + 1.4, *sorted((v + dv, v + dv * 1.015)), z, z + 4, "pane")
        for (a, za), (b, zb) in zip(arch, arch[1:]):
            m.faces([[(a, v - 13, za), (a, v + 13, za), (b, v + 13, zb), (b, v - 13, zb)]], "trimsand")
        for s in (-30, 30):
            m.faces([[(s, v - 13, 0), (s, v + 13, 0), (s, v + 13, 84), (s, v - 13, 84)][::1 if s > 0 else -1]], "palmpink")
        for (a, za), (b, zb) in (((30, 84), (12, 92)), ((12, 92), (-12, 92)), ((-12, 92), (-30, 84))):
            m.faces([[(a, v - 13, za), (a, v + 13, za), (b, v + 13, zb), (b, v - 13, zb)]], "palmroof")
        for s, z, r in ((-30, 92, 4.6), (30, 92, 4.6), (-12, 96, 3.6), (12, 96, 3.6), (0, 99, 5.0)):
            for dv in (-9, 9) if s else (0,):
                turret(m, s, v + dv, 84 if abs(s) > 20 else 90, z, r)
        m.solid(rect(-30, -17, v - 13, v + 13), 0, 92)
        m.solid(rect(17, 30, v - 13, v + 13), 0, 92)
        m.solid(rect(-17, 17, v - 13, v + 13), 68, 96)
        m.lathe([(13, 0), (13, 7), (12, 8)], "palmwall", 20, 0, v)
        m.lathe([(12, 8), (11, 12), (7, 16), (2, 18.5), (0.1, 22)], "turquoise", 20, 0, v)
    yield m


def royal(city, x, y):
    """Atlantis The Royal (2023): blocks of floors stacked like a game of Jenga, each set off from the one below, highest at both ends, with an
    opening in the middle under the bridge that carries the pool. The map has every block."""
    blocks = [(r, z0, z1) for r, z0, z1 in city.parts(x, y) if z1 - z0 > 2 and area(r) > 300]
    # The bridge hangs in the air between the two halves, where the survey has put it on the ground.
    spans = lambda b: np.hypot(*(np.array(shapely.Polygon(b[0]).centroid.coords[0]) - (x, y))) < 30 and 60 < b[2] - city.ground(x, y) < 115
    bridge = max((b for b in blocks if spans(b)), key=lambda b: area(b[0]), default=None)
    blocks = [(r, z1 - 14 if spans((r, z0, z1)) else z0, z1) for r, z0, z1 in blocks]
    g, m = max(1.5, city.ground(x, y)), Model("Atlantis The Royal", near=20000, clear=[ccw(r) for r, _, _ in blocks])
    for ring, z0, z1 in blocks:
        ring, z0 = ccw(ring), max(z0, g)
        inner_ = shrink(ring, 2.2)
        inner_ = inner_ if shapely.Polygon(inner_).is_valid and area(inner_) > 0.4 * area(ring) else ring
        m.prism(inner_, z0, z1 - 0.3, "royalglass" if z0 > g + 12 else "shopglass", "royalslab", foot=z0)
        m.solid(ring if len(ring) < 24 else ring[::2], z0, z1)
        floors = max(1, round((z1 - z0) / 3.6))
        for k in range(floors + 1):
            z = z0 + (z1 - z0) * k / floors
            m.prism(ring, z - 0.45, z, "royalslab", "royalslab")
            m.poly(LEVEL(ring, z - 0.45)[::-1], "royalslab")
            if k < floors and z0 > g + 12:  # every floor is a pale tray with a rail of glass, and walls between the terraces
                with m.detail(1):
                    m.loft([LEVEL(shrink(ring, 0.15), z), LEVEL(shrink(ring, 0.15), z + 1.05)], "railglass")
        if z0 > g + 12:
            for a, b, ahead, out, n in skyline.edges(ring, 5):
                for u in np.arange(3.2, n - 1, 6.4):
                    p = a + ahead * u
                    m.faces([[(*p, z0), (*(p - out * 2.2), z0), (*(p - out * 2.2), z1), (*p, z1)], [(*(p - out * 2.2), z0), (*p, z0), (*p, z1), (*(p - out * 2.2), z1)]], "royalslab")
    if bridge:
        c, turn, long, deep = box_of(bridge[0])
        with m.at(*c, bridge[2], turn):
            m.box(-long * 0.42, long * 0.42, -4.5, 4.5, 0, 0.35, "pool")
    yield m


def frame(city, x, y):
    """The Dubai Frame (2018): 150 m tall and 95 m wide, clad in golden circles, with a floor of glass up in the bridge."""
    ring = city.outline(x, y, 0.5)
    c, turn, _, _ = box_of(ring)
    g, m = city.ground(x, y), Model("Dubai Frame", near=20000, clear=[ccw(ring)])
    with m.at(*c, g, turn):
        for x0, x1, z0, z1 in ((-47.5, -34, 0, 150), (34, 47.5, 0, 150), (-34, 34, 137, 150)):
            m.box(x0, x1, -4.6, 4.6, z0, z1, "framegold", "trimgold", "trimgold")
            m.solid(rect(x0, x1, -4.6, 4.6), z0, z1)
        for s in (-1, 1):  # the glass of the lifts on the inner sides, and of the windows in the bridge
            m.faces([[(s * 33.9, -2.6 * -s, 6), (s * 33.9, 2.6 * -s, 6), (s * 33.9, 2.6 * -s, 137), (s * 33.9, -2.6 * -s, 137)]], "ice")
            m.faces([[(-30, -4.75, 140), (30, -4.75, 140), (30, -4.75, 146), (-30, -4.75, 146)] if s < 0 else [(30, 4.75, 140), (-30, 4.75, 140), (-30, 4.75, 146), (30, 4.75, 146)]], "midnight")
        for v in (-4.8, 4.8):
            for a, b in (((-47.5, 0), (-47.5, 150)), ((47.5, 0), (47.5, 150)), ((-34, 0), (-34, 137)), ((34, 0), (34, 137)), ((-47.5, 150), (47.5, 150)), ((-34, 137), (34, 137))):
                m.beam((a[0], v, a[1]), (b[0], v, b[1]), 1.1, 1.1, "trimgold")
            f = 1 if v < 0 else -1
            for u in (-40.75, 40.75):  # interlaced rings all the way up
                for z in np.arange(9, 148, 8.6):
                    for r, d in ((4.6, 0), (4.6, 4.3)):
                        hoop = [(u + r * math.cos(t), v - f * 0.1, min(149, z + d + r * math.sin(t))) for t in np.linspace(0, 2 * math.pi, 15)]
                        m.tube(hoop, 0.28, "gold", 4)
            for u in np.arange(-28, 30, 8.6):
                with m.detail(1):
                    m.tube([(u + 4.3 * math.cos(t), v - f * 0.1, 143.5 + 5.2 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 15)], 0.28, "gold", 4)
        m.box(-54, 54, -14, 14, -1, 7, "clearoffice", "pale")
        m.solid(rect(-54, 54, -14, 14), -1, 7)
    yield m


def future(city, x, y):
    """The Museum of the Future (2022): an oval ring of steel, 77 m tall on its green hill, all over whose skin run windows in the shape of Arabic
    script. The script here is made of strokes like it and says nothing."""
    ring = city.outline(x, y, 1.0)
    c, turn, _, _ = box_of(ring)
    g, m = city.ground(x, y), Model("Museum of the Future", near=20000, clear=[ccw(ring)])
    # The hole lies off the middle, so the ring is thicker below and to one side.
    thick = lambda t: (11.0 + 2.6 * math.cos(t - 0.3) - 1.2 * math.sin(t), 10.5 - 1.6 * math.sin(t))

    def at(t, s, out=0.0):
        a, b = thick(t)
        return ((29.5 + (a + out) * math.cos(s)) * math.cos(t) + 1.0, (15.5 + out) * math.sin(s), 47.5 + (19.5 + (b + out) * math.cos(s)) * math.sin(t))
    with m.at(*c, g, turn):
        rows = [[(a * math.cos(t), b * math.sin(t), z) for t in np.linspace(0, 2 * math.pi, 44, endpoint=False)] for a, b, z in ((62, 46, -1), (54, 40, 5), (42, 30, 11), (28, 20, 15.5), (10, 8, 17.5))]
        m.loft(rows, "turf", True)
        for a, b, z in ((57, 42, 3.4), (47, 34, 8.6), (35, 25, 13.2)):  # the paths up the hill
            m.tube([(a * math.cos(t), b * math.sin(t), z) for t in np.linspace(0, 2 * math.pi, 41)], 0.5, "sandpale", 4)
        n, k = 60, 22
        t, s = np.linspace(0, 2 * math.pi, n + 1), np.linspace(0, 2 * math.pi, k + 1)
        m.faces([[at(t[i], s[j]), at(t[i + 1], s[j]), at(t[i + 1], s[j + 1]), at(t[i], s[j + 1])] for i in range(n) for j in range(k)], "museum", smooth=True)
        rng = np.random.default_rng(7)

        def stroke(points, wide_):
            """A bent stroke on the skin, through (round the ring, round its tube) points, thin at both ends."""
            p = np.array(points, float)
            fine_ = np.linspace(0, len(p) - 1, 4 * (len(p) - 1) + 1)
            line = np.column_stack([np.interp(fine_, np.arange(len(p)), p[:, j]) for j in (0, 1)])
            line = np.vstack([line[:1], (line[:-2] + 2 * line[1:-1] + line[2:]) / 4, line[-1:]])
            ahead = np.gradient(line, axis=0) * (30, 13)
            side = np.column_stack([-ahead[:, 1], ahead[:, 0]]) / np.maximum(np.hypot(*ahead.T), 1e-6)[:, None] / (30, 13)
            w = wide_ * np.sin(np.linspace(0.25, math.pi - 0.25, len(line)))[:, None] ** 0.6
            a, b = line - side * w, line + side * w
            quads = []
            for i in range(len(line) - 1):
                q = [at(*a[i], 0.09), at(*a[i + 1], 0.09), at(*b[i + 1], 0.09), at(*b[i], 0.09)]
                quads += [q, q[::-1]]
            m.faces(quads, "script")
        for face in (1, -1):
            for lane in np.linspace(0.3, 2.85, 6):  # lines of script round the ring, from its outer edge to the inner one
                a = rng.uniform(0, 0.1)
                while a < 2 * math.pi - 0.02:
                    long, up = rng.uniform(0.16, 0.34), 0.2
                    base = face * lane
                    kind = rng.integers(4)
                    if kind == 0:  # a long bowl, as of nun
                        stroke([(a, base - up), (a + long * 0.15, base + up * 0.7), (a + long * 0.6, base + up), (a + long, base - up * 0.9)], 0.85)
                    elif kind == 1:  # an upright with a foot, as of lam
                        stroke([(a + long * 0.15, base - up * 1.1), (a + long * 0.12, base), (a + long * 0.3, base + up), (a + long * 0.9, base + up * 0.7)], 0.8)
                        stroke([(a + long * 0.62, base - up * 1.05), (a + long * 0.6, base + up * 0.35)], 0.8)
                    elif kind == 2:  # a loop with a tail, as of waw
                        stroke([(a + long * (0.35 + 0.2 * math.cos(w)), base + up * 0.55 * math.sin(w)) for w in np.linspace(0, 5.6, 7)] + [(a + long * 0.9, base + up)], 0.62)
                    else:  # a wave of teeth, as of sin
                        stroke([(a + long * k_ / 6, base + up * (0.55 if k_ % 2 else -0.35)) for k_ in range(7)], 0.66)
                    if rng.random() < 0.6:
                        d, e = a + long * rng.uniform(0.3, 0.7), base - up * 0.95
                        stroke([(d, e), (d + 0.03, e + 0.03)], 0.75)
                    a += long * rng.uniform(0.98, 1.12)
        for a0 in np.linspace(0, 2 * math.pi, 13)[:-1]:
            u, _, z = at(a0 + 0.26, math.pi / 2)
            m.solid(rect(u - 10, u + 10, -14, 14), z - 10, z + 10)
        m.solid(circle(42, 16), -1, 15)
    yield m


def emirates(name, high, roof, way):
    """One of the Emirates Towers (2000): three-sided, white metal and ribbons of windows round a strip of blue glass, with a slanted top and a spire."""
    def build(city, x, y):
        ring = smallest(city, x, y)
        c, g = ring.mean(0), city.ground(x, y)
        m = Model(name, near=20000, clear=[ring])
        unit = lambda d: np.array([math.cos(math.radians(d)), math.sin(math.radians(d))])
        plan = np.concatenate([circle(5.5, 5, *(c + 25 * unit(way + 120 * k)), way + 120 * k - 55, way + 120 * k + 55) for k in range(3)])
        m.prism(plan, g, g + roof, "emwhite", foot=g)
        for a, b, _, _, _ in skyline.edges(plan, 20):
            panel(m, a, b, 0.3, 0.7, g + 12, g + roof, "emglass", 0.25, g)
            for s in (0.3, 0.7):
                p = a + (b - a) * s
                m.beam((*p, g + 12), (*p, g + roof), 1.0, 1.0, "trimwhite")
        slope = lambda p: g + roof + 50 * max(0.0, float((p - c) @ unit(way) + 14) / 44)
        tops = np.array([slope(p) for p in plan])
        m.loft([LEVEL(plan, g + roof), np.column_stack([plan, tops])], "emwhite", foot=g)
        m.poly(np.column_stack([plan, tops]), "silver")
        tip = c + 25 * unit(way)
        m.tube([(*tip, g + roof + 20), (*tip, slope(tip)), (*tip, g + high)], [2.2, 1.7, 0.2], "silver", 8)
        for z in np.arange(g + 30, g + roof - 10, 46):  # the belts that divide it
            m.loft([LEVEL(shrink(plan, -0.35), z), LEVEL(shrink(plan, -0.35), z + 2.4)], "trimgrey")
        m.solid(plan, g, g + roof + 22)
        yield m
    return build


def address(city, x, y):
    """Address Downtown (2008, rebuilt 2018), 302 m: white balconies round a curved shaft that ends in a blade."""
    podium = ccw(city.outline(x, y, 1.0))
    c = np.array(shapely.Polygon(podium).representative_point().coords[0])
    g, m = city.ground(*c), Model("Address Downtown", near=20000, clear=[podium])
    for part in halves(fine(podium)):
        m.prism(part, g - 1, g + 18, "sandstone", "deckway", foot=g)
        m.solid(part, g - 1, g + 18)
    _, turn, _, _ = box_of(podium)
    oval = lambda s, a=24.0, b=15.0, dx=0.0: np.array([(a * s * math.cos(t) + dx, b * s * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 32, endpoint=False)])
    with m.at(*c, g, turn):
        steps = [(1.0, 0, 18, 150), (0.92, 1, 150, 205), (0.8, 3, 205, 240), (0.62, 6, 240, 262)]
        for s, dx, z0, z1 in steps:
            m.prism(oval(s, dx=dx), z0, z1, "whitewall", "trimwhite", foot=0)
            m.solid(oval(s, dx=dx)[::3], z0, z1)
            for z in np.arange(z0 + 3.4, z1, 6.8):
                big = oval(s * 1.05, dx=dx)
                m.loft([LEVEL(big, z - 0.5), LEVEL(big, z + 0.5)], "trimwhite")
                with m.detail(1):
                    m.faces(np.stack([LEVEL(big, z + 0.5), np.roll(LEVEL(big, z + 0.5), -1, 0), np.roll(LEVEL(oval(s, dx=dx), z + 0.5), -1, 0), LEVEL(oval(s, dx=dx), z + 0.5)], 1), "trimwhite")
        blade = [(20 - 30 * ((z - 150) / 152) ** 1.6, z) for z in np.linspace(150, 302, 12)]
        for f in (-1, 1):  # two curved ribs rise past the roof and meet at the tip
            m.tube([(u, f * 9 * (1 - ((z - 150) / 152) ** 2), z) for u, z in blade], [1.3] * 8 + [1.0, 0.8, 0.5, 0.2], "trimwhite", 7)
        m.loft([np.array([(u, -7.5 * (1 - ((z - 150) / 152) ** 2), z), (u, 7.5 * (1 - ((z - 150) / 152) ** 2) + 0.05, z)]) for u, z in blade[2:]], "ice", closed=False)
        m.loft([np.array([(u, 7.5 * (1 - ((z - 150) / 152) ** 2) + 0.05, z), (u, -7.5 * (1 - ((z - 150) / 152) ** 2), z)]) for u, z in blade[2:]], "ice", closed=False)
        m.solid(circle(4, 8, -6, 0), 262, 300)
    yield m


def windtower(s):
    """A wind tower of 15 m: open at the top to every side, with poles of mangrove sticking out."""
    s.box(-2.4, 2.4, -2.4, 2.4, 0, 9, "madinat")
    for x in (-2.2, 2.2):
        for y in (-2.2, 2.2):
            s.box(x - 0.35, x + 0.35, y - 0.35, y + 0.35, 9, 14.4, "madinat")
    s.box(-1.6, 1.6, -1.6, 1.6, 9, 14, "dark")
    for f in (-1, 1):
        for w in (-0.75, 0.75):
            s.box(w - 0.16, w + 0.16, *sorted((f * 2.0, f * 2.4)), 9, 14.2, "madinat")
            s.box(*sorted((f * 2.0, f * 2.4)), w - 0.16, w + 0.16, 9, 14.2, "madinat")
    s.box(-2.7, 2.7, -2.7, 2.7, 8.6, 9.2, "madinat")
    s.box(-2.8, 2.8, -2.8, 2.8, 14.2, 15, "madinat", "sandpale")
    with s.detail(1):
        for z in (7.6, 10.6, 13.4):
            for w in (-1.3, 1.3):
                s.beam((w, -3.6, z), (w, 3.6, z), 0.14, 0.14, "timber")
                s.beam((-3.6, w, z + 0.4), (3.6, w, z + 0.4), 0.14, 0.14, "timber")


def windtowers(name, lat, lon, radius, every=1, scale=1.0):
    """Wind towers on the houses of an old quarter, or of one built to look old."""
    def build(city, x, y):
        from build_beam_city import WIDTH
        cells, k = {}, 0
        for shape in city.shapes:
            p = shape.representative_point()
            u, v = p.x - WIDTH / 2, WIDTH / 2 - p.y
            if math.hypot(u - x, v - y) < radius and shape.area > 90:
                k += 1
                if k % every:
                    continue
                ring = city.outline(u, v, 0.5)
                _, turn, long, deep = box_of(ring)
                tops = [z1 for _, _, z1 in city.parts(u, v)]
                n = max(1, min(6, round(shape.area / 900)))
                rng = np.random.default_rng(k)
                inside, room = shapely.Polygon(ring).buffer(-3.2), []
                while len(room) < n and not inside.is_empty and n:
                    x0, y0, x1, y1 = inside.bounds
                    q = rng.uniform((x0, y0), (x1, y1))
                    if inside.contains(shapely.Point(q)) and all(math.dist(q, r) > 9 for r in room):
                        room.append(q)
                    elif rng.random() < 0.02:
                        break
                for q in room:
                    cells.setdefault((q[0] // 700, q[1] // 700), []).append((q, (max(tops) if tops else city.ground(u, v) + 6) - 7.5 * scale, turn))
        for j, some in enumerate(cells.values()):
            m = Model(f"{name} {j + 1}", near=3500)
            for q, z, turn in some:
                m.place(m.part("windtower", windtower), *q, z, turn, scale)
            yield m
    return build


def soukbahar(city, x, y):
    """Souk Al Bahar: sand-coloured arcades on the lake, with corner towers and battlements."""
    ring = fine(ccw(city.outline(x, y, 0.8)), 60)
    g, m = min(city.ground(*p) for p in ring), Model("Souk Al Bahar", near=9000, clear=[ccw(city.outline(x, y, 0.8))])
    high = 17.0
    m.prism(ring, g - 1, g + high, "madinatwall", "sandpale", foot=g)
    parapet(m, ring, g + high, 1.4, "madinat")
    for a, b, ahead, out, n in skyline.edges(ring, 14):
        k = int((n - 2) // 5.2)
        holes = [((n - k * 5.2) / 2 + 5.2 * i + 0.7, (n - k * 5.2) / 2 + 5.2 * (i + 1) - 0.7, 0, 5.0, True) for i in range(k)]
        m.wall(a + out * 0.7, b + out * 0.7, g, g + 6.6, "madinat", holes, "pane", 0.9)
        m.beam((*(a + out * 0.4), g + 6.8), (*(b + out * 0.4), g + 6.8), 1.2, 0.5, "sandpale")
    shape = shapely.Polygon(ring)
    for p in ccw(city.outline(x, y, 6.0)):
        q = p + (np.array(shape.centroid.coords[0]) - p) / max(1, np.linalg.norm(np.array(shape.centroid.coords[0]) - p)) * 4
        m.box(q[0] - 3.4, q[0] + 3.4, q[1] - 3.4, q[1] + 3.4, g, g + high + 6, "madinatwall", "sandpale")
        m.box(q[0] - 3.8, q[0] + 3.8, q[1] - 3.8, q[1] + 3.8, g + high + 5.2, g + high + 6.2, "madinat", "sandpale")
        m.solid(rect(q[0] - 3.4, q[0] + 3.4, q[1] - 3.4, q[1] + 3.4), g, g + high + 6)
    m.solid(ring, g - 1, g + high + 1)
    yield m


def grandmosque(name, wide_, minarets, high, dome, rows=4, turn=None, side=0.0):
    """A great mosque of white marble: a hall under a central dome with half domes round it, rows of small domes, and its minarets."""
    def build(city, x, y):
        ring = city.outline(x, y, 1.5)
        c, way, long, deep = box_of(ring)
        way = way if turn is None else turn
        g, m = city.ground(x, y), Model(name, near=14000, clear=[ccw(ring)])
        u, v = long / 2, deep / 2
        r = dome
        with m.at(*c, g, way):
            m.prism(rect(-u, u, -v, v), -1, 1.4, "sandpale", "marbleplain")
            m.prism(rect(-u * 0.97, u * 0.97, -v * 0.97, v * 0.97), 1.4, 10.5, "marble", "marbleplain", foot=1.4)
            cornice(m, rect(-u * 0.97, u * 0.97, -v * 0.97, v * 0.97), 10, 0.5, 0.9, "marbleplain")
            m.solid(rect(-u * 0.97, u * 0.97, -v * 0.97, v * 0.97), -1, 11)
            hall = r * 2.1
            m.prism(rect(-hall, hall, -hall, hall), 10.5, 10.5 + r * 0.9, "marble", "marbleplain", foot=10.5)
            m.prism(circle(r * 1.16, 24), 10.5 + r * 0.9, 10.5 + r * 1.75, "marble", "marbleplain", foot=10.5 + r * 0.9)
            base = 10.5 + r * 1.75
            m.lathe([(r * 1.02, base), (r * 1.02, base + r * 0.12), (r, base + r * 0.14), (r * 1.02, base + r * 0.45), (r * 0.9, base + r * 0.82), (r * 0.62, base + r * 1.12), (r * 0.3, base + r * 1.28), (0.1, base + r * 1.36)], "marbleplain", 32)
            m.tube([(0, 0, base + r * 1.34), (0, 0, base + r * 1.75)], [0.35, 0.05], "trimgold", 6)
            m.solid(circle(r * 1.1, 10), 10.5, base + r)
            m.solid(rect(-hall, hall, -hall, hall), 10.5, 10.5 + r * 0.9)
            for a in range(0, 360, 90):  # half domes lean on its four sides
                p = np.array([math.cos(math.radians(a)), math.sin(math.radians(a))]) * r * 1.42
                m.dome(r * 0.74, r * 0.62, 10.5 + r * 0.9, "marbleplain", 20, *p, 4)
            for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                m.lathe([(r * 0.34, 10.5 + r * 0.9), (r * 0.34, 10.5 + r * 1.3)], "marbleplain", 12, i * hall * 0.82, j * hall * 0.82)
                m.dome(r * 0.33, r * 0.36, 10.5 + r * 1.3, "marbleplain", 14, i * hall * 0.82, j * hall * 0.82, 4)
            small = max(2.4, min(u, v) / (rows * 3.0))
            nx, ny = max(2, round(2 * u / (small * 2.9))), max(2, round(2 * v / (small * 2.9)))
            for i in range(nx):  # the rows of small domes over the galleries
                for j in range(ny):
                    px, py = -u * 0.97 + (i + 0.5) * 1.94 * u / nx, -v * 0.97 + (j + 0.5) * 1.94 * v / ny
                    if max(abs(px), abs(py)) > hall + small * 0.8 and not (abs(px - side * u) < u * 0.3 and abs(py) < v * 0.5 and side):
                        m.lathe([(small * 0.86, 10.5), (small * 0.86, 11.6), (small * 0.84, 11.7), (small * 0.8, 11.7 + small * 0.4), (small * 0.5, 11.7 + small * 0.78), (0.05, 11.7 + small * 0.98)], "marbleplain", 12, px, py)
            k = min(u, v) * 0.97
            spots = [(-u * 0.97, -v * 0.97), (u * 0.97, -v * 0.97), (u * 0.97, v * 0.97), (-u * 0.97, v * 0.97), (hall * 1.1, -hall * 1.1), (hall * 1.1, hall * 1.1)] if minarets > 2 else [(hall * 1.05, -hall * 1.05), (hall * 1.05, hall * 1.05)]
            for px, py in spots[:minarets]:
                w = max(1.5, high / 34)
                m.box(px - w * 1.5, px + w * 1.5, py - w * 1.5, py + w * 1.5, 0, high * 0.2, "marbleplain")
                for z0, z1, s0, s1 in ((0.2, 0.48, 1.1, 1.0), (0.5, 0.7, 0.9, 0.82), (0.72, 0.86, 0.72, 0.64)):
                    m.lathe([(w * s0, high * z0), (w * s1, high * z1), (w * 1.55, high * z1 + w * 0.5), (w * 1.55, high * z1 + w * 0.9), (w * s1 * 0.8, high * z1 + w * 0.95)], "marbleplain", 12, px, py, smooth=False)
                m.lathe([(w * 0.62, high * 0.86), (w * 0.5, high * 0.9), (w * 0.1, high * 0.985), (0.03, high)], "marbleplain", 12, px, py)
                m.solid(circle(w * 1.2, 8, px, py), 0, high * 0.95)
        yield m
    return build


def bluesouq(city, x, y):
    """Sharjah's Central Souq (1978): two long halls under barrel vaults, with fans of glass in their ends, blue tiles, and wind towers in pairs."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, deep = box_of(ring)
    g = city.ground(x, y)
    parts = 2 if long > 300 else 1
    for part in range(parts):
        m = Model(f"Central Souq {part + 1}", near=9000, clear=[ccw(ring)] if not part else [])
        with m.at(*c, g, turn):
            x0, x1 = -long / 2 + long * part / parts, -long / 2 + long * (part + 1) / parts
            for f in (-1, 1):
                v, w = f * deep * 0.27, min(17.0, deep * 0.2)
                m.prism(rect(x0, x1, v - w, v + w), -0.5, 9, "souqwall", "sandpale", foot=0)
                m.solid(rect(x0, x1, v - w, v + w), -0.5, 18)
                for z in (4.6, 8.4):
                    m.loft([LEVEL(rect(x0 - 0.3, x1 + 0.3, v - w - 0.3, v + w + 0.3), z), LEVEL(rect(x0 - 0.3, x1 + 0.3, v - w - 0.3, v + w + 0.3), z + 0.9)], "souqtile")
                a = np.linspace(0, math.pi, 13)
                vault = lambda u, r, lift: [(u, v + r * math.cos(t), 9 + lift * math.sin(t)) for t in a]
                p, q = vault(x0 + 1, w * 0.78, w * 0.78), vault(x1 - 1, w * 0.78, w * 0.78)
                m.faces([[p[i], p[i + 1], q[i + 1], q[i]][::-1] for i in range(12)], "souqtile", smooth=True)
                for u, rows, order in ((x0 + 0.9, p, 1), (x1 - 0.9, q, -1)):
                    m.poly([(u, b_, z_) for _, b_, z_ in rows][::-order], "ice")
                    m.tube([(u - 0.3 * order, v + w * 0.82 * math.cos(t), 9 + w * 0.82 * math.sin(t)) for t in a], 0.8, "souqtile", 6)
                    for t in a[2:-1:2]:
                        m.beam((u - 0.3 * order, v, 9), (u - 0.3 * order, v + w * 0.8 * math.cos(t), 9 + w * 0.8 * math.sin(t)), 0.4, 0.4, "souqwall")
                for u in np.linspace(x0 + 14, x1 - 14, max(2, round((x1 - x0) / 34))):
                    for s in (-1, 1):
                        m.place(m.part("windtower", windtower), u, v + s * w * 0.9, 6.5, 0, 1.15)
                        m.box(u - 2.9, u + 2.9, v + s * w * 0.9 - 2.9, v + s * w * 0.9 + 2.9, 9, 10.2, "souqtile")
            for u in np.linspace(x0 + 20, x1 - 20, 3):  # the bridges between the halls
                m.box(u - 4, u + 4, -deep * 0.1, deep * 0.1, 4, 9, "souqwall", "sandpale", "sandpale")
        yield m


def creekbank(city, x, y):
    """The former National Bank of Dubai (1998), 125 m: a curtain of golden glass that swells like a dhow's sail between two piers of granite."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, deep = box_of(ring)
    g, m = city.ground(x, y), Model("National Bank of Dubai building", near=14000, clear=[ccw(ring)])
    for d in (0, 90, 180, 270):  # its front looks to the water
        way = np.array([math.sin(math.radians(turn + d)), -math.cos(math.radians(turn + d))])
        if city.ground(*(c + way * 75)) < 0.5:
            turn += d
            break
    with m.at(*c, g, turn):
        m.box(-27, 27, -14, 16, -1, 22, "seagreen", "granite")
        m.solid(rect(-27, 27, -14, 16), -1, 22)
        for f in (-1, 1):
            m.box(*sorted((f * 20, f * 25)), -6, 15, 22, 122, "granite", "granite")
            m.solid(rect(*sorted((f * 20, f * 25)), -6, 15), 22, 122)
        m.box(-20, 20, 4, 14, 22, 118, "smoke", "granite")
        m.solid(rect(-20, 20, -12, 14), 30, 120)
        rows = []
        for z in np.linspace(31, 121, 13):
            s = (z - 31) / 90
            out = 7 + 9.5 * math.sin(math.pi * (0.12 + 0.72 * s))
            rows.append(np.array([(w * 19.8, -out - 3.4 * (1 - w * w), z) for w in np.linspace(-1, 1, 11)]))
        m.loft(rows, "nbdgold", True, closed=False)
        m.poly([*rows[-1], (19.8, 4, 121), (-19.8, 4, 121)], "granite")
        m.poly([*rows[0], (19.8, 4, 31), (-19.8, 4, 31)][::-1], "granite")
        for f in (-1, 1):
            m.poly([(f * 19.8, 4, 31), *[tuple(r[-1 if f > 0 else 0]) for r in rows], (f * 19.8, 4, 121)][::f], "granite")
    yield m


def chamber(city, x, y):
    """Dubai Chamber (1995): a prism of blue mirror glass, cut to an edge towards the water."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, deep = box_of(ring)
    g, m = city.ground(x, y), Model("Dubai Chamber", near=10000, clear=[ccw(ring)])
    with m.at(*c, g, turn):
        m.prism(rect(-long / 2, long / 2, -deep / 2, deep / 2), -1, 9, "granite", "sandpale")
        plan = np.array([(-24, -13), (22, -15), (27, 0), (22, 15), (-24, 13)], float)
        m.prism(plan, 9, 78, "azure", foot=9)
        tops = np.array([(x_, y_, 78 + 17 * (x_ + 24) / 51) for x_, y_ in plan])
        m.loft([LEVEL(plan, 78), tops], "azure", foot=9)
        m.poly(tops, "trimblue")
        m.solid(plan, -1, 92)
    yield m


def golfball(name, high, r, wall="smoke"):
    """An Etisalat tower, with the great ball on its roof."""
    def build(city, x, y):
        ring = smallest(city, x, y)
        g, m = city.ground(x, y), Model(name, near=14000, clear=[ring])
        m.prism(fine(ring, 100), g, g + high, wall, "gravel", foot=g)
        skyline.fins(m, ring, g + 8, g + high, 5.0, 0.5, "trimwhite", 0.5)
        skyline.bands(m, ring, g + 8, g + high, 14.4, 0.4, 0.8, "trimwhite")
        c, _ = skyline.heart(ring)
        m.lathe([(r * 0.62, g + high), (r * 0.5, g + high + r * 0.5)], "trimwhite", 18, *c)
        a = np.linspace(-math.pi / 2, math.pi / 2, 13)
        m.lathe([(r * math.cos(t), g + high + r * 1.3 + r * math.sin(t)) for t in a], "trimwhite", 26, *c)
        with m.detail(1):
            for t in a[1:-1:2]:
                m.tube([(c[0] + (r + 0.06) * math.cos(t) * math.cos(w), c[1] + (r + 0.06) * math.cos(t) * math.sin(w), g + high + r * 1.3 + r * math.sin(t)) for w in np.linspace(0, 2 * math.pi, 25)], 0.16, "trimgrey", 4)
        m.solid(ring, g, g + high)
        m.solid(circle(r * 0.8, 8, *c), g + high, g + high + 2.2 * r)
        yield m
    return build


def opus(city, x, y):
    """The Opus (2019) by Zaha Hadid: two towers of mirror glass that read as one cube, with a void melted through its middle."""
    ring = city.outline(x, y, 1.0)
    c, turn, _, _ = box_of(ring)
    g, m = city.ground(x, y), Model("The Opus", near=12000, clear=[ccw(ring)])
    t = np.linspace(0, 2 * math.pi, 25)[:-1]
    void = lambda k: np.array([((19 + 5 * math.sin(2 * a + 0.6) + k) * math.cos(a) + 3, (27 + 6 * math.cos(3 * a) + k) * math.sin(a) + 54) for a in t])
    with m.at(*c, g, turn):
        m.prism(rect(-52, 52, -32, 32), -1, 14, "opusglass", "deckway", foot=0)
        for v, f, k in ((-25, 1, 0.0), (25, -1, 5.0)):
            outer = [(-46, v, 14), (46, v, 14), (46, v, 95), (-46, v, 95)]
            m.poly(outer[::f], "opusglass", [[(a, v, b) for a, b in void(k)][::-f]])
        a_, b_ = void(0.0), void(5.0)
        rows = [np.column_stack([a_ * (1 - s) + b_ * s + np.array([2.5 * math.sin(math.pi * s), 0]), np.full(len(t), -25 + 50 * s)])[:, [0, 2, 1]] for s in np.linspace(0, 1, 6)]
        m.loft(rows, "voidglass", True)
        m.loft([r[::-1] for r in rows], "voidglass", True)
        for u, f in ((-46, -1), (46, 1)):
            m.faces([[(u, -25, 14), (u, 25, 14), (u, 25, 95), (u, -25, 95)][::f]], "opusglass")
        m.flat(rect(-46, 46, -25, 25), 95, "gravel")
        for x0, x1, z0, z1 in ((-46, -18, 14, 95), (26, 46, 14, 95), (-18, 26, 14, 26), (-18, 26, 84, 95)):
            m.solid(rect(x0, x1, -25, 25), z0, z1)
        m.solid(rect(-52, 52, -32, 32), -1, 14)
    yield m


def gate(city, x, y):
    """The Gate of the financial centre (2004): a cube of pale stone with a doorway through it, fifteen floors high."""
    ring = city.outline(x, y, 1.0)
    c, turn, _, _ = box_of(ring)
    g, m = city.ground(x, y), Model("DIFC Gate", near=10000, clear=[ccw(ring)])
    if abs(((turn - 62) + 90) % 180 - 90) > 45:
        turn += 90
    with m.at(*c, g, turn):
        for y0, y1 in ((-31, -14), (14, 31)):
            m.box(-31, 31, y0, y1, -1, 52, "difcstone", "granite")
            m.solid(rect(-31, 31, y0, y1), -1, 64)
        m.box(-31, 31, -31, 31, 52, 62, "difcstone", "granite", "granite")
        m.solid(rect(-31, 31, -14, 14), 52, 64)
        m.box(-29, 29, -29, 29, 62, 66, "smoke", "pale")
        m.box(-33, 33, -33, 33, 66, 67.4, "granite", "granite", "granite")
        for y0 in (-13.8, 13.8):
            m.faces([[(-28, y0, 4), (28, y0, 4), (28, y0, 50), (-28, y0, 50)][::1 if y0 > 0 else -1]], "smoke")
        for f in (-31.2, 31.2):
            for s in (-1, 1):
                for w in np.linspace(17, 28, 4):
                    m.beam((f, s * w, 2), (f, s * w, 50), 0.5, 1.0, "granite")
        for k in range(9):
            m.beam((-33 + 8.25 * k, -33, 67), (-33 + 8.25 * k, 33, 67), 0.6, 1.6, "granite")
    yield m


def tradecentre(city, x, y):
    """Sheikh Rashid Tower (1979), 149 m, the first of Dubai's towers: a white honeycomb of concrete."""
    ring = smallest(city, x, y)
    c, turn, long, deep = box_of(ring)
    g, m = city.ground(x, y), Model("Dubai World Trade Centre tower", near=14000, clear=[ring])
    with m.at(*c, g, turn):
        u, v = max(long, 40) / 2, max(deep, 34) / 2
        m.box(-u, u, -v, v, 0, 8, "shopglass")
        m.box(-u, u, -v, v, 8, 132, "honeycomb", "gravel")
        m.box(-u * 0.86, u * 0.86, -v * 0.86, v * 0.86, 132, 143, "honeycomb", "gravel")
        m.box(-u * 0.3, u * 0.3, -v * 0.3, v * 0.3, 143, 149, "trimwhite", "gravel")
        for a, b, ahead, out, n in skyline.edges(rect(-u, u, -v, v), 4):
            for k in range(round(n / 5.2) + 1):
                p = a + ahead * n * k / round(n / 5.2) + out * 0.5
                m.beam((*p, 0), (*p, 133), 0.9, 1.1, "trimwhite")
        for z in np.arange(8, 133, 7.6):
            m.loft([LEVEL(rect(-u - 0.6, u + 0.6, -v - 0.6, v + 0.6), z), LEVEL(rect(-u - 0.6, u + 0.6, -v - 0.6, v + 0.6), z + 0.8)], "trimwhite")
        m.solid(rect(-u, u, -v, v), 0, 143)
    yield m


def dusit(city, x, y):
    """Dusit Thani (2001), 153 m: two legs that lean together like hands in a wai."""
    ring = smallest(city, x, y)
    c, turn, long, _ = box_of(ring)
    g, m = city.ground(x, y), Model("Dusit Thani", near=14000, clear=[ring])
    u = max(long, 56) / 2
    with m.at(*c, g, turn):
        for f in (-1, 1):
            inner_ = lambda z: 11 * max(0.0, 1 - z / 104) ** 0.8
            outer = lambda z: u - 9 * (z / 150) ** 2
            zs = [0, 20, 40, 60, 80, 104, 125, 142]
            rows = [np.array([(f * inner_(z), -11, z), (f * outer(z), -11, z), (f * outer(z), 11, z), (f * inner_(z), 11, z)])[::f] for z in zs]
            m.loft(rows, "azure", foot=0)
            m.flat(rows[-1][:, :2], 142, "gravel")
            for s in (-11.3, 11.3):
                m.tube([(f * (outer(z) - 0.5), s, z) for z in zs], 1.1, "trimsand", 5)
                m.tube([(f * (inner_(z) + 0.5), s, z) for z in zs[:6]], 1.1, "trimsand", 5)
            for z0, z1 in zip(zs, zs[1:]):
                m.solid(rect(*sorted((f * inner_(z0), f * outer(z0))), -11, 11), z0, z1)
        m.prism([(-u * 0.62, -8), (u * 0.62, -8), (u * 0.62, 8), (-u * 0.62, 8)], 142, 149, "azure", "trimsand")
        m.tube([(0, 0, 149), (0, 0, 158)], [0.6, 0.1], "silver", 6)
        skyline.bands(m, rect(-u, u, -11, 11), 104, 142, 14, 0.3, 1.0, "trimsand")
    yield m


def pyramid(city, x, y):
    """Raffles Dubai (2007): a hotel in the shape of a pyramid, glass from the shoulders up."""
    ring = city.outline(x, y, 1.0)
    c, turn, long, deep = box_of(ring)
    g, m = city.ground(x, y), Model("Raffles Dubai", near=12000, clear=[ccw(ring)])
    u, v = max(long, 52) / 2, max(deep, 50) / 2
    with m.at(*c, g, turn):
        at = lambda s: rect(-u * s, u * s, -v * s, v * s)
        m.loft([LEVEL(at(1.0), -1), LEVEL(at(0.82), 46)], "sandstone", foot=0)
        m.flat(at(0.82), 46, "sandpale")
        m.loft([LEVEL(at(0.78), 46), LEVEL(at(0.02), 92)], "azure", foot=46)
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            m.beam((i * u * 0.78, j * v * 0.78, 46), (0, 0, 93), 0.9, 0.9, "trimgold")
            m.beam((i * u, j * v, 0), (i * u * 0.82, j * v * 0.82, 46), 2.2, 2.2, "trimsand")
        for s0, z0, z1 in ((0.95, 0, 30), (0.82, 30, 50), (0.58, 50, 70), (0.3, 70, 88)):
            m.solid(at(s0), z0, z1)
    yield m


def arena(city, x, y):
    """Coca-Cola Arena (2019): a drum with a skin of light."""
    ring = fine(ccw(city.outline(x, y, 1.0)), 30)
    g, m = city.ground(x, y), Model("Coca-Cola Arena", near=9000, clear=[ring])
    c = ring.mean(0)
    m.prism(ring, g - 1, g + 7, "shopglass", foot=g)
    m.loft([LEVEL(c + (ring - c) * s, g + z) for s, z in ((1.0, 7), (1.05, 16), (1.02, 27), (0.9, 33))], "arenablack", True)
    m.loft([LEVEL(c + (ring - c) * s, g + z) for s, z in ((0.9, 33), (0.55, 36.5), (0.15, 38))], "roofsilver", True)
    for s, z in ((1.052, 12), (1.056, 18), (1.045, 24)):
        m.tube([(*p, g + z) for p in np.vstack([c + (ring - c) * s, (c + (ring - c) * s)[:1]])], 0.4, "redlamp", 5)
    m.solid(ring, g - 1, g + 36)
    yield m


def controltower(city, x, y):
    """Dubai International's tower, 87 m: a white stem that flares at its foot, like a palm's, under a round cab."""
    g, m = city.ground(x, y), Model("Dubai Airport Tower", near=12000, clear=[circle(12, 10, x, y)])
    curve = [(13, 0), (9.2, 8), (6.8, 20), (5.6, 38), (5.2, 58), (6.2, 66), (9.4, 71)]
    m.lathe([(4.2, g - 0.5), (4.2, g + 70)], "trimwhite", 16, x, y)
    for k in range(12):  # two sets of ribs cross each other round the stem
        for f in (-1, 1):
            m.tube([(x + r * math.cos(math.radians(30 * k + f * z * 1.6)), y + r * math.sin(math.radians(30 * k + f * z * 1.6)), g + z) for r, z in curve], 0.42, "trimwhite", 5)
    m.lathe([(9.4, g + 71), (10.4, g + 73), (10.4, g + 74.4), (8.4, g + 74.6)], "trimwhite", 24, x, y)
    m.lathe([(8.2, g + 74.6), (9.3, g + 79.2)], "midnight", 24, x, y, foot=g + 74)
    m.lathe([(10.2, g + 79.2), (10.2, g + 80.2), (4.0, g + 82.4), (3.4, g + 84)], "trimwhite", 24, x, y)
    m.tube([(x, y, g + 84), (x, y, g + 91)], [0.4, 0.08], "red", 6)
    m.solid(circle(5.5, 10, x, y), g, g + 70)
    m.solid(circle(10, 10, x, y), g + 70, g + 84)
    yield m


def metro(city):
    """The stations of Dubai's metro under their golden shells, wherever the map has one over the ground."""
    from build_beam_city import WIDTH, overture
    for row in overture("building"):
        if row["class"] != "train_station" or not 1900 < row["shape"].area < 7500:
            continue
        p = row["shape"].representative_point()
        x, y = p.x - WIDTH / 2, WIDTH / 2 - p.y
        if max(abs(x), abs(y)) > WIDTH / 2 - 5:
            continue
        ring = city.outline(x, y, 1.0)
        c, turn, long, deep = box_of(ring)
        g, m = city.ground(x, y), Model(f"Metro station at {x:.0f}, {y:.0f}", near=8000, clear=[ccw(ring)])
        long, deep = min(long, 142.0), min(max(deep, 26.0), 34.0)
        with m.at(*c, g, turn):
            m.box(-long * 0.36, long * 0.36, -8, 8, -0.5, 7.5, "shopglass", "pale")
            shell = lambda u: (deep / 2 * max(0.05, 1 - abs(2 * u / long) ** 2.6) ** 0.5, 7.5 + 12.5 * max(0.02, 1 - abs(2 * u / long) ** 2.2) ** 0.55)
            us, a = np.linspace(-long / 2, long / 2, 19), np.linspace(-0.28, math.pi + 0.28, 13)
            at = lambda u, t: (u, shell(u)[0] * math.cos(t), 7.5 + (shell(u)[1] - 7.5) * max(-0.2, math.sin(t)))
            for i, (u0, u1) in enumerate(zip(us, us[1:])):
                quads = [[at(u0, a[j]), at(u1, a[j]), at(u1, a[j + 1]), at(u0, a[j + 1])] for j in range(12)]
                glass = 2 if i % 3 == 1 else 0  # bands of skylight between the plates of gold
                m.faces([q for j, q in enumerate(quads) if not (glass and 3 <= j <= 8)], "metrogold", smooth=True)
                m.faces([q for j, q in enumerate(quads) if glass and 3 <= j <= 8], "ice", smooth=True)
                m.faces([q[::-1] for q in quads], "trimsand", smooth=True)
                m.solid([(u0, -shell(u0)[0]), (u1, -shell(u1)[0]), (u1, shell(u1)[0]), (u0, shell(u0)[0])], 6, float(max(shell(u0)[1], shell(u1)[1])))
            for u in np.linspace(-long * 0.3, long * 0.3, 5):
                m.beam((u, 0, 0), (u, 0, 8), 2.2, 2.2, "concrete")
            m.solid(rect(-long * 0.36, long * 0.36, -8, 8), -0.5, 7.5)
        yield m


# Every other tower.

# Districts as south, west, north and east, and the looks of their towers. The first that holds a tower counts.
DISTRICTS = [
    (25.0690, 55.1250, 25.0837, 55.1412, ("jbr",)),                                               # Jumeirah Beach Residence
    (25.0690, 55.1330, 25.0960, 55.1560, ("azureframe", "whitebalcony", "beigeblue", "icefins", "lagoonframe", "azureband", "peachbalcony")),     # the Marina
    (25.0600, 55.1360, 25.0830, 55.1580, ("smokeband", "azurefins", "beigeblue", "whiteribbon", "icefins", "bronzefins")),  # Jumeirah Lakes Towers
    (25.0880, 55.1660, 25.1030, 55.1850, ("lagoonframe", "azurefins", "greyribbon", "beigeblue")),        # Barsha Heights
    (25.1870, 55.2590, 25.1950, 55.2680, ("executive",)),                                         # the Executive Towers
    (25.1900, 55.2660, 25.2030, 55.2860, ("whitebalcony", "beigeblue", "icefins", "sandbalcony", "smokeband")),       # Downtown
    (25.1700, 55.2480, 25.1950, 55.3050, ("azurefins", "midnightfins", "smokeband", "icefins", "lagoonframe", "azureband", "bronzefins")),  # Business Bay
    (25.1990, 55.2640, 25.2330, 55.2960, ("whiteribbon", "azureband", "icefins", "beigeblue", "azureframe", "smokeband", "greyribbon", "bronzefins")),  # Sheikh Zayed Road
    (25.1980, 55.3350, 25.2130, 55.3560, ("whitebalcony", "icefins", "azureband")),                # Creek Harbour
    (25.2400, 55.2800, 25.2950, 55.3500, ("whiteribbon", "tanribbon", "beigeblue", "peachbalcony", "lagoonframe")),  # Deira and Bur Dubai
    (25.2950, 55.3450, 25.3500, 55.4000, ("beigeblue", "whiteribbon", "azureband", "peachbalcony", "whitebalcony", "lagoonframe", "sandbalcony")),  # Sharjah by the lagoons
    (25.3800, 55.4200, 25.4300, 55.5000, ("whitebalcony", "azureband", "beigeblue", "tanribbon")),        # Ajman
]
USUAL = ("beigeblue", "whiteribbon", "tanribbon", "whitebalcony", "azureband", "greyribbon")
# wall, strip of glass in the middle of long walls, trim, and what else: balconies, fins, bands, frame, and the ways their tops may end
LOOKS = {
    "jbr": ("jbrwall", "azure", "jbrlight", dict(balcony=True), ("castle",)),
    "azureframe": ("azure", None, "trimwhite", dict(frame=5.2), ("screen", "spire", "arch")), "lagoonframe": ("lagoon", None, "trimwhite", dict(frame=5.6), ("screen", "slant")),
    "whitebalcony": ("whitewall", "azure", "trimwhite", dict(balcony=True), ("steps", "pergola", "screen")), "peachbalcony": ("peachwall", "lagoon", "trimsand", dict(balcony=True), ("pergola", "steps")),
    "sandbalcony": ("sandstone", "smoke", "trimsand", dict(balcony=True), ("steps", "pergola")), "beigeblue": ("beigewall", "azure", "trimsand", dict(balcony=True, band=14.4), ("steps", "screen", "pergola")),
    "icefins": ("ice", None, "silver", dict(fins=3.0), ("slant", "screen", "spire")), "azurefins": ("azure", None, "silver", dict(fins=3.2), ("screen", "slant")), "midnightfins": ("midnight", None, "trimgrey", dict(fins=3.0), ("screen", "slant")),
    "bronzefins": ("tintbronze", None, "trimbrown", dict(fins=3.4), ("screen",)), "smokeband": ("smoke", None, "silver", dict(band=7.2), ("screen", "slant")), "azureband": ("azure", None, "trimwhite", dict(band=7.0), ("screen", "arch", "spire")),
    "whiteribbon": ("ribbon", "azure", "trimwhite", dict(), ("screen", "steps")), "tanribbon": ("ribbontan", "tintbronze", "trimsand", dict(), ("screen", "steps")), "greyribbon": ("greyrender", "smoke", "trimgrey", dict(band=10.8), ("screen", "pergola")),
    "executive": ("beigewall", "azure", "trimsand", dict(balcony=True, band=10.8), ("steps",)),
}


def crown(m, kind, ring, z, wall, trim, rng):
    """How a tower ends. Returns how much higher it is for it."""
    c, room = skyline.heart(ring)
    size = math.sqrt(area(ring))
    if kind in ("screen", "castle"):  # walls carried past the roof
        up = 5.0 if kind == "screen" else 6.5
        m.prism(shrink(ring, 0.4), z, z + up, wall, foot=z)
        m.loft([LEVEL(shrink(ring, -0.3), z + up - 0.9), LEVEL(shrink(ring, -0.3), z + up + 0.2)], trim)
        m.loft([LEVEL(shrink(ring, 1.1)[::-1], z), LEVEL(shrink(ring, 1.1)[::-1], z + up)], trim)
        if kind == "castle":  # the pale gables and posts on top of every tower by the beach
            for a, b, ahead, out, n in skyline.edges(ring, 6):
                for k in range(max(1, int(n // 5))):
                    p = a + ahead * (n * (k + 0.5) / max(1, int(n // 5)))
                    m.box(p[0] - 1.1, p[0] + 1.1, p[1] - 1.1, p[1] + 1.1, z + up, z + up + 3.2, trim)
            core = skyline.inner(ring, 0.46)
            m.prism(core, z, z + 13, wall, foot=z)
            m.loft([LEVEL(shrink(core, -1), z + 13), LEVEL(core.mean(0) + (core - core.mean(0)) * 0.2, z + 18)], trim)
            return 18
        return up
    if kind == "steps":
        for k, s in enumerate((0.74, 0.5, 0.28)):
            step = skyline.inner(ring, s)
            m.prism(step, z + 4.2 * k, z + 4.2 * (k + 1), wall, trim, foot=z)
        return 12.6
    if kind == "slant":
        way = np.array([math.cos(1.1), math.sin(1.1)])
        along = (ring - c) @ way
        tops = z + 1 + min(18.0, size * 0.55) * (along - along.min()) / max(1, np.ptp(along))
        m.loft([LEVEL(ring, z), np.column_stack([ring, tops])], wall, foot=z)
        m.poly(np.column_stack([ring, tops]), trim)
        return float(tops.max() - z)
    if kind == "arch":
        _, turn, long, _ = box_of(ring)
        with m.at(*c, z, turn):
            for v in (-room * 0.6, room * 0.6):
                m.tube([(long * 0.46 * math.cos(t), v, long * 0.34 * math.sin(t)) for t in np.linspace(0, math.pi, 13)], 0.9, trim, 6)
            for t in np.linspace(0.3, math.pi - 0.3, 6):
                m.beam((long * 0.46 * math.cos(t), -room * 0.6, long * 0.34 * math.sin(t)), (long * 0.46 * math.cos(t), room * 0.6, long * 0.34 * math.sin(t)), 0.5, 0.5, trim)
        return long * 0.34
    if kind == "pergola":
        big = shrink(ring, 0.8)
        for p in big:
            m.beam((*p, z), (*p, z + 5.5), 0.9, 0.9, trim)
        m.loft([LEVEL(big, z + 5.0), LEVEL(big, z + 6.2)], trim)
        m.loft([LEVEL(big[::-1], z + 5.0), LEVEL(big[::-1], z + 6.2)], trim)
        return 6.2
    m.prism(skyline.inner(ring, 0.5), z, z + 7, wall, trim, foot=z)
    m.tube([(*c, z + 7), (*c, z + 14), (*c, z + 34)], [1.3, 0.8, 0.12], "silver", 7)
    return 34


def dress(m, ring, z0, z1, look, rng, g):
    """The walls of one part of a tower."""
    wall, strip, trim, extra, _ = LOOKS[look]
    m.prism(ring, z0, z1, wall, "gravel", foot=g)
    m.solid(ring if len(ring) < 24 else ring[::2], z0, z1 + 1)
    start = max(z0, g + 6)
    if start >= z1 - 6:
        return
    for a, b, ahead, out, n in skyline.edges(ring, 9):
        if strip and n > 11:
            panel(m, a, b, 0.38, 0.62, start, z1, strip, 0.22, g)
            for s in (0.38, 0.62):
                p = a + (b - a) * s + out * 0.35
                m.faces([[(*(p - ahead * 0.45), start), (*(p + ahead * 0.45), start), (*(p + ahead * 0.45), z1), (*(p - ahead * 0.45), z1)]], trim)
        if extra.get("frame"):
            k = max(1, round(n / extra["frame"]))
            for i in range(k + 1):
                p = a + ahead * n * i / k
                q = [p - ahead * 0.45, p + ahead * 0.45, p + ahead * 0.45 + out * 0.8, p - ahead * 0.45 + out * 0.8]
                m.faces([[(*q[3], start), (*q[2], start), (*q[2], z1), (*q[3], z1)], [(*q[0], start), (*q[3], start), (*q[3], z1), (*q[0], z1)], [(*q[2], start), (*q[1], start), (*q[1], z1), (*q[2], z1)]], trim)
    if extra.get("fins"):
        skyline.fins(m, ring, start, z1, extra["fins"], 0.5, trim, 0.3)
    every = extra.get("band") or (28.8 if extra.get("frame") or extra.get("fins") else 0)
    if every:
        big = shrink(ring, -0.35)
        for z in np.arange(start + every, z1 - 3, every):
            m.loft([LEVEL(big, z), LEVEL(big, z + 0.9)], trim)
    if extra.get("balcony"):
        skyline.balconies(m, ring, start, z1, 6.4, trim, 1.6, 0.46, 11.0)
    if z1 - g > 110:  # the floors with the machines
        for s in (0.34, 0.67):
            z = g + (z1 - g) * s
            if z0 < z - 3 and z + 3 < z1:
                m.loft([LEVEL(shrink(ring, -0.4), z - 2), LEVEL(shrink(ring, -0.4), z + 2)], "louvre")


def towers(city, models, least):
    """Every other tower over `least` metres on its mapped outline, in a look of its district."""
    from build_beam_city import MAP, convert
    taken = shapely.STRtree([shapely.make_valid(shapely.Polygon(r)) for m in models for r in m.clear])
    for x, y, _ in city.tall(least):
        ring = city.outline(x, y)
        if len(taken.query(shapely.Polygon(ring), predicate="intersects")) or not 200 < area(ring) < 14000 or np.linalg.norm(np.ptp(ring, 0)) > 290:
            continue
        parts = [part for part in skyline.merge(city.parts(x, y)) if np.linalg.norm(np.ptp(part[0], 0)) < 300]  # a mall below stays as it is
        if not parts:
            continue
        lon, lat = (float(v[0]) for v in convert(MAP, [x], [y], "EPSG:4326"))
        pick = int(abs(x)) * 31 + int(abs(y)) * 17
        looks = next((some for s, w, n, e, some in DISTRICTS if s < lat < n and w < lon < e), USUAL)
        look, rng = looks[pick // 7 % len(looks)], np.random.default_rng(pick)
        m = Model(f"Tower at {x:.0f}, {y:.0f}", clear=[r for r, _, _ in parts], near=2600)
        g, top = min(z0 for _, z0, _ in parts), max(z1 for _, _, z1 in parts)
        for part, z0, z1 in parts:
            part = shapely.simplify(shapely.make_valid(shapely.Polygon(part)), 0.35)
            if part.geom_type != "Polygon" or part.area < 20:
                continue
            part = rim(part)
            if z1 - g < 34 and top - g > 60:  # the podium: shops below, car parks behind louvres above them
                m.prism(part, z0, min(z1, max(z0 + 1, g + 6)), "shopglass", foot=g)
                if z1 > g + 6:
                    m.prism(part, max(z0, g + 6), z1, "podium", "deckway", foot=g)
                    cornice(m, part, z1 - 0.6, 0.3, 0.7, LOOKS[look][2])
                m.solid(part, z0, z1)
                if z1 - g < 30 and area(part) > 900:
                    spot, room = skyline.heart(part)
                    if room > 9 and not any(shapely.Polygon(r).contains(shapely.Point(spot)) for r, _, up in parts if up > z1 + 5):
                        m.box(spot[0] - 5, spot[0] + 5, spot[1] - 3, spot[1] + 3, z1, z1 + 0.25, "pool")
                continue
            dress(m, part, z0, z1, look, rng, g)
            if z1 > top - 6:
                ends = LOOKS[look][4]
                up = crown(m, ends[pick // 5 % len(ends)], part, z1, LOOKS[look][0], LOOKS[look][2], rng) if area(part) > 160 else 0
                if area(part) > 250:
                    skyline.plant(m, part, z1, rng)
                if z1 - g > 130 and pick % 4 == 0 and skyline.heart(part)[1] > 9:
                    pad(m, *skyline.heart(part)[0], z1 + 5, 8.5)
                with m.detail(1):
                    c, _ = skyline.heart(part)
                    m.tube([(*c, z1), (*c, z1 + up + 6)], 0.1, "steel", 4)
                    m.lathe([(0.15, z1 + up + 6), (0.3, z1 + up + 6.3), (0.15, z1 + up + 6.7)], "redlamp", 6, *c)
            elif area(part) > 250:
                skyline.plant(m, part, z1, rng)
        if m.runs:
            yield m
