# Eastern plains practice map

The Drone Simulator uses a 50,000 m square of Kharkiv Oblast, Ukraine. Local east and north are relative to the centre of the square in UTM zone 37N. The compass uses grid north. The edges are 25,000 m from the centre. Distances use projected metres.

- [Sentinel-2 Level-2A](https://registry.opendata.aws/sentinel-2-l2a-cogs/) true colour from 29 August 2021, scene `S2B_37UCQ_20210829_0_L2A`. Cropped to 5,000 × 5,000 cells at 10 m spacing, encoded as WebP and shaded in the renderer. Contains modified Copernicus Sentinel data (2021).
- [Copernicus DEM GLO-30](https://registry.opendata.aws/copernicus-dem/) surface elevations, resampled to 1,601 × 1,601 vertices at 31.25 m spacing. The collision surface and renderer use the same triangle diagonals. The surface can include vegetation and structures.
- [ESA WorldCover 2021 v200](https://doi.org/10.5281/zenodo.7254221), Zanaga et al., 2022, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Land classes cropped and reprojected onto the 10 m grid. © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium.

- Settlement names and points © [GeoNames](https://download.geonames.org/export/dump/) contributors, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The 24 selected entries in `pilot-model.mjs` retain their GeoNames IDs. The Ukraine extract (`UA.zip`) supplies Ukrainian names and Latin spellings. Project each WGS84 point to EPSG:32637, subtract the map centre (327000 E, 5460000 N), and round to the nearest metre. The two route villages are also listed in the [local municipal directory](https://balakleyamer.gov.ua/structure/).

The terrain is a historical approximation for flight practice. Settlement markers indicate localities. The roads, buildings, fences, landing pads, trees and crops are generated. Rooftop starts use the nearest eligible scenery grid centre, within 15 m of the settlement point. Individual rooftops, obstacles and landing conditions cannot be inferred from this simulation. Water coverage follows land classes and can differ from the satellite scene.

The original cottage models draw on photographic references for hipped roofs, painted gates, timber window frames and brickwork. Examples include [Dmytrashkivka](https://commons.wikimedia.org/wiki/File:Dmytrashkivka_13.jpg), [village homes in 2021](https://commons.wikimedia.org/wiki/File:%D0%92%D0%BE%D0%BB%D0%BA%D0%BE%D0%B4%D0%B0%D0%B5%D0%B2%D0%BE,_2021,_01.jpg), [Rodnykivka](https://commons.wikimedia.org/wiki/File:%D0%A0%D0%BE%D0%B4%D0%BD%D0%B8%D0%BA%D1%96%D0%B2%D0%BA%D0%B0_01.jpg) and [Borova](https://commons.wikimedia.org/wiki/File:Borova_Post_Office_side_view.JPG). The photos are references only.

The dashboard ships the three processed grids. To rebuild, install NumPy, requests and rasterio with WebP support and run `python tools/build_flight_map.py CACHE_DIRECTORY`. The two `.bin` resources contain gzip-compressed north-first rows of signed little-endian 16-bit decimetres for elevation and unsigned bytes for land classes.

## Elevation notices

Terrain produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.

The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.
