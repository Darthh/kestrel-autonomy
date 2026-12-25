"""What many of the civil landmarks are put together from: buildings on the survey's outlines with doors, eaves and roof plant, hangars,
tents, seats, cables with gondolas, nets, and the small things that stand about: umbrellas, benches, lamps, people."""
import math

import numpy as np
import shapely

from . import kit, ships, skyline
from .civic import cornice, flag, parapet, rect
from .kit import ccw, circle, shrink

kit.MATERIALS.update({
    "jetwhite": (238, 240, 242, kit.GLOSS), "purple": (78, 44, 128, kit.GLOSS), "skyblue": (30, 118, 190, kit.GLOSS), "tealtail": (0, 110, 128, kit.GLOSS), "legored": (206, 32, 36, kit.GLOSS), "legoyellow": (240, 200, 28, kit.GLOSS),
    "hangarwall": (190, 193, 192, kit.PLANKS, 0.6), "whiteroof": (180, 182, 180, kit.PAINT), "clay": (146, 100, 82, kit.TILES, 0.35), "redmetal": (136, 92, 86, kit.PAINT), "brickred": (120, 62, 54, kit.TILES, 0.3), "seatgrey": (150, 154, 160, kit.PAINT), "tealseat": (52, 122, 132, kit.PAINT),
    "campuswall": (190, 180, 162, kit.WINDOWS, 3.6, 3.9, 0.56, 0.52), "missionwall": (218, 208, 190, kit.WINDOWS, 4.2, 4.0, 0.34, 0.5), "adobe": (226, 206, 172, kit.WINDOWS, 4.0, 3.4, 0.3, 0.52),
    "net": (120, 126, 120, kit.LATTICE, 0.7, 0.2), "rock": (150, 128, 102, kit.PAINT), "bluesail": (58, 110, 168, kit.FABRIC), "yellowsail": (236, 196, 72, kit.FABRIC), "flowerpink": (212, 108, 134, kit.PAINT),
})


def box_of(ring):
    """The smallest rectangle round an outline: its middle, the way its long side runs in degrees, and its length and width."""
    q = np.asarray(shapely.Polygon(ring).minimum_rotated_rectangle.exterior.coords)[:4]
    a, b = q[1] - q[0], q[2] - q[1]
    a, b = (a, b) if np.linalg.norm(a) >= np.linalg.norm(b) else (b, a)
    return q.mean(0), math.degrees(math.atan2(a[1], a[0])), float(np.linalg.norm(a)), float(np.linalg.norm(b))


def halves(ring, most=280.0):
    """An outline cut into pieces no longer than `most`: a face may not span more than 327 m."""
    shape = shapely.make_valid(shapely.Polygon(ring))
    x0, y0, x1, y1 = shape.bounds
    if max(x1 - x0, y1 - y0) <= most:
        return [ccw(np.asarray(ring, float))]
    x, y = (x0 + x1) / 2, (y0 + y1) / 2
    boxes = ((x0, y0, x, y1), (x, y0, x1, y1)) if x1 - x0 > y1 - y0 else ((x0, y0, x1, y), (x0, y, x1, y1))
    found = [p for box in boxes for p in shapely.get_parts(shapely.intersection(shape, shapely.box(*box))) if p.geom_type == "Polygon" and p.area > 1]
    return [q for p in found for q in halves(np.asarray(p.exterior.coords)[:-1], most)]


def fine(ring, most=200.0):
    """The same outline with points put into its longest walls, for the same reason."""
    out = []
    for a, b in zip(ring, np.roll(ring, -1, 0)):
        n = max(1, math.ceil(np.linalg.norm(b - a) / most))
        out += [a + (b - a) * k / n for k in range(n)]
    return np.array(out)


