"""Kestrel gallery sculptures: strike group. Unarmed exteriors in arbitrary Blender units.

Shapes follow public photos and descriptions only. Noses are plain fairings or
sensor windows; there are no payloads or internal parts.
"""

from math import copysign, cos, pi, radians, sin, tau

from mathutils import Matrix

from exhibit_wings import cowl
from fleet_geometry import Section, sample
from fleet_models import wheels

PALETTE = {
    "Strike UA blue": "2a5d9f",
    "Strike UA yellow": "e8c33a",
    "Strike plywood": "b98d5a",
    "FP drab": "676c5b",
    "FP drab light": "7b806d",
    "FP seam": "4b5044",
    "Liutyi grey": "b9c0c3",
    "Liutyi seam": "8a959b",
    "Liutyi belly": "9fa9ae",
    "Gerbera foam": "e3e1d6",
    "Gerbera shade": "c9c7bb",
    "Gerbera tape": "8e9396",
    "Molniya olive": "596142",
    "Molniya foam": "d4d5ca",
    "RAM grey": "6c757a",
    "RAM light": "8f989c",
    "RAM seam": "4d565b",
    "Ghost Bat grey": "7c868d",
    "Ghost Bat edge": "5f6970",
    "Ghost Bat panel": "88929a",
    "RAAF blue": "27467c",
    "RAAF red": "b8333a",
}

UA = ("Strike UA blue", "Strike UA yellow")


def fin_flag(fin, z0, z1, u0, u1, faces=(-1, 1), gap=0.004):
    """Blue over yellow on a vertical surface, upper band blue."""
    mid = (z0 + z1) / 2
    for face in faces:
        fin.stripe(mid, z1, u0, u1, UA[0], face, gap)
        fin.stripe(z0, mid, u0, u1, UA[1], face, gap)


def side_flag(body, x0, x1, half, gap=0.0035):
    """Flag on both fuselage sides; angle 0 is port, pi is starboard."""
    for side in (0, pi):
        body.panel("Flag", x0, x1, side, side + half if side == 0 else side - half, UA[0], gap)
        body.panel("Flag", x0, x1, side - half if side == 0 else side + half, side, UA[1], gap)


def side_label(g, body, x, angle, width, text, ink, gap=0.009):
    """Wordmark on both sides; the extra gap keeps long glyph edges above the curved skin."""
    for d in (-1, 1):

        def project(u, v, d=d):
            t = x - d * u
            return body.point(t, (0 if d > 0 else pi) + d * (angle + v / sample(body.rows, t)[1]), gap)

        g.lettering(text, width, project, ink)


def wing_flag(wing, y0, y1, u0, u1, gap=0.003):
    """Flag on the upper skin, blue toward the leading edge."""
    um = (u0 + u1) / 2
    wing.stripe(y0, y1, u0, um, UA[0], 1, gap, "Flag")
    wing.stripe(y0, y1, um, u1, UA[1], 1, gap, "Flag")


def wing_mark(g, wing, y, u, radius, paint, gap, shape=None, name="Wing mark"):
    """A flat fan polygon laid on the upper skin; shape points are in units of radius."""
    x0, c0, *_ = sample(wing.rows, y)
    cx = x0 - c0 * u

    def at(a, b):
        t = y + wing.sign * radius * a
        x, c, *_ = sample(wing.rows, t)
        return wing.at(t, (x - (cx + radius * b)) / c, 1, gap)

    shape = shape or [(sin(k * tau / 36), cos(k * tau / 36)) for k in range(36)]
    n = len(shape)
    g.mesh(name, [at(0, 0)] + [at(a, b) for a, b in shape], [(0, j + 1, (j + 1) % n + 1) for j in range(n)], paint)


def turned(g, angle, build):
    """Build parts, then roll them about the fuselage (X) axis."""
    start = len(g.parts)
    build()
    m = Matrix.Rotation(angle, 4, "X")
    for obj in g.parts[start:]:
        obj.data.transform(m)


class Chined(Section):
    """Fuselage section with sharp side chines, a rounded spine and a flat belly."""

    def __init__(self, g, name, rows, paint, belly=0.6, steps=4, sides=64):
        self.belly = belly
        super().__init__(g, name, rows, paint, steps, sides, 0, 1)

    def point(self, x, a, gap=0):
        r, h, z = sample(self.rows, x)
        c, s = cos(a), sin(a)
        up = s >= 0
        dz = copysign(abs(s) ** (1.9 if up else 2.4), s) * ((h if up else h * self.belly) + gap)
        return (x, self.y + copysign(abs(c) ** 0.7, c) * (r + gap), z + dz)


