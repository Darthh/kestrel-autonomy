"""Blender background script for the three Coast Guard vessels in V-BAT Sim.

Metres, +X forward, +Y port. Z=0 is the design waterline. See design/Stone.md
for the photos and measured vs estimated dimensions. Run with blender -b -P tools/build_cutters.py.
"""

import sys
from math import ceil, cos, pi, sin, sqrt, tau
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import itertools

from aircraft_models import contact_shadows, reset

OUT = ROOT / "dashboard/live/assets/patrol"
OUT.mkdir(parents=True, exist_ok=True)
SIDES = (-1, 1)
PAINT = {
    "Ice": "e5e9e7",
    "Shadow": "afbabe",
    "Alloy": "88969d",
    "Steel": "596773",
    "Deck": "434e59",
    "Grip": "353e48",
    "Rubber": "202732",
    "Ink": "111824",
    "Glass": "183548",
    "Glint": "315260",
    "Black": "262c33",
    "Stack": "2a2524",
    "Primer": "792f2b",
    "Stripe": "e33b21",
    "Blue": "125498",
    "Collar": "ff5223",
    "Gold": "d8a458",
    "Brass": "ad7947",
    "Signal": "ffba31",
    "Rescue": "ec4115",
    "Chalk": "eeeee0",
    "Flood": "ffdaa0",
    "Green": "4af8ac",
    "Red": "ff2817",
    "Skin": "a87357",
    "Suit": "203147",
    "Vest": "f75521",
    "Jet": "3e4242",
}
HEAT = {
    "Flood": 2.66,
    "Green": 2.48,
    "Red": 2.48,
    "Glass": 0.35,
    "Glint": 0.36,
    "Stack": 0.97,
    "Jet": 0.78,
    "Skin": 0.92,
    "Vest": 0.72,
    "Suit": 0.69,
    "Deck": 0.40,
}
batches = {}


def group(name):
    global section
    section = name


def mesh(m, points, faces, smooth=False):
    verts, polys = batches.setdefault((section, m, smooth), ([], []))
    start = len(verts)
    verts.extend(points)
    polys.extend(tuple(start + i for i in f) for f in faces)


def face(m, *pts):
    mesh(m, pts, [range(len(pts))])


def loft(m, rows, smooth=False, caps=True):
    n = len(rows[0])
    polys = [
        (i + j, i + (j + 1) % n, i + (j + 1) % n + n, i + j + n) for i in range(0, n * (len(rows) - 1), n) for j in range(n)
    ]
    mesh(m, [v for row in rows for v in row], polys, smooth)
    if caps:
        face(m, *reversed(rows[0]))
        face(m, *rows[-1])


def box(m, x, y, z, l, w, h, cut=0, inset=0, shift=0):
    def row(a, b, c, d):
        if not c:
            return [(x + d + u, y + v, z + t) for u, v in ((-a, -b), (a, -b), (a, b), (-a, b))]
        c = min(c, a * 0.9, b * 0.9)
        return [
            (x + d + u, y + v, z + t)
            for u, v in (
                (-a + c, -b),
                (a - c, -b),
                (a, -b + c),
                (a, b - c),
                (a - c, b),
                (-a + c, b),
                (-a, b - c),
                (-a, -b + c),
            )
        ]

    t = -h / 2
    bottom = row(l / 2, w / 2, cut, 0)
    t = h / 2
    loft(m, [bottom, row(l / 2 - inset, w / 2 - inset, cut, shift)])


def rod(m, a, b, r, end=None, n=8):
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    u = d.orthogonal().normalized()
    v = d.cross(u)
    rim = [u * cos(i * tau / n) + v * sin(i * tau / n) for i in range(n)]
    loft(m, [[p + k * radius for k in rim] for p, radius in ((a, r), (b, r if end is None else end))], True)


def post(m, x, y, z, h, r, end=None, n=12):
    rod(m, (x, y, z), (x, y, z + h), r, end, n)


def line(m, pts, r, n=5):
    for a, b in itertools.pairwise(pts):
        rod(m, a, b, r, n=n)


def ball(m, x, y, z, w, h, n=14):
    loft(
        m,
        [
            [(x + w * cos(a) * cos(i * tau / n), y + w * cos(a) * sin(i * tau / n), z + h * sin(a)) for i in range(n)]
            for a in [(j / 8 - 0.5) * 3.12 for j in range(9)]
        ],
        True,
    )


def rail(path, height=1, m="Shadow", spacing=1.7):
    for a, b in itertools.pairwise(path):
        d = Vector(b) - Vector(a)
        count = ceil(d.length / spacing)
        for i in range(count):
            post(m, *(Vector(a) + d * i / count), height, 0.029, n=5)
    post(m, *path[-1], height, 0.029, n=5)
    for k in (0.34, 0.67, 1):
        line(m, [(x, y, z + k * height) for x, y, z in path], 0.022 if k == 1 else 0.012)


def label(m, text, width, height, surface):
    """Tessellate real glyph outlines onto the plating, including the bow flare."""
    curve = bpy.data.curves.new("Stencil", "FONT")
    curve.body = text
    curve.offset = 0.012
    curve.resolution_u = 4
    obj = bpy.data.objects.new("Mark", curve)
    bpy.context.collection.objects.link(obj)
    geo = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    xs, ys, _ = zip(*(v.co[:] for v in geo.vertices))

    def point(x, y):
        return surface(
            width * ((x - min(xs)) / (max(xs) - min(xs)) - 0.5), height * ((y - min(ys)) / (max(ys) - min(ys)) - 0.5)
        )

    mesh(m, [point(x, y) for x, y in zip(xs, ys)], [p.vertices[:] for p in geo.polygons])
    bpy.data.meshes.remove(geo)
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.curves.remove(curve)


def stripe(m, a, b, width, z=7.419):
    x, y = a
    u, v = b
    k = width / 2 / sqrt((x - u) ** 2 + (y - v) ** 2)
    dx, dy = (y - v) * k, (u - x) * k
    face(m, (x - dx, y - dy, z), (u - dx, v - dy, z), (u + dx, v + dy, z), (x + dx, y + dy, z))


def ring(m, x, y, z, radius, width, n=48):
    def p(i, r):
        return (x + r * cos(i * tau / n), y + r * sin(i * tau / n), z)

    for i in range(n):
        face(m, p(i, radius - width), p(i, radius), p(i + 1, radius), p(i + 1, radius - width))


