// Operator instruments for the selected aircraft: the vehicle status strip (as across the top of
// QGroundControl's fly view), master warning / caution annunciation (red warning, amber caution,
// cyan advisory, as 14 CFR 25.1322 assigns them), and a primary flight display drawn from the
// engine's attitude quaternion.
import { callsign, clock } from "./geography.ts";
import { electric } from "./airframes.ts";
import type { AgentReport, Limits, Recorder } from "./recorder.ts";

const MODE: Record<string, string> = {
  Takeoff: "TAKEOFF",
  Survey: "MISSION",
  Skill: "GUIDED",
  FlyHome: "RTL",
  Land: "LAND",
  LandInPlace: "LAND · EMERG",
};
const three = (deg: number) => String(Math.round(((deg % 360) + 360) % 360) % 360).padStart(3, "0");

export function flightMode(a: Pick<AgentReport, "lost" | "alive" | "outcome" | "behavior">) {
  if (a.lost) return a.alive ? "NO TLM" : a.outcome === "shot_down" ? "DOWN" : "LOST";
  if (a.outcome !== "flying") return "ON GROUND";
  const path = a.behavior.split(" > ");
  if (path.includes("ReturnToHome") && path.at(-1) !== "Land") return "RTL";
  return MODE[path.at(-1)!] || "STANDBY";
}

// Energy drain over the last 30 s of reports, to minutes left (null when not draining).
function minutesLeft(rec: Pick<Recorder, "history">, id: number, k: number) {
  const h = rec.history[id],
    now = h[k],
    then = h[Math.max(0, k - 60)];
  if (!now || !then || now.t - then.t < 10 || now.lost) return null;
  const rate = (then.battery - now.battery) / (now.t - then.t);
  return rate > 1e-5 ? now.battery / rate / 60 : null;
}

export function statusBar(rec: Pick<Recorder, "frames" | "layers" | "history">, k: number, id: number) {
  const f = rec.frames[k],
    a = f.reports[id],
    L: Partial<Limits> = rec.layers.limits || {};
  const [n, e] = a.p,
    range = Math.hypot(n, e);
  const quality = a.lost ? 0 : L.comm_range ? Math.max(0, 1 - range / L.comm_range) : 1;
  const bars = a.lost ? 0 : Math.max(1, Math.ceil(quality * 4));
  const left = minutesLeft(rec, id, k);
  const [wn, we] = a.wind || [0, 0],
    wind = Math.hypot(wn, we);
  const lanes = f.lanes.filter(([owner, done]) => owner === id && done < 0).length;
  const goal = a.goal ? Math.hypot(a.goal[0] - n, a.goal[1] - e) : null;
  const cell = (label: string, value: string, tone = "") =>
    '<span class="cell ' + tone + '"><small>' + label + "</small><b>" + value + "</b></span>";
  const mode = flightMode(a);
  return (
    '<span class="cell who"><i style="--tone:var(--friend)"></i><b>' +
    callsign(id) +
    "</b></span>" +
    cell("MODE", mode, a.lost ? "bad" : mode === "RTL" || mode.startsWith("LAND · ") ? "caution" : "") +
    cell(
      "NAV",
      a.lost ? "—" : (a.gps_used ? (a.gps_checked === 0 ? "GPS UNCHECKED" : "GPS") : a.vo ? "VO" : "INS") + " · 2σ " + (2 * a.sigma).toFixed(1) + " M",
      !a.lost && !a.gps_used ? "caution" : ""
    ) +
    '<span class="cell' +
    (a.lost ? " bad" : "") +
    '"><small>LINK</small><b><span class="bars" aria-label="' +
    bars +
    ' of 4">' +
    [1, 2, 3, 4].map((b) => '<i class="' + (b <= bars ? "on" : "") + '"></i>').join("") +
    "</span> " +
    (a.lost ? "NO LINK" : (range / 1000).toFixed(2) + " KM") +
    "</b></span>" +
    cell(
      electric.has(a.model) ? "BATT" : "FUEL",
      a.lost ? "—" : Math.round(a.battery) + "%" + (left === null ? "" : " · " + Math.round(left) + " MIN"),
      !a.lost && a.battery < (L.battery_reserve ?? 12) + 10 ? "caution" : ""
    ) +
    cell("WIND", a.lost || wind < 0.3 ? "CALM" : three((Math.atan2(-we, -wn) * 180) / Math.PI) + "° / " + wind.toFixed(1)) +
    cell("TASK", f.lanes.length ? lanes + " LANE" + (lanes === 1 ? "" : "S") + (goal === null ? "" : " · WP " + Math.round(goal) + " M") : "SKILL") +
    cell("MET", "T+" + clock(f.t))
  );
}

