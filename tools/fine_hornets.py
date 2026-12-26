"""The detailed F/A-18E Super Hornet and F/A-18C Hornet, wheels up and unarmed, as they fly over KestrelBeam.

Outlines are measured from three-view drawings (NASA Dryden's of the F-18A among them) and checked against U.S. Navy and air show
photographs. The E is 18.31 m long and 13.62 m across its launch rails, the C 17.07 m and 11.43 m. 1 unit is 5.1 m and 4.8 m.
Both have the same nose and cockpit; the leading-edge extensions, intakes, wings and tails are each jet's own.
"""

import itertools
import math
import random
from functools import partial
from math import cos, pi, sin, tau
from types import SimpleNamespace

from mathutils import Matrix, Vector

import fighter_kit as f
import fine_kit as k
from fighter_kit import Cast, Foil, Frame, Skin, both, fasteners, glass, step
from fine_kit import hatch, seams
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    **f.PALETTE,
    "NavyGrey": "b4b9bd", "NavyUpper": "838a90", "NavyLower": "a4a9ad", "NavyRadome": "979ea3", "NavySeam": "596065", "NavyLine": "737a7f", "NavyInk": "3c4247", "NavyPale": "9aa1a6",
    "NavyDark": "4c5257", "NavyWalk": "2c3033", "NavyFresh": "878e93", "NavyStain": "747b80", "NavyBoot": "b5b09e", "NavyBare": "9b9b8f", "NavyPlate": "b9b5a6", "NavyGlass": "7a6434", "NavyFrame": "6f767b", "NavyBand": "4a4642", "NavyPetal": "8b8175", "NavyPatch": "9ba2a7", "NavyWorn": "747b81",
    "NavyInner": "cfd1cc", "NavyRed": "a3343a", "NavyBronze": "6d6152", "NavyOil": "8d8a81",
}
FINISH = {**f.FINISH, **{paint: (0.05, 0.46, 0.25) for paint in ("NavyGrey", "NavyFresh", "NavyStain", "NavyBoot", "NavyBare", "NavyPatch", "NavyWorn", "NavyDark")}, "NavyGlass": (0, 0.04, 1.0), "NavyPlate": (0.8, 0.40, 0), "NavyBand": (0.9, 0.42, 0), "NavyPetal": (1, 0.34, 0)}
CLEAR = {**f.CLEAR, "NavyGlass": 0.24}

# A section of the body has 13 points from the top middle: three on the canopy or the spine, its sill or foot, the shoulder; the root,
# middle, edge and underside of the leading-edge extension; and four round the side to the bottom middle.
SILL, EDGE, UNDER = 3, 7, 8
small = partial(k.tile, m=2, step=0.08)  # a painted spot too small to bend much
ROUND = [90, 88, 86, 84, 57, 34, 27, 20, 12, -10, -38, -65, -90]


def crown(d, top, sill, w, y, z):
    """The canopy's bubble over its sill, and the shoulder (y, z) below."""
    h = top - sill
    return d, [(0, top), (w * 0.60, sill + h * 0.86), (w * 0.98, sill + h * 0.47), (w, sill), (y, z)]


NOSE = [f.oval(*row, ROUND) for row in (
    (0.00, 0.009, 0.009, -0.009), (0.03, 0.040, 0.044, -0.038), (0.09, 0.083, 0.097, -0.072), (0.25, 0.170, 0.195, -0.130), (0.50, 0.272, 0.312, -0.190), (1.00, 0.402, 0.478, -0.243),
    (1.50, 0.472, 0.602, -0.262), (1.80, 0.497, 0.668, -0.266), (2.30, 0.522, 0.782, -0.268), (2.80, 0.540, 0.890, -0.268), (3.24, 0.552, 0.968, -0.268))]
HEAD = [(d, p[:5]) for d, p in NOSE] + [
    (3.30, [(0, 0.982), (0.004, 0.982), (0.008, 0.981), (0.012, 0.980), (0.330, 0.868)]),
    crown(3.36, 1.010, 0.968, 0.130, 0.370, 0.850), crown(3.46, 1.056, 0.958, 0.240, 0.420, 0.836), crown(3.65, 1.146, 0.955, 0.335, 0.490, 0.822), crown(4.00, 1.318, 0.965, 0.415, 0.548, 0.815),
    crown(4.45, 1.540, 0.975, 0.455, 0.568, 0.815), crown(5.00, 1.668, 0.995, 0.468, 0.575, 0.825), crown(5.50, 1.655, 1.040, 0.455, 0.578, 0.860), crown(6.00, 1.572, 1.130, 0.400, 0.576, 0.930),
    crown(6.40, 1.476, 1.225, 0.325, 0.565, 1.000), crown(6.62, 1.424, 1.305, 0.225, 0.555, 1.030),
    (6.72, [(0, 1.402), (0.040, 1.401), (0.085, 1.396), (0.125, 1.385), (0.550, 1.040)]),
]
KEEL = [(d, p[9:]) for d, p in NOSE] + [(4.2, [(0.560, 0.240), (0.480, -0.060), (0.290, -0.235), (0, -0.268)]), (6.5, [(0.560, 0.230), (0.485, -0.070), (0.295, -0.238), (0, -0.268)])]


def woven(*tables):
    """The parts of a body's sections, each measured at stations of its own, brought together at all of them."""
    smooth = [smooth_rows([(d, *itertools.chain(*points)) for d, points in table], 6) for table in tables]
    out = []
    for d in sorted({d for table in tables for d, _ in table}):
        flat = [v for rows in smooth for v in sample(rows, d)]
        out.append((d, list(zip(flat[::2], flat[1::2]))))
    return out


def circle(d, y, z, r, angles=(115, 90, 60, 35, 5, -28, -50, -70, -92, -118, -146, 176, 146)):
    return d, [(y + r * cos(math.radians(a)), z + r * sin(math.radians(a))) for a in angles]


SUPER = SimpleNamespace(
    name="F/A-18E", modex="206", serial="206206", scale=5.1, middle=9.3, worn=0.0, boot=0.0,
    top=HEAD + [
        (7.10, [(0, 1.385), (0.120, 1.378), (0.245, 1.345), (0.350, 1.285), (0.555, 1.030)]),
        (8.00, [(0, 1.390), (0.125, 1.382), (0.255, 1.345), (0.360, 1.275), (0.550, 1.010)]),
        (9.00, [(0, 1.386), (0.120, 1.378), (0.240, 1.340), (0.335, 1.265), (0.505, 1.010)]),
        (10.0, [(0, 1.340), (0.105, 1.332), (0.205, 1.296), (0.285, 1.225), (0.440, 0.995)]),
        (11.0, [(0, 1.262), (0.090, 1.254), (0.170, 1.222), (0.235, 1.160), (0.370, 0.975)]),
        (12.0, [(0, 1.172), (0.075, 1.165), (0.140, 1.136), (0.195, 1.085), (0.310, 0.950)]),
        (13.0, [(0, 1.078), (0.060, 1.072), (0.112, 1.050), (0.160, 1.012), (0.260, 0.925)]),
        (14.0, [(0, 0.985), (0.050, 0.980), (0.095, 0.962), (0.140, 0.934), (0.240, 0.890)]),
        (15.0, [(0, 0.872), (0.050, 0.868), (0.095, 0.856), (0.140, 0.842), (0.240, 0.838)]),
        (15.9, [(0, 0.620), (0.050, 0.630), (0.100, 0.662), (0.150, 0.702), (0.240, 0.766)]),
        (16.42, [(0, 0.560), (0.050, 0.590), (0.100, 0.655), (0.150, 0.710), (0.240, 0.780)]),
        (16.48, [(0, 0.500), (0.030, 0.500), (0.060, 0.497), (0.080, 0.490), (0.095, 0.475)]),
        (17.15, [(0, 0.420), (0.012, 0.420), (0.024, 0.418), (0.032, 0.414), (0.036, 0.405)]),
    ],
    edge=[(d, p[5:9]) for d, p in NOSE] + [
        (4.16, [(0.572, 0.720), (0.580, 0.700), (0.585, 0.675), (0.583, 0.640)]),
        (4.26, [(0.578, 0.735), (0.603, 0.708), (0.632, 0.682), (0.583, 0.630)]),
        (4.50, [(0.584, 0.755), (0.640, 0.714), (0.715, 0.674), (0.582, 0.615)]),
        (5.00, [(0.592, 0.780), (0.735, 0.716), (0.890, 0.652), (0.580, 0.592)]),
        (5.50, [(0.602, 0.800), (0.835, 0.722), (1.080, 0.628), (0.578, 0.570)]),
        (6.00, [(0.615, 0.822), (0.940, 0.730), (1.275, 0.602), (0.576, 0.546)]),
        (6.50, [(0.628, 0.842), (1.030, 0.740), (1.450, 0.576), (0.574, 0.522)]),
        (7.00, [(0.640, 0.860), (1.105, 0.750), (1.598, 0.550), (0.572, 0.498)]),
        (7.50, [(0.650, 0.875), (1.165, 0.758), (1.718, 0.525), (0.570, 0.474)]),
        (8.00, [(0.655, 0.888), (1.205, 0.764), (1.812, 0.500), (0.568, 0.450)]),
        (8.50, [(0.655, 0.898), (1.225, 0.768), (1.885, 0.476), (0.566, 0.428)]),
        (9.10, [(0.650, 0.905), (1.230, 0.768), (1.940, 0.450), (0.564, 0.400)]),
        (9.30, [(0.645, 0.906), (1.215, 0.765), (1.780, 0.462), (0.600, 0.385)]),
        (9.60, [(0.633, 0.906), (1.180, 0.762), (1.640, 0.490), (0.850, 0.320)]),
        (10.2, [(0.610, 0.905), (1.150, 0.760), (1.610, 0.515), (1.000, 0.280)]),
        (11.2, [(0.570, 0.898), (1.120, 0.755), (1.600, 0.518), (1.000, 0.240)]),
        (12.3, [(0.535, 0.890), (1.085, 0.748), (1.570, 0.486), (1.000, 0.200)]),
        (13.2, [(0.510, 0.876), (1.040, 0.738), (1.440, 0.430), (1.000, 0.180)]),
        (13.6, [(0.500, 0.870), (1.010, 0.735), (1.345, 0.395), (1.000, 0.180)]),
        (14.3, [(0.490, 0.856), (0.935, 0.720), (1.270, 0.365), (0.950, 0.160)]),
        (15.2, [(0.480, 0.836), (0.850, 0.700), (1.080, 0.320), (0.860, 0.180)]),
        (15.9, [(0.477, 0.826), (0.823, 0.681), (0.962, 0.267), (0.780, 0.200)]),
        (16.42, [(0.475, 0.842), (0.816, 0.701), (0.952, 0.293), (0.780, 0.230)]),
        (16.48, [(0.105, 0.440), (0.110, 0.400), (0.110, 0.360), (0.105, 0.320)]),
        (17.15, [(0.040, 0.385), (0.041, 0.365), (0.041, 0.345), (0.040, 0.325)]),
    ],
    keel=KEEL + [
        (8.6, [(0.560, 0.230), (0.480, -0.090), (0.290, -0.268), (0, -0.300)]),
        (10.2, [(0.620, 0.150), (0.480, -0.240), (0.280, -0.430), (0, -0.460)]),
        (11.6, [(0.640, 0.050), (0.460, -0.430), (0.260, -0.620), (0, -0.645)]),
        (12.8, [(0.640, 0.000), (0.420, -0.400), (0.220, -0.560), (0, -0.580)]),
        (14.0, [(0.600, 0.000), (0.360, -0.200), (0.180, -0.290), (0, -0.300)]),
        (15.2, [(0.520, 0.100), (0.300, 0.000), (0.150, -0.060), (0, -0.070)]),
        (16.42, [(0.450, 0.250), (0.200, 0.220), (0.100, 0.190), (0, 0.180)]),
        (16.48, [(0.090, 0.290), (0.070, 0.265), (0.040, 0.250), (0, 0.245)]),
        (17.15, [(0.036, 0.310), (0.030, 0.300), (0.016, 0.294), (0, 0.292)]),
    ],
    # The engine trunk on the port side, from its lip to the nozzle: along the top outwards, down and back up the inner wall.
    trunk=[
        (8.60, [(0.800, 0.150), (1.100, 0.146), (1.395, 0.142), (1.430, 0.105), (1.305, -0.300), (1.170, -0.705), (1.135, -0.762), (1.070, -0.785), (0.780, -0.785), (0.495, -0.785), (0.462, -0.745), (0.600, -0.300), (0.765, 0.112)]),
        (9.10, [(0.780, 0.160), (1.100, 0.160), (1.420, 0.158), (1.462, 0.110), (1.385, -0.270), (1.235, -0.645), (1.180, -0.745), (1.075, -0.795), (0.780, -0.798), (0.488, -0.796), (0.452, -0.752), (0.570, -0.300), (0.745, 0.118)]),
        (10.3, [(0.700, 0.250), (1.060, 0.262), (1.420, 0.255), (1.475, 0.180), (1.460, -0.150), (1.325, -0.540), (1.225, -0.685), (1.075, -0.765), (0.750, -0.785), (0.430, -0.778), (0.370, -0.730), (0.420, -0.300), (0.620, 0.180)]),
        (12.0, [(0.550, 0.300), (0.980, 0.320), (1.370, 0.290), (1.420, 0.210), (1.410, -0.090), (1.285, -0.455), (1.175, -0.605), (1.010, -0.700), (0.690, -0.730), (0.360, -0.720), (0.260, -0.665), (0.250, -0.250), (0.420, 0.210)]),
        (13.5, [(0.400, 0.520), (0.750, 0.560), (1.130, 0.420), (1.310, 0.260), (1.310, -0.050), (1.180, -0.350), (1.055, -0.490), (0.870, -0.582), (0.600, -0.610), (0.300, -0.575), (0.130, -0.490), (0.080, -0.130), (0.200, 0.290)]),
        (14.8, [(0.330, 0.760), (0.500, 0.795), (0.800, 0.640), (1.050, 0.400), (1.130, 0.120), (1.030, -0.140), (0.900, -0.270), (0.720, -0.352), (0.500, -0.378), (0.265, -0.325), (0.095, -0.190), (0.018, 0.150), (0.100, 0.560)]),
        circle(15.8, 0.477, 0.333, 0.470), circle(16.25, 0.475, 0.360, 0.462), circle(16.70, 0.475, 0.360, 0.450),
    ],
    lip=(8.60, 0.142, -0.785, 1.22, 11.8), square=(9.6, 13.2), duct=(1.02, -0.26), throat=0.62,
    wing=[(1.20, 9.62, 3.92, 0.462, 0.040), (1.80, 9.10, 4.43, 0.428, 0.046), (1.94, 9.09, 4.44, 0.420, 0.046), (4.508, 10.594, 2.826, 0.262, 0.042), (4.512, 10.376, 3.044, 0.260, 0.040), (6.62, 11.65, 1.65, 0.130, 0.040), (6.67, 11.72, 1.56, 0.127, 0.020)],
    slat=[(9.93, 1.73), (11.78, 6.50)], hinge=[(12.30, 1.42), (12.86, 6.62)], fold=4.52, moves=((1.98, 4.504), (4.516, 6.50), (1.60, 4.174), (4.186, 6.57)), tail_side=((13.9, 1.34), (14.35, 1.285), (15.9, 0.985), (17.6, 0.985)), shaft=15.75, rail=(10.75, 13.62, 6.742, 0.127, 0.110), pylons=(2.32, 3.42, 4.32), toe=4.0,
    fin=[(-0.12, 12.60, 2.97, 0, 0.044), (2.40, 14.78, 1.25, 0, 0.036), (2.455, 14.84, 1.17, 0, 0.018)], fin_root=(1.000, 0.800), rudder=[(14.72, 0.12), (15.42, 1.98)], fin_word=(14.48, 1.30), fin_number=(15.18, 2.17),
    tail=[(0.0, 14.10, 3.08, 0, 0.044), (1.94, 16.28, 2.03, 0, 0.034), (2.40, 16.81, 1.21, 0, 0.026), (2.44, 16.88, 1.10, 0, 0.014)], tail_root=(1.000, 0.300), tail_lean=-2.5,
    nozzle=(0.475, 0.360, [(16.69, 0.440), (16.80, 0.437), (16.95, 0.424), (17.15, 0.390), (17.34, 0.342)], [(17.325, 0.328), (17.12, 0.312), (16.90, 0.290), (16.60, 0.325), (16.10, 0.380)]), bare=0, band=[(16.395, 0.478), (16.405, 0.488), (16.655, 0.468), (16.70, 0.430)],
    star=(4.95, 0.235), navy=(14.15, 0.02), wing_star=(12.20, 5.62), aft_light=(14.9, 0.60, 15.5, 0.58),
    frames=(10.9, 11.9, 12.9, 13.4), deck=((7.10, 0.60), (8.05, 1.10), (9.30, 1.45), (10.2, 1.30), (11.1, 1.25), (12.0, 1.22), (12.95, 1.15), (14.05, 1.05), (15.0, 0.90)),
    blades=((8.65, 0.022, 0.034), (9.75, 0.050, 0.040)), louvres=(13.52, 0.52), lamp=(7.75, 1.50), brake=None,
    doors=(4.30, 6.70, 10.55, 13.00, 0.42, 1.06), belly=((7.2, 0.45), (8.3, 0.45), (13.30, 0.95), (14.20, 0.85), (15.10, 0.80), (15.95, 0.80)), chin=(2.73, 6.95), hook=((13.55, -0.60), (14.4, -0.44), (15.6, -0.22), (16.7, -0.08), (17.0, -0.07)),
    edge_from=5.0, gussets=(6.45, 7.30, 8.30), fin_tips=4, ribs=(2.55, 3.30, 5.35), hinges=((2.87, 0.60, 0.28, 0.026, 0.075), (4.80, 1.20, 0.40, 0.085, 0.13), (6.28, 0.36, 0.17, 0.026, 0.06)), cheek=(10.75, 13.05, 1.235, -0.560),
)


