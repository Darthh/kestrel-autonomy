"""Path-traced stereo flight with an optional Mitsuba 3 scene."""
import argparse
import json
from pathlib import Path

import cv2
import mitsuba as mi
import numpy as np

from .camera import StereoSurvey
from .contingency import kestrel_py
from .geometry import rotation
from .runner import scenario_config

LIGHT = {
    "noon": ((.35, .25, 1.), (3., 2.95, 2.8), (.15, .18, .23)),
    "sunset": ((1., -.35, .24), (3., 1.3, .55), (.045, .055, .09)),
    "night": ((.35, .25, 1.), (0., 0., 0.), (.0001, .00015, .0003)),
}


def rgb(value):
    return {"type": "rgb", "value": value}


def yard(boxes, light, seed, water):
    """Concrete apron with weathered markings and ribbed metal containers in NED."""
    transform = mi.ScalarTransform4f
    rng = np.random.default_rng(seed)
    pavement = np.full((1024, 1024), .22, np.float32)
    for size, scale in [(12, .035), (80, .045), (320, .055), (1024, .055)]:
        pavement += cv2.resize(rng.normal(0, scale, (size, size)), pavement.shape)
    for i in range(0, 1024, 128):
        pavement[i:i+2] *= .45
        pavement[:, i:i+2] *= .45
    paint = np.zeros(pavement.shape, np.uint8)  # OpenCV 5 draws text on 8-bit images only
    cv2.circle(paint, (512, 512), 47, 1, 4)
    cv2.putText(paint, "H", (490, 535), cv2.FONT_HERSHEY_SIMPLEX, 2, 1, 6)
    for i in range(0, 1024, 64):
        paint[i:i+38, 560:565] = 1
    texture = pavement[..., None] + paint[..., None] * np.array([.58, .38, .025])
    bitmap = mi.Bitmap(np.clip(texture, .015, .96).astype(np.float32))
    direction, sun, sky = LIGHT[light]
    scene = {
        "type": "scene",
        "sun": {"type": "directional", "direction": direction, "irradiance": rgb(sun)},
        "sky": {"type": "constant", "radiance": rgb(sky), "sampling_weight": .01},
        "floor": {"type": "rectangle", "to_world": transform().rotate([1., 0., 0.], 180).scale([200., 200., 1.]),
                  "bsdf": {"type": "diffuse", "reflectance": {"type": "bitmap", "bitmap": bitmap,
                           "to_uv": transform().scale([13., 13., 1.])}}},
    }
    if water:
        # Smooth specular water suppresses pavement features without an outage flag.
        scene["floor"]["bsdf"] = {"type": "roughdielectric", "int_ior": 1.333, "alpha": .025}
    colors = [(.55, .095, .04), (.04, .19, .33), (.42, .44, .4)]
    for i, box in enumerate(boxes):
        low, high = np.split(np.asarray(box), 2)
        center, half = (low + high) / 2, (high - low) / 2
        material = {"type": "roughplastic", "alpha": .22, "diffuse_reflectance": rgb(colors[i % 3])}
        scene[f"box{i}"] = {"type": "cube", "to_world": transform().translate(center).scale(half),
                            "bsdf": material}
        for j, x in enumerate(np.linspace(-.9, .9, 13)):
            top = [center[0] + x * half[0], center[1], low[2]]
            scene[f"rib{i}_{j}"] = {"type": "cube", "bsdf": {"type": "roughconductor", "material": "Al"},
                                     "to_world": transform().translate(top).scale([.022, .91 * half[1], .025])}
    return mi.load_dict(scene)


