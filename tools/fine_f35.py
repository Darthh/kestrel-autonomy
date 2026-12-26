"""The detailed F-35A Lightning II, wheels up and with its bays shut, as it flies over KestrelBeam.

Outlines are measured from a shaded three-view drawing and checked against U.S. Air Force and test-flight photographs: 15.67 m
long and 10.67 m across the wings. 1 unit is 4.4 m, and heights count from the tip of the nose.
"""

import itertools
import math
from math import cos, pi, sin, tau

import bmesh
from mathutils import Matrix, Vector

import fighter_kit as f
import fine_kit as k
from fighter_kit import Cast, Foil, Frame, Skin, glass, step
from fine_kit import fasteners, seams
from fleet_geometry import lerp, sample

PALETTE = {
    **f.PALETTE,
    "Bolt35Grey": "706f6b", "Bolt35Tape": "86847c", "Bolt35Dark": "525354", "Bolt35Seam": "3c3e40", "Bolt35Mark": "b4b6b4", "Bolt35Fuel": "d2d3ce", "Bolt35Glass": "4a3a1c", "Bolt35Frame": "2a2b2c",
    "Bolt35Helmet": "26282a", "Bolt35Petal": "55565a", "Bolt35Seal": "2f3033", "Bolt35Duct": "35373a", "Bolt35Eots": "2b2014", "Bolt35Vent": "8a7a5c",
}
FINISH = {
    **f.FINISH, "Bolt35Grey": (0.35, 0.38, 0.15), "Bolt35Tape": (0.20, 0.44, 0.10), "Bolt35Dark": (0.20, 0.46, 0.10), "Bolt35Glass": (0, 0.04, 1.0), "Bolt35Helmet": (0.05, 0.22, 0.8),
    "Bolt35Petal": (0.9, 0.34, 0), "Bolt35Seal": (0.8, 0.42, 0), "Bolt35Eots": (0.2, 0.05, 1.0), "Bolt35Vent": (0.6, 0.35, 0),
}
CLEAR = {**f.CLEAR, "Bolt35Glass": 0.45}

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
    (12.2, [(0, 1.000), (0.21, 0.955), (0.41, 0.830), (0.59, 0.640), (0.79, 0.480), (1.26, 0.395), (1.960, 0.200), (1.800, -0.040), (1.660, -0.180), (1.500, -0.330), (1.26, -0.400), (0.67, -0.630), (0.340, -0.785), (0, -0.830)]),
    (12.6, [(0, 0.960), (0.21, 0.920), (0.41, 0.795), (0.59, 0.600), (0.77, 0.445), (1.24, 0.375), (1.740, 0.180), (1.690, 0.000), (1.620, -0.150), (1.480, -0.275), (1.24, -0.320), (0.67, -0.500), (0.345, -0.680), (0, -0.735)]),
    (13.3, [(0, 0.855), (0.22, 0.815), (0.42, 0.690), (0.585, 0.50), (0.72, 0.370), (1.20, 0.345), (1.700, 0.170), (1.650, 0.030), (1.580, -0.090), (1.450, -0.190), (1.20, -0.222), (0.70, -0.235), (0.410, -0.430), (0, -0.560)]),
    *((d, [(r * cos(math.radians(a)) * (abs(a) < 90), 0.14 + r * sin(math.radians(a))) for a in (90, 72, 52, 33, 14, -2, -12, -22, -32, -42, -52, -64, -77, -90)]) for d, r in ((13.345, 0.672), (13.42, 0.662))),
]
# How far each line of the rear body starts ahead of or behind LIP: the intake's lip leans back from its outer upper corner.
RAKE = [(0, 0), (CHINE, 0), (6, -0.55), (7, -0.34), (8, -0.14), (9, 0.02), (10, 0.12), (KEEL, BELLY - LIP), (13, BELLY - LIP)]
FIN_LEAN = pi / 2 - 0.342
GUN = [(4.98, 0.0, 0.10), (5.35, 0.075, 0.15), (5.80, 0.130, 0.21), (6.40, 0.155, 0.255), (7.10, 0.160, 0.27), (7.70, 0.130, 0.27), (8.20, 0.070, 0.26), (8.70, 0.0, 0.24)]  # d, height and half width of its fairing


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


