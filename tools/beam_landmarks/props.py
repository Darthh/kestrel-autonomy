"""What stands in many places: lamps, signals, signs and poles. Each is built once, round the point on the ground where it stands, and
build_beam_detail.py puts it about. A prop faces +x: the arm of a lamp or a signal reaches to +x, and drivers see a sign's face
when they look towards -x."""
import math

import numpy as np

from .kit import LATTICE, MATERIALS, PAINT, PLANKS, circle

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


# What Florida Sim's towns are dressed with (tools/beam_dress.py). What hangs on a wall has its back at x = 0 and looks to +x.
MATERIALS.update({
    "ironwork": (38, 40, 43, LATTICE, 0.2, 0.17), "greenleaf": (52, 92, 76, PLANKS, 0.09), "blueleaf": (58, 92, 128, PLANKS, 0.09), "plaster": (214, 204, 180, PAINT), "tin": (178, 184, 186, PLANKS, 0.4),
    "tankblue": (74, 118, 160, PAINT), "bush": (62, 88, 44, PAINT), "bushdark": (44, 70, 36, PAINT), "wash": (214, 216, 220, PAINT), "washred": (186, 84, 74, PAINT), "washblue": (92, 128, 176, PAINT),
})


def balcony(leaf):
    def build(m):
        """A slab with iron railings before a tall door and its shutters, 2.6 m wide."""
        m.box(0, 0.95, -1.3, 1.3, -0.16, 0, "plaster")
        m.box(0, 0.05, -0.78, 0.78, 0, 3.02, "plaster")
        for side in (-1, 1):
            m.box(0.04, 0.1, min(side * 0.6, 0.02 * side), max(side * 0.6, 0.02 * side), 0.04, 2.86, leaf)
        rail = [(0.02, -1.25), (0.9, -1.25), (0.9, 1.25), (0.02, 1.25)]
        for (x0, y0), (x1, y1) in zip(rail, rail[1:]):
            m.faces([[(x0, y0, 0.06), (x1, y1, 0.06), (x1, y1, 0.98), (x0, y0, 0.98)]], "ironwork", along=0)
            with m.detail(1):
                for z in (0.06, 0.98):
                    m.beam((x0, y0, z), (x1, y1, z), 0.05, 0.04, "iron")
        with m.detail(1):
            for y in (-0.95, 0.95):
                m.prism([(0, y - 0.07), (0.6, y - 0.07), (0.6, y + 0.07), (0, y + 0.07)], -0.4, -0.16, "plaster")
            m.box(0, 0.16, -0.92, 0.92, 3.02, 3.16, "plaster")
            m.lathe([(0.14, 0.0), (0.2, 0.3), (0.05, 0.32)], "terracotta", 7, 0.66, 1.0)
            m.lathe([(0.05, 0.32), (0.26, 0.5), (0.05, 0.72)], "bush", 6, 0.66, 1.0)
    return build


PROPS["balcony"], PROPS["balcony2"] = balcony("greenleaf"), balcony("blueleaf")


@prop
def arcade(m):
    """One bay, 3.4 m, of the covered walks before Havana's houses."""
    m.box(2.45, 2.9, -0.24, 0.24, 0, 3.3, "plaster")
    m.box(0, 3.0, -1.7, 1.7, 3.9, 4.2, "plaster")
    m.box(2.5, 2.86, -1.7, 1.7, 3.55, 3.9, "plaster")
    with m.detail(1):
        m.box(2.38, 2.97, -0.32, 0.32, 0, 0.35, "stone")
        m.box(2.38, 2.97, -0.32, 0.32, 3.1, 3.3, "stone")
        m.box(2.95, 3.12, -1.7, 1.7, 4.04, 4.2, "stone")
        for f in (-1, 1):  # the haunches of the arches on both sides of the pillar
            for k in range(4):
                y0, y1 = sorted((f * (0.24 + 0.36 * k), f * (0.24 + 0.36 * (k + 1))))
                m.box(2.52, 2.84, y0, y1, 3.55 - 0.5 * (1 - (k + 1) / 5) ** 2, 3.56, "plaster")
        for y in np.linspace(-1.55, 1.55, 9):
            m.box(2.7, 2.82, y - 0.06, y + 0.06, 4.2, 4.85, "plaster")
        m.box(2.64, 2.88, -1.7, 1.7, 4.85, 4.97, "plaster")


