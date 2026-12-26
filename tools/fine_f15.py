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
from mathutils import Matrix, Vector

import fighter_kit as f
import fine_kit as k
from fighter_kit import Cast, Foil, Frame, Skin, both, glass, step
from fine_kit import placed, turned
from fleet_geometry import lerp, sample

PALETTE = {
    **f.PALETTE,
    "EagleGrey": "a7acaf", "EagleBlue": "7a8691", "EagleSeam": "4c5359", "EagleLine": "757d84", "EagleInk": "33383d",
    "EagleGunship": "565c61", "EagleSlate": "686e74", "EagleGroove": "24282b", "EagleBolt": "3b4044", "EagleBlack": "1b1e21", "EagleFaded": "7b8287",
    "EagleGlass": "8f9a93", "EagleFrame": "8d9499", "EagleSill": "43494d", "EagleMetal": "6a645a", "EagleScorch": "3d3833", "EagleSteel": "5b5650",
    "EagleCeramic": "a89d8a", "EaglePetal": "77716a", "EagleTitanium": "8d887d", "EagleDuct": "8b9195", "EagleVent": "15181a", "EagleTape": "c9bf6e",
}
FINISH = {
    **f.FINISH, "EagleGrey": (0.05, 0.42, 0.30), "EagleBlue": (0.05, 0.42, 0.30), "EagleGunship": (0.05, 0.44, 0.28), "EagleSlate": (0.05, 0.42, 0.30), "EagleGlass": (0, 0.04, 1.0),
    "EagleMetal": (0.9, 0.36, 0), "EagleScorch": (0.9, 0.42, 0), "EagleSteel": (1, 0.34, 0), "EaglePetal": (1, 0.40, 0), "EagleTitanium": (0.7, 0.42, 0.1), "EagleCeramic": (0.2, 0.55, 0.1),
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
    star: str  # the dark half of its insignia
    frame: str
    crew: int
    conformal: bool  # fuel tanks along the engine trunks
    feathers: bool  # nozzles with their outer petals
    serial: tuple


seams = partial(k.seams, step=0.055)
fasteners = partial(k.fasteners, sides=4)  # there are thousands, each a few millimetres across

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
            if sum(q.get(v, 0) for v in face.verts) > 0:
                face.material_index = len(obj.data.materials) - 1
        bm.to_mesh(obj.data)
        bm.free()


def worn(d, y, z, n):
    """The camouflaged one's paint: a darker radome, and soot around the engines."""
    return (0.60 if d < 2.53 else 0.97) - 0.22 * step(15.5, 16.4, d) * step(1.75, 1.35, abs(y)) * step(2.0, 0.9, z)


def plain(d, y, z, n):
    """One dark grey all over, faded unevenly by the sun and darker where hands and boots touch it."""
    fade = 0.86 + 0.16 * f.patchy((d, y, z), 0.55, 1.3) + 0.10 * f.patchy((d, y, z), 1.7, 5.2)
    if d < 2.53:
        return fade * 0.90
    return fade * (0.94 + 0.06 * step(-0.2, 0.6, n.z))


def scorched(d, y, z, n):
    """Bare metal, blued and browned in bands by the heat."""
    return 0.72 + 0.20 * sin(d * 13) * sin(d * 5.3 + 1) + 0.18 * f.patchy((d * 2.2, y, z), 1.5, 2.0) - 0.25 * step(17.05, 17.3, d)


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
    for s, boom in zip((1, -1), booms):
        with placed(g, mirror(s)):
            parts.append(trunk.shell(g, "Intake", skin, 5.65, 9.60, every=q * 0.180))
            hull = trunk.shell(g, "Engine trunk", skin, 9.60, 16.24, 0, 12, every=q * 0.180, extra=(15.25,))
            k.second_paint(g, hull, "EagleTitanium", lambda c: at.back(c)[0] > 15.25 and at.back(c)[2] < -0.16 - 0.07 * (at.back(c)[0] - 14.8))
            parts.append(hull)
            parts.append(boom.shell(g, "Shoulder", skin, 7.02, 15.10, 0, 8, every=q * 0.165, ends=("front",)))
            parts.append(boom.shell(g, "Tail boom", skin, 15.10, every=q * 0.175, ends=("back",)))
            if kind.conformal:
                parts.append(tank.shell(g, "Conformal tank", skin, t0=0, t1=8, every=0.215))
            intake(g, at, trunk, skin)
            engine(g, at, kind)
    # The keel between the engines runs out in a point, with the hook's housing under it.
    keel = Skin(at, [(15.2, [(0, 0.45), (0.10, 0.43), (0.14, 0.05), (0.13, -0.40), (0, -0.47)]), (16.4, [(0, 0.33), (0.070, 0.30), (0.080, 0.00), (0.080, -0.38), (0, -0.44)]), (17.0, [(0, 0.20), (0.048, 0.17), (0.055, -0.03), (0.055, -0.24), (0, -0.29)]), (17.5, [(0, 0.02), (0.020, 0.00), (0.026, -0.06), (0.024, -0.12), (0, -0.14)]), (17.66, [(0, -0.05), (0.004, -0.055), (0.005, -0.07), (0.004, -0.08), (0, -0.085)])])
    parts.append(keel.shell(g, "Keel", skin, every=0.12, ends=("back",)))
    wings, planes, fins = [], [], []
    for s in (1, -1):
        wings.append(Foil(g, at, "Wing", WING, skin, sign=s, every=q * 0.180))
        planes.append(Foil(g, at, "Tailplane", PLANE, skin, (0, 0.215), math.radians(-1), s, q * 0.180))
        fins.append(Foil(g, at, "Fin", FIN, skin, (1.62, 0), pi / 2, s, q * 0.150))
    parts += [foil.obj for foil in (*wings, *planes)]
    if kind.clouds:
        camouflage(g, at, [*parts, *(fin.obj for fin in fins)], kind.clouds)
    return body, trunk, booms, tank, wings, planes, fins, parts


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


def engine(g, at, kind):
    """The bare tail of the port engine and its nozzle."""
    y, z = ENGINE
    s = at.s
    shroud = [(16.00, 0.598), (16.22, 0.612), (16.60, 0.608), (17.00, 0.598), (17.26, 0.580), (17.295, 0.570), (17.29, 0.552), (17.00, 0.540)]
    turned(g, "Engine shroud", [((at.middle - d) * s, r * s) for d, r in shroud], "EagleMetal", 48, (0, y * s, (z - at.low) * s), False)
    on = lambda d, a, gap=0: at(d, y + (sample(shroud, d)[0] + gap / s) * cos(a), z + (sample(shroud, d)[0] + gap / s) * sin(a))
    turn = lambda d: [(d, i * tau / 48) for i in range(49)]
    seams(g, on, [turn(16.24), turn(16.80), turn(17.04)], 0.0034, "EagleScorch")
    seams(g, on, [[(16.24, a), (17.26, a)] for a in (0.6, 1.57, 2.5, 3.9, 5.5)], 0.0022, "EagleScorch")
    fasteners(g, on, [(d, i * tau / 40) for d in (16.30, 16.86) for i in range(40)], 0.0013, "EagleScorch")
    k.bore(g, "Shroud lining", [[at(d, y + r * cos(i * tau / 40), z + r * sin(i * tau / 40)) for i in range(40)] for d, r in ((17.29, 0.552), (16.95, 0.52), (16.90, 0.40))], "JetBlack")
    if kind.feathers:
        f.nozzle(g, at, y, z, [(17.20, 0.560), (17.40, 0.555), (17.65, 0.525), (17.90, 0.476), (18.10, 0.420)], [(18.085, 0.405), (17.85, 0.375), (17.40, 0.350), (16.95, 0.410)], 12, "EaglePetal")
        return
    f.nozzle(g, at, y, z, [(17.02, 0.500), (17.70, 0.390), (18.03, 0.372)], [(18.02, 0.357), (17.70, 0.330), (16.95, 0.420)], 15, "EagleSteel", "JetSeal", "EagleCeramic", 0.86)
    # Without the outer feathers the works lie open: links in pairs from the engine's rim to a ring of brackets on the petals.
    with placed(g, Matrix.Translation(at(17.0, y, z))):
        X = lambda d: (17.0 - d) * s
        spoke = lambda d, r, a: (X(d), r * s * cos(a), r * s * sin(a))
        g.torus("Nozzle ring", (X(17.72), 0, 0), (1, 0, 0), 0.408 * s, 0.0026, "EagleScorch", 30, 5)
        g.torus("Nozzle ring", (X(17.42), 0, 0), (1, 0, 0), 0.486 * s, 0.0026, "EagleMetal", 30, 5)
        half = pi / 15
        for i in range(15):
            a = i * 2 * half
            for t in (-1, 1):
                g.tube("Nozzle link", spoke(17.20, 0.545, a + t * half * 0.80), spoke(17.72, 0.420, a + t * half * 0.22), 0.0026, "EagleMetal", 0.0021, 6)
            g.tube("Nozzle strut", spoke(17.24, 0.520, a + half), spoke(17.86, 0.396, a + half), 0.0017, "EagleSteel", n=5)
            with placed(g, Matrix.Rotation(a, 4, "X")):
                g.box("Nozzle bracket", (X(17.735), 0, 0.412 * s), (0.017, 0.013, 0.008), "EagleMetal")
                g.box("Nozzle hinge", (X(17.90), 0, 0.387 * s), (0.030, 0.004, 0.004), "EagleSteel")


def cockpit(g, at, body, kind):
    two = kind.crew > 1
    floor = [(3.36, 0.86), (3.70, 0.74), (4.05, 0.16), (6.95 if two else 5.60, 0.16), (7.05 if two else 5.72, 0.88 if two else 0.80), (7.68, 1.24 if two else 1.16)]
    f.tub(g, body, SILL, 3.36, 7.66, floor)
    f.dash(g, at, 4.30, 1.02, 0.72, 0.52, 3, 0.50)
    f.seat(g, at, 5.16, 0.46, 0.24)
    if two:
        f.dash(g, at, 5.86, 1.14, 0.66, 0.50, 4, 0.16, False)
        f.seat(g, at, 6.72, 0.56, 0.24)
    else:  # avionics on the empty deck behind the seat
        g.box("Avionics deck", at(6.35, 0, 0.92), (1.05 * at.s, 0.62 * at.s, 0.16 * at.s), "JetTub", 0.01)
        g.box("Deck cover", at(6.40, 0, 1.01), (0.70 * at.s, 0.46 * at.s, 0.04 * at.s), "JetPanel", 0.004)
        g.box("Deck box", at(7.00, 0, 1.03), (0.36 * at.s, 0.38 * at.s, 0.12 * at.s), "JetPanel", 0.006)
    for s in (1, -1):  # side consoles
        g.box("Side console", at(4.95, s * 0.36, 0.60), (1.0 * at.s, 0.16 * at.s, 0.10 * at.s), "JetPanel", 0.004)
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


# Fittings and markings ---------------------------------------------------------------------------------------------------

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
                fasteners(g, foil.on(face), [(front + long * (0.10 + 0.78 * i / 16), 0.32) for i in range(17)], 0.0012, kind.line)
            for q in (1, -1) if y < 4 else (-1,):  # the rails on its flanks
                f.rail(g, at, front - 0.10, front + 2.0, y + q * 0.155, low - 0.20, 0.050, skin, s, 0.25)
                for t in (0.35, 0.65):
                    g.box("Rail foot", at(front + 2.0 * t, s * (y + q * 0.09), low - 0.20), (0.16 * at.s, 0.09 * at.s, 0.05 * at.s), "EagleSill")
        g.ball("Wingtip receiver", at(14.02, s * 6.44, 0.318), (0.017, 0.0080, 0.0080), "EagleFaded" if kind.conformal else "JetHelmet", 16, 10)
        f.lamp(g, wing.at(6.46, 0.30, 1), 0.0060, "JetRed" if s > 0 else "JetGreen")
        for y in (4.5, 4.9, 5.3, 5.65):
            c = Vector(wing.at(y, 0.995))
            g.tube("Static wick", c, c - Vector((0.020, 0, 0)), 0.0009, seam, 0.0005, 5)
        for y in (3.05, 4.90):  # flap and aileron hinges below
            g.ball("Flap hinge", wing.at(y, 0.86, -1), (0.045, 0.0055, 0.0055), skin, 12, 8)
    for plane in planes:
        c = at(17.45, plane.sign * 1.80, 0.20)
        g.tube("Tailplane shaft", c, c + Vector((0, plane.sign * 0.010, 0)), 0.012, "EagleSteel", n=16)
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
    k.blade(g, *whole.top(11.2, 0), 0.016, 0.030, skin, 0.4)
    for d, y, high in ((3.25, 0.13, 0.046), (4.10, -0.13, 0.046), (6.2, 0, 0.036)):
        k.blade(g, *whole.below(d, y), high, 0.024, skin, 0.25, False)
    k.blade(g, *whole.below(10.2, 0), 0.030, 0.040, skin, 0.4, False)
    for s in (1, -1):
        side = whole.side(s)
        f.vane(g, side(3.05, 0.10), (-0.006, s * 0.022, -0.012), 0.034, 0.0032)
        f.vane(g, side(2.95, 0.34), (-0.002, s * 0.014, 0.002), 0.012, 0.0026)
        f.lamp(g, side(6.95, -0.32), 0.0065, "JetRed" if s > 0 else "JetGreen", 1.5)
    f.lamp(g, whole.top(12.62, 0), 0.0070, "JetRed", 1.3)
    f.lamp(g, whole.below(12.0, 0), 0.0070, "JetRed", 1.3)
    if kind.conformal:
        for s in (1, -1):  # stub pylons on the tanks: a long one under each and three on its side
            stubs = [(1.70, -0.66, -pi / 2, 8.95, 6.1, 0.17, (0.12, 0.36, 0.62, 0.86))] + [(2.02, -0.40, -0.98, d, 1.05, 0.20, (0.25, 0.75)) for d in (9.35, 11.35, 13.35)]
            for y, z, lean, front, long, deep, feet in stubs:
                Foil(g, at, "Tank pylon", [(0, front, long, 0, 0.09 / long), (deep * 0.7, front + 0.10, long - 0.16, 0, 0.09 / long), (deep, front + 0.16, long - 0.26, 0, 0.06 / long)], skin, (y, z), lean, s, 0.16, 0.5)
                for t in feet:
                    c, way = at(front + long * t, s * (y + deep * cos(lean)), z + deep * sin(lean)), Vector((0, s * sin(-lean), cos(lean)))
                    for q in (1, -1):
                        g.tube("Sway brace", c, c + way * q * 0.017 + Vector((0, s * cos(lean), sin(lean))) * 0.007, 0.0028, "EagleSteel", 0.0036, 6)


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
    fasteners(g, on, [(2.66, end * i / 36) for i in range(36)], 0.0012, line)
    k.tile(g, "Nose panel", top, [(2.74, -0.15), (3.00, -0.15), (3.00, 0.15), (2.74, 0.15)], "EagleSill", 0.0010, m=3, step=0.02)
    seams(g, top, [[(2.72, -0.17), (3.02, -0.17), (3.02, 0.17), (2.72, 0.17), (2.72, -0.17)]], 0.0018, seam, step=0.01)
    seams(g, on, [[(0.55, t), (2.45, t)] for t in (1.2, 5.4, 8.2, end - 1.2, end - 5.4, end - 8.2)], 0.0014, line)
    # The back: the intake ramps and their hinges, joints across the trunks, and the speed brake.
    for s in (1, -1):
        seams(g, top, [across(5.80, s * 0.77, s * 1.40), across(6.86, s * 0.77, s * 1.43)], 0.0036, "EagleVent")
        seams(g, top, [across(7.585, s * 0.77, s * 1.47)], 0.0040, dark)
        seams(g, top, [across(8.52, s * 0.80, s * 1.50), across(9.60, s * 0.60, s * 1.52), across(10.45, s * 0.52, s * 1.95), across(12.42, s * 0.46, s * 1.95), across(13.90, s * 0.10, s * 1.28), across(15.35, s * 0.12, s * 1.16)], 0.0017, seam)
        seams(g, top, [[(7.60, s * 1.02), (9.60, s * 0.98), (12.42, s * 0.98)], [(9.60, s * 1.36), (15.3, s * 1.33)], [(12.42, s * 1.70), (15.2, s * 1.72)], [(12.42, s * 0.64), (16.2, s * 0.64)]], 0.0016, seam)
        fasteners(g, top, [(lerp(7.7, 12.3, i / 30), s * 1.40) for i in range(31)] + [(lerp(9.5, 12.3, i / 20), s * 1.04) for i in range(21)] + [(lerp(12.5, 16.1, i / 24), s * 0.70) for i in range(25)], 0.0012, line)
        for d in (8.58, 9.67, 10.52, 12.50, 13.97):
            fasteners(g, top, [(d, s * lerp(0.80, 1.36, i / 12)) for i in range(13)], 0.0012, line)
        for d0, d1, y0, y1 in ((9.80, 10.32, 1.08, 1.30), (10.7, 11.5, 1.06, 1.30), (11.6, 12.3, 1.45, 1.78), (12.7, 13.6, 1.42, 1.62), (14.1, 15.0, 0.42, 0.86)):
            hatch(g, top, d0, d1, s * y0, s * y1, seam, line)
        # Louvred vents on the intake, behind it and on the shoulder.
        for d0, d1, y0, y1, n in ((7.02, 7.22, 0.86, 1.04, 6), (8.93, 9.12, 0.92, 1.38, 6)):
            vent(g, top, d0, d1, s * y0, s * y1, n, line)
    brake = [(12.42, 0.42), (9.55, 0.36), (9.10, 0.20), (9.10, -0.20), (9.55, -0.36), (12.42, -0.42), (12.42, 0.42)]
    seams(g, top, [brake], 0.0034, dark)
    fasteners(g, top, [(lerp(9.7, 12.3, i / 26), s * lerp(0.31, 0.37, i / 26)) for i in range(27) for s in (1, -1)] + [(12.34, lerp(-0.36, 0.36, i / 12)) for i in range(13)], 0.0012, line)
    seams(g, top, [across(7.98, -0.62, 0.62), across(8.45, -0.58, 0.58)], 0.0016, seam)
    vent(g, on, 7.78, 7.95, -1.45, 1.45, 6, "EagleFaded")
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
        fasteners(g, side, [(raked(5.65, z) + 0.07, z) for z in (lerp(0.52, foot, i / 14) for i in range(15))], 0.0012, line)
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


def shoulders(g, at, kind, booms, whole):
    """The gun in the starboard shoulder, the refuelling slot in the port one, and the seams of both."""
    seam, line, dark = kind.seam, kind.line, kind.ink
    for s, boom in zip((1, -1), booms):
        on = flipped(boom.point, s)
        seams(g, on, [[(d, lerp(0.15, 7.6, i / 24)) for i in range(25)] for d in (8.30, 9.20)], 0.0018, seam)
        seams(g, on, [[(d, lerp(0.6, 7.6, i / 24)) for i in range(25)] for d in (15.10, 16.55, 17.35)], 0.0024, seam)
        seams(g, on, [[(7.3, 3.4), (9.6, 3.2)], [(15.1, 4.9), (18.4, 4.8)]], 0.0016, seam)
        fasteners(g, on, [(d, lerp(0.8, 7.2, i / 14)) for d in (8.36, 15.18, 16.62, 17.42) for i in range(15)], 0.0012, line)
        top = whole.top
        if s < 0:
            port = lambda q, e: [(8.02 - q * (0.30 * cos(a / 2) ** 2 - 0.03), 2.10 + e * sin(a) * (0.35 + 0.65 * sin(a / 2) ** 2)) for a in (i * tau / 28 for i in range(28))]
            k.tile(g, "Gun port", on, port(1.0, 0.80), "JetBlack", 0.0014, (0.3, -0.5, 1), 4)
            seams(g, on, [[*port(1.05, 0.90), port(1.05, 0.90)[0]]], 0.0040, "EagleSteel", 0.0022)
            g.tube("Gun muzzle", on(8.02, 2.10, 0.000), on(7.90, 2.10, 0.001), 0.0085, "EagleSteel", 0.0085, 14)
            for d0, d1, y0, y1, n in ((8.58, 8.74, 1.60, 1.76, 4), (9.32, 9.68, 1.56, 1.84, 9)):
                vent(g, top, d0, d1, -y0, -y1, n, line)
        else:
            slot = [(8.42, 1.56), (9.02, 1.56), (9.12, 1.62), (9.12, 1.76), (9.02, 1.81), (8.42, 1.775), (8.42, 1.56)]
            seams(g, top, [slot, [(8.05, 1.56), (8.42, 1.56)], [(8.05, 1.56), (8.05, 1.73)], [(8.42, 1.665), (8.30, 1.665)]], 0.0042, dark)
            fasteners(g, top, [(lerp(8.5, 9.0, i / 6), y) for i in range(7) for y in (1.60, 1.75)], 0.0013, line)


def tanks(g, kind, tank):
    """Joints and covers of the conformal tanks."""
    for s in (1, -1):
        on = flipped(tank.point, s)
        seams(g, on, [[(d, lerp(1.2, 7.8, i / 16)) for i in range(17)] for d in (8.30, 10.20, 12.60, 14.70)] + [[(8.30, 3.1), (14.70, 3.1)], [(8.30, 5.6), (14.70, 5.6)]], 0.0017, kind.seam)
        fasteners(g, on, [(d, lerp(2.0, 7.2, i / 12)) for d in (8.38, 10.28, 12.68, 14.62) for i in range(13)], 0.0012, kind.line)
        for d0, d1 in ((8.7, 9.3), (10.7, 11.5), (13.1, 13.9)):
            hatch(g, on, d0, d1, 3.5, 4.4, kind.seam, kind.line)


def belly(g, at, kind, below, seam, line, dark):
    across = lambda d, w, n=20: [(d, lerp(-w, w, i / n)) for i in range(n + 1)]
    doors = [[(5.95, -0.17), (7.75, -0.17), (7.75, 0.17), (5.95, 0.17), (5.95, -0.17)], *both([(10.75, 0.42), (12.75, 0.42), (12.85, 1.02), (12.55, 1.30), (10.95, 1.30), (10.75, 1.05), (10.75, 0.42)])]
    seams(g, below, doors, 0.0034, dark)
    seams(g, below, [[(5.95, 0), (7.75, 0)], *both([(10.80, 0.84), (12.80, 0.84)])], 0.0024, seam)
    for outline in doors:
        cd, cy = (sum(p[i] for p in outline[:-1]) / (len(outline) - 1) for i in (0, 1))
        inset = lambda p: (lerp(p[0], cd, 0.06), lerp(p[1], cy, 0.14))
        fasteners(g, below, [(lerp(inset(a)[0], inset(b)[0], t), lerp(inset(a)[1], inset(b)[1], t)) for a, b in zip(outline, outline[1:]) for t in (0.05, 0.28, 0.5, 0.72, 0.95)], 0.0013, line)
    seams(g, below, [across(d, 1.38) for d in (8.55, 9.60, 10.45, 13.10)] + [across(d, 1.10) for d in (14.60, 15.40)], 0.0018, seam)
    seams(g, below, [p for path in ([(8.55, 0.34), (10.45, 0.34)], [(8.55, 0.95), (10.45, 0.95)], [(13.10, 0.18), (15.9, 0.18)], [(13.10, 0.64), (16.2, 0.64)]) for p in both(path)], 0.0016, seam)
    for s in (1, -1):
        for d0, d1, y0, y1 in ((8.75, 9.45, 0.46, 0.86), (9.75, 10.3, 0.46, 0.86), (13.3, 14.4, 0.26, 0.58), (13.3, 14.4, 0.70, 1.12), (14.75, 15.3, 0.72, 1.02)):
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
            hinge = lambda y: 14.56 if y < 3.98 else lerp(14.56, 15.21, (y - 3.98) / 1.76)
            seams(g, skin, [[(15.16, 2.10), (14.56, 2.10), (14.56, 3.96), (15.18, 3.96)], [(15.18, 4.02), (hinge(4.02), 4.02), (hinge(5.72), 5.72), (15.62, 5.72)]], 0.0042, dark)
            seams(g, skin, [[(lead(2.1) + 0.55, 2.10), (lead(5.74) + 0.22, 5.74)], [(13.55, 2.10), (14.02, 3.98), (14.72, 5.74)], [(11.80, 2.10), (13.05, 3.98), (14.10, 5.74)], [(lead(3.98), 3.98), (14.56, 3.98)], [(lead(5.74), 5.74), (15.22, 5.74)], [(lead(2.95) + 0.5, 2.95), (13.74, 2.95)], [(lead(4.9) + 0.34, 4.90), (14.38, 4.90)]], 0.0016, seam)
            rows = [((lead(2.2) + 0.62, 2.15), (lead(5.7) + 0.28, 5.70), 30), ((13.63, 2.15), (14.10, 3.95), 12), ((14.11, 4.02), (14.78, 5.70), 12), ((11.90, 2.15), (13.12, 3.95), 14), ((14.48, 2.15), (14.48, 3.92), 14), ((14.50, 4.05), (15.12, 5.70), 12)]
            fasteners(g, skin, [(lerp(a[0], b[0], i / n), lerp(a[1], b[1], i / n)) for a, b, n in rows for i in range(n + 1)], 0.0012, line)
            for y in (2.45, 3.35):  # fuel-tank covers
                rim = [(13.0 + 0.26 * cos(a), y + 0.12 * sin(a)) for a in (i * tau / 18 for i in range(19))]
                seams(g, skin, [rim], 0.0016, seam)
        face = 1 if s > 0 else -1
        k.insignia(g, wing.mark(14.12 if s > 0 else 13.9, 5.02, face), 0.30 * at.s, kind.star, kind.skin, gap=0.0012)
        seams(g, wing.on(1), [[(9.95, 2.05), (10.02, 2.30), (9.74, 2.20)]], 0.0035, "EagleVent")
    for plane in planes:
        for face in (1, -1):
            skin = plane.on(face)
            seams(g, skin, [[(16.75, 2.02), (17.85, 2.86), (18.75, 3.86)], [(18.72, 2.02), (19.12, 3.80)], [(16.50, 1.98), (18.95, 1.98)], [(17.25, 2.86), (19.1, 2.86)], [(17.2, 2.0), (18.2, 2.0), (18.2, 2.62), (17.62, 2.62), (17.2, 2.0)]], 0.0017, seam)
            fasteners(g, skin, [(lerp(16.85, 18.78, i / 18), lerp(2.05, 3.82, i / 18)) for i in range(19)] + [(lerp(18.66, 19.05, i / 12), lerp(2.05, 3.80, i / 12)) for i in range(13)], 0.0012, line)
    for fin in fins:
        hinge = lambda z: lerp(17.52, 17.86, (z - 0.95) / 1.30)
        for face in (1, -1):
            skin = fin.on(face)
            seams(g, skin, [[(18.30, 0.95), (hinge(0.95), 0.95), (hinge(2.25), 2.25), (18.38, 2.25)]], 0.0042, dark)
            seams(g, skin, [[(15.85, 0.80), (17.80, 3.30)], [(17.76, 3.12), (18.42, 3.12)], [(hinge(2.25), 2.25), (18.16, 3.30)], [(15.62, 0.95), (17.52, 0.95)], [(16.42, 1.55), (hinge(1.55), 1.55)], [(16.98, 2.25), (hinge(2.25), 2.25)], [(17.42, 2.75), (18.40, 2.75)]], 0.0016, seam)
            fasteners(g, skin, [(hinge(z) - 0.08, z) for z in (lerp(1.0, 2.2, i / 14) for i in range(15))] + [(lerp(15.97, 17.77, i / 22), lerp(0.86, 3.18, i / 22)) for i in range(23)] + [(18.32, lerp(2.32, 3.06, i / 10)) for i in range(11)], 0.0012, line)
            if face < 0:  # the code and serial are read from outside
                write = lambda d, z: fin.write(d, z, face)
                year, number = kind.serial
                f.lettering(g, "SD", write(17.18, 1.98), 0.66 * at.s, dark, 0.0020)
                f.lettering(g, "AF", write(16.36, 1.30), 0.17 * at.s, dark, 0.0020, 1)
                f.lettering(g, year, write(16.36, 1.13), 0.17 * at.s, dark, 0.0020, 1)
                f.lettering(g, number, write(16.86, 1.215), 0.62 * at.s, dark, 0.0020)
            f.strip(g, skin, 17.90, 3.03, 18.24, 3.03, 0.012, "EagleTape")


def f15(g, kind):
    at = Frame(5.4, 10.3, 0.35)
    body, trunk, booms, tank, wings, planes, fins, parts = airframe(g, at, kind)
    cockpit(g, at, body, kind)
    lines(g, at, kind, body, trunk, booms, tank, wings, planes, fins, parts)
    gear(g, at, kind, booms, tank, wings, planes, fins, Cast(at, parts))
    f.paint_over(g, at, PALETTE[kind.skin], kind.tone, {kind.skin}, 0.14)
    f.paint_over(g, at, PALETTE["EagleMetal"], scorched, {"EagleMetal"}, 0.20)
    k.quiet(g, 0.05)


EAGLE = Kind("EagleGrey", "EagleBlue", worn, "EagleSeam", "EagleLine", "EagleInk", "EagleSeam", "EagleFrame", 1, False, False, ("84", "015"))
STRIKE = Kind("EagleGunship", None, plain, "EagleGroove", "EagleBolt", "EagleBlack", "EagleInk", "EagleSill", 2, True, False, ("89", "482"))
EAGLE_II = Kind("EagleSlate", None, plain, "EagleGroove", "EagleBolt", "EagleBlack", "EagleInk", "EagleSill", 2, True, True, ("21", "008"))

EXHIBITS = {"f15c": ("F-15C", lambda g: f15(g, EAGLE)), "f15e": ("F-15E", lambda g: f15(g, STRIKE)), "f15ex": ("F-15EX", lambda g: f15(g, EAGLE_II))}
