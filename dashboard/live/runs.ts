// Monte Carlo in 3D: every seed of a scenario flies at once as a drone of the hangar, over KestrelBeam's San Diego. The results page
// (app.ts) shows this one in a frame, tells it which run and what time to show, and keeps the 2D chart and the clock.
import { models } from "./airframes.ts";
import { Area } from "./beam-area.ts";
import type { Vec3 } from "./beam-model.ts";
import * as loading from "./loading.ts";
import { changes } from "./motion.ts";
import { NavScene } from "./nav-scene.ts";
import type { Craft, Line, View } from "./nav-scene.ts";
import { RealPlace } from "./real-place.ts";
import { choices, edges, hull, lie, smooth, spot } from "./runs-model.ts";
import type { Run, Track, Tracks } from "./runs-model.ts";
import { axes } from "./vbat-scene.ts";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const overlay = $<HTMLCanvasElement>("overlay"),
  scenery = $<HTMLCanvasElement>("scene"),
  model = $<HTMLSelectElement>("model");
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const write = (id: string, text: string) => $(id).textContent !== text && ($(id).textContent = text);
const AREA = "san-diego";
/** Where home lies: on the flat ground of Mission Bay, or on the open sea for what flies from a ship. */
const BAY: [lat: number, lon: number] = [32.776, -117.218],
  SEA = [-5000, -9000];
/** Metres that a ship's deck, where the flight's heights begin, is above the water. */
const DECK = 3;
/** Metres across that a drone is drawn at least: about its real size. */
const REAL = { multirotor: 1.3, tailsitter: 3, vtol: 4 };
/** As on the 2D chart: where the drone is, and where it thinks it is. */
const TRUTH: Line["color"] = [0.525, 0.843, 1, 1],
  ESTIMATE: Line["color"] = [1, 0.388, 0.263, 1];
const WINDOWS: Record<string, string> = { gps: "GPS", vo: "Visual odometry", link: "C2 link", glitch: "GPS glitch" };

let area: Area, scene: NavScene, real: RealPlace;
/** The drone that the viewer picked, and the one that is drawn. */
let wanted = "",
  loaded = "";
let run: Run | null = null,
  tracks: Tracks | null = null,
  chosen: Track | undefined;
/** The paths of the seeds and of the chosen one's estimate, x, y and z, once for a run. */
let paths = new Map<number, Float32Array<ArrayBuffer>>(),
  thought = new Float32Array(0),
  /** Seconds between two points of the estimate. */
  thoughtStep = 0.5,
  still: Line[] = [];
let base: Vec3 = [0, 0, 0],
  time = 0,
  arrived = 0,
  following = true,
  top = false,
  shown = "";
const orbit = { yaw: 0.6, pitch: 0.42, away: 60 },
  middle: Vec3 = [0, 0, 0];
let view: View = { eye: [0, 0, 0], axes: axes(0), lens: [1, 1] };

const at = (n: number, e: number, u: number): Vec3 => [base[0] + e, base[1] + n, base[2] + u];
/** Points as one array, for the scene to draw a line through. */
const line = (points: number[][]) => new Float32Array(points.flat());
const circle = (n: number, e: number, u: number, r: number) => line(Array.from({ length: 73 }, (_, i) => at(n + r * Math.cos((i * Math.PI) / 36), e + r * Math.sin((i * Math.PI) / 36), u)));

async function show(next: Run) {
  run = next;
  const { scenario } = next;
  if (scenario !== shown) {
    const response = await fetch(`../tracks/${scenario}.json`);
    if (!response.ok) throw new Error("These flights did not load. Choose the scenario again to retry.");
    const read: Tracks = await response.json();
    if (run.scenario !== scenario) return; // another was chosen in the meantime
    tracks = read;
    const [x, y] = read.ship ? SEA : area.place(...BAY);
    base = [x, y, read.ship ? DECK : Math.max(0, area.height(x, y))];
    paths = new Map(read.seeds.map((track) => [track.seed, line(track.n.map((n, i) => at(n / 10, track.e[i] / 10, track.u[i] / 10)))]));
    const list = choices(read),
      id = list.includes(wanted) ? wanted : list[0];
    model.replaceChildren(...list.map((id) => new Option(models[id], id)));
    model.value = id;
    if (id !== loaded) await scene.load((loaded = id));
  }
  if (run !== next || !tracks) return;
  chosen = tracks.seeds.find(({ seed }) => seed === next.seed);
  if (!chosen) return;
  const highest = Math.max(...chosen.u) / 10;
  thought = line(next.t.map((t, i) => at(next.en[i], next.ee[i], smooth(chosen!.u, t) / 10)));
  thoughtStep = next.t[1] - next.t[0] || 1;
  still = [
    { points: line([[...next.home, 0], ...next.waypoints, [...next.home, 0]].map(([n, e, u]) => at(n, e, u || highest))), color: [1, 1, 1, 0.4], wide: 1.2, dash: 12, glows: true },
    { points: circle(next.home[0], next.home[1], 1, next.fence_radius), color: [1, 0.69, 0.52, 0.7], wide: 1.6, dash: 20, glows: true },
    { points: line(edges(tracks.buildings).map(([n, e, u, n1, e1, u1]) => [...at(n, e, u), ...at(n1, e1, u1)])), pairs: true, color: [1, 1, 1, 0.4], wide: 1.3, glows: true },
  ];
  if (scenario !== shown) {
    shown = scenario;
    look(following);
  }
  $("status").hidden = true;
  loading.loaded();
  arrived++;
}

