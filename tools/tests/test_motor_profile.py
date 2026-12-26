import sys
import subprocess

import numpy as np
import pytest

from kestrel_tools import profiles, runner


def trace(path, up, down, scale=1.):
    t = np.arange(300)*.01
    command = np.repeat([0., 5000., 2500., 8000., 4000., 0.], 50)
    rpm = np.zeros_like(t)
    for i, cmd in enumerate(command[:-1]):
        tau = up if cmd > rpm[i] else down
        rpm[i+1] = rpm[i] + (cmd-rpm[i]) * -np.expm1(-.01/tau)
    thrust = 1.2e-7 * rpm**2 * scale
    np.savetxt(path, np.column_stack([t, command, rpm, thrust, .016*thrust]), delimiter=",",
               header="t_s,command_rpm,rpm,thrust_n,torque_nm", comments="")


def test_asymmetric_fit_and_held_out_error(tmp_path):
    train, test = tmp_path/"train.csv", tmp_path/"test.csv"
    trace(train, .02, .05)
    trace(test, .021, .051)
    result = profiles.fit_motor(train, test)
    assert result["parameters"] == pytest.approx(dict(motor_rpm_max=8000., motor_tau_up=.02, motor_tau_down=.05,
                                                     thrust_per_rpm2=1.2e-7, torque_per_rpm2=1.92e-9))
    assert 0 < result["held_out"]["rpm_rmse"] < 50
    trace(test, .04, .08, 1.3)
    changed = profiles.fit_motor(train, test)
    assert changed["parameters"] == result["parameters"]
    assert changed["held_out"]["thrust_rmse_n"] > result["held_out"]["thrust_rmse_n"]
    with pytest.raises(ValueError, match="independent"):
        profiles.fit_motor(train, train)
    model = tmp_path/"motor.cfg"
    subprocess.run([sys.executable, "-m", "kestrel_tools.profiles", str(train), "--motor",
                    "--holdout", str(test), "--output", str(model)], check=True)
    subprocess.run([str(runner.find_sim()), str(runner.scenario_path("nominal")), "--profile", str(model),
                    "--seed", "1", "--out", str(tmp_path/"flight"), "--check"], check=True)


def test_warp_rejects_unmodeled_dynamics(tmp_path):
    pytest.importorskip("warp")
    from kestrel_tools.mass_flight import profile
    file = tmp_path/"test.cfg"
    file.write_text("motor_rpm_max=8000\n")
    for model in (file, {"motor_tau_up": .1}):
        with pytest.raises(ValueError, match="RPM"):
            profile(model)
