"""What stands round the ships and aircraft on San Diego County's bases: hangars and sunshades, tanks and towers, piers and
cranes, and the vehicles, containers and yellow gear between them. Each vehicle is built round the point below its middle, front to +x."""
import math

import numpy as np
import shapely

from . import kit
from .civic import rect
from .kit import ccw, circle, shrink
from .ships import write

kit.MATERIALS.update({
    "shed": (204, 204, 198, kit.PAINT), "shedtan": (204, 188, 158, kit.PAINT), "door": (184, 188, 188, kit.PAINT), "doortan": (190, 174, 146, kit.PAINT),
    "trim": (112, 117, 120, kit.PAINT), "office": (184, 178, 164, kit.WINDOWS, 3.6, 3.6, 0.6, 0.42), "tankwhite": (182, 184, 180, kit.PAINT),
    "olive": (70, 76, 56, kit.PAINT), "canvas": (88, 90, 66, kit.FABRIC), "desert": (162, 144, 112, kit.PAINT), "boxgreen": (74, 112, 92, kit.PAINT), "boxblue": (50, 82, 124, kit.PAINT),
    "boxred": (134, 58, 46, kit.PAINT), "boxtan": (172, 154, 120, kit.PAINT), "boxgrey": (140, 144, 146, kit.PAINT), "craneyellow": (206, 158, 34, kit.PAINT), "cranegreen": (46, 104, 84, kit.PAINT),
    "rubber": (36, 36, 38, kit.PAINT), "pile": (128, 120, 106, kit.PAINT), "gearyellow": (196, 160, 44, kit.PAINT), "vanwhite": (176, 178, 178, kit.GLOSS), "boom": (178, 78, 40, kit.PAINT), "chain": (150, 154, 156, kit.LATTICE, 0.6, 0.16),
    "bund": (164, 160, 150, kit.PAINT), "openblack": (20, 21, 23, kit.PAINT), "skylight": (150, 162, 168, kit.GLOSS), "awningwhite": (188, 188, 184, kit.FABRIC),
})


def tyres(s, xs, half, r=0.45, wide=0.3):
    with s.detail(2):
        for x in xs:
            for f in (-1, 1):
                s.tube([(x, f * half - wide / 2, r), (x, f * half + wide / 2, r)], r, "rubber", 6, True)


def container(colour):
    def build(s):
        s.box(-3.05, 3.05, -1.22, 1.22, 0, 2.6, colour)
        with s.detail(2):
            for y in (-0.7, -0.25, 0.25, 0.7):
                s.beam((3.08, y, 0.2), (3.08, y, 2.4), 0.05, 0.05, "steel")
    return build


def office(s):
    """A white site trailer, 12 m."""
    s.box(-6, 6, -1.5, 1.5, 0.5, 3.4, "vanwhite")
    with s.detail(1):
        for x in (-4.4, -1.4, 3.2):
            s.box(x, x + 1.4, -1.54, 1.54, 1.7, 2.7, "pane")
        s.box(0.8, 1.7, -1.54, 1.54, 0.6, 2.7, "trim")
        s.box(-5.6, 5.6, -1.2, 1.2, 0, 0.5, "dark")


def pickup(colour="vanwhite"):
    def build(s):
        s.box(-2.7, 2.7, -0.95, 0.95, 0.45, 1.05, colour)
        s.box(-0.5, 1.4, -0.86, 0.86, 1.05, 1.8, "pane", colour)
        with s.detail(2):
            s.box(-2.6, -0.6, -0.8, 0.8, 1.05, 1.08, "dark")
        tyres(s, (-1.7, 1.75), 0.86, 0.38, 0.24)
    return build


def van(s):
    s.box(-2.8, 2.0, -1.0, 1.0, 0.4, 2.3, "vanwhite")
    s.box(2.0, 2.8, -0.95, 0.95, 0.4, 1.2, "vanwhite")
    with s.detail(1):
        s.faces([[(2.02, -0.9, 1.3), (2.02, 0.9, 1.3), (1.95, 0.85, 2.1), (1.95, -0.85, 2.1)]], "pane")
        s.box(0.9, 1.8, -1.02, 1.02, 1.35, 2.05, "pane")
    tyres(s, (-1.8, 1.8), 0.9, 0.36, 0.24)


def humvee(colour="desert"):
    def build(s):
        s.box(-2.3, 2.3, -1.05, 1.05, 0.55, 1.2, colour)
        s.box(-1.9, 0.6, -0.98, 0.98, 1.2, 1.85, colour)
        with s.detail(1):
            s.box(-0.9, 0.35, -1.0, 1.0, 1.3, 1.72, "pane")
            s.faces([[(0.63, -0.85, 1.25), (0.63, 0.85, 1.25), (0.61, 0.85, 1.75), (0.61, -0.85, 1.75)]], "pane")
        tyres(s, (-1.6, 1.65), 0.92, 0.46, 0.3)
    return build


def seventon(colour="olive", cover=True):
    """The Marines' seven-ton truck."""
    def build(s):
        s.box(-4.0, 1.4, -1.2, 1.2, 1.1, 1.5, colour)
        s.box(1.5, 3.3, -1.2, 1.2, 1.0, 2.75, colour)
        s.box(3.3, 4.1, -1.0, 1.0, 1.0, 1.9, colour)
        if cover:
            arch = [(-1.2, 1.5), (1.2, 1.5), (1.2, 2.9), (0.7, 3.3), (-0.7, 3.3), (-1.2, 2.9)]
            s.loft([[(-4.0, y, z) for y, z in arch], [(1.3, y, z) for y, z in arch]], "canvas")
            s.poly([(-4.0, y, z) for y, z in arch], "canvas")
        else:
            s.box(-4.0, 1.4, -1.2, -1.1, 1.5, 2.1, colour)
            s.box(-4.0, 1.4, 1.1, 1.2, 1.5, 2.1, colour)
        with s.detail(1):
            s.box(1.9, 3.34, -1.22, 1.22, 1.95, 2.55, "pane")
            s.box(-3.6, 3.6, -0.5, 0.5, 0.6, 1.1, "dark")
        tyres(s, (-3.0, -1.6, 2.7), 1.0, 0.6, 0.4)
    return build


