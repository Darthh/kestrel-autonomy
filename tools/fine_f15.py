"""The detailed F-15 family, wheels up and unarmed, as it flies over KestrelBeam: one airframe that gives the F-15C Eagle, the
F-15E Strike Eagle and the F-15EX Eagle II.

Outlines are measured from a three-view drawing and corrected against U.S. Air Force photographs, one of them taken from
straight above: 19.43 m long, 13.05 m across the wings, 5.63 m high on its wheels. 1 unit is 5.4 m.
"""

import math
from functools import partial
from math import cos, pi, sin, tau
from typing import NamedTuple

import bmesh
import bpy
from mathutils import Matrix, Vector

import fighter_kit as f
import fine_kit as k
from fighter_kit import Cast, Foil, Frame, Skin, both, fasteners, glass, step
from fine_kit import placed, turned
from fleet_geometry import lerp, sample

PALETTE = {
    **f.PALETTE,
    "EagleGrey": "a7acaf", "EagleBlue": "7a8691", "EagleSeam": "4c5359", "EagleLine": "757d84", "EagleInk": "33383d",
    "EagleGunship": "565c61", "EagleSlate": "686e74", "EagleGroove": "24282b", "EagleBolt": "3b4044", "EagleBlack": "1b1e21", "EagleFaded": "7b8287",
    "EagleGlass": "8f9a93", "EagleFrame": "8d9499", "EagleSill": "43494d", "EagleMetal": "6a645a", "EagleScorch": "3d3833", "EagleSteel": "5b5650",
    "EagleCeramic": "a89d8a", "EaglePetal": "77716a", "EagleTitanium": "8d887d", "EagleDuct": "8b9195", "EagleVent": "15181a", "EagleTape": "c9bf6e",
    "EagleWell": "c6c8c1", "EagleRod": "9a958b",
}
FINISH = {
    **f.FINISH, "EagleGrey": (0.05, 0.42, 0.30), "EagleBlue": (0.05, 0.42, 0.30), "EagleGunship": (0.05, 0.44, 0.28), "EagleSlate": (0.05, 0.42, 0.30), "EagleGlass": (0, 0.04, 1.0),
    "EagleMetal": (0.9, 0.36, 0), "EagleScorch": (0.9, 0.42, 0), "EagleSteel": (1, 0.34, 0), "EaglePetal": (1, 0.40, 0), "EagleTitanium": (0.7, 0.42, 0.1), "EagleCeramic": (0.2, 0.55, 0.1),
    "EagleRod": (1, 0.28, 0),
}
CLEAR = {**f.CLEAR, "EagleGlass": 0.25}


class Kind(NamedTuple):
    """What tells the three apart."""
    skin: str
    clouds: str  # the second paint of its camouflage
    tone: object
    seam: str
    line: str
    ink: str
    note: str  # its small print
    star: str  # the dark half of its insignia
    frame: str
    crew: int
    conformal: bool  # fuel tanks along the engine trunks
    feathers: bool  # nozzles with their outer petals
    serial: tuple


seams = partial(k.seams, step=0.055)
rivets = partial(k.fasteners, sides=4)  # the long rows on wings and decks: there are thousands, each a few millimetres across

ROUND = [90, 88, 86, 84, 58, 30, 4, -20, -43, -66, -90]
SILL = 3
GLASS = (3.30, 7.72)  # the canopy, from the foot of its windscreen to its tail
ENGINE = (0.64, 0.06)  # the middle of the port engine

# The canopy: its top, half its width at the sill, and the sill's height.
CANOPY = {
    1: [(3.36, 1.010, 0.235, 0.925), (3.44, 1.060, 0.305, 0.905), (3.56, 1.135, 0.355, 0.888), (3.95, 1.350, 0.432, 0.872), (4.50, 1.565, 0.478, 0.895), (5.20, 1.660, 0.500, 0.950), (6.00, 1.640, 0.484, 1.020), (6.80, 1.550, 0.405, 1.100), (7.35, 1.440, 0.260, 1.195), (7.60, 1.365, 0.110, 1.285)],
    2: [(3.36, 1.010, 0.235, 0.925), (3.44, 1.060, 0.305, 0.905), (3.56, 1.135, 0.355, 0.888), (3.95, 1.355, 0.432, 0.872), (4.50, 1.590, 0.480, 0.895), (5.20, 1.725, 0.505, 0.948), (6.00, 1.765, 0.500, 1.015), (6.80, 1.700, 0.450, 1.095), (7.35, 1.560, 0.320, 1.190), (7.60, 1.440, 0.150, 1.285)],
}
# The body below the sill at the same stations: two lines on the shoulder, three on the side and two on the belly.
FLANK = [
    [(0.420, 0.810), (0.600, 0.520), (0.656, 0.210), (0.630, -0.015), (0.500, -0.250), (0.290, -0.385), (0, -0.413)],
    [(0.460, 0.800), (0.610, 0.525), (0.659, 0.212), (0.631, -0.013), (0.501, -0.250), (0.292, -0.386), (0, -0.415)],
    [(0.500, 0.790), (0.628, 0.535), (0.663, 0.215), (0.632, -0.010), (0.503, -0.250), (0.297, -0.389), (0, -0.417)],
    [(0.572, 0.790), (0.668, 0.560), (0.673, 0.235), (0.632, 0.000), (0.508, -0.255), (0.310, -0.398), (0, -0.424)],
    [(0.625, 0.822), (0.708, 0.600), (0.682, 0.260), (0.630, 0.000), (0.518, -0.262), (0.332, -0.406), (0, -0.431)],
    [(0.655, 0.875), (0.738, 0.650), (0.684, 0.290), (0.622, 0.000), (0.530, -0.270), (0.352, -0.413), (0, -0.437)],
    [(0.660, 0.935), (0.752, 0.700), (0.678, 0.310), (0.612, 0.000), (0.540, -0.280), (0.372, -0.422), (0, -0.445)],
    [(0.625, 0.995), (0.752, 0.735), (0.672, 0.330), (0.604, 0.000), (0.548, -0.290), (0.396, -0.434), (0, -0.458)],
    [(0.570, 1.045), (0.735, 0.750), (0.666, 0.340), (0.600, 0.000), (0.550, -0.300), (0.410, -0.444), (0, -0.468)],
    [(0.545, 1.070), (0.722, 0.750), (0.662, 0.345), (0.598, 0.000), (0.550, -0.304), (0.418, -0.450), (0, -0.474)],
]
NOSE = [(0.00, 0.012, 0.020, -0.004), (0.10, 0.052, 0.072, -0.032), (0.30, 0.128, 0.160, -0.092), (0.60, 0.232, 0.284, -0.168), (1.00, 0.348, 0.436, -0.240), (1.50, 0.455, 0.590, -0.306), (2.00, 0.541, 0.712, -0.356), (2.53, 0.606, 0.812, -0.392), (3.00, 0.643, 0.902, -0.408)]
# The spine behind the canopy sinks into the flat back.
SPINE = [
    (8.00, [(0, 1.330), (0.160, 1.318), (0.300, 1.270), (0.420, 1.185), (0.550, 1.030), (0.700, 0.745), (0.655, 0.350), (0.595, 0.000), (0.550, -0.350), (0.440, -0.500), (0, -0.512)]),
    (9.00, [(0, 1.250), (0.170, 1.236), (0.310, 1.185), (0.415, 1.090), (0.520, 0.945), (0.630, 0.740), (0.620, 0.350), (0.585, 0.000), (0.560, -0.420), (0.480, -0.556), (0, -0.566)]),
    (10.00, [(0, 1.130), (0.180, 1.117), (0.320, 1.065), (0.420, 0.980), (0.500, 0.880), (0.560, 0.740), (0.560, 0.350), (0.550, 0.000), (0.560, -0.460), (0.500, -0.574), (0, -0.584)]),
    (11.00, [(0, 0.980), (0.200, 0.970), (0.330, 0.936), (0.415, 0.885), (0.470, 0.820), (0.500, 0.700), (0.500, 0.350), (0.500, 0.000), (0.500, -0.360), (0.440, -0.480), (0, -0.500)]),
    (11.80, [(0, 0.876), (0.210, 0.872), (0.340, 0.860), (0.410, 0.838), (0.440, 0.790), (0.450, 0.680), (0.450, 0.350), (0.450, 0.000), (0.440, -0.330), (0.400, -0.460), (0, -0.490)]),
    (12.40, [(0, 0.838), (0.220, 0.836), (0.350, 0.830), (0.405, 0.818), (0.425, 0.770), (0.430, 0.670), (0.430, 0.350), (0.430, 0.000), (0.420, -0.320), (0.380, -0.440), (0, -0.470)]),
]


def arch(top, wide, low):
    """The four lines of the canopy on one side."""
    return [(0, top), (0.60 * wide, lerp(low, top, 0.83)), (0.975 * wide, lerp(low, top, 0.42)), (wide, low)]


def forebody(crew):
    pinch = lambda z: [(0, z), (0.004, z), (0.008, z - 0.001), (0.012, z - 0.002)]
    rows = [f.oval(*r, ROUND) for r in NOSE]
    rows.append((GLASS[0], [(0, 0.942), (0.055, 0.940), (0.110, 0.932), (0.160, 0.918), (0.390, 0.815), (0.585, 0.500), (0.653, 0.208), (0.629, -0.017), (0.499, -0.249), (0.288, -0.384), (0, -0.411)]))
    rows += [(row[0], arch(*row[1:]) + side) for row, side in zip(CANOPY[crew], FLANK)]
    rows.append((GLASS[1], pinch(1.340) + [(0.530, 1.075), (0.714, 0.748), (0.660, 0.347), (0.597, 0.000), (0.550, -0.306), (0.421, -0.452), (0, -0.476)]))
    return rows + SPINE


# The port engine trunk, from the top of the intake's lip back to the engine: six points along the top from the middle of the
# airframe out, then down the outside, back along the bottom and up the inner wall.
def box(inner, outer, top, low, top2=None):
    top2 = top if top2 is None else top2
    across = lambda t: lerp(inner, outer, t)
    return [(inner, top), (across(0.22), top), (across(0.48), top), (across(0.72), top), (across(0.90), top), (outer, top2), (outer + 0.02, lerp(top, low, 0.33)), (outer + 0.02, lerp(top, low, 0.70)), (outer, low + 0.070), (outer - 0.10, low + 0.008), (across(0.55), low), (inner + 0.10, low + 0.008), (inner, low + 0.070), (inner - 0.01, lerp(top, low, 0.45))]


def ring(angles, r=0.630):
    return [(ENGINE[0] + r * cos(math.radians(a)), ENGINE[1] + r * sin(math.radians(a))) for a in angles]


