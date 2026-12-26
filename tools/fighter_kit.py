"""Shared parts of the fighter jets that fly only over KestrelBeam: skins lofted through cross-sections, wings and fins,
see-through canopies with a crew inside, afterburner nozzles and paint that fades from one grey into the next.

Lengths are in metres: `d` behind the nose, `y` to port and `z` above the reference line.
"""

import itertools
import math
from bisect import bisect_right
from functools import lru_cache
from math import cos, pi, sin, tau

import bmesh
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree

import fine_kit as k
from fine_kit import Pile, placed, seams, turned
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "JetTub": "2b2f33", "JetPanel": "17191b", "JetScreen": "1d4a3a", "JetSeat": "3b4038", "JetCushion": "4a4f3d", "JetStrap": "6d6a52", "JetHandle": "d8b12a",
    "JetSuit": "5b6147", "JetVest": "3f4436", "JetHelmet": "b9bcba", "JetVisor": "111417", "JetMask": "2a2c2b", "JetHud": "8fb7a2",
    "JetPetal": "8c8a86", "JetSeal": "3a3836", "JetBurnt": "5d5148", "JetLiner": "4b4440", "JetDuct": "c9cccb", "JetFan": "4c5054", "JetBlack": "0f1113",
    "JetRed": "c2202a", "JetGreen": "1c9a5e", "JetFormation": "a9b08a",
}
FINISH = {
    "JetVisor": (0, 0.06, 1.0), "JetHelmet": (0.05, 0.30, 0.6), "JetScreen": (0, 0.10, 1.0), "JetPetal": (1, 0.30, 0), "JetSeal": (1, 0.44, 0), "JetBurnt": (1, 0.40, 0),
    "JetFan": (1, 0.34, 0), "JetRed": (0, 0.10, 1.0), "JetGreen": (0, 0.10, 1.0), "JetFormation": (0, 0.10, 1.0),  # KestrelBeam lets this finish glow at night
}
# See-through paints and how much of what lies behind they hide.
CLEAR = {"JetHud": 0.12}


class Frame:
    """Metres on the airframe to the model's units: 1 unit is `scale` metres, and `middle` is the d of its origin."""

    def __init__(self, scale, middle, low=0.0):
        self.s, self.middle, self.low = 1 / scale, middle, low

    def __call__(self, d, y, z):
        return Vector(((self.middle - d) * self.s, y * self.s, (z - self.low) * self.s))

    def back(self, p):
        return self.middle - p.x / self.s, p.y / self.s, p.z / self.s + self.low

    def local(self, d, y, z, turn=0.0):
        """For fittings built in metres about a point: x ahead, y to port, z up, and `turn` tips the nose down."""
        return Matrix.Translation(self(d, y, z)) @ Matrix.Rotation(turn, 4, "Y") @ Matrix.Scale(self.s, 4)


