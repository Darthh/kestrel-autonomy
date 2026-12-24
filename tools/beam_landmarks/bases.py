"""San Diego's other bases as the 2024 aerial photo shows them: Naval Air Station North Island's ramps, hangars and magazines; the
amphibious base at Coronado; the Coast Guard's station by the airport; and the arcades of the Marine Corps Recruit Depot. All in the
San Diego area's own metres."""
import math

import numpy as np

from . import flattops, yard
from .civic import flag, rect
from .kit import Model, circle, shrink
from .miramar import block, gearline, ramps
from .places import arcade
from .squadrons import park, seahawk

# What stands where at North Island: (east, north, heading in degrees from east), fitted to its picture in the photo.
RAMP = {
    "seahawk": [(5232.0, -9240.5, 101), (5303.5, -9222.5, 104), (5327.5, -9215.4, 104), (5172.2, -9308.5, 107), (5185.5, -9361.5, 104), (5281.3, -9336.4, 104),
        (5304.9, -9330.5, 104), (5328.8, -9324.1, 107), (5353.5, -9318.4, 107), (5377.2, -9312.6, 104), (5240.5, -9401.9, 104), (5263.9, -9395.1, 107), (5312.0, -9383.1, 107),
        (5336.3, -9377.2, 107), (5427.0, -9191.2, 93), (5476.2, -9192.4, 90), (5501.4, -9190.7, 84), (5525.8, -9192.7, 93), (5550.2, -9189.9, 93), (5575.2, -9191.1, 87),
        (5451.1, -9257.1, 93), (5475.7, -9254.8, 93), (5500.3, -9255.4, 93), (5525.4, -9255.5, 90), (5550.2, -9255.3, 93), (5574.9, -9253.5, 93), (5458.3, -9309.5, 78),
        (5480.0, -9308.7, 90), (5529.3, -9308.2, 93), (5555.1, -9306.5, 93), (5571.3, -9113.0, 168), (5570.8, -9139.4, 180), (4908.1, -10136.4, 256), (4927.3, -10260.1, 259),
        (4952.0, -10267.2, 256), (4921.8, -10373.1, 256), (4946.6, -10380.3, 256), (4993.9, -10209.5, 73), (4889.7, -10297.1, 73), (4915.0, -10302.0, 76),
        (4939.6, -10309.5, 76), (4964.1, -10316.5, 73), (5033.9, -10294.8, -12), (4985.9, -10667.0, -30), (4970.8, -10690.2, -30), (5038.0, -10697.5, 147),
        (5215.9, -10822.8, -30), (5245.9, -10870.5, -30), (5234.6, -10893.0, -30), (5220.9, -10913.9, -30), (5279.3, -10920.8, -30), (5363.1, -10885.2, -30),
        (5349.9, -10906.2, -30), (5335.5, -10926.8, -30), (5322.7, -10948.4, -33), (5310.5, -10969.7, -30), (5407.5, -10913.3, -33), (5394.7, -10934.6, -30),
        (5723.0, -9128.0, 160), (5744.0, -9339.0, 155)],
    "seahawk folded": [(5272.0, -10828.0, -33), (5418.7, -10843.9, 78), (5479.9, -10883.6, 69), (3620.4, -10923.9, 155), (3612.0, -10934.6, 155), (3608.4, -10945.0, 155),
        (3602.5, -10950.5, 155), (3598.0, -10956.5, 155)],
    "carrier osprey spread": [(5162.1, -9818.3, 121), (5297.9, -9821.9, 121), (5332.3, -9881.7, 115), (5272.4, -9689.0, -60)],
    "carrier osprey": [(5229.5, -9779.9, 121), (5264.5, -9839.8, 115), (5365.9, -9862.3, 115), (5297.2, -9898.7, 115), (5541.8, -11110.8, 65), (5576.1, -11129.8, 59),
        (5507.5, -11170.6, 65), (5540.9, -11190.5, 65)],
    "osprey spread": [(5263.8, -9919.0, 121)],
    "kingair": [(5759.0, -10617.0, 156), (5747.6, -10639.4, 158), (5430.6, -9800.0, 211), (5569.6, -11036.4, 161), (4834.5, -10485.0, -12), (4876.0, -10500.5, -12),
        (4870.5, -10520.0, -12), (4865.0, -10539.0, -12)],
    "spartan": [(5792.4, -10646.9, 238)],
    "jetliner": [(5807.4, -10723.1, -30)],
    "hornet": [(3725.7, -10713.4, 155)],
    "hornet folded": [(3731.4, -10695.7, 158)],
    "stallion folded": [(3687.0, -10747.2, 160)],
    "hawkeye": [(3650.6, -11128.2, 145)],
    "hawkeye folded": [(3687.0, -11071.8, 145)],
    "stallion": [(3611.0, -10746.5, 160)],
    "carrier osprey stowed": [(5264.4, -9761.0, 115)],
}

