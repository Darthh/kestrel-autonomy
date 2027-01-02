// What the screens, dials and head-up displays of the cockpits show, drawn from the flight itself. Panels name their parts
// (tools/fine_cockpits.py), and beam-cabin.ts puts the page of that name on each.
import { ARMED } from "./beam-bombs.ts";
import { burning, opening } from "./beam-flight.ts";
import type { Flight } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";
import { sound } from "./jets.ts";

type C = CanvasRenderingContext2D;
/** A place on the head-up display for a direction in the world, or null for one behind it. */
export type See = (way: Vec3) => [x: number, y: number] | null;
/** A page is 100 units high and 2 × `w` wide, with its middle at 0, 0. */
export type Page = (c: C, w: number, r: Readings, see: See) => void;

export interface Readings {
  id: string;
  flight: Flight;
  /** Calibrated airspeed, and the share of the speed of sound. */
  knots: number;
  mach: number;
  /** Feet above the sea and above what lies below, and feet a minute. */
  feet: number;
  radar: number;
  climb: number;
  /** Degrees, and radians. */
  heading: number;
  pitch: number;
  roll: number;
  /** Angle of attack in degrees, and how many times its weight the wings carry. */
  alpha: number;
  g: number;
  most: number;
  /** Of the engines: percent, °C, percent, pounds an hour for each, psi. */
  rpm: number;
  temp: number;
  nozzle: number;
  flow: number;
  oil: number;
  burner: number;
  /** Pounds of fuel, and the share of a full tank. */
  pounds: number;
  fuel: number;
  gear: boolean;
  brake: number;
  /** Seconds in the air, and the hour of the day. */
  aloft: number;
  hour: number;
  lat: number;
  lon: number;
  /** Everyone else in the air, where the flight began, and what the next bomb goes for. */
  others: Spot[];
  home: Spot;
  mark: Spot | null;
  /** The area from above, and its size in metres. */
  map: { image: CanvasImageSource; wide: number; high: number } | null;
}
/** Something seen from the jet: metres off, its bearing from north and how far above, and which way it flies, in radians. */
export interface Spot {
  way: Vec3;
  far: number;
  bearing: number;
  above: number;
  yaw: number;
  /** Feet above the sea. */
  feet: number;
}

const TAU = 2 * Math.PI,
  DEG = Math.PI / 180,
  FOOT = 3.28084,
  MILE = 1852;
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const pad = (v: number, n: number) => String(Math.round(v)).padStart(n, "0");
const turn = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));
/** Pounds of fuel inside, rounds for the gun, and whether there are two engines. */
const FACTS: Record<string, [fuel: number, rounds: number, twin: boolean]> = {
  f16: [7000, 510, false], f35: [18250, 181, false], fa18c: [10800, 578, true], fa18e: [14400, 412, true], f15c: [13850, 940, true], f15e: [22300, 500, true], f15ex: [22300, 500, true],
};

/** Read the instruments. `old` is what they showed `dt` seconds ago: engines and needles take their time. */
export function read(flight: Flight, old: Readings | null, dt: number, more: Pick<Readings, "hour" | "lat" | "lon" | "map"> & { ground: number; others: Flight[]; home: Vec3; mark: Vec3 | null }): Readings {
  const { p, v, id, throttle } = flight,
    feet = p[2] * FOOT,
    thin = Math.max(0.05, (1 - 2.2558e-5 * Math.min(p[2], 11000)) ** 4.256) * Math.exp(-Math.max(0, p[2] - 11000) / 6340),
    burner = burning(flight),
    lit = flight.fuel > 0 && !flight.crashed,
    spot = (at: Vec3, yaw = 0): Spot => {
      const way = at.map((c, i) => c - p[i]) as Vec3,
        far = Math.hypot(...way);
      return { way, far, bearing: Math.atan2(way[0], way[1]), above: Math.asin(way[2] / Math.max(far, 1)), yaw, feet: at[2] * FOOT };
    };
  const slope = old?.flight === flight && dt > 0 ? ((flight.climb - Math.asin(clamp(old.climb / 60 / FOOT / Math.max(flight.speed, 1), -1, 1))) / dt) * (flight.speed / 9.81) : 0,
    load = flight.landed ? 1 : clamp(Math.cos(flight.climb) / Math.max(0.1, Math.cos(flight.roll)) + slope, -2, flight.jet!.g),
    lag = (now: number, was: number | undefined, rate: number) => (was === undefined ? now : was + (now - was) * (1 - Math.exp(-rate * dt))),
    g = lag(load, old?.g, 4),
    dry = Math.min(1, throttle / 0.7),
    [full, , twin] = FACTS[id];
  return {
    id, flight, feet, burner, g,
    knots: flight.speed * 1.94384 * Math.sqrt(thin),
    mach: flight.speed / sound(p[2]),
    radar: Math.max(0, p[2] - flight.legs - more.ground) * FOOT,
    climb: v[2] * FOOT * 60,
    heading: (flight.yaw / DEG + 3600) % 360,
    pitch: flight.pitch, roll: flight.roll,
    alpha: lag(flight.landed ? 0 : clamp(1.2 + 11 * g * (flight.slow / Math.max(flight.speed, 1)) ** 2, -4, 32), old?.alpha, 5),
    most: Math.max(g, old?.flight === flight ? old.most : 1),
    rpm: lag(lit ? 67 + 31 * dry + 4 * burner : 18, old?.rpm, 1.4),
    temp: lag(lit ? 430 + 440 * dry + 90 * burner : 90, old?.temp, 1.1),
    nozzle: lag(lit ? clamp(28 + 260 * opening(flight), 2, 100) : 90, old?.nozzle, 3),
    flow: lag(lit ? ((900 + 8200 * dry ** 1.5 + 38000 * burner) * Math.max(0.3, thin)) / (twin ? 1.5 : 1) : 0, old?.flow, 2),
    oil: lag(lit ? 30 + 32 * dry : 4, old?.oil, 1),
    fuel: flight.fuel, pounds: flight.fuel * full,
    gear: flight.gear, brake: flight.hands?.controls.brake ?? 0,
    aloft: flight.aloft, hour: more.hour, lat: more.lat, lon: more.lon, map: more.map,
    others: more.others.map((f) => spot(f.p, f.yaw)).sort((a, b) => a.far - b.far).slice(0, 12),
    home: spot(more.home), mark: more.mark && spot(more.mark),
  };
}

// --- drawing

