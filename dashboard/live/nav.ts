// The page of KestrelNav. The flight, the camera's pictures and the comparisons come from two workers (nav-worker.ts); this shows them.
import { Area } from "./beam-area.ts";
import type { Vec3 } from "./beam-model.ts";
import { picture } from "./beam-scene.ts";
import { drawCompass } from "./compass.ts";
import { changes } from "./motion.ts";
import { assist } from "./nav-kestrel.ts";
import { AIDS, AREA, GROUND, HOME, ROUTE, missed } from "./nav-model.ts";
import type { Aid, Ask, Found, Moment, Switch, Tell } from "./nav-model.ts";
import { ESTIMATE, NavScene, TRUTH } from "./nav-scene.ts";
import type { Line } from "./nav-scene.ts";
import { axes } from "./vbat-scene.ts";
import type { Axes } from "./vbat-scene.ts";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const overlay = $<HTMLCanvasElement>("overlay"),
  scenery = $<HTMLCanvasElement>("scene");
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const write = (id: string, text: string) => $(id).textContent !== text && ($(id).textContent = text);
const RATES = [1, 5, 20];
const MONO = '"IBM Plex Mono",monospace';
/** Half of the angle that the downward camera sees, as a tangent: 60 degrees across. */
const LENS = Math.tan(Math.PI / 6);
/** The flights of the chart in their colors: this one, and those with something switched off. */
const RUNS: { name: string; tone: string; off: Switch[] }[] = [
  { name: "This flight", tone: "#d08328", off: [] },
  { name: "No photo matching", tone: "#3f8fe0", off: ["map"] },
  { name: "No terrain matching", tone: "#1f9e78", off: ["terrain"] },
  { name: "Neither", tone: "#b56bd6", off: ["map", "terrain"] },
  { name: "Altimeter jammed, no check", tone: "#e05252", off: ["spoof", "check"] },
];

let area: Area, scene: NavScene, flight: Worker, eyes: Worker;
let datum = 0,
  classes: string[] = [];
const ask = (worker: Worker, what: Ask) => worker.postMessage(what);
/** The last two moments, and when they came: the picture runs smoothly from one to the other. */
let before: Moment | null = null,
  now: Moment | null = null,
  came = 0,
  gap = 50;
let rate = 5,
  paused = false,
  seed = 1,
  top = false,
  spin = 0;
/** How the picture looks at the drone: from which side, how steeply, and from how far. */
const orbit = { yaw: 0.7, pitch: 0.55, away: 720 };
const trails: Record<"truth" | "estimate", number[]> = { truth: [], estimate: [] };
let errors: [t: number, missed: number][] = [];
const runs = new Map<string, { missed: number[]; over: boolean }>();
let found: (Found & { at: number })[] = [];
/** ms for which the mark of a new find is larger. */
const FRESH = 1200;
/** The camera's last picture, and whether the next one is on its way. */
let snap: Extract<Tell, { tell: "picture" }> | null = null,
  looking = false;
let echoes: { profile: Float32Array; echoes: Moment["radar"]["echoes"] }[] = [];
let goal: { x: number; y: number } | null = null;
let view: { eye: Vec3; axes: Axes; lens: [number, number] } = { eye: [0, 0, 0], axes: axes(0), lens: [1, 1] };

const place = ([north, east, up]: Moment["truth"]): Vec3 => [east + HOME.x, north + HOME.y, up + datum];
const mix = (a: number, b: number, share: number) => a + (b - a) * share;
const turned = (a: number, b: number, share: number) => a + Math.atan2(Math.sin(b - a), Math.cos(b - a)) * share;
const live = () => document.body.classList.contains("live");

let quiet = 0;
/** Say something for a few seconds. */
function say(text: string) {
  write("advice", text);
  $("advice").hidden = false;
  quiet = performance.now() + 5000;
}
/** What the messages of the flight mean, for those worth saying. */
const NEWS: Record<string, (detail: string) => string> = {
  takeoff_complete: () => "Airborne. No GPS since the ground.",
  waypoint: (detail) => ROUTE[parseInt(detail) - 1]?.[3] ?? "",
  obstacle_mapped: () => "The lidar sees something that is not on the map",
  altimeter_spoofed: () => "False echo found. The altimeter leaves it out.",
  altimeter_clear: () => "The altimeter has only the ground again",
  no_route: () => "No way there past what the lidar has found",
  rth: (detail) =>
    detail.startsWith("nav_degraded") ? "It no longer knows well enough where it is, and turns back" : detail.startsWith("battery") ? "Its battery is low, and it turns back" : "It was stuck beside a building, and turns back",
  gps_restored: () => "GPS is back",
};

