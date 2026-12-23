"""The detailed X-BAT and V-BAT, undersides included, unarmed.

Shapes follow published dimensions and photographs. Every model is scaled so that its span suits the hangar: 1 unit is
3.24 m for the X-BAT and 1.24 m for the V-BAT.
"""

import math
from math import cos, pi, sin, tau

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

import fine_kit as k
from fine_kit import Hull, Pile, blade, fasteners, hatch, placed, seams, stencil, turned
from fine_reaper import disc_on
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    **k.PALETTE,
    "XCamoLight": "b1b6ba", "XCamoMid": "858d94", "XCamoDark": "666e76", "XBorder": "9a9fa4", "XBand": "3e4046", "XPanel": "4b4d55", "XStripe": "2e3036", "XFlap": "55565f",
    "XBelly": "5c6167", "XPatch": "17181b", "XSeam": "3b4046", "XGroove": "24272b", "XText": "c6ccce", "XInk": "2a2d32", "XPetal": "bdb5a8", "XRed": "a3202c", "XGreen": "1f8f68",
    "BatWhite": "c6cacc", "BatSkin": "c3c8ca", "BatSeam": "7d868c", "BatLine": "a3aaae", "BatInk": "5f686e",
    "BatCopper": "b56b4b", "BatHot": "7c4a38", "BatCast": "8d9092", "BatGloss": "0f1012", "BatCarbon": "1b1d20", "BatRed": "a3202c", "BatGreen": "1f8f68",
}
# Metalness, roughness and the weight of a clear coat, as in fine_reaper.
FINISH = {
    "XCamoLight": (1, 0.40, 0), "XCamoMid": (1, 0.40, 0), "XCamoDark": (1, 0.40, 0), "XBorder": (1, 0.40, 0), "XBand": (1, 0.30, 0), "XPanel": (1, 0.34, 0), "XStripe": (1, 0.38, 0),
    "XFlap": (1, 0.36, 0), "XBelly": (0.05, 0.36, 0.45), "XPetal": (1, 0.27, 0), "XRed": (0, 0.10, 1.0), "XGreen": (0, 0.10, 1.0),
    "BatSkin": (0.05, 0.38, 0.45), "BatCopper": (1, 0.13, 0), "BatHot": (1, 0.34, 0), "BatCast": (1, 0.42, 0),
    "BatGloss": (0, 0.12, 1.0), "BatCarbon": (0, 0.24, 0.8), "BatRed": (0, 0.10, 1.0), "BatGreen": (0, 0.10, 1.0),
}


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


# The X-BAT, measured from photographs of the first prototype. Lengths are in metres: `d` behind the nose, `y` to port and
# heights above the plane of its edges.
XM = 1 / 3.24  # units to a metre
X = lambda d: 1.215 - d * XM
X_TIP = (6.20, 5.944)
X_AFT = [X_TIP, (6.91, 5.65), (5.94, 2.38), (6.02, 2.05), (7.35, 0.62)]
X_COLLAR = [(7.24, 0.50), (7.17, 0.30), (7.15, 0.0)]
X_SPINE = smooth_rows([(1.90, 0.20, 1.20), (2.57, 0.430, 1.10), (3.40, 0.488, 0.86), (3.90, 0.500, 0.74), (4.60, 0.492, 0.62), (5.50, 0.488, 0.545), (6.40, 0.486, 0.500), (7.20, 0.486, 0.486)], 5)  # height and half width of the engine's tunnel
X_BAND = [(0, 0.36), (1.50, 1.825), (1.58, 2.168), (2.38, 3.003), (2.50, 2.968), (2.75, 3.228), (2.82, 3.222), (5.53, 6.049)]  # where the dark leading edge ends: (y, d)
X_PANEL = [(2.57, 0.375), (3.85, 0.400), (4.03, 0.220), (7.30, 0.220)]  # half width of the dark panel on the spine
x_hinge = lambda y: 5.42 + 0.2361 * (y - 2.47)