LEGACY = SimpleNamespace(
    name="F/A-18C", modex="302", serial="302302", scale=4.8, middle=8.7, worn=0.22, boot=0.36,
    top=HEAD + [
        (7.10, [(0, 1.380), (0.120, 1.373), (0.245, 1.340), (0.350, 1.280), (0.550, 1.025)]),
        (8.00, [(0, 1.375), (0.125, 1.366), (0.255, 1.328), (0.360, 1.255), (0.545, 1.000)]),
        (9.00, [(0, 1.360), (0.120, 1.350), (0.240, 1.310), (0.335, 1.235), (0.490, 0.995)]),
        (10.0, [(0, 1.315), (0.105, 1.306), (0.210, 1.268), (0.295, 1.200), (0.420, 0.985)]),
        (11.0, [(0, 1.235), (0.090, 1.227), (0.175, 1.194), (0.245, 1.132), (0.360, 0.955)]),
        (12.0, [(0, 1.125), (0.075, 1.118), (0.145, 1.090), (0.205, 1.040), (0.305, 0.910)]),
        (13.0, [(0, 1.000), (0.060, 0.995), (0.115, 0.973), (0.165, 0.937), (0.250, 0.860)]),
        (14.0, [(0, 0.845), (0.050, 0.842), (0.100, 0.832), (0.145, 0.815), (0.235, 0.790)]),
        (14.7, [(0, 0.660), (0.050, 0.665), (0.100, 0.682), (0.150, 0.700), (0.240, 0.720)]),
        (15.08, [(0, 0.500), (0.050, 0.520), (0.100, 0.572), (0.150, 0.612), (0.235, 0.667)]),
        (15.14, [(0, 0.440), (0.030, 0.440), (0.060, 0.437), (0.080, 0.430), (0.095, 0.415)]),
        (16.30, [(0, 0.310), (0.012, 0.310), (0.024, 0.308), (0.032, 0.304), (0.036, 0.295)]),
    ],
    edge=[(d, p[5:9]) for d, p in NOSE] + [
        (3.42, [(0.500, 0.765), (0.525, 0.735), (0.542, 0.700), (0.550, 0.655)]),
        (3.50, [(0.525, 0.775), (0.575, 0.742), (0.632, 0.702), (0.553, 0.642)]),
        (3.62, [(0.545, 0.785), (0.625, 0.746), (0.725, 0.697), (0.556, 0.630)]),
        (3.85, [(0.565, 0.795), (0.670, 0.748), (0.815, 0.686), (0.560, 0.615)]),
        (4.20, [(0.575, 0.805), (0.705, 0.748), (0.875, 0.672), (0.560, 0.600)]),
        (4.60, [(0.585, 0.815), (0.730, 0.750), (0.918, 0.657), (0.558, 0.585)]),
        (5.00, [(0.590, 0.822), (0.745, 0.752), (0.937, 0.645), (0.556, 0.570)]),
        (5.50, [(0.597, 0.830), (0.765, 0.756), (0.958, 0.628), (0.554, 0.555)]),
        (6.00, [(0.605, 0.838), (0.790, 0.760), (1.000, 0.610), (0.552, 0.540)]),
        (6.50, [(0.613, 0.846), (0.820, 0.765), (1.075, 0.588), (0.550, 0.520)]),
        (7.00, [(0.620, 0.855), (0.860, 0.770), (1.170, 0.562), (0.548, 0.500)]),
        (7.50, [(0.625, 0.863), (0.900, 0.772), (1.275, 0.535), (0.546, 0.480)]),
        (8.00, [(0.625, 0.870), (0.935, 0.772), (1.370, 0.508), (0.544, 0.460)]),
        (8.50, [(0.622, 0.875), (0.960, 0.770), (1.420, 0.485), (0.542, 0.440)]),
        (8.84, [(0.615, 0.877), (0.965, 0.768), (1.425, 0.470), (0.540, 0.420)]),
        (9.00, [(0.610, 0.878), (0.960, 0.766), (1.340, 0.482), (0.580, 0.400)]),
        (9.30, [(0.600, 0.878), (0.950, 0.765), (1.270, 0.508), (0.800, 0.330)]),
        (10.0, [(0.575, 0.875), (0.930, 0.760), (1.255, 0.530), (0.900, 0.300)]),
        (11.0, [(0.540, 0.862), (0.910, 0.750), (1.250, 0.530), (0.900, 0.260)]),
        (11.8, [(0.515, 0.848), (0.900, 0.738), (1.220, 0.490), (0.900, 0.230)]),
        (12.5, [(0.495, 0.830), (0.880, 0.720), (1.165, 0.430), (0.900, 0.180)]),
        (12.9, [(0.485, 0.818), (0.860, 0.708), (1.120, 0.390), (0.880, 0.160)]),
        (13.6, [(0.470, 0.790), (0.830, 0.675), (1.060, 0.340), (0.850, 0.140)]),
        (14.2, [(0.460, 0.762), (0.810, 0.630), (1.005, 0.280), (0.800, 0.120)]),
        (14.7, [(0.450, 0.730), (0.808, 0.580), (0.957, 0.150), (0.770, 0.100)]),
        (15.08, [(0.450, 0.716), (0.804, 0.569), (0.945, 0.145), (0.760, 0.100)]),
        (15.14, [(0.105, 0.370), (0.110, 0.320), (0.110, 0.270), (0.105, 0.210)]),
        (16.30, [(0.040, 0.275), (0.041, 0.255), (0.041, 0.230), (0.040, 0.210)]),
    ],
    keel=KEEL + [
        (8.2, [(0.540, 0.220), (0.475, -0.090), (0.290, -0.265), (0, -0.290)]),
        (9.5, [(0.560, 0.100), (0.460, -0.280), (0.270, -0.420), (0, -0.445)]),
        (11.0, [(0.560, 0.000), (0.420, -0.400), (0.220, -0.500), (0, -0.520)]),
        (12.2, [(0.550, -0.020), (0.360, -0.320), (0.180, -0.420), (0, -0.430)]),
        (13.4, [(0.500, 0.000), (0.300, -0.160), (0.150, -0.220), (0, -0.230)]),
        (14.5, [(0.440, 0.040), (0.260, 0.000), (0.130, -0.040), (0, -0.045)]),
        (15.08, [(0.420, 0.080), (0.200, 0.100), (0.100, 0.080), (0, 0.070)]),
        (15.14, [(0.090, 0.180), (0.070, 0.155), (0.040, 0.140), (0, 0.135)]),
        (16.30, [(0.036, 0.195), (0.030, 0.185), (0.016, 0.180), (0, 0.178)]),
    ],
    trunk=[
        (8.72, [(0.700, 0.300), (0.860, 0.315), (1.030, 0.290), (1.160, 0.190), (1.225, -0.020), (1.200, -0.250), (1.100, -0.440), (0.950, -0.565), (0.800, -0.600), (0.690, -0.575), (0.635, -0.480), (0.632, -0.100), (0.645, 0.210)]),
        (9.10, [(0.680, 0.310), (0.860, 0.330), (1.045, 0.305), (1.180, 0.200), (1.240, -0.010), (1.218, -0.250), (1.115, -0.445), (0.950, -0.572), (0.780, -0.606), (0.640, -0.585), (0.560, -0.500), (0.560, -0.100), (0.600, 0.210)]),
        (10.2, [(0.620, 0.320), (0.850, 0.345), (1.055, 0.320), (1.190, 0.210), (1.245, 0.000), (1.222, -0.245), (1.115, -0.435), (0.930, -0.562), (0.710, -0.600), (0.510, -0.578), (0.390, -0.500), (0.400, -0.100), (0.490, 0.200)]),
        (11.5, [(0.520, 0.340), (0.800, 0.370), (1.040, 0.330), (1.170, 0.220), (1.215, 0.000), (1.180, -0.235), (1.070, -0.410), (0.880, -0.530), (0.640, -0.562), (0.400, -0.535), (0.240, -0.455), (0.220, -0.100), (0.350, 0.200)]),
        (12.8, [(0.430, 0.500), (0.680, 0.540), (0.980, 0.410), (1.085, 0.240), (1.110, 0.000), (1.060, -0.200), (0.950, -0.340), (0.780, -0.440), (0.560, -0.468), (0.320, -0.430), (0.140, -0.340), (0.080, 0.000), (0.200, 0.300)]),
        (14.0, [(0.300, 0.660), (0.470, 0.700), (0.760, 0.580), (0.950, 0.360), (1.000, 0.090), (0.935, -0.080), (0.820, -0.215), (0.660, -0.305), (0.460, -0.330), (0.250, -0.285), (0.090, -0.160), (0.015, 0.120), (0.090, 0.460)]),
        circle(14.75, 0.45, 0.205, 0.482), circle(15.04, 0.45, 0.215, 0.480), circle(15.60, 0.45, 0.215, 0.440),
    ],
    lip=(8.72, 0.31, -0.60, 0.30, 10.4), square=None, duct=(0.93, -0.13), throat=0.66,
    wing=[(1.02, 9.20, 3.53, 0.490, 0.044), (1.34, 8.86, 3.86, 0.474, 0.050), (1.42, 8.835, 3.885, 0.469, 0.050), (4.04, 10.14, 2.555, 0.317, 0.042), (5.55, 10.89, 1.785, 0.230, 0.036), (5.59, 10.95, 1.690, 0.228, 0.018)],
    slat=[(9.66, 1.42), (11.32, 5.54)], hinge=[(11.76, 1.10), (12.13, 5.54)], fold=4.04, moves=((1.46, 4.034), (4.046, 5.49), (1.26, 3.794), (3.806, 5.49)), tail_side=((13.2, 1.12), (14.2, 1.035), (14.75, 0.985), (16.5, 0.985)), shaft=14.72, rail=(9.89, 12.80, 5.659, 0.230, 0.090), pylons=(2.23, 3.39), toe=0.0,
    fin=[(-0.12, 11.52, 2.94, 0, 0.046), (2.26, 13.75, 1.21, 0, 0.036), (2.32, 13.81, 1.13, 0, 0.018)], fin_root=(0.985, 0.790), rudder=[(13.82, 0.06), (14.42, 1.62)], fin_word=(13.52, 1.20), fin_number=(14.12, 2.04),
    tail=[(0.0, 13.40, 2.64, 0, 0.044), (1.85, 15.68, 1.385, 0, 0.034), (2.06, 15.94, 1.06, 0, 0.028), (2.15, 16.07, 0.80, 0, 0.022), (2.185, 16.16, 0.55, 0, 0.012)], tail_root=(1.000, 0.205), tail_lean=-2.0,
    nozzle=(0.45, 0.215, [(15.80, 0.422), (15.92, 0.418), (16.10, 0.400), (16.32, 0.356), (16.53, 0.305)], [(16.515, 0.291), (16.30, 0.280), (16.10, 0.262), (15.80, 0.300), (15.30, 0.350)]), bare=3, band=[(15.045, 0.490), (15.055, 0.500), (15.46, 0.482), (15.78, 0.444), (15.82, 0.410)],
    star=(5.15, 0.225), navy=(13.35, -0.02), wing_star=(11.50, 4.92), aft_light=(13.75, 0.54, 14.35, 0.52),
    frames=(10.1, 11.0, 11.9, 12.6), deck=((7.10, 0.60), (8.00, 0.94), (9.10, 1.16), (10.0, 1.14), (10.9, 1.12), (11.8, 1.08), (12.6, 1.00), (13.3, 0.94), (14.0, 0.87), (14.6, 0.80)),
    blades=((8.35, 0.026, 0.036), (9.70, 0.060, 0.042)), louvres=(12.32, 0.50), lamp=(8.10, 1.18), brake=(12.62, 13.98, 0.42),
    doors=(4.34, 6.85, 9.98, 12.45, 0.38, 0.98), belly=((7.0, 0.45), (8.0, 0.45), (12.70, 0.90), (13.55, 0.80), (14.35, 0.75), (14.95, 0.72)), chin=(2.73, 5.85, 7.15), hook=((12.7, -0.50), (13.5, -0.36), (14.7, -0.24), (15.7, -0.14), (16.35, -0.13)),
    edge_from=4.4, gussets=(5.45, 7.10, 8.55), fin_tips=3, ribs=(2.05, 2.75, 3.35, 4.75), hinges=((2.70, 0.60, 0.28, 0.026, 0.075), (4.22, 1.15, 0.38, 0.080, 0.13), (5.24, 0.34, 0.16, 0.024, 0.06)), cheek=(9.80, 12.30, 1.130, -0.460),
)


