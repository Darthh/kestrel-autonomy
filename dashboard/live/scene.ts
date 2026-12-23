import { missions, weather, params } from "./missions.ts";
import { callsign, clock, mgrs, colors } from "./geography.ts";
import { flightModel } from "./airframes.ts";
import type { FieldSite } from "./geography.ts";
import type { Plan } from "./missions.ts";
import type { EngineAgent } from "./recorder.ts";
import type { MapAgent, SurveyMap } from "./survey-map.ts";

/** Local north/east metres to screen x, y. */
export type Projection = (n: number, e: number) => [number, number];

const tau = Math.PI * 2;
const courseFor = (plan: Plan) =>
  (Number(params(window.KESTREL_PRESETS![missions[plan.id].source].text).ship_heading || 0) * Math.PI) / 180;
export function drawRect(map: SurveyMap, [s, w, n, e]: readonly number[], kind: string) {
  const c = map.ctx;
  c.save();
  if (kind === "measure") {
    map.path([
      [s, w],
      [n, e],
    ]);
    map.tag(Math.round(Math.hypot(n - s, e - w)) + " m", ...map.position(n, e), "white");
  } else {
    map.path(
      [
        [s, w],
        [n, w],
        [n, e],
        [s, e],
      ],
      true
    );
    c.fillStyle = "#ffd17626";
    c.fill();
  }
  c.strokeStyle = "#ffe091";
  c.lineWidth = 2;
  c.setLineDash([5, 4]);
  c.stroke();
  c.restore();
}
export function drawUncertainty(map: SurveyMap, a: Pick<EngineAgent, "P" | "e">, z: number) {
  const [nn, ne, ee] = a.P;
  const l = Math.sqrt(Math.max(nn, 1e-9)),
    u = ne / l,
    v = Math.sqrt(Math.max(0, ee - u * u));
  const c = map.ctx;
  c.save();
  map.path(
    Array.from({ length: 40 }, (_, i) => {
      const ca = 3 * Math.cos((tau * i) / 40),
        sa = 3 * Math.sin((tau * i) / 40);
      return [a.e[0] + ca * l, a.e[1] + ca * u + sa * v, z];
    }),
    true
  );
  c.fillStyle = "#62eedd3a";
  c.strokeStyle = "#adfff5";
  c.lineWidth = 1.3;
  c.fill();
  c.stroke();
  if (map.engineering) {
    const [x, y] = map.position(...(a.e as [number, number]), z);
    c.beginPath();
    c.arc(x, y, 10, 0, tau);
    c.stroke();
  }
  c.restore();
}