def tape(g, surface, path, wide=0.055, paint="Bolt35Tape", gap=0.0020, closed=False, every=0.07):
    """A strip of tape of one width along a path of (u, v) in metres."""
    path = path + path[:1] * closed
    left, right = (shift(path[:-1] if closed else path, q * wide / 2, closed) for q in (1, -1))
    if closed:
        left, right = left + left[:1], right + right[:1]
    return band(g, "Tape", surface, left, right, paint, gap, every, 1)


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
    back = [[rear_point(rear, d, t) for t in whole] for d in span(LIP, 13.42, 0.115, 4.83, 4.88, 13.3, 13.345)]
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
        plane = Foil(g, at, "Tailplane", [(0.88, 14.05, 0.850, -0.04, 0.22), (0.995, 14.02, 1.650, -0.04, 0.125), (1.60, 13.90, 1.615, -0.02, 0.110), (1.69, 12.86, 2.630, -0.016, 0.052), (2.10, 13.127, 2.261, 0, 0.050), (3.58, 14.09, 0.930, 0, 0.044), (3.635, 14.13, 0.875, 0, 0.036), (3.66, 14.18, 0.800, 0, 0.020)], skin, (0, 0.082), math.radians(5), s, 0.16)
        fin = Foil(g, at, "Fin", [(0.0, 11.46, 2.30, 0, 0.085), (0.60, 11.96, 2.085, 0, 0.062), (2.40, 13.46, 1.440, 0, 0.044), (2.45, 13.50, 1.415, 0, 0.034), (2.475, 13.54, 1.365, 0, 0.020)], skin, (1.44, 0.30), FIN_LEAN, s, 0.13)
        foot = Foil(g, at, "Fin foot", [(-0.08, 11.52, 2.56, 0, 0.125), (0.08, 11.62, 2.44, 0, 0.112), (0.20, 11.80, 2.20, 0, 0.092), (0.32, 12.10, 1.80, 0, 0.082)], skin, (1.44, 0.30), FIN_LEAN, s, 0.13)
        wings.append(wing), planes.append(plane), fins.append(fin)
        lean = lambda d, y: d - 0.27 * (y - 0.84) * step(13.6, 14.5, d)
        boom = Skin(lambda d, y, z: at(lean(d, y), y, z), [
            (13.30, [(0.72, 0.370), (1.20, 0.345), (1.700, 0.170), (1.650, 0.030), (1.580, -0.090), (1.450, -0.190), (1.20, -0.222), (0.70, -0.235), (0.65, 0.05)]),
            (13.90, [(0.79, 0.305), (1.20, 0.310), (1.690, 0.170), (1.640, 0.060), (1.570, -0.030), (1.430, -0.120), (1.20, -0.150), (0.79, -0.180), (0.75, 0.05)]),
            (14.40, [(0.84, 0.250), (1.20, 0.260), (1.670, 0.215), (1.630, 0.140), (1.560, 0.080), (1.430, 0.010), (1.20, -0.030), (0.85, -0.070), (0.82, 0.09)]),
            (14.68, [(0.88, 0.225), (1.20, 0.240), (1.640, 0.250), (1.610, 0.210), (1.550, 0.170), (1.420, 0.120), (1.20, 0.070), (0.88, 0.035), (0.86, 0.13)])], corners=(0, 2, 7), closed=True)
        with k.placed(g, Matrix.Diagonal((1, s, 1, 1))):
            box = k.recalc(boom.shell(g, "Tail boom", skin, every=0.12, ends=("front", "back")))
        parts += [wing.obj, plane.obj, foot.obj, box]
        wing.obj["flat"] = True  # its contact shadow would leave a ragged edge where it runs into the body
    # The tail's edge overlaps the nozzle in a row of teeth.
    s, pile = at.s, k.Pile()
    for i in range(30):
        ring = lambda d, r, a: at(d, r * cos(a * tau / 30), 0.14 + r * sin(a * tau / 30))
        pile.add([ring(13.40, 0.664, i), ring(13.40, 0.667, i + 0.5), ring(13.40, 0.664, i + 1), ring(13.56, 0.648, i + 0.5)], [(3, 1, 0), (3, 2, 1)])
    pile.done(g, "Shroud teeth", skin)
    k.outward(k.turned(g, "Nozzle seat", [(0, 0.664 * s), (0.001, 0.56 * s)], "Bolt35Seal", 60, at(13.415, 0, 0.14), False), Vector((-1, 0, 0)))
    f.nozzle(g, at, 0, 0.14, [(13.38, 0.640), (13.58, 0.605), (13.78, 0.520), (13.97, 0.405)], [(13.965, 0.390), (13.75, 0.400), (13.50, 0.390), (13.20, 0.420), (12.80, 0.470)], 15, "Bolt35Petal", "Bolt35Seal", teeth=0.13)
    return fore, rear, wings, planes, fins, parts


