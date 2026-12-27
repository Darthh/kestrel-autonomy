// The light of KestrelBeam and Ukraine Sim: sun, sky, haze, shadows and scanned ground. Each world's own shaders declare what these
// read: eye, sun, axes, lens, noise(), the shadow maps with their matrices, seen(), how far off a point looks, and lit(), how much
// of the sun reaches it.
import { slanted } from "./photo-layers.ts";
import * as glsl from "./shaders/lighting.ts";
export { materials, skyFragment, skyVertex, skylight } from "./shaders/lighting.ts";

/** By the height of the sun: how bright it and the sky are, and the colour of the air. `night` is the light when the sun is gone. */
export const daylight = (night = "vec3(.1,.115,.165)") => glsl.daylight({ night });
/** The share of sunlight at a point, from a sharp map round the view and a wide one. The two are how far, as a share of the maps' depth,
 *  a thing must stand in front of the point to shade it. */
export const shadows = (close = ".00022", wide = ".0007") => glsl.shadows({ close, wide });

/** A shadow map on a texture unit, and how to draw one. */
export function shadowMap(gl: WebGL2RenderingContext, unit: number, size: number) {
  gl.activeTexture(gl.TEXTURE0 + unit);
  const depth = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, depth);
  gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, size, size);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE);
  for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, p, gl.LINEAR);
  for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, p, gl.CLAMP_TO_EDGE);
  const frame = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, depth, 0);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  return {
    frame,
    unit,
    size,
    cast(solids: () => void) {
      // The map cannot be read while it is being drawn.
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.viewport(0, 0, size, size);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(1.5, 3);
      solids();
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, depth);
    },
  };
}
export type ShadowMap = ReturnType<typeof shadowMap>;

/** Fetch the sky and the scans of asphalt, grass and sand for two texture units. `arrived` gets the name of each once it can be used. */
export async function surfaces(gl: WebGL2RenderingContext, units: { hdr: number; detail: number }, arrived: (name: "hdr" | "detail") => void) {
  const read = async (name: string, bytes: number) => {
    const response = await fetch("assets/flight/" + name + ".bin");
    if (!response.ok) throw new Error(`Could not load ${name}.bin (${response.status})`);
    const data = await response.arrayBuffer();
    if (data.byteLength !== bytes) throw new Error("Incomplete " + name + " texture");
    return data;
  };
  // What a page does to its own pictures as it uploads them must not touch these.
  const raw = (upload: () => void) => {
    const flipped = gl.getParameter(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    upload();
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, flipped);
  };
  const sky = async () => {
    const pixels = new Uint32Array(await read("sky", 5592320));
    gl.activeTexture(gl.TEXTURE0 + units.hdr);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texStorage2D(gl.TEXTURE_2D, 8, gl.RGB9_E5, 2048, 512);
    let offset = 0;
    for (let level = 0; level < 8; level++) {
      const w = 2048 >> level, h = 512 >> level;
      raw(() => gl.texSubImage2D(gl.TEXTURE_2D, level, 0, 0, w, h, gl.RGB, gl.UNSIGNED_INT_5_9_9_9_REV, pixels, offset));
      offset += w * h;
    }
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    arrived("hdr");
  };
  const ground = async () => {
    const pixels = new Uint8Array(await read("ground", 3 * 512 * 512 * 4));
    gl.activeTexture(gl.TEXTURE0 + units.detail);
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
    raw(() => gl.texImage3D(gl.TEXTURE_2D_ARRAY, 0, gl.RGBA8, 512, 512, 3, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels));
    gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
    gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    slanted(gl, gl.TEXTURE_2D_ARRAY);
    arrived("detail");
  };
  await Promise.all([sky(), ground()]);
}
