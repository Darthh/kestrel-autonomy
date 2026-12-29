import {
  WIDTH,
  HALF,
  TILE,
  TILES,
  DEG,
  clamp,
  pad,
  starts,
  drones,
  guidance,
  places,
  mgrs,
  tilesAt,
} from "./pilot-model.ts";
import type { Flight, Place, PlaceKind, Plains, Site, Sticks, HudView, MapLabel } from "./pilot-model.ts";
import { COMPASS, drawArrow, drawCompass, drawCone, measure } from "./compass.ts";
import type { MapView } from "./compass.ts";
import { GroundPainter } from "./pilot-ground.ts";
import { DELAY, RADIUS, fronts, held, occupied } from "./pilot-strike.ts";
import { distance, clock } from "./geography.ts";

// pilot.html has every id looked up here.
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
// How a name is written over each kind of place: its importance, its size and the metres from which it shows.
const NAMES: Record<PlaceKind, [rank: number, size: number, reach: number, color: string]> = {
  city: [0, 19, 15000, "#fff"],
  town: [1, 16, 9000, "#fff"],
  village: [2, 15, 8000, "#fff"],
  district: [3, 14, 3800, "#ffe3a3"],
  hill: [4, 13, 4500, "#e3d3b6"],
  water: [5, 13, 4000, "#a9dcff"],
  park: [6, 13, 2200, "#b9f2ad"],
};
const mint = "#a4ffce";
const white = "#fff";
const gold = "#ffcd59";
const PING = "#ff8a5c";
const signed = (x: number, digits = 0) => {
  const value = Number(x.toFixed(digits));
  return (value > 0 ? "+" : "") + value.toFixed(digits);
};
const bearing = (rad: number) => (((rad / DEG) % 360) + 360) % 360;
const mono = (px: number) => "500 " + px + 'px "IBM Plex Mono",monospace';
const label = (id: string, value: string) => {
  const el = $(id);
  if (el.textContent !== value) el.textContent = value;
};

// Where the optical axis meets the ground of the map, refined over the terrain under the ray.
export function target(f: Flight, axes: number[]) {
  const up = axes[8];
  if (up > -0.01) return null;
  let t = (f.z - f.terrain.ground(f.x, f.y)) / -up;
  for (let i = 0; i < 6; i++) t = (f.z - f.terrain.ground(f.x + axes[6] * t, f.y + axes[7] * t)) / -up;
  if (!(t > 0 && t < 30000)) return null;
  const [x, y] = [f.x + axes[6] * t, f.y + axes[7] * t];
  return Math.max(Math.abs(x), Math.abs(y)) < HALF ? { x, y, z: f.z + up * t, range: t } : null;
}

