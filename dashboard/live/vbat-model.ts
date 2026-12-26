// V-BAT Sim: a night patrol in metres (x east, y north) and seconds. A cutter, its boats and helicopter, five kinds of vessels and a V-BAT
// that searches for them. Nothing here draws or reads the page, so the tests play whole patrols. Sources of the figures: docs/COMMAND.md.
import { AGAIN, flare } from "./touchdown.ts";

export const KNOT = 1852 / 3600,
  NM = 1852,
  FOOT = 0.3048;
export const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const TURN = 2 * Math.PI;
/** An angle between -π and π. */
export const wrap = (a: number) => a - TURN * Math.round(a / TURN);
type Point = { x: number; y: number };
export const apart = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);
/** The compass bearing from one point to another, radians. */
export const bearing = (from: Point, to: Point) => Math.atan2(to.x - from.x, to.y - from.y);
const ahead = (p: Point, heading: number, metres: number): Point => ({ x: p.x + Math.sin(heading) * metres, y: p.y + Math.cos(heading) * metres });

export type Kind = "skiff" | "lpv" | "panga" | "longliner" | "cargo";
export interface Type {
  length: number;
  beam: number;
  /** Metres above the sea that something can fly into it. */
  high: number;
  /** Usual and top speed, m/s. */
  cruise: number;
  run: number;
  /** Metres at which the radar, the sea search and the infrared camera pick it up. */
  radar: number;
  search: number;
  infrared: number;
  /** It carries lights, so the daylight camera sees it too. */
  lit: boolean;
  smuggler?: boolean;
  look: string;
}
export const TYPES: Record<Kind, Type> = {
  skiff: {
    length: 12, beam: 2.6, high: 2, cruise: 18 * KNOT, run: 34 * KNOT, radar: 11000, search: 14000, infrared: 18000, lit: false, smuggler: true,
    look: "Open skiff, about 12 m. Three outboards, four people, fuel drums and wrapped bales. No lights, no AIS.",
  },
  lpv: {
    length: 15, beam: 2.8, high: 1.5, cruise: 10 * KNOT, run: 13 * KNOT, radar: 3500, search: 8000, infrared: 10000, lit: false, smuggler: true,
    look: "Low-profile vessel, about 15 m. Hull awash, small cabin, hot exhaust at the stern. No lights, no AIS.",
  },
  panga: {
    length: 8, beam: 2, high: 2, cruise: 3 * KNOT, run: 3 * KNOT, radar: 8000, search: 12000, infrared: 16000, lit: true,
    look: "Open skiff, about 8 m. One outboard, two people hauling a net. One lamp, no AIS.",
  },
  longliner: {
    length: 24, beam: 6.4, high: 9, cruise: 6 * KNOT, run: 6 * KNOT, radar: 22000, search: 24000, infrared: 26000, lit: true,
    look: "Longliner, about 24 m. Deck lights on, crew working the lines.",
  },
  cargo: {
    length: 200, beam: 32, high: 26, cruise: 16 * KNOT, run: 16 * KNOT, radar: 40000, search: 35000, infrared: 40000, lit: true,
    look: "Container ship, about 200 m. Navigation lights on, steady course.",
  },
};

export interface Vessel extends Point {
  kind: Kind;
  /** What it broadcasts on AIS, if it does. */
  name?: string;
  heading: number;
  speed: number;
  course: number;
  /** When it noticed that it is being watched. */
  alarmed?: number;
  bales: number;
  /** Its engines were shot out. */
  disabled?: boolean;
  held?: number;
  escaped?: boolean;
}
export type Status = "unknown" | "suspect" | "cleared" | "held";
/** What the crew of the drone knows about a vessel. */
export interface Track extends Point {
  id: string;
  vessel: Vessel;
  heading: number;
  speed: number;
  /** When it was last seen, and by what. */
  seen: number;
  source: string;
  status: Status;
  /** How far the camera has got with telling what it is, 0 to 1. */
  known: number;
  reported?: boolean; // that it runs
}
export interface Unit extends Point {
  id: "lri" | "oth" | "helo";
  name: string;
  z: number;
  heading: number;
  speed: number;
  top: number;
  length: number;
  state: "aboard" | "going" | "alongside" | "returning";
  goal?: Track;
  /** Seconds until it is off the ship, or that it has spent alongside. */
  wait: number;
  since: number;
  /** It has asked for a new position. */
  asked?: boolean;
}
export interface Ping extends Point {
  n: number;
  at: number;
  label: string;
}
export interface Line {
  t: number;
  from: "Stone" | "V-BAT" | "Boat" | "Helicopter";
  text: string;
  tone?: "good" | "bad" | "new";
}
export type AlertKind = "suspect" | "running" | "overboard" | "helicopter" | "harmless";
export const ALERTS: Record<AlertKind, string> = {
  suspect: "Suspect vessel, send a boat",
  running: "It is running",
  overboard: "Packages overboard",
  helicopter: "Request the helicopter",
  harmless: "Harmless, stand down",
};
export type Auto = "hand" | "point" | "orbit" | "search" | "land";
/** What the pilot's hands ask for, each from -1 to 1. */
export interface Hands {
  turn: number;
  climb: number;
  throttle: number;
}

