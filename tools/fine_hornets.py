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
from fighter_kit import Cast, Foil, Frame, Skin, both, glass, step
from fine_kit import hatch, seams
from fleet_geometry import lerp, sample, smooth_rows

PALETTE = {
    **f.PALETTE,
    "NavyGrey": "b4b9bd", "NavyUpper": "838a90", "NavyLower": "a4a9ad", "NavyRadome": "979ea3", "NavySeam": "596065", "NavyLine": "737a7f", "NavyInk": "3c4247", "NavyPale": "9aa1a6",
    "NavyDark": "4c5257", "NavyWalk": "2c3033", "NavyFresh": "878e93", "NavyStain": "747b80", "NavyBoot": "b5b09e", "NavyBare": "9b9b8f", "NavyPlate": "b9b5a6", "NavyGlass": "7a6434", "NavyFrame": "6f767b", "NavyBand": "4a4642", "NavyPetal": "8b8175", "NavyPatch": "9ba2a7", "NavyWorn": "747b81",
}
FINISH = {**f.FINISH, **{paint: (0.05, 0.46, 0.25) for paint in ("NavyGrey", "NavyFresh", "NavyStain", "NavyBoot", "NavyBare", "NavyPatch", "NavyWorn", "NavyDark")}, "NavyGlass": (0, 0.04, 1.0), "NavyPlate": (0.8, 0.40, 0), "NavyBand": (0.9, 0.42, 0), "NavyPetal": (1, 0.34, 0)}
CLEAR = {**f.CLEAR, "NavyGlass": 0.30}