function hear({ data }: MessageEvent<Tell>) {
  if (data.tell === "error") {
    write("status", data.message);
    $("status").hidden = false;
  } else if (data.tell === "refused") {
    goal = null;
    say("It cannot go there now");
  } else if (data.tell === "run") {
    runs.set(data.name, data);
    showRuns();
  } else if (data.tell === "picture") {
    snap?.image.close();
    [snap, looking] = [data, false];
    remember(data.found);
    drawPicture();
  } else if (data.tell === "moment") take(data);
}
function take({ moment, profile, blocks }: Extract<Tell, { tell: "moment" }>) {
  const at = performance.now();
  if (now && moment.t < now.t) forget(); // the last word of the flight before came after the new one was asked for
  gap = clamp(at - came, 30, 250);
  [before, now, came] = [now ?? moment, moment, at];
  if (blocks) scene.build(blocks);
  if (moment.t > (errors.at(-1)?.[0] ?? -1) + 0.4) {
    errors.push([moment.t, missed(moment)]);
    trails.truth.push(...place(moment.truth));
    trails.estimate.push(...place(moment.estimate));
    echoes.push({ profile, echoes: moment.radar.echoes });
    if (echoes.length > 150) echoes.shift();
    const [x, y] = place(moment.truth);
    scene.see(x, y, 2 * LENS * moment.height);
    drawRadar();
    if (runs.size && errors.length % 8 === 0) showRuns(); // which draws the chart too
    else drawChart();
  }
  for (const [, kind, detail] of moment.events) {
    const text = NEWS[kind]?.(detail);
    if (text) say(text);
  }
  if (moment.over && !$("controls").hidden) finish(moment);
}
/** Keep what the camera has found, each aircraft once. */
function remember(list: Found[]) {
  for (const one of list) {
    const same = found.find((f) => Math.hypot(f.x - one.x, f.y - one.y) < 9);
    if (!same) found.push({ ...one, at: performance.now() });
    else if (one.score > same.score) Object.assign(same, one);
  }
  const counts = classes.map((name, kind) => [name, found.filter((f) => f.kind === kind).length] as const).filter(([, n]) => n);
  write("finds", found.length ? `${found.length} aircraft found: ${counts.map(([name, n]) => `${n} ${name}${n > 1 ? "s" : ""}`).join(", ")}.` : "No aircraft found yet.");
}

function launch() {
  for (const id of ["eye", "radar", "error", "controls"]) $(id).hidden = false;
  $("brief").hidden = true;
  document.body.classList.add("live");
  restart();
  overlay.focus();
}
/** Keep nothing of the flight before. */
function forget() {
  [before, now, snap, goal, looking] = [null, null, null, null, false];
  [errors, echoes, found] = [[], [], []];
  trails.truth = [];
  trails.estimate = [];
  scene.forget();
  remember([]);
}
function restart() {
  forget();
  paused = false;
  runs.clear();
  for (const helper of helpers) helper.terminate();
  helpers.clear();
  $("runs").hidden = true;
  $<HTMLButtonElement>("compare").disabled = false;
  write("compare", "Compare without each aid");
  $("again").classList.remove("go");
  ask(flight, { do: "start", seed: seed++ });
  setRate(rate);
}
function setRate(next: number) {
  rate = next;
  ask(flight, { do: "rate", rate: paused ? 0 : rate });
  for (const button of $("rates").querySelectorAll<HTMLElement>("[data-rate]")) button.setAttribute("aria-pressed", String(Number(button.dataset.rate) === rate));
  $("pause").setAttribute("aria-pressed", String(paused));
}
function pause(stop = !paused) {
  paused = stop;
  setRate(rate);
}
const flip = (name: Switch) => now && ask(flight, { do: "use", name, on: !(name in AIDS ? now[name as Aid].on : now[name as "spoof" | "check"]) });
function finish(end: Moment) {
  const [x, y] = place(end.truth),
    [tx, ty] = ROUTE.at(-1)!,
    worst = Math.max(...errors.map(([, e]) => e));
  say(
    end.outcome === "completed"
      ? `Landed ${Math.hypot(x - tx, y - ty).toFixed(1)} m from its mark. It was never more than ${worst.toFixed(1)} m off.`
      : `The flight ended ${missed(end).toFixed(0)} m from where the drone thought it was.`,
  );
  quiet = Infinity;
  $("again").classList.add("go");
}
/** The workers that fly the comparisons. */
const helpers = new Set<Worker>();
/** Fly the same route with each thing switched off, as many at a time as the processor has room for. */
async function compare() {
  $<HTMLButtonElement>("compare").disabled = true;
  write("compare", "Flying four more");
  const waiting = RUNS.slice(1),
    mine = seed;
  const lane = async () => {
    for (let run = waiting.shift(); run; run = waiting.shift()) {
      const helper = await worker(false);
      if (mine !== seed) return helper.terminate(); // a new flight has begun
      helpers.add(helper);
      const { name, off } = run;
      await new Promise<void>((over) => {
        helper.onmessage = (e: MessageEvent<Tell>) => {
          hear(e);
          if (e.data.tell === "error" || (e.data.tell === "run" && e.data.over)) over();
        };
        ask(helper, { do: "compare", seed: seed - 1, name, off });
      });
      helper.terminate();
      helpers.delete(helper);
    }
  };
  await Promise.all(Array.from({ length: Math.max(1, Math.min(waiting.length, (navigator.hardwareConcurrency || 4) - 2)) }, lane)).catch((error: Error) => say(error.message));
}
function showRuns() {
  const over = [...runs.values()].filter((run) => run.over).length;
  if (over === RUNS.length - 1) write("compare", "Four flights compared");
  const rows = RUNS.map(({ name, tone }) => ({ name, tone, list: name === RUNS[0].name ? errors.map(([, e]) => e) : (runs.get(name)?.missed ?? []) })).filter(({ list }) => list.length);
  $("runs").hidden = false;
  $("runs").querySelector("tbody")!.innerHTML = rows
    .map(({ name, tone, list }) => {
      const sorted = [...list].sort((a, b) => a - b);
      return `<tr><th scope="row"><i style="--tone:${tone}"></i>${name}</th><td>${sorted[sorted.length >> 1].toFixed(1)}</td><td>${sorted.at(-1)!.toFixed(1)}</td></tr>`;
    })
    .join("");
  drawChart();
}

