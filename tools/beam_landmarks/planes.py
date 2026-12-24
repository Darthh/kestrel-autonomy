"""Civil aircraft and what serves them on the ramp. Each is built round the point on the ground below its middle, nose to +x."""
import math

import numpy as np

from .kit import circle


class Skin:
    """A fuselage through ellipses (x, half width, half height, middle height) from tail to nose, that knows where its surface is."""
    def __init__(self, stations):
        self.s = np.asarray(stations, float)

    def at(self, x, around, out=0.0):
        """The point at x, `around` degrees up from the +y side."""
        w, h, z = (np.interp(x, self.s[:, 0], self.s[:, k]) for k in (1, 2, 3))
        a = math.radians(around)
        return np.array([x, (w + out) * math.cos(a), z + (h + out) * math.sin(a)])

    def draw(self, s, paint, sides=14, bands=()):
        """`paint` is one material, or a function of (number of the ring, degrees round) that names one."""
        a = np.linspace(0, 360, sides + 1)
        name = paint if callable(paint) else lambda i, d: paint
        groups = {}
        for i in range(len(self.s) - 1):
            for a0, a1 in zip(a, a[1:]):
                x0, x1 = self.s[i, 0], self.s[i + 1, 0]
                quad = [self.at(x0, a0), self.at(x1, a0), self.at(x1, a1), self.at(x0, a1)]
                groups.setdefault(name(i, (a0 + a1) / 2), []).append(quad[::-1])
        for material, quads in groups.items():
            s.faces(quads, material, smooth=True)
        for i, order in ((0, 1), (-1, -1)):
            s.poly([self.at(self.s[i, 0], d) for d in a[:-1][::-order]], name(0 if i == 0 else len(self.s) - 2, 90))

    def patch(self, s, x0, x1, a0, a1, material, out=0.02, both=True, rows=1):
        """A piece of the surface in another colour: a door, a window or the windscreen."""
        quads = []
        for r0, r1 in zip(np.linspace(a0, a1, rows + 1), np.linspace(a0, a1, rows + 1)[1:]):
            q = [self.at(x0, r0, out), self.at(x1, r0, out), self.at(x1, r1, out), self.at(x0, r1, out)]
            quads.append(q[::-1])
            if both:
                quads.append([p * (1, -1, 1) for p in q])
        s.faces(quads, material)


def blade(s, sections, material, both=True):
    """A wing or a tail through sections (leading edge, trailing edge, y, z, thickness), root first, with a rounded front."""
    rings = [np.array([(a, y, z), (a + (b - a) * 0.3, y, z + t / 2), (b, y, z), (a + (b - a) * 0.3, y, z - t / 2)]) for a, b, y, z, t in sections]
    quads = [[p[k], q[k], q[(k + 1) % 4], p[(k + 1) % 4]] for p, q in zip(rings, rings[1:]) for k in range(4)] + [list(rings[-1])]
    quads = np.array(quads)
    s.faces(quads[:, ::-1], material)
    if both:
        s.faces(quads * (1, -1, 1), material)


def upright(s, sections, material):
    """The same for a fin: its y is height."""
    with s.at(0, 0, 0, roll=90):
        blade(s, sections, material, both=False)


def wheels(s, spots, radius=0.45, up=1.6):
    with s.detail(2):
        for x, y in spots:
            s.box(x - 0.08, x + 0.08, y - 0.08, y + 0.08, radius, up, "silver")
            s.tube([(x, y - 0.4 * radius, radius), (x, y + 0.4 * radius, radius)], radius, "black", 9, True)