# A section of the body has 13 points from the top middle: three on the canopy or the spine, its sill or foot, the shoulder; the root,
# middle, edge and underside of the leading-edge extension; and four round the side to the bottom middle.
SILL, EDGE, UNDER = 3, 7, 8
fasteners = partial(k.fasteners, sides=4)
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
    wing=[(1.20, 9.62, 3.92, 0.462, 0.040), (1.80, 9.10, 4.43, 0.428, 0.046), (1.94, 9.09, 4.44, 0.420, 0.046), (4.50, 10.59, 2.83, 0.262, 0.042), (4.52, 10.38, 3.04, 0.260, 0.040), (6.62, 11.65, 1.65, 0.130, 0.040), (6.67, 11.72, 1.56, 0.127, 0.020)],
    slat=[(9.89, 1.62), (11.55, 6.60)], hinge=[(12.30, 1.42), (12.86, 6.62)], tail_split=4.18, fold=4.58, rail=(10.75, 13.62, 6.742, 0.127, 0.110), pylons=(2.32, 3.42, 4.32), toe=4.0,
    fin=[(-0.12, 12.60, 2.97, 0, 0.044), (2.40, 14.78, 1.25, 0, 0.036), (2.455, 14.84, 1.17, 0, 0.018)], fin_root=(1.000, 0.800), rudder=[(14.72, 0.12), (15.42, 1.98)], fin_word=(14.48, 1.30), fin_number=(15.18, 2.17),
    tail=[(0.0, 14.10, 3.08, 0, 0.044), (1.94, 16.28, 2.03, 0, 0.034), (2.40, 16.81, 1.21, 0, 0.026), (2.44, 16.88, 1.10, 0, 0.014)], tail_root=(1.000, 0.300), tail_lean=-2.5,
    nozzle=(0.475, 0.360, [(16.69, 0.440), (16.80, 0.437), (16.95, 0.424), (17.15, 0.390), (17.34, 0.342)], [(17.325, 0.328), (17.12, 0.312), (16.90, 0.290), (16.60, 0.325), (16.10, 0.380)]), band=[(16.395, 0.478), (16.405, 0.488), (16.655, 0.468), (16.70, 0.430)],
    star=(4.95, 0.235), navy=(14.15, 0.02), wing_star=(12.20, 5.62), aft_light=(14.9, 0.60, 15.5, 0.58),
    frames=(10.9, 11.9, 12.9, 13.4), deck=((7.10, 0.60), (8.05, 1.10), (9.30, 1.45), (10.2, 1.30), (11.1, 1.25), (12.0, 1.22), (12.95, 1.15), (14.05, 1.05), (15.0, 0.90)),
    blades=((8.65, 0.022, 0.034), (9.75, 0.050, 0.040)), louvres=(13.52, 0.52), lamp=(7.75, 1.50), slits=((9.16, 9.72, 1.93), (12.24, 12.95, 1.47)),
    doors=(4.30, 6.70, 10.55, 13.00, 0.42, 1.06), belly=((7.2, 0.45), (8.3, 0.45), (13.30, 0.95), (14.20, 0.85), (15.10, 0.80), (15.95, 0.80)), chin=(2.72, 3.55, 7.0), hook=((13.55, -0.60), (14.4, -0.44), (15.6, -0.22), (16.7, -0.08), (17.0, -0.07)),
    edge_from=5.0, gussets=(6.45, 7.30, 8.30), fin_tips=4, ribs=(2.55, 3.30, 5.35), hinges=(2.45, 3.75, 5.40), pylon_long=2.75, cheek=(10.75, 13.05, 1.235, -0.560),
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
    slat=[(9.66, 1.42), (11.32, 5.54)], hinge=[(11.76, 1.10), (12.13, 5.54)], tail_split=3.80, fold=4.04, rail=(9.89, 12.80, 5.659, 0.230, 0.090), pylons=(2.23, 3.39), toe=0.0,
    fin=[(-0.12, 11.52, 2.94, 0, 0.046), (2.26, 13.75, 1.21, 0, 0.036), (2.32, 13.81, 1.13, 0, 0.018)], fin_root=(0.985, 0.790), rudder=[(13.82, 0.06), (14.42, 1.62)], fin_word=(13.52, 1.20), fin_number=(14.12, 2.04),
    tail=[(0.0, 13.40, 2.64, 0, 0.044), (1.85, 15.68, 1.385, 0, 0.034), (2.06, 15.94, 1.06, 0, 0.028), (2.15, 16.07, 0.80, 0, 0.022), (2.185, 16.16, 0.55, 0, 0.012)], tail_root=(1.000, 0.205), tail_lean=-2.0,
    nozzle=(0.45, 0.215, [(15.80, 0.422), (15.92, 0.418), (16.10, 0.400), (16.32, 0.356), (16.53, 0.305)], [(16.515, 0.291), (16.30, 0.280), (16.10, 0.262), (15.80, 0.300), (15.30, 0.350)]), band=[(15.045, 0.490), (15.055, 0.500), (15.42, 0.486), (15.78, 0.444), (15.82, 0.410)],
    star=(5.15, 0.225), navy=(13.35, -0.02), wing_star=(11.52, 4.80), aft_light=(13.75, 0.54, 14.35, 0.52),
    frames=(10.1, 11.0, 11.9, 12.6), deck=((7.10, 0.60), (8.00, 0.94), (9.10, 1.16), (10.0, 1.14), (10.9, 1.12), (11.8, 1.08), (12.7, 1.00), (13.5, 0.92), (14.3, 0.84)),
    blades=((8.35, 0.026, 0.036), (9.70, 0.060, 0.042)), louvres=(12.75, 0.50), lamp=(8.10, 1.18), slits=((8.90, 9.64, 1.41), (11.78, 12.45, 1.24)),
    doors=(3.95, 6.70, 9.95, 12.45, 0.38, 0.98), belly=((7.0, 0.45), (8.0, 0.45), (12.70, 0.90), (13.55, 0.80), (14.35, 0.75), (14.95, 0.72)), chin=(3.00, 3.60, 7.2), hook=((12.7, -0.50), (13.5, -0.36), (14.7, -0.24), (15.7, -0.14), (16.35, -0.13)),
    edge_from=4.4, gussets=(5.45, 7.10, 8.55), fin_tips=3, ribs=(2.05, 2.75, 3.35, 4.75), hinges=(2.10, 3.40, 4.60), pylon_long=2.45, cheek=(9.80, 12.30, 1.130, -0.460),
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