// Unacknowledged alerts by level, for the master warning and caution lights.
export function annunciation(rec: Pick<Recorder, "frames" | "events">, k: number, ack: Set<string>) {
  const events = rec.events.slice(0, rec.frames[k].eventCount).filter((e) => !ack.has(e.key));
  const count = (level: string) => events.filter((e) => e.level === level).length;
  return { warning: count("Critical"), caution: count("Warning"), advisory: count("Advisory") };
}

const euler = ([w, x, y, z]: number[]) => ({
  roll: Math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
  pitch: Math.asin(Math.max(-1, Math.min(1, 2 * (w * y - z * x)))),
  yaw: Math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)),
});

// A glass-cockpit PFD: horizon and pitch ladder, roll scale, speed and altitude tapes, heading tape.
/** Sets the canvas font to IBM Plex Mono at a pixel size and weight. */
type Mono = (size: number, weight?: number) => string;
/** `angles` are for a flight that has no attitude quaternion. */
export function drawPFD(
  canvas: HTMLCanvasElement,
  a: Pick<AgentReport, "lost" | "velocity"> & Partial<Pick<AgentReport, "seen" | "attitude">>,
  agl: number,
  angles = a.attitude && euler(a.attitude)
) {
  const c = canvas.getContext("2d")!,
    W = canvas.width,
    H = canvas.height;
  c.save();
  c.clearRect(0, 0, W, H);
  c.fillStyle = "#050506";
  c.fillRect(0, 0, W, H);
  const mono: Mono = (size, weight = 500) => (c.font = `${weight} ${size}px "IBM Plex Mono", monospace`);
  if (a.lost || !angles) {
    mono(15);
    c.fillStyle = "#ffb020";
    c.textAlign = "center";
    c.fillText(a.lost ? "NO TELEMETRY · LAST REPORT " + clock(a.seen ?? 0) : "ATTITUDE UNAVAILABLE", W / 2, H / 2);
    c.restore();
    return;
  }
  const { roll, pitch, yaw } = angles;
  const cx = W / 2,
    cy = H / 2 + 2,
    ppd = 5.2; // pixels per degree of pitch
  const deg = (r: number) => (r * 180) / Math.PI;
  // Attitude: sky and ground, rotated by roll and shifted by pitch.
  c.save();
  c.beginPath();
  c.rect(92, 30, W - 184, H - 54);
  c.clip();
  c.translate(cx, cy);
  c.rotate(-roll);
  c.translate(0, deg(pitch) * ppd);
  c.fillStyle = "#1f4a73";
  c.fillRect(-W, -H * 3, W * 2, H * 3);
  c.fillStyle = "#4d3420";
  c.fillRect(-W, 0, W * 2, H * 3);
  c.strokeStyle = "#eaeaea";
  c.lineWidth = 1.5;
  c.beginPath();
  c.moveTo(-W, 0);
  c.lineTo(W, 0);
  c.stroke();
  mono(11);
  c.fillStyle = "#eaeaea";
  c.textAlign = "center";
  for (let p = -90; p <= 90; p += 5) {
    if (!p) continue;
    const y = -p * ppd,
      half = p % 10 ? 18 : 38;
    c.beginPath();
    c.moveTo(-half, y);
    c.lineTo(half, y);
    c.stroke();
    if (!(p % 10)) {
      c.fillText(String(Math.abs(p)), -half - 14, y + 4);
      c.fillText(String(Math.abs(p)), half + 14, y + 4);
    }
  }
  c.restore();
  // Roll scale and pointer.
  c.save();
  c.translate(cx, cy);
  c.strokeStyle = "#eaeaea";
  c.fillStyle = "#eaeaea";
  c.lineWidth = 1.4;
  const radius = H * 0.36;
  c.beginPath();
  c.arc(0, 0, radius, (-150 * Math.PI) / 180, (-30 * Math.PI) / 180);
  c.stroke();
  for (const d of [-60, -45, -30, -20, -10, 0, 10, 20, 30, 45, 60]) {
    const r = ((d - 90) * Math.PI) / 180,
      len = d % 30 ? 7 : 12;
    c.beginPath();
    c.moveTo(Math.cos(r) * radius, Math.sin(r) * radius);
    c.lineTo(Math.cos(r) * (radius + len), Math.sin(r) * (radius + len));
    c.stroke();
  }
  c.rotate(-roll);
  c.beginPath();
  c.moveTo(0, -radius + 2);
  c.lineTo(-7, -radius + 13);
  c.lineTo(7, -radius + 13);
  c.closePath();
  c.fill();
  c.restore();
  // Fixed aircraft reference.
  c.strokeStyle = "#ffb020";
  c.lineWidth = 3.5;
  c.beginPath();
  c.moveTo(cx - 70, cy);
  c.lineTo(cx - 28, cy);
  c.lineTo(cx - 16, cy + 10);
  c.moveTo(cx + 70, cy);
  c.lineTo(cx + 28, cy);
  c.lineTo(cx + 16, cy + 10);
  c.stroke();
  c.fillStyle = "#ffb020";
  c.fillRect(cx - 3, cy - 3, 6, 6);
  // Tapes: ground speed (left) and height above ground (right), heading (top).
  const [vn, ve, vu] = a.velocity || [0, 0, 0];
  const gs = Math.hypot(vn, ve);
  tape(c, mono, 8, 30, 80, H - 66, gs, 1, 5, "GS M/S", true);
  tape(c, mono, W - 88, 30, 80, H - 66, agl, 5, 20, "AGL M", false);
  c.fillStyle = "#050506";
  c.fillRect(92, 0, W - 184, 28);
  mono(11);
  c.textAlign = "center";
  const hdg = (deg(yaw) + 360) % 360,
    span = 60,
    width = W - 184;
  for (let d = Math.floor((hdg - span / 2) / 5) * 5; d <= hdg + span / 2; d += 5) {
    const x = 92 + ((d - (hdg - span / 2)) / span) * width;
    c.fillStyle = "#eaeaea";
    c.fillRect(x, 22, 1, d % 10 ? 4 : 7);
    if (!(d % 15)) c.fillText(({ 0: "N", 90: "E", 180: "S", 270: "W" } as Record<number, string>)[(d + 360) % 360] ?? three(d), x, 16);
  }
  c.fillStyle = "#ffb020";
  c.beginPath();
  c.moveTo(cx, 28);
  c.lineTo(cx - 5, 34);
  c.lineTo(cx + 5, 34);
  c.fill();
  // Vertical speed and the readout line.
  mono(12);
  c.textAlign = "center";
  c.fillStyle = "#eaeaead0";
  c.fillText(
    "HDG " + three(hdg) + "   PITCH " + deg(pitch).toFixed(0) + "°   ROLL " + deg(roll).toFixed(0) + "°   VS " + (vu >= 0 ? "+" : "") + vu.toFixed(1),
    cx,
    H - 6
  );
  c.restore();
}

