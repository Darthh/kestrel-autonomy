"""Kestrel gallery sculptures: frontline group. Unarmed exteriors in arbitrary Blender units.

Shapes follow public photos only: airframes, motors, props, cameras, batteries
and legs. No payloads are modelled; the Vampire's plate is an empty accessory rail.
"""

from math import asin, copysign, cos, pi, sin, tau

from fleet_geometry import sample
from mathutils import Matrix, Vector

PALETTE = {
    "FPV prop": "d9622b",
    "FPV anodized": "b8312c",
    "FPV board": "1d3b35",
    "FPV battery": "2b3036",
    "FPV label": "e0b43a",
    "FPV strap": "a3262a",
    "Vampire shell": "23282c",
    "Vampire fitting": "5d666d",
    "Vampire battery": "3a4046",
    "Orlan grey": "a3abad",
    "Orlan shade": "6f797d",
    "Leleka grey": "858d8b",
    "Leleka graphite": "464d4f",
    "Shark grey": "b9c0c3",
    "Shark charcoal": "3f474d",
    "Front UA blue": "1f5aa6",
    "Front UA yellow": "f2c832",
    "Front RU blue": "2547a0",
    "Front RU red": "c4342b",
}


def body(g, rows, *args, **kw):
    """Loft a fuselage from nose-first rows; the Sculpt loft wants ascending x."""
    return g.body(sorted(rows), *args, **kw)


def side_words(g, body, text, width, x, rise, d, paint="Ink", gap=0.002):
    """Drape lettering on a fuselage flank so it follows the curved skin."""

    def at(u, v):
        xx = x - d * u
        _, h, _ = sample(body.rows, xx)
        w = (rise + v) / h
        a = asin(min(1, abs(w)) ** (1 / body.exponent))
        a = copysign(a, w)
        return body.point(xx, a if d > 0 else pi - a, gap)

    g.lettering(text, width, at, paint)


def flag(surface, y0, y1, u0, u1, colors, faces=(1,), along_span=True):
    """Equal bands of a national flag, painted on both faces of a tail surface."""
    n = len(colors)
    for face in faces:
        for i, paint in enumerate(colors):
            if along_span:
                a, b = y1 - (y1 - y0) * (i + 1) / n, y1 - (y1 - y0) * i / n
                surface.stripe(a, b, u0, u1, paint, face, 0.0024)
            else:
                a, b = u0 + (u1 - u0) * i / n, u0 + (u1 - u0) * (i + 1) / n
                surface.stripe(y0, y1, a, b, paint, face, 0.0024)


def motor(g, x, y, z, r, h, bell="Bolt", accent="Trim", flutes=10):
    """Outrunner motor: dark stator foot, vented bell and a bright crown ring."""
    g.tube("Motor foot", (x, y, z), (x, y, z + 0.22 * h), r * 0.94, "Charcoal", n=24)
    g.tube("Bell", (x, y, z + 0.22 * h), (x, y, z + 0.82 * h), r, bell, n=28)
    g.tube("Bell crown", (x, y, z + 0.82 * h), (x, y, z + h), r * 0.97, accent, r * 0.78, n=28)
    g.tube("Shaft", (x, y, z + h), (x, y, z + 1.12 * h), r * 0.16, "Steel", n=12)
    for k in range(flutes):
        t = tau * k / flutes + 0.2
        c, s = cos(t) * r * 1.002, sin(t) * r * 1.002
        g.tube("Bell vent", (x + c, y + s, z + 0.36 * h), (x + c, y + s, z + 0.7 * h), r * 0.06, "Sole", n=6)


def recolor(g, blade, tip=None):
    batch = g.parts[-1]
    for i, m in enumerate(batch.data.materials):
        if m.name == "Carbon":
            batch.data.materials[i] = g.materials[blade]
        elif tip and m.name in ("Steel", "Ice"):
            batch.data.materials[i] = g.materials[tip]


