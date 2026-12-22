# KestrelBeam city data

KestrelBeam shows five squares of 8,000 × 8,000 m. The flight simulator and the station's 3D map use the same files.

| Folder | Centre | Holds |
| --- | --- | --- |
| `san-diego` | 32.7089° N, 117.1620° W | Downtown, the bay and the whole Coronado Bridge, from the airport and Balboa Park in the north to Hotel del Coronado in the south |
| `mission-bay` | 32.7760° N, 117.2182° W | The bay and Fiesta Island, SeaWorld, Mission Beach, Pacific Beach, Ocean Beach Pier and Old Town |
| `la-jolla` | 32.8610° N, 117.2470° W | La Jolla, Mount Soledad, La Jolla Shores, UC San Diego, the Salk Institute and University City |
| `miramar` | 32.8800° N, 117.1430° W | The air station, Miramar Road and the south of Mira Mesa |
| `oceanside` | 33.2050° N, 117.3600° W | The pier, the harbor and downtown, inland to the airport and Mission San Luis Rey |

Distances are metres on the WGS 84 ellipsoid and heights are metres above NAVD 88.

| File | Holds | Source |
| --- | --- | --- |
| `photo-RC.webp` | 49 aerial photos, row R and column C from the north-west, 0.56 m per pixel. The page fetches the few around the view | [USGS NAIP Plus](https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer) for San Diego and Mission Bay, and the 2024 [NAIP files](https://planetarycomputer.microsoft.com/dataset/naip) for the others |
| `far-RC.webp` | The same photos at half size, for the whole square | |
| `height.i16` | 801 × 801 ground heights in decimetres, 10 m apart | [USGS 3DEP](https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer) |
| `city.bin` | Buildings, boats, bridge decks, trees, street lights and parked cars, packed in 16-bit words | Lidar, photos, Overture Maps and OpenStreetMap |
| `landmarks.bin` | Detailed models of the landmarks, compressed | [Modelled by hand](../../../../tools/beam_landmarks/) on the lidar, the photos and the mapped outlines |
| `streets.bin` | 600 closed loops along real streets and footpaths, with the speed at every point, for the cars and people that move | Overture Maps and OpenStreetMap |
| `water.png` | The bay, the ocean and ponds | Overture Maps and OpenStreetMap |
| `site.json` | Bounds in EPSG:3857 and the number of records in `city.bin` | |

## How the city is made

- **Buildings.** Footprints come from [Overture Maps](https://docs.overturemaps.org/guides/buildings/), release 2026-12-16. Heights come from the 2014 USGS lidar survey `CA_SanDiegoQL2_2014`, read from the [public point cloud](https://registry.opendata.aws/usgs-lidar/). Where the lidar shows a tower on a podium or plant rooms on a roof, the footprint is split into both.
- **Pitched roofs.** Where the lidar returns over a small house rise to a ridge, it gets a hipped roof of that height over its bounding rectangle.
- **Landmarks.** About 140 buildings, bridges, piers and ships have models of their own, among them USS Midway and its aircraft, the Coronado Bridge, downtown's towers, Balboa Park, the Giant Dipper, Geisel Library and Mission San Luis Rey. Each takes the place of what the survey made of it, and of the ship or bridge that the photo shows on the water. Positions, outlines and heights are measured where there is lidar. Where there is none, as at Hotel del Coronado, heights come from published figures or are estimates. Windows, ornament and colors are drawn from what the buildings look like and are not surveyed. The two coasters' tracks are OpenStreetMap's, at the heights the lidar measured.
- **Boats and docks.** Pale, compact shapes that the photo shows on the bay are raised out of the water. Boats packed side by side stay flat.
- **Bridges.** Road and rail lines marked as bridges take their deck height from the lidar. Their asphalt, lane markings and piers are drawn and are not surveyed.
- **Trees.** Each tree is a peak in the lidar canopy that is still green in the near-infrared photo. Where there is no lidar, trees are placed on rough green spots in the photo and their heights are guesses.
- **Street lights and parked cars.** They follow the mapped roads. Their positions are illustrative.
- **Traffic and people.** Each loop leaves a junction at random and comes back the quickest way, by the map's connections, one-way streets and speed limits. Cars use the roads, and people the footpaths and the sides of quiet streets. Who is where is made up.
- **Land outside the square.** This is the [survey field map](../atlas/README.md) round it, at about 10 m per pixel, without buildings.

## Limits

- The public lidar leaves out whole tiles. In San Diego they are on the waterfront and around the naval bases, about 36% of the land. At Miramar they cover the air station, and at Oceanside the Marine base. There, and for buildings newer than 2014, heights come from the map data, or default to 6 m where the map has none.
- The photos have 0.6 m of real detail. Closer in, windows, doors, wall colours, roof courses and the grain of the ground are generated. Tall towers lean in the photos, so their roofs are plain.
- In the simulator every building is a block with a flat roof at its highest point, and a landmark is a few such blocks in its shape. They are in `city.bin`, marked so that the page does not draw them. Trees, street lights and cars are drawn but not solid, and courtyards are filled in.

## Licences

USGS photos, terrain and lidar are in the public domain. `city.bin`, `streets.bin` and `water.png` contain data from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and Microsoft through the Overture Maps Foundation, available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).

[Build script](../../../../tools/build_beam_city.py). `python tools/build_beam_city.py CACHE_FOLDER mission-bay` rebuilds one city, and `--keep-pictures` rebuilds it without its photos, which is enough after a change to a landmark.