TRUNK = [
    (5.65, box(0.755, 1.405, 0.600, -0.575)),
    (6.60, box(0.755, 1.445, 0.712, -0.585)),
    (7.55, box(0.745, 1.485, 0.822, -0.590)),
    (7.62, box(0.744, 1.488, 0.824, -0.590)),
    (8.60, box(0.690, 1.520, 0.824, -0.595)),
    (9.60, box(0.400, 1.540, 0.824, -0.595)),
    (10.60, [(0, 0.824), (0.30, 0.824), (0.64, 0.824), (1.02, 0.822), (1.30, 0.818), (1.545, 0.800), (1.56, 0.40), (1.56, -0.20), (1.54, -0.520), (1.42, -0.588), (0.90, -0.596), (0.42, -0.596), (0, -0.594), (0, 0.20)]),
    (12.10, [(0, 0.820), (0.30, 0.824), (0.64, 0.830), (1.02, 0.818), (1.30, 0.800), (1.540, 0.770), (1.56, 0.36), (1.56, -0.20), (1.53, -0.510), (1.41, -0.582), (0.90, -0.592), (0.42, -0.592), (0, -0.588), (0, 0.18)]),
    (12.85, [(0, 0.768), (0.30, 0.822), (0.64, 0.866), (1.02, 0.806), (1.29, 0.735), (1.525, 0.700), (1.55, 0.34), (1.55, -0.20), (1.51, -0.500), (1.39, -0.575), (0.88, -0.590), (0.41, -0.585), (0, -0.575), (0, 0.17)]),
    (13.60, [(0, 0.690), (0.29, 0.785), (0.64, 0.868), (1.01, 0.780), (1.27, 0.660), (1.490, 0.610), (1.52, 0.30), (1.52, -0.20), (1.47, -0.475), (1.34, -0.560), (0.86, -0.583), (0.40, -0.565), (0, -0.530), (0, 0.16)]),
    (14.80, [(0, 0.520), (0.29, 0.695), (0.64, 0.800), (1.00, 0.695), (1.23, 0.560), (1.400, 0.500), (1.44, 0.22), (1.42, -0.18), (1.34, -0.420), (1.18, -0.530), (0.80, -0.575), (0.38, -0.530), (0, -0.400), (0, 0.12)]),
    (16.24, ring((172, 128, 90, 54, 28, 12, -4, -22, -42, -64, -92, -128, -158, 188))),
]
# The shoulder outside the trunk: a pointed fairing beside the intake, the root of the wing, and the boom that carries the tail.
SHOULDER = [
    (7.02, [(1.500, 0.640), (1.506, 0.641), (1.512, 0.639), (1.516, 0.634), (1.518, 0.628), (1.516, 0.622), (1.512, 0.617), (1.506, 0.615), (1.500, 0.616), (1.498, 0.628)]),
    (7.25, [(1.42, 0.695), (1.50, 0.698), (1.565, 0.680), (1.605, 0.640), (1.615, 0.580), (1.600, 0.510), (1.560, 0.440), (1.500, 0.390), (1.43, 0.370), (1.40, 0.540)]),
    (7.70, [(1.41, 0.740), (1.52, 0.744), (1.625, 0.720), (1.700, 0.650), (1.725, 0.540), (1.705, 0.410), (1.640, 0.290), (1.540, 0.200), (1.42, 0.160), (1.39, 0.450)]),
    (8.50, [(1.41, 0.775), (1.57, 0.775), (1.720, 0.744), (1.820, 0.665), (1.855, 0.520), (1.825, 0.350), (1.735, 0.195), (1.590, 0.075), (1.42, 0.020), (1.39, 0.400)]),
    (9.40, [(1.41, 0.797), (1.60, 0.793), (1.790, 0.760), (1.915, 0.672), (1.955, 0.490), (1.920, 0.270), (1.815, 0.090), (1.625, -0.040), (1.42, -0.090), (1.39, 0.400)]),
    (11.00, [(1.41, 0.785), (1.62, 0.794), (1.820, 0.748), (1.960, 0.640), (2.010, 0.440), (1.970, 0.210), (1.850, 0.020), (1.640, -0.100), (1.42, -0.130), (1.39, 0.400)]),
    (13.40, [(1.34, 0.560), (1.60, 0.768), (1.825, 0.735), (1.975, 0.625), (2.030, 0.430), (1.990, 0.195), (1.860, 0.010), (1.640, -0.100), (1.40, -0.130), (1.34, 0.300)]),
    (15.10, [(1.26, 0.440), (1.55, 0.740), (1.800, 0.722), (1.985, 0.610), (2.070, 0.420), (2.040, 0.210), (1.910, 0.030), (1.670, -0.090), (1.40, -0.110), (1.27, 0.220)]),
    (16.10, [(1.27, 0.360), (1.50, 0.722), (1.735, 0.720), (1.930, 0.610), (2.040, 0.420), (2.020, 0.230), (1.900, 0.050), (1.670, -0.070), (1.41, -0.080), (1.27, 0.220)]),
    (16.95, [(1.33, 0.480), (1.48, 0.700), (1.665, 0.710), (1.800, 0.600), (1.860, 0.430), (1.850, 0.260), (1.775, 0.110), (1.610, 0.015), (1.43, 0.010), (1.31, 0.230)]),
    (18.05, [(1.455, 0.420), (1.530, 0.520), (1.640, 0.530), (1.725, 0.460), (1.765, 0.340), (1.755, 0.225), (1.700, 0.130), (1.605, 0.080), (1.510, 0.090), (1.445, 0.240)]),
    (18.70, [(1.545, 0.265), (1.580, 0.300), (1.630, 0.303), (1.672, 0.275), (1.690, 0.225), (1.684, 0.170), (1.655, 0.125), (1.612, 0.105), (1.570, 0.112), (1.542, 0.180)]),
]
TAILS = {
    "point": [(19.08, [(1.612, 0.190), (1.614, 0.194), (1.618, 0.194), (1.622, 0.192), (1.624, 0.188), (1.622, 0.184), (1.618, 0.182), (1.614, 0.181), (1.611, 0.183), (1.610, 0.186)])],
    "tube": [(18.80, [(1.545, 0.250), (1.575, 0.278), (1.617, 0.283), (1.655, 0.262), (1.672, 0.215), (1.664, 0.165), (1.638, 0.130), (1.604, 0.119), (1.568, 0.130), (1.544, 0.170)]), (19.06, [(1.545, 0.250), (1.575, 0.278), (1.617, 0.283), (1.655, 0.262), (1.672, 0.215), (1.664, 0.165), (1.638, 0.130), (1.604, 0.119), (1.568, 0.130), (1.544, 0.170)])],
}
# The conformal fuel tank below the wing root.
TANK = [
    (7.20, [(1.38, 0.02), (1.39, 0.03), (1.40, 0.02), (1.41, 0.00), (1.415, -0.04), (1.41, -0.08), (1.40, -0.11), (1.39, -0.13), (1.38, -0.13), (1.37, -0.04)]),
    (7.38, [(1.40, 0.24), (1.49, 0.24), (1.560, 0.19), (1.610, 0.09), (1.630, -0.05), (1.610, -0.19), (1.550, -0.31), (1.465, -0.39), (1.36, -0.41), (1.36, -0.10)]),
    (7.90, [(1.42, 0.38), (1.58, 0.38), (1.735, 0.32), (1.830, 0.17), (1.870, -0.05), (1.840, -0.29), (1.735, -0.47), (1.570, -0.57), (1.30, -0.535), (1.34, -0.10)]),
    (9.20, [(1.42, 0.36), (1.68, 0.38), (1.930, 0.31), (2.075, 0.13), (2.125, -0.10), (2.085, -0.35), (1.945, -0.56), (1.720, -0.68), (1.40, -0.560), (1.36, -0.10)]),
    (11.00, [(1.42, 0.31), (1.72, 0.32), (1.980, 0.26), (2.145, 0.10), (2.200, -0.12), (2.155, -0.38), (2.000, -0.59), (1.760, -0.71), (1.42, -0.565), (1.36, -0.12)]),
    (13.80, [(1.41, 0.26), (1.68, 0.27), (1.940, 0.21), (2.115, 0.06), (2.175, -0.13), (2.130, -0.36), (1.985, -0.56), (1.750, -0.68), (1.36, -0.530), (1.34, -0.15)]),
    (15.20, [(1.40, 0.16), (1.62, 0.17), (1.830, 0.12), (1.975, 0.01), (2.030, -0.14), (1.990, -0.31), (1.870, -0.46), (1.670, -0.55), (1.22, -0.420), (1.26, -0.15)]),
    (16.00, [(1.38, 0.02), (1.53, 0.03), (1.670, 0.00), (1.770, -0.06), (1.805, -0.15), (1.780, -0.25), (1.700, -0.34), (1.560, -0.40), (1.16, -0.280), (1.24, -0.15)]),
    (16.35, [(1.40, -0.14), (1.42, -0.13), (1.440, -0.14), (1.455, -0.15), (1.460, -0.17), (1.455, -0.19), (1.440, -0.20), (1.420, -0.21), (1.40, -0.21), (1.39, -0.17)]),
]

# (span, leading edge, chord, height, thickness)
WING = [(1.70, 9.247, 5.953, 0.500, 0.060), (2.06, 9.614, 5.586, 0.486, 0.059), (3.98, 11.571, 3.629, 0.412, 0.050), (5.74, 13.365, 2.305, 0.344, 0.040), (5.90, 13.528, 2.112, 0.338, 0.039), (6.28, 13.920, 1.040, 0.323, 0.036), (6.42, 14.090, 0.620, 0.318, 0.034), (6.495, 14.230, 0.330, 0.315, 0.028), (6.525, 14.340, 0.150, 0.314, 0.020)]
PLANE = [(1.70, 15.85, 3.110, 0, 0.042), (2.07, 16.26, 2.785, 0, 0.042), (2.84, 17.20, 2.022, 0, 0.040), (2.87, 16.92, 2.309, 0, 0.035), (3.85, 18.18, 1.250, 0, 0.034), (4.02, 18.40, 1.030, 0, 0.033), (4.16, 18.59, 0.590, 0, 0.032), (4.26, 18.76, 0.270, 0, 0.030), (4.30, 18.86, 0.100, 0, 0.024)]
# Where the tailplane ends beside its boom: a hand's breadth clear, so that it can turn.
ROOT = [(15.40, 2.100), (16.10, 2.062), (16.50, 1.972), (16.95, 1.880), (17.45, 1.836), (19.30, 1.820)]
BRAKE = [(9.10, 0.20), (9.55, 0.36), (12.42, 0.42)]  # half the width of the speed brake from its hinge back
FIN = [(0.62, 15.35, 2.96, 0, 0.050), (0.74, 15.45, 2.86, 0, 0.049), (3.36, 17.66, 0.80, 0, 0.040), (3.50, 17.78, 0.69, 0, 0.040)]


def raked(d, z):
    """The intake's mouth slants back from its upper lip, and the slant dies out along the trunk."""
    return d + 1.80 * max(0, 0.60 - z) * max(0, min(1, (9.6 - d) / 3.95))


def mirror(s):
    return Matrix.Diagonal((1, s, 1, 1))


def flipped(on, s):
    """A surface of the port half, or its mirror image on the starboard side."""
    return on if s > 0 else lambda u, v, gap=0: mirror(-1) @ on(u, v, gap)


# Paint -------------------------------------------------------------------------------------------------------------------

def lobe(d, y, d0, y0, a, b):
    """Roughly how far inside an ellipse a point lies, in metres."""
    return (1 - math.hypot((d - d0) / a, (y - y0) / b)) * min(a, b)


def clouds(d, y, z, n):
    """The "Mod Eagle" scheme: blue-grey where this is above 0 and light grey elsewhere. It is about the distance to the edge."""
    side, a = 1 if y > 0 else -1, abs(y)
    wave = f.patchy((d, y, z), 0.75, 3.7) * 0.60 + f.patchy((d, y, z), 1.9, 8.1) * 0.16
    if z > 0.80 and d > 15.3 and a > 1.4:  # the fins: a cloud outside, and inside the edges are blue
        front, back = 15.45 + (z - 0.74) * 0.843, 18.30 + (z - 0.74) * 0.06
        q = min(d - front - 0.30, back - d - 0.80, 3.0 - z, z - 0.72) + wave * 0.7
        return min(q if n.y * side > 0 else -q - 0.12, abs(n.y) - 0.3)
    if a > 2.0:
        if d > 15.8:
            q = lobe(d, a, 18.05 + 0.25 * (a - 3.2), 3.22, 0.72, 0.86)
        else:
            front, back = 9.247 + (a - 1.7) * 1.02, 15.2 + max(0, a - 3.98) * 0.27
            q = min(d - front - 0.50, back - d - 0.62, 6.05 - a, a - 1.6, math.hypot(d - 10.2, a - 2.2) - 1.35)  # with a light bay at the root
        return min(q + wave * 0.75, n.z)
    if d < 7.9 and a < 0.80:  # the nose is blue-grey down to its chine
        q = min(max(z + 0.12 + wave * 0.5, 0.5 * (4.2 - d) + wave), 7.75 - d + wave, d - 2.535)
        return min(q, 0.5 * math.hypot((d - 6.2) / 1.1, (z - 0.45) / 0.30) - 0.5 + wave * 0.6)
    q = max(
        lobe(d, y, 10.55, -0.18, 1.75, 0.36), lobe(d, y, 8.3, 0.10, 0.65, 0.60),  # the spine and the speed brake
        lobe(d, a, 14.35, 0.62, 1.45, 0.36),  # one on each engine
        lobe(d, a, 11.6, 1.75, 2.6, 0.55), lobe(d, a, 9.2, 1.18 - 0.1 * side, 1.3, 0.36), lobe(d, a, 6.5, 1.0 + 0.12 * side, 0.75, 0.34),
    )
    return min(q + wave * 0.45, z - 0.22 + wave)


def camouflage(g, at, objects, paint):
    """Cut the skin along the edges of the clouds and give the inside its own paint, so that they are as crisp as sprayed ones."""
    for obj in objects:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.normal_update()
        q = {v: clouds(*at.back(v.co), v.normal) or 1e-6 for v in bm.verts}
        cut = set()
        for e in list(bm.edges):
            a, b = e.verts
            if q[a] * q[b] < 0:
                cut.add(bmesh.utils.edge_split(e, a, min(0.98, max(0.02, q[a] / (q[a] - q[b]))))[1])
        for face in list(bm.faces):
            ends = [v for v in face.verts if v in cut]
            for a, b in zip(ends[::2], ends[1::2]):
                home = next((h for h in a.link_faces if h in b.link_faces and (h is face or h.index < 0)), None)
                if home and not any(b in e.verts for e in a.link_edges):
                    bmesh.utils.face_split(home, a, b)
        obj.data.materials.append(g.materials[paint])
        for face in bm.faces:
            if not face.material_index and sum(q.get(v, 0) for v in face.verts) > 0:
                face.material_index = len(obj.data.materials) - 1
        bm.to_mesh(obj.data)
        bm.free()


def heat(d, y, z):
    """The titanium below the engines, browned in bands."""
    if d < 15.2 or z > -0.10:
        return 1
    return 0.74 + 0.15 * sin(d * 9.5) + 0.22 * f.patchy((d * 1.4, y * 2.2, z), 1.6, 6.0) - 0.16 * step(15.9, 16.24, d)


def worn(d, y, z, n):
    """The camouflaged one's paint: a darker radome, and soot around the engines."""
    return heat(d, y, z) * (0.60 if d < 2.53 else 0.97) - 0.22 * step(15.5, 16.4, d) * step(1.75, 1.35, abs(y)) * step(2.0, 0.9, z)


def plain(d, y, z, n):
    """One dark grey all over, faded unevenly by the sun and darker where hands and boots touch it."""
    fade = heat(d, y, z) * 0.86 + 0.16 * f.patchy((d, y, z), 0.55, 1.3) + 0.10 * f.patchy((d, y, z), 1.7, 5.2)
    if d < 2.53:
        return fade * 0.90
    return fade * (0.94 + 0.06 * step(-0.2, 0.6, n.z))


def scorched(d, y, z, n):
    """Bare metal, blued and browned in bands by the heat."""
    return 0.72 + 0.20 * sin(d * 13) * sin(d * 5.3 + 1) + 0.18 * f.patchy((d * 2.2, y, z), 1.5, 2.0) - 0.25 * step(17.05, 17.3, d)


def sheltered(d, y, z, n):
    """The bay of the speed brake: grimy, and dark towards its floor and front."""
    return 0.52 + 0.22 * step(9.0, 12.4, d) + 0.10 * n.z + 0.12 * f.patchy((d, y, z), 1.4, 9.0)


