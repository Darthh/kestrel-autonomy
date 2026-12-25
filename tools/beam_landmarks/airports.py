"""San Diego International and the county's smaller civil airfields: terminals, jet bridges, towers, hangars, and the aircraft where the
2024 photo shows them. stands.json holds the light aircraft found in the photo (east, north, the way they point, length), the hangars
(a point in each and the way its doors face) and OpenStreetMap's jet bridges."""
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import shapely

from . import planes, skyline
from .civic import cornice, parapet, rect
from .kit import Model, ccw, circle, shrink
from .pieces import block, box_of, fine, halves, put, units, words
from .planes import nose_tail, park

STANDS = json.loads((Path(__file__).parent / "stands.json").read_text(encoding="utf-8"))


def terminal(m, city, ring, high, roof="whiteroof", base=4.6, out=1.4, fins=9.0, glass="clearoffice", seed=1, share=0.002):
    """A passenger terminal: a plain ground floor with doors for the ramp, glass above, and a roof that stands out all round."""
    ring = fine(ccw(np.asarray(ring, float)))
    g = min(city.ground(*p) for p in ring)
    m.clear.append(ring)
    for part in halves(ring):
        m.prism(part, g - 0.6, g + base, "blankwall", foot=g)
        m.prism(part, g + base, g + high - 0.9, glass, foot=g + base)
    cornice(m, ring, g + base - 0.3, 0.35, 0.6, "pale")
    if fins:
        skyline.fins(m, ring, g + base, g + high - 0.9, fins, 0.5, "white", 0.3)
    big = shrink(ring, -out)
    big = big if shapely.Polygon(big).is_valid else ring
    for part in halves(big):
        m.prism(part, g + high - 0.9, g + high, "white", roof, "pale")
    with m.detail(1):  # roll-up doors of the baggage rooms
        for a, b, ahead, side, length in skyline.edges(ring, 16):
            for u in np.arange(6, length - 6, 13.0):
                p, q = a + ahead * u + side * 0.06, a + ahead * (u + 4.2) + side * 0.06
                m.faces([[(*p, g), (*q, g), (*q, g + 3.6), (*p, g + 3.6)]], "seatgrey")
    units(m, ring, g + high, seed, share)
    m.solid(ring, g - 0.6, g + high)
    return ring, g


def skylight(m, x, y, z, r, drum=1.6, glass="copperglass"):
    """A round lantern on a roof: a white drum under a shallow glass dome with ribs."""
    m.lathe([(r + 0.7, z), (r + 0.7, z + drum), (r, z + drum)], "white", 28, x, y, smooth=False)
    m.dome(r, r * 0.34, z + drum, glass, 24, x, y, 3)
    with m.detail(1):
        for k in range(8):
            a = math.radians(45 * k)
            m.tube([(x + r * math.cos(t) * math.cos(a), y + r * math.cos(t) * math.sin(a), z + drum + r * 0.34 * math.sin(t) + 0.06) for t in np.linspace(0, math.pi / 2, 5)], 0.09, "white", 4)


def bridge(m, city, points, rings, deck=4.4):
    """A jet bridge along the mapped line: a round room by the terminal, a tunnel in two sections, wheels, and the cab at the aircraft's door."""
    p = np.asarray(points, float)
    near = min(rings, key=lambda r: r.distance(shapely.LineString(p)))
    if near.distance(shapely.Point(p[0])) < near.distance(shapely.Point(p[-1])):
        p = p[::-1]
    g = city.ground(*p[0])
    end, root = p[0], p[-1]
    way = root - p[1] if len(p) > 2 else root - end
    way = way / np.linalg.norm(way)
    room = root - way * 2.4
    cab = p[1] if len(p) > 2 and np.linalg.norm(p[1] - end) > 1.0 else end + way * 2.0
    m.prism(circle(2.3, 10, *room), g + deck - 0.7, g + deck + 2.9, "pale", "white", "pale")
    m.tube([(*room, g), (*room, g + deck - 0.6)], 0.55, "steel", 8)
    m.beam((*root, g + deck + 1.1), (*room, g + deck + 1.1), 2.8, 3.0, "concrete")
    half = cab + (room - cab) * 0.52
    m.beam((*room, g + deck + 1.1), (*half, g + deck + 0.9), 3.1, 3.1, "pale")
    m.beam((*half, g + deck + 0.9), (*cab, g + deck + 0.7), 2.6, 2.7, "concrete")
    away = end - cab
    away = away / max(np.linalg.norm(away), 0.1)
    m.beam((*(cab - away * 1.6), g + deck + 0.8), (*(cab + away * 2.2), g + deck + 0.8), 3.3, 3.2, "seatgrey")
    leg = cab + (half - cab) * 0.35
    m.box(leg[0] - 0.35, leg[0] + 0.35, leg[1] - 0.35, leg[1] + 0.35, g, g + deck - 0.4, "steel")
    with m.detail(1):
        m.beam((*(leg - (1.4, 0)), g + 0.5), (*(leg + (1.4, 0)), g + 0.5), 0.5, 1.0, "yellow")
        for a, b, w in ((room, half, 1.57), (half, cab, 1.32)):  # a strip of windows down both sides
            d = (b - a) / np.linalg.norm(b - a)
            n = np.array([-d[1], d[0]]) * w
            z = g + deck + 1.5
            for f in (1, -1):
                q = [(*(a + n * f), z), (*(b + n * f), z - 0.2), (*(b + n * f), z + 0.6), (*(a + n * f), z + 0.8)]
                m.faces([q[::-f]], "pane")
    m.solid([room + (-1.8, -1.8), room + (1.8, -1.8), cab + (1.8, 1.8), cab + (-1.8, 1.8)], g + deck - 0.7, g + deck + 2.6)


