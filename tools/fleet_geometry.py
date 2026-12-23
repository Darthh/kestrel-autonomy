"""Surface and paint helpers for Kestrel's illustrative, unarmed Blender fleet.

All shapes use arbitrary scene units. Mesh details are baked into the exported
materials and geometry so the thin WebGL viewer needs no textures or modifiers.
"""

import itertools
import math
from contextlib import contextmanager
from functools import wraps
from math import cos, pi, sin, tau

import bmesh
import bpy
from mathutils import Matrix, Vector

TRIM = {
    "Porcelain": "e4e7e7",
    "Ice": "cfd6d9",
    "Fog": "b6c1ca",
    "Steel": "8797a4",
    "Hull": "adb7c0",
    "Shadow": "556574",
    "Seal": "394650",
    "Charcoal": "202930",
    "Carbon": "151b22",
    "Sole": "0e131b",
    "Ink": "26323f",
    "Mark": "e3edf0",
    "Bolt": "83929c",
    "Trim": "48535e",
    "Copper": "997548",
    "Caution": "efa640",
    "Red": "b34b43",
    "Jade": "36968b",
    "Frost": "86e0e9",
    "Cobalt": "244164",
    "Cerulean": "266d8e",
    "Pewter": "778692",
    "Sand": "c7c5bb",
}


def lerp(a, b, t):
    return a + (b - a) * t


def sample(rows, x):
    """Linearly interpolate the rows of an ordered section table."""
    for a, b in itertools.pairwise(rows):
        if x <= b[0]:
            f = max(0, (x - a[0]) / (b[0] - a[0]))
            return tuple(lerp(u, v, f) for u, v in zip(a[1:], b[1:]))
    return rows[-1][1:]


def smooth_rows(rows, steps):
    """Cubic interpolation through the painted silhouette, preserving extrema."""
    slopes = [[(v - u) / (b[0] - a[0]) for u, v in zip(a[1:], b[1:])] for a, b in itertools.pairwise(rows)]
    tangent = [slopes[0]]
    for a, b in itertools.pairwise(slopes):
        tangent.append([2 * u * v / (u + v) if u * v > 0 else 0 for u, v in zip(a, b)])
    tangent.append(slopes[-1])
    out = []
    for i, (a, b) in enumerate(itertools.pairwise(rows)):
        for k in range(steps):
            t = k / steps
            out.append(
                (
                    lerp(a[0], b[0], t),
                    *(
                        lerp(u, v, t * t * (3 - 2 * t)) + (b[0] - a[0]) * t * (1 - t) * ((1 - t) * du - t * dv)
                        for u, v, du, dv in zip(a[1:], b[1:], tangent[i], tangent[i + 1])
                    ),
                )
            )
    return out + [rows[-1]]


def quad_strip(n, count, close=False):
    return [
        (j * n + i, j * n + (i + 1) % n, ((j + 1) % count) * n + (i + 1) % n, ((j + 1) % count) * n + i)
        for j in range(count if close else count - 1)
        for i in range(n)
    ]


class Section:
    """A loft with reusable surface coordinates for flush seams and markings."""

    def __init__(self, g, name, rows, paint, steps, sides, y, exponent):
        self.g, self.rows, self.sides, self.y, self.exponent = g, smooth_rows(rows, steps), sides, y, exponent
        rings = [self.ring(x) for x, *_ in self.rows]
        self.obj = g.loft(name, rings, paint)

    def point(self, x, a, gap=0):
        r, h, z = sample(self.rows, x)

        def shape(v):
            return math.copysign(abs(v) ** self.exponent, v)

        return (x, self.y + (r + gap) * shape(cos(a)), z + (h + gap) * shape(sin(a)))

    def ring(self, x, gap=0):
        return [self.point(x, i * tau / self.sides, gap) for i in range(self.sides)]

    def band(self, x, width, paint="Steel", gap=0.001, name="Flush collar"):
        rows = [x - width / 2] + [u for u, *_ in self.rows if abs(u - x) < width / 2] + [x + width / 2]
        return self.g.loft(name, [self.ring(u, gap) for u in rows], paint, caps=False)

    def panel(self, name, x0, x1, a0, a1, paint, gap=0.0015):
        self.g.patch(
            name,
            lambda u, v: self.point(lerp(x0, x1, v), lerp(a0, a1, u), gap),
            paint,
            max(2, int(abs(a1 - a0) * 11)),
            max(4, int((x1 - x0) * 30)),
        )

    def hatch(self, x0, x1, a0, a1, paint="Fog", edge="Steel"):
        self.panel("Recess line", x0, x1, a0, a1, edge)
        self.panel("Access panel", x0 + 0.004, x1 - 0.004, a0 + 0.033, a1 - 0.033, paint, 0.0026)