def refueller(s):
    """A jet-fuel truck."""
    s.box(-5.0, 2.4, -1.1, 1.1, 0.8, 1.15, "dark")
    ring = lambda x: np.column_stack([np.full(10, x), 1.25 * np.cos(E10), 2.05 + 0.92 * np.sin(E10)])
    s.loft([ring(-5.2), ring(2.2)], "vanwhite", smooth=True)
    s.poly(ring(-5.2), "vanwhite")
    s.poly(ring(2.2), "vanwhite")
    s.box(2.7, 4.6, -1.2, 1.2, 0.8, 2.8, "vanwhite")
    with s.detail(1):
        s.box(3.5, 4.64, -1.22, 1.22, 1.8, 2.55, "pane")
        s.box(-5.0, 2.0, -0.35, 0.35, 2.9, 3.05, "trim")
    tyres(s, (-4.2, -3.0, 3.6), 1.0, 0.52, 0.4)


E10 = np.linspace(0, 2 * math.pi, 10, endpoint=False)


def fireengine(colour="olive"):
    """A P-19 crash truck, with its water gun on the roof."""
    def build(s):
        s.box(-4.3, 2.0, -1.25, 1.25, 0.8, 2.9, colour)
        s.box(2.0, 4.3, -1.25, 1.25, 0.8, 3.1, colour)
        with s.detail(1):
            s.box(2.8, 4.34, -1.27, 1.27, 1.8, 2.8, "pane")
            for x in (-3.8, -2.2, -0.6):
                s.box(x, x + 1.3, -1.28, 1.28, 1.2, 2.5, "trim")
            s.beam((2.4, 0, 3.3), (4.6, 0, 3.5), 0.2, 0.2, "red")
            s.box(1.4, 2.4, -0.9, 0.9, 3.1, 3.3, "redlight")
        tyres(s, (-2.6, 3.1), 1.05, 0.65, 0.42)
    return build


def tow(s):
    """An aircraft tug."""
    s.box(-2.1, 2.1, -1.0, 1.0, 0.35, 1.05, "gearyellow")
    s.box(-0.4, 0.9, -0.85, 0.85, 1.05, 1.85, "pane", "gearyellow")
    tyres(s, (-1.4, 1.4), 0.9, 0.42, 0.3)


def generator(s):
    """A ground power cart."""
    s.box(-1.4, 1.4, -0.8, 0.8, 0.45, 1.7, "gearyellow")
    with s.detail(1):
        s.box(-1.0, 0.4, -0.82, 0.82, 0.8, 1.4, "dark")
        s.beam((1.4, 0, 0.6), (2.5, 0, 0.4), 0.08, 0.08, "dark")
    tyres(s, (-0.9, 0.9), 0.75, 0.32, 0.2)


def stand(s):
    """A yellow maintenance stand with stairs."""
    s.box(-0.9, 0.9, -0.7, 0.7, 2.3, 2.42, "gearyellow")
    for x in (-0.85, 0.85):
        s.beam((x, -0.65, 0.2), (-x, -0.65, 2.3), 0.09, 0.09, "gearyellow")
        s.beam((x, 0.65, 0.2), (-x, 0.65, 2.3), 0.09, 0.09, "gearyellow")
    s.beam((0.9, 0, 2.3), (2.5, 0, 0.1), 0.7, 0.08, "gearyellow")
    s.rail([(-0.9, -0.7, 2.4), (0.9, -0.7, 2.4), (0.9, 0.7, 2.4), (-0.9, 0.7, 2.4)], 1.0, "gearyellow", 1.8, 2)


def floodcart(s):
    s.box(-1.0, 1.0, -0.6, 0.6, 0.4, 1.3, "vanwhite")
    s.beam((-0.4, 0, 1.3), (-0.4, 0, 5.2), 0.12, 0.12, "steel")
    s.box(-0.6, -0.2, -0.9, 0.9, 4.8, 5.4, "steel")
    with s.detail(1):
        s.faces([[(-0.19, -0.8, 4.9), (-0.19, 0.8, 4.9), (-0.19, 0.8, 5.3), (-0.19, -0.8, 5.3)]], "lamp")


def forklift(s):
    s.box(-1.4, 0.8, -0.6, 0.6, 0.35, 1.2, "gearyellow")
    s.box(-0.9, 0.5, -0.55, 0.55, 2.05, 2.15, "dark")
    for x, y in ((-0.85, -0.5), (-0.85, 0.5), (0.45, -0.5), (0.45, 0.5)):
        s.beam((x, y, 1.2), (x, y, 2.1), 0.07, 0.07, "dark")
    for y in (-0.4, 0.4):
        s.beam((0.95, y, 0.1), (0.95, y, 2.7), 0.12, 0.12, "dark")
        s.beam((0.95, y, 0.2), (2.1, y, 0.2), 0.12, 0.06, "dark")
    tyres(s, (-1.0, 0.5), 0.55, 0.33, 0.22)