class Trunk(Skin):
    """An engine trunk whose sides are flat at the lip and round off between the two stations of `square`."""

    def __init__(self, at, sections, square):
        super().__init__(at, sections, closed=True)
        self.square = square

    def flat(self, d, t):
        curved = super().flat(d, t)
        if not self.square:
            return curved
        i, points = int(t % self.n), self.section(round(d, 5))
        return points[i][0].lerp(points[(i + 1) % self.n][0], t % 1).lerp(curved, step(*self.square, d))


def raked(jet, d, z):
    """The intake's lip leans back from its top edge, and the trunk behind it takes up the slant."""
    front, high, low, back, end = jet.lip
    return d + back * min(1, max(0, (high - z) / (high - low))) * (1 - step(front, end, d))


def tone(jet):
    light, dark, radome = (f.linear(PALETTE[c]) / f.linear(PALETTE["NavyGrey"]) for c in ("NavyLower", "NavyUpper", "NavyRadome"))

    def at(d, y, z, n):
        """Darker grey above, lighter below, with a wavy soft edge along the sides, and on the C years of touching up."""
        wave = f.patchy((d, y, z), 0.9, 4.2) * 0.45
        up = step(-0.22, 0.24, n.z + wave + 0.75 * (z - 0.33))
        grey = radome if d < 1.76 else lerp(light, dark, up)
        rough = 0.5 * f.patchy((d, y * 1.6, z), 0.8, 9.1) + 1.5 * f.patchy((d * 0.35, y * 1.9, z * 1.9), 2.4, 2.7) + 0.7 * f.patchy((d, y, z), 3.1, 5.3)
        return min(1.0, grey * (1 + jet.worn * rough))
    return at


def straight(line):
    """A line through two points (d, span) of a wing or fin, as d at any span."""
    (a, y0), (b, y1) = line
    return lambda y: lerp(a, b, (y - y0) / (y1 - y0))


def all_moving(g, at, jet, tail):
    """Trim the root of a tailplane along the engine trunk, so that it turns clear of it, and hang it on its shaft."""
    s, side = tail.sign, jet.tail_side
    n = len(side) + 2
    outline = [(side[-1][0], 0.3), (side[0][0], 0.3), *side]
    verts = [at(d, s * y, tail.root[1] + z) for z in (-0.5, 0.5) for d, y in outline]
    k.carve(g, tail.obj, "Root", verts, [tuple(range(n)), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], "NavyWorn")
    tail.turning(g, "tail", jet.shaft)
    key = tail.obj["part"]
    pivot, axis, close, reach = g.hinges[key]

    def inside(p):  # not what is drawn on the trunk beside it
        d, y, _ = at.back(p)
        return close(p) and s * y > sample(side, d)[0] - 0.004
    g.hinges[key] = (pivot, axis, inside, reach)
    y, z = sample(side, jet.shaft)[0], tail.root[1]
    g.tube("Tailplane shaft", at(jet.shaft, s * (y - 0.12), z), at(jet.shaft, s * (y + 0.05), z), 0.062 * at.s, "NavyBand", n=20)
    g.tube("Tailplane bearing", at(jet.shaft, s * (y - 0.12), z), at(jet.shaft, s * (y - 0.022), z), 0.115 * at.s, "NavyDark", 0.095 * at.s, n=24)


def speed_brake(g, at, jet, aft):
    """The C's speed brake: a lid cut from the skin of its back, ribbed below, over a shallow well, and the strut that lifts it.
    It hangs on its front edge, and the strut meets the well's floor when it stands open at 60 degrees."""
    d0, d1, w = jet.brake
    top = Cast(at, [aft]).top
    high = lambda d, y: at.back(top(d, y))[2]
    m, n = 12, 14
    across = lambda w: [lerp(-w, w, i / n) for i in range(n + 1)]

    def slab(a, b, w, up, down, trim=0.0):
        """A closed sheet that follows the skin, from `up` above to `down` below it."""
        rings = []
        for i in range(m + 1):
            d = lerp(a, b, i / m)
            zs = [(y, high(d, y)) for y in across(w)]
            rings.append([at(d, y, z + up) for y, z in zs] + [at(d, y * (1 - trim), z + down) for y, z in zs[::-1]])
        return rings
    first = len(g.parts)
    lid = k.crisp(k.recalc(g.loft("Speed brake", slab(d0 + 0.012, d1, w, 0, -0.022), "NavyGrey")), 40)
    lining = k.recalc(g.loft("Speed brake lining", slab(d0 + 0.03, d1 - 0.018, w - 0.018, -0.021, -0.034, 0.02), "NavyInner"))
    edge = slab(d0 + 0.02, d1 - 0.004, w - 0.004, -0.020, -0.027)
    edge = k.recalc(g.loft("Speed brake edge", edge, "NavyRed"))
    hinge = at(d0, 0, high(d0, 0) - 0.02)
    key = f.hinged(g, "brake_C", hinge, (0, 1, 0), lambda p: (lambda d, y, z: d0 - 0.002 < d < d1 + 0.008 and abs(y) < w + 0.008 and z > high(d, y) - 0.06)(*at.back(p)))
    for obj in (lid, lining, edge):
        obj["part"] = key
    with f.moving(g, key):
        for t in (0.10, 0.30, 0.50, 0.70, 0.90):
            d = lerp(d0, d1, t)
            g.line("Brake rib", [at(d, y, high(d, y) - 0.036) for y in across(w - 0.05)], 0.012 * at.s, "NavyInner", 6)
        for y in (-0.28, -0.10, 0.10, 0.28):
            g.line("Brake rib", [at(d, y, high(d, y) - 0.036) for d in (lerp(d0 + 0.08, d1 - 0.05, i / 8) for i in range(9))], 0.012 * at.s, "NavyInner", 6)
        # The strut as it stands when the lid is open, turned back to where that puts it when the lid is shut.
        shut = Matrix.Translation(hinge) @ Matrix.Rotation(math.radians(-60), 4, "Y") @ Matrix.Translation(-hinge)
        foot = at(d0 + 0.80, 0, high(d0 + 0.80, 0) - 0.06)
        head = shut.inverted() @ at(d0 + 0.72, 0, high(d0 + 0.72, 0) - 0.045)
        with k.placed(g, shut):
            g.tube("Brake actuator", foot, foot.lerp(head, 0.55), 0.040 * at.s, "NavyInner", n=16)
            g.tube("Brake rod", foot.lerp(head, 0.55), head, 0.024 * at.s, "JetPetal", n=14)
        g.box("Brake lug", at(d0 + 0.72, 0, high(d0 + 0.72, 0) - 0.045), (0.16 * at.s, 0.10 * at.s, 0.05 * at.s), "JetPetal", 0.002)
    for obj in g.parts[first:]:
        obj["flat"] = obj["lit"] = True  # or the well would be shaded as if the lid were always shut
    # The well, a little larger than the lid, with its own ribs and the slot that the strut comes through.
    rings = []
    for i in range(m + 1):
        d = lerp(d0 - 0.004, d1 + 0.010, i / m)
        zs = [(y, high(d, y)) for y in across(w + 0.010)]
        rings.append([at(d, y, z + 0.12) for y, z in zs] + [at(d, y, z - 0.060) for y, z in zs[::-1]])
    tool = [p for ring in rings for p in ring]
    q = 2 * (n + 1)
    heights = {(i, j): high(lerp(d0, d1, i / 8), y) for i in range(9) for j, y in enumerate(across(w - 0.03))}
    k.carve(g, aft, "Brake well", tool, [tuple(range(q)), tuple(range(m * q, (m + 1) * q))] + [(i * q + j, i * q + (j + 1) % q, (i + 1) * q + (j + 1) % q, (i + 1) * q + j) for i in range(m) for j in range(q)], "NavyInner")
    f.part_edges(aft)
    for i in (1, 3, 5, 7):
        g.line("Well rib", [at(lerp(d0, d1, i / 8), y, heights[i, j] - 0.056) for j, y in enumerate(across(w - 0.03))], 0.010 * at.s, "NavyInner", 6)
    return lid


