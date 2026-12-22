# KestrelBeam city data

KestrelBeam shows a 5,000 × 5,000 m square of San Diego centred on 32.7089° N, 117.1620° W. It holds downtown, the bay, the whole Coronado Bridge and the southern part of Balboa Park. Distances are metres on the WGS 84 ellipsoid and heights are metres above NAVD 88.

| File | Holds | Source |
| --- | --- | --- |
| `photo-RC.webp` | 16 aerial photos, row R and column C from the north-west, 0.61 m per pixel | [USGS NAIP Plus](https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer) |
| `height.i16` | 513 × 513 ground heights in decimetres, about 10 m apart | [USGS 3DEP](https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer) |
| `city.bin` | Buildings, bridge decks, trees and street lights, packed in 16-bit words | Lidar, Overture Maps and OpenStreetMap |
| `water.png` | The bay and ponds | Overture Maps and OpenStreetMap |
| `site.json` | Bounds in EPSG:3857 and the number of records in `city.bin` | |

## How the city is made

- **Buildings.** Footprints come from [Overture Maps](https://docs.overturemaps.org/guides/buildings/), release 2026-12-16. Heights come from the 2014 USGS lidar survey `CA_SanDiegoQL2_2014`, read from the [public point cloud](https://registry.opendata.aws/usgs-lidar/). Where the lidar shows a tower on a podium, the footprint is split into both.
- **Bridges.** Road and rail lines marked as bridges take their deck height from the lidar. Piers are drawn every 40 m and are not surveyed.
- **Trees.** Each tree is a peak in the lidar canopy that is still green in the near-infrared photo.
- **Street lights.** Lights are spaced 34 m apart along mapped roads. Their positions are illustrative.
- **Land outside the square.** This is the Mission Bay [survey field map](../atlas/README.md), at about 10 m per pixel, without buildings.

## Limits

- The public lidar leaves out several tiles on the waterfront, about 19% of the land. There, and for buildings newer than 2014, heights come from the map data, or default to 6 m where the map has none. Those tiles have no trees.
- Windows, wall colours and lit rooms are generated. Only the roofs and the ground show real photos, and tall towers lean in the photo, so their roofs are plain.
- This is a visual model. The flight simulator does not use it for collision, radio or camera calculations.

## Licences

USGS photos, terrain and lidar are in the public domain. `city.bin` and `water.png` contain data from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) and Microsoft through the Overture Maps Foundation, available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).

[Build script](../../../../tools/build_beam_city.py)
