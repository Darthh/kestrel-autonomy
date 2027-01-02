// The KestrelBeam page: camera, views, time of day and mesh toggle around the city renderer.
import { Bombs } from "./beam-bombs.ts";
import { readBorders, whose } from "./beam-borders.ts";
import type { Borders } from "./beam-borders.ts";
import { Cockpit } from "./beam-cockpit.ts";
import { assist } from "./beam-kestrel.ts";
import { BeamCamera } from "./beam-effects.ts";
import { CITIES, LANDMARKS, Labels, TOWNS } from "./beam-labels.ts";
import { Chart } from "./beam-map.ts";
import { Missiles } from "./beam-missiles.ts";
import { People } from "./beam-people.ts";
import { COURSES } from "./beam-race.ts";
import { BeamScene, LOADS } from "./beam-scene.ts";
import type { Shot, View } from "./beam-scene.ts";
import { Tankers } from "./beam-tankers.ts";
import type { How, Ship } from "./beam-tankers.ts";
import { drawCompass, wheeled } from "./compass.ts";
import * as loading from "./loading.ts";
import { LARGE } from "./beam-large.ts";
import type { Large } from "./beam-large.ts";

/** The areas, by their folders, and a few views of each. The first view opens. The tags on the map lead everywhere else. */
const AREAS: Record<string, { name: string; views: Record<string, View> }> = {
  "san-diego": { name: "San Diego", views: {
    Downtown: { target: [9078, -9059, 40], yaw: 0.72, pitch: 0.36, distance: 2300 },
    "USS Midway": { target: [8090, -9163, 24], yaw: 0.75, pitch: 0.32, distance: 440 },
    "Petco Park": { target: [9793, -9870, 20], yaw: 0.35, pitch: 0.46, distance: 480 },
    "San Diego Airport": { target: [5900, -7080, 10], yaw: 0.3, pitch: 0.42, distance: 620 },
    "Naval Base": { target: [12500, -13000, 5], yaw: 0.9, pitch: 0.36, distance: 760 },
    "North Island": { target: [6800, -9960, 12], yaw: 2.4, pitch: 0.3, distance: 330 },
    "Coronado Bridge": { target: [9981, -11448, 40], yaw: -0.62, pitch: 0.24, distance: 1900 },
    "Balboa Park": { target: [10336, -7198, 100], yaw: 0.5, pitch: 0.34, distance: 520 },
    "Mission Bay": { target: [3957, -2565, 10], yaw: 0.35, pitch: 0.36, distance: 2900 },
  } },
  "north-county": { name: "North County", views: {
    Oceanside: { target: [-11335, 1419, 20], yaw: 0.8, pitch: 0.32, distance: 2300 },
    "Oceanside Pier": { target: [-11665, 999, 10], yaw: 0.7, pitch: 0.24, distance: 700 },
    "Oceanside Harbor": { target: [-12233, 2570, 5], yaw: 0.6, pitch: 0.34, distance: 1200 },
    "Mission San Luis Rey": { target: [-5402, 5353, 35], yaw: 0.05, pitch: 0.3, distance: 260 },
    "Camp Pendleton": { target: [-8330, 12960, 25], yaw: 0.55, pitch: 0.32, distance: 420 },
    Legoland: { target: [-4650, -6430, 55], yaw: 0.2, pitch: 0.4, distance: 260 },
    "San Onofre": { target: [-27300, 20530, 25], yaw: 0.75, pitch: 0.28, distance: 700 },
    Carlsbad: { target: [-7900, -2700, 20], yaw: 0.8, pitch: 0.34, distance: 2300 },
    Encinitas: { target: [-3000, -15300, 25], yaw: 0.9, pitch: 0.34, distance: 2000 },
    "San Marcos": { target: [9300, -5700, 180], yaw: 0.5, pitch: 0.34, distance: 1900 },
    Escondido: { target: [16700, -6900, 200], yaw: 0.6, pitch: 0.36, distance: 2100 },
  } },
  florida: { name: "Florida Sim", views: {
    "Homestead Base": { target: [113750, 134700, 5], yaw: 0.6, pitch: 0.34, distance: 1500 },
    "Downtown Miami": { target: [133900, 166000, 60], yaw: 0.8, pitch: 0.3, distance: 2600 },
    "Turkey Point": { target: [119980, 128850, 25], yaw: 0.9, pitch: 0.3, distance: 900 },
    "Key Largo": { target: [108609, 90258, 5], yaw: 0.6, pitch: 0.34, distance: 3200 },
    "Key West": { target: [-28100, 31000, 10], yaw: 0.8, pitch: 0.34, distance: 1900 },
    "Havana Harbor": { target: [-85493, -124530, 25], yaw: 2.6, pitch: 0.28, distance: 1500 },
    "Casablanca Shipyard": { target: [-83018, -125060, 5], yaw: 2.6, pitch: 0.4, distance: 620 },
    Varadero: { target: [28391, -123707, 5], yaw: 0.9, pitch: 0.34, distance: 2600 },
  } },
  hormuz: { name: "Hormuz Sim", views: {
    "Dubai Airport": { target: [-57928, -86009, 10], yaw: 4.13, pitch: 0.24, distance: 2700 },
    "Burj Khalifa": { target: [-67110, -92092, 260], yaw: 0.9, pitch: 0.16, distance: 1900 },
    "Burj Al Arab": { target: [-76096, -98238, 110], yaw: 2.5, pitch: 0.2, distance: 900 },
    "Palm Jumeirah": { target: [-81189, -100400, 10], yaw: 5.5, pitch: 0.52, distance: 6200 },
    "Dubai Marina": { target: [-80700, -104618, 90], yaw: 0.75, pitch: 0.2, distance: 2600 },
    "Dubai Frame": { target: [-64448, -87868, 60], yaw: 3.5, pitch: 0.2, distance: 900 },
    "Dubai Creek": { target: [-64470, -84650, 10], yaw: 2.5, pitch: 0.34, distance: 1900 },
    "The World": { target: [-78097, -89287, 5], yaw: 2.4, pitch: 0.55, distance: 9000 },
    "Jebel Ali Port": { target: [-89334, -112483, 15], yaw: 0.9, pitch: 0.34, distance: 3200 },
    "Sharjah": { target: [-55875, -76878, 20], yaw: 0.9, pitch: 0.32, distance: 2600 },
    "Jebel Jais": { target: [20033, -9180, 1250], yaw: 0.6, pitch: 0.3, distance: 9000 },
    "Khasab": { target: [30885, 18539, 20], yaw: 2.4, pitch: 0.3, distance: 4200 },
    "Musandam Fjords": { target: [45968, 21132, 60], yaw: 0.4, pitch: 0.34, distance: 9000 },
    "Fujairah": { target: [42337, -96500, 15], yaw: 0.1, pitch: 0.3, distance: 4200 },
    "Shipping Lanes": { target: [55515, 55073, 20], yaw: 2.55, pitch: 0.2, distance: 900 },
    "Hormuz Island": { target: [51581, 116500, 40], yaw: 0.1, pitch: 0.4, distance: 5200 },
    "Bandar Abbas": { target: [33197, 127000, 20], yaw: 0.0, pitch: 0.3, distance: 3600 },
  } },
};
const asked = new URLSearchParams(location.search).get("area") ?? "";
const AREA = Object.hasOwn(AREAS, asked) ? asked : "san-diego";
const PLACES = AREAS[AREA].views;
/** Florida Sim and Hormuz Sim are simulators of their own by name, on the same page. */
const BIG = LARGE[AREA] as Large | undefined;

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
  people: People,
  /** Over Florida Sim some jets carry them, and over Hormuz Sim all aircraft. */
  bombs: Bombs | undefined,
  /** The oil tankers of Hormuz Sim, and what flies at them. */
  tankers: Tankers | undefined,
  missiles: Missiles | undefined,
  /** Dollars for a barrel, as the server says, or as it has gone up here where there is none. */
  price = 90,
  /** The map in the corner, and the large one. */
  mini: Chart,
  chart: Chart,
  /** Where the one that the camera goes with was a frame ago. */
  leader: View["target"] | null = null,
  shown: Shot | undefined,
  wire = 0,
  frame = 0,
  last = 0,
  /** Shares of the city that were loaded when the labels were last measured. */
  known = 0;

