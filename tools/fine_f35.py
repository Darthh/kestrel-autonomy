"""The detailed F-35A Lightning II, wheels up and with its bays shut, as it flies over KestrelBeam.

Outlines are measured from a shaded three-view drawing and checked against U.S. Air Force and test-flight photographs: 15.67 m
long and 10.67 m across the wings. 1 unit is 4.4 m, and heights count from the tip of the nose. The lines on its belly were traced
through the cameras of those photographs. Flaperons, leading-edge flaps, tailplanes, rudders, nozzle and the pilot's head move.
"""

import itertools
import math
from math import cos, pi, sin, tau

import bmesh
import bpy
from mathutils import Matrix, Vector

import fighter_kit as f
import fine_kit as k
from fighter_kit import Cast, Foil, Frame, Skin, fasteners, glass, step
from fine_kit import seams
from fleet_geometry import lerp, sample

PALETTE = {
    **f.PALETTE,
    "Bolt35Grey": "706f6b", "Bolt35Tape": "86847c", "Bolt35Dark": "525354", "Bolt35Seam": "3c3e40", "Bolt35Mark": "b4b6b4", "Bolt35Fuel": "d2d3ce", "Bolt35Glass": "4a3a1c", "Bolt35Frame": "2a2b2c",
    "Bolt35Helmet": "26282a", "Bolt35Petal": "55565a", "Bolt35Seal": "2f3033", "Bolt35Duct": "35373a", "Bolt35Eots": "2b2014", "Bolt35Vent": "8a7a5c",
    "Bolt35Cove": "2c2d2e", "Bolt35Bolt": "8b8a83", "Bolt35Tag": "d3c596", "Bolt35Cord": "a59f7e", "Bolt35Hood": "24231f", "Bolt35Blue": "3aa7c9", "Bolt35Ash": "7d7c78",
}
FINISH = {
    **f.FINISH, "Bolt35Grey": (0.35, 0.38, 0.15), "Bolt35Tape": (0.20, 0.44, 0.10), "Bolt35Dark": (0.20, 0.46, 0.10), "Bolt35Glass": (0, 0.04, 1.0), "Bolt35Helmet": (0.05, 0.22, 0.8),
    "Bolt35Petal": (0.9, 0.34, 0), "Bolt35Seal": (0.8, 0.42, 0), "Bolt35Eots": (0.2, 0.05, 1.0), "Bolt35Vent": (0.6, 0.35, 0), "Bolt35Blue": (0, 0.10, 1.0), "Bolt35Ash": (0.5, 0.50, 0),
}
CLEAR = {**f.CLEAR, "Bolt35Glass": 0.45, "Bolt35Eots": 0.62}
# Block letters for the stencils, each as strokes through points (x, y) of a grid two wide and four high.
STROKES = {
    "A": "00 03 14 23 20,02 22", "B": "00 04 14 23 12 02,12 21 10 00", "C": "24 04 00 20", "D": "00 04 14 23 21 10 00", "E": "24 04 00 20,02 12", "F": "24 04 00,02 12", "G": "24 04 00 20 22 12", "H": "00 04,20 24,02 22",
    "I": "10 14", "J": "24 20 00 01", "K": "00 04,24 02 20", "L": "04 00 20", "M": "00 04 12 24 20", "N": "00 04 20 24", "O": "00 04 24 20 00", "P": "00 04 24 22 02", "R": "00 04 24 22 02,12 20", "S": "24 04 02 22 20 00",
    "T": "04 24,14 10", "U": "04 00 20 24", "W": "04 00 12 20 24", "Y": "04 12 24,12 10", "3": "04 24 20 00,02 22", "-": "02 22", " ": "",
}

SILL, CHINE, KEEL = 3, 5, 11  # the lines of the canopy's edge, the chine and the lower corner of the forward body
FRONT, REAR, LIP, BELLY = 1.86, 4.64, 4.80, 5.50  # the ends of the glass, and where the forward body meets the one behind it, above and below
CELLS = (2, 3, 3, 5, 6, 6, 4, 4, 5, 3, 5, 4, 4)  # cells between neighbouring lines


def nose(d, w, top, low, z):
    """A section ahead of the canopy: round above, sharp at the chine and flat-sided below it."""
    up, down = top - z, z - low
    wall = [(w * lerp(1, 0.64, t) + 0.075 * w * sin(pi * t), z - down * 0.80 * t) for t in (0.16, 0.34, 0.52, 0.70, 0.86, 1)]
    return d, [(0, top), (0.025 * w, top - 0.001 * up), (0.05 * w, top - 0.003 * up), (0.08 * w, top - 0.006 * up), (0.70 * w, z + 0.68 * up), (w, z), *wall, (0.36 * w, z - 0.955 * down), (0, low)]


def neck(d, top, sill, chine, keel, low, bump=0.0, push=0.02):
    """A section beside the cockpit: the glass, the shoulder, and the wall below the chine with the intake's bump on it."""
    (ys, zs), (yc, zc), (yk, zk) = sill, chine, keel
    h = top - zs
    wall = [(lerp(yc, yk, t) + 0.012 * sin(pi * t) + bump * b, lerp(zc, zk, t)) for t, b in ((0.14, 0.45), (0.32, 0.92), (0.52, 1.0), (0.72, 0.62), (0.88, 0.22))]
    return d, [(0, top), (0.39 * ys, zs + 0.925 * h), (0.73 * ys, zs + 0.60 * h), sill, (lerp(ys, yc, 0.52) + push, lerp(zs, zc, 0.5) + push), chine, *wall, keel, (yk * 0.62, lerp(zk, low, 0.76)), (0, low)]


FORE = [
    nose(0.00, 0.004, 0.004, -0.004, 0), nose(0.10, 0.062, 0.060, -0.058, 0.0), nose(0.25, 0.145, 0.135, -0.130, 0.004), nose(0.50, 0.270, 0.240, -0.240, 0.012), nose(0.75, 0.382, 0.330, -0.340, 0.025),
    nose(1.00, 0.455, 0.405, -0.420, 0.045), nose(1.25, 0.500, 0.470, -0.475, 0.065), nose(1.50, 0.535, 0.530, -0.515, 0.085), nose(1.72, 0.560, 0.600, -0.540, 0.105),
    neck(1.86, 0.660, (0.012, 0.658), (0.575, 0.118), (0.375, -0.440), -0.552, push=0.10),
    neck(1.93, 0.705, (0.140, 0.640), (0.582, 0.125), (0.380, -0.446), -0.556, push=0.07),
    neck(2.05, 0.785, (0.245, 0.618), (0.595, 0.135), (0.390, -0.455), -0.562, push=0.05),
    neck(2.25, 0.918, (0.352, 0.608), (0.622, 0.152), (0.405, -0.465), -0.570, push=0.035),
    neck(2.50, 1.080, (0.462, 0.605), (0.652, 0.175), (0.425, -0.472), -0.584),
    neck(2.75, 1.218, (0.530, 0.605), (0.680, 0.198), (0.440, -0.478), -0.592),
    neck(3.00, 1.312, (0.560, 0.610), (0.710, 0.222), (0.455, -0.484), -0.600),
    neck(3.15, 1.346, (0.566, 0.648), (0.728, 0.236), (0.465, -0.486), -0.606),
    neck(3.70, 1.382, (0.556, 0.806), (0.790, 0.295), (0.510, -0.490), -0.630, 0.015),
    neck(4.10, 1.362, (0.505, 0.920), (0.848, 0.345), (0.545, -0.490), -0.648, 0.075, 0.03),
    neck(4.36, 1.346, (0.440, 0.995), (0.907, 0.383), (0.568, -0.490), -0.659, 0.142, 0.06),
    neck(4.42, 1.341, (0.385, 1.035), (0.922, 0.391), (0.574, -0.490), -0.661, 0.158, 0.06),
    neck(4.54, 1.330, (0.210, 1.170), (0.955, 0.407), (0.587, -0.490), -0.667, 0.188, 0.07),
    neck(4.64, 1.320, (0.050, 1.300), (0.982, 0.418), (0.596, -0.490), -0.671, 0.210, 0.06),
    neck(4.80, 1.305, (0.360, 1.155), (1.020, 0.430), (0.610, -0.490), -0.685, 0.235, 0.05),
    neck(5.10, 1.270, (0.360, 1.120), (1.010, 0.430), (0.610, -0.490), -0.692, 0.250, 0.05),
    neck(5.50, 1.220, (0.360, 1.060), (0.960, 0.420), (0.610, -0.490), -0.700, 0.200, 0.05),
    neck(6.60, 1.130, (0.360, 0.980), (0.700, 0.380), (0.560, -0.470), -0.700, 0.020, 0.05),
]
# From the top middle: the spine to 3, the shoulder, the edge of the trunk or wing root at 6, the bulge under the wing to 8, the
# lower corner of the trunk between 9 and 10, and the belly with its bay doors.
AFT = [
    (4.80, [(0, 1.305), (0.10, 1.297), (0.22, 1.255), (0.36, 1.155), (0.62, 0.875), (1.02, 0.430), (1.480, 0.180), (1.375, -0.050), (1.276, -0.270), (1.198, -0.440), (1.12, -0.485), (0.61, -0.490), (0.378, -0.638), (0, -0.700)]),
    (5.20, [(0, 1.255), (0.11, 1.240), (0.25, 1.180), (0.40, 1.060), (0.68, 0.800), (1.12, 0.490), (1.660, 0.185), (1.580, -0.060), (1.490, -0.290), (1.400, -0.480), (1.27, -0.575), (0.64, -0.620), (0.390, -0.690), (0, -0.715)]),
    (5.70, [(0, 1.200), (0.12, 1.180), (0.27, 1.100), (0.43, 0.970), (0.73, 0.750), (1.20, 0.515), (1.705, 0.190), (1.640, -0.060), (1.565, -0.320), (1.460, -0.560), (1.28, -0.700), (0.66, -0.755), (0.360, -0.765), (0, -0.758)]),
    (6.50, [(0, 1.140), (0.13, 1.115), (0.29, 1.030), (0.46, 0.900), (0.77, 0.715), (1.25, 0.525), (1.740, 0.200), (1.660, -0.070), (1.580, -0.330), (1.470, -0.610), (1.26, -0.790), (0.70, -0.845), (0.350, -0.842), (0, -0.828)]),
    (7.15, [(0, 1.130), (0.14, 1.100), (0.31, 1.010), (0.48, 0.880), (0.80, 0.695), (1.28, 0.520), (1.800, 0.215), (1.690, -0.060), (1.590, -0.300), (1.475, -0.610), (1.26, -0.790), (0.70, -0.850), (0.350, -0.847), (0, -0.838)]),
    (7.87, [(0, 1.125), (0.15, 1.090), (0.33, 0.995), (0.50, 0.862), (0.80, 0.680), (1.32, 0.510), (2.150, 0.235), (1.980, 0.000), (1.720, -0.200), (1.490, -0.580), (1.27, -0.790), (0.70, -0.850), (0.350, -0.849), (0, -0.840)]),
    (8.40, [(0, 1.120), (0.16, 1.085), (0.34, 0.985), (0.52, 0.845), (0.80, 0.670), (1.35, 0.500), (2.340, 0.265), (2.240, -0.040), (1.840, -0.185), (1.490, -0.560), (1.26, -0.785), (0.70, -0.853), (0.350, -0.852), (0, -0.844)]),
    (9.50, [(0, 1.100), (0.18, 1.060), (0.36, 0.960), (0.54, 0.820), (0.80, 0.645), (1.35, 0.480), (2.360, 0.275), (2.250, -0.060), (1.840, -0.190), (1.450, -0.530), (1.22, -0.775), (0.70, -0.860), (0.350, -0.862), (0, -0.855)]),
    (10.5, [(0, 1.070), (0.19, 1.030), (0.38, 0.920), (0.56, 0.755), (0.80, 0.580), (1.30, 0.450), (2.340, 0.265), (2.210, -0.050), (1.800, -0.190), (1.400, -0.480), (1.16, -0.740), (0.68, -0.857), (0.350, -0.867), (0, -0.867)]),
    (11.3, [(0, 1.045), (0.20, 1.005), (0.40, 0.885), (0.58, 0.705), (0.80, 0.530), (1.28, 0.425), (2.320, 0.250), (2.200, -0.030), (1.790, -0.180), (1.500, -0.460), (1.24, -0.620), (0.68, -0.825), (0.340, -0.868), (0, -0.875)]),
    (11.55, [(0, 1.033), (0.203, 0.992), (0.403, 0.870), (0.583, 0.687), (0.797, 0.517), (1.275, 0.418), (2.255, 0.240), (2.120, -0.032), (1.755, -0.180), (1.500, -0.425), (1.245, -0.560), (0.677, -0.773), (0.340, -0.847), (0, -0.866)]),
    (11.61, [(0, 1.030), (0.203, 0.989), (0.404, 0.867), (0.584, 0.683), (0.796, 0.513), (1.274, 0.416), (1.795, 0.228), (1.765, -0.030), (1.660, -0.180), (1.500, -0.414), (1.247, -0.546), (0.677, -0.760), (0.340, -0.842), (0, -0.862)]),
    (12.2, [(0, 1.000), (0.21, 0.955), (0.41, 0.830), (0.59, 0.640), (0.79, 0.480), (1.26, 0.395), (1.785, 0.205), (1.735, -0.030), (1.635, -0.180), (1.490, -0.330), (1.26, -0.400), (0.67, -0.630), (0.340, -0.785), (0, -0.830)]),
    (12.6, [(0, 0.960), (0.21, 0.920), (0.41, 0.795), (0.59, 0.600), (0.77, 0.445), (1.24, 0.375), (1.720, 0.185), (1.680, 0.000), (1.605, -0.150), (1.475, -0.275), (1.24, -0.320), (0.67, -0.500), (0.345, -0.680), (0, -0.735)]),
    (13.3, [(0, 0.855), (0.22, 0.815), (0.42, 0.690), (0.585, 0.50), (0.72, 0.370), (1.20, 0.345), (1.695, 0.170), (1.650, 0.030), (1.580, -0.090), (1.450, -0.190), (1.20, -0.222), (0.70, -0.235), (0.410, -0.430), (0, -0.560)]),
    *((d, [(r * cos(math.radians(a)) * (abs(a) < 90), 0.14 + r * sin(math.radians(a))) for a in (90, 72, 52, 33, 14, -2, -12, -22, -32, -42, -52, -64, -77, -90)]) for d, r in ((13.345, 0.672), (13.42, 0.662))),
]
# How far each line of the rear body starts ahead of or behind LIP: the intake's lip leans back from its outer upper corner.
RAKE = [(0, 0), (CHINE, 0), (6, -0.55), (7, -0.34), (8, -0.14), (9, 0.02), (10, 0.12), (KEEL, BELLY - LIP), (13, BELLY - LIP)]
FIN_LEAN = pi / 2 - 0.342
GUN = [(4.98, 0.0, 0.10), (5.35, 0.075, 0.15), (5.80, 0.130, 0.21), (6.40, 0.155, 0.255), (7.10, 0.160, 0.27), (7.70, 0.130, 0.27), (8.20, 0.070, 0.26), (8.70, 0.0, 0.24)]  # d, height and half width of its fairing


