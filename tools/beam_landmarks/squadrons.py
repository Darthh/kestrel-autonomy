"""The aircraft on San Diego County's military ramps, by type and true to size. Each is built round the point on the ground below its
wing, or below its rotor's mast, nose to +x. What gives a type away from afar is level 0; pylons, gear and panels come closer by."""
import math

import numpy as np

from . import kit
from .aircraft import fin

kit.MATERIALS.update({  # darker than paint looks in the hand: the sun on the ramps is strong
    "ghosttop": (116, 126, 134, kit.PAINT), "ghostlow": (142, 150, 156, kit.PAINT), "stealth": (88, 93, 97, kit.PAINT), "stealthedge": (112, 117, 120, kit.PAINT),
    "marine": (124, 138, 146, kit.PAINT), "gulfgrey": (82, 91, 98, kit.PAINT), "seahawk": (102, 111, 118, kit.PAINT), "fleetwhite": (168, 173, 176, kit.GLOSS),
    "blade": (46, 48, 51, kit.PAINT), "nozzle": (62, 58, 56, kit.GLOSS), "tyre": (30, 31, 33, kit.PAINT), "goldpane": (62, 55, 38, kit.GLOSS), "cockpit": (26, 34, 42, kit.GLOSS),
    "coverred": (160, 40, 36, kit.FABRIC), "covertan": (170, 156, 122, kit.FABRIC),
})


def sections(stations, sides):
    """The corners of a fuselage at each station, tail to nose: (x, half width, half height, middle height[, squareness 0 to 1])."""
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False) + (np.pi / sides if sides % 4 else 0)
    c, t = np.cos(a), np.sin(a)
    rings = []
    for x, w, h, z, *square in stations:
        p = 1 - 0.55 * (square[0] if square else 0)
        rings.append(np.column_stack([np.full(sides, x), w * np.sign(c) * np.abs(c) ** p, z + h * np.sign(t) * np.abs(t) ** p]))
    return a, rings


def glaze(s, stations, sides, x0, x1, facets, material="cockpit", low=0.0, high=1.0, lift=0.03, frame=None):
    """Glass that lies on some of a fuselage's facets (counted round from its left side, upwards) from x0 to x1, and on part of their height."""
    _, rings = sections(stations, sides)
    xs = np.array([r[0, 0] for r in rings])
    cut = [x0, *(x for x in xs if x0 < x < x1), x1]
    at = [np.array([[np.interp(x, xs, [r[k, c] for r in rings]) for c in range(3)] for k in range(sides)]) for x in cut]
    mid = [r.mean(0) for r in at]
    at = [c + (r - c) * (1 + lift / max(np.ptp(r[:, 2]) / 2, 0.2)) for r, c in zip(at, mid)]
    for k in facets:
        up = (k + 1) % sides
        edge = [(r[k] + (r[up] - r[k]) * low, r[k] + (r[up] - r[k]) * high) for r in at]
        s.faces([[a, c, d, b] for (a, b), (c, d) in zip(edge, edge[1:])], material)
        if frame:
            with s.detail(2):  # its bars, as thin strips that lie just over the glass
                out = [c + (np.array(e) - c) * 1.012 for e, c in zip(edge, mid)]
                for (a, b), (c, d) in zip(out, out[1:]):
                    u, v = (b - a) * 0.09, (d - c) * 0.09
                    s.faces([[a, c, c + v, a + u], [b - u, d - v, d, b]], frame)
                for (a, b), (c, d) in ((out[0], out[1]), (out[-1], out[-2])):
                    k = 0.07 / max(np.linalg.norm(c - a), 0.07)
                    s.faces([[a, b, b + (d - b) * k, a + (c - a) * k]], frame)


def skin(s, stations, paint, under=None, sides=10, caps=(True, True)):
    """A fuselage's skin over its sections, darker above than `under` if that is given."""
    a, rings = sections(stations, sides)
    quads = np.concatenate([np.stack([low, np.roll(low, -1, 0), np.roll(high, -1, 0), high], 1)[:, ::-1] for low, high in zip(rings, rings[1:])])
    if under:
        low = np.tile(np.sin(a + np.pi / sides) < -0.25, len(rings) - 1)
        s.faces(quads[~low], paint, smooth=True)
        s.faces(quads[low], under, smooth=True)
    else:
        s.faces(quads, paint, smooth=True)
    for ring, cap in ((rings[0], caps[0]), (rings[-1][::-1], caps[1])):
        if cap and np.ptp(ring[:, 1]) > 0.3:
            s.poly(ring, paint)


def foil(s, sections, paint, thick=0.07, both=True, under=None):
    """A wing or a fin: (leading edge, trailing edge) at each section from root to tip, thickest a third of the way back."""
    for f in (1, -1) if both else (1,):
        le, te = (np.array([sec[k] for sec in sections], float) * [1, f, 1] for k in (0, 1))
        n = np.cross(te[0] - le[0], le[-1] - le[0])
        n /= np.linalg.norm(n)
        if n[2] < 0:
            n = -n
        chord = np.linalg.norm(te - le, axis=1)[:, None]
        crest = le * 0.65 + te * 0.35
        up, down = crest + n * chord * thick / 2, crest - n * chord * thick / 2
        for a, b, colour in ((le, up, paint), (up, te, paint), (te, down, under or paint), (down, le, under or paint)):
            s.faces(np.stack([a[:-1], b[:-1], b[1:], a[1:]], 1), colour)
        s.faces([[le[-1], up[-1], te[-1], down[-1]]], paint)


def wheels(s, legs, high, radius=0.36, wide=0.24, paint="fleetwhite", doors=False):
    """Undercarriage: (x, y) of each wheel, on struts up to `high`; a thicker one is a pair."""
    with s.detail(1):
        for x, y in legs:
            s.beam((x, y, radius), (x, y * 0.86, high), 0.2, 0.2, paint)
            with s.detail(2):
                if doors:
                    s.beam((x - 0.55, y * 1.04, high - 0.45), (x + 0.45, y * 1.04, high - 0.45), 0.05, 0.75, paint)
                s.tube([(x, y - wide / 2, radius), (x, y + wide / 2, radius)], radius, "tyre", 8, True)
                s.beam((x + radius + 0.05, y - wide, 0.08), (x + radius + 0.05, y + wide, 0.08), 0.12, 0.16, "yellow")
            s.box(x - radius * 0.8, x + radius * 0.8, y - wide / 2, y + wide / 2, 0, radius * 1.7, "tyre")


def ladder(s, x, y):
    for x0 in (x - 0.2, x + 0.2):
        s.beam((x0, y + 0.75, 0), (x0, y, 2.2), 0.05, 0.05, "yellow")
    for k in range(1, 6):
        s.beam((x - 0.2, y + 0.75 - 0.13 * k, 0.37 * k), (x + 0.2, y + 0.75 - 0.13 * k, 0.37 * k), 0.05, 0.04, "yellow")


