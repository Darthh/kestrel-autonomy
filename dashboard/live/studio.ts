import { esc, btn, table, stats, choose } from "./views.ts";
import { clock, colors } from "./geography.ts";
import { missions } from "./missions.ts";
import type { Cell } from "./views.ts";
import type { Plan } from "./missions.ts";
import type { Touchdown } from "./recorder.ts";
/** One aircraft in a trace sample: estimated north and east, alive, and the active behavior leaf. */
export type TracePoint = [n: number, e: number, alive: number, phase: string];
/** A trace sample: the time, then a point per aircraft. */
export type TraceRow = [t: number, ...agents: TracePoint[]];
/** One trial of a plan, as worker.ts reports it. */
export interface Trial {
  t: number;
  complete: boolean;
  returned: number;
  survey: number | null;
  alerts: number;
  outcomes: string[];
  touchdown?: Touchdown;
  rmse: number;
  energy: number;
  /** The sampled tracks, for the first seed only. */
  trace?: TraceRow[];
}
/** The baseline and the comparison flown from the same seed. */
export type Pair = [a: Trial, b: Trial];
/** A finished Studio experiment: what results() shows and the station saves. */
export interface Experiment {
  key: string;
  plan: Plan;
  candidate: Plan;
  build: typeof KESTREL_BUILD;
  title: string;
  series: Pair[];
}
/** What worker.ts posts back. */
interface WorkerReply {
  error?: string;
  series?: Pair[];
  progress?: number;
}
/** A row of validation.json. */
interface ValidationRow {
  sequence: string;
  mode: string;
  rmse_h: number;
  max_h: number;
  nees_inside: number;
  imu_noise_scale: number;
  velocity: string;
}
const alternatives = (p: Plan): Record<string, string> => ({
  ...(p.count >= 2 ? { loss: p.loss ? "Disable scheduled failure" : "Fail KST-02 at 55 s" } : {}),
  filter: p.filter === "eskf" ? "Iterated ESKF" : "Standard ESKF",
  load: p.loaded ? "Remove payload" : "Add 20% payload",
  weather: p.weather === "fog" ? "Clear weather" : "Fog",
  ...(missions[p.id].ship
    ? { sea: p.sea >= 4 ? "Sea state 1" : "Sea state 5" }
    : { grid: p.grid ? "Flat surface" : "Elevation grid" }),
  ...(p.skill === "survey" ? { spacing: "Reduce spacing by 20%" } : {}),
});
export function studio(p: Plan, active: boolean | undefined, history: Experiment[]) {
  const past = history.filter((h) => h.key === JSON.stringify(p));
  const variants = alternatives(p);
  if (past.length) variants.build = "Compare last baseline (" + past[0].build + ")";
  return (
    '<section><div class="spread"><h2>Kestrel Studio</h2><small>' +
    esc(window.KESTREL_BUILD) +
    "</small></div>" +
    '<p class="muted">Test the active plan from seed ' +
    p.seed +
    ". Each trial starts fresh without instructor input.</p>" +
    (active
      ? '<p id="batchStatus">Simulating in a background worker…</p>' + btn("stop", "Cancel batch")
      : choose("difference", "Compare baseline with", variants, Object.keys(variants)[0]) +
        choose(
          "trials",
          "Matched seeds",
          Object.fromEntries([1, 5, 20, 100, 500, 1000].map((n) => [n, n + " pairs"])),
          1
        ) +
        btn("run", "Run comparison", true)) +
    (history.length
      ? "<h3>Recent comparisons</h3>" +
        history
          .map(
            (o, i) =>
              '<button class="event" data-result="' +
              i +
              '"><small>' +
              esc(o.build) +
              " · " +
              o.series.length +
              " pairs</small><b>" +
              esc(o.title) +
              "</b></button>"
          )
          .join("")
      : "") +
    '<h3>Real-world validation</h3><p>Compare recorded and simulated IMU drift across flights. Inspect the tunnel replay and sensor readings.</p>' +
    '<a href="validation.html" target="_blank" rel="noopener">Open flight benchmarks ↗</a>' +
    "<h3>Capability library</h3><small>SIMULATION API / V1</small>" +
    "<p><b>Lane survey</b> redistributes open work across the fleet.</p><p><b>Orbit</b> circles an inspection point for a set time.</p><p><b>Expanding square</b> covers successive legs around a rescue location.</p>" +
    btn("plugin", "Configure in Plan") +
    "<h3>Engineering</h3>" +
    btn("validation", "EuRoC aided replays") +
    '<div class="row"><a href="#monte-carlo">Monte Carlo</a><a href="lab.html">Simulation lab</a><a href="https://github.com/Darthh/kestrel-autonomy/blob/main/docs/COMMAND.md">SDK guide</a></div></section>'
  );
}
export function experiment(
  plan: Plan,
  n: number,
  diff: string,
  makeConfig: (p: Plan) => string,
  progress: (message: string) => void,
  finish: (err: Error | null, data?: Experiment | null) => void
) {
  if (!Number.isInteger(n) || n < 1 || n > 1000 || plan.seed + n > 1e6)
    throw Error("Choose 1–1000 seeds with a final seed below one million.");
  const key = JSON.stringify(plan);
  const base =
    diff === "build"
      ? (JSON.parse(localStorage.getItem("kestrel-command.experiments") || "[]") as Experiment[]).find((h) => h.key === key)
      : null;
  if (diff === "build" && (!base || base.series.length < n))
    throw Error("Use a saved baseline with at least as many seeds for this plan.");
  const changes: Record<string, Partial<Plan>> = {
    loss: { loss: plan.loss ? 0 : 55 },
    load: { loaded: !plan.loaded },
    filter: { filter: plan.filter === "eskf" ? "ieskf" : "eskf" },
    grid: { grid: !plan.grid },
    sea: { sea: plan.sea >= 4 ? 1 : 5 },
    weather: { weather: plan.weather === "fog" ? "clear" : "fog" },
    spacing: { spacing: Math.max(20, Math.round(plan.spacing * 0.8)) },
    build: {},
  };
  const candidate = { ...plan, ...changes[diff] };
  const configs = [makeConfig(plan), makeConfig(candidate)];
  const label = base ? base.build + " vs " + window.KESTREL_BUILD : alternatives(plan)[diff];
  // One worker per core, less one for the page. Each holds an engine of its own, so eight at most.
  const stride = Math.min(n, 8, Math.max(1, (navigator.hardwareConcurrency || 2) - 1));
  const workers = Array.from({ length: stride }, () => new Worker("./worker.js"));
  const series: Pair[] = [];
  let flown = 0,
    working = stride;
  function stop(err: Error | null, data?: Experiment | null) {
    if (!workers.length) return; // another worker has ended it already
    for (const worker of workers.splice(0)) worker.terminate();
    finish(err, data);
  }
  // A saved build comparison holds that build's unchanged plan on the right.
  const side = JSON.stringify(base?.candidate) === key ? 1 : 0;
  const previous = base?.series.slice(0, n).map((pair) => pair[side]);
  for (const [first, worker] of [...workers].entries()) {
    worker.onmessage = ({ data }: MessageEvent<WorkerReply>) => {
      if (data.error) stop(Error(data.error));
      else if (data.series) {
        data.series.forEach((pair, i) => (series[first + i * stride] = pair));
        if (--working) return;
        stop(null, {
          key,
          plan,
          candidate,
          build: window.KESTREL_BUILD,
          title: missions[plan.id].title + " · " + label,
          series,
        });
      } else progress("Completed " + ++flown + " / " + n + " pairs");
    };
    worker.onerror = (e) => stop(Error(e.message || "The experiment worker could not start."));
    worker.postMessage({ configs, seed: plan.seed, n, previous, first, stride });
  }
  return { active: true, cancel: () => stop(null, null) };
}
const mean = (a: number[]) => a.reduce((s, x) => s + x, 0) / a.length;
const median = (a: number[]) => {
  const b = a.slice().sort((x, y) => x - y);
  return (b[Math.floor((b.length - 1) / 2)] + b[Math.floor(b.length / 2)]) / 2;
};
const gap = ([a, b]: TraceRow[]) =>
  a.length !== b.length ||
  (a.slice(1) as TracePoint[]).some(([n, e, on, phase], i) => {
    const [y, x, alive, action] = b[i + 1] as TracePoint;
    return on !== alive || action !== phase || Math.hypot(y - n, x - e) > 1;
  });
