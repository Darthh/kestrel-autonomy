// The Command view's map, drawn the way operator and C2 software draws it: friendly air tracks
// in MIL-STD-2525 style (dome frame, speed leader, text data block), history dots instead of
// trails, range rings and a range-and-bearing line from HOME, the camera footprint on the
// ground (as MISB ST 0601 frame-centre and corner metadata is drawn), the leg each aircraft is
// flying, and an MGRS grid. Everything is in the map's local metres, so 2D and 3D agree.
import { callsign, clock, mgrs, utm } from "./geography.ts";
import { drawUncertainty } from "./scene.ts";
import type { MapAgent, SurveyMap } from "./survey-map.ts";

export const FRIEND = "#86d7ff"; // MIL-STD-2525 friendly (light blue), brightened for a dark map
const STALE = "#ffb020";
const LOST = "#ff5d4f";
const MONO = '"IBM Plex Mono", monospace';
const HFOV_HALF = (40 * Math.PI) / 180; // the synthetic camera: 80° along track, see scene.js drawCamera
const ASPECT = 760 / 440;

const nice = (m: number) => {
  const u = 10 ** Math.floor(Math.log10(Math.max(m, 1)));
  return [1, 2, 2.5, 5, 10].map((k) => k * u).find((v) => v >= m)!; // 10u ≥ m always
};
const range = (m: number) => (m >= 1000 ? (m / 1000).toFixed(m >= 10000 ? 0 : 2) + " KM" : Math.round(m) + " M");
export const bearingTo = (n: number, e: number) => (((Math.atan2(e, n) * 180) / Math.PI + 360) % 360);
const three = (deg: number) => String(Math.round(deg) % 360).padStart(3, "0");

function text(ctx: CanvasRenderingContext2D, s: string, x: number, y: number, color: string, size = 10, weight = 500) {
  ctx.font = `${weight} ${size}px ${MONO}`;
  ctx.letterSpacing = "0.6px";
  ctx.fillStyle = color;
  ctx.fillText(s, x, y);
  ctx.letterSpacing = "0px";
}

// Range rings round HOME every "nice" step about 110 px apart, with a 30° compass rose outside.
export function drawRings(map: SurveyMap) {
  const ctx = map.ctx,
    step = nice(110 / map.pixelScale),
    rings = 4;
  ctx.save();
  ctx.strokeStyle = "#ffffff30";
  ctx.lineWidth = 1;
  ctx.setLineDash([2, 5]);
  for (let k = 1; k <= rings; k++) {
    map.circle(0, 0, k * step);
    ctx.stroke();
    const [x, y] = map.position(k * step * Math.SQRT1_2, k * step * Math.SQRT1_2);
    text(ctx, range(k * step), x + 4, y - 3, "#ffffff80", 9);
  }
  ctx.setLineDash([]);
  const outer = rings * step;
  for (let deg = 0; deg < 360; deg += 10) {
    const a = (deg * Math.PI) / 180,
      major = deg % 30 === 0;
    const [x0, y0] = map.position(outer * (major ? 0.955 : 0.975) * Math.cos(a), outer * (major ? 0.955 : 0.975) * Math.sin(a));
    const [x1, y1] = map.position(outer * Math.cos(a), outer * Math.sin(a));
    ctx.strokeStyle = major ? "#ffffff66" : "#ffffff30";
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x1, y1);
    ctx.stroke();
    if (major) {
      const [lx, ly] = map.position(outer * 1.05 * Math.cos(a), outer * 1.05 * Math.sin(a));
      const label = ({ 0: "N", 90: "E", 180: "S", 270: "W" } as Record<number, string>)[deg] ?? three(deg);
      ctx.textAlign = "center";
      text(ctx, label, lx, ly + 3, deg === 0 ? "#ffffffd0" : "#ffffff70", deg % 90 ? 9 : 10.5);
      ctx.textAlign = "start";
    }
  }
  ctx.restore();
}

