"""Kestrel gallery sculptures: male group. Unarmed exteriors in arbitrary Blender units."""

from math import cos, pi, sin, tau

from exhibit_aircraft import side_label, wing_paint
from exhibit_wings import disk, stroke
from fleet_geometry import lerp, sample
from fleet_models import wheels

PALETTE = {
    "Iran green": "239f40",
    "Star gold": "f2c230",
    "Israel blue": "1f47b0",
}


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


def flag(g, point, s, x, w, h, stripes, gap=0.0035):
    """A flat flag of equal horizontal stripes, centred at (s, x)."""
    n = len(stripes)
    for i, paint in enumerate(stripes):
        g.patch(
            "Flag",
            lambda u, v, i=i: point(s + h * ((n - 1 - i + v) / n - 0.5), x + w * (0.5 - u), gap),
            paint,
            6,
            2,
        )


def star(g, point, s, x, r, paint, gap, turn=0.0, points=5, inner=0.4):
    verts = [
        point(s + r * k * cos(turn + i * pi / points), x + r * k * sin(turn + i * pi / points), gap)
        for i in range(2 * points)
        for k in [inner if i % 2 else 1]
    ]
    g.mesh("Star", verts, [tuple(range(2 * points))], paint)


def crescent_flag(g, point, s, x, w, gap=0.0035):
    """Red field, white crescent and star, hoist toward the nose."""
    h = 0.66 * w
    g.patch("Red field", lambda u, v: point(s + h * (v - 0.5), x + w * (0.5 - u), gap), "Vermilion", 8, 6)
    disk(g, point, s, x + 0.2 * w, 0.17 * w, "Porcelain", gap + 0.001, "Crescent", 32)
    disk(g, point, s, x + 0.16 * w, 0.135 * w, "Vermilion", gap + 0.0016, "Crescent", 32)
    star(g, point, s, x - 0.03 * w, 0.085 * w, "Porcelain", gap + 0.0022, pi / 2)


def red_flag(g, point, s, x, w, up=1, gap=0.0035):
    """Five-star red flag, hoist toward the nose; `up` is the span direction that looks upward."""
    h = 0.667 * w
    g.patch("Red field", lambda u, v: point(s + up * h * (v - 0.5), x + w * (0.5 - u), gap), "Vermilion", 8, 6)
    star(g, point, s + up * 0.25 * h, x + 0.33 * w, 0.15 * w, "Star gold", gap + 0.001, up * pi / 2 - pi / 2)
    for a in (-0.6, -0.2, 0.2, 0.6):
        star(g, point, s + up * (0.25 * h + 0.27 * w * cos(a + 0.4)), x + 0.33 * w - 0.27 * w * sin(a + 0.4) * 0.9 - 0.04 * w, 0.05 * w, "Star gold", gap + 0.001, a)


def shield(g, point, s, x, r, gap=0.0022):
    """Blue-ringed white disc with an outlined six-point star."""
    disk(g, point, s, x, r, "Israel blue", gap, "Roundel", 40)
    disk(g, point, s, x, 0.86 * r, "Porcelain", gap + 0.0007, "Roundel", 40)
    for k, (size, paint) in enumerate([(0.66, "Israel blue"), (0.48, "Porcelain")]):
        for turn in (0, pi):
            tri = [point(s + size * r * cos(turn + i * tau / 3), x + size * r * sin(turn + i * tau / 3), gap + 0.0014 + k * 0.0007) for i in range(3)]
            g.mesh("Star of David", tri, [(0, 1, 2)], paint)


def label(g, point, s, x, width, text, d, paint="Seal", gap=0.004, up=-1):
    """Letters reading forward-to-aft on either side; `up` is the span direction that looks upward."""
    g.lettering(text, width, lambda u, v: point(s + up * v, x - d * u, gap), paint)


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


