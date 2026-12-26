"""The detailed F-16C Fighting Falcon, wheels up and unarmed, as it flies over KestrelBeam.

Outlines are measured from a public-domain three-view drawing and checked against U.S. Air Force photographs: 15.0 m long
without the probe and 9.45 m across the launch rails. 1 unit is 4.3 m.
"""

import math
from math import cos, pi, sin, tau

from mathutils import Matrix, Vector

import fighter_kit as f
import fine_kit as k
from fighter_kit import Cast, Foil, Frame, Skin, both, fasteners, glass, step
from fine_kit import hatch, seams
from fleet_geometry import lerp, sample

PALETTE = {
    **f.PALETTE,
    "ViperGrey": "aab0b3", "ViperDark": "5a6168", "ViperMid": "838a8e", "ViperSeam": "4a5055", "ViperLine": "787e82", "ViperInk": "3a3f44", "ViperGlass": "6b5a2c", "ViperFrame": "4e5357", "ViperTip": "3f4144",
}
FINISH = {**f.FINISH, "ViperGrey": (0.05, 0.42, 0.30), "ViperGlass": (0, 0.04, 1.0)}
CLEAR = {**f.CLEAR, "ViperGlass": 0.34}

ROUND = [90, 88, 86, 84, 55, 25, -5, -20, -42, -66, -90]


oval = lambda *a: f.oval(*a, ROUND)


# From the top middle: three lines on the canopy or spine, the sill, two down the blended shoulder, the strake's edge, two on
# the side and two on the belly.
BODY = [
    oval(0.00, 0.035, 0.035, -0.035), oval(0.12, 0.085, 0.105, -0.060), oval(0.50, 0.235, 0.250, -0.115), oval(1.00, 0.370, 0.390, -0.160), oval(1.50, 0.455, 0.500, -0.190), oval(2.00, 0.525, 0.600, -0.200), oval(2.45, 0.565, 0.680, -0.205),
    (2.57, [(0, 0.705), (0.004, 0.705), (0.008, 0.704), (0.012, 0.703), (0.36, 0.600), (0.545, 0.340), (0.578, 0.110), (0.560, 0.010), (0.460, -0.110), (0.260, -0.190), (0, -0.205)]),
    (2.66, [(0, 0.755), (0.060, 0.748), (0.115, 0.732), (0.150, 0.708), (0.40, 0.590), (0.550, 0.340), (0.585, 0.110), (0.565, 0.010), (0.465, -0.108), (0.265, -0.188), (0, -0.204)]),
    (2.82, [(0, 0.862), (0.115, 0.846), (0.208, 0.790), (0.258, 0.706), (0.45, 0.560), (0.558, 0.335), (0.595, 0.105), (0.572, 0.010), (0.472, -0.105), (0.270, -0.186), (0, -0.202)]),
    (3.10, [(0, 1.035), (0.175, 1.004), (0.315, 0.885), (0.358, 0.703), (0.50, 0.520), (0.575, 0.325), (0.635, 0.110), (0.585, 0.030), (0.490, -0.090), (0.290, -0.178), (0, -0.196)]),
    (3.50, [(0, 1.210), (0.215, 1.166), (0.388, 0.985), (0.412, 0.712), (0.53, 0.500), (0.610, 0.315), (0.720, 0.135), (0.620, 0.045), (0.520, -0.080), (0.310, -0.165), (0, -0.182)]),
    (4.30, [(0, 1.350), (0.240, 1.290), (0.428, 1.075), (0.440, 0.795), (0.55, 0.550), (0.665, 0.320), (0.805, 0.168), (0.680, 0.070), (0.580, -0.060), (0.360, -0.140), (0, -0.155)]),
    (4.90, [(0, 1.340), (0.230, 1.288), (0.402, 1.110), (0.415, 0.905), (0.55, 0.620), (0.720, 0.350), (0.930, 0.182), (0.740, 0.075), (0.620, -0.045), (0.390, -0.128), (0, -0.142)]),
    (5.50, [(0, 1.236), (0.170, 1.200), (0.288, 1.105), (0.322, 1.000), (0.50, 0.720), (0.770, 0.395), (1.075, 0.196), (0.800, 0.080), (0.670, -0.040), (0.420, -0.124), (0, -0.138)]),
    (6.10, [(0, 1.092), (0.075, 1.084), (0.130, 1.066), (0.172, 1.040), (0.43, 0.780), (0.810, 0.415), (1.245, 0.206), (0.880, 0.090), (0.715, -0.070), (0.480, -0.215), (0, -0.250)]),
    (6.50, [(0, 1.000), (0.045, 0.998), (0.090, 0.988), (0.140, 0.965), (0.42, 0.745), (0.845, 0.415), (1.350, 0.212), (0.930, 0.098), (0.745, -0.100), (0.540, -0.400), (0, -0.450)]),
    (7.02, [(0, 0.940), (0.060, 0.936), (0.135, 0.918), (0.235, 0.865), (0.44, 0.690), (0.880, 0.410), (1.410, 0.235), (0.980, 0.110), (0.780, -0.120), (0.640, -0.570), (0, -0.690)]),
    (7.50, [(0, 0.905), (0.070, 0.901), (0.165, 0.885), (0.265, 0.835), (0.45, 0.680), (0.900, 0.415), (1.410, 0.245), (1.000, 0.120), (0.805, -0.130), (0.685, -0.620), (0, -0.758)]),
    (8.50, [(0, 0.890), (0.080, 0.886), (0.180, 0.872), (0.285, 0.825), (0.47, 0.680), (0.905, 0.425), (1.405, 0.255), (1.000, 0.130), (0.820, -0.135), (0.700, -0.620), (0, -0.755)]),
    (9.40, [(0, 0.882), (0.085, 0.878), (0.190, 0.865), (0.300, 0.820), (0.50, 0.680), (0.900, 0.435), (1.400, 0.262), (1.000, 0.138), (0.820, -0.115), (0.680, -0.580), (0, -0.715)]),
    (10.00, [(0, 0.876), (0.090, 0.872), (0.200, 0.858), (0.315, 0.812), (0.52, 0.670), (0.880, 0.435), (1.400, 0.268), (1.000, 0.142), (0.815, -0.100), (0.660, -0.555), (0, -0.690)]),
    (10.06, [(0, 0.875), (0.090, 0.871), (0.200, 0.857), (0.317, 0.811), (0.52, 0.668), (0.840, 0.430), (1.095, 0.280), (0.930, 0.160), (0.805, -0.095), (0.655, -0.550), (0, -0.688)]),
    (11.00, [(0, 0.862), (0.100, 0.857), (0.220, 0.838), (0.340, 0.790), (0.56, 0.625), (0.805, 0.410), (1.092, 0.285), (0.910, 0.170), (0.780, -0.080), (0.605, -0.500), (0, -0.655)]),
    (12.50, [(0, 0.832), (0.110, 0.826), (0.240, 0.800), (0.370, 0.742), (0.58, 0.565), (0.765, 0.385), (1.083, 0.285), (0.870, 0.180), (0.725, -0.050), (0.510, -0.400), (0, -0.535)]),
    (13.20, [(0, 0.800), (0.115, 0.792), (0.245, 0.762), (0.372, 0.700), (0.565, 0.525), (0.735, 0.365), (1.072, 0.275), (0.850, 0.175), (0.690, -0.040), (0.465, -0.355), (0, -0.490)]),
    (13.25, [(0, 0.798), (0.115, 0.790), (0.245, 0.760), (0.372, 0.698), (0.550, 0.520), (0.640, 0.340), (0.672, 0.180), (0.660, 0.080), (0.610, -0.080), (0.440, -0.345), (0, -0.485)]),
    (13.92, [(0.575 * cos(math.radians(a)) * (abs(a) < 89), 0.165 + 0.550 * sin(math.radians(a))) for a in (90, 79, 66, 53, 34, 15, -2, -14, -33, -59, -90)]),
]
SILL = 3
# The intake under the belly, from the plate above its mouth to the point where it has grown into the body.
MOUTH = [
    (4.52, [(0, -0.205), (0.34, -0.193), (0.58, -0.118), (0.722, -0.080), (0.758, -0.250), (0.682, -0.515), (0.436, -0.708), (0, -0.752)]),
    (4.62, [(0, -0.207), (0.34, -0.193), (0.59, -0.112), (0.730, -0.074), (0.774, -0.250), (0.700, -0.525), (0.448, -0.726), (0, -0.770)]),
    (5.20, [(0, -0.200), (0.35, -0.180), (0.60, -0.085), (0.740, -0.045), (0.785, -0.240), (0.715, -0.530), (0.460, -0.735), (0, -0.778)]),
    (6.20, [(0, -0.200), (0.35, -0.150), (0.62, -0.020), (0.755, 0.010), (0.795, -0.200), (0.725, -0.530), (0.470, -0.735), (0, -0.778)]),
    (7.60, [(0, -0.200), (0.35, -0.120), (0.62, 0.020), (0.745, 0.030), (0.775, -0.190), (0.690, -0.540), (0.440, -0.700), (0, -0.745)]),
]


