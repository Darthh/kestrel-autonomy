import { Exploration, CELL, D, SLICE, frontiers, sliceStats, exportCloud } from "./exploration.mjs";
import { drawSlice, drawVolume, orbit } from "./exploration-view.js";
import { callsign, colors, clock } from "./geography.mjs";

const $ = (id) => document.getElementById(id);
const sources = document.querySelectorAll("[data-view]");
const volume = $("volume");
for (let z = 1; z < D - 1; z++)
  $("height").add(new Option(((z - 0.5) * CELL).toFixed(2) + " m" + (z === SLICE ? " · Flight" : ""), z));
$("height").value = String(SLICE);
const settings = () => ({
  layout: $("layout").value,
  count: Number($("count").value),
  closeLoops: $("closure").value === "on",
});
let sim, frame, pending, timer;
let running = false,
  view = "shared";
const camera = orbit(volume, invalidate);
function invalidate() {
  if (pending) return;
  pending = requestAnimationFrame(() => {
    pending = null;
    drawVolume(volume, frame, camera.camera);
  });
}

function snapshot() {
  const local = view === "local",
    truth = view === "truth";
  const agents = Array.from(sim.agents.entries()).filter(([id]) => !local || id === Number($("agent").value));
  const grid = truth ? sim.truth : local ? agents[0][1].map.grid : sim.grid;
  const cells = truth ? [] : local ? frontiers(grid) : sim.frontier;
  return {
    agents,
    view,
    grid,
    cells,
    height: Number($("height").value),
    solid: truth || $("render").value === "solid",
  };
}

function describe() {
  if (sim.phase === "Docked")
    return "All aircraft reached their estimated start cells. Inspect drift in Ground truth.";
  if (sim.phase === "Blocked")
    return sim.stops
      ? "Contact predicted. The simulator stopped the team before moving. Try the run with loop closure enabled."
      : "The team could not find a clear return path. Exploration stopped.";
  if (sim.phase === "Time limit") return "The 180 s simulation limit was reached before the team returned.";
  if (sim.phase === "Returning")
    return "No reachable frontiers remain. Each aircraft is retracing a path through observed free cells.";
  if (view === "truth")
    return "The simulator knows this geometry. The planner receives only the shared occupancy map.";
  if (view === "local")
    return "Only this drone’s scans are shown. Its flight plan still uses observations from the whole team.";
  return "Orange cells mark the edge of observed space. Dashed paths show the next frontier assignments. Select an aircraft to inspect its scans.";
}

function render() {
  frame = snapshot();
  const { agents, grid, cells, height } = frame;
  const truth = view === "truth",
    local = view === "local";
  const stats = truth ? sliceStats(sim.grid, height, sim.truth) : sliceStats(grid, height);
  const flight = height === SLICE;
  const sum = (fn) => agents.reduce((n, [, a]) => n + fn(a), 0);
  for (const btn of sources) btn.setAttribute("aria-pressed", btn.dataset.view === view);
  $("agent").hidden = !local;
  $("render").hidden = truth;
  $("download").hidden = truth;
  $("frontierKey").hidden = truth || !flight;
  $("play").textContent = sim.done
    ? "Run again"
    : running
      ? "Pause"
      : sim.ticks
        ? "Resume"
        : "Start exploration";
  $("step").disabled = running || sim.done;
  $("time").textContent = clock(sim.ticks / 2) + (sim.ticks % 2 ? ".5" : ".0");
  $("status").textContent = !running && !sim.done ? (sim.ticks ? "Paused" : "Ready") : sim.phase;
  $("source").textContent = truth
    ? "Reference geometry"
    : frame.solid
      ? "0.5 m voxels"
      : sum((a) => a.map.cloud.size).toLocaleString("en-US") + " points";
  $("metricA").textContent = truth ? "Shared map agreement" : "Slice observed";
  $("metricB").textContent = truth ? "Unknown cells" : flight ? "Frontier cells" : "Occupied cells";
  const rate = truth ? stats.agreement : stats.percent;
  $("coverage").textContent = rate === null ? "—" : rate.toFixed(1) + "%";
  $("frontiers").textContent = truth ? stats.unknown : flight ? cells.length : stats.occupied;
  $("scans").textContent = sum((a) => a.history.length);
  $("loops").textContent = sim.closeLoops ? sum((a) => a.loops.length) : "Off";
  $("positionType").textContent = truth ? "Actual" : "Estimated";
  for (const [id, a] of sim.agents.entries()) {
    const row = $("team").children[id];
    row.setAttribute("aria-pressed", local && id === agents[0][0]);
    const p = truth ? a.real : a.pose;
    row.querySelector("small").textContent =
      (p[0] * CELL).toFixed(1) + ", " + (p[1] * CELL).toFixed(1) + " m";
    const error = Math.hypot(a.real[0] - a.pose[0], a.real[1] - a.pose[1]) * CELL;
    const last = a.loops.at(-1);
    const detail = truth
      ? "Pose error " + error.toFixed(3) + " m"
      : last
        ? "Last correction " + last.correction.toFixed(3) + " m"
        : a.route.length && !sim.done
          ? "Route " + (a.route.length * CELL).toFixed(1) + " m"
          : "Holding";
    const scans = a.history.length;
    row.querySelector("span").textContent = scans + (scans === 1 ? " scan · " : " scans · ") + detail;
  }
  $("summary").textContent = describe();
  drawSlice($("slice"), frame);
  invalidate();
}

