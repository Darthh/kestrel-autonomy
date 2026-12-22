import { callsign, clock, colors, distance } from "./geography.ts";
import { goalStatus, objectives } from "./commander.ts";
import { missions, sites, weather } from "./missions.ts";
import { summary } from "./recorder.ts";
import { esc, btn, metric, table, stats, fleetRows, eventButton, chart, elapsed } from "./views.ts";
import type { Bookmark, Plan } from "./missions.ts";
import type { CoverageStats, Frame, RecordedEvent, Recorder, Summary, Touchdown } from "./recorder.ts";
import type { Experiment } from "./studio.ts";

const percent = (x: number, n: number) => (n ? Math.round((100 * x) / n) + "%" : "—");
const laneStats = (f: Pick<Frame, "lanes">) =>
  f.lanes.map(([owner, done], j) => [
    j + 1,
    done >= 0 ? callsign(done) : owner < 0 ? "Unassigned" : callsign(owner),
    done >= 0 ? "Complete" : owner < 0 ? "Pending" : "Assigned",
  ]);
const eventList = (rec: Recorder, k: number, test: (e: RecordedEvent) => boolean) =>
  rec.events
    .slice(0, rec.frames[k].eventCount)
    .map((e, i) => (test(e) ? eventButton(e, i, false, true) : ""))
    .reverse()
    .join("");
const coverage = (c: CoverageStats) =>
  stats([
    ["Camera coverage", c.pct.toFixed(1) + "%"],
    ["Unobserved", c.total - c.seen + " cells"],
    ["Repeat visits", percent(c.overlap, c.total)],
    ["Older than 90 s", c.stale + " cells"],
    ["Priority area", percent(c.observed, c.priority)],
  ]);