def cockpit(g, at, fore):
    f.tub(g, fore, SILL, 1.90, 4.62, [(1.90, 0.52), (2.35, 0.45), (2.55, 0.00), (3.75, 0.00), (3.95, 0.62), (4.62, 1.00)])
    f.dash(g, at, 2.56, 0.715, 0.62, 0.44, 0, 0.36, hud=False)
    with k.placed(g, at.local(2.56, 0, 0.715)):  # one wide screen, and a console to each side of the seat
        g.box("Display bezel", (-0.030, 0, -0.19), (0.018, 0.58, 0.27), "JetTub", 0.004)
        for y in (0.138, -0.138):
            g.box("Display", (-0.041, y, -0.19), (0.004, 0.262, 0.215), "JetScreen")
            g.box("Side console", (-0.56, 2.75 * y, -0.30), (1.10, 0.17, 0.22), "JetPanel", 0.02)
    f.seat(g, at, 3.32, 0.27, 0.36, helmet="Bolt35Helmet")
    g.box("Avionics deck", at(4.02, 0, 0.80), (0.42 * at.s, 0.56 * at.s, 0.16 * at.s), "JetTub", 0.008)
    g.box("Actuator", at(3.98, 0.10, 0.96), (0.30 * at.s, 0.10 * at.s, 0.20 * at.s), "JetPanel", 0.006)
    on, frame = fore.point, "Bolt35Frame"
    # The bow inside the windscreen, the cord that breaks the glass, and the pale frame the canopy sits in.
    seams(g, on, [[(lerp(2.80, 3.02, abs(t) / SILL), t) for t in (lerp(-SILL, SILL, i / 40) for i in range(41))]], 0.0125, frame, 0.0010, 0.03, "Canopy bow")
    seams(g, on, [[(d, 0) for d in span(2.86, 4.5, 0.1)]], 0.0016, "Bolt35Tape", 0.0008, 0.03, "Canopy cord")
    ds = span(1.875, 4.60, 0.09, 1.89, 1.91, 1.94, 1.98, 2.05, 4.55)
    wide = lambda d: SILL + min(0.7, 0.12 / max(0.05, (fore.flat(d, SILL + 1e-4) - fore.flat(d, SILL + 1)).length))
    for s in (1, -1):
        band(g, "Canopy frame", on, [(d, s * (SILL + 0.002)) for d in ds], [(d, s * wide(d)) for d in ds], "Bolt35Tape", 0.0009, 9, 2)
        seams(g, on, [[(d, s * wide(d)) for d in ds]], 0.0020, "Bolt35Seam", 0.0014)
        seams(g, on, [[(d, s * (SILL + 0.01)) for d in ds]], 0.0032, frame, 0.0014, 0.03, "Canopy seal")


def eots(g, at):
    """The faceted window of the targeting sensor under the nose, between pale frames."""
    top = [(1.20, 0, -0.44), (1.40, 0.30, -0.42), (1.86, 0.32, -0.44), (2.08, 0, -0.53), (1.86, -0.32, -0.44), (1.40, -0.30, -0.42)]
    low = [(1.33, 0, -0.560), (1.46, 0.165, -0.585), (1.72, 0.175, -0.622), (1.80, 0, -0.632), (1.72, -0.175, -0.622), (1.46, -0.165, -0.585)]
    top, low = [at(*p) for p in top], [at(*p) for p in low]
    n = len(top)
    solid = k.recalc(g.mesh("Sensor frame", top + low, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)] + [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))], "Bolt35Tape"))
    solid.data.update()
    middle = sum(top + low, Vector()) / (2 * n)
    faces = [[top[i], top[(i + 1) % n], low[(i + 1) % n], low[i]] for i in range(n)] + [low[:4], [low[3], *low[4:], low[0]]]
    for i, face in enumerate(faces):
        c = sum(face, Vector()) / 4
        way = (face[1] - face[0]).cross(face[2] - face[0]).normalized()
        way = way if way.dot(c - middle) > 0 else -way
        paint = "Bolt35Dark" if i in (2, 3) else "Bolt35Eots"
        pane = g.mesh("Sensor window", [c + (p - c) * 0.84 + way * 0.0008 for p in face], [(0, 1, 2, 3)], paint)
        k.outward(pane, way)


