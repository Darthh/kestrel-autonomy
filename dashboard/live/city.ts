// The buildings of KestrelBeam round a field site, as the station and the simulator use them: the ground, and every building,
// boat and bridge deck, in metres north and east of the site's launch point.
import { Area, TILE } from "./beam-area.ts";
import type { Part } from "./beam-area.ts";
import { footprints } from "./beam-model.ts";
import type { Footprint } from "./beam-model.ts";

/** A square of tiles of one KestrelBeam area: its first column and row, from the north-west. */
export interface Window {
  area: string;
  at: [col: number, row: number];
}
/** Tiles on each side of a window. */
const SIDE = 8;
/** Field sites with buildings, and the window round each. */
export const cities: Record<string, Window> = {
  "mission-bay": { area: "san-diego", at: [28, 20] },
  "san-diego": { area: "san-diego", at: [33, 27] },
  "pacific-beach": { area: "san-diego", at: [28, 20] },
  "la-jolla": { area: "san-diego", at: [25, 10] },
  miramar: { area: "san-diego", at: [35, 8] },
  oceanside: { area: "north-county", at: [15, 15] },
};

/** The most buildings the simulator takes (scenario.cpp). */
const MOST = 10000;

export class City {
  declare window: Window;
  declare area: Area;
  declare parts: Footprint[];
  /** Where the launch point lies in the area's frame, north and east of its middle. */
  declare north: number;
  declare east: number;
  static async load(window: Window, launch: [lat: number, lng: number]) {
    const area = await Area.read(window.area);
    const tiles = windowTiles(area, window);
    const [skyline, ...blocks] = await Promise.all([area.districts(), ...tiles.map((tile) => area.block(tile).then(({ part }) => [part]))]);
    return new City(window, area, [...skyline, ...blocks.flat()], launch);
  }
  constructor(window: Window, area: Area, parts: Part[], launch: [lat: number, lng: number]) {
    Object.assign(this, { window, area });
    [this.east, this.north] = area.place(...launch);
    const [west, south, east, north] = this.box();
    const inside = ([x, y]: [number, number]) => x > west && x < east && y > south && y < north;
    this.parts = parts.flatMap(({ x, y, span, city }) =>
      Math.abs(x - (west + east) / 2) > (SIDE * TILE + span) / 2 || Math.abs(y - (south + north) / 2) > (SIDE * TILE + span) / 2
        ? []
        : footprints(city, span)
            .map((part) => {
              const place = ([u, v]: [number, number]): [number, number] => [u + x, v + y];
              return { ...part, ring: part.ring.map(place), ...(part.holes && { holes: part.holes.map((hole) => hole.map(place)) }) };
            })
            .filter(({ ring }) => ring.some(inside))
    );
  }
  /** The window's west, south, east and north in the area's frame. */
  box() {
    const [width, height] = this.area.meta.size,
      [col, row] = this.window.at;
    const [west, north] = [col * TILE - width / 2, height / 2 - row * TILE];
    return [west, north - SIDE * TILE, west + SIDE * TILE, north];
  }
  /** Ground height above NAVD 88 at metres from the launch point, or null outside the window. */
  ground(n: number, e: number) {
    const [x, y] = [e + this.east, n + this.north],
      [west, south, east, north] = this.box();
    return x < west || x > east || y < south || y > north ? null : this.area.height(x, y);
  }
  /** The photo of each tile and the ground it covers in metres from the launch point: south, west, north and east. */
  photos() {
    const { cols } = this.area;
    return windowTiles(this.area, this.window).map((tile) => {
      const [x, y] = this.area.middle(tile),
        [n, e] = [y - this.north, x - this.east];
      return { url: this.area.file("far", tile % cols, Math.floor(tile / cols)), box: [n - TILE / 2, e - TILE / 2, n + TILE / 2, e + TILE / 2] };
    });
  }
  /** The files that the window's part of the area needs without a connection. */
  files() {
    const { area } = this,
      { cols, path } = area;
    const tiles = windowTiles(area, this.window).map((tile) => [tile % cols, Math.floor(tile / cols)]);
    return [
      ...["site.json", "height.i16", "city.bin", "water.png", "landmarks.bin", "whole.webp", "whole-small.webp"].map((name) => path + name),
      ...["site.json", "height.i16", "water.png", "photo.webp", "photo-small.webp"].map((name) => "assets/beam/around/" + name),
      ...tiles.flatMap(([col, row]) => [area.file("block", col, row), area.file("far", col, row)]),
      ...new Set(tiles.map(([col, row]) => area.file("mid", col >> 2, row >> 2))),
    ];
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

/** The window's tiles that are not open sea. */
function windowTiles(area: Area, { at: [col, row] }: Window) {
  return Array.from({ length: SIDE * SIDE }, (_, i) => area.tile(col + (i % SIDE), row + Math.floor(i / SIDE))).filter(area.kind);
}
