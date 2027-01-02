// The page of V-BAT Sim: the pilot's hands, the pictures of the scene and the radar, the contacts and the radio. The patrol itself is C++: src/pages/patrol.cpp.
import type { Vec3 } from "./beam-model.ts";
import { drawCompass } from "./compass.ts";
import { burst, shining } from "./explosion.ts";
import { changes } from "./motion.ts";
import { countdown } from "./touchdown.ts";
import { ALERTS, BOX, CELL, DECK, FOOT, KNOT, NM, Patrol, apart, bearing, clamp, compass, fleet, wrap } from "./vbat-model.ts";
import type { Auto, Hands, Status, Track } from "./vbat-model.ts";
import { counter, failed, loaded } from "./loading.ts";
import { assist } from "./vbat-kestrel.ts";
import { NightScene, axes } from "./vbat-scene.ts";
import type { Axes, Lamp, Mode, ModelName, Shot, Thing, Wake } from "./vbat-scene.ts";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const overlay = $<HTMLCanvasElement>("overlay"),
  radar = $<HTMLCanvasElement>("radar"),
  scenery = $<HTMLCanvasElement>("scene");
const TONES: Record<Status, string> = { unknown: "#ffb020", suspect: "#ff5d4f", cleared: "#9a9a9f", held: "#7ee0b0" };
const FRIEND = "#86d7ff";
const RANGES = [3, 6, 12, 24],
  RATES = [1, 5, 20];
const RIM = 20; // room for the bearings round the radar

let engine: KestrelModule;
export let patrol: Patrol;
let scene: NightScene;
let rate = 1,
  range = 12,
  paused = false,
  black = false;
/** The camera that follows the drone: how far round and above it stands, and how far off. */
const overview = { around: 0.23, above: 0.72, away: 448 };
const chase = { ...overview };
const keys = new Set<string>();
/** Metres up and m/s faster that Kestrel still has to ask the autopilot for. */
const trim = { height: 0, speed: 0 };
let axesNow: Axes = axes(0),
  lens: [number, number] = [1, 1],
  eye: Vec3 = [0, 0, 0];

/** Where the picture looks. */
const facing = () => (patrol.camera.on ? patrol.camera.az : patrol.drone.heading + chase.around);
/** Before the first launch the orders fill the screen. */
const briefed = () => $("brief").hidden;
const aloft = () => ["launch", "flying", "landing"].includes(patrol.phase);
// What there is to press.
const press: Record<string, () => void> = {
  KeyV: () => patrol.call("search"),
  KeyC: () => patrol.call("camera"),
  KeyI: () => patrol.call("infrared"),
  KeyB: () => (black = !black),
  KeyT: () => patrol.call("track"),
  KeyO: () => patrol.call("orbit"),
  KeyP: () => patrol.call("ping") && beep(1320),
  KeyN: () => {
    const { tracks, selected } = patrol;
    if (tracks.length) select(tracks[(tracks.indexOf(selected!) + 1) % tracks.length]);
  },
  Equal: () => zoom(1 / 1.5),
  Minus: () => zoom(1.5),
  Space: () => (briefed() ? (paused = !paused) : launch()),
  KeyL: () => (patrol.phase === "deck" ? launch() : patrol.call("land")),
  ...Object.fromEntries(ALERTS.map((_, i) => ["Digit" + (i + 1), () => (patrol.call("alert", i), beep(880))])),
};
const select = (next: Track) => patrol.call("select", patrol.tracks.indexOf(next));
function zoom(by: number) {
  if (patrol.camera.on) patrol.call("zoom", by);
  else chase.away = clamp(chase.away * by, 6, briefed() ? 60 : 670);
}
function launch() {
  paused = false;
  if (!briefed()) Object.assign(chase, { around: 0.55, above: 0.1, away: 12 });
  $("brief").hidden = true;
  for (const id of ["side", "scope", "controls", "advice"]) $(id).hidden = false;
  document.body.classList.add("live");
  patrol.call("launch");
  sound(true);
  overlay.focus();
}
function restart() {
  patrol = new Patrol(engine);
  Object.assign(chase, overview);
  Object.assign(shown, { lines: 0, alongside: 0, alarmed: 0, over: false });
  [rate, paused] = [1, false];
  $("radio").replaceChildren();
  $("contacts").replaceChildren();
  for (const id of ["side", "scope", "controls", "advice"]) $(id).hidden = true;
  $("brief").hidden = false;
  document.body.classList.remove("live");
}
function hands(dt: number): Hands {
  const on = (...codes: string[]) => Number(codes.some((code) => keys.has(code)));
  const { camera } = patrol,
    side = on("ArrowRight") - on("ArrowLeft"),
    up = on("ArrowUp") - on("ArrowDown");
  if (camera.on && (side || up)) patrol.call("look", side * camera.width * 0.6 * dt, up * camera.width * 0.6 * dt);
  else if (side || up) (chase.around -= side * 1.4 * dt), (chase.above = clamp(chase.above - up * dt, -0.2, 1.3));
  const own = { climb: on("KeyQ") - on("KeyE"), throttle: on("KeyW") - on("KeyS") };
  // A second of a full key changes the height by 60 m and the speed by 6 m/s (Patrol::fly).
  if (own.climb || own.throttle) trim.height = trim.speed = 0;
  if (dt > 0 && !paused && (trim.height || trim.speed)) {
    own.climb = clamp(trim.height / (60 * dt), -1, 1);
    own.throttle = clamp(trim.speed / (6 * dt), -1, 1);
    trim.height -= own.climb * 60 * dt;
    trim.speed -= own.throttle * 6 * dt;
  }
  return { turn: on("KeyD") - on("KeyA"), ...own };
}

