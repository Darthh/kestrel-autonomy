"""Marine Corps Air Station Miramar as the 2024 aerial photo shows it: every aircraft on the flight line in its place, the hangars and
the jets' sunshades, the control tower, the fuel farm, the hush house, the crash trucks and what else stands round the runways.
All in the San Diego area's own metres."""
import math

import numpy as np

from . import yard
from .civic import parapet, rect
from .kit import Model, area, ccw, circle, shrink
from .squadrons import park

# What stands where: (east, north, heading in degrees from east), fitted to its picture in the photo.
RAMP = {
    "osprey": [(9929.7, 8616.5, 180), (9930.3, 8577.6, 180), (10012.3, 8617.1, 180), (10013.8, 8578.1, 180), (10012.9, 8539.7, 183), (10094.5, 8617.6, 180),
        (10094.8, 8578.9, 180), (10094.8, 8540.4, 180), (10176.8, 8618.3, 180), (10176.8, 8579.2, 180), (10177.4, 8541.4, 180), (10259.1, 8618.9, 180), (10505.2, 8809.7, 163),
        (10492.0, 8773.1, 163), (10478.3, 8736.7, 160), (10464.0, 8700.9, 160), (10451.4, 8664.0, 163), (10438.7, 8627.5, 160), (10568.7, 8744.6, 160), (10555.4, 8708.5, 160),
        (10541.3, 8671.8, 160), (10528.3, 8635.1, 160), (10660.0, 8752.3, 160), (10645.6, 8715.6, 160), (10632.9, 8679.5, 163), (10604.8, 8607.0, 160), (10591.8, 8570.2, 160),
        (10352.2, 8633.7, 163), (10337.9, 8595.5, 163), (10324.0, 8558.6, 160), (10410.6, 8554.6, 160), (10723.7, 8687.0, 160), (10709.7, 8650.9, 160), (10695.7, 8614.8, 157),
        (10682.3, 8578.0, 160), (10668.8, 8541.4, 160), (10814.0, 8695.1, 163), (10776.3, 8625.9, 343)],
    "osprey spread": [(10619.1, 8642.6, 163), (10736.6, 8723.7, 160)],
    "stallion": [(10919.7, 8534.0, 196), (10927.3, 8495.4, 196), (10938.2, 8458.5, 199), (10948.2, 8421.2, 196), (10985.8, 8592.5, 196), (11006.5, 8517.6, 199),
        (11016.6, 8480.2, 199), (11025.7, 8443.1, 199), (11054.3, 8650.5, 199), (11075.1, 8577.6, 196), (11085.4, 8539.7, 196), (11123.0, 8711.7, 196), (11133.8, 8674.4, 196),
        (10855.3, 8577.8, 166), (10841.1, 8541.7, 163), (10814.5, 8468.3, 160), (10802.2, 8432.3, 166), (10889.0, 8675.0, 162), (10885.5, 8648.5, 344), (11293.0, 8766.0, 197),
        (11303.0, 8735.0, 8), (11202.9, 8733.1, 196), (11213.2, 8695.7, 199), (11223.6, 8659.0, 198), (11142.5, 8635.3, 199), (11233.4, 8621.4, 190), (11154.5, 8598.8, 196),
        (11243.7, 8584.0, 196), (11163.9, 8561.4, 196), (11253.7, 8545.9, 199), (11174.2, 8523.7, 196), (11184.2, 8487.4, 202)],
    "stallion folded": [(11068.0, 8616.0, 199), (10980.0, 8631.0, 199)],
    "venom": [(10408.8, 8784.3, 157), (10401.9, 8765.5, 157), (10394.4, 8746.7, 160), (10380.3, 8708.9, 160), (10374.1, 8690.2, 160), (10366.6, 8671.3, 163)],
    "viper": [(10387.6, 8727.9, 157)],
    "hornet": [(11660.0, 8694.8, 239), (11670.8, 8651.8, 242), (11677.0, 8627.5, 239), (11682.9, 8605.9, 239), (11740.1, 8737.6, 239), (11745.6, 8716.6, 239),
        (11750.5, 8695.8, 239), (11756.2, 8674.2, 242), (11762.5, 8650.2, 239), (11768.1, 8628.1, 239), (11829.5, 8740.2, 242), (11835.1, 8719.1, 242), (11841.1, 8699.0, 239),
        (12001.6, 8717.6, 242), (12007.0, 8697.0, 242), (12012.2, 8676.5, 242), (12018.2, 8655.9, 239), (11828.6, 8798.1, 230), (11791.0, 8788.9, 242), (11701.1, 8729.8, 331),
        (11709.7, 8707.4, 331), (11715.5, 8686.6, 328), (11721.2, 8664.7, 331), (11727.4, 8640.7, 334), (11733.2, 8618.8, 331), (11794.9, 8729.9, 331), (11800.1, 8709.1, 334),
        (11804.9, 8689.1, 331), (11812.3, 8663.3, 331), (11966.6, 8709.1, 328), (11971.7, 8688.3, 328), (11977.5, 8667.7, 328), (12048.3, 8752.4, 334), (12053.5, 8732.4, 328),
        (12058.9, 8711.4, 328), (12064.6, 8690.8, 331), (12069.8, 8670.4, 328)],
    "lightning": [(11909.7, 8717.3, 239), (11925.7, 8654.4, 239), (11931.6, 8633.9, 239), (12614.5, 8805.0, 8), (12621.3, 8790.3, 196), (12673.0, 8820.0, 197)],
    "trainer": [(11625.9, 8663.0, 11)],
    "trainer blue": [(11630.0, 8648.0, 12)],
    "hercules": [(12812.0, 8939.7, 194), (12824.1, 8892.6, 194), (12740.7, 8871.1, 194), (12893.9, 8960.9, 194), (12907.0, 8914.5, 194), (12978.2, 8982.9, 194),
        (13062.8, 9005.1, 194)],
    "hornet folded": [(12096.1, 8790.6, 20), (12092.3, 8782.4, 11), (12099.2, 8778.3, 17), (12095.9, 8770.4, 11), (12095.0, 8758.8, 17), (12103.1, 8756.1, 17),
        (12096.9, 8747.9, 17), (12100.6, 8737.2, 11), (12102.8, 8727.7, 20), (12104.9, 8716.0, 8), (12106.9, 8704.7, 17), (12108.9, 8694.3, 11), (12116.9, 8682.2, 11)],
}