def airframe(g, at, jet):
    skin = "NavyGrey"
    body = Skin(at, woven(jet.top, jet.edge, jet.keel), corners=(SILL, EDGE, UNDER))
    end, last = body.period, body.ds[-1]
    front, rear = 3.30, 6.72
    nose = body.shell(g, "Forward fuselage", skin, jet.boot, front, every=0.095, ends=() if jet.boot else ("front",))
    if jet.boot:
        body.shell(g, "Radome boot", "NavyBoot", 0.0, jet.boot, every=0.07, ends=("front",))
    middle = body.shell(g, "Cockpit fuselage", skin, front, rear, SILL, end / 2, 0.11, True)
    aft = body.shell(g, "Aft fuselage", skin, rear, last, every=0.16, ends=("front", "back"))
    glass(body.shell(g, "Canopy", "NavyGlass", front, rear, -SILL, SILL, 0.080, crisp=0, extra=(3.33, 3.41, 3.55)))
    parts = [nose, middle, aft]
    lid = [speed_brake(g, at, jet, aft)] if jet.brake else []
    trunk = Trunk(lambda d, y, z: at(raked(jet, d, z), y, z), jet.trunk, jet.square)
    first = jet.trunk[0][0]
    ring = [trunk.flat(first, t / 6) for t in range(6 * trunk.n)]
    c = Vector(jet.duct)
    for s in (1, -1):
        with k.placed(g, Matrix.Diagonal((1, s, 1, 1))):
            side = trunk.shell(g, "Engine trunk", skin, every=0.17)
            parts.append(side)
            rings = []
            for back, q, y, z in ((0, 1.0, 0, 0), (-0.012, 0.985, 0, 0), (0.010, 0.955, 0, 0), (0.12, 0.930, 0, 0), (0.7, 0.87, 0, 0), (1.6, 0.80, -0.04, 0.05), (2.6, 0.74, -0.12, 0.12), (3.6, jet.throat, -0.25, 0.20)):
                rings.append([at(raked(jet, first + back, p.y), *(c + (p - c) * q + Vector((y, z)))) for p in ring])
            f.duct(g, "Intake duct", rings, fan=0.30 * at.s)
    wings, tails, fins = [], [], []
    for s in (1, -1):
        wing = Foil(g, at, "Wing", jet.wing, skin, sign=s, every=0.14 if jet.worn else 0.17)
        tail = Foil(g, at, "Tailplane", jet.tail, skin, jet.tail_root, math.radians(jet.tail_lean), s, 0.17)
        fin = Foil(g, at, "Fin", jet.fin, skin, jet.fin_root, math.radians(70), s, 0.16)
        wings.append(wing)
        tails.append(tail)
        fins.append(fin)
        slat, hinge = straight(jet.slat), straight(jet.hinge)
        # The gaps between neighbours in jet.moves are so narrow that the two cuts meet and leave no sliver of wing between them.
        for kind, line, (y0, y1) in zip(("slat", "slatout", "flap", "aileron"), (slat, slat, hinge, hinge), jet.moves):
            parts.append(wing.flap(g, kind, y0, y1, line(y0), line(y1), lead=kind.startswith("slat")))
        (a, y0), (b, y1) = jet.rudder
        fin.flap(g, "rudder", y0, y1, a, b)
        all_moving(g, at, jet, tail)
        parts += [wing.obj, tail.obj]
        d0, d1, y, z, r = jet.rail
        f.rail(g, at, d0, d1, y, z, r, skin, s)
        y, z, outer, inner = jet.nozzle
        f.nozzle(g, at, s * y, z, outer, inner, 12, "NavyPetal")
        # The bare metal ring between the trunk and the nozzle.
        first = jet.band[0][0]
        for rows, paint in ((jet.band[:jet.bare], skin), (jet.band[jet.bare - 1:] if jet.bare else jet.band, "NavyBand")):
            if rows:
                k.turned(g, "Engine band", [((first - d) * at.s, r * at.s) for d, r in rows], paint, 60, at(first, s * y, z), caps=False)
    return SimpleNamespace(body=body, trunk=trunk, wings=wings, tails=tails, fins=fins, parts=parts + lid, hull=parts[:5] + lid)


def cockpit(g, at, body):
    f.tub(g, body, SILL, 3.31, 6.72, [(3.31, 0.95), (3.75, 0.86), (3.95, 0.25), (5.30, 0.25), (5.50, 0.93), (6.72, 1.33)])
    f.dash(g, at, 4.10, 1.07, 0.66, 0.46, 3, 0.36)
    f.consoles(g, at, 4.30, 5.42, 0.72, 0.245, 0.385)
    f.seat(g, at, 5.02, 0.44, 0.34)
    g.box("Avionics deck", at(5.80, 0, 1.13), (0.55 * at.s, 0.40 * at.s, 0.12 * at.s), "JetTub", 0.008)
    on, frame = body.point, "NavyFrame"
    k.outward(g.mesh("Canopy bulkhead", [on(6.715, lerp(-SILL, SILL, i / 16)) for i in range(17)], [tuple(range(17))], frame), Vector((1, 0, 0)))
    for s in (1, -1):
        seams(g, on, [[(d, s * (SILL + 0.06)) for d in [3.302, 3.315, 3.33, 3.36, 3.40, 3.46, 3.55, *(3.65 + 0.08 * i for i in range(38)), 6.70]]], 0.0125, frame, 0.0016, 0.03, "Canopy frame")
        seams(g, on, [[(d, s * (SILL + 0.30)) for d in [3.60 + 0.08 * i for i in range(38)]]], 0.0018, "NavySeam", 0.0012)
    # The bow between windscreen and canopy leans forward at its foot; the second arch closes the canopy's glass.
    for foot, high, wide in ((4.62, 4.46, 0.0150), (4.70, 4.545, 0.0100)):
        seams(g, on, [[(lerp(high, foot, (abs(t) / SILL) ** 1.6), t) for t in [lerp(-SILL, SILL, i / 44) for i in range(45)]]], wide, frame, 0.0016, 0.03, "Canopy bow")
    bow = lambda t: lerp(4.46, 4.62, (abs(t) / SILL) ** 1.6)
    fasteners(g, on, [(bow(t), t) for t in (lerp(-SILL + 0.2, SILL - 0.2, i / 24) for i in range(25))], 0.0010, "NavySeam", 0.0024)
    f.mirrors(g, on, [(bow(t) + 0.03, t) for t in (-1.55, 0, 1.55)], 0.14, 0.055)
    for s in (1, -1):  # screws and catches along the sill
        fasteners(g, on, [(3.5 + 0.09 * i, s * (SILL + 0.06)) for i in range(36)], 0.0009, "NavySeam", 0.0022)


def parted(jet, path):
    """A line across the back, cut where it runs over the edge of the speed brake."""
    if not jet.brake or not jet.brake[0] < path[0][0] < jet.brake[1]:
        return [path]
    w = jet.brake[2]
    side = [p for p in path if p[1] > w + 0.02]
    return [side, [(d, -y) for d, y in side], [p for p in path if abs(p[1]) < w - 0.02]]


def lines(g, at, jet, made):
    seam, line, dark = "NavySeam", "NavyLine", "NavyInk"
    body, on, end = made.body, made.body.point, made.body.period
    whole, hull = Cast(at, made.parts), Cast(at, made.hull)
    top, below = hull.top, hull.below
    across = lambda d, w, n=26: [(d, lerp(-w, w, i / n)) for i in range(n + 1)]
    oval = lambda d, v, a, b, n=20: [(d + a * cos(i * tau / n), v + b * sin(i * tau / n)) for i in range(n)]
    ring = lambda points: [*points, points[0]]
    # The nose: the radome's joint, the gun's port in its bare plate, and the door over the refuelling probe on the right.
    seams(g, on, [[(1.76, lerp(0, end, i / 70)) for i in range(71)]], 0.0032, dark)
    seams(g, on, [[(2.14, lerp(4.2, end - 4.2, i / 60)) for i in range(61)]], 0.0015, seam)
    fasteners(g, on, [(1.83, lerp(5.5, end - 5.5, i / 34)) for i in range(35)], 0.0012, seam)
    lens = [(1.785, lerp(-0.22, 0.22, i / 10)) for i in range(11)] + [(1.84 + 0.17 * cos(y * pi / 0.50), y) for y in (lerp(0.22, -0.22, i / 10) for i in range(11))]
    k.tile(g, "Gun plate", top, lens, "NavyPlate", 0.0012, m=5)
    seams(g, top, [ring(lens)], 0.0012, seam, 0.0018)
    small(g, "Gun port", top, oval(1.895, 0, 0.050, 0.036), "JetBlack", 0.0022)
    for y in (0.105, -0.105):
        small(g, "Gun vent", top, oval(1.885, y, 0.018, 0.024, 10), "JetBlack", 0.0022)
    vent = [(2.62, 0.17), (2.66, 0.235), (2.92, 0.265), (2.92, -0.265), (2.66, -0.235), (2.62, -0.17)]
    k.tile(g, "Gun bay vent", top, vent, "NavyWorn", 0.0010, m=5)
    seams(g, top, [ring(vent), [(2.24, 0.30), (3.22, 0.33)], [(2.24, 0.02), (2.62, 0.02)]], 0.0018, seam)
    door = [(2.22, -0.270), (2.26, -0.385), (3.30, -0.425), (3.40, -0.385), (3.34, -0.305), (3.10, -0.285)]
    seams(g, top, [ring(door)], 0.0026, dark)
    fasteners(g, top, [(lerp(2.32, 3.28, i / 14), lerp(-0.362, -0.400, i / 14)) for i in range(15)], 0.0011, line)
    for s in (1, -1):
        side = hull.side(s)
        for d0, d1, z0, z1 in ((1.92, 2.26, -0.02, 0.24), (2.34, 2.86, -0.06, 0.24), (2.96, 3.70, -0.10, 0.24), (3.80, 4.40, -0.10, 0.22), (6.10, 6.90, -0.08, 0.26), (7.05, 7.70, -0.08, 0.26)):
            hatch(g, side, d0, d1, z0, z1, seam, line, (6, 3), 0.14, 0.0015, r=0.0011)
        seams(g, side, [[(1.80, 0.29), (4.30, 0.29)]], 0.0015, seam)
        f.lettering(g, jet.modex, hull.mark(2.86, 0.47, "side", s), 0.64 * at.s, dark, 0.0020, 3)
        k.insignia(g, hull.mark(*jet.star, "side", s), 0.175 * at.s, "NavyInk", "NavyPale", gap=0.0012, bend=3)
        f.lettering(g, "RESCUE", hull.mark(4.02, 0.52, "side", s), 0.26 * at.s, dark)
        f.strip(g, side, 1.98, 0.36, 2.40, 0.37, 0.012)
        for d, z in ((2.02, 0.12), (2.02, 0.47)):  # the angle-of-attack cone and a temperature probe
            f.vane(g, side(d, z), (0.002, s * 0.010, 0), 0.022, 0.0026)
        p = side(2.42, -0.12)  # the pitot tube, bent forward below the cheek
        f.vane(g, p, (0.004, s * 0.012, -0.030), 0.040, 0.0032)
        f.strip(g, side, *jet.aft_light, 0.013)
        f.lettering(g, "NAVY", hull.mark(*jet.navy, "side", s), 1.05 * at.s, dark, 0.0020, 2)
        for d, z, text, wide in ((jet.navy[0] + 0.05, jet.navy[1] - 0.22, jet.name, 0.42), (jet.navy[0] + 0.62, jet.navy[1] - 0.22, jet.serial, 0.42)):
            f.lettering(g, text, hull.mark(d, z, "side", s), wide * at.s, dark, 0.0020, 1)
        for d in jet.frames:  # joints down the trunk's side, and panels between them
            seams(g, side, [[(d, 0.22 - 0.7 * t) for t in (i / 10 for i in range(11))]], 0.0017, seam)
        for a, b in itertools.pairwise(jet.frames):
            hatch(g, side, a + 0.12, b - 0.12, -0.20, 0.10, seam, line, (6, 3), 0.14, 0.0015, r=0.0011)
        c = below(jet.trunk[2][0] - 0.35, s * (jet.duct[0] - 0.05))
        k.blade(g, *c, 0.030, 0.040, "NavyLower", 0.4, False)
    # The spine and the deck between the fins.
    deck = jet.deck
    seams(g, top, [path for d, w in deck for path in parted(jet, across(d, w, 52))], 0.0017, seam)
    for (a, wa), (b, wb) in itertools.pairwise(deck):
        wide = min(wa, wb)
        fasteners(g, top, [(a + 0.05, lerp(-wide, wide, i / 17) * 0.97) for i in range(18)], 0.0011, line)
        seams(g, top, both([(a, 0.74 * wide), (b, 0.74 * wide)]), 0.0015, seam)
        fasteners(g, top, [(lerp(a, b, i / 8), s * 0.70 * wide) for i in range(1, 8) for s in (1, -1)], 0.0011, line)
    foot = [(d, points[SILL][0] + 0.05) for d, points in jet.top if 6.9 < d < (jet.brake or deck[-1])[0]]
    seams(g, top, both(foot), 0.0019, seam)
    for a, b in itertools.pairwise(foot[:6]):
        hatch(g, top, a[0] + 0.14, b[0] - 0.14, -0.13, 0.13, seam, line, (5, 3), 0.14, 0.0015, r=0.0011)
    for d, high, long in jet.blades:
        k.blade(g, *top(d, 0), high, long, "NavyUpper", 0.75)
    d, y = jet.louvres
    for s in (1, -1):  # louvres over the engine bays and the lamp on the extension
        for i in range(5):
            v = s * (y + 0.095 * (i - 2))
            small(g, "Louvre", top, [(d - 0.24, v - 0.006), (d + 0.16, v - 0.030), (d + 0.20, v), (d + 0.16, v + 0.030), (d - 0.24, v + 0.006)], "JetBlack", 0.0014)
            seams(g, top, [[(d + 0.20, v - 0.034), (d + 0.20, v + 0.034)]], 0.0050, "NavyPale", 0.0022)
        f.lamp(g, top(jet.lamp[0], s * jet.lamp[1]), 0.0070, "JetRed" if s > 0 else "JetGreen")
        rim = lambda d, inset: s * (body.flat(d, EDGE).x - inset)
        wing_front = jet.wing[2][1]
        seams(g, top, [[(d, rim(d, 0.09)) for d in (lerp(jet.edge_from, wing_front - 0.15, i / 24) for i in range(25))]] + [[(d, s * (body.flat(d, 5).x + 0.03)), (d, rim(d, 0.03))] for d in jet.gussets], 0.0016, seam)
        fasteners(g, top, [(d, rim(d, 0.13)) for d in (lerp(jet.edge_from + 0.2, wing_front - 0.2, i / 24) for i in range(25))], 0.0011, line)
    # The belly: gear doors, shut, with the hook between the engines.
    a, b, c, d, y0, y1 = jet.doors
    for outline in ([(a, -0.24), (b, -0.24), (b, 0.24), (a, 0.24)], [(a, 0), (b, 0)], *both([(c, y0), (d, y0 - 0.06), (d, y1 - 0.12), (lerp(c, d, 0.45), y1), (c, y1)]), *both([(lerp(c, d, 0.45), y0 - 0.03), (lerp(c, d, 0.45), y1)])):
        path = ring(outline) if len(outline) > 2 else outline
        seams(g, below, [serrated(outline) if jet.toe and len(outline) > 2 else path], 0.0030, dark)
        if len(outline) > 2:
            cd, cy = (sum(p[i] for p in outline) / len(outline) for i in (0, 1))
            fasteners(g, below, [(lerp(lerp(p[0], q[0], t), cd, 0.07), lerp(lerp(p[1], q[1], t), cy, 0.12)) for p, q in zip(path, path[1:]) for t in (0.1, 0.3, 0.5, 0.7, 0.9)], 0.0012, line)
    seams(g, below, [across(d, w, 16) for d, w in jet.belly], 0.0017, seam)
    for (a, w), (b, _) in itertools.pairwise(jet.belly):
        if b - a > 0.7:
            for s in (1, -1):
                hatch(g, below, a + 0.14, b - 0.14, s * 0.32 * w, s * 0.86 * w, seam, line, (6, 4), 0.14, 0.0015, r=0.0011)
    for d in jet.chin:
        k.blade(g, *below(d, 0), 0.034, 0.034, "NavyLower", 0.5, False)
    hook = [at(d, 0, z) for d, z in jet.hook]
    g.line("Hook arm", hook, 0.0085, "NavyWorn", 10)
    g.tube("Hook pivot", hook[0] + Vector((0, 0.020, 0)), hook[0] - Vector((0, 0.020, 0)), 0.013, "NavyFrame", n=12)
    tip = hook[-1]
    g.box("Hook shoe", tip + Vector((-0.006, 0, -0.004)), (0.030, 0.024, 0.020), "NavyBand", 0.005)
    surfaces(g, at, jet, made)
    walkround(g, at, jet, made, whole, hull)


