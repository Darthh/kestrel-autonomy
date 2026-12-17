import { WIDTH, HALF, DEG, clamp } from "./pilot-model.mjs";
import { distance, clock } from "./geography.mjs";

const $ = (id) => document.getElementById(id);
const mint = "#a4ffce";
const white = "#fff";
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

function instruments(f, pitch, roll, focal) {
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
  text(0, 0, String(Math.round(heading) % 360).padStart(3, "0") + "°", 17);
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
  tape(-1, f.v, 1, "SPEED", "m/s", Math.round(f.v * 3.6) + " km/h");
  tape(1, f.agl, f.agl > 95 ? 5 : 1, "ALT AGL", "m", signed(Math.abs(f.vz) < 0.05 ? 0 : f.vz, 1) + " m/s");
}

export function drawMap(canvas, f, pin = null) {
  const c = canvas.getContext("2d"),
    w = canvas.width,
    h = canvas.height;
  const full = !!pin,
    size = full ? WIDTH : 1600;
  const scale = w / size,
    photo = f.terrain.photo;
  const x = (e) => w / 2 + (e - (full ? 0 : f.x)) * scale;
  const y = (n) => h / 2 - (n - (full ? 0 : f.y)) * scale;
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
  const span = full ? 5000 : 250;
  c.moveTo(19, h - 24);
  c.lineTo(19 + span * scale, h - 24);
  c.stroke();
  c.fillText(distance(span), 23 + (span * scale) / 2, h - 51);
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
}

let previous = -1;
export function drawHud(f, pitch, roll, focus, input, force) {
  if ($("display").hidden) return;
  instruments(f, pitch, roll, focus);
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
      " m/s. Height above ground " +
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
