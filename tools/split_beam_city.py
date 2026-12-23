"""Cut a wide KestrelBeam city by photo tile, so that the page fetches only what lies round the camera.

city.bin keeps what shows from far off or is needed at once: buildings over 14 m, the blocks that stand in for landmarks,
street lights and bridges. block-RC.bin holds the low buildings, trees and parked cars of one photo tile: how many records
each section has, in 32 bits, and then the sections as in city.bin.

build_beam_city.py calls split(). Requires numpy.
"""
import numpy as np

# The sections of city.bin in order, and the 16-bit words of a record (beam-model.ts).
LAYOUT = {"prisms": 4, "rings": 1, "points": 2, "triangles": 3, "trees": 4, "lights": 3, "cars": 4, "decks": 2, "deckPoints": 3}
TALL = 140  # decimetres, as in plots() of beam-model.ts


def split(folder, words, counts, tiles):
    """Write city.bin and the block files, and return the counts of what city.bin now holds."""
    city, at = {}, 0
    for name, width in LAYOUT.items():
        city[name] = words[at:at + counts[name] * width].reshape(-1, width)
        at += counts[name] * width
    prisms = city["prisms"]
    number = np.arange(len(prisms))
    # The prism that each ring, point and triangle belongs to.
    of_ring = np.repeat(number, prisms[:, 0] & 0x7F)
    of_point = np.repeat(of_ring, city["rings"][:, 0])
    of_triangle = np.repeat(number, prisms[:, 1])
    assert len(of_ring) == len(city["rings"]) and len(of_point) == len(city["points"]) and len(of_triangle) == len(city["triangles"])

    def tile(places):
        col, row = np.minimum(tiles - 1, places[:, :2].astype(int) * tiles // 65535).T
        return row * tiles + col

    high = prisms[:, 3].astype(np.int16).astype(int) - prisms[:, 2].astype(np.int16)
    home = np.where((high > TALL) | (prisms[:, 0] & 0x80 > 0), -1, tile(city["points"][np.searchsorted(of_point, number)]))
    homes = {
        "prisms": home, "rings": home[of_ring], "points": home[of_point], "triangles": home[of_triangle],
        "trees": tile(city["trees"]), "cars": tile(city["cars"]),
        **{name: np.full(len(city[name]), -1) for name in ("lights", "decks", "deckPoints")},
    }
    for place in range(-1, tiles * tiles):
        part = {name: city[name][homes[name] == place] for name in LAYOUT}
        data = np.concatenate([section.ravel() for section in part.values()]).astype("<u2")
        sizes = {name: len(section) for name, section in part.items()}
        if place < 0:
            data.tofile(folder / "city.bin")
            kept = sizes
        else:
            head = np.array(list(sizes.values()), "<u4")
            (folder / f"block-{place // tiles:x}{place % tiles:x}.bin").write_bytes(head.tobytes() + data.tobytes())
    return kept
