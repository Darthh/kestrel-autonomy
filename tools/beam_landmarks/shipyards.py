"""The shipyards north of the naval base in the 2024 aerial photo: the repair yard's floating dry docks with ships high and dry in them,
the building ways where new oilers stand, their cranes, and the Navy's sea mammals' pens at Point Loma. San Diego area metres."""
import math

import numpy as np

from . import flattops, navy, yard
from .civic import rect
from .harbor import SHIPS, outline
from .kit import Model

# Dry docks: middle, direction, length, width and the colour of the floor; then the ship on the blocks: kind, middle, direction.
DOCKS = [((10778, -11648), 55.7, 277, 52, "deckgrey", ("littoral", 10792, -11622, 239.8)), ((10907, -11669), 58.4, 164, 36, "rustdeck", None), ((11402, -11930), 77.0, 249, 42, "rustdeck", ("destroyer", 11408, -11910, 255.4))]
# Ships afloat at the yards: kind, middle, direction, number, state.
AFLOAT = [("transport", 10823, -11697, 234.6, "18", dict(work=True)), ("destroyer", 11005.6, -11800.5, 237.9, "112", dict(tent=True)), ("littoral", 11038, -11855, 237.3, "8", dict(covered=True)), ("transport", 11496, -12172, -31.5, "27", dict(work=True))]
QUAYS = [((11043, -11620), (10942, -11789), 10), ((11095, -11691.5), (11023.5, -11815), 13), ((11349, -11770), (11262, -11942), 12)]
SMALL = [("supply", 11082, -11756.5, 58, 48, 10), ("supply", 10786, -11565, 57, 74, 14), ("scow", 11284, -11861, 70, 36, 14), ("scow", 11342, -11825, 70, 38, 16), ("scow", 11264, -11923, 66, 34, 15), ("scow", 11531, -12071, 16, 26, 14), ("scow", 11586, -12058, 16, 26, 14)]
CRANES = [(11737, -12041, 200, 46, "cranegreen"), (11772, -11925, 25, 52, "craneyellow"), (11700, -11853, 205, 44, "craneyellow"), (11604, -11946, 30, 46, "cranegreen"), (11868, -11890, 190, 48, "craneyellow"), (11160, -11640, 240, 34, "craneyellow")]


def docks(city):
    for k, ((x, y), turn, long, wide, floor, load) in enumerate(DOCKS):
        m = Model(f"Shipyard dry dock {k + 1}", "boat", [outline(x, y, turn, long, wide)], near=2600, wash=[yard.strip((x - math.cos(math.radians(turn)) * (long / 2 + 1), y - math.sin(math.radians(turn)) * (long / 2 + 1)), (x + math.cos(math.radians(turn)) * (long / 2 + 1), y + math.sin(math.radians(turn)) * (long / 2 + 1)), wide + 2)])
        with m.at(x, y, 0, turn):
            flattops.drydock(m, long, wide, False, floor)
        yield m
        if load:
            kind, sx, sy, way = load
            m = Model(f"Ship in dry dock {k + 1}", "boat", near=2600)
            with m.at(sx, sy, 7.5, way):
                SHIPS[kind][0](m, "6" if kind == "littoral" else "97")
                long = SHIPS[kind][1]
                if kind == "destroyer":  # the red hull below her waterline, on its blocks
                    m.loft([navy.outline([(-60, 1.2), (-20, 3.2), (30, 2.4), (62, 0.3)], -5.6), navy.outline([(-72, 6.0), (-20, 9.0), (24, 8.6), (69, 0.2)], -0.9)], "deckred", smooth=True)
                for u in np.arange(-long * 0.36, long * 0.36, 7.0):
                    m.box(u, u + 1.4, -2.2, 2.2, -6.1, -5.4 if kind == "destroyer" else -1, "wood")
            yield m


def afloat(city):
    for kind, x, y, turn, text, how in AFLOAT:
        build, long, beam, _ = SHIPS[kind]
        ring = outline(x, y, turn, long, beam, 1.5)
        m = Model(f"Ship under repair {text}", "boat", [ring], near=2600, wash=[ring])
        with m.at(x, y, 0, turn):
            build(m, text, **how)
        yield m
    m = Model("Repair yard piers", near=2000)
    for a, b, wide in QUAYS:
        yard.deckway(m, yard.strip(a, b, wide), 3.8, -1.2)
        u = (np.array(b) - a) / np.linalg.norm(np.array(b) - a)
        turn = math.degrees(math.atan2(u[1], u[0]))
        for k in range(7):
            p = np.array(a) + u * (20 + 22 * k) + np.array([-u[1], u[0]]) * (wide / 2 - 3) * (-1) ** k
            if np.linalg.norm(p - a) < np.linalg.norm(np.array(b) - a) - 6:
                yard.put(m, city, ("boxblue", "boxgreen", "forklift", "boxtan", "pickup", "generator", "boxred")[k], *p, turn, 3.8)
    yard.put(m, city, "crane", 11058, -11752, 200, 3.8)
    yard.put(m, city, "crane low", 10990, -11708, 30, 3.8)
    yield m
    m = Model("Repair yard barges", "boat", near=1500)
    for what, x, y, turn, long, wide in SMALL:
        if x < 11400:
            m.clear.append(outline(x, y, turn, long, wide))
            m.wash.append(outline(x, y, turn, long, wide, 1.0))
            with m.at(x, y, 0, turn):
                (flattops.scow(m, long, wide, True) if what == "scow" else flattops.supplyship(m, long, wide, "haze" if long > 60 else "domewhite"))
    yield m


