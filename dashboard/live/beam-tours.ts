// The two AI pilots of KestrelBeam. Each flies a round of well-known places the way a person looks round
// a city: wide curves on the way, a circle or more round each place, now faster and now slower.
// A tour is worked out from the date and the clock alone, so everyone sees the same pilot in the same
// place and no server has a part in it.
import type { World } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";

interface Style {
  aircraft: string;
  hovers: boolean;
  /** m/s on the way and round a place. */
  speed: number;
  slow: number;
  /** The most it takes in a bend, m/s²: it slows down for a tighter one. */
  pull: number;
  /** Of the circles, m. */
  radius: number;
  /** Metres above the ground, lowest round a place. */
  height: [number, number];
  /** Landmarks of beam-labels.ts, for each part of the county, for Florida Sim and for Hormuz Sim. The first round with three places on the map is flown. */
  rounds: string[][];
}
export const STYLES: Style[] = [
  { aircraft: "xbat", hovers: false, speed: 88, slow: 72, pull: 15, radius: 620, height: [190, 420], rounds: [
    ["USS Midway", "Coronado Bridge", "Hotel del Coronado", "Cabrillo National Monument", "Ocean Beach Pier", "Crystal Pier", "La Jolla Cove", "Torrey Pines Gliderport", "Geisel Library", "Mount Soledad Cross", "SeaWorld", "Old Town"],
    ["Oceanside Pier", "Oceanside Harbor", "Mission San Luis Rey", "Lake Calavera", "Cal State San Marcos", "Lake Hodges", "San Elijo Lagoon", "Moonlight Beach", "Legoland California"],
    ["Key West Lighthouse", "Fort Zachary Taylor", "Southernmost Point", "Key West International Airport", "Naval Air Station Key West", "Mallory Square"],
    ["Jumeirah Beach Hotel", "Atlantis, The Palm", "Ain Dubai", "Mall of the Emirates", "Meydan Racecourse", "Dubai Creek Dhow Wharf", "Jumeirah Mosque"],
  ] },
  { aircraft: "ghostx", hovers: true, speed: 17, slow: 7, pull: 3.5, radius: 85, height: [55, 120], rounds: [
    ["USS Midway", "Star of India", "County Administration Center", "San Diego Zoo", "Balboa Park", "Petco Park", "San Diego Convention Center", "Rady Shell", "Seaport Village"],
    ["Oceanside Pier", "Top Gun House", "Oceanside Harbor", "Oceanside Airport"],
    ["Castillo del Morro", "Castillo de la Punta", "Museo de la Revolución", "El Capitolio", "Edificio Bacardí", "Catedral de La Habana", "Castillo de la Real Fuerza", "Cristo de La Habana"],
    ["Dubai Fountain", "Dubai Opera", "Museum of the Future", "Dubai Frame", "Dubai World Trade Centre", "Jumeirah Mosque"],
  ] },
];
const DAY = 86400,
  G = 9.81,
  /** Points of the curve's table for each of its corners. */
  FINE = 24;
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

/** Numbers from 0 to 1 that are the same for the same seed (mulberry32). */
function dice(seed: number) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** x, y, height over the ground and the speed wished for. */
type Corner = [x: number, y: number, h: number, v: number];

export class Tour {
  declare style: Style;
  declare stops: [number, number][];
  declare name: string;
  corners: Corner[] = [];
  /** Seconds from the start at every point of the table. */
  times: number[] = [0];
  /** Its height and how it lay last, which follow what is wanted as they would a hand on the stick. */
  was: { z: number; yaw: number; pitch: number; roll: number } | null = null;