def crane(reach=30.0, up=58.0, colour="craneyellow"):
    """A mobile crane with its boom up over the side of a ship."""
    def build(s):
        s.box(-6.0, 6.2, -1.4, 1.4, 0.9, 1.7, colour)
        s.box(4.2, 6.2, -1.4, 0.2, 1.7, 2.9, colour)
        s.box(-4.6, 0.6, -1.35, 1.35, 1.9, 3.4, colour)
        s.box(-6.2, -4.6, -1.35, 1.35, 1.9, 3.2, "dark")
        a = math.radians(up)
        foot, top = np.array([-2.6, 0.4, 3.2]), np.array([-2.6 + reach * math.cos(a), 0.4, 3.2 + reach * math.sin(a)])
        for t0, t1, w in ((0, 0.4, 1.0), (0.38, 0.72, 0.78), (0.7, 1.0, 0.58)):
            s.beam(foot + (top - foot) * t0, foot + (top - foot) * t1, w, w * 1.2, colour)
        with s.detail(1):
            s.box(-1.2, 0.8, 1.0, 1.9, 2.0, 3.6, "pane")
            s.beam(foot + (4, 0, -0.6), foot + (top - foot) * 0.3, 0.4, 0.4, "steel")
            s.tube([top, top - (0, 0, reach * 0.55)], 0.05, "black", 4)
            s.box(top[0] - 0.3, top[0] + 0.3, top[1] - 0.3, top[1] + 0.3, top[2] - reach * 0.55 - 0.9, top[2] - reach * 0.55, "red")
            for x in (-5.0, 4.6):
                s.box(x - 0.2, x + 0.2, -3.2, 3.2, 0.5, 0.8, "dark")
                for y in (-3.2, 3.2):
                    s.box(x - 0.45, x + 0.45, y - 0.45, y + 0.45, 0, 0.5, "dark")
        tyres(s, (-4.0, -2.6, 2.4, 3.8), 1.2, 0.65, 0.5)
    return build


def bus(s):
    s.box(-5.6, 5.6, -1.25, 1.25, 0.4, 3.1, "vanwhite")
    with s.detail(1):
        s.box(-5.2, 5.64, -1.27, 1.27, 1.6, 2.6, "pane")
    tyres(s, (-3.6, 3.8), 1.1, 0.5, 0.3)


def amtrac(s):
    """The Marines' eight-wheeled Amphibious Combat Vehicle, 8.9 m."""
    low, high = [(-4.2, 0.6), (-4.45, 1.4), (-4.2, 2.3), (2.6, 2.3), (4.5, 1.35), (3.2, 0.6)], 1.5
    side = lambda y: [(x, y, z) for x, z in low]
    s.loft([side(-high), side(high)], "desert")
    s.poly(side(-high), "desert")
    s.poly(side(high)[::-1], "desert")
    s.lathe([(0.7, 2.3), (0.65, 2.75), (0.3, 2.95)], "desert", 8, 0.6, 0.3)
    with s.detail(1):
        s.beam((0.8, 0.3, 2.65), (2.3, 0.3, 2.7), 0.1, 0.1, "dark")
        for f in (-1, 1):
            for x in (-3.0, -1.4, 0.8, 2.4):
                s.tube([(x, f * 1.2, 0.62), (x, f * 1.62, 0.62)], 0.62, "rubber", 8, True)


def aav(s):
    """The older tracked Assault Amphibious Vehicle, 7.9 m."""
    side = lambda y: [(-3.9, y, 0.7), (-3.9, y, 2.7), (2.0, y, 2.9), (4.0, y, 1.9), (3.4, y, 0.6)]
    s.loft([side(-1.55), side(1.55)], "olive")
    s.poly(side(-1.55), "olive")
    s.poly(side(1.55)[::-1], "olive")
    for f in (-1, 1):
        s.box(-3.7, 3.4, min(f * 1.1, f * 1.62), max(f * 1.1, f * 1.62), 0, 0.95, "rubber")
    s.lathe([(0.6, 2.8), (0.5, 3.3)], "olive", 8, 1.0, -0.8)


GEAR = {
    "boxgreen": container("boxgreen"), "boxblue": container("boxblue"), "boxred": container("boxred"), "boxtan": container("boxtan"), "boxgrey": container("boxgrey"), "office": office,
    "pickup": pickup(), "pickup dark": pickup("navyblue"), "van": van, "humvee": humvee(), "humvee green": humvee("olive"), "seventon": seventon(), "seventon tan": seventon("desert", False), "refueller": refueller,
    "fireengine": fireengine(), "fireengine red": fireengine("red"), "tow": tow, "generator": generator, "stand": stand, "floodcart": floodcart, "forklift": forklift, "crane": crane(), "crane low": crane(26, 38), "bus": bus,
    "crane green": crane(38, 64, "cranegreen"), "amtrac": amtrac, "aav": aav,
}


def put(m, city, kind, x, y, turn=0.0, z=None):
    """One piece of gear on the ground there, or at z."""
    m.place(m.part(kind, GEAR[kind]), x, y, city.ground(x, y) if z is None else z, turn)


def rows(m, city, kinds, a, b, count, turn, z=None, skip=0.0, seed=1, jitter=0.0):
    """Vehicles side by side from a to b, all facing `turn`; `skip` is the share of empty places."""
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a, float), np.asarray(b, float)
    for k in range(count):
        if rng.random() >= skip:
            x, y = a + (b - a) * (k / max(1, count - 1)) + rng.normal(0, 1, 2) * jitter
            put(m, city, kinds[rng.integers(len(kinds))], x, y, turn + rng.normal(0, 1) * jitter * 4, z)


