import { FieldSite, callsign, clock, colors, distance } from "./geography.mjs";
import { SurveyMap, ZONES } from "./survey-map.js";
import { FlightProfile } from "./profile.js";

const $ = (id) => document.getElementById(id);
const STEP = 0.25;
const units = (value) => (value === null ? "—" : Math.round(value).toLocaleString("en-US") + " m");
const coordinates = ([lat, lon]) =>
  `${Math.abs(lat).toFixed(4)}° ${lat < 0 ? "S" : "N"}  ${Math.abs(lon).toFixed(4)}° ${lon < 0 ? "W" : "E"}`;
const titleCase = (s) =>
  s
    .replace(/_/g, " ")
    .replace(/^./, (c) => c.toUpperCase())
    .replace(/\b(gps|vo|c2|rth)\b/gi, (w) => w.toUpperCase());
const nextFrame = () => new Promise((resolve) => requestAnimationFrame(resolve));

function mode(a) {
  if (a.outcome !== "flying") return titleCase(a.outcome.replace("rth:", "Returned · "));
  const leaf = a.behavior.split(" > ").at(-1);
  return (
    { Survey: "Surveying", Takeoff: "Climbing", Land: "Landing", ReturnHome: "Returning" }[leaf] ||
    titleCase(leaf) ||
    "At base"
  );
}

const HINTS = {
  select: "Click a drone to follow it.",
  kill: "Click a drone to make it fail. Its lanes go back to auction.",
};
const MIN_RADIUS = 15;

// One run of the WebAssembly LiveSession. Operator commands (threats, failures) are kept with
// the time they were made, so seeking backwards rebuilds the run and makes them again on cue.
class SurveyFlight {
  constructor(module) {
    this.create = module.cwrap("kl_create", "number", ["string", "number"]);
    this.advance = module.cwrap("kl_advance", null, ["number"]);
    this.api = {
      zone: module.cwrap("kl_zone", "number", ["string", "number", "number", "number"]),
      fail: module.cwrap("kl_fail", "number", ["number"]),
    };
    this.text = (key) => module.UTF8ToString(module.ccall(key, "number", [], []));
    this.commands = [];
  }
  start(text, seed, site, keepCommands = false) {
    if (this.create(text, seed)) throw new Error(this.text("kl_error"));
    if (!keepCommands) this.commands = [];
    this.replay = [...this.commands];
    this.site = site;
    this.layers = JSON.parse(this.text("kl_layers"));
    this.history = Array.from({ length: this.layers.agents }, () => []);
    this.events = [[0, -1, "Survey initialized", ""]];
    this.steps = 0;
    this.record();
  }
  command(name, label, ...args) {
    if (this.api[name](...args)) throw new Error(this.text("kl_error"));
    this.commands.push({ t: this.state.t, name, args, label });
    this.layers = JSON.parse(this.text("kl_layers"));
    this.events.push([this.state.t, name === "fail" ? args[0] : -1, label, ""]);
  }
  step() {
    if (this.state.finished) return;
    while (this.replay.length && this.replay[0].t <= this.state.t + 1e-6) {
      const c = this.replay.shift();
      this.api[c.name](...c.args);
      this.layers = JSON.parse(this.text("kl_layers"));
      this.events.push([c.t, c.name === "fail" ? c.args[0] : -1, c.label, ""]);
    }
    this.advance(STEP);
    this.steps++;
    this.record();
  }
  record() {
    const state = JSON.parse(this.text("kl_state"));
    this.state = state;
    state.agents.forEach((a, i) => {
      const h = this.history[i],
        prev = h.at(-1),
        [n, e, alt] = a.p;
      const d = prev ? prev.d + Math.hypot(n - prev.n, e - prev.e) : 0;
      h.push({ t: state.t, n, e, alt, d, ground: this.site.ground(n, e) });
    });
    const fresh = state.events.filter((ev) => !["behavior", "waypoint_skipped"].includes(ev[2]));
    fresh.sort((a, b) => a[0] - b[0]);
    for (const [t, i, kind, detail] of fresh) this.events.push([t, i, titleCase(kind), detail]);
    if (this.events.length > 100) this.events.splice(0, this.events.length - 100);
  }
}

