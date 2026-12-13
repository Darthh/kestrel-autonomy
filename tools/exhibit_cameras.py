"""Decorative camera-drone exhibits for the Kestrel gallery.

Freehand surfaces in arbitrary display units. The stepped lens colors, lettering
and panel inlays use geometry so the Blender and WebGL versions share the paint.
"""

from math import copysign, cos, pi, sin, tau

from mathutils import Vector

PALETTE = {
    "Pumice": "85868b",
    "Basalt grey": "67696e",
    "Joint": "414348",
    "Eclipse": "21242b",
    "Pearl grey": "b4b8b9",
    "Rain": "969b9f",
    "Ember orange": "f17725",
    "Blade grey": "35363c",
    "Polar": "475b77",
    "Jade glass": "1d645f",
    "Iris": "162036",
    "Lens blue": "336b93",
}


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


def camera(g, evo):
    """A rounded, inset photographic faceplate and the dark framing around it."""
    x, z = (0.428, -0.125) if evo else (0.384, -0.097)
    width = 0.123 if evo else 0.099
    color = "Pearl grey" if evo else "Joint"
    g.box("Mount shadow", (x - 0.109, 0, z + 0.063), (0.135, 0.216, 0.133), "Eclipse", 0.037)
    g.tube("Gimbal crown", (x, 0, z + 0.085), (x, 0, 0.056), width * 0.722, "Joint", n=28)
    g.tube("Trim ring", (x, 0, z + 0.089), (x, 0, z + 0.108), width * 0.753, "Carbon", n=28)
    for d in (-1, 1):
        g.tube(
            "Port cover",
            (x - 0.018, width * d, z),
            (x - 0.018, (width + 0.03) * d, z),
            0.055,
            "Eclipse",
            0.048,
            n=28,
        )
        g.tube(
            "Satin trim",
            (x - 0.018, (width + 0.029) * d, z),
            (x - 0.018, (width + 0.034) * d, z),
            0.035,
            "Trim",
            n=24,
        )
        g.box(
            "Gimbal cheek", (x - 0.073, (width + 0.006) * d, z + 0.027), (0.101, 0.036, 0.074), "Joint", 0.015
        )
    g.box("Camera surround", (x, 0, z), (0.169, 2 * width, 2 * width), "Joint" if evo else "Eclipse", 0.037)
    g.box("Camera face", (x + 0.068, 0, z), (0.063, 2 * width - 0.005, 2 * width - 0.006), color, 0.028)
    face = x + 0.099
    if evo:
        for y, h, r, tint in (
            (0.052, -0.049, 0.043, "Jade glass"),
            (-0.055, -0.049, 0.026, "Lens blue"),
            (0.052, 0.05, 0.047, "Jade glass"),
        ):
            lens(g, (face, y, z + h), r, "Shadow", tint)
        g.box("Pearl inlay", (face, -0.051, z + 0.048), (0.012, 0.08, 0.083), "Ice", 0.005)
        g.box("Light panel", (face + 0.007, -0.051, z + 0.048), (0.008, 0.065, 0.069), "Mark", 0.003)
        g.box("Face joint", (face + 0.002, 0, z), (0.003, 0.214, 0.003), "Steel")
    else:
        g.box("Upper window", (face, 0, z + 0.043), (0.013, 0.143, 0.068), "Sole", 0.006)
        g.box("Lower window", (face, 0, z - 0.034), (0.012, 0.155, 0.08), "Carbon", 0.006)
        lens(g, (face + 0.006, 0, z - 0.034), 0.039, "Eclipse", "Jade glass")
        lens(g, (face + 0.007, 0.018, z + 0.044), 0.022, "Joint", "Lens blue")
        g.lettering("H", 0.017, lambda u, v: (face + 0.008, -0.049 + u, z + 0.045 + v), "Mark")
        g.lettering("HASSELBLAD", 0.093, lambda u, v: (face + 0.002, u, z - 0.083 + v), "Ice")


def soft_rectangle(phase):
    def soften(value):
        return copysign(abs(value) ** 0.54, value)

    return soften(cos(phase)), soften(sin(phase))