function fail(error: unknown) {
  cockpit?.sound.stop();
  cancelAnimationFrame(frame);
  frame = -1;
  loading.failed(error instanceof Error ? error.message : String(error));
}

/** What lies over the picture, where no label goes. */
const over = [$("where").parentElement!, $("people"), $("guide"), $("instruments"), $("mini"), $("compass"), $("oil")];
// Draw only while something changes, so a still view costs nothing.
function redraw() {
  if (!frame && scene) frame = requestAnimationFrame(tick);
}
function tick(now: number) {
  frame = 0;
  // Another tab of the station is open: a flight waits too. resize() goes on when this one is back.
  if ((window.frameElement as HTMLElement | null)?.hidden) return void (last = 0);
  const dt = last ? Math.min(0.05, (now - last) / 1000) : 0.016;
  const k = still.matches ? 1 : 1 - Math.exp(-dt * 7);
  let moving = 0;
  const ease = (from: number, to: number, scale: number) => {
    const next = Math.abs(to - from) < scale * 1e-4 ? to : from + (to - from) * k;
    if (next !== to) moving++;
    return next;
  };
  const flying = !!cockpit.flight;
  const busy = $("traffic").getAttribute("aria-pressed") === "true";
  people.move(now, dt, busy);
  const led = flying ? undefined : people.followed?.flight?.p;
  if (led) {
    const from = leader ?? led;
    view.target = view.target.map((v, i) => v + led[i] - from[i]) as View["target"];
    goal.target = [...led];
  }
  leader = led ? [...led] : null;
  view.target = view.target.map((v, i) => ease(v, goal.target[i], view.distance)) as View["target"];
  view.yaw = ease(view.yaw, goal.yaw, 1);
  view.pitch = ease(view.pitch, goal.pitch, 1);
  view.distance = ease(view.distance, goal.distance, view.distance);
  wire = ease(wire, Number($("mesh").getAttribute("aria-pressed") === "true"), 1);
  // Never let the eye sink into a hill.
  const eye = scene.camera(view).eye;
  const floor = scene.height(eye[0], eye[1]) + 4;
  const shot = flying
    ? cockpit.frame(dt, canvas.width / canvas.height)
    : scene.shot(eye[2] < floor ? { ...view, target: [view.target[0], view.target[1], view.target[2] + floor - eye[2]] } : view);
  // From higher up nothing on the streets can be made out.
  const traffic = busy && shot.eye[2] < 2600;
  if (traffic && last) scene.clock! += dt;
  if (!still.matches && (traffic || flying)) scene.waveTime += dt;
  shown = shot;
  tankers?.move(now);
  if (missiles?.step(dt * (flying ? cockpit.haste : 1), cockpit.flight)) cockpit.say("New missiles on the rails", 4);
  if (bombs) {
    if (bombs.step(dt * (flying ? cockpit.haste : 1), now, cockpit.flight)) cockpit.say("New bombs on the racks", 4);
    bombs.prepare(shot);
  }
  const near = people.show(shot, canvas.clientWidth, canvas.clientHeight);
  if (camera) {
    try {
      camera.draw(shot, flying && !still.matches ? dt : 0, (frame) => scene!.draw(shot, wire, undefined, undefined, true, frame));
    } catch (error) {
      console.warn("Drawing without camera effects", error);
      camera = undefined;
    }
  }
  if (!camera) scene.draw(shot, wire);
  if (cockpit.flight) cockpit.sound.update(cockpit.flight, scene, shot.right, traffic);
  scene.stream(shot, redraw);
  if (known !== (known = scene.shares.length)) labels.measure();
  labels.show(shot, canvas.clientWidth, canvas.clientHeight, over.map((e) => [e.offsetLeft, e.offsetTop, e.offsetLeft + e.offsetWidth, e.offsetTop + e.offsetHeight]));
  people.report(cockpit.flight?.crashed ? null : cockpit.flight, now);
  last = moving || traffic || flying || near || led || bombs?.busy || missiles?.busy || tankers?.busy ? now : 0;
  // Ten times a second is enough for the maps, and the last picture always counts.
  if (!last || now - mapped > 90) here(shot, now);
  bearings(shot);
  if (last) redraw();
}
/** Names go on moving over a view that is not drawn again, as far off or from high up. */
function idle() {
  if (frame || !shown || document.hidden) return;
  people.move(performance.now(), 0.1, $("traffic").getAttribute("aria-pressed") === "true");
  bombs?.step(0, performance.now(), null);
  tankers?.move(performance.now());
  if (people.show(shown, canvas.clientWidth, canvas.clientHeight) || bombs?.busy || tankers?.busy) redraw();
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
/** Metres from the middle of the area to its east and north edges. */
const half = () => scene.area.meta.size.map((v) => v / 2) as [number, number];
function move(right: number, ahead: number) {
  people.followed = null;
  const [s, c] = [Math.sin(goal.yaw), Math.cos(goal.yaw)];
  const [east, north] = half();
  goal.target[0] = clamp(goal.target[0] + c * right + s * ahead, -east, east);
  goal.target[1] = clamp(goal.target[1] - s * right + c * ahead, -north, north);
  goal.target[2] = scene.height(goal.target[0], goal.target[1]) + 15;
  redraw();
}
function zoom(factor: number) {
  goal.distance = clamp(goal.distance * factor, 45, Math.max(65000, 1.25 * Math.max(...scene.area.meta.size)));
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

/** Metres east and north of the middle for a place on the map, or null if it lies outside the area. */
function spot(lat: number, lon: number): [number, number] | null {
  const here = scene.area.place(lat, lon);
  return scene.area.has(...here) ? here : null;
}
function visit(place: View) {
  if (cockpit.flight) return;
  people.followed = null;
  Object.assign(goal, copy(place));
  // Turn the short way round.
  goal.yaw += Math.round((view.yaw - goal.yaw) / (2 * Math.PI)) * 2 * Math.PI;
  redraw();
}

/** A view of the lanes, moved to the tanker that is nearest to it now. */
function abeam(place: View): View {
  const away = ({ p }: Ship) => Math.hypot(p[0] - place.target[0], p[1] - place.target[1]),
    near = tankers?.ships.filter(({ sails }) => sails).sort((a, b) => away(a) - away(b))[0];
  return near ? { ...place, target: [near.p[0], near.p[1], 20], yaw: near.yaw + 2.2 } : place;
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

let borders: Promise<Borders | null> | undefined;
/** Put the borders on the large map, or take them away. They come with the map's first use. */
async function claim(on = $("borders").getAttribute("aria-pressed") === "true") {
  $("borders").setAttribute("aria-pressed", String(on));
  borders ??= readBorders(scene.area.path).catch((error) => (console.warn(error), (borders = undefined), null));
  const known = await borders;
  chart.borders = $("borders").getAttribute("aria-pressed") === "true" ? known : null;
  $("waters").hidden = !known;
  mapped = 0;
  redraw();
}

/** When the maps were last drawn. */
let mapped = 0;
/** One's own place on the maps: the aircraft, or else what the camera looks at. */
function self() {
  const { flight } = cockpit,
    [x, y] = flight?.p ?? view.target;
  return { x, y, heading: (flight ?? view).yaw };
}
function here({ forward, lens }: Shot, now: number) {
  const me = { ...self(), yaw: Math.atan2(forward[0], forward[1]), half: Math.atan(1 / lens[0]) };
  mapped = now;
  mini.centre(me.x, me.y);
  mini.draw(me);
  chart.draw(me);
  if (chart.borders && !$("map").hidden) {
    const at = whose(chart.borders, me.x, me.y, scene.wet(me.x, me.y))?.text ?? "";
    if ($("whose").textContent !== at) $("whose").textContent = at;
  } else $("whose").textContent = "";
}
/** The compass, for where the picture looks. */
function bearings({ forward }: Shot) {
  const compass = $<HTMLCanvasElement>("compass"),
    dense = Math.min(2, devicePixelRatio),
    wide = compass.clientWidth,
    ctx = compass.getContext("2d")!;
  [compass.width, compass.height] = [Math.round(wide * dense), Math.round(compass.clientHeight * dense)]; // which also clears it
  ctx.scale(dense, dense);
  drawCompass(ctx, wide / 2, 0, wide, Math.atan2(forward[0], forward[1]), cockpit.flight?.yaw);
}
/** Open or close the large map, on M. A flight goes on below it. */
function unfold(open = $("map").hidden) {
  $("map").hidden = !open;
  if (open && BIG) {
    chart.centre(self().x, self().y); // it is higher than the map can show at once
    void claim();
  }
  $("mini").hidden = open;
  for (const button of document.querySelectorAll("[data-map][aria-pressed]")) button.setAttribute("aria-pressed", String(open));
  mapped = 0;
  redraw();
}
/** The wheel and the two buttons over a map zoom it. */
function zoomable(map: Chart, by: (factor: number, e?: WheelEvent) => void) {
  const box = map.canvas.closest("section")!,
    apply = (factor: number, e?: WheelEvent) => {
      by(factor, e);
      mapped = 0;
      redraw();
    };
  map.canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    apply(wheeled(e), e);
  }, { passive: false });
  for (const button of box.querySelectorAll<HTMLButtonElement>("[data-zoom]")) button.onclick = () => apply(Number(button.dataset.zoom));
}
function charted() {
  const { area } = scene,
    towns = [CITIES, TOWNS].flatMap((list) => list.flatMap(({ name, at }) => {
      const place = spot(...at);
      return place ? [{ name, x: place[0], y: place[1], small: list === TOWNS }] : [];
    }));
  mini = new Chart($<HTMLCanvasElement>("mini-map"), area, towns, BIG ? 24000 : 8000, redraw);
  chart = new Chart($<HTMLCanvasElement>("chart"), area, towns, area.meta.size[0], redraw);
  if (tankers) for (const map of [mini, chart]) map.ships = () => tankers!.ships.map(({ id, p, yaw }) => ({ p, yaw, aimed: id === missiles?.target }));
  zoomable(mini, (factor) => mini.zoom(factor));
  // The wheel zooms about the pointer, the buttons and keys about oneself.
  zoomable(chart, (factor, e) => (e ? chart.zoom(factor, e.offsetX / chart.canvas.clientWidth - 0.5, (e.offsetY - chart.canvas.clientHeight / 2) / chart.canvas.clientWidth) : chart.zoomTo(factor, self())));
  chart.canvas.onpointerdown = (e) => chart.canvas.setPointerCapture(e.pointerId);
  chart.canvas.onpointermove = (e) => {
    if (!chart.canvas.hasPointerCapture(e.pointerId)) return;
    const metre = chart.view.size / chart.canvas.clientWidth;
    chart.centre(chart.view.x - e.movementX * metre, chart.view.y + e.movementY * metre);
    mapped = 0;
    redraw();
  };
  for (const button of document.querySelectorAll<HTMLButtonElement>("[data-map]")) button.onclick = () => unfold();
  $("borders").onclick = () => void claim($("borders").getAttribute("aria-pressed") !== "true");
  // Before the cockpit hears it, where Escape leaves the flight.
  addEventListener("keydown", (e) => {
    const key = e.key.toLowerCase(),
      open = !$("map").hidden;
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || $<HTMLDialogElement>("hangar").open || (e.target as HTMLElement).matches("input, select")) return;
    const zoom = open && { "+": "in", "=": "in", "-": "out" }[key];
    if (key !== "m" && !zoom && !(key === "escape" && open)) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (zoom) $("map").querySelector<HTMLButtonElement>(`[aria-label="Zoom ${zoom}"]`)!.click();
    else unfold(!open);
  }, true);
}

