import { callsign, clock } from "./geography.ts";
import { btn, choose, metric, stats, table } from "./views.ts";
import { ellipse } from "./rescue-world.ts";
import type { Frame } from "./recorder.ts";
import type { RescueTrack } from "./rescue-world.ts";

/** A drawn rescue marker and its label, for picking by click. */
export interface RescueHit {
  id: number;
  x: number;
  y: number;
  left: number;
  top: number;
  /** Zero when the label was left out. */
  w: number;
}
/** What the overlay uses of the SurveyMap (kept free of Leaflet's types for the Node tests). */
interface Canvas {
  ctx: CanvasRenderingContext2D;
  flags: Record<string, boolean>;
  w: number;
  h: number;
  hits: { left: number; top: number; w: number }[];
  position(n: number, e: number): [number, number];
  path(points: number[][], close?: boolean): void;
  tag(text: string, x: number, y: number, color: string): number;
}
type Place = { n: number; e: number };
type Aged = { age: number };

const label = (id: number) => "R" + String(id).padStart(2, "0");
const score = (s: number) => Math.min(99, Math.round(s * 100)) + "%";
const location = (s: Place) => s.n.toFixed(1) + " / " + s.e.toFixed(1);
const status = (s: Aged) => s.age > 90 ? "Stale" : s.age > 15 ? "Aging" : "Fresh";
const color = (s: Aged) => s.age > 90 ? "#ffbf71" : s.age > 15 ? "#bdd7ff" : "#76ffe6";

function outline(track: RescueTrack): [number, number][] {
  const { major, minor, angle } = ellipse(track.cov);
  const c = Math.cos(angle), s = Math.sin(angle);
  return Array.from({ length: 40 }, (_, i) => {
    const u = major * Math.cos(Math.PI * i / 20), v = minor * Math.sin(Math.PI * i / 20);
    return [track.n + u * c - v * s, track.e + u * s + v * c];
  });
}

