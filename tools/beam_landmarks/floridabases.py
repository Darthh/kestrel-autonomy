"""What stands about on Florida Sim's two air bases and round their runways: lamps, signs, wind socks and arresting gear, the trucks and yellow gear
of the flight lines, their crews, fuel and fences. Runways, buildings and tanks are the map's, and the aprons are the photo's of 2025. The gear is
made up. Positions are metres from the points that florida.py measures each base from."""
import math

import numpy as np

from . import airports, miramar, squadrons, yard
from .havanaport import hall, tanks
from .kit import Model, circle
from .pieces import folk
from .ships import write


def field(city, name, at, runways, hooks=False):
    """Edge lamps, approach slope lights, boards with the distance left, holding signs and wind socks. Runways: (end, other end, width)."""
    inside = lambda p: all(abs(v) < len(city.terrain) / 2 - 5 for v in p)
    for k, (a, b, wide) in enumerate(runways):
        a, b = np.array(at(*a), float), np.array(at(*b), float)
        long = np.linalg.norm(b - a)
        u = (b - a) / long
        v = np.array([-u[1], u[0]])
        turn = math.degrees(math.atan2(u[1], u[0]))
        for m in airports.runway(f"{name} runway {k + 1}", city, a, b, wide):
            if inside(m.middle()):
                yield m
        for end, (p, way, face) in enumerate(((a, u, turn), (b, -u, turn + 180))):
            side = np.array([-way[1], way[0]])
            if not inside(p):
                continue
            m = Model(f"{name} runway {k + 1}{'ab'[end]} signs", near=1800)
            for i in range(4):  # four boxes that show red or white to who comes in too low or too high
                q = p + way * 320 + side * (wide / 2 + 16 + 9 * i)
                with m.at(*q, city.ground(*q), face):
                    m.box(-0.5, 0.5, -0.6, 0.6, 0.35, 0.95, "white", "orange")
                    m.box(-0.52, -0.5, -0.45, 0.45, 0.45, 0.85, "redlamp" if i < 2 else "bulbs")
                    with m.detail(1):
                        for y in (-0.4, 0.4):
                            m.box(-0.05, 0.05, y - 0.05, y + 0.05, 0, 0.35, "orange")
            q = p + way * 420 - side * (wide / 2 + 42)
            yard.windsock(m, city, *q, 60)
            m.lathe([(9.2, city.ground(*q)), (9.2, city.ground(*q) + 0.05), (8.4, city.ground(*q) + 0.05)], "white", 24, *q)
            for left in range(1, int(long / 304.8)):  # thousands of feet to go
                q = p + way * (long - 304.8 * left) - side * (wide / 2 + 18)
                if inside(q) and np.linalg.norm(q - p) < 330 + long / 2 and left < 10:
                    with m.at(*q, city.ground(*q), face):
                        m.box(-0.12, 0.12, -0.75, 0.75, 0.35, 1.75, "black", "black")
                        with m.detail(1):
                            write(m, str(left), (-0.14, 0.3, 0.55), (0, -1, 0), (0, 0, 1), 1.0, "bulbs", 0.02)
                            for y in (-0.55, 0.55):
                                m.box(-0.05, 0.05, y - 0.05, y + 0.05, 0, 0.35, "steel")
            m_, spread = m.middle(), max(np.linalg.norm(np.array(r[4].reshape(-1, 3)[:, :2]) - m.middle(), axis=1).max() for r in m.runs)
            if spread < 320:
                yield m
            else:  # a model may not reach further, so a long runway's boards go by halves
                yield from halves(m)
            if hooks:
                yield miramar.arrester(city, f"{name} arresting gear {k + 1}{'ab'[end]}", *(p + way * 380), turn, wide / 2 + 10)


def halves(m):
    """A long model cut in pieces of 300 m."""
    parts = {}
    for material, level, foot, smooth, quads, along in m.runs:
        for q, s in zip(quads, along):
            c = q.reshape(-1, 3).mean(0) // 300
            parts.setdefault((c[0], c[1]), []).append((material, level, foot, smooth, q[None], np.asarray(s)[None]))
    for k, runs in enumerate(parts.values()):
        part = Model(f"{m.name} {k + 1}", near=m.near)
        part.runs = runs
        yield part


