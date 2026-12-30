import { models as names, proxy } from "./airframes.ts";
import { cities } from "./city.ts";
import { checkIntent } from "./commander.ts";
import type { AircraftPreset } from "./airframes.ts";
import type { Intent } from "./commander.ts";
import type { Ground } from "./geography.ts";
import type { CommandKind } from "./recorder.ts";

/** A box in local metres: [south, west, north, east]. */
export type Rect = [s: number, w: number, n: number, e: number];
export type Skill = "survey" | "orbit" | "expanding_square";
export type NavFilter = "eskf" | "ieskf" | "ukf";
/** [label, visibility (scales detection and camera swath), wind m/s, gust m/s]. */
export type Weather = [label: string, visibility: number, wind: number, gust: number];
/** The scenario texts the planner builds on, by name (presets.js, or the .cfg files in tests). */
export type Presets = Record<string, Pick<KestrelPreset, "text">>;
/** A mission in the planner's catalogue. */
export interface Mission {
  title: string;
  site: string;
  objective: string;
  /** Default survey box, or null to take the scenario's own. */
  area: Rect | null;
  /** Presets key of the scenario it builds on. */
  source: string;
  loss?: number;
  priority?: Rect;
  effect?: string;
  spacing?: number;
  profile?: string;
  ship?: boolean;
  skill?: Skill;
  count?: number;
  weather?: string;
  rescue?: number;
}
/** A flight plan: everything a saved plan or shared link holds. validate() checks every field. */
export interface Plan {
  id: string;
  site: string;
  /** Lead aircraft model id. */
  profile: string;
  /** Model id per aircraft for a mixed fleet, or empty. */
  fleet: string[];
  /** Fly the aircraft's own preset lines (aircraft.json). */
  preset: boolean;
  count: number;
  seed: number;
  weather: string;
  /** Seconds into the flight at which one aircraft fails, or 0. */
  loss: number;
  /** Fly over the site's real ground, and among its buildings where there is a city. */
  grid: boolean;
  /** Hold the altitude above the ground below, not above the launch point (with `grid`). Plans from before this lack it. */
  follow?: boolean;
  loaded: boolean;
  sea: number;
  filter: NavFilter;
  note: string;
  priority: Rect | null;
  area: Rect;
  spacing: number;
  alt: number;
  skill: Skill;
  orbit: number;
  dwell: number;
  step: number;
  legs: number;
  /** The Mission Commander objective this plan was generated from. */
  intent?: Intent;
  /** Map markers, [north, east]. */
  marks: [n: number, e: number][];
}
/** An instructor action at a frame: [frame, kind, ...the Engine.command arguments]. */
export type ReplayCommand = [frame: number, kind: CommandKind, ...args: (string | number)[]];
export interface Bookmark {
  t: number;
  label: string;
  /** The aircraft selected when it was made. */
  selected: number;
}
/** A shared recording as parsed from a link or file, before replaySpec() checks it. */
export interface ReplayData {
  version?: unknown;
  plan?: unknown;
  commands?: unknown;
  marks?: unknown;
  t?: unknown;
  build?: unknown;
}
/** A checked recording: replay the plan and apply the commands at their frames. */
export interface Replay {
  plan: Plan;
  commands: ReplayCommand[];
  marks: Bookmark[];
  t: number;
  build: unknown;
}
/** What estimate() works out for a plan. */
export interface Estimate {
  lanes: number;
  seconds: number;
  /** Survey area, km². */
  area: number;
  /** Camera strip width, m. */
  swath: number;
}
// Only structured, bounded inputs cross from saved plans into the simulator.
// Shared links never accept arbitrary scenario text, HTML or remote scripts.
export const sites: Record<string, string> = {
  "mission-bay": "Mission Bay",
  "san-diego": "Downtown San Diego",
  "pacific-beach": "Pacific Beach",
  "la-jolla": "La Jolla",
  miramar: "Miramar",
  oceanside: "Oceanside",
  "torrey-pines": "Torrey Pines",
  "san-elijo": "San Elijo Lagoon",
  hodges: "Lake Hodges",
  cuyamaca: "Lake Cuyamaca",
  borrego: "Borrego Badlands",
  emerald: "Emerald Bay",
};
export const weather: Record<string, Weather> = {
  clear: ["Clear", 1, 4, 0.8],
  haze: ["Haze", 0.72, 5, 1.1],
  rain: ["Rain", 0.55, 7, 1.3],
  snow: ["Snow", 0.5, 5, 1.4],
  fog: ["Fog", 0.35, 3, 0.5],
  night: ["Night", 0.45, 4, 0.8],
};
const mission = (
  title: string,
  site: string,
  objective: string,
  area: Rect | null,
  options: Partial<Omit<Mission, "title" | "site" | "objective" | "area">> = {}
): Mission => ({
  title,
  site,
  objective,
  area,
  source: "sandbox",
  ...options,
});
export const missions: Record<string, Mission> = {
  wildfire: mission(
    "Wildfire Watch",
    "cuyamaca",
    "Map the simulated fire perimeter. Compare camera coverage with completed survey lanes.",
    [100, -300, 600, 300],
    { loss: 55, priority: [200, -100, 500, 100], effect: "fire" }
  ),
  sandbox: mission(
    "Shoreline survey",
    "mission-bay",
    "Complete seven shoreline transects and return to base.",
    [150, -450, 900, 450],
    { spacing: 150, profile: "vbat" }
  ),
  sea_search: mission(
    "Maritime rescue",
    "mission-bay",
    "Review observations of six simulated people adrift, then follow the return to the moving deck.",
    [450, 150, 750, 450],
    { source: "sea_search", ship: true, skill: "expanding_square", count: 1 }
  ),
  flood: mission(
    "Hurricane response",
    "san-elijo",
    "Map flood exposure in low-lying cells. Mark sections for a field inspection.",
    [80, -400, 700, 400],
    { effect: "flood", weather: "rain" }
  ),
  mountain: mission(
    "Mountain rescue",
    "emerald",
    "Compare optical and thermal detections from the team. Select a rescue track on the map to inspect its sources.",
    [100, -150, 400, 150],
    { rescue: 10, spacing: 40, weather: "haze", count: 3 }
  ),
  offshore: mission(
    "Offshore inspection",
    "torrey-pines",
    "Circle a simulated offshore installation for a two-minute visual inspection.",
    [250, -600, 550, -300],
    { count: 1, skill: "orbit", effect: "turbine" }
  ),
  wetland: mission(
    "Environmental survey",
    "hodges",
    "Compare simulated shoreline movement with the original water mask.",
    [50, -350, 650, 350],
    { effect: "shore", spacing: 70 }
  ),
  quake: mission(
    "Earthquake response",
    "mission-bay",
    "Inspect simulated damage sites and flag locations needing a second look.",
    [80, -250, 480, 250],
    { effect: "damage", spacing: 50 }
  ),
  ship_recovery: mission(
    "Shipboard operations",
    "mission-bay",
    "Record deck motion, survey completion and the final touchdown.",
    [200, 300, 1000, 1500],
    { source: "ship_recovery", ship: true, count: 1, spacing: 200 }
  ),
  infrastructure: mission(
    "Infrastructure inspection",
    "borrego",
    "Inspect the marked structures. Compare observations with a repeat pass.",
    [120, -240, 520, 240],
    { effect: "inspection", spacing: 60 }
  ),
  forest: mission(
    "Forest mapping",
    "cuyamaca",
    "Collect terrain samples and export the observed 3D surface.",
    [80, -240, 620, 240],
    { effect: "forest", spacing: 60 }
  ),
  swarm_dense: mission(
    "Compact fleet survey",
    "hodges",
    "Review six aircraft sharing a compact survey.",
    null,
    { source: "swarm_dense", count: 6 }
  ),
  tailsitter_survey: mission(
    "Tail-sitter survey",
    "san-elijo",
    "Inspect hover, transition and wing flight.",
    null,
    { source: "tailsitter_survey", count: 1, profile: "vbat" }
  ),
};
export const version = 1;
export const profileTypes = Object.keys(names);
export const modelAt = (plan: Pick<Plan, "fleet" | "profile">, id: number) => plan.fleet?.[id] || plan.profile;
/** A scenario config's "key = value" lines, by key (comments dropped). */
export function params(config: string) {
  const entries: Record<string, string> = {};
  for (const row of config.split("\n")) {
    const [key, val] = row.split("#")[0].split("=");
    if (val !== undefined) entries[key.trim()] = val.trim();
  }
  return entries;
}
export function template(id: string, presets: Presets, model?: AircraftPreset | null, site?: string): Plan {
  const m = missions[id];
  const a = params(presets[m.source].text);
  const custom = model?.lines?.length && !m.ship && !m.skill;
  if (custom) Object.assign(a, params(model.lines.join("\n")));
  const place = site || m.site;
  return {
    id,
    site: place,
    profile: model?.id || m.profile || (m.ship ? "mq8c" : "bolt"),
    fleet: [],
    preset: !!custom,
    count: m.count || 3,
    seed: 1,
    weather: m.weather || "clear",
    loss: m.loss || 0,
    // The real world, wherever it has been surveyed. A jet's survey is far above it and beyond.
    grid: Object.hasOwn(cities, place) && !m.ship && (!custom || (Number(a.altitude) <= 300 && a.survey.split(/\s+/).every((v) => Math.abs(Number(v)) <= 3000))),
    loaded: false,
    sea: m.ship ? 3 : 0,
    filter: "eskf",
    note: "",
    priority: custom ? null : m.priority || null,
    area: !custom && m.area ? [...m.area] : (a.survey.split(/\s+/).map(Number) as Rect),
    spacing: Number((!custom && m.spacing) || a.survey_spacing || 60),
    // Above most of downtown; its tallest towers are flown round.
    alt: place === "san-diego" && !custom ? 120 : Number(a.altitude || 40),
    skill: m.skill || "survey",
    orbit: 80,
    dwell: 120,
    step: 60,
    legs: 12,
    marks: [],
  };
}
const finite = (v: unknown, low: number, high: number): v is number =>
  Number.isFinite(v) && (v as number) >= low && (v as number) <= high;
