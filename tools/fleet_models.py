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


def wheels(g, front, back, track, level, s=1):
    """Three rounded wheels with inset rims and a forked front strut."""
    for x, y, k in [(front, 0, 0.76), (back, track, 1), (back, -track, 1)]:
        r = 0.057 * k * s
        z = level + r
        g.torus("Tyre", (x, y, z), (0, 1, 0), r * 0.71, r * 0.29, "Rubber", 32, 12)
        g.tube("Rim", (x, y - 0.016 * s, z), (x, y + 0.016 * s, z), r * 0.54, "Steel", n=24)
        for d in (-1, 1):
            yy = y + 0.016 * d * s
            g.torus("Rim lip", (x, yy, z), (0, 1, 0), r * 0.426, 0.003 * s, "Ice", 24, 6)
            g.tube("Boss", (x, yy, z), (x, yy + 0.004 * d * s, z), r * 0.238, "Trim", n=16)
            if not y or y * d < 0:
                g.line(
                    "Axle fork",
                    [(x, yy, z), (x + 0.024, yy, z + 0.041), (x + 0.029, y * 0.93, z + 0.088)],
                    0.007 * s,
                    "Bolt",
                    10,
                )
        mid = (x + 0.029, y * 0.93, z + 0.088)
        shoulder = (x - 0.012, y * 0.21, -0.034)
        g.tube("Carriage", shoulder, mid, 0.014 * s, "Steel", 0.01 * s, n=18)
        g.tube(
            "Strut sleeve",
            shoulder,
            tuple((a + b) * 0.5 for a, b in zip(shoulder, mid)),
            0.018 * s,
            "Ice",
            0.014 * s,
        )
        g.tube("Brace", (x - 0.072, y * 0.21, -0.047), (x + 0.014, y * 0.77, z + 0.12), 0.005 * s, "Trim", n=10)


def sail(g, side, skin, span, front, root, top, rise, tip, dark=False):
    edge = "SlateBlue" if dark else "Pewter"
    inset = "Slate" if dark else "Fog"
    wing = g.wing(
        [
            (0.04, front, root, top, 0.035),
            (0.204, front - 0.018, 0.88 * root, top, 0.03),
            (0.33 * span, front - 0.066, root * 0.71, top + 0.009, 0.024),
            (0.72 * span, front - 0.143, root * 0.486, top + rise * 0.34, 0.016),
            (0.947 * span, front - 0.194, root * 0.352, top + rise * 0.77, 0.011),
            (0.989 * span, front - 0.213, root * 0.279, top + rise * 0.92, 0.009),
            (span, front - 0.22, root * 0.211, top + rise, 0.007),
        ],
        skin,
        side,
        "Tapered wing",
        tip,
    )
    cut = [0.213, 0.285 * span, 0.588 * span, 0.78 * span, 0.94 * span]
    wing.seams(0.739, cut, edge, inset)
    wing.seams(0.739, cut, edge, skin, -1)
    for y0, y1 in [(0.215, 0.548 * span), (0.552 * span, 0.944 * span)]:
        wing.stripe(y0, y1, 0.052, 0.106, inset)
    for t in (0.17, 0.267, 0.312, 0.526, 0.62, 0.761, 0.818, 0.92):
        y = t * span
        wing.stripe(y - 0.009, y + 0.009, 0.724, 0.847, edge, gap=0.0045)
    wing.stripe(0.946 * span, 0.963 * span, 0.04, 0.96, tip)
    x, y, z = wing.at(span, 0.44)
    g.ball("Tip lens", (x, y, z), (0.024, 0.008, 0.008), "Red" if side > 0 else "Jade", 16, 8)
    if side == 1:
        g.roundel(wing, span * 0.68, 0.047, "Mark" if dark else "Seal", "SlateBlue" if dark else "Ice")
    else:
        g.logo(wing, 0.67 * span, 0.152, "USAF", "Ice" if dark else "Trim", 0.446, False)
    return wing