def hull():
    group("01 • Flared hull and boot top")

    # Longitudinal stations above the waterline. The aft 12 metres open onto the boat well.
    def skin(x, s, v, lift=0):
        bow = max(0, (x - 14) / 49.7)
        stern = max(0, (-x - 24) / 39.7)
        half = (8.23 - 0.96 * stern**2) * (max(0, 1 - bow**2.35)) ** 0.91
        return (
            x - 7.7 * bow**4 * (1 - v),
            s * (half * (1 - (0.048 + 0.23 * bow**2) * (1 - v)) + lift),
            v * (7.4 + 2.65 * bow**2),
        )

    xs = [-63.7 + i * 1.5 for i in range(9)] + [-51.7 + 115.4 * i / 100 for i in range(1, 101)]
    for s in SIDES:

        def section_at(x, s=s):
            a, b, _ = skin(x, s, 0)
            return [(a, b * 0.18, -5.7), (a, b * 0.69, -4.3), (a, b * 0.94, -2.1), (a, b, -0.35)] + [
                skin(x, s, v) for v in (0, 0.065, 0.11, 0.5, 1)
            ]

        for a, b in itertools.pairwise(xs):
            A, B = section_at(a), section_at(b)
            for i, m in enumerate(("Primer", "Primer", "Primer", "Black", "Black", "Shadow", "Ice", "Ice")):
                face(m, *[A[i], A[i + 1], B[i + 1], B[i]][::s])
            if a < -51.71:
                face("Deck", A[-1], B[-1], (b, s * 5.35, 7.4), (a, s * 5.35, 7.4))
            else:
                face("Grip" if a < -22 else "Deck", A[-1], B[-1], (b, 0, B[-1][2]), (a, 0, A[-1][2]))
        for x, inner in ((-63.7, 5.35), (-51.7, 0)):
            row = section_at(x)
            for i, (p, q) in enumerate(itertools.pairwise(row)):
                edge = 0 if i < 3 else inner * s
                face("Primer" if i < 3 else "Ice" if inner else "Rubber", p, q, (x, edge, q[2]), (x, edge, p[2]))
        box("Shadow", -57.7, 5.35 * s, 3.58, 12, 0.12, 7.62)
        box("Ice", -57.7, 6.31 * s, 7.45, 11.98, 1.89, 0.12)
        rail([(-63.6, 5.45 * s, 7.5), (-63.6, 7.18 * s, 7.5), (-52, 7.48 * s, 7.5)])
        # Curved bulwark, freeing ports, mooring gear and jackstaff.
        path = [skin(x, s, 1) for x in xs if x > 28]
        line("Ice", path, 0.085)
        for p, q in itertools.pairwise(path):
            face("Ice", p, q, (q[0], q[1], q[2] + 0.72), (p[0], p[1], p[2] + 0.72))
            rod("Shadow", p, (p[0] - 0.08, p[1] - 0.18 * s, p[2] + 0.76), 0.055, n=5)
        line("Ice", [(x, y, z + 0.74) for x, y, z in path], 0.075)
        for x in (34, 38, 44, 49, 53, 56):
            a, b, z = skin(x, s, 1)
            box("Steel", a, b * 0.77, z + 0.1, 1.25, 0.63, 0.2, 0.08)
            for k in (-0.34, 0.34):
                post("Brass", a + k, b * 0.77, z + 0.17, 0.44, 0.16)
                post("Gold", a + k, b * 0.77, z + 0.6, 0.08, 0.22)
        group("02 • Service markings")
        for start, end, m in ((29.9, 31.35, "Blue"), (32.4, 41.4, "Stripe")):
            for i in range(12):
                for j in range(6):

                    def at(u, v, s=s, start=start, end=end):
                        h = 0.065 + 0.934 * u / 12
                        return skin(start + (end - start) * v / 6 + 5 * h, s, h, 0.026)

                    face(m, at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1))
        label("Ink", "U.S. COAST GUARD", 29, 1.88, lambda u, v, s=s: skin(9.7 - s * u, s, 0.652 + v / 7.4, 0.048))
        label("Ink", "758", 5.5, 1.72, lambda u, v, s=s: skin(53 - s * u, s, 0.67 + v / 9.1, 0.065))
        label("Ink", "758", 3.5, 1.15, lambda u, v, s=s: skin(-61 - s * u, s, 0.79 + v / 7.4, 0.038))

        # Small shield and crossed anchors on the racing stripe.
        def seal(u, v, s=s):
            return skin(40 + u, s, 0.64 + v / 8.1, 0.095)

        for k in SIDES:
            rod("Chalk", seal(-k * 1.17, -0.83), seal(k * 1.17, 0.82), 0.08)
        for r, m in ((1.02, "Chalk"), (0.88, "Blue"), (0.72, "Chalk")):
            face(
                m,
                *[
                    (x, y + s * (1 - r) * 0.12, z)
                    for x, y, z in [seal(r * cos(i * pi / 16), r * sin(i * pi / 16)) for i in range(32)]
                ],
            )
        for j in range(-3, 4):
            face(
                "Stripe" if j % 2 else "Ice",
                *[
                    (x, y + s * 0.06, z)
                    for x, y, z in [
                        seal(u * 0.135, v)
                        for u, v in (
                            (j - 0.5, 0.18),
                            (j + 0.5, 0.18),
                            (j + 0.5, -0.5 + abs(j) * 0.08),
                            (j - 0.5, -0.5 + abs(j) * 0.08),
                        )
                    ]
                ],
            )
        for x in (-48, -38, -31, -19, -11, 0, 18, 25):
            a, b, z = skin(x, s, 0.82, 0.02)
            rod("Ink", (a, b, z), (a, b + s * 0.04, z), 0.145, n=12)
        group("01 • Flared hull and boot top")
        # Recessed hawse pipe, flukes, pilot boarding marks and hull strakes.
        a, b, z = skin(51.35, s, 0.414, 0.045)
        for k, m, r in ((0.13, "Shadow", 0.76), (0.22, "Steel", 0.58), (0.26, "Ink", 0.36)):
            rod(m, (a, b, z), (a, b + k * s, z), r, n=20)
        for j in SIDES:
            line(
                "Alloy",
                [(a, b + 0.34 * s, z), (a - 0.46, b + 0.27 * s, z - 0.63), (a - 0.46 + j * 0.68, b + 0.29 * s, z - 0.32)],
                0.11,
            )
        for x in (-49, 19, 45):
            for j in range(6):
                u, v, h = skin(x, s, 0.126 + 0.033 * j, 0.055)
                box("Ink", u, v, h, 0.38 if j % 2 else 0.2, 0.054, 0.045)
        for h in (0.115, 0.93):
            line("Shadow", [skin(x, s, h, 0.012) for x in xs[8:82]], 0.022)
        for x in (-45, -37, -29, -22, -18, -9, 2, 11, 24):
            u, v, h = skin(x, s, 0.954, 0.073)
            box("Shadow", u, v, h, 0.53, 0.18, 0.36, 0.052)
            box("Steel", u, v + s * 0.103, h, 0.39, 0.035, 0.17)
    post("Gold", 62.6, 0, 9.86, 2.4, 0.057)
    box("Rubber", -57.7, 0, -0.46, 12, 11, 0.25)
    box("Steel", -57.68, 0, 1.1, 12, 0.26, 3.2)
    for s in SIDES:
        for y in (1.6, 3.8):
            box("Rubber", -57.6, s * y, 1.05, 11.95, 0.25, 0.32)
        box("Steel", -57.65, 2.74 * s, 0.59, 11.97, 4.87, 0.79, 0.12)
        for j in range(12):
            box("Alloy", -63.39 + 0.96 * j, 2.74 * s, 1.014, 0.16, 4.37, 0.1)
        for j in range(3):
            box("Shadow", -63.72, 6.24 * s, 2.8 + j * 1.4, 0.09, 1.64, 0.13)
        label("Ink", "ST" if s > 0 else "ONE", 1.48, 0.56, lambda u, v, s=s: (-63.73, 6.25 * s - u, 4.52 + v))


