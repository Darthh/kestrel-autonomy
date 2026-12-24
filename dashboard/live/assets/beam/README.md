# KestrelBeam city data

Two areas of 56 km east to west and 43 km north to south, one above the other. KestrelBeam opens either. The simulator, the station's 3D map and the Python camera use the squares of 8 × 8 km round their launch points.

| Folder | Holds |
| --- | --- |
| `north-county` | San Onofre and Camp Pendleton, Oceanside, Vista, Carlsbad, San Marcos, Escondido, Valley Center, Encinitas, Rancho Santa Fe, Solana Beach and Rancho Bernardo |
| `san-diego` | Del Mar, Torrey Pines, La Jolla, Mira Mesa, Miramar, Poway, Santee, Mission Bay, downtown and the bay, Coronado, La Mesa, National City, Chula Vista and Otay Ranch |
| `around` | The land 20 km round both, in one coarse photo without buildings |

Both lie on one plane of true metres, a transverse Mercator map with its middle at 32.9903° N, 117.2615° W, where the two areas meet. A position is metres east and north of the middle of its area. Heights are metres above NAVD 88.

An area is cut into 56 × 43 tiles of 1 km. RRCC in a file's name is the tile's row and column, from the north-west.

| File | Holds | Source |
| --- | --- | --- |
| `photo-RRCC.avif` | The aerial photo of a tile, 0.6 m per pixel. Tiles with fewer than 100 buildings, no shore and no landmark have none, to keep the site under the 1 GB that GitHub Pages takes | The 2024 [NAIP files](https://planetarycomputer.microsoft.com/dataset/naip) |
| `far-RRCC.avif` | The same photo at half size, for every tile but the open sea. The page fetches those within 5 km, the nearest first | |
| `mid-RRCC.avif` | 4 × 4 tiles at 3.9 m per pixel, for what is up to 15 km off. Rows and columns count in fours | |
| `whole.webp` | The whole area at 14 m per pixel, for what is further off or has not loaded yet. `whole-small.webp` shows until it arrives | |
| `height.i16` | Ground heights in decimetres, 50 m apart: 1,121 × 861, row by row from the north-west corner | [USGS 3DEP](https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer) |
| `city.bin` | What shows from far off, in squares of 2 km: buildings over 14 m, the stand-ins for landmarks, bridge decks and street lights | Lidar, photos, Overture Maps and OpenStreetMap |
| `block-RRCC.bin` | A tile's low buildings, boats, trees and parked cars, the loops along real streets and footpaths that moving cars and people follow, its ground 10 m apart, and its shore 2.5 m apart. The page fetches those within 5 km, those ahead before those behind, and frees them when the view has moved on | The same |
| `detail-RRCC.bin` | A tile's roads as ribbons with their lanes, car parks, what stands along them, barriers, and the text of freeway signs. The page fetches the 12 nearest within 1.5 km | OpenStreetMap, Overture Maps and the lidar |
| `landmarks.bin` | Detailed models of the landmarks | [Modelled by hand](../../../../tools/beam_landmarks/) on the lidar, the photos and the mapped outlines |
| `water.png` | The sea, the bays and the lakes, 20 m per pixel | Overture Maps and OpenStreetMap |
| `site.json` | The latitude and longitude of the middle, the size, and a digit for each tile: 0 open sea, 1 without a sharp photo, 2 with one | |

`props.bin`, beside the folders, holds the lamps, signals, signs, poles, boats and lorry that stand in many places, in the format of `landmarks.bin`.

The `.bin` files are deflated and hold 16-bit words after a head of 32-bit counts. [`pack()` and `write()`](../../../../tools/build_beam_city.py) write them. [`beam-area.ts`](../../beam-area.ts) reads them for the KestrelBeam page, which does not load the flight engine, and [`city.cpp`](../../../../src/city.cpp) for the Python camera ([`city.py`](../../../../tools/kestrel_tools/city.py)). `city.cpp` also gives the ground station and the Drone Simulator the outlines that their flights can hit. [`build_beam_detail.py`](../../../../tools/build_beam_detail.py) writes the detail, and [`beam-detail.ts`](../../beam-detail.ts) reads it.

## How the city is made

- **Buildings.** Footprints come from [Overture Maps](https://docs.overturemaps.org/guides/buildings/), release 2026-12-16. Heights come from the USGS lidar surveys `CA_SanDiegoQL2_2014` and `CA_SanDiego_2015_C17_1`, read from the [public point cloud](https://registry.opendata.aws/usgs-lidar/), and on the coast of Camp Pendleton from the 2016 [West Coast El Niño survey](https://planetarycomputer.microsoft.com/dataset/3dep-lidar-dsm). Where the lidar shows a tower on a podium or plant rooms on a roof, the footprint is split into both.
- **Pitched roofs.** Where the lidar returns over a small house rise to a ridge, it gets a hipped roof of that height over its bounding rectangle.
- **Landmarks.** Buildings, bridges, piers and ships have models of their own, among them USS Midway and its aircraft, the Coronado Bridge, downtown's towers, Balboa Park, the Giant Dipper, Geisel Library, Snapdragon Stadium, the towers of UTC, SeaWorld, the zoo, Legoland, the Del Mar racetrack, the campuses, Mission San Luis Rey and the domes of San Onofre. Each takes the place of what the survey made of it, and of the ship or bridge that the photo shows on the water. Positions, outlines and heights are measured where there is lidar. Where there is none, as at Hotel del Coronado, heights come from published figures or are estimates. Windows, ornament and colors are drawn from what the buildings look like and are not surveyed. The two coasters' tracks are OpenStreetMap's, at the heights the lidar measured.
- **Bases, airfields and ships.** Miramar, North Island, Naval Base San Diego, Point Loma, Coronado, the Recruit Depot and Camp Pendleton have their aircraft, ships, hangars, piers and cranes, and the civil airports their airliners and light aircraft. Nearly all stand where the 2024 photo shows them, turned as they are there, as types and not as named ships or aircraft: hull numbers are examples. Some is made up: the jets on the carrier's deck, the Coast Guard's helicopters, the vehicles on the piers, and the airliners at the new Terminal 1, which was a building site in the photo. Where the photo cannot tell two types apart they take turns. The heights of hangars are estimates.
- **Towers without a name.** Every other tower over 30 m gets facades, balconies and a roof in the style of its height and shape. Its outline and height are surveyed, the rest is made up.
- **Boats and docks.** Pale, compact shapes that the photo shows on the water near land are raised out of it. In marinas, the boats are read off the photo along each mapped dock. From close by each is one of four models, scaled to the length in the photo.
- **Roads.** Each road is drawn over the photo out to about a kilometre, along its line in [OpenStreetMap](https://www.openstreetmap.org/), with the lanes, turn arrows, one-way directions and bridges mapped there. Where the map gives no number of lanes, it is the usual one for that class of road. Lane widths, shoulders, kerbs, stop lines, worn tracks and cracks follow common practice and are not surveyed. How light the asphalt or concrete is comes from the photo. The page paints a tile's roads from above into a texture that holds, for each spot, its distance across and along the road, and the ground's shader draws the lines from that, so they stay sharp up close.
- **Signs, signals and poles.** Traffic signals, power poles, pylons, hydrants and bus stops stand where the map has them, and wires hang between the poles. The masts of signals, stop signs, lamps and the concrete between a freeway's two halves are placed by rule along the mapped roads. The green signs show the map's destinations and exit numbers.
- **Car parks.** Marked places run along the mapped aisles. Which are taken is made up.
- **Freeway traffic.** Its spacing and speed are made up. It is only drawn: the simulator's cameras do not see it.
- **Bridges.** Road and rail lines marked as bridges take their deck height from the lidar. Their piers are drawn and are not surveyed.
- **Trees.** Each tree is a peak in the lidar canopy that is still green in the near-infrared photo. Thin ones along a mapped power line are its wires, and are left out. Where there is no lidar, trees are placed on rough green spots in the photo and their heights are guesses.
- **Street lights and parked cars.** They follow the mapped roads. Their positions are illustrative.
- **Traffic and people.** Each loop leaves a junction at random and comes back the quickest way, by the map's connections, one-way streets and speed limits. Cars use the roads, and people the footpaths and the sides of quiet streets. Who is where is made up.
- **Land outside the areas.** NAIP again, at 30 m per pixel. South of the border and out at sea, where NAIP stops, it is a 2024 [Sentinel-2](https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a) picture in matching colors.

## Limits

- The public lidar leaves out Miramar, the Navy's bases round the bay and the west of Camp Pendleton away from the coast. There, and for buildings newer than 2015, heights come from the map data, or default to 6 m where the map has none.
- The photos have 0.6 m of real detail. Closer in, windows, doors, wall colours, roof courses and the grain of the ground are generated. Tall towers lean in the photos, so their roofs are plain.
- In the simulator every building is a block with a flat roof at its highest point, and a landmark is a few such blocks in its shape. They are in `city.bin`, marked so that the page does not draw them. Trees, street lights and cars are drawn but not solid, and courtyards are filled in.

## Licences

USGS photos, terrain and lidar are in the public domain. The buildings, streets and water contain data from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and Microsoft through the Overture Maps Foundation, available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). `around` contains modified Copernicus Sentinel data 2024.

[Build script](../../../../tools/build_beam_city.py). `python tools/build_beam_city.py CACHE_FOLDER san-diego` rebuilds one area, and `--keep-pictures` rebuilds it without its photos, which is enough after a change to a landmark. `python tools/build_beam_detail.py CACHE_FOLDER san-diego` then draws its roads.