# The hangars: a point in each, a point in front of its doors, its height, and how it is built.
HANGARS = [
    ((5320, -9450), (5300, -9250), 14.5, dict(back=26.0, stripe="navyblue", text="1", opened=(0.15, 0.45, 0.8))),
    ((5100, -9610), (5000, -9640), 14.0, dict(opened=(0.5,))), ((5110, -10120), (4950, -10120), 13.5, dict(ribs=5, stripe="navyblue", text="3", opened=(0.3, 0.7))), ((5060, -10330), (4900, -10330), 13.5, dict(ribs=8, text="4", stripe="red", opened=(0.2, 0.5, 0.8))),
    ((5050, -10590), (4980, -10660), 14.0, dict(stripe="gold", text="5", opened=(0.4,))), ((5740, -10940), (5640, -10960), 17.0, dict(wall="shedtan", door="doortan", arch=3.0, text="6", opened=(0.35, 0.6))),
    ((5670, -11060), (5570, -11080), 17.0, dict(wall="shedtan", door="doortan", arch=3.0, text="7", opened=(0.5,))), ((5870, -10780), (5780, -10790), 15.0, dict(wall="shedtan", door="doortan", opened=(0.3,))),
    ((5890, -10700), (5800, -10700), 13.0, dict(opened=(0.5,))), ((3710, -10865), (3780, -10890), 12.0, dict(opened=(0.4,))),
]
SHEDS = [((5680, -9140), 9.0), ((6230, -10910), 9.5), ((6060, -11410), 9.5), ((6202, -10995), 9.5), ((6174, -11078), 9.5), ((6146, -11161), 9.5), ((6118, -11244), 9.5), ((6090, -11327), 9.5), ((5480, -10760), 9.0), ((4950, -10520), 9.0), ((3630, -10985), 8.0), ((4060, -10020), 9.0)]
# Open ground where the map still has buildings that have gone.
APRONS = [np.array(p, float) for p in ([(5140, -9190), (5620, -9120), (5620, -9340), (5430, -9345), (5205, -9420), (5140, -9420)], [(5085, -9700), (5270, -9600), (5300, -9665), (5480, -9790), (5440, -9880), (5250, -9960), (5060, -9850)],
                                       [(4800, -10010), (5040, -10070), (4990, -10440), (4800, -10400)], [(5110, -10700), (5400, -10880), (5330, -11000), (5010, -10820)], [(3830, -10785), (3875, -10805), (3735, -11055), (3680, -11030)])]
SHELTERS = [(3840, -10810), (3795, -10880), (3786, -10903), (3741, -10974), (3727, -10996), (3712, -11021)]


