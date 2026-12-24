"""Camp Pendleton as the 2024 aerial photo shows it: the helicopters' and tiltrotors' flight line at Munn Field, the hovercraft on their
pad beside the freeway, and the Marines' boat basin and vehicle parks at Del Mar. All in the north county area's own metres."""
import math

import numpy as np

from . import flattops, yard
from .kit import Model, circle
from .miramar import block, gearline, ramps

# What stands where at Munn Field: (east, north, heading in degrees from east), fitted to its picture in the photo.
RAMP = {
    "viper": [(-8892.3, 12507.4, 213), (-8763.8, 12622.8, 225), (-8725.6, 12662.0, 225), (-8672.5, 12685.6, 225), (-8639.9, 12655.6, 225), (-8662.4, 12600.9, 225),
        (-8611.9, 12779.7, 225), (-8603.2, 12693.3, 228), (-8581.1, 12748.1, 225), (-8322.6, 13108.0, 225), (-8360.8, 13068.7, 228), (-8243.8, 13032.0, 225),
        (-8314.4, 13022.6, 225), (-8267.2, 12977.0, 225), (-8305.1, 12938.5, 225), (-8387.7, 12946.7, 228), (-8357.1, 12916.6, 222), (-8381.8, 12859.0, 225),
        (-8536.2, 12857.6, 225), (-8489.2, 12811.7, 225), (-8457.7, 12781.2, 222), (-8527.4, 12772.2, 228), (-8565.1, 12733.6, 225), (-8206.0, 13070.5, 225),
        (-7801.4, 13550.3, 225), (-7754.3, 13504.1, 225), (-7839.7, 13510.2, 225), (-7793.0, 13464.7, 225), (-7760.9, 13434.6, 225), (-7861.7, 13456.4, 225),
        (-7830.5, 13425.6, 225), (-7722.9, 13473.7, 225)],
    "venom": [(-8886.5, 12494.4, 210), (-8923.5, 12472.4, 210), (-8748.1, 12607.8, 222), (-8709.6, 12647.0, 222), (-8687.2, 12701.3, 228), (-8655.3, 12671.5, 222),
        (-8624.8, 12640.3, 222), (-8609.5, 12624.0, 228), (-8628.1, 12794.4, 231), (-8634.3, 12724.7, 228), (-8617.7, 12709.7, 228), (-8586.8, 12678.9, 228),
        (-8573.8, 12818.8, 222), (-8571.1, 12663.4, 228), (-8268.8, 13132.2, 228), (-8237.7, 13101.0, 228), (-8276.0, 13061.4, 222), (-8229.4, 13016.2, 222),
        (-8297.8, 13007.8, 228), (-8281.3, 12994.0, 222), (-8320.5, 12952.5, 228), (-8351.8, 12983.3, 228), (-8405.3, 12959.9, 228), (-8374.2, 12930.4, 228),
        (-8342.6, 12899.6, 225), (-8397.2, 12874.3, 222), (-8269.5, 12922.0, 160), (-8521.7, 12841.2, 225), (-8503.9, 12827.2, 228), (-8573.9, 12818.7, 222),
        (-8441.3, 12765.9, 228), (-8426.3, 12750.2, 222), (-8510.5, 12758.1, 222), (-8479.4, 12727.1, 231), (-8549.0, 12718.5, 228), (-8190.8, 13055.0, 222),
        (-7785.2, 13535.6, 228), (-7769.7, 13519.9, 222), (-7854.8, 13526.2, 228), (-7823.1, 13495.8, 231), (-7808.2, 13480.3, 225), (-7776.4, 13450.2, 222),
        (-7892.6, 13486.5, 228), (-7877.8, 13471.6, 222), (-7845.7, 13441.9, 222), (-7814.2, 13410.7, 222), (-7799.0, 13395.7, 222)],
    "osprey": [(-8121.5, 13301.6, 228), (-8093.4, 13274.5, 228), (-8065.5, 13247.5, 228), (-8037.3, 13221.5, 228), (-8167.8, 13254.6, 228), (-8141.1, 13226.0, 228),
        (-8113.6, 13198.2, 228), (-8086.9, 13171.2, 228), (-7941.0, 13320.8, 228)],
    "osprey spread": [(-7873.2, 13239.4, 225)],
}

