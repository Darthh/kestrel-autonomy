// The flight camera of KestrelBeam and Ukraine Sim. The station's survey and replay cameras still draw directly into their canvas.
import type { Vec3 } from "./beam-model.ts";
import type { Heat, Program, Shot } from "./beam-scene.ts";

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

const screen = `
out vec2 uv;
void main() {
  uv = vec2(gl_VertexID==1 ? 2. : 0., gl_VertexID==2 ? 2. : 0.);
  gl_Position = vec4(uv*2.-1.,0.,1.);
}`;

const highlights = `
in vec2 uv;
uniform sampler2D picture;
out vec4 color;
void main() {
  vec2 px = 1./vec2(textureSize(picture,0));
  vec3 bright = vec3(0.);
  for(int i=0;i<4;i++) {
    vec3 c = texture(picture,uv+(vec2(i&1,i>>1)*2.-1.)*px).rgb;
    // A single non-finite fragment would spread through the entire bloom pyramid.
    if (!any(isnan(c))) bright += clamp(c,0.,5.)*smoothstep(.76,1.1,max(c.r,max(c.g,c.b)));
  }
  color = vec4(bright*.25,1.);
}`;

const develop = `
in vec2 uv;
uniform sampler2D picture, depth, bright;
uniform mat3 previous;
uniform vec3 travel;
uniform float shutter;
uniform vec3 hot, cool; // from the camera: right, up and ahead to a jet's nozzle, and to where its gas has cooled
uniform vec2 heat;      // how thick it is, metres, and how hot
out vec4 color;
float metres(vec2 p) {
  return lens.w/(2.*texture(depth,p).r-1.-lens.z);
}
vec2 projectUV(vec3 p) { return .5+.5*lens.xy*p.xy/p.z; }

// Trace the reflected ray through the current depth image. Where it leaves the image, keep the HDR sky.
vec3 reflected(vec3 base,vec3 p) {
  vec3 dir = normalize(p);
  vec3 normal = vec3(axes[0].z,axes[1].z,axes[2].z);
  float angle = -dot(dir,normal);
  if (angle<.008 || angle>.85) return base;
  vec3 ray = reflect(dir,normal);
  ray.y += .012*(noise(vec2(uv.x*78.,uv.y*540.+seconds))-.5);
  float stepM = max(1.,p.z*.012);
  float t = stepM;
  for (int i=0;i<20;i++) {
    vec3 q = p+ray*t;
    vec2 at = projectUV(q);
    if (q.z<.1 || any(greaterThan(abs(at-.5),vec2(.5)))) break;
    float gap = q.z-metres(at);
    if (gap>0. && gap<stepM+3.) {
      vec4 hit = texture(picture,at);
      if (hit.a>.85) {
        float edge = max(abs(at.x-.5),abs(at.y-.5));
        float strength = (1.-smoothstep(.42,.5,edge))*pow(1.-angle,2.);
        return mix(base,hit.rgb,.72*strength);
      }
    }
    stepM *= 1.36;
    t += stepM;
  }
  return base;
}
// Hot gas bends the light that comes through it: where to look instead, as an offset on the picture.
vec2 shimmer() {
  vec3 ray = normalize(vec3((uv*2.-1.)/lens.xy,1.)), way = cool-hot;
  // The point of the jet's middle line that the ray comes nearest to.
  float a = dot(way,way), b = dot(way,ray), t = clamp((dot(hot,ray)*b-dot(hot,way))/max(a-b*b,1.e-4),0.,1.);
  vec3 p = hot+way*t;
  float off = length(p-ray*dot(p,ray)), wide = heat.x*(1.+2.*t);
  if (heat.y<=0. || p.z<.5 || off>2.*wide || metres(uv)<p.z-heat.x) return vec2(0.);
  float along = t*sqrt(a)/heat.x;
  vec2 cell = vec2(along*1.3-seconds*26.,dot(p-ray*dot(p,ray),vec3(1.))/heat.x*2.2);
  vec2 bend = vec2(noise(cell),noise(cell+37.))-.5;
  // The further behind the gas something lies, the more it wavers: the nozzle itself hardly does.
  return bend*heat.y*heat.x*.22*exp(-off*off/(wide*wide))*(1.-t)*clamp((metres(uv)-p.z)/40.,0.,1.)*lens.xy/p.z;
}
vec3 halo(float level) {
  vec2 r = exp2(level)*.7/vec2(textureSize(bright,0));
  return .25*(textureLod(bright,uv+r,level).rgb+textureLod(bright,uv-r,level).rgb
            +textureLod(bright,uv+vec2(r.x,-r.y),level).rgb+textureLod(bright,uv+vec2(-r.x,r.y),level).rgb);
}
void main() {
  vec4 pixel = texture(picture,uv+shimmer());
  vec3 p = vec3((uv*2.-1.)/lens.xy,1.)*metres(uv);
  // Alpha identifies the aircraft (0), water (.5), and all other surfaces (1).
  vec3 rgb = pixel.rgb;
  if (abs(pixel.a-.5)<.04) rgb = reflected(rgb,p);
  if (shutter>0. && pixel.a>.2) {
    vec3 before = (axes*p+travel)*previous;
    vec2 motion = (projectUV(before)-uv)*shutter;
    float lengthPx = length(motion*vec2(textureSize(picture,0)));
    if (before.z>0. && lengthPx>1.) {
      motion *= min(1.,16./lengthPx);
      vec3 sum = vec3(0.);
      for (int i=0;i<6;i++) {
        vec4 c = texture(picture,uv+motion*((float(i)+.5)/6.-.5));
        sum += c.a<.2 ? rgb : c.rgb;
      }
      rgb = mix(rgb,sum/6.,smoothstep(1.,3.,lengthPx)*.85);
    }
  }
  rgb += .23*halo(.8)+.2*halo(2.6);
  // Roll off bright lamps and sun glints without darkening the midtones.
  vec3 over = max(rgb-.79,0.);
  color = vec4(min(rgb,vec3(.79))+.21*over/(over+.21),1.);
}`;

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