# The hinge lines, from the drawing: d of each at a span along its wing or fin.
SLAT = lambda y: lerp(8.38, 10.30, (y - 2.38) / 2.90)
FLAP = lambda y: lerp(11.72, 11.02, (y - 1.83) / 2.93)
RUDDER = lambda v: lerp(13.38, 14.52, (v - 0.21) / 2.23)
JOINT = 14.12  # where the tail's boom ends and the part of the tailplane that turns behind it begins


def lines_of(t0, t1):
    """The points across the skin from line t0 to line t1."""
    return [i + j / CELLS[i] for i in range(t0, t1) for j in range(CELLS[i])] + [t1]


def span(d0, d1, every, *extra):
    n = max(1, round((d1 - d0) / every))
    ds = [lerp(d0, d1, i / n) for i in range(n + 1)]
    return sorted([d for d in ds if d in (d0, d1) or all(abs(d - e) > 0.4 * every for e in extra)] + list(extra))


def welded(g, name, paint, sheets, degrees=32):
    """Sheets of the port side, each a list of rows of points from the front back, joined with their mirror images into one skin."""
    verts, faces = [], []
    for rows, s in itertools.product(sheets, (1, -1)):
        first, m = len(verts), len(rows[0])
        verts += [(p.x, s * p.y, p.z) for row in rows for p in row]
        found = [(first + j * m + i, first + j * m + i + 1, first + (j + 1) * m + i + 1, first + (j + 1) * m + i) for j in range(len(rows) - 1) for i in range(m - 1)]
        faces += found if s > 0 else [q[::-1] for q in found]
    obj = g.mesh(name, verts, faces, paint, True)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=3e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return k.crisp(obj, degrees) if degrees else obj


def rear_point(rear, d, t):
    """A point on the rear body, whose front leans with the intake's lip and straightens within two metres."""
    y, z = rear.flat(d, t)
    return rear.at(d + sample(RAKE, t)[0] * (1 - step(LIP, LIP + 2.0, d)), y, z)


def band(g, name, surface, a, b, paint, gap=0.0011, every=0.12, cells=2):
    """A filled strip of paint between two paths with as many points each."""
    pile = k.Pile()
    for (a0, a1), (b0, b1) in zip(itertools.pairwise(a), itertools.pairwise(b)):
        n = max(1, math.ceil(max(math.dist(a0, a1), math.dist(b0, b1)) / every))
        verts = [Vector(surface(*(lerp(lerp(p, q, i / n), lerp(r, s, i / n), j / cells) for p, q, r, s in zip(a0, a1, b0, b1)), gap)) for i in range(n + 1) for j in range(cells + 1)]
        w = cells + 1
        pile.add(verts, [(i * w + j, i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j) for i in range(n) for j in range(cells)])
    obj = pile.done(g, name, paint, True, True)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.to_mesh(obj.data)
    bm.free()
    mid = [(p + q) / 2 for p, q in zip(a[0], b[1])]
    return k.outward(obj, Vector(surface(*mid, 0.02)) - Vector(surface(*mid, 0)))


def shift(path, by, closed=False):
    """A path moved `by` to its left, mitred at its corners."""
    pts = [Vector(p) for p in path]
    n, out = len(pts), []
    for i, p in enumerate(pts):
        ways = [(pts[j % n] - pts[(j - 1) % n]).normalized() for j in (i, i + 1) if closed or 0 < j < n]
        side = sum((Vector((-w.y, w.x)) for w in ways), Vector((0, 0))).normalized()
        out.append(tuple(p + side * by / max(0.45, side.dot(Vector((-ways[0].y, ways[0].x))))))
    return out


def tape(g, surface, path, wide=0.055, paint="Bolt35Tape", gap=0.0020, closed=False, every=0.07, joint=False):
    """A strip of tape of one width along a path of (u, v) in metres. The `joint` under it may show as a hair line."""
    path = path + path[:1] * closed
    if joint:
        seams(g, surface, [path], 0.0010, "Bolt35Seam", gap + 0.0005)
    left, right = (shift(path[:-1] if closed else path, q * wide / 2, closed) for q in (1, -1))
    if closed:
        left, right = left + left[:1], right + right[:1]
    return band(g, "Tape", surface, left, right, paint, gap, every, 1)


def words(g, text, at, wide, paint="Bolt35Mark", gap=0.0020):
    """A stencil `wide` metres across on a surface of (across, up) in units."""
    unit = wide / 4.4 / (3.2 * len(text) - 1.2)
    pile = k.Pile()
    for i, letter in enumerate(text):
        for stroke in filter(None, STROKES[letter].split(",")):
            path = [((int(x) + 3.2 * i) * unit - wide / 8.8, (int(y) - 2) * unit * 1.05) for x, y in stroke.split()]
            sides = zip(shift(path, 0.24 * unit), shift(path, -0.24 * unit))
            verts = [Vector(at(*q, gap)) for pair in sides for q in pair]
            pile.add(verts, [(2 * n, 2 * n + 1, 2 * n + 3, 2 * n + 2) for n in range(len(path) - 1)])
    obj = pile.done(g, "Stencil", paint, flat=True)
    return k.outward(obj, Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0)))


def sign(g, at, size, paint="Bolt35Mark", ink="Bolt35Dark", up=False, lines=("EJECTION", "SEAT"), over="DANGER"):
    """The triangle that warns of a danger, `size` metres high: pale, with dark words in it and small print along its edges."""
    s, q = size / 4.4, 1 if up else -1
    face = Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))
    k.tile(g, "Warning sign", at, [(-0.58 * s, -0.5 * q * s), (0.58 * s, -0.5 * q * s), (0, 0.5 * q * s)], paint, 0.0018, face, 2, 0.02)
    for i, text in enumerate(lines):
        wide = (0.62 - 0.28 * i) * size if not up else (0.34 + 0.28 * i) * size
        words(g, text, lambda a, b, gap, i=i: at(a, b + (0.30 - 0.22 * i if not up else -0.10 - 0.22 * i) * s, gap), wide, ink, 0.0026)
    words(g, over, lambda a, b, gap: at(a, b + 0.62 * s, gap), 0.55 * size, paint)
    for w in (1, -1):  # along the slanting edges
        c, t = Vector((0.40 * w * s, -0.06 * s)), 1.05 * w * -q
        f.placard(g, lambda a, b, gap, c=c, t=t: at(c.x + a * cos(t) - b * sin(t), c.y + a * sin(t) + b * cos(t), gap), 0.62 * s, 1, paint, 0.070 * s, 0.0020, 5)


def slats(g, surface, d0, d1, v0, v1, n, paint="Bolt35Vent"):
    """A grille of `n` smooth slats, each lifted at its rear edge."""
    deep = (d1 - d0) / n
    for i in range(n):
        a = d0 + deep * i
        band(g, "Slat", lambda d, v, gap, a=a: surface(d, v, gap + 0.0030 * (d - a) / deep), [(a, v0), (a, v1)], [(a + 0.76 * deep, v0), (a + 0.76 * deep, v1)], paint, 0.0020, 0.06, 1)


def saw(a, b, n, high, slope=0.75):
    """A saw's edge from a to b, whose teeth stand `high` to the left."""
    a, b = Vector(a), Vector(b)
    way = b - a
    out = Vector((-way.y, way.x)).normalized() * high
    path = [a]
    for i in range(n):
        path += [a + way * (i + slope) / n + out, a + way * (i + 1) / n]
    return [tuple(p) for p in path]


def mirror(path):
    return [(d, -y) for d, y in path]


def control(g, foil, kind, y0, y1, line, lead=False):
    """Cut a control surface along a hinge line, and note the cut for trim()."""
    piece = foil.flap(g, kind, y0, y1, line(y0), line(y1), lead)
    for slot in foil.obj.material_slots:
        if slot.material.name == "JetCove":
            slot.material = g.materials["Bolt35Cove"]
    way = -1 if lead else 1

    def inside(p):
        d, y, _ = foil.back(p)
        return y0 - 1e-4 < y < y1 + 1e-4 and way * (d - line(y)) > -1e-4 and foil.close(p)
    key = piece["part"]
    g.hinges[key] = (*g.hinges[key][:2], inside, 0.0)
    foil.cuts = [*getattr(foil, "cuts", []), (y0, y1, line, way)]
    return piece


def trim(g, foil, gap=0.007):
    """Cut what is drawn across a gap along the gap's edges, and take away what would hang over it."""
    s = foil.frame.s
    for y0, y1, line, way in foil.cuts:
        def lip(y):  # how far the edge of the cove stands off the hinge
            front, chord = sample(foil.rows, y)[:2]
            u = (line(y) - front) / chord
            r = (foil.at(y, u, 1) - foil.at(y, u, -1)).length / 2 / s
            return way * ((r + gap) ** 2 - r * r) ** 0.5
        spot = lambda y, d: foil.at(y, (d - sample(foil.rows, y)[0]) / sample(foil.rows, y)[1], 1)
        b = spot(y1, line(y1)) - spot(y0, line(y0))
        out = Vector((0, -foil.sign * sin(foil.lean), cos(foil.lean)))
        along = Vector((0, foil.sign * cos(foil.lean), sin(foil.lean)))
        planes = [(spot(y0, line(y0)), b.cross(out)), (spot(y0, line(y0) - lip(y0)), (spot(y1, line(y1) - lip(y1)) - spot(y0, line(y0) - lip(y0))).cross(out))]
        planes += [(spot(y0, line(y0)) + along * q * s, along) for q in (0, -gap)] + [(spot(y0, line(y0)) + along * (y1 - y0 + q) * s, along) for q in (0, gap)]

        def near(p, wide=0.12):
            d, y, _ = foil.back(p)
            return y0 - wide < y < y1 + wide and way * (d - line(y)) > -wide and foil.close(p)

        def hangs(p):
            d, y, _ = foil.back(p)
            off = way * (d - line(y))
            return y0 - gap < y < y1 + gap and off > -abs(lip(y)) and not (y0 < y < y1 and off > 0)
        for obj in g.parts:
            if obj.get("part") or not obj.get("flat") or obj.name.startswith("Glass_") or not any(near(v.co) for v in obj.data.vertices):
                continue
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            own = obj is foil.obj  # its own skin is cut already: only part it at the ends, so that no face reaches round a corner of the gap
            for spot_, way_ in planes[3::2] if own else planes:
                faces = [q for q in bm.faces if any(near(v.co) for v in q.verts)]
                bmesh.ops.bisect_plane(bm, geom=list({*faces, *(e for q in faces for e in q.edges), *(v for q in faces for v in q.verts)}), dist=1e-6, plane_co=spot_, plane_no=way_.normalized())
            bmesh.ops.delete(bm, geom=[q for q in bm.faces if not own and near(q.calc_center_median()) and hangs(q.calc_center_median())], context="FACES")
            bm.to_mesh(obj.data)
            bm.free()
    drop(g, [obj for obj in g.parts if not obj.data.polygons])


def drop(g, unwanted):
    for obj in unwanted:
        g.parts.remove(obj)
        bpy.data.objects.remove(obj, do_unlink=True)


def tone(d, y, z, n):
    """One dark grey, a little lighter where the sun has bleached the back and sooty round the nozzle."""
    share = 0.90 + 0.10 * step(-0.2, 0.7, n.z) + 0.10 * f.patchy((d, y, z), 0.55, 7.7)
    share *= 1 - 0.22 * step(12.3, 13.5, d) * (1 - step(0.70, 0.95, abs(y)))
    return float(min(1.0, share * (0.94 if d < 1.42 else 1.0)))


