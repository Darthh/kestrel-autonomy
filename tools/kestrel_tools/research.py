"""Render public studies from the archived runs, with HTML and plain-text readers in sync."""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path
from statistics import median
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
ARTICLES = ROOT / "dashboard" / "research"
RESULTS = ROOT / "docs" / "results"
REPO = "https://github.com/Darthh/kestrel-autonomy"
PUBLISHED = date(2026, 12, 28)
COMPARE = "open-source-gps-denied-simulators"
DRONE = "gps-denied-drone-simulator"
GAZEBO = "kestrel-vs-gazebo"
OUTAGE = "gps-loss-simulation"
PX4 = "px4-gps-denied-navigation"
VISION = "visual-odometry-simulator"
BATCH = "monte-carlo-drone-testing"
DATASETS = {"simulators": "Four-simulator route tracking and GPS loss benchmark scores",
            "navigation": "Navigation errors and mission outcomes for 140 simulated survey flights",
            "px4-sih": "Horizontal position and velocity errors in three phases of a PX4 SIH survey"}


@dataclass(frozen=True)
class Study:
    title: str
    summary: str
    category: str
    dataset: str
    replay: str


STUDIES = {
    COMPARE: Study("10 open-source simulators for GPS-denied drone navigation",
                   "Compare flight simulators, autopilot test environments and visual-inertial tools. See where each fits and which setups we flew through GPS loss.",
                   "Comparison", "simulators", "gps_denied_survey"),
    DRONE: Study("GPS-denied drone simulator",
                 "Fly a survey in Kestrel Autonomy. Compare the path the autopilot believes it flew with the true path, then see what happens when a second sensor fails.",
                 "Getting started", "navigation", "gps_denied_survey"),
    "benchmarks": Study("Open-source UAV simulator benchmarks",
                        "Four simulators flew the same 570 m survey. Compare path error and time, then inspect the separate GPS outage experiment and the raw trajectories.",
                        "Benchmarks", "simulators", "gps_denied_survey"),
    GAZEBO: Study("Kestrel Autonomy vs. PX4 with Gazebo",
                  "How close does a simulated drone get to its final waypoint after losing GPS? Compare ten flights per configuration and the assumptions behind them.",
                  "Benchmark", "simulators", "gps_denied_survey"),
    OUTAGE: Study("How to simulate GPS loss during a drone flight",
                  "Start with a healthy flight. Remove GPS for four minutes, measure the largest position error, then check what happens when visual odometry drops out too.",
                  "Tutorial", "navigation", "gps_denied_survey"),
    PX4: Study("GPS-denied navigation with PX4 and ROS 2",
               "Follow a PX4 software-in-the-loop survey from GPS takeoff to external vision and landing. Check which estimate EKF2 uses after GPS is lost.",
               "Integration tutorial", "px4-sih", "gps_vo_loss"),
    VISION: Study("Visual odometry in a drone simulator",
                  "Compare a simulated camera velocity measurement with motion estimated from image pixels. Then test how the autopilot reacts to missing or faulty measurements.",
                  "Tutorial", "navigation", "camera_flight"),
    BATCH: Study("Monte Carlo testing for drone navigation",
                 "Run the same mission with different noise seeds. Use 140 simulated flights to see why a passing test, a completed survey and an accurate landing are different measures.",
                 "Tutorial", "navigation", "terrain_nav"),
}

CASES = {
    "nominal": "Healthy sensors", "gps_denied_survey": "Four-minute GPS loss",
    "gps_vo_loss": "GPS and vision lost", "terrain_nav": "Terrain aiding",
    "camera_fault_gps_denied": "Camera scale fault", "camera_flight": "Image tracking and map",
    "gnss_raim": "Satellite range fault",
}
SIMS = {"Kestrel": "Kestrel Autonomy", "PX4-Gazebo": "PX4 with Gazebo",
        "RotorPy": "RotorPy", "ProjectAirSim": "Project AirSim"}