function instruments(f: Flight, pitch: number, roll: number, { focal, axes, zoom = 1, pan = 0, yaw = f.yaw, throttle = 0 }: HudView) {
  const canvas = $<HTMLCanvasElement>("osd"),
    ctx = canvas.getContext("2d")!;
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    cx = w / 2,
    cy = h / 2;
  const small = w < 700 || h < 475;
  const tiny = w < 480;
  const scale = small ? 0.8 : clamp(w / 1330, 0.92, 1.4);
  const pixel = canvas.width / w;
  ctx.setTransform(pixel, 0, 0, pixel, 0, 0);
  ctx.clearRect(0, 0, w, h);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.shadowColor = "#000b";
  ctx.shadowBlur = 3;
  ctx.shadowOffsetY = 1;
  function line(x: number, y: number, x2: number, y2: number, color = white, size = 1.5) {
    ctx.lineWidth = size;
    ctx.strokeStyle = color;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }
  function text(x: number, y: number, str: string, size = 13, color = white) {
    ctx.font = mono(size);
    ctx.fillStyle = color;
    ctx.fillText(str, x, y);
  }
  function osd(x: number, y: number, str: string, size: number, color = white) {
    ctx.font = "700 " + size + 'px "IBM Plex Mono",monospace';
    ctx.letterSpacing = size * (f.drone === drones.hornet ? 0.12 : 0.45) + "px";
    ctx.lineWidth = Math.max(3, size * 0.16);
    ctx.strokeStyle = "#000";
    ctx.strokeText(str, x, y);
    ctx.fillStyle = color;
    ctx.fillText(str, x, y);
    ctx.letterSpacing = "0px";
  }
  /** Pixels of a place in the picture, or null behind the camera. */
  function project(x: number, y: number, z: number): [number, number] | null {
    const rel = [x - f.x, y - f.y, z - f.z];
    const dot = (i: number) => axes[i] * rel[0] + axes[i + 1] * rel[1] + axes[i + 2] * rel[2];
    const away = dot(6);
    return away > 1 ? [cx + (focal * dot(0)) / away, cy - (focal * dot(3)) / away] : null;
  }
  const high = h < 475 ? 4 : 10;
  drawCompass(ctx, cx, high, Math.min(420, w * (tiny ? 0.36 : 0.42)), yaw, f.yaw);
  /** Free of the compass above, and on a wide screen of the controls on the left. */
  const under = high + COMPASS + 12,
    edge = w > 1000 ? 320 : 0;
  names();
  pings();
  // Keep guidance in the mission bar so the pad arrow can't cover the central readouts.
  if (f.drone === drones.shark) return shark();
  if (f.drone === drones.hornet) return hornet();
  const speed = Math.round(f.v * 3.6) + " km/h";
  const climb = signed(Math.abs(f.vz) < 0.05 ? 0 : f.vz, 1) + " m/s";
  const left = small ? 48 : Math.max(86, w * 0.085, edge + 50 * scale);
  if (f.mission && !f.outcome && (!f.strike || f.strike.phase === "home")) {
    const goal = guidance(f);
    if (!goal.over) {
      // Project the physical pad through the same camera basis as the terrain,
      // including any bank and gimbal tilt. Clamp guidance to the visible frame.
      const relative = [pad.x - f.x, pad.y - f.y, f.terrain.ground(pad.x, pad.y) - f.z];
      const dot = (i: number) => axes[i] * relative[0] + axes[i + 1] * relative[1] + axes[i + 2] * relative[2];
      const z = dot(6);
      const dx = z > 0 ? (focal * dot(0)) / z : Math.sign(goal.turn || 1) * w;
      const dy = z > 0 ? (-focal * dot(3)) / z : 0;
      const k = Math.max(1, Math.abs(dx) / (w * 0.32), Math.abs(dy) / (h * 0.28));
      const a = k > 1 ? Math.atan2(dy, dx) - Math.PI / 2 : 0;
      ctx.save();
      ctx.translate(cx + dx / k, cy + dy / k);
      ctx.rotate(a);
      ctx.scale(scale, scale);
      ctx.shadowBlur = 4;
      if (k === 1) {
        const gap = Math.hypot(dx, dy) < 55 * scale ? 56 : 18;
        if (cy + dy - gap * scale < (h < 475 ? 83 : 130)) {
          ctx.rotate(Math.PI);
          ctx.translate(0, -22);
        } else {
          line(0, -gap + 4, 0, -5, "#ffdc95c0");
          ctx.translate(0, -gap);
        }
      }
      for (const y of [-10, 0]) {
        for (const s of [-1, 1]) {
          line(12 * s, y - 7, 0, y, "#33200f", 6);
          line(12 * s, y - 7, 0, y, gold, 3.5);
        }
      }
      ctx.restore();
    }
  }
  const fov = (2 * Math.atan(w / 2 / focal)) / DEG;
  const ir = $("screen").dataset.ir;
  if (f.drone === drones.vbat) return vbat();
  if (f.drone === drones.reaper) return reaper();
  if (f.drone === drones.mavic) return mavic();
  if (f.drone === drones.kolibri) return kolibri();
  if (zoom > 1.01 || Math.abs(pan) > 0.01)
    text(cx, cy + (small ? 40 : 64), zoom.toFixed(1) + "x   PAN " + signed(pan / DEG) + "°", 12, "#ffffffd0");

  /** Names over the towns, districts, waters and hills in view, each on a stem from where it stands. */
  function names() {
    type Box = [left: number, top: number, right: number, bottom: number];
    const side = Math.max(48, w * 0.086) + 62 * scale;
    // The status and battery, the heading, the speed and height tapes and the reticle stay clear.
    const taken: Box[] = [
      [0, 0, Math.max(270, edge), edge ? 480 : 104],
      [w - 160, 0, w, 86],
      [cx - 210, 0, cx + 210, under],
      [0, cy - 150 * scale, side, cy + 75 * scale],
      [w - side, cy - 150 * scale, w, cy + 75 * scale],
      [cx - 90 * scale, cy - 16, cx + 90 * scale, cy + 16],
    ];
    const seen = places
      .map((place) => ({ place, away: Math.hypot(place.x - f.x, place.y - f.y) }))
      .filter(({ place, away }) => away > 60 && away < NAMES[place.kind][2] * Math.max(1, Math.sqrt(zoom)))
      .sort((a, b) => NAMES[a.place.kind][0] - NAMES[b.place.kind][0] || a.away - b.away);
    let left = small ? 5 : 12;
    ctx.save();
    for (const { place, away } of seen) {
      const [, size, reach, color] = NAMES[place.kind];
      const foot = f.terrain.ground(place.x, place.y);
      const base = project(place.x, place.y, foot),
        peak = project(place.x, place.y, foot + clamp(away * 0.05, 34, 220));
      if (!base || !peak || peak[0] < 0 || peak[0] > w || base[1] < 0 || peak[1] > h) continue;
      const px = size * clamp(scale, 0.8, 1.15);
      const under = place.uk + " · " + distance(away);
      ctx.font = `600 ${px}px Barlow,"Segoe UI",sans-serif`;
      const wide = Math.max(ctx.measureText(place.name).width, under.length * px * 0.41) / 2 + 5,
        tall = px * 1.9;
      const x = clamp(peak[0], wide, w - wide);
      // Climb until the name is clear of the readouts and of more important names.
      let y = Math.min(peak[1], h * 0.86);
      const box = (): Box => [x - wide, y - tall, x + wide, y];
      const blocked = () => taken.find(([l, t, r, b]) => x - wide < r && x + wide > l && y - tall < b && y > t);
      for (let hit = blocked(), tries = 0; hit && tries < 8; hit = blocked(), tries++) y = hit[1] - 3;
      if (y - tall < 0 || blocked()) continue;
      taken.push(box());
      ctx.globalAlpha = clamp((reach * Math.max(1, Math.sqrt(zoom)) - away) / (reach * 0.15), 0.5, 1);
      line(x, y + 2, base[0], base[1], color + "90", 1.2);
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(base[0], base[1], 2.6, 0, 7);
      ctx.fill();
      ctx.lineWidth = 3;
      ctx.strokeStyle = "#0a1210b0";
      ctx.strokeText(place.name, x, y - tall + px * 0.55);
      ctx.fillText(place.name, x, y - tall + px * 0.55);
      ctx.font = `500 ${px * 0.72}px Barlow,"Segoe UI",sans-serif`;
      ctx.strokeText(under, x, y - px * 0.42);
      ctx.fillText(under, x, y - px * 0.42);
      if (!--left) break;
    }
    ctx.restore();
  }
  /** A flag on every place that was pinged, and the grid reference of the last one. */
  function pings() {
    for (const [i, { x, y, z }] of f.pings.entries()) {
      const at = project(x, y, z);
      if (!at || at[0] < 0 || at[0] > w || at[1] < 0 || at[1] > h) continue;
      line(at[0], at[1], at[0], at[1] - 34, PING, 1.6);
      ctx.fillStyle = PING;
      ctx.beginPath();
      ctx.arc(at[0], at[1] - 39, 5, 0, 7);
      ctx.fill();
      ctx.textAlign = "left";
      text(at[0] + 11, at[1] - 40, `Ping ${i + 1}  ${distance(Math.hypot(x - f.x, y - f.y, z - f.z))}`, 13, "#ffc9b0");
      if (i === f.pings.length - 1) text(at[0] + 11, at[1] - 24, mgrs(x, y), 12, "#ffc9b0");
      ctx.textAlign = "center";
    }
  }
  // The V-BAT's camera picture: a cross, what it lies on, and the launcher once that is marked. An own design, not a copy.
  function vbat() {
    const { strike } = f,
      ink = "#d9fff0",
      point = strike?.tracking ? { x: strike.x, y: strike.y, range: Math.hypot(strike.x - f.x, strike.y - f.y, f.agl) } : target(f, axes),
      size = clamp(w / 95, 11, 15),
      gap = small ? 14 : 22,
      arm = small ? 30 : 52;
    for (const s of [-1, 1]) {
      line(cx + s * gap, cy, cx + s * (gap + arm), cy, ink, 1.6);
      line(cx, cy + s * gap, cx, cy + s * (gap + arm * 0.7), ink, 1.6);
      for (const t of [-1, 1]) {
        const [x, y] = [cx + s * arm * 2.1, cy + t * arm * 1.35];
        line(x, y, x - s * 16, y, "#d9fff0a0", 1.6);
        line(x, y, x, y - t * 16, "#d9fff0a0", 1.6);
      }
    }
    ctx.fillStyle = ink;
    ctx.fillRect(cx - 1, cy - 1, 2, 2);
    const row = 18 * scale;
    // Flight on the left, camera on the right, and what the cross lies on below it.
    const side = small ? 14 : Math.max(w * 0.03, edge);
    ctx.textAlign = "left";
    [Math.round(f.v * 1.944) + " kn", speed, "THR " + Math.round(throttle * 100) + "%"].forEach((t, i) => text(side, cy + (i - 1) * row, t, i ? size : size * 1.35, ink));
    ctx.textAlign = "right";
    [Math.round(f.agl) + " m", climb, (ir === "wht" ? "IR WHITE" : ir ? "IR BLACK" : "DAY") + "  " + zoom.toFixed(zoom < 10 ? 1 : 0) + "×"].forEach((t, i) => text(w - side, cy + (i - 1) * row, t, i ? size : size * 1.35, ink));
    ctx.textAlign = "center";
    if (point && h > 330) {
      // Below the launcher and its frame while the camera follows it, which keeps them under the cross.
      const y = cy + Math.max(arm * 1.35 + 22, strike?.tracking ? (focal * 20) / point.range + 18 : 0);
      text(cx, y, mgrs(point.x, point.y), size, ink);
      text(cx, y + row, distance(point.range) + (held(point.x, point.y) ? "  ·  Russian-held" : ""), size, ink);
    }
    if (!strike) return;
    const left = strike.left;
    if (strike.phase !== "search") {
      const [x, y] = project(strike.x, strike.y, f.terrain.ground(strike.x, strike.y) + 2) ?? [-1, -1],
        half = clamp((focal * 7) / Math.hypot(strike.x - f.x, strike.y - f.y, f.agl), 12, h * 0.3);
      if (Math.abs(x - cx) < cx && Math.abs(y - cy) < cy && left > 0)
        for (const s of [-1, 1])
          for (const t of [-1, 1]) {
            line(x + s * half, y + t * half, x + s * half * 0.6, y + t * half, "#ff6a4d", 2.4);
            line(x + s * half, y + t * half, x + s * half, y + t * half * 0.6, "#ff6a4d", 2.4);
          }
    }
    const high = h < 475 ? 92 : Math.max(150, h * 0.24);
    if (left > 0 && left <= DELAY) {
      text(cx, high, "IMPACT IN " + Math.ceil(left) + " S", 24 * scale, "#ffb39c");
    }
    if (f.time < strike.until) {
      ctx.font = `600 ${small ? 13 : 17}px Barlow,"Segoe UI",sans-serif`;
      const y = high + 34 * scale,
        words = strike.note.split(" "),
        rows = [""];
      for (const word of words) {
        if (ctx.measureText(rows.at(-1) + word).width > Math.min(680, w * 0.8)) rows.push("");
        rows[rows.length - 1] += word + " ";
      }
      const wide = Math.max(...rows.map((r) => ctx.measureText(r).width)) + 26,
        tall = 22 * rows.length + 12;
      ctx.fillStyle = "#0a100ec8";
      ctx.fillRect(cx - wide / 2, y - 17, wide, tall);
      ctx.fillStyle = "#fff";
      rows.forEach((r, i) => ctx.fillText(r.trim(), cx, y + i * 22));
    }
  }

  // SHARK ground station, based on the January 2023 recording linked in COMMAND.md.
  function shark() {
    const size = clamp(w / 70, 11, 19);
    const air = Math.hypot(f.vx - f.windX, f.vy - f.windY);
    const point = target(f, axes);
    const range = point ? Math.round(point.range) + " m" : "—";
    const alt = Math.round(f.agl) + " m";
    const half = Math.min(size * 1.4, h * 0.086);
    for (const sx of [-1, 1]) {
      for (const sy of [-1, 1]) {
        const x = cx + half * sx, y = cy + half * sy;
        line(x, y, x - half * sx * 0.56, y, white, 2);
        line(x, y, x, y - half * sy * 0.56, white, 2);
      }
      line(cx + half * sx * 0.3, cy, cx + half * sx * 2.05, cy, "#ee5154", 1.4);
      line(cx, cy + half * sx * 0.3, cx, cy + half * sx * 2.05, "#ee5154", 1.4);
    }
    if (h > 240) text(cx, cy - half * 2.7, range, size);
    ctx.fillStyle = "#14151caa";
    ctx.fillRect(0, cy - size * 1.6, size * 7.6, size * 3.2);
    ctx.fillRect(w - size * 7.6, cy - size, size * 7.6, size * 2);
    ctx.textAlign = "left";
    text(size * 0.5, cy - size * 0.65, "AS " + Math.round(air) + " m/s", size);
    text(size * 0.5, cy + size * 0.65, "GS " + Math.round(f.v) + " m/s", size);
    ctx.textAlign = "center";
    text(w - size * 3.8, cy, (f.aboveRoof ? "ROOF " : "ALT ") + alt, size);
    if (h > 260) {
      const radius = size * 2;
      ctx.save();
      ctx.translate(w - radius * 1.35, radius * 1.35);
      ctx.fillStyle = "#14151c99";
      ctx.beginPath();
      ctx.arc(0, 0, radius, 0, Math.PI * 2);
      ctx.fill();
      for (let i = 0; i < 24; i++) {
        const a = i * Math.PI / 12 - yaw;
        const dx = Math.sin(a), dy = -Math.cos(a);
        const len = radius * (i % 6 ? 0.88 : 0.7);
        line(dx * len, dy * len, dx * radius, dy * radius, i ? "#fffc" : "#ff444b", i ? 1 : 3);
      }
      text(0, 0, String(Math.round(bearing(yaw)) % 360).padStart(3, "0"), size);
      ctx.restore();
    }
    label("sharkRange", range);
    label("sharkZoom", Number(zoom.toFixed(1)) + "×");
    label("sharkDatum", f.aboveRoof ? "Roof clearance" : "Altitude");
    label("sharkAlt", alt);
  }

  // The Wild Hornets flight recording shows fixed, dotted rails and a speedometer.
  function hornet() {
    const size = clamp(Math.min(w / 39, h / 19), 14, 34);
    const width = Math.min(w * 0.235, h * 0.49);
    const spacing = Math.min(h * 0.035, size * 1.15);
    const y = cy - spacing * 4;
    ctx.shadowBlur = 0;
    function mark(x: number, y: number, x2: number, y2: number) {
      line(x, y, x2, y2, "#101018", 5);
      line(x, y, x2, y2, white, 2);
    }
    for (const s of [-1, 1]) {
      const x = cx + width * s;
      for (let i = -7; i <= 7; i++) {
        const dx = i % 2 ? 0.4 : size * 0.13;
        mark(x - dx, cy + i * spacing, x + dx, cy + i * spacing);
      }
      for (const t of [-1, 1]) mark(x - s * size * 0.5, cy + t * size * 0.32, x - s * size * 0.78, cy);
    }
    const speedX = cx - size * 1.94;
    for (const color of ["#101018", white]) {
      ctx.beginPath();
      ctx.arc(speedX, y + size * 0.2, size * 0.42, Math.PI, 2 * Math.PI);
      ctx.strokeStyle = color;
      ctx.lineWidth = color === white ? 2 : 5;
      ctx.stroke();
    }
    const a = Math.PI * clamp(f.v / f.drone.sport.speed, 0, 1);
    mark(speedX, y + size * 0.2, speedX - Math.cos(a) * size * 0.34, y + size * (0.2 - Math.sin(a) * 0.34));
    osd(cx, y, String(Math.round(f.v * 3.6)), size);
    osd(cx + size * 1.85, y - size * 0.24, "km", size * 0.5);
    mark(cx + size * 1.5, y + size * 0.03, cx + size * 2.15, y + size * 0.03);
    osd(cx + size * 1.85, y + size * 0.34, "h", size * 0.5);
    // Estimated from the practice quad's 4:1 thrust-to-weight ratio.
    const throttle = f.grounded ? 0 : Math.round(clamp(f.power / 4, 0, 1) * 100);
    osd(cx + width + size * 2.55, cy, "↕ " + throttle, size * 0.84);
    const foot = h - Math.max(17, h * 0.047);
    const px = clamp(size * 0.66, 12, 20);
    osd(w * 0.15, foot, (6 * f.voltage).toFixed(1) + "V", px);
    osd(cx, foot, clock(f.time), px);
    osd(w * 0.83, foot, (f.aboveRoof ? "ROOF " : "") + Math.round(f.agl) + "M", px);
    if (zoom > 1) osd(cx, cy + spacing * 5, zoom.toFixed(1) + "X", px);
  }

  // MTS-B style overlay, after released Reaper sensor video: green symbology, airspeed and
  // MSL altitude tapes, sensor and field-of-view names, grid references and engine gauges.
  function reaper() {
    const green = "#7dff8a",
      kt = f.v * 1.944,
      ft = f.z * 3.281;
    const L = w * 0.25,
      R = w * 0.75,
      T = h * 0.13,
      B = h * 0.88;
    const size = clamp(w / 75, 10, 17);
    const tgt = target(f, axes);
    ctx.shadowColor = "#000d";
    ctx.textAlign = "left";
    const fovName = fov > 12 ? "WFOV" : fov > 3 ? "MFOV" : fov > 0.8 ? "NAR" : "ULT";
    [fovName, ir === "bht" ? "BHT 1" : ir ? "WHT 1" : "TV", "RATE", fov.toFixed(2) + "°"].forEach((t, i) =>
      text(w * 0.025, h * 0.06 + i * size * 1.3, t, size, white)
    );
    text(w * 0.025, h * 0.95, "TAS " + Math.round(kt * (1 + ft / 50000)), size, white);
    // Speed and altitude tapes with boxed readouts.
    function strip(x: number, side: number, value: number, span: number, minor: number, major: number, name: string) {
      line(x, T, x, B, green, 1.6);
      const k = (B - T) / span;
      for (let v = Math.ceil((value - span / 2) / minor) * minor; v <= value + span / 2; v += minor) {
        const y = (T + B) / 2 - (v - value) * k;
        const big = Math.round(v) % major === 0;
        line(x, y, x + side * (big ? 16 : 9), y, green, 1.4);
        if (big && Math.abs(y - (T + B) / 2) > 24) {
          ctx.textAlign = side < 0 ? "right" : "left";
          text(x + side * 22, y, String(Math.round(v)), size, green);
        }
      }
      const bx = x - side * 8,
        bw = side * -(size * 4.4);
      ctx.strokeStyle = green;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(x - side * 2, (T + B) / 2);
      ctx.lineTo(bx, (T + B) / 2 - size * 0.9);
      ctx.lineTo(bx + bw, (T + B) / 2 - size * 0.9);
      ctx.lineTo(bx + bw, (T + B) / 2 + size * 0.9);
      ctx.lineTo(bx, (T + B) / 2 + size * 0.9);
      ctx.closePath();
      ctx.stroke();
      ctx.textAlign = "center";
      text(bx + bw / 2, (T + B) / 2, String(Math.round(value)), size * 1.25, green);
      text(x, T - size, name, size, green);
    }
    strip(L, -1, kt, 14, 1, 5, "KIAS");
    strip(R, 1, ft, 1400, 100, 500, "ALT MSL");
    // Sensor elevation scale, +60 to -120 degrees.
    const ex = w > 1700 ? edge + 30 : w * 0.1,
      ey = (deg: number) => T + ((60 - deg) / 180) * (B - T) * 0.8;
    line(ex, ey(60), ex, ey(-120), white, 1.4);
    for (const d of [60, 0, -120]) {
      line(ex, ey(d), ex + 12, ey(d), white, 1.4);
      ctx.textAlign = "right";
      text(ex - 6, ey(d), String(d), size, white);
    }
    const el = clamp(pitch / DEG, -120, 60);
    line(ex + 22, ey(el) - 8, ex + 14, ey(el), green, 2);
    line(ex + 14, ey(el), ex + 22, ey(el) + 8, green, 2);
    ctx.textAlign = "left";
    text(ex + 26, ey(el), signed(el), size, green);
    ctx.textAlign = "center";
    text(cx, Math.max(h * 0.1, under), "LASER SAFE", size * 1.1, green);
    // Attitude line with rate circles, and an open crosshair.
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-f.roll);
    line(-(R - L) / 2 + 30, 0, -26, 0, green, 1.6);
    line(26, 0, (R - L) / 2 - 30, 0, green, 1.6);
    for (const i of [-3, -2, 2, 3]) {
      ctx.beginPath();
      ctx.arc(i * w * 0.045, 0, 4, 0, 2 * Math.PI);
      ctx.stroke();
    }
    ctx.restore();
    for (const [dx, dy] of [
      [1, 0],
      [-1, 0],
      [0, 1],
      [0, -1],
    ])
      line(cx + dx * 9, cy + dy * 9, cx + dx * 22, cy + dy * 22, green, 1.6);
    // Aircraft bank indicator.
    ctx.save();
    ctx.setLineDash([5, 6]);
    line(cx - 80, B, cx + 80, B, green, 1.4);
    ctx.restore();
    ctx.save();
    ctx.translate(cx, B);
    ctx.rotate(f.roll);
    line(-14, 6, 0, -14, green, 1.6);
    line(0, -14, 14, 6, green, 1.6);
    ctx.restore();
    // Grid references: aircraft top right, sensor point of interest bottom right.
    ctx.textAlign = "right";
    text(w * 0.88, h * 0.06, mgrs(f.x, f.y), size, white);
    if (tgt) {
      text(w * 0.88, h * 0.06 + size * 1.3, Math.round((f.z - tgt.z) * 3.281).toLocaleString() + " HAT", size, white);
      text(w * 0.88, h * 0.9, "TGT " + mgrs(tgt.x, tgt.y), size, white);
      text(w * 0.88, h * 0.9 + size * 1.3, "SLR " + Math.round(tgt.range * 3.281).toLocaleString() + " FT", size, white);
      text(w * 0.88, h * 0.9 + size * 2.6, "BRG " + String(Math.round(bearing(yaw)) % 360).padStart(3, "0"), size, white);
    }
    // Engine gauges: arc dials with green readout boxes.
    const gauges = [
      ["SEGT", Math.round(420 + 160 * clamp(f.power, 0, 1.4)), clamp(f.power / 1.4, 0, 1)],
      ["TRQ", Math.round(28 + 40 * clamp(f.power - 1 + f.v / 90, 0, 1.6)) + "%", clamp(f.power - 0.6, 0, 1)],
      ["FUEL", Math.round(f.battery * 39), f.battery / 100],
    ] satisfies [string, string | number, number][];
    if (!small)
      gauges.forEach(([name, value, frac], i) => {
        const gx = w * 0.94,
          gy = h * (0.24 + i * 0.24),
          r = Math.min(w * 0.04, 46);
        ctx.lineWidth = 2;
        ctx.strokeStyle = green;
        ctx.beginPath();
        ctx.arc(gx, gy, r, Math.PI * 0.75, Math.PI * 2.25);
        ctx.stroke();
        ctx.strokeStyle = "#ff4d4d";
        ctx.beginPath();
        ctx.arc(gx, gy, r, Math.PI * 2.05, Math.PI * 2.25);
        ctx.stroke();
        const a = Math.PI * (0.75 + 1.5 * frac);
        line(gx, gy, gx + Math.cos(a) * r, gy + Math.sin(a) * r, green, 2);
        ctx.fillStyle = "#33d655";
        ctx.fillRect(gx - r * 0.9, gy - r * 0.55, r * 1.8, r * 0.7);
        text(gx, gy - r * 0.2, String(value), size * 1.1, "#04140a");
        text(gx, gy + r * 0.55, name, size * 0.9, green);
      });
  }

  // DJI Pilot 2 style camera view: white reticle, tele frame in wide view, zoom ladder,
  // H / D / HS / VS telemetry and a gimbal pitch scale. The Mavic 3T has no rangefinder.
  function mavic() {
    const size = clamp(w / 85, 10, 15);
    ctx.shadowColor = "#0009";
    line(cx - 14, cy, cx - 5, cy, white, 1.5);
    line(cx + 5, cy, cx + 14, cy, white, 1.5);
    line(cx, cy - 14, cx, cy - 5, white, 1.5);
    line(cx, cy + 5, cx, cy + 14, white, 1.5);
    if (zoom < 7) {
      // The 7x tele camera's field inside the wide view.
      const fw = (w / 2) * (zoom / 7),
        fh = (h / 2) * (zoom / 7),
        c = Math.min(18, fw / 3);
      for (const sx of [-1, 1])
        for (const sy of [-1, 1]) {
          line(cx + sx * fw, cy + sy * fh, cx + sx * (fw - c), cy + sy * fh, white, 2.4);
          line(cx + sx * fw, cy + sy * fh, cx + sx * fw, cy + sy * (fh - c), white, 2.4);
        }
    }
    text(
      cx,
      under,
      (ir ? "IR · " + (ir === "bht" ? "BLACK HOT" : "WHITE HOT") : zoom < 7 ? "WIDE" : "ZOOM") +
        "   " +
        zoom.toFixed(1) +
        "x",
      size * 1.1
    );
    // Zoom presets, current level highlighted.
    const presets = [1, 2, 7, 14, 28, 56];
    const near = presets.reduce((a, b) => (Math.abs(Math.log(b / zoom)) < Math.abs(Math.log(a / zoom)) ? b : a));
    presets.forEach((p, i) => {
      const x = w - Math.max(56, w * 0.05),
        y = h * 0.32 + i * size * 2.2;
      if (p === near) {
        ctx.fillStyle = "#ffffffd9";
        ctx.beginPath();
        ctx.arc(x, y, size * 1.05, 0, 2 * Math.PI);
        ctx.fill();
      }
      text(x, y, p === 1 ? "W" : p + "x", size * 0.85, p === near ? "#111" : white);
    });
    // Gimbal pitch: 0 at top, -90 at bottom.
    const gx = Math.max(40, w * 0.035, edge),
      g0 = h * 0.33,
      g1 = h * 0.6;
    line(gx, g0, gx, g1, "#ffffff8c", 3);
    const gp = g0 + (clamp(-pitch / DEG, 0, 90) / 90) * (g1 - g0);
    line(gx - 7, gp, gx + 7, gp, white, 3);
    ctx.textAlign = "left";
    text(gx + 12, gp, Math.round(pitch / DEG) + "°", size * 0.9);
    ctx.textAlign = "center";
    if (!tiny)
      text(
        cx,
        h * 0.91,
        "H " +
          f.agl.toFixed(1) +
          "m    D " +
          Math.round(f.home) +
          "m    HS " +
          f.v.toFixed(1) +
          "m/s    VS " +
          signed(f.vz, 1) +
          "m/s",
        size * 1.15
      );
  }

  // Analog FPV with a Betaflight OSD: letter-spaced craft name, dotted horizon, small
  // crosshair, pack voltage and timer. Fiber drones show cable left instead of link quality.
  function kolibri() {
    const size = clamp(w / 60, 12, 22);
    ctx.shadowBlur = 0;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(roll);
    const y = Math.tan(pitch) * focal;
    if (Math.abs(y) < cy * 0.6)
      for (let i = -4; i <= 4; i++) {
        if (!i) continue;
        ctx.fillStyle = "#000";
        ctx.beginPath();
        ctx.ellipse(i * w * 0.045, y, 6, 3.5, 0, 0, 2 * Math.PI);
        ctx.fill();
        ctx.fillStyle = white;
        ctx.beginPath();
        ctx.ellipse(i * w * 0.045, y, 4.5, 2.4, 0, 0, 2 * Math.PI);
        ctx.fill();
      }
    ctx.restore();
    for (const s of [-1, 1]) {
      line(cx + s * 10, cy, cx + s * 22, cy, "#000", 5);
      line(cx + s * 10, cy, cx + s * 22, cy, white, 2.5);
    }
    line(cx - 5, cy, cx, cy - 5, white, 2.5);
    line(cx, cy - 5, cx + 5, cy, white, 2.5);
    line(cx + 5, cy, cx, cy + 5, white, 2.5);
    line(cx, cy + 5, cx - 5, cy, white, 2.5);
    osd(cx, h * 0.92, f.drone.callsign!, size * 1.15);
    const fiber = f.drone.spool! - f.home;
    osd(cx, Math.max(h * 0.08, under + 6), "FBR " + (fiber / 1000).toFixed(1) + "KM", size, fiber < 2000 ? "#ffd24a" : white);
    ctx.textAlign = "left";
    const side = Math.max(w * 0.05, edge);
    osd(side, h * 0.08, (6 * f.voltage).toFixed(1) + "V", size);
    osd(side, h * 0.68, f.grounded ? "DISARM" : "ARM", size);
    osd(side, cy, Math.round(f.v * 3.6) + "KM/H", size);
    ctx.textAlign = "right";
    osd(w * 0.95, h * 0.08, clock(f.time), size);
    osd(w * 0.95, cy, Math.round(f.agl) + "M", size);
    osd(w * 0.95, h * 0.68, "H " + distance(f.home).replace(" ", "").toUpperCase(), size);
    ctx.textAlign = "center";
    if (zoom > 1.01) osd(cx, cy + 40, zoom.toFixed(1) + "X", size * 0.8);
  }

  if (f.drone === drones.swift) {
    // Compact white FPV OSD. The dotted horizon moves with the airframe.
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(roll);
    ctx.shadowBlur = 2;
    for (let i = -5; i <= 5; i++) {
      const y = Math.tan(pitch) * focal;
      if (!i || Math.abs(y) > cy * 0.6) continue;
      const x = i * Math.min(w * 0.056, 54);
      line(x - 4, y, x + 4, y, "#0a0b0c", 6);
      line(x - 3, y, x + 3, y, white, 2.8);
    }
    ctx.restore();
    for (const s of [-1, 1]) {
      line(cx + s * 14, cy, cx + s * 32, cy, white, 2);
      line(cx + s * 8, cy, cx, cy - 8, white, 2);
      line(cx + s * 8, cy, cx, cy + 8, white, 2);
    }
    text(left, cy, speed, 19 * scale);
    text(left, cy + 23, f.v.toFixed(1) + " m/s", 13 * scale);
    if (f.aboveRoof) text(w - left, cy - 23, "ROOF", 13 * scale);
    text(w - left, cy, f.agl.toFixed(1) + " m", 19 * scale);
    text(w - left, cy + 23, climb, 13 * scale);
    if (!small) text(cx, cy + 42, "P " + signed(f.pitch / DEG) + "°   R " + signed(f.roll / DEG) + "°", 13);
    return;
  }
  if (f.drone === drones.atlas) {
    // Stabilised survey camera with thirds, a framing guide and a level indicator.
    const amber = "#ffe28b";
    for (const s of [-1, 1]) {
      if (!small) {
        line(cx + (s * w) / 6, 0.2 * h, cx + (s * w) / 6, 0.78 * h, "#ffffff52", 1);
        line(0.2 * w, cy + (s * h) / 6, 0.8 * w, cy + (s * h) / 6, "#ffffff52", 1);
      }
      for (const t of [-1, 1]) {
        const x = cx + s * Math.min(91, w * 0.16),
          y = cy + t * Math.min(60, h * 0.12);
        line(x - s * 17, y, x, y, amber, 2);
        line(x, y, x, y - t * 15, amber, 2);
      }
      line(cx + s * 12, cy, cx + s * 25, cy, amber, 1.5);
      line(cx, cy + s * 12, cx, cy + s * 25, amber, 1.5);
    }
    ctx.beginPath();
    ctx.arc(cx, cy, 6, 0, 2 * Math.PI);
    ctx.strokeStyle = amber;
    ctx.stroke();
    ctx.save();
    ctx.translate(cx, cy - Math.min(60, h * 0.12) - 34);
    ctx.rotate(roll);
    for (let j = -6; j <= 6; j++) {
      if (Math.abs(j) < 2 || tiny) continue;
      line(j * 14, -2, j * 14, j % 3 ? 4 : 9, amber);
    }
    ctx.restore();
    for (const s of [-1, 1]) {
      const x = s < 0 ? left : w - left;
      text(x, cy - 24, s < 0 ? "GROUND" : f.aboveRoof ? "ROOF" : "AGL", 12 * scale, amber);
      text(x, cy, s < 0 ? f.v.toFixed(1) + " m/s" : f.agl.toFixed(1) + " m", 17 * scale);
      text(x, cy + 21, s < 0 ? speed : climb, 13 * scale);
    }
    if (!small) text(cx, cy + 81, "CAM " + signed(pitch / DEG) + "°", 12, amber);
    return;
  }
  const rail = Math.max(48, w * 0.086, edge + 50 * scale);
  // Actual level line follows the optical axis, independent of gimbal angle.
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(-roll);
  const horizon = Math.tan(pitch) * focal;
  const arm = Math.min(w * 0.214, h * 0.43, cx - rail - 72 * scale);
  for (const s of [-1, 1]) {
    if (Math.abs(horizon) < cy * 0.77) {
      line(s * arm * 0.36, horizon, s * arm, horizon, mint, 2);
      line(s * arm, horizon, s * arm, horizon + 5, mint);
    }
    if (!small) {
      for (let a = -20; a <= 20; a += 10) {
        if (!a) continue;
        const y = Math.tan(pitch - a * DEG) * focal;
        if (Math.abs(y) > h * 0.234 || Math.abs(y) < 35 || Math.abs(pitch - a * DEG) > Math.PI / 2) continue;
        line(s * arm * 0.23, y, s * arm * 0.37, y, "#ffffffc9");
        text(s * arm * 0.43, y, signed(a), 11, "#ffffffdf");
      }
    }
  }
  ctx.restore();
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(scale, scale);
  for (const s of [-1, 1]) {
    line(0, 9, s * 13, -5, mint, 2.4);
    line(s * 13, -5, s * 32, -5, mint, 2.4);
    if (!small)
      text(s * 65, 0, (s < 0 ? "P " + signed(f.pitch / DEG) : "R " + signed(f.roll / DEG)) + "°", 12, mint);
  }
  ctx.restore();

  function tape(side: number, value: number, step: number, name: string, unit: string, extra: string) {
    const left = side < 0;
    ctx.save();
    ctx.translate(left ? rail : w - rail, cy);
    ctx.scale(scale, scale);
    const radius = Math.min(138, (h * 0.203) / scale);
    if (!tiny && h > 350) {
      const x = -side * 49;
      for (let i = Math.max(0, Math.floor(value / step) - 12); i <= value / step + 12; i++) {
        const y = (value / step - i) * 12;
        if (Math.abs(y) > radius) continue;
        ctx.globalAlpha = clamp((radius - Math.abs(y)) / 38, 0, 1);
        line(x, y, x - side * (i % 5 ? 7 : 15), y, white, 1.35);
        if (i % 5 === 0 && Math.abs(y) > 67) text(x + side * 21, y, String(i * step), 12);
      }
      ctx.globalAlpha = 1;
      line(x - 5 * side, -5, x - 13 * side, 0, mint, 2);
      line(x - 5 * side, 5, x - 13 * side, 0, mint, 2);
    }
    text(0, -29, name, 12);
    ctx.fillStyle = "#08100f80";
    ctx.fillRect(-42, -17, 84, 34);
    text(0, 0, value.toFixed(value >= 100 ? 0 : 1), 24);
    text(0, 28, unit, 13);
    text(0, 51, extra, 13);
    ctx.restore();
  }
  tape(-1, f.v, 1, "SPEED", "m/s", speed);
  tape(1, f.agl, f.agl > 95 ? 5 : 1, f.aboveRoof ? "ROOF" : "ALT AGL", "m", climb);
}

