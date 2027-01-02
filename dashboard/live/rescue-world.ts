// The people a rescue has found, as the station's shared picture or one aircraft's own. The engine keeps it: src/pages/rescue_picture.cpp.
import type { Cov, Frame, Observation, Recorder } from "./recorder.ts";

/** A detector's report, carried forward to the display time. */
export interface Source extends Observation {
  /** "<aircraft>/<sensor>". */
  channel: string;
  agent: number;
  received: number;
  age: number;
  score: number;
}
export interface RescueTrack {
  id: number;
  n: number;
  e: number;
  cov: Cov;
  last: number;
  age: number;
  score: number;
  sources: Source[];
  history: { t: number; n: number; e: number }[];
}

export function ellipse([a, b, c]: Cov) {
  const r = Math.hypot(a - c, 2 * b);
  return {
    major: 2 * Math.sqrt((a + c + r) / 2),
    minor: 2 * Math.sqrt(Math.max(0, (a + c - r) / 2)),
    angle: 0.5 * Math.atan2(2 * b, a - c), // radians east of north
  };
}

/** What the engine's picture for a perspective holds: the frames of a recording up to one, and its tracks at that one. */
interface View {
  engine: KestrelModule;
  rec: Recorder;
  frame: number;
  tracks: RescueTrack[];
}
const views = new Map<number, View>();

function add(engine: KestrelModule, local: number, { t, reports, agents }: Frame) {
  const send = (a: Frame["agents"][number], agent: number) => {
    for (const o of a.observations || [])
      engine.ccall("kl_rescue_add", null, Array(14).fill("number"), [local, agent, Number(o.sensor === "thermal"), o.id, o.n, o.e, ...o.cov, o.hits, o.time, o.last, o.at, t]);
  };
  // One aircraft's view is for engineering only. Never mix its untransmitted data into the station's.
  if (local < 0) reports.forEach((a, i) => !a.lost && a.seen !== null && send(a, i));
  else if (agents[local].alive) send(agents[local], local);
  engine.ccall("kl_rescue_settle", null, ["number", "number"], [local, t]);
}

/** The tracks at frame `k` as the station has them, or as one aircraft does. */
export function rescueTracks(engine: KestrelModule, rec: Recorder, k: number, local = -1): RescueTrack[] {
  const { rescue_drift: drift, rescue_spread: spread = 0 } = rec.layers;
  if (!drift) return [];
  let view = views.get(local);
  if (view?.engine === engine && view.rec === rec && view.frame === k) return view.tracks;
  // Going back starts again from the reports up to then, so that a later reconnection never shows early.
  if (view?.engine !== engine || view.rec !== rec || k < view.frame) {
    engine.ccall("kl_rescue_new", null, Array(4).fill("number"), [local, ...drift, spread]);
    views.set(local, (view = { engine, rec, frame: -1, tracks: [] }));
  }
  while (view.frame < k) add(engine, local, rec.frames[++view.frame]);
  return (view.tracks = JSON.parse(engine.ccall("kl_rescue_tracks", "string", ["number", "number"], [local, rec.frames[k].t])));
}
