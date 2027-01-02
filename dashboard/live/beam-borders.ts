// Whose sea it is on the large maps of Florida Sim and Hormuz Sim: each country's waters to 12 nautical miles off its coast, the international waters
// beyond them, and the lines agreed between the countries. tools/build_florida.py and tools/build_hormuz.py write borders.json.

/** Closed lines or one open line, as east and north in metres, one after the other. */
type Line = number[];
interface Zone {
  name: string;
  /** Outlines, and the holes in them. */
  rings: Line[];
}
export interface Borders {
  waters: Zone[];
  /** What lies beyond each country's waters: international waters, in its exclusive economic zone. */
  beyond: Zone[];
  lines: { between: [string, string]; points: Line }[];
  /** The map they belong to, by which their names are placed. */
  map: string;
}
const TINTS: Record<string, string> = {
  "United States": "80,150,255", Cuba: "255,92,92", Bahamas: "60,214,190", "United Arab Emirates": "60,214,140", Oman: "255,170,70", Iran: "255,92,92",
  "Abu Musa and the Tunbs": "210,140,255",
};
const OF: Record<string, string> = {
  "United States": "US", Cuba: "Cuban", Bahamas: "Bahamian", "United Arab Emirates": "UAE", Oman: "Omani", Iran: "Iranian", "Abu Musa and the Tunbs": "Disputed",
};
/** Names of the waters, and where they stand. */
const LABELS: Record<string, [text: string, x: number, y: number][]> = {
  florida: [
    ["US WATERS", -62000, 22500], ["CUBAN WATERS", -48000, -108500], ["BAHAMIAN WATERS", 88500, -22000],
    ["INTERNATIONAL WATERS", -58000, -21000], ["INTERNATIONAL WATERS", -30000, -76000], ["INTERNATIONAL WATERS", -72000, 104000],
  ],
  hormuz: [
    ["IRANIAN WATERS", -20000, 76000], ["UAE WATERS", -84000, -78000], ["OMANI WATERS", 47000, 47000], ["OMANI WATERS", 70000, -126000],
    ["INTERNATIONAL WATERS", -44000, -17000], ["INTERNATIONAL WATERS", 95000, -60000], ["DISPUTED WATERS", -84000, 5000],
  ],
};

export async function readBorders(path: string): Promise<Borders> {
  const response = await fetch(path + "borders.json");
  if (!response.ok) throw new Error(`Could not load the borders (${response.status})`);
  return { ...((await response.json()) as Borders), map: path.split("/").at(-2)! };
}

/** Whether a point lies inside outlines and outside their holes. */
function inside(rings: Line[], x: number, y: number) {
  let odd = false;
  for (const ring of rings)
    for (let i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
      const [ax, ay, bx, by] = [ring[i], ring[i + 1], ring[j], ring[j + 1]];
      if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) odd = !odd;
    }
  return odd;
}
/** Whose waters lie at a point, or null on land. `wet` says whether it is water. */
export function whose({ waters, beyond }: Borders, x: number, y: number, wet: boolean) {
  const far = beyond.find(({ rings }) => inside(rings, x, y));
  if (far) return { international: true, text: `International waters (${OF[far.name]} economic zone)` };
  if (!wet) return null;
  const near = waters.find(({ rings }) => inside(rings, x, y));
  return near ? { international: false, text: `${OF[near.name]} territorial waters` } : null;
}

/** Draw them over a map on which x() and y() place what lies so many metres east and north. */
export function drawBorders(c: CanvasRenderingContext2D, borders: Borders, x: (east: number) => number, y: (north: number) => number, wide: number, high: number, write: (text: string, tx: number, ty: number, font: string) => void) {
  const trace = (line: Line, closed: boolean) => {
    for (let i = 0; i < line.length; i += 2) c[i ? "lineTo" : "moveTo"](x(line[i]), y(line[i + 1]));
    if (closed) c.closePath();
  };
  for (const { name, rings } of borders.waters) {
    c.beginPath();
    for (const ring of rings) trace(ring, true);
    c.fillStyle = `rgba(${TINTS[name]},.24)`;
    c.fill("evenodd");
  }
  c.lineJoin = "round";
  c.setLineDash([5, 4]);
  c.lineWidth = 1.2;
  c.strokeStyle = "#ffffffb0";
  c.beginPath();
  for (const { rings } of borders.beyond) for (const ring of rings) trace(ring, true);
  c.stroke();
  // The agreed lines, dash and dot as on a paper map, over a dark edge.
  c.beginPath();
  for (const { points } of borders.lines) trace(points, false);
  c.setLineDash([]);
  c.lineWidth = 5;
  c.strokeStyle = "#000a";
  c.stroke();
  c.setLineDash([14, 5, 3, 5]);
  c.lineWidth = 2.4;
  c.strokeStyle = "#ffd34d";
  c.stroke();
  c.setLineDash([]);
  for (const [text, east, north] of LABELS[borders.map] ?? []) {
    const [tx, ty] = [x(east), y(north)];
    if (tx > 0 && tx < wide && ty > 0 && ty < high) write(text, tx, ty, `600 ${text.startsWith("INT") ? 13 : 11}px "IBM Plex Mono",monospace`);
  }
}