def rotor(s, x, y, z, blades, reach, chord, droop=0.6, start=0.0, root=0.6, paint="blade", hub=0.45):
    """Blades that hang a little under their own weight, on a head."""
    for k in range(blades):
        a = math.radians(start + 360 / blades * k)
        u, v = np.array([math.cos(a), math.sin(a), 0]), np.array([-math.sin(a), math.cos(a), 0]) * chord / 2
        c = np.array([x, y, z])
        p, q, r = c + u * root, c + u * reach * 0.55 - [0, 0, droop * 0.25], c + u * reach - [0, 0, droop]
        s.faces([[p - v, q - v, q + v, p + v], [q - v, r - v, r + v, q + v]], paint)
        with s.detail(1):
            s.beam(c + u * 0.1, c + u * (root + 0.5), 0.2, 0.16, "dark")
    s.lathe([(hub, z - 0.35), (hub, z), (hub * 0.55, z + 0.22)], "dark", 6, x, y)


def flash(s, points, material, lift=0.02):
    """A stripe of colour on a fin, on both of its sides and on both fins."""
    p = np.asarray(points, float)
    n = np.cross(p[1] - p[0], p[2] - p[0])
    n *= lift / np.linalg.norm(n)
    for f in (1, -1):
        for o in (1, -1):
            s.faces([(p + n * o) * [1, f, 1]], material)


def tank(s, x, y, z, long, r, paint, under=None):
    skin(s, [(x - long / 2, 0.05, 0.05, z), (x - long * 0.25, r, r, z), (x + long * 0.2, r, r, z), (x + long / 2, 0.05, 0.05, z)], paint, None, 6, (False, False))
    if y:
        for run in s.runs[-1:]:
            run[4][..., :] += s.turn @ np.array([0, y, 0.0])


def hornet(s, folded=False, big=False, stripe=None, seats=1, tanks=True, covers=False):
    """F/A-18C and D (17.1 m by 12.3 m), or the bigger E and F (18.3 m by 13.7 m) with square intakes."""
    k = 1.07 if big else 1.0
    top, low = "ghosttop", "ghostlow"
    with s.at(scale=k):
        skin(s, [(-7.4, 0.95, 0.5, 2.05, 0.3), (-4.4, 1.05, 0.62, 2.1, 0.4), (-0.6, 0.98, 0.85, 2.12, 0.3), (2.6, 0.66, 0.85, 2.12, 0.2), (5.2, 0.56, 0.64, 2.06), (7.0, 0.36, 0.38, 1.98), (8.5, 0.05, 0.05, 1.86)], top, low, 8)
        # The leading-edge extensions run forward along the cockpit into the wing.
        for f in (1, -1):
            edge = [(5.4, 0.5), (3.6, 0.95), (2.0, 1.12), (0.95, 1.6), (-3.1, 1.6), (-3.1, 0.8), (5.0, 0.4)] if not big else [(5.6, 0.5), (4.2, 1.1), (2.4, 1.5), (1.0, 1.75), (-3.1, 1.75), (-3.1, 0.8), (5.0, 0.4)]
            s.poly([(x, f * y, 2.42) for x, y in (edge if f > 0 else edge[::-1])], top)
            y0, y1 = 0.72, 1.36
            box = [(y0, 1.2), (y1, 1.2), (y1 + 0.1, 2.36), (y0, 2.36)] if big else [(y0, 1.3), (1.15, 1.22), (1.42, 1.75), (y0, 2.36)]
            front, back = [np.array([(x + (0.5 if big else 0.3) * (z - 1.2), f * y, z) for y, z in box]) for x in (1.3, -4.6)]
            s.loft([back, front], low)
            s.poly(front[::f], "black")
        half, fold = 5.72, 4.15
        cut = lambda y, z: ((0.92 - 0.5 * (y - 1.3), y, z), (-3.12 + 0.03 * y, y, z))
        foil(s, [cut(1.3, 2.4), cut(fold if folded else half, 2.3 if folded else 2.25)], top, 0.06, under=low)
        if folded:
            foil(s, [((0.92 - 0.5 * (y - 1.3), fold + 0.12 * (y - fold), 2.3 + y - fold), (-3.12 + 0.03 * y, fold + 0.12 * (y - fold), 2.3 + y - fold)) for y in (fold, half)], top, 0.06)
        foil(s, [((-5.7, 1.0, 2.0), (-7.7, 1.0, 2.0)), ((-7.5, 3.35, 1.95), (-8.75, 3.35, 1.95))], top, 0.05, under=low)
        foil(s, [((-3.3, 1.0, 2.5), (-6.3, 1.0, 2.5)), ((-5.55, 1.85, 4.62), (-7.0, 1.85, 4.62))], top, 0.05)
        skin(s, [(2.3 - 0.9 * seats, 0.1, 0.06, 2.86), (3.6, 0.42, 0.62, 2.72), (4.9, 0.4, 0.62, 2.62), (6.3, 0.08, 0.05, 2.42)], "cockpit", None, 8, (False, False))
        for y in (-0.5, 0.5):
            s.tube([(-8.45, y, 2.05), (-7.3, y, 2.05)], [0.36, 0.5], "nozzle", 8)
        with s.detail(1):
            for y in (-0.5, 0.5):
                s.poly([(-8.2, y + 0.36 * math.cos(t), 2.05 + 0.36 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 8, endpoint=False)], "black")
            if not folded:
                for f in (1, -1):  # rails at the wingtips
                    s.beam((-3.0, f * 5.85, 2.25), (0.1, f * 5.85, 2.25), 0.16, 0.16, low)
            for f in (1, -1):
                for y in (2.35, 3.45):
                    s.beam((-2.4, f * y, 2.0), (-0.1, f * y, 2.0), 0.12, 0.42, low)
            if tanks:
                skin(s, [(-2.6, 0.06, 0.06, 0.98), (-1.2, 0.33, 0.33, 0.98), (1.4, 0.33, 0.33, 0.98), (2.9, 0.05, 0.05, 0.98)], low, None, 8, (False, False))
            if stripe:
                flash(s, [(-5.05, 1.68, 4.15), (-6.85, 1.68, 4.15), (-7.0, 1.86, 4.63), (-5.55, 1.86, 4.63)], stripe, 0.08)
            skin(s, [(6.95, 0.375, 0.395, 1.98), (7.7, 0.25, 0.26, 1.94), (8.52, 0.055, 0.055, 1.86)], "marine", None, 8, (False, False))
            with s.detail(2):
                s.beam((4.2, 0, 2.6), (4.35, 0, 3.36), 0.5, 0.12, "dark")  # the bow of the windscreen and the seat
                for f in (1, -1):
                    s.beam((-7.6, f * 0.5, 2.62), (-3.4, f * 0.5, 2.78), 0.05, 0.05, "gulfgrey")
                    s.faces([[(1.2, f * 2.9, 2.44), (0.1, f * 3.4, 2.43), (-2.7, f * 3.4, 2.4), (-2.7, f * 3.3, 2.4)]], "ghostlow")
                    if covers:
                        s.box(1.55, 1.7, min(f * 0.75, f * 1.4), max(f * 0.75, f * 1.4), 1.25, 2.3, "coverred")
                ladder(s, 4.7, 0.7)
        wheels(s, [(5.0, 0.16), (5.0, -0.16), (-1.7, 1.55), (-1.7, -1.55)], 1.7, 0.36, doors=True)


