import { transverse } from "./beam-area.ts";
import { City, cities } from "./city.ts";

// The simulator reports local north/east metres and height above the launch datum.
// Images are north-up EPSG:3857. USGS DEM samples lie at pixel centres.
const R = 6378137,
  DEG = Math.PI / 180,
  E2 = 6.6943799901413165e-3;
const mercY = (lat: number) => R * Math.asinh(Math.tan(lat * DEG));
const latY = (y: number) => Math.atan(Math.sinh(y / R)) / DEG;

function read(url: string, format: "json"): Promise<unknown>;
function read(url: string, format: "arrayBuffer"): Promise<ArrayBuffer>;
async function read(url: string, format: "json" | "arrayBuffer") {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.split("/").pop()} (${response.status})`);
  return response[format]();
}

/** A field site's site.json: launch datum, EPSG:3857 image bounds and DEM grid size. */
export interface SiteMeta {
  /** Launch point latitude and longitude. */
  base: [number, number];
  /** West, south, east, north in EPSG:3857 metres. */
  bounds3857: [number, number, number, number];
  /** DEM samples per side. */
  samples: number;
  minM: number;
  maxM: number;
}
export type LatLng = [lat: number, lng: number];
/** What the planner and recorder need of a site's terrain (FieldSite, or a stand-in in tests). */
export interface Ground {
  /** Ground height in metres at local north/east metres, or null outside the map. */
  ground(n: number, e: number): number | null;
  baseHeight: number;
  gridReach?: number;
  /** The surveyed buildings around the site, where KestrelBeam has a city. */
  city?: Pick<City, "obstacles" | "near" | "antennas">;
}

/** Launch points that share another site's imagery and terrain. */
const shared: Record<string, { from: string; base: [number, number] }> = {
  // Tuna Harbor Park, on the bay beside the USS Midway.
  "san-diego": { from: "mission-bay", base: [32.7126, -117.1745] },
  // The sand beside Crystal Pier.
  "pacific-beach": { from: "mission-bay", base: [32.7956, -117.2571] },
  // Kellogg Park, on La Jolla Shores beach.
  "la-jolla": { from: "torrey-pines", base: [32.8579, -117.2575] },
};
/** The atlas folder with the imagery and terrain round a site. */
export const atlasOf = (key: string) => shared[key]?.from ?? key;

export class FieldSite {
  /** Its name in missions.ts's sites. */
  declare key: string;
  declare path: string;
  declare city?: City;
  declare meta: SiteMeta;
  declare heights: Int16Array;
  declare northDegree: number;
  declare eastDegree: number;
  declare bounds: [LatLng, LatLng];
  declare gridReach: number;
  declare baseHeight: number;
  /** The flight engine reads the buildings of a site in a city. */
  static async load(key: string, engine: KestrelModule) {
    const site = await FieldSite.read(`assets/atlas/${atlasOf(key)}/`, shared[key]?.base);
    site.key = key;
    if (Object.hasOwn(cities, key)) {
      site.city = await City.load(cities[key], site.meta.base, engine);
      site.baseHeight = site.ground(0, 0)!;
    }
    return site;
  }
  /** One folder of terrain. */
  static async read(path: string, base?: [number, number]) {
    const [meta, data] = await Promise.all([
      read(path + "site.json", "json") as Promise<SiteMeta>,
      read(path + "height.i16", "arrayBuffer"),
    ]);
    if (data.byteLength !== meta.samples ** 2 * 2) throw new Error("Incomplete terrain data");
    return new FieldSite(path, base ? { ...meta, base } : meta, new Int16Array(data));
  }
  constructor(path: string, meta: SiteMeta, heights: Int16Array) {
    this.path = path;
    this.meta = meta;
    this.heights = heights;
    const [lat] = meta.base;
    const d = 1 - E2 * Math.sin(lat * DEG) ** 2;
    this.northDegree = (DEG * R * (1 - E2)) / d ** 1.5;
    this.eastDegree = (DEG * R * Math.cos(lat * DEG)) / Math.sqrt(d);
    const [west, south, east, north] = meta.bounds3857;
    this.bounds = [
      [latY(south), west / (R * DEG)],
      [latY(north), east / (R * DEG)],
    ];
    // Launch points are offset from the image centre. A symmetric terrain grid must
    // fit the nearest edge and use a whole number of metres between its 65 samples.
    const [southM, westM] = this.atUV(0, 1);
    const [northM, eastM] = this.atUV(1, 0);
    this.gridReach = 32 * Math.floor(Math.min(-southM, -westM, northM, eastM) / 32);
    this.baseHeight = this.ground(0, 0)!; // the launch point is always on the map
  }
  latLng(n: number, e: number): LatLng {
    return [this.meta.base[0] + n / this.northDegree, this.meta.base[1] + e / this.eastDegree];
  }
  local(lat: number, lng: number): [n: number, e: number] {
    return [(lat - this.meta.base[0]) * this.northDegree, (lng - this.meta.base[1]) * this.eastDegree];
  }
  atUV(u: number, v: number) {
    const [w, s, e, n] = this.meta.bounds3857;
    return this.local(latY(n + v * (s - n)), (w + u * (e - w)) / (R * DEG));
  }
  ground(n: number, e: number) {
    const surveyed = this.city?.ground(n, e);
    if (surveyed != null) return surveyed; // the city's 10 m ground, inside it
    const [lat, lng] = this.latLng(n, e);
    const [w, south, east, north] = this.meta.bounds3857;
    const u = (R * lng * DEG - w) / (east - w),
      v = (north - mercY(lat)) / (north - south);
    if (u < -1e-9 || u > 1 + 1e-9 || v < -1e-9 || v > 1 + 1e-9) return null;
    return this.heightAtUV(u, v);
  }
  heightAtUV(u: number, v: number) {
    const count = this.meta.samples;
    const x = Math.max(0, Math.min(count - 1, u * count - 0.5));
    const y = Math.max(0, Math.min(count - 1, v * count - 0.5));
    const col = Math.min(count - 2, Math.floor(x)),
      row = Math.min(count - 2, Math.floor(y));
    const dx = x - col,
      dy = y - row,
      i = row * count + col,
      z = this.heights;
    return (
      ((z[i] * (1 - dx) + z[i + 1] * dx) * (1 - dy) + (z[i + count] * (1 - dx) + z[i + count + 1] * dx) * dy) /
      10
    );
  }
}

export const callsign = (index: number) => "KST-" + String(index + 1).padStart(2, "0");
export const clock = (t: number) =>
  [Math.floor(t / 60), Math.floor(t % 60)].map((v) => String(v).padStart(2, "0")).join(":");
export const distance = (m: number) => (m >= 1000 ? (m / 1000).toFixed(2) + " km" : Math.round(m) + " m");
export const colors = ["#ffbb69", "#7ddfe7", "#d1abff", "#a3dc87", "#ff9eac", "#94baff"];

// WGS84 latitude/longitude to UTM and to MGRS, the grid reference military and SAR operators read off the map.
export function utm(lat: number, lon: number) {
  const zone = Math.min(60, Math.floor((lon + 180) / 6) + 1);
  const [x, y] = transverse(lat, lon, (zone - 1) * 6 - 180 + 3);
  return { zone, band: "CDEFGHJKLMNPQRSTUVWXX"[Math.floor((lat + 80) / 8)], x: 0.9996 * x + 500000, y: 0.9996 * y + (lat < 0 ? 10000000 : 0) };
}
// "11S MS 81234 70456": zone and band, 100 km square, then easting and northing in metres
// (digits per axis: 5 = 1 m, 4 = 10 m).
export function mgrs(lat: number, lon: number, digits = 5) {
  const { zone, band, x, y } = utm(lat, lon);
  const column = ["STUVWXYZ", "ABCDEFGH", "JKLMNPQR"][zone % 3][Math.floor(x / 100000) - 1];
  const row = "ABCDEFGHJKLMNPQRSTUV"[(Math.floor(y / 100000) + (zone % 2 ? 0 : 5)) % 20];
  const part = (v: number) => String(Math.floor((v % 100000) / 10 ** (5 - digits))).padStart(digits, "0");
  return `${zone}${band} ${column}${row} ${part(x)} ${part(y)}`;
}
export const dms = (value: number, pos: string, neg: string) => {
  const a = Math.abs(value),
    d = Math.floor(a),
    m = Math.floor((a - d) * 60),
    s = (a - d - m / 60) * 3600;
  return `${d}°${String(m).padStart(2, "0")}'${s.toFixed(1).padStart(4, "0")}"${value < 0 ? neg : pos}`;
};