const GREEN = "#46f58a", CYAN = "#62dcf2", AMBER = "#ffb02e", RED = "#ff4a3a", WHITE = "#e8eee8", PINK = "#f27df0", GREY = "#8b979c", DIM = "#31413f", PRINT = "#dcdfd6";
function line(c: C, ...points: number[][]) {
  c.beginPath();
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  c.stroke();
}
function ring(c: C, x: number, y: number, r: number, from = 0, to = TAU) {
  c.beginPath();
  c.arc(x, y, r, from, to);
  c.stroke();
}
function shape(c: C, paint: string, ...points: number[][]) {
  c.beginPath();
  for (const [x, y] of points) c.lineTo(x, y);
  c.closePath();
  c.fillStyle = paint;
  c.fill();
}
function text(c: C, words: string | number, x: number, y: number, size: number, paint?: string, align: CanvasTextAlign = "center") {
  c.font = `600 ${size}px "IBM Plex Mono",ui-monospace,Menlo,Consolas,monospace`;
  c.textAlign = align;
  c.textBaseline = "middle";
  if (paint) c.fillStyle = paint;
  c.fillText(String(words), x, y + size * 0.05);
}
/** Draw inside a part of a page, as a page of its own. */
function part(c: C, x: number, y: number, wide: number, high: number, r: Readings, page: Page) {
  c.save();
  c.beginPath();
  c.rect(x - wide / 2, y - high / 2, wide, high);
  c.clip();
  c.translate(x, y);
  c.scale(high / 100, high / 100);
  page(c, (50 * wide) / high, r, () => null);
  c.restore();
}
const pen = (c: C, paint: string, wide = 0.7) => {
  c.strokeStyle = c.fillStyle = paint;
  c.lineWidth = wide;
};
/** The words beside the keys round a display: five along each edge. */
function keys(c: C, w: number, paint: string, top: string[], right: string[], bottom: string[], left: string[]) {
  [top, bottom].forEach((row, j) => row.forEach((word, i) => text(c, word, (i - 2) * w * 0.376, j ? 46.4 : -46.4, 4.5, paint)));
  [left, right].forEach((row, j) => row.forEach((word, i) => text(c, word, j ? w - 2 : 2 - w, (i - 2) * 18.8, 4.5, paint, j ? "right" : "left")));
}
/** Sky, ground and the lines of pitch, `per` units a degree, inside the clip that is set. */
function horizon(c: C, r: Readings, per: number, reach = 20) {
  c.save();
  c.rotate(-r.roll);
  c.translate(0, clamp(r.pitch / DEG, -89, 89) * per);
  const sky = c.createLinearGradient(0, -60 * per, 0, 0),
    earth = c.createLinearGradient(0, 0, 0, 60 * per);
  sky.addColorStop(0, "#123f86");
  sky.addColorStop(1, "#4b98d6");
  earth.addColorStop(0, "#80522a");
  earth.addColorStop(1, "#33200f");
  c.fillStyle = sky;
  c.fillRect(-400, -1200, 800, 1200);
  c.fillStyle = earth;
  c.fillRect(-400, 0, 800, 1200);
  pen(c, WHITE, 1);
  line(c, [-400, 0], [400, 0]);
  c.lineWidth = 0.6;
  for (let a = -90; a <= 90; a += 5) {
    if (!a) continue;
    const long = a % 10 ? 0.3 * reach : 0.62 * reach;
    line(c, [-long, -a * per], [long, -a * per]);
    if (a % 10 === 0) for (const s of [-1, 1]) text(c, Math.abs(a), s * (long + 0.22 * reach), -a * per, 0.22 * reach, WHITE);
  }
  c.restore();
}
/** The card of a compass, turned so that the heading is on top. */
function card(c: C, r: number, heading: number, paint: string, size = 0.17) {
  c.save();
  c.rotate(-heading * DEG);
  pen(c, paint, 0.014 * r);
  for (let a = 0; a < 360; a += 5) {
    c.save();
    c.rotate(a * DEG);
    line(c, [0, -r], [0, -r * (a % 10 ? 0.94 : 0.89)]);
    if (a % 30 === 0) text(c, { 0: "N", 90: "E", 180: "S", 270: "W" }[a] ?? a / 10, 0, -r * 0.78, size * r);
    c.restore();
  }
  c.restore();
}
/** A little aircraft from above. */
function plane(c: C, s: number, paint: string) {
  pen(c, paint, 0.22 * s);
  line(c, [0, -s], [0, s]);
  line(c, [-s, 0.1 * s], [s, 0.1 * s]);
  line(c, [-0.45 * s, 0.85 * s], [0.45 * s, 0.85 * s]);
}

// --- dials