def plain_wing(wing, breaks, edge, fill, lead):
    """Control-surface seams, a leading-edge mask and a tip band."""
    wing.seams(0.72, breaks, edge, fill)
    for a, b in zip(breaks, breaks[1:]):
        wing.stripe(a, b, 0.0, 0.045, lead, 1, 0.0016)
        wing.stripe(a, b, 0.0, 0.045, lead, -1, 0.0016)
        wing.stripe(a, b, 0.33, 0.336, edge, 1, 0.0022)


# --- Fire Point FP-1: box fuselage, straight high wing, carbon booms, inverted-V tail, pusher.
def fp1(g):
    body = g.body(
        [
            (-0.66, 0.035, 0.035, 0.03),
            (-0.6, 0.075, 0.075, 0.03),
            (-0.48, 0.11, 0.11, 0.025),
            (-0.25, 0.135, 0.13, 0.02),
            (0.35, 0.14, 0.135, 0.015),
            (0.95, 0.135, 0.13, 0.005),
            (1.18, 0.12, 0.112, -0.005),
            (1.3, 0.085, 0.08, -0.015),
            (1.36, 0.035, 0.035, -0.02),
            (1.375, 0.005, 0.005, -0.02),
        ],
        "FP drab",
        "FP-1 shell",
        sides=56,
        exponent=0.42,
    )
    for x in (-0.47, -0.2, 0.62, 0.98, 1.2):
        body.band(x, 0.005, "FP seam")
    body.hatch(0.66, 0.94, pi / 2 - 0.55, pi / 2 + 0.55, "FP drab light", "FP seam")
    body.hatch(-0.18, 0.04, pi / 2 - 0.45, pi / 2 + 0.45, "FP drab light", "FP seam")
    body.band(-0.53, 0.05, "Charcoal", 0.0015, "Engine collar")
    for side in (0, pi):
        for i in range(5):
            x = -0.44 + 0.024 * i
            body.panel("Cooling louvre", x, x + 0.011, side - 0.3, side + 0.3, "Seal", 0.003)
        body.hatch(0.66, 0.94, side - 0.42, side + 0.42, "FP drab light", "FP seam")
        body.panel("Side seam", -0.45, 1.25, side - 0.75 * (1 if side == 0 else -1) - 0.012,
                   side - 0.75 * (1 if side == 0 else -1) + 0.012, "FP seam")
    side_flag(body, 1.0, 1.13, 0.32)
    side_label(g, body, -0.13, 0.02, 0.24, "FP-1", "Mark")
    g.ball("Sensor window", (1.23, 0, -0.1), (0.05, 0.045, 0.022), "Glass", 24, 10)
    g.ball("Window glint", (1.255, 0.012, -0.112), (0.012, 0.01, 0.004), "Frost", 12, 6)
    g.tube("Pitot", (1.3, 0.07, 0.06), (1.48, 0.07, 0.06), 0.005, "Bolt", 0.003, 10)
    g.tube("Antenna", (0.2, 0, 0.14), (0.16, 0, 0.27), 0.007, "Charcoal", 0.004, 10)
    for d in (-1, 1):
        wing = g.wing(
            [
                (0.08, 0.5, 0.44, 0.165, 0.052),
                (0.55, 0.5, 0.44, 0.168, 0.05),
                (1.3, 0.49, 0.42, 0.178, 0.046),
                (1.72, 0.48, 0.4, 0.184, 0.042),
                (1.76, 0.47, 0.38, 0.185, 0.034),
            ],
            "FP drab",
            d,
            "Straight wing",
            "FP seam",
        )
        plain_wing(wing, [0.12, 0.5, 0.95, 1.38, 1.7], "FP seam", "FP drab light", "FP seam")
        wing.stripe(0.6, 0.85, 0.12, 0.3, "FP drab light", 1, 0.0028)
        if d < 0:
            g.logo(wing, 1.12, 0.36, "FIRE POINT", "Mark", 0.5, False)
        else:
            wing_flag(wing, 1.1, 1.3, 0.3, 0.6)
        # Early airframes carried small tip plates.
        plate = g.wing(
            [
                (0.11, 0.53, 0.47, 1.765 * d, 0.014),
                (0.18, 0.5, 0.44, 1.765 * d, 0.014),
                (0.27, 0.43, 0.32, 1.765 * d, 0.01),
            ],
            "FP drab",
            1,
            "Tip plate",
            "FP seam",
            vertical=True,
        )
        plate.stripe(0.11, 0.27, 0.0, 0.05, "FP seam", 1)
        boom = g.body(
            [
                (-1.26, 0.012, 0.012, 0.155),
                (-1.18, 0.026, 0.026, 0.155),
                (-0.2, 0.033, 0.033, 0.15),
                (0.46, 0.04, 0.04, 0.145),
                (0.62, 0.03, 0.03, 0.14),
                (0.68, 0.004, 0.004, 0.14),
            ],
            "Carbon",
            "Carbon boom",
            sides=24,
            y=0.55 * d,
        )
        for x in (0.3, -0.6):
            boom.band(x, 0.012, "Trim", 0.001)
        tail = g.wing(
            [
                (0.15, -0.98, 0.27, 0.55 * d, 0.02),
                (0.3, -1.01, 0.245, 0.34 * d, 0.018),
                (0.53, -1.05, 0.21, 0.01 * d, 0.015),
                (0.545, -1.055, 0.2, 0.0, 0.012),
            ],
            "FP drab",
            1,
            "Inverted-V tail",
            "FP seam",
            vertical=True,
        )
        for face in (-1, 1):
            tail.stripe(0.15, 0.545, 0.7, 0.72, "FP seam", face)
            tail.stripe(0.15, 0.545, 0.725, 0.97, "FP drab light", face, 0.0026)
        fin_flag(tail, 0.24, 0.34, 0.25, 0.55, (d,))
    g.tube("Prop shaft", (-0.64, 0, 0.03), (-0.71, 0, 0.03), 0.03, "Charcoal", 0.026, 20)
    g.prop((-0.72, 0, 0.03), 0.3, "X", 1, blades=2, offset=0.4)
    g.ball("Spinner", (-0.745, 0, 0.03), (0.04, 0.03, 0.03), "Charcoal")


