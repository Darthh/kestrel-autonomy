"""Shared parts of the fighter jets that fly only over KestrelBeam: skins lofted through cross-sections, wings and fins,
see-through canopies with a crew inside, afterburner nozzles and paint that fades from one grey into the next.

Lengths are in metres: `d` behind the nose, `y` to port and `z` above the reference line.
"""

import itertools
import math
import random
from bisect import bisect_right
from contextlib import contextmanager
from functools import lru_cache
from math import cos, pi, sin, tau

import bmesh
import bpy
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree

import fine_kit as k
from fine_kit import Pile, placed, seams, turned
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    "JetTub": "2b2f33", "JetPanel": "17191b", "JetScreen": "1d4a3a", "JetSeat": "3b4038", "JetCushion": "4a4f3d", "JetStrap": "6d6a52", "JetHandle": "d8b12a",
    "JetSuit": "5b6147", "JetVest": "3f4436", "JetHelmet": "b9bcba", "JetVisor": "111417", "JetMask": "2a2c2b", "JetHud": "8fb7a2",
    "JetSymbol": "3df08a", "JetAmber": "e8a33a", "JetKey": "565b5e", "JetConsole": "202325", "JetCanvas": "50543f", "JetPatch": "8a3b2f", "JetWhite": "d4d6d3", "JetMirror": "c8d0d6", "JetRib": "9b9893", "JetStain": "55504b",
    "JetPetal": "8c8a86", "JetSeal": "3a3836", "JetBurnt": "5d5148", "JetLiner": "4b4440", "JetDuct": "c9cccb", "JetFan": "4c5054", "JetBlack": "0f1113",
    "JetCove": "8d9294", "JetRed": "c2202a", "JetGreen": "1c9a5e", "JetFormation": "a9b08a",
}
FINISH = {
    "JetVisor": (0, 0.06, 1.0), "JetSymbol": (0, 0.10, 1.0), "JetAmber": (0, 0.10, 1.0), "JetMirror": (1, 0.05, 0), "JetRib": (1, 0.26, 0), "JetHelmet": (0.05, 0.30, 0.6), "JetScreen": (0, 0.10, 1.0), "JetPetal": (1, 0.30, 0), "JetSeal": (1, 0.44, 0), "JetBurnt": (1, 0.40, 0),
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

    def back(self, p):
        """A point as (d, span, height above the middle of the chord)."""
        d, y, z = self.frame.back(p)
        y, z = self.sign * y - self.root[0], z - self.root[1]
        c, s = cos(self.lean), sin(self.lean)
        return d, y * c + z * s, z * c - y * s

    def close(self, p):
        """Whether a point lies on the skin, or on something drawn or fitted on it."""
        d, y, h = self.back(p)
        front, chord, z, t = sample(self.rows, y)
        return self.rows[0][0] - 0.02 < y < self.rows[-1][0] + 0.05 and front - 0.05 < d < front + chord + 0.25 and abs(h - z) < 0.5 * chord * t + 0.07

    def flap(self, g, kind, y0, y1, d0, d1, lead=False, gap=0.007, paint=None):
        """Cut a control surface out of the wing, hinged along a line from (span y0, d0) to (y1, d1): a piece with a rounded
        nose that turns in a cove. `lead` takes what lies ahead of the hinge, a leading-edge flap."""
        s, way = self.frame.s, -1 if lead else 1
        n = max(2, round((y1 - y0) / 0.25))
        hinge = lambda y: lerp(d0, d1, (y - y0) / (y1 - y0))
        x = Vector((way, 0, 0))

        def axle(y):
            front, chord = sample(self.rows, y)[:2]
            u = (hinge(y) - front) / chord
            assert 0 < u < 1, f"The {kind}'s hinge leaves the wing at span {y}"
            top, low = self.at(y, u, 1), self.at(y, u, -1)
            return u, chord, (top + low) / 2, (top - low).normalized(), (top - low).length / 2
        arc = [pi / 2 - i * pi / 10 for i in range(11)]
        tool, piece = [], []
        for i in range(n + 1):
            y = lerp(y0, y1, i / n)
            wide = y + {0: -gap, n: gap}.get(i, 0)
            u, chord, c, up, r = axle(wide)
            r, high, far = r + gap * s, 3 * r + 0.1 * s, -x * chord * 1.3 * s
            tool.append([c + up * high, *(c + up * r * sin(a) + x * r * cos(a) for a in arc), c - up * high, c - up * high + far, c + up * high + far])
            u, chord, c, up, r = axle(y)
            m = 9
            us = [u * (1 - (j / m)) ** 2 for j in range(m)] + [0] if lead else [lerp(u, 1, j / m) for j in range(m + 1)]
            skin = [self.at(y, v, 1) for v in us[:0:-1]] + [self.at(y, u, 1)]
            under = [self.at(y, v, -1) for v in us[:-1]]
            piece.append([*skin, *(c + up * r * sin(a) + x * r * cos(a) for a in arc[1:-1]), *under])
        k_ = len(tool[0])
        faces = [tuple(range(k_)), tuple(range(n * k_, (n + 1) * k_))] + [(j * k_ + i, j * k_ + (i + 1) % k_, (j + 1) * k_ + (i + 1) % k_, (j + 1) * k_ + i) for j in range(n) for i in range(k_)]
        self.obj = part_edges(k.carve(g, self.obj, "Cove", [p for ring in tool for p in ring], faces, "JetCove"))
        obj = k.crisp(k.recalc(g.loft(kind.capitalize(), piece, paint or self.obj.data.materials[0].name)), 50)
        a, b = axle(y0)[2], axle(y1)[2]
        turn = (b - a).normalized()
        side = "C" if self.lean > 0.8 and not self.root[0] else "L" if self.sign > 0 else "R"  # a fin on the middle line has no twin
        if self.lean > 0.8:
            turn *= math.copysign(1, turn.z)  # a rudder's hinge points up: it turns its rear edge to starboard
        else:
            turn *= math.copysign(1, turn.y) * -way  # so that the free edge goes down

        def inside(p):
            d, y, _ = self.back(p)
            return y0 - gap < y < y1 + gap and way * (d - hinge(y)) > -0.004 and self.close(p)
        obj["part"] = hinged(g, f"{kind}_{side}", (a + b) / 2, turn, inside)
        return obj

    def turning(self, g, kind, d, y=0.0):
        """Let the whole tail turn about a shaft that lies across the flow, `d` behind the nose. Up is as for flap()."""
        side = "L" if self.sign > 0 else "R"
        front, chord = sample(self.rows, y)[:2]
        u = (d - front) / chord
        pivot = (self.at(y, u, 1) + self.at(y, u, -1)) / 2
        way = Vector((0, -cos(self.lean), -self.sign * sin(self.lean)))
        self.obj["part"] = hinged(g, f"{kind}_{side}", pivot, way, self.close)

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


def fasteners(g, surface, points, r=0.0012, paint="Bolt", lift=0.0014, name="Fasteners"):
    """Screw heads. A fighter has thousands, so each makes do with five corners."""
    return k.fasteners(g, surface, points, r, paint, lift, 5, name)


def part_edges(obj):
    """Part a mesh along its sharp edges, so that the shadow inside a gap does not smear over the skin beside it."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.split_edges(bm, edges=[e for e in bm.edges if not e.smooth])
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def hinged(g, key, pivot, axis, inside=None, reach=0.0):
    """Note a part that moves, by its name KIND_SIDE: where it is hinged and about which way it turns. What lies `inside` goes with it."""
    if not hasattr(g, "hinges"):
        g.hinges = {}
    g.hinges[key] = (Vector(pivot), Vector(axis).normalized(), inside, reach)
    return key


@contextmanager
def moving(g, key):
    """Everything built inside belongs to a part noted with hinged()."""
    start = len(g.parts)
    yield
    for obj in g.parts[start:]:
        obj["part"] = key


def join(g):
    """Make one object of all that share a paint and a moving part: thousands of small ones would bloat the file."""
    groups = {}
    for obj in g.parts:
        if len(obj.data.materials) == 1:
            groups.setdefault((obj.data.materials[0].name, obj.get("part"), bool(obj.get("flat")), bool(obj.get("lit")), obj.name.startswith("Glass_")), []).append(obj)
    for (paint, _, _, _, clear), group in groups.items():
        if len(group) > 1:
            with bpy.context.temp_override(active_object=group[0], object=group[0], selected_objects=group, selected_editable_objects=group):
                bpy.ops.object.join()
            for obj in group[1:]:
                g.parts.remove(obj)
            group[0].name = ("Glass_" if clear else "") + paint


def release(g):
    """Last of all: hand each moving part what is drawn and fitted on it, and put its origin on its hinge."""
    for obj in list(g.parts):
        if obj.get("part") or not obj.get("flat") or obj.name.startswith("Glass_"):
            continue
        mesh = obj.data
        for key, (_, _, inside, _) in g.hinges.items():
            if not inside:
                continue
            found = {f.index for f in mesh.polygons if inside(f.center)}
            if not found:
                continue
            if len(found) == len(mesh.polygons):
                obj["part"] = key
                break
            piece = obj.copy()
            piece.data = mesh.copy()
            obj.users_collection[0].objects.link(piece)
            g.parts.append(piece)
            piece["part"] = key
            for own, drop in ((piece, lambda i: i not in found), (obj, lambda i: i in found)):
                bm = bmesh.new()
                bm.from_mesh(own.data)
                bm.faces.ensure_lookup_table()
                bmesh.ops.delete(bm, geom=[f for f in bm.faces if drop(f.index)], context="FACES")
                bm.to_mesh(own.data)
                bm.free()
    join(g)
    for obj in g.parts:
        key = obj.get("part")
        if key:
            pivot, axis, _, reach = g.hinges[key]
            obj.data.transform(Matrix.Translation(-pivot))
            obj.location = pivot
            obj.name = "Hinge_" + key
            obj["axis"] = [axis.x, axis.z, -axis.y]  # in the axes of glTF
            obj["reach"] = reach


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
    depth = tube.data.attributes.new("Grime", "FLOAT", "POINT")  # less light the deeper one looks into it
    front, long = max(p.x for p in rings[0]), max(p.x for p in rings[0]) - min(p.x for p in rings[-1])
    for v in tube.data.vertices:
        depth.data[v.index].value = lerp(1.0, 0.05, min(1, max(0, (front - v.co.x) / long * 1.5)) ** 0.7)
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
    for q in (0.34, 0.62, 0.86):  # gutters that hold the flame, on struts, and the spray bars ahead of them
        for w, x in ((0.0052, -0.012), (0.0034, -0.018)):
            g.torus("Flame holder", (X(d) + x, 0, 0), (1, 0, 0), q * r * s, w, "JetBurnt", 40, 6)
    for i in range(20):
        a, long = i * tau / 20, 0.98 if i % 2 else 0.66
        g.tube("Flame-holder strut", (X(d) - 0.008, 0.2 * r * s * cos(a), 0.2 * r * s * sin(a)), (X(d) - 0.008, long * r * s * cos(a), long * r * s * sin(a)), 0.0026 if i % 2 else 0.0016, "JetBurnt", n=6)
    k.fan(g, X(d) + 0.004, (0, 0), 0.98 * r * s, 36, "JetFan", "JetBurnt", -1)
    turned(g, "Tail cone", [(X(d), 0.34 * r * s), (X(d) - 0.05, 0.20 * r * s), (X(d) - 0.09, 0.002)], "JetBurnt", 28)
    wall = lambda u, a, gap: Vector((X(u), (sample(inner[::-1], u)[0] * s - gap) * cos(a), (sample(inner[::-1], u)[0] * s - gap) * sin(a)))
    low, high = inner[-1][0], inner[0][0]
    fasteners(g, wall, [(lerp(low, high, t), (i + j % 2 / 2) * tau / 48) for j, t in enumerate((0.08, 0.16, 0.24, 0.32, 0.40)) for i in range(48)], 0.0016, "JetBlack", 0.0016, name="Liner holes")
    for t in (0.44, 0.62, 0.80):  # bands where the lining is riveted to its frame
        g.torus("Liner band", (X(lerp(low, high, t)), 0, 0), (1, 0, 0), sample(inner[::-1], lerp(low, high, t))[0] * s - 0.0008, 0.0011, "JetBurnt", 60, 5)
    skin = lambda u, a, gap: Vector((X(u), (sample(outer, u)[0] * s + gap) * cos(a), (sample(outer, u)[0] * s + gap) * sin(a)))
    d0, d1 = outer[0][0], outer[-1][0]
    for i in range(count):
        a = i * tau / count
        out, across = Vector((0, cos(a), sin(a))), Vector((0, -sin(a), cos(a)))
        turn = Matrix((Vector((1, 0, 0)), across, out)).transposed().to_4x4()
        for f in (0.62, -0.62):  # each petal hangs on two brackets
            c = skin(lerp(d0, d1, 0.035), a + f * half * wide, 0.0016)
            g.box("Nozzle petals hinge", c, (0.016, 0.0085, 0.0045), "JetRib", 0, turn)
        seams(g, skin, [[(lerp(d0, d1, t), a + f * half * wide * 0.80) for t in (0.10, 0.5, 0.90)] for f in (1, -1)], 0.0014, "JetStain", 0.0010, 0.05, "Nozzle petals bead")
        fasteners(g, skin, [(lerp(d0, d1, t), a + f * half * wide * 0.80) for t in (0.14, 0.24, 0.34, 0.44, 0.54, 0.64, 0.74, 0.84) for f in (1, -1)], 0.0011, "JetStain", 0.0014, name="Nozzle petals rivet")
        placard(g, lambda q, v, gap, a=a: skin(lerp(d0, d1, 0.52) - v / s, a - q / (sample(outer, lerp(d0, d1, 0.52))[0] * s), gap), 0.026, 1, "JetStain", 0.0048, seed=i)
    move = Matrix.Translation(hinge) @ Matrix.Rotation(tilt, 4, "Y")
    side = "C" if abs(y) < 1e-6 else "L" if y > 0 else "R"
    keys = [hinged(g, f"{kind}_{side}", hinge, (1, 0, 0), reach=(outer[-1][0] - outer[0][0]) * s) for kind in ("nozzle", "burner")]
    for obj in g.parts[first:]:
        obj.data.transform(move)
        obj["part"] = keys[not obj.name.startswith(("Nozzle petals", "Nozzle seals"))]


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


def seat(g, at, d, z, lean=0.30, pilot=True, helmet="JetHelmet", who="C"):
    """An ejection seat whose cushion lies at (d, z), leaning back, and someone in it whose head turns."""
    head = hinged(g, f"head_{who}", at(d - 0.12 + 0.55 * sin(lean * 0.8), 0, z + 0.66), (0, 0, 1)) if pilot else None
    with placed(g, at.local(d, 0, z)):
        with placed(g, Matrix.Rotation(-lean, 4, "Y")):
            g.box("Seat back", (-0.10, 0, 0.42), (0.12, 0.46, 0.95), "JetSeat", 0.02)
            for i in range(4):  # quilting
                g.box("Back cushion", (-0.02, 0, 0.12 + 0.165 * i), (0.07, 0.38, 0.155), "JetCushion", 0.03)
            g.box("Headrest", (-0.10, 0, 0.92), (0.16, 0.34, 0.24), "JetSeat", 0.04)
            g.box("Head pad", (-0.01, 0, 0.90), (0.05, 0.24, 0.18), "JetPanel", 0.02)
            g.box("Drogue cover", (-0.13, 0, 1.075), (0.17, 0.26, 0.08), "JetCanvas", 0.02)
            g.box("Parachute strap", (-0.02, 0, 1.03), (0.02, 0.30, 0.03), "JetStrap", 0.004)
            for f in (1, -1):
                g.box("Seat rail", (-0.19, f * 0.20, 0.46), (0.07, 0.06, 1.12), "JetPanel", 0.01)
                g.box("Seat side", (0.10, f * 0.235, 0.10), (0.46, 0.035, 0.24), "JetSeat", 0.01)
                g.tube("Pitot arm", (-0.12, f * 0.19, 1.00), (-0.12, f * 0.23, 1.10), 0.014, "JetPanel", n=8)
                g.tube("Pitot head", (-0.12, f * 0.23, 1.10), (-0.05, f * 0.23, 1.105), 0.010, "JetPetal", n=8)
                g.box("Canopy breaker", (-0.10, f * 0.12, 1.135), (0.07, 0.018, 0.06), "JetPetal", 0.004)
                g.torus("Ejection handle", (0.34, f * 0.20, 0.10), (0, 1, 0), 0.045, 0.012, "JetHandle", 16, 6)
                for k_ in range(3):
                    g.torus("Ejection stripe", (0.34 + 0.045 * cos(1.0 + k_), f * 0.20, 0.10 + 0.045 * sin(1.0 + k_)), (sin(1.0 + k_), 0, -cos(1.0 + k_)), 0.0125, 0.003, "JetPanel", 10, 4)
                for zz in (0.2, 0.45, 0.7):
                    g.tube("Seat bolt", (-0.10, f * 0.228, zz), (-0.10, f * 0.238, zz), 0.012, "JetPetal", n=6)
            g.box("Seat placard", (0.10, 0.2535, 0.12), (0.10, 0.002, 0.05), "JetAmber")
        g.box("Seat cushion", (0.12, 0, 0.02), (0.44, 0.40, 0.10), "JetCushion", 0.03)
        if not pilot:
            return
        with placed(g, Matrix.Rotation(-lean * 0.8, 4, "Y")):
            g.ball("Torso", (0.09, 0, 0.36), (0.125, 0.205, 0.31), "JetSuit", 24, 14)
            g.ball("Vest", (0.105, 0, 0.38), (0.128, 0.195, 0.245), "JetVest", 24, 12)
            g.ball("Collar", (0.098, 0, 0.625), (0.085, 0.115, 0.045), "JetVest", 18, 8)
            g.ball("Hips", (0.13, 0, 0.09), (0.16, 0.19, 0.12), "JetSuit", 16, 10)
            for f in (1, -1):
                g.ball("Shoulder", (0.09, f * 0.19, 0.55), (0.085, 0.085, 0.085), "JetSuit", 16, 10)
                g.line("Harness", k.curve([(0.03, f * 0.09, 0.67), (0.175, f * 0.10, 0.56), (0.240, f * 0.09, 0.38), (0.205, f * 0.06, 0.14)], 5), 0.018, "JetStrap", 6)
                g.box("Harness buckle", (0.232, f * 0.095, 0.47), (0.022, 0.046, 0.036), "JetPetal", 0.004)
                for zz in (0.27, 0.36):
                    g.box("Vest pocket", (0.200, f * 0.125, zz), (0.055, 0.075, 0.075), "JetVest", 0.012)
                g.box("Shoulder patch", (0.09, f * 0.268, 0.50), (0.075, 0.006, 0.07), "JetPatch", 0.002)
            g.line("Lap belt", k.curve([(0.05, 0.19, 0.12), (0.22, 0.12, 0.16), (0.255, 0, 0.155), (0.22, -0.12, 0.16), (0.05, -0.19, 0.12)], 4), 0.020, "JetStrap", 6)
            g.box("Belt buckle", (0.268, 0, 0.155), (0.02, 0.06, 0.05), "JetPetal", 0.004)
        top = Vector((sin(-lean * 0.8) * 0.80 + 0.12, 0, 0.80 * cos(lean * 0.8) + 0.02))
        with moving(g, head):
            with placed(g, Matrix.Translation(top)):
                g.tube("Neck", (-0.015, 0, -0.17), (0, 0, -0.06), 0.060, "JetSuit", n=14)
                g.ball("Helmet", (0, 0, 0), (0.150, 0.128, 0.140), helmet, 32, 18)
                g.ball("Visor", (0.028, 0, 0.008), (0.134, 0.122, 0.090), "JetVisor", 32, 16)
                g.ball("Visor cover", (0.012, 0, 0.034), (0.146, 0.1295, 0.118), helmet, 32, 16)
                g.tube("Visor knob", (0.075, 0, 0.140), (0.085, 0, 0.152), 0.011, "JetPanel", n=10)
                g.torus("Helmet edge", (-0.006, 0, -0.062), (0.35, 0, 1), 0.121, 0.0075, "JetPanel", 32, 6)
                g.ball("Mask", (0.112, 0, -0.066), (0.060, 0.052, 0.056), "JetMask", 18, 12)
                g.tube("Mask valve", (0.155, 0, -0.082), (0.180, 0, -0.092), 0.021, "JetKey", 0.017, 14)
                g.line("Air hose", k.curve([(0.165, 0, -0.10), (0.175, 0.035, -0.20), (0.120, 0.090, -0.31)], 6), 0.020, "JetMask", 10)
                for i in range(6):
                    p = k.curve([(0.165, 0, -0.10), (0.175, 0.035, -0.20), (0.120, 0.090, -0.31)], 6)[1 + 2 * i]
                    g.torus("Hose rib", p, (0.1, 0.3, -1), 0.0205, 0.0035, "JetPanel", 12, 5)
                for f in (1, -1):
                    g.ball("Ear cup", (-0.018, f * 0.118, -0.018), (0.048, 0.020, 0.056), helmet, 16, 8)
                    g.line("Mask strap", [(0.100, f * 0.045, -0.05), (0.055, f * 0.112, -0.040), (0.004, f * 0.133, -0.030)], 0.0065, "JetStrap", 6)
                    g.box("Bayonet", (0.010, f * 0.134, -0.030), (0.028, 0.008, 0.018), "JetPetal", 0.002)
                g.box("Helmet tape", (-0.03, 0, 0.1385), (0.05, 0.07, 0.004), "JetWhite", 0.001)
        g.line("Air hose", k.curve([top + Vector((0.120, 0.090, -0.30)), top + Vector((0.07, 0.15, -0.42)), top + Vector((0.0, 0.215, -0.58))], 5), 0.020, "JetMask", 8)
        for f in (1, -1):
            shoulder = Vector((0.09 - 0.55 * sin(lean * 0.8), f * 0.21, 0.54))
            hand = Vector((0.42, f * 0.24, 0.24))
            elbow = Vector((0.12, f * 0.29, 0.28))
            g.line("Upper arm", k.curve([shoulder, shoulder.lerp(elbow, 0.5) + Vector((-0.01, f * 0.01, 0)), elbow], 5), 0.057, "JetSuit", 12)
            g.ball("Elbow", elbow, (0.060, 0.056, 0.060), "JetSuit", 14, 8)
            g.line("Forearm", k.curve([elbow, elbow.lerp(hand, 0.5), hand], 5), 0.046, "JetSuit", 12)
            g.torus("Cuff", elbow.lerp(hand, 0.86), hand - elbow, 0.044, 0.009, "JetVest", 16, 6)
            g.ball("Glove", hand + Vector((0.02, 0, 0)), (0.055, 0.042, 0.045), "JetVest", 14, 8)
            for i in range(4):
                g.line("Finger", [hand + Vector((0.055, f * (0.026 - 0.017 * i), 0.018)), hand + Vector((0.085, f * (0.024 - 0.016 * i), 0.0)), hand + Vector((0.070, f * (0.022 - 0.015 * i), -0.028))], 0.0095, "JetVest", 6)
            g.line("Leg", k.curve([(0.18, f * 0.11, 0.09), (0.48, f * 0.13, 0.20), (0.66, f * 0.13, 0.14), (0.86, f * 0.11, -0.12)], 5), 0.080, "JetSuit", 12)
            g.box("Knee pocket", (0.50, f * 0.165, 0.265), (0.16, 0.10, 0.03), "JetVest", 0.012)
        g.box("Knee board", (0.56, 0.13, 0.292), (0.18, 0.13, 0.012), "JetWhite", 0.003, Matrix.Rotation(0.12, 4, "Y"))


def display(g, y, z, w, h, x=-0.028, keys=5, art=0):
    """A screen in its bezel with a row of keys on every side, showing something: 0 a radar, 1 a map, 2 engine figures."""
    g.box("Display bezel", (x, y, z), (0.018, w, h), "JetConsole", 0.004)
    g.box("Display", (x - 0.010, y, z), (0.004, w * 0.76, h * 0.76), "JetScreen")
    for i in range(keys):
        t = (i - (keys - 1) / 2) / keys * 0.76
        for a, b in ((0.44, t), (-0.44, t), (t, 0.44), (t, -0.44)):
            g.box("Display key", (x - 0.011, y + a * w, z + b * h), (0.006, 0.07 * w, 0.07 * h), "JetKey")
    ink = lambda a, b, c, e, paint="JetSymbol": g.box("Symbol", (x - 0.0125, y + a * w, z + b * h), (0.001, c * w, e * h), paint)
    if art == 0:
        for r in (0.12, 0.22, 0.32):
            for i in range(9):
                q = pi / 4 + i * pi / 18
                g.box("Symbol", (x - 0.0125, y + r * w * cos(q), z - 0.24 * h + 1.5 * r * h * sin(q)), (0.001, 0.045 * w, 0.010 * h), "JetSymbol", 0, Matrix.Rotation(q + pi / 2, 4, "X"))
        ink(0.08, 0.10, 0.03, 0.03, "JetAmber")
        ink(-0.12, 0.18, 0.03, 0.03, "JetAmber")
    elif art == 1:
        for a, b, c, e in ((0, 0, 0.62, 0.010), (0.1, 0, 0.010, 0.62), (-0.15, 0.12, 0.26, 0.010), (-0.22, -0.12, 0.010, 0.30), (0.2, -0.2, 0.22, 0.010)):
            ink(a, b, c, e)
        ink(0, 0, 0.05, 0.05, "JetAmber")
    else:
        for i in range(5):
            ink(-0.22 + 0.11 * i, -0.10 + 0.03 * (i % 3), 0.035, 0.30 + 0.06 * (i % 3), "JetAmber" if i == 3 else "JetSymbol")
        for i in range(3):
            ink(-0.02, 0.18 + 0.055 * i, 0.44 - 0.1 * i, 0.012)


def dash(g, at, d, z, wide, high, screens=3, hood=0.34, hud=True):
    """An instrument panel at d facing aft, `z` its top edge: screens, a keypad and round dials under a hood, with the head-up display on it."""
    with placed(g, at.local(d, 0, z)):
        g.box("Instrument panel", (0, 0, -high / 2), (0.05, wide, high), "JetPanel", 0.01)
        k.recalc(g.loft("Panel hood", [[(x, wide * q * cos(i * pi / 16), h * sin(i * pi / 16) - 0.02) for i in range(17)] for x, q, h in ((-0.10, 0.54, 0.055), (hood * 0.5, 0.48, 0.05), (hood, 0.34, 0.01))], "JetPanel"))
        for i in range(screens):
            q = min(wide / screens * 0.82, high * 0.52)
            display(g, (i - (screens - 1) / 2) * wide / screens, -high * 0.42, q, q, art=i % 3)
        for f in (1, -1):  # dials and lights below and beside them
            for i, (y, zz, r) in enumerate(((0.10, -0.80, 0.032), (0.24, -0.82, 0.026), (0.37, -0.80, 0.026))):
                c = Vector((-0.026, f * y * wide, zz * high))
                g.tube("Dial rim", c, c - Vector((0.010, 0, 0)), r, "JetConsole", n=20)
                g.tube("Dial", c - Vector((0.010, 0, 0)), c - Vector((0.0112, 0, 0)), r * 0.84, "JetTub", n=20)
                g.box("Dial needle", c - Vector((0.0118, 0, 0)), (0.0008, r * 0.12, r * 1.3), "JetWhite", 0, Matrix.Rotation(0.6 + 1.1 * i * f, 4, "X"))
                for j in range(8):
                    a = j * tau / 8
                    g.box("Dial mark", c + Vector((-0.0118, r * 0.70 * cos(a), r * 0.70 * sin(a))), (0.0008, r * 0.08, r * 0.08), "JetWhite")
            for i in range(4):
                g.box("Warning light", (-0.028, f * (0.18 + 0.075 * i) * wide, -0.055 * high), (0.006, 0.055 * wide, 0.045 * high), ("JetAmber", "JetKey", "JetKey", "JetRed")[i])
        if hud:
            g.box("HUD base", (0.06, 0, 0.05), (0.26, 0.15, 0.07), "JetPanel", 0.01)
            g.tube("HUD lens", (0.02, 0, 0.084), (0.02, 0, 0.090), 0.058, "JetVisor", n=24)
            g.box("Keypad", (-0.075, 0, 0.012), (0.022, 0.17, 0.10), "JetConsole", 0.004)
            for i in range(4):
                for j in range(3):
                    g.box("Keypad key", (-0.088, -0.057 + 0.038 * i, -0.014 + 0.026 * j), (0.006, 0.028, 0.018), "JetKey")
            for f in (1, -1):
                g.tube("HUD post", (-0.02, f * 0.085, 0.05), (-0.09, f * 0.085, 0.20), 0.007, "JetPanel", n=8)
                g.tube("HUD post", (0.06, f * 0.085, 0.07), (-0.05, f * 0.085, 0.215), 0.006, "JetPanel", n=8)
            lean = Matrix.Rotation(-0.45, 4, "Y")
            glass(g.box("HUD glass", (-0.055, 0, 0.145), (0.006, 0.165, 0.17), "JetHud", 0, lean))
            for y, zz, w, h in ((0, 0.0, 0.020, 0.0018), (0.038, 0.025, 0.026, 0.0016), (-0.038, 0.025, 0.026, 0.0016), (0.038, -0.025, 0.026, 0.0016), (-0.038, -0.025, 0.026, 0.0016), (0, 0.055, 0.075, 0.0016), (0.062, 0, 0.012, 0.012), (-0.062, 0, 0.012, 0.012)):
                g.box("HUD symbol", Vector((-0.060, y, 0.145)) + lean @ Vector((0, 0, zz)), (0.0008, w, h), "JetSymbol", 0, lean)


def consoles(g, at, d0, d1, z, y0, y1, side_stick=False, seed=3):
    """The consoles beside the pilot from d0 back to d1, their tops at `z`, between y0 and y1 to a side: panels of switches and
    knobs, the throttle on the left, and the stick on the right or, by default, between the knees."""
    dice = random.Random(seed)
    long, mid, wide = d1 - d0, (y0 + y1) / 2, y1 - y0
    with placed(g, at.local(d0, 0, z)):
        for f in (1, -1):
            g.box("Console", (-long / 2, f * mid, -0.13), (long, wide, 0.26), "JetTub", 0.008)
            x = -0.02
            while x > -long + 0.09:
                deep = dice.uniform(0.075, 0.15)
                g.box("Console panel", (x - deep / 2, f * mid, 0.002), (deep - 0.008, wide * 0.92, 0.008), "JetConsole")
                for j in range(dice.randint(3, 6)):
                    p = Vector((x - deep * dice.uniform(0.2, 0.8), f * (mid + wide * dice.uniform(-0.34, 0.34)), 0.006))
                    if dice.random() < 0.45:
                        g.tube("Knob", p, p + Vector((0, 0, 0.018)), 0.010, "JetPanel", 0.008, 10)
                        g.box("Knob mark", p + Vector((0.004, 0, 0.0185)), (0.007, 0.002, 0.001), "JetWhite")
                    else:
                        g.tube("Switch nut", p, p + Vector((0, 0, 0.004)), 0.0055, "JetPetal", n=6)
                        g.tube("Switch", p, p + Vector((dice.choice((-0.006, 0.006)), 0, 0.018)), 0.0022, "JetPetal", 0.003, 6)
                for j in range(dice.randint(1, 3)):
                    g.box("Panel text", (x - deep * dice.uniform(0.15, 0.85), f * (mid + wide * dice.uniform(-0.25, 0.25)), 0.0065), (0.004, dice.uniform(0.018, 0.045), 0.001), "JetWhite")
                x -= deep
        g.box("Throttle slot", (-0.20, mid, 0.008), (0.26, 0.05, 0.010), "JetPanel", 0.002)
        g.box("Throttle arm", (-0.17, mid, 0.05), (0.03, 0.022, 0.09), "JetKey", 0.004)
        g.box("Throttle grip", (-0.165, mid - 0.012, 0.105), (0.075, 0.075, 0.045), "JetPanel", 0.014)
        base = Vector((-0.22, -mid, 0.0)) if side_stick else Vector((-0.10, 0, -0.14))
        high = 0.13 if side_stick else 0.30
        g.tube("Stick boot", base, base + Vector((0, 0, high * 0.35)), 0.042, "JetPanel", 0.018, 16)
        g.tube("Stick", base + Vector((0, 0, high * 0.3)), base + Vector((0.01, 0, high * 0.6)), 0.014, "JetKey", n=10)
        g.line("Stick grip", k.curve([base + Vector((0.010, 0, high * 0.55)), base + Vector((0.020, 0, high * 0.8)), base + Vector((0.008, 0, high))], 5), 0.021, "JetPanel", 12)
        g.ball("Stick head", base + Vector((0.006, 0, high + 0.012)), (0.028, 0.030, 0.022), "JetPanel", 14, 8)
        g.tube("Stick button", base + Vector((-0.015, 0.010, high + 0.024)), base + Vector((-0.020, 0.010, high + 0.034)), 0.006, "JetRed", n=8)


def mirrors(g, on, spots, wide=0.13, high=0.05):
    """Mirrors inside a canopy bow, at (d, line) on its skin."""
    for d, t in spots:
        c, n = Vector(on(d, t)), (Vector(on(d, t, 0.01)) - Vector(on(d, t))).normalized()
        ahead = Vector((1, 0, 0))
        side = n.cross(ahead).normalized()
        up = (n - ahead * n.dot(ahead)).normalized()
        turn = Matrix((ahead, side, up)).transposed().to_4x4()
        s = 0.23
        g.box("Mirror frame", c - up * 0.013, (0.004, wide * s, high * s), "JetPanel", 0.001, turn)
        g.box("Mirror", c - up * 0.013 - ahead * 0.0024, (0.0008, wide * s * 0.88, high * s * 0.8), "JetMirror", 0, turn)


def placard(g, at, wide, lines, paint, high=0.030, gap=0.0016, seed=1):
    """Small print on a surface of (across, up) in units: too small to read, so each word is a bar."""
    dice = random.Random(seed)
    pile = Pile()
    for i in range(lines):
        x, end = -wide / 2, wide / 2 - wide * dice.uniform(0, 0.25) * (i > 0)
        y = high * ((lines - 1) / 2 - i) * 1.6
        while x < end:
            word = min(end - x, high * dice.uniform(1.2, 4.0))
            pile.add([Vector(at(a, b, gap)) for a, b in ((x, y - high / 2), (x + word, y - high / 2), (x + word, y + high / 2), (x, y + high / 2))], [(0, 1, 2, 3)])
            x += word + high * 0.6
    obj = pile.done(g, "Placard text", paint, flat=True)
    return k.outward(obj, Vector(at(0, 0, 0.01)) - Vector(at(0, 0, 0)))


def warning(g, at, size, paint="JetRed", text="DANGER"):
    """The triangle that warns of an intake or a charge, with its words below."""
    ring = [(size * 0.5 * cos(a), size * 0.5 * sin(a)) for a in (pi / 2, pi * 7 / 6, pi * 11 / 6)]
    seams(g, lambda a, b, gap: at(a, b, gap), [[*ring, ring[0]]], size * 0.10, paint, 0.0016, 0.03, "Warning triangle")
    placard(g, lambda a, b, gap: at(a, b - size * 0.62, gap), size * 1.1, 2, paint, size * 0.07)


def dispenser(g, on, d0, d1, v0, v1, m=5, n=6, frame="JetPetal"):
    """A block of countermeasure tubes, flush with the skin: `m` by `n` caps in a bolted frame."""
    k.tile(g, "Dispenser", on, [(d0, v0), (d1, v0), (d1, v1), (d0, v1)], "JetPanel", 0.0012, Vector(on((d0 + d1) / 2, (v0 + v1) / 2, 0.01)) - Vector(on((d0 + d1) / 2, (v0 + v1) / 2, 0)))
    seams(g, on, [[(d0, v0), (d1, v0), (d1, v1), (d0, v1), (d0, v0)]], 0.0040, frame, 0.0018)
    pile = Pile()
    for i in range(m):
        for j in range(n):
            a, b = lerp(d0, d1, (i + 0.12) / m), lerp(d0, d1, (i + 0.88) / m)
            c, e = lerp(v0, v1, (j + 0.12) / n), lerp(v0, v1, (j + 0.88) / n)
            pile.add([Vector(on(*q, 0.0020)) for q in ((a, c), (b, c), (b, e), (a, e))], [(0, 1, 2, 3)])
    k.outward(pile.done(g, "Dispenser caps", "JetKey", flat=True), Vector(on((d0 + d1) / 2, (v0 + v1) / 2, 0.01)) - Vector(on((d0 + d1) / 2, (v0 + v1) / 2, 0)))


def panel(g, on, outline, seam, bolt, width=0.0019, inset=0.028, pitch=0.075, r=0.0011):
    """An access panel of any convex outline in metres, with a row of fasteners just inside its joint."""
    ring = [*outline, outline[0]]
    seams(g, on, [ring], width, seam)
    c = [sum(p[i] for p in outline) / len(outline) for i in (0, 1)]
    spots = []
    for a, b in itertools.pairwise(ring):
        long = math.dist(a, b)
        n = max(1, round(long / pitch))
        for i in range(n):
            p = [lerp(a[j], b[j], (i + 0.5) / n) for j in (0, 1)]
            away = math.dist(p, c)
            spots.append(tuple(lerp(p[j], c[j], inset / max(away, 0.05)) for j in (0, 1)))
    fasteners(g, on, spots, r, bolt)


def grid(g, on, d0, d1, v0, v1, m, n, seam, bolt, skip=(), **options):
    """A patchwork of `m` by `n` panels over an area, each with its own fasteners."""
    for i in range(m):
        for j in range(n):
            if (i, j) not in skip:
                a, b, c, e = lerp(d0, d1, i / m), lerp(d0, d1, (i + 1) / m), lerp(v0, v1, j / n), lerp(v0, v1, (j + 1) / n)
                panel(g, on, [(a, c), (b, c), (b, e), (a, e)], seam, bolt, **options)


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


def pylon(g, at, wing, y, paint, seam, long=2.0, deep=0.30, thick=0.085, front=None):
    """A bare pylon below a wing. Give its `front` where it must start behind a flap."""
    d, chord, z, _ = sample(wing.rows, y)
    front, long = d + 0.10 if front is None else front, min(long, chord * 0.86)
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