function tape(
  c: CanvasRenderingContext2D,
  mono: Mono,
  x: number,
  y: number,
  w: number,
  h: number,
  value: number,
  minor: number,
  major: number,
  label: string,
  left: boolean
) {
  const ppu = 34 / minor,
    mid = y + h / 2;
  c.save();
  c.beginPath();
  c.rect(x, y, w, h);
  c.clip();
  c.fillStyle = "#0f0f11";
  c.fillRect(x, y, w, h);
  mono(11);
  c.fillStyle = "#eaeaea";
  c.strokeStyle = "#eaeaea";
  c.textAlign = left ? "right" : "left";
  for (let v = Math.floor((value - (h / 2) / ppu) / minor) * minor; v <= value + (h / 2) / ppu; v += minor) {
    if (v < 0) continue;
    const ty = mid - (v - value) * ppu,
      big = Math.abs(v % major) < 1e-6;
    c.fillRect(left ? x + w - (big ? 12 : 6) : x, ty, big ? 12 : 6, 1);
    if (big) c.fillText(String(Math.round(v)), left ? x + w - 16 : x + 16, ty + 4);
  }
  c.restore();
  c.fillStyle = "#050506";
  c.strokeStyle = "#eaeaea";
  c.lineWidth = 1.2;
  c.fillRect(x + 2, mid - 12, w - 4, 24);
  c.strokeRect(x + 2.5, mid - 11.5, w - 5, 23);
  mono(14, 600);
  c.fillStyle = "#ffffff";
  c.textAlign = "center";
  c.fillText(value.toFixed(value < 100 ? 1 : 0), x + w / 2, mid + 5);
  mono(10);
  c.fillStyle = "#8a8a8a";
  c.fillText(label, x + w / 2, y + h + 13);
}

