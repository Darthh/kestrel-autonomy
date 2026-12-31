// Where things are: distances over the Earth, and the search for named places and for buildings that Kestrel, the assistant, uses.
import { starts } from "./beam-model.ts";
import type { Blocks, City } from "./beam-model.ts";

export type LatLon = [lat: number, lon: number];
export interface Spot {
  name: string;
  /** One of KINDS in kestrel-tools.ts. */
  kind: string;
  at: LatLon;
}
/** assets/places.json, which tools/assistant_places.py writes. */
export interface Places {
  airports: { name: string; runways: [number, number, number, number][] }[];
  beaches: LatLon[];
  /** Name, latitude and longitude, by kind. */
  sights: Record<string, [name: string, lat: number, lon: number][]>;
}
export const sightSpots = ({ sights }: Places) => Object.entries(sights).flatMap(([kind, list]) => list.map(([name, lat, lon]): Spot => ({ name, kind, at: [lat, lon] })));
export const readPlaces = async (): Promise<Places> => {
  const response = await fetch("assets/places.json");
  if (!response.ok) throw new Error("The list of airfields and beaches did not load.");
  return response.json();
};

const DEG = Math.PI / 180;
export const round = (v: number, digits = 0) => Number(v.toFixed(digits));
/** Great-circle distance in metres and the bearing at the start in degrees. */
export function between([lat, lon]: LatLon, [toLat, toLon]: LatLon) {
  const [a, b, turn] = [lat * DEG, toLat * DEG, (toLon - lon) * DEG],
    h = Math.sin((b - a) / 2) ** 2 + Math.cos(a) * Math.cos(b) * Math.sin(turn / 2) ** 2,
    way = Math.atan2(Math.sin(turn) * Math.cos(b), Math.cos(a) * Math.sin(b) - Math.sin(a) * Math.cos(b) * Math.cos(turn));
  return { metres: 2 * 6371009 * Math.asin(Math.min(1, Math.sqrt(h))), bearing: (way / DEG + 360) % 360 };
}
export const located = (from: LatLon, at: LatLon) => {
  const { metres, bearing } = between(from, at);
  return { lat: round(at[0], 5), lon: round(at[1], 5), distance_km: round(metres / 1000, 2), bearing_deg: round(bearing) };
};
/** A latitude and longitude that Claude gave, or an error that it can read. */
export function point({ lat, lon }: { lat?: unknown; lon?: unknown }): LatLon {
  if (typeof lat !== "number" || typeof lon !== "number" || !(Math.abs(lat) <= 90) || !(Math.abs(lon) <= 180)) throw new Error("Give lat and lon in degrees.");
  return [lat, lon];
}

const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
/** The most that a search returns. */
const FEW = 8;
/** The places whose name or kind has every word of `search`, the nearest first. Where nothing fits, the names of well-known places
 *  there are, for Claude to recognize the one that is meant: a ballpark, say, that is called Petco Park. */
