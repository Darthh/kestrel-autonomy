"""Where aircraft stand in KestrelBeam's aerial photos, from the map's own models (tools/beam_landmarks), which were placed on them by
hand. Used to train and test KestrelNav's overhead detector (train_overhead.py)."""
import ast
import math
from pathlib import Path

HERE = Path(__file__).parent / "beam_landmarks"
CLASSES = ["helicopter", "tiltrotor", "jet", "propeller", "airliner"]
KINDS = {
    "helicopter": "seahawk stallion venom viper chopper chopperblue",
    "tiltrotor": "osprey carrier",
    "jet": "hornet super growler lightning trainer citation learjet gulfstream",
    "propeller": "kingair caravan hercules spartan hawkeye greyhound",
    "airliner": "jetliner united wide regional plain alaska jetblue american delta southwest canyon freighter parcel",
}
CLASS = {word: CLASSES.index(name) for name, words in KINDS.items() for word in words.split()}
# Light aircraft are a few white pixels, much like a runway's dashes. They are neither learned nor held against the network.
LIGHT = -1
CLASS |= dict.fromkeys(("high", "low", "twin"), LIGHT)
NORTH = {"palomar", "oceansideairport", "fallbrook"}  # airports.py's fields in the northern area
MADE_UP = {"flattops.py", "ships.py", "aircraft.py"}  # on decks, which the photo does not show


def kind_of(name):
    return CLASS.get(name.split()[0].rstrip("0123456789")) if name else None


def number(node):
    try:
        value = ast.literal_eval(node)
    except ValueError:
        return None
    return float(value) if isinstance(value, (int, float)) else None


def found(tree):
    """Every (kind, x, y, turn) and (kind, nose, tail) in the source, and the ramps' lists by kind."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Tuple) and node.elts and isinstance(node.elts[0], ast.Constant) and isinstance(node.elts[0].value, str):
            kind = kind_of(node.elts[0].value)
            if kind is None:
                continue
            values = [number(e) for e in node.elts[1:]]
            if len(values) == 3 and None not in values:
                yield kind, values[0], values[1], values[2]
            elif len(node.elts) == 3 and all(isinstance(e, ast.Tuple) and len(e.elts) == 2 for e in node.elts[1:]):
                (a, b), (c, d) = ([number(v) for v in e.elts] for e in node.elts[1:])
                yield kind, (a + c) / 2, (b + d) / 2, math.degrees(math.atan2(b - d, a - c))
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "RAMP":
            for name, spots in ast.literal_eval(node.value).items():
                for x, y, turn in spots:
                    yield kind_of(name), x, y, turn


def runways():
    """{area: [((east, north), (east, north)), ...]}: the civil runways from end to end."""
    out = {"san-diego": [], "north-county": []}
    for part in ast.parse((HERE / "airports.py").read_text(encoding="utf8")).body:
        for node in ast.walk(part):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "runway":
                out["north-county" if part.name in NORTH else "san-diego"].append(tuple(tuple(number(v) for v in end.elts) for end in node.args[2:4]))
    return out


def labels():
    """{area: [(class, east, north, heading in degrees from east), ...]}"""
    import json

    out = {"san-diego": [], "north-county": []}
    for file in sorted(HERE.glob("*.py")):
        if file.name in MADE_UP:
            continue
        for part in ast.parse(file.read_text(encoding="utf8")).body:
            area = "north-county" if getattr(part, "name", "") in NORTH or file.name in ("pendleton.py", "north.py") else "san-diego"
            out[area] += found(part)
    for field, area in (("montgomery", "san-diego"), ("gillespie", "san-diego"), ("palomar", "north-county"), ("oceanside", "north-county"), ("fallbrook", "north-county")):
        for x, y, turn, long in json.loads((HERE / "stands.json").read_text())[field]["planes"]:
            out[area].append((LIGHT if long < 14 else CLASS["citation"], x, y, turn))
    return out


if __name__ == "__main__":
    for area, spots in labels().items():
        print(area, len(spots), [sum(s[0] == k for s in spots) for k in range(len(CLASSES))])
