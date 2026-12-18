import {
  Plains,
  Flight,
  starts,
  sites,
  DEG,
  DT,
  HALF,
  WIDTH,
  cameraPose,
  clamp,
  drones,
  guidance,
  courseLength,
  pad,
} from "./pilot-model.mjs";
import { FlightScene } from "./pilot-scene.js";
import { drawHud, drawMap } from "./pilot-hud.js";
import { distance, clock } from "./geography.mjs";

const $ = (id) => document.getElementById(id);
const screen = $("screen"),
  view = $("landscape");
const keys = new Set(),
  sticks = { turn: 0, lift: 0, forward: 0, right: 0 };
const movement = [
  "KeyW",
  "KeyS",
  "KeyA",
  "KeyD",
  "KeyQ",
  "KeyE",
  "ArrowUp",
  "ArrowDown",
  "ArrowLeft",
  "ArrowRight",
  "Space",
  "ShiftLeft",
  "ShiftRight",
];
let f,
  scene,
  running = false,
  last,
  accumulator = 0,
  frame,
  pin,
  mapLabels,
  audio,
  mapView;
// Gimbal pan (radians, from the nose) and zoom, set with the mouse.
const look = { pan: 0, zoom: 1 };
const modal = () => $("controls").open || $("mapPanel").open || $("brief").open;
const visible = () => !document.hidden && !window.frameElement?.hidden;