export function workload(rec: Recorder, k: number, id: number, c: CoverageStats) {
  const f = rec.frames[k],
    lanes = f.lanes;
  const rows = f.reports.map((a, i) => [
    callsign(i),
    lanes.filter(([o, d]) => o === i && d < 0).length,
    lanes.filter(([, d]) => d === i).length,
    distance(rec.history[i][k].d),
  ]);
  return (
    '<section><div class="spread"><h2>Team workload</h2>' +
    btn("history", "History") +
    "</div><div>" +
    fleetRows(f, id, true) +
    "</div>" +
    table(["Aircraft", "Open", "Done", "Travel"], rows) +
    '<div class="strip">' +
    lanes
      .map(
        ([o, d], i) =>
          '<i title="Lane ' +
          (i + 1) +
          '" style="opacity:' +
          (d < 0 ? 0.4 : 1) +
          ";background:" +
          (colors[d >= 0 ? d : o] || "var(--edge)") +
          '"></i>'
      )
      .join("") +
    "</div>" +
    (lanes.length
      ? "<details><summary>Lane assignments</summary>" +
        table(["Lane", "Aircraft", "State"], laneStats(f)) +
        "</details>"
      : "") +
    stats([
      ["Est. time left", f.finished ? "Complete" : elapsed(Math.max(0, rec.scheduled - f.t))],
    ]) +
    "<h3>Observation footprint</h3>" +
    coverage(c) +
    btn("surface", "Download observed terrain") +
    "<h3>Work transfers</h3><div>" +
    (eventList(rec, k, (e) => e.kind === "handoff") || "<p>No transfers recorded.</p>") +
    "</div></section>"
  );
}
export function replayView(rec: Recorder, k: number, marks: Bookmark[], photos: unknown[]) {
  const f = rec.frames[k];
  return (
    '<section><div class="spread"><h2>Flight recorder</h2><small>' +
    clock(f.t) +
    " / " +
    clock(rec.frames.at(-1)!.t) +
    "</small></div>" +
    '<p class="muted">Scrub the map timeline to synchronize instruments, camera, alerts and coverage.</p>' +
    '<div class="row">' +
    btn("first", "Start") +
    btn("back", "−0.5 s") +
    btn("forward", "+0.5 s") +
    btn("latest", "Latest") +
    "</div>" +
    '<div class="row">' +
    btn("history", "Sensors") +
    btn("debug", "Behavior") +
    btn("log", "All events") +
    "</div>" +
    '<div class="spread"><h3>Bookmarks</h3>' +
    btn("annotate", "Add") +
    "</div>" +
    marks
      .map(
        (m) =>
          '<button class="event" data-time="' +
          m.t +
          '" data-agent="' +
          m.selected +
          '"><small>' +
          clock(m.t) +
          " · " +
          callsign(m.selected) +
          "</small><b>" +
          esc(m.label) +
          "</b></button>"
      )
      .join("") +
    btn("observations", "Review imagery (" + photos.length + ") and tracks") +
    '<div class="row">' +
    btn("export", "Recording") +
    btn("cfg", "Scenario") +
    btn("csv", "CSV") +
    "</div>" +
    "<h3>Key events</h3><div>" +
    eventList(rec, rec.frames.length - 1, (e) => e.level !== "Trace" && e.level !== "Info") +
    "</div></section>"
  );
}
function advice(s: Summary, c: CoverageStats, p: Plan) {
  const notes: string[] = [];
  if (!s.finished) notes.push("This is an interim report. Run to the end to score recovery.");
  if (s.total && s.done < s.total)
    notes.push(s.total - s.done + " lanes remain. Check the final assignments against early returns.");
  if (s.reassignments) {
    const handoff = s.events.find((e) => e.kind === "handoff");
    const loss = s.events.find((e) => ["agent_failed", "shot_down", "crashed"].includes(e.kind) && e.t <= handoff!.t);
    const timing = loss ? " The first transfer took " + (handoff!.t - loss.t).toFixed(1) + " s after the loss." : "";
    notes.push("The team reassigned " + s.reassignments + (s.reassignments === 1 ? " lane." : " lanes.") + timing);
  }
  if (c.pct < 95 && s.done === s.total && s.total)
    notes.push(
      "Lane completion left " +
        (100 - c.pct).toFixed(1) +
        "% of the area unobserved. Compare a smaller spacing with the same seed."
    );
  if (c.priority && c.observed < c.priority)
    notes.push(
      "The priority box has " +
        (c.priority - c.observed) +
        " unobserved cells. Inspect the unshaded strips on the map."
    );
  if (c.stale > c.total * 0.5)
    notes.push(
      "More than half the area was last observed over 90 seconds ago. Inspect the order of visits in replay."
    );
  if (s.agents.some((a) => a.minHeight < 0) && !p.grid)
    notes.push("The flat simulation passed below the mapped terrain. Repeat with map elevations enabled.");
  if (s.agents.some((a) => a.battery < 20))
    notes.push("Remaining energy fell below 20%. Review the phase breakdown in Flight history.");
  if (s.agents.some((a) => a.inside < 0.9))
    notes.push(
      "An aircraft spent more than 10% of its flight outside its displayed uncertainty bound. Inspect its navigation trace."
    );
  if (s.agents.some((a) => a.deck && !a.deck.onDeck))
    notes.push("The recorded touchdown missed the deck. Inspect the approach and deck motion.");
  return notes.length
    ? notes
    : ["No coaching flags at this frame. Compare repeat seeds to assess variability."];
}
// What the instructor's changes cost: this run against the same plan and seed flown without
// them (station.js runs that in the worker). The worker samples every 2 s or more.
function instructorCost(rec: Recorder, s: Summary) {
  const changes = s.events.filter((e) => e.kind === "instructor").length;
  if (!changes) return "";
  const b = rec.baseline?.key === JSON.stringify(rec.plan) ? rec.baseline : null;
  const line = !b
    ? btn("baseline", "Fly it without them")
    : b.running
      ? "<p>Flying the same plan and seed without them in the background…</p>"
      : b.error
        ? '<p class="danger">' + esc(b.error) + "</p>"
        : stats([
            ["Survey done, this run", s.surveyed === null ? "Not yet" : clock(s.surveyed)],
            ["Survey done, no changes", b.survey === null ? "Never" : clock(b.survey!)],
            [
              "Cost",
              s.surveyed === null || b.survey === null
                ? "—"
                : (s.surveyed >= b.survey! ? "+" : "−") + Math.abs(s.surveyed - b.survey!).toFixed(0) + " s",
            ],
          ]) + '<p class="muted">The no-change run is sampled every 2 s or more, so the cost is good to a couple of seconds.</p>';
  return "<h3>Cost of " + changes + " instructor change" + (changes > 1 ? "s" : "") + "</h3>" + line;
}
export function briefDebrief(rec: Recorder, k: number, c: CoverageStats) {
  const s = summary(rec, k),
    a = s.agents[0];
  return (
    '<section><div class="spread"><h2>Debrief</h2><small>' +
    (s.finished ? "Final" : "In progress") +
    "</small></div>" +
    '<div class="row">' +
    btn("report", "View report", true) +
    (s.finished ? "" : btn("finish", "Run to end")) +
    "</div>" +
    stats([
      ["Time", clock(s.time)],
      ["Recovered", s.completed + " / " + s.agents.length],
      ["Transfers", s.reassignments],
      ["Alerts", s.warnings.length],
    ]) +
    (rec.plan.intent ? stats([[objectives[rec.plan.intent.goal], goalStatus(rec.plan, c, rec.frames[k], s)]]) : "") +
    coverage(c) +
    (a.deck ? touchdown(a.deck) : "") +
    instructorCost(rec, s) +
    "<h3>Instructor notes</h3>" +
    advice(s, c, rec.plan)
      .map((t) => "<p>" + t + "</p>")
      .join("") +
    '<div class="row">' +
    btn("observations", "Review imagery") +
    btn("csv", "CSV") +
    btn("surface", "Terrain") +
    "</div></section>"
  );
}
function touchdown(d: Touchdown) {
  return (
    "<h3>Deck recovery</h3>" +
    stats([
      ["Touchdown", clock(d.t)],
      ["On deck", d.onDeck ? "Yes" : "No"],
      ["Offset", d.offset.toFixed(2) + " m"],
      ["Relative speed", d.speed.toFixed(2) + " m/s"],
      ["Tilt", d.tilt.toFixed(1) + "°"],
    ])
  );
}
export function reportView(
  rec: Recorder,
  k: number,
  c: CoverageStats,
  marks: Bookmark[],
  decisions: Iterable<[name: string, choice: string]>,
  photos: { t: number }[],
  ack: Set<string>,
  experiment?: Experiment
) {
  const s = summary(rec, k),
    p = rec.plan,
    f = rec.frames[k];
  const rows = s.agents.map((a) => [
    callsign(a.id),
    a.airframe,
    esc(a.status),
    distance(a.distance),
    a.battery.toFixed(1) + "%",
    a.rmse.toFixed(2) + " m",
    a.peak.toFixed(2) + " m",
    percent(a.inside, 1),
    percent(a.availability, 1),
  ]);
  const important = s.events.filter(
    (e) => e.level === "Critical" || e.level === "Warning" || e.level === "Advisory"
  );
  return (
    '<article class="report stack"><div class="row no-print">' +
    btn("print", "Print or save PDF", true) +
    btn("csv", "Telemetry CSV") +
    btn("export", "Recording") +
    "</div>" +
    "<small>KESTREL DEBRIEF · SIMULATION · " +
    (s.finished ? "FINAL" : "INTERIM") +
    " · " +
    esc(window.KESTREL_BUILD) +
    "</small>" +
    "<h1>" +
    (p.intent ? objectives[p.intent.goal] : missions[p.id].title) +
    "</h1><p>" +
    sites[p.site] +
    " · Seed " +
    p.seed +
    " · " +
    weather[p.weather][0] +
    " · " +
    p.filter.toUpperCase() +
    " · " +
    (p.grid ? "Terrain grid" : missions[p.id].ship ? "Moving deck" : "Flat physics") +
    "</p><p>" +
    esc(p.note) +
    "</p>" +
    '<div class="four">' +
    metric("Elapsed", clock(s.time)) +
    metric("Lanes", s.total ? s.done + " / " + s.total : "Skill") +
    metric("Recovered", s.completed + " / " + p.count) +
    metric("Transfers", s.reassignments) +
    "</div>" +
    table(
      ["Aircraft", "Model", "Outcome", "Travel", "Energy left", "RMSE", "Peak error", "Inside 3σ", "Linked"],
      rows
    ) +
    stats([
      ["Alerts acknowledged", s.events.filter((e) => ack.has(e.key)).length],
      ["Instructor changes", s.events.filter((e) => e.kind === "instructor").length],
      ["Scheduled / elapsed", clock(rec.scheduled) + " / " + clock(s.time)],
    ]) +
    (experiment
      ? "<p>Latest Studio comparison · " +
        esc(experiment.title) +
        " · " +
        experiment.series.filter(([a, b]) => a.complete && !b.complete).length +
        " new incomplete runs in " +
        experiment.series.length +
        " pairs.</p>"
      : "") +
    "<h3>Survey quality</h3>" +
    coverage(c) +
    '<p class="muted">Coverage counts 32 × 24 sample cells inside the estimated camera footprint. Position errors use simulation truth. Energy uses illustrative model curves.</p>' +
    (s.agents[0].deck
      ? touchdown(s.agents[0].deck) +
        chart(
          rec.frames.slice(0, k + 1).map((f) => f.agents[0].deck!.heave),
          "Deck heave (m)"
        )
      : "") +
    "<h3>Instructor notes</h3><ul>" +
    advice(s, c, p)
      .map((t) => "<li>" + t + "</li>")
      .join("") +
    "</ul>" +
    "<h3>Decisions and exceptions</h3>" +
    (important.length
      ? table(
          ["Time", "Aircraft", "Decision", "Context"],
          important.slice(0, 30).map((e) => [clock(e.t), e.who, esc(e.title), esc(e.why)])
        )
      : "<p>No warnings or transfers.</p>") +
    (important.length > 30 ? "<p>First 30 events shown. The recording contains the full log.</p>" : "") +
    "<h3>Observation review</h3><p>" +
    f.reports.reduce((t, a) => t + (a.observations?.length || 0), 0) +
    " simulated tracks · " +
    photos.filter((o) => o.t <= s.time).length +
    " captures</p>" +
    [...decisions].map(([name, v]) => "<p>" + esc(name) + " · " + esc(v) + "</p>").join("") +
    marks
      .filter((m) => m.t <= f.t)
      .map((m) => "<p>" + clock(m.t) + " · " + esc(m.label) + "</p>")
      .join("") +
    "</article>"
  );
}
