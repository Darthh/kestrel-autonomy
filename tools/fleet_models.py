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


def mast(g, x, base, top, paint, scale=1):
    g.tube("Mast", (x, 0, base), (x, 0, top), 0.019 * scale, "Bolt", n=24)
    for z, r, h, p in [
        (base, 0.054, 0.021, paint),
        (base + 0.022, 0.042, 0.013, "Seal"),
        (top - 0.064, 0.045, 0.013, "Steel"),
        (top - 0.052, 0.054, 0.01, "Carbon"),
        (top - 0.025, 0.034, 0.014, paint),
    ]:
        g.tube("Head trim", (x, 0, z), (x, 0, z + h), r * scale, p, n=32)
    for d in (-1, 1):
        for j in (-1, 1):
            g.tube(
                "Mast link",
                (x + j * 0.028 * scale, d * 0.031 * scale, base + 0.019),
                (x - j * 0.023 * scale, d * 0.033 * scale, top - 0.051),
                0.0038 * scale,
                "Steel",
                n=10,
            )
        g.line(
            "Head brace",
            [
                (x - 0.05, d * 0.04, base),
                (x - 0.034, d * 0.041, top - 0.059),
                (x + 0.04, d * 0.033, top - 0.033),
            ],
            0.004,
            paint,
        )


def ghost(g):
    # Layered black frame with ribbed side packs, open boom and white camera.
    g.box("Central beam", (0.198, 0, 0.005), (0.834, 0.121, 0.117), "Carbon", 0.014)
    g.box("Equipment tray", (0.194, 0, -0.044), (0.763, 0.196, 0.054), "Trim", 0.009)
    g.box("Chassis", (0.148, 0, 0.049), (0.581, 0.178, 0.139), "Charcoal", 0.018)
    g.box("Upper deck", (0.173, 0, 0.125), (0.518, 0.184, 0.018), "Seal", 0.006)
    g.box("Spine cover", (0.221, 0, 0.143), (0.238, 0.116, 0.027), "Carbon", 0.006)
    g.box("Forward case", (0.538, 0, 0.045), (0.228, 0.157, 0.096), "Seal", 0.014)
    g.box("Front lip", (0.64, 0, 0.033), (0.036, 0.164, 0.075), "Carbon", 0.008)
    g.box("Undertray", (0.128, 0, -0.094), (0.316, 0.14, 0.062), "Carbon", 0.017)
    for j in range(10):
        g.box("Cooling ridge", (-0.077 + j * 0.016, 0, 0.14), (0.006, 0.16, 0.012), "Trim", 0.002)
    for i in range(4):
        g.box("Top cutout", (0.365 + i * 0.02, 0, 0.133), (0.012, 0.109, 0.006), "Carbon", 0.002)
    g.lettering("ANDURIL", 0.119, lambda u, v: (0.542 + u, v, 0.094), "Mark")
    for d in (-1, 1):
        g.box("Side housing", (0.135, 0.117 * d, 0.021), (0.476, 0.067, 0.132), "Seal", 0.012)
        g.box("Side insert", (0.135, 0.151 * d, 0.021), (0.407, 0.007, 0.104), "Charcoal", 0.003)
        g.box("Hatch", (0.197, 0.155 * d, 0.022), (0.236, 0.005, 0.084), "Trim", 0.002)
        g.side_text("GHOST-X", 0.14, (0.201, 0.159 * d, 0.017), d, "Ice")
        for x in (-0.081, 0.051, 0.332):
            g.box("Side band", (x, 0.151 * d, 0.021), (0.014, 0.014, 0.117), "Carbon", 0.002)
            for z in (-0.027, 0.069):
                g.tube("Bolt", (x, 0.154 * d, z), (x, 0.16 * d, z), 0.005, "Bolt", n=10)
        for i in range(5):
            g.box("Vent", (-0.046 + i * 0.015, d * 0.155, 0.028), (0.008, 0.004, 0.052), "Carbon")
        for x in (0.366, 0.425, 0.585):
            g.tube("Round fitting", (x, d * 0.066, 0.03), (x, d * 0.095, 0.03), 0.018, "Carbon")
            g.tube("Stud", (x, 0.095 * d, 0.03), (x, d * 0.097, 0.03), 0.009, "Bolt", n=12)
        g.box("Sill", (0.522, 0.078 * d, -0.012), (0.2, 0.031, 0.039), "Carbon", 0.005)
        for x in (0.462, 0.517, 0.59):
            g.box("Rail notch", (x, 0.094 * d, -0.012), (0.023, 0.005, 0.006), "Steel")
        for i in range(2):
            x = -0.018 + 0.198 * i
            g.line(
                "Cable loop",
                [
                    (x, d * 0.114, -0.042),
                    (x + 0.019, d * 0.129, -0.095),
                    (x + 0.046, d * 0.117, -0.117),
                    (x + 0.071, d * 0.111, -0.113),
                    (x + 0.086, d * 0.101, -0.081),
                    (x + 0.087, d * 0.076, -0.05),
                ],
                0.0055,
                "Rubber",
                10,
            )
        for x, k in [(-0.098, -1), (0.413, 1)]:
            g.tube("Leg pivot", (x, d * 0.081, -0.041), (x, d * 0.117, -0.041), 0.025, "Carbon")
            g.tube("Leg collar", (x, d * 0.117, -0.041), (x, d * 0.12, -0.041), 0.012, "Bolt")
            a = (x, d * 0.098, -0.044)
            b = (x + k * 0.07, d * 0.227, -0.351)
            g.tube("Carbon leg", a, b, 0.011, "Charcoal", 0.008)
            g.tube("Shoe", b, (b[0] + k * 0.006, d * 0.234, -0.366), 0.013, "Sole", 0.016)
    g.globe(0.572, -0.177, 1.17, "Ice", 0.159)
    g.tube("Black boom", (-1.059, 0, 0.037), (-0.138, 0, 0.041), 0.018, "Charcoal", 0.036, n=28)
    g.tube("Boom highlight", (-1.036, -0.002, 0.053), (-0.169, -0.002, 0.073), 0.003, "Pewter", n=10)
    for x, r in [(-0.991, 0.023), (-0.357, 0.037), (-0.249, 0.039), (-0.188, 0.044)]:
        g.tube("Boom cuff", (x, 0, 0.04), (x + 0.023, 0, 0.04), r, "Trim", n=24)
        g.tube("Cuff trim", (x + 0.004, 0, 0.04), (x + 0.009, 0, 0.04), r + 0.001, "Steel", n=24)
    g.box("Tail block", (-1.037, 0, 0.057), (0.072, 0.064, 0.093), "Carbon", 0.009)
    g.tube("Tail rod", (-1.035, 0, 0.074), (-1.125, 0, -0.351), 0.01, "Trim", 0.007)
    g.ball("Tail shoe", (-1.125, 0, -0.353), (0.014, 0.014, 0.014), "Carbon", 14, 6)
    g.tube("Tail hub", (-1.038, -0.062, 0.069), (-1.038, 0.051, 0.069), 0.024, "Seal", n=24)
    g.prop((-1.038, -0.068, 0.069), 0.159, "Y", -1, 3, offset=0.56)
    mast(g, 0.165, 0.154, 0.332, "Charcoal")
    g.prop((0.165, 0, 0.332), 1.114, "Z", 1, style="heli", offset=0.36)