def frame(ring, front):
    """The edge of an outline that faces a point: where it starts, its direction in degrees, its length and how deep the building is
    behind it. Seen from the start x runs along the front and y back into the building."""
    ring = ccw(ring)
    best = None
    for a, b in zip(ring, np.roll(ring, -1, 0)):
        d = b - a
        long = np.linalg.norm(d)
        if long > 8:
            out = np.array([d[1], -d[0]]) / long
            to = np.asarray(front, float) - (a + b) / 2
            score = to @ out / np.linalg.norm(to) + 0.002 * long
            if best is None or score > best[0]:
                best = score, a, math.degrees(math.atan2(d[1], d[0])), long, float(max((ring - a) @ -out))
    return best[1:]


def letters(m, text, x, y, z, high, material, thick=0.1):
    """Words on a front that faces -y, with their middle at x."""
    k = high / 5
    write(m, text, (x - (4 * len(text) - 1) * k / 2, y, z), (1, 0, 0), (0, 0, 1), high, material, thick)


def hangar(m, city, ring, front, high=13.0, wall="shed", door="door", stripe=None, text="", ribs=0, pockets=0.0, back=0.0, roof="photo", arch=0.0, leaf=6.4, opened=(0.3,), ground=None, solar=False):
    """An aircraft hangar on its mapped outline: sliding doors all along the front, some of them open, a strip of glass over them,
    a roof with the photo's own picture on it, and at the back a lower row of offices if `back` metres are left for it."""
    ring = ccw(ring)
    (x0, y0), turn, long, deep = frame(ring, front)
    g = min(city.ground(*p) for p in ring) if ground is None else ground
    m.clear.append(shrink(ring, -1.5))
    with m.at(x0, y0, g, turn):
        body = deep - back
        doors = high * 0.7 if not arch else high * 0.72
        sill = doors + 1.7
        top = high
        if arch:
            t = np.linspace(0, 1, 13)
            profile = [(long * u, high + arch * math.sin(math.pi * u)) for u in t]
            m.loft([[(0, y, -1), *((x, y, z) for x, z in profile), (long, y, -1)] for y in (0.0, body)][::-1], wall, closed=False)
            m.loft([[(x, y, z + 0.05) for x, z in profile] for y in (-0.6, body + 0.4)][::-1], "pale" if roof == "photo" else roof, True, closed=False)
            for y, way in ((0.0, 1), (body, -1)):
                m.poly([(0, y, -1), (long, y, -1), *((x, y, z) for x, z in profile[::-1])][::way], wall)
        else:
            m.box(0, long, 0, body, -1, high, wall, roof)
            for a, b in (((0, 0), (long, 0)), ((long, 0), (long, body)), ((long, body), (0, body)), ((0, body), (0, 0))):
                m.beam((*a, high + 0.15), (*b, high + 0.15), 0.5, 0.7, "trim")
        m.solid(rect(0, long, 0, body), -1, high + arch * 0.6)
        if back:
            m.box(0.5, long - 0.5, body, deep, -1, high * 0.52, "office", roof if roof == "photo" else "gravel")
            m.solid(rect(0.5, long - 0.5, body, deep), -1, high * 0.52)
        # The doors: leaves on two rails, and a dark hall where a pair stands open.
        m.faces([[(1.5, -0.04, 0), (long - 1.5, -0.04, 0), (long - 1.5, -0.04, doors), (1.5, -0.04, doors)]], "openblack")
        n = max(2, round((long - 3) / leaf))
        wide = (long - 3) / n
        open_ = {int(n * o) + k for o in opened for k in ((0, 1) if n > 5 else (0,))}
        for k in range(n):
            if k in open_:
                continue
            u, y = 1.5 + wide * k, -0.3 if k % 2 else -0.65
            m.faces([[(u, y, 0.05), (u + wide * 1.03, y, 0.05), (u + wide * 1.03, y, doors), (u, y, doors)]], door)
            with m.detail(1):
                m.faces([[(u + 0.4, y - 0.04, doors * 0.62), (u + wide - 0.4, y - 0.04, doors * 0.62), (u + wide - 0.4, y - 0.04, doors * 0.76), (u + 0.4, y - 0.04, doors * 0.76)]], "pane")
                m.beam((u, y - 0.05, 0.05), (u, y - 0.05, doors), 0.22, 0.16, "trim")
                with m.detail(2):
                    for v in (0.3, 0.55):
                        m.beam((u, y - 0.03, doors * v), (u + wide, y - 0.03, doors * v), 0.05, 0.09, "trim")
        m.box(-pockets, long + pockets, -1.0, -0.02, doors, doors + 0.7, "trim")
        m.faces([[(1.5, -0.06, doors + 0.75), (long - 1.5, -0.06, doors + 0.75), (long - 1.5, -0.06, sill), (1.5, -0.06, sill)]], "skylight")
        if stripe:
            m.faces([[(0, -0.08, sill + 0.25), (long, -0.08, sill + 0.25), (long, -0.08, min(top, sill + 1.5)), (0, -0.08, min(top, sill + 1.5))]], stripe)
        if text:
            with m.detail(1):
                letters(m, text, long / 2, -0.12, sill + (0.2 if not arch else 0.6), min(1.5, top - sill - 0.3) if not arch else 2.2, "white" if stripe else "navyblue")
        for u in ((-pockets, 0), (long, long + pockets)) if pockets else ():  # where the leaves slide past the walls
            m.box(*u, -1.0, 0.2, -1, doors, wall, "trim")
        for k in range(ribs):  # trusses that hold the roof from above
            u = long * (k + 0.5) / ribs
            peak = high + 3.4
            m.beam((u, 0.5, high + 0.6), (u, body * 0.42, peak), 0.4, 0.5, "trim")
            m.beam((u, body * 0.42, peak), (u, body - 0.5, high + 0.6), 0.4, 0.5, "trim")
            with m.detail(1):
                for v in (0.2, 0.42, 0.62, 0.8):
                    h = high + 0.6 + 2.8 * (v / 0.42 if v < 0.42 else (1 - v) / 0.58)
                    m.beam((u, body * v, high), (u, body * v, h), 0.25, 0.25, "trim")
        with m.detail(1):
            rng = np.random.default_rng(int(abs(x0)))
            if not arch:
                for k in range(int(long * body / 700)):
                    u, v, w = rng.uniform(4, long - 7), rng.uniform(3, body - 5), rng.uniform(1.2, 2.6)
                    m.box(u, u + w, v, v + w * 0.8, high, high + rng.uniform(0.8, 1.7), "pale", "gravel")
            for f in (0, long):  # doors and lamps on the ends
                m.box(f - 0.06, f + 0.06, body * 0.5, body * 0.5 + 1.1, 0, 2.2, "trim")
            for u in np.arange(6, long, 24):
                m.box(u, u + 0.7, -1.2, -1.0, doors + 0.2, doors + 0.6, "lamp")