class Wing:
    """Rounded edge with thin paint masks following the wing's upper surface."""

    def __init__(self, g, name, rows, paint, sign, vertical, tip, borders):
        self.rows, self.sign, self.vertical, self.g = rows, sign, vertical, g
        self.start, self.end = rows[0][0], rows[-1][0]
        n = 40
        rings = []
        spans = sorted(set([r[0] for r in rows] + list(borders)))
        for y in [y for i, y in enumerate(spans) if i == 0 or y - spans[i - 1] > 1e-6]:  # twin rings would dent the skin
            rings.append([self.at(y, (1 - cos(tau * i / n)) / 2, 1 if i < n / 2 else -1, 0) for i in range(n)])
        flip = (sign > 0) != vertical
        obj = g.loft(name, rings, paint, flip=flip)
        if tip:
            obj.data.materials.append(g.materials[tip])
            for f in list(obj.data.polygons)[-2 - n : -2]:
                f.material_index = 1
            obj.data.polygons[-1].material_index = 1
        self.obj = obj

    def at(self, y, u, face=1, gap=0.0016):
        front, chord, z, t = sample(self.rows, y)
        h = (
            z
            + t * (face * 2 * math.sqrt(max(0, u * (1 - u))) * (1 - 0.62 * u) + 0.1 * sin(pi * u))
            + face * gap
        )
        x = front - chord * u
        return (x, h, self.sign * y) if self.vertical else (x, self.sign * y, h)

    def stripe(self, y0, y1, u0, u1, paint, face=1, gap=0.0017, name="Paint mask"):
        self.g.patch(
            name,
            lambda a, b: self.at(lerp(y0, y1, a), lerp(u0, u1, b), face, gap),
            paint,
            max(2, int((y1 - y0) * 26)),
            max(2, int((u1 - u0) * 20)),
            (self.sign * face < 0) != self.vertical,
        )

    def seams(self, at, breaks, edge="Steel", fill="Fog", face=1):
        for a, b in itertools.pairwise(breaks):
            self.stripe(a, b, at, 0.98, edge, face)
            self.stripe(a + 0.005, b - 0.005, at + 0.021, 0.965, fill, face, 0.0028)
        for y in breaks:
            self.stripe(y - 0.002, y + 0.002, 0.10, at, edge, face)


def landing_gear(build):
    """Marks a helper whose parts are landing gear."""
    @wraps(build)
    def made(g, *args, **options):
        with g.gear():
            return build(g, *args, **options)
    return made


