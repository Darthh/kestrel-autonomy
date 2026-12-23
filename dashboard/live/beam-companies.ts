// The companies of feargreedflow.com/company-world-map that have their headquarters in a KestrelBeam city, as labels over
// their buildings.
import type { Vec3 } from "./beam-model.ts";
import type { Shot } from "./beam-scene.ts";

export interface Company {
  name: string;
  /** Its stock symbol, unless it is private. */
  symbol?: string;
  /** Its logo in assets/companies. */
  logo: string;
  /** Latitude and longitude of its building. */
  at: [number, number];
}
/** The largest first: where two labels would overlap, the first one stays. Places are the map's own, moved onto the right roof. */
export const COMPANIES: Company[] = [
  { name: "Qualcomm", symbol: "QCOM", logo: "qcom", at: [32.89594, -117.1957] },
  { name: "Sempra", symbol: "SRE", logo: "sre", at: [32.71034, -117.15747] },
  { name: "Illumina", symbol: "ILMN", logo: "ilmn", at: [32.86937, -117.19849] },
  { name: "Dexcom", symbol: "DXCM", logo: "dxcm", at: [32.90701, -117.186] },
  { name: "LPL Financial", symbol: "LPLA", logo: "lpla", at: [32.87598, -117.20496] },
  { name: "Shield AI", logo: "shield-ai", at: [32.7161, -117.16882] },
  { name: "Biosplice Therapeutics", logo: "biosplice", at: [32.88684, -117.18092] },
];

/** Where a point lands in a shot, as shares of the picture from its top left, and how far ahead of the camera it is. */
export function project({ eye, right, up, forward, lens }: Pick<Shot, "eye" | "right" | "up" | "forward" | "lens">, p: Vec3) {
  const [x, y, z] = [right, up, forward].map((axis) => axis.reduce((sum, a, i) => sum + a * (p[i] - eye[i]), 0));
  return { u: 0.5 + (0.5 * x * lens[0]) / z, v: 0.5 - (0.5 * y * lens[1]) / z, z };
}

export class CompanyLabels {
  declare marks: { place: Vec3; label: HTMLButtonElement }[];
  declare layer: HTMLElement;
  declare roof: (x: number, y: number) => number;
  /** `spot` turns a latitude and longitude into metres in the city, or null outside it, and `roof` gives the height there. */
  constructor(layer: HTMLElement, spot: (lat: number, lon: number) => [number, number] | null, roof: (x: number, y: number) => number, visit: (place: Vec3) => void) {
    this.layer = layer;
    this.roof = roof;
    this.marks = COMPANIES.flatMap(({ name, symbol, logo, at }) => {
      const here = spot(...at);
      if (!here) return [];
      const place: Vec3 = [...here, roof(...here)];
      const label = document.createElement("button");
      label.type = "button";
      label.title = symbol ? `${name} (${symbol})` : `${name}, private company`;
      const image = new Image(24, 24);
      image.src = `assets/companies/${logo}.png`;
      image.alt = "";
      label.append(image, name);
      label.onclick = () => visit(place);
      layer.append(label);
      return [{ place, label }];
    });
  }

  /** Lift the labels onto roofs that have loaded since. */
  measure() {
    for (const { place } of this.marks) place[2] = Math.max(place[2], this.roof(place[0], place[1]));
  }

  /** Move every label to its building in this shot, and hide what is behind the camera, far off or under another label. */
  show(shot: Shot, width: number, height: number) {
    const taken: number[][] = [];
    for (const { place, label } of this.marks) {
      const { u, v, z } = project(shot, place);
      const [x, y] = [u * width, v * height],
        w = label.offsetWidth || 150,
        box = [x - w / 2, y - 80, x + w / 2, y - 44];
      const hidden = z < 5 || z > 14000 || box[2] < 0 || box[0] > width || y < 0 || box[1] > height || taken.some((b) => b[0] < box[2] && b[2] > box[0] && b[1] < box[3] && b[3] > box[1]);
      label.style.visibility = hidden ? "hidden" : "visible";
      if (hidden) continue;
      taken.push(box);
      label.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-80px)`;
    }
  }
}
