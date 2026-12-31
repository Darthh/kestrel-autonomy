// The flights of a Monte Carlo scenario as the 3D view shows them: where every seed's drone is at a time, and how it lies.
import { proxy } from "./airframes.ts";
import type { Airframe } from "./airframes.ts";

/** One seed's flight from tracks/<scenario>.json, a sample a second: decimetres north, east and up, hundredths of a radian of heading,
 *  and for an aircraft with a wing whether it flies on it. */
export interface Track {
  seed: number;
  passed: boolean;
  n: number[];
  e: number[];
  u: number[];
  yaw: number[];
  wing?: number[];
}
export interface Tracks {
  airframe: Airframe;
  rotors: number;
  /** The ship that it flies from: m/s, its course at the start in degrees, and how fast it turns, degrees a second. */
  ship: [speed: number, course: number, turn: number] | null;
  /** The engine's `buildings` key: a foot, a top and a number of corners, and north and east of each. */
  buildings: string;
  seeds: Track[];
}
/** What the results page knows of the run on show, and gives this view (app.ts). */
export interface Run {
  scenario: string;
  seed: number;
  home: number[];
  fence_radius: number;
  waypoints: number[][];
  no_fly_zones: [number, number, number, number, number | null][];
  windows: Record<string, [number, number][]>;
  t: number[];
  en: number[];
  ee: number[];
  err: number[];
  sig3: number[];
  segments: [number, number, string, string][];
  events: { t: number; kind: string; detail: string }[];
}

/** The number of a sample list at a time, between two samples as a smooth curve through them. */
export function smooth(list: number[], t: number) {
  const last = list.length - 1,
    i = Math.max(0, Math.min(last - 1, Math.floor(t))),
    s = Math.max(0, Math.min(1, t - i)),
    [a, b, c, d] = [i - 1, i, i + 1, i + 2].map((k) => list[Math.max(0, Math.min(last, k))]);
  return b + 0.5 * s * (c - a + s * (2 * a - 5 * b + 4 * c - d + s * (3 * (b - c) + d - a)));
}
/** Metres north, east and up of home. */
export const spot = ({ n, e, u }: Track, t: number) => [n, e, u].map((list) => smooth(list, t) / 10);

const G = 9.81;
const bound = (v: number, most: number) => Math.max(-most, Math.min(most, v));
/** How it lies at a time. The simulator's record has only the heading, so the rest follows from the motion: rotors lean into where
 *  they push, a wing banks into its turn, and a tail-sitter stands upright until it flies on its wing. Radians. */
export function lie(track: Track, t: number, airframe: Airframe) {
  const step = 0.6,
    [before, now, after] = [-step, 0, step].map((d) => spot(track, t + d)),
    speed = after.map((v, i) => (v - before[i]) / (2 * step)),
    push = after.map((v, i) => (v + before[i] - 2 * now[i]) / step ** 2 + 0.18 * speed[i]), // and against the air
    across = Math.hypot(speed[0], speed[1]);
  const i = Math.max(0, Math.min(track.yaw.length - 2, Math.floor(t))),
    turn = (track.yaw[i + 1] - track.yaw[i]) / 100,
    heading = track.yaw[i] / 100 + Math.max(0, Math.min(1, t - i)) * Math.atan2(Math.sin(turn), Math.cos(turn));
  const [sin, cos] = [Math.sin(heading), Math.cos(heading)],
    hover = { yaw: heading, pitch: -bound((push[0] * cos + push[1] * sin) / G, 0.55), roll: bound((push[1] * cos - push[0] * sin) / G, 0.55) };
  if (airframe === "tailsitter") hover.pitch += Math.PI / 2;
  const wing = track.wing && across > 4 ? Math.max(0, Math.min(1, smooth(track.wing, t))) : 0;
  if (!wing) return { ...hover, speed: Math.hypot(...speed) };
  const course = Math.atan2(speed[1], speed[0]),
    side = push[1] * Math.cos(course) - push[0] * Math.sin(course),
    off = course - heading;
  return {
    yaw: heading + wing * Math.atan2(Math.sin(off), Math.cos(off)),
    pitch: hover.pitch + wing * (Math.atan2(speed[2], across) + 0.04 - hover.pitch),
    roll: hover.roll + wing * (bound(Math.atan(side / G), 1) - hover.roll),
    speed: Math.hypot(...speed),
  };
}

/** The outline of a ship's hull at a time, metres north and east of home, where its deck is at the start (ship.cpp). */
export function hull([speed, course, turn]: [number, number, number], t: number) {
  const [start, now] = [course, course + turn * t].map((a) => (a * Math.PI) / 180),
    round = (turn * Math.PI) / 180,
    [n, e] = round ? [(speed / round) * (Math.sin(now) - Math.sin(start)), (speed / round) * (Math.cos(start) - Math.cos(now))] : [speed * t * Math.cos(start), speed * t * Math.sin(start)];
  return [[-12, -5], [-12, 5], [13, 6], [19, 4.8], [24, 0], [19, -4.8], [13, -6], [-12, -5]].map(([x, y]) => [n + x * Math.cos(now) - y * Math.sin(now), e + x * Math.sin(now) + y * Math.cos(now)]);
}
/** The aircraft that this view can show for a scenario: those of the hangar that fly the same way, a likely one first. */
export function choices({ airframe, rotors }: Pick<Tracks, "airframe" | "rotors">) {
  const first = { multirotor: rotors === 6 ? "vampire" : "bolt", tailsitter: "vbat", vtol: "shark" }[airframe];
  return [first, ...Object.keys(proxy).filter((id) => proxy[id] === airframe && id !== first)];
}
/** The edges of the scenario's own buildings: north, east and up of both ends of each. */
export function edges(buildings: string) {
  const v = buildings.split(/[\s,]+/).filter(Boolean).map(Number),
    out: number[][] = [];
  for (let k = 0; k + 2 < v.length; ) {
    const [foot, top, corners] = v.slice(k, k + 3),
      ring = Array.from({ length: corners }, (_, i) => v.slice(k + 3 + 2 * i, k + 5 + 2 * i));
    ring.forEach(([n, e], i) => {
      const [n1, e1] = ring[(i + 1) % corners];
      out.push([n, e, foot, n1, e1, foot], [n, e, top, n1, e1, top], [n, e, foot, n, e, top]);
    });
    k += 3 + 2 * corners;
  }
  return out;
}