def raked(d, z):
    """The intake's upper lip reaches forward as a plate that keeps the slow air under the nose out."""
    return d - 0.33 * step(-0.46, -0.13, z) * (1 - step(4.5, 5.6, d))


def tone(d, y, z, n):
    """Light grey below, medium on the nose, the fin and along the sides, and dark gunship grey over the back and wings."""
    light, mid, dark = (f.linear(PALETTE[c]) / f.linear(PALETTE["ViperGrey"]) for c in ("ViperGrey", "ViperMid", "ViperDark"))
    wave = f.patchy((d, y, z), 0.8, 4.2) * 0.35
    if z > 1.05 and d > 9.2:  # the fin
        return lerp(mid, dark, 0.16)
    if d < 1.62:
        return lerp(mid, dark, 0.30)  # the radome has worn darker
    side = lerp(light, mid, step(-0.55, 0.05, n.z + wave))
    back = step(4.35, 4.85, d + wave - 0.55 * (z - 0.4)) * step(0.10, 0.42, n.z + wave)
    return lerp(side, dark, back)


rudder = lambda z: 14.57 - (3.34 - z) * 0.672  # its hinge


def airframe(g, at):
    skin, sill = "ViperGrey", SILL
    body = Skin(at, BODY, corners=(sill, 6))
    end = body.period
    front, rear = 2.57, 6.10
    nose = body.shell(g, "Forward fuselage", skin, 0.0, front, every=0.075, ends=("front",))
    middle = body.shell(g, "Cockpit fuselage", skin, front, rear, sill, end / 2, 0.075, True, extra=(2.6, 2.63, 2.7, 2.76))
    aft = body.shell(g, "Aft fuselage", skin, rear, 13.92, every=0.082)
    intake = Skin(lambda d, y, z: at(raked(d, z), y, z), MOUTH, corners=(3,))
    lip = intake.shell(g, "Intake", skin, every=0.09)
    glass(body.shell(g, "Canopy", "ViperGlass", front, rear, -sill, sill, 0.075, crisp=0, extra=(2.6, 2.63, 2.7, 2.76)))
    # The mouth: a rounded lip and a white duct that narrows on its way to the engine.
    ring = [intake.flat(4.52, t / 72 * intake.period) for t in range(72)]
    rings = []
    for d, q, up in ((4.52, 1.0, 0), (4.505, 0.985, 0), (4.525, 0.962, 0), (4.62, 0.940, 0), (4.95, 0.900, 0), (5.7, 0.83, 0.03), (6.6, 0.75, 0.12), (7.4, 0.69, 0.22)):
        c = Vector((0, -0.42))
        rings.append([at(raked(d, p.y), *(c + (p - c) * q + Vector((0, up)))) for p in ring])
    f.duct(g, "Intake duct", rings, fan=0.30 * at.s)
    k.crisp(g.loft("Diverter", [[at(d, y * w, z) for y, z in ((1, -0.10), (1, -0.26), (-1, -0.26), (-1, -0.10))] for d, w in ((4.75, 0.02), (5.3, 0.22), (6.3, 0.42))], "ViperDark"))
    # Wings, tail and the two fins below.
    parts = [nose, middle, aft, lip]
    wings, planes = [], []
    for s in (1, -1):
        wing = Foil(g, at, "Wing", [(1.05, 6.71, 4.21, 0.255, 0.042), (1.41, 7.02, 3.90, 0.262, 0.041), (4.48, 9.70, 1.22, 0.275, 0.040)], skin, sign=s, every=0.13)
        wings.append(wing)
        plane = Foil(g, at, "Tailplane", [(0.0, 12.02, 2.54, 0, 0.050), (1.52, 13.385, 1.175, 0, 0.038), (1.62, 13.475, 1.08, 0, 0.036), (1.69, 13.54, 0.90, 0, 0.030), (1.715, 13.60, 0.72, 0, 0.018)], skin, (1.08, 0.225), math.radians(-10), s, 0.13)
        planes.append(plane)
        parts += [wing.flap(g, "flaperon", 1.15, 3.50, 10.026, 10.496), wing.flap(g, "slat", 1.47, 4.44, 7.683, 9.985, lead=True), wing.obj, plane.obj]
        plane.turning(g, "tail", 13.05)
        fin = Foil(g, at, "Ventral fin", [(0.0, 10.48, 1.54, 0, 0.040), (0.62, 10.87, 1.16, 0, 0.030)], skin, (0.52, -0.50), math.radians(-75), s, 0.13)
        seams(g, fin.on(1), [[(10.80, 0.10), (12.0, 0.08)]], 0.0016, "ViperSeam")
        # The split speed brakes on the shelf beside the nozzle.
        for up in (1, -1):
            z = lambda t, up=up: 0.225 + up * lerp(0.135, 0.030, t)
            box = Skin(at, [(d, [(0.695, 0.225 + up * 0.004), (0.695, z(t)), (1.02, z(t) - up * 0.045), (1.068, 0.225 + up * 0.030), (1.068, 0.225 + up * 0.004)]) for d, t in ((13.20, 0), (13.8, 0.5), (14.36, 1))], corners=(0, 1, 2, 3, 4), closed=True, steps=2)
            leaf = f.hinged(g, f"brake_{'L' if s > 0 else 'R'}{'U' if up > 0 else 'D'}", at(13.22, s * 0.88, 0.225 + up * 0.10), (0, up, 0))
            with f.moving(g, leaf), k.placed(g, Matrix.Diagonal((1, s, 1, 1))):
                brake = box.shell(g, "Speed brake", skin, every=0.12, ends=("front", "back"))
                k.recalc(brake)
                for t in (0.12, 0.30, 0.48, 0.66, 0.84):  # the teeth where the halves meet
                    g.box("Brake hinge", at(13.26, lerp(0.70, 1.06, t), 0.225 + up * 0.10), (0.018, 0.012, 0.010), "ViperFrame")
        f.rail(g, at, 8.57, 11.18, 4.58, 0.275, 0.085, skin, s)
    fin = Foil(g, at, "Fin", [(1.20, 11.26, 2.70, 0, 0.055), (1.37, 11.45, 2.59, 0, 0.053), (3.36, 13.66, 1.28, 0, 0.034), (3.45, 13.76, 1.27, 0, 0.045), (3.53, 13.85, 1.15, 0, 0.040)], skin, lean=pi / 2, every=0.13)
    parts.append(fin.flap(g, "rudder", 1.45, 3.31, rudder(1.45), rudder(3.31)))
    base = Skin(at, [(9.30, [(0, 0.885), (0.012, 0.880), (0.020, 0.860), (0.022, 0.80)]), (10.3, [(0, 1.135), (0.035, 1.12), (0.055, 1.02), (0.075, 0.80)]), (11.40, [(0, 1.415), (0.070, 1.395), (0.105, 1.20), (0.140, 0.76)]),
                     (12.4, [(0, 1.405), (0.105, 1.385), (0.145, 1.18), (0.170, 0.72)]), (13.6, [(0, 1.395), (0.110, 1.375), (0.150, 1.15), (0.165, 0.66)]), (14.02, [(0, 1.385), (0.095, 1.36), (0.120, 1.13), (0.120, 0.88)]), (14.15, [(0, 1.32), (0.060, 1.30), (0.075, 1.13), (0.060, 0.95)])], corners=(3,))
    root = base.shell(g, "Fin root", skin, every=0.10, ends=("back",))
    f.nozzle(g, at, 0, 0.165, [(13.90, 0.545), (14.02, 0.540), (14.20, 0.515), (14.42, 0.465), (14.66, 0.400)], [(14.645, 0.385), (14.40, 0.365), (14.15, 0.335), (13.85, 0.350), (13.45, 0.400)], 12)
    seams(g, body.point, [[(13.90, i * end / 60) for i in range(61)]], 0.0060, "JetBurnt", 0.0010)
    return body, intake, base, wings, planes, fin, parts, root