def flight_deck():
    group("03 • Flight deck and tie-downs")
    # Landing datum agrees with Patrol::deck(). The second circle is the haul-down grid.
    stripe("Chalk", (-51, 0), (-22, 0), 0.30)
    ring("Chalk", -40, 0, 7.422, 3.71, 0.31, 96)
    post("Chalk", -40, 0, 7.41, 0.016, 0.61, n=32)
    post("Ink", -41.82, 0, 7.404, 0.025, 0.88, n=48)
    ring("Shadow", -41.82, 0, 7.436, 0.96, 0.09)
    for i in range(-11, 12):
        y = i * 0.074
        dx = sqrt(0.88**2 - y * y)
        stripe("Alloy", (-41.82 - dx, y), (-41.82 + dx, y), 0.035, 7.44)
        stripe("Steel", (-41.82 + y, -dx), (-41.82 + y, dx), 0.032, 7.438)
    for s in SIDES:
        y = s * 6.02
        outline = [(-32.65, 0), (-32.65, y), (-49.6, y), (-51, 4.6 * s), (-51, 0)]
        for p, q in itertools.pairwise(outline):
            stripe("Chalk", p, q, 0.28)
        for x in (-40, -45.55):
            for j in range(7):
                a = 0.49 + j * 1.01
                stripe("Chalk", (x, a * s), (x, s * (a + 0.66)), 0.26)
                stripe("Chalk", (x - 0.36, a * s), (x + 0.36, a * s), 0.13)
        for i in range(15):
            x = -50 + i * 1.76
            for j in range(4):
                b = s * (0.94 + 1.72 * j)
                if abs(x + 40) < 0.55 or abs(x + 45.55) < 0.45 or abs(x + 32.65) < 0.35:
                    continue
                post("Ink", x, b, 7.402, 0.009, 0.104, n=8)
                ring("Alloy", x, b, 7.413, 0.114, 0.026, 10)
                stripe("Alloy", (x - 0.081, b), (x + 0.081, b), 0.023, 7.415)
        for k in (-0.22, 0.22):
            stripe("Chalk", (-49 + k, 4.14 * s), (-49 + k, 4.79 * s), 0.11)
        stripe("Chalk", (-49.22, 4.46 * s), (-48.78, 4.46 * s), 0.11)
        for i in range(13):
            x = -50.5 + 2.23 * i
            b = s * (7.48 + 0.018 * (x + 50.5))
            box("Steel", x, b, 7.445, 0.43, 0.29, 0.09, 0.04)
            box("Green", x, b, 7.507, 0.22, 0.145, 0.045, 0.025)
            # Outboard mesh safety nets, hinged to the deck.
            if i == 12:
                break

            def net(a, k, x=x, b=b, s=s):
                return (x + 2.23 * a, b + s * (0.21 + 0.04 * a + 0.96 * k), 7.36 + 0.24 * k)

            for a in (0, 1):
                rod("Shadow", net(a, 0), net(a, 1), 0.041)
            for k in range(6):
                rod("Shadow" if k == 5 else "Steel", net(0, k / 5), net(1, k / 5), 0.027 if k == 5 else 0.012, n=4)
            for a in range(1, 10):
                rod("Alloy", net(a / 10, 0), net(a / 10, 1), 0.011, n=4)
    group("04 • Stern recovery gantry")
    for x in (-62.4, -52.65):
        box("Ice", x, 0, 8.19, 0.38, 11.96, 0.58)
        box("Steel", x, 0, 7.89, 0.41, 11.95, 0.08)
        for s in SIDES:
            box("Ice", x, 5.75 * s, 7.76, 0.44, 0.36, 1.38)
            rod("Shadow", (x, 5.75 * s, 7.38), (x, 4.6 * s, 8.14), 0.084)
    for s in SIDES:
        y = s * 2.7
        for j in SIDES:
            b = y + j * 1.78
            box("Gold", -57.5, b, 7.61, 10.5, 0.19, 0.35)
            box("Brass", -57.5, b, 7.82, 10.6, 0.27, 0.075)
            box("Steel", -57.5, b, 7.39, 10.6, 0.28, 0.07)
        for x in (-60.1, -54.8):
            box("Gold", x, y, 7.65, 0.39, 3.78, 0.41)
            box("Brass", x, y, 7.94, 0.52, 1.18, 0.27, 0.06)
            rod("Steel", (x, y - 0.46, 7.42), (x, y + 0.46, 7.42), 0.23)
            for j in SIDES:
                rod("Black", (x, y + 0.28 * j, 7.44), (x, y + j * 0.71, 3.36), 0.022)
                rod("Gold", (x, y + j * 1.6, 7.54), (x + 0.82, y + j * 1.6, 6.89), 0.055)
        for x in (-61, -56, -54):
            post("Brass", x, 6.33 * s, 7.5, 0.36, 0.17)
            post("Gold", x, 6.33 * s, 7.84, 0.07, 0.24)
    box("Flood", -63.69, 0, 2.53, 0.12, 0.22, 0.12)