function gamepad() {
  if (document.featurePolicy && !document.featurePolicy.allowsFeature("gamepad")) return;
  return Array.from(navigator.getGamepads?.() ?? []).find((pad) => pad?.mapping === "standard");
}
function sample() {
  const pad = gamepad();
  const axis = (i) => {
    const raw = pad?.axes[i] || 0;
    return Math.sign(raw) * Math.max(0, (Math.abs(raw) - 0.1) / 0.9) ** 1.45;
  };
  const pressed = (...codes) => Number(codes.some((code) => keys.has(code)));
  const stick = (channel, digital, analog) => clamp(digital + analog + sticks[channel], -1, 1);
  return {
    forward: stick("forward", pressed("KeyW") - pressed("KeyS"), -axis(3)),
    right: stick("right", pressed("KeyD") - pressed("KeyA"), axis(2)),
    turn: stick("turn", pressed("ArrowRight", "KeyE") - pressed("ArrowLeft", "KeyQ"), axis(0)),
    lift: stick(
      "lift",
      pressed("ArrowUp", "Space") - pressed("ArrowDown", "ShiftLeft", "ShiftRight"),
      -axis(1)
    ),
  };
}
function draw(force = false, input = sticks) {
  if (!scene || !visible() || !view.width) return;
  // A damped camera for the speed-controlled modes. In FPV, pitch and roll are body angles.
  const gust = running ? f.wind * 0.00037 : 0;
  const camera = cameraPose(f, Number($("tilt").value) * DEG, look.pan);
  camera.roll += gust * Math.sin(f.time * 7);
  camera.pitch += gust * Math.sin(f.time * 4.7);
  // At 1× the X10 thermal imager covers 41° diagonally versus 50° on the narrow lens.
  camera.zoom = look.zoom * (f.drone === drones.x10 && screen.dataset.ir ? 1.25 : 1);
  const projection = scene.draw(f, camera);
  drawHud(f, camera.pitch, camera.roll, { ...projection, ...look, yaw: camera.yaw }, input, force);
}
function resize() {
  if (!scene || !screen.clientWidth || !screen.clientHeight) return;
  const w = screen.clientWidth,
    h = screen.clientHeight;
  for (const canvas of [view, $("osd")]) {
    const scale =
      canvas === view
        ? Math.min(devicePixelRatio, 1.5, Math.sqrt(2800000 / (w * h)))
        : Math.min(devicePixelRatio, 2);
    canvas.width = Math.max(1, Math.round(w * scale));
    canvas.height = Math.max(1, Math.round(h * scale));
  }
  draw(true);
}
// Rotor noise is tonal at the blade-pass frequency and its harmonics, over broadband wash.
// Thrust goes with rpm squared, so pitch follows the square root of thrust. Each rotor speeds
// up or slows to tilt the airframe, which beats the four tones against each other. The
// Reaper's constant-speed propeller holds its pitch; torque changes only its loudness.
function sound() {
  const ctx = new AudioContext(),
    out = ctx.createGain(),
    tone = ctx.createBiquadFilter(),
    band = ctx.createBiquadFilter(),
    hiss = ctx.createGain(),
    whine = ctx.createOscillator(),
    whineGain = ctx.createGain(),
    noise = ctx.createBufferSource();
  out.gain.value = 0;
  out.connect(ctx.destination);
  tone.type = "lowpass";
  tone.connect(out);
  const rotors = Array.from({ length: 4 }, () => {
    const osc = ctx.createOscillator(),
      level = ctx.createGain();
    osc.type = "sawtooth";
    level.gain.value = 0.22;
    osc.connect(level).connect(tone);
    osc.start();
    return osc;
  });
  noise.buffer = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
  const white = noise.buffer.getChannelData(0);
  for (let i = 0; i < white.length; i++) white[i] = Math.random() * 2 - 1;
  noise.loop = true;
  band.type = "bandpass";
  band.Q.value = 0.7;
  noise.connect(band).connect(hiss).connect(out);
  noise.start();
  whine.connect(whineGain).connect(out);
  whine.start();
  return { ctx, out, tone, band, hiss, whine, whineGain, rotors };
}
function motor() {
  if (!audio) return;
  const { ctx, out, tone, band, hiss, whine, whineGain, rotors } = audio;
  const d = f.drone,
    now = ctx.currentTime;
  const enabled = running && !f.grounded && $("sound").getAttribute("aria-pressed") === "true";
  out.gain.setTargetAtTime(enabled ? 0.05 : 0, now, 0.08);
  const thrust = Math.max(0.12, f.power),
    lift = Math.sqrt(thrust);
  for (const [i, osc] of rotors.entries()) {
    const tilt = [1, 1, -1, -1][i] * Math.sin(f.pitch) + [1, -1, 1, -1][i] * Math.sin(f.roll);
    const hz = d.turbine
      ? d.tone * (1 + 0.002 * i)
      : d.tone * lift * clamp(1 + 0.3 * tilt, 0.8, 1.25) * (1 + 0.004 * i);
    osc.frequency.setTargetAtTime(hz, now, 0.04);
  }
  tone.frequency.setTargetAtTime(d.turbine ? 650 + 300 * thrust : d.tone * (2.5 + 3 * lift), now, 0.1);
  band.frequency.setTargetAtTime(d.turbine ? 380 : d.tone * 4, now, 0.1);
  hiss.gain.setTargetAtTime((d.turbine ? 0.35 : 0.25) * thrust + 0.012 * f.v, now, 0.1);
  // Turbine whine for the turboprop; electric motor whine for the multirotors.
  whine.frequency.setTargetAtTime(d.turbine ? 3400 : d.tone * 6.5 * lift, now, 0.05);
  whineGain.gain.setTargetAtTime(d.turbine ? 0.03 : 0.018 * thrust, now, 0.1);
}
function tick(now) {
  if (!running) return;
  if (!visible()) return pause();
  const elapsed = Math.max(0, (now - last) / 1000);
  last = now;
  // Do not fly through a long browser stall or a suspended tab.
  if (elapsed > 1) return pause();
  accumulator += elapsed;
  const input = sample();
  const grounded = f.grounded;
  while (accumulator >= DT && !f.outcome) {
    f.step(input);
    accumulator -= DT;
  }
  if (grounded !== f.grounded) status();
  if (f.outcome) {
    accumulator = 0;
    pause();
    $("display").hidden = false;
    $("result").hidden = false;
    const goal = guidance(f);
    const complete = f.mission && goal.complete;
    $("title").textContent = complete
      ? "Mission complete"
      : f.outcome === "Landed" && f.aboveRoof
        ? "Rooftop landing"
        : f.outcome;
    $("report").hidden = !f.mission;
    $("report").textContent = complete
      ? pad.name +
        " · " +
        goal.range.toFixed(1) +
        " m from centre · " +
        Math.abs(f.vz).toFixed(1) +
        " m/s descent"
      : f.outcome === "Landed"
        ? "Outside the pad. Take off again to finish the mission."
        : distance(goal.range) + " from the pad. Try again in Normal for assisted braking.";
    $("summary").textContent =
      clock(f.time) + "  ·  " + distance(f.trip) + " flown  ·  " + f.v.toFixed(1) + " m/s";
    $("continue").hidden = f.outcome !== "Landed" || complete;
    $("run").disabled = true;
    $("again").focus();
    draw(true);
    return;
  }
  draw(false, input);
  motor();
  frame = requestAnimationFrame(tick);
}
function status() {
  screen.classList.toggle("flying", running);
  $("groundCue").hidden = !f.grounded;
  $("cue").hidden = f.grounded || !!f.outcome;
  $("status").textContent = f.outcome
    ? "Stopped"
    : running
      ? f.grounded
        ? "Ground"
        : "Flying"
      : f.time
        ? "Paused"
        : "Ready";
  $("runLabel").textContent = f.outcome ? "Ended" : running ? "Pause" : f.time ? "Resume" : "Fly";
  $("runIcon").setAttribute("href", "assets/icons.svg#player-" + (running ? "pause" : "play"));
}
function fly() {
  if (!f || running || f.outcome || !visible() || modal()) return;
  running = true;
  last = performance.now();
  screen.focus({ preventScroll: true });
  status();
  frame = requestAnimationFrame(tick);
}
function pause() {
  keys.clear();
  for (const key in sticks) sticks[key] = 0;
  if (!running) return;
  running = false;
  cancelAnimationFrame(frame);
  status();
  motor();
  draw(true);
}
function reset(start, height) {
  pause();
  accumulator = 0;
  f.reset(start, height);
  $("run").disabled = false;
  $("result").hidden = true;
  $("again").textContent = f.mission ? "Restart mission" : "Restart flight";
  $("display").hidden = false;
  screen.focus({ preventScroll: true });
  status();
  draw(true);
}
function changeTilt(value) {
  $("tilt").value = value;
  $("tiltValue").textContent = Math.round($("tilt").value) + "°";
  draw(true);
}
function full() {
  const change = document.fullscreenElement
    ? document.exitFullscreen()
    : document.querySelector("main").requestFullscreen();
  change.catch(() => {
    $("expand").title = "Fullscreen unavailable. Use F11 in Chrome.";
  });
}
$("expand").onclick = full;
document.addEventListener("fullscreenchange", () => {
  $("expand").setAttribute("aria-label", document.fullscreenElement ? "Exit fullscreen" : "Enter fullscreen");
  screen.focus({ preventScroll: true });
});
$("run").onclick = () => (running ? pause() : fly());
$("reset").onclick = $("again").onclick = () => reset();
$("continue").onclick = () => {
  f.takeoff();
  $("result").hidden = true;
  $("run").disabled = false;
  status();
  draw(true);
  screen.focus();
};
function selectDrone() {
  f.drone = drones[$("drone").value];
  screen.dataset.drone = $("drone").value;
  const d = f.drone;
  $("spec").textContent =
    d.name +
    " · " +
    d.camera +
    " camera · Normal " +
    d.normal.speed +
    " m/s · Sport " +
    d.sport.speed +
    " m/s · up to " +
    d.zoom +
    "x zoom.";
  $("cameraName").textContent = d.name + "  /  " + d.camera;
  $("avataHelp").hidden = d !== drones.avata;
  $("x10Help").hidden = d !== drones.x10;
  [$("tilt").min, $("tilt").max] = d.tiltRange ?? [-85, 35];
  $("tilt").value = f.mode === "fpv" ? 18 : f.start.rooftop ? -65 : d.angle;
  $("tiltValue").textContent = Math.round($("tilt").value) + "°";
  look.pan = 0;
  look.zoom = 1;
  screen.dataset.ir = d.id === drones.reaper.id ? "wht" : "";
  if (d === drones.x10) updateOptics(1);
}