def controltower(m, x, y, g, high, wide=5.0, shaft="concrete", sides=8, base=None):
    """A control tower: the shaft, a gallery, and a cab whose glass leans outwards, under a roof with aerials."""
    cab = high - 5.4
    m.lathe([(wide * 0.62, g - 0.5), (wide * 0.56, g + cab - 4.5), (wide * 0.9, g + cab - 1.2)], shaft, sides, x, y, smooth=False)
    m.prism(circle(wide * 1.05, sides, x, y), g + cab - 1.2, g + cab, "white", "gravel", "pale")
    m.lathe([(wide * 0.82, g + cab), (wide * 0.82, g + cab + 0.9)], "white", sides, x, y, smooth=False)
    m.lathe([(wide * 0.82, g + cab + 0.9), (wide * 0.99, g + cab + 3.7)], "darkglass", sides, x, y, smooth=False, foot=g + cab)
    m.prism(circle(wide * 1.1, sides, x, y), g + cab + 3.7, g + cab + 4.4, "white", "pale", "pale")
    m.lathe([(0.9, g + cab + 4.4), (0.9, g + cab + 5.4)], "pale", 8, x, y)
    with m.detail(1):
        ring = circle(wide * 1.03, sides, x, y)
        m.rail([(*p, g + cab) for p in np.vstack([ring, ring[:1]])], 1.05, "steel", 2, 2)
        for a, b in zip(circle(wide * 0.84, sides, x, y), circle(wide * 1.0, sides, x, y)):
            m.beam((*a, g + cab + 0.9), (*b, g + cab + 3.7), 0.16, 0.16, "white")
        for k, (u, v, h) in enumerate(((0.6, 0.3, 5.0), (-0.5, 0.5, 3.6), (0.1, -0.7, 6.2))):
            m.tube([(x + u * wide, y + v * wide, g + cab + 4.4), (x + u * wide, y + v * wide, g + cab + 4.4 + h)], 0.05, "steel", 4)
        m.lathe([(0.15, g + high + 0.6), (0.32, g + high + 0.9), (0.1, g + high + 1.2)], "redlamp", 6, x, y)
        for z in np.arange(6, cab - 6, 5):
            m.box(x + wide * 0.5, x + wide * 0.62, y - 0.5, y + 0.5, g + z, g + z + 1.3, "pane")
    m.solid(circle(wide * 0.6, 8, x, y), g - 0.5, g + cab - 2)
    m.solid(circle(wide, 8, x, y), g + cab - 2, g + high)


def windsock(m, city, x, y):
    g = city.ground(x, y)
    m.tube([(x, y, g), (x, y, g + 6.2)], 0.09, "steel", 5)
    m.tube([(x, y, g + 6.0), (x + 1.2, y + 0.3, g + 5.8), (x + 3.6, y + 0.8, g + 5.2)], [0.45, 0.4, 0.2], "orange", 8)
    m.tube([(x + 1.2, y + 0.3, g + 5.8), (x + 2.2, y + 0.52, g + 5.56)], [0.42, 0.33], "white", 8)


def beacon(m, city, x, y, high=15.0):
    """The airfield's turning light, on a lattice mast."""
    g = city.ground(x, y)
    for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        m.beam((x + 1.3 * i, y + 1.3 * j, g), (x + 0.5 * i, y + 0.5 * j, g + high), 0.12, 0.12, "red")
        with m.detail(1):
            for a, b in ((0, 0.33), (0.33, 0.66), (0.66, 1.0)):
                w = lambda t: 1.3 - 0.8 * t
                m.beam((x + w(a) * i, y + w(a) * j, g + high * a), (x - w(b) * j, y + w(b) * i, g + high * b), 0.07, 0.07, "white")
    m.box(x - 0.8, x + 0.8, y - 0.8, y + 0.8, g + high, g + high + 0.2, "steel")
    m.lathe([(0.45, g + high + 0.2), (0.45, g + high + 1.3), (0.1, g + high + 1.6)], "greenlamp", 8, x, y)


def fuel(m, city, x, y, turn=0.0, tanks=2):
    """A self-service fuel island: tanks on a slab, pumps and a sign."""
    with m.at(x, y, city.ground(x, y), turn):
        m.box(-6, 6, -3, 3, 0, 0.25, "concrete")
        for k in range(tanks):
            m.tube([(-4.8, 1.4 - 2.8 * k, 1.75), (3.2, 1.4 - 2.8 * k, 1.75)], 1.2, "white", 12, True)
        with m.detail(1):
            m.box(4.2, 4.9, -0.6, 0.6, 0.25, 1.9, "red")
            m.box(5.4, 5.5, -1.0, 1.0, 1.6, 3.0, "southwest")
        m.solid(rect(-6, 5, -3, 3), 0, 3)


