"""San Diego Zoo and SeaWorld: buildings on the survey's outlines, and the rides, pools, stadiums and aviaries as the 2024 photo shows them."""
import math

import numpy as np

from . import rides
from .civic import cornice, rect
from .kit import Model, ccw, circle, shrink
from .pieces import about, block, box_of, cable, hipped, line, mast, netting, pool, words


def zoo(city):
    """San Diego Zoo: the entrance and its plaza, the Reptile House, Wildlife Explorers Basecamp, the aviaries, Elephant Odyssey, Africa
    Rocks, and the Skyfari (1969) over the canyons."""
    m = Model("San Diego Zoo entrance", near=2000)
    # Green metal roofs over the gates, the shop and the clinic behind the plaza.
    for x, y, high in ((10570, -7025, 5.0), (10607, -7022, 6.0), (10556, -7000, 5.5), (10530, -6978, 6.0), (10542, -7015, 4.6)):
        ring = ccw(city.outline(x, y, 0.8))
        g = min(city.ground(*p) for p in ring)
        m.clear.append(ring)
        m.prism(ring, g - 0.6, g + high, "missionwall", foot=g)
        hipped(m, ring, g + high, 2.6, "copper", inward=5.0)
        m.solid(ring, g - 0.6, g + high + 2)
    g = city.ground(10636, -7022)
    with m.at(10640, -7022, g, 90):  # the arch over the way in, with its name
        for x in (-13, 13):
            m.box(x - 1.0, x + 1.0, -1.0, 1.0, 0, 7.4, "sandwall", "cream")
        m.box(-14.4, 14.4, -0.5, 0.5, 7.4, 9.6, "green", "copper")
        words(m, "SAN DIEGO ZOO", (0, -0.55, 7.7), -90, 1.5, "white")
    with m.at(10640, -7022, g, 0):
        words(m, "SAN DIEGO ZOO", (0.55, 0, 7.7), 0, 1.5, "white")
    for x, y in ((10652, -7006), (10652, -7038), (10646, -7046)):
        mast(m, x, y, city.ground(x, y), 13, stars=2.4 if y == -7038 else 0)
    about(m, city, "folk3", ((10640, -7020), (10626, -7032), (10610, -6992), (10590, -6985), (10560, -6930), (10540, -6900), (10512, -6880)))
    about(m, city, "lantern", line((10632, -7040), (10632, -7004), 4) + line((10606, -6980), (10590, -6900), 5))
    # The Reptile House (1936): a tile-roofed square round a court.
    ring = ccw(city.outline(10490, -6900, 0.6))
    g = city.ground(10490, -6900)
    m.clear.append(ring)
    court = shrink(ring, 8.5)
    m.prism(ring, g - 0.6, g + 4.4, "adobe", foot=g, holes=[shrink(ring, 15)])
    for low, up, a, b in ((-1.0, 4.5, 4.3, 6.2), (4.5, 9.0, 6.2, 4.6)):
        m.loft([np.column_stack([shrink(ring, low), np.full(len(ring), g + a)]), np.column_stack([shrink(ring, up), np.full(len(ring), g + b)])], "clay")
    m.flat(court, g + 4.6, "cream", [shrink(ring, 15)])
    m.box(10478, 10486, -6907, -6893, g + 4.6, g + 6.4, "louvre", "gravel")
    m.solid(ring, g - 0.6, g + 5.5)
    # Wildlife Explorers Basecamp (2022): a white ring of a building, and bubbles of clear film.
    x, y = 10611, -6945
    g = city.ground(x, y)
    m.clear += [circle(26, 24, x, y), city.outline(10611, -6962)]
    m.prism(circle(25, 40, x, y, 98, 442), g - 0.6, g + 5.6, "campuswall", "whiteroof", holes=[circle(13.5, 28, x, y)], foot=g)
    m.prism(circle(25.8, 40, x, y, 98, 442), g + 5.6, g + 6.4, "pale", "whiteroof", "pale", holes=[circle(12.8, 28, x, y)])
    m.prism(circle(9.5, 28, x, y), g, g + 6.8, "sandwall", "whiteroof", foot=g)
    m.solid(circle(25, 16, x, y), g, g + 6.4)
    for x, y, r in ((10506, -6927, 9.5), (10518, -6917, 9), (10526, -6943, 8), (10529, -6957, 10.5)):
        g = city.ground(x, y)
        m.clear.append(circle(r, 12, x, y))
        m.lathe([(r, g - 0.5), (r, g + 3.6)], "greenglass", 28, x, y, foot=g)
        for k, f in enumerate((1.0, 0.66, 0.33)):
            m.lathe([(r * f + 0.2, g + 3.6 + 1.7 * k), (r * f * 0.9, g + 4.7 + 1.7 * k), (r * f * 0.66 + 0.1, g + 5.3 + 1.7 * k)], "railglass", 28, x, y)
        m.dome(r * 0.24, 0.8, g + 8.6, "railglass", 14, x, y, 3)
        m.solid(circle(r, 10, x, y), g, g + 7)
    # The Wegeforth Bowl under its white wings.
    x, y = 10477, -6972
    g = city.ground(x, y)
    m.clear += [circle(38, 20, x, y + 12), city.outline(10475, -6975)]
    rides.bowl(m, x, y - 2, g, 13, 31, 20, 160, 14, "teak")
    for a in np.linspace(28, 152, 6):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        q = [(x + 10 * c, y + 10 * s, g + 7), (x + 34 * c + 7 * s, y + 34 * s - 7 * c, g + 10.5), (x + 36 * c, y + 36 * s, g + 15), (x + 34 * c - 7 * s, y + 34 * s + 7 * c, g + 10.5)]
        m.faces([q, q[::-1]], "sail", smooth=False)
        m.tube([(x + 36 * c, y + 36 * s, g - 1), (x + 36 * c, y + 36 * s, g + 15)], 0.2, "white", 6)
    block(m, city, 10475, -6985, "campuswall", "photo", 5.5, plant=False, entry=0)
    # Rex's Roar: a bronze lion in mid leap, eight metres high, at the front.
    x, y = 10572, -6777
    g = city.ground(x, y)
    with m.at(x, y, g, -60):
        m.prism(circle(3.0, 12), -0.4, 0.8, "rock", "rock")
        m.tube([(-3.6, 0, 1.0), (-2.6, 0, 2.6), (0.2, 0, 4.6), (2.2, 0, 6.2)], [0.5, 1.0, 1.15, 1.0], "bronze", 9)
        m.dome(1.7, 1.7, 6.4, "bronze", 10, 2.5, 0, 3)
        m.lathe([(0.6, 5.0), (1.7, 6.4)], "bronze", 10, 2.5, 0)
        m.tube([(3.2, 0, 7.0), (4.4, 0, 7.0)], [0.9, 0.55], "bronze", 8, True)
        for f in (-0.7, 0.7):
            m.tube([(2.0, f, 5.6), (3.8, f, 4.6), (4.9, f, 5.2)], [0.5, 0.36, 0.3], "bronze", 6)
            m.tube([(-2.8, f, 2.6), (-2.2, f, 1.4), (-2.6, f, 0.8)], [0.6, 0.35, 0.3], "bronze", 6)
        m.tube([(-3.5, 0, 1.4), (-4.8, 0, 2.6), (-5.0, 0, 4.0)], [0.2, 0.14, 0.24], "bronze", 5)
    for spots, kind in (([(10505 + 5 * i, -6862 - 5.5 * j) for i in range(4) for j in range(4)], "umbrellared"), ([(10552 + 6 * i + 2.5 * j, -6858 - 5 * j - 1.2 * i) for i in range(6) for j in range(6)], "umbrella"), ([(10565 + 5.4 * i, -6932 - 5.4 * j) for i in range(4) for j in range(4)], "umbrellared")):
        about(m, city, kind, spots)
    for x, y, high in ((10520, -6790, 5.5), (10530, -6852, 7.0), (10600, -6892, 6.0), (10554, -6930, 4.2)):
        block(m, city, x, y, "campuswall", "photo", high)
    yield m
    yield from skyfari(city)

    m = Model("San Diego Zoo aviaries", near=1900)
    for x, y, high, peaks in ((10340, -6758, 12, ((10336, -6742, 17), (10344, -6774, 17))), (10347, -6795, 9, ((10347, -6796, 13),)), (10357, -6877, 12, ((10360, -6864, 17), (10354, -6890, 17)))):
        ring = ccw(city.outline(x, y, 0.6))
        m.clear.append(ring)
        g = min(city.ground(*p) for p in ring)
        netting(m, ring, g, high, peaks)
        m.solid(ring, g, g + high)
    for x, y, high in ((10340, -6833, 4.5), (10470, -6715, 7), (10511, -6680, 7.5), (10450, -6513, 7), (10477, -6545, 4.5), (10260, -6660, 6.5), (10236, -6630, 7), (10225, -6782, 7), (10262, -6786, 6), (10264, -6715, 6), (10265, -6745, 5), (10310, -6552, 5), (10407, -6489, 6), (10140, -6540, 8)):
        block(m, city, x, y, "campuswall" if y < -6600 else "sandwall", "photo", high)
    about(m, city, "umbrellared", [(10275 + 4.6 * i, -6712 - 4.6 * j) for i in range(3) for j in range(4)] + [(10252 + 4 * i, -6742 - 5 * j) for i in range(2) for j in range(3)])
    about(m, city, "folk2", ((10280, -6725), (10245, -6745), (10250, -6690), (10300, -6540), (10390, -6550), (10440, -6530)))
    # The Conrad Prebys Africa Rocks (2017): the round aviary of mesh on a frame like a net bag.
    x, y = 10321, -6497
    g = city.ground(x, y)
    for turn in np.arange(0, 180, 30):
        arc = [(x + 20 * math.cos(t) * math.cos(math.radians(turn)), y + 16 * math.cos(t) * math.sin(math.radians(turn)), g + 15 * math.sin(t)) for t in np.linspace(0, math.pi, 13)]
        m.tube(arc, 0.16, "steel", 5)
    t = np.linspace(0, math.pi / 2, 5)
    m.loft([np.column_stack([circle(20 * math.cos(a), 24, x, y, ry=16 * math.cos(a) + 1e-3), np.full(24, g + 15 * math.sin(a))]) for a in t], "net")
    m.solid(circle(16, 10, x, y), g, g + 10)
    # The footbridge over the canyon from the Treetops to the panda country.
    p, q = np.array([10182.0, -6752.0]), np.array([10272.0, -6832.0])
    zp, zq = city.ground(*p) + 0.4, city.ground(*q) + 0.4
    m.beam((*p, zp), (*q, zq), 3.4, 0.5, "concrete")
    n = np.array([(q - p)[1], -(q - p)[0]]) / np.linalg.norm(q - p) * 1.6
    for f in (-1, 1):
        m.rail([(*(p + n * f), zp + 0.25), (*(q + n * f), zq + 0.25)], 1.1, "steel", 3, 3)
    for t in (0.25, 0.5, 0.75):
        c = p + (q - p) * t
        m.tube([(*c, city.ground(*c) - 1), (*c, zp + (zq - zp) * t - 0.2)], 0.5, "concrete", 8)
    yield m

    m = Model("San Diego Zoo Elephant Odyssey", near=1500)
    rides.graze(m, city, "elephant", 10168, -6480, (9, 25), 3)
    rides.graze(m, city, "elephant", 10168, -6590, (9, 22), 3)
    rides.graze(m, city, "giraffe", 10380, -6612, (16, 8), 4)
    rides.graze(m, city, "zebra", 10040, -6940, (14, 9), 4)
    rides.graze(m, city, "antelope", 10045, -6912, (18, 10), 6)
    rides.graze(m, city, "antelope", 10255, -6389, (12, 8), 3)
    rides.graze(m, city, "rhino", 10360, -6500, (7, 7), 1)
    m.place(m.part("flamingos", rides.flamingos), 10461, -6798, city.ground(10461, -6798))
    m.place(m.part("flamingos", rides.flamingos), 10326, -6635, city.ground(10326, -6635))
    g = city.ground(10172, -6660)
    pool(m, [(10158, -6650), (10172, -6657), (10186, -6666), (10184, -6678), (10172, -6680), (10162, -6668)], g - 0.6, "rock", "pond")
    m.part("bus", rides.bus)
    for x, y, t in ((10155, -6718, -75), (10052, -6840, 100), (10500, -6760, 95)):
        m.place("bus", x, y, city.ground(x, y), t)
    for x, y, h in ((10168, -6455, 5), (10166, -6500, 5), (10166, -6560, 5), (10168, -6612, 5)):  # the feeding trees of steel
        g = city.ground(x, y)
        m.tube([(x, y, g - 0.4), (x, y, g + h)], [0.5, 0.35], "redwood", 7)
        for a in range(0, 360, 60):
            c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
            m.tube([(x, y, g + h * 0.86), (x + 2.6 * c, y + 2.6 * s, g + h + 0.8)], 0.12, "redwood", 4)
            q = [(x + 0.4 * c, y + 0.4 * s, g + h + 0.2), (x + 3.6 * c - 1.6 * s, y + 3.6 * s + 1.6 * c, g + h + 0.7), (x + 3.6 * c + 1.6 * s, y + 3.6 * s - 1.6 * c, g + h + 0.7)]
            m.triangles([q, q[::-1]], "sail")
    yield m


