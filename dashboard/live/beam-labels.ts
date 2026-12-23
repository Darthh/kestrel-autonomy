// The names over a KestrelBeam city: its landmarks, and the companies of feargreedflow.com/company-world-map that have their
// headquarters there.
import type { Vec3 } from "./beam-model.ts";
import type { Shot } from "./beam-scene.ts";

export interface Landmark {
  name: string;
  /** Latitude and longitude. */
  at: [number, number];
  /** How far off to look at it from, in metres. */
  away?: number;
}
export interface Company extends Landmark {
  /** Its stock symbol, unless it is private. */
  symbol?: string;
  /** Its logo in assets/companies. */
  logo: string;
}
/** The best known first: where two labels would overlap, the first one stays. */
export const LANDMARKS: Landmark[] = [
  { name: "USS Midway", at: [32.71374, -117.17521] },
  { name: "Petco Park", at: [32.70735, -117.15705] },
  { name: "Coronado Bridge", at: [32.68971, -117.15334], away: 1900 },
  { name: "Hotel del Coronado", at: [32.68091, -117.17835] },
  { name: "San Diego Airport", at: [32.7334, -117.195], away: 1700 },
  { name: "Balboa Park", at: [32.7312, -117.1503], away: 700 },
  { name: "San Diego Zoo", at: [32.736, -117.1507], away: 900 },
  { name: "San Diego Convention Center", at: [32.7063, -117.1615], away: 700 },
  { name: "Naval Base San Diego", at: [32.679, -117.127], away: 1500 },
  { name: "Naval Air Station North Island", at: [32.6991, -117.2053], away: 2400 },
  { name: "Marine Corps Recruit Depot", at: [32.7402, -117.1965], away: 1200 },
  { name: "Liberty Station", at: [32.7381, -117.2143], away: 1000 },
  { name: "SeaWorld", at: [32.766, -117.2264], away: 800 },
  { name: "Old Town", at: [32.7543, -117.1969], away: 700 },
  { name: "Snapdragon Stadium", at: [32.7842, -117.12234] },
  { name: "Cabrillo National Monument", at: [32.67336, -117.23935] },
  { name: "Old Point Loma Lighthouse", at: [32.67199, -117.24101], away: 260 },
  { name: "Fort Rosecrans National Cemetery", at: [32.68575, -117.24397], away: 700 },
  { name: "Naval Amphibious Base Coronado", at: [32.6719, -117.1677], away: 1300 },
  { name: "Star of India", at: [32.72021, -117.17357], away: 300 },
  { name: "Seaport Village", at: [32.70903, -117.17062], away: 400 },
  { name: "Rady Shell", at: [32.70472, -117.16581], away: 400 },
  { name: "Gaslamp Quarter", at: [32.70812, -117.15981], away: 400 },
  { name: "Little Italy", at: [32.7236, -117.16838], away: 400 },
  { name: "Central Library", at: [32.70888, -117.15409], away: 400 },
  { name: "County Administration Center", at: [32.72195, -117.1721] },
  { name: "Mission San Diego de Alcalá", at: [32.78486, -117.10644], away: 300 },
  { name: "San Diego State University", at: [32.77631, -117.07175], away: 800 },
  { name: "University of San Diego", at: [32.77222, -117.19073] },
  { name: "Belmont Park", at: [32.77122, -117.25162], away: 330 },
  { name: "Ocean Beach Pier", at: [32.74922, -117.25696], away: 700 },
  { name: "Crystal Pier", at: [32.79605, -117.2581], away: 400 },
  { name: "Pechanga Arena", at: [32.75536, -117.21221] },
  { name: "Gaylord Pacific Resort", at: [32.62819, -117.10423], away: 700 },
  { name: "La Jolla Cove", at: [32.85045, -117.27298], away: 800 },
  { name: "Geisel Library", at: [32.88108, -117.23758], away: 330 },
  { name: "Scripps Pier", at: [32.86665, -117.25579], away: 600 },
  { name: "Torrey Pines Golf Course", at: [32.901, -117.247], away: 1500 },
  { name: "Torrey Pines State Reserve", at: [32.9169, -117.2487], away: 1500 },
  { name: "Mount Soledad Cross", at: [32.83981, -117.24468], away: 240 },
  { name: "Salk Institute", at: [32.88709, -117.24617], away: 280 },
  { name: "San Diego Temple", at: [32.8664, -117.2287], away: 420 },
  { name: "Birch Aquarium", at: [32.8659, -117.25063], away: 300 },
  { name: "Children's Pool", at: [32.84756, -117.27863], away: 260 },
  { name: "Marine Corps Air Station Miramar", at: [32.87408, -117.14498], away: 900 },
  { name: "Oceanside Pier", at: [33.1931, -117.38643], away: 700 },
  { name: "Oceanside Harbor", at: [33.2078, -117.395], away: 1200 },
  { name: "Mission San Luis Rey", at: [33.23229, -117.31962], away: 260 },
  { name: "Top Gun House", at: [33.1944, -117.3832], away: 200 },
];
/** The largest first. Places are the map's own, moved onto the right roof. */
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

export class Labels {
  declare marks: { place: Vec3; label: HTMLButtonElement; kind: "landmark" | "company" }[];
  declare roof: (x: number, y: number) => number;
  /** `spot` turns a latitude and longitude into metres in the city, or null outside it, and `roof` gives the height there. */
  constructor(layer: HTMLElement, spot: (lat: number, lon: number) => [number, number] | null, roof: (x: number, y: number) => number, visit: (place: Vec3, away: number) => void) {
    this.roof = roof;
    this.marks = [...LANDMARKS, ...COMPANIES].flatMap((sight) => {
      const here = spot(...sight.at);
      if (!here) return [];
      const place: Vec3 = [...here, roof(...here)];
      const label = document.createElement("button");
      label.type = "button";
      label.append(sight.name);
      const company = "logo" in sight;
      if (company) {
        const { name, symbol, logo } = sight as Company;
        label.title = symbol ? `${name} (${symbol})` : `${name}, private company`;
        const image = new Image(24, 24);
        image.src = `assets/companies/${logo}.png`;
        image.alt = "";
        label.prepend(image);
      }
      label.onclick = () => visit(place, sight.away ?? 520);
      layer.append(label);
      return [{ place, label, kind: company ? "company" : "landmark" }];
    });
  }

  /** Lift the labels onto roofs that have loaded since. */
  measure() {
    for (const { place } of this.marks) place[2] = Math.max(place[2], this.roof(place[0], place[1]));
  }

  /** Move every label to its place in this shot, and hide what is behind the camera, far off or under another label. */
  show(shot: Shot, width: number, height: number) {
    const taken: number[][] = [];
    for (const { place, label } of this.marks) {
      if (label.hidden) continue;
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
