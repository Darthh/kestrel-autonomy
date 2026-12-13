"""Kestrel gallery sculptures: loiter group. Unarmed exteriors in arbitrary Blender units.

Six loitering drones drawn from public photos as plain display shells. Noses are
fairings or camera windows only; nothing inside the skin is modelled.
"""

from math import asin, copysign, cos, pi, radians, sin

from mathutils import Matrix

from exhibit_cameras import lens
from fleet_geometry import lerp, sample

PALETTE = {
    "Lancet grey": "a9ada2",
    "Lancet panel": "b6b9af",
    "Lancet seam": "7a7f74",
    "Switchblade drab": "777b6b",
    "Switchblade panel": "83877a",
    "Switchblade seam": "55594c",
    "Helsing graphite": "3c4146",
    "Helsing panel": "474c52",
    "Helsing seam": "272b30",
    "Warmate olive": "5d6449",
    "Warmate panel": "686f53",
    "Warmate seam": "41472f",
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
}
WHITE, RED, BLUE, NAVY, GOLD, BLACK = (
    "Loiter flag " + c for c in ("white", "red", "blue", "navy", "gold", "black")
)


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


def lancet(g):
    """ZALA Lancet-3: round tube with two tandem cruciform wing sets and a tail pusher."""
    grey, panel, seam = "Lancet grey", "Lancet panel", "Lancet seam"
    shell = g.body(
        [
            (-1.37, 0.06, 0.06, 0),
            (-1.31, 0.092, 0.092, 0),
            (-1.18, 0.128, 0.128, 0),
            (-0.95, 0.146, 0.146, 0),
            (0.70, 0.15, 0.15, 0),
            (1.08, 0.147, 0.147, 0),
            (1.30, 0.128, 0.127, 0),
            (1.43, 0.094, 0.093, 0),
            (1.49, 0.05, 0.05, 0),
            (1.505, 0.012, 0.012, 0),
        ],
        grey,
        "Lancet fuselage",
        steps=5,
        sides=56,
    )
    shell.band(1.44, 0.13, "Charcoal", 0.0012, "Sensor fairing")
    shell.band(1.372, 0.008, seam, 0.0026)
    lens(g, (1.478, 0, 0), 0.046, "Trim", "Lens blue")
    seams(shell, (1.08, 0.64, 0.05, -0.36, -0.98, -1.2), seam)
    for a in (pi / 2, -pi / 2):
        shell.hatch(0.70, 0.98, a - 0.3, a + 0.3, panel, seam)
        shell.hatch(-0.30, 0.0, a - 0.3, a + 0.3, panel, seam)
    for a in (0, pi):
        shell.hatch(0.72, 1.0, a - 0.24, a + 0.24, panel, seam)
        for j in range(3):
            shell.panel("Vent", -0.16 + 0.035 * j, -0.145 + 0.035 * j, a - 0.14, a + 0.14, "Charcoal", 0.002)
    front = [(0.12, 0.42, 0.25, 0, 0.022), (0.84, 0.40, 0.235, 0, 0.017), (0.90, 0.385, 0.2, 0, 0.012)]
    rear = [(0.12, -0.84, 0.30, 0, 0.024), (0.90, -0.86, 0.275, 0, 0.018), (0.96, -0.875, 0.235, 0, 0.012)]
    for a in (pi / 4, 3 * pi / 4, -pi / 4, -3 * pi / 4):

        def wings():
            w = surface(g, front, grey, seam, panel, name="Forward cruciform wing")
            w.stripe(0.70, 0.73, 0.06, 0.9, seam, 1, 0.0024)
            surface(g, rear, grey, seam, panel, flap=0.7, name="Aft cruciform wing")
            for x, c in ((0.42, 0.25), (-0.84, 0.30)):
                g.box("Root fillet", (x - c * 0.48, 0.155, 0), (c * 0.86, 0.03, 0.036), seam, 0.012)

        roll(g, a, wings)
    pusher(g, -1.33, 0, 0.3, 0.078, "Charcoal")
    g.box("Datalink blade", (-0.52, 0, 0.19), (0.085, 0.012, 0.08), "Charcoal", 0.005)
    g.tube("GNSS puck", (0.3, 0, 0.14), (0.3, 0, 0.162), 0.038, "Charcoal", n=24)
    g.box("Belly skid", (-0.1, 0, -0.152), (0.42, 0.03, 0.02), seam, 0.008)
    for d in (1, -1):
        label(g, shell, "ZALA", 0.2, 0.32, d, "Charcoal")
        flank(shell, -0.58, d, 0.15, 0.1, [WHITE, BLUE, RED])