def x_height(d, y, side=1):
    """Height of the upper (1) or lower (-1) skin: a blunt leading edge, a thin wing, and the engine's round tunnel on top."""
    y = abs(y)
    s = max(0.0, (d * X_TIP[1] - y * X_TIP[0]) / math.hypot(*X_TIP))  # in from the leading edge, and in from the trailing edges
    r = min(math.dist((d, y), (lerp(a[0], b[0], t), lerp(a[1], b[1], t))) for a, b in zip(X_AFT, X_AFT[1:]) for t in [max(0.0, min(1.0, ((d - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / math.dist(a, b) ** 2))])
    out = (math.hypot(y, 0.3) - 0.3) / (math.hypot(X_TIP[1], 0.3) - 0.3)  # level across the middle
    if side < 0:
        return -lerp(0.140, 0.045, out) * (1 - math.exp(-s / 0.30)) ** 0.6 * (1 - math.exp(-r / 0.5))
    deck = lerp(0.405, 0.095, out**0.75) * (1 - math.exp(-s / 0.42)) ** 0.6 * (1 - math.exp(-r / 0.7))
    if d <= X_SPINE[0][0]:
        return deck
    high, wide = sample(X_SPINE, d)
    tunnel = high * math.sqrt(max(0, 1 - (y / wide) ** 2))
    fillet = 1e-6 + 0.14 * ease(tunnel / 0.15) * ease((d - X_SPINE[0][0]) / 0.5)
    return max(deck, tunnel) + max(0, fillet - abs(deck - tunnel)) ** 2 / (4 * fillet)


def x_normal(d, y, side=1):
    """The skin's normal. A `y` within a millimetre of the middle takes that side of the nose's ridge."""
    if abs(d * X_TIP[1] - abs(y) * X_TIP[0]) < 1e-3:  # the leading edge faces ahead
        return Vector((X_TIP[1], math.copysign(X_TIP[0], y) if y else 0, 0)).normalized()
    if d > 5.9 and x_height(d, y, side) < 0.004 and x_height(d, y, side) > -0.004:
        d -= 0.012
    e = 0.004
    if 0 < abs(y) < e:
        y = math.copysign(2 * e, y)
    slope = [(x_height(d + e * i, y + e * j, side) - x_height(d - e * i, y - e * j, side)) / (2 * e) for i, j in ((1, 0), (0, 1))]
    return side * Vector((slope[0], -slope[1], 1)).normalized()


def x_top(d, y, gap=0, side=1):
    p = Vector((X(d), y * XM, x_height(d, y, side) * XM))
    return p + x_normal(d, y, side) * gap if gap else p


def x_under(d, y, gap=0):
    return x_top(d, y, gap, -1)


def x_camouflage(d, y):
    """One of three greys for a square of the digital pattern."""
    i, j = math.floor(d / 0.055), math.floor(y / 0.085)
    v = noise.noise(Vector((i * 0.17, j * 0.105, 3.7))) + 0.6 * noise.noise(Vector((i * 0.41, j * 0.23, 9.1))) + 0.3 * noise.noise(Vector((i * 0.83, j * 0.61, 5.3)))
    return "XCamoLight" if v > 0.0 else "XCamoMid" if v > -0.34 else "XCamoDark"


def x_paint(d, y):
    """The paint at a point of the upper skin."""
    side, y = y, abs(y)
    edge = sample([(v, u) for v, u in X_BAND], y)[0]
    if d < edge or y > 5.53:
        return "XBand"
    if d > x_hinge(y) and y > 2.47 - 0.173 * (d - 5.42):
        return "XFlap"
    if d < edge + 0.05:
        return "XBorder"
    if d > X_PANEL[0][0] and y < sample(X_PANEL, d)[0]:
        return "XStripe" if d > 4.58 and y < 0.095 else "XPanel"
    if any(0 < d - a < 0.16 and abs(y - b) < (d - a) * c for a, b, c in ((0.77, 0, 1.0), (2.735, 2.07, 0.8))):
        return "XPatch"
    return x_camouflage(d, side)


def x_sheet(across, along, lines):
    """The half planform cut into squares `along` by `across` metres, and again along `lines`, as (points, faces) of (d, y)."""
    bm = bmesh.new()
    bm.faces.new([bm.verts.new((d, y, 0)) for d, y in [(0, 0), *X_AFT, *X_COLLAR]])

    def cut(a, b, near=None):
        faces = [f for f in bm.faces if near is None or all(min(a[i], b[i]) - near < f.calc_center_median()[i] < max(a[i], b[i]) + near for i in (0, 1))]
        geom = list({q for f in faces for q in (*f.verts, *f.edges)}) + faces
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=(*a, 0), plane_no=(b[1] - a[1], a[0] - b[0], 0))
    for i in range(1, math.ceil(5.944 / across)):
        cut((0, i * across), (1, i * across))
    for i in range(1, math.ceil(7.35 / along)):
        cut((i * along, 0), (i * along, 1))
    for s in (0.007, 0.022, 0.050, 0.090, 0.145):  # the round of the leading edge
        s *= math.hypot(*X_TIP) / X_TIP[1]
        cut((s, 0), (s + X_TIP[0], X_TIP[1]))
    for a, b in lines:
        cut(a, b, 0.07)
    bm.verts.index_update()
    found = [tuple(v.co[:2]) for v in bm.verts], [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return found


def x_skin(g, name, side, sheet, paint_at, keep=lambda d, y: True):
    """One face of the airframe from both halves of a sheet, each square in its own paint."""
    points, squares = sheet
    index, verts, faces, paints = {}, [], [], []

    def corner(d, y):
        key = (round(d, 5), round(y, 5) or (f * 1e-6 if d < 1.2 else 0))  # each side of the nose's ridge keeps its own shading
        if key not in index:
            index[key] = len(verts)
            verts.append(key)
        return index[key]
    for f in (1, -1):
        for square in squares:
            ring = [points[i] for i in square]
            d, y = (sum(p[i] for p in ring) / len(ring) for i in (0, 1))
            if keep(d, f * y):
                area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(ring, ring[1:] + ring[:1]))
                face = [corner(p[0], f * p[1]) for p in ring]
                faces.append(face if (area < 0) == (f * side > 0) else face[::-1])
                paints.append(paint_at(d, f * y))
    kinds = sorted(set(paints))
    obj = g.mesh(name, [x_top(d, y, 0, side) for d, y in verts], faces, kinds[0], True)
    for paint in kinds[1:]:
        obj.data.materials.append(g.materials[paint])
    for f, paint in zip(obj.data.polygons, paints):
        f.material_index = kinds.index(paint)
    obj.data.normals_split_custom_set_from_vertices([x_normal(d, y, side) for d, y in verts])
    return obj


def x_airframe(g):
    segments = lambda path: list(zip(path, path[1:]))
    edge = [(d, y) for y, d in X_BAND]
    lines = segments(edge) + segments([(d + 0.05, y) for d, y in edge]) + [((x_hinge(2.47), 2.47), (x_hinge(5.53), 5.53)), ((5.42, 2.47), (5.94, 2.38)), ((5.9, 5.53), (6.9, 5.53))]
    lines += [((2.57, 0), (2.57, 0.375)), *segments(X_PANEL), ((4.58, 0), (4.58, 0.095)), ((4.58, 0.095), (7.2, 0.095))]
    lines += [((0.93, 0), (0.93, 0.16)), ((0.77, 0), (0.93, 0.16)), ((2.895, 1.942), (2.895, 2.198)), ((2.735, 2.07), (2.895, 2.198)), ((2.735, 2.07), (2.895, 1.942))]
    lines += [((2.0, 0.0425 * i), (7.2, 0.0425 * i)) for i in range(1, 15, 2)]
    x_skin(g, "Upper skin", 1, x_sheet(0.085, 0.055, lines), x_paint)
    x_skin(g, "Lower skin", -1, x_sheet(0.170, 0.165, []), lambda d, y: "XBand" if d < abs(y) * X_TIP[0] / X_TIP[1] + 0.20 else "XBelly", lambda d, y: d < 6.55 or abs(y) > 0.47)

    top, seam, groove = x_top, "XSeam", "XGroove"
    both = lambda path: [[(d, f * y) for d, y in path] for f in (1, -1)]
    mirrored = lambda half: [*half, *((d, -y) for d, y in reversed(half) if y)]
    bend = lambda path, n=6: [(p.x, p.y) for p in k.curve([(*q, 0) for q in path], n)]
    # Joints: the nose, the hatch behind it, the panel on the spine, the wings and the moving surfaces.
    seams(g, top, [bend([(1.23, 0.93), (1.33, 0.60), (1.39, 0.25), (1.40, 0), (1.39, -0.25), (1.33, -0.60), (1.23, -0.93)])], 0.0022, groove)
    fasteners(g, top, [(d + 0.035, y) for d, y in bend([(1.23, 0.90), (1.33, 0.60), (1.40, 0), (1.33, -0.60), (1.23, -0.90)], 6)], 0.0013, seam)
    lid = k.rounded(1.95, 2.55, -0.77, 0.77, 0.36, 6)
    seams(g, top, [lid], 0.0036, groove)
    seams(g, top, [[(lerp(2.25, d, 0.955), y * 0.972) for d, y in lid]], 0.0016, "XCamoLight", 0.0016)
    fasteners(g, top, [(lerp(2.25, d, 0.90), y * 0.945) for d, y in k.rounded(1.95, 2.55, -0.77, 0.77, 0.36, 3)] + [(d, y) for d in (1.985, 2.515) for y in [0.085 * i for i in range(-5, 6)]], 0.0016, groove)
    panel = [(2.57, 0), (2.57, 0.375), (3.85, 0.400), (4.03, 0.220), (7.13, 0.220)]
    seams(g, top, [mirrored(panel)[::-1]], 0.0026, groove)
    seams(g, top, [[(3.38, -0.385), (3.38, 0.385)], [(4.03, -0.22), (4.03, 0.22)], [(5.60, -0.22), (5.60, 0.22)]], 0.0020, groove)
    fasteners(g, top, [(d, f * (sample(X_PANEL, d)[0] - 0.032)) for d in [2.64 + 0.145 * i for i in range(31)] for f in (1, -1)] + [(2.61, 0.10 * i) for i in range(-3, 4)], 0.0015, groove)
    wing = [(2.55, 1.76), (3.20, 1.80), (4.20, 1.88), (5.20, 1.96), (6.00, 2.045)]
    for f in (1, -1):
        m = lambda path, f=f: [(d, f * y) for d, y in path]
        seams(g, top, [m(wing)], 0.0032, groove)
        seams(g, top, [m([(d, y - 0.075) for d, y in wing])], 0.0014, seam)
        fasteners(g, top, m([(lerp(2.62, 5.90, i / 44), sample(wing, lerp(2.62, 5.90, i / 44))[0] + dy) for i in range(45) for dy in (0.036, -0.038)]), 0.0014, seam)
        seams(g, top, [m([(x_hinge(2.47), 2.47), (x_hinge(5.53), 5.53)]), m([(5.42, 2.47), (5.93, 2.385)]), m([(x_hinge(5.53), 5.53), (6.86, 5.53)])], 0.0042, groove)
        seams(g, top, [m([(x_hinge(3.62), 3.62), (6.29, 3.60)])], 0.0024, groove)
        fasteners(g, top, m([(x_hinge(y) - 0.045, y) for y in [2.55 + 0.098 * i for i in range(31)]]), 0.0014, seam)
        for y in (2.41, 0.93, 4.10, 5.0):  # joints across the leading edge
            a = y * X_TIP[0] / X_TIP[1]
            seams(g, top, [m([(a + 0.006, y), (sample([(v, u) for v, u in X_BAND], y)[0], y)])], 0.0020, "XBorder" if y in (0.93, 2.41) else groove, 0.0010)
        fasteners(g, top, m([(y * X_TIP[0] / X_TIP[1] + 0.20, y) for y in [0.28 + 0.30 * i for i in range(17)]]), 0.0014, groove)
        pill = k.rounded(3.92, 4.28, 1.27, 1.42, 0.5, 6)  # access panels
        seams(g, top, [m(pill)], 0.0024, groove)
        fasteners(g, top, m([(3.965, 1.345), (4.235, 1.345)]), 0.0024, groove)
        port = [(5.86 + 0.095 * cos(i * tau / 32), 1.10 + 0.095 * sin(i * tau / 32)) for i in range(33)]
        seams(g, top, [m(port)], 0.0026, groove)
        seams(g, top, [m([(5.86 + 0.055 * cos(i * tau / 24), 1.10 + 0.055 * sin(i * tau / 24)) for i in range(25)])], 0.0012, seam)
        seams(g, top, [m([(5.52, 0.80), (6.10, 0.80), (6.10, 1.00)]), m([(6.62, 0.52), (6.86, 1.13)]), m([(6.66, 0.51), (6.90, 1.09)])], 0.0018, groove)
        fasteners(g, top, m([(lerp(6.64, 6.88, i / 7) + dd, lerp(0.52, 1.11, i / 7)) for i in range(1, 7) for dd in (-0.055, 0.055)]), 0.0017, groove)
        fasteners(g, top, m([(5.05 + 0.055 * i, 1.52 + 0.012 * i) for i in range(7)] + [(4.62 + 0.09 * i, 1.62) for i in range(3)]), 0.0013, groove)
        seams(g, top, [m([(2.05, 1.18), (2.38, 1.20)]), m([(3.02, 1.30), (3.30, 1.26), (3.34, 1.12)])], 0.0016, seam)
        for d, y in ((3.12, 2.55), (1.56, 0.30)):  # small round ports
            disc_on(g, top, d, f * y, [(seam, -0.001, 0.0010, 0.0060, 0.0058), ("MissileBlack", 0.0010, 0.0013, 0.0036, 0.0036)])
        # The blister beside the engine, on its flange, with the slot in its front.
        at = Vector((4.98, 0.735))
        c, n = x_top(at.x, f * at.y), x_normal(at.x, f * at.y)
        blister = lambda q: [(at.x - 0.60 * q * cos(t) * cos(0.165) + 0.205 * q * sin(t) * sin(0.165), f * (at.y + 0.60 * q * cos(t) * sin(0.165) + 0.205 * q * sin(t) * cos(0.165))) for t in (i * tau / 48 for i in range(49))]  # its front stands out from the spine
        k.tile(g, "Blister flange", top, blister(1.0)[:-1], "XCamoMid", 0.0012, (0, 0, 1), 4, 0.08)
        seams(g, top, [blister(1.0)], 0.0030, groove, 0.0018)
        fasteners(g, top, blister(0.93)[::4], 0.0015, groove, 0.0024)
        ahead = Vector((cos(0.165), f * sin(0.165), 0))
        ahead = (ahead - n * ahead.dot(n)).normalized()
        frame = Matrix((ahead, n.cross(ahead), n)).transposed().to_4x4()
        frame.translation = c - n * 0.012
        with placed(g, frame):
            dome = Hull(g, "Blister", [(0.170 * t, 0.0520 * q, 0.0500 * q, 0.02 * q, 0, 0.92, 1) for t, q in ((-1.0, 0.05), (-0.85, 0.32), (-0.55, 0.68), (-0.15, 0.94), (0.25, 1.0), (0.60, 0.84), (0.82, 0.60), (0.94, 0.36), (1.0, 0.06))], "XCamoLight", 5, 48)
            face = dome.face(1)
            k.tile(g, "Blister slot", face, [(0.118 + 0.022 * cos(i * tau / 20), 0.0085 * sin(i * tau / 20)) for i in range(20)], "MissileBlack", 0.0010, (0, 0, 1), 4)
            seams(g, face, [[(0.118 + 0.024 * cos(i * tau / 24), 0.0105 * sin(i * tau / 24)) for i in range(25)]], 0.0022, "XCamoMid", 0.0016)
        # Position lights on the tips, static wicks and the elevons' fairings below.
        k.tile(g, "Tip light", top, [(6.16, f * 5.66), (6.28, f * 5.80), (6.42, f * 5.76), (6.30, f * 5.62)], "XRed" if f > 0 else "XGreen", 0.0014, (0, 0, 1), 3, 0.1)
        for y in (3.05, 3.40, 3.95, 4.35, 4.75, 5.15):
            c = x_top(5.94 + (y - 2.38) * 0.2966 - 0.004, f * y)
            g.tube("Static wick", c, c + Vector((-0.036, 0, 0)), 0.0011, "XPatch", 0.0006, 6)
        seams(g, x_under, [m([(x_hinge(2.47), 2.47), (x_hinge(5.53), 5.53)]), m([(5.42, 2.47), (5.93, 2.385)]), m([(x_hinge(5.53), 5.53), (6.86, 5.53)]), m([(x_hinge(3.62), 3.62), (6.29, 3.60)])], 0.0040, groove)
        seams(g, x_under, [m(wing[1:])], 0.0028, seam)
        fasteners(g, x_under, m([(x_hinge(y) - 0.045, y) for y in [2.55 + 0.098 * i for i in range(31)]]), 0.0015, seam)
        for y in (2.85, 3.95, 4.95):
            c = x_under(x_hinge(y), f * y)
            Hull(g, "Elevon actuator", [(c.x + 0.095 * t, 0.0135 * r, 0.0135 * r, 0.0150 * r, c.z, 1, 1) for t, r in ((-1.0, 0.1), (-0.6, 0.7), (0.0, 1.0), (0.5, 0.85), (0.85, 0.45), (1.0, 0.08))], "XBelly", 3, 20, c.y)
    # Two round vents in the spine, louvred under a crossed guard.
    for d in (3.82, 4.31):
        r = 0.158
        ring = lambda q: [(d + r * q * cos(i * tau / 48), r * q * sin(i * tau / 48)) for i in range(49)]
        k.tile(g, "Vent", top, ring(1.0)[:-1], "MissileBlack", 0.0010, (0, 0, 1), 4, 0.05)
        seams(g, top, [ring(1.03)], 0.0040, "XBand", 0.0024)
        for q in (-0.72, -0.48, -0.24, 0.0, 0.24, 0.48, 0.72):
            w = r * math.sqrt(1 - q * q) * 0.97
            seams(g, top, [[(d + q * r, -w), (d + q * r, w)]], 0.0036, "GearSteel", 0.0022, 0.02, "Vent slats")
        seams(g, top, [[(d - r * 0.97, 0), (d + r * 0.97, 0)]], 0.0050, "BrightSteel", 0.0030, 0.02, "Vent guard")
        fasteners(g, top, ring(1.17)[:-1:6], 0.0017, groove)
    # Lettering, read with the nose up. Each entry gives its middle, its direction to the right and its width.
    for text, d, y, (rd, ry), wide, paint in (
        ("X", 2.76, 0, (0, -1), 0.150, "XText"), ("B", 2.99, 0, (0, -1), 0.125, "XText"), ("A", 3.23, 0, (0, -1), 0.155, "XText"), ("T", 3.52, 0, (0, -1), 0.135, "XText"),
        ("HIVEMIND", 6.42, -1.23, (-1.33, -1.43), 1.02, "XInk"), ("Powered by", 6.35, -0.86, (-1.33, -1.43), 0.36, "XInk"), ("Shield AI", 5.55, -4.35, (0.2361, -1), 1.05, "XInk"),
    ):
        size = math.hypot(rd, ry)
        rd, ry = rd / size, ry / size
        k.outward(k.letters(g, text, wide, lambda a, b: top(d + a * rd + b * ry, y + a * ry - b * rd, 0.0014), paint), Vector((0, 0, 1)))


# The belly: x, half width at the wing, half width at the bottom, depth and how round the section is.
X_KEEL = smooth_rows([(-0.992, 0.1500, 0.1000, 0.1500, 1.0), (-0.880, 0.1640, 0.1150, 0.1720, 0.85), (-0.720, 0.2150, 0.1700, 0.2200, 0.35), (-0.520, 0.3200, 0.2500, 0.2620, 0.0), (-0.200, 0.4250, 0.3350, 0.2800, 0.0), (0.120, 0.4500, 0.3550, 0.2800, 0.0), (0.450, 0.4150, 0.3350, 0.2620, 0.0), (0.700, 0.3550, 0.3050, 0.2250, 0.0), (0.880, 0.3200, 0.2920, 0.1830, 0.0), (1.014, 0.3050, 0.2880, 0.1500, 0.0)], 6)
x_rake = lambda x, y: x - 1.043 * abs(y) * ease((x - 0.25) / 0.764)  # the keel's front runs parallel to the leading edges


def x_ring(x):
    """The keel's section at x from its port edge, round the bottom to its starboard edge."""
    a, b, deep, round_ = sample(X_KEEL, x)
    corner = 0.034
    half = [(lerp(a, b, t * 0.94), -t * (deep - corner)) for t in (0, 0.25, 0.5, 0.75)]
    half += [(b - corner * (1 - cos(t)), -(deep - corner) - corner * sin(t)) for t in (0.1, 0.5, 0.9, 1.25, pi / 2)]
    half += [((b - corner) * q, -deep) for q in (0.75, 0.5, 0.25, 0)]
    n = len(half) - 1
    half = [(lerp(y, a * cos(i / n * pi / 2), round_), lerp(z, -deep * sin(i / n * pi / 2), round_)) for i, (y, z) in enumerate(half)]
    ring = half + [(-y, z) for y, z in reversed(half[:-1])]
    return [Vector((x_rake(x, y), y, z - 0.010 * (1 - round_))) for y, z in ring]


def x_belly(g):
    seam, groove = "XSeam", "XGroove"
    xs = [lerp(-0.992, 1.014, i / 60) for i in range(61)]
    rows = [x_ring(x) for x in xs]
    m = len(rows[0])
    keel = g.mesh("Keel", [p for row in rows for p in row], [(j * m + i, j * m + i + 1, (j + 1) * m + i + 1, (j + 1) * m + i) for j in range(len(xs) - 1) for i in range(m - 1)], "XBelly", True)
    k.crisp(k.outward(keel, Vector((0, 0, -1))), 40)

    def side(x, t, gap, f=1):  # the keel's flank: t from the wing (0) down to the corner (1)
        a, b, deep, _ = sample(X_KEEL, x)
        y = f * (lerp(a, b, t * 0.94) + gap)
        return (x_rake(x, y), y, -0.010 - t * (deep - 0.034))

    bottom = lambda x, y, gap=0: (x_rake(x, y), y, -0.010 - sample(X_KEEL, x)[2] - gap)
    wide = lambda x: sample(X_KEEL, x)[1] - 0.040
    for f in (1, -1):
        flank = lambda x, t, gap, f=f: side(x, t, gap, f)
        seams(g, flank, [[(x, 0.16), (x, 0.99)] for x in (0.80, 0.42, 0.04, -0.34)] + [[(-0.46, 0.55), (0.92, 0.55)]], 0.0022, groove)
        for x0, x1, t0, t1 in ((0.50, 0.70, 0.62, 0.92), (0.12, 0.32, 0.24, 0.48), (-0.26, -0.06, 0.62, 0.92)):
            hatch(g, flank, x0, x1, t0, t1, groove, groove, (5, 3), 0.12, r=0.0017)
        stencil(g, flank, "X-BAT", 0.23, 0.77, 0.20, "XText", True, -1 / 0.246, f > 0, 0.0016)
        fasteners(g, flank, [(lerp(-0.44, 0.90, i / 46), 0.58) for i in range(47)], 0.0015, seam)
        k.louvres(g, flank, 0.86, 0.94, 0.66, 0.90, 8, "XPatch", 0.0042)
        for x in (0.800, -0.430):  # the lugs the launch cradle holds
            c = Vector(bottom(x, f * 0.175, 0))
            g.box("Cradle lug", c - Vector((0, 0, 0.005)), (0.046, 0.030, 0.014), "BrightSteel", 0.003)
            g.torus("Cradle eye", c - Vector((0, 0, 0.017)), (0, 1, 0), 0.0085, 0.0034, "SpunMetal", 28, 10)
    seams(g, bottom, [[(x, -wide(x)), (x, 0), (x, wide(x))] for x in (0.88, 0.79, -0.46, -0.62)], 0.0026, groove)
    for x0, x1 in ((0.48, 0.66), (0.18, 0.42), (-0.10, 0.12), (-0.36, -0.16), (-0.60, -0.48)):
        hatch(g, bottom, x0, x1, -0.054, 0.054, groove, groove, (6, 4), 0.12, r=0.0017)
    blade(g, 0.835, 0.0, bottom(0.835, 0)[2], 0.034, 0.040, "XPatch", 0.5, False)
    blade(g, -0.560, 0.085, bottom(-0.560, 0)[2], 0.032, 0.034, "XPatch", 0.5, False)
    # Weapon bays, shut: two doors each, with toothed ends, a joint down the middle, hinge covers and a row of bolts.
    x0, x1 = -0.40, 0.72
    for f in (1, -1):
        y0, y1 = 0.078, 0.262
        middle = (y0 + y1) / 2
        ends = [lerp(y0, y1, i / 8) for i in range(9)]
        rear, fore = ([(x + s * 0.026 * (i % 2), f * y) for i, y in enumerate(ends)] for x, s in ((x0, 1), (x1, -1)))
        seams(g, bottom, [rear, fore, [rear[0], fore[0]], [rear[-1], fore[-1]], [rear[4], fore[4]]], 0.0042, groove)
        for y, s in ((y0, 1), (y1, -1)):
            fasteners(g, bottom, [(lerp(x0 + 0.05, x1 - 0.05, i / 34), f * (y + s * 0.013)) for i in range(35)], 0.0016, seam)
            for i in range(5):
                c = Vector(bottom(lerp(x0 + 0.11, x1 - 0.11, i / 4), f * y))
                g.ball("Hinge cover", c, (0.030, 0.0055, 0.0045), "XBelly", 16, 8)
        fasteners(g, bottom, [(lerp(x0 + 0.05, x1 - 0.05, i / 34), f * (middle + dy)) for i in range(35) for dy in (-0.011, 0.011)], 0.0015, seam)

    # The intake under the nose: a thin metal lip, and a dark duct that narrows on its way to the engine.
    duct = []
    for x, q, roof in ((1.014, 0.985, 0.012), (0.985, 0.955, 0.030), (0.90, 0.90, 0.034), (0.78, 0.80, 0.036), (0.62, 0.62, 0.040), (0.46, 0.45, 0.044)):
        ring = x_ring(max(0.80, x))
        c = Vector((0, 0, -0.085))
        duct.append([Vector((x_rake(x, p.y), p.y * q, min(-roof, c.z + (p.z - c.z) * lerp(q, 1, 0.35)))) for p in ring])
    k.bore(g, "Intake duct", duct, "Soot")
    k.outward(g.mesh("Intake back", duct[-1], [tuple(range(m))], "MissileBlack"), Vector((1, 0, 0)))
    g.line("Intake lip", [p + Vector((0.001, 0, 0)) for p in rows[-1]], 0.0036, "XBand", 10)


def x_nozzle(g):
    """The vectoring nozzle: a ring of bare petals in two hinged rows round the darker ones inside, with the burner beyond."""
    count, half = 15, tau / 15 / 2
    ring = lambda name, rows, paint, n=90: k.crisp(k.recalc(g.loft(name, [[(x, r * cos(i * tau / n), r * sin(i * tau / n)) for i in range(n)] for x, r in rows], paint, False)), 30)
    ring("Collar", [(-0.930, 0.1490), (-0.9935, 0.1492), (-0.9945, 0.1475), (-0.990, 0.1450), (-0.930, 0.1440)], "XBand")
    ring("Nozzle gap", [(-0.940, 0.1445), (-0.975, 0.1440), (-0.976, 0.1300)], "MissileBlack")
    ring("Nozzle ring", [(-0.950, 0.1330), (-0.996, 0.1360), (-1.004, 0.1385), (-1.014, 0.1385), (-1.018, 0.1365), (-1.018, 0.1300)], "BrightSteel")

    def petals(name, rows, paint, width, lift=0.0, thick=0.0022, turn=0.0):
        pile = Pile()
        for i in range(count):
            a = i * tau / count + turn
            across = (-1, -0.94, -0.5, 0, 0.5, 0.94, 1)
            outer = [[(x, (r + lift - 0.0018 * (abs(t) == 1)) * cos(a + half * width * t), (r + lift - 0.0018 * (abs(t) == 1)) * sin(a + half * width * t)) for t in across] for x, r in rows]
            inner = [[(x, (r + lift - thick - 0.0018) * cos(a + half * width * t), (r + lift - thick - 0.0018) * sin(a + half * width * t)) for t in across] for x, r in rows]
            w = 2 * len(across)
            loops = [o + n[::-1] for o, n in zip(outer, inner)]
            faces = [(j * w + p, (j + 1) * w + p, (j + 1) * w + (p + 1) % w, j * w + (p + 1) % w) for j in range(len(rows) - 1) for p in range(w)]
            pile.add([p for loop in loops for p in loop], [*faces, tuple(range(w)), tuple(range(w * len(rows) - 1, w * (len(rows) - 1) - 1, -1))])
        return k.crisp(k.recalc(pile.done(g, name, paint, True)), 30)
    petals("Outer petals", [(-1.016, 0.1370), (-1.040, 0.1388), (-1.070, 0.1384), (-1.094, 0.1366)], "XPetal", 0.95)
    petals("Outer petals", [(-1.099, 0.1362), (-1.130, 0.1330), (-1.175, 0.1270), (-1.2290, 0.1180)], "XPetal", 0.93)
    petals("Petal seals", [(-1.030, 0.1375), (-1.095, 0.1350), (-1.170, 0.1262), (-1.2235, 0.1172)], "HotMetal", 0.40, -0.0024, turn=half)
    for i in range(count):
        a = i * tau / count
        out, way = Vector((0, cos(a), sin(a))), Vector((0, -sin(a), cos(a)))
        turn = Matrix((Vector((1, 0, 0)), way, out)).transposed().to_4x4()
        g.box("Petal hinge", Vector((-1.0965, 0, 0)) + out * 0.1378, (0.013, 0.020, 0.0048), "BrightSteel", 0.0012, turn)
        g.tube("Hinge pin", Vector((-1.0965, 0, 0)) + out * 0.1398 - way * 0.0125, Vector((-1.0965, 0, 0)) + out * 0.1398 + way * 0.0125, 0.0018, "GearSteel", n=8)
        for s in (0.55, -0.55):
            b = a + half * s
            g.tube("Petal stiffener", (-1.108, 0.1360 * cos(b), 0.1360 * sin(b)), (-1.212, 0.1212 * cos(b), 0.1212 * sin(b)), 0.0014, "XPetal", n=6)
        if i % 5 == 1:  # the three rams that steer it
            c = a + half
            g.tube("Steering ram", (-1.002, 0.1405 * cos(c), 0.1405 * sin(c)), (-1.052, 0.1430 * cos(c), 0.1430 * sin(c)), 0.0052, "GearBlack", n=16)
            g.tube("Steering rod", (-1.050, 0.1430 * cos(c), 0.1430 * sin(c)), (-1.100, 0.1395 * cos(c), 0.1395 * sin(c)), 0.0030, "PolishedMetal", n=14)
    # Inside: the liner's petals, the flame holder and the turbine.
    inside = [(-1.2270, 0.1130), (-1.170, 0.1085), (-1.100, 0.0985), (-1.040, 0.0900), (-0.985, 0.0960), (-0.880, 0.1060)]
    petals("Inner petals", inside, "Liner", 0.985, 0.0, 0.0012)
    k.bore(g, "Nozzle liner", [[(x, (r + 0.0015) * cos(i * tau / 60), (r + 0.0015) * sin(i * tau / 60)) for i in range(60)] for x, r in inside], "Burnt")
    g.torus("Nozzle lip", (-1.2275, 0, 0), (1, 0, 0), 0.1150, 0.0024, "HotMetal", 90, 8)
    for r in (0.030, 0.056, 0.082):
        g.torus("Flame holder", (-0.90, 0, 0), (1, 0, 0), r, 0.0042, "Burnt", 48, 8)
    for i in range(12):
        a = i * tau / 12
        g.tube("Flame-holder spoke", (-0.895, 0.022 * cos(a), 0.022 * sin(a)), (-0.895, 0.100 * cos(a), 0.100 * sin(a)), 0.0030, "Burnt", n=8)
    k.outward(turned(g, "Turbine face", [(-0.882, 0.107), (-0.880, 0.0005)], "MissileBlack", 48, caps=False), Vector((-1, 0, 0)))
    turned(g, "Tail cone", [(-0.880, 0.036), (-0.94, 0.022), (-0.985, 0.002)], "HotMetal", 32)


def xbat(g):
    x_airframe(g)
    x_belly(g)
    x_nozzle(g)
    k.quiet(g, 0.065)


# The V-BAT, in units measured from square photographs of its top and side: x ahead of the wing, z above the body's middle.
# How far the body's sides swell: into the payload shoulders ahead, and under the wing's root aft.
BAT_SHOULDER = smooth_rows([(0.205, 0.0), (0.240, 0.012), (0.288, 0.036), (0.400, 0.041), (0.515, 0.043), (0.555, 0.020), (0.590, 0.0)], 5)
BAT_ROOT = smooth_rows([(-0.665, 0.0), (-0.590, 0.034), (-0.480, 0.046), (-0.330, 0.046), (-0.250, 0.030), (-0.150, 0.0)], 5)


class BatBody(Hull):
    """A soft-cornered box whose upper half swells into the payload shoulders and flares out to meet the wing. Its angles
    are directions seen from the middle, which spreads the skin's corners evenly over the flat sides."""

    def swell(self, x, z):
        wide = sample(BAT_SHOULDER, x)[0] if 0.205 < x < 0.59 else 0
        root = sample(BAT_ROOT, x)[0] if -0.665 < x < -0.15 else 0
        return 1 + (wide * ease((z + 0.014) / 0.030) + root * ease((z - 0.004) / 0.074) ** 1.6) / sample(self.rows, x)[0]

    def point(self, x, a, gap=0):
        e = sample(self.rows, x)[4]
        power = lambda v: math.copysign(abs(v) ** (1 / e), v)
        x, y, z = super().point(x, math.atan2(power(sin(a)), power(cos(a))), gap)
        return (x, y * self.swell(x, z), z)

    def flank(self, side):
        straight = super().flank(side)

        def at(x, up, gap):
            x, y, z = straight(x, up, gap)
            return (x, y * self.swell(x, z), z)
        return at

    def face(self, up):
        def at(x, y, gap):
            row = sample(self.rows, x)
            a = math.acos(min(1, abs(y) / (row[0] * self.swell(x, up * 0.07))) ** (1 / row[4]))
            return (x, y, super(BatBody, self).point(x, up * a)[2] + up * gap)
        return at


def pipe(g, name, points, paint, n=28, steps=5, caps=True):
    """A bent tube through points of (x, y, z, radius)."""
    path = k.curve(points, steps)
    rings, right = [], None
    for i, p in enumerate(path):
        way = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).to_3d().normalized()
        right = (right - way * right.dot(way)).normalized() if right else way.orthogonal().normalized()
        up = way.cross(right)
        rings.append([p.to_3d() + p.w * (right * cos(tau * j / n) + up * sin(tau * j / n)) for j in range(n)])
    return g.loft(name, rings, paint, caps)


