"""The Navy's piers on San Diego Bay and what lies at them in the 2024 aerial photo: Naval Base San Diego and the yards beside it, the
carrier's wharf at North Island, and the piers of Point Loma. All in the San Diego area's own metres."""
import math

import numpy as np
import shapely

from . import flattops, navy, yard
from .civic import rect
from .kit import Model, ccw, shrink

# What builds each kind of ship, its length and its beam at the water, and how high its deck's edge stands where the gangways reach it.
SHIPS = {
    "carrier": (flattops.carrier, 333, 42, 9.0), "assault": (flattops.assault, 257, 32, 8.0), "seabase": (flattops.seabase, 239, 50, 9.2), "oiler": (flattops.oiler, 226, 32, 12.6), "transport": (navy.transport, 214, 32, 7.0),
    "landing": (navy.landing, 187, 26, 12.6), "destroyer": (navy.destroyer, 155, 20, 7.4), "cruiser": (navy.cruiser, 173, 17, 7.8), "stealth": (navy.stealth, 183, 25, 8.6), "littoral": (navy.littoral, 129, 31, 10.2),
    "freedom": (flattops.freedom, 118, 17.5, 6.8), "submarine": (navy.submarine, 110, 10, 2.4), "drydock": (flattops.drydock, 136, 28, 14.5),
}

# Where each lies: the ship's middle, the way her bow points in degrees from east, her number, and what is being done to her.
BERTHS = {
    "assault": [(12138.1, -12546.9, 216.0, "2"), (12831.9, -13554.2, 215.5, "4"), (12917.9, -13692.2, 35.1, "8"), (13076.3, -14920.0, 186.0, "7")],
    "seabase": [(12199.5, -12607.3, 35.0, "5", dict(rust=True)), (11837.5, -12211.3, 57.6, "7")],
    "oiler": [(11780.7, -12171.8, 57.5, "208"), (7169.7, -10131.5, 339.9, "187", dict(deck="rustdeck")), (2191.0, -11324.4, 258.0, "204")],
    "destroyer": [(12435.9, -12630.1, 216.0, "73"), (12461.7, -12666.7, 216.0, "101"), (12791.8, -13511.9, 215.8, "106"), (12908.5, -13781.2, 36.1, "108", dict(tent=True)), (13215.5, -14411.9, 187.5, "91"),
                  (13014.2, -13414.9, 216.0, "102", dict(tent=True)), (12296.3, -12785.2, 216.0, "104"), (13299.2, -14887.2, 187.2, "118"), (13027.5, -14613.3, 5.7, "88"), (13293.8, -14825.0, 6.7, "115"), (12273.0, -12746.1, 36.0, "53")],
    "cruiser": [(12990.0, -14374.8, 187.5, "59"), (13207.4, -14349.7, 187.1, "57"), (13054.1, -14853.1, 187.1, "62")],
    "stealth": [(13027.0, -14676.6, 7.0, "1001")], "freedom": [(12053.4, -12310.4, 215.5, "21")],
    "littoral": [(11940.2, -12403.7, 215.5, "10"), (12434.1, -12979.5, 215.6, "12"), (12731.1, -12982.2, 35.6, "14", dict(covered=True)), (12736.5, -13047.2, 214.9, "16"), (12581.5, -13088.5, 35.1, "18"), (12581.4, -13158.7, 215.4, "20"),
                 (12890.9, -13232.8, 215.4, "24"), (13367.0, -15360.0, 184.0, "30")],
    "transport": [(12419.2, -12920.8, 35.2, "26"), (12833.1, -13184.9, 216.2, "20", dict(work=True)), (13145.4, -13621.2, 215.4, "25")],
    "landing": [(12650.2, -13318.2, 35.4, "42"), (13261.5, -14653.2, 186.7, "45"), (12689.7, -13374.0, 35.4, "47", dict(deck="rustdeck", work=True)), (13109.7, -13558.9, 216.0, "52")],
    "carrier": [(6889.3, -10004.3, 341.2, "70")], "submarine": [(2200.0, -11811.2, 25.5, "")], "drydock": [(2530.3, -12039.1, 23.4, "")],
}
NAMES = {"carrier": "aircraft carrier", "assault": "amphibious assault ship", "seabase": "expeditionary sea base", "oiler": "fleet oiler", "transport": "amphibious transport dock", "landing": "dock landing ship", "stealth": "stealth destroyer",
         "littoral": "littoral combat ship", "freedom": "littoral combat ship", "drydock": "floating dry dock"}