// UTM grid lines (an MGRS grid) through the visible map, from a local linear fit of UTM at HOME:
// across the 16 km atlas the fit is good to well under a metre.
export function drawGrid(map: SurveyMap) {
  const site = map.site,
    ctx = map.ctx;
  const at = (n: number, e: number) => utm(...site.latLng(n, e));
  const o = at(0, 0),
    dn = at(100, 0),
    de = at(0, 100);
  const J = [(dn.x - o.x) / 100, (de.x - o.x) / 100, (dn.y - o.y) / 100, (de.y - o.y) / 100];
  const det = J[0] * J[3] - J[1] * J[2];
  const local = (x: number, y: number): [number, number] => {
    const dx = x - o.x,
      dy = y - o.y;
    return [(J[3] * dx - J[1] * dy) / det, (-J[2] * dx + J[0] * dy) / det];
  };
  const b = map.map.getBounds();
  const corners = [b.getSouthWest(), b.getNorthEast(), b.getNorthWest(), b.getSouthEast()].map((c) =>
    utm(c.lat, c.lng)
  );
  const xs = corners.map((c) => c.x),
    ys = corners.map((c) => c.y);
  const step = map.pixelScale > 0.25 ? 100 : 1000;
  if ((Math.max(...xs) - Math.min(...xs)) / step > 60) return;
  ctx.save();
  ctx.strokeStyle = "#ffffff24";
  ctx.lineWidth = 1;
  const label = (v: number) => (step === 1000 ? String(Math.floor(v / 1000) % 100).padStart(2, "0") : String(Math.floor(v / 100) % 1000).padStart(3, "0"));
  for (let x = Math.ceil(Math.min(...xs) / step) * step; x <= Math.max(...xs); x += step) {
    const [a, c] = [local(x, Math.min(...ys)), local(x, Math.max(...ys))].map((p) => map.position(...p));
    ctx.beginPath();
    ctx.moveTo(...a);
    ctx.lineTo(...c);
    ctx.stroke();
    const t = (14 - a[1]) / (c[1] - a[1] || 1);
    text(ctx, label(x), a[0] + t * (c[0] - a[0]) + 3, 14, "#ffffff90", 9);
  }
  for (let y = Math.ceil(Math.min(...ys) / step) * step; y <= Math.max(...ys); y += step) {
    const [a, c] = [local(Math.min(...xs), y), local(Math.max(...xs), y)].map((p) => map.position(...p));
    ctx.beginPath();
    ctx.moveTo(...a);
    ctx.lineTo(...c);
    ctx.stroke();
    const t = (4 - a[0]) / (c[0] - a[0] || 1);
    text(ctx, label(y), 4, a[1] + t * (c[1] - a[1]) - 3, "#ffffff90", 9);
  }
  ctx.restore();
}

// Where the nadir camera sees: the frame rotated with the track, centred under the aircraft.
function drawFootprint(map: SurveyMap, a: MapAgent, z: number) {
  const site = map.site,
    [n, e, alt] = a.p;
  const ground = map.plan?.grid ? site.ground(n, e) ?? site.baseHeight : site.baseHeight;
  const height = Math.max(8, alt + site.baseHeight - ground);
  const along = height * Math.tan(HFOV_HALF),
    across = along * ASPECT;
  const heading = Math.atan2(a.v[1], a.v[0]),
    c = Math.cos(heading),
    s = Math.sin(heading);
  const corner = (u: number, v: number): [number, number] => [n + u * c - v * s, e + u * s + v * c];
  const ctx = map.ctx;
  ctx.save();
  map.path([corner(along, -across), corner(along, across), corner(-along, across), corner(-along, -across)], true);
  ctx.fillStyle = "#86d7ff12";
  ctx.fill();
  ctx.strokeStyle = "#86d7ffa0";
  ctx.lineWidth = 1;
  ctx.setLineDash([4, 3]);
  ctx.stroke();
  ctx.setLineDash([]);
  const [x, y] = map.position(n, e);
  ctx.beginPath();
  ctx.moveTo(x - 6, y);
  ctx.lineTo(x + 6, y);
  ctx.moveTo(x, y - 6);
  ctx.lineTo(x, y + 6);
  ctx.stroke();
  const [lx, ly] = map.position(...corner(-along, -across));
  text(ctx, "EO FOV", lx + 4, ly + 11, "#86d7ffc0", 9);
  ctx.restore();
}