const map = new SurveyMap(selectAircraft),
  profile = new FlightProfile($("profile"));
let flight,
  site,
  fleet = { models: [] },
  selected = 0,
  playing = false,
  busy = true,
  revision = 0,
  lastNow = 0,
  accumulator = 0;
let logHead = null,
  fleetRows = [];
const errorBox = $("station-error");

function fail(error) {
  busy = false;
  setPlaying(false);
  $("telemetry-state").textContent = "Unavailable";
  errorBox.textContent = error.message || String(error);
  errorBox.hidden = false;
  map.notice(errorBox.textContent);
}
function setPlaying(value) {
  playing = value;
  lastNow = 0;
  accumulator = 0;
  const label = playing
    ? "Pause simulation"
    : flight?.state?.finished
      ? "Replay simulation"
      : "Play simulation";
  $("play").setAttribute("aria-label", label);
  $("play").title = label;
  $("play")
    .querySelector("use")
    .setAttribute("href", "assets/icons.svg#player-" + (playing ? "pause" : "play"));
  $("telemetry-state").textContent = playing ? "Live" : flight?.state?.finished ? "Complete" : "Paused";
  $("telemetry-state").dataset.paused = String(!playing);
}
function selectAircraft(i) {
  if (!flight?.state || !flight.state.agents[i]) return;
  selected = i;
  render();
}
function renderFleet(agents) {
  if (fleetRows.length !== agents.length) {
    fleetRows = agents.map((_, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "fleet-row";
      b.innerHTML =
        '<i class="fleet-dot"></i><strong></strong><small></small><svg class="icon" aria-hidden="true"><use href="assets/icons.svg#chevron-right"/></svg>';
      b.querySelector("i").style.background = colors[i % colors.length];
      b.querySelector("strong").textContent = callsign(i);
      b.onclick = () => selectAircraft(i);
      return b;
    });
    $("fleet").replaceChildren(...fleetRows);
  }
  agents.forEach((a, i) => {
    const b = fleetRows[i];
    b.setAttribute("aria-pressed", String(i === selected));
    b.querySelector("small").textContent = mode(a);
  });
  $("fleet-count").textContent = agents.length + " aircraft";
}
function renderLog() {
  const head = flight.events.at(-1);
  if (head === logHead) return;
  logHead = head;
  const entries = flight.events
    .slice(-35)
    .reverse()
    .map(([t, i, kind, detail]) => {
      const li = document.createElement("li"),
        time = document.createElement("time"),
        text = document.createElement("span");
      time.textContent = clock(t);
      if (i >= 0) {
        const who = document.createElement("span");
        who.className = "who";
        who.style.color = colors[i % colors.length];
        who.textContent = callsign(i);
        text.append(who);
      }
      text.append(kind + (detail ? " · " + detail : ""));
      li.append(time, text);
      return li;
    });
  $("events").replaceChildren(...entries);
}
function render() {
  if (!site || !flight?.state) return;
  const { state, layers, history } = flight,
    a = state.agents[selected],
    p = history[selected].at(-1);
  const msl = site.baseHeight + p.alt,
    speed = Math.hypot(...a.v);
  const heading = speed > 0.45 ? ((Math.atan2(a.v[1], a.v[0]) * 180) / Math.PI + 360) % 360 : null;
  $("callsign").textContent = callsign(selected);
  $("flight-mode").textContent = mode(a);
  $("agl").textContent = p.ground === null ? "—" : (msl - p.ground).toFixed(1);
  $("groundspeed").textContent = speed.toFixed(1);
  $("msl").textContent = units(msl);
  $("ground-elevation").textContent = units(p.ground);
  $("range").textContent = distance(Math.hypot(p.n, p.e));
  $("course").textContent =
    heading === null ? "—" : String(Math.round(heading) % 360).padStart(3, "0") + "° true";
  $("course-needle").style.transform = `rotate(${heading ?? 0}deg)`;
  $("course-needle").style.opacity = heading === null ? 0.3 : 1;
  $("sensors").textContent =
    (a.gps_used ? "GPS" : a.vo ? "Visual" : "Inertial") + " / " + (a.link ? "linked" : "offline");
  $("battery-bar").style.width = Math.max(0, Math.min(100, a.battery)) + "%";
  $("battery-value").textContent = Math.round(a.battery) + "%";
  $("hud-aircraft").textContent = callsign(selected);
  $("hud-agl").textContent = units(p.ground === null ? null : msl - p.ground);
  $("hud-speed").textContent = speed.toFixed(1) + " m/s";
  if (!scrubbing) $("elapsed").textContent = clock(state.t);
  $("duration").textContent = clock(layers.duration);
  const slider = $("timeline");
  slider.max = layers.duration;
  if (!scrubbing) slider.value = Math.round(state.t);
  slider.style.setProperty("--progress", (100 * slider.value) / layers.duration + "%");
  slider.setAttribute("aria-valuetext", clock(Number(slider.value)) + " of " + clock(layers.duration));
  renderFleet(state.agents);
  renderLog();
  map.update(state, history, selected);
  profile.update(history[selected], site, selected);
}