def awning(colour):
    def build(m):
        """A striped shop awning, 3 m wide."""
        for k in range(8):
            y0, y1 = -1.5 + 0.375 * k, -1.5 + 0.375 * (k + 1)
            m.faces([[(1.35, y0, 2.35), (1.35, y1, 2.35), (0.0, y1, 3.0), (0.0, y0, 3.0)], [(1.35, y0, 2.12), (1.35, y1, 2.12), (1.35, y1, 2.35), (1.35, y0, 2.35)]], "awningwhite" if k % 2 else colour)
        with m.detail(1):
            for y in (-1.45, 1.45):
                m.beam((0, y, 2.35), (1.33, y, 2.35), 0.04, 0.04, "steel")
    return build


PROPS["awning"], PROPS["awning2"] = awning("red"), awning("green")


@prop
def watertank(m):
    """A plastic tank on blocks, as on most of Havana's roofs."""
    for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
        m.box(x - 0.14, x + 0.14, y - 0.14, y + 0.14, 0, 0.7, "concrete")
    m.box(-0.8, 0.8, -0.8, 0.8, 0.7, 0.82, "concrete")
    m.lathe([(0.72, 0.82), (0.74, 1.95), (0.55, 2.2), (0.24, 2.28)], "tankblue", 12)
    m.lathe([(0.26, 2.26), (0.26, 2.38), (0.02, 2.4)], "dark", 8)
    with m.detail(1):
        for z in (1.15, 1.5, 1.8):
            m.lathe([(0.75, z - 0.03), (0.77, z), (0.75, z + 0.03)], "tankblue", 12)
        m.tube([(0.7, 0.2, 1.0), (1.1, 0.2, 1.0), (1.1, 0.2, 0.05), (2.4, 0.2, 0.05)], 0.03, "white", 5)


@prop
def cistern(m):
    """A tank of concrete, stained by the damp."""
    m.box(-1.2, 1.2, -0.9, 0.9, 0, 1.5, "plaster", "concrete")
    with m.detail(1):
        m.box(-0.35, 0.35, -0.35, 0.35, 1.5, 1.6, "rust")
        m.tube([(1.22, 0.5, 1.2), (1.35, 0.5, 1.2), (1.35, 0.5, 0.05), (2.5, 0.5, 0.05)], 0.03, "rust", 5)


@prop
def stairhut(m):
    """The little house over the stairs to a flat roof."""
    m.box(-1.7, 1.7, -1.3, 1.3, 0, 2.45, "plaster", "gravel")
    m.box(-1.9, 1.9, -1.5, 1.5, 2.45, 2.62, "concrete", "gravel")
    with m.detail(1):
        m.box(1.68, 1.74, -0.45, 0.45, 0.05, 2.05, "blueleaf")
        m.box(-0.4, 0.4, 1.28, 1.34, 1.2, 1.9, "louvre")
        m.tube([(-1.5, -1.1, 2.6), (-1.5, -1.1, 5.0)], 0.03, "steel", 4)
        for z, half in ((4.9, 0.5), (4.6, 0.65), (4.3, 0.8)):  # an aerial
            m.beam((-1.5, -1.1 - half, z), (-1.5, -1.1 + half, z), 0.025, 0.025, "steel")


