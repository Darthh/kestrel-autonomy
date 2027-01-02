// Races over KestrelBeam: rings to fly through in order, the clock, and the best run of each aircraft, which is kept on this
// device and flies along as a ghost.
import type { Flight } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";
import type { Actor, BeamScene, Program } from "./beam-scene.ts";
import { ringFragment, ringVertex } from "./beam-shaders.ts";

export interface Course {
  /** Best runs are kept under it, here and on the leaderboards: give a course another one when its rings move, or when the aircraft fly differently. */
  id: string;
  name: string;
  /** Of the rings, metres. */
  radius: number;
  /** The middle of each ring in the area's metres. The first starts the clock and the last stops it. */
  rings: Vec3[];
}
export const COURSES: Record<string, Course[]> = {
  florida: [
    // Round the old town, past Fort Zachary Taylor, the cruise ship and Mallory Square, and back over the lighthouse to the Southernmost Point.
    { id: "key-west-1", name: "Key West", radius: 24, rings: [
      [-29341, 29869, 40], [-29592, 30424, 45], [-29430, 31032, 45], [-29132, 31641, 40], [-28675, 32193, 40], [-27966, 32025, 45], [-28019, 31194, 50], [-28072, 30596, 55], [-27719, 30030, 40],
    ] },
    // Along the Malecón, through the channel below El Morro, round the harbor and back past the Capitolio's dome.
    { id: "havana-1", name: "Havana Harbor", radius: 26, rings: [
      [-88973, -124229, 55], [-87747, -124625, 55], [-86827, -124909, 55], [-85953, -124472, 45], [-85441, -124497, 38], [-84676, -124979, 45], [-84271, -125646, 45], [-84788, -126363, 60], [-85759, -126079, 95],
      [-85910, -125690, 100], [-85752, -125082, 75],
    ] },
  ],
  hormuz: [
    // Through the Dubai Frame, along the beaches to Burj Al Arab, over the Palm and round Atlantis to Ain Dubai.
    { id: "dubai-1", name: "Dubai Coast", radius: 26, rings: [
      [-64114, -87030, 78], [-64447, -87866, 72], [-65400, -87900, 110], [-69700, -88700, 60], [-72700, -92700, 45], [-75000, -96000, 45], [-76620, -97460, 90], [-77600, -99500, 60], [-81000, -100900, 130],
      [-82790, -98850, 160], [-84700, -101600, 70], [-83020, -104640, 130],
    ] },
    // Along Khor ash Sham between the cliffs of Musandam.
    { id: "fjords-1", name: "Musandam Fjords", radius: 30, rings: [
      [31060, 20720, 45], [33460, 21720, 40], [35000, 21300, 40], [35860, 19500, 45], [37060, 18320, 45], [39460, 18920, 50], [41260, 20200, 40], [43060, 20420, 40], [45460, 20320, 45], [46660, 20120, 60],
    ] },
  ],
  "san-diego": [
    // Up Broadway between the towers, down into Petco Park, over the Convention Center and the Rady Shell, between the Grand Hyatt's
    // two towers and across the deck of USS Midway.
    { id: "towers-2", name: "Downtown Towers", radius: 14, rings: [
      [8380, -8955, 38], [8905, -8955, 38], [9385, -8955, 45], [9775, -9560, 78], [9795, -9850, 40], [9420, -10080, 75], [8990, -10150, 46], [8575, -9850, 50],
      [8742, -9580, 78], [8750, -9195, 62], [8090, -9168, 42],
    ] },
    // From the airport's end of the bay under the Coronado Bridge, along the fleet and back to the Hotel del Coronado.
    { id: "bridge-2", name: "Coronado Bridge", radius: 26, rings: [
      [6900, -8250, 45], [7750, -9500, 40], [8900, -10700, 40], [9900, -11350, 36], [10150, -11825, 31], [11500, -12750, 45], [10900, -13600, 60], [9100, -13500, 70], [7680, -12880, 65],
    ] },
    { id: "la-jolla-2", name: "La Jolla Coast", radius: 26, rings: [
      [130, -150, 42], [-1350, 1900, 40], [-2050, 3900, 45], [-1750, 5650, 40], [-1050, 6200, 45], [430, 7760, 42], [650, 10250, 125], [2238, 9395, 185],
    ] },
  ],
  "north-county": [
    { id: "harbor-2", name: "Oceanside Harbor", radius: 16, rings: [
      [-11500, 300, 32], [-11760, 900, 32], [-12250, 2000, 32], [-12450, 2700, 35], [-12950, 3600, 35], [-12100, 3300, 40], [-11348, 1180, 48],
    ] },
    { id: "coast-2", name: "Coast Run", radius: 28, rings: [
      [-11800, 900, 45], [-10300, -900, 45], [-8500, -2900, 55], [-6500, -5600, 60], [-5254, -6715, 80], [-3700, -8900, 110], [-2650, -10350, 60], [-4700, -10750, 45], [-4240, -13000, 45], [-3480, -15156, 45],
    ] },
  ],
};

