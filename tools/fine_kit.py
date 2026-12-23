"""Finer modelling helpers for the detailed aircraft.

A surface here is a function (u, v, gap) -> point: a hull's (x, angle), a wing's (span, chord). Seams, fasteners and
lettering are laid on it, so they follow its curves.
"""

import itertools
import math
from contextlib import contextmanager
from math import cos, pi, sin, tau

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from fleet_geometry import Section, landing_gear, lerp, sample, smooth_rows

PALETTE = {
    "Training": "2f62a8", "Launcher": "4a5157", "MissileBlack": "1a1c1f",
    "Bay": "cfd3cd", "BayRib": "a9b0a6", "Hose": "23272b", "Wire": "b9893b",
    "Soot": "3c4146", "Burnt": "6d5a4c", "Liner": "97784c", "Titanium": "7f7a74", "CopperPipe": "a5623c", "CopperDark": "6f4029",
    "Weave": "1d2126", "Lens": "1f5e54", "LensBlue": "264a7a", "Gold": "a88c55", "RedTag": "b3262b", "Tyre": "15181b", "Alloy": "b4bbc0",
    "PropWood": "b98a54", "PropDark": "7d5630",
}

DOWN = 1.5 * pi  # the angle of a hull's keel

@contextmanager
def placed(g, matrix):
    """Everything built inside is moved, turned and scaled by the matrix."""
    start = len(g.parts)
    yield
    for obj in g.parts[start:]:
        obj.data.transform(matrix)
        if matrix.determinant() < 0:
            obj.data.flip_normals()


def normal(surface, u, v, du=1e-3, dv=1e-3):
    p = Vector(surface(u, v, 0))
    n = (Vector(surface(u + du, v, 0)) - Vector(surface(u - du, v, 0))).cross(Vector(surface(u, v + dv, 0)) - Vector(surface(u, v - dv, 0)))
    if n.length < 1e-12:
        n = Vector(surface(u, v, 0.01)) - p
    n.normalize()
    return p, n if n.dot(Vector(surface(u, v, 0.01)) - p) > 0 else -n


class Pile:
    """Many small pieces of one paint, drawn as one object."""

    def __init__(self):
        self.verts, self.faces = [], []

    def add(self, verts, faces):
        first = len(self.verts)
        self.verts.extend(verts)
        self.faces.extend([tuple(first + i for i in f) for f in faces])

    def done(self, g, name, paint, smooth=False, flat=False):
        if not self.faces:
            return None
        obj = g.mesh(name, self.verts, self.faces, paint, smooth)
        obj["flat"] = flat  # paint and seams cast no shadow on what they lie on
        return obj


def seams(g, surface, paths, width=0.0028, paint="Steel", lift=0.0012, step=0.03, name="Panel seam"):
    """Fine lines along paths of (u, v), as ribbons that keep their width on the surface."""
    pile = Pile()
    for path in paths:
        points = []
        for a, b in itertools.pairwise(path):
            n = max(1, math.ceil((Vector(surface(*a, 0)) - Vector(surface(*b, 0))).length / step))
            points += [(lerp(a[0], b[0], i / n), lerp(a[1], b[1], i / n)) for i in range(n)]
        points.append(path[-1])
        frames = [normal(surface, *p) for p in points]
        verts = []
        for i, (p, n) in enumerate(frames):
            way = frames[min(i + 1, len(frames) - 1)][0] - frames[max(i - 1, 0)][0]
            side = way.cross(n)
            side = side.normalized() * width / 2 if side.length > 1e-12 else Vector()
            verts += [p + n * lift + side, p + n * lift - side]
        pile.add(verts, [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(len(frames) - 1)])
    return pile.done(g, name, paint, True, True)


def fasteners(g, surface, points, r=0.0026, paint="Bolt", lift=0.0016, sides=6, name="Fasteners"):
    pile = Pile()
    for u, v in points:
        p, n = normal(surface, u, v)
        a = n.orthogonal().normalized()
        b = n.cross(a)
        pile.add([p + n * lift + r * (cos(i * tau / sides) * a + sin(i * tau / sides) * b) for i in range(sides)], [tuple(range(sides))])
    return pile.done(g, name, paint, flat=True)


def along(a, b, n):
    return [(lerp(a[0], b[0], i / n), lerp(a[1], b[1], i / n)) for i in range(n + 1)]


def hatch(g, surface, u0, u1, v0, v1, paint="Steel", bolts="Bolt", every=(5, 4), inset=0.12, width=0.0026, fill=None, r=0.0022):
    """An access panel: its outline, a row of fasteners inside it and, if asked, its own paint."""
    if fill:
        g.patch("Access panel", lambda a, b: surface(lerp(u0, u1, b), lerp(v0, v1, a), 0.0008), fill, 8, 8)["flat"] = True
    seams(g, surface, [[(u0, v0), (u1, v0), (u1, v1), (u0, v1), (u0, v0)]], width, paint)
    if bolts:
        du, dv = (u1 - u0) * inset * 0.5, (v1 - v0) * inset
        c = [(u0 + du, v0 + dv), (u1 - du, v0 + dv), (u1 - du, v1 - dv), (u0 + du, v1 - dv)]
        rows = [along(c[0], c[1], every[0]), along(c[1], c[2], every[1]), along(c[2], c[3], every[0]), along(c[3], c[0], every[1])]
        fasteners(g, surface, [p for row in rows for p in row[:-1]], r, bolts)


def letters(g, text, width, project, paint, curve=2):
    """Lettering cut into small enough pieces to bend with the surface it lies on."""
    font = bpy.data.curves.new(text, "FONT")
    font.body, font.resolution_u = text, curve
    obj = bpy.data.objects.new(text, font)
    bpy.context.scene.collection.objects.link(obj)
    drawn = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    bm = bmesh.new()
    bm.from_mesh(drawn.to_mesh())
    drawn.to_mesh_clear()
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(font)
    low, high = ([fn(v.co[i] for v in bm.verts) for i in (0, 1)] for fn in (min, max))
    size = width / (high[0] - low[0])
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    for _ in range(3):
        long = [e for e in bm.edges if e.calc_length() > 0.22]
        if not long:
            break
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bm.verts.index_update()
    verts = [project((v.co.x - (low[0] + high[0]) / 2) * size, (v.co.y - (low[1] + high[1]) / 2) * size) for v in bm.verts]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    obj = g.mesh(text, verts, faces, paint, True)
    obj["flat"] = True
    return obj


def curve(points, n=5):
    """A smooth path through the points."""
    p = [Vector(q) for q in points]
    p = [2 * p[0] - p[1], *p, 2 * p[-1] - p[-2]]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for i in range(n):
            t = i / n
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t**3))
    return [*out, p[-2]]


def stencil(g, surface, text, u, v, width, paint="Seal", along_u=True, scale_v=1.0, flip=False, gap=0.0022, curve=2):
    """Lettering centred on (u, v). `scale_v` turns metres of surface into units of v."""
    if along_u:
        project = lambda a, b: surface(u + (-a if flip else a), v + b * scale_v, gap)
    else:
        project = lambda a, b: surface(u + (-b if flip else b), v - a * scale_v, gap)
    mesh = letters(g, text, width, project, paint, curve).data
    mesh.update()
    n = normal(surface, u, v)[1]
    if sum(f.normal.dot(n) * f.area for f in mesh.polygons) < 0:  # face it outwards
        mesh.flip_normals()