def teardrop(g, name, x0, x1, y, z, wide, high, paint, n=28):
    """A blister, blunt ahead at x1 and drawn out to a point behind."""
    return Hull(g, name, [(lerp(x0, x1, t), wide * q, high * q, high * q, z, 1, 1) for t, q in ((0, 0.03), (0.12, 0.17), (0.35, 0.50), (0.60, 0.84), (0.80, 1.0), (0.92, 0.86), (0.98, 0.50), (1.0, 0.10))], paint, 4, n, y)


def grille(g, on, f, x0, x1, z0, z1, n, bar=False):
    """A dark opening behind slats, in a raised frame with a screw in each corner."""
    frame = k.rounded(x0, x1, z0, z1, 0.10)
    k.tile(g, "Grille well", on, frame[:-1], "MissileBlack", 0.0006, (0, f, 0))
    k.louvres(g, lambda u, v, gap: on(v, u, gap), z0 + 0.004, z1 - 0.004, x0 + 0.004, x1 - 0.004, n, "BatSkin", 0.0040)
    seams(g, on, [frame] + ([[((x0 + x1) / 2, z0), ((x0 + x1) / 2, z1)]] if bar else []), 0.0042, "BatSkin", 0.0040, name="Grille frame")
    fasteners(g, on, [(x, z) for x in (x0 + 0.001, x1 - 0.001) for z in (z0 + 0.001, z1 - 0.001)], 0.0024, "MissileBlack", 0.0046, 8)


