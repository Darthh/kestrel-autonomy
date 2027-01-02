"""The cockpits that KestrelBeam's fighters are flown from in first person: F-16C, F-35A, F-15C, E and EX, F/A-18C and E.

Each fills the tub of its jet (fine_f16.py and so on) and stands in the same place, so that the nose, the canopy's frames and the
wings round it are the jet's own. The layouts follow the cockpit diagrams of the flight manuals that are public. Panels carry
parts called Screen_NAME, which dashboard/live/beam-displays.ts draws as it flies; Hinge_stick and Hinge_throttle move.

Lengths are in metres. On a Face, u runs to the pilot's right, v up and w out of the panel towards the pilot.
"""

import random
from collections import defaultdict
from functools import lru_cache
from math import cos, pi, sin, tau
from types import SimpleNamespace

import bpy
from mathutils import Matrix, Vector

import fighter_kit as f
import fine_f15
import fine_f16
import fine_f35
import fine_hornets
import fine_kit as k
from fleet_geometry import lerp

PALETTE = {
    "CabGrey": "70777a", "CabShade": "2d3134", "CabBlack": "141517", "CabFace": "1d1f21", "CabTrim": "34383b", "CabRubber": "0d0e0f", "CabCover": "222324",
    "CabSteel": "a3a5a6", "CabWorn": "5d6163", "CabKey": "3b4043", "CabWhite": "dfe3da", "CabIvory": "dfe3da", "CabYellow": "dba811", "CabRed": "b5201b", "CabAmber": "e89a2c", "CabGreen": "4fd08a",
    "CabHose": "3d4138", "CabLens": "0a1512", "CabCombiner": "a9cbbd", "CabScreen": "030404", "CabMirror": "b9c4cc",
}
# The print on a panel has the finish that KestrelBeam lets glow at night.
FINISH = {
    "CabGrey": (0, 0.55, 0), "CabShade": (0, 0.60, 0), "CabBlack": (0, 0.46, 0), "CabFace": (0, 0.58, 0), "CabTrim": (0, 0.50, 0), "CabRubber": (0, 0.72, 0), "CabCover": (0, 0.86, 0),
    "CabSteel": (1, 0.32, 0), "CabWorn": (1, 0.42, 0), "CabKey": (0, 0.42, 0), "CabWhite": (0, 0.10, 1.0), "CabIvory": (0, 0.42, 0), "CabAmber": (0, 0.10, 1.0), "CabGreen": (0, 0.10, 1.0), "CabYellow": (0, 0.48, 0), "CabRed": (0, 0.38, 0),
    "CabHose": (0, 0.66, 0), "CabLens": (0, 0.06, 1.0), "CabCombiner": (0, 0.05, 1.0), "CabScreen": (0, 0.08, 1.0), "CabMirror": (1, 0.05, 0),
}
CLEAR = {"CabCombiner": 0.10}


@lru_cache(maxsize=None)
def glyphs(text):
    """A word as flat points and faces, one unit high."""
    font = bpy.data.curves.new("Print", "FONT")
    font.body, font.resolution_u = text, 1
    obj = bpy.data.objects.new("Print", font)
    bpy.context.scene.collection.objects.link(obj)
    geo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    shape = geo.to_mesh()
    points, faces = [(v.co.x / 0.70, v.co.y / 0.70) for v in shape.vertices], [tuple(p.vertices) for p in shape.polygons]
    geo.to_mesh_clear()
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(font)
    return points, faces, max(x for x, _ in points)