function changed() {
  const options = settings();
  return (
    options.layout !== sim.layout ||
    options.count !== sim.agents.length ||
    options.closeLoops !== sim.closeLoops
  );
}

function reset() {
  clearTimeout(timer);
  running = false;
  sim = new Exploration(settings());
  $("team").replaceChildren();
  $("agent").replaceChildren();
  for (const id of sim.agents.keys()) {
    $("agent").add(new Option(callsign(id), id));
    const button = document.createElement("button");
    button.innerHTML = "<b></b><small></small><span></span>";
    button.firstChild.textContent = callsign(id);
    button.style.setProperty("--agent", colors[id]);
    button.onclick = () => {
      $("agent").value = String(id);
      view = "local";
      render();
    };
    $("team").append(button);
  }
  $("apply").textContent = "Reset";
  $("apply").removeAttribute("data-pending");
  camera.fit();
  render();
}

function advance() {
  sim.step();
  if (sim.done) running = false;
  if (running) timer = setTimeout(advance, 500 / Number($("speed").value));
  render();
}

function pause() {
  running = false;
  clearTimeout(timer);
  render();
}

$("play").onclick = () => {
  if (running) return pause();
  if (sim.done || changed()) reset();
  running = true;
  advance();
};
$("step").onclick = () => {
  if (changed()) reset();
  advance();
};
$("settings").onsubmit = (e) => {
  e.preventDefault();
  reset();
};
$("settings").onchange = () => {
  pause();
  $("apply").textContent = changed() ? "Apply & reset" : "Reset";
  $("apply").toggleAttribute("data-pending", changed());
};
document.addEventListener("visibilitychange", () => {
  if (document.hidden) pause();
});
for (const btn of sources)
  btn.onclick = () => {
    view = btn.dataset.view;
    render();
  };
$("agent").onchange = $("render").onchange = $("height").onchange = render;
$("near").onclick = () => camera.zoom(1.2);
$("far").onclick = () => camera.zoom(1 / 1.2);
$("fit").onclick = () => {
  camera.fit();
  invalidate();
};
$("download").onclick = () => {
  const file = new Blob([exportCloud(frame.agents)], { type: "application/octet-stream" });
  const link = document.createElement("a");
  link.download =
    "kestrel-" +
    sim.layout +
    "-" +
    (view === "local" ? callsign(frame.agents[0][0]) : "shared") +
    "-" +
    sim.ticks +
    ".ply";
  link.href = URL.createObjectURL(file);
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 15000);
};
reset();
document.fonts.ready.then(invalidate);