/** Give a canvas as many pixels as it shows, and its context in CSS pixels. */
function fit(canvas: HTMLCanvasElement) {
  const dense = Math.min(2, devicePixelRatio),
    [w, h] = [canvas.clientWidth, canvas.clientHeight];
  if (canvas.width !== Math.round(w * dense) || canvas.height !== Math.round(h * dense)) [canvas.width, canvas.height] = [Math.round(w * dense), Math.round(h * dense)];
  const c = canvas.getContext("2d")!;
  c.setTransform(dense, 0, 0, dense, 0, 0);
  c.clearRect(0, 0, w, h);
  return { c, w, h };
}
/** The corner marks of Kestrel's buttons, round whatever is meant. */
function bracket(c: CanvasRenderingContext2D, x: number, y: number, half: number, color: string, long = half * 0.45) {
  c.strokeStyle = color;
  c.beginPath();
  for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
    c.moveTo(x + sx * half, y + sy * (half - long));
    c.lineTo(x + sx * half, y + sy * half);
    c.lineTo(x + sx * (half - long), y + sy * half);
  }
  c.stroke();
}
function drawPicture() {
  if (!snap || !now) return;
  const { c, w } = fit($<HTMLCanvasElement>("picture")),
    { image, corners, wide, x, y } = snap,
    [north, east] = now.velocity,
    trail = (0.5 * w) / wide; // how far each corner moves in half a second
  c.drawImage(image, 0, 0, w, w);
  c.strokeStyle = "#5cf2b0b0";
  c.fillStyle = "#8dffcb";
  c.beginPath();
  for (let i = 0; i < corners.length; i += 2) {
    const [u, v] = [corners[i] * w, corners[i + 1] * w];
    c.moveTo(u, v);
    c.lineTo(u + east * trail, v - north * trail);
    c.fillRect(u - 1.2, v - 1.2, 2.4, 2.4);
  }
  c.stroke();
  c.lineWidth = 1.5;
  c.font = `600 10px ${MONO}`;
  c.textBaseline = "bottom";
  for (const one of snap.found) {
    const [u, v] = [((one.x - x) / wide + 0.5) * w, ((y - one.y) / wide + 0.5) * w],
      half = Math.max(8, (10 * w) / wide),
      text = `${classes[one.kind]} ${Math.round(one.score * 100)}`;
    bracket(c, u, v, half, "#ff8a5c");
    c.lineWidth = 3;
    c.strokeStyle = "#000b";
    c.strokeText(text, u - half, v - half - 2);
    c.lineWidth = 1.5;
    c.fillStyle = "#fff";
    c.fillText(text, u - half, v - half - 2);
  }
  write("corners", `${corners.length / 2} point${corners.length === 2 ? "" : "s"}`);
}
/** The echoes of the last half minute, the newest on the right, and what the altimeter makes of them. */
function drawRadar() {
  const { c, w, h } = fit($<HTMLCanvasElement>("profile")),
    most = Math.max(100, ...echoes.flatMap((e) => e.echoes.map(([range]) => range * 1.25))),
    bins = Math.min(256, Math.ceil(most / 1.5)),
    wide = w / 150,
    tall = h / bins;
  echoes.forEach(({ profile, echoes: list }, i) => {
    const x = w - (echoes.length - i) * wide;
    for (let k = 0; k < bins; k++) {
      const strong = clamp((profile[k] - 3) / 42, 0, 1);
      if (strong < 0.05) continue;
      c.fillStyle = `rgba(134,215,255,${strong * strong})`;
      c.fillRect(x, k * tall, wide + 0.5, tall + 0.5);
    }
    for (const [range, , real] of list) {
      c.fillStyle = real >= 0.5 ? "#5cd9a6" : "#ff5d4f";
      c.fillRect(x, (range / 1.5) * tall - 1, wide + 0.5, 2.5);
    }
  });
  c.font = `500 10px ${MONO}`;
  c.fillStyle = "#c9c9cd";
  c.textBaseline = "middle";
  for (let range = 50; range < most - 10; range += 50) {
    c.fillText(`${range} m`, 4, (range / 1.5) * tall);
    c.fillRect(38, (range / 1.5) * tall, 5, 1);
  }
}