interface Scale {
  low: number;
  high: number;
  /** Degrees clockwise from the top at both ends. */
  from?: number;
  to?: number;
  /** Between long marks, which have numbers, and between short ones. */
  step: number;
  fine?: number;
  say?: (v: number) => string | number;
  green?: [number, number];
  red?: [number, number];
}
function face(c: C) {
  const glass = c.createRadialGradient(0, 0, 6, 0, 0, 50);
  glass.addColorStop(0, "#131516");
  glass.addColorStop(1, "#050606");
  c.fillStyle = glass;
  c.fillRect(-50, -50, 100, 100);
}
function needle(c: C, angle: number, long = 37, wide = 2.4, paint = "#f4f2e6") {
  c.save();
  c.rotate(angle * DEG);
  shape(c, "#000a", [-wide + 1, 11], [wide + 1, 11], [1.4, -long], [0.2, -long]);
  shape(c, paint, [-wide, 10], [wide, 10], [wide * 0.7, -long * 0.75], [0, -long], [-wide * 0.7, -long * 0.75]);
  c.restore();
}
const hub = (c: C, r = 5) => {
  c.fillStyle = "#1c1e1f";
  c.beginPath();
  c.arc(0, 0, r, 0, TAU);
  c.fill();
  pen(c, "#3a3e40", 0.7);
  ring(c, 0, 0, r);
};
function marks(c: C, s: Scale) {
  const { from = -135, to = 135 } = s,
    angle = (v: number) => from + ((to - from) * (clamp(v, s.low, s.high) - s.low)) / (s.high - s.low);
  for (const [range, paint] of [[s.green, "#3fae58"], [s.red, "#d8352a"]] as const)
    if (range) {
      pen(c, paint, 2.6);
      ring(c, 0, 0, 44.6, (angle(range[0]) - 90) * DEG, (angle(range[1]) - 90) * DEG);
    }
  const fine = s.fine ?? s.step / 5;
  for (let i = 0; i <= Math.round((s.high - s.low) / fine); i++) {
    const v = s.low + i * fine,
      long = Math.abs(v / s.step - Math.round(v / s.step)) < 1e-6;
    c.save();
    c.rotate(angle(v) * DEG);
    pen(c, PRINT, long ? 1.5 : 0.8);
    line(c, [0, -46], [0, long ? -38 : -41.5]);
    if (long) {
      c.translate(0, -30.5);
      c.rotate(-angle(v) * DEG);
      text(c, s.say ? s.say(v) : Math.round(v), 0, 0, 9, PRINT);
    }
    c.restore();
  }
  return angle;
}
/** A round instrument with one needle. */
const dial = (title: string, unit: string, scale: Scale, value: (r: Readings) => number): Page => (c, _, r) => {
  face(c);
  const angle = marks(c, scale);
  text(c, title, 0, 15, 7.4, PRINT);
  text(c, unit, 0, 23, 5.6, GREY);
  needle(c, angle(value(r)));
  hub(c);
};
/** Figures that stand in a little window. */
function drum(c: C, words: string, x: number, y: number, size: number, paint = WHITE) {
  const wide = words.length * size * 0.62 + 3;
  c.fillStyle = "#000";
  c.fillRect(x - wide / 2, y - size * 0.68, wide, size * 1.36);
  pen(c, "#50575a", 0.6);
  c.strokeRect(x - wide / 2, y - size * 0.68, wide, size * 1.36);
  text(c, words, x, y, size, paint);
}
const ENGINE = {
  rpm: dial("RPM", "%", { low: 0, high: 110, step: 20, fine: 5, green: [65, 102], red: [103, 110] }, (r) => r.rpm),
  ftit: dial("FTIT", "°C×100", { low: 200, high: 1200, step: 200, fine: 50, say: (v) => v / 100, green: [300, 935], red: [1000, 1200] }, (r) => r.temp),
  noz: dial("NOZ POS", "% OPEN", { low: 0, high: 100, step: 20 }, (r) => r.nozzle),
  oil: dial("OIL", "PSI", { low: 0, high: 100, step: 20, green: [25, 80], red: [0, 12] }, (r) => r.oil),
  flow: dial("FUEL FLOW", "PPH×1000", { low: 0, high: 50000, step: 10000, fine: 2500, say: (v) => v / 1000 }, (r) => r.flow),
};
const asi: Page = (c, _, r) => {
  face(c);
  const angle = marks(c, { low: 0, high: 800, from: 0, to: 330, step: 100, fine: 20, say: (v) => (v ? v / 100 : ""), red: [780, 800] });
  text(c, "KNOTS", 0, -14, 6, PRINT);
  drum(c, r.mach.toFixed(2), 0, 15, 9);
  text(c, "MACH", 0, 25.5, 5.4, GREY);
  needle(c, angle(r.knots), 40);
  hub(c);
};
const alt: Page = (c, _, r) => {
  face(c);
  marks(c, { low: 0, high: 10, from: 0, to: 360, step: 1, fine: 0.2, say: (v) => (v === 10 ? "" : v) });
  text(c, "ALT", 0, -19, 6, PRINT);
  drum(c, pad(Math.floor(r.feet / 100) * 100, 5), 0, -8, 9);
  drum(c, "29.92", 15, 15, 6, GREY);
  needle(c, ((r.feet % 1000) / 1000) * 360, 42, 2);
  hub(c, 4);
};
const clock: Page = (c, _, r) => {
  face(c);
  marks(c, { low: 0, high: 12, from: 0, to: 360, step: 3, fine: 0.2, say: (v) => v || 12 });
  const seconds = Math.floor(r.aloft);
  drum(c, `${pad(Math.floor(seconds / 60), 2)}:${pad(seconds % 60, 2)}`, 0, 16, 6.4, GREY);
  needle(c, r.hour * 30, 24, 2.8);
  needle(c, (r.hour % 1) * 360, 37, 2);
  needle(c, (seconds % 60) * 6, 41, 0.7, "#e0662a");
  hub(c, 4);
};
const gmeter: Page = (c, _, r) => {
  face(c);
  const angle = marks(c, { low: -4, high: 10, from: -150, to: 150, step: 2, fine: 0.5, red: [9, 10] });
  text(c, "G UNITS", 0, 19, 6.4, PRINT);
  needle(c, angle(r.most), 41, 1.1, "#e0662a");
  needle(c, angle(r.g));
  hub(c);
};
const aoadial = dial("AOA", "UNITS", { low: 0, high: 45, step: 10, fine: 2.5, green: [20, 22], red: [38, 45] }, (r) => 8 + r.alpha * 1.1);
const vvidial: Page = (c, _, r) => {
  face(c);
  const v = clamp(r.climb / 1000, -6, 6),
    at = (k: number) => -90 + Math.sign(k) * 165 * Math.sqrt(Math.abs(k) / 6);
  for (const k of [0, 0.5, 1, 1.5, 2, 3, 4, 5, 6, -0.5, -1, -1.5, -2, -3, -4, -5, -6]) {
    const main = [0, 1, 2, 4, 6].includes(Math.abs(k)),
      a = at(k) * DEG;
    pen(c, PRINT, main ? 1.5 : 0.8);
    line(c, [46 * Math.sin(a), -46 * Math.cos(a)], [(main ? 38 : 41) * Math.sin(a), -(main ? 38 : 41) * Math.cos(a)]);
    if (main && k !== -6) text(c, Math.abs(k), 31 * Math.sin(a), -31 * Math.cos(a), 8.5, PRINT);
  }
  text(c, "VERT SPEED", 8, -9, 5, PRINT);
  text(c, "1000 FPM", 8, 10, 5, GREY);
  needle(c, at(v));
  hub(c);
};
const adi: Page = (c, _, r) => {
  face(c);
  c.save();
  c.beginPath();
  c.arc(0, 0, 41, 0, TAU);
  c.clip();
  horizon(c, r, 1.15, 26);
  const shade = c.createRadialGradient(-10, -14, 8, 0, 0, 41);
  shade.addColorStop(0, "#fff1");
  shade.addColorStop(1, "#0009");
  c.fillStyle = shade;
  c.fillRect(-50, -50, 100, 100);
  c.restore();
  pen(c, PRINT, 1.1);
  for (const a of [-90, -60, -45, -30, -20, -10, 0, 10, 20, 30, 45, 60, 90]) line(c, [47 * Math.sin(a * DEG), 47 * Math.cos(a * DEG)], [(a % 30 ? 43.5 : 41.5) * Math.sin(a * DEG), (a % 30 ? 43.5 : 41.5) * Math.cos(a * DEG)]);
  c.save();
  c.rotate(-r.roll);
  shape(c, PRINT, [0, 41], [-3, 35], [3, 35]);
  c.restore();
  pen(c, "#111", 4.4);
  const wings = [[-26, 0], [-9, 0], [-5, 5], [0, 0], [5, 5], [9, 0], [26, 0]];
  line(c, ...wings);
  pen(c, "#f0a72c", 2.6);
  line(c, ...wings);
};
const hsi: Page = (c, _, r) => {
  face(c);
  card(c, 40, r.heading, PRINT);
  c.save();
  c.rotate(r.home.bearing - r.flight.yaw); // the needle to where the flight began
  pen(c, "#f0a72c", 1.7);
  line(c, [0, -35], [0, -21]);
  line(c, [0, 21], [0, 35]);
  shape(c, "#f0a72c", [0, -39], [-3.4, -32], [3.4, -32]);
  const off = clamp(turn(r.home.bearing - r.flight.yaw) / DEG, -10, 10);
  line(c, [off, -18], [off, 18]);
  for (const x of [-10, -5, 5, 10]) ring(c, x, 0, 0.8);
  c.restore();
  plane(c, 6, PRINT);
  shape(c, "#fff", [0, -41], [-2.6, -48], [2.6, -48]);
  drum(c, pad(Math.min(999, r.home.far / MILE), 3), -33, -42, 7);
  drum(c, pad(r.home.bearing / DEG < 0 ? r.home.bearing / DEG + 360 : r.home.bearing / DEG, 3), 33, -42, 7);
};
const fuel: Page = (c, _, r) => {
  const full = FACTS[r.id][0],
    step = full > 15000 ? 5000 : 2000;
  face(c);
  const angle = marks(c, { low: 0, high: Math.ceil(full / step) * step, step, fine: step / 4, say: (v) => v / 1000, red: [0, full * 0.15] });
  text(c, "FUEL", 0, -13, 7, PRINT);
  text(c, "LBS×1000", 0, 15, 5.4, GREY);
  drum(c, pad(Math.round(r.pounds / 100) * 100, 5), 0, 27, 9);
  needle(c, angle(r.pounds), 36);
  hub(c);
};
/** A tape that runs behind a line across its middle. */
const tape = (title: string, value: (r: Readings) => number, per: number, step: number, say: (v: number) => string, bands: [from: number, to: number, paint: string][] = []): Page => (c, w, r) => {
  const v = value(r);
  c.fillStyle = "#0a0b0c";
  c.fillRect(-w, -50, 2 * w, 100);
  for (const [from, to, paint] of bands) {
    c.fillStyle = paint;
    c.fillRect(-w, (v - to) * per, 3, (to - from) * per);
  }
  for (let k = Math.floor((v - 50 / per) / step); k <= (v + 50 / per) / step; k++) {
    const y = (v - k * step) * per;
    pen(c, PRINT, 1);
    line(c, [-w + 4, y], [-w + 9, y]);
    text(c, say(k * step), 3.5, y, 7.4, PRINT);
  }
  c.fillStyle = "#0a0b0c";
  c.fillRect(-w, -50, 2 * w, 9);
  text(c, title, 0, -45, 6, GREY);
  pen(c, "#f0a72c", 1.6);
  line(c, [-w, 0], [w, 0]);
};
/** Every page that the sun lights and that does not shine by itself. */
export const dials: Record<string, Page> = {
  ...ENGINE, asi, alt, clock, gmeter, aoadial, vvidial, adi, hsi, fuel,
  ...Object.fromEntries(Object.entries(ENGINE).flatMap(([name, page]) => [1, 2].map((side) => [name + side, ((c, w, r) => page(c, w, side > 1 ? { ...r, rpm: r.rpm - 0.7, temp: r.temp + 9, nozzle: r.nozzle + 1.5, oil: r.oil - 2, flow: r.flow * 1.02 } : r, () => null)) as Page]))),
  aoa: tape("AOA", (r) => r.alpha, 4.2, 5, (v) => String(v), [[9, 11, "#d8b52a"], [11, 15, "#3fae58"], [15, 17, "#d8352a"]]),
  vvi: tape("VVI", (r) => clamp(r.climb / 1000, -6, 6), 15, 1, (v) => String(Math.abs(v)), [[0, 6, "#50575a"]]),
  hydraulic: dial("HYD", "PSI×1000", { low: 0, high: 4, step: 1, green: [2.85, 3.25], red: [3.4, 4] }, (r) => (r.rpm > 30 ? 3.05 : 0.6)),
  cabin: dial("CABIN", "FT×1000", { low: 0, high: 50, step: 10, red: [25, 50] }, (r) => (r.feet < 8000 ? r.feet : r.feet < 23000 ? 8000 : 8000 + (r.feet - 23000) * 0.6) / 1000),
};