def airframe(g, at):
    skin = "Bolt35Grey"
    fore = Skin(at, FORE, corners=(SILL, CHINE, KEEL))
    rear = Skin(at, AFT, corners=(6, KEEL))
    whole, sides = lines_of(0, 13), lines_of(SILL, 13)
    cut = lambda ds, ts: [[fore.point(d, t) for t in ts] for d in ds]
    ahead = cut(span(0, FRONT, 0.10, 0.03, 0.06), whole)
    beside = cut(span(FRONT, REAR, 0.10, 1.875, 1.90, 1.93, 1.98, 2.05, 4.36, 4.42, 4.48, 4.54, 4.59), sides)
    behind = cut([REAR, 4.72, LIP], whole)
    joined = lambda t: t <= CHINE
    behind[-1] = [rear.at(LIP, *rear.flat(LIP, t)) if joined(t) else p for t, p in zip(whole, behind[-1])]
    wall = cut(span(LIP, 6.6, 0.12), lines_of(CHINE, KEEL))
    belly = cut(span(LIP, BELLY, 0.12), lines_of(KEEL, 13))
    belly[-1] = [rear_point(rear, LIP, t) for t in lines_of(KEEL, 13)]
    back = [[rear_point(rear, d, t) for t in whole] for d in span(LIP, 13.42, 0.115, 4.83, 4.88, 11.55, 11.58, 11.61, 13.3, 13.345)]
    body = welded(g, "Fuselage", skin, [ahead, beside, behind, wall, belly, back])
    for v in body.data.vertices:  # the gun's fairing swells out of the port shoulder
        d, y, z = at.back(v.co)
        if GUN[0][0] < d < GUN[-1][0] and z > 0.1:
            high, wide = sample(GUN, d)
            v.co += Vector((0, 0.35, 0.94)) * at.s * high * max(0, 1 - ((y - 1.37) / wide) ** 2) ** 1.3
    body.data.update()
    glass(welded(g, "Canopy", "Bolt35Glass", [cut(span(FRONT, REAR, 0.10, 1.875, 1.90, 1.93, 1.98, 2.05, 4.36, 4.42, 4.48, 4.54, 4.59), lines_of(0, SILL))], 0))
    # The intakes: a sharp lip round a dark duct that leads in behind the bump.
    lip = [t / 8 for t in range(8 * CHINE, 8 * KEEL + 1)]
    for s in (1, -1):
        rings = []
        for back_, q, y, z in ((0, 1.0, 0, 0), (0.12, 0.965, 0, 0), (0.5, 0.95, -0.02, 0), (1.2, 0.88, -0.10, 0.02), (2.0, 0.76, -0.26, 0.05), (2.8, 0.66, -0.42, 0.08)):
            lean = 1 - step(0, 2.2, back_)
            ring = [(LIP + sample(RAKE, t)[0] * lean + 0.35 * (1 - lean), *rear.flat(LIP, t)) for t in lip]
            ring += [(lerp(ring[-1][0], ring[0][0], t), 0.45, lerp(-0.45, 0.38, t)) for t in (0.15, 0.5, 0.85)]
            rings.append([at(d + back_, s * (0.95 + (p - 0.95) * q + y), -0.03 + (h + 0.03) * q + z) for d, p, h in ring])
        f.duct(g, "Intake duct", rings, "Bolt35Duct")
    parts = [body]
    ridge = k.Hull(g, "Spine ridge", [((at.middle - d) * at.s, w * at.s, (top - 1.0) * at.s, 0.1 * at.s, (1.0 - at.low) * at.s, 0.62, 1) for d, w, top in ((6.62, 0.03, 1.10), (6.50, 0.075, 1.175), (6.20, 0.125, 1.215), (5.60, 0.205, 1.238), (5.10, 0.275, 1.272), (4.82, 0.300, 1.300), (4.76, 0.300, 1.300))], skin, 3, 40)
    hook = k.Hull(g, "Hook fairing", [((at.middle - d) * at.s, w * at.s, 0.2 * at.s, h * at.s, (z - at.low) * at.s, 1, 0.8) for d, w, h, z in ((13.00, 0.02, 0.01, -0.62), (12.5, 0.14, 0.09, -0.70), (12.0, 0.20, 0.16, -0.76), (11.5, 0.225, 0.250, -0.78), (11.15, 0.225, 0.262, -0.78), (10.85, 0.20, 0.215, -0.78), (10.66, 0.14, 0.13, -0.78), (10.58, 0.05, 0.05, -0.78))], skin, 3, 32)
    parts += [ridge.obj, hook.obj]
    for part in (ridge.obj, hook.obj):
        k.crisp(part, 60)
    wings, planes, fins = [], [], []
    for s in (1, -1):
        wing = Foil(g, at, "Wing", [(1.30, 7.98, 4.62, 0.225, 0.056), (2.15, 7.87, 4.53, 0.230, 0.056), (5.22, 9.915, 1.700, 0.262, 0.056), (5.30, 9.975, 1.610, 0.269, 0.040), (5.335, 10.03, 1.530, 0.269, 0.022)], skin, sign=s, every=0.16)
        parts += [control(g, wing, "flaperon", 1.83, 4.76, FLAP), control(g, wing, "slat", 2.40, 5.26, SLAT, True), wing.obj]
        plane = Foil(g, at, "Tailplane", [(0.90, 14.17, 0.700, -0.04, 0.22), (0.995, 14.16, 1.505, -0.04, 0.105), (1.66, 14.03, 1.468, -0.018, 0.076), (1.712, 12.876, 2.608, -0.016, 0.052), (2.10, 13.127, 2.261, 0, 0.050), (3.58, 14.09, 0.930, 0, 0.044), (3.635, 14.13, 0.875, 0, 0.036), (3.66, 14.18, 0.800, 0, 0.020)], skin, (0, 0.082), math.radians(5), s, 0.16)
        plane.turning(g, "tail", 13.98, 1.75)
        fin = Foil(g, at, "Fin", [(0.0, 11.46, 2.30, 0, 0.085), (0.60, 11.96, 2.085, 0, 0.062), (2.40, 13.46, 1.440, 0, 0.044), (2.45, 13.50, 1.415, 0, 0.034), (2.475, 13.54, 1.365, 0, 0.020)], skin, (1.44, 0.30), FIN_LEAN, s, 0.13)
        parts += [plane.obj, control(g, fin, "rudder", 0.235, 2.475, RUDDER), fin.obj]
        foot = Foil(g, at, "Fin foot", [(-0.08, 11.52, 2.56, 0, 0.125), (0.08, 11.62, 2.44, 0, 0.112), (0.16, 11.74, 2.30, 0, 0.098), (0.205, 11.86, 2.13, 0, 0.082), (0.222, 11.98, 1.95, 0, 0.064)], skin, (1.44, 0.30), FIN_LEAN, s, 0.13)
        wings.append(wing), planes.append(plane), fins.append(fin)
        lean = lambda d, y: d - 0.27 * (y - 0.84) * step(13.6, 14.5, d)
        tail = f"tail_{'L' if s > 0 else 'R'}"
        pivot, axis = g.hinges[tail][:2]
        g.hinges[tail] = (pivot, axis, lambda p, plane=plane, lean=lean: plane.close(p) and (plane.back(p)[1] > 1.70 or plane.back(p)[0] > lean(JOINT, plane.back(p)[1])), 0.0)
        ends = [(0.813, 0.281), (1.20, 0.288), (1.681, 0.190), (1.635, 0.095), (1.565, 0.018), (1.430, -0.063), (1.20, -0.098), (0.816, -0.132), (0.78, 0.068)]
        for name, sections in (("Tail boom", [
            (13.30, [(0.72, 0.370), (1.20, 0.345), (1.695, 0.170), (1.650, 0.030), (1.580, -0.090), (1.450, -0.190), (1.20, -0.222), (0.70, -0.235), (0.65, 0.05)]),
            (13.90, [(0.79, 0.305), (1.20, 0.310), (1.690, 0.170), (1.640, 0.060), (1.570, -0.030), (1.430, -0.120), (1.20, -0.150), (0.79, -0.180), (0.75, 0.05)]),
            (JOINT - 0.012, ends)]), ("Tail root", [
            (JOINT + 0.012, ends),
            (14.40, [(0.84, 0.250), (1.20, 0.260), (1.670, 0.215), (1.630, 0.140), (1.560, 0.080), (1.430, 0.010), (1.20, -0.030), (0.85, -0.070), (0.82, 0.09)]),
            (14.68, [(0.88, 0.225), (1.20, 0.240), (1.640, 0.250), (1.610, 0.210), (1.550, 0.170), (1.420, 0.120), (1.20, 0.070), (0.88, 0.035), (0.86, 0.13)])])):
            boom = Skin(lambda d, y, z: at(lean(d, y), y, z), sections, corners=(0, 2, 7), closed=True)
            with k.placed(g, Matrix.Diagonal((1, s, 1, 1))):
                parts.append(k.recalc(boom.shell(g, name, skin, every=0.12, ends=("front", "back"))))
        parts[-1]["part"] = tail
        parts.append(foot.obj)
        wing.obj["flat"] = True  # its contact shadow would leave a ragged edge where it runs into the body
    # The tail's edge overlaps the nozzle in a row of teeth.
    s, pile = at.s, k.Pile()
    for i in range(30):
        ring = lambda d, r, a: at(d, r * cos(a * tau / 30), 0.14 + r * sin(a * tau / 30))
        pile.add([ring(13.40, 0.664, i), ring(13.40, 0.667, i + 0.5), ring(13.40, 0.664, i + 1), ring(13.56, 0.648, i + 0.5)], [(3, 1, 0), (3, 2, 1)])
    pile.done(g, "Shroud teeth", skin)
    k.outward(k.turned(g, "Nozzle seat", [(0, 0.664 * s), (0.001, 0.56 * s)], "Bolt35Seal", 60, at(13.415, 0, 0.14), False), Vector((-1, 0, 0)))
    f.nozzle(g, at, 0, 0.14, [(13.38, 0.640), (13.58, 0.605), (13.78, 0.520), (13.97, 0.405)], [(13.965, 0.390), (13.75, 0.400), (13.50, 0.390), (13.20, 0.420), (12.80, 0.470)], 15, "Bolt35Petal", "Bolt35Seal", teeth=0.13)
    rows = [(13.40, 0.646), (13.58, 0.611), (13.66, 0.577)]
    X = lambda d, r, a: at(d, r * cos(a), 0.14 + r * sin(a))
    with f.moving(g, "nozzle_C"):
        pile = k.Pile()
        for i in range(15):
            a, half = i * tau / 15, 0.93 * pi / 15
            across = (-1, -0.5, 0, 0.5, 1)
            verts = [X(d + 0.10 * (1 - abs(t)) * (j == 2) , r - 0.042 * (1 - abs(t)) * (j == 2) + 0.004, a + half * t) for j, (d, r) in enumerate(rows) for t in across]
            pile.add(verts, [(j * 5 + q, j * 5 + q + 1, (j + 1) * 5 + q + 1, (j + 1) * 5 + q) for j in range(2) for q in range(4)])
        leaves = pile.done(g, "Front flaps", "Bolt35Seal")
        for face in leaves.data.polygons:
            c = face.center - at(13.5, 0, 0.14)
            if face.normal.dot(Vector((0, c.y, c.z))) < 0:
                face.flip()
        skin = lambda d, a, gap: X(d, sample(rows, d)[0] + 0.004 + gap / at.s, a)
        fasteners(g, skin, [(d, (i + q) * tau / 15) for i in range(15) for d in (13.45, 13.53) for q in (-0.36, -0.2, 0.2, 0.36)], 0.0011, "Bolt35Bolt", 0.0008)
        fasteners(g, skin, [(13.425, i * tau / 90) for i in range(90)], 0.0014, "Bolt35Ash", 0.0010)
    return fore, rear, wings, planes, fins, parts