def pylon(g, at, jet, wing, y):
    """A bare pylon. Its nose rakes forward below the leading-edge flap by no more than the flap clears when it is down."""
    z = sample(wing.rows, y)[2]
    d, end = straight(jet.slat)(y), straight(jet.hinge)(y) - 0.07
    rows = [(high, d + front, end - tail - d - front, 0, thick) for high, front, tail, thick in ((0.0, 0.15, 0, 0.060), (0.13, 0.08, 0, 0.056), (0.28, -0.13, 0, 0.052), (0.42, -0.34, 0.06, 0.049), (0.48, -0.26, 0.20, 0.035))]
    foil = Foil(g, at, "Pylon", rows, "NavyGrey", (y, z - 0.01), -pi / 2, wing.sign, 0.17)
    long = end - d
    for face in (1, -1):
        skin = foil.on(face)
        seams(g, skin, [[(d + long * t, 0.14), (d + long * t, 0.44)] for t in (0.18, 0.48, 0.78)] + [[(d - 0.10, 0.32), (d + long * 0.96, 0.32)]], 0.0014, "NavySeam")
        fasteners(g, skin, [(d + long * t, 0.36) for t in (i / 14 for i in range(1, 14))], 0.0011, "NavyLine")
        f.panel(g, skin, [(d + long * 0.52, 0.12), (d + long * 0.72, 0.12), (d + long * 0.72, 0.26), (d + long * 0.52, 0.26)], "NavySeam", "NavyLine", pitch=0.095)
        f.placard(g, foil.write(d + long * 0.32, 0.22, face), 0.055, 2, "NavyInk", 0.0030, seed=int(y * 10) + face)
        f.placard(g, foil.write(d + long * 0.88, 0.38, face), 0.040, 1, "NavyRed", 0.0030, seed=int(y * 10) - face)
    foot = lambda q, v, low: at(q, wing.sign * (y + v), z - 0.01 - low)
    for q in (d + long * 0.20, d + long * 0.56):  # sway braces, and the hooks a rack would hang from
        for v in (1, -1):
            g.tube("Sway brace", foot(q, v * 0.02, 0.455), foot(q, v * 0.085, 0.505), 0.0028, "JetPetal", n=6)
            g.tube("Sway pad", foot(q, v * 0.085, 0.500), foot(q, v * 0.085, 0.522), 0.0052, "NavyFrame", n=8)
        g.box("Store hook", foot(q + 0.16, 0, 0.485), (0.014, 0.0045, 0.012), "JetPetal")
    g.box("Pylon slot", foot(d + long * 0.42, 0, 0.480), (long * 0.5 * at.s, 0.0060, 0.0016), "JetPanel")


def hinge_fairing(g, at, wing, y, hinge, ahead, behind, wide, deep):
    """The pointed fairing over a hinge below the wing, in two halves: the rear one goes with the flap, and the notch between
    them is wide enough for it to turn."""
    skin = wing.on(-1)
    for a, b, rear in ((hinge - ahead, hinge - 0.012, False), (hinge + 0.012, hinge + behind, True)):
        rings = []
        for i in range(8):
            d = lerp(a, b, i / 7)
            q = max(0.06, 1 - ((d - hinge) / behind) ** 1.6 if rear else min(1, ((d - a) / (0.45 * ahead)) ** 0.7))
            notch = 0.45 * ((i == 0) if rear else -(i == 7))
            rings.append([skin(d + notch * deep * q * h, y + wing.sign * wide * q * v, 0) - Vector((0, 0, (deep * q * h - 0.01) * at.s)) for v, h in ((-1, 0), (-0.96, 0.45), (-0.72, 0.80), (-0.3, 0.98), (0.3, 0.98), (0.72, 0.80), (0.96, 0.45), (1, 0))])
        obj = k.crisp(k.recalc(g.loft("Hinge fairing", rings, "NavyGrey")), 50)
        if rear:
            obj["part"] = next(key for key, (*_, inside, _) in g.hinges.items() if key.startswith(("flap_", "aileron_")) and inside(Vector(wing.at(y, 0.97, -1))))


def toothed(a, b, n, deep):
    """A joint from a to b with a sawtooth edge, as the doors of the E have to turn radar away."""
    (d0, v0), (d1, v1) = a, b
    return [(lerp(d0, d1, i / (2 * n)) + deep * (i % 2), lerp(v0, v1, i / (2 * n))) for i in range(2 * n + 1)]


def serrated(outline):
    """The outline of a door whose front and rear edges are sawtooth joints."""
    middle, path = sum(d for d, _ in outline) / len(outline), []
    for a, b in zip(outline, outline[1:] + outline[:1]):
        path += toothed(a, b, max(3, round(abs(b[1] - a[1]) / 0.08)), math.copysign(0.045, a[0] - middle)) if abs(b[0] - a[0]) < 0.05 else [a, b]
    return path


def grille(g, on, d0, d1, v0, v1, n, frame="NavyWorn", bars="NavyBronze", up=(0, 0, 1)):
    """An air outlet: a dark hole with slats across it, in a frame."""
    ring = [(d0, v0), (d1, v0), (d1, v1), (d0, v1)]
    k.tile(g, "Grille", on, ring, "JetBlack", 0.0010, up, 3, 0.10)
    seams(g, on, [[*ring, ring[0], ring[1]]], 0.0030, frame, 0.0017, 0.03, "Grille frame")
    seams(g, on, [[(lerp(d0, d1, i / n), v0), (lerp(d0, d1, i / n), v1)] for i in range(1, n)], 0.0016, bars, 0.0015, 0.05, "Grille slat")


def bump(g, p, long, r, paint="NavyPale"):
    """A pale plastic blister over an aerial, on a thin foot."""
    g.ball("Blister", p, (long, r, r * 0.8), paint, 14, 8)


def pod(g, p, long, r, paint="NavyGrey"):
    """A small hinge cover or a drain's blister along the flow."""
    g.ball("Hinge cover", p, (long, r, r), paint, 8, 4)


def bracket(g, on, spots, paint="NavyFresh"):
    """Small doubler plates bolted on a surface at (d, v)."""
    for d, v, long, high in spots:
        ring = [(d - long / 2, v - high / 2), (d + long / 2, v - high / 2), (d + long / 2, v + high / 2), (d - long / 2, v + high / 2)]
        k.tile(g, "Doubler", on, ring, paint, 0.0016, Vector(on(d, v, 0.01)) - Vector(on(d, v, 0)), 1, 0.2)
        fasteners(g, on, [(d + a * long * 0.34, v + b * high * 0.30) for a in (-1, 0, 1) for b in (-1, 1)], 0.0010, "NavyInk", 0.0024)