def fpv(g):
    # A generic 10-inch X frame: plates, flat carbon arms, tilted camera, strapped battery.
    g.box("Bottom plate", (0, 0, -0.012), (0.3, 0.13, 0.014), "Carbon", 0.012)
    g.box("Top plate", (-0.012, 0, 0.081), (0.25, 0.104, 0.01), "Carbon", 0.009)
    g.box("Plate sheen", (-0.012, 0, 0.0865), (0.2, 0.07, 0.002), "Charcoal", 0.001)
    for i, j in [(1, 1), (1, -1), (-1, 1), (-1, -1)]:
        ang = (pi / 4 if i > 0 else 3 * pi / 4) * j
        rot = Matrix.Rotation(ang, 4, "Z")
        x, y = 0.354 * cos(ang), 0.354 * sin(ang)
        g.box("Arm", (0.5 * x, 0.5 * y, 0.002), (0.5, 0.066, 0.016), "Carbon", 0.006, rot)
        g.box("Arm weave", (0.52 * x, 0.52 * y, 0.0105), (0.34, 0.034, 0.002), "Charcoal", 0.001, rot)
        g.tube("Motor pad", (x, y, -0.006), (x, y, 0.01), 0.05, "Carbon", n=28)
        g.line(
            "Motor lead",
            [(x * 0.9, y * 0.9, 0.012), (x * 0.6, y * 0.6, 0.014), (x * 0.25, y * 0.25, 0.016)],
            0.005,
            "Sole",
            6,
        )
        g.box("Arm sleeve", (0.62 * x, 0.62 * y, 0.006), (0.05, 0.072, 0.024), "FPV anodized", 0.006, rot)
        motor(g, x, y, 0.01, 0.042, 0.062, "Bolt", "FPV anodized")
        g.prop((x, y, 0.086), 0.27, "Z", i * j, blades=3, style="quad", offset=0.4 * i + 0.9 * j)
        recolor(g, "FPV prop", "FPV prop")
        g.tube("Rubber foot", (0.09 * i, 0.045 * j, -0.019), (0.09 * i, 0.045 * j, -0.03), 0.012, "Rubber", n=12)
    # Flight stack between the plates.
    for i in (-1, 1):
        for j in (-1, 1):
            g.tube("Standoff", (0.07 * i - 0.01, 0.042 * j, -0.005), (0.07 * i - 0.01, 0.042 * j, 0.076), 0.007,
                   "FPV anodized", n=12)
    g.box("ESC board", (-0.01, 0, 0.025), (0.08, 0.075, 0.007), "FPV board", 0.002)
    g.box("Flight board", (-0.01, 0, 0.052), (0.075, 0.07, 0.006), "FPV board", 0.002)
    for k in range(4):
        g.box("Chip", (-0.03 + 0.02 * k, 0.012 * (k % 2), 0.057), (0.012, 0.012, 0.004), "Sole")
    g.tube("Capacitor", (-0.11, -0.035, 0.03), (-0.11, 0.035, 0.03), 0.014, "Cobalt", n=16)
    # Front camera cage, tilted up like a racing setup.
    for j in (-1, 1):
        g.box("Camera cheek", (0.118, 0.037 * j, 0.034), (0.07, 0.008, 0.07), "Charcoal", 0.004)
        g.tube("Cheek screw", (0.125, 0.041 * j, 0.04), (0.125, 0.044 * j, 0.04), 0.006, "Steel", n=10)
    tilt = Matrix.Rotation(-0.42, 4, "Y")
    g.box("FPV camera", (0.12, 0, 0.04), (0.05, 0.064, 0.056), "Sole", 0.008, tilt)
    axis = tilt.to_3x3() @ Vector((1, 0, 0))
    ax, az = axis.x, axis.z
    cx, cz = 0.12 + 0.024 * ax, 0.04 + 0.024 * az
    for k, (r, paint) in enumerate([(0.021, "Seal"), (0.017, "Charcoal"), (0.012, "Glass")]):
        a = (cx + 0.006 * k * ax, 0, cz + 0.006 * k * az)
        b = (cx + (0.006 * k + 0.014) * ax, 0, cz + (0.006 * k + 0.014) * az)
        g.tube("Camera lens", a, b, r, paint, n=20)
    g.ball("Lens glint", (cx + 0.033 * ax, 0.004, cz + 0.033 * az + 0.004), (0.002, 0.004, 0.003), "Frost", 10, 6)
    # Battery strapped on top, with its lead and an XT plug.
    g.box("Battery pad", (-0.02, 0, 0.0875), (0.19, 0.08, 0.004), "Rubber", 0.001)
    g.box("Battery", (-0.02, 0, 0.128), (0.2, 0.086, 0.076), "FPV battery", 0.012)
    g.box("Battery label", (-0.02, 0, 0.1665), (0.13, 0.06, 0.002), "FPV label", 0.001)
    g.lettering("6S 4500", 0.085, lambda u, v: (-0.02 + u, v, 0.168), "Sole")
    for j in (-1, 1):
        g.box("Label stripe", (-0.02, 0.0435 * j, 0.128), (0.13, 0.002, 0.02), "FPV label", 0.0005)
    for x in (-0.1, 0.06):
        g.box("Strap", (x, 0, 0.1675), (0.024, 0.09, 0.004), "FPV strap", 0.001)
        for j in (-1, 1):
            g.box("Strap side", (x, 0.0445 * j, 0.127), (0.024, 0.004, 0.083), "FPV strap", 0.001)
        g.box("Buckle", (x, 0.02, 0.171), (0.03, 0.02, 0.005), "Sole", 0.002)
    for j, paint in [(1, "Red"), (-1, "Sole")]:
        g.line(
            "Battery lead",
            [(-0.115, 0.012 * j, 0.14), (-0.15, 0.014 * j, 0.135), (-0.17, 0.01 * j, 0.11), (-0.165, 0.006 * j, 0.1)],
            0.006,
            paint,
            8,
        )
    g.box("XT plug", (-0.162, 0, 0.098), (0.022, 0.026, 0.014), "Caution", 0.003)
    # Video and control antennas out the back.
    g.tube("Antenna mount", (-0.12, 0, 0.086), (-0.12, 0, 0.1), 0.01, "FPV anodized", n=12)
    g.tube("Video antenna", (-0.12, 0, 0.1), (-0.2, 0, 0.17), 0.005, "Sole", n=10)
    g.ball("Antenna cap", (-0.205, 0, 0.175), (0.02, 0.008, 0.02), "Red", 20, 10)
    for j in (-1, 1):
        g.tube("Antenna tube", (-0.115, 0.03 * j, 0.088), (-0.2, 0.1 * j, 0.115), 0.004, "Mark", n=8)
        g.tube("Whip", (-0.2, 0.1 * j, 0.115), (-0.235, 0.13 * j, 0.122), 0.0022, "Sole", n=6)