def lightning(s, folded=False, stripe=None, sea=False):
    """F-35B (15.6 m by 10.7 m), or the F-35C with its bigger wing."""
    top, low = "stealth", "stealth"
    skin(s, [(-7.0, 0.55, 0.55, 2.0), (-5.6, 1.05, 0.72, 2.05, 0.3), (-2.8, 1.75, 0.86, 2.05, 0.5), (0.6, 1.8, 0.92, 2.05, 0.5), (2.4, 1.5, 0.84, 2.05, 0.4), (4.4, 0.92, 0.72, 2.05, 0.2), (6.2, 0.55, 0.45, 1.98), (7.9, 0.04, 0.04, 1.85)], top, low, 10)
    s.tube([(-7.9, 0, 2.0), (-6.9, 0, 2.0)], [0.5, 0.62], "nozzle", 10)
    half, chord = (6.55, 2.2) if sea else (5.35, 1.75)
    lead = lambda y: 1.9 - 0.68 * (y - 1.6)
    tail = lambda y: -3.9 + (lead(half) - chord + 3.9) * (y - 1.6) / (half - 1.6)
    end = 4.4 if folded and sea else half
    foil(s, [((lead(1.6), 1.6, 2.2), (tail(1.6), 1.6, 2.2)), ((lead(end), end, 2.2), (tail(end), end, 2.2))], top, 0.06)
    if folded and sea:
        foil(s, [((lead(y), end + 0.1 * (y - end), 2.2 + y - end), (tail(y), end + 0.1 * (y - end), 2.2 + y - end)) for y in (end, half)], top, 0.06)
    foil(s, [((-4.6, 1.25, 2.0), (-7.0, 1.25, 2.0)), ((-6.2, 3.35, 1.95), (-7.6, 3.35, 1.95))], top, 0.05)
    foil(s, [((-2.8, 1.5, 2.6), (-5.9, 1.5, 2.6)), ((-4.8, 2.45, 4.36), (-6.35, 2.45, 4.36))], top, 0.05)
    skin(s, [(1.8, 0.25, 0.1, 2.84), (3.3, 0.5, 0.62, 2.68), (4.6, 0.46, 0.58, 2.52), (6.1, 0.08, 0.05, 2.3)], "goldpane", None, 8, (False, False))
    for f in (1, -1):  # intakes without a splitter, raked back
        s.faces([[(2.95, f * 0.95, 1.4), (2.6, f * 1.62, 1.55), (1.9, f * 1.72, 2.4), (2.6, f * 0.95, 2.6)]], "black")
    with s.detail(1):
        s.poly([(-7.75, 0.42 * math.cos(t), 2.0 + 0.42 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 10, endpoint=False)], "black")
        s.poly([(1.4, 0.62, 2.985), (2.0, 0, 2.99), (1.4, -0.62, 2.985), (-0.4, -0.62, 2.99), (-0.4, 0.62, 2.99)][::-1], "stealthedge")  # the lift fan's door
        for f in (1, -1):
            s.faces([[(lead(1.7) + 0.02, f * 1.7, 2.24), (lead(end), f * end, 2.24), (lead(end) - 0.26, f * end, 2.27), (lead(1.7) - 0.26, f * 1.7, 2.3)]], "stealthedge")
            s.beam((-0.5, f * 0.62, 1.2), (2.6, f * 0.62, 1.25), 0.4, 0.06, "stealthedge")
        if stripe:
            flash(s, [(-4.42, 2.23, 3.95), (-6.25, 2.23, 3.95), (-6.35, 2.46, 4.37), (-4.8, 2.46, 4.37)], stripe, 0.07)
        with s.detail(2):
            s.beam((4.35, 0, 2.6), (4.5, 0, 3.06), 0.6, 0.08, "dark")
            ladder(s, 4.7, 0.75)
    wheels(s, [(4.4, 0.14), (4.4, -0.14), (-1.5, 1.8), (-1.5, -1.8)], 1.7, 0.38, doors=True)


