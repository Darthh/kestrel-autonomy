"""Freehand Kestrel gallery sculptures. Exterior art in arbitrary Blender units."""

from itertools import pairwise
from math import cos, pi, sin, tau

from fleet_geometry import sample
from fleet_models import wheels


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


def fin_badge(g, fin, level, width, label, faces):
    """Paint the red field, crescent and star directly on the fin surface."""
    for d in faces:

        def project(u, v, h=0.004):
            z = level + width * v
            front, chord, *_ = sample(fin.rows, z)
            x, c, *_ = sample(fin.rows, level)
            return fin.at(z, (front - (x - 0.42 * c - d * width * u)) / chord, d, h)

        g.patch("Red field", lambda u, v: project(u - 0.5, (v - 0.5) * 0.66), "Vermilion", 10, 8)
        for u, r, h, ink in [(-0.112, 0.178, 0.005, "Porcelain"), (-0.067, 0.14, 0.006, "Vermilion")]:
            g.mesh(
                "Crescent",
                [project(u + r * cos(a * tau / 32), r * sin(a * tau / 32), h) for a in range(32)],
                [tuple(range(32))],
                ink,
            )
        points = []
        for i in range(10):
            a = i * tau / 10
            r = 0.086 if i % 2 == 0 else 0.036
            points.append(project(0.157 - r * cos(a), r * sin(a), 0.0065))
        g.mesh("Star", points, [tuple(range(10))], "Porcelain")
        g.lettering(
            label,
            width * (0.83 if label == "TAI" else 1.1),
            lambda u, v: project(u / width + 0.04, v / width - 0.694),
            "Seal",
        )


def pod(g, d, twin):
    """Sculpt the long and short nacelle variants with a silver spinner."""
    y = d * (0.571 if twin else 0.54)
    z = 0.064 if twin else 0.045
    x = 0.493 if twin else 0.574
    if twin:
        rows = [
            (-1.299, 0.009, 0.012, 0.074),
            (-1.213, 0.033, 0.031, 0.073),
            (-0.967, 0.044, 0.042, 0.068),
            (-0.426, 0.064, 0.06, 0.064),
            (-0.217, 0.082, 0.068, 0.061),
            (0.01, 0.099, 0.087, 0.045),
        ]
    else:
        rows = [
            (-0.353, 0.009, 0.009, -0.004),
            (-0.282, 0.044, 0.039, -0.012),
            (-0.178, 0.072, 0.065, -0.016),
            (0.036, 0.096, 0.094, -0.002),
        ]
    nacelle = g.body(
        rows
        + [
            (x - 0.32, 0.101, 0.102, z - 0.028),
            (x - 0.172, 0.096, 0.113, z - 0.033),
            (x - 0.091, 0.086, 0.103, z - 0.03),
            (x - 0.052, 0.073, 0.081, z - 0.017),
            (x - 0.043, 0.063, 0.064, z - 0.007),
        ],
        "Haze" if twin else "Ghost grey",
        "Pod",
        sides=36,
        y=y,
        exponent=0.9,
    )
    for t in ([-1.04, -0.68, -0.306, 0.102] if twin else [-0.159, 0.186]) + [x - 0.13]:
        nacelle.band(t, 0.005, "Steel")
    if twin:
        nacelle.hatch(-0.647, -0.457, 1.09, 2.05, "Carrier", "Steel")
        nacelle.band(-0.829, 0.046, "Mist")
        nacelle.band(-0.793, 0.01, "Seal")
    nacelle.hatch(x - 0.283, x - 0.15, 1.0, 2.14, "Light alloy", "Steel")
    for side in (0, pi):
        for i in range(4):
            t = x - 0.243 + 0.018 * i
            nacelle.panel("Louvre", t, t + 0.009, side - 0.14, side + 0.14, "Shadow", 0.003)
        nacelle.panel("Recess", x - 0.128, x - 0.078, side - 0.17, side + 0.17, "Seal")
    g.tube("Collar", (x - 0.064, y, z), (x - 0.028, y, z), 0.059, "Flint", 0.053, n=32)
    g.tube("Silver trim", (x - 0.034, y, z), (x - 0.024, y, z), 0.054, "Ice", n=32)
    g.tube("Hub", (x - 0.028, y, z), (x + 0.022, y, z), 0.038, "Carbon", n=32)
    g.prop((x, y, z), 0.314 if twin else 0.352, "X", d, blades=3 if twin else 5, offset=0.208 * d)
    spinner = g.body(
        [
            (x - 0.006, 0.051, 0.051, z),
            (x + 0.021, 0.051, 0.051, z),
            (x + 0.061, 0.041, 0.041, z),
            (x + 0.1, 0.021, 0.021, z),
            (x + 0.114, 0.003, 0.003, z),
        ],
        "Sterling" if twin else "Dusk",
        "Spinner",
        sides=32,
        y=y,
    )
    spinner.band(x + 0.015, 0.008, "Ice")
    g.ball("Chin inset", (x - 0.06, y, z - 0.079), (0.021, 0.044, 0.018), "Trim", 20, 10)


