import { W, H, D, SLICE, index, point, beams, RANGE } from "./exploration.mjs";
import { colors, callsign } from "./geography.mjs";

const free = "#225362",
  occupied = "#c7eaff",
  frontier = "#ff6a3d";
const palette = [
  "#3992ff",
  "#4ab0fc",
  "#50c8f1",
  "#68e7df",
  "#8eebc8",
  "#a6ecaf",
  "#d1f397",
  "#ede582",
  "#ffc562",
  "#ffaf4a",
];
const clamp = (x, lo, hi) => Math.max(lo, Math.min(x, hi));

function line(ctx, points, color, width, fill) {
  ctx.beginPath();
  for (const p of points) ctx.lineTo(...p);
  if (fill) {
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (color) {
    ctx.lineWidth = width;
    ctx.strokeStyle = color;
    ctx.stroke();
  }
}

function route(ctx, project, a, id, view) {
  const path = view === "truth" ? a.path : a.history.map((sample) => sample.pose);
  line(ctx, path.map(project), colors[id], 1.8);
  if (view === "shared" && a.route.length) {
    const path = [a.pose, ...a.route.map(point)].map(project);
    ctx.setLineDash([5, 4]);
    line(ctx, path, colors[id], 1.8);
    ctx.setLineDash([]);
    const [x, y] = path.at(-1);
    ctx.strokeRect(x - 4, y - 4, 8, 8);
  }
}

export function drawSlice(canvas, data) {
  const { grid, agents, view, cells, height } = data;
  const ctx = canvas.getContext("2d");
  const transform = ([x, y]) => [x * 10, y * 10];
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      const n = grid[index(x, y, height)];
      if (n === 0 && view !== "truth") continue;
      ctx.fillStyle = n > 0 ? occupied : free;
      ctx.fillRect(x * 10, y * 10, 9.5, 9.5);
    }
  if (height !== SLICE) return;
  ctx.fillStyle = frontier;
  for (const i of cells) {
    const [x, y] = transform(point(i));
    ctx.fillRect(x - 4, y - 4, 8, 8);
  }
  for (const [id, a] of agents) {
    route(ctx, transform, a, id, view);
    const [x, y] = transform(view === "truth" ? a.real : a.pose);
    ctx.beginPath();
    ctx.arc(x, y, 8, 0, 2 * Math.PI);
    ctx.fillStyle = colors[id];
    ctx.fill();
    ctx.strokeStyle = "#07090d";
    ctx.lineWidth = 3;
    ctx.stroke();
  }
}

function projection(canvas, camera) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight;
  const ratio = Math.min(devicePixelRatio || 1, 2);
  if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const sx = Math.sin(camera.yaw),
    cx = Math.cos(camera.yaw);
  const sy = Math.sin(camera.pitch),
    cy = Math.cos(camera.pitch);
  const span = W * Math.abs(cx) + H * Math.abs(sx);
  const rise = (W * Math.abs(sx) + H * Math.abs(cx)) * sy + (D - 2) * cy;
  const scale = camera.zoom * Math.min((w - 36) / span, (h - 84) / rise);
  const project = ([x, y, z]) => {
    x -= W / 2;
    y -= H / 2;
    return [
      w / 2 + camera.x + scale * (x * cx - y * sx),
      h / 2 + camera.y + scale * ((x * sx + y * cx) * sy - (z - D / 2) * cy),
    ];
  };
  const depth = ([x, y, z]) => (x * sx + y * cx) * cy + z * sy;
  return { ctx, project, depth, scale, sx, cx };
}

function floor({ ctx, project }, { grid, view, cells }) {
  const rect = (x, y, w, h, color, stroke = null) =>
    line(
      ctx,
      [
        [x, y, 1],
        [x + w, y, 1],
        [x + w, y + h, 1],
        [x, y + h, 1],
      ].map(project),
      stroke,
      1,
      color
    );
  rect(0, 0, W, H, "#0d1419", "#5c6f78");
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) if (grid[index(x, y)] < 0 || view === "truth") rect(x, y, 1, 1, "#16404b");
  for (let x = 2; x < W; x += 2) line(ctx, [project([x, 0, 1]), project([x, H, 1])], "#6a8a9740", 0.6);
  for (let y = 2; y < H; y += 2) line(ctx, [project([0, y, 1]), project([W, y, 1])], "#6a8a9740", 0.6);
  for (const i of cells) {
    const [x, y] = point(i);
    rect(x - 0.4, y - 0.4, 0.8, 0.8, frontier);
  }
  for (const x of [0, W])
    for (const y of [0, H]) {
      const base = project([x, y, 1]),
        top = project([x, y, D - 1]);
      line(ctx, [base, top], "#8694a077", 1);
      line(
        ctx,
        [
          [top[0] - 3, top[1]],
          [top[0] + 3, top[1]],
        ],
        "#8694a0",
        1
      );
    }
}

