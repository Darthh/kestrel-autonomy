"""What Florida Sim's towns are dressed with: balconies, covered walks, water tanks and washing in Cuba, porches, picket fences and window units in
the Keys, awnings, air conditioners, mailboxes and bushes in Florida. No survey has these. Each stands where the mapped buildings and streets leave
room for it, and which house has which is made up, the same way each time. build_florida.py puts them into the detail files of the tiles."""
import math
import zlib

import numpy as np
import shapely
from scipy.spatial import cKDTree

import beam_roads as br
from beam_landmarks import props

SPAN, TILE = 2000, 1000
NAMES = {name: k for k, name in enumerate(props.PROPS)}
STREETS = (br.SERVICE, br.LOCAL, br.STREET, br.AVENUE)  # and in Cuba the paths, as many lanes of Old Havana are closed to cars
CUBA, KEYS, MAINLAND = "cuba", "keys", "mainland"
GULF = "gulf"                   # Hormuz Sim, all of it


def region(north):
    """The part of the map that lies so many metres north of its middle, as cityFragment in beam.glsl has it."""
    return CUBA if north < 0 else KEYS if north < 95000 else MAINLAND


def metres(words):
    """Positions on a tile in metres east and south of its middle."""
    return (np.asarray(words, float) / 65535 - 0.5) * SPAN


def signed(words):
    return np.asarray(words, "<u2").view("<i2") / 10


def buildings(prisms, rings, points, east=0.0, south=0.0, span=SPAN):
    """(outline, base, top, rise of its roof, plain, the page's seed for its looks) of each building, but not of what only the simulator meets."""
    ring = point = 0
    places = (points / 65535 - 0.5) * span + (east, south)
    for head, _, base, top in prisms:
        loops = int(head) & 127
        first, count = point, int(rings[ring])
        point += int(rings[ring:ring + loops].sum())
        ring += loops
        if head >> 7 & 1:
            continue
        x, y = (int(v) for v in points[first])
        seed = 0 if head >> 15 else 1 + ((x * 73856093 & 0xFFFFFFFF) ^ (y * 19349663 & 0xFFFFFFFF)) % 255  # beam-model.ts
        z0, z1 = signed([base, top])
        yield places[first:first + count], float(z0), float(z1), (int(head) >> 8 & 127) / 10 if not head >> 15 else 0.0, bool(head >> 15), seed


def luck(seed, k):
    """hash(vec3(seed, k, 7)) of beam.glsl, by which a building's bays are as wide as they are."""
    x, y, z = (v % 1 for v in (seed * 0.1031, k * 0.1030, 7 * 0.0973))
    d = x * (y + 33.33) + y * (x + 33.33) + z * (z + 33.33)
    return (x + y + 2 * d) * (z + d) % 1