# Barges and working craft: what, where, which way, how long and wide.
BARGES = [("barracks", 13012.8, -13709.0, 34.6, 82, 23), ("barracks", 13042.8, -14354.0, 187.2, 78, 17), ("supply", 2243.9, -11913.1, 26.2, 97, 20), ("supply", 2399.3, -11843.2, 27.0, 48, 12), ("supply", 2478, -11990, 27, 46, 11), ("scow", 2401, -12134, 27, 30, 8), ("supply", 12250.3, -12435.0, 312.0, 73, 15),
          ("supply", 11948.0, -12054.6, 1.0, 77, 17), ("supply", 13125.0, -14018.5, 6.0, 80, 16), ("scow", 13252.3, -14810.0, 6.7, 44, 17), ("scow", 12536.9, -12610.2, 216.0, 33, 10), ("scow", 12947.6, -13470.2, 306.0, 36, 11),
          ("scow", 12430.3, -12617.5, 216.0, 9, 6), ("scow", 13237.1, -14422.6, 187.5, 9, 6), ("scow", 13203.3, -14337.0, 187.1, 9, 7), ("scow", 13018.0, -13429.3, 216.0, 9, 6), ("derrick", 12253.2, -12731.9, 36.0, 55, 23),
          ("scow", 13011, -15160, 12, 34, 20), ("scow", 13047, -15153, 14, 32, 22), ("scow", 13031, -15178, 14, 72, 18), ("scow", 13052, -15198, 14, 60, 14), ("scow", 13070, -15225, 14, 54, 26), ("scow", 13214, -15153, 7, 46, 18),
          ("scow", 13218, -15180, 7, 42, 20), ("scow", 13236, -15198, 7, 22, 14), ("scow", 13188, -15245, 128, 48, 20), ("scow", 13137, -13978, 42, 34, 9), ("scow", 13176, -13948, 42, 36, 9), ("house", 13332, -15250, 14, 158, 38), ("barracks", 13373, -15402, 5, 56, 24)]
TUGS = [(12019, -12158, 118, "red"), (12016, -12206, 40, "red"), (11990, -12242, 20, "gearyellow"), (12960, -13476, 40, "craneyellow"), (12780, -14012, 6, "red"), (6735, -9768, 60, "red")]

# The piers of the naval base: the middle line from the shore outwards, then how far the deck reaches to either side of it.
PIERS = {
    "1": ((12104.7, -12251.4), (11866.9, -12419.2), -2, 304, -10, 10), "2": ((12359.7, -12428.5), (12061.2, -12644.8), -20, 381, -15.5, 20), "3": ((12548.3, -12576.3), (12213.0, -12817.3), -4, 428, -10.5, 9.8),
    "4": ((12691.9, -12760.4), (12360.7, -12997.2), 5, 418, -10, 8.5), "5": ((12824.4, -12947.1), (12516.7, -13170.8), 4, 396, -10, 9.5), "6": ((12961.3, -13136.7), (12590.1, -13399.7), 8, 462, -18, 18.5),
    "7": ((13097.6, -13324.5), (12733.9, -13585.1), 12, 451, -13.6, 13.2), "8": ((13232.4, -13514.7), (12835.6, -13797.4), 12, 490, -18.4, 16), "10": ((13349.3, -14362.8), (12897.4, -14415.5), 8, 458, -19, 18),
    "12": ((13375.8, -14600.1), (12928.1, -14655.1), 8, 455, -18, 18.4), "13": ((13405.0, -14841.0), (12978.9, -14891.9), 8, 434, -19.6, 18.6),
}
TOP = 3.9  # the decks of the piers above the water