def turkish_wing(g, d, twin):
    if twin:
        rows = [
            (0.056, 0.295, 0.564, 0.071, 0.048),
            (0.393, 0.283, 0.542, 0.081, 0.047),
            (0.797, 0.27, 0.494, 0.091, 0.038),
            (1.223, 0.248, 0.417, 0.106, 0.031),
            (1.84, 0.194, 0.282, 0.132, 0.021),
            (2.233, 0.151, 0.185, 0.157, 0.014),
            (2.364, 0.134, 0.154, 0.166, 0.011),
            (2.398, 0.11, 0.109, 0.173, 0.006),
        ]
    else:
        rows = [
            (0.073, 0.237, 0.582, 0.02, 0.054),
            (0.242, 0.236, 0.545, 0.028, 0.053),
            (0.41, 0.238, 0.49, 0.062, 0.048),
            (0.54, 0.24, 0.458, 0.099, 0.043),
            (0.713, 0.206, 0.417, 0.136, 0.038),
            (0.856, 0.18, 0.38, 0.149, 0.034),
            (1.024, 0.148, 0.35, 0.141, 0.032),
            (1.38, 0.072, 0.305, 0.091, 0.026),
            (1.886, -0.043, 0.21, 0.022, 0.017),
            (2.033, -0.072, 0.174, 0.009, 0.013),
            (2.116, -0.101, 0.14, 0.011, 0.01),
            (2.14, -0.123, 0.109, 0.016, 0.007),
        ]
    wing = g.wing(rows, "Light alloy" if twin else "Haze", d, "Gull wing" if not twin else "Long wing", "Flint")
    wing_paint(g, wing, [p[0] for p in rows[1:-2]], "Ghost grey")
    y = 1.765 if twin else 1.575
    center = wing.at(y, 0.364)
    # Small concentric roundel, curved along the painted surface.
    for i, (radius, paint) in enumerate(
        [(0.063, "Sterling"), (0.057, "Vermilion"), (0.047, "Porcelain"), (0.028, "Garnet")]
    ):

        def circle(u, v):
            t = y + d * radius * u
            x, c, *_ = sample(wing.rows, t)
            return wing.at(t, (x - (center[0] + radius * v)) / c, 1, 0.0022 + i * 0.00063)

        points = [circle(0, 0)] + [circle(sin(a * tau / 36), cos(a * tau / 36)) for a in range(36)]
        g.mesh("Roundel", points, [(0, j + 1, (j + 1) % 36 + 1) for j in range(36)], paint)
    if d < 0:
        g.logo(
            wing, 1.004 if twin else 1.194, 0.285, "AKSUNGUR" if twin else "BAYRAKTAR", "Flint", 0.371, False
        )
    else:
        wing.stripe(0.891, 0.945, 0.32, 0.465, "Sterling")
        wing.stripe(0.897, 0.939, 0.337, 0.45, "Light alloy", gap=0.0025)
    for t in ([0.845, 1.35, 1.573] if twin else [0.782, 1.101, 1.337]):
        wing.stripe(t - 0.002, t + 0.002, 0.627, 0.72, "Steel")