/** Where the pointer or the arrow keys are on the chart, seconds. */
let pointed: number | null = null;
function drawChart() {
  const { c, w, h } = fit($<HTMLCanvasElement>("chart")),
    left = 34,
    right = runs.size ? 172 : 86,
    foot = 18;
  const lines = RUNS.map((run, i) => ({ ...run, points: i ? (runs.get(run.name)?.missed ?? []).map((e, k) => [5 * (k + 1), e]) : errors })).filter(({ points }) => points.length > 1);
  const last = Math.max(120, ...lines.map(({ points }) => points.at(-1)![0])),
    most = Math.max(5, ...lines.flatMap(({ points }) => points.map(([, e]) => e))),
    step = [1, 2, 5, 10, 20, 50, 100, 200, 500].find((v) => most / v <= 4) ?? 1000,
    high = Math.ceil(most / step) * step;
  const x = (t: number) => left + (t / last) * (w - left - right),
    y = (e: number) => 6 + (1 - e / high) * (h - foot - 6);
  c.font = `500 10.5px ${MONO}`;
  c.textBaseline = "middle";
  for (let e = 0; e <= high; e += step) {
    c.fillStyle = "#ffffff1f";
    c.fillRect(left, y(e), w - left - right, 1);
    c.fillStyle = "#b9b9bd";
    c.textAlign = "right";
    c.fillText(e ? String(e) : "0 m", left - 6, y(e));
  }
  c.textAlign = "center";
  const minutes = Math.ceil(last / 60 / 6);
  for (let t = 0; t <= last; t += 60 * minutes) c.fillText(t ? `${t / 60} min` : "0", x(t), h - 6);
  c.lineJoin = "round";
  const labels: { text: string; tone: string; y: number; x: number }[] = [];
  for (const { name, tone, points } of [...lines].reverse()) {
    c.strokeStyle = tone;
    c.lineWidth = 2;
    c.beginPath();
    for (const [t, e] of points) c.lineTo(x(t), y(e));
    c.stroke();
    const [t, e] = points.at(-1)!;
    labels.push({ text: name, tone, y: y(e), x: x(t) });
  }
  // The names stand at the ends of the lines, moved apart where they would touch.
  labels.sort((a, b) => a.y - b.y);
  labels.forEach((label, i) => (label.y = Math.max(label.y, 8 + i * 13, i ? labels[i - 1].y + 13 : 0)));
  for (let i = labels.length - 1, floor = h - foot; i >= 0; floor = labels[i--].y - 13) labels[i].y = Math.min(labels[i].y, floor);
  c.textAlign = "left";
  c.font = '500 11.5px Barlow,"Segoe UI",sans-serif';
  for (const label of labels) {
    c.fillStyle = label.tone;
    c.fillRect(label.x + 5, label.y - 1.5, 8, 3);
    c.fillStyle = "#eaeaea";
    c.fillText(label.text, label.x + 17, label.y);
  }
  if (pointed === null || !lines.length) return;
  const t = clamp(pointed, 0, last);
  c.fillStyle = "#ffffff70";
  c.fillRect(x(t), 6, 1, h - foot - 6);
  const near = lines.flatMap(({ name, tone, points }) => {
    const hit = points.reduce((a, b) => (Math.abs(b[0] - t) < Math.abs(a[0] - t) ? b : a));
    return Math.abs(hit[0] - t) < 8 ? [{ name, tone, e: hit[1] }] : [];
  });
  const wide = 178,
    tall = 20 + 15 * near.length,
    [bx, by] = [clamp(x(t) + 10, left, w - wide), clamp(10, 0, h - tall)];
  c.fillStyle = "#0b0b0cf5";
  c.fillRect(bx, by, wide, tall);
  c.strokeStyle = "#ffffff38";
  c.lineWidth = 1;
  c.strokeRect(bx + 0.5, by + 0.5, wide, tall);
  c.fillStyle = "#c9c9cd";
  c.fillText(`${Math.floor(t / 60)} min ${String(Math.round(t % 60)).padStart(2, "0")} s`, bx + 8, by + 11);
  near.forEach(({ name, tone, e }, i) => {
    c.fillStyle = tone;
    c.fillRect(bx + 8, by + 24 + 15 * i, 8, 3);
    c.fillStyle = "#fff";
    c.fillText(name.split(",")[0], bx + 21, by + 26 + 15 * i);
    c.textAlign = "right";
    c.fillText(`${e.toFixed(1)} m`, bx + wide - 8, by + 26 + 15 * i);
    c.textAlign = "left";
  });
}

