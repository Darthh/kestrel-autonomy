// Kestrel, the assistant, in KestrelNav. The drone flies itself: Kestrel gives it goals, as a click on the ground does.
import type { Area } from "./beam-area.ts";
import { LANDMARKS, TOWNS } from "./beam-labels.ts";
import { kestrel, measure, until } from "./kestrel.ts";
import { findPlaces, nearby, point, readPlaces, round, sightSpots } from "./kestrel-places.ts";
import type { LatLon, Spot } from "./kestrel-places.ts";
import { AIDS, GROUND, missed } from "./nav-model.ts";
import type { Aid, Moment, Switch } from "./nav-model.ts";

export interface Page {
  area(): Area;
  now(): Moment | null;
  /** Metres in the area where the drone thinks it is, and where it is. */
  at(what: "estimate" | "truth"): [x: number, y: number, z: number];
  /** The points of its route, in metres in the area. */
  route(): { x: number; y: number; name: string }[];
  /** Start a flight, or throw why it cannot. */
  begin(): void;
  /** Send it to a place at a height above sea level. */
  send(x: number, y: number, z: number): void;
  goal(): { x: number; y: number } | null;
  resume(): void;
  flip(what: Switch): void;
  rate(times?: number): number;
}
const RATES = [1, 5, 20];

export function assist(page: Page) {
  const inside = (x: number, y: number) => x > GROUND.west + 50 && x < GROUND.east - 50 && y > GROUND.south + 50 && y < GROUND.north - 50;
  const spots = () => [
    ...page.route().map(({ x, y, name }): Spot => ({ name, kind: "landmark", at: page.area().where(x, y) })),
    ...[...LANDMARKS, ...TOWNS].filter(({ at }) => inside(...page.area().place(...at))).map(({ name, at }): Spot => ({ name, at, kind: "landmark" })),
  ];
  function here() {
    const now = page.now();
    if (!now) return null;
    const [x, y] = page.at("estimate"),
      flown = 100 - now.battery;
    return { at: page.area().where(x, y), cruise: 18, fuel: now.battery / 100, lasts: flown > 1 ? (100 * now.t) / flown : undefined };
  }
  const from = ({ near_lat, near_lon }: Record<string, unknown>): LatLon => (near_lat === undefined && near_lon === undefined ? (here()?.at ?? page.area().where((GROUND.west + GROUND.east) / 2, (GROUND.south + GROUND.north) / 2)) : point({ lat: near_lat, lon: near_lon }));
  /** In the air, if need be from the start of a flight. */
  async function airborne() {
    if (!page.now() || page.now()!.over) page.begin();
    if (!(await until(() => page.now()?.flying, 40))) throw new Error("The drone takes no goal now. It does once it is up, and until it lands.");
  }
  kestrel({
    sim: "nav",
    ideas: ["Fly to the USS Midway", "How far off is the drone’s own position?", "Switch photo matching off"],
    here,
    doing() {
      const now = page.now();
      return !now ? "" : now.over ? "" : now.steered ? "Flying to the goal" : `On its route, next: ${page.route()[now.next]?.name ?? "landing"}`;
    },
    state() {
      const now = page.now();
      if (!now) return { status: "The flight has not begun. The pilot is setting its route on the map. fly_to begins it.", route: page.route().map(({ name }) => name) };
      const thought = page.area().where(...(page.at("estimate").slice(0, 2) as [number, number])),
        real = page.area().where(...(page.at("truth").slice(0, 2) as [number, number]));
      return {
        aircraft: "quadcopter", status: now.over ? `over: ${now.outcome}` : now.steered ? "on its way to a goal the pilot gave" : "on its planned route", next_on_route: page.route()[now.next]?.name,
        thinks_it_is_at: thought.map((v) => round(v, 5)), really_at: real.map((v) => round(v, 5)), where: nearby(spots(), real), position_error_m: round(missed(now), 1), own_estimate_of_error_m: round(now.sigma, 1),
        height_above_ground_m: round(now.height), speed_km_h: round(3.6 * Math.hypot(now.velocity[0], now.velocity[1])), battery_percent: round(now.battery), minutes_flown: round(now.t / 60, 1),
        aids: Object.fromEntries((Object.keys(AIDS) as Aid[]).map((name) => [name, `${AIDS[name]}: ${now[name].on ? (now[name].used ? "in use" : "on") : "off"}${now[name].why ? `, ${now[name].why}` : ""}`])),
        altimeter_jammed: now.spoof, echo_check: now.check, time_speed: page.rate(),
      };
    },
    tools: {
      async find_places(input) {
        const sights = sightSpots(await readPlaces()).filter(({ at }) => inside(...page.area().place(...at)));
        return findPlaces([...spots(), ...sights], from(input), input);
      },
      async fly_to(input) {
        const [x, y] = page.area().place(...point(input));
        if (!inside(x, y)) throw new Error("That lies outside this map, which covers San Diego from the bay and Point Loma to Mission Bay.");
        await airborne();
        const [lat, lon] = page.area().where(x, y),
          trip = measure(here(), { lat, lon }),
          floor = page.area().height(x, y);
        page.send(x, y, input.height_m === undefined ? Math.max(page.at("estimate")[2], floor + 60) : floor + Math.max(30, Math.min(300, Number(input.height_m) || 0)));
        if (!(await until(() => page.now()?.steered, 3)) || !page.goal()) throw new Error("The drone found no way there.");
        return { under_way: true, ...trip, then: "holds there. resume_route sends it back to its route" };
      },
      resume_route() {
        const now = page.now();
        if (!now || now.over) {
          page.begin();
          return { launched: true, note: "It flies its route by itself." };
        }
        if (!now.steered) return { already: "It is flying its route by itself." };
        page.resume();
      },
      navigation_aid({ aid, on }) {
        const now = page.now();
        if (!now) throw new Error("The flight has not begun.");
        if (!(aid in AIDS) && aid !== "spoof" && aid !== "check") throw new Error("There is no such aid.");
        const was = aid in AIDS ? now[aid as Aid].on : now[aid as "spoof" | "check"];
        if (was !== on) page.flip(aid as Switch);
        return { [aid]: on ? "on" : "off" };
      },
      adjust_flight({ height_m, time_speed, heading_deg, speed_percent }) {
        const done: Record<string, unknown> = {};
        if (time_speed !== undefined) done.time_speed = page.rate(RATES.reduce((best, v) => (Math.abs(v - time_speed) < Math.abs(best - time_speed) ? v : best)));
        if (height_m !== undefined) {
          const goal = page.goal();
          if (!goal) throw new Error("It keeps the heights of its route. A height can be given with fly_to.");
          page.send(goal.x, goal.y, page.area().height(goal.x, goal.y) + (done.height_m = Math.max(30, Math.min(300, Number(height_m) || 0))) as number);
        }
        if (heading_deg !== undefined || speed_percent !== undefined) done.note = "This drone picks its own heading and speed.";
        return done;
      },
    },
  });
}
