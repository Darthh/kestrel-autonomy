"""The regression report marks lost seeds, unflyable scenarios and large metric changes."""

from kestrel_tools import compare


def _single(passed, rmse):
    return {"kind": "single", "seeds": 5, "passed": passed,
            "metrics": {"rmse_h": rmse, "max_err": 2.0, "nees_in_bounds": 0.95, "end_time": 300.0}}


def test_the_report_marks_regressions_improvements_and_new_scenarios():
    base = {"nominal": _single(5, 1.0), "gps_spoof": _single(3, 2.0), "broken": _single(5, 1.0)}
    head = {"nominal": _single(4, 1.5), "gps_spoof": _single(5, 2.05), "broken": {"error": "unknown key", "seeds": 5},
            "fresh": _single(5, 1.0)}
    report = compare.diff(base, head)
    rows = {line.split("`")[1]: line for line in report.splitlines() if line.startswith("| `")}
    assert "5/5 → 4/5 ❌" in rows["nominal"] and "RMS error (m) 1 → 1.5 ▼" in rows["nominal"]
    assert "3/5 → 5/5 ✅" in rows["gps_spoof"] and "▼" not in rows["gps_spoof"]  # 2.5 % is not a change
    assert "could not fly it: unknown key" in rows["broken"]
    assert "new, or base cannot fly it" in rows["fresh"]
    assert "**2 scenario(s) lost a passing seed or could not fly; 1 gained one.**" in report
