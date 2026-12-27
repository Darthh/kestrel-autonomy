"""What KestrelBeam's roads are like: their lanes and widths, from the tags of OpenStreetMap. build_beam_city.py puts bridges, cars
and lamps by them, and build_beam_detail.py the asphalt and the paint.

osm() needs osmium and downloads about 700 MB.
"""
import functools
import pickle
from dataclasses import dataclass
from pathlib import Path

import requests

EXTRACT = "https://download.geofabrik.de/north-america/us/california/socal-latest.osm.pbf"
BOX = (-117.59, 32.58, -116.93, 33.40)  # west, south, east and north of both areas

# The kinds of surface, by the numbers the shader knows them (shaders/beam.glsl). Where two meet, the higher lies on top.
PATH, STALLS, SERVICE, RAILS, LOCAL, STREET, AVENUE, RAMP, FREEWAY, TAXIWAY, RUNWAY, JUNCTION, CROSSING, BAR, ARROW = range(1, 16)
KINDS = {"motorway": FREEWAY, "motorway_link": RAMP, "trunk": AVENUE, "trunk_link": RAMP, "primary": AVENUE, "primary_link": RAMP, "secondary": AVENUE,
         "secondary_link": RAMP, "tertiary": STREET, "tertiary_link": RAMP, "residential": LOCAL, "unclassified": LOCAL, "living_street": LOCAL}
LANE = {FREEWAY: 3.66, RAMP: 3.8, AVENUE: 3.4, STREET: 3.4}  # m
# Asphalt beyond the lanes, left and right of them (m): shoulders on a freeway, bicycle lanes and gutters in town.
BESIDE = {FREEWAY: (2.4, 3.0), RAMP: (1.2, 2.2), AVENUE: (0.6, 1.8), STREET: (2.2, 2.2)}


@dataclass(frozen=True)
class Road:
    kind: int
    ahead: int    # lanes along the way's direction
    back: int     # and against it
    layer: int = 0
    turns: tuple = ()       # the arrows on each lane ahead, from the left, and on each back: "left", "through;right" or ""
    turns_back: tuple = ()

    @property
    def lane(self):
        return LANE.get(self.kind, 3.2)

    @property
    def middle(self):
        """Where the lanes of the two directions meet, metres to the right of the way."""
        return (self.back - self.ahead) / 2 * self.lane if self.back else 0.0

    @property
    def left(self):
        """Metres of asphalt to the left of the way, and to the right."""
        if self.kind == LOCAL:
            return 5.2
        beside = BESIDE.get(self.kind, (0.3, 0.3))
        return (self.ahead + self.back) / 2 * self.lane + (beside[1] if self.back else beside[0])

    @property
    def right(self):
        return 5.2 if self.kind == LOCAL else (self.ahead + self.back) / 2 * self.lane + BESIDE.get(self.kind, (0.3, 0.3))[1]

    @property
    def width(self):
        return self.left + self.right

    def lanes(self, backward=False):
        """The middle of each lane one may drive in, metres to the right of the way seen along the drive."""
        count = self.back if backward else self.ahead
        if self.kind == LOCAL:
            return [1.9]
        if not self.back:
            return [(k - (count - 1) / 2) * self.lane for k in range(count)]
        start = -self.middle if backward else self.middle
        return [start + (k + 0.5) * self.lane for k in range(count)]


# What an arrow on a lane shows, by the numbers the shader knows.
ARROWS = {"left": 1, "sharp_left": 1, "slight_left": 1, "reverse": 1, "through": 2, "right": 3, "sharp_right": 3, "slight_right": 3, "left;through": 4, "through;right": 5}


def number(text, usual=0):
    try:
        return int(float(str(text).split(";")[0]))
    except (TypeError, ValueError):
        return usual


