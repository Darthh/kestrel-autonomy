"""What theme parks and zoos are made of: coaster track, stadiums round a pool, tensile roofs, wheels, boats on cables, and animals."""
import math

import numpy as np

from .kit import ccw, circle
from .planes import Skin


def curve(points, every=2.4, closed=False):
    """A smooth line through points (x, y, height), with a point every so many metres."""
    p = np.asarray(points, float)
    q = np.vstack([p[-1:], p, p[:2]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for a, b, c, d in zip(q, q[1:], q[2:], q[3:]):
        t = np.linspace(0, 1, 13)[:-1, None]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    line = np.vstack([*out, p[:1] if closed else p[-1:]])
    far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    at = np.linspace(0, far[-1], max(2, round(far[-1] / every) + 1))
    return np.column_stack([np.interp(at, far, line[:, k]) for k in range(3)])


def coaster(m, city, points, rail, spine=None, support="steel", closed=True, every=2.4, stand=4, inside=(), gauge=0.6, ground=None):
    """Steel track through points (x, y, metres over the ground): two rails and a spine under them, ties, and columns. No columns
    between the shares of the way given in `inside`."""
    q = curve(points, every, closed)
    base = np.array([city.ground(*p[:2]) if ground is None else ground for p in q])
    q[:, 2] += base
    ahead = np.gradient(q, axis=0)
    ahead /= np.maximum(np.linalg.norm(ahead, axis=1), 1e-9)[:, None]
    side = np.zeros_like(q)
    last = np.array([0.0, 0, 0])
    for i, a in enumerate(ahead):  # level across the track, and where it stands on end as it was before
        s = np.cross(a, (0, 0, 1.0))
        n = np.linalg.norm(s)
        s = s / n if n > 0.25 else last - a * last.dot(a)
        s = s / max(np.linalg.norm(s), 1e-9)
        last = side[i] = s if last.dot(s) >= 0 or not last.any() else -s
    up = np.cross(side, ahead)
    for f in (gauge, -gauge):
        m.tube(q + side * f, 0.13, rail, 5)
    m.tube(q - up * 0.75, 0.32, spine or rail, 6)
    with m.detail(1):
        for p, s, u in zip(q[::1], side, up):
            m.faces([[p + s * gauge, p - s * gauge, p - u * 0.7 - s * 0.12, p - u * 0.7 + s * 0.12]], spine or rail)
            m.faces([[p - s * gauge, p + s * gauge, p - u * 0.7 + s * 0.12, p - u * 0.7 - s * 0.12]], spine or rail)
    n = len(q)
    for i in range(0, n, stand):
        if any(a <= i / n <= b for a, b in inside) or q[i, 2] - base[i] < 1.6 or abs(ahead[i, 2]) > 0.93 or up[i, 2] < 0:
            continue
        foot = q[i] - up[i] * 0.8
        high = foot[2] - base[i]
        m.tube([(*foot[:2], base[i] - 0.3), foot], 0.24 if high < 18 else 0.38, support, 6)
        if high > 14:  # tall ones stand on two raking legs
            for f in (-1, 1):
                far = foot[:2] + side[i, :2] * f * high * 0.2
                m.tube([(*far, base[i] - 0.3), foot - (0, 0, high * 0.12)], 0.2, support, 5)
    return q


def cars(m, q, share, count, material, seat="dark"):
    """A train on track that `coaster` made, its front a share of the way along."""
    i = int(share * (len(q) - 1))
    for k in range(count):
        a, b = q[max(0, i - k)], q[max(0, i - k - 1)]
        m.beam(a + (0, 0, 0.55), b + (a - b) * 0.12 + (0, 0, 0.55), 1.7, 0.7, material)
        m.beam(a + (b - a) * 0.3 + (0, 0, 1.15), a + (b - a) * 0.6 + (0, 0, 1.15), 1.5, 0.7, seat)


def bowl(m, x, y, z, r0, r1, a0, a1, rows, seat="seatgrey", rise=0.42, roof=None, roofed=None, step="concrete", aisles=5):
    """Rows of benches round a pool or a stage, from angle a0 to a1, and a roof of panels over them from `roofed[0]` to `roofed[1]` metres
    out, at two heights."""
    n = max(8, int(abs(a1 - a0) / 7))
    t = np.radians(np.linspace(a0, a1, n + 1))
    ring = lambda r, h, t=t: np.column_stack([x + r * np.cos(t), y + r * np.sin(t), np.full(len(t), h)])
    tread = (r1 - r0) / rows
    for k in range(rows):
        r, h = r0 + tread * k, z + 0.4 + rise * k
        a, b, c = ring(r, h), ring(r + tread, h), ring(r, h - rise)
        m.faces(np.stack([a[:-1], b[:-1], b[1:], a[1:]], 1), seat)
        m.faces(np.stack([c[:-1], a[:-1], a[1:], c[1:]], 1), step)
    top = z + 0.4 + rise * (rows - 1)
    low, up = ring(r1, z - 1.0), ring(r1, top + 1.1)
    m.faces(np.stack([low[:-1], low[1:], up[1:], up[:-1]], 1), step)
    m.faces(np.stack([low[1:], low[:-1], up[:-1], up[1:]], 1), step)
    for e, f in ((0, 1), (-1, -1)):
        ends = [ring(r0, z - 1.0)[e], ring(r1, z - 1.0)[e], ring(r1, top)[e], ring(r0, z + 0.4)[e]]
        m.faces([ends[::f]], step)
    with m.detail(1):
        for a in np.radians(np.linspace(a0, a1, aisles + 2)[1:-1]):
            u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)]) * 0.6
            p, q = np.array([x, y]) + u * r0, np.array([x, y]) + u * r1
            m.faces([[(*(p - v), z + 0.5), (*(q - v), top + 0.12), (*(q + v), top + 0.12), (*(p + v), z + 0.5)]], step)
    if roof:
        ra, rb, ha, hb = roofed
        panels = max(4, round(math.radians(abs(a1 - a0)) * rb / 9))
        edge = np.radians(np.linspace(a0, a1, panels + 1))
        for b0, b1 in zip(edge, edge[1:]):
            gap = (b1 - b0) * 0.04
            t4 = np.linspace(b0 + gap, b1 - gap, 3)
            i, o = ring(ra, z + ha, t4), ring(rb, z + hb, t4)
            m.faces(np.stack([i[:-1], o[:-1], o[1:], i[1:]], 1), roof)
            m.faces(np.stack([i[1:], o[1:], o[:-1], i[:-1]], 1) - (0, 0, 0.35), "pale")
            m.faces(np.stack([i[1:], i[1:] - (0, 0, 0.35), i[:-1] - (0, 0, 0.35), i[:-1]], 1), roof)
            m.faces(np.stack([o[:-1], o[:-1] - (0, 0, 0.35), o[1:] - (0, 0, 0.35), o[1:]], 1), roof)
        for a in edge[:: 1 if panels < 14 else 2]:
            c, s = math.cos(a), math.sin(a)
            r = ra + 0.72 * (rb - ra)
            m.tube([(x + r * c, y + r * s, z - 0.5), (x + r * c, y + r * s, z + ha + 0.72 * (hb - ha) - 0.3)], 0.28, "white", 6)
    span = np.linspace(a0, a1, 7)
    for b0, b1 in zip(span, span[1:]):
        c = [(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))) for r, a in ((r0, b0), (r1, b0), (r1, b1), (r0, b1))]
        m.solid(ccw(np.array(c)), z - 1, (z + roofed[3]) if roof else top)


