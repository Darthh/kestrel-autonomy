import { JETS } from "./beam-flight.ts";
import type { Flight } from "./beam-flight.ts";
import type { Vec3 } from "./beam-model.ts";
import type { BeamScene } from "./beam-scene.ts";

const clamp = (x: number) => Math.max(0, Math.min(1, x));

export function engine(f: Flight) {
  if (JETS[f.id]) return "jet";
  if (f.id === "mq8b" || f.id === "mq8c" || f.id === "ghostx") return "heli";
  return f.hovers ? "rotor" : "prop";
}

export function power(f: Flight) {
  if (f.crashed || f.landed) return 0;
  if (!f.hovers) return f.throttle;
  return clamp(0.42 + f.v[2] * 0.025 + 0.32 * Math.hypot(f.pitch, f.roll) + 0.18 * f.speed / f.top);
}

/** Measure to the nearest wet cell, including height above that patch of water. */
export function surf([x, y, z]: Vec3, scene: Pick<BeamScene, "waterMask" | "height"> & { area: { meta: { size: [number, number] } } }) {
  const mask = scene.waterMask;
  if (!mask) return 0;
  const [width, tall] = scene.area.meta.size, step = width / mask.width, r = 110 / step;
  const col = (x + width / 2) / step - 0.5, row = (tall / 2 - y) / step - 0.5;
  let nearest = r * r, height = 0;
  for (let j = Math.max(0, Math.ceil(row - r)); j <= Math.min(mask.height - 1, row + r); j++)
    for (let i = Math.max(0, Math.ceil(col - r)); i <= Math.min(mask.width - 1, col + r); i++) {
      const d = (i - col) ** 2 + (j - row) ** 2;
      if (d >= nearest || mask.data[j * mask.width + i] < 128) continue;
      nearest = d;
      height = scene.height(x + (i - col) * step, y - (j - row) * step);
    }
  return clamp(1 - Math.hypot(Math.sqrt(nearest) * step, height - z) / 110);
}

/** Use only the cars drawn this frame. The camera's right vector also works when looking around. */
export function trafficSound([x, y, z]: Vec3, right: Vec3, cars?: { places: Float32Array; count: number }) {
  let distance = 65, pan = 0, id = -1;
  if (cars) {
    const { places, count } = cars;
    for (let i = 0; i < 5 * count; i += 5) {
      const dx = places[i] - x, dy = places[i + 1] - y, dz = places[i + 2] + 0.8 - z;
      if (Math.abs(dx) >= distance || Math.abs(dy) >= distance) continue;
      const d = Math.hypot(dx, dy, dz);
      if (d >= distance) continue;
      distance = d;
      pan = (dx * right[0] + dy * right[1] + dz * right[2]) / Math.max(3, d);
      id = places[i + 4];
    }
  }
  return { id, distance, pan, gain: (1 - distance / 65) ** 2 };
}

export class FlightSound {
  context?: AudioContext;
  enabled = true;
  visible = true;
  private loops = new Map<string, { source: AudioBufferSourceNode; volume: GainNode; pan: StereoPannerNode }>();
  private last = -1;
  private car = { id: -1, distance: 0 };

  /** Create the context in the Fly it gesture, before fetching the aircraft. */
  start() {
    if (!window.AudioContext) return;
    try {
      this.context ??= new AudioContext();
      this.sync();
    } catch (error) {
      console.warn("Flight audio is unavailable", error);
    }
  }

  sync() {
    const ctx = this.context;
    if (!ctx) return;
    if (this.enabled && this.visible && !document.hidden) void ctx.resume();
    else void ctx.suspend();
  }

  stop() {
    void this.context?.close();
    this.context = undefined;
    this.loops.clear();
    this.motor = undefined;
    this.was = "";
    this.last = this.beeped = -1;
  }