def strut(g, start, end, d, front, evo):
    """A soft chamfered ribbon with a masked side stripe or foil lettering."""
    a, b = Vector(start), Vector(end)
    forward = (b - a).normalized()
    edge = Vector((-forward.y, forward.x, 0)).normalized()
    up = forward.cross(edge)

    def mark(t, w, h):
        return a.lerp(b, t) + edge * w + up * h

    def loop(t, w, h):
        return [mark(t, w * u, h * v) for u, v in (soft_rectangle(i * tau / 24) for i in range(24))]

    color = "Rain" if evo else "Pumice"
    g.loft(
        "Satin arm",
        [
            loop(t, w, h)
            for t, w, h in [
                (0, 0.065, 0.054),
                (0.14, 0.053, 0.046),
                (0.25, 0.046, 0.039),
                (0.84, 0.046, 0.039),
                (0.92, 0.049, 0.043),
                (1, 0.051, 0.052),
            ]
        ],
        color,
    )
    for t, ink in [(0.141, "Joint"), (0.164, "Steel" if evo else "Basalt grey"), (0.858, "Basalt grey")]:
        g.loft(
            "Arm seam",
            [
                loop(t, 0.055 if t < 0.2 else 0.048, 0.047 if t < 0.2 else 0.041),
                loop(t + 0.008, 0.055 if t < 0.2 else 0.048, 0.047 if t < 0.2 else 0.041),
            ],
            ink,
            caps=False,
        )
    if evo:
        for s in (-1, 1):
            g.patch(
                "Orange pinstripe",
                lambda u, v: mark(0.25 + 0.55 * u, 0.047 * s, (v - 0.5) * 0.011),
                "Ember orange",
                3,
                1,
                flip=s > 0,
            )
        g.patch("Top highlight", lambda u, v: mark(0.31 + 0.48 * u, (v - 0.5) * 0.006, 0.04), "Sterling", 3, 1)
    elif front:
        g.lettering("MAVIC 3", 0.184, lambda u, v: mark(0.49 + d * u / (b - a).length, -d * 0.047, v), "Mark")
    else:
        g.patch("Silver inlay", lambda u, v: mark(0.695 + 0.077 * u, (v - 0.5) * 0.073, 0.04), "Sterling", 1, 1)
    g.tube("Arm pivot", (a.x, a.y, a.z - 0.056), (a.x, a.y, a.z + 0.053), 0.066, color, n=24)
    g.tube(
        "Pivot cap",
        (a.x, a.y, a.z + 0.051),
        (a.x, a.y, a.z + 0.057),
        0.054,
        "Steel" if evo else "Basalt grey",
        n=24,
    )
    g.tube("Cap detail", (a.x, a.y, a.z + 0.057), (a.x, a.y, a.z + 0.058), 0.023, color, n=16)


