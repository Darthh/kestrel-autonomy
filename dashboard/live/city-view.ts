// KestrelBeam's world behind the station's 3D map and the drones' cameras. One WebGL context draws
// both, and each picture is copied to the 2D canvas that shows it.
import { BeamScene } from "./beam-scene.ts";
import type { Shot } from "./beam-scene.ts";
import type { Vec3 } from "./beam-model.ts";
import { MapCamera } from "./terrain.ts";
import type { FieldSite } from "./geography.ts";

/** How strongly the map's lens pulls together; the drones' cameras use their own. */
const LENS = 2;

export class CityWorld {
  declare site: FieldSite;
  declare beam: BeamScene;
  /** Asks the station to draw again when more of the city has arrived. */
  declare wake: () => void;
  ready = false;
  failed = false;
  hour = 0;
  constructor(site: FieldSite, wake: () => void) {
    this.site = site;
    this.wake = wake;
    const canvas = document.createElement("canvas");
    canvas.addEventListener("webglcontextlost", () => {
      this.ready = false;
      this.failed = true;
      wake();
    });
    this.beam = new BeamScene(canvas);
    this.load().catch(() => {
      this.failed = true;
      wake();
    });
  }
  async load() {
    await this.beam.load(this.site.city!.window.area);
    this.light(15, 0);
    this.ready = true;
    this.wake();
    await this.beam.fill(this.wake).catch(() => {}); // what is coarser fills in
  }
  /** The time of day, and the seconds into the flight that place the traffic and the people. */
  light(hour: number, t: number) {
    this.beam.clock = t;
    if (hour === this.hour) return;
    this.hour = hour;
    this.beam.setHour(hour);
  }
  /** Launch-point metres north and east, and height above NAVD 88, in the area's own frame. */
  place(n: number, e: number, z: number): Vec3 {
    return [e + this.site.city!.east, n + this.site.city!.north, z];
  }
  /** A camera at a place, looking along a heading and down by a pitch (radians). */
  aim(eye: Vec3, yaw: number, pitch: number, lens: [number, number], distance: number): Shot {
    const [s, c, sp, cp] = [Math.sin(yaw), Math.cos(yaw), Math.sin(pitch), Math.cos(pitch)];
    const forward: Vec3 = [s * cp, c * cp, -sp];
    return { eye, forward, right: [c, -s, 0], up: [s * sp, c * sp, cp], lens, distance, focus: eye.map((v, i) => v + forward[i] * distance) as Vec3 };
  }
  /** Draw a shot and copy it over a rectangle of a 2D canvas. */
  paint(target: CanvasRenderingContext2D, shot: Shot, w: number, h: number, follow: boolean) {
    const { canvas } = this.beam.gl;
    if (canvas.width < w || canvas.height < h) {
      canvas.width = Math.max(canvas.width, w);
      canvas.height = Math.max(canvas.height, h);
    }
    this.beam.stream(shot, this.wake);
    this.beam.draw(shot, 0, w, h, follow);
    target.drawImage(canvas as HTMLCanvasElement, 0, 0, w, h, 0, 0, w, h);
  }
}

// The station flies at one site at a time.
let world: CityWorld | undefined,
  /** Whether the browser has no WebGL 2, which it does not get later: the station keeps its plain terrain. */
  plain = false;
/** The city round a site, loading it on first use; undefined where there is none or it cannot draw. */
export function cityWorld(site: FieldSite, wake: () => void) {
  if (!site.city || plain) return undefined;
  if (world?.site.city !== site.city) {
    if (world?.site.city?.window.area === site.city.window.area) world.site = site;
    else {
      world?.beam.gl.getExtension("WEBGL_lose_context")?.loseContext();
      try {
        world = new CityWorld(site, wake);
      } catch {
        plain = true;
        return undefined;
      }
    }
  }
  return world!.failed ? undefined : world;
}

/** The station map's 3D view of a city, in the place of its plain terrain. */
export class CityView extends MapCamera {
  declare world: CityWorld;
  declare shot: Shot;
  constructor(world: CityWorld) {
    super();
    this.world = world;
    this.site = world.site;
  }
  override camera(n: number, e: number, px: number, w: number, h: number) {
    super.camera(n, e, px, w, h);
    // At this distance a metre at the centre covers px pixels, as the map's zoom asks.
    const distance = (LENS * w) / (2 * px),
      yaw = (this.bearing * Math.PI) / 180,
      pitch = ((90 - this.pitch) * Math.PI) / 180;
    const centre = this.world.place(n, e, this.z);
    const { forward } = this.world.aim(centre, yaw, pitch, [LENS, LENS], distance);
    const eye = centre.map((v, i) => v - forward[i] * distance) as Vec3;
    this.shot = this.world.aim(eye, yaw, pitch, [LENS, (LENS * w) / h], distance);
  }
  override project(n: number, e: number, z: number): [number, number] {
    const { eye, right, up, forward, distance } = this.shot;
    const v = this.world.place(n, e, z).map((c, i) => c - eye[i]);
    const along = (axis: Vec3) => v[0] * axis[0] + v[1] * axis[1] + v[2] * axis[2];
    // Points behind the camera are pushed far off screen rather than mirrored.
    const scale = (LENS * this.w) / 2 / Math.max(0.02 * distance, along(forward));
    return [this.w / 2 + along(right) * scale, this.h / 2 - along(up) * scale];
  }
  draw(target: CanvasRenderingContext2D) {
    const { width, height } = target.canvas;
    this.world.paint(target, this.shot, width, height, true);
  }
}
