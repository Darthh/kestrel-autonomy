import type { Cov, Frame, Observation, Recorder } from "./recorder.ts";

/** A detector's latest report of one of its tracks. */
interface Report extends Observation {
  /** "<aircraft>/<sensor>". */
  channel: string;
  agent: number;
  received: number;
}
/** A report carried forward to the display time. */
export interface Source extends Report {
  age: number;
  score: number;
}
interface Track {
  id: number;
  sources: Map<string, Report>;
  history: { t: number; n: number; e: number }[];
  changed?: boolean;
}
interface Fused {
  id: number;
  n: number;
  e: number;
  cov: Cov;
  last: number;
  age: number;
  score: number;
  sources: Source[];
}
export interface RescueTrack extends Fused {
  history: Track["history"];
}
type Drift = [n: number, e: number];
type Picture = Pick<Frame, "t" | "reports" | "agents">;

// Rescue track fusion uses geolocated detector reports only. A source is a cumulative
// local track, so replacing it is important: counting every replay frame as new evidence
// would drive uncertainty to zero. Symmetric matrices are stored as [NN, NE, EE].
/** How the people move between looks: with the current, and at random on foot (m²/s). */
interface Motion {
  drift: Drift;
  spread: number;
}
function inverse([a, b, c]: Cov): Cov {
  const det = a * c - b * b;
  return [c / det, -b / det, a / det];
}
function multiply([a, b, c]: Cov, [n, e]: Drift): Drift {
  return [a * n + b * e, b * n + c * e];
}

export function ellipse([a, b, c]: Cov) {
  const r = Math.hypot(a - c, 2 * b);
  return {
    major: 2 * Math.sqrt((a + c + r) / 2),
    minor: 2 * Math.sqrt(Math.max(0, (a + c - r) / 2)),
    angle: 0.5 * Math.atan2(2 * b, a - c), // radians east of north
  };
}

function project(source: Report, t: number, { drift, spread }: Motion): Source {
  // The engine already moved the position to the report time, including during
  // link loss. Advance only the remaining interval, preserving the original hit time.
  const dt = Math.max(0, t - source.at);
  const age = Math.max(0, t - source.last);
  const [a, b, c] = source.cov;
  return {
    ...source,
    n: source.n + dt * drift[0],
    e: source.e + dt * drift[1],
    cov: [a + (0.05 + spread) * dt, b, c + (0.05 + spread) * dt],
    age,
    score: (1 - Math.exp(-source.hits / 4)) * 2 ** (-age / 90),
  };
}

// Average information matrices rather than add them: optical and thermal channels
// share pose errors. This keeps two identical reports at their original covariance.
function estimate(track: Track, t: number, motion: Motion): Fused {
  const sources = [...track.sources.values()].map((s) => project(s, t, motion));
  const info: Cov = [0, 0, 0], rhs: Drift = [0, 0];
  let last = -Infinity, score = 0;
  for (const source of sources) {
    const W = inverse(source.cov);
    const z = multiply(W, [source.n, source.e]);
    for (let j = 0; j < 3; j++) info[j] += W[j] / sources.length;
    for (let j = 0; j < 2; j++) rhs[j] += z[j] / sources.length;
    last = Math.max(last, source.last);
    score = Math.max(score, source.score);
  }
  const cov = inverse(info);
  const [n, e] = multiply(cov, rhs);
  return { id: track.id, n, e, cov, last, age: Math.max(0, t - last), score, sources };
}

function associate(tracks: Track[], source: Report, t: number, motion: Motion) {
  let best: Track | undefined, closest = 9.21; // 99% chi-square, two horizontal dimensions
  const sample = project(source, t, motion);
  for (const track of tracks) {
    // A detector can distinguish neighbours even if another sensor cannot.
    if (track.sources.has(source.channel)) continue;
    const prior = estimate(track, t, motion);
    const d: Drift = [sample.n - prior.n, sample.e - prior.e];
    const S = prior.cov.map((v, i) => v + sample.cov[i]) as Cov;
    // As the engine's tracker does (perception.cpp): someone who walks could be nearly anywhere after a
    // while, so two sightings must also be likelier one person than two, at one person to a hectare.
    const alike = motion.spread ? -2 * Math.log(2 * Math.PI * Math.sqrt(S[0] * S[2] - S[1] ** 2) * 1e-4) : Infinity;
    const W = inverse(S);
    const r = multiply(W, d);
    const cost = r[0] * d[0] + r[1] * d[1];
    if (cost < Math.min(closest, alike)) {
      best = track;
      closest = cost;
    }
  }
  return best;
}

class RescueWorld {
  declare rec: Recorder;
  /** The aircraft whose own picture this is, or -1 for the station's. */
  declare local: number;
  declare motion: Motion;
  frame = -1;
  tracks: Track[] = [];
  owners = new Map<string, Track>();
  constructor(rec: Recorder, local: number) {
    this.rec = rec;
    this.local = local;
    this.motion = { drift: rec.layers.rescue_drift!, spread: rec.layers.rescue_spread ?? 0 };
  }
  reset() {
    this.frame = -1;
    this.tracks = [];
    this.owners = new Map();
  }
  ingest({ t, reports, agents }: Picture) {
    const read = (a: Picture["agents"][number], agent: number) => {
      for (const o of a.observations || []) {
        const channel = agent + "/" + o.sensor;
        const key = channel + "/" + o.id;
        let track = this.owners.get(key);
        if (track && o.last <= track.sources.get(channel)!.last) continue;
        // Tiny floor protects the inverse from rounded, near-singular covariances.
        const [x, y, z] = o.cov;
        const source: Report = { ...o, channel, agent, received: t, cov: [x + 0.0025, y, z + 0.0025] };
        if (!track) {
          track = associate(this.tracks, source, t, this.motion);
          if (!track) {
            track = { id: this.tracks.length + 1, sources: new Map(), history: [] };
            this.tracks.push(track);
          }
          this.owners.set(key, track);
        }
        track.sources.set(channel, source);
        track.changed = true;
      }
    };
    if (this.local >= 0) {
      // Engineering-only view. Never mix an aircraft's untransmitted data into the station.
      if (agents[this.local].alive) read(agents[this.local], this.local);
    } else {
      reports.forEach((a, i) => {
        if (!a.lost && a.seen !== null) read(a, i);
      });
    }
    for (const track of this.tracks) {
      if (!track.changed) continue;
      track.changed = false;
      const { n, e } = estimate(track, t, this.motion);
      track.history.push({ t, n, e });
      if (track.history.length > 240) track.history.shift();
    }
  }
  seek(k: number): RescueTrack[] {
    if (k < this.frame) this.reset();
    while (this.frame < k) this.ingest(this.rec.frames[++this.frame]);
    const { t } = this.rec.frames[k];
    return this.tracks.map((track) => ({
      ...estimate(track, t, this.motion),
      history: track.history.slice(),
    }));
  }
}

// Cache only the current state per perspective. Rewind rebuilds from received
// observations up to k, so a later reconnection never reveals future reports.
const worlds = new WeakMap<Recorder, Map<number, RescueWorld>>();
export function rescueTracks(rec: Recorder, k: number, local = -1): RescueTrack[] {
  if (!rec.layers.rescue_drift) return [];
  if (!worlds.has(rec)) worlds.set(rec, new Map());
  const views = worlds.get(rec)!;
  if (!views.has(local)) views.set(local, new RescueWorld(rec, local));
  return views.get(local)!.seek(k);
}
