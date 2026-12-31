"""Places of your own: hills, map and photo end up where they belong. No test goes online: the tiles are drawn here."""
import io
import json
import math
import re
import urllib.error

import numpy as np
import pytest

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

from kestrel_tools import atlas, place  # noqa: E402

LAT, LON = 46.0207, 7.7491


def height(lat, lon):
    """A slope that rises to the north, waves, and a sea in the far west."""
    return np.where(lon < LON - 0.05, -3.0, 1600 + 8000 * (lat - LAT) + 60 * np.sin(400 * (lon - LON)))


def water(lat, lon):
    """The sea, a lake high up in the east, and a meadow to the south that is flooded now and then: red, green, blue, seen."""
    always, rarely = (lon < LON - 0.05) | (lon > LON + 0.05), lat < LAT - 0.03
    return np.stack([np.where(always, 3, 250), 0 * lat, np.where(always, 250, 5), np.where(always | rarely, 255, 0)], axis=-1)


def shade(lat, lon):
    return 128 + 60 * np.sin(900 * (lat - LAT)) * np.cos(700 * (lon - LON))


def drawn(bounds, size, what):
    """A picture of the world as `what` has it, pixel by pixel, between Web Mercator bounds."""
    west, south, east, north = bounds
    at = (np.arange(size) + 0.5) / size
    lon = np.degrees((west + at * (east - west)) / place.EARTH)
    lat = np.degrees(np.arctan(np.sinh((north - at * (north - south)) / place.EARTH)))
    return what(*np.meshgrid(lat, lon, indexing="ij"))


def png(values):
    out = io.BytesIO()
    Image.fromarray(np.uint8(values)).save(out, "PNG")
    return out.getvalue()


def world(address):
    """What the three tile services would send."""
    z, a, b = map(int, re.findall(r"/(\d+)/(\d+)/(\d+)\.", address)[0])
    x, y = (b, a) if "s2cloudless" in address else (a, b)
    half, step = math.pi * place.EARTH, 2 * math.pi * place.EARTH / 2**z
    bounds = (-half + x * step, half - (y + 1) * step, -half + (x + 1) * step, half - y * step)
    if "surface-water" in address:
        return png(drawn(bounds, 256, water))
    if "terrarium" not in address:
        return png(drawn(bounds, 256, shade))
    coded = np.round((drawn(bounds, 256, height) + 32768) * 256).astype(np.int64)
    return png(np.stack([coded >> 16, coded >> 8 & 255, coded & 255], axis=-1))


@pytest.fixture
def made(tmp_path, monkeypatch):
    monkeypatch.setattr(place, "ATLAS", tmp_path)
    monkeypatch.setattr(atlas, "ATLAS", tmp_path)
    monkeypatch.setattr(place, "fetch", world)
    edges = (LON - 0.04, LAT - 0.03, LON + 0.04, LAT + 0.03)
    corners = (*place.mercator(edges[1], edges[0]), *place.mercator(edges[3], edges[2]))
    photo = tmp_path / "own.png"
    photo.write_bytes(png(drawn(corners, 3000, shade)))
    assert place.main(["test-valley", str(LAT), str(LON), "--photo", str(photo), "--bounds", *map(str, edges)]) == 0
    return tmp_path / "place-test-valley"


def spots():
    """Points round the launch point: metres north and east, and where the engine (AtlasSite::uv) takes them to be."""
    north_degree, east_degree = atlas.degrees(LAT)
    for n in (-1900, -700, 0, 1300, 1900):
        for e in (-1800, 0, 450, 1900):
            yield n, e, LAT + n / north_degree, LON + e / east_degree