class Hull(Section):
    """A loft whose upper and lower halves differ, with rows (x, half width, height above, depth below, z, roundness above,
    roundness below); 1 is an ellipse and less is squarer. `holes` (x0, x1, a0, a1, depth, paint) are open bays."""

    def __init__(self, g, name, rows, paint, steps=4, sides=72, y=0, holes=()):
        self.g, self.rows, self.sides, self.y = g, smooth_rows(rows, steps), sides, y
        xs = sorted({round(r[0], 5) for r in self.rows} | {round(x, 5) for h in holes for x in h[:2]})
        xs = [x for i, x in enumerate(xs) if i == 0 or x - xs[i - 1] > 1e-3 or any(abs(x - h[k]) < 1e-5 for h in holes for k in (0, 1))]
        angles = [i * tau / sides for i in range(sides)]
        snap = lambda a: round(a / (tau / sides))
        spans = [(h[0], h[1], snap(h[2]), snap(h[3]), h[4], h[5]) for h in holes]
        verts = [self.point(x, a) for x in xs for a in angles]
        faces = []
        for j, (x0, x1) in enumerate(itertools.pairwise(xs)):
            for i in range(sides):
                if any(h0 - 1e-6 <= x0 and x1 <= h1 + 1e-6 and i0 <= i < i1 for h0, h1, i0, i1, _, _ in spans):
                    continue
                k = (i + 1) % sides
                faces.append((j * sides + i, j * sides + k, (j + 1) * sides + k, (j + 1) * sides + i))
        n = len(faces)
        faces += [tuple(reversed(range(sides))), tuple(range(sides * (len(xs) - 1), sides * len(xs)))]
        self.obj = g.mesh(name, verts, faces, paint, True)
        for f in list(self.obj.data.polygons)[n:]:
            f.use_smooth = False
        for h0, h1, i0, i1, depth, liner in spans:
            inside = [x for x in xs if h0 - 1e-6 <= x <= h1 + 1e-6]
            rim = [(x, i0) for x in inside] + [(h1, i) for i in range(i0 + 1, i1)] + [(x, i1) for x in reversed(inside)] + [(h0, i) for i in range(i1 - 1, i0, -1)]
            low = [Vector(self.point(x, i * tau / sides)) for x, i in rim]
            middle = sum(low, Vector()) / len(low)
            up = Vector((0, self.y - middle.y, sample(self.rows, middle.x)[3] - middle.z)).normalized() * depth
            m = len(low)
            g.mesh("Bay liner", low + [p + up for p in low], [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)] + [tuple(range(2 * m - 1, m - 1, -1))], liner)

    def point(self, x, a, gap=0):
        w, above, below, z, et, eb = sample(self.rows, x)
        s = sin(a)
        e, h = (et, above) if s >= 0 else (eb, below)
        shape = lambda v: math.copysign(abs(v) ** e, v)
        return (x, self.y + (w + gap) * shape(cos(a)), z + (h + gap) * shape(s))

    def flank(self, side):
        """The port (1) or starboard (-1) side as a surface of (x, height above the chine), for lettering."""
        def at(x, up, gap):
            w, above, below, z, et, eb = sample(self.rows, x)
            e, h = (et, above) if up >= 0 else (eb, below)
            s = min(1.0, abs(up) / h) ** (1 / e)
            return (x, self.y + side * (w * max(0.0, 1 - s * s) ** (e / 2) + gap), z + up)
        return at

    def face(self, up):
        """The top (1) or underside (-1) as a surface of (x, y)."""
        def at(x, y, gap):
            row = sample(self.rows, x)
            return (x, self.y + y, self.point(x, up * math.acos(min(1, abs(y) / row[0]) ** (1 / row[4 if up > 0 else 5])))[2] + up * gap)
        return at


def turned(g, name, profile, paint, n=28, centre=(0, 0, 0), caps=True):
    """A solid of revolution about x, from (x, radius) rows."""
    rings = [[(centre[0] + x, centre[1] + r * cos(i * tau / n), centre[2] + r * sin(i * tau / n)) for i in range(n)] for x, r in profile]
    flip = profile[0][0] > profile[-1][0]
    obj = g.loft(name, rings, paint, caps, flip)
    return obj


def plate(g, name, outline, thick, paint, edge=0.35):
    """A flat fin in the x-z plane (its outline as (x, z)), thinned towards its edges."""
    c = Vector((sum(p[0] for p in outline) / len(outline), sum(p[1] for p in outline) / len(outline)))
    inner = [(c.x + (x - c.x) * (1 - edge), c.y + (z - c.y) * (1 - edge)) for x, z in outline]
    n = len(outline)
    verts = [(x, 0, z) for x, z in outline] + [(x, s * thick / 2, z) for s in (1, -1) for x, z in inner]
    faces = [tuple(range(n, 2 * n)), tuple(range(3 * n - 1, 2 * n - 1, -1))]
    for i in range(n):
        k = (i + 1) % n
        faces += [(i, k, n + k, n + i), (k, i, 2 * n + i, 2 * n + k)]
    obj = g.mesh(name, verts, faces, paint)
    obj.data.update()
    if obj.data.polygons[0].normal.y < 0:
        obj.data.flip_normals()
    return obj


def pylon(g, x0, x1, top, bottom, y, wide, paint, edge="Steel", sway=True):
    """A streamlined pylon between two heights, with sway braces at its foot."""
    rows = []
    for z, a, b, w in ((top, x0, x1, wide), (lerp(top, bottom, 0.5), x0 - (x0 - x1) * 0.05, x1 + (x0 - x1) * 0.03, wide * 0.92), (bottom, x0 - (x0 - x1) * 0.12, x1 + (x0 - x1) * 0.08, wide * 0.8)):
        ring = []
        for i in range(28):
            t = i * tau / 28
            u = (1 - cos(t)) / 2
            half = w / 2 * math.sqrt(max(0, 4 * u * (1 - u))) ** 0.7 * (1 if sin(t) >= 0 else -1)
            ring.append((lerp(a, b, u), y + half, z))
        rows.append(ring)
    g.loft("Pylon", rows, paint, True, False)
    side = lambda u, v, gap, s=1: (u, y + s * (wide * 0.46 + gap), v)
    for s in (1, -1):
        surface = lambda u, v, gap, s=s: side(u, v, gap, s)
        mid0, mid1 = lerp(x0, x1, 0.3), lerp(x0, x1, 0.72)
        z0, z1 = lerp(top, bottom, 0.3), lerp(top, bottom, 0.78)
        hatch(g, surface, mid0, mid1, z0, z1, edge, "Bolt", (4, 2), 0.16, 0.0016, r=0.0014)
    if sway:
        for x in (lerp(x0, x1, 0.32), lerp(x0, x1, 0.72)):
            for s in (1, -1):
                g.line("Sway brace", [(x, y, bottom + 0.004), (x, y + s * wide * 0.7, bottom - 0.001), (x, y + s * wide * 0.95, bottom - 0.010)], 0.0022, "Alloy", 6)
                g.tube("Sway pad", (x, y + s * wide * 0.95, bottom - 0.008), (x, y + s * wide * 0.95, bottom - 0.013), 0.0038, "Launcher", n=8)


def turret(g, centre, r, paint="Fog", look=0.35, mount=0.06, lens="Lens"):
    """A gimballed camera ball: a yoke that turns, a ball that tilts, and a flat face of windows with bolted rims."""
    x, y, z = centre
    top = z + r + mount
    flat = 0.80
    g.loft("Turret collar", [[(x + q * cos(i * tau / 44), y + q * sin(i * tau / 44), h) for i in range(44)] for h, q in ((top, r * 0.99), (top - mount * 0.5, r * 1.03), (z + r * 0.62, r * 1.05), (z + r * 0.50, r * 1.02))], paint, True, True)
    g.loft("Turret joint", [[(x + r * 1.055 * cos(i * tau / 44), y + r * 1.055 * sin(i * tau / 44), h) for i in range(44)] for h in (z + r * 0.80, z + r * 0.77)], "Seal", False, True)
    for s in (1, -1):  # the yoke's arms
        arm = [[(x + a * r * k, y + s * r * d, z + h * r) for a in (-0.42, -0.2, 0.2, 0.42)] for h, k, d in ((0.62, 1, 0.98), (0.2, 1, 1.05), (-0.25, 0.8, 1.05), (-0.42, 0.4, 1.0))]
        inner = [[(p[0], y + s * r * 0.9, p[2]) for p in row] for row in arm]
        g.loft("Yoke", [a + b[::-1] for a, b in zip(arm, inner)], paint, True, s > 0)
        g.tube("Trunnion", (x, y + s * r * 1.03, z), (x, y + s * r * 1.11, z), r * 0.26, "Steel", n=24)
        g.tube("Trunnion cap", (x, y + s * r * 1.10, z), (x, y + s * r * 1.13, z), r * 0.17, "Seal", n=20)
    with placed(g, Matrix.Translation(centre) @ Matrix.Rotation(look, 4, "Y")):
        t0 = math.acos(flat)
        turned(g, "Camera ball", [(r * cos(t0 + (pi - t0) * i / 16), max(0.0005, r * sin(t0 + (pi - t0) * i / 16))) for i in range(17)], paint, 40)
        face = r * flat
        turned(g, "Face plate", [(face + 0.0006, r * 0.585), (face + r * 0.015, r * 0.57)], "Fog" if paint != "Fog" else "Ice", 40)
        for cy, cz, q, glass in ((-0.17, 0.02, 0.335, lens), (0.33, 0.22, 0.15, "LensBlue"), (0.34, -0.14, 0.12, "Gold"), (0.13, 0.42, 0.085, "Cobalt"), (0.12, -0.42, 0.075, "Lens")):
            at = (0, cy * r, cz * r)
            turned(g, "Window rim", [(face + r * 0.012, q * r * 1.18), (face + r * 0.05, q * r * 1.14), (face + r * 0.05, q * r)], "Seal", 28, at)
            turned(g, "Window", [(face + r * 0.03, q * r), (face + r * 0.045, q * r * 0.8), (face + r * 0.05, q * r * 0.02)], glass, 28, at)
            for i in range(8 if q > 0.13 else 5):
                a = i * tau / (8 if q > 0.13 else 5)
                c = (0, at[1] + q * r * 1.09 * cos(a), at[2] + q * r * 1.09 * sin(a))
                turned(g, "Rim bolt", [(face + r * 0.05, r * 0.012), (face + r * 0.058, r * 0.010)], "Alloy", 6, c)
        ball = lambda u, v, gap: ((r + gap) * cos(u), (r + gap) * sin(u) * cos(v), (r + gap) * sin(u) * sin(v))
        seams(g, ball, [[(1.2, i * tau / 40) for i in range(41)], [(2.0, i * tau / 40) for i in range(41)]], r * 0.018, "Steel", 0.0008, 1)