/** Follow the chosen drone, or look at everything that was flown. */
function look(follow: boolean) {
  following = follow;
  $("follow").setAttribute("aria-pressed", String(follow));
  $("whole").setAttribute("aria-pressed", String(!follow));
  if (!tracks) return;
  if (follow) return void Object.assign(orbit, { away: 6.5 * REAL[tracks.airframe], pitch: 0.33 });
  const low = [Infinity, Infinity, Infinity],
    high = [-Infinity, -Infinity, -Infinity];
  for (const path of paths.values()) path.forEach((v, i) => ((low[i % 3] = Math.min(low[i % 3], v)), (high[i % 3] = Math.max(high[i % 3], v))));
  low.forEach((v, i) => (middle[i] = (v + high[i]) / 2));
  Object.assign(orbit, { away: Math.max(40, 1.15 * Math.hypot(...high.map((v, i) => v - low[i]))), pitch: 0.75 });
}

/** Where the picture shows a place, in CSS pixels, or null behind it. */
function project(p: Vec3): [number, number] | null {
  const { eye, axes: a, lens } = view,
    along = (v: Vec3) => p.reduce((sum, c, i) => sum + (c - eye[i]) * v[i], 0),
    deep = along(a.forward);
  if (deep < 0.5) return null;
  return [(0.5 + (along(a.right) * lens[0]) / deep / 2) * overlay.clientWidth, (0.5 - (along(a.up) * lens[1]) / deep / 2) * overlay.clientHeight];
}

const keys = new Set<string>(),
  changed = changes();