# --- Antonov An-196 Liutyi: slim fuselage, long straight low wing, twin booms and fins, 3-blade pusher.
def liutyi(g):
    body = g.body(
        [
            (-0.86, 0.04, 0.04, 0.05),
            (-0.78, 0.08, 0.085, 0.045),
            (-0.6, 0.12, 0.13, 0.035),
            (-0.2, 0.14, 0.15, 0.03),
            (0.4, 0.145, 0.155, 0.03),
            (0.95, 0.135, 0.14, 0.02),
            (1.3, 0.11, 0.11, 0.005),
            (1.5, 0.07, 0.065, -0.01),
            (1.6, 0.025, 0.022, -0.018),
            (1.62, 0.004, 0.004, -0.02),
        ],
        "Liutyi grey",
        "Liutyi shell",
        exponent=0.75,
    )
    for x in (-0.66, -0.3, 0.05, 0.62, 1.12, 1.42):
        body.band(x, 0.005, "Liutyi seam")
    body.panel("Belly", -0.8, 1.55, 3 * pi / 2 - 0.7, 3 * pi / 2 + 0.7, "Liutyi belly", 0.001)
    body.hatch(0.72, 1.05, pi / 2 - 0.5, pi / 2 + 0.5, "Haze", "Liutyi seam")
    body.hatch(0.15, 0.5, pi / 2 - 0.45, pi / 2 + 0.45, "Haze", "Liutyi seam")
    body.hatch(-0.55, -0.35, pi / 2 - 0.4, pi / 2 + 0.4, "Haze", "Liutyi seam")
    for side in (0, pi):
        for i in range(6):
            x = -0.58 + 0.022 * i
            body.panel("Intake slot", x, x + 0.01, side - 0.22, side + 0.22, "Seal", 0.003)
        body.hatch(0.72, 1.0, side - 0.38, side + 0.38, "Haze", "Liutyi seam")
    side_flag(body, -0.25, -0.1, 0.28)
    side_label(g, body, 0.5, 0.05, 0.34, "LIUTYI", "Dusk")
    g.ball("Sensor window", (1.42, 0, -0.07), (0.06, 0.05, 0.03), "Glass", 24, 10)
    g.ball("Window glint", (1.46, 0.014, -0.085), (0.014, 0.01, 0.005), "Frost", 12, 6)
    g.tube("Antenna", (0.3, 0, 0.18), (0.24, 0, 0.32), 0.008, "Charcoal", 0.004, 10)
    g.tube("Antenna", (-0.1, 0, 0.18), (-0.13, 0, 0.26), 0.006, "Charcoal", 0.004, 10)
    for d in (-1, 1):
        wing = g.wing(
            [
                (0.1, 0.43, 0.43, -0.065, 0.055),
                (0.5, 0.43, 0.42, -0.058, 0.052),
                (1.2, 0.39, 0.32, -0.03, 0.04),
                (1.95, 0.34, 0.23, 0.0, 0.03),
                (2.0, 0.32, 0.19, 0.002, 0.022),
            ],
            "Liutyi grey",
            d,
            "Long wing",
            "Liutyi seam",
        )
        plain_wing(wing, [0.14, 0.5, 0.9, 1.4, 1.92], "Liutyi seam", "Haze", "Liutyi seam")
        if d > 0:
            wing_flag(wing, 1.35, 1.55, 0.25, 0.6)
        else:
            g.logo(wing, 1.2, 0.36, "AN-196", "Dusk", 0.48, False)
        g.ball("Tip light", wing.at(1.99, 0.12, 1, 0), (0.014, 0.012, 0.009), "Red" if d > 0 else "Jade", 16, 8)
        boom = g.body(
            [
                (-1.33, 0.012, 0.012, -0.045),
                (-1.25, 0.03, 0.03, -0.045),
                (0.3, 0.043, 0.043, -0.06),
                (0.56, 0.035, 0.035, -0.06),
                (0.64, 0.004, 0.004, -0.06),
            ],
            "Liutyi grey",
            "Tail boom",
            sides=28,
            y=0.5 * d,
        )
        for x in (0.1, -0.7):
            boom.band(x, 0.005, "Liutyi seam")
        fin = g.wing(
            [
                (-0.04, -0.93, 0.38, 0.5 * d, 0.03),
                (0.08, -1.0, 0.33, 0.5 * d, 0.026),
                (0.3, -1.12, 0.22, 0.5 * d, 0.018),
                (0.34, -1.15, 0.18, 0.5 * d, 0.012),
            ],
            "Liutyi grey",
            1,
            "Twin fin",
            "Liutyi seam",
            vertical=True,
        )
        for face in (-1, 1):
            fin.stripe(0.0, 0.33, 0.72, 0.735, "Liutyi seam", face)
            fin.stripe(0.0, 0.33, 0.74, 0.97, "Haze", face, 0.0026)
        fin_flag(fin, 0.16, 0.27, 0.2, 0.55, (d,))
        stab = g.wing(
            [
                (0.0, -1.03, 0.25, -0.04, 0.022),
                (0.48, -1.04, 0.24, -0.04, 0.02),
                (0.5, -1.045, 0.23, -0.04, 0.016),
            ],
            "Liutyi grey",
            d,
            "Tailplane",
            "Liutyi seam",
        )
        stab.seams(0.7, [0.02, 0.24, 0.47], "Liutyi seam", "Haze")
    g.tube("Prop shaft", (-0.84, 0, 0.05), (-0.9, 0, 0.05), 0.03, "Charcoal", 0.026, 20)
    g.prop((-0.91, 0, 0.05), 0.33, "X", 1, blades=3, offset=0.3)
    g.ball("Spinner", (-0.94, 0, 0.05), (0.05, 0.034, 0.034), "Pewter")
    wheels(g, 1.0, 0.18, 0.32, -0.42, 1.1)