def screen(g):
    """The one wide touch screen, 0.51 by 0.20 m, in four portals under a strip of small ones, and the standby display below it."""
    ink = lambda y, z, w, h, paint, turn=0.0, x=-0.0415: g.box("Symbol", (x, y, z), (0.0008, w, h), paint, 0, Matrix.Rotation(turn, 4, "X"))
    g.box("Instrument panel", (0, 0, -0.24), (0.05, 0.62, 0.48), "JetPanel", 0.01)
    g.box("Display bezel", (-0.028, 0, -0.165), (0.018, 0.565, 0.262), "JetConsole", 0.006)
    g.box("Display", (-0.039, 0, -0.165), (0.004, 0.530, 0.226), "JetVisor", 0.001)
    ink(0, -0.072, 0.515, 0.0012, "Bolt35Blue")
    for i in range(12):  # the strip along the top: fuel, engine, stores, radios, time
        ink(0.236 - 0.043 * i, -0.0615, 0.030, 0.0090, "JetPanel")
        ink(0.236 - 0.043 * i, -0.0600, 0.020, 0.0018, ("JetSymbol", "JetSymbol", "Bolt35Blue", "JetWhite")[i % 4])
        ink(0.240 - 0.043 * i, -0.0645, 0.012, 0.0018, "JetSymbol")
    for y in (0.129, 0, -0.129):
        ink(y, -0.172, 0.0012, 0.198, "JetKey")
    for y in (0.193, 0.064, -0.064, -0.193):  # three small portals at the foot of each large one
        for q in (-0.042, 0, 0.042):
            ink(y + q, -0.2585, 0.037, 0.022, "JetPanel")
            ink(y + q, -0.2550, 0.024, 0.0018, "JetSymbol")
            ink(y + q + 0.004, -0.2610, 0.016, 0.0018, "Bolt35Blue")
    for r in (0.030, 0.060, 0.088):  # the situation map: range rings, a route and other traffic
        for i in range(11):
            a = pi * (i + 0.5) / 11
            ink(0.193 + 0.62 * r * cos(a), -0.236 + 1.55 * r * sin(a), 0.010, 0.0014, "Bolt35Blue", a + pi / 2)
    ink(0.193, -0.234, 0.007, 0.010, "JetWhite")
    for y, z, w, turn in ((0.185, -0.205, 0.060, 1.8), (0.192, -0.150, 0.060, 1.2), (0.215, -0.110, 0.045, 0.6)):
        ink(y, z, w, 0.0016, "JetSymbol", turn)
    for y, z, paint in ((0.150, -0.120, "JetSymbol"), (0.230, -0.165, "JetSymbol"), (0.162, -0.180, "JetAmber"), (0.215, -0.092, "JetSymbol")):
        ink(y, z, 0.006, 0.006, paint, pi / 4)
    for i in range(6):  # the engine and fuel page
        ink(0.110 - 0.018 * i, -0.195 + 0.004 * (i * 2 % 5), 0.007, 0.070 + 0.008 * (i * 2 % 5), "JetAmber" if i == 4 else "JetSymbol")
    for i in range(5):
        ink(0.064, -0.092 - 0.011 * i, 0.090 - 0.014 * (i * 3 % 4), 0.0022, "JetWhite" if i % 2 else "JetSymbol")
    g.box("Sensor picture", (-0.0412, -0.064, -0.155), (0.0006, 0.112, 0.130), "JetKey")  # the picture from the sensor under the nose
    for y, z, w, h in ((-0.064, -0.155, 0.040, 0.0014), (-0.064, -0.155, 0.0014, 0.046), (-0.090, -0.180, 0.050, 0.014), (-0.040, -0.195, 0.034, 0.010)):
        ink(y, z, w, h, "JetPanel" if h > 0.009 and w > 0.03 else "JetWhite", 0, -0.0418)
    ink(-0.193, -0.125, 0.112, 0.070, "Bolt35Blue")  # the horizon
    ink(-0.193, -0.195, 0.112, 0.070, "JetPatch")
    for i in range(5):
        ink(-0.193, -0.128 - 0.016 * i, 0.044 - 0.018 * (i % 2), 0.0014, "JetWhite", 0, -0.0422)
    ink(-0.193, -0.160, 0.026, 0.0030, "JetAmber", 0, -0.0424)
    # The post between the knees with the standby display, and switches beside it.
    g.box("Centre console", (-0.045, 0, -0.45), (0.13, 0.17, 0.32), "JetTub", 0.012)
    g.box("Display bezel", (-0.112, 0, -0.360), (0.012, 0.118, 0.112), "JetConsole", 0.003)
    ink(0, -0.340, 0.086, 0.040, "Bolt35Blue", 0, -0.1185)
    ink(0, -0.380, 0.086, 0.040, "JetPatch", 0, -0.1185)
    ink(0, -0.360, 0.034, 0.0025, "JetAmber", 0, -0.1192)
    for i in range(4):
        g.box("Display key", (-0.119, 0.033 - 0.022 * i, -0.411), (0.005, 0.013, 0.007), "JetKey")
    for f_ in (1, -1):
        for i in range(3):
            for k_ in range(2):
                g.tube("Switch", (-0.026, f_ * (0.13 + 0.05 * i), -0.335 - 0.055 * k_), (-0.046, f_ * (0.13 + 0.05 * i), -0.330 - 0.055 * k_), 0.0045, "JetPetal", n=6)
                g.box("Panel text", (-0.0262, f_ * (0.13 + 0.05 * i), -0.314 - 0.055 * k_), (0.001, 0.028, 0.004), "JetWhite")
    g.tube("Gear handle", (-0.03, 0.262, -0.36), (-0.085, 0.262, -0.345), 0.006, "JetKey", n=8)
    g.tube("Gear knob", (-0.085, 0.247, -0.345), (-0.085, 0.277, -0.345), 0.017, "JetWhite", n=14)
    # The deep hood over it, folded from flat plates, with the unit that lines up the helmet's sight.
    rings = [[(x, -w, low), (x, -0.70 * w, top), (x, 0.70 * w, top), (x, w, low)] for x, w, top, low in ((-0.115, 0.315, 0.012, -0.050), (0.06, 0.315, 0.040, -0.040), (0.22, 0.285, 0.020, -0.050), (0.40, 0.190, -0.030, -0.075), (0.52, 0.090, -0.065, -0.100))]
    k.crisp(k.recalc(g.loft("Panel hood", rings, "Bolt35Hood")), 10)
    g.box("Sight unit", (0.02, 0, 0.050), (0.09, 0.050, 0.034), "JetPanel", 0.006)
    g.tube("Sight lens", (-0.026, 0, 0.052), (-0.031, 0, 0.052), 0.012, "JetVisor", n=16)
    g.torus("Sight ring", (0.16, 0.0, 0.040), (0.1, 0, 1), 0.030, 0.0035, "JetKey", 20, 6)


def helmet(g, at, d, z, lean):
    """The display helmet in place of the usual one: a big dark shell with a smooth visor and the cameras' bump over the brow."""
    drop(g, [obj for obj in g.parts if obj.get("part") == "head_C" and obj.name.split(".")[0] in ("Helmet", "Visor", "Visor cover", "Visor knob", "Helmet tape", "Ear cup", "Bayonet")])
    shell = "Bolt35Helmet"
    with f.moving(g, "head_C"), k.placed(g, at.local(d, 0, z) @ Matrix.Translation((0.12 - 0.80 * sin(lean * 0.8), 0, 0.80 * cos(lean * 0.8) + 0.02))):
        g.ball("Helmet", (-0.016, 0, 0.014), (0.160, 0.139, 0.152), shell, 36, 20)
        g.ball("Visor", (0.030, 0, 0.006), (0.146, 0.1335, 0.104), "JetVisor", 36, 18)
        g.ball("Visor cover", (0.008, 0, 0.060), (0.150, 0.136, 0.100), shell, 36, 18)
        g.ball("Brow camera", (0.112, 0, 0.098), (0.045, 0.036, 0.026), shell, 18, 10)
        g.tube("Brow lens", (0.146, 0, 0.098), (0.158, 0, 0.097), 0.011, "JetVisor", 0.010, 14)
        g.torus("Helmet edge", (-0.010, 0, -0.066), (0.35, 0, 1), 0.128, 0.0080, "JetPanel", 32, 6)
        g.line("Helmet cable", k.curve([(-0.150, 0.03, 0.03), (-0.185, 0.06, -0.10), (-0.150, 0.10, -0.24), (-0.10, 0.16, -0.36)], 5), 0.009, "JetPanel", 6)
        for f_ in (1, -1):
            g.ball("Ear cup", (-0.022, f_ * 0.124, -0.018), (0.062, 0.026, 0.066), shell, 18, 10)
            g.ball("Visor pivot", (0.022, f_ * 0.136, 0.030), (0.026, 0.010, 0.026), "JetPanel", 14, 6)
            g.line("Shell seam", [(-0.016 + 0.1615 * cos(a), f_ * 0.052, 0.014 + 0.1420 * sin(a)) for a in (1.1 + 0.2 * i for i in range(9))], 0.0022, "JetPanel", 5)


def stuck(g, on, d, t, size, paint, name="Pad", sink=0.0):
    """A small box, `size` metres along, across and thick, that lies against a skin at (d, line)."""
    p, n = k.normal(on, d, t)
    ahead = Vector((1, 0, 0))
    ahead = (ahead - n * ahead.dot(n)).normalized()
    turn = Matrix((ahead, n.cross(ahead), n)).transposed().to_4x4()
    return g.box(name, p + n * sink, [q / 4.4 for q in size], paint, 0.0008, turn)


def cockpit(g, at, fore):
    f.tub(g, fore, SILL, 1.90, 4.62, [(1.90, 0.52), (2.35, 0.45), (2.55, 0.00), (3.75, 0.00), (3.95, 0.62), (4.62, 1.00)])
    with k.placed(g, at.local(2.56, 0, 0.715)):
        screen(g)
    f.consoles(g, at, 2.66, 3.68, 0.40, 0.225, 0.415, side_stick=True, seed=35)
    f.seat(g, at, 3.32, 0.27, 0.36)
    helmet(g, at, 3.32, 0.27, 0.36)
    with k.placed(g, at.local(3.32, 0, 0.27) @ Matrix.Rotation(-0.36, 4, "Y")):  # the seat's broad head box, its catches and red pins
        for f_ in (1, -1):
            g.box("Head box", (-0.075, f_ * 0.190, 0.90), (0.21, 0.030, 0.30), "JetPanel", 0.008)
            g.box("Head box arm", (0.00, f_ * 0.150, 1.00), (0.05, 0.07, 0.05), "JetPanel", 0.008)
            g.box("Seat pin", (0.012, f_ * 0.207, 0.84), (0.020, 0.006, 0.034), "JetPatch", 0.002)
            g.box("Leg guard", (0.30, f_ * 0.215, 0.10), (0.16, 0.030, 0.16), "JetPanel", 0.010)
        g.box("Parachute box", (-0.13, 0, 0.99), (0.13, 0.36, 0.20), "JetPanel", 0.02)
        g.box("Seat print", (-0.063, 0, 1.035), (0.002, 0.16, 0.030), "JetWhite")
    # Behind the seat: the deck, the canopy's actuator, boxes and cables.
    g.box("Avionics deck", at(4.02, 0, 0.80), (0.42 * at.s, 0.56 * at.s, 0.16 * at.s), "JetTub", 0.008)
    g.box("Actuator", at(3.98, 0.10, 0.94), (0.30 * at.s, 0.10 * at.s, 0.16 * at.s), "JetPanel", 0.006)
    g.tube("Canopy strut", at(3.86, -0.05, 0.90), at(4.42, -0.05, 1.14), 0.028 * at.s, "JetPetal", n=14)
    g.tube("Canopy strut", at(4.10, -0.05, 1.003), at(4.46, -0.05, 1.157), 0.040 * at.s, "JetPanel", n=14)
    for d, y, z, size, paint in ((4.05, 0.24, 0.92, (0.20, 0.13, 0.12), "Bolt35Tag"), (4.06, -0.24, 0.92, (0.22, 0.14, 0.12), "JetKey"), (4.26, 0.12, 0.99, (0.12, 0.16, 0.12), "JetKey"), (4.24, -0.18, 1.00, (0.10, 0.12, 0.10), "Bolt35Tag")):
        g.box("Deck box", at(d, y, z), [q * at.s for q in size], paint, 0.004)
    for y in (0.17, 0.05, -0.11, -0.27):
        g.line("Deck cable", k.curve([at(3.84, y, 0.885), at(3.98, y * 0.9, 0.915), at(4.18, y * 0.7, 0.93), at(4.36, y * 0.5, 1.02)], 4), 0.009 * at.s, "JetPanel", 6)
    on, frame = fore.point, "Bolt35Frame"
    # The bow behind the windscreen stands well in from the glass.
    arch = lambda t: lerp(2.80, 3.02, (abs(t) / SILL) ** 1.7)
    rings = []
    for i in range(41):
        t = lerp(-SILL + 0.02, SILL - 0.02, i / 40)
        d = arch(t)
        p, n = fore.point(d, t), fore.out(d, t)
        wide = Vector((0.030 * at.s, 0, 0))
        rings.append([p - n * 0.0010 + wide, p - n * 0.0010 - wide, p - n * 0.0170 - wide * 0.7, p - n * 0.0170 + wide * 0.7])
    k.crisp(k.recalc(g.loft("Canopy bow", rings, frame)), 30)
    seams(g, on, [[(arch(t) - 0.032, t) for t in (lerp(-SILL, SILL, i / 40) for i in range(41))]], 0.0020, "Bolt35Cord", -0.0009, 0.03, "Canopy cord")
    # The cord that breaks the glass zigzags along its middle and round behind the seat, down to a charge on each side.
    n = 44
    cord = [(lerp(2.84, 4.14, i / n), 0.075 * (-1) ** i * (0 < i < n)) for i in range(n + 1)]
    hoop = lambda t: 4.14 + 0.05 * (t / 2.4) ** 2
    seams(g, on, [cord, [(hoop(t) + 0.012 * (-1) ** i, t) for i, t in enumerate(lerp(-2.35, 2.35, i / 60) for i in range(61))]], 0.0019, "Bolt35Cord", -0.0010, 0.03, "Canopy cord")
    for s in (1, -1):
        seams(g, on, [[(d, s * (SILL - 0.10 - 0.05 * (i % 2))) for i, d in enumerate(lerp(3.06, 4.16, i / 44) for i in range(45))]], 0.0017, "Bolt35Cord", -0.0010, 0.03, "Canopy cord")
        stuck(g, on, 4.17, s * 2.36, (0.055, 0.15, 0.030), "Bolt35Tag", "Cord charge", -0.0050)
        stuck(g, on, 2.115, s * 2.42, (0.10, 0.060, 0.030), "Bolt35Tag", "Drying pad", -0.0050)
        for d in (2.40, 2.86, 3.30, 3.72, 4.12):  # the hooks that hold the canopy shut
            stuck(g, on, d, s * (SILL - 0.04), (0.070, 0.022, 0.030), "JetKey", "Canopy hook", -0.0070)
    # The pale frame the canopy sits in, with its warning.
    ds = span(1.875, 4.60, 0.09, 1.89, 1.91, 1.94, 1.98, 2.05, 4.55)
    deep = lambda d: max(0.05, (fore.flat(d, SILL + 1e-4) - fore.flat(d, SILL + 1)).length)
    wide = lambda d: SILL + min(0.7, 0.12 / deep(d))
    for s in (1, -1):
        band(g, "Canopy frame", on, [(d, s * (SILL + 0.002)) for d in ds], [(d, s * wide(d)) for d in ds], "Bolt35Tape", 0.0009, 9, 2)
        seams(g, on, [[(d, s * wide(d)) for d in ds]], 0.0020, "Bolt35Seam", 0.0014)
        seams(g, on, [[(d, s * (SILL + 0.01)) for d in ds]], 0.0032, frame, 0.0014, 0.03, "Canopy seal")
        for text, d, down, long in (("WARNING - DO NOT CUT CANOPY", 2.60, 0.052, 0.52), ("WITHIN 3 INCHES OF CANOPY FRAME", 2.57, 0.088, 0.58)):
            words(g, text, lambda a, b, gap, d=d, down=down, s=s: on(d + s * a / at.s, s * (SILL + (down - b / at.s) / deep(d + s * a / at.s)), gap), long, gap=0.0016)