class Face:
    """A panel's surface, on which its fittings are placed. What is built inside `with` lies in its own u, v and w."""

    def __init__(self, g, at, spot, right=(0, -1, 0), out=(-1, 0, 0)):
        u, w = Vector(right).normalized(), Vector(out).normalized()
        u = (u - w * u.dot(w)).normalized()
        self.g, self.u = g, u
        self.matrix = Matrix.Translation(at(*spot)) @ Matrix.Scale(at.s, 4) @ Matrix((u, w.cross(u), w)).transposed().to_4x4()

    def __enter__(self):
        self.start, self.piles = len(self.g.parts), defaultdict(k.Pile)
        return self

    def __exit__(self, *_):
        for (paint, flat), pile in self.piles.items():
            pile.done(self.g, "Print" if flat else "Fittings", paint, False, flat)
        for obj in self.g.parts[self.start:]:
            obj.data.transform(self.matrix)

    def box(self, u, v, wide, high, w0, w1, paint, bevel=0.0, turn=0.0):
        return self.g.box("Block", (u, v, (w0 + w1) / 2), (wide, high, w1 - w0), paint, bevel, Matrix.Rotation(turn, 4, "Z") if turn else None)

    def rod(self, u, v, w0, w1, r, paint, end=None, n=16):
        return self.g.tube("Round", (u, v, w0), (u, v, w1), r, paint, end, n)

    def plate(self, outline, w0, w1, paint, r=0.008):
        obj = k.prism(self.g, "Plate", outline, w0, w1, paint, r=r, trim=0.0015)
        mid = sum((Vector(p) for p in outline), Vector((0, 0))) / len(outline)
        for a, b in zip(outline, outline[1:] + outline[:1]):  # screws along its edge
            a, b = Vector(a), Vector(b)
            n = max(1, round((b - a).length / 0.085))
            for i in range(n):
                p = a.lerp(b, (i + 0.5) / n)
                self.screw(*(p + (mid - p).normalized() * 0.009), 0.0034, w1, i + p.x * 9)
        obj.data.transform(Matrix(((0, 1, 0, 0), (0, 0, 1, 0), (1, 0, 0, 0), (0, 0, 0, 1))))
        return obj

    def bar(self, u, v, wide, high, paint="CabWhite", w=0.0004, turn=0.0):
        """A mark printed on the panel."""
        c, s = cos(turn), sin(turn)
        self.piles[paint, True].add([Vector((u + a * wide / 2 * c - b * high / 2 * s, v + a * wide / 2 * s + b * high / 2 * c, w)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(0, 1, 2, 3)])

    def ink(self, text, u, v, high=0.0045, paint="CabWhite", w=0.0004, room=None, side=0):
        """A word about (u, v), or starting (side 1) or ending (-1) there, no wider than `room`."""
        points, faces, long = glyphs(text)
        wide = high * 0.92
        if room and long * wide > room:
            wide = room / long
            high = min(high, wide * 1.35)
        left = u - long * wide * (0.5 - side / 2)
        self.piles[paint, True].add([Vector((left + x * wide, v + (y - 0.5) * high, w)) for x, y in points], faces)

    def screw(self, u, v, r=0.0032, w=0.0, turn=0.6):
        ring = [(cos(i * tau / 8), sin(i * tau / 8)) for i in range(8)]
        self.piles["CabWorn", False].add([Vector((u + r * a, v + r * b, w)) for a, b in ring] + [Vector((u + 0.82 * r * a, v + 0.82 * r * b, w + 0.0013)) for a, b in ring],
                                         [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8)] + [tuple(range(8, 16))])
        self.bar(u, v, 1.3 * r, 0.28 * r, "CabBlack", w + 0.0015, turn)

    def toggle(self, u, v, up=1, w=0.0):
        self.rod(u, v, w, w + 0.0030, 0.0058, "CabWorn", n=6)
        self.rod(u, v, w + 0.0028, w + 0.0050, 0.0040, "CabSteel", 0.0032, 10)
        self.g.tube("Bat", (u, v, w + 0.004), (u, v + up * 0.0075, w + 0.0205), 0.0017, "CabSteel", 0.0030, 8)
        self.g.ball("Bat tip", (u, v + up * 0.0076, w + 0.0207), (0.0030, 0.0030, 0.0024), "CabSteel", 8, 5)

    def guard(self, u, v, paint="CabRed", w=0.0):
        """A switch under a cover that has to be lifted first."""
        for s in (1, -1):
            self.box(u + s * 0.0078, v, 0.0016, 0.032, w, w + 0.014, paint, 0.0005)
        self.box(u, v + 0.002, 0.0172, 0.028, w + 0.0130, w + 0.0150, paint, 0.0007)
        self.box(u, v - 0.0125, 0.0172, 0.003, w + 0.002, w + 0.0150, paint, 0.0007)
        self.g.tube("Hinge pin", (u - 0.0095, v + 0.0155, w + 0.006), (u + 0.0095, v + 0.0155, w + 0.006), 0.0022, "CabWorn", n=8)

    def knob(self, u, v, r=0.0085, turn=0.0, marks=7, w=0.0, high=0.014):
        for i in range(marks):
            a = lerp(-2.3, 2.3, i / max(1, marks - 1))
            self.bar(u + 1.62 * r * sin(a), v + 1.62 * r * cos(a), 0.0009, 0.30 * r, "CabWhite", w + 0.0004, -a)
        self.rod(u, v, w, w + 0.0030, 1.22 * r, "CabBlack", 1.15 * r, 20)
        self.rod(u, v, w + 0.0030, w + high, 0.94 * r, "CabBlack", 0.84 * r, 20)
        ridges = self.piles["CabBlack", False]
        for i in range(12):
            a = i * tau / 12
            ridges.add([Vector((u + q * r * cos(a + b), v + q * r * sin(a + b), w + c)) for c in (0.0035, high - 0.0015) for q, b in ((0.90, -0.10), (1.02, 0.0), (0.90, 0.10))], [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 5)])
        self.bar(u + 0.42 * r * sin(turn), v + 0.42 * r * cos(turn), 0.0013, 0.80 * r, "CabWhite", w + high + 0.0003, -turn)

    def key(self, u, v, wide, high, text="", paint="CabKey", ink="CabWhite", w=0.0, lift=0.0050, size=None):
        self.box(u, v, wide + 0.0016, high + 0.0016, w - 0.001, w + 0.0012, "CabBlack")
        self.box(u, v, wide, high, w, w + lift, paint, 0.0009)
        for i, line in enumerate(text.split("|") if text else ()):
            n = text.count("|") + 1
            tall = size or min(0.0046, 0.55 * high / n)
            self.ink(line, u, v + ((n - 1) / 2 - i) * tall * 1.45, tall, ink, w + lift + 0.0003, 0.86 * wide)

    def pane(self, name, u, v, wide, high, w, round_=False):
        """Something for beam-displays.ts to draw on."""
        rim = [(0.5 * cos(i * tau / 40), 0.5 * sin(i * tau / 40)) for i in range(40)] if round_ else [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]
        obj = self.g.mesh("Screen_" + name, [Vector((u + a * wide, v + b * high, w)) for a, b in rim], [tuple(range(len(rim)))], "CabScreen")
        obj["axis"] = [self.u.x, self.u.z, -self.u.y]  # which way is right, in the axes of glTF
        obj["flat"] = obj["lit"] = True
        return obj

    def screen(self, name, u, v, wide, high, keys=5, frame=0.029, deep=0.016, ends=True, side=None):
        """A display in its bezel, with a row of keys along every side and rockers in the corners. `side` is how many keys the upright ones have."""
        W, H, side = wide + 2 * frame, high + 2 * frame, keys if side is None else side
        for s in (1, -1):
            self.box(u, v + s * (high + frame) / 2, W, frame, 0, deep, "CabFace", 0.0028)
            self.box(u + s * (wide + frame) / 2, v, frame, high + 0.004, 0, deep, "CabFace", 0.0016)
        lip = self.piles["CabRubber", False]
        ring = lambda q, w: [Vector((u + a * (wide / 2 + q), v + b * (high / 2 + q), w)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        lip.add(ring(0.0035, deep + 0.0003) + ring(-0.0004, 0.005), [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)])
        self.pane(name, u, v, wide, high, 0.0055)
        for s in (1, -1):
            for n, flat in ((keys, True), (side, False)):
                long, mid = (wide, v + s * (high / 2 + 0.56 * frame)) if flat else (high, u + s * (wide / 2 + 0.56 * frame))
                for i in range(n):
                    t = (i - (n - 1) / 2) * long / n * 0.94
                    a, b = (u + t, mid) if flat else (mid, v + t)
                    self.key(a, b, *((0.0125, 0.0098) if flat else (0.0098, 0.0125)), w=deep, lift=0.0038)
                    inward = s * 0.0100
                    self.bar(a if flat else a - inward, b - inward if flat else b, *((0.0010, 0.0042) if flat else (0.0042, 0.0010)), "CabWhite", deep + 0.0004)
                    if i:
                        q = t - 0.47 * long / n
                        self.bar(u + q if flat else mid, mid if flat else v + q, *((0.0008, 0.009) if flat else (0.009, 0.0008)), "CabWorn", deep + 0.0004)
        if ends:
            for s, word in ((1, "CON"), (-1, "BRT")):
                for q, under in ((1, word), (-1, ("SYM", "GAIN")[s > 0])):
                    a, b = u + s * (wide / 2 + 0.55 * frame), v + q * (high / 2 + 0.50 * frame)
                    self.box(a, b, 0.0115, 0.0165, deep, deep + 0.0045, "CabKey", 0.0012)
                    self.bar(a, b + 0.0045, 0.0040, 0.0007, w=deep + 0.0049)
                    self.bar(a, b + 0.0045, 0.0007, 0.0040, w=deep + 0.0050)
                    self.bar(a, b - 0.0045, 0.0040, 0.0007, w=deep + 0.0049)
                    self.ink(under, a - s * 0.0105, b, 0.0028, w=deep + 0.0004, side=-s)
        for a in (1, -1):
            for b in (1, -1):
                self.screw(u + a * (W / 2 - 0.0045), v + b * (H / 2 - 0.0045), 0.0027, deep)

    def gauge(self, name, u, v, r, knob=False, lift=0.0):
        """A round instrument behind its own glass."""
        self.box(u, v, 2.22 * r, 2.22 * r, 0, 0.0065 + lift, "CabBlack", min(0.006, 0.2 * r))
        self.g.torus("Gauge ring", (u, v, 0.0075 + lift), (0, 0, 1), 1.0 * r, 0.0026, "CabTrim", 40, 8)
        self.pane(name, u, v, 2 * r, 2 * r, 0.0078 + lift, True)
        for a in (1, -1):
            for b in (1, -1):
                self.screw(u + a * 0.95 * r, v + b * 0.95 * r, 0.0024, 0.0065 + lift)
        if knob:
            self.rod(u - 0.93 * r, v - 0.93 * r, 0.0065 + lift, 0.019 + lift, 0.0062, "CabBlack", 0.0056, 14)

    def slot(self, name, u, v, wide, high, lift=0.007):
        """A tape instrument or a small read-out in a plain frame."""
        self.box(u, v, wide + 0.012, high + 0.012, 0, lift, "CabBlack", 0.0025)
        self.pane(name, u, v, wide, high, lift + 0.0006)
        for a in (1, -1):
            for b in (1, -1):
                self.screw(u + a * (wide / 2 + 0.0035), v + b * (high / 2 + 0.0035), 0.0017, lift)

    def keypad(self, rows, u, v, pitch=0.0195, wide=0.0165, high=0.0145, tall=None, w=0.0):
        for j, row in enumerate(rows):
            for i, text in enumerate(row):
                if text:
                    self.key(u + (i - (len(row) - 1) / 2) * pitch, v - j * (tall or pitch * 0.92), wide, high, text, w=w)

    def controls(self, title, u, v, wide, high, rows):
        """A labelled panel of switches. In a row each word is a control: s: a switch, g: one under a red guard, y: under a yellow one,
        k: a knob, b: a button, l: a light, and - a gap. An underscore in its name is a space."""
        self.box(u, v, wide, high, 0, 0.006, "CabFace", 0.0016)
        for a in (1, -1):
            for b in (1, 0, -1) if high > 0.11 else (1, -1):
                self.screw(u + a * (wide / 2 - 0.006), v + b * (high / 2 - 0.007), 0.0036, 0.006, 0.6 * a + b)
        if title:
            self.ink(title, u, v + high / 2 - 0.0075, 0.0052, w=0.0064, room=wide - 0.030)
        top, deep = v + high / 2 - 0.013, (high - 0.016) / max(1, len(rows))
        for j, row in enumerate(rows):
            items, y = row.split(), top - (j + 0.5) * deep - 0.004
            for i, item in enumerate(items):
                if item == "-":
                    continue
                kind, name = item.split(":")
                x, room = u + ((i + 0.5) / len(items) - 0.5) * (wide - 0.010), (wide - 0.014) / len(items)
                name = name.replace("_", " ")
                up = (-1) ** (i * 3 + j + len(name))
                if kind == "s":
                    self.toggle(x, y, up, 0.006)
                elif kind in "gy":
                    self.guard(x, y, "CabRed" if kind == "g" else "CabYellow", 0.006)
                elif kind == "k":
                    self.knob(x, y, min(0.0105, 0.24 * room, 0.24 * deep), -1.5 + 0.7 * ((i + 2 * j + len(name)) % 5), w=0.006)
                elif kind in "bl":
                    self.key(x, y, min(0.021, 0.8 * room), 0.0125, name, "CabKey" if kind == "b" else "CabBlack", "CabWhite" if kind == "b" else "CabAmber", 0.006, 0.0045)
                    continue
                self.ink(name, x, y + min(0.0205, 0.46 * deep + 0.002), 0.0038, w=0.0064, room=0.94 * room)


def console(g, at, side, d0, d1, z, y0, y1, panels, paint="CabShade"):
    """The console on one side, from d0 back to d1, and the panels along it: (title, how long, rows)."""
    mid, wide = side * (y0 + y1) / 2, y1 - y0
    with Face(g, at, (d0, mid, z), out=(0, 0, 1)) as top:
        long = d1 - d0
        top.box(0, -long / 2, wide + 0.006, long, -0.30, -0.001, paint, 0.004)
        for s in (1, -1):  # the rails that the panels are screwed to
            top.box(s * (wide / 2 + 0.001), -long / 2, 0.005, long, -0.012, 0.0045, "CabWorn", 0.001)
        v = -0.004
        for title, deep, rows in panels:
            if rows is not None:
                top.controls(title, 0, v - deep / 2, wide - 0.006, deep - 0.003, rows)
            v -= deep
        if v > -long + 0.03:
            top.box(0, (v - long) / 2, wide - 0.006, long + v - 0.004, 0, 0.005, "CabFace", 0.0016)


def hood(g, at, rows, paint="CabCover"):
    """The glare shield over the panel, covered in dull cloth: rows of (d, half width, top, edge) from the pilot forward."""
    def ring(d, half, top, edge, n=36):
        out = []
        for i in range(n + 1):
            c, s = cos(pi * i / n), sin(pi * i / n)
            out.append(at(d, half * (abs(c) ** 0.5 if c > 0 else -abs(c) ** 0.5), edge + (top - edge) * s ** 0.5))
        return out
    k.crisp(k.recalc(g.loft("Glare shield", [ring(*row) for row in rows], paint)), 50)
    g.line("Shield lip", ring(*rows[0]), 0.0062 * at.s, "CabRubber", 10)
    (d, half, top, edge), b = rows[0], rows[1]
    t = 0.022 / max(0.03, d - b[0])
    seam = ring(d - 0.022, lerp(half, b[1], t), lerp(top, b[2], t) + 0.0008, lerp(edge, b[3], t))
    g.line("Shield seam", seam, 0.0016 * at.s, "CabRubber", 5)
    for p, q in zip(seam[2:-2:1], seam[3:-1:1]):
        g.tube("Stitch", p.lerp(q, 0.3), p.lerp(q, 0.6), 0.0021 * at.s, "CabTrim", n=5)


def grip(g, rows, paint="CabBlack", n=22):
    """A handle lofted through (up, ahead, half depth, half width)."""
    return g.loft("Grip", [[(x + a * cos(i * tau / n), b * sin(i * tau / n), z) for i in range(n)] for z, x, a, b in rows], paint)


def hat(g, p, out, r=0.0075, paint="CabTrim"):
    """A little switch that the thumb pushes four ways."""
    p, out = Vector(p), Vector(out).normalized()
    g.tube("Hat base", p, p + out * 0.004, r * 1.1, "CabBlack", n=14)
    g.tube("Hat stem", p + out * 0.003, p + out * 0.008, r * 0.5, "CabWorn", n=10)
    g.tube("Hat", p + out * 0.007, p + out * 0.0115, r * 0.86, paint, r * 0.68, 12)
    a = out.orthogonal().normalized()
    for i in range(4):
        q = Matrix.Rotation(i * pi / 2, 3, out) @ a
        g.ball("Hat ridge", p + out * 0.0115 + q * r * 0.5, (0.0016, 0.0016, 0.0013), paint, 6, 4)


def stick(g, at, d, y, z, high, sideways=False):
    """The control stick, its boot at (d, y, z) and its grip `high` above that."""
    key = f.hinged(g, "stick_C", at(d, y, z - (0.0 if sideways else 0.05)), (0, 0, 1))
    with k.placed(g, at.local(d, y, z)):
        if sideways:
            g.box("Stick base", (0, 0, 0.008), (0.115, 0.095, 0.016), "CabFace", 0.004)
        for i in range(5):  # the rubber boot
            g.torus("Boot fold", (0, 0, 0.018 + 0.009 * i), (0, 0, 1), 0.036 - 0.0052 * i, 0.0062, "CabRubber", 28, 8)
        with f.moving(g, key):
            g.tube("Stick shaft", (0, 0, 0.02), (0, 0, high + 0.01), 0.0115, "CabWorn", n=14)
            with k.placed(g, Matrix.Translation((0, 0, high)) @ Matrix.Rotation(-0.10 if sideways else 0.16, 4, "Y")):
                g.tube("Grip collar", (0, 0, -0.008), (0, 0, 0.006), 0.020, "CabWorn", n=20)
                grip(g, [(0.004, 0, 0.021, 0.018), (0.012, 0.001, 0.0225, 0.0195), (0.024, 0.002, 0.0195, 0.0170), (0.034, 0.003, 0.0205, 0.0178), (0.043, 0.003, 0.0190, 0.0170), (0.053, 0.003, 0.0205, 0.0178), (0.062, 0.003, 0.0192, 0.0172),
                         (0.073, 0.002, 0.0212, 0.0182), (0.084, -0.001, 0.0235, 0.0205), (0.096, -0.005, 0.0275, 0.0245), (0.109, -0.008, 0.0290, 0.0265), (0.119, -0.009, 0.0265, 0.0245), (0.125, -0.009, 0.0190, 0.0175)])
                g.ball("Hand rest", (-0.006, -0.018, 0.010), (0.026, 0.020, 0.0055), "CabBlack", 18, 8)
                hat(g, (-0.022, -0.001, 0.121), (-0.45, 0, 1), 0.0082)
                hat(g, (-0.033, -0.012, 0.103), (-1, -0.25, 0.25), 0.0062)
                hat(g, (-0.031, -0.008, 0.083), (-1, -0.2, 0.1), 0.0060)
                g.tube("Release button", (-0.028, 0.014, 0.112), (-0.0365, 0.017, 0.1195), 0.0064, "CabRed", n=14)
                g.tube("Side button", (-0.006, 0.022, 0.090), (-0.006, 0.0285, 0.090), 0.0048, "CabTrim", n=12)
                g.line("Trigger", k.curve([(0.018, 0, 0.096), (0.033, 0, 0.088), (0.030, 0, 0.074), (0.021, 0, 0.066)], 5), 0.0048, "CabTrim", 8)
                g.line("Paddle", k.curve([(0.020, 0.004, 0.030), (0.034, 0.005, 0.022), (0.036, 0.005, 0.004)], 5), 0.0042, "CabTrim", 7)
                for i, zz in enumerate((0.030, 0.050, 0.070)):
                    g.tube("Grip screw", (0.002, -0.0165, zz), (0.002, -0.0188, zz), 0.0026, "CabWorn", n=8)


def throttle(g, at, d, y, z, twin, slide=0.13, tall=0.085):
    """The throttle on the left console, for one engine or two: levers that swing about an axle below it."""
    key = f.hinged(g, "throttle_C", at(d, y, z - 0.16), (0, 1, 0))
    with k.placed(g, at.local(d, y, z)):
        g.box("Throttle quadrant", (0, 0, 0.006), (2 * slide + 0.05, 0.115, 0.016), "CabFace", 0.004)
        for lane in (0.026, -0.026) if twin else (0.0,):
            g.box("Throttle slot", (0, lane, 0.0145), (2 * slide, 0.014, 0.002), "CabRubber")
            for s in (1, -1):  # brushes that keep dust out of it
                g.box("Slot brush", (0, lane + s * 0.0085, 0.0152), (2 * slide, 0.004, 0.0024), "CabTrim", 0.0008)
        with f.moving(g, key):
            for s in (1, -1) if twin else (0,):
                wide, mid = (0.047, s * 0.0252) if twin else (0.082, 0.0)
                g.box("Throttle arm", (0, s * 0.026, 0.045), (0.022, 0.008, 0.075), "CabWorn", 0.002)
                n, half = 20, wide / 2
                rings = []
                for t, q in ((-1, 0.72), (-0.93, 0.92), (-0.5, 1.0), (-0.1, 0.95), (0.3, 1.0), (0.75, 0.96), (0.93, 0.90), (1, 0.70)):
                    rings.append([(0.006 + (0.031 * q) * cos(a) * (1 + 0.16 * (cos(a) < 0)), mid + t * half, tall + (0.0235 * q) * sin(a) * (1 + 0.20 * (sin(a) > 0) * (cos(a) > 0))) for a in (i * tau / n for i in range(n))])
                k.recalc(g.loft("Throttle grip", rings, "CabBlack"))
                for i in range(3):  # ridges for the fingers
                    g.line("Grip rib", [(0.037, mid - half * 0.75 + 0.3 * half * (2 * i + 0.4), tall + q) for q in (-0.008, 0.004, 0.014)], 0.0022, "CabTrim", 6)
            inner = -0.050 if twin else -0.042
            hat(g, (-0.006, inner, tall + 0.008), (-0.2, -1, 0.1), 0.0066)
            hat(g, (0.014, inner, tall + 0.002), (0.1, -1, 0.0), 0.0058)
            g.tube("Cage button", (-0.018, inner, tall - 0.008), (-0.018, inner - 0.006, tall - 0.008), 0.0050, "CabRed", n=12)
            g.box("Slide switch", (-0.029, inner + 0.03, tall + 0.010), (0.010, 0.016, 0.008), "CabTrim", 0.002)
            g.tube("Range knob", (-0.030, inner + 0.055, tall + 0.002), (-0.040, inner + 0.055, tall + 0.002), 0.0075, "CabTrim", n=16)
        with Face(g, at, (d, y, z), out=(0, 0, 1)) as top:
            pass
    with Face(g, at, (d, y, z + 0.014), out=(0, 0, 1)) as top:
        for word, v in (("MAX", 0.92), ("MIL", 0.45), ("IDLE", -0.62), ("OFF", -0.95)):
            top.ink(word, 0.047, v * slide, 0.0042, room=0.018)
            top.bar(0.0365, v * slide, 0.004, 0.0010)


def head_up(g, at, d, z, wide, high, lean=0.52, ahead=0.07, foot=0.02, posts=True, second=False, low=False):
    """The head-up display on the glare shield at (d, z): the projector, its lens and the pane that shows its symbols."""
    with k.placed(g, at.local(d, 0, z)):
        g.box("HUD body", (ahead + 0.07, 0, foot - 0.030), (0.30, wide * 0.86, 0.060), "CabBlack", 0.008)
        g.box("HUD brow", (ahead + 0.005, 0, foot + 0.001), (0.16, wide * 0.70, 0.010), "CabFace", 0.003)
        g.tube("HUD lens", (ahead + 0.02, 0, foot + 0.004), (ahead + 0.02, 0, foot + 0.009), wide * 0.33, "CabLens", n=36)
        g.torus("HUD lens ring", (ahead + 0.02, 0, foot + 0.008), (0, 0, 1), wide * 0.335, 0.0032, "CabTrim", 36, 8)
        rise, back = high * cos(lean), high * sin(lean)
        for f_ in (1, -1):
            y = f_ * (wide / 2 + 0.004)
            if posts:
                side = [(ahead + 0.060, foot - 0.012), (ahead - 0.005, foot - 0.012), (ahead - 0.020 - 0.5 * back, foot + 0.55 * rise), (ahead - 0.006 - 0.5 * back, foot + 0.60 * rise), (ahead + 0.014, foot + 0.18 * rise)]
                k.prism(g, "HUD post", [(0, 0)] and [(x, zz) for x, zz in side], y - 0.003, y + 0.003, "CabBlack", r=0.006, trim=0.001).data.transform(Matrix(((0, 1, 0, 0), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))))
                for x, zz in ((ahead + 0.040, foot - 0.002), (ahead + 0.006, foot + 0.006), (ahead - 0.014 - 0.42 * back, foot + 0.50 * rise)):
                    g.tube("HUD bolt", (x, y, zz), (x, y + f_ * 0.0052, zz), 0.0036, "CabWorn", n=6)
            else:
                g.box("HUD foot", (ahead, y, foot + 0.012), (0.030, 0.007, 0.030), "CabBlack", 0.002)
        g.tube("Gun camera", (ahead + 0.10, 0, foot + 0.010), (ahead + 0.045, 0, foot + 0.018), 0.0125, "CabFace", n=18)
    for i in (0, 1) if second else (0,):
        shift = 0.055 * i
        with Face(g, at, (d - ahead + 0.5 * back - shift, 0, z + foot + 0.5 * rise + 0.008 + 0.03 * i), out=(-cos(lean), 0, -sin(lean))) as pane:
            if not i:
                pane.pane("hud", 0, 0, wide, high, 0.0022)
            f.glass(pane.box(0, 0, wide, high, -0.0018, 0.0018, "CabCombiner"))
            for s in (1, -1):
                pane.box(s * (wide / 2 + 0.0015), -0.1 * high, 0.003, 0.8 * high, -0.0028, 0.0028, "CabBlack", 0.0008)


