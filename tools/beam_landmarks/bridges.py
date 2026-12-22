"""The San Diego-Coronado Bridge and Balboa Park's Cabrillo Bridge."""
import math

import numpy as np

from .kit import Model


def resample(line, every):
    """Points every so many metres along a line of (x, y, z), and how far along each is."""
    far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line[:, :2], axis=0), axis=1))])
    at = np.linspace(0, far[-1], max(2, round(far[-1] / every) + 1))
    return np.column_stack([np.interp(at, far, line[:, k]) for k in range(3)]), at


def smooth(values, reach):
    """A running mean that keeps the ends."""
    pad = np.concatenate([2 * values[:1] - values[reach:0:-1], values, 2 * values[-1:] - values[-2:-reach - 2:-1]])
    kernel = np.hanning(2 * reach + 3)[1:-1]
    return np.apply_along_axis(lambda v: np.convolve(v, kernel / kernel.sum(), "valid"), 0, pad)


def frames(line):
    ahead = np.gradient(line, axis=0)
    ahead[:, 2] = 0
    ahead /= np.linalg.norm(ahead, axis=1)[:, None]
    return ahead, np.column_stack([-ahead[:, 1], ahead[:, 0], np.zeros(len(line))])  # and to the left


def sweep(m, line, left, profile, material, start=0.0):
    """Strips along a line through (metres to the left, metres up) points, facing right of the profile's own direction."""
    rows = [line + left * p + [0, 0, up] for p, up in profile]
    step = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])[:-1] + start
    for a, b in zip(rows, rows[1:]):
        m.faces(np.stack([a[:-1], b[:-1], b[1:], a[1:]], 1), material, step)