def blade(g, x, y, z, high, chord, paint="Porcelain", lean=0.35, up=True, thick=None):
    """A blade antenna on its footplate."""
    s = 1 if up else -1
    thick = thick or chord * 0.16
    with placed(g, Matrix.Translation((x, y, z)) @ Matrix.Diagonal((1, 1, s, 1))):
        plate(g, "Antenna blade", [(chord * 0.5, 0), (chord * 0.5 - high * lean, high * 0.92), (chord * 0.3 - high * lean, high), (-chord * 0.35 - high * lean * 0.6, high), (-chord * 0.5, 0)], thick, paint, 0.3)
        g.box("Antenna foot", (0, 0, 0.0012), (chord * 1.35, chord * 0.5, 0.0024), "Pewter")


@landing_gear
def wheel(g, centre, r, wide, side=1, spokes=6, rim="Alloy"):
    x, y, z = centre
    g.torus("Tyre", centre, (0, 1, 0), r * 0.74, r * 0.27, "Tyre", 40, 14)
    for k in (-1, 0, 1):  # grooves in the tread
        g.torus("Tread groove", (x, y + k * wide * 0.13, z), (0, 1, 0), r * (1.003 - 0.012 * abs(k)), r * 0.010, "MissileBlack", 40, 4)
    g.tube("Hub", (x, y - wide * 0.34, z), (x, y + wide * 0.34, z), r * 0.56, rim, n=32)
    for s in (1, -1):
        yy = y + s * wide * 0.34
        g.torus("Hub lip", (x, yy, z), (0, 1, 0), r * 0.52, r * 0.028, rim, 32, 8)
        g.tube("Hub well", (x, yy, z), (x, yy + s * 0.0008, z), r * 0.46, "Launcher", n=28)
        for i in range(spokes):
            a = i * tau / spokes
            g.tube("Hub web", (x + r * 0.10 * cos(a), yy + s * 0.0012, z + r * 0.10 * sin(a)), (x + r * 0.46 * cos(a), yy + s * 0.0012, z + r * 0.46 * sin(a)), r * 0.05, rim, n=6)
            g.tube("Hub bolt", (x + r * 0.30 * cos(a + 0.5), yy, z + r * 0.30 * sin(a + 0.5)), (x + r * 0.30 * cos(a + 0.5), yy + s * 0.003, z + r * 0.30 * sin(a + 0.5)), r * 0.035, "Bolt", n=6)
        g.tube("Axle cap", (x, yy, z), (x, yy + s * r * 0.10, z), r * 0.14, "Steel", r * 0.09, n=16)


def drawn(s, nose, rows):
    """Hull rows from a side view in metres, (distance behind the nose, half width, top, bottom, chine, roundness above,
    roundness below), as the rows a Hull takes. `s` is units to a metre and `nose` how far forward the nose lies."""
    return [((nose - d) * s, w * s, max(1e-4, (top - z) * s), max(1e-4, (z - low) * s), z * s, a, b) for d, w, top, low, z, a, b in reversed(rows)]


def panelled(s, nose, rows):
    """Wing rows in metres, (span, distance behind the nose, chord, height, thickness), as the rows a wing takes."""
    return [(y * s, (nose - d) * s, c * s, z * s, t * s) for y, d, c, z, t in rows]


def outward(obj, n):
    """Turn a sheet's faces to the side `n` points to."""
    obj.data.update()
    if sum(f.normal.dot(n) * f.area for f in obj.data.polygons) < 0:
        obj.data.flip_normals()
    return obj


def recalc(obj):
    """Turn the faces of a closed part outwards."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def crisp(obj, degrees=35):
    """Keep the edges of a smooth part sharp where it turns a corner."""
    obj.data.set_sharp_from_angle(angle=math.radians(degrees))
    return obj


def second_paint(g, obj, paint, test):
    """Repaint the faces of an object whose centre passes the test."""
    obj.data.materials.append(g.materials[paint])
    for f in obj.data.polygons:
        if test(f.center):
            f.material_index = len(obj.data.materials) - 1


def carve(g, obj, name, verts, faces, liner):
    """Cut a closed shape out of a closed object. The walls it leaves take the liner's paint."""
    tool = recalc(g.mesh(name, verts, faces, liner))
    g.parts.remove(tool)
    cut = obj.modifiers.new(name, "BOOLEAN")
    cut.object, cut.operation, cut.solver, cut.material_mode = tool, "DIFFERENCE", "EXACT", "TRANSFER"
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    obj.modifiers.clear()
    old, obj.data = obj.data, mesh
    bpy.data.meshes.remove(old)
    bpy.data.objects.remove(tool, do_unlink=True)
    assert obj.data.polygons, "The cut left nothing"
    return crisp(obj)


def drill(g, obj, shapes, place, low, high, liner):
    """Cut openings with flat outlines through an object. `place` turns (u, v, depth) into a point."""
    verts, faces = [], []
    for outline in shapes:
        m, n = len(verts), len(outline)
        verts += [place(u, v, t) for t in (low, high) for u, v in outline]
        faces += [tuple(range(m, m + n)), tuple(range(m + n, m + 2 * n))] + [(m + i, m + (i + 1) % n, m + n + (i + 1) % n, m + n + i) for i in range(n)]
    return carve(g, obj, "Bay", verts, faces, liner)


def well(g, obj, outline, low, high, liner="Bay"):
    """Carve a bay of an (x, y) outline between two heights."""
    return drill(g, obj, [outline], lambda x, y, z: (x, y, z), low, high, liner)


def joints(g, wing, seam, dark, moving=(), spars=(), ribs=(), rivets=(), faces=(1, -1), width=0.0018):
    """A wing's joints on both faces: moving surfaces (y0, y1, hinge), spars (y0, y1, chord), ribs (y, u0, u1) and
    rows of rivets (y0, y1, chord, count)."""
    for face in faces:
        on = lambda y, u, gap, face=face: wing.at(y, u, face, gap)
        if moving:
            seams(g, on, [[(a, h), (b, h)] for a, b, h in moving] + [[(y, h), (y, 0.985)] for a, b, h in moving for y in (a, b)], width * 1.7, dark, 0.0012, 0.05, "Hinge line")
        if spars or ribs:
            seams(g, on, [[(a, u), (b, u)] for a, b, u in spars] + [[(y, a), (y, b)] for y, a, b in ribs], width, seam, 0.0010, 0.05)
        if rivets:
            fasteners(g, on, [(lerp(a, b, i / (n - 1)), u) for a, b, u, n in rivets for i in range(n)], 0.00135, "Bolt", 0.0011)


def wicks(g, wing, spans, long=0.028):
    """Static wicks along the trailing edge."""
    for y in spans:
        c = Vector(wing.at(y, 0.995, 1, 0))
        g.tube("Static wick", c, c + Vector((-long, 0, 0)), 0.0010, "Seal", 0.0006, 6)


def tip_light(g, wing, y, u=0.25, size=1.0):
    c = Vector(wing.at(y, u, 1, 0))
    g.ball("Navigation light", (c.x, c.y + wing.sign * 0.004 * size, c.z), (0.018 * size, 0.008 * size, 0.006 * size), "Red" if wing.sign > 0 else "Jade", 18, 10)


@landing_gear
def door(g, a, b, out, paint, inner=1, ribs=3, thick=0.0030, liner="Bay"):
    """A door hinged along a-b that reaches `out` from it, with its stiffeners on the `inner` side and its hinges."""
    a, b, out = Vector(a), Vector(b), Vector(out)
    x, y = (b - a).normalized(), out.normalized()
    long, wide = (b - a).length, out.length
    turn = Matrix((x, y, x.cross(y))).transposed().to_4x4()
    turn.translation = (a + b) / 2
    with placed(g, turn):
        g.box("Door", (0, wide / 2, 0), (long, wide, thick), paint, thick * 0.3)
        g.box("Door lining", (0, wide / 2, inner * thick * 0.65), (long * 0.93, wide * 0.88, thick * 0.5), liner)
        g.box("Door stiffener", (0, wide * 0.55, inner * thick * 1.2), (long * 0.9, wide * 0.07, thick), liner)
        for i in range(ribs):
            t = (i + 0.5) / ribs - 0.5
            g.box("Door rib", (t * long, wide / 2, inner * thick * 1.2), (thick * 1.5, wide * 0.84, thick), "BayRib")
            g.tube("Door hinge", (t * long - thick * 2, 0, 0), (t * long + thick * 2, 0, 0), thick * 0.9, "Alloy", n=8)