// The maps' own squares of painted streets, for windows up to 5 km wide.
let streets: GroundPainter | undefined;

/** Metres that the small map shows across before anyone zooms it. */
function around(f: Flight) {
  if (f.drone === drones.shark) return clamp(f.agl * 9, 480, 6500);
  // The V-BAT covers kilometres, so its map does too, until it searches.
  if (f.drone === drones.vbat) return f.strike?.phase === "search" && f.strike.arrived ? 5000 : 16000;
  return f.mission ? clamp(guidance(f).range * 4, 105, 1600) : 900;
}
/** How much more than that the small map shows, set by its wheel and buttons. */
let wider = 1;
const across = (f: Flight) => clamp(around(f) * wider, 100, WIDTH);
export const zoomSmall = (f: Flight, by: number) => {
  wider *= by;
  wider = across(f) / around(f);
};

const major = new Set(["Kramatorsk", "Bakhmut", "Chasiv Yar", "Druzhkivka", "Kostiantynivka"]);
const priority = (p: Place) => major.has(p.name) ? 0 : NAMES[p.kind][0];
const bySize = [...places].sort((a, b) => priority(a) - priority(b));

/** At regional scale only the main cities have room for both lines. */
export function mapPlaces(size: number) {
  return bySize.filter(({ name, kind }) => {
    if (major.has(name)) return true;
    if (kind === "town") return size <= 30000;
    if (kind === "village") return size <= 16000;
    return size <= 9000;
  });
}