export const DRONE = { slow: 45 * KNOT, cruise: 54 * KNOT, top: 81 * KNOT, floor: 150, ceiling: 3000, climb: 5, endurance: 12 * 3600, bank: 0.6 };
/** Where the flight deck lies on the cutter: metres behind its middle and above the sea. */
export const DECK = { aft: 40, high: 7.4 };
/** The height above the sea at which it comes to the cutter to land, over the mast. */
const OVERHEAD = DECK.high + 45;
/** The side of the search box and of one of its cells, metres. */
export const BOX = 40000,
  CELL = 1000;
/** Further out than this a smuggler has got away. */
const GONE = 52000;
const ORBIT = 1800;
/** A smuggler hears the drone's propeller within this many metres. */
const HEARD = 1000;

/** Where to steer to meet something that moves, at a given speed. Falls back to where it is when it cannot be caught. */
export function lead(from: Point, to: Point & { heading: number; speed: number }, speed: number): Point {
  const [dx, dy] = [to.x - from.x, to.y - from.y],
    [vx, vy] = [Math.sin(to.heading) * to.speed, Math.cos(to.heading) * to.speed];
  const a = vx * vx + vy * vy - speed * speed,
    b = 2 * (dx * vx + dy * vy),
    c = dx * dx + dy * dy,
    root = b * b - 4 * a * c;
  if (Math.abs(a) < 1e-6 || root < 0) return to;
  const times = [(-b - Math.sqrt(root)) / (2 * a), (-b + Math.sqrt(root)) / (2 * a)].filter((t) => t > 0);
  const t = Math.min(1800, ...times);
  return times.length ? { x: to.x + vx * t, y: to.y + vy * t } : to;
}
/** The patrol starts north of the Galápagos. */
export function position({ x, y }: Point) {
  const part = (degrees: number, wide: number, marks: string) => {
    const tenths = Math.round(Math.abs(degrees) * 600);
    return `${String(Math.floor(tenths / 600)).padStart(wide, "0")}°${((tenths % 600) / 10).toFixed(1).padStart(4, "0")}′${marks[degrees < 0 ? 1 : 0]}`;
  };
  return `${part(1.52 + y / 110574, 2, "NS")} ${part(-91.04 + x / 111280, 3, "EW")}`;
}
export const compass = (heading: number) => String(Math.round((((heading % TURN) + TURN) % TURN) * (180 / Math.PI)) % 360).padStart(3, "0") + "°";

