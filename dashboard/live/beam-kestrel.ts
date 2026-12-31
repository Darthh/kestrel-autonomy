// Kestrel, the assistant, over KestrelBeam and Florida Sim: what it is told of the flight, where it looks for places and buildings, and
// how it flies there.
import { Autopilot, leg } from "./autopilot.ts";
import type { Field, Sight } from "./autopilot.ts";
import { TILE, readBlock } from "./beam-area.ts";
import { HASTE } from "./beam-cockpit.ts";
import type { Cockpit } from "./beam-cockpit.ts";
import type { World } from "./beam-flight.ts";
import { CITIES, LANDMARKS, TOWNS } from "./beam-labels.ts";
import { Blocks } from "./beam-model.ts";
import type { BeamScene } from "./beam-scene.ts";
import { electric } from "./airframes.ts";
import { names } from "./jets.ts";
import { kestrel, measure, note } from "./kestrel.ts";
import { ahead, beachSpots, buildings, findPlaces, located, nearby, point, readPlaces, round, sightSpots, tourOf, turret } from "./kestrel-places.ts";
import type { Building, LatLon, Spot } from "./kestrel-places.ts";

/** Buildings that a search returns, and the tiles of low ones that it loads at most. */
const FEW = 5,
  TILES = 48;
/** Metres before a building at which a drone stops to look at it. */
const SHORT = 45;
const bare = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, "");
/** The aircraft that somebody means by a name, or undefined. */
export function called(text: string) {
  const asked = bare(text),
    fits = Object.entries(names).filter(([id, name]) => asked && (id === asked || bare(name).includes(asked) || (bare(name).length > 2 && asked.includes(bare(name)))));
  return fits.sort(([a, one], [b, other]) => Number(b === asked) - Number(a === asked) || one.length - other.length)[0]?.[0];
}

