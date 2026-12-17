// Local east / north / up metres. Both aerial and land cover cells are 10 m wide.
// The surface is a vertex grid. Contacts must interpolate the triangles actually drawn.
export const WIDTH = 50000,
  HALF = WIDTH / 2,
  CELLS = 1600,
  STEP = WIDTH / CELLS;
export const DT = 1 / 120,
  DEG = Math.PI / 180;
export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
export const starts = [
  { name: "Farm track", x: -8700, y: 1170, yaw: 42 },
  { name: "Open fields", x: -40, y: -170, yaw: 12 },
  { name: "Reservoir", x: -12040, y: -17310, yaw: 8 },
  { name: "Meadow", x: -3400, y: -8480, yaw: 24 },
];
export const modes = {
  normal: { speed: 15, climb: 5, descent: 3, tilt: 29, yaw: 70 },
  sport: { speed: 30, climb: 9, descent: 6, tilt: 48, yaw: 85 },
  fpv: { tilt: 45, yaw: 85 },
};

async function grid(name, ArrayType, size) {
  const response = await fetch("assets/plains/" + name + ".bin");
  if (!response.ok) throw Error("Could not load " + name + " data.");
  const decoded = response.body.pipeThrough(new DecompressionStream("gzip"));
  const data = new ArrayType(await new Response(decoded).arrayBuffer());
  if (data.length !== size * size) throw Error("Incomplete " + name + " data.");
  return data;
}

export function seed(i, j) {
  let a = Math.imul(i, 1597334677) ^ Math.imul(j, 3812015801);
  a = Math.imul(a ^ (a >>> 16), 0x7feb352d);
  a = Math.imul(a ^ (a >>> 15), 0x846ca68b);
  return (a ^ (a >>> 16)) >>> 0;
}

export class Plains {
  static async load() {
    const photo = new Image();
    photo.src = "assets/plains/fields.webp";
    const [z, cover] = await Promise.all([
      grid("surface", Int16Array, CELLS + 1),
      grid("cover", Uint8Array, WIDTH / 10),
      photo.decode(),
    ]);
    return new Plains(z, cover, photo);
  }
  constructor(z, cover, photo) {
    this.z = z;
    this.cover = cover;
    this.photo = photo;
  }
  ground(e, n) {
    const x = clamp((e + HALF) / STEP, 0, CELLS),
      y = clamp((HALF - n) / STEP, 0, CELLS);
    const i = Math.min(CELLS - 1, Math.floor(x)),
      j = Math.min(CELLS - 1, Math.floor(y));
    const u = x - i,
      v = y - j,
      k = j * (CELLS + 1) + i;
    const a = this.z[k],
      b = this.z[k + 1],
      c = this.z[k + CELLS + 1],
      d = this.z[k + CELLS + 2];
    return (u + v < 1 ? a + u * (b - a) + v * (c - a) : d + (1 - v) * (b - d) + (1 - u) * (c - d)) / 10;
  }
  land(e, n) {
    const i = clamp(Math.floor((e + HALF) / 10), 0, 4999);
    const j = clamp(Math.floor((HALF - n) / 10), 0, 4999);
    return this.cover[j * 5000 + i];
  }
  // Stable scenery from the same 10 m cells for the renderer and collision tests.
  object(i, j) {
    if (i < 0 || j < 0 || i >= 5000 || j >= 5000) return null;
    const land = this.cover[j * 5000 + i];
    if (land !== 10 && land !== 30 && land !== 50) return null;
    const hash = seed(i, j),
      r = (hash & 255) / 256;
    const house = land === 50;
    if ((house && (i % 2 || j % 2)) || (land === 30 && r > 0.012)) return null;
    const x = i * 10 - HALF + 2 + (6 * ((hash >>> 8) & 255)) / 255;
    const y = HALF - j * 10 - 2 - (6 * ((hash >>> 16) & 255)) / 255;
    const h = (hash >>> 24) / 255;
    return {
      x,
      y,
      z: this.ground(x, y),
      house,
      r,
      height: house ? 5 + h * 3 : land === 30 ? 1.5 + 4 * h : 7 + 11 * h,
    };
  }
  collision(x, y, z) {
    if (z - this.ground(x, y) > 25) return "";
    const col = Math.floor((x + HALF) / 10),
      row = Math.floor((HALF - y) / 10);
    for (let j = row - 1; j <= row + 1; j++) {
      for (let i = col - 1; i <= col + 1; i++) {
        const obj = this.object(i, j);
        if (!obj) continue;
        const dx = x - obj.x,
          dy = y - obj.y,
          h = (z - obj.z - 0.15) / obj.height;
        if (h > 1) continue;
        if (obj.house) {
          if (Math.abs(dx) <= 6.2 && Math.abs(dy) <= 4.2 && h < 1 - Math.abs(dy) * 0.07)
            return "Building contact";
        } else {
          const crown = Math.sqrt(Math.max(0, 1 - ((h - 0.64) / 0.36) ** 2));
          if (Math.hypot(dx, dy) < 0.34 + obj.height * 0.29 * crown) return "Tree contact";
        }
      }
    }
    return "";
  }
}

