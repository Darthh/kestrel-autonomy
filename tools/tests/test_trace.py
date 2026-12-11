"""Requirements traceability: docs/REQUIREMENTS.md matches the tests, scenarios and CI jobs."""

from kestrel_tools import trace


def test_every_requirement_is_verified_and_every_test_is_traced():
    assert trace.check() == []


def test_checker_catches_broken_references(tmp_path):
    for d in ("tests", "tools/tests", "scenarios", ".github/workflows", "docs"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "tests" / "t.cpp").write_text("TEST(A, Traced) {}\nTEST(A,\n    Orphan) {}\n")
    (tmp_path / "scenarios" / "s.cfg").write_text("")
    (tmp_path / ".github" / "workflows" / "w.yml").write_text("jobs:\n  build: {}\n")
    (tmp_path / "docs" / "REQUIREMENTS.md").write_text(
        "| R-1 | x | `cpp:A.Traced`, `scenario:s`, `ci:build` |\n| R-2 | y | `cpp:A.Missing` |\n| R-3 | z | none |\n")
    problems = trace.check(tmp_path)
    assert "R-2: cpp:A.Missing does not exist" in problems
    assert "R-3: nothing verifies it" in problems
    assert "cpp:A.Orphan traces to no requirement" in problems
    assert len(problems) == 3
