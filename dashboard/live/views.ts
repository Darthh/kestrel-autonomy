import { callsign, clock, colors } from "./geography.ts";
import { CLEARANCE, MAX_FLEET, missions, weather, sites, estimate, validate, elevations } from "./missions.ts";
import { cities } from "./city.ts";
import { objectives } from "./commander.ts";
import { activity, summary } from "./recorder.ts";
import { electric, models as names, proxy, specs } from "./airframes.ts";
import type { Goal, Order, Request } from "./commander.ts";
import type { Ground } from "./geography.ts";
import type { Plan, Skill } from "./missions.ts";
import type { AircraftPreset } from "./airframes.ts";
import type { AgentReport, ExplainedEvent, Frame, Recorder, TreeNode, TreeSnapshot } from "./recorder.ts";
/** A table or list cell: HTML or a number. */
export type Cell = string | number;
/** The plan fields entered as whole numbers. */
type NumberField = { [K in keyof Plan]-?: Plan[K] extends number ? K : never }[keyof Plan];
export const esc = (s: unknown) =>
  String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
export const btn = (id: string, text: string, primary = false) =>
  '<button type="button" class="' +
  (primary ? "primary" : "button") +
  '" data-act="' +
  id +
  '">' +
  text +
  "</button>";
export const icon = (name: string) =>
  '<svg class="icon" aria-hidden="true"><use href="assets/icons.svg#' + name + '"/></svg>';
export const metric = (name: string, value: Cell) =>
  '<div class="metric"><span>' + name + "</span><b>" + value + "</b></div>";