def runway(name, city, a, b, wide, every=60.0):
    """The lamps along both edges of a runway, and at its ends the bars of red and green, on frangible posts."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    long = np.linalg.norm(b - a)
    u = (b - a) / long
    v = np.array([-u[1], u[0]])

    def bulb(material):
        def build(s):
            s.box(-0.05, 0.05, -0.05, 0.05, 0, 0.3, "yellow")
            s.lathe([(0.14, 0.28), (0.16, 0.42), (0.04, 0.55)], material, 5)
        return build
    spots = defaultdict(list)
    for d in np.arange(0, long + 1, every):
        for f in (-1, 1):
            spots[int(d // 600)].append(("edge", a + u * d + v * f * (wide / 2 + 1.0)))
    for d, kind, off in ((-1.5, "far", 0), (long + 1.5, "far", 1)):
        for k in np.linspace(-0.5, 0.5, 10):
            spots[int(max(0, min(d, long)) // 600)].append((kind, a + u * d + v * k * wide))
    for k, list_ in spots.items():
        m = Model(f"{name} lights {k + 1}", near=5000)
        with m.detail(1):
            for kind, p in list_:
                m.place(m.part(kind, bulb("bulbs" if kind == "edge" else "greenlamp")), *p, city.ground(*p))
        yield m


def by_square(items, size=460.0):
    """Things sorted into squares, so that each model stays small enough to cull by itself."""
    cells = defaultdict(list)
    for item in items:
        cells[int(item[0] // size), int(item[1] // size)].append(item)
    return [cells[key] for key in sorted(cells)]


def shed(m, city, x, y, face, seed):
    """A hangar on the survey's outline. A long narrow one is a row of T-hangars, with doors down both sides."""
    ring = ccw(city.outline(x, y, 0.6))
    m.clear.append(ring)
    g = min(city.ground(*p) for p in ring)
    c, turn, long, wide = box_of(ring)
    tall = max((z1 for _, _, z1 in city.parts(x, y)), default=0) - g
    rng = np.random.default_rng(seed)
    wall = ("hangarwall", "stucco2", "hangarwall", "bridgeblue")[rng.integers(4)]
    row = long > 3.2 * wide and wide < 24
    high = min(max(3.6 if row else 5.2, tall - 0.8), 13.0) if tall > 2 else (4.0 if row else 6.0)
    rise = wide * (0.07 if row else 0.09)
    away = (face - turn + 45) % 360 // 90  # which wall looks the way the doors face
    with m.at(*c, g, turn):
        body = rect(-long / 2, long / 2, -wide / 2, wide / 2)
        m.prism(body, -0.6, high, wall, foot=0)
        m.gable(-long / 2, long / 2, -wide / 2, wide / 2, high, rise, "whiteroof", wall, 0.3)
        sides = ((0, wide / 2, 180, long), (0, -wide / 2, 0, long)) if row else {0: ((long / 2, 0, 90, wide),), 1: ((0, wide / 2, 180, long),), 2: ((-long / 2, 0, -90, wide),), 3: ((0, -wide / 2, 0, long),)}[int(away)]
        for x0, y0, a, span in sides:
            with m.at(x0, y0, 0, a), m.detail(1):
                n = max(1, round(span / (13.0 if row else 22.0)))
                for k in range(n):
                    u = -span / 2 + span * (k + 0.5) / n
                    w = span / n * 0.43
                    m.box(u - w, u + w, -0.14, 0.02, 0.05, high * 0.86, "silver" if (k + seed) % 3 else "pale")
                    with m.detail(2):
                        for t in np.linspace(-w, w, 5)[1:-1]:
                            m.box(u + t - 0.05, u + t + 0.05, -0.2, -0.13, 0.05, high * 0.86, "seatgrey")
        with m.detail(1):
            for u in np.arange(-long / 2 + 5, long / 2 - 3, 9):
                for f in (-1, 1):
                    y0 = f * wide * 0.25
                    m.box(u, u + 2.6, y0 - 0.5, y0 + 0.5, high + rise * 0.5, high + rise * 0.5 + 0.12, "railglass")
        m.solid(body, -0.6, high + rise * 0.5)


def airfield(city, name, title, extra=()):
    """The aircraft and hangars of a small field, from stands.json, with others given as (kind, x, y, turn)."""
    rng = np.random.default_rng(len(name))
    stand = []
    for x, y, turn, long in STANDS[name]["planes"]:
        kind = ("high", "high", "low", "low")[rng.integers(4)] if long < 9 else ("twin", "kingair")[int(long > 10.5)] if long < 14 else "citation"
        stand.append((x, y, kind + (str(rng.integers(4)) if kind in ("high", "low", "twin") else ""), turn))
    stand += [(x, y, kind, turn) for kind, x, y, turn in extra]
    items = [(x, y, "plane", (kind, turn)) for x, y, kind, turn in stand] + [(x, y, "shed", face) for x, y, face in STANDS[name]["hangars"]]
    for k, cell in enumerate(by_square(items)):
        m = Model(f"{title} {k + 1}", near=1700)
        for x, y, what, more in cell:
            if what == "plane":
                park(m, city, more[0], x, y, more[1], False)
            else:
                shed(m, city, x, y, more, int(abs(x * 3 + y)))
        yield m


# The airliners as they stood when the photo was taken: kind, nose, tail.
WEST = [("united", (5350.9, -6867.8), (5326.7, -6836.7)), ("united", (5411.5, -6863.9), (5420.1, -6825.9)), ("united", (5438.4, -6868.4), (5470.2, -6841.5)), ("wide", (5092.5, -7109.6), (5103.9, -7047.4)), ("regional", (5158.5, -7096.8), (5157.4, -7064)),
        ("plain", (5207.5, -7038), (5208.6, -7005.3)), ("alaska", (5344.7, -6983.1), (5303.2, -6985.2)), ("jetblue", (5445.3, -7100.5), (5470.9, -7072.9))]
