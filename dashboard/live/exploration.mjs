// A bounded, deterministic indoor mapping experiment. Coordinates in voxel units
// throughout the simulation, with z = 1 at the floor surface. X varies fastest.
export const W = 52,
  H = 36,
  D = 12,
  SLICE = 4,
  CELL = 0.5,
  RANGE = 13;
const layer = W * H,
  size = layer * D,
  flight = layer * SLICE;
export const index = (x, y, z = SLICE) => x + y * W + z * layer;
export const point = (i) => [(i % W) + 0.5, (Math.floor(i / W) % H) + 0.5, Math.floor(i / layer) + 0.5];
const pos = ([x, y, z]) => index(Math.floor(x), Math.floor(y), Math.floor(z));
const offset = (p, v, t) => [p[0] + t * v[0], p[1] + t * v[1], p[2] + t * v[2]];
const distance = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]);

export function warehouse(layout) {
  const field = new Uint8Array(size);
  function box(x, y, w, h, height = D - 2, bottom = 1) {
    for (let z = bottom; z < bottom + height; z++)
      for (let j = y; j < y + h; j++) field.fill(1, index(x, j, z), index(x + w, j, z));
  }
  box(0, 0, W, H, 1, 0);
  box(0, 0, W, H, 1, D - 1);
  box(0, 0, W, 1);
  box(0, H - 1, W, 1);
  box(0, 0, 1, H);
  box(W - 1, 0, 1, H);
  if (layout === "racks") {
    for (const x of [6, 14, 22, 29, 37, 45]) {
      box(x, 5, 2, 10, x % 3 ? 7 : 5);
      box(x, 22, 2, 9, x % 3 ? 5 : 8);
    }
    box(11, 17, 4, 3, 2);
    box(36, 17, 3, 3, 5);
    box(19, 17, 13, 1, 2, 9); // overhead service duct
  } else if (layout === "rooms") {
    for (const x of [16, 35]) {
      box(x, 1, 1, 7);
      box(x, 12, 1, 11);
      box(x, 27, 1, 8);
    }
    for (const x of [1, 36]) box(x, 17, 15, 1);
    for (const x of [5, 41]) {
      box(x, 7, 5, 3, 6);
      box(x + 2, 23, 3, 7, 4);
    }
    for (const y of [10, 26]) {
      box(17, y, 7, 1);
      box(28, y, 7, 1);
    }
    box(21, 13, 2, 2, 2);
    box(29, 22, 2, 2, 3);
  } else throw new Error("Unknown indoor layout");
  return field;
}

const spokes = 96;
export const beams = [0, -60, -35, -20, -10, 12, 25, 40, 60].flatMap((angle) =>
  Array.from({ length: spokes }, (_, i) => {
    const a = ((i + 0.5) * 2 * Math.PI) / spokes,
      b = (angle * Math.PI) / 180;
    return [Math.cos(a) * Math.cos(b), Math.sin(a) * Math.cos(b), Math.sin(b)];
  })
);

// Grid traversal visits only cells actually crossed, and stops at the first hit.
// The mapper reuses it to carve clear space up to the measured range.
function traverse([x, y, z], [u, v, w], limit, field, carve) {
  let i = Math.floor(x),
    j = Math.floor(y),
    k = Math.floor(z);
  const sx = Math.sign(u),
    sy = Math.sign(v),
    sz = Math.sign(w);
  const dx = 1 / Math.abs(u),
    dy = 1 / Math.abs(v),
    dz = 1 / Math.abs(w);
  let tx = u ? (i + (u > 0) - x) / u : Infinity;
  let ty = v ? (j + (v > 0) - y) / v : Infinity;
  let tz = w ? (k + (w > 0) - z) / w : Infinity;
  let t = 0;
  while (t <= limit && i >= 0 && j >= 0 && k >= 0 && i < W && j < H && k < D) {
    const cell = index(i, j, k);
    if (carve) field[cell]--;
    else if (field[cell]) return t;
    t = Math.min(tx, ty, tz);
    if (tx <= t) {
      i += sx;
      tx += dx;
    }
    if (ty <= t) {
      j += sy;
      ty += dy;
    }
    if (tz <= t) {
      k += sz;
      tz += dz;
    }
  }
  return -1;
}

export function scan(truth, origin, noise = () => 0) {
  return Float32Array.from(beams, (b) => {
    const d = traverse(origin, b, RANGE, truth, false);
    return d < 0 ? -1 : d + noise() * 0.025;
  });
}