def fixed(g, name):
    slim = name == "mq1b"
    large = name == "rq4b"
    skin = "SlateBlue" if large else "Ice" if slim else "Hull"
    edge = "Trim" if large else "Steel"
    hatch = "Slate" if large else "Fog"
    accent = "Fog" if large else "Seal"
    if large:
        rows = [
            (-0.922, 0.012, 0.023, 0.064),
            (-0.853, 0.051, 0.047, 0.059),
            (-0.642, 0.112, 0.093, 0.041),
            (-0.3, 0.144, 0.134, 0.012),
            (0.238, 0.148, 0.149, 0.009),
            (0.426, 0.151, 0.177, 0.039),
            (0.581, 0.158, 0.202, 0.058),
            (0.704, 0.152, 0.196, 0.052),
            (0.821, 0.129, 0.164, 0.029),
            (0.897, 0.088, 0.105, 0.012),
            (0.936, 0.048, 0.058, 0.002),
            (0.951, 0.009, 0.011, 0),
        ]
    else:
        rows = [
            (-0.845, 0.045, 0.052, 0.013),
            (-0.807, 0.069, 0.072, 0.014),
            (-0.704, 0.083, 0.084, 0.012),
            (-0.508, 0.095, 0.09, 0.007),
            (-0.185, 0.082, 0.078, 0),
            (0.194, 0.079, 0.08, 0),
            (0.372, 0.086, 0.103, 0.014),
            (0.54, 0.102, 0.135, 0.035),
            (0.669, 0.106, 0.137, 0.039),
            (0.758, 0.093, 0.122, 0.037),
            (0.831, 0.068, 0.085, 0.029),
            (0.884, 0.033, 0.042, 0.022),
            (0.901, 0.006, 0.01, 0.018),
        ]
        if slim:
            rows = [(x, r * 0.78, t * 0.78, z * 0.82) for x, r, t, z in rows]
    fus = g.body(rows, skin, "Moulded fuselage", 5, 56, exponent=0.95 if large else 1.04)
    for x in (-0.794, -0.605, -0.398, -0.133, 0.212, 0.426, 0.761):
        fus.band(x, 0.0045, edge)
    fus.hatch(-0.388, -0.19, 1.13, 2.01, hatch, edge)
    fus.hatch(0.241, 0.396, 1.04, 2.1, skin, edge)
    fus.panel("Upper nose panel", 0.471, 0.674, 1.16, 1.98, hatch)
    fus.band(0.84, 0.008, hatch)
    for d, a in [(1, 0), (-1, pi)]:
        fus.hatch(-0.543, -0.43, a - 0.39, a + 0.39, hatch, edge)
        fus.hatch(0.248, 0.356, a - 0.45, a + 0.26, skin, edge)
        for i in range(3):
            p = 0.388 + i * 0.021
            fus.panel("Hull tick", p, p + 0.008, a - 0.152, a + 0.11, accent, 0.0023)
        fus.panel("Recess", -0.788, -0.689, a - 0.37, a + 0.31, "Charcoal")
        for k in range(5):
            p = -0.784 + k * 0.018
            fus.panel("Fairing rib", p, p + 0.007, a - 0.351, a + 0.3, hatch, 0.003)
        if large:
            sail(g, d, skin, 2.43, 0.129, 0.377, 0.069, 0.098, "Trim", True)
            g.side_text("U.S. AIR FORCE", 0.242, (0.065, d * 0.151, 0.011), d, "Fog")
        else:
            sail(
                g,
                d,
                skin,
                2.03 if slim else 1.92,
                0.202 if slim else 0.236,
                0.329 if slim else 0.369,
                0.018,
                0.092 if slim else 0.119,
                "Slate",
            )
            g.side_text("U.S. AIR FORCE", 0.165, (-0.017, d * (0.064 if slim else 0.082), -0.018), d, "Trim")
        if large:
            tail = g.wing(
                [
                    (0.018, -0.466, 0.296, 0.052, 0.023),
                    (0.187, -0.609, 0.242, 0.19, 0.018),
                    (0.32, -0.749, 0.196, 0.289, 0.013),
                    (0.352, -0.786, 0.171, 0.315, 0.011),
                ],
                skin,
                d,
                "Tail plane",
                "Pewter",
            )
            tail.seams(0.72, [0.081, 0.309], "Trim", "Slate")
            tail.stripe(0.307, 0.331, 0.1, 0.91, "Pewter")
            continue
        rise = -0.301 if slim else 0.37
        fin = g.wing(
            [
                (0.021, -0.535, 0.274, 0.024, 0.019),
                (0.114, -0.601, 0.246, rise * 0.31, 0.019),
                (0.334, -0.76, 0.159, rise * 0.934, 0.012),
                (0.361, -0.781, 0.151, rise, 0.009),
            ],
            skin,
            d,
            "Canted tail",
            "Seal",
        )
        fin.seams(0.694, [0.073, 0.314], edge, hatch)
        fin.stripe(0.307, 0.336, 0.05, 0.97, "Steel")
        fin.stripe(0.336, 0.347, 0.09, 0.94, "Caution" if not slim else "Red")
        for j in range(3):
            t = 0.228 + j * 0.012
            fin.stripe(t, t + 0.005, 0.264, 0.467, "Trim")
    if large:
        dorsal = g.body(
            [
                (-0.863, 0.057, 0.063, 0.15),
                (-0.721, 0.09, 0.104, 0.158),
                (-0.416, 0.121, 0.123, 0.183),
                (-0.212, 0.124, 0.124, 0.195),
                (-0.106, 0.112, 0.113, 0.198),
                (-0.091, 0.103, 0.104, 0.198),
            ],
            "Slate",
            "Raised dorsal housing",
            5,
            48,
        )
        for x in (-0.77, -0.538, -0.306, -0.146):
            dorsal.band(x, 0.006, "Trim")
        for r, x, paint in [(0.105, -0.092, "Bolt"), (0.096, -0.087, "Charcoal"), (0.078, -0.083, "Carbon")]:
            g.tube("Dorsal inset", (x, 0, 0.198), (x + 0.006, 0, 0.198), r, paint, n=40)
        g.torus("Rear lip", (-0.86, 0, 0.149), (1, 0, 0), 0.056, 0.007, "Steel")
        g.tube("End shadow", (-0.866, 0, 0.149), (-0.855, 0, 0.149), 0.052, "Carbon", n=36)
        g.ball("Lower nose inset", (0.583, 0, -0.113), (0.127, 0.11, 0.055), "Charcoal", 32, 14)
        g.ball("Inset glass", (0.628, 0, -0.151), (0.074, 0.066, 0.022), "Glass", 24, 10)
        for x in (0.208, 0.18, 0.152):
            fus.panel("Cooling slot", x, x + 0.013, 1.318, 1.823, "Trim")
    else:
        g.globe(0.643, -0.119, 0.758 if slim else 0.921, "Fog")
        g.prop((-0.893, 0, 0.014), 0.231, "X", 1, 2 if slim else 3, offset=0.33)
        g.body(
            [
                (-0.978, 0.006, 0.006, 0.014),
                (-0.952, 0.025, 0.025, 0.014),
                (-0.911, 0.041, 0.041, 0.014),
                (-0.841, 0.049, 0.049, 0.014),
            ],
            "Trim",
            "Tail cone",
            3,
            32,
        )
        for x in (-0.86, -0.875):
            g.torus("Tail ring", (x, 0, 0.014), (1, 0, 0), 0.047, 0.003, "Steel")
        if not slim:
            fin = g.wing(
                [
                    (0, -0.536, 0.224, 0, 0.016),
                    (0.182, -0.725, 0.132, 0, 0.012),
                    (0.25, -0.788, 0.084, 0, 0.007),
                ],
                "Steel",
                -1,
                "Lower fin",
                "Seal",
                True,
            )
            fin.stripe(0.194, 0.209, 0.08, 0.92, "Fog")
        g.ball("Belly fairing", (-0.311, 0, -0.061), (0.145, 0.055, 0.043), "Steel", 26, 12)
    wheels(g, 0.505, -0.144 if large else -0.169, 0.223, -0.435 if slim else -0.396, 0.91 if slim else 1)