def decks():
    """Every pier's outline, by name."""
    out = {}
    for name, (a, b, near, far, low, high) in PIERS.items():
        a, b = np.array(a), np.array(b)
        u = (b - a) / np.linalg.norm(b - a)
        n = np.array([-u[1], u[0]])
        out[name] = ccw(np.array([a + u * s + n * t for s, t in ((near, low), (far, low), (far, high), (near, high))]))
    out["mole"] = ccw(np.array([(13084.5, -14143.6), (13105.9, -14141.2), (13107.8, -14157.8), (13194.8, -14147.8), (13268.0, -14139.4), (13269.3, -14153.0), (13088.1, -14174.9), (13084.6, -14168.1)]))
    out["mike"] = np.array([(2165.0, -11990.0), (2475.4, -11835.4), (2466.8, -11817.8), (2157.0, -11969.0)])
    out["november"] = np.array([(2120.6, -11835), (2261.8, -11769.8), (2265.1, -11776.7), (2273.2, -11772.7), (2262.0, -11749.9), (2120.6, -11818.5)])
    out["sierra"] = np.array([(2307.9, -12123.4), (2362.2, -12098.1), (2375.7, -12126.8), (2439.8, -12097.0), (2430.8, -12077.7), (2444.3, -12071.4), (2437.7, -12057.3), (2571.0, -11995.1), (2556.1, -11963.6), (2290.9, -12087.2)])
    out["fuel"] = np.array([(2111.3, -11401.9), (2119.9, -11401.6), (2135.6, -11401.0), (2134.7, -11404.8), (2140.7, -11406.2), (2135.9, -11432.9), (2143.4, -11434.7), (2194.3, -11210.3), (2187.8, -11208.8), (2178.1, -11243.8), (2176.0, -11243.4), (2149.2, -11369.6), (2143.1, -11368.2), (2137.2, -11393.8), (2050, -11397.1), (2050.7, -11403.0)])
    return {k: ccw(np.asarray(r, float)) for k, r in out.items()}


def outline(x, y, turn, long, beam, grow=0.0):
    a = math.radians(turn)
    c, s, l, b = math.cos(a), math.sin(a), long / 2 + grow, beam / 2 + grow
    return np.array([(x + c * u - s * v, y + s * u + c * v) for u, v in ((-l, -b), (l * 0.55, -b), (l * 0.82, -b * 0.6), (l, 0), (l * 0.82, b * 0.6), (l * 0.55, b), (-l, b))])