  /** `day` counts days since 1970: each has its own curves, circles and direction. */
  constructor(style: Style, stops: [number, number][], day: number) {
    const roll = dice(day * 7919 + style.aircraft.length * 104729 + style.speed);
    this.style = style;
    this.name = `Pilot ${1000 + Math.floor(roll() * 9000)}`;
    this.stops = roll() < 0.5 ? stops : [...stops].reverse();
    const { speed, slow, pull, radius, height } = style,
      between = (a: number, b: number) => a + (b - a) * roll();
    this.stops.forEach(([x, y], i) => {
      const [px, py] = this.stops.at(i - 1)!,
        [nx, ny] = this.stops[(i + 1) % this.stops.length];
      // Round it, from the side it comes from, until it can leave for the next one.
      const way = roll() < 0.5 ? 1 : -1,
        from = Math.atan2(py - y, px - x) + way * 1.1,
        to = Math.atan2(ny - y, nx - x) - way * 1.1,
        round = 2 * Math.PI,
        sweep = ((((to - from) * way) % round) + round) % round + (roll() < 0.6 ? round : 0),
        steps = Math.max(2, Math.round(sweep / 0.7)),
        look = Math.floor(roll() * steps);
      for (let k = 0; k <= steps; k++) {
        const a = from + (way * sweep * k) / steps,
          r = radius * between(0.85, 1.25);
        // Someone with a drone that hovers all but stops to look.
        this.corners.push([x + r * Math.cos(a), y + r * Math.sin(a), between(height[0], height[0] * 1.3), style.hovers && Math.abs(k - look) < 2 ? 1.5 : slow * between(0.85, 1.2)]);
      }
      // On to the next in long bends, never in a line.
      const far = Math.hypot(nx - x, ny - y),
        bends = clamp(Math.round(far / (radius * 4) - 0.3), 0, 7);
      let side = roll() < 0.5 ? 1 : -1;
      for (let k = 1; k <= bends; k++, side = -side) {
        const f = k / (bends + 1),
          off = side * Math.min(far * 0.14, radius * 1.6) * between(0.5, 1);
        this.corners.push([x + (nx - x) * f - ((ny - y) / far) * off, y + (ny - y) * f + ((nx - x) / far) * off, between(height[0] * 1.2, height[1]), speed * between(0.85, 1.15)]);
      }
    });
    const count = this.corners.length * FINE,
      points = Array.from({ length: count }, (_, k) => this.curve(k / FINE)),
      apart = (k: number) => Math.hypot(points[(k + 1) % count][0] - points[k][0], points[(k + 1) % count][1] - points[k][1]);
    let fast = points.map((p, k) => {
      const [a, , c] = [points.at(k - 1)!, p, points[(k + 1) % count]],
        [ux, uy, wx, wy] = [p[0] - a[0], p[1] - a[1], c[0] - p[0], c[1] - p[1]],
        bend = Math.abs(Math.atan2(ux * wy - uy * wx, ux * wx + uy * wy)) / Math.max(0.1, (Math.hypot(ux, uy) + Math.hypot(wx, wy)) / 2);
      return Math.min(p[3], Math.max(slow * 0.6 * Math.min(1, p[3] / slow), Math.sqrt(pull / Math.max(bend, 1e-6))));
    });
    // Brake before a bend, not in it.
    for (let pass = 0; pass < 2 * FINE; pass++) fast = fast.map((v, k) => Math.min(v, (fast.at(k - 1)! + v + fast[(k + 1) % count]) / 3));
    for (let k = 0; k < count; k++) this.times.push(this.times[k] + (apart(k) * 2) / (fast[k] + fast[(k + 1) % count]));
  }

  /** A closed uniform cubic B-spline: its bends have no corners, so neither do the banks. */
  curve(u: number): Corner {
    const n = this.corners.length,
      i = Math.floor(u),
      f = u - i;
    const weights = [(1 - f) ** 3, 3 * f ** 3 - 6 * f * f + 4, -3 * f ** 3 + 3 * f * f + 3 * f + 1, f ** 3];
    const out: Corner = [0, 0, 0, 0];
    weights.forEach((w, k) => this.corners[(i + k + n) % n].forEach((v, axis) => (out[axis] += (v * w) / 6)));
    return out;
  }
  /** Where it is, in seconds of the day. Nobody holds the stick quite still. */
  at(t: number): Corner {
    const { times } = this,
      round = times.at(-1)!;
    t = (((t + 0.7 * Math.sin(t / 7.3) + 0.25 * Math.sin(t / 2.9)) % round) + round) % round;
    let a = 0,
      b = times.length - 1;
    while (b - a > 1) {
      const middle = (a + b) >> 1;
      if (times[middle] <= t) a = middle;
      else b = middle;
    }
    return this.curve((a + (t - times[a]) / (times[b] - times[a])) / FINE);
  }

