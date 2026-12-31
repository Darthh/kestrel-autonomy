// Kestrel, the assistant, in Ukraine Sim: what it is told of the flight, and how it flies there. Every aircraft here can hover.
import { Autopilot, leg } from "./autopilot.ts";
import type { Craft, Field } from "./autopilot.ts";
import { kestrel, measure, note } from "./kestrel.ts";
import { ahead, findPlaces, nearby, point, round, tourOf } from "./kestrel-places.ts";
import type { LatLon, Spot } from "./kestrel-places.ts";
import { DEG, HALF, pad, placed, places, where } from "./pilot-model.ts";
import type { Flight, Plains } from "./pilot-model.ts";

/** Where the aircraft can come down to be looked after. */
const FIELDS: Field[] = [pad, { name: "Kramatorsk Airfield", x: -9648, y: 8370 }].map(({ name, x, y }) => ({ name, x, y, runways: [] }));
const PACES = [1, 3, 10]; // as in pilot.html

/** What the page lets Kestrel do. */
export interface Page {
  flight(): Flight<Plains>;
  /** Go on flying, if the flight waits. */
  fly(): void;
  /** Leave the acrobatic mode, which has no autopilot. */
  steady(): void;
  /** Time runs this many times faster, where the page offers it. */
  setPace(times: number): number;
}
const limits = (f: Flight<Plains>) => f.drone[f.mode === "sport" ? "sport" : "normal"];
/** The autopilot for a flight of Ukraine Sim. */
export function handsFor(f: Flight<Plains>, say: (text: string) => void) {
  const { terrain } = f;
  const craft: Craft = {
    get p() { return [f.x, f.y, f.z] as [number, number, number]; },
    get v() { return [f.vx, f.vy, f.vz] as [number, number, number]; },
    get yaw() { return f.yaw; },
    get speed() { return f.v; },
    get landed() { return f.grounded; },
    get crashed() { return !!f.outcome; },
    get top() { return limits(f).speed; },
    get fuel() { return f.battery / 100; },
    // As it has gone so far.
    get lasts() { return f.battery < 99 ? (100 * f.time) / (100 - f.battery) : Infinity; },
    hovers: true, slow: 0, throttle: 0, legs: 0.2, lean: 1, rate: 1, ceiling: 5000,
    steepest: () => 1,
    surface(x, y) {
      let top = terrain.ground(x, y);
      for (const [solid] of terrain.under(x, y)) top = Math.max(top, solid.top);
      return top;
    },
  };
  const { speed, climb, descent } = limits(f);
  // Woods, gardens and water are no place to land.
  const bad = (x: number, y: number) => [-10, 0, 10].some((dx) => [-10, 0, 10].some((dy) => [10, 12, 80].includes(terrain.land(x + dx, y + dy))));
  const auto = new Autopilot(craft, { half: [HALF, HALF], ground: (x, y) => terrain.ground(x, y), bad }, FIELDS, { side: speed, rise: climb, sink: descent }, say);
  if (f.drone.altitude) auto.up = Math.min(f.drone.altitude, Math.max(120, f.agl));
  return auto;
}