// Painter's order and face culling for a cutaway view of the voxel volume.
// The floor and roof are omitted from the surface layer in both rendering modes.
function voxels({ ctx, project, depth, sx, cx }, { grid }) {
  const fx = sx >= 0 ? 1 : 0,
    fy = cx >= 0 ? 1 : 0;
  const filled = (x, y, z) => x >= 0 && y >= 0 && x < W && y < H && z < D - 1 && grid[index(x, y, z)] > 0;
  const visible = [];
  for (let z = 1; z < D - 1; z++)
    for (let y = 0; y < H; y++)
      for (let x = 0; x < W; x++) {
        if (!filled(x, y, z)) continue;
        const a = !filled(x + 2 * fx - 1, y, z),
          b = !filled(x, y + 2 * fy - 1, z),
          top = !filled(x, y, z + 1);
        if (a || b || top) visible.push({ x, y, z, a, b, top, order: depth([x, y, z]) });
      }
  visible.sort((a, b) => a.order - b.order);
  for (const { x, y, z, a, b, top } of visible) {
    const face = (p, opacity) => line(ctx, p.map(project), "#041d294a", 0.5, palette[z - 1] + opacity);
    if (a)
      face(
        [
          [x + fx, y, z],
          [x + fx, y + 1, z],
          [x + fx, y + 1, z + 1],
          [x + fx, y, z + 1],
        ],
        "9c"
      );
    if (b)
      face(
        [
          [x, y + fy, z],
          [x + 1, y + fy, z],
          [x + 1, y + fy, z + 1],
          [x, y + fy, z + 1],
        ],
        "c0"
      );
    if (top)
      face(
        [
          [x, y, z + 1],
          [x + 1, y, z + 1],
          [x + 1, y + 1, z + 1],
          [x, y + 1, z + 1],
        ],
        "ff"
      );
  }
}

function cloud({ ctx, scale, project }, agents) {
  const s = clamp(scale * 0.16, 1.3, 3.5);
  for (const [, a] of agents)
    for (const p of a.map.cloud.values()) {
      if (p[2] < 1.07 || p[2] > D - 1.07) continue;
      const [x, y] = project(p);
      ctx.fillStyle = palette[Math.floor(p[2]) - 1];
      ctx.fillRect(x - s / 2, y - s / 2, s, s);
    }
}

function marker({ ctx, project }, a, id, view) {
  const color = colors[id],
    origin = view === "truth" ? a.real : a.pose;
  const [x, y] = project(origin);
  const ranges = a.history.at(-1).ranges;
  for (let i = 0; i < 96; i += 4) {
    const end = origin.map((v, k) => v + beams[i][k] * (ranges[i] < 0 ? RANGE : ranges[i]));
    line(ctx, [[x, y], project(end)], color + "52", 1);
  }
  line(ctx, [[x, y], project([origin[0], origin[1], 1])], color, 1);
  ctx.fillStyle = "#071118";
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(x, y, 8, 0, 2 * Math.PI);
  ctx.fill();
  ctx.stroke();
  for (const d of [-1, 1])
    line(
      ctx,
      [
        [x - 4, y + d * 4],
        [x + 4, y - d * 4],
      ],
      color,
      1.6
    );
  // Fan adjacent identifiers out around the launch pads.
  const dx = [-42, 42, 0][id],
    dy = id === 2 ? 25 : -24;
  line(
    ctx,
    [
      [x, y],
      [x + dx, y + dy],
    ],
    color,
    0.8
  );
  ctx.fillStyle = "#07090d";
  ctx.fillRect(x + dx - 25, y + dy - 9, 50, 18);
  ctx.fillStyle = color;
  ctx.textAlign = "center";
  ctx.font = '500 11px "IBM Plex Mono", monospace';
  ctx.fillText(callsign(id), x + dx, y + dy + 4);
}

export function drawVolume(canvas, data, camera) {
  const view = projection(canvas, camera);
  floor(view, data);
  if (data.solid) voxels(view, data);
  else cloud(view, data.agents);
  for (const [id, a] of data.agents) {
    route(view.ctx, view.project, a, id, data.view);
    marker(view, a, id, data.view);
  }
}

export function orbit(canvas, redraw) {
  const camera = {};
  function fit() {
    Object.assign(camera, { yaw: 0.42, pitch: 0.68, zoom: 1, x: 0, y: 0 });
  }
  fit();
  function rotate(x, y) {
    camera.yaw += x;
    camera.pitch = clamp(camera.pitch + y, 0.08, Math.PI / 2);
    redraw();
  }
  function zoom(factor) {
    camera.zoom = clamp(camera.zoom * factor, 0.6, 4);
    redraw();
  }
  let drag = null;
  canvas.onpointerdown = (e) => {
    canvas.setPointerCapture(e.pointerId);
    drag = [e.clientX, e.clientY];
  };
  canvas.onpointermove = (e) => {
    if (!drag || !canvas.hasPointerCapture(e.pointerId)) return;
    const dx = e.clientX - drag[0],
      dy = e.clientY - drag[1];
    drag = [e.clientX, e.clientY];
    if (e.shiftKey) {
      camera.x += dx;
      camera.y += dy;
      redraw();
    } else rotate(dx * 0.01, dy * 0.01);
  };
  canvas.onlostpointercapture = () => {
    drag = null;
  };
  canvas.onwheel = (e) => {
    e.preventDefault();
    zoom(Math.exp(-e.deltaY * 0.001));
  };
  canvas.onkeydown = (e) => {
    const key = {
      ArrowLeft: () => rotate(-0.12, 0),
      ArrowRight: () => rotate(0.12, 0),
      ArrowUp: () => rotate(0, 0.12),
      ArrowDown: () => rotate(0, -0.12),
      "+": () => zoom(1.2),
      "=": () => zoom(1.2),
      "-": () => zoom(1 / 1.2),
      Home: () => {
        fit();
        redraw();
      },
    };
    if (!Object.hasOwn(key, e.key)) return;
    e.preventDefault();
    key[e.key]();
  };
  new ResizeObserver(redraw).observe(canvas);
  return { camera, fit, zoom };
}