def sunshade(m, city, ring, high=7.4, ground=None):
    """A roof on posts that keeps the sun off one or two jets."""
    ring = ccw(ring)
    m.clear.append(shrink(ring, -0.8))
    g = min(city.ground(*p) for p in ring) if ground is None else ground
    a, b, c, d = (np.array([*p, 0.0]) for p in ring[:4])
    up = lambda p, z: p + (0, 0, g + z)
    top = [up(a, high), up(b, high), up(c, high + 0.9), up(d, high + 0.9)]
    m.faces([top], "awningwhite")
    m.faces([[p - (0, 0, 0.35) for p in top[::-1]]], "trim")
    for p, q in zip(top, top[1:] + top[:1]):
        m.faces([[p - (0, 0, 0.55), q - (0, 0, 0.55), q, p]], "trim")
    for p, z in ((a, high), (b, high), (c, high + 0.9), (d, high + 0.9)):
        q = p + (ring.mean(0)[0] - p[0], ring.mean(0)[1] - p[1], 0) * np.array([0.05, 0.05, 0])
        m.beam(up(q, -0.4), up(q, z - 0.4), 0.45, 0.45, "trim")
        m.solid(circle(0.4, 4, *q[:2]), g, g + z)
    with m.detail(1):
        for t in (0.2, 0.4, 0.6, 0.8):
            m.beam(top[0] + (top[1] - top[0]) * t - (0, 0, 0.45), top[3] + (top[2] - top[3]) * t - (0, 0, 0.45), 0.2, 0.35, "trim")
        mid = [(top[0] + top[1]) / 2 - (0, 0, 0.6), (top[2] + top[3]) / 2 - (0, 0, 0.6)]
        m.beam(*mid, 0.25, 0.25, "trim")
    m.solid(ring, g + high - 0.4, g + high + 1)


def storage(m, x, y, g, r, high, material="tankwhite", stairs=True):
    """A fuel or water tank with a low cone for a roof, and stairs round it."""
    with m.at(x, y, g):
        m.lathe([(r, -0.5), (r, high)], material, 28)
        m.lathe([(r + 0.15, high - 0.3), (r + 0.15, high), (r * 0.5, high + r * 0.07), (0.05, high + r * 0.1)], material, 28)
        with m.detail(1):
            m.lathe([(0.7, high + r * 0.08), (0.7, high + r * 0.1 + 0.7), (0.1, high + r * 0.1 + 0.8)], "steel", 8)
            for z in np.linspace(0, high, 5)[1:-1]:
                m.lathe([(r + 0.04, z - 0.05), (r + 0.04, z + 0.05)], "trim", 28)
            if stairs:
                line = [((r + 0.6) * math.cos(t), (r + 0.6) * math.sin(t), high * k / 14) for k, t in enumerate(np.linspace(0.4, 0.4 + 1.6 * high / r, 15))]
                for p, q in zip(line, line[1:]):
                    m.beam(p, q, 0.9, 0.12, "steel")
                    with m.detail(2):
                        m.beam(np.add(p, (0, 0, 1.0)), np.add(q, (0, 0, 1.0)), 0.06, 0.06, "steel")
        m.solid(circle(r, 12), 0, high + 1)


def mast(high=26.0):
    """A tall pole with a ring of floodlights over an apron."""
    def build(s):
        s.lathe([(0.42, 0), (0.18, high)], "steel", 6)
        s.lathe([(1.1, high - 0.5), (1.1, high)], "steel", 8)
        with s.detail(1):
            for k in range(6):
                a = math.radians(60 * k)
                s.box(1.3 * math.cos(a) - 0.35, 1.3 * math.cos(a) + 0.35, 1.3 * math.sin(a) - 0.35, 1.3 * math.sin(a) + 0.35, high - 0.9, high - 0.5, "lamp")
    return build


def masts(m, city, spots, high=26.0):
    for x, y in spots:
        g = city.ground(x, y)
        m.place(m.part("mast", mast(high)), x, y, g)
        m.solid(circle(0.4, 4, x, y), g, g + high)


def windsock(m, city, x, y, turn=80.0):
    g = city.ground(x, y)
    with m.at(x, y, g, turn):
        m.lathe([(0.14, 0), (0.08, 7.4)], "white", 6)
        rows = [np.column_stack([np.full(8, 0.3 + 0.9 * k), (0.5 - 0.07 * k) * np.cos(E10[:8] * 1.25), 7.1 - 0.12 * k + (0.5 - 0.07 * k) * np.sin(E10[:8] * 1.25)]) for k in range(5)]
        for k, (a, b) in enumerate(zip(rows, rows[1:])):
            m.loft([a, b], "orange" if k % 2 == 0 else "white")
        m.lathe([(0.12, 7.4), (0.2, 7.6), (0.02, 7.8)], "redlamp", 6)