def spread(m, x, y, z, r, high, peak, material="sail", points=8, mast="white", turn=0.0, dip=0.75):
    """A tensile roof: scalloped fabric that falls from a mast in the middle to anchors all round."""
    n = points * 2
    a = np.radians(np.arange(n) * 360 / n + turn)
    out = np.where(np.arange(n) % 2, dip * r, r)
    edge = np.column_stack([x + out * np.cos(a), y + out * np.sin(a), z + high + np.where(np.arange(n) % 2, 0.12 * peak, 0)])
    rows = [edge]
    for f, h in ((0.62, 0.22), (0.3, 0.52), (0.09, 0.9)):
        rows.append(np.column_stack([x + out * f * np.cos(a), y + out * f * np.sin(a), np.full(n, z + high + peak * h)]))
    m.loft(rows, material, smooth=True)
    m.loft([q[::-1] for q in rows], material, smooth=True)
    m.tube([(x, y, z), (x, y, z + high + peak)], 0.16, mast, 6)
    for k in range(0, n, 2):
        m.tube([(edge[k][0], edge[k][1], z), tuple(edge[k])], 0.09, mast, 5)
        with m.detail(1):
            m.tube([tuple(edge[k]), (x + 1.18 * r * math.cos(a[k]), y + 1.18 * r * math.sin(a[k]), z)], 0.03, "steel", 3)