# The hangars: a point in each, a point in front of its doors, its height, and how it is built.
HANGARS = [
    ((10100, 8690), (10096, 8500), 14.0, dict(stripe="navyblue", text="1", pockets=8, opened=(0.2, 0.7))), ((10211, 8686), (10211, 8500), 14.0, dict(stripe="navyblue", text="2", pockets=8, opened=(0.45,))),
    ((10600, 8840), (10540, 8650), 13.5, dict(ribs=9, pockets=9, opened=(0.15, 0.5, 0.8))), ((10840, 8760), (10800, 8600), 13.5, dict(ribs=5, pockets=8, stripe="red", text="4", opened=(0.6,))),
    ((11040, 8775), (11100, 8600), 13.0, dict(ribs=5, opened=(0.5,))), ((11157, 8802), (11200, 8600), 13.0, dict(ribs=5, opened=(0.2,))), ((11260, 8820), (11300, 8650), 15.0, dict(stripe="gold", text="6", pockets=6, opened=(0.4, 0.8))),
    ((11680, 8820), (11720, 8650), 13.0, dict(ribs=10, opened=(0.1, 0.4, 0.75))), ((11955, 8840), (11985, 8600), 12.0, dict(wall="shedtan", door="doortan", arch=5.0, roof="shedtan", text="8", opened=(0.4,))),
    ((12040, 8840), (12070, 8650), 15.0, dict(stripe="navyblue", text="9", opened=(0.3,))), ((12040, 8920), (12000, 9100), 15.0, dict(opened=(0.6,))),
    ((12390, 8920), (12420, 8700), 14.5, dict(stripe="red", text="10", opened=(0.6,))), ((12380, 9000), (12340, 9200), 14.5, dict(opened=(0.3,))),
    ((12520, 9040), (12560, 8850), 15.0, dict(back=16.0, stripe="dark", text="11", pockets=6, opened=(0.12, 0.42, 0.72))), ((12830, 9050), (12870, 8850), 16.5, dict(stripe="gold", text="12", pockets=9, opened=(0.35,))),
]
# Offices and workshops beside them: a point in each and its height.
OFFICES = [((10100, 8712), 9.0), ((11060, 8815), 8.0), ((12045, 8880), 9.0), ((12380, 8960), 9.0), ((12830, 9075), 8.5), ((11400, 8765), 8.0), ((11480, 8670), 8.5), ((11355, 8645), 7.0), ((12160, 9000), 7.0), ((12210, 9010), 7.5),
           ((12290, 9030), 7.0), ((11500, 8830), 7.5), ((13290, 9050), 9.0), ((11340, 8830), 6.0)]