/** Seconds between two points of a kept run. */
const EVERY = 0.1;
const POINTS = 3072; // of a ring's tube: 64 x 8 cells of two triangles, as ringVertex has them

/** The way a course leads through one of its rings: level, and halfway between the ways to it and on from it. */
export function through({ rings }: Course, i: number): [east: number, north: number] {
  const leg = (from: Vec3 | undefined, to: Vec3 | undefined) => {
    if (!from || !to) return [0, 0];
    const [x, y] = [to[0] - from[0], to[1] - from[1]];
    return [x / Math.hypot(x, y), y / Math.hypot(x, y)];
  };
  const [a, b] = [leg(rings[i - 1], rings[i]), leg(rings[i], rings[i + 1])];
  const [x, y] = [a[0] + b[0], a[1] + b[1]];
  return [x / Math.hypot(x, y), y / Math.hypot(x, y)];
}

/** Seconds that a course takes at least, from ring to ring by the shortest way. A dive adds a little to the top speed. */
export const quickest = ({ rings, radius }: Course, topSpeed: number) =>
  rings.slice(1).reduce((sum, [x, y], i) => sum + Math.hypot(x - rings[i][0], y - rings[i][1]) - 2 * radius, 0) / (topSpeed + 5);

/** Put a flight that has just begun on the line to the first ring, a few seconds before it. */
export function lineUp(course: Course, flight: Flight) {
  const [x, y, z] = course.rings[0],
    [east, north] = through(course, 0),
    before = Math.max(60, Math.min(500, flight.top * 2.5));
  flight.p = [x - east * before, y - north * before, z];
  flight.yaw = Math.atan2(east, north);
  if (!flight.hovers) flight.v = flight.ahead(flight.speedAsked());
  flight.lasts = Infinity; // the longest course is further than the smallest drones get
}

/** Where a ghost was, every EVERY seconds from the first ring: x, y, z, yaw, pitch, roll. */
type Path = number[][];
export interface Run {
  /** Seconds from the first ring to the last. */
  time: number;
  path: Path;
}

export class Race {
  declare course: Course;
  /** How many rings are behind. */
  passed = 0;
  time = 0;
  path: Path = [];
  private declare was: Vec3;
  constructor(course: Course, flight: Flight) {
    this.course = course;
    this.was = [...flight.p];
  }
  get done() {
    return this.passed === this.course.rings.length;
  }

  /** The flight went on for `dt` seconds. True when that took it through the next ring, from either side. */
  step(flight: Flight, dt: number) {
    const { was, course, passed } = this,
      now: Vec3 = [...flight.p];
    this.was = now;
    if (this.done) return false;
    const ring = course.rings[passed],
      [east, north] = through(course, passed);
    const [a, b] = [was, now].map((p) => (p[0] - ring[0]) * east + (p[1] - ring[1]) * north);
    const share = a / (a - b); // of this step, up to the ring's plane
    const hit = a !== b && a < 0 !== b < 0 && Math.hypot(...ring.map((v, i) => was[i] + (now[i] - was[i]) * share - v)) <= course.radius;
    if (hit) this.passed++;
    if (hit && !passed) this.time = (1 - share) * dt;
    else if (passed) this.time += this.done ? share * dt : dt;
    if (this.passed && this.time >= this.path.length * EVERY)
      this.path.push([...now.map((v) => v.toFixed(2)), ...[flight.yaw, flight.pitch, flight.roll].map((v) => v.toFixed(3))].map(Number));
    return hit;
  }
}