class Tile:
    """One tile's houses and streets, and what is put there."""
    def __init__(self, block, detail, north, tall=(), seed=0):
        raw = zlib.decompress(block)
        head = np.frombuffer(raw, "<u4", 12)
        words = np.frombuffer(raw, "<u2", int(head[:9] @ np.array((4, 1, 2, 3, 4, 3, 4, 2, 3))), head.nbytes)
        cuts = np.cumsum(head[:3] * (4, 1, 2))
        self.homes = [*buildings(words[:cuts[0]].reshape(-1, 4), words[cuts[0]:cuts[1]], words[cuts[1]:cuts[2]].reshape(-1, 2)), *tall]
        at, side = head.nbytes + words.nbytes + 2 * int(head[9]), int(head[10])
        steps = np.frombuffer(raw, "<i2", side * side, at).reshape(side, side).astype(int)
        steps[:, 0] = np.cumsum(steps[:, 0])
        self.ground = np.cumsum(steps, axis=1) / 10
        wide = int(head[11])
        self.shore = np.frombuffer(raw, np.uint8, wide * wide, at + 2 * side * side).reshape(wide, wide)
        self.raw = zlib.decompress(detail)
        counts = np.frombuffer(self.raw, "<u4", 9)
        self.words = np.frombuffer(self.raw, "<u2", int(counts[:8] @ np.array((2, 5, 2, 1, 6, 1, 3, 7))), counts.nbytes)
        self.counts, self.where = counts, region(north)
        self.rng, self.found = np.random.default_rng(seed), []
        self.roads()
        self.shapes = shapely.polygons([shapely.linearrings(ring) for ring, *_ in self.homes]) if self.homes else np.array([])
        self.tree = shapely.STRtree(self.shapes)

    def roads(self):
        """Points along the streets on the ground, how far the asphalt reaches from each, and the kind of street."""
        areas, ribbons = int(self.counts[0]) * 2, int(self.counts[1]) * 5
        points, at, wide, kinds = metres(self.words[areas + ribbons:areas + ribbons + 2 * int(self.counts[2])].reshape(-1, 2)), [], [], []
        first = 0
        for n, code, left, right, _ in self.words[areas:areas + ribbons].reshape(-1, 5):
            line = points[first:first + int(n)]
            first += int(n)
            if (code & 15 in STREETS or code & 15 == br.PATH and self.where == CUBA) and not code & 1024 and n > 1:
                long = np.hypot(*np.diff(line, axis=0).T)
                along = np.concatenate([[0], np.cumsum(long)])
                u = np.arange(0, along[-1], 3.0)
                at.append(np.column_stack([np.interp(u, along, line[:, k]) for k in (0, 1)]))
                wide.append(np.full(len(u), max(left, right) / 50))
                kinds.append(np.full(len(u), code & 15))
        self.lanes = cKDTree(np.concatenate(at)) if at else None
        self.wide, self.kinds = (np.concatenate(v) if v else np.zeros(0) for v in (wide, kinds))

    def height(self, x, y):
        u, v = np.clip((np.array([x, y]) + 500) / 10 + 1, 0, 101)
        i, j = int(u), int(v)
        u, v = u - i, v - j
        g = self.ground
        return (g[j, i] * (1 - u) + g[j, i + 1] * u) * (1 - v) + (g[j + 1, i] * (1 - u) + g[j + 1, i + 1] * u) * v

    def put(self, name, at, out=(1.0, 0.0), z=None, scale=1.0, probe=0.0, room=0.0):
        """A thing at a place that looks along `out`. It stays away if a building lies `probe` metres before it, or, on the ground, if a street or
        water is within `room` of it."""
        self.found.append((NAMES[name], float(at[0]), float(at[1]), z, math.atan2(-out[1], out[0]), scale, at[0] + out[0] * probe, at[1] + out[1] * probe, room))

    def dress(self):
        for home, shape in zip(self.homes, self.shapes):
            ring, base, top, *_ = home
            if self.rng.random() < 0.97 and top - base > 2.2 and shape.area > 24 and (not home[4] or self.where == GULF):
                {CUBA: self.cuban, GULF: self.gulf}.get(self.where, self.floridian)(home, shape)
        return self.pack()

    def walls(self, ring):
        """(start, unit vector along, unit vector outwards, length, metres to the asphalt or None, kind of street) of each wall, from the end at
        which the page starts to count its bays."""
        ends = np.roll(ring, -1, axis=0)
        step = ring - ends
        long = np.hypot(*step.T)
        for a, d, n in zip(ends, step, long):
            if n < 2.2:
                continue
            along = d / n
            out = np.array([-along[1], along[0]])  # the outline runs with its inside on the right in this frame, and this walks it backwards
            room = kind = None
            if self.lanes:
                far, k = self.lanes.query(a + d / 2 + out * 2, distance_upper_bound=22)
                if np.isfinite(far):
                    way = self.lanes.data[k] - (a + d / 2)
                    if way @ out > 0.72 * np.hypot(*way):
                        room, kind = way @ out - self.wide[k], self.kinds[k]
            yield a, along, out, float(n), room, kind

    def on_roof(self, shape, count, margin=1.8):
        inner = shape.buffer(-margin)
        if inner.is_empty:
            return []
        x0, y0, x1, y1 = inner.bounds
        some = self.rng.uniform((x0, y0), (x1, y1), (10 * count, 2))
        return some[shapely.contains_xy(inner, some)][:count]

    def cuban(self, home, shape):
        ring, base, top, rise, _, seed = home
        rng, high, size = self.rng, top - base, shape.area
        floors = max(1, round(high / 3.5))
        storey, b = high / floors, luck(seed, 2)
        modern = high > 14 and b < 0.3 or high > 38
        hung, walked = rng.random() < 0.62, rng.random() < 0.22
        kind = "balcony" if seed % 2 else "balcony2"
        for a, along, out, long, room, street in self.walls(ring):
            bays = max(1, round(long / (2.6 + 2 * b)))
            wide, covered = long / bays, False
            at = lambda k: a + along * (k + 0.5) * wide
            if room is not None and walked and room > 3.3 and long > 3.4 and size < 1500 and storey > 2.8:
                n = int(long / 3.4)
                scale = min(1.12, max(0.8, storey / 4.1))
                n = int(long / (3.4 * scale))
                for k in range(n):
                    self.put("arcade", a + along * (long / 2 + (k - (n - 1) / 2) * 3.4 * scale), out, base, scale, 3.3, 0.0)
                covered = True
            if modern:
                continue
            if room is not None and hung and floors > 1 and wide > 2.3:
                for f in range(2 if covered else 1, min(floors, 6)):
                    skip = rng.integers(2) if rng.random() < 0.35 else -1
                    for k in range(bays):
                        if k % 2 != skip and rng.random() < 0.9:
                            self.put(kind, at(k), out, base + f * storey + 0.08, min(1.0, storey / 3.35, wide / 2.7), 1.4)
            elif rng.random() < 0.12:
                self.put("windowunit", a + along * wide * rng.integers(1, bays) if bays > 1 else a + along * 0.6, out, base + rng.integers(floors) * storey, 1.0, 0.8)
            if room is not None and not covered and street in (br.STREET, br.AVENUE) and high > 3.2 and rng.random() < 0.2:
                self.put("awning2" if seed % 3 else "awning", at(rng.integers(bays)), out, base, 0.95, 1.6)
        if rise or size > 6000 or high < 2.8:  # the page lays what is within 2.5 m of the ground on the ground
            return
        flat = [("cistern" if rng.random() < 0.3 else "watertank", 0.72), ("stairhut", 0.42 if high > 5 and size > 80 else 0), ("laundry", 0.22 if size > 60 else 0), ("watertank", 0.6 if size > 190 else 0),
                ("rooftop", 0.5 if size > 700 else 0)]
        spots = self.on_roof(shape, len(flat))
        turn = np.array(ring[1] - ring[0]) / max(0.1, math.dist(ring[0], ring[1]))
        kept = []
        for (name, share), p in zip(flat, spots):
            if rng.random() < share and all(math.dist(p, q) > 3.4 for q in kept):
                kept.append(p)
                self.put(name, p, turn, top)

    def gulf(self, home, shape):
        """Flat roofs with their stair hut, water tanks and air conditioners, units on the walls of older blocks, shops under awnings, and oleanders
        round the villas."""
        ring, base, top, rise, _, seed = home
        seed, rng, high, size = int(seed), self.rng, top - base, shape.area
        villa = size < 700 and high < 11
        fronts = [w for w in self.walls(ring) if w[4] is not None]
        front = max(fronts, key=lambda w: w[3] - w[4]) if fronts else None
        if not rise and high > 2.8:
            turn = np.array(ring[1] - ring[0]) / max(0.1, math.dist(ring[0], ring[1]))
            flat = [("stairhut", 0.8 if high > 5 and size > 90 else 0), ("cistern", 0.55), ("watertank", 0.5)] + [("rooftop", 0.85)] * (0 if villa else min(44 if size < 20000 else 170, 1 + round(size / 300)))
            if villa:
                flat += [("condenser", 0.6)] * 2 + [("dish", 0.35)]
            kept = []
            for (name, share), p in zip(flat, self.on_roof(shape, len(flat), 1.8 if villa else 2.6)):
                if rng.random() < share and all(math.dist(p, q) > (3.0 if villa else 5.2 if size < 20000 else 14) for q in kept):
                    kept.append(p)
                    self.put(name, p, turn, top, 1.0 if villa else rng.choice([1.6, 2.2, 3.0] if size > 20000 else [0.75, 1.0, 1.3]))
        if 11 < high < 40 and seed % 3 == 0:  # older flats, with a unit in the wall of many a room
            floors = max(1, round(high / 3.5))
            for a, along, out, long, _, _ in self.walls(ring):
                for f in range(1, min(floors, 8)):
                    for u in np.arange(1.6, long - 1, 4.4):
                        if rng.random() < 0.3:
                            self.put("windowunit", a + along * u, out, base + f * high / floors, 1.0, 0.8)
        if villa:
            if front and front[3] > 7 and 3.4 < front[4] < 15 and seed % 4:  # its wall by the street, with a gate, and a shade for the car behind
                a, along, out, long, room, _ = front
                edge, n = room - 0.9, int(long / 2 // 3.0) + 1
                for k in range(-n, n + 1):
                    if k:
                        self.put("gardenwall", a + along * (long / 2 + 3.0 * k + math.copysign(0.7, k)) + out * edge, out, None, 1.0, 0.0, 0.1)
                self.put("gateway", a + along * long / 2 + out * edge, out, None, 1.0, 0.0, 0.1)
                if edge > 7 and rng.random() < 0.6:
                    self.put("carshade", a + along * long * 0.8 + out * (edge - 3.4), out, None, 1.0, 0.0, 0.5)
            for a, along, out, long, _, _ in self.walls(ring):
                for _ in range(rng.integers(0, 2) if long > 5 else 0):
                    self.put(("shrub", "shrub2", "flowers")[rng.integers(3)], a + along * rng.uniform(0, long) + out * rng.uniform(1.0, 2.0), (math.cos(seed), math.sin(seed)), None, rng.choice([0.9, 1.2, 1.5]), 0.0, 0.6)
        elif front and front[4] > 1.8 and high < 40 and front[3] > 6 and rng.random() < 0.45:
            a, along, out, long, _, _ = front
            n = min(9, int(long / 4.2))
            for k in range(n):
                self.put("awning" if seed % 2 else "awning2", a + along * long * (k + 0.5) / n, out, base, 1.0, 1.8)

    def floridian(self, home, shape):
        ring, base, top, rise, _, seed = home
        rng, high, size = self.rng, top - base, shape.area
        keys, house = self.where == KEYS, size < 420 and high < 9
        fronts = [w for w in self.walls(ring) if w[4] is not None]
        front = max(fronts, key=lambda w: w[3] - w[4]) if fronts else None
        if not rise and size > 160 and high > 3.4:
            turn = np.array(ring[1] - ring[0]) / max(0.1, math.dist(ring[0], ring[1]))
            kept = []
            for p in self.on_roof(shape, min(10, max(1, round(size / 330))), 2.6):
                if all(math.dist(p, q) > 6 for q in kept):
                    kept.append(p)
                    self.put("rooftop", p, turn, top, rng.choice([0.75, 1.0, 1.25]))
        if house and size > 45:
            for a, along, out, long, room, _ in self.walls(ring):
                side = not front or a is not front[0]
                if side and rng.random() < 0.3:
                    self.put("condenser", a + along * rng.uniform(0.8, max(0.9, long - 0.8)) + out * 0.75, out, None, 1.0, 0.4, 0.6)
                elif side and keys and rng.random() < 0.25:
                    self.put("windowunit", a + along * long * rng.uniform(0.2, 0.8), out, base, 1.0, 0.8)
                for _ in range(rng.integers(0, 3) if long > 4 else 0):
                    self.put(("shrub", "shrub2", "flowers" if keys or seed % 5 == 0 else "shrub")[rng.integers(3)], a + along * rng.uniform(0, long) + out * rng.uniform(0.9, 1.5), (math.cos(seed), math.sin(seed)), None, rng.choice([0.7, 0.9, 1.15, 1.4]), 0.0, 1.2)
            if front:
                a, along, out, long, room, street = front
                porch = long > 5.4 and room > 4.2 and rng.random() < (0.62 if keys else 0.14)
                if porch:
                    self.put("porch", a + along * long / 2, out, base, min(1.25, high / 3.5, max(0.85, long / 6.5)), 3.2)
                edge = room - 0.9  # by the pavement
                if edge > (4.2 if porch else 2.4) and edge < 14:
                    if keys and rng.random() < 0.5:
                        for k in range(-3, 4):
                            if k:  # the gate is before the door
                                self.put("picket", a + along * (long / 2 + 2.4 * k) + out * (edge - 1.2), out, None, 1.0, 0.0, 0.4)
                    if street == br.LOCAL and rng.random() < (0.3 if keys else 0.65):
                        self.put("mailbox", a + along * long * 0.75 + out * edge, out, None, 1.0, 0.0, 0.1)
                    if rng.random() < 0.3:
                        self.put("wheeliebin", a + along * long * 0.15 + out * edge, out, None, 1.0, 0.0, 0.1)
            return
        if front:
            a, along, out, long, room, street = front
            if room > 1.8 and high < 12 and long > 6 and street != br.LOCAL and rng.random() < 0.5:
                kind, n = "awning" if seed % 3 == 0 else "awning2", min(8, int(long / 4.2))
                for k in range(n):
                    self.put(kind, a + along * long * (k + 0.5) / n, out, base, 1.0, 1.8)
        if size > 500 and not house:
            for a, along, out, long, room, _ in self.walls(ring):
                if room is None and long > 8 and rng.random() < 0.3:
                    self.put("dumpster", a + along * rng.uniform(2, long - 2) + out * 1.4, out, None, 1.0, 1.2, 0.8)
                    break

    def streets(self):
        """Benches and bins along the larger streets, where there are houses."""
        if not self.lanes or not self.homes:
            return
        some = np.flatnonzero(np.isin(self.kinds, (br.STREET, br.AVENUE)))[::13]
        for k in some[self.rng.random(len(some)) < 0.4]:
            if k + 1 < len(self.wide) and math.dist(self.lanes.data[k], self.lanes.data[k + 1]) < 4:
                d = (self.lanes.data[k + 1] - self.lanes.data[k]) / 3
                side = np.array([-d[1], d[0]]) / max(0.1, np.hypot(*d)) * self.rng.choice([-1, 1])
                p = self.lanes.data[k] + side * (self.wide[k] + 1.1)
                if len(self.tree.query(shapely.Point(p), predicate="dwithin", distance=14)):
                    self.put("seat" if self.rng.random() < 0.55 else "wheeliebin", p, -side, None, 1.0, 0.0, 0.5)

    def pack(self):
        """The tile's detail file with all this in it."""
        self.streets()
        old = int(self.counts[4])
        first = int(self.counts[:4] @ np.array((2, 5, 2, 1)))
        things = self.words[first:first + 6 * old].reshape(-1, 6)
        if self.found:
            new = np.array([(k, x, y, np.nan if z is None else z, turn, scale, px, py, room) for k, x, y, z, turn, scale, px, py, room in self.found])
            keep = (np.abs(new[:, 1:3]) < TILE / 2).all(axis=1)
            low = np.isnan(new[:, 3])
            tight = new[:, 6:8]
            if len(self.shapes):
                hit = np.unique(self.tree.query(shapely.points(tight), predicate="within")[0])
                check = np.ones(len(new), bool)
                check[(new[:, 6] == new[:, 1]) & (new[:, 7] == new[:, 2]) & ~low] = False  # what stands on a roof is inside
                hit = hit[check[hit]]
                keep[hit] = False
            if self.lanes:
                far, k = self.lanes.query(new[:, 1:3], distance_upper_bound=30)
                near = np.isfinite(far)
                keep[low & near & (far - np.where(near, self.wide[np.minimum(k, len(self.wide) - 1)], 0) < new[:, 8])] = False
            wide = len(self.shore)
            u, v = np.clip((new[:, 1:3] + 500) / TILE * wide, 0, wide - 1).astype(int).T
            keep[low & (self.shore[v, u] > 40)] = False
            new = new[keep]
            z = np.array([self.height(x, y) if np.isnan(h) else h for _, x, y, h in new[:, :4]])
            packed = np.column_stack([new[:, 0], np.rint((new[:, 1:3] / SPAN + 0.5) * 65535), np.rint(z * 10) % 65536, np.rint(new[:, 4] / math.tau * 256) % 256 * 256, np.rint(new[:, 5] * 256)]) if len(new) else np.zeros((0, 6))
            things = np.concatenate([things, packed.astype(np.int64).astype("<u2")])
        # By squares of 250 m, then by kind, as beam-detail.ts expects.
        cell = np.floor(metres(things[:, 1:3]) / 250)
        things = things[np.lexsort((things[:, 2], things[:, 1], things[:, 0], -cell[:, 1], cell[:, 0]))]
        counts = self.counts.copy()
        counts[4] = len(things)
        rest = self.raw[counts.nbytes + 2 * (first + 6 * old):]
        return zlib.compress(counts.tobytes() + self.words[:first].tobytes() + things.astype("<u2").tobytes() + rest, 9)
