"""Import building envelopes, sample a spinning lidar and render matching depth and labels."""
from __future__ import annotations

import numpy as np


def buildings(features, origin):
    """GeoJSON Polygon envelopes in a small local tangent plane. Origin is (lat, lon)."""
    lat, lon = origin
    if not (-89 < lat < 89 and -180 <= lon <= 180) or features.get("type") != "FeatureCollection":
        raise ValueError("expected local origin and a FeatureCollection")
    boxes = []
    for feature in features["features"]:
        geom = feature["geometry"]
        if geom["type"] != "Polygon" or len(geom["coordinates"]) != 1:
            raise ValueError("expected a polygon without holes")
        ring = np.asarray(geom["coordinates"][0], dtype=float)
        if (ring.ndim != 2 or ring.shape[1] < 2 or len(ring) < 4 or not np.isfinite(ring).all() or
                not np.array_equal(ring[0], ring[-1])):
            raise ValueError("expected a closed exterior ring")
        props = feature["properties"]
        top, base = float(props["height"]), float(props.get("min_height", 0.))
        north = np.radians(ring[:, 1] - lat) * 6371000.
        east = np.radians(ring[:, 0] - lon) * 6371000. * np.cos(np.radians(lat))
        box = [north.min(), east.min(), -top, north.max(), east.max(), -base]
        if (not np.isfinite(box).all() or np.max(np.abs(box)) > 10000 or
                np.any(np.asarray(box[:3]) >= box[3:])):
            raise ValueError("invalid extent or building beyond 10 km")
        boxes.extend(box)
    if not 1 <= len(boxes) // 6 <= 512:
        raise ValueError("expected 1 to 512 buildings")
    return "scene_boxes=" + " ".join(f"{v:.12g}" for v in boxes) + "\n"


def rotation(q):
    """Body-to-NED matrix of a unit quaternion (w, x, y, z)."""
    w, x, y, z = q
    skew = np.array([[0., -z, y], [z, 0., -x], [-y, x, 0.]])
    return np.eye(3) + 2 * (w * skew + skew @ skew)


def lidar_rays(channels, columns, elevation):
    yaw, angle = np.meshgrid(2*np.pi*np.arange(columns)/columns,
                             np.radians(np.linspace(*elevation, channels)))
    return np.stack((np.cos(angle)*np.cos(yaw), np.cos(angle)*np.sin(yaw), -np.sin(angle)), axis=-1)


def point_cloud(world, index=0, channels=16, columns=360, elevation=(-30., 10.),
                max_range=120., offset=(0., 0., -.1), sigma=0., seed=0):
    """Organized body-frame XYZ points (NED at zero attitude) and object IDs."""
    if not (1 <= channels <= 128 and 1 <= columns <= 4096 and
            -90 <= elevation[0] <= elevation[1] <= 90 and 0 <= sigma < max_range):
        raise ValueError("invalid lidar parameters")
    rays = lidar_rays(channels, columns, elevation)
    ranges, labels = world.scan_array(index, rays.reshape(-1, 3), max_range, offset)
    ranges = np.asarray(ranges).reshape(channels, columns)
    if sigma:
        ranges = np.clip(ranges + np.random.default_rng(seed).normal(0, sigma, ranges.shape), 0., max_range)
    return offset + rays*ranges[..., None], np.asarray(labels).reshape(ranges.shape)


def depth_camera(world, index=0, width=81, height=61, focal=60., max_range=120., offset=(0., 0., -.1)):
    """Forward pinhole projection. Axial depth in metres, -1 sky, 0 terrain, positive building ID."""
    if not (1 <= width <= 2048 and 1 <= height <= 2048 and 0 < focal < 1e6):
        raise ValueError("invalid camera parameters")
    y, x = np.indices((height, width))
    rays = np.stack((np.full(x.shape, focal), x-(width-1)/2, y-(height-1)/2), axis=-1)
    ranges, ids = world.scan_array(index, rays.reshape(-1, 3), max_range, offset)
    depth = np.asarray(ranges).reshape(x.shape) * (focal / np.linalg.norm(rays, axis=-1))
    return depth, np.asarray(ids).reshape(x.shape)
