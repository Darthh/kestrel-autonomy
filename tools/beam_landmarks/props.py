"""What stands in many places: lamps, signals, signs and poles. Each is built once, round the point on the ground where it stands, and
build_beam_detail.py puts it about. A prop faces +x: the arm of a lamp or a signal reaches to +x, and drivers see a sign's face
when they look towards -x."""
import math

import numpy as np

from .kit import circle

PROPS = {}


def prop(build):
    """Register a prop under the name of the function that builds it."""
    PROPS[build.__name__] = build
    return build


def post(m, x, y, z0, z1, wide, material="steel", top=None, sides=8):
    m.tube([(x, y, z0), (x, y, z1)], [wide, top or wide * 0.6], material, sides)


@prop
def lamp(m):
    """A street lamp: 9 m, its arm over the road."""
    with m.detail(1):
        m.box(-0.22, 0.22, -0.22, 0.22, 0, 0.35, "concrete")
    post(m, 0, 0, 0.0, 8.4, 0.11)
    m.tube([(0, 0, 8.2), (0.5, 0, 8.75), (1.6, 0, 8.95), (2.4, 0, 8.95)], 0.05, "steel", 6)
    m.box(2.0, 2.75, -0.14, 0.14, 8.86, 8.98, "steel", "steel", "lamp")


@prop
def mast(m):
    """A freeway lamp: 12 m, with a long arm."""
    with m.detail(1):
        m.box(-0.3, 0.3, -0.3, 0.3, 0, 0.6, "concrete")
    post(m, 0, 0, 0.0, 11.2, 0.14)
    m.tube([(0, 0, 10.9), (1.2, 0, 11.7), (3.6, 0, 12.0), (4.6, 0, 12.0)], 0.06, "steel", 6)
    m.box(4.2, 5.05, -0.16, 0.16, 11.9, 12.04, "steel", "steel", "lamp")


def head(m, x, y, z, turn=0.0):
    """A signal's three lights in a black shield, which drivers see when they look towards -x."""
    with m.at(x, y, z, turn):
        m.box(-0.06, 0.02, -0.36, 0.36, -0.62, 0.62, "black")
        m.box(0.0, 0.2, -0.17, 0.17, -0.5, 0.5, "signalcase")
        with m.detail(1):
            for up, colour in ((0.33, "redlight"), (0.0, "amberlight"), (-0.33, "greenlight")):
                m.poly([(0.21, 0.12 * math.cos(a), up + 0.12 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 10, endpoint=False)], colour)


def signal(length):
    def build(m):
        """A signal's mast, with its arm out over the lanes to the left of those who come towards it."""
        post(m, 0, 0, 0.0, 6.1, 0.15)
        with m.detail(1):
            m.box(-0.3, 0.3, -0.3, 0.3, 0, 0.25, "concrete")
            m.box(-0.2, 0.2, 0.18, 0.5, 1.3, 2.2, "silver")  # the control box
        # They look towards -x, so their left is to -y.
        m.tube([(0, 0, 5.6), (0, -length * 0.5, 5.9), (0, -length, 6.05)], [0.11, 0.08, 0.05], "steel", 6)
        head(m, 0.18, 0.0, 3.4)
        for k in range(max(1, round(length / 4))):
            head(m, 0.12, -length + 0.4 + 3.5 * k, 5.95)
        with m.detail(1):
            m.box(-0.02, 0.02, -length * 0.45 - 0.9, -length * 0.45 + 0.9, 6.15, 6.6, "signgreen")
            m.tube([(0, 0, 6.0), (0, 0, 8.6)], 0.08, "steel", 6)
            m.tube([(0, 0, 8.5), (1.5, 0, 8.9)], 0.05, "steel", 6)
            m.box(1.3, 1.95, -0.13, 0.13, 8.84, 8.95, "steel", "steel", "lamp")
    return build


for length_ in (5, 8, 11, 14):
    PROPS[f"signal{length_}"] = signal(length_)


@prop
def stop(m):
    """A stop sign: 0.76 m wide, on a post of 2.9 m."""
    m.tube([(0, 0, 0), (0, 0, 2.95)], 0.035, "steel", 5)
    face = circle(0.41, 8, 0, 0, 22.5, 382.5)
    m.poly([(0.05, y, 2.5 + z) for y, z in face], "stopred")
    m.poly([(-0.05, y, 2.5 + z) for y, z in face[::-1]], "silver")
    with m.detail(1):
        for a, b in zip(face, np.roll(face, -1, 0)):
            m.beam((0.055, a[0] * 0.94, 2.5 + a[1] * 0.94), (0.055, b[0] * 0.94, 2.5 + b[1] * 0.94), 0.03, 0.005, "white")
        from .ships import write
        write(m, "STOP", (0.06, -0.29, 2.4), (0, 1, 0), (0, 0, 1), 0.195, "white", 0.01)


