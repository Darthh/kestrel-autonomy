"""Open-loop prediction of recorded flights: the scores mean what the benchmark says, and a fit finds the aircraft."""
import json

import numpy as np
import pytest

pytest.importorskip("kestrel_py")
from kestrel_tools import predict  # noqa: E402

AIRCRAFT = {"mass_kg": "0.045", "arm_m": "0.05", "rotor_radius_m": "0.0275", "inertia": "24e-6 26e-6 34e-6", "yaw_moment": "0.006",
            "thrust_to_weight": "2.2", "motor_tau": "0.09", "rotor_ct": "0.017", "rotor_lift": "0.6", "drag_k": "0.4", "cg_m": "0.0006 -0.0004", "rotor_height_m": "0.008"}


HEADER = "t,x,y,z,vx,vy,vz,qx,qy,qz,qw,wx,wy,wz,m1_rads,m2_rads,m3_rads,m4_rads"
COMMANDED = "t,px,py,pz,vx,vy,vz,qx,qy,qz,qw,imu_gyro_x,imu_gyro_y,imu_gyro_z,motor_motor_m1,motor_motor_m2,motor_motor_m3,motor_motor_m4,imu_acc_x,imu_acc_y,imu_acc_z,pwr_pm_vbat"


def fly(path, seed, seconds=12.0, dt=0.01, measured=True):
    """A made-up recording in the nano-drone benchmark's format, or in NanoBench's if not `measured`: Kestrel's own
    model of AIRCRAFT, steered through leaning, climbing and turning."""
    rng, text = np.random.default_rng(seed), predict.write(AIRCRAFT)
    mass, arm, radius, ct = (float(AIRCRAFT[k]) for k in ("mass_kg", "arm_m", "rotor_radius_m", "rotor_ct"))
    angle = np.pi / 4 + np.arange(4) * np.pi / 2
    spin = np.array([1, -1, 1, -1]) * float(AIRCRAFT["yaw_moment"])
    mix = np.linalg.inv(np.array([np.ones(4), -arm * np.sin(angle), arm * np.cos(angle), spin]))
    beat, phase = rng.uniform(2, 5, 4), rng.uniform(0, 6, 4)
    x, rows = np.r_[0, 0, -2.0, np.zeros(3), 1, np.zeros(6)], []
    full = float(AIRCRAFT["thrust_to_weight"]) * mass * 9.80665 / 4  # N, one rotor
    per_speed2 = ct * 1.225 * np.pi * radius ** 4
    rotor = np.full(4, np.sqrt(mass * 9.81 / 4 / per_speed2) if measured else mass * 9.81 / 4 / full)
    states, rotors = [x], [rotor]
    for k in range(round(seconds / dt)):
        want = np.array([0.4, 0.4, 0.3, 1.5]) * np.sin(beat * k * dt + phase)  # roll, pitch, yaw, climb (m/s^2)
        lean = predict.turn(np.array([1.0, 0, 0, 0]), x[6:10])
        torque = np.array([24e-6, 26e-6, 34e-6]) * (60 * (want[:3] - lean) - 12 * x[10:])
        lift = mass * (9.81 + want[3] + x[5]) / max(0.5, predict.matrices(x[None, 6:10])[0, 2, 2])
        row = np.r_[k * dt, x[:6] * np.tile(predict.FLIP, 2), x[7:10] * predict.FLIP, x[6], x[10:] * predict.FLIP]
        push = np.maximum(mix @ np.r_[lift, torque], 0.01)
        after = rotor + 0.25 * ((np.sqrt(push / per_speed2) if measured else push / full) - rotor)
        states, rotors = [*states, x], [*rotors, after]
        since = k if measured else 0  # commands act through the motors' past
        now = predict.kestrel_py().predict(text, np.array(states[since:]), np.array(rotors[since:]), [k - since], 2, dt, measured)[0, 0]
        volts = 4.1 - 0.02 * k * dt
        felt = predict.matrices(x[None, 6:10])[0].T @ ((now[3:6] - x[3:6]) / dt - [0, 0, 9.80665]) * predict.FLIP / 9.81
        rows.append(np.r_[row, rotor] if measured else np.r_[row, 65535 * np.sqrt(rotor) * 4.2 / volts, felt, volts])
        x, rotor = now, after
        states[-1] = x
    np.savetxt(path, rows, delimiter=",", comments="", header=HEADER if measured else COMMANDED)
    return path