def cockpit(g, at, body):
    f.tub(g, body, SILL, 2.60, 6.08, [(2.60, 0.66), (3.05, 0.60), (3.30, 0.05), (4.75, 0.05), (4.95, 0.78), (6.08, 0.98)])
    f.dash(g, at, 3.36, 0.83, 0.62, 0.42, 2, 0.42)
    f.consoles(g, at, 3.42, 4.72, 0.52, 0.24, 0.42, side_stick=True)
    f.seat(g, at, 4.18, 0.20, 0.50)
    g.box("Canopy sill", at(5.35, 0, 0.90), (0.9 * at.s, 0.34 * at.s, 0.10 * at.s), "JetPanel", 0.01)
    g.box("Avionics deck", at(5.15, 0, 0.98), (0.35 * at.s, 0.26 * at.s, 0.10 * at.s), "JetTub", 0.008)
    on, sill = body.point, SILL
    frame = "ViperFrame"
    # The strip the bubble stands in, and the arch behind the pilot's head.
    for s in (1, -1):
        seams(g, on, [[(d, s * (sill + 0.10)) for d in [2.58, 2.60, 2.63, 2.68, 2.75, *(2.82 + 0.07 * i for i in range(47))]]], 0.0135, frame, 0.0016, 0.03, "Canopy frame")
        seams(g, on, [[(d, s * (sill + 0.26)) for d in [2.66 + 0.07 * i for i in range(49)]]], 0.0020, "ViperSeam", 0.0014)
    seams(g, on, [[(lerp(5.42, 5.02, abs(t) / sill), t) for t in [lerp(-sill, sill, i / 40) for i in range(41)]]], 0.0190, frame, 0.0016, 0.03, "Canopy arch")