def coronado(city):
    """2.5 km of the bridge from its deck as the lidar measured it: 27 or so concrete towers with arched tops, blue steel
    girders, and the box girder over the three channel spans."""
    ways = sorted((line for _, line in city.decks), key=len)[-2:]
    a, b = (w if w[0, 0] < w[-1, 0] else w[::-1] for w in ways)
    a, b = (resample(w, 4)[0] for w in (a, b))
    n = min(len(a), len(b))
    near = b[np.argmin(np.linalg.norm(a[:, None, :2] - b[None, :, :2], axis=2), axis=1)]
    line = (a + near) / 2
    line = smooth(smooth(line, 12), 20)
    line, at = resample(line, 8)
    ahead, left = frames(line)
    del n
    where = lambda x, y: float(at[np.argmin(np.hypot(line[:, 0] - x, line[:, 1] - y))])
    # The channel towers and their neighbours, read off the photo; the rest stand at even steps.
    towers = [where(*p) for p in ((615, -2360), (665, -2320), (715, -2262), (775, -2195), (905, -2035), (1035, -1885), (1150, -1760), (1203, -1697), (1246, -1640))]
    box = towers[3], towers[6]
    west = np.linspace(40, towers[0], round((towers[0] - 40) / 58) + 1)[:-1]
    east = np.linspace(towers[-1], at[-1] - 20, round((at[-1] - 20 - towers[-1]) / 56) + 1)[1:]
    towers = [*west, *towers, *east]
    point = lambda s: np.array([np.interp(s, at, line[:, k]) for k in range(3)])
    side = lambda s: (lambda v: v / np.linalg.norm(v))(np.array([np.interp(s, at, left[:, k]) for k in range(3)]))
    half, pieces = 9.6, 7
    cuts = np.round(np.linspace(0, len(line) - 1, pieces + 1)).astype(int)
    for k, (i, j) in enumerate(zip(cuts, cuts[1:])):
        part, off, s0, s1 = line[i:j + 1], left[i:j + 1], at[i], at[j]
        band = lambda reach_left, reach_right, shift=0.0: np.concatenate([(part + off * reach_left)[:, :2], (part - off * reach_right)[::-1, :2]]) + shift
        wet = part[(part[:, 0] > -120) & (part[:, 0] < 1195)]
        wash = []
        if len(wet) > 3:
            wide = off[(part[:, 0] > -120) & (part[:, 0] < 1195)]
            reach = 26 + 1.45 * wet[:, 2:]  # out to its shadow
            wash = [np.concatenate([(wet + wide * reach)[:, :2], (wet - wide * 46)[::-1, :2]])]
        m = Model(f"San Diego-Coronado Bridge {k + 1}", "bridge", [band(16, 16)], near=3500, wash=wash)
        sweep(m, part, off, [(half, 0), (-half, 0)], "deckway")
        # The outer face of the deck, with its low barriers, and the shade under it.
        for flip in (1, -1):
            edge = [(half * flip, 0.0), (half * flip, 0.95), ((half + 0.35) * flip, 0.95), ((half + 0.35) * flip, -1.0), ((half - 1.0) * flip, -1.3)]
            sweep(m, part, off, edge if flip < 0 else edge[::-1], "bridgeblue")
            with m.detail(1):
                top = part + off * (half + 0.18) * flip
                m.rail(top + [0, 0, 0.95], 0.45, "bridgeblue", 4.0, 1, 0.07)
        sweep(m, part, off, [(-half + 1, -1.3), (half - 1, -1.3)], "dark")
        # Five lanes: dashes, edge lines, and the movable barrier between the two ways.
        with m.detail(1):
            lift = part + [0, 0, 0.03]
            for lane in (-8.9, 8.9):
                sweep(m, lift, off, [(lane + 0.1, 0), (lane - 0.1, 0)], "white")
            fine, u = resample(part, 3.05)
            ways2, left2 = frames(fine)
            for lane in (-5.2, -1.6, 5.4):
                dash = np.arange(0, len(fine) - 1, 4)
                p, q = fine[dash] + [0, 0, 0.03], fine[dash + 1] + [0, 0, 0.03]
                l = left2[dash]
                m.faces(np.stack([p + l * (lane + 0.08), p + l * (lane - 0.08), q + l * (lane - 0.08), q + l * (lane + 0.08)], 1), "white")
            sweep(m, part, off, [(2.2, 0), (2.15, 0.8), (1.85, 0.8), (1.8, 0)][::-1], "pale")
        deep = np.where((at[i:j + 1] >= box[0] - 1) & (at[i:j + 1] <= box[1] + 1), 1, 0)
        starts = np.flatnonzero(np.diff(np.concatenate([[-1], deep])))
        for p, q in zip(starts, [*starts[1:], len(part)]):
            stretch, out = part[p:min(q + 1, len(part))], off[p:min(q + 1, len(part))]
            if len(stretch) < 2:
                continue
            if deep[p]:
                sweep(m, stretch, out, [(-5.4, -1.2), (-5.0, -7.2), (5.0, -7.2), (5.4, -1.2)][::-1][::-1], "bridgeblue")
                with m.detail(1):
                    for v, o in zip(stretch[::1], out[::1]):  # brackets that carry the overhang
                        for flip in (1, -1):
                            m.beam(v + o * 5.3 * flip + [0, 0, -4.2], v + o * 9.2 * flip + [0, 0, -1.35], 0.25, 0.35, "bridgeblue")
            else:
                for g in (-7.2, -2.4, 2.4, 7.2):
                    sweep(m, stretch, out, [(g - 0.3, -1.2), (g - 0.3, -4.0), (g + 0.3, -4.0), (g + 0.3, -1.2)], "bridgeblue")
                with m.detail(1):
                    for v, o in zip(stretch, out):
                        m.beam(v - o * 7.2 + [0, 0, -3.6], v + o * 7.2 + [0, 0, -3.6], 0.2, 0.3, "bridgeblue")
        for s in towers:
            if s0 <= s < s1 or (k == pieces - 1 and s == s1):
                tower(m, city, point(s), side(s), box[0] - 1 <= s <= box[1] + 1)
        for p in range(0, len(part) - 1, 3):
            q = min(p + 3, len(part) - 1)
            ring = [(part[t] + off[t] * f * (half + 0.4))[:2] for t, f in ((p, 1), (p, -1), (q, -1), (q, 1))]
            z = part[p:q + 1, 2]
            m.solid(ring, z.min() - (7.2 if deep[p] else 4.0), z.max() + 1.0)
        yield m