VARIANT = {"Kestrel-RotorPy": "Kestrel Autonomy with RotorPy rotors"}


def table(head, rows):
    def row(tag, cells):
        return "<tr>" + "".join(f"<{tag}>{cell}</{tag}>" for cell in cells) + "</tr>"
    return ("<table><thead>" + row("th", head) + "</thead><tbody>" +
            "".join(row("td", values) for values in rows) + "</tbody></table>")


def chart(title, names, series, caption):
    """Both views and their numerical values ship in the document without scripting."""
    buttons, panels = [], []
    for (key, css), (label, values, unit) in zip((("first", "one"), ("second", "two")), series, strict=True):
        buttons.append(f'<input id="{key}" name="metric" type="radio"{" checked" if key == "first" else ""}>'
                       f'<label for="{key}">{label}</label>')
        scale = max(values) or 1
        bars = "".join(f'<div class="bar"><span>{name}</span><b>{v:.2f} {unit}</b>'
                       f'<span class="track" aria-hidden="true"><i style="--value:{v/scale:.3%}"></i></span></div>'
                       for name, v in zip(names, values, strict=True))
        panels.append(f'<div class="series {css}">{bars}</div>')
    return (f'<figure><fieldset><legend>{title}</legend>{"".join(buttons)}{"".join(panels)}</fieldset>'
            f'<figcaption>{caption}</figcaption></figure>')


def comparison(data, folder):
    scores = data["scores"]
    common, lost = scores["survey"], scores["gps_loss"]
    versions = scores["install"]
    with (folder / "simulators.csv").open("w", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["experiment", "configuration", "version", "flights", "finished", "path_rms_m",
                         "seconds", "median_final_m", "worst_final_m"])
        for case in ("survey", "gps_loss"):
            for key, label in (SIMS | VARIANT).items():
                if key in scores[case]:
                    result = scores[case][key]
                    version = versions["Kestrel" if key in VARIANT else key]["version"]
                    writer.writerow([case, label, version, result["flights"], result["finished"], result["rms_m"],
                                     result["seconds"], result.get("final_m"), result.get("worst_final_m")])
    survey = table(["Setup", "Version", "Path RMS", "Time"], [
        [name, escape(str(versions[key]["version"])), f'{common[key]["rms_m"]:.2f} m', f'{common[key]["seconds"]:.1f} s']
        for key, name in SIMS.items()])
    setups = {k: name for k, name in (SIMS | VARIANT).items() if k in lost}
    outage = table(["Setup", "Finished", "Median offset", "Worst offset"], [
        [name, f'{lost[k]["finished"]}/{lost[k]["flights"]}', f'{lost[k]["final_m"]:.2f} m', f'{lost[k]["worst_final_m"]:.2f} m']
        for k, name in setups.items()])
    flights = chart("Survey with GPS · 570 m", SIMS.values(),
                    [("Path RMS", [common[k]["rms_m"] for k in SIMS], "m"),
                     ("Flight time", [common[k]["seconds"] for k in SIMS], "s")],
                    "One survey per setup. RMS measures distance from the planned path. Lower values mean closer tracking.")
    offsets = chart("Final waypoint · horizontal offset", setups.values(),
                    [("Median", [lost[k]["final_m"] for k in setups], "m"),
                     ("Worst", [lost[k]["worst_final_m"] for k in setups], "m")],
                    "GPS drops out after the first lane. The third setup changes only the rotor model in Kestrel Autonomy.")
    source = (f'<a href="{data["run_url"]}">Benchmark run {data["run"]}</a> on {data["date"]}. '
              f'<a href="{REPO}/blob/main/docs/BENCHMARKS.md">Protocol and limitations</a> · '
              f'<a href="{REPO}/blob/main/benchmarks/score.py">Scoring code</a>. '
              'The CSV contains survey scores. The JSON also includes the trajectories, test conditions and physics trials.')
    return {COMPARE: flights, "benchmarks": flights, GAZEBO: offsets}, {"survey": survey, "offsets": outage}, source