def back_marks(g, at, top):
    """The tape over the panel joints on the back, the refuelling slipway and the vents, as the photographs show them."""
    dark, seam, white = "Bolt35Dark", "Bolt35Seam", "Bolt35Fuel"
    spread = lambda surface, a, b: band(g, "Panels", surface, a, b, dark, 0.0013, 0.12, 10)
    for turn in (lambda p: p, mirror):
        # Behind the wing's front edge a ladder of panels from the spine to the wing root, and a shorter pair of combs ahead of it.
        spread(top, turn([(9.24, 0.50), (9.16, 0.88), (9.32, 1.34)]), turn([(11.62, 0.50), (11.80, 0.74), (11.72, 1.16)]))
        spread(top, turn([(9.46, 0.02), (9.40, 0.50)]), turn([(11.56, 0.02), (11.62, 0.50)]))
        spread(top, turn([(6.72, 0.52), (6.42, 1.10)]), turn([(8.62, 0.52), (8.40, 1.10)]))
        tape(g, top, turn([(7.05, 0.50), (11.70, 0.50)]), 0.085)
        tape(g, top, turn([(9.26, 1.34), (11.74, 1.16)]), 0.075)
        for path in (saw((9.34, 1.34), (9.14, 0.92), 3, 0.09) + saw((9.28, 0.86), (9.20, 0.50), 2, 0.08), saw((11.62, 0.52), (11.84, 0.80), 3, 0.07) + saw((11.86, 0.86), (11.72, 1.16), 3, 0.07),
                     saw((9.40, 0.48), (9.52, 0.00), 3, 0.08), saw((11.50, 0.00), (11.64, 0.48), 4, 0.07)):
            tape(g, top, turn(path), 0.055)
        for d in (9.86, 10.48, 11.12):
            tape(g, top, turn([(d - 0.06, 0.52), (d - 0.10, 0.82), (d + 0.02, 1.26)]), 0.055)
            tape(g, top, turn([(d + 0.08, 0.04), (d, 0.48)]), 0.050)
        for path in (saw((6.42, 1.10), (6.66, 0.52), 4, 0.09), saw((7.20, 1.10), (7.34, 0.52), 4, 0.08), saw((7.92, 1.10), (8.08, 0.52), 4, 0.08), saw((8.62, 0.52), (8.44, 1.10), 4, 0.08), [(6.42, 1.10), (8.44, 1.10)]):
            tape(g, top, turn(path), 0.055)
        tape(g, top, turn([(5.05, 0.02), (5.30, 0.30), *saw((5.34, 0.36), (4.92, 0.62), 3, -0.07)]), 0.055)
        # The slipway: white guide marks beside the ladder of lines that leads to the doors, and more behind them.
        band(g, "Guide mark", top, turn([(6.70, 0.32), (7.42, 0.19)]), turn([(6.66, 0.44), (7.40, 0.27)]), white, 0.0026, 0.06)
        band(g, "Guide mark", top, turn([(8.40, 0.02), (8.72, 0.02)]), turn([(8.40, 0.20), (8.44, 0.20)]), white, 0.0026, 0.06)
        seams(g, top, [turn([(7.44, 0.0), (7.50, 0.24), (8.20, 0.24), (8.34, 0.0)])], 0.0030, seam, 0.0028)
    seams(g, top, [[(7.44, 0), (8.34, 0)]], 0.0026, seam, 0.0028)
    band(g, "Slipway", top, [(6.72, -0.19), (7.40, -0.13)], [(6.72, 0.19), (7.40, 0.13)], white, 0.0026, 0.06, 6)
    for d in (6.90, 7.12):
        tape(g, top, [(d, -0.15), (d, 0.15)], 0.045, seam, 0.0036, every=0.03)
    band(g, "Beacon mark", top, [(6.34, -0.06), (6.50, -0.05)], [(6.34, 0.06), (6.50, 0.05)], white, 0.0026, 0.06)
    band(g, "Hexagon", top, [(9.86, -0.10), (10.02, -0.22), (10.34, -0.22), (10.46, -0.10)], [(9.86, 0.06), (10.02, 0.14), (10.34, 0.14), (10.46, 0.06)], white, 0.0030, 0.06, 5)
    band(g, "Hexagon", top, [(10.56, -0.06), (10.64, -0.13), (10.84, -0.13), (10.92, -0.06)], [(10.56, 0.02), (10.64, 0.08), (10.84, 0.08), (10.92, 0.02)], white, 0.0030, 0.06, 5)
    # Port: tape round the gun's fairing, its muzzle door and its vent. Starboard: the cooling air's outlets.
    tape(g, top, [(4.92, 1.36), (5.16, 1.16), (5.75, 1.08), (8.05, 1.06), (8.36, 1.28), (8.22, 1.52), (7.60, 1.58), (5.30, 1.54)], 0.055, closed=True)
    tape(g, top, [(5.72, 1.12), (5.84, 1.36), (5.72, 1.58)], 0.055)
    band(g, "Gun vent", top, [(7.30, 1.20), (7.72, 1.20)], [(7.30, 1.50), (7.72, 1.50)], "Bolt35Vent", 0.0020, 0.06, 6)
    seams(g, top, [[(7.30, 1.20), (7.72, 1.20), (7.72, 1.50), (7.30, 1.50), (7.30, 1.20)], [(5.90, 1.22), (7.10, 1.18), (7.10, 1.52), (5.90, 1.48)]], 0.0024, seam, 0.0028)
    tape(g, top, mirror([(5.30, 1.20), (7.35, 1.16), (7.60, 1.36), (7.35, 1.62), (5.30, 1.58)]), 0.055, closed=True)
    band(g, "Outlet", top, mirror([(5.50, 1.38), (5.62, 1.28), (5.88, 1.28)]), mirror([(5.50, 1.44), (5.62, 1.52), (5.88, 1.52)]), "JetBlack", 0.0020, 0.06, 4)
    band(g, "Outlet ramp", top, mirror([(5.92, 1.26), (6.38, 1.26)]), mirror([(5.92, 1.53), (6.38, 1.54)]), "Bolt35Vent", 0.0020, 0.06, 4)
    band(g, "Outlet", top, mirror([(6.42, 1.38), (6.52, 1.25), (7.02, 1.25), (7.12, 1.38)]), mirror([(6.42, 1.42), (6.52, 1.55), (7.02, 1.55), (7.12, 1.42)]), dark, 0.0018, 0.06, 4)
    for i in range(8):
        tape(g, top, mirror([(6.55 + 0.062 * i, 1.29), (6.52 + 0.062 * i, 1.40), (6.55 + 0.062 * i, 1.52)]), 0.026, "JetBlack", 0.0030, every=0.06)