def bolt(g):
    # Two-tone faceted casting over a black base. Widened feet and folding-arm caps.
    g.body(
        [
            (-0.438, 0.071, 0.034, 0.02),
            (-0.412, 0.108, 0.059, 0.011),
            (-0.364, 0.128, 0.076, 0.005),
            (-0.31, 0.135, 0.081, 0),
            (0.28, 0.135, 0.08, 0),
            (0.361, 0.12, 0.069, 0.008),
            (0.418, 0.099, 0.057, 0.011),
            (0.435, 0.088, 0.042, 0.013),
        ],
        "Sand",
        "Faceted housing",
        3,
        40,
        exponent=0.27,
    )
    g.box("Keel", (-0.013, 0, -0.08), (0.731, 0.235, 0.095), "Carbon", 0.028)
    g.box("Bottom inset", (-0.006, 0, -0.118), (0.552, 0.208, 0.035), "Charcoal", 0.015)
    g.box("Top gasket", (-0.024, 0, 0.084), (0.511, 0.221, 0.021), "Seal", 0.009)
    g.box("Top shell", (-0.024, 0, 0.1), (0.493, 0.21, 0.035), "Porcelain", 0.009)
    g.box("Rear hatch", (-0.331, 0, 0.083), (0.073, 0.141, 0.029), "Ice", 0.009)
    for i in range(15):
        x = -0.244 + i * 0.016
        g.box("Rib", (x, 0, 0.122), (0.007, 0.191, 0.021), "Ice", 0.002)
    g.box("Top panel", (0.117, 0, 0.118), (0.171, 0.165, 0.008), "Sand", 0.003)
    g.lettering("ANDURIL", 0.135, lambda u, v: (0.118 + u, v, 0.123), "Seal")
    g.box("Nose mask", (0.424, 0, 0.009), (0.036, 0.203, 0.105), "Carbon", 0.014)
    g.box("Nose recess", (0.439, 0, 0.009), (0.017, 0.184, 0.087), "Seal", 0.008)
    for d in (-1, 1):
        for j, (diam, color) in enumerate(
            [(0.038, "Carbon"), (0.031, "Bolt"), (0.028, "Rubber"), (0.021, "Cobalt")]
        ):
            x = 0.444 + j * 0.004
            g.tube("Bezel", (x, d * 0.052, 0.008), (x + 0.005, d * 0.052, 0.008), diam, color, n=28)
        g.ball("Optical glass", (0.46, d * 0.052, 0.008), (0.004, 0.018, 0.018), "Glass", 20, 10)
        g.ball("Lens glint", (0.464, d * 0.052 + 0.005, 0.013), (0.001, 0.005, 0.004), "Frost", 12, 6)
        g.box("Side gasket", (-0.02, 0.134 * d, 0.008), (0.398, 0.012, 0.088), "Carbon", 0.005)
        g.box("Cheek plate", (-0.02, 0.14 * d, 0.008), (0.369, 0.008, 0.075), "Ice", 0.003)
        g.box("Carbon corner", (-0.145, 0.145 * d, 0.009), (0.071, 0.008, 0.065), "Charcoal", 0.003)
        for i in range(5):
            g.box("Vent slot", (-0.17 + 0.012 * i, d * 0.15, 0.009), (0.005, 0.004, 0.04), "Sole")
        g.side_text("BOLT", 0.096, (0.024, d * 0.145, 0.009), d)
        for i in (-1, 1):
            g.tube(
                "Side screw",
                (0.121, 0.143 * d, 0.01 + i * 0.02),
                (0.121, 0.146 * d, 0.01 + i * 0.02),
                0.007,
                "Steel",
                n=12,
            )
        for j in (-1, 1):
            x, y = 0.395 * j, 0.465 * d
            a = (0.265 * j, 0.112 * d, 0.036)
            g.box("Arm shoe", a, (0.119, 0.099, 0.106), "Seal", 0.023)
            g.tube("Hinge", (a[0], a[1], -0.033), (a[0], a[1], 0.106), 0.047, "Charcoal", n=24)
            g.tube("Hinge trim", (a[0], a[1], 0.104), (a[0], a[1], 0.112), 0.039, "Bolt", n=24)
            g.tube("Hinge center", (a[0], a[1], 0.112), (a[0], a[1], 0.116), 0.027, "Carbon", n=24)
            g.tube("Arm", a, (x, y, 0.082), 0.032, "Carbon", 0.022, 24)
            g.tube("Arm collar", a, (0.306 * j, 0.221 * d, 0.05), 0.043, "Trim", 0.034, 24)
            g.tube("Cuff", (0.3 * j, 0.207 * d, 0.048), (0.304 * j, 0.218 * d, 0.05), 0.037, "Steel", 0.036)
            g.tube(
                "Arm stripe",
                (0.327 * j, 0.286 * d, 0.058),
                (0.333 * j, 0.304 * d, 0.061),
                0.03,
                "Caution",
                0.03,
            )
            for k, (z, r, h, paint) in enumerate(
                [
                    (0.034, 0.038, 0.021, "Seal"),
                    (0.055, 0.049, 0.041, "Carbon"),
                    (0.096, 0.042, 0.035, "Trim"),
                    (0.13, 0.043, 0.008, "Bolt"),
                    (0.138, 0.038, 0.009, "Charcoal"),
                ]
            ):
                g.tube("Motor casing", (x, y, z), (x, y, z + h), r, paint, n=28)
            for k in range(12):
                t = tau * k / 12
                g.tube(
                    "Flute",
                    (x + 0.042 * cos(t), y + 0.042 * sin(t), 0.102),
                    (x + 0.042 * cos(t), y + 0.042 * sin(t), 0.123),
                    0.003,
                    "Carbon",
                    n=6,
                )
            g.ball(
                "Marker",
                (x + 0.032 * j, y + 0.032 * d, 0.074),
                (0.011, 0.012, 0.009),
                "Red" if d > 0 else "Jade",
                16,
                8,
            )
            g.tube(
                "Foot", (0.265 * j, d * 0.112, -0.033), (0.285 * j, d * 0.116, -0.162), 0.022, "Charcoal", 0.014
            )
            g.box("Heel", (0.286 * j, d * 0.116, -0.155), (0.064, 0.044, 0.026), "Sole", 0.006)
            g.prop((x, y, 0.161), 0.331, "Z", j * d, style="quad", offset=0.53 * j * d)
    g.tube("Forward post", (0.306, 0, 0.045), (0.321, 0, 0.149), 0.021, "Carbon", 0.014, 24)
    g.ball("Cap", (0.321, 0, 0.149), (0.015, 0.015, 0.009), "Seal", 16, 8)
    g.box("Rear guard", (-0.43, 0, 0.011), (0.032, 0.158, 0.08), "Charcoal", 0.009)
    for d in (-1, 1):
        g.box("Rear socket", (-0.447, 0.041 * d, 0.011), (0.005, 0.04, 0.022), "Sole")