def jet(s, long, span, r, paint="jetwhite", belly=None, tail="blue", engine="jetwhite", engines="wing", power=1.05, winglet="up", swept=0.52, aft=(), wing="silver", stripe=None):
    """An airliner or a business jet, `long` metres nose to tail and `span` across, with a fuselage of radius r. `aft` paints the
    last rings of the fuselage; `stripe` is a line of colour under the windows."""
    c = 1.5 + r if engines == "wing" else 0.75 + r
    half = long / 2
    body = Skin([(-half, 0.07 * r, 0.1 * r, c + 0.72 * r), (-half + 1.6 * r, 0.36 * r, 0.44 * r, c + 0.52 * r), (-half + 3.6 * r, 0.7 * r, 0.76 * r, c + 0.24 * r), (-half + 6.4 * r, r, r, c),
                 (half - 3.6 * r, r, r, c), (half - 2.2 * r, 0.93 * r, 0.94 * r, c - 0.03 * r), (half - 1.2 * r, 0.7 * r, 0.7 * r, c - 0.13 * r), (half - 0.45 * r, 0.4 * r, 0.4 * r, c - 0.22 * r), (half, 0.06 * r, 0.06 * r, c - 0.26 * r)])
    paints = lambda i, d: aft[i] if i < len(aft) else (belly if belly and 200 < d < 340 else paint)
    body.draw(s, paints, 14)
    # Wings with a kink where the flaps end, a little higher at the tips.
    semi, low = span / 2, c - 0.5 * r
    lead = 0.115 * span + (0 if engines == "wing" else -0.10 * long)
    chord, kink = 0.225 * span if engines == "wing" else 0.2 * span, 0.34 * semi
    front = lambda y: lead - swept * max(0.0, y - 0.7 * r)
    back = lambda y: lead - chord - 0.05 * y if y <= kink else np.interp(y, [kink, semi], [lead - chord - 0.05 * kink, front(semi) - 0.045 * span])
    up = lambda y: low + 0.095 * (y - 0.6 * r) + 0.02 * max(0, y - kink)
    line = [(front(y), back(y), y, up(y), t) for y, t in ((0.6 * r, 0.95 * r * 0.55), (kink, 0.4 * r * 0.55), (semi, 0.1 * r))]
    blade(s, line, wing)
    fx, bx, tip = front(semi), back(semi), up(semi)
    if winglet:
        high = {"up": 2.2, "split": 2.1, "small": 1.1}.get(winglet, 2.4)
        blade(s, [(fx - 0.1, bx, semi, tip, 0.1), (fx - 0.9 * high * 0.5, bx - 0.1 * high, semi + 0.18 * high, tip + 0.35 * high, 0.09), (bx + 0.12 * high, bx - 0.32 * high, semi + 0.3 * high, tip + high, 0.05)], tail if winglet != "small" else paint)
        if winglet == "split":
            blade(s, [(fx - 0.5, bx + 0.1, semi, tip, 0.08), (bx + 0.25, bx - 0.35, semi + 0.55, tip - 0.75, 0.05)], tail)
    with s.detail(1):  # the fairing at the root, and the flap tracks
        blade(s, [(lead + 0.09 * long, lead - chord - 0.06 * long, 0.0, low - 0.12 * r, 0.9 * r), (lead + 0.03 * long, lead - chord - 0.03 * long, 0.92 * r, low - 0.1 * r, 0.5 * r)], belly or paint)
        if engines == "wing":
            for y in (0.42 * semi, 0.58 * semi, 0.72 * semi):
                blade(s, [(back(y) + 1.5, back(y) - 0.7, y - 0.14, up(y) - 0.22, 0.34), (back(y) + 1.5, back(y) - 0.7, y + 0.14, up(y) - 0.22, 0.34)], wing)
    # Tail.
    root = -half + 1.2 * r
    tee = engines == "tail"
    fin_high = 0.165 * long if not tee else 0.13 * long
    top = c + 0.62 * r + fin_high + 0.3 * r
    with s.at(0, 0, 0):
        upright(s, [(root + 0.17 * long, root - 0.01 * long, c + 0.62 * r, 0, 0.3), (root + 0.035 * long, root - 0.05 * long, top, 0, 0.12)], tail)
        upright(s, [(root + 0.25 * long, root + 0.08 * long, c + 0.8 * r, 0, 0.16), (root + 0.13 * long, root + 0.08 * long, c + 0.72 * r + 0.18 * fin_high, 0, 0.06)], tail)
    z, reach = (top - 0.1, 0.13 * span * 1.25) if tee else (c + 0.6 * r, 0.185 * span)
    x0 = root + (0.035 * long if tee else 0.105 * long)
    blade(s, [(x0, x0 - 0.115 * long * (0.85 if tee else 1), 0.05, z, 0.24), (x0 - 0.6 * reach, x0 - 0.6 * reach - 0.045 * long, reach, z + (0 if tee else 0.09 * reach), 0.08)], wing if not tee else paint)
    # Engines: a cowl with a bright lip, the fan, and the cone behind.
    spots = [(front(0.33 * semi) + 0.2 * power, 0.33 * semi, up(0.33 * semi) - 0.62 * power - 0.25 * r)] if engines == "wing" else [(-half + 0.235 * long, r + power * 0.95, c + 0.35 * r)]
    for ex, ey, ez in spots:
        for f in (-1, 1):
            with s.at(ex, ey * f, ez):
                cowl = Skin([(-3.1 * power, 0.5 * power, 0.5 * power, 0), (-1.5 * power, 0.86 * power, 0.86 * power, 0), (0.3 * power, power, power, 0), (1.15 * power, 0.93 * power, 0.93 * power, 0)])
                cowl.draw(s, engine, 12)
                s.tube([(1.1 * power, 0, 0), (1.3 * power, 0, 0)], [0.95 * power, 0.86 * power], "silver", 12)
                s.poly([(1.24 * power, 0.84 * power * math.cos(a), 0.84 * power * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 12, endpoint=False)], "black")
                with s.detail(1):
                    s.tube([(1.24 * power, 0, 0), (1.5 * power, 0, 0)], [0.24 * power, 0.02], "silver", 7)
                    s.tube([(-4.0 * power, 0, 0), (-3.0 * power, 0, 0)], [0.1 * power, 0.42 * power], "dark", 8)
            if engines == "wing":
                s.poly([(ex + 0.5 * power, ey * f, ez + 0.95 * power), (ex - 3.6 * power, ey * f, ez + 1.1 * power), (ex - 3.4 * power, ey * f, ez + 0.5 * power), (ex - 2.0 * power, ey * f, ez + 0.6 * power)], wing)
                s.poly([(ex + 0.5 * power, ey * f, ez + 0.95 * power), (ex - 3.6 * power, ey * f, ez + 1.1 * power), (ex - 3.4 * power, ey * f, ez + 0.5 * power), (ex - 2.0 * power, ey * f, ez + 0.6 * power)][::-1], wing)
            else:
                s.box(ex - 1.8 * power, ex + 0.2 * power, min(f * 0.6 * r, f * (ey - 0.6 * power)), max(f * 0.6 * r, f * (ey - 0.6 * power)), ez - 0.12, ez + 0.12, paint)
    # The windscreen, the cabin's windows, the doors.
    with s.detail(1):
        body.patch(s, half - 1.75 * r, half - 1.15 * r, 38, 90, "canopy", 0.02, True, 3)
        if stripe:
            body.patch(s, -half + 5.5 * r, half - 2.0 * r, -14, -4, stripe, 0.015)
    with s.detail(2):
        pitch, first, last = (0.62, -half + 6.0 * r, half - 4.0 * r) if r > 1.4 else (1.1, -half + 7.5 * r, half - 4.6 * r)
        for x in np.arange(first, last, pitch):
            body.patch(s, x, x + 0.5 * pitch, 14, 27 if r < 2.2 else 24, "pane", 0.02)
        for x in ([half - 3.3 * r, -half + 5.4 * r] if r > 1.4 else [half - 3.6 * r]):
            for a, b, u, v in ((x, x + 0.06, -22, 34), (x + 0.9, x + 0.96, -22, 34), (x, x + 0.96, 33, 35)):
                body.patch(s, a, b, u, v, "dark", 0.02)
    wheels(s, [(half - 3.2 * r, 0), (lead - 0.7 * chord, 0.95 * r + 0.8), (lead - 0.7 * chord, -0.95 * r - 0.8)], 0.5 if r > 1.4 else 0.3, c - 0.7 * r)