def hangars():
    group("05 • Hangars and flight control")
    box("Ice", -15.15, 0, 10.68, 15.65, 15.96, 6.56, 0.3, 0.79, 0.47)
    box("Deck", -14.76, 0, 13.99, 14.35, 14.34, 0.14, 0.24)
    for s in SIDES:
        y = s * 3.74

        # Door recess and corrugated roller shutter. Aft face rakes toward the roof.
        def panel(m, u0, u1, z0, z1, d, y=y):
            face(m, *[(-22.975 + 0.191 * (z - 7.4) - d, y + u, z) for u, z in ((u0, z0), (u1, z0), (u1, z1), (u0, z1))])

        panel("Ink", -2.97, 2.97, 7.42, 13.15, 0.055)
        panel("Shadow", -2.84, 2.84, 7.47, 12.98, 0.078)
        for j in range(28):
            z = 7.49 + j * 0.196
            panel("Alloy", -2.83, 2.83, z, z + 0.025, 0.092)
            panel("Ice", -2.83, 2.83, z + 0.026, z + 0.042, 0.094)
        panel("Signal", -2.83, 2.83, 7.46, 8.29, 0.119)
        for j in range(13):
            a = -2.82 + j * 0.419
            face(
                "Stripe",
                *[
                    (-23.11 + 0.191 * (z - 7.4), y + u, z)
                    for u, z in ((a, 7.46), (a + 0.21, 7.46), (a + 0.61, 8.29), (a + 0.4, 8.29))
                ],
            )
        for k in SIDES:
            rod("Ice", (-23.13, y + k * 2.96, 7.45), (-22.04, y + k * 2.96, 13.19), 0.116)
        for j in range(3):
            b = y + (j - 1) * 1.74
            box("Steel", -22.03, b, 13.48, 0.42, 0.76, 0.31, 0.06)
            box("Flood", -22.27, b, 13.47, 0.07, 0.55, 0.15)
        label("Ink", "HANGAR  " + str(1 if s > 0 else 2), 2.32, 0.226, lambda u, v, y=y: (-22.15, y - u, 13.21 + v))
        for i in range(6):
            x = -20.9 + 2.3 * i
            box("Alloy", x, 6.56 * s, 14.32, 1.99, 0.88, 0.56, 0.15)
            rod("Ice", (x - 0.86, 6.56 * s, 14.69), (x + 0.86, 6.56 * s, 14.69), 0.41, n=12)
            for dx in (-0.52, 0.52):
                rod("Steel", (x + dx, 6.56 * s, 14.69), (x + dx + 0.058, 6.56 * s, 14.69), 0.43, n=12)
        rail([(-21.57, 0.94 * s, 14.06), (-21.57, 7.05 * s, 14.06), (-8.15, 7.05 * s, 14.06)])
        # Fire stations and lifebuoys beside the hangar.
        box("Ice", -22.93, s * 7.16, 8.49, 0.61, 0.81, 2.16, 0.09)
        box("Stripe", -23.26, s * 7.16, 8.5, 0.12, 0.59, 0.88, 0.045)
        for z in (9.3, 9.52, 9.74):
            box("Steel", -23.21, s * 7.16, z, 0.13, 0.59, 0.073)
        rod("Alloy", (-23.46, s * 6.82, 7.42), (-23.46, s * 6.82, 9.12), 0.058)
        box("Chalk", -23.32, s * 7.16, 8.55, 0.02, 0.4, 0.23)
        label("Stripe", "FIRE", 0.32, 0.12, lambda u, v, s=s: (-23.34, s * 7.16 - u, 8.55 + v))
    box("Ice", -22.77, 0, 12.74, 1.87, 2.65, 2.09, 0.32)
    box("Glass", -22.92, 0, 13.02, 1.96, 2.69, 0.78, 0.35)
    box("Shadow", -22.93, 0, 13.53, 2.14, 2.91, 0.24, 0.31)
    for y in (-0.91, -0.32, 0.32, 0.91):
        box("Ice", -23.92, y, 13.02, 0.084, 0.066, 0.82)
    for y in (-0.24, 0.24):
        line("Ink", [(-23.22, y, 7.4), (-22.53, y, 11.37), (-23.61, y, 11.79)], 0.123)
        for i in range(6):
            box("Shadow", -23.29 + i * 0.121, y, 7.7 + i * 0.68, 0.31, 0.32, 0.061)
    label("Ink", "STONE", 1.76, 0.38, lambda u, v: (-23.73, -u, 12.26 + v))
    # Aft dome and mounting cradle.
    post("Steel", -18, 0, 14.03, 0.55, 1.38)
    box("Alloy", -18, 0, 15.22, 1.79, 1.64, 1.55, 0.16)
    post("Ice", -18, 0, 15.97, 1.53, 0.66, n=20)
    ball("Ice", -18, 0, 17.45, 0.66, 0.6)
    rod("Black", (-18, 0, 15.22), (-20.89, 0, 15.51), 0.145)
    for y in (-1.75, 1.75):
        box("Steel", -18, y, 14.59, 2.4, 1.03, 1.05, 0.09)
        for j in range(5):
            box("Alloy", -19.22, y, 14.27 + j * 0.14, 0.09, 0.86, 0.05)