def gondola(material):
    """A bucket on a cable ride: a tub, a post and a roof."""
    def build(s):
        s.tube([(0, 0, 0), (0, 0, -2.4)], 0.05, "steel", 4)
        s.prism(circle(0.85, 8), -4.1, -3.2, material, "dark", material)
        s.prism(circle(0.95, 8), -2.5, -2.3, material, material, material)
        with s.detail(1):
            for a in (45, 225):
                s.tube([(0.8 * math.cos(math.radians(a)), 0.8 * math.sin(math.radians(a)), -3.3), (0.8 * math.cos(math.radians(a)), 0.8 * math.sin(math.radians(a)), -2.4)], 0.04, "steel", 4)
    return build


def pylon(m, x, y, z, high, turn, material="green", arm=2.2):
    """The tower of a cable ride: one leaning-in lattice leg, a crossarm and its pulleys."""
    with m.at(x, y, z, turn):
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            m.beam((i * 1.1, j * 1.1, -0.5), (i * 0.4, j * 0.4, high), 0.16, 0.16, material)
        with m.detail(1):
            for h0, h1 in zip(np.linspace(0, high, 7), np.linspace(0, high, 7)[1:]):
                w = lambda h: 1.1 - 0.7 * h / high
                for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    m.beam((i * w(h0), j * w(h0), h0), (-j * w(h1), i * w(h1), h1), 0.08, 0.08, material)
        m.box(-0.3, 0.3, -arm - 0.4, arm + 0.4, high, high + 0.35, material)
        for f in (-1, 1):
            m.box(-1.0, 1.0, f * arm - 0.15, f * arm + 0.15, high + 0.35, high + 0.7, "dark")


# Animals, a few metres across, nose to +x.
def beast(s, long, high, belly, paint, neck=0.0, head=0.6, legs=None, tail=0.5):
    """A four-legged animal: a barrel, a neck of some length, a head and legs."""
    r = belly / 2
    top = high - r
    with s.detail(1):
        Skin([(-long / 2, 0.3 * r, 0.35 * r, top), (-long * 0.36, 0.85 * r, 0.95 * r, top), (0, r, r, top - 0.08 * r), (long * 0.33, 0.8 * r, 0.95 * r, top), (long / 2, 0.3 * r, 0.45 * r, top + 0.2 * r)]).draw(s, paint, 7)
        for x in (-long * 0.34, long * 0.32):
            for y in (-0.55 * r, 0.55 * r):
                s.tube([(x, y, 0), (x, y, top - 0.3 * r)], [0.16 * r + 0.04, 0.3 * r], legs or paint, 5)
        a, b = np.array([long * 0.42, 0, top + 0.3 * r]), np.array([long * 0.42 + 0.4 * neck + head * 0.4, 0, top + 0.4 * r + neck])
        s.tube([a, b], [0.42 * r, 0.2 * r + 0.05], paint, 6)
        s.tube([b + (-0.1 * head, 0, 0.05), b + (0.5 * head, 0, 0), b + (head, 0, -0.2 * head)], [0.22 * head, 0.3 * head, 0.12 * head], paint, 6, True)
        s.beam((-long / 2, 0, top + 0.2 * r), (-long / 2 - 0.15, 0, top - tail), 0.07, 0.07, legs or paint)