EAST = [("american", (5579.3, -6959.6), (5553.8, -6928.5)), ("american", (5600.7, -6990.7), (5559.3, -6994.8)), ("delta", (5660.2, -6925), (5651.5, -6888)), ("american", (5633.2, -7096), (5592.8, -7081.5)), ("american", (5501.3, -7123), (5512.3, -7081.5)), ("jetblue", (5544.4, -7131.6), (5549.3, -7096)),
        ("plain", (5693, -7028.7), (5729.9, -7032.1)), ("regional", (5687.1, -7090.8), (5712.7, -7078)), ("regional", (5737.3, -6899.7), (5760.8, -6882)), ("alaska", (5761.8, -7132), (5766.5, -7094.4)), ("alaska", (5807, -7126), (5810.3, -7089.7))]
FIRST = [("southwest", (5901.9, -6955.1), (5898.8, -6923.6)), ("southwest", (5933.7, -6958.8), (5951.4, -6926.7)), ("southwest", (5963.6, -6957.6), (5995.4, -6949.5)), ("canyon", (5867.9, -7001.5), (5834.8, -6982.9)), ("southwest", (5959, -7027.7), (5989.8, -7044.2)),
         ("southwest", (6097.6, -7013.8), (6094.5, -6979.2)), ("southwest", (6079.1, -7034.3), (6058.5, -7009.7)), ("southwest", (5603.1, -6759.4), (5592.9, -6718.3))]
CARGO = [("freighter", (6975.1, -6452.2), (7005.8, -6496.2)), ("freighter", (7049.3, -6442.7), (7053.1, -6494.8)), ("parcel", (7168.8, -6603), (7171.8, -6650))]


def shuttle(m, city, name, nose, tail, busy=True):
    x, y, turn = nose_tail(nose, tail)
    park(m, city, name, x, y, turn)
    if busy:
        m.place(m.part("turnaround", planes.turnaround), x, y, city.ground(x, y), turn)


