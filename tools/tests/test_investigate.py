"""The failure investigator: it blames what is to blame, and only that."""

import pytest

from kestrel_tools import investigate, runner

OUTAGES = {"gps_outages": "60-90, 150-180"}  # 30 s each, so a limit on time without GPS needs one or both


@pytest.fixture
def investigation(tmp_path):
    """An investigation of a scenario given as its settings, and the first check it fails."""
    def start(**config):
        path = investigate.write({"wind_speed": "6", **config}, tmp_path / "case.cfg")
        inv = investigate.Investigation(str(path), 1, tmp_path / "flights")
        failed = [c for c in inv.fly(frozenset(inv.names)).checks.values() if not c.passed]
        return inv, failed[0]
    return start


def test_taking_conditions_away_leaves_the_rest_as_it_was():
    config = {"altitude": "40", "gps_outages": "60-90, 150-180", "gps_spoofs": "200-300", "gps_spoof_rate": "2",
              "battery_start": "70", "vo_sigma": "0.3", "spoof_monitor": "0", "wind_from": "90"}
    names = investigate.conditions(config)
    assert set(names) == {("wind", 0), ("gps_outages", 0), ("gps_outages", 1), ("gps_spoofs", 0), ("battery_start", 0),
                          ("vo_sigma", 0), ("spoof_monitor", 0)}
    assert investigate.without(config, {("gps_outages", 0)}) == config | {"gps_outages": "150-180"}
    assert investigate.without(config, set(names)) == {"altitude": "40", "battery_start": "100", "wind_speed": "0", "wind_gust": "0"}
    assert not investigate.conditions({"wind_speed": "0", "wind_gust": "0", "gps_outages": "none", "battery_start": "100", "raim": "1"})


def test_taking_an_imu_error_away_does_not_bring_back_the_one_of_its_profile():
    calm = {"wind_speed": "0", "wind_gust": "0", "imu_profile": "mems", "accel_scale": "0"}
    config = calm | {"vib_accel": "60"}
    assert set(investigate.conditions(config)) == {("imu_profile", 0), ("vib_accel", 0)}
    assert investigate.without(config, {("vib_accel", 0)}) == calm | {"vib_accel": "0"}


def test_the_simulator_knows_every_condition_and_accepts_its_harmless_value(tmp_path):
    known = (runner.ROOT / "src" / "scenario.cpp").read_text(encoding="utf-8")
    keys = [*investigate.LISTS, *investigate.VALUES, *investigate.PROTECTIONS, *investigate.DETAILS, *investigate.WIND]
    assert [k for k in keys if f'"{k}"' not in known] == []
    calm = {k: v for k, v in investigate.VALUES.items() if v is not None} | dict.fromkeys(investigate.WIND, "0")
    runner.run(str(investigate.write(calm | {"duration": "5"}, tmp_path / "calm.cfg")), 1, tmp_path)


def test_taking_a_switch_away_takes_what_needs_it(tmp_path):
    config = {"wind_speed": "0", "wind_gust": "0", "duration": "5", "sensor_mismatch": "1", "truth_vo_bias_sigma": "0.4", "truth_gps_sigma_h": "3",
              "timing_model": "1", "cpu_delay": "0.1", "calib_change_t": "2", "calib_vo_scale": "1.3", "correlated_outages": "1-2, 3-4",
              "sensor_faults": "vo scale 1-2 1.5, accel.x bias 3-4 1", "gnss_pseudorange": "1", "gnss_reflection_prob": "0.3",
              "gnss_reflection_bias": "9", "deck_broadcast_drop": "0.2", "deck_glare_prob": "0.2"}
    names = investigate.conditions(config)
    rest = {"wind_speed": "0", "wind_gust": "0", "duration": "5", "gnss_pseudorange": "1"}
    assert {key for key, _ in names} == config.keys() - rest.keys()
    assert names["sensor_faults", 1] == "sensor fault accel.x bias 3-4 1" and ("correlated_outages", 1) in names
    assert investigate.without(config, set(names)) == rest
    flights = [investigate.write(investigate.without(config, {c}), tmp_path / f"{i}.cfg") for i, c in enumerate(names)]
    assert {f.error for f in runner.fly([(str(path), 1) for path in flights])} == {""}


def test_blames_one_sensor_fault_of_two_and_not_the_clock(investigation):
    inv, check = investigation(expect_max_error_max="8", duration="150", gps_outages="40-280", timing_model="1", cpu_delay="0.02",
                               sensor_faults="baro bias 20-25 0.1, vo scale 60-120 1.5")
    assert inv.causes(check) == ([{("wind", 0), ("gps_outages", 0), ("sensor_faults", 1)}], True)


def test_finds_the_one_cause_among_harmless_conditions(investigation):
    inv, check = investigation(expect_landing_error_max="3", gps_outages="60-90, 200-500", baro_frozen="100-130", battery_start="92")
    assert inv.causes(check) == ([{("gps_outages", 1)}], True)


