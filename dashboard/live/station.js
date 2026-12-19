import { FieldSite, callsign, clock, distance } from "./geography.mjs";
import { SurveyMap, ZONES } from "./survey-map.js";
import { FlightProfile } from "./profile.js";
import {
  missions,
  sites,
  template,
  changeSkill,
  config,
  validate,
  estimate,
  version,
  replaySpec,
  weather,
} from "./missions.mjs";
import { setupViews, setView, renderView } from "./layouts.js";
import {
  countries,
  hangarAscending,
  hangarGroup,
  hangarOrder,
  hangarSorts,
  hasRotors,
  loadModels,
  modelLoading,
  models as aircraftNames,
  origins,
  specs,
  studioAngles,
  previewModel,
} from "./airframes.mjs";
import { Recorder, Engine, Coverage, summary } from "./recorder.mjs";
import {
  esc,
  btn,
  icon,
  metric,
  stats,
  table,
  choose,
  aircraftReference,
  form,
  preview,
  checklist,
  fleetRows,
  instruments,
  eventButton,
  inspect,
} from "./views.js";
import { drawCamera } from "./scene.js";
import { studio, experiment, compare, validation, results } from "./studio.js";
import { reportView, workload, replayView, briefDebrief } from "./reports.js";
import { rescueTracks } from "./rescue-world.mjs";
import { worldPanel } from "./rescue-view.js";
import { annunciation, statusBar } from "./hud.js";
import { hoverMenu, slidingUnderline, springPicker } from "./motion.js";
import { planTutorial } from "./tutorial.js";

const $ = (id) => document.getElementById(id);
const each = (sel, fn) => document.querySelectorAll(sel).forEach(fn);
const presets = window.KESTREL_PRESETS;
const map = new SurveyMap(select),
  profile = new FlightProfile($("profile"));
const underline = slidingUnderline(document.querySelector(".masthead nav"), document.querySelector(".masthead"));
hoverMenu($("viewButton"), $("viewList"), [$("views")]);
hoverMenu($("layers-button"), $("layer-menu"), [$("layers-button"), $("layer-menu")]);
const next = () => new Promise(requestAnimationFrame);
const current = () => rec.frames[k];
const model = (p) => models.find((a) => a.id === p.profile);
const key = "kestrel-command.";
const load = (name, fallback = []) => {
  try {
    return JSON.parse(localStorage.getItem(key + name)) ?? fallback;
  } catch {
    return fallback;
  }
};
const save = (name, data) => localStorage.setItem(key + name, JSON.stringify(data));
const prefs = load("settings", { theme: "night", density: "compact", units: "metric", layout: "normal" });
const ack = new Set(),
  decisions = new Map();
let models,
  engine,
  rec,
  k,
  coverage,
  counts,
  selected = 0,
  tab = "operate",
  draft,
  undo = [],
  redo = [];
let running = false,
  busy = false,
  credit = 0,
  generation = 0,
  siteToken = 0,
  timer,
  marks = [],
  photos = [],
  commands = [],
  pop,
  job,
  review;
const modal = $("sheet");
const tutorial = planTutorial();
let flagged = false,
  scheduled = [],
  simulationBusy = 0,
  simulated = 0;