def units(m, ring, z, seed=1, share=0.0025, material="concrete", least=2):
    """Air handlers, ducts and hatches on a flat roof."""
    shape = shapely.Polygon(ring).buffer(-3.0)
    if shape.is_empty:
        return
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = shape.bounds
    _, turn, _, _ = box_of(ring)
    with m.detail(1):
        for _ in range(min(26, max(least, int(shape.area * share)))):
            for _ in range(12):
                x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
                if shape.contains(shapely.Point(x, y)):
                    break
            else:
                continue
            w, d, h = rng.uniform(0.8, 2.4), rng.uniform(0.7, 1.5), rng.uniform(0.7, 1.7)
            with m.at(x, y, z, turn):
                m.box(-w, w, -d, d, 0.25, h, material)
                with m.detail(2):
                    m.box(-w * 0.8, w * 0.8, -d - 0.03, -d, 0.45, h * 0.8, "louvre")
                    if w > 1.5:
                        m.box(-w * 0.5, w * 0.1, -d * 0.6, d * 0.6, h, h + 0.35, "steel")



def door(m, wide=3.6, high=2.8, canopy="pale", deep=2.4, glass="shopglass"):
    """An entrance on a wall that faces -y at the origin: glass doors in a frame under a canopy on two posts."""
    m.box(-wide / 2 - 0.2, wide / 2 + 0.2, -0.16, 0.1, 0, high + 0.25, "steel")
    m.box(-wide / 2, wide / 2, -0.2, -0.15, 0.05, high, glass)
    if canopy:
        m.box(-wide / 2 - 0.8, wide / 2 + 0.8, -deep, 0.1, high + 0.35, high + 0.65, canopy)
        with m.detail(1):
            for x in (-wide / 2 - 0.5, wide / 2 + 0.5):
                m.box(x - 0.09, x + 0.09, -deep + 0.2, -deep + 0.38, 0, high + 0.35, "steel")


def doors(m, ring, z, count=2, wide=3.6, high=2.8, canopy="pale", least=9.0):
    """Entrances in the middle of the longest walls."""
    for a, b, ahead, out, length in sorted(skyline.edges(ccw(ring), least), key=lambda e: -e[4])[:count]:
        p = (a + b) / 2
        with m.at(*p, z, math.degrees(math.atan2(ahead[1], ahead[0]))):
            door(m, wide, high, canopy)


def block(m, city, x, y, wall, roof="photo", high=None, trim="concrete", entry=2, plant=True, base=None, edge=1.0, band=None, ring=None, low=None):
    """A flat-roofed building on the survey's outline over a point, at the lidar's height unless told: a parapet, a cornice, doors
    and what stands on its roof. Returns its outline, its foot and its top."""
    ring = fine(ccw(city.outline(x, y, 0.5) if ring is None else np.asarray(ring, float)))
    m.clear.append(ring)
    around = [city.ground(*p) for p in ring]
    g = min(around)
    if high is None:
        high = max((z1 for _, _, z1 in city.parts(x, y)), default=g + 8) - g
    z = g + high
    m.prism(ring, g - 0.8 if low is None else low, z, wall, foot=g)
    for part in halves(ring):
        m.flat(part, z, roof)
    if edge:
        parapet(m, ring, z, edge, trim, 0.35)
        cornice(m, ring, z - 0.3, 0.22, 0.5, trim)
    if base and high > 6:
        with m.detail(1):
            m.loft([np.column_stack([shrink(ring, -0.12), np.full(len(ring), h)]) for h in (g - 0.8, g + 1.1)], base)
    if band:
        skyline.bands(m, ring, g, z, band[0], 0.3, 0.45, band[1])
    if entry:
        with m.detail(1):
            doors(m, ring, max(around) - 0.05 if max(around) - g < 1.5 else g, entry)
    if plant:
        units(m, ring, z, int(abs(x) + abs(y)))
    m.solid(ring, g - 0.8, z + edge)
    return ring, g, z