def bulge(g, on, d, v, long, wide, high, paint):
    """A teardrop over a hinge or a jack, `long` and `wide` in metres on a surface of (d, v) and `high` in units."""
    rows = [(-0.50, 0.10, 0.02), (-0.36, 0.62, 0.55), (-0.12, 0.95, 0.95), (0.14, 1.0, 1.0), (0.36, 0.66, 0.70), (0.50, 0.10, 0.02)]
    points = [Vector(on(d + a * long, v + b * wide * q / 2, h * high * (1 - b * b) - 0.0004)) for a, q, h in rows for b in (-1, -0.55, 0, 0.55, 1)]
    obj = g.mesh("Bulge", points, [(5 * j + i, 5 * j + i + 1, 5 * j + i + 6, 5 * j + i + 5) for j in range(5) for i in range(4)], paint, True)
    obj["flat"] = True
    return k.outward(obj, Vector(on(d, v, 0.01)) - Vector(on(d, v, 0)))


def catches(g, on, spots, long=0.050, wide=0.022, paint="EagleSteel"):
    """The latches of the engine doors: small plates along the airframe."""
    pile = k.Pile()
    for d, v in spots:
        pile.add([Vector(on(d + a * long / 2, v + b * wide / 2, 0.0017)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], [(0, 1, 2, 3)])
    return k.outward(pile.done(g, "Door catch", paint, flat=True), Vector(on(*spots[0], 0.01)) - Vector(on(*spots[0], 0)))


def hatch(g, surface, d0, d1, v0, v1, seam, line, every=(4, 2)):
    """An access panel: its outline and a few fasteners inside it."""
    seams(g, surface, [[(d0, v0), (d1, v0), (d1, v1), (d0, v1), (d0, v0)]], 0.0016, seam)
    spot = lambda a, b: (lerp(d0, d1, a), lerp(v0, v1, b))
    fasteners(g, surface, [spot(lerp(0.06, 0.94, i / every[0]), b) for i in range(every[0] + 1) for b in (0.14, 0.86)] + [spot(a, lerp(0.14, 0.86, i / every[1])) for i in range(1, every[1]) for a in (0.06, 0.94)], 0.0012, line)


def vent(g, surface, d0, d1, v0, v1, n, slat, up=(0, 0, 1)):
    """A dark opening behind a grille of `n` slats."""
    k.tile(g, "Vent", surface, [(d0, v0), (d1, v0), (d1, v1), (d0, v1)], "EagleVent", 0.0010, up, m=3, step=0.05)
    step = (d1 - d0) / n
    seams(g, surface, [[(d0 + step * i, lerp(v0, v1, t / 6)) for t in range(7)] for i in range(n + 1)], 0.0020, slat, 0.0018)


# The airframe ------------------------------------------------------------------------------------------------------------

def airframe(g, at, kind):
    skin = kind.skin
    body = Skin(at, forebody(kind.crew), corners=(SILL,))
    end = body.period
    q = 0.88 if kind.clouds else 1.0  # the clouds' edges are cut through the cells, so smaller ones draw them rounder
    front, rear = GLASS
    tight = (3.32, 3.34, 3.39, 3.50, 7.66, 7.69)
    parts = [
        body.shell(g, "Forward fuselage", skin, 0.0, front, every=0.150, ends=("front",), extra=(3.10, 3.18, 3.24, 3.28)),
        body.shell(g, "Cockpit fuselage", skin, front, rear, SILL, end / 2, q * 0.155, True, extra=tight),
        body.shell(g, "Spine", skin, rear, 12.40, every=q * 0.190, ends=("back",)),
    ]
    glass(body.shell(g, "Canopy", "EagleGlass", front, rear, -SILL, SILL, 0.11, crisp=0, extra=tight))
    trunk = Skin(lambda d, y, z: at(raked(d, z), y, z), TRUNK, corners=(0, 5, 12), closed=True)
    booms = [Skin(at, SHOULDER + TAILS["tube" if s < 0 or kind.crew > 1 else "point"], corners=(0, 8), closed=True) for s in (1, -1)]
    tank = Skin(at, TANK, corners=(0, 8), closed=True)
    hot = lambda d, y, z: 16.10 < d < 18.05 and z > 0.2 and y < sample([(16.10, 1.50), (16.95, 1.48), (18.05, 1.53)], d)[0]  # beside the nozzle
    for s, boom in zip((1, -1), booms):
        with placed(g, mirror(s)):
            parts.append(trunk.shell(g, "Intake", skin, 5.65, 9.60, every=q * 0.180))
            hull = trunk.shell(g, "Engine trunk", skin, 9.60, 16.24, 0, 12, every=q * 0.180, extra=(15.25,))
            k.second_paint(g, hull, "EagleTitanium", lambda c: at.back(c)[0] > 15.25 and at.back(c)[2] < -0.185)
            parts.append(hull)
            parts.append(boom.shell(g, "Shoulder", skin, 7.02, 15.10, 0, 8, every=q * 0.165, ends=("front",)))
            boomed = boom.shell(g, "Tail boom", skin, 15.10, every=q * 0.175, ends=("back",))
            parts.append(boomed)
            if kind.conformal:
                parts.append(tank.shell(g, "Conformal tank", skin, t0=0, t1=8, every=0.215))
            k.second_paint(g, boomed, "EagleTitanium", lambda c: hot(*at.back(c)))
            intake(g, at, trunk, skin)
        engine(g, at, kind, s)
    # The keel between the engines runs out in a point, with the hook's housing under it.
    keel = Skin(at, [(15.2, [(0, 0.45), (0.10, 0.43), (0.14, 0.05), (0.13, -0.40), (0, -0.47)]), (16.4, [(0, 0.33), (0.070, 0.30), (0.080, 0.00), (0.080, -0.38), (0, -0.44)]), (17.0, [(0, 0.20), (0.048, 0.17), (0.055, -0.03), (0.055, -0.24), (0, -0.29)]), (17.5, [(0, 0.02), (0.020, 0.00), (0.026, -0.06), (0.024, -0.12), (0, -0.14)]), (17.66, [(0, -0.05), (0.004, -0.055), (0.005, -0.07), (0.004, -0.08), (0, -0.085)])])
    parts.append(keel.shell(g, "Keel", skin, every=0.12, ends=("back",)))
    wings, planes, fins, rudders = [], [], [], []
    for s in (1, -1):
        cell = 0.158 if kind.clouds else 0.250
        wings.append(Foil(g, at, "Wing", WING, skin, sign=s, every=cell))
        planes.append(Foil(g, at, "Tailplane", PLANE, skin, (0, 0.215), math.radians(-1), s, cell))
        fins.append(Foil(g, at, "Fin", FIN, skin, (1.62, 0), pi / 2, s, 0.85 * cell))
        wing, plane, side = wings[-1], planes[-1], "L" if s > 0 else "R"
        parts += [wing.flap(g, "flap", 2.078, 3.998, 14.56, 14.56), wing.flap(g, "aileron", 4.005, 5.735, 14.57, 15.21)]
        rudders.append(fins[-1].flap(g, "rudder", 0.95, 2.25, 17.52, 17.86))
        ring = [*ROOT, (19.30, 1.40), (15.40, 1.40)]
        n = len(ring)
        f.part_edges(k.carve(g, plane.obj, "Root rib", [at(d, s * y, z) for z in (-0.4, 0.8) for d, y in ring], [tuple(range(n)), tuple(range(n, 2 * n)), *((i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n))], "EagleSill"))
        plane.turning(g, "tail", 17.45)
        pivot, axis, close, reach = g.hinges["tail_" + side]
        g.hinges["tail_" + side] = (pivot, axis, lambda p, close=close: close(p) and abs(at.back(p)[1]) > sample(ROOT, at.back(p)[0])[0] - 0.001, reach)
    parts += [foil.obj for foil in (*wings, *planes)]
    parts.append(speedbrake(g, at, parts, skin))
    if kind.clouds:
        camouflage(g, at, [*parts, *rudders, *(fin.obj for fin in fins)], kind.clouds)
    return body, trunk, booms, tank, wings, planes, fins, parts


def cut_out(at, objects, outline, low):
    """Take whatever skin lies above `low` out of a convex outline of (d, y)."""
    edges = [(at(*a, 0), at(*b, 0)) for a, b in zip(outline, outline[1:] + outline[:1])]
    middle = sum((a for a, _ in edges), Vector()) / len(edges)
    planes = [(a, n if n.dot(middle - a) > 0 else -n) for a, n in ((a, (b - a).cross(Vector((0, 0, 1))).normalized()) for a, b in edges)]
    for obj in objects:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        # Only faces that reach over an edge into the outline are cut.
        for p, n in planes:
            near = [f_ for f_ in bm.faces if max(v.co.z for v in f_.verts) > at(0, 0, low).z and all(max((v.co - a).dot(m) for v in f_.verts) > 1e-6 for a, m in planes)]
            bmesh.ops.bisect_plane(bm, geom=[*near, *{e for f_ in near for e in f_.edges}, *{v for f_ in near for v in f_.verts}], dist=1e-6, plane_co=p, plane_no=n)
        gone = [f_ for f_ in bm.faces if f_.calc_center_median().z > at(0, 0, low).z and all((f_.calc_center_median() - a).dot(m) > 0 for a, m in planes)]
        bmesh.ops.delete(bm, geom=gone, context="FACES")
        bm.to_mesh(obj.data)
        bm.free()


def speedbrake(g, at, parts, skin):
    """The big speed brake on the back, hinged at its front edge, over a shallow bay with frames and the strut that lifts it."""
    s = at.s
    half = lambda d, inset=0.0: sample(BRAKE, d)[0] - inset
    back = Cast(at, parts)
    high = lambda d, y: at.back(back.top(d, y))[2]
    front, rear, gap = BRAKE[0][0], BRAKE[-1][0], 0.008
    ds = [front, 9.32, 9.55, *(9.55 + 2.87 * i / 14 for i in range(1, 15))]
    rows = [min(max(d, front + gap), rear - gap) for d in ds]
    ts = [lerp(-1, 1, i / 12) for i in range(13)]
    deep = lambda d: lerp(0.062, 0.040, (d - front) / (rear - front))
    crown = {(d, y): high(d, y) for d in rows for y in (t * half(d, gap) for t in ts)}
    under = lambda d, y: high(d, y) - deep(d)
    floor = lambda d: high(d, half(d)) - 0.10
    cut_out(at, [o for o in parts if o.name.startswith(("Spine", "Engine trunk"))], [*BRAKE, *((d, -y) for d, y in BRAKE[::-1])], 0.70)
    m = len(ts)
    top = [at(d, y, z) for (d, y), z in crown.items()]
    low = [at(d, y * 0.985, z - deep(d)) for (d, y), z in crown.items()]
    grid = [(j * m + i, j * m + i + 1, (j + 1) * m + i + 1, (j + 1) * m + i) for j in range(len(rows) - 1) for i in range(m - 1)]
    rim = [*range(m), *(j * m + m - 1 for j in range(1, len(rows))), *range(len(top) - 2, len(top) - m - 1, -1), *(j * m for j in range(len(rows) - 2, 0, -1))]
    n = len(top)

    def over(p):
        d, y, z = at.back(p)
        return front < d < rear and abs(y) < half(d) and z > high(d, y) - 0.03
    key = f.hinged(g, "brake_C", at(front + 0.05, 0, high(front + 0.05, 0) - 0.030), (0, 1, 0), over)
    with f.moving(g, key):
        lid = g.mesh("Speed brake", [*top, *low], [*grid, *((a, b, b + n, a + n) for a, b in zip(rim, rim[1:] + rim[:1])), *(tuple(i + n for i in q[::-1]) for q in grid)], skin, True)
        f.part_edges(k.crisp(k.recalc(lid)))
        k.outward(g.mesh("Brake lining", [p - Vector((0, 0, 0.0006)) for p in low], grid, "EagleWell", True), Vector((0, 0, -1)))
        for d in (9.42, 9.98, 10.54, 11.10, 11.66, 12.22):
            web(g, at, "Brake rib", d, 0.022, half(d, 0.045), lambda y, d=d: under(d, y) - 0.030, lambda y, d=d: under(d, y) + 0.004)
        for f_ in (1, -1):
            for q in (0.30, 0.86):
                g.loft("Brake stringer", [[at(d, f_ * q * half(d, 0.04) + a, under(d, q * half(d, 0.04)) + b) for a, b in ((-0.010, 0.004), (0.010, 0.004), (0.010, -0.024), (-0.010, -0.024))] for d in (9.24, *rows[2:-1])], "EagleWell")
        # The strut goes with the lid: shut, its foot lies deep in a slot of the bay, and at 45 degrees it stands on the slot's edge.
        a, b = at(10.35, 0, under(10.35, 0) - 0.03), at(9.42, 0, 0.58)
        g.tube("Brake rod", a, a.lerp(b, 0.62), 0.030 * s, "JetPetal", n=14)
        g.tube("Brake cylinder", a.lerp(b, 0.42), b, 0.048 * s, "EagleRod", n=16)
        g.tube("Brake collar", a.lerp(b, 0.40), a.lerp(b, 0.45), 0.055 * s, "EagleSteel", n=16)
        g.box("Brake lug", a + Vector((0, 0, 0.004)), (0.024, 0.026, 0.018), "EagleSteel", 0.002)
    walls = []
    for d in (front, *rows[1:-1], rear):
        h, z = half(d), floor(d)
        walls.append([at(d, *p) for p in ((h, high(min(max(d, front + 0.01), rear - 0.01), h) - 0.006), (h * 0.985, z + 0.02), (h * 0.95, z), (0.09, z), (-0.09, z), (-h * 0.95, z), (-h * 0.985, z + 0.02), (-h, high(min(max(d, front + 0.01), rear - 0.01), h) - 0.006))])
    w = len(walls[0])
    bay = g.mesh("Brake bay", [p for ring in walls for p in ring], [(j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i) for j in range(len(walls) - 1) for i in range(w - 1) if not (i == 3 and 9.60 < ds[j] < 10.4)], "EagleWell")
    ends = [g.mesh("Brake bay end", ring, [tuple(range(w))], "EagleWell") for ring in (walls[0], walls[-1])]
    k.outward(bay, Vector((0, 0, 1)))
    k.outward(ends[0], Vector((-1, 0, 0)))
    k.outward(ends[1], Vector((1, 0, 0)))
    k.outward(g.mesh("Brake slot", [at(d, y, floor(d) - 0.10) for d in (9.55, 10.62) for y in (-0.2, 0.2)], [(0, 1, 3, 2)], "JetBlack"), Vector((0, 0, 1)))
    for d in (9.70, 10.26, 10.82, 11.38, 11.94):
        web(g, at, "Bay frame", d, 0.030, half(d, 0.02), lambda y, d=d: floor(d) - 0.01, lambda y, d=d: max(floor(d) + 0.022, under(d, y) - 0.060), hole=0.10 if d < 10.7 else 0)
    for f_ in (1, -1):
        g.line("Bay pipe", [at(d, f_ * 0.72 * half(d), floor(d) + 0.045) for d in (9.5, 10.2, 11.0, 11.8, 12.3)], 0.010 * s, "EagleRod", 6)
        g.line("Bay wire", [at(d, f_ * 0.55 * half(d), floor(d) + 0.035) for d in (9.6, 10.4, 11.2, 12.1)], 0.007 * s, "JetPanel", 5)
    for obj in g.parts:
        if obj.name.startswith(("Brake", "Bay")):
            obj["lit"] = True  # no shadow of the shut lid may stay behind
    return lid


def web(g, at, name, d, thick, half, low, high, hole=0.0):
    """A frame across the airframe between two heights, with a gap `hole` wide to each side of its middle."""
    for a, b in ((-half, -hole), (hole, half)) if hole else ((-half, half),):
        ys = [lerp(a, b, i / 6) for i in range(7)]
        g.loft(name, [[at(e, y, high(y)) for y in ys] + [at(e, y, low(y)) for y in ys[::-1]] for e in (d - thick / 2, d + thick / 2)], "EagleWell")
        k.recalc(g.parts[-1])
        k.crisp(g.parts[-1], 30)


def intake(g, at, trunk, skin):
    """The mouth of the port intake: a sharp lip, the hinged ramp that hangs from its roof, and the dark way to the engine."""
    lip = [trunk.flat(5.65, t / 42 * trunk.period) for t in range(42)]
    c = Vector((1.08, 0.02))
    rings = []
    for d, q in ((5.65, 1.0), (5.64, 0.985), (5.66, 0.955), (5.90, 0.930), (6.70, 0.905), (7.60, 0.88), (8.60, 0.80), (9.40, 0.74)):
        rings.append([at(raked(d, p.y), *(c + (p - c) * q)) for p in lip])
    k.outward(g.loft("Intake lip", rings[:4], "EagleDuct", False), Vector((1, 0, 0)))
    k.bore(g, "Intake duct", rings[3:], "EagleSill")
    k.outward(g.mesh("Intake end", rings[-1], [tuple(range(len(lip)))], "JetBlack"), Vector((1, 0, 0)))
    ramp = [(5.74, 0.560), (6.55, 0.470), (7.45, 0.300), (8.30, 0.250)]
    k.outward(g.mesh("Intake ramp", [at(d, y, z) for d, z in ramp for y in (0.80, 1.38)], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(3)], "EagleDuct"), Vector((0, 0, -1)))
    slope = lambda d, y, gap=0: at(d, y, sample(ramp, d)[0] - gap / at.s)
    fasteners(g, slope, [(6.0 + 0.10 * i, lerp(0.88, 1.32, (j + i % 2 / 2) / 6)) for i in range(9) for j in range(7)], 0.0016, "JetBlack")  # it breathes through holes
    seams(g, slope, [[(6.55, 0.82), (6.55, 1.37)], [(5.86, 0.82), (5.86, 1.37)]], 0.0030, "EagleVent")