def boom(g, y, z, x0, x1, r, paint, seams=()):
    """A slim round tail boom with pointed ends."""
    b = g.body(
        [
            (x0, 0.2 * r, 0.2 * r, z),
            (x0 + 0.03, 0.75 * r, 0.75 * r, z),
            (lerp(x0, x1, 0.35), 0.88 * r, 0.92 * r, z),
            (lerp(x0, x1, 0.85), r, 1.1 * r, z),
            (x1 - 0.05, 0.88 * r, r, z),
            (x1, 0.2 * r, 0.25 * r, z),
        ],
        paint,
        "Tail boom",
        sides=24,
        y=y,
    )
    for x in seams:
        b.band(x, 0.005, "Steel")
    return b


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


def tb2(g):
    body = g.body(
        [
            (-0.66, 0.012, 0.012, 0.075),
            (-0.62, 0.042, 0.044, 0.073),
            (-0.5, 0.06, 0.064, 0.07),
            (-0.25, 0.088, 0.092, 0.062),
            (0.05, 0.11, 0.118, 0.05),
            (0.35, 0.118, 0.13, 0.042),
            (0.62, 0.112, 0.124, 0.035),
            (0.82, 0.098, 0.106, 0.03),
            (0.95, 0.075, 0.08, 0.026),
            (1.03, 0.045, 0.047, 0.024),
            (1.062, 0.008, 0.008, 0.024),
        ],
        "Haze",
        "TB2 shell",
        exponent=0.92,
    )
    for x in (-0.48, -0.3, -0.05, 0.42, 0.66, 0.9):
        body.band(x, 0.005, "Sterling")
    body.band(-0.6, 0.02, "Flint")
    body.hatch(0.45, 0.62, 1.2, 1.94, "Light alloy", "Steel")
    body.hatch(-0.2, -0.04, 1.2, 1.94, "Light alloy", "Steel")
    for i in range(4):
        x = -0.38 + i * 0.022
        body.panel("Intake louvre", x, x + 0.01, pi / 2 - 0.2, pi / 2 + 0.2, "Shadow", 0.003)
    for d in (-1, 1):
        a = 0 if d > 0 else pi
        body.panel("Side seam", -0.55, 0.98, a - 0.018 - d * 0.2, a + 0.018 - d * 0.2, "Sterling")
        body.hatch(0.68, 0.84, a - 0.3 + d * 0.5, a + 0.3 + d * 0.5, "Light alloy", "Steel")
        wing = g.wing(plank(0.05, 2.0, 0.37, 0.34, 0.165, 0.042, 0.5, 0.32), "Haze", d, "Straight wing", "Flint")
        wing_paint(g, wing, [0.2, 0.64, 1.1, 1.6, 1.9], "Ghost grey")
        point = on(wing)
        if d > 0:
            for i, (r, paint) in enumerate([(0.06, "Sterling"), (0.054, "Vermilion"), (0.043, "Porcelain"), (0.026, "Garnet")]):
                disk(g, point, 1.55, wing.at(1.55, 0.4)[0], r, paint, 0.0022 + i * 0.0007, "Roundel", 36)
        else:
            g.logo(wing, 1.2, 0.26, "BAYRAKTAR", "Flint", 0.38, False)
        # Tail boom from the wing to the inverted V.
        y = 0.36 * d
        boom(g, y, 0.14, -1.06, 0.48, 0.03, "Light alloy", (-0.7, -0.2))
        tail = g.wing(
            [
                (0.36, -0.79, 0.25, 0.14, 0.02),
                (0.45, -0.83, 0.22, 0.05, 0.018),
                (0.56, -0.88, 0.18, -0.06, 0.014),
                (0.585, -0.895, 0.16, -0.085, 0.011),
                (0.595, -0.91, 0.12, -0.095, 0.008),
            ],
            "Haze",
            d,
            "Inverted V tail",
            "Flint",
        )
        tail.seams(0.7, [0.38, 0.5, 0.575], "Steel", "Ghost grey")
        tail.seams(0.7, [0.38, 0.5, 0.575], "Steel", "Ghost grey", -1)
        point = on(tail)
        crescent_flag(g, point, 0.44, -0.92, 0.085)
        label(g, point, 0.51, -0.92, 0.065, "TB2", d)
        tail.stripe(0.55, 0.565, 0.05, 0.96, "Vermilion")
    saddle(g, 0.37, 0.34, 0.165, 0.09, 0.05, "Haze", "Sterling")
    side_label(g, body, 0.6, 0.12, 0.26, "BAYKAR", "Dusk")
    pusher(g, -0.68, 0.073, 0.27, 2, "Trim")
    antenna(g, 0.2, 0, 0.17, 0.06)
    antenna(g, -0.1, 0, 0.16, 0.05)
    g.globe(0.62, -0.17, 0.9, "Ice", stem=0.14)
    wheels(g, 0.8, 0.05, 0.25, -0.36, 0.9)