// Exercise annotations are deterministic functions of the simulation clock.
// The same scene is drawn in local metres on the map and in the camera.
function structurePosition([s, w, n, e]: readonly number[], i: number): [number, number] {
  return [s + (n - s) * (0.2 + 0.6 * (i % 2)), w + (e - w) * (1 + Math.floor(i / 2)) * 0.25];
}
export function features(ctx: CanvasRenderingContext2D, p: Plan, t: number, project: Projection, thermal = false) {
  const [s, w, n, e] = p.area,
    k = missions[p.id].effect;
  ctx.save();
  if (k === "fire") {
    for (let band = 0; band < 3; band++) {
      ctx.beginPath();
      for (let i = 0; i < 85; i++) {
        const a = (tau * i) / 84,
          f =
            (0.085 + Math.min(420, t) * 0.00034) *
            (1 - 0.26 * band) *
            (1 +
              0.15 * Math.sin(5 * a + t * 0.012) +
              0.06 * Math.sin(13 * a - t * 0.07) +
              0.07 * Math.cos(3 * a));
        const xyz = project(
          s + (n - s) * (0.57 + f * Math.sin(a)),
          w + (e - w) * (0.36 + Math.min(0.23, t / 1500) + 1.2 * f * Math.cos(a))
        );
        if (i) ctx.lineTo(...xyz);
        else ctx.moveTo(...xyz);
      }
      ctx.closePath();
      ctx.fillStyle = (thermal ? ["#ff4224", "#ffac26", "#fff4cf"] : ["#45180ea8", "#b32d0fbb", "#ff6d19a1"])[
        band
      ];
      ctx.strokeStyle = ["#ff6839", "#ffb145", "#fff1a2"][band];
      ctx.lineWidth = 1.6;
      ctx.fill();
      ctx.stroke();
    }
  }
  if ((["damage", "inspection", "turbine"] as (string | undefined)[]).includes(k))
    for (let i = 0; i < (k === "turbine" ? 1 : 6); i++) {
      const [x, y] =
        k === "turbine" ? project((s + n) / 2, (w + e) / 2) : project(...structurePosition(p.area, i));
      ctx.save();
      ctx.translate(x, y);
      ctx.strokeStyle = thermal ? "#ffcd4c" : "#fff1ba";
      ctx.lineWidth = 2;
      if (k === "turbine") {
        ctx.rotate(t * 0.45);
        for (let j = 0; j < 3; j++) {
          ctx.beginPath();
          ctx.moveTo(0, 0);
          ctx.lineTo(0, -22);
          ctx.stroke();
          ctx.rotate(tau / 3);
        }
      } else {
        ctx.strokeRect(-7, -7, 14, 14);
        if (k === "damage" && i % 2) {
          ctx.fillStyle = "#ff734a";
          ctx.fillRect(-5, -5, 10, 10);
        }
      }
      ctx.restore();
    }
  ctx.restore();
}
export function drawExercise(map: SurveyMap) {
  const plan = map.plan;
  if (!plan) return;
  const c = map.ctx,
    time = map.state.t;
  c.save();
  const at = (n: number, e: number) => map.position(n, e);
  const effect = missions[plan.id].effect;
  if (!map.planning && map.coverage && (map.flags.coverage || map.flags.effects)) {
    const { cells, dx, dy } = map.coverage;
    for (const b of cells) {
      const { n, e, seen } = b;
      let tint = "";
      if (map.flags.coverage && seen >= 0)
        tint =
          time - seen > 90 ? "#e3ad4e43" : b.visits > 1 || b.mask & (b.mask - 1) ? "#60b8ff70" : "#66eac654";
      if (
        map.flags.effects &&
        (effect === "flood" || effect === "shore") &&
        map.site.ground(n, e)! < // null (off the map) compares as 0
          (effect === "flood" ? 2 + Math.min(8, time / 25) : 1 + Math.sin(time / 40) * 1.5)
      )
        tint = "#4395ed85";
      if (!tint) continue;
      map.path(
        [
          [n - dy / 2, e - dx / 2],
          [n + dy / 2, e - dx / 2],
          [n + dy / 2, e + dx / 2],
          [n - dy / 2, e + dx / 2],
        ],
        true
      );
      c.fillStyle = tint;
      c.fill();
    }
  }
  if (map.flags.effects) features(c, plan, map.planning ? 0 : time, at);
  if (plan.priority) drawRect(map, plan.priority, "priority");
  if (map.measure) drawRect(map, map.measure, "measure");
  plan.marks.forEach(([n, e], i) => map.tag("M" + (i + 1), ...at(n, e), "#fff1bb"));
  if (!map.planning) {
    for (const a of map.state.agents) {
      if (a.deck) {
        const { n, e, heave } = a.deck;
        const [x, y] = map.position(n, e, heave + map.site.baseHeight);
        const course = courseFor(plan);
        const [bowX, bowY] = map.position(
          n + 10 * Math.cos(course),
          e + 10 * Math.sin(course),
          heave + map.site.baseHeight
        );
        c.save();
        c.translate(x, y);
        c.rotate(Math.atan2(bowY - y, bowX - x));
        c.fillStyle = "#152635";
        c.strokeStyle = "#8cdeff";
        c.lineWidth = 2;
        c.beginPath();
        c.moveTo(-13, -7);
        c.lineTo(15, -7);
        c.lineTo(24, 0);
        c.lineTo(15, 7);
        c.lineTo(-13, 7);
        c.closePath();
        c.fill();
        c.stroke();
        c.restore();
        map.tag("DECK", x + 13, y + 14, "#8cdeff");
      }
      if (a.route) {
        const points = [[...a.e, a.alt], ...a.route].map(([n, e, up]) => [n, e, up + map.site.baseHeight]);
        map.path(points);
        c.setLineDash([2, 5]);
        c.lineWidth = 2;
        c.strokeStyle = colors[a.id % colors.length];
        c.stroke();
        c.setLineDash([]);
      }
      for (const ob of a.observations || []) map.tag("OBS " + ob.id, ...at(ob.n, ob.e), "#ffda74");
    }
  }
  c.restore();
}
export function drawCamera(canvas: HTMLCanvasElement, feed: string, map: SurveyMap, a: MapAgent, t: number) {
  const c = canvas.getContext("2d")!,
    w = canvas.width,
    h = canvas.height,
    p = map.plan;
  c.save();
  c.fillStyle = "#0e181b";
  c.fillRect(0, 0, w, h);
  if (a.lost) {
    c.fillStyle = "#f9ba90";
    c.font = "23px Barlow";
    c.fillText("Signal unavailable", 24, 55);
    c.restore();
    return;
  }
  const [n, e, alt] = a.p,
    thermal = feed === "thermal";
  if (feed === "chase" || feed === "cockpit" || feed === "deck") {
    perspective(c, w, h, map, a, t, feed);
  } else {
    const image = map.images.aerial.getElement() || map.cameraTexture;
    const angle = Math.atan2(a.v[1], a.v[0]),
      cs = Math.cos(angle),
      sn = Math.sin(angle);
    const height = Math.max(
      8,
      alt + map.site.baseHeight - (p.grid ? map.site.ground(n, e)! : map.site.baseHeight)
    );
    const gain = h / (2 * height * Math.tan((40 * Math.PI) / 180));
    const view = (y: number, x: number): [number, number] => [
      w / 2 + gain * ((x - e) * cs - (y - n) * sn),
      h / 2 - gain * ((y - n) * cs + (x - e) * sn),
    ];
    const [north, west] = map.site.atUV(0, 0),
      [south, east] = map.site.atUV(1, 1);
    c.save();
    c.translate(w / 2, h / 2);
    c.rotate(-angle);
    if (thermal) c.filter = "grayscale(1) invert(1) contrast(1.35)";
    const city = cityWorld(map.site, () => map.invalidate());
    if (city?.ready) {
      // Straight down through the same 80 degree lens, over the real city.
      c.setTransform(1, 0, 0, 1, 0, 0);
      city.light(p.weather === "night" ? 20 : 15, t);
      const lens = 1 / Math.tan((40 * Math.PI) / 180);
      const eye = city.place(n, e, map.site.baseHeight + alt);
      city.paint(c, city.aim(eye, angle, Math.PI / 2, [(lens * h) / w, lens], height), w, h, false);
    } else if (image.complete && image.naturalWidth)
      c.drawImage(image, (west - e) * gain, (n - north) * gain, (east - west) * gain, (north - south) * gain);
    c.restore();
    features(c, p, t, view, thermal);
    for (const ob of a.observations || []) {
      const [x, y] = view(ob.n, ob.e);
      c.strokeStyle = "#ffe583";
      c.lineWidth = 3;
      c.strokeRect(x - 10, y - 10, 20, 20);
      c.fillStyle = "#ffeda0";
      c.font = "18px Barlow";
      c.fillText("OBS " + ob.id, x + 15, y);
    }
  }
  const visibility = weather[p.weather][1];
  c.fillStyle = p.weather === "night" ? "#09132990" : "rgba(212,226,235," + (1 - visibility) + ")";
  c.fillRect(0, 0, w, h);
  if (["snow", "rain"].includes(p.weather)) {
    c.fillStyle = "#ebf8ffa6";
    for (let i = 0; i < 80; i++)
      c.fillRect((i * 373 + t * 4) % w, (i * 971 + t * 67) % h, 2, p.weather === "snow" ? 3 : 11);
  }
  // Full-motion-video style overlay with the fields MISB ST 0601 metadata carries: sensor mode,
  // sensor position and frame centre (MGRS), height, slant range, field of view, UTC time.
  const hdg = ((Math.atan2(a.v[1], a.v[0]) * 180) / Math.PI + 360) % 360;
  const site = map.site,
    ground = p.grid ? site.ground(n, e) ?? site.baseHeight : site.baseHeight;
  const agl = alt + site.baseHeight - ground,
    grid = mgrs(...site.latLng(n, e), 4),
    nadir = feed === "rgb" || feed === "thermal";
  const three = (d: number) => String(Math.round(d) % 360).padStart(3, "0");
  c.fillStyle = "#000000b8";
  c.fillRect(0, 0, w, 40);
  c.fillRect(0, h - 58, w, 58);
  c.font = '500 17px "IBM Plex Mono", monospace';
  c.fillStyle = "#eaeaea";
  c.fillText(
    callsign(a.id) + "   " + (thermal ? "IR WHT" : nadir ? "EO" : feed.toUpperCase()) + (nadir ? "   NADIR" : "") + "   SYNTHETIC",
    14,
    27
  );
  c.textAlign = "right";
  c.fillText(new Date().toISOString().slice(11, 19) + "Z   T+" + clock(t), w - 14, 27);
  c.textAlign = "start";
  c.font = '500 14px "IBM Plex Mono", monospace';
  c.fillText("SENSOR " + grid + "   ALT " + Math.round(agl) + " M AGL   HDG " + three(hdg), 14, h - 34);
  c.fillText(
    nadir
      ? "FRAME CTR " + grid + "   SLANT " + Math.round(agl) + " M   FOV 111° × 80°"
      : weather[p.weather][0].toUpperCase() + "   VIS " + Math.round(visibility * 100) + "%",
    14,
    h - 13
  );
  if (nadir) {
    c.textAlign = "right";
    c.fillText(weather[p.weather][0].toUpperCase() + "   VIS " + Math.round(visibility * 100) + "%", w - 14, h - 13);
    c.textAlign = "start";
    // Reticle: open crosshair and a bracketed centre box.
    c.strokeStyle = "#eaeaeae0";
    c.lineWidth = 2;
    const cx = w / 2,
      cy = h / 2;
    c.beginPath();
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      c.moveTo(cx + dx * 14, cy + dy * 14);
      c.lineTo(cx + dx * 48, cy + dy * 48);
    }
    for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      c.moveTo(cx + sx * 84, cy + sy * 62);
      c.lineTo(cx + sx * 84, cy + sy * 78);
      c.lineTo(cx + sx * 68, cy + sy * 78);
    }
    c.stroke();
  }
  c.restore();
}

