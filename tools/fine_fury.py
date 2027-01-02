"""The detailed Anduril YFQ-44A Fury, undersides included, unarmed.

Measured from U.S. Air Force and Anduril photographs. Lengths here are thousandths of the distance from the nose cone's tip
to the tail's end: `d` behind the nose, `y` to port and `h` above the ground. Side heights and lengths come straight from a
take-off photo (taken 5 degrees ahead of the beam). Widths and the wing's plan come from cameras solved for that photo, one
from dead ahead, one from the front quarter and one from behind: the span is 0.69 of that length. The often repeated 20 ft by
17 ft would make it 0.85. Joints on the belly and the back, the duct's inside, the engine's face and the bays are estimates.
"""

import itertools
import math
from bisect import bisect_right
from math import cos, pi, sin, tau

from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt

import fine_kit as k
from fine_kit import curve, fasteners, hatch, placed, plate, seams, tile, turned
from fine_reaper import paint_age
from fleet_geometry import lerp, smooth_rows

PALETTE = {
    "FurySide": "55565a", "FuryDark": "272c34", "FuryBelly": "8a847a", "FuryFin": "303031", "FuryPale": "a5a29d", "FurySeam": "383a3e", "FuryBolt": "a9abad",
    "FuryMark": "b9b9b6", "FuryFaint": "7b7e83", "FuryInk": "24262a", "FuryYellow": "dccb1c", "FuryBlack": "141619", "FuryDuct": "5f6266", "FuryBay": "c9c8c0", "FuryRib": "a8a79f",
    "FuryLeg": "d5d5d0", "FuryChrome": "dcdfe1", "FuryMetal": "a9adb0", "FuryHot": "75695e", "FuryGold": "d08a1e", "FuryGlass": "11141c", "FuryRadome": "2c2d31", "FuryBoom": "54504c",
}
FINISH = {
    "FurySide": (0.0, 0.45, 0.30), "FuryDark": (0.0, 0.42, 0.30), "FuryBelly": (0.0, 0.45, 0.30), "FuryFin": (0.0, 0.45, 0.30), "FuryPale": (0.05, 0.42, 0.35),
    "FuryRadome": (0.0, 0.38, 0.40), "FuryDuct": (0.05, 0.40, 0.40), "FuryBay": (0.05, 0.42, 0.30), "FuryLeg": (0.05, 0.32, 0.50), "FuryBoom": (0.05, 0.42, 0.30),
    "FuryChrome": (1, 0.15, 0), "FuryMetal": (1, 0.30, 0), "FuryHot": (1, 0.42, 0), "FuryGold": (1, 0.34, 0), "FuryGlass": (0, 0.06, 1.0),
}

T = 0.003  # units to a thousandth of the length
MID, LEVEL = 450, 125  # what lies at the origin


def P(d, y, h):
    return Vector(((MID - d) * T, y * T, (h - LEVEL) * T))


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


class Table:
    """Smooth curves through the rows of a table, by their first column."""

    def __init__(self, rows):
        self.rows = smooth_rows(rows, 6)
        self.at = [r[0] for r in self.rows]

    def __call__(self, d):
        i = min(max(bisect_right(self.at, d) - 1, 0), len(self.at) - 2)
        a, b = self.rows[i], self.rows[i + 1]
        t = min(1, max(0, (d - a[0]) / (b[0] - a[0])))
        return [lerp(p, q, t) for p, q in zip(a[1:], b[1:])]


# The back: d, half width, height of its middle, height of its edge, and how full it is: 1 and 0.71 make an ellipse,
# less and more a triangle with a rounded top.
BACK = Table([
    (0, 0.3, 113.3, 113, 0.9, 0.8), (3, 3.2, 115.2, 113.3, 0.86, 0.85), (14, 13, 122.5, 114.4, 0.80, 0.9), (30, 22, 129.8, 115.3, 0.75, 0.95), (50, 30, 137, 116, 0.71, 1), (80, 39, 147.6, 116.8, 0.67, 1.04),
    (120, 47.5, 160, 117.8, 0.64, 1.08), (160, 54, 169.3, 118.9, 0.64, 1.08), (200, 59, 176.6, 120, 0.68, 1.04), (250, 63.5, 182.6, 121, 0.72, 1.0), (300, 67.5, 187.4, 121.6, 0.71, 1.02),
    (350, 71.5, 190.6, 122.2, 0.60, 1.18), (400, 76, 192.8, 123.2, 0.46, 1.48), (470, 82.5, 195.9, 124.8, 0.37, 1.8), (560, 84, 197.6, 124.5, 0.39, 1.75), (640, 82, 198, 123.5, 0.49, 1.4),
    (700, 78, 197.2, 123, 0.72, 1.0), (745, 73, 195.6, 124.5, 0.96, 0.75), (790, 67, 193.3, 128, 1, 0.71), (830, 61, 190.3, 132.5, 1, 0.71), (880, 54, 185.5, 139, 1, 0.71), (930, 45.5, 179.5, 147, 1, 0.71), (970, 37, 174, 151.5, 1, 0.71), (1000, 31, 169.7, 153.5, 1, 0.71)])
# The nose's own belly, a shallow bow over the intake: its middle, and its shape.
BOW = Table([(0, 112.6, 0.9, 0.8), (14, 111.3, 0.8, 0.8), (50, 109, 0.66, 0.9), (100, 107.9, 0.6, 1), (150, 108.4, 0.55, 1), (200, 110, 0.5, 1), (250, 111.8, 0.5, 1), (346, 114.5, 0.5, 1)])
# The deep belly behind the intake's lips: its middle, and its shape; a small width and a large weight make a flat floor with corners.
KEEL = Table([
    (270, 83, 0.44, 7), (282, 81.2, 0.45, 7), (302, 79.4, 0.46, 6.5), (330, 78.4, 0.46, 6), (380, 78, 0.46, 5), (460, 78, 0.47, 4), (560, 78.4, 0.49, 3.2), (630, 79.6, 0.53, 2.4), (700, 83.2, 0.74, 1.2),
    (745, 87.6, 0.96, 0.82), (800, 94.6, 1, 0.75), (850, 103.5, 1, 0.72), (900, 112.3, 1, 0.71), (950, 122, 1, 0.71), (975, 128.5, 1, 0.71), (1000, 137.3, 1, 0.71)])
JOIN = 346  # where the gap between the nose and the intake closes


def gap_at(d):
    return 5.5 * ease((JOIN - d) / 62)


def arc(a, b, full, weight, s):
    """A curve that leaves `a` towards (full x its width, the height of b) and reaches b, on the middle line, level."""
    p, q, r = (1 - s) ** 2, 2 * weight * s * (1 - s), s * s
    n = p + q + r
    return (p * a[0] + q * full * a[0]) / n, (p * a[1] + (q + r) * b) / n


def solve(fn, value, lo=0.0, hi=1.0):
    """Where a function that only rises or only falls takes a value."""
    up = fn(hi) > fn(lo)
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if (fn(mid) < value) == up else (lo, mid)
    return (lo + hi) / 2


class Sheet:
    """A surface (d, v): v runs from the port edge (0) over the middle (1) to the starboard edge (2)."""

    def __init__(self, outline):
        self.outline = outline  # (d, s) -> (y, h) for one half

    def spot(self, d, v):
        y, h = self.outline(d, 1 - abs(1 - v))
        d -= 7.5 * ease((d - 930) / 70) * (h - 137) / 33 if d > 930 else 0  # the nozzle's end leans
        return P(d, y if v <= 1 else -y, h)

    def normal(self, d, v):
        e = 0.004
        v0, v1 = max(0, v - e), min(2, v + e)
        n = (self.spot(d + 0.5, v) - self.spot(max(0, d - 0.5), v)).cross(self.spot(d, v1) - self.spot(d, v0))
        n = n.normalized() if n.length > 1e-14 else Vector((1, 0, 0))
        c = self.spot(d, v) - P(d, 0, self.core(d))
        return n if n.dot(c) > 0 else -n

    def core(self, d):
        return (self.outline(d, 0)[1] + self.outline(d, 1)[1]) / 2

    def __call__(self, d, v, gap=0):
        return self.spot(d, v) + self.normal(d, v) * gap if gap else self.spot(d, v)

    def by_h(self, d, h, side):
        s = solve(lambda s: self.outline(d, s)[1], h)
        return s if side > 0 else 2 - s

    def by_y(self, d, y):
        s = solve(lambda s: self.outline(d, s)[0], abs(y))
        return s if y > 0 else 2 - s


def back_line(d, s):
    w, top, edge, full, weight = BACK(d)
    return arc((w, edge), top, full, weight, s)


def bow_line(d, s):
    w, _, edge, _, _ = BACK(d)
    return arc((w, edge), *BOW(d), s)


def keel_line(d, s):
    w, _, edge, _, _ = BACK(d)
    return arc((w, edge), *KEEL(d), s)


back, bow, keel = Sheet(back_line), Sheet(bow_line), Sheet(keel_line)


def flank(side, low=keel):
    """One side of the body as a surface of (d, height)."""
    def at(d, h, gap=0):
        sheet = back if h >= BACK(d)[2] else low
        return sheet(d, sheet.by_h(d, h, side), gap)
    return at


def seen(points, side=-1):
    """Points read off the side photo, set back where they belong: what lies nearer the camera looks further aft."""
    return [(d - 0.0917 * abs(flank(side)(d, h).y) / T, h) for d, h in points]


def dense(path, step, close=True):
    out = []
    for a, b in itertools.pairwise([*path, path[0]] if close else path):
        n = max(1, math.ceil(math.dist(a, b) / step))
        out += [(lerp(a[0], b[0], i / n), lerp(a[1], b[1], i / n)) for i in range(n)]
    return out if close else [*out, path[-1]]


def on_sheet(sheet, points, side, step=6, close=True):
    """An outline of (d, height) as (d, v) on a sheet."""
    return [(d, sheet.by_h(d, h, side)) for d, h in dense(points, step, close)]