def shut(g, surface, outline, paint, seam, joints=()):
    """Gear doors flush over their bay, seen while the gear is up. `outline` and the `joints` between doors are paths on the surface."""
    with g.gear(up=True):
        tile(g, "Shut gear door", surface, list(outline), paint, 0.0010, (0, 0, -1))
        seams(g, surface, [[*outline, outline[0]], *joints], 0.0026, seam, 0.0020)
        for a, b in joints:
            fasteners(g, surface, [(lerp(a[0], b[0], (i + 0.5) / 12), lerp(a[1], b[1], (i + 0.5) / 12) + d) for i in range(12) for d in (-0.05, 0.05)], 0.0015, "Bolt", 0.0020)


@landing_gear
def leg(g, top, hub, r, wide, paint="BatWhite", twin=0.0, side=0, braces=(), thick=1.0, spokes=6, lamp=False, rim="Alloy"):
    """An oleo leg from `top` to its wheel: in a fork, on one side of the leg (`side`), or a pair `twin` apart."""
    top, hub = Vector(top), Vector(hub)
    foot = hub + Vector((0, -side * wide * 0.95, 0))
    q = 0.0125 * thick
    if not twin and not side:
        foot = hub + Vector((0, 0, r * 1.25))
    way = (foot - top).normalized()
    knee, crown = top.lerp(foot, 0.62), top.lerp(foot, 0.86)
    g.tube("Leg", top, knee, q, paint, q * 0.96, 20)
    g.tube("Oleo", knee, crown, q * 0.66, "Alloy", n=20)
    g.tube("Leg casting", crown, foot, q * 0.92, paint, q * 0.85, 18)
    for t in (0.10, 0.55, 0.97):
        g.torus("Leg collar", top.lerp(knee, t), way, q * 1.05, q * 0.18, "Steel", 22, 6)
    back = Vector((-1, 0, 0))
    for d in (1, -1):
        y = Vector((0, d * q * 0.45, 0))
        g.line("Torque link", [knee.lerp(top, 0.04) + y + back * q, knee.lerp(crown, 0.5) + y * 0.8 + back * q * 3.0, crown + y + back * q * 0.9], q * 0.26, "Steel", 8)
    if twin:
        g.tube("Axle", hub - Vector((0, twin, 0)), hub + Vector((0, twin, 0)), q * 0.62, "Steel", n=16)
        for d in (1, -1):
            wheel(g, hub + Vector((0, d * twin, 0)), r, wide, d, spokes, rim)
            g.tube("Brake disc", hub + Vector((0, d * (twin - wide * 0.55), 0)), hub + Vector((0, d * (twin - wide * 0.45), 0)), r * 0.42, "Titanium", n=24)
    elif side:
        g.tube("Axle", foot, hub + Vector((0, side * wide * 0.2, 0)), q * 0.75, "Steel", n=16)
        wheel(g, hub, r, wide, side, spokes, rim)
        for i, k in enumerate((0.50, 0.40)):
            g.tube("Brake disc", hub + Vector((0, -side * wide * (0.46 + 0.08 * i), 0)), hub + Vector((0, -side * wide * (0.51 + 0.08 * i), 0)), r * k, "Titanium" if i else "Steel", n=28)
        g.box("Brake caliper", hub + Vector((r * 0.33, -side * wide * 0.52, r * 0.27)), (r * 0.36, wide * 0.24, r * 0.30), "Launcher", 0.0015)
    else:
        wheel(g, hub, r, wide, 1, spokes, rim)
        g.box("Fork crown", foot, (q * 2.2, wide * 1.5, q), paint, q * 0.2)
        for d in (1, -1):
            g.line("Fork", [foot + Vector((0, d * wide * 0.62, 0)), hub + Vector((0, d * wide * 0.66, r * 0.7)), hub + Vector((0, d * wide * 0.66, 0))], q * 0.44, paint, 12)
            g.tube("Axle nut", hub + Vector((0, d * wide * 0.60, 0)), hub + Vector((0, d * wide * 0.82, 0)), q * 0.62, "Bolt", n=6)
    for start, t in braces:
        end = top.lerp(knee, t)
        g.tube("Brace", start, end, q * 0.46, "Alloy", n=12)
        g.torus("Brace eye", end, Vector((0, 1, 0)), q * 0.7, q * 0.24, "Steel", 16, 6)
    d = -side or 1
    g.line("Brake line", curve([top + Vector((-q * 1.3, d * q * 0.5, 0)), top.lerp(knee, 0.5) + Vector((-q * 1.7, d * q * 0.5, 0)), knee + Vector((-q * 2.2, d * q * 0.6, 0)), crown + Vector((-q * 1.8, d * q * 0.6, 0)), foot + Vector((-q * 0.9, d * q * 0.5, 0))], 4), q * 0.17, "Hose", 7)
    for t in (0.25, 0.75):
        g.torus("Line clamp", top.lerp(knee, t) + Vector((-q * 1.55, d * q * 0.5, 0)), way, q * 0.27, q * 0.09, "Alloy", 10, 5)
    if lamp:
        c = top.lerp(knee, 0.6)
        g.tube("Taxi light", c + Vector((q * 0.9, 0, 0)), c + Vector((q * 2.7, 0, 0)), q * 1.15, "Alloy", q * 1.4, 24)
        g.tube("Taxi light glass", c + Vector((q * 2.65, 0, 0)), c + Vector((q * 2.85, 0, 0)), q * 1.25, "Frost", n=24)


def disc(g, at, r, paint, gap, n=36):
    """A painted disc on a surface at(across, up, gap), centred on (0, 0)."""
    points = [at(r * k * cos(a * tau / n), r * k * sin(a * tau / n), gap) for k in (0.5, 1) for a in range(n)]
    faces = [tuple(range(n))] + [(a, n + a, n + (a + 1) % n, (a + 1) % n) for a in range(n)]
    outward(g.mesh("Roundel", points, faces, paint, True), Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0)))["flat"] = True


def insignia(g, at, r, ink="Seal", base="Ice", bars=True, gap=0.0020, bend=1):
    """The star and bars on a surface at(across, up, gap), centred on (0, 0). Raise `bend` where the skin curves sharply."""
    face = (Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))).normalized()
    if bars:
        for i, (w, h, paint) in enumerate(((1.92, 0.37, ink), (1.81, 0.27, base), (1.82, 0.062, ink))):
            outward(g.patch("Insignia bar", lambda u, v: at(lerp(-w, w, u) * r, lerp(-h, h, v) * r, gap + 0.0005 * i), paint, 12, 2), face)["flat"] = True
    disc(g, at, r, ink, gap + 0.0016)
    points = [(k * r * sin(-i * pi / 5), k * r * cos(-i * pi / 5)) for i in range(10) for k in (0.37 if i % 2 else 0.90,)]
    rim = [(lerp(p[0], q[0], j / bend), lerp(p[1], q[1], j / bend)) for p, q in zip(points, points[1:] + points[:1]) for j in range(bend)]
    n = len(rim)
    star = [at(0, 0, gap + 0.0022)] + [at(x * j / bend, y * j / bend, gap + 0.0022) for j in range(1, bend + 1) for x, y in rim]
    faces = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)] + [(1 + j * n + i, 1 + (j + 1) * n + i, 1 + (j + 1) * n + (i + 1) % n, 1 + j * n + (i + 1) % n) for j in range(bend - 1) for i in range(n)]
    outward(g.mesh("Star", star, faces, base), face)["flat"] = True


def on_wing(wing, y, u, face=1):
    """A wing's skin as (across, up) with the nose up, centred on span y and chord u, for markings."""
    front, chord = sample(wing.rows, y)[:2]
    x = front - chord * u

    def at(a, b, gap):
        t = y - wing.sign * face * a
        f, c = sample(wing.rows, t)[:2]
        return wing.at(t, (f - x - b) / c, face, gap)

    return at


def wing_text(g, wing, text, y, u, width, paint="Seal", face=1, gap=0.0020, curve=2):
    at = on_wing(wing, y, u, face)
    obj = letters(g, text, width, lambda a, b: at(a, b, gap), paint, curve)
    return outward(obj, Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0)))


def blotch(g, surface, u, v, ru, rv, paint, seed=0, gap=0.0007, halo=None):
    """A patch of camouflage on a surface, with a halo of a paint between its own and the skin's to soften its edge."""
    if halo:
        blotch(g, surface, u, v, ru * 1.13, rv * 1.13, halo, seed, gap * 0.6)
    edge = lambda a: 1 + 0.20 * sin(2 * a + seed * 1.7) + 0.13 * sin(3 * a + seed * 2.9) + 0.07 * sin(5 * a + seed * 0.7)
    n, m = 44, 7
    verts = [surface(u, v, gap)] + [surface(u + ru * j / m * edge(i * tau / n) * cos(i * tau / n), v + rv * j / m * edge(i * tau / n) * sin(i * tau / n), gap) for j in range(1, m + 1) for i in range(n)]
    faces = [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)] + [(1 + j * n + i, 1 + (j + 1) * n + i, 1 + (j + 1) * n + (i + 1) % n, 1 + j * n + (i + 1) % n) for j in range(m - 1) for i in range(n)]
    obj = g.mesh("Camouflage", verts, faces, paint, True)
    obj["flat"] = True
    return outward(obj, normal(surface, u, v)[1])


