import {
  WIDTH,
  HALF,
  DEG,
  clamp,
  pad,
  starts,
  drones,
  guidance,
  places,
  nearbyTown,
  mgrs,
} from "./pilot-model.mjs";
import { distance, clock } from "./geography.mjs";

const $ = (id) => document.getElementById(id);
const mint = "#a4ffce";
const white = "#fff";
const gold = "#ffcd59";
const signed = (x, digits = 0) => {
  const value = Number(x.toFixed(digits));
  return (value > 0 ? "+" : "") + value.toFixed(digits);
};
const bearing = (rad) => (((rad / DEG) % 360) + 360) % 360;
const mono = (px) => "500 " + px + 'px "IBM Plex Mono",monospace';
const label = (id, value) => {
  const el = $(id);
  if (el.textContent !== value) el.textContent = value;
};

// Where the optical axis meets the ground, refined over the terrain under the ray.
export function target(f, axes) {
  const up = axes[8];
  if (up > -0.01) return null;
  let t = (f.z - f.terrain.ground(f.x, f.y)) / -up;
  for (let i = 0; i < 6; i++) t = (f.z - f.terrain.ground(f.x + axes[6] * t, f.y + axes[7] * t)) / -up;
  if (!(t > 0 && t < 30000)) return null;
  return { x: f.x + axes[6] * t, y: f.y + axes[7] * t, z: f.z + up * t, range: t };
}