# --- Gerbera: a cheap foam-and-plywood decoy shaped like a smaller cropped delta, pusher prop.
def gerbera(g):
    body = g.body(
        [
            (-0.86, 0.05, 0.045, 0.0),
            (-0.8, 0.085, 0.075, 0.0),
            (-0.4, 0.1, 0.085, 0.005),
            (0.6, 0.1, 0.085, 0.005),
            (0.85, 0.085, 0.07, 0.0),
            (0.98, 0.05, 0.045, -0.005),
            (1.03, 0.008, 0.008, -0.01),
        ],
        "Gerbera foam",
        "Foam fuselage",
        sides=48,
        exponent=0.5,
    )
    body.panel("Plywood lid", -0.45, 0.55, pi / 2 - 0.55, pi / 2 + 0.55, "Strike plywood", 0.002)
    for x in (-0.45, -0.05, 0.3, 0.55):
        body.band(x, 0.03, "Gerbera tape", 0.003, "Tape wrap")
    body.band(-0.78, 0.04, "Charcoal", 0.0015, "Motor mount")
    g.tube("GNSS puck", (0.7, 0, 0.08), (0.7, 0, 0.1), 0.03, "Charcoal", 0.026, 20)
    for d in (-1, 1):
        wing = g.wing(
            [
                (0.08, 0.62, 1.42, 0.0, 0.06),
                (0.3, 0.4, 1.2, 0.0, 0.05),
                (1.1, -0.42, 0.42, 0.0, 0.03),
                (1.18, -0.48, 0.36, 0.0, 0.026),
            ],
            "Gerbera foam",
            d,
            "Foam delta",
            "Gerbera shade",
        )
        for face in (-1, 1):
            wing.stripe(0.1, 1.17, 0.86, 0.99, "Gerbera shade", face, 0.0018, "Elevon")
            wing.stripe(0.1, 1.17, 0.85, 0.858, "Gerbera tape", face, 0.0024, "Hinge tape")
        for y in (0.25, 0.6, 0.95):
            wing.stripe(y, y + 0.045, 0.02, 0.84, "Gerbera tape", 1, 0.0026, "Tape strip")
        if d < 0:
            g.logo(wing, 0.62, 0.2, "214", "Ink", 0.5, False)
        g.ball("Tip light", wing.at(1.17, 0.5, 1, 0), (0.012, 0.01, 0.008), "Red" if d > 0 else "Jade", 12, 6)
        tip = g.wing(
            [
                (-0.1, -0.56, 0.26, 1.18 * d, 0.012),
                (0.0, -0.47, 0.35, 1.18 * d, 0.014),
                (0.17, -0.62, 0.2, 1.18 * d, 0.01),
            ],
            "Gerbera foam",
            1,
            "Tip plate",
            "Gerbera shade",
            vertical=True,
        )
        for face in (-1, 1):
            tip.stripe(-0.1, 0.17, 0.0, 0.06, "Gerbera tape", face)
    g.tube("Prop shaft", (-0.86, 0, 0), (-0.9, 0, 0), 0.025, "Charcoal", 0.02, 20)
    g.prop((-0.91, 0, 0), 0.24, "X", 1, blades=2, offset=1.1)
    g.ball("Spinner", (-0.93, 0, 0), (0.035, 0.025, 0.025), "Charcoal")
    g.ball("Nose cap", (1.0, 0, -0.008), (0.04, 0.035, 0.03), "Gerbera shade")


