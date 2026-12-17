// Rescue track fusion uses geolocated detector reports only. A source is a cumulative
// local track, so replacing it is important: counting every replay frame as new evidence
// would drive uncertainty to zero. Symmetric matrices are stored as [NN, NE, EE].
function inverse([a, b, c]) {
  const det = a * c - b * b;
  return [c / det, -b / det, a / det];
}
function multiply([a, b, c], [n, e]) {
  return [a * n + b * e, b * n + c * e];
}

export function ellipse([a, b, c]) {
  const r = Math.hypot(a - c, 2 * b);
  return {
    major: 2 * Math.sqrt((a + c + r) / 2),
    minor: 2 * Math.sqrt(Math.max(0, (a + c - r) / 2)),
    angle: 0.5 * Math.atan2(2 * b, a - c), // radians east of north
  };
}

function project(source, t, drift) {
  // The engine already moved the position to the report time, including during
  // link loss. Advance only the remaining interval, preserving the original hit time.
  const dt = Math.max(0, t - source.at);
  const age = Math.max(0, t - source.last);
  const [a, b, c] = source.cov;
  return {
    ...source,
    n: source.n + dt * drift[0],
    e: source.e + dt * drift[1],
    cov: [a + 0.05 * dt, b, c + 0.05 * dt],
    age,
    score: (1 - Math.exp(-source.hits / 4)) * 2 ** (-age / 90),
  };
}

// Average information matrices rather than add them: optical and thermal channels
// share pose errors. This keeps two identical reports at their original covariance.
function estimate(track, t, drift) {
  const sources = [...track.sources.values()].map((s) => project(s, t, drift));
  const info = [0, 0, 0], rhs = [0, 0];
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

function associate(tracks, source, t, drift) {
  let best = null, gate = 9.21; // 99% chi-square, two horizontal dimensions
  const sample = project(source, t, drift);
  for (const track of tracks) {
    // A detector can distinguish neighbours even if another sensor cannot.
    if (track.sources.has(source.channel)) continue;
    const prior = estimate(track, t, drift);
    const d = [sample.n - prior.n, sample.e - prior.e];
    const W = inverse(prior.cov.map((v, i) => v + sample.cov[i]));
    const r = multiply(W, d);
    const cost = r[0] * d[0] + r[1] * d[1];
    if (cost < gate) {
      best = track;
      gate = cost;
    }
  }
  return best;
}

class RescueWorld {
  constructor(rec, local) {
    this.rec = rec;
    this.local = local;
    this.drift = rec.layers.rescue_drift;
    this.reset();
  }
  reset() {
    this.frame = -1;
    this.tracks = [];
    this.owners = new Map();
  }
  ingest({ t, reports, agents }) {
    const read = (a, agent) => {
      for (const o of a.observations || []) {
        const channel = agent + "/" + o.sensor;
        const key = channel + "/" + o.id;
        let track = this.owners.get(key);
        if (track && o.last <= track.sources.get(channel).last) continue;
        // Tiny floor protects the inverse from rounded, near-singular covariances.
        const [x, y, z] = o.cov;
        const source = { ...o, channel, agent, received: t, cov: [x + 0.0025, y, z + 0.0025] };
        if (!track) {
          track = associate(this.tracks, source, t, this.drift);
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
      const { n, e } = estimate(track, t, this.drift);
      track.history.push({ t, n, e });
      if (track.history.length > 240) track.history.shift();
    }
  }
  seek(k) {
    if (k < this.frame) this.reset();
    while (this.frame < k) this.ingest(this.rec.frames[++this.frame]);
    const { t } = this.rec.frames[k];
    return this.tracks.map((track) => ({
      ...estimate(track, t, this.drift),
      history: track.history.slice(),
    }));
  }
}

// Cache only the current state per perspective. Rewind rebuilds from received
// observations up to k, so a later reconnection never reveals future reports.
const worlds = new WeakMap();
export function rescueTracks(rec, k, local = -1) {
  if (!rec.layers.rescue_drift) return [];
  if (!worlds.has(rec)) worlds.set(rec, new Map());
  const views = worlds.get(rec);
  if (!views.has(local)) views.set(local, new RescueWorld(rec, local));
  return views.get(local).seek(k);
}