def skyfari(city):
    """The zoo's aerial tram: two stations 457 m apart, four towers, and tubs of four colours on two ropes."""
    east, west = np.array([10466.0, -6838.0]), np.array([10024.0, -6786.0])
    way = (west - east) / np.linalg.norm(west - east)
    turn = math.degrees(math.atan2(way[1], way[0]))
    m = Model("Skyfari", near=2600)
    stops = [east + way * d for d in (8, 95, 200, 300, 392, 440)]
    over = lambda p: max([city.ground(*p) + 24] + [city.top(p[0] + u, p[1] + v, 3) or 0 for u in (-12, 0, 12) for v in (-12, 0, 12)]) + 7  # clear of the trees
    highs = [city.ground(*east) + 6.5, *(over(p) for p in stops[1:-1]), city.ground(*west) + 6.5]
    highs[2], highs[3] = [max(highs[1:5]) + 3] * 2
    for p, z in zip(stops[1:-1], highs[1:-1]):
        g = city.ground(*p)
        rides.pylon(m, *p, g, z - g - 0.7, turn)
        m.solid(circle(1.4, 6, *p), g, z)
    side = np.array([-way[1], way[0]]) * 2.2
    paints = ("legored", "southwest", "legoyellow", "signgreen")
    for p in paints:
        m.part("tub " + p, rides.gondola(p))
    k = 0
    for f in (-1, 1):
        rope = cable(m, [p + side * f for p in stops], highs, "iron", 0.012, 0.04)
        far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rope, axis=0), axis=1))])
        for d in np.arange(14 + 9 * f, far[-1] - 8, 27):
            m.place("tub " + paints[k % 4], *(float(np.interp(d, far, rope[:, i])) for i in range(3)), turn)
            k += 1
    for p, x, y in ((stops[0], 10466, -6838), (stops[-1], 10030, -6787)):
        ring = ccw(city.outline(x, y, 0.8))
        m.clear.append(ring)
        g = min(city.ground(*q) for q in ring)
        c, a, long, wide = box_of(ring)
        with m.at(*c, g, a):
            for u in (-1, 1):
                for v in (-1, 1):
                    m.box(u * (long / 2 - 0.6) - 0.3, u * (long / 2 - 0.6) + 0.3, v * (wide / 2 - 0.6) - 0.3, v * (wide / 2 - 0.6) + 0.3, -0.5, 8.6, "redwood")
            m.box(-long / 2, long / 2, -wide / 2, wide / 2, 1.2, 1.6, "wood")
            m.box(-long * 0.3, long * 0.1, -wide * 0.2, wide * 0.2, 1.6, 4.2, "campuswall")
            m.hip(-long / 2, long / 2, -wide / 2, wide / 2, 8.6, 3.4, "shingle", 1.2)
            m.solid(rect(-long / 2, long / 2, -wide / 2, wide / 2), -0.5, 11)
        m.lathe([(2.2, highs[0 if x > 10200 else -1] - 0.3), (2.4, highs[0 if x > 10200 else -1]), (2.2, highs[0 if x > 10200 else -1] + 0.3)], "steel", 20, *p)
    yield m