const STRIKES: Record<How, string> = { missile: "a missile strike on", bomb: "a bomb strike on", drone: "a drone strike on", jet: "a jet crashed into" };
/** Say on the screen what oil costs, and why it went up. */
function trade(now: number, how?: How, by = "") {
  $("oil").hidden = false;
  $("oil").querySelector("b")!.textContent = `$${now}`;
  if (how) {
    const box = $("bulletin"),
      [what, why] = [...box.children];
    what.textContent = `Oil prices: $${price} → $${now} (+$${now - price})`;
    why.textContent = `Oil prices have gone up after ${STRIKES[how]} an oil tanker in the Strait of Hormuz${by && `, by ${by}`}.`;
    box.hidden = true;
    void box.offsetWidth; // it slides in again for each tanker
    box.hidden = false;
    clearTimeout(told);
    told = window.setTimeout(() => (box.hidden = true), 9000);
  }
  price = now;
}
let told = 0;
/** What happens to the tankers of Hormuz Sim, here and on the server. */
function supply(ships: Tankers) {
  document.body.classList.add("tankered");
  const strike = (ship: Ship, how: How) => {
    if (!ships.sink(ship.id, performance.now())) return;
    redraw();
    if (!people.sink(ship.id, how)) trade(price + 2, how);
  };
  bombs!.fleet = cockpit.fleet = ships;
  bombs!.sunk = (ship) => strike(ship, "bomb");
  cockpit.sunk = strike;
  missiles = cockpit.missiles = new Missiles(scene, ships, (ship) => strike(ship, "missile"), (at) => {
    bombs!.hit(at, performance.now());
    people.strike(at);
  });
  people.sunk = (id, how, now, by) => {
    ships.sink(id, performance.now()); // one's own has gone off already
    trade(now, how, by);
    redraw();
  };
  people.oil = (now, sunk) => {
    for (const [id, ago] of sunk) ships.sink(id, performance.now() - ago);
    trade(now);
    redraw();
  };
  trade(price);
}