def fan(g, x, centre, r, blades=22, paint="Titanium", hub="Launcher", face=1):
    """A jet engine's face: its blades and spinner, looking along +x (or -x)."""
    y, z = centre
    turned(g, "Fan case", [(x - face * 0.004, r * 1.02), (x - face * 0.0045, 0.0005)], "MissileBlack", 40, (0, y, z), caps=False)
    pile = Pile()
    for i in range(blades):
        a = i * tau / blades
        at = lambda q, d, dx: (x + face * dx, y + q * cos(a + d), z + q * sin(a + d))
        pile.add([at(r * 0.26, -0.10, 0), at(r * 0.98, -0.02, -0.001), at(r * 0.98, 0.19, 0.006), at(r * 0.26, 0.20, 0.005)], [(0, 1, 2, 3), (3, 2, 1, 0)])
    pile.done(g, "Fan blades", paint)
    turned(g, "Fan spinner", [(x - face * 0.002, r * 0.30), (x + face * r * 0.16, r * 0.24), (x + face * r * 0.40, r * 0.10), (x + face * r * 0.46, 0.0005)], hub, 24, (0, y, z))


def bore(g, name, rings, paint, smooth=True):
    """The inside of a duct: a loft whose faces look inwards."""
    n = len(rings[0])
    obj = g.loft(name, rings, paint, False)
    obj.data.update()
    middle = sum((Vector(p) for p in rings[0]), Vector()) / n
    f = obj.data.polygons[0]
    if f.normal.dot(f.center - middle) > 0:
        obj.data.flip_normals()
    return obj


def tile(g, name, surface, outline, paint, gap=0.0014, up=(0, 0, 1), m=7, step=0.03):
    """A painted area of any convex outline of (u, v), cut finely enough to follow the surface it lies on."""
    cu, cv = (sum(p[i] for p in outline) / len(outline) for i in (0, 1))
    verts, faces = [], []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        n = max(1, math.ceil(math.dist(a, b) / step))
        for q in range(n):
            first = len(verts)
            verts += [surface(lerp(cu, lerp(a[0], b[0], t / n), r / m), lerp(cv, lerp(a[1], b[1], t / n), r / m), gap) for r in range(m + 1) for t in (q, q + 1)]
            faces += [(first + 2 * r, first + 2 * r + 2, first + 2 * r + 3, first + 2 * r + 1) for r in range(m)]
    obj = g.mesh(name, verts, faces, paint, True)
    bm = bmesh.new()  # one smooth sheet, so that it shines like the skin under it
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj["flat"] = True
    return outward(obj, Vector(up))


def cast(obj, origin, u, v):
    """The skin of `obj` as a surface of (across, up), seen from `origin` along -(u x v)."""
    tree = BVHTree.FromPolygons([p.co for p in obj.data.vertices], [tuple(f.vertices) for f in obj.data.polygons])
    origin, u, v = Vector(origin), Vector(u).normalized(), Vector(v).normalized()
    way = v.cross(u)

    def at(a, b, gap):
        return tree.ray_cast(origin + a * u + b * v, way)[0] - way * gap
    return at