# SeaWorld's steel coasters, from the photo: x, y, metres over the ground.
EMPEROR = [(3702, -3630, 2.5), (3668, -3630, 2.5), (3648, -3629, 3), (3637, -3620, 5), (3643, -3609, 9), (3662, -3603, 20), (3686, -3597, 34), (3706, -3592, 45), (3716, -3586, 46.6), (3714, -3578, 46.4), (3706, -3575.5, 45.5), (3700.5, -3575.4, 38), (3699, -3575.6, 20),
           (3695, -3576.5, 5), (3684, -3579, 2.5), (3664, -3581, 3), (3650, -3581, 11), (3643, -3578, 24), (3649, -3572, 34), (3661, -3565, 34), (3674, -3556, 22), (3688, -3551, 11), (3704, -3553, 9), (3716, -3563, 14), (3716, -3577, 17), (3706, -3587, 12), (3692, -3596, 6), (3668, -3600, 7), (3652, -3595, 9),
           (3650, -3588, 8), (3664, -3590, 5), (3690, -3604, 4), (3720, -3606, 6), (3746, -3605, 5), (3757, -3615, 5), (3750, -3628, 4), (3728, -3630, 3)]
EEL = [(3503, -3560, 3), (3511, -3528, 2.4), (3516.5, -3505, 4), (3519, -3496, 15), (3519.5, -3494.5, 30), (3517.5, -3499, 42), (3514, -3512, 45.7), (3510.5, -3528, 42), (3507.5, -3543, 32), (3505, -3554, 18), (3502, -3563, 10), (3496, -3568, 14), (3491, -3562, 25), (3493, -3551, 30), (3500, -3546, 22), (3505, -3553, 8)]
RESCUE = [(3676, -3466, 2), (3702, -3466, 2), (3722, -3453, 4), (3742, -3446, 6), (3764, -3447, 4), (3784, -3451, 7), (3793, -3462, 5), (3786, -3474, 4), (3768, -3470, 8), (3750, -3460, 5), (3732, -3462, 4), (3720, -3474, 5), (3730, -3486, 7), (3750, -3480, 4), (3772, -3484, 6), (3790, -3488, 5), (3784, -3498, 4), (3762, -3496, 7), (3738, -3498, 5), (3712, -3490, 4), (3702, -3476, 2.5), (3676, -3476, 2)]
ATLANTIS = [(3512, -3634, 24), (3530, -3626, 16), (3556, -3614, 11), (3582, -3603, 8), (3604, -3592, 6.5), (3618, -3590, 5.5), (3621, -3598, 4.5), (3606, -3612, 4), (3586, -3630, 3.5), (3562, -3648, 3), (3540, -3652, 4), (3526, -3640, 5), (3512, -3624, 4), (3500, -3630, 3), (3484, -3632, 3), (3478, -3646, 3.5), (3488, -3658, 4), (3502, -3652, 6), (3504, -3640, 10)]