@prop
def laundry(m):
    """Washing on a line between two posts, 5 m."""
    for y in (-2.5, 2.5):
        m.tube([(0, y, 0), (0, y, 2.1)], 0.04, "rust", 5)
    for k, (y, wide, high, cloth) in enumerate(((-2.0, 0.9, 1.3, "wash"), (-1.0, 0.6, 0.7, "washred"), (-0.2, 0.7, 0.8, "washblue"), (0.7, 0.9, 1.4, "wash"), (1.7, 0.6, 0.9, "washblue"))):
        out = 0.08 + 0.05 * (k % 3)
        m.faces([[(out, y - wide / 2, 2.02 - high), (out, y + wide / 2, 2.02 - high), (0, y + wide / 2, 2.02), (0, y - wide / 2, 2.02)]], cloth)
    with m.detail(1):
        m.beam((0, -2.5, 2.03), (0, 2.5, 2.03), 0.015, 0.015, "black")


@prop
def rooftop(m):
    """An air conditioner on the flat roof of a shop, 2.6 m long, with its duct."""
    m.box(-1.3, 1.3, -0.85, 0.85, 0.2, 1.45, "tankwhite", "silver")
    m.box(-1.2, 1.2, -0.75, 0.75, 0, 0.2, "dark")
    with m.detail(1):
        m.lathe([(0.55, 1.45), (0.55, 1.6), (0.48, 1.6), (0.46, 1.5), (0.02, 1.5)], "dark", 12, 0.6, 0)
        for f in (-1, 1):
            y0, y1 = sorted((f * 0.85, f * 0.87))
            m.box(0.15, 1.15, y0, y1, 0.4, 1.3, "louvre")
        m.box(-2.2, -1.3, -0.3, 0.3, 0.25, 0.8, "silver")
        m.box(-2.5, -1.9, -0.3, 0.3, 0, 0.8, "silver")


@prop
def condenser(m):
    """The outside half of a house's air conditioner."""
    m.box(-0.5, 0.5, -0.5, 0.5, 0, 0.08, "concrete")
    m.box(-0.4, 0.4, -0.4, 0.4, 0.08, 0.9, "louvre", "dark")
    with m.detail(1):
        m.lathe([(0.34, 0.9), (0.34, 0.94), (0.02, 0.96)], "steel", 10)


@prop
def windowunit(m):
    """An air conditioner that hangs out of a wall, 1.5 m above the floor where it is put."""
    m.box(0, 0.45, -0.33, 0.33, 1.5, 1.92, "tankwhite", "pale")
    with m.detail(1):
        m.box(0.45, 0.46, -0.28, 0.28, 1.55, 1.87, "louvre")
        for y in (-0.25, 0.25):
            m.beam((0, y, 1.25), (0.4, y, 1.5), 0.04, 0.04, "rust")


@prop
def porch(m):
    """A wooden porch, 5 m wide, below a tin roof."""
    m.box(0, 2.2, -2.5, 2.5, 0.1, 0.45, "wood", "pale")
    m.faces([[(2.5, -2.7, 2.75), (2.5, 2.7, 2.75), (0, 2.7, 3.35), (0, -2.7, 3.35)]], "tin")
    m.faces([[(2.5, 2.7, 2.72), (2.5, -2.7, 2.72), (0, -2.7, 3.32), (0, 2.7, 3.32)]], "white")
    m.box(2.42, 2.5, -2.7, 2.7, 2.55, 2.74, "white")
    for y in (-2.4, -0.8, 0.8, 2.4):
        m.box(2.0, 2.14, y - 0.07, y + 0.07, 0.45, 2.8, "white")
    with m.detail(1):
        for a, b in (((2.07, -2.4), (2.07, -0.8)), ((2.07, 0.8), (2.07, 2.4)), ((0.05, -2.4), (2.07, -2.4)), ((0.05, 2.4), (2.07, 2.4))):
            for z in (0.6, 1.3):
                m.beam((*a, z), (*b, z), 0.07, 0.06, "white")
            n = round(math.dist(a, b) / 0.2)
            for k in range(1, n):
                p = np.array(a) + (np.array(b) - a) * k / n
                m.beam((*p, 0.6), (*p, 1.3), 0.035, 0.035, "white")
        for k in range(2):
            m.box(2.2 + 0.3 * k, 2.5 + 0.3 * k, -0.7, 0.7, 0, 0.3 - 0.15 * k, "pale")
        m.box(0.0, 0.06, -0.5, 0.5, 0.45, 2.5, "greenleaf")
        for y in (-1.7, 1.6):  # two chairs
            m.box(0.5, 1.0, y - 0.28, y + 0.28, 0.82, 0.88, "white")
            m.box(0.45, 0.52, y - 0.28, y + 0.28, 0.45, 1.45, "white")
            m.box(0.94, 1.0, y - 0.28, y + 0.28, 0.45, 0.82, "white")