let last = 0;
function frame(now: number) {
  requestAnimationFrame(frame);
  const dt = Math.min(0.1, (now - last) / 1000),
    [w, h] = [overlay.clientWidth, overlay.clientHeight],
    held = (code: string) => Number(keys.has(code));
  last = now;
  if (!w || !h || !run || !tracks || !chosen || run.scenario !== shown) return;
  if (!real.scene) void real.open();
  orbit.yaw += (held("ArrowRight") - held("ArrowLeft")) * 1.4 * dt;
  orbit.pitch = clamp(orbit.pitch + (held("ArrowUp") - held("ArrowDown")) * dt, 0.03, 1.5);
  if (changed(time, arrived, following, top, w, h, devicePixelRatio, ...Object.values(orbit))) draw(w, h);
}
function draw(w: number, h: number) {
  const { airframe, seeds, ship } = tracks!,
    dense = Math.min(2, devicePixelRatio);
  const here = at(...(spot(chosen!, time) as Vec3)),
    guess = at(...([0, 1, 2].map((k) => smooth([run!.en, run!.ee][k] ?? [], time / thoughtStep)) as Vec3));
  guess[2] = here[2];
  const focus = following ? here : middle,
    way = axes(orbit.yaw, -(top ? 1.5 : orbit.pitch)),
    eye = focus.map((v, i) => v - way.forward[i] * orbit.away) as Vec3;
  eye[2] = Math.max(eye[2], area.height(eye[0], eye[1]) + 1.5);
  const tall = 2.1 * Math.min(1, w / h);
  view = { eye, axes: way, lens: [(tall * h) / w, tall] };

  // Near enough a drone has its real size. From further off it is drawn larger, or it would not be seen.
  const size = Math.max(REAL[airframe], orbit.away * 0.045),
    spin = time * 11;
  // One that would be drawn over the chosen drone would only hide it.
  const drones = seeds.map((track) => ({ track, p: at(...(spot(track, time) as Vec3)) })),
    apart = drones.filter(({ track, p }) => track === chosen || Math.hypot(...p.map((v, i) => v - here[i])) > size);
  const crafts: Craft[] = [],
    lines: Line[] = [...still];
  for (const { track, p } of apart) crafts.push({ p, ...lie(track, time, airframe), size: Math.max(REAL[airframe], track === chosen ? size : 0.7 * size), spin: time >= track.n.length - 1 ? 0 : spin });
  for (const track of seeds) {
    if (track === chosen) continue;
    const path = paths.get(track.seed)!.subarray(0, 3 * (Math.floor(time) + 1));
    lines.push({ points: path, color: track.passed ? [0.75, 0.9, 1, 0.3] : [1, 0.36, 0.31, 0.75], wide: 1.1, glows: true });
  }
  const mine = paths.get(chosen!.seed)!,
    sure = smooth(run!.sig3, time / thoughtStep);
  lines.push(
    { points: thought.subarray(0, 3 * (Math.floor(time / thoughtStep) + 1)), color: ESTIMATE, wide: 2.2, glows: true },
    { points: mine.subarray(0, 3 * (Math.floor(time) + 1)), color: TRUTH, wide: 2.6, glows: true },
    { points: line([here, [here[0], here[1], base[2]]]), color: [1, 1, 1, 0.35], wide: 1, dash: 3, glows: true },
    { points: line(Array.from({ length: 49 }, (_, i) => [guess[0] + sure * Math.cos((i * Math.PI) / 24), guess[1] + sure * Math.sin((i * Math.PI) / 24), guess[2]])), color: ESTIMATE, wide: 1.5, glows: true },
  );
  for (const [n, e, r, from, until] of run!.no_fly_zones) {
    const on = time >= from && (until === null || time < until),
      color: Line["color"] = [0.24, 0.86, 0.59, on ? 0.95 : 0.3];
    for (const u of [1, 60, 120]) lines.push({ points: circle(n, e, u, r), color, wide: on ? 2 : 1, glows: true });
  }
  if (ship) for (const u of [0, -DECK]) lines.push({ points: line(hull(ship, time).map(([n, e]) => at(n, e, u))), color: [1, 1, 1, 0.9], wide: 2.2, glows: true });
  if (real.ready) real.draw(view, focus, orbit.away, time);
  if (scenery.width !== Math.round(w * dense) || scenery.height !== Math.round(h * dense)) [scenery.width, scenery.height] = [Math.round(w * dense), Math.round(h * dense)];
  scene.draw(view, lines, crafts, true);
  label(apart, here, guess, w, h, dense);
  tell();
}
function label(drones: { track: Track; p: Vec3 }[], here: Vec3, guess: Vec3, w: number, h: number, dense: number) {
  if (overlay.width !== Math.round(w * dense) || overlay.height !== Math.round(h * dense)) [overlay.width, overlay.height] = [Math.round(w * dense), Math.round(h * dense)];
  const c = overlay.getContext("2d")!;
  c.setTransform(dense, 0, 0, dense, 0, 0);
  c.clearRect(0, 0, w, h);
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.lineJoin = "round";
  const taken: [number, number][] = [];
  /** Write over a place, unless another name stands there. */
  const name = (p: Vec3, text: string, color: string, lift: number, small = false) => {
    const spot = project(p);
    if (!spot) return;
    const [x, y] = [spot[0], spot[1] - lift];
    if (taken.some(([a, b]) => Math.abs(a - x) < (small ? 22 : 60) && Math.abs(b - y) < 15)) return;
    taken.push([x, y]);
    c.font = small ? '500 11px "IBM Plex Mono",monospace' : '600 13px Barlow,"Segoe UI",sans-serif';
    c.lineWidth = 3;
    c.strokeStyle = "#000c";
    c.strokeText(text, x, y);
    c.fillStyle = color;
    c.fillText(text, x, y);
  };
  name(here, `Seed ${chosen!.seed}`, "#fff", 40 + (22 * REAL[tracks!.airframe] * h) / orbit.away / 40);
  const decision = run!.events.find(({ kind }) => kind === "rth" || kind === "emergency");
  if (decision && time >= decision.t) name(at(...(spot(chosen!, decision.t) as Vec3)), decision.kind === "rth" ? "Turned for home" : "Emergency landing", "#ffb9a0", 14);
  const { ship } = tracks!;
  name(at(...((ship ? [...hull(ship, time)[0], 0] : [run!.home[0], run!.home[1], 0]) as Vec3)), ship ? "Ship" : "Home", "#fff", -12);
  for (const [n, e] of run!.no_fly_zones) name(at(n, e, 60), "No-fly zone", "#7ff0bd", 0);
  for (const { track, p } of drones) if (track !== chosen) name(p, String(track.seed), track.passed ? "#cfe9f7" : "#ff9a90", 20, true);
  const mark = project(here),
    from = project(guess);
  if (mark) {
    // The corners of Kestrel's buttons, round the chosen drone.
    const half = 26 + (22 * REAL[tracks!.airframe] * h) / orbit.away / 40;
    c.strokeStyle = "#86d7ff";
    c.lineWidth = 2;
    c.beginPath();
    for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      c.moveTo(mark[0] + sx * half, mark[1] + sy * (half - 9));
      c.lineTo(mark[0] + sx * half, mark[1] + sy * half);
      c.lineTo(mark[0] + sx * (half - 9), mark[1] + sy * half);
    }
    c.stroke();
  }
  if (!from || (mark && Math.hypot(from[0] - mark[0], from[1] - mark[1]) < 8)) return;
  c.strokeStyle = "#ff6b35";
  c.lineWidth = 1.6;
  c.strokeRect(from[0] - 4, from[1] - 4, 8, 8);
}
function tell() {
  const { windows, segments, err } = run!,
    { speed } = lie(chosen!, time, tracks!.airframe),
    leaf = segments.find(([from, until]) => time >= from && time <= until)?.[3];
  write("height", `${(smooth(chosen!.u, time) / 10).toFixed(0)} m`);
  write("speed", `${speed.toFixed(1)} m/s`);
  write("error", `${Math.max(0, smooth(err, time / thoughtStep)).toFixed(1)} m`);
  write("doing", leaf ? leaf.replace(/(?<=[a-z])[A-Z]/g, (letter) => " " + letter.toLowerCase()) : "On the ground");
  const gone = Object.keys(WINDOWS).filter((key) => windows[key]?.some(([from, until]) => time >= from && time < until));
  $("lost").hidden = !gone.length;
  write("gone", gone.map((key) => WINDOWS[key]).join(", "));
}