def test_hills_and_map_lie_where_the_engine_looks_for_them(made):
    about = json.loads((made / "site.json").read_text())
    west, south, east, north = about["bounds3857"]
    hills = np.fromfile(made / "height.i16", "<i2").reshape(place.SAMPLES, place.SAMPLES) / 10
    picture = np.fromfile(made / "aerial.gray", np.uint8).reshape(place.MAP, place.MAP)
    wet = np.fromfile(made / "water.gray", np.uint8).reshape(place.MAP, place.MAP)
    base = hills[place.SAMPLES // 2, place.SAMPLES // 2]
    for _, _, lat, lon in spots():
        x, y = place.mercator(lat, lon)
        u, v = (x - west) / (east - west), (north - y) / (north - south)
        found = hills[int(v * place.SAMPLES), int(u * place.SAMPLES)] - base
        assert found == pytest.approx(float(height(lat, lon) - height(LAT, LON)), abs=3)  # within a sample, 10 m
        assert int(picture[int(v * place.MAP), int(u * place.MAP)]) == pytest.approx(float(shade(lat, lon)), abs=6)
    assert wet[:, 0].min() == wet[:, -1].min() == 255 and wet[:, place.MAP // 2].max() == 0
    assert about["launchM"] == pytest.approx(1600, abs=2) and len(about["sources"]) == 4
    assert atlas.decode("place-test-valley") == made  # the runner takes it as it is


def test_where_the_water_map_ends_the_sea_is_what_lies_at_its_level(tmp_path, monkeypatch):
    def ends(address):
        if "surface-water" in address:
            raise urllib.error.HTTPError(address, 404, "Not Found", None, None)
        return world(address)

    monkeypatch.setattr(place, "ATLAS", tmp_path)
    monkeypatch.setattr(place, "fetch", ends)
    wet = np.fromfile(place.build("far-north", LAT, LON) / "water.gray", np.uint8).reshape(place.MAP, place.MAP)
    assert wet[:, 0].min() == 255 and wet[:, place.MAP // 2].max() == wet[:, -1].max() == 0


def test_the_camera_sees_the_photo_of_the_ground_below_it(made):
    grid = json.loads((made / "camera.json").read_text())
    picture = np.fromfile(made / "camera.gray", np.uint8).reshape(place.PHOTO, place.PHOTO)
    assert grid["cell"] == pytest.approx(2.02 * atlas.CAMERA_REACH / place.PHOTO, rel=1e-3)
    for n, e, lat, lon in spots():
        terms = (1, n, e, n * e, n * n, e * e)
        column, row = (round(sum(a * b for a, b in zip(terms, grid[k]))) for k in ("column", "row"))
        assert int(picture[row, column]) == pytest.approx(float(shade(lat, lon)), abs=4)


def test_what_cannot_be_built_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(place, "ATLAS", tmp_path)
    monkeypatch.setattr(place, "fetch", world)
    photo = tmp_path / "small.png"
    photo.write_bytes(png(np.zeros((50, 50))))
    small = ["--photo", str(photo), "--bounds", *map(str, (LON - 0.01, LAT - 0.01, LON + 0.01, LAT + 0.01))]
    for wrong, why in ((["Big Name", "46", "7"], "small letters"), (["../up", "46", "7"], "small letters"), (["pole", "89", "7"], "within 80 degrees"),
                       (["a", "46", "7", "--photo", str(photo)], "go together"), (["a", str(LAT), str(LON), *small], "2 km")):
        with pytest.raises(SystemExit):
            place.main(wrong)
        assert why in capsys.readouterr().err
    assert not list(tmp_path.glob("place-*"))


def test_the_parts_of_a_naip_photo_are_put_together_in_their_places(monkeypatch):
    lat, lon = 37.7390, -119.5850
    monkeypatch.setattr(place, "PHOTO", 256)

    def service(address):
        bounds = [float(v) for v in re.search(r"bbox=([^&]+)", address)[1].split(",")]
        assert "size=64,64" in address
        return png(drawn(bounds, 64, lambda north, east: 128 + 2000 * (north - lat) + 1000 * (east - lon)))

    monkeypatch.setattr(place, "fetch", service)
    bounds = place.around(lat, lon, 2000)
    whole = drawn(bounds, 256, lambda north, east: 128 + 2000 * (north - lat) + 1000 * (east - lon))
    assert np.abs(place.naip(bounds) - whole).max() <= 1
    monkeypatch.setattr(place, "fetch", lambda address: png(np.full((64, 64), 255)))  # it answers with white where it has nothing
    assert place.naip(bounds) is None


def test_naip_is_only_asked_where_it_has_photos(monkeypatch):
    monkeypatch.setattr(place, "fetch", lambda address: pytest.fail("asked"))
    assert place.naip(place.around(LAT, LON, 2000)) is None