// Sound: the engine, the air and the sea from the recordings KestrelBeam uses, and short tones for the radio.
const loops = Object.fromEntries(["prop", "air", "surf"].map((name) => [name, Object.assign(new Audio(), { loop: true, volume: 0, preload: "none", src: `assets/flight/${name}.mp3` })]));
let loud = true,
  tones: AudioContext | undefined;
function sound(play: boolean) {
  for (const loop of Object.values(loops)) play && loud ? loop.play().catch(() => {}) : loop.pause(); // a browser may want a click first
}
function beep(pitch: number) {
  if (!loud || !window.AudioContext) return;
  tones ??= new AudioContext();
  const tone = tones.createOscillator(),
    level = tones.createGain(),
    now = tones.currentTime;
  tone.frequency.value = pitch;
  level.gain.setValueAtTime(0.05, now);
  level.gain.exponentialRampToValueAtTime(0.0005, now + 0.16);
  tone.connect(level).connect(tones.destination);
  tone.start(now);
  tone.stop(now + 0.17);
}

/** A place on a vessel, given ahead, above and to the right of its middle. */
const on = (p: Vec3, a: Axes, [x, y, z]: number[]) => p.map((v, i) => v + a.forward[i] * x + a.up[i] * y + a.right[i] * z) as Vec3;
function shot(): Shot {
  const { t, cutter, drone, vessels, units, camera } = patrol;
  const things: Thing[] = [],
    lamps: Lamp[] = [],
    wakes: Wake[] = [];
  const mark = (p: Vec3, a: Axes, at: number[], color: Vec3, reach = 0) => lamps.push({ p: on(p, a, at), color, reach });
  const [white, red, green, warm]: Vec3[] = [[0.9, 0.9, 0.85], [0.95, 0.05, 0.03], [0.05, 0.85, 0.3], [1, 0.72, 0.4]];

  const ship = axes(cutter.heading, 0, 0.012 * Math.sin(t * 0.55)),
    middle: Vec3 = [cutter.x, cutter.y, 0];
  things.push({ model: "nsc758", p: middle, axes: ship, glow: 0.004 });
  wakes.push({ ...cutter, track: "nsc758" });
  if (patrol.phase !== "flying" || drone.airborne < 90 || drone.auto === "land") {
    mark(middle, ship, [-22.6, 13.47, 5], [0.62, 0.46, 0.28], 19);
    mark(middle, ship, [-22.6, 13.47, -5], [0.62, 0.46, 0.28], 19);
  }
  mark(middle, ship, [4.72, 38.35, 0], white);
  mark(middle, ship, [-63.8, 2.53, 0], white);
  mark(middle, ship, [19.1, 17.48, -7.84], red);
  mark(middle, ship, [19.1, 17.48, 7.84], green);
  for (const [i, vessel] of fleet(cutter, patrol.scout).entries()) {
    if (vessel.lead) continue;
    const pose = axes(vessel.heading, 0, 0.014 * Math.sin(t * 0.48 + i * 1.7)),
      p: Vec3 = [vessel.x, vessel.y, 0];
    things.push({ model: vessel.model, p, axes: pose, glow: 0.006 });
    wakes.push({ ...vessel, track: vessel.model });
    mark(p, pose, [-25, 13.95, 3], [0.95, 0.82, 0.66], 38);
    mark(p, pose, [-25, 13.95, -3], [0.95, 0.82, 0.66], 38);
    mark(p, pose, [6.5, 38.1, 0], [0.72, 0.72, 0.68]);
    mark(p, pose, [-63.66, 8.98, 1.5], white);
    mark(p, pose, [6.5, 33.4, -4.92], red);
    mark(p, pose, [6.5, 33.4, 4.92], green);
  }

  vessels.forEach((v, i) => {
    const bob = 0.12 * Math.sin(t * 1.1 + i * 2),
      small = v.kind === "skiff" || v.kind === "panga",
      a = axes(v.heading, (small ? 0.035 * Math.sin(t * 1.7 + i) : 0) + Math.min(0.06, v.speed * (small ? 0.004 : 0)), v.kind === "cargo" ? 0 : 0.05 * Math.sin(t * 0.9 + i));
    const p: Vec3 = [v.x, v.y, v.kind === "cargo" ? 0 : bob];
    things.push({ model: v.kind, p, axes: a, glow: v.kind === "longliner" ? 0.05 : 0 });
    wakes.push(v);
    if (v.kind === "longliner") {
      mark(p, a, [2, 9, 0], warm, 26);
      mark(p, a, [-3.5, 11, 0], white);
    } else if (v.kind === "panga") mark(p, a, [-1.2, 2.6, 0], warm, 7);
    else if (v.kind === "cargo") {
      mark(p, a, [84, 26, 0], white);
      mark(p, a, [-74, 50, 0], white);
      mark(p, a, [-68, 38, -14], red);
      mark(p, a, [-68, 38, 14], green);
      mark(p, a, [-66, 20, 0], warm, 40);
    }
  });
  for (const unit of units) {
    if (unit.state === "aboard" || unit.wait > 0) {
      if (unit.id !== "helo") {
        const berth = on(middle, ship, [-57.6, 1.65, unit.id === "lri" ? 2.7 : -2.7]);
        things.push({ model: unit.id, p: berth, axes: ship, stowed: true });
      }
      continue;
    }
    const helo = unit.id === "helo",
      a = axes(unit.heading, helo ? -0.0025 * unit.speed : Math.min(0.07, unit.speed * 0.005), helo ? 0 : 0.04 * Math.sin(t * 1.9)),
      p: Vec3 = [unit.x, unit.y, helo ? unit.z : 0.1 * Math.sin(t * 2.1)];
    things.push({ model: unit.id, p, axes: a, spin: t * 36 });
    if (unit.id !== "helo") wakes.push({ ...unit, track: unit.id, beam: unit.id === "lri" ? 3.2 : 2.72 });
    if (t % 1 < 0.5) mark(p, a, helo ? [-1, -1.1, 0] : [unit.id === "lri" ? -0.35 : 0.08, 3.65, 0], helo ? red : [0.12, 0.3, 1], helo ? 0 : 6);
    if (helo && unit.state === "alongside" && unit.goal) lamps.push({ p: [unit.goal.vessel.x, unit.goal.vessel.y, 14], color: [0.9, 0.92, 1], reach: 13 });
  }
  patrol.bales.forEach((b, i) => things.push({ model: "bale", p: [b.x, b.y, 0.08 * Math.sin(t * 1.3 + i)], axes: axes(i) }));

  const aspect = scenery.width / scenery.height;
  if (camera.on) {
    eye = [drone.x, drone.y, drone.z - 0.3];
    axesNow = axes(camera.az, camera.el);
    lens = [1 / Math.tan(camera.width / 2), aspect / Math.tan(camera.width / 2)];
    return { eye, axes: axesNow, lens, near: 40, mode: camera.infrared ? (black ? 3 : 2) : 1, t, things, lamps, wakes };
  }
  const lost = patrol.phase === "crashed" ? t - patrol.wreck.since : -1,
    blast = lost < 0 ? undefined : { at: [drone.x, drone.y, drone.z], size: burst(3), since: lost };
  if (blast) lamps.push({ p: [drone.x, drone.y, drone.z + 7], color: [1, 0.5, 0.18].map((v) => v * Math.min(1, shining(lost) / 3)) as Vec3, reach: 55, bare: true });
  else things.push({ model: "vbat", p: [drone.x, drone.y, drone.z], axes: axes(drone.heading, drone.pitch, drone.bank), spin: patrol.phase === "deck" ? 0 : t * 60, glow: 0.035 });
  // Show the cutter underway before the pilot takes control of the chase camera.
  if (!briefed()) {
    const wide = clamp((chase.away - 25) / 100, 0, 1);
    axesNow = axes(cutter.heading + chase.around, -Math.max(0.05, chase.above));
    const zoom = 1.66 - 0.15 * wide;
    lens = [zoom, zoom * aspect];
    // Zoom from the full hull down to the aircraft on its landing mark.
    const formation = clamp((chase.away - 140) / 275, 0, 1);
    const aim = on(middle, ship, [-40 + 41 * wide - 123 * formation, DECK + 1.38 - wide * (aspect < 1 ? 47 : 6), 0]);
    // Leave the lower right clear for the orders without hiding an escort.
    const offset = aspect < 1 ? 0 : Math.min(0.19, 253 / scenery.clientWidth);
    eye = aim.map((v, i) => v + chase.away * (formation * (axesNow.right[i] * offset + axesNow.up[i] * (aspect < 1 ? -0.105 : -0.044)) - axesNow.forward[i])) as Vec3;
    eye[2] = Math.max(eye[2], DECK + 1.2);
    return { eye, axes: axesNow, lens, near: 0.5, mode: 0, t, things, lamps, wakes };
  }
  const away = blast ? Math.max(chase.away, 34) : chase.away;
  axesNow = axes(drone.heading + chase.around, -(blast ? Math.max(chase.above, 0.12) : chase.above));
  const focal = aspect > 1 ? 1.5 : 1.9;
  lens = aspect > 1 ? [focal, focal * aspect] : [focal, focal * aspect];
  eye = [drone.x, drone.y, drone.z].map((v, i) => v - axesNow.forward[i] * away + axesNow.up[i] * away * 0.1) as Vec3;
  const deck = Math.hypot(eye[0] - cutter.x, eye[1] - cutter.y) < 66 ? DECK + 1.2 : 1.5;
  eye[2] = Math.max(eye[2], deck);
  return { eye, axes: axesNow, lens, near: 0.4, mode: 0, t, things, lamps, wakes, blast };
}

