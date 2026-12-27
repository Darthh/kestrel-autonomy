"""The camera navigation on photos from outside the simulator: made-up ground here, and the VPAIR sample where it has been fetched."""

import json
import math

import numpy as np
import pytest

from kestrel_tools import outdoor, runner

SAMPLE = runner.ROOT / "data" / "vpair" / "vpair_sample"


def ground(size, cell, seed=3):
    """Blurred noise at three scales, north up."""
    rng, out = np.random.default_rng(seed), np.zeros((size, size))
    for scale, weight in ((3, 0.3), (8, 0.4), (20, 0.6)):
        coarse = rng.normal(size=(size // scale + 3,) * 2)
        at = np.arange(size) / scale
        i, f = at.astype(int), at % 1
        rows = coarse[i] * (1 - f)[:, None] + coarse[i + 1] * f[:, None]
        out += weight * (rows[:, i] * (1 - f) + rows[:, i + 1] * f)
    return (128 + 45 * (out - out.mean()) / out.std()).clip(0, 255)


def test_frames_from_anywhere_give_the_velocity_and_the_place():
    kestrel = pytest.importorskip("kestrel_py")
    size, cell, focal, height = 1500, 1.0, 300.0, 300.0
    land = ground(size, cell)
    span = size * cell

    def shoot(p, R):
        x, y = np.meshgrid(np.arange(320) - 159.5, np.arange(240) - 119.5)
        ray = np.stack([-y / focal, x / focal, np.ones_like(x)], axis=-1) @ R.T  # image right is the right wing, image down is aft
        n, e = p[0] + ray[..., 0] / ray[..., 2] * height, p[1] + ray[..., 1] / ray[..., 2] * height
        return land[((span / 2 - n) / cell).astype(int), ((e + span / 2) / cell).astype(int)].astype(np.uint8)

    old = land.reshape(size // 4, 4, size // 4, 4).mean((1, 3)).astype(np.uint8)  # a coarser map
    nav = kestrel.FrameReplay(focal=focal, centre=(159.5, 119.5), width=320, height=240, map=old, water=np.zeros((2, 2), np.uint8), span=span,
                              heights=[0.0] * 9, step=1000.0)
    a, b = outdoor.rotation(0.02, -0.01, 0.6), outdoor.rotation(-0.01, 0.015, 0.65)
    p, v = np.array([40.0, -25.0, -height]), np.array([60.0, 45.0, 0.0])
    turned = outdoor.turn_vector(a.T @ b)
    assert outdoor.rodrigues(turned) == pytest.approx(a.T @ b, abs=1e-9)
    assert nav.look(10.0, shoot(p, a), p, a, v, 5.0, np.zeros(3), 0.0) is None and nav.reason == "first picture"
    q = p + v * 0.5
    body, cov, tracks = nav.look(10.5, shoot(q, b), q, b, 0.8 * v, 5.0, turned, 0.5)
    half = a @ outdoor.rodrigues(0.5 * turned)
    assert tracks > 80 and np.linalg.norm(half @ body - v) < 1.0  # of 75 m/s
    asked = q + (25.0, -18.0, 0.0)
    fix = nav.match(asked, b, np.eye(2) * 20.0**2)
    assert fix["ok"], fix["reason"]
    assert np.linalg.norm(fix["position"] - q[:2]) < 5.0
    assert not nav.match(q + (400.0, 0.0, 0.0), b, np.eye(2) * 20.0**2)["ok"]  # nothing there looks like it


def test_the_published_scores_are_in_the_text():
    d = json.loads((runner.ROOT / "docs" / "results" / "outdoor.json").read_text(encoding="utf-8"))
    text = (runner.ROOT / "docs" / "SLAM.md").read_text(encoding="utf-8")
    whole, found = d["whole_track"], d["map"]
    for said in (f"{found['fixes']} of {found['tries']}", f"{found['error_median_m']} m", f"{whole['with_map']['error_rms_m']} m", f"{whole['camera']['end_percent']:.1f} %",
                 f"{d['velocity']['solved']} of {d['velocity']['pairs']}"):
        assert said in text, said
    assert found["fixes_when_asked_kilometres_away"] == 0 and found["false_fixes_over_15_m"] == 0


@pytest.mark.skipif(not SAMPLE.is_dir(), reason="fetch the VPAIR sample first (kestrel_tools.outdoor)")
def test_real_photos_score_as_published():
    pytest.importorskip("kestrel_py")
    published = json.loads((runner.ROOT / "docs" / "results" / "outdoor.json").read_text(encoding="utf-8"))
    again = outdoor.study(SAMPLE)
    assert again["whole_track"]["with_map"]["error_rms_m"] == pytest.approx(published["whole_track"]["with_map"]["error_rms_m"], abs=2.0)
    assert math.isclose(again["map"]["fixes"], published["map"]["fixes"], abs_tol=5)