class RenderedSurvey(StereoSurvey):
    """Use the normal stereo tracker. Only intensity reaches the estimator."""

    def __init__(self, boxes=(), light="noon", seed=1, spp=8, output=None, scene=None,
                 size=(160, 120), focal=120., shutter_ms=0., exposure=1., water=False):
        if not 1 <= spp <= 4096:
            raise ValueError("samples per pixel outside 1..4096")
        if not 0 <= shutter_ms <= 50 or not 0 < exposure <= 100:
            raise ValueError("invalid exposure or shutter time")
        self.shutter = shutter_ms / 1000
        self.exposure = exposure
        self.vio_trace = []
        mi.set_variant("scalar_rgb")
        super().__init__(seed, size=size, focal=focal, output=output)
        self.spp = spp
        self.seed = seed
        self.scene = mi.load_file(str(scene)) if scene else yard(boxes, light, seed, water)
        self.integrator = mi.load_dict({"type": "aov", "aovs": "depth:depth",
                                        "image": {"type": "path", "max_depth": 3}})
        width, height = size
        self.sensor = {"type": "perspective", "near_clip": .01,
                       "fov": float(np.degrees(2 * np.arctan(width / (2 * focal)))),
                       "film": {"type": "hdrfilm", "width": width, "height": height,
                                "filter": {"type": "box"}}}
        self.errors = []
        self.last_pose = None

    def render(self, position, q, contrast=1.):
        self.rotation = rotation(q)
        poses = [(np.asarray(position), self.rotation)]
        if self.last_pose is not None and self.shutter and self.capture_time > self.last_pose[0]:
            previous_t, previous_p, previous_r = self.last_pose
            dt = self.capture_time - previous_t
            turn = cv2.Rodrigues(self.rotation.T @ previous_r)[0]
            for fraction in np.linspace(.25, 1., 4) * min(1., self.shutter / dt):
                poses.append((position + fraction * np.subtract(previous_p, position),
                              self.rotation @ cv2.Rodrigues(turn * fraction)[0]))
        matrix = np.eye(4)
        views = []
        for eye in range(2):
            samples = []
            for j, (origin, attitude) in enumerate(poses):
                # Mitsuba's camera axes point left, up, forward.
                matrix[:3, :3] = attitude @ np.diag([-1., -1., 1.])
                matrix[:3, 3] = origin + eye * self.baseline * attitude[:, 0]
                sensor = mi.load_dict({**self.sensor, "to_world": mi.ScalarTransform4f(matrix)})
                samples.append(np.asarray(mi.render(self.scene, sensor=sensor, integrator=self.integrator,
                                                     seed=self.seed + 10 * self.frames + 2*j + eye,
                                                     spp=max(1, self.spp // len(poses)))))
            image = np.mean(samples, axis=0)
            color = np.clip(image[:, :, :3] * self.exposure, 0., 1.) ** (1 / 2.2)
            color = np.uint8(255 * (color.mean() + contrast * (color - color.mean())))
            views.append(cv2.cvtColor(color, cv2.COLOR_RGB2GRAY))
            if eye == 0:
                self.rgb = color
                depth = samples[0][:, :, 3]
                axial = np.where(depth > 0, depth / np.linalg.norm(self.rays, axis=-1) + .01, np.nan)
        return views, axial

    def __call__(self, t, position, q, contrast):
        if self.last_pose is not None and t <= self.last_pose[0]:
            raise ValueError("exposure timestamps must increase")
        self.capture_time = t
        velocity = super().__call__(t, position, q, contrast)
        if self.prediction is not None:
            self.vio_trace.append([t, *self.prediction[1][:3, 3], *position])
        if self.output:
            mi.Bitmap(self.rgb).write(str(self.output / f"{self.frames-1:07}.png"))
        # Evaluate only after the image-only estimate has been produced.
        if velocity is not None and self.last_pose:
            previous_t, previous_p, previous_rotation = self.last_pose
            reference = previous_rotation.T @ np.subtract(position, previous_p) / (t - previous_t)
            self.errors.append(float(np.linalg.norm(velocity - reference)))
        self.last_pose = t, position, self.rotation
        return velocity


def fly(path, seconds, light="noon", spp=8, output=None, scene=None, **optics):
    if not np.isfinite(seconds) or seconds <= 0:
        raise ValueError("expected positive flight duration")
    config = scenario_config(str(path))
    boxes = np.array(config.get("scene_boxes", "").split(), float).reshape(-1, 6)
    if scene is None and (float(config.get("terrain_amplitude", 0)) or config.get("elevation_grid")):
        raise ValueError("the built-in yard requires flat terrain")
    flight = kestrel_py().Flight(path.read_text(), 1)
    camera = RenderedSurvey(boxes, light, spp=spp, output=output, scene=scene, **optics)
    flight.set_vio(camera)
    flight.advance(seconds)
    trace = np.asarray(camera.vio_trace).reshape(-1, 7)
    if output:
        np.savetxt(Path(output) / "vio.csv", trace, delimiter=",", comments="",
                   header="time_s,n,e,d,truth_n,truth_e,truth_d")
    error = None
    if len(trace):
        relative = trace[:, 1:4] - trace[:, 4:]
        error = float(np.sqrt(np.mean(np.sum((relative - relative[0])**2, axis=1))))
    return {"frames": camera.frames, "velocities": camera.accepted, "time": flight.time(),
            "vio_updates": flight.vio_state()["updates"], "vio_relative_rmse_m": error,
            "velocity_rmse_mps": float(np.sqrt(np.mean(np.square(camera.errors)))) if camera.errors else None,
            "outcome": flight.result()["outcome"] if flight.done() else "running"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--seconds", type=float, default=6.)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--light", choices=LIGHT, default="noon")
    source.add_argument("--scene", type=Path)
    parser.add_argument("--spp", type=int, default=8)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--shutter-ms", type=float, default=0.)
    parser.add_argument("--exposure", type=float, default=1.)
    parser.add_argument("--water", action="store_true")
    args = parser.parse_args()
    if args.scene and args.water:
        parser.error("--water requires the built-in scene")
    print(json.dumps(fly(args.scenario, args.seconds, args.light, args.spp, args.output, args.scene,
                         shutter_ms=args.shutter_ms, exposure=args.exposure, water=args.water)))