def eots(g, at):
    """The targeting sensor under the nose: a turret behind seven flat panes in a thin pale frame."""
    top = [(1.20, 0, -0.44), (1.40, 0.30, -0.42), (1.86, 0.32, -0.44), (2.08, 0, -0.53), (1.86, -0.32, -0.44), (1.40, -0.30, -0.42)]
    low = [(1.33, 0, -0.560), (1.46, 0.165, -0.585), (1.72, 0.175, -0.622), (1.80, 0, -0.632), (1.72, -0.175, -0.622), (1.46, -0.165, -0.585)]
    top, low = [at(*p) for p in top], [at(*p) for p in low]
    n = len(top)
    middle = sum(top + low, Vector()) / (2 * n)
    faces = [[top[i], top[(i + 1) % n], low[(i + 1) % n], low[i]] for i in range(n)] + [low[:4], [low[3], *low[4:], low[0]]]
    for i, face in enumerate(faces):
        way = (face[1] - face[0]).cross(face[2] - face[0]).normalized()
        way = way if way.dot(sum(face, Vector()) / 4 - middle) > 0 else -way
        if i in (2, 3):  # the two at the rear are skin
            k.outward(g.mesh("Sensor skin", face, [(0, 1, 2, 3)], "Bolt35Tape"), way)
        else:
            glass(k.outward(g.mesh("Sensor window", face, [(0, 1, 2, 3)], "Bolt35Eots"), way))
    for a, b in [(low[i], low[(i + 1) % n]) for i in range(n)] + [(top[i], low[i]) for i in range(n)] + [(low[0], low[3])] + [(top[i], top[(i + 1) % n]) for i in range(n)]:
        g.tube("Sensor frame", a, b, 0.0026, "Bolt35Tape", n=5)
    floor = [middle + (p - middle) * 0.94 + Vector((0, 0, 0.0025)) for p in top]
    k.outward(g.mesh("Sensor floor", floor, [tuple(range(n))], "JetBlack"), Vector((0, 0, -1)))
    c = at(1.60, 0, -0.505)
    g.ball("Sensor turret", c, (0.0205, 0.0205, 0.0205), "JetConsole", 20, 12)
    for way, r in ((Vector((0.80, 0.0, -0.60)), 0.0105), (Vector((0.62, 0.62, -0.48)), 0.0052)):
        g.tube("Sensor lens", c + way * 0.0170, c + way * 0.0212, r, "JetPetal", n=18)
        g.tube("Sensor lens", c + way * 0.0180, c + way * 0.0216, r * 0.84, "JetVisor", n=18)


def back_marks(g, hull):
    """The tape over the panel joints on the back, the refuelling slipway and the vents, as the photographs show them."""
    dark, seam, white, top = "Bolt35Dark", "Bolt35Seam", "Bolt35Fuel", hull.top
    spread = lambda surface, a, b: band(g, "Panels", surface, a, b, dark, 0.0013, 0.12, 10)
    for turn, way in ((lambda p: p, 1), (mirror, -1)):
        # Behind the wing's front edge a ladder of panels from the spine to the wing root, and a shorter pair of combs ahead of it.
        spread(top, turn([(9.24, 0.50), (9.16, 0.88), (9.32, 1.34)]), turn([(11.62, 0.50), (11.80, 0.74), (11.72, 1.16)]))
        spread(top, turn([(9.46, 0.02), (9.40, 0.50)]), turn([(11.56, 0.02), (11.62, 0.50)]))
        spread(top, turn([(6.72, 0.52), (6.42, 1.10)]), turn([(8.62, 0.52), (8.40, 1.10)]))
        tape(g, top, turn([(7.05, 0.50), (11.70, 0.50)]), 0.085, joint=True)
        tape(g, top, turn([(9.26, 1.34), (11.74, 1.16)]), 0.075, joint=True)
        # Heads of the screws under the tape show as faint dots on both sides of each joint.
        dots = [(d, 0.50 + q) for d in (lerp(7.1, 11.65, i / 90) for i in range(91)) for q in (-0.026, 0.026)] + [(d, 1.34 - (d - 9.26) * 0.0726 + q) for d in (lerp(9.32, 11.68, i / 46) for i in range(47)) for q in (-0.022, 0.022)]
        for d in (9.86, 10.48, 11.12):
            dots += [(lerp(d - 0.06, d - 0.10, t) + q, lerp(0.55, 0.82, t)) for t in (0, 0.25, 0.5, 0.75, 1) for q in (-0.016, 0.016)] + [(lerp(d - 0.10, d + 0.02, t) + q, lerp(0.82, 1.24, t)) for t in (0.15, 0.32, 0.49, 0.66, 0.83, 1) for q in (-0.016, 0.016)]
            dots += [(lerp(d + 0.08, d, t) + q, lerp(0.06, 0.46, t)) for t in (0, 0.2, 0.4, 0.6, 0.8, 1) for q in (-0.015, 0.015)]
        fasteners(g, top, turn(dots), 0.0010, dark, 0.0026)
        # Fine joints of the skin between the taped ones.
        fine = [[(8.62, 0.56), (9.18, 0.56)], [(8.44, 1.12), (8.90, 1.18), (9.28, 1.36)], [(5.30, 0.66), (6.10, 0.94), (6.42, 1.08)], [(11.80, 0.10), (12.62, 0.10)], [(11.80, 0.78), (12.70, 0.70), (13.30, 0.66)], [(12.30, 0.02), (12.24, 0.24), (12.38, 0.46), (12.32, 0.66)],
                [(12.84, 0.02), (12.78, 0.22), (12.92, 0.42), (12.86, 0.62)], [(11.90, 0.84), (12.10, 1.02), (12.60, 1.04), (12.80, 0.90), (12.66, 0.76)]]
        seams(g, top, [turn(path) for path in fine], 0.0015, seam)
        for d, y, text, wide in ((8.98, 0.94, "NO STEP", 0.20), (12.05, 1.18, "NO STEP", 0.20), (12.98, 1.02, "NO STEP", 0.20)):
            words(g, text, hull.mark(d, way * y, "top"), wide)
        for d, y in ((6.10, 0.72), (8.72, 0.86), (12.46, 0.30), (9.06, 1.16)):
            f.placard(g, hull.mark(d, way * y, "top"), 0.030, 2, "Bolt35Mark", 0.0020, 0.0018, int(d * 10))
        for path in (saw((9.34, 1.34), (9.14, 0.92), 3, 0.09) + saw((9.28, 0.86), (9.20, 0.50), 2, 0.08), saw((11.62, 0.52), (11.84, 0.80), 3, 0.07) + saw((11.86, 0.86), (11.72, 1.16), 3, 0.07),
                     saw((9.40, 0.48), (9.52, 0.00), 3, 0.08), saw((11.50, 0.00), (11.64, 0.48), 4, 0.07)):
            tape(g, top, turn(path), 0.055)
        for d in (9.86, 10.48, 11.12):
            tape(g, top, turn([(d - 0.06, 0.52), (d - 0.10, 0.82), (d + 0.02, 1.26)]), 0.055, joint=True)
            tape(g, top, turn([(d + 0.08, 0.04), (d, 0.48)]), 0.050, joint=True)
        for path in (saw((6.42, 1.10), (6.66, 0.52), 4, 0.09), saw((7.20, 1.10), (7.34, 0.52), 4, 0.08), saw((7.92, 1.10), (8.08, 0.52), 4, 0.08), saw((8.62, 0.52), (8.44, 1.10), 4, 0.08), [(6.42, 1.10), (8.44, 1.10)]):
            tape(g, top, turn(path), 0.055)
        tape(g, top, turn([(5.05, 0.02), (5.30, 0.30), *saw((5.34, 0.36), (4.92, 0.62), 3, -0.07)]), 0.055)
        # The slipway: white guide marks beside the ladder of lines that leads to the doors, and more behind them.
        band(g, "Guide mark", top, turn([(6.70, 0.32), (7.42, 0.19)]), turn([(6.66, 0.44), (7.40, 0.27)]), white, 0.0026, 0.06)
        band(g, "Guide mark", top, turn([(8.40, 0.02), (8.72, 0.02)]), turn([(8.40, 0.20), (8.44, 0.20)]), white, 0.0026, 0.06)
        seams(g, top, [turn([(7.44, 0.0), (7.50, 0.24), (8.20, 0.24), (8.34, 0.0)])], 0.0030, seam, 0.0028)
        seams(g, top, [turn([(7.40, 0.0), (7.46, 0.275), (8.22, 0.275), (8.38, 0.0)])], 0.0016, "Bolt35Tape", 0.0026)
        for d in (7.62, 7.86, 8.10):  # the doors' hinges
            g.box("Door hinge", top(d, way * 0.262, 0.0004), (0.016, 0.0055, 0.0022), "Bolt35Ash")
        fasteners(g, top, turn([(7.50 + 0.09 * i, 0.215) for i in range(8)] + [(7.50 + 0.09 * i, 0.022) for i in range(9)]), 0.0010, "Bolt35Bolt", 0.0024)
        f.lamp(g, top(7.36, way * 0.115), 0.0036, "JetHud", 1.5)
    seams(g, top, [[(7.44, 0), (8.34, 0)]], 0.0026, seam, 0.0028)
    band(g, "Slipway", top, [(6.72, -0.19), (7.40, -0.13)], [(6.72, 0.19), (7.40, 0.13)], white, 0.0026, 0.06, 6)
    for d, w in ((6.84, 0.100), (7.02, 0.090), (7.20, 0.080)):
        tape(g, top, [(d, -w), (d, w)], 0.040, seam, 0.0036, every=0.03)
    band(g, "Beacon mark", top, [(6.34, -0.06), (6.50, -0.05)], [(6.34, 0.06), (6.50, 0.05)], white, 0.0026, 0.06)
    band(g, "Hexagon", top, [(9.86, -0.10), (10.02, -0.22), (10.34, -0.22), (10.46, -0.10)], [(9.86, 0.06), (10.02, 0.14), (10.34, 0.14), (10.46, 0.06)], white, 0.0030, 0.06, 5)
    band(g, "Hexagon", top, [(10.56, -0.06), (10.64, -0.13), (10.84, -0.13), (10.92, -0.06)], [(10.56, 0.02), (10.64, 0.08), (10.84, 0.08), (10.92, 0.02)], white, 0.0030, 0.06, 5)
    # Port: tape round the gun's fairing, its muzzle door and its vent. Starboard: the cooling air's outlets.
    tape(g, top, [(4.92, 1.36), (5.16, 1.16), (5.75, 1.08), (8.05, 1.06), (8.36, 1.28), (8.22, 1.52), (7.60, 1.58), (5.30, 1.54)], 0.055, closed=True)
    tape(g, top, [(5.72, 1.12), (5.84, 1.36), (5.72, 1.58)], 0.055)
    band(g, "Gun vent", top, [(7.30, 1.20), (7.72, 1.20)], [(7.30, 1.50), (7.72, 1.50)], "JetBlack", 0.0014, 0.06, 6)
    slats(g, top, 7.31, 7.71, 1.215, 1.485, 11)
    seams(g, top, [[(7.30, 1.20), (7.72, 1.20), (7.72, 1.50), (7.30, 1.50), (7.30, 1.20)], [(5.90, 1.22), (7.10, 1.18), (7.10, 1.52), (5.90, 1.48)]], 0.0024, seam, 0.0028)
    # The gun fires through a door in the nose of its fairing, shut and flush; its own bay opens behind.
    seams(g, top, [[(5.22, 1.33), (5.36, 1.27), (5.66, 1.28), (5.66, 1.43), (5.36, 1.44), (5.22, 1.38), (5.22, 1.33)], [(5.36, 1.27), (5.40, 1.355), (5.36, 1.44)], [(6.50, 1.20), (6.50, 1.50)]], 0.0020, seam, 0.0030)
    fasteners(g, top, [(d, y) for d in (lerp(5.98, 7.04, i / 12) for i in range(13)) for y in (1.245, 1.465)] + [(d, y) for d in (6.46, 6.54) for y in (1.30, 1.36, 1.42)], 0.0010, dark, 0.0020)
    fasteners(g, top, [(7.27, y) for y in (1.22, 1.29, 1.36, 1.43, 1.49)] + [(7.75, y) for y in (1.22, 1.29, 1.36, 1.43, 1.49)], 0.0011, "Bolt35Bolt", 0.0026)
    words(g, "NO STEP", hull.mark(7.86, 1.35, "top"), 0.17)
    tape(g, top, mirror([(5.30, 1.20), (7.35, 1.16), (7.60, 1.36), (7.35, 1.62), (5.30, 1.58)]), 0.055, closed=True)
    band(g, "Outlet", top, mirror([(5.50, 1.38), (5.62, 1.28), (5.88, 1.28)]), mirror([(5.50, 1.44), (5.62, 1.52), (5.88, 1.52)]), "JetBlack", 0.0020, 0.06, 4)
    band(g, "Outlet ramp", top, mirror([(5.92, 1.26), (6.38, 1.26)]), mirror([(5.92, 1.53), (6.38, 1.54)]), "JetBlack", 0.0014, 0.06, 4)
    band(g, "Outlet", top, mirror([(6.42, 1.38), (6.52, 1.25), (7.02, 1.25), (7.12, 1.38)]), mirror([(6.42, 1.42), (6.52, 1.55), (7.02, 1.55), (7.12, 1.42)]), dark, 0.0018, 0.06, 4)
    for i in range(8):
        tape(g, top, mirror([(6.55 + 0.062 * i, 1.29), (6.52 + 0.062 * i, 1.40), (6.55 + 0.062 * i, 1.52)]), 0.026, "JetBlack", 0.0030, every=0.06)
    slats(g, top, 5.94, 6.36, -1.52, -1.27, 9)
    for path in ([(5.44, 1.41), (5.60, 1.25), (6.40, 1.23), (6.40, 1.56), (5.60, 1.55), (5.44, 1.41)], [(6.42, 1.40), (6.50, 1.23), (7.04, 1.23), (7.14, 1.40), (7.04, 1.57), (6.50, 1.57), (6.42, 1.40)]):
        seams(g, top, [mirror(path)], 0.0022, seam, 0.0030)
        fasteners(g, top, mirror([(lerp(a[0], b[0], t), lerp(a[1], b[1], t)) for a, b in itertools.pairwise(shift(path[:-1], -0.030, True)) for t in (0.15, 0.4, 0.65, 0.9)]), 0.0010, "Bolt35Bolt", 0.0026)
    for d in (5.36, 7.26):
        words(g, "NO STEP", hull.mark(d, -1.40, "top"), 0.17)