function updateOptics(zoom) {
  const ir = screen.dataset.ir;
  look.zoom = ir ? clamp(zoom, 1, 16) : clamp(zoom, 0.5, f.drone.zoom);
  for (const button of $("palettes").children) button.setAttribute("aria-pressed", button.value === ir);
  const stops = ir ? [16, 4, 1] : [4.3, 1, 0.5];
  for (const [i, stop] of stops.entries()) {
    const button = $("zoomStops").children[i];
    if (Number(button.value) !== stop) {
      button.value = stop;
      button.textContent = stop + "×";
    }
    button.setAttribute("aria-pressed", look.zoom === stop);
  }
}
// Drag the view to pan and tilt the camera, scroll to zoom, double-click to recentre.
function lookAround(pan, zoom) {
  look.pan = Math.atan2(Math.sin(pan), Math.cos(pan));
  if (zoom !== look.zoom) {
    if (f.drone === drones.x10) updateOptics(zoom);
    else look.zoom = clamp(zoom, 1, f.drone.zoom);
  }
  if (!running) draw(true);
}
function setPalette(ir) {
  screen.dataset.ir = ir;
  if (f.drone === drones.x10) updateOptics(look.zoom);
  if (!running) draw(true);
}
for (const button of $("palettes").children) button.onclick = () => setPalette(button.value);
for (const button of $("zoomStops").children) button.onclick = () => lookAround(look.pan, Number(button.value));
$("shutter").onclick = () => {
  // Redraw before copying the WebGL back buffer, including when paused.
  draw(true);
  const photo = document.createElement("canvas");
  photo.width = view.width;
  photo.height = view.height;
  const ctx = photo.getContext("2d");
  ctx.filter = getComputedStyle(view).filter;
  ctx.drawImage(view, 0, 0);
  const link = document.createElement("a");
  link.download = "kestrel-x10-" + (screen.dataset.ir || "color") + ".png";
  photo.toBlob((blob) => {
    if (!blob) return;
    link.href = URL.createObjectURL(blob);
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  });
};
view.onpointerdown = (e) => {
  if (!scene || e.button !== 0) return;
  view.setPointerCapture(e.pointerId);
  screen.focus({ preventScroll: true });
};
view.onpointermove = (e) => {
  if (!view.hasPointerCapture(e.pointerId)) return;
  const k = 0.18 / Math.sqrt(look.zoom);
  $("tilt").value = +$("tilt").value - e.movementY * k;
  $("tiltValue").textContent = Math.round($("tilt").value) + "°";
  lookAround(look.pan + e.movementX * k * DEG, look.zoom);
};
view.ondblclick = () => scene && lookAround(0, 1);
view.addEventListener(
  "wheel",
  (e) => {
    if (!scene) return;
    e.preventDefault();
    lookAround(look.pan, look.zoom * Math.exp(-e.deltaY * 0.0016));
  },
  { passive: false }
);
$("drone").onchange = () => {
  pause();
  selectDrone();
  reset();
};
$("mode").onchange = () => {
  if (!f) return;
  f.mode = $("mode").value;
  $("vertical").textContent = f.mode === "fpv" ? "Throttle" : "Climb / descend";
  changeTilt(f.mode === "fpv" ? 18 : f.drone.angle);
  screen.focus();
};
$("weather").onchange = () => {
  if (!f) return;
  f.wind = Number($("weather").value);
  screen.focus();
};
$("tilt").oninput = () => changeTilt($("tilt").value);
$("tilt").onchange = () => screen.focus();
$("sound").onclick = () => {
  audio ??= sound();
  audio.ctx.resume();
  const on = $("sound").getAttribute("aria-pressed") !== "true";
  $("sound").setAttribute("aria-pressed", on);
  $("waves").setAttribute("d", on ? "M16 8q4 4 0 8m3-11q7 7 0 14" : "m16 10 5 5m0-5-5 5");
  motor();
  screen.focus();
};

