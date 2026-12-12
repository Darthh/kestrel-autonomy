// The simulator reports local north/east metres and height above the launch datum.
// Images are north-up EPSG:3857. USGS DEM samples lie at pixel centres.
const R = 6378137,
  DEG = Math.PI / 180,
  E2 = 6.6943799901413165e-3;
const mercY = (lat) => R * Math.asinh(Math.tan(lat * DEG));
const latY = (y) => Math.atan(Math.sinh(y / R)) / DEG;

async function read(url, format) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.split("/").pop()} (${response.status})`);
  return response[format]();
}

export class FieldSite {
  static async load(key) {
    const path = `assets/atlas/${key}/`;
    const [meta, data] = await Promise.all([
      read(path + "site.json", "json"),
      read(path + "height.i16", "arrayBuffer"),
    ]);
    if (data.byteLength !== meta.samples ** 2 * 2) throw new Error("Incomplete terrain data");
    return new FieldSite(path, meta, new Int16Array(data));
  }
  constructor(path, meta, heights) {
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
    this.baseHeight = this.ground(0, 0);
  }
  latLng(n, e) {
    return [this.meta.base[0] + n / this.northDegree, this.meta.base[1] + e / this.eastDegree];
  }
  local(lat, lng) {
    return [(lat - this.meta.base[0]) * this.northDegree, (lng - this.meta.base[1]) * this.eastDegree];
  }
  atUV(u, v) {
    const [w, s, e, n] = this.meta.bounds3857;
    return this.local(latY(n + v * (s - n)), (w + u * (e - w)) / (R * DEG));
  }
  ground(n, e) {
    const [lat, lng] = this.latLng(n, e);
    const [w, south, east, north] = this.meta.bounds3857;
    const u = (R * lng * DEG - w) / (east - w),
      v = (north - mercY(lat)) / (north - south);
    if (u < -1e-9 || u > 1 + 1e-9 || v < -1e-9 || v > 1 + 1e-9) return null;
    return this.heightAtUV(u, v);
  }
  heightAtUV(u, v) {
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

export const callsign = (index) => "KST-" + String(index + 1).padStart(2, "0");
export const clock = (t) =>
  [Math.floor(t / 60), Math.floor(t % 60)].map((v) => String(v).padStart(2, "0")).join(":");
export const distance = (m) => (m >= 1000 ? (m / 1000).toFixed(2) + " km" : Math.round(m) + " m");
export const colors = ["#ffbb69", "#7ddfe7", "#d1abff", "#a3dc87", "#ff9eac", "#94baff"];
