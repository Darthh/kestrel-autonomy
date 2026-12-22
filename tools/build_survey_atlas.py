"""Rebuild the ground-station field maps. Requires numpy, Pillow, pyshp, lerc and requests.

Run python tools/build_survey_atlas.py DIRECTORY to cache the original public rasters and
county water polygons in DIRECTORY. The dashboard build uses the checked-in derivatives.
"""
import argparse
import hashlib
import io
import json
import math
import time
import zipfile
from pathlib import Path

import lerc
import numpy as np
import requests
import shapefile
from PIL import Image, ImageChops, ImageDraw, ImageFilter


DEST = Path(__file__).resolve().parents[1] / "dashboard/live/assets/atlas"
R = 6378137
EXTENT = 32000   # m on each side: room for the survey lanes and turns of jet aircraft presets
PHOTO = 8192     # px of photo fetched from NAIP; saved at 6144 (about 5 m per pixel)
TILES = 4        # fetched as TILES x TILES exports
SAMPLES = 1025   # elevation samples per side (about 31 m apart)
SITES = {
    "mission-bay": ((32.7760, -117.2182), (32.7733, -117.2177), ("06073",)),
    "torrey-pines": ((32.9194, -117.2530), (32.9168, -117.2572), ("06073",)),
    "san-elijo": ((33.0115, -117.2744), (33.0084, -117.2741), ("06073",)),
    "hodges": ((33.0711, -117.0864), (33.05935, -117.0910), ("06073",)),
    "borrego": ((33.2599, -116.2335), (33.2569, -116.2334), ("06073", "06065", "06025")),
    "emerald": ((38.9519, -120.1025), (38.9484, -120.1021), ("06017", "06061", "06003", "32005", "32031", "32510")),
    "cuyamaca": ((32.9881, -116.5818), (32.9833, -116.5821), ("06073",)),
}
NAIP = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer"
ELEVATION = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer"


def mercator(lon, lat):
    return R * math.radians(lon), R * math.asinh(math.tan(math.radians(lat)))


def cached(path, url, params=None):
    if params:
        # A change to the bounds, tiling, resolution or source requires a new raster.
        request = json.dumps([url, params], sort_keys=True).encode()
        path = path.with_name(f"{path.stem}-{hashlib.sha256(request).hexdigest()[:16]}{path.suffix}")
    if not path.exists():
        for attempt in range(6):  # the imagery service times out under load now and then
            response = requests.get(url, params=params, timeout=180)
            if response.status_code < 500:
                break
            time.sleep(10 * (attempt + 1))
        response.raise_for_status()
        if not response.content.startswith((b"PK", b"Lerc2", b"\xff\xd8", b"\x89PNG")):
            raise ValueError(f"Unexpected content from {url}")
        path.write_bytes(response.content)
    return path


def water_mask(archives, bounds, size):
    west, south, east, north = bounds
    result = Image.new("L", (size, size))
    for archive in archives:
        with zipfile.ZipFile(archive) as z:
            shp = next(name for name in z.namelist() if name.endswith(".shp"))
            reader = shapefile.Reader(shp=io.BytesIO(z.read(shp)))
            for shape in reader.iterShapes():
                left, bottom = mercator(*shape.bbox[:2])
                right, top = mercator(*shape.bbox[2:])
                if left > east or right < west or top < south or bottom > north:
                    continue
                feature = Image.new("L", result.size)
                draw = ImageDraw.Draw(feature)
                geometry = shape.__geo_interface__
                parts = geometry["coordinates"]
                polygons = [parts] if geometry["type"] == "Polygon" else parts
                for rings in polygons:
                    # GeoJSON polygons list their exterior first, followed by interior rings.
                    for i, points in enumerate(rings):
                        xy = [mercator(*p[:2]) for p in points]
                        draw.polygon([((x-west)/(east-west)*size, (north-y)/(north-south)*size) for x, y in xy],
                                     fill=0 if i else 255)
                result = ImageChops.lighter(result, feature)
    return result


