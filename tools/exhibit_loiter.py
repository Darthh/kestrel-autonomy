"""Kestrel gallery sculptures: loiter group. Unarmed exteriors in arbitrary Blender units.

Two loitering drones drawn from public photos as plain display shells. Noses are
fairings or camera windows only; nothing inside the skin is modelled.
"""

from math import asin, copysign, pi

from mathutils import Matrix, Vector

from fleet_geometry import lerp, sample

PALETTE = {
    "Foam grey": "c3c6c1",
    "Foam panel": "cfd1cc",
    "Foam seam": "979b96",
    "Harop drab": "9a9b86",
    "Harop panel": "a6a793",
    "Harop seam": "6f705c",
    "Loiter flag white": "eceeec",
    "Loiter flag red": "c0352f",
    "Loiter flag blue": "1f4a96",
    "Loiter flag navy": "263b6a",
    "Loiter flag gold": "f0c43a",
    "Loiter flag black": "1a1c1f",
    "Eclipse": "21242b",
    "Polar": "475b77",
    "Jade glass": "1d645f",
    "Iris": "162036",
    "Lens blue": "336b93",
}
WHITE, RED, BLUE, NAVY, GOLD, BLACK = (
    "Loiter flag " + c for c in ("white", "red", "blue", "navy", "gold", "black")
)


def lens(g, center, radius, trim, glass, axis=(1, 0, 0)):
    """Paint a small optical highlight with concentric layers of colored glass."""
    o, n = Vector(center), Vector(axis).normalized()

    def at(depth):
        return o + n * (radius * depth)

    for i, (w, ink) in enumerate(
        [(1, trim), (0.871, "Sole"), (0.676, "Eclipse"), (0.538, glass), (0.362, "Iris")]
    ):
        g.tube("Bezel" if i < 2 else "Lens", at(i * 0.04 - 0.02), at(i * 0.04 + 0.025), radius * w, ink, n=28)
    g.torus("Specular rim", at(0.128), n, radius * 0.539, radius * 0.023, "Polar", 28, 6)
    g.ball("Catchlight", at(0.18) + Vector((0, 0.13, 0.22)) * radius, (radius * 0.076,) * 3, "Frost", 10, 6)


def roll(g, angle, build):
    """Build a surface on the port side of the body axis, then roll it about X."""
    start = len(g.parts)
    build()
    turn = Matrix.Rotation(angle, 4, "X")
    for obj in g.parts[start:]:
        obj.data.transform(turn)


def surface(g, rows, paint, seam, lead, sign=1, flap=None, name="Wing", vertical=False):
    """A flying surface with painted leading edge and an outlined control surface."""
    w = g.wing(rows, paint, sign, name, seam, vertical=vertical)
    a, b = rows[0][0], rows[-1][0]
    for face in (1, -1):
        w.stripe(a, b, 0, 0.05, lead, face, name="Leading edge")
        if flap:
            w.seams(flap, [lerp(a, b, 0.3), b - 0.06], seam, paint, face)
    y0, y1 = lerp(a, b, 0.36), lerp(a, b, 0.62)
    w.stripe(y0, y1, 0.17, 0.5, seam, 1, 0.0022, "Access panel")
    w.stripe(y0 + 0.008, y1 - 0.008, 0.19, 0.48, lead, 1, 0.0032, "Access panel")
    return w


def rise(shell, x, v):
    """Angle on the flank that sits a height v above the body's centre line."""
    t = min(1, abs(v) / sample(shell.rows, x)[1]) ** (1 / shell.exponent)
    return copysign(asin(t), v)


def flank(shell, x, side, width, height, stripes, gap=0.0036):
    """Horizontal stripes painted on the body flank, listed top to bottom."""
    k, mid = len(stripes), 0 if side > 0 else pi
    for i, paint in enumerate(stripes):
        top = height / 2 - i * height / k
        a0, a1 = sorted((mid + side * rise(shell, x, top), mid + side * rise(shell, x, top - height / k)))
        shell.panel("Flag", x - width / 2, x + width / 2, a0, a1, paint, gap)


def us_flag(shell, x, side, width, height):
    flank(shell, x, side, width, height, [RED, WHITE] * 3 + [RED])
    mid, top = (0 if side > 0 else pi), height / 2
    a0, a1 = sorted((mid + side * rise(shell, x, top), mid + side * rise(shell, x, top - 4 * height / 7)))
    shell.panel("Flag canton", x + width / 2 - 0.42 * width, x + width / 2, a0, a1, NAVY, 0.0046)


