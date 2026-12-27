// The V-BAT's mission in Ukraine Sim: cross the front, find a Buk launcher, mark it for HIMARS, see it hit and come home.
import { HALF, inset, pad } from "./pilot-model.ts";
import type { Flight } from "./pilot-model.ts";

type Point = [x: number, y: number];
/** The edge of the ground that Russian troops held in December 2026, from north to south in metres from the map centre. Traced from a
 *  picture of liveuamap.com, so it is right to about 200 m on that day. South of -18 km it is a guess. */
export const fronts: Point[][] = [
  [
    [7080, 19900], [7040, 17630], [7130, 16750], [9910, 16710], [10550, 15820], [10260, 14870], [9160, 13900], [7790, 13800], [7030, 13460], [6310,
    12690], [6290, 11350], [3160, 9770], [2340, 8770], [1470, 8430], [760, 7760], [310, 6460], [260, 3810], [2040, 2800], [1820, 1720], [810, 1490],
    [1350, -1220], [-1140, -1710], [-1160, -2950], [-2610, -3250], [-4230, -3050], [-5290, -4540], [-3990, -5550], [-2010, -4900], [1150, -5710],
    [1470, -6120], [1380, -7280], [1820, -7940], [3390, -7970], [4140, -8460], [4120, -9930], [2260, -10680], [30, -12140], [-1210, -10600], [-1950,
    -9400], [-2330, -9140], [-2790, -9440], [-3850, -8960], [-5190, -8790], [-5340, -7620], [-5660, -6580], [-6290, -5130], [-9500, -5990], [-10340,
    -6580], [-9460, -6790], [-9000, -7860], [-8530, -8710], [-7480, -9560], [-6450, -10210], [-4760, -10340], [-4230, -10930], [-4220, -11810],
    [-5320, -12330], [-5900, -12160], [-6260, -12310], [-7470, -12060], [-7840, -11250], [-7870, -10280], [-8940, -10190], [-9720, -8580], [-9680,
    -8000], [-10890, -7600], [-11720, -7060], [-13010, -5570], [-12940, -4460], [-13570, -4250], [-13980, -3350], [-14910, -3160], [-15900, -4450],
    [-17020, -4860], [-17240, -5490], [-18220, -6580], [-15600, -8630], [-14750, -10490], [-14520, -13400], [-13290, -15450], [-11460, -16670],
    [-11730, -17680], [-11820, -22430],
  ],
  [
    [-23200, -7270], [-21890, -7570], [-20600, -10400], [-19610, -11530], [-17210, -12080], [-18050, -15860], [-16810, -17580], [-16900, -22340],
  ],
];
const [EAST, SOUTH] = [HALF + 4000, -HALF - 2500];
/** The same ground as closed shapes. */
export const occupied: Point[][] = [
  [...fronts[0], [EAST, SOUTH], [EAST, -SOUTH]],
  [...fronts[1], [-EAST, SOUTH], [-EAST, fronts[1][0][1]]],
];
export const held = (x: number, y: number) => occupied.some((ring) => inset(ring, x, y) >= 0);

/** Seconds from the confirmed mark to the hit. */
export const DELAY = 30;
/** Metres round the middle of a search area in which the launcher stands. */
export const RADIUS = 1200;
/** A mark this close to it counts, in metres. The launcher must be this many pixels long in the picture to be told from a truck. */
const NEAR = 60,
  SHARP = 14;
/** Metres from the base at which the V-BAT lands itself. */
const HOME = 250;
/** Where the launcher may stand: open ground beside trees, 4 to 10 km behind the front. All of it is made up. pilot.test.ts checks the spots. */
export const areas: { name: string; x: number; y: number; spots: Point[] }[] = [
  { name: "Orikhovo-Vasylivka", x: 9900, y: 5200, spots: [[10123, 4738], [9784, 6310], [9401, 5875], [10223, 4200], [9125, 4557], [8831, 4990]] },
  { name: "Bohdanivka", x: 10400, y: -1300, spots: [[10947, -926], [9376, -1449], [10310, -1938], [9932, -1423], [10860, -1421], [11091, -2118]] },
  { name: "Dubovo-Vasylivka", x: 12300, y: 2300, spots: [[12856, 2015], [12840, 2626], [11925, 1833], [12703, 1545], [11254, 1913], [12530, 3126]] },
  { name: "Zaliznianske", x: 13200, y: 7200, spots: [[12787, 7362], [13412, 6559], [13072, 8092], [13480, 7678], [14068, 7894], [13523, 7194]] },
  { name: "Minkivka", x: 7900, y: 7900, spots: [[7019, 7415], [7712, 7335], [7712, 8007], [8399, 8205], [8137, 7777], [8276, 8780]] },
];