def crews(m, city, spots, seed=1):
    """People at work round the jets."""
    for k in range(3):
        m.part(f"folk{k}", folk(seed + k, 3 + k, 5.0))
    for k, p in enumerate(spots):
        m.place(f"folk{k % 3}", *p, city.ground(*p), 47 * k)


def homestead(city, at):
    yield from field(city, "Homestead", at, [((-589, -1336), (1986, 913), 91)], hooks=True)
    m = Model("Homestead maintenance hangar", near=2600)
    yard.hangar(m, city, np.array([at(-812, 8), at(-748, 8), at(-748, 84), at(-812, 84)], float), at(-700, 40), 15.0)
    yield m
    along = np.array([math.cos(math.radians(37.6)), math.sin(math.radians(37.6))])
    m = Model("Homestead flight line gear", near=1600)
    miramar.gearline(m, city, at(-742, -212), at(-618, -118), 16, 11, deep=5.0, turn=38)
    miramar.gearline(m, city, at(-650, -92), at(-772, -188), 14, 12, turn=38)
    miramar.gearline(m, city, at(-690, -20), at(-612, -90), 11, 13, deep=8.0, turn=130)
    miramar.gearline(m, city, at(-716, 30), at(-694, 72), 6, 14, deep=6.0, turn=90)
    yard.rows(m, city, ("refueller",), at(-575, -205), at(-575, -262), 8, 0)
    yard.rows(m, city, ("pickup", "van", "pickup dark", "humvee green"), at(-590, -205), at(-590, -290), 13, 180, skip=0.25, seed=4)
    crews(m, city, [np.array(at(-752, -200)) + along * 26 * k + (4, -4) for k in range(6)] + [np.array(at(-716, -240)) + along * 26 * k + (6, -5) for k in range(5)])
    yield m
    m = Model("Homestead ramp gear", near=1600)  # beside the jets on the dark apron and the transports north of it
    ahead = np.array([math.cos(math.radians(41)), math.sin(math.radians(41))])
    for k in range(8):
        p = np.array(at(-330, -300)) + ahead * (24 * k + 12)
        yard.put(m, city, ("generator", "floodcart", "stand", "tow")[k % 4], *p, 41 + 90 * (k % 2))
        if k % 3 == 0:
            yard.put(m, city, "refueller", *(p + (18, 16)), 41)
    crews(m, city, [np.array(at(-330, -300)) + ahead * 24 * k + (7, 6) for k in range(0, 8, 2)] + [at(-8, 4), at(-34, -30), at(184, 146)], 5)
    for u, v, kind, turn in ((-44, -40, "generator", 60), (-6, 8, "stand", 60), (6, -30, "refueller", 40), (-50, 0, "fireengine", 100), (150, 172, "generator", 130), (190, 180, "forklift", 10), (196, 172, "boxgreen", 41), (202, 180, "boxgreen", 41), (160, 130, "seventon", 41), (94, 78, "tow", 41), (100, 52, "pickup", 41)):
        yard.put(m, city, kind, *at(u, v), turn)
    yield m
    m = Model("Homestead crash trucks", near=1500)
    for k in range(5):
        yard.put(m, city, "fireengine", *at(-214 + 5.2 * k, -92 + 4.0 * k), -50)
    yard.put(m, city, "fireengine red", *at(-186, -70), -50)
    yard.put(m, city, "pickup", *at(-181, -66), -50)
    yield m
    for k, spots in enumerate((((-868, 30), (-800, -160), (-735, -45), (-604, -70), (-560, -122), (-790, 90)), ((-410, -285), (-345, -232), (-262, -158), (-190, -98), (-405, -400)), ((-110, -30), (-35, 40), (45, 112), (130, 190), (215, 268)), ((300, 345), (385, 422), (470, 500), (330, 560)))):
        m = Model(f"Homestead floodlights {k + 1}", near=1800)
        yard.masts(m, city, [at(*p) for p in spots], 24)
        yield m
    edge = [(-416, -316), (-300, -218), (-196, -124), (-70, -10), (50, 96), (170, 202), (290, 312), (400, 412)]
    for k, (a, b) in enumerate(zip(edge, edge[1:])):  # between the apron and the rest of the base
        m = Model(f"Homestead fence {k + 1}", near=700)
        yard.fence(m, city, (at(*a), at(*b)))
        yield m
    yield from tanks(city, "Homestead")
    m = Model("Homestead beacon", near=2500)
    airports.beacon(m, city, *at(-250, -20), 18)
    yield m