// The overview doubles as a launch selector. Moving a pin never changes the current flight.
function preview() {
  const height = +$("height").value,
    roof = f.terrain.roof(pin.x, pin.y),
    z = roof ?? f.terrain.ground(pin.x, pin.y);
  const obstacle = f.terrain.collision(pin.x, pin.y, z + height + 0.2);
  const invalid = obstacle || (roof == null && !height && f.terrain.land(pin.x, pin.y) === 80);
  $("height").options[0].textContent = roof == null ? "On the ground" : "On the roof";
  $("relocate").disabled = !!invalid;
  $("detail").textContent = invalid
    ? "Choose a clear spot or start higher."
    : (pin.uk ? pin.uk + " · " : "") +
      (roof != null
        ? "Flat roof · " + Math.round(z - f.terrain.ground(pin.x, pin.y)) + " m above ground"
        : "Surface elevation " + Math.round(z) + " m");
  mapLabels = drawMap($("overview"), f, pin, false, mapView);
}
function openMap() {
  if (!scene) return;
  pause();
  pin = f.start;
  mapView = { size: WIDTH, x: 0, y: 0 };
  $("site").value = sites.includes(pin) ? sites.indexOf(pin) : "custom";
  $("height").value = f.height;
  $("mapPanel").showModal();
  preview();
}
$("mapButton").onclick = $("mini").onclick = openMap;
// Map coordinates under the pointer, as offsets from the canvas centre in metres.
function mapPoint(e) {
  const rect = e.currentTarget.getBoundingClientRect();
  const u = (e.clientX - rect.left) / rect.width - 0.5,
    v = (e.clientY - rect.top) / rect.height - 0.5;
  return { u, v, x: mapView.x + u * mapView.size, y: mapView.y - v * mapView.size };
}
$("overview").addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    // Zoom about the pointer: the ground under it stays put.
    const { u, v, x, y } = mapPoint(e);
    const size = clamp(mapView.size * Math.exp(e.deltaY * 0.0015), 1500, WIDTH),
      edge = HALF - size / 2;
    mapView = { size, x: clamp(x - u * size, -edge, edge), y: clamp(y + v * size, -edge, edge) };
    mapLabels = drawMap($("overview"), f, pin, false, mapView);
  },
  { passive: false }
);
$("overview").onclick = (e) => {
  const rect = e.currentTarget.getBoundingClientRect(),
    point = mapPoint(e);
  pin = {
    name: "Custom",
    yaw: 0,
    x: clamp(point.x, -HALF + 1, HALF - 1),
    y: clamp(point.y, -HALF + 1, HALF - 1),
  };
  const x = ((e.clientX - rect.left) * e.currentTarget.width) / rect.width;
  const y = ((e.clientY - rect.top) * e.currentTarget.height) / rect.height;
  const town = mapLabels.find((r) => x >= r.x && x <= r.x + r.width && y >= r.y && y <= r.y + r.height)?.town;
  if (town) pin = sites.find((s) => s.id === town.id);
  $("site").value = town ? sites.indexOf(pin) : "custom";
  preview();
};
const roofs = document.createElement("optgroup");
roofs.label = "Town rooftops";
for (const [i, start] of sites.entries())
  (start.rooftop ? roofs : $("site")).append(new Option(start.name, i));