// --- screens

const black = (c: C, w: number, paint = "#020403") => {
  c.fillStyle = paint;
  c.fillRect(-w, -50, 2 * w, 100);
};
/** Green phosphor where the jet has no colour. */
const hue = ({ id }: Readings, colour: string) => (id === "fa18c" || id === "f15c" ? GREEN : colour);
const own = (r: Readings, spot: Spot) => turn(spot.bearing - r.flight.yaw);

/** What the radar sees ahead: bearing across, range up. */
const radar: Page = (c, w, r) => {
  black(c, w);
  const ink = hue(r, CYAN),
    [x, y] = [w * 0.74, 36],
    ahead = r.others.filter((o) => Math.abs(own(r, o)) < 60 * DEG),
    range = [10, 20, 40, 80, 160].find((n) => ahead[0] && ahead[0].far < 0.9 * n * MILE) ?? 40;
  const f15 = r.id.startsWith("f15");
  keys(c, w, ink, f15 ? ["RWS", "HRM", "4 BAR", "NORM", ""] : ["CRM", "RWS", "NORM", "OVRD", "CNTL"], ["", "AZ", "120", "", "TCR"], ["SWAP", "FCR", "HSD", "SMS", "DCLT"], [String(range), "▼", "", "A6", "4B"]);
  pen(c, DIM, 0.5);
  for (const q of [-0.5, 0, 0.5]) {
    line(c, [x * q, -y], [x * q, y]);
    line(c, [-x, y * q], [x, y * q]);
  }
  pen(c, hue(r, GREY), 0.7);
  c.strokeRect(-x, -y, 2 * x, 2 * y);
  for (let i = -3; i <= 3; i++) {
    line(c, [(x * i) / 3, y], [(x * i) / 3, y - 2.5]);
    line(c, [-x, (y * i) / 3], [2.5 - x, (y * i) / 3]);
  }
  // The antenna goes to and fro, and a caret shows where it points.
  const sweep = 2 * Math.abs(((r.aloft / 2.6) % 2) - 1) - 1;
  pen(c, ink, 0.8);
  line(c, [x * sweep, -y], [x * sweep, y]);
  shape(c, ink, [x * sweep, y], [x * sweep - 2, y + 3.4], [x * sweep + 2, y + 3.4]);
  c.save();
  c.beginPath();
  c.rect(-x, -y, 2 * x, 2 * y);
  c.clip();
  c.save();
  c.rotate(-r.roll);
  c.translate(0, clamp(r.pitch / DEG, -30, 30));
  pen(c, hue(r, "#4c93ff"), 0.8);
  for (const s of [-1, 1]) line(c, [s * 9, 3], [s * 9, 0], [s * 34, 0]);
  c.restore();
  for (const o of ahead) {
    if (o.far > range * MILE) continue;
    const at = [(own(r, o) / (60 * DEG)) * x, y - (o.far / (range * MILE)) * 2 * y],
      aspect = turn(o.yaw - r.flight.yaw);
    c.fillStyle = hue(r, WHITE);
    c.fillRect(at[0] - 1.9, at[1] - 1.5, 3.8, 3);
    pen(c, hue(r, WHITE), 0.7);
    line(c, at, [at[0] + 6 * Math.sin(aspect), at[1] - 6 * Math.cos(aspect)]);
    text(c, Math.round(o.feet / 1000), at[0], at[1] + 5, 4.2, hue(r, WHITE));
  }
  const [near] = ahead;
  pen(c, ink, 0.8);
  const cursor = near && near.far < range * MILE ? [(own(r, near) / (60 * DEG)) * x, y - (near.far / (range * MILE)) * 2 * y] : [0, -4];
  for (const s of [-1, 1]) line(c, [cursor[0] + s * 4, cursor[1] - 4], [cursor[0] + s * 4, cursor[1] + 4]);
  c.restore();
  text(c, `${Math.round(r.knots)} ${pad(r.heading, 3)}°`, -x + 1, -y + 4, 4.2, ink, "left");
  if (near) text(c, `${(near.far / MILE).toFixed(1)}NM ${pad((near.bearing / DEG + 360) % 360, 3)}°`, x - 1, -y + 4, 4.2, hue(r, WHITE), "right");
};

