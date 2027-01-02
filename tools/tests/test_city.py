"""The software city camera: does what it draws agree with what the simulator flies through?"""
import json

import numpy as np
import pytest

pytest.importorskip("kestrel_py")
from kestrel_tools import city as cities, runner  # noqa: E402
from kestrel_tools.contingency import kestrel_py  # noqa: E402


@pytest.fixture(scope="module")
def downtown():
    return cities.City("san-diego")


def test_depth_agrees_with_the_simulators_laser(downtown):
    """The same rays, through the drawn city and through the ground and buildings in the scenario."""
    world = kestrel_py().World(downtown.scenario((100, -300, 700, 300)), 1, [(0, 0)])
    up = 90.0
    shot = downtown.shot((0, 0, -up), yaw=35, pitch=-35, size=(160, 120), fov=80, shadows=False)
    rows, cols = np.mgrid[2:120:4, 2:160:4]
    fx, fy, cx, cy = shot.lens
    rays = np.stack([(cols + 0.5 - cx) / fx, (rows + 0.5 - cy) / fy, np.ones(rows.shape)], -1) @ shot.rotation
    pad = -world.sample()[0]["truth"][2]
    ranges, _ = world.scan(0, rays.reshape(-1, 3), 900.0, (0.0, 0.0, -(up - pad)))
    drawn = (shot.depth[rows, cols] * np.linalg.norm(rays, axis=-1)).ravel()
    ranges, label = np.asarray(ranges), shot.label[rows, cols].ravel()
    solid = np.isin(label, (cities.GROUND, cities.BUILDING)) & (drawn < 500)  # the scenario ends 300 m past the survey
    assert solid.sum() > 400 and (label == cities.BUILDING).sum() > 150
    off = np.abs(drawn - np.nan_to_num(ranges, nan=1e4))[solid]
    # Hills are 37 m cells in the scenario and 10 m in the city, and pitched roofs are flat blocks there.
    assert np.median(off) < 0.3 and np.mean(off < 3) > 0.9


def test_the_cameras_see_the_landmark_models_as_what_they_are(downtown):
    """USS Midway from the bay, and the Coronado Bridge from the water: one object each, a ship and a bridge."""
    def look(east, north, height, yaw, pitch):
        n, e = north - downtown.north, east - downtown.east
        return downtown.shot((n, e, -(height - downtown.datum)), yaw=yaw, pitch=pitch, size=(320, 200), fov=60, shadows=False)
    ship = look(-910, 337 - 260, 60, 0, -8)
    middle = ship.object[90:125, 130:190]
    assert (ship.label[90:125, 130:190] == cities.BOAT).mean() > 0.8 and (middle == np.bincount(middle.ravel()).argmax()).mean() > 0.75
    assert (look(1228, -2249, 30, 350, 8).label == cities.BRIDGE).mean() > 0.3


def test_a_person_in_the_open_gets_a_box_and_a_mask_of_the_right_size(downtown):
    # The lawn of Waterfront Park, 13 m up, looking down at two people and a car.
    lat, lon = 32.7217, -117.1725
    n, e = (a - b for a, b in zip(downtown.local(lat, lon), (downtown.north, downtown.east)))
    ground = downtown.scene.ground(e + downtown.east, n + downtown.north) - downtown.datum
    things = [cities.person(n + 8, e - 2), cities.person(n + 8, e + 2), cities.car(n + 14, e)]
    shot = downtown.shot((n, e, -(ground + 13)), yaw=0, pitch=-55, things=things)
    found = [a for a in shot.annotations() if a["object"] > downtown.objects]
    assert [a["category_id"] for a in found] == [cities.PERSON, cities.PERSON, cities.CAR]
    for a in found:
        height, width = a["segmentation"]["size"]
        counts = a["segmentation"]["counts"]
        mask = np.repeat(np.arange(len(counts)) % 2, counts).reshape(width, height).T == 1
        assert mask.sum() == a["area"] and (shot.object[mask] == a["object"]).all()
        x, y, w, h = a["bbox"]
        assert mask[y:y + h, x:x + w].sum() == a["area"] and mask[:, x].any() and mask[y].any()
    left, right, car = found
    assert left["bbox"][0] < right["bbox"][0] and car["area"] > 5 * left["area"]
    # 1.74 m tall about 15 m away, seen from above at about 58 degrees.
    assert left["distance_m"] == pytest.approx(15, abs=1.5)
    assert 1.74 * 0.4 < left["bbox"][3] * left["distance_m"] / shot.lens[1] < 1.74