# --- Molniya-2: tube frame, plywood fin, foam straight wing with two tractor motors, plain nose fairing.
def molniya(g):
    for d in (-1, 1):
        g.tube("Frame tube", (0.5, 0.055 * d, -0.01), (-1.0, 0.055 * d, -0.01), 0.013, "Light alloy", n=16)
        for x in (-0.5, -0.88):
            g.tube("Cable tie", (x + 0.008, 0.055 * d, -0.01), (x - 0.008, 0.055 * d, -0.01), 0.016, "Carbon", n=16)
    g.box("Plywood deck", (0.12, 0, -0.03), (0.72, 0.15, 0.012), "Strike plywood", 0.003)
    for x in (-0.6, -0.3):
        g.box("Plywood rib", (x, 0, -0.01), (0.012, 0.14, 0.04), "Strike plywood", 0.002)
    pod = g.body(
        [
            (-0.32, 0.01, 0.01, 0.03),
            (-0.22, 0.07, 0.05, 0.035),
            (0.1, 0.095, 0.08, 0.045),
            (0.45, 0.09, 0.072, 0.04),
            (0.62, 0.06, 0.05, 0.03),
            (0.69, 0.012, 0.012, 0.025),
        ],
        "Molniya olive",
        "Upper fairing",
        sides=48,
        exponent=0.7,
    )
    pod.band(0.28, 0.006, "Seal")
    pod.hatch(-0.15, 0.05, pi / 2 - 0.5, pi / 2 + 0.5, "Molniya olive", "Seal")
    g.tube("Lens", (0.66, 0, 0.03), (0.7, 0, 0.03), 0.014, "Carbon", n=16)
    g.ball("Camera glass", (0.7, 0, 0.03), (0.006, 0.01, 0.01), "Glass", 12, 6)
    g.tube("Whip antenna", (-0.12, 0, 0.1), (-0.3, 0, 0.3), 0.004, "Carbon", 0.002, 8)
    for d in (-1, 1):
        wing = g.wing(
            [
                (0.03, 0.28, 0.26, 0.135, 0.035),
                (1.0, 0.28, 0.26, 0.14, 0.033),
                (1.03, 0.27, 0.24, 0.14, 0.025),
            ],
            "Molniya foam",
            d,
            "Foam wing",
            "Molniya olive",
        )
        for face in (-1, 1):
            wing.stripe(0.45, 0.98, 0.78, 0.99, "Gerbera shade", face, 0.0018, "Aileron")
            wing.stripe(0.45, 0.98, 0.77, 0.776, "Gerbera tape", face, 0.0024, "Hinge tape")
        for y in (0.15, 0.6):
            wing.stripe(y, y + 0.04, 0.0, 0.98, "Gerbera tape", 1, 0.0026, "Tape strip")
        wing.stripe(0.7, 0.95, 0.15, 0.35, "Molniya olive", 1, 0.0026)
        y = 0.36 * d
        nacelle = g.body(
            [
                (0.08, 0.012, 0.012, 0.135),
                (0.18, 0.03, 0.03, 0.135),
                (0.33, 0.034, 0.034, 0.135),
                (0.37, 0.028, 0.028, 0.135),
            ],
            "Charcoal",
            "Motor pod",
            sides=24,
            y=y,
        )
        nacelle.band(0.3, 0.012, "Bolt", 0.001)
        g.tube("Motor bell", (0.37, y, 0.135), (0.4, y, 0.135), 0.026, "Bolt", 0.022, 20)
        g.prop((0.41, y, 0.135), 0.16, "X", d, blades=2, offset=0.5 * d)
        g.ball("Prop nut", (0.42, y, 0.135), (0.016, 0.01, 0.01), "Steel", 12, 6)
        stab = g.wing(
            [(0.02, -0.78, 0.17, 0.0, 0.02), (0.3, -0.79, 0.15, 0.0, 0.018), (0.32, -0.8, 0.13, 0.0, 0.012)],
            "Molniya foam",
            d,
            "Tailplane",
            "Molniya olive",
        )
        for face in (-1, 1):
            stab.stripe(0.03, 0.3, 0.7, 0.99, "Gerbera shade", face, 0.0018, "Elevator")
    fin = g.wing(
        [(0.0, -0.74, 0.22, 0.0, 0.012), (0.18, -0.82, 0.15, 0.0, 0.01), (0.22, -0.85, 0.11, 0.0, 0.008)],
        "Strike plywood",
        1,
        "Plywood fin",
        "Molniya olive",
        vertical=True,
    )
    for face in (-1, 1):
        fin.stripe(0.0, 0.21, 0.72, 0.99, "Molniya olive", face, 0.002, "Rudder")
    g.box("Tail clamp", (-0.85, 0, -0.01), (0.12, 0.14, 0.03), "Charcoal", 0.006)
    for d in (-1, 1):
        g.lettering("M-2", 0.11, lambda u, v, d=d: (-0.12 - d * u, 0.097 * d, 0.045 + v), "Ink")


