// A KestrelBeam city as the station and the simulator use it: the ground, and every building,
// boat and bridge deck, in metres north and east of a field site's launch point.
import { SIZE, footprints, unpack } from "./beam-model.ts";
import type { City as Words, CityMeta, Footprint } from "./beam-model.ts";

/** Field sites that lie inside a KestrelBeam city, with the city's folder. */
export const cities: Record<string, string> = {
  "mission-bay": "mission-bay",
  "san-diego": "san-diego",
  "pacific-beach": "mission-bay",
  "la-jolla": "la-jolla",
  miramar: "miramar",
  oceanside: "oceanside",
};

/** The most buildings the simulator takes (scenario.cpp). */
const MOST = 10000;

/** Reads heights on the city's own grid; geography.ts's FieldSite does. */
interface Grid {
  heightAtUV(u: number, v: number): number;
  local(lat: number, lng: number): [n: number, e: number];
}

export class City {
  declare key: string;
  declare grid: Grid;
  declare parts: Footprint[];
  /** Where the launch point lies in the city's frame, north and east of its middle. */
  declare north: number;
  declare east: number;
  constructor(key: string, meta: CityMeta, words: ArrayBuffer, grid: Grid, launch: [lat: number, lng: number]) {
    this.key = key;
    this.grid = grid;
    [this.north, this.east] = grid.local(...launch);
    this.parts = footprints(unpack(words, meta.counts) as Words);
  }
  /** Ground height above NAVD 88 at metres from the launch point, or null outside the city. */
  ground(n: number, e: number) {
    const u = 0.5 + (e + this.east) / SIZE,
      v = 0.5 - (n + this.north) / SIZE;
    return u < 0 || v < 0 || u > 1 || v > 1 ? null : this.grid.heightAtUV(u, v);
  }
  /** The parts within `margin` of a box of ground [south, west, north, east], tallest first. */
  near([s, w, n, e]: number[], margin: number) {
    [s, w, n, e] = [s - margin + this.north, w - margin + this.east, n + margin + this.north, e + margin + this.east];
    const found = this.parts.filter((p) => p.ring.some(([x, y]) => y > s && y < n && x > w && x < e));
    return found.sort((a, b) => b.top - a.top);
  }
  /** The ground station's antennas as [north, east, height above the launch point], one after
   *  another: a 10 m mast there and, among towers, relays on up to seven of the tallest roofs over
   *  the plan, at least 300 m apart, as a phone network has them. */
  antennas([s, w, n, e]: number[], datum: number) {
    const placed = [[0, 0, 10]];
    for (const roof of this.near([Math.min(s, 0), Math.min(w, 0), Math.max(n, 0), Math.max(e, 0)], 200)) {
      if (placed.length === 8 || roof.top - datum < 30) break;
      const middle = (axis: 0 | 1) => roof.ring.reduce((sum, p) => sum + p[axis], 0) / roof.ring.length;
      const at = [middle(1) - this.north, middle(0) - this.east, roof.top - datum + 6];
      if (placed.slice(1).every((p) => Math.hypot(p[0] - at[0], p[1] - at[1]) > 300)) placed.push(at);
    }
    return placed.flat().map((v) => Math.round(v * 10) / 10);
  }
  /** Parts for the simulator's `buildings` key, with heights from the launch point's ground. */
  obstacles(area: number[], datum: number) {
    const [s, w, n, e] = area;
    const box = [Math.min(s, 0), Math.min(w, 0), Math.max(n, 0), Math.max(e, 0)];
    const out: string[] = [];
    for (const { base, top, ring } of this.near(box, 300).slice(0, MOST)) {
      out.push((base - datum).toFixed(1), (top - datum).toFixed(1), String(ring.length));
      for (const [x, y] of ring) out.push((y - this.north).toFixed(1), (x - this.east).toFixed(1));
    }
    return out.join(" ");
  }
}