def test_the_naive_score_is_the_benchmarks(tmp_path):
    """Moving at 1 m/s and turning at 0.5 rad/s: after h steps, standing still is off by exactly that much."""
    n, dt = 200, 0.01
    t, zero = np.arange(n) * dt, np.zeros(n)
    rows = np.column_stack([t, t, zero, zero + 1, zero + 1, zero, zero, zero, zero, np.sin(t / 4), np.cos(t / 4), zero, zero, zero + 0.5] + [zero + 1500] * 4)
    np.savetxt(tmp_path / "a.csv", rows, delimiter=",", comments="", header=HEADER)
    r = predict.load(tmp_path / "a.csv")
    assert r.measured and r.dt == dt
    result = predict.evaluate(predict.write(AIRCRAFT), [r, r])
    assert result["windows"] == 2 * (n - 50)
    naive = result["naive"]
    assert naive["position_m"] == pytest.approx({"h1": 0.01, "h10": 0.1, "end": 0.5, "sum": 12.75})
    assert naive["attitude_rad"] == pytest.approx({"h1": 0.005, "h10": 0.05, "end": 0.25, "sum": 6.375})
    assert naive["velocity_mps"]["sum"] == naive["rates_radps"]["sum"] == 0


def test_a_fit_finds_the_aircraft_and_predicts_a_flight_it_has_not_seen(tmp_path, capsys):
    train, held_out = fly(tmp_path / "train.csv", 1), fly(tmp_path / "held_out.csv", 2)
    guess = {**AIRCRAFT, "rotor_ct": "0.0155", "drag_k": "0.2", "inertia": "30e-6 30e-6 40e-6", "cg_m": "0 0", "rotor_height_m": "0.004"}
    (tmp_path / "guess.cfg").write_text(predict.write(guess))
    predict.main(["fit", str(train), "--profile", str(tmp_path / "guess.cfg"), "--output", str(tmp_path / "fitted.cfg")])
    fitted = predict.settings((tmp_path / "fitted.cfg").read_text())
    for key, tolerance in {"rotor_ct": 0.001, "drag_k": 0.01, "inertia": 0.01, "cg_m": 0.01}.items():
        true = np.array(AIRCRAFT[key].split(), float)
        assert np.array(fitted[key].split(), float) == pytest.approx(true, rel=tolerance), key
    scores = {}
    for name in ("guess", "fitted"):
        predict.main(["score", str(held_out), "--profile", str(tmp_path / f"{name}.cfg"), "--output", str(tmp_path / f"{name}.json")])
        scores[name] = json.loads((tmp_path / f"{name}.json").read_text())["kestrel"]
    for part in predict.PARTS:
        assert scores["fitted"][part]["sum"] < 0.1 * scores["guess"][part]["sum"]
    assert "held-out" not in capsys.readouterr().out
    predict.main(["score", str(train), "--profile", str(tmp_path / "fitted.cfg")])
    assert "not a held-out score" in capsys.readouterr().out