def mohajer6(g):
    body = g.body(
        [
            (-0.6, 0.016, 0.016, 0.075),
            (-0.565, 0.05, 0.05, 0.075),
            (-0.45, 0.078, 0.082, 0.07),
            (-0.2, 0.104, 0.112, 0.058),
            (0.2, 0.114, 0.13, 0.04),
            (0.55, 0.114, 0.13, 0.04),
            (0.74, 0.106, 0.112, 0.058),
            (0.87, 0.088, 0.078, 0.092),
            (0.945, 0.055, 0.038, 0.127),
            (0.968, 0.012, 0.012, 0.142),
        ],
        "Sand",
        "Mohajer shell",
        exponent=0.55,
    )
    for x in (-0.45, -0.25, 0.0, 0.36, 0.62, 0.8):
        body.band(x, 0.005, "Putty")
    body.band(-0.52, 0.018, "Ash")
    body.hatch(0.4, 0.6, 1.25, 1.9, "Linen", "Putty")
    body.hatch(-0.35, -0.15, 1.25, 1.9, "Linen", "Putty")
    for k, side in enumerate((pi / 2, -pi / 2)):
        for i in range(4):
            x = -0.42 + i * 0.022
            body.panel("Engine intake", x, x + 0.011, side - 0.25, side + 0.25, "Ash", 0.003)
    for d in (-1, 1):
        a = 0 if d > 0 else pi
        body.panel("Chine", -0.5, 0.93, a - 0.02 - d * 0.62, a + 0.02 - d * 0.62, "Putty")
        body.hatch(0.08, 0.3, a - 0.32, a + 0.32, "Linen", "Putty")
        body.hatch(0.62, 0.78, a - 0.25 + d * 0.45, a + 0.25 + d * 0.45, "Linen", "Putty")
        wing = g.wing(plank(0.05, 1.8, 0.14, 0.31, 0.19, 0.04, 0.85, 0.6), "Sand", d, "High wing", "Ash")
        wing_paint(g, wing, [0.2, 0.55, 1.0, 1.45, 1.7], "Linen")
        for y0, y1 in [(0.42, 0.95), (1.0, 1.55)]:
            wing.stripe(y0, y1, 0.74, 0.98, "Putty", gap=0.0026, name="Flap")
        point = on(wing)
        if d > 0:
            for i, (r, paint) in enumerate([(0.064, "Putty"), (0.058, "Iran green"), (0.04, "Porcelain"), (0.022, "Vermilion")]):
                disk(g, point, 1.42, wing.at(1.42, 0.42)[0], r, paint, 0.0022 + i * 0.0007, "Roundel", 36)
        else:
            g.logo(wing, 1.15, 0.24, "MOHAJER-6", "Ash", 0.4, False)
        for k, y in enumerate((0.75, 1.25) if d > 0 else (1.0,)):
            g.tube("Whip antenna", wing.at(y, 0.4, 1, 0), (wing.at(y, 0.4)[0] - 0.02, d * y, 0.32), 0.004, "Trim", 0.002, n=8)
        y = 0.34 * d
        boom(g, y, 0.155, -1.04, 0.36, 0.03, "Sand", (-0.6, -0.15))
        fin = g.wing(
            [
                (0.155, -0.8, 0.27, y, 0.022),
                (0.2, -0.835, 0.235, y, 0.02),
                (0.4, -0.9, 0.18, y, 0.016),
                (0.43, -0.91, 0.17, y, 0.014),
            ],
            "Sand",
            1,
            "Twin fin",
            "Ash",
            vertical=True,
        )
        for face in (-1, 1):
            fin.seams(0.68, [0.2, 0.3, 0.41], "Putty", "Linen", face)
            flag(g, on(fin, face), 0.275, -0.965, 0.112, 0.072, ["Ash"], 0.0035)
            flag(g, on(fin, face), 0.275, -0.965, 0.104, 0.064, ["Iran green", "Porcelain", "Vermilion"], 0.0045)
        plane = g.wing(
            [
                (0.0, -0.885, 0.19, 0.43, 0.017),
                (0.34, -0.89, 0.18, 0.43, 0.017),
                (0.43, -0.9, 0.165, 0.43, 0.013),
                (0.445, -0.915, 0.12, 0.43, 0.009),
            ],
            "Sand",
            d,
            "Top tailplane",
            "Ash",
        )
        plane.seams(0.68, [0.02, 0.17, 0.32, 0.42], "Putty", "Linen")
        plane.stripe(0.02, 0.32, 0.7, 0.98, "Putty", gap=0.0026, name="Elevator")
    saddle(g, 0.14, 0.31, 0.19, 0.1, 0.048, "Sand", "Putty")
    side_label(g, body, 0.5, 0.0, 0.3, "MOHAJER-6", "Ash")
    g.tube("Pitot", (0.96, 0, 0.142), (1.08, 0, 0.142), 0.005, "Steel", 0.003, n=10)
    g.ball("Nav camera", (0.9, 0, 0.11), (0.03, 0.04, 0.03), "Glass", 20, 10)
    pusher(g, -0.62, 0.075, 0.25, 3, "Ash")
    antenna(g, 0.3, 0, 0.17, 0.05)
    g.globe(0.66, -0.13, 0.8, "Linen", stem=0.14)
    wheels(g, 0.72, 0.1, 0.24, -0.34, 0.85)


