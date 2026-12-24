"""The fairgrounds and the village at Del Mar, Old Town, Liberty Station, and the malls of Mission Valley and University City."""
import math

import numpy as np

from . import skyline
from .civic import cornice, parapet, rect
from .kit import Model, ccw, circle, shrink
from .pieces import about, block, box_of, gabled, hipped, line, mast, pool, put, seats, tiled, words

# The middle of the dirt track and of the turf inside it, from OpenStreetMap.
DIRT = [(-115.9, 19813.7), (-12.2, 19781.2), (31.8, 19770.0), (68.7, 19768.7), (96.4, 19773.8), (123.9, 19786.3), (148.7, 19806.3), (170.1, 19831.7), (183.0, 19855.9), (189.3, 19881.2), (192.4, 19903.5), (188.7, 19934.5), (178.9, 19968.6), (162.1, 19993.1), (108.5, 20034.3),
        (-118.9, 20105.9), (-291.9, 20159.1), (-319.5, 20162.6), (-362.6, 20161.8), (-399.2, 20149.1), (-425.1, 20133.6), (-442.9, 20112.9), (-461.7, 20084.7), (-471.0, 20055.0), (-471.5, 20027.3), (-468.7, 19997.6), (-462.2, 19972.7), (-446.1, 19946.5), (-421.3, 19920.5), (-397.8, 19902.8), (-314.3, 19874.4)]
TURF = [(-3.5, 19807.1), (43.1, 19797.1), (76.9, 19798.4), (104.9, 19807.3), (128.4, 19822.8), (143.9, 19840.1), (155.7, 19861.2), (163.4, 19884.9), (165.5, 19906.6), (162.5, 19927.5), (155.9, 19948.1), (146.3, 19964.2), (131.0, 19982.0), (103.1, 20002.8), (68.4, 20018.7), (45.5, 20026.3),
        (-127.3, 20080.4), (-280.4, 20129.3), (-309.2, 20133.4), (-340.2, 20134.5), (-368.8, 20129.9), (-383.2, 20124.1), (-403.7, 20114.1), (-421.0, 20095.6), (-433.8, 20077.8), (-442.1, 20056.5), (-445.6, 20034.4), (-445.2, 20015.5), (-439.7, 19995.5), (-431.0, 19974.4), (-419.0, 19957.9), (-403.3, 19945),
        (-310, 19902), (-155.3, 19854.7)]
NORTH_BARNS = [(x, 20250) for x in (-160, -125, -93, -63, -33, -5, 27, 58, 108, 138, 238, 270, 306)]
SOUTH_BARNS = [(-185, 20165), (-155, 20160), (-125, 20155), (-93, 20150), (-65, 20145), (-35, 20140), (-5, 20135), (27, 20130), (58, 20120), (88, 20120), (120, 20115), (150, 20110), (180, 20105), (210, 20100), (242, 20095), (272, 20090), (305, 20140), (338, 20140), (370, 20140), (403, 20140), (437, 20140),
               (305, 20040), (338, 20040), (370, 20030), (403, 20030), (437, 20020)]