def vampire(g):
    # Large hexacopter, six folding carbon arms on a hexagonal hub, skid landing gear.
    g.tube("Lower plate", (0, 0, -0.03), (0, 0, -0.012), 0.3, "Carbon", n=6)
    g.tube("Upper plate", (0, 0, 0.11), (0, 0, 0.128), 0.3, "Carbon", n=6)
    g.tube("Hub shroud", (0, 0, -0.012), (0, 0, 0.11), 0.255, "Vampire shell", n=6)
    for k in range(6):
        a = k * tau / 6
        g.box("Shroud vent", (0.26 * cos(a), 0.26 * sin(a), 0.05), (0.03, 0.12, 0.05), "Sole", 0.004,
              Matrix.Rotation(a, 4, "Z"))
    for k in range(6):
        a = pi / 6 + k * tau / 6
        c, s = cos(a), sin(a)
        rot = Matrix.Rotation(a, 4, "Z")
        front = c > 0
        g.tube("Arm", (0.2 * c, 0.2 * s, 0.05), (0.95 * c, 0.95 * s, 0.05), 0.032, "Carbon", 0.028, 20)
        g.box("Root clamp", (0.29 * c, 0.29 * s, 0.05), (0.09, 0.085, 0.085), "Vampire fitting", 0.015, rot)
        g.box("Fold joint", (0.39 * c, 0.39 * s, 0.05), (0.08, 0.075, 0.08), "Vampire fitting", 0.015, rot)
        g.tube("Fold pin", (0.39 * c, 0.39 * s, 0.09), (0.39 * c, 0.39 * s, 0.1), 0.018, "Steel", n=12)
        for t in (0.47, 0.73):
            g.tube("Arm band", (t * c, t * s, 0.05), ((t + 0.012) * c, (t + 0.012) * s, 0.05), 0.0335,
                   "Charcoal", n=20)
        x, y = 0.95 * c, 0.95 * s
        g.box("Motor mount", (x, y, 0.06), (0.11, 0.085, 0.035), "Vampire fitting", 0.01, rot)
        g.box("ESC", ((0.8) * c, 0.8 * s, 0.012), (0.1, 0.05, 0.035), "Sole", 0.006, rot)
        for f in range(4):
            g.box("ESC fin", ((0.76 + 0.025 * f) * c, (0.76 + 0.025 * f) * s, -0.008), (0.006, 0.046, 0.008),
                  "Vampire fitting", 0, rot)
        motor(g, x, y, 0.078, 0.078, 0.085, "Vampire shell", "Steel", 12)
        g.ball("Arm light", (x, y, 0.035), (0.02, 0.02, 0.012), "Red" if front else "Jade", 16, 8)
        g.prop((x, y, 0.185), 0.455, "Z", 1 if k % 2 else -1, offset=a + 0.7)
    # Battery pair on the top plate.
    for j in (-1, 1):
        y = 0.08 * j
        g.box("Battery", (-0.02, y, 0.19), (0.34, 0.13, 0.12), "Vampire battery", 0.014)
        g.box("Battery cap", (0.155, y, 0.19), (0.018, 0.12, 0.11), "Charcoal", 0.006)
        g.box("Battery label", (-0.02, y, 0.2505), (0.2, 0.09, 0.002), "Vampire fitting", 0.001)
        for x in (-0.155, 0.115):
            g.box("Strap", (x, y, 0.252), (0.03, 0.136, 0.004), "Charcoal", 0.001)
        g.line("Power lead", [(0.165, y + 0.03 * j, 0.21), (0.2, y + 0.02 * j, 0.19), (0.2, 0.02 * j, 0.13)],
               0.009, "Red" if j > 0 else "Sole", 8)
    g.lettering("VAMPIRE", 0.15, lambda u, v: (-0.02 + u, 0.08 + v, 0.2525), "Ink")
    for i, paint in enumerate(["Front UA blue", "Front UA yellow"]):
        g.box("Flag patch", (-0.02, -0.08 + 0.02 * (0.5 - i), 0.2525), (0.09, 0.02, 0.001), paint)
    # GPS mast, radio whips and the thermal camera under the nose.
    g.tube("GPS mast", (-0.22, 0, 0.128), (-0.22, 0, 0.36), 0.012, "Carbon", n=12)
    g.tube("GPS puck", (-0.22, 0, 0.36), (-0.22, 0, 0.385), 0.06, "Vampire shell", 0.055, n=28)
    g.tube("GPS arrow", (-0.22, 0, 0.385), (-0.22, 0, 0.388), 0.03, "Mark", 0.02, n=3)
    for j in (-1, 1):
        g.tube("Radio whip", (-0.2, 0.2 * j, 0.128), (-0.24, 0.23 * j, 0.36), 0.008, "Sole", 0.005, 10)
        g.tube("Whip base", (-0.2, 0.2 * j, 0.128), (-0.204, 0.203 * j, 0.15), 0.014, "Vampire fitting", n=12)
    g.globe(0.25, -0.125, 0.85, "Charcoal")
    # Skid gear and an empty accessory plate.
    for j in (-1, 1):
        g.tube("Skid", (0.5, 0.36 * j, -0.45), (-0.5, 0.36 * j, -0.45), 0.022, "Carbon", n=16)
        for x in (0.5, -0.5):
            g.ball("Skid cap", (x, 0.36 * j, -0.45), (0.026, 0.026, 0.026), "Rubber", 16, 8)
        for i in (-1, 1):
            top = (0.16 * i, 0.15 * j, -0.03)
            foot = (0.3 * i, 0.36 * j, -0.45)
            g.tube("Leg", top, foot, 0.026, "Carbon", 0.022, 16)
            g.box("Leg tee", foot, (0.06, 0.05, 0.05), "Vampire fitting", 0.012)
            g.box("Leg clamp", (top[0], top[1], top[2] - 0.02), (0.06, 0.06, 0.04), "Vampire fitting", 0.01)
        g.tube("Brace", (0.23, 0.25 * j, -0.24), (-0.23, 0.25 * j, -0.24), 0.011, "Carbon", n=12)
    for i in (-1, 1):
        for j in (-1, 1):
            g.tube("Rail post", (0.1 * i, 0.09 * j, -0.03), (0.1 * i, 0.09 * j, -0.12), 0.008, "Steel", n=10)
    g.box("Accessory plate", (-0.02, 0, -0.125), (0.28, 0.22, 0.012), "Vampire fitting", 0.004)
    for k in range(5):
        g.box("Plate slot", (-0.12 + 0.05 * k, 0, -0.1325), (0.016, 0.16, 0.003), "Sole", 0.001)


