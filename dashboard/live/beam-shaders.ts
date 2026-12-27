// Lighting, sky and haze are shared by every KestrelBeam pass, like Ukraine Sim's shaders.
import { daylight, materials, shadows, skylight } from "./lighting.ts";
import { wear } from "./shaders/airframe.ts";
import * as glsl from "./shaders/beam.ts";
export * from "./shaders/beam.ts";

/** For an area of so many metres east to west and north to south, whose photo comes in tiles of 1 km. */
export const common = ([width, height]: readonly [number, number]) =>
  glsl.common({ halfWide: (width / 2).toFixed(1), halfHigh: (height / 2).toFixed(1), daylight: daylight() });
export const surface = glsl.surface({ skylight, shadows: shadows(), materials });
export const craftFragment = glsl.craftFragment({ wear });