def fairgrounds(city):
    """San Diego County Fairgrounds and the Del Mar racetrack, where the turf meets the surf: the 1993 grandstand, the dirt and turf
    ovals with their rails, forty stables, and the red-roofed halls."""
    m = Model("Del Mar grandstand", near=3500)
    ring = ccw(city.outline(-150, 19770, 0.8))
    g = city.ground(-150, 19840)
    m.clear += [ring, city.outline(-185, 19700)]
    m.prism(ring, g - 0.6, g + 8.4, "missionwall", "photo", foot=g)
    parapet(m, ring, g + 8.4, 1.0, "cream")
    m.solid(ring, g - 0.6, g + 9)
    turn = -14.3
    with m.at(-151.5, 19790.0, g, turn):  # x along the finish straight, y towards the track
        half = 122
        m.prism(rect(-half, half, -34, -8), 8.4, 21.0, "clearoffice", foot=8.4)
        for z in (12.2, 16.6):
            m.box(-half - 1, half + 1, -35, 2, z, z + 0.8, "cream")
        m.solid(rect(-half, half, -34, -8), 8, 21)
        path = [(-half, 20), (half, 20)]
        seats(m, path, [(0, -1), (0, -1)], 24, 1.6, "tealseat", 0.42, 1.0, step="concrete")
        seats(m, [(-half, 4), (half, 4)], [(0, -1), (0, -1)], 9, 13.4, "court", 0.5, 0.95, step="concrete")
        m.solid(rect(-half, half, -4, 20), 0, 6)
        for u in np.linspace(-half, half, 17):  # the frame that carries the roof out over the seats
            m.box(u - 0.4, u + 0.4, -9, -8.2, 0, 24.5, "cream")
            m.beam((u, -8.5, 20.5), (u, 9, 25.6), 0.4, 0.8, "cream")
            m.box(u - 0.35, u + 0.35, 3.6, 4.3, 0.5, 14, "cream")
        m.prism(rect(-half - 2, half + 2, -36, 10), 24.4, 25.2, "cream", "whiteroof", "pale")
        for u in (-half + 8, -40, 40, half - 8):  # towers under tile roofs
            m.box(u - 7, u + 7, -40, -26, 8.4, 25.2, "missionwall", "gravel")
            m.box(u - 5.6, u + 5.6, -38.6, -27.4, 25.2, 28.4, "cream")
            m.hip(u - 5.6, u + 5.6, -38.6, -27.4, 28.4, 3.4, "clay", 1.2)
            m.solid(rect(u - 7, u + 7, -40, -26), 20, 31)
            mast(m, u, -33, 31.4, 5.5, stars=1.8)
        for y0 in (-52, -60):  # the arcades round the paddock
            with m.detail(1):
                m.wall((-half + 20, y0), (half - 20, y0), 0, 7.4, "cream", [(6.0 * k + 1, 6.0 * k + 5, 0, 6.2, True) for k in range(33)], "pane", 0.5)
        words(m, "DEL MAR", (0, 10.1, 24.0), 90, 1.8, "red")
    show = ccw(city.outline(-185, 19700, 0.6))
    m.prism(show, g - 0.5, g + 6.5, "missionwall", foot=g)
    hipped(m, show, g + 6.5, 1.8, "clay", 0.8, 2.2)
    pool(m, circle(5, 16, -262, 19722), city.ground(-262, 19722), "stone")
    about(m, city, "folk3", ((-140, 19700), (-150, 19690), (-235, 19725)))
    m.tube([(-262, 19722, g), (-262, 19722, g + 3)], 0.3, "stone", 8)
    yield m

    def rail(m, line_, off, inside=True):
        p = np.asarray(line_, float)
        way = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        way /= np.linalg.norm(way, axis=1)[:, None]
        q = p + np.column_stack([way[:, 1], -way[:, 0]]) * off
        for a, b in zip(q, np.roll(q, -1, 0)):
            n = max(1, round(np.linalg.norm(b - a) / 45))
            for k in range(n):
                u, v = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
                if ((u + v)[0] / 2 < -140) != (m.name.endswith("west")):
                    continue
                zu, zv = city.ground(*u), city.ground(*v)
                m.beam((*u, zu + 1.05), (*v, zv + 1.05), 0.22, 0.16, "white")
                with m.detail(1):
                    c = max(2, round(np.linalg.norm(v - u) / 5))
                    for j in range(c):
                        w = u + (v - u) * j / c
                        m.beam((*w, city.ground(*w)), (*w, city.ground(*w) + 1.05), 0.1, 0.1, "white")
    for side in ("west", "east"):
        m = Model("Del Mar racetrack " + side, near=2600)
        rail(m, DIRT, 12)
        rail(m, DIRT, -12)
        rail(m, TURF, -9)
        if side == "east":
            for x, y, a in ((-60, 19850, -14), (40, 19880, 0)):  # the tote board and the winner's circle
                g = city.ground(x, y)
                with m.at(x, y, g, a):
                    if x < 0:
                        m.box(-22, 22, -0.8, 0.8, 1.2, 8.4, "dark")
                        m.faces([[(21, -0.85, 1.8), (-21, -0.85, 1.8), (-21, -0.85, 7.8), (21, -0.85, 7.8)][::-1]], "screen")
                        for u in (-16, 0, 16):
                            m.box(u - 0.4, u + 0.4, -0.4, 0.4, 0, 1.4, "white")
            for x, y in ((-90, 19822), (20, 19793)):  # furlong poles and the finish line's
                g = city.ground(x, y)
                m.tube([(x, y, g), (x, y, g + 6)], 0.18, "red", 6)
                m.lathe([(0.1, g + 6), (0.5, g + 6.5), (0.1, g + 7)], "white", 8, x, y)
        yield m

    roofs = ("shingle", "hull", "shingle", "whiteroof", "hull")
    for k, spots in enumerate(([p for p in NORTH_BARNS + SOUTH_BARNS if p[0] < 75], [p for p in NORTH_BARNS + SOUTH_BARNS if p[0] >= 75])):
        m = Model(f"Del Mar stables {k + 1}", near=1800)
        for i, (x, y) in enumerate(spots):
            c, turn, long, wide, g, high = gabled(m, city, x, y, "stucco2", roofs[(i * 3 + k) % 5], 3.0, 1.9, 1.2, entry=0, vent=True)
            with m.at(*c, g, turn), m.detail(2):  # stall doors, green, in two halves
                for u in np.arange(-long / 2 + 2.2, long / 2 - 2, 3.7):
                    for f in (-1, 1):
                        m.box(u - 0.65, u + 0.65, min(f * wide / 2, f * (wide / 2 + 0.06)), max(f * wide / 2, f * (wide / 2 + 0.06)), 0.1, 1.2, "green")
                        m.box(u - 0.65, u + 0.65, min(f * wide / 2, f * (wide / 2 + 0.05)), max(f * wide / 2, f * (wide / 2 + 0.05)), 1.25, 2.3, "black")
        yield m

    halls = ((280, 19830, 11.5, 6.5, "redmetal"), (135, 19745, 9, 4.5, "redmetal"), (200, 19815, 6, 2.6, "redmetal"), (25, 19705, 11, 0, "redmetal"), (15, 19655, 6, 0, "redmetal"), (-290, 19615, 7.5, 3.4, "redmetal"), (-150, 19540, 7.5, 3.4, "redmetal"), (-225, 19565, 5, 1.6, "redmetal"),
             (-40, 19580, 11, 0, "whiteroof"), (-225, 19590, 8, 0, "whiteroof"), (-60, 19670, 6, 0, "clay"), (-270, 19715, 5.5, 0, "clay"))
    for side, name in ((-1, "Del Mar west halls"), (1, "Del Mar exhibit halls")):
        m = Model(name, near=2400)
        for x, y, high, rise, roof in halls:
            if x * side < 0:
                continue
            if rise:
                gabled(m, city, x, y, "stucco2", roof, high, rise, 0.8, entry=1)
                continue
            ring = ccw(city.outline(x, y, 0.8))
            m.clear.append(ring)
            g = city.ground(x, y)
            m.prism(ring, g - 0.5, g + high, "blankwall", foot=g)
            hipped(m, ring, g + high, 2.2, roof, 0.8)
            m.solid(ring, g, g + high + 1.5)
        if side < 0:
            yield m
    # The Sound, once the satellite wagering hall: eight sides under tile.
    ring = ccw(city.outline(370, 19860, 1.2))
    g = city.ground(370, 19860)
    m.clear.append(ring)
    m.prism(ring, g - 0.5, g + 7.5, "missionwall", foot=g)
    hipped(m, ring, g + 7.5, 3.4, "clay", 1.0, 9.0)
    m.lathe([(7, g + 10), (7, g + 13.4), (8.2, g + 13.4), (0.4, g + 17)], "clay", 8, 374, 19861, smooth=False)
    m.solid(ring, g, g + 11)
    for k in range(14):
        put(m, city, ("cars", "cars2", "cars3")[k % 3], 250 + 24 * (k % 7), 19700 - 32 * (k // 7) - 3 * (k % 7), 14)
    yield m


def delmar(city):
    """Del Mar village: L'Auberge, the Plaza above Camino del Mar, the old depot, Seagrove Park and the Powerhouse on the sand."""
    m = Model("Del Mar village", near=1800)
    for x, y, high, roof in ((-425, 18180, 8.5, "shingle"), (-425, 18205, 9.5, "shingle"), (-430, 18150, 9.5, "shingle"), (-478, 18222, 7, "whiteroof"), (-452, 18250, 7, "whiteroof"), (-415, 18112, 5, "shingle"), (-530, 18265, 5.5, "shingle")):
        ring = ccw(city.outline(x, y, 0.8))
        if any(len(c) == len(ring) and np.allclose(c, ring) for c in m.clear):
            continue
        m.clear.append(ring)
        g = min(city.ground(*p) for p in ring)
        m.prism(ring, g - 0.8, g + high, "delwall" if high < 6 else "hotelwhite", foot=g)
        hipped(m, ring, g + high, 2.6, roof, 0.9)
        m.solid(ring, g, g + high + 1.5)
    for x, y in ((-480, 18030), (-390, 18060), (-420, 18060), (-370, 18020), (-500, 18150), (-480, 18100)):
        block(m, city, x, y, "adobe", "photo", None, "cream", 2)
    # The Powerhouse Community Center (1928): brick, arched windows, a tall chimney.
    x, y = -607, 18152
    g = city.ground(x, y)
    m.clear.append(circle(12, 10, x, y))
    with m.at(x, y, g, 84):
        body = rect(-10, 10, -6, 6)
        for a, b in zip(body, np.roll(body, -1, 0)):
            n = int(np.linalg.norm(b - a) // 4)
            m.wall(a, b, 0, 7.0, "brick", [(4 * k + 0.9, 4 * k + 3.1, 1.0, 5.4, True) for k in range(n)], "pane", 0.35)
        m.hip(-10, 10, -6, 6, 7.0, 2.6, "clay", 0.8)
        m.lathe([(0.9, 0), (0.62, 17.0), (0.8, 17.0), (0.8, 17.8)], "brick", 10, -8, 7.2)
        m.solid(body, 0, 8.5)
        m.solid(circle(0.9, 6, -8, 7.2), 0, 17.8)
    about(m, city, "umbrella", [(-600 + 3 * i, 18135 - 4 * j) for i in range(2) for j in range(4)])
    about(m, city, "bench", line((-606, 18200), (-600, 18290), 6), 95)
    about(m, city, "folk2", ((-590, 18190), (-600, 18270), (-655, 18170), (-650, 18080), (-660, 18260)))
    yield m


def oldtown(city):
    """Old Town San Diego State Historic Park: the plaza of 1822 with La Casa de Estudillo, the Cosmopolitan Hotel, Fiesta de Reyes and the
    timber fronts round it; the church of the Immaculate Conception, and the Whaley House."""
    m = Model("Old Town plaza", near=1600)
    # La Casa de Estudillo (1827): adobe rooms round three sides of a court.
    ring = ccw(city.outline(6060, -4675, 0.6))
    m.clear.append(ring)
    g = min(city.ground(*p) for p in ring)
    m.prism(ring, g - 0.5, g + 3.6, "adobe", foot=g)
    hipped(m, ring, g + 3.6, 1.7, "clay", 1.1, 4.0)
    m.solid(ring, g, g + 5)
    # The Cosmopolitan (1829, 1869): two floors with verandahs on every side.
    for x, y, high in ((6088, -4635, 7.0), (6118, -4615, 5.0), (6140, -4655, 6.0)):
        ring = ccw(city.outline(x, y, 0.6))
        m.clear.append(ring)
        g = min(city.ground(*p) for p in ring)
        body = shrink(ring, 1.6)
        m.prism(body, g - 0.5, g + high, "delwall" if high > 5 else "adobe", foot=g)
        hipped(m, ring, g + high, 2.0, "shingle", 0.4, 5.0)
        if high == 7.0:
            m.prism(ring, g + 3.4, g + 3.65, "white", "wood", "white")
        with m.detail(1):
            for a, b, ahead, out, length in skyline.edges(ring, 3):
                for u in np.arange(0.2, length, 3.0):
                    p = a + ahead * u - out * 0.2
                    m.box(p[0] - 0.08, p[0] + 0.08, p[1] - 0.08, p[1] + 0.08, g, g + high, "white")
                if high == 7.0:
                    m.rail([(*(a - out * 0.2), g + 3.65), (*(b - out * 0.2), g + 3.65)], 1.0, "white", 1.0, 2)
        m.solid(ring, g, g + high + 1)
    # Fiesta de Reyes, once the Bazaar del Mundo: tiled wings round a court of flowers.
    for x, y, high in ((6030, -4520, 3.6), (6002, -4540, 3.4), (6040, -4545, 3.6), (6020, -4570, 3.4), (5975, -4570, 4.4)):
        ring = ccw(city.outline(x, y, 0.8))
        if not any(len(c) == len(ring) and np.allclose(c, ring) for c in m.clear):
            tiled(m, city, x, y, "adobe", "clay", high, 1.6, 1, ring, inward=3.6)
    about(m, city, "umbrellared", [(6010 + 4.5 * i + 2 * j, -4522 - 4.5 * j + 2 * i) for i in range(4) for j in range(3)] + [(6146 + 4 * i, -4714 - 4 * j) for i in range(3) for j in range(2)])
    about(m, city, "planter", [(6012 + 5 * i, -4540 + 3 * i) for i in range(5)])
    # The timber fronts of the 1850s and 1870s, each with a false front and a porch.
    for k, (x, y, wall, high) in enumerate(((5955, -4605, "delwall", 6.5), (5947, -4638, "delwall", 4.0), (5975, -4660, "redwood", 4.0), (5997, -4672, "brickwall", 6.0), (6018, -4690, "delwall", 4.0), (6042, -4712, "adobe", 3.6), (6113, -4720, "delwall", 5.0), (6137, -4745, "brickwall", 5.4), (6165, -4725, "delwall", 6.0),
                                        (6182, -4688, "brickwall", 6.4), (6068, -4768, "redwood", 4.0), (6090, -4760, "delwall", 4.4), (5893, -4573, "delwall", 6.2), (6063, -4605, "adobe", 3.4))):
        c, turn, long, wide, g, tall = gabled(m, city, x, y, wall, "shingle", high, None, 0.6)
        with m.at(*c, g, turn):
            for f in (-1,):
                m.box(-long / 2, long / 2, f * wide / 2 - 2.4, f * wide / 2, 2.7, 2.85, "shingle")
                with m.detail(1):
                    for u in np.arange(-long / 2 + 0.3, long / 2, 3.0):
                        m.box(u - 0.07, u + 0.07, f * wide / 2 - 2.3, f * wide / 2 - 2.16, 0, 2.7, "white")
    x, y = 5983, -4632  # the flagstaff in the middle of the green
    mast(m, x, y, city.ground(x, y), 26, stars=3.4)
    about(m, city, "bench", [(x + 9 * math.cos(a), y + 9 * math.sin(a)) for a in np.linspace(0, 5.5, 6)])
    about(m, city, "folk3", ((5990, -4600), (6050, -4640), (6030, -4560), (6100, -4690), (6120, -4700), (5970, -4650)))
    about(m, city, "lantern", line((5945, -4620), (6080, -4720), 6) + line((5990, -4590), (6120, -4690), 6))
    yield m

    m = Model("Old Town San Diego Avenue", near=1500)
    # The Immaculate Conception (1917): a mission front and a bell tower.
    c, turn, long, wide, g, high = gabled(m, city, 6195, -4765, "white", "clay", 7.5, 3.4, 0.5, entry=0)
    with m.at(*c, g, turn + (180 if math.cos(math.radians(turn)) > 0 else 0)):
        front = [(-wide / 2 - 0.4, 0), (wide / 2 + 0.4, 0), (wide / 2 + 0.4, 7.8), (wide * 0.32, 8.4), (wide * 0.26, 10.4), (0, 12.4), (-wide * 0.26, 10.4), (-wide * 0.32, 8.4), (-wide / 2 - 0.4, 7.8)]
        m.poly([(long / 2 + 0.3, u, v) for u, v in front], "white")
        m.poly([(long / 2 - 0.3, u, v) for u, v in front[::-1]], "white")
        m.wall((long / 2 + 0.35, -1.5), (long / 2 + 0.35, 1.5), 0, 4.6, "stone", [(0.4, 2.6, 0, 4, True)], "teak", 0.4)
        with m.at(long / 2 - 2.4, wide / 2 + 2.4, 0):
            m.prism(rect(-2.2, 2.2, -2.2, 2.2), -0.5, 11, "white")
            box = rect(-2.0, 2.0, -2.0, 2.0)
            for a, b in zip(box, np.roll(box, -1, 0)):
                m.wall(a, b, 11, 14.6, "white", [(1.1, 2.9, 0.5, 3.0, True)], None, 0.4)
            cornice(m, box, 10.8, 0.4, 0.4, "white")
            m.dome(2.1, 2.0, 14.6, "clay", 12)
            m.tube([(0, 0, 16.4), (0, 0, 18.4)], 0.06, "iron", 4)
            m.solid(rect(-2.2, 2.2, -2.2, 2.2), 0, 16)
    for x, y, high in ((6220, -4780, 4), (6315, -4770, 6), (6305, -4793, 4.5), (6325, -4675, 6), (5925, -4780, 7), (5968, -4805, 6.4), (6030, -4470, 6), (5998, -4440, 5.5)):
        if high >= 6:
            tiled(m, city, x, y, "missionwall", "clay", high, 2.0, 2, arches=4.4, inward=5)
        else:
            tiled(m, city, x, y, "adobe", "clay", high, 1.6, 1, inward=4)
    x, y = city.spot(32.752683, -117.194444)  # the Whaley House (1857), brick with a white porch
    c, turn, long, wide, g, high = gabled(m, city, x, y, "brickwall", "shingle", 6.4, 2.0, 0.6)
    yield m


BARRACKS = [(4565, -6205), (4592, -6232), (4555, -6275), (4490, -6290), (4520, -6318), (4455, -6340), (4485, -6360), (4650, -6280), (4610, -6325), (4575, -6365), (4540, -6405), (4565, -6430), (4795, -6215)]


def liberty(city):
    """Liberty Station, the Naval Training Center of 1923: barracks between tile roofs and arcades along the lawns, Luce Auditorium, the
    market, the North Chapel, and the ship that never sailed."""
    m = Model("Liberty Station barracks", near=2000)
    for x, y in BARRACKS:
        ring = ccw(city.outline(x, y, 0.6))
        m.clear.append(ring)
        g = min(city.ground(*p) for p in ring)
        c, turn, long, wide = box_of(ring)
        with m.at(*c, g, turn):
            body = rect(-long * 0.34, long * 0.34, -wide * 0.36, wide * 0.36)
            m.prism(body, -0.5, 7.6, "missionwall", foot=0)
            m.gable(-long * 0.34, long * 0.34, -wide * 0.36, wide * 0.36, 7.6, 2.4, "clay", "cream", 0.7)
            m.solid(body, -0.5, 9)
            for a, b in (((-long / 2, -wide / 2), (long / 2, -wide / 2)), ((long / 2, wide / 2), (-long / 2, wide / 2)), ((long / 2, -wide / 2), (long / 2, wide / 2)), ((-long / 2, wide / 2), (-long / 2, -wide / 2))):
                n = max(1, int(np.hypot(b[0] - a[0], b[1] - a[1]) // 3.6))
                s = np.hypot(b[0] - a[0], b[1] - a[1]) / n
                m.wall(a, b, 0, 4.2, "cream", [(s * k + 0.4, s * (k + 1) - 0.4, 0, 3.4, True) for k in range(n)], None, 0.4)
            m.prism(rect(-long / 2, long / 2, -wide / 2, wide / 2), 4.2, 4.5, "cream", "hull", "cream")
            m.solid(rect(-long / 2, long / 2, -wide / 2, wide / 2), 3.8, 4.5)
    yield m
    m = Model("Liberty Station", near=2000)
    for x, y in ((4660, -6200), (4715, -6140), (4580, -6170), (4520, -6170), (4690, -6090), (4770, -6165), (4830, -6245), (4870, -6250), (4805, -6290), (4835, -6325), (4630, -6485), (4497, -6460)):
        block(m, city, x, y, "missionwall", "photo", None, "cream", 3)
    for x, y, h in ((4838, -6065, 9), (4785, -5993, 6), (4772, -6020, 6)):
        tiled(m, city, x, y, "white", "clay", h, 3.0, 2, inward=5)
    x, y = 4817, -6035  # the North Chapel's lawn and flag
    mast(m, x, y, city.ground(x, y), 18, stars=3.0)
    x, y = 4690, -6330
    about(m, city, "lantern", line((4470, -6390), (4640, -6215), 9) + line((4540, -6430), (4690, -6275), 8))
    about(m, city, "umbrellared", [(4655 + 5 * i, -6235 - 5 * j) for i in range(4) for j in range(3)])
    about(m, city, "folk3", ((4650, -6245), (4600, -6290), (4560, -6330), (4530, -6370), (4690, -6300), (4630, -6420)))
    yield m


def san_diego(city):
    for build in (fairgrounds, delmar, oldtown, liberty):
        yield from build(city)