def topsides():
    group("06 • Engineering and exhaust")
    box("Deck", 1, 0, 7.54, 17, 16.1, 0.29)
    box("Ice", -0.7, 0, 11.8, 15.4, 9.23, 8.65, 0.36, 0.8, -0.25)
    box("Ice", -4.65, 0, 16.21, 10.73, 7.84, 6.41, 0.32, 0.42, -0.94)
    box("Black", -5.62, 0, 19.64, 10.28, 7.24, 0.64, 0.23, 0.11)
    for s in SIDES:
        x, y = -5.47 + 2.72 * s, 1.58 * s
        post("Black", x, y, 19.91, 0.53, 1.28, 1.08, 20)
        rod("Stack", (x, y, 20.16), (x - 0.52, y, 21.41), 0.82, 0.65, 18)
        rod("Ink", (x - 0.52, y, 21.41), (x - 0.53, y, 21.46), 0.55, 0.55, 18)
        for i in range(4):
            x = -8.28 + 2.07 * i
            for j in range(10):
                z = 17.22 + j * 0.136
                b = s * (3.72 - 0.066 * (z - 16))
                box("Rubber", x, b, z, 1.48, 0.12, 0.136)
                box("Alloy", x, b + 0.078 * s, z, 1.47, 0.094, 0.046)
        for i in range(3):
            x = -5.76 + 3.22 * i
            box("Steel", x, 4.51 * s, 12.25, 2.18, 0.21, 2.25)
            for j in range(12):
                box("Shadow", x, 4.65 * s, 11.27 + j * 0.17, 2.12, 0.18, 0.055)
        rail([(-7.28, s * 7.89, 7.68), (4.89, s * 7.89, 7.68)])
        for x in (-6.44, -5.3, -4.16, 1.64, 2.76):
            post("Ice", x, s * 5.83, 7.68, 1.85, 0.36)
            post("Rescue", x, s * 5.83, 9.04, 0.23, 0.37)
        for z in (8.1, 8.4, 8.7):
            rod("Steel", (-7.28, s * 4.91, z), (4.89, s * 4.91, z), 0.09)
        for j in range(23):
            rod("Shadow", (-6.91, s * 5.26, 7.89 + j * 0.28), (-6.91, s * 5.95, 7.89 + j * 0.28), 0.036)
        for b in (5.26, 5.95):
            post("Ice", -6.91, s * b, 7.68, 7.19, 0.057)
        box("Ice", 4.93, s * 6.1, 11, 1.5, 3.5, 6.89, 0.16, 0.43, -0.46)
        box("Shadow", 4.21, s * 5.83, 9.01, 0.23, 0.91, 2.11, 0.07)
        box("Ice", 4.05, s * 5.83, 9.01, 0.15, 0.77, 1.96, 0.07)
    group("07 • Pilothouse and bridge wings")
    box("Ice", 15.79, 0, 11.54, 22.88, 16.34, 8.28, 1.23, 1.16, -0.76)
    box("Shadow", 18, 0, 15.82, 13.26, 16.41, 0.39, 1.25)
    box("Ice", 18, 0, 16.25, 13.21, 16.37, 0.62, 1.3, 0.12)

    # Reverse-raked windows with separate corner panes, mullions and wipers.
    def corners(z):
        d = (z - 16.46) * 0.27
        return [
            (12 - d, -5.5 - d, z),
            (21.9, -5.5 - d, z),
            (23.68 + d, -3.87, z),
            (23.68 + d, 3.87, z),
            (21.9, 5.5 + d, z),
            (12 - d, 5.5 + d, z),
        ]

    loft("Glass", [corners(16.46), corners(18.21)])
    for i, count in enumerate((7, 2, 7, 2, 7, 8)):

        def pane(t, z, i=i, count=count):
            pts = corners(z)
            return Vector(pts[i]).lerp(Vector(pts[(i + 1) % 6]), t / count)

        for j in range(count):
            rod("Ice", pane(j, 16.46), pane(j, 18.21), 0.075)
            if i in (1, 2, 3):
                rod(
                    "Black", pane(j + 0.12, 18.2) + Vector((0.06, 0, 0)), pane(j + 0.55, 16.8) + Vector((0.06, 0, 0)), 0.026
                )
    box("Ice", 17.94, 0, 18.35, 13.28, 12.49, 0.35, 1.63)
    box("Deck", 17.94, 0, 18.55, 13.15, 12.37, 0.065, 1.63)
    for s in SIDES:
        rail([(11.72, 6.92 * s, 16.51), (12.91, 8.03 * s, 16.51), (23.19, 8.03 * s, 16.51), (24.4, 6.91 * s, 16.51)], 0.92)
        rail([(11.79, 4.36 * s, 18.56), (13.12, 5.94 * s, 18.56), (22.64, 5.94 * s, 18.56), (24.32, 4.21 * s, 18.56)], 0.78)
        for x in (13.7, 16.4, 19.1, 21.8):
            rod("Shadow", (x, 7.11 * s, 13.59), (x, 8.06 * s, 15.76), 0.087)
            box("Ice", x, 7.35 * s, 16.85, 0.76, 0.71, 0.78, 0.09)
            post("Steel", x, 7.35 * s, 17.24, 0.15, 0.22)
        post("Green" if s < 0 else "Red", 19.1, 7.84 * s, 17.33, 0.28, 0.132)
        post("Shadow", 16.9, 4.62 * s, 18.54, 0.96, 0.36)
        ball("Ice", 16.9, 4.62 * s, 19.68, 0.46, 0.51)
        for x in (13, 22):
            post("Ice", x, 4.42 * s, 18.55, 1.37, 0.11)
            post("Black", x, 4.42 * s, 19.86, 5.5, 0.042, 0.014)
        for x in (7, 10, 22, 24):
            box("Shadow", x, 7.62 * s, 11.24, 0.73, 0.71, 1.16, 0.09)
    rail([(24.32, -4.21, 18.56), (24.32, 4.21, 18.56)], 0.78)
    box("Ice", 18.6, 0, 19.29, 2.43, 3.56, 1.41, 0.25, 0.12)
    post("Shadow", 18.6, 0, 19.95, 0.62, 0.66)
    ball("Ice", 18.6, 0, 20.88, 0.64, 0.59)
    for i in range(5):
        post("Black", 15, i * 0.61 - 1.22, 18.55, 2.3 + i * 0.19, 0.04)
    group("08 • Integrated mast, radar and yards")
    box("Ice", 8, 0, 17.96, 6.39, 7.35, 4.63, 0.6, 1.42, -0.52)
    box("Black", 6.17, 0, 26.47, 3.63, 4.51, 12.63, 0.35, 1.16, -2.64)
    for s in SIDES:
        rod("Black", (1.2, 2.9 * s, 16.03), (6.38, 1.1 * s, 28.96), 0.35, 0.18)
        post("Ice", 8.6, s * 5.63, 15.67, 1.41, 0.69)
        ball("Ice", 8.6, s * 5.63, 17.33, 1.13, 1.21, 22)
        box("Ice", 8.66, 5.26 * s, 15.64, 4.37, 4.21, 0.39, 0.34)
        line("Black", [(2, 2 * s, 19), (7, 6 * s, 24.17), (7, 1 * s, 23.88)], 0.046)
    for j, (x, z, w) in enumerate(((7.51, 20.34, 4.42), (6.83, 24.24, 7.23), (5.63, 27.96, 3.39), (4.91, 31.61, 2.38))):
        box("Black", x, 0, z, 3.56, w * 2, 0.28, 0.51)
        for s in SIDES:
            rail(
                [
                    (x - 1.43, 0.82 * s, z + 0.12),
                    (x - 1.43, (w - 0.3) * s, z + 0.12),
                    (x + 1.39, (w - 0.3) * s, z + 0.12),
                    (x + 1.39, 0.82 * s, z + 0.12),
                ],
                0.83,
                "Black",
                1.14,
            )
            rod("Black", (x, 0.64 * s, z - 2.14), (x, (w - 0.18) * s, z), 0.091)
            for k in range(3):
                post("Alloy", x + 0.71 * k - 0.72, (w - 0.35) * s, z + 0.11, 1.09 + k * 0.46, 0.046)
        post("Steel", x + 1.15, 0, z + 0.13, 0.69, 0.28)
        box("Shadow", x + 1.3, 0, z + 1.03, 0.52, 3.29 if j < 2 else 2.21, 0.33 if j < 2 else 0.96, 0.09)
    post("Black", 4.72, 0, 32.15, 6.12, 0.158, 0.058)
    for z in (33, 35.84, 37.62):
        post("Steel", 4.72, 0, z, 0.14, 0.39)
    post("Flood", 4.72, 0, 38.25, 0.21, 0.109)
    # Trussed radar yards, signal halyards and the after face of the stack.
    for s in SIDES:
        for i in range(7):
            y = (1.37 + i * 0.76) * s
            for d in SIDES:
                rod("Black", (6.78, y, 23.58 if d > 0 else 24.12), (6.78, y + 0.76 * s, 24.12 if d > 0 else 23.58), 0.039)
        rod("Black", (6.78, 1.16 * s, 23.58), (6.78, 6.69 * s, 23.58), 0.055)
        for k in range(3):
            rod("Steel", (6.78, (6.74 - k * 0.34) * s, 24.23), (8.56, (6.15 - k * 0.37) * s, 15.86), 0.018)
        for j in range(2):
            y = (1.36 + j * 0.84) * s
            box("Steel", -10.88, y, 18.18, 0.16, 0.77, 1.12)
            for i in range(7):
                box("Shadow", -10.98, y, 17.74 + 0.14 * i, 0.11, 0.736, 0.045)
        line("Alloy", [(-11, 2.99 * s, 14.02), (-11, 2.99 * s, 16.62), (-10.82, 2.99 * s, 16.89)], 0.087)
        for y in (1.26, 2.1, 3.01):
            post("Ice", 21.78, s * y, 18.56, 0.43, 0.15)
            rod("Shadow", (21.55, s * y, 19.08), (22.21, s * y, 19.08), 0.186)
            rod("Glass", (22.21, s * y, 19.08), (22.28, s * y, 19.08), 0.148)
        for x in (12.98, 19.38):
            for i in range(6):
                z = 12.31 + i * 0.129
                y = (8.17 - 0.14 * (z - 7.4)) * s
                box("Steel", x, y, z, 1.31, 0.13, 0.098)
                box("Shadow", x, y + s * 0.074, z + 0.051, 1.36, 0.061, 0.036)
        # Fire reels on the aft bulkhead and in the open waist.
        for x, y, z in ((-23.39, s * 7.16, 9.59), (-11.12, s * 2.14, 15.33), (27.95, s * 5.35, 9.71)):
            for j in range(20):

                def point(i, x=x, y=y, z=z):
                    return (x, y + 0.305 * cos(tau * i / 20), z + 0.305 * sin(tau * i / 20))

                rod("Ice" if j % 5 == 0 else "Rescue", point(j), point(j + 1), 0.076, n=6)
        # Angled breakwaters fair the deckhouse into the hull.
        for x, d in ((26, 1), (-22.71, -1)):
            u = x + d * 4.57
            face("Ice", (x, 8.04 * s, 7.42), (u, 7.99 * s, 7.42), (x + d * 1.64, 7.94 * s, 8.15), (x, 7.81 * s, 9.76))
            line("Shadow", [(u, 7.99 * s, 7.45), (x + d * 1.64, 7.94 * s, 8.18), (x, 7.81 * s, 9.76)], 0.057)

    # Ensign flown from the mast while underway.
    def flag(u, v):
        return (6.65 - 2.45 * u, 5.73 + u * 0.28 * sin(8 * u + 0.65 * v), 23.34 - 0.26 * u - 1.31 * v)

    for i in range(13):
        for j in range(20):
            m = "Blue" if j < 8 and i < 7 else "Chalk" if i % 2 else "Stripe"
            face(
                m,
                flag(j / 20, i / 13),
                flag((j + 1) / 20, i / 13),
                flag((j + 1) / 20, (i + 1) / 13),
                flag(j / 20, (i + 1) / 13),
            )
    for i in range(9):
        for j in range(6 - i % 2):
            a, b, c = flag(0.037 + 0.066 * j + 0.033 * (i % 2), 0.033 + 0.057 * i)
            rod("Chalk", (a, b - 0.019, c), (a, b + 0.019, c), 0.019, n=5)
    group("09 • Foredeck, windlass and turret")
    post("Steel", 37.65, 0, 7.81, 0.81, 2.35, n=28)
    post("Shadow", 37.65, 0, 8.57, 0.24, 2.24, n=28)
    box("Ice", 37.65, 0, 10.12, 4.94, 4.27, 2.79, 0.87, 0.66, -0.37)
    box("Steel", 39.72, 0, 10.18, 0.45, 0.61, 1.93, 0.12)
    rod("Alloy", (39.63, 0, 10.46), (44.34, 0, 11.21), 0.197, 0.103, 14)
    rod("Black", (44.17, 0, 11.18), (44.52, 0, 11.24), 0.14)
    for s in SIDES:
        box("Ice", 27.02, 4.18 * s, 8.86, 1.94, 3.51, 2.18, 0.3, 0.16)
        box("Rescue", 28.01, s * 4.21, 8.51, 0.19, 1.18, 0.45, 0.05)
        box("Steel", 46.96, 1.21 * s, 8.99, 2.15, 1.34, 0.72, 0.21)
        post("Black", 47.46, 1.21 * s, 9.24, 0.61, 0.51)
        post("Gold", 47.46, 1.21 * s, 9.68, 0.19, 0.59)
        for x in (34.4, 42.8):
            b = s * (4.65 if x < 40 else 3.41)
            box("Steel", x, b, 8.61, 0.93, 1.93, 1.1, 0.09)
            rod("Gold", (x, b - 0.8, 9.25), (x, b + 0.8, 9.25), 0.54, n=16)
            for dy in (-0.78, 0, 0.78):
                rod("Brass", (x, b + dy, 9.25), (x, b + dy + 0.06, 9.25), 0.61, n=14)
        for i in range(22):
            x = 48 + i * 0.31
            z = 7.54 + 2.65 * ((x - 14) / 49.7) ** 2
            rod("Black", (x, s * 1.28, z), (x + 0.29, s * 1.28, z + 0.028), 0.127 if i % 2 else 0.085, n=6)