@prop
def pole(m):
    """A wooden utility pole of 12 m with two crossarms. The wires run along +x."""
    m.tube([(0, 0, 0), (0, 0, 12)], [0.17, 0.11], "wood", 7)
    for z, half in ((11.4, 1.25), (10.2, 1.0)):
        m.beam((0, -half, z), (0, half, z), 0.12, 0.14, "wood")
        with m.detail(1):
            for y in (-half + 0.1, -half * 0.4, half * 0.4, half - 0.1):
                m.lathe([(0.05, z + 0.07), (0.07, z + 0.18), (0.03, z + 0.26)], "glassgreen", 6, 0, y)
    with m.detail(1):
        m.lathe([(0.24, 8.4), (0.26, 8.5), (0.26, 9.3), (0.1, 9.45)], "steel", 10, 0.42, 0)  # the transformer


@prop
def pylon(m):
    """A steel tower of 34 m for the high-voltage lines, which run along +x."""
    high, foot, waist = 34.0, 3.6, 0.9
    legs = [(f, g) for f in (-1, 1) for g in (-1, 1)]
    at = lambda f, g, z: (f * (foot + (waist - foot) * min(1, z / 22)), g * (foot + (waist - foot) * min(1, z / 22)), z)
    steps = [0, 5, 10, 15, 19, 22, 26, 30, high]
    for f, g in legs:
        for a, b in zip(steps, steps[1:]):
            m.beam(at(f, g, a), at(f, g, b), 0.2, 0.2, "steel")
    with m.detail(1):
        for a, b in zip(steps, steps[1:]):
            for (f, g), (h, i) in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
                m.beam(at(f, g, a), at(h, i, b), 0.1, 0.1, "steel")
                m.beam(at(h, i, a), at(f, g, b), 0.1, 0.1, "steel")
    for z, half in ((22.5, 6.2), (26.5, 7.4), (30.5, 5.6)):
        for side in (-1, 1):
            m.beam((0, side * waist, z), (0, side * half, z), 0.24, 0.2, "steel")
            m.beam((0, side * waist, z + 1.8), (0, side * half, z + 0.1), 0.14, 0.14, "steel")
            m.tube([(0, side * (half - 0.2), z), (0, side * (half - 0.2), z - 2.1)], 0.09, "glassgreen", 6)


@prop
def busstop(m):
    m.tube([(0, 0, 0), (0, 0, 2.9)], 0.04, "steel", 5)
    m.box(-0.02, 0.02, -0.24, 0.24, 2.25, 2.9, "blue")
    with m.detail(1):
        m.box(0.9, 1.3, -0.9, 0.9, 0.42, 0.48, "steel")
        for y in (-0.8, 0.8):
            m.box(1.0, 1.2, y - 0.04, y + 0.04, 0, 0.42, "steel")


@prop
def hydrant(m):
    m.lathe([(0.16, 0), (0.16, 0.08), (0.1, 0.1), (0.1, 0.5), (0.13, 0.52), (0.1, 0.66), (0.03, 0.74)], "yellow", 10)
    m.tube([(0, -0.2, 0.4), (0, 0.2, 0.4)], 0.06, "yellow", 6, True)


# Boats lie round the middle of their waterline, bow to +x, at the lengths in LONG. Each is scaled to the one in the photo.
LONG = {"skiff": 7.0, "cruiser": 11.0, "sloop": 11.5, "yacht": 24.0}


def hull(m, long, half, free, material="white", stern=0.86, deck="teak"):
    """A boat's hull, `free` metres above the water amidships, with its deck."""
    t = np.linspace(0, 1, 7)

    def ring(z, wide, aft, fore):
        side = [(aft, half * wide * stern), *((aft + (fore - aft) * (0.35 + 0.65 * s), max(0.03, half * wide * (1 - s ** 2.3))) for s in t)]
        return np.array([(x, -y, z) for x, y in side] + [(x, y, z) for x, y in side[::-1]])

    rows = [ring(-0.25, 0.7, -long * 0.47, long * 0.40), ring(free * 0.35, 0.94, -long * 0.49, long * 0.46), ring(free, 1.0, -long / 2, long / 2)]
    rows[2][:, 2] += np.clip(rows[2][:, 0] / long, 0, 1) * free * 0.5
    m.loft(rows, material, smooth=True)
    m.poly(rows[2], deck)


@prop
def skiff(m):
    hull(m, 7, 1.2, 0.75, deck="pale")
    m.box(-0.5, 0.7, -0.45, 0.45, 0.75, 1.75, "white")
    with m.detail(1):
        m.box(-3.9, -3.4, -0.3, 0.3, 0.3, 1.5, "black")
        m.box(0.7, 0.76, -0.5, 0.5, 1.4, 2.0, "canopy")
        m.box(-1.0, 1.0, -0.9, 0.9, 2.5, 2.58, "white")
        for x in (-0.9, 0.9):
            for y in (-0.8, 0.8):
                m.tube([(x, y, 0.75), (x, y, 2.5)], 0.03, "steel", 4)