def walkround(g, at, jet, made, whole, hull):
    """What a walk round the aircraft shows: screwed-down panels, vents, aerials, drains, warnings and small print."""
    seam, line, dark, red = "NavySeam", "NavyLine", "NavyInk", "NavyRed"
    on = made.body.point
    old, down = jet.worn > 0, (0, 0, -1)
    top, below = hull.top, hull.below
    # Under the chin: aerials behind dark plates, a pale panel between them, blisters, and the mark where the crew hang a sling.
    for d, y, long, wide in ((2.22, 0.17, 0.17, 0.07), (2.94, 0.10, 0.13, 0.13), (3.20, 0.30, 0.29, 0.12), (3.50, 0.30, 0.19, 0.12)):
        for s in (1, -1):
            small(g, "Aerial plate", below, [(d - long / 2, s * y - wide / 2), (d + long / 2, s * y - wide / 2), (d + long / 2, s * y + wide / 2), (d - long / 2, s * y + wide / 2)], "NavyWalk", 0.0014, down)
    small(g, "Aerial plate", below, [(3.50, -0.07), (3.56, -0.07), (3.56, 0.07), (3.50, 0.07)], "NavyWalk", 0.0014, down)
    k.tile(g, "Chin panel", below, [(3.05, -0.19), (3.38, -0.19), (3.38, 0.19), (3.05, 0.19)], "NavyPale", 0.0008, down, 3, 0.08)
    seams(g, below, [[(d, lerp(-0.40, 0.40, i / 12)) for i in range(13)] for d in (2.44, 3.00, 3.64)], 0.0017, seam)
    fasteners(g, below, [(d, lerp(-0.38, 0.38, i / 14)) for d in (2.40, 2.48, 3.68) for i in range(15)], 0.0011, line)
    for d, long in ((1.97, 0.020), (3.90, 0.036)):
        bump(g, below(d, 0), long, 0.0085)
    small(g, "Lens", below, [(2.25 + 0.035 * cos(i * tau / 10), 0.035 * sin(i * tau / 10)) for i in range(10)], "JetPanel", 0.0014, down)
    for s in (1, -1):
        up, under, side = (lambda d, y, gap=0, s=s: top(d, s * y, gap)), (lambda d, y, gap=0, s=s: below(d, s * y, gap)), hull.side(s)
        seams(g, side, [[(2.98, -0.03), (2.86, 0.02), (2.98, 0.07)]], 0.0065, dark, 0.0014, 0.02, "Sling mark")
        # The nose: blisters of the warning receiver, air-data ports and probes, and the seat's warning under the windscreen.
        for d, z in ((1.93, 0.02), (2.33, 0.62)):
            bump(g, side(d, z), 0.017, 0.0065)
        for d, z, r in ((2.02, 0.12, 0.0085), (2.02, 0.47, 0.0060)):
            c = Vector(side(d, z))
            g.tube("Probe disc", c, c + Vector((0, s * 0.0015, 0)), r, "JetPetal", n=16)
        for d, z in ((2.26, 0.05), (2.26, -0.05)):
            c = Vector(side(d, z))
            g.tube("Static port", c, c + Vector((0, s * 0.0012, 0)), 0.0048, "JetPetal", n=14)
            g.tube("Static hole", c, c + Vector((0, s * 0.0014, 0)), 0.0015, "JetBlack", n=6)
        sill = lambda d, t, s=s: lambda a, b, gap: on(d + s * a / at.s, s * (t - b / at.s / 0.2), gap)  # the slope below the canopy
        f.warning(g, sill(3.82, SILL + 0.42), 0.019, red)
        k.tile(g, "Rescue arrow", side, [(3.62, 0.515), (3.72, 0.55), (3.72, 0.53), (3.84, 0.53), (3.84, 0.50), (3.72, 0.50), (3.72, 0.48)], dark, 0.0013, (0, s, 0), 2)
        for d0, d1, z0, z1 in ((2.44, 2.94, 0.31, 0.36), (3.02, 3.60, 0.31, 0.50), (4.50, 5.20, -0.08, 0.08), (5.30, 6.00, -0.12, 0.20)):
            f.panel(g, side, [(d0, z0), (d1, z0), (d1, z1), (d0, z1)], seam, line, pitch=0.095)
        prints = ((1.98, 0.27, 0.05, 1), (2.60, 0.20, 0.06, 2), (3.30, 0.17, 0.07, 1), (3.30, 0.42, 0.05, 2), (4.15, 0.16, 0.06, 2), (4.80, 0.02, 0.07, 1), (5.62, 0.12, 0.07, 2), (6.45, 0.18, 0.06, 1), (7.30, 0.14, 0.07, 2), (3.95, -0.02, 0.05, 1), (6.30, 0.00, 0.05, 2))
        for i, (d, z, w, n) in enumerate(prints):
            f.placard(g, hull.mark(d, z, "side", s), w, n, red if i % 5 == 3 else dark, 0.0030, seed=i)
        f.placard(g, sill(4.38, SILL + 0.45), 0.080, 1, dark, 0.0044, seed=9)  # the pilot's name
        # The intake's side: its warning, the joint of its lip, frames of panels, and drains below.
        first = jet.trunk[0][0]
        warn = raked(jet, first, -0.4) + 0.42
        f.warning(g, hull.mark(warn, -0.12, "side", s), 0.046, red)
        f.lettering(g, "DANGER", hull.mark(warn + 0.02, -0.34, "side", s), 0.26 * at.s, red, 0.0016, 1)
        for i, (a, b) in enumerate(itertools.pairwise(jet.frames)):
            f.panel(g, side, [(a + 0.06, -0.42), (b - 0.06, -0.42), (b - 0.06, -0.24), (a + 0.06, -0.24)], seam, line, pitch=0.09)
            for q in (0.25, 0.5, 0.75):
                pod(g, side(lerp(a, b, q), 0.14), 0.010, 0.0032)
            f.placard(g, hull.mark(lerp(a, b, 0.4), -0.05, "side", s), 0.06, 2, red if i == 1 else dark, 0.0030, seed=30 + i)
        grid_rows = [(a, b, wa, wb) for (a, wa), (b, wb) in itertools.pairwise(jet.deck[2:]) if not jet.brake or b <= jet.brake[0] or a >= jet.brake[1]]
        for i, (a, b, wa, wb) in enumerate(grid_rows):
            w = min(wa, wb)
            f.panel(g, up, [(a + 0.10, 0.42 * w), (b - 0.10, 0.42 * w), (b - 0.10, 0.66 * w), (a + 0.10, 0.66 * w)], seam, line, pitch=0.095)
            f.placard(g, whole.mark((a + b) / 2, s * 0.84 * w, "top"), 0.055, 1 + i % 2, line, 0.0032, seed=50 + i)
        # Outlets for bleed air on the spine, and ahead of the wing.
        grille(g, up, 7.36, 7.58, 0.125, 0.235, 5)
        grille(g, up, *((9.98, 10.24, 0.96, 1.08) if not old else (9.86, 10.06, 0.80, 0.92)), 5)
        for d in (jet.trunk[2][0] + 0.7, jet.trunk[2][0] + 1.5, jet.trunk[4][0] - 0.2, jet.trunk[4][0] + 0.5):  # drains
            c = Vector(under(d, jet.duct[0] - 0.22 if d < jet.trunk[4][0] - 0.3 else jet.nozzle[0] + 0.05))
            g.tube("Drain mast", c + Vector((0, 0, 0.002)), c + Vector((-0.007, 0, -0.012)), 0.0019, "JetPetal", 0.0013, 8)
        for d0, d1, y0, y1 in ((9.16, 9.40, 0.72, 0.98), (9.44, 9.68, 0.72, 0.98)) if old else ((10.12, 10.38, 0.58, 0.80), (10.12, 10.38, 0.86, 1.08)):  # the flare dispensers
            grille(g, under, d0, d1, y0, y1, 6, "NavyPale", "JetPetal", down)
            seams(g, under, [[(d0, lerp(y0, y1, i / 5)), (d1, lerp(y0, y1, i / 5))] for i in range(1, 5)], 0.0016, "JetPetal", 0.0015, 0.05, "Grille slat")
        # Under the engines: the starter's outlets, scoops, access plates and the lamp by the jet pipe.
        e = jet.nozzle[0]
        d = jet.doors[3]
        small(g, "Outlet", under, [(d + 0.02 + 0.055 * cos(i * tau / 12), e + 0.10 + 0.095 * sin(i * tau / 12)) for i in range(12)], "JetBlack", 0.0014, down)
        seams(g, under, [[(d + 0.02 + 0.070 * cos(i * tau / 16), e + 0.10 + 0.110 * sin(i * tau / 16)) for i in range(17)]], 0.0026, "JetPetal", 0.0017)
        small(g, "Scoop", under, [(d + 0.62, e), (d + 0.80, e - 0.09), (d + 0.80, e + 0.09)], "NavyWalk", 0.0014, down)
        seams(g, under, [[(d + 0.80, e - 0.10), (d + 0.80, e + 0.10)], [(d + 0.62, e), (d + 0.80, e)]], 0.0040, "NavyPale", 0.0020)
        small(g, "Data plate", under, [(d + 1.12, e - 0.08), (d + 1.28, e - 0.08), (d + 1.28, e + 0.08), (d + 1.12, e + 0.08)], "NavyPale", 0.0012, down)
        small(g, "Round plate", under, [(d + 1.72 + 0.07 * cos(i * tau / 12), e + 0.07 * sin(i * tau / 12)) for i in range(12)], "NavyWorn", 0.0012, down)
        for q in (0.35, 0.95, 1.45, 1.95):
            fasteners(g, under, [(d + q, lerp(e - 0.34, e + 0.30, i / 14)) for i in range(15)], 0.0011, line)
        for q in range(7):  # catches down the middle joint of the engine doors
            g.box("Door catch", Vector(under(d + 0.30 + 0.28 * q, e - 0.24)), (0.014, 0.0050, 0.0026), "NavyPale")
        f.placard(g, hull.mark(d + 0.45, s * (e + 0.05), "below"), 0.07, 2, red, 0.0030, seed=71)
        f.placard(g, hull.mark(d + 1.45, s * (e - 0.06), "below"), 0.06, 2, dark, 0.0030, seed=72)
        # Access doors under the leading-edge extension, with the crew's ladder folded into the port one.
        lex = ((5.35, 0.62), (6.90, 0.66), (6.90, 0.90 if old else 1.02), (5.35, 0.78 if old else 0.86))
        if s > 0:
            seams(g, under, [[*lex, lex[0]]], 0.0028, dark)
            seams(g, under, [[(lerp(5.5, 6.75, i / 6), 0.655), (lerp(5.5, 6.75, i / 6), 0.80)] for i in range(7)], 0.0016, seam)
            f.lettering(g, "LADDER", hull.mark(6.1, 0.73, "below"), 0.28 * at.s, dark, 0.0016, 1)
        else:
            f.panel(g, under, lex, seam, line, pitch=0.095)
        f.placard(g, hull.mark(7.6, s * 0.86, "below"), 0.07, 2, dark, 0.0032, seed=80)
    # The gun's plate and its bay, the row of blades ahead of the windscreen, and the door of the refuelling probe.
    fasteners(g, top, [(1.80, y) for y in (-0.18, -0.06, 0.06, 0.18)] + [(1.83 + 0.15 * cos(y * pi / 0.5), y) for y in (-0.19, -0.13, -0.05, 0.05, 0.13, 0.19)], 0.0012, dark, 0.0024)
    for s in (1, -1):
        seams(g, top, [[(2.68 + 0.045 * i, s * 0.150), (2.68 + 0.045 * i, s * 0.220)] for i in range(5)], 0.0034, "JetBlack", 0.0016, 0.05, "Gun gas slot")
    fasteners(g, top, [(d, y) for d in (2.655, 2.895) for y in (lerp(-0.13, 0.13, i / 6) for i in range(7))], 0.0011, dark, 0.0018)
    f.panel(g, top, [(2.96, -0.24), (3.18, -0.25), (3.18, 0.25), (2.96, 0.24)], seam, line, pitch=0.085)
    for y in (-0.20, -0.10, 0, 0.10, 0.20):
        k.blade(g, *top(3.07, y), 0.016, 0.021, "NavyUpper", 0.40)
    for a, b in ((2.42, 2.62), (2.74, 2.94), (3.04, 3.22)):
        k.tile(g, "Probe door hinge", top, [(a, -0.292), (b, -0.292), (b, -0.276), (a, -0.276)], "NavyFresh", 0.0014, m=1, step=0.1)
    f.placard(g, whole.mark(2.72, -0.335, "top"), 0.022, 2, red, 0.0030, seed=5)
    f.lamp(g, top(3.42, -0.35), 0.0045, "JetHud", 1.4)
    # The spine: frame joints closer together, a satellite aerial, and the fuel system's blade.
    for d in (7.55, 8.5, 9.5, 10.5, 11.4) if not old else (7.55, 8.55, 9.55, 10.45, 11.35, 12.2):
        w = made.body.flat(d, SILL).x
        seams(g, top, [[(d, lerp(-w, w, i / 14)) for i in range(15)]], 0.0015, seam)
        fasteners(g, top, [(d + q, lerp(-w, w, i / 8)) for i in range(9) for q in (-0.03, 0.03)], 0.0010, line)
    c = Vector(top(7.0, 0))
    g.tube("Satellite aerial", c - Vector((0, 0, 0.002)), c + Vector((0, 0, 0.0035)), 0.021, "NavyPale", 0.018, 24)
    # The belly between the engines: a grille, the auxiliary unit's outlet, the hook's trough and its stripes.
    d = jet.doors[3] - 0.68
    grille(g, below, d - 0.17, d + 0.17, -0.11, 0.11, 6, up=down)
    seams(g, below, [[(d - 0.17, 0), (d + 0.17, 0)]], 0.0030, "NavyPale", 0.0018)
    d = jet.hook[0][0] - 0.30
    small(g, "Starter outlet", below, [(d + 0.15 * cos(i * tau / 16), 0.10 * sin(i * tau / 16)) for i in range(16)], "JetBlack", 0.0014, down)
    seams(g, below, [[(d + 0.17 * cos(i * tau / 24), 0.12 * sin(i * tau / 24)) for i in range(25)]], 0.0045, "NavyBand", 0.0017)
    hook = [at(d, 0, z) for d, z in jet.hook]
    for i in range(9):
        a, b = (hook[-2].lerp(hook[-3], 0.95 - 0.105 * (i + q)) for q in (0, 1))
        g.tube("Hook stripe", a, b, 0.0092, "JetPanel" if i % 2 else "JetWhite", n=10)
    k.tile(g, "Hook trough", below, [(jet.hook[0][0] - 0.02, -0.055), (jet.hook[1][0], -0.055), (jet.hook[1][0], 0.055), (jet.hook[0][0] - 0.02, 0.055)], "NavyWalk", 0.0010, down, 2, 0.1)
    # The nose wheel's doors: the slot the launch bar lies in, hinges, and small print.
    a, b = jet.doors[:2]
    seams(g, below, [[(a + 0.05, 0.05), (a + 0.95, 0.05), (a + 1.02, 0), (a + 0.95, -0.05), (a + 0.05, -0.05)]], 0.0026, dark)
    k.tile(g, "Launch bar slot", below, [(a + 0.02, -0.022), (a + 0.90, -0.022), (a + 0.90, 0.022), (a + 0.02, 0.022)], "NavyWalk", 0.0012, down, 1, 0.1)
    for s in (1, -1):
        for q in (0.12, 0.37, 0.62, 0.87):
            pod(g, below(lerp(a, b, q), s * 0.255), 0.012, 0.0036)
    for i, (d, y) in enumerate(((a + 1.35, 0.12), (a + 1.8, -0.12), (b + 0.3, 0.15), (b + 0.9, -0.16), (b + 1.5, 0.12))):
        f.placard(g, hull.mark(d, y, "below"), 0.040, 2, red if i == 1 else dark, 0.0032, seed=90 + i)