const g = 9.80665,
  skid = 0.2;

// Rotate about the airframe's right axis. Adding the camera mount to Euler pitch
// alone would keep the view pointing straight ahead even in a steep bank.
export function cameraPose(f, tilt) {
  if (f.mode !== "fpv")
    return {
      yaw: f.yaw,
      pitch: clamp(tilt + f.pitch * 0.18, -Math.PI * 0.499, Math.PI * 0.499),
      roll: f.roll * 0.53,
    };
  const cr = Math.cos(f.roll),
    sr = Math.sin(f.roll);
  const cp = Math.cos(f.pitch),
    sp = Math.sin(f.pitch);
  const ct = Math.cos(tilt),
    st = Math.sin(tilt);
  return {
    yaw: f.yaw + Math.atan2(sr * st, cp * ct - sp * cr * st),
    pitch: Math.asin(clamp(sp * ct + cp * cr * st, -1, 1)),
    roll: Math.atan2(cp * sr, cp * cr * ct - sp * st),
  };
}

export class Flight {
  constructor(wasm, terrain, start = starts[0], height = 38) {
    this.wasm = wasm;
    this.terrain = terrain;
    this.mode = "normal";
    this.wind = 0;
    this.reset(start, height);
  }
  reset(start = this.start, height = this.height) {
    this.start = start;
    this.height = height;
    this.x = start.x;
    this.y = start.y;
    this.agl = height;
    this.z = this.terrain.ground(this.x, this.y) + height + skid;
    this.yaw = start.yaw * DEG;
    this.battery = 100;
    this.voltage = 4.1;
    this.pitch = this.roll = this.vx = this.vy = this.vz = this.v = 0;
    this.trip = this.time = this.windX = this.windY = this.power = 0;
    this.outcome = "";
    this.grounded = height === 0;
    this.path = [[this.x, this.y]];
    this.wasm._kl_pilot_reset(this.yaw);
  }
  get home() {
    return Math.hypot(this.x - this.start.x, this.y - this.start.y);
  }
  get margin() {
    return HALF - Math.max(Math.abs(this.x), Math.abs(this.y));
  }

