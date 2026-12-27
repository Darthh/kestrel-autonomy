// What the V-BAT's mission adds to the picture: a Buk launcher, the rocket that hits it, and the scorched earth after that.
import { launcher } from "./buk.ts";
import { Shape } from "./shapes.ts";
import * as glsl from "./shaders/target.ts";
export * from "./shaders/target.ts";
import type { Paint } from "./shapes.ts";
import type { Program } from "./beam-scene.ts";
import type { Flight, Plains } from "./pilot-model.ts";

/** m/s of the rocket on its last stretch, how steeply it comes down in radians, and where from: launchers stand far to the west.
 *  The real one is about five times as fast, too quick to see. It is also drawn twice as large as it is. */
const FAST = 150,
  DIVE = 1.08,
  FROM = -1.2;
/** Seconds that the rocket is in the picture, and that its trail stays. */
const SEEN = 9,
  TRAIL = 3;

export const trailFragment = glsl.trailFragment({ TRAIL });

/** The HIMARS rocket, nose at the origin: 3.94 m long and 0.23 m wide, here twice that. */
function rocket() {
  const s = new Shape(),
    body: Paint = [0.5, 0.52, 0.44, 0.95];
  s.bar([-7.9, 0, 0], [-1.3, 0, 0], 0.23, body, 0.23, 10);
  s.bar([-1.3, 0, 0], [0, 0, 0], 0.23, body, 0.02, 10);
  for (const [y, z] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
    s.face([[-7.9, 0.2 * y, 0.2 * z], [-6.9, 0.2 * y, 0.2 * z], [-7.4, 0.95 * y, 0.95 * z], [-7.9, 0.95 * y, 0.95 * z]], body);
    s.face([[-1.9, 0.2 * y, 0.2 * z], [-1.4, 0.2 * y, 0.2 * z], [-1.7, 0.6 * y, 0.6 * z], [-1.9, 0.6 * y, 0.6 * z]], body);
  }
  return new Float32Array(s.data);
}

interface Mesh {
  vao: WebGLVertexArrayObject;
  count: number;
}
type Use = (p: Program) => void;
export class TargetScene {
  declare gl: WebGL2RenderingContext;
  declare programs: Record<"thing" | "mark" | "trail", Program>;
  declare buk: Mesh & { hull: number; bare: number };
  declare rocket: Mesh;
  declare bare: WebGLVertexArrayObject;
  constructor(gl: WebGL2RenderingContext, programs: TargetScene["programs"]) {
    Object.assign(this, { gl, programs });
    const { data, ...parts } = launcher();
    this.buk = { ...this.mesh(data), ...parts };
    this.rocket = this.mesh(rocket());
    this.bare = gl.createVertexArray();
  }
  private mesh(vertices: Float32Array<ArrayBuffer>): Mesh {
    const { gl } = this,
      vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    for (const [slot, size, offset] of [[0, 3, 0], [1, 3, 12], [2, 4, 24]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 40, offset);
    }
    return { vao, count: vertices.length / 10 };
  }
  /** The way the rocket comes, from the launcher up. */
  static way = [Math.sin(FROM) * Math.cos(DIVE), Math.cos(FROM) * Math.cos(DIVE), Math.sin(DIVE)];
  /** What is solid: the launcher, and the rocket on its last kilometres. */
  solid(f: Flight<Plains>, use: Use) {
    const { gl, programs } = this,
      { thing } = programs,
      strike = f.strike!,
      left = strike.left(f);
    use(thing);
    const put = (vao: WebGLVertexArrayObject, first: number, end: number, place: number[], ahead: number[]) => {
      // Model axes in the world: ahead, up and to the right.
      const flat = Math.hypot(ahead[0], ahead[1]),
        right = [ahead[1] / flat, -ahead[0] / flat, 0],
        up = [right[1] * ahead[2], -right[0] * ahead[2], right[0] * ahead[1] - right[1] * ahead[0]];
      gl.uniformMatrix3fv(thing.at("body"), false, [...ahead, ...up, ...right]);
      gl.uniform3fv(thing.at("place"), place);
      gl.bindVertexArray(vao);
      gl.drawArrays(gl.TRIANGLES, first, end - first);
    };
    const z = f.terrain.ground(strike.x, strike.y);
    gl.uniform1f(thing.at("burnt"), left <= 0 ? 1 : 0);
    // It stands along the slope of the ground.
    const { buk } = this,
      [s, c] = [Math.sin(strike.yaw), Math.cos(strike.yaw)],
      rise = (f.terrain.ground(strike.x + 3 * s, strike.y + 3 * c) - f.terrain.ground(strike.x - 3 * s, strike.y - 3 * c)) / 6,
      ahead = [s, c, rise].map((v) => v / Math.hypot(1, rise));
    put(buk.vao, 0, buk.hull, [strike.x, strike.y, z - (left <= 0 ? 0.12 : 0)], ahead);
    if (left <= 0) {
      // The hit lifts the turret off its ring, and the missiles are gone.
      const turn = strike.yaw + 0.7;
      put(buk.vao, buk.hull, buk.bare, [strike.x + 0.5, strike.y - 0.4, z - 0.75], [Math.sin(turn) * 0.94, Math.cos(turn) * 0.94, -0.34]);
      return;
    }
    put(buk.vao, buk.hull, buk.count, [strike.x, strike.y, z], ahead);
    if (left > SEEN) return;
    gl.uniform1f(thing.at("burnt"), 0);
    put(this.rocket.vao, 0, this.rocket.count, TargetScene.way.map((v, i) => [strike.x, strike.y, z + 1][i] + v * FAST * left), TargetScene.way.map((v) => -v));
  }
  /** Darken the earth round a place. Blending is on. */
  scorch(place: number[], spread: number[], use: Use) {
    const { gl } = this,
      { mark } = this.programs;
    // Alpha stays as it is: the camera reads from it what a surface is made of.
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    gl.bindVertexArray(this.bare);
    use(mark);
    gl.uniform3fv(mark.at("place"), place);
    gl.uniform4fv(mark.at("spread"), spread);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
  }
  /** What one sees through: scorched earth and the trail. Blending is on. */
  sheer(f: Flight<Plains>, use: Use) {
    const { gl, programs } = this,
      { trail } = programs,
      strike = f.strike!,
      since = -strike.left(f),
      hit = since >= 0,
      place = [strike.x, strike.y, f.terrain.ground(strike.x, strike.y)];
    this.scorch(place, hit ? [19, 0, 0.92, 1] : [5.8, 0, 0.6, 0.35], use);
    if (since > -SEEN && since < TRAIL) {
      use(trail);
      const away = FAST * Math.max(0, -since);
      gl.uniform3fv(trail.at("place"), place.map((v, i) => v + TargetScene.way[i] * (away + 8)));
      gl.uniform3fv(trail.at("along"), TargetScene.way.map((v) => v * 420));
      gl.uniform1f(trail.at("since"), since);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
    }
  }
}
