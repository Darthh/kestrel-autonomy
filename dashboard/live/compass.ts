// The compass over the picture, and how one zooms and reads a map, the same in Ukraine Sim, V-BAT Sim and KestrelBeam.
// Headings are in radians, clockwise from north.
const WINDS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
/** Whole degrees from 0 to 359. */
const degrees = (yaw: number) => ((Math.round((yaw * 180) / Math.PI) % 360) + 360) % 360;
/** A heading as "134° SE". */
export const direction = (yaw: number) => `${String(degrees(yaw)).padStart(3, "0")}° ${WINDS[Math.round(degrees(yaw) / 45) % 8]}`;

/** CSS pixels from its top to its bottom. */
export const COMPASS = 52;
/** Degrees that it shows from end to end. */
const SPAN = 120;
/** Draw the compass round x for a camera that looks along `yaw`. A small triangle marks where the `nose` of the aircraft points. */
export function drawCompass(ctx: CanvasRenderingContext2D, x: number, top: number, width: number, yaw: number, nose?: number) {
  const half = width / 2,
    pixels = width / SPAN,
    heading = (yaw * 180) / Math.PI;
  /** Marks fade towards both ends. */
  const fade = (off: number) => clamp((half - Math.abs(off)) / (0.3 * half), 0, 1);
  ctx.save();
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.shadowBlur = 0;
  const shade = ctx.createLinearGradient(x - half, 0, x + half, 0);
  for (const [at, color] of [[0, "#0a0d1000"], [0.2, "#0a0d10b0"], [0.8, "#0a0d10b0"], [1, "#0a0d1000"]] as const) shade.addColorStop(at, color);
  ctx.fillStyle = shade;
  ctx.fillRect(x - half, top, width, 28);
  for (let d = Math.ceil((heading - SPAN / 2) / 5) * 5; d <= heading + SPAN / 2; d += 5) {
    const off = (d - heading) * pixels,
      to = ((d % 360) + 360) % 360,
      wind = to % 45 === 0;
    ctx.globalAlpha = fade(off);
    ctx.fillStyle = to ? "#fff" : "#ff8a5c";
    ctx.fillRect(x + off - 0.75, top + (d % 15 ? 23 : 19), 1.5, d % 15 ? 5 : 9);
    if (d % 15 || (!wind && width < 260)) continue; // a phone has room for the eight winds only
    ctx.font = `${wind ? 700 : 500} ${wind ? 14 : 11}px "IBM Plex Mono",monospace`;
    ctx.fillText(wind ? WINDS[to / 45] : String(to).padStart(3, "0"), x + off, top + 10);
  }
  if (nose !== undefined) {
    const off = Math.atan2(Math.sin(nose - yaw), Math.cos(nose - yaw)) * (180 / Math.PI) * pixels;
    ctx.globalAlpha = fade(off);
    triangle(ctx, x + off, top + 27, "#73d9ff");
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#0a0d10e0";
  ctx.fillRect(x - 38, top + 31, 76, 21);
  triangle(ctx, x, top + 27, "#fff");
  ctx.font = '600 13px "IBM Plex Mono",monospace';
  ctx.fillText(direction(yaw), x, top + 42);
  ctx.restore();
}
function triangle(ctx: CanvasRenderingContext2D, x: number, y: number, color: string) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.moveTo(x, y - 1);
  ctx.lineTo(x + 5, y + 7);
  ctx.lineTo(x - 5, y + 7);
  ctx.fill();
}

/** The viewing cone follows the camera, even when it looks away from the nose. */
export function drawCone(c: CanvasRenderingContext2D, mx: number, my: number, yaw: number, half: number, reach: number, pixel = 1) {
  c.save();
  c.shadowBlur = 0;
  const glow = c.createRadialGradient(mx, my, 0, mx, my, reach);
  glow.addColorStop(0, "#ffffffb0");
  glow.addColorStop(1, "#ffffff10");
  c.fillStyle = glow;
  c.strokeStyle = "#ffffffc0";
  c.lineWidth = pixel;
  c.beginPath();
  c.moveTo(mx, my);
  c.arc(mx, my, reach, yaw - half - Math.PI / 2, yaw + half - Math.PI / 2);
  c.closePath();
  c.fill();
  c.stroke();
  c.restore();
}

export function drawArrow(c: CanvasRenderingContext2D, mx: number, my: number, heading: number, pixel = 1) {
  c.save();
  c.translate(mx, my);
  c.rotate(heading);
  c.scale(pixel, pixel);
  c.beginPath();
  for (const [px, py] of [[0, -11], [8, 10], [0, 5.5], [-8, 10]]) c.lineTo(px, py);
  c.closePath();
  c.fillStyle = "#ff6a3d";
  c.strokeStyle = "#fff";
  c.lineWidth = 1.8;
  c.fill();
  c.stroke();
  c.restore();
}

/** What a map shows: its middle and its width, in metres. */
export interface MapView {
  size: number;
  x: number;
  y: number;
}
/** Zoom a map about a point that stays where it is, `u` widths right of the middle and `v` below it. The map stays on the
 *  `world`, as far as it is not larger. `tall` is its height by its width. */
export function zoomMap({ size, x, y }: MapView, by: number, u: number, v: number, least: number, world: [number, number], tall = 1): MapView {
  const next = clamp(size * by, least, world[0]),
    keep = (at: number, room: number) => clamp(at, -Math.max(0, room), Math.max(0, room));
  return { size: next, x: keep(x + u * (size - next), (world[0] - next) / 2), y: keep(y - v * (size - next), (world[1] - next * tall) / 2) };
}
/** What the wheel zooms by. */
export const wheeled = (e: WheelEvent) => Math.exp(clamp(e.deltaY * (e.deltaMode ? 30 : 1), -240, 240) * 0.0015);
/** A round distance about a quarter as wide as a map, for the line that shows its scale. */
export const measure = (size: number) => [10000, 5000, 2000, 1000, 500, 250, 100, 50].find((v) => v <= size / 3.5) ?? 20;