function instruments(f, pitch, roll, { focal, axes, zoom = 1, pan = 0, yaw = f.yaw }) {
  const canvas = $("osd"),
    ctx = canvas.getContext("2d");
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
  function line(x, y, x2, y2, color = white, size = 1.5) {
    ctx.lineWidth = size;
    ctx.strokeStyle = color;
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }
  function text(x, y, str, size = 13, color = white) {
    ctx.font = mono(size);
    ctx.fillStyle = color;
    ctx.fillText(str, x, y);
  }
  // Horizontal heading tape in grid degrees, wrapped continuously at north.
  const heading = bearing(f.yaw);
  const top = h < 475 ? 22 : 37 * scale;
  const speed = Math.round(f.v * 3.6) + " km/h";
  const climb = signed(Math.abs(f.vz) < 0.05 ? 0 : f.vz, 1) + " m/s";
  const left = small ? 48 : Math.max(86, w * 0.085);
  const hdg = String(Math.round(heading) % 360).padStart(3, "0") + "°";
  // Project a world direction through the same banked camera as the terrain.
  function project(east, north, up) {
    const dot = (i) => axes[i] * east + axes[i + 1] * north + axes[i + 2] * up;
    const depth = dot(6);
    return depth > 0 ? [(focal * dot(0)) / depth, (-focal * dot(3)) / depth] : null;
  }
  if (f.mission && !f.outcome) {
    const goal = guidance(f);
    if (!goal.over) {
      const [dx, dy] = project(pad.x - f.x, pad.y - f.y, f.terrain.ground(pad.x, pad.y) - f.z) ?? [
        Math.sign(goal.turn || 1) * w, 0,
      ];
      // Keep the off-screen arrows clear of the X10 camera buttons.
      let span = w * 0.32;
      if (f.drone === drones.x10) span = clamp(cx - $("palettes").getBoundingClientRect().right - 18, 20, span);
      const k = Math.max(1, Math.abs(dx) / span, Math.abs(dy) / (h * 0.28));
      const a = k > 1 ? Math.atan2(dy, dx) - Math.PI / 2 : 0;
      ctx.save();
      ctx.translate(cx + dx / k, cy + dy / k);
      ctx.rotate(a);
      ctx.scale(scale, scale);
      ctx.shadowBlur = 4;
      if (k === 1) {
        const gap = Math.hypot(dx, dy) < 55 * scale ? 56 : 18;
        const topClearance = f.drone === drones.avata && h <= 360 && w >= 480 ? 18 : h < 475 ? 83 : 130;
        if (cy + dy - gap * scale < topClearance) {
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
  if (f.drone === drones.reaper) return reaper();
  if (f.drone === drones.mavic) return mavic();
  if (f.drone === drones.kolibri) return kolibri();
  if (f.drone === drones.avata) return avata();
  if (f.drone === drones.x10) return x10();
  if (zoom > 1.01 || Math.abs(pan) > 0.01)
    text(cx, cy + (small ? 40 : 64), zoom.toFixed(1) + "x   PAN " + signed(pan / DEG) + "°", 12, "#ffffffd0");

  // Goggles 3. The flight path circle follows velocity independently of camera pan.
  function avata() {
    const size = clamp(Math.min(w / 65, h / 30), Math.min(w / 25, 14), 24);
    const edge = Math.max(14, w * 0.065);
    const base = h - clamp(h * 0.06, 24, 56);
    const height = f.z - f.homeZ;
    function read(x, y, str, factor = 1, color = white) {
      ctx.font = "italic 700 " + size * factor + "px Barlow,sans-serif";
      ctx.fillStyle = color;
      ctx.fillText(str, x, y);
    }
    const path = f.v > 0.5 ? project(f.vx, f.vy, f.vz) : [0, 0];
    if (path) {
      ctx.strokeStyle = white;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(cx + path[0], cy + path[1], size * 0.78, 0, Math.PI * 2);
      ctx.stroke();
    }
    if (f.home > 2) {
      const east = f.start.x - f.x, north = f.start.y - f.y;
      const home = project(east, north, -height);
      if (home && Math.abs(home[0]) < w * 0.45)
        read(cx + home[0], cy + clamp(home[1], -h * 0.32, h * 0.32), "H");
      else if (Math.sin(Math.atan2(east, north) - yaw) < 0) read(edge, cy, "‹ H");
      else read(w - edge, cy, "H ›");
    }
    // Gimbal scale, with the slider on the commanded mount angle even in FPV.
    const x = w * (h < 360 ? 0.73 : 0.83), y = h * 0.46, length = Math.min(h * 0.37, 280);
    const [lo, hi] = f.drone.tiltRange;
    const tick = (a) => y + length * (0.5 - (a - lo) / (hi - lo));
    for (let a = lo; a <= hi; a += 5) {
      const half = a % 20 ? 1 : 4;
      line(x - half, tick(a), x + half, tick(a), "#ffffffd9", 1.2);
    }
    const tilt = Number($("tilt").value);
    ctx.beginPath();
    ctx.arc(x, tick(tilt), size * 0.34, 0, 2 * Math.PI);
    ctx.fillStyle = white;
    ctx.fill();
    read(x - 1.6 * size, tick(tilt), signed(tilt) + "°", 0.84);
    if (zoom > 1 || Math.abs(pan) > 0.01)
      read(x, y - length / 2 - size, zoom.toFixed(1) + "×  " + signed(pan / DEG) + "°", 0.82);

    ctx.save();
    ctx.translate(edge + size, base);
    ctx.transform(1, 0, -0.19, 1, 0, 0);
    ctx.fillRect(-size, -size * 0.82, size * 2, size * 1.64);
    ctx.restore();
    const mode = f.mode === "fpv" ? "FPV" : f.mode[0].toUpperCase();
    read(edge + size, base, mode, mode === "FPV" ? 0.9 : 1.4, "#13232e");
    const altitude = edge + size * 4.7, range = edge + size * 10;
    read(altitude, base - size * 0.55, climb, 0.78);
    read(altitude, base + size * 0.53, "H " + height.toFixed(1) + "m");
    read(range, base - size * 0.55, f.v.toFixed(1) + " m/s", 0.78);
    read(range, base + size * 0.53, "D " + distance(f.home));
    if (f.agl < 10 || f.aboveRoof) {
      const clearance = (f.aboveRoof ? "ROOF " : "↓ ") + f.agl.toFixed(1) + "m";
      read(tiny ? cx : edge + size * 15.2, tiny ? base - size * 3 : base, clearance, 0.85);
    }
    const battery = w - edge - size * (tiny ? 5.4 : 10.4);
    ctx.strokeStyle = white;
    ctx.lineWidth = 1.6;
    ctx.strokeRect(battery - size * 1.25, base - size * 0.65, size * 2.5, size * 1.3);
    line(battery + size * 1.4, base - size * 0.26, battery + size * 1.4, base + size * 0.26);
    read(battery, base, Math.ceil(f.battery) + "%", 0.8, f.battery < 20 ? gold : white);
    read(battery + size * 3.8, base, clock(f.time));
    if (!tiny) read(w - edge - size * 1.4, base, hdg);
  }

  // X10 Flight Deck single-camera view, with the map inset and touch controls in HTML.
  function x10() {
    const size = clamp(Math.min(w / 68, h / 29), 14, 22);
    const r = size * 1.07, x = Math.max(12, w * 0.028) + r, y = r + (h < 400 ? 7 : 16);
    const start = -Math.PI / 2;
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#ffffff6b";
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = f.battery < 20 ? gold : "#51f59b";
    ctx.beginPath();
    ctx.arc(x, y, r, start, start + Math.PI * 2 * f.battery / 100);
    ctx.stroke();
    ctx.font = "700 " + size * 0.82 + "px Barlow,sans-serif";
    ctx.fillStyle = white;
    ctx.fillText(Math.ceil(f.battery), x, y);
    const fields = [
      [f.aboveRoof ? "ROOF" : "AGL", f.agl.toFixed(1) + " m"],
      ["HOME", distance(f.home)],
      ["SPEED", f.v.toFixed(1) + " m/s"],
      ["CLIMB", climb],
      ["HEADING", hdg],
      ["TILT", signed(pitch / DEG) + "°"],
    ];
    const count = tiny ? 3 : w < 680 ? 4 : 6;
    const gap = Math.min(size * 5.2, (w - x - r - (tiny ? 92 : 154)) / count);
    for (let i = 0; i < count; i++) {
      const [name, value] = fields[i];
      const px = x + r + gap * (i + 0.56);
      text(px, y - size * 0.56, name, Math.max(10, size * 0.58));
      ctx.font = "600 " + size + "px Barlow,sans-serif";
      ctx.fillText(value, px, y + size * 0.42);
    }
    const lens = ir === "wht" ? "WHITE HOT" : ir ? "BLACK HOT"
      : zoom < 1 ? "SURROUND" : zoom < 4.3 ? "NARROW" : "TELE";
    ctx.textAlign = "right";
    const right = w - x + r;
    text(right, y - size * 0.56, tiny ? lens : "VT300-Z  /  " + lens, Math.max(10, size * 0.62));
    ctx.font = "700 " + size + "px Barlow,sans-serif";
    ctx.fillStyle = "#ffda58";
    ctx.fillText(zoom.toFixed(1) + "×", right, y + size * 0.44);
    for (const s of [-1, 1]) {
      line(cx + 5 * s, cy, cx + 12 * s, cy, white, 2);
      line(cx, cy + 5 * s, cx, cy + 12 * s, white, 2);
    }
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
    function strip(x, side, value, span, minor, major, name) {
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
    const ex = w * 0.1,
      ey = (deg) => T + ((60 - deg) / 180) * (B - T) * 0.8;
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
    // Camera heading tape along the top.
    const hdg = bearing(yaw);
    for (let d = Math.ceil(hdg - 30); d <= hdg + 30; d++) {
      const x = cx + (d - hdg) * (w * 0.006);
      if (d % 5 === 0) line(x, h * 0.025, x, h * 0.025 + (d % 10 ? 6 : 11), green, 1.4);
      if (d % 30 === 0) {
        const b = (d + 360) % 360;
        text(x, h * 0.06, b % 90 ? String(b / 10).padStart(2, "0") : "NESW"[b / 90], size, green);
      }
    }
    text(cx, h * 0.1, "LASER SAFE", size * 1.1, green);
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
      text(w * 0.88, h * 0.9 + size * 2.6, "BRG " + String(Math.round(hdg)).padStart(3, "0"), size, white);
    }
    // Engine gauges: arc dials with green readout boxes.
    const gauges = [
      ["SEGT", Math.round(420 + 160 * clamp(f.power, 0, 1.4)), clamp(f.power / 1.4, 0, 1)],
      ["TRQ", Math.round(28 + 40 * clamp(f.power - 1 + f.v / 90, 0, 1.6)) + "%", clamp(f.power - 0.6, 0, 1)],
      ["FUEL", Math.round(f.battery * 39), f.battery / 100],
    ];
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
      top,
      (ir ? "IR · " + (ir === "bht" ? "BLACK HOT" : "WHITE HOT") : zoom < 7 ? "WIDE" : "ZOOM") +
        "   " +
        zoom.toFixed(1) +
        "x",
      size * 1.1
    );
    text(cx, top + size * 1.6, "N " + String(Math.round(bearing(yaw))).padStart(3, "0") + "°", size, "#ffffffc0");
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
    const gx = Math.max(40, w * 0.035),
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
    const osd = (x, y, str, s = size, color = white) => {
      ctx.font = "700 " + s + 'px "IBM Plex Mono",monospace';
      ctx.letterSpacing = s * 0.45 + "px";
      ctx.lineWidth = 3;
      ctx.strokeStyle = "#000";
      ctx.strokeText(str, x, y);
      ctx.fillStyle = color;
      ctx.fillText(str, x, y);
      ctx.letterSpacing = "0px";
    };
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
    osd(cx, h * 0.92, f.drone.callsign, size * 1.15);
    const fiber = f.drone.spool - f.home;
    osd(cx, h * 0.08, "FBR " + (fiber / 1000).toFixed(1) + "KM", size, fiber < 2000 ? "#ffd24a" : white);
    ctx.textAlign = "left";
    osd(w * 0.05, h * 0.08, (6 * f.voltage).toFixed(1) + "V", size);
    osd(w * 0.05, h * 0.68, f.grounded ? "DISARM" : "ARM", size);
    osd(w * 0.05, cy, Math.round(f.v * 3.6) + "KM/H", size);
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
    text(cx, top, hdg, 18 * scale);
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
    ctx.translate(cx, top);
    ctx.rotate(roll);
    for (let j = -6; j <= 6; j++) {
      if (Math.abs(j) < 2 || tiny) continue;
      line(j * 14, -2, j * 14, j % 3 ? 4 : 9, amber);
    }
    ctx.restore();
    text(cx, top, hdg, 17 * scale, amber);
    for (const s of [-1, 1]) {
      const x = s < 0 ? left : w - left;
      text(x, cy - 24, s < 0 ? "GROUND" : f.aboveRoof ? "ROOF" : "AGL", 12 * scale, amber);
      text(x, cy, s < 0 ? f.v.toFixed(1) + " m/s" : f.agl.toFixed(1) + " m", 17 * scale);
      text(x, cy + 21, s < 0 ? speed : climb, 13 * scale);
    }
    if (!small) text(cx, cy + 81, "CAM " + signed(pitch / DEG) + "°", 12, amber);
    return;
  }
  const range = tiny ? 0 : small ? 15 : 31;
  const px = tiny ? 0 : Math.min(w * 0.006, 7.8) * scale;
  ctx.save();
  ctx.translate(cx, top);
  ctx.scale(scale, scale);
  for (let i = Math.ceil(heading - range); i <= Math.floor(heading + range); i++) {
    const x = (i - heading) * px;
    if (Math.abs(x) < 46) continue;
    ctx.globalAlpha = clamp((range - Math.abs(i - heading)) / 5, 0, 1);
    if (i % 2 === 0) line(x, 16, x, i % 10 ? 11 : 6);
    if (i % 10 === 0) {
      const b = (i + 360) % 360;
      text(x, -6, b % 90 ? String(b).padStart(3, "0") : "NESW"[b / 90], 14);
    }
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#09151599";
  ctx.fillRect(-30, -14, 60, 28);
  text(0, 0, hdg, 17);
  line(-6, 18, 0, 23, mint, 2);
  line(0, 23, 6, 18, mint, 2);
  ctx.restore();

  // Actual level line follows the optical axis, independent of gimbal angle.
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(-roll);
  const horizon = Math.tan(pitch) * focal;
  const arm = Math.min(w * 0.214, h * 0.43);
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

  function tape(side, value, step, name, unit, extra) {
    const left = side < 0;
    ctx.save();
    ctx.translate(left ? Math.max(48, w * 0.086) : w - Math.max(48, w * 0.086), cy);
    ctx.scale(scale, scale);
    const radius = Math.min(138, (h * 0.203) / scale);
    if (!tiny && h > 350) {
      const x = -side * 49;
      for (let i = Math.max(0, Math.floor(value / step) - 12); i <= value / step + 12; i++) {
        const y = (value / step - i) * 12;
        if (Math.abs(y) > radius) continue;
        ctx.globalAlpha = clamp((radius - Math.abs(y)) / 38, 0, 1);
        line(x, y, x - side * (i % 5 ? 7 : 15), y, white, 1.35);
        if (i % 5 === 0 && Math.abs(y) > 67) text(x + side * 21, y, i * step, 12);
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

export function drawMap(canvas, f, pin = null, brief = false, view = { size: WIDTH, x: 0, y: 0 }) {
  const c = canvas.getContext("2d"),
    w = canvas.width,
    h = canvas.height;
  const full = !!pin,
    origin = starts[0];
  const goal = guidance(f);
  const size = full
    ? view.size
    : brief
      ? 6150
      : f.mission
        ? clamp(goal.range * 4, 105, 1600)
        : nearbyTown(f.x, f.y)
          ? 500
          : 1600;
  const scale = w / size,
    photo = f.terrain.photo;
  const x = (e) => w / 2 + (e - (full ? view.x : brief ? (pad.x + origin.x) / 2 : f.x)) * scale;
  const y = (n) => h / 2 - (n - (full ? view.y : brief ? (pad.y + origin.y) / 2 : f.y)) * scale;
  const square = size > 15000 ? 5000 : 1000;
  c.fillStyle = "#151619";
  c.fillRect(0, 0, w, h);
  c.save();
  c.filter = "brightness(1.45) saturate(.82)";
  const res = photo.width / WIDTH;
  c.drawImage(
    photo,
    (-x(-HALF) / scale) * res,
    (-y(HALF) / scale) * res,
    size * res,
    (h / scale) * res,
    0,
    0,
    w,
    h
  );
  c.restore();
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
  const span = full ? square : brief ? 250 : size < 300 ? 20 : size < 900 ? 50 : 250;
  c.moveTo(19, h - 24);
  c.lineTo(19 + span * scale, h - 24);
  c.stroke();
  c.fillText(distance(span), 23 + (span * scale) / 2, h - 51);
  const labels = [];
  if (full) {
    c.font = mono(21);
    // Labels can move around the settlement point. Keep the dot fixed on the
    // projected coordinates and make both the name and marker selectable.
    for (const town of places) {
      const tx = x(town.x),
        ty = y(town.y);
      if (tx < 0 || tx > w || ty < 0 || ty > h) continue;
      const width = c.measureText(town.name).width + 14;
      const options = [];
      for (const dy of [0, -34, 34, -68, 68])
        for (const sign of [1, -1]) {
          const l = tx + (sign > 0 ? 14 : -14 - width),
            b = ty + dy - 16;
          if (l < 0 || l + width > w || b < 0 || b + 32 > h) continue;
          const overlap = labels.some(
            (r) => r.x < l + width + 1 && r.x + r.width > l - 1 && r.y < b + 32 && r.y + r.height > b
          );
          const hides = places.some(
            (t) => t !== town && x(t) > l - 12 && x(t) < l + width + 12 && Math.abs(y(t) - b - 16) < 28
          );
          options.push({ l, b, sign, penalty: Math.abs(dy) + 1000 * Number(overlap) + 500 * Number(hides) });
        }
      if (!options.length) continue;
      const { l, b, sign } = options.sort((a, b) => a.penalty - b.penalty)[0];
      const ink = town.id === origin.id || town.id === pad.id ? mint : gold;
      c.strokeStyle = ink;
      c.lineWidth = 2;
      c.beginPath();
      c.moveTo(tx, ty);
      c.lineTo(tx + sign * 16, b + 16);
      c.stroke();
      labels.push(
        { town, x: l, y: b, width, height: 32 },
        { town, x: tx - 14, y: ty - 14, width: 28, height: 28 }
      );
      c.fillStyle = "#0b100ee6";
      c.fillRect(l, b, width, 32);
      c.fillStyle = ink;
      c.fillRect(tx - 8, ty - 8, 16, 16);
      c.fillStyle = white;
      c.textAlign = "left";
      c.fillText(town.name, l + 7, b + 16);
    }
    c.textAlign = "center";
  }
  if (brief || (f.mission && !full)) {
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
      c.textAlign = "left";
      c.fillText(pad.name, x(pad.x) + 30, y(pad.y));
      c.textAlign = "right";
      c.fillText(origin.name, x(origin.x) - 32, y(origin.y));
      c.fillStyle = mint;
      c.beginPath();
      c.arc(x(origin.x), y(origin.y), 15, 0, 2 * Math.PI);
      c.fill();
      c.restore();
      return;
    }
  }
  c.strokeStyle = mint;
  c.beginPath();
  for (const [e, n] of f.path) c.lineTo(x(e), y(n));
  c.lineTo(x(f.x), y(f.y));
  c.stroke();
  const mark = (point, col, value) => {
    c.fillStyle = col;
    c.beginPath();
    c.arc(x(point.x), y(point.y), 18, 0, 2 * Math.PI);
    c.fill();
    c.fillStyle = "#060909";
    c.fillText(value, x(point.x), y(point.y));
  };
  if (f.home * scale > 31) mark(f.start, white, "H");
  c.save();
  c.translate(x(f.x), y(f.y));
  c.rotate(f.yaw);
  c.beginPath();
  c.moveTo(0, -25);
  c.lineTo(18, 18);
  c.lineTo(0, 11);
  c.lineTo(-18, 18);
  c.closePath();
  c.fillStyle = mint;
  c.fill();
  c.strokeStyle = "#04100d";
  c.lineWidth = 3;
  c.stroke();
  c.restore();
  if (pin) mark(pin, "#ff8459", "+");
  c.restore();
  return labels;
}

let previous = -1;
export function drawHud(f, pitch, roll, projection, input, force) {
  if ($("display").hidden) return;
  instruments(f, pitch, roll, projection);
  for (const [id, x, y] of [
    ["leftStick", input.turn, input.lift],
    ["rightStick", input.right, input.forward],
  ]) {
    const dot = $(id).firstElementChild;
    const k = 42 / Math.max(1, Math.hypot(x, y));
    dot.style.left = 50 + k * x + "%";
    dot.style.top = 50 - k * y + "%";
  }
  if (!force && f.time >= previous && f.time - previous < 0.09) return;
  previous = f.time;
  const place = places.find((p) => Math.hypot(p.x - f.x, p.y - f.y) < 450);
  label("locality", (place?.name ?? "Kharkiv Oblast") + ", Ukraine");
  $("direction").hidden = !f.mission || !!f.outcome;
  if (f.mission) {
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
  if ($("mini").offsetWidth) drawMap($("inset"), f);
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
}