const traces = (data: Pick<Experiment, "series">) => data.series[0].map((s) => s.trace!);
function sampleAt(rows: TraceRow[], t: number): TraceRow {
  const i = rows.findIndex((r) => r[0] >= t);
  if (i < 0) return rows.at(-1)!;
  const b = rows[i];
  if (!i || b[0] === t) return b;
  const a = rows[i - 1], u = (t - a[0]) / (b[0] - a[0]);
  // Only positions interpolate. State changes take effect at their recorded time.
  return [t, ...(a.slice(1) as TracePoint[]).map(([n, e, alive, phase], j): TracePoint => {
    const [y, x] = b[j + 1] as TracePoint;
    return [n + u * (y - n), e + u * (x - e), alive, phase];
  })];
}
export function divergence(data: Pick<Experiment, "series">) {
  const paths = traces(data);
  const times = new Set(paths.flat().map((row) => row[0]));
  for (const t of [...times].sort((a, b) => a - b)) {
    if (gap(paths.map((path) => sampleAt(path, t)))) return t;
  }
  return null;
}
export function results(data: Experiment) {
  const n = data.series.length;
  const cohorts = [0, 1].map((i) => data.series.map((r) => r[i]));
  const line = (name: string, fn: (cohort: Trial[]) => Cell): Cell[] => [name, ...cohorts.map(fn)];
  const delta = data.series.map(([a, b]) => b.t - a.t);
  const worse = data.series.filter(([a, b]) => a.complete && !b.complete).length;
  const rows = [
    line("Survey or skill completed", (a) => a.filter((x) => x.complete).length + " / " + n),
    line("Median run", (a) => median(a.map((x) => x.t)).toFixed(1) + " s"),
    line("Mean aircraft recovered", (a) => mean(a.map((x) => x.returned)).toFixed(2)),
    line("Mean horizontal RMSE", (a) => mean(a.map((x) => x.rmse)).toFixed(2) + " m"),
    line("Mean energy used", (a) => mean(a.map((x) => x.energy)).toFixed(1) + "%"),
    line("Failures and early returns", (a) => a.reduce((s, x) => s + x.alerts, 0)),
    ...(data.plan.sea || missions[data.plan.id].ship
      ? [line("On-deck recoveries", (a) => a.filter((x) => x.touchdown?.onDeck).length + " / " + n)]
      : []),
  ];
  return (
    '<div class="stack"><h2>' +
    esc(data.title) +
    "</h2><p>Seeds " +
    data.plan.seed +
    " through " +
    (data.plan.seed + n - 1) +
    "</p>" +
    table(["Metric", "A · baseline", "B · comparison"], rows) +
    stats([
      ["Median paired difference, B − A", median(delta).toFixed(1) + " s"],
      ["New incomplete runs", worse],
      ["Time difference range", Math.min(...delta).toFixed(1) + " to " + Math.max(...delta).toFixed(1) + " s"],
    ]) +
    "<details><summary>Results by seed and failure type</summary>" +
    table(
      ["Seed", "A time", "B time", "Change", "A outcomes", "B outcomes"],
      data.series.map(([a, b], i) => [
        data.plan.seed + i,
        clock(a.t),
        clock(b.t),
        (b.t - a.t).toFixed(1) + " s",
        esc(a.outcomes?.join(", ") || "—"),
        esc(b.outcomes?.join(", ") || "—"),
      ])
    ) +
    "</details>" +
    '<p class="muted">Completion counts all lanes or a recovered skill flight. In-flight error sampling intervals (A / B) are ' +
    traces(data).map((path) => path[1] ? path[1][0] + " s" : "—").join(" / ") +
    ". Shorter runs can include early failure.</p>" +
    '<div class="row">' +
    btn("compare", "Compare first seed", true) +
    btn("download", "Export results") +
    "</div></div>"
  );
}

