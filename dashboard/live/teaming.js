import { clock, colors, FieldSite } from "./geography.mjs";
import { sites } from "./missions.mjs";
import { assignment, bridge, energy, home, radioRange, roles, WildfireTeam } from "./teaming.mjs";

const $ = (id) => document.getElementById(id);
const query = new URLSearchParams(location.search);
const site = Object.hasOwn(sites, query.get("site")) ? query.get("site") : "cuyamaca";
const seed = /^\d{1,6}$/.test(query.get("seed")) ? Number(query.get("seed")) : 1;
const observer = { west: { x: 340, y: 440 }, ridge: { x: 930, y: 830 }, east: { x: 1510, y: 260 } };
const canvas = $("map");
const ctx = canvas.getContext("2d");
let team = new WildfireTeam(seed);
let selected = 0;
let atlas;
let playing = false;
let shown = 0;
let previous = 0;
let credit = 0;

$("site").textContent = sites[site] + " · Wildfire response";
$("limits").textContent = "Seed " + seed + " · This independent exercise uses the selected map, a six-aircraft training roster, straight-line motion and illustrative battery and radio models. The survey and reports are synthetic.";

// The same north-up survey atlas as Command. The display still works on a grid
// if the image or elevation data are unavailable.
async function backdrop() {
  const field = await FieldSite.load(site);
  const image = new Image();
  image.src = field.path + "aerial.webp";
  await image.decode();
  const [north, west] = field.atUV(0, 0);
  const [south, east] = field.atUV(1, 1);
  atlas = { image, north, west, south, east };
  $("credit").textContent = "USGS NAIP Plus";
  draw();
}

function draw() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (!w || !h) return;
  const dpr = Math.min(devicePixelRatio, 2);
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const scale = Math.min(w / 2050, h / 1410);
  const X = (x) => w / 2 + (x - 820) * scale;
  const Y = (y) => h / 2 - (y - 530) * scale;
  const small = w < 480;
  ctx.clearRect(0, 0, w, h);
  if (atlas) {
    const { image, north, west, south, east } = atlas;
    ctx.globalAlpha = 0.54;
    ctx.drawImage(image, X(west), Y(north), (east - west) * scale, (north - south) * scale);
    ctx.globalAlpha = 1;
  }
  const line = (a, b, color, width = 1, dash = []) => {
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.moveTo(X(a.x), Y(a.y));
    ctx.lineTo(X(b.x), Y(b.y));
    ctx.stroke();
    ctx.setLineDash([]);
  };
  const dot = (p, size, color, fill = true) => {
    ctx.beginPath();
    ctx.arc(X(p.x), Y(p.y), size, 0, Math.PI * 2);
    ctx.lineWidth = 1.3;
    if (fill) {
      ctx.fillStyle = color;
      ctx.fill();
    } else {
      ctx.strokeStyle = color;
      ctx.stroke();
    }
  };
  const text = (s, x, y, color = "#efefef") => {
    ctx.font = (small ? "10" : "12") + 'px "IBM Plex Mono",monospace';
    ctx.lineWidth = 3;
    ctx.strokeStyle = "#080b0d";
    ctx.strokeText(s, x, y);
    ctx.fillStyle = color;
    ctx.fillText(s, x, y);
  };
  for (let v = -800; v < 3000; v += 200) {
    line({ x: v, y: -800 }, { x: v, y: 2400 }, "#ffffff17");
    line({ x: -800, y: v }, { x: 3000, y: v }, "#ffffff17");
  }
  const blue = "#86d7ff", mint = "#7ee0b0";
  ctx.setLineDash([6, 6]);
  dot(home, radioRange * scale, blue + "88", false);
  ctx.setLineDash([]);
  if (team.connected) {
    line(home, bridge, blue, 1.5, [4, 4]);
    for (const a of team.fleet) {
      if (Math.hypot(a.x, a.y) > radioRange && a.job) line(bridge, a, blue, 1.5, [4, 4]);
    }
  }
  for (const lane of team.lanes) {
    const tone = colors[lane.owner] || "#c9d2d7";
    text(lane.label, X(24), Y(lane.points[0].y) + 4, tone);
    line(lane.points[0], lane.points.at(-1), tone + "99", 1.3, [6, 4]);
    if (lane.cursor) line(lane.points[0], lane.points[lane.cursor - 1], mint, 2);
    lane.points.forEach((p, i) => dot(p, small ? 2 : 3, i < lane.cursor ? mint : "#dcdcdc", i < lane.cursor));
  }
  ctx.fillStyle = "#ff6a3d";
  ctx.fillRect(X(0) - 5, Y(0) - 5, 10, 10);
  text("BASE", X(0) + 10, Y(0) + 4);
  text("N ↑", w - 32, 18);
  line({ x: 1440, y: 0 }, { x: 1640, y: 0 }, "#ddd", 2);
  text("200 m", X(1540) - 16, Y(0) - 7);
  for (const r of team.reports) {
    const color = r.role === "closed" ? mint : "#ffbf49";
    const radius = small ? 5 : 8;
    ctx.save();
    ctx.translate(X(r.goal.x), Y(r.goal.y));
    ctx.rotate(Math.PI / 4);
    ctx.fillStyle = "#121719";
    ctx.fillRect(-radius, -radius, radius * 2, radius * 2);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.strokeRect(-radius, -radius, radius * 2, radius * 2);
    ctx.restore();
    text(r.label, X(r.goal.x) - 8, Y(r.goal.y) - radius - 7, color);
  }
  // Selected aircraft gets the last paint pass to keep its path legible.
  const ordered = team.fleet.filter((a) => a.id !== selected).concat(team.fleet[selected]);
  for (const a of ordered) {
    const color = colors[a.id];
    const focus = a.id === selected;
    if (a.job) line(a, a.job.goal, color, focus ? 2 : 1, [4, 3]);
    if (!a.x && !a.y) continue;
    if (!a.job) line(a, home, color, 1, [4, 3]);
    a.trail.forEach((p, i) => {
      if (i) line(a.trail[i - 1], p, color + (focus ? "bf" : "66"), focus ? 2 : 1);
    });
    dot(a, small ? 5 : 7, "#080b0d");
    dot(a, small ? 3 : 5, color);
    if (focus) dot(a, small ? 8 : 11, color, false);
    text(small ? a.name.slice(-2) : a.name, X(a.x) + (small ? 8 : 13), Y(a.y) + 5, color);
  }
}