def fence(m, city, line, high=2.4, every=3.0):
    """Chain link on steel posts, with arms for the wire on top."""
    line = [np.asarray(p, float) for p in line]
    for a, b in zip(line, line[1:]):
        n = max(1, round(np.linalg.norm(b - a) / 24))
        at = [a + (b - a) * k / n for k in range(n + 1)]
        at = [np.array([*p, city.ground(*p)]) for p in at]
        for p, q in zip(at, at[1:]):
            with m.detail(1):
                m.faces([[p, q, q + (0, 0, high), p + (0, 0, high)]], "chain", along=0)
            with m.detail(2):
                k = max(1, round(np.linalg.norm(q - p) / every))
                for i in range(k):
                    r = p + (q - p) * i / k
                    m.beam(r, r + (0, 0, high + 0.35), 0.07, 0.07, "steel")


def tower(m, city, x, y, high, wide=5.0, wall="stucco2", sides=8, turn=22.5, cab=1.45):
    """An air traffic control tower: a shaft, a gallery and a cab of leaning glass."""
    g = city.ground(x, y)
    with m.at(x, y, g, turn):
        ring = lambda r, z: np.column_stack([circle(r, sides), np.full(sides, z)])
        m.loft([ring(wide, -1), ring(wide, high - 8.5)], wall)
        m.loft([ring(wide, high - 8.5), ring(wide * cab * 0.92, high - 6.5), ring(wide * cab * 0.92, high - 4.2)], "pale")
        m.poly(ring(wide * cab * 1.02, high - 4.2), "trim")
        m.poly(ring(wide * cab * 1.02, high - 4.3)[::-1], "trim")
        m.loft([ring(wide * cab * 0.72, high - 4.2), ring(wide * cab * 0.86, high - 1.0)], "darkglass", foot=high - 4.2)
        m.prism(circle(wide * cab * 0.96, sides), high - 1.0, high - 0.4, "pale", "gravel", "pale")
        with m.detail(1):
            m.rail([*ring(wide * cab, high - 4.2), ring(wide * cab, high - 4.2)[0]], 1.1, "steel", 2.0, 2)
            for z in np.arange(4, high - 10, 4.2):
                for k in range(0, sides, 2):
                    a = 2 * math.pi * (k + 0.5) / sides
                    c, s = math.cos(a), math.sin(a)
                    r = wide * math.cos(math.pi / sides) + 0.04
                    m.faces([[(r * c + 0.7 * s, r * s - 0.7 * c, z), (r * c - 0.7 * s, r * s + 0.7 * c, z), (r * c - 0.7 * s, r * s + 0.7 * c, z + 1.7), (r * c + 0.7 * s, r * s - 0.7 * c, z + 1.7)]], "pane")
            for k in range(5):
                a = 1.2 * k
                m.tube([(2.4 * math.cos(a), 2.4 * math.sin(a), high - 0.4), (2.4 * math.cos(a), 2.4 * math.sin(a), high + 2.2 + 0.8 * (k % 3))], 0.06, "white", 4)
            m.lathe([(0.8, high - 0.4), (0.8, high + 0.8), (0.1, high + 1.3)], "white", 10)
            m.lathe([(0.2, high + 1.3), (0.2, high + 1.7)], "redlamp", 6)
        m.solid(circle(wide, 8), -1, high - 6)
        m.solid(circle(wide * cab, 8), high - 6, high)


def igloo(m, city, x, y, turn, long=26.0, wide=15.0, high=4.6):
    """An ammunition magazine: a concrete front in a mound of earth with grass on it."""
    g = city.ground(x, y)
    with m.at(x, y, g, turn):
        rows = [[(long / 2, -wide / 2, -0.6), (long / 2, -wide * 0.22, high), (long / 2, wide * 0.22, high), (long / 2, wide / 2, -0.6)],
                [(-long * 0.3, -wide / 2, -0.6), (-long * 0.3, -wide * 0.22, high), (-long * 0.3, wide * 0.22, high), (-long * 0.3, wide / 2, -0.6)],
                [(-long * 0.62, -wide * 0.45, -0.6), (-long * 0.6, -wide * 0.2, -0.4), (-long * 0.6, wide * 0.2, -0.4), (-long * 0.62, wide * 0.45, -0.6)]]
        m.loft(rows, "scrub", closed=False)
        m.poly([(long / 2 + 0.05, -wide / 2, -0.6), (long / 2 + 0.05, wide / 2, -0.6), (long / 2 + 0.05, wide * 0.3, high + 0.4), (long / 2 + 0.05, -wide * 0.3, high + 0.4)], "concrete")
        m.faces([[(long / 2 + 0.12, -2.0, 0), (long / 2 + 0.12, 2.0, 0), (long / 2 + 0.12, 2.0, 3.2), (long / 2 + 0.12, -2.0, 3.2)]], "trim")
        m.solid(rect(-long * 0.4, long / 2, -wide * 0.36, wide * 0.36), -0.5, high)


kit.MATERIALS.update({"scrub": (134, 116, 84, kit.PAINT)})