def moor(m, x, y, turn, long, beam, deck, quays, quiet=False):
    """Lines, fenders and gangways to the nearest pier, and an orange boom round the far side. In the ship's own frame."""
    a = math.radians(turn)
    u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    gaps = []
    for side in (1, -1):
        ray = shapely.LineString([np.array([x, y]) + v * side * beam * 0.4, np.array([x, y]) + v * side * (beam / 2 + 24)])
        near = min((shapely.Point(x, y).distance(shapely.intersection(ray, q)) for q in quays if q.intersects(ray)), default=None)
        if near is not None:
            gaps.append((near, side))
    if not gaps:
        return
    gap, side = min(gaps)
    edge = side * (gap + 0.9)
    touch = lambda p, q: any(d.covers(shapely.Point(np.array([x, y]) + u * p + v * q)) for d in quays)
    with m.detail(1):
        for s0, s1, w in ((0.47, 0.55, 0.12), (0.44, 0.34, 0.4), (0.36, 0.46, 0.8), (-0.47, -0.55, 0.8), (-0.46, -0.34, 0.9), (-0.3, -0.42, 0.98), (0.2, 0.3, 0.98)):
            p, q = np.array([s0 * long, side * w * beam / 2, deck + (1.5 if s0 > 0.4 else 0)]), np.array([s1 * long, edge, TOP + 0.5])
            if touch(q[0], q[1] + side * 0.4):
                mid = (p + q) / 2 - (0, 0, 0.9)
                m.beam(p, mid, 0.13, 0.13, "sand")
                m.beam(mid, q, 0.13, 0.13, "sand")
        for s in np.arange(-0.36, 0.4, 0.14):  # floating fenders between hull and pier
            if gap - beam / 2 > 0.8 and touch(s * long, edge):
                m.box(s * long - 3.4, s * long + 3.4, *sorted((side * (beam / 2 + 0.1), side * (gap - 0.05))), -0.4, 1.4, "rubber")
    if not quiet:
        for s in (-0.02, -0.4) if long > 100 else (0.0,):
            if touch(s * long, edge + side * 5):
                yard.brow(m, (s * long + 1.0, edge + side * 5, TOP + 0.7), (s * long, side * beam * 0.46, deck + 0.2))
        ring = [(long * 0.5 * math.cos(t) * 1.08, -side * (beam * 0.55 + 9 * math.sin(t))) for t in np.linspace(0.12, math.pi - 0.12, 13)]
        yard.boom(m, [(long * 0.54, edge - side * 1.2), *ring, (-long * 0.54, edge - side * 1.2)])


JETS = {  # what stands on the flight decks: the carrier's own wing, and a few guests on one of the assault ships
    "carrier": [("super", 74 + 11.4 * k, -10.5 + 0.35 * k, 65) for k in range(5)] + [("super", 98 + 11 * k, 9.5 - 0.35 * k, -62) for k in range(4)] + [("super", 38, -30, 100), ("super", -2, -31, 95), ("super", 50, -29, 100), ("growler", 26, -30, 98)]
               + [("lightning sea", -122, -27, 60), ("lightning sea", -109, -29, 62), ("super", -133, -24, 58), ("hawkeye folded", -146, 13, -20), ("greyhound folded", -128, 32, -100), ("seahawk folded", -8, 12, 12), ("seahawk folded", -100, 34, -90),
                  ("growler", -58, 32, -95), ("super", -44, 31.5, -95), ("super", -30, 31, -95)],
    "7": [("lightning", 74 + 13.4 * k, -10, 205) for k in range(4)] + [("osprey stowed", -70, -9, 170), ("seahawk folded", -86, -10, 200), ("stallion folded", -112, 6, 184)],
    "2": [("seahawk", -97, 8, 0)], "4": [], "8": [],
}


def fleet(city):
    outlines = decks()
    land = [shapely.Polygon(r) for r in outlines.values()]
    land.append(shapely.Polygon([(6640, -9957), (7470, -10257), (7440, -10350), (6600, -10050)]))  # the quay at North Island
    land.append(shapely.Polygon([(13440, -15440), (13090, -15480), (13090, -15560), (13460, -15520)]))
    for kind, berths in BERTHS.items():
        build, long, beam, deck = SHIPS[kind]
        for x, y, turn, text, *how in berths:
            words = dict(how[0]) if how else {}
            if kind in ("carrier", "assault"):
                words["stands"] = JETS[text if kind == "assault" else kind]
            m = Model(f"Navy {NAMES.get(kind, kind)} {text}".strip(), "boat", [outline(x, y, turn, long, beam)], near=2600, wash=[outline(x, y, turn, long, beam * (1.0 if kind != "assault" else 1.12), 2.0)])
            if kind == "assault":
                words["stern_lift"] = text != "8"
            with m.at(x, y, 0, turn):
                build(m, text, **words) if text else build(m)
                moor(m, x, y, turn, long, beam, deck, land, kind == "drydock")
            yield m