// Keep focus and the log's scroll position intact while the clock advances.
const rows = team.fleet.map((a) => {
  const b = document.createElement("button");
  b.style.setProperty("--tone", colors[a.id]);
  b.innerHTML = "<span><b>" + a.name + "</b><small>" + a.model + "</small></span><span></span><span class='pack'><span></span><i></i></span>";
  b.onclick = () => {
    selected = a.id;
    render();
  };
  $("fleet").append(b);
  return b;
});

function render() {
  $("elapsed").textContent = clock(team.t);
  $("samples").textContent = team.samples + " / " + team.total;
  $("checks").textContent = team.reports.length - team.pending.length + " / " + team.reports.length;
  $("transfers").textContent = team.handoffs;
  $("radio").textContent = team.connected ? "Online" : team.relay.owner !== null ? "In transit" : "Offline";
  $("radio").className = team.connected ? "cyan" : "";
  team.fleet.forEach((a, i) => {
    const row = rows[i];
    row.setAttribute("aria-pressed", i === selected);
    row.children[1].textContent = assignment(a);
    const pack = row.children[2];
    pack.className = "pack " + (energy(a) < 25 ? "amber" : "mint");
    pack.firstElementChild.textContent = Math.floor(energy(a)) + "%";
    pack.style.setProperty("--charge", energy(a) + "%");
  });
  const a = team.fleet[selected];
  $("selected").textContent = a.name + " · " + a.skills.map((s) => roles[s]).join(" / ");
  $("reason").textContent = a.reason;
  $("recall").disabled = a.recalled || team.status !== "active";
  $("recall").textContent = a.recalled ? "Recalled" : "Recall";
  $("report").disabled = $("location").disabled = team.status !== "active";
  $("play").textContent = playing ? "Pause" : team.t ? "Resume" : "Start";
  $("play").disabled = $("step").disabled = $("finish").disabled = team.finished;
  $("status").textContent = ({
    active: playing ? "Running" : "Paused",
    blocked: "Open work · recovering aircraft",
    recovering: "Recovering aircraft",
    complete: "Complete · fleet recovered",
    incomplete: "Incomplete · fleet recovered",
  })[team.status];
  while (shown < team.events.length) {
    const e = team.events[shown++];
    const row = document.createElement("li");
    const owner = team.fleet.find((v) => v.name === e.who);
    row.style.setProperty("--tone", owner ? colors[owner.id] : "#efefef");
    row.innerHTML = "<time>" + clock(e.t) + "</time><b>" + e.who + "</b><span></span>";
    row.lastElementChild.textContent = e.reason;
    $("log").prepend(row);
  }
  draw();
}

function advance(seconds) {
  while (seconds-- > 0 && !team.finished) team.advance();
  if (team.finished) playing = false;
  render();
}

let request;
function tick(now) {
  if (!playing) return;
  credit += (Math.min(250, now - previous) / 1000) * Number($("rate").value);
  previous = now;
  const n = Math.floor(credit);
  credit -= n;
  if (n) advance(n);
  if (playing) request = requestAnimationFrame(tick);
}
function pause() {
  playing = false;
  cancelAnimationFrame(request);
}
$("play").onclick = () => {
  if (playing) pause();
  else {
    previous = performance.now();
    playing = true;
    request = requestAnimationFrame(tick);
  }
  render();
};
$("restart").onclick = () => {
  pause();
  team = new WildfireTeam(seed);
  selected = shown = credit = 0;
  $("log").replaceChildren();
  render();
};
$("step").onclick = () => {
  pause();
  advance(10);
};
$("finish").onclick = () => {
  pause();
  // Total airborne seconds bound the length of this exercise.
  advance(team.fleet.reduce((n, a) => n + a.remaining, 0));
};
$("recall").onclick = () => {
  team.recall(selected);
  render();
};
$("report").onclick = () => {
  const place = $("location");
  team.report(observer[place.value], true, place.selectedOptions[0].textContent);
  team.dispatch();
  render();
};
$("export").onclick = () => {
  const record = {
    site, seed, seconds: team.t, status: team.status, samples: team.samples, handoffs: team.handoffs,
    aircraft: team.fleet.map((a) => ({ name: a.name, model: a.model, skills: a.skills, battery: energy(a) })),
    reports: team.reports.map(({ label, role, goal }) => ({ label, role, goal })),
    events: team.events,
  };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(record, null, 2)], { type: "application/json" }));
  a.download = "wildfire-team-" + seed + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
};
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    pause();
    render();
  }
});
new ResizeObserver(draw).observe(canvas);
render();
backdrop().catch(() => { $("credit").textContent = "Grid only"; });