function listen(host: HTMLElement) {
  const missed = (error: Error) => {
    loading.loaded();
    write("status", error.message);
    $("status").hidden = false;
  };
  host.addEventListener("show-run", ((e: CustomEvent<Run>) => void show(e.detail).catch(missed)) as EventListener);
  host.addEventListener("show-time", ((e: CustomEvent<number>) => void (time = e.detail)) as EventListener);
  // The city takes much graphics memory: another view is on show now.
  host.addEventListener("rest", () => (keys.clear(), real.close()));
  $("follow").addEventListener("click", () => look(true));
  $("whole").addEventListener("click", () => look(false));
  $("top").addEventListener("click", () => $("top").setAttribute("aria-pressed", String((top = !top))));
  model.addEventListener("change", () => void scene.load((wanted = loaded = model.value)).then(() => arrived++).catch(missed));

  const zoom = (by: number) => (orbit.away = clamp(orbit.away * by, 4, 12000));
  const pointers = new Map<number, [number, number]>();
  overlay.addEventListener("pointerdown", (e) => {
    overlay.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
  });
  overlay.addEventListener("pointermove", (e) => {
    const from = pointers.get(e.pointerId);
    if (!from) return;
    const other = [...pointers].find(([id]) => id !== e.pointerId)?.[1];
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    if (other) return void zoom(clamp(Math.hypot(from[0] - other[0], from[1] - other[1]) / Math.max(1, Math.hypot(e.clientX - other[0], e.clientY - other[1])), 0.8, 1.25));
    orbit.yaw += (e.clientX - from[0]) * 0.005;
    orbit.pitch = clamp(orbit.pitch + (e.clientY - from[1]) * 0.005, 0.03, 1.5);
  });
  for (const type of ["pointerup", "pointercancel"] as const) overlay.addEventListener(type, (e) => pointers.delete(e.pointerId));
  overlay.addEventListener("wheel", (e) => (e.preventDefault(), zoom(Math.exp(clamp(e.deltaY, -60, 60) * 0.005))), { passive: false });
  overlay.addEventListener("keydown", (e) => {
    if (/^Arrow/.test(e.code)) e.preventDefault();
    keys.add(e.code);
    if (e.key === "+" || e.key === "=") zoom(1 / 1.3);
    if (e.key === "-") zoom(1.3);
  });
  overlay.addEventListener("keyup", (e) => keys.delete(e.code));
  addEventListener("blur", () => keys.clear());
  host.dispatchEvent(new Event("view-ready"));
}
async function start() {
  const host = window.frameElement as HTMLElement | null;
  if (!host) return location.replace("./#monte-carlo"); // it shows what the results page tells it
  scene = new NavScene(scenery);
  real = new RealPlace(scenery, AREA, () => arrived++);
  area = await Area.read(AREA);
  listen(host);
  requestAnimationFrame(frame);
}
start().catch((error: Error) => loading.failed(error.message));
