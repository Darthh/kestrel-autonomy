"""Kestrel gallery sculptures: male group. Unarmed exteriors in arbitrary Blender units."""

from itertools import pairwise
from math import cos, pi, sin, tau

from exhibit_wings import disk
from fleet_geometry import lerp, sample
from fleet_models import wheels

PALETTE = {
    "Israel blue": "1f47b0",
}


def wing_paint(g, wing, breaks, trim):
    """Mask the leading edge and inset panels, following each bend in the wing."""
    wing.seams(0.727, breaks, "Steel", trim)
    for a, b in pairwise(breaks):
        wing.stripe(a, b, 0.046, 0.062, "Sterling")
        wing.stripe(a, b, 0.605, 0.618, "Sterling")
    for y in breaks[1:-1]:
        wing.stripe(y - 0.008, y + 0.008, 0.7, 0.798, "Flint", gap=0.0036, name="Hinge")
    end = wing.end
    wing.stripe(end - 0.092, end - 0.081, 0.033, 0.96, "Flint")
    wing.stripe(end - 0.08, end - 0.065, 0.033, 0.96, "Ice")
    wing.stripe(end - 0.053, end - 0.032, 0.06, 0.95, "Dusk")
    for i in range(4):
        y = end - 0.168 + i * 0.011
        wing.stripe(y, y + 0.005, 0.26, 0.41, "Shadow")
    g.ball(
        "Wingtip jewel",
        wing.at(end - 0.015, 0.1, 1, 0),
        (0.014, 0.012, 0.009),
        "Red" if wing.sign > 0 else "Jade",
        16,
        8,
    )


def side_label(g, body, x, angle, width, text, ink="Dusk"):
    """Drape a wordmark on both sides of a curved shell."""
    for d in (-1, 1):

        def project(u, v):
            t = x - d * u
            height = sample(body.rows, t)[1]
            return body.point(t, (0 if d > 0 else pi) + d * (angle + v / height), 0.004)

        g.lettering(text, width, project, ink)


def plank(y0, span, le, chord, z, t, taper=0.55, kink=0.3, sweep=0.0, rise=0.0):
    """Rows for a straight, high-aspect wing with a constant-chord root and a rounded tip."""

    def at(f, c_scale=1, back=0):
        c = chord * (1 if f < kink else lerp(1, taper, (f - kink) / (1 - kink)))
        return (
            lerp(y0, span, f),
            le - sweep * f - back * c * c_scale,
            c * c_scale,
            z + rise * f,
            t * lerp(1, 0.45, f) * (c_scale if c_scale < 1 else 1),
        )

    rows = [at(f) for f in (0, kink * 0.5, kink, 0.55, 0.8, 0.95)]
    return rows + [at(0.985, 0.9, 0.03), at(1, 0.55, 0.2)]


def on(surface, face=1):
    """Map (span, x, gap) to the skin of a wing or fin, for the exhibit_wings paint helpers."""

    def point(s, x, gap):
        front, c, *_ = sample(surface.rows, s)
        return surface.at(s, (front - x) / c, face, gap)

    return point


def shield(g, point, s, x, r, gap=0.0022):
    """Blue-ringed white disc with an outlined six-point star."""
    disk(g, point, s, x, r, "Israel blue", gap, "Roundel", 40)
    disk(g, point, s, x, 0.86 * r, "Porcelain", gap + 0.0007, "Roundel", 40)
    for k, (size, paint) in enumerate([(0.66, "Israel blue"), (0.48, "Porcelain")]):
        for turn in (0, pi):
            tri = [point(s + size * r * cos(turn + i * tau / 3), x + size * r * sin(turn + i * tau / 3), gap + 0.0014 + k * 0.0007) for i in range(3)]
            g.mesh("Star of David", tri, [(0, 1, 2)], paint)


def pusher(g, x, z, r, blades, cone="Trim", y=0):
    """A rear propeller with its hub ring and a pointed spinner."""
    g.tube("Prop shaft", (x + 0.04, y, z), (x - 0.005, y, z), 0.032, "Carbon", n=28)
    g.torus("Shaft ring", (x + 0.02, y, z), (1, 0, 0), 0.034, 0.004, "Steel", 28, 8)
    g.prop((x, y, z), r, "X", 1, blades, offset=0.3)
    spinner = g.body(
        [
            (x - 0.115, 0.003, 0.003, z),
            (x - 0.1, 0.02, 0.02, z),
            (x - 0.06, 0.038, 0.038, z),
            (x - 0.02, 0.045, 0.045, z),
            (x + 0.008, 0.045, 0.045, z),
        ],
        cone,
        "Spinner",
        sides=32,
        y=y,
    )
    spinner.band(x - 0.012, 0.007, "Ice")


