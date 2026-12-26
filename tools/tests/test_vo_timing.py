import pytest

from kestrel_tools import runner

k = pytest.importorskip("kestrel_py")


def world(config=""):
    return k.World(config, 42, [(0., 0.)], visual_odometry=True)


def test_three_clocks_and_fixed_latency():
    a, b = world(), world("vo_timestamp_jitter=0\nvo_delivery_jitter=0\nvo_clock_offset=0")
    for _ in range(4):
        assert a.step([[0, 0, -1]], 50) == b.step([[0, 0, -1]], 50)
    w = world("vo_clock_offset=-.01\nvo_clock_drift_ppm=100")
    w.step([[0, 0, 0]], 200)
    frame = w.vo_frames[0][0]
    assert frame["capture_s"] == .05
    assert frame["reported_s"] == pytest.approx(.040005)
    assert frame["delivery_s"] == .13 and frame["lag_ticks"] == 18


def test_deliver_out_of_order_and_drop_without_changing_truth():
    baseline, jitter, dropped = world(), world("vo_delivery_jitter=.16"), world("vo_drop_probability=1")
    for _ in range(3):
        rows = [w.step([[.51]*4], 200, True)[0] for w in (baseline, jitter, dropped)]
        assert rows[0]["truth"] == rows[1]["truth"] == rows[2]["truth"]
    frames = jitter.vo_frames[0]
    assert all(a["delivery_s"] <= b["delivery_s"] for a, b in zip(frames, frames[1:]))
    assert any(a["capture_s"] > b["capture_s"] for a, b in zip(frames, frames[1:]))
    assert len(dropped.vo_frames[0]) == 60
    assert all(f["status"] == "dropped" for f in dropped.vo_frames[0])
    for cfg in ("vo_delay=0\nvo_clock_offset=.2", "vo_clock_offset=-.3"):
        w = world(cfg)
        w.step([[0, 0, 0]], 200)
        assert w.vo_frames[0][0]["status"] == "invalid_time"
    with pytest.raises(ValueError, match="visual_odometry"):
        k.World("vo_clock_offset=.1", 1, [(0., 0.)])


def test_native_mission_reports_dropped_frames(tmp_path):
    run = runner.run("nominal", 1, tmp_path, ("duration=1", "vo_drop_probability=1"))
    assert sum(e["kind"] == "vo_dropped" for e in run.events) == 20
    for setting in ("vo_drop_probability=1.1", "vo_delivery_jitter=-1", "vo_clock_drift_ppm=5000"):
        with pytest.raises(RuntimeError, match="vo_"):
            world(setting)
