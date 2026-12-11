"""Check docs/REQUIREMENTS.md against the code: every reference resolves, nothing is untraced.

    python -m kestrel_tools.trace
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

from .runner import ROOT

REQ_ROW = re.compile(r"^\|\s*([A-Z]+-\d+)\s*\|(.*)\|(.*)\|\s*$")
REF = re.compile(r"`(cpp|py|scenario|ci):([^`]+)`")
CPP_TEST = re.compile(r"\bTEST(?:_F|_P)?\(\s*(\w+)\s*,\s*(\w+)\s*\)")


def inventory(root: Path = ROOT) -> dict[str, set[str]]:
    cpp = {f"{m[1]}.{m[2]}" for f in (root / "tests").glob("*.cpp") for m in CPP_TEST.finditer(f.read_text(encoding="utf-8"))}
    py = {f"{f.name}::{m[1]}" for f in (root / "tools" / "tests").glob("test_*.py")
          for m in re.finditer(r"^def (test_\w+)", f.read_text(encoding="utf-8"), re.M)}
    scenarios = {f.stem for f in (root / "scenarios").glob("*.cfg")}
    ci = {job for f in (root / ".github" / "workflows").glob("*.yml") for job in yaml.safe_load(f.read_text(encoding="utf-8"))["jobs"]}
    return {"cpp": cpp, "py": py, "scenario": scenarios, "ci": ci}


def requirements(doc: Path) -> dict[str, list[tuple[str, str]]]:
    reqs = {}
    for line in doc.read_text(encoding="utf-8").splitlines():
        if m := REQ_ROW.match(line):
            if m[1] in reqs:
                raise ValueError(f"{m[1]} is defined twice")
            reqs[m[1]] = REF.findall(m[3])
    return reqs


def resolve(kind: str, ref: str, have: dict[str, set[str]]) -> set[str]:
    if kind == "cpp" and ref.endswith(".*"):
        return {t for t in have["cpp"] if t.startswith(ref[:-1])}
    return {ref} & have[kind]


def check(root: Path = ROOT) -> list[str]:
    have = inventory(root)
    reqs = requirements(root / "docs" / "REQUIREMENTS.md")
    problems, covered = [], {"cpp": set(), "scenario": set()}
    if not reqs:
        problems.append("no requirements found")
    for rid, refs in reqs.items():
        if not refs:
            problems.append(f"{rid}: nothing verifies it")
        for kind, ref in refs:
            hit = resolve(kind, ref, have)
            if not hit:
                problems.append(f"{rid}: {kind}:{ref} does not exist")
            covered.setdefault(kind, set()).update(hit)
    for kind in ("cpp", "scenario"):
        for orphan in sorted(have[kind] - covered[kind]):
            problems.append(f"{kind}:{orphan} traces to no requirement")
    return problems


def main() -> int:
    problems = check()
    reqs = requirements(ROOT / "docs" / "REQUIREMENTS.md")
    for p in problems:
        print("TRACE:", p)
    print(f"{len(reqs)} requirements, {sum(len(r) for r in reqs.values())} references, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