setupViews(
  prefs,
  () => save("settings", prefs),
  () => {
    setCamera(false);
    instructor(false);
    changeTab("operate");
  },
  render
);
$("movieTools").onchange = (e) => (e.target.id === "subject1" ? select(Number(e.target.value)) : render());
$("mainFeed").onpointerdown = (e) => {
  if ($("camera1").value !== "chase") return;
  $("mainFeed").setPointerCapture(e.pointerId);
  const start = e.clientX,
    angle = map.orbit ?? 0.48;
  $("mainFeed").onpointermove = (ev) => {
    map.orbit = angle + (ev.clientX - start) / 160;
    render();
  };
};
$("mainFeed").onlostpointercapture = () => ($("mainFeed").onpointermove = null);
function toast(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 3600);
}
function error(e) {
  if (modal.open) {
    $("sheetError")?.remove();
    $("content").insertAdjacentHTML(
      "afterbegin",
      '<p id="sheetError" class="danger">' + esc(e.message) + "</p>"
    );
    modal.scrollTop = 0;
  } else toast(e.message);
}
function show(title, html) {
  play(false);
  $("sheet-title").textContent = title;
  $("content").innerHTML = html;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function download(name, value, type = "application/json") {
  const blob =
    value instanceof Blob
      ? value
      : new Blob([typeof value === "string" ? value : JSON.stringify(value)], { type });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
function play(on) {
  running = on;
  credit = 0;
  const button = $("play");
  button.innerHTML = icon(on ? "player-pause" : "player-play");
  button.title = on ? "Pause simulation" : "Play simulation";
  button.setAttribute("aria-label", button.title);
}
function tool(id = "select") {
  if (id !== "select" && map.in3D) map.perspective(false);
  map.setTool(id);
  each("[data-tool]", (b) => b.setAttribute("aria-pressed", b.dataset.tool === id));
  const hint = ZONES[id]
    ? "Drag to draw a " + ZONES[id].label.toLowerCase() + "."
    : {
        kill: "Select an aircraft to simulate a failure.",
        select: "Select an aircraft to inspect it.",
        pin: "Tap a point on the map.",
        measure: "Drag between two points.",
        area: "Drag to draw survey bounds.",
        priority: "Drag inside the survey area.",
      }[id];
  $("tool-hint").textContent = hint;
  if (id !== "select" && $("instructor").hidden) toast(hint);
}
// Red banner while an air-defense missile is in the air (6 s), then briefly after impact.
function missileAlert(t, events) {
  const inbound = events.filter((e) => e.kind === "missile_inbound" && t < e.t + 6);
  const down = events.filter((e) => e.kind === "shot_down" && t < e.t + 4);
  const box = $("missileAlert");
  box.hidden = !inbound.length && !down.length;
  if (box.hidden) return;
  box.innerHTML = inbound.length
    ? "<strong>Missile inbound</strong>" +
      inbound.map((e) => callsign(e.id) + " · impact in " + Math.max(0, Math.ceil(e.t + 6 - t)) + " s").join("<br>")
    : "<strong>Shot down</strong>" + down.map((e) => callsign(e.id)).join(" · ");
}
function select(i) {
  if (!rec || i < 0 || i >= rec.plan.count || tab === "plan") return;
  selected = i;
  render();
}
function setCamera(on) {
  $("camera").hidden = !on;
  $("cameraButton").setAttribute("aria-pressed", on);
  if (on) camera();
}
function camera() {
  if (tab === "plan" || !rec) return;
  if ($("camera").hidden && (!pop || pop.closed)) return;
  const a = current().reports[selected],
    feed = $("feed").value;
  map.samplesForCamera = rec.history[selected].slice(Math.max(0, k - 300), k + 1);
  drawCamera($("video"), feed, map, a, current().t);
  $("sensorFoot").textContent = callsign(selected) + " · Synthetic " + feed + " · " + clock(current().t);
  if (pop && !pop.closed && pop.document.querySelector("canvas"))
    pop.document.querySelector("canvas").getContext("2d").drawImage($("video"), 0, 0);
}
function render() {
  if (!rec || tab === "plan") return;
  const f = current(),
    p = rec.plan;
  counts = coverage.seek(k);
  map.engineering = $("lens").value === "engineering";
  const shown = f.reports.map((a, i) => (map.engineering && !a.lost ? f.agents[i] : a));
  map.setLayers(f.layers);
  map.update(
    { ...f, agents: shown, rescue: rescueTracks(rec, k) },
    rec.history.map((h) => h.slice(0, k + 1)),
    selected
  );
  if (!document.querySelector(".profile-panel").hidden)
    profile.update(rec.history[selected].slice(0, k + 1), rec.site, selected);
  camera();
  const done = f.lanes.filter((x) => x[1] >= 0).length;
  $("progress").textContent = f.lanes.length ? done + " / " + f.lanes.length : f.finished ? "End" : "Skill";
  $("observed").textContent = Math.round(counts.pct) + "%";
  $("active").textContent =
    f.reports.filter((a) => !a.lost && a.outcome === "flying").length + " / " + f.agents.length;
  $("elapsed").textContent = clock(f.t);
  $("duration").textContent = clock(rec.frames.at(-1).finished ? rec.frames.at(-1).t : rec.layers.duration);
  $("timeline").max = rec.frames.at(-1).finished ? rec.frames.at(-1).t : rec.layers.duration;
  $("timeline").value = f.t;
  renderView(rec, k, selected, marks, prefs, map, flagged);
  const events = rec.events.slice(0, f.eventCount);
  missileAlert(f.t, events);
  $("ticks").innerHTML = [
    ...events.filter((e) => ["Warning", "Critical", "Advisory"].includes(e.level)),
    ...marks,
  ]
    .map(
      (e) =>
        '<i style="left:' + (100 * e.t) / $("timeline").max + '%" class="' + (e.level || "bookmark") + '"></i>'
    )
    .join("");
  $("legend").textContent =
    (k < rec.frames.length - 1
      ? "Replay"
      : f.finished
        ? "Complete"
        : busy
          ? "Simulating"
          : map.engineering
            ? "Truth + estimate"
            : "Estimate") + (map.flags.coverage ? "  ·  Mint observed  /  Blue repeat  /  Amber >90 s" : "");
  $("tutorial").disabled = busy;
  $("finish").disabled = busy || f.finished;
  $("insTools").disabled = busy || k < rec.frames.length - 1 || f.finished;
  if ($("insTools").disabled && !$("instructor").hidden) instructor(false);
  const lights = annunciation(rec, k, ack);
  $("masterWarning").dataset.lit = lights.warning > 0;
  $("masterCaution").dataset.lit = lights.caution > 0;
  $("vehicleBar").innerHTML = statusBar(rec, k, selected);
  if (tab === "operate") {
    $("fleet").innerHTML = fleetRows(f, selected);
    $("instruments").innerHTML = instruments(f, selected, rec, prefs.units === "imperial", map.engineering);
    const important = events.map((e, i) => [e, i]).filter(([e]) => e.level !== "Trace" && !ack.has(e.key));
    const urgent = important.filter(([e]) => e.level === "Critical");
    const hot = urgent.length ? urgent : important.filter(([e]) => e.level === "Warning");
    const feed = Array.from(new Set([...hot.slice(-1), ...important.reverse()])).slice(0, 5);
    $("events").innerHTML =
      feed.map(([e, i]) => eventButton(e, i)).join("") || '<p class="pad muted">No new alerts.</p>';
  } else if (tab !== "studio") {
    $("workspace").innerHTML =
      tab === "fleet"
        ? workload(rec, k, selected, counts)
        : tab === "replay"
          ? replayView(rec, k, marks, photos)
          : briefDebrief(rec, k, counts);
  }
}
function highlightTab(id) {
  each("nav [data-go]", (b) =>
    b.dataset.go === id ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")
  );
  underline();
}

// Keep the station and its draft mounted behind the two lazy-loaded workspaces.
const batch = $("results");
const pilot = $("pilot");
const inStation = () => batch.hidden && pilot.hidden;
const stationTitle = document.title;
const batchRoute = /^#monte-carlo(?:\/([\w-]+(?:\/\d+)?))?\/?$/;
const pilotRoute = /^#drone-simulator\/?$/;
let missionHash = history.state?.missionHash || "";
function syncWorkspace() {
  const route = location.hash.match(batchRoute);
  const flying = pilotRoute.test(location.hash);
  if (!route && !flying && inStation()) return;
  if (!batch.hidden && !route) batch.dispatchEvent(new Event("pause-review"));
  if (!pilot.hidden && !flying) pilot.dispatchEvent(new Event("pause-flight"));
  batch.hidden = !route;
  pilot.hidden = !flying;
  $("station").inert = !inStation();
  document.body.toggleAttribute("data-results", !inStation());
  document.title = flying ? "Drone Simulator · Kestrel Autonomy" : route ? "Monte Carlo · Kestrel Autonomy" : stationTitle;
  highlightTab(flying ? "drone-simulator" : route ? "monte-carlo" : tab);
  window.scrollTo(0, 0);
  if (inStation()) return;
  history.replaceState({ missionHash }, "", location.href);
  tutorial.end();
  play(false);
  modal.close();
  if (flying) {
    if (!pilot.hasAttribute("src")) pilot.src = "pilot.html";
    pilot.contentWindow.focus();
    return;
  }
  const run = route[1] || batch.dataset.run || "";
  if (!batch.hasAttribute("src")) {
    batch.src = "../monte-carlo.html#" + run;
  } else {
    batch.dispatchEvent(new CustomEvent("open-run", { detail: run }));
  }
}
batch.addEventListener("run-selected", ({ detail }) => {
  if (batch.hidden || !/^[\w-]+\/\d+$/.test(detail)) return;
  batch.dataset.run = detail;
  history.replaceState({ missionHash }, "", "#monte-carlo/" + detail);
});
window.addEventListener("hashchange", (e) => {
  if (inStation()) missionHash = new URL(e.oldURL).hash;
  syncWorkspace();
});
function switchWorkspace(id) {
  if (id === "monte-carlo" || id === "drone-simulator") {
    if (id === "monte-carlo" ? batch.hidden : pilot.hidden) location.hash = id;
    else if (id === "drone-simulator") pilot.contentWindow.focus();
    return;
  }
  if (!inStation()) {
    history.pushState(null, "", missionHash || location.pathname + location.search);
    syncWorkspace();
    if (id === tab) return;
  }
  changeTab(id);
}
function changeTab(id) {
  if (!rec || busy || !["operate", "fleet", "studio", "replay", "plan", "debrief"].includes(id)) return;
  if (id === "plan" && tab === "plan") return;
  if (id !== "operate" && id !== "fleet") play(false);
  if (tab === "plan") {
    tutorial.end();
    ++siteToken;
    map.planning = false;
    map.plan = rec.plan;
    map.setSite(rec.site);
    map.setMission(rec.layers);
    draft = null;
    tool();
  }
  tab = id;
  setView(prefs, tab, map, rec, selected);
  if (inStation()) highlightTab(id);
  $("operate").hidden = id !== "operate";
  $("vehicleBar").hidden = id === "plan";
  $("workspace").hidden = id === "operate";
  $("rail").scrollTop = 0;
  each(
    ".transport button,.transport input,#cameraButton,#insTools,#finish,#profileToggle",
    (b) => (b.disabled = id === "plan")
  );
  if (id === "plan") {
    setCamera(false);
    instructor(false);
    map.planning = true;
    undo = [];
    redo = [];
    document.querySelector(".profile-panel").hidden = true;
    setDraft(structuredClone(rec.plan));
  } else if (id === "studio") $("workspace").innerHTML = studio(rec.plan, job?.active, load("experiments"));
  if (id !== "plan") render();
}
function command(kind, ...args) {
  try {
    if (busy || tab === "plan" || k !== rec.frames.length - 1 || current().finished)
      throw Error("Return to the latest unfinished frame first.");
    if (commands.length >= 48) throw Error("This run already has 48 instructor changes.");
    const layers = engine.command(kind, ...args);
    commands.push([k, kind, ...args]);
    rec.action(k, kind, args);
    rec.layers = layers;
    current().layers = layers;
    tool();
    render();
    toast("Simulation updated. The next sample will reflect the change.");
  } catch (e) {
    error(e);
  }
}
function replayActions() {
  while (scheduled[0]?.[0] === k) {
    const row = scheduled.shift();
    rec.layers = current().layers = engine.command(...row.slice(1));
    commands.push(row);
    rec.action(k, row[1], row.slice(2));
  }
}
function advance() {
  if (k < rec.frames.length - 1) {
    k++;
    return;
  }
  if (current().finished) return;
  const started = performance.now();
  engine.advance(0.5);
  const state = engine.state();
  if (state.t <= current().t && !state.finished) throw Error("The simulator clock stopped.");
  simulated += state.t - current().t;
  rec.push({ ...state, nextTime: engine.time(), layers: rec.layers }, (i) => engine.tree(i));
  k++;
  replayActions();
  simulationBusy += performance.now() - started;
}
async function seek(time) {
  if (tab === "plan" || !rec) return;
  play(false);
  const token = ++generation;
  time = Math.min(rec.layers.duration, Math.max(0, time));
  k = rec.at(time);
  busy = true;
  try {
    let mark = performance.now();
    while (current().t + 0.24 < time && !current().finished) {
      advance();
      if (performance.now() - mark > 45) {
        render();
        await next();
        if (token !== generation) return;
        mark = performance.now();
      }
    }
  } finally {
    if (token === generation) {
      busy = false;
      render();
    }
  }
}

function setDraft(plan, fit = true, redraw = true) {
  draft = plan;
  loadPlanModels(plan);
  if (redraw) $("workspace").innerHTML = form(plan, models);
  tutorial.refresh();
  if ($("plannedModel")) previewModel($("plannedModel"), plan.profile);
  const siteReady = map.site.path === "assets/atlas/" + plan.site + "/";
  $("preview").innerHTML = preview(plan, model(plan), siteReady ? map.site : undefined);
  if (!siteReady) {
    const token = ++siteToken;
    FieldSite.load(plan.site)
      .then((site) => {
        if (token !== siteToken || draft?.site !== plan.site) return;
        map.setSite(site);
        setDraft(draft, true, false);
      })
      .catch(error);
    return;
  }
  const [s, w, n, e] = plan.area;
  const lanes = Array.from({ length: Math.min(48, estimate(plan, model(plan)).lanes) }, (_, j) => [
    s,
    w + j * plan.spacing,
    n,
    w + j * plan.spacing,
  ]);
  map.visibility = weather[plan.weather][1];
  map.plan = plan;
  map.setLayers({ ...rec.layers, survey: plan.area, lanes });
  map.update({ lanes: [], agents: [], t: 0 }, [], 0);
  if (fit) map.fit();
  $("legend").textContent = "Plan preview · " + sites[plan.site];
}
// A single aircraft type flies its own survey: area, lanes and altitude sized to its cruise and
// turns, so a jet's lanes span the field map and a quadcopter's a few fields. Mixed fleets,
// ships and skills keep the exercise's own area and the generic physics.
function ownSurvey(plan) {
  const base = template(plan.id, presets, model(plan));
  if (!base.preset || plan.fleet.length || plan.skill !== "survey") return { ...plan, preset: false };
  return { ...plan, preset: true, area: base.area, alt: base.alt, spacing: base.spacing, priority: base.priority };
}
function edit(next, fit = false, redraw = true) {
  undo.push(draft);
  if (undo.length > 60) undo.shift();
  redo = [];
  setDraft(next, fit, redraw);
}
$("workspace").addEventListener("submit", (e) => e.preventDefault());
$("workspace").addEventListener("change", (e) => {
  if (!e.target.closest("#planner")) return;
  const { id, value, type, checked } = e.target;
  if (id === "scenario") return edit(template(value, presets), true);
  if (id === "aircraft") {
    const fleet = draft.fleet.slice();
    if (fleet.length) fleet[0] = value;
    edit(ownSurvey({ ...draft, profile: value, fleet }), true);
    tutorial.aircraftChosen();
    return;
  }
  if (id === "mixed") {
    const fleet = checked
      ? Array.from({ length: draft.count }, (_, i) =>
          i === 0 ? draft.profile : ["bolt", "ghostx", "vbat"][i % 3]
        )
      : [];
    return edit({ ...draft, fleet, preset: false });
  }
  if (id.startsWith("member")) {
    const fleet = draft.fleet.slice();
    fleet[Number(id.slice(6))] = value;
    return edit({ ...draft, fleet });
  }
  if (!e.target.checkValidity()) {
    e.target.reportValidity();
    return;
  }
  const p = { ...draft, [id]: type === "number" ? Number(value) : type === "checkbox" ? checked : value };
  if (id === "skill") return edit(changeSkill(p, value, presets), true);
  if (p.count === 1) {
    p.loss = 0;
    p.fleet = [];
  } else if (p.fleet.length) p.fleet = Array.from({ length: p.count }, (_, i) => p.fleet[i] || p.profile);
  edit(p, id === "site", ["count", "skill"].includes(id));
});
map.onSketch = (type, pts) => {
  tool();
  const [s, w, n, e] = pts;
  if (type === "measure") {
    map.measure = pts;
    map.invalidate();
    toast(
      distance(Math.hypot(n - s, e - w)) +
        " · Bearing " +
        Math.round(((Math.atan2(e - w, n - s) * 180) / Math.PI + 360) % 360) +
        "°"
    );
    return;
  }
  const p = draft || rec.plan;
  const box = [Math.min(s, n), Math.min(w, e), Math.max(s, n), Math.max(w, e)];
  const updated =
    type === "pin"
      ? { ...p, marks: [...p.marks, pts] }
      : { ...p, [type]: box, ...(type === "area" ? { priority: null } : {}) };
  try {
    validate(updated, model(updated), map.site);
    if (draft) edit(updated);
    else {
      rec.plan = map.plan = updated;
      map.invalidate();
    }
  } catch (e) {
    error(e);
  }
};
map.onZone = ({ key, n, e, r }) =>
  r < 15 ? toast("Draw a radius of at least 15 m.") : command("zone", key, n, e, r);
map.onKill = (i) => command("fail", i);
function instructor(on) {
  $("instructor").hidden = !on;
  $("insTools").setAttribute("aria-pressed", on);
  if (!on) tool();
}
function planFile(plan) {
  return { version, plan: validate(plan, model(plan)), build: window.KESTREL_BUILD };
}
function readPlan(data) {
  if (data?.version !== version) throw Error("Unsupported plan version.");
  return validate(data.plan);
}
async function start(plan, at = 0, autoplay = false, spec = null) {
  validate(plan, model(plan));
  loadPlanModels(plan);
  play(false);
  const token = ++generation;
  busy = true;
  try {
    const site = await FieldSite.load(plan.site);
    if (token !== generation) return;
    const cfg = config(plan, presets, models, site),
      layers = engine.start(cfg, plan.seed);
    const record = new Recorder(plan, layers, site, estimate(plan, model(plan)).seconds);
    record.push({ ...engine.state(), nextTime: engine.time(), layers }, (i) => engine.tree(i));
    rec = record;
    coverage = map.coverage = new Coverage(rec);
    selected = 0;
    k = 0;
    marks = spec?.marks || [];
    photos = [];
    commands = [];
    ack.clear();
    decisions.clear();
    scheduled = spec?.commands.slice() || [];
    replayActions();
    draft = null;
    map.planning = false;
    map.measure = null;
    map.plan = plan;
    map.setSite(site);
    map.setMission(layers);
    tool();
    instructor(false);
    $("title").textContent = missions[plan.id].title;
    $("where").textContent =
      sites[plan.site] +
      "  ·  " +
      (plan.fleet.length
        ? plan.fleet.map((id) => aircraftNames[id]).join(" / ")
        : plan.count + " × " + [model(plan).maker, aircraftNames[plan.profile]].filter(Boolean).join(" ")) +
      "  ·  Seed " +
      plan.seed;
    $("datum-note").textContent =
      (plan.grid ? "Terrain grid" : missions[plan.id].ship ? "Moving deck" : "Flat surface") +
      " · Base " +
      Math.round(site.baseHeight) +
      " m MSL";
    $("feed").querySelector("[value=deck]").disabled = !missions[plan.id].ship;
    if (!missions[plan.id].ship && $("feed").value === "deck") $("feed").value = "rgb";
    $("station-error").hidden = true;
    busy = false;
    changeTab("operate");
    map.fit();
    if (at) await seek(at);
    if (spec?.build && spec.build !== window.KESTREL_BUILD)
      toast("Recorded with another build. This replay uses the current simulator.");
    if (autoplay && inStation() && !current().finished && !modal.open) play(true);
  } finally {
    if (generation === token) busy = false;
  }
}
function settings() {
  document.documentElement.dataset.theme = prefs.theme;
  document.documentElement.dataset.density = prefs.density;
  document.body.dataset.layout = prefs.layout;
  document.body.style.setProperty("--rail", prefs.layout === "custom" ? (prefs.width || 355) + "px" : "");
}
const flagPath = (id) => "assets/vendor/flag-" + origins[id] + ".svg";
function aircraftFlag(id) {
  const country = countries[origins[id]];
  return `<img class="aircraft-flag" src="${flagPath(id)}" alt="${country}" title="${country}">`;
}
const planModels = (p) => [p.profile, ...p.fleet];
function modelReady(id) {
  if (rec && planModels(rec.plan).includes(id)) render();
  if ($("plannedModel") && draft?.profile === id) previewModel($("plannedModel"), id);
  const thumbnail = document.querySelector('#modelShelf [data-model="' + id + '"] canvas');
  if (thumbnail) previewModel(thumbnail, id);
  if ($("plane")?.value === id) $("plane").onchange();
}
// Fetch only the models a plan flies; the hangar fetches the rest when it opens.
const loadPlanModels = (p) => loadModels(modelReady, planModels(p)).catch((e) => console.warn(e.message));
function hangarPicker(id, label, items, selected) {
  const rows = Object.entries(items).map(([value, text]) =>
    `<div role="option" id="${id}-${value}" data-value="${value}">` +
    (id === "plane" ? aircraftFlag(value) : "") + "<span>" + esc(text) + "</span></div>"
  );
  return `<div class="field hangar-picker">
    <label for="${id}" id="${id}Label">${label}</label>
    <button type="button" id="${id}" role="combobox" aria-expanded="false" aria-controls="${id}List" value="${esc(selected)}"></button>
    <div class="panel hangar-list" id="${id}List" role="listbox" aria-labelledby="${id}Label" hidden>${rows.join("")}</div>
  </div>`;
}
function setupHangarCatalog(plane) {
  const choices = { ...load("hangarGroups", {}) };
  const group = $("modelGroup"), sort = $("hangarSort"), direction = $("sortDirection");
  const syncPlane = springPicker(plane), syncSort = springPicker(sort);
  const shelf = $("modelShelf");
  const list = $("planeList");
  const options = new Map(Array.from(list.children, (o) => [o.dataset.value, o]));
  const cards = new Map(Array.from(shelf.children, (b) => [b.dataset.model, b]));
  let filter = "all", selectedId = plane.value, ascending = hangarAscending(sort.value);
  const apply = (next) => {
    filter = next;
    const matches = (id) => filter === "all" || hangarGroup(id, choices) === filter;
    const order = hangarOrder(models, sort.value, ascending);
    const visible = [];
    // Move existing nodes to retain their loaded previews and event handlers.
    for (const { id, label } of order) {
      const card = cards.get(id);
      card.hidden = !matches(id);
      card.querySelector("small").textContent = label;
      if (!card.hidden) visible.push(options.get(id));
    }
    shelf.replaceChildren(...order.map(({ id }) => cards.get(id)));
    shelf.scrollTop = 0;
    syncSort();
    direction.textContent = ascending ? "↑" : "↓";
    direction.title = hangarSorts[sort.value] + (ascending ? " ascending" : " descending") + ". Reverse order";
    direction.setAttribute("aria-label", direction.title);
    const empty = !visible.length;
    each("[data-hangar-group]", (b) => b.setAttribute("aria-pressed", b.dataset.hangarGroup === filter));
    each("[data-angle]", (b) => (b.disabled = empty));
    each(".hangar-stage, #modelShelf, #modelInfo, #modelActions", (el) => (el.hidden = empty));
    $("emptyHangar").hidden = !empty;
    plane.disabled = empty;
    list.replaceChildren(...visible);
    if (empty) {
      plane.value = "";
      plane.title = "";
      syncPlane();
      $("emptyGroup").textContent = filter === "single" ? "Single-use drones" : "Reusable drones";
      return;
    }
    plane.value = matches(selectedId) ? selectedId : visible[0].dataset.value;
    plane.onchange();
  };
  sort.onchange = () => {
    ascending = hangarAscending(sort.value);
    apply(filter);
  };
  direction.onclick = () => {
    ascending = !ascending;
    apply(filter);
  };
  each("[data-hangar-group]", (b) => (b.onclick = () => apply(b.dataset.hangarGroup)));
  $("browseModels").onclick = () => {
    apply("all");
    group.focus();
  };
  group.onchange = () => {
    choices[selectedId] = group.value;
    try {
      save("hangarGroups", choices);
    } catch {
      toast("Group updated for this visit. Browser storage is unavailable.");
    }
    if (filter !== "all" && filter !== group.value) apply("all");
  };
  return {
    apply,
    select(id) {
      selectedId = id;
      syncPlane();
      group.value = hangarGroup(id, choices);
    },
  };
}
function debutNote(debut) {
  if (!debut) return "";
  const basis = debut.source
    ? '<a href="' + esc(debut.source) + '" target="_blank" rel="noopener">' + esc(debut.basis) + ' ↗</a>'
    : esc(debut.basis);
  return "<small>" + (debut.estimated ? "Estimated debut ~" : "Debut ") + debut.year + " · " + basis + "</small>";
}
const actions = {
  preset: () => edit(ownSurvey(draft), true),
  models: (initial) => {
    show(
      "Aircraft hangar",
      '<div class="hangar"><div class="hangar-head">' +
        hangarPicker(
          "plane",
          "Aircraft",
          aircraftNames,
          initial || draft?.profile || current().reports[selected].model
        ) +
        '<div class="segmented" role="group" aria-label="Model view">' +
        '<button data-angle="studio">Studio</button><button data-angle="top">Top</button><button data-angle="side">Side</button></div>' +
        '<div class="hangar-groups"><span id="hangarGroupTitle">Drone type</span>' +
        '<div class="segmented" role="group" aria-labelledby="hangarGroupTitle">' +
        '<button data-hangar-group="all" aria-pressed="true">All</button>' +
        '<button data-hangar-group="single" aria-pressed="false">Single-use drones</button>' +
        '<button data-hangar-group="reusable" aria-pressed="false">Reusable drones</button></div></div>' +
        '<div class="hangar-sort">' + hangarPicker("hangarSort", "Sort by:", hangarSorts, "name") +
        '<button type="button" id="sortDirection"></button></div></div>' +
        '<div id="emptyHangar" hidden><h3 id="emptyGroup"></h3>' +
        '<p role="status">This group is empty. Choose a model in All and use the Group menu to add it here.</p>' +
        '<button id="browseModels" class="outline">Browse all models</button></div>' +
        '<div class="hangar-stage"><canvas id="modelViewer" width="1120" height="660" aria-label="Interactive Blender aircraft" tabindex="0"></canvas>' +
        '<div class="spread"><small>Drag or use arrow keys to orbit</small><label><input id="spinRotor" type="checkbox"> Animate propellers</label>' +
        '<label class="model-group" title="Saved in this browser">Group<select id="modelGroup">' +
        '<option value="">Ungrouped</option><option value="single">Single-use</option><option value="reusable">Reusable</option>' +
        '</select></label></div></div>' +
        '<div id="modelShelf" role="group" aria-label="Aircraft models">' +
        Object.entries(aircraftNames)
          .map(
            ([id, name]) =>
              '<button data-model="' +
              id +
              '"><canvas width="384" height="240"></canvas><b>' +
              aircraftFlag(id) +
              name +
              "</b><small></small></button>"
          )
          .join("") +
        '</div><div id="modelInfo" aria-live="polite"></div>' +
        '<div class="hangar-actions" id="modelActions"></div></div>'
    );
    const canvas = $("modelViewer"),
      plane = $("plane"),
      spin = $("spinRotor");
    each("#modelShelf button", (b) => {
      previewModel(b.querySelector("canvas"), b.dataset.model);
      b.onclick = () => {
        plane.value = b.dataset.model;
        plane.onchange();
      };
    });
    const catalog = setupHangarCatalog(plane);
    let yaw,
      pitch,
      shown,
      animation,
      drag = false;
    const draw = () => {
      cancelAnimationFrame(animation);
      if (!canvas.isConnected || !modal.open || plane.disabled) return;
      if (!previewModel(canvas, plane.value, yaw, pitch, spin.checked ? performance.now() / 1000 : 0)) {
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "#fff";
        ctx.font = "26px Barlow";
        ctx.textAlign = "center";
        ctx.fillText(
          modelLoading(plane.value) ? "Loading 3D model…" : "3D preview needs WebGL and the model file.",
          canvas.width / 2,
          canvas.height / 2
        );
      }
      if (spin.checked) animation = requestAnimationFrame(draw);
    };
    const setAngle = (name) => {
      each("[data-angle]", (b) => b.setAttribute("aria-pressed", b.dataset.angle === name));
      if (name) {
        const views = { studio: studioAngles, top: [0, Math.PI / 2], side: [Math.PI / 2, 0] };
        [yaw, pitch] = views[name];
      }
      draw();
    };
    each("[data-angle]", (b) => (b.onclick = () => setAngle(b.dataset.angle)));
    canvas.onpointerdown = (e) => {
      canvas.setPointerCapture(e.pointerId);
      drag = true;
    };
    canvas.onlostpointercapture = () => (drag = false);
    canvas.onpointermove = (e) => {
      if (drag) {
        yaw += e.movementX * 0.012;
        pitch += e.movementY * 0.012;
        setAngle(null);
      }
    };
    canvas.onkeydown = (e) => {
      const dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
      if (dir) {
        e.preventDefault();
        yaw += dir[0] * 0.18;
        pitch += dir[1] * 0.18;
        setAngle(null);
      }
    };
    spin.onchange = draw;
    plane.onchange = () => {
      const id = plane.value;
      catalog.select(id);
      plane.title = countries[origins[id]];
      spin.parentElement.hidden = !hasRotors(id);
      if (spin.parentElement.hidden) spin.checked = false;
      if (shown === id) return draw();
      shown = id;
      each("#modelShelf button", (b) => b.setAttribute("aria-pressed", b.dataset.model === id));
      const entry = models.find((m) => m.id === id);
      const title = [entry.maker, entry.name].filter(Boolean).join(" ");
      const [cost, speed, height, range] = specs[id];
      canvas.setAttribute("aria-label", title + " · interactive 3D model");
      $("modelInfo").innerHTML =
        '<div class="model-title"><h3>' + aircraftFlag(id) + esc(title) + "</h3>" +
        stats([["Avg cost", cost], ["Max speed", speed], ["Max height", height], ["Max range", range]]) +
        "</div><p>" + esc(entry.summary) + "</p>" +
        aircraftReference(entry);
      $("modelActions").innerHTML = btn("choosePlane", "Use in plan", true) +
        "<small>Simulation preset · Visual model</small>" + debutNote(entry.debut);
      setAngle("studio");
    };
    loadModels(modelReady).catch((e) => console.warn(e.message));
    catalog.apply("all");
  },
  choosePlane: () => {
    const id = $("plane").value;
    if (!Object.hasOwn(aircraftNames, id)) return;
    modal.close();
    if (tab !== "plan") changeTab("plan");
    if (draft) {
      edit(ownSurvey({ ...draft, profile: id, fleet: [] }), true);
      tutorial.aircraftChosen();
    }
  },
  filterFlags: () => {
    flagged = !flagged;
    render();
  },
  collapse: () => {
    document.body.classList.toggle("no-detail");
  },
  center: () => map.map.panTo(map.site.latLng(...current().reports[selected].p)),
  mapView: () => {
    prefs.view = "survey";
    save("settings", prefs);
    changeTab("operate");
  },
  area: () => tool("area"),
  priority: () => tool("priority"),
  clearPriority: () => edit({ ...draft, priority: null }),
  undo: () => {
    if (undo.length) {
      redo.push(draft);
      setDraft(undo.pop());
    }
  },
  redo: () => {
    if (redo.length) {
      undo.push(draft);
      setDraft(redo.pop());
    }
  },
  preflight: () => {
    if (!$("planner").reportValidity()) return;
    if (map.site.path !== "assets/atlas/" + draft.site + "/") throw Error("Wait for the new site to load.");
    config(draft, presets, models, map.site);
    show("Preflight review", checklist(draft, model(draft), map.site));
    tutorial.preflight();
  },
  edit: () => modal.close(),
  launch: async () => {
    const guided = tutorial.active;
    tutorial.end();
    modal.close();
    await start(draft, 0, true);
    if (guided) $("mission").scrollIntoView({ block: "nearest" });
  },
  cancelPlan: () => changeTab("operate"),
  save: () => {
    const item = planFile(draft);
    save("plans", [item, ...load("plans")].slice(0, 30));
    toast("Plan saved on this device.");
  },
  library: () => {
    const rows = load("plans").map(({ plan }, i) => [
      esc(missions[plan.id]?.title),
      esc(sites[plan.site]),
      esc(plan.note || "Seed " + plan.seed),
      '<button class="button" data-load="' +
        i +
        '">Load</button> <button data-remove="' +
        i +
        '">Remove</button>',
    ]);
    show(
      "Plan library",
      '<div class="stack"><div class="row">' +
        btn("exportPlan", "Download plan") +
        btn("upload", "Import JSON") +
        btn("share", "Share plan") +
        "</div>" +
        (rows.length
          ? table(["Exercise", "Site", "Note", ""], rows)
          : "<p>No plans saved on this device yet.</p>") +
        "</div>"
    );
  },
  exportPlan: () => download("kestrel-plan.json", planFile(draft || rec.plan)),
  upload: () => $("importer").click(),
  share: async () => {
    const data = planFile(draft || rec.plan);
    data.t = draft ? 0 : current().t;
    if (!draft) {
      data.commands = commands.filter((r) => r[0] <= k);
      data.marks = marks.filter((m) => m.t <= data.t);
    }
    const url = new URL(".", location.href);
    url.hash = "plan=" + encodeURIComponent(JSON.stringify(data));
    const warn =
      "This link includes the plan, briefing, markers and any bookmarks or instructor actions through the selected frame.";
    show(
      "Share simulation",
      '<div class="stack"><p>' +
        warn +
        '</p><input id="permalink" readonly aria-label="Simulation link">' +
        btn("copy", "Copy link", true) +
        "</div>"
    );
    $("permalink").value = url.href;
    $("permalink").select();
  },
  copy: async () => {
    await navigator.clipboard.writeText($("permalink").value);
    modal.close();
    toast("Simulation link copied.");
  },
  debug: () => show("Behavior tree", inspect(rec, k, selected, true)),
  // The same plan and seed flown without instructor changes, in the background worker.
  baseline: () => {
    if (rec.baseline?.running) return;
    const key = JSON.stringify(rec.plan);
    rec.baseline = { key, running: true };
    render();
    const worker = new Worker("./worker.js");
    const done = (result) => {
      worker.terminate();
      if (rec.baseline?.key === key) rec.baseline = { key, ...result };
      render();
    };
    worker.onmessage = ({ data }) => {
      if (data.error) done({ error: data.error });
      else if (data.series) done({ survey: data.series[0][0].survey, returned: data.series[0][0].returned });
    };
    worker.onerror = (e) => done({ error: e.message || "The worker could not start." });
    worker.postMessage({ configs: [config(rec.plan, presets, models, rec.site)], seed: rec.plan.seed, n: 1 });
  },
  history: () => show("Flight history", inspect(rec, k, selected, false)),
  log: () => {
    show(
      "Event log",
      '<div class="stack"><div class="pair"><label class="field">Search<input id="query" type="search"></label>' +
        choose(
          "severity",
          "Level",
          Object.fromEntries(
            ["All", "Critical", "Warning", "Advisory", "Resolved", "Info", "Trace"].map((x) => [x, x])
          ),
          "All"
        ) +
        '</div><label><input type="checkbox" id="raw"> Include raw simulator details</label><div id="logbook"></div></div>'
    );
    function filter() {
      const search = $("query").value.toLowerCase(),
        level = $("severity").value,
        raw = $("raw").checked;
      $("logbook").innerHTML =
        rec.events
          .slice(0, current().eventCount)
          .map((e, i) => {
            if (
              (level !== "All" && e.level !== level) ||
              ![e.title, e.who, e.kind, e.why, e.key].join(" ").toLowerCase().includes(search)
            )
              return "";
            return eventButton(e, i, ack.has(e.key), true) + (raw ? "<small>" + esc(e.key) + "</small>" : "");
          })
          .reverse()
          .join("") || "No matching events.";
    }
    $("query").oninput = $("severity").onchange = $("raw").onchange = filter;
    filter();
  },

  ack: () => {
    ack.add(review.key);
    modal.close();
    render();
  },
  jump: async () => {
    modal.close();
    await seek(rec.frames[review.frame].t);
    if (review.id >= 0) select(review.id);
  },
  transition: async () => {
    await actions.jump();
    actions.debug();
  },
  annotate: () => {
    show(
      "Bookmark " + clock(current().t),
      '<div class="stack"><input id="annotation" maxlength="120" placeholder="What changed?" aria-label="Bookmark note">' +
        btn("mark", "Save bookmark", true) +
        "</div>"
    );
    $("annotation").focus();
  },
  mark: () => {
    if (marks.length >= 80) throw Error("The recorder has 80 bookmarks.");
    marks.push({ t: current().t, label: $("annotation").value || callsign(selected), selected });
    modal.close();
    if (map.review && map.movie) render();
    else changeTab("replay");
  },
  first: () => seek(0),
  latest: () => seek(rec.frames.at(-1).t),
  back: () => seek(current().t - 0.5),
  forward: () => seek(current().t + 0.5),
  finish: () => seek(rec.layers.duration),
  report: () =>
    show(
      "Mission report",
      reportView(
        rec,
        k,
        counts,
        marks,
        decisions,
        photos,
        ack,
        load("experiments").find((x) => x.key === JSON.stringify(rec.plan))
      )
    ),
  print: () => window.print(),
  cfg: () => download("kestrel.cfg", "# Seed " + rec.plan.seed + "\n" + engine.exportAt(current().nextTime), "text/plain"),
  export: () =>
    download("kestrel-run.json", {
      ...planFile(rec.plan),
      t: current().t,
      commands: commands.filter((r) => r[0] <= k),
      marks: marks.filter((o) => o.t <= current().t),
      images: photos.filter((o) => o.t <= current().t),
      decisions: [...decisions],
      cfg: engine.exportAt(current().nextTime),
      summary: summary(rec, k),
      frames: rec.frames.slice(0, k + 1).map(({ layers, ...f }) => f),
    }),
  csv: () => {
    const rows = rec.frames
      .slice(0, k + 1)
      .flatMap((f) =>
        f.reports.map((a, i) =>
          [f.t, callsign(i), a.lost ? 1 : 0, a.seen, ...a.p, a.battery, a.sigma, f.agents[i].err].join(",")
        )
      );
    download(
      "kestrel-telemetry.csv",
      [
        "t_s,aircraft,stale,last_report_s,north_m,east_m,altitude_m,energy_pct,sigma_m,truth_error_m",
        ...rows,
      ].join("\n"),
      "text/csv"
    );
  },
  surface: () => {
    const rows = coverage.cells
      .filter((c) => c.seen >= 0 && rec.site.ground(c.n, c.e) !== null)
      .map((c) => [...rec.site.latLng(c.n, c.e), rec.site.ground(c.n, c.e), c.seen, c.visits].join(","));
    download(
      "observed-surface.csv",
      ["lat,lon,atlas_msl_m,last_observed_s,visits", ...rows].join("\n"),
      "text/csv"
    );
  },
  world: () => openWorld(),
  rescuePlan: () => {
    if (busy) throw Error("Wait for the simulation to finish.");
    modal.close();
    changeTab("plan");
    edit(template("mountain", presets), true);
  },
  rescueExport: () => {
    const local = rescuePerspective();
    download("rescue-tracks.json", {
      site: rec.plan.site,
      t: current().t,
      view: local < 0 ? "shared" : callsign(local) + " onboard",
      tracks: rescueTracks(rec, k, local),
    });
  },
  observations: () => {
    const obs = current().reports.flatMap((a, id) => (a.observations || []).map((o) => ({ ...o, agent: id })));
    show(
      "Observation review",
      '<div class="stack"><p>Review synthetic frames and simulated rescue tracks. Decisions are saved in this run.</p>' +
        (rec.layers.rescue_drift ? btn("world", "Inspect shared world model", true) : "") +
        (obs.length
          ? table(
              ["Aircraft", "Track", "Reports", "North / east (m)", "Review"],
              obs.map((o) => [
                callsign(o.agent),
                o.sensor + " #" + o.id,
                o.hits,
                [o.n, o.e].map(Math.round).join(" / "),
                decision("track" + o.agent + "-" + o.sensor + "-" + o.id),
              ])
            )
          : "") +
        (photos.length
          ? '<div class="pair mobile">' +
            photos
              .map(
                (p, i) =>
                  '<div class="stack"><img alt="Recorded ' +
                  p.feed +
                  '" class="thumb" src="' +
                  p.src +
                  '"><div class="spread"><button data-time="' +
                  p.t +
                  '" data-agent="' +
                  p.id +
                  '">' +
                  clock(p.t) +
                  " · " +
                  callsign(p.id) +
                  '</button><a download="frame-' +
                  i +
                  '.jpg" href="' +
                  p.src +
                  '">Save</a>' +
                  decision("photo" + i) +
                  "</div></div>"
              )
              .join("") +
            "</div>"
          : "<p>Use Capture in Camera to add a frame.</p>") +
        "</div>"
    );
  },
  find: () => {
    show(
      "Locate on map",
      '<div class="stack"><label class="field">Latitude, longitude<input id="coordinates"></label>' +
        btn("locate", "Locate", true) +
        table(
          ["Point", "Coordinates"],
          [
            ["Base", map.site.meta.base.map((x) => x.toFixed(5)).join(", ")],
            ...map.plan.marks.map((m, i) => [
              "M" + (i + 1),
              map.site
                .latLng(...m)
                .map((x) => x.toFixed(5))
                .join(", "),
            ]),
          ]
        ) +
        "</div>"
    );
    $("coordinates").value = map.site.meta.base.map((x) => x.toFixed(5)).join(", ");
  },
  locate: () => {
    const coords = $("coordinates")
      .value.trim()
      .split(/[,\s]+/)
      .map(Number);
    if (
      coords.length !== 2 ||
      !coords.every(Number.isFinite) ||
      map.site.ground(...map.site.local(...coords)) === null
    )
      throw Error("Enter coordinates inside this site.");
    modal.close();
    map.map.setView(coords, 18);
  },
  resetPins: () => {
    map.measure = null;
    if (draft) edit({ ...draft, marks: [] });
    else rec.plan.marks = [];
    map.invalidate();
    modal.close();
  },
  restart: () => start(rec.plan, 0, true),
  demo: async () => {
    modal.close();
    await start(template("wildfire", presets), 50, true);
    $("speed").value = "2";
    toast("Watch KST-02 at 00:55. Select the failure to inspect it.");
  },
  tutorial: () =>
    show(
      "Wildfire Watch",
      '<div class="stack"><h2>Recover an unfinished survey</h2><ol><li>Start five seconds before KST-02 fails. The map shows estimated positions.</li><li>Open the critical alert. Compare the last report with the fleet’s next lane assignments.</li><li>Open Fleet to see reclaimed work. Mint shows sampled area and blue shows repeat visits.</li><li>Run to the end and open Debrief. Compare completed lanes with camera coverage.</li><li>In Studio, disable the failure for a matched comparison.</li></ol>' +
        btn("demo", "Start guided simulation", true) +
        "</div>"
    ),
  menu: () => {
    show(
      "Commands and settings",
      '<div class="stack"><input id="commandSearch" type="search" placeholder="Find a command" aria-label="Search commands">' +
        '<div id="shortcuts" class="row">' +
        [
          ["tutorial", "Guided demo"],
          ["models", "Aircraft hangar"],
          ["log", "Event log"],
          ["observations", "Review imagery"],
          ["world", "Shared world model"],
          ["report", "Mission report"],
          ["exportPlan", "Download plan"],
          ["export", "Export recording"],
          ["share", "Share link"],
          ["resetPins", "Clear marks"],
          ["restart", "Restart"],
          ["offline", "Save site offline"],
          ["screenshot", "Save map image"],
          ["fullscreen", "Full screen"],
        ]
          .map(([k, v]) => btn(k, v))
          .join("") +
        "</div>" +
        '<div class="pair">' +
        choose(
          "theme",
          "Color scheme",
          { night: "Night", day: "Day", contrast: "High contrast" },
          prefs.theme
        ) +
        choose("units", "Instruments", { metric: "Metric", imperial: "US customary" }, prefs.units) +
        choose(
          "density",
          "Controls",
          { compact: "Compact", normal: "Regular", touch: "Touch" },
          prefs.density
        ) +
        choose(
          "layout",
          "Layout",
          { normal: "Standard", wide: "Wide panel", focus: "Map first", custom: "Custom width" },
          prefs.layout
        ) +
        '</div><label>Custom panel width <input type="range" min="300" max="600" id="width" value="' +
        (Number(prefs.width) || 355) +
        '"></label>' +
        stats([
          ["Play / pause", "Space"],
          ["Inspect aircraft", "1 to 6"],
          ["Bookmark", "B"],
          ["Step replay", "← / →"],
          ["Camera", "C"],
          ["Cancel tool", "Esc"],
          ["Presentation", "F"],
          ["Commands", "Ctrl K"],
        ]) +
        '<p class="muted">Offline mode includes this site’s imagery, terrain and simulator. Street tiles and linked websites require a network.</p></div>'
    );
    $("commandSearch").oninput = () =>
      each(
        "#shortcuts button",
        (b) => (b.hidden = !b.textContent.toLowerCase().includes($("commandSearch").value.toLowerCase()))
      );
    $("commandSearch").focus();
    for (const id of ["theme", "layout", "density", "units", "width"])
      $(id).onchange = () => {
        prefs[id] = $(id).value;
        if (id === "width") $("layout").value = prefs.layout = "custom";
        settings();
        save("settings", prefs);
        render();
      };
  },
  fullscreen: () => {
    modal.close();
    return document.fullscreenElement
      ? document.exitFullscreen()
      : document.documentElement.requestFullscreen();
  },
  screenshot: () => {
    if (map.movie) {
      $("mainFeed").toBlob((b) => download("kestrel-flight.png", b));
      modal.close();
      return;
    }
    const source = map.overlay;
    const out = document.createElement("canvas");
    out.width = source.width;
    out.height = source.height;
    const c = out.getContext("2d");
    if (map.in3D) {
      map.dirty = true;
      map.draw();
      c.drawImage(map.canvas, 0, 0, out.width, out.height);
    } else {
      if (map.mode === "street") throw Error("Choose local imagery or relief to save a map.");
      const bounds = source.getBoundingClientRect(),
        image = map.images[map.mode].getElement(),
        box = image.getBoundingClientRect();
      const scale = source.width / bounds.width;
      c.drawImage(
        image,
        (box.x - bounds.x) * scale,
        (box.y - bounds.y) * scale,
        box.width * scale,
        box.height * scale
      );
    }
    c.drawImage(source, 0, 0);
    c.font = "15px sans-serif";
    c.fillStyle = "#111d";
    c.fillRect(0, out.height - 30, out.width, 30);
    c.fillStyle = "white";
    c.fillText(
      missions[map.plan.id].title +
        " · Simulation · " +
        clock(current().t) +
        " · " +
        $("map-credit").textContent,
      12,
      out.height - 10
    );
    out.toBlob((b) => download("kestrel-map.png", b));
    modal.close();
  },

  offline: async () => {
    if (!navigator.serviceWorker) throw Error("Offline storage needs HTTPS or localhost.");
    const id = rec.plan.site;
    await navigator.serviceWorker.register("offline.js");
    const sw = await navigator.serviceWorker.ready,
      channel = new MessageChannel();
    $("content").textContent = "Saving " + sites[id] + " for offline use…";
    channel.port1.onmessage = (e) => {
      if (modal.open) $("content").textContent = e.data;
      else toast(e.data);
    };
    sw.active.postMessage(id, [channel.port2]);
  },
  run: () => {
    const n = Number($("trials").value),
      diff = $("difference").value;
    if (job?.active) return;
    job = experiment(
      rec.plan,
      n,
      diff,
      (p) => config(p, presets, models, rec.site),
      (msg) => {
        if ($("batchStatus")) $("batchStatus").textContent = msg;
      },
      (err, data) => {
        job.active = false;
        if (data) {
          try {
            save("experiments", [data, ...load("experiments")].slice(0, 6));
          } catch {
            toast("Browser storage full. Download this result to keep it.");
          }
          job.last = data;
        }
        if (tab === "studio") changeTab("studio");
        if (err) return error(err);
        if (data && tab === "studio" && !modal.open) openResult(data);
        else if (data) toast("Experiment completed. Open Studio to inspect the results.");
      }
    );
    changeTab("studio");
  },
  stop: () => job?.cancel(),
  download: () => download("kestrel-experiment.json", review),
  compare: () => show("Synchronized comparison", compare(review)),
  validation: async () => show("Recorded flight evaluation", await validation()),
  plugin: () => {
    changeTab("plan");
    $("skill")?.focus();
    toast("Choose a capability and review the parameters before launch.");
  },
};
function openResult(data) {
  review = data;
  show("Experiment results", results(data));
}
const rescuePerspective = () => $("rescueView").selectedIndex - 1;
map.onRescue = (id) => openWorld(-1, id);
function openWorld(local = -1, id = 1) {
  if (!rec.layers.rescue_drift) {
    show("Shared world model", '<div class="stack"><p>Run Mountain rescue or Maritime rescue to see shared optical and thermal tracks. Select a map marker to inspect its history and contributing sensors.</p>' +
      btn("rescuePlan", "Plan mountain rescue", true) + "</div>");
    return;
  }
  show("Shared world model", worldPanel(current(), rescueTracks(rec, k, local), local, id));
  $("rescueView").onchange = () => {
    openWorld(rescuePerspective());
    $("rescueView").focus();
  };
  if ($("rescueTrack")) $("rescueTrack").onchange = () => {
    openWorld(local, Number($("rescueTrack").value));
    $("rescueTrack").focus();
  };
}
function decision(id) {
  return (
    '<select data-decision="' +
    id +
    '" aria-label="Review status">' +
    ["Pending", "Verified", "Rejected", "Revisit"]
      .map((label) => "<option " + (decisions.get(id) === label ? "selected" : "") + ">" + label + "</option>")
      .join("") +
    "</select>"
  );
}
function invoke(fn) {
  Promise.resolve().then(fn).catch(error);
}
document.addEventListener("change", (e) => {
  if (e.target.dataset.decision) decisions.set(e.target.dataset.decision, e.target.value);
});
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b || (!rec && !b.dataset.go)) return;
  const d = b.dataset;
  invoke(async () => {
    if (d.go) switchWorkspace(d.go);
    else if (d.select !== undefined) select(Number(d.select));
    else if (d.event !== undefined) {
      const item = (review = rec.events[+d.event]);
      const a = rec.frames[item.frame].reports[item.id];
      // What it cost: the lanes the auction handed on from this aircraft in the next 30 s.
      const handed = rec.events.filter(
        (e) => e.kind === "handoff" && e.t >= item.t && e.t <= item.t + 30 && e.why.includes("from " + item.who + " to")
      );
      show(
        item.title,
        '<div class="stack"><small>' +
          clock(item.t) +
          " / " +
          item.who +
          " / " +
          item.level +
          "</small><h2>" +
          esc(item.why) +
          "</h2>" +
          (a
            ? stats([
                ["Last report", a.seen === null ? "None" : clock(a.seen)],
                ["Behavior", esc(a.behavior)],
                ["Energy", a.battery + "%"],
                ["GPS", a.gps_used ? "Used" : "Unavailable"],
                ["Navigation", a.gps_used ? "GPS" : a.vo ? "Visual odometry" : "Inertial only"],
                ["Uncertainty 2σ", (2 * a.sigma).toFixed(1) + " m"],
              ])
            : "") +
          (handed.length
            ? "<h3>Mission impact</h3><p>" +
              handed.map((e) => esc(e.why)).join(" ") +
              "</p>"
            : "") +
          "<small>" +
          esc(item.key) +
          '</small><div class="row">' +
          btn("jump", "Jump to frame", true) +
          btn("ack", "Acknowledge") +
          (a ? btn("transition", "Inspect tree") : "") +
          "</div></div>"
      );
    } else if (d.act && Object.hasOwn(actions, d.act)) {
      if (["restart", "plugin"].includes(d.act)) modal.close();
      await actions[d.act]();
    } else if (d.time !== undefined) {
      modal.close();
      await seek(+d.time);
      if (d.agent !== undefined) select(+d.agent);
    } else if (d.load !== undefined) {
      const p = readPlan(load("plans")[+d.load]);
      modal.close();
      edit(p, true);
    } else if (d.remove !== undefined) {
      save(
        "plans",
        load("plans").filter((_, i) => i !== +d.remove)
      );
      actions.library();
    } else if (d.result !== undefined) openResult(load("experiments")[+d.result]);
    else if (d.tool) tool(d.tool);
    else if (d.outage) command("outage", d.outage, 30);
  });
});
$("importer").onchange = async (e) => {
  try {
    const file = e.target.files[0];
    if (!file) return;
    if (file.size > 32768) throw Error("Choose a plan file smaller than 32 KB.");
    const plan = readPlan(JSON.parse(await file.text()));
    modal.close();
    edit(plan, true);
  } catch (e) {
    error(e);
  } finally {
    $("importer").value = "";
  }
};
$("done").onclick = () => modal.close();
$("play").onclick = () => {
  if (!rec) return;
  if (busy) {
    ++generation;
    busy = false;
    render();
    return;
  }
  if (current().finished) {
    k = 0;
    render();
  }
  play(!running);
};
$("timeline").oninput = (e) => invoke(() => seek(+e.target.value));
$("cameraButton").onclick = () => setCamera($("camera").hidden);
$("closeCam").onclick = () => setCamera(false);
$("feed").onchange = camera;
$("capture").onclick = () => {
  if (current().reports[selected].lost) return toast("No camera signal.");
  if (photos.length >= 30) return toast("The recording already has 30 captures.");
  photos.push({
    t: current().t,
    id: selected,
    feed: $("feed").value,
    src: $("video").toDataURL("image/jpeg", 0.85),
  });
  toast("Frame saved. Open Replay to review it.");
  render();
};
$("popout").onclick = () => {
  pop = window.open("", "kestrel-camera", "popup,width=800,height=490");
  if (!pop) return toast("Allow pop-ups for the second display.");
  pop.document.title = "Kestrel · Synthetic camera";
  pop.document.body.innerHTML = '<canvas width="760" height="440" style="width:100%"></canvas>';
  pop.document.body.style.cssText = "margin:0;background:#111";
  camera();
};
window.addEventListener("pagehide", () => pop?.close());
$("insTools").onclick = () => instructor($("instructor").hidden);
$("tutorial").onclick = () => {
  if (tutorial.active) return tutorial.end();
  if (busy || !rec) return;
  if ($("mission").classList.contains("expanded")) $("expand").click();
  changeTab("plan");
  tutorial.begin();
};
$("wind").onclick = () => command("wind", 10, 235);
$("lens").onchange = render;
$("profileToggle").onclick = () => {
  const el = document.querySelector(".profile-panel");
  el.hidden = !el.hidden;
  render();
  if (!el.hidden) el.scrollIntoView({ block: "nearest" });
};
const cover = document.querySelector('[data-layer="coverage"]');
$("coverToggle").onclick = () => cover.click();
cover.addEventListener("change", () => {
  $("coverToggle").setAttribute("aria-pressed", cover.checked);
  render();
});
for (const id of ["measure", "pin"]) $(id).onclick = () => tool(id);
for (const [id, act] of Object.entries({
  mark: "annotate",
  commands: "menu",
  allEvents: "log",
  finish: "finish",
  restart: "restart",
  share: "share",
  find: "find",
}))
  $(id).onclick = () => {
    if (rec) invoke(actions[act]);
  };