const inside = (v: unknown, lo: number, hi: number): v is number => Number.isInteger(v) && finite(v, lo, hi);
// The loaded atlas can have a nearer edge than the nominal 16 km half width.
const FIELD = 15600;
const MAX_SECONDS = 7200;
/** Metres kept from walls, roofs and the ground, on top of 3-sigma. */
export const CLEARANCE = 8;
/** Aircraft in one plan. Past the engine's eight, wings run out of survey heights to fly at. */
export const MAX_FLEET = 24;
const MAX_WINGS = 8;
export function changeSkill(p: Plan, skill: Skill, presets: Presets): Plan {
  if (skill === "survey") return { ...p, skill };
  const base = p.preset ? template(p.id, presets) : p;
  return {
    ...p, skill, count: 1, loss: 0, fleet: [], preset: false,
    area: base.area, alt: base.alt, spacing: base.spacing, priority: base.priority,
  };
}
const rect = (r: unknown): r is Rect =>
  Array.isArray(r) &&
  r.length === 4 &&
  r.every((v) => finite(v, -FIELD, FIELD)) &&
  r[2] - r[0] >= 30 &&
  r[3] - r[1] >= 30;
export function validate(p: Plan, model?: Pick<AircraftPreset, "cruise_ms"> | null, site?: Ground | null) {
  if (
    !p ||
    (["id", "site", "weather"] as const).some((k) => typeof p[k] !== "string") ||
    !Object.hasOwn(missions, p.id) ||
    !Object.hasOwn(sites, p.site) ||
    !Object.hasOwn(weather, p.weather) ||
    !profileTypes.includes(p.profile) ||
    !["eskf", "ieskf", "ukf"].includes(p.filter) ||
    !["survey", "orbit", "expanding_square"].includes(p.skill)
  )
    throw Error("Choose a supported mission, site, aircraft and filter.");
  const m = missions[p.id];
  checkIntent(p);
  if (
    !inside(p.count, 1, MAX_FLEET) ||
    !inside(p.seed, 0, 999999) ||
    !inside(p.sea, 0, 6) ||
    !finite(p.alt, 15, 6000) ||
    !finite(p.spacing, 20, 10000) ||
    !inside(p.loss, 0, 3600) ||
    !finite(p.orbit, 25, 500) ||
    !finite(p.dwell, 10, 600) ||
    !finite(p.step, 20, 200) ||
    !inside(p.legs, 2, 24) ||
    typeof p.grid !== "boolean" ||
    !["boolean", "undefined"].includes(typeof p.follow) ||
    typeof p.loaded !== "boolean" ||
    typeof p.note !== "string" ||
    p.note.length > 120
  )
    throw Error("Review the highlighted numeric limits and the briefing.");
  if (
    !rect(p.area) ||
    (p.priority !== null &&
      (!rect(p.priority) || p.priority.some((v, i) => (i < 2 ? v < p.area[i] : v > p.area[i]))))
  )
    throw Error("Draw a survey at least 30 m per side. Keep the priority box inside it.");
  if (
    !Array.isArray(p.marks) ||
    p.marks.length > 24 ||
    p.marks.some((a) => !Array.isArray(a) || a.length !== 2 || a.some((v) => !finite(v, -FIELD - 400, FIELD + 400)))
  )
    throw Error("A plan can have up to 24 markers inside the atlas.");
  if (
    !Array.isArray(p.fleet) ||
    typeof p.preset !== "boolean" ||
    (p.fleet.length > 0 &&
      (p.preset ||
        p.fleet.length !== p.count ||
        p.profile !== p.fleet[0] ||
        p.fleet.some((id) => !profileTypes.includes(id))))
  )
    throw Error("Check the individual aircraft selections.");
  if (p.preset && (p.skill !== "survey" || m.ship))
    throw Error("Only land surveys can use an aircraft preset.");
  if (p.count > MAX_WINGS && Array.from({ length: p.count }, (_, i) => proxy[p.fleet[i] || p.profile]).some((a) => a !== "multirotor"))
    throw Error(`More than ${MAX_WINGS} aircraft must all be rotorcraft: each wing needs a survey height of its own.`);
  if ((p.skill !== "survey" || m.ship) && p.count !== 1)
    throw Error("Use a single aircraft for a skill or ship exercise.");
  if ((m.ship && p.grid) || (p.loss && p.count < 2))
    throw Error("Review fleet size, loss exercise and surface selection.");
  if ((p.area[3] - p.area[1]) / p.spacing >= 48) throw Error("Increase lane spacing to stay within 48 lanes.");
  if (site?.gridReach && p.area.some((v) => Math.abs(v) > site.gridReach! - 400))
    throw Error("Keep the survey at least 400 m inside the selected field map.");
  if (site && p.marks.some(([n, e]) => !Number.isFinite(site.ground(n, e))))
    throw Error("Keep all markers inside the selected field map.");
  // Links are parsed before their model is resolved. At that point only reject plans
  // that exceed the time limit even at the fastest supported speed for the airframe.
  const fastest = proxy[p.profile] === "multirotor" ? 70 : 300;
  if (estimate(p, model ?? { cruise_ms: fastest }).seconds > MAX_SECONDS)
    throw Error("Estimated flight exceeds two hours. Reduce the area or altitude, or increase lane spacing.");
  return p;
}
export function estimate(p: Plan, model?: Pick<AircraftPreset, "cruise_ms"> | null): Estimate {
  const [s, w, n, e] = p.area;
  const passes = p.intent?.passes || 1;
  const lanes = (Math.floor((e - w) / p.spacing + 1e-9) + 1) * passes;
  const speed = (p.preset && model?.cruise_ms) || 10;
  // Up and down: in hover at 3 m/s up and 1.5 m/s down; a wing cruising above 500 m hovers only to
  // 150 m and climbs and descends the rest on the wing at 15% of its speed, at least 5 m/s.
  const wing = proxy[p.profile] !== "multirotor" && p.alt > 500;
  const vertical = wing ? 150 * 1.4 + (2 * (p.alt - 150)) / Math.max(5, 0.15 * speed) : p.alt * 1.4;
  const distance = Math.hypot((n + s) / 2, (e + w) / 2);
  const path =
    p.skill === "survey"
      ? ((n - s) * lanes + (e - w) * passes) / p.count
      : p.skill === "orbit"
        ? p.dwell * speed
        : p.step * Math.floor((p.legs + 1) ** 2 / 4);
  return {
    lanes: p.skill === "survey" ? lanes : 0,
    seconds: Math.ceil((2 * distance + path) / speed + vertical),
    area: ((n - s) * (e - w)) / 1e6,
    swath: 2 * p.alt * Math.tan((40 * Math.PI) / 180) * weather[p.weather][1],
  };
}
export function elevations(p: Plan, site: Ground) {
  const reach = Math.max(200, ...p.area.map(Math.abs));
  const maxReach = Math.min(16000, site.gridReach ?? 16000);
  if (reach > maxReach) throw Error("Survey extends beyond the terrain grid.");
  const step = Math.ceil(Math.min(maxReach, reach * 1.2) / 32);
  const grid: number[] = [];
  for (let j = -32; j <= 32; j++)
    for (let i = -32; i <= 32; i++) {
      const h = site.ground(j * step, i * step);
      if (!Number.isFinite(h)) throw Error("Terrain unavailable beyond the atlas.");
      grid.push(Math.round(((h as number) - site.baseHeight) * 10) / 10);
    }
  return { step, grid };
}
/** The scenario keys config() sets over the preset's own. */
interface ScenarioOptions {
  name: string;
  agents: number;
  survey: string;
  survey_spacing: number;
  lane_length?: number;
  survey_priority?: string;
  survey_passes?: number;
  survey_until?: number;
  battery_reserve?: number;
  altitude: number;
  wind_speed: number;
  wind_gust: number;
  filter: NavFilter;
  payload_fraction: number;
  fence_radius: number;
  duration: number;
  airframe?: string;
  airframes?: string;
  sea_state?: number;
  agent_failures?: string;
  sar_targets?: number;
  target_walk?: number;
  terrain_follow?: number;
  detect_prob?: number;
  skill?: string;
  skill_args?: string;
  elevation_grid?: string;
  elevation_step?: number;
  buildings?: string;
  building_clearance?: number;
  radio_terrain?: number;
  antennas?: string;
}
export function config(p: Plan, presets: Presets, models: AircraftPreset[], site: Ground) {
  const model = p?.preset ? models.find((a) => a.id === p.profile) : null;
  validate(p, model, site);
  if (p.preset && !model) throw Error("Aircraft preset unavailable.");
  const m = missions[p.id];
  const base = presets[m.source].text,
    a = params(base),
    own = params(model?.lines.join("\n") || "");
  // A wing needs room past the lanes to turn, and lining up from the wrong side takes a loop of
  // two turns; the fence stands one more turn off, since a wing turns away rather than stops.
  // The values are numeric strings; the arithmetic converts them.
  const radius = own.wing_speed ? (own.wing_speed as unknown as number) ** 2 / (9.80665 * Math.tan((((own.wing_bank as unknown as number) || 35) * Math.PI) / 180)) : 0;
  const [s, w, n, e] = p.area,
    [, , speed, gust] = weather[p.weather];
  const opts: ScenarioOptions = {
    name: p.id,
    agents: p.count,
    survey: p.area.join(" "),
    survey_spacing: p.spacing,
    altitude: p.alt,
    wind_speed: speed,
    wind_gust: gust,
    filter: p.filter,
    payload_fraction: p.loaded ? 0.2 : 0,
    fence_radius: Math.max(
      Number(a.fence_radius || 1200),
      Math.ceil(Math.hypot(Math.max(Math.abs(s), Math.abs(n)) + 2 * radius, Math.max(Math.abs(w), Math.abs(e)) + 2 * radius) + radius + 300),
      Number(own.fence_radius || 0)
    ),
    duration: Math.min(
      MAX_SECONDS,
      Math.max(
        Number(a.duration || 900),
        Number(own.duration || 0),
        2 * estimate(p, model).seconds
      )
    ),
  };
  if (p.intent) {
    opts.battery_reserve = p.intent.reserve;
    opts.survey_until = 60 * p.intent.minutes;
    opts.duration = Math.min(MAX_SECONDS, Math.max(opts.duration, opts.survey_until + estimate(p, model).seconds));
    opts.survey_passes = p.intent.passes;
    if (p.priority && p.skill === "survey") opts.survey_priority = p.priority.join(" ");
  }
  opts.airframe = proxy[p.profile];
  if (p.fleet.length) opts.airframes = p.fleet.map((id) => proxy[id]).join(" ");
  if (m.ship) opts.sea_state = p.sea;
  // Fewer rows than half as many again as aircraft: share each row in pieces, so that all have work.
  const rows = Math.floor((e - w) / p.spacing + 1e-9) + 1;
  if (p.count > MAX_WINGS && rows < 1.5 * p.count) opts.lane_length = Math.max(50, Math.ceil((n - s) / Math.ceil((1.5 * p.count) / rows)));
  if (p.loss) {
    if (p.loss >= opts.duration) throw Error("Choose a failure time inside the simulation.");
    opts.agent_failures = "1@" + p.loss;
  }
  if (m.rescue) Object.assign(opts, { sar_targets: m.rescue, target_walk: 0.5 }); // lost, tired and on foot
  if (m.rescue || p.id === "sea_search") opts.detect_prob = 0.85 * weather[p.weather][1];
  if (p.skill !== "survey") {
    opts.skill = p.skill;
    const box = p.intent?.goal === "inspect" && p.priority ? p.priority : p.area;
    opts.skill_args = [
      (box[0] + box[2]) / 2,
      (box[1] + box[3]) / 2,
      ...(p.skill === "orbit"
        ? [p.orbit, p.dwell]
        : [p.step, p.legs, ...(p.id === "sea_search" ? [0.3, 0.25] : [0, 0])]),
    ].join(" ");
  } else if (m.skill === "expanding_square") {
    opts.skill = "";
    opts.skill_args = "";
  }
  if (p.grid) {
    const { grid, step } = elevations(p, site);
    opts.elevation_grid = grid.join(" ");
    opts.elevation_step = step;
    if (p.follow) opts.terrain_follow = 1;
    if (site.city) {
      opts.buildings = site.city.obstacles(p.area, site.baseHeight);
      opts.building_clearance = CLEARANCE;
      // Hills and buildings now cut the radio, so the ground station gets proper antennas.
      opts.radio_terrain = 1;
      opts.antennas = site.city.antennas(p.area, site.baseHeight).join(" ");
    }
  }
  const entries = { ...a, ...own, ...opts };
  return Object.entries(entries)
    .filter(([, v]) => v !== "")
    .map(([k, v]) => k + " = " + v + "\n")
    .join("");
}