def save(key, name, size):
    materials = {}
    for (category, m, smooth), (verts, polys) in batches.items():
        if m not in materials:
            mat = bpy.data.materials.new("Glow" + m if HEAT.get(m, 0) > 2 else m)
            rgb = [pow(int(PAINT[m][i : i + 2], 16) / 255, 2.2) for i in (0, 2, 4)]
            mat.diffuse_color = (*rgb, 1)
            mat.use_nodes = True
            shader = mat.node_tree.nodes.get("Principled BSDF")
            shader.inputs["Base Color"].default_value = (*rgb, 1)
            shader.inputs["Roughness"].default_value = 0.16 if m in ("Glass", "Glint") else 0.56
            shader.inputs["Metallic"].default_value = 0.53 if m in ("Steel", "Alloy", "Brass") else 0
            mat["patrolHeat"] = HEAT.get(m, 0.44)
            if mat["patrolHeat"] > 2:
                shader.inputs["Emission Color"].default_value = (*rgb, 1)
                shader.inputs["Emission Strength"].default_value = 1.4
            materials[m] = mat
        if category not in bpy.data.collections:
            bpy.context.scene.collection.children.link(bpy.data.collections.new(category))
        geo = bpy.data.meshes.new(category + " / " + m)
        geo.from_pydata(verts, [], polys)
        geo.validate()
        geo.update()
        if smooth:
            geo.shade_smooth()
        geo.materials.append(materials[m])
        obj = bpy.data.objects.new(geo.name, geo)
        bpy.data.collections[category].objects.link(obj)
        obj["flat"] = category.startswith("02") or m in ("Flood", "Green", "Red", "Chalk")
        obj["lit"] = obj["flat"] or category.startswith("03")
    batches.clear()
    bpy.context.view_layer.update()
    parts = list(bpy.context.scene.objects)
    contact_shadows(parts, parts, rays=14, reach=1.6 if key == "cutter" else 0.34)
    bpy.ops.export_scene.gltf(
        filepath=str(OUT.parent / "ships/nsc_758.glb" if key == "cutter" else OUT / (key + ".glb")),
        export_format="GLB",
        export_animations=False,
        export_extras=True,
        export_texcoords=False,
        export_vertex_color="ACTIVE",
    )
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.shading.color_type = "MATERIAL"
                view.shading.show_cavity = True
                view.overlay.show_overlays = False
                view.region_3d.view_rotation = Vector((-0.53, 0.89, -0.42)).to_track_quat("-Z", "Y")
                view.region_3d.view_location = (0, 0, size * 0.08)
                view.region_3d.view_distance = size * 1.05
                view.region_3d.view_perspective = "ORTHO"
    bpy.context.scene["About"] = name + " • Metres. Bow +X. Port +Y. Waterline Z=0."
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "design" / (name + ".blend")), compress=True)


reset()
hull()
flight_deck()
hangars()
topsides()
save("cutter", "USCGC Stone", 127.4)