import { TerrainView } from "./terrain.ts";
import { cityWorld } from "./city-view.ts";

// Local perspective camera. The mesh, deck and aircraft share the same
// north/east metres, reference height and projection.
let view: TerrainView | undefined;
function perspective(
  c: CanvasRenderingContext2D,
  w: number,
  h: number,
  map: SurveyMap,
  a: MapAgent,
  t: number,
  feed: string
) {
  const [n, e, z] = a.p,
    deck = a.deck!, // read only for the deck feed or at sea, which both have one
    maritime = !!deck,
    site = map.site;
  if (feed === "deck" && !deck) {
    c.fillStyle = "white";
    c.font = "22px Barlow";
    c.fillText("Select a ship exercise for deck view.", 30, 90);
    return;
  }
  const course = maritime ? courseFor(map.plan) : 0;
  const yaw =
    feed === "deck" ? course - 0.55 : Math.atan2(a.v[1], a.v[0]) + (feed === "chase" ? (map.orbit ?? 0.48) : 0);
  const pitch = feed === "deck" ? 0.315 : feed === "cockpit" ? 0.045 : 0.19,
    back = feed === "deck" ? 37 : feed === "chase" ? (a.airframe === "multirotor" ? 5.35 : 9.6) : 0;
  const sn = Math.sin(yaw),
    cs = Math.cos(yaw),
    sp = Math.sin(pitch),
    cp = Math.cos(pitch);
  const north = (feed === "deck" ? deck.n : n) - back * cs,
    east = (feed === "deck" ? deck.e : e) - back * sn;
  const up = feed === "deck" ? 15 : z + back * 0.23;
  const city = maritime ? undefined : cityWorld(site, () => map.invalidate());
  if (city?.ready) {
    city.light(map.plan.weather === "night" ? 20 : 15, t);
    const eye = city.place(north, east, site.baseHeight + up);
    city.paint(c, city.aim(eye, yaw, pitch, [1.28, (1.28 * w) / h], 60 + 2 * up), w, h, false);
  } else {
    const horizon = h * 0.5 - w * 0.64 * Math.tan(pitch);
    const sky = c.createLinearGradient(0, 0, 0, Math.max(1, horizon));
    sky.addColorStop(0, "#70abe0");
    sky.addColorStop(1, "#c8d9df");
    c.fillStyle = sky;
    c.fillRect(0, 0, w, h);
    for (let i = 0; i < 12; i++) {
      const x = ((i * 317 + t * 1.9) % (w + 370)) - 180,
        y = horizon * (0.12 + ((0.17 * i) % 1));
      c.save();
      c.translate(x, y);
      c.scale(1, 0.14);
      const g = c.createRadialGradient(0, 0, 0, 0, 0, 160);
      g.addColorStop(0, "#ffffff55");
      g.addColorStop(1, "#ffffff00");
      c.fillStyle = g;
      c.fillRect(-160, -160, 320, 320);
      c.restore();
    }
    try {
      if (!view) {
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        view = new TerrainView(canvas, true);
        view.gl.clearColor(0, 0, 0, 0);
      }
      const id = site.key + maritime;
      if (view.key !== id) {
        const surface: FieldSite = Object.create(site);
        if (maritime) surface.heightAtUV = () => site.baseHeight;
        view.setSite(surface, !maritime && ["cuyamaca", "emerald", "hodges"].includes(map.plan.site));
        view.key = id;
      }
      const image = map.images.aerial.getElement() || map.cameraTexture;
      view.bearing = (yaw * 180) / Math.PI;
      view.pitch = 90 - (pitch * 180) / Math.PI;
      view.camera(north, east, 1, w, h);
      view.z = site.baseHeight + up;
      view.draw(image, image, false, { t, sea: maritime, deck, course, state: map.plan.sea });
      c.drawImage(view.canvas, 0, 0, w, h);
    } catch {
      c.fillStyle = "white";
      c.font = "22px Barlow";
      c.fillText("WebGL unavailable. Select RGB.", 35, 90);
      return;
    }
  }
  const project = ([y, x, u]: number[]): [number, number, number] => {
    const forward = (y - north) * cs + (x - east) * sn,
      right = (x - east) * cs - (y - north) * sn;
    const depth = forward * cp - (u - up) * sp,
      scale = (0.64 * w) / depth;
    return [w * 0.5 + right * scale, h * 0.5 - (forward * sp + (u - up) * cp) * scale, depth];
  };
  if (feed !== "deck") {
    const past = map.samplesForCamera || [];
    c.beginPath();
    let last = false;
    for (const point of past) {
      const [x, y, d] = project([point.n, point.e, point.alt]);
      if (point.lost || d < 0.5) {
        last = false;
        continue;
      }
      if (last) c.lineTo(x, y);
      else c.moveTo(x, y);
      last = true;
    }
    c.strokeStyle = "#30362d";
    c.lineWidth = 5;
    c.stroke();
    c.strokeStyle = "#d4e767";
    c.lineWidth = 2.5;
    c.stroke();
    if (!maritime && map.flags.effects) {
      const [s, west, northBound, eastBound] = map.plan.area;
      if (project([(s + northBound) * 0.5, (eastBound + west) * 0.5, 0])[2] > 12)
        features(c, map.plan, t, (n, e) =>
          project([n, e, site.ground(n, e)! - site.baseHeight + 1]).slice(0, 2) as [number, number]
        );
    }
    if (map.labels)
      for (const other of map.state.agents) {
        if (other.id === a.id || other.lost) continue;
        const [x, y, d] = project(other.p);
        if (d < 2 || y < 50 || y > h - 80) continue;
        c.fillStyle = "#14232ac9";
        c.fillRect(x - 8, y - 16, 146, 24);
        c.fillStyle = "#f4faff";
        c.font = "500 14px IBM Plex Mono,monospace";
        c.fillText(
          callsign(other.id) + "  " + Math.round(Math.hypot(other.p[0] - n, other.p[1] - e)) + " m",
          x,
          y
        );
      }
  }
  const faces: { flat: [number, number, number][]; color: string; d: number }[] = [];
  function face(points: number[][], color: string) {
    const flat = points.map(project);
    if (flat.some((p) => p[2] < 0.25)) return;
    faces.push({ flat, color, d: flat.reduce((s, p) => s + p[2], 0) / flat.length });
  }
  function box(
    X: number,
    Y: number,
    Z: number,
    dx: number,
    dy: number,
    dz: number,
    transform: (x: number, y: number, z: number) => number[],
    colors: string[]
  ) {
    const pts = Array.from({ length: 8 }, (_, i) =>
      transform(X + (i & 1 ? 1 : -1) * dx, Y + (i & 2 ? 1 : -1) * dy, Z + (i & 4 ? 1 : -1) * dz)
    );
    for (const [i, ids] of [
      [0, 1, 3, 2],
      [0, 4, 5, 1],
      [2, 3, 7, 6],
      [0, 2, 6, 4],
      [1, 5, 7, 3],
      [4, 6, 7, 5],
    ].entries())
      face(
        ids.map((j) => pts[j]),
        colors[i % colors.length]
      );
  }
  const metal = ["#354853", "#76878d", "#4d656e", "#314957", "#e9bc62", "#bdced0"];
  function paint() {
    for (const { flat, color } of faces.sort((a, b) => b.d - a.d)) {
      c.beginPath();
      flat.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
      c.closePath();
      c.fillStyle = color;
      c.fill();
    }
    faces.length = 0;
  }
  if (maritime) {
    // The local deck origin follows the replayed heave, pitch and roll. Keep
    // the deck camera astern of either ship as its course changes by scenario.
    const vessel = (x: number, y: number, u: number) => [
      deck.n + x * Math.cos(course) - y * Math.sin(course),
      deck.e + x * Math.sin(course) + y * Math.cos(course),
      deck.heave + u - y * Math.sin((deck.roll * Math.PI) / 180) + x * Math.sin((deck.pitch * Math.PI) / 180),
    ];
    const plate = (corners: number[][], color: string) =>
      face(
        corners.map((p) => vessel(...(p as [number, number, number]))),
        color
      );
    const rail = (x: number, y: number, z: number, dx: number, dy: number, dz: number, paint: string) => box(x, y, z, dx, dy, dz, vessel, [paint]);
    const rim = [
      [-12, -5],
      [-10, -6],
      [13, -6],
      [19, -4.8],
      [23, -2],
      [24, 0],
      [23, 2],
      [19, 4.8],
      [13, 6],
      [-10, 6],
      [-12, 5],
    ];
    const section = (i: number, z: number, scale: number) => [rim[i][0] * scale, rim[i][1] * scale, z];
    for (let i = 0; i < rim.length; i++) {
      const j = (i + 1) % rim.length;
      for (const [low, high, from, to, color] of [
        [-3.25, -2.8, 0.93, 0.96, "#a23e28"],
        [-2.8, -0.43, 0.96, 1, i < 5 ? "#173a4a" : "#244957"],
        [-0.43, -0.18, 1, 1, "#e27b36"],
        [-0.18, 0, 1, 1, "#d0dcdb"],
      ] as [number, number, number, number, string][]) {
        plate(
          [section(i, low, from), section(j, low, from), section(j, high, to), section(i, high, to)],
          color
        );
      }
    }
    paint();
    for (const side of [-1, 1])
      for (let i = -9; i < 10; i += 3) rail(i, 6 * side, -1.18, 0.26, 0.21, 0.83, "#192b31");
    paint();
    plate(
      rim.map(([x, y]) => [x, y, 0]),
      "#636f72"
    );
    paint();
    for (const y of [-5.35, 5.35]) rail(-1, y, 0.04, 9.4, 0.073, 0.02, "#f4c05e");
    for (let i = 0; i < 46; i++) {
      const p = (k: number, r: number) => [Math.cos((k * tau) / 46) * r, Math.sin((k * tau) / 46) * r, 0.06];
      plate([p(i, 4.2), p(i, 4.45), p(i + 1, 4.45), p(i + 1, 4.2)], "#f9f2cf");
    }
    for (const y of [-1.3, 1.3]) rail(0, y, 0.06, 2.1, 0.21, 0.02, "#fffae3");
    rail(0, 0, 0.06, 0.22, 1.3, 0.02, "#fffae3");
    for (const side of [-1, 1]) {
      for (let i = -9; i < 10; i += 3) {
        rail(i, 5.85 * side, 0.4, 0.045, 0.045, 0.4, "#dae3e4");
      }
      rail(0, 5.85 * side, 0.81, 9, 0.044, 0.044, "#ebeeee");
    }
    paint();
    const cabin = ["#3c535e", "#dbdfdd", "#c5cfcf", "#98adb4", "#dce4e6", "#f1f2ed"];
    box(13, 0, 1.62, 4.7, 4.4, 1.62, vessel, cabin);
    paint();
    for (let i = -3; i <= 3; i++) rail(8.26, i * 1.1, 2.07, 0.055, 0.38, 0.39, "#233e4b");
    const nearSide = Math.sign((east - deck.e) * Math.cos(course) - (north - deck.n) * Math.sin(course)) || 1;
    for (let i = 10; i < 17; i += 2) rail(i, nearSide * 4.43, 2.07, 0.55, 0.05, 0.39, "#344d59");
    box(13, 0, 3.38, 5, 4.65, 0.18, vessel, cabin);
    paint();
    box(13.4, 0, 4.67, 3.45, 3.87, 1.16, vessel, cabin);
    paint();
    for (let i = -3; i <= 3; i++) rail(9.9, i * 1.06, 4.85, 0.058, 0.45, 0.61, "#162f3e");
    for (const side of [-1, 1]) {
      if (side === nearSide)
        for (let i = 11; i < 17; i++) rail(i, side * 3.91, 4.85, 0.43, 0.05, 0.61, "#254454");
      rail(13.4, 4 * side, 3.75, 3.6, 0.12, 0.14, "#ef7c33");
      rail(14.2, 2.5 * side, 6.65, 0.57, 0.37, 0.82, "#3a4a51");
    }
    box(13.4, 0, 5.95, 3.7, 4.24, 0.15, vessel, cabin);
    rail(12, 0, 8, 0.1, 0.11, 2.12, "#dbdfdc");
    rail(12, 0, 8.5, 0.08, 1.82, 0.075, "#d4ddda");
    rail(12, 0, 9.85, 0.12, 0.84, 0.12, "#f0f2ef");
  } else if (map.flags.effects && missions[map.plan.id].effect === "damage") {
    // Only the earthquake exercise adds structures. Keep them at the six
    // scenario markers as the area is moved or resized in Plan.
    for (let i = 0; i < 6; i++) {
      const [y, x] = structurePosition(map.plan.area, i);
      const base = site.ground(y, x)! - site.baseHeight;
      const local = (u: number, v: number, q: number) => [y + u, x + v, base + q];
      const floors = i % 2 ? 1 : 3;
      const walls = ["#635e52", "#d2c6ab", "#b1a387", "#9d937e", "#c8bda4", "#7b7568"];
      box(0, 0, 1.5 * floors - 1, 5, 8, 1.5 * floors + 1, local, walls);
      box(0, 0, 3 * floors, 5.25, 8.25, 0.24, local, i % 2 ? ["#a85737"] : ["#6a7474"]);
      for (let j = 0; j < floors; j++) {
        const z = 1.6 + 3 * j;
        for (let k = -6; k <= 6; k += 3)
          box(Math.sign(north - y) * 5, k, z, 0.05, 0.83, 0.68, local, ["#364451"]);
        for (let k = -3; k <= 3; k += 3)
          box(k, Math.sign(east - x) * 8, z, 0.83, 0.05, 0.68, local, ["#364451"]);
      }
    }
  }
  paint();
  if (feed !== "cockpit" && !flightModel(c, a, t, [north, east, up], sn, cs, sp, cp, map.airborne(a.p))) {
    const [q, r, s, f] = a.attitude;
    const body = (x: number, y: number, up: number) => {
      const z = -up;
      return [
        n + (1 - 2 * (s * s + f * f)) * x + 2 * (r * s - q * f) * y + 2 * (r * f + q * s) * z,
        e + 2 * (r * s + q * f) * x + (1 - 2 * (r * r + f * f)) * y + 2 * (s * f - q * r) * z,
        a.p[2] - 2 * (r * f - q * s) * x - 2 * (s * f + q * r) * y - (1 - 2 * (r * r + s * s)) * z,
      ];
    };
    const wing = a.airframe !== "multirotor";
    box(0, 0, 0, wing ? 1.05 : 0.43, 0.19, 0.16, body, metal);
    box(0.21, 0, 0.14, 0.2, 0.145, 0.055, body, ["#39464d", "#98adb2", "#53676e"]);
    box(-0.25, 0, 0.15, 0.12, 0.17, 0.04, body, ["#dd9852", "#f4c781"]);
    box(0.33, 0, -0.18, 0.085, 0.09, 0.077, body, ["#1e282e", "#394657"]);
    if (wing) {
      box(0.18, 0, 0, 0.26, 1.7, 0.045, body, metal);
      box(-0.91, 0, 0.08, 0.17, 0.62, 0.055, body, metal);
      box(-0.93, 0, 0.23, 0.13, 0.04, 0.21, body, metal);
    } else
      for (const i of [-1, 1])
        for (const j of [-1, 1]) {
          box(i * 0.48, j * 0.35, 0, 0.06, 0.39, 0.06, body, metal);
          box(i * 0.3, 0, 0, 0.3, 0.07, 0.06, body, metal);
          const rotor = (x: number, y: number, u: number) =>
            body(
              0.48 * i + x * Math.cos(t * 8) - y * Math.sin(t * 8),
              0.7 * j + x * Math.sin(t * 8) + y * Math.cos(t * 8),
              0.11 + u
            );
          box(0.48 * i, 0.7 * j, 0.08, 0.075, 0.075, 0.06, body, metal);
          box(0, 0, 0, 0.4, 0.04, 0.02, rotor, ["#293337", "#f7bb54"]);
          for (let k = 0; k < 20; k++) {
            const p = (tau * k) / 20,
              q = (tau * (k + 1)) / 20;
            face(
              [
                rotor(0, 0, 0.019),
                rotor(0.39 * Math.cos(p), 0.39 * Math.sin(p), 0.019),
                rotor(0.39 * Math.cos(q), 0.39 * Math.sin(q), 0.019),
              ],
              "#1e303547"
            );
          }
        }
  }
  paint();
  if (feed === "cockpit") {
    c.font = "500 15px IBM Plex Mono,monospace";
    c.fillStyle = "#efffcf";
    c.shadowColor = "#142821";
    c.shadowBlur = 3;
    for (let i = -3; i <= 3; i++) {
      const x = w * 0.5 + i * w * 0.085;
      const bearing = (Math.round((yaw * 180) / Math.PI) + 360 + i * 10) % 360;
      c.fillText(String(bearing).padStart(3, "0"), x - 12, 74);
      c.fillRect(x, 80, 2, 7);
    }
    c.fillText(Math.hypot(...a.v).toFixed(1) + " m/s", 36, h / 2);
    c.fillText(Math.round(z) + " m", w - 110, h / 2);
    c.strokeStyle = "#dafccf";
    c.lineWidth = 2;
    for (const i of [-1, 1]) {
      c.beginPath();
      c.moveTo(w / 2 + 18 * i, h / 2);
      c.lineTo(w / 2 + 78 * i, h / 2);
      c.stroke();
    }
  }
}