def pedals(g, at, d, z):
    with k.placed(g, at.local(d, 0, z)):
        g.box("Heel plate", (-0.14, 0, 0.004), (0.30, 0.40, 0.006), "CabWorn", 0.001)
        for s in (1, -1):
            with k.placed(g, Matrix.Translation((0.03, s * 0.115, 0.125)) @ Matrix.Rotation(-0.42, 4, "Y")):
                g.box("Pedal", (0, 0, 0), (0.014, 0.092, 0.150), "CabWorn", 0.005)
                for i in range(6):
                    g.box("Pedal rib", (-0.0085, 0, -0.055 + 0.022 * i), (0.005, 0.080, 0.006), "CabRubber", 0.001)
                g.tube("Pedal arm", (0.012, 0, 0.05), (0.10, 0, 0.16), 0.011, "CabShade", n=10)


def walls(g, at, skin, sill, d0, d1, z, paint="CabShade", seed=4):
    """What lines the tub between the consoles and the rail of the canopy: panels, cables in their clamps, a lamp and handles."""
    dice = random.Random(seed)
    def on(d, t, s, gap=0.0):
        """A point of the wall on side s, from the rail (0) down to the console (1)."""
        y, top = skin.flat(d, sill)
        return at(d, s * (y * lerp(0.935, 0.895, t) - gap), lerp(top - 0.032, z + 0.006, t))
    for s in (1, -1):
        n = 24
        ds = [lerp(d0, d1, i / n) for i in range(n + 1)]
        rail = lambda d, a, b: at(d, s * (skin.flat(d, sill)[0] - a), skin.flat(d, sill)[1] + b)
        k.crisp(k.recalc(g.loft("Canopy rail", [[rail(d, 0.004, 0.004), rail(d, 0.040, 0.004), rail(d, 0.046, -0.004), rail(d, 0.046, -0.030), rail(d, 0.030, -0.036), rail(d, 0.004, -0.036)] for d in ds], paint)), 40)
        g.line("Canopy seal", [rail(d, 0.012, 0.008) for d in ds], 0.0055 * at.s, "CabRubber", 8)
        for i in range(round((d1 - d0) / 0.075)):
            d = d0 + 0.03 + 0.075 * i
            c, q = rail(d, 0.0465, -0.017), rail(d, 0.0490, -0.017)
            g.tube("Rail screw", c, q, 0.0034 * at.s, "CabWorn", n=8)
            if i % 3 == 1:
                g.box("Canopy latch", rail(d + 0.03, 0.030, 0.011), (0.042 * at.s, 0.013 * at.s, 0.014 * at.s), "CabWorn", 0.003 * at.s)
        for t, r, tint in ((0.28, 0.0068, "CabRubber"), (0.41, 0.0050, "CabHose"), (0.50, 0.0042, "CabRubber")):
            run = [lerp(d0 + 0.02, d1 - 0.02, i / 16) for i in range(17)]
            g.line("Wall cable", [on(d, t + 0.035 * sin(3.1 * i / 4 + t * 9), s, 0.010) for i, d in enumerate(run)], r * at.s, tint, 8)
        for i in range(6):
            d = lerp(d0 + 0.08, d1 - 0.08, i / 5)
            a, b = on(d, 0.20, s, 0.019), on(d, 0.58, s, 0.019)
            g.line("Cable clamp", [a, a.lerp(b, 0.5), b], 0.0036 * at.s, "CabWorn", 6)
        x = d0 + 0.05
        while x < d1 - 0.12:  # boxes and covers below the cables
            long = dice.uniform(0.10, 0.17)
            p, q = on(x, 0.72, s, 0.009), on(x + long, 0.72, s, 0.009)
            g.box("Wall cover", p.lerp(q, 0.5), (long * 0.92 * at.s, 0.020 * at.s, 0.055 * at.s), dice.choice((paint, "CabFace", "CabTrim")), 0.003 * at.s)
            for e in (0.10, 0.90):
                c = p.lerp(q, e)
                g.tube("Cover screw", c - Vector((0, s * 0.0100 * at.s, 0)), c - Vector((0, s * 0.0118 * at.s, 0)), 0.0032 * at.s, "CabWorn", n=8)
            x += long
    d = lerp(d0, d1, 0.42)
    p = on(d, 0.10, -1, 0.030)  # the lamp on its coiled lead, on the right
    g.tube("Utility lamp", p + Vector((0.018, 0, 0)) * at.s, p - Vector((0.030, 0, -0.008)) * at.s, 0.0125 * at.s, "CabBlack", 0.0105 * at.s, 16)
    g.tube("Lamp lens", p - Vector((0.030, 0, -0.008)) * at.s, p - Vector((0.033, 0, -0.009)) * at.s, 0.0092 * at.s, "CabRed", n=16)
    coil = [p + (Vector((0.020 + 0.0011 * i, 0, -0.0016 * i)) + Vector((0, cos(i * 0.9), sin(i * 0.9))) * 0.0055) * at.s for i in range(64)]
    g.line("Coiled lead", coil, 0.0015 * at.s, "CabRubber", 5)
    p = on(lerp(d0, d1, 0.30), 0.02, 1, 0.032)  # the canopy's emergency handle, on the left
    for i in range(7):
        g.tube("Jettison handle", p - Vector((0.012 * i, 0, 0.004)) * at.s, p - Vector((0.012 * (i + 1), 0, 0.004)) * at.s, 0.0066 * at.s, "CabYellow" if i % 2 == 0 else "CabRubber", n=12)


