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
} from "./pilot-model.ts";
import type { CameraPose, DroneName, FlightMode, MapLabel, PilotWasm, Site, Sticks } from "./pilot-model.ts";
import { FlightScene, prepare } from "./pilot-scene.ts";
import { drawHud, drawMap, target, zoomSmall } from "./pilot-hud.ts";
import { assist } from "./pilot-kestrel.ts";
import { wheeled, zoomMap } from "./compass.ts";
import type { MapView } from "./compass.ts";
import { distance, clock } from "./geography.ts";
import { AGAIN, countdown } from "./touchdown.ts";
import { burst } from "./explosion.ts";

// pilot.html has every id looked up here.
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const screen = $("screen"),
  view = $<HTMLCanvasElement>("landscape");
const keys = new Set(),
  sticks: Sticks = { turn: 0, lift: 0, forward: 0, right: 0 };
const movement = [
  "KeyW",
  "KeyS",
  "KeyA",
  "KeyD",
  "KeyQ",
  "KeyE",
  "ArrowLeft",
  "ArrowRight",
  "Space",
  "ShiftLeft",
  "ShiftRight",
];
let f: Flight<Plains>,
  scene: FlightScene | undefined,
  running = false,
  /** In flight, held back until the buildings below arrive. */
  held = false,
  last: number,
  accumulator = 0,
  frame: number,
  filling = 0,
  pin: Site,
  mapLabels: MapLabel[] | undefined,
  audio: ReturnType<typeof sound> | undefined,
  mapView: MapView;
// Gimbal pan (radians, from the nose) and zoom, set with the mouse.
const look = { pan: 0, zoom: 1 };
/** Kestrel at the controls, once the page has loaded. */
let assistant: ReturnType<typeof assist> | undefined;
/** Where a throttle that stays put stands, and how many times faster than real time the flight runs. */
let throttle = 0,
  pace = 1;
/** How the infrared picture shows heat: in white or in black. */
let hot = "wht";
/** The share of the pixels along each side that is drawn, and how many more pictures came late than in time. */
let sharp = 1,
  late = 0;
/** Pixels to a unit of slope in the last picture, and its axes: what the camera's cross lies on follows from them. */
let shown = { yaw: 0, focal: 1, axes: [0, 0, 0, 0, 0, 0, 0, 0, 0] };
const modal = () =>
  $<HTMLDialogElement>("controls").open || $<HTMLDialogElement>("mapPanel").open || $<HTMLDialogElement>("brief").open;
const visible = () => !document.hidden && !(window.frameElement as HTMLElement | null)?.hidden;

