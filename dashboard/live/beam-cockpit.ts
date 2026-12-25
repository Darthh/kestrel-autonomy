// The controls round a flight over KestrelBeam: the hangar to pick from, keys, sticks and gamepad, and the instruments.
import { aircraftFlag, countries, hangarOrder, loadModels, models, origins, previewModel, specs } from "./airframes.ts";
import { FlightSound } from "./beam-audio.ts";
import { Chase, Craft, Flight } from "./beam-flight.ts";
import type { Input, World } from "./beam-flight.ts";
import type { BeamScene, Shot } from "./beam-scene.ts";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const KEYS = new Set(["KeyW", "KeyA", "KeyS", "KeyD", "KeyQ", "KeyE", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space", "ShiftLeft", "ShiftRight"]);

export class Cockpit {
  declare scene: BeamScene;
  declare world: World;
  declare craft: Craft;
  flight: Flight | null = null;
  chase: Chase | null = null;
  /** Where the flight began, to go back there. */
  start: { place: [number, number]; yaw: number } = { place: [0, 0], yaw: 0 };
  pick = "mavic3";
  declare begin: () => { place: [number, number]; yaw: number };
  declare changed: () => void;
  sound = new FlightSound();
  keys = new Set<string>();
  sticks: Input = { forward: 0, right: 0, turn: 0, lift: 0 };

  /** `begin` says where a new flight starts, and `changed` runs when one starts or ends. */
  constructor(scene: BeamScene, world: World, begin: Cockpit["begin"], changed: () => void) {
    Object.assign(this, { scene, world, begin, changed, craft: new Craft(scene) });
    this.hangar();
    addEventListener("keydown", (e) => this.key(e));
    addEventListener("keyup", (e) => this.keys.delete(e.code));
    addEventListener("blur", () => this.keys.clear());
    $("eye").onclick = () => this.look();
    $("again").onclick = () => this.restart();
    $("swap").onclick = () => this.choose();
    $("sound").onclick = () => {
      this.sound.enabled = !this.sound.enabled;
      $("sound").setAttribute("aria-pressed", String(this.sound.enabled));
      this.sound.sync();
    };
    document.addEventListener("visibilitychange", () => this.sound.sync());
    new IntersectionObserver(([entry]) => {
      this.sound.visible = entry.isIntersecting;
      this.sound.sync();
    }).observe($("city"));
    $("leave").onclick = () => this.leave();
    this.stick($("stick-left"), "turn", "lift");
    this.stick($("stick-right"), "right", "forward");
  }

  hangar() {
    const list = $("aircraft"), dialog = $<HTMLDialogElement>("hangar");
    for (const { id } of hangarOrder(Object.keys(models).map((id) => ({ id })))) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.id = id;
      button.innerHTML = aircraftFlag(id) + models[id];
      button.onclick = () => this.show(id);
      button.ondblclick = () => {
        dialog.close();
        void this.fly();
      };
      list.append(button);
    }
    dialog.addEventListener("submit", (e) => {
      if (e.submitter?.getAttribute("value") === "fly") void this.fly();
    });
  }
  choose() {
    this.keys.clear();
    $<HTMLDialogElement>("hangar").showModal();
    this.show(this.flight?.id ?? this.pick);
  }
  /** Show one aircraft of the hangar, turning slowly. */
  show(id: string) {
    this.pick = id;
    for (const button of $("aircraft").querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.id === id));
      if (button.dataset.id === id) button.scrollIntoView({ block: "center" });
    }
    const [cost, speed, height, range] = specs[id];
    $("picked").textContent = models[id];
    $("picked-facts").textContent = `${countries[origins[id]]} · up to ${speed} · ceiling ${height} · range ${range} · ${cost}`;
    const canvas = $<HTMLCanvasElement>("preview"),
      still = matchMedia("(prefers-reduced-motion:reduce)").matches;
    const turn = (now: number) => {
      if (this.pick !== id || !$<HTMLDialogElement>("hangar").open) return;
      previewModel(canvas, id, 2.5 + (still ? 0 : now / 4000), 0.4, now / 1000);
      requestAnimationFrame(turn);
    };
    canvas.getContext("2d")!.clearRect(0, 0, canvas.width, canvas.height);
    loadModels(() => {}, [id]).then(() => requestAnimationFrame(turn), () => ($("picked-facts").textContent = "This aircraft did not load. Pick another."));
  }

  async fly() {
    const id = this.pick;
    this.sound.start();
    this.say("Preparing " + models[id]);
    $("flight").hidden = false;
    // Not once another was picked meanwhile, or Leave was pressed.
    const wanted = () => this.craft.id === id && !$("flight").hidden;
    try {
      await this.craft.load(id);
    } catch (error) {
      if (!wanted()) return;
      this.say((error as Error).message);
      if (!this.flight) {
        this.sound.stop();
        $("flight").hidden = true;
      }
      return;
    }
    if (!wanted()) return;
    if (!this.flight) this.start = this.begin();
    else this.start = { place: [this.flight.p[0], this.flight.p[1]], yaw: this.flight.yaw };
    this.restart(id);
    this.changed();
  }
  /** Begin again, in the aircraft that is flying and not one only looked at in the hangar. */
  restart(id = this.flight!.id) {
    this.flight = this.craft.flight = new Flight(id, this.world, this.start.place, this.start.yaw);
    const was = this.chase;
    this.chase = new Chase(this.flight);
    this.look(!!was?.first);
    const touch = matchMedia("(pointer:coarse)").matches;
    if (this.flight.hovers) this.say(touch ? "Right stick to fly · left stick to climb and turn" : "W A S D to fly · arrows to climb and turn");
    else this.say(touch ? "Right stick to bank and set the speed · left stick to climb and dive" : "W and S set the speed · A and D bank · up and down climb and dive");
  }
  look(first = !this.chase?.first) {
    if (!this.chase) return;
    this.craft.hidden = this.chase.first = first;
    $("eye").textContent = this.chase.first ? "Third person" : "First person";
    $("sight").hidden = !this.chase.first;
  }
  leave() {
    this.sound.stop();
    $("flight").hidden = true;
    this.changed();
    this.flight = this.chase = this.craft.flight = null;
    this.keys.clear();
  }
  said = 0;
  say(text: string) {
    $("advice").textContent = text;
    $("advice").hidden = false;
    clearTimeout(this.said);
    this.said = window.setTimeout(() => ($("advice").hidden = true), 7000);
  }

  key(e: KeyboardEvent) {
    if (!this.flight || e.ctrlKey || e.metaKey || e.altKey || $<HTMLDialogElement>("hangar").open) return;
    if (KEYS.has(e.code)) this.keys.add(e.code);
    else if (e.repeat) return;
    else if (e.code === "KeyC") this.look();
    else if (e.code === "KeyR") this.restart();
    else if (e.code === "KeyH") this.choose();
    else if (e.code === "Escape") this.leave();
    else return;
    e.preventDefault();
    // Space would press the button that has the focus.
    if (document.activeElement instanceof HTMLButtonElement) document.activeElement.blur();
  }
  /** A thumb stick on a touch screen, for two of the axes. */
  stick(pad: HTMLElement, across: keyof Input, up: keyof Input) {
    const knob = pad.firstElementChild as HTMLElement;
    const set = (x: number, y: number) => {
      const reach = Math.max(1, Math.hypot(x, y));
      [this.sticks[across], this.sticks[up]] = [x / reach, -y / reach];
      knob.style.transform = `translate(${(x / reach) * 36}px,${(y / reach) * 36}px)`;
    };
    const point = (e: PointerEvent) => {
      const box = pad.getBoundingClientRect();
      set((e.clientX - box.left - box.width / 2) / 44, (e.clientY - box.top - box.height / 2) / 44);
    };
    pad.addEventListener("pointerdown", (e) => {
      pad.setPointerCapture(e.pointerId);
      point(e);
    });
    pad.addEventListener("pointermove", (e) => pad.hasPointerCapture(e.pointerId) && point(e));
    for (const type of ["pointerup", "pointercancel"] as const) pad.addEventListener(type, () => set(0, 0));
  }
  /** Keys, sticks and gamepad together, laid out as in the Drone Simulator. */
  sample(): Input {
    const pad = [...(navigator.getGamepads?.() ?? [])].find((g) => g?.connected && g.axes.length > 3);
    const axis = (i: number) => {
      const raw = pad?.axes[i] ?? 0;
      return Math.sign(raw) * Math.max(0, (Math.abs(raw) - 0.1) / 0.9) ** 1.45;
    };
    const held = (...codes: string[]) => Number(codes.some((code) => this.keys.has(code)));
    const both = (channel: keyof Input, keys: number, analog: number) => clamp(keys + analog + this.sticks[channel], -1, 1);
    return {
      forward: both("forward", held("KeyW") - held("KeyS"), -axis(3)),
      right: both("right", held("KeyD") - held("KeyA"), axis(2)),
      turn: both("turn", held("ArrowRight", "KeyE") - held("ArrowLeft", "KeyQ"), axis(0)),
      lift: both("lift", held("ArrowUp", "Space") - held("ArrowDown", "ShiftLeft", "ShiftRight"), -axis(1)),
    };
  }

  /** Fly on by `dt` seconds and say how to film it. */
  frame(dt: number, aspect: number): Shot {
    const flight = this.flight!,
      input = $<HTMLDialogElement>("hangar").open ? { forward: 0, right: 0, turn: 0, lift: 0 } : this.sample(),
      steps = Math.max(1, Math.round(dt * 120));
    const flying = !flight.crashed;
    for (let k = 0; k < steps; k++) flight.step(input, dt / steps);
    if (flying && flight.crashed) this.say("Crashed. Press R or Restart to fly again.");
    const { p, yaw, speed } = flight;
    const heading = Math.round((((yaw * 180) / Math.PI) % 360 + 360) % 360) % 360;
    $("speed").textContent = String(Math.round(speed * 3.6));
    $("height").textContent = String(Math.round(p[2]));
    $("above").textContent = String(Math.max(0, Math.round(p[2] - flight.surface(p[0], p[1], p[2]))));
    $("heading").textContent = `${String(heading).padStart(3, "0")}° ${["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(heading / 45) % 8]}`;
    $("throttle").closest("div")!.hidden = flight.hovers;
    $("throttle").textContent = `${Math.round(flight.throttle * 100)}`;
    const shot = this.chase!.shot(flight, aspect, dt);
    // The line lies on the horizon, wherever the nose points.
    const { forward, right, up, lens } = shot;
    if (this.chase!.first)
      $("sight").style.transform = `translate(-50%,-50%) rotate(${-Math.atan2(-right[2], up[2])}rad) translateY(${((50 * lens[1] * forward[2]) / Math.hypot(up[2], right[2])).toFixed(2)}vh)`;
    return shot;
  }
}