/** Where a place in the world lies on the overlay, in CSS pixels, or null behind the camera. */
function project(p: Vec3): [number, number] | null {
  const off = p.map((v, i) => v - eye[i]),
    [x, y, z] = [axesNow.right, axesNow.up, axesNow.forward].map((axis) => axis.reduce((sum, v, i) => sum + v * off[i], 0));
  if (z < 1) return null;
  return [(overlay.clientWidth / 2) * (1 + (x / z) * lens[0]), (overlay.clientHeight / 2) * (1 - (y / z) * lens[1])];
}
const nautical = (metres: number) => (metres / NM).toFixed(1) + " NM";
function fit(canvas: HTMLCanvasElement, most = 2) {
  const dense = Math.min(most, devicePixelRatio),
    [w, h] = [Math.round(canvas.clientWidth * dense), Math.round(canvas.clientHeight * dense)];
  if (canvas.width !== w || canvas.height !== h) (canvas.width = w), (canvas.height = h);
  return dense;
}
const mono = (size: number, weight = 500) => `${weight} ${size}px "IBM Plex Mono", monospace`;

function drawOverlay() {
  const dense = fit(overlay),
    ctx = overlay.getContext("2d")!,
    [w, h] = [overlay.clientWidth, overlay.clientHeight],
    { camera, drone, t } = patrol;
  ctx.setTransform(dense, 0, 0, dense, 0, 0);
  ctx.clearRect(0, 0, w, h);
  if (!briefed()) return;
  drawCompass(ctx, w / 2, $("scope").offsetLeft, Math.min(420, w * 0.4), facing(), drone.heading);
  ctx.shadowColor = "#000";
  ctx.shadowBlur = 3;
  ctx.textBaseline = "middle";
  const label = (text: string, x: number, y: number, color: string) => {
    ctx.font = mono(12, 600);
    ctx.fillStyle = color;
    ctx.fillText(text, x, y);
  };
  const bracket = (own: Track) => clamp((own.span * w) / 2 + 8, 11, 170);
  for (const ping of patrol.pings) {
    const at = project([ping.x, ping.y, 0]),
      age = t - ping.at;
    if (!at || (age > 240 && ping !== patrol.pings.at(-1))) continue;
    ctx.strokeStyle = ctx.fillStyle = "#ff8a5c";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(at[0], at[1]);
    ctx.lineTo(at[0], at[1] - 34);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(at[0], at[1] - 39, 5, 0, 7);
    ctx.fill();
    if (age < 6) {
      ctx.globalAlpha = 1 - (age % 2) / 2;
      ctx.beginPath();
      ctx.ellipse(at[0], at[1], 10 + 26 * (age % 2), 4 + 10 * (age % 2), 0, 0, 7);
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
    label(`Ping ${ping.n}`, at[0] + 10, at[1] - 39, "#ffb698");
  }
  for (const own of patrol.tracks) {
    const at = own === camera.lock && own.visible ? own.vessel : own.now,
      p = project([at.x, at.y, 1]),
      picked = own === patrol.selected;
    if (!p || p[0] < 0 || p[0] > w || p[1] < 0 || p[1] > h) {
      if (!picked) continue;
      // Off the screen: point the way to it.
      const turn = wrap(bearing(drone, at) - facing()),
        [left, right] = w > 820 ? [300, 390] : [12, 60]; // beside the panels
      label(turn > 0 ? `${own.id} ▶` : `◀ ${own.id}`, turn > 0 ? w - right : left, h * 0.42, TONES[own.status]);
      continue;
    }
    const size = camera.on ? bracket(own) : picked ? 11 : 7;
    ctx.strokeStyle = TONES[own.status];
    ctx.lineWidth = picked ? 2 : 1.3;
    ctx.beginPath();
    for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      ctx.moveTo(p[0] + sx * size, p[1] + sy * size * 0.45);
      ctx.lineTo(p[0] + sx * size, p[1] + sy * size);
      ctx.lineTo(p[0] + sx * size * 0.45, p[1] + sy * size);
    }
    ctx.stroke();
    label(own.id + (picked ? ` ${nautical(apart(at, drone))}` : ""), p[0] + size + 6, p[1], TONES[own.status]);
  }
  for (const unit of patrol.units) {
    const p = unit.state !== "aboard" && unit.wait <= 0 && project([unit.x, unit.y, unit.z + 3]);
    if (p) label(unit.id === "helo" ? "MH-65" : unit.id === "lri" ? "LRI-II" : "OTH-IV", p[0] - 18, p[1] - 16, FRIEND);
  }
  for (const own of fleet(patrol.cutter, patrol.scout)) {
    const p = project([own.x, own.y, 36]);
    if (!p) continue;
    if (own.lead) {
      if (patrol.phase === "flying" && apart(drone, patrol.cutter) > 150) label("Stone", p[0] - 16, p[1] - 12, FRIEND);
    } else if (patrol.phase !== "deck" && (camera.on || apart(drone, own) > 180)) label(own.name, p[0] - 22, p[1] - 12, FRIEND);
  }
  if (!camera.on) return;

  // The camera's own marks.
  const [cx, cy] = [w / 2, h / 2],
    ink = camera.infrared && black ? "#0b0b0c" : "#f2f2ee";
  ctx.shadowColor = camera.infrared && black ? "#fff" : "#000";
  ctx.strokeStyle = ink;
  ctx.lineWidth = 1.4;
  ctx.beginPath();
  for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
    ctx.moveTo(cx + dx * 14, cy + dy * 14);
    ctx.lineTo(cx + dx * 46, cy + dy * 46);
  }
  ctx.stroke();
  const { lock } = camera;
  ctx.textAlign = "center";
  // Clear of the brackets round what it follows.
  const clear = Math.max(56, lock ? bracket(lock) + 14 : 0);
  const lines = [
    `${camera.infrared ? (black ? "IR black hot" : "IR white hot") : "Low light"}  ${camera.zoom.toFixed(1)}×  ${compass(camera.az)}`,
    camera.range ? `Range ${(camera.range / 1000).toFixed(2)} km` : "Above the horizon",
    camera.place,
  ];
  lines.forEach((text, i) => label(text, cx, cy + clear + 8 + 18 * i, ink));
  if (lock) {
    label(lock.visible ? `Tracking ${lock.id}  ${(lock.speed / KNOT).toFixed(0)} kn  ${compass(lock.heading)}` : `Searching for ${lock.id}`, cx, cy - clear - 14, ink);
    if (lock.known > 0 && lock.known < 1) {
      ctx.fillStyle = "#0009";
      ctx.fillRect(cx - 60, cy - clear - 3, 120, 5);
      ctx.fillStyle = "#ff8a5c";
      ctx.fillRect(cx - 60, cy - clear - 3, 120 * lock.known, 5);
    }
  }
  ctx.textAlign = "start";
}