def surfaces(g, at, jet, made):
    """The wings, tailplanes and fins: their moving parts, fittings and markings."""
    seam, line, dark, red = "NavySeam", "NavyLine", "NavyInk", "NavyRed"
    slat, hinge = straight(jet.slat), straight(jet.hinge)
    tip, root = jet.wing[-2][0], jet.wing[2][0]
    front = lambda wing, y: sample(wing.rows, y)[0]
    for wing in made.wings:
        s = wing.sign
        for face in (1, -1):
            skin = wing.on(face)
            seams(g, skin, [[(slat(jet.fold) + 0.02, jet.fold), (hinge(jet.fold) - 0.02, jet.fold)]], 0.0036, dark)
            seams(g, skin, [[(lerp(slat(y), hinge(y), t), y) for y in (root + 0.05, jet.fold, tip)] for t in (0.33, 0.66)] + [[(slat(y), y), (hinge(y), y)] for y in jet.ribs], 0.0014, seam)
            fasteners(g, skin, [(q(y) + gap, y) for q, gap in ((slat, 0.07), (hinge, -0.07)) for y in (lerp(root + 0.08, tip - 0.08, i / 36) for i in range(37))], 0.0011, line)
            fasteners(g, skin, [(lerp(slat(y), hinge(y), i / 12), y + 0.05) for y in jet.ribs for i in range(1, 12)], 0.0011, line)
        # The fold's hinge fairing on top, and the flap's hinges below.
        for off in (0.05, 0.16):
            seams(g, wing.on(1), [[(lerp(slat(jet.fold), hinge(jet.fold), 0.10), jet.fold + off), (lerp(slat(jet.fold), hinge(jet.fold), 0.92), jet.fold + off)]], 0.0022, seam)
        k.tile(g, "Fold fairing", wing.on(1), [(slat(jet.fold) + 0.14, jet.fold + 0.05), (hinge(jet.fold) - 0.14, jet.fold + 0.05), (hinge(jet.fold) - 0.14, jet.fold + 0.16), (slat(jet.fold) + 0.14, jet.fold + 0.16)], "NavyWorn", 0.0010, m=2, step=0.06)
        edge = lambda y: sum(sample(wing.rows, y)[:2])
        (a0, a1), (b0, b1), (c0, c1), (e0, e1) = jet.moves
        for face in (1, -1):
            skin = wing.on(face)
            # Ribs and screws of the moving surfaces, and rows along the spars.
            ribs = [lerp(p, q, i / n) for p, q, n in ((c0, c1, 5), (e0, e1, 4)) for i in range(1, n)]
            seams(g, skin, [[(hinge(y) + 0.06, y), (edge(y) - 0.03, y)] for y in ribs], 0.0014, seam)
            seams(g, skin, [[(front(wing, y) + 0.05, y), (slat(y) - 0.05, y)] for p, q, n in ((a0, a1, 5), (b0, b1, 4)) for y in (lerp(p, q, i / n) for i in range(1, n))], 0.0014, seam)
            for p, q in jet.moves[2:]:
                n = round((q - p) / 0.13)
                fasteners(g, skin, [(d, y) for i in range(n) for y in (lerp(p + 0.06, q - 0.06, i / (n - 1)),) for d in (hinge(y) + 0.07, edge(y) - 0.06)], 0.0010, line)
            for p, q in jet.moves[:2]:
                n = round((q - p) / 0.15)
                fasteners(g, skin, [(slat(y) - 0.07, y) for y in (lerp(p + 0.06, q - 0.06, i / (n - 1)) for i in range(n))], 0.0010, line)
            if face > 0:
                fasteners(g, skin, [(lerp(slat(y), hinge(y), t) + 0.04, y) for t in (0.33, 0.66) for y in (lerp(root + 0.12, tip - 0.12, i / 26) for i in range(27))], 0.0010, line)
            for i, (d, y, w, n) in enumerate(((slat(2.5) + 0.35, 2.5, 0.06, 2), (slat(3.6) + 0.55, 3.6, 0.07, 1), (hinge(2.3) - 0.35, 2.9, 0.06, 2), (hinge(e1 - 0.6) + 0.28, e1 - 0.6, 0.05, 1), (hinge(c0 + 0.5) + 0.22, c0 + 0.5, 0.05, 1), (slat(b1 - 0.5) + 0.25, b1 - 0.4, 0.05, 2))):
                f.placard(g, wing.mark(d, y, face), w * 0.8, n, dark if i % 2 else line, 0.0030, seed=100 + i)
            mid = (c0 + 0.45 * (c1 - c0))
            if face > 0:
                f.lettering(g, jet.modex, wing.mark(hinge(mid) + 0.48 * (edge(mid) - hinge(mid)), mid, 1), 0.56 * at.s, dark, 0.0016, 2)
            else:
                f.panel(g, skin, [(slat(3.0) + 0.5, 2.75), (slat(3.0) + 0.85, 2.75), (slat(3.0) + 0.85, 3.05), (slat(3.0) + 0.5, 3.05)], seam, line, pitch=0.095)
                bracket(g, skin, [(hinge(y) - 0.16, y, 0.10, 0.06) for y in (c0 + 0.35, c1 - 0.5)], "NavyWorn")
        # The fold: a row of interlocking knuckles on top, bolts on both sides of the joint below.
        a, b, n = slat(jet.fold) + 0.12, hinge(jet.fold) - 0.12, 11
        for i in range(n):
            p, q = (Vector(wing.on(1)(lerp(a, b, (i + t) / n), jet.fold + 0.022, 0.0004)) for t in (0.06, 0.90))
            g.tube("Fold knuckle", p, q, 0.0042, "NavyBare" if i % 2 else "NavyWorn", n=7)
        fasteners(g, wing.on(-1), [(lerp(a, b, i / 16), jet.fold + v) for i in range(17) for v in (-0.05, 0.05)], 0.0013, dark)
        for y, ahead, behind, wide, deep in jet.hinges:
            hinge_fairing(g, at, wing, y, hinge(y), ahead, behind, wide, deep)
        k.insignia(g, wing.mark(*jet.wing_star, 1 if s > 0 else -1), 0.29 * at.s, dark, "NavyPale", gap=0.0012)
        for y in jet.pylons:
            c = Vector(wing.at(y, 0.4, -1))
            with k.placed(g, Matrix.Translation(c) @ Matrix.Rotation(math.radians(s * jet.toe), 4, "Z") @ Matrix.Translation(-c)):
                pylon(g, at, jet, wing, y)
        d0, d1, y, z, r = jet.rail
        for t in (0.30, 0.62):
            seams(g, lambda d, v, gap: at(d, s * (y + r * 0.62), z + v) + Vector((0, s * gap, 0)), [[(lerp(d0, d1, t), -r * 0.7), (lerp(d0, d1, t), r * 0.7)]], 0.0016, seam)
        f.lamp(g, at(d0 + 0.62, s * (y - r * 0.5), z + r * 0.75), 0.0070, "JetRed" if s > 0 else "JetGreen")
        for y in (jet.fold + 0.5, jet.fold + 0.9, tip - 0.35):
            c = Vector(wing.at(y, 0.995))
            g.tube("Static wick", c, c - Vector((0.020, 0, 0)), 0.0009, dark, 0.0005, 5)
        # The bare launcher on the trunk's lower edge.
        d0, d1, y, z = jet.cheek
        f.rail(g, at, d0, d1, y, z, 0.085, "NavyGrey", s, 0.5)
    for tail in made.tails:
        long = tail.rows[1][0]
        for face in (1, -1):
            skin = tail.on(face)
            edge = lambda y, u: sample(tail.rows, y)[0] + sample(tail.rows, y)[1] * u
            seams(g, skin, [[(edge(y, u), y) for y in (0.12, long)] for u in (0.12, 0.45, 0.82)] + [[(edge(y, 0.12), y), (edge(y, 0.82), y)] for y in (0.65, 1.25)] + [[(edge(long, 0.02), long), (edge(long, 0.98), long)]], 0.0015, seam)
            fasteners(g, skin, [(edge(y, u) + 0.05, y) for u in (0.12, 0.82) for y in (lerp(0.2, long - 0.05, i / 18) for i in range(19))], 0.0011, line)
            fasteners(g, skin, [(edge(y, u), y + 0.04) for y in (0.65, 1.25) for u in (lerp(0.16, 0.80, i / 9) for i in range(10))], 0.0010, line)
            f.placard(g, tail.mark(edge(0.9, 0.30), 0.9, face), 0.07, 1, dark, 0.0032, seed=120 + face)
            f.placard(g, tail.mark(edge(0.42, 0.62), 0.42, face), 0.05, 2, dark, 0.0030, seed=122 + face)
        for y in (0.7, 1.1, 1.5, long - 0.05):
            c = Vector(tail.at(y, 0.995))
            g.tube("Static wick", c, c - Vector((0.020, 0, 0)), 0.0009, dark, 0.0005, 5)
    top_edge = jet.fin[-2][0]
    for fin in made.fins:
        s = fin.sign
        aft = lambda y: sum(sample(fin.rows, y)[:2])
        rudder, y0, y1 = straight(jet.rudder), jet.rudder[0][1], jet.rudder[1][1]
        ahead = lambda y, u: sample(fin.rows, y)[0] + sample(fin.rows, y)[1] * u
        for face in (1, -1):
            skin = fin.on(face)
            seams(g, skin, [[(ahead(0.05, 0.13), 0.05), (ahead(top_edge - 0.05, 0.16), top_edge - 0.05)], [(ahead(0.05, 0.45), 0.05), (ahead(y1, 0.42), y1)]] + [[(ahead(y, 0.14), y), (rudder(min(y, y1)), y)] for y in (0.55, 1.10, 1.62, 2.10) if y < top_edge], 0.0015, seam)
            fasteners(g, skin, [(rudder(y) - 0.06, y) for y in (lerp(y0 + 0.06, y1, i / 22) for i in range(23))] + [(ahead(y, 0.17), y) for y in (lerp(0.1, top_edge - 0.1, i / 22) for i in range(23))], 0.0011, line)
            fasteners(g, skin, [(lerp(ahead(y, 0.18), rudder(min(y, y1)) - 0.08, i / 11), y + 0.04) for y in (0.55, 1.10, 1.62) for i in range(12)], 0.0010, line)
            fasteners(g, skin, [(rudder(y) + 0.06, y) for y in (lerp(y0 + 0.08, y1 - 0.06, i / 14) for i in range(15))], 0.0010, line)
            seams(g, skin, [[(rudder(y) + 0.05, y), (aft(y) - 0.03, y)] for y in (lerp(y0, y1, 0.33), lerp(y0, y1, 0.67))], 0.0014, seam)
            for i, (d, y, w) in enumerate(((ahead(0.30, 0.30), 0.30, 0.06), (ahead(0.85, 0.50), 0.85, 0.045), (rudder(0.8) + 0.24, 0.8, 0.04), (ahead(1.9, 0.30), 1.9, 0.04))):
                f.placard(g, fin.write(d, y, face), w, 1 + i % 2, red if i == 1 else dark, 0.0030, seed=130 + i)
            f.panel(g, skin, [(ahead(0.16, 0.22), 0.16), (ahead(0.16, 0.40), 0.16), (ahead(0.42, 0.40), 0.42), (ahead(0.42, 0.24), 0.42)], seam, line, pitch=0.095)
        for y in (lerp(y0, y1, 0.16), lerp(y0, y1, 0.50), lerp(y0, y1, 0.84)):  # the rudder's hinges, ahead of the gap
            pod(g, fin.on(-1)(rudder(y) - 0.10, y, 0), 0.016, 0.0040)
        for y in (0.3, 0.8, 1.3):
            c = Vector(fin.at(y, 0.995))
            g.tube("Static wick", c, c - Vector((0.018, 0, 0)), 0.0009, dark, 0.0005, 5)
        # Outboard: the tail code, the number and a formation light.
        f.lettering(g, "KB", fin.write(*jet.fin_word, -1), 0.92 * at.s, dark, 0.0020)
        f.lettering(g, jet.modex, fin.write(*jet.fin_number, -1), 0.44 * at.s, dark, 0.0020)
        d, y = jet.fin_word
        f.strip(g, fin.on(-1), d - 0.42, y - 0.62, d + 0.22, y - 0.62, 0.013)
        for i in range(jet.fin_tips):  # the pointed fairings behind the tip
            y = top_edge - 0.035 - 0.17 * i if jet.boot else top_edge - 0.035 - 0.115 * i
            k.fairing(g, fin.on(1)(aft(y) - 0.03, y, 0), 0.046, 0.0055, "NavyWorn" if i % 2 else "NavyGrey", "Tip fairing")
        f.lamp(g, fin.at(top_edge - 0.55, 0.06, -1), 0.0055, "JetRed" if s > 0 else "JetGreen")


def built(g, jet):
    at = Frame(jet.scale, jet.middle, 0.30)
    made = airframe(g, at, jet)
    cockpit(g, at, made.body)
    lines(g, at, jet, made)
    return at, Cast(at, made.hull), made


def painted(g, at, jet):
    f.paint_over(g, at, PALETTE["NavyGrey"], tone(jet), {"NavyGrey"}, 0.12 + 0.5 * jet.worn)
    k.quiet(g, 0.05)
    f.release(g)