def gabled(m, city, x, y, wall, roof="clay", high=None, rise=None, over=0.7, ends=None, entry=1, ring=None, vent=False):
    """A building with a pitched roof along its length, on the smallest rectangle round the survey's outline."""
    ring = ccw(city.outline(x, y, 0.6) if ring is None else np.asarray(ring, float))
    m.clear.append(ring)
    g = min(city.ground(*p) for p in ring)
    c, turn, long, wide = box_of(ring)
    rise = rise or wide * 0.2
    if high is None:
        high = max(2.8, max((z1 for _, _, z1 in city.parts(x, y)), default=g + 5) - g - rise * 0.6)
    with m.at(*c, g, turn):
        body = rect(-long / 2, long / 2, -wide / 2, wide / 2)
        m.prism(body, -0.8, high, wall, foot=0)
        m.gable(-long / 2, long / 2, -wide / 2, wide / 2, high, rise, roof, ends or wall, over)
        if vent:
            m.gable(-long * 0.4, long * 0.4, -1.1, 1.1, high + rise + 0.5, 0.5, roof, "pale", 0.3)
            m.box(-long * 0.4, long * 0.4, -0.9, 0.9, high + rise - 0.6, high + rise + 0.5, "louvre")
        if entry:
            with m.detail(1), m.at(0, -wide / 2, 0):
                door(m, 2.6, 2.3, roof, 2.0)
        m.solid(body, -0.8, high + rise * 0.6)
    return c, turn, long, wide, g, high


def hipped(m, ring, z, rise, roof, over=0.9, inward=None, cap=None):
    """A roof that slopes up from every wall of any outline to a flat top a fixed way in."""
    ring = ccw(ring)
    if inward is None:
        inward = 0.42 * box_of(ring)[3]
    shape = shapely.Polygon(ring)
    while inward > 0.8 and not (shapely.Polygon(shrink(ring, inward)).is_valid and shape.contains(shapely.Polygon(shrink(ring, inward)))):
        inward *= 0.8
    eave, ridge = shrink(ring, -over), shrink(ring, inward)
    at = lambda r, h: np.column_stack([r, np.full(len(r), h)])
    m.loft([at(eave, z - 0.1), at(ridge, z + rise)], roof)
    m.flat(ridge, z + rise, cap or roof)
    m.flat(eave, z - 0.12, "pale", down=True)
    with m.detail(1):
        m.loft([at(eave, z - 0.35), at(eave, z - 0.08)], "pale")