document.addEventListener("keydown", (e) => {
  if (!rec || !inStation() || modal.open || e.target.matches("input,select,textarea,[contenteditable]")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    actions.menu();
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "Escape") {
    tool();
    return;
  }
  if (tab === "plan" || e.target === $("terrain")) return;
  if (/^[1-6]$/.test(e.key)) return select(+e.key - 1);
  const input = {
    " ": () => $("play").click(),
    c: () => $("cameraButton").click(),
    b: actions.annotate,
    f: actions.fullscreen,
    arrowleft: actions.back,
    arrowright: actions.forward,
    "?": actions.tutorial,
  }[e.key.toLowerCase()];
  if (input && !(e.key === " " && e.target.matches("button"))) {
    e.preventDefault();
    invoke(input);
  }
});
let last = performance.now(),
  sampleTime = last,
  frameCount = 0;
function tick(now) {
  const dt = Math.min(0.25, (now - last) / 1000);
  last = now;
  if (++frameCount && now - sampleTime >= 1500) {
    const mem = performance.memory?.usedJSHeapSize;
    $("performance").textContent =
      Math.round((1000 * frameCount) / (now - sampleTime)) +
      " fps · " +
      (mem ? Math.round(mem / 1048576) + " MB · " : "") +
      ((1000 * simulated) / (now - sampleTime)).toFixed(1) +
      "× · " +
      Math.round((100 * simulationBusy) / (now - sampleTime)) +
      "% sim time · " +
      window.KESTREL_BUILD;
    simulated = simulationBusy = 0;
    sampleTime = now;
    frameCount = 0;
  }
  if (!busy && running && !document.hidden) {
    credit += dt * Number($("speed").value);
    if (credit >= 0.5) {
      try {
        while (credit >= 0.5 && !current().finished && performance.now() - now < 42) {
          advance();
          credit -= 0.5;
        }
        render();
        if (current().finished) play(false);
      } catch (e) {
        play(false);
        error(e);
      }
    }
  }
  requestAnimationFrame(tick);
}
try {
  settings();
  syncWorkspace();
  if (!window.KestrelLive || !presets) throw Error("Simulator files unavailable. Rebuild the live dashboard.");
  models = (await fetch("aircraft.json").then((r) => r.json())).models;
  engine = new Engine(await window.KestrelLive());
  const params = new URLSearchParams(location.search),
    site = params.get("site"),
    chosen = models.find((x) => x.id === params.get("aircraft"));
  async function openLocation() {
    if (location.hash.startsWith("#plan=")) {
      const previous = rec;
      try {
        const spec = replaySpec(JSON.parse(decodeURIComponent(location.hash.slice(6))));
        return await start(spec.plan, spec.t, false, spec);
      } catch (e) {
        if (previous && rec === previous) throw e;
        toast("Could not start the shared plan. Opening the default exercise.");
        return start(template("sandbox", presets), 48, true);
      }
    }
    const plan = template("sandbox", presets, chosen, Object.hasOwn(sites, site) ? site : undefined);
    return start(plan, 48, true);
  }
  // Pasting a shared plan into this same tab can change only the URL fragment.
  window.addEventListener("hashchange", (event) => {
    const oldHash = new URL(event.oldURL).hash;
    if ((batchRoute.test(oldHash) || pilotRoute.test(oldHash)) && location.hash === missionHash) return;
    if (
      location.hash.startsWith("#plan=") ||
      (!location.hash && new URL(event.oldURL).hash.startsWith("#plan="))
    ) {
      modal.close();
      invoke(openLocation);
    }
  });
  requestAnimationFrame(tick);
  await openLocation();
  const hangarPick = params.get("hangar");
  if (Object.hasOwn(aircraftNames, hangarPick) && !location.hash) actions.models(hangarPick);
} catch (e) {
  $("station-error").textContent = e.message;
  $("station-error").hidden = false;
  console.error(e);
}

// Master warning / caution: lit while alerts of that level are unacknowledged; selecting one
// acknowledges them all, as the cockpit switch does.
for (const id of ["masterWarning", "masterCaution"])
  $(id).onclick = () => {
    if (!rec) return;
    for (const e of rec.events.slice(0, current().eventCount)) if (e.level === $(id).dataset.level) ack.add(e.key);
    render();
  };
const zulu = () => ($("zulu").textContent = new Date().toISOString().slice(11, 19) + "Z");
zulu();
setInterval(zulu, 1000);