def engine(g, at, kind, side):
    """The bare tail of an engine and its nozzle, whose works all move with it."""
    y, z = side * ENGINE[0], ENGINE[1]
    side = "L" if side > 0 else "R"
    s = at.s
    shroud = [(16.00, 0.598), (16.22, 0.612), (16.60, 0.608), (17.00, 0.598), (17.26, 0.580), (17.295, 0.570), (17.29, 0.552), (17.00, 0.540)]
    turned(g, "Engine shroud", [((at.middle - d) * s, r * s) for d, r in shroud], "EagleMetal", 48, (0, y * s, (z - at.low) * s), False)
    on = lambda d, a, gap=0: at(d, y + (sample(shroud, d)[0] + gap / s) * cos(a), z + (sample(shroud, d)[0] + gap / s) * sin(a))
    turn = lambda d: [(d, i * tau / 48) for i in range(49)]
    seams(g, on, [turn(16.24), turn(16.80), turn(17.04)], 0.0034, "EagleScorch")
    seams(g, on, [[(16.24, a), (17.26, a)] for a in (0.6, 1.57, 2.5, 3.9, 5.5)], 0.0022, "EagleScorch")
    fasteners(g, on, [(d, i * tau / 40) for d in (16.30, 16.86) for i in range(40)], 0.0013, "EagleScorch")
    k.bore(g, "Shroud lining", [[at(d, y + r * cos(i * tau / 40), z + r * sin(i * tau / 40)) for i in range(40)] for d, r in ((17.29, 0.552), (16.95, 0.52), (16.90, 0.40))], "JetBlack")
    first = len(g.parts)
    if kind.feathers:
        inner = [(18.085, 0.405), (17.85, 0.375), (17.40, 0.350), (16.95, 0.410)]
        f.nozzle(g, at, y, z, [(17.20, 0.560), (17.40, 0.555), (17.65, 0.525), (17.90, 0.476), (18.10, 0.420)], inner, 12, "EaglePetal")
    else:
        inner = [(18.02, 0.357), (17.70, 0.330), (16.95, 0.420)]
        f.nozzle(g, at, y, z, [(17.02, 0.500), (17.70, 0.390), (18.03, 0.372)], inner, 15, "EagleSteel", "JetSeal", "EagleCeramic", 0.86)
    # Deep inside, plainer rings, bands and holes do; and what the works below hide can go.
    hidden = ("Liner band", "Liner holes", "Flame holder", "Placard text", *(() if kind.feathers else ("Nozzle petals rivet", "Nozzle petals bead", "Nozzle petals hinge")))
    for obj in [o for o in g.parts[first:] if o.name.startswith(hidden)]:
        g.parts.remove(obj)
        bpy.data.objects.remove(obj)
    with f.moving(g, "burner_" + side):
        wall = lambda d, a, gap=0: at(d, y + (sample(inner[::-1], d)[0] - 0.008 - gap / s) * cos(a), z + (sample(inner[::-1], d)[0] - 0.008 - gap / s) * sin(a))
        seams(g, wall, [[(d, i * tau / 30) for i in range(31)] for d in (17.42, 17.62, 17.82)], 0.0022, "JetBurnt", 0.0004)
        rivets(g, wall, [(d, (i + j % 2 / 2) * tau / 30) for j, d in enumerate((17.12, 17.24, 17.36)) for i in range(30)], 0.0017, "JetBlack", 0.0004)
        for q in (0.34, 0.62, 0.86):
            g.torus("Flame ring", at(16.97, y, z), (1, 0, 0), q * inner[-1][1] * s, 0.0050, "JetBurnt", 28, 4)
    if kind.feathers:
        return
    # Without the outer feathers the works lie open: links in pairs from the engine's rim to brackets on the petals, the rods and
    # cranks of the throat under them, and the jacks and flexible shaft that drive it all.
    with f.moving(g, "nozzle_" + side), placed(g, Matrix.Translation(at(17.0, y, z))):
        X = lambda d: (17.0 - d) * s
        spoke = lambda d, r, a: Vector((X(d), r * s * cos(a), r * s * sin(a)))
        g.torus("Nozzle ring", (X(17.72), 0, 0), (1, 0, 0), 0.408 * s, 0.0026, "EagleScorch", 30, 5)
        g.torus("Nozzle ring", (X(17.42), 0, 0), (1, 0, 0), 0.480 * s, 0.0032, "EagleMetal", 30, 6)
        g.torus("Drive shaft", (X(17.25), 0, 0), (1, 0, 0), 0.516 * s, 0.0022, "JetPetal", 30, 5)
        half = pi / 15
        for i in range(15):
            a = i * 2 * half
            for t in (-1, 1):
                g.tube("Nozzle link", spoke(17.18, 0.530, a + t * half * 0.80), spoke(17.73, 0.422, a + t * half * 0.22), 0.0026, "EagleRod", 0.0021, 6)
                g.tube("Throat link", spoke(17.20, 0.505, a + t * half * 0.42), spoke(17.44, 0.468, a + t * half * 0.62), 0.0018, "EagleMetal", n=4)
                g.tube("Throat link", spoke(17.44, 0.468, a + t * half * 0.62), spoke(17.66, 0.408, a + t * half * 0.70), 0.0016, "EagleSteel", n=4)
            g.tube("Nozzle strut", spoke(17.22, 0.515, a + half), spoke(17.88, 0.396, a + half), 0.0019, "EagleRod", n=5)
            with placed(g, Matrix.Rotation(a, 4, "X")):
                g.box("Nozzle bracket", (X(17.735), 0, 0.414 * s), (0.019, 0.014, 0.009), "EagleMetal")
                g.box("Nozzle clevis", (X(17.77), 0, 0.420 * s), (0.008, 0.020, 0.004), "EagleRod")
                g.box("Nozzle hinge", (X(17.90), 0, 0.387 * s), (0.034, 0.004, 0.004), "EagleSteel")
                for d in (17.84, 17.97):  # stiffeners across each petal
                    g.box("Nozzle rib", (X(d), 0, 0.3835 * s), (0.0045, 0.027, 0.0040), "EagleMetal")
            with placed(g, Matrix.Rotation(a + half, 4, "X")):
                g.box("Bell crank", (X(17.42), 0, 0.490 * s), (0.015, 0.0045, 0.013), "EagleMetal", 0, Matrix.Rotation(0.5, 4, "Y"))
            if i % 3 == 0:
                p, q = spoke(17.15, 0.515, a + 0.55 * half), spoke(17.43, 0.488, a + 0.80 * half)
                g.tube("Nozzle jack", p, p.lerp(q, 0.62), 0.0056, "EagleSteel", n=10)
                g.tube("Nozzle jack rod", p.lerp(q, 0.6), q, 0.0027, "JetPetal", n=8)
                g.tube("Jack head", p.lerp(q, 0.58), p.lerp(q, 0.66), 0.0066, "EagleMetal", n=10)


