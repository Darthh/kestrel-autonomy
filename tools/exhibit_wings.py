"""Freehand gallery sculpture in Blender display units, with mesh-based liveries.

Each scene is a decorative exterior in the style of the Kestrel X-BAT exhibit.
The graphic details follow the surface so the same paint survives GLB export.
"""

from itertools import pairwise
from math import pi

PALETTE = {
    "Parchment": "dfded2",
    "Linen": "c8c7bb",
    "Putty": "a5a69d",
    "Ash": "495254",
    "Basalt": "333b3f",
    "Onyx": "252c30",
    "Ochre": "d0a64d",
}


def delta(g, style):
    """Two display sculptures. The panel lines, ports and trim are decorative paint."""
    charcoal = style == "shahed238"
    if charcoal:
        hull, wing, mask, seam, accent = "Ash", "Ash", "Basalt", "Onyx", "Ochre"
        span = 1.246
        profile = [
            (-1.23, 0.105, 0.09, 0.02),
            (-1.08, 0.149, 0.119, 0.027),
            (-0.72, 0.166, 0.145, 0.037),
            (-0.32, 0.169, 0.15, 0.028),
            (0.14, 0.151, 0.128, 0.018),
            (0.56, 0.142, 0.117, 0.01),
            (1.01, 0.129, 0.108, 0.003),
            (1.34, 0.088, 0.081, -0.015),
            (1.53, 0.038, 0.042, -0.027),
            (1.59, 0.004, 0.006, -0.033),
        ]
    else:
        hull, wing, mask, seam, accent = "Parchment", "Parchment", "Linen", "Putty", "Trim"
        span = 1.168
        profile = [
            (-1.245, 0.107, 0.082, 0),
            (-1.136, 0.136, 0.119, 0.006),
            (-0.624, 0.14, 0.136, 0.014),
            (-0.145, 0.15, 0.138, 0.01),
            (0.392, 0.138, 0.122, 0),
            (0.82, 0.141, 0.12, -0.004),
            (1.274, 0.131, 0.104, -0.013),
            (1.445, 0.088, 0.077, -0.024),
            (1.51, 0.052, 0.049, -0.026),
            (1.543, 0.008, 0.009, -0.028),
        ]
    shell = g.body(profile, hull, "Satin centre shell", steps=6, sides=64, exponent=0.93)
    shell.band(0.802, 0.081 if charcoal else 0.049, accent, 0.0016, "Nose livery")
    for dx in (-0.057, 0.057):
        shell.band(0.802 + dx, 0.007, seam, 0.002)
    for x in [-1.047, -0.76, -0.241, 0.32, 1.22]:
        shell.band(x, 0.004, seam, 0.0013)
    if charcoal:
        shell.band(1.124, 0.764, "Basalt", 0.0008, "Graphite nose")
        shell.band(1.398, 0.005, "Trim", 0.002, "Nose join")
        shell.band(0.806, 0.078, accent, 0.0027, "Ochre band")
        shell.band(0.865, 0.012, "Caution", 0.0028)
    for d in (-1, 1):
        mid = 0 if d > 0 else pi
        for x in (-0.663, -0.172, 0.422):
            shell.hatch(x, x + 0.121, mid - 0.202, mid + 0.202, mask, seam)
        for j in range(4):
            shell.panel(
                "Fine stencil", 0.552 + 0.019 * j, 0.562 + 0.019 * j, mid - 0.193, mid + 0.127, seam, 0.003
            )
        # Looped section changes keep the delicate seam paint glued to the model.
        rows = [
            (0.026, 0.965, 2.052, -0.018, 0.115),
            (0.17, 0.692, 1.807, -0.013, 0.096),
            (0.304, 0.46, 1.577, -0.009, 0.083),
            (0.79, -0.326, 0.855, -0.003, 0.054),
            (span - 0.041, -0.821, 0.402, 0.001, 0.04),
            (span, -0.873, 0.355, 0.002, 0.028),
        ]
        w = g.wing(rows, wing, d, "Swept panel", seam, borders=[span * 0.44, span * 0.8])
        for i, (a, b) in enumerate(pairwise(rows)):
            a, b = a[0], b[0]
            for face in (1, -1):
                w.stripe(a, b, 0.013, 0.041, mask, face, 0.0018)
                w.stripe(a, b, 0.895, 0.989, seam, face, 0.0019)
                w.stripe(a, b, 0.904, 0.978, mask, face, 0.0031)
                if i > 0:
                    w.stripe(a, b, 0.081, 0.085, seam, face)
            if i >= 1:
                w.stripe(a, a + 0.004, 0.071, 0.925, seam)
                w.stripe(a + 0.01, b - 0.01, 0.724, 0.733, seam)
                w.stripe(a + 0.01, b - 0.01, 0.739, 0.89, mask)
                for yp in [a + 0.029, b - 0.028]:
                    w.stripe(yp, yp + 0.012, 0.867, 0.93, seam, 1, 0.004)
            if i in (2, 3):
                w.stripe(a + 0.033, a + 0.039, 0.18, 0.633, mask, 1, 0.003)
        # Two thin tip plates with inlaid colour blocks and staggered pinstripes.
        p = span * d
        y = p - 0.012 * d
        fin = g.wing(
            [
                (-0.177, -0.963, 0.214, y, 0.009),
                (-0.035, -0.85, 0.365, y, 0.015),
                (0.031, -0.847, 0.372, y, 0.015),
                (0.291, -0.929, 0.264, y, 0.011),
                (0.328, -0.948, 0.243, y, 0.008),
            ],
            mask if charcoal else wing,
            1,
            "Upright tip",
            seam,
            vertical=True,
        )
        for face in (-1, 1):
            for a, b in pairwise(fin.rows):
                fin.stripe(a[0], b[0], 0.787, 0.805, seam, face)
            fin.stripe(0.035, 0.099, 0.15, 0.762, mask, face)
            for i, color in enumerate(("Red", "Porcelain", "Jade")):
                fin.stripe(0.209 + i * 0.023, 0.232 + i * 0.023, 0.09, 0.725, color, face, 0.0027)
            fin.stripe(0.146, 0.158, 0.18, 0.653, seam, face)
        # Skin-following miniature paintwork.
        for j in range(4):
            w.stripe(0.432 + 0.014 * j, 0.437 + 0.014 * j, 0.218, 0.273, seam, 1, 0.003)
        if charcoal:
            w.stripe(0.951, 0.971, 0.197, 0.503, "Ochre", 1, 0.003)
            w.stripe(0.977, 0.982, 0.197, 0.503, "Ochre", 1, 0.003)
        else:
            for yp in (0.516, 0.572, 0.628):
                w.stripe(yp, yp + 0.019, 0.828, 0.89, "Putty", 1, 0.004)
    # Small raised details with a continuous painted spine.
    shell.hatch(0.083, 0.244, 1.235, 1.906, mask, seam)
    shell.hatch(0.383, 0.578, 1.16, 1.982, hull, seam)
    if charcoal:
        g.body(
            [
                (-1.274, 0.095, 0.076, 0.114),
                (-1.112, 0.132, 0.114, 0.136),
                (-0.866, 0.157, 0.144, 0.154),
                (-0.547, 0.162, 0.123, 0.16),
                (-0.356, 0.137, 0.082, 0.157),
                (-0.121, 0.052, 0.04, 0.16),
            ],
            "Basalt",
            "Raised dorsal silhouette",
            sides=48,
        )
        g.ball("Graphite inset", (-0.377, 0, 0.222), (0.086, 0.108, 0.038), "Onyx")
        g.tube("Pewter trim", (-1.255, 0, 0.114), (-1.322, 0, 0.114), 0.101, "Pewter", 0.09, 40)
        g.tube("Flat black inlay", (-1.323, 0, 0.114), (-1.327, 0, 0.114), 0.08, "Carbon", n=40)
        for d in (-1, 1):
            for j in range(6):
                g.box("Inset ticks", (-0.86 + j * 0.035, d * 0.155, 0.141), (0.016, 0.01, 0.041), "Onyx", 0.003)
    else:
        x = profile[0][0]
        g.tube("Aft collar", (x + 0.03, 0, 0), (x - 0.056, 0, 0), 0.102, "Trim", 0.084, 32)
        g.tube("Inset ring", (x - 0.056, 0, 0), (x - 0.093, 0, 0), 0.083, "Bolt", 0.056, 32)
        g.prop((x - 0.128, 0, 0), 0.32, "X", 1, blades=2, offset=0.63)
        g.ball("Spinner", (x - 0.153, 0, 0), (0.052, 0.038, 0.038), "Charcoal")
        for d in (-1, 1):
            g.box("Shoulder block", (x + 0.038, 0.131 * d, 0.012), (0.175, 0.081, 0.107), "Charcoal", 0.018)
            for i in range(5):
                g.box(
                    "Silver rib",
                    (x - 0.021 + 0.026 * i, 0.132 * d, 0.016),
                    (0.009, 0.088, 0.112),
                    "Pewter",
                    0.003,
                )
        g.body(
            [
                (-1.157, 0.041, 0.049, 0.074),
                (-0.995, 0.117, 0.088, 0.095),
                (-0.793, 0.136, 0.076, 0.126),
                (-0.634, 0.086, 0.041, 0.137),
                (-0.455, 0.035, 0.014, 0.152),
            ],
            hull,
            "Top fairing",
            sides=40,
        )
        shell.hatch(-0.381, -0.028, 1.166, 1.976, mask, seam)


EXHIBITS = {
    "shahed238": ("Shahed-238", lambda g: delta(g, "shahed238")),
    "shahed136": ("Shahed-136", lambda g: delta(g, "shahed136")),
}