def orlan10(g):
    # Russian STC Orlan-10: tractor nose prop, high straight wing, slim boom, conventional tail.
    hull = body(g, 
        [
            (0.93, 0.04, 0.045, 0.005),
            (0.89, 0.068, 0.075, 0.003),
            (0.8, 0.084, 0.098, 0.0),
            (0.56, 0.094, 0.115, 0.0),
            (0.2, 0.092, 0.114, 0.006),
            (-0.05, 0.074, 0.092, 0.018),
            (-0.28, 0.042, 0.05, 0.032),
            (-0.4, 0.028, 0.032, 0.036),
        ],
        "Orlan grey",
        "Orlan fuselage",
        4,
        48,
        exponent=0.78,
    )
    hull.band(0.79, 0.008, "Orlan shade")
    hull.band(0.62, 0.004, "Steel")
    hull.band(-0.08, 0.004, "Steel")
    hull.hatch(0.66, 0.76, 1.05, 2.09, "Orlan grey", "Orlan shade")
    hull.hatch(-0.25, -0.1, 1.15, 1.99, "Caution", "Orlan shade")
    hull.panel("Belly shade", -0.2, 0.78, -2.25, -0.89, "Orlan shade")
    for d, a in [(1, 0), (-1, pi)]:
        for k in range(6):
            x = 0.83 - 0.014 * k
            hull.panel("Cooling slot", x - 0.004, x + 0.004, a - 0.4, a + 0.4, "Sole", 0.003)
        hull.hatch(0.08, 0.36, a - 0.45, a + 0.45, "Orlan grey", "Orlan shade")
        side_words(g, hull, "ORLAN-10", 0.19, 0.555, -0.02, d, "Ink")
        g.tube("Exhaust", (0.84, 0.07 * d, -0.06), (0.7, 0.085 * d, -0.085), 0.011, "Charcoal", 0.009, 12)
    # Wing saddle on the spine.
    body(g, 
        [(0.47, 0.02, 0.01, 0.1), (0.4, 0.065, 0.04, 0.115), (0.1, 0.07, 0.045, 0.118), (-0.03, 0.04, 0.02, 0.108),
         (-0.09, 0.01, 0.005, 0.1)],
        "Orlan grey",
        "Wing saddle",
        3,
        32,
        exponent=0.7,
    )
    for d in (-1, 1):
        wing = g.wing(
            [
                (0.004, 0.42, 0.31, 0.15, 0.033),
                (0.72, 0.42, 0.31, 0.165, 0.031),
                (1.42, 0.38, 0.205, 0.2, 0.021),
                (1.53, 0.365, 0.165, 0.205, 0.016),
                (1.55, 0.35, 0.13, 0.206, 0.012),
            ],
            "Orlan grey",
            d,
            "High wing",
            "Orlan shade",
        )
        wing.seams(0.76, [0.08, 0.72, 1.4], "Orlan shade", "Orlan grey")
        wing.seams(0.76, [0.08, 0.72, 1.4], "Orlan shade", "Orlan grey", -1)
        wing.stripe(0.715, 0.725, 0.02, 0.98, "Orlan shade")
        wing.stripe(0.715, 0.725, 0.02, 0.98, "Orlan shade", -1)
        wing.stripe(0.08, 1.5, 0.02, 0.06, "Orlan shade")
        x, y, z = wing.at(1.55, 0.4)
        g.ball("Tip light", (x, y, z), (0.02, 0.006, 0.007), "Red" if d > 0 else "Jade", 14, 8)
    # Tail boom and conventional tail.
    g.tube("Tail boom", (-0.38, 0, 0.036), (-0.98, 0, 0.042), 0.025, "Orlan grey", 0.017, 24)
    for t in (-0.55, -0.72):
        g.tube("Boom joint", (t, 0, 0.038), (t - 0.01, 0, 0.038), 0.025, "Orlan shade", n=24)
    for d in (-1, 1):
        stab = g.wing(
            [(0.004, -0.79, 0.2, 0.04, 0.014), (0.33, -0.82, 0.15, 0.04, 0.011), (0.39, -0.84, 0.11, 0.04, 0.009)],
            "Orlan grey",
            d,
            "Tailplane",
            "Orlan shade",
        )
        stab.stripe(0.03, 0.36, 0.7, 0.98, "Orlan shade")
        stab.stripe(0.03, 0.36, 0.7, 0.98, "Orlan shade", -1)
    fin = g.wing(
        [(0.04, -0.72, 0.26, 0, 0.015), (0.2, -0.8, 0.19, 0, 0.012), (0.33, -0.88, 0.13, 0, 0.009)],
        "Orlan grey",
        1,
        "Fin",
        "Orlan shade",
        True,
    )
    fin.stripe(0.06, 0.3, 0.72, 0.98, "Orlan shade", 1)
    fin.stripe(0.06, 0.3, 0.72, 0.98, "Orlan shade", -1)
    flag(fin, 0.17, 0.27, 0.12, 0.55, ["Mark", "Front RU blue", "Front RU red"], (1, -1))
    g.tube("Boom end", (-0.98, 0, 0.042), (-1.0, 0, 0.042), 0.017, "Orlan shade", 0.008, 16)
    # Nose engine, spinner and two-blade tractor prop.
    g.tube("Prop hub", (0.92, 0, 0.005), (0.97, 0, 0.005), 0.03, "Charcoal", 0.026, 20)
    g.prop((0.985, 0, 0.005), 0.25, "X", 1, offset=0.9)
    g.ball("Spinner", (1.0, 0, 0.005), (0.045, 0.028, 0.028), "Orlan shade", 20, 10)
    # Sensor pod, antennas and belly skid.
    g.globe(0.36, -0.19, 0.85, "Orlan grey")
    g.tube("GPS dome", (0.0, 0, 0.13), (0.0, 0, 0.145), 0.03, "Porcelain", 0.024, 20)
    for x, h in [(-0.5, 0.17), (-0.66, 0.13)]:
        g.tube("Whip antenna", (x, 0, 0.055), (x - 0.04, 0, 0.055 + h), 0.005, "Sole", 0.003, 8)
    g.tube("Belly antenna", (-0.25, 0, -0.03), (-0.3, 0, -0.1), 0.006, "Sole", 0.004, 8)
    g.box("Belly skid", (0.1, 0, -0.118), (0.32, 0.05, 0.016), "Orlan shade", 0.006)
    g.box("Catapult shoe", (-0.12, 0, -0.06), (0.1, 0.04, 0.03), "Charcoal", 0.008)