def twill(g, surface, outline, holes=(), size=5.0, paint="Weave", lift=0.3):
    """The weave of a carbon plate: short threads, stepped from row to row, over a flat outline and clear of its holes."""
    inside = lambda ring, u, v: sum((a[1] > v) != (b[1] > v) and u < a[0] + (v - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in zip(ring, ring[1:] + ring[:1])) % 2
    (u0, u1), (v0, v1) = ([fn(p[i] for p in outline) for fn in (min, max)] for i in (0, 1))
    pile = Pile()
    for j in range(int((v1 - v0) / (0.36 * size)) + 1):
        for i in range(int((u1 - u0) / size) + 1):
            u, v = u0 + size * (i + j * 0.25 % 1), v0 + size * 0.36 * j
            quad = [(u + a * size, v + b * size) for a, b in ((0, 0), (0.60, 0), (0.70, 0.25), (0.10, 0.25))]
            if all(inside(outline, *p) and not any(inside(h, *p) for h in holes) for p in quad):
                pile.add([surface(*p, lift) for p in quad], [(0, 1, 2, 3)])
    return outward(pile.done(g, "Carbon weave", paint, flat=True), Vector(surface(u0, v0, 1)) - Vector(surface(u0, v0, 0)))


def quiet(g, size=0.075):
    """Small fittings cast no contact shadow: it would smear over the wide faces of the skin they stand on."""
    for obj in g.parts:
        if max(obj.dimensions) < size:
            obj["flat"] = True


def ring_of(x, w, h, z, n=48, e=1.0, rake=0.0, y=0):
    """An oval ring across the airframe; `rake` leans its top forward."""
    shape = lambda v: math.copysign(abs(v) ** e, v)
    return [(x + rake * h * shape(sin(i * tau / n)), y + w * shape(cos(i * tau / n)), z + h * shape(sin(i * tau / n))) for i in range(n)]


def round_seams(g, hull, xs, seam, a0=0.0, a1=tau, bolts=36, width=0.0024):
    """Joints right round a hull, with a row of fasteners behind each."""
    body = hull.point
    seams(g, body, [[(x, lerp(a0, a1, i / 48)) for i in range(49)] for x in xs], width, seam)
    if bolts:
        fasteners(g, body, [(x - 0.007, lerp(a0, a1, (i + 0.5) / bolts)) for x in xs for i in range(bolts)], 0.0015)


def both_sides(a0, a1):
    """An angle range on the port side and its mirror on the starboard side."""
    return ((1, a0, a1), (-1, pi - a1, pi - a0))


def w_below(wing, c):
    """Whether a face's centre lies on the lower side of a wing."""
    return c.z < sample(wing.rows, max(wing.rows[0][0], min(wing.rows[-1][0], abs(c.y))))[2]


def k_ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def louvres(g, surface, u0, u1, v0, v1, n, paint, rise=0.0036):
    """A bank of slats across `u`, each lifted at its rear edge."""
    pile = Pile()
    step = (u1 - u0) / n
    for i in range(n):
        pts = [Vector(surface(u0 + step * (i + t), lerp(v0, v1, j / 4), gap)) for t, gap in ((0, 0.0004), (0.62, rise)) for j in range(5)]
        pile.add(pts, [(j, j + 1, j + 6, j + 5) for j in range(4)] + [(j + 5, j + 6, j + 1, j) for j in range(4)])
    return pile.done(g, "Cooling louvres", paint)


def rounded(u0, u1, v0, v1, r=0.25, n=5):
    """The outline of a door with rounded corners; `r` is a share of its shorter side."""
    r *= min(abs(u1 - u0), abs(v1 - v0))
    out = []
    for cu, cv, a in ((u1 - r, v1 - r, 0), (u0 + r, v1 - r, 1), (u0 + r, v0 + r, 2), (u1 - r, v0 + r, 3)):
        out += [(cu + r * cos((a + i / n) * pi / 2), cv + r * sin((a + i / n) * pi / 2)) for i in range(n + 1)]
    return [*out, out[0]]


@landing_gear
def skids(g, x0, x1, y, floor, crossings, r, paint, shoe="Steel"):
    """A pair of landing skids and the bowed tubes that carry them. `crossings` are (x, y, z) where a tube meets the belly."""
    for f in (1, -1):
        rise = r * 4.5
        g.line("Skid", curve([(x0, f * y, floor), (lerp(x0, x1, 0.5), f * y, floor), (x1 - rise * 1.6, f * y, floor), (x1 - rise * 0.5, f * y, floor + rise * 0.30), (x1, f * y, floor + rise)], 6), r, paint, 14)
        g.ball("Skid cap", (x0, f * y, floor), (r * 0.7, r * 1.02, r * 1.02), "Seal", 14, 8)
        for a, b in ((0.04, 0.24), (0.42, 0.60), (0.70, 0.88)):
            g.box("Skid shoe", (lerp(x0, x1, (a + b) / 2), f * y, floor - r * 0.86), ((x1 - x0) * (b - a), r * 1.5, r * 0.5), shoe, r * 0.12)
        for x, inner, z in crossings:
            foot = Vector((x, f * y, floor + r * 0.9))
            g.line("Skid tube", curve([(x, 0, z), (x, f * inner, z - r * 0.3), (x, f * lerp(inner, y, 0.62), lerp(z, floor, 0.42)), foot], 7), r * 0.92, paint, 14)
            g.box("Skid saddle", foot, (r * 4.2, r * 2.7, r * 1.9), paint, r * 0.4)
            g.torus("Skid clamp", (x, f * inner, z - r * 0.3), (0, 1, -0.2), r * 1.0, r * 0.28, "Steel", 20, 6)
            for d in (1, -1):
                g.tube("Saddle bolt", foot + Vector((d * r * 1.5, 0, r * 0.8)), foot + Vector((d * r * 1.5, 0, r * 1.25)), r * 0.28, "Bolt", n=6)


def rotor_head(g, centre, r, chord, blades, sign, root, paint="Carbon", tip="Ice", grip="Alloy", bulbs=False, drop=0.0, offset=pi / 4, cone=0.03):
    """A helicopter's main rotor: twisted blades on grips around a bolted hub, with the links down to its swashplate."""
    start = len(g.parts)
    h = chord * 0.30
    for i in range(blades):
        with placed(g, Matrix.Rotation(offset + i * tau / blades, 4, "Z")):
            rows = [(r * t, chord * (0.30 - 0.03 * t) * c, chord * c, cone * r * t * t, chord * w) for t, c, w in ((root, 0.62, 0.17), (root * 1.35, 1.0, 0.115), (0.30, 1.0, 0.105), (0.55, 1.0, 0.100), (0.80, 1.0, 0.095), (0.955, 1.0, 0.09), (0.985, 0.88, 0.07), (1.0, 0.62, 0.03))]
            w = g.wing(rows, paint, 1, "Rotor blade", None, borders=[r * (0.32 + 0.08 * j) for j in range(8)])
            for face in (1, -1):
                w.stripe(0.955 * r, 0.985 * r, 0.02, 0.98, tip, face, 0.0008, "Tip band")
                w.stripe(root * 1.5 * r, 0.95 * r, 0.0, 0.05, "Steel", face, 0.0007, "Leading edge strip")
                seams(g, lambda y, u, gap, face=face: w.at(y, u, face, gap), [[(r * t, 0.06), (r * t, 0.96)] for t in (root * 1.5, 0.52)] + [[(root * 1.5 * r, 0.80), (0.95 * r, 0.80)]], 0.0014, "Steel", 0.0010, 0.08)
            g.box("Trim tab", (chord * -0.76, 0.72 * r, cone * r * 0.52), (chord * 0.14, r * 0.07, 0.0012), "Steel")
            near = root * r
            g.box("Hub arm", (0, near * 0.42, 0), (h * 1.7, near * 0.72, h * 0.46), grip, h * 0.14)
            for d in (1, -1):  # the grip's two cheeks, pinned through the blade's root
                g.box("Blade grip", (0, near * 0.95, d * h * 0.42), (h * 1.5, near * 0.62, h * 0.26), "Pewter", h * 0.08)
            for y in (0.76, 1.02, 1.14):
                for d in (1, -1) if y > 1 else (0,):
                    g.tube("Grip pin", (d * h * 0.36, near * y, -h * 0.72), (d * h * 0.36, near * y, h * 0.72), h * 0.17, "Bolt", n=10)
            if bulbs:  # lag dampers
                with placed(g, Matrix.Translation((h * 1.15, near * 0.56, 0)) @ Matrix.Rotation(pi / 2, 4, "Z")):
                    turned(g, "Lag damper", [(-h * 1.5, h * 0.2), (-h * 1.2, h * 0.55), (-h * 0.3, h * 0.72), (h * 0.3, h * 0.72), (h * 1.2, h * 0.5), (h * 1.5, h * 0.2)], "Seal", 20)
                    for x in (-0.35, 0.0, 0.35):
                        g.torus("Damper rib", (h * x, 0, 0), (1, 0, 0), h * 0.72, h * 0.07, "Pewter", 20, 5)
            g.box("Pitch horn", (h * 1.35, near * 0.80, -h * 0.1), (h * 1.7, h * 0.5, h * 0.34), grip, h * 0.1)
            if drop:
                low, high = Vector((h * 1.7, near * 0.52, -drop)), Vector((h * 2.0, near * 0.80, -h * 0.1))
                g.tube("Pitch link", low, high, h * 0.13, "Alloy", n=10)
                for c in (low, high):
                    g.ball("Rod end", c, (h * 0.24, h * 0.24, h * 0.24), "Steel", 12, 8)
                g.tube("Link nut", low.lerp(high, 0.2), low.lerp(high, 0.34), h * 0.20, "Bolt", n=6)
    for z0, z1, q0, q1, m in ((-0.62, -0.30, 1.25, 1.35, "Steel"), (-0.30, 0.30, 1.42, 1.42, grip), (0.30, 0.55, 1.30, 1.05, "Pewter"), (0.55, 0.95, 0.72, 0.60, "Steel"), (0.95, 1.12, 0.50, 0.30, "Bolt")):
        g.tube("Rotor hub", (0, 0, h * z0), (0, 0, h * z1), h * q0, m, h * q1, 32)
    for i in range(blades * 2):
        a = offset + (i + 0.5) * tau / (blades * 2)
        g.tube("Hub bolt", (h * 1.08 * cos(a), h * 1.08 * sin(a), h * 0.32), (h * 1.08 * cos(a), h * 1.08 * sin(a), h * 0.58), h * 0.13, "Bolt", n=6)
    if drop:
        g.tube("Rotor mast", (0, 0, -drop * 1.25), (0, 0, -h * 0.5), h * 0.52, "Alloy", n=24)
        g.tube("Swashplate", (0, 0, -drop - h * 0.25), (0, 0, -drop), h * 1.9, "Steel", h * 1.75, 32)
    g.rotor(start, centre, "Z", sign)


def tail_rotor(g, centre, r, chord, sign, paint="BatWhite", stripes=("Red", "Ice"), side=1, offset=0.5):
    """A two-bladed tail rotor on the `side` of its boom, and the gearbox behind it."""
    start = len(g.parts)
    h = chord * 0.34
    for i in range(2):
        with placed(g, Matrix.Rotation(offset + i * pi, 4, "Z")):
            rows = [(r * t, chord * 0.32 * c, chord * c, 0, chord * w) for t, c, w in ((0.20, 0.60, 0.13), (0.30, 1.0, 0.10), (0.65, 1.0, 0.09), (0.96, 1.0, 0.08), (1.0, 0.75, 0.03))]
            w = g.wing(rows, paint, 1, "Tail blade", None, borders=[r * t for t in (0.42, 0.54, 0.78, 0.88)])
            for face in (1, -1):
                for a, b, m in ((0.40, 0.55, stripes[0]), (0.68, 0.82, stripes[0]), (0.93, 0.985, stripes[1])):
                    w.stripe(a * r, b * r, 0.02, 0.98, m, face, 0.0007, "Warning band")
            g.box("Tail grip", (0, r * 0.17, 0), (h * 1.1, r * 0.22, h * 0.8), "Alloy", h * 0.15)
            g.tube("Tail pitch link", (h * 0.9, r * 0.17, 0), (h * 0.5, r * 0.10, h * 1.5), h * 0.14, "Steel", n=8)
            for y in (0.13, 0.23):
                g.tube("Tail bolt", (0, r * y, -h * 0.6), (0, r * y, h * 0.6), h * 0.17, "Bolt", n=6)
    for z0, z1, q, m in ((-1.2, 1.0, 0.62, "Steel"), (1.0, 1.7, 0.95, "Alloy"), (1.7, 2.1, 0.45, "Bolt")):
        g.tube("Tail hub", (0, 0, h * z0), (0, 0, h * z1), h * q, m, n=20)
    if side > 0:  # the join turns z towards -y
        for obj in g.parts[start:]:
            obj.data.transform(Matrix.Rotation(pi, 4, "X"))
    g.rotor(start, centre, "Y", sign)
    x, y, z = centre
    for a, b, q0, q1, m in ((0.35, 0.95, 0.75, 0.6, "Alloy"), (0.95, 1.75, 1.35, 1.0, "Pewter")):
        g.tube("Tail gearbox", (x, y - side * h * 2 * a, z), (x, y - side * h * 2 * b, z), h * q0, m, h * q1, 24)


def sheet(origin, u, v):
    """A flat surface through `origin`, spanned by two directions, that faces u x v."""
    origin, u, v = Vector(origin), Vector(u), Vector(v)
    n = u.cross(v).normalized()
    return lambda a, b, gap: origin + a * u + b * v + gap * n


def eased(outline, r, n=3):
    """A closed outline with its corners rounded to `r`."""
    ring = []
    for a, p, b in zip(outline[-1:] + outline[:-1], outline, outline[1:] + outline[:1]):
        a, p, b = Vector(a), Vector(p), Vector(b)
        c, d = (p + (q - p).normalized() * min(r, (q - p).length * 0.45) for q in (a, b))
        ring += [(1 - t) ** 2 * c + 2 * t * (1 - t) * p + t * t * d for t in (i / n for i in range(n + 1))]
    return ring


def prism(g, name, outline, x0, x1, paint, lean=(0.0, 0.0), r=0.004, n=3, trim=0.004):
    """A (y, z) outline drawn along x, its corners rounded to `r` and its ends eased by `trim`. Each end leans by a share of its height."""
    ring = eased(outline, r, n)
    mid = sum(ring, Vector((0, 0))) / len(ring)
    size = max((p - mid).length for p in ring)
    way = 1 if x1 > x0 else -1
    rings = []
    for x, k, tilt in ((x0, 1 - trim / size, lean[0]), (x0 + way * trim, 1, lean[0]), (x1 - way * trim, 1, lean[1]), (x1, 1 - trim / size, lean[1])):
        rings.append([(x + tilt * (p.y - mid.y), *(mid + (p - mid) * k)) for p in ring])
    return crisp(recalc(g.loft(name, rings, paint)), 28)


def stack(g, name, outline, levels, paint, degrees=12):
    """An upright solid with the plan `outline` of (x, y), from (height, share of the plan) levels."""
    return crisp(recalc(g.loft(name, [[(x * q, y * q, z) for x, y in outline] for z, q in levels], paint)), degrees)


def vanes(g, r, rows, count, sign, paint, offset, pitch, stations, finish):
    """Propeller blades around z from the (radius, leading edge, chord, height, thickness) rows of one, twisted so that every
    station advances alike. `finish` paints each blade before it is twisted."""
    for i in range(count):
        first = len(g.parts)
        finish(g.wing(rows, paint, 1, "Propeller blade", None, borders=[r * (0.2 + 0.75 * j / stations) for j in range(stations)]))
        turn = Matrix.Rotation(offset + i * tau / count, 4, "Z")
        for obj in g.parts[first:]:
            for v in obj.data.vertices:
                a = math.atan(pitch / tau / max(0.10, v.co.y / r))
                x, z = v.co.x, v.co.z
                v.co.x, v.co.z = x * cos(a) - z * sin(a), x * sin(a) + z * cos(a)
            obj.data.transform(turn if sign > 0 else turn @ Matrix.Diagonal((-1, 1, 1, 1)))
            if sign < 0:
                obj.data.flip_normals()


def propeller(g, centre, r, chord, blades, sign, paint="PropWood", edge="PropDark", axis="X", offset=0.4, pitch=0.9, hub="Alloy", front=-1, bolts=6, stations=15):
    """A propeller with twisted blades, a clamped hub and its bolts. `pitch` is the advance per turn in radii, and `front` the side its bolts show on."""
    start = len(g.parts)
    rows = [(r * t, chord * a, chord * c, 0, chord * w) for t, a, c, w in ((0.05, 0.26, 0.52, 0.26), (0.13, 0.36, 0.68, 0.20), (0.28, 0.50, 1.00, 0.13), (0.50, 0.48, 0.96, 0.10), (0.72, 0.42, 0.78, 0.085), (0.88, 0.35, 0.56, 0.075), (0.96, 0.28, 0.40, 0.06), (1.0, 0.17, 0.17, 0.03))]

    def finish(w):
        for face in (1, -1):
            w.stripe(0.45 * r, 0.97 * r, 0.0, 0.085, edge, face, 0.0006, "Leading edge guard")
            w.stripe(0.90 * r, 0.95 * r, 0.09, 0.98, edge, face, 0.0006, "Tip band")

    vanes(g, r, rows, blades, sign, paint, offset, pitch, stations, finish)
    q = max(0.075 * r, 0.42 * chord)
    for z0, z1, k, m in ((-0.42, 0.42, 0.98, paint), (0.42, 0.56, 0.94, hub), (-0.56, -0.42, 0.94, hub), (0.56 * front, 0.86 * front, 0.42, "Steel"), (0.86 * front, 1.04 * front, 0.24, "Bolt")):
        g.tube("Propeller hub", (0, 0, q * z0), (0, 0, q * z1), q * k, m, n=28)
    for i in range(bolts):
        a = i * tau / bolts
        x, y = q * 0.68 * cos(a), q * 0.68 * sin(a)
        g.tube("Propeller bolt", (x, y, q * 0.56 * front), (x, y, q * 0.74 * front), q * 0.13, "Bolt", n=6)
    g.rotor(start, centre, axis, sign)


def boxer(g, centre, s, roll=0.0, pipes=True, case="Alloy"):
    """A flat-twin piston engine ahead of a pusher propeller, `s` from its shaft to each cylinder head: finned cylinders,
    plugs and leads, carburettor and filter, exhaust cans."""
    with placed(g, Matrix.Translation(centre) @ Matrix.Rotation(roll, 4, "X") @ Matrix.Scale(s, 4)):
        turned(g, "Crankcase", [(0.34, 0.15), (0.34, 0.27), (0.12, 0.31), (-0.14, 0.31), (-0.28, 0.25), (-0.34, 0.17), (-0.60, 0.14)], case, 32)
        turned(g, "Propeller flange", [(-0.58, 0.20), (-0.66, 0.20)], "Steel", 28)
        turned(g, "Case joint", [(0.012, 0.325), (-0.012, 0.325)], "Pewter", 32)
        for i in range(8):
            a = (i + 0.5) * tau / 8
            turned(g, "Case bolt", [(0.04, 0.026), (-0.05, 0.026)], "Bolt", 6, (0, 0.335 * cos(a), 0.335 * sin(a)))
        for y in (1, -1):
            for z in (1, -1):
                g.tube("Engine mount", (0.28, y * 0.17, z * 0.17), (0.74, y * 0.27, z * 0.27), 0.034, "Steel", n=12)
                g.tube("Mount rubber", (0.60, y * 0.24, z * 0.24), (0.74, y * 0.27, z * 0.27), 0.062, "Rubber", n=16)
            g.tube("Cylinder", (0, y * 0.24, 0), (0, y * 0.80, 0), 0.165, "Pewter", n=24)
            for i in range(9):
                r = 0.245 if i > 1 else 0.215
                g.tube("Cooling fin", (0, y * (0.33 + 0.053 * i), 0), (0, y * (0.349 + 0.053 * i), 0), r, case, n=28)
            g.tube("Cylinder head", (0, y * 0.80, 0), (0, y * 0.92, 0), 0.215, case, 0.150, 28)
            for i in range(5):
                g.box("Head fin", ((i - 2) * 0.072, y * 0.91, 0), (0.018, 0.10, 0.30), case)
            g.tube("Spark plug", (0, y * 0.90, 0), (0, y * 1.02, 0), 0.036, "Ice", n=12)
            g.tube("Plug cap", (0, y * 1.00, 0), (0, y * 1.09, 0), 0.055, "Seal", 0.040, 14)
            g.line("Plug lead", curve([(0, y * 1.07, 0), (0.12, y * 1.04, 0.14), (0.26, y * 0.70, 0.32), (0.40, y * 0.24, 0.30)], 5), 0.022, "RedTag", 7)
            g.line("Inlet pipe", curve([(0.10, y * 0.62, 0.16), (0.16, y * 0.48, 0.34), (0.20, y * 0.16, 0.42)], 5), 0.055, "Rubber", 12)
            if pipes:
                g.line("Exhaust stub", curve([(-0.04, y * 0.60, -0.16), (-0.04, y * 0.60, -0.34), (0.02, y * 0.50, -0.46)], 5), 0.062, "Burnt", 14)
                turned(g, "Exhaust can", [(0.42, 0.05), (0.38, 0.115), (-0.24, 0.115), (-0.28, 0.05)], "Titanium", 24, (0, y * 0.44, -0.50))
                for x in (0.30, 0.07, -0.16):
                    g.torus("Can band", (x, y * 0.44, -0.50), (1, 0, 0), 0.115, 0.010, "Steel", 24, 5)
                g.tube("Exhaust tip", (-0.26, y * 0.44, -0.50), (-0.44, y * 0.44, -0.55), 0.040, "Burnt", n=14)
                g.tube("Exhaust hole", (-0.439, y * 0.44, -0.55), (-0.443, y * 0.44, -0.551), 0.030, "MissileBlack", n=12)
        g.box("Carburettor", (0.20, 0, 0.44), (0.22, 0.24, 0.20), "Titanium", 0.025)
        g.tube("Air filter", (0.20, 0, 0.54), (0.20, 0, 0.80), 0.135, "Seal", n=24)
        for i in range(5):
            g.torus("Filter pleat", (0.20, 0, 0.575 + 0.048 * i), (0, 0, 1), 0.136, 0.011, "Launcher", 24, 5)
        g.tube("Filter cap", (0.20, 0, 0.80), (0.20, 0, 0.83), 0.142, "Steel", n=24)
        g.box("Ignition unit", (0.48, 0, 0.30), (0.12, 0.40, 0.16), "Launcher", 0.02)
        g.line("Fuel line", curve([(0.20, 0.12, 0.42), (0.34, 0.22, 0.38), (0.60, 0.20, 0.10)], 5), 0.018, "Wire", 7)


def knob(g, surface, u, v, r=0.007, high=0.008, paint="Seal", cap=None):
    """A round fastener that stands on a surface, slotted or with a smaller cap."""
    c, n = normal(surface, u, v)
    g.tube("Knob base", c - n * 0.001, c + n * high * 0.35, r * 1.25, paint, r * 1.15, 18)
    g.tube("Knob", c + n * high * 0.35, c + n * high, r, paint, r * 0.85, 16)
    if cap:
        g.tube("Knob cap", c + n * high, c + n * high * 1.12, r * 0.45, cap, n=10)


def linkage(g, wing, y, hinge, reach=0.05, high=0.018, face=1, paint="Seal"):
    """The horn on a control surface and the rod that moves it from a slot in the wing."""
    chord = sample(wing.rows, y)[1]
    up = Vector((0, 0, face))
    a, b = (Vector(wing.at(y, hinge + d / chord, face, 0)) for d in (-reach, high * 0.5))
    g.box("Servo slot", a + up * 0.0006, (reach * 0.42, reach * 0.12, 0.0012), "MissileBlack")
    g.tube("Servo arm", a, a + up * high * 0.72, high * 0.10, paint, n=8)
    fin = [(high * 0.55, 0), (-high * 0.62, high * 1.0), (-high * 0.95, high * 0.95), (-high * 0.75, 0)]
    with placed(g, Matrix.Translation(b) @ Matrix.Diagonal((1, 1, face, 1))):
        plate(g, "Control horn", fin, high * 0.16, paint, 0.1)
    end = b + Vector((-high * 0.70, 0, face * high * 0.80))
    g.tube("Control rod", a + up * high * 0.66, end, high * 0.075, "Alloy", n=8)
    for c in (a + up * high * 0.66, end):
        g.ball("Rod end", c, (high * 0.13,) * 3, "Steel", 10, 6)


def flag(g, at, wide, high, paints):
    """Level bands of colour on a surface at(across, up, gap), first paint on top."""
    face = (Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))).normalized()
    n = len(paints)
    for i, paint in enumerate(paints):
        outward(g.patch("Flag", lambda u, v, i=i: at(lerp(-wide / 2, wide / 2, u), high * (0.5 - (i + v) / n), 0.0018), paint, 8, 3), face)["flat"] = True