def light(s, kind="high", paint="white", stripe="blue"):
    """A light aircraft: "high" is a Cessna 172, "low" a Piper or a Cirrus, "twin" a Beech Baron."""
    long, span = {"high": (8.2, 11.0), "low": (7.6, 10.8), "twin": (9.1, 11.5)}[kind]
    c, nose = {"high": 1.35, "low": 1.2, "twin": 1.35}[kind], long * 0.42
    body = Skin([(-long * 0.58, 0.08, 0.12, c + 0.3), (-long * 0.2, 0.42, 0.45, c + 0.12), (0.2, 0.58, 0.62, c), (long * 0.2, 0.55, 0.56, c - 0.02), (nose - 0.1, 0.4, 0.4, c - 0.05), (nose + (0.3 if kind != "twin" else 1.0), 0.1, 0.1, c - 0.08)])
    body.draw(s, paint, 7)
    wing = c + 0.72 if kind == "high" else c - 0.38
    lift = 0.03 if kind == "high" else 0.11
    blade(s, [(1.05, -0.5, 0.0, wing, 0.24), (1.05, -0.48, 0.3 * span, wing + lift * 0.3 * span, 0.2), (0.92, -0.2, 0.5 * span, wing + lift * 0.5 * span, 0.08)], paint)
    tail = -long * 0.58
    blade(s, [(tail + 1.15, tail + 0.05, 0.0, c + 0.32, 0.1), (tail + 0.85, tail + 0.05, 1.65, c + 0.32, 0.05)], paint)
    upright(s, [(tail + 1.5, tail + 0.1, c + 0.3, 0, 0.12), (tail + 0.45, tail - 0.25, c + 1.65, 0, 0.06)], stripe)
    if kind == "high":  # the glazed cabin under the wing
        s.faces([[(1.35, -0.42, c + 0.32), (1.35, 0.42, c + 0.32), (0.75, 0.45, wing - 0.02), (0.75, -0.45, wing - 0.02)]], "canopy")
        for f in (-1, 1):
            s.faces([[(1.3, 0.5 * f, c + 0.3), (-1.0, 0.5 * f, c + 0.3), (-0.9, 0.46 * f, wing - 0.03), (0.75, 0.46 * f, wing - 0.03)][::f]], "canopy")
            with s.detail(1):
                s.beam((0.4, 0.5 * f, c - 0.4), (0.4, 2.4 * f, wing), 0.12, 0.05, paint)
    else:
        top = Skin([(-1.5, 0.05, 0.03, c + 0.4), (-0.6, 0.5, 0.42, c + 0.38), (0.5, 0.5, 0.5, c + 0.36), (1.5, 0.3, 0.05, c + 0.4)])
        with s.detail(1):
            top.draw(s, "canopy", 8)
            s.box(-0.7, 0.5, -0.4, 0.4, c + 0.82, c + 0.9, paint)
    props = [(nose + 0.32, 0.0, c - 0.08)] if kind != "twin" else [(2.0, 1.75, c - 0.15), (2.0, -1.75, c - 0.15)]
    for x, y, z in props:
        if kind == "twin":
            with s.at(0, y, 0):
                Skin([(x - 2.6, 0.15, 0.1, z), (x - 1.0, 0.38, 0.36, z), (x - 0.1, 0.32, 0.3, z)]).draw(s, paint, 7)
        with s.detail(1):
            s.box(x - 0.02, x + 0.03, y - 0.09, y + 0.09, z - 0.95, z + 0.95, "dark")
    with s.detail(1):
        body.patch(s, -long * 0.5, nose - 0.2, -12, 4, stripe, 0.012)
    wheels(s, [(nose - 0.5, 0), (-0.1, 1.15), (-0.1, -1.15)], 0.2, c - 0.4)