@prop
def cruiser(m):
    hull(m, 11, 1.8, 1.15, deck="pale")
    for x0, x1, wide, z0, z1, material in ((-2.6, 2.8, 1.35, 1.15, 2.0, "white"), (-2.4, 2.3, 1.25, 2.0, 2.55, "canopy"), (-2.8, 2.0, 1.35, 2.55, 2.7, "white")):
        m.box(x0, x1, -wide, wide, z0, z1, material)
    with m.detail(1):
        m.box(-1.6, -0.2, -0.8, 0.8, 2.7, 3.4, "white")
        m.box(-2.2, 0.0, -1.1, 1.1, 4.5, 4.6, "navyblue")
        for x in (-2.0, -0.2):
            for y in (-1.0, 1.0):
                m.tube([(x, y, 2.7), (x, y, 4.5)], 0.03, "steel", 4)
        m.rail([(1.5, -1.55, 1.3), (4.2, -0.8, 1.55), (5.3, 0, 1.7), (4.2, 0.8, 1.55), (1.5, 1.55, 1.3)], 0.6, "steel", 1.5, 1)


@prop
def sloop(m):
    """A yacht with one mast, its sails furled."""
    hull(m, 11.5, 1.75, 1.0)
    m.box(-0.8, 2.8, -0.85, 0.85, 1.0, 1.55, "white")
    m.tube([(1.1, 0, 1.0), (1.1, 0, 15.2)], [0.09, 0.06], "silver", 6)
    m.tube([(1.0, 0, 2.3), (-3.6, 0, 2.2)], 0.16, "navyblue", 6)
    with m.detail(1):
        for a, b in (((5.6, 0, 1.6), (1.1, 0, 14.6)), ((-5.6, 0, 1.0), (1.1, 0, 15.1)), ((1.0, -1.65, 1.1), (1.1, 0, 14.4)), ((1.0, 1.65, 1.1), (1.1, 0, 14.4))):
            m.beam(a, b, 0.025, 0.025, "steel")
        m.beam((1.05, -1.0, 8.2), (1.05, 1.0, 8.2), 0.05, 0.05, "silver")
        m.box(-0.4, 2.4, -0.87, 0.87, 1.2, 1.42, "canopy")
        m.box(-4.4, -4.3, -0.5, 0.5, 1.0, 2.0, "steel")


@prop
def yacht(m):
    hull(m, 24, 3.0, 2.1)
    for x0, x1, wide, z0, z1, material in ((-7.5, 6.5, 2.4, 2.1, 3.2, "white"), (-7.3, 5.9, 2.3, 3.2, 4.2, "canopy"), (-9.5, 5.2, 2.6, 4.2, 4.45, "white"),
                                           (-4.0, 3.2, 1.9, 4.45, 5.0, "white"), (-3.9, 2.8, 1.8, 5.0, 5.8, "canopy"), (-5.8, 2.2, 2.1, 5.8, 6.0, "white")):
        m.box(x0, x1, -wide, wide, z0, z1, material)
    with m.detail(1):
        m.tube([(-2.0, 0, 6.0), (-2.8, 0, 8.6)], 0.12, "white", 6)
        m.lathe([(0.5, 6.4), (0.6, 6.8), (0.1, 7.2)], "white", 10, -1.0, 0)
        m.rail([(6, -2.6, 2.4), (9.6, -1.4, 2.9), (11.6, 0, 3.1), (9.6, 1.4, 2.9), (6, 2.6, 2.4)], 0.9, "steel", 1.8, 2)


@prop
def semi(m):
    """A tractor and its trailer, 21 m, driving to +x."""
    m.box(-10.4, 5.6, -1.27, 1.27, 1.15, 4.1, "white")
    m.box(6.3, 8.7, -1.2, 1.2, 0.9, 3.5, "navyblue")
    m.box(8.7, 10.4, -0.95, 0.95, 0.6, 2.0, "navyblue")
    m.box(-10.2, 10.0, -0.5, 0.5, 0.7, 1.1, "black")
    for x in (-9.3, -8.0, 4.2, 5.5, 9.4):
        for y in (-1.05, 1.05):
            with m.at(x, y, 0.5):
                ring = circle(0.5, 10)
                m.faces([[(a[0], -0.15, a[1]), (b[0], -0.15, b[1]), (b[0], 0.15, b[1]), (a[0], 0.15, a[1])] for a, b in zip(ring, np.roll(ring, -1, 0))], "black")
                for side in (-1, 1):
                    m.poly([(p[0], side * 0.15, p[1]) for p in ring[::side]], "dark")
    with m.detail(1):
        m.box(8.68, 8.74, -1.0, 1.0, 2.1, 3.1, "canopy")
        m.box(10.4, 10.45, -0.8, 0.8, 0.8, 1.7, "silver")
        m.box(-10.45, -10.4, -1.2, 1.2, 1.2, 4.0, "silver")
        for y in (-1.1, 1.1):
            m.tube([(6.1, y, 1.0), (6.1, y, 4.2)], 0.09, "silver", 6)