function dice(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export class Patrol {
  t = 0;
  phase: "deck" | "launch" | "flying" | "landing" | "crashed" | "over" = "deck";
  /** The V-BAT that was lost last: when, why, and the ship it lies on. It lies where the drone is. */
  wreck = { since: 0, why: "", on: null as { heading: number; speed: number } | null };
  cutter = { x: 0, y: 0, heading: Math.PI / 2, speed: 12 * KNOT, length: 127.4, beam: 16.5, high: 18 };
  drone = { x: 0, y: 0, z: 0, heading: Math.PI / 2, pitch: Math.PI / 2, bank: 0, speed: 0, wantZ: 600, wantSpeed: DRONE.cruise as number, auto: "hand" as Auto, airborne: 0, went: 0 };
  /** The gimbal: compass direction and elevation of the view, its width in radians, and which picture it shows. */
  camera = { on: false, az: Math.PI / 2, el: -0.12, width: 0.7, infrared: false, lock: null as Track | null, lost: 0 };
  vessels: Vessel[] = [];
  tracks: Track[] = [];
  units: Unit[] = [];
  pings: Ping[] = [];
  bales: (Point & { marked: boolean })[] = [];
  radio: Line[] = [];
  /** The wide-area sea search, and the cells of the box it has covered. */
  searching = false;
  covered = new Uint8Array((BOX / CELL) ** 2);
  goal: Point = { x: 0, y: 0 };
  private legs: Point[] = [];
  private leg = 0;
  selected: Track | null = null;
  tally = { alerts: 0, wrong: 0, innocent: 0, heard: 0, reports: 0 };
  private random: () => number;
  private due = { radar: 0, search: 0, over: 0 };
  /** When the first V-BAT took off, what went on before the debrief, and m/s east and north while it lands. */
  private began: number | undefined;
  private before = this.phase;
  private drift: Point = { x: 0, y: 0 };

  constructor(seed = 1) {
    const random = (this.random = dice(seed));
    const place = (kind: Kind, near: number, far: number, course: number, name?: string) => {
      const type = TYPES[kind];
      for (let tries = 0; ; tries++) {
        const at = ahead(this.cutter, random() * TURN, near + random() * (far - near));
        // Not on top of each other, and a smuggler comes past the cutter instead of leaving the box at once.
        if (tries < 200 && (this.vessels.some((v) => apart(v, at) < 4500) || Math.abs(wrap(course - bearing(this.cutter, at))) < (TYPES[kind].smuggler ? 1.9 : 1))) continue;
        this.vessels.push({ ...at, kind, name, heading: course, course, speed: type.cruise, bales: kind === "skiff" ? 5 : 0 });
        return;
      }
    };
    const north = () => wrap((random() - 0.5) * 1.2);
    place("skiff", 11000, 16000, north());
    place("lpv", 8000, 13000, north());
    place("panga", 6000, 15000, random() * TURN);
    place("panga", 9000, 17000, random() * TURN);
    place("longliner", 7000, 16000, random() * TURN, "ESTRELLA DEL SUR");
    place("cargo", 12000, 18000, 4.4 + random() * 0.6, "PACIFIC MERIT");
    const unit = (id: Unit["id"], name: string, knots: number, length: number): Unit => ({ id, name, x: 0, y: 0, z: 0, heading: 0, speed: 0, top: knots * KNOT, length, state: "aboard", wait: 0, since: 0 });
    this.units = [unit("lri", "Long Range Interceptor", 40, 10.7), unit("oth", "Over the Horizon boat", 40, 7.9), unit("helo", "MH-65 helicopter", 140, 11.6)];
    this.board();
  }

  /** The flight deck, with the drone's middle at the height it stands. */
  get deck() {
    return { ...ahead(this.cutter, this.cutter.heading, -DECK.aft), z: DECK.high + 1.38 };
  }
  private board() {
    if (this.phase === "deck") Object.assign(this.drone, this.deck, { heading: this.cutter.heading });
    for (const unit of this.units) if (unit.state === "aboard" || (unit.state === "going" && unit.wait > 0)) Object.assign(unit, ahead(this.cutter, this.cutter.heading, unit.id === "helo" ? -DECK.aft : -72), { z: unit.id === "helo" ? DECK.high + 2 : 0, heading: this.cutter.heading, speed: this.cutter.speed });
  }
  say(from: Line["from"], text: string, tone?: Line["tone"]) {
    this.radio.push({ t: this.t, from, text, tone });
  }
  launch() {
    if (this.phase !== "deck") return;
    this.phase = "launch";
    this.drone.went = this.t;
    this.began ??= this.t;
    this.say("Stone", "Green deck. V-BAT is cleared to launch.");
  }
  /** Back to the cutter, or, asked again, back to the pilot's hands. */
  land() {
    if (this.phase !== "flying") return;
    if (this.drone.auto === "land") return this.steer("hand");
    this.searching = false;
    this.camera.on = false;
    this.camera.lock = null;
    this.steer("land");
    this.say("Stone", "Flight deck is clear. Bring it home.");
  }
  /** A full tank, on its tail on the flight deck. */
  private ready() {
    this.phase = "deck";
    Object.assign(this.drone, { pitch: Math.PI / 2, bank: 0, speed: 0, wantZ: 600, wantSpeed: DRONE.cruise, auto: "hand", airborne: 0 });
    this.board();
  }
  private lose(why: string, on: { heading: number; speed: number } | null = null) {
    this.phase = "crashed";
    this.wreck = { since: this.t, why, on };
    this.searching = false;
    this.camera.on = false;
    this.camera.lock = null;
    this.drone.auto = "hand";
    this.drone.speed = 0;
    this.say("Stone", `${why}. We are getting another V-BAT on deck.`, "bad");
  }
  /** The night goes on after the debrief. */
  goOn() {
    if (this.phase !== "over") return;
    this.phase = this.before;
    this.due.over = Infinity;
  }
  get smugglers() {
    return this.vessels.filter((v) => TYPES[v.kind].smuggler);
  }
  get share() {
    return this.covered.reduce((sum, v) => sum + v, 0) / this.covered.length;
  }

  step(dt: number, hands: Hands = { turn: 0, climb: 0, throttle: 0 }) {
    if (this.phase === "over") return;
    this.t += dt;
    for (const vessel of this.vessels) this.sail(vessel, dt);
    this.steam(dt);
    this.fly(dt, hands);
    this.board();
    for (const unit of this.units) if (unit.state !== "aboard") this.send(unit, dt);
    this.relieve();
    if (this.phase === "flying" || this.phase === "landing") {
      this.sense();
      this.film(dt);
    }
    if (this.smugglers.every((v) => v.held !== undefined || v.escaped)) {
      this.due.over ||= this.t + 8;
      if (this.t > this.due.over && this.phase !== "crashed") (this.before = this.phase), (this.phase = "over");
    }
  }

  private sail(v: Vessel, dt: number) {
    const type = TYPES[v.kind];
    let speed = type.cruise,
      heading = v.course;
    if (v.alarmed !== undefined) {
      const since = this.t - v.alarmed;
      speed = type.run;
      heading += 0.45 * Math.sin(since / 11);
      if (v.bales && !v.disabled && v.held === undefined && since > 30 + 14 * (5 - v.bales)) {
        v.bales--;
        this.bales.push({ x: v.x, y: v.y, marked: false });
      }
    }
    if (v.disabled || v.held !== undefined) speed = 0;
    v.speed += clamp(speed - v.speed, -1.6 * dt, 0.9 * dt);
    v.heading = wrap(v.heading + clamp(wrap(heading - v.heading), -0.2 * dt, 0.2 * dt));
    Object.assign(v, ahead(v, v.heading, v.speed * dt));
    if (type.smuggler && !v.escaped && v.held === undefined && Math.hypot(v.x, v.y) > GONE) {
      v.escaped = true;
      this.say("Stone", `${this.trackOf(v)?.id ?? "A smuggler we never found"} has left the area. We lost that one.`, "bad");
    }
  }
  /** The first thing that comes close makes a smuggler run from it. */
  private alarm(v: Vessel, from: Point, drone = false) {
    if (v.alarmed !== undefined || !TYPES[v.kind].smuggler || v.held !== undefined) return;
    v.alarmed = this.t;
    v.course = wrap(bearing(from, v));
    if (drone) this.tally.heard++;
    const track = this.trackOf(v);
    if (track && this.t - track.seen < 20) this.say("V-BAT", drone ? `${track.id} heard us and is running. Stay higher or farther off.` : `${track.id} has seen the boats and is running.`, "bad");
  }
  /** The cutter patrols, and closes on the nearest suspect once there is one. */
  private steam(dt: number) {
    const c = this.cutter,
      goal = this.tracks.filter((k) => k.status === "suspect").sort((a, b) => apart(a, c) - apart(b, c))[0];
    const near = goal && apart(goal, c) < 1500;
    const heading = goal ? bearing(c, goal) : Math.PI / 2;
    // A drone on its way off the deck or onto it needs a steady ship.
    const steady = this.phase === "launch" || this.phase === "landing";
    c.heading = wrap(c.heading + clamp(wrap((steady ? c.heading : heading) - c.heading), -0.03 * dt, 0.03 * dt));
    c.speed += clamp((goal ? (near ? 5 : 28) : 12) * KNOT - c.speed, -0.15 * dt, 0.15 * dt);
    Object.assign(c, ahead(c, c.heading, c.speed * dt));
  }

  /** Fly by hand, to a point, round the selected contact, or along the search pattern. */
  steer(auto: Auto, goal?: Point) {
    if (this.phase !== "flying") return;
    if (auto === "orbit" && !this.selected) return;
    if (goal) this.goal = { x: goal.x, y: goal.y };
    this.drone.auto = auto;
  }
  search(on = !this.searching) {
    if (this.phase !== "flying") return;
    this.searching = on;
    if (!on) {
      if (this.drone.auto === "search") this.steer("hand");
      return this.say("V-BAT", "Sea search off.");
    }
    if (!this.legs.length) {
      // An expanding square round where the drone is, with legs 12 km apart.
      let at: Point = { x: clamp(this.drone.x, -6000, 6000), y: clamp(this.drone.y, -6000, 6000) };
      for (let k = 0; k < 9; k++) this.legs.push((at = ahead(at, this.cutter.heading + (k * Math.PI) / 2, 12000 * Math.ceil((k + 1) / 2) * 0.75)));
    }
    this.steer("search");
    this.drone.wantSpeed = Math.max(this.drone.wantSpeed, 70 * KNOT);
    this.say("V-BAT", "Sea search on. Flying an expanding square.");
  }
  private fly(dt: number, hands: Hands) {
    const d = this.drone;
    if (this.phase === "launch") {
      const since = this.t - d.went,
        off = Math.max(0, since - 3); // the engine runs up first
      const up = d.z < DECK.high + 45 ? Math.min(5, off * 1.2) : 3.5;
      // Off its tail and onto the wing within 12 seconds.
      const tilt = clamp((off - 11) / 12, 0, 1);
      d.pitch = (Math.PI / 2) * (1 - tilt * tilt * (3 - 2 * tilt));
      d.speed = this.cutter.speed * (1 - tilt) + DRONE.cruise * tilt;
      d.z += up * dt;
      Object.assign(d, ahead(d, d.heading, d.speed * dt));
      if (tilt === 1) {
        this.phase = "flying";
        this.say("V-BAT", "On the wing. The search box is yours.");
        for (const v of this.vessels) if (v.name) this.fix(v, "AIS");
      }
      d.airborne = off;
      return;
    }
    if (this.phase === "crashed") {
      const { since, on } = this.wreck;
      if (on) Object.assign(d, ahead(d, on.heading, on.speed * dt));
      if (this.t - since < AGAIN) return;
      this.ready();
      return this.launch();
    }
    if (this.phase === "landing") return this.settle(dt);
    if (this.phase !== "flying") return;
    d.airborne += dt;
    if (hands.turn) d.auto = "hand";
    // The autopilot stops at its floor. Who still holds the key down there goes on, slowly, into the sea.
    const low = d.z < DRONE.floor + 5;
    d.wantZ = clamp(d.wantZ + hands.climb * (low ? 20 : 60) * dt, low ? -20 : DRONE.floor, DRONE.ceiling);
    d.wantSpeed = clamp(d.wantSpeed + hands.throttle * 6 * dt, DRONE.slow, DRONE.top);
    let bank = hands.turn * DRONE.bank;
    const circle = (centre: Point, radius: number) => {
      const off = apart(centre, d);
      return bearing(d, centre) - Math.PI / 2 + clamp(((off - radius) / radius) * 1.6, -1, Math.PI / 2);
    };
    let heading: number | undefined;
    if (d.auto === "search") {
      if (apart(d, this.legs[this.leg]) < 600) this.leg = (this.leg + 1) % this.legs.length;
      heading = bearing(d, (this.goal = this.legs[this.leg]));
    } else if (d.auto === "point") heading = circle(this.goal, 700);
    else if (d.auto === "orbit") {
      if (this.selected) heading = circle(this.reckon(this.selected), ORBIT);
      else d.auto = "hand";
    } else if (d.auto === "land") {
      const { deck } = this,
        left = apart(d, deck),
        high = d.z > OVERHEAD + 8;
      d.wantZ = OVERHEAD;
      d.wantSpeed = left < 1500 ? DRONE.slow : 70 * KNOT;
      heading = high && left < 1500 ? circle(deck, 700) : bearing(d, deck);
      if (left < 200 && !high) {
        this.phase = "landing";
        this.drift = ahead({ x: 0, y: 0 }, d.heading, d.speed);
        return;
      }
    }
    if (heading !== undefined) bank = clamp(wrap(heading - d.heading) * 1.4, -DRONE.bank, DRONE.bank);
    d.bank += clamp(bank - d.bank, -0.9 * dt, 0.9 * dt);
    d.speed += clamp(d.wantSpeed - d.speed, -1.2 * dt, 1.2 * dt);
    d.heading = wrap(d.heading + ((9.81 * Math.tan(d.bank)) / d.speed) * dt);
    const climb = clamp((d.wantZ - d.z) * 0.25, d.auto === "land" ? -8 : -DRONE.climb, DRONE.climb);
    d.pitch += clamp(0.04 + climb / d.speed - d.pitch, -0.3 * dt, 0.3 * dt);
    d.z += climb * dt;
    Object.assign(d, ahead(d, d.heading, d.speed * dt));
    for (const v of this.smugglers) if (Math.hypot(apart(v, d), d.z) < HEARD) this.alarm(v, d, true);
    if (d.z > 30) return;
    for (const ship of [this.cutter, ...this.vessels.map((v) => ({ ...v, ...TYPES[v.kind] }))]) {
      const off = apart(ship, d),
        angle = bearing(ship, d) - ship.heading;
      if (d.z < ship.high && Math.abs(off * Math.cos(angle)) < ship.length / 2 && Math.abs(off * Math.sin(angle)) < ship.beam / 2) return this.lose(ship === this.cutter ? "Hit the cutter" : "Hit a ship", ship);
    }
    if (d.z > 0.5) return;
    d.z = 0;
    this.lose("Lost in the water");
  }
  /** Up on its tail, over the flight deck of the moving ship, and down onto it. */
  private settle(dt: number) {
    const { drone: d, drift, deck, cutter } = this,
      left = apart(d, deck),
      // It can always still stop at 2 m/s².
      closing = ahead(ahead({ x: 0, y: 0 }, bearing(d, deck), Math.min(DRONE.slow, 2 * Math.sqrt(left), 0.8 * left)), cutter.heading, cutter.speed),
      pull = Math.min(1, (4 * dt) / (apart(closing, drift) || 1));
    drift.x += (closing.x - drift.x) * pull;
    drift.y += (closing.y - drift.y) * pull;
    d.x += drift.x * dt;
    d.y += drift.y * dt;
    d.speed = Math.hypot(drift.x, drift.y);
    d.airborne += dt;
    d.bank -= clamp(d.bank, -0.9 * dt, 0.9 * dt);
    d.pitch = Math.min(Math.PI / 2, d.pitch + (Math.PI / 18) * dt);
    if (d.pitch > 1.4) d.heading = wrap(d.heading + clamp(wrap(cutter.heading - d.heading), -0.5 * dt, 0.5 * dt));
    d.z += left < 2 && d.pitch > 1.5 ? -Math.min(DRONE.climb, flare(d.z - deck.z)) * dt : clamp(OVERHEAD - d.z, -DRONE.climb * dt, DRONE.climb * dt);
    if (d.z > deck.z) return;
    this.ready();
    this.say("Stone", "On deck. We are refuelling it, launch when you like.", "good");
  }

  trackOf(v: Vessel) {
    return this.tracks.find((k) => k.vessel === v);
  }
  /** Where a contact should be by now. */
  reckon(k: Track): Track {
    return { ...k, ...ahead(k, k.heading, k.speed * Math.min(600, this.t - k.seen)) };
  }
  private fix(v: Vessel, source: string) {
    let track = this.trackOf(v);
    const found = !track;
    if (!track) {
      track = { id: "T-" + String(this.tracks.length + 1).padStart(2, "0"), vessel: v, x: 0, y: 0, heading: 0, speed: 0, seen: 0, source, status: "unknown", known: 0 };
      this.tracks.push(track);
    }
    Object.assign(track, { x: v.x, y: v.y, heading: v.heading, speed: v.speed, seen: this.t, source });
    if (found) this.say("V-BAT", `${v.name ? "AIS" : source}: new contact ${track.id}, ${compass(bearing(this.drone, v))}, ${(apart(this.drone, v) / NM).toFixed(1)} NM${v.name ? `, ${v.name}` : ", no AIS"}.`, "new");
    return track;
  }
  private sense() {
    const d = this.drone;
    if (this.t >= this.due.radar) {
      this.due.radar = this.t + 2.5; // one turn of the antenna
      for (const v of this.vessels) if (apart(v, d) < (v.name ? 60000 : TYPES[v.kind].radar) && this.random() < 0.85) this.fix(v, v.name ? "AIS" : "Radar");
    }
    if (!this.searching || this.t < this.due.search) return;
    this.due.search = this.t + 4;
    const forward = (p: Point) => Math.abs(wrap(bearing(d, p) - d.heading)) < Math.PI / 2;
    for (const v of this.vessels) if (apart(v, d) < TYPES[v.kind].search && forward(v) && this.random() < 0.45) this.fix(v, "Sea search");
    const cells = BOX / CELL,
      reach = TYPES.lpv.search; // the box counts as searched where even the hardest target would show
    for (let k = 0; k < cells * cells; k++) {
      const cell = { x: ((k % cells) + 0.5) * CELL - BOX / 2, y: BOX / 2 - (Math.floor(k / cells) + 0.5) * CELL };
      if (!this.covered[k] && apart(cell, d) < reach && forward(cell)) this.covered[k] = 1;
    }
  }

  /** The drone's metres to a point on the sea. */
  slant(p: Point) {
    return Math.hypot(apart(p, this.drone), this.drone.z);
  }
  /** Whether the camera could make out a vessel at all, in the picture it now shows. */
  visible(v: Vessel) {
    const type = TYPES[v.kind];
    return this.slant(v) < (this.camera.infrared ? type.infrared : type.lit ? type.infrared : 2600);
  }
  lock(track: Track | null) {
    const { camera } = this;
    if (this.phase === "deck" || this.phase === "crashed") return;
    camera.lock = track;
    camera.lost = 0;
    if (!track) return;
    this.selected = track;
    camera.on = true;
    this.aim(this.reckon(track));
  }
  private aim(p: Point) {
    this.camera.az = bearing(this.drone, p);
    this.camera.el = -Math.atan2(this.drone.z, apart(this.drone, p));
  }
  private film(dt: number) {
    const { camera } = this;
    if (!camera.on) return;
    const { lock } = camera;
    if (lock) {
      if (this.visible(lock.vessel)) {
        camera.lost = 0;
        this.fix(lock.vessel, "Camera");
        this.aim(lock.vessel);
        this.study(lock, dt);
      } else {
        this.aim(this.reckon(lock));
        if ((camera.lost += dt) > 6) {
          camera.lock = null;
          this.say("V-BAT", `${lock.id}: the camera lost it. ${camera.infrared ? "Fly closer." : "Try infrared."}`, "bad");
        }
      }
      return;
    }
    // By hand: whatever lies near the middle of the picture and is large enough to notice.
    for (const v of this.vessels) {
      const off = Math.hypot(wrap(bearing(this.drone, v) - camera.az), -Math.atan2(this.drone.z, apart(this.drone, v)) - camera.el);
      if (off < camera.width * 0.3 && this.visible(v) && this.span(v) > 0.006) this.study(this.fix(v, "Camera"), dt);
    }
  }
  /** The share of the picture's width that a vessel fills. */
  span(v: Vessel) {
    return TYPES[v.kind].length / (2 * this.slant(v) * Math.tan(this.camera.width / 2));
  }
  private study(track: Track, dt: number) {
    if (track.known >= 1 || this.span(track.vessel) < 0.06) return;
    track.known = Math.min(1, track.known + dt / 3);
    if (track.known === 1) this.say("V-BAT", `${track.id}: ${TYPES[track.vessel.kind].look}`, "new");
  }

  /** Put a mark on the sea for everyone: on the locked contact, or where the camera looks. */
  ping(): Ping | null {
    if (this.phase !== "flying") return null;
    const { camera, drone } = this,
      track = camera.lock ?? (camera.on ? null : this.selected);
    let at: Point | null = track && this.reckon(track);
    if (!at && camera.on && camera.el < -0.012) at = ahead(drone, camera.az, Math.min(25000, drone.z / Math.tan(-camera.el)));
    if (!at) {
      this.say("V-BAT", "Nothing to ping. Point the camera at the sea or select a contact.");
      return null;
    }
    const bale = this.bales.filter((b) => !b.marked && apart(b, at) < 250);
    for (const b of bale) b.marked = true;
    const hit = track ?? this.tracks.find((k) => apart(k.vessel, at) < 300) ?? null;
    if (hit && this.visible(hit.vessel)) this.fix(hit.vessel, "Camera");
    const ping: Ping = { x: at.x, y: at.y, n: this.pings.length + 1, at: this.t, label: hit?.id ?? (bale.length ? "Packages" : "") };
    this.pings.push(ping);
    this.say("V-BAT", `Ping ${ping.n}${ping.label && ` on ${ping.label}`}: ${position(ping)}.`);
    const boat = hit && this.units.find((u) => u.goal === hit && u.state === "going");
    if (boat) this.say(boat.id === "helo" ? "Helicopter" : "Boat", `Copy ping ${ping.n}, coming to ${compass(bearing(boat, at))}.`);
    else if (bale.length) this.say("Stone", `Ping ${ping.n} marked as evidence. We will pick it up.`, "good");
    return ping;
  }

  /** Tell the cutter something about a contact. */
  alert(kind: AlertKind, track = this.selected) {
    if (this.began === undefined) return;
    if (!track) return this.say("V-BAT", "Select a contact first.");
    const { vessel } = track,
      smuggler = !!TYPES[vessel.kind].smuggler,
      out = this.units.filter((u) => u.goal === track);
    this.tally.alerts++;
    this.say("V-BAT", `Alert on ${track.id}: ${ALERTS[kind].toLowerCase()}.`);
    const wrong = (text: string) => {
      this.tally.wrong++;
      this.say("Stone", text, "bad");
    };
    if (track.status === "held") return this.say("Stone", `${track.id} is already in custody.`);
    if (kind === "suspect") {
      if (out.some((u) => u.id !== "helo")) return this.say("Stone", `Copy, ${track.id} at ${position(this.reckon(track))}. A boat is on it.`);
      track.status = "suspect";
      const boat = this.units.filter((u) => u.id !== "helo" && (u.state === "aboard" || u.state === "returning")).sort((a, b) => apart(a, track) - apart(b, track))[0];
      if (!boat) return this.say("Stone", `Copy ${track.id}. Both boats are out, so we are heading there ourselves.`);
      if (boat.state === "aboard") boat.wait = 20;
      Object.assign(boat, { state: "going", goal: track, asked: false });
      this.say("Stone", `Copy ${track.id}. Launching the ${boat.name}. Keep eyes on it.`, "good");
    } else if (kind === "running") {
      if (vessel.alarmed === undefined || vessel.disabled) return wrong(`${track.id} looks steady from here. Check again.`);
      if (!track.reported) this.tally.reports++;
      track.reported = true;
      this.say("Stone", `Copy, ${track.id} is running. Boats, full speed.`, "good");
    } else if (kind === "overboard") {
      const near = this.bales.filter((b) => !b.marked && apart(b, vessel) < 6000);
      if (!near.length) return wrong(`We have nothing in the water near ${track.id}.`);
      for (const b of near) b.marked = true;
      this.tally.reports++;
      this.say("Stone", `Copy, ${near.length} ${near.length === 1 ? "package" : "packages"} in the water. Marked as evidence.`, "good");
    } else if (kind === "helicopter") {
      const helo = this.units[2];
      if (track.status !== "suspect") return wrong(`Report ${track.id} as a suspect first.`);
      if (helo.state !== "aboard" && helo.state !== "returning") return this.say("Stone", "The helicopter is already out.");
      if (helo.state === "aboard") helo.wait = 45;
      Object.assign(helo, { state: "going", goal: track, asked: false });
      this.say("Stone", `Launching the helicopter to ${track.id}.`, "good");
    } else {
      track.status = "cleared";
      for (const u of out) Object.assign(u, { state: u.wait > 0 ? "aboard" : "returning", goal: undefined, wait: 0 });
      if (smuggler) this.tally.wrong++;
      this.say("Stone", `Copy, ${track.id} is harmless.${out.length ? " Recalling the crew." : ""}`);
    }
  }

  /** Suspects that were reported while both boats were out get the first one that is free. */
  private relieve() {
    const waiting = this.tracks.find((k) => k.status === "suspect" && !k.vessel.escaped && !this.units.some((u) => u.id !== "helo" && u.goal === k)),
      boat = waiting && this.units.find((u) => u.id !== "helo" && (u.state === "aboard" || u.state === "returning"));
    if (!boat) return;
    if (boat.state === "aboard") boat.wait = 20;
    Object.assign(boat, { state: "going", goal: waiting, asked: false });
    this.say("Stone", `The ${boat.name} is free. Sending it to ${waiting.id}.`, "good");
  }

  private send(u: Unit, dt: number) {
    if (u.wait > 0) {
      if ((u.wait -= dt) <= 0) this.say(u.id === "helo" ? "Helicopter" : "Boat", `Away from the ship${u.goal ? `, heading for ${u.goal.id}` : ""}.`);
      return;
    }
    const helo = u.id === "helo",
      who = helo ? "Helicopter" : "Boat";
    const go = (to: Point, speed: number) => {
      u.speed += clamp(speed - u.speed, -4 * dt, 2.5 * dt);
      u.heading = wrap(u.heading + clamp(wrap(bearing(u, to) - u.heading), -0.5 * dt, 0.5 * dt));
      Object.assign(u, ahead(u, u.heading, u.speed * dt));
    };
    if (helo) u.z += clamp((u.state === "alongside" ? 35 : 120) - u.z, -8 * dt, 6 * dt);
    if (!u.goal) {
      go(this.cutter, u.top * 0.8);
      if (apart(u, this.cutter) < 120) u.state = "aboard";
      return;
    }
    const track = u.goal,
      v = track.vessel,
      type = TYPES[v.kind];
    // At night, from the water, a boat sees a dark hull only from close by.
    const sees = apart(u, v) < (helo ? 6000 : v.kind === "lpv" ? 1200 : 2500);
    if (sees) this.fix(v, who);
    if (sees && apart(u, v) < (helo ? 4000 : 2500)) this.alarm(v, u);
    const target = this.reckon(track);
    if (u.state === "going") {
      if (!sees && this.t - track.seen > 25 && apart(u, target) < 400) {
        if (!u.asked) this.say(who, `At the last position of ${track.id}. Nothing here. Ping it again.`, "bad");
        u.asked = true;
      } else if (this.t - track.seen < 5) u.asked = false;
      // Boats save the engines until someone reports that the target runs.
      const speed = u.asked ? 8 * KNOT : helo || track.reported ? u.top : Math.min(u.top, 34 * KNOT + (sees ? 4 * KNOT : 0));
      go(sees && apart(u, v) < 300 ? v : lead(u, target, speed), Math.min(speed, sees ? v.speed + Math.max(3, apart(u, v) / 12) : speed));
      if (sees && apart(u, v) < (helo ? 150 : 30)) Object.assign(u, { state: "alongside", since: 0 });
      return;
    }
    if (u.state !== "alongside") return;
    // Beside it, at its speed.
    const beside = ahead(ahead(v, v.heading + Math.PI / 2, (helo ? 45 : type.beam / 2 + 2.4) * (u.id === "oth" ? -1 : 1)), v.heading, -1),
      ease = 1 - Math.exp(-1.2 * dt);
    u.x += (beside.x - u.x) * ease;
    u.y += (beside.y - u.y) * ease;
    u.heading = wrap(u.heading + wrap(v.heading - u.heading) * ease);
    u.speed = v.speed;
    const before = u.since,
      passed = (at: number) => before < at && u.since >= at;
    u.since += dt;
    if (v.held !== undefined) {
      if (helo) Object.assign(u, { state: "returning", goal: undefined });
      return;
    }
    if (!type.smuggler) {
      if (!passed(helo ? 10 : 45)) return;
      this.tally.innocent++;
      track.status = "cleared";
      track.known = 1;
      this.say(who, `${track.id} is ${v.kind === "cargo" ? "a cargo ship on its route" : "only fishing"}. Wasted trip. Heading back.`, "bad");
      for (const o of this.units) if (o.goal === track) Object.assign(o, { state: "returning", goal: undefined, wait: 0 });
      return;
    }
    if (helo) {
      if (passed(4)) this.say(who, `Over ${track.id}. Hailing it to stop.`);
      if (passed(14) && !v.disabled) this.say(who, "It will not stop. Warning shots across the bow.");
      if (passed(26) && !v.disabled) {
        v.disabled = true;
        this.say(who, `Engines disabled. ${track.id} is dead in the water.`, "good");
      }
      return;
    }
    if (passed(3)) this.say(who, `Alongside ${track.id}. Boarding team is going across.`);
    // A crew that runs has to be shouldered to a stop first. The time needed drops when the helicopter stops it, so compare, do not wait for a crossing.
    if (u.since < (v.disabled || v.speed < 8 ? 20 : 50)) return;
    v.held = this.t;
    track.status = "held";
    track.known = 1;
    this.say(who, v.kind === "skiff" ? `${track.id} secured. Four people detained, about ${800 + 200 * v.bales} kg of cocaine aboard.` : `${track.id} secured. Three people detained, about 2,700 kg of cocaine aboard.`, "good");
  }

  /** The debrief: points, one row each. */
  score(): { label: string; points: number }[] {
    const held = this.smugglers.filter((v) => v.held !== undefined),
      last = Math.max(0, ...held.map((v) => v.held! - (this.began ?? 0))),
      marked = this.bales.filter((b) => b.marked).length;
    return [
      { label: `Smuggling boats stopped: ${held.length} of ${this.smugglers.length}`, points: 300 * held.length },
      { label: held.length === 2 ? `Time from launch: ${Math.round(last / 60)} min` : "Time from launch: not finished", points: held.length === 2 ? Math.max(0, 200 - 2 * Math.round(last / 60)) : 0 },
      { label: `Never heard your drone: ${this.smugglers.length - this.tally.heard} of ${this.smugglers.length}`, points: 50 * (this.smugglers.length - this.tally.heard) },
      { label: `Useful reports: ${this.tally.reports}`, points: 25 * this.tally.reports },
      { label: `Packages marked: ${marked} of ${this.bales.length}`, points: 10 * marked },
      { label: `Wrong alerts: ${this.tally.wrong}`, points: -10 * this.tally.wrong },
      { label: `Innocent boats boarded: ${this.tally.innocent}`, points: -100 * this.tally.innocent },
    ];
  }
}