function inside([x, y, z]) {
  return x >= 0 && y >= 0 && z >= 0 && x < W && y < H && z < D;
}

function emptyMap() {
  return { grid: new Int32Array(size), cloud: new Map() };
}

export function integrate({ grid, cloud }, { pose, ranges }) {
  // One measured surface point per quarter-voxel bin, retaining the subcell
  // coordinates for export. A miss only contributes negative (free) evidence.
  for (let i = 0; i < beams.length; i++) {
    const b = beams[i],
      d = ranges[i];
    traverse(pose, b, d < 0 ? RANGE : d - 0.25, grid, true);
    if (d < 0) continue;
    const surface = offset(pose, b, d);
    const hit = offset(pose, b, d + 0.18);
    if (inside(hit)) grid[pos(hit)] += 4;
    if (inside(surface)) {
      const [x, y, z] = surface;
      cloud.set(Math.floor(4 * x) + W * 4 * (Math.floor(4 * y) + H * 4 * Math.floor(4 * z)), surface);
    }
  }
}

// Match past keyframes by the entire horizontal range ring, in a local search
// window. Heading is fixed. Only the motion estimate and scans enter this test.
function match(history) {
  const last = history.at(-1);
  for (let i = 0; i < history.length - 10; i++) {
    const old = history[i];
    if (distance(old.pose, last.pose) > 0.85) continue;
    let error = 0;
    for (let j = 0; j < spokes; j++) error += (old.ranges[j] - last.ranges[j]) ** 2;
    if (error / spokes < 0.06 ** 2) return i;
  }
  return -1;
}

function record(agent, ranges, closeLoops) {
  const { history } = agent;
  history.push({ pose: agent.pose, ranges });
  const anchor = closeLoops && history.length - agent.lastLoop >= 10 ? match(history) : -1;
  if (anchor < 0) {
    integrate(agent.map, history.at(-1));
    return;
  }
  // Distributed translation correction along a closed odometry chain.
  // Reproject historical scans so the cloud follows the corrected poses.
  const reference = history[anchor].pose;
  const delta = reference.map((x, i) => x - agent.pose[i]);
  agent.loops.push({
    from: anchor,
    to: history.length - 1,
    correction: distance(reference, agent.pose) * CELL,
  });
  const fixed = Math.max(anchor, agent.lastLoop - 1);
  for (let k = fixed + 1; k < history.length; k++)
    history[k].pose = offset(history[k].pose, delta, (k - fixed) / (history.length - 1 - fixed));
  agent.lastLoop = history.length;
  agent.pose = history.at(-1).pose;
  agent.map = emptyMap();
  for (const sample of history) integrate(agent.map, sample);
}

function adjacent(cell) {
  const list = [],
    n = cell - flight;
  if (n % W > 0) list.push(cell - 1);
  if (n % W < W - 1) list.push(cell + 1);
  if (n >= W) list.push(cell - W);
  if (n < layer - W) list.push(cell + W);
  return list;
}

export function frontiers(grid) {
  const cells = [];
  for (let i = flight; i < flight + layer; i++)
    if (grid[i] < 0 && adjacent(i).some((j) => grid[j] === 0)) cells.push(i);
  return cells;
}

// Search only the observed free cells at flight height. A frontier is an
// observable free cell beside unknown space. Prior assignments spread the team.
function plan(grid, start, targets, reserved, assigned) {
  const queue = [start],
    parent = new Map([[start, start]]),
    cost = new Map([[start, 0]]);
  for (const i of queue) {
    for (const n of adjacent(i)) {
      if (parent.has(n) || grid[n] >= 0 || reserved.has(n)) continue;
      parent.set(n, i);
      cost.set(n, cost.get(i) + 1);
      queue.push(n);
    }
  }
  let best = Infinity,
    goal;
  for (const i of targets) {
    if (!parent.has(i) || i === start) continue;
    const penalty = assigned.reduce((s, j) => s + Math.max(0, 13 - distance(point(i), point(j))) * 2, 0);
    const score = cost.get(i) + penalty;
    if (score < best) {
      best = score;
      goal = i;
    }
  }
  const route = [];
  for (let i = goal; i !== undefined && i !== start; i = parent.get(i)) route.push(i);
  return route.reverse();
}