/** Half of each jet from above, nose to tail, across and along. */
const OUTLINES: Record<string, number[][]> = {
  f16: [[0, -34], [2, -28], [3, -17], [5, -8], [7, -2], [23, 10], [23, 14], [7, 14], [7, 21], [13, 26], [13, 29], [4, 29], [3, 32], [0, 32]],
  f35: [[0, -31], [3, -25], [6, -16], [9, -9], [25, 8], [25, 11], [12, 14], [11, 18], [18, 26], [18, 29], [8, 28], [4, 32], [0, 32]],
  fa18: [[0, -34], [2, -28], [3, -20], [6, -8], [7, 0], [23, 6], [23, 11], [8, 14], [8, 20], [16, 27], [16, 30], [6, 27], [5, 32], [0, 32]],
  f15: [[0, -34], [2, -28], [4, -18], [8, -14], [9, -6], [25, 9], [25, 13], [10, 16], [10, 21], [18, 26], [18, 32], [9, 30], [6, 33], [0, 32]],
};
const stores: Page = (c, w, r) => {
  black(c, w);
  const ink = hue(r, GREEN),
    { bombs } = r.flight,
    armed = !!bombs && !r.flight.landed;
  keys(c, w, hue(r, CYAN), ["A-G", "CCRP", "INV", "", "STBY"], ["AD", "NSTL", "", "SP", ""], ["SWAP", "FCR", "SMS", "HSD", "S-J"], ["GUN", String(FACTS[r.id][1]), "", "", ""]);
  c.save();
  c.scale(Math.min(1, w / 50), Math.min(1, w / 50));
  const half = OUTLINES[r.id] ?? OUTLINES[r.id.startsWith("f15") ? "f15" : "fa18"];
  pen(c, ink, 0.7);
  c.beginPath();
  for (const [x, y] of [...half, ...half.map(([x, y]) => [-x, y]).reverse()]) c.lineTo(x, y);
  c.closePath();
  c.stroke();
  // Each rack holds four, and they go from one after the other.
  const racks = bombs === undefined ? [] : ARMED[r.id].at;
  racks.forEach(([, , z], i) => {
    const count = Array.from({ length: bombs! }, (_, k) => 4 * racks.length - 1 - k).filter((k) => k % racks.length === i).length,
      x = Math.sign(z) * (Math.abs(z) > 0.5 ? 17 : 9);
    c.fillStyle = "#020403";
    c.fillRect(x - 3.4, 3, 6.8, 9);
    pen(c, count ? hue(r, WHITE) : DIM, 0.7);
    c.strokeRect(x - 3.4, 3, 6.8, 9);
    text(c, count || "–", x, 7.5, 5.4);
  });
  c.restore();
  text(c, bombs === undefined ? "CLEAN" : `${bombs} GBU-39/B`, 0, 40, 4.8, hue(r, WHITE));
  text(c, armed ? "ARM" : "SAFE", 0, -36, 6, armed ? hue(r, AMBER) : ink);
  if (r.brake > 0.1) text(c, "SPD BRK", 0, -29, 4.4, hue(r, AMBER));
};

/** The moving map: the land from above with the jet in its middle, heading up. */
const map: Page = (c, w, r) => {
  black(c, w, "#0b1f2c");
  const wide = (r.map?.wide ?? 0) > 100000,
    miles = wide ? 20 : 8,
    s = 40 / (miles * MILE),
    [x, y] = r.flight.p;
  c.save();
  c.translate(0, 8);
  c.save();
  c.rotate(-r.flight.yaw);
  if (r.map) {
    c.drawImage(r.map.image, (-r.map.wide / 2 - x) * s, (y - r.map.high / 2) * s, r.map.wide * s, r.map.high * s);
    c.fillStyle = "#02100c66";
    c.fillRect(-200, -200, 400, 400);
  }
  c.restore();
  pen(c, "#cfe9e0aa", 0.5);
  ring(c, 0, 0, 20);
  ring(c, 0, 0, 40);
  card(c, 40, r.heading, "#e6f4ee", 0.11);
  const put = (o: Spot, draw: () => void) => {
    const far = Math.min(40, o.far * s);
    c.save();
    c.translate(far * Math.sin(own(r, o)), -far * Math.cos(own(r, o)));
    draw();
    c.restore();
  };
  put(r.home, () => {
    pen(c, PINK, 0.9);
    ring(c, 0, 0, 2.2);
    line(c, [-3.4, 0], [3.4, 0]);
    line(c, [0, -3.4], [0, 3.4]);
  });
  if (r.mark) put(r.mark, () => (pen(c, RED, 1), c.strokeRect(-2, -2, 4, 4), line(c, [-4, 0], [4, 0]), line(c, [0, -4], [0, 4])));
  for (const o of r.others)
    if (o.far * s < 44)
      put(o, () => {
        pen(c, CYAN, 0.9);
        ring(c, 0, 0, 1.9);
        const a = turn(o.yaw - r.flight.yaw);
        line(c, [0, 0], [6 * Math.sin(a), -6 * Math.cos(a)]);
      });
  plane(c, 4.2, "#fff");
  c.restore();
  c.fillStyle = "#0009";
  c.fillRect(-9, -47.5, 18, 8);
  text(c, pad(r.heading, 3), 0, -43.4, 6.4, WHITE);
  text(c, `${miles / 2}`, 17, 27, 4, WHITE);
  const sides = (words: string[], at: number, align: CanvasTextAlign) => words.forEach((word, i) => text(c, word, at, -43 + 6 * i, 4.4, WHITE, align));
  sides([`GS ${Math.round(Math.hypot(r.flight.v[0], r.flight.v[1]) * 1.94384)}`, `TAS ${Math.round(r.flight.speed * 1.94384)}`], 2 - w, "left");
  sides(["BASE", `${(r.home.far / MILE).toFixed(1)}NM`], w - 2, "right");
  text(c, `${miles}NM`, 2 - w, 45, 4.4, WHITE, "left");
  text(c, "HDG UP", w - 2, 45, 4.4, WHITE, "right");
};