export function drawMap(
  canvas: HTMLCanvasElement,
  f: Flight<Plains>,
  projection: HudView,
  pin: Site | null = null,
  brief = false,
  view: MapView = { size: WIDTH, x: 0, y: 0 }
) {
  const c = canvas.getContext("2d")!,
    w = canvas.width,
    h = canvas.height;
  const full = !!pin,
    origin = starts[0];
  const chart = !full && !brief && f.drone === drones.shark;
  const goal = guidance(f),
    { strike } = f,
    broad = f.drone === drones.vbat;
  /** What the briefing shows: the base, and where to go from there. */
  const there = broad ? (strike?.area ?? { x: 10000, y: 3000 }) : origin;
  const size = full
    ? view.size
    : brief
      ? broad
        ? Math.max(Math.abs(there.x - pad.x) * 1.35, (Math.abs(there.y - pad.y) * 1.4 * w) / h)
        : 4000
      : across(f);
  const scale = w / size,
    photo = f.terrain.photo;
  const east = full ? view.x : brief ? (pad.x + there.x) / 2 : f.x,
    north = full ? view.y : brief ? (pad.y + there.y) / 2 : f.y;
  const x = (e: number) => w / 2 + (e - east) * scale;
  const y = (n: number) => h / 2 - (n - north) * scale;
  const square = size > 18000 ? 5000 : size > 9000 ? 2000 : 1000;
  c.fillStyle = "#151619";
  c.fillRect(0, 0, w, h);
  c.save();
  c.filter = "brightness(1.3) saturate(.85)";
  // Lay a photo of a square under the map, from its north-west corner.
  const lay = (photo: HTMLImageElement, west: number, north: number, across: number) => {
    const res = photo.width / across;
    c.drawImage(photo, (-x(west) / scale) * res, (-y(north) / scale) * res, size * res, (h / scale) * res, 0, 0, w, h);
  };
  lay(photo, -HALF, HALF, WIDTH);
  // Zoomed in, the small photo is too coarse.
  if (scale > photo.width / WIDTH)
    for (const tile of tilesAt(east, north, Math.max(size, h / scale) / 2)) {
      const sharp = f.terrain.sharp(tile);
      if (sharp) lay(sharp, (tile % TILES) * TILE - HALF, HALF - Math.floor(tile / TILES) * TILE, TILE);
    }
  streets ??= new GroundPainter(f.terrain, 1536, [700, 2800, 7000], "#26444c");
  // A square is painted again only when the map's middle has moved by a seventh of it.
  const level = streets.windows.findIndex((across) => across * 0.72 >= Math.max(size, h / scale));
  streets.waiting = false;
  if (level >= 0) {
    // The small map must not hold up the flight. The large ones have nothing else to wait for.
    streets.update(level, east, north, full || brief ? Infinity : performance.now() + 2);
    const across = streets.windows[level],
      [mx, my] = streets.middles[level];
    c.drawImage(streets.canvases[level], x(mx - across / 2), y(my + across / 2), across * scale, across * scale);
  }
  c.restore();
  // The front line: ground held by Russian troops in red.
  const trace = (points: [number, number][]) => points.forEach(([e, n], i) => c[i ? "lineTo" : "moveTo"](x(e), y(n)));
  c.save();
  c.beginPath();
  c.rect(x(-HALF), y(HALF), 2 * HALF * scale, 2 * HALF * scale);
  c.clip();
  c.beginPath();
  occupied.forEach(trace);
  c.fillStyle = "#e0261f3d";
  c.fill();
  c.restore();
  c.beginPath();
  fronts.forEach(trace);
  c.strokeStyle = "#ff3b30";
  c.lineWidth = full || brief ? 4 : 5;
  c.lineJoin = "round";
  c.stroke();
  if (full) {
    c.strokeStyle = "#ffffff59";
    c.lineWidth = 1.5;
    c.beginPath();
    for (let v = -HALF + square; v < HALF; v += square) {
      c.moveTo(x(v), 0);
      c.lineTo(x(v), h);
      c.moveTo(0, y(v));
      c.lineTo(w, y(v));
    }
    c.stroke();
  }
  c.save();
  c.shadowColor = "#000e";
  c.shadowBlur = 5;
  c.fillStyle = white;
  c.textAlign = "center";
  c.textBaseline = "middle";
  c.font = mono(full ? 25 : 22);
  c.fillText("N", full ? 36 : 26, full ? 36 : 27);
  c.strokeStyle = white;
  c.lineWidth = 4;
  c.beginPath();
  const span = full ? square : measure(size);
  c.moveTo(19, h - 24);
  c.lineTo(19 + span * scale, h - 24);
  c.stroke();
  c.fillText(distance(span), 23 + (span * scale) / 2, h - 51);
  const labels: MapLabel[] = [];
  const pixel = clamp(w / canvas.clientWidth, 1, 3),
    mx = x(f.x),
    my = y(f.y);
  if (!brief) {
    const half = Math.atan($("landscape").clientWidth / (2 * projection.focal));
    drawCone(c, mx, my, projection.yaw ?? f.yaw, half, Math.min(110 * pixel, Math.min(w, h) * 0.42), pixel);
    c.save();
    c.shadowBlur = 0;
    c.lineJoin = "round";
    c.lineWidth = 3 * pixel;
    c.strokeStyle = "#000d";
    const write = (text: string, cx: number, cy: number, color: string) => {
      c.strokeText(text, cx, cy);
      c.fillStyle = color;
      c.fillText(text, cx, cy);
    };
    const font = (px: number) => `600 ${px * pixel}px Barlow,"Segoe UI",sans-serif`;
    // The inset has about half the room for labels at the same zoom.
    for (const town of mapPlaces(full ? size : size * 2)) {
      const tx = x(town.x), ty = y(town.y);
      if (tx < 0 || tx > w || ty < 0 || ty > h) continue;
      const [rank, , , color] = NAMES[town.kind];
      if (!full && rank > 2) continue;
      const english = font(rank < 2 ? 13 : 11), local = font(11);
      c.font = english;
      const first = c.measureText(town.name).width;
      c.font = local;
      const width = Math.max(first, c.measureText(town.uk).width) + 8 * pixel,
        height = 29 * pixel;
      if (width > w) continue;
      const left = clamp(tx - width / 2, 0, w - width);
      for (const dy of [0, 1, -1, -1.5]) {
        const top = clamp(ty + (dy - 0.5) * height, 0, h - height);
        const covers = (px: number, py: number, pad: number) =>
          px + pad > left && px - pad < left + width && py + pad > top && py - pad < top + height;
        if (covers(mx, my, 13 * pixel) || (pin && covers(x(pin.x), y(pin.y), 19))) continue;
        if (covers(30, 30, 20) || (top < (full ? 42 : 28) * pixel && left + width > w - (full ? 86 : 58) * pixel)) continue;
        if (top + height > h - 70 && left < span * scale + 26) continue;
        if (labels.some((r) => r.x < left + width && r.x + r.width > left && r.y < top + height && r.y + r.height > top)) continue;
        const cx = left + width / 2;
        c.font = english;
        write(town.name, cx, top + 8 * pixel, color);
        c.font = local;
        write(town.uk, cx, top + 21 * pixel, "#f1f1f1");
        labels.push({ town, x: left, y: top, width, height });
        break;
      }
    }
    c.restore();
  }
  if (strike || (brief && broad)) {
    // The circle to search, marks that hit nothing, and the launcher once it is known.
    const spot = strike?.area ?? there;
    c.strokeStyle = gold;
    c.fillStyle = "#ffd4622e";
    c.beginPath();
    c.arc(x(spot.x), y(spot.y), RADIUS * scale, 0, 2 * Math.PI);
    if (strike) c.fill();
    if (strike) c.stroke();
    for (const [e, n] of strike?.misses ?? []) {
      c.beginPath();
      for (const s of [-1, 1]) {
        c.moveTo(x(e) - 9, y(n) - 9 * s);
        c.lineTo(x(e) + 9, y(n) + 9 * s);
      }
      c.stroke();
    }
    if (strike && strike.phase !== "search") {
      const over = strike.phase === "home";
      c.strokeStyle = c.fillStyle = over ? "#b8b8b8" : "#ff6a4d";
      c.beginPath();
      c.arc(x(strike.x), y(strike.y), 13, 0, 2 * Math.PI);
      c.moveTo(x(strike.x) - 21, y(strike.y));
      c.lineTo(x(strike.x) + 21, y(strike.y));
      c.moveTo(x(strike.x), y(strike.y) - 21);
      c.lineTo(x(strike.x), y(strike.y) + 21);
      c.stroke();
    }
    c.fillStyle = white;
    c.font = mono(full ? 21 : 27);
    if (brief) {
      const label = strike ? "Search area: " + strike.area.name : "Search area: a new one each time",
        half = c.measureText(label).width / 2 + 16;
      c.fillText(label, clamp(x(spot.x), half, w - half), y(spot.y) - RADIUS * scale - 24);
      c.fillText("Base: " + pad.name, clamp(x(pad.x), 190, w - 190), y(pad.y) - 34);
      c.save();
      c.strokeStyle = gold;
      c.setLineDash([12, 9]);
      c.beginPath();
      c.moveTo(x(pad.x), y(pad.y));
      c.lineTo(x(spot.x), y(spot.y));
      c.stroke();
      c.restore();
    }
    // The base, when the small map does not show the pad itself.
    c.fillStyle = mint;
    c.beginPath();
    c.arc(x(pad.x), y(pad.y), 9, 0, 2 * Math.PI);
    c.fill();
    if (brief) {
      c.restore();
      return;
    }
  } else if (brief || (f.mission && !full)) {
    if (!full) {
      c.save();
      c.strokeStyle = gold;
      c.setLineDash([12, 9]);
      c.beginPath();
      c.moveTo(x(brief ? origin.x : f.x), y(brief ? origin.y : f.y));
      c.lineTo(x(pad.x), y(pad.y));
      c.stroke();
      c.restore();
    }
    c.strokeStyle = goal.over && !brief ? mint : gold;
    c.fillStyle = "#ffd4624d";
    c.beginPath();
    c.arc(x(pad.x), y(pad.y), Math.max(full ? 10 : 16, pad.radius * scale), 0, 2 * Math.PI);
    c.fill();
    c.stroke();
    if (brief) {
      c.fillStyle = white;
      c.font = mono(29);
      c.fillText(pad.name, x(pad.x), y(pad.y) - 38);
      c.fillText(origin.name, x(origin.x), y(origin.y) + 42);
      c.fillStyle = mint;
      c.beginPath();
      c.arc(x(origin.x), y(origin.y), 15, 0, 2 * Math.PI);
      c.fill();
      c.restore();
      return;
    }
  }
  c.strokeStyle = chart ? "#48a9ff" : mint;
  c.beginPath();
  for (const [e, n] of f.path) c.lineTo(x(e), y(n));
  c.lineTo(x(f.x), y(f.y));
  c.stroke();
  for (const [i, ping] of f.pings.entries()) {
    c.strokeStyle = c.fillStyle = PING;
    c.beginPath();
    c.arc(x(ping.x), y(ping.y), 9, 0, 2 * Math.PI);
    c.stroke();
    c.fillText(String(i + 1), x(ping.x) + 23, y(ping.y) - 14);
  }
  const mark = (point: { x: number; y: number }, col: string, value: string) => {
    c.fillStyle = col;
    c.beginPath();
    c.arc(x(point.x), y(point.y), 18, 0, 2 * Math.PI);
    c.fill();
    c.fillStyle = "#060909";
    c.fillText(value, x(point.x), y(point.y));
  };
  if (f.home * scale > 31) mark(f.start, white, "H");
  drawArrow(c, mx, my, f.yaw, pixel);
  // The initial launch pin would cover the arrow until the aircraft moved away.
  if (pin && (pin !== f.start || f.home * scale > 13 * pixel + 18)) mark(pin, "#ff8459", "+");
  if (chart) {
    c.save();
    c.translate(w - 52, 52);
    c.beginPath();
    c.arc(0, 0, 38, 0, Math.PI * 2);
    c.strokeStyle = white;
    c.lineWidth = 2;
    c.stroke();
    c.clip();
    c.fillStyle = "#598fe3";
    c.fillRect(-38, -38, 76, 76);
    c.save();
    c.rotate(-f.roll);
    c.fillStyle = "#413938";
    c.fillRect(-55, clamp(f.pitch * 42, -38, 38), 110, 100);
    c.restore();
    c.fillStyle = white;
    c.fillRect(-24, -1, 48, 2);
    c.fillRect(-1, -5, 2, 10);
    c.restore();
  }
  c.restore();
  return labels;
}