class Sculpt:
    def __init__(self, solid, materials, parts, spinners):
        self.mesh, self.materials, self.parts, self.spinners = solid, materials, parts, spinners


    @contextmanager
    def gear(self, up=False):
        """Parts built inside belong to one of a model's two versions: gear down, or `up` with the bays shut."""
        start = len(self.parts)
        yield
        for obj in self.parts[start:]:
            if not obj.name.startswith("Gear_"):
                obj.name = ("Stowed_" if up else "Gear_") + obj.name

    def body(self, rows, paint, name="Shell", steps=4, sides=48, y=0, exponent=1):
        return Section(self, name, rows, paint, steps, sides, y, exponent)

    def wing(self, rows, paint, sign=1, name="Wing", tip=None, vertical=False, borders=()):
        return Wing(self, name, rows, paint, sign, vertical, tip, borders)

    def loft(self, name, rings, paint, caps=True, flip=False, close=False):
        n = len(rings[0])
        faces = quad_strip(n, len(rings), close)
        if caps:
            faces.extend([tuple(reversed(range(n))), tuple(range(n * (len(rings) - 1), n * len(rings)))])
        if flip:
            faces = [tuple(reversed(f)) for f in faces]
        obj = self.mesh(name, [v for ring in rings for v in ring], faces, paint, True)
        if caps:
            for idx in (-1, -2):
                obj.data.polygons[idx].use_smooth = False
        return obj

    def patch(self, name, fn, paint, cols, rows, flip=False):
        v = [fn(i / cols, j / rows) for j in range(rows + 1) for i in range(cols + 1)]
        f = []
        for j in range(rows):
            for i in range(cols):
                a = j * (cols + 1) + i
                face = (a, a + 1, a + cols + 2, a + cols + 1)
                f.append(face[::-1] if flip else face)
        return self.mesh(name, v, f, paint, True)

    def box(self, name, center, size, paint, bevel=0, rotation=None):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, vec=size, verts=list(bm.verts))
        if bevel:
            bmesh.ops.bevel(
                bm,
                geom=list(bm.edges),
                offset=min(bevel, 0.48 * min(size)),
                segments=2,
                profile=0.5,  # Blender's default cuts a notch
                affect="EDGES",
                clamp_overlap=True,
            )
        bm.verts.index_update()
        mat = Matrix.Translation(center)
        if rotation is not None:
            mat = mat @ rotation
        verts = [mat @ v.co for v in bm.verts]
        faces = [[v.index for v in f.verts] for f in bm.faces]
        bm.free()
        return self.mesh(name, verts, faces, paint)

    def tube(self, name, a, b, r, paint, end=None, n=16):
        vec = Vector(b) - Vector(a)
        if vec.length < 1e-7:
            raise ValueError(name)
        rot = vec.to_track_quat("Z", "Y")
        circle = [rot @ Vector((cos(i * tau / n), sin(i * tau / n), 0)) for i in range(n)]
        return self.loft(
            name,
            [
                [Vector(pos) + radius * pt for pt in circle]
                for pos, radius in [(a, r), (b, end if end is not None else r)]
            ],
            paint,
        )

    def line(self, name, points, r, paint, n=8):
        rings = []
        points = list(map(Vector, points))
        for i, p in enumerate(points):
            tangent = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
            if i == 0:
                right = tangent.orthogonal().normalized()
            up = tangent.cross(right).normalized()
            right = up.cross(tangent)
            rings.append([p + r * (right * cos(tau * j / n) + up * sin(tau * j / n)) for j in range(n)])
        return self.loft(name, rings, paint)

    def ball(self, name, center, size, paint, n=24, m=12):
        verts = [
            (
                center[0] + cos(i * tau / n) * sin(j * pi / m) * size[0],
                center[1] + sin(i * tau / n) * sin(j * pi / m) * size[1],
                center[2] - cos(j * pi / m) * size[2],
            )
            for j in range(1, m)
            for i in range(n)
        ]
        faces = quad_strip(n, m - 1)
        for pole in (-1, 1):
            ring = 0 if pole < 0 else n * (m - 2)
            faces.extend([(len(verts), ring + i, ring + (i + pole) % n) for i in range(n)])
            verts.append((center[0], center[1], center[2] + pole * size[2]))
        return self.mesh(name, verts, faces, paint, True)

    def torus(self, name, center, axis, radius, thickness, paint, n=36, k=10):
        rot = Vector(axis).to_track_quat("Z", "Y")
        rings = []
        for i in range(n):
            a = i * tau / n
            ring = []
            for j in range(k):
                b = j * tau / k
                r = radius + thickness * cos(b)
                ring.append(Vector(center) + rot @ Vector((r * cos(a), r * sin(a), thickness * sin(b))))
            rings.append(ring)
        return self.loft(name, rings, paint, caps=False, flip=True, close=True)

    def lettering(self, text, width, project, paint="Ink", flip=False):
        """Tessellate once and place each glyph on the same surface as its paint."""
        font = bpy.data.curves.new(text, "FONT")
        font.body = text
        font.resolution_u = 3
        obj = bpy.data.objects.new(text, font)
        bpy.context.scene.collection.objects.link(obj)
        geo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        shape = geo.to_mesh()
        lo, hi = [Vector([fn(v.co[i] for v in shape.vertices) for i in range(3)]) for fn in (min, max)]
        mid = (lo + hi) / 2
        factor = width / (hi.x - lo.x)
        verts = [project((v.co.x - mid.x) * factor, (v.co.y - mid.y) * factor) for v in shape.vertices]
        faces = [tuple(p.vertices)[::-1] if flip else tuple(p.vertices) for p in shape.polygons]
        geo.to_mesh_clear()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(font)
        return self.mesh(text, verts, faces, paint)

    def side_text(self, text, width, center, d, paint="Ink"):
        x, y, z = center
        self.lettering(text, width, lambda u, v: (x - d * u, y, z + v), paint)

    def logo(self, wing, y, width, text="Shield AI", paint="Ink", u=0.42, icon=True):
        # Top lettering reads upright when the nose points up.
        x, chord, _, _ = sample(wing.rows, y)

        def on_wing(a, b):
            t = y - wing.sign * a
            front, c, _, _ = sample(wing.rows, t)
            return wing.at(t, (front - (x - chord * u + b)) / c, 1, 0.004)

        self.lettering(text, width, on_wing, paint)
        if icon:
            for col, row in [(0, 0), (1, 0), (2, 0), (0.5, 1), (1.5, 1), (1, 2)]:
                t = width * 0.057
                a, b = -width * 0.626 + t * (col - 1), t * (1 - row)
                verts = [
                    on_wing(a + i * t, b + j * t)
                    for i, j in [(-0.38, 0.42), (-0.34, -0.27), (0.37, -0.44), (0.32, 0.32)]
                ]
                self.mesh("Mosaic", verts, [(0, 1, 2, 3)], paint)

    def roundel(self, wing, y, r, ink="Seal", base="Ice", u=0.42):
        front, c, _, _ = sample(wing.rows, y)

        def mark(name, points, paint, z):
            def on_wing(a, b):
                t = y - wing.sign * a * r
                x, chord, *_ = sample(wing.rows, t)
                return wing.at(t, (x - front + u * c - b * r) / chord, 1, z)

            pts = [on_wing(*p) for p in points]
            self.mesh(name, pts, [tuple(range(len(pts)))], paint)

        for n, (w, h, color) in enumerate([(1.92, 0.37, ink), (1.81, 0.27, base), (1.82, 0.062, ink)]):
            mark("Insignia bars", [(-w, -h), (w, -h), (w, h), (-w, h)], color, 0.003 + n * 0.0007)
        mark("Roundel", [(cos(i * tau / 36), sin(i * tau / 36)) for i in range(36)], ink, 0.0052)
        mark(
            "Star",
            [
                (r0 * sin(-i * pi / 5), r0 * cos(-i * pi / 5))
                for i in range(10)
                for r0 in [0.37 if i % 2 else 0.88]
            ],
            base,
            0.006,
        )

    def prop(self, center, radius, axis, sign, blades=2, style="pusher", offset=0):
        """Join model blades into a single, pivoted draw batch for the viewer."""
        start = len(self.parts)
        slender = style == "heli"
        w = 0.036 if slender else 0.103 if style == "quad" else 0.14
        chord = w * radius
        for i in range(blades):
            angle = offset + i * tau / blades
            rot = Matrix.Rotation(angle, 4, "Z")
            before = len(self.parts)
            rows = [
                (radius * t, chord * x, chord * c, chord * z, chord * h)
                for t, x, c, z, h in [
                    (0.046, 0.25, 0.5, 0, 0.115),
                    (0.16, 0.40, 0.83, 0.011, 0.104),
                    (0.34, 0.48, 1, 0.026, 0.075),
                    (0.71, 0.45, 0.96 if slender else 0.84, 0.045, 0.061),
                    (0.91, 0.38, 0.91 if slender else 0.59, 0.05, 0.051),
                    (0.985, 0.29, 0.82 if slender else 0.48, 0.053, 0.04),
                    (1, 0.15, 0.59 if slender else 0.26, 0.045, 0.025),
                ]
            ]
            blade = self.wing(rows, "Carbon", 1, "Blade", "Steel")
            if radius > 0.3:
                blade.stripe(
                    0.938 * radius, 0.973 * radius, 0.04, 0.94, "Ice" if not slender else "Caution", gap=0.0009
                )
            self.tube(
                "Grip", (0, 0.024 * radius, 0), (0, radius * 0.139, 0), chord * 0.21, "Trim", chord * 0.143, 12
            )
            for obj in self.parts[before:]:
                obj.data.transform(rot)
        hub = max(0.025 * radius, 0.33 * chord)
        for i, paint in enumerate(["Trim", "Bolt", "Carbon"]):
            self.tube(
                "Rotor cap",
                (0, 0, hub * (-0.68 + 0.52 * i)),
                (0, 0, hub * (-0.16 + 0.52 * i)),
                hub * (1.16 - i * 0.19),
                paint,
                n=20,
            )
        self.rotor(start, center, axis, sign)

    def rotor(self, start, center, axis, sign):
        """Join every part built since `start`, around the z axis, into one that the viewer spins."""
        moving = self.parts[start:]
        del self.parts[start:]
        verts, faces, mats, smooth = [], [], [], []
        rot = {
            "X": Matrix.Rotation(pi / 2, 4, "Y"),
            "Y": Matrix.Rotation(pi / 2, 4, "X"),
            "Z": Matrix.Identity(4),
        }[axis]
        for obj in moving:
            data = obj.data
            first = len(verts)
            verts.extend([rot @ v.co for v in data.vertices])
            for p in data.polygons:
                faces.append([first + k for k in p.vertices])
                mats.append(data.materials[p.material_index])
                smooth.append(p.use_smooth)
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(data)
        name = f"Rotor_{axis}_{'CW' if sign > 0 else 'CCW'}_{len(self.spinners)}"
        batch = self.mesh(name, verts, faces, mats[0].name)
        slots = list(dict.fromkeys(mats))
        for mat in slots[1:]:
            batch.data.materials.append(mat)
        for face, m, sm in zip(batch.data.polygons, mats, smooth):
            face.material_index = slots.index(m)
            face.use_smooth = sm
        batch.location = center
        self.spinners[batch.name] = axis

    def globe(self, x, z, s=1, paint="Ceramic", stem=0.122):
        self.tube("Mount", (x, 0, z + 0.04 * s), (x, 0, z + stem * s), 0.047 * s, "Trim", 0.062 * s, n=32)
        self.tube("Swivel", (x, 0, z + 0.07 * s), (x, 0, z + 0.089 * s), 0.067 * s, "Steel", n=32)
        self.ball("Camera housing", (x, 0, z), (0.09 * s, 0.086 * s, 0.09 * s), paint, 36, 20)
        for d in (-1, 1):
            for r, j, k, p in [
                (0.041, 0.072, 0.082, "Trim"),
                (0.033, 0.082, 0.087, "Bolt"),
                (0.021, 0.087, 0.09, paint),
            ]:
                self.tube("Side medallion", (x, d * j * s, z), (x, d * k * s, z), r * s, p, n=24)
        for i, (r, finish) in enumerate(
            [(0.07, "Seal"), (0.064, "Carbon"), (0.049, "Bolt"), (0.042, "Cobalt"), (0.036, "Glass")]
        ):
            self.tube(
                "Optical bezel",
                (x + (0.053 + 0.010 * i) * s, 0, z),
                (x + (0.064 + 0.010 * i) * s, 0, z),
                r * s,
                finish,
                n=36,
            )
        self.ball("Glass", (x + 0.103 * s, 0, z), (0.009 * s, 0.034 * s, 0.034 * s), "Cerulean", 24, 10)
        self.ball(
            "Dark reflection",
            (x + 0.109 * s, 0.002 * s, z - 0.002 * s),
            (0.005 * s, 0.024 * s, 0.024 * s),
            "Cobalt",
            20,
            10,
        )
        self.ball(
            "Glint",
            (x + 0.114 * s, 0.012 * s, z + 0.011 * s),
            (0.002 * s, 0.009 * s, 0.006 * s),
            "Frost",
            12,
            6,
        )