def shadow(g):
    hull = g.body(
        [
            (-0.433, 0.066, 0.071, 0.021),
            (-0.373, 0.119, 0.124, 0.009),
            (-0.257, 0.14, 0.144, 0.005),
            (0.132, 0.134, 0.135, 0.006),
            (0.287, 0.127, 0.127, 0.011),
            (0.415, 0.104, 0.107, 0.013),
            (0.532, 0.069, 0.079, 0.013),
            (0.583, 0.029, 0.039, 0.008),
            (0.593, 0.006, 0.013, 0.007),
        ],
        "Hull",
        "Compact pod",
        5,
        56,
        exponent=0.875,
    )
    for x in (-0.392, -0.303, -0.124, 0.188, 0.417, 0.51):
        hull.band(x, 0.006, "Steel")
    hull.hatch(0.305, 0.39, 1, 2.14, "Fog")
    hull.hatch(-0.267, -0.137, 1.21, 1.93, "Pewter")
    for d, a in [(1, 0), (-1, pi)]:
        hull.hatch(-0.128, 0.106, a - 0.347, a + 0.482, "Ice")
        g.side_text("RQ-7B", 0.139, (-0.009, 0.14 * d, 0.003), d)
        hull.panel("Intake trim", -0.363, -0.232, a - 0.185, a + 0.67, "Trim")
        for j in range(6):
            p = -0.355 + 0.021 * j
            hull.panel("Grille", p, p + 0.012, a - 0.17, a + 0.62, "Pewter", 0.0039)
        g.ball("Cheek lamp", (0.371, d * 0.107, 0.036), (0.033, 0.011, 0.016), "Steel", 16, 10)
        wing = g.wing(
            [
                (0.013, 0.282, 0.49, 0.129, 0.046),
                (0.414, 0.279, 0.475, 0.137, 0.042),
                (0.542, 0.273, 0.467, 0.139, 0.04),
                (1.242, 0.26, 0.422, 0.158, 0.035),
                (1.536, 0.217, 0.317, 0.176, 0.026),
                (1.569, 0.192, 0.282, 0.189, 0.021),
            ],
            "Ice",
            d,
            "High wing",
            "Steel",
        )
        wing.seams(0.752, [0.156, 0.398, 0.57, 0.932, 1.449], "Pewter", "Fog")
        wing.seams(0.752, [0.156, 0.398, 0.57, 0.932, 1.449], "Pewter", "Fog", -1)
        wing.stripe(0.154, 1.535, 0.036, 0.097, "Fog")
        wing.stripe(1.451, 1.493, 0.01, 0.986, "Seal")
        wing.stripe(1.427, 1.443, 0.05, 0.966, "Red")
        if d == 1:
            g.roundel(wing, 1.17, 0.067)
        else:
            g.logo(wing, 1.15, 0.209, "ARMY", "Ink", 0.43, False)
        y = 0.481 * d
        g.tube("Tail boom", (-1.041, y, 0.081), (0.134, y, 0.118), 0.018, "Steel", 0.034, 24)
        for t in (-0.996, -0.824, -0.412, -0.365, -0.284):
            z = 0.081 + (t + 1.041) * 0.031
            r = 0.02 + (t + 1.041) * 0.014
            g.tube(
                "Boom paint", (t, y, z), (t + 0.017, y, z + 0.0005), r, "Red" if t == -0.365 else "Seal", n=24
            )
        g.body(
            [
                (-0.312, 0.021, 0.023, 0.106),
                (-0.148, 0.043, 0.051, 0.122),
                (0.065, 0.047, 0.063, 0.129),
                (0.176, 0.039, 0.047, 0.134),
                (0.206, 0.008, 0.013, 0.129),
            ],
            "Fog",
            "Wing fairing",
            3,
            24,
            y,
        )
        fin = g.wing(
            [
                (0.071, -0.711, 0.355, y, 0.023),
                (0.188, -0.759, 0.29, y, 0.019),
                (0.453, -0.897, 0.153, y, 0.011),
                (0.486, -0.929, 0.106, y, 0.008),
            ],
            "Fog",
            1,
            "Twin upright",
            "Pewter",
            True,
        )
        fin.stripe(0.379, 0.398, 0.083, 0.924, "Trim")
        fin.stripe(0.402, 0.412, 0.069, 0.93, "Red")
        fin.seams(0.74, [0.142, 0.333], "Pewter", "Ice", d)
        g.tube("Boom end", (-1.054, y, 0.081), (-1.023, y, 0.081), 0.019, "Trim", 0.021)
    g.wing(
        [(-0.535, -0.782, 0.25, 0.093, 0.017), (0.535, -0.782, 0.25, 0.093, 0.017)], "Hull", name="Tail bridge"
    )
    g.prop((-0.477, 0, 0.014), 0.335, "X", -1, offset=0.58)
    g.tube("Tail boss", (-0.516, 0, 0.014), (-0.397, 0, 0.014), 0.029, "Trim", 0.062, 28)
    g.globe(0.279, -0.178, 0.98, "Ice")
    wheels(g, 0.432, -0.216, 0.269, -0.378, 0.893)


