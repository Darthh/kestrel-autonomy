import { daylight, materials, shadows, skylight } from "./lighting.ts";
import { CELLS, HALF, TILES, WIDTH } from "./pilot-model.ts";
import * as glsl from "./shaders/pilot.ts";
export * from "./shaders/pilot.ts";

export const common = glsl.common({ TILES, WIDTH, CELLS, FAR: HALF - 700, RIM: HALF - 1, daylight: daylight("vec3(.27,.31,.42)") });
/** How the light falls, for fragment shaders only. */
export const surface = glsl.surface({ skylight, shadows: shadows(".0003", ".00035"), materials });
export const landVertex = glsl.landVertex({ CELLS });
export const grassVertex = glsl.grassVertex({ INSIDE: HALF - 10 });