export function assist(page: Page) {
  const spots: Spot[] = [
    ...FIELDS.map(({ name, x, y }): Spot => ({ name, kind: "airfield", at: where(x, y) })),
    ...places.map(({ name, kind, x, y }): Spot => ({ name, kind: ["city", "town", "village", "district"].includes(kind) ? "town" : kind === "water" ? "lake" : kind === "park" ? "park" : "landmark", at: where(x, y) })),
  ];
  let auto: Autopilot | null = null,
    last = 0;
  /** A flight that began anew is the pilot's. */
  function current() {
    const f = page.flight();
    if (f.time < last) auto = null;
    last = f.time;
    return f;
  }
  function pilot() {
    const f = current();
    if (f.wreck) throw new Error("The aircraft has crashed. A new one is up in a few seconds.");
    if (f.outcome) throw new Error("This flight is over. The pilot can press Restart.");
    page.steady();
    auto ??= handsFor(f, note);
    page.fly();
    return auto;
  }
  function here() {
    const f = page.flight();
    return { at: where(f.x, f.y), cruise: (auto?.pace ?? 0.9) * limits(f).speed, fuel: f.battery / 100, lasts: f.battery < 99 ? (100 * f.time) / (100 - f.battery) : undefined };
  }
  const from = ({ near_lat, near_lon }: Record<string, unknown>): LatLon => (near_lat === undefined && near_lon === undefined ? here().at : point({ lat: near_lat, lon: near_lon }));
  function spot(input: Record<string, unknown>) {
    const [x, y] = placed(...point(input));
    if (Math.max(Math.abs(x), Math.abs(y)) > HALF - 100) throw new Error("That lies outside this map, which covers 40 by 40 km. It can be measured, but not flown to.");
    return { x, y };
  }
  const way = (to: { x: number; y: number }) => {
    const [lat, lon] = where(to.x, to.y);
    return measure(here(), { lat, lon });
  };
  kestrel({
    sim: "ukraine",
    ideas: ["Take control and cruise around", "Land at the nearest airfield with 20% battery left", "How far is Kyiv from here?"],
    here,
    doing: () => auto?.doing ?? "",
    state() {
      const f = page.flight(),
        at = where(f.x, f.y);
      return {
        aircraft: f.drone.name, kind: "can hover", lat: round(at[0], 5), lon: round(at[1], 5), where: nearby(spots, at),
        status: f.outcome || (f.grounded ? "on the ground" : "in the air"), height_above_ground_m: round(f.agl), altitude_m: round(f.z), speed_km_h: round(3.6 * f.v), heading_deg: round(((f.yaw / DEG) % 360 + 360) % 360),
        ahead: ahead(spots, at, f.yaw / DEG, 8), ...(auto && { keeps: { height_m: round(auto.up), speed_percent: round(100 * auto.pace) } }),
        battery_percent: round(f.battery), home_km: round(f.home / 1000, 2), wind_m_s: round(f.wind, 1), autopilot: auto?.doing || "off, the pilot flies", ...(f.strike && { mission: f.strike.task }),
      };
    },
    tools: {
      find_places(input) {
        return findPlaces(spots, from(input), input);
      },
      fly_to(input) {
        const to = spot(input),
          hands = pilot();
        if (input.height_m !== undefined) hands.up = Math.max(30, Math.min(3000, Number(input.height_m) || 0)); // over the trees
        const trip = way(to);
        hands.go({ ...to, name: String(input.name ?? "there").slice(0, 60) });
        return { under_way: true, ...trip, then: "hovers there" };
      },
      cruise_around(input) {
        const hands = pilot(),
          tour = tourOf(spots.filter((s) => s.kind === (input.kind ?? "town")), from(input), 9000, 800);
        if (tour.length < 2) throw new Error("There are not enough such sights near here. Try another kind, or none.");
        hands.roam(tour.map(({ name, at }) => {
          const [x, y] = placed(...at);
          return { name, x, y, short: 0 };
        }));
        return { cruising: true, sights: tour.map((s) => s.name), note: "It goes from place to place and says what each is, until the pilot touches the controls or asks for something else." };
      },
      land({ where: wanted, lat, lon, name, on_roof, keep_percent: keep }) {
        const hands = pilot(),
          f = page.flight();
        if (wanted === "nearest_airfield") {
          const next = hands.nearest()!,
            report = { airfield: next.field.name, ...way(next.field), minutes: round(next.seconds / 60, 1) };
          if (keep !== undefined) {
            if (!(keep > 0 && keep < 100)) throw new Error("keep_percent must lie between 0 and 100.");
            hands.reserve = keep / 100;
            return { armed: true, nearest_now: report, note: "It turns for whichever airfield is nearest when the time comes." };
          }
          const why = hands.descend(next.field);
          if (why) throw new Error(why);
          return { under_way: true, ...report };
        }
        if (keep !== undefined) throw new Error("keep_percent works only with nearest_airfield.");
        const to = wanted === "home" ? { x: f.start.x, y: f.start.y } : wanted === "point" ? spot({ lat, lon }) : { x: f.x, y: f.y },
          why = hands.descend({ ...to, name: wanted === "home" ? "home" : wanted === "point" ? String(name ?? "there").slice(0, 60) : "this spot" }, !!on_roof);
        if (why) throw new Error(why);
        return { under_way: true, ...way(to) };
      },
      adjust_flight({ height_m, heading_deg, speed_percent, time_speed }) {
        const hands = pilot(),
          done: Record<string, unknown> = {};
        if (time_speed !== undefined) done.time_speed = page.setPace(PACES.reduce((best, v) => (Math.abs(v - time_speed) < Math.abs(best - time_speed) ? v : best)));
        if (height_m !== undefined) done.height_m = hands.up = Math.max(30, Math.min(3000, Number(height_m) || 0));
        if (speed_percent !== undefined) done.speed_percent = 100 * (hands.pace = Math.max(0.2, Math.min(1, Number(speed_percent) / 100 || 0)));
        if (heading_deg !== undefined) hands.cruise(Number(heading_deg) * DEG);
        else if (!hands.task && (height_m !== undefined || speed_percent !== undefined)) hands.stay();
        return { ...done, now: hands.doing };
      },
      stop({ then }) {
        const hands = pilot();
        if (then === "release") hands.release();
        else hands.stay();
        return { now: hands.doing || "the pilot flies" };
      },
    },
  });
  return {
    /** Kestrel's sticks for the next tick, or null while the pilot has them. `touched` says that the pilot moves a stick. */
    input(dt: number, touched: boolean) {
      current();
      if (touched && auto?.task) {
        auto.release();
        note("You have the controls.");
      }
      return auto?.input(dt) ?? null;
    },
  };
}