def osprey(s, blades="folded", paint="marine", cover=False, long_sponson=False):
    """MV-22B (17.5 m by 15.5 m over the nacelles) with its rotors up: the blades folded in along the wing, spread, or the
    whole wing turned along the body as aboard ship ("stowed"). The Navy's CMV-22 has longer sponsons."""
    form = [(-9.2, 0.35, 0.3, 3.2, 0.3), (-6.6, 0.85, 0.8, 2.75, 0.5), (-4.0, 1.2, 1.22, 2.05, 0.6), (3.6, 1.2, 1.25, 2.02, 0.6), (5.2, 1.05, 1.02, 1.85, 0.4), (6.3, 0.68, 0.64, 1.6), (7.2, 0.12, 0.12, 1.42)]
    skin(s, form, paint, None, 10)
    for f in (1, -1):  # sponsons with the fuel and the wheels
        a = 3.9 if long_sponson else 2.4
        skin(s, [(-4.6, 0.1, 0.12, 1.2), (-3.4, 0.36, 0.5, 1.15, 0.4), (a - 1, 0.36, 0.5, 1.12, 0.4), (a + 0.4, 0.08, 0.1, 1.1)], paint, None, 6, (False, False))
        s.runs[-1][4][..., :] += s.turn @ np.array([0, f * 1.36, 0.0])
    s.box(-1.7, 1.5, -1.0, 1.0, 3.1, 3.95, paint)  # the wing's turning ring, above the cabin
    foil(s, [((-8.0, 0.1, 3.45), (-9.9, 0.1, 3.45)), ((-8.1, 2.75, 3.5), (-9.9, 2.75, 3.5))], paint, 0.12)
    foil(s, [((-7.5, 2.8, 2.45), (-9.6, 2.8, 2.45)), ((-7.9, 2.8, 3.5), (-10.0, 2.8, 3.5)), ((-8.8, 2.8, 5.35), (-10.3, 2.8, 5.35))], paint, 0.09)
    around = 90 if blades == "stowed" else 0
    with s.at(0, 0, 0, around):
        foil(s, [((1.25, 0, 3.95), (-1.3, 0, 3.95)), ((0.95, 6.6, 4.15), (-1.55, 6.6, 4.15))], paint, 0.24)
        for f in (1, -1):
            y = 7.0 * f
            ring = lambda x0, w, l, z: np.column_stack([x0 + l * np.cos(E8) * (1 - 0.1 * np.abs(np.cos(E8))), y + w * np.sin(E8), np.full(8, z)])
            rows = [ring(-0.35, 0.45, 0.5, 1.75), ring(-0.35, 0.66, 0.85, 2.5), ring(-0.3, 0.7, 0.98, 4.1), ring(-0.15, 0.6, 0.72, 5.3), ring(-0.1, 0.32, 0.34, 5.95)]
            s.loft(rows, paint, smooth=True)
            with s.detail(1):
                s.poly(rows[0][::-1], "black")
                s.box(0.55, 0.78, y - 0.3, y + 0.3, 3.7, 4.7, "black")  # the intake
                s.lathe([(0.44, 5.95), (0.4, 6.2), (0.12, 6.55)], "dark", 8, -0.1, y)
            if blades == "spread":
                rotor(s, -0.1, y, 6.15, 3, 5.8, 0.62, 0.35, 20 if f > 0 else 76, 0.5, hub=0.3)
            else:
                for k in range(3):  # folded inwards over the wing
                    x = -0.95 + 0.85 * k
                    s.faces([[(x, y - f * 0.2, 6.05 - 0.15 * k), (x + 0.5, y - f * 0.2, 6.0 - 0.15 * k), (x + 0.36, y - f * 5.7, 5.5 - 0.15 * k), (x + 0.1, y - f * 5.7, 5.55 - 0.15 * k)]], "blade")
    with s.detail(1):
        pane = "covertan" if cover else "cockpit"
        glaze(s, form, 10, 3.9, 6.1, (0, 1, 2, 3), pane, frame=paint)
        glaze(s, form, 10, 4.1, 5.5, (4, 9), pane, frame=paint)
        for f in (1, -1):
            with s.detail(2):
                for x in (-2.6, -0.4, 1.8):
                    s.box(x, x + 0.42, min(f * 1.17, f * 1.225), max(f * 1.17, f * 1.225), 2.15, 2.62, "cockpit")
                flash(s, [(-8.75, 2.89, 4.7), (-10.1, 2.89, 4.7), (-10.2, 2.88, 5.1), (-8.95, 2.88, 5.1)], "gulfgrey", 0.02)
        s.beam((5.9, 0.75, 1.6), (9.0, 0.75, 1.75), 0.12, 0.12, "dark")  # the refuelling probe
        with s.detail(2):
            s.faces([[(-4.6, -1.0, 0.95), (-4.6, 1.0, 0.95), (-7.0, 0.9, 1.95), (-7.0, -0.9, 1.95)]], "gulfgrey")
    wheels(s, [(4.6, 0.2), (4.6, -0.2), (-2.6, 1.5), (-2.6, -1.5)], 1.1, 0.36)


E8 = np.linspace(0, 2 * math.pi, 8, endpoint=False)


def stallion(s, folded=False, start=8.0):
    """CH-53E (22.4 m of body under seven blades that reach 12 m), its fin leaning to port."""
    paint = "gulfgrey"
    form = [(-9.4, 0.62, 0.72, 3.2, 0.3), (-7.0, 1.05, 1.05, 2.85, 0.5), (-4.8, 1.32, 1.35, 2.25, 0.6), (4.8, 1.35, 1.4, 2.15, 0.6), (6.4, 1.15, 1.12, 1.95, 0.4), (7.4, 0.68, 0.65, 1.7), (7.8, 0.2, 0.22, 1.6)]
    skin(s, form, paint, None, 10)
    s.box(-5.4, 2.6, -0.95, 0.95, 3.4, 4.35, paint)  # the gearbox, with an engine on each side and a third behind
    for y, x0 in ((1.75, 0), (-1.75, 0), (1.0, -3.6)):
        with s.at(x0, y, 0), s.detail(1):
            skin(s, [(-2.0, 0.4, 0.4, 3.75), (-1.0, 0.56, 0.56, 3.8), (1.6, 0.58, 0.58, 3.8), (2.5, 0.42, 0.42, 3.8)], paint, None, 8)
            with s.detail(1):
                s.poly([(2.52, 0.4 * math.cos(t), 3.8 + 0.4 * math.sin(t)) for t in E8], "black")
                s.poly([(-2.02, 0.34 * math.cos(t), 3.75 + 0.34 * math.sin(t)) for t in E8[::-1]], "black")
    for f in (1, -1):  # sponsons, and the long tanks beyond them
        with s.at(0, f * 2.05, 0):
            skin(s, [(-4.4, 0.2, 0.25, 1.4), (-3.2, 0.8, 0.62, 1.35, 0.5), (0.6, 0.8, 0.62, 1.35, 0.5), (2.0, 0.2, 0.25, 1.3)], paint, None, 8)
        with s.at(0, f * 3.4, 0), s.detail(1):
            skin(s, [(-2.6, 0.08, 0.08, 1.75), (-1.4, 0.45, 0.45, 1.75), (1.4, 0.45, 0.45, 1.75), (2.7, 0.06, 0.06, 1.75)], paint, None, 6, (False, False))
    # The tail: a tapering boom, then the leaning fin with its gull-winged tailplane to starboard.
    if not folded:
        skin(s, [(-14.6, 0.24, 0.42, 4.1), (-12.4, 0.36, 0.55, 3.8), (-9.2, 0.62, 0.74, 3.2, 0.3)], paint, None, 8)
        foil(s, [((-11.3, 0, 3.7), (-15.0, 0, 4.0)), ((-13.6, 1.1, 7.0), (-15.7, 1.1, 7.0))], paint, 0.14, False)
        foil(s, [((-13.3, 0.85, 6.2), (-15.2, 0.85, 6.2)), ((-13.5, -1.0, 5.75), (-15.2, -1.0, 5.75)), ((-13.7, -4.3, 6.3), (-15.0, -4.3, 6.3))], paint, 0.1, False)
        for k in range(4):
            a = math.radians(30 + 90 * k)
            s.beam((-14.9, 1.55, 6.9), (-14.9 + 3.0 * math.cos(a), 1.55 - 0.3 * math.sin(a), 6.9 + 3.0 * math.sin(a)), 0.08, 0.36, "blade")
        rotor(s, 0, 0, 5.35, 7, 12.0, 0.76, 1.15, start, 1.2, hub=0.75)
    else:  # blades swung back over the body, and the fin beside it
        skin(s, [(-10.8, 0.3, 0.45, 3.5), (-9.2, 0.62, 0.74, 3.2, 0.3)], paint, None, 8)
        foil(s, [((-10.6, 0.9, 3.4), (-10.6, 1.0, 5.0)), ((-6.6, 1.5, 3.2), (-6.6, 1.6, 4.6))], paint, 0.12, False)
        for k in range(7):
            y0, y1 = 0.5 * (k - 3), 0.62 * (k - 3)
            s.beam((0.8 * math.cos(k), y0, 5.35), (-11.2 + 0.4 * abs(k - 3), y1, 4.7), 0.6, 0.08, "blade")
        s.lathe([(0.75, 4.9), (0.75, 5.35), (0.4, 5.6)], "dark", 6)
    with s.detail(1):
        glaze(s, form, 10, 5.0, 7.3, (0, 1, 2, 3), frame=paint)
        glaze(s, form, 10, 5.0, 6.7, (4, 9), frame=paint)
        for f in (1, -1):
            with s.detail(2):
                for x in (-3.4, -1.0, 1.4, 3.2):
                    s.box(x, x + 0.5, min(f * 1.3, f * 1.37), max(f * 1.3, f * 1.37), 2.35, 2.85, "cockpit")
        s.beam((5.0, -0.95, 1.4), (10.0, -0.95, 1.5), 0.16, 0.16, "dark")  # the refuelling probe
        s.beam((-4.6, 0, 1.05), (-7.6, 0, 1.9), 1.7, 0.06, "seahawk")  # the ramp
    wheels(s, [(5.4, 0.25), (5.4, -0.25), (-3.0, 2.0), (-3.0, -2.0)], 1.0, 0.4, 0.4)


