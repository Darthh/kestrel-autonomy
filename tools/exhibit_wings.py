"""Freehand gallery sculpture in Blender display units, with mesh-based liveries.

Each scene is a decorative exterior in the style of the Kestrel X-BAT exhibit.
The graphic details follow the surface so the same paint survives GLB export.
"""

from itertools import pairwise
from math import ceil, cos, exp, hypot, pi, sin, sqrt, tau

from fleet_geometry import lerp, sample
from fleet_models import wheels

PALETTE = {
    "Carrier": "b6bfc5",
    "Haze": "c1c9ce",
    "Sterling": "99a6af",
    "Ghost grey": "abb6bd",
    "Satin": "788795",
    "Parchment": "dfded2",
    "Linen": "c8c7bb",
    "Putty": "a5a69d",
    "Ash": "495254",
    "Basalt": "333b3f",
    "Onyx": "252c30",
    "Mist": "909da7",
    "Dusk": "4c5968",
    "Flint": "657482",
    "Light alloy": "bfcad1",
    "Deep blue": "204369",
    "Vermilion": "b93436",
    "Ochre": "d0a64d",
    "Garnet": "8b2e2f",
    "Glacier": "e4e9eb",
}


def disk(g, point, x, y, r, color, gap, name="Paint dot", count=18):
    verts = [point(x + r * cos(i * tau / count), y + r * sin(i * tau / count), gap) for i in range(count)]
    g.mesh(name, verts, [tuple(range(count))], color)


def stroke(g, point, nodes, width, paint, gap=0.0024, name="Panel joint"):
    """Lay a flat, narrow paint strip on a curved skin along a drawn polyline."""
    for (x, y), (xx, yy) in pairwise(nodes):
        length = hypot(xx - x, yy - y)
        a, b = (y - yy) * width / length, (xx - x) * width / length
        g.patch(
            name,
            lambda u, v: point(lerp(x, xx, u) + a * (v - 0.5), lerp(y, yy, u) + b * (v - 0.5), gap),
            paint,
            max(2, ceil(length * 38)),
            1,
        )


def stencil(g, point, x, y, w, h, fill, edge, notch=0.015, gap=0.002):
    """Clipped-corner stencil with an inset keyline and tiny latch marks."""

    def extent(v):
        return w * 0.5 - max(0, notch - min(v, 1 - v) * h)

    g.patch(
        "Flush panel",
        lambda u, v: point(x + (2 * u - 1) * extent(v), y + h * (v - 0.5), gap),
        fill,
        max(4, ceil(w * 48)),
        max(4, ceil(h * 48)),
    )
    a, b = w / 2, h / 2
    corners = [
        (a - notch, b),
        (-a + notch, b),
        (-a, b - notch),
        (-a, -b + notch),
        (-a + notch, -b),
        (a - notch, -b),
        (a, -b + notch),
        (a, b - notch),
    ]
    stroke(g, point, [(x + i, y + j) for i, j in corners + [corners[0]]], 0.0036, edge, gap + 0.0012)
    for d in (-1, 1):
        disk(g, point, x + d * (a - 0.017), y, 0.0042, edge, gap + 0.002, count=10)


def bars(g, point, x, y, r, ink, fill):
    """Graphic star and bars on the upper surface."""
    for i, (w, h, paint) in enumerate(((1.96, 0.38, ink), (1.82, 0.26, fill), (1.84, 0.069, ink))):
        g.patch(
            "Bars",
            lambda u, v: point(x + h * r * (u * 2 - 1), y + w * r * (v * 2 - 1), 0.003 + i * 0.0008),
            paint,
            3,
            15,
        )
    disk(g, point, x, y, r, ink, 0.0056, "Roundel", 36)
    star = [
        point(x + r * s * cos(i * pi / 5), y + r * s * sin(i * pi / 5), 0.007)
        for i in range(10)
        for s in [0.39 if i % 2 else 0.91]
    ]
    g.mesh("Star", star, [tuple(range(10))], fill)


