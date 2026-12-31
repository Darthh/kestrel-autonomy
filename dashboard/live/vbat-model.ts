// What the page of V-BAT Sim sees of its patrol, in metres (x east, y north), seconds and radians. The patrol itself is C++:
// src/pages/patrol.cpp, in kestrel_live.wasm.

export const KNOT = 1852 / 3600,
  NM = 1852,
  FOOT = 0.3048;
/** The side of the search box and of one of its cells, metres. */
export const BOX = 40000,
  CELL = 1000;
/** Metres of the flight deck above the sea. */
export const DECK = 7.4;
export const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const TURN = 2 * Math.PI;
/** An angle between -π and π. */
export const wrap = (a: number) => a - TURN * Math.round(a / TURN);
type Point = { x: number; y: number };
export const apart = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);
/** The compass bearing from one point to another, radians. */
export const bearing = (from: Point, to: Point) => Math.atan2(to.x - from.x, to.y - from.y);
export const compass = (heading: number) => String(Math.round((((heading % TURN) + TURN) % TURN) * (180 / Math.PI)) % 360).padStart(3, "0") + "°";

/** What to tell the cutter, by the number of its key less one. */
export const ALERTS = ["Suspect vessel, send a boat", "It is running", "Packages overboard", "Request the helicopter", "Harmless, stand down"];
interface Mover extends Point {
  heading: number;
  speed: number;
}
interface Vessel extends Mover {
  kind: "skiff" | "lpv" | "panga" | "longliner" | "cargo";
  /** What it broadcasts on AIS, or "". */
  name: string;
  length: number;
  beam: number;
  smuggler: boolean;
  /** It noticed that it is being watched, and it was boarded. */
  alarmed: boolean;
  held: boolean;
}
export type Status = "unknown" | "suspect" | "cleared" | "held";
/** Length and beam of each Legend-class cutter in the formation, metres. */
export const SHIP_LENGTH = 127.4, SHIP_BEAM = 16.5;
/** The two escorts of the V formation: Bertholf on Stone's starboard quarter, Waesche on her port quarter. */
export const ESCORTS = [
  { model: "nsc750", name: "Bertholf", hull: "WMSL-750", trail: 178, lateral: 132 },
  { model: "nsc751", name: "Waesche", hull: "WMSL-751", trail: 178, lateral: -132 },
] as const;
export interface FleetShip {
  model: "nsc758" | "nsc750" | "nsc751";
  name: string;
  hull: string;
  x: number;
  y: number;
  heading: number;
  speed: number;
  length: number;
  beam: number;
  /** Metres astern of the guide and to starboard of her track. */
  trail: number;
  lateral: number;
  lead: boolean;
}
interface Scout extends Mover {
  hull: 750 | 751;
  returning: boolean;
  destination: Point;
}
/** Three cutters in V formation, derived from the guide (Stone): the escorts hold station astern to either quarter. */
export function fleet(cutter: Mover, scout?: Scout | null): FleetShip[] {
  const f = [Math.sin(cutter.heading), Math.cos(cutter.heading)],
    r = [Math.cos(cutter.heading), -Math.sin(cutter.heading)],
    ship = (model: FleetShip["model"], name: string, hull: string, trail: number, lateral: number, lead = false): FleetShip => ({
      model, name, hull, trail, lateral, lead,
      x: cutter.x - f[0] * trail + r[0] * lateral,
      y: cutter.y - f[1] * trail + r[1] * lateral,
      heading: cutter.heading,
      speed: cutter.speed,
      length: SHIP_LENGTH,
      beam: SHIP_BEAM,
    });
  const formation = [ship("nsc758", "Stone", "WMSL-758", 0, 0, true), ...ESCORTS.map((e) => ship(e.model, e.name, e.hull, e.trail, e.lateral))];
  if (scout) {
    const detached = formation.find((v) => v.model === "nsc" + scout.hull)!;
    const { x, y, heading, speed } = scout;
    Object.assign(detached, { x, y, heading, speed });
  }
  return formation;
}
/** What the crew of the drone knows about a vessel. */
export interface Track extends Mover {
  id: string;
  vessel: Vessel;
  /** When it was last seen, and by what. */
  seen: number;
  source: string;
  status: Status;
  /** How far the camera has got with telling what it is, 0 to 1, and what that is. */
  known: number;
  look: string;
  /** Whether the camera could make it out, and the share of the picture's width it fills. */
  visible: boolean;
  span: number;
  /** Where it should be by now. */
  now: Point;
}
interface Unit extends Mover {
  id: "lri" | "oth" | "helo";
  z: number;
  length: number;
  state: "aboard" | "going" | "alongside" | "returning";
  /** Seconds until it is off the ship. */
  wait: number;
  goal?: Track;
}
export type Auto = "hand" | "point" | "orbit" | "search" | "land";
/** What the pilot's hands ask for, each from -1 to 1. */
export interface Hands {
  turn: number;
  climb: number;
  throttle: number;
}
interface State {
  t: number;
  phase: "deck" | "launch" | "flying" | "landing" | "crashed" | "over";
  wreck: { since: number; why: string };
  scout: Scout | null;
  cutter: Mover & { length: number; beam: number };
  drone: Mover & { z: number; pitch: number; bank: number; auto: Auto; airborne: number; fuel: number };
  /** The gimbal: compass direction and elevation of the view, its width in radians, and how far off and where it looks at the sea. */
  camera: { on: boolean; infrared: boolean; az: number; el: number; width: number; zoom: number; range: number; place: string; lock?: Track };
  vessels: Vessel[];
  tracks: Track[];
  units: Unit[];
  pings: (Point & { n: number; at: number })[];
  bales: Point[];
  radio: { t: number; from: string; text: string; tone: string }[];
  /** The debrief, once it is over. */
  score: { label: string; points: number }[];
  searching: boolean;
  goal: Point;
  selected?: Track;
  alerts: number;
  /** The share of the box that the sea search has covered, and a 0 or 1 for each cell, row by row from the north-west. */
  share: number;
  covered: string;
  advice: string;
}
export interface Patrol extends State {}
export class Patrol {
  private engine: KestrelModule;
  constructor(engine: KestrelModule, seed = Math.floor(Math.random() * 1e9)) {
    this.engine = engine;
    this.radio = [];
    this.tracks = [];
    this.call("new", seed);
  }
  /** Give a command to the patrol, one of kl_patrol_* in apps/kestrel_live_wasm.cpp, and read what came of it. */
  call(command: string, ...args: number[]) {
    const answer = this.engine.ccall("kl_patrol_" + command, "number", args.map(() => "number"), args);
    this.read();
    return answer;
  }
  step(dt: number, steps: number, hands: Hands) {
    for (let k = 0; k < steps; k++) this.engine.ccall("kl_patrol_step", null, ["number", "number", "number", "number"], [dt, hands.turn, hands.climb, hands.throttle]);
    this.read();
  }
  private read() {
    const now = JSON.parse(this.engine.ccall("kl_patrol_state", "string", ["number"], [this.radio.length]));
    // Contacts and vessels come as indices, -1 for none. A contact stays the same object, so that the page can compare them.
    this.tracks = now.tracks.map((k: { vessel: number }, i: number) => Object.assign(this.tracks[i] ?? {}, k, { vessel: now.vessels[k.vessel] }));
    now.camera.lock = this.tracks[now.camera.lock];
    for (const unit of now.units) unit.goal = this.tracks[unit.goal];
    this.radio.push(...now.radio);
    Object.assign(this, now, { tracks: this.tracks, radio: this.radio, selected: this.tracks[now.selected] });
  }
}