def endcap(g, point, d, front, evo):
    x, y, z = point
    color = "Rain" if evo else "Pumice"

    def ring(h, k, r, r1, paint):
        g.tube("Rotor trim", (x, y, z + h), (x, y, z + k), r, paint, r1, n=28)

    ring(-0.058, -0.032, 0.055, 0.075, color)
    ring(-0.032, 0.027, 0.075, 0.077, color)
    ring(0.027, 0.039, 0.077, 0.071, "Joint")
    ring(0.039, 0.049, 0.07, 0.07, "Ember orange" if evo else "Trim")
    ring(0.049, 0.098, 0.07, 0.067, "Eclipse")
    ring(0.098, 0.107, 0.068, 0.059, "Blade grey")
    ring(0.107, 0.116, 0.056, 0.043, "Carbon")
    ring(0.115, 0.148, 0.028, 0.024, "Joint")
    ring(0.147, 0.151, 0.03, 0.025, "Eclipse")
    for i in range(8):
        p = i * tau / 8
        g.tube(
            "Rim dot",
            (x + 0.048 * cos(p), y + 0.048 * sin(p), z + 0.111),
            (x + 0.048 * cos(p), y + 0.048 * sin(p), z + 0.116),
            0.005,
            "Sole",
            n=8,
        )
    if front or evo:
        drop = 0.233 if evo and front else 0.15 if evo else 0.135
        end = (x - 0.015, y - 0.072 * d, z - drop - 0.034)
        g.tube("Leg", (x, y, z - 0.029), end, 0.044, color, 0.026, n=20)
        g.ball("Foot", end, (0.029, 0.027, 0.013), "Joint", 16, 8)
        g.tube("Foot pad", end, (end[0], end[1], end[2] - 0.009), 0.027, "Rubber", 0.024, n=16)
    g.ball(
        "Tinted marker",
        (x + (0.064 if front else -0.064), y, z - 0.02),
        (0.012, 0.024, 0.012),
        "Red" if front else "Jade",
        14,
        8,
    )
    sweep = (1.16 if d > 0 else 0.74) if front else (-0.32 if evo else -0.46)
    g.prop((x, y, z + 0.13), 0.517 if evo else 0.468, "Z", d if front else -d, offset=sweep * d + 0.083)
    blade = g.parts[-1]
    for i, m in enumerate(blade.data.materials):
        if m.name == "Carbon":
            blade.data.materials[i] = g.materials["Eclipse" if evo else "Blade grey"]
        if m.name in ("Steel", "Ice"):
            blade.data.materials[i] = g.materials["Basalt grey" if evo else "Ember orange"]


def wings(g, evo):
    for d in (-1, 1):
        if evo:
            front = (0.331, 0.167 * d, 0.029), (0.634, 0.886 * d, 0.039)
            rear = (-0.27, 0.153 * d, -0.056), (-0.657, 0.794 * d, -0.054)
        else:
            front = (0.256, 0.149 * d, 0.031), (0.541, 0.78 * d, 0.023)
            rear = (-0.241, 0.134 * d, -0.037), (-0.57, 0.711 * d, 0.003)
        for is_front, (start, end) in [(True, front), (False, rear)]:
            strut(g, start, end, d, is_front, evo)
            endcap(g, end, d, is_front, evo)


def crown(g, body, brand, ink):
    """Drape a top wordmark and the display dots over the curved cover."""
    x = -0.115
    g.lettering(
        brand,
        0.144 if brand == "AUTEL" else 0.093,
        lambda u, v: body.point(x + v, pi / 2 + copysign((abs(u) / 0.17) ** (1 / body.exponent), u), 0.003),
        ink,
    )
    z = body.point(-0.269, pi / 2)[2]
    g.tube("Top key", (-0.269, 0, z - 0.01), (-0.269, 0, z + 0.004), 0.039, ink, n=28)
    g.tube(
        "Key cap",
        (-0.269, 0, z + 0.004),
        (-0.269, 0, z + 0.006),
        0.034,
        "Rain" if brand == "AUTEL" else "Pumice",
        n=28,
    )
    for i in range(4):
        pt = body.point(-0.33, pi / 2 + 0.072 * (i - 1.5), 0.001)
        g.ball("Indicator", pt, (0.004, 0.006, 0.003), "Frost" if i < 3 else ink, 12, 6)


