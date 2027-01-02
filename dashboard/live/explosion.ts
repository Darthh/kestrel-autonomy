// The explosion that Ukraine Sim, KestrelBeam and V-BAT Sim share: a burst, what goes up after it, dust, smoke and glowing splinters.
import type { Program } from "./beam-scene.ts";
import * as glsl from "./shaders/explosion.ts";

/** m/s at which the smoke rises, and metres to where it has thinned out. */
const RISE = 4.8,
  HEIGHT = 125;
/** Glowing splinters. */
const SPARKS = 110;

/** How large an explosion an aircraft of so many metres makes. The Buk's is 1. */
export const burst = (metres: number) => Math.min(1.5, Math.max(0.3, 0.28 * Math.sqrt(metres)));
/** How brightly it lights what is round it, so many seconds after it went off. */
export function shining(since: number) {
  if (since < 0) return 0;
  const flicker = 0.32 + 0.09 * Math.sin(since * 11) + 0.07 * Math.sin(since * 17.3);
  return [[0, 7], [1.3, 3.5], [2.6, 4.5]].reduce((sum, [at, power]) => sum + (since < at ? 0 : power * Math.exp((at - since) * 1.9)), flicker);
}

const fireVertex = glsl.fireVertex({ HEIGHT, RISE }),
  fireFragment = glsl.fireFragment({ HEIGHT, RISE });

/** The shaders, vertex and fragment. They read eye, axes, sun, seconds, project(), hash(), sunlight(), skylight(), clouded(p), ir, how warm
 *  the picture is, and shown(rgb, at), which makes the picture's colour of light from a point. `world` declares those that a scene lacks. */
export const blastShaders = (world: string) => ({ fire: [world + fireVertex, world + fireFragment], spark: [world + glsl.sparkVertex, world + glsl.sparkFragment] }) as const;

/** What goes off, and where. */
export interface Blast {
  at: number[];
  size: number;
  /** Seconds since. */
  since: number;
  /** Seconds after which it has burnt out. Without this it burns for as long as one looks. */
  life?: number;
  /** At sea. */
  wet?: boolean;
}
export class Explosion {
  declare gl: WebGL2RenderingContext;
  declare fire: Program;
  declare spark: Program;
  declare bare: WebGLVertexArrayObject;
  /** The last texture unit there is, which no scene uses. */
  declare unit: number;
  constructor(gl: WebGL2RenderingContext, programs: { fire: Program; spark: Program }) {
    Object.assign(this, { gl, ...programs, bare: gl.createVertexArray() });
    this.unit = gl.getParameter(gl.MAX_COMBINED_TEXTURE_IMAGE_UNITS) - 1;
    gl.activeTexture(gl.TEXTURE0 + this.unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 256, 256, 0, gl.RED, gl.UNSIGNED_BYTE, Uint8Array.from({ length: 65536 }, () => Math.random() * 256));
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.activeTexture(gl.TEXTURE0);
  }
  /** Over everything solid. `use` starts a program with the scene's own uniforms, and `drift` is the wind, m/s to the east and north. */
  draw({ at: place, size, since, life = 0, wet = false }: Blast, use: (p: Program) => void, drift: number[] = [1.2, 0.5]) {
    const { gl, fire, spark } = this,
      set = ({ at }: Program) => {
        gl.uniform3fv(at("place"), place);
        gl.uniform1f(at("since"), since);
        gl.uniform1f(at("size"), size);
      };
    // More wind than this would lay the smoke flat on the ground.
    const calm = Math.min(1, 3.5 / Math.hypot(...drift, 0.1));
    gl.bindVertexArray(this.bare);
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    // Both give their light as it is, over what the smoke lets through. Alpha stays: the camera reads from it what a surface is made of.
    gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE);
    gl.enable(gl.CULL_FACE);
    gl.cullFace(gl.FRONT);
    use(fire);
    set(fire);
    gl.uniform1i(fire.at("puffs"), this.unit);
    gl.uniform1f(fire.at("life"), life);
    gl.uniform1f(fire.at("wet"), Number(wet));
    gl.uniform1f(fire.at("power"), shining(since) * (life ? Math.max(0, 1 - since / life) : 1));
    gl.uniform2f(fire.at("drift"), drift[0] * calm, drift[1] * calm);
    gl.drawArrays(gl.TRIANGLES, 0, 36);
    gl.cullFace(gl.BACK);
    gl.disable(gl.CULL_FACE);
    if (since < 5.5) {
      gl.blendFuncSeparate(gl.ONE, gl.ONE, gl.ZERO, gl.ONE);
      use(spark);
      set(spark);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, SPARKS);
    }
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }
}
