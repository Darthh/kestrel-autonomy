"""Detailed models of San Diego County's landmarks for KestrelBeam. build_beam_city.py packs them into landmarks.bin."""
from . import bay, bridges, civic, kit, north, places, ships, skyline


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


CITIES = {"san-diego": san_diego, "mission-bay": bay.everything, "la-jolla": north.la_jolla, "miramar": north.miramar_, "oceanside": north.oceanside_}
