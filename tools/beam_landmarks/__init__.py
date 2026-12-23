"""Detailed models of San Diego County's landmarks for KestrelBeam. build_beam_city.py packs them into landmarks.bin."""
from . import bay, bridges, civic, kit, north, places, ships, skyline, wide


def san_diego(city):
    """Every model for the San Diego square. `city` gives the survey: ground(x, y), top(x, y), outline(x, y) and deck lines."""
    yield ships.midway(city.ground)
    yield from ships.maritime()
    yield ships.liner(city)
    yield from bridges.coronado(city)
    yield bridges.cabrillo(city)
    yield from civic.everything(city)
    yield from skyline.everything(city)
    yield from places.everything(city)


def san_diego_wide(city):
    """The 20 km square: the models of the two 8 km squares inside it, and its own."""
    models = [*city.seen_from("san-diego").bring(san_diego(city.seen_from("san-diego"))),
              *city.seen_from("mission-bay").bring(bay.everything(city.seen_from("mission-bay"))), *wide.san_diego(city)]
    return models + list(wide.towers(city, models, 34))


def la_jolla_wide(city):
    """The 16 km square round University City, with Crystal Pier in its south-west corner."""
    south = city.seen_from("mission-bay")
    models = [*city.seen_from("la-jolla").bring(north.la_jolla(city.seen_from("la-jolla"))), *south.bring([bay.crystal(south)]), *wide.la_jolla(city)]
    return models + list(wide.towers(city, models, 28))


CITIES = {"san-diego-wide": san_diego_wide, "la-jolla-wide": la_jolla_wide, "san-diego": san_diego, "mission-bay": bay.everything, "la-jolla": north.la_jolla, "miramar": north.miramar_, "oceanside": north.oceanside_}