// Use the same world-space projection as the terrain and aircraft in both map modes.
export function drawRescue(map: Canvas, tracks: RescueTrack[]) {
  const ctx = map.ctx, hits: RescueHit[] = [];
  ctx.save();
  for (const track of tracks) {
    const [x, y] = map.position(track.n, track.e);
    const ink = color(track);
    ctx.strokeStyle = ink;
    ctx.lineWidth = 1.5;
    if (map.flags.tracks) {
      map.path(track.history.map((s) => [s.n, s.e]));
      ctx.stroke();
      const end = track.history.at(-1)!;
      map.path([[end.n, end.e], [track.n, track.e]]);
      ctx.setLineDash([4, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (map.flags.confidence) {
      map.path(outline(track), true);
      ctx.fillStyle = ink + "33";
      ctx.fill();
      ctx.stroke();
    }
    if (x < 0 || y < 0 || x > map.w || y > map.h) continue;
    ctx.beginPath();
    ctx.arc(x, y, 6, 0, 2 * Math.PI);
    ctx.fillStyle = "#121d20";
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = ink;
    ctx.fillRect(x - 3, y - 1, 6, 2);
    ctx.fillRect(x - 1, y - 3, 2, 6);
    // Hide labels that would cover another track's data block. The marker remains selectable.
    const left = x + 70 < map.w ? x + 9 : x - 69;
    const top = y - 9;
    const overlap = [...map.hits, ...hits].some(
      (h) => h.left < left + 60 && h.left + h.w > left && Math.abs(h.top - top) < 19
    );
    const w = overlap ? 0 : map.tag(label(track.id) + " " + score(track.score), left, top, ink);
    hits.push({ id: track.id, x, y, left, top, w });
  }
  ctx.restore();
  return hits;
}

// Local north-up inset, centred on the fused estimate. Solid trace = updates,
// dashed segment = extrapolation since the last received update.
function historyPlot(track: RescueTrack) {
  const { major } = ellipse(track.cov);
  const span = Math.max(2, major, ...[...track.history, ...track.sources].map(
    (s) => Math.hypot(s.n - track.n, s.e - track.e)
  ));
  const point = (n: number, e: number) => (164 + (e - track.e) * 78 / span).toFixed(1) + "," +
    (102 - (n - track.n) * 78 / span).toFixed(1);
  const path = track.history.map((s) => point(s.n, s.e));
  return '<svg class="chart" viewBox="0 0 328 204" role="img" aria-label="North-up estimate history with two-sigma ellipse and sensor reports">' +
    '<path d="M0 102H328 M164 0V204" stroke="var(--edge)"/>' +
    '<polygon stroke="var(--air)" fill="var(--air)" fill-opacity=".1" points="' +
    outline(track).map(([n, e]) => point(n, e)).join(" ") + '"/>' +
    '<polyline stroke="var(--muted)" stroke-width="1.5" fill="none" points="' + path.join(" ") + '"/>' +
    '<polyline stroke="var(--muted)" stroke-dasharray="4 3" points="' + path.at(-1) + ' 164,102"/>' +
    track.sources.map((s) => '<circle transform="translate(' + point(s.n, s.e) +
      ')" r="4" fill="none" stroke="var(--ink)"/>').join("") +
    '<circle cx="164" cy="102" r="2.8" fill="var(--air)"/>' +
    '<text x="171" y="14">N</text><text x="9" y="192">Radius ' + span.toFixed(1) + ' m</text></svg>';
}

export function worldPanel(frame: Pick<Frame, "t" | "reports">, tracks: RescueTrack[], local: number, id?: number) {
  const options: Record<string, string> = { shared: "Shared · received reports" };
  frame.reports.forEach((a, i) => {
    options["local" + i] = callsign(i) + " · onboard" + (a.lost ? " / offline" : "");
  });
  const choice = local < 0 ? "shared" : "local" + local;
  const current = tracks.find((track) => track.id === id) || tracks[0];
  const channels = tracks.reduce((sum, s) => sum + s.sources.length, 0);
  const lost = frame.reports.flatMap((a, i) => a.lost ? [callsign(i)] : []);
  const labels = Object.fromEntries(tracks.map((t) => [
    t.id, label(t.id) + " · " + status(t) + " · " + t.sources.length + (t.sources.length === 1 ? " source" : " sources")
  ]));
  const notice = local >= 0
    ? "Engineering view of local detections, including unsent reports. Track IDs belong to this aircraft."
    : lost.length ? "Offline " + lost.join(", ") + ". Their last known reports age until contact returns."
      : "The station combines optical and thermal detections from connected aircraft.";
  const top = '<div class="stack"><div class="triple">' +
    metric("Simulation time", clock(frame.t)) + metric("Rescue tracks", tracks.length) +
    metric("Sensor tracks", channels) + '</div><div class="pair">' +
    choose("rescueView", "Perspective", options, choice) +
    (current ? choose("rescueTrack", "Inspect track", labels, current.id) : "") +
    '</div><p class="muted">' + notice + '</p>';
  if (!current) return top + '<p>No confirmed detections at this time. Advance the exercise to gather observations.</p></div>';
  const axes = ellipse(current.cov);
  return top + '<div class="pair mobile"><div>' + historyPlot(current) +
    '<p class="muted">Rings mark sensor estimates. The shaded area shows 2σ uncertainty. Dashes show predicted drift.</p></div>' +
    stats([
      ["Rescue candidate", label(current.id) + " · " + status(current)],
      ["Confidence", score(current.score)],
      ["Last detection", current.age.toFixed(1) + " s ago"],
      ["North / east (m)", location(current)],
      ["2σ radii", axes.major.toFixed(1) + " × " + axes.minor.toFixed(1) + " m"],
    ]) +
    '</div><h3>Contributing sensors</h3>' +
    table(["Aircraft", "Detector", "Hits", "Last hit", local < 0 ? "Received" : "Sampled", "Score", "North / east (m)"],
      current.sources.map((s) => [
        callsign(s.agent), s.sensor + " #" + s.id, s.hits, clock(s.last), clock(s.received), score(s.score), location(s),
      ])) +
    '<p class="muted">Confidence uses the strongest detector score. It increases with repeated hits and halves every 90 seconds without a detection. This illustrative score has no probability calibration.</p>' +
    '<div class="row">' + btn("rescueExport", "Export tracks") + btn("observations", "Review imagery") +
    '</div></div>';
}