def derrick(m, long, wide):
    """A floating crane, its boom lowered over the bow."""
    flattops.scow(m, long, wide, False)
    m.box(-8, 6, -6, 6, 1.8, 7.5, "haze", "deckgrey")
    m.lathe([(4.6, 7.5), (4.2, 9.5)], "haze", 12, -2, 0)
    m.box(-8, 2, -3.6, 3.6, 9.5, 15, "domewhite", "aluminium")
    for f in (-1, 1):
        m.beam((2, f * 2.4, 10), (43, f * 0.8, 21), 0.9, 1.2, "boxtan")
        m.beam((-4, f * 2.4, 15), (-3, 0, 27), 0.6, 0.6, "boxtan")
    m.beam((-3, 0, 27), (43, 0, 21.4), 0.2, 0.2, "dark")
    with m.detail(1):
        for k in range(1, 10):
            t = k / 10
            m.beam((2 + 41 * t, -2.4 + 1.6 * t, 10 + 11 * t), (2 + 41 * (t + 0.05), 2.4 - 1.6 * t, 10 + 11 * (t + 0.05)), 0.25, 0.25, "boxtan")


def craft(city):
    """Barges, support ships and tugs, in groups that lie near each other."""
    groups = {}
    for item in BARGES:
        groups.setdefault((round(item[1] / 400), round(item[2] / 400)), []).append(item)
    for item in TUGS:
        groups.setdefault((round(item[0] / 400), round(item[1] / 400)), []).append(("tug", *item))
    for k, group in enumerate(groups.values()):
        m = Model(f"Harbor craft {k + 1}", "boat", near=1500)
        for what, x, y, turn, *size in group:
            if what == "tug":
                m.clear.append(outline(x, y, turn, 28, 10))
                m.place(m.part("tug " + size[0], lambda s, c=size[0]: yard.tugboat(s, c)), x, y, 0, turn)
                m.wash.append(outline(x, y, turn, 28, 10.5, 0.5))
                continue
            m.clear.append(outline(x, y, turn, *size))
            m.wash.append(outline(x, y, turn, *size, 0.6))
            with m.at(x, y, 0, turn):
                if what == "barracks":
                    flattops.barracks(m, *size)
                elif what == "supply":
                    flattops.supplyship(m, *size, "haze" if size[0] < 75 else "domewhite", 1 if size[0] < 60 else -1)
                elif what == "derrick":
                    derrick(m, *size)
                elif what == "house":  # a covered dock: a long white roof on a barge
                    a, b = size[0] / 2, size[1] / 2
                    m.box(-a, a, -b, b, -1, 2.5, "pontoon", "deckgrey")
                    m.box(-a + 2, a - 2, -b + 4, b - 4, 2.5, 17, "shed", "photo")
                    m.solid(rect(-a, a, -b, b), -1, 17)
                    with m.detail(1):
                        for x0 in np.arange(-a + 8, a - 4, 12):
                            for f in (-1, 1):
                                m.beam((x0, f * (b - 3.9), 2.5), (x0, f * (b - 3.9), 17), 0.5, 0.3, "trim")
                        m.faces([[(a - 1.95, -b + 8, 2.6), (a - 1.95, b - 8, 2.6), (a - 1.95, b - 8, 14), (a - 1.95, -b + 8, 14)]], "door")
                else:
                    flattops.scow(m, *size, size[0] > 14 and int(x) % 3 > 0)
        yield m


# Gear on the piers as the photo shows it: rows of containers and trailers along the edges, and the yellow cranes.
CRANES = {"1": [(120, 2, 140)], "2": [(322, 12, 60), (166, 11, 200)], "3": [(36, 4, 20), (243, -2, 150), (310, -2, 170)], "4": [], "5": [(260, 4, 30)], "6": [(118, 4, 200), (330, -6, 160)], "7": [(270, 7, 230)], "8": [(388, -6, 150), (300, 8, 40)],
          "10": [(43, 0, 20), (146, 11, 70)], "12": [(120, -12, 40)], "13": [(100, 4, 280), (150, -10, 120)]}