def ch95(g):
    body = g.body(
        [
            (-0.64, 0.012, 0.012, 0.08),
            (-0.6, 0.05, 0.05, 0.08),
            (-0.42, 0.085, 0.09, 0.07),
            (-0.1, 0.115, 0.125, 0.055),
            (0.3, 0.126, 0.142, 0.046),
            (0.65, 0.12, 0.138, 0.052),
            (0.85, 0.102, 0.114, 0.046),
            (0.98, 0.072, 0.076, 0.036),
            (1.06, 0.036, 0.036, 0.027),
            (1.085, 0.006, 0.006, 0.024),
        ],
        "Glacier",
        "Rainbow shell",
        exponent=0.96,
    )
    for x in (-0.5, -0.3, -0.05, 0.42, 0.66, 0.92):
        body.band(x, 0.005, "Sterling")
    body.band(-0.58, 0.016, "Dusk")
    body.hatch(0.45, 0.63, 1.2, 1.94, "Haze", "Sterling")
    body.hatch(-0.27, -0.08, 1.2, 1.94, "Haze", "Sterling")
    for i in range(5):
        x = -0.42 + i * 0.02
        body.panel("Cooling slot", x, x + 0.01, pi / 2 - 0.22, pi / 2 + 0.22, "Dusk", 0.003)
    for d in (-1, 1):
        a = 0 if d > 0 else pi
        body.panel("Blue cheat line", -0.56, 1.02, a - 0.05 - d * 0.1, a + 0.05 - d * 0.1, "Deep blue")
        body.panel("Cheat keyline", -0.5, 0.98, a + 0.07 - d * 0.1, a + 0.085 - d * 0.1, "Deep blue", 0.002)
        body.hatch(0.68, 0.86, a - 0.28 + d * 0.5, a + 0.28 + d * 0.5, "Haze", "Sterling")
        wing = g.wing(
            plank(0.05, 2.05, 0.34, 0.36, 0.18, 0.045, 0.5, 0.35, 0.05, 0.05), "Glacier", d, "Straight wing", "Deep blue"
        )
        wing_paint(g, wing, [0.2, 0.62, 1.05, 1.5, 1.85], "Haze")
        point = on(wing)
        if d > 0:
            red_flag(g, point, 1.55, wing.at(1.55, 0.4)[0], 0.13, -1)
        else:
            g.logo(wing, 1.2, 0.2, "CH-95", "Deep blue", 0.4, False)
        y = 0.42 * d
        boom(g, y, 0.15, -1.06, 0.46, 0.03, "Glacier", (-0.7, -0.25))
        # Inverted V bridging the booms: each half rises inward to a shared apex.
        tail = g.wing(
            [
                (0.0, -0.86, 0.2, 0.43, 0.016),
                (0.03, -0.862, 0.2, 0.425, 0.017),
                (0.38, -0.84, 0.23, 0.16, 0.02),
                (0.44, -0.84, 0.23, 0.115, 0.02),
            ],
            "Glacier",
            d,
            "Inverted V tail",
            "Deep blue",
        )
        tail.seams(0.7, [0.03, 0.2, 0.38], "Sterling", "Haze")
        tail.stripe(0.03, 0.38, 0.72, 0.98, "Haze", gap=0.0026, name="Ruddervator")
        tail.stripe(0.03, 0.38, 0.0, 0.06, "Deep blue", gap=0.0024)
        label(g, on(tail), 0.22, -0.95, 0.1, "CH-95", d, "Deep blue", up=-1)
    saddle(g, 0.34, 0.36, 0.18, 0.1, 0.054, "Glacier", "Sterling")
    side_label(g, body, 0.6, 0.18, 0.3, "CASC  RAINBOW", "Deep blue")
    pusher(g, -0.66, 0.08, 0.26, 3, "Dusk")
    antenna(g, 0.15, 0, 0.18, 0.05)
    antenna(g, -0.2, 0, 0.17, 0.045)
    radome = g.body(
        [(-0.2, 0.01, 0.01, -0.1), (-0.15, 0.06, 0.03, -0.1), (0.1, 0.075, 0.045, -0.1), (0.24, 0.06, 0.035, -0.1), (0.28, 0.01, 0.01, -0.1)],
        "Haze",
        "SAR radome",
        sides=32,
    )
    radome.band(0.0, 0.005, "Sterling")
    g.globe(0.72, -0.18, 0.95, "Glacier", stem=0.14)
    wheels(g, 0.82, 0.08, 0.27, -0.37, 0.9)