def label(g, shell, text, width, x, side, paint, a=0.0, gap=0.0045):
    """Lettering on the body flank that reads nose-first on both sides."""
    if side > 0:
        g.lettering(text, width, lambda u, v: shell.point(x - u, a + rise(shell, x, v), gap), paint)
    else:
        g.lettering(text, width, lambda u, v: shell.point(x + u, pi - a - rise(shell, x, v), gap), paint)


def seams(shell, xs, paint, width=0.005):
    for x in xs:
        shell.band(x, width, paint, 0.0012, "Panel joint")


def pusher(g, x, z, radius, collar, paint, blades=2):
    g.tube("Aft collar", (x + 0.06, 0, z), (x - 0.02, 0, z), collar, "Trim", collar * 0.82, 32)
    g.tube("Motor ring", (x - 0.02, 0, z), (x - 0.045, 0, z), collar * 0.8, "Bolt", collar * 0.6, 32)
    g.prop((x - 0.075, 0, z), radius, "X", 1, blades=blades, offset=0.63)
    g.ball("Spinner", (x - 0.1, 0, z), (0.045, collar * 0.45, collar * 0.45), paint)


def hornet(g):
    """Hornet: moulded foam pod-and-boom airframe, high wing, pylon pusher, conventional tail."""
    foam, panel, seam = "Foam grey", "Foam panel", "Foam seam"
    shell = g.body(
        [
            (-1.16, 0.022, 0.024, 0.06),
            (-0.70, 0.028, 0.03, 0.055),
            (-0.30, 0.045, 0.05, 0.04),
            (0.05, 0.11, 0.12, 0.02),
            (0.55, 0.14, 0.15, 0.0),
            (0.95, 0.13, 0.135, -0.01),
            (1.12, 0.10, 0.10, -0.015),
            (1.20, 0.05, 0.05, -0.02),
            (1.22, 0.01, 0.01, -0.02),
        ],
        foam,
        "Hornet fuselage",
        steps=5,
        sides=48,
        exponent=0.85,
    )
    lens(g, (1.205, 0, -0.02), 0.03, "Trim", "Lens blue")
    lens(g, (0.95, 0, -0.14), 0.03, "Trim", "Lens blue", (0, 0, -1))
    seams(shell, (1.0, 0.7, 0.18, -0.25), seam)
    shell.hatch(0.62, 0.95, pi / 2 - 0.45, pi / 2 + 0.45, panel, seam)
    for a in (0, pi):
        shell.hatch(0.3, 0.62, a - 0.3, a + 0.3, panel, seam)
    rows = [(0.0, 0.52, 0.34, 0.15, 0.03), (0.3, 0.52, 0.34, 0.155, 0.03), (1.75, 0.45, 0.22, 0.21, 0.018),
            (1.85, 0.44, 0.17, 0.215, 0.012)]
    for d in (1, -1):
        w = surface(g, rows, foam, seam, panel, d, 0.72, "High wing")
        w.stripe(0.25, 0.28, 0.06, 0.95, seam, 1, 0.0024)
        w.stripe(1.55, 1.75, 0.3, 0.6, seam, 1, 0.0024, "Wing grip")
        stab = [(0.0, -0.88, 0.22, 0.06, 0.012), (0.45, -0.95, 0.15, 0.06, 0.01), (0.48, -0.96, 0.12, 0.06, 0.007)]
        surface(g, stab, foam, seam, panel, d, 0.68, "Tailplane")
    surface(
        g,
        [(0.04, -0.84, 0.28, 0, 0.012), (0.36, -1.0, 0.16, 0, 0.009), (0.38, -1.01, 0.13, 0, 0.007)],
        "Carbon",
        "Charcoal",
        "Trim",
        flap=0.7,
        name="Carbon fin",
        vertical=True,
    )
    g.box("Motor pylon", (0.06, 0, 0.25), (0.2, 0.03, 0.16), foam, 0.012)
    g.body(
        [(-0.07, 0.03, 0.03, 0.32), (0.0, 0.045, 0.045, 0.32), (0.16, 0.04, 0.04, 0.32), (0.2, 0.012, 0.012, 0.32)],
        "Charcoal",
        "Motor nacelle",
        sides=28,
    )
    g.prop((-0.1, 0, 0.32), 0.22, "X", 1, blades=2, offset=0.63)
    g.ball("Spinner", (-0.12, 0, 0.32), (0.035, 0.022, 0.022), "Charcoal")
    g.box("Datalink blade", (0.85, 0, 0.16), (0.06, 0.01, 0.06), "Charcoal", 0.004)
    for d in (1, -1):
        us_flag(shell, 0.42, d, 0.15, 0.085)