  private play(name: string, volume: number, pitch: number, pan = 0) {
    const ctx = this.context!;
    if (!this.loops.has(name)) {
      const source = ctx.createBufferSource(), level = ctx.createGain(), stereo = ctx.createStereoPanner();
      level.gain.value = 0;
      source.loop = true;
      source.connect(level).connect(stereo).connect(ctx.destination);
      this.loops.set(name, { source, volume: level, pan: stereo });
      fetch("assets/flight/" + name + ".mp3")
        .then((r) => {
          if (!r.ok) throw new Error(String(r.status));
          return r.arrayBuffer();
        })
        .then((data) => ctx.decodeAudioData(data))
        .then((buffer) => {
          if (ctx !== this.context) return;
          source.buffer = buffer;
          level.gain.setValueAtTime(0, ctx.currentTime);
          source.start();
        })
        .catch((error) => console.warn("Could not load flight audio", name, error));
    }
    const loop = this.loops.get(name)!;
    loop.volume.gain.setTargetAtTime(volume, ctx.currentTime, 0.08);
    loop.source.playbackRate.setTargetAtTime(pitch, ctx.currentTime, name === "jet" ? 0.32 : 0.09);
    loop.pan.pan.setTargetAtTime(pan, ctx.currentTime, 0.08);
  }

  /** A burst of noise of so many seconds, as `shape` makes it louder and softer. */
  private noise(long: number, shape: (t: number) => number) {
    const ctx = this.context!,
      source = ctx.createBufferSource();
    source.buffer = ctx.createBuffer(1, long * ctx.sampleRate, ctx.sampleRate);
    const wave = source.buffer.getChannelData(0);
    for (let i = 0; i < wave.length; i++) wave[i] = (2 * Math.random() - 1) * shape(i / ctx.sampleRate);
    return source;
  }
  private get ready() {
    return this.context?.state === "running";
  }
  /** A tone of a fighter's weapon system, now or a little later. */
  private tone(pitch: number, seconds: number, volume: number, after = 0) {
    const ctx = this.context!,
      source = ctx.createOscillator(),
      level = ctx.createGain(),
      from = ctx.currentTime + after;
    source.type = "square";
    source.frequency.value = pitch;
    level.gain.setValueAtTime(0, from);
    level.gain.linearRampToValueAtTime(volume, from + 0.006);
    level.gain.setValueAtTime(volume, from + seconds - 0.012);
    level.gain.linearRampToValueAtTime(0, from + seconds);
    source.connect(level).connect(ctx.destination);
    source.start(from);
    source.stop(from + seconds);
  }
  private beeped = -1;
  private was = "";
  /** What the seeker says: short beeps, faster and faster while it locks on, then a long tone, and a soft double beep for as long as it holds. */
  seeker(state: "" | "locking" | "locked", share: number) {
    if (!this.ready) return;
    const now = this.context!.currentTime;
    if (state === "locked" && this.was !== "locked") {
      this.tone(1480, 0.55, 0.055);
      this.beeped = now + 0.5;
    } else if (state === "locking" && now - this.beeped > 0.26 - 0.17 * share) {
      this.tone(930, 0.055, 0.045);
      this.beeped = now;
    } else if (state === "locked" && now - this.beeped > 1.25) {
      this.tone(1480, 0.05, 0.022);
      this.tone(1480, 0.05, 0.022, 0.1);
      this.beeped = now;
    }
    this.was = state;
  }
  /** A missile leaves the rail: a crack, and a roar that draws away. */
  launch() {
    if (!this.ready) return;
    const ctx = this.context!,
      source = this.noise(2.6, (t) => Math.min(1, t * 90) * (0.9 * Math.exp(-1.5 * t) + 0.7 * Math.exp(-22 * t))),
      band = ctx.createBiquadFilter(),
      level = ctx.createGain();
    band.type = "bandpass";
    band.Q.value = 0.55;
    band.frequency.setValueAtTime(2100, ctx.currentTime);
    band.frequency.exponentialRampToValueAtTime(260, ctx.currentTime + 2.4);
    level.gain.value = 1.5;
    source.connect(band).connect(level).connect(ctx.destination);
    source.start();
  }
  private motor?: { band: BiquadFilterNode; level: GainNode };
  /** The motor of the nearest missile in the air, so many metres away and going away at so many m/s, or Infinity without one. */
  roar(metres: number, away: number) {
    if (!this.ready) return;
    const ctx = this.context!;
    if (!this.motor) {
      if (metres === Infinity) return;
      const source = this.noise(2, () => 1),
        band = ctx.createBiquadFilter(),
        level = ctx.createGain();
      source.loop = true;
      band.type = "bandpass";
      band.Q.value = 0.8;
      level.gain.value = 0;
      source.connect(band).connect(level).connect(ctx.destination);
      source.start();
      this.motor = { band, level };
    }
    const { band, level } = this.motor;
    // It stays faintly in the ear all the way to the target.
    level.gain.setTargetAtTime(metres === Infinity ? 0 : 0.045 + 0.5 * Math.exp(-metres / 420), ctx.currentTime, 0.09);
    band.frequency.setTargetAtTime(Math.max(140, (620 * 343) / (343 + Math.max(-250, away))), ctx.currentTime, 0.1);
  }