def test_a_dataset_is_complete_and_the_same_for_the_same_seed(tmp_path, downtown):
    def write(name):
        data = cities.Dataset(tmp_path / name, downtown)
        for shot, hour in cities.random_views(downtown, 2, seed=4, size=(320, 240)):
            data.add(shot, hour=hour)
        data.close()
        return tmp_path / name
    a, b = write("a"), write("b")
    index = json.loads((a / "annotations.json").read_text())
    assert len(index["images"]) == 2 and len(index["annotations"]) > 5
    assert (a / "annotations.json").read_text() == (b / "annotations.json").read_text()
    for image in index["images"]:
        assert (a / image["file_name"]).read_bytes() == (b / image["file_name"]).read_bytes()
    assert "OpenStreetMap" in index["info"]["source"]
    assert len((a / "poses.csv").read_text().splitlines()) == 3


def test_each_city_is_its_own_square_of_the_map():
    """The ground, the shore and the launch point agree with the world, and neighbouring tiles join."""
    for name, (lat, lon), high in (("la-jolla", (32.83981, -117.24468), 245), ("oceanside", (33.23229, -117.31962), 25)):
        city = cities.City(name, sharp=False)
        n, e = city.local(lat, lon)
        assert max(abs(n), abs(e)) < cities.SIZE / 2 and abs(city.scene.ground(e, n) - high) < 12, name
        assert abs(city.datum) < 20 and not city.is_water(city.east, city.north) and city.is_water(-3900, 0 if name == "oceanside" else 3000)
        steps = np.abs(np.diff(city.heights, axis=0))
        assert steps[99::100].mean() < 1.5 * steps.mean() and city.heights.shape == (801, 801)


def test_stereo_odometry_works_from_pictures_of_the_real_ground():
    pytest.importorskip("cv2")
    flown = cities.fly(cities.City("mission-bay"), "nominal", 12.0)
    assert flown["velocities"] > 0.4 * flown["frames"]
    assert flown["velocity_rmse_mps"] < 0.6


def test_cars_and_people_move_along_the_real_streets(downtown):
    # The page computes these places too: tools/tests/beam.test.ts holds the same numbers.
    for walking, number, there in ((False, 0, (-3992.63, 3371.28, 3.5)), (False, 20, (-4198.55, 3686.96, 3.71)), (True, 0, (-3295.5, 3642.03, 3.47))):
        n, e, d, _ = downtown.movers(100.0, walking)[number]
        assert (e + downtown.east, n + downtown.north, downtown.datum - d) == pytest.approx(there, abs=0.05)
    for walking, count, fastest in ((False, 5000, 31), (True, 1500, 1.6)):
        a, b = downtown.movers(50.0, walking), downtown.movers(50.5, walking)
        assert len(a) == len(b) > count
        speed = np.hypot(*(b - a)[:, :2].T) / 0.5
        assert 0 < speed.min() and speed.max() < fastest
        wet = np.mean([downtown.is_water(e + downtown.east, n + downtown.north) for n, e in a[:, :2]])
        assert wet < 0.01  # a few cross narrow water on bridges
    # The same car keeps its number from one picture to the next.
    car = downtown.movers(0.0, False)[5000]
    seen = [downtown.shot((car[0], car[1], car[2] - 40), pitch=-89, size=(200, 200), shadows=False, things=[downtown.street(t)]) for t in (0.0, 0.4)]
    assert all(((s.label == cities.CAR) & (s.object == 1_005_000)).sum() > 100 for s in seen)


