# KestrelBeam city data

Two areas of 56 km east to west and 43 km north to south, one above the other, and [Florida Sim](#florida-sim) and [Hormuz Sim](#hormuz-sim), which are far larger. KestrelBeam opens any of them. The simulator, the station's 3D map and the Python camera use the squares of 8 × 8 km round their launch points.

| Folder | Holds |
| --- | --- |
| `north-county` | San Onofre and Camp Pendleton, Oceanside, Vista, Carlsbad, San Marcos, Escondido, Valley Center, Encinitas, Rancho Santa Fe, Solana Beach and Rancho Bernardo |
| `san-diego` | Del Mar, Torrey Pines, La Jolla, Mira Mesa, Miramar, Poway, Santee, Mission Bay, downtown and the bay, Coronado, La Mesa, National City, Chula Vista and Otay Ranch |
| `around` | The land 20 km round both, in one coarse photo without buildings |

Both lie on one plane of true metres, a transverse Mercator map with its middle at 32.9903° N, 117.2615° W, where the two areas meet. A position is metres east and north of the middle of its area. Heights are metres above NAVD 88.

An area is cut into 56 × 43 tiles of 1 km. RRCC in a file's name is the tile's row and column, from the north-west.

| File | Holds | Source |
| --- | --- | --- |
| `photo-RRCC.avif` | The aerial photo of a tile, 0.6 m per pixel. Tiles with fewer than 100 buildings, no shore and no landmark have none, to keep the site small | The 2024 [NAIP files](https://planetarycomputer.microsoft.com/dataset/naip) |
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

`props.bin`, beside the folders, holds the lamps, signals, signs, poles, boats and lorry that stand in many places, and the balconies, porches and the like of [Florida Sim's towns](#florida-sim), in the format of `landmarks.bin`.

The `.bin` files are deflated and hold 16-bit words after a head of 32-bit counts. [`pack()` and `write()`](../../../../tools/build_beam_city.py) write them. [`beam-area.ts`](../../beam-area.ts) reads them for the KestrelBeam page, which does not load the flight engine, and [`city.cpp`](../../../../src/world/city.cpp) for the Python camera ([`city.py`](../../../../tools/kestrel_tools/city.py)). `city.cpp` also gives the ground station and Ukraine Sim the outlines that their flights can hit. [`build_beam_detail.py`](../../../../tools/build_beam_detail.py) writes the detail, and [`beam-detail.ts`](../../beam-detail.ts) reads it.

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

## Florida Sim

`florida` is 280 km east to west and 336 km north to south, from Miami to Havana, on a transverse Mercator map along 81.365° W (`meridian` in `site.json`). Its middle lies 16 km west of that. `florida-around` is the sea and land 20 km round it. The files are those of the other areas, with these differences:

- **Sparse.** Nine tenths of the map is open sea and has no files. Only tiles with at least 20 buildings or a main road in Florida, 250 buildings in Cuba (fewer round Havana and Varadero), a long runway or a landmark have `far`, `block` and `detail` files of their own. Other land, such as the Everglades, has a digit 3 in `site.json` and shows in the photo of 4 km only. The number of files matters because Cloudflare's free plan takes 20,000 for a site.
- **Detail** files hold 2 × 2 tiles each (`together` in `site.json`): first the four sizes in 32-bit counts, 0 for a tile without, and then the tiles. Their names count in twos.
- **Names** have three digits for the row and three for the column.
- **`height.i16`** has a point every 200 m (`step` in `site.json`), and the whole area's photo and water are 62.5 m and 80 m a pixel. Tiles bring their own ground and shore, as elsewhere.

| What | Source |
| --- | --- |
| Photos of Florida | NAIP of October and November 2025, through [Planetary Computer](https://planetarycomputer.microsoft.com/dataset/naip); 2021 to 2023 where that is missing |
| Photos of Cuba and the sea | [Sentinel-2](https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a), 10 m a pixel. On Cuban tiles the mapped roads and roofs are painted over it in made-up colours, because no free photo is sharper |
| Ground | USGS 3DEP in Florida, the [Copernicus DEM](https://planetarycomputer.microsoft.com/dataset/cop-dem-glo-30) in Cuba, smoothed to take its houses and woods out |
| Buildings, roads and water | Overture Maps and OpenStreetMap |
| Borders and territorial waters, `borders.json` | The [Maritime Boundaries Geodatabase](https://www.marineregions.org/) of the Flanders Marine Institute, which takes the line between the United States and Cuba from their letters of 1977 and the one between the Bahamas and Cuba from their treaty of 2011. Simplified to 40 m |
| Heights of buildings | Overture's in Florida, and where it has none a usual height for the size. In Cuba, [Google Open Buildings 2.5D](https://sites.research.google/gr/open-buildings/temporal/) of 2023, measured from satellites, good to a storey or two |

There is no lidar here. Pitched roofs are given to a share of the houses, trees in Florida are read off the infrared photo with guessed heights, and trees in Cuba stand at random where it is green. The heights of bridges are not measured either: the road runs from bank to bank at about 5 m, and rises to the published clearance at the known humps, such as the Seven Mile Bridge's. The [landmarks](../../../../tools/beam_landmarks/florida.py) are modelled by hand on mapped outlines and photos at published heights, in less detail than San Diego's. The aircraft on the ramps are types that fly there, not a record of a day.

**The towns are dressed by rule.** [`beam_dress.py`](../../../../tools/beam_dress.py) adds what no survey has to the houses and streets that the map does have, about 1.8 million things in all: balconies, covered walks, water tanks, stair huts and washing in Cuba, porches, picket fences and window units in the Keys, and awnings, rooftop air conditioners, mailboxes, bins and bushes on both sides of the strait in Florida. Each stands where the outline of the building, the street and the shore leave room for it. Which house has which is made up. The paint, shutters, boards and tin roofs are drawn by the page ([`cityFragment`](../../shaders/beam.glsl)).

**The bases.** The runways, buildings and tanks of Homestead and Boca Chica are the map's. The gear on their ramps, crews, lamps, boards and fences ([`floridabases.py`](../../../../tools/beam_landmarks/floridabases.py)) are placed on the photo or by rule.

**The port of Havana** ([`havanaport.py`](../../../../tools/beam_landmarks/havanaport.py)) has its piers, the shipyard's two basins and halls in Casablanca, the container terminal and the refinery's tanks where OpenStreetMap maps them. The ships, cranes, floating dock and process units there are made up, as no open photo is sharp enough to show them. The United States struck this shipyard on December 28, 2026. It is drawn as it was mapped before, because how much was damaged was not reliably known.

[Build script](../../../../tools/build_florida.py): `python tools/build_florida.py CACHE_FOLDER`. It downloads about 2 GB, makes 175 GB of rasters and takes about an hour. `dress` as a second word does the towns' balconies and porches again in a minute.

## Hormuz Sim

`hormuz` is 304 km on each side, round 26.03° N, 55.94° E. `hormuz-around` is the sea and land 20 km round it. [`build_hormuz.py`](../../../../tools/build_hormuz.py) aims the script of Florida Sim at it and builds all of it the way Cuba is built there: on the satellite's 10 m a pixel, with the mapped roads and roofs painted over it. The files are Florida Sim's, with these differences:

- **`height.bin`** takes the place of `height.i16` (`steps` in `site.json`): a point every 100 m, as steps from its neighbours, deflated. Above 20 m heights are rounded to the metre.
- **The photos of 4 km** have 512 pixels a side where nobody lives.

| What | Source |
| --- | --- |
| Photos | The red, green and blue bands of [Sentinel-2](https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a) from March 18 and 20, 2025. The shadows of towers are taken out of the plain by the coast |
| Ground | The [Copernicus DEM](https://planetarycomputer.microsoft.com/dataset/cop-dem-glo-30), 30 m. In the plains its towers and houses are smoothed out. In the mountains it stays as it is |
| Buildings, roads and water | Overture Maps and OpenStreetMap |
| Heights of buildings | The map's for 32,000 buildings in Dubai, among them nearly all towers. Others get that of mapped neighbours of like size, or a usual height |
| Borders and territorial waters | The [Maritime Boundaries Geodatabase](https://www.marineregions.org/) |

**Made-up houses.** Open maps have 6,800 buildings in Bandar Abbas, a city of half a million, and lack whole quarters in the Emirates and Oman. [`hormuz_infill.py`](../../../../tools/hormuz_infill.py) adds 588,000 plain houses along the residential streets that are mapped: in Iran where those lie as close as in a town, and elsewhere where the satellite sees houses that the map does not have. Their outlines and heights are made up.

**Roofs** take their colours from the satellite, which shows one in about one to three pixels: what differs from its surroundings is the roof's. Ten villa communities, such as the Springs, Jumeirah Islands and Arabian Ranches, have hipped roofs of tiles in the colour that photos show.

**Landmarks** ([`hormuz.py`](../../../../tools/beam_landmarks/hormuz.py) and [`dubai.py`](../../../../tools/beam_landmarks/dubai.py)) are modelled by hand after photos, on mapped outlines at published heights. Other towers over 80 m get one of 16 looks by rule, out of those that are usual in their district. Every mosque on the map has domes and minarets, whose colours and number are made up. The airliners stand at the mapped gates and the cranes where OpenStreetMap has them. Ships, dhows and containers are made up, and so are the boats in the marinas and the rows of palms. `fleet.bin` holds the tankers, their wake and the missile, which the page moves ([`beam-tankers.ts`](../../beam-tankers.ts)).

**Steep ground throws no shadow** here, as the cells of the ground would show in it. Its slopes are lit by the way they face.

`python tools/build_hormuz.py CACHE_FOLDER` rebuilds it: about 6 GB of downloads, 120 GB of rasters that can go afterwards, and about 40 minutes.

## Bundles

The repository has a file for each tile, 31,000 in all. Cloudflare's free plan takes 20,000, so [`bundles.py`](../../../../tools/kestrel_tools/bundles.py) packs them into 10,700 when the site is built:

- **`tile-RRCC.bin`** holds a tile's `block` and `far`, which are always wanted together, so that this costs no one a byte. For Florida Sim and Hormuz Sim it holds those of 2 × 2 tiles.
- **`detail`** comes in 2 × 2, and for the two large maps so do `photo` and `mid` (4 × 4 for Hormuz Sim's `mid`).

More neighbours in one file would make fewer files, but the page would load more than is in sight: with 2 × 2 of San Diego's tiles the first view takes a third more. `bundles` in the site's `site.json` says how many tiles each holds.

## Licences

USGS photos, terrain and lidar are in the public domain. The buildings, streets and water contain data from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and Microsoft through the Overture Maps Foundation, available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). `around` contains modified Copernicus Sentinel data 2024, `florida` and `florida-around` contain modified Copernicus Sentinel data 2023 to 2026, and `hormuz` and `hormuz-around` contain modified Copernicus Sentinel data 2025. The ground of Cuba and of Hormuz Sim was produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved. Its building heights come from Open Buildings 2.5D Temporal by Google, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The sea borders come from the Flanders Marine Institute, Maritime Boundaries Geodatabase, as of December 2026, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), cut to the map and simplified.

[Build script](../../../../tools/build_beam_city.py). `python tools/build_beam_city.py CACHE_FOLDER san-diego` rebuilds one area, and `--keep-pictures` rebuilds it without its photos, which is enough after a change to a landmark. `python tools/build_beam_detail.py CACHE_FOLDER san-diego` then draws its roads.