/** Who is near, all round, and how high. */
const rwr: Page = (c, w, r) => {
  black(c, w, "#010301");
  pen(c, "#1f7a43", 0.8);
  for (const q of [14, 28, 42]) ring(c, 0, 0, q);
  for (let a = 0; a < 360; a += 30) line(c, [39 * Math.sin(a * DEG), 39 * Math.cos(a * DEG)], [44 * Math.sin(a * DEG), 44 * Math.cos(a * DEG)]);
  line(c, [-4, 0], [4, 0]);
  line(c, [0, -4], [0, 4]);
  for (const o of r.others) {
    if (o.far > 40 * MILE) continue;
    const a = own(r, o),
      far = 8 + 32 * Math.min(1, o.far / (20 * MILE));
    text(c, "F", far * Math.sin(a), -far * Math.cos(a), 9, GREEN);
    pen(c, GREEN, 0.9);
    line(c, [far * Math.sin(a) - 4, -far * Math.cos(a) - 5], [far * Math.sin(a), -far * Math.cos(a) - 8], [far * Math.sin(a) + 4, -far * Math.cos(a) - 5]);
  }
};
const degrees = (v: number, signs: string, digits: number) => `${signs[v < 0 ? 1 : 0]} ${pad(Math.floor(Math.abs(v)), digits)}°${((Math.abs(v) % 1) * 60).toFixed(2).padStart(5, "0")}'`;
const time = (hour: number) => `${pad(Math.floor(hour), 2)}:${pad(Math.floor((hour % 1) * 60), 2)}:${pad(Math.floor((hour * 3600) % 60), 2)}`;
/** Lines of figures on a small display, two to a line. */
const lines = (c: C, w: number, paint: string, size: number, rows: string[][]) =>
  rows.forEach(([left, right = ""], i) => {
    const y = ((i - (rows.length - 1) / 2) * 94) / rows.length;
    text(c, left, 3 - w, y, size, paint, "left");
    text(c, right, w - 3, y, size, paint, "right");
  });