/** Whether a drawn zone, metres from the launch point, is one that a shared link may hold. */
export const zoneFits = (n: unknown, e: unknown, r: unknown) => finite(n, -24000, 24000) && finite(e, -24000, 24000) && finite(r, 15, 30000);
// A shared replay is an instruction list for this build. Only the same bounded
// actions as the local controls are permitted. Never execute an uploaded cfg.
export function replaySpec(data: ReplayData | null | undefined): Replay {
  if (data?.version !== version) throw Error("Unsupported recording version.");
  const plan = validate(data.plan as Plan);
  const commands = data.commands ?? [],
    marks = data.marks ?? [];
  if (!Array.isArray(commands) || commands.length > 48) throw Error("Invalid command count.");
  let last = 0;
  for (const row of commands) {
    if (!Array.isArray(row)) throw Error("Expected a timed action.");
    const [frame, kind, ...args]: unknown[] = row;
    const [value, n, e, r] = args;
    const ok =
      ((kind === "fail" || kind === "recall") && args.length === 1 && inside(value, 0, plan.count - 1)) ||
      (kind === "wind" && args.length === 2 && value === 10 && n === 235) ||
      (kind === "outage" && args.length === 2 && ["gps_outages", "link_losses"].includes(value as string) && n === 30) ||
      (kind === "zone" &&
        args.length === 4 &&
        ["gps_jammers", "gps_spoofers", "comm_jammers", "no_fly_zones", "air_defenses"].includes(value as string) &&
        zoneFits(n, e, r));
    if (!inside(frame, last, 2 * MAX_SECONDS) || !ok) throw Error("Unsupported instructor action.");
    last = frame;
  }
  if (
    !Array.isArray(marks) ||
    marks.length > 80 ||
    marks.some(
      (m: Partial<Bookmark> | null) =>
        !m ||
        !inside(m.selected, 0, plan.count - 1) ||
        !finite(m.t, 0, MAX_SECONDS) ||
        typeof m.label !== "string" ||
        m.label.length > 120
    )
  )
    throw Error("Invalid bookmarks.");
  const t = data.t ?? 0;
  if (!finite(t, 0, MAX_SECONDS)) throw Error("Invalid recording time.");
  return {
    plan,
    commands, // checked above, row by row
    marks: marks.map(({ t, label, selected }: Bookmark) => ({ t, label, selected })),
    t,
    build: data.build,
  };
}