def bow(g, at, skin, sill, high, foot, power, paint):
    """The frame between windscreen and canopy as the pilot sees it: as deep as it is wide, with its screws and seals, two handles, three
    mirrors and the spare compass."""
    line = lambda t: lerp(high, foot, (abs(t) / sill) ** power)
    ts = [lerp(-sill, sill, i / 48) for i in range(49)]
    s = at.s
    ring = lambda t: [skin.point(line(t) + a, t, -b * s) for a, b in ((-0.040, 0.012), (0.040, 0.012), (0.034, 0.050), (0.026, 0.056), (-0.026, 0.056), (-0.034, 0.050))]
    k.crisp(k.recalc(g.loft("Bow frame", [ring(t) for t in ts], paint)), 30)
    for a in (-0.044, 0.044):
        g.line("Bow seal", [skin.point(line(t) + a, t, -0.018 * s) for t in ts], 0.0060 * s, "CabRubber", 8)
    for i in range(23):
        t = lerp(-sill * 0.94, sill * 0.94, i / 22)
        g.tube("Bow screw", skin.point(line(t), t, -0.0555 * s), skin.point(line(t), t, -0.0578 * s), 0.0042 * s, "CabWorn", n=10)
    for side in (1, -1):
        ends = [sill * side * q for q in (0.56, 0.60, 0.74, 0.78)]
        g.line("Bow handle", k.curve([skin.point(line(t) + 0.004, t, -b * s) for t, b in zip(ends, (0.055, 0.100, 0.100, 0.055))], 6), 0.0075 * s, "CabBlack", 10)
    inner = lambda t, b: skin.point(line(t) + 0.012, t, -b * s)
    for t in (-0.40 * sill, 0, 0.40 * sill):
        with Face(g, at, at.back(inner(t, 0.088)), inner(t - 0.05, 0.088) - inner(t + 0.05, 0.088), (-1, 0, -0.16)) as p:
            p.box(0, 0, 0.140, 0.052, -0.014, 0.0, "CabBlack", 0.005)
            p.box(0, 0, 0.128, 0.041, 0.0, 0.0008, "CabMirror")
            p.rod(0, 0.018, -0.020, -0.006, 0.008, "CabWorn")
    p, q = inner(-0.20 * sill, 0.050), inner(-0.20 * sill, 0.105)
    g.tube("Compass arm", p, q, 0.005 * s, "CabWorn", n=8)
    g.ball("Standby compass", q, (0.024 * s, 0.024 * s, 0.022 * s), "CabBlack", 20, 12)
    g.ball("Compass bowl", q - Vector((0.008 * s, 0, 0)), (0.0195 * s, 0.019 * s, 0.016 * s), "CabLens", 18, 10)