def airframe(g, at, jet):
    skin = "NavyGrey"
    body = Skin(at, woven(jet.top, jet.edge, jet.keel), corners=(SILL, EDGE, UNDER))
    end, last = body.period, body.ds[-1]
    front, rear = 3.30, 6.72
    nose = body.shell(g, "Forward fuselage", skin, jet.boot, front, every=0.095, ends=() if jet.boot else ("front",))
    if jet.boot:
        body.shell(g, "Radome boot", "NavyBoot", 0.0, jet.boot, every=0.07, ends=("front",))
    middle = body.shell(g, "Cockpit fuselage", skin, front, rear, SILL, end / 2, 0.11, True)
    aft = body.shell(g, "Aft fuselage", skin, rear, last, every=0.16, ends=("back",))
    glass(body.shell(g, "Canopy", "NavyGlass", front, rear, -SILL, SILL, 0.080, crisp=0, extra=(3.33, 3.41, 3.55)))
    parts = [nose, middle, aft]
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
        parts += [wing.obj, tail.obj]
        d0, d1, y, z, r = jet.rail
        f.rail(g, at, d0, d1, y, z, r, skin, s)
        y, z, outer, inner = jet.nozzle
        f.nozzle(g, at, s * y, z, outer, inner, 12, "NavyPetal")
        # The bare metal ring between the trunk and the nozzle.
        first = jet.band[0][0]
        k.turned(g, "Engine band", [((first - d) * at.s, r * at.s) for d, r in jet.band], "NavyBand", 60, at(first, s * y, z), caps=False)
    return SimpleNamespace(body=body, trunk=trunk, wings=wings, tails=tails, fins=fins, parts=parts, hull=parts[:5])


def cockpit(g, at, body):
    f.tub(g, body, SILL, 3.31, 6.72, [(3.31, 0.95), (3.75, 0.86), (3.95, 0.25), (5.30, 0.25), (5.50, 0.93), (6.72, 1.33)])
    f.dash(g, at, 4.10, 1.07, 0.66, 0.46, 3, 0.36)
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
        for y in (jet.duct[0] - 0.16, jet.duct[0] + 0.10):  # air vents under each intake
            d = jet.trunk[2][0] + 0.25
            small(g, "Bay vent", below, [(d, s * (y - 0.08)), (d + 0.28, s * (y - 0.08)), (d + 0.28, s * (y + 0.08)), (d, s * (y + 0.08))], "JetBlack", 0.0014, (0, 0, -1))
        c = below(jet.trunk[2][0] - 0.35, s * (jet.duct[0] - 0.05))
        k.blade(g, *c, 0.030, 0.040, "NavyLower", 0.4, False)
    # The spine and the deck between the fins.
    deck = jet.deck
    seams(g, top, [across(d, w) for d, w in deck], 0.0017, seam)
    for (a, wa), (b, wb) in itertools.pairwise(deck):
        wide = min(wa, wb)
        fasteners(g, top, [(a + 0.05, lerp(-wide, wide, i / 22) * 0.97) for i in range(23)], 0.0011, line)
        seams(g, top, both([(a, 0.74 * wide), (b, 0.74 * wide)]), 0.0015, seam)
        fasteners(g, top, [(lerp(a, b, i / 8), s * 0.70 * wide) for i in range(1, 8) for s in (1, -1)], 0.0011, line)
    foot = [(d, points[SILL][0] + 0.05) for d, points in jet.top if 6.9 < d < deck[-1][0]]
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
        for q in jet.slits:  # the gaps at the inner ends of the flaps
            seams(g, whole.top, [[(q[0], s * q[2]), (q[1], s * q[2])]], 0.0060, "JetBlack", 0.0014)
        rim = lambda d, inset: s * (body.flat(d, EDGE).x - inset)
        wing_front = jet.wing[2][1]
        seams(g, top, [[(d, rim(d, 0.09)) for d in (lerp(jet.edge_from, wing_front - 0.15, i / 24) for i in range(25))]] + [[(d, s * (body.flat(d, 5).x + 0.03)), (d, rim(d, 0.03))] for d in jet.gussets], 0.0016, seam)
        fasteners(g, top, [(d, rim(d, 0.13)) for d in (lerp(jet.edge_from + 0.2, wing_front - 0.2, i / 34) for i in range(35))], 0.0011, line)
    # The belly: gear doors, shut, with the hook between the engines.
    a, b, c, d, y0, y1 = jet.doors
    for outline in ([(a, -0.24), (b, -0.24), (b, 0.24), (a, 0.24)], [(a, 0), (b, 0)], *both([(c, y0), (d, y0 - 0.06), (d, y1 - 0.12), (lerp(c, d, 0.45), y1), (c, y1)]), *both([(lerp(c, d, 0.45), y0 - 0.03), (lerp(c, d, 0.45), y1)])):
        path = ring(outline) if len(outline) > 2 else outline
        seams(g, below, [path], 0.0030, dark)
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