def piers(city):
    for name, ring in decks().items():
        m = Model(f"Naval pier {name}", near=2000, clear=[shrink(ring, 1.0)] if name in PIERS else ())  # the submarine base has buildings on its piers
        yard.deckway(m, ring, TOP, -1.4)
        if name in PIERS:
            a, b, near, far, low, high = PIERS[name]
            a, b = np.array(a), np.array(b)
            u = (b - a) / np.linalg.norm(b - a)
            n = np.array([-u[1], u[0]])
            turn = math.degrees(math.atan2(u[1], u[0]))
            rng = np.random.default_rng(100 + int(name))
            busy = [(s, t) for s, t, _ in CRANES[name]]
            for edge in (low + 4.2, high - 4.2):
                s = near + 16.0
                while s < far - 12:
                    kind = ("boxgreen", "boxgreen", "boxtan", "boxgrey", "boxblue", "office", "van", "pickup", "generator", "forklift", "boxred", "pickup", "seventon")[rng.integers(13)]
                    long = 14 if kind == "office" else 8
                    if rng.random() < 0.62 and all(abs(s - p) > 12 or abs(edge - q) > 9 for p, q in busy):
                        p = a + u * (s + long / 2) + n * (edge + rng.normal(0, 0.5))
                        yard.put(m, city, kind, *p, turn + rng.normal(0, 1.5), TOP)
                        if kind.startswith("box") and rng.random() < 0.3:
                            yard.put(m, city, "boxgrey", *p, turn, TOP + 2.6)
                    s += long + rng.uniform(1, 12)
            for s, t, way in CRANES[name]:
                yard.put(m, city, "crane" if s % 2 else "crane low", *(a + u * s + n * t), turn + way, TOP)
            for s in np.arange(near + 30, far, 70):  # lamps down the middle
                p = a + u * s + n * (low + high) / 2
                m.place(m.part("mast", yard.mast(16)), *p, TOP)
        yield m


# The boom of floats that keeps strange boats out, from the coast of the shipyards to the last pier.
BARRIER = [(11690, -12405), (11832, -12440), (11790, -12518), (11927, -12726), (12065, -12901), (12215, -13083), (12377, -13251), (12497, -13458), (12615, -13651), (12735, -13858), (12790, -14051), (12807, -14183), (12865, -14326), (12890, -14613), (12958, -14960), (12972, -15102), (13200, -15102),
           (13380, -15098), (13430, -15120)]


def barrier(city):
    def link(s):
        s.beam((-2.4, 0, 0.25), (2.4, 0, 0.25), 1.6, 0.7, "coastorange")
        with s.detail(1):
            s.box(-0.1, 0.1, -1.4, 1.4, 0.3, 1.5, "haze")
            s.faces([[(-2.9, 0, 0.5), (2.9, 0, 0.5), (2.9, 0, 2.1), (-2.9, 0, 2.1)]], "mesh")
    line = [np.array(BARRIER[0], float)]
    for a, b in zip(BARRIER, BARRIER[1:]):
        a, b = np.array(a, float), np.array(b, float)
        long = np.linalg.norm(b - a)
        out = np.array([(b - a)[1], -(b - a)[0]]) / long
        n = max(2, round(long / 5.9))
        out *= -1 if -14990 < b[1] < -14200 else 1
        for k in range(1, n + 1):  # each stretch sags with the tide
            t = k / n
            line.append(a + (b - a) * t - out * long * 0.13 * math.sin(math.pi * t))
    for k in range(0, len(line) - 1, 70):
        part = line[k:k + 71]
        m = Model(f"Harbor barrier {k // 70 + 1}", "boat", near=900)
        for a, b in zip(part, part[1:]):
            m.place(m.part("link", link), *((a + b) / 2), 0, math.degrees(math.atan2(*(b - a)[::-1])))
        yield m


def everything(city):
    yield from piers(city)
    yield from fleet(city)
    yield from craft(city)
    yield from barrier(city)