export function compare(data: Experiment) {
  const paths = traces(data),
    first = divergence(data),
    duration = Math.max(...paths.map((x) => x.at(-1)![0]));
  const all = paths.flatMap((a) => a.flatMap((row) => row.slice(1) as TracePoint[]));
  const north = all.map((x) => x[0]),
    east = all.map((x) => x[1]);
  const n = Math.max(...north),
    s = Math.min(...north),
    w = Math.min(...east),
    e = Math.max(...east);
  const scale = 284 / Math.max(1, n - s, e - w);
  const xy = ([y, x]: TracePoint) => [165 + (x - (e + w) / 2) * scale, 165 - (y - (n + s) / 2) * scale];
  const at = (t: number) =>
    paths
      .map((samples, i) => {
        const last = sampleAt(samples, t);
        const rows = [...samples.filter((row) => row[0] < last[0]), last];
        return (
          "<div><small>" +
          (i ? "B · Comparison" : "A · Baseline") +
          " · " +
          clock(last[0]) +
          "</small>" +
          '<svg class="chart" viewBox="0 0 330 330" aria-label="North-up track map">' +
          (last.slice(1) as TracePoint[])
            .map((a, j) => {
              const [x, y] = xy(a);
              return (
                '<polyline fill="none" stroke="' +
                colors[j % colors.length] +
                '" points="' +
                rows
                  .filter((r) => (r[j + 1] as TracePoint)[2])
                  .map((r) => xy(r[j + 1] as TracePoint).join(","))
                  .join(" ") +
                '"/>' +
                '<circle cx="' +
                x +
                '" cy="' +
                y +
                '" r="4" fill="' +
                (a[2] ? colors[j % colors.length] : "#ff7373") +
                '"/>'
              );
            })
            .join("") +
          "</svg><small>" +
          (last.slice(1) as TracePoint[])
            .map((a) => (a[2] ? esc(a[3]) : "Failed"))
            .join(" / ") +
          "</small></div>"
        );
      })
      .join("");
  queueMicrotask(() => {
    const slider = document.getElementById("compareTime") as HTMLInputElement;
    slider.oninput = () => (document.getElementById("pair")!.innerHTML = at(+slider.value));
    (slider.oninput as () => void)();
  });
  return (
    '<div class="stack"><h2>' +
    esc(data.title) +
    "</h2><p>First sampled difference · " +
    (first === null ? "None" : clock(first)) +
    "</p>" +
    '<div class="pair" id="pair"></div><input id="compareTime" aria-label="Comparison time" type="range" min="0" max="' +
    duration +
    '" step=".1" value="' +
    (first ?? duration) +
    '">' +
    '<p class="muted">North is up. Both views share a clock and scale. Positions are interpolated between samples. Differences include a changed behavior, loss of an aircraft or more than one metre between position estimates. Sampling limits timing precision.</p></div>'
  );
}
export async function validation() {
  const r = await fetch("validation.json");
  if (!r.ok) throw Error("Generate the recorded flight evaluation with kestrel_tools.validation.");
  const { rows, reference, seeds } = (await r.json()) as { rows: ValidationRow[]; reference: string; seeds: number };
  const displays = rows.filter((a) => a.imu_noise_scale === 8 && a.velocity === "synthetic");
  return (
    '<div class="stack"><h2>EuRoC · Two Vicon rooms</h2>' +
    '<a href="validation.html" target="_blank" rel="noopener">View IMU-only benchmarks and held-out flights ↗</a>' +
    "<p>Recorded inertial measurements and reference trajectories. Aided runs use simulated observations. The denied interval removes position aiding. Each log repeats across " +
    seeds +
    " noise seeds.</p>" +
    table(
      ["Recording", "Mode", "RMSE", "Peak", "NEES in band"],
      displays.map((a) => [
        esc(a.sequence),
        esc(a.mode),
        a.rmse_h.toFixed(2) + " m",
        a.max_h.toFixed(2) + " m",
        Math.round(100 * a.nees_inside) + "%",
      ])
    ) +
    '<p class="muted">The noise multiplier of 8 was kept fixed from ' +
    esc(reference) +
    ". A low fraction of normalized errors inside the expected band indicates poor calibration. Inertial-only drift illustrates a failure case.</p>" +
    "<p>Position aiding stops after 15 seconds in denied and inertial runs. Velocity aiding also stops in inertial runs. The second room shows substantially worse calibration under denied conditions.</p>" +
    '<a href="validation.json" download>Download all results and timings</a><a href="https://doi.org/10.3929/ethz-b-000690084">ETH Zürich dataset</a></div>'
  );
}
