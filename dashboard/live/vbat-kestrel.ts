// Kestrel, the assistant, in V-BAT Sim. The drone has an autopilot of its own: Kestrel sets it, as the page's buttons and radar do.
import { kestrel, measure, until } from "./kestrel.ts";
import { between, point, round } from "./kestrel-places.ts";
import type { LatLon } from "./kestrel-places.ts";
import { BOX, bearing, clamp } from "./vbat-model.ts";
import type { Patrol } from "./vbat-model.ts";

export interface Page {
  patrol(): Patrol;
  briefed(): boolean;
  launch(): void;
  /** Ask the autopilot for so many metres more height and m/s more speed. */
  trim(height: number, speed: number): void;
  rate(times?: number): number;
}
const RATES = [1, 5, 20];
/** As src/pages/patrol.cpp gives positions on the radio. */
const where = (x: number, y: number): LatLon => [1.52 + y / 110574, -91.04 + x / 111280];
const TOP = 41.7; // m/s

export function assist(page: Page) {
  const here = () => {
    const { x, y, speed, fuel, airborne } = page.patrol().drone;
    return { at: where(x, y), cruise: Math.max(speed, 28), fuel: fuel / (fuel + airborne), lasts: fuel + airborne };
  };
  async function flying() {
    if (page.patrol().phase === "deck" || !page.briefed()) throw new Error("The V-BAT stands on the flight deck. Use start_flight first.");
    // It takes orders once it is on the wing, half a minute after the launch.
    if (!(await until(() => page.patrol().phase !== "launch", 60))) throw new Error("It is still taking off. Ask the pilot to try again in a moment.");
    const patrol = page.patrol();
    if (patrol.phase !== "flying") throw new Error(patrol.phase === "landing" ? "It is landing." : "This flight is over.");
    return patrol;
  }
  kestrel({
    sim: "vbat",
    ideas: ["Start the sea search", "What is the nearest contact, and how far is it?", "Go home and land"],
    here,
    doing() {
      const { phase, drone } = page.patrol();
      return phase !== "flying" ? "" : { hand: "", point: "Flying to a point", orbit: "Circling the contact", search: "Searching the sea", land: "Going home to land" }[drone.auto];
    },
    state() {
      const patrol = page.patrol(),
        { drone, cutter, phase, tracks, selected, camera } = patrol,
        at = where(drone.x, drone.y),
        from = (p: { x: number; y: number }) => {
          const { metres, bearing: way } = between(at, where(p.x, p.y));
          return { distance_km: round(metres / 1000, 1), bearing_deg: round(way) };
        };
      return {
        aircraft: "V-BAT", status: !page.briefed() || phase === "deck" ? "on the cutter's flight deck" : phase, lat: round(at[0], 4), lon: round(at[1], 4), altitude_m: round(drone.z), speed_km_h: round(3.6 * drone.speed),
        heading_deg: round(((drone.heading * 180) / Math.PI + 360) % 360), hours_of_fuel: round(drone.fuel / 3600, 1), autopilot: drone.auto, time_speed: page.rate(),
        cutter_stone: from(cutter), sea_searched_percent: round(100 * patrol.share), camera: camera.on ? (camera.infrared ? "infrared" : "daylight") : "off",
        // Only what the crew knows: never what a vessel really is.
        contacts: tracks.map((k) => ({ id: k.id, status: k.status, ...from(k.now), lat: round(where(k.now.x, k.now.y)[0], 4), lon: round(where(k.now.x, k.now.y)[1], 4), speed_knots: round(k.speed / 0.5144), seen_by: k.source, looks_like: k.look || "not made out yet", ...(k === selected && { selected: true }) })),
      };
    },
    tools: {
      start_flight() {
        const { phase } = page.patrol();
        if (page.briefed() && phase !== "deck") throw new Error("The V-BAT is up already. It is the only aircraft here.");
        page.launch();
        return { launching: "V-BAT", note: "It is on the wing in about 30 seconds. Other tools wait for that." };
      },
      async fly_to(input) {
        const patrol = await flying(),
          [lat, lon] = point(input),
          [x, y] = [(lon + 91.04) * 111280, (lat - 1.52) * 110574];
        if (Math.max(Math.abs(x), Math.abs(y)) > BOX / 2) throw new Error("That lies outside the search box of 40 by 40 km. It can be measured, but not flown to.");
        const trip = measure(here(), { lat, lon });
        patrol.call("point", x, y);
        if (input.height_m !== undefined) page.trim(Number(input.height_m) - patrol.drone.z, 0);
        return { under_way: true, ...trip, then: "circles there" };
      },
      async land({ where: place, keep_percent }) {
        const patrol = await flying();
        if (place === "point") throw new Error("There is only sea here. It can land on the cutter Stone.");
        if (keep_percent !== undefined) throw new Error("It carries fuel for hours, and lands only when it is told to.");
        const { x, y } = patrol.cutter,
          [lat, lon] = where(x, y);
        if (patrol.drone.auto !== "land") patrol.call("land");
        return { under_way: true, landing_on: "the cutter Stone", ...measure(here(), { lat, lon }) };
      },
      async sea_search({ on }) {
        const patrol = await flying();
        if (patrol.searching !== on || (on && patrol.drone.auto !== "search")) {
          if (patrol.searching && on) patrol.call("search"); // off, and then on again
          patrol.call("search");
        }
        return { sea_search: on ? "on" : "off" };
      },
      async circle_contact({ id }) {
        const patrol = await flying(),
          index = patrol.tracks.findIndex((k) => k.id.toLowerCase() === String(id).toLowerCase());
        if (index < 0) throw new Error(`There is no contact of that name. There are: ${patrol.tracks.map((k) => k.id).join(", ") || "none yet"}.`);
        patrol.call("select", index);
        if (patrol.drone.auto !== "orbit") patrol.call("orbit");
        if (!patrol.camera.on) patrol.call("camera");
        if (patrol.camera.lock !== patrol.tracks[index]) {
          if (patrol.camera.lock) patrol.call("track");
          patrol.call("track");
        }
        return { circling: patrol.tracks[index].id, camera: "on it" };
      },
      async adjust_flight({ height_m, heading_deg, speed_percent, time_speed }) {
        const done: Record<string, unknown> = {};
        if (time_speed !== undefined) done.time_speed = page.rate(RATES.reduce((best, v) => (Math.abs(v - time_speed) < Math.abs(best - time_speed) ? v : best)));
        if (height_m === undefined && heading_deg === undefined && speed_percent === undefined) return done;
        const patrol = await flying(),
          { drone } = patrol;
        if (height_m !== undefined) page.trim((done.height_m = clamp(Number(height_m) || 0, 150, 3000)) as number - drone.z, 0);
        if (speed_percent !== undefined) page.trim(0, (TOP * clamp(Number(speed_percent), 50, 100)) / 100 - drone.speed);
        if (heading_deg !== undefined) {
          const way = (Number(heading_deg) * Math.PI) / 180,
            edge = BOX / 2 - 500,
            to = { x: clamp(drone.x + 15000 * Math.sin(way), -edge, edge), y: clamp(drone.y + 15000 * Math.cos(way), -edge, edge) };
          patrol.call("point", to.x, to.y);
          done.heading_deg = round(((bearing(drone, to) * 180) / Math.PI + 360) % 360);
        }
        return done;
      },
    },
  });
}