@prop
def picket(m):
    """2.4 m of picket fence along y."""
    for z in (0.3, 0.75):
        m.box(-0.03, 0.0, -1.2, 1.2, z - 0.04, z + 0.04, "white")
    for y in np.linspace(-1.12, 1.12, 13):
        m.box(0, 0.025, y - 0.045, y + 0.045, 0.06, 0.98, "white")
    m.box(-0.06, 0.06, 1.14, 1.26, 0, 1.12, "white")


@prop
def mailbox(m):
    m.box(-0.05, 0.05, -0.05, 0.05, 0, 1.05, "wood")
    m.box(-0.25, 0.27, -0.09, 0.09, 1.05, 1.24, "dark")
    with m.detail(1):
        m.box(-0.02, 0.04, 0.09, 0.11, 1.12, 1.36, "red")


@prop
def wheeliebin(m):
    """A bin for the kerb, 1.1 m."""
    m.loft([[(-0.24, -0.22, 0.06), (0.24, -0.22, 0.06), (0.24, 0.22, 0.06), (-0.24, 0.22, 0.06)], [(-0.32, -0.29, 1.0), (0.32, -0.29, 1.0), (0.32, 0.29, 1.0), (-0.32, 0.29, 1.0)]], "cranegreen")
    m.box(-0.36, 0.34, -0.31, 0.31, 1.0, 1.08, "dark")
    with m.detail(1):
        m.tube([(-0.26, -0.3, 0.12), (-0.26, 0.3, 0.12)], 0.12, "black", 8, True)


@prop
def dumpster(m):
    m.box(-0.8, 0.8, -1.0, 1.0, 0.12, 1.25, "cranegreen")
    m.faces([[(0.85, -1.05, 1.2), (0.85, 1.05, 1.2), (-0.85, 1.05, 1.5), (-0.85, -1.05, 1.5)]], "dark")
    with m.detail(1):
        for y in (-0.7, 0.0, 0.7):
            m.box(0.8, 0.86, y - 0.05, y + 0.05, 0.15, 1.2, "cranegreen")


@prop
def seat(m):
    """A bench by the street, looking to +x."""
    m.box(-0.25, 0.25, -0.9, 0.9, 0.4, 0.46, "wood")
    m.box(-0.3, -0.24, -0.9, 0.9, 0.55, 0.9, "wood")
    with m.detail(1):
        for y in (-0.7, 0.7):
            m.box(-0.28, 0.22, y - 0.04, y + 0.04, 0, 0.4, "iron")
            m.box(-0.3, -0.25, y - 0.04, y + 0.04, 0.4, 0.9, "iron")


def shrub(leaves, flowers=0):
    def build(m):
        """A bush of 1.3 m."""
        rng = np.random.default_rng(len(leaves))
        for k, (x, y, r, high) in enumerate(((0, 0, 0.75, 1.3), (0.55, 0.35, 0.5, 0.9), (-0.45, 0.5, 0.45, 0.8), (0.1, -0.6, 0.5, 1.0))):
            rows = []
            for z, wide in ((0.0, 0.7), (0.35, 1.0), (0.72, 0.8), (1.0, 0.15)):
                push = rng.uniform(0.8, 1.2, 7)
                rows.append([(x + r * wide * f * math.cos(math.tau * i / 7 + k), y + r * wide * f * math.sin(math.tau * i / 7 + k), high * z) for i, f in enumerate(push)])
            m.loft(rows, leaves, smooth=True)
            m.poly(rows[-1], leaves)
        for _ in range(flowers):
            a, up, r = rng.uniform(0, math.tau), rng.uniform(0.35, 1.15), rng.uniform(0.07, 0.13)
            out = 0.8 * math.sqrt(max(0.05, 1 - (up / 1.35) ** 2))
            m.lathe([(0.01, up - r), (r, up), (0.01, up + r)], "flowerpink", 5, out * math.cos(a), out * math.sin(a))
    return build