function drawRadar(now: number) {
  const dense = fit(radar),
    ctx = radar.getContext("2d")!,
    size = radar.clientWidth,
    c = size / 2,
    { drone, t, cutter } = patrol;
  if (!size) return;
  const scale = (c - RIM) / (range * NM),
    at = (p: { x: number; y: number }): [number, number] => [c + (p.x - drone.x) * scale, c - (p.y - drone.y) * scale];
  ctx.setTransform(dense, 0, 0, dense, 0, 0);
  ctx.fillStyle = "#020806";
  ctx.fillRect(0, 0, size, size);
  ctx.save();
  ctx.beginPath();
  ctx.arc(c, c, c - RIM, 0, 7);
  ctx.clip();
  ctx.fillStyle = "#03150f";
  ctx.fillRect(0, 0, size, size);
  // Water the sea search has covered, and the edge of its box.
  const cells = BOX / CELL,
    [left, top] = at({ x: -BOX / 2, y: BOX / 2 });
  ctx.fillStyle = "#1c5a78";
  ctx.globalAlpha = 0.42;
  ctx.beginPath();
  [...patrol.covered].forEach((seen, k) => seen === "1" && ctx.rect(left + (k % cells) * CELL * scale, top + Math.floor(k / cells) * CELL * scale, CELL * scale + 0.6, CELL * scale + 0.6));
  ctx.fill();
  ctx.globalAlpha = 1;
  ctx.strokeStyle = "#3b7f9f";
  ctx.setLineDash([4, 4]);
  ctx.strokeRect(left, top, BOX * scale, BOX * scale);
  ctx.setLineDash([]);
  // The antenna turns once in 2.5 seconds, and what it passes fades until it comes round again.
  const sweep = ((now / 2500) % 1) * 2 * Math.PI,
    glow = ctx.createConicGradient(sweep - Math.PI / 2, c, c);
  glow.addColorStop(0, "#2dff9a00");
  glow.addColorStop(0.72, "#2dff9a00");
  glow.addColorStop(1, "#2dff9a59");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, size, size);
  const fresh = (angle: number) => 1 - ((((sweep - angle) % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI)) / (2 * Math.PI);
  // Echoes from the waves close by.
  ctx.fillStyle = "#38d58a";
  const turn = Math.floor(now / 2500);
  for (let k = 0; k < 70; k++) {
    const a = (k * 2.39996 + turn * 0.7) % (2 * Math.PI),
      r = 2200 * scale * Math.sqrt(((k * 7919 + turn * 104729) % 997) / 997);
    ctx.globalAlpha = 0.4 * fresh(a) ** 2;
    ctx.fillRect(c + r * Math.sin(a), c - r * Math.cos(a), 1.6, 1.6);
  }
  ctx.globalAlpha = 1;
  ctx.strokeStyle = "#2a7a57";
  ctx.lineWidth = 1;
  for (let k = 1; k <= 3; k++) {
    ctx.beginPath();
    ctx.arc(c, c, ((c - RIM) * k) / 3, 0, 7);
    ctx.stroke();
  }
  if (patrol.searching) {
    // The search looks back and forth over the half of the sea ahead.
    const swing = drone.heading - Math.PI / 2 + Math.sin(now / 900) * 1.45;
    ctx.fillStyle = "#6ac8ff30";
    ctx.beginPath();
    ctx.moveTo(c, c);
    ctx.arc(c, c, 14000 * scale, swing - 0.12, swing + 0.12);
    ctx.fill();
  }
  if (patrol.camera.on) {
    const { az, width } = patrol.camera;
    ctx.strokeStyle = "#f2f2ee99";
    ctx.beginPath();
    for (const side of [-1, 1]) {
      ctx.moveTo(c, c);
      ctx.lineTo(c + size * Math.sin(az + (side * width) / 2), c - size * Math.cos(az + (side * width) / 2));
    }
    ctx.stroke();
  }
  if (drone.auto === "point" || drone.auto === "search") {
    const [x, y] = at(patrol.goal);
    ctx.strokeStyle = "#f2f2ee";
    ctx.setLineDash([2, 4]);
    ctx.beginPath();
    ctx.moveTo(c, c);
    ctx.lineTo(x, y);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  for (const ping of patrol.pings.slice(-12)) {
    const [x, y] = at(ping);
    ctx.strokeStyle = "#ff8a5c";
    ctx.beginPath();
    ctx.arc(x, y, t - ping.at < 6 ? 4 + (((t - ping.at) * 6) % 12) : 4, 0, 7);
    ctx.stroke();
  }
  for (const own of patrol.tracks) {
    const where = own.now,
      [x, y] = at(where),
      old = t - own.seen > 12;
    ctx.globalAlpha = old ? 0.45 : 0.5 + 0.5 * fresh(bearing(drone, where));
    ctx.fillStyle = ctx.strokeStyle = TONES[own.status];
    ctx.beginPath();
    ctx.arc(x, y, old ? 2.4 : 3.4, 0, 7);
    old ? ctx.stroke() : ctx.fill();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x + Math.sin(own.heading) * own.speed * 180 * scale, y - Math.cos(own.heading) * own.speed * 180 * scale); // where it will be in three minutes
    ctx.stroke();
    ctx.globalAlpha = 1;
    if (own === patrol.selected) ctx.strokeRect(x - 7, y - 7, 14, 14);
    ctx.font = mono(10);
    ctx.fillText(own.id.slice(2), x + 7, y - 6);
  }
  if (patrol.scout) {
    const [x, y] = at(patrol.scout), [gx, gy] = at(patrol.scout.destination);
    ctx.strokeStyle = ctx.fillStyle = FRIEND;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(gx, gy);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.font = mono(10);
    ctx.fillText(String(patrol.scout.hull), x + 7, y + 10);
    ctx.fillRect(x - 3, y - 3, 6, 6);
  }
  ctx.fillStyle = ctx.strokeStyle = FRIEND;
  for (const own of [...fleet(cutter, patrol.scout), ...patrol.units.filter((u) => u.state !== "aboard" && u.wait <= 0)]) {
    const [x, y] = at(own);
    ctx.beginPath();
    if ("lead" in own) ctx.rect(x - 4, y - 4, 8, 8);
    else ctx.arc(x, y, 3.5, 0, 7);
    ctx.stroke();
  }
  ctx.translate(c, c);
  ctx.rotate(drone.heading);
  ctx.fillStyle = "#fff";
  ctx.beginPath();
  ctx.moveTo(0, -7);
  ctx.lineTo(4.5, 5);
  ctx.lineTo(-4.5, 5);
  ctx.fill();
  ctx.restore();
  ctx.font = mono(9.5);
  ctx.fillStyle = "#7fd6ae";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (let k = 0; k < 12; k++) {
    const a = (k * Math.PI) / 6;
    ctx.fillText(String(k * 30).padStart(3, "0"), c + (c - RIM / 2) * Math.sin(a), c - (c - RIM / 2) * Math.cos(a));
  }
  ctx.textAlign = "start";
}