function drawText(m: Moment) {
  const signed = (v: number) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(2)} m`,
    off = m.estimate.map((v, i) => v - m.truth[i]);
  write("north", signed(off[0]));
  write("east", signed(off[1]));
  write("up", signed(off[2]));
  write("absolute", `${Math.hypot(...off).toFixed(2)} m`);
  write("height", `${m.height.toFixed(0)} m`);
  write("speed", `${Math.hypot(m.velocity[0], m.velocity[1]).toFixed(1)} m/s`);
  for (const name of Object.keys(AIDS) as Aid[]) {
    const { on, used, why } = m[name],
      state = $("aid-" + name),
      gps = name === "gps";
    const [text, kind] = !on ? (gps ? ["denied", "denied"] : ["off", "off"]) : used ? ["in use", "used"] : [why || (gps ? "searching" : "no update"), "lost"];
    write("aid-" + name, text);
    state.className = kind;
    state.parentElement!.setAttribute("aria-pressed", String(on));
  }
  write("hit", m.map.used ? "matched" : m.map.on ? "no match" : "off");
  $("hit").className = m.map.used ? "used" : "lost";
  for (const name of ["spoof", "check"] as const) $(name).setAttribute("aria-pressed", String(m[name]));
  const wrong = m.radar.echoes.filter(([, , real]) => real < 0.5).length;
  write("range", m.radar.height === null ? "no echo it trusts" : `${m.radar.height.toFixed(0)} m`);
  write("verdict", !m.radar.echoes.length ? "No echo." : wrong ? (m.check ? "A false echo, left out." : "A false echo, and the altimeter follows the strongest.") : m.radar.echoes.length > 1 ? "Two echoes that look like ground." : "One echo: the ground.");
  $("verdict").classList.toggle("false", wrong > 0);
  $<HTMLButtonElement>("resume").disabled = !m.steered;
  if (!m.steered && goal && m.t > 1) goal = null;
}

/** Where the picture shows a place, in CSS pixels, or null behind it. */
function project([x, y, z]: Vec3): [number, number] | null {
  const { eye, axes: a, lens } = view,
    d = [x - eye[0], y - eye[1], z - eye[2]],
    along = (v: Vec3) => d[0] * v[0] + d[1] * v[1] + d[2] * v[2],
    deep = along(a.forward);
  if (deep < 2) return null;
  return [(0.5 + (along(a.right) * lens[0]) / deep / 2) * overlay.clientWidth, (0.5 - (along(a.up) * lens[1]) / deep / 2) * overlay.clientHeight];
}
/** The place on the ground under a point of the picture, or null in the sky. */
function ground(px: number, py: number): { x: number; y: number } | null {
  const { eye, axes: a, lens } = view,
    [u, v] = [((px / overlay.clientWidth) * 2 - 1) / lens[0], (1 - (py / overlay.clientHeight) * 2) / lens[1]];
  const way = a.forward.map((f, i) => f + a.right[i] * u + a.up[i] * v);
  for (let s = 10; s < 14000; s *= 1.01) {
    const [x, y, z] = way.map((w, i) => eye[i] + w * s);
    if (z < area.height(x, y)) return x > GROUND.west && x < GROUND.east && y > GROUND.south && y < GROUND.north ? { x, y } : null;
  }
  return null;
}

let last = 0,
  told = 0;
const changed = changes();
function frame(at: number) {
  requestAnimationFrame(frame);
  const dt = Math.min(0.1, (at - last) / 1000);
  last = at;
  if ((window.frameElement as HTMLElement | null)?.hidden) return void changed(); // another tab of the station is open
  const held = (code: string) => Number(keys.has(code));
  orbit.yaw += (held("ArrowRight") - held("ArrowLeft")) * 1.4 * dt;
  orbit.pitch = clamp(orbit.pitch + (held("ArrowUp") - held("ArrowDown")) * dt, 0.08, 1.45);
  if (!live()) orbit.yaw += 0.04 * dt;

  // The drone between the last two moments; before the flight, the launch point.
  const share = clamp((at - came) / gap, 0, 1),
    between = (pick: (m: Moment) => Vec3): Vec3 => (now && before ? (pick(before).map((v, i) => mix(v, pick(now!)[i], share)) as Vec3) : [HOME.x + 1500, HOME.y - 300, 60]);
  const drone = between((m) => place(m.truth)),
    guess = between((m) => place(m.estimate)),
    pose = now && before ? { yaw: turned(before.yaw, now.yaw, share), pitch: turned(before.pitch, now.pitch, share), roll: turned(before.roll, now.roll, share) } : { yaw: 0, pitch: 0, roll: 0 };
  if (now && !now.over && !paused) spin += dt * 40;

  const fading = found.some((one) => at - one.at < FRESH) && at;
  if (changed(now, share, spin, snap, fading, goal, top, ...Object.values(orbit), overlay.clientWidth, overlay.clientHeight, devicePixelRatio)) drawScene(drone, guess, pose);

  if (at - told > 100 && now) {
    told = at;
    drawText(now);
    if (at > quiet) $("advice").hidden = true;
    const [x, y] = place(now.truth);
    if (!looking && !now.over && now.height > 25 && at - seen > 250 && (snap?.x !== x || snap.y !== y)) {
      [looking, seen] = [true, at];
      ask(eyes, { do: "look", x, y, wide: clamp(2 * LENS * now.height, 60, 240) });
    }
  }
}
function drawScene(drone: Vec3, guess: Vec3, pose: { yaw: number; pitch: number; roll: number }) {
  const pitch = top ? 1.5 : orbit.pitch,
    away = live() ? orbit.away : 5200,
    look = axes(orbit.yaw, -pitch),
    eye = drone.map((v, i) => v - look.forward[i] * away) as Vec3;
  eye[2] = Math.max(eye[2], area.height(eye[0], eye[1]) + 15);
  const aspect = overlay.clientWidth / overlay.clientHeight,
    tall = 2.1 / Math.min(1, aspect * 1.1);
  view = { eye, axes: look, lens: [tall / aspect / (tall > 2.1 ? tall / 2.1 : 1), tall > 2.1 ? 2.1 : tall] };

  const dense = Math.min(2, devicePixelRatio),
    size = [Math.round(scenery.clientWidth * dense), Math.round(scenery.clientHeight * dense)];
  if (scenery.width !== size[0] || scenery.height !== size[1]) [scenery.width, scenery.height] = size;
  scene.draw(view, now ? trailsAndBeams(drone, guess) : route(0), { p: drone, ...pose, size: now ? Math.max(3, away * 0.1) : 0, spin });
  drawOverlay(drone, guess);
}
/** When the camera last took a picture. */
let seen = 0;
/** What is left of the route, from its next point on. */
function route(next: number): Line[] {
  const points = ROUTE.slice(next).flatMap(([x, y, up]) => [x, y, up + datum]);
  return [{ points: new Float32Array(points), color: [1, 1, 1, 0.55], wide: 1.2, dash: 60 }];
}
function trailsAndBeams(drone: Vec3, guess: Vec3): Line[] {
  const beams: number[] = [],
    reach = 0.7 * now!.height;
  for (let i = 0; i < 40; i++) {
    // The altimeter's beam: rays to a disc on the ground, evenly spread.
    const [out, way] = [reach * Math.sqrt((i + 0.5) / 40), i * 2.39996],
      [x, y] = [drone[0] + out * Math.sin(way), drone[1] + out * Math.cos(way)];
    beams.push(...drone, x, y, Math.max(area.height(x, y), Math.min(drone[2] - 5, drone[2] - now!.height)));
  }
  const planned = now!.goal && !now!.over ? [...guess, ...now!.route.flatMap(place), ...place(now!.goal)] : [];
  return [
    { points: new Float32Array(beams), pairs: true, color: [0.2, 0.75, 1, 0.2], wide: 1, glows: true },
    ...(now!.steered || now!.over ? [] : route(now!.next)),
    { points: new Float32Array(planned), color: [1, 1, 1, 0.9], wide: 1.6, glows: true },
    { points: new Float32Array([...trails.truth, ...drone]), color: TRUTH, wide: 2.4, glows: true },
    { points: new Float32Array([...trails.estimate, ...guess]), color: ESTIMATE, wide: 2.4, glows: true },
  ];
}
function drawOverlay(drone: Vec3, guess: Vec3) {
  const { c, w, h } = fit(overlay);
  if (!live()) return;
  const wide = clamp(w - 2 * 300, 200, 420);
  // A phone upright has the name of the page at the top.
  drawCompass(c, w / 2, w < h && w <= 820 ? 62 : 10, wide, orbit.yaw, now?.yaw);
  c.textBaseline = "middle";
  c.lineJoin = "round";
  const label = (p: Vec3, text: string, color: string, lift = 0) => {
    const at = project(p);
    if (!at || at[0] < 0 || at[0] > w || at[1] < 0 || at[1] > h) return;
    c.font = '600 12px Barlow,"Segoe UI",sans-serif';
    c.textAlign = "center";
    c.lineWidth = 3;
    c.strokeStyle = "#000c";
    c.strokeText(text, at[0], at[1] - lift);
    c.fillStyle = color;
    c.fillText(text, at[0], at[1] - lift);
  };
  if (now && !now.steered && !now.over) {
    const next = ROUTE[now.next];
    if (next) label([next[0], next[1], next[2] + datum], next[3], "#fff", 14);
  }
  if (goal) {
    const p: Vec3 = [goal.x, goal.y, area.height(goal.x, goal.y)],
      at = project(p);
    c.lineWidth = 2;
    if (at) bracket(c, at[0], at[1], 11, "#ff6a3d");
    label(p, "Goal", "#fff", 22);
  }
  // Aircraft stay marked where they were found.
  for (const one of found) {
    const at = project([one.x, one.y, area.height(one.x, one.y)]);
    if (!at) continue;
    const fresh = clamp(1 - (performance.now() - one.at) / FRESH, 0, 1);
    c.lineWidth = 1.4;
    bracket(c, at[0], at[1], 5 + 10 * fresh, "#ff8a5c");
  }
  const at = project(drone),
    thought = project(guess);
  if (at) {
    c.lineWidth = 2;
    bracket(c, at[0], at[1], 30, "#ffb05e", 9);
  }
  if (thought) {
    c.strokeStyle = "#ffb05e";
    c.lineWidth = 1.5;
    c.strokeRect(thought[0] - 4, thought[1] - 4, 8, 8);
  }
}

const keys = new Set<string>();
const press: Record<string, () => void> = {
  Space: () => (live() ? pause() : $<HTMLButtonElement>("launch").disabled || launch()),
  KeyT: () => $("top").setAttribute("aria-pressed", String((top = !top))),
  KeyJ: () => flip("spoof"),
  KeyK: () => flip("check"),
  KeyR: () => now?.steered && ((goal = null), ask(flight, { do: "resume" })),
  Equal: () => zoom(1 / 1.4),
  Minus: () => zoom(1.4),
  ...Object.fromEntries((Object.keys(AIDS) as Aid[]).map((name, i) => ["Digit" + (i + 1), () => flip(name)])),
};
const zoom = (by: number) => (orbit.away = clamp(orbit.away * by, 60, 9000));
function send(px: number, py: number) {
  if (!now?.flying) return;
  const spot = ground(px, py);
  // At the height it flies at, but never lower than 60 m over the ground there.
  if (spot) go(spot, Math.max(place(now.estimate)[2], area.height(spot.x, spot.y) + 60));
}
function go(spot: { x: number; y: number }, z: number) {
  goal = spot;
  ask(flight, { do: "go", ...spot, z });
}

function listen() {
  $("rates").prepend(...RATES.map((value) => {
    const button = Object.assign(document.createElement("button"), { type: "button", textContent: `${value}×`, title: `Time runs ${value === 1 ? "as it does" : `${value} times faster`}` });
    button.dataset.rate = String(value);
    return button;
  }));
  $("aids").innerHTML = Object.entries(AIDS).map(([name, title], i) => `<button type="button" data-aid="${name}" aria-pressed="true"><span>${title}</span><b id="aid-${name}">–</b><kbd>${i + 1}</kbd></button>`).join("");
  $("rates").addEventListener("click", (e) => {
    const { rate: next } = (e.target as HTMLElement).dataset;
    if (next) (paused = false), setRate(Number(next));
  });
  $("aids").addEventListener("click", (e) => {
    const name = (e.target as HTMLElement).closest("button")?.dataset.aid;
    if (name) flip(name as Aid);
  });
  for (const [id, code] of [["pause", "Space"], ["top", "KeyT"], ["spoof", "KeyJ"], ["check", "KeyK"], ["resume", "KeyR"]]) $(id).addEventListener("click", press[code]);
  $("launch").addEventListener("click", launch);
  $("again").addEventListener("click", restart);
  $("compare").addEventListener("click", () => void compare());

  addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const target = e.target as HTMLElement;
    if (e.code === "Space" && target.closest("button,summary,a")) return; // a button in focus keeps Space to itself
    if (target.id === "chart" && /^Arrow(Left|Right)$/.test(e.code)) {
      pointed = clamp((pointed ?? 0) + (e.code === "ArrowRight" ? 5 : -5), 0, 3600);
      drawChart();
      return e.preventDefault();
    }
    if (/^(Arrow|Space)/.test(e.code)) e.preventDefault();
    keys.add(e.code);
    if (!e.repeat) press[e.code]?.();
  });
  addEventListener("keyup", (e) => keys.delete(e.code));
  addEventListener("blur", () => keys.clear());
  // Left for another tab of the station or the browser, it waits.
  window.frameElement?.addEventListener("pause-flight", () => (keys.clear(), live() && pause(true)));
  document.addEventListener("visibilitychange", () => (document.hidden ? live() && pause(true) : changed()));

  const pointers = new Map<number, [number, number]>();
  let moved = 0;
  overlay.addEventListener("pointerdown", (e) => {
    overlay.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    if (pointers.size === 1) moved = 0;
  });
  overlay.addEventListener("pointermove", (e) => {
    const from = pointers.get(e.pointerId);
    if (!from) return;
    const [dx, dy] = [e.clientX - from[0], e.clientY - from[1]],
      other = [...pointers].find(([id]) => id !== e.pointerId)?.[1];
    pointers.set(e.pointerId, [e.clientX, e.clientY]);
    moved += Math.hypot(dx, dy);
    if (moved < 5) return;
    if (other) return void zoom(clamp(Math.hypot(from[0] - other[0], from[1] - other[1]) / Math.max(1, Math.hypot(e.clientX - other[0], e.clientY - other[1])), 0.8, 1.25));
    orbit.yaw += dx * 0.005;
    orbit.pitch = clamp(orbit.pitch + dy * 0.005, 0.08, 1.45);
  });
  overlay.addEventListener("pointerup", (e) => {
    if (moved < 5 && pointers.size === 1) send(e.offsetX, e.offsetY);
  });
  for (const type of ["pointerup", "pointercancel"] as const) overlay.addEventListener(type, (e) => pointers.delete(e.pointerId));
  overlay.addEventListener("wheel", (e) => (e.preventDefault(), zoom(Math.exp(clamp(e.deltaY, -60, 60) * 0.005))), { passive: false });
  const chart = $<HTMLCanvasElement>("chart"),
    right = () => (runs.size ? 172 : 86);
  chart.addEventListener("pointermove", (e) => {
    const longest = Math.max(120, errors.at(-1)?.[0] ?? 0, ...[...runs.values()].map(({ missed: m }) => 5 * m.length));
    pointed = ((e.offsetX - 34) / (chart.clientWidth - 34 - right())) * longest;
    drawChart();
  });
  for (const type of ["pointerleave", "blur"]) chart.addEventListener(type, () => ((pointed = null), drawChart()));
  scenery.addEventListener("webglcontextlost", () => {
    write("status", "The graphics driver stopped. Reload the page to start again.");
    $("status").hidden = false;
  });
}

/** A worker, once its engine and its files are there. */
const worker = (asEyes: boolean) =>
  new Promise<Worker>((ready, fail) => {
    const made = new Worker("./nav-worker.js");
    made.onerror = () => fail(new Error("The flight engine did not load. Reload the page to try again."));
    made.onmessage = ({ data }: MessageEvent<Tell>) => {
      if (data.tell === "error") return fail(new Error(data.message));
      if (data.tell !== "ready") return;
      if (asEyes) classes = data.classes;
      else datum = data.datum;
      made.onmessage = hear;
      ready(made);
    };
    ask(made, { do: "load", eyes: asEyes });
  });
async function start() {
  scene = new NavScene(scenery);
  const flying = worker(false),
    seeing = worker(true);
  area = await Area.read(AREA);
  scene.lay(area);
  const [width, height] = area.meta.size,
    tiles: { west: number; north: number }[] = [];
  for (let north = GROUND.north; north > GROUND.south; north -= 4000) for (let west = GROUND.west; west < GROUND.east; west += 4000) tiles.push({ west, north });
  const photos = Promise.all(tiles.map(async (tile) => ({ ...tile, wide: 4000, image: await picture(area.file("mid", (tile.west + width / 2) / 4000, (height / 2 - tile.north) / 4000)) })));
  const water = picture(area.path + "water.png").then((sea) => {
    const metres = width / sea.width;
    return createImageBitmap(sea, (GROUND.west + width / 2) / metres, (height / 2 - GROUND.north) / metres, (GROUND.east - GROUND.west) / metres, (GROUND.north - GROUND.south) / metres);
  });
  listen();
  requestAnimationFrame(frame);
  [flight, eyes] = await Promise.all([flying, seeing, scene.load("bolt"), Promise.all([photos, water]).then(([p, w]) => scene.paint(p, w))]);
  $("status").hidden = true;
  $("brief").hidden = false;
  assist({
    area: () => area,
    now: () => now,
    at: (what) => place(now![what]),
    begin: launch,
    send: (x, y, z) => go({ x, y }, z),
    goal: () => goal,
    resume: press.KeyR,
    flip,
    rate: (times) => (times && ((paused = false), setRate(times)), rate),
  });
}
start().catch((error: Error) => write("status", error.message));