# The hangars: a point in each, a point in front of its doors, its height, and how it is built.
HANGARS = [
    ((-8780, 12490), (-8800, 12600), 12.5, dict(opened=(0.4,))), ((-8610, 12525), (-8680, 12620), 13.0, dict(stripe="gold", text="2", opened=(0.3, 0.7))), ((-8275, 12870), (-8340, 12940), 13.0, dict(stripe="red", text="3", opened=(0.45,))),
    ((-7985, 13160), (-8060, 13240), 15.0, dict(stripe="navyblue", text="4", back=11.0, opened=(0.12, 0.36, 0.6, 0.84))), ((-7790, 13320), (-7880, 13400), 15.0, dict(stripe="red", text="5", back=10.0, opened=(0.2, 0.5, 0.8))),
    ((-8090, 13050), (-8140, 13090), 9.0, dict(opened=(0.5,))),
]
OFFICES = [((-8840, 12400), 9.0), ((-8755, 12450), 7.5), ((-8720, 12460), 6.5), ((-7630, 13475), 7.0), ((-7612, 13550), 7.0), ((-9063, 12334), 6.0)]
# The hovercraft on their pad, and the four halls they are mended in.
CRAFT = [(-16121, 8534), (-16094, 8526), (-16068, 8519), (-16041.5, 8511.5), (-16017, 8505), (-15990, 8495), (-16111.5, 8447.5), (-16038.5, 8428), (-15921, 8474), (-15892.5, 8468.5), (-15842.5, 8450), (-15817, 8444.5), (-15791, 8436.5),
         (-15890, 8384), (-15864, 8376), (-15839.5, 8369), (-15817, 8364), (-15890.5, 8293.5)]
HALLS = [(-16020, 8620), (-15960, 8602), (-15897, 8585), (-15837, 8566)]
SHOPS = [((-15770, 8552), 9.0), ((-16150, 8665), 11.0), ((-16100, 8650), 10.0), ((-15900, 8650), 9.0)]