class Mantle:
    """One sculpted skin across both halves of a flying wing."""

    def __init__(self, g, outline, paint, lower, edge, tip, bulge):
        self.g, self.outline, self.bulge = g, outline, bulge
        self.span = outline[-1][0]
        half = []
        for a, b in pairwise(outline):
            count = ceil((b[0] - a[0]) / (0.018 if a[0] < 0.48 else 0.038))
            half.extend(lerp(a[0], b[0], i / count) for i in range(count))
        half.append(self.span)
        # The same cross sections supply the smooth skin, rim and inlaid paint.
        rings = []
        for y in [-v for v in reversed(half[1:])] + half:
            front, back = sample(outline, abs(y))
            ring = []
            for face in (1, -1):
                for j in range(49):
                    u = (1 - cos(j * pi / 48)) / 2
                    ring.append(self.point(lerp(front, back, u if face == 1 else 1 - u), y, 0, face))
            rings.append(ring)
        shell = g.loft("Continuous mantle", rings, paint, flip=True)
        for mat in (lower, edge, tip):
            shell.data.materials.append(g.materials[mat])
        for f in shell.data.polygons:
            k = f.index % 98
            if f.index >= len(shell.data.polygons) - 2 or 45 <= k <= 51:
                f.material_index = 3
            elif k < 5 or k >= 92:
                f.material_index = 2
            elif k >= 49:
                f.material_index = 1

    def point(self, x, y, gap=0, face=1):
        a = abs(y)
        front, back = sample(self.outline, a)
        t = min(1, max(0, (front - x) / (front - back)))
        crown = sqrt(4 * t * (1 - t))
        base = (0.052 - 0.034 * (a / self.span) ** 1.18) * crown * (1.19 - 0.52 * t)
        ridge = self.bulge * exp(-((a / (0.21 + 0.19 * sin(t * pi))) ** 2.3)) * crown**1.22
        shoulder = 0.036 * exp(-((a / 0.82) ** 3)) * crown
        line = -0.029 * (a / self.span) ** 2 + 0.012 * sin(t * pi)
        return (x, y, line + face * (0.004 + base + shoulder + ridge * (1 if face > 0 else 0.57) + gap))

    def band(self, side, y0, y1, t0, t1, paint, gap=0.002, reverse=False):
        def position(u, v):
            y = lerp(y0, y1, u)
            a, b = sample(self.outline, y)
            anchor, other = (a, b) if reverse else (b, a)
            return self.point(lerp(anchor, other, lerp(t0, t1, v)), side * y, gap)

        self.g.patch("Edge inlay", position, paint, max(3, ceil((y1 - y0) * 38)), 6, (side > 0) != reverse)


def cowl(g, skin, rows, paint, edge, front=True):
    """A sculpted raised highlight above the spine with a dark inset face."""
    rings = []
    for x, w, h in rows:
        z = skin(x, 0, 0)[2]
        ring = [(x, w * cos(pi * i / 32), z + h * sin(pi * i / 32) ** 0.66) for i in range(33)]
        ring.extend([(x, -w * 0.84, z - 0.054), (x, w * 0.84, z - 0.054)])
        rings.append(ring)
    hood = g.loft("Spine fairing", rings, paint)
    hood.data.materials.append(g.materials[edge])
    for f in hood.data.polygons:
        if f.index // 35 == (len(rows) - 2 if front else 0):
            f.material_index = 1
    x, w, h = rows[-1 if front else 0]
    d = 1 if front else -1
    z = skin(x, 0, 0)[2]
    for i, (frac, ink) in enumerate(((0.89, "Trim"), (0.81, "Sole"))):
        pts = [
            (
                x + d * (i + 1) * 0.0015,
                frac * w * cos(j * pi / 32),
                z + 0.002 + h * frac * sin(j * pi / 32) ** 0.66,
            )
            for j in range(33)
        ]
        g.mesh("Spine inset", pts, [tuple(range(33))[::d]], ink)