// MIL-STD-2525 friendly air frame (a dome open at the bottom) with an airframe glyph inside.
function symbol(ctx: CanvasRenderingContext2D, x: number, y: number, color: string, airframe: string, dashed?: boolean) {
  const w = 11,
    h = 10;
  ctx.beginPath();
  ctx.moveTo(x - w, y + h * 0.55);
  ctx.lineTo(x - w, y);
  ctx.bezierCurveTo(x - w, y - h * 1.35, x + w, y - h * 1.35, x + w, y);
  ctx.lineTo(x + w, y + h * 0.55);
  ctx.fillStyle = color + "33";
  ctx.fill();
  ctx.setLineDash(dashed ? [3, 2] : []);
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.6;
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.beginPath();
  if (airframe === "multirotor") {
    for (const [dx, dy] of [[-4, -4], [4, -4], [-4, 4], [4, 4]]) {
      ctx.moveTo(x, y - 1);
      ctx.lineTo(x + dx, y - 1 + dy * 0.8);
    }
  } else {
    ctx.moveTo(x, y - 6);
    ctx.lineTo(x + 7, y + 2);
    ctx.lineTo(x, y);
    ctx.lineTo(x - 7, y + 2);
    ctx.closePath();
  }
  ctx.lineWidth = 1.3;
  ctx.stroke();
}

