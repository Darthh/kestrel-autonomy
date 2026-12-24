// Ground photos in square tiles that come and go as a camera moves. KestrelBeam and the Drone Simulator both draw from these.

/** The sizes each photo is kept in, each half the one before. */
const MIPS = 8;

/** Room for `count` photos of `size` pixels a side on one texture unit. */
export function photoLayers(gl: WebGL2RenderingContext, unit: number, size: number, count: number) {
  gl.activeTexture(gl.TEXTURE0 + unit);
  gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
  gl.texStorage3D(gl.TEXTURE_2D_ARRAY, MIPS, gl.RGBA8, size, size, count);
  gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  for (const p of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, p, gl.CLAMP_TO_EDGE);
  slanted(gl, gl.TEXTURE_2D_ARRAY);
}

/** Keep the bound photo sharp where it is seen at a low angle, as the ground far off is. */
export function slanted(gl: WebGL2RenderingContext, target: GLenum) {
  const aniso = gl.getExtension("EXT_texture_filter_anisotropic");
  if (aniso) gl.texParameterf(target, aniso.TEXTURE_MAX_ANISOTROPY_EXT, 8);
}

/** Put a photo into one layer. The graphics card works out its smaller sizes, each from the one before. */
export function putPhoto(gl: WebGL2RenderingContext, unit: number, index: number, photo: ImageBitmap) {
  gl.activeTexture(gl.TEXTURE0 + unit);
  const texture = gl.getParameter(gl.TEXTURE_BINDING_2D_ARRAY);
  gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, index, photo.width, photo.height, 1, gl.RGBA, gl.UNSIGNED_BYTE, photo);
  const ends = [gl.READ_FRAMEBUFFER, gl.DRAW_FRAMEBUFFER],
    halves = ends.map(() => gl.createFramebuffer());
  ends.forEach((end, i) => gl.bindFramebuffer(end, halves[i]));
  for (let level = 1; level < MIPS; level++) {
    ends.forEach((end, i) => gl.framebufferTextureLayer(end, gl.COLOR_ATTACHMENT0, texture, level - 1 + i, index));
    const [from, to] = [photo.width >> (level - 1), photo.width >> level];
    gl.blitFramebuffer(0, 0, from, from, 0, 0, to, to, gl.COLOR_BUFFER_BIT, gl.LINEAR);
  }
  ends.forEach((end) => gl.bindFramebuffer(end, null));
  for (const half of halves) gl.deleteFramebuffer(half);
  photo.close();
}