def seaworld(city):
    """SeaWorld San Diego (1964): stadiums round their pools, the coasters, Journey to Atlantis and the domes."""
    m = Model("SeaWorld Orca Stadium", near=2200)
    x, y = 3093, -3521
    g = city.ground(3020, -3540)
    m.clear += [circle(66, 30, x, y)]
    m.flat(circle(62, 40, x, y), g + 0.15, "stone")
    rides.bowl(m, x, y, g + 0.2, 30, 60, 128, 318, 22, "seatgrey", 0.48, "whiteroof", (34, 64, 12, 16), aisles=9)
    t = np.radians(np.linspace(140, 306, 20))
    crescent = np.column_stack([x + 28.5 * np.cos(t), y + 28.5 * np.sin(t)])
    pool(m, crescent, g + 1.2, "pale", "pool", 1.0)
    for ring, water in (([(3096, -3516), (3122, -3541), (3148, -3506), (3128, -3489), (3118, -3497)], "pool"), ([(3079, -3503), (3098, -3480), (3112, -3478), (3120, -3490), (3096, -3513)], "water"),
                        ([(3148, -3506), (3160, -3504), (3170, -3518), (3171, -3534), (3162, -3543), (3146, -3543)], "water")):
        pool(m, ccw(np.array(ring, float)), g + 1.0, "pale", water, 1.2)
    with m.at(3099, -3506, g + 1.2, -47):  # the stage and the great screen behind it
        m.box(-26, 24, -2.4, 2.4, 0, 1.6, "seatgrey", "concrete")
        for u in (-17, 17):
            m.tube([(u, 1.5, 0), (u, 1.5, 15)], 0.5, "steel", 8)
        m.box(-19, 19, 1.0, 2.0, 5, 15, "dark")
        m.faces([[(18, 0.95, 5.6), (-18, 0.95, 5.6), (-18, 0.95, 14.4), (18, 0.95, 14.4)][::-1]], "screen")
    for x0, y0 in ((3085, -3478), (3140, -3530), (3155, -3548)):
        block(m, city, x0, y0, "campuswall", "whiteroof", 5.5, entry=0)
    about(m, city, "folk3", ((3010, -3480), (3022, -3500), (3000, -3470), (3170, -3480)))
    m.solid(circle(30, 16, x, y), g, g + 1.5)
    yield m

    m = Model("SeaWorld Dolphin Stadium", near=2000)
    x, y = 3361, -3388
    g = city.ground(x, y)
    m.clear += [circle(58, 24, x, y)]
    rides.bowl(m, x, y, g, 27, 55, 38, 148, 18, "tealseat", 0.46, "whiteroof", (31, 58, 11, 15), aisles=5)
    t = np.radians(np.linspace(10, 170, 18))
    pool(m, np.concatenate([np.column_stack([x + 25 * np.cos(t), y + 25 * np.sin(t)]), [(x - 16, y - 8), (x - 4, y - 12), (x + 12, y - 12), (x + 24, y - 4)]]), g + 1.0, "southwest", "pool", 1.0)
    pool(m, circle(11, 20, 3376, -3402), g + 1.0, "pale", "water")
    pool(m, [(3369, -3416), (3381, -3418), (3374, -3430)], g + 1.0, "pale", "pool")
    m.beam((x - 22, y + 26, g + 12), (x + 24, y + 22, g + 12), 0.8, 0.8, "bluesail")
    for f in (-1, 1):
        m.tube([(x + 23 * f, y + 24 - 2 * f, g), (x + 23 * f, y + 24 - 2 * f, g + 12)], 0.35, "bridgeblue", 7)
        m.tube([(x + 6 * f, y - 10, g), (x + 6 * f, y - 10, g + 14)], 0.3, "bridgeblue", 7)
    m.box(x - 9, x + 9, y - 11.5, y - 10.5, g + 7, g + 13, "dark")
    m.faces([[(x + 8.6, y - 10.4, g + 7.4), (x - 8.6, y - 10.4, g + 7.4), (x - 8.6, y - 10.4, g + 12.6), (x + 8.6, y - 10.4, g + 12.6)]], "screen")
    for x0, y0, wall, roof in ((3348, -3412, "adobe", "photo"), (3396, -3411, "campuswall", "photo"), (3410, -3405, "campuswall", "photo")):
        block(m, city, x0, y0, wall, roof, 5)
    # The sea lions' theatre north of it, and the red tent beside.
    x, y = 3272, -3278
    g = city.ground(x, y)
    m.clear.append(circle(34, 16, x, y))
    rides.bowl(m, x, y, g, 12, 32, 205, 335, 13, "bridgeblue", 0.45, "whiteroof", (18, 34, 9, 11.5))
    pool(m, [(3259, -3279), (3271, -3284), (3284, -3279), (3280, -3270), (3264, -3270)], g + 0.6, "rock", "pool")
    block(m, city, 3270, -3243, "sandwall", "photo", 6)
    rides.spread(m, 3276, -3352, city.ground(3276, -3352), 14, 5, 8, "flag", 6)
    rides.spread(m, 3166, -3371, city.ground(3166, -3371), 13, 5, 7, "sail", 8)
    rides.spread(m, 3029, -3350, city.ground(3029, -3350), 13, 5, 6, "yellowsail", 5)
    about(m, city, "umbrellared", [(3303 + 5 * i, -3432 - 5 * j) for i in range(3) for j in range(5)] + [(3326 + 5 * i, -3428 - 5 * j) for i in range(4) for j in range(2)])
    about(m, city, "folk3", ((3310, -3400), (3420, -3440), (3300, -3340), (3330, -3300), (3240, -3380), (3250, -3500), (3230, -3530), (3270, -3560), (3310, -3570)))
    yield m

    m = Model("SeaWorld Bayside Amphitheater", near=1800)
    x, y, g = 3046, -3233, city.ground(3010, -3300)
    m.clear += [ccw(city.outline(3000, -3290))]
    rides.bowl(m, x, y, g - 1.5, 52, 74, 198, 302, 12, "seatgrey", 0.5, "whiteroof", (54, 76, 9, 12), aisles=6)
    island = [(3012, -3224), (3018, -3215), (3030, -3211), (3042, -3214), (3049, -3222), (3044, -3232), (3034, -3236), (3020, -3232)]
    m.prism(island, -1.5, 1.6, "rock", "sand")
    m.box(3024, 3036, -3220, -3214, 1.6, 6.0, "white", "clay")
    m.box(3024, 3036, -3257, -3248, 0.4, 1.4, "wood")
    for x0 in (3025, 3035):
        for y0 in (-3256, -3249):
            m.box(x0 - 0.2, x0 + 0.2, y0 - 0.2, y0 + 0.2, -3, 7, "navy")
    # Skytower's neighbours: the big halls, with the photo's own roofs, and the round white pavilion.
    for x0, y0, high in ((3110, -3390, 7), (3232, -3325, 8), (3208, -3308, 7), (3226, -3215, 7), (3180, -3362, 5)):
        block(m, city, x0, y0, "campuswall", "photo", high)
    about(m, city, "umbrella", [(3010 + 7.5 * i + 5 * j, -3468 + 8 * i - 6.6 * j) for i in range(7) for j in range(4)])
    yield m

    m = Model("SeaWorld east halls", near=2000)
    x, y = 3531, -3360
    g = city.ground(x, y)
    m.clear.append(circle(22, 16, x, y))
    m.lathe([(19, g), (19, g + 4.4)], "clearglass", 32, x, y, foot=g)
    rides.spread(m, x, y, g, 20.5, 5.4, 6.5, "sail", 12, dip=0.94)
    m.solid(circle(19, 14, x, y), g, g + 8)
    for x0, y0, high, wall in ((3610, -3350, 9, "greytower"), (3632, -3450, 9, "bridgeblue"), (3615, -3505, 8, "greytower"), (3400, -3570, 8, "campuswall"), (3467, -3558, 7, "campuswall"), (3440, -3455, 6, "greytower"), (3390, -3260, 6, "campuswall"), (3460, -3405, 5.5, "campuswall")):
        block(m, city, x0, y0, wall, "photo", high)
    # The Pets Rule theatre, open to the sky in the middle.
    x, y = 3524, -3444
    g = city.ground(x, y)
    m.clear += [circle(40, 16, x, y)]
    rides.bowl(m, x, y + 2, g, 15, 34, 190, 350, 12, "court", 0.45, "whiteroof", (19, 37, 9.5, 12))
    m.box(3508, 3540, -3432, -3420, g, g + 8.5, "sandwall", "gravel")
    m.box(3506, 3542, -3446, -3432, g, g + 1.1, "wood")
    yield m

    m = Model("Emperor", near=3500)
    m.clear += [rect(3632, 3762, -3634, -3546)]
    q = rides.coaster(m, city, EMPEROR, "tealtail", "black", "tealtail", ground=5.6)
    rides.cars(m, q, 0.03, 3, "jetwhite")
    g = city.ground(3680, -3632)
    m.box(3662, 3706, -3637, -3624, g, g + 1.6, "concrete", "wood")
    for x0 in range(3664, 3707, 8):
        for y0 in (-3636, -3625):
            m.box(x0 - 0.2, x0 + 0.2, y0 - 0.2, y0 + 0.2, g, g + 6, "dark")
    m.gable(3661, 3707, -3637, -3624, g + 6, 1.8, "tealseat", "tealseat", 0.8)
    m.solid(rect(3661, 3707, -3637, -3624), g, g + 7)
    m.solid(rect(3695, 3718, -3598, -3570), g, g + 46)
    with m.detail(1):
        for a, b in (((3630, -3640), (3764, -3640)), ((3764, -3640), (3764, -3548))):
            m.wall(a, b, g, g + 2.4, "dark")
    words(m, "EMPEROR", (3684, -3637.9, g + 6.0), -90, 1.6, "white")
    yield m

    m = Model("Electric Eel", near=3500)
    m.clear += [rect(3488, 3526, -3572, -3490), city.outline(3506, -3535)]
    q = rides.coaster(m, city, EEL, "purple", "purple", "copper", stand=5, inside=((0.24, 0.5),))
    rides.cars(m, q, 0.1, 5, "legoyellow")
    g = city.ground(3506, -3535)
    for x0, y0, h in ((3521.5, -3501, 44), (3510, -3535, 37), (3496, -3553, 28)):  # the lattice masts that hold up the top
        for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            m.tube([(x0 + 3.0 * i, y0 + 3.0 * j, g), (x0 + 0.7 * i, y0 + 0.7 * j, g + h)], 0.2, "copper", 5)
            for h0, h1 in zip(np.linspace(0, h, 7), np.linspace(0, h, 7)[1:]):
                w = lambda v: 3.0 - 2.3 * v / h
                m.beam((x0 + i * w(h0), y0 + j * w(h0), g + h0), (x0 - j * w(h1), y0 + i * w(h1), g + h1), 0.1, 0.1, "copper")
        m.solid(rect(x0 - 2, x0 + 2, y0 - 2, y0 + 2), g, g + h)
    m.box(3499, 3509, -3550, -3522, g, g + 1.4, "concrete", "wood")
    with m.at(3504, -3536, g, 76):
        for u in (-12, 0, 12):
            for v in (-4.6, 4.6):
                m.box(u - 0.2, u + 0.2, v - 0.2, v + 0.2, 0, 5.4, "dark")
        m.gable(-14, 14, -5, 5, 5.4, 1.4, "bluesail", "southwest", 0.6)
    yield m

    m = Model("Journey to Atlantis", near=3000)
    g = city.ground(3506, -3626)
    m.clear += [city.outline(3507, -3630, 0.4), circle(12, 10, 3505, -3630), rect(3493, 3524, -3648, -3604), rect(3496, 3552, -3612, -3536)]
    pool(m, [(3545, -3538), (3553, -3548), (3549, -3580), (3546, -3598), (3530, -3608), (3513, -3606), (3510, -3592), (3527, -3574), (3535, -3552)], city.ground(3530, -3580) + 0.1, "rock", "pool", 1.4)
    for x0, y0, r, h in ((3505, -3630, 7.5, 21), (3500, -3616, 4.0, 13), (3512, -3614, 3.4, 10), (3514, -3640, 3.4, 12)):
        m.prism(circle(r, 12, x0, y0), g - 0.5, g + h, "missionwall", foot=g)
        cornice(m, circle(r, 12, x0, y0), g + h - 0.8, 0.5, 0.9, "white")
        with m.detail(1):
            for a in range(0, 360, 45):
                m.lathe([(0.3, g + h * 0.45), (0.26, g + h - 0.8)], "white", 6, x0 + (r + 0.35) * math.cos(math.radians(a)), y0 + (r + 0.35) * math.sin(math.radians(a)))
        m.dome(r * 0.96, r * 0.9, g + h, "domeblue", 20, x0, y0)
        m.lathe([(0.3, g + h + r * 0.88), (0.5, g + h + r), (0.03, g + h + r + 1.8)], "goldtile", 6, x0, y0)
        m.solid(circle(r, 10, x0, y0), g, g + h + r * 0.6)
    rides.coaster(m, city, ATLANTIS, "pale", "seatgrey", "steel", stand=5, gauge=0.8)
    m.beam((3512, -3628, g + 19), (3530, -3590, g + 1), 4.2, 0.8, "white")  # the splash
    m.beam((3512, -3628, g + 19.6), (3530, -3590, g + 1.6), 3.0, 0.6, "pool")
    block(m, city, 3548, -3638, "greytower", "photo", 6)
    block(m, city, 3560, -3597, "adobe", "photo", 6)
    yield m

    m = Model("Arctic Rescue", near=2200)
    g = city.ground(3750, -3470)
    yard = ccw(np.array([(3712, -3436), (3778, -3436), (3801, -3452), (3801, -3504), (3727, -3504), (3706, -3482), (3700, -3462)], float))
    m.flat(yard, g + 0.12, "dark")
    rng = np.random.default_rng(6)
    for x0, y0, r, h in ((3728, -3450, 9, 3.4), (3752, -3452, 7, 2.6), (3776, -3449, 11, 4.0), (3745, -3470, 9, 3.4), (3724, -3472, 8, 3.0), (3790, -3473, 7, 3.0), (3742, -3488, 10, 3.6), (3768, -3489, 8, 3.0), (3788, -3496, 6, 2.2)):
        n = 11
        lump = lambda f: np.column_stack([circle(r * f, n, x0, y0, ry=r * f * 0.62) + rng.uniform(-0.6, 0.6, (n, 2)), np.zeros(n)])
        m.loft([lump(1) + (0, 0, g), lump(0.82) + (0, 0, g + h * 0.55), lump(0.4) + (0, 0, g + h), lump(0.02) + (0, 0, g + h * 1.05)], "jetwhite")
    q = rides.coaster(m, city, RESCUE, "southwest", "jetwhite", "jetwhite", stand=5)
    rides.cars(m, q, 0.3, 8, "legored")
    m.box(3753, 3772, -3472, -3466, g, g + 3.4, "tealseat", "tealseat")
    m.solid(yard, g, g + 1)
    yield m


def san_diego(city):
    yield from zoo(city)
    yield from seaworld(city)