def leleka(g):
    # Ukrainian DeViRo Leleka-100: compact pod, broad high wing, V-tail, rear pusher prop.
    hull = body(g, 
        [
            (0.6, 0.02, 0.022, 0.0),
            (0.57, 0.058, 0.06, 0.0),
            (0.5, 0.083, 0.085, 0.002),
            (0.3, 0.096, 0.1, 0.006),
            (0.02, 0.09, 0.094, 0.012),
            (-0.25, 0.06, 0.064, 0.022),
            (-0.5, 0.036, 0.038, 0.026),
            (-0.58, 0.03, 0.03, 0.026),
        ],
        "Leleka grey",
        "Leleka fuselage",
        4,
        48,
        exponent=0.85,
    )
    hull.band(0.46, 0.004, "Leleka graphite")
    hull.band(-0.12, 0.004, "Leleka graphite")
    hull.panel("Nose cap", 0.5, 0.6, -pi, pi, "Leleka graphite", 0.001)
    hull.hatch(-0.06, 0.12, 1.15, 1.99, "Leleka grey", "Leleka graphite")
    hull.hatch(0.33, 0.44, 1.2, 1.94, "Leleka graphite", "Leleka graphite")
    hull.panel("Belly", -0.3, 0.45, -2.35, -0.79, "Leleka graphite")
    for d, a in [(1, 0), (-1, pi)]:
        side_words(g, hull, "LELEKA-100", 0.2, -0.3, 0.0, d, "Mark")
        # Blue over yellow: on the -Y flank the upper half lies below pi.
        up, down = ((a + 0.01, a + 0.2), (a - 0.2, a - 0.01)) if d > 0 else ((a - 0.2, a - 0.01), (a + 0.01, a + 0.2))
        hull.panel("Flag blue", 0.3, 0.38, *up, "Front UA blue", 0.0024)
        hull.panel("Flag yellow", 0.3, 0.38, *down, "Front UA yellow", 0.0024)
    for d in (-1, 1):
        wing = g.wing(
            [
                (0.004, 0.22, 0.345, 0.098, 0.036),
                (0.48, 0.21, 0.325, 0.108, 0.033),
                (1.02, 0.15, 0.225, 0.132, 0.024),
                (1.13, 0.12, 0.165, 0.138, 0.018),
                (1.17, 0.095, 0.11, 0.14, 0.012),
            ],
            "Leleka grey",
            d,
            "Broad wing",
            "Leleka graphite",
        )
        wing.seams(0.74, [0.07, 0.5, 1.06], "Leleka graphite", "Leleka grey")
        wing.seams(0.74, [0.07, 0.5, 1.06], "Leleka graphite", "Leleka grey", -1)
        wing.stripe(0.07, 1.1, 0.02, 0.07, "Leleka graphite")
        wing.stripe(1.08, 1.1, 0.04, 0.95, "Front UA yellow")
        wing.stripe(1.1, 1.12, 0.04, 0.95, "Front UA blue")
        body(g, 
            [(0.25, 0.01, 0.008, 0.09), (0.17, 0.035, 0.03, 0.098), (-0.04, 0.03, 0.028, 0.095),
             (-0.12, 0.006, 0.006, 0.09)],
            "Leleka grey",
            "Wing root",
            3,
            24,
            0.05 * d,
            0.8,
        )
        # V-tail: a lifting surface whose height grows with span.
        tail = g.wing(
            [
                (0.008, -0.33, 0.17, 0.03, 0.013),
                (0.12, -0.37, 0.14, 0.03 + 0.12 * 0.8, 0.011),
                (0.27, -0.43, 0.095, 0.03 + 0.27 * 0.8, 0.008),
                (0.29, -0.445, 0.07, 0.03 + 0.29 * 0.8, 0.006),
            ],
            "Leleka grey",
            d,
            "V-tail",
            "Leleka graphite",
        )
        tail.stripe(0.03, 0.26, 0.72, 0.98, "Leleka graphite")
        tail.stripe(0.03, 0.26, 0.72, 0.98, "Leleka graphite", -1)
        flag(tail, 0.14, 0.26, 0.05, 0.68, ["Front UA blue", "Front UA yellow"], (1, -1))
    # Rear electric motor and pusher prop.
    g.tube("Motor fairing", (-0.57, 0, 0.026), (-0.62, 0, 0.026), 0.03, "Leleka graphite", 0.026, 24)
    g.tube("Motor bell", (-0.62, 0, 0.026), (-0.645, 0, 0.026), 0.026, "Bolt", 0.022, 24)
    g.prop((-0.655, 0, 0.026), 0.17, "X", -1, offset=0.3)
    g.ball("Spinner", (-0.665, 0, 0.026), (0.03, 0.018, 0.018), "Leleka graphite", 18, 8)
    # Gimbal under the nose, antennas and belly skid.
    g.globe(0.3, -0.155, 0.72, "Leleka graphite")
    g.tube("GPS dome", (-0.05, 0, 0.12), (-0.05, 0, 0.132), 0.026, "Porcelain", 0.02, 20)
    g.tube("Whip antenna", (-0.32, 0, 0.07), (-0.37, 0, 0.21), 0.004, "Sole", 0.0025, 8)
    g.box("Belly skid", (0.05, 0, -0.098), (0.4, 0.04, 0.014), "Leleka graphite", 0.006)
    g.tube("Pitot", (0.45, 0.07, -0.04), (0.6, 0.07, -0.04), 0.004, "Steel", n=8)