let previous = -1;
/** Returns whether the small map still waits for its streets. */
export function drawHud(f: Flight<Plains>, pitch: number, roll: number, projection: HudView, input: Sticks, force: boolean) {
  if ($("display").hidden) return false;
  instruments(f, pitch, roll, projection);
  for (const [id, x, y] of [
    ["leftStick", input.turn, input.lift],
    ["rightStick", input.right, input.forward],
  ] satisfies [string, number, number][]) {
    const dot = $(id).firstElementChild as HTMLElement;
    const k = 42 / Math.max(1, Math.hypot(x, y));
    dot.style.left = 50 + k * x + "%";
    dot.style.top = 50 - k * y + "%";
  }
  if (!force && f.time >= previous && f.time - previous < 0.09) return false;
  previous = f.time;
  const near = (p: Place) => Math.hypot(p.x - f.x, p.y - f.y);
  const place = places.filter((p) => NAMES[p.kind][0] < 4 && near(p) < 1200).sort((a, b) => near(a) - near(b))[0];
  label("locality", (place?.name ?? "Donetsk Oblast") + ", Ukraine" + (held(f.x, f.y) ? " · Russian-held" : ""));
  $("direction").hidden = !f.mission || !!f.outcome;
  $<HTMLButtonElement>("ping").disabled = !!f.outcome || !target(f, projection.axes);
  $("mark").hidden = f.strike?.phase !== "search" || !f.strike.arrived || !!f.outcome;
  if (f.strike) {
    const task = f.strike.task;
    $("direction").classList.toggle("ready", f.strike.phase === "home");
    label("objective", task.text);
    label("range", f.strike.phase === "inbound" ? Math.ceil(f.strike.left) + " s" : distance(task.range));
    $("toward").style.transform = "rotate(" + task.turn + "rad)";
  } else if (f.mission) {
    const goal = guidance(f);
    const safe = goal.over && f.v < 2 && f.mode === "normal";
    $("direction").classList.toggle("ready", safe);
    const instruction = goal.over
      ? f.v >= 2
        ? "Brake over pad"
        : f.mode !== "normal"
          ? "Switch to Normal"
          : "Descend gently"
      : goal.range < 65 && f.v > 6
        ? "Slow down"
        : "Land at " + pad.name;
    label("objective", instruction);
    label("range", goal.range < 30 ? goal.range.toFixed(1) + " m" : distance(goal.range));
    $("toward").style.transform = "rotate(" + (goal.over ? Math.PI : goal.turn) + "rad)";
  }
  const map = $("mini").offsetWidth > 0;
  if (map) drawMap($<HTMLCanvasElement>("inset"), f, projection);
  label("clock", clock(f.time));
  label("home", distance(f.home));
  label("trip", distance(f.trip));
  label("wind", Math.hypot(f.windX, f.windY).toFixed(1) + " m/s");
  label("charge", Math.ceil(f.battery) + "%");
  label("voltage", f.voltage.toFixed(2) + " V / cell");
  $("cell").style.width = f.battery + "%";
  $("cell").style.background = f.battery < 20 ? "#ff884f" : mint;
  const home = Math.atan2(f.start.x - f.x, f.start.y - f.y) - f.yaw;
  $("bearing").style.transform = "rotate(" + (f.home < 1 ? 0 : home) + "rad)";
  label(
    "readings",
    "Ground speed " +
      f.v.toFixed(1) +
      (f.aboveRoof ? " m/s. Height above roof " : " m/s. Height above ground ") +
      f.agl.toFixed(1) +
      " m. Heading " +
      Math.round(bearing(f.yaw)) +
      " degrees."
  );
  const warning =
    f.margin < 500
      ? "Map edge · " + distance(f.margin)
      : f.battery < 15
        ? "Low battery"
        : f.agl < 5 && f.v > 4
          ? "Low altitude"
          : "";
  $("warning").hidden = !warning || !!f.outcome;
  label("warning", warning);
  return map && !!streets?.waiting;
}