def bat_nose(g):
    """The camera pod: a blunt face, a deep chin with the faceted window in it, and a bright joint ring behind."""
    skin, seam = "BatSkin", "BatSeam"
    pod = Hull(g, "Nose pod", [
        (0.7405, 0.0735, 0.0765, 0.0770, 0, 0.60, 0.60), (0.780, 0.0800, 0.0825, 0.0840, 0, 0.60, 0.62), (0.820, 0.0845, 0.0870, 0.0905, 0, 0.60, 0.64), (0.895, 0.0855, 0.0885, 0.0935, 0, 0.60, 0.68),
        (0.938, 0.0840, 0.0870, 0.0850, 0, 0.61, 0.74), (0.965, 0.0800, 0.0850, 0.0660, 0, 0.62, 0.80), (0.982, 0.0750, 0.0830, 0.0480, 0, 0.64, 0.86), (0.9900, 0.0712, 0.0803, 0.0370, 0, 0.66, 0.89), (0.9950, 0.0670, 0.0765, 0.0310, 0, 0.68, 0.91)], skin, 4, 80)
    on = pod.point
    # One skin from the joint to the slightly domed face.
    g.parts.remove(pod.obj)
    bpy.data.objects.remove(pod.obj, do_unlink=True)
    rings = [[Vector(on(r[0], i * tau / 80)) for i in range(80)] for r in pod.rows]
    rings += [[Vector((x, p.y * q, p.z * q)) for p in rings[-1]] for x, q in ((0.9973, 0.968), (0.9992, 0.915), (1.0008, 0.83), (1.0020, 0.68), (1.0027, 0.45), (1.0030, 0.20), (1.0030, 0.02))]
    g.loft("Nose pod", rings, skin).data.polygons[-1].use_smooth = True
    k.recalc(g.loft("Nose joint", [[(x, r * 0.985 * p.y, r * p.z) for p in (Vector(on(0.7405, i * tau / 64)) for i in range(64))] for x, r in ((0.7405, 0.97), (0.7400, 0.992), (0.7375, 0.992), (0.7370, 0.97))], "PolishedMetal", False))
    k.recalc(g.loft("Nose joint gap", [[(x, 0.94 * p.y, 0.94 * p.z) for p in (Vector(on(0.7405, i * tau / 64)) for i in range(64))] for x in (0.7420, 0.7340)], "MissileBlack", False))
    seams(g, on, [[(0.839, lerp(-0.42, 0.42, i / 16) + s) for i in range(17)] for s in (0, pi)] + [[(x, a) for x in (0.839, 0.870, 0.900, 0.925)] for a in (0.42, pi - 0.42, -0.42, pi + 0.42)], 0.0014, "BatLine")
    # The window under the chin, in three panes between bars.
    down = k.DOWN
    panes = [0.957, 0.916, 0.873, 0.828]
    for i, (x1, x0) in enumerate(zip(panes, panes[1:])):
        k.tile(g, "Chin window", on, [(x1, down - 0.60), (x1, down + 0.60), (x0, down + 0.60), (x0, down - 0.60)], ("MtsGlass", "MtsViolet", "MtsGlass")[i], 0.0024, (0.2, 0, -1), 5, 0.05)
    bars = [[(x, lerp(down - 0.60, down + 0.60, i / 24)) for i in range(25)] for x in panes]
    seams(g, on, [*bars, *([(x, down + s * 0.60) for x in panes] for s in (1, -1))], 0.0046, skin, 0.0038, name="Window frame")
    for s in (1, -1):
        fasteners(g, on, [(lerp(0.950, 0.832, i / 6), down + s * 0.70) for i in range(7)], 0.0016, "Bolt")
    for f in (1, -1):
        at = pod.flank(f)
        # Two slots with a camera behind each, and a small round sensor ahead of them.
        for z0, z1, lean in ((0.004, 0.0215, 0.005), (-0.0155, -0.002, -0.004)):
            slot = [(0.957, lerp(z0, z1, 0.18)), (0.953, z0), (0.929, z0 + min(0, lean)), (0.927, lerp(z0, z1, 0.5)), (0.929, z1 + max(0, lean)), (0.953, z1), (0.957, lerp(z0, z1, 0.82))]
            k.tile(g, "Camera slot", at, slot, "MissileBlack", 0.0008, (0, f, 0), 4)
            seams(g, at, [[*slot, slot[0]]], 0.0022, skin, 0.0022)
            c, n = k.normal(at, 0.934, (z0 + z1) / 2)
            g.ball("Camera lens", c - n * 0.001, (0.0050, 0.0030, 0.0050), "MtsGlass", 18, 10)
        disc_on(g, at, 0.968, 0.005, [(skin, -0.001, 0.0022, 0.0062, 0.0056), ("MissileBlack", 0.0022, 0.0026, 0.0040, 0.0038), ("MtsGlass", 0.0026, 0.0030, 0.0030, 0.0020)])
        k.tile(g, "Lift mark", at, [(0.849, 0.046), (0.849, 0.054), (0.8455, 0.046)], "BatSeam", 0.0010, (0, f, 0), 2)
    c, n = k.normal(on, 0.795, down)
    g.tube("Drain", c - n * 0.001, c + n * 0.004, 0.0038, "BrightSteel", 0.0026, 12)
    seams(g, on, [[(0.742, lerp(0, tau, i / 64)) for i in range(65)]], 0.0016, seam)
    return pod