/** Put a ghost where it was so many seconds into its run. */
export function haunt(ghost: Flight, path: Path, time: number) {
  const at = Math.min(path.length - 1, time / EVERY),
    a = path[Math.floor(at)],
    b = path[Math.ceil(at)];
  const [x, y, z, yaw, pitch, roll] = a.map((v, i) => v + (b[i] - v) * (at % 1));
  Object.assign(ghost, { p: [x, y, z], yaw, pitch, roll });
}

const KEY = "kestrel-races";
/** Characters that the runs may take of the 5 million that the whole site has on a device. A minute takes about 25,000. */
const ROOM = 1.5e6;
type Runs = Record<string, Run>;
const runs = (): Runs => {
  try {
    return JSON.parse(localStorage.getItem(KEY)!) ?? {};
  } catch {
    return {}; // storage is blocked, or holds something else
  }
};
/** The best run of an aircraft on a course: a jet's says nothing about a quadcopter's. */
export const best = (course: Course, aircraft: string): Run | undefined => {
  const run = runs()[`${course.id}/${aircraft}`];
  // The middle of Florida Sim's map went 16 km west on January 1, 2027, and a run from before with it.
  if (run?.path.length && run.path[0][0] < course.rings[0][0] - 8000) for (const at of run.path) at[0] += 16000;
  return run;
};
/** Keep a run if it is the best. Where there is no room for all, the ghosts that were kept first go, and their times stay. */
export function keep(course: Course, aircraft: string, { time, path }: Run) {
  const { [`${course.id}/${aircraft}`]: old, ...all } = runs();
  if (old && old.time <= time) return;
  all[`${course.id}/${aircraft}`] = { time, path };
  for (const run of Object.values(all)) {
    if (JSON.stringify(all).length < ROOM) break;
    run.path = [];
  }
  try {
    localStorage.setItem(KEY, JSON.stringify(all));
  } catch {} // the race still counts for the pilot
}

/** The best times on a course with one aircraft, as worker/races.ts has them. */
export interface Board {
  /** One's username, if one is signed in. */
  you: string | null;
  top: { name: string; time: number }[];
  mine: { place: number; time: number } | null;
}
/** Ask for a leaderboard, and first put a time on it. "guest" for a time without an account, and null where there is no server. */
export async function leaders(course: Course, aircraft: string, time?: number): Promise<Board | "guest" | null> {
  const race = { course: course.id, aircraft };
  try {
    const reply = await (time === undefined
      ? fetch("/api/races?" + new URLSearchParams(race))
      : fetch("/api/races", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ ...race, time }) }));
    if (reply.status === 401) return "guest";
    return reply.ok ? ((await reply.json()) as Board) : null;
  } catch {
    return null; // a mirror, a local copy, or offline
  }
}

/** 1:04.27 */
export const clock = (seconds: number) => {
  const hundredths = Math.floor(seconds * 100 + 1e-6);
  return `${Math.floor(hundredths / 6000)}:${((hundredths % 6000) / 100).toFixed(2).padStart(5, "0")}`;
};

/** Draws the ring to fly through, and faintly the one after it. */
export class Rings implements Actor {
  race: Race | null = null;
  private paint?: Program;
  draw(scene: BeamScene, use: (p: Program) => void, casting = false) {
    const { race } = this;
    if (!race || race.done || casting) return;
    const { gl } = scene,
      { course, passed } = race;
    this.paint ??= scene.compile(ringVertex, ringFragment);
    const { at } = this.paint;
    use(this.paint);
    gl.bindVertexArray(null);
    gl.uniform1f(at("radius"), course.radius);
    course.rings.slice(passed, passed + 2).forEach((ring, k) => {
      gl.uniform3fv(at("place"), ring);
      gl.uniform2fv(at("ahead"), through(course, passed + k));
      gl.uniform1f(at("later"), k);
      gl.drawArrays(gl.TRIANGLES, 0, POINTS);
    });
  }
}
