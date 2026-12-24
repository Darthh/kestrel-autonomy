"""Detailed models of San Diego County's landmarks for KestrelBeam. build_beam_city.py packs them into landmarks.bin."""
from . import bay, bridges, civic, kit, north, places, ships, skyline, wide


def downtown(city):
    """Every model measured in the square round downtown. `city` gives the survey: ground(x, y), top(x, y), outline(x, y) and deck lines."""
    yield ships.midway(city.ground)
    yield from ships.maritime()
    yield ships.liner(city)
    yield from bridges.coronado(city)
    yield bridges.cabrillo(city)
    yield from civic.everything(city)
    yield from skyline.everything(city)
    yield from places.everything(city)


def bring(city, squares):
    """The models of the squares they were measured in (FRAMES in build_beam_city.py), in this area's metres."""
    for name, build in squares.items():
        square = city.seen_from(name)
        yield from square.bring(build(square))


def san_diego(city):
    models = list(bring(city, {"san-diego": downtown, "mission-bay": bay.everything, "san-diego-wide": wide.san_diego, "la-jolla": north.la_jolla,
                               "la-jolla-wide": wide.la_jolla, "miramar": north.miramar_}))
    return models + list(wide.towers(city, models, 30))


def north_county(city):
    models = [*bring(city, {"oceanside": north.oceanside_}), north.onofre(city)]
    return models + list(wide.towers(city, models, 30))


AREAS = {"north-county": north_county, "san-diego": san_diego}