// Chrome's Permissions Policy API, missing from the DOM typings.
type PolicyDocument = Document & { featurePolicy?: { allowsFeature(feature: string): boolean } };
function gamepad() {
  if (
    (document as PolicyDocument).featurePolicy &&
    !(document as PolicyDocument).featurePolicy!.allowsFeature("gamepad")
  )
    return;
  return Array.from(navigator.getGamepads?.() ?? []).find((pad) => pad?.mapping === "standard");
}
function sample() {
  const pad = gamepad();
  const axis = (i: number) => {
    const raw = pad?.axes[i] || 0;
    return Math.sign(raw) * Math.max(0, (Math.abs(raw) - 0.1) / 0.9) ** 1.45;
  };
  const pressed = (...codes: string[]) => Number(codes.some((code) => keys.has(code)));
  const stick = (channel: keyof Sticks, digital: number, analog: number) => clamp(digital + analog + sticks[channel], -1, 1);
  return {
    forward: stick("forward", pressed("KeyW") - pressed("KeyS"), -axis(3)),
    right: stick("right", pressed("KeyD") - pressed("KeyA"), axis(2)),
    turn: stick("turn", pressed("ArrowRight") - pressed("ArrowLeft"), axis(0)),
    lift: stick(
      "lift",
      pressed("KeyQ", "Space") - pressed("KeyE", "ShiftLeft", "ShiftRight"),
      -axis(1)
    ),
  };
}
function draw(force = false, input = sticks) {
  if (!scene || !visible() || !view.width) return;
  if (f.wreck) {
    scene.infrared = false;
    onlooker ??= fromOutside(f.wreck);
    scene.draw(...onlooker);
    return;
  }
  // A damped camera for the speed-controlled modes. In FPV, pitch and roll are body angles.
  const gust = running ? f.wind * 0.00037 : 0;
  if (f.strike?.tracking) follow();
  const camera = cameraPose(f, Number($<HTMLInputElement>("tilt").value) * DEG, look.pan);
  camera.roll += gust * Math.sin(f.time * 7);
  camera.pitch += gust * Math.sin(f.time * 4.7);
  camera.zoom = look.zoom;
  scene.infrared = f.drone === drones.vbat && !!screen.dataset.ir;
  shown = { ...scene.draw(f, camera), yaw: camera.yaw };
  const late = drawHud(f, camera.pitch, camera.roll, { ...shown, ...look, throttle }, input, force);
  // A paused view still fills in the towns and streets that are being built.
  if ((scene.pending || late) && !running) refill();
}
/** Where the last crash is seen from. */
let onlooker: ReturnType<typeof fromOutside> | undefined;
/** What an onlooker sees of the crash: from behind it if nothing stands in between there, or else from the next best side or height. */
function fromOutside({ at: [x, y, z] }: NonNullable<typeof f.wreck>): [Flight<Plains>, CameraPose] {
  const away = 14 + 95 * burst(f.drone.span ?? 0.5),
    aim = z + 0.16 * away;
  const places = [0.22, 0.6, 1.2, 2.5].flatMap((high) =>
    [0.5, -0.5, 1.3, -1.3, 2.2, -2.2, Math.PI].map((turn) => {
      const yaw = f.yaw + turn,
        [east, north] = [x - away * Math.sin(yaw), y - away * Math.cos(yaw)];
      return { yaw, x: east, y: north, z: Math.max(z + high * away, f.terrain.ground(east, north) + 4) };
    })
  );
  const clear = (eye: (typeof places)[number]) =>
    Array.from({ length: 20 }, (_, i) => i / 22).every((k) => {
      const at = [eye.x + (x - eye.x) * k, eye.y + (y - eye.y) * k, eye.z + (aim - eye.z) * k] as const;
      return !f.terrain.collision(...at) && at[2] > f.terrain.ground(at[0], at[1]) + 1;
    });
  const { yaw, ...eye } = places.find(clear) ?? places.at(-1)!;
  // The flight as it would be there.
  return [Object.create(f, Object.getOwnPropertyDescriptors(eye)), { yaw, roll: 0, pitch: Math.atan2(aim - eye.z, away), zoom: 1.3 / f.drone.lens }];
}
/** Turn the gimbal to the launcher. */
function follow() {
  const { x, y } = f.strike!;
  look.pan = Math.atan2(x - f.x, y - f.y) - f.yaw;
  // Leave room above it for the rocket, then for the smoke.
  setTilt(Math.atan2(f.terrain.ground(x, y) + 14 - f.z, Math.hypot(x - f.x, y - f.y)) / DEG);
}
/** Mark what the camera's cross lies on for HIMARS. */
function mark() {
  const { strike } = f;
  if (!strike || strike.phase !== "search" || f.outcome) return;
  const point = target(f, shown.axes);
  strike.mark(point, point ? (9.3 * shown.focal) / point.range : 0);
  if (strike.tracking) {
    // Show about 190 m of ground round the launcher, at the speed of life.
    look.zoom = clamp((look.zoom * point!.range * view.clientWidth) / shown.focal / 190, 1, f.drone.zoom);
    setPace(1);
  }
  draw(true);
}
/** Keep the place that the camera's cross lies on. */
function ping() {
  const point = f.outcome ? null : target(f, shown.axes);
  if (!point) return;
  f.pings.push(point);
  draw(true);
}
/** Change to the infrared picture, or back to daylight. */
function sense(infrared: boolean) {
  screen.dataset.ir = infrared && f.drone.thermal ? hot : "";
  $("camera").setAttribute("aria-pressed", String(!screen.dataset.ir));
  $("infrared").setAttribute("aria-pressed", String(!!screen.dataset.ir));
  draw(true);
}
function setPace(value: number) {
  pace = value;
  $<HTMLSelectElement>("pace").value = String(value);
}
function refill() {
  filling ||= requestAnimationFrame(() => {
    filling = 0;
    if (!running) draw(true);
  });
}
/** Show what has just been loaded. In flight the next picture does. */
function arrived() {
  if (running || !scene) return;
  if ($<HTMLDialogElement>("mapPanel").open) preview();
  if ($<HTMLDialogElement>("brief").open) drawMap($<HTMLCanvasElement>("route"), f, shown, null, true);
  refill();
}
function resize() {
  if (!scene || !view.clientWidth || !view.clientHeight) return;
  const w = view.clientWidth,
    h = view.clientHeight;
  // The SHARK map occupies a full column. Keep the same metres per pixel on both axes.
  const inset = $<HTMLCanvasElement>("inset");
  inset.height = f.drone === drones.shark && inset.clientWidth
    ? Math.round(inset.width * inset.clientHeight / inset.clientWidth) : 296;
  for (const canvas of [view, $<HTMLCanvasElement>("osd")]) {
    const scale =
      canvas === view
        ? Math.min(devicePixelRatio, 1.5, Math.sqrt(2600000 / (w * h))) * sharp
        : Math.min(devicePixelRatio, 2);
    canvas.width = Math.max(1, Math.round(w * scale));
    canvas.height = Math.max(1, Math.round(h * scale));
  }
  draw(true);
  if ($<HTMLDialogElement>("mapPanel").open) drawOverview();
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
  const enabled = running && !f.grounded && !f.wreck && $("sound").getAttribute("aria-pressed") === "true";
  out.gain.setTargetAtTime(enabled ? 0.025 : 0, now, 0.08);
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
function tick(now: number) {
  if (!running) return;
  if (!visible()) return pause();
  const elapsed = Math.max(0, (now - last) / 1000);
  last = now;
  // Do not fly through a long browser stall or a suspended tab.
  if (elapsed > 1 && !f.wreck) return pause();
  accumulator += Math.min(elapsed, 1) * pace;
  // A graphics card that cannot keep up gets fewer pixels, until it can. Some phones show no more than 30 pictures a second to save power.
  late = Math.max(0, late + (elapsed > 0.036 ? 1 : -1));
  if (late > 45 && sharp > 0.5) {
    late = 0;
    sharp *= 0.85;
    resize();
  }
  const input = sample(),
    touched = Object.values(input).some((v) => Math.abs(v) > 0.2);
  if (f.drone.throttle) input.forward = throttle = clamp(throttle + input.forward * elapsed, 0, 1);
  const grounded = f.grounded;
  // Hover rather than fly through buildings that are still on their way.
  const wait = !f.terrain.built(f.x, f.y, 400);
  if (wait) accumulator = 0;
  if (wait !== held) {
    held = wait;
    status();
  }
  const { strike } = f,
    before = strike && [strike.arrived, strike.phase].join();
  while (accumulator >= DT && (!f.outcome || f.wreck)) {
    const hands = assistant?.input(DT, touched);
    f.step(hands ?? input);
    // The throttle stays where Kestrel leaves it.
    if (hands && f.drone.throttle) throttle = clamp(hands.forward, 0, 1);
    accumulator -= DT;
  }
  // Back to the speed of life where there is something to do or to see.
  if (strike && before !== [strike.arrived, strike.phase].join()) setPace(1);
  if (strike?.tracking && strike.left < -14) {
    strike.tracking = false;
    look.pan = 0;
    look.zoom = 1;
    setTilt(f.drone.angle);
  }
  if (grounded !== f.grounded) {
    const range = guidance(f).range;
    $("groundCue").textContent = `Landed${f.aboveRoof ? " on the roof" : ""}${f.mission && !strike && range > pad.radius ? `, ${distance(range)} from the pad` : ""}. Press Q or lift the left stick to take off.`;
    status();
  }
  if (f.wreck) {
    if (f.wreck.since >= AGAIN) return restart();
    if ($("crash").hidden) {
      $("crash").hidden = false;
      $("why").textContent = f.outcome;
      $("display").hidden = true;
      screen.dataset.crashed = "";
      setPace(1);
      status();
    }
    const text = countdown(f.wreck.since);
    if ($("countdown").textContent !== text) $("countdown").textContent = text;
  } else if (f.outcome) {
    accumulator = 0;
    pause();
    $("display").hidden = false;
    $("result").hidden = false;
    $("report").textContent = strike
      ? `Buk destroyed near ${strike.area.name}. It took ${clock(strike.marked)} to find and mark. The V-BAT lands itself at ${pad.name}.`
      : `${pad.name} · ${guidance(f).range.toFixed(1)} m from centre · ${f.touch.toFixed(1)} m/s descent`;
    $("summary").textContent = clock(f.time) + "  ·  " + distance(f.trip) + " flown";
    $<HTMLButtonElement>("run").disabled = true;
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
  $("status").textContent = f.outcome
    ? f.wreck ? "Crashed" : "Mission complete"
    : running
      ? held
        ? "Loading"
        : f.grounded
          ? "Ground"
          : "Flying"
      : f.time
        ? "Paused"
        : "Ready";
  $("runLabel").textContent = f.outcome && !f.wreck ? "Ended" : running ? "Pause" : f.time ? "Resume" : "Fly";
  $("runIcon").setAttribute("href", "assets/icons.svg#player-" + (running ? "pause" : "play"));
}
function fly() {
  if (!f || running || (f.outcome && !f.wreck) || !visible() || modal()) return;
  running = true;
  last = performance.now();
  screen.focus({ preventScroll: true });
  status();
  frame = requestAnimationFrame(tick);
}
function pause() {
  keys.clear();
  for (const key in sticks) sticks[key as keyof Sticks] = 0;
  if (!running) return;
  running = false;
  cancelAnimationFrame(frame);
  status();
  motor();
  draw(true);
}
function reset(start?: Site, height?: number) {
  pause();
  accumulator = 0;
  if (f.strike) {
    // Another launcher, somewhere else, unless this one was only shown in the briefing or the V-BAT was lost before it found it.
    if (f.time && !(f.wreck && f.strike.phase === "search")) f.seek();
    const { x, y } = f.strike.area;
    start = { ...pad, yaw: Math.atan2(x - pad.x, y - pad.y) / DEG };
    look.pan = 0;
    look.zoom = 1;
    if (f.mode !== "fpv") setTilt(f.drone.angle);
  }
  throttle = f.drone.throttle ? 1 : 0;
  setPace(1);
  f.reset(start, height);
  $<HTMLButtonElement>("run").disabled = false;
  $("result").hidden = $("crash").hidden = true;
  onlooker = undefined;
  delete screen.dataset.crashed;
  $("groundCue").textContent = "Press Q or lift the left stick to take off.";
  $("again").textContent = f.mission ? "Restart mission" : "Restart flight";
  $("display").hidden = false;
  screen.focus({ preventScroll: true });
  status();
  draw(true);
}
/** Begin again. After a crash the flight goes on by itself. */
function restart() {
  const crashed = !!f.wreck;
  reset();
  if (crashed) fly();
}
/** Start the mission of the chosen drone: the V-BAT's strike, or the landing that the others practise. */
function begin() {
  f.mission = true;
  if (f.drone !== drones.vbat) f.seek(false);
  else if (!f.strike) f.seek();
  reset(starts[0], 38);
}
function setTilt(value: number | string) {
  $<HTMLInputElement>("tilt").value = String(value);
  $("tiltValue").textContent = Math.round(+$<HTMLInputElement>("tilt").value) + "°";
}
function changeTilt(value: number | string) {
  if (f.strike) f.strike.tracking = false;
  setTilt(value);
  draw(true);
}
function full() {
  const change = document.fullscreenElement
    ? document.exitFullscreen()
    : document.querySelector("main")!.requestFullscreen();
  change.catch(() => {
    $("expand").title = "Fullscreen unavailable. Use F11 in Chrome.";
  });
}
$("expand").onclick = full;
document.addEventListener("fullscreenchange", () => {
  $("expand").setAttribute("aria-label", document.fullscreenElement ? "Exit fullscreen" : "Enter fullscreen");
  screen.focus({ preventScroll: true });
});
$<HTMLButtonElement>("run").onclick = () => (running ? pause() : fly());
$("reset").onclick = $("again").onclick = restart;
function selectDrone() {
  f.drone = drones[$<HTMLSelectElement>("drone").value as DroneName];
  screen.dataset.drone = $<HTMLSelectElement>("drone").value;
  const d = f.drone;
  $("spec").textContent =
    d.name +
    " · " +
    d.camera +
    " · Normal " +
    d.normal.speed +
    " m/s · Sport " +
    d.sport.speed +
    " m/s · up to " +
    d.zoom +
    "x zoom.";
  $("cameraName").textContent = d.name + "  /  " + d.camera;
  $("sharkHelp").hidden = d !== drones.shark;
  $("hornetHelp").hidden = d !== drones.hornet;
  $("vbatHelp").hidden = d !== drones.vbat;
  setTilt(f.mode === "fpv" ? 18 : f.start.rooftop ? -65 : d.angle);
  look.pan = 0;
  look.zoom = 1;
  if (d === drones.shark) updateStops();
  $("ahead").textContent = d.throttle ? "Faster, slower" : "Forward, back";
  $<HTMLButtonElement>("infrared").disabled = !d.thermal;
  $("infrared").title = d.thermal ? "Infrared picture (I)" : "This drone has no infrared camera";
  hot = "wht";
  sense(d.id === drones.reaper.id);
}
function updateStops() {
  for (const button of $("sharkStops").children as HTMLCollectionOf<HTMLButtonElement>)
    button.setAttribute("aria-pressed", String(Number(button.value) === look.zoom));
}
// Drag the view to pan and tilt the camera, scroll to zoom, double-click to recentre.
function lookAround(pan: number, zoom: number) {
  if (f.strike && pan !== look.pan) f.strike.tracking = false;
  look.pan = Math.atan2(Math.sin(pan), Math.cos(pan));
  if (zoom !== look.zoom) {
    look.zoom = clamp(zoom, 1, f.drone.zoom);
    if (f.drone === drones.shark) updateStops();
  }
  if (!running) draw(true);
}
for (const button of $("sharkStops").children as HTMLCollectionOf<HTMLButtonElement>) button.onclick = () => lookAround(look.pan, Number(button.value));
view.onpointerdown = (e) => {
  if (!scene || e.button !== 0) return;
  view.setPointerCapture(e.pointerId);
  screen.focus({ preventScroll: true });
};
view.onpointermove = (e) => {
  if (!view.hasPointerCapture(e.pointerId)) return;
  const k = f.drone === drones.vbat ? 0.09 / look.zoom : 0.18 / Math.sqrt(look.zoom);
  if (f.strike && e.movementY) f.strike.tracking = false;
  setTilt(+$<HTMLInputElement>("tilt").value - e.movementY * k);
  lookAround(look.pan + e.movementX * k * DEG, look.zoom);
};
const recentre = () => {
  lookAround(0, 1);
  if (f.drone === drones.vbat) changeTilt(f.drone.angle);
};
view.ondblclick = () => scene && recentre();
view.addEventListener(
  "wheel",
  (e) => {
    if (!scene) return;
    e.preventDefault();
    lookAround(look.pan, look.zoom * Math.exp(-e.deltaY * 0.0016));
  },
  { passive: false }
);
$<HTMLSelectElement>("drone").onchange = () => {
  pause();
  selectDrone();
  if (f.mission) begin();
  else reset();
};
$<HTMLSelectElement>("mode").onchange = () => {
  if (!f) return;
  f.mode = $<HTMLSelectElement>("mode").value as FlightMode;
  $("vertical").textContent = f.mode === "fpv" ? "Throttle" : "Climb, descend";
  changeTilt(f.mode === "fpv" ? 18 : f.drone.angle);
  screen.focus();
};
$<HTMLSelectElement>("weather").onchange = () => {
  if (!f) return;
  f.wind = Number($<HTMLSelectElement>("weather").value);
  screen.focus();
};
$<HTMLSelectElement>("pace").onchange = () => {
  pace = Number($<HTMLSelectElement>("pace").value);
  screen.focus();
};
$<HTMLSelectElement>("hour").onchange = () => {
  scene!.setHour(Number($<HTMLSelectElement>("hour").value));
  draw(true);
  screen.focus();
};
// A press of the button that is on already looks ahead again.
const daylight = () => (screen.dataset.ir ? sense(false) : recentre());
for (const [id, act] of Object.entries({ camera: daylight, infrared: () => sense(!screen.dataset.ir), ping, mark }))
  $(id).onclick = () => {
    act();
    screen.focus();
  };
// After a click the keys belong to the drone again.
$("guide").onclick = (e) => e.detail && screen.focus();
$<HTMLInputElement>("tilt").oninput = () => changeTilt($<HTMLInputElement>("tilt").value);
$<HTMLInputElement>("tilt").onchange = () => screen.focus();
$("sound").onclick = () => {
  audio ??= sound();
  audio.ctx.resume();
  const on = $("sound").getAttribute("aria-pressed") !== "true";
  $("sound").setAttribute("aria-pressed", String(on));
  $("waves").setAttribute("d", on ? "M16 8q4 4 0 8m3-11q7 7 0 14" : "m16 10 5 5m0-5-5 5");
  motor();
  screen.focus();
};

// The overview doubles as a launch selector. Moving a pin never changes the current flight.
const overview = $<HTMLCanvasElement>("overview");
function drawOverview() {
  overview.classList.toggle("zoomed", mapView.size < WIDTH);
  mapLabels = drawMap(overview, f, shown, pin, false, mapView);
}
function preview() {
  const height = +$<HTMLSelectElement>("height").value,
    roof = f.terrain.roof(pin.x, pin.y),
    z = roof ?? f.terrain.ground(pin.x, pin.y);
  const here = f.terrain.built(pin.x, pin.y);
  const obstacle = f.terrain.collision(pin.x, pin.y, z + height + 0.2);
  const invalid = obstacle || (roof == null && !height && f.terrain.land(pin.x, pin.y) === 80);
  $<HTMLSelectElement>("height").options[0].textContent = roof == null ? "On the ground" : "On the roof";
  $<HTMLButtonElement>("relocate").disabled = !here || !!invalid;
  $("detail").textContent = !here
    ? "Loading the buildings here…"
    : invalid
      ? "Choose a clear spot or start higher."
      : (pin.uk ? pin.uk + " · " : "") +
        (roof != null
          ? "Flat roof · " + Math.round(z - f.terrain.ground(pin.x, pin.y)) + " m above ground"
          : "Surface elevation " + Math.round(z) + " m");
  drawOverview();
}
function openMap() {
  if (!scene) return;
  pause();
  pin = f.start;
  mapView = { size: WIDTH, x: 0, y: 0 };
  $<HTMLSelectElement>("site").value = String(sites.includes(pin) ? sites.indexOf(pin) : "custom");
  $<HTMLSelectElement>("height").value = String(f.height);
  $<HTMLDialogElement>("mapPanel").showModal();
  preview();
}
$("mapButton").onclick = $("enlarge").onclick = openMap;
const small = (by: number) => {
  zoomSmall(f, by);
  draw(true);
};
$("mini").addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    if (scene) small(wheeled(e));
  },
  { passive: false }
);
/** Zoom the overview about a point, or about the pin. */
function zoomOverview(by: number, u = clamp((pin.x - mapView.x) / mapView.size, -0.5, 0.5), v = clamp((mapView.y - pin.y) / mapView.size, -0.5, 0.5)) {
  mapView = zoomMap(mapView, by, u, v, 1500, [WIDTH, WIDTH]);
  drawOverview();
}
for (const [box, zoom] of [[$("mini"), small], [$("mapPanel"), zoomOverview]] as const)
  for (const button of box.querySelectorAll<HTMLButtonElement>(".zoom button"))
    button.onclick = () => {
      zoom(Number(button.value));
      if (box === $("mini")) screen.focus();
    };
