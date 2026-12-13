"""Artwork for Kestrel's unarmed hangar models. Coordinates are display units."""

from math import cos, pi, sin, tau

from mathutils import Matrix


def vbat(g):
    # Slim pearl upper shell and boxier shoulders around the wing.
    body = g.body(
        [
            (-0.815, 0.055, 0.06, 0),
            (-0.769, 0.094, 0.096, 0),
            (-0.611, 0.126, 0.119, 0.003),
            (-0.439, 0.122, 0.121, 0.004),
            (-0.197, 0.089, 0.092, 0),
            (-0.089, 0.093, 0.091, 0),
            (0.025, 0.096, 0.09, 0),
            (0.276, 0.091, 0.085, 0),
            (0.448, 0.077, 0.077, 0),
            (0.706, 0.073, 0.073, 0),
            (0.878, 0.073, 0.073, 0),
            (0.947, 0.066, 0.069, 0),
            (0.993, 0.04, 0.049, 0),
            (1.009, 0.008, 0.013, 0),
        ],
        "Porcelain",
        "Ceramic spine",
        6,
        64,
        exponent=0.9,
    )
    for x, w, p in [
        (-0.758, 0.014, "Seal"),
        (-0.684, 0.006, "Steel"),
        (-0.513, 0.009, "Steel"),
        (-0.208, 0.025, "Ice"),
        (-0.085, 0.007, "Steel"),
        (0.283, 0.009, "Steel"),
        (0.458, 0.007, "Steel"),
        (0.736, 0.004, "Steel"),
        (0.921, 0.009, "Seal"),
        (0.938, 0.018, "Fog"),
    ]:
        body.band(x, w, p)
    body.hatch(0.32, 0.444, 0.96, 2.18, "Ice")
    body.hatch(0.482, 0.696, 1.12, 2.02, "Porcelain")
    body.panel("Dorsal inset", 0.765, 0.892, 1.19, 1.95, "Seal")
    body.panel("Inset highlight", 0.803, 0.879, 1.29, 1.85, "Trim", 0.0027)
    g.globe(0.835, -0.069, 0.76, "Ice")
    for d, side in [(1, 0), (-1, pi)]:
        body.hatch(-0.452, -0.264, side - 0.61, side + 0.62, "Ice")
        body.panel("Cooling inset", -0.657, -0.532, side - 0.5, side + 0.47, "Charcoal")
        for i in range(6):
            u = -0.648 + i * 0.021
            body.panel("Vent fin", u, u + 0.008, side - 0.477, side + 0.45, "Steel", 0.0034)
        body.panel("Nose cheek", 0.769, 0.885, side - 0.2, side + 0.26, "Fog")
        for x in (0.501, 0.539, 0.577):
            body.panel("Registration tick", x, x + 0.016, side - 0.08, side + 0.09, "Seal")
        g.tube("Service port", (-0.337, d * 0.106, 0.002), (-0.337, d * 0.119, 0.002), 0.029, "Steel", n=24)
        g.tube("Port face", (-0.337, d * 0.118, 0.002), (-0.337, d * 0.121, 0.002), 0.019, "Trim", n=24)
        g.side_text("V-BAT", 0.138, (0.117, d * 0.097, 0.007), d)
        for x in (0.006, 0.22):
            g.tube("Flush latch", (x, d * 0.089, 0.005), (x, d * 0.098, 0.005), 0.008, "Bolt")
        g.wing(
            [
                (0, 0.27, 0.42, 0.002, 0.057),
                (0.133, 0.235, 0.341, 0.005, 0.039),
                (0.238, 0.206, 0.312, 0.006, 0.03),
            ],
            "Ice",
            d,
            "Wing saddle",
        )
        w = g.wing(
            [
                (0.076, 0.225, 0.337, 0, 0.041),
                (0.199, 0.208, 0.315, 0.001, 0.036),
                (0.892, 0.204, 0.307, 0.006, 0.031),
                (1.436, 0.199, 0.29, 0.014, 0.027),
                (1.53, 0.191, 0.278, 0.016, 0.026),
                (1.578, 0.173, 0.243, 0.019, 0.024),
                (1.606, 0.129, 0.187, 0.023, 0.018),
                (1.614, 0.093, 0.117, 0.025, 0.012),
            ],
            "Porcelain",
            d,
            "Main wing",
            "Ice",
        )
        w.stripe(0.25, 1.538, 0.035, 0.079, "Ice")
        w.seams(0.747, [0.245, 0.538, 0.917, 1.498], "Steel", "Ice")
        w.seams(0.747, [0.245, 0.538, 0.917, 1.498], "Steel", "Ice", -1)
        w.stripe(1.497, 1.529, 0.01, 0.98, "Seal")
        w.stripe(1.46, 1.469, 0.06, 0.969, "Steel")
        g.ball(
            "Wingtip glass", (0.102, 1.605 * d, 0.03), (0.038, 0.012, 0.012), "Red" if d > 0 else "Jade", 20, 10
        )
        for y in (0.279, 0.503, 0.581, 0.89, 0.967, 1.45):
            w.stripe(y - 0.009, y + 0.009, 0.707, 0.813, "Pewter", gap=0.0045)
        if d > 0:
            g.logo(w, 1.19, 0.319)
        else:
            g.logo(w, 1.196, 0.249, "V-BAT", icon=False)
        # Paired slender fins and landing shoes frame the duct.
        for j in (-1, 1):
            a = pi / 4 if j == 1 else -pi / 4
            brace = g.wing(
                [
                    (0.074, -0.492, 0.212, 0, 0.022),
                    (0.237, -0.705, 0.137, 0, 0.017),
                    (0.428, -0.91, 0.102, 0, 0.014),
                ],
                "Ice",
                d,
                "Fan fairing",
            )
            brace.obj.data.transform(Matrix.Rotation(a, 4, "X"))
            g.tube(
                "Silver brace",
                (-0.711, 0.071 * d, 0.064 * j),
                (-0.98, 0.273 * d, 0.283 * j),
                0.012,
                "Steel",
                0.008,
            )
            g.tube(
                "Shoe mount",
                (-1.094, 0.227 * d, 0.332 * j),
                (-1.199, 0.236 * d, 0.337 * j),
                0.028,
                "Seal",
                0.017,
            )
            g.tube(
                "Landing foot",
                (-1.19, 0.235 * d, 0.336 * j),
                (-1.326, 0.296 * d, 0.415 * j),
                0.015,
                "Charcoal",
                0.009,
            )
            g.ball("Foot pad", (-1.328, 0.296 * d, 0.415 * j), (0.016, 0.031, 0.024), "Sole", 16, 8)

    # Continuous rolled lip with a recessed dark inner lining.
    def circle(x, r):
        return [(x, r * cos(i * tau / 96), r * sin(i * tau / 96)) for i in range(96)]

    edge = [
        (-1.205, 0.402),
        (-1.2, 0.416),
        (-1.178, 0.419),
        (-1.012, 0.428),
        (-0.966, 0.425),
        (-0.945, 0.415),
        (-0.941, 0.398),
        (-0.953, 0.384),
        (-0.986, 0.379),
        (-1.168, 0.376),
        (-1.2, 0.38),
    ]
    g.loft("Rolled ceramic duct", [circle(x, r) for x, r in edge], "Porcelain", False, False, True)
    for x, y, r, t, paint in [
        (-1.193, -1.181, 0.42, 0.421, "Steel"),
        (-1.014, -1.008, 0.429, 0.429, "Fog"),
        (-1.174, -0.988, 0.374, 0.376, "Trim"),
        (-1.196, -1.17, 0.378, 0.374, "Seal"),
    ]:
        g.loft("Duct lining", [circle(x, r), circle(y, t)], paint, False, r < 0.4)
    g.torus("Leading bead", (-0.948, 0, 0), (1, 0, 0), 0.398, 0.008, "Ice", 80)
    for k in range(8):
        a = k * tau / 8
        g.tube(
            "Duct fastener",
            (-0.943, 0.399 * cos(a), 0.399 * sin(a)),
            (-0.939, 0.399 * cos(a), 0.399 * sin(a)),
            0.006,
            "Bolt",
            n=10,
        )
        g.line(
            "Collar break",
            [(x, (r + 0.001) * cos(a), (r + 0.001) * sin(a)) for x, r in edge[1:6]],
            0.0021,
            "Pewter",
        )
    for k in range(4):
        a = pi * k / 2
        g.tube(
            "Interior web",
            (-1.15, 0.039 * cos(a), 0.039 * sin(a)),
            (-1.182, 0.401 * cos(a), 0.401 * sin(a)),
            0.016,
            "Trim",
            0.013,
        )
    g.body(
        [
            (-1.219, 0.008, 0.008, 0),
            (-1.165, 0.071, 0.071, 0),
            (-0.991, 0.078, 0.078, 0),
            (-0.899, 0.091, 0.091, 0),
            (-0.798, 0.081, 0.081, 0),
            (-0.74, 0.056, 0.056, 0),
        ],
        "Trim",
        "Tail hub",
        3,
        32,
    )
    for x in (-0.954, -0.921, -0.888, -0.855):
        g.torus("Hub edge", (x, 0, 0), (1, 0, 0), 0.088, 0.008, "Pewter")
    g.prop((-1.059, 0, 0), 0.363, "X", 1, 5, offset=0.28)