def lines(g, at, body, intake, base, wings, planes, fin, parts, root):
    seam, line, dark = "ViperSeam", "ViperLine", "ViperInk"
    whole = Cast(at, parts)
    hull = Cast(at, [parts[0], parts[1], parts[2], parts[3]])
    top, below = whole.top, whole.below
    on, end = body.point, body.period
    round_ = lambda d, a=0.0, b=None, n=70: [(d, lerp(a, end if b is None else b, i / n)) for i in range(n + 1)]
    # Joints right round the nose, and on the back and belly.
    seams(g, on, [round_(1.62)], 0.0032, dark)
    seams(g, on, [round_(1.68), round_(2.22, 3.6, end - 3.6)], 0.0016, seam)
    fasteners(g, on, [(1.75, lerp(0, end, i / 44)) for i in range(44)], 0.0013, seam)
    seams(g, top, [[(d, y) for y in [lerp(-w, w, i / 30) for i in range(31)]] for d, w in ((6.75, 1.36), (7.38, 1.39), (7.88, 1.39), (9.15, 1.39), (10.02, 1.38), (10.88, 1.07), (11.90, 1.07), (12.44, 1.06), (12.85, 0.74))], 0.0019, seam)
    seams(g, top, [p for path in ([(6.75, 0.50), (7.88, 0.62), (10.02, 0.62)], [(7.88, 0.215), (9.15, 0.215)], [(10.02, 0.79), (12.44, 0.79)], [(10.88, 0.50), (12.44, 0.50)], [(5.0, 0.86), (6.75, 1.16), (8.10, 1.08), (10.02, 1.08)], [(12.85, 0.35), (13.85, 0.35)]) for p in both(path)], 0.0017, seam)
    fasteners(g, top, [(d, f_ * y) for y, a, b in ((0.66, 7.95, 9.95), (0.83, 10.1, 12.4), (1.12, 7.45, 9.95)) for d in [lerp(a, b, i / 26) for i in range(27)] for f_ in (1, -1)], 0.0012, line)
    for d, w in ((7.55, 0.95), (8.35, 0.95), (9.6, 0.95), (11.4, 0.70), (12.7, 0.45)):
        fasteners(g, top, [(d, lerp(-w, w, i / 34)) for i in range(35)], 0.0012, line)
    # The refuelling slipway behind the canopy, with its guide lines.
    seams(g, top, [[(8.34, 0.115), (8.98, 0.185), (9.06, 0.15), (9.06, -0.15), (8.98, -0.185), (8.34, -0.115), (8.34, 0.115)], [(8.98, 0.185), (8.98, -0.185)]], 0.0030, dark)
    seams(g, top, [p for p in both([(6.70, 0.20), (8.20, 0.20)])] + [[(7.4 + 0.22 * i, -0.13), (7.4 + 0.22 * i, 0.13)] for i in range(4)], 0.0040, "ViperGrey", 0.0016)
    for s in (1, -1):
        side = hull.side(s)
        for path in ([(2.2, 0.32), (2.55, 0.34)], [(6.1, 0.72), (7.7, 0.62), (12.4, 0.60)], [(6.62, 0.86), (6.62, 0.48)], [(7.77, 0.80), (7.77, 0.45)], [(9.02, 0.80), (9.02, 0.45)]):
            seams(g, side, [path], 0.0017, seam)
        for d0, d1, z0, z1 in ((1.90, 2.45, 0.02, 0.36), (2.62, 3.25, 0.18, 0.44), (3.35, 4.05, 0.26, 0.50), (6.72, 7.35, 0.50, 0.70), (10.3, 10.9, 0.44, 0.60), (11.3, 12.1, 0.40, 0.58), (8.2, 8.9, -0.52, -0.22), (9.4, 10.2, -0.50, -0.16), (10.5, 11.4, -0.42, -0.06), (11.7, 12.5, -0.34, 0.02)):
            hatch(g, side, d0, d1, z0, z1, seam, line, (6, 3), 0.14, 0.0017, r=0.0012)
        seams(g, side, [[(5.35, -0.16), (5.35, -0.70)], [(5.95, -0.16), (5.95, -0.70)]], 0.0019, seam)
        # Lettering, the rescue arrow and the star on each side.
        k.insignia(g, hull.mark(11.45, 0.53, "side", s), 0.16 * at.s, "ViperInk", "ViperLine", gap=0.0012, bend=3)
        f.lettering(g, "RESCUE", hull.mark(2.98, 0.33, "side", s), 0.30 * at.s, dark)
        for d, z in ((2.02, 0.12), (1.86, 0.30)):  # air-data cones on the nose
            p = side(d, z)
            f.vane(g, p, (0.004, s * 0.012, 0), 0.030, 0.0030)
        for i in range(4):  # gills beside the gun and the environmental exhaust
            seams(g, side, [[(5.95 + 0.10 * i, 0.47), (6.00 + 0.10 * i, 0.38)]], 0.0050, "JetBlack", 0.0012)
        fasteners(g, side, [(lerp(6.2, 12.3, i / 60), 0.655 - 0.007 * i / 6) for i in range(61)], 0.0012, line)
        # The formation lights: on the nose, the body's side and the fin.
        f.strip(g, side, 2.70, 0.05, 3.10, 0.05, 0.012)
        f.strip(g, side, 12.45, 0.48, 13.0, 0.46, 0.012)
        f.lamp(g, side(4.78, -0.42), 0.009, "JetRed" if s > 0 else "JetGreen")
    # The belly: nose and main wheel doors, shut, and the hardpoint between them.
    for outline in ([(5.45, -0.17), (6.75, -0.17), (6.75, 0.20), (5.45, 0.20), (5.45, -0.17)], *both([(7.75, 0.02), (9.45, 0.02), (9.55, 0.60), (9.30, 0.70), (7.95, 0.70), (7.75, 0.60), (7.75, 0.02)])):
        seams(g, hull.below, [outline], 0.0032, dark)
        cd, cy = (sum(p[i] for p in outline[:-1]) / (len(outline) - 1) for i in (0, 1))
        fasteners(g, hull.below, [(lerp(a[0], cd, 0.06) + (b[0] - a[0]) * t, lerp(a[1], cy, 0.12) + (b[1] - a[1]) * t * 0.88) for a, b in zip(outline, outline[1:]) for t in (0.1, 0.3, 0.5, 0.7, 0.9)], 0.0013, line)
    seams(g, hull.below, [[(d, lerp(-w, w, i / 16)) for i in range(17)] for d, w in ((7.55, 0.6), (9.7, 0.6), (10.6, 0.55), (11.6, 0.5), (12.6, 0.42), (13.1, 0.4))], 0.0019, seam)
    for d, w in ((10.0, 0.22), (10.95, 0.25), (11.95, 0.22), (12.85, 0.16)):
        hatch(g, hull.below, d - 0.24, d + 0.26, -w, w, seam, line, (5, 4), 0.14, 0.0017, r=0.0012)
    # Wings: the leading-edge flap, the flaperon, spars and ribs, on both faces.
    for wing in wings:
        for face in (1, -1):
            skin = wing.on(face)
            seams(g, skin, [[(10.50, 3.53), (10.68, 4.46)]], 0.0040, dark)
            seams(g, skin, [[(8.45, 1.44), (10.30, 4.40)], [(9.25, 1.44), (10.38, 4.05)], [(8.32, 2.12), (10.18, 2.12)], [(9.02, 2.95), (10.36, 2.95)], [(9.62, 3.75), (10.52, 3.75)]], 0.0015, seam)
            fasteners(g, skin, [(lerp(7.76, 10.02, i / 30), lerp(1.46, 4.36, i / 30)) for i in range(31)] + [(lerp(9.95, 10.55, i / 30), lerp(1.46, 4.36, i / 30)) for i in range(31)], 0.0012, line)
            for y in (1.95, 2.40, 2.85, 3.30, 3.75, 4.20):  # joints of the leading-edge strip
                a = 7.02 + (y - 1.41) * 2.68 / 3.07
                seams(g, skin, [[(a + 0.03, y), (lerp(7.66, 10.0, (y - 1.44) / 3.02), y)]], 0.0014, seam)
        for face in (1, -1):
            skin, up = wing.on(face), face > 0
            lead = lambda y: 7.02 + (y - 1.41) * 2.68 / 3.07
            for y in (2.12, 2.95, 3.75):  # rows of screws along the ribs
                fasteners(g, skin, [(lerp(lerp(7.66, 10.0, (y - 1.44) / 3.02) + 0.08, lerp(10.02, 10.5, (y - 1.12) / 2.4) - 0.06, i / 22), y + q) for i in range(23) for q in (-0.03, 0.03)], 0.0011, line)
            for t in (0.28, 0.55, 0.82):  # and along the spars
                fasteners(g, skin, [(lerp(lerp(7.66, 10.0, (y - 1.44) / 3.02), lerp(10.02, 10.5, (y - 1.12) / 2.4), t) + q, y) for y in [1.55 + 0.085 * i for i in range(33)] for q in (-0.03, 0.03)], 0.0011, line)
            seams(g, skin, [[(lerp(10.05, 10.48, (y - 1.15) / 2.35) + 0.03, y), (10.89, y)] for y in (1.75, 2.35, 2.95)], 0.0014, seam)
            fasteners(g, skin, [(lerp(10.05, 10.48, (y - 1.15) / 2.35) + 0.05, y) for y in [1.22 + 0.075 * i for i in range(31)]] + [(10.87, y) for y in [1.22 + 0.15 * i for i in range(16)]], 0.0011, line)
            fasteners(g, skin, [(lead(y) + 0.09, y) for y in [1.55 + 0.1 * i for i in range(29)]], 0.0010, line)
            for i, (d, y, w, n) in enumerate(((8.6, 1.75, 0.10, 2), (9.25, 2.5, 0.08, 1), (9.7, 3.45, 0.07, 2), (10.6, 1.95, 0.06, 1), (10.3, 4.1, 0.05, 1), (8.75, 2.75, 0.06, 1))):
                f.placard(g, wing.mark(d, y, face), w, n, dark if up else line, 0.0042, seed=i)
            f.panel(g, skin, [(9.35, 2.25), (9.75, 2.25), (9.75, 2.62), (9.35, 2.62)], seam, line, pitch=0.06)
            f.panel(g, skin, [(8.95, 1.55), (9.45, 1.55), (9.45, 1.95), (8.95, 1.95)], seam, line, pitch=0.06)
        for y in (3.05, 4.25):  # bumps of the warning receiver and the lights on the leading edge
            k.fairing(g, wing.at(y, 0.012, -1), 0.030, 0.0055, "ViperGrey", "Receiver")
        side = "ViperInk"
        if wing.sign > 0:
            k.insignia(g, wing.mark(9.75, 3.15, 1), 0.27 * at.s, side, "ViperMid", gap=0.0012)
        else:
            k.insignia(g, wing.mark(9.75, 3.15, -1), 0.27 * at.s, side, "ViperLine", gap=0.0012)
        f.lamp(g, wing.at(4.42, 0.10, 1), 0.0075, "JetRed" if wing.sign > 0 else "JetGreen")
        for y in (3.75, 4.05, 4.35):
            c = Vector(wing.at(y, 0.995))
            g.tube("Static wick", c, c - Vector((0.022, 0, 0)), 0.0009, dark, 0.0005, 5)
        for y, front in ((2.98, 8.93), (1.82, 8.03)):  # bare pylons, clear of the leading-edge flap
            pylon = f.pylon(g, at, wing, y, "ViperGrey", seam, 1.75, front=front)
            for face in (1, -1):
                side = pylon.on(face)
                f.panel(g, side, [(front + 0.45, 0.13), (front + 0.95, 0.13), (front + 0.95, 0.25), (front + 0.45, 0.25)], seam, line, pitch=0.06)
                f.placard(g, pylon.write(front + 1.25, 0.18, face), 0.05, 2, dark, 0.0035, seed=int(y * 10) + face)
            for d in (front + 0.55, front + 1.15):  # sway braces and the hooks between them
                for q in (1, -1):
                    c = at(d, wing.sign * y + q * 0.075, 0.262 - 0.315)
                    g.tube("Sway brace", at(d, wing.sign * y + q * 0.02, 0.262 - 0.29), c, 0.0032, "JetPetal", n=8)
                    g.tube("Sway pad", c, c - Vector((0, 0, 0.0045)), 0.0060, "ViperFrame", n=10)
                g.box("Store hook", at(d + 0.12, wing.sign * y, 0.262 - 0.312), (0.012, 0.004, 0.012), "JetPetal")
        for y in (1.85, 2.65, 3.30):  # flaperon hinges below
            u = 0.79
            d, chord = sample(wing.rows, y)[:2]
            k.fairing(g, wing.at(y, u, -1, 0.0035), 0.055, 0.0060, "ViperGrey")
    for plane in planes:
        for face in (1, -1):
            skin = plane.on(face)
            seams(g, skin, [[(12.75, 0.05), (14.05, 1.60)], [(14.20, 0.05), (14.20, 1.62)], [(12.62, 0.55), (14.50, 0.55)], [(13.10, 1.08), (14.50, 1.08)]], 0.0016, seam)
            fasteners(g, skin, [(lerp(12.85, 14.08, i / 20), lerp(0.08, 1.52, i / 20)) for i in range(21)], 0.0012, line)
        c = at(13.05, plane.sign * 1.08, 0.225)
        g.tube("Tailplane shaft", c - Vector((0, plane.sign * 0.01, 0)), c + Vector((0, plane.sign * 0.006, 0)), 0.022, "ViperFrame", n=24)
    # Fin: the rudder, its hinges, the tip cap, and the warning receivers behind it.
    for face, s in ((1, -1), (-1, 1)):
        skin = fin.on(face)
        seams(g, skin, [[(13.70, 3.34), (14.90, 3.34)]], 0.0042, dark)
        seams(g, skin, [[(12.10, 1.42), (14.05, 3.34)], [(12.05, 1.95), (rudder(1.95), 1.95)], [(12.70, 2.50), (rudder(2.50), 2.50)], [(13.25, 2.98), (rudder(2.98), 2.98)]], 0.0016, seam)
        fasteners(g, skin, [(rudder(lerp(1.5, 3.28, i / 26)) - 0.07, lerp(1.5, 3.28, i / 26)) for i in range(27)] + [(lerp(12.2, 13.98, i / 24), lerp(1.45, 3.25, i / 24)) for i in range(25)], 0.0012, line)
        write = lambda d, z: fin.write(d, z, face)
        f.lettering(g, "SD", write(13.25, 2.42), 0.62 * at.s, dark, 0.0020)
        f.lettering(g, "AF", write(12.62, 1.90), 0.14 * at.s, dark, 0.0020, 1)
        f.lettering(g, "90", write(12.62, 1.76), 0.14 * at.s, dark, 0.0020, 1)
        f.lettering(g, "725", write(13.00, 1.83), 0.44 * at.s, dark, 0.0020)
        for z in (1.62, 2.25, 2.86):
            k.fairing(g, fin.on(face)(rudder(z), z, 0), 0.040, 0.0050, "ViperGrey", "Rudder hinge")
        f.strip(g, skin, 13.72, 2.86, 14.14, 2.86, 0.013)
        on_root = base.point
        q = 1 if s > 0 else base.period - 1
        seams(g, on_root, [[(11.45, q + 0.15 * s), (14.0, q + 0.15 * s)], [(12.2, q + 0.15 * s), (12.2, q + 1.9 * s)], [(13.15, q + 0.15 * s), (13.15, q + 1.9 * s)]], 0.0017, seam)
        f.lamp(g, on_root(12.55, q + 0.8 * s), 0.006, "ViperTip", 6)
    for z, d in ((3.42, 15.02), (1.18, 14.15), (0.96, 14.15)):
        k.turned(g, "Warning receiver", [(-0.010, 0.001), (-0.006, 0.0105), (0.004, 0.0150), (0.016, 0.0155)], "ViperTip", 18, at(d, 0, z))
    f.lamp(g, at(14.12, 0, 1.36), 0.0075, "JetHud")
    small(g, at, body, hull, whole, base, planes, fin)
    # Aerials, the probe on the nose and the gun.
    k.blade(g, *at(9.72, 0, 0.90), 0.072, 0.048, "ViperMid", 0.45)
    k.blade(g, *at(7.0, 0, -0.76), 0.050, 0.044, "ViperGrey", 0.45, False)
    for y in (-0.165, -0.055, 0.055, 0.165):  # the row of blades ahead of the canopy
        k.blade(g, *top(2.30, y), 0.026, 0.040, "ViperMid", 0.4)
    g.tube("Nose probe", at(0.03, 0, 0), at(-0.42, 0, 0), 0.0082, "ViperTip", 0.0060, 16)
    g.tube("Nose probe", at(-0.42, 0, 0), at(-0.95, 0, 0), 0.0045, "JetPetal", 0.0022, 12)
    side = hull.side(1)
    k.tile(g, "Gun trough", side, [(4.86 + 0.19 * cos(a), 0.345 + 0.065 * sin(a)) for a in (i * tau / 20 for i in range(20))], "JetBlack", 0.0014, (0, 1, 0), 4)
    seams(g, side, [[(4.86 + 0.215 * cos(a), 0.345 + 0.085 * sin(a)) for a in (i * tau / 28 for i in range(29))]], 0.0050, "JetPetal", 0.0018)
    seams(g, side, [[(4.62, 0.36), (5.1, 0.46), (5.75, 0.44), (5.85, 0.35), (5.6, 0.27), (5.0, 0.24), (4.62, 0.33)]], 0.0020, seam)
    for i in range(5):
        seams(g, side, [[(5.22 + 0.075 * i, 0.38), (5.26 + 0.075 * i, 0.31)]], 0.0055, "JetBlack", 0.0013)


