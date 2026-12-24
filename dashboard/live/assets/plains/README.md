# Kramatorsk practice map

The Drone Simulator flies over a 20,000 m square of Donetsk Oblast, Ukraine: the city of Kramatorsk with its villages, fields, chalk hills and lakes. Local east and north are relative to the centre, Myru Square (UTM zone 37N, 395920 E, 5399400 N). The edges are 10,000 m from the centre. The compass uses grid north and distances use projected metres.

`tools/build_flight_map.py` builds everything here, with the mechanics that KestrelBeam uses for San Diego: real building outlines, hipped roofs and bridges in the section format of `beam-model.ts`. San Diego also has open 0.3 m aerial photos and laser scans. Neither exists for Kramatorsk, so the ground and the heights come from other sources.

## Sources

- **Buildings, streets, paths, railways, water, land use, fences and names**: [Overture Maps](https://docs.overturemaps.org/attribution/), release 2026-12-16.0. © OpenStreetMap contributors and Microsoft, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The `city-RC.bin` files, `ground.bin` and the place names in `pilot-model.ts` are derived from this database and available under the same licence.
- **Ground photo**: [Sentinel-2 Level-2A](https://registry.opendata.aws/sentinel-2-l2a-cogs/) true colour from 27 July 2021, tiles 37U CP, CQ, DP and DQ. 10 m pixels, sharpened to 2.5 m along their edges. Contains modified Copernicus Sentinel data (2021).
- **Terrain**: [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/), resampled to 641 × 641 vertices, 31.25 m apart. The builder takes out the bumps that buildings and woods leave in it.
- **Land cover**: [ESA WorldCover 2021 v200](https://doi.org/10.5281/zenodo.7254221), Zanaga et al., 2022, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Reprojected onto a 10 m grid. © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.

## Real and made up

| Real | Estimated | Made up |
| --- | --- | --- |
| Outlines and places of 74,653 buildings and 83 bridges | Heights without a mapped number of floors: from the neighbours, the kind of building and the terrain model | Facades, roof materials, balconies and colours |
| Lines of streets, paths, railways and shores | Widths and surfaces of streets, from their class | Lane markings and wear |
| Names, hills, fields and their colours in July 2021 | Where woods and garden trees grow, to 10 m | Each single tree, tuft of grass and flower |
| Mapped fences and walls | Pitched roofs, from size and shape | Fences along cottage streets, and the landing pad |

The map is a historical approximation for flight practice, from before the full-scale invasion. It says nothing about the state of any building today and must not be used to navigate or to plan a real flight. The names cover settlements, districts, parks, waters and hills only.

## Files

The `.bin` files are gzip-compressed and little-endian. Rows run from north to south.

- `fields-preview.webp`: the whole map, 2,000 × 2,000 pixels. It shows until the sharp photos arrive, and beyond them.
- `photo-RC.webp`: the sharp photo of one 2 km tile, 800 × 800 pixels. R is the tile's row from the north and C its column from the west, 0 to 9.
- `surface.bin`: signed 16-bit decimetres.
- `cover.bin`: one byte per 10 m cell. WorldCover classes, plus 11 (a tree would stand in a street or house) and 12 (a garden tree).
- `city-RC.bin`: the buildings, fences and bridges of the same tiles, in 16-bit words. An index of 1 km blocks, then the sections of `beam-model.ts` for each.
- `ground.bin`: 16-bit words. An index of the same blocks, then the shapes that `pilot-ground.ts` paints.

The simulator starts with the buildings round the first start and the small photo. It then loads the tiles round the camera, the nearest first and those ahead before those behind.

To rebuild, install the packages named at the top of `tools/build_flight_map.py` and run `python tools/build_flight_map.py CACHE_DIRECTORY`. It downloads about 1.3 GB.

## Elevation notices

Terrain produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.
