"""North County's civil landmarks: Legoland and its hotels, the Flower Fields, the Safari Park, Oceanside Harbor, the Self-Realization
Fellowship over Swami's, Carlsbad's shore works, Cal State San Marcos, the Palomar hospital and Escondido's arts center."""
import math

import numpy as np
import shapely

from . import rides
from .campuses import boulder, many
from .civic import cornice, parapet, rect
from .kit import Model, ccw, circle, shrink
from .pieces import about, block, box_of, gabled, hipped, line, mast, netting, pool, tiled, words
from .shore import strand
from .skyline import bands, edges


def brick(m, x, y, z, long, wide, high, turn, material):
    """A LEGO brick with its studs, as large as told."""
    with m.at(x, y, z, turn):
        m.box(-long / 2, long / 2, -wide / 2, wide / 2, 0, high, material)
        n, k = max(1, round(long / (high * 0.83))), max(1, round(wide / (high * 0.83)))
        with m.detail(1):
            for i in range(n):
                for j in range(k):
                    m.prism(circle(high * 0.25, 9, -long / 2 + long * (i + 0.5) / n, -wide / 2 + wide * (j + 0.5) / k), high, high * 1.18, material, material)


def crenels(m, ring, z, material, size=0.9):
    """Battlements round the top of a wall."""
    for a, b in zip(ring, np.roll(ring, -1, 0)):
        long = np.linalg.norm(b - a)
        n = max(1, int(long // (2 * size)))
        u = (b - a) / long
        v = np.array([u[1], -u[0]]) * 0.25
        for k in range(n):
            p, q = a + u * (long * (k + 0.25) / n), a + u * (long * (k + 0.75) / n)
            m.prism([p + v, q + v, q - v, p - v], z, z + size, material, material)


def keep(m, x, y, z, r, high, roof=None, wall="stone", flag_="flag"):
    """A round castle tower, crowned with battlements or a pointed roof and a pennant."""
    m.lathe([(r * 1.12, z - 0.5), (r, z + 1.0), (r, z + high - 1.2), (r * 1.18, z + high - 0.6), (r * 1.18, z + high)], wall, 14, x, y)
    m.flat(circle(r * 1.18, 14, x, y), z + high, wall)
    crenels(m, circle(r * 1.12, 14, x, y), z + high, wall, 0.7)
    top = z + high
    if roof:
        m.lathe([(r * 1.05, top), (r * 0.9, top + 1.4)], wall, 14, x, y)
        m.lathe([(r * 1.35, top + 1.3), (0.05, top + 1.4 + r * 2.4)], roof, 14, x, y)
        top += 1.4 + r * 2.4
    m.tube([(x, y, top - 0.2), (x, y, top + 2.4)], 0.05, "white", 4)
    q = [(x, y, top + 2.3), (x + 1.7, y + 0.3, top + 1.95), (x, y, top + 1.6)]
    m.triangles([q, q[::-1]], flag_)
    with m.detail(1):
        for a in range(0, 360, 90):
            u, v = math.cos(math.radians(a + 20)), math.sin(math.radians(a + 20))
            m.box(x + u * (r + 0.02) - 0.18, x + u * (r + 0.02) + 0.18, y + v * (r + 0.02) - 0.18, y + v * (r + 0.02) + 0.18, z + high * 0.55, z + high * 0.55 + 1.3, "black")


DRAGON = [(-4524, -6120, 3), (-4512, -6128, 5), (-4502, -6138, 9), (-4494, -6152, 12), (-4492, -6168, 9), (-4500, -6180, 5), (-4512, -6180, 6), (-4518, -6168, 8), (-4510, -6158, 5), (-4504, -6148, 3), (-4510, -6140, 3), (-4522, -6146, 5), (-4530, -6158, 6), (-4538, -6150, 4), (-4534, -6134, 3)]
TECHNIC = [(-4470, -6270, 2.5), (-4462, -6250, 8), (-4452, -6222, 15.5), (-4448, -6212, 16), (-4452, -6208, 15.6), (-4468, -6214, 14.6), (-4468, -6219, 14.2), (-4446, -6224, 13.2), (-4445, -6229, 12.8), (-4464, -6231, 11.8), (-4464, -6236, 11.2), (-4443, -6240, 10), (-4442, -6246, 8), (-4447, -6256, 2.6),
           (-4452, -6266, 7), (-4458, -6272, 5), (-4464, -6276, 3)]
SAUR = [(-4766, -6384, 2), (-4760, -6394, 6), (-4754, -6408, 8), (-4748, -6420, 7), (-4740, -6426, 5), (-4737, -6416, 3), (-4742, -6402, 5), (-4748, -6390, 3), (-4756, -6384, 4), (-4764, -6392, 3), (-4760, -6408, 2.4), (-4754, -6424, 3), (-4762, -6428, 4), (-4768, -6414, 3), (-4770, -6396, 2)]


def legoland(city):
    """LEGOLAND California (1999): the entrance, Castle Hill and its Dragon, the coasters, the water park, and Miniland's cities."""
    m = Model("LEGOLAND entrance and hotels", near=2400)
    ring, g, z = block(m, city, -4540, -6450, "hotelwhite", "photo", 13.5, "legored", 3)  # the hotel, striped in primary colours
    paints = ("legored", "legoyellow", "southwest", "signgreen")
    k = 0
    for a, b, ahead, out, length in edges(ring, 12):
        for u in np.arange(1, length - 6, 11.0):
            p, q = a + ahead * u, a + ahead * (u + 5.0)
            m.prism([p + out * 0.4, p, q, q + out * 0.4][::-1], g, z + 1.5, paints[k % 4], paints[k % 4])
            k += 1
    ring, g, z = block(m, city, -4740, -6500, "sandwall", "photo", 11.0, "stone", 2, False)  # the Castle Hotel (2018)
    crenels(m, ring, z + 1.0, "stone", 1.4)
    for k, p in enumerate(ring[:: max(1, len(ring) // 7)]):
        c = ring.mean(0)
        q = p + (c - p) / np.linalg.norm(c - p) * 1.0
        keep(m, *q, g, 3.4, 15.5, ("southwest", "legored")[k % 2], "sandpale")
    block(m, city, -4748, -6448, "bayblue", "photo", 10.0, "white", 2)  # Sea Life
    words(m, "SEA LIFE", (-4738, -6472, city.ground(-4748, -6472) + 6), -75, 2.0, "white")
    x, y, turn = -4657, -6438, 12  # the great gate of bricks
    g = city.ground(x, y)
    for dx, paint, high in ((-21, "legored", 4), (21, "southwest", 4)):
        with m.at(x, y, g, turn):
            brick(m, dx, 0, 0, 7, 3.6, 3.2, 0, paint)
            brick(m, dx, 0, 3.2, 7, 3.6, 3.2, 0, ("legoyellow", "signgreen")[dx > 0])
            m.solid(rect(dx - 3.5, dx + 3.5, -1.8, 1.8), 0, 7)
    with m.at(x, y, g, turn):
        m.box(-24, 24, -1.6, 1.6, 6.8, 10.8, "legoyellow", "legored")
        words(m, "LEGOLAND", (0, -1.65, 7.4), -90, 2.8, "legored")
        words(m, "LEGOLAND", (0, 1.65, 7.4), 90, 2.8, "legored")
        m.solid(rect(-24, 24, -1.6, 1.6), 6.8, 10.8)
    many(m, city, [(-4670, -6395, "campuswall"), (-4715, -6430, "campuswall"), (-4560, -6360, "stucco2"), (-4600, -6325, "sandwall"), (-4620, -6300, "sandwall"), (-4575, -6330, "sandwall"), (-4885, -6325, "blankwall"), (-4880, -6400, "campuswall"), (-4480, -6385, "blankwall")])
    about(m, city, "folk3", ((-4660, -6455), (-4650, -6470), (-4640, -6440), (-4690, -6470), (-4660, -6415)))
    about(m, city, "umbrellablue", [(-4500 + 5 * i, -6462 - 5 * j + i) for i in range(5) for j in range(2)])
    yield m

    m = Model("LEGOLAND Castle Hill", near=2200)
    x, y = -4530, -6110  # the castle the Dragon lives in
    ring = ccw(city.outline(x, y, 0.6))
    g = min(city.ground(*p) for p in ring)
    m.clear.append(ring)
    m.prism(ring, g - 0.6, g + 8.0, "stone", "gravel")
    crenels(m, ring, g + 8.0, "stone", 1.3)
    m.solid(ring, g, g + 9)
    for k, (px, py, r, h, roof) in enumerate(((-4545, -6096, 3.4, 15, "southwest"), (-4528, -6088, 3.0, 12, "legored"), (-4513, -6104, 3.2, 14, "southwest"), (-4508, -6124, 2.6, 11, None), (-4535, -6126, 3.0, 13, "legored"), (-4526, -6108, 4.2, 20, "southwest"))):
        keep(m, px, py, g, r, h, roof, "stone")
    m.wall((-4541, -6131.5), (-4529, -6131.5), g, g + 7, "stone", [(3.5, 8.5, 0, 5.4, True)], "black", 1.2)
    m.clear += [rect(-4544, -4488, -6186, -6126)]
    q = rides.coaster(m, city, DRAGON, "signgreen", "green", "steel", stand=4)
    rides.cars(m, q, 0.24, 8, "legored", "legoyellow")
    q = rides.coaster(m, city, TECHNIC, "legoyellow", "legored", "southwest", stand=3)
    rides.cars(m, q, 0.4, 1, "legored")
    m.clear += [rect(-4474, -4438, -6282, -6204)]
    many(m, city, [(-4575, -6075, "sandwall"), (-4490, -6205, "campuswall"), (-4487, -6310, "adobe"), (-4555, -6305, "adobe")], entry=1)
    about(m, city, "umbrellared", [(-4610 + 5 * i, -6062 - 5 * j) for i in range(2) for j in range(4)])
    about(m, city, "folk3", ((-4560, -6130), (-4590, -6160), (-4600, -6200), (-4560, -6240), (-4510, -6250)))
    yield m

    m = Model("LEGOLAND Miniland", near=1300)
    miniland(m, city)
    yield m

    m = Model("LEGOLAND west rides", near=2000)
    m.clear += [city.outline(-4752, -6406)]
    q = rides.coaster(m, city, SAUR, "legored", "wood", "wood", stand=2, gauge=0.5)
    rides.cars(m, q, 0.2, 6, "signgreen")
    many(m, city, [(-4905, -6225, "campuswall"), (-4885, -6185, "campuswall"), (-4855, -6155, "campuswall"), (-4900, -6165, "blankwall"), (-4665, -6110, "bayblue"), (-4915, -6130, "campuswall")], entry=1)
    x, y = -4821, -6215  # the blue sails over the Skipper's square
    rides.spread(m, x, y, city.ground(x, y), 15, 5, 7, "bluesail", 5)
    rides.spread(m, -4743, -6297, city.ground(-4743, -6297), 14, 5, 6, "bluesail", 7)
    for x, y, r in ((-4712, -6172, 11),):  # the Fun Town theatre in the round
        g = city.ground(x, y)
        m.clear.append(city.outline(x, y))
        rides.bowl(m, x, y, g, 5, 14, 120, 330, 8, "seatgrey", 0.4, "sail", (4, 14, 6, 7.5))
    for x, y, h, paint in ((-4858, -6331, 13, "flowerpink"), (-4743, -6310, 9, "legored"), (-4735, -6300, 9, "legoyellow")):  # Disco Drop and the Kid Power Towers
        g = city.ground(x, y)
        m.box(x - 0.8, x + 0.8, y - 0.8, y + 0.8, g, g + h, paint)
        m.lathe([(3.0, g + h * 0.6), (3.0, g + h * 0.6 + 1.0)], "southwest", 10, x, y)
        m.lathe([(1.6, g + h), (0.1, g + h + 1.4)], paint, 8, x, y)
    x, y = -4901, -6335  # Emmet's Flying Theater
    block(m, city, x, y, "southwest", "whiteroof", 14, "legoyellow", 2)
    x, y = -4877, -6283  # Ferrari and Driving School's little roads
    about(m, city, "cart", [(-4900 + 9 * i, -6276 - 6 * (i % 3)) for i in range(6)])
    # The boats' lake and Captain Cranky; a pirate ship swinging in the Splash Battle.
    pool(m, [(-4738, -6096), (-4712, -6090), (-4708, -6118), (-4718, -6140), (-4742, -6142), (-4748, -6120)], city.ground(-4728, -6118), "rock", "water")
    for px, py, a in ((-4730, -6108, 30), (-4722, -6128, 200)):
        gz = city.ground(px, py) + 0.2
        with m.at(px, py, gz, a):
            m.loft([np.array([(-4 * f, -1.4 * f, h), (3 * f, -1.4 * f, h), (5 * f, 0, h), (3 * f, 1.4 * f, h), (-4 * f, 1.4 * f, h)]) for f, h in ((0.8, 0), (1.0, 1.5))], "wood")
            m.flat(np.array([(-4, -1.4), (3, -1.4), (5, 0), (3, 1.4), (-4, 1.4)]), 1.2, "teak")
            m.tube([(0, 0, 1), (0, 0, 7)], 0.12, "wood", 5)
            sail = [(0.1, -2, 2.6), (0.1, 2, 2.6), (0.5, 1.6, 6.2), (0.5, -1.6, 6.2)]
            m.faces([sail, sail[::-1]], "sail")
    about(m, city, "folk3", ((-4780, -6170), (-4830, -6190), (-4860, -6240), (-4800, -6260), (-4790, -6310), (-4830, -6370), (-4760, -6350)))
    about(m, city, "umbrella", [(-4770 + 5 * i, -6268 - 5 * j) for i in range(4) for j in range(3)])
    yield m

    m = Model("LEGOLAND Water Park", near=2200)
    x, y = -4872, -6045  # orange and blue flumes from one tower, inside a lazy river
    g = city.ground(x, y)
    m.box(x + 8, x + 16, y - 4, y + 4, g + 11, g + 11.5, "wood")
    for i in (9, 15):
        for j in (-3, 3):
            m.tube([(x + i, y + j, g), (x + i, y + j, g + 14)], 0.25, "legored", 6)
    rides.spread(m, x + 12, y, g + 11.4, 6, 2.6, 2.4, "yellowsail", 4)
    for spots, paint in (([(12, 2, 11.5), (0, 8, 10.5), (-10, 12, 9), (-16, 6, 7.5), (-12, -2, 6), (-4, 2, 5), (-6, 12, 3.6), (-16, 18, 2.4), (-22, 8, 1.4)], "orange"), ([(12, 2, 11.5), (2, 16, 10), (-10, 20, 8), (-20, 16, 6), (-21, 4, 4), (-12, -6, 2.4), (-4, -12, 1.2)], "orange"),
                         ([(16, 0, 11.5), (24, 6, 10), (30, 0, 8), (26, -10, 6), (18, -12, 4.4), (22, -22, 2.4), (14, -28, 1.2)], "skyblue"), ([(16, -2, 11.5), (28, -6, 9.6), (34, -16, 7), (28, -26, 4.4), (20, -30, 1.8)], "legored")):
        q = rides.curve([(x + a, y + b, g + c) for a, b, c in spots], 2.2)
        m.tube(q, 0.85, paint, 8)
        with m.detail(1):
            for p in q[3::7]:
                m.tube([(*p[:2], g), tuple(p - (0, 0, 0.7))], 0.14, "steel", 5)
    river = rides.curve([(-4903, -6030, 0), (-4893, -6008, 0), (-4872, -6002, 0), (-4856, -6010, 0), (-4850, -6035, 0), (-4836, -6052, 0), (-4826, -6078, 0), (-4836, -6106, 0), (-4852, -6114, 0), (-4872, -6100, 0), (-4886, -6076, 0), (-4893, -6052, 0)], 5, True)[:-1, :2]
    level = [max(city.ground(p[0] + u, p[1] + v) for u in (-3, 0, 3) for v in (-3, 0, 3)) for p in river]
    for i in range(len(river)):
        a, b = river[i], river[(i + 1) % len(river)]
        d = (b - a) / np.linalg.norm(b - a)
        n = np.array([d[1], -d[0]])
        for w, z0, paint in ((3.4, 0.16, "sandpale"), (2.4, 0.3, "pool")):
            q = [(*p, level[j] + z0) for p, j in ((a - n * w, i), (b - n * w, (i + 1) % len(river)), (b + n * w, (i + 1) % len(river)), (a + n * w, i))]
            m.faces([q[::-1]], paint)
    wave = [(-4676, -6010), (-4676, -6032), (-4700, -6034), (-4722, -6034), (-4732, -6024), (-4730, -6006), (-4716, -6002), (-4700, -6010)]
    pool(m, ccw(np.array(wave, float)), city.ground(-4700, -6020), "sandpale", "pool", 3.0)
    g = city.ground(-4672, -6022)
    m.box(-4676, -4664, -6034, -6014, g, g + 7, "sand", "gravel")  # the Lion Temple
    for y0 in (-6031, -6017):
        m.box(-4679, -4676, y0 - 1.6, y0 + 1.6, g, g + 3.6, "ochre")
        m.dome(1.7, 1.9, g + 3.6, "terracotta", 8, -4677.6, y0, 3)
    for x0, y0, r in ((-4806, -6040, 15), (-4860, -6078, 16), (-4912, -6100, 14), (-4918, -6070, 9), (-4920, -6046, 8)):
        g = city.ground(x0, y0)
        a = np.linspace(0, 2 * math.pi, 18, endpoint=False)
        pool(m, np.column_stack([x0 + r * np.cos(a) * (1 + 0.14 * np.sin(2 * a)), y0 + 0.8 * r * np.sin(a)]), g, "sandpale", "pool", 1.5)
        m.tube([(x0, y0, g), (x0, y0, g + 5)], 0.3, "signgreen", 6)
        m.lathe([(3.0, g + 5), (0.2, g + 6.6)], "legoyellow", 10, x0, y0)
    about(m, city, "umbrellablue", [(-4925 + 4 * (i % 2), -6000 - 5.6 * i) for i in range(16)] + [(-4830 + 4.6 * i, -6092 - 3 * (i % 3)) for i in range(8)])
    about(m, city, "folk3", ((-4850, -6090), (-4820, -6060), (-4740, -6030), (-4900, -6080)))
    yield m


def miniland(m, city):
    """Miniland USA: cities at one twentieth of their size, built of twenty million bricks."""
    rng = np.random.default_rng(12)

    def towers(x, y, wide, count, low, high, paints=("stone", "terracotta", "sand", "seatgrey", "brick", "pale", "bluegreen")):
        for _ in range(count):
            px, py = x + rng.uniform(-wide, wide), y + rng.uniform(-wide, wide)
            w, d, h = rng.uniform(0.4, 1.0), rng.uniform(0.4, 1.0), rng.uniform(low, high)
            g = city.ground(px, py)
            paint = paints[rng.integers(len(paints))]
            m.box(px - w, px + w, py - d, py + d, g - 0.2, g + h, paint)
            if h > 2.4:
                m.box(px - w * 0.6, px + w * 0.6, py - d * 0.6, py + d * 0.6, g + h, g + h * 1.22, paint)
    at = lambda x, y: (x, y, city.ground(x, y))
    x, y, g = at(-4676, -6240)  # New York: the Empire State, Chrysler and One World Trade Center
    towers(x, y, 11, 46, 1.2, 4.4)
    m.loft([np.column_stack([circle(r, 4, x - 4, y - 5, 45 * t, 45 * t + 360), np.full(4, g + h)]) for r, h, t in ((1.3, 0, 1), (0.95, 7.0, 1))], "bluegreen")
    m.tube([(x - 4, y - 5, g + 7), (x - 4, y - 5, g + 8.8)], 0.06, "silver", 4)
    for w, z0, z1 in ((1.1, 0, 3.4), (0.75, 3.4, 5.6), (0.4, 5.6, 6.4)):
        m.box(x + 3 - w, x + 3 + w, y + 2 - w, y + 2 + w, g + z0, g + z1, "stone")
    m.tube([(x + 3, y + 2, g + 6.4), (x + 3, y + 2, g + 7.6)], 0.07, "silver", 4)
    m.lathe([(0.7, g), (0.7, g + 4.4), (0.5, g + 5.0), (0.05, g + 6.6)], "silver", 8, x + 6, y - 3)
    x, y, g = at(-4675, -6227)  # Liberty on her star
    m.prism(circle(1.2, 10, x, y), g, g + 0.8, "stone", "stone")
    m.lathe([(0.45, g + 0.8), (0.4, g + 1.4), (0.3, g + 2.2), (0.12, g + 2.5), (0.14, g + 2.8)], "copper", 8, x, y)
    m.tube([(x + 0.2, y, g + 2.3), (x + 0.5, y, g + 3.2)], 0.07, "copper", 5)
    x, y, g = at(-4655, -6201)  # San Francisco: the red bridge, the pyramid, terraces of houses
    towers(x + 3, y + 1, 7, 26, 0.7, 2.6, ("pale", "sand", "cream", "flowerpink", "bridgeblue"))
    m.lathe([(0.9, g), (0.05, g + 4.6)], "pale", 4, x + 4, y + 3, smooth=False)
    for f in (-1, 1):
        for s in (-0.5, 0.5):
            m.box(x - 9 + 5 * f - 0.15, x - 9 + 5 * f + 0.15, y + s - 0.1, y + s + 0.1, g - 0.2, g + 3.0, "red")
    m.box(x - 18, x, y - 0.5, y + 0.5, g + 0.9, g + 1.05, "red")
    for s in (-0.5, 0.5):
        m.tube([(x - 18, y + s, g + 1), (x - 14, y + s, g + 3), (x - 9, y + s, g + 1.2), (x - 4, y + s, g + 3), (x, y + s, g + 1)], 0.05, "red", 4)
    x, y, g = at(-4656, -6272)  # Las Vegas: the Luxor, the Stratosphere, the Eiffel Tower
    towers(x, y, 10, 22, 0.8, 3.2, ("ochre", "southwest", "purple", "pale", "legored", "gold"))
    m.lathe([(2.0, g), (0.02, g + 2.6)], "blackglass", 4, x - 6, y + 4, 45, 405, smooth=False)
    m.tube([(x + 6, y + 5, g), (x + 6, y + 5, g + 5)], [0.5, 0.2], "pale", 7)
    m.lathe([(0.3, g + 4.8), (0.9, g + 5.2), (0.9, g + 5.5), (0.1, g + 6.6)], "silver", 10, x + 6, y + 5)
    x, y, g = at(-4599, -6254)  # Washington: the Capitol, the Monument, the White House
    m.box(x - 6, x + 6, y - 1.5, y + 1.5, g, g + 1.8, "white")
    m.lathe([(1.7, g + 1.8), (1.7, g + 2.6), (1.4, g + 3.4), (0.8, g + 4.2), (0.2, g + 4.5), (0.05, g + 5.3)], "white", 16, x, y)
    m.lathe([(0.4, g), (0.3, g + 6.4), (0.02, g + 6.8)], "white", 4, x, y + 11, 45, 405, smooth=False)
    m.box(x - 2.4, x + 2.4, y - 8.6, y - 7, g, g + 1.4, "white")
    towers(x, y - 1, 9, 12, 0.6, 1.4, ("white", "sand", "pale"))
    for x0, y0, n, lo, hi, p in ((-4635, -6206, 26, 0.6, 2.2, ("sand", "stucco", "terracotta", "pale", "tealseat")), (-4645, -6239, 24, 0.8, 3.0, ("bayblue", "pale", "sand", "emeraldglass", "white")), (-4682, -6287, 20, 0.5, 1.5, ("white", "brick", "seatgrey"))):
        towers(x0, y0, 9, n, lo, hi, p)
    x, y, g = at(-4726, -6239)  # the Eiffel Tower, on four legs
    for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        m.tube([(x + 1.4 * i, y + 1.4 * j, g), (x + 0.7 * i, y + 0.7 * j, g + 1.8), (x + 0.2 * i, y + 0.2 * j, g + 4.2), (x, y, g + 6.4)], [0.22, 0.17, 0.12, 0.04], "bronze", 4)
    for w, h in ((1.0, 1.5), (0.6, 2.6)):
        m.box(x - w, x + w, y - w, y + w, g + h, g + h + 0.15, "bronze")
    x, y, g = at(-4716, -6264)  # the Taj Mahal
    m.box(x - 1.6, x + 1.6, y - 1.6, y + 1.6, g, g + 1.6, "white")
    m.lathe([(0.8, g + 1.6), (0.95, g + 2.2), (0.6, g + 2.9), (0.03, g + 3.5)], "white", 12, x, y)
    for i, j in ((-2.3, -2.3), (2.3, -2.3), (2.3, 2.3), (-2.3, 2.3)):
        m.lathe([(0.2, g), (0.14, g + 2.4), (0.02, g + 2.8)], "white", 6, x + i, y + j)
    x, y, g = at(-4709, -6309)  # Big Ben and the London Eye
    m.box(x + 1, x + 1.9, y - 0.45, y + 0.45, g, g + 3.6, "ochre")
    m.lathe([(0.6, g + 3.6), (0.03, g + 5.0)], "hull", 4, x + 1.45, y, 45, 405, smooth=False)
    m.tube([(x - 1, y + 2.0 * math.cos(a), g + 2.4 + 2.0 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 21)], 0.08, "white", 4)
    boulder(m, -4703, -6210, city.ground(-4703, -6210), 7, 3.4, 3.6, 10, 5, "stone")  # Rushmore's rock


FIELDS = [(-5347, -6050), (-5328, -6115), (-5275, -6240), (-5283, -6262), (-5198, -6423), (-5205, -6448), (-5183, -6457), (-5111, -6595), (-5099, -6617), (-5032, -6748), (-5000, -6805), (-5078, -6822), (-5158, -6826), (-5320, -6560), (-5349, -6493), (-5398, -6379), (-5450, -6399), (-5640, -5955), (-5503, -5690)]


def flowers(city):
    """The Flower Fields at Carlsbad Ranch: fifty acres of ranunculus in broad bands of colour, as they stand from March to May."""
    field = shapely.make_valid(shapely.Polygon(FIELDS)).buffer(-6)
    paints = ("legored", "flowerpink", "legoyellow", "orange", "white", "flowerpink", "purple", "legoyellow", "red", "cream", "orange", "flowerpink")
    turn = math.radians(24)
    u, v = np.array([math.cos(turn), math.sin(turn)]), np.array([-math.sin(turn), math.cos(turn)])
    spots = np.asarray(field.convex_hull.exterior.coords)
    cells = {}
    wide, step = 7.0, 10.0
    for j in range(int((spots @ v).min() // 9), int((spots @ v).max() // 9) + 1):
        for i in range(int((spots @ u).min() // step), int((spots @ u).max() // step) + 1):
            p = u * step * i + v * 9 * j
            quad = [p, p + u * step, p + u * step + v * wide, p + v * wide]
            if field.contains(shapely.Polygon(quad)):
                cells.setdefault((int(p[0] // 420), int(p[1] // 420)), []).append((j, quad))
    for k, (_, quads) in enumerate(sorted(cells.items())):
        m = Model(f"Flower Fields {k + 1}", near=3000)
        for j, quad in quads:
            m.faces([[(*q, city.ground(*q) + 0.45) for q in quad]], paints[j % len(paints)])
            with m.detail(2):  # the blooms stand up in rows
                for f in (0.12, 0.37, 0.62, 0.87):
                    a, b = quad[0] + (quad[3] - quad[0]) * f, quad[1] + (quad[2] - quad[1]) * f
                    za, zb = city.ground(*a) + 0.4, city.ground(*b) + 0.4
                    r = v * 0.5
                    for s in (-1, 1):
                        face = [(*(a + r * s), za), (*(b + r * s), zb), (*b, zb + 0.4), (*a, za + 0.4)]
                        m.faces([face[::s]], paints[j % len(paints)])
        yield m
    m = Model("Flower Fields barns", near=1800)
    for x, y, roof, wall in ((-5285, -6750, "tealseat", "white"), (-5335, -6630, "tealseat", "white"), (-5255, -6715, "tealseat", "white"), (-5370, -6480, "whiteroof", "stucco2")):
        gabled(m, city, x, y, wall, roof, 4.4, 2.6, 0.8, entry=1)
    g = city.ground(-5236, -6700)
    mast(m, -5236, -6700, g, 14, stars=3.0)
    for k in range(18):  # the flag of petunias on the slope
        for j in range(13):
            x0, y0 = -5185 + 5.2 * k, -6770 - 3.6 * j
            blue = k < 7 and j < 7
            pts = [(x0, y0), (x0 + 5.2, y0), (x0 + 5.2, y0 + 3.6), (x0, y0 + 3.6)]
            if shapely.Polygon(FIELDS).contains(shapely.Point(x0 + 2, y0)):
                m.faces([[(*q, city.ground(*q) + 0.6) for q in pts]], "southwest" if blue else ("legored", "white")[j % 2])
    about(m, city, "folk3", ((-5240, -6720), (-5200, -6690), (-5170, -6620)))
    # The windmill of 1971 (Andersen's), beside the freeway, now a hotel's.
    many(m, city, [(-5480, -6760, "delwall"), (-5540, -6690, "delwall"), (-5500, -6690, "delwall"), (-5590, -6690, "delwall"), (-5490, -6730, "delwall"), (-5525, -6710, "delwall")], entry=1)
    x, y = -5549, -6772
    g = city.ground(x, y)
    m.lathe([(5.2, g), (4.4, g + 9), (3.3, g + 15.5)], "white", 8, x, y, smooth=False)
    m.prism(circle(6.2, 8, x, y), g + 6.0, g + 6.4, "wood", "wood", "wood")
    m.lathe([(3.9, g + 15.5), (3.4, g + 17.4), (1.6, g + 19), (0.1, g + 19.6)], "southwest", 8, x, y)
    hub = np.array([x - 4.2, y - 2.0, g + 16])
    n, s = np.array([-0.9, -0.43, 0]), np.array([0.43, -0.9, 0])
    m.tube([hub - n * 3, hub + n * 0.6], 0.3, "wood", 6)
    for k in range(4):
        a = math.radians(20 + 90 * k)
        d, e = s * math.cos(a) + np.array([0, 0, math.sin(a)]), -s * math.sin(a) + np.array([0, 0, math.cos(a)])
        m.beam(hub, hub + d * 9.5, 0.2, 0.25, "wood")
        q = [hub + d * 1.8 + e * 0.1, hub + d * 9.3 + e * 0.1, hub + d * 9.3 + e * 1.7, hub + d * 1.8 + e * 1.7]
        m.faces([q, q[::-1]], "sail")
    m.solid(circle(4.6, 8, x, y), g, g + 19)
    yield m
    m = Model("Carlsbad Premium Outlets", near=1800)
    many(m, city, [(-5480, -6470, "shopwall"), (-5560, -6500, "shopwall"), (-5610, -6480, "shopwall"), (-5520, -6440, "shopwall"), (-5560, -6420, "shopwall"), (-5640, -6420, "shopwall"), (-5600, -6340, "shopwall")], entry=3)
    about(m, city, "folk3", ((-5530, -6470), (-5550, -6390)))
    yield m


def safari(city):
    """San Diego Zoo Safari Park: Nairobi Village, the balloon on its cable, the lagoon, the Wings of the World aviary, the tram, and the
    herds on the African plains."""
    m = Model("Safari Park Nairobi Village", near=2200)
    for x, y in ((24340, -9330), (24460, -9310), (24470, -9350), (24470, -9480), (24440, -9480), (24450, -9540), (24375, -9555), (24490, -9545), (24540, -9640), (24560, -9690), (24650, -9760), (24690, -9820), (24680, -9640), (24740, -9620), (24590, -9450), (24620, -9285), (24640, -9240)):
        ring = ccw(city.outline(x, y, 0.6))
        c, turn, long, wide = box_of(ring)
        if long > 60 or long < 5 or any(len(d) == len(ring) and np.allclose(d, ring) for d in m.clear):
            continue
        m.clear.append(ring)
        g = min(city.ground(*p) for p in ring)
        m.prism(shrink(ring, 0.8), g - 0.5, g + 3.4, "sandwall", foot=g)
        hipped(m, ring, g + 3.3, min(5.0, wide * 0.36), "teak" if long > 9 else "redwood", 1.0)  # steep roofs of thatch
        m.solid(ring, g, g + 5)
    for k, (x, y) in enumerate(((24420, -9420), (24408, -9400), (24500, -9500), (24520, -9560), (24395, -9470), (24575, -9595))):  # round huts
        g = city.ground(x, y)
        m.lathe([(3.0, g - 0.3), (3.0, g + 2.6)], "sand", 12, x, y)
        m.lathe([(4.4, g + 2.3), (2.2, g + 4.6), (0.2, g + 6.4)], "teak", 12, x, y)
        m.solid(circle(3, 8, x, y), g, g + 5)
    ring = ccw(city.outline(24341, -9328, 0.6))
    g = min(city.ground(*p) for p in ring)
    netting(m, ring, g, 10, ((24331, -9328, 14), (24351, -9328, 14)), post="redwood")
    x, y = 24600, -9614  # Balloon Safari: a helium balloon 22 m across that rises 120 m
    g = city.ground(x, y)
    m.clear.append(circle(16, 12, x, y))
    m.lathe([(13, g - 0.3), (13, g + 0.5)], "concrete", 28, x, y)
    m.flat(circle(13, 28, x, y), g + 0.5, "wood")
    c, r = g + 58, 10.8
    a = np.linspace(-math.pi / 2, math.pi / 2, 15)
    for k in range(16):  # gores of cream and terracotta
        m.lathe([(max(0.03, r * math.cos(t)), c + r * math.sin(t)) for t in a], ("yellowsail", "sail")[k % 2], 3, x, y, 22.5 * k, 22.5 * (k + 1))
    z = c - r - 6.5
    for k in range(12):
        t = math.radians(30 * k)
        m.tube([(x + r * 0.94 * math.cos(t), y + r * 0.94 * math.sin(t), c - r * 0.34), (x + 3.0 * math.cos(t), y + 3.0 * math.sin(t), z + 2.4)], 0.035, "steel", 3)
    m.lathe([(3.0, z), (3.0, z + 1.2)], "seatgrey", 16, x, y)
    m.prism(circle(3.1, 16, x, y), z - 0.3, z, "steel", "wood", "steel", [circle(1.7, 12, x, y)])
    m.lathe([(3.05, z + 2.35), (3.05, z + 2.5)], "steel", 16, x, y)
    for t in np.radians(np.arange(0, 360, 60)):
        m.tube([(x + 3.03 * math.cos(t), y + 3.03 * math.sin(t), z + end) for end in (1.1, 2.4)], 0.05, "steel", 4)
    m.tube([(x, y, g + 0.5), (x, y, z)], 0.05, "iron", 4)
    m.solid(circle(9, 10, x, y), c - 9, c + 9)
    about(m, city, "folk3", ((24580, -9600), (24480, -9420), (24450, -9500), (24520, -9620), (24650, -9700)))
    about(m, city, "umbrella", [(24470 + 5 * i, -9395 - 5 * j) for i in range(3) for j in range(3)])
    m.place(m.part("flamingos", rides.flamingos), 24420, -9395, city.ground(24420, -9395))
    yield m
    for name, middle, herds in (("Safari Park plains north", (24950, -9330), (("giraffe", 24960, -9280, 40, 6), ("antelope", 24990, -9170, 50, 12), ("rhino", 24910, -9390, 40, 5), ("antelope", 24880, -9440, 40, 10), ("zebra", 25060, -9410, 40, 7), ("antelope", 25100, -9300, 40, 10))),
                                ("Safari Park plains south", (24900, -9700), (("giraffe", 24880, -9620, 40, 7), ("rhino", 24960, -9730, 36, 5), ("antelope", 24860, -9780, 40, 12), ("zebra", 24760, -9560, 30, 6), ("antelope", 24990, -9620, 36, 9), ("elephant", 24620, -9330, 20, 7), ("elephant", 24600, -9450, 14, 4)))):
        m = Model(name, near=1300)
        for kind, x, y, wide, n in herds:
            rides.graze(m, city, kind, x, y, (wide, wide * 0.8), n)
        if "north" in name:
            many(m, city, [(25055, -9515, "sandwall")], entry=0)
            m.place(m.part("tram", rides.tram), 25095, -9450, city.ground(25095, -9450), 80)
        else:
            m.place(m.part("tram", rides.tram), 24855, -9905, city.ground(24855, -9905), 150)
            g = city.ground(24750, -9614)  # the savanna's feeding shelter and boma
            m.lathe([(7, g + 3.4), (0.4, g + 6.6)], "teak", 14, 24850, -9690)
            for a in range(0, 360, 45):
                px, py = 24850 + 5.6 * math.cos(math.radians(a)), -9690 + 5.6 * math.sin(math.radians(a))
                m.tube([(px, py, city.ground(px, py) - 0.4), (px, py, g + 3.6)], 0.16, "redwood", 5)
        yield m


def harbor(city):
    """Oceanside Harbor: the village's Cape Cod shops round a little lighthouse, the harbour office, and Cape Rey over the inlet."""
    m = Model("Oceanside Harbor village", near=2000)
    for x, y, high in ((-12230, 2300, 5.0), (-12210, 2280, 5.0), (-12250, 2315, 4.6), (-12170, 2240, 8), (-12150, 2225, 8), (-12195, 2495, 5), (-12165, 2495, 5), (-11980, 2290, 5), (-11935, 2320, 6)):
        ring = ccw(city.outline(x, y, 0.6))
        if any(len(c) == len(ring) and np.allclose(c, ring) for c in m.clear) or box_of(ring)[2] > 130:
            continue
        m.clear.append(ring)
        g = min(city.ground(*p) for p in ring)
        m.prism(ring, g - 0.5, g + high, "delwall", foot=g)
        hipped(m, ring, g + high, 2.4, "shingle", 0.8, 3.5)
        m.solid(ring, g, g + high + 1.5)
    x, y = -12243, 2288  # the lighthouse over the oyster bar
    g = city.ground(x, y)
    m.lathe([(3.1, g - 0.4), (2.9, g + 3), (2.2, g + 12.4)], "white", 8, x, y, smooth=False)
    m.lathe([(2.24, g + 11.0), (2.2, g + 12.45)], "southwest", 8, x, y, smooth=False)
    m.prism(circle(3.1, 8, x, y), g + 12.4, g + 12.8, "southwest", "white", "southwest")
    m.prism(circle(1.6, 8, x, y), g + 12.8, g + 15.0, "lampglass", foot=g)
    m.lathe([(2.0, g + 15.0), (0.3, g + 16.8), (0.05, g + 17.8)], "southwest", 8, x, y)
    m.solid(circle(2.8, 8, x, y), g, g + 17)
    about(m, city, "umbrellablue", [(-12262 + 4.4 * i, 2272 - 4.4 * j) for i in range(4) for j in range(2)])
    about(m, city, "folk3", ((-12240, 2270), (-12280, 2330), (-12130, 2205), (-12400, 2440)))
    about(m, city, "lantern", line((-12380, 2470), (-12120, 2200), 12))
    yield m
    m = Model("Cape Rey Oceanside", near=1800)
    many(m, city, [(-11770, 2550, "hotelwhite"), (-11830, 2630, "hotelwhite"), (-11790, 2610, "hotelwhite"), (-11955, 2580, "campuswall")], band=None)
    yield m
    m = Model("North Coast Village", near=1800)
    for x, y in ((-12060, 1920), (-11940, 1950), (-11860, 1910), (-11900, 1990), (-11830, 1970), (-11880, 1870)):
        block(m, city, x, y, "hotelwhite", "photo", None, "pale", 1)
    yield m
    # The two new hotels at the pier's head, and lifeguards along the beaches.
    m = Model("Oceanside beach resorts", near=2000)
    many(m, city, [(-11327, 1155, "hotelwhite"), (-11264, 1058, "hotelwhite"), (-11397, 1250, "tanresident"), (-11291, 1330, "blankwall")], band=(3.4, "pale"), entry=3)
    x, y = -11460, 1055  # the amphitheatre and the bandshell by the pier
    g = city.ground(x, y)
    rides.bowl(m, x, y, g, 9, 24, -60, 60, 9, "stone", 0.4, step="stone")
    m.solid(circle(3, 6, x, y), g, g + 1)
    yield m
    yield from strand(city, "Oceanside", [(-12500 + 0.72 * (1900 - y), y) for y in np.arange(-1700, 1900, 330)], (0.8, 0.6))
    yield from strand(city, "Carlsbad", [(-9800 + 0.55 * (-1700 - y), y) for y in np.arange(-6200, -1700, 520)], (0.88, 0.47), 1)
    yield from strand(city, "Encinitas", [(-4700 + 0.42 * (-12000 - y), y) for y in np.arange(-17400, -12000, 620)], (0.9, 0.42), 1)


def realization(city):
    """The Self-Realization Fellowship's hermitage (1937) at Encinitas: white walls and golden lotus towers over the surf at Swami's."""
    m = Model("Self-Realization Fellowship", near=3000)
    for x, y, high in ((-3040, -16450, 5.5), (-3020, -16415, 5.5)):
        tiled(m, city, x, y, "white", "clay", high, 2.4, 2, inward=5)
    for x, y in ((-2947, -16465), (-2968, -16498), (-2925, -16490)):
        block(m, city, x, y, "white", "whiteroof", None, "white", 1, False)
    # Three towers with lotuses of gold on the wall along the coast highway.
    for x, y, r, h in ((-2938, -16405, 3.6, 11), (-2920, -16440, 2.6, 8), (-2955, -16372, 2.6, 8)):
        g = city.ground(x, y)
        m.prism(rect(x - r, x + r, y - r, y + r), g - 1, g + h, "white", "white")
        cornice(m, rect(x - r, x + r, y - r, y + r), g + h - 0.8, 0.5, 0.6, "white")
        for k in range(8):
            a = math.radians(45 * k)
            b0 = np.array([x, y]) + r * 0.62 * np.array([math.cos(a), math.sin(a)])
            m.lathe([(r * 0.26, g + h), (r * 0.40, g + h + r * 0.5), (r * 0.30, g + h + r * 1.0), (0.03, g + h + r * 1.5)], "goldtile", 8, *b0)
        m.lathe([(r * 0.7, g + h), (r * 0.8, g + h + r * 0.7), (r * 0.52, g + h + r * 1.5), (0.04, g + h + r * 2.4)], "gold", 14, x, y)
        m.solid(rect(x - r, x + r, y - r, y + r), g, g + h + r * 1.8)
        with m.detail(1):
            for a in range(4):
                with m.at(x, y, g, 90 * a):
                    m.wall((-1.2, -r - 0.05), (1.2, -r - 0.05), 1.0, h * 0.75, "white", [(0.4, 2.0, 0.4, h * 0.6, True)], "bluetile", 0.3)
    wall_ = [(-2962, -16350), (-2938, -16402), (-2918, -16445), (-2895, -16500)]
    for a, b in zip(wall_, wall_[1:]):
        g = min(city.ground(*a), city.ground(*b))
        m.beam((*a, city.ground(*a) + 1.2), (*b, city.ground(*b) + 1.2), 0.5, 3.0, "white")
    for x, y, r in ((-3010, -16492, 5), (-2998, -16504, 4)):  # the koi ponds of the meditation garden
        g = city.ground(x, y)
        a = np.linspace(0, 2 * math.pi, 14, endpoint=False)
        pool(m, np.column_stack([x + r * np.cos(a) * (1 + 0.15 * np.sin(3 * a)), y + 0.7 * r * np.sin(a)]), g, "rock", "pond")
    x, y = -2906, -16533  # Swami's: the stairs down to the break
    pts = [(-2900, -16520), (-2914, -16534), (-2908, -16546), (-2922, -16560)]
    top = city.ground(*pts[0])
    for k, (a, b) in enumerate(zip(pts, pts[1:])):
        za, zb = top + (3.0 - top) * k / 3, top + (3.0 - top) * (k + 1) / 3
        m.beam((*a, za), (*b, zb), 2.0, 0.35, "wood")
        for p, z in ((a, za), (b, zb)):
            m.tube([(*p, min(city.ground(*p), z) - 1), (*p, z + 1.1)], 0.14, "redwood", 5)
        m.rail([(*a, za + 0.2), (*b, zb + 0.2)], 1.0, "redwood", 1.6, 2)
    yield m


def works(city):
    """Carlsbad's shore: the desalination plant (2015), the largest in the country, and the new power station that took over from the Encina
    plant, whose 120 m stack came down in 2021."""
    m = Model("Carlsbad desalination plant", near=2400, clear=[circle(9, 8, -6864, -5063)])  # the old stack is still in the lidar
    for x, y, high, wall in ((-6900, -5030, 13, "blankwall"), (-6875, -4970, 9, "greytower"), (-6830, -5100, 7, "blankwall"), (-6850, -5040, 7, "greytower")):
        block(m, city, x, y, wall, "photo", high, "bridgeblue", 2)
    for k in range(6):
        x, y = -6930 + 12 * (k % 3) + 3 * (k // 3), -4955 - 12 * (k // 3)
        g = city.ground(x, y)
        m.lathe([(4.6, g), (4.6, g + 8), (0.3, g + 9.4)], "tealseat", 18, x, y)
    for x, y in ((-6743, -4888), (-6735, -4905)):
        g = city.ground(x, y)
        m.clear.append(circle(9, 10, x, y))
        m.lathe([(8, g), (8, g + 11), (0.3, g + 12.6)], "pale", 22, x, y)
        m.solid(circle(8, 10, x, y), g, g + 12)
    for k in range(5):  # the five turbines of the Carlsbad Energy Center, each with its stack
        x, y = -6764 + 14 * k, -4818 - 3.2 * k if k < 2 else -4935 - 22 * (k - 2)
        g = city.ground(x, y)
        with m.at(x, y, g, 20):
            m.box(-9, 6, -3.4, 3.4, 0, 7.5, "greytower", "gravel")
            m.box(6, 12, -4.6, 4.6, 1, 13, "seatgrey", "gravel")
            m.lathe([(2.0, 0), (1.7, 27)], "silver", 14, 16, 0)
            m.lathe([(1.4, 26.9), (1.4, 27)], "black", 14, 16, 0)
            m.solid(rect(-9, 12, -4.6, 4.6), 0, 10)
            m.solid(circle(2, 8, 16, 0), 0, 27)
    yield m


def inland(city):
    """Cal State San Marcos on its hill, Palomar Medical Center's garden tower, and the California Center for the Arts in Escondido."""
    m = Model("Cal State San Marcos", near=2600)
    many(m, city, [(9560, -5950, "campuswall"), (9680, -5910, "campuswall"), (9730, -5950, "campuswall"), (9660, -6010, "campuswall"), (9670, -6040, "campuswall"), (9510, -6090, "librarywall"), (9600, -6140, "campuswall"), (9610, -6210, "campuswall"), (9680, -6200, "campuswall"), (9680, -6230, "campuswall"), (9500, -6240, "campuswall"), (9590, -6270, "campuswall"), (9520, -6280, "campuswall"), (9670, -6310, "blankwall")], band=None, entry=2, base="stone")
    x, y = 9553, -6095  # the clock tower at the head of the stairs
    g = city.ground(x, y)
    m.prism(circle(9, 24, x, y), g - 0.2, g + 0.12, "redmetal", "redmetal")
    about(m, city, "lantern", line((9560, -6060), (9590, -6000), 5))
    for k in range(12):
        a, b = np.array([9560.0, -6165 - 1.1 * k]), np.array([9580.0, -6160 - 1.1 * k])
        m.beam((*a, g - 0.4 * k), (*b, g - 0.4 * k), 1.1, 0.4, "concrete")
    about(m, city, "folk3", ((9555, -6090), (9560, -6030), (9600, -6000), (9600, -6180)))
    yield m
    m = Model("Palomar Medical Center", near=3500)  # 2012: eleven floors in two wings, balconies of green on every one
    outline = ccw(city.outline(13030, -6900, 0.6))
    g = min(city.ground(*p) for p in outline)
    m.clear.append(outline)
    base = ccw(np.array([(12990, -6862), (13076, -6862), (13076, -6966), (12990, -6966)], float))
    m.prism(base, g - 1, g + 11, "clearoffice", "photo", foot=g)
    parapet(m, base, g + 11, 1.2, "pale")
    m.solid(base, g - 1, g + 12)
    tower = ccw(np.array([(12981, -6833), (13040, -6830), (13082, -6838), (13095, -6843), (13146, -6837), (13158, -6865), (13120, -6873), (13093, -6876), (13055, -6864), (12990, -6862)], float))
    m.prism(tower, g - 1, g + 52, "silverglass", "photo", foot=g)
    m.solid(tower, g - 1, g + 53)
    parapet(m, tower, g + 52, 1.4, "white")
    bands(m, tower, g + 8, g + 52, 4.5, 1.2, 0.7, "white")
    m.box(13052, 13080, -6868, -6846, g + 52, g + 57.5, "louvre", "gravel")
    with m.detail(1):
        for k in range(9):  # planted terraces between the two wings
            z = g + 12 + 4.5 * k
            m.prism([(13078, -6838), (13098, -6843), (13096, -6834), (13082, -6830)][::-1], z, z + 0.4, "white", "pine", "white")
            m.rail([(13082, -6830.2, z + 0.4), (13096, -6834, z + 0.4)], 1.1, "steel", 2, 2)
    m.flat(circle(8, 20, 13027, -6846), g + 53.5, "court")
    for bar in (rect(-1, 1, -4, 4), rect(-4, 4, -1, 1)):
        m.flat(bar + (13027, -6846), g + 53.6, "white")
    m.prism(circle(9, 20, 13027, -6846), g + 52, g + 53.4, "concrete", "concrete")
    block(m, city, 13240, -6770, "campuswall", "photo", None)
    yield m
    m = Model("California Center for the Arts, Escondido", near=2600)
    many(m, city, [(16430, -6790, "missionwall"), (16400, -6770, "missionwall"), (16510, -6840, "missionwall"), (16520, -6890, "missionwall"), (16480, -6720, "missionwall"), (16500, -6670, "missionwall"), (16620, -6800, "missionwall"), (16655, -6765, "missionwall"), (16690, -6770, "missionwall")], trim="cream", entry=3)
    x, y = 16672, -6782  # City Hall's domed rotunda (1988), and its ring of columns round the fountain
    g = city.ground(x, y)
    m.lathe([(11.4, g), (11.4, g + 12)], "missionwall", 24, x, y, foot=g)
    m.lathe([(12.2, g + 12), (12.2, g + 12.9)], "cream", 24, x, y)
    m.dome(11, 6.4, g + 12.9, "greenglass", 24, x, y, 5)
    m.lathe([(0.9, g + 19), (0.9, g + 20.4), (0.05, g + 22)], "cream", 8, x, y)
    m.solid(circle(11, 10, x, y), g, g + 18)
    x, y = 16633, -6771
    g = city.ground(x, y)
    pool(m, circle(9.6, 28, x, y), g, "stone", "pond")
    with m.detail(1):
        for r, h in ((0, 5), (3, 3), (5, 2)):
            for k in range(1 if r == 0 else 8):
                a = math.radians(45 * k)
                m.tube([(x + r * math.cos(a), y + r * math.sin(a), g), (x + r * math.cos(a), y + r * math.sin(a), g + h)], [0.18, 0.05], "spray", 5)
    for k in range(20):
        a = math.radians(18 * k)
        px, py = x + 22 * math.cos(a), y + 22 * math.sin(a)
        m.lathe([(0.6, g - 0.3), (0.45, g + 0.6), (0.42, g + 6.0), (0.65, g + 6.5)], "cream", 8, px, py)
    m.prism(circle(23.2, 40, x, y), g + 6.5, g + 7.8, "cream", "teak", "cream", [circle(20.8, 40, x, y)])
    about(m, city, "folk2", ((16633, -6750), (16580, -6720)))
    gabled(m, city, 16568, -6640, "redwood", "redmetal", 5.5, 3.0, 0.8)  # the vine-park barn
    yield m


def north_county(city):
    for build in (legoland, flowers, safari, harbor, realization, works, inland):
        yield from build(city)