def small(g, at, body, hull, whole, base, planes, fin):
    """What a walk round the aircraft shows: patches of screwed-down panels, vents, dispensers, drains, warnings and small print."""
    seam, line, dark = "ViperSeam", "ViperLine", "ViperInk"
    top, below = whole.top, hull.below
    for s in (1, -1):
        up = lambda d, y, gap=0, s=s: top(d, s * y, gap)
        side, under = hull.side(s), lambda d, y, gap=0, s=s: below(d, s * y, gap)
        f.grid(g, up, 7.92, 9.12, 0.65, 1.06, 2, 1, seam, line)
        f.grid(g, up, 9.18, 10.00, 0.65, 1.06, 2, 1, seam, line)
        f.grid(g, up, 10.90, 12.42, 0.52, 0.77, 3, 1, seam, line)
        f.grid(g, up, 10.04, 10.86, 0.24, 0.76, 2, 2, seam, line)
        f.panel(g, up, [(6.80, 0.56), (7.34, 0.60), (7.34, 1.02), (6.80, 0.96)], seam, line)
        f.panel(g, up, [(6.05, 0.62), (6.60, 0.66), (6.60, 1.02), (6.05, 0.90)], seam, line)
        f.panel(g, up, [(12.90, 0.38), (13.18, 0.38), (13.18, 0.60), (12.90, 0.60)], seam, line)
        for d, z0, z1, n in ((4.45, 0.26, 0.52, 2), (5.35, 0.52, 0.80, 2), (9.5, 0.44, 0.60, 2), (12.55, -0.28, 0.02, 2)):
            f.grid(g, side, d, d + 0.72, z0, z1, n, 1, seam, line, pitch=0.06)
        f.grid(g, side, 5.42, 7.30, -0.62, -0.20, 3, 1, seam, line, skip=((2, 0),))
        # Hinge covers and catches beside the engine doors, and slots that breathe for the bays behind them.
        for d in (10.35, 10.95, 11.55, 12.15, 12.65):
            k.fairing(g, side(d, -0.36 + 0.03 * (d - 10)), 0.020, 0.0040, "ViperGrey", "Door hinge")
        for i in range(6):
            seams(g, side, [[(9.52 + 0.045 * i, 0.68), (9.52 + 0.045 * i, 0.73)]], 0.0048, "JetBlack", 0.0012)
        f.dispenser(g, side, 11.72, 12.10, -0.30, -0.14, 6, 3)
        f.dispenser(g, under, 12.05, 12.45, 0.24, 0.44)
        f.warning(g, hull.mark(5.02, -0.36, "side", s), 0.045)
        f.warning(g, hull.mark(3.72, 0.60, "side", s), 0.026)
        f.lettering(g, "INTAKE", hull.mark(5.02, -0.60, "side", s), 0.17 * at.s, "JetRed", 0.0016, 1)
        # An arrow to the canopy's release, and the crew's names under its sill.
        k.tile(g, "Rescue arrow", side, [(2.66, 0.23), (2.78, 0.27), (2.78, 0.24), (3.02, 0.24), (3.02, 0.22), (2.78, 0.22), (2.78, 0.19)], dark, 0.0013, (0, s, 0), 3)
        f.placard(g, hull.mark(3.75, 0.655, "side", s), 0.10, 1, dark, 0.0060, seed=9)
        prints = ((1.85, -0.06, 0.05, 1), (2.30, 0.24, 0.06, 2), (3.05, 0.10, 0.07, 2), (3.75, 0.20, 0.05, 1), (5.7, 0.30, 0.08, 2), (6.45, 0.60, 0.07, 1), (7.2, 0.52, 0.06, 2), (8.3, 0.52, 0.07, 1), (8.55, -0.30, 0.08, 2), (9.3, -0.12, 0.05, 1),
                  (10.1, -0.44, 0.07, 2), (10.75, 0.52, 0.06, 1), (11.0, -0.20, 0.05, 2), (12.0, 0.46, 0.06, 1), (12.35, -0.12, 0.06, 2), (13.3, 0.35, 0.05, 1), (13.6, -0.05, 0.07, 1), (6.2, -0.42, 0.06, 2), (7.1, -0.30, 0.05, 1))
        for i, (d, z, w, n) in enumerate(prints):
            f.placard(g, hull.mark(d, z, "side", s), w, n, "JetRed" if i % 7 == 3 else dark, 0.0040, seed=i)
        for i, (d, y, w) in enumerate(((7.05, 0.80, 0.06), (8.25, 0.85, 0.07), (11.7, 0.64, 0.05))):
            f.placard(g, whole.mark(d, s * y, "top"), w, 1, line, 0.0042, seed=20 + i)
        # Lines of the walkway, drains and the mast that vents the fuel.
        seams(g, up, [[(6.70, 1.10), (7.6, 1.24), (10.0, 1.24)]], 0.0030, dark, 0.0013, 0.05, "Walkway")
        for d, y in ((8.9, 0.36), (10.3, 0.30), (11.3, 0.26), (12.3, 0.22)):
            c = Vector(under(d, y))
            g.tube("Drain mast", c + Vector((0, 0, 0.002)), c + Vector((-0.007, 0, -0.012)), 0.0020, "JetPetal", 0.0014, 8)
        for d in (13.30, 13.48, 13.66, 13.84):  # the bare plates ahead of the nozzle
            fasteners(g, body.point, [(d, s * (0.8 + 0.42 * i)) for i in range(22)], 0.0012, line)
        c = Vector(side(2.05, -0.02))  # angle-of-attack probe
        g.tube("Probe disc", c, c + Vector((0, s * 0.0016, 0)), 0.0085, "JetPetal", n=18)
        g.tube("Probe cone", c, c + Vector((0.004, s * 0.020, 0)), 0.0036, "ViperTip", 0.0016, 10)
        for d, z in ((2.18, 0.05), (2.18, -0.05)):
            c = Vector(side(d, z))
            g.tube("Static port", c, c + Vector((0, s * 0.0012, 0)), 0.0052, "JetPetal", n=16)
            g.tube("Static hole", c, c + Vector((0, s * 0.0014, 0)), 0.0016, "JetBlack", n=8)
    # The hook under the tail and its shoe, the blade ahead of it, and the plate that splits the intake.
    g.line("Arrester hook", k.curve([at(10.75, 0, -0.74), at(11.6, 0, -0.68), at(12.35, 0, -0.60), at(12.62, 0, -0.62)], 5), 0.0062, "JetPetal", 10)
    g.box("Hook shoe", at(12.66, 0, -0.64), (0.030, 0.016, 0.012), "ViperFrame", 0.003)
    g.box("Hook hinge", at(10.72, 0, -0.71), (0.050, 0.030, 0.022), "ViperFrame", 0.004)
    k.plate(g, "Intake strut", [(at(5.05, 0, 0).x, at(0, 0, -0.27).z), (at(5.75, 0, 0).x, at(0, 0, -0.24).z), (at(5.85, 0, 0).x, at(0, 0, -0.70).z), (at(5.35, 0, 0).x, at(0, 0, -0.71).z)], 0.012, "JetDuct")
    for i, (d, w) in enumerate(((5.7, 0.10), (6.3, 0.09), (8.4, 0.11), (9.1, 0.08), (10.2, 0.09), (11.4, 0.08))):
        f.placard(g, hull.mark(d, -0.12 + 0.05 * (i % 3), "below"), w, 2, "JetRed" if i == 1 else dark, 0.0042, seed=40 + i)
    for y in (-0.10, 0.10):  # the row of slots behind the refuelling door, and its lamps
        f.lamp(g, top(8.24, y), 0.0042, "JetHud", 1.4)
    for i in range(9):
        seams(g, top, [[(9.20 + 0.035 * i, -0.08), (9.20 + 0.035 * i, 0.08)]], 0.0030, "JetBlack", 0.0012)
    for face, s in ((1, -1), (-1, 1)):
        skin = fin.on(face)
        for z in (1.95, 2.50, 2.98):
            a = 12.10 + (z - 1.42) * 1.95 / 1.92
            fasteners(g, skin, [(lerp(a, rudder(z) - 0.05, i / 14), z + q) for i in range(15) for q in (-0.028, 0.028)], 0.0011, line)
        fasteners(g, skin, [(rudder(lerp(1.5, 3.28, i / 22)) + 0.07, lerp(1.5, 3.28, i / 22)) for i in range(23)], 0.0011, line)
        seams(g, skin, [[(rudder(z) + 0.03, z), (rudder(z) + 0.40, z)] for z in (2.05, 2.65)], 0.0014, seam)
        f.panel(g, skin, [(12.35, 1.50), (12.85, 1.50), (12.85, 1.68), (12.35, 1.68)], seam, line, pitch=0.06)
        for i, (d, z, w) in enumerate(((13.6, 1.60, 0.07), (13.9, 2.25, 0.05), (14.75, 3.42, 0.04), (13.2, 1.52, 0.06))):
            f.placard(g, fin.write(d, z, face), w, 1 + i % 2, dark, 0.0040, seed=60 + i)
        q = 1 if s > 0 else base.period - 1
        f.panel(g, lambda d, v, gap=0, q=q, s=s: base.point(d, q + s * v, gap), [(12.55, 0.5), (13.05, 0.5), (13.05, 1.4), (12.55, 1.4)], seam, line)
        for i in range(5):
            seams(g, base.point, [[(13.45 + 0.05 * i, q + 0.5 * s), (13.45 + 0.05 * i, q + 1.1 * s)]], 0.0040, "JetBlack", 0.0012)
    for z in (1.62, 1.95, 2.28, 2.62, 2.95, 3.25):
        c = fin.at(z, 0.995)
        g.tube("Static wick", c, c - Vector((0.022, 0, 0)), 0.0009, dark, 0.0005, 5)
    for plane in planes:
        for face in (1, -1):
            skin = plane.on(face)
            for y in (0.55, 1.08):
                a = 12.10 + y * 0.9
                fasteners(g, skin, [(lerp(a, 14.45, i / 18), y + q) for i in range(19) for q in (-0.028, 0.028)], 0.0011, line)
            fasteners(g, skin, [(14.24, lerp(0.08, 1.58, i / 20)) for i in range(21)], 0.0011, line)
            f.placard(g, plane.mark(13.5, 0.80, face), 0.07, 1, dark, 0.0042, seed=70 + face)
        for y in (0.45, 0.85, 1.25, 1.55):
            c = plane.at(y, 0.995)
            g.tube("Static wick", c, c - Vector((0.022, 0, 0)), 0.0009, dark, 0.0005, 5)


def f16(g):
    at = Frame(4.3, 7.35, 0.25)
    made = airframe(g, at)
    cockpit(g, at, made[0])
    lines(g, at, *made)
    f.paint_over(g, at, PALETTE["ViperGrey"], tone, {"ViperGrey"}, 0.15)
    k.quiet(g, 0.05)
    f.release(g)


EXHIBITS = {"f16": ("F-16C", f16)}
