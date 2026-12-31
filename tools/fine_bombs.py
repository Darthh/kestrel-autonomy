"""The GBU-39/B Small Diameter Bomb and the BRU-61/A rack that carries four, for the jets of Florida Sim.

Lengths and widths are the published ones: the bomb is 1.80 m long and 0.19 m wide with wings of 1.38 m, and the rack 3.6 m long. The rest is
drawn after U.S. Air Force photographs and is an outside only. 1 unit is 1 m, nose to +X.
"""

from math import cos, pi, sin, tau

from mathutils import Vector

import fighter_kit as f

PALETTE = {
    "SdbGrey": "868d91", "SdbSeam": "4d5357", "SdbBand": "d2a72c", "SdbSteel": "a7abac", "SdbDark": "2c3033", "SdbWing": "9aa1a4", "SdbInk": "24272a", "SdbPatch": "b9b4a2", "SdbRack": "a3aaad",
}
FINISH = {"SdbSteel": (1, 0.34, 0), "SdbGrey": (0.05, 0.46, 0.2)}
CLEAR = {}

# Metres from the middle, and half the width there.
BODY = [(0.900, 0.003), (0.888, 0.012), (0.860, 0.024), (0.800, 0.042), (0.720, 0.060), (0.620, 0.076), (0.520, 0.087), (0.420, 0.093), (0.300, 0.095), (-0.600, 0.095), (-0.720, 0.093), (-0.840, 0.086), (-0.895, 0.080), (-0.900, 0.074)]
TIP = 0.69     # m from the middle to where the two wings of a side meet
AHEAD, BEHIND = 0.35, -0.45  # their hinges
LONG = ((AHEAD - BEHIND) ** 2 / 4 + (TIP - 0.03) ** 2) ** 0.5


def ring(x, r, n=28, square=2.7):
    """A section between a circle and a square, rounder towards the nose."""
    e = 2 / (2 + (square - 2) * min(1, r / 0.09) ** 2)
    way = lambda v: (abs(v) ** e) * (1 if v >= 0 else -1)
    return [(x, r * way(cos(tau * i / n + pi / n)), r * way(sin(tau * i / n + pi / n))) for i in range(n)]


def half(x):
    """Half the body's width at a place along it."""
    for (a, p), (b, q) in zip(BODY, BODY[1:]):
        if b <= x <= a:
            return p + (q - p) * (a - x) / (a - b)
    return 0.0


def wing(g, name, side, z, root, way):
    """A thin blade that lies along the body, from its hinge to the tip."""
    rows = []
    for t in (0, 0.03, 0.25, 0.5, 0.75, 0.97, 1.0):
        chord, thick = 0.036 - 0.014 * t, (0.0058 - 0.0022 * t) * (0.35 if t in (0, 1.0) else 1)
        rows.append([(root + way * LONG * t, side * 0.03 + chord * c, z + thick * u) for c, u in ((-1, 0), (-0.55, 0.8), (0, 1), (0.55, 0.8), (1, 0), (0.55, -0.8), (0, -1), (-0.55, -0.8))])
    g.loft(name, rows, "SdbWing", flip=way > 0)


