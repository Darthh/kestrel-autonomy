"""Write dashboard/live/assets/places.json: the runways and beaches that Kestrel, the assistant in the simulators, can find.

    python tools/assistant_places.py CACHE

Runways: OurAirports, public domain. Beaches: OpenStreetMap, ODbL. CACHE is a folder that keeps the downloads.
"""

import csv
import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "dashboard/live/assets/places.json"
# South, west, north, east of KestrelBeam's San Diego County and of Florida Sim.
BOXES = [(32.60, -117.57, 33.38, -116.96), (22.93, -82.60, 25.62, -80.13)]
# Names as the maps have them, for the airfields with a paved runway long enough for a drone or a jet.
AIRFIELDS = {
    "KSAN": "San Diego Airport", "KNZY": "Naval Air Station North Island", "KMYF": "Montgomery-Gibbs Airport", "KNKX": "Marine Corps Air Station Miramar",
    "KSEE": "Gillespie Field", "KCRQ": "McClellan-Palomar Airport", "KNFG": "Camp Pendleton (Munn Field)", "KOKB": "Oceanside Airport", "L18": "Fallbrook Airpark",
    "KHST": "Homestead Air Reserve Base", "KX51": "Homestead General Aviation Airport", "07FA": "Ocean Reef Club Airport", "KMTH": "Marathon Airport",
    "KNQX": "Naval Air Station Key West (Boca Chica)", "KEYW": "Key West International Airport", "MUHA": "José Martí International Airport",
    "MULB": "Ciudad Libertad Airport", "MUKW": "Kawama Airport", "MUVR": "Varadero Airport",
}  # fmt: skip
STEP = 150  # m between the points of a beach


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


def main() -> None:
    cache = Path(sys.argv[1])
    cache.mkdir(parents=True, exist_ok=True)
    airports = runways(fetch(cache, "runways.csv", "https://davidmegginson.github.io/ourairports-data/runways.csv"))
    shore = []
    for i, box in enumerate(BOXES):
        query = f'[out:json][timeout:180];(way["natural"="beach"]{box};relation["natural"="beach"]{box};);out geom;'
        shore += beaches(fetch(cache, f"beaches-{i}.json", "https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": query}).encode()))
    OUT.write_text(json.dumps({"airports": airports, "beaches": shore}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(airports)} airfields, {sum(len(a['runways']) for a in airports)} runways, {len(shore)} points on beaches, {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main()