export function findPlaces(spots: Spot[], here: LatLon, { search = "", kind }: { search?: string; kind?: string }) {
  const words = plain(search).match(/[a-z0-9]+/g) ?? [],
    near = (list: Spot[], most: number) => list.map((s) => ({ name: s.name, kind: s.kind, ...located(here, s.at) })).sort((a, b) => a.distance_km - b.distance_km).slice(0, most);
  // The map's own landmarks have no other kind, but often tell it: Key West Lighthouse.
  const found = near(spots.filter((s) => (!kind || s.kind === kind || (s.kind === "landmark" && plain(s.name).includes(kind))) && words.every((word) => plain(`${s.name} ${s.kind}`).includes(word))), FEW);
  if (found.length) return { found };
  return {
    found, note: "Nothing on this map has that name or kind. One of these may be what the pilot means; if so, search for its name. Places off the map can be measured by their coordinates.",
    known_places: near(spots.filter((s) => s.kind === "landmark" || s.kind === "town"), 60).map((s) => s.name),
  };
}
/** The named places before the nose, the nearest first: what a pilot means by "that". */
export function ahead(spots: Spot[], at: LatLon, heading: number, reach: number) {
  return spots.map((s) => ({ name: s.name, ...located(at, s.at) }))
    .filter((s) => s.distance_km < reach && (s.distance_km < 0.15 || Math.abs(((s.bearing_deg - heading + 540) % 360) - 180) < 35)).sort((a, b) => a.distance_km - b.distance_km).slice(0, 4);
}
/** Sights for a round trip, each the nearest to the one before, no closer together than `gap` metres and no farther off than `reach`. */
export function tourOf(spots: Spot[], start: LatLon, reach: number, gap: number) {
  const left = spots.filter((s) => between(start, s.at).metres < reach),
    tour: Spot[] = [];
  for (let at = start; tour.length < 12; at = tour.at(-1)!.at) {
    const [next] = left.map((s) => ({ s, away: between(at, s.at).metres })).filter(({ s, away }) => away > gap && !tour.some((t) => between(t.at, s.at).metres < gap)).sort((a, b) => a.away - b.away);
    if (!next) break;
    tour.push(next.s);
  }
  return tour;
}
/** The nearest named place, for a person to know where something is. */
export function nearby(spots: Spot[], at: LatLon) {
  const [first] = spots.map((s) => ({ s, ...between(s.at, at) })).sort((a, b) => a.metres - b.metres);
  return first && `${first.metres < 950 ? `${round(first.metres / 50) * 50} m` : `${round(first.metres / 1000, 1)} km`} from ${first.s.name}`;
}
/** Beaches for the list of places: a point every 700 m or more, called after what is nearest. */
export function beachSpots(beaches: LatLon[], spots: Spot[]): Spot[] {
  const kept: LatLon[] = [];
  for (const at of beaches) if (!kept.some((k) => Math.abs(k[0] - at[0]) < 0.0063 && Math.abs(k[1] - at[1]) < 0.0072)) kept.push(at);
  return kept.map((at) => {
    const [near] = spots.map((s) => ({ name: s.name, away: between(at, s.at).metres })).sort((a, b) => a.away - b.away);
    return { name: !near ? "Beach" : /beach/i.test(near.name) && near.away < 1500 ? near.name : `Beach near ${near.name}`, kind: "beach", at };
  });
}

/** Metres that one floor counts for. */
const FLOOR = 3.2;
export interface Building {
  x: number;
  y: number;
  /** Of its roof, above sea level. */
  top: number;
  height: number;
  floors: number;
  /** Square metres that it covers. */
  area: number;
}
/** Each building of a part of the map once, by its highest part, in metres from the middle of that part. */
export function buildings(city: City, solid: Pick<Blocks, "parts" | "size">): Building[] {
  const from = starts(city),
    found: Building[] = [];
  for (let k = 0; k < city.prisms.length / 4; k++) {
    if (city.prisms[4 * k] & 0x80) continue; // it stands in for a landmark, which may be a parked aircraft or a ship
    const first = from[3 * k + 1],
      n = city.rings[from[3 * k]],
      ring = Array.from({ length: n }, (_, i) => [(city.points[2 * (first + i)] / 65535 - 0.5) * solid.size, (0.5 - city.points[2 * (first + i) + 1] / 65535) * solid.size]);
    let [area, x, y] = [0, 0, 0];
    // From its first corner, where the numbers are small.
    const [ox, oy] = ring[0];
    ring.forEach(([ax, ay], i) => {
      const [bx, by] = ring[(i + 1) % n],
        cross = (ax - ox) * (by - oy) - (bx - ox) * (ay - oy);
      area += cross / 2;
      x += ((ax + bx - 2 * ox) * cross) / 6;
      y += ((ay + by - 2 * oy) * cross) / 6;
    });
    if (Math.abs(area) < 60) continue; // a shed, a lift tower or a tank
    [x, y] = [ox + x / area, oy + y / area];
    const here = solid.parts(x, y);
    if (!here.length) continue; // hollow in the middle
    const [low, high] = [Math.min(...here.map(([base]) => base)), Math.max(...here.map(([, top]) => top))],
      own = ((city.prisms[4 * k + 3] << 16) >> 16) / 10;
    if (own < high - 3) continue; // the tower on it is the building
    if (found.some((b) => Math.hypot(b.x - x, b.y - y) < 4)) continue;
    found.push({ x, y, top: high, height: high - low, floors: Math.max(1, Math.round((high - low) / FLOOR)), area: Math.abs(area) });
  }
  return found;
}
/** Whether it is only a small tower, such as a lift shaft, that stands in or on a lower and wider building. */
export function turret({ x, y, top, area }: Building, parts: (x: number, y: number) => [base: number, top: number][]) {
  if (area > 250) return false;
  const reach = Math.sqrt(area / Math.PI) + 7,
    round = Array.from({ length: 16 }, (_, k) => parts(x + reach * Math.sin((k * Math.PI) / 8), y + reach * Math.cos((k * Math.PI) / 8)));
  return round.filter((here) => here.length && Math.max(...here.map(([, high]) => high)) < top - 1.5 * FLOOR).length >= 6;
}