def bat_body(g):
    skin, seam = "BatSkin", "BatSeam"
    hull = BatBody(g, "Body", [
        (-0.6800, 0.0700, 0.0740, 0.0740, 0, 0.42, 0.42), (-0.6700, 0.0745, 0.0785, 0.0785, 0, 0.42, 0.42), (-0.6000, 0.0780, 0.0815, 0.0815, 0, 0.42, 0.42), (-0.3000, 0.0790, 0.0820, 0.0820, 0, 0.42, 0.42),
        (0.1370, 0.0790, 0.0820, 0.0820, 0, 0.42, 0.42), (0.2400, 0.0775, 0.0820, 0.0820, 0, 0.42, 0.42), (0.4000, 0.0740, 0.0800, 0.0805, 0, 0.44, 0.44), (0.5600, 0.0705, 0.0760, 0.0780, 0, 0.50, 0.50), (0.7300, 0.0710, 0.0755, 0.0765, 0, 0.56, 0.56), (0.7365, 0.0700, 0.0745, 0.0755, 0, 0.58, 0.58)], skin, 9, 96)
    on, down = hull.point, k.DOWN
    whole = lambda x, n=80: [(x, i * tau / n) for i in range(n + 1)]
    seams(g, on, [whole(0.137)], 0.0018, "BatSeam")
    seams(g, on, [whole(-0.612)], 0.0012, "BatLine")
    # The raised cover over the payload bay, bevelled all round, and the teardrop aerial behind it.
    plan = lambda q: k.rounded(0.286 + q, 0.507 - q, -0.1000 + q, 0.1000 - q, 0.12, 4)[:-1]
    cover = g.loft("Payload cover", [[(x, y, z) for x, y in plan(q)] for z, q in ((0.0600, 0), (0.0815, 0), (0.0835, 0.0012), (0.0955, 0.0130), (0.0972, 0.0165))], skin)
    k.crisp(k.recalc(cover), 25)
    lid = lambda x, y, gap: (x, y, 0.0832 + gap)
    fasteners(g, lid, [(x, y) for x in (0.2905, 0.5025) for y in (-0.088, -0.045, 0, 0.045, 0.088)] + [(x, f * 0.0955) for x in (0.330, 0.375, 0.420, 0.465) for f in (1, -1)], 0.0022, "MissileBlack", 0.0010, 8)
    back = hull.face(1)
    fasteners(g, back, [(0.519, y) for y in (-0.055, 0.055)] + [(x, y) for x in (0.257, 0.193) for y in (-0.043, 0.043)], 0.0022, "MissileBlack", 0.0010, 8)
    teardrop(g, "Satellite aerial", 0.135, 0.258, 0, 0.0800, 0.0270, 0.0190, skin, 40)
    disc_on(g, back, 0.067, 0, [("BrightSteel", -0.001, 0.0012, 0.0085, 0.0082), ("MissileBlack", 0.0012, 0.0016, 0.0068, 0.0066)])
    fasteners(g, back, [(0.036 - 0.011 * i, 0) for i in range(3)] + [(x, y) for x in (-0.012, -0.030) for y in (-0.022, 0.022)], 0.0013, seam)
    # The black filler on its back: a flange, a bolted ring and a bright cap.
    disc_on(g, back, -0.120, 0, [("MissileBlack", -0.002, 0.0030, 0.0315, 0.0305), ("GearBlack", 0.0030, 0.0062, 0.0265, 0.0250), ("BrightSteel", 0.0062, 0.0078, 0.0135, 0.0128), ("MissileBlack", 0.0078, 0.0082, 0.0062, 0.0060)])
    c = Vector(back(-0.120, 0, 0.0064))
    for i in range(8):
        a = i * tau / 8
        g.tube("Filler bolt", c + Vector((0.0198 * cos(a), 0.0198 * sin(a), -0.001)), c + Vector((0.0198 * cos(a), 0.0198 * sin(a), 0.0014)), 0.0023, "BrightSteel", n=6)

    for f in (1, -1):
        at = hull.flank(f)
        grille(g, at, f, 0.464, 0.510, 0.009, 0.048, 4)
        grille(g, at, f, 0.184, 0.296, -0.0590, -0.0075, 5, True)
        # A camera in a blister that looks out ahead, and a smaller blister behind it.
        for x0, x1, z, high, out in ((0.414, 0.507, -0.029, 0.0260, 0.0240), (0.305, 0.362, -0.029, 0.0165, 0.0130)):
            y = at((x0 + x1) / 2 + 0.01, z, 0)[1]
            teardrop(g, "Camera blister", x0, x1, y, z, out, high, skin, 40)
            flange = [(lerp(x0 - 0.004, x1 + 0.004, 0.5 + 0.5 * cos(i * tau / 40)), z + (high + 0.003) * sin(i * tau / 40) * (1 - 0.35 * (1 - cos(i * tau / 40)) / 2)) for i in range(41)]
            seams(g, at, [flange], 0.0016, "BatLine")
        y = at(0.49, -0.029, 0)[1]
        c, way = Vector((0.4890, y + f * 0.0190, -0.029)), Vector((0.62, f * 0.78, 0)).normalized()
        for paint, a, b, r0, r1 in ((skin, -0.012, 0.0045, 0.0135, 0.0120), ("MissileBlack", 0.0046, 0.0050, 0.0100, 0.0098), ("MtsGlass", 0.0050, 0.0068, 0.0080, 0.0030)):
            g.tube("Blister camera", c + way * a, c + way * b, r0, paint, r1, 28)
        fasteners(g, at, [(0.440, -0.0105), (0.440, -0.0475), (0.3575, -0.029), (0.3100, -0.029)], 0.0021, "MissileBlack", 0.0060, 8)
        for z in (-0.001, -0.037):
            disc_on(g, at, 0.068, z, [("BrightSteel", -0.001, 0.0012, 0.0106, 0.0100), ("MissileBlack", 0.0012, 0.0022, 0.0086, 0.0080)])
        fasteners(g, at, [(x, -0.001) for x in (0.112, 0.103, 0.036, 0.026)] + [(x, -0.040) for x in (0.099, 0.037)], 0.0014, "MissileBlack", 0.0010, 8)
        for x, z in ((0.148, -0.001), (0.727, -0.001), (-0.004, -0.001), (-0.026, -0.001), (-0.573, 0.0132), (-0.595, 0.0132)):
            disc_on(g, at, x, z, [("BatSeam", -0.001, 0.0008, 0.0044, 0.0042), ("MissileBlack", 0.0008, 0.0011, 0.0022, 0.0022)])
        stencil(g, at, "V-BAT", -0.030, 0.0400, 0.110, "BatInk", True, 1.0, f > 0, 0.0012)
        stencil(g, at, "SHIELD AI", 0.640, -0.0010, 0.066, "BatInk", True, 1.0, f > 0, 0.0012)

    # Below: the open scoop, the blade aerial, a hatch, the altimeter and drains.
    scoop = Hull(g, "Cooling scoop", [(0.345, 0.004, 0.004, 0.002, -0.080, 0.7, 0.7), (0.375, 0.018, 0.006, 0.009, -0.080, 0.6, 0.6), (0.420, 0.027, 0.008, 0.021, -0.080, 0.55, 0.55), (0.462, 0.030, 0.008, 0.030, -0.080, 0.5, 0.5)], skin, 6, 40)
    mouth = [Vector(scoop.point(0.462, a)) for a in (pi + (i + 0.5) * pi / 20 for i in range(20))]
    middle = sum(mouth, Vector()) / 20
    k.outward(g.mesh("Scoop mouth", [middle + (p - middle) * 0.86 + Vector((0.0006, 0, 0)) for p in mouth], [tuple(range(20))], "MissileBlack"), Vector((1, 0, 0)))
    g.wing([(0.078, 0.3275, 0.038, 0, 0.013), (0.150, 0.3265, 0.037, 0, 0.0115), (0.164, 0.3250, 0.034, 0, 0.009), (0.1705, 0.3200, 0.024, 0, 0.004)], skin, -1, "Blade aerial", None, True)
    under = hull.face(-1)
    hatch(g, under, -0.060, 0.060, -0.045, 0.045, "BatLine", "Bolt", (4, 3), 0.10, 0.0016, r=0.0015)
    hatch(g, under, 0.590, 0.690, -0.036, 0.036, "BatLine", "Bolt", (4, 3), 0.10, 0.0016, r=0.0015)
    for y in (-0.014, 0.014):
        disc_on(g, under, -0.200, y, [("GearBlack", -0.001, 0.0040, 0.0100, 0.0095), ("MtsGlass", 0.0040, 0.0052, 0.0070, 0.0040)])
    k.tile(g, "Landing camera window", under, [(0.232, -0.020), (0.268, -0.020), (0.268, 0.020), (0.232, 0.020)], "MtsGlass", 0.0010, (0, 0, -1), 3)
    seams(g, under, [[(0.232, -0.020), (0.268, -0.020), (0.268, 0.020), (0.232, 0.020), (0.232, -0.020)]], 0.0026, skin, 0.0018)
    for i in range(4):
        disc_on(g, under, -0.300 - 0.020 * i, 0.030, [("BrightSteel", -0.001, 0.0030, 0.0030, 0.0026)])

    # The air box on the wing's back, open ahead, with its joint, louvres and two caps.
    box = Hull(g, "Air box", [(-0.690, 0.034, 0.046, 0.01, 0.086, 0.40, 1), (-0.675, 0.038, 0.0505, 0.01, 0.086, 0.36, 1), (-0.600, 0.046, 0.0530, 0.01, 0.086, 0.34, 1), (-0.515, 0.051, 0.0525, 0.01, 0.086, 0.34, 1), (-0.450, 0.0515, 0.0450, 0.01, 0.086, 0.36, 1), (-0.395, 0.0490, 0.0320, 0.01, 0.086, 0.40, 1), (-0.388, 0.0475, 0.0295, 0.01, 0.086, 0.42, 1)], skin, 6, 64)
    seams(g, box.point, [[(-0.588, lerp(0.03, pi - 0.03, i / 32)) for i in range(33)]], 0.0022, "MissileBlack")
    mouth = [box.point(-0.388, lerp(0.06, pi - 0.06, i / 24)) for i in range(25)]
    middle = Vector((-0.388, 0, 0.099))
    shape = lambda q, x: [middle + (Vector(p) - middle) * q + Vector((x, 0, 0)) for p in mouth]
    k.outward(g.mesh("Air box mouth", shape(0.84, 0.0012), [tuple(range(25))], "MissileBlack"), Vector((1, 0, 0)))
    g.line("Air box lip", shape(0.93, 0.0004), 0.0030, skin, 8)
    for f in (1, -1):
        k.louvres(g, lambda u, v, gap, f=f: box.flank(f)(v, u, gap), 0.024, 0.040, -0.571, -0.492, 3, skin, 0.0022)
    fasteners(g, box.point, [(x, a) for x in (-0.598, -0.578) for a in (0.5, 1.0, pi - 1.0, pi - 0.5)] + [(-0.665, 0.9), (-0.665, pi - 0.9)], 0.0017, "Bolt")
    crown = box.face(1)
    disc_on(g, crown, -0.654, 0.017, [("BatSeam", -0.001, 0.0016, 0.0100, 0.0098), ("BrightSteel", 0.0016, 0.0024, 0.0060, 0.0056), ("MissileBlack", 0.0024, 0.0027, 0.0026, 0.0026)])
    disc_on(g, crown, -0.612, -0.024, [("BatSeam", -0.001, 0.0014, 0.0070, 0.0068), ("BrightSteel", 0.0014, 0.0020, 0.0040, 0.0036)])
    return hull