def giraffe(s):
    beast(s, 2.2, 3.0, 1.0, "ochre", 2.0, 0.7, "sand", 0.9)


def zebra(s):
    beast(s, 2.1, 1.45, 0.75, "seatgrey", 0.45, 0.55, "dark", 0.5)


def antelope(s):
    beast(s, 1.8, 1.2, 0.6, "mast", 0.45, 0.4, "sand", 0.3)


def rhino(s):
    beast(s, 3.4, 1.7, 1.4, "seatgrey", 0.0, 1.0, "dark", 0.5)
    with s.detail(1):
        s.lathe([(0.12, 1.25), (0.02, 1.8)], "pale", 5, 2.35, 0)


def elephant(s):
    beast(s, 4.2, 3.0, 2.2, "gravel", 0.1, 1.2, "gravel", 1.2)
    with s.detail(1):
        s.tube([(3.0, 0, 2.1), (3.35, 0, 1.3), (3.3, 0, 0.35)], [0.24, 0.17, 0.09], "gravel", 6)
        for f in (-1, 1):
            q = [(2.0, 0.45 * f, 2.75), (1.5, 1.15 * f, 2.6), (1.55, 1.05 * f, 1.5), (2.0, 0.5 * f, 1.7)]
            s.faces([q, q[::-1]], "seatgrey")
            s.tube([(2.9, 0.22 * f, 1.8), (3.6, 0.3 * f, 1.5)], [0.07, 0.02], "white", 4)


def flamingos(s):
    with s.detail(2):
        rng = np.random.default_rng(4)
        for _ in range(14):
            x, y = rng.uniform(-4, 4, 2)
            s.box(x - 0.03, x + 0.03, y - 0.03, y + 0.03, 0, 0.7, "pink")
            s.tube([(x - 0.3, y, 0.75), (x + 0.05, y, 0.85), (x + 0.25, y, 0.8)], [0.05, 0.17, 0.08], "pink", 5)
            s.tube([(x + 0.25, y, 0.85), (x + 0.4, y, 1.2), (x + 0.3, y, 1.4)], 0.035, "pink", 4)


ANIMALS = {"giraffe": giraffe, "zebra": zebra, "antelope": antelope, "rhino": rhino, "elephant": elephant, "flamingos": flamingos}


def graze(m, city, name, x, y, wide, count, seed=1):
    """Animals here and there in a yard."""
    rng = np.random.default_rng(seed + int(abs(x)))
    for _ in range(count):
        p = np.array([x, y]) + rng.uniform(-1, 1, 2) * wide
        m.place(m.part(name, ANIMALS[name]), *p, city.ground(*p), rng.uniform(0, 360), rng.uniform(0.85, 1.05))


def tram(s, paint="green", roof="white", cars_=3):
    """An open tour tram: a cab and its cars."""
    s.box(-0.2, 3.6, -1.1, 1.1, 0.5, 2.5, paint)
    s.box(2.4, 3.66, -1.0, 1.0, 1.4, 2.3, "canopy")
    for k in range(cars_):
        x = -5.4 - 8.0 * k
        s.box(x - 3.4, x + 4.4, -1.15, 1.15, 0.45, 1.25, paint)
        s.box(x - 3.5, x + 4.5, -1.3, 1.3, 2.75, 2.9, roof)
        with s.detail(1):
            for u in np.linspace(-3.2, 4.2, 5):
                for v in (-1.1, 1.1):
                    s.box(x + u - 0.05, x + u + 0.05, v - 0.05, v + 0.05, 1.25, 2.75, "steel")


def bus(s, paint="legoyellow"):
    """An open-topped double-deck tour bus."""
    s.box(-5.0, 5.0, -1.25, 1.25, 0.4, 3.3, paint)
    s.box(-4.9, 5.03, -1.28, 1.28, 1.6, 2.5, "canopy")
    s.box(-5.0, 5.0, -1.25, 1.25, 3.3, 3.45, "dark")
    for y in (-1.25, 1.2):
        s.box(-5.0, 5.0, y, y + 0.05, 3.3, 4.2, paint)
    s.box(4.95, 5.0, -1.25, 1.25, 3.3, 4.2, paint)