def turboprop(s, paint="white", stripe="blue", twin=True):
    """A Beech King Air, or with one engine a Cessna Caravan or a Pilatus."""
    c, half = 1.6, 6.6
    body = Skin([(-half, 0.1, 0.15, c + 0.5), (-half * 0.45, 0.5, 0.55, c + 0.15), (-1.5, 0.75, 0.8, c), (2.6, 0.75, 0.8, c), (4.4, 0.55, 0.55, c - 0.12), (half if twin else 5.6, 0.1, 0.1, c - 0.25)])
    body.draw(s, paint, 10)
    wing = c - 0.5 if twin else c + 0.85
    blade(s, [(1.6, -0.7, 0, wing, 0.34), (1.4, -0.65, 3.0, wing + 0.12, 0.26), (0.7, -0.4, 8.0, wing + 0.6 * (1 if twin else 0.4), 0.1)], paint)
    z = c + 2.9 if twin else c + 0.5
    blade(s, [(-half + 0.9, -half - 0.4, 0, z, 0.12), (-half + 0.4, -half - 0.4, 2.7, z, 0.06)], paint)
    upright(s, [(-half + 2.8, -half + 0.2, c + 0.4, 0, 0.16), (-half + 0.9, -half - 0.4, c + 2.9, 0, 0.1)], stripe)
    for x, y in (((3.1, 2.6), (3.1, -2.6)) if twin else ((5.7, 0),)):
        if twin:
            with s.at(0, y, 0):
                Skin([(-1.6, 0.2, 0.15, c - 0.3), (0.5, 0.45, 0.45, c - 0.25), (3.0, 0.35, 0.35, c - 0.2)]).draw(s, paint, 8)
        with s.detail(1):
            for a in (45, 135):
                u, v = 1.25 * math.cos(math.radians(a)), 1.25 * math.sin(math.radians(a))
                s.beam((x, y - u, c - 0.2 - v), (x, y + u, c - 0.2 + v), 0.05, 0.2, "dark")
    with s.detail(1):
        body.patch(s, 2.9, 3.7, 35, 90, "canopy", 0.02, True, 2)
        body.patch(s, -half * 0.7, 4.0, -16, -5, stripe, 0.015)
        for x in np.arange(-1.8, 2.4, 0.9):
            body.patch(s, x, x + 0.42, 12, 32, "pane", 0.02)
    wheels(s, [(4.2, 0), (0.1, 2.2), (0.1, -2.2)], 0.3, c - 0.6)