def mavic(g):
    shell = g.body(
        [
            (-0.518, 0.077, 0.028, 0.066),
            (-0.488, 0.132, 0.061, 0.057),
            (-0.402, 0.161, 0.087, 0.045),
            (-0.173, 0.165, 0.099, 0.043),
            (0.107, 0.163, 0.102, 0.043),
            (0.242, 0.168, 0.098, 0.048),
            (0.381, 0.17, 0.088, 0.048),
            (0.469, 0.155, 0.066, 0.038),
            (0.499, 0.139, 0.044, 0.038),
            (0.512, 0.109, 0.026, 0.039),
        ],
        "Pumice",
        "Mavic upper housing",
        exponent=0.545,
    )
    g.body(
        [
            (-0.494, 0.071, 0.018, -0.002),
            (-0.448, 0.132, 0.048, -0.023),
            (-0.342, 0.159, 0.067, -0.052),
            (-0.113, 0.162, 0.071, -0.058),
            (0.094, 0.144, 0.067, -0.052),
            (0.217, 0.117, 0.053, -0.033),
            (0.271, 0.088, 0.03, -0.014),
            (0.319, 0.069, 0.031, 0.009),
        ],
        "Basalt grey",
        "Mavic belly",
        exponent=0.61,
    )
    shell.band(-0.412, 0.005, "Joint")
    shell.band(0.226, 0.0035, "Basalt grey")
    shell.hatch(-0.391, 0.062, 0.862, 2.28, "Pumice", "Basalt grey")
    crown(g, shell, "DJI", "Joint")
    for d in (-1, 1):
        angle = 0 if d > 0 else pi
        shell.panel("Case seam", -0.402, 0.372, angle - 0.015 - d * 0.166, angle + 0.015 - d * 0.166, "Joint")
        shell.hatch(-0.199, 0.087, angle - 0.113 + d * 0.28, angle + 0.113 + d * 0.28, "Basalt grey", "Joint")
        shell.panel(
            "Slide detail", -0.122, 0.012, angle - 0.084 + d * 0.28, angle + 0.084 + d * 0.28, "Pumice", 0.004
        )
        for f in range(4):
            xc = -0.083 + f * 0.014
            shell.panel(
                "Thumb mark",
                xc,
                xc + 0.005,
                angle - 0.064 + d * 0.28,
                angle + 0.064 + d * 0.28,
                "Basalt grey",
                0.005,
            )
        g.ball("Front corner", (0.45, 0.141 * d, 0.046), (0.062, 0.054, 0.062), "Pumice")
        lens(g, (0.499, 0.174 * d, 0.046), 0.047, "Joint", "Lens blue", (0.793, 0.61 * d, 0.03))
        g.ball("Rear corner", (-0.451, 0.143 * d, 0.092), (0.044, 0.047, 0.053), "Basalt grey")
        lens(g, (-0.49, 0.166 * d, 0.093), 0.034, "Joint", "Polar", (-0.84, 0.54 * d, 0.01))
        for i in range(10):
            xx = -0.385 + 0.0115 * i
            shell.panel(
                "Side grille", xx, xx + 0.006, angle - 0.114 + d * 0.192, angle + 0.114 + d * 0.192, "Joint"
            )
        g.box("Rear toe", (-0.363, 0.093 * d, -0.139), (0.133, 0.052, 0.075), "Basalt grey", 0.02)
        g.box("Dark rubber sole", (-0.366, 0.093 * d, -0.176), (0.111, 0.049, 0.012), "Rubber", 0.005)
    # The narrow dark grille curves down along the front lip.
    shell.panel("Crown grille", 0.358, 0.406, 1.184, 1.958, "Joint", 0.002)
    for i in range(14):
        a = 1.2 + i * 0.054
        shell.panel("Grille slot", 0.363, 0.402, a, a + 0.033, "Sole", 0.0035)
    g.box("Rear recess", (-0.501, 0, 0.057), (0.041, 0.139, 0.056), "Joint", 0.019)
    g.box("Rear cap", (-0.522, 0, 0.059), (0.013, 0.123, 0.042), "Eclipse", 0.006)
    camera(g, False)
    wings(g, False)