def road(tags):
    """The road that a way's tags tell of, or None if it is not one for cars on public streets."""
    name = tags.get("highway")
    kind = KINDS.get(name)
    if not kind or tags.get("area") == "yes":
        return None
    oneway = tags.get("oneway") in ("yes", "1", "true") or tags.get("junction") == "roundabout" or name in ("motorway", "motorway_link")
    usual = {"motorway": 4, "trunk": 2, "primary": 3, "secondary": 2, "tertiary": 1}.get(name, 1)
    if kind == LOCAL:
        ahead, back = 1, 0 if oneway else 1
    elif oneway:
        ahead, back = number(tags.get("lanes"), usual), 0
    else:
        # A shared turning lane in the middle counts as neither.
        both = number(tags.get("lanes:both_ways"))
        total = number(tags.get("lanes"), 2 * min(2, usual)) - both
        ahead = number(tags.get("lanes:forward"), (total + 1) // 2)
        back = number(tags.get("lanes:backward"), total - ahead)
    arrows = lambda *names: tuple(next((tags[name] for name in names if name in tags), "").split("|")) if any(name in tags for name in names) else ()
    return Road(kind, min(7, max(1, ahead)), min(7, max(0 if oneway else 1, back)), number(tags.get("layer"), 1 if tags.get("bridge") not in (None, "no") else 0),
                arrows("turn:lanes:forward", "turn:lanes"), arrows("turn:lanes:backward"))


def osm(folder):
    """What OpenStreetMap knows in BOX beyond Overture's maps: {number: (longitude, latitude, tags)} for nodes, and
    {number: (tags, its nodes, their longitudes and latitudes)} for ways."""
    saved, extract = Path(folder) / "osm.pkl", Path(folder) / "socal.osm.pbf"
    if saved.exists():
        return pickle.loads(saved.read_bytes())  # written below, never downloaded
    import osmium
    if not extract.exists():
        part = extract.with_suffix(".part")
        with requests.get(EXTRACT, stream=True, timeout=60) as reply, open(part, "wb") as file:
            reply.raise_for_status()
            for chunk in reply.iter_content(1 << 20):
                file.write(chunk)
        part.replace(extract)
    west, south, east, north = BOX
    inside = lambda lon, lat: west <= lon <= east and south <= lat <= north
    plain = {"highway", "aeroway", "railway", "military", "power", "man_made", "tourism", "attraction"}  # any value of these is wanted
    some = {"barrier": {"fence", "wall", "jersey_barrier", "guard_rail", "retaining_wall", "city_wall"}, "amenity": {"parking", "university", "college", "fuel"},
            "leisure": {"marina", "golf_course", "swimming_pool", "stadium", "park", "pitch", "track", "water_park"}, "landuse": {"military", "cemetery"},
            "building": {"hangar", "military", "barracks"}, "waterway": {"dam"}}
    nodes, ways = {}, {}
    for thing in osmium.FileProcessor(str(extract)).with_locations().with_filter(osmium.filter.KeyFilter(*plain, *some)):
        if thing.is_relation():
            continue
        tags = dict(thing.tags)
        if not (plain & tags.keys() or any(tags.get(key) in values for key, values in some.items())):
            continue
        if thing.is_node():
            if inside(thing.location.lon, thing.location.lat):
                nodes[thing.id] = (thing.location.lon, thing.location.lat, tags)
        else:
            line = [(node.ref, node.lon, node.lat) for node in thing.nodes if node.location.valid()]
            if any(inside(lon, lat) for _, lon, lat in line):
                ways[thing.id] = (tags, [ref for ref, _, _ in line], [(lon, lat) for _, lon, lat in line])
    saved.write_bytes(pickle.dumps((nodes, ways), pickle.HIGHEST_PROTOCOL))
    return nodes, ways


@functools.lru_cache(maxsize=1)
def tagged(folder):
    """The tags of every way with a road, by its number."""
    return {number: tags for number, (tags, _, _) in osm(folder)[1].items() if "highway" in tags}


def stretches(row, folder):
    """The roads that a segment of Overture's was made from: (from, to, road), as shares of its length. No road is None."""
    found = []
    for source in row["sources"] or []:
        tags = tagged(folder).get(number((source["record_id"] or "w0")[1:].split("@")[0]))
        if tags:
            found.append((*(source["between"] or (0.0, 1.0)), road(tags)))
    return sorted(found, key=lambda stretch: stretch[:2]) or [(0.0, 1.0, None)]


def of_segment(row, folder):
    """The road that most of a segment is, or None."""
    return max(stretches(row, folder), key=lambda stretch: stretch[1] - stretch[0])[2]