def bocachica(city, at):
    yield from field(city, "Boca Chica", at, [((-717, -221), (2200, 662), 61), ((79, 496), (1689, -905), 45.7), ((824, 845), (-296, -972), 45.7)], hooks=True)
    m = Model("Boca Chica jet hangar", near=2600)
    hall(m, city, np.array([at(-908, 360), at(-843, 398), at(-797, 316), at(-863, 279)], float), 15.0, 1, "shed", "whiteroof")
    yield m
    u = np.array([math.cos(math.radians(27)), math.sin(math.radians(27))])
    m = Model("Boca Chica flight line gear", near=1600)
    miramar.gearline(m, city, at(-736, 326), at(-602, 397), 20, 21, deep=6.0, turn=27)
    miramar.gearline(m, city, at(-790, 236), at(-700, 282), 9, 22, deep=5.0, turn=27)
    yard.rows(m, city, ("refueller",), at(-590, 430), at(-560, 446), 5, 117)
    yard.rows(m, city, ("pickup dark", "pickup", "van"), at(-780, 306), at(-752, 322), 6, 117, skip=0.2, seed=8)
    for k in range(11):
        p = np.array(at(-764.5 + 21 * k, 273.4 + 10.7 * k))
        yard.put(m, city, ("generator", "stand", "floodcart", "tow")[k % 4], *p, 27 + 90 * (k % 2))
    crews(m, city, [np.array(at(-775 + 42 * k, 256 + 21.4 * k)) for k in range(6)] + [np.array(at(-776, 188)) + u * 32 * k for k in range(3)], 9)
    yield m
    m = Model("Boca Chica north ramp gear", near=1600)
    for x, y, kind, turn in ((398, 520, "generator", 40), (440, 556, "stand", 130), (446, 522, "refueller", 40), (318, 584, "generator", 60), (350, 582, "forklift", 0), (356, 590, "boxgrey", 60), (362, 580, "boxgrey", 60), (480, 622, "tow", 200), (520, 600, "tow", 200), (560, 622, "pickup dark", 210), (270, 612, "van", 20), (240, 606, "pickup", 20)):
        yard.put(m, city, kind, *at(x, y), turn)
    for k in range(5):
        yard.put(m, city, "fireengine red" if k % 2 else "fireengine", *at(322 + 7 * k, 624), 262)
    crews(m, city, [at(408, 512), at(430, 560), at(322, 572), at(492, 626), at(262, 580)], 14)
    yield m
    for k, spots in enumerate((((-800, 262), (-770, 330), (-690, 368), (-606, 412), (-540, 452), (-440, 478)), ((-350, 392), (-250, 410), (-160, 440)), ((205, 610), (300, 636), (440, 640), (540, 720), (600, 790)))):
        m = Model(f"Boca Chica floodlights {k + 1}", near=1800)
        yard.masts(m, city, [at(*p) for p in spots], 24)
        yield m
    m = Model("Boca Chica fuel farm", near=3000, clear=[circle(r + 0.5, 20, *at(x, y)) for x, y, r in FUEL])
    for x, y, r in FUEL:
        yard.storage(m, *at(x, y), city.ground(*at(x, y)), r, 12.0 if r > 10 else 9.0)
    yield m
    line = [(-1000, 588), (-880, 596), (-640, 602), (-300, 652), (-60, 680), (185, 720)]
    for k, (a, b) in enumerate(zip(line, line[1:])):
        m = Model(f"Boca Chica fence {k + 1}", near=700)
        yard.fence(m, city, (at(*a), at(*b)))
        yield m
    m = Model("Boca Chica beacon", near=2500)
    airports.beacon(m, city, *at(270, 660), 18)
    yield m


FUEL = ((256, 815, 14), (226, 803, 9.5), (230, 737, 9.5), (233, 715, 9.5))