# --- RAM-2X: slim round fuselage, X-wing mid set, small X tail, electric pusher. RAM II lineage.
def ram2x(g):
    body = g.body(
        [
            (-0.8, 0.028, 0.028, 0.0),
            (-0.72, 0.055, 0.055, 0.0),
            (-0.5, 0.075, 0.075, 0.0),
            (0.5, 0.078, 0.078, 0.0),
            (0.72, 0.07, 0.07, 0.0),
            (0.86, 0.045, 0.045, 0.0),
            (0.92, 0.012, 0.012, 0.0),
        ],
        "RAM grey",
        "RAM shell",
        sides=48,
    )
    for x in (-0.6, -0.3, 0.42, 0.68):
        body.band(x, 0.005, "RAM seam")
    body.band(0.55, 0.04, "RAM light", 0.0015, "Nose band")
    body.hatch(-0.25, 0.08, pi / 2 - 0.5, pi / 2 + 0.5, "RAM light", "RAM seam")
    body.hatch(-0.25, 0.08, 3 * pi / 2 - 0.5, 3 * pi / 2 + 0.5, "RAM light", "RAM seam")
    side_label(g, body, -0.38, 0.0, 0.2, "RAM-2X", "Mark")
    side_flag(body, 0.3, 0.38, 0.22)
    g.ball("Camera window", (0.86, 0, -0.012), (0.045, 0.034, 0.03), "Glass", 24, 10)
    g.ball("Window glint", (0.89, 0.01, 0.0), (0.01, 0.008, 0.005), "Frost", 12, 6)
    g.tube("Antenna", (-0.1, 0, 0.07), (-0.16, 0, 0.17), 0.006, "Charcoal", 0.003, 10)

    def main_wing(sign):
        w = g.wing(
            [
                (0.05, 0.38, 0.32, 0.0, 0.032),
                (0.5, 0.33, 0.26, 0.0, 0.026),
                (0.9, 0.27, 0.18, 0.0, 0.018),
                (0.93, 0.25, 0.15, 0.0, 0.01),
            ],
            "RAM grey",
            sign,
            "X wing",
            "RAM seam",
        )
        w.seams(0.72, [0.1, 0.5, 0.88], "RAM seam", "RAM light")
        w.stripe(0.1, 0.92, 0.0, 0.05, "RAM seam", 1, 0.0016)
        w.stripe(0.1, 0.92, 0.0, 0.05, "RAM seam", -1, 0.0016)
        w.stripe(0.84, 0.87, 0.05, 0.7, "RAM light", 1, 0.0024)
        if sign > 0:
            wing_flag(w, 0.56, 0.74, 0.15, 0.6)

    def tail_fin(sign):
        f = g.wing(
            [(0.05, -0.49, 0.18, 0.0, 0.014), (0.22, -0.58, 0.11, 0.0, 0.01), (0.24, -0.6, 0.08, 0.0, 0.006)],
            "RAM grey",
            sign,
            "X tail",
            "RAM seam",
        )
        f.stripe(0.06, 0.23, 0.68, 0.98, "RAM light", 1, 0.0022)

    cant = radians(35)
    for sign, angle in [(1, cant), (1, -cant), (-1, -cant), (-1, cant)]:
        turned(g, angle, lambda: main_wing(sign))
        turned(g, angle * 45 / 35, lambda: tail_fin(sign))
    g.tube("Motor", (-0.78, 0, 0), (-0.82, 0, 0), 0.03, "Charcoal", 0.026, 20)
    g.prop((-0.83, 0, 0), 0.22, "X", 1, blades=2, offset=0.2)
    g.ball("Spinner", (-0.85, 0, 0), (0.03, 0.022, 0.022), "Charcoal")