def test_commands_show_thrust_and_motor_lag_whatever_the_battery(tmp_path, capsys):
    train = fly(tmp_path / "train.csv", 4, measured=False)
    guess = {**AIRCRAFT, "thrust_to_weight": "1.8", "motor_tau": "0.04"}
    (tmp_path / "guess.cfg").write_text(predict.write(guess))
    copy = tmp_path / "copy.csv"
    copy.write_bytes(train.read_bytes())
    lines = train.read_text().splitlines()
    grounded = tmp_path / "grounded.csv"  # height 0.1 m throughout
    grounded.write_text("\n".join([lines[0], *(",".join([*(c := row.split(","))[:3], "0.1", *c[4:]]) for row in lines[1:])]))
    predict.main(["fit", str(train), str(copy), str(grounded), "--shares", "--hold", "inertia", "yaw_moment", "--profile", str(tmp_path / "guess.cfg"), "--output", str(tmp_path / "fitted.cfg")])
    out = capsys.readouterr().out
    assert "copy is a copy of train" in out and "grounded never flies" in out
    fitted = predict.settings((tmp_path / "fitted.cfg").read_text())
    assert float(fitted["thrust_to_weight"]) == pytest.approx(2.2, rel=0.02)
    assert float(fitted["motor_tau"]) == pytest.approx(0.09, rel=0.1)
    assert np.array(fitted["inertia"].split(), float) == pytest.approx(np.array(AIRCRAFT["inertia"].split(), float))
    r = predict.load(train)
    assert not r.measured
    result = predict.evaluate((tmp_path / "fitted.cfg").read_text(), [r], reading=json.loads((tmp_path / "fitted.fit.json").read_text())["reading"])
    assert result["kestrel"]["position_m"]["sum"] < 0.05 * result["naive"]["position_m"]["sum"]


def test_no_window_crosses_a_hole_in_the_recording(tmp_path):
    """At 1 m/s, a window across 50 lost samples would be a metre off after half a second, not half a metre."""
    n, zero = 400, np.zeros(400)
    t = np.arange(n) * 0.01
    rows = np.column_stack([t, t, zero, zero + 1, zero + 1, *np.zeros((5, n)), zero + 1, *np.zeros((3, n)), *np.full((4, n), 1500.0)])
    np.savetxt(tmp_path / "a.csv", np.delete(rows, np.s_[150:200], 0), delimiter=",", comments="", header=HEADER)
    r = predict.load(tmp_path / "a.csv")
    result = predict.evaluate(predict.write(AIRCRAFT), [r])
    assert result["windows"] == (150 - 50) + (200 - 50) - 1  # the row after the hole does not start one either
    assert result["naive"]["position_m"]["end"] == pytest.approx(0.5)


def test_joined_scores_run_on_into_the_next_recording(tmp_path):
    """As the benchmark's script does: two flights 5 m apart, each standing still, are only told apart when joined."""
    for name, x in (("a", 0.0), ("b", 5.0)):
        n = 150
        rows = np.column_stack([np.arange(n) * 0.01, np.full(n, x), *np.zeros((8, n)), np.ones(n), *np.zeros((3, n)), *np.full((4, n), 1500.0)])
        np.savetxt(tmp_path / f"{name}.csv", rows, delimiter=",", comments="", header=HEADER)
    both = [predict.load(tmp_path / f"{name}.csv") for name in "ab"]
    apart, joined = (predict.evaluate(predict.write(AIRCRAFT), both, joined=j)["naive"]["position_m"] for j in (False, True))
    assert apart["sum"] == 0
    assert joined["h1"] == 0 and joined["end"] == pytest.approx(5 * 49 / (200 - 49))


def test_unusable_recordings_are_refused(tmp_path):
    (tmp_path / "other.csv").write_text("t,a\n0,1\n1,2\n")
    with pytest.raises(ValueError, match="known formats"):
        predict.load(tmp_path / "other.csv")
    path = fly(tmp_path / "gap.csv", 3, seconds=2)
    lines = path.read_text().splitlines()
    path.write_text("\n".join([*lines[:50], lines[50].replace(lines[50].split(",")[3], "nan"), *lines[51:]]))
    with pytest.raises(ValueError, match="missing values"):
        predict.load(path)
