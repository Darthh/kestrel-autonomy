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

function instruments(f, pitch, roll, { focal, axes }) {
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
  if (f.mission && !f.outcome) {
    const goal = guidance(f);
    if (!goal.over) {
      // Project the physical pad through the same camera basis as the terrain,
      // including any bank and gimbal tilt. Clamp guidance to the visible frame.
      const relative = [pad.x - f.x, pad.y - f.y, f.terrain.ground(pad.x, pad.y) - f.z];
      const dot = (i) => axes[i] * relative[0] + axes[i + 1] * relative[1] + axes[i + 2] * relative[2];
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

export function drawMap(canvas, f, pin = null, brief = false) {
  const c = canvas.getContext("2d"),
    w = canvas.width,
    h = canvas.height;
  const full = !!pin,
    origin = starts[0];
  const goal = guidance(f);
  const size = full
    ? WIDTH
    : brief
      ? 6150
      : f.mission
        ? clamp(goal.range * 4, 105, 1600)
        : nearbyTown(f.x, f.y)
          ? 500
          : 1600;
  const scale = w / size,
    photo = f.terrain.photo;
  const x = (e) => w / 2 + (e - (full ? 0 : brief ? (pad.x + origin.x) / 2 : f.x)) * scale;
  const y = (n) => h / 2 - (n - (full ? 0 : brief ? (pad.y + origin.y) / 2 : f.y)) * scale;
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
    for (let i = 1; i < 10; i++) {
      c.moveTo((i * w) / 10, 0);
      c.lineTo((i * w) / 10, h);
      c.moveTo(0, (i * h) / 10);
      c.lineTo(w, (i * h) / 10);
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
  const span = full ? 5000 : brief ? 250 : size < 300 ? 20 : size < 900 ? 50 : 250;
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