def pylon(g, at, wing, y, long):
    """A bare pylon whose rounded nose reaches further ahead at its foot."""
    d, chord, z, _ = sample(wing.rows, y)
    d += 0.22
    long = min(long, chord * 0.90 - 0.22)
    rows = [(0.0, d + 0.42, long - 0.42, 0, 0.052), (0.16, d + 0.26, long - 0.26, 0, 0.050), (0.30, d, long, 0, 0.052), (0.42, d - 0.10, long + 0.08, 0, 0.052), (0.48, d - 0.05, long, 0, 0.034)]
    foil = Foil(g, at, "Pylon", rows, "NavyGrey", (y, z - 0.01), -pi / 2, wing.sign, 0.17)
    for face in (1, -1):
        skin = foil.on(face)
        seams(g, skin, [[(d + long * t, 0.14), (d + long * t, 0.44)] for t in (0.24, 0.52, 0.80)] + [[(d + 0.06, 0.32), (d + long * 0.96, 0.32)]], 0.0014, "NavySeam")
        fasteners(g, skin, [(d + long * t, 0.36) for t in (i / 14 for i in range(2, 14))], 0.0011, "NavyLine")


def straight(line):
    """A line through two points (d, span) of a wing or fin, as d at any span."""
    (a, y0), (b, y1) = line
    return lambda y: lerp(a, b, (y - y0) / (y1 - y0))