def tower(m, city, top, across, channel):
    """Two leaning legs joined by an arch, on a footing: the bridge's nod to the missions."""
    along = np.array([across[1], -across[0], 0])
    foot = min(city.ground(top[0], top[1]), top[2] - 12) - 1.5
    wet = foot < 0.5
    foot = -1.5 if wet else foot
    high = top[2] - (7.2 if channel else 4.0)
    tall = high - foot
    spread = 0.055 * tall
    outer, inner = 7.9, 4.7
    arch = min(inner, tall * 0.35)
    shoulder = high - 2.4 - arch
    if shoulder < foot + 1:
        shoulder = foot + 1
        arch = max(0.5, high - 2.0 - shoulder)
    lean = lambda z: spread * (high - z) / tall
    thick = lambda z: (1.5 if channel else 1.1) + 0.022 * (high - z)
    put = lambda u, z, face: top * [1, 1, 0] + across * u + along * face * thick(z) + [0, 0, z]
    t = np.linspace(0, np.pi, 13)
    curve = [(inner * math.cos(a), shoulder + arch * math.sin(a)) for a in t]
    outline = [(-outer - lean(foot) - 0.6, foot), (-inner - lean(foot) + 0.2, foot), (-inner, shoulder), *curve[::-1][1:-1], (inner, shoulder), (inner + lean(foot) - 0.2, foot),
               (outer + lean(foot) + 0.6, foot), (outer, high), (-outer, high)]
    front = np.array([put(u, z, 1) for u, z in outline])
    back = np.array([put(u, z, -1) for u, z in outline])
    # `along` points to the right of the line, so the front is seen with the outline as it stands or reversed.
    seen = np.cross(front[1] - front[0], front[-1] - front[0]).dot(along) > 0
    m.poly(front if seen else front[::-1], "concrete")
    m.poly(back[::-1] if seen else back, "concrete")
    ring = np.stack([front, back, np.roll(back, -1, 0), np.roll(front, -1, 0)], 1)
    m.faces(ring if seen else ring[:, ::-1], "concrete")
    if wet:
        wide = outer + lean(foot) + (5.5 if channel else 3)
        deep = 6.5 if channel else 4.5
        p = [top[:2] + (across * f * wide + along * g * deep)[:2] for f, g in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        m.prism(p, -1.5, 2.4 if channel else 1.6, "concrete", "concrete")
        if channel:
            with m.detail(1):
                p2 = [top[:2] + (across * f * (wide + 0.5) + along * g * (deep + 0.5))[:2] for f, g in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                m.prism(p2, 0.6, 1.6, "wood")
    for f in (-1, 1):
        middle, r = f * ((outer + inner) / 2 + lean((foot + high) / 2)), 2.2
        m.solid([top[:2] + (across * (middle + u * r) + along * g * (thick(foot) + 0.2))[:2] for u, g in ((-1, -1), (1, -1), (1, 1), (-1, 1))], foot, high)
    m.solid([top[:2] + (across * u * outer + along * g * 1.4)[:2] for u, g in ((-1, -1), (1, -1), (1, 1), (-1, 1))], high - 2.4, high)


def cabrillo(city):
    """The 1914 viaduct into Balboa Park: seven semicircular arches between hollow piers, 36 m over the canyon road."""
    y0, y1, x0, x1 = 2491.4, 2505.6, 585.0, 862.0
    m = Model("Cabrillo Bridge", "bridge", [[(x0 - 14, y0 - 1), (x1 + 2, y0 - 1), (x1 + 2, y1 + 1), (x0 - 14, y1 + 1)]], near=2500)
    deck = lambda x: 77.1 + 1.5 * np.clip((x - 720) / 140, 0, 1)
    r, pier = 8.5, 4.4
    pitch = 2 * r + pier
    ground = lambda x: city.ground(x, (y0 + y1) / 2)
    middle = min(np.arange(660, 780, 2.0), key=lambda x: sum(ground(x + d) for d in (-30, 0, 30)))
    first = middle - 3.5 * pitch
    spring = 77.1 - 4.2 - r
    # Abutments: plain walls down to the slopes on either side.
    for a, b in ((x0, first - pier / 2), (first + 7 * pitch - pier / 2 + pier, x1)):
        xs = np.linspace(a, b, 8)
        for y, way in ((y0, 1), (y1, -1)):
            low = [min(ground(x), deck(x) - 1) - 1 for x in xs]
            quads = [[(p, y, zp), (q, y, zq), (q, y, deck(q)), (p, y, deck(p))][::way] for p, q, zp, zq in zip(xs, xs[1:], low, low[1:])]
            m.faces(quads, "stone")
        m.solid([(a, y0), (b, y0), (b, y1), (a, y1)], min(low) - 1, float(deck(b)))
    t = np.linspace(0, np.pi, 17)
    for k in range(8):
        x = first + k * pitch  # a pier's middle
        foot = min(ground(x) - 1, spring - 1)
        for a, b in ((y0, y0 + 4.6), (y1 - 4.6, y1)):  # each pier is a pair of hollow shafts
            m.box(x - pier / 2, x + pier / 2, a, b, foot, spring, "stone")
            m.box(x - pier / 2 - 0.35, x + pier / 2 + 0.35, a - 0.3, b + 0.3, spring - 0.5, spring + 0.1, "sand")
        m.box(x - pier / 2 + 0.6, x + pier / 2 - 0.6, y0 + 4, y1 - 4, foot, spring - 9, "stone")
        m.solid([(x - pier / 2, y0), (x + pier / 2, y0), (x + pier / 2, y1), (x - pier / 2, y1)], foot, 77.0)
        for y, way in ((y0, 1), (y1, -1)):
            m.faces([[(x - pier / 2, y, spring), (x + pier / 2, y, spring), (x + pier / 2, y, 77.2), (x - pier / 2, y, 77.2)][::way]], "stone")
        if k == 7:
            break
        c = x + pitch / 2
        arc = np.column_stack([c - r * np.cos(t), spring + r * np.sin(t)])
        for y, way in ((y0, 1), (y1, -1)):
            face = [(px, y, pz) for px, pz in arc] + [(c + r, y, 77.2), (c - r, y, 77.2)]
            m.poly(face[::way], "stone")
            with m.detail(1):  # a raised ring round the arch
                big = np.column_stack([c - (r + 0.7) * np.cos(t), spring + (r + 0.7) * np.sin(t)])
                yy = y - 0.12 * way
                m.faces([[(*p[:1], yy, p[1]), (*q[:1], yy, q[1]), (*v[:1], yy, v[1]), (*u[:1], yy, u[1])][::way] for p, q, u, v in zip(arc, arc[1:], big, big[1:])], "sand")
        m.faces([[(p[0], y1, p[1]), (q[0], y1, q[1]), (q[0], y0, q[1]), (p[0], y0, p[1])] for p, q in zip(arc, arc[1:])], "stone")
        m.solid([(c - r, y0), (c + r, y0), (c + r, y1), (c - r, y1)], spring + r - 1, 77.2)
    # The road, pavements, parapets and lamps.
    xs = np.linspace(x0, x1, 30)
    strip = lambda a, b, up, mat: m.faces([[(p, a, deck(p) + up), (q, a, deck(q) + up), (q, b, deck(q) + up), (p, b, deck(p) + up)] for p, q in zip(xs, xs[1:])], mat)
    strip(y0, y1, 0.02, "asphalt")
    strip(y0 + 0.4, y0 + 2.4, 0.18, "pale")
    strip(y1 - 2.4, y1 - 0.4, 0.18, "pale")
    with m.detail(1):
        strip((y0 + y1) / 2 - 0.08, (y0 + y1) / 2 + 0.08, 0.05, "yellow")
    for y, way in ((y0, 1), (y1 - 0.4, 1)):
        for p, q in zip(xs, xs[1:]):
            m.beam((p, y + 0.2, deck(p) + 0.55), (q, y + 0.2, deck(q) + 0.55), 0.4, 1.15, "stone")

    def lamp(s):
        s.tube([(0, 0, 0), (0, 0, 4.2)], 0.07, "black", 6)
        s.lathe([(0.05, 4.1), (0.24, 4.3), (0.22, 4.6), (0.04, 4.8)], "lamp", 8)
    with m.detail(1):
        for x in np.arange(x0 + 8, x1, 22):
            for y in (y0 + 0.9, y1 - 0.9):
                m.place(m.part("lamp", lamp), x, y, float(deck(x)))
    return m
