// The controls round a flight over KestrelBeam: the hangar to pick from, keys, sticks and gamepad, the instruments and the race.
import { aircraftFlag, countries, electric, hangarGroup, loadModels, origins, previewModel, proxy, specs } from "./airframes.ts";
import type { Autopilot } from "./autopilot.ts";
import { FlightSound } from "./beam-audio.ts";
import { reaches, slung } from "./beam-bombs.ts";
import type { Bombs } from "./beam-bombs.ts";
import { LOCKING } from "./beam-missiles.ts";
import type { Missiles } from "./beam-missiles.ts";
import type { How, Ship, Tankers } from "./beam-tankers.ts";
import { sit } from "./beam-cabin.ts";
import { read } from "./beam-displays.ts";
import type { Readings } from "./beam-displays.ts";
import { Chase, Craft, Flight } from "./beam-flight.ts";
import { LARGE } from "./beam-large.ts";
import type { Input, World } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";
import { project } from "./beam-labels.ts";
import { Race, Rings, best, clock, haunt, keep, leaders, lineUp } from "./beam-race.ts";
import type { Board, Course, Run } from "./beam-race.ts";
import { picture } from "./beam-scene.ts";
import type { BeamScene, Shot } from "./beam-scene.ts";
import { direction } from "./compass.ts";
import { drawPFD } from "./hud.ts";
import { check, deflection } from "./beam-surfaces.ts";
import { fetchSeen } from "./motion.ts";
import { jets, names, sound } from "./jets.ts";
import { AGAIN, countdown } from "./touchdown.ts";

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const signed = (v: number, digits = 0) => {
  const size = Math.abs(v).toFixed(digits);
  return (Number(size) ? (v < 0 ? "−" : "+") : "") + size;
};
/** How many times faster than life a flight may run, on keys 1 to 5. */
export const HASTE = [1, 5, 10, 20, 50];
const KEYS = new Set(["KeyW", "KeyA", "KeyS", "KeyD", "KeyQ", "KeyE", "ArrowLeft", "ArrowRight", "Space", "ShiftLeft", "ShiftRight"]);

export class Cockpit {
  declare scene: BeamScene;
  declare world: World;
  /** Over a large map, where flights can run faster than life. */
  declare far: boolean;
  declare craft: Craft;
  flight: Flight | null = null;
  chase: Chase | null = null;
  /** Where the flight began, to go back there. */
  start: { place: [number, number]; yaw: number } = { place: [0, 0], yaw: 0 };
  /** Where this flight began, for the way back. */
  home: Vec3 = [0, 0, 0];
  pick = "mavic3";
  /** The next picture of the hangar's aircraft. */
  turning = 0;
  /** One of HASTE. */
  haste = 1;
  declare begin: (hovers: boolean) => { place: [number, number]; yaw: number };
  declare changed: () => void;
  sound = new FlightSound();
  keys = new Set<string>();
  sticks: Input = { forward: 0, right: 0, turn: 0, lift: 0 };
  declare courses: Course[];
  /** What the flight races round, or null while it goes where it likes. */
  course: Course | null = null;
  race: Race | null = null;
  /** The best run before this race, and what flies it again. */
  record: Run | undefined;
  declare ghost: Craft;
  declare rings: Rings;
  /** Kestrel at the controls (beam-kestrel.ts). Every flight begins without it. */
  auto: Autopilot | null = null;
  /** Over Florida Sim, what some jets carry, and over Hormuz Sim everything that flies. */
  bombs: Bombs | null = null;
  /** Over Hormuz Sim: what locks on to its tankers, these, and what hitting one does. */
  missiles: Missiles | null = null;
  fleet: Tankers | null = null;
  sunk: (ship: Ship, how: How) => void = () => {};
  /** Everyone else in the air, for the radar. */
  others: () => Flight[] = () => [];
  /** The area from above, for the map in a jet's cockpit. */
  private map: Readings["map"] = null;
  /** The last picture, to tell what a click in it points at. */
  private seen: Shot | null = null;
  private triggers = [false, false];