def evomax(g):
    top = g.body(
        [
            (-0.56, 0.095, 0.05, 0.079),
            (-0.515, 0.154, 0.089, 0.066),
            (-0.418, 0.177, 0.114, 0.065),
            (-0.179, 0.181, 0.121, 0.066),
            (0.165, 0.179, 0.122, 0.066),
            (0.371, 0.185, 0.11, 0.081),
            (0.493, 0.188, 0.069, 0.132),
            (0.529, 0.176, 0.055, 0.137),
            (0.544, 0.137, 0.039, 0.138),
        ],
        "Pearl grey",
        "EVO crown",
        exponent=0.46,
    )
    low = g.body(
        [
            (-0.546, 0.12, 0.046, -0.036),
            (-0.507, 0.161, 0.083, -0.05),
            (-0.255, 0.176, 0.089, -0.058),
            (0.073, 0.168, 0.089, -0.069),
            (0.192, 0.154, 0.084, -0.065),
            (0.256, 0.138, 0.077, -0.043),
            (0.287, 0.116, 0.061, -0.022),
            (0.355, 0.092, 0.038, 0.046),
        ],
        "Rain",
        "Lower fairing",
        exponent=0.38,
    )
    top.band(-0.395, 0.004, "Steel")
    top.hatch(-0.353, 0.028, 0.789, 2.35, "Pearl grey", "Sterling")
    top.band(0.113, 0.004, "Sterling")
    top.band(0.357, 0.007, "Steel")
    low.band(-0.084, 0.005, "Shadow")
    crown(g, top, "AUTEL", "Dusk")
    for d in (-1, 1):
        side = 0 if d > 0 else pi
        top.panel("Upper seam", -0.51, 0.442, side + 0.18 * d - 0.017, side + 0.18 * d + 0.017, "Steel")
        low.panel("Lower seam", -0.437, 0.181, side - 0.084, side - 0.048, "Shadow")
        top.hatch(-0.229, 0.042, side + 0.414 * d - 0.148, side + 0.414 * d + 0.148, "Sterling", "Steel")
        top.panel(
            "Orange side tab",
            -0.155,
            -0.109,
            side + 0.414 * d - 0.118,
            side + 0.414 * d + 0.118,
            "Ember orange",
            0.004,
        )
        g.ball("Brow", (0.497, d * 0.144, 0.139), (0.056, 0.057, 0.055), "Pearl grey")
        lens(g, (0.545, d * 0.151, 0.139), 0.041, "Ember orange", "Polar", (0.976, d * 0.219, 0))
        g.box("Shoulder inset", (0.337, d * 0.163, 0.059), (0.094, 0.042, 0.135), "Rain", 0.016)
        g.box("Dark inset", (0.368, d * 0.14, 0.034), (0.05, 0.025, 0.118), "Joint", 0.012)
        lens(g, (-0.54, d * 0.118, 0.077), 0.039, "Steel", "Lens blue", (-0.96, d * 0.28, 0.04))
        for i in range(8):
            x = -0.373 + 0.013 * i
            top.panel("Cooling slot", x, x + 0.006, side - 0.075 + d * 0.401, side + 0.075 + d * 0.401, "Flint")
        for i in range(6):
            x = 0.118 + i * 0.014
            low.panel("Shadow line", x, x + 0.007, side - 0.144, side + 0.144, "Dusk")
        g.box("Lower runner", (-0.035, 0.133 * d, -0.163), (0.348, 0.039, 0.041), "Shadow", 0.016)
    g.box("Rear lip", (-0.551, 0, -0.025), (0.046, 0.241, 0.133), "Rain", 0.019)
    g.box("Rear cover", (-0.576, 0, -0.022), (0.015, 0.203, 0.092), "Steel", 0.007)
    for de in (-0.024, 0, 0.024):
        g.box("Rear emboss", (-0.583, 0, -0.021 + de), (0.006, 0.131, 0.009), "Dusk", 0.002)
    for z0, z1, r, n, ink in [
        (0.177, 0.202, 0.077, 0.071, "Steel"),
        (0.201, 0.231, 0.067, 0.048, "Rain"),
        (0.23, 0.235, 0.048, 0.046, "Sole"),
        (0.234, 0.238, 0.042, 0.038, "Sterling"),
    ]:
        g.tube("Top detail", (0.413, 0, z0), (0.413, 0, z1), r, ink, n, n=32)
    g.tube("Crown emblem", (0.209, 0, 0.184), (0.209, 0, 0.194), 0.056, "Steel", n=36)
    g.tube("Satin inset", (0.209, 0, 0.193), (0.209, 0, 0.196), 0.046, "Light alloy", n=36)
    for i in range(6):
        a = i * tau / 6
        x, y = 0.209 + 0.032 * cos(a), 0.032 * sin(a)
        g.tube("Dot", (x, y, 0.196), (x, y, 0.198), 0.007, "Ochre", n=10)
    camera(g, True)
    wings(g, True)


EXHIBITS = {
    "mavic3": ("DJI-Mavic-3", mavic),
    "evomax": ("Autel-EVO-Max", evomax),
}