def akinci(g):
    body = g.body(
        [
            (-1.352, 0.005, 0.007, 0.097),
            (-1.281, 0.029, 0.03, 0.087),
            (-1.142, 0.044, 0.046, 0.07),
            (-0.824, 0.066, 0.066, 0.044),
            (-0.46, 0.092, 0.086, 0.019),
            (-0.258, 0.117, 0.106, 0.013),
            (-0.003, 0.149, 0.135, 0.021),
            (0.32, 0.167, 0.161, 0.035),
            (0.556, 0.171, 0.192, 0.062),
            (0.708, 0.163, 0.192, 0.061),
            (0.854, 0.148, 0.178, 0.05),
            (1.017, 0.114, 0.121, 0.01),
            (1.18, 0.062, 0.062, -0.048),
            (1.243, 0.009, 0.009, -0.072),
        ],
        "Haze",
        "AKINCI shell",
    )
    for x in (-1.122, -0.821, -0.582, -0.278, 0.2, 0.762, 1.052):
        body.band(x, 0.005, "Sterling")
    body.band(-0.736, 0.047, "Sterling")
    body.band(-0.696, 0.009, "Flint")
    body.hatch(0.282, 0.517, 1.177, 1.966, "Light alloy", "Steel")
    body.hatch(-0.54, -0.353, 1.156, 1.986, "Carrier", "Steel")
    side_label(g, body, 0.553, 0.19, 0.388, "BAYRAKTAR  AKINCI", "Seal")
    for d in (-1, 1):
        a = 0 if d > 0 else pi
        body.panel("Side seam", -0.774, 1.166, a - 0.023 - d * 0.165, a + 0.023 - d * 0.165, "Steel")
        body.hatch(0.801, 0.943, a - 0.235 + d * 0.53, a + 0.235 + d * 0.53, "Light alloy", "Steel")
        for i in range(5):
            x = 0.265 + i * 0.015
            body.panel("Gill", x, x + 0.006, a - 0.099 + d * 0.671, a + 0.099 + d * 0.671, "Flint")
        turkish_wing(g, d, False)
        pod(g, d, False)
        plane = g.wing(
            [
                (0.005, -0.947, 0.341, 0.084, 0.023),
                (0.126, -0.99, 0.316, 0.083, 0.02),
                (0.466, -1.121, 0.225, 0.081, 0.013),
                (0.593, -1.168, 0.172, 0.08, 0.01),
                (0.616, -1.193, 0.139, 0.079, 0.008),
            ],
            "Haze",
            d,
            "Tailplane",
            "Steel",
        )
        plane.seams(0.692, [0.064, 0.296, 0.546], "Steel", "Ghost grey")
        plane.stripe(0.57, 0.585, 0.04, 0.97, "Flint")
    fin = g.wing(
        [
            (0.067, -0.756, 0.553, 0, 0.037),
            (0.134, -0.909, 0.411, 0, 0.031),
            (0.203, -0.986, 0.349, 0, 0.027),
            (0.459, -1.104, 0.263, 0, 0.016),
            (0.521, -1.136, 0.235, 0, 0.013),
            (0.545, -1.16, 0.194, 0, 0.011),
        ],
        "Haze",
        1,
        "Swept fin",
        "Steel",
        vertical=True,
    )
    for d in (-1, 1):
        fin.seams(0.725, [0.142, 0.258, 0.515], "Steel", "Ghost grey", d)
        fin.stripe(0.487, 0.506, 0.018, 0.978, "Dusk", d, 0.0045)
        fin.stripe(0.512, 0.525, 0.04, 0.951, "Vermilion", d, 0.0045)
    fin_badge(g, fin, 0.383, 0.119, "AKINCI", (-1, 1))
    g.globe(0.366, -0.211, 1.16, "Ice", stem=0.134)
    wheels(g, 0.891, -0.167, 0.246, -0.409, 1.2)