const shown = { lines: 0, alongside: 0, alarmed: 0, over: false, at: 0 };
const pressed = (id: string, on: boolean) => $(id).setAttribute("aria-pressed", String(on));
const write = (id: string, text: string) => {
  const el = $(id);
  if (el.textContent !== text) el.textContent = text;
};
const time = (seconds: number) => [3600, 60, 1].map((unit) => String(Math.floor(seconds / unit) % (unit === 3600 ? 24 : 60)).padStart(2, "0")).join(":");
const AUTO: Record<Auto, string> = { hand: "By hand", point: "To a point", orbit: "Orbit", search: "Search", land: "Landing" };
function drawText() {
  const { drone, camera, tracks, selected, radio, t } = patrol;
  for (; shown.lines < radio.length; shown.lines++) {
    const { t: at, from, text, tone } = radio[shown.lines],
      line = document.createElement("li"),
      stamp = document.createElement("time"),
      words = document.createElement("span");
    stamp.textContent = time(7200 + at).slice(0, 5);
    words.textContent = `${from}: ${text}`;
    if (tone) words.className = tone;
    line.append(stamp, words);
    $("radio").prepend(line);
    if (from !== "V-BAT") beep(tone === "bad" ? 420 : 640);
  }
  const scout = patrol.scout;
  $("dispatch").hidden = !!scout;
  $("recall").hidden = !scout;
  if (scout) {
    const name = scout.hull === 750 ? "Bertholf" : "Waesche";
    write("scout-status", name + (scout.returning ? " returning" : " searching"));
    $<HTMLButtonElement>("recall").disabled = scout.returning;
  } else write("scout-status", "Send a cutter to search");
  write("speed", `${(drone.speed / KNOT).toFixed(0)} kn`);
  write("altitude", `${(Math.round(drone.z / FOOT / 10) * 10).toLocaleString("en-US")} ft`);
  write("heading", compass(drone.heading));
  write("auto", AUTO[drone.auto]);
  write("searched", `${Math.round(patrol.share * 100)}%`);
  write("fuel", time(drone.fuel).slice(0, 5).replace(":", " h ") + " m");
  write("clock", time(7200 + t));
  pressed("search", patrol.searching);
  pressed("camera", camera.on);
  pressed("infrared", camera.infrared);
  pressed("track", !!camera.lock);
  pressed("orbit", drone.auto === "orbit");
  pressed("pause", paused);
  pressed("land", drone.auto === "land" || patrol.phase === "landing");
  write("landing", patrol.phase === "deck" ? "Launch" : "Land");
  $<HTMLButtonElement>("land").disabled = ["launch", "crashed"].includes(patrol.phase);
  for (const id of ["search", "camera", "infrared", "ping"]) $<HTMLButtonElement>(id).disabled = !aloft();
  $<HTMLButtonElement>("track").disabled = $<HTMLButtonElement>("orbit").disabled = !selected || !aloft();
  for (const button of $("rates").querySelectorAll<HTMLElement>("[data-rate]")) button.setAttribute("aria-pressed", String(Number(button.dataset.rate) === rate));
  for (const button of $("ranges").children as HTMLCollectionOf<HTMLElement>) button.setAttribute("aria-pressed", String(Number(button.dataset.range) === range));

  const stopped = patrol.vessels.filter((v) => v.held).length;
  const tasks: [string, string, boolean][] = [
    ["Contacts found", String(tracks.length), tracks.length > 0],
    ["Identified", String(tracks.filter((k) => k.known >= 1).length), false],
    ["Alerts sent", String(patrol.alerts), false],
    ["Boats stopped", `${stopped} of 2`, stopped === 2],
  ];
  const html = tasks.map(([name, value, done]) => `<li${done ? ' class="done"' : ""}>${name}<b>${value}</b></li>`).join("");
  if ($("tasks").innerHTML !== html) $("tasks").innerHTML = html;

  $("none").hidden = tracks.length > 0;
  const words: Record<Status, string> = { unknown: "Unknown", suspect: "Suspect", cleared: "Harmless", held: "Stopped" };
  // The rows stay and only their text changes, so that a click never lands on a button that is gone.
  tracks.forEach((k, i) => {
    let row = $("contacts").children[i] as HTMLButtonElement | undefined;
    if (!row) {
      row = Object.assign(document.createElement("button"), { type: "button", innerHTML: "<i></i><span></span><span></span><span></span>" });
      row.dataset.id = k.id;
      $("contacts").append(row);
    }
    row.setAttribute("aria-pressed", String(k === selected));
    row.style.setProperty("--tone", TONES[k.status]);
    [k.id, (k.vessel.name ? "AIS, " : "") + words[k.status].toLowerCase(), nautical(apart(k.now, drone))].forEach((text, n) => {
      const cell = row.children[n + 1];
      if (cell.textContent !== text) cell.textContent = text;
    });
  });
  $("contact").hidden = !selected;
  if (selected) {
    const age = Math.round(t - selected.seen);
    write("facts", `${compass(bearing(drone, selected.now))}, ${(selected.speed / KNOT).toFixed(0)} kn on ${compass(selected.heading)}. ${age < 6 ? selected.source : `Last seen ${age < 90 ? `${age} s` : `${Math.round(age / 60)} min`} ago`}`);
    write("look", selected.look ? selected.look + (selected.vessel.name ? ` AIS: ${selected.vessel.name}.` : "") : selected.vessel.name ? `AIS: ${selected.vessel.name}. Not seen by the camera yet.` : "");
  }
  const hint = !briefed() ? "" : paused ? "Paused. Press Space to go on." : patrol.advice;
  write("advice", hint);
  $("advice").hidden = !hint;
}