def hercules(s, engines=4, paint="marine", cover=True):
    """KC-130J (29.8 m by 40.4 m): four six-bladed propellers and hose pods under the wing; with two engines and at 0.72 of the size, a C-27J."""
    form = [(-16.4, 0.12, 0.2, 4.9), (-13.2, 0.75, 0.85, 4.35), (-9.4, 1.55, 1.6, 3.55), (-6.0, 2.1, 2.1, 2.95, 0.2), (7.2, 2.15, 2.15, 2.85, 0.2), (9.8, 1.98, 2.02, 2.85), (11.6, 1.62, 1.4, 2.4), (12.6, 1.18, 1.02, 2.12), (13.25, 0.68, 0.6, 1.98), (13.5, 0.2, 0.2, 1.92)]
    skin(s, form, paint, None, 12)
    foil(s, [((2.5, 0, 4.95), (-2.5, 0, 4.95)), ((2.45, 5.0, 5.05), (-2.5, 5.0, 5.05)), ((1.35, 20.2, 5.5), (-0.95, 20.2, 5.5))], paint, 0.15)
    foil(s, [((-11.7, 0.4, 5.0), (-16.0, 0.4, 5.0)), ((-13.2, 8.0, 5.05), (-15.7, 8.0, 5.05))], paint, 0.1)
    foil(s, [((-8.8, 0, 5.2), (-12.6, 0, 5.2)), ((-11.6, 0, 6.6), (-16.2, 0, 6.6)), ((-14.2, 0, 11.7), (-16.6, 0, 11.7))], paint, 0.09, False)
    for y in ((4.95, 10.2) if engines == 4 else (4.95,)):
        for f in (1, -1):
            z = 4.7 + 0.03 * y
            with s.at(0, f * y, 0):
                skin(s, [(-1.9, 0.3, 0.3, z + 0.1), (0.4, 0.55, 0.72, z - 0.1), (3.6, 0.52, 0.66, z), (4.7, 0.42, 0.42, z + 0.05), (5.3, 0.06, 0.06, z + 0.05)], paint, None, 8, (True, False))
                with s.detail(1):
                    s.box(3.9, 4.35, -0.3, 0.3, z - 0.68, z - 0.42, "black")
                for k in range(6):
                    a = math.radians(60 * k + 15 * y)
                    u, v = np.array([0, math.cos(a), math.sin(a)]), np.array([0.12, -0.2 * math.sin(a), 0.2 * math.cos(a)])
                    c = np.array([4.75, 0, z + 0.05])
                    s.faces([[c + u * 0.35 - v * 0.7, c + u * 1.95 - v, c + u * 2.06 + v * 0.7, c + u * 0.35 + v * 0.7]], "blade")
    if engines == 4:
        for f in (1, -1):  # hose pods
            with s.at(0, f * 14.4, 0):
                skin(s, [(-2.3, 0.18, 0.18, 4.2), (-1.4, 0.4, 0.4, 4.2), (1.9, 0.4, 0.4, 4.2), (2.7, 0.08, 0.08, 4.2)], paint, None, 6)
                with s.detail(1):
                    s.beam((-0.8, 0, 4.9), (1.2, 0, 4.9), 0.2, 1.0, paint)
    for f in (1, -1):  # the blisters the wheels fold into
        with s.at(0, f * 2.0, 0), s.detail(1):
            skin(s, [(-5.6, 0.1, 0.2, 1.5), (-4.2, 0.62, 0.75, 1.45, 0.4), (2.0, 0.62, 0.75, 1.45, 0.4), (3.6, 0.1, 0.2, 1.5)], paint, None, 6, (False, False))
    with s.detail(1):
        glaze(s, form, 12, 9.5, 11.5, (1, 2, 3, 4), "covertan" if cover else "cockpit", 0.15, frame=paint)
        for f in (1, -1):
            with s.detail(2):
                for x in (-6.4, 5.6):
                    s.box(x, x + 0.9, min(f * 2.0, f * 2.17), max(f * 2.0, f * 2.17), 1.7, 3.4, "seahawk")
                for x in (-4.4, -1.6, 1.2, 4.0):
                    s.box(x, x + 0.4, min(f * 2.1, f * 2.17), max(f * 2.1, f * 2.17), 3.3, 3.7, "cockpit")
    wheels(s, [(9.6, 0.3), (9.6, -0.3), (0.6, 2.0), (0.6, -2.0), (-1.2, 2.0), (-1.2, -2.0)], 1.2, 0.62, 0.45)