class Skin:
    """A loft through sections (d, [(y, z), ...]) that run from the top middle down the port side to the bottom middle, or right
    round if `closed`. Point i of every section lies on one line along the airframe, and at `corners` the skin turns sharply.
    As a surface it takes (d, t, gap): t = i on line i, and beyond the last line it comes back up the starboard side."""

    def __init__(self, at, sections, corners=(), closed=False, steps=6):
        self.at, self.closed, self.n = at, closed, len(sections[0][1])
        assert all(len(points) == self.n for _, points in sections), [len(points) for _, points in sections]
        rows = smooth_rows([(d, *itertools.chain(*points)) for d, points in sections], steps)
        self.ds, self.rows = [r[0] for r in rows], [r[1:] for r in rows]
        self.stations = [d for d, _ in sections]
        self.corners = set(corners)
        self.period = self.n if closed else 2 * (self.n - 1)
        self.section = lru_cache(4096)(self._section)

    def _section(self, d):
        """The section's points and the slope of the skin before and after each."""
        i = min(max(bisect_right(self.ds, d) - 1, 0), len(self.ds) - 2)
        f = min(1, max(0, (d - self.ds[i]) / (self.ds[i + 1] - self.ds[i])))
        flat = [lerp(a, b, f) for a, b in zip(self.rows[i], self.rows[i + 1])]
        p = [Vector((flat[2 * j], flat[2 * j + 1])) for j in range(self.n)]
        if self.closed:
            ring, first = p, 0
        else:
            ring, first = [Vector((-p[1].x, p[1].y)), *p, Vector((-p[-2].x, p[-2].y))], 1
        n = len(ring)
        gap = lambda a, b: max(1e-6, (ring[b % n] - ring[a % n]).length ** 0.5)
        out = []
        for j in range(self.n):
            q = j + first
            h0, h1 = gap(q - 1, q), gap(q, q + 1)
            before, after = (ring[q % n] - ring[(q - 1) % n]) / h0, (ring[(q + 1) % n] - ring[q % n]) / h1
            if j not in self.corners:
                before = after = (before * h1 + after * h0) / (h0 + h1)
            out.append((ring[q % n], before, after, h1))
        return out

    def flat(self, d, t):
        """(y, z) of a point on the skin."""
        t %= self.period
        side = 1
        if not self.closed and t > self.n - 1:
            t, side = self.period - t, -1
        i = min(int(t), self.n - 1 if self.closed else self.n - 2)
        u = t - i
        points = self.section(round(d, 5))
        (a, _, m0, h), (b, m1, _, _) = points[i], points[(i + 1) % self.n]
        w = u * u * (3 - 2 * u)
        q = a.lerp(b, w) + h * u * (1 - u) * ((1 - u) * m0 - u * m1)
        return Vector((side * q.x, q.y))

    def out(self, d, t):
        """The skin's normal."""
        e = 2e-3
        t %= self.period
        for corner in (*self.corners, *(self.period - c for c in self.corners if not self.closed)):  # keep to one side of an edge
            if abs(t - corner) < e:
                t = corner + (e if t >= corner else -e)
        d0, d1 = max(self.ds[0], d - 0.01), min(self.ds[-1], d + 0.01)
        a, b = self.at(d, *self.flat(d, t - e)), self.at(d, *self.flat(d, t + e))
        n = (b - a).cross(self.at(d1, *self.flat(d1, t)) - self.at(d0, *self.flat(d0, t)))
        return n.normalized() if n.length > 1e-14 else Vector((1, 0, 0))

    def point(self, d, t, gap=0):
        p = self.at(d, *self.flat(d, t))
        return p + self.out(d, t) * gap if gap else p

    def shell(self, g, name, paint, d0=None, d1=None, t0=0, t1=None, every=0.12, both=False, ends=(), crisp=32, extra=()):
        """The skin between two stations and two lines, in cells about `every` metres wide. `both` adds its mirror image."""
        d0, d1 = self.ds[0] if d0 is None else d0, self.ds[-1] if d1 is None else d1
        t1 = self.period if t1 is None else t1
        n = max(1, round((d1 - d0) / every))
        ds = [lerp(d0, d1, i / n) for i in range(n + 1)]
        ds = sorted([d for d in ds if all(abs(d - e) > 0.35 * every for e in [*self.stations, *extra] if d0 < e < d1) or d in (d0, d1)] + [e for e in {*self.stations, *extra} if d0 + 1e-6 < e < d1 - 1e-6])
        lines = [t0, *range(math.floor(t0) + 1, math.ceil(t1)), t1]
        ts = []
        for a, b in itertools.pairwise(lines):
            wide = max((self.flat(d, a + 1e-6) - self.flat(d, b - 1e-6)).length for d in ds[:: max(1, len(ds) // 12)])
            m = max(1, math.ceil(wide / every))
            ts += [lerp(a, b, i / m) for i in range(m)]
        ts.append(t1)
        verts, faces = [], []
        for side in (1, -1) if both else (1,):
            first = len(verts)
            verts += [self.at(d, side * q.x, q.y) for d in ds for q in (self.flat(d, t) for t in ts)]
            m = len(ts)
            found = [(first + j * m + i, first + j * m + i + 1, first + (j + 1) * m + i + 1, first + (j + 1) * m + i) for j in range(len(ds) - 1) for i in range(m - 1)]
            faces += found if side > 0 else [f[::-1] for f in found]
            for end in ends:
                ring = [first + (0 if end == "front" else len(ds) - 1) * m + i for i in range(m)]
                faces.append(tuple(ring if (end == "front") != (side > 0) else ring[::-1]))
        obj = g.mesh(name, verts, faces, paint, True)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-6)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        d, t = (d0 + d1) / 2, (ts[len(ts) // 2] + ts[len(ts) // 2 - 1]) / 2
        middle, way = self.at(d, *self.flat(d, t)), self.out(d, t)
        near = min(obj.data.polygons, key=lambda f: (f.center - middle).length)
        if near.normal.dot(way) < 0:
            obj.data.flip_normals()
        return k.crisp(obj, crisp) if crisp else obj

    def rim(self, d, t0=0, t1=None, n=96, scale=1.0, about=None):
        """The outline of a section as points in space, drawn in towards `about` by `scale`."""
        t1 = self.period if t1 is None else t1
        points = [self.flat(d, lerp(t0, t1, i / n)) for i in range(n)]
        c = Vector(about) if about else sum(points, Vector((0, 0))) / n
        return [self.at(d, *(c + (p - c) * scale)) for p in points]


class Foil:
    """A wing, tail or fin through rows (span, d of the leading edge, chord, height, thickness as a share of the chord), straight
    from row to row. Its span starts at `root` (y, z) and leans up by `lean`: 0 is a wing and pi / 2 an upright fin."""

    def __init__(self, g, at, name, rows, paint, root=(0, 0), lean=0.0, sign=1, every=0.16, sharp=0.0):
        self.frame, self.rows, self.root, self.lean, self.sign, self.sharp = at, rows, root, lean, sign, sharp
        chord = max(r[2] for r in rows)
        n = max(12, round(chord / every))
        us = [((1 - cos(pi * i / n)) / 2 + 0.6 * i / n) / 1.6 for i in range(n + 1)]
        us = [0, us[1] * 0.12, us[1] * 0.45, *us[1:]]
        spans = [rows[0][0]]
        for a, b in itertools.pairwise(rows):
            m = max(1, round((b[0] - a[0]) / every))
            spans += [lerp(a[0], b[0], (i + 1) / m) for i in range(m)]
        rings = [[self.at(y, u, 1, 0) for u in us] + [self.at(y, u, -1, 0) for u in us[-2:0:-1]] for y in spans]
        self.obj = k.recalc(g.loft(name, rings, paint))
        k.crisp(self.obj, 50)

    def at(self, y, u, face=1, gap=0.0):
        """A point `u` of the way from the leading edge back, on the upper (1) or lower (-1) side; a fin's upper side faces inboard."""
        d, chord, z, t = sample(self.rows, y)
        u = min(1, max(0, u))
        half = 5 * (0.2969 * math.sqrt(u) - 0.1260 * u - 0.3516 * u**2 + 0.2843 * u**3 - 0.1036 * u**4)
        half = lerp(half, 2 * u * (1 - u), self.sharp)
        h = z + face * (chord * t * half + gap / self.frame.s)
        c, s = cos(self.lean), sin(self.lean)
        return self.frame(d + chord * u, self.sign * (self.root[0] + y * c - h * s), self.root[1] + y * s + h * c)

    def on(self, face=1):
        """One side as a surface of (d, span)."""
        def surface(d, y, gap):
            front, chord = sample(self.rows, y)[:2]
            return self.at(y, (d - front) / chord, face, gap)
        return surface

    def mark(self, d, y, face=1):
        """One side as (across, up) in units about a point, with the nose up."""
        s, on = self.frame.s, self.on(face)
        return lambda a, b, gap: on(d - b / s, y - self.sign * face * a / s, gap)

    def write(self, d, y, face=1, level=0.0):
        """One side of a fin as (along, up) about a point, for lettering read from outside: a fin's upper side faces starboard."""
        s, on = self.frame.s, self.on(face)
        way = -self.sign * face
        return lambda a, b, gap: on(d + way * a / s, y + b / s, gap)


class Cast:
    """The outside of finished parts, seen from above, below or a side, as surfaces that take the coordinates of a plan or a
    side view. Panel lines and lettering drawn there follow whatever lies under them."""

    def __init__(self, at, objects):
        verts, faces = [], []
        for obj in objects:
            first = len(verts)
            verts += [v.co.copy() for v in obj.data.vertices]
            faces += [[first + i for i in p.vertices] for p in obj.data.polygons]
        self.at, self.tree = at, BVHTree.FromPolygons(verts, faces)

    def find(self, start, way, gap):
        p, n = self.tree.ray_cast(start, way)[:2]
        if p is None:
            p, n = self.tree.find_nearest(start + way * 9)[:2]
        return p + (n if n.dot(way) < 0 else -n) * gap

    def top(self, d, y, gap=0):
        return self.find(self.at(d, y, 9), Vector((0, 0, -1)), gap)

    def below(self, d, y, gap=0):
        return self.find(self.at(d, y, -9), Vector((0, 0, 1)), gap)

    def side(self, f):
        return lambda d, z, gap=0: self.find(self.at(d, 9 * f, z), Vector((0, -f, 0)), gap)

    def mark(self, d, v, view, f=1):
        """A side (f), "top" or "below" as (across, up) in units about a point, read from outside, with the nose up on the last two."""
        s = self.at.s
        if view == "side":
            on = self.side(f)
            return lambda a, b, gap: on(d + f * a / s, v + b / s, gap)
        on, turn = (self.top, 1) if view == "top" else (self.below, -1)
        return lambda a, b, gap: on(d - b / s, v - turn * a / s, gap)


def lettering(g, text, at, wide, paint, gap=0.0018, curve=2):
    """Text `wide` units across on a surface of (across, up)."""
    obj = k.letters(g, text, wide, lambda a, b: at(a, b, gap), paint, curve)
    return k.outward(obj, Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0)))


def oval(d, w, top, low, angles):
    """A round section `w` wide to a side, with a point at each angle in degrees from the top (90) to the bottom (-90)."""
    c, h = (top + low) / 2, (top - low) / 2
    return d, [(w * cos(math.radians(a)) if abs(a) < 90 else 0, c + h * sin(math.radians(a))) for a in angles]


def both(path):
    """A path of (d, y) and its mirror image."""
    return [path, [(d, -y) for d, y in path]]


def linear(paint):
    return sum(w * (int(paint[i:i + 2], 16) / 255) ** 2.2 for w, i in ((0.21, 0), (0.72, 2), (0.07, 4)))


def step(a, b, x):
    """0 below a, 1 above b, eased between."""
    t = min(1, max(0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def patchy(p, scale, seed):
    """Smooth random numbers about 0, for the wavy edges of a paint scheme."""
    return noise.noise(Vector((p[0] * scale + seed, p[1] * scale, p[2] * scale)))


def paint_over(g, at, base, tone, paints, wear=0.10, streak=1.0):
    """Give every part in `paints` its own grey at every point: `tone(d, y, z, n)` answers with a paint, and `base` is the lightest.
    Years of weather come on top. contact_shadows() folds it all into the exported shading."""
    top = linear(base)
    for obj in g.parts:
        if obj.get("flat"):
            obj["lit"] = True  # paint and seams take no contact shadow of their own
        if obj.data.materials[0].name not in paints or obj.name.startswith("Glass_"):
            continue
        mesh = obj.data
        normals = [Vector() for _ in mesh.vertices]
        for f in mesh.polygons:
            for i in f.vertices:
                normals[i] += f.normal * f.area
        grime = mesh.attributes.new("Grime", "FLOAT", "POINT")
        for v, n in zip(mesh.vertices, normals):
            d, y, z = at.back(v.co)
            found = tone(d, y, z, n.normalized() if n.length > 1e-12 else n)
            value = found if isinstance(found, float) else linear(found) / top
            cloud = noise.fractal(Vector((d * 1.1, y * 1.9, z * 1.9)), 0.9, 2.1, 4)
            smear = noise.noise(Vector((d * 0.6, y * 11, z * 11))) * streak
            grime.data[v.index].value = max(0.02, min(1.0, value * (1 - wear * (0.35 + 0.5 * cloud + 0.45 * smear))))


def glass(obj):
    """Mark a part as see-through. It is drawn last and casts no shadow on the cockpit."""
    obj.name = "Glass_" + obj.name
    obj["flat"] = obj["lit"] = True
    return obj


def duct(g, name, rings, paint="JetDuct", dark="JetBlack", fan=None):
    """The inside of an intake through rings of points, from its lip back, ending in the engine's face."""
    tube = k.bore(g, name, rings, paint)
    middle = [sum(ring, Vector()) / len(ring) for ring in rings]
    if sum(f.area * f.normal.dot(f.center - min(middle, key=lambda c: (c - f.center).length)) for f in tube.data.polygons) > 0:
        tube.data.flip_normals()  # bore() goes by the first face, which on a rounded lip looks out
    end = rings[-1]
    k.outward(g.mesh(name + " end", end, [tuple(range(len(end)))], dark), Vector((1, 0, 0)))
    if fan:
        c = sum(end, Vector()) / len(end)
        k.fan(g, c.x + 0.004, (c.y, c.z), fan, 24, "JetFan", "JetDuct")


def nozzle(g, at, y, z, outer, inner, count, paint="JetPetal", seal="JetSeal", liner="JetLiner", wide=0.90, teeth=0.0, tilt=0.0):
    """An afterburner nozzle about (y, z): `outer` and `inner` are rows (d, radius) of its petals, from the hinge to the lip and
    from the lip back in. `teeth` is how far the middle of every petal reaches beyond its sides."""
    s = at.s
    hinge = at(outer[0][0], y, z)
    first = len(g.parts)
    X = lambda d: (outer[0][0] - d) * s
    half = pi / count

    def petals(name, rows, paint, width, lift, thick, turn=0.0, tooth=0.0):
        pile = Pile()
        across = (-1, -0.92, -0.45, 0, 0.45, 0.92, 1)
        for i in range(count):
            a = i * tau / count + turn
            loops = []
            for j, (d, r) in enumerate(rows):
                reach = tooth * (j == len(rows) - 1)
                edge = lambda q, t: (X(d + reach * (1 - abs(t))), (r * s + q) * cos(a + half * width * t), (r * s + q) * sin(a + half * width * t))
                loops.append([edge(lift - 0.0016 * (abs(t) == 1), t) for t in across] + [edge(lift - thick, t) for t in across[::-1]])
            w = len(loops[0])
            pile.add([p for loop in loops for p in loop], [(j * w + p, (j + 1) * w + p, (j + 1) * w + (p + 1) % w, j * w + (p + 1) % w) for j in range(len(rows) - 1) for p in range(w)] + [tuple(range(w)), tuple(range(w * len(rows) - 1, w * (len(rows) - 1) - 1, -1))])
        return k.crisp(k.recalc(pile.done(g, name, paint, True)), 30)
    petals("Nozzle petals", outer, paint, wide, 0.0, 0.0030, tooth=teeth)
    petals("Nozzle seals", [(lerp(outer[0][0], d, 0.985), r) for d, r in outer], seal, 0.5, -0.0022, 0.0020, half)
    petals("Nozzle lining", inner, liner, 0.96, 0.0, 0.0012)
    ring = lambda d, r: [Vector((X(d), r * s * cos(i * tau / 60), r * s * sin(i * tau / 60))) for i in range(60)]
    k.bore(g, "Nozzle bore", [ring(d, r * 1.012) for d, r in inner], "JetBurnt")
    d, r = inner[-1]
    for q in (0.30, 0.56, 0.82):
        g.torus("Flame holder", (X(d) - 0.010, 0, 0), (1, 0, 0), q * r * s, 0.0042, "JetBurnt", 40, 6)
    for i in range(10):
        a = i * tau / 10
        g.tube("Flame-holder spoke", (X(d) - 0.008, 0.2 * r * s * cos(a), 0.2 * r * s * sin(a)), (X(d) - 0.008, r * s * cos(a), r * s * sin(a)), 0.0030, "JetBurnt", n=6)
    k.outward(turned(g, "Turbine face", [(X(d) + 0.002, r * s), (X(d) + 0.003, 0.0005)], "JetBlack", 40, caps=False), Vector((-1, 0, 0)))
    turned(g, "Tail cone", [(X(d), 0.34 * r * s), (X(d) - 0.05, 0.20 * r * s), (X(d) - 0.09, 0.002)], "JetBurnt", 24)
    move = Matrix.Translation(hinge) @ Matrix.Rotation(tilt, 4, "Y")
    for obj in g.parts[first:]:
        obj.data.transform(move)


def tub(g, skin, line, d0, d1, floor, paint="JetTub", every=0.08):
    """The cockpit under the canopy: walls from the sill, which is line `line` of the skin, down to `floor`, rows of (d, z)."""
    n = max(2, round((d1 - d0) / every))
    ds = [lerp(d0, d1, i / n) for i in range(n + 1)]
    rows = []
    for d in ds:
        y, z = skin.flat(d, line)
        low = min(z - 0.01, sample(floor, d)[0])
        half = [(y, z), (y * 0.93, z - 0.03), (y * 0.90, lerp(z, low, 0.5)), (y * 0.86, low + 0.02), (y * 0.80, low), (0, low)]
        rows.append([skin.at(d, *p) for p in half] + [skin.at(d, -p[0], p[1]) for p in half[-2::-1]])
    m = len(rows[0])
    obj = g.mesh("Cockpit tub", [p for row in rows for p in row], [(j * m + i, j * m + i + 1, (j + 1) * m + i + 1, (j + 1) * m + i) for j in range(n) for i in range(m - 1)], paint, True)
    return k.crisp(k.outward(obj, Vector((0, 0, 1))), 40)


def seat(g, at, d, z, lean=0.30, pilot=True, helmet="JetHelmet"):
    """An ejection seat whose cushion lies at (d, z), leaning back, and someone in it in helmet, visor and mask."""
    with placed(g, at.local(d, 0, z)):
        with placed(g, Matrix.Rotation(-lean, 4, "Y")):
            g.box("Seat back", (-0.10, 0, 0.42), (0.12, 0.46, 0.95), "JetSeat", 0.02)
            g.box("Back cushion", (-0.02, 0, 0.36), (0.07, 0.38, 0.66), "JetCushion", 0.03)
            g.box("Headrest", (-0.10, 0, 0.92), (0.16, 0.34, 0.24), "JetSeat", 0.04)
            g.box("Head pad", (-0.01, 0, 0.90), (0.05, 0.24, 0.18), "JetPanel", 0.02)
            for f in (1, -1):
                g.box("Seat rail", (-0.19, f * 0.20, 0.46), (0.07, 0.06, 1.12), "JetPanel", 0.01)
                g.box("Seat side", (0.10, f * 0.235, 0.10), (0.46, 0.035, 0.24), "JetSeat", 0.01)
                g.tube("Pitot arm", (-0.12, f * 0.19, 1.00), (-0.12, f * 0.23, 1.10), 0.014, "JetPanel", n=8)
                g.torus("Ejection handle", (0.34, f * 0.20, 0.10), (0, 1, 0), 0.045, 0.012, "JetHandle", 16, 6)
        g.box("Seat cushion", (0.12, 0, 0.02), (0.44, 0.40, 0.10), "JetCushion", 0.03)
        if not pilot:
            return
        with placed(g, Matrix.Rotation(-lean * 0.8, 4, "Y")):
            g.ball("Torso", (0.09, 0, 0.36), (0.125, 0.205, 0.31), "JetVest", 20, 12)
            g.ball("Hips", (0.13, 0, 0.09), (0.16, 0.19, 0.12), "JetSuit", 16, 10)
            g.tube("Neck", (0.09, 0, 0.62), (0.10, 0, 0.72), 0.062, "JetSuit", n=12)
            for f in (1, -1):
                g.ball("Shoulder", (0.09, f * 0.19, 0.55), (0.085, 0.085, 0.085), "JetSuit", 14, 8)
                g.line("Harness", k.curve([(0.05, f * 0.09, 0.66), (0.175, f * 0.10, 0.55), (0.222, f * 0.09, 0.36), (0.19, f * 0.06, 0.14)], 4), 0.020, "JetStrap", 6)
        top = Vector((sin(-lean * 0.8) * 0.80 + 0.12, 0, 0.80 * cos(lean * 0.8) + 0.02))
        g.ball("Helmet", top, (0.150, 0.128, 0.140), helmet, 28, 16)
        g.ball("Visor", top + Vector((0.028, 0, 0.012)), (0.134, 0.122, 0.092), "JetVisor", 28, 14)
        g.ball("Mask", top + Vector((0.118, 0, -0.070)), (0.062, 0.056, 0.062), "JetMask", 16, 10)
        g.line("Air hose", k.curve([top + Vector((0.16, 0, -0.10)), top + Vector((0.18, 0.05, -0.24)), top + Vector((0.12, 0.13, -0.40)), top + Vector((0.02, 0.20, -0.56))], 5), 0.021, "JetMask", 8)
        for f in (1, -1):
            shoulder = Vector((0.09 - 0.55 * sin(lean * 0.8), f * 0.21, 0.54))
            hand = Vector((0.42, f * 0.24, 0.24))
            elbow = Vector((0.12, f * 0.29, 0.28))
            g.line("Arm", k.curve([shoulder, shoulder.lerp(elbow, 0.55), elbow, elbow.lerp(hand, 0.5), hand], 4), 0.052, "JetSuit", 10)
            g.ball("Glove", hand, (0.055, 0.045, 0.045), "JetVest", 12, 8)
            g.line("Leg", k.curve([(0.18, f * 0.11, 0.09), (0.48, f * 0.13, 0.20), (0.66, f * 0.13, 0.14), (0.86, f * 0.11, -0.12)], 4), 0.080, "JetSuit", 10)


def dash(g, at, d, z, wide, high, screens=3, hood=0.34, hud=True):
    """An instrument panel at d facing aft, `z` its top edge, under a hood, with the head-up display's glass on it."""
    with placed(g, at.local(d, 0, z)):
        g.box("Instrument panel", (0, 0, -high / 2), (0.05, wide, high), "JetPanel", 0.01)
        k.recalc(g.loft("Panel hood", [[(x, wide * q * cos(i * pi / 16), h * sin(i * pi / 16) - 0.02) for i in range(17)] for x, q, h in ((-0.10, 0.54, 0.055), (hood * 0.5, 0.48, 0.05), (hood, 0.34, 0.01))], "JetPanel"))
        for i in range(screens):
            y = (i - (screens - 1) / 2) * wide / screens
            q = wide / screens * 0.36
            g.box("Display bezel", (-0.028, y, -high * 0.42), (0.016, q * 2.3, q * 2.3), "JetTub", 0.004)
            g.box("Display", (-0.037, y, -high * 0.42), (0.004, q * 1.8, q * 1.8), "JetScreen")
        if hud:
            g.box("HUD base", (0.06, 0, 0.05), (0.26, 0.15, 0.07), "JetPanel", 0.01)
            for f in (1, -1):
                g.tube("HUD post", (-0.02, f * 0.085, 0.05), (-0.09, f * 0.085, 0.20), 0.007, "JetPanel", n=8)
            glass(g.box("HUD glass", (-0.055, 0, 0.145), (0.006, 0.165, 0.17), "JetHud", 0, Matrix.Rotation(-0.45, 4, "Y")))


def strip(g, surface, d0, v0, d1, v1, wide=0.05, paint="JetFormation"):
    """A formation light: a pale strip in a thin dark frame."""
    seams(g, surface, [[(d0, v0), (d1, v1)]], wide * 1.35, "JetPanel", 0.0012, 0.05, "Light frame")
    seams(g, surface, [[(lerp(d0, d1, 0.02), lerp(v0, v1, 0.02)), (lerp(d0, d1, 0.98), lerp(v0, v1, 0.98))]], wide, paint, 0.0020, 0.05, "Formation light")


def lamp(g, p, r, paint, long=1.8):
    """A position light."""
    g.ball("Position light", p, (r * long, r, r), paint, 16, 8)


def vane(g, p, out, long, r=0.006, paint="JetPetal"):
    """An air-data probe: a mast `out` from p and a tube ahead."""
    p, out = Vector(p), Vector(out)
    tip = p + out
    g.tube("Probe mast", p, tip, r * 1.3, paint, r, 10)
    g.tube("Probe", tip - Vector((r * 2, 0, 0)), tip + Vector((long, 0, 0)), r, paint, r * 0.5, 10)


def pylon(g, at, wing, y, paint, seam, long=2.0, deep=0.30, thick=0.085):
    """A bare pylon below a wing."""
    d, chord, z, _ = sample(wing.rows, y)
    front, long = d + 0.10, min(long, chord * 0.86)
    rows = [(0.0, front, long, 0, thick / long), (0.06, front, long, 0, thick / long), (deep * 0.9, front - 0.05, long * 0.98, 0, thick / long), (deep, front + 0.02, long * 0.90, 0, 0.7 * thick / long)]
    foil = Foil(g, at, "Pylon", rows, paint, (wing.root[0] + y * cos(wing.lean), wing.root[1] + z - 0.01 + y * sin(wing.lean)), -pi / 2, wing.sign, 0.16)
    for face in (1, -1):
        seams(g, foil.on(face), [[(front + long * t, 0.12), (front + long * t, deep * 0.9)] for t in (0.18, 0.55)], 0.0014, seam)
    return foil


def rail(g, at, d0, d1, y, z, r, paint, sign=1, nose=0.35):
    """A bare launch rail along the airframe, with its pointed front and the slot a store would hang from."""
    long = d1 - d0
    rings = []
    for t, q in ((0, 0.12), (nose * 0.15 / long, 0.45), (nose * 0.5 / long, 0.80), (nose / long, 1), (1 - 0.06 / long, 1), (1, 0.82)):
        d = d0 + long * t
        rings.append([at(d, sign * (y + r * 0.62 * q * math.copysign(abs(cos(a)) ** 0.6, cos(a))), z + r * q * math.copysign(abs(sin(a)) ** 0.6, sin(a))) for a in (i * tau / 24 for i in range(24))])
    return k.crisp(k.recalc(g.loft("Launch rail", rings, paint)), 40)