def cockpit(g, at, body, kind):
    two = kind.crew > 1
    floor = [(3.36, 0.86), (3.70, 0.74), (4.05, 0.16), (6.95 if two else 5.60, 0.16), (7.05 if two else 5.72, 0.88 if two else 0.80), (7.68, 1.24 if two else 1.16)]
    f.tub(g, body, SILL, 3.36, 7.66, floor)
    f.dash(g, at, 4.30, 1.02, 0.72, 0.52, 3 if two else 1, 0.50)
    f.consoles(g, at, 4.46, 5.44, 0.66, 0.265, 0.425)
    f.seat(g, at, 5.16, 0.46, 0.24)
    if not two:  # the older panel is a wall of round dials about one screen
        dials(g, at, 4.30, 1.02, [(f_ * y, z, r) for f_ in (1, -1) for y, z, r in ((0.185, -0.105, 0.036), (0.275, -0.105, 0.036), (0.180, -0.205, 0.042), (0.280, -0.200, 0.036), (0.185, -0.305, 0.036), (0.270, -0.295, 0.034), (0.325, -0.250, 0.018), (0.325, -0.155, 0.018))])
    if two:
        f.dash(g, at, 5.86, 1.14, 0.66, 0.50, 4, 0.16, False)
        f.consoles(g, at, 6.02, 6.86, 0.78, 0.245, 0.375, seed=8)
        f.seat(g, at, 6.72, 0.56, 0.24, who="R")
        for s in (1, -1):  # the weapon systems officer's hand controllers
            c = at(6.24, s * 0.305, 0.785)
            g.tube("Controller base", c, c + Vector((0.001, 0, 0.007)), 0.0075, "JetPanel", 0.0050, 12)
            g.line("Controller grip", k.curve([c + Vector((0.001, 0, 0.006)), c + Vector((0.004, 0, 0.017)), c + Vector((0.002, 0, 0.027))], 4), 0.0042, "JetPanel", 10)
            g.ball("Controller head", c + Vector((0.001, 0, 0.029)), (0.0062, 0.0056, 0.0044), "JetConsole", 12, 8)
            for q in (1, -1):
                g.tube("Controller switch", c + Vector((-0.002, q * 0.0025, 0.032)), c + Vector((-0.0035, q * 0.0025, 0.0345)), 0.0012, "JetAmber" if q > 0 else "JetKey", n=6)
    else:  # avionics on the empty deck behind the seat
        g.box("Avionics deck", at(6.35, 0, 0.92), (1.05 * at.s, 0.62 * at.s, 0.16 * at.s), "JetTub", 0.01)
        g.box("Deck cover", at(6.40, 0, 1.01), (0.70 * at.s, 0.46 * at.s, 0.04 * at.s), "JetPanel", 0.004)
        g.box("Deck box", at(7.00, 0, 1.03), (0.36 * at.s, 0.38 * at.s, 0.12 * at.s), "JetPanel", 0.006)
        for i in range(5):  # ribs of the deck and a bundle of cables across it
            g.box("Deck rib", at(6.10 + 0.14 * i, 0, 1.032), (0.004, 0.42 * at.s, 0.003), "JetKey")
        g.line("Deck cable", k.curve([at(5.75, 0.20, 1.00), at(6.05, 0.27, 1.04), at(6.6, 0.25, 1.05), at(7.0, 0.20, 1.10)], 4), 0.0030, "JetPanel", 6)
    on, sill = body.point, SILL
    along = [3.31, 3.32, 3.34, 3.37, 3.41, 3.46, *(3.54 + 0.09 * i for i in range(47)), 7.69]
    # The frame along the sill and round the foot of the windscreen, the seal inside it and the joint below it.
    seams(g, on, [[(d, s * (sill + 0.12)) for d in along] for s in (1, -1)] + [[(3.298, lerp(-3.30, 3.30, i / 12)) for i in range(13)]], 0.0125, kind.frame, 0.0024, step=0.03, name="Canopy frame")
    seams(g, on, [[(d, s * (sill - 0.05)) for d in along if d > 3.35] for s in (1, -1)], 0.0050, "EagleSill", 0.0027, step=0.03, name="Canopy seal")
    seams(g, on, [[(d, s * (sill + 0.42)) for d in along if d > 3.9] for s in (1, -1)], 0.0019, kind.seam, 0.0014)
    across = [lerp(-sill, sill, i / 44) for i in range(45)]
    bow = lambda lean, d: [(d + lean * (abs(t) / sill) ** 2, t) for t in across]
    seams(g, on, [bow(0.06, 4.44)], 0.0230, kind.frame, 0.0020, step=0.03, name="Windscreen bow")
    seams(g, on, [bow(0.06, 4.365), bow(0.06, 4.515)], 0.0040, "EagleSill", 0.0026, step=0.03, name="Bow edge")
    seams(g, on, [bow(0.04, 6.08)], 0.0110, kind.frame, 0.0020, step=0.03, name="Canopy arch")
    # Screws round the frames, three mirrors inside the bow, the locks along the sill and the jack that lifts the canopy.
    f.mirrors(g, on, [(4.535, 0), (4.545, 1.45), (4.545, -1.45)], 0.15, 0.055)
    fasteners(g, on, [(d, s * (sill + q)) for d in (3.62 + 0.13 * i for i in range(31)) for q in ((0.120,) if two else (0.155, 0.085)) for s in (1, -1)], 0.0010, "EagleSill", 0.0032)
    fasteners(g, on, [(d + 0.06 * (t / sill) ** 2, t) for d in (4.393, 4.487) for t in (lerp(-2.9, 2.9, i / 26) for i in range(27))] + [(6.08 + 0.04 * (t / sill) ** 2, t) for t in (lerp(-2.9, 2.9, i / 22) for i in range(23))], 0.0009, "EagleSill", 0.0028)
    for s in (1, -1):
        for d in (4.62, 5.10, 5.58, 6.06, 6.54, 7.02):
            y, z = body.flat(d, sill)
            g.box("Canopy lock", at(d, s * (y - 0.045), z + 0.004), (0.014, 0.0055, 0.0085), "JetPetal")
            g.tube("Canopy hook", at(d + 0.03, s * (y - 0.050), z + 0.02), at(d - 0.05, s * (y - 0.050), z + 0.055), 0.0020, "EagleSteel", n=6)
        if two:  # the rear one holds on to these
            g.line("Grab handle", k.curve([on(6.10, s * 1.5, -0.004), on(6.22, s * 1.62, -0.014), on(6.22, s * 1.95, -0.014), on(6.10, s * 2.05, -0.004)], 4), 0.0018, "JetPanel", 6)
    foot = at(6.02, 0, 1.02) if two else at(6.28, 0, 1.02)
    head = on(6.10, 0, -0.012)
    g.tube("Canopy jack", foot, foot.lerp(head, 0.6), 0.0062, "EagleSteel", n=12)
    g.tube("Canopy jack rod", foot.lerp(head, 0.58), head, 0.0034, "JetPetal", n=10)


def dials(g, at, d, z, spots):
    """Round instruments at (across, up, radius) in metres from the top edge of a panel."""
    faces, marks = k.Pile(), k.Pile()
    with placed(g, at.local(d, 0, z)):
        for i, (y, zz, r) in enumerate(spots):
            disc = lambda x, q, a: Vector((x, y + q * r * cos(a), zz + q * r * sin(a)))
            g.torus("Dial bezel", (-0.028, y, zz), (1, 0, 0), r * 0.93, 0.0035, "JetConsole", 14, 4)
            faces.add([disc(-0.0275, 0.95, -j * tau / 16) for j in range(16)], [tuple(range(16))])
            stroke = lambda a, r0, r1, w: [disc(-0.0285, q, a) + Vector((0, -sin(a), cos(a))) * e for q, e in ((r0, w), (r0, -w), (r1, -w), (r1, w))]
            for j in range(12):
                marks.add(stroke(j * tau / 12, 0.66 if j % 3 else 0.56, 0.82, 0.0009), [(0, 1, 2, 3)])
            marks.add(stroke(0.7 + 1.9 * i, -0.15, 0.62, 0.0012), [(0, 1, 2, 3)])
        for pile, paint in ((faces, "JetTub"), (marks, "JetWhite")):
            k.outward(pile.done(g, "Dial", paint, flat=True), Vector((-1, 0, 0)))


# Fittings and markings ---------------------------------------------------------------------------------------------------

def claws(g, c, down, way):
    """The braces that steady a store below its pylon, and their pads: a pair about `c`, `way` across."""
    for q in (1, -1):
        tip = c + down * 0.0065 + way * q * 0.0150
        g.tube("Sway brace", c - down * 0.003, tip, 0.0032, "EagleSteel", 0.0024, 6)
        g.tube("Sway pad", tip - way * q * 0.0004, tip + down * 0.0052 + way * q * 0.0012, 0.0021, "EagleVent", 0.0034, 8)


def gear(g, at, kind, booms, tank, wings, planes, fins, whole):
    """What stands on the skin: pylons, pods, probes, aerials, lights and hinges."""
    skin, seam = kind.skin, kind.seam
    for wing in wings:
        s = wing.sign
        under = lambda y: wing.at(y, 0.4, -1)
        for y, front, long in ((2.95, 10.15, 2.75), *(((4.62, 12.15, 2.05),) if kind.feathers else ())):
            low = at.back(under(y))[2] + 0.06
            rows = [(0.0, front + 0.35, long - 0.35, 0, 0.115 / long), (0.10, front + 0.12, long - 0.12, 0, 0.115 / long), (0.36, front, long - 0.10, 0, 0.115 / long), (0.40, front + 0.05, long - 0.22, 0, 0.07 / long)]
            foil = Foil(g, at, "Pylon", rows, skin, (y, low), -pi / 2, s, 0.16)
            for face in (1, -1):
                seams(g, foil.on(face), [[(front + long * t, 0.16), (front + long * t, 0.35)] for t in (0.22, 0.50, 0.74)], 0.0015, seam)
                rivets(g, foil.on(face), [(front + long * (0.10 + 0.78 * i / 16), 0.32) for i in range(17)], 0.0012, kind.line)
                f.placard(g, foil.write(front + long * 0.63, 0.22, face), 0.05, 2, kind.note, 0.0036, seed=int(y) + face)
            for t in (0.30, 0.62):
                claws(g, at(front + long * t, s * y, low - 0.395), Vector((0, 0, -1)), Vector((0, 1, 0)))
            for q in (1, -1) if y < 4 else (-1,):  # the rails on its flanks
                f.rail(g, at, front - 0.10, front + 2.0, y + q * 0.155, low - 0.20, 0.050, skin, s, 0.25)
                for t in (0.35, 0.65):
                    g.box("Rail foot", at(front + 2.0 * t, s * (y + q * 0.09), low - 0.20), (0.16 * at.s, 0.09 * at.s, 0.05 * at.s), "EagleSill")
        g.ball("Wingtip receiver", at(14.02, s * 6.44, 0.318), (0.017, 0.0080, 0.0080), "EagleFaded" if kind.conformal else "JetHelmet", 16, 10)
        f.lamp(g, wing.at(6.46, 0.30, 1), 0.0060, "JetRed" if s > 0 else "JetGreen")
        for y in (4.5, 4.9, 5.3, 5.65):
            c = Vector(wing.at(y, 0.995))
            g.tube("Static wick", c, c - Vector((0.020, 0, 0)), 0.0009, seam, 0.0005, 5)
    for plane in planes:
        c = at(17.45, plane.sign * 1.76, 0.200)
        g.tube("Tailplane shaft", c, at(17.45, plane.sign * 1.86, 0.200), 0.0105, "EagleSteel", n=16)
        g.tube("Shaft collar", c, at(17.45, plane.sign * 1.822, 0.200), 0.0165, "EagleSill", 0.0145, 18)
    for fin in fins:
        s = fin.sign
        if s < 0 or kind.crew > 1:
            g.ball("Boom receiver", at(19.05, s * 1.608, 0.200), (0.017, 0.0145, 0.0150), "EagleSill", 16, 10)
        big = kind.feathers or s > 0
        r = 0.088 if big else 0.046
        pod = [(17.20, 0.004), (17.26, 0.35 * r), (17.36, 0.68 * r), (17.52, 0.95 * r), (17.62, r), (18.40, r), (18.48, 0.86 * r), (18.52, 0.45 * r), (18.53, 0.004)]
        turned(g, "Fin pod", [((at.middle - d) * at.s, q * at.s) for d, q in pod], "EagleFaded" if not kind.conformal else skin, 22, (0, s * 1.62 * at.s, (3.545 - at.low) * at.s))
        for z, q, paint in ((3.33, 0.050, "JetHelmet"), (3.14, 0.044, "JetRed")):  # the receiver and the beacon behind the tip
            d = sum(sample(FIN, z)[:2]) - 0.02
            q *= 1.35 if kind.feathers else 1
            turned(g, "Fin receiver", [((at.middle - e) * at.s, w * at.s) for e, w in ((d - 0.26, 0.003), (d - 0.18, 0.7 * q), (d - 0.06, q), (d + 0.04, q))], skin, 16, (0, s * 1.62 * at.s, (z - at.low) * at.s))
            g.ball("Fin light", at(d + 0.05, s * 1.62, z), (0.010, q * 0.86 * at.s, q * 0.86 * at.s), paint, 14, 8)
        if kind.feathers:  # warning aerials of the new electronic-warfare suite
            for face in (1, -1):
                g.ball("Fin blister", fin.at(3.18, 0.16, face), (0.026, 0.0085, 0.0085), skin, 12, 8)
    # Aerials, probes and lights on the body.
    k.blade(g, *whole.top(8.66, 0), 0.052, 0.040, skin, 0.35, thick=0.0035)
    for d, y, high in ((3.25, 0.13, 0.046), (4.10, -0.13, 0.046), (6.2, 0, 0.036)):
        k.blade(g, *whole.below(d, y), high, 0.024, skin, 0.25, False)
    k.blade(g, *whole.below(10.2, 0), 0.030, 0.040, skin, 0.4, False)
    for s in (1, -1):
        side = whole.side(s)
        p = Vector(side(3.05, 0.08))  # the pitot probe, browned by its own heating
        f.vane(g, p, (-0.005, s * 0.023, -0.011), 0.036, 0.0032, "EagleRod")
        g.box("Probe foot", p, (0.022, 0.003, 0.009), "EagleSteel", 0.001, Matrix.Rotation(-s * 0.35, 4, "X"))
        g.tube("Probe tip", p + Vector((0.030, s * 0.023, -0.011)), p + Vector((0.034, s * 0.023, -0.011)), 0.0019, "EagleScorch", n=8)
        p = Vector(side(2.95, 0.34))  # the cone that feels the angle of attack
        g.tube("Probe disc", p - Vector((0, s * 0.001, 0)), p + Vector((0, s * 0.0022, 0)), 0.0100, "JetPetal", 0.0085, 18)
        g.tube("Probe cone", p, p + Vector((-0.001, s * 0.030, 0.001)), 0.0040, "EagleSill", 0.0007, 10)
        for d, z in ((3.34, 0.22), (3.34, 0.14)):  # static ports
            p = Vector(side(d, z))
            g.tube("Static port", p - Vector((0, s * 0.001, 0)), p + Vector((0, s * 0.0010, 0)), 0.0055, "JetPetal", n=14)
            g.tube("Static hole", p, p + Vector((0, s * 0.0013, 0)), 0.0016, "JetBlack", n=6)
        f.lamp(g, side(6.95, -0.32), 0.0065, "JetRed" if s > 0 else "JetGreen", 1.5)
    f.lamp(g, whole.top(12.62, 0), 0.0070, "JetRed", 1.3)
    f.lamp(g, whole.below(12.0, 0), 0.0070, "JetRed", 1.3)
    if kind.conformal:
        for s in (1, -1):  # stub pylons on the tanks: a long one under each and three on its side
            stubs = [(1.70, -0.66, -pi / 2, 8.95, 6.1, 0.17, (0.12, 0.36, 0.62, 0.86))] + [(2.02, -0.38, -0.98, d, 1.05, 0.27, (0.25, 0.75)) for d in (9.35, 11.35, 13.35)]
            for y, z, lean, front, long, deep, feet in stubs:
                wide = 0.10 if long > 2 else 0.17
                stub = Foil(g, at, "Tank pylon", [(0, front, long, 0, wide / long), (deep * 0.7, front + 0.10, long - 0.16, 0, wide / long), (deep, front + 0.16, long - 0.26, 0, 0.7 * wide / long)], skin, (y, z), lean, s, 0.16, 0.5)
                for face in (1, -1):
                    seams(g, stub.on(face), [[(front + long * q, 0.55 * deep), (front + long * q, 0.94 * deep)] for q in ((0.2, 0.4, 0.6, 0.8) if long > 2 else (0.35, 0.65))], 0.0015, seam)
                    rivets(g, stub.on(face), [(front + long * lerp(0.16, 0.82, i / 7), 0.86 * deep) for i in range(8)], 0.0012, kind.line)
                for t in feet:
                    c, way = at(front + long * t, s * (y + deep * cos(lean)), z + deep * sin(lean)), Vector((0, s * sin(-lean), cos(lean)))
                    claws(g, c, Vector((0, s * cos(lean), sin(lean))), way)