/** What the bar over the picture says. A turn is clockwise from the nose, in radians. */
export interface Task {
  text: string;
  range: number;
  turn: number;
}
export class Strike {
  /** Looking for the launcher, waiting for the rocket, or on the way home. */
  phase: "search" | "inbound" | "home" = "search";
  area: (typeof areas)[number];
  /** The launcher. */
  x: number;
  y: number;
  yaw: number;
  /** Flight time at which it was marked. */
  marked = 0;
  /** Marks with nothing under them. */
  misses: Point[] = [];
  /** The V-BAT has reached the search area. */
  arrived = false;
  /** The camera follows the launcher. */
  tracking = false;
  /** The last word from the operations centre, and the flight time at which it fades. */
  note = "";
  until = 0;
  constructor(random = Math.random) {
    const pick = <T,>(from: T[]) => from[Math.floor(random() * from.length)];
    this.area = pick(areas);
    [this.x, this.y] = pick(this.area.spots);
    this.yaw = random() * 2 * Math.PI;
  }
  private say(f: Flight, note: string, seconds = 6) {
    this.note = note;
    this.until = f.time + seconds;
  }
  /** Mark what the camera's cross lies on. `long` is how many pixels long a launcher there would be. */
  mark(f: Flight, point: { x: number; y: number } | null, long: number) {
    if (this.phase !== "search") return;
    if (!point) return this.say(f, "Point the cross at the ground to mark it.");
    if (Math.hypot(point.x - this.x, point.y - this.y) > NEAR) {
      this.misses.push([point.x, point.y]);
      return this.say(f, "No launcher there. Keep looking.");
    }
    if (long < SHARP) return this.say(f, "Something is there. Zoom in until you can tell what it is.");
    this.phase = "inbound";
    this.marked = f.time;
    this.tracking = true;
    this.say(f, "Confirmed: SA-11 Buk. Position sent, HIMARS is firing. Keep the camera on it.", 8);
  }
  /** Seconds until the hit, or since then when negative. */
  left(f: Flight) {
    return this.phase === "search" ? Infinity : this.marked + DELAY - f.time;
  }
  step(f: Flight) {
    if (this.phase === "search" && !this.arrived && Math.hypot(this.area.x - f.x, this.area.y - f.y) < RADIUS + 1800) {
      this.arrived = true;
      this.say(f, `The launcher is within ${RADIUS / 1000} km of the middle of the circle. Zoom to about 4× in infrared (I) and sweep the fields: its engine glows.`, 10);
    }
    if (this.phase === "inbound" && this.left(f) <= 0) {
      this.phase = "home";
      this.say(f, "Direct hit. The Buk is destroyed. Bring the V-BAT home.", 10);
    }
    if (this.phase === "home" && !f.outcome && Math.hypot(pad.x - f.x, pad.y - f.y) < HOME) f.outcome = "Back at base";
  }
  task(f: Flight): Task {
    const to = (text: string, x: number, y: number) => {
      const turn = Math.atan2(x - f.x, y - f.y) - f.yaw;
      return { text, range: Math.hypot(x - f.x, y - f.y), turn: Math.atan2(Math.sin(turn), Math.cos(turn)) };
    };
    if (this.phase === "home") return to("Return to " + pad.name, pad.x, pad.y);
    if (this.phase === "inbound") return to("HIMARS impact", this.x, this.y);
    return to(this.arrived ? "Find the Buk" : "Fly to the search area", this.area.x, this.area.y);
  }
}