def badge(g, at, r, mark="Bolt35Mark", dark="Bolt35Dark"):
    """A unit's round badge in two greys: a ring with a bird over three peaks, too small to read from afar."""
    k.disc(g, at, r, mark, 0.0012, 36)
    k.disc(g, at, r * 0.80, dark, 0.0018, 36)
    k.disc(g, at, r * 0.72, mark, 0.0022, 30)
    face = Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))
    for shape in ([(-0.56, 0.18), (-0.10, 0.10), (0, 0.24), (0.10, 0.10), (0.56, 0.18), (0.12, -0.10), (-0.12, -0.10)], [(-0.50, -0.42), (-0.28, -0.14), (-0.08, -0.42)], [(-0.20, -0.44), (0.02, -0.16), (0.24, -0.44)], [(0.10, -0.42), (0.30, -0.14), (0.50, -0.42)]):
        k.tile(g, "Badge", at, [(a * r, b * r) for a, b in shape], dark, 0.0027, face, 1, 1)
    for i in range(24):  # letters round the rim
        a = tau * i / 24
        k.tile(g, "Badge", at, [(r * q * cos(a + t), r * q * sin(a + t)) for q, t in ((0.86, -0.07), (0.95, -0.07), (0.95, 0.07), (0.86, 0.07))], dark, 0.0020, face, 1, 1) if i % 6 else None


def side_marks(g, at, hull, rear):
    """Tape, lettering and lights on the flanks."""
    seam, mark, dark = "Bolt35Seam", "Bolt35Mark", "Bolt35Dark"
    lip = lambda t, back, gap: rear_point(rear, LIP + back, t) + k.normal(lambda a, b, _: rear_point(rear, LIP + b, a) + Vector((0, 0, _)), t, back + 2e-3)[1] * gap
    for s in (1, -1):
        side = hull.side(s)
        # Each panel is a dark area between an upper and a lower edge with tape round it; the first two share one outline.
        for upper, lower in (([(3.22, 0.02), (3.36, 0.17), (3.60, 0.17), (3.76, 0.00)], [(3.22, 0.00), (3.34, -0.12), (3.66, -0.12), (3.76, -0.02)]),
                             ([(3.22, -0.28), (3.34, -0.14), (3.66, -0.14), (3.77, -0.29)], [(3.22, -0.30), (3.33, -0.41), (3.60, -0.42), (3.77, -0.31)]),
                             ([(1.45, -0.05), (1.55, 0.03), (1.85, 0.06), (2.12, 0.08), (2.21, 0.04)], [(1.45, -0.07), (1.55, -0.19), (1.85, -0.17), (2.02, -0.29), (2.18, -0.14)]),
                             ([(5.72, -0.28), (5.86, -0.12), (6.12, -0.12), (6.20, -0.28)], [(5.72, -0.29), (5.84, -0.44), (6.14, -0.44), (6.20, -0.30)]),
                             ([(6.26, -0.26), (6.34, -0.04), (6.80, -0.02), (6.90, -0.02), (7.34, 0.00), (7.52, -0.10)], [(6.26, -0.28), (6.34, -0.43), (6.80, -0.42), (6.90, -0.36), (7.36, -0.34), (7.52, -0.12)])):
            band(g, "Side panel", side, upper, lower, dark, 0.0008)
            if upper[0][0] != 3.22:
                tape(g, side, upper + lower[-2:0:-1], 0.045, closed=True, joint=True)
        tape(g, side, [(3.22, 0.02), (3.36, 0.17), (3.60, 0.17), (3.76, 0.00), (3.66, -0.13), (3.77, -0.29), (3.60, -0.42), (3.33, -0.41), (3.22, -0.28), (3.34, -0.13)], 0.045, closed=True, joint=True)
        catches = [(3.40, 0.10), (3.57, 0.08), (3.44, -0.10), (3.40, -0.34), (3.58, -0.33)] + [(d, z) for d in (6.5, 6.8, 7.1, 7.3) for z in (-0.08, -0.30)] + [(5.86, -0.18), (6.10, -0.18), (5.88, -0.38), (6.10, -0.38)]
        fasteners(g, side, catches, 0.0015, mark)
        for d, z in catches[:5]:  # which way each catch turns
            k.tile(g, "Catch mark", side, [(d + 0.014, z - 0.020), (d + 0.026, z - 0.020), (d + 0.026, z + 0.020), (d + 0.014, z + 0.020)], mark, 0.0014, (0, s, 0), 1, 1)
        for d, z in ((3.44, -0.375), (3.60, -0.365), (6.60, -0.37), (6.96, -0.31), (5.98, -0.30)):
            f.placard(g, hull.mark(d, z, "side", s), 0.026, 2, mark, 0.0018, 0.0018, int(d * 100))
        # The bay doors' upper edge along the trunk, and the joint of the radome.
        tape(g, side, [(5.86, -0.60), (5.98, -0.53), (8.05, -0.50), (9.90, -0.45)], 0.040)
        seams(g, side, [[(5.98, -0.53), (8.05, -0.50), (9.90, -0.45)]], 0.0022, seam, 0.0028)
        tape(g, side, [(1.38, 0.30), (1.42, 0.06), (1.36, -0.34)], 0.030)
        seams(g, side, [[(1.33, 0.30), (1.37, 0.07), (1.31, -0.33)], [(2.02, -0.31), (2.60, -0.35), (3.16, -0.42)], [(3.80, 0.06), (4.02, 0.10), (4.10, 0.02)], [(2.24, 0.05), (2.70, 0.10), (3.20, 0.04)],
                         [(7.54, -0.11), (7.86, -0.13), (7.98, -0.26), (7.88, -0.44)], [(5.34, -0.44), (5.72, -0.44)], [(8.10, -0.24), (8.80, -0.26), (8.92, -0.42)]], 0.0015, seam)
        for a, b in ((CHINE, 6), (6, 9)):  # tape round the intake's lip
            n = 7
            ts = [lerp(a + 0.04, b - 0.04, i / n) for i in range(n + 1)]
            on = lambda t, back, gap: (lambda p: Vector((p.x, s * p.y, p.z)))(lip(t, back, gap))
            band(g, "Lip tape", on, [(t, 0.006) for t in ts], [(t, 0.105) for t in ts], "Bolt35Tape", 0.0010, 9)
            seams(g, on, [[(t, 0.112) for t in ts]], 0.0016, seam, 0.0014)
            fasteners(g, on, [(lerp(ts[0], ts[-1], (i + 0.5) / 16), 0.140) for i in range(16)], 0.0010, dark)
        # The faceted housing's neighbours: small print, two lights in a row and the unit's badge.
        f.strip(g, side, 4.90, 0.055, 5.26, 0.060, 0.010)
        f.strip(g, side, 5.44, 0.062, 5.80, 0.062, 0.010)
        badge(g, hull.mark(5.36, -0.22, "side", s), 0.150 * at.s)
        flank = lambda a, b, gap: rear.point(12.74 + s * a / at.s, s * (8.15 - b / at.s / 0.20), gap)
        k.insignia(g, flank, 0.150 * at.s, mark, dark, gap=0.0012, bend=2)
        # How to reach the pilot: the arrow, its box and the lines below, and the seat's warning with the line to cut along.
        write = hull.mark(4.02, 0.20, "side", s)
        words(g, "RESCUE", write, 0.20)
        box = [(3.78, 0.20), (3.86, 0.265), (3.86, 0.240), (4.16, 0.240), (4.16, 0.160), (3.86, 0.160), (3.86, 0.135), (3.78, 0.20)]
        seams(g, side, [box], 0.0016, mark, 0.0018)
        for i, text in enumerate(("EMERGENCY CANOPY", "RELEASE ON OTHER SIDE" if s < 0 else "RELEASE BEHIND DOOR")):
            words(g, text, hull.mark(4.02, 0.105 - 0.040 * i, "side", s), 0.24)
        sign(g, hull.mark(3.80, 0.47, "side", s), 0.17)
        sign(g, hull.mark(4.02, -0.26, "side", s), 0.13, lines=("INTAKE",))
        tape(g, side, [(3.56, 0.56), (3.58, 0.26)], 0.016, mark, 0.0018)
        # One of the six windows that watch all round, and the curved air-data probe below it.
        k.tile(g, "Window frame", side, [(1.80, 0.015), (1.98, 0.030), (2.03, -0.07), (1.95, -0.16), (1.77, -0.13), (1.73, -0.05)], "Bolt35Tape", 0.0016, (0, s, 0), 2, 0.1)
        k.tile(g, "Side window", side, [(1.84, -0.02), (1.94, -0.01), (1.98, -0.07), (1.93, -0.12), (1.82, -0.11), (1.79, -0.06)], "JetVisor", 0.0024, (0, s, 0), 2, 0.1)
        c = side(1.62, -0.25)
        g.box("Probe foot", c, (0.018, 0.0030, 0.0085), "Bolt35Tape", 0.0010)
        g.line("Air-data probe", k.curve([c + Vector((-0.004, 0, 0)), c + Vector((0.004, s * 0.0085, -0.002)), c + Vector((0.022, s * 0.0125, -0.004)), c + Vector((0.046, s * 0.0125, -0.0045))], 5), 0.0023, "Bolt35Tape", 8)
        k.tile(g, "Pale patch", side, [(1.40, -0.30), (1.46, -0.27), (1.52, -0.28), (1.52, -0.33), (1.44, -0.35)], "Bolt35Tape", 0.0014, (0, s, 0), 2, 0.1)
        for d, z in ((1.62, -0.10), (1.68, -0.10)):  # static ports
            fasteners(g, side, [(d, z)], 0.0032, "Bolt35Ash", 0.0018)
            fasteners(g, side, [(d, z)], 0.0010, "JetBlack", 0.0022)
        # Sawtooth joints across the shoulder, from the canopy's frame down to the chine.
        for path in (saw((4.12, 0.78), (4.42, 0.42), 3, 0.075), saw((4.44, 0.86), (4.70, 0.48), 3, 0.075)):
            seams(g, side, [path], 0.0016, seam)