def chopper(s, paint="white", stripe="blue"):
    """A light helicopter on skids."""
    body = Skin([(-1.5, 0.25, 0.3, 1.9), (-0.8, 0.7, 0.75, 1.55), (0.8, 0.8, 0.85, 1.45), (1.9, 0.55, 0.55, 1.35), (2.4, 0.08, 0.08, 1.25)])
    body.draw(s, paint, 9)
    with s.detail(1):
        body.patch(s, 0.7, 2.2, 5, 90, "canopy", 0.02, True, 3)
    s.tube([(-1.2, 0, 1.95), (-6.0, 0, 2.2)], [0.24, 0.1], paint, 6)
    upright(s, [(-5.6, -6.2, 1.5, 0, 0.08), (-5.9, -6.5, 3.1, 0, 0.06)], stripe)
    s.box(-1.2, 0.8, -0.35, 0.35, 2.2, 2.75, stripe)
    s.tube([(0, 0, 2.7), (0, 0, 3.2)], 0.07, "dark", 5)
    for a in (20, 140, 260):
        u, v = math.cos(math.radians(a)), math.sin(math.radians(a))
        s.beam((0, 0, 3.2), (5.2 * u, 5.2 * v, 3.05), 0.26, 0.04, "dark")
    with s.detail(1):
        for f in (-1, 1):
            s.tube([(-1.6, 0.95 * f, 0.1), (1.6, 0.95 * f, 0.1), (2.0, 0.95 * f, 0.25)], 0.05, "dark", 4)
            for x in (-0.8, 0.9):
                s.beam((x, 0.95 * f, 0.1), (x, 0.4 * f, 0.9), 0.07, 0.07, "dark")
        s.beam((-6.1, 0.15, 1.4), (-6.1, 0.15, 3.0), 0.04, 0.14, "dark")


# What stands round an airliner at its gate.
def truck(s, body="white", long=7.0, high=3.2, cab="white"):
    s.box(-long / 2, long / 2 - 2.0, -1.2, 1.2, 0.9, high, body)
    s.box(long / 2 - 1.8, long / 2, -1.15, 1.15, 0.5, 2.3, cab)
    s.box(-long / 2, long / 2 - 0.2, -0.9, 0.9, 0.5, 0.9, "dark")
    with s.detail(2):
        s.box(long / 2 - 0.9, long / 2 + 0.03, -1.0, 1.0, 1.4, 2.1, "canopy")
        for x in (-long / 2 + 1.2, long / 2 - 1.0):
            for y in (-1.05, 1.05):
                s.tube([(x, y - 0.14, 0.45), (x, y + 0.14, 0.45)], 0.45, "black", 8, True)