// Offsets in canvas widths and the corresponding ground coordinates in metres.
function mapPoint(e: MouseEvent) {
  const rect = overview.getBoundingClientRect();
  const u = (e.clientX - rect.left) / rect.width - 0.5,
    v = (e.clientY - rect.top) / rect.height - 0.5;
  return { u, v, x: mapView.x + u * mapView.size, y: mapView.y - v * mapView.size };
}
overview.addEventListener(
  "wheel",
  (e) => {
    e.preventDefault();
    const { u, v } = mapPoint(e);
    zoomOverview(wheeled(e), u, v);
  },
  { passive: false }
);
let dragX = 0, dragY = 0, panned = false;
overview.onpointerdown = (e) => {
  if (!e.isPrimary || e.button !== 0) return;
  overview.setPointerCapture(e.pointerId);
  dragX = e.clientX;
  dragY = e.clientY;
  panned = false;
};
overview.onpointermove = (e) => {
  if (!overview.hasPointerCapture(e.pointerId) || !e.isPrimary) return;
  const dx = e.clientX - dragX, dy = e.clientY - dragY;
  if (!panned && Math.hypot(dx, dy) < 5) return; // A little movement still counts as a tap.
  panned = true;
  dragX = e.clientX;
  dragY = e.clientY;
  if (mapView.size === WIDTH) return;
  const metres = mapView.size / overview.clientWidth;
  mapView.x -= dx * metres;
  mapView.y += dy * metres;
  zoomOverview(1, 0, 0);
};
overview.onpointerup = (e) => {
  if (!e.isPrimary || !overview.hasPointerCapture(e.pointerId) || panned) return;
  const point = mapPoint(e);
  pin = {
    name: "Custom",
    yaw: 0,
    x: clamp(point.x, -HALF + 1, HALF - 1),
    y: clamp(point.y, -HALF + 1, HALF - 1),
  };
  const x = (point.u + 0.5) * overview.width;
  const y = (point.v + 0.5) * overview.height;
  // The map is drawn before it can be clicked.
  const town = mapLabels!.find((r) => x >= r.x && x <= r.x + r.width && y >= r.y && y <= r.y + r.height)?.town;
  if (town) pin = sites.find((s) => s.id === town.id)!;
  $<HTMLSelectElement>("site").value = String(town ? sites.indexOf(pin) : "custom");
  preview();
};
const roofs = document.createElement("optgroup");
roofs.label = "Town rooftops";
for (const [i, start] of sites.entries())
  (start.rooftop ? roofs : $<HTMLSelectElement>("site")).append(new Option(start.name, String(i)));