def test_tells_both_needed_from_either_enough(investigation):
    first, second = ("gps_outages", 0), ("gps_outages", 1)
    inv, check = investigation(expect_gps_denied_time_max="50", **OUTAGES)
    assert inv.causes(check) == ([{first, second}], True)
    inv, check = investigation(expect_gps_denied_time_max="20", **OUTAGES)
    assert sorted(inv.causes(check)[0], key=sorted) == [{first}, {second}]


def test_finds_every_pair_when_any_two_of_three_are_enough(investigation):
    inv, check = investigation(expect_gps_denied_time_max="50", gps_outages="60-90, 120-150, 180-210")
    a, b, c = (("gps_outages", i) for i in range(3))
    found, complete = inv.causes(check)
    assert sorted(map(sorted, found)) == [[a, b], [a, c], [b, c]] and complete
    assert not inv.causes(check, limit=1)[1], "a search cut short says so"


def test_a_check_that_waits_for_a_reaction_is_not_blamed_on_a_condition(investigation):
    # The link drops when the drone is already on its way home, so it rightly does not turn back.
    inv, check = investigation(expect_outcome="rth:link_lost", link_losses="270-300")
    lines, sets, traced = investigate.report(inv, check, [])
    assert sets == [frozenset()] and not traced and "Not caused by any condition" in lines[1]


def test_a_condition_that_only_tipped_one_seed_is_not_called_a_cause(investigation, monkeypatch):
    inv, check = investigation(expect_gps_denied_time_max="50", **OUTAGES)
    first, second = ("gps_outages", 0), ("gps_outages", 1)
    monkeypatch.setattr(inv, "failures", lambda check, kept, seeds: {frozenset({first, second}): 15, frozenset({first}): 10}.get(kept, 0))
    lines, sets, traced = investigate.report(inv, check, list(range(2, 22)))
    assert "  Caused by: GPS outage 60-90" in lines and sets == [{first, second}] and traced
    assert "  Tipped this seed over, but not shown to matter on others: GPS outage 150-180" in lines
    monkeypatch.setattr(inv, "failures", lambda *_: 1)
    assert not investigate.report(inv, check, list(range(2, 22)))[2], "a failure this rare has no proven cause"


def test_failure_rates_differ_by_more_than_luck():
    assert investigate.lowers(15, 0, 20) and investigate.lowers(4, 0, 4)
    assert not investigate.lowers(15, 10, 20) and not investigate.lowers(0, 0, 20) and not investigate.lowers(3, 15, 20)


def test_only_the_same_failure_counts():
    def flight(rule, actual, passed=False):
        return investigate.Flight({rule: runner.Check(rule, "", passed, actual, "")})

    def check(rule, actual):
        return runner.Check(rule, "", False, actual, "")

    same = investigate.same_failure
    assert same(check("landing_error_max", 9.0), flight("landing_error_max", 4.0))
    assert not same(check("landing_error_max", 9.0), flight("landing_error_max", None)), "it never landed"
    assert not same(check("outcome", "rth:battery_low"), flight("outcome", "rth:link_lost"))
    assert same(check("events", "missing vo_lost"), flight("events", "missing gps_lost, vo_lost"))
    assert not same(check("events", "missing vo_lost"), flight("events", "missing gps_lost"))
    assert not same(check("simulator", "crashed or timed out"), flight("landing_error_max", 1.0, passed=True))


def test_writes_the_smallest_scenario_and_it_fails_alone(tmp_path, capsys):
    path = investigate.write({"description": "all well", "expect_outcome": "completed", "expect_landing_error_max": "3",
                              "gps_outages": "200-500", "battery_start": "92"}, tmp_path / "case.cfg")
    assert investigate.main([str(path), "--confirm", "0", "--out", str(tmp_path)]) == 0
    small = tmp_path / "case_smallest_1.cfg"
    config = runner.scenario_config(str(small))
    assert config["gps_outages"] == "200-500" and config["battery_start"] == "100" and config["wind_speed"] == "0"
    assert "description" not in config and "expect_outcome" not in config
    replay = runner.fly([(str(small), 1)])[0].checks
    assert [c.rule for c in replay if not c.passed] == ["landing_error_max"]
    assert str(replay[0]) in small.read_text(encoding="utf-8")
    assert "Caused by: GPS outage 200-500" in capsys.readouterr().out


def test_a_drone_team_and_what_the_mission_cannot_do_without(tmp_path, capsys):
    config = runner.scenario_config("armor_column") | {"expect_shot_down_max": "0", "duration": "200"}
    path = investigate.write(config, tmp_path / "case.cfg")
    assert investigate.main([str(path), "--confirm", "0", "--out", str(tmp_path)]) == 0
    assert "Caused by: platform sam red" in capsys.readouterr().out
    # With only the launcher left the mission has nothing else to track, so it cannot be flown without it.
    assert investigate.main([str(tmp_path / "case_smallest_1.cfg"), "--confirm", "0", "--out", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "Caused by" not in out and "refuses the scenario without it: platform sam red" in out


def test_nothing_to_investigate(tmp_path, capsys):
    assert investigate.main(["nominal", "--out", str(tmp_path)]) == 2
    assert "passes its 3 checks" in capsys.readouterr().out
    assert investigate.main(["no_such_scenario"]) == 2