$("site").append(roofs);
const custom = new Option("Map pin", "custom");
custom.disabled = true;
$("site").add(custom);
$("site").onchange = () => {
  pin = sites[$("site").value];
  preview();
};
$("height").onchange = preview;
$("relocate").onclick = () => {
  $("mapPanel").close();
  f.mission = false;
  const wasRoof = f.start.rooftop;
  reset(pin, Number($("height").value));
  if (pin.rooftop || wasRoof) changeTilt(pin.rooftop && f.height ? -65 : f.drone.angle);
};
$("mission").onclick = $("direction").onclick = () => {
  pause();
  $("startMission").textContent = f.mission && f.time ? "Restart mission" : "Start mission";
  $("routeLength").textContent = distance(courseLength);
  $("estimate").textContent = f.mode === "fpv" ? "Manual" : clock(courseLength / f.drone[f.mode].speed);
  $("free").hidden = !f.mission;
  $("brief").showModal();
  drawMap($("route"), f, null, true);
};
$("startMission").onclick = () => {
  $("brief").close();
  f.mission = true;
  if (f.start.rooftop) changeTilt(f.mode === "fpv" ? 18 : f.drone.angle);
  reset(starts[0], 38);
};
$("free").onclick = () => {
  $("brief").close();
  f.mission = false;
  if (f.outcome) reset();
  else {
    $("again").textContent = "Restart flight";
    draw(true);
    screen.focus();
  }
};
$("help").onclick = () => {
  pause();
  $("controls").showModal();
};
for (const btn of document.querySelectorAll(".close")) btn.onclick = () => btn.closest("dialog").close();
for (const dialog of document.querySelectorAll("dialog")) dialog.onclose = () => screen.focus();