def seahawk(s, folded=False, start=45.0, paint="seahawk", stripe=None, sea=True):
    """MH-60R and S (15.3 m of body, four blades that reach 8.2 m); the Coast Guard's MH-60T is white and orange."""
    form = [(-5.2, 0.45, 0.55, 2.55, 0.3), (-3.0, 0.95, 0.95, 2.0, 0.5), (-1.6, 1.15, 1.12, 1.75, 0.5), (2.0, 1.15, 1.12, 1.72, 0.5), (3.3, 0.98, 0.9, 1.6, 0.3), (4.3, 0.55, 0.5, 1.35), (4.8, 0.15, 0.15, 1.25)]
    skin(s, form, paint, None, 10)
    skin(s, [(-3.4, 0.35, 0.25, 2.8), (-2.0, 0.85, 0.5, 2.95, 0.4), (1.0, 0.85, 0.52, 2.95, 0.4), (2.1, 0.3, 0.2, 2.8)], paint, None, 8)  # engines and gearbox
    with s.detail(1):
        for f in (1, -1):
            s.box(-2.2, 0.6, min(f * 0.62, f * 1.2), max(f * 0.62, f * 1.2), 2.62, 3.25, paint)
    if not folded:
        skin(s, [(-9.3, 0.2, 0.32, 2.85), (-5.1, 0.45, 0.56, 2.55, 0.3)], paint, None, 8)
        foil(s, [((-8.5, 0, 2.6), (-10.0, 0, 2.6)), ((-9.6, 0, 4.9), (-10.5, 0, 4.9))], paint, 0.14, False)
        foil(s, [((-8.9, 0.1, 2.35), (-10.1, 0.1, 2.35)), ((-9.0, 2.15, 2.35), (-10.0, 2.15, 2.35))], paint, 0.1)
        for k in range(4):
            a = math.radians(20 + 90 * k)
            s.beam((-10.05, -0.42, 4.6), (-10.05 + 1.65 * math.cos(a), -0.42 - 0.4 * math.sin(a), 4.6 + 1.65 * math.sin(a)), 0.06, 0.24, "blade")
        rotor(s, 0, 0, 3.95, 4, 8.18, 0.53, 0.75, start, 0.7, hub=0.4)
        if stripe:
            with s.detail(1):
                fin(s, [(-8.95, 0, 3.55), (-10.2, 0, 3.55), (-10.4, 0, 4.4), (-9.35, 0, 4.4)], 0.3, stripe)
    else:
        skin(s, [(-7.4, 0.26, 0.38, 2.75), (-5.1, 0.45, 0.56, 2.55, 0.3)], paint, None, 8)
        foil(s, [((-7.4, 0.45, 2.4), (-7.4, 0.5, 3.4)), ((-5.0, 0.95, 2.4), (-5.2, 1.0, 3.3))], paint, 0.12, False)
        for y0, y1 in ((-0.4, -0.75), (-0.15, -0.28), (0.15, 0.28), (0.4, 0.75)):
            s.beam((-0.4, y0, 3.95), (-8.5, y1, 3.5), 0.45, 0.07, "blade")
        s.lathe([(0.4, 3.6), (0.4, 3.95), (0.2, 4.15)], "dark", 6)
    with s.detail(1):
        glaze(s, form, 10, 2.1, 4.1, (0, 1, 2, 3), frame=paint)
        glaze(s, form, 10, 1.6, 3.4, (4, 9), frame=paint)
        for f in (1, -1):
            s.box(-0.9, 0.7, min(f * 1.1, f * 1.18), max(f * 1.1, f * 1.18), 1.75, 2.35, "cockpit")
            with s.detail(2):
                s.poly([(-2.22, f * 0.9 + 0.24 * math.cos(t), 2.92 + 0.24 * math.sin(t)) for t in E8], "black")
                if sea:
                    s.beam((-0.2, f * 1.1, 2.25), (-0.2, f * 1.75, 2.1), 1.1, 0.12, paint)
                    with s.at(0, f * 1.8, 0):
                        skin(s, [(-1.6, 0.05, 0.05, 1.72), (-0.8, 0.2, 0.2, 1.72), (0.9, 0.2, 0.2, 1.72), (1.6, 0.05, 0.05, 1.72)], "ghostlow", None, 6, (False, False))
        if sea:
            s.lathe([(0.1, 0.38), (0.5, 0.42), (0.55, 0.62), (0.4, 0.68)], paint, 10, 2.2)  # the radar under the chin
    wheels(s, [(1.7, 1.25), (1.7, -1.25), (-5.0, 0)], 1.1, 0.33, 0.26, "dark")


def huey(s, viper=False, start=45.0):
    """UH-1Y Venom, and the AH-1Z Viper with its narrow body, stub wings and gun: both 17.8 m over the rotors, on skids."""
    paint = "seahawk"
    if viper:
        skin(s, [(-3.4, 0.35, 0.42, 2.25), (-1.6, 0.5, 0.75, 1.95, 0.4), (1.6, 0.48, 0.78, 1.8, 0.3), (3.6, 0.42, 0.58, 1.55), (5.2, 0.28, 0.32, 1.35), (5.7, 0.08, 0.1, 1.3)], paint, None, 8)
        skin(s, [(-0.2, 0.2, 0.1, 2.62), (1.0, 0.42, 0.62, 2.35), (3.0, 0.38, 0.52, 2.0), (4.6, 0.1, 0.06, 1.7)], "cockpit", None, 8, (False, False))
        foil(s, [((0.5, 0.4, 1.75), (-0.7, 0.4, 1.75)), ((0.3, 2.15, 1.65), (-0.6, 2.15, 1.65))], paint, 0.14)
        with s.detail(1):
            for f in (1, -1):
                for y in (1.15, 1.8):
                    s.tube([(-0.8, f * y, 1.3), (1.0, f * y, 1.3)], 0.2, "gulfgrey", 6, True)
            s.beam((4.6, 0, 0.95), (6.0, 0, 0.85), 0.12, 0.12, "dark")
    else:
        form = [(-3.4, 0.4, 0.45, 2.2), (-2.0, 0.95, 0.85, 1.75, 0.5), (1.6, 1.15, 0.92, 1.55, 0.6), (3.0, 1.0, 0.82, 1.45, 0.4), (4.2, 0.55, 0.45, 1.2), (4.7, 0.12, 0.12, 1.1)]
        skin(s, form, paint, None, 10)
        with s.detail(1):
            glaze(s, form, 10, 2.0, 4.1, (0, 1, 2, 3), frame=paint)
            for f in (1, -1):
                s.box(-0.9, 2.2, min(f * 1.1, f * 1.18), max(f * 1.1, f * 1.18), 1.5, 2.15, "cockpit")
    skin(s, [(-3.0, 0.35, 0.3, 2.65), (-1.8, 0.75, 0.42, 2.75, 0.4), (0.4, 0.75, 0.42, 2.75, 0.4), (1.5, 0.3, 0.2, 2.6)], paint, None, 8)
    skin(s, [(-9.0, 0.13, 0.2, 2.75), (-3.2, 0.38, 0.45, 2.2)], paint, None, 8)
    foil(s, [((-8.2, 0, 2.6), (-9.6, 0, 2.7)), ((-9.4, 0, 4.4), (-10.2, 0, 4.4))], paint, 0.14, False)
    foil(s, [((-7.3, 0.1, 2.55), (-8.1, 0.1, 2.55)), ((-7.4, 1.5, 2.55), (-8.0, 1.5, 2.55))], paint, 0.1)
    for k in range(4):
        a = math.radians(30 + 90 * k)
        s.beam((-9.8, 0.35, 4.1), (-9.8 + 1.45 * math.cos(a), 0.35, 4.1 + 1.45 * math.sin(a)), 0.06, 0.2, "blade")
    rotor(s, 0, 0, 3.85, 4, 7.35, 0.6, 0.35, start, 0.6, hub=0.35)
    with s.detail(1):
        for f in (1, -1):
            s.tube([(-1.8, f * 1.2, 0.12), (2.0, f * 1.2, 0.12), (2.7, f * 1.2, 0.35)], 0.07, "dark", 4)
            for x in (-1.0, 1.4):
                s.beam((x, f * 1.2, 0.12), (x, f * 0.4, 1.0), 0.1, 0.1, "dark")