$<HTMLSelectElement>("site").append(roofs);
const custom = new Option("Map pin", "custom");
custom.disabled = true;
$<HTMLSelectElement>("site").add(custom);
$<HTMLSelectElement>("site").onchange = () => {
  pin = sites[Number($<HTMLSelectElement>("site").value)];
  preview();
};
$<HTMLSelectElement>("height").onchange = preview;
$<HTMLButtonElement>("relocate").onclick = () => {
  $<HTMLDialogElement>("mapPanel").close();
  f.mission = false;
  f.seek(false);
  const wasRoof = f.start.rooftop;
  reset(pin, Number($<HTMLSelectElement>("height").value));
  if (pin.rooftop || wasRoof) changeTilt(pin.rooftop && f.height ? -65 : f.drone.angle);
};
$("mission").onclick = $("direction").onclick = () => {
  pause();
  $("startMission").textContent = f.mission && f.time ? "Restart mission" : "Start mission";
  const strike = f.drone === drones.vbat;
  $("landBrief").hidden = strike;
  $("strikeBrief").hidden = !strike;
  $("briefTitle").textContent = strike ? "Find the Buk" : "Land at " + pad.name;
  const length = f.strike ? Math.hypot(f.strike.area.x - pad.x, f.strike.area.y - pad.y) : strike ? NaN : courseLength;
  $("routeLength").textContent = length ? distance(length) + (strike ? " each way" : "") : "About 24 km each way";
  $("estimate").textContent = f.mode === "fpv" ? "Manual" : clock((length || 24000) / f.drone[f.mode].speed);
  $("extentName").textContent = strike ? "Search area" : "Pad diameter";
  $("extent").textContent = strike ? "2.4 km across" : "24 m";
  $("free").hidden = !f.mission;
  $<HTMLDialogElement>("brief").showModal();
  drawMap($<HTMLCanvasElement>("route"), f, shown, null, true);
};
$("startMission").onclick = () => {
  $<HTMLDialogElement>("brief").close();
  if (f.start.rooftop) changeTilt(f.mode === "fpv" ? 18 : f.drone.angle);
  begin();
  if (f.strike) fly();
};
$("free").onclick = () => {
  $<HTMLDialogElement>("brief").close();
  f.mission = false;
  f.seek(false);
  if (f.outcome) reset();
  else {
    $("again").textContent = "Restart flight";
    draw(true);
    screen.focus();
  }
};
$("help").onclick = () => {
  pause();
  $<HTMLDialogElement>("controls").showModal();
};
for (const btn of document.querySelectorAll<HTMLButtonElement>(".close")) btn.onclick = () => btn.closest("dialog")!.close();
for (const dialog of document.querySelectorAll("dialog"))
  dialog.onclose = () => {
    screen.focus();
    if (f.wreck) fly();
  };