def navigation(rows):
    groups = {case: [r for r in rows if r["scenario"] == case] for case in CASES}

    def stats(case, metric):
        values = [r[metric] for r in groups[case] if r[metric] is not None]
        return median(values), max(values)

    panels = {}
    for page, cases, metric, title in [
        (DRONE, ["nominal", "gps_denied_survey", "gnss_raim"], "horizontal_rmse_m", "Horizontal position error · RMS"),
        (OUTAGE, ["gps_denied_survey", "gps_vo_loss", "terrain_nav"], "max_gps_denied_error_m", "Peak error while GPS is unavailable"),
        (VISION, ["gps_denied_survey", "camera_flight", "camera_fault_gps_denied"], "horizontal_rmse_m", "Full-flight horizontal error · RMS"),
        (BATCH, ["nominal", "gps_denied_survey", "gps_vo_loss", "terrain_nav"], "landing_error_m", "Landing distance from home"),
    ]:
        panels[page] = chart(title, [CASES[c] for c in cases],
                             [(label, [stats(c, metric)[i] for c in cases], "m") for i, label in enumerate(["Median", "Worst"])],
                             "20 flights per scenario. Routes and sensor failures vary across scenarios. Each view starts at zero.")
    batch = table(["Scenario", "Checks passed", "Survey completed", "Median RMS", "Worst landing"], [
        [f'<a href="live/#monte-carlo/{case}/1">{CASES[case]}</a>', f'{sum(r["passed"] for r in group)}/{len(group)}',
         f'{sum(r["outcome"] == "completed" for r in group)}/{len(group)}', f'{stats(case, "horizontal_rmse_m")[0]:.2f} m',
         f'{stats(case, "landing_error_m")[1]:.2f} m'] for case, group in groups.items()])
    source = (f'<a href="{REPO}/actions/runs/52282363631">Ubuntu CI run 52282363631</a> on 2026-12-28, '
              f'<a href="{REPO}/tree/edb9791d4e9acdee19bba676cb3223a9212a9a1e/scenarios">scenario files at edb9791</a>. '
              'Both downloads contain one row per flight. Distances are in metres. Return time is seconds from the start. '
              'An empty value means the event did not occur. The interactive replays use the latest build and may differ.')
    return panels, {"batch": batch}, source


def px4(rows):
    figure = chart("PX4 SIH · horizontal position error", [r["phase"] for r in rows],
                   [(name, [r[key + "_rmse_m"] for r in rows], "m") for name, key in (("EKF2 RMS", "ekf2"), ("Bridge RMS", "kestrel"))],
                   "One flight, three successive phases. Each estimate is scored against the same simulated position.")
    phases = table(["Phase", "Samples", "Bridge RMS", "EKF2 RMS", "EKF2 peak"], [
        [r["phase"], r["samples"], f'{r["kestrel_rmse_m"]:.2f} m', f'{r["ekf2_rmse_m"]:.2f} m', f'{r["ekf2_max_m"]:.2f} m']
        for r in rows])
    source = (f'<a href="{REPO}/actions/runs/52256861039">PX4 SITL run 52256861039</a> on 2026-12-28, '
              f'<a href="{REPO}/blob/2d649dd72f48a30f9c68c1ec63c062eb93a76d2c/ros2/kestrel_ros/test/px4_sitl_check.py">test at 2d649dd</a>. '
              'The files contain the three phase summaries from the SIH job log. Position errors are horizontal unless marked as height.')
    return {PX4: figure}, {"phases": phases}, source


