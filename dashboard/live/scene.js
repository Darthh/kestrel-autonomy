import { missions, weather } from "./missions.mjs";
import { callsign, clock } from "./geography.mjs";
import { flightModel } from "./airframes.mjs";

const tau = Math.PI * 2;
export function drawRect(map, [s, w, n, e], kind) {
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
export function drawUncertainty(map, a, z) {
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
    const [x, y] = map.position(...a.e, z);
    c.beginPath();
    c.arc(x, y, 10, 0, tau);
    c.stroke();
  }
  c.restore();
}

// Exercise annotations are deterministic functions of the simulation clock.
// The same scene is drawn in local metres on the map and in the camera.
export function features(ctx, p, t, project, thermal = false) {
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
  if (["damage", "inspection", "turbine"].includes(k))
    for (let i = 0; i < (k === "turbine" ? 1 : 6); i++) {
      const [x, y] = project(
        s + (n - s) * (k === "turbine" ? 0.5 : 0.2 + 0.6 * (i % 2)),
        w + (e - w) * (k === "turbine" ? 0.5 : (1 + Math.floor(i / 2)) * 0.25)
      );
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
export function drawExercise(map) {
  const plan = map.plan;
  if (!plan) return;
  const c = map.ctx,
    time = map.state.t;
  c.save();
  const at = (n, e) => map.position(n, e);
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
        map.site.ground(n, e) <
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
        c.fillStyle = "#152635";
        c.strokeStyle = "#8cdeff";
        c.lineWidth = 2;
        c.fillRect(x - 20, y - 8, 40, 16);
        c.strokeRect(x - 20, y - 8, 40, 16);
        map.tag("DECK", x - 20, y + 14, "#8cdeff");
      }
      for (const ob of a.observations || []) map.tag("OBS " + ob.id, ...at(ob.n, ob.e), "#ffda74");
    }
  }
  c.restore();
}
export function drawCamera(canvas, feed, map, a, t) {
  const c = canvas.getContext("2d"),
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
      alt + map.site.baseHeight - (p.grid ? map.site.ground(n, e) : map.site.baseHeight)
    );
    const gain = h / (2 * height * Math.tan((40 * Math.PI) / 180));
    const view = (y, x) => [
      w / 2 + gain * ((x - e) * cs - (y - n) * sn),
      h / 2 - gain * ((y - n) * cs + (x - e) * sn),
    ];
    const [north, west] = map.site.atUV(0, 0),
      [south, east] = map.site.atUV(1, 1);
    c.save();
    c.translate(w / 2, h / 2);
    c.rotate(-angle);
    if (thermal) c.filter = "grayscale(1) invert(1) contrast(1.35)";
    if (image.complete && image.naturalWidth)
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
  c.fillStyle = "#0b131ae6";
  c.fillRect(0, 0, w, 42);
  c.fillRect(0, h - 36, w, 36);
  c.fillStyle = "#f3fcf9";
  c.font = "500 19px IBM Plex Mono, monospace";
  c.fillText(callsign(a.id) + "   " + feed.toUpperCase() + "   SYNTHETIC", 14, 28);
  c.fillText(clock(t), w - 86, 28);
  const hdg = ((Math.atan2(a.v[1], a.v[0]) * 180) / Math.PI + 360) % 360;
  c.fillText(
    Math.round(alt) +
      " m REL    " +
      (Math.round(hdg) % 360) +
      "°    " +
      weather[p.weather][0] +
      "    Visibility " +
      Math.round(visibility * 100) +
      "%",
    14,
    h - 11
  );
  c.restore();
}

import { TerrainView } from "./terrain.js";