def gbu39(g):
    g.loft("Case", [ring(x, r) for x, r in BODY], "SdbGrey", flip=True)
    for x, wide, paint, lift in ((0.470, 0.032, "SdbBand", 0.0012), (0.618, 0.004, "SdbSeam", 0.0009), (0.250, 0.004, "SdbSeam", 0.0009), (-0.560, 0.004, "SdbSeam", 0.0009), (-0.640, 0.004, "SdbSeam", 0.0009), (-0.845, 0.012, "SdbDark", 0.0012)):
        g.loft("Band", [ring(x + wide / 2, half(x + wide / 2) + lift), ring(x - wide / 2, half(x - wide / 2) + lift)], paint, caps=False, flip=True)
    g.loft("Nose", [ring(x, r + 0.0008) for x, r in BODY[:3]], "SdbSteel", flip=True)
    # The wing kit on its back, with the slots the wings come out of.
    back = [(0.56, 0.004, 0.092), (0.50, 0.034, 0.112), (0.42, 0.050, 0.128), (-0.50, 0.050, 0.128), (-0.58, 0.040, 0.116), (-0.63, 0.008, 0.094)]
    g.loft("Wing kit", [[(x, -w, 0.06), (x, w, 0.06), (x, w, top - 0.012), (x, 0.72 * w, top), (x, -0.72 * w, top), (x, -w, top - 0.012)] for x, w, top in back], "SdbGrey", flip=True)
    for y in (-0.051, 0.051):
        g.box("Slot", (-0.05, y, 0.112), (0.78, 0.0016, 0.008), "SdbDark")
    for x in (AHEAD, BEHIND):
        for y in (-0.03, 0.03):
            g.tube("Hinge pin", (x, y, 0.126), (x, y, 0.163), 0.0085, "SdbSteel", n=12)
    for x in (0.14, -0.22):  # what the rack holds on to
        g.box("Lug foot", (x, 0, 0.130), (0.050, 0.022, 0.006), "SdbSteel", 0.002)
    # Four fins at the tail, each on its shaft.
    for k in range(4):
        a = tau * (k + 0.5) / 4
        out, over = Vector((0, cos(a), sin(a))), Vector((0, -sin(a), cos(a)))
        rows = [[Vector((x, 0, 0)) + out * r + over * u for x, u in ((lead, 0), ((lead + trail) / 2, t), (trail, 0), ((lead + trail) / 2, -t))] for r, lead, trail, t in ((0.082, -0.690, -0.835, 0.0062), (0.150, -0.735, -0.850, 0.0046), (0.205, -0.772, -0.862, 0.0028))]
        g.loft("Tail fin", rows, "SdbWing")
        g.tube("Fin shaft", Vector((-0.765, 0, 0)) + out * 0.078, Vector((-0.765, 0, 0)) + out * 0.100, 0.016, "SdbSteel", n=12)
    for k in range(4):  # aerials for the satellites round the tail, and the umbilical's cover
        a = tau * k / 4 + pi / 4
        g.ball("Aerial", (-0.60, 0.090 * cos(a), 0.090 * sin(a)), (0.020, 0.0075, 0.0075), "SdbPatch", 14, 8)
    g.box("Umbilical", (-0.03, 0, 0.1295), (0.060, 0.034, 0.004), "SdbDark", 0.001)
    # Stencils, too small to read: each word a bar.
    for x, z, long in ((0.12, 0.022, 0.16), (0.12, 0.008, 0.11), (0.12, -0.006, 0.14), (-0.30, 0.020, 0.10), (-0.30, 0.006, 0.13)):
        for s in (1, -1):
            g.box("Stencil", (x, s * 0.0953, z), (long, 0.0008, 0.0065), "SdbInk")
    for kind, x, way, z in (("front", AHEAD, -1, 0.140), ("rear", BEHIND, 1, 0.153)):
        for side, s in (("L", 1), ("R", -1)):
            key = f.hinged(g, f"{kind}_{side}", (x, s * 0.03, z), (0, 0, 1))
            with f.moving(g, key):
                wing(g, f"{kind} wing {side}", s, z, x, way)
    f.release(g)


def bru61(g):
    """The rack hangs from its top, which is at 0, and the bombs from its sides. The pylon is for a wing that has none."""
    rows = [(1.80, 0.010, 0.09, 0.10), (1.74, 0.030, 0.065, 0.135), (1.60, 0.048, 0.035, 0.170), (1.35, 0.056, 0.020, 0.195), (-1.50, 0.056, 0.020, 0.195), (-1.72, 0.046, 0.030, 0.165), (-1.82, 0.020, 0.060, 0.120)]
    g.loft("Rack", [[(x, w * y, -(top + (low - top) * t)) for y, t in ((-0.7, 0), (0.7, 0), (1, 0.12), (1, 0.88), (0.7, 1), (-0.7, 1), (-1, 0.88), (-1, 0.12))] for x, w, top, low in rows], "SdbRack", flip=True)
    for x in (1.02, 0.02, -1.02):
        g.loft("Rack seam", [[(x + d, 0.0575 * y, -(0.0185 + 0.178 * t)) for y, t in ((-0.7, 0), (0.7, 0), (1, 0.12), (1, 0.88), (0.7, 1), (-0.7, 1), (-1, 0.88), (-1, 0.12))] for d in (0.003, -0.003)], "SdbSeam", caps=False, flip=True)
    for x in (0.38, -0.38):
        g.box("Lug", (x, 0, -0.012), (0.09, 0.05, 0.036), "SdbSteel", 0.004)
    for x in (0.93, -0.93):
        for s in (1, -1):
            g.box("Ejector", (x, s * 0.075, -0.150), (0.42, 0.060, 0.050), "SdbDark", 0.008)
            for d in (0.15, -0.15):  # the arms that steady a bomb
                g.tube("Sway arm", (x + d, s * 0.055, -0.120), (x + d, s * 0.195, -0.165), 0.010, "SdbSteel", n=8)
                g.tube("Sway pad", (x + d, s * 0.195, -0.160), (x + d, s * 0.195, -0.190), 0.014, "SdbDark", n=10)
    rows = [(0.03, 0.92, -0.92, 0.050), (-0.12, 0.90, -0.86, 0.062), (-0.30, 0.84, -0.78, 0.062), (-0.36, 0.78, -0.74, 0.050)]
    g.loft("Pylon_blade", [[(lead + (trail - lead) * t, w * y, z) for t, y in ((0, 0), (0.06, 0.6), (0.22, 1), (0.72, 1), (1, 0), (0.72, -1), (0.22, -1), (0.06, -0.6))] for z, lead, trail, w in rows], "SdbRack")
    for x in (0.45, 0.0, -0.45):
        g.box("Pylon_seam", (x, 0, -0.20), (0.004, 0.1262, 0.24), "SdbSeam")


EXHIBITS = {"gbu39": ("GBU-39", gbu39), "bru61": ("BRU-61", bru61)}