def skids(g, length, track, level, paint):
    for d in (-1, 1):
        y = d * track
        g.line(
            "Curved skid",
            [
                (-length, y, level + 0.01),
                (-length + 0.039, y, level),
                (length - 0.061, y, level),
                (length - 0.012, y, level + 0.007),
                (length + 0.04, y, level + 0.027),
                (length + 0.072, y, level + 0.061),
            ],
            0.012,
            paint,
            16,
        )
        for x in (-length + 0.104, length * 0.085, length - 0.108):
            g.tube(
                "Wear strip", (x - 0.051, y, level - 0.006), (x + 0.056, y, level - 0.006), 0.009, "Trim", n=12
            )
        for j in (-1, 1):
            x = (0.659 * j + 0.097) * length
            g.line(
                "Skid bow",
                [
                    (x, y * 0.43, -0.122),
                    (x, y * 0.68, -0.167),
                    (x - 0.011, y * 0.844, -0.208),
                    (x - 0.023, y * 0.939, -0.278),
                    (x - 0.041, y, level),
                ],
                0.014,
                paint,
                14,
            )
            g.tube("Cuff", (x - 0.073, y, level), (x - 0.012, y, level), 0.018, "Pewter", n=18)
            g.tube("Skid fitting", (x - 0.038, y * 0.978, level + 0.029), (x - 0.041, y, level), 0.019, "Steel")
        g.tube(
            "Runner cap", (length + 0.068, y, level + 0.055), (length + 0.078, y, level + 0.067), 0.013, "Seal"
        )