def side_marks(g, at, hull, rear):
    """Tape, lettering and lights on the flanks."""
    seam, mark, dark = "Bolt35Seam", "Bolt35Mark", "Bolt35Dark"
    lip = lambda t, back, gap: rear_point(rear, LIP + back, t) + k.normal(lambda a, b, _: rear_point(rear, LIP + b, a) + Vector((0, 0, _)), t, back + 2e-3)[1] * gap
    for s in (1, -1):
        side = hull.side(s)
        # Each panel is a dark area between an upper and a lower edge with tape round it; the first two share one outline.
        for upper, lower in (([(3.22, 0.02), (3.36, 0.17), (3.60, 0.17), (3.76, 0.00)], [(3.22, 0.00), (3.34, -0.12), (3.66, -0.12), (3.76, -0.02)]),
                             ([(3.22, -0.28), (3.34, -0.14), (3.66, -0.14), (3.77, -0.29)], [(3.22, -0.30), (3.33, -0.41), (3.60, -0.42), (3.77, -0.31)]),
                             ([(1.66, -0.16), (1.76, -0.02), (2.06, 0.02), (2.17, -0.10)], [(1.66, -0.18), (1.78, -0.30), (2.02, -0.32), (2.17, -0.12)]),
                             ([(5.72, -0.28), (5.86, -0.12), (6.12, -0.12), (6.20, -0.28)], [(5.72, -0.29), (5.84, -0.44), (6.14, -0.44), (6.20, -0.30)]),
                             ([(6.26, -0.26), (6.34, -0.04), (6.80, -0.02), (6.90, -0.02), (7.34, 0.00), (7.52, -0.10)], [(6.26, -0.28), (6.34, -0.43), (6.80, -0.42), (6.90, -0.36), (7.36, -0.34), (7.52, -0.12)])):
            band(g, "Side panel", side, upper, lower, dark, 0.0008)
            if upper[0][0] != 3.22:
                tape(g, side, upper + lower[-2:0:-1], 0.045, closed=True)
        tape(g, side, [(3.22, 0.02), (3.36, 0.17), (3.60, 0.17), (3.76, 0.00), (3.66, -0.13), (3.77, -0.29), (3.60, -0.42), (3.33, -0.41), (3.22, -0.28), (3.34, -0.13)], 0.045, closed=True)
        fasteners(g, side, [(d, z) for d in (3.38, 3.50, 3.62) for z in (0.11, -0.36)] + [(d, z) for d in (6.5, 6.8, 7.1, 7.3) for z in (-0.08, -0.30)], 0.0014, mark)
        # The bay doors' upper edge along the trunk, and the joint of the radome.
        tape(g, side, [(5.86, -0.60), (5.98, -0.53), (8.05, -0.50), (9.90, -0.45)], 0.040)
        seams(g, side, [[(5.98, -0.53), (8.05, -0.50), (9.90, -0.45)], [(12.20, 0.10), (12.32, -0.20)]], 0.0022, seam, 0.0028)
        tape(g, side, [(1.38, 0.30), (1.42, 0.06), (1.36, -0.34)], 0.030)
        for a, b in ((CHINE, 6), (6, 9)):  # tape round the intake's lip
            n = 7
            ts = [lerp(a + 0.04, b - 0.04, i / n) for i in range(n + 1)]
            band(g, "Lip tape", lambda t, back, gap: (lambda p: Vector((p.x, s * p.y, p.z)))(lip(t, back, gap)), [(t, 0.006) for t in ts], [(t, 0.105) for t in ts], "Bolt35Tape", 0.0010, 9)
        f.strip(g, side, 4.90, 0.055, 5.26, 0.060, 0.010)
        f.strip(g, side, 5.44, 0.062, 5.80, 0.062, 0.010)
        k.insignia(g, hull.mark(5.36, -0.22, "side", s), 0.135 * at.s, mark, dark, gap=0.0012, bend=2)
        f.lettering(g, "RESCUE", hull.mark(4.00, 0.22, "side", s), 0.26 * at.s, mark)
        for tri in ([(3.79, 0.22), (3.85, 0.255), (3.85, 0.185)], [(3.70, 0.56), (3.90, 0.56), (3.80, 0.38)], [(3.95, -0.20), (4.09, -0.20), (4.02, -0.33)]):
            k.tile(g, "Warning mark", side, tri, mark, 0.0018, (0, s, 0), 2, 0.1)
        k.tile(g, "Warning mark", side, [(3.75, 0.535), (3.85, 0.535), (3.80, 0.44)], dark, 0.0024, (0, s, 0), 2, 0.1)
        tape(g, side, [(3.56, 0.56), (3.58, 0.26)], 0.016, mark, 0.0018)
        for d, z in ((2.62, 0.475), (2.60, 0.440)):  # the warning on the canopy's frame, too small to read
            tape(g, side, [(d, z), (d + 0.46, z + 0.012)], 0.012, mark, 0.0022)
        k.tile(g, "Side window", side, [(2.22, -0.04), (2.30, 0.00), (2.36, -0.05), (2.28, -0.10)], "Bolt35Eots", 0.0020, (0, s, 0), 2, 0.1)
        f.vane(g, side(1.50, -0.24), (0.002, s * 0.011, -0.003), 0.028, 0.0026, "Bolt35Tape")  # air data