def surfaces(g, at, jet, made):
    """The wings, tailplanes and fins: their moving parts, fittings and markings."""
    seam, line, dark = "NavySeam", "NavyLine", "NavyInk"
    slat, hinge = straight(jet.slat), straight(jet.hinge)
    tip, root, inner = jet.wing[-2][0], jet.wing[2][0], jet.hinge[0][1] + 0.1
    front = lambda wing, y: sample(wing.rows, y)[0]
    back = lambda wing, y: sum(sample(wing.rows, y)[:2])
    for wing in made.wings:
        s = wing.sign
        for face in (1, -1):
            skin = wing.on(face)
            seams(g, skin, [[(slat(root), root), (slat(tip), tip)]], 0.0030, dark)
            seams(g, skin, [[(hinge(inner), inner), (hinge(tip), tip)], [(hinge(jet.tail_split), jet.tail_split), (back(wing, jet.tail_split) - 0.01, jet.tail_split)], [(front(wing, jet.fold) + 0.03, jet.fold), (hinge(jet.fold), jet.fold)]], 0.0036, dark)
            seams(g, skin, [[(lerp(slat(y), hinge(y), t), y) for y in (root + 0.05, jet.fold, tip)] for t in (0.33, 0.66)] + [[(slat(y), y), (hinge(y), y)] for y in jet.ribs], 0.0014, seam)
            fasteners(g, skin, [(q(y) + gap, y) for q, gap in ((slat, 0.07), (hinge, -0.07)) for y in (lerp(root + 0.08, tip - 0.08, i / 36) for i in range(37))], 0.0011, line)
            fasteners(g, skin, [(lerp(slat(y), hinge(y), i / 12), y + 0.05) for y in jet.ribs for i in range(1, 12)], 0.0011, line)
        # The fold's hinge fairing on top, and the flap's hinges below.
        for off in (0.05, 0.16):
            seams(g, wing.on(1), [[(lerp(slat(jet.fold), hinge(jet.fold), 0.10), jet.fold + off), (lerp(slat(jet.fold), hinge(jet.fold), 0.92), jet.fold + off)]], 0.0022, seam)
        k.tile(g, "Fold fairing", wing.on(1), [(slat(jet.fold) + 0.14, jet.fold + 0.05), (hinge(jet.fold) - 0.14, jet.fold + 0.05), (hinge(jet.fold) - 0.14, jet.fold + 0.16), (slat(jet.fold) + 0.14, jet.fold + 0.16)], "NavyWorn", 0.0010, m=2, step=0.06)
        for y in jet.hinges:
            u = (hinge(y) - front(wing, y)) / sample(wing.rows, y)[1]
            k.fairing(g, wing.at(y, u, -1), 0.110, 0.0085, "NavyGrey", "Hinge fairing")
        k.insignia(g, wing.mark(*jet.wing_star, 1 if s > 0 else -1), 0.29 * at.s, dark, "NavyPale", gap=0.0012)
        for y in jet.pylons:
            c = Vector(wing.at(y, 0.4, -1))
            with k.placed(g, Matrix.Translation(c) @ Matrix.Rotation(math.radians(s * jet.toe), 4, "Z") @ Matrix.Translation(-c)):
                pylon(g, at, wing, y, jet.pylon_long)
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
    top_edge = jet.fin[-2][0]
    for fin in made.fins:
        s = fin.sign
        aft = lambda y: sum(sample(fin.rows, y)[:2])
        rudder, y0, y1 = straight(jet.rudder), jet.rudder[0][1], jet.rudder[1][1]
        ahead = lambda y, u: sample(fin.rows, y)[0] + sample(fin.rows, y)[1] * u
        for face in (1, -1):
            skin = fin.on(face)
            seams(g, skin, [[(rudder(y0), y0), (rudder(y1), y1), (aft(y1) - 0.01, y1)], [(rudder(y0), y0), (aft(y0) - 0.01, y0)]], 0.0036, dark)
            seams(g, skin, [[(ahead(0.05, 0.13), 0.05), (ahead(top_edge - 0.05, 0.16), top_edge - 0.05)], [(ahead(0.05, 0.45), 0.05), (ahead(y1, 0.42), y1)]] + [[(ahead(y, 0.14), y), (rudder(min(y, y1)), y)] for y in (0.55, 1.10, 1.62, 2.10) if y < top_edge], 0.0015, seam)
            fasteners(g, skin, [(rudder(y) - 0.06, y) for y in (lerp(y0 + 0.06, y1, i / 22) for i in range(23))] + [(ahead(y, 0.17), y) for y in (lerp(0.1, top_edge - 0.1, i / 22) for i in range(23))], 0.0011, line)
        # Outboard: the tail code, the number and a formation light.
        f.lettering(g, "KB", fin.write(*jet.fin_word, -1), 0.92 * at.s, dark, 0.0020)
        f.lettering(g, jet.modex, fin.write(*jet.fin_number, -1), 0.44 * at.s, dark, 0.0020)
        d, y = jet.fin_word
        f.strip(g, fin.on(-1), d - 0.42, y - 0.62, d + 0.22, y - 0.62, 0.013)
        for i in range(jet.fin_tips):  # the pointed fairings behind the tip
            y = top_edge - 0.09 - 0.17 * i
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
        dirt += [(skin, [(line(1.5) + gap, 1.5), (line(5.5) + gap, 5.5)]) for line, gap in ((slat, 0.02), (hinge, -0.04))] + [(skin, [(slat(jet.fold), jet.fold), (hinge(jet.fold), jet.fold)])]
        for a, b in itertools.pairwise(ribs):
            for u, v in ((0.02, 0.32), (0.34, 0.65), (0.67, 0.98)):
                if b - a > 0.3 and dice.random() < 0.3:
                    inside = lambda y, w: (lerp(slat(y), hinge(y), w), y)
                    spots.append((skin, [inside(a + 0.03, u), inside(a + 0.03, v), inside(b - 0.03, v), inside(b - 0.03, u)]))
            if dice.random() < 0.35:
                spots.append((skin, [(hinge(y) + gap, y) for y, gap in ((a, 0.05), (a, 0.62), (b, 0.62), (b, 0.05))]))
        for _ in range(34):
            y = dice.uniform(1.6, 5.4)
            d, chord = sample(wing.rows, y)[:2]
            a = d + chord * dice.uniform(0.03, 0.75)
            streaks.append((skin, [(a, y), (min(a + dice.uniform(0.25, 1.1), d + chord * 0.97), y)]))
    for fin in made.fins:
        for face in (1, -1):
            for _ in range(12):
                y = dice.uniform(0.15, 2.1)
                d, chord = sample(fin.rows, y)[:2]
                a = d + chord * dice.uniform(0.05, 0.6)
                streaks.append((fin.on(face), [(a, y), (a + chord * dice.uniform(0.1, 0.35), y)]))
    for (a, wa), (b, wb) in itertools.pairwise(jet.deck[1:]):
        w = 0.72 * min(wa, wb)
        dirt.append((top, [(a, lerp(-wa, wa, i / 20)) for i in range(21)]))
        for y0, y1 in ((-w, -0.36), (-0.33, 0.33), (0.36, w)):
            if dice.random() < 0.35 and y1 - y0 > 0.2:
                spots.append((top, [(a + 0.05, y0), (b - 0.05, y0), (b - 0.05, y1), (a + 0.05, y1)]))
        for _ in range(9):
            y, d = dice.uniform(-w, w), dice.uniform(a, b)
            streaks.append((top, [(d, y), (d + dice.uniform(0.2, 0.8), y)]))
    for s in (1, -1):  # primer over the engine bays
        k.tile(g, "Primer", top, [(13.60, s * 0.30), (14.35, s * 0.30), (14.35, s * 0.62), (13.60, s * 0.62)], "NavyBare", 0.0007, m=4, step=0.06)
    for surface, outline in spots:
        k.tile(g, "Repainted panel", surface, outline, dice.choice(paints), 0.0005, (0, 0, 1), 3, 0.09)
    for surface, path in dirt:
        seams(g, surface, [path], 0.0130, "NavyStain", 0.0008, 0.08, "Dirt")

    def turn(surface, d, y):
        """1 if a strip drawn along d faces out of the surface as it stands, -1 if its corners go the other way round."""
        p, ahead, up, out = (Vector(surface(*q)) for q in ((d, y, 0), (d + 0.01, y, 0), (d, y + 0.01, 0), (d, y, 0.01)))
        return 1 if (ahead - p).cross(p - up).dot(out - p) > 0 else -1

    for paint in paints:
        pile = k.Pile()
        for surface, ((a, y), (b, _)) in streaks[paints.index(paint)::2]:
            wide, n = dice.uniform(0.012, 0.038), max(3, round((b - a) / 0.14))
            row = [(lerp(a, b, i / n), wide * sin(pi * (i / n) ** 0.6)) for i in range(n + 1)]  # pointed at both ends, so that it fades out
            pile.add([surface(d, y + s * w, 0.0008) for d, w in row for s in (1, -1)], [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1)[::turn(surface, a, y)] for i in range(n)])
        pile.done(g, "Streaks", paint, True, True)