export class Exploration {
  constructor({ layout = "racks", count = 2, closeLoops = true } = {}) {
    if (![1, 2, 3].includes(count)) throw new Error("Choose one to three drones");
    this.layout = layout;
    this.truth = warehouse(layout);
    this.grid = new Int32Array(size);
    this.ticks = 0;
    this.stops = 0;
    this.closeLoops = closeLoops;
    this.phase = "Exploring";
    this.agents = Array.from({ length: count }, (_, id) => {
      const home = index([24, 28, 26][id], [18, 18, 21][id]);
      let seed = id + 1;
      const random = () => {
        seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
        return seed / 2147483648 - 1;
      };
      const agent = {
        home,
        real: point(home),
        pose: point(home),
        path: [point(home)],
        route: [],
        random,
        map: emptyMap(),
        history: [],
        loops: [],
        lastLoop: 0,
      };
      record(agent, scan(this.truth, agent.real, random), closeLoops);
      return agent;
    });
    this.replan();
  }

  replan() {
    this.grid.fill(0);
    for (const { map } of this.agents) for (let i = 0; i < size; i++) this.grid[i] += map.grid[i];
    this.frontier = frontiers(this.grid);
    // Corrections can expose a missed patch while a drone is heading home.
    // Test the corrected frontier set before committing to a return route.
    this.phase = "Exploring";
    const reserved = new Set(this.agents.map((a) => pos(a.pose))),
      assigned = [];
    const assign = () => {
      for (const a of this.agents) {
        const goals = this.phase === "Exploring" ? this.frontier : [a.home];
        a.route = plan(this.grid, pos(a.pose), goals, reserved, assigned);
        if (a.route.length) {
          reserved.add(a.route[0]);
          assigned.push(a.route.at(-1));
        }
      }
    };
    assign();
    if (this.agents.some((a) => a.route.length)) return;
    this.phase = "Returning";
    assign();
    if (this.agents.every((a) => !a.route.length))
      this.phase = this.agents.every((a) => pos(a.pose) === a.home) ? "Docked" : "Blocked";
  }

  get done() {
    return this.phase === "Docked" || this.phase === "Blocked" || this.phase === "Time limit";
  }

  step() {
    if (this.done) return;
    this.ticks++;
    const moves = [];
    for (const a of this.agents) {
      if (a.route.length === 0) continue;
      const start = point(pos(a.pose));
      const command = point(a.route[0]).map((x, i) => x - start[i]);
      const next = offset(a.real, command, 1);
      // Simulation boundary. Reject contact, never feed true geometry to the planner.
      if (
        !inside(next) ||
        this.truth[pos(next)] ||
        this.agents.some((b) => pos(b.real) === pos(next)) ||
        moves.some((m) => pos(m.next) === pos(next))
      ) {
        this.stops++;
        this.phase = "Blocked";
        return;
      }
      moves.push({ a, next, command });
    }
    for (const { a, next, command } of moves) {
      a.real = next;
      a.path.push(next);
      a.pose = offset(a.pose, command, 1);
      a.pose[0] += 0.0015 + a.random() * 0.013;
      a.pose[1] += 0.001 + a.random() * 0.013;
      record(a, scan(this.truth, a.real, a.random), this.closeLoops);
    }
    this.replan();
    if (this.ticks >= 360 && !this.done) this.phase = "Time limit";
  }
}

export function sliceStats(field, z = SLICE, reference = null) {
  let known = 0,
    occupied = 0,
    errors = 0;
  for (let i = layer * z; i < layer * (z + 1); i++) {
    if (field[i] === 0) continue;
    known++;
    if (field[i] > 0) occupied++;
    if (reference && field[i] > 0 !== reference[i] > 0) errors++;
  }
  return {
    percent: (100 * known) / layer,
    occupied,
    unknown: layer - known,
    agreement: reference && known ? (100 * (known - errors)) / known : null,
  };
}

export function exportCloud(agents) {
  const count = agents.reduce((n, [, a]) => n + a.map.cloud.size, 0);
  const lines = [
    "ply",
    "format ascii 1.0",
    "comment Kestrel indoor experiment, metres, z up, drone IDs from 1",
    "element vertex " + count,
    "property float x",
    "property float y",
    "property float z",
    "property uchar drone",
    "end_header",
  ];
  for (const [id, a] of agents)
    for (const [x, y, z] of a.map.cloud.values())
      lines.push([x * CELL, y * CELL, (z - 1) * CELL].map((v) => v.toFixed(4)).join(" ") + " " + (id + 1));
  return lines.join("\n") + "\n";
}