export function assist(scene: BeamScene, world: World, cockpit: Cockpit, looking: () => [number, number], florida: boolean) {
  const { area } = scene,
    spots: Spot[] = [[LANDMARKS, "landmark"], [CITIES, "town"], [TOWNS, "town"]].flatMap(([list, kind]) =>
      (list as typeof TOWNS).filter(({ at }) => area.has(...area.place(...at))).map(({ name, at }) => ({ name, at, kind: kind as Spot["kind"] })));
  /** The airfields and beaches of this map, once they are asked for. */
  let map: Promise<{ fields: Field[]; beaches: [number, number][]; all: Spot[] }> | undefined;
  async function read() {
    const places = await readPlaces(),
      { airports, beaches } = places,
      shore = beaches.filter((at) => area.has(...area.place(...at)));
    const fields = airports.flatMap(({ name, runways }) => {
      const here = runways.map(([a, b, c, d]) => [...area.place(a, b), ...area.place(c, d)] as [number, number, number, number]).filter(([a, b, c, d]) => area.has(a, b) && area.has(c, d));
      return here.length ? [{ name, x: (here[0][0] + here[0][2]) / 2, y: (here[0][1] + here[0][3]) / 2, runways: here }] : [];
    });
    const strips = fields.map(({ name, x, y }): Spot => ({ name, kind: "airfield", at: area.where(x, y) })),
      others = spots.filter(({ at }) => !strips.some((s) => { // an airfield is listed once
        const [[ax, ay], [bx, by]] = [area.place(...at), area.place(...s.at)];
        return Math.hypot(ax - bx, ay - by) < 1500;
      }) );
    return { fields, beaches: shore.map((at) => area.place(...at)), all: [...strips, ...others, ...beachSpots(shore, spots), ...sightSpots(places).filter(({ at }) => area.has(...area.place(...at)))] };
  }
  const known = () => (map ??= read().catch((error) => ((map = undefined), Promise.reject(error))));

  const place = () => (cockpit.flight ? ([cockpit.flight.p[0], cockpit.flight.p[1]] as [number, number]) : looking());
  function here() {
    const { flight } = cockpit,
      at = area.where(...place());
    if (!flight) return { at };
    const pace = cockpit.auto?.pace ?? (flight.hovers ? 0.9 : 0.7);
    return { at, cruise: flight.hovers ? pace * flight.top : flight.slow + pace * (flight.top - flight.slow), fuel: flight.fuel, lasts: flight.lasts };
  }
  /** Where a search starts: near a place that was given, or near the aircraft. */
  const from = ({ near_lat, near_lon }: Record<string, unknown>): LatLon => (near_lat === undefined && near_lon === undefined ? here().at : point({ lat: near_lat, lon: near_lon }));
  /** Metres in the area of a place that Claude gave. */
  function spot(input: Record<string, unknown>): [number, number] {
    const [x, y] = area.place(...point(input));
    if (!area.has(x, y)) throw new Error(`That lies outside this map, which covers ${area.meta.size.map((v) => v / 1000).join(" by ")} km. It can be measured, but not flown to.`);
    return [x, y];
  }
  function flying() {
    const { flight } = cockpit;
    if (!flight) throw new Error("No aircraft is up. Use start_flight first.");
    if (flight.crashed) throw new Error("The aircraft has just crashed. A new one is up in five seconds.");
    if (cockpit.race) throw new Error("A race is on, and the pilot flies it alone. They can leave it with Change aircraft.");
    return flight;
  }
  async function pilot() {
    flying();
    const { fields } = await known(),
      flight = flying(), // it may have crashed meanwhile
      climb = Math.min(14, 0.45 * flight.top);
    return (cockpit.auto ??= new Autopilot(flight, { half: world.half, ground: world.ground, bad: (x, y) => !!world.water?.(x, y) }, fields, { side: 0.6 * flight.top, rise: climb, sink: climb }, note));
  }
  /** Whether something stands there. */
  const stands = (x: number, y: number) => world.parts(x, y).some(([, top]) => top > world.ground(x, y) + 4);
  /** The way to a place, with the time and battery that it takes. */
  const way = ([x, y]: [number, number]) => {
    const [lat, lon] = area.where(x, y);
    return measure(here(), { lat, lon });
  };

  // --- buildings

  /** The tall ones of the whole map, once somebody looks for one, and the low ones of the tiles searched so far. */
  let tall: Building[] | undefined;
  const low = new Map<number, Promise<{ list: Building[]; parts: World["parts"] }>>();
  const shifted = (list: Building[], x: number, y: number) => list.map((b) => ({ ...b, x: b.x + x, y: b.y + y }));
  function cottages(tile: number) {
    if (!low.has(tile)) low.set(tile, readCottages(tile).catch((error) => (low.delete(tile), Promise.reject(error))));
    return low.get(tile)!;
  }
  async function readCottages(tile: number) {
    const [x, y] = area.middle(tile),
      response = await fetch(area.file("block", tile % area.cols, Math.floor(tile / area.cols)));
    if (!response.ok) throw new Error("Part of the map did not load.");
    const { part } = await readBlock(await response.arrayBuffer(), x, y, tile),
      solid = new Blocks(part.city, part.span);
    return { list: shifted(buildings(part.city, solid), x, y), parts: (u: number, v: number) => solid.parts(u - x, v - y) };
  }
  /** Whether a building is no more than a tower on a wider one. That may be low, and so not loaded yet. */
  async function tower(b: Building) {
    const tile = area.tile(Math.floor((b.x + world.half[0]) / TILE), Math.floor((world.half[1] - b.y) / TILE));
    if (b.area > 250 || !area.built(tile)) return false;
    const { parts } = await cottages(tile);
    return turret(b, (x, y) => [...world.parts(x, y), ...parts(x, y)]);
  }
  /** What a search has named: a drone stops before it, though its walls may not be loaded yet. */
  const listed = new Set<string>();
  const key = (lat: number, lon: number) => `${lat.toFixed(4)},${lon.toFixed(4)}`;
  async function findBuildings(input: Record<string, any>) {
    const near = from(input),
      [x, y] = area.place(...near),
      { beaches } = await known(),
      { min_floors: least = 1, max_floors: most = 999, largest_m2: largest = Infinity, beach_within_m: within, water_within_m: wet } = input;
    if (!area.has(x, y)) throw new Error("That place lies outside this map.");
    if (!scene.skyline.length) throw new Error("The city is still loading. Try again in a moment.");
    const shore = (b: { x: number; y: number }) => beaches.reduce((far, [u, v]) => Math.min(far, Math.hypot(u - b.x, v - b.y)), Infinity),
      fits = (b: Building) => b.floors >= least && b.floors <= most && b.area <= largest && (within === undefined || shore(b) <= within);
    // Rings of points round it, 25 m apart, are close enough to meet any water that one would call so.
    const bank = (b: Building) => {
      if (wet === undefined) return true;
      for (let r = 25; r <= Math.min(1000, wet); r += 25) for (let k = 0; k < 16; k++) if (world.water?.(b.x + r * Math.sin((k * Math.PI) / 8), b.y + r * Math.cos((k * Math.PI) / 8))) return true;
      return false;
    };
    tall ??= scene.skyline.flatMap(({ solid, x, y }) => shifted(buildings(solid.city, solid), x, y));
    const far = (b: { x: number; y: number }) => Math.hypot(b.x - x, b.y - y);
    let found: Building[] = [];
    for (const b of tall.filter(fits).sort((a, b) => far(a) - far(b)).slice(0, 1500)) {
      if (found.length === FEW) break;
      if (bank(b) && !(await tower(b))) found.push(b);
    }
    // Over 14 m all are in the list above. The low ones come tile by tile, until no nearer one can follow.
    if (least < 5) {
      const tiles = Array.from({ length: area.cols * area.rows }, (_, tile) => tile).filter((tile) => area.built(tile)).map((tile) => ({ tile, middle: area.middle(tile) })).map(({ tile, middle: [u, v] }) => ({ tile, u, v, away: Math.hypot(u - x, v - y) }))
        .filter(({ u, v }) => within === undefined || shore({ x: u, y: v }) < within + 0.71 * TILE).sort((a, b) => a.away - b.away).slice(0, TILES);
      for (let i = 0; i < tiles.length; i += 6) {
        if (found.length === FEW && far(found[FEW - 1]) < tiles[i].away - 0.71 * TILE) break;
        const lots = await Promise.all(tiles.slice(i, i + 6).map(({ tile }) => cottages(tile)));
        found = [...found, ...lots.flatMap(({ list }) => list).filter((b) => fits(b) && bank(b))].sort((a, b) => far(a) - far(b)).slice(0, FEW);
      }
    }
    return {
      found: found.map((b) => {
        const at = area.where(b.x, b.y),
          { lat, lon, ...rest } = located(near, at),
          beach = shore(b);
        listed.add(key(...at));
        return { lat, lon, ...rest, floors: b.floors, height_m: round(b.height, 1), footprint_m2: round(b.area), ...(beach < 3000 && { beach_m: round(beach / 10) * 10 }), where: nearby(spots, at) };
      }),
      ...(!found.length && { note: "None like that near there. Try other floors, a larger footprint, or another place." }),
    };
  }

  // --- the tools

  kestrel({
    sim: florida ? "florida" : "kestrelbeam",
    ideas: florida
      ? ["Take control and cruise around", "Find a place with a lighthouse", "How far is Havana from here?"]
      : ["Take control and cruise around", "Fly me to the nearest 5-story building by a beach", "Land with 20% battery left at the nearest airport"],
    here,
    doing: () => cockpit.auto?.doing ?? "",
    state() {
      const { flight, auto } = cockpit,
        [x, y] = place(),
        at = area.where(x, y),
        base = { lat: round(at[0], 5), lon: round(at[1], 5), where: nearby(spots, at) };
      if (!flight) return { aircraft: "none is up: the pilot looks at the map, at this place", ...base };
      const { hovers, p } = flight,
        share = electric.has(flight.id) ? "battery" : "fuel",
        home = leg(x, y, { x: cockpit.home[0], y: cockpit.home[1] });
      return {
        aircraft: names[flight.id], kind: hovers ? "can hover" : "has wings and must keep moving; it needs a runway to land", ...base,
        status: flight.crashed ? `crashed: ${flight.why}` : flight.landed ? "on the ground" : "in the air",
        height_above_ground_m: round(p[2] - flight.legs - world.ground(x, y)), altitude_m: round(p[2]), speed_km_h: round(3.6 * flight.speed), heading_deg: round((((flight.yaw * 180) / Math.PI) % 360 + 360) % 360),
        ...(Number.isFinite(flight.lasts) ? { [`${share}_percent`]: round(100 * flight.fuel), minutes_left: round((flight.fuel * flight.lasts) / 60) } : { [share]: "never runs down here" }),
        ahead: ahead(spots, at, (flight.yaw * 180) / Math.PI, hovers ? 3 : 12),
        ...(auto && { keeps: { height_m: round(auto.up), speed_percent: round(100 * auto.pace) } }),
        home_km: round(home.far / 1000, 2), autopilot: auto?.doing || "off, the pilot flies",
        ...(florida && { time_speed: cockpit.haste }), ...(cockpit.race && { race: "on" }),
      };
    },
    tools: {
      async find_places(input) {
        return findPlaces((await known()).all, from(input), input);
      },
      find_buildings: findBuildings,
      async start_flight({ aircraft }) {
        const id = called(String(aircraft));
        if (!id) throw new Error(`There is no aircraft of that name. There are: ${Object.values(names).join(", ")}.`);
        if (cockpit.race) flying(); // which says why not
        cockpit.pick = id;
        document.querySelector<HTMLSelectElement>("#course")!.value = ""; // free flight, no race
        await cockpit.fly();
        if (cockpit.flight?.id !== id) throw new Error("The aircraft did not load. Try again.");
        return { aircraft: names[id], hovers: cockpit.flight.hovers, in_the_air_at: nearby(spots, here().at) };
      },
      async fly_to(input) {
        const [x, y] = spot(input),
          auto = await pilot(),
          { hovers } = auto.craft,
          building = listed.has(key(input.lat, input.lon)) || stands(x, y);
        if (input.height_m !== undefined) auto.up = Math.max(hovers ? 5 : 60, Number(input.height_m) || 0);
        const trip = way([x, y]);
        auto.go({ x, y, name: String(input.name ?? "there").slice(0, 60) }, hovers && building ? SHORT : 0);
        return { under_way: true, ...trip, then: hovers ? (building ? "hovers before the building and looks at it" : "hovers there") : "circles it" };
      },
      async cruise_around(input) {
        const auto = await pilot(),
          { hovers, slow } = auto.craft,
          start = from(input),
          [far, gap] = hovers ? [4000, 300] : slow > 40 ? [30000, 5000] : [12000, 2000],
          sights = (await known()).all.filter((s) => s.kind === (input.kind ?? "landmark"));
        // Farther off where little stands, as over the Keys.
        const tour = [far, 4 * far, 16 * far].map((reach) => tourOf(sights, start, reach, gap)).find((t) => t.length > 1);
        if (!tour) throw new Error("There are not enough such sights on this map. Try another kind, or none.");
        auto.roam(tour.map(({ name, at }): Sight => {
          const [x, y] = area.place(...at);
          return { name, x, y, short: hovers && stands(x, y) ? 70 : 0 };
        }));
        return { cruising: true, sights: tour.map((s) => s.name), note: "It goes from sight to sight and says what each is, until the pilot touches the controls or asks for something else." };
      },
      async land({ where, lat, lon, name, on_roof, keep_percent: keep }) {
        const auto = await pilot(),
          flight = flying();
        if (where === "nearest_airfield") {
          const next = auto.nearest();
          if (!next) throw new Error("No airfield on this map has a runway that this aircraft can use.");
          const report = { airfield: next.field.name, ...way([next.field.x, next.field.y]), minutes: round(next.seconds / 60, 1) };
          if (keep !== undefined) {
            if (!Number.isFinite(flight.lasts)) throw new Error("Batteries and tanks never run down here, so there is no percentage to wait for. It could land at the nearest airfield now.");
            if (!(keep > 0 && keep < 100)) throw new Error("keep_percent must lie between 0 and 100.");
            auto.reserve = keep / 100;
            return { armed: true, nearest_now: report, note: "It turns for whichever airfield is nearest when the time comes." };
          }
          const why = auto.descend(next.field);
          if (why) throw new Error(why);
          return { under_way: true, ...report };
        }
        if (keep !== undefined) throw new Error("keep_percent works only with nearest_airfield.");
        const [x, y] = where === "home" ? cockpit.home : where === "point" ? spot({ lat, lon }) : flight.p,
          field = auto.fields.map((f) => ({ f, ...leg(x, y, f) })).sort((a, b) => a.far - b.far)[0],
          // What has wings lands on the runway there, if there is one.
          why = auto.descend(!flight.hovers && field?.far < 4000 ? field.f : { x, y, name: where === "point" ? String(name ?? "there").slice(0, 60) : where === "home" ? "home" : "this spot" }, !!on_roof);
        if (why) throw new Error(flight.hovers || !field ? why : `${why} The nearest is ${field.f.name}, ${round(field.far / 1000, 1)} km away: use nearest_airfield.`);
        return { under_way: true, ...way([x, y]) };
      },
      async adjust_flight({ height_m, heading_deg, speed_percent, time_speed }) {
        const done: Record<string, unknown> = {};
        if (time_speed !== undefined) {
          if (!florida) throw new Error("Time runs at its own speed on this map. Only Florida Sim can run it faster.");
          cockpit.hurry(HASTE.reduce((best, v) => (Math.abs(v - time_speed) < Math.abs(best - time_speed) ? v : best)));
          done.time_speed = cockpit.haste;
        }
        if (height_m === undefined && heading_deg === undefined && speed_percent === undefined) return done;
        const auto = await pilot();
        if (height_m !== undefined) done.height_m = auto.up = Math.max(auto.craft.hovers ? 5 : 60, Math.min(auto.craft.ceiling, Number(height_m) || 0));
        if (speed_percent !== undefined) done.speed_percent = 100 * (auto.pace = Math.max(0.2, Math.min(1, Number(speed_percent) / 100 || 0)));
        if (heading_deg !== undefined) auto.cruise((Number(heading_deg) * Math.PI) / 180);
        else if (!auto.task) auto.craft.hovers ? auto.stay() : auto.cruise();
        return { ...done, now: auto.doing };
      },
      async stop({ then }) {
        const auto = await pilot();
        if (then === "release") auto.release();
        else auto.stay();
        return { now: auto.doing || "the pilot flies" };
      },
    },
  });
}
