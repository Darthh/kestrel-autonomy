"""Rebuild the Drone Simulator map. Run with a cache directory and numpy, requests, rasterio installed."""
import argparse
import gzip
from pathlib import Path

import numpy as np
import rasterio as rio
import requests
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

OUT = Path(__file__).resolve().parents[1] / "dashboard/live/assets/plains"
WEST, NORTH, WIDTH = 302000, 5485000, 50000  # UTM 37N, metres
DEM = "Copernicus_DSM_COG_10_N49_00_E036_00_DEM"
SCENE = ("https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/"
         "37/U/CQ/2021/8/S2B_37UCQ_20210829_0_L2A/TCI.tif")
COVER = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N48E036_Map.tif"


def source(cache, url):
    target = cache / url.split("/")[-1]
    if not target.exists():
        with requests.get(url, stream=True, timeout=180) as response:
            response.raise_for_status()
            partial = target.with_suffix(".part")
            with partial.open("wb") as f:
                for block in response.iter_content(1024 * 1024):
                    f.write(block)
            partial.replace(target)
    return rio.open(target)


def build(cache):
    cache.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    # The historical true-colour scene is already in this metric projection.
    with source(cache, SCENE) as scene:
        row, col = scene.index(WEST, NORTH)
        assert scene.crs.to_epsg() == 32637 and scene.xy(row, col, offset="ul") == (WEST, NORTH)
        size = WIDTH // 10
        rgb = scene.read(window=rio.windows.Window(col, row, size, size))
        if not np.all(rgb.any(axis=0)):
            raise ValueError("Incomplete satellite coverage")
        with rio.open(OUT / "fields.webp", "w", driver="WEBP", width=size, height=size,
                      count=3, dtype="uint8", quality=88) as web:
            web.write(rgb)

    def grid(url, count, vertices):
        # Height samples include both boundary vertices. Land classes refer to cell centres.
        step = WIDTH / (count - int(vertices))
        pad = step / 2 if vertices else 0
        data = np.zeros((count, count), dtype=np.float32 if vertices else np.uint8)
        with source(cache, url) as src:
            reproject(rio.band(src, 1), data, dst_crs="EPSG:32637",
                      dst_transform=from_origin(WEST - pad, NORTH + pad, step, step),
                      resampling=Resampling.bilinear if vertices else Resampling.nearest)
        if not np.all(data > 0):
            raise ValueError(f"Incomplete coverage from {url}")
        return data

    z = grid(f"https://copernicus-dem-30m.s3.amazonaws.com/{DEM}/{DEM}.tif", 1601, True)
    cover = grid(COVER, size, False)
    # Store stationary grids only. Individual trees and houses are generated at run time.
    for name, values in [("surface", np.rint(z * 10).astype("<i2")), ("cover", cover)]:
        (OUT / (name + ".bin")).write_bytes(gzip.compress(values.tobytes(), compresslevel=7, mtime=0))
    print(f"{WIDTH / 1000:g} km square, elevation {z.min():.1f} to {z.max():.1f} m")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    build(parser.parse_args().cache)