def deck_art(m, d, base, edge, paint, breaks):
    # Separate trailing panels at each change in the outline.
    for a, b in pairwise(breaks):
        m.band(d, a, b, 0.053, 0.261, edge)
        m.band(d, a + 0.008, b - 0.008, 0.068, 0.246, paint, 0.0037)
        m.band(d, a + 0.008, b - 0.008, 0.235, 0.244, base, 0.0045)
        m.band(d, a + 0.016, a + 0.027, 0.195, 0.244, edge, 0.005)
        m.band(d, b - 0.027, b - 0.016, 0.195, 0.244, edge, 0.005)
        m.band(d, a, b, 0.086, 0.094, edge, 0.0027, True)
        m.band(d, a, a + 0.003, 0.265, 0.896, edge, 0.0027)
    for j in range(4):
        x = -0.059 + j * 0.021
        stroke(m.g, m.point, [(x, 0.316 * d), (x - 0.014, 0.36 * d)], 0.008, edge, 0.003, "Painted grille")


def x47b(g):
    m = Mantle(
        g,
        [
            (0, 1.02, -0.788),
            (0.035, 1.012, -0.788),
            (0.133, 0.952, -0.787),
            (0.194, 0.907, -0.762),
            (0.50, 0.65, -0.616),
            (0.76, 0.449, -0.773),
            (0.96, 0.291, -0.645),
            (1.085, 0.19, -0.574),
            (1.17, 0.163, -0.558),
            (1.935, -0.092, -0.439),
            (1.973, -0.12, -0.431),
            (1.991, -0.174, -0.408),
            (2.0, -0.227, -0.355),
        ],
        "Carrier",
        "Ghost grey",
        "Sterling",
        "Satin",
        0.202,
    )
    surface = m.point
    cowl(
        g,
        surface,
        [
            (-0.42, 0.055, 0.006),
            (-0.12, 0.124, 0.043),
            (0.17, 0.157, 0.078),
            (0.35, 0.166, 0.082),
            (0.464, 0.152, 0.095),
            (0.498, 0.148, 0.1),
            (0.515, 0.144, 0.098),
        ],
        "Carrier",
        "Satin",
    )
    cowl(
        g,
        surface,
        [
            (-0.806, 0.123, 0.065),
            (-0.76, 0.143, 0.076),
            (-0.644, 0.162, 0.059),
            (-0.54, 0.127, 0.015),
            (-0.48, 0.045, 0.004),
        ],
        "Sterling",
        "Trim",
        False,
    )
    # Dark metallic rear collar and a layered nose cap.
    for x, h, r, paint in [(-0.802, 0.043, 0.12, "Pewter"), (-0.807, 0.032, 0.104, "Charcoal")]:
        g.ball("Tail inlay", (x, 0, 0.032), (0.01, r, h), paint)
    for d in (-1, 1):
        deck_art(m, d, "Haze", "Satin", "Ghost grey", [0.225, 0.5, 0.76, 0.96, 1.085, 1.17, 1.906])
        m.band(d, 1.91, 1.956, 0.075, 0.92, "Satin")
        m.band(d, 1.916, 1.948, 0.098, 0.885, "Ghost grey", 0.003)
        m.band(d, 1.055, 1.068, 0.035, 0.96, "Satin", 0.004)
        m.band(d, 1.068, 1.074, 0.04, 0.965, "Haze", 0.004)
        for u in (0.26, 0.36, 0.73):
            m.band(d, 1.04, 1.093, u, u + 0.044, "Trim", 0.006)
        for a, b in [(0.194, 0.5), (0.5, 0.76), (0.76, 0.96), (0.96, 1.085)]:
            m.band(d, a, b, 0.026, 0.08, "Haze", 0.003, True)
        for j in range(4):
            m.band(d, 1.81 + 0.018 * j, 1.817 + 0.018 * j, 0.33, 0.47, "Seal", 0.005)
        # Painted panel outlines break up the light grey deck.
        stencil(g, surface, 0.237, 0.484 * d, 0.32, 0.185, "Ghost grey", "Satin", 0.045)
        stencil(g, surface, -0.159, 0.533 * d, 0.171, 0.24, "Haze", "Steel", 0.036)
        stencil(g, surface, -0.074, 0.867 * d, 0.325, 0.152, "Carrier", "Satin", 0.03)
        stroke(
            g,
            surface,
            [
                (x, d * y)
                for x, y in [
                    (0.692, 0.182),
                    (0.536, 0.374),
                    (0.462, 0.374),
                    (0.345, 0.308),
                    (-0.153, 0.308),
                    (-0.284, 0.223),
                    (-0.534, 0.223),
                ]
            ],
            0.004,
            "Satin",
        )
        stroke(
            g,
            surface,
            [(0.299, 0.607 * d), (0.178, 0.731 * d), (-0.2, 0.731 * d), (-0.333, 0.869 * d)],
            0.0038,
            "Satin",
        )
        for j in range(5):
            disk(g, surface, 0.115 - j * 0.054, 0.258 * d, 0.0075, "Satin", 0.004)
        for y in (0.271, 0.407, 0.823, 1.15, 1.69):
            x = sample(m.outline, y)[0]
            stroke(g, surface, [(x - 0.059, d * y), (x - 0.093, d * y)], 0.009, "Pewter", 0.003)
        g.ball("Wingtip glass", (-0.175, d * 1.99, -0.027), (0.042, 0.012, 0.012), "Red" if d > 0 else "Jade")
        g.tube("Dress strut", (-0.23, 0.44 * d, -0.054), (-0.165, 0.45 * d, -0.309), 0.017, "Ice", 0.014)
        g.box("Gear door", (-0.205, 0.515 * d, -0.157), (0.174, 0.012, 0.157), "Ghost grey", 0.005)
    stroke(
        g, surface, [(0.78, -0.224), (0.704, -0.156), (0.745, 0), (0.704, 0.156), (0.78, 0.224)], 0.005, "Satin"
    )
    bars(g, surface, -0.106, 1.456, 0.084, "Shadow", "Haze")
    g.lettering("NAVY", 0.36, lambda u, v: surface(-0.132 + v, -1.483 - u, 0.004), "Shadow")
    g.lettering("502", 0.115, lambda u, v: surface(0.231 + v, -0.487 - u, 0.005), "Seal")
    g.lettering("X-47B", 0.163, lambda u, v: surface(-0.156 + v, 0.533 - u, 0.006), "Shadow")
    wheels(g, 0.586, -0.18, 0.457, -0.443, 1.36)