  // Fixed simulation ticks. Normal/Sport command ground velocity, FPV commands tilt and
  // collective around hover. All use the same actual rotor lag, attitude, drag and contact.
  step({ forward, right, lift, turn }) {
    if (this.outcome) return;
    if (this.grounded) {
      if (lift <= 0.05) return;
      this.grounded = false;
    }
    const m = modes[this.mode],
      c = Math.cos(this.yaw),
      s = Math.sin(this.yaw);
    const input = Math.max(1, Math.hypot(forward, right));
    const east = (forward * s + right * c) / input,
      north = (forward * c - right * s) / input;
    const t = this.time;
    // Westerly mean plus correlated gusts, weak near the surface.
    const wind = this.wind * clamp(Math.log1p(this.agl * 5) / Math.log(51), 0.2, 1.4);
    this.windX = wind * (1 + 0.18 * Math.sin(t * 0.71) + 0.07 * Math.sin(t * 2.1));
    this.windY = wind * (0.19 * Math.sin(t * 1.1) + 0.08 * Math.sin(t * 3.4));
    const ax = this.vx - this.windX,
      ay = this.vy - this.windY;
    const air = Math.hypot(ax, ay);
    const drag = 0.088 + 0.0074 * air;
    const dragZ = this.vz * (0.18 + 0.034 * Math.abs(this.vz));
    let tx, ty, up;
    if (this.mode === "fpv") {
      const angle = Math.hypot(east, north) * m.tilt * DEG;
      const collective = g * (1 + lift * (lift > 0 ? 1.6 : 0.92));
      const k = (collective * Math.sin(angle)) / Math.max(1e-6, Math.hypot(east, north));
      tx = east * k;
      ty = north * k;
      up = collective * Math.cos(angle);
    } else {
      // Normal mode flares over the last few metres on a vertical approach.
      const flare = this.mode === "normal" && this.v < 2 && this.agl < 3.8;
      const target = lift * (lift > 0 ? m.climb : flare ? 0.88 : m.descent);
      up = g + clamp((target - this.vz) * 3.1 + dragZ, -6, 10);
      tx = (m.speed * east - this.vx) * 1.65 + drag * ax;
      ty = (m.speed * north - this.vy) * 1.65 + drag * ay;
      const factor = Math.max(1, Math.hypot(tx, ty) / (up * Math.tan(m.tilt * DEG)));
      tx /= factor;
      ty /= factor;
    }
    // Convert the yaw stick to a heading error for Rotorcraft's 2.5/s yaw loop.
    const yaw = this.yaw + (m.yaw * DEG * turn) / 2.5;
    const ptr = this.wasm._kl_pilot_step(tx, ty, up, yaw, this.agl + skid, air, DT) / 8;
    const a = this.wasm.HEAPF64;
    this.yaw = a[ptr + 3];
    this.pitch = a[ptr + 4];
    this.roll = a[ptr + 5];
    this.battery = a[ptr + 6];
    this.voltage = a[ptr + 7];
    this.power = Math.hypot(a[ptr], a[ptr + 1], a[ptr + 2] + g) / g;
    this.vx += (a[ptr] - drag * ax) * DT;
    this.vy += (a[ptr + 1] - drag * ay) * DT;
    this.vz += (a[ptr + 2] - dragZ) * DT;
    this.v = Math.hypot(this.vx, this.vy);
    const oldX = this.x,
      oldY = this.y,
      oldZ = this.z;
    this.x = clamp(this.x + this.vx * DT, -HALF, HALF);
    this.y = clamp(this.y + this.vy * DT, -HALF, HALF);
    this.z += this.vz * DT;
    const floor = this.terrain.ground(this.x, this.y) + skid;
    this.z = Math.max(floor, this.z);
    this.agl = this.z - floor;
    this.trip += Math.hypot(this.x - oldX, this.y - oldY, this.z - oldZ);
    this.time += DT;
    const last = this.path.at(-1);
    if (Math.hypot(this.x - last[0], this.y - last[1]) > 12) this.path.push([this.x, this.y]);
    this.outcome = this.terrain.collision(this.x, this.y, this.z);
    if (this.margin <= 0) this.outcome = "Map boundary";
    if (this.battery <= 0) this.outcome = "Battery depleted";
    if (this.agl <= 0 && !this.outcome) {
      const gentle = Math.abs(this.vz) <= 1.6 && this.v < 2.5 && Math.hypot(this.pitch, this.roll) < 0.28;
      this.outcome =
        this.terrain.land(this.x, this.y) === 80 ? "Water contact" : gentle ? "Landed" : "Hard landing";
    }
  }
  takeoff() {
    if (this.outcome !== "Landed") return;
    this.grounded = true;
    this.vx = this.vy = this.vz = this.v = 0;
    this.outcome = "";
  }
}