def jetliner(s, paint="fleetwhite", low="ghostlow"):
    """C-40A, the Navy's Boeing 737-700: 33.6 m by 35.8 m."""
    form = [(-17.2, 0.15, 0.2, 4.6), (-13.5, 1.0, 1.05, 4.2), (-9.0, 1.75, 1.85, 3.5), (-6.0, 1.88, 1.98, 3.3), (11.4, 1.88, 1.98, 3.3), (13.6, 1.65, 1.7, 3.15), (15.3, 1.0, 0.95, 2.85), (16.3, 0.15, 0.15, 2.7)]
    skin(s, form, paint, low, 12)
    foil(s, [((3.8, 1.2, 2.2), (-4.0, 1.2, 2.2)), ((0.6, 5.6, 2.7), (-3.6, 5.6, 2.7)), ((-5.6, 16.9, 4.0), (-7.2, 16.9, 4.0))], "ghostlow", 0.11)
    foil(s, [((-5.6, 16.9, 4.0), (-7.2, 16.9, 4.0)), ((-7.2, 17.7, 6.4), (-7.9, 17.7, 6.4))], paint, 0.08)
    foil(s, [((-12.8, 0.4, 4.6), (-16.4, 0.4, 4.6)), ((-16.1, 7.1, 5.3), (-17.4, 7.1, 5.3))], paint, 0.08)
    foil(s, [((-9.0, 0, 5.2), (-15.9, 0, 5.2)), ((-12.2, 0, 6.8), (-16.2, 0, 6.8)), ((-16.0, 0, 12.4), (-17.9, 0, 12.4))], paint, 0.08, False)
    for f in (1, -1):
        with s.at(3.4, f * 4.9, 0):
            skin(s, [(-3.4, 0.35, 0.35, 1.75), (-1.6, 0.8, 0.8, 1.7), (1.0, 1.0, 0.95, 1.55), (1.6, 0.9, 0.86, 1.55)], paint, None, 10, (True, False))
            s.poly([(1.45, 0.86 * math.cos(t), 1.55 + 0.82 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 10, endpoint=False)], "black")
    with s.detail(1):
        glaze(s, form, 12, -8.6, 12.2, (0, 5), "canopy", 0.32, 0.6)
        glaze(s, form, 12, 13.7, 15.0, (0, 1, 2, 3, 4, 5), low=0.1, frame=paint)
    wheels(s, [(11.2, 0.25), (11.2, -0.25), (-1.4, 2.8), (-1.4, -2.8)], 1.6, 0.55, 0.5)


def hawkeye(s, folded=False, paint="ghostlow", dish=True):
    """E-2D (17.6 m by 24.6 m) with its radar dish, or without it the C-2A that shares its wing and four fins."""
    fat = 0 if dish else 0.35
    form = [(-9.0, 0.25, 0.3, 2.7), (-4.0, 0.95 + fat, 1.05 + fat, 2.2, 0.2), (4.4, 1.05 + fat, 1.15 + fat * 0.6, 2.15, 0.2), (6.4, 0.9, 0.88, 1.92), (8.0, 0.4, 0.42, 1.7), (8.5, 0.1, 0.1, 1.65)]
    skin(s, form, paint, None, 10)
    foil(s, [((2.0, 0, 3.3), (-1.4, 0, 3.3)), ((1.9, 4.3, 3.45), (-1.35, 4.3, 3.45))], paint, 0.14)
    if folded:
        foil(s, [((-1.6, 4.5, 1.8), (-1.6, 4.4, 4.7)), ((-9.6, 4.1, 2.5), (-9.6, 4.0, 4.1))], paint, 0.12)
    else:
        foil(s, [((1.9, 4.3, 3.45), (-1.35, 4.3, 3.45)), ((1.1, 12.28, 3.75), (-0.5, 12.28, 3.75))], paint, 0.13)
    for f in (1, -1):
        with s.at(0, f * 3.3, 0):
            skin(s, [(-2.6, 0.28, 0.3, 2.9), (-0.6, 0.55, 0.65, 2.75), (2.9, 0.55, 0.62, 2.8), (3.9, 0.4, 0.4, 2.85), (4.6, 0.08, 0.08, 2.85)], paint, None, 8, (True, False))
            for k in range(8):
                a = math.radians(45 * k + 10)
                u, v = np.array([0, math.cos(a), math.sin(a)]), np.array([0.1, -0.16 * math.sin(a), 0.16 * math.cos(a)])
                c = np.array([4.1, 0, 2.85])
                s.faces([[c + u * 0.35 - v, c + u * 2.05 - v, c + u * 2.05 + v, c + u * 0.35 + v]], "blade")
    foil(s, [((-6.6, 0.1, 3.0), (-8.7, 0.1, 3.0)), ((-7.0, 3.9, 3.6), (-8.7, 3.9, 3.6))], paint, 0.09)
    for y in (3.9, 1.7):
        foil(s, [((-7.0, y, 2.5 + 0.1 * y), (-8.9, y, 2.5 + 0.1 * y)), ((-7.7, y, 4.9), (-9.0, y, 4.9))], paint, 0.07)
    if dish:
        s.lathe([(0.3, 4.75), (2.6, 4.82), (3.66, 5.1), (2.6, 5.4), (0.3, 5.5)], "ghosttop", 20, -1.0)
        for x, y in ((-2.2, 0.7), (-2.2, -0.7), (0.2, 0.7), (0.2, -0.7)):
            s.beam((x, y, 3.2), (-1.0 + (x + 1.0) * 0.3, y * 0.2, 4.8), 0.14, 0.14, paint)
    with s.detail(1):
        glaze(s, form, 10, 5.0, 7.0, (0, 1, 2, 3), frame=paint)
    wheels(s, [(6.0, 0.2), (6.0, -0.2), (-0.8, 3.0), (-0.8, -3.0)], 2.2, 0.42)


def trainer(s, paint="navyblue"):
    """T-34C, which the fighter squadrons fly as spotters: 8.8 m by 10.2 m."""
    skin(s, [(-5.6, 0.12, 0.25, 1.75), (-2.6, 0.42, 0.55, 1.6), (0.8, 0.55, 0.68, 1.5), (2.4, 0.45, 0.5, 1.4), (3.1, 0.12, 0.14, 1.38)], paint, None, 8)
    foil(s, [((1.1, 0.3, 1.2), (-0.9, 0.3, 1.2)), ((0.5, 5.1, 1.6), (-0.6, 5.1, 1.6))], paint, 0.13)
    foil(s, [((-4.6, 0.1, 1.9), (-5.7, 0.1, 1.9)), ((-4.9, 1.9, 1.95), (-5.7, 1.9, 1.95))], paint, 0.1)
    foil(s, [((-3.9, 0, 1.9), (-5.7, 0, 1.9)), ((-5.1, 0, 3.1), (-5.9, 0, 3.1))], paint, 0.1, False)
    skin(s, [(-2.4, 0.1, 0.06, 2.1), (-1.4, 0.36, 0.5, 2.0), (0.2, 0.36, 0.5, 1.98), (1.3, 0.1, 0.05, 1.95)], "cockpit", None, 6, (False, False))
    with s.detail(1):
        for k in range(3):
            a = math.radians(120 * k + 30)
            s.beam((3.0, 0, 1.38), (3.0, 1.15 * math.cos(a), 1.38 + 1.15 * math.sin(a)), 0.05, 0.18, "blade")
    wheels(s, [(1.9, 0), (-0.2, 1.4), (-0.2, -1.4)], 1.0, 0.24, 0.16)