def tiled(m, city, x, y, wall="missionwall", roof="clay", high=None, rise=None, entry=2, ring=None, arches=0.0, inward=None):
    """A building in the Mission style: pale walls under a tile roof, with a row of arches along its long walls if asked."""
    ring = ccw(city.outline(x, y, 0.8) if ring is None else np.asarray(ring, float))
    m.clear.append(ring)
    g = min(city.ground(*p) for p in ring)
    rise = rise or min(3.2, 0.16 * box_of(ring)[3] + 0.6)
    if high is None:
        high = max(3.0, max((z1 for _, _, z1 in city.parts(x, y)), default=g + 6) - g - rise)
    m.prism(ring, g - 0.8, g + high, wall, foot=g)
    hipped(m, ring, g + high, rise, roof, inward=inward)
    if arches:
        for a, b, ahead, out, length in skyline.edges(ring, 14):
            n = int((length - 1) // arches)
            holes = [((length - n * arches) / 2 + arches * k + 0.5, (length - n * arches) / 2 + arches * (k + 1) - 0.5, 0, 3.4, True) for k in range(n)]
            m.wall(a + out * 0.12, b + out * 0.12, g, g + min(high - 0.4, 4.2), "stucco", holes, "pane", 0.35)
    if entry:
        with m.detail(1):
            doors(m, ring, g, entry, 2.6, 2.4, "clay")
    m.solid(ring, g - 0.8, g + high + rise * 0.6)
    return ring, g, high


def tent(m, x, y, z, wide, high, peak, material="sail", turn=0.0, sides=4):
    """A square canopy on four posts that rises to a point."""
    with m.at(x, y, z, turn):
        base = circle(wide / math.sqrt(2) if sides == 4 else wide / 2, sides, start=45 if sides == 4 else 0, end=405 if sides == 4 else 360)
        mid = base * 0.42
        at = lambda r, h: np.column_stack([r, np.full(len(r), h)])
        rows = [at(base, high), at(mid, high + 0.42 * peak), at(base * 0.02, high + peak)]
        m.loft(rows, material)
        m.loft([r[::-1] for r in rows], material)
        with m.detail(1):
            m.loft([at(base, high - 0.35), at(base, high)], material)
            for p in base:
                m.box(p[0] - 0.06, p[0] + 0.06, p[1] - 0.06, p[1] + 0.06, 0, high, "steel")


def seats(m, path, out, rows, z, material="seats", rise=0.45, tread=0.85, start=0.0, step="pale"):
    """Rows of seats along a line, stepping up and back along `out` (one for each point)."""
    path, out = np.asarray(path, float), np.asarray(out, float)
    put = lambda i, d, h: np.column_stack([path + out * d, np.full(len(path), h)])
    flip = np.cross(path[1] - path[0], out[0]) > 0
    for k in range(rows):
        d, h = start + tread * k, z + rise * k
        a, b, c = put(k, d, h), put(k, d + tread, h), put(k, d, h - rise)
        for low, up, paint in ((c, a, step), (a, b, material)):
            q = np.stack([low[:-1], low[1:], up[1:], up[:-1]], 1)
            m.faces(q if flip else q[:, ::-1], paint)
    d, h = start + tread * rows, z + rise * (rows - 1)
    a, b = put(0, d, z - rise - 0.5), put(0, d, h + 1.0)
    q = np.stack([a[:-1], a[1:], b[1:], b[:-1]], 1)
    m.faces(q, step)
    m.faces(q[:, ::-1], step)


def cable(m, stops, tops, material="iron", sag=0.02, radius=0.05, n=10, gap=0.0):
    """Ropes hung from tower to tower. Returns points along one of them to hang gondolas on."""
    stops, line = [np.asarray(p, float) for p in stops], []
    for (p, zp), (q, zq) in zip(zip(stops, tops), zip(stops[1:], tops[1:])):
        far = np.linalg.norm(q - p)
        side = np.array([-(q - p)[1], (q - p)[0]]) / far * gap / 2
        t = np.linspace(0, 1, n + 1)
        rope = np.column_stack([p + np.outer(t, q - p), zp + (zq - zp) * t - 4 * sag * far * t * (1 - t)])
        for s in ((1, -1) if gap else (0,)):
            m.tube(rope + [*(side * s), 0], radius, material, 4)
        line.append(rope)
    return np.concatenate(line)


def netting(m, ring, z, high, peaks=(), material="net", posts=9.0, post="green"):
    """A mesh aviary: netting on posts round an outline, drawn up to masts inside it."""
    ring = ccw(ring)
    at = lambda r, h: np.column_stack([r, np.full(len(r), h)])
    low, up = at(ring, z), at(ring, z + high)
    for rows in ([low, up], [low[::-1], up[::-1]]):
        m.loft(rows, material)
    tops = [np.array([x, y, z + h]) for x, y, h in peaks] or [np.array([*ring.mean(0), z + high * 1.25])]
    n = len(ring)
    for i in range(n):
        a, b = up[i], up[(i + 1) % n]
        middle = (a + b) / 2
        t = min(tops, key=lambda p: np.linalg.norm(p[:2] - middle[:2]))
        m.triangles([[a, b, t], [b, a, t]], material)
        s = min(tops, key=lambda p: np.linalg.norm(p[:2] - b[:2]))
        if s is not t:
            m.triangles([[t, b, s], [b, t, s]], material)
        with m.detail(1):
            m.tube([a, t], 0.05, "iron", 4)
    for t in tops:
        m.tube([(*t[:2], z - 0.5), t], [0.2, 0.12], post, 6)
    for a, b, ahead, _, length in skyline.edges(ring, 0.5):
        for k in range(max(1, round(length / posts))):
            p = a + ahead * length * k / max(1, round(length / posts))
            m.tube([(*p, z - 0.5), (*p, z + high)], 0.09, post, 5)


def pool(m, ring, z, rim="stone", water="pool", wide=0.6):
    """A pond or a swimming pool with its edge."""
    ring = ccw(ring)
    big = shrink(ring, -wide)
    m.flat(big, z + 0.18, rim, [ring])
    m.flat(ring, z + 0.1, water)
    m.loft([np.column_stack([r, np.full(len(r), h)]) for r, h in ((big, z - 0.6), (big, z + 0.18))], rim)


def mast(m, x, y, z, high, material="white", ball="goldtile", stars=0.0):
    """A flagpole, with the flag `stars` metres high."""
    m.tube([(x, y, z), (x, y, z + high)], [0.13, 0.06], material, 6)
    m.lathe([(0.02, z + high), (0.16, z + high + 0.14), (0.02, z + high + 0.3)], ball, 6, x, y)
    if stars:
        flag(m, x, y, z + high - 0.2, stars)


def words(m, text, at, turn, high, material="white"):
    """A sign in block letters, its middle at a point, that faces the way `turn` says."""
    a = math.radians(turn)
    right = np.array([-math.sin(a), math.cos(a), 0.0])
    ships.write(m, text, np.asarray(at, float) - right * (4 * len(text) - 1) * high / 10, right, (0, 0, 1), high, material, 0.15)


# Small things, each built once round the point where it stands.
def umbrella(material):
    def build(s):
        with s.detail(1):
            s.lathe([(1.5, 2.1), (0.05, 2.75)], material, 8)
            s.lathe([(0.05, 2.72), (1.5, 2.07)], material, 8)
            s.box(-0.03, 0.03, -0.03, 0.03, 0, 2.6, "white")
            with s.detail(2):
                s.lathe([(0.5, 0.7), (0.5, 0.76)], "white", 8)
                s.flat(circle(0.5, 8), 0.76, "white")
                for a in range(4):
                    x, y = 0.85 * math.cos(a * math.pi / 2), 0.85 * math.sin(a * math.pi / 2)
                    s.box(x - 0.2, x + 0.2, y - 0.2, y + 0.2, 0.4, 0.46, "steel")
    return build


def bench(s):
    with s.detail(2):
        s.box(-0.9, 0.9, -0.22, 0.22, 0.42, 0.48, "teak")
        s.box(-0.9, 0.9, 0.2, 0.26, 0.5, 0.9, "teak")
        for x in (-0.75, 0.75):
            s.box(x - 0.04, x + 0.04, -0.2, 0.24, 0, 0.42, "iron")


def lantern(s):
    """A plaza lamp, 4 m."""
    with s.detail(1):
        s.tube([(0, 0, 0), (0, 0, 3.6)], [0.09, 0.05], "iron", 5)
        s.lathe([(0.1, 3.6), (0.22, 3.85), (0.1, 4.1)], "lamp", 6)


def planter(s):
    with s.detail(1):
        s.prism(circle(0.8, 8), 0, 0.55, "terracotta", "pine")
        s.lathe([(0.7, 0.5), (0.85, 0.9), (0.45, 1.4), (0.05, 1.6)], "pine", 7)


def folk(seed, count=9, wide=7.0):
    """Some people standing or strolling about."""
    paints = ("steel", "white", "red", "blue", "dark", "sand", "green", "yellow", "navyblue", "pink")

    def build(s):
        rng = np.random.default_rng(seed)
        with s.detail(2):
            for _ in range(count):
                x, y = rng.uniform(-wide, wide, 2)
                a, k = rng.uniform(0, 360), rng.uniform(0.86, 1.06)
                with s.at(x, y, 0, a, scale=k):
                    s.box(-0.12, 0.12, -0.17, 0.17, 0, 0.86, paints[rng.integers(4, 9)])
                    s.box(-0.13, 0.13, -0.23, 0.23, 0.86, 1.45, paints[rng.integers(0, 10)])
                    s.box(-0.1, 0.1, -0.09, 0.09, 1.5, 1.75, "skin")
    return build


def cart(s):
    """A golf cart."""
    with s.detail(1):
        s.box(-1.1, 1.1, -0.6, 0.6, 0.3, 0.75, "white")
        s.box(-1.0, 0.8, -0.65, 0.65, 1.85, 1.92, "white")
        with s.detail(2):
            for x in (-0.95, 0.7):
                for y in (-0.55, 0.55):
                    s.box(x - 0.03, x + 0.03, y - 0.03, y + 0.03, 0.7, 1.85, "dark")
                    s.tube([(x, y - 0.08, 0.25), (x, y + 0.08, 0.25)], 0.25, "black", 7, True)


def lifeguard(s):
    """A lifeguards' tower on the sand: a pale blue cabin on legs, a deck round it and a ramp."""
    for x in (-1.2, 1.2):
        for y in (-1.2, 1.2):
            s.box(x - 0.1, x + 0.1, y - 0.1, y + 0.1, -0.8, 1.7, "white")
    s.box(-1.9, 1.9, -1.9, 1.9, 1.7, 1.85, "white")
    s.box(-1.2, 1.2, -1.2, 1.2, 1.85, 4.1, "cottage")
    s.box(-1.7, 1.7, -1.7, 1.7, 4.1, 4.28, "white")
    with s.detail(1):
        s.box(-1.0, 1.0, -1.26, -1.2, 2.8, 3.8, "pane")
        s.box(-1.26, -1.2, -1.0, 1.0, 2.8, 3.8, "pane")
        s.box(1.2, 1.26, -1.0, 1.0, 2.8, 3.8, "pane")
        s.beam((0.9, 1.9, 1.75), (0.9, 5.4, 0.1), 1.0, 0.1, "white")
        s.rail([(-1.85, 1.85, 1.85), (-1.85, -1.85, 1.85), (1.85, -1.85, 1.85), (1.85, 1.85, 1.85)], 0.95, "white", 1.9, 2)
        s.tube([(1.5, 1.5, 4.2), (1.5, 1.5, 6.4)], 0.04, "white", 4)
        s.faces([[(1.5, 1.5, 5.8), (2.4, 1.5, 5.8), (2.4, 1.5, 6.4), (1.5, 1.5, 6.4)], [(2.4, 1.5, 5.8), (1.5, 1.5, 5.8), (1.5, 1.5, 6.4), (2.4, 1.5, 6.4)]], "yellow")


def cars(seed, count=8):
    """A row of parked cars, side by side along x."""
    paints = ("jetwhite", "silver", "steel", "black", "dark", "navyblue", "red", "seatgrey", "white", "navy")

    def build(s):
        rng = np.random.default_rng(seed)
        for k in range(count):
            if rng.random() < 0.16:
                continue
            x, y, paint = 2.7 * (k - (count - 1) / 2), rng.uniform(-0.3, 0.3), paints[rng.integers(len(paints))]
            tall = rng.uniform(0, 0.35)
            s.box(x - 0.92, x + 0.92, y - 2.25, y + 2.25, 0.25, 0.95 + tall * 0.4, paint)
            with s.detail(2):
                low, up = rect(x - 0.86, x + 0.86, y - 1.5, y + 1.0), rect(x - 0.7, x + 0.7, y - 1.0, y + 0.6)
                z = 0.95 + tall * 0.4
                s.loft([np.column_stack([low, np.full(4, z)]), np.column_stack([up, np.full(4, z + 0.55 + tall * 0.4)])], "canopy")
                s.flat(up, z + 0.55 + tall * 0.4, paint)
    return build


SMALL = {"umbrella": umbrella("sail"), "umbrellared": umbrella("flag"), "umbrellablue": umbrella("bluesail"), "umbrellagreen": umbrella("bluesail"), "bench": bench, "lantern": lantern,
         "planter": planter, "folk": folk(1), "folk2": folk(2), "folk3": folk(3, 14, 10.0), "cart": cart, "lifeguard": lifeguard, "cars": cars(1), "cars2": cars(2), "cars3": cars(3)}


def put(m, city, name, x, y, turn=0.0, scale=1.0, z=None):
    """One of the small things, on the ground."""
    m.place(m.part(name, SMALL[name]), x, y, city.ground(x, y) if z is None else z, turn, scale)


def about(m, city, name, spots, turn=None, z=None):
    for k, (x, y) in enumerate(spots):
        put(m, city, name, x, y, 37 * k % 360 if turn is None else turn, 1.0, z)


def line(a, b, n):
    """n points from a to b."""
    return [tuple(np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * t) for t in np.linspace(0, 1, n)]