  /** `begin` says where a new flight starts, and `changed` runs when one starts or ends. */
  constructor(scene: BeamScene, world: World, courses: Course[], begin: Cockpit["begin"], changed: () => void) {
    Object.assign(this, { scene, world, courses, begin, changed, craft: new Craft(scene), ghost: new Craft(scene), rings: new Rings() });
    this.ghost.ghost = true;
    scene.actors.push(this.rings);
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
    $("drop").onclick = () => this.drop();
    $("fire").onclick = () => this.fire();
    // Across the strait one is in a hurry, and no tank or battery is large enough for every aircraft.
    this.far = scene.area.name in LARGE;
    $("haste").hidden = !this.far;
    loadModels(() => {}, [this.pick], this.far ? slung : undefined).catch(() => {}); // the hangar opens with it, and asks again if it failed
    document.body.classList.toggle("hasty", this.far);
    for (const times of HASTE) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = `${times}×`;
      button.title = `Key ${HASTE.indexOf(times) + 1}`;
      button.setAttribute("aria-label", times > 1 ? `Fly ${times} times faster` : "Normal speed");
      button.onclick = () => this.hurry(times);
      $("haste").append(button);
    }
    this.hurry(1);
    this.stick($("stick-left"), "turn", "lift");
    this.stick($("stick-right"), "right", "forward");
  }

  hurry(times: number) {
    this.haste = times;
    [...$("haste").querySelectorAll("button")].forEach((button, i) => button.setAttribute("aria-pressed", String(HASTE[i] === times)));
  }
  hangar() {
    const list = $("aircraft"), dialog = $<HTMLDialogElement>("hangar");
    for (const id of Object.keys(names).sort((a, b) => names[a].localeCompare(names[b], "en", { numeric: true }))) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.id = id;
      button.innerHTML = aircraftFlag(id, jets[id] && "us") + names[id];
      button.onclick = () => this.show(id);
      button.ondblclick = () => {
        dialog.close();
        void this.fly();
      };
      list.append(button);
    }
    fetchSeen(list.querySelectorAll("button"), (button) => button.dataset.id!);
    for (const button of $("kinds").querySelectorAll("button")) button.onclick = () => this.sort(button.dataset.kind!);
    dialog.addEventListener("submit", (e) => {
      if (e.submitter?.getAttribute("value") === "fly") void this.fly();
    });
    const pick = $<HTMLSelectElement>("course");
    this.courses.forEach(({ name, rings }, i) => pick.append(new Option(`${name}, ${rings.length} rings`, String(i))));
    pick.onchange = () => this.standing();
  }
  /** List one kind of aircraft, or all. The first of them is picked if the last pick is of another kind. */
  sort(kind: string) {
    for (const button of $("kinds").querySelectorAll("button")) button.setAttribute("aria-pressed", String(button.dataset.kind === kind));
    const buttons = [...$("aircraft").querySelectorAll("button")];
    for (const button of buttons) button.hidden = !!kind && (jets[button.dataset.id!] ? "jets" : hangarGroup(button.dataset.id!)) !== kind;
    const listed = buttons.filter((b) => !b.hidden).map((b) => b.dataset.id!);
    this.show(listed.includes(this.pick) ? this.pick : listed[0]);
  }
  /** The course picked in the hangar. */
  picked() {
    return this.courses[Number($<HTMLSelectElement>("course").value || -1)] ?? null;
  }
  /** The best time of the aircraft in the hangar on the course picked there, and everyone's. */
  standing() {
    const course = this.picked(),
      id = this.pick,
      run = course && best(course, id);
    $("standing").textContent = !course ? "" : run ? `Best on this device: ${clock(run.time)}` : "No time yet with this aircraft";
    if (!course) $("board").hidden = true;
    else void leaders(course, id).then((board) => course === this.picked() && id === this.pick && this.list(board === "guest" ? null : board));
  }
  /** Show a leaderboard in the hangar, or none where there is no server. */
  list(board: Board | null) {
    $("board").hidden = !board;
    if (!board) return;
    const { you, top, mine } = board;
    $("leaders").replaceChildren(
      ...top.map(({ name, time }, i) => {
        const row = document.createElement("li"),
          took = document.createElement("small");
        took.textContent = clock(time);
        row.append(name, took);
        row.dataset.place = String(i + 1);
        if (mine?.place === i + 1) row.setAttribute("aria-current", "true");
        return row;
      })
    );
    $("rank").textContent = !top.length ? "Nobody has a time with this aircraft yet." : mine && mine.place > top.length ? `You are number ${mine.place} with ${clock(mine.time)}.` : "";
    $("enlist").hidden = !!you;
  }
  /** Open the hangar, on the first course for someone who wants to race. */
  choose(race = !!this.course) {
    this.keys.clear();
    this.hurry(1); // nobody steers meanwhile, and the next flight starts from here
    $<HTMLSelectElement>("course").value = race ? String(Math.max(0, this.courses.indexOf(this.course!))) : "";
    $<HTMLDialogElement>("hangar").showModal();
    this.pick = this.flight?.id ?? this.pick;
    this.sort("");
  }
  /** Show one aircraft of the hangar, turning slowly. */
  show(id: string) {
    this.pick = id;
    for (const button of $("aircraft").querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.id === id));
      if (button.dataset.id === id) button.scrollIntoView({ block: "center" });
    }
    const jet = jets[id],
      n = (v: number) => v.toLocaleString("en-US");
    const [cost, speed, height, range] = jet ? [jet.cost, `${n(jet.high)} km/h high up, ${n(jet.low)} at sea level`, `${n(jet.ceiling)} m`, `${n(jet.range)} km`] : specs[id];
    $("picked").textContent = names[id];
    this.standing();
    $("picked-facts").textContent = `${countries[jet ? "us" : origins[id]]} · up to ${speed} · ceiling ${height} · range ${range} · ${cost}`;
    const canvas = $<HTMLCanvasElement>("preview"),
      still = matchMedia("(prefers-reduced-motion:reduce)").matches;
    const turn = (now: number) => {
      if (this.pick !== id || !$<HTMLDialogElement>("hangar").open) return;
      const controls = check(now / 1000);
      previewModel(canvas, id, 2.5 + (still ? 0 : now / 4000), 0.4, now / 1000, still ? undefined : (part) => (/_(nozzle|burner)_/.test(part) ? controls.nozzle : deflection(part, controls)));
      this.turning = requestAnimationFrame(turn);
    };
    canvas.getContext("2d")!.clearRect(0, 0, canvas.width, canvas.height);
    loadModels(() => {}, [id], this.far ? slung : undefined).then(() => {
      if (this.pick !== id) return;
      cancelAnimationFrame(this.turning); // it may turn already
      this.turning = requestAnimationFrame(turn);
    }, () => ($("picked-facts").textContent = "This aircraft did not load. Pick another."));
  }

  async fly() {
    const id = this.pick,
      course = this.picked();
    this.sound.start();
    this.say("Preparing " + names[id]);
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
    this.course = course;
    if (!this.flight) this.start = this.begin(proxy[id] === "multirotor");
    else this.start = { place: [this.flight.p[0], this.flight.p[1]], yaw: this.flight.yaw };
    this.restart(id);
    this.changed();
  }
  /** Begin again, in the aircraft that is flying and not one only looked at in the hangar. */
  restart(id = this.flight!.id) {
    this.auto = null;
    this.flight = this.craft.flight = new Flight(id, this.world, this.start.place, this.start.yaw);
    this.flight.legs = (this.craft.low * this.flight.size) / this.craft.span;
    if (this.far) this.flight.lasts = Infinity;
    if (this.bombs) {
      this.bombs.arm(this.flight);
      this.bombs.mark = null;
      document.body.classList.toggle("armed", !!this.flight.bombs);
      $("drop").hidden = !this.flight.bombs;
    }
    this.missiles?.arm(this.flight);
    document.body.classList.toggle("missiled", !!this.flight.missiles);
    $("fire").hidden = !this.flight.missiles;
    $("crash").hidden = true;
    this.race = this.rings.race = this.ghost.flight = null;
    if (this.course) this.line(this.course, this.flight);
    this.home = this.flight.p;
    const was = this.chase;
    this.chase = new Chase(this.flight);
    this.look(!!was?.first);
    const { touch } = this;
    if (this.course) this.say("Fly through the orange ring to start the clock");
    else if (this.missiles) this.say(`Point the nose at an oil tanker to lock on. ${touch ? "Tap Missile or Bomb" : this.flight.missiles ? "F fires a missile · B drops a bomb" : "B drops a bomb"} · or crash into it`, 12);
    else if (this.flight.bombs) this.say(touch ? "Tap a target, then Bomb. Right stick to bank and set the speed" : "Click a target, then B drops a bomb on it. W and S set the speed · A and D bank · Q and E climb and dive", 12);
    else if (this.flight.hovers) this.say(touch ? "Right stick to fly · left stick to climb and turn" : "W A S D to fly · Q and E to climb and descend · ← → to turn");
    else this.say(touch ? "Right stick to bank and set the speed · left stick to climb and dive" : "W and S set the speed · A and D bank · Q and E climb and dive");
  }
  get touch() {
    return matchMedia("(pointer:coarse)").matches;
  }
  /** Put the aircraft before the first ring, and its best run beside it. */
  line(course: Course, flight: Flight) {
    lineUp(course, flight);
    this.race = this.rings.race = new Race(course, flight);
    this.record = best(course, flight.id);
    this.ghost.flight = null;
    if (!this.record?.path.length) return;
    this.ghost.flight = new Flight(flight.id, this.world, flight.p, flight.yaw);
    if (this.ghost.id !== flight.id) this.ghost.load(flight.id).catch((error) => ((this.ghost.id = ""), console.warn(error)));
  }
  /** Through the last ring. */
  finish(race: Race, id: string) {
    const { record } = this,
      gap = record ? race.time - record.time : 0;
    keep(race.course, id, race);
    const say = (place: string) =>
      this.say(`Finished in ${clock(race.time)}. ${!record ? "Your first time here." : gap < 0 ? `New best, ${clock(-gap)} faster.` : `${clock(gap)} behind your best.`} ${place}${matchMedia("(pointer:coarse)").matches ? "" : "R or "}Restart to race again.`, 20);
    say("");
    void leaders(race.course, id, race.time).then((board) => {
      if (board && this.race === race) say(board === "guest" ? "Sign in to put your next time on the leaderboard. " : `You are number ${board.mine!.place} on the leaderboard. `);
    });
  }
  look(first = !this.chase?.first) {
    if (!this.chase) return;
    this.craft.hidden = this.chase.first = first;
    $("eye").textContent = this.chase.first ? "Third person" : "First person";
    if (first) sit(this.craft).catch((error) => console.warn("Looking from the nose", error));
    this.settle();
  }
  /** Take the seat of a jet as soon as its cockpit is there. */
  private settle() {
    const { chase, craft } = this,
      seat = craft.cabin?.eye ?? null;
    chase!.seat = seat;
    $("sight").hidden = !chase!.first || !!seat;
    document.body.classList.toggle("seated", chase!.first && !!seat && !this.flight!.crashed);
  }
  /** Keep the instruments of the cockpit up to date. */
  private instruments(flight: Flight, dt: number) {
    const { scene, bombs, home } = this,
      { area } = scene,
      [x, y] = flight.p,
      [lat, lon] = area.where(x, y),
      [wide, high] = area.meta.size;
    if (!this.map) {
      const map = (this.map = { image: document.createElement("canvas") as CanvasImageSource, wide, high });
      picture(area.path + "whole.webp").then((image) => (map.image = image), (error) => console.warn("The cockpit's map did not load", error));
    }
    const cabin = this.craft.cabin!;
    cabin.update(read(flight, cabin.readings, dt, { lat, lon, home, hour: Number($<HTMLInputElement>("hour").value), map: this.map, ground: flight.surface(x, y, flight.p[2]), mark: bombs?.mark ?? null, others: this.others() }));
  }
  /** Let a bomb go. */
  drop() {
    if (!this.bombs || !this.flight || this.flight.bombs === undefined) return;
    const { flight, missiles } = this,
      ship = missiles?.locked ? this.fleet!.ship(missiles.target) : null,
      // A tanker that no bomb gets to does not keep one from bombing what lies below.
      why = this.bombs.drop(flight, flight.size / this.craft.span, ship && !reaches(flight.p, flight.v, ship.p) ? ship : null);
    if (why) this.say(why, 3);
  }
  /** Fire a missile at the tanker that it has locked on to. */
  fire() {
    if (!this.missiles || !this.flight) return;
    const why = this.missiles.fire(this.flight, this.flight.size / this.craft.span);
    if (why) this.say(why, 3);
    else this.sound.launch();
  }
  /** Mark the target at a point of the picture, from 0 to 1 across and down. A click on the old mark or into the sky takes it away. */
  point(u: number, v: number) {
    const { bombs, seen, flight } = this;
    if (!bombs || !seen || !flight || flight.crashed) return;
    if (this.missiles) {
      // A click near a tanker locks on to her.
      const [near] = this.fleet!.ships.map((ship) => ({ id: ship.id, at: project(seen, [ship.p[0], ship.p[1], 10]) })).filter(({ at }) => at.z > 1)
        .map(({ id, at }) => ({ id, off: Math.hypot(at.u - u, (at.v - v) * 0.6) - Math.min(0.1, (130 * seen.lens[0]) / 2 / at.z) })).sort((a, b) => a.off - b.off);
      if (near && near.off < 0.02) return this.missiles.pick(near.id);
    }
    if (!flight.bombs) return;
    if (bombs.mark) {
      const old = project(seen, bombs.mark);
      if (old.z > 1 && Math.hypot(old.u - u, (old.v - v) * 0.6) < 0.02) return void (bombs.mark = null);
    }
    const { eye, forward, right, up, lens } = seen,
      way = forward.map((c, i) => c + (right[i] * (2 * u - 1)) / lens[0] + (up[i] * (1 - 2 * v)) / lens[1]),
      long = Math.hypot(...way);
    bombs.point(eye, way.map((c) => c / long) as Vec3);
  }
  /** Show where the next bomb goes, how many there are, and how long the last one still falls. */
  private target(shot: Shot) {
    const { bombs, flight } = this;
    if (!bombs || !flight) return;
    $("aim").hidden = true;
    if (flight.crashed || flight.bombs === undefined) return;
    const left = flight.bombs ? String(flight.bombs) : `${Math.ceil(bombs.wait)} s`;
    if ($("bombs").textContent !== left) $("bombs").textContent = left;
    if (flight.landed) return;
    const { at, why } = bombs.aim(flight),
      falling = bombs.falling.filter((bomb) => bomb.mine).at(-1);
    if (!at) return;
    const { u, v, z } = project(shot, at);
    if (z < 1 || u < 0 || u > 1 || v < 0 || v > 1) return;
    const tag = $("aim"),
      far = Math.hypot(...at.map((c, i) => c - flight.p[i])),
      soon = falling && Math.hypot(...falling.p.map((c, i) => c - falling.mark[i])) / Math.max(60, Math.hypot(...falling.v));
    tag.hidden = false;
    tag.classList.toggle("marked", !!bombs.mark && !why);
    tag.classList.toggle("cannot", !!why || !flight.bombs);
    Object.assign(tag.style, { left: `${(u * 100).toFixed(2)}%`, top: `${(v * 100).toFixed(2)}%` });
    const text = `${far < 1000 ? `${Math.round(far / 10) * 10} m` : `${(far / 1000).toFixed(1)} km`}${why ? ` · ${why}` : ""}${soon ? ` · hits in ${Math.ceil(soon)} s` : ""}`;
    if (tag.lastElementChild!.textContent !== text) tag.lastElementChild!.textContent = text;
  }
  /** The box round the tanker that the seeker looks at, and how near the lock is. */
  private lock(shot: Shot, dt: number) {
    const { missiles, fleet, flight, sound } = this;
    if (!missiles || !flight) return;
    missiles.seek(flight, dt);
    const ship = fleet!.ship(missiles.target),
      tag = $("lock");
    sound.seeker(!ship ? "" : missiles.locked ? "locked" : "locking", missiles.held / LOCKING);
    const nearest = missiles.flying.map(({ p, v }) => {
      const way = p.map((c, i) => c - shot.eye[i]),
        far = Math.hypot(...way);
      return { far, away: way.reduce((sum, c, i) => sum + (c / (far || 1)) * v[i], 0) };
    }).sort((a, b) => a.far - b.far)[0];
    sound.roar(nearest?.far ?? Infinity, nearest?.away ?? 0);
    const left = flight.missiles ? String(flight.missiles) : `${Math.ceil(missiles.wait)} s`;
    if ($("missiles").textContent !== left) $("missiles").textContent = left;
    $("fire").classList.toggle("go", missiles.locked && !!flight.missiles);
    tag.hidden = true;
    if (!ship) return;
    const at: Vec3 = [ship.p[0], ship.p[1], 12],
      { u, v, z } = project(shot, at);
    if (z < 1 || u < 0 || u > 1 || v < 0 || v > 1) return;
    const far = Math.hypot(...at.map((c, i) => c - flight.p[i])),
      inbound = missiles.flying.filter(({ target }) => target === ship.id).map(({ p, v: speed, top }) => Math.hypot(...p.map((c, i) => c - at[i])) / Math.max(0.8 * top, Math.hypot(...speed))),
      // As wide as the ship looks, and never too small to see.
      size = Math.round(Math.max(34, Math.min(260, (190 * shot.lens[0] * $("city").clientWidth) / 2 / z)) * (missiles.locked ? 1 : 1.9 - (0.9 * missiles.held) / LOCKING));
    tag.hidden = false;
    tag.classList.toggle("locked", missiles.locked);
    Object.assign(tag.style, { left: `${(u * 100).toFixed(2)}%`, top: `${(v * 100).toFixed(2)}%` });
    tag.style.setProperty("--size", `${size}px`);
    const text = `${missiles.locked ? "LOCKED" : "LOCKING"} · ${(far / 1000).toFixed(1)} km${inbound.length ? ` · hits in ${Math.ceil(Math.min(...inbound))} s` : ""}`;
    if (tag.lastElementChild!.textContent !== text) tag.lastElementChild!.textContent = text;
  }
  leave() {
    this.sound.stop();
    $("lock").hidden = true;
    document.body.classList.remove("missiled");
    if (this.missiles) this.missiles.target = null;
    this.hurry(1);
    if (this.bombs) {
      this.bombs.mark = null;
      document.body.classList.remove("armed");
      $("aim").hidden = true;
    }
    $("crash").hidden = true;
    $("flight").hidden = true;
    document.body.classList.remove("seated");
    this.changed();
    this.auto = this.flight = this.chase = this.craft.flight = this.ghost.flight = this.course = this.race = this.rings.race = null;
    this.keys.clear();
  }
  said = 0;
  say(text: string, seconds = 7) {
    $("advice").textContent = text;
    $("advice").hidden = false;
    clearTimeout(this.said);
    this.said = window.setTimeout(() => ($("advice").hidden = true), seconds * 1000);
  }

  key(e: KeyboardEvent) {
    if (!this.flight || e.ctrlKey || e.metaKey || e.altKey || $<HTMLDialogElement>("hangar").open) return;
    if (e.code === "Space" && (e.target as HTMLElement).matches("summary")) return;
    if (KEYS.has(e.code)) this.keys.add(e.code);
    else if (e.repeat) return;
    else if (e.code === "KeyC") this.look();
    else if (e.code === "KeyR") this.restart();
    else if (e.code === "KeyB") this.drop();
    else if (e.code === "KeyF" && this.missiles) this.fire();
    else if (e.code === "KeyH") this.choose();
    else if (this.far && /^Digit[1-5]$/.test(e.code)) this.hurry(HASTE[Number(e.code[5]) - 1]);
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
  /** Keys, sticks and gamepad together, laid out as in Ukraine Sim. */
  sample(): Input {
    const pad = [...(navigator.getGamepads?.() ?? [])].find((g) => g?.mapping === "standard"); // any other device has its axes in another order
    const axis = (i: number) => {
      const raw = pad?.axes[i] ?? 0;
      return Math.sign(raw) * Math.max(0, (Math.abs(raw) - 0.1) / 0.9) ** 1.45;
    };
    const held = (...codes: string[]) => Number(codes.some((code) => this.keys.has(code)));
    const both = (channel: keyof Input, keys: number, analog: number) => clamp(keys + analog + this.sticks[channel], -1, 1);
    return {
      forward: both("forward", held("KeyW") - held("KeyS"), -axis(3)),
      right: both("right", held("KeyD") - held("KeyA"), axis(2)),
      turn: both("turn", held("ArrowRight") - held("ArrowLeft"), axis(0)),
      lift: both("lift", held("KeyQ", "Space") - held("KeyE", "ShiftLeft", "ShiftRight"), -axis(1)),
    };
  }

  /** Fly on by `dt` seconds, times the haste, and say how to film it. */
  frame(dt: number, aspect: number): Shot {
    if (this.flight!.since >= AGAIN) this.restart();
    if (!this.flight!.crashed) dt *= this.haste;
    const flight = this.flight!,
      { landed } = flight,
      input = $<HTMLDialogElement>("hangar").open ? { forward: 0, right: 0, turn: 0, lift: 0 } : this.sample(),
      steps = Math.max(1, Math.round(dt * 120));
    const flying = !flight.crashed,
      powered = flight.fuel > 0;
    // Whoever touches the controls has them.
    if (this.auto?.task && Object.values(input).some((v) => Math.abs(v) > 0.2)) {
      this.auto.release();
      this.say("You have the controls");
    }
    for (let k = 0; k < steps; k++) {
      flight.step(this.auto?.input(dt / steps) ?? input, dt / steps);
      if (!flight.crashed && this.race?.step(flight, dt / steps) && this.race.done) this.finish(this.race, flight.id);
    }
    const empty = electric.has(flight.id) ? "Battery empty" : "Out of fuel";
    if (flying && !flight.crashed && flight.landed && !flight.fuel && flight.speed < 0.5) flight.lose(empty, false);
    if (flying && flight.crashed) {
      const [x, y, z] = flight.p,
        // It stops a step short of what it hits.
        hit = this.fleet?.at(x, y, z - 8) ?? this.fleet?.at(x + 4 * Math.sin(flight.yaw), y + 4 * Math.cos(flight.yaw), z - 8);
      if (hit) {
        flight.why = "You hit an oil tanker";
        this.sunk(hit, flight.jet ? "jet" : "drone");
      }
      this.hurry(1);
      $("crash").hidden = false;
      $("advice").hidden = true;
      $("why").textContent = flight.why;
    } else if (powered && !flight.fuel) this.say(`${empty}: coming down. Press R or Restart to fly again.`, 20);
    else if (!landed && flight.landed && !this.auto?.task) this.say(this.touch ? "Landed. " + (flight.hovers ? "Left stick up to take off" : "Right stick up for power, then left stick up to take off") : flight.hovers ? "Landed. Q to take off" : "Landed. S to brake, A and D to steer. W for power, then Q to take off", 12);
    else if (!flight.hovers && !flight.landed && flight.climb < -0.02 && flight.height < 150 && flight.speed > flight.fast && $("advice").hidden && !this.race && !this.auto?.task)
      this.say(`Too fast to land. ${this.touch ? "Right stick down" : "Hold S"} to slow below ${Math.floor(flight.fast * 3.6)} km/h`, 4);
    if (flight.crashed) {
      const text = countdown(flight.since);
      if ($("countdown").textContent !== text) $("countdown").textContent = text;
    }
    if ($<HTMLDetailsElement>("instruments").open) this.read(flight);
    this.settle();
    if (this.chase!.first && this.craft.cabin && !flight.crashed) this.instruments(flight, dt);
    const shot = (this.seen = this.chase!.shot(flight, aspect, dt));
    this.score(shot, dt);
    this.target(shot);
    this.lock(shot, dt);
    const pad = [...(navigator.getGamepads?.() ?? [])].find((g) => g?.mapping === "standard");
    [() => this.drop(), () => this.fire()].forEach((act, i) => {
      const pressed = !!pad?.buttons[i]?.pressed;
      if (pressed && !this.triggers[i]) act();
      this.triggers[i] = pressed;
    });
    // The line lies on the horizon, wherever the nose points.
    const { forward, right, up, lens } = shot;
    if (this.chase!.first && !shot.seated)
      $("sight").style.transform = `translate(-50%,-50%) rotate(${-Math.atan2(-right[2], up[2])}rad) translateY(${((50 * lens[1] * forward[2]) / Math.hypot(up[2], right[2])).toFixed(2)}vh)`;
    return shot;
  }

  /** The instruments. */
  read(flight: Flight) {
    const { p, v, yaw, pitch, roll, fuel } = flight,
      ground = this.world.ground(p[0], p[1]),
      agl = Math.max(0, p[2] - flight.legs - ground),
      [east, north] = [this.home[0] - p[0], this.home[1] - p[1]],
      back = Math.hypot(east, north),
      [lat, lon] = this.scene.area.where(p[0], p[1]),
      left = (fuel * flight.lasts) / 60,
      seconds = Math.floor(flight.aloft);
    drawPFD($<HTMLCanvasElement>("pfd"), { lost: false, velocity: [v[1], v[0], v[2]] }, agl, { yaw, pitch, roll });
    const values: Record<string, string> = {
      speed: `${Math.round(flight.speed * 3.6)} km/h`,
      climb: `${signed(v[2], 1)} m/s`,
      heading: direction(yaw),
      agl: `${Math.round(agl)} m`,
      altitude: `${Math.round(p[2])} m`,
      elevation: `${Math.round(ground)} m`,
      pitch: `${signed((pitch * 180) / Math.PI)}°`,
      roll: `${signed((roll * 180) / Math.PI)}°`,
      above: `${Math.max(0, Math.round(flight.height))} m`,
      home: back < 1000 ? `${Math.round(back)} m` : `${(back / 1000).toFixed(1)} km`,
      aloft: `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`,
      throttle: `${Math.round(flight.throttle * 100)}%`,
      fuel: `${Math.ceil(fuel * 100)}%${left < Infinity ? ` · ${left < 120 ? `${Math.round(left)} min` : `${Math.round(left / 60)} h`}` : ""}`,
      coordinates: `${lat.toFixed(5)}, ${lon.toFixed(5)}`,
    };
    for (const id in values) $(id).textContent = values[id];
    $("speed").previousElementSibling!.textContent = flight.jet ? `Mach ${(flight.speed / sound(p[2])).toFixed(2)}` : "Speed";
    $("fuel").previousElementSibling!.textContent = electric.has(flight.id) ? "Battery" : "Fuel";
    $("fuel").classList.toggle("low", fuel < 0.15);
    $("homeward").style.transform = `rotate(${(Math.atan2(east, north) - yaw).toFixed(3)}rad)`;
    $("throttle").parentElement!.hidden = flight.hovers;
  }

  /** The race's clock, its ghost, and where the next ring is. */
  score(shot: Shot, dt: number) {
    const { race, record, ghost, flight } = this;
    $("race").hidden = !race;
    $("next").hidden = !race || race.done;
    $("ghost").hidden = true;
    if (!race) return;
    const { rings } = race.course;
    const pin = (tag: HTMLElement, x: number, y: number) => Object.assign(tag.style, { left: `${((x + 0.5) * 100).toFixed(2)}%`, top: `${((y + 0.5) * 100).toFixed(2)}%` });
    const far = (p: Vec3) => {
      const away = Math.hypot(...p.map((v, i) => v - flight!.p[i]));
      return away < 1000 ? `${Math.round(away / 10) * 10} m` : `${(away / 1000).toFixed(1)} km`;
    };
    $("ring").textContent = `${race.passed} of ${rings.length}`;
    $("time").textContent = clock(race.time);
    const top = Math.min(record?.time ?? Infinity, race.done ? race.time : Infinity);
    $("best").textContent = top < Infinity ? clock(top) : "None yet";
    if (ghost.flight) {
      haunt(ghost.flight, record!.path, race.time);
      ghost.flight.live(dt);
      const { p, size } = ghost.flight;
      ghost.hidden = Math.hypot(...p.map((v, i) => v - flight!.p[i])) < 1.5 * size; // not in the way of the view
      const { u, v, z } = project(shot, [p[0], p[1], p[2] + 0.4 * size]);
      $("ghost").hidden = ghost.hidden || z < 1 || Math.abs(u - 0.5) > 0.5 || Math.abs(v - 0.5) > 0.5;
      $("ghost").textContent = `Your best ${far(p)}`;
      pin($("ghost"), u - 0.5, v - 0.5);
    }
    if (race.done) return;
    const { u, v, z } = project(shot, rings[race.passed]);
    // What is behind lands on the wrong side.
    let [x, y] = [u - 0.5, v - 0.5].map((off) => (z > 0 ? off : -off));
    const out = Math.max(Math.abs(x) / 0.4, Math.abs(y) / 0.24, 1e-6),
      seen = z > 0 && out < 1;
    if (seen) y = Math.max(-0.24, y - (0.58 * shot.lens[1] * race.course.radius) / z); // over the ring, not in it
    else [x, y] = [x / out, y / out];
    pin($("next"), x, y);
    $("arrow").hidden = seen;
    $("arrow").style.transform = `rotate(${Math.atan2(x, -y).toFixed(3)}rad)`;
    $("away").textContent = far(rings[race.passed]);
  }
}