def switchblade600(g):
    """AeroVironment Switchblade 600: tube body, scissor wings above and below, tail pusher."""
    drab, panel, seam = "Switchblade drab", "Switchblade panel", "Switchblade seam"
    shell = g.body(
        [
            (-1.25, 0.065, 0.065, 0),
            (-1.19, 0.11, 0.11, 0),
            (-1.06, 0.145, 0.145, 0),
            (-0.9, 0.15, 0.15, 0),
            (0.95, 0.15, 0.15, 0),
            (1.13, 0.142, 0.142, 0),
            (1.24, 0.115, 0.115, 0),
            (1.30, 0.07, 0.07, 0),
            (1.32, 0.015, 0.015, 0),
        ],
        drab,
        "Switchblade fuselage",
        steps=5,
        sides=56,
    )
    shell.band(1.22, 0.2, "Charcoal", 0.0012, "Sensor fairing")
    lens(g, (1.275, 0, -0.03), 0.062, "Trim", "Lens blue", (1, 0, -0.35))
    seams(shell, (1.11, 0.78, 0.3, -0.25, -0.585, -1.02), seam)
    for a in (0, pi):
        shell.hatch(0.36, 0.72, a - 0.33, a + 0.33, panel, seam)
        shell.hatch(-0.56, -0.3, a - 0.3, a + 0.3, panel, seam)
        for j in range(4):
            shell.panel("Vent", -0.97 + 0.03 * j, -0.955 + 0.03 * j, a - 0.18, a + 0.18, "Charcoal", 0.002)
    shell.hatch(-0.2, 0.25, pi / 2 - 0.3, pi / 2 + 0.3, panel, seam)
    # Deployed scissor wings on dorsal and ventral pivots, as they unfold from the tube.
    for z, x, span, name in ((0.168, 0.68, 1.0, "Forward wing"), (-0.168, -0.78, 0.9, "Aft wing")):
        d = 1 if z > 0 else -1
        g.tube("Wing pivot", (x - 0.085, 0, 0.12 * d), (x - 0.085, 0, z), 0.07, seam, n=32)
        g.tube("Pivot cap", (x - 0.085, 0, z), (x - 0.085, 0, z + 0.012 * d), 0.04, "Charcoal", n=24)
        for sign in (1, -1):
            surface(
                g,
                [(0.0, x, 0.17, z, 0.017), (span - 0.04, x, 0.16, z, 0.015), (span, x - 0.01, 0.13, z, 0.01)],
                drab,
                seam,
                panel,
                sign,
                0.72 if z < 0 else None,
                name,
            )
    surface(
        g,
        [(0.12, -0.86, 0.3, 0, 0.016), (0.36, -1.0, 0.17, 0, 0.012), (0.38, -1.01, 0.14, 0, 0.008)],
        drab,
        seam,
        panel,
        -1,
        name="Ventral fin",
        vertical=True,
    )
    pusher(g, -1.24, 0, 0.28, 0.075, "Charcoal")
    g.box("Datalink blade", (0.05, 0, 0.19), (0.08, 0.012, 0.075), "Charcoal", 0.005)
    for d in (1, -1):
        label(g, shell, "SWITCHBLADE 600", 0.5, 0.05, d, "Charcoal", 0.16)
        us_flag(shell, -0.69, d, 0.16, 0.09)


def hx2(g):
    """Helsing HX-2: squared electric body, large forward X wing, four pulling rotors on the aft X."""
    dark, panel, seam = "Helsing graphite", "Helsing panel", "Helsing seam"
    shell = g.body(
        [
            (-1.19, 0.07, 0.065, 0),
            (-1.10, 0.105, 0.10, 0),
            (-0.95, 0.12, 0.115, 0),
            (0.85, 0.12, 0.115, 0),
            (1.05, 0.115, 0.11, 0),
            (1.16, 0.095, 0.09, 0),
            (1.20, 0.06, 0.056, 0),
        ],
        dark,
        "HX-2 fuselage",
        steps=5,
        sides=56,
        exponent=0.6,
    )
    lens(g, (1.19, 0, 0.022), 0.024, "Trim", "Lens blue")
    lens(g, (1.19, 0, -0.024), 0.017, "Trim", "Jade glass")
    seams(shell, (1.04, 0.62, -0.05, -0.7, -1.02), seam)
    for a in (0, pi / 2, pi, -pi / 2):
        shell.hatch(0.66, 1.0, a - 0.3, a + 0.3, panel, seam)
        shell.hatch(-0.66, -0.1, a - 0.3, a + 0.3, panel, seam)
    big = [(0.08, 0.62, 0.62, 0, 0.026), (0.3, 0.49, 0.49, 0, 0.022), (0.8, 0.22, 0.24, 0, 0.014),
           (0.83, 0.2, 0.2, 0, 0.01)]
    small = [(0.07, -0.68, 0.36, 0, 0.022), (0.40, -0.79, 0.24, 0, 0.016), (0.43, -0.80, 0.21, 0, 0.012)]
    angles = (pi / 4, 3 * pi / 4, -3 * pi / 4, -pi / 4)
    for a in angles:

        def wings():
            w = surface(g, big, dark, seam, panel, flap=0.74, name="Forward X wing")
            w.stripe(0.66, 0.675, 0.12, 0.62, "Mark", 1, 0.0026, "Tip mark")
            surface(g, small, dark, seam, panel, name="Aft X wing")
            g.body(
                [(-1.04, 0.014, 0.014, 0), (-0.98, 0.034, 0.034, 0), (-0.66, 0.036, 0.036, 0),
                 (-0.62, 0.012, 0.012, 0)],
                seam,
                "Motor pod",
                sides=24,
                y=0.43,
            )
            g.tube("Pod ring", (-0.70, 0.43, 0), (-0.712, 0.43, 0), 0.038, "Bolt", n=24)

        roll(g, a, wings)
    for i, a in enumerate(angles):
        g.prop((-0.615, 0.43 * cos(a), 0.43 * sin(a)), 0.15, "X", (-1) ** i, blades=2, style="quad", offset=a)
    for d in (1, -1):
        label(g, shell, "HX-2", 0.22, 0.32, d, "Mark")
        label(g, shell, "HELSING", 0.2, -0.38, d, "Fog")
        flank(shell, -0.82, d, 0.13, 0.08, [BLACK, RED, GOLD])