function finish() {
  shown.over = true;
  const rows = patrol.score,
    total = rows.reduce((sum, row) => sum + row.points, 0),
    stopped = patrol.vessels.filter((v) => v.held).length;
  $("verdict").textContent = ["Both boats got away", "One boat stopped, one got away", "Both boats stopped"][stopped];
  $("points").innerHTML = [...rows, { label: "Total", points: total }].map(({ label, points }) => `<tr><td>${label}</td><td>${points < 0 ? "−" + -points : points}</td></tr>`).join("");
  $<HTMLDialogElement>("debrief").showModal();
}

let last = performance.now();
const changed = changes();
function frame(now: number) {
  requestAnimationFrame(frame);
  const dt = Math.min(0.1, (now - last) / 1000);
  last = now;
  if ((window.frameElement as HTMLElement | null)?.hidden) return void changed(); // another tab of the station is open
  const asked = hands(dt);
  if (!paused) {
    const span = dt * (["launch", "landing", "crashed"].includes(patrol.phase) || !briefed() ? 1 : rate),
      steps = Math.ceil(span / 0.1);
    if (steps) patrol.step(span / steps, steps, { ...asked, climb: asked.climb / rate, throttle: asked.throttle / rate });
  }
  // Time slows down for what one should not miss.
  const alongside = patrol.units.filter((u) => u.state === "alongside").length,
    alarmed = patrol.tracks.filter((k) => k.vessel.alarmed).length;
  if (alongside > shown.alongside || alarmed > shown.alarmed) rate = 1;
  Object.assign(shown, { alongside, alarmed });

  // Every step and every command brings a new camera, so while it is paused the picture stands.
  if (changed(patrol.camera, black, range, ...Object.values(chase), overlay.clientWidth, overlay.clientHeight, radar.clientWidth, devicePixelRatio)) {
    fit(scenery, 1.5);
    scene.draw(shot());
    drawOverlay();
    drawRadar(now);
  }
  if (now - shown.at > 120) {
    shown.at = now;
    drawText();
    if (briefed() && loud && loops.prop.paused && !document.hidden) sound(true); // back from another tab
  }
  $("crash").hidden = patrol.phase !== "crashed";
  if (patrol.phase === "crashed") write("why", patrol.wreck.why), write("countdown", countdown(patrol.t - patrol.wreck.since));
  const flying = aloft(),
    low = clamp(1 - patrol.drone.z / 250, 0, 1);
  loops.prop.volume = flying && !paused ? (patrol.camera.on ? 0.1 : 0.24) : 0;
  loops.air.volume = flying && !paused ? 0.1 : 0;
  loops.surf.volume = paused ? 0 : 0.35 * low;
  if (patrol.phase === "over" && !shown.over) finish();
}