def slices(ring, step=150.0):
    """An outline cut across its length into pieces no longer than `step`."""
    ring = np.asarray(ring, float)
    middle = ring.mean(0)
    ahead = np.linalg.svd(ring - middle)[2][0]
    side = np.array([-ahead[1], ahead[0]])
    whole, along = shapely.make_valid(shapely.Polygon(ring)), (ring - middle) @ ahead
    out = []
    n = math.ceil(np.ptp(along) / step)
    for k in range(n):
        u0, u1 = (along.min() + np.ptp(along) * (k + d) / n for d in (0, 1))
        cut = shapely.Polygon([middle + ahead * u + side * v for u, v in ((u0, -999), (u1, -999), (u1, 999), (u0, 999))])
        out += [np.asarray(p.exterior.coords)[:-1] for p in shapely.get_parts(shapely.intersection(whole, cut)) if p.geom_type == "Polygon" and p.area > 0.1]
    return out


def deckway(m, ring, top, bottom=-1.4, wall="concrete", fender=9.0, pile=True, deck="photo"):
    """A pier or a quay: a concrete deck with the photo's own picture on it, a beam round its edge, piles below and fenders."""
    ring = ccw(ring)
    inner = shrink(ring, 1.4)
    core = shapely.make_valid(shapely.Polygon(ring)).buffer(-3.0, join_style="mitre")
    dark = [ccw(np.asarray(p.exterior.coords)[:-1]) for p in shapely.get_parts(core) if p.area > 20] if pile else []
    for part in slices(ring):
        m.flat(part, top, deck)
    for loop, z0, z1, material in ((ring, top - 1.5 if pile else bottom, top, wall), *((d, bottom, top - 1.5, "openblack") for d in dark)):
        for a, b in zip(loop, np.roll(loop, -1, 0)):
            n = max(1, math.ceil(np.linalg.norm(b - a) / 120))  # no face may span more than 327 m
            at = [a + (b - a) * k / n for k in range(n + 1)]
            m.faces([[(*p, z0), (*q, z0), (*q, z1), (*p, z1)] for p, q in zip(at, at[1:])], material)
    m.solid(ring, bottom, top)
    if pile:
        with m.detail(1):
            for a, b in zip(inner, np.roll(inner, -1, 0)):
                n = max(1, round(np.linalg.norm(b - a) / 6.5))
                for k in range(n):
                    p = a + (b - a) * k / n
                    m.beam((*p, bottom), (*p, top - 1.5), 0.75, 0.75, "pile")
    with m.detail(1):
        for a, b in zip(ring, np.roll(ring, -1, 0)):
            long = np.linalg.norm(b - a)
            if long < 25:
                continue
            ahead = (b - a) / long
            out = np.array([ahead[1], -ahead[0]])
            for u in np.arange(fender, long - 3, fender * 2):
                p = a + ahead * u + out * 0.35
                m.beam((*(p - ahead * 1.2), top - 1.6), (*(p + ahead * 1.2), top - 1.6), 0.7, 2.2, "rubber")
            with m.detail(2):
                for u in np.arange(fender * 0.5, long - 3, fender * 2):  # bollards
                    p = a + ahead * u - out * 0.7
                    m.lathe([(0.3, top), (0.22, top + 0.5), (0.36, top + 0.55), (0.3, top + 0.75)], "gearyellow", 6, *p)
            for u in np.arange(0, long, 100.0):
                p, q = a + ahead * u - out * 0.25, a + ahead * min(long, u + 100) - out * 0.25
                m.beam((*p, top + 0.15), (*q, top + 0.15), 0.35, 0.3, wall)


def strip(a, b, wide):
    """The outline of a straight pier from a to b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    n = np.array([-d[1], d[0]]) * wide / 2
    return np.array([a - n, b - n, b + n, a + n])


def brow(m, a, b, wide=1.4):
    """A gangway from the pier up to a ship's deck: a truss with rails."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    m.beam(a, b, wide, 0.25, "steel")
    d = (b - a) / np.linalg.norm(b - a)
    n = np.array([-d[1], d[0], 0.0]) * wide / 2
    with m.detail(1):
        for f in (-1, 1):
            m.beam(a + n * f + (0, 0, 1.1), b + n * f + (0, 0, 1.1), 0.08, 0.08, "steel")
            for k in range(9):
                p = a + (b - a) * k / 8 + n * f
                m.beam(p, p + (0, 0, 1.1), 0.06, 0.06, "steel")
    with m.detail(1):
        m.box(a[0] - 1.6, a[0] + 1.6, a[1] - 1.6, a[1] + 1.6, a[2] - 0.6, a[2], "steel")


def boom(m, line, z=0.12):
    """The orange floating boom round a ship, against spilled oil."""
    with m.detail(1):
        m.tube([(x, y, z) for x, y in line], 0.22, "boom", 4)


def tugboat(s, colour="red"):
    """A harbour tug, 28 m."""
    line = lambda k, z, x=0.0: np.array([(-13.5 * k + x, -4.2 * k, z), (0, -5.2 * k, z), (8 * k + x, -4.6 * k, z), (12.5 * k + x, -2.0 * k, z), (14 * k + x, 0, z), (12.5 * k + x, 2.0 * k, z), (8 * k + x, 4.6 * k, z), (0, 5.2 * k, z), (-13.5 * k + x, 4.2 * k, z)])
    s.loft([line(0.86, -0.6), line(0.98, 1.0), line(1.0, 1.9)], "openblack", smooth=True)
    s.loft([line(1.0, 1.9), line(1.02, 2.7)], colour)
    s.poly(line(0.99, 1.95), "cranegreen")
    s.box(-3.5, 6.5, -3.0, 3.0, 1.9, 4.6, "vanwhite")
    s.loft([[(-0.5, -2.1, 4.6), (4.6, -2.1, 4.6), (4.6, 2.1, 4.6), (-0.5, 2.1, 4.6)], [(-0.7, -2.3, 7.0), (5.2, -2.3, 7.0), (5.2, 2.3, 7.0), (-0.7, 2.3, 7.0)]], "pane")
    s.box(-1.0, 5.5, -2.6, 2.6, 7.0, 7.25, "vanwhite")
    s.beam((1.5, 0, 7.2), (1.5, 0, 12.5), 0.25, 0.25, "vanwhite")
    for y in (-2.0, 2.0):
        s.box(-3.2, -1.8, y - 0.5, y + 0.5, 4.6, 7.4, colour)
    with s.detail(1):
        s.beam((1.5, -1.8, 10.4), (1.5, 1.8, 10.4), 0.12, 0.12, "vanwhite")
        s.box(-9.5, -7.5, -1.2, 1.2, 1.95, 3.0, "dark")
        for k in range(9):
            t = math.radians(-60 + 15 * k)
            s.tube([(13.0 * math.cos(t) * 1.02, 4.8 * math.sin(t), 1.0), (13.0 * math.cos(t) * 1.02, 4.8 * math.sin(t), 2.2)], 0.45, "rubber", 6)