// Local perspective camera. The mesh, deck and aircraft share the same
// north/east metres, reference height and projection.
let view;
function perspective(c, w, h, map, a, t, feed) {
  const [n, e, z] = a.p,
    deck = a.deck,
    maritime = !!deck,
    site = map.site;
  if (feed === "deck" && !deck) {
    c.fillStyle = "white";
    c.font = "22px Barlow";
    c.fillText("Select a ship exercise for deck view.", 30, 90);
    return;
  }
  const yaw =
    feed === "deck" ? 1.03 : Math.atan2(a.v[1], a.v[0]) + (feed === "chase" ? (map.orbit ?? 0.48) : 0);
  const pitch = feed === "deck" ? 0.36 : feed === "cockpit" ? 0.045 : 0.19,
    back = feed === "deck" ? 46 : feed === "chase" ? (a.airframe === "multirotor" ? 6.6 : 11.5) : 0;
  const sn = Math.sin(yaw),
    cs = Math.cos(yaw),
    sp = Math.sin(pitch),
    cp = Math.cos(pitch);
  const north = (feed === "deck" ? deck.n : n) - back * cs,
    east = (feed === "deck" ? deck.e : e) - back * sn;
  const up = feed === "deck" ? 20 : z + back * 0.23;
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
    const id = site.path + maritime;
    if (view.key !== id) {
      const surface = Object.create(site);
      if (maritime) surface.heightAtUV = () => site.baseHeight;
      view.setSite(surface);
      view.key = id;
    }
    const image = map.images.aerial.getElement() || map.cameraTexture;
    view.bearing = (yaw * 180) / Math.PI;
    view.pitch = 90 - (pitch * 180) / Math.PI;
    view.camera(north, east, 1, w, h);
    view.z = site.baseHeight + up;
    view.draw(image, image, false, { t, sea: maritime });
    c.drawImage(view.canvas, 0, 0, w, h);
  } catch {
    c.fillStyle = "white";
    c.font = "22px Barlow";
    c.fillText("WebGL unavailable. Select RGB.", 35, 90);
    return;
  }
  const project = ([y, x, u]) => {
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
          project([n, e, site.ground(n, e) - site.baseHeight + 1]).slice(0, 2)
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
  const faces = [];
  function face(points, color) {
    const flat = points.map(project);
    if (flat.some((p) => p[2] < 0.25)) return;
    faces.push({ flat, color, d: flat.reduce((s, p) => s + p[2], 0) / flat.length });
  }
  function box(X, Y, Z, dx, dy, dz, transform, colors) {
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
  if (maritime) {
    const vessel = (x, y, u) => [
      deck.n + y,
      deck.e + x,
      deck.heave + u + y * Math.sin((deck.roll * Math.PI) / 180) + x * Math.sin((deck.pitch * Math.PI) / 180),
    ];
    box(5, 0, -2, 18, 6, 2, vessel, metal);
    box(15, 0, 2, 4, 4, 2, vessel, metal);
    box(15, 0, 5, 3.5, 4.3, 1, vessel, metal);
    for (const y of [-2, 2]) box(0, y, 0.1, 3, 0.24, 0.06, vessel, ["#fff7cf"]);
    box(0, 0, 0.12, 0.25, 2, 0.05, vessel, ["#fff7cf"]);
  } else if (["mission-bay", "cuyamaca", "emerald", "hodges"].includes(map.plan.site)) {
    // Deterministic exercise props only, not a building or vegetation survey.
    for (let i = 0; i < 80; i++) {
      const y = 70 + ((i * 227) % 870),
        x = -500 + ((i * 469) % 1001);
      const base = site.ground(y, x) - site.baseHeight;
      if (map.plan.site === "mission-bay") {
        box(0, 0, 0, 5, 8, 4 + (i % 7), (u, v, q) => [y + u, x + v, base + q + 3], metal);
      } else {
        for (let j = 0; j < 5; j++) {
          const point = (k) => [y + 4 * Math.cos((tau * k) / 5), x + 4 * Math.sin((tau * k) / 5), base - 1];
          face([point(j), point(j + 1), [y, x, base + 7 + (i % 7)]], ["#1c3932", "#345b41", "#477149"][j % 3]);
        }
      }
    }
  }
  for (const { flat, color } of faces.sort((a, b) => b.d - a.d)) {
    c.beginPath();
    flat.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
    c.closePath();
    c.fillStyle = color;
    c.fill();
  }
  faces.length = 0;
  if (feed !== "cockpit" && !flightModel(c, a, t, [north, east, up], sn, cs, sp, cp)) {
    const [q, r, s, f] = a.attitude;
    const body = (x, y, up) => {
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
          const rotor = (x, y, u) =>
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
  for (const { flat, color } of faces.sort((a, b) => b.d - a.d)) {
    c.beginPath();
    flat.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
    c.closePath();
    c.fillStyle = color;
    c.fill();
  }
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