def kingair(s, paint="fleetwhite"):
    """C-12 Huron, a Beechcraft King Air: 13.3 m by 16.6 m."""
    skin(s, [(-7.6, 0.12, 0.25, 2.3), (-3.6, 0.62, 0.72, 1.95), (2.4, 0.74, 0.82, 1.85), (4.2, 0.55, 0.62, 1.75), (5.7, 0.06, 0.08, 1.6)], paint, None, 8)
    foil(s, [((1.3, 0.4, 1.45), (-0.9, 0.4, 1.45)), ((1.1, 3.0, 1.6), (-0.85, 3.0, 1.6)), ((0.3, 8.3, 2.1), (-0.6, 8.3, 2.1))], paint, 0.12)
    for f in (1, -1):
        with s.at(0, f * 2.65, 0):
            skin(s, [(-1.8, 0.12, 0.15, 1.75), (0.2, 0.4, 0.45, 1.7), (2.5, 0.36, 0.42, 1.7), (3.2, 0.08, 0.08, 1.7)], paint, None, 6, (False, False))
            for k in range(4):
                a = math.radians(90 * k + 20)
                s.beam((3.0, 0, 1.7), (3.0, 1.2 * math.cos(a), 1.7 + 1.2 * math.sin(a)), 0.05, 0.18, "blade")
    foil(s, [((-4.9, 0, 2.3), (-7.2, 0, 2.3)), ((-6.9, 0, 4.4), (-8.1, 0, 4.4))], paint, 0.1, False)
    foil(s, [((-6.6, 0.05, 4.4), (-8.0, 0.05, 4.4)), ((-7.2, 2.8, 4.45), (-8.0, 2.8, 4.45))], paint, 0.08)
    with s.detail(1):
        s.faces([[(3.5, -0.6, 2.25), (4.5, -0.45, 1.95), (4.5, 0.45, 1.95), (3.5, 0.6, 2.25)], [(3.5, -0.6, 2.25), (3.5, 0.6, 2.25), (3.0, 0.45, 2.6), (3.0, -0.45, 2.6)]], "cockpit")
        for f in (1, -1):
            for x in np.arange(-2.4, 2.4, 0.9):
                s.box(x, x + 0.36, min(f * 0.66, f * 0.76), max(f * 0.66, f * 0.76), 2.0, 2.35, "cockpit")
    wheels(s, [(3.4, 0), (-0.2, 2.6), (-0.2, -2.6)], 1.3, 0.3)


# name: (what builds it, half its length and half its width for the simulator and the survey, its height)
FLEET = {
    "hornet": (hornet, 8.5, 5.5, 4.6), "hornet folded": (lambda s: hornet(s, True), 8.5, 4.2, 4.6), "hornet two": (lambda s: hornet(s, seats=2, stripe="navyblue"), 8.5, 5.5, 4.6),
    "hornet red": (lambda s: hornet(s, stripe="red", covers=True), 8.5, 5.5, 4.6),
    "super": (lambda s: hornet(s, True, True, "navyblue"), 9, 4.7, 4.8), "super spread": (lambda s: hornet(s, False, True, "navyblue"), 9, 6.4, 4.8), "growler": (lambda s: hornet(s, True, True, "gold", 2), 9, 4.7, 4.8),
    "lightning": (lambda s: lightning(s, stripe="dark"), 7.6, 5, 4.3), "lightning sea": (lambda s: lightning(s, True, None, True), 7.6, 4.4, 4.3),
    "osprey": (lambda s: osprey(s, cover=True), 8.4, 7.4, 6.4), "osprey spread": (lambda s: osprey(s, "spread"), 8.4, 7.4, 6.4), "osprey stowed": (lambda s: osprey(s, "stowed"), 9, 2.8, 6.4),
    "carrier osprey": (lambda s: osprey(s, "folded", "fleetwhite", False, True), 8.4, 7.4, 6.4), "carrier osprey spread": (lambda s: osprey(s, "spread", "fleetwhite", False, True), 8.4, 7.4, 6.4),
    "stallion": (stallion, 11, 3.5, 5.8), "stallion folded": (lambda s: stallion(s, True), 9.4, 3.4, 5.4), "hercules": (hercules, 14.5, 9, 6), "spartan": (lambda s: spartan(s), 10.5, 6, 5),
    "seahawk": (seahawk, 7.5, 1.6, 4.2), "seahawk two": (lambda s: seahawk(s, start=22, stripe="navyblue"), 7.5, 1.6, 4.2), "seahawk folded": (lambda s: seahawk(s, True), 6.2, 1.4, 4.0),
    "venom": (huey, 7, 1.4, 4), "viper": (lambda s: huey(s, True), 7, 1.4, 4), "jetliner": (jetliner, 16.5, 8, 6), "hawkeye": (hawkeye, 8.6, 8, 5.4), "hawkeye folded": (lambda s: hawkeye(s, True), 9, 4.4, 5.4),
    "greyhound": (lambda s: hawkeye(s, False, "ghostlow", False), 8.6, 8, 5), "greyhound folded": (lambda s: hawkeye(s, True, "ghostlow", False), 9, 4.4, 5), "trainer": (trainer, 4.3, 4, 3), "hercules old": (lambda s: hercules(s, 4, "stone", False), 14.5, 9, 6), "hornet old": (lambda s: hornet(s, tanks=False), 8.5, 5.5, 4.6), "carrier osprey stowed": (lambda s: osprey(s, "stowed", "fleetwhite", False, True), 9, 2.8, 6.4),
    "trainer blue": (lambda s: trainer(s, "bluetile"), 4.3, 4, 3), "kingair": (kingair, 6.6, 6, 4.4),
}


def spartan(s):
    with s.at(scale=0.74):
        hercules(s, 2, "gulfgrey", False)


def park(m, city, kind, x, y, turn, ground=None):
    """One aircraft on the ramp: its picture, what the simulator meets and the ground it stands on."""
    build, long, wide, high = FLEET[kind]
    g = city.ground(x, y) if ground is None else ground
    m.place(m.part(kind, build), x, y, g, turn)
    a = math.radians(turn)
    u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    ring = np.array([(x, y) + u * i + v * j for i, j in ((-long, -wide), (long, -wide), (long, wide), (-long, wide))])
    m.solid(ring, g, g + high)
    return ring