async function start() {
  scene = new NightScene(scenery);
  const ended = counter(2);
  [engine] = await Promise.all([window.KestrelLive().finally(ended), scene.load().finally(ended)]);
  patrol = new Patrol(engine);
  loaded();
  $("brief").hidden = false;

  $("rates").prepend(...RATES.map((value) => Object.assign(document.createElement("button"), { type: "button", textContent: `${value}×`, title: `Time runs ${value === 1 ? "as it does" : `${value} times faster`}` })));
  [...$("rates").children].slice(0, RATES.length).forEach((button, i) => ((button as HTMLElement).dataset.rate = String(RATES[i])));
  $("ranges").append(...RANGES.map((value) => {
    const button = Object.assign(document.createElement("button"), { type: "button", textContent: `${value} NM` });
    button.dataset.range = String(value);
    return button;
  }));
  $("alerts").innerHTML = ALERTS.map((text, i) => `<button type="button" data-key="Digit${i + 1}"><kbd>${i + 1}</kbd>${text}</button>`).join("");
  $("rates").addEventListener("click", (e) => (rate = Number((e.target as HTMLElement).dataset.rate) || rate));
  $("ranges").addEventListener("click", (e) => (range = Number((e.target as HTMLElement).dataset.range) || range));
  $("alerts").addEventListener("click", (e) => press[(e.target as HTMLElement).closest("button")?.dataset.key ?? ""]?.());
  $("contacts").addEventListener("click", (e) => {
    const own = patrol.tracks.find((k) => k.id === (e.target as HTMLElement).closest("button")?.dataset.id);
    if (own) select(own);
  });
  for (const [id, code] of [["search", "KeyV"], ["camera", "KeyC"], ["infrared", "KeyI"], ["track", "KeyT"], ["orbit", "KeyO"], ["ping", "KeyP"], ["land", "KeyL"], ["closer", "Equal"], ["wider", "Minus"], ["pause", "Space"]]) $(id).addEventListener("click", press[code]);
  $("dispatch").addEventListener("click", (e) => {
    const hull = (e.target as HTMLElement).closest("button")?.dataset.hull;
    if (hull) patrol.call("dispatch", Number(hull));
  });
  $("recall").addEventListener("click", () => patrol.call("dispatch", 0));
  $("launch").addEventListener("click", launch);
  $("sound").addEventListener("click", () => {
    loud = !loud;
    pressed("sound", loud);
    sound(loud);
  });
  $("again").addEventListener("click", () => {
    $<HTMLDialogElement>("debrief").close();
    restart();
  });
  $("close").addEventListener("click", () => $<HTMLDialogElement>("debrief").close());
  $("debrief").addEventListener("close", () => patrol.call("go_on"));

  // After a click of the mouse the keys, Space above all, belong to the drone again.
  addEventListener("click", (e) => e.detail && (e.target as HTMLElement).closest("button") && overlay.focus());
  addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || $<HTMLDialogElement>("debrief").open) return;
    // A button in focus keeps Space to itself.
    if (e.code === "Space" && (e.target as HTMLElement).closest("button,summary")) return;
    if (/^(Arrow|Space)/.test(e.code)) e.preventDefault();
    keys.add(e.code);
    if (e.repeat || (!briefed() && e.code !== "Space")) return;
    if (!aloft() && /^Key[VCIOP]$/.test(e.code)) return;
    press[e.code]?.();
  });
  addEventListener("keyup", (e) => keys.delete(e.code));
  addEventListener("blur", () => keys.clear());
  window.frameElement?.addEventListener("pause-flight", () => (keys.clear(), sound(false)));
  document.addEventListener("visibilitychange", () => (document.hidden ? sound(false) : changed()));

  // One finger or the mouse looks around, two fingers zoom, a tap picks a contact.
  const held = new Map<number, [number, number]>();
  let moved = 0;
  overlay.addEventListener("pointerdown", (e) => {
    overlay.setPointerCapture(e.pointerId);
    held.set(e.pointerId, [e.clientX, e.clientY]);
    if (held.size === 1) moved = 0;
  });
  overlay.addEventListener("pointermove", (e) => {
    const from = held.get(e.pointerId);
    if (!from) return;
    const [dx, dy] = [e.clientX - from[0], e.clientY - from[1]],
      other = [...held].find(([id]) => id !== e.pointerId)?.[1];
    held.set(e.pointerId, [e.clientX, e.clientY]);
    moved += Math.hypot(dx, dy);
    if (moved < 5) return;
    if (other) return zoom(clamp(Math.hypot(from[0] - other[0], from[1] - other[1]) / Math.max(1, Math.hypot(e.clientX - other[0], e.clientY - other[1])), 0.8, 1.25));
    const per = (patrol.camera.on ? patrol.camera.width : 3) / overlay.clientWidth;
    if (patrol.camera.on) patrol.call("look", -dx * per, dy * per);
    else (chase.around += dx * per), (chase.above = clamp(chase.above + dy * per, -0.2, 1.3));
  });
  overlay.addEventListener("pointerup", (e) => {
    if (moved >= 5) return;
    const near = patrol.tracks
      .map((k) => ({ k, p: project([k.now.x, k.now.y, 1]) }))
      .filter(({ p }) => p && Math.hypot(p[0] - e.offsetX, p[1] - e.offsetY) < 34)
      .sort((a, b) => Math.hypot(a.p![0] - e.offsetX, a.p![1] - e.offsetY) - Math.hypot(b.p![0] - e.offsetX, b.p![1] - e.offsetY))[0];
    if (near) select(near.k);
  });
  for (const type of ["pointerup", "pointercancel"] as const) overlay.addEventListener(type, (e) => held.delete(e.pointerId));
  overlay.addEventListener("wheel", (e) => {
    e.preventDefault();
    zoom(Math.exp(clamp(e.deltaY, -60, 60) * 0.005));
  }, { passive: false });
  let rolled = 0;
  radar.addEventListener("wheel", (e) => {
    e.preventDefault();
    // A notch of a wheel is one range, and so is a stroke on a touchpad.
    rolled = Math.sign(e.deltaY) === Math.sign(rolled) ? rolled + e.deltaY : e.deltaY;
    if (Math.abs(rolled) < 50) return;
    range = RANGES[clamp(RANGES.indexOf(range) + Math.sign(rolled), 0, RANGES.length - 1)];
    rolled = 0;
  }, { passive: false });
  radar.addEventListener("click", (e) => {
    const c = radar.clientWidth / 2,
      scale = (c - RIM) / (range * NM),
      at = { x: patrol.drone.x + (e.offsetX - c) / scale, y: patrol.drone.y - (e.offsetY - c) / scale };
    const near = patrol.tracks.map((k) => ({ k, off: apart(k.now, at) * scale })).sort((a, b) => a.off - b.off)[0];
    if (near?.off < 13) select(near.k);
    else patrol.call("point", at.x, at.y);
  });
  scenery.addEventListener("webglcontextlost", () => {
    failed("The graphics driver stopped. Reload the page to start a new patrol.");
  });
  assist({
    patrol: () => patrol,
    briefed: () => !!briefed(),
    launch,
    trim: (height, speed) => void ((trim.height += height), (trim.speed += speed)),
    rate: (times) => (times && ((paused = false), (rate = times)), rate),
  });
  last = performance.now();
  requestAnimationFrame(frame);
}
start().catch((error: Error) => failed(error.message));