def test_a_drone_team_tracks_cars_on_real_streets(downtown, tmp_path):
    area = (-900, -900, 900, 900)
    plan = tmp_path / "cars.cfg"
    plan.write_text(f"""name = cars
agents = 2
mission_type = track
survey = {' '.join(map(str, area))}
fence_radius = 2500
altitude = 120
duration = 120
comm_range = 3000
tasking = eig
{downtown.vehicles(area, 3)}""")
    data = runner.run_swarm(str(plan), 1, tmp_path / "out")
    assert [p["kind"] for p in data["platforms"]] == ["car"] * 3 and len(data["targets"]) == 3
    track = np.array(data["platforms"][0]["track"], dtype=float)
    streets = np.concatenate([points[:, [1, 0]] - (downtown.north, downtown.east) for walking, _, _, points, _ in downtown.loops if not walking])
    assert np.hypot(*np.diff(track[:, 1:3], axis=0).T).sum() > 300
    assert max(np.hypot(*(streets - p).T).min() for p in track[:, 1:3]) < 12  # corners lie at most 18 m apart along a street


def test_the_list_of_city_files_is_complete_and_true():
    """An installed copy fetches these one by one and trusts nothing that does not match."""
    import hashlib
    folder = cities.ASSETS
    listed = dict(reversed(line.split()) for line in (folder / "SHA256SUMS").read_text().splitlines())
    # build_beam_city.sums omits the maps of Florida Sim and Hormuz Sim, which only the browser reads.
    there = {p.relative_to(folder).as_posix() for p in folder.glob("*/*")
             if p.parent.name not in {"florida", "florida-around", "hormuz", "hormuz-around"}}
    assert set(listed) == there
    for name in there:
        content = (folder / name).read_bytes()
        if name.endswith(".json"):
            content = content.replace(b"\r\n", b"\n")  # Git may rewrite line ends on Windows
        assert hashlib.sha256(content).hexdigest() == listed[name], name


def test_an_installed_copy_gets_the_files_of_its_own_release(tmp_path, monkeypatch):
    import hashlib
    import io
    import urllib.error
    new, asked = b"the city as this version knows it", []
    (tmp_path / "SHA256SUMS").write_text(f"{hashlib.sha256(new).hexdigest()}  san-diego/x.bin\n")
    monkeypatch.setattr(cities, "__file__", str(tmp_path / "city.py"))
    monkeypatch.setattr(cities, "ASSETS", tmp_path / "none")
    monkeypatch.setattr(cities, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(cities.importlib.metadata, "version", lambda name: "9.8.7")
    served = {"v9.8.7": new, "main": b"a later city"}

    def urlopen(url, timeout):
        place = url.split("/kestrel-autonomy/")[1].split("/")[0]
        asked.append(place)
        if place not in served:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return io.BytesIO(served[place])
    monkeypatch.setattr(cities.urllib.request, "urlopen", urlopen)
    assert cities.data("san-diego/x.bin").read_bytes() == new and asked == ["v9.8.7"]
    cities.data("san-diego/x.bin")
    assert asked == ["v9.8.7"]  # kept
    (tmp_path / "cache" / "san-diego" / "x.bin").write_bytes(b"left by an older version")
    assert cities.data("san-diego/x.bin").read_bytes() == new
    # Not released yet: from the main branch, and refused if that has moved on.
    (tmp_path / "cache" / "san-diego" / "x.bin").unlink()
    del served["v9.8.7"]
    with pytest.raises(ValueError):
        cities.data("san-diego/x.bin")
    served["main"] = new
    assert cities.data("san-diego/x.bin").read_bytes() == new
    # Installed from the main branch, which has the number of a release whose files are older.
    (tmp_path / "cache" / "san-diego" / "x.bin").unlink()
    served["v9.8.7"] = b"the city as it was released"
    assert cities.data("san-diego/x.bin").read_bytes() == new