def scout(g, long):
    """Distinct cabin and boom silhouettes for the two Fire Scout exhibits."""
    skin = "Ice" if long else "Hull"
    inset = "Porcelain" if long else "Fog"
    accent = "Pewter" if long else "Shadow"
    if long:
        rows = [
            (-0.611, 0.072, 0.086, 0.082),
            (-0.465, 0.123, 0.143, 0.052),
            (-0.244, 0.179, 0.186, 0.019),
            (0.032, 0.216, 0.203, 0.007),
            (0.304, 0.224, 0.208, 0.003),
            (0.471, 0.206, 0.178, -0.017),
            (0.579, 0.17, 0.132, -0.049),
            (0.676, 0.119, 0.099, -0.064),
            (0.764, 0.061, 0.057, -0.067),
            (0.791, 0.009, 0.013, -0.068),
        ]
    else:
        rows = [
            (-0.46, 0.078, 0.086, 0.071),
            (-0.285, 0.164, 0.155, 0.026),
            (-0.128, 0.187, 0.184, 0.006),
            (0.152, 0.207, 0.198, 0.009),
            (0.362, 0.197, 0.196, 0.014),
            (0.505, 0.177, 0.176, 0.014),
            (0.656, 0.125, 0.126, -0.009),
            (0.717, 0.073, 0.082, -0.034),
            (0.748, 0.011, 0.016, -0.041),
        ]
    cabin = g.body(rows, skin, "Cabin shell", 4, 56, exponent=0.84 if long else 0.97)
    for x in (
        [-0.419, -0.23, 0.006, 0.291, 0.493, 0.619, 0.72]
        if long
        else [-0.311, -0.154, 0.032, 0.329, 0.507, 0.637]
    ):
        cabin.band(x, 0.004, "Steel")
    cabin.hatch(0.353, 0.482, 0.971, 2.17, inset)
    cabin.hatch(0.519, 0.608, 1.169, 1.973, skin, accent)
    cabin.panel("Upper lip", 0.632, 0.666, 1.216, 1.926, accent)
    g.globe(
        0.607 if long else 0.569,
        -0.234 if long else -0.212,
        0.949 if long else 0.865,
        "Steel" if not long else "Ice",
        0.164,
    )
    if long:
        cabin.panel("Nose inset", 0.669, 0.732, 1.16, 1.98, "Pewter")
        g.ball("Chin cap", (0.74, 0, -0.102), (0.049, 0.059, 0.05), "Steel")
    else:
        cabin.band(-0.24, 0.043, "Ember")
        cabin.hatch(-0.082, 0.141, -2.036, -1.105, "Pewter")
    deck = g.body(
        [
            (-0.526, 0.031, 0.03, 0.18),
            (-0.464, 0.089, 0.069, 0.191),
            (-0.38, 0.114, 0.094, 0.205),
            (-0.174, 0.124, 0.097, 0.218),
            (0.119, 0.126, 0.116, 0.207),
            (0.235, 0.107, 0.093, 0.187),
            (0.324, 0.04, 0.054, 0.163),
        ],
        inset,
        "Upper fairing",
        4,
        36,
        exponent=0.78,
    )
    for x in (-0.409, -0.353, -0.049, 0.15):
        deck.band(x, 0.006, "Steel")
    deck.hatch(-0.334, -0.227, 1.103, 2.037, skin)
    for d, side in [(1, 0), (-1, pi)]:

        def flank(piece, x, y, w, h, paint, d=d, side=side):
            a, b = sorted([side + d * (y - h / 2), side + d * (y + h / 2)])
            piece.hatch(x - w / 2, x + w / 2, a, b, paint, accent)

        flank(cabin, 0.18, 0.292, 0.188, 0.85, skin)
        flank(cabin, 0.402, 0.156, 0.118, 0.511, inset)
        flank(cabin, -0.064, 0.238, 0.112, 0.56, inset)
        flank(deck, 0.046, 0.166, 0.151, 0.64, skin)
        deck.panel("Louvre shadow", -0.326, -0.118, side - 0.293, side + 0.291, "Trim")
        for i in range(8):
            x = -0.32 + i * 0.026
            deck.panel("Vent slat", x, x + 0.013, side - 0.285, side + 0.28, "Steel", 0.0032)
        for i in range(4):
            x = 0.376 + i * 0.026
            cabin.panel("Hatch port", x, x + 0.009, side - 0.054, side + 0.042, "Seal", 0.0042)
        for x in (0.119, 0.251):
            for ang in (-0.01, 0.56):
                p = cabin.point(x, side + d * ang, 0.0034)
                g.ball("Panel lock", p, (0.008, 0.005, 0.008), "Bolt", 12, 6)
        g.line(
            "Lower sill",
            [cabin.point(x, side - 0.409 * d, 0.004) for x in [-0.184, -0.076, 0.024, 0.142, 0.301, 0.403]],
            0.005,
            "Steel",
        )
        g.lettering(
            "MQ-8C" if long else "MQ-8B",
            0.113,
            lambda u, v, d=d, side=side: cabin.point(0.181 - d * u, side + d * (0.258 + v / 0.20), 0.005),
            "Seal",
        )
        g.ball(
            "Position light",
            cabin.point(0.039, side, 0.004),
            (0.023, 0.011, 0.011),
            "Red" if d > 0 else "Jade",
            14,
            8,
        )

        # The circular and rectangular inlays share the same curved skin as the lettering.
        def badge(x, z, d=d, side=side):
            return cabin.point(0.055 - d * x, side + d * (0.181 + z / 0.197), 0.0051)

        g.mesh(
            "Side badge",
            [badge(0.023 * cos(i * tau / 24), 0.023 * sin(i * tau / 24)) for i in range(24)],
            [tuple(range(24))],
            accent,
        )
        g.mesh(
            "Star",
            [
                cabin.point(
                    0.055 + d * r * sin(i * pi / 5), side + d * (0.181 + r * cos(i * pi / 5) / 0.197), 0.0065
                )
                for i in range(10)
                for r in [0.008 if i % 2 else 0.021]
            ],
            [tuple(range(10))],
            "Ice",
        )
        g.tube("Rear bezel", (-0.469, d * 0.052, 0.227), (-0.528, d * 0.057, 0.236), 0.037, "Steel", 0.031, 24)
        g.tube("Rear shadow", (-0.524, d * 0.057, 0.236), (-0.531, d * 0.057, 0.236), 0.024, "Trim", n=24)
    tail = g.body(
        [
            (-1.335, 0.013, 0.016, 0.152),
            (-1.288, 0.033, 0.038, 0.157),
            (-1.176, 0.039, 0.042, 0.151),
            (-0.842, 0.061, 0.066, 0.138),
            (-0.506, 0.09, 0.098, 0.116),
            (-0.329, 0.107, 0.108, 0.088),
        ],
        skin,
        "Tail boom",
        4,
        36,
    )
    for x in (-1.25, -1.11, -0.917, -0.717, -0.605, -0.484):
        tail.band(x, 0.007, "Steel")
    for d, side in [(1, 0), (-1, pi)]:
        g.lettering(
            "NAVY",
            0.171,
            lambda u, v, d=d, side=side: tail.point(-0.779 - d * u, side + d * (v / 0.066), 0.0022),
            "Trim",
        )
        fin = g.wing(
            [
                (0.033, -0.91, 0.153, 0.121, 0.012),
                (0.287, -0.95, 0.126, 0.126, 0.011),
                (0.328, -0.976, 0.088, 0.129, 0.009),
            ],
            skin,
            d,
            "Tail shelf",
            "Trim",
        )
        fin.stripe(0.274, 0.292, 0.054, 0.954, accent)
        if long:
            g.wing(
                [(0.074, -0.97, 0.095, d * 0.31, 0.006), (0.193, -0.998, 0.073, d * 0.31, 0.005)],
                skin,
                1,
                "End plate",
                "Steel",
                True,
            )
    upright = g.wing(
        [
            (-0.008, -1.086, 0.196, 0, 0.018),
            (0.152, -1.096, 0.217, 0, 0.023),
            (0.392, -1.214, 0.132, 0, 0.014),
            (0.454, -1.246, 0.108, 0, 0.008),
        ],
        skin,
        1,
        "Tail fin",
        accent,
        True,
    )
    upright.seams(0.781, [0.234, 0.369], accent, inset)
    upright.stripe(0.334, 0.369, 0.064, 0.95, accent)
    upright.stripe(0.37, 0.384, 0.061, 0.94, "Red")
    g.ball("Fin cap", (-1.304, 0, 0.456), (0.022, 0.011, 0.009), "Red", 16, 8)
    g.tube("Tail spindle", (-1.231, -0.051, 0.165), (-1.231, 0.075, 0.165), 0.021, "Seal", n=24)
    g.tube("Tail trim", (-1.231, 0.044, 0.165), (-1.231, 0.068, 0.165), 0.025, "Bolt", n=24)
    g.prop((-1.231, 0.076, 0.165), 0.184, "Y", 1, offset=-0.9)
    mast(g, 0.077, 0.314, 0.461, "Trim", 1.11)
    g.prop((0.077, 0, 0.461), 1.267, "Z", 1, 2 if long else 4, "heli", offset=0.28 if long else 0.592)
    skids(g, 0.484 if long else 0.418, 0.241, -0.377, "Charcoal" if long else "Steel")