const ded: Page = (c, w, r) => {
  black(c, w, "#030702");
  lines(c, w, "#b9ff3a", 15, [
    [" STPT   1", "AUTO"],
    ["  LAT  " + degrees(r.lat, "NS", 2)],
    ["  LNG " + degrees(r.lon, "EW", 3)],
    [` ELEV  ${Math.round(r.home.feet)}FT`, `${(r.home.far / MILE).toFixed(1)}NM`],
    ["  TOS  " + time(r.hour)],
  ]);
};
const COMM = "251.000";
const upfront: Page = (c, w, r) => {
  if (r.id === "fa18e") {
    // A touch screen: what one may press, in tiles.
    black(c, w, "#05080a");
    text(c, pad(r.heading, 3), 0, -43, 8, GREEN);
    text(c, `COM1 ${COMM}`, 3 - w, -43, 6, WHITE, "left");
    text(c, "COM2 243.000", w - 3, -43, 6, WHITE, "right");
    ["A/P", "ATTH", "HSEL", "BALT", "RALT", "TCN 72X", "ILS", "D/L 16", "BCN", "XPDR", "WPT 1", "MARK", "TIMER", "EMCON", "LIGHTS"].forEach((word, i) => {
      const [x, y] = [((i % 5) - 2) * w * 0.386, -20 + 24 * Math.floor(i / 5)],
        on = word === "TCN 72X" || word === "XPDR";
      c.fillStyle = on ? "#0d5b39" : "#13202a";
      c.fillRect(x - w * 0.18, y - 10, w * 0.36, 20);
      pen(c, on ? GREEN : "#46606e", 0.7);
      c.strokeRect(x - w * 0.18, y - 10, w * 0.36, 20);
      text(c, word, x, y, 5.3, on ? GREEN : WHITE);
    });
    return;
  }
  black(c, w, "#030602");
  if (r.id === "f15c") lines(c, w, AMBER, 34, [[COMM, "243.000"]]);
  else if (r.id === "f15e") lines(c, w, "#7dff8a", 13.5, [[`*LAW ${pad(200, 4)}'`, "A/P"], [" TF", "NAV FLIR"], [" TCN 72X", "ILS 110.3"], [" IFF 1357", `SP 1.A`], [" GPS", time(r.hour)], [`*U1 ${COMM}`, "U2 243.000*"]]);
  else {
    lines(c, w * 0.42, "#a8ff6a", 18, [[pad(r.heading, 3)], [COMM]]);
    ["ATTH", "HSEL", "BALT", "RALT", "CPL"].forEach((word, i) => text(c, (i ? " " : ":") + word, w - 3, (i - 2) * 19, 14, "#a8ff6a", "right"));
  }
};
const CAUTIONS = ["FUEL LOW", "ENG FAULT", "HYD PRESS", "OIL PRESS", "SPD BRAKE", "LDG GEAR", "STALL", "ELEC SYS", "AVIONICS", "CABIN", "SEAT ARM", "ANTI SKID"];
const caution: Page = (c, w, r) => {
  black(c, w, "#08090a");
  const low = r.radar < 1000 && !r.gear && r.knots < 190,
    lit: Record<string, boolean> = { "FUEL LOW": r.fuel < 0.15, "ENG FAULT": r.fuel <= 0, "OIL PRESS": r.oil < 15, "HYD PRESS": r.rpm < 30, "SPD BRAKE": r.brake > 0.15, "LDG GEAR": low, STALL: r.alpha > 20 },
    across = w > 90 ? 4 : w > 55 ? 3 : 2,
    down = CAUTIONS.length / across;
  CAUTIONS.forEach((word, i) => {
    const [x, y] = [((i % across) - (across - 1) / 2) * ((2 * w) / across), (Math.floor(i / across) - (down - 1) / 2) * (100 / down)],
      size = Math.min(56 / down, (2.9 * w) / across / word.length);
    c.fillStyle = lit[word] ? "#3a2404" : "#101213";
    c.fillRect(x - (0.94 * w) / across, y - 46 / down, (1.88 * w) / across, 92 / down);
    text(c, word, x, y, size, lit[word] ? AMBER : "#3d4447");
  });
};
/** Both engines, or the one, in figures. */
const engines: Page = (c, w, r) => {
  const ink = r.id === "fa18c" ? WHITE : GREEN,
    twin = FACTS[r.id][2];
  black(c, w);
  const rows: [string, number, number][] = [["RPM %", r.rpm, 110], ["TEMP °C", r.temp, 1100], ["FF PPH", Math.round(r.flow / 100) * 100, 50000], ["NOZ %", r.nozzle, 100], ["OIL PSI", r.oil, 100]];
  rows.forEach(([word, v, most], i) => {
    const y = -38 + 19 * i;
    text(c, word, 0, y, 7, hue(r, GREY));
    (twin ? [-1, 1] : [1]).forEach((s) => {
      const x = s * w * 0.62;
      text(c, Math.round(v + (s > 0 ? 0 : most * 0.004)), x, y - 2, 11, v > 0.94 * most ? AMBER : ink);
      c.fillStyle = "#16211d";
      c.fillRect(x - w * 0.26, y + 5, w * 0.52, 2);
      c.fillStyle = v > 0.94 * most ? AMBER : ink;
      c.fillRect(x - w * 0.26, y + 5, w * 0.52 * clamp(v / most, 0, 1), 2);
    });
  });
};
const ifei: Page = (c, w, r) => {
  black(c, w, "#050607");
  part(c, -w * 0.3, 0, w * 1.36, 96, r, engines);
  pen(c, "#3a4144", 0.8);
  line(c, [w * 0.4, -46], [w * 0.4, 46]);
  [[`${Math.round(r.pounds / 10) * 10}T`, 12], [`${Math.round((r.pounds * 0.86) / 10) * 10}I`, 12], ["BINGO", 6.5], ["2000", 11], [time(r.hour), 8.5], [`${pad(Math.floor(r.aloft / 60), 2)}:${pad(Math.floor(r.aloft % 60), 2)}`, 8.5]].forEach(([words, size], i) => text(c, words, w * 0.97, -39 + 15.5 * i, Number(size), WHITE, "right"));
};
/** Attitude with the tapes of speed and height beside it: the stand-by instrument, and the one on the large screens. */
const standby: Page = (c, w, r) => {
  c.save();
  c.beginPath();
  c.rect(-w, -50, 2 * w, 100);
  c.clip();
  horizon(c, r, 1.7, 24);
  c.restore();
  const column = (side: number, v: number, per: number, step: number, words: string) => {
    const x = side * (w - 11);
    c.fillStyle = "#000a";
    c.fillRect(x - 11, -50, 22, 100);
    for (let k = Math.ceil((v - 50 / per) / step); k <= (v + 50 / per) / step; k++) {
      pen(c, WHITE, 0.6);
      line(c, [x - side * 11, (v - k * step) * per], [x - side * 8, (v - k * step) * per]);
      if (k % 2 === 0 && k >= 0) text(c, k * step, x + side * 1.5, (v - k * step) * per, 5.4, WHITE);
    }
    c.fillStyle = "#000";
    c.fillRect(x - 11, -5.5, 22, 11);
    pen(c, WHITE, 0.8);
    c.strokeRect(x - 11, -5.5, 22, 11);
    text(c, words, x, 0, 7.4, WHITE);
  };
  column(-1, r.knots, 0.8, 10, pad(r.knots, 3));
  column(1, r.feet, 0.08, 100, pad(Math.round(r.feet / 10) * 10, 5));
  pen(c, "#000", 3.4);
  const wings = [[-20, 0], [-7, 0], [-7, 4]];
  for (const [wide, paint] of [[3.2, "#000"], [1.8, "#ffd23e"]] as const) {
    pen(c, paint, wide);
    line(c, ...wings);
    line(c, ...wings.map(([x, y]) => [-x, y]));
    ring(c, 0, 0, 1);
  }
  c.fillStyle = "#000a";
  c.fillRect(-16, 40, 32, 10);
  text(c, `${pad(r.heading, 3)}°  M${r.mach.toFixed(2)}`, 0, 45, 4.8, WHITE);
};
/** Fuel in the tanks, as a bar for each. */
const tanks: Page = (c, w, r) => {
  black(c, w);
  text(c, `FUEL ${(r.pounds / 1000).toFixed(1)}`, 0, -38, 11, r.fuel < 0.15 ? AMBER : WHITE);
  ["FWD", "LW", "CTR", "RW", "AFT"].forEach((word, i) => {
    // The wings and the ends empty first, the middle last.
    const left = clamp((r.fuel - (i === 2 ? 0 : 0.2)) / (i === 2 ? 0.35 : 0.8), 0, 1),
      x = (i - 2) * w * 0.38;
    pen(c, GREY, 0.8);
    c.strokeRect(x - w * 0.14, -24, w * 0.28, 56);
    c.fillStyle = left < 0.15 ? AMBER : "#2f9e62";
    c.fillRect(x - w * 0.14 + 1, 31 - 54 * left, w * 0.28 - 2, 54 * left);
    text(c, word, x, 41, 7, CYAN);
  });
};
/** The one screen across the panel of the F-35, or of the F-15EX: windows side by side under a line of figures. */
const panorama: Page = (c, w, r) => {
  black(c, w, "#020506");
  const f35 = r.id === "f35",
    bar = [`ENG ${Math.round(r.rpm)}`, `FUEL ${(r.pounds / 1000).toFixed(1)}`, r.flight.bombs === undefined ? "SMS CLEAN" : `SMS ${r.flight.bombs}`, r.gear ? "GEAR DN" : "GEAR UP", `M ${r.mach.toFixed(2)}`, `${Math.round(r.knots)} KT`, `${Math.round(r.feet / 10) * 10} FT`, `HDG ${pad(r.heading, 3)}`, `COM ${COMM}`, time(r.hour)];
  bar.forEach((word, i) => {
    const wide = (2 * w) / bar.length,
      x = (i + 0.5) * wide - w;
    c.fillStyle = "#0e1c22";
    c.fillRect(x - wide / 2 + 0.4, -49.6, wide - 0.8, 8.6);
    text(c, word, x, -45.2, Math.min(3.9, 0.031 * w), (i === 1 && r.fuel < 0.15) || (i === 3 && r.gear) ? AMBER : i < 4 ? GREEN : WHITE);
  });
  const window = (x: number, y: number, wide: number, high: number, page: Page) => {
    part(c, x, y, wide - 1, high - 1, r, page);
    pen(c, "#4a6a74", 0.5);
    c.strokeRect(x - wide / 2 + 0.5, y - high / 2 + 0.5, wide - 1, high - 1);
  };
  const quarter = w / 2;
  if (f35) {
    window(-1.5 * quarter, -9, quarter, 62, stores);
    window(-1.5 * quarter, 36, quarter, 28, engines);
    window(0, 4.5, 2 * quarter, 91, map);
    window(1.5 * quarter, -9, quarter, 62, radar);
    window(1.25 * quarter, 36, quarter / 2, 28, rwr);
    window(1.75 * quarter, 36, quarter / 2, 28, tanks);
  } else {
    const third = (2 * w) / 3;
    window(-third, -11, third, 60, radar);
    window(-third * 1.25, 34.5, third / 2, 31, engines);
    window(-third * 0.75, 34.5, third / 2, 31, tanks);
    window(0, 4.5, third, 91, map);
    window(third, -11, third, 60, standby);
    window(third * 0.75, 34.5, third / 2, 31, stores);
    window(third * 1.25, 34.5, third / 2, 31, rwr);
  }
};

/** The symbols on the glass, or in the visor of the F-35's helmet. They lie over what they stand for: the horizon, where the jet
 *  really goes, where it began and its target. */