def ways(city):
    """The building ways: two oilers almost whole, and the blocks of a third in the graving dock."""
    for k, (x, y, turn) in enumerate(((11645, -11850, 26.0), (11702, -11883, 26.6))):
        m = Model(f"Oiler on the ways {k + 1}", "boat", [outline(x, y, turn, 226 if k else 176, 32 if k else 26)], near=2600)
        with m.at(x, y, city.ground(x, y) + 7.5, turn, scale=1.0 if k else 0.78):
            flattops.oiler(m, "209" if k else "210", "deckgrey" if k else "rustdeck")
            m.loft([navy.outline([(-96, 5), (-60, 13), (50, 13), (92, 0.8)], -7.0), navy.outline([(-105, 8.6), (-58, 15.6), (54, 13.2), (97, 0.3)], -1.0)], "deckred", smooth=True)
            for u in np.arange(-80, 80, 12.0):  # the cradle, and staging along the sides
                m.box(u, u + 2, -12, 12, -9.0, -7.0, "wood")
            with m.detail(1):
                for f in (-1, 1):
                    for u in np.arange(-84, 60, 9.0):
                        m.beam((u, f * 17.4, -8), (u, f * 17.4, 12), 0.25, 0.25, "steel")
                    for q in (-2, 3, 8):
                        m.beam((-84, f * 17.2, q), (52, f * 17.2, q), 1.0, 0.12, "steel")
        yield m
    m = Model("Oiler blocks in the graving dock", near=2200)
    rng = np.random.default_rng(12)
    g = city.ground(11640, -12030)
    with m.at(11752, -11981, g, 11.5):
        for k in range(9):  # hull sections of different heights, open to the sky
            u, high = -86 + 19.5 * k, (3, 9, 12, 14, 15, 15, 12, 10, 6)[k]
            paint = ("rust", "haze", "deckred", "hazedark")[rng.integers(4)]
            m.box(u, u + 18.4, -15.5, 15.5, -3, high, paint, "rustdeck")
            with m.detail(1):
                for v in (-9, 0, 9):
                    m.box(u + 1.5, u + 16.5, v - 3.4, v + 3.4, high + 0.02, high + 0.05, "openblack")
        m.solid(rect(-86, 88, -15.5, 15.5), -3, 11)
    yield m
    for k, (x, y, turn, reach, colour) in enumerate(CRANES):
        m = Model(f"Shipyard crane {k + 1}", near=3000)
        yard.gantry(m, x, y, max(city.ground(x, y), 3.0), turn, 40 if k < 5 else 30, 18, reach, colour)
        yield m
    m = Model("Shipyard plates and blocks", near=1500)  # sections waiting for their turn, on the ground between the ways
    for k, (x, y, turn) in enumerate(((11830, -11905, 27), (11800, -11935, 27), (11660, -11925, 27), (11630, -11955, 27), (11890, -11860, 25), (11768, -11885, 27), (11560, -12100, 15), (11620, -12080, 15), (11690, -12065, 15), (11850, -11800, 20))):
        with m.at(x, y, city.ground(x, y), turn):
            long, wide, high = 9 + 3 * (k % 3), 6 + 2 * (k % 2), 4 + 2.5 * (k % 3)
            m.box(-long, long, -wide, wide, 0.8, high, ("haze", "rust", "deckred", "hazedark")[k % 4], "rustdeck" if k % 2 else "deckgrey")
            m.box(-long * 0.6, long * 0.5, -wide * 0.7, wide * 0.6, high, high + 3, "haze", "deckgrey")
            m.solid(rect(-long, long, -wide, wide), 0, high)
    yield m


def pens(city):
    """The floating pens off Point Loma where the Navy keeps its dolphins and sea lions."""
    m = Model("Marine mammal pens", near=1400)
    for a, b, wide in (((2102.5, -10755), (2135, -10770), 2.2), ((2135, -10770), (2150, -10845), 2.2), ((2150, -10845), (2151, -10900), 2.6)):
        yard.deckway(m, yard.strip(a, b, wide), 1.6, -0.8, pile=False)
    for x in (2152.5, 2161.5, 2170.5):  # the walkways between the pens
        m.box(x - 0.8, x + 0.8, -11008, -10906, 0, 0.6, "teak", "teak")
    for y in np.arange(-11008, -10905, 9.27):
        m.box(2152.5, 2170.5, y - 0.6, y + 0.6, 0, 0.62, "teak", "teak")
        with m.detail(1):
            for x in (2152.5, 2161.5, 2170.5):
                m.rail([(x, y, 0.6), (x, min(-10906, y + 9.27), 0.6)], 1.1, "steel", 3, 2)
    m.box(2171, 2180, -10934, -10925, 0, 0.6, "teak", "teak")
    for x0, x1, y0, y1, high in ((2151, 2160, -10898, -10882, 3.6), (2151, 2161, -10911, -10899, 3.4), (2141, 2150, -10978, -10961, 3.4), (2164, 2170, -10992, -10986, 2.8)):
        m.box(x0, x1, y0, y1, 0.3, high, "vanwhite", "pale")
        m.solid(rect(x0, x1, y0, y1), 0, high)
    m.part("launch", lambda s: yard.launch(s, "domewhite", 8.5))
    for k in range(6):
        m.place("launch", 2144.5, -10901 - 8.0 * k, 0, 180)
    m.box(2149.4, 2151.2, -10955, -10898, 0, 0.6, "teak", "teak")
    yield m


def everything(city):
    yield from docks(city)
    yield from afloat(city)
    yield from ways(city)
    yield from pens(city)
