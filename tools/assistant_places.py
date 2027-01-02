"""Write dashboard/live/assets/places.json: the runways, beaches and sights that Kestrel, the assistant in the simulators, can find.

    python tools/assistant_places.py CACHE

Runways: OurAirports, public domain. Beaches and sights: OpenStreetMap, ODbL. CACHE is a folder that keeps the downloads.
"""

import csv
import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "dashboard/live/assets/places.json"
# South, west, north, east of KestrelBeam's San Diego County, of Florida Sim and of Hormuz Sim.
BOXES = [(32.60, -117.57, 33.38, -116.96), (22.75, -82.93, 25.80, -80.10), (24.67, 54.44, 27.39, 57.45)]
# Names as the maps have them, for the airfields with a paved runway long enough for a drone or a jet.
AIRFIELDS = {
    "KSAN": "San Diego Airport", "KNZY": "Naval Air Station North Island", "KMYF": "Montgomery-Gibbs Airport", "KNKX": "Marine Corps Air Station Miramar",
    "KSEE": "Gillespie Field", "KCRQ": "McClellan-Palomar Airport", "KNFG": "Camp Pendleton (Munn Field)", "KOKB": "Oceanside Airport", "L18": "Fallbrook Airpark",
    "KTMB": "Miami Executive Airport", "KHST": "Homestead Air Reserve Base", "KX51": "Homestead General Aviation Airport", "07FA": "Ocean Reef Club Airport", "KMTH": "Marathon Airport",
    "KNQX": "Naval Air Station Key West (Boca Chica)", "KEYW": "Key West International Airport", "MUHA": "José Martí International Airport", "MUSA": "San Antonio de los Baños Airfield",
    "MULB": "Ciudad Libertad Airport", "MUKW": "Kawama Airport", "MUVR": "Varadero Airport",
    "OMDB": "Dubai International Airport", "OMDW": "Al Maktoum International Airport", "OMSJ": "Sharjah International Airport", "OMRK": "Ras Al Khaimah International Airport",
    "OMFJ": "Fujairah International Airport", "OMDM": "Al Minhad Air Base", "OOKB": "Khasab Airport", "OIKB": "Bandar Abbas International Airport", "OIKP": "Havadarya Airport",
    "OIKQ": "Qeshm International Airport", "OIBL": "Bandar Lengeh Airport", "OIBA": "Abu Musa Airport", "OIBS": "Siri Island Airport",
}  # fmt: skip
STEP = 150  # m between the points of a beach
# What people ask for, by the tags that OpenStreetMap has for it. kestrel-tools.ts lists the same kinds.
KINDS = {
    "stadium": "leisure=stadium", "golf course": "leisure=golf_course", "marina": "leisure=marina", "water park": "leisure=water_park", "park": "leisure=park",
    "nature reserve": "leisure=nature_reserve", "zoo": "tourism=zoo", "aquarium": "tourism=aquarium", "theme park": "tourism=theme_park", "museum": "tourism=museum",
    "viewpoint": "tourism=viewpoint", "campground": "tourism=camp_site", "hotel": "tourism=hotel", "lighthouse": "man_made=lighthouse", "pier": "man_made=pier",
    "bridge": "man_made=bridge", "hospital": "amenity=hospital", "university": "amenity=university|college", "ferry terminal": "amenity=ferry_terminal", "helipad": "aeroway=helipad",
    "lake": "natural=water", "bay": "natural=bay", "mall": "shop=mall", "fort": "historic=castle|fort", "ruins": "historic=ruins", "shipwreck": "historic=wreck",
    "island": "place=island|islet", "dam": "waterway=dam",
}  # fmt: skip


def fetch(cache: Path, name: str, url: str, data: bytes | None = None) -> str:
    file = cache / name
    if not file.exists():
        request = urllib.request.Request(url, data, {"User-Agent": "map-builder/1.0"})
        with urllib.request.urlopen(request, timeout=300) as reply:
            file.write_bytes(reply.read())
    return file.read_text(encoding="utf-8")


def runways(text: str) -> list:
    found: dict[str, list] = {}
    for row in csv.DictReader(text.splitlines()):
        ends = [row[f"{end}_{axis}_deg"] for end in ("le", "he") for axis in ("latitude", "longitude")]
        if row["airport_ident"] not in AIRFIELDS or row["closed"] == "1" or not all(ends) or int(row["length_ft"]) < 2000:
            continue
        found.setdefault(row["airport_ident"], []).append([round(float(v), 5) for v in ends])
    return [{"name": name, "runways": found[code]} for code, name in AIRFIELDS.items()]


def beaches(text: str) -> list:
    """Points along the outlines of all beaches, STEP apart, each once."""
    points = {}
    for element in json.loads(text)["elements"]:
        rings = [element["geometry"]] if "geometry" in element else [m["geometry"] for m in element.get("members", []) if "geometry" in m]
        for ring in rings:
            last = None
            for p in ring:
                metres = last and math.hypot((p["lat"] - last["lat"]) * 111000, (p["lon"] - last["lon"]) * 111000 * math.cos(math.radians(p["lat"])))
                if last is None or metres > STEP:
                    last = p
                    points[round(p["lat"], 3), round(p["lon"], 3)] = [round(p["lat"], 4), round(p["lon"], 4)]
    return sorted(points.values())


def sights(texts: list[str]) -> dict[str, list]:
    """Name and place of each sight, by its kind. Only a helipad may have no name."""
    found: dict[str, dict] = {kind: {} for kind in KINDS}
    for element in (e for text in texts for e in json.loads(text)["elements"]):
        at, tags = element.get("center", element), element["tags"]
        if not any(south < at["lat"] < north and west < at["lon"] < east for south, west, north, east in BOXES):
            continue  # a long coast or a bay that only reaches in
        for kind, tag in KINDS.items():
            key, values = tag.split("=")
            if tags.get(key) not in values.split("|") or not (name := tags.get("name:en") or tags.get("name", "Helipad" if kind == "helipad" else "")):
                continue
            # The parts of one place have one name.
            found[kind].setdefault((name, round(at["lat"], 2), round(at["lon"], 2)), [name, round(at["lat"], 4), round(at["lon"], 4)])
    return {kind: sorted(places.values()) for kind, places in found.items()}


def main() -> None:
    cache = Path(sys.argv[1])
    cache.mkdir(parents=True, exist_ok=True)
    airports = runways(fetch(cache, "runways.csv", "https://davidmegginson.github.io/ourairports-data/runways.csv"))
    shore = []
    for i, box in enumerate(BOXES):
        query = f'[out:json][timeout:180];(way["natural"="beach"]{box};relation["natural"="beach"]{box};);out geom;'
        shore += beaches(fetch(cache, f"beaches-{i}.json", "https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": query}).encode()))
    wanted = "".join(f'nwr["{key}"~"^({values})$"]["name"]{{0}};' for key, values in (tag.split("=") for tag in KINDS.values())) + 'nwr["aeroway"="helipad"]{0};'
    seen = []
    for i, box in enumerate(BOXES):
        query = f"[out:json][timeout:180];({wanted.format(box)});out center tags;"
        seen.append(fetch(cache, f"sights-{i}.json", "https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": query}).encode()))
    OUT.write_text(json.dumps({"airports": airports, "beaches": shore, "sights": (kinds := sights(seen))}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(airports)} airfields, {sum(len(a['runways']) for a in airports)} runways, {len(shore)} points on beaches, {sum(map(len, kinds.values()))} sights, {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main()
