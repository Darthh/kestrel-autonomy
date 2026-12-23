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

from fleet_geometry import Section, lerp, sample, smooth_rows

PALETTE = {
    "Training": "2f62a8", "Launcher": "4a5157", "MissileBlack": "1a1c1f",
    "Bay": "cfd3cd", "BayRib": "a9b0a6", "Hose": "23272b", "Wire": "b9893b",
    "Soot": "3c4146", "Burnt": "6d5a4c", "Liner": "97784c", "Titanium": "7f7a74", "CopperPipe": "a5623c", "CopperDark": "6f4029",
    "Weave": "1d2126", "Lens": "1f5e54", "LensBlue": "264a7a", "Gold": "a88c55", "RedTag": "b3262b", "Tyre": "15181b", "Alloy": "b4bbc0",
}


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
    return pile.done(g, name, paint, flat=True)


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


def letters(g, text, width, project, paint):
    """Lettering cut into small enough pieces to bend with the surface it lies on."""
    font = bpy.data.curves.new(text, "FONT")
    font.body, font.resolution_u = text, 2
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
    obj = g.mesh(text, verts, faces, paint)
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


def stencil(g, surface, text, u, v, width, paint="Seal", along_u=True, scale_v=1.0, flip=False, gap=0.0022):
    """Lettering centred on (u, v). `scale_v` turns metres of surface into units of v."""
    if along_u:
        project = lambda a, b: surface(u + (-a if flip else a), v + b * scale_v, gap)
    else:
        project = lambda a, b: surface(u + (-b if flip else b), v - a * scale_v, gap)
    mesh = letters(g, text, width, project, paint).data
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


def wheel(g, centre, r, wide, side=1, spokes=6):
    x, y, z = centre
    g.torus("Tyre", centre, (0, 1, 0), r * 0.74, r * 0.27, "Tyre", 40, 14)
    for k in (-1, 0, 1):  # grooves in the tread
        g.torus("Tread groove", (x, y + k * wide * 0.13, z), (0, 1, 0), r * (1.003 - 0.012 * abs(k)), r * 0.010, "MissileBlack", 40, 4)
    g.tube("Hub", (x, y - wide * 0.34, z), (x, y + wide * 0.34, z), r * 0.56, "Alloy", n=32)
    for s in (1, -1):
        yy = y + s * wide * 0.34
        g.torus("Hub lip", (x, yy, z), (0, 1, 0), r * 0.52, r * 0.028, "Alloy", 32, 8)
        g.tube("Hub well", (x, yy, z), (x, yy + s * 0.0008, z), r * 0.46, "Launcher", n=28)
        for i in range(spokes):
            a = i * tau / spokes
            g.tube("Hub web", (x + r * 0.10 * cos(a), yy + s * 0.0012, z + r * 0.10 * sin(a)), (x + r * 0.46 * cos(a), yy + s * 0.0012, z + r * 0.46 * sin(a)), r * 0.05, "Alloy", n=6)
            g.tube("Hub bolt", (x + r * 0.30 * cos(a + 0.5), yy, z + r * 0.30 * sin(a + 0.5)), (x + r * 0.30 * cos(a + 0.5), yy + s * 0.003, z + r * 0.30 * sin(a + 0.5)), r * 0.035, "Bolt", n=6)
        g.tube("Axle cap", (x, yy, z), (x, yy + s * r * 0.10, z), r * 0.14, "Steel", r * 0.09, n=16)