// Every track: history dots, uncertainty, speed leader, frame, data block. The selected one also
// gets its camera footprint, its leg and the range-and-bearing line from HOME.
export function drawTracks(map: SurveyMap) {
  const ctx = map.ctx,
    base = map.site.baseHeight,
    t = map.state.t;
  map.hits = [];
  // HOME / ground station
  const [hx, hy] = map.position(0, 0, base);
  ctx.save();
  ctx.strokeStyle = "#eaeaea";
  ctx.fillStyle = "#050506";
  ctx.lineWidth = 1.3;
  ctx.fillRect(hx - 7, hy - 7, 14, 14);
  ctx.strokeRect(hx - 7, hy - 7, 14, 14);
  ctx.textAlign = "center";
  text(ctx, "H", hx, hy + 3.5, "#eaeaea", 9.5, 600);
  text(ctx, "HOME", hx, hy + 20, "#eaeaeab0", 9);
  ctx.textAlign = "start";
  ctx.restore();
  if (map.flags.tracks)
    map.samples.forEach((samples) => {
      ctx.fillStyle = FRIEND;
      for (let k = samples.length - 1, seen = 0; k >= 0 && seen < 36; k -= 10, seen++) {
        const p = samples[k];
        if (p.lost) continue;
        const [x, y] = map.position(p.n, p.e, base + p.alt);
        ctx.globalAlpha = 0.75 * (1 - seen / 36);
        ctx.fillRect(x - 1.2, y - 1.2, 2.4, 2.4);
      }
      ctx.globalAlpha = 1;
    });
  const order = map.state.agents
    .map((_, i) => i)
    .filter((i) => i !== map.selected)
    .concat(map.selected);
  for (const i of order) {
    const a = map.state.agents[i],
      active = i === map.selected,
      [n, e, alt] = a.p,
      z = base + alt;
    const [x, y] = map.position(n, e, z);
    if (x < -80 || y < -60 || x > map.w + 80 || y > map.h + 60) continue;
    const flying = !a.lost && a.outcome === "flying";
    const color = a.lost ? (a.alive ? STALE : LOST) : FRIEND;
    if (active && flying) {
      drawFootprint(map, a, z);
      if (a.goal) {
        const [gx, gy] = map.position(a.goal[0], a.goal[1]);
        ctx.save();
        ctx.strokeStyle = "#eaeaeaa0";
        ctx.setLineDash([1, 4]);
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(gx, gy);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.strokeStyle = "#eaeaea";
        ctx.strokeRect(gx - 4, gy - 4, 8, 8);
        text(ctx, "WP", gx + 7, gy + 3, "#eaeaeac0", 9);
        ctx.restore();
      }
      // Range and bearing from HOME
      ctx.save();
      ctx.strokeStyle = "#ffffff60";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(hx, hy);
      ctx.lineTo(x, y);
      ctx.stroke();
      const label = three(bearingTo(n, e)) + "° · " + range(Math.hypot(n, e));
      ctx.font = `500 9.5px ${MONO}`;
      const lw = ctx.measureText(label).width + 10;
      ctx.fillStyle = "#050506d0";
      ctx.fillRect((hx + x) / 2 - lw / 2, (hy + y) / 2 - 8, lw, 15);
      ctx.textAlign = "center";
      text(ctx, label, (hx + x) / 2, (hy + y) / 2 + 3, "#eaeaea", 9.5);
      ctx.textAlign = "start";
      ctx.restore();
    }
    if (map.flags.confidence && !a.lost) drawUncertainty(map, a, z);
    // Speed leader: where the track will be in 30 s at this velocity.
    const speed = Math.hypot(...a.v);
    if (flying && speed > 0.45) {
      const [lx, ly] = map.position(n + a.v[0] * 30, e + a.v[1] * 30, z);
      ctx.strokeStyle = color + "b0";
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(lx, ly);
      ctx.stroke();
    }
    symbol(ctx, x, y, color, a.airframe, a.lost);
    if (active) {
      ctx.strokeStyle = "#eaeaea";
      ctx.lineWidth = 1;
      for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
        ctx.beginPath();
        ctx.moveTo(x + sx * 19, y + sy * 12);
        ctx.lineTo(x + sx * 19, y + sy * 17);
        ctx.lineTo(x + sx * 14, y + sy * 17);
        ctx.stroke();
      }
    }
    // Data block (text amplifiers): callsign; altitude and ground speed; heading and 2σ or state.
    const lines = [callsign(i)];
    if (a.lost) lines.push((a.alive ? "NO TLM " : a.outcome === "shot_down" ? "DOWN " : "LOST ") + (a.seen == null ? "" : clock(Math.max(0, t - a.seen))));
    else {
      lines.push("A" + String(Math.round(alt)).padStart(3, "0") + " G" + speed.toFixed(0).padStart(2, "0"));
      if (active) lines.push("H" + (speed > 0.45 ? three(bearingTo(a.v[0], a.v[1])) : "---") + " 2σ" + (2 * a.sigma).toFixed(1));
      if (active) lines.push(mgrs(...map.site.latLng(n, e), 4).slice(4));
    }
    let left = x + 22,
      top = y - 16;
    const w = 6 + Math.max(...lines.map((l) => l.length)) * 6.6,
      h = lines.length * 12 + 4;
    while (map.hits.some((q) => left < q.left + q.w && left + w > q.left && top < q.top + q.h! && top + h > q.top)) top += 14; // hits here are all tracks, with h
    ctx.fillStyle = active ? "#050506e0" : "#05050699";
    ctx.fillRect(left, top, w, h);
    if (active) {
      ctx.strokeStyle = color + "90";
      ctx.lineWidth = 1;
      ctx.strokeRect(left + 0.5, top + 0.5, w - 1, h - 1);
    }
    lines.forEach((line, k) => text(ctx, line, left + 4, top + 12 + k * 12, k ? "#eaeaeac8" : color, k ? 9.5 : 10.5, k ? 500 : 600));
    map.hits.push({ i, x, y, left, top, w, h });
  }
}