def neuron(g):
    m = Mantle(
        g,
        [
            (0, 1.32, -1.064),
            (0.036, 1.302, -1.064),
            (0.13, 1.213, -1.05),
            (0.229, 1.114, -1.002),
            (0.498, 0.836, -0.871),
            (0.774, 0.551, -0.747),
            (1.158, 0.156, -0.582),
            (1.703, -0.41, -0.815),
            (1.929, -0.644, -0.909),
            (1.95, -0.686, -0.913),
            (1.957, -0.77, -0.904),
        ],
        "Flint",
        "Dusk",
        "Mist",
        "Trim",
        0.187,
    )
    surface = m.point
    cowl(
        g,
        surface,
        [
            (-0.734, 0.08, 0.004),
            (-0.59, 0.16, 0.018),
            (-0.24, 0.161, 0.058),
            (0.12, 0.173, 0.071),
            (0.34, 0.185, 0.096),
            (0.474, 0.165, 0.104),
            (0.487, 0.157, 0.103),
        ],
        "Flint",
        "Mist",
    )
    cowl(
        g,
        surface,
        [
            (-1.068, 0.157, 0.079),
            (-1.057, 0.172, 0.063),
            (-0.941, 0.18, 0.064),
            (-0.818, 0.129, 0.02),
            (-0.675, 0.052, 0.003),
        ],
        "Pewter",
        "Trim",
        False,
    )
    for d in (-1, 1):
        deck_art(m, d, "Mist", "Trim", "Dusk", [0.238, 0.498, 0.774, 1.158, 1.703, 1.90])
        for a, b in [(0.229, 0.498), (0.498, 0.774), (0.774, 1.158), (1.158, 1.703), (1.703, 1.92)]:
            m.band(d, a, b, 0.018, 0.064, "Mist", 0.003, True)
        for y0, y1, paint in [(1.796, 1.865, "Dusk"), (1.849, 1.863, "Pewter"), (1.897, 1.924, "Trim")]:
            m.band(d, y0, y1, 0.14, 0.84, paint, 0.003)
        # Broad angled panels running parallel to the leading edge.
        stroke(
            g,
            surface,
            [
                (x, y * d)
                for x, y in [
                    (1.052, 0.127),
                    (0.94, 0.127),
                    (0.824, 0.254),
                    (0.538, 0.254),
                    (0.286, 0.41),
                    (-0.436, 0.41),
                    (-0.729, 0.204),
                ]
            ],
            0.005,
            "Trim",
        )
        stroke(
            g,
            surface,
            [
                (x, y * d)
                for x, y in [(0.549, 0.596), (0.306, 0.596), (0.119, 0.801), (-0.391, 0.801), (-0.536, 0.624)]
            ],
            0.005,
            "Satin",
        )
        stroke(
            g,
            surface,
            [(x, y * d) for x, y in [(0.289, 0.907), (-0.013, 1.156), (-0.43, 1.156)]],
            0.004,
            "Trim",
        )
        stencil(g, surface, 0.42, 0.323 * d, 0.141, 0.09, "Dusk", "Trim", 0.027)
        stencil(g, surface, -0.046, 0.591 * d, 0.432, 0.243, "Flint", "Trim", 0.063)
        stencil(g, surface, -0.411, 0.278 * d, 0.225, 0.132, "Flint", "Dusk", 0.024)
        for j in range(3):
            disk(g, surface, -0.058 - j * 0.064, 0.915 * d, 0.028, "Dusk", 0.004)
            disk(g, surface, -0.058 - j * 0.064, 0.915 * d, 0.021, "Flint", 0.005)
        disk(g, surface, -0.366, 1.368 * d, 0.062, "Sterling", 0.004)
        disk(g, surface, -0.366, 1.368 * d, 0.047, "Dusk", 0.005)
        disk(g, surface, -0.366, 1.368 * d, 0.023, "Mist", 0.006)
        g.ball("Tip lens", (-0.746, 1.951 * d, -0.028), (0.031, 0.012, 0.012), "Red" if d > 0 else "Jade")
    for k, paint in enumerate(("Deep blue", "Ice", "Red")):
        stroke(g, surface, [(-0.402 + k * 0.032, -0.646), (-0.403 + k * 0.032, -0.525)], 0.031, paint, 0.004)
    g.lettering("nEUROn", 0.202, lambda u, v: surface(-0.06 + v, 0.589 - u, 0.005), "Ice")
    g.lettering("DASSAULT", 0.202, lambda u, v: surface(-0.079 + v, -0.591 - u, 0.005), "Light alloy")
    for j in range(3):
        stroke(
            g,
            surface,
            [(0.901 + 0.026 * j, -0.064), (0.922 + 0.026 * j, 0), (0.901 + 0.026 * j, 0.064)],
            0.006,
            "Mist",
            0.002,
        )
    wheels(g, 0.654, -0.228, 0.339, -0.478, 1.24)