def fa18e(g):
    at, hull, _ = built(g, SUPER)
    for s in (1, -1):
        # Dark panels at the front of the extensions, and a vent where the raised root of each wing begins.
        k.tile(g, "Extension panel", hull.top, [(4.42, s * 0.605), (5.05, s * 0.86), (5.88, s * 1.18), (5.70, s * 0.70), (5.20, s * 0.655)], "NavyDark", 0.0011, m=5, step=0.06)
        small(g, "Root vent", hull.top, [(9.62, s * 0.98), (9.84, s * 1.04), (9.90, s * 1.17), (9.74, s * 1.12)], "JetBlack", 0.0016)
        seams(g, hull.top, [[(8.85, s * 1.17), (9.90, s * 1.17), (12.9, s * 1.12)]], 0.0024, "NavyInk")
        for d in (6.55, 6.85):
            small(g, "Extension slot", hull.below, [(d, s * 1.02), (d + 0.20, s * 1.02), (d + 0.20, s * 1.12), (d, s * 1.12)], "JetBlack", 0.0014, (0, 0, -1))
        k.tile(g, "Engine mark", hull.top, [(15.88, s * 0.475), (16.03, s * 0.56), (16.18, s * 0.475), (16.03, s * 0.39)], "NavyDark", 0.0014, m=3)
    painted(g, at, SUPER)