PROPS["shrub"], PROPS["shrub2"], PROPS["flowers"] = shrub("bush"), shrub("bushdark"), shrub("bush", 22)


@prop
def gardenwall(m):
    """3 m of the wall round a villa along y, looking to +x, with a pier and its cap."""
    m.box(-0.12, 0.12, -1.5, 1.5, 0, 1.9, "stucco")
    m.box(-0.18, 0.18, -1.5, 1.5, 1.9, 2.02, "pale")
    m.box(-0.2, 0.2, 1.25, 1.65, 0, 2.3, "stucco2")
    m.box(-0.27, 0.27, 1.18, 1.72, 2.3, 2.42, "pale")
    with m.detail(1):
        for y in (-0.95, 0.0):  # panels of pierced stone
            m.box(0.12, 0.15, y - 0.36, y + 0.36, 0.55, 1.6, "stucco2")
            for k in range(3):
                m.box(0.14, 0.17, y - 0.3 + 0.24 * k, y - 0.18 + 0.24 * k, 0.65, 1.5, "dark")


@prop
def gateway(m):
    """The gate of a villa, 4.4 m wide, looking to +x: two piers, a beam over them and leaves of metal."""
    for y in (-2.0, 2.0):
        m.box(-0.28, 0.28, y - 0.28, y + 0.28, 0, 2.9, "stucco")
        m.box(-0.36, 0.36, y - 0.36, y + 0.36, 2.9, 3.05, "pale")
        with m.detail(1):
            m.lathe([(0.01, 3.05), (0.16, 3.2), (0.01, 3.4)], "lamp", 6, 0, y)
    m.box(-0.05, 0.05, -1.72, 1.72, 0.06, 2.3, "bronze")
    with m.detail(1):
        for y in np.linspace(-1.5, 1.5, 9):
            m.box(0.05, 0.09, y - 0.04, y + 0.04, 0.2, 2.2, "gold")


@prop
def carshade(m):
    """A shade of stretched cloth over a car, 5.5 m deep to +x."""
    for y in (-1.5, 1.5):
        m.beam((-2.4, y, 0), (-2.4, y, 2.6), 0.1, 0.1, "silver")
        m.beam((-2.4, y, 2.6), (2.5, y, 2.35), 0.08, 0.08, "silver")
    rows = [[(-2.5 + 1.25 * k, y, 2.66 - 0.06 * k + 0.35 * math.cos(math.pi * y / 3.4) * (1 - 0.12 * k)) for y in np.linspace(-1.7, 1.7, 7)] for k in range(5)]
    m.loft(rows, "sail", True, closed=False)
    m.loft([row[::-1] for row in rows], "sail", True, closed=False)


@prop
def dish(m):
    """A satellite dish on a roof, tilted to the sky."""
    m.beam((0, 0, 0), (0, 0, 0.8), 0.07, 0.07, "steel")
    tip = np.array([0.72, 0, 0.69])
    side, up = np.array([0, 1, 0]), np.array([-0.69, 0, 0.72])
    at = lambda r, a: tuple(np.array([0.05, 0, 0.95]) + tip * (0.28 * r * r) + (side * math.cos(a) + up * math.sin(a)) * r * 0.62)
    rings = [[at(r, math.tau * k / 10) for k in range(10)] for r in (0.02, 0.6, 1.0)]
    m.loft(rings, "pale", True)
    m.loft([ring[::-1] for ring in rings], "pale", True)
    m.beam(tuple(np.array([0.05, 0, 0.95])), tuple(np.array([0.05, 0, 0.95]) + tip * 0.62), 0.03, 0.03, "steel")