def tanker(s):
    """A fuel truck."""
    s.tube([(-4.4, 0, 1.9), (2.2, 0, 1.9)], 1.15, "silver", 10, True)
    s.box(2.6, 4.6, -1.15, 1.15, 0.5, 2.5, "white")
    s.box(-4.4, 4.4, -0.9, 0.9, 0.5, 0.95, "dark")


def tug(s):
    s.box(-1.5, 1.5, -0.8, 0.8, 0.3, 0.95, "white")
    s.box(-0.3, 0.5, -0.7, 0.7, 0.95, 1.7, "canopy", "white")


def train(s):
    """A baggage tug with its carts."""
    tug(s)
    for k in range(4):
        x = -3.4 - 3.3 * k
        s.box(x - 1.3, x + 1.3, -0.75, 0.75, 0.45, 0.6, "dark")
        s.box(x - 1.3, x + 1.3, -0.75, 0.75, 0.6, 1.7, "seatgrey" if k % 2 else "steel", "silver")


def belt(s):
    """A belt loader, raised to a hold."""
    s.box(-2.6, 2.2, -0.95, 0.95, 0.35, 0.95, "white")
    s.beam((-3.6, 0, 0.9), (3.6, 0, 2.6), 0.8, 0.3, "dark")


def cans(s):
    """Air freight containers in two rows."""
    for i in range(5):
        for j in range(2):
            x, y = 2.2 * i - 4.4, 2.6 * j - 1.3
            s.poly([(x - 0.95, y - 1.2, 1.7), (x + 0.95, y - 1.2, 1.7), (x + 0.95, y + 1.2, 1.7), (x - 0.95, y + 1.2, 1.7)], "silver")
            s.box(x - 0.95, x + 0.95, y - 1.2, y + 1.2, 0.2, 1.7, "seatgrey" if (i + j) % 3 else "pale")


def turnaround(s):
    """Everything that serves an airliner at a gate, placed round the aircraft's own middle."""
    with s.detail(1):
        for build, x, y, a in ((belt, 9.5, -4.6, 90), (belt, -7.5, -4.6, 90), (train, 12.0, -10.0, 170), (train, -11.0, -10.5, 15), (lambda q: truck(q, "white", 8.0, 3.8), 14.8, 5.6, -90), (tanker, 0.5, -12.0, 4), (tug, 22.0, 0.0, 180)):
            with s.at(x, y, 0, a):
                build(s)
        for x, y in ((6.0, 9.0), (6.0, -8.8), (-19.5, 0.0), (-3.5, 18.5), (-3.5, -18.5)):
            s.lathe([(0.2, 0), (0.03, 0.7)], "orange", 5, x, y)