def gather(items, across=430.0):
    """Aircraft in groups small enough for a model each."""
    groups = {}
    for kind, spots in items.items():
        for spot in spots:
            groups.setdefault((math.floor(spot[0] / across), math.floor(spot[1] / across)), []).append((kind, *spot))
    return groups.values()


def ramps(city, name, items):
    for k, group in enumerate(gather(items)):
        m = Model(f"{name} aircraft {k + 1}", near=2200)
        for kind, x, y, turn in group:
            m.clear.append(park(m, city, kind, x, y, turn))
        yield m


def block(m, city, x, y, high, wall="office", roof="photo"):
    """A workshop or an office on its mapped outline, with a parapet and machines on the roof."""
    ring = city.outline(x, y, 0.8)
    g = min(city.ground(*p) for p in ring)
    m.clear.append(shrink(ring, -1))
    m.prism(ring, g - 1, g + high, wall, roof, foot=g)
    parapet(m, ring, g + high, 0.7, "trim", 0.35)
    m.solid(ring, g - 1, g + high)
    rng = np.random.default_rng(int(abs(x + y)))
    c = ring.mean(0)
    with m.detail(1):
        for _ in range(min(5, int(area(ring) / 400))):
            p = c + rng.uniform(-0.22, 0.22, 2) * np.ptp(ring, 0)
            m.box(p[0] - 1.4, p[0] + 1.4, p[1] - 1, p[1] + 1, g + high, g + high + 1.6, "pale", "gravel")
    return g


def gearline(m, city, a, b, count, seed, kinds=("generator", "tow", "stand", "floodcart", "generator", "pickup", "forklift", "stand", "boxgrey"), deep=7.0, turn=0.0):
    """Yellow gear and vehicles left along a hangar's front, a little untidily."""
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = np.array([(b - a)[1], -(b - a)[0]]) / np.linalg.norm(b - a)
    for k in range(count):
        p = a + (b - a) * (k + rng.uniform(0.1, 0.9)) / count + n * rng.uniform(0, deep)
        yard.put(m, city, kinds[rng.integers(len(kinds))], *p, turn + 90 * rng.integers(4) + rng.normal(0, 7))