window.addEventListener("keydown", (e) => {
  if (!scene || e.metaKey || e.ctrlKey || e.altKey) return;
  if (modal()) {
    if (e.code === "KeyM" && $("mapPanel").open) $("mapPanel").close();
    if (e.code === "KeyG" && $("brief").open) $("brief").close();
    return;
  }
  if (e.target.matches("select,input") || (e.target.matches("button") && e.code === "Space")) return;
  if (movement.includes(e.code)) {
    e.preventDefault();
    if (f.outcome || (e.repeat && !running)) return;
    keys.add(e.code);
    fly();
    return;
  }
  if (e.repeat && !e.code.startsWith("Bracket")) return;
  switch (e.code) {
    case "KeyP":
      $("run").click();
      break;
    case "KeyR":
      reset();
      break;
    case "KeyF":
      full();
      break;
    case "KeyM":
      openMap();
      break;
    case "KeyG":
      $("mission").click();
      break;
    case "KeyT":
      if (f.drone.thermal) {
        const modes = ["", "wht", "bht"];
        setPalette(modes[(modes.indexOf(screen.dataset.ir) + 1) % modes.length]);
      }
      break;
    case "KeyC":
      lookAround(0, 1);
      break;
    case "Equal":
    case "NumpadAdd":
      lookAround(look.pan, look.zoom * 1.25);
      break;
    case "Minus":
    case "NumpadSubtract":
      lookAround(look.pan, look.zoom / 1.25);
      break;
    case "KeyH":
      $("display").hidden = !$("display").hidden;
      draw(true);
      break;
    case "Slash":
      $("help").click();
      break;
    case "BracketLeft":
      changeTilt(+$("tilt").value - 2);
      break;
    case "BracketRight":
      changeTilt(+$("tilt").value + 2);
      break;
    case "Escape":
      pause();
      break;
    default:
      return;
  }
  e.preventDefault();
});
window.addEventListener("keyup", (e) => keys.delete(e.code));
for (const [id, a, b] of [
  ["leftStick", "turn", "lift"],
  ["rightStick", "right", "forward"],
]) {
  const el = $(id);
  const move = (e) => {
    if (!el.hasPointerCapture(e.pointerId)) return;
    const r = el.getBoundingClientRect();
    sticks[a] = clamp(((e.clientX - r.left) / r.width - 0.5) * 2.4, -1, 1);
    sticks[b] = clamp((0.5 - (e.clientY - r.top) / r.height) * 2.4, -1, 1);
  };
  el.onpointerdown = (e) => {
    if (f.outcome) return;
    el.setPointerCapture(e.pointerId);
    fly();
    move(e);
  };
  el.onpointermove = move;
  el.onlostpointercapture = () => {
    sticks[a] = sticks[b] = 0;
  };
}
function updatePad() {
  $("controller").textContent = gamepad()
    ? "Gamepad connected · Mode 2"
    : "Keyboard and on-screen sticks available";
}
window.addEventListener("gamepadconnected", updatePad);
window.addEventListener("gamepaddisconnected", () => {
  pause();
  updatePad();
});
window.addEventListener("blur", pause);
window.addEventListener("pagehide", pause);
window.frameElement?.addEventListener("pause-flight", pause);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) pause();
});
new ResizeObserver(resize).observe(screen);
function failed(message) {
  $("load").hidden = false;
  $("loadText").textContent = message;
  $("retry").hidden = false;
  $("run").disabled = true;
}
view.addEventListener("webglcontextlost", (e) => {
  e.preventDefault();
  pause();
  failed("Graphics interrupted. Reload the simulator to resume practice.");
});
$("retry").onclick = () => location.reload();
try {
  const [terrain, wasm] = await Promise.all([Plains.load(), window.KestrelLive(), document.fonts.ready]);
  if (!wasm._kl_pilot_reset) throw Error("Refresh the station to load the new flight engine.");
  f = new Flight(wasm, terrain);
  f.mode = $("mode").value;
  f.wind = Number($("weather").value);
  f.mission = true;
  selectDrone();
  f.reset();
  $("again").textContent = "Restart mission";
  scene = new FlightScene(view, terrain);
  $("display").hidden = false;
  for (const id of ["reset", "run", "mapButton", "drone", "mission"]) $(id).disabled = false;
  $("load").hidden = true;
  updatePad();
  resize();
  if (visible() && !modal()) screen.focus({ preventScroll: true });
} catch (e) {
  console.error(e);
  failed("Unable to start flight. " + e.message);
}