def aksungur(g):
    body = g.body(
        [
            (-0.821, 0.008, 0.012, -0.026),
            (-0.71, 0.047, 0.056, -0.031),
            (-0.506, 0.099, 0.106, -0.032),
            (-0.304, 0.131, 0.138, -0.023),
            (0.061, 0.147, 0.152, -0.009),
            (0.382, 0.16, 0.171, 0.01),
            (0.536, 0.17, 0.197, 0.028),
            (0.708, 0.179, 0.218, 0.046),
            (0.837, 0.163, 0.206, 0.043),
            (0.975, 0.121, 0.15, 0.011),
            (1.072, 0.072, 0.092, -0.015),
            (1.112, 0.009, 0.012, -0.029),
        ],
        "Light alloy",
        "Aksungur shell",
        exponent=0.94,
    )
    for x in (-0.524, -0.367, 0.244, 0.475, 0.844):
        body.band(x, 0.005, "Steel")
    body.hatch(0.046, 0.203, 1.21, 1.93, "Ice", "Sterling")
    body.hatch(0.558, 0.773, 1.048, 2.095, "Haze", "Sterling")
    side_label(g, body, 0.663, 0.144, 0.284, "AKSUNGUR", "Dusk")
    for d in (-1, 1):
        a = 0 if d > 0 else pi
        body.panel("Cheek trim", -0.608, 1.051, a - 0.024 - d * 0.15, a + 0.024 - d * 0.15, "Sterling")
        body.hatch(-0.262, 0.028, a - 0.16 - d * 0.47, a + 0.16 - d * 0.47, "Haze", "Steel")
        for i in range(4):
            x = 0.334 + i * 0.018
            body.panel("Gill", x, x + 0.009, a - 0.105 + d * 0.69, a + 0.105 + d * 0.69, "Pewter")
        turkish_wing(g, d, True)
        pod(g, d, True)
        y = d * 0.571
        fin = g.wing(
            [
                (-0.053, -1.079, 0.192, y, 0.01),
                (0.046, -0.928, 0.369, y, 0.025),
                (0.132, -0.961, 0.327, y, 0.023),
                (0.216, -1.025, 0.271, y, 0.017),
                (0.434, -1.079, 0.204, y, 0.012),
                (0.467, -1.101, 0.174, y, 0.008),
            ],
            "Light alloy",
            1,
            "Twin fin",
            "Sterling",
            vertical=True,
        )
        for face in (-1, 1):
            fin.seams(0.764, [0.139, 0.219, 0.428], "Steel", "Haze", face)
            fin.stripe(0.409, 0.423, 0.045, 0.96, "Deep blue", face, 0.004)
            fin.stripe(0.427, 0.436, 0.045, 0.96, "Vermilion", face, 0.004)
        fin_badge(g, fin, 0.341, 0.099, "TAI", (d,))
        plane = g.wing(
            [
                (0, -0.998, 0.276, 0.163, 0.02),
                (0.32, -1.001, 0.268, 0.163, 0.019),
                (0.571, -1.004, 0.258, 0.163, 0.018),
                (0.609, -1.023, 0.224, 0.163, 0.013),
            ],
            "Light alloy",
            d,
            "Tail bridge",
            "Steel",
        )
        plane.seams(0.694, [0.01, 0.275, 0.529], "Steel", "Haze")
        plane.stripe(0.507, 0.519, 0.062, 0.676, "Sterling")
    g.globe(0.894, -0.223, 1.01, "Ghost grey", stem=0.12)
    wheels(g, 0.62, -0.18, 0.256, -0.382, 1.04)


EXHIBITS = {
    "akinci": ("Bayraktar-Akinci", akinci),
    "aksungur": ("TAI-Aksungur", aksungur),
}