def launch(s, colour="hazedark", long=11.0, cabin=True):
    """A grey rigid inflatable or patrol boat."""
    k, w = long / 2, long * 0.15
    line = lambda f, z: np.array([(-k * f, -w * f, z), (k * 0.45 * f, -w * f, z), (k * 0.85 * f, -w * 0.5 * f, z), (k * f, 0, z), (k * 0.85 * f, w * 0.5 * f, z), (k * 0.45 * f, w * f, z), (-k * f, w * f, z)])
    s.loft([line(0.82, -0.3), line(1.0, long * 0.085)], colour)
    s.poly(line(0.97, long * 0.08), "trim")
    if cabin:
        h = long * 0.085
        s.loft([[(-k * 0.3, -w * 0.62, h), (k * 0.35, -w * 0.62, h), (k * 0.35, w * 0.62, h), (-k * 0.3, w * 0.62, h)], [(-k * 0.3, -w * 0.55, h + 1.7), (k * 0.2, -w * 0.55, h + 1.7), (k * 0.2, w * 0.55, h + 1.7), (-k * 0.3, w * 0.55, h + 1.7)]], "pane")
        s.box(-k * 0.34, k * 0.24, -w * 0.6, w * 0.6, h + 1.7, h + 1.85, colour)
        with s.detail(1):
            s.beam((-k * 0.25, 0, h + 1.8), (-k * 0.3, 0, h + 3.6), 0.1, 0.1, colour)


def gantry(m, x, y, g, turn, high=36.0, span=22.0, reach=38.0, colour="craneyellow"):
    """A shipyard's level-luffing crane on a portal that runs on rails."""
    with m.at(x, y, g, turn):
        w = span / 2
        for sx in (-w * 0.5, w * 0.5):
            for sy in (-w * 0.5, w * 0.5):
                m.beam((sx, sy, 0), (sx * 0.45, sy * 0.45, high * 0.5), 1.0, 1.0, colour)
        for z, f in ((0.6, 0.5), (high * 0.5, 0.26)):
            for sy in (-w * f, w * f):
                m.beam((-w * f, sy, z), (w * f, sy, z), 0.9, 1.2, colour)
                m.beam((sy, -w * f, z), (sy, w * f, z), 0.9, 1.2, colour)
        m.lathe([(2.6, high * 0.5), (2.2, high * 0.78)], colour, 10)
        m.box(-8.5, 3.5, -2.4, 2.4, high * 0.78, high * 0.78 + 4.2, colour)
        m.box(-10.5, -7.5, -2.6, 2.6, high * 0.78 - 0.5, high * 0.78 + 3.2, "dark")
        m.box(3.5, 5.4, -1.3, 1.3, high * 0.78, high * 0.78 + 2.6, "pane")
        a = math.radians(48)
        foot, tip = np.array([3.0, 0, high * 0.78 + 2]), np.array([3.0 + reach * math.cos(a), 0, high * 0.78 + 2 + reach * math.sin(a)])
        for f in (-1, 1):
            m.beam(foot + (0, f * 1.6, 0), tip + (0, f * 0.3, 0), 0.5, 0.5, colour)
            m.beam(foot + (-1.2, f * 1.6, 2.4), tip + (0, f * 0.3, 0.4), 0.35, 0.35, colour)
        peak = np.array([-3.0, 0, high * 0.78 + 13])
        for f in (-1, 1):
            m.beam((-6.0, f * 1.8, high * 0.78 + 4.2), peak, 0.4, 0.4, colour)
            m.beam((1.0, f * 1.8, high * 0.78 + 4.2), peak, 0.4, 0.4, colour)
        m.beam(peak, tip, 0.14, 0.14, "dark")
        with m.detail(1):
            for k in range(1, 9):
                p, q = foot + (tip - foot) * k / 9, foot + (tip - foot) * (k + 0.5) / 9
                t = 1 - k / 9
                m.beam(p + (0, -1.6 * t, 0), q + (0, 1.6 * t, 0), 0.18, 0.18, colour)
                m.beam(p + (-1.2 * t, 1.6 * t, 2.4 * t), q + (0, 1.6 * t, 0), 0.18, 0.18, colour)
                m.beam(p + (-1.2 * t, -1.6 * t, 2.4 * t), q + (0, -1.6 * t, 0), 0.18, 0.18, colour)
            m.tube([tip, tip - (0, 0, reach * 0.62)], 0.07, "black", 4)
            m.box(tip[0] - 0.6, tip[0] + 0.6, -0.4, 0.4, tip[2] - reach * 0.62 - 1.6, tip[2] - reach * 0.62, "red")
        m.solid(circle(w * 0.5, 6), 0, high)