def saddle(g, le, chord, z, w, h, paint, edge="Steel"):
    """Fairing over a shoulder wing root so the root airfoil blends into the spine."""
    fair = g.body(
        [
            (le - chord - 0.07, 0.2 * w, 0.25 * h, z - 0.1 * h),
            (le - chord + 0.02, 0.8 * w, 0.85 * h, z),
            (le - 0.45 * chord, w, h, z + 0.1 * h),
            (le - 0.05, 0.92 * w, 0.92 * h, z),
            (le + 0.06, 0.25 * w, 0.3 * h, z - 0.2 * h),
        ],
        paint,
        "Wing root fairing",
        sides=32,
    )
    fair.band(le - 0.45 * chord, 0.005, edge)
    return fair


def antenna(g, x, y, z, h, paint="Trim"):
    g.box("Blade antenna", (x, y, z + h / 2), (0.05, 0.006, h), paint, 0.002)


def hermes900(g):
    body = g.body(
        [
            (-1.0, 0.03, 0.033, 0.06),
            (-0.96, 0.05, 0.054, 0.06),
            (-0.8, 0.068, 0.072, 0.058),
            (-0.55, 0.09, 0.1, 0.05),
            (-0.25, 0.11, 0.128, 0.035),
            (0.1, 0.122, 0.15, 0.025),
            (0.45, 0.122, 0.152, 0.025),
            (0.66, 0.115, 0.142, 0.03),
            (0.82, 0.098, 0.115, 0.03),
            (0.93, 0.072, 0.08, 0.028),
            (1.0, 0.04, 0.045, 0.024),
            (1.02, 0.006, 0.006, 0.022),
        ],
        "Pearl grey",
        "Hermes shell",
        exponent=0.9,
    )
    for x in (-0.82, -0.6, -0.36, -0.1, 0.5, 0.72, 0.9):
        body.band(x, 0.005, "Satin")
    body.band(-0.92, 0.014, "Dusk")
    body.hatch(-0.3, -0.12, 1.2, 1.94, "Rain", "Satin")
    body.hatch(0.52, 0.7, 1.25, 1.9, "Rain", "Satin")
    for i in range(4):
        x = -0.58 + i * 0.022
        body.panel("Cooling slot", x, x + 0.01, pi / 2 - 0.2, pi / 2 + 0.2, "Dusk", 0.003)
    for d in (-1, 1):
        a = 0 if d > 0 else pi
        body.panel("Side seam", -0.85, 0.95, a - 0.02 - d * 0.18, a + 0.02 - d * 0.18, "Satin")
        body.hatch(-0.05, 0.2, a - 0.3 - d * 0.35, a + 0.3 - d * 0.35, "Rain", "Satin")
        body.hatch(0.7, 0.86, a - 0.25 + d * 0.5, a + 0.25 + d * 0.5, "Rain", "Satin")
        wing = g.wing(
            plank(0.05, 2.0, 0.42, 0.37, 0.18, 0.048, 0.45, 0.28, 0.06, 0.07), "Pearl grey", d, "Long wing", "Satin"
        )
        wing_paint(g, wing, [0.2, 0.6, 1.05, 1.5, 1.85], "Rain")
        point = on(wing)
        if d > 0:
            shield(g, point, 1.5, wing.at(1.5, 0.42)[0], 0.07)
        else:
            g.logo(wing, 1.2, 0.26, "HERMES 900", "Dusk", 0.4, False)
        tail = g.wing(
            [
                (0.03, -0.66, 0.27, 0.1, 0.02),
                (0.1, -0.7, 0.25, 0.15, 0.019),
                (0.33, -0.83, 0.17, 0.38, 0.012),
                (0.355, -0.85, 0.15, 0.4, 0.009),
            ],
            "Pearl grey",
            d,
            "V tail",
            "Satin",
        )
        tail.seams(0.7, [0.07, 0.2, 0.33], "Satin", "Rain")
        tail.stripe(0.3, 0.33, 0.05, 0.97, "Israel blue")
        shield(g, on(tail), 0.2, -0.8, 0.045)
    saddle(g, 0.42, 0.37, 0.18, 0.1, 0.056, "Pearl grey", "Satin")
    side_label(g, body, 0.45, 0.05, 0.32, "ELBIT  HERMES 900", "Dusk")
    pusher(g, -1.03, 0.06, 0.27, 2, "Dusk")
    hump = g.body(
        [(0.42, 0.01, 0.01, 0.15), (0.47, 0.06, 0.03, 0.155), (0.6, 0.08, 0.05, 0.155), (0.72, 0.065, 0.04, 0.15), (0.78, 0.01, 0.01, 0.145)],
        "Rain",
        "Satcom hump",
        sides=36,
    )
    hump.band(0.56, 0.006, "Satin")
    antenna(g, 0.1, 0, 0.18, 0.06)
    antenna(g, -0.45, 0, 0.13, 0.05)
    g.globe(0.74, -0.2, 1.0, "Pearl grey", stem=0.14)
    wheels(g, 0.75, -0.02, 0.3, -0.42, 1.0)


EXHIBITS = {
    "hermes900": ("Hermes-900", hermes900),
}