def lines(g, at, kind, body, trunk, booms, tank, wings, planes, fins, parts):
    seam, line, dark = kind.seam, kind.line, kind.ink
    whole, hull = Cast(at, parts), Cast(at, parts[:3])
    top, below = whole.top, whole.below
    on, end = body.point, body.period
    around = lambda d, a=0.0, b=None, n=64: [(d, lerp(a, end if b is None else b, i / n)) for i in range(n + 1)]
    across = lambda d, a, b, n=16: [(d, lerp(a, b, i / n)) for i in range(n + 1)]
    # The radome's joint, the panel on top of it and the joints of the nose.
    seams(g, on, [around(2.53)], 0.0034, dark)
    seams(g, on, [around(2.60)], 0.0015, seam)
    seams(g, on, [around(d, 3.1, end - 3.1) for d in GLASS], 0.0026, seam, 0.0016, step=0.02)  # over the joints between lengths of skin
    rivets(g, on, [(2.66, end * i / 36) for i in range(36)], 0.0012, line)
    k.tile(g, "Nose panel", top, [(2.74, -0.15), (3.00, -0.15), (3.00, 0.15), (2.74, 0.15)], "EagleSill", 0.0010, m=3, step=0.02)
    seams(g, top, [[(2.72, -0.17), (3.02, -0.17), (3.02, 0.17), (2.72, 0.17), (2.72, -0.17)]], 0.0018, seam, step=0.01)
    seams(g, on, [[(1.50, t), (2.50, t)] for t in (4.4, 6.0, 8.2, end - 4.4, end - 6.0, end - 8.2)], 0.0022, line if kind.clouds else "EagleTitanium")  # they lead lightning off
    # The back: the intake ramps and their hinges, joints across the trunks, and the speed brake.
    for s in (1, -1):
        seams(g, top, [across(5.80, s * 0.77, s * 1.40), across(6.86, s * 0.77, s * 1.43)], 0.0036, "EagleVent")
        seams(g, top, [across(7.585, s * 0.77, s * 1.47)], 0.0040, dark)
        seams(g, top, [across(8.52, s * 0.80, s * 1.50), across(9.60, s * 0.60, s * 1.52), across(10.45, s * 0.52, s * 1.95), across(12.42, s * 0.46, s * 1.95), across(13.90, s * 0.10, s * 1.28), across(15.35, s * 0.12, s * 1.16)], 0.0017, seam)
        seams(g, top, [[(7.60, s * 1.02), (9.60, s * 0.98), (12.42, s * 0.98)], [(9.60, s * 1.36), (15.3, s * 1.33)], [(12.42, s * 1.70), (15.2, s * 1.72)], [(12.42, s * 0.64), (16.2, s * 0.64)]], 0.0016, seam)
        rivets(g, top, [(lerp(7.7, 12.3, i / 30), s * 1.40) for i in range(31)] + [(lerp(9.5, 12.3, i / 20), s * 1.04) for i in range(21)] + [(lerp(12.5, 16.1, i / 24), s * 0.70) for i in range(25)], 0.0012, line)
        for d in (8.58, 9.67, 10.52, 12.50, 13.97):
            rivets(g, top, [(d, s * lerp(0.80, 1.36, i / 12)) for i in range(13)], 0.0012, line)
        for d0, d1, y0, y1 in ((9.80, 10.32, 1.08, 1.30), (10.7, 11.5, 1.06, 1.30), (11.6, 12.3, 1.45, 1.78), (12.7, 13.6, 1.42, 1.62), (14.1, 15.0, 0.42, 0.86)):
            hatch(g, top, d0, d1, s * y0, s * y1, seam, line)
        # Louvred vents on the intake, behind it and on the shoulder.
        for d0, d1, y0, y1, n in ((7.02, 7.22, 0.86, 1.04, 6), (8.93, 9.12, 0.92, 1.38, 6)):
            vent(g, top, d0, d1, s * y0, s * y1, n, line)
    rivets(g, top, [(lerp(9.7, 12.3, i / 26), s * lerp(0.31, 0.37, i / 26)) for i in range(27) for s in (1, -1)] + [(12.34, lerp(-0.36, 0.36, i / 12)) for i in range(13)], 0.0012, line)
    seams(g, top, [across(8.22, -0.60, 0.60), across(8.52, -0.57, 0.57)], 0.0016, seam)
    vent(g, top, 7.90, 8.12, -0.34, 0.34, 8, "EagleFaded")  # the cooling air leaves behind the canopy
    seams(g, top, [[(7.88, -0.36), *across(7.88, -0.36, 0.36), *across(8.14, 0.36, -0.36), (7.88, -0.36)]], 0.0022, seam)
    shoulders(g, at, kind, booms, whole)
    for s in (1, -1):
        side, flank = whole.side(s), hull.side(s)
        seams(g, side, [[(2.62, 0.52), (3.30, 0.56), (4.60, 0.60), (5.60, 0.62)], [(4.62, 0.60), (4.62, -0.34)], [(2.62, -0.16), (5.60, -0.20)]], 0.0017, seam)
        for d0, d1, z0, z1 in ((2.74, 3.52, 0.18, 0.46), (3.76, 4.50, 0.22, 0.52), (4.74, 5.45, 0.26, 0.54), (3.76, 4.50, -0.12, 0.08)):
            hatch(g, side, d0, d1, z0, z1, seam, line)
        if s > 0:  # the boarding ladder's door
            seams(g, flank, [[(5.36, 0.72), (5.40, 0.30)]], 0.0045, "EagleVent", step=0.01)
        disc = lambda q: [(7.05 + q * cos(a), 0.93 + q * sin(a)) for a in (i * tau / 20 for i in range(20))]
        k.tile(g, "Side vent", flank, disc(0.075), "EagleVent", 0.0012, (0, s, 0), 3)
        seams(g, flank, [[*disc(0.09), disc(0.09)[0]]], 0.0026, seam)
        if kind.feathers:  # a dark bay of the electronic-warfare suite below the rear seat
            bay = [(5.62, 0.86), (6.14, 0.90), (6.10, 0.74), (5.92, 0.62), (5.68, 0.72)]
            k.tile(g, "Warning bay", flank, bay, "EagleVent", 0.0012, (0, s, 0), 3)
            seams(g, flank, [[*bay, bay[0]]], 0.0050, kind.skin, 0.0022, step=0.02)
        # The intake's flank, with its bleed vent, and the lip's reinforced edge.
        foot = 0.24 if kind.conformal else -0.48
        edge = [(raked(5.65, z) + 0.13, z) for z in (0.52, lerp(0.52, foot, 0.5), foot)]
        seams(g, side, [edge], 0.0018, seam)
        rivets(g, side, [(raked(5.65, z) + 0.07, z) for z in (lerp(0.52, foot, i / 14) for i in range(15))], 0.0012, line)
        if not kind.conformal:
            seams(g, side, [[(8.30, 0.02), (8.30, -0.50)], [(9.60, -0.16), (9.60, -0.50)], [(11.1, -0.18), (11.1, -0.50)], [(12.7, -0.16), (12.7, -0.50)], [(8.30, -0.24), (14.2, -0.22)]], 0.0018, seam)
            for d0, d1 in ((8.45, 9.3), (9.8, 10.8), (11.3, 12.4), (12.9, 13.8)):
                hatch(g, side, d0, d1, -0.46, -0.28, seam, line)
        # The star, the rescue arrow, formation lights.
        k.insignia(g, whole.mark(5.02 if kind.crew > 1 else 4.72, 0.02, "side", s), 0.155 * at.s, kind.star, kind.skin, gap=0.0012, bend=3)
        f.lettering(g, "RESCUE", whole.mark(4.10, 0.69, "side", s), 0.34 * at.s, dark)
        f.strip(g, side, 3.72, -0.005 - 0.17, 4.42, -0.17 - 0.005, 0.013, "EagleTape")
        f.strip(g, side, 15.62, 0.42, 16.02, 0.41, 0.013, "EagleTape")
        f.strip(g, wings[0 if s > 0 else 1].on(1), 14.66, 6.33, 15.10, 6.11, 0.012, "EagleTape")
    if kind.conformal:
        tanks(g, kind, tank)
    belly(g, at, kind, below, seam, line, dark)
    lifting(g, at, kind, wings, planes, fins)
    small(g, at, kind, body, whole)


