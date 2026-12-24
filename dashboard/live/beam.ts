// The KestrelBeam page: camera, views, time of day and mesh toggle around the city renderer.
import { Cockpit } from "./beam-cockpit.ts";
import { BeamCamera } from "./beam-effects.ts";
import { Labels } from "./beam-labels.ts";
import { BeamScene } from "./beam-scene.ts";
import type { View } from "./beam-scene.ts";

/** Each area's city folder and camera views. The first view opens. */
const CITIES: Record<string, { name: string; folder?: string; views: Record<string, View> }> = {
  "san-diego": { name: "San Diego", folder: "san-diego-wide", views: {
    Downtown: { target: [-250, 640, 40], yaw: 0.72, pitch: 0.36, distance: 2300 },
    "USS Midway": { target: [-1239, 536, 24], yaw: 0.75, pitch: 0.32, distance: 440 },
    Waterfront: { target: [-1000, 1050, 15], yaw: 1.35, pitch: 0.2, distance: 900 },
    "Petco Park": { target: [464, -172, 20], yaw: 0.35, pitch: 0.46, distance: 480 },
    "Coronado Bridge": { target: [650, -1750, 40], yaw: -0.62, pitch: 0.24, distance: 1900 },
    "Balboa Park": { target: [1010, 2500, 100], yaw: 0.5, pitch: 0.34, distance: 520 },
    Airport: { target: [-3100, 2650, 10], yaw: 5.3, pitch: 0.28, distance: 1700 },
    "Hotel del Coronado": { target: [-1525, -3110, 18], yaw: 0.4, pitch: 0.3, distance: 420 },
  } },
  "mission-bay": { name: "Mission Bay", views: {
    "Mission Bay": { target: [-100, -300, 10], yaw: 0.35, pitch: 0.36, distance: 2900 },
    SeaWorld: { target: [-780, -1130, 25], yaw: 0.5, pitch: 0.3, distance: 760 },
    "Giant Dipper": { target: [-3125, -530, 12], yaw: 5.1, pitch: 0.24, distance: 330 },
    "Mission Beach": { target: [-3150, -700, 10], yaw: 0.95, pitch: 0.26, distance: 1100 },
    "Ocean Beach Pier": { target: [-3650, -2950, 8], yaw: 0.6, pitch: 0.26, distance: 760 },
    "Fiesta Island": { target: [900, 300, 5], yaw: 2.4, pitch: 0.3, distance: 1700 },
    "Old Town": { target: [1920, -2340, 30], yaw: 0.6, pitch: 0.3, distance: 1300 },
    "University of San Diego": { target: [2575, -420, 90], yaw: 0.5, pitch: 0.28, distance: 420 },
  } },
  "pacific-beach": { name: "Pacific Beach", folder: "mission-bay", views: {
    "Pacific Beach": { target: [-2850, 2150, 15], yaw: 0.75, pitch: 0.3, distance: 1500 },
    "Crystal Pier": { target: [-3690, 2230, 8], yaw: 0.65, pitch: 0.28, distance: 400 },
    "Garnet Avenue": { target: [-3050, 2430, 15], yaw: 1.2, pitch: 0.34, distance: 620 },
    "Sail Bay": { target: [-2600, 1250, 5], yaw: 0.2, pitch: 0.28, distance: 1300 },
    "Kate Sessions Park": { target: [-1750, 3550, 90], yaw: 3.4, pitch: 0.3, distance: 1100 },
  } },
  "la-jolla": { name: "La Jolla and UTC", folder: "la-jolla-wide", views: {
    "La Jolla": { target: [-1700, -700, 40], yaw: 0.75, pitch: 0.34, distance: 2700 },
    "La Jolla Cove": { target: [-2380, -1300, 15], yaw: 2.6, pitch: 0.32, distance: 800 },
    "Children's Pool": { target: [-2950, -1500, 5], yaw: 2.4, pitch: 0.4, distance: 260 },
    "Scripps Pier": { target: [-820, 625, 10], yaw: 0.45, pitch: 0.24, distance: 620 },
    "UC San Diego": { target: [882, 2230, 130], yaw: 0.6, pitch: 0.32, distance: 330 },
    "Salk Institute": { target: [78, 2894, 118], yaw: 1.2, pitch: 0.5, distance: 280 },
    "Mount Soledad": { target: [217, -2350, 255], yaw: 0.6, pitch: 0.26, distance: 240 },
    "San Diego Temple": { target: [1713, 598, 125], yaw: 0.65, pitch: 0.24, distance: 420 },
    "LPL Financial": { target: [3900, 1640, 145], yaw: 0.75, pitch: 0.3, distance: 620 },
    Qualcomm: { target: [4850, 4150, 125], yaw: 0.5, pitch: 0.34, distance: 1100 },
    Aventine: { target: [1940, 1090, 125], yaw: 0.35, pitch: 0.3, distance: 420 },
  } },
  miramar: { name: "Miramar", views: {
    Miramar: { target: [-100, -500, 135], yaw: 0.35, pitch: 0.36, distance: 2900 },
    "Flight line": { target: [-60, -680, 135], yaw: 0.6, pitch: 0.34, distance: 620 },
    "Miramar Road": { target: [150, 1450, 130], yaw: 0.9, pitch: 0.32, distance: 1200 },
    "Mira Mesa": { target: [-700, 3000, 130], yaw: 0.2, pitch: 0.36, distance: 1500 },
    "Miramar Reservoir": { target: [3400, 3500, 200], yaw: 0.5, pitch: 0.32, distance: 1300 },
  } },
  oceanside: { name: "Oceanside", views: {
    Oceanside: { target: [-2150, -900, 20], yaw: 0.8, pitch: 0.32, distance: 2300 },
    "Oceanside Pier": { target: [-2480, -1320, 10], yaw: 0.7, pitch: 0.24, distance: 700 },
    Harbor: { target: [-3050, 250, 5], yaw: 0.6, pitch: 0.34, distance: 1200 },
    "Mission San Luis Rey": { target: [3780, 3040, 35], yaw: 0.05, pitch: 0.3, distance: 260 },
    Airport: { target: [774, 1441, 15], yaw: 1.0, pitch: 0.32, distance: 1300 },
  } },
};
const asked = new URLSearchParams(location.search).get("city") ?? "";
const CITY = Object.hasOwn(CITIES, asked) ? asked : "san-diego";
const FOLDER = CITIES[CITY].folder ?? CITY;
const PATH = `assets/beam/${FOLDER}/`;
const PLACES = CITIES[CITY].views;

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const canvas = $<HTMLCanvasElement>("city"),
  hour = $<HTMLInputElement>("hour"),
  status = $("status");