def facing(at):
    return (Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0))).normalized()


def spinner(g, x0, x1, r, y, z, paint, blades, offset):
    """A pointed spinner from the propeller plane x0 to its tip x1, with a collar where each blade leaves it."""
    long = x1 - x0
    turned(g, "Spinner", [(x0 - long * 0.10, r * 0.98), (x0, r), (x0 + long * 0.22, r * 0.93), (x0 + long * 0.50, r * 0.70), (x0 + long * 0.78, r * 0.38), (x0 + long * 0.95, r * 0.12), (x1, 0.0005)], paint, 36, (0, y, z))
    g.torus("Spinner joint", (x0 - long * 0.04, y, z), (1, 0, 0), r * 1.0, r * 0.022, "Steel", 40, 5)
    for i in range(blades):
        a = offset + i * tau / blades
        c = Vector((x0 + long * 0.10, y + r * 0.90 * cos(a), z + r * 0.90 * sin(a)))
        g.tube("Blade collar", c, c + Vector((0, cos(a), sin(a))) * r * 0.24, r * 0.22, "Steel", n=18)


def stub(g, a, way, r, long, paint="Burnt"):
    """An exhaust stub that opens along `way`."""
    a, way = Vector(a), Vector(way).normalized()
    u = way.orthogonal().normalized()
    v = way.cross(u)
    rings = [[a + way * d + q * (cos(i * tau / 24) * u + sin(i * tau / 24) * v) for i in range(24)] for d, q in ((-long * 0.4, r), (long, r), (long * 1.03, r * 0.86), (long * 0.1, r * 0.84))]
    g.loft("Exhaust stub", rings, paint, False, False)
    g.mesh("Exhaust throat", rings[-1], [tuple(range(24)), tuple(range(23, -1, -1))], "MissileBlack")
    g.torus("Exhaust collar", a + way * long * 0.12, way, r * 1.04, r * 0.10, "Steel", 24, 6)