def smear(g, dice, streaks, paint, wide=0.038):
    """Dirt drawn out along the flow. Each streak is a surface, its two ends along d, its place across, and the room to a side."""
    def turn(surface, d, y):
        """1 if a strip drawn along d faces out of the surface as it stands, -1 if its corners go the other way round."""
        p, ahead, up, out = (Vector(surface(*q)) for q in ((d, y, 0), (d + 0.01, y, 0), (d, y + 0.01, 0), (d, y, 0.01)))
        return 1 if (ahead - p).cross(p - up).dot(out - p) > 0 else -1
    pile = k.Pile()
    for surface, a, b, y, room in streaks:
        half, n = min(room, dice.uniform(0.3, 1) * wide), max(3, round((b - a) / 0.14))
        if half < 0.25 * wide or b - a < 0.1:
            continue
        row = [(lerp(a, b, i / n), half * sin(pi * (i / n) ** 0.6)) for i in range(n + 1)]  # pointed at both ends, so that it fades out
        pile.add([surface(d, y + s * w, 0.0008) for d, w in row for s in (1, -1)], [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1)[::turn(surface, a, y)] for i in range(n)])
    pile.done(g, "Streaks", paint, True, True)


def oily(g, at, jet, made, count):
    """Oil and fuel that run back along the belly from the drains and the joints of the engines' doors."""
    dice = random.Random(18)
    below, e, d = Cast(at, made.hull).below, jet.nozzle[0], jet.doors[3]
    streaks = []
    for _ in range(count):
        a = d + dice.choice((-1.6, 0.05, 0.10, 0.80, 1.28, 1.80)) + dice.uniform(0, 0.12)
        streaks.append((below, a, min(a + dice.uniform(0.5, 1.8), jet.trunk[-3][0]), dice.choice((1, -1)) * (e + dice.uniform(-0.18, 0.26)), 1))
    smear(g, dice, streaks, "NavyOil", 0.018)


def weathered(g, at, jet, made):
    """Years at sea: single panels in fresher or older paint, dirt along the joints and streaks along the flow."""
    dice = random.Random(302)
    top = Cast(at, made.hull).top
    paints = ("NavyFresh", "NavyStain")
    spots, streaks, dirt = [], [], []  # each a surface with an outline or a path on it
    slat, hinge = straight(jet.slat), straight(jet.hinge)
    for wing in made.wings:
        skin = wing.on(1)
        ribs = [1.55, *jet.ribs[:3], jet.fold - 0.06, jet.fold + 0.2, jet.ribs[3], 5.5]
        dirt += [(skin, [(line(1.5) + gap, 1.5), (line(5.5) + gap, 5.5)]) for line, gap in ((slat, 0.05), (hinge, -0.05))] + [(skin, [(slat(jet.fold) + 0.03, jet.fold), (hinge(jet.fold) - 0.03, jet.fold)])]
        for a, b in itertools.pairwise(ribs):
            for u, v in ((0.02, 0.32), (0.34, 0.65), (0.67, 0.98)):
                if b - a > 0.3 and dice.random() < 0.3:
                    inside = lambda y, w: (lerp(slat(y), hinge(y), w), y)
                    spots.append((skin, [inside(a + 0.03, u), inside(a + 0.03, v), inside(b - 0.03, v), inside(b - 0.03, u)]))
            if dice.random() < 0.35 and not a < jet.moves[3][0] < b:
                spots.append((skin, [(hinge(y) + gap, y) for y, gap in ((a, 0.08), (a, 0.62), (b, 0.62), (b, 0.08))]))
        for _ in range(34):  # each stays on one side of the hinges
            y = dice.uniform(1.6, 5.4)
            d, chord = sample(wing.rows, y)[:2]
            a = d + chord * dice.uniform(0.03, 0.75)
            low, high, spans = next(zone for zone in ((d + 0.04, slat(y) - 0.03, jet.moves[:2]), (slat(y) + 0.03, hinge(y) - 0.03, ((1.4, 5.5),)), (hinge(y) + 0.06, d + chord * 0.97, jet.moves[2:])) if a < zone[1])
            streaks.append((skin, max(a, low), min(a + dice.uniform(0.25, 1.1), high), y, max(min(y - p, q - y) for p, q in spans)))
    for fin in made.fins:
        for face in (1, -1):
            for _ in range(12):
                y = dice.uniform(0.15, 2.1)
                d, chord = sample(fin.rows, y)[:2]
                a = d + chord * dice.uniform(0.05, 0.6)
                streaks.append((fin.on(face), a, min(a + chord * dice.uniform(0.1, 0.35), straight(jet.rudder)(min(y, jet.rudder[1][1])) - 0.03), y, 1))
    for (a, wa), (b, wb) in itertools.pairwise(jet.deck[1:]):
        w = 0.72 * min(wa, wb)
        dirt += [(top, path) for path in parted(jet, [(a, lerp(-wa, wa, i / 52)) for i in range(53)])]
        for y0, y1 in ((-w, -0.46), (-0.38, 0.38), (0.46, w)):
            if dice.random() < 0.35 and y1 - y0 > 0.2:
                spots.append((top, [(a + 0.05, y0), (b - 0.05, y0), (b - 0.05, y1), (a + 0.05, y1)]))
        for _ in range(9):
            y, d = dice.uniform(-w, w), dice.uniform(a, b)
            low, high = next(((p, q) for p, q in ((0, jet.brake[0] - 0.02), (jet.brake[0] + 0.02, jet.brake[1] - 0.02)) if d < q), (jet.brake[1] + 0.02, 99))
            streaks.append((top, max(d, low), min(d + dice.uniform(0.2, 0.8), high), y, abs(abs(y) - jet.brake[2]) - 0.02))
    for s in (1, -1):  # primer over the engine bays
        k.tile(g, "Primer", top, [(14.06, s * 0.30), (14.72, s * 0.34), (14.72, s * 0.62), (14.06, s * 0.66)], "NavyBare", 0.0007, m=4, step=0.06)
    for surface, outline in spots:
        k.tile(g, "Repainted panel", surface, outline, dice.choice(paints), 0.0005, (0, 0, 1), 3, 0.12)
    for surface, path in dirt:
        seams(g, surface, [path], 0.0130, "NavyStain", 0.0008, 0.08, "Dirt")
    for i, paint in enumerate(paints):
        smear(g, dice, streaks[i::2], paint)


def fa18e(g):
    at, hull, made = built(g, SUPER)
    for s in (1, -1):
        # Dark panels at the front of the extensions, and a vent where the raised root of each wing begins.
        k.tile(g, "Extension panel", hull.top, [(4.42, s * 0.605), (5.05, s * 0.86), (5.88, s * 1.18), (5.70, s * 0.70), (5.20, s * 0.655)], "NavyDark", 0.0011, m=5, step=0.06)
        small(g, "Root vent", hull.top, [(9.62, s * 0.98), (9.84, s * 1.04), (9.90, s * 1.17), (9.74, s * 1.12)], "JetBlack", 0.0016)
        # The spoiler in each extension with its sawtooth ends, slots that let its air out, and the hinges along its front.
        flank = lambda d: (d, s * (made.body.flat(d, EDGE).x - 0.16))
        seams(g, hull.top, [[(8.05, s * 0.86), *toothed((8.05, s * 0.86), flank(8.05), 8, 0.045), *toothed(flank(9.0), (9.0, s * 0.92), 8, 0.045), (8.05, s * 0.86)]], 0.0026, "NavyInk")
        for i in range(7):
            small(g, "Extension slot", hull.top, [(d, s * y) for d, y in ((9.16, 0.94 + 0.045 * i), (9.34, 0.94 + 0.045 * i), (9.34, 0.962 + 0.045 * i), (9.16, 0.962 + 0.045 * i))], "JetBlack", 0.0014)
        for y in (0.95, 1.15, 1.35, 1.55):
            pod(g, hull.top(8.08, s * y), 0.010, 0.0034)
        bracket(g, hull.top, [(9.05, s * 1.62, 0.12, 0.08), (9.05, s * 1.42, 0.12, 0.08)])
        # The rows of holes in the ramp that take the slow air off the body ahead of the intake, and its outlet above.
        side = hull.side(s)
        fasteners(g, side, [(8.02 + 0.05 * i, -0.02 - 0.045 * j) for i in range(11) for j in range(5)], 0.0011, "JetBlack", 0.0010)
        seams(g, hull.top, [[(8.85, s * 1.17), (9.90, s * 1.17), (12.9, s * 1.12)]], 0.0024, "NavyInk")
        for d in (6.55, 6.85):
            small(g, "Extension slot", hull.below, [(d, s * 1.02), (d + 0.20, s * 1.02), (d + 0.20, s * 1.12), (d, s * 1.12)], "JetBlack", 0.0014, (0, 0, -1))
        k.tile(g, "Engine mark", hull.top, [(15.88, s * 0.475), (16.03, s * 0.56), (16.18, s * 0.475), (16.03, s * 0.39)], "NavyDark", 0.0014, m=3)
        small(g, "Engine mark", hull.below, [(15.88, s * 0.475), (16.03, s * 0.56), (16.18, s * 0.475), (16.03, s * 0.39)], "NavyDark", 0.0014, (0, 0, -1))
    oily(g, at, SUPER, made, 16)
    painted(g, at, SUPER)


def fa18c(g):
    at, hull, made = built(g, LEGACY)
    top = hull.top
    for s in (1, -1):
        # The black walkway on each extension, with its pale lines, and the slot beside the body.
        k.tile(g, "Walkway", top, [(4.30, s * 0.625), (4.75, s * 0.775), (5.60, s * 0.835), (7.00, s * 0.930), (8.25, s * 1.000), (8.25, s * 0.665), (6.50, s * 0.665)], "NavyWalk", 0.0011, m=5, step=0.10)
        seams(g, top, [[(d, s * 0.70), (d, s * y)] for d, y in ((5.05, 0.79), (5.95, 0.85), (6.60, 0.89), (7.25, 0.94), (7.75, 0.96))] + [[(6.28 + 0.10 * cos(i * tau / 24), s * (0.77 + 0.062 * sin(i * tau / 24))) for i in range(25)]], 0.0026, "NavyPatch", 0.0018)
        seams(g, top, [[(7.95, s * 0.655), (9.75, s * 0.645)]], 0.0085, "JetBlack", 0.0016)
        # The fence: a plate that stands on the extension and leans outwards.
        with k.placed(g, at.local(8.42, s * 1.035, top(8.42, s * 1.035).z / at.s + 0.30) @ Matrix.Rotation(-s * 0.16, 4, "X")):
            k.plate(g, "Fence", [(0.46, -0.03), (0.26, 0.20), (0.16, 0.245), (-0.40, 0.245), (-0.46, 0.19), (-0.46, -0.05)], 0.018, "NavyGrey")
        # The splitter plate ahead of the intake.
        with k.placed(g, at.local(8.72, s * 0.618, 0)):
            k.plate(g, "Splitter plate", [(0.70, 0.36), (0.62, 0.20), (0.18, -0.46), (0.0, -0.545), (-0.60, -0.54), (-0.60, 0.36)], 0.022, "NavyGrey")
        # It is drilled with rows of tiny holes that take the slow air off it, and bolted along its edges.
        plate = lambda d, z, gap: at(d, s * (0.618 + 0.0085), z) + Vector((0, s * gap, 0))
        fasteners(g, plate, [(8.36 + 0.042 * i + 0.021 * (j % 2), 0.20 - 0.044 * j) for j in range(9) for i in range(8) if 8.36 + 0.042 * i > 8.24 + 0.72 * (0.044 * j)], 0.0009, "JetBlack", 0.0012)
        fasteners(g, plate, [(8.72, 0.22 - 0.07 * i) for i in range(10)], 0.0012, "NavySeam", 0.0012)
        # Brackets bolted on at the front of each fin's root, which keep it from shaking itself loose behind the extensions.
        fin = next(fin for fin in made.fins if fin.sign == s)
        for face in (1, -1):
            spots = [(12.02 + 0.30 * i, 0.075, 0.17, 0.12) for i in range(3)]
            bracket(g, fin.on(face), spots)
            for d, *_ in spots:
                k.tile(g, "Bracket foot", top, [(d - 0.085, s * (0.965 - 0.13 * face)), (d + 0.085, s * (0.965 - 0.13 * face)), (d + 0.085, s * (0.965 - 0.02 * face)), (d - 0.085, s * (0.965 - 0.02 * face))], "NavyFresh", 0.0016, m=1, step=0.2)
        fence = [(8.0 + 0.09 * i, s * (1.005 + q)) for i in range(10) for q in (0, 0.075)]
        fasteners(g, top, fence, 0.0011, "NavyInk", 0.0014)
        for y in (1.01, 1.145):  # the small doors where the extension meets the wing
            f.panel(g, top, [(8.92, s * y), (9.08, s * y), (9.08, s * (y + 0.105)), (8.92, s * (y + 0.105))], "NavySeam", "NavyLine", pitch=0.08, inset=0.02)
        f.placard(g, hull.mark(6.9, s * 0.99, "top"), 0.045, 1, "NavyInk", 0.0032, seed=140)
        f.placard(g, hull.mark(5.32, s * 0.73, "top"), 0.034, 1, "NavyPatch", 0.0032, seed=141)
        f.placard(g, hull.mark(8.05, s * 0.80, "top"), 0.055, 1, "NavyPatch", 0.0032, seed=142)
    weathered(g, at, LEGACY, made)
    oily(g, at, LEGACY, made, 40)
    painted(g, at, LEGACY)


EXHIBITS = {"fa18e": ("FA-18E", fa18e), "fa18c": ("FA-18C", fa18c)}
