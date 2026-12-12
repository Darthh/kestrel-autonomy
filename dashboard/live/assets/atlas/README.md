# Survey field maps

Six field maps cover San Diego County. Emerald Bay provides a Sierra Nevada comparison. Each image covers approximately 4.3 km on each side. Each base marker represents a simulated launch point. Select **OpenStreetMap** under **Layers** for a wider street map with administrative boundaries. [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)

- **Aerial imagery** comes from the USGS NAIP Plus orthophoto service. The local natural-color images are resampled to about 1.7 m per pixel. Imagery dates can differ across mosaic seams. [USGS NAIP Plus](https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer)
- **Ground elevation** comes from USGS 3DEP. Each local grid contains 385 × 385 pixel-centred samples, roughly 11 m apart. Samples are stored in decimetres, bilinearly interpolated for readouts and referenced to NAVD 88. Offshore values reflect the elevation service's reference surface. The 3D surface uses an orthographic camera and physical vertical scale. [USGS 3DEP elevation service](https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer) · [USGS DEM specifications](https://pubs.usgs.gov/tm/11b9/tm11B9.pdf)
- **Water boundaries** use 2024 Census TIGER/Line area-water polygons. The mapped shoreline and the water visible in an aerial image can differ with reservoir levels and data vintage. The topographic colors and 20 m contours are derived locally from elevation. [Census TIGER/Line area water](https://www2.census.gov/geo/tiger/TIGER2024/AREAWATER/)

Each site's JSON records the WGS 84 launch coordinates and exact Web Mercator image bounds. The optional builder downloads the public source data and regenerates the packaged assets. [Build script](../../../../tools/build_survey_atlas.py)