const still = matchMedia("(prefers-reduced-motion:reduce)");
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const copy = (v: View): View => ({ ...v, target: [...v.target] });

const goal = copy(Object.values(PLACES)[0]),
  view = copy(goal);
let scene: BeamScene,
  camera: BeamCamera | undefined,
  labels: Labels,
  cockpit: Cockpit,
  wire = 0,
  frame = 0,
  last = 0,
  /** Shares of the city that were loaded when the labels were last measured. */
  known = 0;

function fail(error: unknown) {
  cockpit?.sound.stop();
  cancelAnimationFrame(frame);
  frame = -1;
  status.setAttribute("role", "alert");
  status.textContent = error instanceof Error ? error.message : String(error);
  status.hidden = false;
}

// Draw only while something changes, so a still view costs nothing.
function redraw() {
  if (!frame && scene) frame = requestAnimationFrame(tick);
}
function tick(now: number) {
  frame = 0;
  const dt = last ? Math.min(0.05, (now - last) / 1000) : 0.016;
  const k = still.matches ? 1 : 1 - Math.exp(-dt * 7);
  let moving = 0;
  const ease = (from: number, to: number, scale: number) => {
    const next = Math.abs(to - from) < scale * 1e-4 ? to : from + (to - from) * k;
    if (next !== to) moving++;
    return next;
  };
  view.target = view.target.map((v, i) => ease(v, goal.target[i], view.distance)) as View["target"];
  view.yaw = ease(view.yaw, goal.yaw, 1);
  view.pitch = ease(view.pitch, goal.pitch, 1);
  view.distance = ease(view.distance, goal.distance, view.distance);
  wire = ease(wire, Number($("mesh").getAttribute("aria-pressed") === "true"), 1);
  // Never let the eye sink into a hill.
  const eye = scene.camera(view).eye;
  const floor = scene.height(eye[0], eye[1]) + 4;
  const flying = !!cockpit.flight;
  const shot = flying
    ? cockpit.frame(dt, canvas.width / canvas.height)
    : scene.shot(eye[2] < floor ? { ...view, target: [view.target[0], view.target[1], view.target[2] + floor - eye[2]] } : view);
  // From higher up nothing on the streets can be made out.
  const traffic = $("traffic").getAttribute("aria-pressed") === "true" && shot.eye[2] < 2600;
  if (traffic && last) scene.clock! += dt;
  if (!still.matches && (traffic || flying)) scene.waveTime += dt;
  if (camera) {
    try {
      camera.draw(shot, wire, flying && !still.matches ? dt : 0);
    } catch (error) {
      console.warn("Drawing without camera effects", error);
      camera = undefined;
    }
  }
  if (!camera) scene.draw(shot, wire);
  if (cockpit.flight) cockpit.sound.update(cockpit.flight, scene, shot.right, traffic);
  scene.stream(PATH, shot, redraw);
  if (known !== (known = scene.shares.length)) labels.measure();
  labels.show(shot, canvas.clientWidth, canvas.clientHeight);
  last = moving || traffic || flying ? now : 0;
  if (last) redraw();
}