def bat_wings(g):
    skin, seam = "BatSkin", "BatSeam"
    edge = lambda y: (lerp(-0.2805, -0.3150, y / 1.5), lerp(-0.5770, -0.4600, y / 1.5))  # leading and trailing edge
    root = [(0.0, -0.198, -0.625, 0.0750, 0.0360), (0.030, -0.198, -0.625, 0.0750, 0.0360), (0.075, -0.2130, -0.612, 0.0765, 0.0395), (0.105, -0.2390, -0.597, 0.0778, 0.0405), (0.135, -0.2640, -0.583, 0.0784, 0.0395), (0.170, -0.2800, -0.5700, 0.0785, 0.0380)]
    rows = [(y, a, a - b, z, t) for y, a, b, z, t in root]
    rows += [(y, edge(y)[0], edge(y)[0] - edge(y)[1], 0.0785, lerp(0.0370, 0.0195, y / 1.5)) for y in (0.20, 0.50, 1.00, 1.45, 1.49)]
    rows = smooth_rows(rows[:7], 5) + rows[7:] + [(1.502, -0.3165, 0.142, 0.0785, 0.0150), (1.508, -0.3210, 0.133, 0.0785, 0.0090)]
    for f in (1, -1):
        w = g.wing(rows, skin, f, "Wing", None, borders=[0.25 + 0.05 * i for i in range(25)])
        k.open_root(w)
        k.joints(g, w, "BatLine", seam, moving=[(0.158, 0.944, 0.780), (0.948, 1.415, 0.780)], ribs=[(0.30, 0.03, 0.78), (0.62, 0.03, 0.78), (0.944, 0.03, 0.78), (1.24, 0.03, 0.78)], rivets=[(0.17, 1.40, 0.745, 42)], width=0.0013)
        for y in (0.215, 0.545, 0.880, 1.010, 1.350):  # flaperon hinges, below
            c = Vector(w.at(y, 0.775, -1, 0.0))
            g.box("Hinge", c + Vector((0, 0, -0.0022)), (0.026, 0.0065, 0.0060), "BrightSteel", 0.0012)
            g.tube("Hinge pin", c + Vector((0, -0.005, -0.0045)), c + Vector((0, 0.005, -0.0045)), 0.0020, "Bolt", n=8)
        for y in (0.420, 1.160):  # servos: a hatch, a horn and its rod, below
            under = lambda y_, u, gap: w.at(y_, u, -1, gap)
            hatch(g, under, y - 0.038, y + 0.038, 0.40, 0.64, "BatLine", "Bolt", (3, 3), 0.12, 0.0016, r=0.0015)
            a, b = Vector(w.at(y, 0.62, -1, 0.010)), Vector(w.at(y, 0.865, -1, 0.014))
            g.tube("Servo rod", a, b, 0.0019, "BrightSteel", n=10)
            for p, u in ((a, 0.62), (b, 0.865)):
                g.box("Servo horn", (p + Vector(w.at(y, u, -1, 0))) / 2, (0.010, 0.0030, 0.016), "GearBlack", 0.0010)
                g.ball("Rod end", p, (0.0036, 0.0036, 0.0036), "BrightSteel", 12, 8)
        k.wing_text(g, w, "SHIELD AI" if f > 0 else "V-BAT", 0.92, 0.40, 0.230 if f > 0 else 0.170, "BatInk", gap=0.0012)

        # The winglet, which starts a little below the wing, with its hatch and the light at its foot.
        out = f * 1.507
        fin = g.wing([(0.0460, -0.4040, 0.0560, out, 0.0060), (0.0500, -0.4010, 0.0595, out, 0.0100), (0.0750, -0.3660, 0.0955, out, 0.0150), (0.0830, -0.3170, 0.1450, out, 0.0165), (0.1500, -0.3455, 0.1155, out, 0.0135), (0.2560, -0.3910, 0.0700, out, 0.0090), (0.2640, -0.3960, 0.0635, out, 0.0062), (0.2670, -0.4030, 0.0530, out, 0.0030)], skin, 1, "Winglet", None, True)
        front = lambda z: sample(fin.rows, z)[:2]
        on = lambda x, z, gap: fin.at(z, (front(z)[0] - x) / front(z)[1], f, gap)
        inner = lambda x, z, gap: fin.at(z, (front(z)[0] - x) / front(z)[1], -f, gap)
        for face in (on, inner):
            panel = k.rounded(-0.4085, -0.3650, 0.124, 0.188, 0.22)
            seams(g, face, [panel], 0.0013, seam)
        fasteners(g, on, [(-0.372, 0.180), (-0.4015, 0.160), (-0.372, 0.131)], 0.0014, "MissileBlack", 0.0010, 8)
        fasteners(g, on, [(-0.344, 0.0820), (-0.406, 0.0790)], 0.0036, "MissileBlack", 0.0008, 12)
        c = Vector(on(-0.381, 0.1035, 0.0))
        g.ball("Light base", c, (0.0290, 0.0060, 0.0085), "BatSeam", 32, 12)
        g.ball("Navigation light", c + Vector((0, f * 0.0030, 0)), (0.0245, 0.0090, 0.0062), "BatRed" if f > 0 else "BatGreen", 32, 14)
        g.tube("Tip aerial", (-0.386, out, 0.050), (-0.386, out, 0.012), 0.0010, "MissileBlack", 0.0007, 8)
        if f < 0:  # to starboard: a short pod on the leading edge, and the long air-data probe outboard of it
            c = Vector(w.at(0.513, 0, 1, 0))
            teardrop(g, "Leading-edge pod", c.x - 0.110, c.x + 0.045, c.y, c.z + 0.002, 0.0150, 0.0165, skin, 32)
            c = Vector(w.at(0.820, 0, 1, 0))
            pipe(g, "Air-data probe", [(c.x - 0.070, c.y, c.z - 0.016, 0.0070), (c.x - 0.010, c.y, c.z - 0.014, 0.0068), (c.x + 0.080, c.y, c.z - 0.014, 0.0052), (c.x + 0.170, c.y, c.z - 0.014, 0.0040), (c.x + 0.250, c.y, c.z - 0.014, 0.0022)], skin, 16)
            g.tube("Probe tip", (c.x + 0.246, c.y, c.z - 0.014), (c.x + 0.272, c.y, c.z - 0.014), 0.0021, "PolishedMetal", 0.0012, 12)