def belly_marks(g, whole):
    """The shut weapon bays with their toothed ends, the wheel doors, the engine's doors and the panels round the tail, traced from a photograph."""
    seam, line, dot, mark, below = "Bolt35Seam", "Bolt35Dark", "Bolt35Bolt", "Bolt35Mark", whole.below
    for turn, way in ((lambda p: p, 1), (mirror, -1)):
        teeth = saw((10.02, 1.42), (10.10, 0.38), 5, -0.17, 0.5)
        bay = [(6.05, 0.38), (5.88, 0.66), (6.04, 1.08), (6.28, 1.42), *teeth]
        tape(g, below, turn(bay), 0.055, closed=True)
        seams(g, below, [turn([*bay, bay[0]]), turn([(5.90, 0.68), (10.04, 0.68)])], 0.0036, seam, 0.0028)
        tape(g, below, turn([(5.96, 0.68), (10.00, 0.68)]), 0.045)
        fasteners(g, below, turn([(lerp(6.4, 9.9, i / 26), y) for i in range(27) for y in (0.46, 0.60, 0.77, 1.32)]), 0.0011, line)
        for d in (6.55, 7.45, 8.35, 9.25):  # the doors' hinges and the joints of the skins on them
            g.box("Door hinge", below(d, way * 0.36, 0.0006), (0.022, 0.0070, 0.0030), "Bolt35Ash")
            g.box("Door hinge", below(d, way * 1.44, 0.0006), (0.022, 0.0070, 0.0030), "Bolt35Ash")
        seams(g, below, [turn(saw((d, 0.72), (d + 0.02, 1.38), 3, 0.05, 0.5)) for d in (7.35, 8.70)], 0.0014, seam)
        # Main wheel door under the wing, the panels behind it, and the long joints that run back to the boom.
        wheel = [(9.33, 1.66), (9.05, 2.02), (9.45, 2.18), (10.20, 2.18), (10.34, 2.12), (10.54, 1.88), (10.36, 1.77), (10.41, 1.66), (10.16, 1.55)]
        tape(g, below, turn(wheel), 0.040, closed=True)
        cover = [(11.44, 1.68), (11.40, 1.88), (10.94, 1.91), (10.83, 1.81), (10.88, 1.73), (10.85, 1.68), (10.96, 1.62), (11.38, 1.60)]
        boom = [(11.86, 1.39), (12.30, 1.26), (13.18, 1.27), (13.25, 1.16), (13.17, 1.02), (13.25, 0.91), (13.20, 0.80), (11.88, 0.80), (11.31, 0.68), (10.89, 0.56), (10.49, 0.45), (10.12, 0.38)]
        joints = [[*wheel, wheel[0]], [*cover, cover[0]], boom, [(8.00, 1.94), (7.90, 1.79), (8.06, 1.66)], [(10.34, 2.12), (10.76, 2.20), (11.36, 2.18)], [(10.96, 1.62), (11.02, 1.47), (11.12, 1.45), (11.84, 1.38)],
                  [(11.86, 1.39), (11.79, 1.50), (11.88, 1.58), (11.79, 1.66)], [(11.86, 1.39), (11.85, 1.25), (11.86, 1.12), (11.92, 1.02), (11.86, 0.90), (11.88, 0.80)], [(11.86, 1.12), (11.27, 1.14)],
                  [(11.12, 1.45), (11.22, 1.34), (11.19, 1.25), (11.27, 1.14), (11.22, 1.06), (11.30, 0.93), (11.24, 0.80), (11.31, 0.68)], [(10.49, 0.45), (10.34, 0.70), (10.42, 0.96), (10.30, 1.30), (10.16, 1.55)],
                  [(11.08, 0.24), (10.87, 0.32), (10.94, 0.42), (10.89, 0.56)], [(11.84, 0.24), (11.76, 0.30), (11.85, 0.36), (11.78, 0.46), (11.88, 0.51), (11.83, 0.62), (11.92, 0.67), (11.88, 0.80)], [(12.20, 0.62), (13.30, 0.62)]]
        seams(g, below, [turn(path) for path in joints], 0.0026, seam)
        # Rows of small screws, where the photograph shows them: round the engine, beside the boom and along the bulge.
        dots = [(d, lerp(0.10, 0.60, i / 8)) for d in (12.14, 12.22, 12.72, 12.80, 13.12, 13.20) for i in range(9)] + [(lerp(11.90, 12.26, i / 6), lerp(1.44, 1.32, i / 6)) for i in range(7)] + [(lerp(12.36, 13.14, i / 14), 1.315) for i in range(15)]
        dots += [(lerp(8.2, 11.36, i / 60), lerp(2.02, 2.20, min(1, i / 12))) for i in range(61)] + [(lerp(11.06, 11.80, i / 14), 1.50) for i in range(15)] + [(lerp(9.44, 10.24, i / 12), 2.10) for i in range(13)] + [(lerp(9.44, 10.10, i / 10), 1.70) for i in range(11)]
        fasteners(g, below, turn(dots), 0.0010, dot)
        sign(g, whole.mark(10.68, way * 1.12, "below"), 0.17, lines=("JET", "INTAKE"))
        sign(g, whole.mark(10.16, way * 0.54, "below"), 0.15, line, "Bolt35Grey", True, ("BAY",), "DOOR")
        sign(g, whole.mark(10.22, way * 0.25, "below"), 0.17, lines=("ARREST", "HOOK"))
        k.tile(g, "Lozenge", below, turn([(13.68, 1.10), (13.76, 1.155), (13.84, 1.10), (13.76, 1.045)]), mark, 0.0016, (0, 0, -1), 2, 0.1)
        for paint, q, gap in ((mark, 1, 0.0014), ("Bolt35Grey", 0.62, 0.0018)):
            k.tile(g, "Lozenge", below, turn([(12.60 - 0.10 * q, 1.04), (12.60, 1.04 + 0.06 * q), (12.60 + 0.10 * q, 1.04), (12.60, 1.04 - 0.06 * q)]), paint, gap, (0, 0, -1), 2, 0.1)
        k.tile(g, "Lozenge", below, turn([(11.14, 1.29), (11.24, 1.35), (11.34, 1.29), (11.24, 1.23)]), line, 0.0016, (0, 0, -1), 2, 0.1)
        k.tile(g, "Lift mark", below, turn([(11.28, 2.09), (11.36, 2.09), (11.42, 2.01), (11.34, 2.01)]), mark, 0.0016, (0, 0, -1), 2, 0.1)
        k.tile(g, "Lift point", below, turn([(11.16 + 0.05 * cos(i * tau / 6), 2.05 + 0.05 * sin(i * tau / 6)) for i in range(6)]), "Bolt35Ash", 0.0016, (0, 0, -1), 2, 0.1)
        for d, y in ((8.98, 1.52), (12.98, 0.98), (5.62, 0.52)):  # where jacks and tie-down rings go: a socket in a pale ring
            spot = whole.mark(d, way * y, "below")
            k.disc(g, spot, 0.0100, "Bolt35Ash", 0.0014, 18)
            k.disc(g, spot, 0.0060, "JetPetal", 0.0018, 14)
            k.disc(g, spot, 0.0028, "JetBlack", 0.0022, 10)
            f.placard(g, whole.mark(d - 0.075, way * y, "below"), 0.018, 1, mark, 0.0019, 0.0018, int(d))
        for d, y in ((11.55, 1.02), (12.05, 0.44), (9.70, 1.60), (7.10, 1.54), (12.45, 0.90)):  # drains
            c = below(d, way * y)
            g.tube("Drain mast", c + Vector((0, 0, 0.002)), c + Vector((-0.006, 0, -0.0085)), 0.0021, "Bolt35Ash", 0.0014, 7)
            fasteners(g, below, [(d + 0.07, way * y)], 0.0018, "JetBlack", 0.0016)
        for i in range(6):  # a vent that breathes for the engine bay
            seams(g, below, [turn([(12.36 + 0.040 * i, 0.70), (12.39 + 0.040 * i, 0.77)])], 0.0040, "JetBlack", 0.0014)
        for d, y, n in ((6.40, 1.10, 2), (7.90, 0.90, 1), (9.55, 1.04, 2), (9.75, 1.92, 2), (11.55, 0.92, 1), (12.28, 0.98, 2), (12.95, 1.16, 1), (11.12, 1.76, 1)):
            f.placard(g, whole.mark(d, way * y, "below"), 0.021, n, mark, 0.0020, 0.0018, int(d * 10 + y))
        k.tile(g, "Landing light", below, turn([(5.30, 0.98), (5.38, 1.05), (5.54, 1.05), (5.58, 0.97), (5.48, 0.90), (5.34, 0.90)]), "JetHud", 0.0016, (0, 0, -1), 2, 0.1)
        tape(g, below, turn([(5.24, 0.98), (5.36, 1.09), (5.56, 1.09), (5.63, 0.97), (5.50, 0.86), (5.32, 0.86)]), 0.030, closed=True, joint=True)
        fasteners(g, below, turn([(5.36, 0.93), (5.44, 0.93), (5.52, 1.02), (5.40, 1.02)]), 0.0026, "JetPetal", 0.0020)
        # Joints of the hook's fairing.
        seams(g, below, [turn(path) for path in ([(12.84, 0), (12.70, 0.135), (11.92, 0.170), (11.30, 0.185), (10.90, 0.165)], [(11.92, 0.170), (12.03, 0)], [(11.28, 0.185), (11.08, 0.09), (11.21, 0)], [(13.30, 0), (12.86, 0)])], 0.0024, seam)
        fasteners(g, below, turn([(lerp(11.0, 12.6, i / 16), 0.135) for i in range(17)]), 0.0010, line)
    door = [(2.62, 0), (2.76, 0.20), (3.98, 0.22), (4.13, 0)]
    tape(g, below, door + mirror(door)[2:0:-1], 0.045, closed=True)
    zig = [(4.37, 0.33), (4.56, 0.12), (4.45, 0), (4.56, -0.12), (4.37, -0.33)]
    tape(g, below, [(d - 0.05, y) for d, y in zig], 0.13, "Bolt35Dark", 0.0012)
    seams(g, below, [zig, [(d - 0.12, y) for d, y in zig], [(4.80, 0.30), (4.98, 0.12), (4.98, -0.12), (4.80, -0.30)]], 0.0022, seam, 0.0022)
    seams(g, below, [door, mirror(door), [(2.62, 0), (4.13, 0)], [(3.3, -0.21), (3.3, 0.21)]], 0.0028, seam, 0.0028)
    fasteners(g, below, [(lerp(2.86, 3.92, i / 14), y) for i in range(15) for y in (-0.165, 0.165)], 0.0010, line)
    for d, y in ((2.95, 0.225), (3.60, 0.232), (3.86, 0.236), (2.95, -0.225), (3.60, -0.232), (3.86, -0.236)):
        g.box("Door hinge", below(d, y, 0.0006), (0.020, 0.0060, 0.0028), "Bolt35Ash")
    words(g, "NOSE GEAR DOOR - KEEP CLEAR", whole.mark(3.74, 0, "below"), 0.30)
    seams(g, below, [[(6.10, -0.30), (6.02, 0), (6.10, 0.30)], [(8.20, -0.32), (8.28, 0), (8.20, 0.32)], [(9.98, -0.34), (9.90, 0), (9.98, 0.34)]], 0.0016, seam)