def wingloong2(g):
    body = g.body(
        [
            (-1.12, 0.042, 0.046, 0.03),
            (-1.07, 0.062, 0.066, 0.03),
            (-0.9, 0.08, 0.084, 0.024),
            (-0.6, 0.1, 0.1, 0.015),
            (-0.2, 0.11, 0.106, 0.006),
            (0.25, 0.108, 0.106, 0.002),
            (0.5, 0.116, 0.13, 0.02),
            (0.72, 0.128, 0.165, 0.045),
            (0.88, 0.126, 0.16, 0.044),
            (1.0, 0.106, 0.126, 0.03),
            (1.1, 0.07, 0.08, 0.016),
            (1.16, 0.03, 0.035, 0.008),
            (1.175, 0.006, 0.008, 0.006),
        ],
        "Ghost grey",
        "Wing Loong shell",
        5,
        56,
        exponent=1.02,
    )
    for x in (-0.95, -0.7, -0.42, -0.12, 0.3, 0.55, 0.98):
        body.band(x, 0.0045, "Flint")
    body.hatch(-0.4, -0.2, 1.13, 2.01, "Mist", "Flint")
    body.hatch(0.32, 0.48, 1.04, 2.1, "Ghost grey", "Flint")
    body.panel("Satcom radome", 0.6, 0.95, 1.12, 2.02, "Haze")
    body.band(1.08, 0.008, "Mist")
    for d, a in [(1, 0), (-1, pi)]:
        body.hatch(-0.62, -0.48, a - 0.39, a + 0.39, "Mist", "Flint")
        body.hatch(0.3, 0.44, a - 0.45, a + 0.26, "Ghost grey", "Flint")
        body.panel("Recess", -1.06, -0.96, a - 0.37, a + 0.31, "Charcoal")
        for k in range(5):
            p = -1.05 + k * 0.018
            body.panel("Exhaust rib", p, p + 0.007, a - 0.35, a + 0.3, "Mist", 0.003)
        wing = g.wing(
            [
                (0.05, 0.27, 0.38, 0.03, 0.045),
                (0.2, 0.262, 0.36, 0.03, 0.043),
                (0.7, 0.225, 0.3, 0.05, 0.034),
                (1.4, 0.17, 0.22, 0.08, 0.025),
                (1.95, 0.125, 0.16, 0.1, 0.018),
                (2.08, 0.115, 0.145, 0.105, 0.016),
                (2.1, 0.112, 0.14, 0.106, 0.015),
            ],
            "Ghost grey",
            d,
            "Tapered wing",
            "Flint",
        )
        wing_paint(g, wing, [0.2, 0.55, 0.95, 1.4, 1.8], "Haze")
        wing.seams(0.739, [0.2, 0.55, 0.95, 1.4, 1.8], "Flint", "Ghost grey", -1)
        if d > 0:
            red_flag(g, on(wing), 1.5, wing.at(1.5, 0.4)[0], 0.12, -1)
        else:
            g.logo(wing, 1.3, 0.3, "WING LOONG II", "Dusk", 0.42, False)
        # Upturned winglet.
        x0 = wing.at(2.1, 0)[0]
        winglet = g.wing(
            [
                (0.08, x0 + 0.005, 0.14, d * 2.1, 0.013),
                (0.13, x0 - 0.03, 0.12, d * 2.115, 0.012),
                (0.27, x0 - 0.08, 0.075, d * 2.14, 0.008),
                (0.285, x0 - 0.095, 0.05, d * 2.142, 0.005),
            ],
            "Ghost grey",
            1,
            "Winglet",
            "Flint",
            vertical=True,
        )
        winglet.stripe(0.24, 0.255, 0.05, 0.95, "Vermilion", d, 0.003)
        tail = g.wing(
            [
                (0.03, -0.66, 0.3, 0.04, 0.02),
                (0.12, -0.72, 0.27, 0.12, 0.019),
                (0.36, -0.88, 0.18, 0.37, 0.012),
                (0.39, -0.9, 0.165, 0.395, 0.009),
            ],
            "Ghost grey",
            d,
            "V tail",
            "Flint",
        )
        tail.seams(0.694, [0.08, 0.36], "Flint", "Haze")
        tail.stripe(0.33, 0.36, 0.05, 0.97, "Mist")
        for j in range(3):
            t = 0.24 + j * 0.013
            tail.stripe(t, t + 0.005, 0.26, 0.47, "Dusk")
        label(g, on(tail), 0.22, -0.82, 0.08, "WL-II", d, "Dusk", up=1)
    ventral = g.wing(
        [(0, -0.72, 0.26, 0, 0.017), (0.19, -0.9, 0.15, 0, 0.012), (0.25, -0.95, 0.1, 0, 0.007)],
        "Mist",
        -1,
        "Ventral fin",
        "Flint",
        True,
    )
    ventral.stripe(0.2, 0.215, 0.08, 0.92, "Haze")
    side_label(g, body, -0.5, 0.0, 0.34, "WING LOONG II", "Dusk")
    pusher(g, -1.15, 0.03, 0.3, 3, "Dusk")
    scoop = g.body(
        [(-0.55, 0.005, 0.005, 0.1), (-0.5, 0.03, 0.02, 0.1), (-0.3, 0.04, 0.03, 0.1), (-0.22, 0.035, 0.028, 0.1), (-0.2, 0.025, 0.02, 0.1)],
        "Mist",
        "Intake scoop",
        sides=24,
    )
    scoop.band(-0.25, 0.005, "Flint")
    g.tube("Intake mouth", (-0.205, 0, 0.1), (-0.195, 0, 0.1), 0.022, "Carbon", n=24)
    antenna(g, 0.2, 0, 0.1, 0.06)
    antenna(g, -0.6, 0, 0.11, 0.05)
    g.globe(0.85, -0.185, 1.05, "Haze", stem=0.14)
    wheels(g, 0.8, -0.05, 0.3, -0.42, 1.0)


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
    "tb2": ("Bayraktar-TB2", tb2),
    "mohajer6": ("Mohajer-6", mohajer6),
    "ch95": ("CH-95", ch95),
    "wingloong2": ("Wing-Loong-II", wingloong2),
    "hermes900": ("Hermes-900", hermes900),
}