def lindbergh(city):
    """San Diego International: Terminal 2, the old Terminal 1 with its two round rooms, the new Terminal 1 and its parking plaza."""
    def bridges(m, rings, x0, x1, y0=-7400, y1=-6800):
        shapes = [shapely.Polygon(r) for r in rings]
        for line_ in STANDS["bridges"]:
            c = np.mean(line_, axis=0)
            if x0 < c[0] < x1 and y0 < c[1] < y1:
                bridge(m, city, line_, shapes)

    # Terminal 2 West (1998, 2013): a white roof with three round skylights, and sails over the kerb.
    m = Model("Terminal 2 West", near=2600)
    ring, g = terminal(m, city, city.outline(5500, -7160, 0.6), 12.6, seed=2)
    z = g + 12.6
    m.lathe([(29, z), (28.6, z + 1.8), (19.5, z + 2.8), (19, z + 1.6)], "white", 40, 5390.5, -6914.5)
    m.flat(circle(19, 40, 5390.5, -6914.5), z + 1.6, "whiteroof")
    skylight(m, 5390.5, -6914.5, z + 1.6, 8.2)
    for y in (-7115.5, -7172):
        m.lathe([(17, z), (16.6, z + 2.4), (15.8, z + 2.4)], "white", 36, 5385.8, y)
        m.flat(circle(15.9, 36, 5385.8, y), z + 2.3, "whiteroof")
        skylight(m, 5385.8, y, z + 2.3, 7.6)
    m.box(5385.0, 5386.6, -7164, -7126, z, z + 1.6, "copperglass", "copperglass")
    with m.detail(1):
        for x in np.arange(5411, 5590, 13.4):  # white canopies in a row over the kerb
            arc = [(x + 6.2 + 5.9 * math.cos(t), 7.4 + 2.0 * math.sin(t)) for t in np.linspace(math.pi, 0, 7)]
            for (x0, h0), (x1, h1) in zip(arc, arc[1:]):
                q = [(x0, -7203, g + h0 + 1.0), (x1, -7203, g + h1 + 1.0), (x1, -7190.5, g + h1 + 2.2), (x0, -7190.5, g + h0 + 2.2)]
                m.faces([q, q[::-1]], "sail")
            m.box(x - 0.2, x + 0.2, -7201.6, -7201.2, g, g + 8.4, "white")
        for x in np.arange(5420, 5585, 26):  # rows of skylights and solar panels
            m.box(x, x + 10, -7178, -7156, z + 0.4, z + 0.7, "solar")
    bridges(m, [ring], 5230, 5540)
    for plane in WEST[:3] + WEST[6:]:
        shuttle(m, city, *plane)
    yield m
    m = Model("Terminal 2 West stands", near=2600)
    for plane in WEST[3:6]:
        shuttle(m, city, *plane, plane[0] != "plain")
    for line_ in STANDS["bridges"]:
        if np.mean(line_, axis=0)[0] < 5230:
            bridge(m, city, line_, [shapely.Polygon(ring)])
    yield m

    m = Model("Terminal 2 East", near=2600)
    ring, g = terminal(m, city, city.outline(5680, -7165, 0.6), 11.4, "photo", seed=3, share=0.0035)
    z = g + 11.4
    for x, y, w in ((5663, -7169.5, 4.2), (5672.5, -7169.5, 2.4), (5682, -7168, 4.6)):
        with m.at(x, y, z, 12):
            m.box(-w, w, -4.4, 4.4, 0, 0.8, "white")
            m.loft([np.column_stack([rect(-w, w, -4.2, 4.2) * f, np.full(4, h)]) for f, h in ((1, 0.8), (0.05, 2.8))], "copperglass")
    m.prism(rect(5633, 5648, -7028, -6968), z, z + 2.4, "louvre", "hull")
    bridges(m, [ring], 5540, 5830)
    for plane in EAST:
        shuttle(m, city, *plane)
    yield m

    # The covered walk between the terminals and the car park, over the roadway.
    m = Model("Terminal 2 roadway", near=2200)
    ring = city.outline(5450, -7225, 0.6)
    m.clear.append(ring)
    g = city.ground(5450, -7225)
    m.prism(ring, g + 12.6, g + 13.6, "white", "whiteroof", "pale")
    m.prism(shrink(ring, 1.5), g + 6.2, g + 12.6, "clearoffice", foot=g + 6.2)
    m.prism(ring, g + 5.4, g + 6.2, "concrete", "concrete", "pale")
    for x in np.arange(5388, 5706, 12.6):
        for y in (-7213 if x < 5455 or 5604 < x < 5675 else -7228, -7232.5):
            m.box(x - 0.45, x + 0.45, y - 0.45, y + 0.45, g, g + 5.4, "concrete")
    m.solid(ring, g + 5.4, g + 13.6)
    for a, b in (((5390, -7196), (5400, -7213)), ((5652, -7194), (5660, -7216))):
        m.beam((*a, g + 8.6), (*b, g + 8.6), 5.0, 3.4, "clearoffice")
    garage(m, city, 5500, -7300, 10.6, 3)
    yield m

    # The old Terminal 1 (1967), still in use in the photo, west of the new one.
    m = Model("Terminal 1 (1967)", near=2600, clear=[city.outline(6000, -7110, 0.6)])
    low = lambda ring, high, seed: terminal(m, city, ring, high, "hull", 3.8, 0.8, 12.0, "clearoffice", seed, 0.004)
    hall = [(5847, -7104), (5853, -7088), (5912, -7074), (5948, -7066), (5985, -7072), (6018, -7074), (6050, -7087), (6060, -7101), (6093, -7080), (6112, -7097), (6158, -7126), (6124, -7178), (6090, -7183), (6052, -7147), (6000, -7124), (5950, -7118), (5880, -7127), (5850, -7120)]
    ring, g = low(hall, 8.6, 5)
    rooms = [ring]
    for x, y, neck in ((5919, -6997, [(5911, -7020), (5938, -7020), (5949, -7068), (5923, -7073)]), (6119, -7061, [(6096, -7074), (6114, -7086), (6096, -7098), (6078, -7090)])):
        rooms.append(low(circle(26, 28, x, y), 8.4, int(x))[0])
        rooms.append(low(neck, 7.8, int(y) % 7)[0])
        m.lathe([(3.0, g + 8.4), (3.0, g + 9.8), (0.2, g + 10.8)], "copperglass", 12, x, y - 1)
    for a, b in (((5899.7, -6979.8), (5873.5, -6960.7)), ((5914, -6972), (5908, -6951)), ((5931, -6974), (5939, -6956)), ((5937, -6978), (5971, -6959)), ((5894, -7004), (5866, -6994)), ((5945, -7007.7), (5958, -6995.3)), ((5940, -7025), (5962, -7033)), ((5911, -7029.3), (5889, -7029.3)),
                 ((6108, -7037), (6100, -7008)), ((6095, -7050), (6078, -7027)), ((6087, -7083), (6066, -7067)), ((6142, -7048), (6161, -7034)), ((6145, -7063), (6170, -7062))):
        bridge(m, city, [b, a], [shapely.Polygon(r) for r in rooms], 3.6)
    for k, plane in enumerate(FIRST):
        shuttle(m, city, *plane, k < 7)
    yield m

    # The new Terminal 1 (2025): a tall glass hall under a sweeping white roof, and the concourse that runs on east.
    m = Model("Terminal 1", near=3000)
    whole = city.outline(6300, -7170, 0.6)
    g = min(city.ground(*p) for p in whole)
    axis = np.array([6741.0 - 6182.5, -7265.3 + 7105.8])
    axis /= np.linalg.norm(axis)
    hall = [(6182.5, -7105.8), (6163.3, -7172.1), (6171.0, -7174.4), (6166.0, -7191.7), (6255.5, -7217.9), (6402.6, -7259.8), (6409.8, -7235.0), (6426, -7175.4)]
    pier_ = [(6426, -7175.4), (6409.8, -7235.0), (6511.6, -7264.3), (6529.6, -7251.4), (6745.0, -7312.8), (6741.0, -7265.3)]
    ring, _ = terminal(m, city, hall, 17.5, seed=7, share=0.0012, base=5.0)
    ring2, _ = terminal(m, city, pier_, 13.0, seed=8, share=0.0016, base=5.0)
    m.clear.append(whole)
    turn = math.degrees(math.atan2(axis[1], axis[0]))
    with m.at(6255.5, -7217.9, g, turn):  # the ticket hall's front, on the kerb: tall glass between white columns under a deep curved eave
        for u in np.arange(-88, 152, 12.0):
            m.tube([(u, -9.5, 0), (u, -9.5, 15.6)], 0.42, "white", 8)
            with m.detail(1):
                m.beam((u, -9.5, 15.4), (u, 0, 17.0), 0.4, 0.6, "white")
        for (y0, z0), (y1, z1) in zip(((1, 19.6), (-5, 19.2), (-10, 17.9), (-12.5, 16.6)), ((-5, 19.2), (-10, 17.9), (-12.5, 16.6), (-12.4, 16.1))):
            m.faces([[(-90, y1, z1), (152, y1, z1), (152, y0, z0), (-90, y0, z0)]], "white")
        m.faces([[(-90, 1, 17.4), (152, 1, 17.4), (152, -12.4, 16.1), (-90, -12.4, 16.1)][::1]], "pale")
        m.box(-90, 152, 0, 40, 17.4, 19.6, "white", "whiteroof")
        m.box(-88, 150, -8.2, 0.5, 5.0, 5.6, "concrete")
        with m.detail(1):
            words(m, "TERMINAL 1", (30, -12.7, 17.6), -90, 2.2, "navyblue")
            for u in np.arange(-80, 148, 24.0):
                m.box(u, u + 5, -0.35, 0.3, 5.6, 8.6, "shopglass")
        m.solid(rect(-90, 152, -9, 40), 15, 19.6)
    bridges(m, [ring, ring2], 6190, 6480)
    for a, b in (((6185, -7197), (6176, -7224)), ((6374, -7252), (6366, -7280))):  # footbridges from the car park
        m.beam((*a, g + 7.4), (*b, g + 7.4), 6.0, 3.6, "clearoffice")
        m.beam((*a, g + 9.4), (*b, g + 9.4), 7.0, 0.4, "white")
    for x, y, name in ((6202, -7068, "southwest"), (6303, -7101, "southwest"), (6397, -7130, "southwest"), (6440, -7142, "alaska")):
        out = np.array([axis[1], -axis[0]]) * -1
        nose = np.array([x, y], float)
        shuttle(m, city, name, nose, nose + out * 40)
    yield m
    m = Model("Terminal 1 east stands", near=2600)
    bridges(m, [ring, ring2], 6480, 6800)
    for x, y, name in ((6516, -7164, "southwest"), (6602, -7187, "southwest"), (6679, -7208, "delta")):
        nose = np.array([x, y], float)
        shuttle(m, city, name, nose, nose + np.array([axis[1], -axis[0]]) * -40)
    yield m

    m = Model("Terminal 1 parking plaza", near=2400)
    garage(m, city, 6000, -7270, 17.0, 5, "concrete", True)
    for x, y in ((6050, -7215), (6180, -7219), (6200, -7220), (6330, -7262), (6420, -7280)):
        ring = city.outline(x, y, 0.6)
        if 200 < shapely.Polygon(ring).area < 6000 and np.hypot(*(ring.mean(0) - (x, y))) < 60 and not any(np.allclose(ring[0], c[0]) for c in m.clear):
            g = city.ground(x, y)
            m.clear.append(ring)
            m.prism(ring, g + 6.0, g + 6.8, "white", "whiteroof", "pale")
            c, turn, long, wide = box_of(ring)
            with m.at(*c, g, turn):
                for u in np.arange(-long / 2 + 3, long / 2, 9):
                    m.box(u - 0.25, u + 0.25, -0.25, 0.25, 0, 6.0, "white")
    yield m

    # The north side: the control tower, the fuel farm, air freight and the taxiing Southwest jet.
    m = Model("Airport north side", near=2600)
    base = ccw(np.array([(6897.1, -6630.1), (6917.9, -6617.0), (6931.1, -6638.7), (6908.7, -6650.6)]))
    g = city.ground(6912, -6634)
    m.clear += [base, circle(8, 12, 6895, -6644), city.outline(6908, -6632)]
    m.prism(base, g - 0.5, g + 6.0, "greytower", "whiteroof", foot=g)
    parapet(m, base, g + 6.0, 0.8, "white")
    units(m, base, g + 6.0, 4, 0.01)
    m.solid(base, g, g + 6)
    controltower(m, 6895, -6643.8, g, 45.0, 6.6)
    for x, y, r, h in ((6764, -6552, 12, 12), (6745, -6587, 12, 12), (6729, -6613, 9.5, 10), (6733, -6636, 8.5, 10), (6713, -6645, 8.5, 10)):
        z = city.ground(x, y)
        m.clear.append(circle(r + 1.5, 12, x, y))
        m.lathe([(r, z - 0.5), (r, z + h), (0.4, z + h + r * 0.12)], "white", 28, x, y)
        with m.detail(1):
            m.rail([(*p, z + h) for p in circle(r, 17, x, y, 0, 359.9)], 1.0, "steel", 3, 2)
            m.tube([(x + (r + 0.35) * math.cos(a), y + (r + 0.35) * math.sin(a), z + h * a / 2.2) for a in np.linspace(0, 2.2, 10)], 0.12, "steel", 4)
        m.solid(circle(r, 12, x, y), z, z + h)
    for x, y, high in ((6910, -6462, 9), (6800, -6660, 6)):
        block(m, city, x, y, "hangarwall", "whiteroof", high, "white", 1)
    for plane in CARGO:
        shuttle(m, city, *plane, False)
    for kind, x, y, turn in (("caravan", 7003, -6577.5, 135), ("caravan", 7018, -6597, 135), ("learjet", 7022.4, -6630.4, 165), ("learjet", 7037.5, -6637.5, 165), ("citation", 7055.5, -6678.2, 170), ("citation", 7084.8, -6683, 170), ("gulfstream", 7089.5, -6724, 188),
                             ("gulfstream", 6839.9, -6790, -92), ("gulfstream", 6867.3, -6795, -100), ("gulfstream", 6884.8, -6792.6, -108)):
        park(m, city, kind, x, y, turn)
    m.part("cans", planes.cans)
    for x, y, t in [(x, y, 28) for x in (6962, 6976) for y in (-6590, -6600, -6612)] + [(6985 + 13 * i, -6650 - 11 * j + 4 * i, 60) for i in range(3) for j in range(4)]:
        m.place("cans", x, y, city.ground(x, y), t)
    for k, (x, y) in enumerate(((7120, -6470), (7128, -6480), (7136, -6492), (6875, -6715), (6884, -6720), (6930, -6545))):
        m.place(m.part("truck", planes.truck), x, y, city.ground(x, y), 40 * k)
    yield m
    m = Model("Airport east side", near=2400)
    shuttle(m, city, "freighter", (7321, -6906), (7366, -6930), False)
    shuttle(m, city, "southwest", (7022, -7166.5), (6987, -7156), False)
    for kind, x, y, turn in (("gulfstream", 7684, -6861, 130), ("learjet", 7729, -6870, 215), ("gulfstream", 7706.8, -6885, 100), ("citation", 7750, -6899, 205), ("citation", 7765, -6918, 195), ("learjet", 7775, -6942, 180)):
        park(m, city, kind, x, y, turn)
    for x, y, high in ((7100, -7370, 10.5), (7340, -7435, 9)):
        block(m, city, x, y, "hangarwall", "whiteroof", high, "white", 2)
    yield m
    m = Model("Airport business hangars", near=2200)
    for x, y in ((7585, -6850), (7632, -6890), (7715, -6825)):
        ring, g, z = block(m, city, x, y, "hangarwall", "whiteroof", 11.5, "white", 2, False)
        c, turn, long, wide = box_of(ring)
        with m.at(*c, z, turn), m.detail(1):
            for u in np.arange(-long / 2 + 4, long / 2 - 6, 7.5):
                for v in np.arange(-wide / 2 + 3, wide / 2 - 6, 8):
                    if (x, y) != (7585, -6850):
                        m.box(u, u + 5.5, v, v + 6.6, 0.4, 0.6, "solar")
    yield m
    yield from runway("Lindbergh runway", city, (5556.2, -6633.8), (7560, -7200), 61)