const hud: Page = (c, w, r, see) => {
  black(c, w, "#000");
  pen(c, "#3dff78", 0.55);
  const { flight } = r,
    { forward } = flight.axes(),
    speed = Math.max(flight.speed, 0.1),
    boxed = r.id.startsWith("fa18"),
    size = r.id === "f35" ? 3.6 : 6, // larger than life on a small glass, to be read on a small window
    to = (elevation: number, off: number): Vec3 => [Math.cos(elevation) * Math.sin(track + off), Math.cos(elevation) * Math.cos(track + off), Math.sin(elevation)],
    track = speed > 5 && Math.abs(flight.climb) < 1.5 ? Math.atan2(flight.v[0], flight.v[1]) : flight.yaw,
    path = see(speed > 5 ? (flight.v.map((v) => v / speed) as Vec3) : forward),
    say = (words: string | number, x: number, y: number, align: CanvasTextAlign = "center", big = 1) => text(c, words, x, y, size * big, "#3dff78", align);
  // The ladder: every 5 degrees, broken below the horizon.
  c.save();
  c.beginPath();
  c.rect(-w * 0.66, -36, w * 1.32, 78);
  c.clip();
  for (let a = -85; a <= 85; a += 5) {
    const wide = a ? 3.1 : 9,
      gap = 1.1;
    if (Math.abs(a * DEG - flight.climb) > 0.5) continue;
    for (const s of [-1, 1]) {
      const [p, q] = [see(to(a * DEG, s * gap * DEG)), see(to(a * DEG, s * wide * DEG))];
      if (!p || !q) continue;
      c.setLineDash(a < 0 ? [2.4, 1.6] : []);
      line(c, p, q);
      c.setLineDash([]);
      if (!a) continue;
      const long = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1,
        [x, y] = [((q[1] - p[1]) / long) * s, (-(q[0] - p[0]) / long) * s], // across the line, upwards
        foot = a > 0 ? -2.4 : 2.4;
      line(c, p, [p[0] + x * foot, p[1] + y * foot]);
      say(Math.abs(a), q[0] + ((q[0] - p[0]) / long) * size * 0.9, q[1] + ((q[1] - p[1]) / long) * size * 0.9);
    }
  }
  c.restore();
  const nose = see(forward);
  if (nose) line(c, ...[[-5, 0], [-2.5, 0], [-1.2, 2], [0, 0], [1.2, 2], [2.5, 0], [5, 0]].map(([x, y]) => [nose[0] + x, nose[1] + y]));
  if (path) {
    // Where it goes. At the rim of the glass it waits there.
    const [x, y] = [clamp(path[0], -w * 0.8, w * 0.8), clamp(path[1], -44, 44)];
    c.lineWidth = 0.75;
    ring(c, x, y, 1.9);
    for (const s of [-1, 1]) line(c, [x + s * 1.9, y], [x + s * 5.6, y]);
    line(c, [x, y - 1.9], [x, y - 4]);
    if (r.gear) for (const q of [-1, 0, 1]) line(c, [x - 8.5, y + (r.alpha - 8) * 1.2 + q * 4], [x - 6.5, y + (r.alpha - 8) * 1.2 + q * 4]); // the bracket of the approach
  }
  c.lineWidth = 0.6;
  const held = r.mark && see(r.mark.way);
  if (held && Math.abs(held[0]) < w * 0.9 && Math.abs(held[1]) < 46) {
    c.strokeRect(held[0] - 3, held[1] - 3, 6, 6);
    ring(c, held[0], held[1], 0.5);
  }
  const base = see(r.home.way);
  if (base && Math.abs(base[0]) < w * 0.9 && Math.abs(base[1]) < 46) line(c, [base[0], base[1] - 2.4], [base[0] + 2.4, base[1]], [base[0], base[1] + 2.4], [base[0] - 2.4, base[1]], [base[0], base[1] - 2.4]);
  // Heading along the top, speed to the left and height to the right.
  for (let a = Math.ceil((r.heading - 12) / 5) * 5; a <= r.heading + 12; a += 5) {
    const x = (a - r.heading) * 2;
    line(c, [x, -42.5], [x, a % 10 ? -40.8 : -39.4]);
    if (a % 10 === 0) say(pad(((a + 360) % 360) / 10, 2), x, -45.6, "center", 0.86);
  }
  line(c, [-1.4, -36.4], [0, -38.8], [1.4, -36.4]);
  const edge = w - 2.9 * size,
    tall = 1.5 * size;
  for (const [s, v, step, label, per] of [[-1, r.knots, 10, 50, 0.24], [1, r.feet, 100, 500, 0.024]] as const) {
    const side = s * edge,
      wide = (s < 0 ? 2.3 : 3.5) * size,
      x = boxed ? s * (w - 1 - wide / 2) : side - s * (wide / 2 + 0.9);
    if (!boxed)
      for (let k = Math.ceil((v - 18 / per) / step); k * step <= v + 18 / per; k++) {
        if (k < 0) continue;
        const y = -6 + (v - k * step) * per,
          long = (k * step) % label === 0;
        line(c, [side, y], [side + s * (long ? 2.6 : 1.4), y]);
        if (long) say(s < 0 ? (k * step) / 10 : (k * step) / 1000, side + s * 3.4, y, s < 0 ? "right" : "left", 0.86);
      }
    c.fillStyle = "#000";
    c.fillRect(x - wide / 2, -6 - tall / 2, wide, tall);
    c.strokeRect(x - wide / 2, -6 - tall / 2, wide, tall);
    say(s < 0 ? Math.round(v) : Math.round(v / 10) * 10, x, -6);
  }
  const away = r.home.far / Math.max(speed, 1); // seconds to where the flight began
  const figures = [
    boxed ? [`α ${r.alpha.toFixed(1)}`, `M ${r.mach.toFixed(2)}`, `G ${r.g.toFixed(1)}`] : [r.mach.toFixed(2), `${r.g.toFixed(1)}G`, r.flight.bombs ? "ARM" : "NAV"],
    [`R ${Math.round(r.radar / 10) * 10}`, `${(r.home.far / MILE).toFixed(1)}>1`, r.mark ? `T ${(r.mark.far / MILE).toFixed(1)}` : `${pad(Math.min(99, Math.floor(away / 60)), 2)}:${pad(Math.floor(away % 60), 2)}`],
  ];
  figures.forEach((rows, j) => rows.forEach((words, i) => say(words, j ? w - 1.5 : 1.5 - w, 20 + 1.25 * size * i, j ? "right" : "left", 0.9)));
  // The bank, at the foot of the glass.
  for (const a of [-45, -30, -20, -10, 0, 10, 20, 30, 45]) {
    const [x, y] = [Math.sin(a * DEG), Math.cos(a * DEG)];
    line(c, [30 * x, 12 + 30 * y], [(a % 30 ? 31.4 : 32.8) * x, 12 + (a % 30 ? 31.4 : 32.8) * y]);
  }
  const bank = clamp(turn(r.roll), -50 * DEG, 50 * DEG);
  line(c, ...[[29.4, 0], [27, 0.045], [27, -0.045], [29.4, 0]].map(([q, a]) => [q * Math.sin(a + bank), 12 + q * Math.cos(a + bank)]));
  if (r.brake > 0.15) say("SPD BRK", 0, 32);
};
/** Every page that shines by itself. */
export const screens: Record<string, Page> = { radar, stores, map, rwr, ded, upfront, caution, engines, ifei, standby, panorama, hud };