def munn(city):
    """Marine Corps Air Station Camp Pendleton."""
    yield from ramps(city, "Camp Pendleton", RAMP)
    for k, (at, front, high, how) in enumerate(HANGARS):
        m = Model(f"Camp Pendleton hangar {k + 1}", near=2400)
        ring = city.outline(*at, 1.5)
        yard.hangar(m, city, ring, front, high, **how)
        (x, y), turn, long, _ = yard.frame(ring, front)
        u = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
        n = np.array([u[1], -u[0]])
        gearline(m, city, np.array([x, y]) + n * 9, np.array([x, y]) + u * long + n * 9, max(3, int(long / 13)), 20 + k, turn=turn)
        yield m
    groups = {}
    for (x, y), high in OFFICES:
        groups.setdefault(x // 400, []).append((x, y, high))
    for k, group in enumerate(groups.values()):
        m = Model(f"Camp Pendleton workshops {k + 1}", near=1800)
        for spot in group:
            block(m, city, *spot)
        yield m
    m = Model("Camp Pendleton control tower", clear=[circle(6, 12, -8105.5, 13083)], near=4000)
    yard.tower(m, city, -8105.5, 13083, 27, 3.8, "stucco2", 8, 22.5, 1.55)
    yield m
    for k, part in enumerate(([(-8920, 12440), (-8830, 12530), (-8690, 12560), (-8560, 12590)], [(-8420, 12740), (-8330, 12850), (-8225, 12935)], [(-8110, 13110), (-8000, 13200), (-7905, 13265)], [(-7850, 13290), (-7760, 13385), (-7690, 13440), (-7650, 13560)])):
        m = Model(f"Camp Pendleton floodlights {k + 1}", near=1500)
        yard.masts(m, city, part, 22.0)
        yield m
    m = Model("Camp Pendleton windsock", near=700)
    yard.windsock(m, city, -8560, 13010)
    yield m


def hoverbase(city):
    """Assault Craft Unit 5: air-cushion landing craft in rows on the concrete, and the ramp they fly down to the surf."""
    for name, (x0, x1) in {"west": (-17000, -15960), "east": (-15960, -15000)}.items():
        m = Model(f"Hovercraft pad {name}", near=2400)
        for x, y in CRAFT:
            if x0 < x < x1:
                g = city.ground(x, y)
                m.place(m.part("hovercraft", flattops.hovercraft), x, y, g, 77)
                ring = yard.strip((x - 3, y - 12.6), (x + 3, y + 12.6), 14.0)
                m.clear.append(ring)
                m.solid(ring, g, g + 5)
                yard.put(m, city, "generator" if int(x) % 2 else "pickup", x + 12.5, y - 1, 77)
        yield m
    for k, spot in enumerate(HALLS):
        m = Model(f"Hovercraft hall {k + 1}", near=2200)
        ring = city.outline(*spot, 1.0)
        front = (spot[0] - 25, spot[1] - 90)
        yard.hangar(m, city, ring, front, 16.5, stripe="navyblue" if k % 2 else "gold", text=str(k + 1), opened=(0.3 if k % 2 else 0.6,))
        (x, y), turn, long, _ = yard.frame(ring, front)
        u = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
        n = np.array([u[1], -u[0]])
        gearline(m, city, np.array([x, y]) + n * 10, np.array([x, y]) + u * long + n * 10, 4, 60 + k, turn=turn)
        yield m
    m = Model("Hovercraft tent", near=2200)
    yard.hangar(m, city, city.outline(-16177, 8427, 1.0), (-16100, 8420), 9.0, wall="tankwhite", arch=7.5, roof="tankwhite", opened=(0.4,), leaf=5)
    yield m
    m = Model("Hovercraft workshops", near=1800)
    for (x, y), high in SHOPS:
        block(m, city, x, y, high)
    for x, y, r in ((-16095, 8748, 6.5), (-16072, 8741, 6.5), (-15991, 8689, 6), (-15976, 8685, 6)):
        m.clear.append(circle(r + 1.5, 12, x, y))
        yard.storage(m, x, y, city.ground(x, y), r, 7.5)
    yield m
    m = Model("Hovercraft lifting frame", near=1500, clear=[circle(13, 12, -16088, 8352.5)])
    for x, y in ((-16088, 8352.5), (-15839.5, 8369)):
        g = city.ground(x, y)
        with m.at(x, y, g, -13):
            for fx in (-9.5, 9.5):
                for fy in (-9, 9):
                    m.beam((fx, fy, 0), (fx, fy, 8.6), 1.0, 1.0, "boxblue")
                m.beam((fx, -9, 8.2), (fx, 9, 8.2), 0.9, 1.2, "boxblue")
            for fy in (-9, 9):
                m.beam((-9.5, fy, 8.2), (9.5, fy, 8.2), 0.9, 1.2, "boxblue")
    for k in range(9):
        yard.put(m, city, ("seventon tan", "refueller", "van")[k % 3], -16193 + 5.4 * k, 8586 - 1.3 * k, 77)
    yield m
    m = Model("Hovercraft base floodlights", near=1500)
    yard.masts(m, city, [(-16140, 8590), (-16055, 8480), (-15955, 8480), (-15960, 8330), (-15750, 8480), (-15760, 8330)], 24.0)
    yield m


def delmar(city):
    """The boat basin at Del Mar and the parks of trucks, amphibious vehicles and trailers beside it."""
    m = Model("Del Mar landing craft", "boat", near=1800)
    m.part("utility", flattops.utility)
    m.part("launch", yard.launch)
    a, b = np.array([-13086.0, 3577.0]), np.array([-13014.0, 3606.0])
    yard.deckway(m, yard.strip(a, b, 11.0), 1.7, -0.8, pile=False)
    m.wash.append(yard.strip(a + (6, 2), (-12971, 3622), 21))
    m.place("utility", -12993, 3614, 0, 22)
    m.place("utility", -12988, 3602, 0, 22)
    m.place("utility", -12756, 3431, 0, 38)
    for x, y, t in ((-12786, 3638, 150), (-12792, 3410, 40), (-12800, 3402, 40)):
        m.place("launch", x, y, 0, t)
    yield m
    m = Model("Del Mar vehicle park", near=1800)
    trucks = ["seventon", "seventon", "humvee green", "seventon", "seventon tan"]
    for a, b, n, seed in (((-13128, 4017), (-13082, 3944), 17, 1), ((-13109, 4022), (-13062, 3948), 17, 2), ((-13202, 3948), (-13170, 3896), 12, 3), ((-13245, 3895), (-13213, 3848), 11, 4), ((-13222, 3936), (-13198, 3896), 9, 5)):
        yard.rows(m, city, trucks, a, b, n, 33, skip=0.12, seed=seed, jitter=0.15)
    for a, b, n, seed in (((-13095, 3925), (-13050, 3955), 7, 6), ((-13180, 3870), (-13140, 3895), 6, 7)):
        yard.rows(m, city, ["boxgreen", "boxtan", "humvee"], a, b, n, 123, skip=0.2, seed=seed)
    yield m
    m = Model("Del Mar amphibious vehicles", near=1800)
    for a, b, n, seed, kinds in (((-12692, 3745), (-12650, 3680), 12, 11, ["amtrac"]), ((-12676, 3752), (-12634, 3690), 12, 12, ["amtrac", "amtrac", "aav"]), ((-12700, 3668), (-12665, 3612), 9, 13, ["aav", "amtrac"]), ((-12655, 3640), (-12622, 3588), 9, 14, ["seventon", "humvee green"])):
        yard.rows(m, city, kinds, a, b, n, 34, skip=0.1, seed=seed, jitter=0.2)
    yield m
    m = Model("Del Mar workshops", near=1800)
    for x, y, high in ((-13230, 4000, 8.5), (-13090, 4080, 8.5), (-12990, 4040, 7.0), (-12850, 3960, 9.0), (-13050, 4000, 7.5)):
        block(m, city, x, y, high, "depotwall")
    yield m


def everything(city):
    yield from munn(city)
    yield from hoverbase(city)
    yield from delmar(city)
