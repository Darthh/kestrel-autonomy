# Kramatorsk and Bakhmut practice map

Ukraine Sim flies over a 40,000 m square of Donetsk Oblast, Ukraine: from Kramatorsk in the north west to Bakhmut in the east, with their villages, fields, chalk hills and lakes. Local east and north are relative to the centre (UTM zone 37N, 408920 E, 5387400 N). The edges are 20,000 m from the centre. The compass uses grid north and distances use projected metres.

`tools/build_flight_map.py` builds everything here, with the mechanics that KestrelBeam uses for San Diego: real building outlines, hipped roofs and bridges in the section format of `beam-model.ts`. San Diego also has open 0.3 m aerial photos and laser scans. Neither exists here, so the ground and the heights come from other sources.

## Sources

- **Buildings, streets, paths, railways, water, land use, fences and names**: [Overture Maps](https://docs.overturemaps.org/attribution/), release 2026-12-16.0. © OpenStreetMap contributors and Microsoft, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The buildings and streets in the `tile-RRCC.bin` files and the place names in `pilot-model.ts` are derived from this database and available under the same licence.
- **Ground photo**: [Sentinel-2 Level-2A](https://registry.opendata.aws/sentinel-2-l2a-cogs/) true colour from 27 July 2021, tiles 37U CP, CQ, DP and DQ. 10 m pixels, sharpened to 2.5 m along their edges. Contains modified Copernicus Sentinel data (2021).
- **Terrain**: [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/), resampled to 1281 × 1281 vertices, 31.25 m apart. The builder takes out the bumps that buildings and woods leave in it.
- **Land cover**: [ESA WorldCover 2021 v200](https://doi.org/10.5281/zenodo.7254221), Zanaga et al., 2022, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Reprojected onto a 10 m grid. © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.

- **Front line**: the edge of the ground that Russian troops held in December 2026, traced by eye from a picture of [liveuamap.com](https://liveuamap.com/). It is right to about 200 m on that day, and a guess in the southernmost 2 km. It is in `pilot-strike.ts`, with the places where the mission may put a launcher, which are made up.

## Real and made up

| Real | Estimated | Made up |
| --- | --- | --- |
| Outlines and places of 187,729 buildings and 200 bridges | Heights without a mapped number of floors: from the neighbours, the kind of building and the terrain model | Facades, roof materials, balconies and colours |
| Lines of streets, paths, railways and shores | Widths and surfaces of streets, from their class | Lane markings and wear |
| Names, hills, fields and their colours in July 2021 | Where woods and garden trees grow, to 10 m | Each single tree, tuft of grass and flower |
| Mapped fences and walls | Pitched roofs, from size and shape | Fences along cottage streets, and the landing pad |

The map is a historical approximation for flight practice, from before the full-scale invasion. Bakhmut and other towns have been destroyed since, and are shown as they were. The map says nothing about the state of any building today and must not be used to navigate or to plan a real flight. The names cover settlements, districts, parks, waters and hills only.

## Files

The `.bin` files are gzip-compressed and little-endian. Rows run from north to south.

- `fields-preview.webp`: the whole map, 2,000 × 2,000 pixels. It shows until the sharp photos arrive, and beyond them.
- `photo-RRCC.webp`: the sharp photo of one 2 km tile, 800 × 800 pixels. RR is the tile's row from the north and CC its column from the west, 00 to 19.
- `overview.bin`: the heights of the whole map in signed 16-bit decimetres, every eighth vertex. They hold until a tile brings its own.
- `tile-RRCC.bin`: everything else about the same tile, in 16-bit words:
  1. Its heights in signed decimetres, with those of all four edges.
  2. One byte per 10 m cell for what grows there. WorldCover classes, plus 11 (a tree would stand in a street or house) and 12 (a garden tree).
  3. Its buildings, fences and bridges. An index of 1 km blocks, then the sections of `beam-model.ts` for each.
  4. An index of the same blocks, then the shapes that `pilot-ground.ts` paints.

The simulator starts with the overview, the small photo and the tiles round the first start. It then loads the tiles round the camera, the nearest first and those ahead before those behind.

To rebuild, install the packages named at the top of `tools/build_flight_map.py` and run `python tools/build_flight_map.py CACHE_DIRECTORY`. It downloads about 1.4 GB.

## Elevation notices

Terrain produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.