def bat_engine(g):
    """The heavy-fuel twin, bare behind the body: shrouded cylinders to each side, the alternator on top, and copper pipes."""
    dark, bright = "GearBlack", "BrightSteel"
    k.crisp(g.box("Firewall", (-0.688, 0, -0.006), (0.014, 0.148, 0.196), dark, 0.006))
    for y in (-0.046, 0.046):
        for z in (-0.052, 0.050):
            g.tube("Engine mount", (-0.692, y, z), (-0.716, y * 0.92, z * 0.92), 0.0125, "SpunMetal", 0.0115, 24)
            g.tube("Mount rubber", (-0.715, y * 0.92, z * 0.92), (-0.727, y * 0.9, z * 0.9), 0.0145, "MissileBlack", n=24)
            g.tube("Mount bolt", (-0.727, y * 0.9, z * 0.9), (-0.735, y * 0.88, z * 0.88), 0.0062, bright, n=6)
    x0 = -0.778
    lathe = lambda name, profile, paint, n=48: k.crisp(k.recalc(g.loft(name, [[(x0 + r * cos(i * tau / n), r * sin(i * tau / n), z) for i in range(n)] for z, r in profile], paint)), 30)
    lathe("Crankcase", [(-0.052, 0.030), (-0.050, 0.041), (0.030, 0.043), (0.034, 0.036), (0.070, 0.034), (0.074, 0.030), (0.100, 0.030)], "BatCast", 40)
    for z in (-0.030, 0.0, 0.022):
        g.torus("Case rib", (x0, 0, z), (0, 0, 1), 0.0425, 0.0024, "BatCast", 40, 8)
    # The alternator: a spun drum with a dark, slotted top.
    lathe("Alternator", [(0.098, 0.050), (0.0995, 0.062), (0.102, 0.0645), (0.136, 0.0645), (0.138, 0.0660), (0.1425, 0.0660), (0.1440, 0.0645)], "SpunMetal", 72)
    lathe("Alternator top", [(0.1435, 0.0640), (0.1478, 0.0625), (0.1484, 0.0600), (0.1484, 0.0170), (0.1462, 0.0160)], dark, 72)
    lathe("Alternator boss", [(0.1440, 0.0150), (0.1512, 0.0140), (0.1520, 0.0120)], bright, 24)
    for i in range(36):
        a = i * tau / 36
        out = Vector((cos(a), sin(a), 0))
        g.box("Alternator tooth", Vector((x0, 0, 0.1400)) + out * 0.0665, (0.0036, 0.0030, 0.0050), bright, rotation=Matrix.Rotation(a, 4, "Z"))
        if i % 3 == 0:
            g.tube("Alternator slot", Vector((x0, 0, 0.1487)) + out * 0.026, Vector((x0, 0, 0.1487)) + out * 0.052, 0.0026, "SpunMetal", n=6)
    for f in (1, -1):
        # Each cylinder in its glossy cooling shroud, its fins showing at the root.
        with placed(g, Matrix.Translation((x0, 0, 0.001)) @ Matrix.Rotation(f * pi / 2, 4, "Z")):
            Hull(g, "Cylinder shroud", [(0.052, 0.049, 0.030, 0.030, 0, 0.62, 0.62), (0.058, 0.057, 0.036, 0.036, 0, 0.62, 0.62), (0.110, 0.060, 0.0375, 0.0375, 0, 0.64, 0.64), (0.155, 0.055, 0.0345, 0.0345, 0, 0.70, 0.70), (0.176, 0.043, 0.0270, 0.0270, 0, 0.78, 0.78), (0.1835, 0.029, 0.0180, 0.0180, 0, 0.86, 0.86), (0.1880, 0.002, 0.0015, 0.0015, 0, 1, 1)], "BatGloss", 6, 48)
            for i in range(3):
                Hull(g, "Cylinder fin", [(0.0345 + 0.0060 * i, 0.044, 0.030, 0.030, 0, 0.7, 0.7), (0.0368 + 0.0060 * i, 0.044, 0.030, 0.030, 0, 0.7, 0.7)], "BrightSteel", 1, 36)
            Hull(g, "Shroud band", [(0.1290, 0.0588, 0.0372, 0.0372, 0, 0.66, 0.66), (0.1340, 0.0586, 0.0370, 0.0370, 0, 0.67, 0.67)], "SpunMetal", 1, 48)
        c = Vector((x0 + 0.018, f * 0.150, 0.0355))
        g.tube("Spark plug boss", c - Vector((0, 0, 0.006)), c + Vector((0, 0, 0.003)), 0.0115, "BatGloss", 0.0100, 20)
        g.tube("Spark plug", c + Vector((0, 0, 0.003)), c + Vector((0.004, 0, 0.014)), 0.0062, bright, 0.0050, 6)
        g.tube("Plug cap", c + Vector((0.003, 0, 0.012)), c + Vector((0.013, 0, 0.026)), 0.0072, dark, 0.0060, 16)
        plug = Vector((-0.6475, f * 0.0785, 0.016))
        for i, end in enumerate((c + Vector((0.013, 0, 0.026)), Vector((x0 + 0.050, f * 0.120, 0.020)), Vector((x0 + 0.045, f * 0.098, -0.012)))):
            z = 0.009 - 0.009 * i
            g.line("Engine lead", k.curve([plug + Vector((0.0, f * 0.004, z)), plug + Vector((-0.018, f * 0.018, z + 0.008)), (plug + end) / 2 + Vector((0, f * 0.016, 0.012)), end], 7), 0.0032, "MissileBlack", 10)
        g.box("Lead socket", plug + Vector((0.002, f * 0.001, 0)), (0.026, 0.008, 0.032), "SpunMetal", 0.0020)
        g.box("Lead plug", plug + Vector((0.0, f * 0.006, 0)), (0.016, 0.010, 0.026), dark, 0.0020)
        # The carburettor over each cylinder: a die-cast body with its throat, bowl, screws and linkage.
        c = Vector((-0.758, f * 0.074, 0.058))
        k.crisp(g.box("Carburettor", c, (0.036, 0.034, 0.026), "SpunMetal", 0.0050))
        g.tube("Carburettor throat", c + Vector((0, f * 0.012, 0.002)), c + Vector((0, f * 0.034, 0.002)), 0.0135, bright, 0.0150, 28)
        g.tube("Carburettor bore", c + Vector((0, f * 0.0335, 0.002)), c + Vector((0, f * 0.0346, 0.002)), 0.0115, "MissileBlack", n=28)
        g.tube("Carburettor bowl", c + Vector((-0.004, 0, 0.010)), c + Vector((-0.004, 0, 0.022)), 0.0125, "SpunMetal", 0.0115, 24)
        g.tube("Bowl cap", c + Vector((-0.004, 0, 0.022)), c + Vector((-0.004, 0, 0.026)), 0.0060, bright, n=6)
        g.tube("Intake stub", c + Vector((-0.006, f * 0.006, -0.010)), c + Vector((-0.010, f * 0.012, -0.028)), 0.0100, "BatCast", 0.0110, 20)
        for dx, dy in ((0.013, 0.011), (-0.013, 0.011), (0.013, -0.011), (-0.013, -0.011)):
            g.tube("Carburettor screw", c + Vector((dx, dy, 0.012)), c + Vector((dx, dy, 0.0155)), 0.0026, "Bolt", n=6)
        arm = c + Vector((0.021, f * 0.008, 0.004))
        g.tube("Throttle spindle", c + Vector((0.016, f * 0.008, 0.004)), arm + Vector((0.004, 0, 0)), 0.0036, bright, n=12)
        g.line("Throttle link", [arm, arm + Vector((0.002, 0, 0.018)), Vector((-0.724, f * 0.030, 0.086))], 0.0017, bright, 8)
        g.line("Fuel line", k.curve([c + Vector((-0.004, -f * 0.010, 0.020)), c + Vector((0.020, -f * 0.024, 0.026)), Vector((-0.704, f * 0.034, 0.060)), Vector((-0.692, f * 0.030, 0.036))], 6), 0.0026, "Hose", 10)
        # The tuned exhaust: polished copper from a fine tip through the long chamber to a tight loop under the cylinder.
        tip = -0.052 if f > 0 else -0.082
        path = [(tip, 0.1420, -0.0365, 0.0043), (-0.150, 0.1405, -0.0360, 0.0062), (-0.230, 0.1380, -0.0365, 0.0165), (-0.317, 0.1345, -0.0368, 0.0318), (-0.400, 0.1315, -0.0370, 0.0398), (-0.470, 0.1300, -0.0368, 0.0395), (-0.547, 0.1270, -0.0358, 0.0308), (-0.602, 0.1230, -0.0400, 0.0243), (-0.657, 0.1190, -0.0526, 0.0205), (-0.702, 0.1160, -0.0720, 0.0175), (-0.733, 0.1145, -0.0985, 0.0158)]
        loop = [(-0.733, 0.1145, -0.0985, 0.0158), (-0.748, 0.1140, -0.1200, 0.0152), (-0.768, 0.1140, -0.1290, 0.0150), (-0.787, 0.1140, -0.1200, 0.0150), (-0.794, 0.1140, -0.0980, 0.0150), (-0.794, 0.1140, -0.0640, 0.0150)]
        turn = lambda rows: [(x, f * y, z, r) for x, y, z, r in rows]
        pipe(g, "Tuned exhaust", turn(path), "BatCopper", 40, 7)
        pipe(g, "Exhaust loop", turn(loop), "BatCopper", 32, 7)
        for x, y, z, r in (path[2], path[6], path[9]):
            g.torus("Exhaust weld", (x, f * y, z), (1, 0, 0.25 if x < -0.65 else 0), r + 0.0002, 0.0011, "BatHot", 40, 6)
        g.tube("Exhaust bore", (tip + 0.0002, f * 0.1420, -0.0365), (tip + 0.0008, f * 0.1420, -0.0365), 0.0033, "MissileBlack", n=16)
        g.torus("Loop clamp", (-0.733, f * 0.1145, -0.0985), (0.5, 0, 0.86), 0.0166, 0.0026, bright, 36, 8)
        g.tube("Exhaust flange", (-0.794, f * 0.1140, -0.0350), (-0.794, f * 0.1140, -0.0660), 0.0175, "SpunMetal", 0.0168, 32)
        g.box("Flange plate", (-0.794, f * 0.1140, -0.0640), (0.046, 0.034, 0.0050), bright, 0.0016)
        for dx in (0.018, -0.018):
            g.tube("Flange nut", (-0.794 + dx, f * 0.1140, -0.0660), (-0.794 + dx, f * 0.1140, -0.0730), 0.0038, "Bolt", n=6)
        for x, y in ((-0.300, 0.1000), (-0.565, 0.0980)):
            g.box("Exhaust hanger", (x, f * (y - 0.006), -0.036), (0.012, 0.034, 0.0030), bright, 0.0008)
    # The avionics box under the tail, cut away at the back over its boards and wiring.
    box = k.recalc(g.loft("Avionics box", [[(x, y, z) for x, z in k.eased([(-0.524, -0.078), (-0.524, -0.128), (-0.552, -0.1500), (-0.612, -0.1500), (-0.618, -0.1440), (-0.618, -0.078)], 0.006)] for y in (-0.046, 0.046)], "BatSkin"))
    k.crisp(box, 30)
    for f in (1, -1):
        on = lambda x, z, gap, f=f: (x, f * (0.046 + gap), z)
        hatch(g, on, -0.606, -0.560, -0.138, -0.096, "BatLine", "Bolt", (3, 3), 0.12, 0.0016, r=0.0016)
    for z, wide, paint in ((-0.094, 0.082, "Lens"), (-0.112, 0.078, dark), (-0.130, 0.074, "Lens")):
        g.box("Circuit board", (-0.638, 0, z), (0.042, wide, 0.0024), paint)
        for i in range(4):
            g.box("Board part", (-0.632 - 0.010 * (i % 2), wide * (i - 1.5) * 0.23, z + 0.0040), (0.010, 0.012, 0.0060), (bright, "MissileBlack", "Bronze", "MissileBlack")[i], 0.0008)
    for y in (-0.034, 0.034):
        g.tube("Board post", (-0.655, y, -0.080), (-0.655, y, -0.136), 0.0026, bright, n=10)
    for i in range(5):
        y = -0.030 + 0.015 * i
        g.line("Loom", k.curve([(-0.616, y, -0.100 - 0.004 * (i % 3)), (-0.650, y * 1.2, -0.112), (-0.690, y * 1.1, -0.104 + 0.004 * i), (-0.700, y, -0.070)], 6), 0.0026, "MissileBlack" if i % 2 else "Hose", 9)
    turned(g, "Drive shaft", [(-0.815, 0.030), (-0.835, 0.031), (-0.838, 0.024), (-0.895, 0.024), (-0.898, 0.036), (-0.912, 0.036)], "BatCast", 40)
    for i in range(6):
        a = i * tau / 6
        g.tube("Shaft bolt", (-0.8995, 0.030 * cos(a), 0.030 * sin(a)), (-0.8940, 0.030 * cos(a), 0.030 * sin(a)), 0.0036, bright, n=6)