function resize() {
  const ratio = Math.min(devicePixelRatio, scene?.small ? 1.5 : 2);
  const w = Math.round(canvas.clientWidth * ratio),
    h = Math.round(canvas.clientHeight * ratio);
  if (!w || !h) return; // the station has hidden this frame
  if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
  redraw();
}

function turn(dx: number, dy: number) {
  goal.yaw += dx;
  goal.pitch = clamp(goal.pitch + dy, 0.05, 1.53);
  redraw();
}
function move(right: number, ahead: number) {
  const [s, c] = [Math.sin(goal.yaw), Math.cos(goal.yaw)];
  const edge = scene.size / 2;
  goal.target[0] = clamp(goal.target[0] + c * right + s * ahead, -edge, edge);
  goal.target[1] = clamp(goal.target[1] - s * right + c * ahead, -edge, edge);
  goal.target[2] = scene.height(goal.target[0], goal.target[1]) + 15;
  redraw();
}
function zoom(factor: number) {
  goal.distance = clamp(goal.distance * factor, 45, scene.size * 1.4);
  redraw();
}
function setHour() {
  const minutes = Math.round(Number(hour.value) * 60);
  const h = Math.floor(minutes / 60);
  const time = `${h % 12 || 12}:${String(minutes % 60).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
  $("clock").textContent = time;
  hour.setAttribute("aria-valuetext", time);
  scene.setHour(Number(hour.value));
  redraw();
}

/** Metres east and north of the middle for a place on the map, or null if it lies outside the square. */
function spot(lat: number, lon: number): [number, number] | null {
  const R = 6378137,
    [w, s, e, n] = scene.site.meta.bounds3857;
  const x = (((R * lon * Math.PI) / 180 - w) / (e - w) - 0.5) * scene.size,
    y = ((R * Math.asinh(Math.tan((lat * Math.PI) / 180)) - s) / (n - s) - 0.5) * scene.size;
  return Math.max(Math.abs(x), Math.abs(y)) < scene.size / 2 ? [x, y] : null;
}
function visit(place: View) {
  if (cockpit.flight) return;
  Object.assign(goal, copy(place));
  // Turn the short way round.
  goal.yaw += Math.round((view.yaw - goal.yaw) / (2 * Math.PI)) * 2 * Math.PI;
  redraw();
}

function names() {
  // The label points at the tallest part of the building there.
  const roof = (x: number, y: number) => {
    const near = [0, 20, -20, 40, -40].flatMap((dx) => [0, 20, -20, 40, -40].flatMap((dy) => scene.over(x + dx, y + dy).map(([, top]) => top)));
    return Math.max(scene.height(x, y), ...near);
  };
  labels = new Labels($("labels"), spot, roof, ([x, y, z], distance) => visit({ target: [x, y, z - 25], yaw: goal.yaw, pitch: 0.32, distance }));
  $("company").hidden = !labels.marks.some(({ kind }) => kind === "company");
}

/** The hangar's aircraft fly over the detailed cities. The map's own camera waits meanwhile. */
function fleet() {
  const world = { half: scene.size / 2, ground: (x: number, y: number) => scene.height(x, y), parts: (x: number, y: number) => scene.over(x, y) };
  const begin = () => ({ place: [goal.target[0], goal.target[1]] as [number, number], yaw: goal.yaw });
  cockpit = new Cockpit(scene, world, begin, () => {
    const { flight } = cockpit;
    const flying = !$("flight").hidden;
    $("controls").hidden = flying;
    document.body.classList.toggle("flying", flying);
    document.body.classList.toggle("winged", !!flight && !flight.hovers);
    if (!flying && flight) {
      const [x, y, z] = flight.p;
      Object.assign(goal, { target: [x, y, z], yaw: flight.yaw, pitch: 0.35, distance: 500 });
      Object.assign(view, copy(goal));
    }
    canvas.focus();
    redraw();
  });
  $("fly").onclick = () => cockpit.choose();
}

function listen() {
  const held = new Map<number, [number, number]>();
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    held.set(e.pointerId, [e.clientX, e.clientY]);
  });
  canvas.addEventListener("pointermove", (e) => {
    const was = held.get(e.pointerId);
    if (!was) return;
    const [dx, dy] = [e.clientX - was[0], e.clientY - was[1]];
    if (cockpit.chase) {
      // In flight a drag looks round the aircraft.
      cockpit.chase.around -= dx * 0.006;
      cockpit.chase.above = clamp(cockpit.chase.above + dy * 0.004, -0.3, 1.4);
      held.set(e.pointerId, [e.clientX, e.clientY]);
      return;
    }
    const metre = (goal.distance * 1.5) / canvas.clientWidth;
    if (held.size === 2) {
      // Two fingers move the map with their middle and zoom with their spread.
      const other = [...held].find(([id]) => id !== e.pointerId)![1];
      zoom(Math.hypot(was[0] - other[0], was[1] - other[1]) / Math.max(1, Math.hypot(e.clientX - other[0], e.clientY - other[1])));
      move((-dx / 2) * metre, (dy / 2) * metre);
    } else if (e.buttons & 2 || e.shiftKey) move(-dx * metre, dy * metre);
    else turn(-dx * 0.005, dy * 0.004);
    held.set(e.pointerId, [e.clientX, e.clientY]);
  });
  for (const type of ["pointerup", "pointercancel"] as const) canvas.addEventListener(type, (e) => held.delete(e.pointerId));
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const factor = Math.exp(clamp(e.deltaY * (e.deltaMode ? 30 : 1), -240, 240) * 0.0012);
    if (cockpit.chase) cockpit.chase.away = clamp(cockpit.chase.away * factor, 1.3, 14);
    else zoom(factor);
  }, { passive: false });
  addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || cockpit.flight || $<HTMLDialogElement>("hangar").open) return;
    if ((e.target as HTMLElement).matches("input, select")) return; // these use the arrows and letters themselves
    const step = goal.distance * 0.07;
    const action = {
      arrowup: () => move(0, step), w: () => move(0, step),
      arrowdown: () => move(0, -step), s: () => move(0, -step),
      arrowleft: () => move(-step, 0), a: () => move(-step, 0),
      arrowright: () => move(step, 0), d: () => move(step, 0),
      q: () => turn(-0.12, 0), e: () => turn(0.12, 0),
      r: () => turn(0, 0.08), f: () => turn(0, -0.08),
      "+": () => zoom(0.85), "=": () => zoom(0.85), "-": () => zoom(1.18),
    }[e.key.toLowerCase()];
    if (!action) return;
    e.preventDefault();
    action();
  });
  canvas.addEventListener("webglcontextlost", () => fail("The graphics driver stopped. Reload the page to bring the city back."));
  for (const [name, place] of Object.entries(PLACES)) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = name;
    button.onclick = () => visit(place);
    $("places").append(button);
  }
  const { name } = CITIES[CITY], side = scene.size / 1000;
  // On a small screen the instructions wait until they are asked for.
  $<HTMLDetailsElement>("guide").open = matchMedia("(min-width:701px) and (min-height:561px)").matches;
  $("guide").hidden = false;
  $("where").textContent = `${name}, ${side} × ${side} km`;
  // Another city opens in a fresh page, which frees this one's graphics memory.
  for (const [key, { name }] of Object.entries(CITIES)) $("city-name").append(new Option(name, key, false, key === CITY));
  $("city-name").onchange = () => location.replace("?city=" + $<HTMLSelectElement>("city-name").value);
  hour.addEventListener("input", setHour);
  if (still.matches) $("traffic").setAttribute("aria-pressed", "false");
  for (const id of ["mesh", "traffic", "landmark", "company"])
    $(id).onclick = () => {
      const on = $(id).getAttribute("aria-pressed") !== "true";
      $(id).setAttribute("aria-pressed", String(on));
      for (const { label, kind } of labels.marks) if (kind === id) label.hidden = !on;
      redraw();
    };
  new ResizeObserver(resize).observe(canvas);
}

try {
  const loading = new BeamScene(canvas);
  await loading.load(FOLDER, true);
  scene = loading;
  try {
    camera = new BeamCamera(scene);
  } catch (error) {
    console.warn("Drawing without camera effects", error);
  }
  scene.lighting(redraw).catch((error) => console.warn("Using basic lighting or terrain", error));
  names();
  fleet();
  listen();
  setHour();
  $("controls").hidden = false;
  resize();
  status.classList.add("corner");
  status.textContent = "Loading landmarks and traffic";
  // The city still works without them: what is coarser fills in.
  scene
    .fill(FOLDER, redraw)
    .then(() => (status.hidden = true))
    .catch(() => (status.textContent = "Some of the city did not load. Reload the page to try again."));
} catch (error) {
  fail(error);
}