/** The hangar's aircraft fly over the detailed cities. The map's own camera waits meanwhile. */
function fleet() {
  if (BIG?.tankers) tankers = new Tankers(scene, (metres) => cockpit.sound.blast(metres));
  const world = { half: half(), ground: (x: number, y: number) => scene.height(x, y), parts: (x: number, y: number) => (tankers ? [...scene.over(x, y), ...tankers.over(x, y)] : scene.over(x, y)), water: (x: number, y: number) => scene.wet(x, y) };
  const begin = (hovers: boolean) => {
    const { at, heading } = BIG?.spawn ?? {};
    return at && !hovers ? { place: scene.area.place(...at), yaw: (heading! * Math.PI) / 180 } : { place: [goal.target[0], goal.target[1]] as [number, number], yaw: goal.yaw };
  };
  cockpit = new Cockpit(scene, world, COURSES[AREA], begin, () => {
    const { flight } = cockpit;
    const flying = !$("flight").hidden;
    $("controls").hidden = flying;
    document.body.classList.toggle("flying", flying);
    document.body.classList.toggle("winged", !!flight && !flight.hovers);
    document.body.classList.toggle("racing", flying && !!cockpit.course); // names would hide the rings
    if (!flying && flight) {
      const [x, y, z] = flight.p;
      Object.assign(goal, { target: [x, y, z], yaw: flight.yaw, pitch: 0.35, distance: 500 });
      Object.assign(view, copy(goal));
    }
    canvas.focus();
    redraw();
  });
  $("fly").onclick = () => cockpit.choose(false);
  $("compete").onclick = () => cockpit.choose(true);
  const landmark = (name: string) => spot(...LANDMARKS.find((l) => l.name === name)!.at);
  people = new People(scene, world, AREA, landmark, (p, distance) => visit({ target: p, yaw: goal.yaw, pitch: 0.3, distance }));
  cockpit.others = () => [...people.pilots.values()].flatMap((pilot) => pilot.flight ?? []);
  if (BIG?.bombs) {
    const falls = (bombs = cockpit.bombs = new Bombs(scene, world, (at) => people.strike(at), (metres) => cockpit.sound.boom(metres)));
    people.struck = (at, ago) => {
      falls.hit(at, performance.now() - ago);
      redraw();
    };
  }
  if (tankers) supply(tankers);
  assist(scene, world, cockpit, () => [view.target[0], view.target[1]]);
  const inside = window !== top;
  for (const signIn of [$<HTMLAnchorElement>("sign-in"), $<HTMLAnchorElement>("enlist-link")]) {
    signIn.href = "../sign-in.html?next=" + encodeURIComponent(inside ? "live/#" + (BIG?.tab ?? "kestrelbeam") : "live/beam.html" + location.search);
    if (inside) signIn.target = "_top";
  }
  setInterval(idle, 100);
}