def markdown(body, site):
    """Serialize the article's small HTML vocabulary, including links, steps, tables and commands."""
    def inline(node):
        text = node.text or ""
        for child in node:
            label = inline(child)
            if child.tag == "a":
                url = urljoin(site + "/", child.attrib["href"])
                if url.startswith(site + "/"):
                    path, sep, fragment = url.partition("#")
                    url = path.removesuffix(".html") + sep + fragment
                label = f"[{label}]({url})"
            elif child.tag == "code":
                label = f"`{label}`"
            elif child.tag == "small":
                label = " " + label
            text += label + (child.tail or "")
        return text.strip()

    lines = []
    for el in body:
        if el.tag == "table":
            rows = ["| " + " | ".join(map(inline, row)) + " |" for row in el.iter("tr")]
            rows.insert(1, "|" + " --- |" * len(el.findall(".//th")))
            lines.append("\n".join(rows))
        elif el.tag == "ol":
            lines.append("\n".join(f"{i}. {inline(li)}" for i, li in enumerate(el, 1)))
        elif el.tag == "pre":
            lines.append("```sh\n" + el.text.strip() + "\n```")
        elif el.tag in ("h2", "h3", "p"):
            lines.append({"h2": "## ", "h3": "### ", "p": ""}[el.tag] + inline(el))
        else:
            raise ValueError(f"Missing Markdown renderer for {el.tag}")
    return "\n\n".join(lines)


def publish(out: Path, site: str) -> dict[str, str]:
    folder = out / "results"
    folder.mkdir(exist_ok=True)
    template = (ARTICLES / "layout.html").read_text(encoding="utf8")
    sources, panels, tables, texts = {}, {}, {}, {}
    for dataset, make in (("simulators", comparison), ("navigation", navigation), ("px4-sih", px4)):
        if dataset == "simulators":
            raw = (RESULTS / "simulators.json").read_bytes()
            (folder / "simulators.json").write_bytes(raw)
            charts, grids, source = make(json.loads(raw), folder)
        else:
            raw = (RESULTS / f"{dataset}.csv").read_text(encoding="utf8")
            (folder / f"{dataset}.csv").write_text(raw, encoding="utf8", newline="\n")
            rows = [{k: (v if k in ("phase", "scenario", "outcome") else
                         v == "True" if k == "passed" else json.loads(v) if v else None)
                     for k, v in r.items()} for r in csv.DictReader(raw.splitlines())]
            (folder / f"{dataset}.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf8")
            charts, grids, source = make(rows)
        sources[dataset] = source
        panels.update(charts)
        tables.update(grids)

    for slug, study in STUDIES.items():
        body = (ARTICLES / f"{slug}.html").read_text(encoding="utf8").format(**tables)
        demo = f"live/#monte-carlo/{study.replay}/1"
        action = "Replay a Kestrel Autonomy flight"
        if slug == PX4:
            action, demo = "Inspect the PX4 test run", REPO + "/actions/runs/52256861039"
        if slug == DRONE:
            action = "Replay four minutes without GPS"
        links = re.findall(r'<h2 id="([^"]+)">([^<]+)</h2>', body) + [("evidence", "Data and sources")]
        page = template.format(site=site, slug=slug, body=body, title=escape(study.title), description=escape(study.summary),
                               date=PUBLISHED.strftime("%d %b %Y"), published=PUBLISHED.isoformat(),
                               category=study.category, action=action, demo=demo, figure=panels[slug],
                               dataset=study.dataset, evidence=sources[study.dataset],
                               contents="".join(f'<a href="#{anchor}">{label}</a>' for anchor, label in links),
                               more="".join(f'<a href="{key}.html">{item.title}</a>' for key, item in STUDIES.items() if key != slug))
        article = ET.fromstring(re.search(r"<article>.*?</article>", page, re.S)[0])
        texts[slug] = (f'Published {PUBLISHED.isoformat()} by Kestrel Autonomy\n\n{study.summary}\n\n'
                       f'[{action}]({urljoin(site + "/", demo)})\n\n' + markdown(article, site))
        page = re.sub(r"(<table\b.*?</table>)", r'<div class="table" role="region" aria-label="Results table" tabindex="0">\1</div>', page, flags=re.S)
        (out / f"{slug}.html").write_text(page, encoding="utf8")
    return texts