def shade(dem, water):
    size = water.width
    z = np.asarray(Image.fromarray(dem).resize((size, size), Image.Resampling.BILINEAR))
    dy, dx = np.gradient(z, EXTENT / size)
    light = np.clip((dx - dy + 1) / np.sqrt(3 * (dx**2 + dy**2 + 1)), -1, 1)
    colors = np.array([[93, 119, 94], [119, 138, 100], [156, 153, 112], [182, 163, 129], [202, 193, 173]])
    stops = np.linspace(z.min(), z.max(), len(colors))
    rgb = np.stack([np.interp(z, stops, channel) for channel in colors.T], axis=-1)
    rgb *= (0.8 + 0.33 * light[:, :, None])
    slope = np.sqrt(dx**2 + dy**2) * (EXTENT / size)
    for interval, strength in [(20, 0.23), (100, 0.25)]:
        distance = abs((z + interval/2) % interval - interval/2)
        ink = np.clip(1 - distance / np.maximum(0.05, slope * 0.9), 0, 1)
        rgb *= 1 - ink[:, :, None] * strength
    topo = Image.fromarray(np.uint8(np.clip(rgb, 0, 255)))
    topo.paste((51, 106, 120), mask=water)
    return topo


def build(name, site, cache):
    center, base, counties = site
    cx, cy = mercator(center[1], center[0])
    half = EXTENT / 2 / math.cos(math.radians(center[0]))
    bounds = [cx-half, cy-half, cx+half, cy+half]
    common = dict(bbox=",".join(f"{v:.6f}" for v in bounds), bboxSR=3857, imageSR=3857, f="image")
    # The photo comes as TILES x TILES pieces: one large export times out.
    tile_px, photo = PHOTO // TILES, Image.new("RGB", (PHOTO, PHOTO))
    w, s_, e, n = bounds
    for i in range(TILES):
        for j in range(TILES):
            box = [w + (e - w) * j / TILES, n - (n - s_) * (i + 1) / TILES, w + (e - w) * (j + 1) / TILES, n - (n - s_) * i / TILES]
            part = cached(cache / f"{name}-photo-{i}{j}.jpg", NAIP + "/exportImage",
                          dict(common, bbox=",".join(f"{v:.6f}" for v in box), size=f"{tile_px},{tile_px}", format="jpg",
                               compressionQuality=92, bandIds="0,1,2"))
            with Image.open(part) as im:
                photo.paste(im.convert("RGB"), (j * tile_px, i * tile_px))
    heights = cached(cache / f"{name}-dem.lerc", ELEVATION + "/exportImage",
                     dict(common, size=f"{SAMPLES},{SAMPLES}", format="lerc", pixelType="F32", lercVersion=2,
                          compressionTolerance=0.02, interpolation="RSP_BilinearInterpolation",
                          renderingRule='{"rasterFunction":"None"}'))
    # A wide map crosses county (and, at Lake Tahoe, state) lines: merge every county's water.
    water = [cached(cache / f"{county}-water.zip",
                    f"https://www2.census.gov/geo/tiger/TIGER2024/AREAWATER/tl_2024_{county}_areawater.zip")
             for county in counties]
    dest = DEST / name
    dest.mkdir(parents=True, exist_ok=True)
    photo.resize((6144, 6144), Image.Resampling.LANCZOS).save(dest / "aerial.webp", quality=78, method=6)
    error, dem, valid = lerc.decode(heights.read_bytes())
    if error or (valid is not None and not valid.all()):
        raise ValueError("DEM does not cover the site")
    if dem.shape != (SAMPLES, SAMPLES) or not np.isfinite(dem).all() or dem.min() < -500 or dem.max() > 4500:
        raise ValueError("Invalid or missing elevation samples")
    np.rint(dem*10).astype("<i2").tofile(dest / "height.i16")
    mask = water_mask(water, bounds, 4096)
    shade(dem, mask).save(dest / "relief.webp", quality=87)
    shoreline = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(3)), mask.filter(ImageFilter.MinFilter(3)))
    tint = Image.new("RGB", mask.size, (63, 165, 191))
    tint.paste((158, 224, 233), mask=shoreline)
    tint.putalpha(ImageChops.lighter(mask.point(lambda p: p // 4), shoreline.point(lambda p: int(p * 0.8))))
    tint.save(dest / "water.png", optimize=True)
    meta = dict(base=base, bounds3857=bounds, samples=dem.shape[0], minM=round(float(dem.min())),
                maxM=round(float(dem.max())))
    (dest / "site.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    for key, data in SITES.items():
        build(key, data, args.cache)
