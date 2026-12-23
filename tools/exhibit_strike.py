"""Kestrel gallery sculptures: strike group. Unarmed exteriors in arbitrary Blender units.

Shapes follow public photos and descriptions only. Noses are plain fairings or
sensor windows; there are no payloads or internal parts.
"""

from math import pi

PALETTE = {
    "Strike plywood": "b98d5a",
    "Gerbera foam": "e3e1d6",
    "Gerbera shade": "c9c7bb",
    "Gerbera tape": "8e9396",
}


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


EXHIBITS = {
    "gerbera": ("Gerbera", gerbera),
}