window.addEventListener("keydown", (e) => {
  if (!scene || e.metaKey || e.ctrlKey || e.altKey) return;
  if (modal()) {
    if (e.code === "KeyM" && $<HTMLDialogElement>("mapPanel").open) $<HTMLDialogElement>("mapPanel").close();
    if (e.code === "KeyG" && $<HTMLDialogElement>("brief").open) $<HTMLDialogElement>("brief").close();
    if (/^(Equal|NumpadAdd|Minus|NumpadSubtract)$/.test(e.code) && $<HTMLDialogElement>("mapPanel").open) zoomOverview(/Equal|Add/.test(e.code) ? 0.7 : 1 / 0.7);
    return;
  }
  if ((e.target as Element).matches("select,input") || ((e.target as Element).matches("button,summary") && /^(Space|Enter)$/.test(e.code)))
    return;
  if (movement.includes(e.code)) {
    e.preventDefault();
    if (f.outcome || (e.repeat && !running)) return;
    keys.add(e.code);
    fly();
    return;
  }
  if (e.repeat && !e.code.startsWith("Bracket")) return;
  switch (e.code) {
    case "Enter":
      $<HTMLButtonElement>("run").click();
      break;
    case "KeyP":
      ping();
      break;
    case "KeyR":
      restart();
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
    case "KeyI":
      sense(!screen.dataset.ir);
      break;
    case "KeyB":
      hot = hot === "wht" ? "bht" : "wht";
      sense(!!screen.dataset.ir);
      break;
    case "KeyC":
      daylight();
      break;
    case "KeyX":
      mark();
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
      changeTilt(+$<HTMLInputElement>("tilt").value - 2);
      break;
    case "BracketRight":
      changeTilt(+$<HTMLInputElement>("tilt").value + 2);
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
] satisfies [string, keyof Sticks, keyof Sticks][]) {
  const el = $(id);
  const move = (e: PointerEvent) => {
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
window.addEventListener("blur", () => f?.wreck || pause());
window.addEventListener("pagehide", pause);
window.frameElement?.addEventListener("pause-flight", pause);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) pause();
  else if (f?.wreck) fly();
  else if (!running) draw(true); // a page opened in the background has not drawn anything yet
});
new ResizeObserver(resize).observe(view);
function failed(message: string) {
  $("load").hidden = false;
  $("loadText").textContent = message;
  $("retry").hidden = false;
  $<HTMLButtonElement>("run").disabled = true;
}
view.addEventListener("webglcontextlost", (e) => {
  e.preventDefault();
  pause();
  failed("Graphics interrupted. Reload the simulator to resume practice.");
});
$("retry").onclick = () => location.reload();
try {
  const graphics = prepare(view);
  const [terrain, wasm] = await Promise.all([Plains.load($<HTMLSelectElement>("drone").value === "vbat" ? pad : starts[0]), window.KestrelLive() as Promise<KestrelModule & PilotWasm>, document.fonts.ready]);
  if (!wasm._kl_flight_new) throw Error("Refresh the station to load the new flight engine.");
  terrain.engine = wasm;
  $<HTMLDetailsElement>("guide").open = matchMedia("(min-width:1001px) and (min-height:761px)").matches;
  f = new Flight(wasm, terrain);
  f.mode = $<HTMLSelectElement>("mode").value as FlightMode;
  f.wind = Number($<HTMLSelectElement>("weather").value);
  selectDrone();
  begin();
  scene = new FlightScene(graphics, terrain);
  terrain.arrived = arrived;
  $("display").hidden = false;
  for (const id of ["reset", "run", "mapButton", "drone", "mission", "pace", "hour"]) $<HTMLButtonElement | HTMLSelectElement>(id).disabled = false;
  $("load").hidden = true;
  updatePad();
  assistant = assist({
    flight: () => f,
    fly,
    steady() {
      if (f.mode !== "fpv") return;
      $<HTMLSelectElement>("mode").value = "normal";
      $("mode").dispatchEvent(new Event("change"));
    },
    setPace: (times) => (setPace(times), times),
  });
  resize();
  if (visible() && !modal()) screen.focus({ preventScroll: true });
  // The photographed sky and ground follow once there is something to fly over. The flight does without them.
  scene.dress(arrived).catch(console.warn);
  // The strike needs explaining. The landing that the other drones practise does not.
  if (f.strike) $("mission").click();
} catch (e) {
  console.error(e);
  failed("Unable to start flight. " + (e as Error).message);
}