def small(g, at, kind, body, whole):
    """What a walk round the aircraft shows: catches, vents, drains, sensors, warnings and small print."""
    seam, line, dark, note = kind.seam, kind.line, kind.ink, kind.note
    top, on, one = whole.top, body.point, kind.crew == 1
    write = lambda mark, w, n, i, high=0.0030, paint=note: f.placard(g, mark, w, n, paint, high, seed=i)
    for s in (1, -1):
        side = whole.side(s)
        up, under = (lambda d, y, gap=0, s=s: top(d, s * y, gap)), (lambda d, y, gap=0, s=s: whole.below(d, s * y, gap))
        # The nose: a double row of screws on each cheek, catches on the avionics doors.
        rivets(g, on, [(2.68 + 0.038 * i, s * (4.10 + q)) for i in range(20) for q in (-0.09, 0.09)], 0.0010, seam)
        seams(g, on, [[(2.62, s * 4.10), (3.44, s * 4.10)]], 0.0014, seam)
        catches(g, side, [(d, z) for a, b, z in ((2.74, 3.52, 0.20), (3.76, 4.50, 0.24), (4.74, 5.45, 0.28)) for d in (lerp(a, b, q) for q in (0.2, 0.5, 0.8))], 0.055, 0.022, line)
        catches(g, side, [(d, z) for a, b, z in ((3.76, 4.50, -0.10), (3.76, 4.50, 0.06)) for d in (lerp(a, b, q) for q in (0.2, 0.5, 0.8))], 0.055, 0.022, line)
        k.tile(g, "Rescue arrow", side, [(3.52, 0.685), (3.64, 0.725), (3.64, 0.70), (3.84, 0.70), (3.84, 0.67), (3.64, 0.67), (3.64, 0.645)], dark, 0.0013, (0, s, 0), 3)
        f.panel(g, side, [(3.60, 0.545), (3.84, 0.555), (3.84, 0.625), (3.60, 0.615)], seam, line, pitch=0.08, inset=0.018)  # the canopy's outside handle
        for d, z in ((5.02, 0.755), *(((6.62, 0.93),) if not one else ())):  # beware of the ejection seat
            f.warning(g, whole.mark(d, z, "side", s), 0.021, note)
        write(whole.mark(4.60, 0.725, "side", s), 0.075, 2, 3 + s, 0.0040, "EagleGrey" if kind.clouds else note)  # the crew's names
        prints = ((2.86, -0.04, 0.04, 2), (3.60, 0.06, 0.04, 1), (4.10, -0.30, 0.05, 1), (6.52, 0.36, 0.045, 3), (7.62, 0.98, 0.04, 2))
        for i, (d, z, w, n) in enumerate(prints):
            write(whole.mark(d, z, "side", s), w, n, i)
        if s > 0:  # the boarding ladder's door and its two kick-in steps
            f.panel(g, side, [(5.02, 0.36), (5.28, 0.36), (5.28, 0.62), (5.02, 0.62)], seam, line, pitch=0.07)
            catches(g, side, [(5.08, 0.60), (5.22, 0.60)], 0.05, 0.024)
            for z in (0.18, -0.30):
                seams(g, side, [[(5.03, z - 0.01), (5.21, z - 0.01), (5.21, z + 0.085), (5.03, z + 0.085), (5.03, z - 0.01)]], 0.0022, seam)
        # The intake: the ramp's hinge, screws along its joints, the plate it breathes through, its pivot and a door on the flank.
        catches(g, up, [(6.86, 0.82 + 0.066 * i) for i in range(9)], 0.052, 0.026, seam)
        rivets(g, up, [(d, lerp(0.81, 1.39, i / 11)) for d in ((5.89, 6.74, 6.98, 7.50, 7.67) if one else (5.89, 6.74, 7.67)) for i in range(12)], 0.0011, line)
        rivets(g, up, [(7.06 + 0.036 * i, 1.12 + 0.036 * j + 0.018 * (i % 2)) for i in range(5) for j in range(7)], 0.0017, "JetBlack")
        seams(g, up, [[(7.02, 1.09), (7.24, 1.09), (7.24, 1.38), (7.02, 1.38), (7.02, 1.09)]], 0.0018, seam)
        disc = lambda q, n=20: [(6.90 + q * cos(i * tau / n), 0.40 + q * sin(i * tau / n)) for i in range(n)]
        seams(g, side, [[*disc(r), disc(r)[0]] for r in (0.095, 0.045)], 0.0022, seam)
        rivets(g, side, disc(0.070, 8), 0.0014, line)
        f.panel(g, side, [(6.86, 0.02), (7.02, 0.02), (7.02, 0.26), (6.86, 0.26)], seam, line, pitch=0.07)
        for d, y in ((5.96, 0.92), (5.96, 1.26), (6.70, 0.92), (6.70, 1.26), (7.74, 1.10), (8.78, 1.12), (9.90, 0.86), (12.60, 1.20), (13.40, 1.12), (12.66, 1.86), (10.80, 1.72)):
            write(whole.mark(d, s * y, "top"), 0.045, 1, int(d * 10))
        # The back: screws beside the speed brake and across the engine decks, lifting points, and three holes that breathe.
        n = 28 if one else 16
        rivets(g, up, [(lerp(9.62, 12.36, i / n), sample(BRAKE, lerp(9.62, 12.36, i / n))[0] + 0.045) for i in range(n + 1)] + [(12.50, 0.06 + 0.08 * i) for i in range(5)], 0.0011, line)
        rivets(g, up, [(d, lerp(0.16, 1.18, i / 12)) for d in (13.05, 13.82, 14.66, 15.28, 15.42) for i in range(0, 13, 1 if one else 2)], 0.0011, line)
        rivets(g, up, [(13.30, 0.58 + 0.055 * i) for i in range(3)], 0.0036, "JetBlack", 0.0012)
        for d, y in ((10.10, 0.74), (12.20, 1.62), (13.95, 0.36), (15.62, 0.64)):
            rim = [(d + 0.050 * cos(a), y + 0.050 * sin(a)) for a in (i * tau / 14 for i in range(15))]
            seams(g, up, [rim], 0.0020, seam)
            rivets(g, up, [(d, y)], 0.0040, "EagleSill", 0.0013)
        # Below: the engine doors' catches, bolts and drains in the bare titanium, and the countermeasures ahead of the wheels.
        catches(g, under, [(13.22 + 0.165 * i, y) for i in range(13) for y in (0.215, 0.605, 0.675, 1.165)])
        catches(g, under, [(8.66 + 0.25 * i, y) for i in range(7) for y in (0.375, 0.915)])
        seams(g, under, [[(d, lerp(0.16, 1.16, i / 14)) for i in range(15)] for d in (15.25, 15.78)], 0.0022, "EagleScorch")
        rivets(g, under, [(d, lerp(0.18, 1.14, i / 13)) for d in (15.31, 15.72, 15.84, 16.12) for i in range(14)], 0.0012, "EagleScorch")
        for d, y in ((15.55, 0.52), (15.95, 0.80), (13.70, 0.90), (10.42, 0.70), (8.40, 0.60)):
            c = Vector(under(d, y))
            g.tube("Drain mast", c + Vector((0, 0, 0.002)), c + Vector((-0.007, 0, -0.010)), 0.0024, "JetPetal", 0.0016, 8)
        for d in (9.93, *(() if not kind.feathers else (9.36,))):  # the newest carries more of them
            f.dispenser(g, under, d, d + 0.42, 0.97, 1.27, 5, 4)
        for i, (d, y, w) in enumerate(((8.22, 1.05, 0.05), (9.55, 0.55, 0.06), (10.60, 1.10, 0.08), (11.80, 0.62, 0.07), (13.05, 0.92, 0.08), (14.50, 0.42, 0.06), (14.95, 0.86, 0.06))):
            write(whole.mark(d, s * y, "below"), w, 2, 40 + i)
        write(whole.mark(16.42, 0.58, "side", s), 0.04, 2, 60)
        if not kind.conformal:  # the flush launchers along the lower edges
            for d in (8.95, 12.35):
                seams(g, under, [[(d, 1.31), (d + 2.0, 1.31), (d + 2.12, 1.36), (d + 2.0, 1.41), (d, 1.41), (d - 0.12, 1.36), (d, 1.31)]], 0.0026, dark)
                for q in (0.42, 1.38):
                    k.tile(g, "Launcher slot", under, [(d + q, 1.335), (d + q + 0.26, 1.335), (d + q + 0.26, 1.385), (d + q, 1.385)], "EagleVent", 0.0011, (0, 0, -1), 2)
                    claws(g, Vector(under(d + q + 0.36, 1.36)), Vector((0, 0, -1)), Vector((0, 1, 0)))
            f.panel(g, side, [(7.42, -0.10), (8.22, -0.10), (8.22, -0.50), (7.80, -0.50)], seam, line, pitch=0.09)
    mark = whole.mark(8.18, 1.10, "top")
    f.lettering(g, "".join(kind.serial), lambda a, b, gap: mark(-a, -b, gap), 0.50 * at.s, dark, 0.0016)  # read from ahead, by the tanker's crew
    for d in (3.20, 4.62):  # flush aerials under the nose
        k.tile(g, "Flush aerial", whole.below, [(d, -0.045), (d + 0.10, -0.045), (d + 0.10, 0.045), (d, 0.045)], "EagleFrame", 0.0011, (0, 0, -1), 2)
        seams(g, whole.below, [[(d - 0.02, -0.06), (d + 0.12, -0.06), (d + 0.12, 0.06), (d - 0.02, 0.06), (d - 0.02, -0.06)]], 0.0016, seam)
    rivets(g, whole.below, [(lerp(15.3, 16.8, i / 14), q * lerp(0.066, 0.030, i / 14)) for i in range(15) for q in (1, -1)], 0.0011, "EagleScorch")


def shoulders(g, at, kind, booms, whole):
    """The gun in the starboard shoulder, the refuelling slot in the port one, and the seams of both."""
    seam, line, dark = kind.seam, kind.line, kind.ink
    for s, boom in zip((1, -1), booms):
        on = flipped(boom.point, s)
        seams(g, on, [[(d, lerp(0.15, 7.6, i / 24)) for i in range(25)] for d in (8.30, 9.20)], 0.0018, seam)
        seams(g, on, [[(d, lerp(0.6, 7.6, i / 24)) for i in range(25)] for d in (15.10, 16.55, 17.35)], 0.0024, seam)
        seams(g, on, [[(7.3, 3.4), (9.6, 3.2)], [(15.1, 4.9), (18.4, 4.8)]], 0.0016, seam)
        rivets(g, on, [(d, lerp(0.8, 7.2, i / 14)) for d in (8.36, 15.18, 16.62, 17.42) for i in range(15)], 0.0012, line)
        top = whole.top
        if s < 0:
            port = lambda q, e: [(8.02 - q * (0.30 * cos(a / 2) ** 2 - 0.03), 2.10 + e * sin(a) * (0.35 + 0.65 * sin(a / 2) ** 2)) for a in (i * tau / 28 for i in range(28))]
            k.tile(g, "Gun port", on, port(1.0, 0.80), "JetBlack", 0.0014, (0.3, -0.5, 1), 4)
            seams(g, on, [[*port(1.05, 0.90), port(1.05, 0.90)[0]]], 0.0040, "EagleSteel", 0.0022)
            a, b = Vector(on(8.12, 2.10, -0.0190)), Vector(on(7.88, 2.10, 0.0030))
            way = (b - a).normalized()
            across = way.cross(Vector((0, 0, 1))).normalized()
            up = across.cross(way)
            g.tube("Gun clamp", a.lerp(b, 0.80), a.lerp(b, 0.88), 0.0088, "EagleRod", 0.0088, 16)
            for i in range(6):  # its six barrels
                c = across * 0.0056 * cos(i * tau / 6) + up * 0.0056 * sin(i * tau / 6)
                g.tube("Gun barrel", a + c, b + c, 0.0024, "EagleRod", n=8)
                g.tube("Gun bore", b + c, b + c + way * 0.0003, 0.0014, "JetBlack", n=6)
            for d0, d1, y0, y1, n in ((8.58, 8.74, 1.60, 1.76, 4), (9.32, 9.68, 1.56, 1.84, 9)):
                vent(g, top, d0, d1, -y0, -y1, n, line)
        else:
            slot = [(8.42, 1.56), (9.02, 1.56), (9.12, 1.62), (9.12, 1.76), (9.02, 1.81), (8.42, 1.775), (8.42, 1.56)]
            seams(g, top, [slot, [(8.05, 1.56), (8.42, 1.56)], [(8.05, 1.56), (8.05, 1.73)], [(8.42, 1.665), (8.30, 1.665)]], 0.0042, dark)
            rivets(g, top, [(lerp(8.5, 9.0, i / 6), y) for i in range(7) for y in (1.60, 1.75)], 0.0013, line)
            for y in (1.52, 1.84):  # lamps that light the slipway for the boom operator
                f.lamp(g, top(8.36, y), 0.0034, "JetHud", 1.5)


def tanks(g, kind, tank):
    """Joints and covers of the conformal tanks."""
    for s in (1, -1):
        on = flipped(tank.point, s)
        seams(g, on, [[(d, lerp(1.2, 7.8, i / 16)) for i in range(17)] for d in (8.30, 10.20, 12.60, 14.70)] + [[(8.30, 3.1), (14.70, 3.1)], [(8.30, 5.6), (14.70, 5.6)]], 0.0017, kind.seam)
        rivets(g, on, [(d, lerp(2.0, 7.2, i / 12)) for d in (8.38, 10.28, 12.68, 14.62) for i in range(13)], 0.0012, kind.line)
        for d0, d1 in ((8.7, 9.3), (10.7, 11.5), (13.1, 13.9)):
            hatch(g, on, d0, d1, 3.5, 4.4, kind.seam, kind.line)
        rivets(g, on, [(lerp(8.4, 14.6, i / 32), t) for t in (2.92, 5.42) for i in range(33)], 0.0011, kind.line)
        for d, t, q in ((8.95, 6.0, 0.05), (12.20, 3.7, 0.04), (14.10, 3.6, 0.05), (9.60, 2.55, 0.04)):  # filler caps and tie-downs
            seams(g, on, [[(d + 2 * q * cos(a), t + 7 * q * sin(a)) for a in (i * tau / 14 for i in range(15))]], 0.0020, kind.seam)
        for i, (d, t) in enumerate(((7.98, 3.6), (8.02, 4.6), (10.25, 4.0), (12.72, 4.2), (14.35, 4.3), (11.9, 2.4))):
            f.placard(g, lambda a, b, gap, d=d, t=t: on(d + s * a * 5.4, t - b * 14, gap), 0.038, 4 if i < 2 else 2, kind.note, 0.0028, seed=80 + i)
        # The ram inlet that cools the tank's fuel, with a smaller one above it.
        for d, t, r, long in ((9.86, 3.25, 0.0135, 0.085), (9.98, 2.05, 0.0075, 0.050)):
            c = Vector(on(d, t, 0.45 * r))
            turned(g, "Ram inlet", [(-long, 0.15 * r), (-0.62 * long, 0.80 * r), (0, r), (0.0015, 0.94 * r), (0, 0.84 * r), (-0.010, 0.78 * r)], kind.skin, 18, c, False)
            k.outward(g.mesh("Ram duct", [c + Vector((-0.008, 0.8 * r * cos(i * tau / 18), 0.8 * r * sin(i * tau / 18))) for i in range(18)], [tuple(range(18))], "JetBlack"), Vector((1, 0, 0)))


def belly(g, at, kind, below, seam, line, dark):
    across = lambda d, w, n=20: [(d, lerp(-w, w, i / n)) for i in range(n + 1)]
    doors = [[(5.95, -0.17), (7.75, -0.17), (7.75, 0.17), (5.95, 0.17), (5.95, -0.17)], *both([(10.75, 0.42), (12.75, 0.42), (12.85, 1.02), (12.55, 1.30), (10.95, 1.30), (10.75, 1.05), (10.75, 0.42)])]
    seams(g, below, doors, 0.0034, dark)
    seams(g, below, [[(5.95, 0), (7.75, 0)], *both([(10.80, 0.84), (12.80, 0.84)])], 0.0024, seam)
    for outline in doors:
        cd, cy = (sum(p[i] for p in outline[:-1]) / (len(outline) - 1) for i in (0, 1))
        inset = lambda p: (lerp(p[0], cd, 0.06), lerp(p[1], cy, 0.14))
        rivets(g, below, [(lerp(inset(a)[0], inset(b)[0], t), lerp(inset(a)[1], inset(b)[1], t)) for a, b in zip(outline, outline[1:]) for t in (0.05, 0.28, 0.5, 0.72, 0.95)], 0.0013, line)
    seams(g, below, [across(d, 1.38) for d in (9.60, 10.45, 13.10)] + [across(8.55, 0.44), *both([(8.55, lerp(0.76, 1.38, i / 8)) for i in range(9)])] + [across(d, 1.10) for d in (14.60, 15.40)], 0.0018, seam)
    seams(g, below, [p for path in ([(8.55, 0.34), (10.45, 0.34)], [(8.55, 0.95), (10.45, 0.95)], [(13.10, 0.18), (15.9, 0.18)], [(13.10, 0.64), (16.2, 0.64)]) for p in both(path)], 0.0016, seam)
    for s in (1, -1):
        for d0, d1, y0, y1 in ((8.75, 9.45, 0.76, 1.12), (9.75, 10.3, 0.46, 0.86), (13.3, 14.4, 0.26, 0.58), (13.3, 14.4, 0.70, 1.12), (14.75, 15.3, 0.72, 1.02)):
            hatch(g, below, d0, d1, s * y0, s * y1, seam, line)
    seams(g, below, [[(15.25, -0.085), (16.9, -0.04)], [(15.25, 0.085), (16.9, 0.04)], [(15.25, -0.085), (15.25, 0.085)]], 0.0024, dark)
    g.line("Arresting hook", [below(d, 0, 0.004 + 0.002 * i) for i, d in enumerate((15.35, 16.0, 16.6, 17.1))], 0.0065, "EagleSteel", 10)
    g.box("Hook shoe", below(17.15, 0, 0.010), (0.026, 0.016, 0.012), "EagleScorch", 0.003)