AIRLINERS = {
    "southwest": lambda s: jet(s, 39.5, 34.3, 1.88, "southwest", "red", "southwest", "southwest", winglet="split", aft=("red", "legoyellow", "red")),
    "canyon": lambda s: jet(s, 39.5, 34.3, 1.88, "legoyellow", None, "legoyellow", "legoyellow", winglet="up"),
    "alaska": lambda s: jet(s, 42.1, 34.3, 1.88, "jetwhite", None, "navyblue", "jetwhite", winglet="split", aft=("navyblue", "navyblue")),
    "united": lambda s: jet(s, 39.5, 34.3, 1.88, "jetwhite", "silver", "blue", "navyblue", winglet="split"),
    "delta": lambda s: jet(s, 44.5, 34.1, 1.98, "jetwhite", None, "red", "navyblue", winglet="up"),
    "american": lambda s: jet(s, 44.5, 34.1, 1.98, "silver", None, "red", "silver", winglet="up"),
    "jetblue": lambda s: jet(s, 44.5, 34.1, 1.98, "skyblue", None, "skyblue", "skyblue", winglet="up", power=1.2),
    "plain": lambda s: jet(s, 37.6, 34.1, 1.98, "jetwhite", None, "tealtail", "jetwhite", winglet="up"),
    "regional": lambda s: jet(s, 31.7, 26.0, 1.55, "jetwhite", None, "navyblue", "jetwhite", power=0.8, winglet="small"),
    "wide": lambda s: jet(s, 66.8, 60.0, 2.98, "jetwhite", "navyblue", "navyblue", "navyblue", power=1.75, winglet="small", swept=0.66),
    "freighter": lambda s: jet(s, 54.9, 47.6, 2.5, "jetwhite", None, "purple", "jetwhite", power=1.4, winglet=None, swept=0.62),
    "parcel": lambda s: jet(s, 47.3, 38.0, 1.95, "jetwhite", None, "purple", "jetwhite", power=1.15, winglet="up"),
}
BUSINESS = {
    "gulfstream": lambda s: jet(s, 29.4, 28.0, 1.25, "jetwhite", None, "jetwhite", "jetwhite", "tail", 0.75, "small", 0.5, stripe="blue"),
    "learjet": lambda s: jet(s, 17.0, 15.0, 0.85, "jetwhite", None, "red", "jetwhite", "tail", 0.48, "small", 0.36, stripe="red"),
    "citation": lambda s: jet(s, 19.0, 19.0, 0.95, "jetwhite", None, "navyblue", "jetwhite", "tail", 0.52, None, 0.3, stripe="gold"),
    "kingair": lambda s: turboprop(s, "white", "blue"),
    "caravan": lambda s: turboprop(s, "white", "purple", False),
    "chopper": lambda s: chopper(s, "white", "red"), "chopperblue": lambda s: chopper(s, "navyblue", "gold"),
}
LIGHT = {f"{kind}{k}": (lambda s, kind=kind, paint=paint, stripe=stripe: light(s, kind, paint, stripe))
         for kind in ("high", "low", "twin") for k, (paint, stripe) in enumerate((("white", "blue"), ("white", "red"), ("white", "green"), ("cream", "bronze")))}
SERVICE = {"turnaround": turnaround, "truck": truck, "tanker": tanker, "train": train, "tug": tug, "cans": cans, "belt": belt}
EVERY = AIRLINERS | BUSINESS | LIGHT | SERVICE
REACH = {**{n: (19, 17) for n in AIRLINERS}, "wide": (33, 29), "freighter": (27, 23), "parcel": (23, 18), "regional": (15, 12), **{n: (8, 8) for n in BUSINESS}, "gulfstream": (14, 13), **{n: (4, 5) for n in LIGHT}}


def park(m, city, name, x, y, turn, solid=True):
    """An aircraft at its stand, with the space it fills in the simulator."""
    g = city.ground(x, y)
    m.place(m.part(name, EVERY[name]), x, y, g, turn)
    if name in REACH:
        long, wide = REACH[name]
        m.clear.append(circle(max(long, wide) * 0.7, 8, x, y))  # the photo's own aircraft pass for sheds and trees
        if solid:
            a = math.radians(turn)
            u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
            for i, j, z0, z1 in ((long, long * 0.08, 0.3, 0.16 * long + 2), (long * 0.16, wide, 0.5, 0.1 * long + 2)):
                m.solid([(x, y) + u * p * i + v * q * j for p, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))], g + z0, g + z1)


def nose_tail(nose, tail):
    """The middle of an aircraft and the way it points, from its nose and its tail in the photo."""
    (x0, y0), (x1, y1) = nose, tail
    return (x0 + x1) / 2, (y0 + y1) / 2, math.degrees(math.atan2(y0 - y1, x0 - x1))


def row(m, city, a, b, count, turn, kinds, skip=(), seed=0):
    """Light aircraft side by side from a to b, mixed from `kinds`."""
    rng = np.random.default_rng(int(abs(a[0]) + abs(a[1])) + seed)
    a, b = np.asarray(a, float), np.asarray(b, float)
    for k in range(count):
        name = kinds[rng.integers(len(kinds))]
        if k not in skip:
            x, y = a + (b - a) * (k / max(1, count - 1))
            park(m, city, name + (str(rng.integers(4)) if name in ("high", "low", "twin") else ""), float(x), float(y), turn + rng.uniform(-3, 3), False)