def shark(g):
    # Ukrainian Ukrspecsystems Shark: long high wing, twin booms, inverted V-tail, pusher motor.
    pod = body(g, 
        [
            (0.8, 0.02, 0.02, -0.005),
            (0.76, 0.066, 0.064, -0.004),
            (0.64, 0.098, 0.096, 0.0),
            (0.38, 0.11, 0.112, 0.008),
            (0.06, 0.106, 0.106, 0.016),
            (-0.15, 0.072, 0.076, 0.022),
            (-0.28, 0.044, 0.046, 0.026),
            (-0.31, 0.036, 0.036, 0.026),
        ],
        "Shark grey",
        "Shark pod",
        4,
        48,
        exponent=0.82,
    )
    pod.panel("Nose cap", 0.68, 0.8, -pi, pi, "Shark charcoal", 0.001)
    pod.band(0.68, 0.004, "Steel")
    pod.band(0.2, 0.004, "Steel")
    pod.band(-0.12, 0.004, "Steel")
    pod.hatch(0.36, 0.56, 1.1, 2.04, "Shark grey", "Steel")
    pod.hatch(-0.1, 0.12, 1.2, 1.94, "Caution", "Steel")
    pod.panel("Belly", -0.2, 0.68, -2.3, -0.84, "Shark charcoal")
    for d, a in [(1, 0), (-1, pi)]:
        side_words(g, pod, "SHARK", 0.2, 0.36, -0.005, d, "Shark charcoal")
        pod.hatch(-0.05, 0.14, a - 0.36, a + 0.36, "Shark grey", "Steel")
        for k in range(5):
            x = -0.16 + 0.016 * k
            pod.panel("Cooling slot", x - 0.005, x + 0.005, a - 0.22, a + 0.22, "Sole", 0.003)
    body(g, 
        [(0.42, 0.02, 0.01, 0.1), (0.34, 0.07, 0.04, 0.115), (0.0, 0.075, 0.045, 0.12), (-0.1, 0.03, 0.018, 0.11)],
        "Shark grey",
        "Wing saddle",
        3,
        32,
        exponent=0.7,
    )
    by = 0.42
    for d in (-1, 1):
        wing = g.wing(
            [
                (0.004, 0.3, 0.3, 0.15, 0.034),
                (0.95, 0.29, 0.28, 0.162, 0.031),
                (1.6, 0.24, 0.18, 0.182, 0.02),
                (1.69, 0.22, 0.14, 0.186, 0.015),
                (1.71, 0.2, 0.1, 0.187, 0.011),
            ],
            "Shark grey",
            d,
            "Long wing",
            "Shark charcoal",
        )
        wing.seams(0.75, [0.06, by - 0.04, by + 0.04, 0.95, 1.6], "Steel", "Shark grey")
        wing.seams(0.75, [0.06, by - 0.04, by + 0.04, 0.95, 1.6], "Steel", "Shark grey", -1)
        wing.stripe(0.06, 1.65, 0.02, 0.06, "Fog")
        wing.stripe(1.55, 1.6, 0.04, 0.95, "Shark charcoal")
        if d > 0:
            flag(wing, 1.2, 1.4, 0.18, 0.62, ["Front UA blue", "Front UA yellow"], along_span=False)
        x, y, z = wing.at(1.71, 0.4)
        g.ball("Tip light", (x, y, z), (0.02, 0.006, 0.007), "Red" if d > 0 else "Jade", 14, 8)
        y = by * d
        zb = 0.135
        g.tube("Tail boom", (0.42, y, zb), (-1.12, y, zb), 0.026, "Shark grey", 0.019, 24)
        g.ball("Boom nose", (0.42, y, zb), (0.07, 0.026, 0.026), "Shark grey", 20, 10)
        g.ball("Boom lamp", (0.48, y, zb), (0.012, 0.012, 0.012), "Frost", 10, 6)
        for t in (-0.2, -0.65):
            g.tube("Boom band", (t, y, zb), (t - 0.012, y, zb), 0.024, "Shark charcoal", n=24)
        g.tube("Boom end", (-1.12, y, zb), (-1.15, y, zb), 0.019, "Shark charcoal", 0.01, 16)
        # Inverted V: each half climbs from its boom to the shared apex.
        tail = g.wing(
            [
                (0.004, -0.9, 0.17, zb + (by - 0.004) * 0.62, 0.012),
                (by - 0.03, -0.88, 0.2, zb + 0.03 * 0.62, 0.014),
                (by, -0.875, 0.21, zb, 0.015),
            ],
            "Shark grey",
            d,
            "Inverted V tail",
            "Shark charcoal",
        )
        tail.stripe(0.03, by - 0.03, 0.74, 0.98, "Shark charcoal")
        tail.stripe(0.03, by - 0.03, 0.74, 0.98, "Shark charcoal", -1)
    # Pusher motor at the end of the pod.
    g.tube("Motor fairing", (-0.3, 0, 0.026), (-0.35, 0, 0.026), 0.034, "Shark charcoal", 0.03, 24)
    g.tube("Motor bell", (-0.35, 0, 0.026), (-0.38, 0, 0.026), 0.03, "Bolt", 0.026, 24)
    g.prop((-0.39, 0, 0.026), 0.24, "X", -1, offset=0.4)
    g.ball("Spinner", (-0.4, 0, 0.026), (0.035, 0.022, 0.022), "Shark charcoal", 18, 8)
    # Gimbal under the pod, antennas, skid.
    g.globe(0.46, -0.18, 0.9, "Shark charcoal")
    g.tube("GPS dome", (0.1, 0, 0.165), (0.1, 0, 0.18), 0.03, "Porcelain", 0.024, 20)
    for x in (-0.02, 0.22):
        g.tube("Whip antenna", (x, 0, 0.165), (x - 0.05, 0, 0.32), 0.005, "Sole", 0.003, 8)
    g.box("Belly skid", (0.25, 0, -0.112), (0.42, 0.05, 0.016), "Shark charcoal", 0.006)


EXHIBITS = {
    "fpv": ("FPV-Quad", fpv),
    "vampire": ("Vampire", vampire),
    "orlan10": ("Orlan-10", orlan10),
    "leleka": ("Leleka-100", leleka),
    "shark": ("Shark", shark),
}