  /** How it lies in the air at a time, and `dt` seconds after the last time asked. */
  pose(ms: number, world: World, dt: number): { p: Vec3; z: number; yaw: number; pitch: number; roll: number } {
    const { hovers, slow } = this.style,
      t = (ms / 1000) % DAY,
      [x, y, h] = this.at(t),
      step = hovers ? 0.5 : 1.2;
    const [before, after] = [this.at(t - step), this.at(t + step)];
    const v = [0, 1].map((i) => (after[i] - before[i]) / (2 * step)),
      a = [0, 1].map((i) => (after[i] - 2 * [x, y][i] + before[i]) / step ** 2);
    // Over the ground ahead and behind, and in time over anything that stands in the way.
    const rise = hovers ? 5 : 16,
      room = hovers ? 16 : 60;
    let ground = 0,
      clear = -Infinity;
    const looks = [-6, -4, -2, 0, 2, 4, 6, 8, 11, 14];
    for (const s of looks) {
      const [ax, ay] = s ? this.at(t + s) : [x, y],
        floor = world.ground(ax, ay);
      ground += floor / looks.length;
      clear = Math.max(clear, floor, ...world.parts(ax, ay).map(([, top]) => top - rise * Math.max(0, Math.abs(s) - 1) + room), floor + room / 2);
    }
    // After a while unseen it is simply there.
    const was = dt > 1 ? null : this.was,
      ease = (from: number, to: number, rate: number, most = Infinity) => from + clamp((to - from) * (1 - Math.exp(-rate * dt)), -most * dt, most * dt);
    const wanted = Math.max(ground + h, clear),
      z = was ? ease(was.z, wanted, 0.9) : wanted,
      climb = was && dt > 0 ? clamp((z - was.z) / dt, -rise, rise) : 0;
    const fast = Math.hypot(v[0], v[1]);
    let yaw = Math.atan2(v[0], v[1]);
    if (hovers) {
      // The camera looks at the place it circles, and ahead on the way.
      const [cx, cy] = this.stops.reduce((near, s) => (Math.hypot(s[0] - x, s[1] - y) < Math.hypot(near[0] - x, near[1] - y) ? s : near));
      const off = Math.hypot(cx - x, cy - y),
        share = clamp((this.style.radius * 2.6 - off) / this.style.radius, 0, 1);
      yaw = Math.atan2((v[0] / Math.max(fast, slow)) * (1 - share) + ((cx - x) / off) * share * 1.5, (v[1] / Math.max(fast, slow)) * (1 - share) + ((cy - y) / off) * share * 1.5);
    }
    if (was && hovers) {
      const off = Math.atan2(Math.sin(yaw - was.yaw), Math.cos(yaw - was.yaw));
      yaw = was.yaw + ease(0, off, 2.5, 1.2);
    }
    const [s, c] = [Math.sin(yaw), Math.cos(yaw)],
      drag = hovers ? 0.22 : 0; // a multirotor leans into the wind of its own speed
    const [ahead, across] = [s * (a[0] + drag * v[0]) + c * (a[1] + drag * v[1]), c * (a[0] + drag * v[0]) - s * (a[1] + drag * v[1])];
    const pitch = hovers ? -clamp(ahead / G, -0.5, 0.5) : clamp(Math.atan2(climb, Math.max(fast, 1)), -0.5, 0.5) + 0.05,
      roll = clamp(Math.atan(across / G), -1.15, 1.15) + 0.015 * Math.sin(t * 1.7);
    this.was = { z, yaw, pitch: was ? ease(was.pitch, pitch, 4) : pitch, roll: was ? ease(was.roll, roll, 3, 1.1) : roll };
    return { p: [x, y, z], ...this.was };
  }
}

/** The pilots of an area. `spot` gives a landmark's place on the map, or null where it is not on it. */
export function tours(spot: (landmark: string) => [number, number] | null, ms: number) {
  return STYLES.flatMap((style) => {
    const round = style.rounds.map((names) => names.flatMap((name) => [spot(name) ?? []].filter((s) => s.length) as [number, number][])).find((stops) => stops.length > 2);
    return round ? [new Tour(style, round, Math.floor(ms / 1000 / DAY))] : [];
  });
}