def garage(m, city, x, y, high, floors, roof="photo", parked=False):
    """A car park: open decks with pale rails, stair towers, and on the top deck the photo's cars or, if it shows none, some of our own."""
    whole = fine(ccw(city.outline(x, y, 0.8)))
    g = min(city.ground(*p) for p in whole)
    m.clear.append(whole)
    step = high / floors
    for ring in halves(whole):
        m.prism(shrink(ring, 1.4), g - 0.5, g + high - 0.4, "dark", foot=g)
        for k in range(1, floors + 1):
            m.prism(ring, g + step * k - 1.45, g + step * k - 0.35, "concrete", roof if k == floors else None, "concrete")
        m.solid(ring, g - 0.5, g + high)
    parapet(m, whole, g + high - 0.35, 1.0, "pale", 0.3)
    with m.detail(1):
        for a, b, ahead, out, length in skyline.edges(whole, 8):
            for u in np.arange(0.4, length, 9.0):
                p = a + ahead * u - out * 0.5
                m.box(p[0] - 0.4, p[0] + 0.4, p[1] - 0.4, p[1] + 0.4, g - 0.3, g + high - 0.6, "concrete")
        if parked:  # two rows of bays, an aisle, and so on across the deck
            c, turn, long, wide = box_of(whole)
            inside = shapely.Polygon(whole).buffer(-3)
            cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            k = 0
            for v in np.arange(-wide / 2 + 7, wide / 2 - 5, 16.5):
                for d in (0, 5.2):
                    for u in np.arange(-long / 2 + 14, long / 2 - 10, 23):
                        k += 1
                        p = c + np.array([u * cos - (v + d) * sin, u * sin + (v + d) * cos])
                        if k * 7 % 10 < 8 and inside.contains(shapely.Point(p).buffer(9)):
                            put(m, city, ("cars", "cars2", "cars3")[k % 3], *p, turn, z=g + high - 0.33)
    corners = sorted(((whole[k], shrink(whole, 6)[k]) for k in range(len(whole))), key=lambda c: c[0][0])
    for _, p in (corners[0], corners[-1], corners[len(corners) // 2]):
        m.box(p[0] - 4, p[0] + 4, p[1] - 4, p[1] + 4, g, g + high + 3.6, "clearoffice", "pale")
        m.solid(rect(p[0] - 4, p[0] + 4, p[1] - 4, p[1] + 4), g + high, g + high + 3.6)


def montgomery(city):
    """Montgomery-Gibbs Executive Airport: rows of light aircraft, hangars, the terminal, the tower and a helicopter pad."""
    more = [("chopper", 11042, 2003, 20), ("chopperblue", 11135, 2036, 120), ("chopper", 11077, 2021, 70), ("chopper", 11749, 2325, 60), ("citation", 11230, 1922, 252), ("kingair", 11604, 1727, 45), ("high0", 11277, 2070, 155)]
    yield from airfield(city, "montgomery", "Montgomery-Gibbs airfield", more)
    m = Model("Montgomery-Gibbs tower", near=2600)
    x, y = 11813, 2287
    m.clear.append(city.outline(x, y))
    g = city.ground(x, y)
    controltower(m, x, y, g, 17.0, 4.6, "sandwall")
    m.box(x - 5, x + 7, y - 9, y - 1, g, g + 3.6, "sandwall", "gravel")
    beacon(m, city, 11795, 2330)
    windsock(m, city, 11352, 2130)
    with m.detail(1):
        m.tube([(11352 + 15 * math.cos(a), 2130 + 15 * math.sin(a), city.ground(11352, 2130) + 0.12) for a in np.linspace(0, 2 * math.pi, 29)], 0.3, "white", 4)
    yield m
    m = Model("Montgomery-Gibbs terminal", near=1800)
    # A fan of white roofs round the corner, with the ramp to the north.
    g = city.ground(11220, 1935)
    c = np.array([11222.0, 1918.0])
    for a0, a1 in ((8, 34), (36, 62), (64, 90)):
        t = np.radians(np.linspace(a0, a1, 6))
        ring = np.concatenate([c + 11 * np.column_stack([np.cos(t), np.sin(t)]), c + 31 * np.column_stack([np.cos(t[::-1]), np.sin(t[::-1])])])
        m.prism(ring, g, g + 4.6, "clearoffice", foot=g)
        m.prism(shrink(ring, -0.9), g + 4.6 + a0 * 0.01, g + 5.2 + a0 * 0.01, "white", "whiteroof", "pale")
        m.solid(ring, g, g + 5)
        m.clear.append(ring)
    block(m, city, 11250, 1815, "sandwall", "gravel", None, "pale", 2)
    fuel(m, city, 11450, 1585, 90)
    yield m
    yield from runway("Montgomery 10L", city, (10938, 2416), (12209, 1826), 46)


def gillespie(city):
    """Gillespie Field in El Cajon: the tower, long rows of hangars, sheriff's and training helicopters on their pads."""
    more = [("citation", 27461, 3080, 180), ("gulfstream", 27268, 3622, 215), ("low1", 27268, 3587, 180), ("chopper", 26969, 2581, 90), ("chopperblue", 26968, 2559, 80), ("chopper", 26968, 2540, 100), ("chopperblue", 26989, 2548, 140), ("chopper", 26989, 2590, 60),
            ("chopperblue", 27182, 2801, 30), ("chopper", 27198, 3241, 45), ("kingair", 27212, 3166, 270)]
    yield from airfield(city, "gillespie", "Gillespie Field", more)
    m = Model("Gillespie Field tower", near=2600)
    x, y = 26913, 3233
    m.clear.append(city.outline(x, y))
    g = city.ground(x, y)
    controltower(m, x, y, g, 20.0, 4.8, "sandwall")
    m.box(x - 7, x + 6, y - 5, y + 9, g, g + 3.8, "sandwall", "gravel")
    fuel(m, city, 26978, 3196, 90)
    windsock(m, city, 27228, 3421)
    beacon(m, city, 26895, 3245, 14)
    yield m
    yield from runway("Gillespie 27R", city, (26239.6, 3698.2), (27831.5, 3361.9), 30)


def san_diego(city):
    for build in (lindbergh, montgomery, gillespie):
        yield from build(city)


def palomar(city):
    """McClellan-Palomar Airport at Carlsbad: business jets on the south ramp, tie-downs on the north, the terminal, the tower."""
    more = [("citation", -1672, -6312, 80), ("learjet", -1580, -6302, 260), ("gulfstream", -1745, -6370, 250), ("citation", -1632, -6420, 40), ("learjet", -1650, -6432, 40), ("gulfstream", -1665, -6480, 60), ("citation", -1850, -6330, 80), ("gulfstream", -1870, -6350, 75), ("kingair", -1500, -6420, 200)]
    yield from airfield(city, "palomar", "McClellan-Palomar Airport", more)
    m = Model("McClellan-Palomar terminal", near=2200)
    for x, y, high in ((-1409, -6448, 7.0), (-1450, -6470, 5.5), (-1370, -6520, 6)):
        ring = ccw(city.outline(x, y, 0.6))
        terminal(m, city, ring, high, "whiteroof", 1.4, 1.2, 6.0, seed=int(-x))
    g = city.ground(-1412, -6330)
    m.clear.append(city.outline(-1412, -6330))
    controltower(m, -1412, -6330, g, 17, 4.4, "sandwall")
    m.box(-1424, -1404, -6343, -6334, g, g + 3.6, "sandwall", "gravel")
    beacon(m, city, -1372, -6480)
    windsock(m, city, -1660, -6245)
    fuel(m, city, -1440, -6290, 10, 2)
    yield m
    yield from runway("Palomar 24", city, (-2467.1, -6340.9), (-1011.9, -6061), 46)


def oceansideairport(city):
    """Bob Maxwell Field at Oceanside: a short runway in the river valley, skydivers' aircraft and a row of hangars."""
    more = [("high1", -8612, 3668, 100), ("low2", -8595, 3672, 280), ("high0", -8552, 3676, 95), ("low0", -8540, 3680, 275), ("high2", -8470, 3692, 100), ("caravan", -8372, 3700, 60), ("low1", -8375, 3706, 190), ("high3", -8640, 3664, 95), ("high1", -8168, 3728, 100)]
    yield from airfield(city, "oceanside", "Oceanside airfield", more)
    m = Model("Oceanside airfield office", near=1800)
    block(m, city, -8450, 3655, "sandwall", "whiteroof", 4)
    beacon(m, city, -8510, 3627, 10)
    windsock(m, city, -8190, 3876)
    fuel(m, city, -8455, 3680, 10, 1)
    yield m
    yield from runway("Oceanside 25", city, (-8799.6, 3683.5), (-7992.7, 3826.4), 23)


def fallbrook(city):
    """Fallbrook Community Airpark among the avocado groves."""
    yield from airfield(city, "fallbrook", "Fallbrook Airpark", [("high0", 897, 19030, -8), ("low1", 960, 19165, 200), ("chopper", 1132, 19010, 60)])
    m = Model("Fallbrook Airpark office", near=1800)
    windsock(m, city, 1010, 18800)
    beacon(m, city, 992, 19078, 11)
    fuel(m, city, 975, 19095, 75, 1)
    yield m
    yield from runway("Fallbrook 18", city, (952.7, 18556.3), (1124, 19231.1), 18)


def north_county(city):
    for build in (palomar, oceansideairport, fallbrook):
        yield from build(city)