def crew(x, y):
    group("Crew_Seated team")
    for s in SIDES:
        b = y + s * 0.114
        line("Suit", [(x, b, 1.14), (x + 0.39, b, 1.07), (x + 0.48, b, 0.74)], 0.099, 9)
        box("Rubber", x + 0.55, b, 0.697, 0.29, 0.16, 0.149, 0.051)
        line("Suit", [(x, y + s * 0.227, 1.57), (x + 0.09, y + s * 0.29, 1.29), (x + 0.36, b, 1.35)], 0.074, 8)
        ball("Rubber", x + 0.37, b, 1.35, 0.064, 0.071, 9)
    box("Suit", x, y, 1.39, 0.32, 0.47, 0.56, 0.089)
    box("Vest", x, y, 1.46, 0.37, 0.5, 0.41, 0.082)
    for z in (1.33, 1.49):
        box("Ink", x, y, z, 0.394, 0.51, 0.048, 0.085)
    ball("Skin", x + 0.036, y, 1.811, 0.126, 0.164)
    ball("Suit", x + 0.024, y, 1.91, 0.15, 0.106)
    for side in SIDES:
        box("Ink", x + 0.198, y + side * 0.138, 1.56, 0.061, 0.063, 0.206, 0.021)
        box("Shadow", x + 0.235, y + side * 0.138, 1.621, 0.021, 0.046, 0.062)
        ball("Black", x + 0.024, y + side * 0.132, 1.842, 0.046, 0.069, 8)
        rod("Rubber", (x + 0.024, y + side * 0.134, 1.83), (x + 0.169, y + side * 0.086, 1.757), 0.011)
    box("Suit", x + 0.148, y, 1.903, 0.165, 0.249, 0.036, 0.051)
    box("Ink", x - 0.188, y, 1.599, 0.021, 0.25, 0.082)
    box("Shadow", x - 0.201, y, 1.605, 0.014, 0.191, 0.04)
    box("Ink", x + 0.133, y, 1.835, 0.09, 0.244, 0.069, 0.04)
    group("04 • Seats and fittings")