def belly_marks(g, at, below):
    """The shut weapon bays with their toothed ends, the wheel doors and the panels round the tail."""
    seam, line, tint = "Bolt35Seam", "Bolt35Dark", "Bolt35Tape"
    for turn in (lambda p: p, mirror):
        teeth = saw((10.02, 1.42), (10.10, 0.38), 5, -0.17, 0.5)
        bay = [(6.05, 0.38), (5.88, 0.66), (6.04, 1.08), (6.28, 1.42), *teeth]
        tape(g, below, turn(bay), 0.055, closed=True)
        seams(g, below, [turn([*bay, bay[0]]), turn([(5.90, 0.68), (10.04, 0.68)])], 0.0036, seam, 0.0028)
        tape(g, below, turn([(5.96, 0.68), (10.00, 0.68)]), 0.045)
        fasteners(g, below, turn([(lerp(6.4, 9.9, i / 16), y) for i in range(17) for y in (0.46, 0.60, 0.77, 1.32)]), 0.0013, line, sides=4)
        # Main wheel doors, from the belly out to the bulge under the wing.
        wheel = [(9.05, 1.98), (9.28, 1.62), (10.24, 1.58), (10.52, 1.22), (11.05, 1.20), (11.58, 1.56), (11.76, 1.74), (11.10, 1.86), (10.60, 2.14), (9.42, 2.18)]
        tape(g, below, turn(wheel), 0.045, closed=True)
        seams(g, below, [turn([*wheel, wheel[0]]), turn([(10.24, 1.58), (10.60, 2.14)])], 0.0030, seam, 0.0028)
        for path in ([(7.70, 1.90), (7.86, 1.66), (8.70, 1.66), (9.05, 1.98)], [(10.52, 1.22), (10.42, 0.86), (10.60, 0.52)], [(11.05, 1.20), (11.30, 0.86), (12.10, 0.80), (12.26, 1.02), (12.90, 1.00)],
                     saw((12.10, 0.24), (12.20, 0.76), 4, 0.10), [(12.90, 1.00), (13.04, 1.30), (13.66, 1.34), (13.84, 1.12), (13.70, 0.86)], [(12.26, 1.02), (12.20, 1.46)]):
            seams(g, below, [turn(path)], 0.0024, seam)
        for d, y, paint in ((13.40, 1.12, "Bolt35Mark"), (12.55, 1.16, line), (11.90, 1.58, "Bolt35Mark"), (11.74, 1.60, line)):
            k.tile(g, "Lozenge", below, turn([(d - 0.10, y), (d, y + 0.06), (d + 0.10, y), (d, y - 0.06)]), paint, 0.0016, (0, 0, -1), 2, 0.1)
        k.tile(g, "Landing light", below, turn([(5.30, 0.98), (5.38, 1.05), (5.54, 1.05), (5.58, 0.97), (5.48, 0.90), (5.34, 0.90)]), "JetHud", 0.0016, (0, 0, -1), 2, 0.1)
        tape(g, below, turn([(5.24, 0.98), (5.36, 1.09), (5.56, 1.09), (5.63, 0.97), (5.50, 0.86), (5.32, 0.86)]), 0.030, closed=True)
    door = [(2.62, 0), (2.76, 0.20), (4.20, 0.22), (4.38, 0)]
    tape(g, below, door + mirror(door)[2:0:-1], 0.045, closed=True)
    tape(g, below, [(4.62, 0.34), (4.78, 0.20), (4.62, 0), (4.78, -0.20), (4.62, -0.34)], 0.045)
    seams(g, below, [door, mirror(door), [(2.62, 0), (4.38, 0)], [(3.3, -0.21), (3.3, 0.21)]], 0.0028, seam, 0.0028)
    seams(g, below, [[(10.95, 0.20), (12.3, 0.17)], [(10.95, -0.20), (12.3, -0.17)]], 0.0018, seam)


