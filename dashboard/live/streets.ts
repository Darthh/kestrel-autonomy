// Cars and people that move through a KestrelBeam city, on closed loops along its real streets and
// paths. Where each one is follows from the time alone, so the map, every drone's camera, a replay and
// the Python camera (city.py) all show the same street at the same moment.

export interface Loop {
  /** People, or else cars. */
  walking: boolean;
  movers: number;
  /** The number of its first mover, by which it keeps its looks. */
  first: number;
  /** 0 to 1: where the first mover starts. */
  phase: number;
  /** East, north and height in metres, in turn. */
  points: Float32Array;
  /** Seconds from the start to each point, and once round. */
  times: Float32Array;
  round: number;
  /** East, north, and the farthest any point lies from there. */
  middle: [x: number, y: number, reach: number];
}

const signed = (word: number) => (word << 16) >> 16;

/** Reads the loops of the tile round (x, y) from its file (tools/build_beam_city.py). `first` numbers its movers. */
export function readStreets(words: Uint16Array, east: number, north: number, first: number): Loop[] {
  const count = words[0];
  const loops: Loop[] = [];
  let at = 1 + 4 * count;
  for (let i = 0; i < count; i++) {
    const [kind, n, movers, phase] = words.subarray(1 + 4 * i, 5 + 4 * i);
    if (at + 4 * n > words.length) throw new Error("Incomplete street data");
    const points = new Float32Array(3 * n),
      times = new Float32Array(n);
    for (let k = 0; k < n; k++) {
      const [x, y, z] = words.subarray(at + 4 * k, at + 4 * k + 3);
      points.set([east + signed(x) / 4, north - signed(y) / 4, signed(z) / 10], 3 * k);
    }
    let total = 0;
    for (let k = 0; k < n; k++) {
      times[k] = total;
      const j = (k + 1) % n;
      const mean = (words[at + 4 * k + 3] + words[at + 4 * j + 3]) / 20;
      total += Math.hypot(points[3 * j] - points[3 * k], points[3 * j + 1] - points[3 * k + 1]) / Math.max(0.5, mean);
    }
    let [x, y, reach] = [0, 0, 0];
    for (let k = 0; k < n; k++) [x, y] = [x + points[3 * k] / n, y + points[3 * k + 1] / n];
    for (let k = 0; k < n; k++) reach = Math.max(reach, Math.hypot(points[3 * k] - x, points[3 * k + 1] - y));
    loops.push({ walking: kind === 1, movers, first, phase: phase / 65536, points, times, round: total, middle: [x, y, reach] });
    first += movers;
    at += 4 * n;
  }
  if (at !== words.length) throw new Error("Street data does not match its index");
  return loops;
}

/** Writes [east, north, height, heading from east, number] of each mover of one kind within `reach`
 *  metres of a point at time `t` into `out`, and returns how many there are. A mover keeps its number. */
export function place(loops: Loop[], walking: boolean, t: number, [cx, cy]: readonly number[], reach: number, out: Float32Array) {
  let count = 0;
  for (const loop of loops) {
    if (loop.walking !== walking) continue;
    if (Math.hypot(loop.middle[0] - cx, loop.middle[1] - cy) > loop.middle[2] + reach) continue;
    const { points, times, round } = loop,
      n = times.length;
    let [lo, before] = [0, 0];
    for (let m = 0; m < loop.movers; m++) {
      if (5 * count + 5 > out.length) return count;
      const when = (((t / round + loop.phase + m / loop.movers) % 1) + 1) % 1 * round;
      // Each one is further round than the last, until one is past the start again.
      if (when < before) lo = 0;
      before = when;
      while (lo < n - 1 && times[lo + 1] <= when) lo++;
      const next = (lo + 1) % n,
        share = (when - times[lo]) / Math.max(1e-6, (next ? times[next] : round) - times[lo]);
      const dx = points[3 * next] - points[3 * lo],
        dy = points[3 * next + 1] - points[3 * lo + 1],
        x = points[3 * lo] + dx * share,
        y = points[3 * lo + 1] + dy * share;
      if (Math.hypot(x - cx, y - cy) > reach) continue;
      const at = 5 * count++;
      out[at] = x;
      out[at + 1] = y;
      out[at + 2] = points[3 * lo + 2] + (points[3 * next + 2] - points[3 * lo + 2]) * share;
      out[at + 3] = Math.atan2(dy, dx);
      out[at + 4] = loop.first + m;
    }
  }
  return count;
}