def delta(g, style):
    """Three display sculptures. The panel lines, ports and trim are decorative paint."""
    charcoal = style == "shahed238"
    pearl = style == "lucas"
    if charcoal:
        hull, wing, mask, seam, accent = "Ash", "Ash", "Basalt", "Onyx", "Ochre"
        span = 1.246
        profile = [
            (-1.23, 0.105, 0.09, 0.02),
            (-1.08, 0.149, 0.119, 0.027),
            (-0.72, 0.166, 0.145, 0.037),
            (-0.32, 0.169, 0.15, 0.028),
            (0.14, 0.151, 0.128, 0.018),
            (0.56, 0.142, 0.117, 0.01),
            (1.01, 0.129, 0.108, 0.003),
            (1.34, 0.088, 0.081, -0.015),
            (1.53, 0.038, 0.042, -0.027),
            (1.59, 0.004, 0.006, -0.033),
        ]
    elif pearl:
        hull, wing, mask, seam, accent = "Glacier", "Porcelain", "Ice", "Sterling", "SlateBlue"
        span = 1.39
        profile = [
            (-1.14, 0.111, 0.092, 0.0),
            (-1.083, 0.137, 0.12, 0.005),
            (-0.878, 0.16, 0.16, 0.004),
            (-0.39, 0.189, 0.169, 0.012),
            (0.168, 0.189, 0.156, 0.008),
            (0.54, 0.161, 0.13, -0.002),
            (0.994, 0.153, 0.12, -0.005),
            (1.275, 0.129, 0.105, -0.013),
            (1.404, 0.082, 0.071, -0.022),
            (1.437, 0.045, 0.039, -0.026),
            (1.45, 0.009, 0.009, -0.027),
        ]
    else:
        hull, wing, mask, seam, accent = "Parchment", "Parchment", "Linen", "Putty", "Trim"
        span = 1.168
        profile = [
            (-1.245, 0.107, 0.082, 0),
            (-1.136, 0.136, 0.119, 0.006),
            (-0.624, 0.14, 0.136, 0.014),
            (-0.145, 0.15, 0.138, 0.01),
            (0.392, 0.138, 0.122, 0),
            (0.82, 0.141, 0.12, -0.004),
            (1.274, 0.131, 0.104, -0.013),
            (1.445, 0.088, 0.077, -0.024),
            (1.51, 0.052, 0.049, -0.026),
            (1.543, 0.008, 0.009, -0.028),
        ]
    shell = g.body(profile, hull, "Satin centre shell", steps=6, sides=64, exponent=0.93)
    cuff = 0.725 if pearl else 0.802
    shell.band(cuff, 0.081 if charcoal else 0.049, accent, 0.0016, "Nose livery")
    for dx in (-0.057, 0.057):
        shell.band(cuff + dx, 0.007, seam, 0.002)
    for x in [-1.047, -0.76, -0.241, 0.32, 1.22]:
        shell.band(x, 0.004, seam, 0.0013)
    if charcoal:
        shell.band(1.124, 0.764, "Basalt", 0.0008, "Graphite nose")
        shell.band(1.398, 0.005, "Trim", 0.002, "Nose join")
        shell.band(0.806, 0.078, accent, 0.0027, "Ochre band")
        shell.band(0.865, 0.012, "Caution", 0.0028)
    for d in (-1, 1):
        mid = 0 if d > 0 else pi
        for x in (-0.663, -0.172, 0.422):
            shell.hatch(x, x + 0.121, mid - 0.202, mid + 0.202, mask, seam)
        for j in range(4):
            shell.panel(
                "Fine stencil", 0.552 + 0.019 * j, 0.562 + 0.019 * j, mid - 0.193, mid + 0.127, seam, 0.003
            )
        # Looped section changes keep the delicate seam paint glued to the model.
        if pearl:
            rows = [
                (0.024, 0.876, 1.955, -0.008, 0.114),
                (0.184, 0.647, 1.745, -0.008, 0.097),
                (0.37, 0.401, 1.514, -0.009, 0.081),
                (0.95, -0.348, 0.82, -0.018, 0.054),
                (1.337, -0.792, 0.416, -0.006, 0.036),
                (span, -0.835, 0.38, -0.006, 0.029),
            ]
        else:
            rows = [
                (0.026, 0.965, 2.052, -0.018, 0.115),
                (0.17, 0.692, 1.807, -0.013, 0.096),
                (0.304, 0.46, 1.577, -0.009, 0.083),
                (0.79, -0.326, 0.855, -0.003, 0.054),
                (span - 0.041, -0.821, 0.402, 0.001, 0.04),
                (span, -0.873, 0.355, 0.002, 0.028),
            ]
        w = g.wing(rows, wing, d, "Swept panel", seam, borders=[span * 0.44, span * 0.8])
        for i, (a, b) in enumerate(pairwise(rows)):
            a, b = a[0], b[0]
            for face in (1, -1):
                w.stripe(a, b, 0.013, 0.041, mask, face, 0.0018)
                w.stripe(a, b, 0.895, 0.989, seam, face, 0.0019)
                w.stripe(a, b, 0.904, 0.978, mask, face, 0.0031)
                if i > 0:
                    w.stripe(a, b, 0.081, 0.085, seam, face)
            if i >= 1:
                w.stripe(a, a + 0.004, 0.071, 0.925, seam)
                w.stripe(a + 0.01, b - 0.01, 0.724, 0.733, seam)
                w.stripe(a + 0.01, b - 0.01, 0.739, 0.89, mask)
                for yp in [a + 0.029, b - 0.028]:
                    w.stripe(yp, yp + 0.012, 0.867, 0.93, seam, 1, 0.004)
            if i in (2, 3):
                w.stripe(a + 0.033, a + 0.039, 0.18, 0.633, mask, 1, 0.003)
        # Two thin tip plates with inlaid colour blocks and staggered pinstripes.
        p = span * d
        y = p - 0.012 * d
        z0 = -0.088 if pearl else -0.177
        fin = g.wing(
            [
                (z0, -0.963, 0.214, y, 0.009),
                (-0.035, -0.85, 0.365, y, 0.015),
                (0.031, -0.847, 0.372, y, 0.015),
                (0.291, -0.929, 0.264, y, 0.011),
                (0.328, -0.948, 0.243, y, 0.008),
            ],
            mask if charcoal else wing,
            1,
            "Upright tip",
            seam,
            vertical=True,
        )
        for face in (-1, 1):
            for a, b in pairwise(fin.rows):
                fin.stripe(a[0], b[0], 0.787, 0.805, seam, face)
            fin.stripe(0.035, 0.099, 0.15, 0.762, mask, face)
            if pearl:
                fin.stripe(0.257, 0.281, 0.026, 0.963, "SlateBlue", face)
                fin.stripe(0.232, 0.247, 0.04, 0.95, "Sterling", face)
            else:
                for i, color in enumerate(("Red", "Porcelain", "Jade")):
                    fin.stripe(0.209 + i * 0.023, 0.232 + i * 0.023, 0.09, 0.725, color, face, 0.0027)
                fin.stripe(0.146, 0.158, 0.18, 0.653, seam, face)
        if pearl:
            g.side_text("LUCAS", 0.137, (-1.047, y + d * 0.017, 0.164), d, "Seal")
        # Skin-following miniature paintwork.
        for j in range(4):
            w.stripe(0.432 + 0.014 * j, 0.437 + 0.014 * j, 0.218, 0.273, seam, 1, 0.003)
        if pearl:
            if d < 0:
                g.logo(w, 0.664, 0.234, "LUCAS", "Shadow", 0.412, False)
            else:
                g.roundel(w, 0.677, 0.057, "Shadow", "Glacier", 0.424)
        elif charcoal:
            w.stripe(0.951, 0.971, 0.197, 0.503, "Ochre", 1, 0.003)
            w.stripe(0.977, 0.982, 0.197, 0.503, "Ochre", 1, 0.003)
        else:
            for yp in (0.516, 0.572, 0.628):
                w.stripe(yp, yp + 0.019, 0.828, 0.89, "Putty", 1, 0.004)
    # Small raised details with a continuous painted spine.
    shell.hatch(0.083, 0.244, 1.235, 1.906, mask, seam)
    shell.hatch(0.383, 0.578, 1.16, 1.982, hull, seam)
    if charcoal:
        g.body(
            [
                (-1.274, 0.095, 0.076, 0.114),
                (-1.112, 0.132, 0.114, 0.136),
                (-0.866, 0.157, 0.144, 0.154),
                (-0.547, 0.162, 0.123, 0.16),
                (-0.356, 0.137, 0.082, 0.157),
                (-0.121, 0.052, 0.04, 0.16),
            ],
            "Basalt",
            "Raised dorsal silhouette",
            sides=48,
        )
        g.ball("Graphite inset", (-0.377, 0, 0.222), (0.086, 0.108, 0.038), "Onyx")
        g.tube("Pewter trim", (-1.255, 0, 0.114), (-1.322, 0, 0.114), 0.101, "Pewter", 0.09, 40)
        g.tube("Flat black inlay", (-1.323, 0, 0.114), (-1.327, 0, 0.114), 0.08, "Carbon", n=40)
        for d in (-1, 1):
            for j in range(6):
                g.box("Inset ticks", (-0.86 + j * 0.035, d * 0.155, 0.141), (0.016, 0.01, 0.041), "Onyx", 0.003)
    else:
        x = profile[0][0]
        g.tube("Aft collar", (x + 0.03, 0, 0), (x - 0.056, 0, 0), 0.102, "Trim", 0.084, 32)
        g.tube("Inset ring", (x - 0.056, 0, 0), (x - 0.093, 0, 0), 0.083, "Bolt", 0.056, 32)
        g.prop((x - 0.128, 0, 0), 0.32, "X", 1, blades=2, offset=0.63)
        g.ball("Spinner", (x - 0.153, 0, 0), (0.052, 0.038, 0.038), "Charcoal")
        for d in (-1, 1):
            g.box("Shoulder block", (x + 0.038, 0.131 * d, 0.012), (0.175, 0.081, 0.107), "Charcoal", 0.018)
            for i in range(5):
                g.box(
                    "Silver rib",
                    (x - 0.021 + 0.026 * i, 0.132 * d, 0.016),
                    (0.009, 0.088, 0.112),
                    "Pewter",
                    0.003,
                )
        g.body(
            [
                (-1.157, 0.041, 0.049, 0.074),
                (-0.995, 0.117, 0.088, 0.095),
                (-0.793, 0.136, 0.076, 0.126),
                (-0.634, 0.086, 0.041, 0.137),
                (-0.455, 0.035, 0.014, 0.152),
            ],
            hull,
            "Top fairing",
            sides=40,
        )
        if pearl:
            g.box("Spine surround", (-0.28, 0, 0.184), (0.359, 0.196, 0.041), "Sterling", 0.018)
            g.box("Spine panel", (-0.28, 0, 0.204), (0.333, 0.181, 0.014), "Ice", 0.006)
            for d in (-1, 1):
                for j in range(3):
                    g.ball(
                        "Fastener", (-0.39 + j * 0.103, 0.072 * d, 0.21), (0.005, 0.005, 0.003), "Steel", 12, 6
                    )
            shell.panel("Chin panel", 0.878, 1.08, 4.38, 5.04, "Trim")
        else:
            shell.hatch(-0.381, -0.028, 1.166, 1.976, mask, seam)


EXHIBITS = {
    "x47b": ("X-47B", x47b),
    "neuron": ("nEUROn", neuron),
    "lucas": ("LUCAS", lambda g: delta(g, "lucas")),
    "shahed238": ("Shahed-238", lambda g: delta(g, "shahed238")),
    "shahed136": ("Shahed-136", lambda g: delta(g, "shahed136")),
}