def hangars(city):
    for k, (at, front, high, how) in enumerate(HANGARS):
        m = Model(f"North Island hangar {k + 1}", near=2400)
        ring = city.outline(*at, 1.5)
        yard.hangar(m, city, ring, front, high, **how)
        (x, y), turn, long, _ = yard.frame(ring, front)
        u = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
        n = np.array([u[1], -u[0]])
        gearline(m, city, np.array([x, y]) + n * 9, np.array([x, y]) + u * long + n * 9, max(3, int(long / 14)), 70 + k, turn=turn)
        yield m
    m = Model("North Island tiltrotor hangar", near=2400, clear=APRONS)  # newer than the map's outlines, some of which stand where it is open now
    a, b = np.array([5138.7, -9750.0]), np.array([5283.4, -9673.3])
    n = np.array([-(b - a)[1], (b - a)[0]]) / np.linalg.norm(b - a)
    yard.hangar(m, city, np.array([a, b, b + n * 47, a + n * 47]), (5280, -9830), 15.0, stripe="deckred", text="2", opened=(0.2, 0.55, 0.85), back=17.0, pockets=4)
    gearline(m, city, a - n * 9, b - n * 9, 9, 71, turn=28)
    yield m
    m = Model("North Island ribbed hangar", near=2400)  # the long one, under the cantilevered trusses
    ring = yard.strip((5204, -10715), (5396, -10830), 44)
    yard.hangar(m, city, ring, (5220, -10900), 13.5, ribs=14, pockets=6, opened=(0.1, 0.35, 0.6, 0.85))
    gearline(m, city, (5190, -10745), (5380, -10860), 14, 95, turn=-31)
    yield m
    groups = {}
    for (x, y), high in SHEDS:
        groups.setdefault((x // 400, y // 330), []).append((x, y, high))
    for k, group in enumerate(groups.values()):
        m = Model(f"North Island warehouse {k + 1}", near=1800)
        for x, y, high in group:
            block(m, city, x, y, high, "office" if high < 9.2 else "shed")
        yield m


def archhall(city):
    """Two halls side by side under black roofs that hang from white arches, beside the helicopters' ramp."""
    m = Model("North Island arch hangar", clear=[rect(5635, 5715, -9374, -9195)], near=3000)
    g = city.ground(5630, -9280)
    for y0, y1 in ((-9275, -9197), (-9372, -9296)):
        t = np.linspace(0, 1, 13)
        arc = lambda lift: [(y0 + (y1 - y0) * v, g + 11.0 + (7.5 + lift) * math.sin(math.pi * v)) for v in t]
        m.loft([[(x, y, z) for y, z in arc(0)] for x in (5638, 5712)], "stackblack", True, closed=False)
        for x, way in ((5638, -1), (5712, 1)):
            m.poly([(x, y0, g - 1), (x, y1, g - 1), *((x, y, z) for y, z in arc(0)[::-1])][::way], "shed")
            for k in range(10):
                y = y0 + 4 + (y1 - y0 - 8) * k / 10
                m.faces([[(x + way * (0.3 + 0.3 * (k % 2)), y, g), (x + way * (0.3 + 0.3 * (k % 2)), y + 7.1, g), (x + way * (0.3 + 0.3 * (k % 2)), y + 7.1, g + 10), (x + way * (0.3 + 0.3 * (k % 2)), y, g + 10)]], "openblack" if k == 4 else "door")
        for y in (y0, y1):
            m.faces([[(5638, y, g - 1), (5712, y, g - 1), (5712, y, g + 11), (5638, y, g + 11)]], "shed")
        for x in np.linspace(5640, 5710, 8):  # the arches stand clear of the roof
            m.tube([(x, y, z + 0.6) for y, z in arc(2.2)], 0.6, "tankwhite", 4)
            for y in (y0, y1):
                m.beam((x, y, g), (x, y, g + 11.6), 1.0, 1.0, "tankwhite")
        m.solid(rect(5638, 5712, y0, y1), g - 1, g + 17)
    m.box(5637, 5713, -9296, -9275, g - 1, g + 10.5, "office", "pale")
    m.solid(rect(5637, 5713, -9296, -9275), g - 1, g + 10.5)
    with m.detail(1):
        for x in np.linspace(5650, 5704, 6):
            m.box(x, x + 2.4, -9289, -9283, g + 10.5, g + 12.2, "pale", "gravel")
    return m


def shelters(city):
    """Round-topped shelters along the west ramp."""
    m = Model("North Island aircraft shelters", near=1800, clear=[circle(16, 12, *p) for p in SHELTERS])
    for x, y in SHELTERS:
        g = city.ground(x, y)
        with m.at(x, y, g, -32):
            t = np.linspace(0, math.pi, 13)
            arc = [(12.4 * math.cos(a), 11.6 * math.sin(a) ** 0.8) for a in t]
            m.loft([[(u, v, z) for v, z in arc] for u in (-11, 11)][::-1], "covertan", True, closed=False)
            m.poly([(-10.9, v, z) for v, z in arc][::-1], "covertan")
            with m.detail(1):
                for u in np.linspace(-11, 11, 5):
                    m.tube([(u, v * 1.005, z * 1.005) for v, z in arc], 0.14, "steel", 4)
            m.solid(rect(-11, 11, -10, 10), 0, 10)
    return m


def magazines(city):
    """The ammunition magazines in the south-west corner, under their mounds of earth."""
    rows = [(3414, -11734, 21.0, 4), (3553, -11737, 21.0, 5), (3447, -11784, 23.4, 8), (3427, -11861, 26.8, 7)]
    for k, (x0, y, step, count) in enumerate(rows):
        m = Model(f"North Island magazines {k + 1}", near=1600)
        for i in range(count):
            yard.igloo(m, city, x0 + step * i, y - 0.045 * step * i * (k == 1), -91.5, 27, step * 0.98, 5.2)
        yield m
    m = Model("North Island long magazine", near=1600)
    for x0, x1, y in ((3438, 3616, -11984), (3440, 3508, -12064), (3512, 3695, -12072)):
        g = city.ground((x0 + x1) / 2, y)
        a, b = (x0, x1), (y - 14, y + 16)
        low = [(a[0], b[0], g - 0.3), (a[1], b[0], g - 0.3), (a[1], b[1], g - 0.3), (a[0], b[1], g - 0.3)]
        high = [(a[0] + 9, b[0] + 1, g + 5.4), (a[1] - 9, b[0] + 1, g + 5.4), (a[1] - 9, b[1] - 12, g + 5.4), (a[0] + 9, b[1] - 12, g + 5.4)]
        m.loft([low, high], "scrub")
        m.poly(high, "scrub")
        m.box(a[0] + 6, a[1] - 6, b[0] - 0.6, b[0] + 0.4, g - 0.5, g + 5.8, "concrete")
        with m.detail(1):
            for x in np.arange(a[0] + 14, a[1] - 12, 13):
                m.box(x, x + 4, b[0] - 0.75, b[0] - 0.6, g, g + 3.4, "trim")
        m.solid(rect(a[0] + 5, a[1] - 5, b[0], b[1] - 8), g - 1, g + 5)
    yield m


def northisland(city):
    yield from ramps(city, "North Island", RAMP)
    yield from hangars(city)
    yield archhall(city)
    yield shelters(city)
    yield from magazines(city)
    m = Model("North Island control tower", clear=[circle(10, 12, 5046.5, -10521.7)], near=4000)
    yard.tower(m, city, 5046.5, -10521.7, 41, 5.0, "tankwhite", 8, 22.5, 1.6)
    yield m
    m = Model("North Island fuel tanks", near=2200)
    for x, y in ((4265.8, -9606.8), (4240, -9631), (4215, -9657), (4248, -9685)):
        m.clear.append(circle(11, 16, x, y))
        yard.storage(m, x, y, city.ground(x, y), 8.8, 11.5)
    yield m
    m = Model("North Island tank farm", near=2200)
    for x, y, r in ((5597, -10382, 9.2), (5638, -10375, 9.2), (5605, -10546, 12.0), (5624, -10583, 12.0)):
        m.clear.append(circle(r + 2, 16, x, y))
        yard.storage(m, x, y, city.ground(x, y), r, 9.5)
        if r > 10:
            m.dome(r, 5.0, city.ground(x, y) + 9.5, "domewhite", 20, x, y, 4)
    yield m
    for k, part in enumerate(([(5230, -9400), (5418, -9360), (5625, -9180), (5625, -9385), (5440, -9130)], [(5040, -10050), (5010, -10240), (4985, -10440)], [(5110, -10660), (5400, -10870), (5500, -10880)], [(5800, -10650), (5790, -10800), (5660, -10990), (5600, -11170)])):
        m = Model(f"North Island floodlights {k + 1}", near=1500)
        yard.masts(m, city, part)
        yield m
    m = Model("North Island windsock", near=700)
    yard.windsock(m, city, 4620, -10650)
    yield m


# Coronado's finger piers, from the shore outwards, and what lies between them: what, where, which way, how long and wide.
FINGERS = [((9132, -13427.5), (9078, -13371)), ((9224.5, -13345), (9151.5, -13270.5)), ((9249, -13323.5), (9176, -13247)), ((9274.5, -13299.5), (9200.5, -13222)), ((9300, -13277), (9224.5, -13199)), ((9324.5, -13254.5), (9248.5, -13175.5)),
           ((9349.5, -13231.5), (9272.5, -13152)), ((9373.5, -13208.5), (9296.5, -13128.5)), ((9398.5, -13185.5), (9321, -13105.5)), ((9422.5, -13162), (9345, -13082.5)), ((9446.5, -13138.5), (9369.5, -13059)),
           ((9470.5, -13115.5), (9393, -13035.5)), ((9516.5, -13067), (9440.5, -12988.5)), ((9541, -13044), (9465.5, -12965.5)), ((9601, -12984), (9503, -12884))]
BOATS = [("scow", 9466, -13024, 84, 8), ("scow", 9407, -13086, 82, 8), ("scow", 9304, -13196, 78, 11), ("scow", 9201, -13265, 74, 6), ("patrol", 9355, -13100), ("patrol", 9333, -13129), ("patrol tan", 9396, -13133), ("patrol", 9380, -13116), ("patrol tan", 9314.6, -13154),
         ("patrol", 9347, -13143), ("utility", 9290, -13176), ("launch", 9240, -13222), ("launch", 9247, -13230), ("launch", 9254, -13237), ("launch", 9262, -13245), ("launch", 9268, -13252), ("launch", 9498, -12994), ("launch", 9506, -13002), ("launch", 9514, -13010), ("launch", 9522, -13018)]


def coronado(city):
    """Naval Amphibious Base Coronado: the finger piers with their boats, the pontoon causeways, and the obstacle course on the beach."""
    for k in range(0, len(FINGERS), 8):
        m = Model(f"Amphibious base piers {k // 8 + 1}", near=1800)
        for a, b in FINGERS[k:k + 8]:
            wide = 8.0 if a[0] > 9590 else 3.8
            yard.deckway(m, yard.strip(a, b, wide), 2.6, -1.2, fender=14.0, pile=False)
            u = (np.array(b) - a) / np.linalg.norm(np.array(b) - a)
            n = np.array([-u[1], u[0]]) * wide / 2
            for s in np.arange(4, np.linalg.norm(np.array(b) - a), 12.0):  # guide piles
                for f in (-1, 1):
                    p = np.array(a) + u * s + n * f
                    m.beam((*p, -1.2), (*p, 4.6), 0.5, 0.5, "pile")
        yield m
    m = Model("Amphibious base boats", "boat", near=1800)
    m.part("launch", yard.launch)
    for kind, build in flattops.CRAFT.items():
        if kind != "hovercraft":
            m.part(kind, build)
    for what, x, y, *size in BOATS:
        long, wide = size or {"utility": (41, 9), "launch": (11, 3.4)}.get(what, (26, 6.4))
        m.wash.append(yard.strip(*(np.array([x, y]) + np.array([-0.69, 0.724]) * f * long / 2 for f in (-1, 1)), wide))
        if what == "scow":
            with m.at(x, y, 0, 133.6):
                flattops.scow(m, *size, True)
        else:
            m.place(what, x, y, 0, 133.6)
    yield m
    m = Model("Pontoon causeways", "boat", near=1800)
    for x, y, turn, count in ((9969, -13424, -45, 4), (9994, -13401, -45, 4), (10024, -13455, 40, 7)):
        for i in range(count):
            a = math.radians(turn + 90)
            with m.at(x + (i - count / 2) * 7.3 * math.cos(a), y + (i - count / 2) * 7.3 * math.sin(a), 0, turn):
                m.box(-24, 24, -3.5, 3.5, -0.8, 1.5, "pontoon", "hazedark")
                with m.detail(1):
                    for u in (-12, 0, 12):
                        m.beam((u, -3.4, 1.53), (u, 3.4, 1.53), 0.3, 0.05, "deckgrey")
    for a, b in (((9945, -13378), (10022, -13444)), ((10012, -13333), (10050, -13371)), ((10020, -13325), (10061, -13362))):
        yard.deckway(m, yard.strip(a, b, 5.0), 2.6, -1.2, pile=False)
    yield m
    m = Model("Beach obstacle course", near=1300)
    for k in range(18):  # log walls, towers, ropes and beams on the sand
        x, y = 9195 + 13 * (k % 6) + 9 * (k // 6), -14205 - 14 * (k // 6) - 7 * (k % 6)
        g = city.ground(x, y)
        with m.at(x, y, g, -48 + 90 * (k % 2)):
            kind = k % 5
            if kind == 0:
                for f in (-2, 2):
                    m.beam((f, 0, 0), (f, 0, 4.4), 0.35, 0.35, "wood")
                for z in (1.4, 2.8, 4.2):
                    m.beam((-2.2, 0, z), (2.2, 0, z), 0.3, 0.3, "wood")
            elif kind == 1:
                m.box(-2.4, 2.4, -0.2, 0.2, 0, 2.6, "wood")
            elif kind == 2:
                for fx in (-2.4, 2.4):
                    for fy in (-2.4, 2.4):
                        m.beam((fx, fy, 0), (fx * 0.6, fy * 0.6, 9.5), 0.4, 0.4, "wood")
                for z in (3, 6, 9.4):
                    m.box(-2, 2, -2, 2, z, z + 0.2, "wood")
                with m.detail(1):
                    m.beam((0, 1.8, 9.2), (0, 15, 0.5), 0.1, 0.1, "sand")
            elif kind == 3:
                for i in range(6):
                    m.beam((-4 + 1.6 * i, -2, 0.4 + 0.2 * (i % 2)), (-4 + 1.6 * i, 2, 0.4 + 0.2 * (i % 2)), 0.35, 0.35, "wood")
            else:
                for i in range(3):
                    m.beam((-5, -2 + 2 * i, 0.9), (5, -2 + 2 * i, 0.9), 0.3, 0.3, "wood")
                    for f in (-5, 5):
                        m.beam((f, -2 + 2 * i, 0), (f, -2 + 2 * i, 0.9), 0.3, 0.3, "wood")
    yield m
    m = Model("Amphibious base vehicle park", near=1300)
    yard.rows(m, city, ["seventon", "seventon", "humvee green", "boxgreen"], (9845, -13462), (9808, -13488), 9, 55, skip=0.1, seed=5)
    yard.rows(m, city, ["boxtan", "boxgreen", "boxgrey", "boxblue"], (9960, -13230), (9985, -13208), 5, 42, seed=6)
    yard.rows(m, city, ["seventon tan", "humvee", "boxtan"], (10000, -13180), (10040, -13215), 8, 40, skip=0.1, seed=7)
    yield m


def coastguard(city):
    """Coast Guard Sector San Diego, across Harbor Drive from the airport: its two hangars, orange-nosed Jayhawks and boats."""
    m = Model("Coast Guard hangar north", near=2200)
    yard.hangar(m, city, city.outline(7466, -7684, 2.0), (7530, -7710), 13.0, wall="tankwhite", stripe="coastorange", text="U S COAST GUARD", opened=(0.35,), leaf=5.0)
    yield m
    m = Model("Coast Guard hangar south", near=2200)
    yard.hangar(m, city, city.outline(7444, -7755, 2.0), (7530, -7780), 13.0, wall="tankwhite", stripe="navyblue", text="AIR STATION", opened=(0.6,), leaf=5.0)
    yield m

    def jayhawk(s):
        seahawk(s, paint="fleetwhite", stripe="coastorange", sea=False)
        for f in (-1, 1):  # the orange doors and nose
            s.faces([[(-1.5, f * 1.2, 0.9), (0.4, f * 1.2, 0.9), (1.2, f * 1.2, 2.5), (-0.7, f * 1.2, 2.5)]], "coastorange")
            s.faces([[(3.2, f * 1.0, 1.0), (4.25, f * 0.62, 1.05), (4.25, f * 0.62, 1.5), (3.3, f * 0.98, 1.55)]], "coastorange")
    m = Model("Coast Guard ramp", near=2000)
    m.part("jayhawk", jayhawk)
    for x, y, turn in ((7512, -7712, -22), (7502, -7741, -22), (7545, -7726, -22)):
        m.place("jayhawk", x, y, city.ground(x, y), turn)
        m.solid(circle(5, 8, x, y), city.ground(x, y), city.ground(x, y) + 4)
    for k, (kind, x, y) in enumerate((("tow", 7494, -7722), ("generator", 7489, -7730), ("refueller", 7481, -7764), ("pickup", 7488, -7770), ("van", 7492, -7784))):
        yard.put(m, city, kind, x, y, 20 * k)
    yield m
    m = Model("Coast Guard pier", "boat", near=1800)
    yard.deckway(m, yard.strip((7470, -7806), (7438, -7889), 4.6), 2.8, -1.2, pile=False)
    yard.deckway(m, yard.strip((7457, -7839), (7434, -7831), 3.0), 1.2, -0.8, pile=False)
    for a, b in (((7435, -7834), (7430, -7847)), ((7443, -7837), (7438, -7850)), ((7450, -7840), (7445, -7853))):
        yard.deckway(m, yard.strip(a, b, 1.6), 1.0, -0.8, pile=False)
    m.part("boat", lambda s: yard.launch(s, "coastorange", 13.7))
    for x, y, turn in ((7439.5, -7845, 111), (7447, -7848, 111), (7431.5, -7842, 111), (7462.5, -7847, 111), (7459, -7862, 111)):
        m.place("boat", x, y, 0, turn)
        m.wash.append(yard.strip(*(np.array([x, y]) + np.array([-0.36, 0.93]) * f * 7.2 for f in (-1, 1)), 4.6))
    with m.at(7437, -7868, 0, 249):
        flattops.cutter(m, "", 27.0)
    yield m


def depot(city):
    """The Marine Corps Recruit Depot: Bertram Goodhue's yellow barracks of the 1920s under red tile, joined along the parade deck by
    one long arcade."""
    halls = [(5652.3, -5929.9), (5790.2, -5946.7), (5924.7, -5963.1), (6062.5, -5979.9), (6200.4, -5996.8), (6338.2, -6013.6)]
    turn = -7.0
    a = math.radians(turn)
    u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    for k, c in enumerate(halls):
        ring = city.outline(*c, 0.8)
        g = min(city.ground(*p) for p in ring)
        m = Model(f"Recruit Depot barracks {k + 1}", clear=[shrink(ring, -1)], near=2200)
        local = (ring - c) @ np.column_stack([u, v])
        x0, x1, y0, y1 = local[:, 0].min(), local[:, 0].max(), local[:, 1].min(), local[:, 1].max()
        with m.at(*c, g, turn):
            wing = 17.0
            m.box(x0 + wing, x1 - wing, y0 + 6, y1 - 12, -1, 10.6, "depotwall")
            m.gable(x0 + wing - 1, x1 - wing + 1, y0 + 6, y1 - 12, 10.6, 3.6, "tile", None, 0.9)
            m.solid(rect(x0 + wing, x1 - wing, y0 + 6, y1 - 12), -1, 13)
            for f0, f1 in ((x0, x0 + wing), (x1 - wing, x1)):  # a flat-roofed pavilion at each end, with a low tower over it
                m.box(f0, f1, y0 + 4, y1, -1, 11.4, "depotwall", "gravel")
                m.box(f0 - 0.3, f1 + 0.3, y0 + 3.7, y1 + 0.3, 11.4, 12.1, "stucco", "gravel")
                m.solid(rect(f0, f1, y0 + 4, y1), -1, 12)
                mid = (f0 + f1) / 2
                m.box(mid - 3, mid + 3, y0 + 6, y0 + 12, 12.1, 15.2, "stucco")
                m.hip(mid - 3, mid + 3, y0 + 6, y0 + 12, 15.2, 1.6, "tile", 0.6)
        yield m
    start, end = np.array(halls[0]) - u * 54 - v * 16.5, np.array(halls[-1]) + u * 52 - v * 16.5
    n = 5
    for k in range(n):  # the arcade, 900 m of it
        p, q = start + (end - start) * k / n, start + (end - start) * (k + 1) / n
        m = Model(f"Recruit Depot arcade {k + 1}", near=1100, clear=[yard.strip(p, q, 6.0)])
        arcade(m, p, q, city.ground(*((p + q) / 2)), 4.6, 4.2, 5.2, "stucco")
        yield m
    m = Model("Recruit Depot headquarters", near=2200)
    block(m, city, 5549.8, -5962.3, 11.5, "depotwall")
    for x, y in ((5800, -6160), (6100, -6190), (5750, -6240), (5960, -6260), (5780, -6320), (6060, -6330)):
        block(m, city, x, y, 11.0, "depotwall")
    x, y = 5985, -6008
    g = city.ground(x, y)
    m.tube([(x, y, g), (x, y, g + 27)], [0.24, 0.1], "white", 8)
    flag(m, x, y, g + 26.6, 5)
    yield m
    m = Model("Recruit Depot training field", near=1200)
    for k in range(16):
        x, y = 6040 + 13 * (k % 8), -6450 - 14 * (k // 8)
        g = city.ground(x, y)
        with m.at(x, y, g, 80):
            if k % 3 == 0:
                for f in (-2.4, 2.4):
                    m.beam((f, 0, 0), (f, 0, 3.6), 0.35, 0.35, "wood")
                m.beam((-2.6, 0, 3.5), (2.6, 0, 3.5), 0.35, 0.35, "wood")
            elif k % 3 == 1:
                m.box(-2.6, 2.6, -0.2, 0.2, 0, 2.2, "wood")
            else:
                for i in range(5):
                    m.beam((-3.4 + 1.7 * i, -2.2, 0.8), (-3.4 + 1.7 * i, 2.2, 0.8), 0.32, 0.32, "wood")
    yield m


yard.kit.MATERIALS.update({"depotwall": (218, 200, 156, yard.kit.WINDOWS, 3.6, 4.6, 0.4, 0.5)})


def everything(city):
    yield from northisland(city)
    yield from coronado(city)
    yield from coastguard(city)
    yield from depot(city)