function listen() {
  const held = new Map<number, [number, number]>();
  /** Where and when the last press began: one that goes nowhere is a click. */
  let press = [0, 0, 0];
  canvas.addEventListener("pointerup", (e) => {
    if (e.button || held.size > 1 || e.timeStamp - press[2] > 400 || Math.hypot(e.clientX - press[0], e.clientY - press[1]) > 7) return;
    const box = canvas.getBoundingClientRect();
    cockpit.point((e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height);
  });
  canvas.addEventListener("pointerdown", (e) => {
    press = [e.clientX, e.clientY, e.timeStamp];
    canvas.setPointerCapture(e.pointerId);
    held.set(e.pointerId, [e.clientX, e.clientY]);
  });
  canvas.addEventListener("pointermove", (e) => {
    const was = held.get(e.pointerId);
    if (!was) return;
    const [dx, dy] = [e.clientX - was[0], e.clientY - was[1]];
    if (cockpit.chase) {
      // In flight a drag looks round the aircraft, or round its cockpit.
      cockpit.chase.held = true;
      cockpit.chase.drag(dx, dy);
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
  for (const type of ["pointerup", "pointercancel"] as const) canvas.addEventListener(type, (e) => {
    held.delete(e.pointerId);
    if (cockpit.chase && !held.size) cockpit.chase.held = false;
  });
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());
  // The names lie over the map, and scrolling on one zooms too.
  for (const layer of [canvas, $("labels"), $("pilots")])
    layer.addEventListener("wheel", (e) => {
      e.preventDefault();
      const factor = Math.exp(clamp(e.deltaY * (e.deltaMode ? 30 : 1), -240, 240) * 0.0012);
      if (cockpit.chase) cockpit.chase.zoom(factor);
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
    button.onclick = () => visit(name === "Shipping Lanes" ? abeam(place) : place);
    $("places").append(button);
  }
  // On a small screen the instructions wait until they are asked for.
  const roomy = matchMedia("(min-width:701px) and (min-height:561px)");
  for (const id of ["guide", "people"]) {
    const panel = $<HTMLDetailsElement>(id);
    panel.open = roomy.matches;
    roomy.addEventListener("change", () => {
      if (!roomy.matches) panel.open = false;
    });
  }
  $("guide").hidden = false;
  $("where").textContent = `${BIG?.reach ?? AREAS[AREA].name}, ${scene.area.meta.size.map((v) => v / 1000).join(" × ")} km`;
  // The other area opens in a fresh page, which frees this one's graphics memory.
  for (const [key, { name }] of Object.entries(AREAS)) $("area").append(new Option(name, key, false, key === AREA));
  $("area").onchange = () => location.replace("?area=" + $<HTMLSelectElement>("area").value);
  hour.addEventListener("input", setHour);
  if (still.matches) $("traffic").setAttribute("aria-pressed", "false");
  for (const id of ["mesh", "traffic", "landmark", "company"])
    $(id).onclick = () => {
      const on = $(id).getAttribute("aria-pressed") !== "true";
      $(id).setAttribute("aria-pressed", String(on));
      for (const { label, kind } of labels.marks) if (kind === id || (kind === "town" && id === "landmark")) label.hidden = !on;
      redraw();
    };
  new ResizeObserver(resize).observe(canvas);
  // The K stands beside the list of pilots, however wide the names make it.
  new ResizeObserver(() => $("people").parentElement!.style.setProperty("--people", `${$("people").offsetWidth ? $("people").offsetWidth + 8 : 0}px`)).observe($("people"));
}

/** Seconds after which people are let in whatever is still missing. */
const PATIENCE = 20;
/** Keep the loading screen up until nearly all that the first view shows is there. */
function arrive() {
  let most = 1;
  const look = setInterval(() => {
    const { waiting } = scene;
    most = Math.max(most, waiting);
    if (waiting >= 0) loading.progress(0.5 + 0.5 * (1 - waiting / most), "Loading streets, houses and photos");
    if (waiting >= 0 && waiting < 0.1 * most) enter();
  }, 150);
  const enter = () => (clearInterval(look), clearTimeout(late), loading.loaded());
  const late = setTimeout(enter, PATIENCE * 1000);
  loading.offer(enter);
}

loading.name(
  BIG?.name ?? "KestrelBeam",
  `assets/beam/${AREA}/whole-small.webp`
);
if (BIG) {
  document.title = BIG.title;
  document.querySelector("h1")!.textContent = BIG.name;
  $("sources-" + AREA).hidden = false;
  $("sources-usgs").hidden = AREA === "hormuz";
}
try {
  const made = new BeamScene(canvas);
  await made.load(AREA, true, loading.counter(LOADS, 0.05, 0.5));
  scene = made;
  try {
    camera = new BeamCamera(scene);
  } catch (error) {
    console.warn("Drawing without camera effects", error);
  }
  scene.lighting(redraw).catch((error) => console.warn("Using basic lighting or terrain", error));
  names();
  fleet();
  charted();
  listen();
  setHour();
  $("controls").hidden = false;
  resize();
  arrive();
  status.classList.add("corner");
  status.hidden = false;
  status.textContent = "Loading landmarks and traffic";
  // The city still works without them: what is coarser fills in.
  scene
    .fill(redraw)
    .then(() => {
      status.hidden = true;
      bombs?.load().catch((error) => console.warn("Flying without bombs", error));
      Promise.all([tankers?.load(), missiles?.load()]).then(redraw, (error) => console.warn("No tankers", error));
    })
    .catch(() => (status.textContent = "Some of the city did not load. Reload the page to try again."));
} catch (error) {
  fail(error);
}
