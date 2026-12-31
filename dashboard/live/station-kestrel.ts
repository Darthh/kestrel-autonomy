// Kestrel, the assistant, in the ground station. It types orders into Mission Commander, launches the plan and runs the mission.
import type { Order } from "./commander.ts";
import type { LatLng } from "./geography.ts";
import { kestrel } from "./kestrel.ts";
import { round } from "./kestrel-places.ts";
import type { Plan } from "./missions.ts";
import type { Frame } from "./recorder.ts";

export interface Page {
  /** The frame on the screen, or null while a plan is drawn or the station loads. */
  frame(): Frame | null;
  plan(): Plan | null;
  site(): string;
  seen(): number;
  selected(): number;
  running(): boolean;
  /** Latitude and longitude of local north and east metres. */
  where(n: number, e: number): LatLng;
  /** Read an order into the plan, and say what was read. */
  order(text: string): Promise<{ order: Order; plan: Plan }>;
  launch(): Promise<void>;
  play(on: boolean): void;
  speed(times?: string): string;
  recall(drone: number): void;
  name(drone: number): string;
}
const told = ({ intent, area, count, alt }: Plan) => ({ objective: intent?.goal ?? "the exercise's own survey", drones: count, altitude_m: alt, area_m: { south: area[0], west: area[1], north: area[2], east: area[3] }, ...(intent && { minutes: intent.minutes, coverage_percent: intent.coverage, battery_to_keep_percent: intent.reserve }) });

export function assist(page: Page) {
  kestrel({
    sim: "station",
    ideas: ["Search the whole area with 3 drones and keep 25% battery", "Which drone has the least battery left?", "Run it 10 times faster"],
    here() {
      const drone = page.frame()?.reports[page.selected()];
      return drone ? { at: page.where(drone.p[0], drone.p[1]), fuel: drone.battery / 100 } : null;
    },
    state() {
      const frame = page.frame(),
        plan = page.plan();
      if (!frame) return plan ? { status: "a plan is drawn on the map and not flown yet", site: page.site(), plan: told(plan) } : { status: "the station is loading" };
      return {
        status: frame.finished ? "the mission is over" : page.running() ? "the mission is running" : "the mission is paused", site: page.site(), plan: plan && told(plan), minutes_flown: round(frame.t / 60, 1), area_seen_percent: round(page.seen()), time_speed: page.speed(),
        drones: frame.reports.map((a, i) => {
          const [lat, lon] = page.where(a.p[0], a.p[1]);
          return { name: page.name(i), ...(i === page.selected() && { selected: true }), status: a.lost ? "no contact" : a.outcome.replace(/_/g, " "), task: a.behavior.split(" > ").at(-1)?.replace(/_/g, " "), battery_percent: round(a.battery), height_m: round(a.p[2]), lat: round(lat, 5), lon: round(lon, 5), km_from_home: round(Math.hypot(a.p[0], a.p[1]) / 1000, 2), gps: a.gps_used ? "in use" : "not in use" };
        }),
      };
    },
    tools: {
      async plan_mission({ order }) {
        const { order: read, plan } = await page.order(String(order).slice(0, 300));
        return { plan: told(plan), read: read.read, not_understood: read.unread, contradictions: read.clashes, note: "The plan is on the map. fly_mission launches it." };
      },
      async fly_mission() {
        if (page.frame()) throw new Error("There is no new plan on the map. Use plan_mission first.");
        await page.launch();
        return { launched: true };
      },
      playback({ play, speed, recall_drone: drone }) {
        const frame = page.frame();
        if (!frame) throw new Error("No mission is running. The map shows a plan.");
        if (speed !== undefined) page.speed(String(speed));
        if (drone !== undefined) {
          if (!Number.isInteger(drone) || drone < 1 || drone > frame.reports.length) throw new Error(`There are drones 1 to ${frame.reports.length}.`);
          page.recall(drone - 1);
        }
        if (play !== undefined) page.play(play);
        return { running: page.running(), time_speed: page.speed(), ...(drone && { recalled: page.name(drone - 1) }) };
      },
    },
  });
}