def inside(ring, u, v):
    return sum((a[1] > v) != (b[1] > v) and u < a[0] + (v - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in zip(ring, ring[1:] + ring[:1])) % 2


def skin(g, name, at, us, vs, paint, areas=(), holes=(), wide=70, clear=1.6):
    """A surface with its paint areas (paint, outline) and holes cut into it, so nothing lies over anything.
    `wide` is about how many thousandths one v spans. Returns the pieces that the holes took out."""
    rings = [o for _, o in areas] + list(holes)
    marks = [(u, v * wide) for ring in rings for u, v in ring]
    cells = {}
    for p in marks:
        cells.setdefault((int(p[0] // 4), int(p[1] // 4)), []).append(p)
    near = lambda p: any(math.dist(p, q) < clear for i in (-1, 0, 1) for j in (-1, 0, 1) for q in cells.get((int(p[0] // 4) + i, int(p[1] // 4) + j), ()))
    grid = [(u, v * wide) for u in us for v in vs if u in (us[0], us[-1]) or v in (vs[0], vs[-1]) or not near((u, v * wide))]
    flat, edges = [Vector(p) for p in grid + marks], []
    first = len(grid)
    for ring in rings:
        n = len(ring)
        edges += [(first + i, first + (i + 1) % n) for i in range(n)]
        first += n
    pts, _, tris, *_ = delaunay_2d_cdt(flat, edges, [], 0, 1e-4)
    pts = [(p.x, max(vs[0], min(vs[-1], p.y / wide))) for p in pts]
    spots = [at(u, v, 0) for u, v in pts]
    norms = [k.normal(lambda a, b, c: at(max(us[0], min(us[-1], a)), max(vs[0], min(vs[-1], b)), c), u, v, 0.4, 0.004)[1] for u, v in pts]
    faces, paints, cut = [], [], [[] for _ in holes]
    boxes = [(min(p[0] for p in r), max(p[0] for p in r), min(p[1] for p in r), max(p[1] for p in r)) for r in rings]
    within = lambda i, u, v: boxes[i][0] <= u <= boxes[i][1] and boxes[i][2] <= v <= boxes[i][3] and inside(rings[i], u, v)
    for t in tris:
        a, b, c = (spots[i] for i in t)
        n = (b - a).cross(c - a)
        if n.length < 1e-13:
            continue
        t = tuple(t) if n.dot(norms[t[0]] + norms[t[1]] + norms[t[2]]) > 0 else tuple(reversed(t))
        u, v = (sum(pts[i][j] for i in t) / 3 for j in (0, 1))
        hole = next((i for i in range(len(holes)) if within(len(areas) + i, u, v)), None)
        if hole is not None:
            cut[hole].append(t)
            continue
        faces.append(t)
        paints.append(next((areas[i][0] for i in range(len(areas) - 1, -1, -1) if within(i, u, v)), paint))
    obj = piece(g, name, spots, norms, faces, paint)
    slots = list(dict.fromkeys([paint, *paints]))
    for s in slots[1:]:
        obj.data.materials.append(g.materials[s])
    for f, p in zip(obj.data.polygons, paints):
        f.material_index = slots.index(p)
    return [(spots, norms, c) for c in cut]


def piece(g, name, spots, norms, faces, paint, lift=0.0):
    """Some faces of a skin as a part of their own, shining like the whole surface."""
    used = sorted({i for f in faces for i in f})
    at = {i: n for n, i in enumerate(used)}
    obj = g.mesh(name, [spots[i] + norms[i] * lift for i in used], [tuple(at[i] for i in f) for f in faces], paint, True)
    obj.data.normals_split_custom_set_from_vertices([norms[i] for i in used])
    return obj


def pocket(g, part, way, paint, floor=None, name="Recess"):
    """What one sees in a hole: its walls, drawn along `way`, and its floor."""
    spots, norms, faces = part
    way = Vector(way) * T
    edge = {(f[i], f[(i + 1) % 3]) for f in faces for i in range(3)}
    rim = [(a, b) for a, b in edge if (b, a) not in edge]
    verts, walls = [], []
    for a, b in rim:
        n = len(verts)
        verts += [spots[a], spots[b], spots[b] + way, spots[a] + way]
        walls.append((n, n + 1, n + 2, n + 3))
    # A wall faces the hole: the removed piece lies to the left of its rim.
    g.mesh(name + " wall", verts, [w[::-1] if (verts[w[1]] - verts[w[0]]).cross(way).dot(mid_of(spots, faces) - verts[w[0]]) < 0 else w for w in walls], paint)
    used = sorted({i for f in faces for i in f})
    at = {i: n for n, i in enumerate(used)}
    return g.mesh(name + " floor", [spots[i] + way for i in used], [tuple(at[i] for i in f) for f in faces], floor or paint, True)


def mid_of(spots, faces):
    used = {i for f in faces for i in f}
    return sum((spots[i] for i in used), Vector()) / len(used)


# Block letters as strokes on a grid 4 wide and 6 high, with cut corners as on the aircraft.
ROUND = [(0.8, 0), (3.2, 0), (4, 0.8), (4, 5.2), (3.2, 6), (0.8, 6), (0, 5.2), (0, 0.8), (0.8, 0)]
GLYPHS = {
    "A": (4, [(0, 0), (1.65, 6)], [(2.35, 6), (4, 0)], [(0.9, 1.6), (3.1, 1.6)]), "C": (4, [(4, 4.6), (4, 5.2), (3.2, 6), (0.8, 6), (0, 5.2), (0, 0.8), (0.8, 0), (3.2, 0), (4, 0.8), (4, 1.4)]),
    "D": (4, [(0, 0), (0, 6), (2.8, 6), (4, 4.8), (4, 1.2), (2.8, 0), (0, 0)]), "E": (3.6, [(3.6, 6), (0, 6), (0, 0), (3.6, 0)], [(0, 3.1), (3, 3.1)]), "F": (3.6, [(3.6, 6), (0, 6), (0, 0)], [(0, 3), (3, 3)]),
    "I": (0, [(0, 0), (0, 6)]), "L": (3.6, [(0, 6), (0, 0), (3.6, 0)]), "N": (4, [(0, 0), (0, 6), (4, 0), (4, 6)]), "O": (4, ROUND), "0": (3.4, [(x * 0.85, y) for x, y in ROUND]), "Q": (4, ROUND, [(2.4, 1.5), (4.3, -0.7)]),
    "R": (4, [(0, 0), (0, 6), (3.2, 6), (4, 5.2), (4, 3.6), (3.2, 2.8), (0, 2.8)], [(2.2, 2.8), (4, 0)]), "S": (4, [(4, 4.8), (4, 5.2), (3.2, 6), (0.8, 6), (0, 5.2), (0, 3.8), (0.8, 3.1), (3.2, 2.9), (4, 2.2), (4, 0.8), (3.2, 0), (0.8, 0), (0, 0.8), (0, 1.2)]),
    "U": (4, [(0, 6), (0, 0.8), (0.8, 0), (3.2, 0), (4, 0.8), (4, 6)]), "Y": (4, [(0, 6), (2, 2.9), (4, 6)], [(2, 2.9), (2, 0)]), "-": (2.6, [(0.2, 3), (2.4, 3)]), ".": (0, [(0, -0.2), (0, 0.3)]), " ": (1.6,),
    "1": (0.9, [(0.9, 0), (0.9, 6)], [(0.25, 5.3), (0.9, 5.3)]), "2": (3.6, [(0, 4.8), (0, 5.2), (0.8, 6), (2.8, 6), (3.6, 5.2), (3.6, 4), (0, 1), (0, 0), (3.6, 0)]), "4": (4, [(3.1, 0), (3.1, 6)], [(0.35, 2.1), (2.75, 6)], [(0.3, 1.5), (4.1, 1.5)]),
    "5": (3.6, [(3.6, 6), (0, 6), (0, 3.5), (2.8, 3.5), (3.6, 2.7), (3.6, 0.8), (2.8, 0), (0, 0)]),
}


def ribbon(path, width):
    """A stroke along a path, mitred at its turns, as quads."""
    path = [Vector(p) for p in path]
    closed = (path[0] - path[-1]).length < 1e-6
    if closed:
        path = path[:-1]
    n = len(path)
    sides = []
    for i, p in enumerate(path):
        a = (p - path[i - 1]).normalized() if closed or i else None
        b = (path[(i + 1) % n] - p).normalized() if closed or i < n - 1 else None
        if a is None or b is None:
            way = a or b
            m, p = Vector((-way.y, way.x)), p + way * width / 2 * (1 if b is None else -1)
            if abs(way.y) > 0.5:  # upright strokes end level
                m = Vector((-1 / way.y, 0))
        else:
            m = Vector((-a.y - b.y, a.x + b.x)).normalized()
            m /= max(0.5, m.dot(Vector((-a.y, a.x))))
        sides.append((p + m * width / 2, p - m * width / 2))
    return [(*sides[i], *reversed(sides[(i + 1) % n])) for i in range(n if closed else n - 1)]


def block(g, at, text, high, paint, squeeze=1.0, weight=1.25, space=1.9, gap=0.0008):
    """Block lettering centred on (0, 0) of a surface at(across, up, gap), `high` tall."""
    q = high / (6 + weight)
    strokes, x = [], 0
    for c in text:
        wide, *paths = GLYPHS[c]
        strokes += [[((x + u) * q * squeeze, (v - 3) * q) for u, v in p] for p in paths]
        x += wide + space + weight * 0.5
    mid = (x - space - weight * 0.5) * q * squeeze / 2
    draw(g, at, [[(u - mid, v) for u, v in p] for p in strokes], weight * q, paint, gap, "Lettering")


def draw(g, at, paths, width, paint, gap=0.0007, name="Painted line"):
    """Flat strokes on a surface, joined into one sheet and cut short enough to bend with it."""
    quads, pts, edges = [], [], []
    for path in paths:
        for a, b, c, d in ribbon(path, width):
            n = max(1, math.ceil((d - a).length / 2.5))
            ring = [a.lerp(d, i / n) for i in range(n + 1)] + [b.lerp(c, i / n) for i in range(n, -1, -1)]
            edges += [(len(pts) + i, len(pts) + (i + 1) % len(ring)) for i in range(len(ring))]
            pts += ring
            quads.append([tuple(p) for p in (a, b, c, d)])
    pts, _, tris, *_ = delaunay_2d_cdt(pts, edges, [], 0, 1e-3)
    middle = lambda t: sum((pts[i] for i in t), Vector((0, 0))) / 3
    tris = [t for t in tris if any(inside(q, *middle(t)) for q in quads)]
    return sheet(g, at, pts, tris, paint, gap, name)


def sheet(g, at, pts, faces, paint, gap, name):
    """Thin paint from flat faces on a surface. It shines like the skin it lies on, not like a plate of its own."""
    used = sorted({i for f in faces for i in f})
    new = {i: j for j, i in enumerate(used)}
    norms = [off(at, *pts[i]) for i in used]
    obj = g.mesh(name, [at(*pts[i], gap) for i in used], [tuple(new[i] for i in f) for f in faces], paint, True)
    obj["flat"] = True
    k.outward(obj, norms[0]).data.normals_split_custom_set_from_vertices(norms)
    return obj


def off(at, a, b):
    return (Vector(at(a, b, 0.01)) - Vector(at(a, b, 0))).normalized()


def shapes(g, at, outlines, paint, gap=0.0007, name="Painted mark", step=3):
    """Flat polygons on a surface."""
    for o in outlines:
        ring = dense(list(o), step)
        us, vs = ([p[i] for p in ring] for i in (0, 1))
        grid = [(u, v) for u in frange(min(us), max(us), step) for v in frange(min(vs), max(vs), step)]
        n = len(ring)
        pts, _, faces, *_ = delaunay_2d_cdt([Vector(p) for p in ring + grid], [(i, (i + 1) % n) for i in range(n)], [], 1, 1e-4)
        sheet(g, at, pts, faces, paint, gap, name)


def frange(a, b, step):
    return [a + step * (i + 0.5) for i in range(int((b - a) / step))]


def local(surface, d, h, side):
    """A surface of (d, height) as (across, up) about a spot, across running to the right as one looks at that side."""
    return lambda a, b, gap=0: surface(d + side * a, h + b, gap)


# ---------------------------------------------------------------- the body

# The dark paint on the back's shoulder, read off the side photo from its front round by its lower edge, and what is left pale in it.
SHOULDER = [(308, 189), (313, 184.5), (297, 181.5), (310, 174.2), (376, 175.2), (383, 171), (420, 171), (424, 173.2), (501, 173.4), (525, 158.6), (587, 160), (593, 163), (681, 164.4), (696, 176.2), (768, 176), (818, 174), (825, 180), (813, 186.6), (806, 190)]
BAND = [(778, 188.6), (764, 188.6), (756.5, 180), (768, 180)]
SQUARE = [(301.5, 150), (281.5, 151), (271, 131.5), (297.5, 131.5)]
SCOOP = [(186, 145.6), (200, 151), (210, 142)]
VENT = [(912, 153), (917, 158), (928, 158), (932, 152.5), (927, 147), (916.5, 147)]
NOSE_BAY = [(350, 17), (446, 17), (452, 12), (452, -12), (446, -17), (350, -17)]
WHEEL_BAY = [(460, 17), (604, 17), (604, 99), (552, 99), (544, 111), (464, 111)]  # the first two by y, the others by height


def body(g):
    vs = lambda n: [i * 2 / n for i in range(n + 1)]
    steps = lambda a, b, n: [lerp(a, b, i / n) for i in range(n + 1)]
    nose = [0, 0.7, 1.5, 2.5, 4, 6, 8, 10.5, 13, 16, 19, 23, 28, 34, 41, 48, 56]
    areas = [("FuryRadome", [(0.02, 0.001), (13.6, 0.001), (13.6, 1.999), (0.02, 1.999)])]
    port, star = (on_sheet(back, seen(SHOULDER, f), f, close=False) for f in (1, -1))
    areas.append(("FuryDark", port + star[::-1]))
    areas += [("FuryPale", on_sheet(back, seen(BAND, f), f)) for f in (1, -1)]
    over = lambda d, y: (d, back.by_y(d, y))
    for d0, d1, y0, y1, c in ((531, 574, 13, 17, 9), (424, 446, 8, 11, 6), (338, 408, 7, 9, 7), (722, 738, 8, 10, 4)):  # the pale middle of the back
        ring = [(d0 + c, -y0), (d1 - c, -y0), (d1, 0), (d1 - c, y0), (d0 + c, y0), (d0, 0)]
        areas.append(("FurySide", [over(*p) for p in dense(ring, 4)]))
    slots = [[(481 + 6.6 * i + a, 142 + b) for a, b in ((0, 0), (2.6, 0), (-3.4, 6), (-6, 6))] for i in range(4)]
    holes = []
    for f in (1, -1):
        holes += [on_sheet(back, seen(o, f), f, 3) for o in (SCOOP, VENT)]
        for s in slots:
            areas.append(("FuryBlack", on_sheet(back, seen(s, f), f, 3)))
    cut = skin(g, "Fuselage back", back, nose + steps(64, 1000, 117), vs(72), "FurySide", areas, holes)
    for i, f in enumerate((1, -1)):
        pocket(g, cut[2 * i], (3, -f * 6, 0), "FuryInk", None, "Scoop")
        pocket(g, cut[2 * i + 1], (0, -f * 6, 0), "FuryBlack", None, "Vent")
    skin(g, "Nose belly", bow, nose + steps(64, JOIN + 2, 30), vs(32), "FuryBelly", [("FuryRadome", [(0.02, 0.001), (13.6, 0.001), (13.6, 1.999), (0.02, 1.999)])])

    wheels = []
    for f in (1, -1):
        path = []
        for i, (d, q) in enumerate(WHEEL_BAY):
            path.append((d, keel.by_y(d, f * q) if i < 2 else keel.by_h(d, q, f)))
        wheels.append([(u, v / 70) for u, v in dense([(u, v * 70) for u, v in path], 6)])
    front = [(u, v / 70) for u, v in dense([(d, keel.by_y(d, y) * 70) for d, y in NOSE_BAY], 6)]
    low = [(999, 139), (930, 129), (880, 122.5), (840, 117.6), (790, 117), (690, 117.2)]  # where the grey of the sides ends
    grey = lambda f: [(d, keel.by_h(d, h, f)) for d, h in dense(low, 6, False)] + [(d, 0.002 if f > 0 else 1.998) for d in (690, 999)]
    bays = skin(g, "Fuselage belly", keel, steps(JOIN, 1000, 110), vs(84), "FuryBelly", [("FurySide", grey(1)), ("FurySide", grey(-1))], [front, *wheels])
    return bays


def nacelle(g):
    """The intake under the nose: a plate that comes to a point below the nose, raked side walls, a floor that comes to a point
    as well, and the duct that climbs to the engine's face."""
    def lip(q):  # how far back the lip lies, from the port wall's top (0) over the floor's middle (1) to starboard (2)
        y, h = keel_line(294, lerp(0.06, 1, 1 - abs(1 - q)))
        return min(286 + 17 * (117 - h) / 31, 282 + 20 * y / 33)

    def outer(s, q, gap=0):
        d = lerp(lip(q), JOIN + 0.5, s)
        start = keel.by_h(d, BACK(d)[2] - gap_at(d) - 0.1, 1)
        half = 1 - abs(1 - q)
        corner = 0.5
        v = lerp(start, corner, half / 0.5) if half < 0.5 else lerp(corner, 1, (half - 0.5) / 0.5)
        return keel(d, v if q <= 1 else 2 - v, gap)

    def top(s, r, gap=0):  # the plate over the duct
        d = lerp(241 + 45 * abs(r), JOIN + 0.5, s)
        e = BACK(d)[2] - gap_at(d)
        v = keel.by_h(d, e - 0.1, 1)
        y = keel.spot(d, v).y / T * r
        h = bow.spot(d, bow.by_y(d, y) if abs(y) > 0.01 else 1).z / T + LEVEL - gap_at(d)
        return P(d, y, h) + Vector((0, 0, gap))

    n, m = 72, 40
    wall = lambda s, q, gap=0: outer(s, q, gap)
    skin(g, "Intake cowl", wall, [i / 12 for i in range(13)], [i * 2 / n for i in range(n + 1)], "FuryBelly", wide=1)
    skin(g, "Intake plate", top, [i / 12 for i in range(13)], [i * 2 / m - 1 for i in range(m + 1)], "FuryBelly", wide=1)
    # Rings round the opening: along the walls and floor, then back along the plate.
    edge = [outer(0, i * 2 / n) for i in range(n + 1)] + [top(0, 2 * i / m - 1) for i in range(1, m)]

    def ring(back_, thick):
        pts = []
        for i, p in enumerate(edge):
            a, b = edge[i - 1], edge[(i + 1) % len(edge)]
            u, w = (Vector((-(q.z - r.z), q.y - r.y)).normalized() for q, r in ((p, a), (b, p)))  # square to the edge on either side
            way = (u + w).normalized()
            way = way / max(0.6, way.dot(u))
            pts.append(p + Vector((-back_ * T, way.x * thick * T, way.y * thick * T)))
        return pts
    sign = 1 if (ring(0, 1)[n // 2].z > edge[n // 2].z) else -1  # inwards
    rims = [edge, ring(-1.2, 0.9 * sign), ring(-0.9, 2.0 * sign), ring(1.5, 2.8 * sign)]
    k.crisp(k.recalc(g.loft("Intake lip", rims, "FuryBelly", False)), 60)
    # The duct turns from that shape into a circle as it climbs.
    last = rims[-1]
    face, r, high = 440, 27, 126
    centre = sum(last, Vector()) / len(last)
    angle = [math.atan2(p.z - centre.z, p.y) for p in last]
    rings = []
    for i in range(15):
        t = i / 14
        rings.append([Vector((lerp(p.x, P(face, 0, 0).x, t), lerp(p.y, r * cos(a) * T, ease(t * 1.05)), lerp(p.z, P(0, 0, high + r * sin(a)).z, ease(t * 1.9)))) for p, a in zip(last, angle)])
    k.bore(g, "Intake duct", rings, "FuryDuct")
    for i in (4, 9):  # its joints
        ring_ = [p.lerp(sum(rings[i], Vector()) / len(last), 0.006) for p in rings[i]]
        g.line("Duct joint", [*ring_, ring_[0]], 0.0012, "FurySeam", 5)
    k.fan(g, P(face - 3, 0, 0).x, (0, P(0, 0, high).z), r * T, 24, "FuryMetal", "FuryBlack")
    # What holds the nose off the plate: a wedge that parts the slow air.
    for f in (1, -1):
        def side(a, b):
            d = lerp(292, JOIN, b)
            y = f * 62 * (d - 290) / (JOIN - 290)
            low, high = top((d - 241 - 45 * abs(y) / 68) / (JOIN + 0.5 - 241 - 45 * abs(y) / 68), y / 68), bow(d, bow.by_y(d, y))
            return Vector((P(d, 0, 0).x, y * T, lerp(low.z - 0.002, high.z + 0.002, a)))
        k.outward(g.patch("Diverter", side, "FuryBlack", 2, 14), Vector((1, f, 0)))
    return outer


def nozzle(g):
    """The oval nozzle, the shelf under it that carries the tailplanes, and the webs between the two."""
    def oval(q, d, squash=0.0):
        pts = []
        for i in range(72):
            a = i * tau / 72
            p = Vector(back(1000, 2 * a / pi) if a <= pi else keel(1000, 2 - 2 * (a - pi) / pi))
            c = P(996.5, 0, 153.5)
            p = c + (p - c) * q + Vector((d * T, 0, 0))
            round_ = Vector((p.x, c.y + 20 * T * cos(a), c.z + 20 * T * sin(a)))
            pts.append(p.lerp(round_, squash))
        return pts
    k.crisp(k.recalc(g.loft("Nozzle rim", [oval(1.0, 0), oval(1.0, -1.6), oval(0.965, -2.2), oval(0.93, -0.8), oval(0.92, 6)], "FuryMetal", False)), 50)
    k.bore(g, "Nozzle duct", [oval(0.92, 5.5), oval(0.90, 25, 0.1), oval(0.90, 55, 0.45), oval(0.9, 90, 0.85), oval(0.9, 130, 1)], "FuryHot")
    for d, s in ((30, 0.16), (62, 0.52), (95, 0.88)):
        ring = oval(0.89, d, s)
        g.line("Nozzle joint", [*ring, ring[0]], 0.0016, "FuryBlack", 5)
    c = P(866, 0, 153.5)
    with placed(g, Matrix.Translation(c) @ Matrix.Rotation(pi, 4, "Z")):
        k.fan(g, 0, (0, 0), 20 * T, 28, "FuryHot", "FuryHot")
        turned(g, "Tail cone", [(0.0, 9 * T), (14 * T, 8 * T), (34 * T, 4 * T), (44 * T, 0.0005)], "FuryHot", 32)
    g.torus("Flame ring", c + Vector((-30 * T, 0, 0)), (1, 0, 0), 6.4 * T, 0.9 * T, "FuryHot", 32, 8)
    for i in range(8):  # flame holders
        a = i * tau / 8
        g.box("Flame holder", c + Vector((-30 * T, 12.5 * T * cos(a), 12.5 * T * sin(a))), (4 * T, 0.0035, 13 * T), "FuryHot", 0, Matrix.Rotation(pi / 2 - a, 4, "X"))

    # The shelf: as wide as the body, flat below the nozzle, and it runs into the belly ahead.
    rows = Table([(866, 42, 135, 128), (900, 44, 138.6, 121), (930, 42.5, 139, 121.5), (960, 40, 138.4, 125), (985, 38, 137.4, 129), (1000, 37, 136.6, 131.4)])
    rings = []
    for i in range(23):
        d = lerp(866, 1000, i / 22)
        w, high, low = rows(d)
        mid, half = (high + low) / 2, (high - low) / 2
        rings.append([P(d, w * math.copysign(abs(cos(a)) ** 0.62, cos(a)), mid + half * math.copysign(abs(sin(a)) ** 0.62, sin(a))) for a in (j * tau / 48 for j in range(48))])
    shelf = k.crisp(k.recalc(g.loft("Tail shelf", rings, "FuryBelly")), 50)
    k.second_paint(g, shelf, "FurySide", lambda p: p.z > P(0, 0, sum(rows(MID - p.x / T)[1:]) / 2).z and p.x > P(999.5, 0, 0).x)
    paint_age(shelf, 0.06)
    for f in (1, -1):  # a web with a hole in it, from the nozzle's side down to the shelf's corner
        ring = [(f * 36.3, 136), (f * 7, 136.2)] + [(f * 30.6 * cos(a), 153.5 - 15.9 * sin(a)) for a in (lerp(1.35, 0.15, i / 12) for i in range(13))]
        k.recalc(g.loft("Tail web", [[P(d, y, h) for y, h in ring] for d in (988, 999.5)], "FuryPale"))
        k.outward(g.mesh("Web hole", [P(999.9, y, h) for y, h in ((f * 32.6, 143), (f * 34.2, 137.6), (f * 27, 138.2))], [(0, 1, 2)], "FuryBlack"), Vector((-1, 0, 0)))


# ---------------------------------------------------------------- wings and tail

def planes(g):
    """Thin swept wings whose roots swell to meet the body, tailplanes that droop a little, and one tall fin."""
    for f in (1, -1):
        rows = [(60, 447, 246, 124.5, 15), (81, 463, 230.5, 124.5, 13.5), (100, 477.3, 216, 124.3, 11), (130, 499.8, 193.3, 124, 9), (180, 537.4, 155.7, 123.6, 7.2), (260, 597.4, 95.6, 123, 4.6), (330, 650, 43, 122.5, 2.5), (339, 657, 35.6, 122.4, 2.2), (344, 664, 27, 122.4, 1.2)]
        scaled = lambda rows: [(y * T, (MID - d) * T, c * T, (h - LEVEL) * T, t * T) for y, d, c, h, t in rows]
        w = g.wing(scaled(smooth_rows(rows, 3)), "FurySide", f, "Wing")
        k.second_paint(g, w.obj, "FuryBelly", lambda c: k.w_below(w, c))
        k.crisp(w.obj, 50)
        w.obj["flat"] = True  # its contact shadow would cross the body's skin in teeth
        paint_age(w.obj, 0.05)
        k.joints(g, w, "FurySeam", "FuryInk", [(92 * T, 224 * T, 0.745), (228 * T, 326 * T, 0.72)], [(86 * T, 334 * T, 0.13), (90 * T, 226 * T, 0.44)], [(y * T, 0.13, 0.73) for y in (118, 168, 226, 282)], width=0.0014)
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            fasteners(g, on, [(lerp(90, 332, (i + 0.5) / 54) * T, u) for i in range(54) for u in (0.145, 0.70)], 0.0011, "FuryBolt", 0.0009)
            fasteners(g, on, [(y * T + d * 0.006, u) for y in (118, 168, 226, 282) for u in (0.2, 0.27, 0.34, 0.41, 0.48, 0.55, 0.62) for d in (1, -1)], 0.0011, "FuryBolt", 0.0009)
            tile(g, "Yellow edge", on, [(287 * T, 0.0), (299 * T, 0.0), (299 * T, 0.10), (287 * T, 0.09)], "FuryYellow", 0.0008, (0, 0, face), 4, 0.02)
            for y in (112, 205, 246, 308):  # hinge covers under the flaps
                c = on(y * T, 0.72, 0, face)
                if face < 0:
                    k.fairing(g, c, 0.085, 0.0062, "FuryBelly", "Hinge cover")
            hatch(g, on, 134 * T, 156 * T, 0.50, 0.66, "FurySeam", "FuryBolt", (3, 4), 0.14, 0.0013, r=0.0010)
            # The light on a small pod, above and below.
            c = Vector(on(307 * T, 0.43, 0))
            k.fairing(g, c, 0.045, 0.0052, "FurySide" if face > 0 else "FuryBelly", "Light pod")
            g.ball("Navigation light", c + Vector((0.006, 0, face * 0.0035)), (0.0085, 0.0052, 0.0048), "Red" if f > 0 else "Jade", 18, 10)

        rows = [(28, 860, 140, 134.2, 8), (40, 867.6, 131.1, 134, 7.6), (70, 887, 108.5, 133.2, 6), (120, 919.4, 70.6, 131.9, 3.8), (172, 953, 31.7, 130.5, 2), (176, 958, 25.5, 130.4, 1.1)]
        w = g.wing(scaled(rows), "FurySide", f, "Tailplane")
        k.second_paint(g, w.obj, "FuryBelly", lambda c: k.w_below(w, c))
        k.crisp(w.obj, 50)
        w.obj["flat"] = True
        for face in (1, -1):
            on = lambda y, u, gap, face=face: w.at(y, u, face, gap)
            seams(g, on, [[(52 * T, 0.02), (52 * T, 0.98)], [(54 * T, 0.16), (168 * T, 0.18)], [(54 * T, 0.72), (168 * T, 0.70)], [(112 * T, 0.16), (112 * T, 0.72)]], 0.0013, "FurySeam", 0.0009, 0.05)
            fasteners(g, on, [(lerp(57, 166, (i + 0.5) / 24) * T, u) for i in range(24) for u in (0.20, 0.68)], 0.0010, "FuryBolt", 0.0008)
            tile(g, "Yellow edge", on, [(163 * T, 0.0), (172 * T, 0.0), (172 * T, 0.16), (163 * T, 0.13)], "FuryYellow", 0.0007, (0, 0, face), 4, 0.02)
        c = P(938, f * 47, 134.8)  # the pin it turns on
        g.tube("Tailplane pivot", c - Vector((0, f * 0.02, 0)), c + Vector((0, f * 0.016, 0)), 0.0125, "FurySide", 0.010, 28)
    fin(g)


def fin(g):
    rows = [(166, 790, 163, 0, 9.4), (190, 797, 163, 0, 9.2), (194, 812, 149.3, 0, 9), (199, 824, 138.6, 0, 8.8), (322, 938.3, 63.4, 0, 4), (326, 943, 60, 0, 3)]
    w = g.wing([((h - LEVEL) * T, (MID - d) * T, c * T, 0, t * T) for h, d, c, _, t in rows], "FuryFin", 1, "Fin", vertical=True, borders=[(h - LEVEL) * T for h in (215, 235, 255, 275, 295, 310)])
    k.crisp(w.obj, 50)
    paint_age(w.obj, 0.06)
    for face in (1, -1):
        def on(d, h, gap=0, face=face):
            z = (h - LEVEL) * T
            i = next(j for j in range(1, len(rows)) if h <= rows[j][0] or j == len(rows) - 1)
            a, b = rows[i - 1], rows[i]
            t = (h - a[0]) / (b[0] - a[0])
            front, chord = lerp(a[1], b[1], t), lerp(a[2], b[2], t)
            return Vector(w.at(z, max(0.0, min(1.0, (d - front) / chord)), face, gap))
        hinge = [(964, 325.6), (923.5, 190.5)]
        draw(g, lambda a, b, gap: on(a, b, gap), [hinge], 0.9, "FuryFaint", 0.0007, "Rudder gap")
        draw(g, lambda a, b, gap: on(a, b, gap), [[(963.1, 325.6), (922.6, 190.5)]], 0.9, "FuryBlack", 0.0009, "Rudder gap")
        draw(g, lambda a, b, gap: on(a, b, gap), [[(923, 189.8), (956.6, 185.6)]], 0.9, "FuryFaint", 0.0007, "Rudder foot")
        draw(g, lambda a, b, gap: on(a, b, gap), [[(838, 200.6), (921, 190.6)], [(921, 284), (866.5, 229), (868, 205)]], 0.45, "FuryInk", 0.0006, "Fin joint")
        fasteners(g, on, [(lerp(842, 918, i / 24), lerp(202.3, 193, i / 24)) for i in range(25)] + [(lerp(957, 919, i / 30), lerp(318, 196, i / 30)) for i in range(31)], 0.0011, "FuryBolt", 0.0008)
        tile(g, "Yellow edge", on, [(943.5, 325.8), (958, 325.8), (958, 322.6), (941, 322.6)], "FuryYellow", 0.0008, (0, face, 0), 3, 4)
        shapes(g, on, [[(862.8, 237.5), (861.4, 229.5), (845, 210), (843, 211.8)], [(845, 210), (832.5, 209), (835.5, 212), (843, 211.8)]], "FuryFaint", 0.0008)
        side = lambda d, h: lambda a, b, gap=0: on(d + face * a, h + b, gap)
        aft = 905.8 if face < 0 else 879.2
        block(g, side(907.5, 241.8), "AI", 20.5, "FuryMark", 0.80, 1.5)
        block(g, side(887.5 if face < 0 else 897.5, 213.6), "1001", 10.4, "FuryMark", 0.80, 1.35)
        block(g, side(aft, 216.4), "AF", 4.5, "FuryMark", 0.80, 1.2)
        block(g, side(aft, 210.6), "25", 4.5, "FuryMark", 0.80, 1.2)
        badge(g, side(928.5, 274))


def badge(g, at):
    """A command badge in pale grey: a shield with a pair of wings, over a scroll."""
    shield = [(-9.4, 10), (-7.2, 11.6), (7.2, 11.6), (9.4, 10), (8.2, 2), (5.5, -3.5), (0, -8), (-5.5, -3.5), (-8.2, 2), (-9.4, 10)]
    draw(g, at, [shield, [(-11, -1.5), (-10.5, -5.5), (0, -11), (10.5, -5.5), (11, -1.5), (8.6, -2.6), (7.5, -5), (0, -8.8), (-7.5, -5), (-8.6, -2.6), (-11, -1.5)]], 0.75, "FuryMark", 0.0010, "Badge")
    wing = [(0.5, -5.6), (1.1, 1.5), (4.0, 9.8), (5.8, 6.2), (5.2, 1.2), (3.2, -3)]
    shapes(g, at, [wing, [(-x, y) for x, y in wing[::-1]]], "FuryMark", 0.0010, "Badge")


def emblem(g, at, paint):
    """The Air Force's winged star, in faint grey."""
    for s in (1, -1):
        shapes(g, at, [[(s * x, y) for x, y in o] for o in (
            [(11, 9.5), (10.4, 5.2), (4.6, 0), (4.2, 1.9), (8.6, 5.9)], [(9.9, 3.9), (8.9, 1), (3.7, -2), (3.9, -0.7)], [(8, 0.1), (6.6, -2.1), (2.6, -3.6), (3.2, -2.5)], [(1.3, -5.1), (3, -4.9), (4.3, -6.9), (2.2, -7.3)])], paint, name="Emblem")
    shapes(g, at, [[(0, -1.7), (1.9, -3.6), (0, -5.5), (-1.9, -3.6)], [(0, -6.1), (0.9, -7.2), (0, -8.4), (-0.9, -7.2)]], paint, name="Emblem")


# ---------------------------------------------------------------- paint and joints

def markings(g):
    for f in (1, -1):
        side = flank(f)
        at = lambda d, h: local(side, seen([(d, h)], f)[0][0], h, f)
        block(g, at(637.5, 176.2), "YFQ-44A", 14.2, "FuryMark", 1.12, 1.45, 1.4)
        for i, (text, wide, h) in enumerate((("Anduril Industries", 27, 181.2), ("Collaborative", 21, 175.4), ("Combat", 13, 172.2), ("Aircraft", 12, 169.0))):
            left = 578.5 if f < 0 else 551.5
            spot = at(left + f * wide / 2 if f > 0 else left - wide / 2, h)
            k.outward(k.letters(g, text, wide, lambda a, b: spot(a, b, 0.0014), "FuryFaint", 1), k.facing(spot))
        block(g, at(341, 138.4), "ANDURIL", 5.2, "FuryFaint", 1.05, 1.1, 2.2)
        draw(g, at(341 - f * 26, 138.6), [[(-3.2, -2.2), (0, 3), (3.2, -2.2), (-3.2, -2.2)], [(-1.2, -2.2), (0.6, 0.6)]], 0.8, "FuryFaint")
        emblem(g, at(750, 139.5), "FuryFaint")
        block(g, at(713.5, 97.8), "U.S. AIR FORCE", 7.6, "FuryInk", 0.96, 1.35, 2.0)
        mark = [(-6.6, 4.4), (6.6, 4.4), (0, -4.4), (-6.6, 4.4)]
        for d, h, q in ((312, 101, 1.0), (982, 154, 1.02)):
            spot = at(d, h)
            draw(g, spot, [[(x * q, y * q) for x, y in mark]], 1.1, "FuryYellow", 0.0007, "Rescue mark")
            k.disc(g, lambda a, b, gap: spot(a, b - 2.2, gap), 1.1, "FuryYellow", 0.0009, 12)
        shapes(g, at(244, 128.7), [[(-16, 1), (16, 1), (16, -1), (-16, -1)]], "FuryYellow")
        line = lambda path: seen(path, f)
        dark = lambda a, b, gap: side(a, b, gap)
        shapes(g, dark, [line([(402.5, 131), (397, 131), (410, 123.9), (419, 123.9)])], "FuryInk")
        draw(g, dark, [line([(400, 130.8), (360, 131), (320, 131), (272, 130.6)])], 0.9, "FuryInk")
        # The stepped dark line that runs back to the tailplane.
        shapes(g, dark, [line([(800, 130), (795, 130), (783, 117.4), (789.5, 117.4)])], "FuryInk")
        draw(g, dark, [line([(798, 129.6), (830, 131), (874, 133.2)])], 1.6, "FuryInk")
        shapes(g, dark, [line([(811 + 4.6 * i + a, 117.4 + b) for a, b in ((0, 0), (1.5, 0), (4.5, 5), (3, 5))]) for i in range(4)], "FuryBlack")
        shapes(g, dark, [line([(x, h) for x, h in SQUARE])], "FuryFin", 0.0007, "Sensor window")
        # Joints seen in the photos.
        frame = [(305, 152.6), (279.5, 153.4), (267.5, 129.6), (299.5, 129.4), (305, 152.6)]
        seams(g, side, [line(p) for p in (frame, [(305, 152.6), (314.5, 153.4), (287.5, 184)], [(164.6, 167), (137.5, 119.4)], [(186, 166), (174, 142)], [(266, 129.8), (182, 130)], [(215, 155.4), (188, 155.2)], [(470, 126), (478, 141), (502, 143)], [(502, 143), (530, 142.5)])], 0.0016, "FurySeam", 0.0009, 0.02)
        fasteners(g, side, line([(lerp(a[0], b[0], (i + 0.5) / 8), lerp(a[1], b[1], (i + 0.5) / 8)) for a, b in itertools.pairwise([(302.6, 151.2), (280.8, 152), (270, 131), (298, 130.8), (302.6, 151.2)]) for i in range(8)]), 0.0010, "FuryBolt", 0.0011)
        fasteners(g, side, line([(lerp(164, 137, i / 20) + 1.8, lerp(166, 120, i / 20)) for i in range(1, 21)]), 0.0010, "FuryBolt", 0.0011)
        # The long row of screws on the dark paint, some of them bare, and the groups above it.
        rail = lambda d: lerp(178.5, 184, ease((d - 250) / 260)) + lerp(0, 1.4, ease((d - 560) / 200))
        fasteners(g, side, line([(d, rail(d)) for d in range(318, 760, 5)]), 0.0011, "FuryBolt", 0.0011)
        fasteners(g, side, line([(d, rail(d)) for d in (345, 364, 427, 439, 451, 459, 617, 628, 633, 640, 661, 667, 676, 684, 711, 726, 755)]), 0.0022, "FuryMark", 0.0013)
        for d in (458, 585, 641, 690):
            fasteners(g, side, line([(d + a, 186.5 + 2.6 * i) for a in (-2.6, 2.6) for i in range(4)]), 0.0010, "FuryBolt", 0.0011)
        fasteners(g, side, line([(516 - 5 * i, 192.6) for i in range(14)] + [(570 - 4 * i, 188.4) for i in range(10)]), 0.0010, "FuryBolt", 0.0011)
        fasteners(g, side, line([(922 + 12.5 * cos(a), 152.5 + 8 * sin(a)) for a in (i * tau / 18 for i in range(18))]), 0.0010, "FuryBolt", 0.0011)
        # Rows on the belly, by the engine's doors.
        door = [(618, 108), (776, 110), (842, 109.5), (850, 106), (836, 101), (770, 92.4), (700, 86), (618, 84)]
        seams(g, side, [line(door + door[:1])], 0.0013, "FurySeam", 0.0009, 0.03)
        fasteners(g, side, line([(lerp(a[0], b[0], (i + 0.5) / n), lerp(a[1], b[1], (i + 0.5) / n) + e) for a, b, n, e in ((door[0], door[1], 26, -1.8), (door[1], door[2], 11, -1.8), (door[4], door[5], 10, 2), (door[5], door[6], 11, 2), (door[6], door[7], 13, 2)) for i in range(n)]), 0.0010, "FuryBolt", 0.0010)
        k.disc(g, at(374, 92), 2.3, "FuryMetal", 0.0008, 20)
        k.disc(g, at(374, 92), 1.3, "FuryBlack", 0.0013, 16)
        k.disc(g, at(856, 125.4), 1.7, "FuryBlack", 0.0009, 16)
    # Joints round the back and the belly.
    for d, a, b in ((470, 0.62, 1.38), (600, 0.42, 1.58), (700, 0.30, 1.70), (868, 0.12, 0.70), (868, 1.30, 1.88), (968, 0.05, 1.95)):
        seams(g, back, [[(d, lerp(a, b, i / 40)) for i in range(41)]], 0.0013, "FurySeam", 0.0008, 0.03)
    for d, a, b in ((700, 0.25, 1.75), (862, 0.10, 1.90)):
        seams(g, keel, [[(d, lerp(a, b, i / 40)) for i in range(41)]], 0.0013, "FurySeam", 0.0008, 0.03)
        fasteners(g, keel, [(d - 2.4, lerp(a, b, (i + 0.5) / 30)) for i in range(30)], 0.0010, "FuryBolt", 0.0009)
    under = lambda sheet: lambda d, y, gap=0: sheet(d, sheet.by_y(d, y) if abs(y) > 0.05 else 1, gap)
    for d0, d1, w in ((626, 664, 15), (714, 752, 16), (770, 806, 15), (868, 900, 14)):
        hatch(g, under(keel), d0, d1, -w, w, "FurySeam", "FuryBolt", (6, 5), 0.10, 0.0013, r=0.0010)
    for d0, d1, w in ((60, 120, 14), (168, 226, 18)):
        hatch(g, under(bow), d0, d1, -w, w, "FurySeam", "FuryBolt", (7, 5), 0.10, 0.0013, r=0.0010)
    seams(g, bow, [[(138, 0.02 + 1.96 * i / 30) for i in range(31)], [(287, 0.05 + 1.9 * i / 30) for i in range(31)]], 0.0014, "FurySeam", 0.0008)
    for spot, middle in (((164.6, 167), 166), ((287.5, 184), 283)):  # the side's joints meet over the back
        d, h = seen([spot])[0]
        v = back.by_h(d, h, 1)
        seams(g, back, [[(lerp(middle, d, abs(i / 10 - 1) ** 2), lerp(v, 2 - v, i / 20)) for i in range(21)]], 0.0016, "FurySeam", 0.0009, 0.02)


# ---------------------------------------------------------------- what stands on the skin

def blade(g, d, h, high, chord, sweep, up=1, paint="FuryBlack", thick=1.5, y=0):
    """A swept blade aerial on its foot; `sweep` is how far its tip lies behind its root."""
    with placed(g, Matrix.Translation(P(d, y, h))):
        plate(g, "Aerial", [(chord / 2 * T, -up * T), (-chord / 2 * T, -up * T), ((-sweep - chord * 0.18) * T, up * high * T), ((-sweep + chord * 0.16) * T, up * high * T)], thick * T, paint, 0.25)
        g.box("Aerial foot", (0, 0, up * 0.2 * T), (chord * 1.25 * T, thick * 2.6 * T, 0.9 * T), paint, 0.0006)


def fittings(g):
    top = lambda d: BACK(d)[1]
    # The long air-data boom, its thin front part with a stub and a weather vane, and its needle.
    line = lambda d: P(d, 0, lerp(122.0, 120.6, (18 - d) / 180))
    for d0, d1, r0, r1, paint in ((24, -52, 4.1, 3.9, "FuryBoom"), (-52, -62, 3.9, 2.6, "FuryBoom"), (-62, -68, 2.6, 2.3, "FuryInk"), (-68, -138, 2.2, 1.7, "FuryMetal"), (-138, -161, 1.2, 0.9, "FuryBoom"), (-161, -163.5, 0.9, 0.2, "FuryMetal")):
        g.tube("Air-data boom", line(d0), line(d1), r0 * T, paint, r1 * T, 24)
    for d, r in ((-50, 4.0), (-68.5, 2.45), (-138, 1.8)):
        g.torus("Boom collar", line(d), (1, 0, 0), r * T, 0.35 * T, "FuryMetal", 26, 6)
    c = line(-86)
    g.tube("Boom stub", c, c + Vector((0, 0, 9.5 * T)), 2.5 * T, "FuryMetal", 2.5 * T, 20)
    g.tube("Stub cap", c + Vector((0, 0, 9.5 * T)), c + Vector((0, 0, 10.4 * T)), 2.9 * T, "FuryBoom", n=20)
    g.tube("Stub foot", c + Vector((0, 0, 1.2 * T)), c + Vector((0, 0, 3.2 * T)), 4.2 * T, "FuryBoom", 2.7 * T, 20)
    a = line(-105)
    b = a + Vector((0, 0, -17.5 * T))
    g.tube("Vane post", a, b, 0.55 * T, "FuryMetal", n=10)
    g.tube("Vane arm", b + Vector((9 * T, 0, 0)), b + Vector((-8 * T, 0, 0.4 * T)), 0.45 * T, "FuryMetal", n=10)
    g.ball("Vane weight", b + Vector((9 * T, 0, 0)), (1.6 * T, 0.8 * T, 0.8 * T), "FuryMetal", 12, 8)
    g.box("Vane", b + Vector((-11.5 * T, 0, -0.8 * T)), (7 * T, 0.5 * T, 4.2 * T), "FuryBoom", 0.0004)
    g.tube("Vane post", a, a + Vector((0, 11 * T, 0)), 0.55 * T, "FuryMetal", n=10)
    g.box("Vane", a + Vector((-7 * T, 11 * T, 0)), (8 * T, 4 * T, 0.5 * T), "FuryBoom", 0.0004)

    # The sensor's hump on the nose: a faired housing with a raked window.
    rings = []
    for d, w, high in ((172.5, 8.6, 1.2), (176.5, 8.8, 7.4), (180, 9, 8.4), (186, 8.9, 8.6), (194, 7.8, 6.6), (203, 5.6, 3.4), (212, 2.4, 0.4)):
        rings.append([P(d, w * math.copysign(abs(cos(a)) ** 0.7, cos(a)), top(d) - 3 + (high + 3) * sin(a) ** 0.62) for a in (i * pi / 24 for i in range(25))] + [P(d, -w, top(d) - 5), P(d, w, top(d) - 5)])
    k.crisp(k.recalc(g.loft("Sensor hump", rings, "FuryInk")), 40)
    low, high = P(171.6, 0, top(172) + 0.4), P(176.0, 0, top(176.5) + 6.9)
    frame = lambda a, b, gap: low.lerp(high, b) + Vector((gap * 0.85, a * lerp(7.6, 6.4, b) * T, gap * 0.5))
    k.outward(g.patch("Sensor window", lambda u, v: frame(2 * u - 1, v, 0.0016), "FuryGlass", 6, 4), Vector((1, 0, 0.5)))
    for path in ([(-1, 0), (-1, 1), (1, 1), (1, 0), (-1, 0)],):
        pts = [frame(a, b, 0.0022) for a, b in path]
        for p, q in itertools.pairwise(pts):
            g.tube("Window frame", p, q, 0.55 * T, "FuryPale", n=8)
    lens = frame(0, 0.5, 0.0005)
    g.tube("Lens", lens, lens + Vector((0.0026, 0, 0.0015)), 2.5 * T, "FuryMetal", 2.2 * T, 24)
    g.tube("Lens glass", lens + Vector((0.0024, 0, 0.0014)), lens + Vector((0.0030, 0, 0.0017)), 1.8 * T, "FuryGlass", n=24)

    # The low streamlined housing amidships, open at its front.
    rings = []
    for d, w, high in ((457, 4, 4.6), (459, 9, 5.0), (464, 10.5, 5.2), (473, 10, 4.8), (486, 7.6, 3.2), (498, 4.4, 1.4), (508, 1.6, 0.1)):
        base = 2.6 * ease((466 - d) / 8)
        rings.append([P(d, w * cos(a), top(d) - 1.5 + base + (high + 1.5 - base) * sin(a)) for a in (i * pi / 24 for i in range(25))] + [P(d, -w, top(d) - 2.5 + base), P(d, w, top(d) - 2.5 + base)])
    k.crisp(k.recalc(g.loft("Satellite aerial", rings, "FuryInk")), 40)
    g.tube("Aerial edge", P(457.4, -6.5, top(458) + 4.1), P(457.4, 6.5, top(458) + 4.1), 0.6 * T, "FuryPale", n=8)
    g.tube("Aerial post", P(468, 0, top(468) - 1), P(468, 0, top(468) + 3), 3.2 * T, "FuryBlack", n=18)

    blade(g, 708, top(708) - 0.8, 13.2, 11, 8.5, y=-8)
    for d in (381, 416, 650):
        h = top(d)
        g.tube("Peg", P(d, 0, h - 0.6), P(d + 0.8, 0, h + 1.8), 1.3 * T, "FuryBlack", n=12)
        g.box("Peg head", P(d, 0, h + 2.3), (5.4 * T, 2.4 * T, 1.3 * T), "FuryBlack", 0.0008)
    low = lambda d: KEEL(d)[0]
    blade(g, 811, low(811) + 0.5, 12.5, 12, 7.5, -1)
    blade(g, 706, low(706) + 0.4, 4.4, 6, 3, -1)
    blade(g, 642, low(642) + 0.3, 5.0, 7, 3.2, -1)
    k.strobe(g, P(688, 0, low(688)), -1, 2.3 * T)
    k.drains(g, keel, [(d, v) for d, v in ((616, 0.82), (746, 0.84), (858, 0.88))])

    for f in (1, -1):
        on = flank(f)
        d, h = seen([(166, 151)], f)[0]
        c, n = k.normal(lambda a, b, gap: on(a, b, gap), d, h, 0.5, 0.5)
        out = Vector((0, f, 0.12)).normalized()
        shapes(g, on, [[(d + 4.6, h + 1.2), (d + 1, h + 2), (d - 4, h + 1.2), (d - 4, h - 1), (d + 1, h - 1.8), (d + 4.6, h - 1)]], "FuryMetal", 0.0010, "Probe foot")
        elbow = c + out * 8.5 * T
        g.line("Air-data probe", curve([c + Vector((-1.5 * T, 0, 0)), c + out * 4 * T + Vector((1.0 * T, 0, 0.4 * T)), elbow + Vector((5 * T, 0, 1.2 * T)), elbow + Vector((13 * T, 0, 0.8 * T)), elbow + Vector((22 * T, 0, -0.8 * T))], 5), 1.15 * T, "FuryHot", 12)
        g.tube("Probe tip", elbow + Vector((21.6 * T, 0, -0.75 * T)), elbow + Vector((25 * T, 0, -1.4 * T)), 0.95 * T, "FuryMetal", 0.45 * T, 12)
        for d, h in ((150, 130), (150, 126.6)):  # static ports
            k.disc(g, local(on, d, h, f), 1.0, "FuryMetal", 0.0008, 14)
            k.disc(g, local(on, d, h, f), 0.35, "FuryBlack", 0.0012, 8)


# ---------------------------------------------------------------- the undercarriage

def rolling(g, hub, r, wide, side, holes, hollow=0.40):
    """A tyre with a flat grooved tread, on a white hub with a ring of holes."""
    hub = Vector(hub)
    with placed(g, Matrix.Translation(hub) @ Matrix.Rotation(side * pi / 2, 4, "Z")):  # x now runs outboard
        w = wide / 2
        half = [(0.62, 0.60), (0.80, 0.63), (0.96, 0.70), (1.0, 0.79), (0.97, 0.88), (0.86, 0.95), (0.70, 0.985)]
        tread = [(0.62, 0.995), (0.60, 0.97), (0.54, 0.97), (0.52, 1.0), (0.24, 1.0), (0.22, 0.972), (0.16, 0.972), (0.14, 1.0)]
        row = half + tread
        k.crisp(turned(g, "Tyre", [(x * w, q * r) for x, q in row] + [(-x * w, q * r) for x, q in row[::-1]], "Tyre", 56, caps=False), 30)
        for s in (1, -1):
            k.crisp(k.recalc(turned(g, "Wheel rim", [(s * x * w, q * r) for x, q in ((0.50, 0.60), (0.70, 0.625), (0.74, 0.60), (0.72, 0.565), (0.46, 0.545), (hollow, 0.50), (hollow, 0.24), (0.62, 0.20), (0.66, 0.15), (0.66, 0.0005))], "FuryLeg", 48, caps=False)), 30)
            g.torus("Rim ring", (s * 0.73 * w, 0, 0), (1, 0, 0), 0.60 * r, 0.014 * r, "FuryMetal", 44, 6)
            for i in range(holes):
                a = i * tau / holes
                turned(g, "Hub hole", [(s * (hollow * w), 0.075 * r), (s * (hollow * w + 0.0005), 0.072 * r)], "FuryBlack", 14, (0, 0.40 * r * cos(a), 0.40 * r * sin(a)))
                turned(g, "Hub bolt", [(s * hollow * w, 0.024 * r), (s * (hollow * w + 0.0026), 0.022 * r)], "FuryMetal", 6, (0, 0.30 * r * cos(a + pi / holes), 0.30 * r * sin(a + pi / holes)))
            turned(g, "Axle cap", [(s * 0.64 * w, 0.115 * r), (s * 0.78 * w, 0.09 * r), (s * 0.80 * w, 0.0005)], "FuryMetal", 20)


def leaf(g, corners, thick, inner, paint="FuryBelly", ribs=4, liner="FuryBay"):
    """An open door from its corners (two on the hinge, then the two below them), with a frame and ribs on its `inner` side."""
    a, b, c, d = map(Vector, corners)
    n = (b - a).cross(d - a).normalized()
    n = n if n.dot(Vector(inner)) > 0 else -n
    t = n * thick * T
    at = lambda u, v, q=0.0: a.lerp(b, u).lerp(d.lerp(c, u), v) + t * q
    edge = [(0, 0), (1, 0), (1, 1), (0, 1)]
    k.recalc(g.mesh("Door", [at(u, v, q) for q in (0, 1) for u, v in edge], [(0, 1, 2, 3), (4, 5, 6, 7), *[(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)]], paint))
    k.outward(g.mesh("Door lining", [at(u, v, 1.08) for u, v in ((0.03, 0.05), (0.97, 0.05), (0.97, 0.95), (0.03, 0.95))], [(0, 1, 2, 3)], liner), n)

    def bar(p, q, wide, high):
        p, q = at(*p, 1), at(*q, 1)
        w = (q - p).normalized().cross(n) * wide * T / 2
        up = n * high * T
        k.recalc(g.mesh("Door rib", [p - w, p + w, q + w, q - w, p - w + up, p + w + up, q + w + up, q - w + up], [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "FuryRib"))
    for p, q in (((0.04, 0.10), (0.96, 0.10)), ((0.04, 0.90), (0.96, 0.90)), ((0.04, 0.50), (0.96, 0.50))):
        bar(p, q, 1.5, 1.3)
    for i in range(ribs + 1):
        u = lerp(0.05, 0.95, i / ribs)
        bar((u, 0.10), (u, 0.90), 1.2, 1.0)
    surface = lambda u, v, gap: at(u, v, 1.08) + n * gap
    fasteners(g, surface, [((i + 0.5) / 22, v) for i in range(22) for v in (0.055, 0.945)], 0.0010, "FuryMetal", 0.0006)
    for i in range(3):
        u = lerp(0.12, 0.88, i / 2)
        g.tube("Door hinge", at(u - 0.03, -0.01, 0.5), at(u + 0.03, -0.01, 0.5), 1.3 * T, "FuryMetal", n=10)
    return at


def rod(g, name, a, b, r, paint, end=None, n=20):
    g.tube(name, a, b, r * T, paint, None if end is None else end * T, n)


def main_gear(g, f):
    Q = lambda d, y, h: P(d, f * y, h + 4)  # parked, the legs are pressed in by this much against the take-off photo
    top, knee, hub = P(568, f * 61, 103), Q(576, 71.5, 42), Q(576, 90, 22)
    way = (knee - top).normalized()
    rod(g, "Main leg", top, top.lerp(knee, 0.80), 4.6, "FuryLeg", 4.4, 28)
    rod(g, "Main oleo", top.lerp(knee, 0.78), knee, 3.1, "FuryChrome", n=24)
    for t, r in ((0.30, 4.9), (0.55, 4.9), (0.79, 5.1)):
        g.torus("Leg collar", top.lerp(knee, t), way, r * T, 0.7 * T, "FuryMetal", 28, 6)
    # The knuckle below carries the axle behind and outside it.
    g.box("Knuckle", Q(576, 72, 34), (12 * T, 10 * T, 21 * T), "FuryLeg", 2 * T)
    g.box("Knuckle foot", Q(576.5, 74, 22), (15 * T, 10 * T, 13 * T), "FuryLeg", 2.5 * T)
    rod(g, "Axle", Q(576, 72, 22), hub, 4.0, "FuryMetal")
    for d, h in ((571.5, 40), (580.5, 40), (571.5, 29), (580.5, 29)):
        rod(g, "Knuckle bolt", Q(d, 66.9, h), Q(d, 65.4, h), 1.3, "FuryMetal", n=6)
    rolling(g, hub, 21.7 * T, 16 * T, f, 10)
    for i, q in enumerate((0.50, 0.45, 0.40)):
        y = 81.2 - 1.8 * i
        rod(g, "Brake disc", Q(576, y, 22), Q(576, y - 1.1, 22), q * 21.7, "FuryHot" if i % 2 else "FuryMetal", n=36)
    for a in (0.7, 2.4, 4.3):
        g.box("Brake caliper", Q(576 + 8.6 * cos(a), 79.6, 22 + 8.6 * sin(a)), (6 * T, 6 * T, 6 * T), "FuryInk", 0.8 * T)
    # The folding brace, with its gilt actuator, up to the edge of the belly.
    low, high = Q(566.5, 65, 41), P(541, f * 30, 82)
    rod(g, "Side brace", low, low.lerp(high, 0.52), 3.5, "FuryLeg", 3.3, 24)
    rod(g, "Side brace rod", low.lerp(high, 0.50), high, 2.3, "FuryChrome", n=20)
    rod(g, "Brace head", low.lerp(high, 0.72), low.lerp(high, 0.90), 4.0, "FuryInk", n=22)
    for t in (0.06, 0.28, 0.51):
        g.torus("Brace collar", low.lerp(high, t), high - low, 3.5 * T, 0.6 * T, "FuryMetal", 24, 6)
    shift = Vector((6.2 * T, 0, -2.0 * T))
    rod(g, "Brace actuator", low.lerp(high, 0.10) + shift, low.lerp(high, 0.42) + shift, 2.5, "FuryGold", n=20)
    rod(g, "Brace actuator rod", low.lerp(high, 0.40) + shift, low.lerp(high, 0.66) + shift * 0.6, 1.4, "FuryChrome", n=14)
    for p in (low, low.lerp(high, 0.10) + shift * 0.6):
        g.tube("Brace pin", p - Vector((5 * T, 0, 0)), p + Vector((5 * T, 0, 0)), 1.7 * T, "FuryMetal", n=14)
    rod(g, "Drag brace", P(548, f * 47, 97), P(571.5, f * 67, 66), 1.9, "FuryLeg", n=16)
    for i, q in enumerate((0.0, 2.6)):  # brake lines loop behind the leg
        g.line("Brake line", curve([P(574, f * 62, 96 - q), P(583 + q, f * 67, 78), P(593 + q, f * 71, 56), P(590 + q, f * 74, 44), P(582, f * 79, 36)], 6), 0.75 * T, "Hose", 8)
    for t in (0.25, 0.62):
        g.box("Line clamp", top.lerp(knee, t) + Vector((-4.9 * T, 0, 0)), (2.6 * T, 3.4 * T, 1.8 * T), "FuryMetal", 0.4 * T)


def nose_gear(g):
    top = P(360, 0, 90)
    rod(g, "Nose leg", top, P(360, 0, 62), 4.6, "FuryLeg", 4.4, 26)
    rod(g, "Nose oleo", P(360, 0, 64), P(360, 0, 50), 3.2, "FuryChrome", n=24)
    rod(g, "Steering collar", P(360, 0, 64.5), P(360, 0, 60), 5.6, "FuryInk", n=26)
    rod(g, "Fork hub", P(360, 0, 52), P(360, 0, 45), 4.6, "FuryLeg", 4.8, 24)
    hub = P(356, 0, 22.4)
    rolling(g, hub, 18.2 * T, 12.5 * T, 1, 6, 0.44)
    # One arm, on the starboard side, reached by an arch over the tyre.
    g.box("Fork arch", P(359.6, -3.4, 43.8), (9 * T, 17 * T, 4.4 * T), "FuryLeg", 1.4 * T)
    with placed(g, Matrix.Translation((0, -10.6 * T, 0))):
        q = lambda d, h: ((MID - d) * T, (h - LEVEL) * T)
        plate(g, "Fork arm", [q(364.6, 46), q(355, 46), q(351, 24), q(353, 18.4), q(358.6, 17.8), q(361.4, 22)], 3.4 * T, "FuryLeg", 0.12)
    rod(g, "Nose axle", P(356, -14, 22.4), P(356, 6, 22.4), 2.1, "FuryMetal", n=18)
    rod(g, "Axle nut", P(356, -12.2, 22.4), P(356, -14.8, 22.4), 3.2, "FuryMetal", n=6)
    for h in (40, 34, 29):
        rod(g, "Arm bolt", P(358, -12, h), P(358, -13, h), 1.0, "FuryMetal", n=6)
    for y in (2.6, -2.6):  # scissor links behind the leg
        g.line("Scissor link", [P(364, y, 61), P(374, y * 0.7, 53), P(364, y, 48)], 1.1 * T, "FuryInk", 10)
    g.tube("Link pin", P(374, -3.4, 53), P(374, 3.4, 53), 1.4 * T, "FuryMetal", n=12)
    for y in (1, -1):
        rod(g, "Drag strut", P(398, y * 11, 88), P(363, y * 3.6, 68), 2.0, "FuryLeg", n=16)
        rod(g, "Steering jack", P(364, y * 7.4, 68), P(356, y * 6.8, 62), 1.7, "FuryMetal", n=14)
    rod(g, "Retraction jack", P(412, 5, 89), P(384, 2, 82), 2.6, "FuryInk", n=18)
    rod(g, "Retraction rod", P(386, 2.2, 82.5), P(365, 0, 76), 1.4, "FuryChrome", n=14)
    c = P(354.8, 0, 69)
    rod(g, "Taxi light", c, c + Vector((5 * T, 0, -0.4 * T)), 3.6, "FuryMetal", 4.4, 26)
    rod(g, "Taxi light glass", c + Vector((4.9 * T, 0, -0.4 * T)), c + Vector((5.5 * T, 0, -0.45 * T)), 4.0, "Ice", n=26)
    g.line("Steering line", curve([P(365, 3, 90), P(368, 4, 76), P(366, 5, 62), P(366, 4, 48)], 6), 0.7 * T, "Hose", 8)


def undercarriage(g, bays):
    nose, *wheels = bays
    pocket(g, nose, (0, 0, 13), "FuryBay", None, "Nose bay")
    for f, part in zip((1, -1), wheels):
        pocket(g, part, (0, -f * 6, 22), "FuryBay", None, "Wheel bay")
    with g.gear():
        for f in (1, -1):
            main_gear(g, f)
            # The long belly door hangs from its inner edge, the short one from the wing's root beside the leg.
            at = leaf(g, [P(462, f * 17.5, 78.4), P(602, f * 17.5, 78.8), P(586, f * 41, 53.5), P(474, f * 41, 53.5)], 1.6, (0, f, 0.4), ribs=7)
            rod(g, "Door jack", at(0.22, 0.45, 1.6), P(494, f * 36, 92), 1.3, "FuryChrome", n=14)
            leaf(g, [P(465, f * 73, 111.5), P(545, f * 73.5, 111.5), P(556, f * 90.5, 86), P(466, f * 90, 86)], 1.6, (0, -f, -0.5), ribs=4)
            rod(g, "Door link", P(520, f * 60, 100), P(520, f * 80, 95.5), 1.2, "FuryMetal", n=12)
            at = leaf(g, [P(352, f * 17.2, 78.2), P(450, f * 17.2, 78.2), P(446, f * 39, 54), P(360, f * 39, 54)], 1.5, (0, -f, -0.6), ribs=5)
            rod(g, "Door jack", at(0.6, 0.4, 1.6), P(412, f * 2, 88), 1.1, "FuryChrome", n=14)
        nose_gear(g)
    with g.gear(up=True):
        for spots, norms, faces in bays:
            piece(g, "Shut gear door", spots, norms, faces, "FuryBelly", 0.0003)
        rim = lambda path: seams(g, keel, [[*path, path[0]]], 0.0020, "FuryInk", 0.0012, 0.03)
        rim([(d, keel.by_y(d, y)) for d, y in NOSE_BAY])
        seams(g, keel, [[(350, 1), (452, 1)]], 0.0020, "FuryInk", 0.0012)
        for f in (1, -1):
            path = [(d, keel.by_y(d, f * q) if i < 2 else keel.by_h(d, q, f)) for i, (d, q) in enumerate(WHEEL_BAY)]
            rim(path)
            seams(g, keel, [[(d, keel.by_h(d, 86, f)) for d in (462, 510, 560, 604)]], 0.0020, "FuryInk", 0.0012)
            fasteners(g, keel, [(lerp(466, 600, i / 22), keel.by_y(500, f * 19.5)) for i in range(23)], 0.0010, "FuryBolt", 0.0012)
    for f in (1, -1):  # what the bays hold
        for d in (478, 500, 522, 584, 598):
            g.box("Bay frame", P(d, f * 30, 98.5), (1.8 * T, 24 * T, 4 * T), "FuryRib", 0.3 * T)
        for i, paint in enumerate(("FuryMetal", "Wire", "Hose", "FuryGold")):
            g.line("Bay pipe", curve([P(464, f * (20 + 3.2 * i), 95.6), P(520, f * (21 + 3.2 * i), 94.6), P(600, f * (20 + 3.2 * i), 95.6)], 5), (0.6 + 0.12 * (i % 2)) * T, paint, 8)
        rod(g, "Hydraulic bottle", P(486, f * 36, 93), P(516, f * 36, 93), 3.4, "FuryMetal", n=22)
    for d in (372, 392, 412, 432):
        g.box("Bay frame", P(d, 0, 89.8), (1.8 * T, 31 * T, 2.4 * T), "FuryRib", 0.3 * T)
    for y, paint in ((-12, "FuryMetal"), (-9, "Hose"), (11, "Wire"), (8.5, "FuryMetal")):
        g.line("Bay pipe", [P(354, y, 89), P(400, y * 1.05, 88.6), P(448, y, 89)], 0.6 * T, paint, 8)


def fury(g):
    bays = body(g)
    nacelle(g)
    nozzle(g)
    planes(g)
    markings(g)
    fittings(g)
    undercarriage(g, bays)
    k.quiet(g, 0.045)


EXHIBITS = {"fury": ("YFQ-44A-Fury", fury)}