  /** A tanker full of oil blows up. This one is heard from far off, and sooner than sound would bring it. */
  blast(metres: number) {
    if (!this.ready || metres > 45_000) return;
    const ctx = this.context!,
      near = Math.exp(-metres / 9000),
      at = ctx.currentTime + Math.min(1.6, metres / 343),
      // Three explosions, and a rumble that rolls on.
      source = this.noise(7, (t) => Math.min(1, t * 300) * (Math.exp(-4 * t) + 0.3 * Math.exp(-0.55 * t) + [0.8, 1.9].reduce((sum, s) => sum + (t > s ? 0.75 * Math.exp(-4.5 * (t - s)) : 0), 0))),
      dull = ctx.createBiquadFilter(),
      level = ctx.createGain(),
      thump = ctx.createOscillator(),
      deep = ctx.createGain();
    dull.type = "lowpass";
    dull.frequency.value = 130 + 1900 * near;
    level.gain.value = 0.35 + 1.25 * near;
    source.connect(dull).connect(level).connect(ctx.destination);
    source.start(at);
    thump.frequency.setValueAtTime(74, at);
    thump.frequency.exponentialRampToValueAtTime(24, at + 1.3);
    deep.gain.setValueAtTime(0, at);
    deep.gain.linearRampToValueAtTime(0.3 + 0.6 * near, at + 0.02);
    deep.gain.exponentialRampToValueAtTime(0.001, at + 2);
    thump.connect(deep).connect(ctx.destination);
    thump.start(at);
    thump.stop(at + 2.1);
  }

  /** An explosion so many metres away, when its sound gets here. */
  boom(metres: number) {
    const ctx = this.context;
    if (!ctx || ctx.state !== "running" || metres > 9000) return;
    const long = 3.2,
      source = this.noise(long, (t) => (Math.exp(-7 * t) + 0.35 * Math.exp(-1.3 * t)) * Math.min(1, t * 400)),
      dull = ctx.createBiquadFilter(),
      level = ctx.createGain();
    dull.type = "lowpass"; // air takes the high notes first
    dull.frequency.value = Math.max(90, 1600 * Math.exp(-metres / 900));
    level.gain.value = Math.min(1.1, 260 / (metres + 160));
    source.connect(dull).connect(level).connect(ctx.destination);
    source.start(ctx.currentTime + metres / 343);
  }

  update(f: Flight, scene: BeamScene, right: Vec3, traffic: boolean) {
    const ctx = this.context;
    if (!ctx || ctx.state !== "running" || ctx.currentTime - this.last < 0.04) return;
    const elapsed = ctx.currentTime - this.last;
    this.last = ctx.currentTime;
    const motor = engine(f), load = power(f);
    const speed = clamp(f.speed / Math.max(42, f.top));
    for (const [name, loop] of this.loops)
      if (name !== motor && name !== "air" && name !== "surf" && name !== "car") loop.volume.gain.setTargetAtTime(0, this.last, 0.05);
    const scale = motor === "rotor" ? Math.min(1.3, (0.5 / f.size) ** 0.35) : motor === "heli" ? (f.id === "ghostx" ? 1.4 : 1) : 1;
    this.play(motor, f.crashed ? 0 : f.landed ? 0.03 : 0.13 + 0.19 * load, scale * (f.landed ? 0.53 : 0.72 + 0.6 * load));
    this.play("air", 0.2 * speed, 0.72 + 0.6 * speed);
    this.play("surf", 0.56 * surf(f.p, scene), 1);
    const car = trafficSound(f.p, right, traffic ? scene.movers[0] : undefined);
    const approach = car.id === this.car.id ? (this.car.distance - car.distance) / elapsed : 0;
    this.car = car;
    this.play("car", 0.8 * car.gain, 343 / (343 - Math.max(-55, Math.min(55, approach))), car.pan);
  }
}