def bat_duct(g):
    """The ducted fan with its rolled lip, the struts that carry it, the vanes that steer, and the tripods it stands on."""
    skin, seam, carbon, bright = "BatSkin", "BatSeam", "BatCarbon", "BrightSteel"
    front, back, wide = -0.835, -1.080, 0.319
    profile = [(-0.905, 0.2900), (-0.872, 0.2905), (-0.855, 0.2935), (-0.843, 0.2990), (-0.8365, 0.3055), (-0.835, 0.3105), (-0.8375, 0.3150), (-0.8450, 0.3180), (-0.860, 0.3190), (-0.960, 0.3190), (-1.060, 0.3190), (-1.073, 0.3175), (-1.080, 0.3135), (-1.0795, 0.3085), (-1.072, 0.3045), (-1.040, 0.2985), (-0.980, 0.2935)]
    k.crisp(k.recalc(g.loft("Duct", [[(x, r * cos(i * tau / 128), r * sin(i * tau / 128)) for i in range(128)] for x, r in profile], skin, False, False, True)), 60)
    k.bore(g, "Duct liner", [[(x, r * cos(i * tau / 96), r * sin(i * tau / 96)) for i in range(96)] for x, r in ((-0.890, 0.2894), (-0.975, 0.2925))], "BatCast")
    on = lambda x, a, gap: (x, (wide + gap) * cos(a), (wide + gap) * sin(a))
    around = lambda x: [(x, i * tau / 96) for i in range(97)]
    seams(g, on, [around(-0.868), around(-1.050)], 0.0014, "BatLine")
    for i in range(4):
        a = i * pi / 2
        for a0, a1, x0, x1 in ((a - 0.27, a - 0.03, -0.985, -0.905), (a + 0.05, a + 0.22, -0.985, -0.905)):
            hatch(g, on, x0, x1, a0, a1, seam, "MissileBlack", (2, 2), 0.10, 0.0016, r=0.0017)
        fasteners(g, on, [(x, a + pi / 4 + d) for x in (-0.862, -0.895) for d in (-0.07, 0.07)] + [(-1.062, a + 0.12 * j) for j in range(1, 13)], 0.0019, "Bolt")
    for i in range(4):
        a = pi / 4 + i * pi / 2
        out = Vector((0, cos(a), sin(a)))
        side = Vector((0, -sin(a), cos(a)))
        # A streamlined strut from the body's corner to the lip.
        root, tip = Vector((-0.622, 0, 0)) + out * 0.098, Vector((front + 0.006, 0, 0)) + out * 0.2960
        way = (tip - root).normalized()
        flat = (Vector((1, 0, 0)) - way * way.x).normalized()
        thin = way.cross(flat)
        rings = []
        for t, chord, deep in ((0, 0.066, 0.034), (0.06, 0.054, 0.029), (0.18, 0.044, 0.024), (0.5, 0.038, 0.021), (0.85, 0.035, 0.019), (0.96, 0.038, 0.020), (1, 0.034, 0.017)):
            p = root.lerp(tip, t)
            rings.append([p + flat * chord / 2 * cos(q * tau / 28) + thin * deep / 2 * sin(q * tau / 28) for q in range(28)])
        k.recalc(g.loft("Duct strut", rings, skin))
        # The bolted fitting on the lip that takes the strut and the long leg.
        hold = Vector((front - 0.004, 0, 0)) + out * 0.3120
        turn = Matrix((Vector((1, 0, 0)), out, side)).transposed().to_4x4()
        k.crisp(g.box("Strut fitting", hold + Vector((-0.012, 0, 0)), (0.050, 0.022, 0.030), "SpunMetal", 0.0040, turn))
        for s in (1, -1):
            g.tube("Fitting bolt", hold + side * s * 0.0145 + Vector((0.002, 0, 0)), hold + side * s * 0.0200 + Vector((0.002, 0, 0)), 0.0050, bright, n=6)
        foot = Vector((-1.318, 0, 0)) + out * 0.712
        for base, r in ((hold + out * 0.008, 0.0112), (Vector((-1.052, 0, 0)) + (out * cos(0.52) + side * sin(0.52)) * 0.3220, 0.0088), (Vector((-1.052, 0, 0)) + (out * cos(0.52) - side * sin(0.52)) * 0.3220, 0.0088)):
            run = (foot - base).normalized()
            long = (foot - base).length
            g.tube("Carbon leg", base + run * 0.030, foot - run * 0.030, r, carbon, r * 0.94, 24)
            for a_, b_, q in ((0.006, 0.052, 1.22), (long - 0.060, long - 0.014, 1.20)):
                k.crisp(k.recalc(g.loft("Leg sleeve", [[p + r * w * (run.orthogonal().normalized() * cos(j * tau / 24) + run.cross(run.orthogonal().normalized()) * sin(j * tau / 24)) for j in range(24)] for p, w in ((base + run * a_, q * 0.80), (base + run * (a_ + 0.006), q), (base + run * (b_ - 0.006), q), (base + run * b_, q * 0.92))], "SpunMetal")), 30)
            g.ball("Leg joint", base, (r * 1.05, r * 1.05, r * 1.05), bright, 20, 12)
            if r < 0.01:
                bolt = (base - Vector((base.x, 0, 0))).normalized()
                g.tube("Leg bracket", base - bolt * 0.006, base + bolt * 0.003, 0.0150, "SpunMetal", 0.0125, 24)
        # The foot: a clevis, a short damper and a rubber pad.
        g.ball("Foot joint", foot, (0.0145, 0.0145, 0.0145), "SpunMetal", 24, 14)
        g.tube("Foot pin", foot - side * 0.019, foot + side * 0.019, 0.0050, bright, n=16)
        g.tube("Foot damper", foot, foot + Vector((-0.012, 0, 0)), 0.0080, "PolishedMetal", n=24)
        lathe = [(-0.010, 0.0100), (-0.012, 0.0170), (-0.018, 0.0185), (-0.022, 0.0170)]
        k.recalc(g.loft("Foot pad", [[foot + Vector((x, r * cos(j * tau / 28), r * sin(j * tau / 28))) for j in range(28)] for x, r in lathe], "Tyre"))
        # Between the fan and the vanes, a stator from the hub to the duct.
        stator = g.wing([(0.038, -0.972, 0.080, 0, 0.012), (0.16, -0.975, 0.070, 0, 0.0095), (0.297, -0.978, 0.066, 0, 0.0085)], skin, 1, "Stator", None)
        stator.obj.data.transform(Matrix.Rotation(a, 4, "X"))
    turned(g, "Stator hub", [(-0.962, 0.040), (-0.965, 0.046), (-1.040, 0.044), (-1.085, 0.034), (-1.120, 0.016), (-1.130, 0.002)], skin, 48)
    k.propeller(g, (-0.932, 0, 0), 0.284, 0.078, 5, 1, carbon, "GearSteel", "X", 0.28, 1.0, "SpunMetal", 1)
    # Four big vanes in the outflow, in two panels each, with their shafts, servos and end plates.
    for i in range(4):
        with placed(g, Matrix.Rotation(i * pi / 2, 4, "X")):
            vane = g.wing([(0.048, -1.045, 0.127, 0, 0.0165), (0.170, -1.045, 0.127, 0, 0.0165), (0.296, -1.045, 0.127, 0, 0.0155)], skin, 1, "Steering vane", None)
            for face in (1, -1):
                at = lambda y, u, gap, face=face: vane.at(y, u, face, gap)
                seams(g, at, [[(0.052, 0.34), (0.292, 0.34)], [(0.172, 0.03), (0.172, 0.97)]], 0.0016, seam)
                fasteners(g, at, [(0.060 + 0.0245 * j, 0.40) for j in range(10)], 0.0016)
            g.box("Vane end plate", (-1.108, 0.2985, 0), (0.132, 0.0030, 0.024), skin, 0.0010)
            g.tube("Vane shaft", (-1.074, 0.036, 0), (-1.074, 0.3230, 0), 0.0046, bright, n=16)
            g.box("Vane servo", (-1.058, 0.3270, 0), (0.044, 0.0160, 0.026), "GearBlack", 0.0030)
            g.tube("Servo horn", (-1.076, 0.3340, 0.004), (-1.076, 0.3390, 0.004), 0.0062, bright, n=16)


def vbat(g):
    bat_nose(g)
    bat_body(g)
    bat_wings(g)
    bat_engine(g)
    bat_duct(g)
    k.quiet(g, 0.045)