def surfaces(g, at, wings, planes, fins):
    """Wings and tail: the moving parts, pale edges, lettering and lights."""
    seam, mark, tint, dark = "Bolt35Seam", "Bolt35Mark", "Bolt35Tape", "Bolt35Dark"
    lead = lambda y: 7.87 + (y - 2.15) * 0.6661
    trail = lambda y: 11.615 + (5.22 - y) * 0.2560
    hinge, flap = SLAT, FLAP
    for wing in wings:
        for face in (1, -1):
            on = wing.on(face)
            ys = [2.40, 5.20]
            # The leading-edge flap: a pale front, a dark middle and tape along its hinge.
            band(g, "Edge tape", on, [(lead(y) + 0.02, y) for y in ys], [(lerp(lead(y), hinge(y), 0.34), y) for y in ys], tint)
            band(g, "Flap", on, [(lerp(lead(y), hinge(y), 0.34), y) for y in ys], [(lerp(lead(y), hinge(y), 0.80), y) for y in ys], dark, 0.0009)
            band(g, "Edge tape", on, [(lerp(lead(y), hinge(y), 0.80), y) for y in ys], [(hinge(y) + 0.05, y) for y in ys], tint)
            seams(g, on, [[(lerp(lead(y), hinge(y), 0.80), y) for y in ys], [(lerp(lead(y), hinge(y), 0.34), y) for y in ys]], 0.0012, seam, 0.0016)
            # Tape on both sides of the flaperon's hinge, along the trailing edge and round the tip.
            band(g, "Edge tape", on, [(flap(y) - 0.062, y) for y in (1.86, 4.80)], [(flap(y) + 0.038, y) for y in (1.86, 4.80)], tint, 0.0012, 0.15, 4)
            seams(g, on, [[(flap(y) + 0.040, y) for y in (1.86, 4.75)], [(flap(y) - 0.064, y) for y in (1.86, 4.84)]], 0.0012, seam, 0.0018)
            tape(g, on, shift([(hinge(5.24), 5.24), (trail(5.24), 5.24), (trail(1.95), 1.95)], -0.078), 0.13, gap=0.0012, every=0.15)
            tape(g, on, [(hinge(4.98) + 0.05, 4.98), (10.72, 4.90), (10.86, 5.02), (10.80, 5.16)], 0.05, joint=True)
            seams(g, on, [[(flap(4.80) - 0.08, 4.80), (10.84, 4.92)], [(hinge(2.44) + 0.10, 2.44), (flap(2.10) - 0.10, 2.10)], [(hinge(3.55) + 0.09, 3.55), (lerp(hinge(3.55), flap(3.50), 0.5), 3.52), (flap(3.50) - 0.09, 3.50)]], 0.0011, seam)
            fasteners(g, on, [(hinge(y) + 0.085, y) for y in (lerp(2.45, 5.2, i / 36) for i in range(37))] + [(flap(y) + q, y) for y in (lerp(1.9, 4.7, i / 36) for i in range(37)) for q in (-0.047, 0.020)], 0.0009, dark)
            if face < 0:
                f.strip(g, on, 11.09, 3.25, 10.90, 4.06, 0.010)
                # A plate over the wing's test and fuel points, two small blisters behind the slat and a square door.
                seams(g, on, [[(9.98, 3.05), (9.84, 3.22), (9.58, 3.33), (9.32, 3.18), (9.54, 2.97), (9.84, 2.94), (9.98, 3.05)], [(9.86, 2.44), (9.98, 2.44), (9.98, 2.56), (9.86, 2.56), (9.86, 2.44)]], 0.0014, seam)
                fasteners(g, on, [(9.90, 3.05), (9.80, 3.16), (9.58, 3.26), (9.40, 3.17), (9.57, 3.03), (9.80, 3.00)], 0.0013, dark)
                for y in (2.82, 3.30):
                    k.fairing(g, on(9.32, y, 0.0006), 0.030, 0.0042, "Bolt35Tape", "Wing blister")
            # Stencils along the edges, read from behind or ahead of the wing.
            for d, y, turn_ in [(lerp(lead(y), hinge(y), 0.57), y, -0.585) for y in (2.75, 3.60, 4.45, 5.05)] + [(flap(y) + 0.13, y, 0.235) for y in (2.20, 3.30, 4.45)] + [(flap(y) - 0.15, y, 0.235) for y in (2.30, 3.40)] + [(10.66, 5.10, 1.45)]:
                spot, q = wing.mark(d, y, face), -turn_ * wing.sign * face
                words(g, "NO STEP", lambda a, b, gap, spot=spot, q=q: spot(a * cos(q) - b * sin(q), a * sin(q) + b * cos(q), gap), 0.13)
            for i, (d, y) in enumerate(((9.35, 2.55), (10.80, 2.25))):
                f.placard(g, wing.mark(d, y, face), 0.018, 1 + i % 2, mark, 0.0019, 0.0018, i + 5)
        face = wing.sign
        k.insignia(g, wing.mark(10.50, 4.10, face), 0.215 * at.s, mark, dark, gap=0.0012)
        # The light at the tip sits behind a dark window let into the edge.
        for face in (1, -1):
            k.tile(g, "Tip window", wing.on(face), [(10.48, 5.285), (10.80, 5.285), (10.77, 5.325), (10.51, 5.325)], "JetBlack", 0.0022, (0, 0, face), 3, 0.1)
        c = Vector(wing.at(5.330, 0.385, 1)).lerp(wing.at(5.330, 0.385, -1), 0.5)
        f.lamp(g, c, 0.0042, "JetRed" if wing.sign > 0 else "JetGreen", 6.5)
    for plane in planes:
        front = lambda y: 12.86 + (y - 1.69) * 0.651
        rear = lambda y: 15.49 - (y - 1.69) * 0.2487
        for face in (1, -1):
            on = plane.on(face)
            tape(g, on, shift([(front(1.80), 1.80), (front(3.60), 3.60), (rear(3.60), 3.60), (rear(1.00), 1.00)], -0.085), 0.13, gap=0.0018, every=0.08)
            inner = shift([(front(1.80), 1.80), (front(3.60), 3.60), (rear(3.60), 3.60), (rear(1.70), 1.70)], -0.155)
            seams(g, on, [inner, [(13.42, 1.76), (13.86, 2.20), (14.42, 2.42)], [(14.42, 2.42), (14.98, 2.30)]], 0.0012, seam, 0.0022)
            fasteners(g, on, [(lerp(a[0], b[0], t), lerp(a[1], b[1], t)) for a, b in itertools.pairwise(shift(inner, -0.035)) for t in (lerp(0.03, 0.97, i / 20) for i in range(21))], 0.0009, dark)
            for d, y, q in ((front(2.10) + 0.095, 2.10, -0.577), (front(3.10) + 0.095, 3.10, -0.577), (rear(2.20) - 0.085, 2.20, 0.244), (rear(3.20) - 0.085, 3.20, 0.244), (13.62, 1.84, 1.571)):
                spot, q = plane.mark(d, y, face), -q * plane.sign * face
                words(g, "NO STEP", lambda a, b, gap, spot=spot, q=q: spot(a * cos(q) - b * sin(q), a * sin(q) + b * cos(q), gap), 0.13)
            f.placard(g, plane.mark(14.05, 2.02, face), 0.018, 2, mark, 0.0019, 0.0018, 9)
        c = plane.at(1.735, 0.42, 1).lerp(plane.at(1.735, 0.42, -1), 0.5)  # the shaft it turns on
        g.tube("Tailplane shaft", c - Vector((0, plane.sign * 0.016, 0)), c + Vector((0, plane.sign * 0.004, 0)), 0.0150, "JetPetal", n=20)
    # Each fin's outer face carries the code; both have a rudder and pale edges.
    front = lambda v: 11.46 + v * 0.8333
    rear = lambda v: 13.76 + v * 0.4750
    rudder = RUDDER
    for fin in fins:
        for face in (1, -1):
            on = fin.on(face)
            tape(g, on, shift([(front(0.34), 0.34), (front(2.44), 2.44), (rear(2.44), 2.44), (rear(0.34), 0.34)], -0.088), 0.14, gap=0.0012, every=0.15)
            band(g, "Edge tape", on, [(rudder(v) - 0.080, v) for v in (0.24, 2.38)], [(rudder(v) + 0.050, v) for v in (0.24, 2.38)], tint, 0.0014, 0.15, 4)
            seams(g, on, [[(rudder(v) - 0.082, v) for v in (0.24, 2.36)], [(rudder(v) + 0.052, v) for v in (0.24, 2.36)]], 0.0012, seam, 0.0020)
            fasteners(g, on, [(rudder(v) + q, v) for v in (lerp(0.30, 2.34, i / 30) for i in range(31)) for q in (-0.055, 0.034)], 0.0009, dark)
            # The pale band along the foot, with its row of small dark panels and its screws.
            band(g, "Foot band", on, [(front(0.236) + 0.05, 0.236), (rudder(0.236) - 0.09, 0.236)], [(front(0.38) + 0.05, 0.38), (rudder(0.38) - 0.09, 0.38)], tint, 0.0011, 0.12)
            for a, b, low, high in ((11.98, 12.22, 0.27, 0.33), (12.30, 12.60, 0.26, 0.34), (12.70, 13.00, 0.255, 0.355), (13.08, 13.30, 0.255, 0.355)):
                band(g, "Foot panel", on, [(a, low), (b - 0.03, low)], [(a + 0.05, high), (b, high)], dark, 0.0016)
            fasteners(g, on, [(lerp(11.90, 13.32, i / 24), 0.370) for i in range(25)] + [(lerp(11.80, 13.28, i / 24), 0.243) for i in range(25)], 0.0009, "Bolt35Bolt")
            seams(g, on, [[(front(1.10) + 0.16, 1.10), (13.10, 1.16), (rudder(1.16) - 0.09, 1.16)], [(front(1.84) + 0.16, 1.84), (rudder(1.84) - 0.09, 1.84)]], 0.0011, seam)
            for i, (d, v, w) in enumerate(((rudder(1.95) + 0.17, 1.95, 0.018), (rudder(0.62) + 0.20, 0.62, 0.020), (12.60, 1.02, 0.018), (13.85, 2.26, 0.020))):
                f.placard(g, fin.write(d, v, face), w, 1 + i % 2, mark, 0.0019, 0.0018, i + 20)
        out = -1
        f.strip(g, fin.on(out), 12.55, 0.88, 13.10, 1.54, 0.010)
        write = lambda d, v: fin.write(d, v, out)
        f.lettering(g, "SD", write(13.36, 1.36), 0.50 * at.s, mark, 0.0022)
        f.lettering(g, "AF", write(12.66, 0.70), 0.11 * at.s, mark, 0.0022, 1)
        f.lettering(g, "19", write(12.66, 0.59), 0.11 * at.s, mark, 0.0022, 1)
        f.lettering(g, "547", write(12.93, 0.645), 0.33 * at.s, mark, 0.0022)


def details(g, at, made):
    _, rear, wings, planes, fins, parts = made
    hull = Cast(at, parts[:3])
    whole = Cast(at, parts)
    back_marks(g, hull)
    side_marks(g, at, hull, rear)
    belly_marks(g, whole)
    surfaces(g, at, wings, planes, fins)
    eots(g, at)
    top, seam = hull.top, "Bolt35Seam"
    # Ahead of the canopy: a low hump with one pale sensor and one dark window in it.
    k.Hull(g, "Sensor hump", [((at.middle - d) * at.s, w * at.s, h * at.s, 0.05 * at.s, (z - at.low) * at.s, 0.8, 1) for d, w, h, z in ((1.90, 0.10, 0.02, 0.62), (1.78, 0.20, 0.055, 0.575), (1.64, 0.205, 0.060, 0.535), (1.52, 0.16, 0.035, 0.510), (1.44, 0.05, 0.01, 0.500))], "Bolt35Grey", 3, 32)
    cap = Cast(at, [parts[0], g.parts[-1]]).top
    k.tile(g, "Sensor window", cap, [(1.54, 0.03), (1.60, 0.12), (1.70, 0.12), (1.68, 0.03)], "JetBlack", 0.0014, m=3)
    k.tile(g, "Sensor", cap, [(1.63 + 0.052 * cos(i * tau / 6), -0.085 + 0.052 * sin(i * tau / 6)) for i in range(6)], "Bolt35Fuel", 0.0014, m=3)
    seams(g, cap, [[(1.42, 0), (1.50, 0.19), (1.74, 0.27), (1.90, 0.20)], [(1.42, 0), (1.50, -0.19), (1.74, -0.27), (1.90, -0.20)]], 0.0022, seam)
    tape(g, cap, [(1.40, 0.44), (1.34, 0.22), (1.38, 0), (1.34, -0.22), (1.40, -0.44)], 0.035)
    # The knobs ahead of the fins and an aerial below.
    for s in (1, -1):
        p = top(11.20, s * 1.36)
        with k.placed(g, Matrix.Translation(p)):
            k.fairing(g, (0, 0, 0.008), 0.085, 0.018, "Bolt35Tape", "Fin knob")
        g.tube("Knob face", p + Vector((0.0405, 0, 0.009)), p + Vector((0.0415, 0, 0.009)), 0.0105, "JetBlack", n=12)
    # The windows that watch behind and below: at the end of the ridge, ahead of the bays, and in the rear of a fairing behind them.
    k.tile(g, "Rear window", top, [(6.515, -0.040), (6.515, 0.040), (6.585, 0.030), (6.585, -0.030)], "JetVisor", 0.0022, m=2)
    for r, paint, gap in ((0.105, "Bolt35Tape", 0.0014), (0.070, "JetVisor", 0.0020)):
        k.tile(g, "Belly window", whole.below, [(5.16 + r * cos(i * tau / 6), r * sin(i * tau / 6)) for i in range(6)], paint, gap, (0, 0, -1), 2, 0.1)
    c = whole.below(10.35, 0)
    rings = [[c + Vector((x, y * w, z)) for y, z in ((1, 0.004), (0.9, -deep), (-0.9, -deep), (-1, 0.004))] for x, w, deep in ((0.036, 0.013, 0.001), (0.018, 0.018, 0.0165), (-0.018, 0.018, 0.0165), (-0.036, 0.013, 0.001))]
    k.crisp(k.recalc(g.loft("Belly fairing", rings, "Bolt35Grey")), 20)
    face = [rings[3][1], rings[3][2], rings[2][2], rings[2][1]]
    way = (face[1] - face[0]).cross(face[2] - face[0]).normalized()
    way *= -math.copysign(1, way.z)
    m = sum(face, Vector()) / 4
    k.outward(g.mesh("Belly window", [m + (q - m) * 0.74 + way * 0.0006 for q in face], [(0, 1, 2, 3)], "JetVisor"), way)
    f.lamp(g, whole.below(9.7, 0), 0.006, "JetRed", 1.4)


def f35(g):
    at = Frame(4.4, 7.85, 0.20)
    made = airframe(g, at)
    cockpit(g, at, made[0])
    details(g, at, made)
    f.paint_over(g, at, PALETTE["Bolt35Grey"], tone, {"Bolt35Grey"}, 0.13)
    k.quiet(g, 0.05)
    for foil in (*made[2], *made[4]):
        trim(g, foil)
    f.release(g)


EXHIBITS = {"f35": ("F-35A", f35)}