def probe(g, a, b, r, paint, vane=0.5):
    """An air-data boom from `a` to its tip `b`, with a pair of vanes on it."""
    a, b = Vector(a), Vector(b)
    g.tube("Air-data boom", a, a.lerp(b, 0.62), r, paint, r * 0.72, 16)
    g.tube("Air-data probe", a.lerp(b, 0.62), b, r * 0.66, "Alloy", r * 0.28, 12)
    for t, axis in ((vane, Vector((0, 0, 1))), (vane + 0.12, Vector((0, 1, 0)))):
        c = a.lerp(b, t)
        g.torus("Vane collar", c, b - a, r * 1.0, r * 0.25, "Steel", 16, 5)
        g.tube("Vane shaft", c, c + axis * r * 3.6, r * 0.24, "Alloy", n=8)
        g.box("Vane", c + axis * r * 3.6 - Vector((r * 1.7, 0, 0)), (r * 4.4, r * 0.3 if axis.z else r * 1.9, r * 1.9 if axis.z else r * 0.3), "Seal")


def dome(g, c, r, paint="BatWhite", flat=0.62):
    g.tube("Antenna plate", Vector(c) - Vector((0, 0, 0.0015)), Vector(c) + Vector((0, 0, 0.0008)), r * 1.18, "Pewter", n=26)
    g.ball("Antenna dome", c, (r, r, r * flat), paint, 18, 8)


def strobe(g, c, up=1, r=0.0062, paint="Red"):
    c = Vector(c)
    g.tube("Strobe base", c - Vector((0, 0, up * 0.003)), c + Vector((0, 0, up * 0.003)), r * 1.25, "Alloy", n=16)
    g.ball("Strobe", c + Vector((0, 0, up * 0.003)), (r, r, r * 1.15), paint, 12, 6)


def fairing(g, c, long, r, paint, name="Actuator fairing"):
    """A teardrop along the flow, over a hinge or an actuator."""
    Hull(g, name, [(c[0] + long * t, r * q, r * q, r * q, c[2], 1, 1) for t, q in ((-0.55, 0.08), (-0.40, 0.45), (-0.12, 0.85), (0.15, 1), (0.36, 0.80), (0.50, 0.08))], paint, 2, 12, c[1]).obj["flat"] = True


def open_root(wing):
    """Take the cap off the root of a half that meets its twin, so the skin runs on across the join."""
    mesh = wing.obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(abs(v.co.y) < 1e-6 for v in f.verts)], context="FACES_ONLY")
    bm.to_mesh(mesh)
    bm.free()


def on_fin(fin, z, u, face):
    """A fin's skin as a surface of (aft, up) about height z and chord u."""
    chord = sample(fin.rows, z)[1]
    return lambda a, b, gap: fin.at(z + b, u + a / chord, face, gap)


def drains(g, body, spots):
    for x, a in spots:
        c = Vector(body(x, a))
        g.tube("Drain mast", c + Vector((0, 0, 0.002)), c + Vector((-0.009, 0, -0.014)), 0.0021, "Alloy", 0.0015, 8)


@landing_gear
def strap(g, path, root, tip, paint, flow=(1, 0, 0)):
    """A flat spring strap bent along `path`, its width along `flow`, from `root` to `tip` (half width, half depth)."""
    path, flow = curve(path, 6), Vector(flow)
    rings = []
    for i, c in enumerate(path):
        deep = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).cross(flow).normalized()
        a, b = (lerp(root[j], tip[j], i / (len(path) - 1)) for j in (0, 1))
        rings.append([c + flow * a * math.copysign(abs(cos(t)) ** 0.7, cos(t)) + deep * b * math.copysign(abs(sin(t)) ** 0.7, sin(t)) for t in (j * tau / 20 for j in range(20))])
    recalc(g.loft("Spring leg", rings, paint))
    return path


@landing_gear
def spring_leg(g, path, hub, r, wide, side, root, tip, paint, spokes=6, rim="Alloy"):
    """A one-piece spring leg bent along `path`, with its brake and wheel at `hub`."""
    path, hub = strap(g, path, root, tip, paint), Vector(hub)
    foot = path[-1]
    g.box("Axle block", foot, (tip[0] * 2.6, tip[1] * 3.4, tip[0] * 2.6), paint, tip[1] * 0.5)
    g.tube("Axle", foot, hub, r * 0.13, "Steel", n=16)
    wheel(g, hub, r, wide, side, spokes, rim)
    for i, q in enumerate((0.50, 0.40)):
        g.tube("Brake disc", hub + Vector((0, -side * wide * (0.46 + 0.08 * i), 0)), hub + Vector((0, -side * wide * (0.51 + 0.08 * i), 0)), r * q, "Titanium" if i else "Steel", n=28)
    g.box("Brake caliper", hub + Vector((r * 0.33, -side * wide * 0.52, r * 0.27)), (r * 0.36, wide * 0.24, r * 0.30), "Launcher", 0.0015)
    back = Vector((-lerp(root[0], tip[0], 0.5) * 1.05, 0, 0))
    g.line("Brake line", [p + back for p in path[2::3]] + [hub + Vector((-r * 0.1, -side * wide * 0.52, r * 0.2))], 0.0014, "Hose", 7)