# --- Boeing MQ-28A Ghost Bat: chined jet, dorsal intake, swept shoulder wing, canted V-tail, wheels.
def mq28(g):
    body = Chined(
        g,
        "Ghost Bat shell",
        [
            (-1.52, 0.1, 0.075, 0.03),
            (-1.4, 0.15, 0.095, 0.025),
            (-1.1, 0.22, 0.13, 0.02),
            (-0.6, 0.285, 0.17, 0.015),
            (0.0, 0.3, 0.2, 0.01),
            (0.6, 0.27, 0.19, 0.005),
            (1.0, 0.22, 0.155, -0.005),
            (1.35, 0.15, 0.105, -0.02),
            (1.6, 0.065, 0.05, -0.035),
            (1.72, 0.006, 0.005, -0.045),
        ],
        "Ghost Bat grey",
        belly=0.68,
    )
    # The nose module joint and the main panel breaks.
    body.band(1.05, 0.006, "Ghost Bat edge")
    for x in (-1.2, -0.75, -0.2, 0.45):
        body.band(x, 0.004, "Ghost Bat edge")
    body.hatch(1.12, 1.38, pi / 2 - 0.6, pi / 2 + 0.6, "Ghost Bat panel", "Ghost Bat edge")
    body.hatch(-0.65, -0.3, pi / 2 - 0.35, pi / 2 + 0.35, "Ghost Bat panel", "Ghost Bat edge")
    body.hatch(-0.1, 0.35, 3 * pi / 2 - 0.5, 3 * pi / 2 + 0.5, "Ghost Bat panel", "Ghost Bat edge")
    for side in (0, pi):
        d = 1 if side == 0 else -1
        body.panel("Chine line", -1.45, 1.62, side - 0.012, side + 0.012, "Ghost Bat edge", 0.002)
        body.hatch(0.6, 0.95, side + d * 0.25, side + d * 0.7, "Ghost Bat panel", "Ghost Bat edge")
    side_label(g, body, -0.95, 0.35, 0.3, "MQ-28A", "Shadow", 0.016)
    g.ball("Sensor window", (1.25, 0, -0.09), (0.07, 0.05, 0.02), "Glass", 24, 10)

    def spine(x, y, gap):
        return body.point(x, pi / 2, gap)

    cowl(
        g,
        spine,
        [(0.15, 0.05, 0.004), (0.4, 0.15, 0.03), (0.62, 0.17, 0.042), (0.8, 0.165, 0.046), (0.82, 0.162, 0.046)],
        "Ghost Bat grey",
        "Sole",
    )
    for d in (-1, 1):
        wing = g.wing(
            [
                (0.2, 0.44, 1.02, 0.1, 0.07),
                (0.58, 0.12, 0.68, 0.1, 0.05),
                (0.6, 0.155, 0.71, 0.1, 0.05),
                (1.03, -0.2, 0.36, 0.1, 0.028),
                (1.08, -0.245, 0.29, 0.1, 0.02),
            ],
            "Ghost Bat grey",
            d,
            "Swept wing",
            "Ghost Bat edge",
        )
        for face in (-1, 1):
            wing.stripe(0.2, 1.07, 0.0, 0.035, "Ghost Bat edge", face, 0.0016, "Edge mask")
            wing.stripe(0.24, 1.06, 0.94, 1.0, "Ghost Bat edge", face, 0.0016, "Edge mask")
        wing.seams(0.74, [0.3, 0.58, 1.02], "Ghost Bat edge", "Ghost Bat panel")
        wing.stripe(0.64, 0.98, 0.2, 0.5, "Ghost Bat panel", 1, 0.0026)
        if d > 0:
            wing_mark(g, wing, 0.8, 0.5, 0.075, "RAAF blue", 0.003, name="Roundel")
            wing_mark(g, wing, 0.8, 0.5, 0.058, "Porcelain", 0.0036, name="Roundel")
            kangaroo = [
                (0.55, 0.05), (0.2, 0.35), (-0.05, 0.8), (-0.2, 0.75), (-0.15, 0.35),
                (-0.5, 0.1), (-0.75, -0.5), (-0.3, -0.35), (0.25, -0.6), (0.4, -0.3),
            ]
            wing_mark(g, wing, 0.8, 0.5, 0.05, "RAAF red", 0.0042, kangaroo, "Kangaroo")
        else:
            g.logo(wing, 0.82, 0.22, "RAAF", "Shadow", 0.55, False)
        tail = g.wing(
            [
                (0.1, -0.84, 0.6, 0.15 * d, 0.032),
                (0.3, -1.03, 0.43, 0.39 * d, 0.024),
                (0.47, -1.19, 0.3, 0.59 * d, 0.016),
                (0.5, -1.22, 0.25, 0.625 * d, 0.01),
            ],
            "Ghost Bat grey",
            1,
            "Canted tail",
            "Ghost Bat edge",
            vertical=True,
        )
        for face in (-1, 1):
            tail.stripe(0.12, 0.49, 0.0, 0.04, "Ghost Bat edge", face, 0.0018)
            tail.stripe(0.12, 0.49, 0.93, 1.0, "Ghost Bat edge", face, 0.0018)
            tail.stripe(0.43, 0.445, 0.05, 0.92, "Ghost Bat panel", face, 0.003)

        def badge(u, v, tail=tail, face=d):
            z = 0.28 + v
            x, c, *_ = sample(tail.rows, z)
            return tail.at(z, (x + 1.15 + face * u) / c, face, 0.004)

        g.lettering("A94-001", 0.2, badge, "Shadow")
        g.ball("Tip light", wing.at(1.07, 0.1, 1, 0), (0.012, 0.01, 0.008), "Red" if d > 0 else "Jade", 12, 6)
    g.tube("Exhaust lip", (-1.5, 0, 0.03), (-1.56, 0, 0.03), 0.09, "Pewter", 0.082, 32)
    g.tube("Exhaust ring", (-1.56, 0, 0.03), (-1.565, 0, 0.03), 0.082, "Trim", 0.07, 32)
    g.tube("Exhaust", (-1.565, 0, 0.03), (-1.57, 0, 0.03), 0.07, "Sole", n=32)
    wheels(g, 0.95, -0.3, 0.3, -0.4, 1.15)


EXHIBITS = {
    "fp1": ("FP-1", fp1),
    "liutyi": ("Liutyi", liutyi),
    "gerbera": ("Gerbera", gerbera),
    "molniya": ("Molniya", molniya),
    "ram2x": ("RAM-2X", ram2x),
    "mq28": ("MQ-28-Ghost-Bat", mq28),
}
