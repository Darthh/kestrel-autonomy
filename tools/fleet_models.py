"""Artwork for Kestrel's unarmed hangar models. Coordinates are display units."""

from math import cos, pi, sin, tau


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