def surfaces(g, at, wings, planes, fins):
    """Wings and tail: the moving parts, pale edges, lettering and lights."""
    seam, mark, tint, dark = "Bolt35Seam", "Bolt35Mark", "Bolt35Tape", "Bolt35Dark"
    lead = lambda y: 7.87 + (y - 2.15) * 0.6661
    trail = lambda y: 11.615 + (5.22 - y) * 0.2560
    hinge = lambda y: lerp(8.38, 10.30, (y - 2.38) / 2.90)
    flap = lambda y: lerp(11.72, 11.02, (y - 1.83) / 2.93)
    for wing in wings:
        for face in (1, -1):
            on = wing.on(face)
            ys = [2.40, 5.20]
            # The leading-edge flap: a pale front, a dark middle and tape along its hinge.
            band(g, "Edge tape", on, [(lead(y) + 0.02, y) for y in ys], [(lerp(lead(y), hinge(y), 0.34), y) for y in ys], tint)
            band(g, "Flap", on, [(lerp(lead(y), hinge(y), 0.34), y) for y in ys], [(lerp(lead(y), hinge(y), 0.80), y) for y in ys], dark, 0.0009)
            band(g, "Edge tape", on, [(lerp(lead(y), hinge(y), 0.80), y) for y in ys], [(hinge(y) + 0.05, y) for y in ys], tint)
            seams(g, on, [[(lead(2.36) + 0.03, 2.36), (hinge(2.38), 2.38), (hinge(5.28), 5.28)]], 0.0036, seam, 0.0018)
            # The flaperon and the tape along the trailing edge.
            tape(g, on, shift([(hinge(5.24), 5.24), (trail(5.24), 5.24), (trail(1.95), 1.95)], -0.078), 0.13, gap=0.0012, every=0.15)
            seams(g, on, [[(trail(1.86) - 0.02, 1.86), (flap(1.83), 1.83), (flap(4.76), 4.76), (trail(4.76) - 0.02, 4.76)]], 0.0040, seam, 0.0018)
            tape(g, on, [(hinge(4.98) + 0.05, 4.98), (10.72, 4.90), (10.86, 5.02), (10.80, 5.16)], 0.05)
            fasteners(g, on, [(hinge(y) + 0.10, y) for y in (lerp(2.45, 5.2, i / 34) for i in range(35))] + [(flap(y) - 0.07, y) for y in (lerp(1.9, 4.7, i / 34) for i in range(35))], 0.0010, dark, sides=4)
            if face < 0:
                f.strip(g, on, 11.09, 3.25, 10.90, 4.06, 0.010)
            for y in (2.9, 3.7, 4.5):
                write = wing.write(lerp(lead(y), hinge(y), 0.90), y, face)
                k.tile(g, "Stencil", lambda a, b, gap, write=write: write(a, b, gap), [(-0.010, -0.0013), (0.010, -0.0013), (0.010, 0.0013), (-0.010, 0.0013)], mark, 0.0018, (0, 0, face), 1, 1)
        face = wing.sign
        k.insignia(g, wing.mark(10.50, 4.10, face), 0.215 * at.s, mark, dark, gap=0.0012)
        c = Vector(wing.at(5.315, 0.42, 1))
        f.lamp(g, c, 0.0065, "JetRed" if wing.sign > 0 else "JetGreen")
    for plane in planes:
        front = lambda y: 12.86 + (y - 1.69) * 0.651
        rear = lambda y: 15.49 - (y - 1.69) * 0.2487
        for face in (1, -1):
            on = plane.on(face)
            tape(g, on, shift([(front(1.80), 1.80), (front(3.60), 3.60), (rear(3.60), 3.60), (rear(1.00), 1.00)], -0.085), 0.13, gap=0.0018, every=0.08)
    # Each fin's outer face carries the code; both have a rudder and pale edges.
    front = lambda v: 11.46 + v * 0.8333
    rear = lambda v: 13.76 + v * 0.4750
    rudder = lambda v: lerp(13.38, 14.52, (v - 0.21) / 2.23)
    for fin in fins:
        for face in (1, -1):
            on = fin.on(face)
            tape(g, on, shift([(front(0.34), 0.34), (front(2.44), 2.44), (rear(2.44), 2.44), (rear(0.34), 0.34)], -0.088), 0.14, gap=0.0012, every=0.15)
            tape(g, on, [(rudder(0.32) - 0.05, 0.32), (rudder(2.30) - 0.05, 2.30)], 0.06, gap=0.0014)
            seams(g, on, [[(rear(0.21) - 0.02, 0.21), (rudder(0.21), 0.21), (rudder(2.40), 2.40)]], 0.0040, seam, 0.0018)
            for i in range(5):  # the panels round the foot
                d = 12.05 + 0.32 * i
                band(g, "Foot panel", on, [(d, 0.25), (d + 0.24, 0.25)], [(d + 0.05, 0.37), (d + 0.29, 0.37)], dark, 0.0010)
        out = -1
        f.strip(g, fin.on(out), 12.55, 0.88, 13.10, 1.54, 0.010)
        write = lambda d, v: fin.write(d, v, out)
        f.lettering(g, "SD", write(13.36, 1.36), 0.50 * at.s, mark, 0.0022)
        f.lettering(g, "AF", write(12.66, 0.70), 0.11 * at.s, mark, 0.0022, 1)
        f.lettering(g, "19", write(12.66, 0.59), 0.11 * at.s, mark, 0.0022, 1)
        f.lettering(g, "547", write(12.93, 0.645), 0.33 * at.s, mark, 0.0022)


def details(g, at, made):
    fore, rear, wings, planes, fins, parts = made
    hull = Cast(at, parts[:4])
    whole = Cast(at, parts)
    back_marks(g, at, hull.top)
    side_marks(g, at, hull, rear)
    belly_marks(g, at, whole.below)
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
    g.box("Belly aerial", whole.below(10.35, 0), (0.045, 0.012, 0.034), "Bolt35Dark", 0.005)
    f.lamp(g, whole.below(9.7, 0), 0.006, "JetRed", 1.4)


def f35(g):
    at = Frame(4.4, 7.85, 0.20)
    made = airframe(g, at)
    cockpit(g, at, made[0])
    details(g, at, made)
    f.paint_over(g, at, PALETTE["Bolt35Grey"], tone, {"Bolt35Grey"}, 0.13)
    k.quiet(g, 0.05)


EXHIBITS = {"f35": ("F-35A", f35)}