def hangars(city):
    for k, (at, front, high, how) in enumerate(HANGARS):
        m = Model(f"Miramar hangar {k + 1}", near=2600)
        ring = city.outline(*at, 1.0)
        yard.hangar(m, city, ring, front, high, **how)
        (x, y), turn, long, _ = yard.frame(ring, front)
        u = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
        n = np.array([u[1], -u[0]])
        if front[1] < at[1]:
            gearline(m, city, np.array([x, y]) + n * 9, np.array([x, y]) + u * long + n * 9, max(4, int(long / 11)), 40 + k, turn=turn)
        yield m
    groups = {}
    for (x, y), high in OFFICES:
        groups.setdefault(int(x // 450), []).append((x, y, high))
    for k, group in enumerate(groups.values()):
        m = Model(f"Miramar workshops {k + 1}", near=1800)
        for spot in group:
            block(m, city, *spot)
        yield m


def shades(city):
    """The roofs that keep the sun off the jets, a jet under every other one."""
    rows = {}
    for shape in city.shapes:
        if 430 < shape.area < 475:
            ring = ccw(np.asarray(shape.exterior.coords)[:-1] * (1, -1) + (-city_wide(city) / 2, city_high(city) / 2))
            x, y = ring.mean(0)
            if 12440 < x < 12690 and 8740 < y < 8990 and len(ring) == 4:
                rows.setdefault(round((x + 0.257 * y) / 25), []).append(ring)
    for k, row in enumerate(sorted(rows.values(), key=lambda r: r[0][0, 0])):
        m = Model(f"Miramar sunshades {k + 1}", near=2200)
        for i, ring in enumerate(sorted(row, key=lambda r: -r[0, 1])):
            yard.sunshade(m, city, ring)
            if (i * 7 + k * 3) % 5 < 3:
                park(m, city, "lightning" if k < 3 else "hornet", *(ring.mean(0) + (0.6, 0.2)), 194.6 if (i + k) % 4 else 14.6)
        yield m


def city_wide(city):
    return city.terrain.shape[1]


def city_high(city):
    return city.terrain.shape[0]


def tower(city):
    m = Model("Miramar control tower", clear=[circle(9, 12, 11315.5, 8664)], near=4000)
    yard.tower(m, city, 11315.5, 8664, 32, 5.4)
    return m


def crash(city):
    """The crash crew's trucks in a row beside the operations building, and the runway's arresting gear."""
    m = Model("Miramar crash trucks", near=1500)
    for k in range(7):
        yard.put(m, city, "fireengine", 11447 + 6.1 * k, 8655.6 + 1.6 * k, 105)
    for k, kind in enumerate(("pickup", "van", "fireengine red", "pickup")):
        yard.put(m, city, kind, 11492 + 5 * k, 8668 + 1.3 * k, 105)
    yield m
    for k, (x, y) in enumerate(((10560, 7788), (12330, 8210))):
        yield arrester(city, f"Miramar arresting gear {k + 1}", x, y, 14.6, 40)


def arrester(city, name, x, y, turn, half):
    """The cable across a runway that catches a jet's hook, and the brakes at both of its ends, `half` metres from the middle."""
    m = Model(name, near=1200)
    a = math.radians(turn + 90)
    n = np.array([math.cos(a), math.sin(a)])
    p, q = np.array([x, y]) + n * half, np.array([x, y]) - n * half
    for c in (p, q):
        g = city.ground(*c)
        with m.at(*c, g, turn):
            m.box(-3.2, 3.2, -1.6, 1.6, 0, 2.1, "olive", "trim")
            with m.detail(1):
                m.tube([(0, -2.0, 1.2), (0, 2.0, 1.2)], 0.9, "dark", 10, True)
            m.solid(rect(-3.2, 3.2, -1.6, 1.6), 0, 2.1)
    with m.detail(1):
        line = [p + (q - p) * t for t in np.linspace(0, 1, 9)]
        m.tube([(*c, city.ground(*c) + 0.12) for c in line], 0.04, "black", 4)
    return m


def fuel(city):
    """The fuel farm: three white tanks in a blue-lined basin, with its pipes and pump house."""
    m = Model("Miramar fuel farm", clear=[circle(16, 20, x, y) for x, y in TANKS], near=2600)
    basin = ccw(np.array([(11427, 9202), (11434, 9242), (11447, 9248), (11611, 9206), (11598, 9150), (11583, 9152), (11434, 9190)], float))
    for a, b in zip(basin, np.roll(basin, -1, 0)):
        m.beam((*a, city.ground(*a) + 0.6), (*b, city.ground(*b) + 0.6), 0.4, 1.4, "bund")
    for x, y in TANKS:
        yard.storage(m, x, y, city.ground(x, y), 14.2, 13.5)
    with m.detail(1):
        for off in (0, 0.9, 1.8):
            line = [(11446, 9243 - off), (11605 - off, 9203 - off), (11596 - off, 9166)]
            m.tube([(x, y, city.ground(x, y) + 0.8) for x, y in line], 0.22, "vanwhite", 6)
        for x, y in TANKS:
            m.tube([(x + 10, y + 11, city.ground(x, y) + 0.8), (x + 17, y + 23, city.ground(x, y) + 0.8)], 0.22, "vanwhite", 6)
    for x, y in ((11546, 9152), (11552, 9150), (11597, 9134)):
        yard.put(m, city, "refueller", x, y, -14)
    yield m
    for k, (x, y, r, high) in enumerate(((10474, 8924, 8.6, 11.0), (13315, 9124.5, 13.0, 11.0), (11183, 9316, 8.8, 10.0))):
        m = Model(f"Miramar water tank {k + 1}", clear=[circle(r + 2, 20, x, y)], near=2200)
        yard.storage(m, x, y, city.ground(x, y), r, high)
        yield m


TANKS = ((11454.5, 9215.5), (11513.5, 9201), (11571.5, 9187))


def hush(city):
    """The hush house, where a jet runs its engines indoors: a tall shed with a long round silencer behind."""
    m = Model("Miramar hush house", clear=[city.outline(12715, 9012, 0.5), city.outline(12712, 9045, 0.5)], near=2000)
    g = city.ground(12717, 9012)
    with m.at(12717.5, 9014.5, g, 14.6 - 90):  # x runs out to the apron
        m.box(-10.5, 11, -13, 13, -1, 11.5, "shed", "white")
        m.faces([[(11.06, -10.5, 0), (11.06, 10.5, 0), (11.06, 10.5, 8), (11.06, -10.5, 8)]], "door")
        with m.detail(1):
            for y in np.arange(-10.5, 10.6, 3.5):
                m.beam((11.1, y, 0), (11.1, y, 8), 0.2, 0.2, "trim")
            for f in (-1, 1):
                m.box(-6, 6, min(f * 13, f * 14.6), max(f * 13, f * 14.6), 3, 10.5, "louvre", "trim")
        m.tube([(-10.5, 0, 4.4), (-38, 0, 4.4)], 4.3, "shed", 14, True)
        for x in (-14, -20, -26, -32):
            m.tube([(x, 0, 4.4), (x - 0.5, 0, 4.4)], 4.6, "trim", 14)
        m.box(-45, -37.5, -5, 5, -0.5, 9.5, "shed", "dark")
        m.solid(rect(-10.5, 11, -13, 13), -1, 11.5)
        m.solid(rect(-45, -10.5, -4.3, 4.3), 0, 9)
    return m


def field(city):
    """Floodlights along the aprons, windsocks, the fire crews' practice hulks, and the pits they burn."""
    spots = [(10040, 8655), (10275, 8655), (10430, 8850), (10508, 8840), (10745, 8765), (10900, 8705), (11000, 8730), (11120, 8748), (11222, 8778), (11325, 8800), (11450, 8640), (11575, 8755), (11790, 8790), (11905, 8780), (12100, 8800),
             (12340, 8870), (12440, 8870), (12440, 8995), (12640, 9030), (12760, 9010), (12900, 9035), (13010, 9080), (13190, 9115), (13245, 8935)]
    for k, part in enumerate((spots[:8], spots[8:14], spots[14:19], spots[19:])):
        m = Model(f"Miramar floodlights {k + 1}", near=1500)
        yard.masts(m, city, part)
        yield m
    for k, (x, y) in enumerate(((10660, 8130), (12260, 8330), (11530, 8440))):
        m = Model(f"Miramar windsock {k + 1}", near=700)
        yard.windsock(m, city, x, y)
        yield m
    for k, line in enumerate(([(13441, 8160), (13443, 8560), (13440, 8900), (13396, 9180)], [(10440, 7176), (10950, 7180), (11480, 7168), (11985, 7164)], [(9850, 8880), (9990, 8800), (10080, 8755), (10240, 8757)])):
        for i, (a, b) in enumerate(zip(line, line[1:])):
            m = Model(f"Miramar fence {k + 1}{'abc'[i]}", near=700)
            yard.fence(m, city, (a, b))
            yield m
    m = Model("Miramar fire training ground", near=1600)
    park(m, city, "hercules old", 11765, 7667, 192)
    park(m, city, "hornet old", 11734, 7638, 200)
    for x, y, t in ((11705, 7676, -30), (11702, 7669, -28), (11695, 7664, -25)):
        park(m, city, "seahawk folded", x, y, t)
    g = city.ground(11871, 7691)
    with m.at(11871, 7691, g):
        m.lathe([(18, -0.2), (18, 0.9), (13.4, 0.9), (13.0, 0.1)], "concrete", 32)
        m.flat(circle(13.1, 32), 0.14, "rust")
        m.tube([(-5, -1, 1.9), (5, 1.5, 1.9)], 1.5, "rust", 10, True)
    for x, y, t in ((11840, 7753, 0), (11848, 7754, 2), (11856, 7754, 0)):
        yard.put(m, city, "boxtan", x, y, t)
    yield m


def everything(city):
    yield from ramps(city, "Miramar", RAMP)
    yield from hangars(city)
    yield from shades(city)
    yield tower(city)
    yield from crash(city)
    yield from fuel(city)
    yield hush(city)
    yield from field(city)