def fa18c(g):
    at, hull, made = built(g, LEGACY)
    top = hull.top
    for s in (1, -1):
        # The black walkway on each extension, with its pale lines, and the slot beside the body.
        k.tile(g, "Walkway", top, [(4.30, s * 0.625), (4.75, s * 0.775), (5.60, s * 0.835), (7.00, s * 0.930), (8.25, s * 1.000), (8.25, s * 0.665), (6.50, s * 0.665)], "NavyWalk", 0.0011, m=5, step=0.06)
        seams(g, top, [[(d, s * 0.70), (d, s * y)] for d, y in ((5.05, 0.79), (5.95, 0.85), (6.60, 0.89), (7.25, 0.94), (7.75, 0.96))] + [[(6.28 + 0.10 * cos(i * tau / 24), s * (0.77 + 0.062 * sin(i * tau / 24))) for i in range(25)]], 0.0026, "NavyPatch", 0.0018)
        seams(g, top, [[(7.95, s * 0.655), (9.75, s * 0.645)]], 0.0085, "JetBlack", 0.0016)
        # The fence: a plate that stands on the extension and leans outwards.
        with k.placed(g, at.local(8.42, s * 1.035, top(8.42, s * 1.035).z / at.s + 0.30) @ Matrix.Rotation(-s * 0.16, 4, "X")):
            k.plate(g, "Fence", [(0.46, -0.03), (0.26, 0.20), (0.16, 0.245), (-0.40, 0.245), (-0.46, 0.19), (-0.46, -0.05)], 0.018, "NavyGrey")
        # The splitter plate ahead of the intake.
        with k.placed(g, at.local(8.72, s * 0.618, 0)):
            k.plate(g, "Splitter plate", [(0.70, 0.36), (0.62, 0.20), (0.18, -0.46), (0.0, -0.545), (-0.60, -0.54), (-0.60, 0.36)], 0.022, "NavyGrey")
    weathered(g, at, LEGACY, made)
    painted(g, at, LEGACY)


EXHIBITS = {"fa18e": ("FA-18E", fa18e), "fa18c": ("FA-18C", fa18c)}