def boat(long):
    reset()
    group("01 • Aluminium deep V")
    length, beam = (10.668, 3.2) if long else (7.925, 2.72)
    stern, bow = -length / 2, length / 2
    # Continuous D section with a proud black rubbing strake and a turned-up bow.
    stations = [stern + 0.06 + (length - 0.11) * i / 46 for i in range(47)]

    def hull_point(x):
        t = max(0, (x - bow * 0.15) / (bow * 0.85))
        return (beam / 2 - 0.29) * sqrt(max(0, 1 - t**2.8)), 0.88 + 0.39 * t**2, t

    for s in SIDES:

        def rib(x, s=s):
            w, z, t = hull_point(x)
            a = x - 0.86 * t**3
            return [
                (a, 0, -0.54 + 0.38 * t),
                (a + 0.09 * t, s * w * 0.89, 0.165 + 0.23 * t),
                (x, s * w, z - 0.26),
                (x, s * w, z + 0.15),
                (x, s * (w - 0.066), z + 0.15),
                (x, s * (w - 0.066), 0.61 + 0.25 * t**2),
                (x, 0, 0.61 + 0.25 * t**2),
            ]

        for x, X in itertools.pairwise(stations):
            a, b = rib(x), rib(X)
            for i, m in enumerate(("Steel", "Alloy", "Shadow", "Alloy", "Steel", "Deck")):
                face(m, *[a[i], a[i + 1], b[i + 1], b[i]][::s])
        for x in (stations[0], stations[-1]):
            face("Alloy", *rib(x))
        line("Shadow", [rib(x)[1] for x in stations], 0.034)
        group("02 • Fender, sheer and registry")

        def tube(x, a, r=0.29, s=s):
            w, z, t = hull_point(x)
            return (x + 0.05 * cos(a) * t**5, s * (w + r * cos(a)), z + 0.35 * sin(a))

        # Share normals along the inflated tubes, keeping the rub rail distinct.
        for m, first, last in (("Rubber", -1, 1), ("Collar", 1, 31)):
            pts = [tube(x, i * tau / 32) for x in stations for i in range(first, last + 1)]
            stride = last - first + 1
            quads = []
            for k in range(len(stations) - 1):
                for j in range(stride - 1):
                    i = k * stride + j
                    quads.append((i, i + 1, i + 1 + stride, i + stride)[::s])
            mesh(m, pts, quads, True)
        for x in stations[::6]:
            line("Rescue", [tube(x, i * tau / 24, 0.294) for i in range(25)], 0.009, 4)
        face("Rescue", *[tube(stations[0], i * tau / 32) for i in range(32)])

        def name(x0, u, v, s=s):
            x = x0 - s * u
            w, z, _ = hull_point(x)
            return x, s * (w + 0.317 * sqrt(1 - ((0.178 + v) / 0.35) ** 2)), z + 0.178 + v

        label("Ink", "U.S. COAST GUARD", 3.14 if long else 2.47, 0.147, lambda u, v: name(-0.48, u, v))
        label("Ink", "35102" if long else "26248", 0.84, 0.143, lambda u, v: name(0.61 * bow, u, v))
        group("01 • Aluminium deep V")
        if long:
            rail(
                [(bow * 0.55, s * 0.84, 1.12), (bow * 0.71, s * 0.69, 1.24), (bow * 0.87, s * 0.39, 1.41)],
                0.31,
                "Shadow",
                0.61,
            )
        else:
            # Black grab lines sag between patches bonded to the collar.
            for i in range(6):
                a = -3.38 + i * 0.72
                w, z, _ = hull_point(a)
                b = s * (w + 0.166)
                rod("Rubber", (a, b, z + 0.246), (a, b + 0.019 * s, z + 0.318), 0.061, n=12)
                if i < 5:
                    line(
                        "Ink",
                        [
                            (a + 0.72 * k / 6, b + s * 0.048 * sin(pi * k / 6), z + 0.311 - 0.075 * sin(pi * k / 6))
                            for k in range(7)
                        ],
                        0.013,
                    )
            rail([(stern + 0.21, 0.89 * s, 1.13), (stern + 0.92, 0.89 * s, 1.13)], 0.26, "Alloy")
            box("Rubber", 2.82, 0.235 * s, 1.347, 0.39, 0.341, 0.019, 0.058)
            for j in range(6):
                box("Steel", -0.96 + j * 0.62, s * 0.84, 0.633, 0.56, 0.29, 0.045, 0.035)
    if not long:
        # Forward locker, rescue buoy and bow towing bridle.
        box("Alloy", 1.71, 0, 0.816, 1.11, 1.14, 0.409, 0.071)
        box("Rubber", 1.71, 0, 1.041, 1.12, 1.16, 0.084, 0.093)
        for b in (-0.31, 0.31):
            box("Ink", 1.71, b, 1.09, 1.17, 0.046, 0.032)
        for i in range(24):

            def buoy(j):
                return (stern + 0.4, 0.38 + 0.247 * cos(j * tau / 24), 1.58 + 0.247 * sin(j * tau / 24))

            rod("Chalk" if i % 6 == 0 else "Rescue", buoy(i), buoy(i + 1), 0.061, n=7)
        line("Rubber", [(bow - 0.27, 0, 1.29), (bow - 0.46, 0, 0.75), (bow - 1.17, 0, 0.44), (bow - 1.68, 0, 0.47)], 0.028)
    # Cap the raised stem between the two rounded tubes.
    w, z, _ = hull_point(stations[-1])
    rod("Collar", (bow - 0.253, -w, z), (bow - 0.253, w, z), 0.253, n=16)
    box("Alloy", bow - 0.84, 0, 1.076, 1.01, 0.96, 0.53, 0.22)
    post("Steel", bow - 0.88, 0, 1.32, 0.21, 0.069)
    post("Shadow", bow - 0.88, 0, 1.52, 0.039, 0.126)
    for y in (-0.64, 0.64) if long else (0,):
        box("Jet", stern + 0.91, y, 0.76, 1.5, 0.96, 0.36, 0.12)
        box("Alloy", stern + 0.91, y, 0.96, 1.52, 0.98, 0.07, 0.12)
        rod("Jet", (stern + 0.46, y, 0.06), (stern, y, 0.06), 0.32, 0.195, 14)
        rod("Ink", (stern + 0.03, y, 0.06), (stern, y, 0.06), 0.14)
        for k in SIDES:
            box("Rubber", stern + 0.91, y + k * 0.32, 0.999, 1.16, 0.049, 0.022)
    group("03 • Pilothouse" if long else "03 • Helm console")
    x = 1.59 if long else 0.61
    w = 1.044 if long else 0.67
    box("Alloy", x, 0, 1.21, 1.09, 2 * w, 1.12, 0.084, 0.061, -0.076)
    box("Black", x - 0.565, 0, 1.549, 0.16, 1.58 * w, 0.38, 0.06)
    for s in SIDES:
        box("Glint", x - 0.661, w * 0.38 * s, 1.56, 0.063, w * 0.59, 0.249, 0.026)
        for i in range(5):
            box("Green", x - 0.698, w * s * (0.16 + 0.11 * i), 1.448, 0.018, 0.027, 0.014)
    if long:
        box("Shadow", 0.45, 0, 2.623, 3.51, 2.22, 0.173, 0.117, 0.043, -0.039)
        box("Alloy", 0.51, 0, 2.744, 3.21, 2.03, 0.16, 0.23, 0.069)
        for s in SIDES:
            b = s * 0.991
            box("Alloy", -0.56, b, 1.599, 1.41, 0.11, 1.92, 0.038)
            box("Glass", -0.508, b * 1.061, 2.096, 1.064, 0.04, 0.708, 0.018)
            box("Steel", -0.48, b * 1.088, 1.594, 1.081, 0.031, 0.027)
            box("Ice", -0.17, b * 1.111, 1.535, 0.21, 0.032, 0.044)
            rod("Alloy", (0.124, b, 1.58), (0.124, b, 2.64), 0.059)
            rod("Alloy", (-1.244, b, 0.69), (-1.244, b, 2.64), 0.055)
            face("Glass", (1.17, b, 1.69), (2.03, b, 1.69), (2.23, b, 2.57), (1.17, b, 2.57))
            for k in (1.17, 2.03):
                rod("Shadow", (k, b, 1.62), (k + (0.2 if k > 2 else 0), b, 2.61), 0.064)
            line("Shadow", [(-4.43, b, 1), (-4.43, b, 2.52), (-1.18, b, 2.63)], 0.032)
            box("Glass", 0.79, b, 2.688, 1.81, 0.04, 0.13, 0.018)
        box("Suit", -2.83, 0, 2.553, 3.27, 2.06, 0.069, 0.091)
        for j in range(3):
            a = -0.99 + 0.66 * j
            face("Glass", (2.03, a, 1.69), (2.03, a + 0.66, 1.69), (2.23, a + 0.66, 2.57), (2.23, a, 2.57))
            rod("Shadow", (2.03, a, 1.67), (2.23, a, 2.6), 0.041)
            rod("Black", (2.26, a + 0.08, 2.59), (2.097, a + 0.41, 1.83), 0.022)
        box("Alloy", 2.144, 0, 1.339, 0.08, 1.18, 0.57, 0.036)
        box("Steel", 2.19, 0, 1.339, 0.022, 0.96, 0.45, 0.01)
        ball("Black", 1.76, 0, 2.93, 0.163, 0.17)
    else:
        for s in SIDES:
            for a in (-0.42, 0.21):
                line("Shadow", [(x + a, s * w, 1.29), (x + a, s * w, 1.91), (x + a - 0.45, s * w, 2.67)], 0.043)
            box("Alloy", x, s * w, 1.554, 0.71, 0.081, 0.81, 0.037)
            for i in range(4):
                rod("Alloy", (0.19 - 0.125 * i, s * w, 1.94 + 0.21 * i), (0.82 - 0.125 * i, s * w, 1.94 + 0.21 * i), 0.028)
            box("Black", x, s * (w + 0.053), 1.578, 0.53, 0.043, 0.48, 0.018)
            for k in SIDES:
                for z in (1.39, 1.79):
                    rod("Shadow", (x + k * 0.21, s * (w + 0.07), z), (x + k * 0.21, s * (w + 0.09), z), 0.025)
        face("Glass", (0.84, -w, 1.73), (0.84, w, 1.73), (0.61, w, 2.24), (0.61, -w, 2.24))
        rod("Alloy", (0.61, -w, 2.24), (0.61, w, 2.24), 0.048)
        box("Alloy", 0.09, 0, 2.68, 0.85, 1.54, 0.081, 0.041)
    mast = -0.35 if long else 0.08
    for s in SIDES:
        post("Alloy", mast, s * 0.54, 2.68, 0.68, 0.036)
        if long:
            post("Shadow", mast, s * 0.54, 3.28, 1.69, 0.021, 0.009)
        else:
            rod("Shadow", (mast, s * 0.54, 3.28), (-1.05, s * 0.65, 3.69), 0.021, 0.01)
            box("Black", mast, s * 0.54, 3.247, 0.27, 0.14, 0.066, 0.029)
            post("Blue", mast, s * 0.54, 3.277, 0.081, 0.094)
        post("Green" if s < 0 else "Red", mast, s * 0.54, 3.13, 0.087, 0.065)
        line("Alloy", [(stern + 0.38, 0.77 * s, 0.79), (stern + 0.38, 0.77 * s, 1.49), (stern + 0.38, 0, 1.49)], 0.033)
    post("Steel", mast, 0, 2.69, 0.36, 0.082)
    post("Ice", mast, 0, 3.01, 0.17, 0.361, 0.328, 22)
    post("Steel", mast, 0, 3.18, 0.35, 0.029)
    post("Ice", mast, 0, 3.53, 0.119, 0.061)
    group("04 • Seats and fittings")
    for i in range(5 if long else 3):
        for s in SIDES:
            a, b = (0.56 if long else -0.47) - i * 0.91, s * (0.46 if i < 2 else 0.59)
            post("Alloy", a, b, 0.61, 0.41, 0.091)
            box("Rubber", a, b, 1.02, 0.49, 0.46, 0.161, 0.068)
            box("Rubber", a - 0.22, b, 1.33, 0.116, 0.49, 0.68, 0.048, 0, -0.072)
            if i in (0, 4 if long else 2):
                crew(a, b)
    for side in SIDES:
        y = side * (beam * 0.5 - 0.31)
        for i in range(5 if long else 0):
            x = stern + 1.02 + i * length * 0.139
            rod("Rubber", (x, y, 1.222), (x + 0.36, y, 1.222), 0.026)
            for a in (x, x + 0.36):
                box("Steel", a, y, 1.229, 0.071, 0.119, 0.024)
        post("Alloy", stern + 0.411, side * 0.7, 1.49, 1.12, 0.019)
    save("lri" if long else "oth", "Long Range Interceptor II" if long else "Over the Horizon IV", length)


boat(True)
boat(False)