def lifting(g, at, kind, wings, planes, fins):
    """Joints, control surfaces and markings of the wings, tailplanes and fins."""
    seam, line, dark = kind.seam, kind.line, kind.ink
    lead = lambda y: sample(WING, y)[0]
    seams = partial(k.seams, step=0.14)  # nothing here curves along a line
    for wing in wings:
        s = wing.sign
        for face in (1, -1):
            skin = wing.on(face)
            seams(g, skin, [[(lead(2.1) + 0.55, 2.10), (lead(5.74) + 0.22, 5.74)], [(13.55, 2.10), (14.02, 3.98), (14.72, 5.74)], [(11.80, 2.10), (13.05, 3.98), (14.10, 5.74)], [(lead(3.98), 3.98), (14.56, 3.98)], [(lead(5.74), 5.74), (15.22, 5.74)], [(lead(2.95) + 0.5, 2.95), (13.74, 2.95)], [(lead(4.9) + 0.34, 4.90), (14.38, 4.90)]], 0.0016, seam)
            rows = [((lead(2.2) + 0.62, 2.15), (lead(5.7) + 0.28, 5.70), 30), ((13.63, 2.15), (14.10, 3.95), 12), ((14.11, 4.02), (14.78, 5.70), 12), ((11.90, 2.15), (13.12, 3.95), 14), ((14.48, 2.15), (14.48, 3.92), 14), ((14.50, 4.05), (15.12, 5.70), 12)]
            rivets(g, skin, [(lerp(a[0], b[0], i / n), lerp(a[1], b[1], i / n)) for a, b, n in rows for i in range(n + 1)], 0.0012, line)
            hinge = lambda y: 14.56 if y < 4 else lerp(14.57, 15.21, (y - 4.005) / 1.73)
            rear = lambda y: sum(sample(WING, y)[:2])
            fine = 1 if kind.crew == 1 else 3
            ribs = [(lerp(lead(y) + 0.62, hinge(y) - 0.12, i / 22), y + q) for y in (2.95, 3.98, 4.90) for q in (-0.030, 0.030) for i in range(0, 23, fine)]
            spars = [(lerp(a, b, i / 26), lerp(2.15, 3.94, i / 26)) for a, b in ((11.74, 12.98), (13.48, 13.94)) for i in range(0, 27, fine)] + [(lerp(a, b, i / 22), lerp(4.04, 5.70, i / 22)) for a, b in ((13.02, 14.01), (13.97, 14.63)) for i in range(0, 23, fine)]
            rivets(g, skin, ribs + spars, 0.0011, line)
            # The flap and the aileron: their ribs, and screws behind the hinge and along the trailing edge.
            seams(g, skin, [[(hinge(y) + 0.035, y), (rear(y) - 0.012, y)] for y in (2.72, 3.36, 4.58, 5.16)], 0.0014, seam)
            rivets(g, skin, [(hinge(y) + q, y) for y in (lerp(2.16, 5.69, i / 36) for i in range(0, 37, fine)) if abs(y - 4) > 0.03 for q in (0.055, 0.105)] + [(rear(y) - 0.055, y) for y in (lerp(2.16, 5.69, i / 24) for i in range(0, 25, fine)) if abs(y - 4) > 0.03], 0.0010, line)
            for i, (d, y, w) in enumerate(((14.88, 3.04, 0.07), (15.24, 4.86, 0.07), (12.40, 2.52, 0.08), (13.30, 3.50, 0.06), (14.05, 4.45, 0.06), (10.60, 2.25, 0.06), (13.62, 5.45, 0.05))):
                f.placard(g, wing.mark(d, y, face), 0.8 * w, 1 + i % 2, kind.note, 0.0030, seed=i)
            k.tile(g, "Fuel vent", skin, [(15.36, 5.785), (15.56, 5.785), (15.56, 5.812), (15.36, 5.812)], "EagleVent", 0.0010, (0, 0, face), 2)
            f.panel(g, skin, [(14.98, 5.90), (15.36, 5.90), (15.30, 6.12), (14.98, 6.12)], seam, line, pitch=0.09)
            if kind.conformal:  # a dark aerial in the leading edge beside the body
                k.tile(g, "Root aerial", skin, [(lead(2.12) + 0.03, 2.12), (lead(2.56) + 0.03, 2.56), (lead(2.56) + 0.22, 2.56), (lead(2.12) + 0.34, 2.12)], "EagleSill", 0.0010, (0, 0, face), 3, 0.1)
            for y in (2.45, 3.35):  # fuel-tank covers
                rim = [(13.0 + 0.26 * cos(a), y + 0.12 * sin(a)) for a in (i * tau / 18 for i in range(19))]
                seams(g, skin, [rim], 0.0016, seam)
                rivets(g, skin, [(lerp(13.0, d, 0.84), lerp(y, e, 0.84)) for d, e in rim[:-1]], 0.0010, line)
        face = 1 if s > 0 else -1
        k.insignia(g, wing.mark(14.12 if s > 0 else 13.9, 5.02, face), 0.30 * at.s, kind.star, kind.skin, gap=0.0012)
        if not kind.conformal:
            seams(g, wing.on(1), [[(9.95, 2.05), (10.02, 2.30), (9.74, 2.20)]], 0.0035, "EagleVent")
        f.lamp(g, wing.at(2.20, 0.0008), 0.0058, "JetRed", 1.2)  # one of three that flash against collisions
        for y, d in ((2.60, 14.30), (3.45, 14.30), (4.45, 14.47), (5.25, 14.77)):  # covers of the jacks and hinges below
            bulge(g, wing.on(-1), d, y, 0.34, 0.070, 0.0072, kind.skin)
            bulge(g, wing.on(-1), d + 0.40, y, 0.17, 0.045, 0.0045, kind.skin)
    for plane in planes:
        for face in (1, -1):
            skin = plane.on(face)
            seams(g, skin, [[(16.75, 2.02), (17.85, 2.86), (18.75, 3.86)], [(18.72, 2.02), (19.12, 3.80)], [(16.50, 1.98), (18.95, 1.98)], [(17.25, 2.86), (19.1, 2.86)], [(17.2, 2.0), (18.2, 2.0), (18.2, 2.62), (17.62, 2.62), (17.2, 2.0)]], 0.0017, seam)
            rivets(g, skin, [(lerp(16.85, 18.78, i / 18), lerp(2.05, 3.82, i / 18)) for i in range(19)] + [(lerp(18.66, 19.05, i / 12), lerp(2.05, 3.80, i / 12)) for i in range(13)], 0.0012, line)
        for y in (2.95, 3.35, 3.75, 4.05):
            c = Vector(plane.at(y, 0.995))
            g.tube("Static wick", c, c - Vector((0.020, 0, 0)), 0.0009, seam, 0.0005, 5)
        for face in (1, -1):
            skin = plane.on(face)
            nose = lambda y: sample(PLANE, y)[0]
            rivets(g, skin, [(lerp(nose(y) + 0.45, 18.85, i / 16), y + q) for y in (2.40, 2.96, 3.40) for q in (-0.026, 0.026) for i in range(0, 17, 1 if kind.crew == 1 else 3)] + [(nose(y) + 0.10, y) for y in (lerp(2.15, 3.80, i / 18) for i in range(19)) if abs(y - 2.86) > 0.05], 0.0010, line)
            for i, (d, y) in enumerate(((17.92, 2.32), (18.35, 3.20), (17.60, 2.70))):
                f.placard(g, plane.mark(d, y, face), 0.05, 1 + i % 2, kind.note, 0.0030, seed=70 + i)
    for fin in fins:
        hinge = lambda z: lerp(17.52, 17.86, (z - 0.95) / 1.30)
        for face in (1, -1):
            skin = fin.on(face)
            seams(g, skin, [[(15.85, 0.80), (17.80, 3.30)], [(17.76, 3.12), (18.42, 3.12)], [(hinge(2.25), 2.25), (18.16, 3.30)], [(15.62, 0.95), (17.52, 0.95)], [(16.42, 1.55), (hinge(1.55), 1.55)], [(16.98, 2.25), (hinge(2.25), 2.25)], [(17.42, 2.75), (18.40, 2.75)]], 0.0016, seam)
            rivets(g, skin, [(hinge(z) - 0.08, z) for z in (lerp(1.0, 2.2, i / 14) for i in range(15))] + [(lerp(15.97, 17.77, i / 22), lerp(0.86, 3.18, i / 22)) for i in range(23)] + [(18.32, lerp(2.32, 3.06, i / 10)) for i in range(11)], 0.0012, line)
            if face < 0:  # the code and serial are read from outside
                write = lambda d, z: fin.write(d, z, face)
                year, number = kind.serial
                f.lettering(g, "SD", write(17.18, 1.98), 0.66 * at.s, dark, 0.0020)
                f.lettering(g, "AF", write(16.36, 1.30), 0.17 * at.s, dark, 0.0020, 1)
                f.lettering(g, year, write(16.36, 1.13), 0.17 * at.s, dark, 0.0020, 1)
                f.lettering(g, number, write(16.86, 1.215), 0.62 * at.s, dark, 0.0020)
            f.strip(g, skin, 17.90, 3.03, 18.24, 3.03, 0.012, "EagleTape")
            ahead = lambda z: sample(FIN, z)[0]
            fine = 1 if kind.crew == 1 else 3
            rivets(g, skin, [(lerp(ahead(z) + 0.24, hinge(z) - 0.10, i / 16), z + q) for z in (0.95, 1.55, 2.25) for q in (-0.026, 0.026) for i in range(0, 17, fine)] + [(lerp(17.62, 18.36, i / 10), z) for z in (2.72, 2.78, 3.09, 3.15) for i in range(0, 11, fine)] + [(ahead(z) + 0.08, z) for z in (lerp(0.90, 3.25, i / 22) for i in range(0, 23, fine))], 0.0010, line)
            # The rudder's ribs and screws, the bulges over its hinges, and the wicks behind it.
            seams(g, skin, [[(hinge(z) + 0.03, z), (18.30 + 0.023 * z, z)] for z in (1.38, 1.82)], 0.0014, seam)
            rivets(g, skin, [(hinge(z) + q, z) for z in (lerp(1.0, 2.2, i / 14) for i in range(15)) for q in (0.055, 0.10)] + [(18.26 + 0.023 * z, z) for z in (lerp(1.0, 2.2, i / 9) for i in range(10))], 0.0010, line)
            for z in (1.12, 1.62, 2.10):
                bulge(g, skin, hinge(z) - 0.12, z, 0.20, 0.050, 0.0048, kind.skin)
            for i, (d, z, w) in enumerate(((17.98, 1.20, 0.05), (16.60, 1.68, 0.05), (18.05, 2.46, 0.04), (17.30, 2.62, 0.05), (16.10, 0.98, 0.06))):
                f.placard(g, fin.write(d, z, face), 0.8 * w, 1 + i % 2, kind.note, 0.0030, seed=60 + i)
            f.panel(g, skin, [(16.78, 1.00), (17.36, 1.00), (17.36, 1.10), (16.78, 1.10)] if face > 0 else [(17.02, 2.36), (17.42, 2.36), (17.42, 2.62), (17.22, 2.62)], seam, line, pitch=0.09, inset=0.022)
            if face > 0:  # bare metal at the foot, where the engines scorch it
                k.tile(g, "Scorched foot", skin, [(16.15, 0.625), (18.15, 0.625), (18.20, 0.90), (16.15, 0.90)], "EagleTitanium", 0.0008, (0, -fin.sign, 0), 2, 0.25)
                seams(g, skin, [[(16.15, 0.64), (16.15, 0.90), (18.20, 0.90)], [(17.10, 0.64), (17.10, 0.90)]], 0.0020, "EagleScorch")
                rivets(g, skin, [(lerp(16.2, 18.15, i / 26), 0.875) for i in range(27)], 0.0011, "EagleScorch")
        for z in (1.15, 1.60, 2.05, 2.45, 2.90):
            c = Vector(fin.at(z, 0.995))
            g.tube("Static wick", c, c - Vector((0.018, 0, 0)), 0.0009, seam, 0.0005, 5)


def f15(g, kind):
    at = Frame(5.4, 10.3, 0.35)
    body, trunk, booms, tank, wings, planes, fins, parts = airframe(g, at, kind)
    cockpit(g, at, body, kind)
    lines(g, at, kind, body, trunk, booms, tank, wings, planes, fins, parts)
    gear(g, at, kind, booms, tank, wings, planes, fins, Cast(at, parts))
    f.paint_over(g, at, PALETTE[kind.skin], kind.tone, {kind.skin}, 0.14)
    f.paint_over(g, at, PALETTE["EagleMetal"], scorched, {"EagleMetal"}, 0.20)
    f.paint_over(g, at, PALETTE["EagleWell"], sheltered, {"EagleWell"}, 0.30)
    k.quiet(g, 0.05)
    f.release(g)


EAGLE = Kind("EagleGrey", "EagleBlue", worn, "EagleSeam", "EagleLine", "EagleInk", "EagleLine", "EagleSeam", "EagleFrame", 1, False, False, ("84", "015"))
STRIKE = Kind("EagleGunship", None, plain, "EagleGroove", "EagleBolt", "EagleBlack", "EagleBlack", "EagleInk", "EagleSill", 2, True, False, ("89", "482"))
EAGLE_II = Kind("EagleSlate", None, plain, "EagleGroove", "EagleBolt", "EagleBlack", "EagleFaded", "EagleInk", "EagleSill", 2, True, True, ("21", "008"))

EXHIBITS = {"f15c": ("F-15C", lambda g: f15(g, EAGLE)), "f15e": ("F-15E", lambda g: f15(g, STRIKE)), "f15ex": ("F-15EX", lambda g: f15(g, EAGLE_II))}
