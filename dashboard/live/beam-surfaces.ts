// What moves on a fighter jet as it flies: control surfaces, speed brakes, nozzles and the pilot's head. The models carry these as
// parts called Hinge_KIND_SIDE (tools/fighter_kit.py), each with the hinge it turns about.
import type { Flight, Input } from "./beam-flight.ts";

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
const between = (a: number, b: number, x: number) => {
  const t = clamp((x - a) / (b - a), 0, 1);
  return t * t * (3 - 2 * t);
};
const round = (angle: number) => Math.atan2(Math.sin(angle), Math.cos(angle));

/** Where the pilot and the flight computer hold everything. Most go from -1 to 1, and right, up and open are positive. */
export interface Controls {
  roll: number;
  pull: number;
  yaw: number;
  flaps: number;
  /** Of the leading edge, by how near the wing is to its steepest angle. */
  droop: number;
  brake: number;
  head: number;
  /** By what share the lip of the nozzle opens. */
  nozzle: number;
}
export const neutral = (): Controls => ({ roll: 0, pull: 0, yaw: 0, flaps: 0, droop: 0, brake: 0, head: 0, nozzle: 0 });
/** How quickly each follows, per second: hydraulics are quick, flaps and speed brakes take a second or two. */
const PACE: Controls = { roll: 14, pull: 11, yaw: 11, flaps: 1.4, droop: 6, brake: 3.5, head: 3, nozzle: 4 };

/** How a nozzle stands at a throttle: half open at idle, drawn in at full dry power (`dry`), wide open with the afterburner. */
export const iris = (throttle: number, dry: number) => (throttle < dry ? 0.1 - (0.34 * throttle) / dry : -0.24 + (0.44 * (throttle - dry)) / (1 - dry));

/** Moves the controls of a flight. What it does shows most of them; its own pilot's `input` adds what the hand on the stick asks for. */
export class Hands {
  controls = neutral();
  private was: { roll: number; pitch: number } | null = null;
  private seconds = Math.random() * 60;
  move(flight: Flight, dry: number, dt: number, input?: Input) {
    const { was, controls } = this,
      g = flight.jet!.g;
    this.was = { roll: flight.roll, pitch: flight.pitch };
    this.seconds += dt;
    if (!was || dt <= 0) return;
    const asked = flight.speedAsked(),
      speed = input ? flight.speed : asked, // nobody else sends how fast they go
      rolling = clamp(round(flight.roll - was.roll) / dt / (0.5 * flight.rate), -1, 1),
      load = 1 / Math.max(0.1, Math.cos(flight.roll)),
      stick = input ? clamp(input.right + input.turn, -1, 1) : 0,
      lift = input ? input.lift : clamp((round(flight.pitch - was.pitch) / dt) * 3, -1, 1),
      flaps = 1 - between(1.25 * flight.slow, 1.75 * flight.slow, speed);
    const goal: Controls = {
      roll: clamp(rolling + 0.25 * stick, -1, 1),
      pull: clamp((0.75 * (load - 1)) / (g - 1) + 0.6 * lift, -1, 1),
      yaw: clamp(0.4 * rolling + 0.7 * (input?.turn ?? 0), -1, 1),
      flaps,
      droop: clamp(1.1 * load * ((0.85 * flight.slow) / Math.max(speed, 1)) ** 2 + 0.25 * Math.max(0, lift), 0, 1),
      brake: input ? between(4, 30, speed - asked) : 0,
      // It looks into the turn, and round the sky meanwhile.
      head: clamp(1.1 * Math.sin(flight.roll) + 0.5 * stick + 0.3 * Math.sin(this.seconds * 0.7) * Math.sin(this.seconds * 0.23), -1, 1),
      nozzle: iris(flight.throttle, dry),
    };
    for (const key of Object.keys(goal) as (keyof Controls)[]) controls[key] += (goal[key] - controls[key]) * (1 - Math.exp(-PACE[key] * dt));
  }
}

const DEGREE = Math.PI / 180;
/** How far a part turns about its hinge, in radians: rear edges go down, leading edges down, rudders to the right, brakes open. */
export function deflection(name: string, { roll, pull, yaw, flaps, droop, brake, head }: Controls) {
  const [, kind = "", side] = name.split("_"),
    left = side?.[0] === "R" ? -1 : 1; // to roll right the left rear edge goes down
  if (kind.startsWith("slat")) return 25 * DEGREE * Math.max(droop, 0.8 * flaps);
  switch (kind) {
    case "flaperon":
      return DEGREE * clamp(20 * flaps + 7 * pull + 20 * left * roll, -23, 32);
    case "aileron":
      return DEGREE * clamp(12 * flaps + 24 * left * roll, -25, 35);
    case "flap":
      return DEGREE * clamp(30 * flaps + 6 * pull + 5 * left * roll, -8, 40);
    case "tail":
      return DEGREE * clamp(-17 * pull + 7 * left * roll, -24, 14);
    case "rudder":
      return DEGREE * 22 * yaw;
    case "brake":
      return DEGREE * 45 * brake;
    case "head":
      return DEGREE * -48 * head;
    default:
      return 0;
  }
}

/** A pilot's check of the controls before take-off, for the hangar: each in turn, over and over. */
export function check(seconds: number): Controls {
  const t = seconds % 24,
    wave = (from: number) => (t > from && t < from + 4 ? Math.sin(((t - from) * Math.PI) / 2) : 0),
    hold = (from: number, to: number) => between(from, from + 1, t) * (1 - between(to - 1, to, t));
  return { roll: wave(1), pull: wave(5.5), yaw: wave(10), flaps: hold(14, 18), droop: hold(14, 18), brake: hold(16, 20), head: 0.6 * Math.sin(seconds * 0.5), nozzle: -0.02 + 0.22 * Math.sin(seconds * 0.8) };
}
