// The flight camera of KestrelBeam and Ukraine Sim. The station's survey and replay cameras still draw directly into their canvas.
import type { Vec3 } from "./beam-model.ts";
import type { Heat, Program, Shot } from "./beam-scene.ts";
import { develop, highlights, screen } from "./shaders/effects.ts";

/** What this camera films. */
export interface Filmed {
  gl: WebGL2RenderingContext;
  /** A phone: no high dynamic range and no multisampling. */
  small: boolean;
  compile: (vertex: string, fragment: string) => Program;
  /** Half-widths to clip space, across and up, then what turns depth into clip space. */
  lens: Float32Array | number[];
  waveTime: number;
  heat: Heat[];
}

export class BeamCamera {
  declare scene: Filmed;
  declare extract: Program;
  declare finish: Program;
  declare frame: WebGLFramebuffer;
  declare bloom: WebGLFramebuffer;
  declare picture: WebGLTexture;
  declare depth: WebGLTexture;
  declare bright: WebGLTexture;
  private samples?: WebGLFramebuffer;
  private buffers: WebGLRenderbuffer[] = [];
  private width = 0;
  private height = 0;
  private last?: Parameters<BeamCamera["draw"]>[0];

  constructor(scene: Filmed) {
    this.scene = scene;
    const { gl } = scene;
    this.extract = scene.compile(screen, highlights);
    this.finish = scene.compile(screen, develop);
    this.frame = gl.createFramebuffer();
    this.bloom = gl.createFramebuffer();
    this.picture = gl.createTexture();
    this.depth = gl.createTexture();
    this.bright = gl.createTexture();
    for (const { program, at } of [this.extract, this.finish]) {
      gl.useProgram(program);
      gl.uniform1i(at("picture"), 16);
      gl.uniform1i(at("depth"), 17);
      gl.uniform1i(at("bright"), 18);
    }
  }

  resize(w: number, h: number) {
    const { gl, small } = this.scene;
    const hdr = !small && !!gl.getExtension("EXT_color_buffer_float");
    const attach = (unit: number, texture: WebGLTexture, width: number, height: number, depth = false) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texImage2D(gl.TEXTURE_2D, 0, depth ? gl.DEPTH_COMPONENT24 : hdr ? gl.RGBA16F : gl.RGBA8,
        width, height, 0, depth ? gl.DEPTH_COMPONENT : gl.RGBA, depth ? gl.UNSIGNED_INT : hdr ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null);
      for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, depth ? gl.NEAREST : texture === this.bright ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, depth ? gl.NEAREST : gl.LINEAR);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, depth ? gl.DEPTH_ATTACHMENT : gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    };
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.frame);
    attach(16, this.picture, w, h);
    attach(17, this.depth, w, h, true);
    const complete = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.bloom);
    attach(18, this.bright, Math.max(1, w >> 2), Math.max(1, h >> 2));
    if (!complete || gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      throw new Error("Camera buffers are unavailable");
    }
    // Resolve both colour and depth. Multisampling the canvas alone cannot smooth off-screen geometry.
    if (this.samples) {
      gl.deleteFramebuffer(this.samples);
      this.samples = undefined;
      for (const buffer of this.buffers) gl.deleteRenderbuffer(buffer);
      this.buffers = [];
    }
    const format = hdr ? gl.RGBA16F : gl.RGBA8;
    if (!small && w * h <= 2600000 && [format, gl.DEPTH_COMPONENT24].every((type) =>
      gl.getInternalformatParameter(gl.RENDERBUFFER, type, gl.SAMPLES).includes(4))) {
      this.samples = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.samples);
      for (const [part, type] of [[gl.COLOR_ATTACHMENT0, format], [gl.DEPTH_ATTACHMENT, gl.DEPTH_COMPONENT24]]) {
        const buffer = gl.createRenderbuffer();
        this.buffers.push(buffer);
        gl.bindRenderbuffer(gl.RENDERBUFFER, buffer);
        gl.renderbufferStorageMultisample(gl.RENDERBUFFER, 4, type, w, h);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, part, gl.RENDERBUFFER, buffer);
      }
      if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        throw new Error("Multisample buffers are unavailable");
      }
    }
    this.width = w;
    this.height = h;
    this.last = undefined;
  }

  /** `film` draws the shot into a frame of the canvas's size. */
  draw(shot: Pick<Shot, "eye" | "right" | "up" | "forward" | "lens" | "aircraft">, dt: number, film: (target: WebGLFramebuffer) => void) {
    const { gl } = this.scene;
    const { width, height } = gl.canvas;
    if (width !== this.width || height !== this.height) this.resize(width, height);
    film(this.samples ?? this.frame);
    if (this.samples) {
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, this.frame);
      gl.blitFramebuffer(0, 0, width, height, 0, 0, width, height, gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT, gl.NEAREST);
    }
    gl.disable(gl.BLEND);
    gl.disable(gl.DEPTH_TEST);
    gl.bindFramebuffer(gl.FRAMEBUFFER, this.bloom);
    gl.viewport(0, 0, Math.max(1, width >> 2), Math.max(1, height >> 2));
    gl.useProgram(this.extract.program);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.activeTexture(gl.TEXTURE0 + 18);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.viewport(0, 0, width, height);
    const { program, at } = this.finish, old = this.last ?? shot;
    const travel = shot.eye.map((v, i) => v - old.eye[i]);
    const continuous = dt > 0 && old.aircraft && old.lens[0] === shot.lens[0] && Math.hypot(...travel) < 30;
    gl.useProgram(program);
    gl.uniformMatrix3fv(at("axes"), false, [...shot.right, ...shot.up, ...shot.forward]);
    gl.uniformMatrix3fv(at("previous"), false, [...old.right, ...old.up, ...old.forward]);
    gl.uniform3fv(at("travel"), travel);
    gl.uniform4fv(at("lens"), this.scene.lens);
    gl.uniform1f(at("seconds"), this.scene.waveTime);
    // shortcut: only the first jet shimmers, one's own; loop over them if formations should.
    const [jet] = this.scene.heat,
      seen = (p: Vec3) => [shot.right, shot.up, shot.forward].map((axis) => axis.reduce((sum, v, i) => sum + v * (p[i] - shot.eye[i]), 0));
    gl.uniform2f(at("heat"), jet?.wide ?? 0, jet?.power ?? 0);
    if (jet) for (const [name, p] of [["hot", jet.from], ["cool", jet.to]] as const) gl.uniform3fv(at(name), seen(p));
    gl.uniform1f(at("shutter"), continuous ? Math.min(.85, .013 / dt) : 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    this.last = shot;
  }
}