def harop(g):
    """IAI Harop: canard delta with tall wingtip fins, chin sensor ball and tail pusher."""
    drab, panel, seam = "Harop drab", "Harop panel", "Harop seam"
    shell = g.body(
        [
            (-1.30, 0.05, 0.05, 0.01),
            (-1.22, 0.09, 0.085, 0.01),
            (-1.0, 0.13, 0.12, 0.0),
            (-0.4, 0.15, 0.145, 0.0),
            (0.6, 0.15, 0.15, 0.0),
            (1.05, 0.135, 0.135, -0.01),
            (1.30, 0.095, 0.09, -0.025),
            (1.42, 0.05, 0.045, -0.035),
            (1.47, 0.01, 0.01, -0.04),
        ],
        drab,
        "Harop fuselage",
        steps=5,
        sides=56,
        exponent=0.9,
    )
    g.body(
        [(-1.05, 0.03, 0.02, 0.1), (-0.5, 0.09, 0.06, 0.14), (0.45, 0.085, 0.06, 0.14), (0.72, 0.02, 0.01, 0.13)],
        drab,
        "Dorsal spine",
        sides=40,
    )
    shell.band(1.4, 0.15, "Charcoal", 0.0012, "Nose cap")
    seams(shell, (1.2, 0.82, 0.3, -0.35, -0.9), seam)
    for a in (0, pi):
        shell.hatch(0.45, 0.78, a - 0.3, a + 0.3, panel, seam)
        shell.hatch(-0.3, 0.2, a - 0.25, a + 0.25, panel, seam)
    g.globe(1.02, -0.2, 1.0)
    for d in (1, -1):
        surface(
            g,
            [(0.1, 1.0, 0.25, 0.02, 0.016), (0.42, 0.86, 0.12, 0.02, 0.01), (0.44, 0.85, 0.1, 0.02, 0.007)],
            drab,
            seam,
            panel,
            d,
            0.66,
            "Canard",
        )
        w = surface(
            g,
            [(0.1, 0.4, 1.6, -0.02, 0.05), (0.16, 0.18, 1.39, -0.02, 0.046), (0.3, -0.27, 0.95, -0.02, 0.04), (1.55, -0.92, 0.38, -0.02, 0.022),
             (1.6, -0.95, 0.35, -0.02, 0.016)],
            drab,
            seam,
            panel,
            d,
            0.76,
            "Main wing",
        )
        w.stripe(0.3, 0.312, 0.06, 0.95, seam, 1, 0.0024)
        w.stripe(0.95, 0.962, 0.08, 0.95, seam, 1, 0.0024)
        fin = surface(
            g,
            [(-0.24, -0.98, 0.22, 1.6 * d, 0.012), (-0.02, -0.86, 0.42, 1.6 * d, 0.018),
             (0.04, -0.86, 0.43, 1.6 * d, 0.018), (0.36, -1.08, 0.24, 1.6 * d, 0.013),
             (0.40, -1.11, 0.2, 1.6 * d, 0.009)],
            drab,
            seam,
            panel,
            1,
            0.7,
            "Tip fin",
            True,
        )
        for face in (1, -1):
            fin.stripe(0.1, 0.3, 0.22, 0.64, WHITE, face, 0.0024)
            for y0 in (0.12, 0.26):
                fin.stripe(y0, y0 + 0.022, 0.22, 0.64, BLUE, face, 0.0032)
        label(g, shell, "IAI", 0.14, 0.62, d, "Charcoal")
        g.ball("Tip light", (-0.88, 1.6 * d, -0.02), (0.03, 0.012, 0.012), "Red" if d > 0 else "Jade")
    pusher(g, -1.27, 0.01, 0.42, 0.07, "Charcoal")
    g.box("Datalink blade", (-0.75, 0, 0.215), (0.07, 0.012, 0.07), "Charcoal", 0.004)


EXHIBITS = {
    "hornet": ("Hornet", hornet),
    "harop": ("IAI-Harop", harop),
}