async function runTo(target, token) {
  // Record every simulation tick on a seek, just as during playback. The profile,
  // distance counter and decision log then agree with an uninterrupted run.
  const steps = Math.round(target / STEP);
  let paintTime = performance.now();
  while (flight.steps < steps && !flight.state.finished) {
    const end = performance.now() + 20;
    do {
      flight.step();
    } while (flight.steps < steps && !flight.state.finished && performance.now() < end);
    if (flight.steps < steps && !flight.state.finished) {
      if (performance.now() - paintTime > 200) {
        render();
        paintTime = performance.now();
      }
      await nextFrame();
      if (token !== revision) return false;
    }
  }
  return token === revision;
}
function model() {
  return fleet.models.find((m) => m.id === $("aircraft").value) || { lines: [], energy: "Battery" };
}
function configText() {
  return window.KESTREL_PRESETS[$("scenario").value].text + model().lines.join("\n") + "\n";
}
function seed() {
  const v = Math.round(Number($("seed").value));
  return Number.isFinite(v) && v >= 0 ? v : 1;
}
function describeAircraft() {
  const m = model(),
    note = $("aircraft-note");
  $("energy-label").textContent = m.energy || "Battery";
  note.replaceChildren(m.maker && m.id !== "scenario" ? m.maker + " " + m.name + ". " : "", m.summary || "");
  if (m.assumed) note.append(" Assumed: " + m.assumed);
  (m.published?.sources || []).forEach((url, i) => {
    const a = document.createElement("a");
    a.href = url;
    a.textContent = "source " + (i + 1);
    a.target = "_blank";
    a.rel = "noopener";
    note.append(i ? ", " : " Published figures: ", a);
  });
  if (m.id !== "scenario") note.append(". " + fleet.note.split(". ").find((s) => s.startsWith("Fuel")) + ".");
}
function setTool(tool) {
  if (tool !== "select" && map.in3D) $("flat").click();
  map.setTool(tool);
  document.querySelectorAll("[data-tool]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tool === tool)));
  $("tool-hint").textContent = HINTS[tool] || "Drag on the map to place a " + ZONES[tool].label.toLowerCase() + ".";
}
function command(name, label, ...args) {
  if (busy || !flight?.state) return;
  try {
    flight.command(name, label, ...args);
    map.setLayers(flight.layers);
    render();
  } catch (err) {
    $("tool-hint").textContent = "Refused: " + (err.message || err);
  }
}
async function start({ reloadSite = false, preview = 0 } = {}) {
  if (!flight) return;
  const token = ++revision;
  busy = true;
  errorBox.hidden = true;
  setPlaying(false);
  $("telemetry-state").textContent = "Loading";
  try {
    if (reloadSite || !site) {
      const next = await FieldSite.load($("site").value);
      if (token !== revision) return;
      site = next;
      map.setSite(site);
      $("base-coords").textContent = coordinates(site.meta.base);
      $("base-coords").title = "Simulated launch point";
      const url = new URL(location.href);
      url.searchParams.set("site", $("site").value);
      if (url.href !== location.href) window.history.replaceState(null, "", url);
    }
    flight.start(configText(), seed(), site);
    selected = 0;
    logHead = null;
    map.setMission(flight.layers);
    render();
    if (preview && !(await runTo(preview, token))) return;
    if (token !== revision) return;
    busy = false;
    setPlaying(!flight.state.finished);
    render();
  } catch (err) {
    if (token === revision) fail(err);
  }
}
async function seek(target) {
  if (!site || !flight || busy) return;
  const token = ++revision,
    resume = playing;
  busy = true;
  setPlaying(false);
  $("telemetry-state").textContent = "Seeking";
  try {
    if (target < flight.state.t) flight.start(configText(), seed(), site, true);
    if (!(await runTo(target, token))) return;
    busy = false;
    setPlaying(resume && !flight.state.finished);
    render();
  } catch (err) {
    if (token === revision) fail(err);
  }
}
function frame(now) {
  requestAnimationFrame(frame);
  if (busy || !playing || scrubbing || document.hidden) {
    lastNow = 0;
    return;
  }
  if (lastNow) accumulator += Math.min(0.25, (now - lastNow) / 1000) * Number($("speed").value);
  lastNow = now;
  let changed = false;
  while (accumulator >= STEP && !flight.state.finished) {
    flight.step();
    accumulator -= STEP;
    changed = true;
  }
  if (changed) render();
  if (flight.state.finished) setPlaying(false);
}
let scrubbing = false;
$("timeline").oninput = (ev) => {
  scrubbing = true;
  $("elapsed").textContent = clock(Number(ev.target.value));
  ev.target.style.setProperty("--progress", (100 * ev.target.value) / ev.target.max + "%");
};
$("timeline").onchange = (ev) => {
  scrubbing = false;
  seek(Number(ev.target.value));
};
$("timeline").onpointercancel = () => {
  scrubbing = false;
  render();
};
$("play").onclick = () => {
  if (!site || busy) return;
  if (flight.state.finished) start();
  else setPlaying(!playing);
};
$("restart").onclick = () => start({ reloadSite: true });
$("site").onchange = () => start({ reloadSite: true });
$("scenario").onchange = () => start({ reloadSite: true });
$("seed").onchange = () => start();
$("aircraft").onchange = () => {
  describeAircraft();
  start();
};
document.querySelectorAll("[data-tool]").forEach((b) => (b.onclick = () => setTool(b.dataset.tool)));
map.onZone = ({ key, n, e, r }) => {
  if (r < MIN_RADIUS) {
    $("tool-hint").textContent = "Drag outward to set the radius (at least " + MIN_RADIUS + " m).";
    return;
  }
  command("zone", ZONES[key].label + " placed", key, n, e, r);
};
map.onKill = (i) => command("fail", "Commanded failure", i);
$("export").onclick = () => {
  if (busy || !flight) return;
  const text =
    "# Survey display base: " +
    $("site").value +
    " " +
    coordinates(site.meta.base) +
    "\n" +
    flight.text("kl_export");
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "kestrel-" + $("site").value + "-" + $("scenario").value + "-" + $("aircraft").value + "-seed" + seed() + ".cfg";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
document.addEventListener("keydown", (ev) => {
  if (ev.key === " " && ev.target === document.body) {
    ev.preventDefault();
    $("play").click();
  }
});
document.addEventListener("visibilitychange", () => {
  lastNow = 0;
});
const requested = new URLSearchParams(location.search).get("site");
if ([...$("site").options].some((o) => o.value === requested)) $("site").value = requested;
function utc() {
  $("utc").textContent = new Date().toISOString().slice(11, 19) + " UTC";
}
utc();
setInterval(utc, 1000);
try {
  if (!window.KestrelLive || !window.KESTREL_PRESETS)
    throw new Error("The survey simulator is unavailable. Reload to retry.");
  fleet = await fetch("aircraft.json").then((r) => (r.ok ? r.json() : { models: [] }));
  const choice = new URLSearchParams(location.search).get("aircraft");
  $("aircraft").replaceChildren(
    ...fleet.models.map((m) => new Option(m.id === "scenario" ? m.name : m.maker + " " + m.name, m.id))
  );
  if (fleet.models.some((m) => m.id === choice)) $("aircraft").value = choice;
  describeAircraft();
  flight = new SurveyFlight(await window.KestrelLive());
  await start({ reloadSite: true, preview: 50 });
  requestAnimationFrame(frame);
} catch (err) {
  fail(err);
}