def seat(g, at, d, z, lean, middle=True):
    first = len(g.parts)
    f.seat(g, at, d, z, lean, pilot=False)
    if not middle:
        return
    for obj in [obj for obj in g.parts[first:] if obj.name.startswith("Ejection")]:  # the handles at its sides
        g.parts.remove(obj)
        bpy.data.objects.remove(obj, do_unlink=True)
    with k.placed(g, at.local(d - 0.355, 0, z + 0.055)):  # the loop between the knees that fires it
        loop = k.curve([(0, 0.030, -0.035), (-0.004, 0.036, 0.020), (-0.008, 0, 0.055), (-0.004, -0.036, 0.020), (0, -0.030, -0.035)], 6)
        for i, (p, q) in enumerate(zip(loop, loop[1:])):
            g.tube("Ejection loop", p, Vector(q) + (Vector(q) - Vector(p)) * 0.1, 0.0074, "CabYellow" if i // 2 % 2 == 0 else "CabRubber", n=12)


def gear_handle(face, u, v, hook=False):
    face.box(u, v, 0.050, 0.100, 0, 0.005, "CabFace", 0.002)
    face.box(u, v + 0.008, 0.008, 0.060, 0.004, 0.0062, "CabRubber")
    face.g.tube("Gear lever", (u, v + 0.022, 0.004), (u, v + 0.030, 0.050), 0.0042, "CabWorn", n=10)
    if hook:
        face.g.box("Hook handle", (u, v + 0.031, 0.056), (0.030, 0.020, 0.012), "CabTrim", 0.003)
    else:
        face.g.tube("Gear wheel", (u - 0.009, v + 0.031, 0.057), (u + 0.009, v + 0.031, 0.057), 0.0185, "CabIvory", n=24)
        face.g.tube("Gear lamp", (u - 0.0095, v + 0.031, 0.057), (u + 0.0095, v + 0.031, 0.057), 0.0110, "CabRed", n=18)
    face.ink("HOOK" if hook else "LDG GEAR", u, v + 0.044, 0.0046, w=0.0054, room=0.044)
    face.ink("UP", u - 0.016, v + 0.028, 0.0036, w=0.0054)
    face.ink("DN", u - 0.016, v - 0.016, 0.0036, w=0.0054)


def lights(face, u, v, words, paint="CabAmber", wide=0.022, high=0.0115, cols=1):
    for i, word in enumerate(words):
        face.key(u + (i % cols - (cols - 1) / 2) * (wide + 0.003), v - (i // cols) * (high + 0.003), wide, high, word, "CabBlack", paint, lift=0.004)


# What lies on the consoles: title, length along the console in metres, and rows of controls.
VIPER_LEFT = [
    ("FLT CONTROL", 0.105, ["s:DIGITAL s:ALT_FLAPS s:LE_FLAPS", "b:BIT s:SERVO g:MANUAL_TF"]), ("", 0.30, None),
    ("MANUAL TRIM", 0.085, ["k:ROLL_TRIM k:PITCH_TRIM k:YAW_TRIM"]), ("EXT LIGHTING", 0.095, ["k:ANTI-COLL s:FLASH s:WING/TAIL", "k:FORM s:FUSELAGE k:AERIAL_RFL"]),
    ("FUEL", 0.080, ["g:MASTER s:TANK_INERT k:ENG_FEED y:AIR_REFUEL"]), ("AUDIO 1", 0.090, ["k:COMM_1 k:COMM_2 k:SECURE_VOICE", "k:MSL k:TF k:THREAT"]), ("ENG & JET START", 0.080, ["y:AB_RESET g:ENG_CONT s:JFS"]), ("ELEC", 0.070, ["s:MAIN_PWR l:FLCS_PMG l:MAIN_GEN"]),
]
VIPER_RIGHT = [
    ("SNSR PWR", 0.080, ["s:LEFT_HDPT s:RIGHT_HDPT s:FCR s:RDR_ALT"]), ("", 0.175, None), ("HUD", 0.095, ["s:SCALES s:FPM s:DED_DATA s:DEPR_RET", "s:VELOCITY s:RADAR s:BRT s:TEST"]),
    ("INTERIOR LIGHTING", 0.095, ["k:PRIMARY k:DATA_ENTRY k:FLOOD", "k:CONSOLES k:INST_PNL s:MAL_IND"]), ("AIR COND", 0.080, ["k:TEMP k:AIR_SOURCE"]), ("AVIONICS POWER", 0.095, ["s:MMC s:ST_STA s:MFD s:UFC", "s:MAP s:GPS s:DL k:INS"]),
    ("OXYGEN REGULATOR", 0.110, ["g:EMER s:100% s:SUPPLY", "k:FLOW l:PRESSURE"]), ("ANTI ICE", 0.060, ["s:ENGINE k:ANT_SEL"]),
]
LIGHTNING_LEFT = [
    ("THERMAL", 0.075, ["s:IPP g:ENG_BLEED k:TEMP"]), ("", 0.30, None), ("ENGINE", 0.080, ["g:ENG_CONT s:START s:ANTI_ICE"]), ("ELECTRICAL", 0.085, ["s:BATT s:GEN_1 s:GEN_2 g:EMER_PWR"]),
    ("EXT LIGHTS", 0.085, ["s:MASTER k:FORM k:POSN s:AR"]), ("SEAT", 0.060, ["s:HEIGHT k:FLOOD"]),
]
LIGHTNING_RIGHT = [
    ("", 0.055, ["b:ICAWS b:MASTER b:VOICE"]), ("", 0.200, None), ("LIGHTING", 0.085, ["k:PCD k:HMD k:CONSOLE k:FLOOD"]), ("OBOGS", 0.090, ["s:SUPPLY y:BACKUP k:FLOW"]), ("COMM", 0.085, ["k:COM_A k:COM_B k:INTER s:GUARD"]), ("ZEROIZE", 0.060, ["g:ZEROIZE b:TEST"]),
]
EAGLE_LEFT = [
    ("SENSOR CONTROL", 0.095, ["k:RADAR_PWR k:RANGE s:SPL_MODE", "k:AZ_SCAN k:EL_SCAN s:FRAME"]), ("", 0.30, None), ("CAS", 0.085, ["s:YAW s:ROLL s:PITCH b:BIT"]), ("FUEL", 0.085, ["s:WING s:CTR s:CFT y:DUMP"]),
    ("EXT LTS", 0.095, ["k:FORMATION k:POSITION s:ANTI-COLL", "s:LDG s:TAXI k:VERT_TAIL"]), ("MISC", 0.075, ["s:ANTI-SKID s:INLET_RAMP g:V_MAX"]), ("SEAT ADJ", 0.060, ["s:SEAT b:G_SUIT"]),
]
EAGLE_RIGHT = [
    ("OXYGEN", 0.105, ["g:EMERGENCY s:100%_OXY s:SUPPLY", "l:FLOW k:PRESS"]), ("ENGINE CONTROL", 0.090, ["s:L_GEN s:R_GEN g:L_MASTER g:R_MASTER"]), ("ECS", 0.090, ["k:TEMP k:AIR_SOURCE s:ANTI_FOG"]), ("INS", 0.085, ["k:MODE k:NAV_UPDT s:STORE"]),
    ("INTERIOR LTS", 0.100, ["k:FLT_INST k:ENG_INST k:CONSOLE", "k:STBY k:STORM b:LT_TEST"]), ("TEWS", 0.085, ["s:RWR s:ICS s:EWWS k:MODE"]), ("CMD", 0.080, ["s:MODE k:FLARE g:JETTISON"]), ("COMPASS", 0.070, ["k:LATITUDE k:SYNC"]),
]
HORNET_LEFT = [
    ("FCS", 0.080, ["b:RESET k:RUD_TRIM b:T/O_TRIM"]), ("", 0.30, None), ("APU", 0.070, ["s:APU k:ENG_CRANK"]), ("FUEL", 0.085, ["s:PROBE s:EXT_TANKS y:DUMP"]), ("EXT LT", 0.085, ["k:POSITION k:FORMATION s:STROBE"]),
    ("VOL", 0.090, ["k:VOX k:ICS k:RWR", "k:WPN k:MIDS k:TCN"]), ("OBOGS", 0.075, ["s:OBOGS k:OXY_FLOW"]), ("GEN TIE", 0.060, ["y:GEN_TIE k:GND_PWR"]),
]
HORNET_RIGHT = [
    ("ELEC", 0.095, ["s:L_GEN s:BATT s:R_GEN", "l:BATT_SW l:GEN_TIE"]), ("ECS", 0.105, ["k:CABIN_TEMP k:SUIT_TEMP", "s:BLEED_AIR k:MODE y:RAM_AIR"]), ("DEFOG", 0.065, ["k:DEFOG s:WINDSHIELD"]), ("INTR LT", 0.100, ["k:CONSOLES k:INST_PNL k:FLOOD", "k:CHART k:WARN/CAUT s:MODE"]),
    ("SNSR", 0.090, ["k:FLIR s:LTD/R k:RADAR k:INS"]), ("KY-58", 0.090, ["k:MODE k:FILL k:VOLUME g:ZEROIZE"]), ("FOLD", 0.060, ["k:WING_FOLD s:HOOK_BYP"]),
]


def viper(g, at, skin, sill):
    """F-16C Block 50: two colour displays beside a pedestal of round instruments, the keypad under the head-up display, and the stick on the right."""
    d, z = 3.52, 0.825
    f.tub(g, skin, sill, 2.60, 6.08, [(2.60, 0.66), (3.05, 0.60), (3.22, 0.05), (4.75, 0.05), (4.95, 0.78), (6.08, 0.98)], "CabGrey")
    hood(g, at, [(d + 0.030, 0.325, z + 0.022, z - 0.026), (d - 0.10, 0.322, z + 0.034, z - 0.040), (d - 0.34, 0.285, z + 0.006, z - 0.085), (d - 0.62, 0.21, z - 0.060, z - 0.150), (d - 0.80, 0.11, z - 0.120, z - 0.190)])
    with Face(g, at, (d, 0, z), out=(-cos(0.16), 0, sin(0.16))) as p:
        p.plate([(-0.335, -0.010), (0.335, -0.010), (0.345, -0.18), (0.325, -0.345), (0.13, -0.36), (0.13, -0.44), (-0.13, -0.44), (-0.13, -0.36), (-0.325, -0.345), (-0.345, -0.18)], -0.012, 0.0, "CabGrey", 0.014)
        for s, name in ((-1, "radar"), (1, "map")):
            p.screen(name, s * 0.1985, -0.243, 0.104, 0.104, 5, 0.0270)
        p.gauge("rwr", -0.245, -0.098, 0.038)
        for i, word in enumerate(("HANDOFF", "MODE", "SYS TEST", "T", "UNKNOWN", "TGT SEP")):
            p.key(-0.178 + 0.022 * (i % 2), -0.074 - 0.018 * (i // 2), 0.0185, 0.0145, word, "CabBlack", "CabGreen")
        p.slot("ded", 0.187, -0.082, 0.108, 0.044)
        p.ink("DATA ENTRY DISPLAY", 0.187, -0.117, 0.0042)
        for i, name in enumerate(("oil", "noz", "rpm", "ftit")):
            p.gauge(name, 0.3045, -0.075 - 0.054 * i, 0.0215)
        lights(p, -0.315, -0.060, ("TF|FAIL", "LE|FLAPS", "A/R|DISC", "MASTER|CAUTION"), wide=0.021, high=0.016)
    with Face(g, at, (d + 0.030, 0, z), out=(-cos(0.16), 0, sin(0.16))) as p:  # the pedestal stands out of it
        p.plate([(-0.104, -0.082), (0.104, -0.082), (0.104, -0.455), (-0.104, -0.455)], -0.045, 0.0, "CabGrey", 0.010)
        p.gauge("asi", -0.058, -0.128, 0.0345, True)
        p.gauge("alt", 0.058, -0.128, 0.0345, True)
        p.slot("aoa", -0.078, -0.216, 0.020, 0.064)
        p.gauge("adi", 0, -0.216, 0.0430)
        p.slot("vvi", 0.078, -0.216, 0.020, 0.064)
        p.gauge("hsi", 0, -0.318, 0.0480, True)
        for s, title, word in ((-1, "INSTR MODE", "TCN"), (1, "FUEL QTY SEL", "NORM")):
            p.knob(s * 0.080, -0.300, 0.0095, 0.4 * s)
            p.ink(title, s * 0.078, -0.278, 0.0036, room=0.036)
            p.ink(word, s * 0.080, -0.321, 0.0036)
        p.controls("RUDDER PEDAL ADJ", 0, -0.412, 0.19, 0.058, ["k:PEDAL s:BRT b:TEST"])
    with Face(g, at, (d + 0.048, 0, z + 0.012), out=(-cos(0.30), 0, sin(0.30))) as p:  # the keypad below the head-up display
        p.box(0, -0.042, 0.158, 0.086, -0.10, 0.0, "CabBlack", 0.006)
        p.keypad([("COM 1", "COM 2", "IFF", "LIST", "A-A", "A-G")], 0, -0.010, 0.0245, 0.021, 0.0115)
        p.keypad([("1|T-ILS", "2|ALOW", "3", "RCL"), ("4|STPT", "5|CRUS", "6|TIME", "ENTR"), ("7|MARK", "8|FIX", "9|A-CAL", "0|M-SEL")], -0.016, -0.030, 0.0225, 0.0195, 0.0140, 0.0178)
        for s, word in ((-1, "SYM"), (1, "BRT")):
            p.g.tube("Thumb wheel", (s * 0.0715 - 0.004, -0.045, 0.0), (s * 0.0715 + 0.004, -0.045, 0.0), 0.014, "CabTrim", n=22)
            p.ink(word, s * 0.0680, -0.069, 0.0040)
        p.key(0.0465, -0.039, 0.013, 0.022, "▲|▼".replace("▲", "+").replace("▼", "-"))
        p.key(0.0465, -0.066, 0.013, 0.011, "SEQ")
    head_up(g, at, d + 0.02, z, 0.205, 0.178, 0.55, 0.10, 0.018)
    console(g, at, 1, 3.50, 4.72, 0.53, 0.235, 0.395, VIPER_LEFT, "CabGrey")
    console(g, at, -1, 3.50, 4.72, 0.53, 0.235, 0.395, VIPER_RIGHT, "CabGrey")
    throttle(g, at, 3.755, 0.315, 0.535, False)
    with k.placed(g, at.local(3.70, -0.315, 0.535)):  # the stick stands on a block of its own, with a rest for the arm behind it
        g.box("Stick block", (0.0, 0, 0.022), (0.150, 0.130, 0.045), "CabGrey", 0.010)
        g.box("Arm rest", (-0.34, 0, 0.100), (0.26, 0.085, 0.030), "CabRubber", 0.012)
        g.tube("Rest post", (-0.34, 0, 0.0), (-0.34, 0, 0.09), 0.012, "CabWorn", n=12)
    stick(g, at, 3.70, -0.315, 0.578, 0.045, True)
    for s in (1, -1):  # the small panels between the displays and the consoles
        with Face(g, at, (3.545, s * 0.338, 0.575), (s * 0.20, -1, 0), (-1, -s * 0.24, 0.42)) as p:
            if s > 0:
                p.box(0, 0.006, 0.135, 0.128, -0.02, 0, "CabGrey", 0.004)
                gear_handle(p, 0.036, 0.005)
                lights(p, -0.028, 0.050, ("NOSE", "LEFT", "RIGHT"), "CabGreen", 0.024)
                p.key(-0.028, -0.010, 0.026, 0.026, "EMER|STORES|JETT", "CabYellow", "CabRubber")
                p.toggle(-0.040, -0.043)
                p.toggle(-0.014, -0.043, -1)
                p.ink("HOOK", -0.040, -0.027, 0.0036)
                p.ink("ANTI-SKID", -0.014, -0.027, 0.0036, room=0.024)
            else:
                p.box(0, 0.006, 0.135, 0.128, -0.02, 0, "CabGrey", 0.004)
                p.slot("caution", -0.012, 0.022, 0.098, 0.070)
                p.gauge("hydraulic", -0.036, -0.040, 0.0165)
                p.gauge("fuel", 0.004, -0.040, 0.0165)
                p.gauge("clock", 0.044, -0.040, 0.0165)
    walls(g, at, skin, sill, 3.02, 4.85, 0.53, "CabGrey", 5)
    pedals(g, at, 3.30, 0.06)
    seat(g, at, 4.18, 0.20, 0.50)
    return (4.280, 0.985), [((2.62, 5.00), 0.47, (0.02, 0.700)), ((2.80, 3.90), 0.335, (0.60, 1.100)), ((3.80, 4.95), 0.36, (0.60, 1.30))]


def lightning(g, at, skin, sill):
    """F-35A: one touch screen across the whole panel, hardly a switch, no head-up display (the helmet shows it), and the stick on the right."""
    d, z = 2.60, 0.845
    f.tub(g, skin, sill, 1.90, 4.62, [(1.90, 0.52), (2.28, 0.47), (2.40, 0.00), (3.75, 0.00), (3.95, 0.62), (4.62, 1.00)], "CabShade")
    hood(g, at, [(d + 0.045, 0.345, z + 0.026, z - 0.026), (d - 0.08, 0.352, z + 0.038, z - 0.040), (d - 0.26, 0.315, z + 0.004, z - 0.085), (d - 0.44, 0.235, z - 0.055, z - 0.130), (d - 0.60, 0.110, z - 0.125, z - 0.190)], "CabCover")
    with Face(g, at, (d, 0, z), out=(-cos(0.20), 0, sin(0.20))) as p:
        p.plate([(-0.345, -0.010), (0.345, -0.010), (0.365, -0.20), (0.350, -0.335), (0.12, -0.345), (0.10, -0.50), (-0.10, -0.50), (-0.12, -0.345), (-0.350, -0.335), (-0.365, -0.20)], -0.014, 0.0, "CabShade", 0.016)
        p.screen("panorama", 0, -0.158, 0.508, 0.203, 0, 0.021, 0.018, False, 0)
        for s in (1, -1):
            for i in range(4):
                p.key(s * 0.267, -0.095 - 0.042 * i, 0.011, 0.020, w=0.018, lift=0.0030)
        p.slot("standby", 0, -0.342, 0.086, 0.086, 0.014)
        for i, word in enumerate(("BRT", "STD", "MENU", "CAGE")):
            p.key(-0.033 + 0.022 * i, -0.405, 0.017, 0.011, word)
        for s, rows in ((-1, ["g:EMER_JETT s:PARK_BRK s:HOOK"]), (1, ["b:MASTER_ARM s:LIGHTS g:FIRE"])):
            p.controls("", s * 0.205, -0.302, 0.145, 0.052, rows)
        p.controls("", 0, -0.460, 0.150, 0.050, ["s:BRAKE b:IBIT k:PEDALS"])
        lights(p, -0.030, -0.030, ("MASTER|CAUTION", "MASTER|WARNING"), wide=0.050, high=0.013, cols=2)
    with Face(g, at, (d + 0.01, 0.338, 0.535), (0.20, -1, 0), (-1, -0.24, 0.42)) as p:
        p.box(0, 0.0, 0.130, 0.130, -0.02, 0, "CabShade", 0.004)
        gear_handle(p, 0.028, 0.0)
        lights(p, -0.036, 0.046, ("NOSE", "LEFT", "RIGHT"), "CabGreen", 0.030)
        p.key(-0.036, -0.024, 0.030, 0.026, "EMER|GEAR", "CabYellow", "CabRubber")
    with Face(g, at, (d + 0.01, -0.338, 0.535), (-0.20, -1, 0), (-1, 0.24, 0.42)) as p:
        p.box(0, 0.0, 0.130, 0.130, -0.02, 0, "CabShade", 0.004)
        p.controls("LANDING / TAXI", 0, 0.032, 0.118, 0.056, ["s:LT s:NVG k:BRT"])
        p.controls("PRESS", 0, -0.030, 0.118, 0.056, ["y:DUMP s:RAM_AIR b:TEST"])
    with k.placed(g, at.local(d - 0.05, 0, z + 0.038)):  # the unit that lines up the helmet with the jet
        g.box("Boresight unit", (0.02, 0, 0.012), (0.11, 0.070, 0.034), "CabBlack", 0.008)
        g.tube("Boresight lens", (-0.034, 0, 0.016), (-0.040, 0, 0.016), 0.0135, "CabLens", n=20)
        g.torus("Boresight ring", (-0.037, 0, 0.016), (1, 0, 0), 0.0140, 0.0022, "CabWorn", 24, 6)
    console(g, at, 1, 2.68, 3.72, 0.42, 0.235, 0.435, LIGHTNING_LEFT)
    console(g, at, -1, 2.68, 3.72, 0.42, 0.235, 0.435, LIGHTNING_RIGHT)
    throttle(g, at, 2.895, 0.330, 0.425, False, 0.115, 0.092)
    with k.placed(g, at.local(2.835, -0.330, 0.425)):
        g.box("Stick block", (0.0, 0, 0.022), (0.160, 0.140, 0.045), "CabFace", 0.012)
        g.box("Arm rest", (-0.34, 0, 0.100), (0.27, 0.090, 0.030), "CabRubber", 0.012)
        g.tube("Rest post", (-0.34, 0, 0.0), (-0.34, 0, 0.09), 0.012, "CabWorn", n=12)
    stick(g, at, 2.835, -0.330, 0.468, 0.045, True)
    walls(g, at, skin, sill, 2.14, 3.95, 0.42, "CabShade", 9)
    pedals(g, at, 2.44, 0.01)
    seat(g, at, 3.32, 0.27, 0.36)
    return (3.337, 1.075), [((1.95, 3.98), 0.52, (-0.04, 0.600)), ((2.00, 2.76), 0.39, (0.50, 0.900)), ((3.04, 3.98), 0.40, (0.50, 1.20))]


def eagle(g, at, skin, sill, kind):
    """F-15: a wall of round instruments (C), three displays below a keypad (E), or one touch screen across the panel (EX). The stick is in the middle."""
    d, z = 4.34, 1.065
    two = kind != "c"
    grey = "CabGrey"
    f.tub(g, skin, sill, 3.36, 7.66, [(3.36, 0.86), (3.70, 0.74), (3.98, 0.16), (6.95 if two else 5.60, 0.16), (7.05 if two else 5.72, 0.88 if two else 0.80), (7.68, 1.24 if two else 1.16)], grey)
    hood(g, at, [(d + 0.035, 0.365, z + 0.020, z - 0.018), (d - 0.10, 0.362, z + 0.030, z - 0.040), (d - 0.36, 0.315, z + 0.000, z - 0.095), (d - 0.62, 0.225, z - 0.055, z - 0.150), (d - 0.80, 0.12, z - 0.110, z - 0.190)])
    with Face(g, at, (d, 0, z), out=(-cos(0.15), 0, sin(0.15))) as p:
        p.plate([(-0.375, -0.010), (0.375, -0.010), (0.385, -0.24), (0.365, -0.42), (0.16, -0.44), (0.15, -0.53), (-0.15, -0.53), (-0.16, -0.44), (-0.365, -0.42), (-0.385, -0.24)], -0.014, 0.0, grey, 0.016)
        if kind == "c":
            p.screen("radar", -0.255, -0.110, 0.100, 0.100, 5, 0.024, side=0)
            p.screen("stores", -0.255, -0.292, 0.104, 0.104, 5, 0.026)
            p.gauge("rwr", 0.262, -0.082, 0.040)
            p.gauge("adi", 0, -0.190, 0.052)
            p.gauge("hsi", 0, -0.310, 0.053, True)
            p.gauge("asi", -0.125, -0.178, 0.042)
            p.gauge("alt", 0.125, -0.178, 0.042, True)
            p.gauge("aoadial", -0.125, -0.280, 0.033)
            p.gauge("vvidial", 0.125, -0.280, 0.033)
            p.gauge("gmeter", -0.125, -0.362, 0.026)
            p.gauge("clock", 0.125, -0.362, 0.026)
            for j, (name, word) in enumerate((("rpm", "RPM"), ("ftit", "TEMP"), ("flow", "FUEL FLOW"), ("noz", "NOZ POS"), ("oil", "OIL"))):
                for i in (1, 2):
                    p.gauge(f"{name}{i}", 0.198 + 0.0615 * i - 0.002, -0.160 - 0.0585 * j, 0.0245)
                p.ink(word, 0.2885, -0.1305 - 0.0585 * j, 0.0034)
            p.gauge("fuel", 0.198, -0.390, 0.030)
            p.slot("caution", 0, -0.405, 0.150, 0.046)
            p.controls("", 0, -0.480, 0.24, 0.060, ["k:HSI_MODE k:COURSE k:HEADING s:PITCH_RATIO"])
        elif kind == "e":
            p.screen("radar", -0.243, -0.148, 0.150, 0.150, 5, 0.027)
            p.screen("stores", 0.243, -0.148, 0.150, 0.150, 5, 0.027)
            p.screen("map", 0, -0.262, 0.124, 0.124, 5, 0.025)
            p.slot("engines", -0.262, -0.312, 0.112, 0.088)
            p.ink("ENGINE MONITOR", -0.262, -0.373, 0.0044)
            p.gauge("fuel", 0.302, -0.305, 0.032)
            p.slot("caution", 0.196, -0.300, 0.100, 0.066)
            for i, name in enumerate(("asi", "adi", "alt")):
                p.gauge(name, -0.080 + 0.080 * i, -0.388, 0.0345, i == 2)
            p.gauge("vvidial", 0.160, -0.390, 0.026)
            p.gauge("clock", -0.160, -0.390, 0.026)
            p.controls("", 0, -0.482, 0.24, 0.054, ["k:HYD g:EMER_BRK k:PEDALS b:TEST"])
        else:
            p.screen("panorama", 0, -0.178, 0.483, 0.254, 0, 0.023, 0.018, False, 0)
            for s in (1, -1):
                for i in range(5):
                    p.key(s * 0.255, -0.088 - 0.045 * i, 0.011, 0.020, w=0.018, lift=0.0030)
            p.slot("standby", 0, -0.385, 0.090, 0.090, 0.014)
            p.controls("", -0.205, -0.368, 0.190, 0.064, ["g:EMER_JETT s:MASTER_ARM s:DISPLAY"])
            p.controls("", 0.205, -0.368, 0.190, 0.064, ["b:CAUTION k:STANDBY s:NVG"])
            p.controls("", 0, -0.490, 0.24, 0.052, ["k:HYD g:EMER_BRK k:PEDALS b:TEST"])
        side = 0.332 if kind != "c" else 0.340
        lights(p, -side, -0.030, ("MASTER|CAUTION",), wide=0.036, high=0.015)
        lights(p, side, -0.030, ("FIRE|L   R",), "CabRed", wide=0.036, high=0.015)
    with Face(g, at, (d + 0.050, 0, z + 0.016), out=(-cos(0.24), 0, sin(0.24))) as p:  # the keypad below the head-up display
        if kind == "e":
            p.box(0, -0.070, 0.185, 0.136, -0.12, 0.0, "CabBlack", 0.006)
            p.slot("upfront", 0, -0.036, 0.120, 0.050, 0.004)
            for s in (1, -1):
                for i in range(5):
                    p.key(s * 0.0790, -0.014 - 0.0115 * i, 0.013, 0.0085)
            p.keypad([("1|A1", "2|N", "3|B3", "GREC|CM"), ("4|W", "5|M", "6|E", "MARK"), ("7", "8|S", "9|C", "I/P"), ("SHF", "0", "CLR", "DATA")], 0, -0.076, 0.0270, 0.0235, 0.0125, 0.0162)
            for s in (1, -1):
                p.knob(s * 0.0760, -0.100, 0.0085, s, 0)
        elif kind == "ex":
            p.box(0, -0.018, 0.185, 0.032, -0.12, 0.0, "CabBlack", 0.005)
            p.keypad([("A/P", "HDG", "ALT", "NAV", "A/A", "A/G", "INST")], 0, -0.018, 0.0250, 0.0215, 0.0125)
        else:
            p.box(0, -0.052, 0.210, 0.098, -0.12, 0.0, "CabBlack", 0.006)
            p.slot("upfront", 0, -0.026, 0.170, 0.026, 0.004)
            for i, word in enumerate(("UHF 1", "VOL", "MODE", "UHF 2", "VOL")):
                p.knob(-0.080 + 0.040 * i, -0.074, 0.0088, -1.0 + 0.6 * i)
                p.ink(word, -0.080 + 0.040 * i, -0.0935, 0.0040)
    head_up(g, at, d + 0.02, z, 0.190 if kind == "c" else 0.235, 0.195 if kind != "ex" else 0.180, 0.50, 0.105, 0.022, kind != "ex", kind == "c")
    left = EAGLE_LEFT if kind != "ex" else [("ENGINE START", 0.095, ["s:JFS s:L_START s:R_START", "g:L_MASTER g:R_MASTER"]), *EAGLE_LEFT[1:]]
    right = EAGLE_RIGHT if kind != "ex" else [EAGLE_RIGHT[0], *EAGLE_RIGHT[1:3], ("EPAWSS", 0.085, ["s:RWR s:ECM s:CMD k:MODE"]), *EAGLE_RIGHT[4:]]
    console(g, at, 1, 4.42, 5.52, 0.70, 0.255, 0.425, left, grey)
    console(g, at, -1, 4.42, 5.52, 0.70, 0.255, 0.425, right, grey)
    throttle(g, at, 4.665, 0.340, 0.705, True)
    stick(g, at, 4.66, 0, 0.33, 0.30)
    for s in (1, -1):
        with Face(g, at, (d + 0.02, s * 0.345, 0.765), (s * 0.20, -1, 0), (-1, -s * 0.20, 0.50)) as p:
            p.box(0, 0.0, 0.130, 0.115, -0.02, 0, grey, 0.004)
            if s > 0:
                gear_handle(p, 0.030, -0.002)
                lights(p, -0.034, 0.042, ("NOSE", "LEFT", "RIGHT"), "CabGreen", 0.026)
                p.key(-0.034, -0.022, 0.030, 0.026, "EMER|JETT", "CabYellow", "CabRubber")
            else:
                p.gauge("hydraulic", -0.034, 0.028, 0.0215)
                p.gauge("cabin", 0.028, 0.028, 0.0215)
                p.controls("", 0, -0.030, 0.120, 0.048, ["y:HOOK k:BRT s:TEST"])
    walls(g, at, skin, sill, 3.86, 5.66, 0.70, grey, 12)
    bow(g, at, skin, sill, 4.44, 4.50, 2, "CabShade")
    pedals(g, at, 4.14, 0.17)
    seat(g, at, 5.16, 0.46, 0.24, False)
    return (5.090, 1.235), [((3.40, 5.78), 0.50, (0.13, 0.945)), ((3.55, 4.62), 0.385, (0.80, 1.310)), ((4.72, 5.74), 0.385, (0.80, 1.66))]


def hornet(g, at, skin, sill, rhino):
    """F/A-18C and E: a display on either side, the up-front controls between them and the map display below, with the stick before it."""
    d, z = 4.27, 1.085
    grey = "CabGrey"
    f.tub(g, skin, sill, 3.31, 6.72, [(3.31, 0.95), (3.75, 0.86), (3.92, 0.25), (5.30, 0.25), (5.50, 0.93), (6.72, 1.33)], grey)
    hood(g, at, [(d + 0.032, 0.318, z + 0.020, z - 0.018), (d - 0.10, 0.318, z + 0.030, z - 0.040), (d - 0.34, 0.280, z + 0.000, z - 0.085), (d - 0.58, 0.205, z - 0.055, z - 0.130), (d - 0.76, 0.11, z - 0.100, z - 0.160)])
    with Face(g, at, (d, 0, z), out=(-cos(0.15), 0, sin(0.15))) as p:
        p.plate([(-0.330, -0.010), (0.330, -0.010), (0.340, -0.22), (0.322, -0.372), (0.13, -0.39), (0.125, -0.50), (-0.125, -0.50), (-0.13, -0.39), (-0.322, -0.372), (-0.340, -0.22)], -0.014, 0.0, grey, 0.016)
        for s, name in ((-1, "stores"), (1, "radar")):
            p.screen(name, s * 0.2085, -0.136, 0.127, 0.127, 5, 0.0275)
            p.knob(s * 0.2085, -0.136 - 0.0955, 0.0065, 0.5 * s, 5)
        p.slot("engines" if rhino else "ifei", -0.212, -0.294, 0.116, 0.084 if rhino else 0.066)
        for i, word in enumerate(("MODE", "QTY", "UP", "DN", "ZONE", "ET")):
            p.key(-0.290 + 0.0295 * i, -0.355, 0.0135, 0.0095, word)
        for name, u, v, r in (("adi", 0.168, -0.282, 0.0330), ("asi", 0.242, -0.262, 0.0260), ("alt", 0.242, -0.326, 0.0260), ("rwr", 0.300, -0.294, 0.0240), ("vvidial", 0.172, -0.352, 0.0240)):
            p.gauge(name, u, v, r)
        lights(p, -0.309, -0.030, ("FIRE|L",), "CabRed", 0.030, 0.0150)
        lights(p, 0.309, -0.030, ("FIRE|R",), "CabRed", 0.030, 0.0150)
        lights(p, -0.262, -0.030, ("MASTER|CAUTION",), wide=0.046, high=0.0150)
        lights(p, 0.262, -0.030, ("APU|FIRE",), "CabRed", 0.030, 0.0150)
    with Face(g, at, (d + 0.026, 0, z), out=(-cos(0.15), 0, sin(0.15))) as p:
        p.plate([(-0.118, -0.165), (0.118, -0.165), (0.118, -0.395), (-0.118, -0.395)], -0.040, 0.0, grey, 0.010)
        p.screen("map", 0, -0.280, *((0.158, 0.158, 5, 0.025) if rhino else (0.128, 0.128, 5, 0.028)))
    with Face(g, at, (d + 0.056, 0, z + 0.014), out=(-cos(0.22), 0, sin(0.22))) as p:
        p.box(0, -0.074, 0.188, 0.142, -0.13, 0.0, "CabBlack", 0.006)
        if rhino:
            p.slot("upfront", 0, -0.062, 0.136, 0.104, 0.005)
            for s in (1, -1):
                for i, word in enumerate(("BRT", "VOL", "EMCON") if s > 0 else ("BRT", "VOL", "CONT")):
                    p.knob(s * 0.0830, -0.026 - 0.036 * i, 0.0070, 0.6 * i - 0.5, 0)
                    p.ink(word, s * 0.0830, -0.0410 - 0.036 * i, 0.0032)
            p.keypad([("TCN", "ILS", "D/L", "BCN", "ON/OFF")], 0, -0.131, 0.0270, 0.0225, 0.0110)
        else:
            p.slot("upfront", 0.0, -0.042, 0.158, 0.070, 0.004)
            p.keypad([("1", "2|N", "3"), ("4|W", "5", "6|E"), ("7", "8|S", "9"), ("CLR", "0", "ENT")], -0.022, -0.090, 0.0215, 0.0190, 0.0110, 0.0140)
            p.keypad([("A/P", "IFF"), ("TCN", "ILS"), ("D/L", "BCN"), ("ON", "OFF")], 0.050, -0.090, 0.0225, 0.0195, 0.0110, 0.0140)
            p.knob(-0.078, -0.096, 0.0078, 0.3, 0)
            p.knob(-0.078, -0.126, 0.0078, -0.6, 0)
    head_up(g, at, d + 0.02, z, 0.185, 0.185, 0.48, 0.110, 0.020, True, not rhino)
    console(g, at, 1, 4.36, 5.46, 0.755, 0.235, 0.385, HORNET_LEFT, grey)
    console(g, at, -1, 4.36, 5.46, 0.755, 0.235, 0.385, HORNET_RIGHT, grey)
    throttle(g, at, 4.595, 0.310, 0.760, True)
    stick(g, at, 4.58, 0, 0.41, 0.29)
    for s in (1, -1):
        with Face(g, at, (d + 0.02, s * 0.318, 0.795), (s * 0.20, -1, 0), (-1, -s * 0.20, 0.50)) as p:
            p.box(0, 0.0, 0.120, 0.110, -0.02, 0, grey, 0.004)
            if s > 0:
                gear_handle(p, 0.030, -0.002)
                lights(p, -0.030, 0.040, ("NOSE", "LEFT", "RIGHT", "FLAPS"), "CabGreen", 0.026)
                p.key(-0.030, -0.034, 0.026, 0.020, "EMERG|JETT", "CabYellow", "CabRubber")
            else:
                gear_handle(p, -0.032, -0.002, True)
                p.slot("caution", 0.028, 0.018, 0.050, 0.056)
                p.gauge("hydraulic", 0.016, -0.036, 0.0140)
                p.gauge("cabin", 0.046, -0.036, 0.0140)
    walls(g, at, skin, sill, 3.80, 5.55, 0.755, grey, 21)
    bow(g, at, skin, sill, 4.46, 4.62, 1.6, "CabShade")
    pedals(g, at, 4.08, 0.26)
    seat(g, at, 5.02, 0.44, 0.34)
    return (5.010, 1.245), [((3.36, 5.58), 0.47, (0.22, 1.000)), ((3.55, 4.42), 0.335, (0.90, 1.345)), ((4.74, 5.58), 0.36, (0.90, 1.66))]


def inside(module, name, fit):
    """A cockpit built into the jet `name` of a module. The jet itself is only built for its shape, and left out."""
    def made(g):
        kept = module.cockpit
        def sit(g, at, skin, *_):
            for obj in g.parts:
                bpy.data.objects.remove(obj, do_unlink=True)
            g.parts.clear()
            (d, z), holes = fit(g, at, skin, module.SILL)
            eye = at(d, 0, z)
            print("SEAT", name, [round(v, 4) for v in (eye.x, eye.z)], [[round(v, 4) for p in (at(b, -y, lo), at(a, y, hi)) for v in (p.x, p.z, p.y)] for (a, b), y, (lo, hi) in holes])
            raise Seated
        module.cockpit = sit
        try:
            module.EXHIBITS[name][1](g)
        except Seated:
            pass
        finally:
            module.cockpit = kept
        panes = [obj for obj in g.parts if obj.name.startswith("Screen_")]
        g.parts[:] = [obj for obj in g.parts if obj not in panes]
        f.release(g)
        g.parts += panes
    return made


class Seated(Exception):
    """Ends the building of a jet once its cockpit is done."""


EXHIBITS = {
    "f16-cockpit": ("F-16C-Cockpit", inside(fine_f16, "f16", viper)),
    "f35-cockpit": ("F-35A-Cockpit", inside(fine_f35, "f35", lightning)),
    **{f"f15{kind}-cockpit": (f"F-15{kind.upper()}-Cockpit", inside(fine_f15, "f15" + kind, lambda *a, kind=kind: eagle(*a, kind))) for kind in ("c", "e", "ex")},
    "fa18c-cockpit": ("FA-18C-Cockpit", inside(fine_hornets, "fa18c", lambda *a: hornet(*a, False))),
    "fa18e-cockpit": ("FA-18E-Cockpit", inside(fine_hornets, "fa18e", lambda *a: hornet(*a, True))),
}
