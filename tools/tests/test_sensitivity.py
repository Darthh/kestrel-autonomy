"""Sobol indices and rare-event probabilities on functions whose answers are known in closed form."""

import math

import numpy as np
import pytest

from kestrel_tools import falsify, sensitivity


def ishigami(u, a=7.0, b=0.1):
    x = -math.pi + 2 * math.pi * u
    return np.sin(x[:, 0]) + a * np.sin(x[:, 1]) ** 2 + b * x[:, 2] ** 4 * np.sin(x[:, 0])


def test_ishigami_indices_match_the_analytic_values():
    a, b = 7.0, 0.1
    v1 = 0.5 * (1 + b * math.pi**4 / 5) ** 2
    v2 = a**2 / 8
    v13 = b**2 * math.pi**8 * (1 / 18 - 1 / 50)
    var = v1 + v2 + v13
    s1 = np.array([v1, v2, 0.0]) / var          # 0.314, 0.442, 0
    st = np.array([v1 + v13, v2, v13]) / var     # 0.558, 0.442, 0.244

    rng = np.random.default_rng(3)
    r = sensitivity.sobol_indices(ishigami(sensitivity.saltelli_points(3, 20000, rng)), 3, resamples=100, rng=rng)
    assert r.s1 == pytest.approx(s1, abs=0.03)
    assert r.st == pytest.approx(st, abs=0.03)
    assert np.all(r.s1_ci[0] <= s1 + 0.01) and np.all(s1 - 0.01 <= r.s1_ci[1])
    assert np.all(r.st_ci[0] <= st + 0.01) and np.all(st - 0.01 <= r.st_ci[1])


def test_additive_model_has_equal_first_order_and_total_indices_and_drops_missing_rows():
    coef = np.array([4.0, 2.0, 1.0, 0.0])
    rng = np.random.default_rng(5)
    y = sensitivity.saltelli_points(4, 20000, rng) @ coef
    y[[0, 7]] = np.nan  # a run whose metric was missing
    r = sensitivity.sobol_indices(y, 4, resamples=50, rng=rng)
    assert r.rows == 19998
    assert r.s1 == pytest.approx(coef**2 / (coef**2).sum(), abs=0.03)
    assert r.st == pytest.approx(r.s1, abs=0.03)


def test_cross_entropy_finds_a_one_in_ten_thousand_failure_far_cheaper_than_monte_carlo():
    # fails when every input is in the top 4.64 % of its range: P = 0.0464^3 = 1e-4 exactly.
    d, edge = 3, 1e-4 ** (1 / 3)
    truth = edge**d

    f = sensitivity.failure_probability(lambda u: (1 - edge) - np.min(u, axis=1), d, n=400,
                                        rng=np.random.default_rng(7))
    assert f.reached
    assert f.ci[0] <= truth <= f.ci[1]
    assert abs(f.p - truth) / truth < 0.3
    assert f.runs < f.mc_equivalent / 20, "importance sampling should cost far fewer runs than plain Monte Carlo"


def test_monte_carlo_interval_brackets_the_truth_and_is_sane_with_no_failures():
    p, ci = sensitivity.monte_carlo(lambda u: u[:, 0] - 0.2, 1, 2000, np.random.default_rng(2))
    assert ci[0] < 0.2 < ci[1] and abs(p - 0.2) < 0.03
    p, ci = sensitivity.monte_carlo(lambda u: np.ones(len(u)), 2, 100)
    assert p == 0.0 and ci[0] == 0.0 and 0.0 < ci[1] < 0.05


def test_factor_names_and_overrides_follow_the_placeholders():
    knobs = [falsify.Knob.parse("wind_speed={0:10}"), falsify.Knob.parse("gps_outages={0:100}-{+10:20}")]
    assert sensitivity.factor_names(knobs) == ["wind_speed", "gps_outages[0]", "gps_outages[1]"]
    assert falsify.overrides(knobs, np.array([0.5, 0.5, 0.0])) == ("wind_speed=5", "gps_outages=50-60")


def test_the_simulator_model_returns_metrics_and_robustness():
    model = sensitivity.sim_model("nominal", [falsify.Knob.parse("wind_speed={0:6}")], ["landing_error", "robustness"])
    y = model(np.array([[0.2, 0.1], [0.9, 0.7]]))
    assert y.shape == (2, 2) and np.all(np.isfinite(y))
    assert np.all(y[:, 0] >= 0.0) and np.all(y[:, 1] > 0.0), "calm nominal flights land and pass"