def warmate(g):
    """WB Electronics Warmate: slim tube, high folding wing, V-tail and tail pusher."""
    olive, panel, seam = "Warmate olive", "Warmate panel", "Warmate seam"
    shell = g.body(
        [
            (-1.12, 0.05, 0.05, 0),
            (-1.06, 0.08, 0.08, 0),
            (-0.92, 0.115, 0.115, 0),
            (-0.6, 0.125, 0.125, 0),
            (0.75, 0.125, 0.125, 0),
            (0.98, 0.118, 0.116, 0),
            (1.10, 0.09, 0.088, 0),
            (1.16, 0.045, 0.045, 0),
            (1.175, 0.01, 0.01, 0),
        ],
        olive,
        "Warmate fuselage",
        steps=5,
        sides=56,
    )
    shell.band(1.1, 0.15, "Charcoal", 0.0012, "Nose cap")
    lens(g, (1.165, 0, 0), 0.03, "Trim", "Lens blue")
    seams(shell, (0.98, 0.55, -0.12, -0.55, -0.9), seam)
    for a in (0, pi):
        shell.hatch(0.6, 0.92, a - 0.32, a + 0.32, panel, seam)
        shell.hatch(-0.5, -0.2, a - 0.3, a + 0.3, panel, seam)
    shell.hatch(-0.5, -0.2, pi / 2 - 0.3, pi / 2 + 0.3, panel, seam)
    g.body(
        [(-0.1, 0.02, 0.01, 0.12), (0.0, 0.07, 0.035, 0.125), (0.34, 0.07, 0.035, 0.125),
         (0.44, 0.02, 0.01, 0.12)],
        olive,
        "Wing saddle",
        sides=32,
    )
    g.tube("Wing pivot", (0.17, 0, 0.15), (0.17, 0, 0.17), 0.045, "Charcoal", n=24)
    rows = [(0.0, 0.32, 0.25, 0.15, 0.02), (0.25, 0.30, 0.23, 0.152, 0.019), (1.62, 0.12, 0.14, 0.2, 0.012),
            (1.66, 0.1, 0.11, 0.202, 0.008)]
    for d in (1, -1):
        w = surface(g, rows, olive, seam, panel, d, 0.74, "Folding wing")
        w.stripe(1.5, 1.54, 0.08, 0.9, seam, 1, 0.0024)
    tail = [(0.08, -0.80, 0.22, 0, 0.018), (0.48, -0.93, 0.13, 0, 0.012), (0.5, -0.94, 0.11, 0, 0.008)]
    for a in (radians(35), pi - radians(35)):

        def vee():
            f = surface(g, tail, olive, seam, panel, flap=0.7, name="V-tail")
            # Polish checkerboard on the fin.
            for i, j in ((0, 0), (1, 1), (0, 1), (1, 0)):
                paint = RED if (i + j) % 2 else WHITE
                for face in (1, -1):
                    f.stripe(0.28 + 0.05 * i, 0.33 + 0.05 * i, 0.22 + 0.16 * j, 0.38 + 0.16 * j, paint, face,
                             0.0026)

        roll(g, a, vee)
    pusher(g, -1.12, 0, 0.27, 0.06, "Charcoal")
    g.globe(0.8, -0.19, 0.75, olive)
    g.box("Datalink blade", (-0.3, 0, 0.165), (0.07, 0.01, 0.07), "Charcoal", 0.004)
    for d in (1, -1):
        label(g, shell, "WARMATE", 0.3, 0.38, d, "Charcoal")
        flank(shell, -0.72, d, 0.12, 0.08, [WHITE, RED])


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
    "lancet": ("ZALA-Lancet", lancet),
    "switchblade600": ("Switchblade-600", switchblade600),
    "hx2": ("Helsing-HX-2", hx2),
    "warmate": ("Warmate", warmate),
    "hornet": ("Hornet", hornet),
    "harop": ("IAI-Harop", harop),
}
