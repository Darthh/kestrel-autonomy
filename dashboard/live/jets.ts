// The crewed fighter jets of KestrelBeam. They fly nowhere else, so the station and the Drone Simulator do not list them.
import { models, topSpeed } from "./airframes.ts";

export interface Jet {
  name: string;
  /** Its length or span in metres, whichever is larger, with the probe on its nose. */
  size: number;
  /** Top speed in km/h at sea level and from 11 km up, without stores. */
  low: number;
  high: number;
  /** The slowest it flies, about its speed on the approach, km/h. */
  slow: number;
  /** How many times its weight the wings may carry. */
  g: number;
  /** Degrees a second. */
  roll: number;
  /** Metres. */
  ceiling: number;
  /** Furthest published range with drop tanks, km. */
  range: number;
  cost: string;
}
// High speeds, ceilings, load limits and ranges as published by the services and collected on Wikipedia. Few sea-level speeds are:
// these follow the airspeed limits that are quoted most, 800 knots (F-16, F-15), 700 (F-35) and about Mach 1.1 (F/A-18).
// The roll rate is published for the F-16 only; the others are estimates.
export const jets: Record<string, Jet> = {
  f16: { name: "F-16C Fighting Falcon", size: 16, low: 1480, high: 2178, slow: 260, g: 9, roll: 324, ceiling: 15240, range: 4217, cost: "~$19 million" },
  f35: { name: "F-35A Lightning II", size: 15.7, low: 1300, high: 1976, slow: 270, g: 9, roll: 250, ceiling: 15240, range: 2778, cost: "~$83 million" },
  fa18e: { name: "F/A-18E Super Hornet", size: 18.3, low: 1310, high: 1915, slow: 250, g: 7.5, roll: 225, ceiling: 15940, range: 3330, cost: "~$67 million" },
  fa18c: { name: "F/A-18C Hornet", size: 17.1, low: 1345, high: 1915, slow: 250, g: 7.5, roll: 225, ceiling: 15240, range: 3330, cost: "~$29 million" },
  f15c: { name: "F-15C Eagle", size: 19.4, low: 1480, high: 2655, slow: 240, g: 9, roll: 220, ceiling: 19800, range: 5550, cost: "~$30 million" },
  f15e: { name: "F-15E Strike Eagle", size: 19.4, low: 1480, high: 2655, slow: 275, g: 9, roll: 190, ceiling: 18290, range: 3890, cost: "~$31 million" },
  f15ex: { name: "F-15EX Eagle II", size: 19.4, low: 1480, high: 2655, slow: 275, g: 9, roll: 190, ceiling: 18290, range: 3890, cost: "~$90 million" },
};
/** Everything that flies over KestrelBeam, by id. */
export const names: Record<string, string> = { ...models, ...Object.fromEntries(Object.entries(jets).map(([id, { name }]) => [id, name])) };

/** The speed of sound at a height, m/s: it falls with the temperature up to 11 km. */
export const sound = (height: number) => 20.05 * Math.sqrt(288.15 - 0.0065 * Math.max(0, Math.min(11000, height)));
/** A jet's top speed at a height, m/s. Thin air lets it go faster. */
export const fastest = ({ low, high }: Jet, height: number) => (low + (high - low) * Math.max(0, Math.min(1, height / 11000))) / 3.6;
/** The speed that no aircraft of this kind ever passes, m/s. */
export const limit = (id: string) => (Object.hasOwn(jets, id) ? jets[id].high / 3.6 : topSpeed(id));