export const table = (labels: string[], rows: Cell[][]) =>
  '<div class="scroll"><table><thead><tr>' +
  labels.map((t) => "<th>" + t + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows.map((r) => "<tr>" + r.map((t) => "<td>" + t + "</td>").join("") + "</tr>").join("") +
  "</tbody></table></div>";
export const stats = (rows: Cell[][]) =>
  "<dl>" + rows.map(([name, val]) => "<div><dt>" + name + "</dt><dd>" + val + "</dd></div>").join("") + "</dl>";
export function options(items: Record<string, string>, value: string | number) {
  return Object.entries(items)
    .map(
      ([id, label]) =>
        '<option value="' +
        esc(id) +
        '" ' +
        (String(value) === id ? "selected" : "") +
        ">" +
        esc(label) +
        "</option>"
    )
    .join("");
}
export function choose(name: string, label: string, items: Record<string, string>, value: string | number) {
  return (
    '<label class="field">' + label + '<select id="' + name + '">' + options(items, value) + "</select></label>"
  );
}
const numeric = (name: string, label: string, value: number, min: number, max: number) =>
  '<label class="field">' +
  label +
  '<input type="number" id="' +
  name +
  '" value="' +
  value +
  '" step="1" min="' +
  min +
  '" max="' +
  max +
  '"></label>';
const mapped = <T, U>(obj: Record<string, T>, fn: (v: T) => U) => Object.fromEntries(Object.entries(obj).map(([k, v]) => [k, fn(v)]));
export const elapsed = (t: number | null) => (Number.isFinite(t) ? clock(t!) : "—");
const chip = (name: string, val: string) => '<div class="spread"><span>' + name + "</span><small>" + val + "</small></div>";

export function commanderForm(p: Plan) {
  const v: Request = p.intent || { goal: "search", minutes: 12, reserve: 20, coverage: 90 };
  return '<div class="stack"><h2>Give the fleet an objective</h2><p>Use the drawn area and selected aircraft. Each proposal replaces the exercise pattern and uses generic flight physics.</p>' +
    '<form class="stack" id="orderForm"><label class="field">Type an order<input id="order" required maxlength="300" autocomplete="off" aria-describedby="orderHint"></label>' +
    '<p class="muted" id="orderHint">Example: survey the north half with 4 aircraft, be back with 30% battery within 20 minutes. It fills in the form below from a fixed list of phrases.</p>' +
    '<div class="row"><button class="button">Read order</button></div></form>' +
    '<div id="orderReading" class="stack" role="status"></div>' +
    '<form class="stack" id="objectives">' +
    choose("purpose", "Objective", objectives, v.goal) +
    '<div class="triple">' +
    numeric("windowMinutes", "Work limit · min", v.minutes, 2, 90) +
    numeric("minCoverage", "Coverage goal · %", v.coverage, 50, 100) +
    numeric("minReserve", "Reserve · %", v.reserve, 12, 60) + '</div>' +
    '<div id="proposal" class="stack" aria-live="polite"></div>' +
    '<div class="row">' + btn("applyObjective", "Use proposal", true) + btn("edit", "Cancel") + '</div></form></div>';
}

/** What a typed order set, what it left alone and which words were not used. */
export function orderReading(o: Order) {
  return (o.read.length ? "<h3>Read from your order</h3>" + stats(o.read) : "<p>No setting was read from this order.</p>") +
    (o.unread.length ? '<p class="amber">Not understood and not used: ' + o.unread.map((w) => "“" + esc(w) + "”").join(", ") + ".</p>" : "") +
    (/\bavoid/i.test(o.unread.join()) ? "<p>A plan cannot hold places to avoid. Draw the survey area clear of them.</p>" : "") +
    o.clashes.map((c) => '<p class="amber">Two different values, so neither was used. ' + esc(c) + ".</p>").join("") +
    (o.kept.length ? '<p class="muted">Left as they were: ' + o.kept.join(", ") + ".</p>" : "");
}

export function objectiveSummary(p: Plan) {
  const v = p.intent;
  if (!v) return "";
  const descriptions: Record<Goal, string> = {
    search: "Distribute rows across the team. Surviving aircraft bid again when a teammate stops reporting.",
    monitor: "Sweep the selected region repeatedly. A priority box narrows the search. Score cells seen in the last 90 seconds.",
    maintain: "Rotate preferred aircraft between sweeps. Score cells with repeat visits or observations from multiple aircraft.",
    inspect: "One aircraft orbits the priority box centre or area centre. Orbit completion replaces the area coverage goal.",
    rescue: "The team searches for ten simulated people and shares its optical and thermal sightings. Select a rescue track to inspect it.",
    terrain: "Survey overlapping strips above sampled terrain. Export the observed surface in Debrief.",
  };
  return '<h3>' + objectives[v.goal] + '</h3><p>' + descriptions[v.goal] + '</p>' +
    stats([
      ["Team", p.count + " aircraft · " + p.alt + " m above base"],
      ["Pattern", p.skill === "orbit" ? p.orbit + " m radius · " + p.dwell + " s dwell" :
        v.passes + " × " + estimate(p).lanes / v.passes + " lanes · " + p.spacing + " m spacing"],
      ...(p.skill === "survey" ? [["Goal", v.coverage + "% coverage"]] : []),
      ["Start return by", v.minutes + " min · " + v.reserve + "% reserve"],
    ]) +
    (p.priority && p.skill === "survey" ? '<p>Priority rows receive four times the auction weight.</p>' : "") +
    (estimate(p).seconds > 60 * v.minutes ? '<p class="danger">Estimated flight exceeds the work window. Recovery may start before all tasks finish.</p>' : "");
}

export function form(p: Plan, models: AircraftPreset[]) {
  const m = missions[p.id];
  const locked = m.ship || p.skill !== "survey";
  const profiles = Object.fromEntries(models.map((o) => [o.id, [o.maker, o.name].filter(Boolean).join(" ")]));
  const optional = !p.intent && models.find((o) => o.id === p.profile)?.lines.length && !locked && !p.fleet.length;
  const inp = (key: NumberField, title: string, lo: number, hi: number) => numeric(key, title, p[key], lo, hi);
  return (
    '<form id="planner" class="tall">' +
    '<div class="spread"><h2>Mission plan</h2>' +
    btn("library", "Library") +
    "</div>" +
    '<div class="row">' + btn("commander", "Mission Commander", true) +
    (p.intent ? btn("clearObjective", "Clear intent") : "") + "</div>" +
    (p.intent ? "<strong>" + objectives[p.intent.goal] + " · " + p.intent.minutes + " min · " + p.intent.reserve + "% reserve</strong>" : "") +
    choose(
      "scenario",
      "Exercise",
      mapped(missions, (a) => a.title),
      p.id
    ) +
    '<p class="muted">' +
    (p.intent ? "Review the generated pattern below or change the objective." : m.objective) +
    "</p>" +
    choose("site", "Survey base", sites, p.site) +
    choose("aircraft", p.fleet.length ? "KST-01" : "Aircraft", profiles, p.profile) +
    '<button type="button" id="planModelButton" data-act="models" aria-label="Open aircraft hangar"><canvas id="plannedModel" width="600" height="222"></canvas></button>' +
    '<div class="row">' +
    btn("models", "Inspect 3D") +
    (optional ? btn("preset", "Load survey preset") : "") +
    "</div>" +
    (p.count > 1
      ? '<label><input type="checkbox" id="mixed" ' +
        (p.fleet.length ? "checked" : "") +
        "> Choose each aircraft</label>"
      : "") +
    p.fleet
      .slice(1)
      .map((id, i) => choose("member" + (i + 1), callsign(i + 1), profiles, id))
      .join("") +
    '<p class="muted">Visual model · ' +
    (p.preset ? "Illustrative survey preset" : "Generic simulation physics") +
    "</p>" +
    '<div class="triple">' +
    inp("count", "Aircraft", 1, locked ? 1 : MAX_FLEET) +
    inp("seed", "Seed", 0, 999999) +
    inp("alt", "Altitude m", 15, 6000) +
    "</div>" +
    '<div class="row">' +
    btn("area", "Draw area") +
    btn("priority", "Priority box") +
    btn("clearPriority", "Clear") +
    "</div>" +
    '<div class="spread"><small>Drag on the map in 2D</small><div class="row">' +
    btn("undo", "Undo") +
    btn("redo", "Redo") +
    "</div></div>" +
    '<div id="preview"></div>' +
    '<div class="pair">' +
    inp("spacing", "Spacing m", 20, 10000) +
    choose(
      "weather",
      "Weather",
      mapped(weather, (a) => a[0]),
      p.weather
    ) +
    "</div>" +
    '<div class="pair">' +
    choose(
      "skill",
      "Capability",
      { survey: "Lane survey", orbit: "Orbit", expanding_square: "Expanding square" },
      p.skill
    ) +
    choose("filter", "Estimator", { eskf: "ESKF", ieskf: "Iterated ESKF", ukf: "UKF" }, p.filter) +
    "</div>" +
    (p.skill === "orbit"
      ? '<div class="pair">' +
        inp("orbit", "Radius m", 25, 500) +
        inp("dwell", "Duration s", 10, 600) +
        "</div>"
      : "") +
    (p.skill === "expanding_square"
      ? '<div class="pair">' + inp("step", "Step m", 20, 200) + inp("legs", "Legs", 2, 24) + "</div>"
      : "") +
    (p.count > 1 ? inp("loss", "KST-02 failure at s (0 disables)", 0, 3600) : "") +
    (m.ship
      ? inp("sea", "Sea state", 0, 6)
      : '<label><input id="grid" type="checkbox" ' +
        (p.grid ? "checked" : "") +
        (Object.hasOwn(cities, p.site) ? "> Fly over the real ground and among the real buildings</label>" : "> Use map elevations in the simulation</label>") +
        (p.grid ? '<label><input id="follow" type="checkbox" ' + (p.follow ? "checked" : "") + "> Follow the ground: hold the altitude above it</label>" : "")) +
    '<label><input id="loaded" type="checkbox" ' +
    (p.loaded ? "checked" : "") +
    "> External load (+20% mass and drag)</label>" +
    '<label class="field">Briefing note<input id="note" maxlength="120" value="' +
    esc(p.note) +
    '" placeholder="Optional objective"></label>' +
    '<div class="row">' +
    btn("preflight", "Review preflight", true) +
    btn("save", "Save plan") +
    btn("cancelPlan", "Cancel") +
    "</div></form>"
  );
}
export function preview(p: Plan, model?: AircraftPreset | null, site?: Ground | null) {
  try {
    validate(p, model, site);
    const e = estimate(p, model);
    return (
      '<div class="triple">' +
      metric("Area", e.area.toFixed(2) + " km²") +
      metric("Lanes", e.lanes || "Skill") +
      metric("Est. time", clock(e.seconds)) +
      "</div>"
    );
  } catch (e) {
    return '<p class="danger">' + esc((e as Error).message) + "</p>";
  }
}
// Estimates use the simulated cruise speed in the selected survey preset.
export function aircraftReference(model?: AircraftPreset | null) {
  // aircraft.json gives a published entry its cruise Mach number and two source links.
  const spec = model?.published as { cruise_mach: number; sources: string[] } | undefined;
  if (!Number.isFinite(spec?.cruise_mach)) return "";
  return (
    '<div class="aircraft-reference"><div class="row"><strong>Mach ' +
    spec!.cruise_mach.toFixed(2) +
    "</strong><span>Published cruise speed</span>" +
    '<a href="' +
    esc(spec!.sources[0]) +
    '" target="_blank" rel="noopener">Shield AI specifications ↗</a>' +
    '<a href="' +
    esc(spec!.sources[1]) +
    '" target="_blank" rel="noopener">Design overview ↗</a>' +
    '</div><p class="muted">' +
    esc(model!.assumed) +
    "</p></div>"
  );
}
export function checklist(p: Plan, model: AircraftPreset | null | undefined, site: Ground) {
  validate(p, model, site);
  const est = estimate(p, model),
    m = missions[p.id],
    brief: string[] = [];
  const [s, w, n, e] = p.area;
  const grid = p.grid ? elevations(p, site) : null;
  if (grid && !site.city && !p.follow && Math.max(...grid.grid) > p.alt)
    brief.push("Terrain rises above the planned altitude. Surface contact during flight ends the run as a crash.");
  if (p.grid && p.follow && Array.from({ length: p.count }, (_, i) => proxy[p.fleet[i] || p.profile]).some((a) => a !== "multirotor"))
    brief.push("A wing cannot climb steep ground at its speed. It follows gentle slopes and passes higher over steep ones.");
  const high = p.grid && site.city ? site.city.near([Math.min(s, 0), Math.min(w, 0), Math.max(n, 0), Math.max(e, 0)], 50)
    .filter((b) => b.top - site.baseHeight > p.alt - CLEARANCE && b.base - site.baseHeight < p.alt + CLEARANCE) : [];
  if (high.length)
    brief.push(`${high.length} building part${high.length > 1 ? "s come" : " comes"} within ${CLEARANCE} m of the planned altitude or higher, the tallest ${Math.round(high[0].top - site.baseHeight)} m. Rotorcraft fly between, round or over them. Wings hold their height, go round, and skip lane ends beside them.`);
  if (est.lanes > 1 && p.spacing > est.swath)
    brief.push("Lane spacing exceeds the nominal camera footprint. Expect gaps.");
  if (p.loss) brief.push("KST-02 will stop reporting at " + clock(p.loss) + ".");
  if (p.count > 1 && Array.from({ length: p.count }, (_, i) => proxy[p.fleet[i] || p.profile]).some((a) => a !== "multirotor"))
    brief.push("Each wing has a separate survey height. Pad 1 adds 20 m, pad 2 adds 40 m, and so on.");
  if (p.priority && !p.intent) brief.push("The priority box is scored separately and does not change the lane auction.");
  const goal =
    p.skill === "survey"
      ? "Complete " + est.lanes + " lanes"
      : "Complete the " + p.skill.replace("_", " ") + " pattern";
  return (
    '<div class="stack"><h2>' +
    (p.intent ? objectives[p.intent.goal] : m.title) +
    " / " +
    sites[p.site] +
    "</h2><p>" +
    (p.intent ? "Commander proposal" : m.objective) +
    "</p>" + objectiveSummary(p) + "<p>" +
    esc(p.note) +
    "</p>" +
    preview(p, model) +
    stats([
      [
        "Aircraft",
        p.fleet.length ? p.fleet.map((id) => names[id]).join(", ") : p.count + " × " + names[p.profile],
      ],
      [
        "Simulation physics",
        p.preset
          ? "Illustrative preset"
          : "Generic " +
            [...new Set((p.fleet.length ? p.fleet : [p.profile]).map((id) => proxy[id]))].join(" / "),
      ],
      ...[...new Set(p.fleet.length ? p.fleet : [p.profile])].map((id) => {
        const [cost, speed, height, range] = specs[id];
        return [names[id] + " (reported)", speed + " max · " + height + " ceiling · " + range + " range · " + cost];
      }),
      ["Survey bounds (north, east)", [s, w].join(", ") + " to " + [n, e].join(", ") + " m"],
      ...(est.lanes
        ? [
            ["Survey legs", est.lanes + " × " + (n - s) + " m · " + p.spacing + " m apart"],
            ["Total on survey legs", ((est.lanes * (n - s)) / 1000).toFixed(2) + " km"],
          ]
        : []),
      ["Reference", p.alt + (p.grid && p.follow ? " m above the ground below" : " m above the base")],
      ["Observation", Math.round(est.swath) + " m nominal footprint"],
      ["Navigation", p.filter.toUpperCase() + " / GPS, visual, inertial"],
      [
        "Conditions",
        weather[p.weather][0] +
          ", mean wind " +
          weather[p.weather][2] +
          " m/s" +
          (m.ship ? ", sea " + p.sea : ""),
      ],
      [
        "Surface",
        m.ship
          ? "Moving deck"
          : p.grid
            ? "65 × 65 DEM / " + grid!.step + " m" + (site.city ? " and surveyed buildings" : "")
            : "Flat physics / geographic reference",
      ],
      ["Energy", p.loaded ? "Loaded, illustrative" : "Unloaded, illustrative"],
      ["Seed", p.seed],
      ["Goal", goal + " and recover"],
    ]) +
    '<p class="muted">Duration is a distance and speed estimate. Weather changes simulated wind, visual coverage and rescue detection. All performance curves are illustrative.</p>' +
    (p.preset && model?.lines.length
      ? "<p>" +
        esc(model.summary) +
        " Assumptions include " +
        esc(model.assumed) +
        ". " +
        ((model.published?.sources as string[] | undefined) || [])
          .map((u, i) => '<a href="' + esc(u) + '" target="_blank" rel="noopener">Source ' + (i + 1) + "</a>")
          .join(" ") +
        "</p>"
      : aircraftReference(model)) +
    brief.map((t) => '<p class="amber">' + t + "</p>").join("") +
    '<div class="row">' +
    btn("launch", "Launch simulation", true) +
    btn("edit", "Edit plan") +
    "</div></div>"
  );
}
export function fleetRows(state: Pick<Frame, "reports">, selected: number, wide = false) {
  return state.reports
    .map((a, i) => {
      const pct = Math.round(a.battery);
      return (
        '<button data-select="' +
        i +
        '" class="fleet-row" aria-pressed="' +
        (selected === i) +
        '" style="--tone:' +
        (a.outcome === "shot_down" ? "#ff3b30;--friend:#ff3b30" : colors[i % colors.length]) +
        '"><i></i><strong>' +
        callsign(i) +
        '</strong><span class="' +
        (a.lost ? "danger" : "") +
        '">' +
        esc(activity(a)) +
        '</span><small class="' +
        (a.lost ? "danger" : "") +
        '">' +
        (a.lost ? "STALE" : pct + "%") +
        "</small></button>" +
        (wide
          ? '<p class="muted">' +
            names[a.model] +
            " / " +
            (a.lost ? "Last contact " + elapsed(a.seen) : "3σ " + (a.sigma * 3).toFixed(1) + " m") +
            "</p>"
          : "")
      );
    })
    .join("");
}
export function instruments(state: Frame, selected: number, rec: Recorder, imperial: boolean, engineering: boolean) {
  const a = state.reports[selected],
    raw = state.agents[selected],
    h = a.lost ? a : engineering ? raw : a;
  const [n, e, z] = h.p,
    g = rec.plan.grid ? rec.site.ground(n, e) : rec.site.baseHeight;
  const height = z + rec.site.baseHeight - (g ?? rec.site.baseHeight);
  const speed = Math.hypot(...h.v),
    units = (v: number) => (imperial ? Math.round(v * 3.28084) + " ft" : v.toFixed(1) + " m");
  const rate = (100 - a.battery) / Math.max(a.seen || 0, 1);
  const battery = a.lost ? "—" : a.battery.toFixed(1) + "%";
  const eta =
    !a.lost && a.outcome === "flying" && rate > 0.001 ? Math.round(a.battery / rate / 60) + " min" : "—";
  const sensors = a.lost
    ? "Unavailable"
    : (a.gps_used ? "GPS" : a.vo ? "Visual" : "Inertial") + " / " + (a.wing ? "Wing" : "Hover mode");
  const age =
    a.seen == null ? "None" : elapsed(a.seen) + " (" + Math.max(0, Math.round(state.t - a.seen)) + " s ago)";
  const health = a.lost
    ? "No signal"
    : a.outcome !== "flying"
      ? "Final report"
      : a.safety
        ? "Intervening"
        : !a.gps_used
          ? "GPS offline"
          : "Linked";
  const course =
    speed > 0.45 ? (Math.round(((Math.atan2(h.v[1], h.v[0]) * 180) / Math.PI + 360) % 360) % 360) + "°" : "—";
  return (
    '<div class="pad"><div class="spread"><h2>' +
    callsign(selected) +
    '</h2><button id="restore" data-act="collapse">Details</button><small class="' +
    (a.lost ? "danger" : "good") +
    '">' +
    health.toUpperCase() +
    "</small></div>" +
    (a.lost ? '<p class="danger">Stale telemetry. Last valid report ' + age + ".</p>" : "") +
    '<div class="triple">' +
    metric("Height AGL", a.lost ? "—" : units(height)) +
    metric("Speed", a.lost ? "—" : imperial ? (speed * 2.237).toFixed(1) + " mph" : speed.toFixed(1) + " m/s") +
    metric("3σ horiz.", a.lost ? "—" : units(3 * a.sigma)) +
    "</div>" +
    stats([
      ["Navigation", sensors],
      ["Track / range", a.lost ? "—" : course + " / " + units(Math.hypot(n, e))],
      [
        electric.has(a.model) ? "Energy / est. left" : "Fuel / est. left",
        battery + " / " + eta,
      ],
      ...(engineering && !a.lost
        ? [
            ["True horizontal error", raw.err.toFixed(2) + " m"],
            ["Elevation MSL", units(z + rec.site.baseHeight)],
            ["Wind N/E", a.wind.join(", ") + " m/s"],
          ]
        : []),
      ...(a.deck && !a.lost
        ? [
            ["Deck roll / pitch", a.deck.roll.toFixed(1) + "° / " + a.deck.pitch.toFixed(1) + "°"],
            [
              "Relative to deck",
              units(Math.hypot(n - a.deck.n, e - a.deck.e)) + " / " + units(z - a.deck.heave) + " up",
            ],
            ["Sea state / heave", rec.plan.sea + " / " + units(a.deck.heave)],
          ]
        : []),
    ]) +
    '<div class="energy"><i style="width:' +
    (a.lost ? 0 : Math.max(0, Math.min(100, a.battery))) +
    '%"></i></div>' +
    '<div class="spread"><button data-act="debug" class="textlink">Behavior tree ' +
    icon("chevron-right") +
    '</button><button data-act="history">Flight history ' +
    icon("chevron-right") +
    "</button></div></div>"
  );
}
export function eventButton(e: ExplainedEvent, i: number, acked = false, details = false) {
  return (
    '<button class="event" data-event="' +
    i +
    '"><small class="' +
    e.level +
    '">' +
    clock(e.t) +
    " &nbsp; " +
    e.who +
    " &nbsp; " +
    e.level +
    (acked ? " / Seen" : "") +
    "</small><b>" +
    esc(e.title) +
    "</b>" +
    (details && e.why ? "<p>" + esc(e.why) + "</p>" : "") +
    "</button>"
  );
}
export function chart(points: number[], label: string, color = "#63c8c8") {
  const a = points.filter(Number.isFinite);
  if (!a.length) return "";
  const low = Math.min(...a),
    top = Math.max(...a);
  const line = a
    .map((v, i) =>
      [8 + (500 * i) / Math.max(1, a.length - 1), 94 - (61 * (v - low)) / (top - low || 1)]
        .map((x) => x.toFixed(1))
        .join(",")
    )
    .join(" ");
  return (
    '<svg viewBox="0 0 516 106" class="chart" role="img" aria-label="' +
    label +
    '"><text x="9" y="17">' +
    label +
    "  /  " +
    low.toFixed(2) +
    " to " +
    top.toFixed(2) +
    '</text><polyline fill="none" stroke="' +
    color +
    '" stroke-width="1.7" points="' +
    line +
    '"/></svg>'
  );
}
function branches(a: AgentReport, frames: Frame[], id: number, skill: Skill) {
  const paths = frames.map((f) => f.reports[id].behavior);
  const names: Record<string, string[]> = {
    EmergencyLand: ["LandInPlace"],
    ReturnToHome: ["FlyHome", "Land"],
    Mission: ["Takeoff", skill === "survey" ? "Survey" : "Skill", "FlyHome", "Land"],
  };
  const current = a.behavior.split(" > ");
  return (
    '<h3>Behavior at last report</h3><div class="branch active">Root</div>' +
    Object.entries(names)
      .map(([branch, leaves]) => {
        const chosen = current[1] === branch;
        const seen = paths.some((p) => p.startsWith("Root > " + branch));
        return (
          '<div class="branch ' +
          (chosen ? "active" : "") +
          '" style="margin-left:14px">' +
          esc(branch) +
          " · " +
          (chosen ? "Active" : seen ? "Previously active" : "Skipped") +
          "</div>" +
          leaves
            .map((leaf, i) => {
              const active = chosen && current[2] === leaf;
              const visited = paths.includes("Root > " + branch + " > " + leaf);
              const status = active
                ? "Active"
                : visited && chosen && i < leaves.indexOf(current[2])
                  ? "Completed"
                  : visited
                    ? "Earlier"
                    : chosen
                      ? "Pending"
                      : "Skipped";
              return (
                '<div class="branch ' +
                (active ? "active" : "muted") +
                '" style="margin-left:32px">' +
                leaf +
                " · " +
                status +
                "</div>"
              );
            })
            .join("")
        );
      })
      .join("") +
    "<small>Branch history uses the sampled active path. Short transitions can fall between frames.</small>"
  );
}
// The engine's own tree: every node with the status it had at the snapshot.
function engineTree(snapshot: TreeSnapshot) {
  const word: Record<string, string> = { running: "Active", success: "Succeeded", failure: "Failed", idle: "Not ticked" };
  const glyph: Record<string, string> = { fallback: "?", sequence: "→", condition: "◇", action: "▸" };
  const rows: string[] = [];
  (function walk(n: TreeNode, depth: number) {
    rows.push(
      '<div class="branch ' +
        (n.status === "running" ? "active" : n.status === "idle" ? "muted" : "") +
        '" style="margin-left:' +
        depth * 16 +
        'px"><span aria-hidden="true">' +
        (glyph[n.kind] || "·") +
        "</span> " +
        esc(n.name) +
        " · " +
        (word[n.status] || n.status) +
        "</div>"
    );
    (n.children || []).forEach((c) => walk(c, depth + 1));
  })(snapshot.tree, 0);
  return (
    "<h3>Behavior tree at " +
    clock(snapshot.t) +
    "</h3>" +
    rows.join("") +
    "<small>Node statuses read from the engine whenever the active path changed: ? fallback (first branch that does not fail), → sequence, ◇ condition, ▸ action.</small>"
  );
}
export function inspect(rec: Recorder, k: number, id: number, tree = false) {
  const f = rec.frames[k],
    a = f.reports[id],
    agent = summary(rec, k).agents[id];
  const frames = rec.frames.slice(0, k + 1).filter((x) => !x.reports[id].lost);
  const v = frames.map((x) => x.agents[id]),
    events = rec.events.slice(0, f.eventCount);
  const initial = frames.find((x) => x.t >= 30);
  const draw = initial ? 100 - initial.reports[id].battery : 0;
  const prediction = draw > 0 ? (initial!.t * 100) / draw : NaN;
  const trace = events
    .map((e, i) => (e.id === id && e.kind === "behavior" ? eventButton(e, i, false, true) : ""))
    .join("");
  return (
    '<div class="stack"><div class="spread"><h2>' +
    callsign(id) +
    " / " +
    names[a.model] +
    "</h2><small>" +
    elapsed(a.seen) +
    " last report</small></div>" +
    (a.lost ? '<p class="danger">Disconnected. The following values are from recorded reports.</p>' : "") +
    (tree
      ? ((snapshot) => (snapshot ? engineTree(snapshot) : branches(a, frames, id, rec.plan.skill)))(
          rec.treeAt?.(id, a.lost && a.seen !== null ? rec.at(a.seen) : k)
        ) +
        stats([
          ["GPS", a.gps_used ? "Used" : "Unavailable"],
          ["Visual odometry", a.vo ? "Active" : "Offline"],
          ["Battery", a.battery + "%"],
          ["Horizontal uncertainty", a.sigma + " m"],
          ["Guidance", activity(a)],
        ]) +
        "<h3>Transition history</h3><p>Choose a transition to inspect its recorded inputs.</p><div>" +
        trace +
        "</div>"
      : stats([
          ["Distance reported", Math.round(agent.distance) + " m"],
          ["Energy used", (100 - a.battery).toFixed(1) + " percentage points"],
          ["Navigation RMSE (simulation)", agent.rmse.toFixed(2) + " m"],
          ["Within 3σ", (agent.inside * 100).toFixed(1) + "%"],
        ]) +
        stats([
          ["Endurance projected at 30 s", elapsed(prediction)],
          ["Recorded time", elapsed(a.seen)],
          [
            "IMU / barometer / magnetometer",
            [a.imu_ok, a.baro_ok, a.mag_ok].map((x) => (x ? "OK" : "Offline")).join(" / "),
          ],
        ]) +
        chart(
          v.map((x) => x.battery),
          "Energy remaining (%)",
          "#8bdab1"
        ) +
        chart(
          v.map((x) => Math.hypot(...x.accel)),
          "Accelerometer magnitude (m/s²)"
        ) +
        chart(
          v.map((x) => Math.hypot(...x.gyro)),
          "Gyroscope magnitude (rad/s)"
        ) +
        chart(
          v.map((x) => 3 * x.sigma),
          "Estimate 3σ (m)"
        ) +
        chart(
          v.map((x) => x.err),
          "Horizontal error (m)",
          "#ffb869"
        ) +
        (a.deck
          ? chart(
              v.map((x) => x.deck!.heave),
              "Deck heave (m)"
            ) +
            chart(
              v.map((x) => x.deck!.roll),
              "Deck roll (deg)"
            )
          : "") +
        table(
          ["Phase", "Energy used (points)"],
          Object.entries(agent.byPhase).map(([k, v]) => [k, v.toFixed(2)])
        ) +
        '<p class="muted">Estimated time remaining uses mean drain since launch. Curves are simulated. Samples follow the recorder clock and omit disconnected intervals.</p>') +
    "</div>"
  );
}
