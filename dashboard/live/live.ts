import { pressWatch, refill } from "./motion.ts";
// Kestrel live ground station: drives the WebAssembly LiveSession (apps/kestrel_live_wasm.cpp)
// and draws it on a canvas. North is up, east is right.

type ZoneKind = "gps_jammers" | "gps_spoofers" | "comm_jammers" | "no_fly_zones";
type Tool = "select" | "kill" | ZoneKind;
/** [north, east, radius, active from, active until (null: no end), index among zones added in the run (-1: the scenario's own)]. */
type Zone = [number, number, number, number, number | null, number];

/** kl_layers: the scenario's fixed geometry and its zones (LiveSession::layers in src/simulation/live.cpp). */
interface Layers extends Record<ZoneKind, Zone[]> {
  fence: number;
  /** [north, east, north, east] corners. */
  survey: [number, number, number, number];
  mission: string;
  duration: number;
  /** [north, east, north, east] end points. */
  lanes: [number, number, number, number][];
}

/** One drone in kl_state; flags are 0 or 1. */
interface Agent {
  alive: number;
  outcome: string;
  /** Truth: north, east, up. */
  p: number[];
  v: number[];
  /** Estimate: north, east. */
  e: number[];
  /** Horizontal covariance [nn, ne, ee]. */
  P: number[];
  err: number;
  sigma: number;
  battery: number;
  behavior: string;
  wing: number;
  gps_used: number;
  vo: number;
  link: number;
  safety: number;
  avoiding: number;
  spoof: number;
  fusions: number;
  /** The tracked vehicle, or -1. */
  task: number;
}

/** kl_state: the session now (LiveSession::state in src/simulation/live.cpp). */
interface State {
  t: number;
  finished: boolean;
  agents: Agent[];
  /** Per lane: [owner, flown by], -1 for none. */
  lanes: [number, number][];
  vehicles: [number, number][];
  /** [north, east, cov nn, cov ne, cov ee]. */
  tracks: [number, number, number, number, number][];
  /** New since the last call: [time, drone or -1, kind, detail]. */
  events: [number, number, string, string][];
}

/** The C entry points of apps/kestrel_live_wasm.cpp; the commands return 0 when accepted. */
interface Api {
  create(config: string, seed: number): number;
  advance(seconds: number): void;
  zone(kind: string, n: number, e: number, r: number): number;
  endZone(kind: string, index: number): number;
  fail(drone: number): number;
  outage(kind: string, seconds: number): number;
  wind(speed: number, from: number): number;
  rewind(t: number): number;
  time(): number;
  text(name: string): string;
}

interface Sample {
  t: number;
  err: number;
  sigma: number;
}

(function () {
  const $ = <T extends HTMLElement = HTMLElement>(s: string) => document.querySelector(s) as T;
  const PALETTE = ["#257de0", "#f47230", "#00b894", "#a35bd6", "#d6a000", "#e0457b", "#3aa6b9", "#7a8a99"];
  const ZONE: Record<ZoneKind, { label: string; color: string }> = {
    gps_jammers: { label: "GPS jammer", color: "#ff6b6b" },
    gps_spoofers: { label: "GPS spoofer", color: "#f2b03d" },
    comm_jammers: { label: "Radio jammer", color: "#b98cff" },
    no_fly_zones: { label: "No-fly zone", color: "#3ddc97" },
  };
  const HINTS: Partial<Record<Tool, string>> = {
    select: "Click a drone to follow it.",
    kill: "Click a drone to make it fail. Its lanes go back to auction.",
  };
  const presets = window.KESTREL_PRESETS || {
    sandbox: { title: "Sandbox: three drones", text: "name = sandbox\nagents = 3\ncomm_drop = 0.2\nsurvey = 100 -300 600 300\nsurvey_spacing = 100\nduration = 900\nfence_radius = 1200\n" },
  };

  // Null until bind() and restart() set them; what reads them runs after (frame() and the handlers check first).
  let M: KestrelModule = null!, api: Api = null!;
  let layers: Layers = null!, state: State = null!, playing = true, tool: Tool = "select", selected = 0;
  // Per drone: its error history, and its trail as [t, north, east].
  let history: Sample[][] = [], trails: number[][][] = [], drag: { n: number; e: number; r: number } | null = null, lastPanel = 0, lastFrame = 0, busy = false;
  // The demo: the sandbox with a few scripted events, for a first look (button, or #demo in the URL).
  const DEMO = [
    { t: 30, label: "A GPS jammer switches on over the east lanes", run: () => api.zone("gps_jammers", 380, 150, 170) },
    { t: 70, label: "Drone 0 is lost", run: () => api.fail(0) },
    { t: 100, label: "A radio jammer cuts the swarm off over the west", run: () => api.zone("comm_jammers", 300, -200, 140) },
  ];
  // `at` is when an event ran, or Infinity before that.
  let demo: ((typeof DEMO)[number] & { at: number })[] | null = null;

  // ---------- WebAssembly ----------
  function bind(module: KestrelModule) {
    M = module;
    const s = (name: string, args: string[]) => M.cwrap(name, "number", args);
    api = {
      create: s("kl_create", ["string", "number"]),
      advance: M.cwrap("kl_advance", null, ["number"]),
      zone: s("kl_zone", ["string", "number", "number", "number"]),
      endZone: s("kl_end_zone", ["string", "number"]),
      fail: s("kl_fail", ["number"]),
      outage: s("kl_outage", ["string", "number"]),
      wind: s("kl_wind", ["number", "number"]),
      rewind: s("kl_rewind", ["number"]),
      time: s("kl_time", []),
      text: (name: string) => M.UTF8ToString(M.ccall(name, "number", [], [])),
    };
  }
  const json: { (name: "kl_state"): State; (name: "kl_layers"): Layers } = (name: string) => JSON.parse(api.text(name));
  function command(ok: number) {
    if (ok !== 0) flash("Refused: " + api.text("kl_error"));
    layers = json("kl_layers");
    renderZones();
  }

  // ---------- session ----------
  function runDue() {
    if (demo) for (const d of demo) if (d.at === Infinity && state.t >= d.t) { d.at = api.time(); command(d.run()); flash("Demo: " + d.label); }
  }

  // `jumpTo` (from #demo@seconds) fast-forwards there at once, scripted events included.
  function startDemo(jumpTo: number) {
    $<HTMLSelectElement>("#preset").value = "sandbox";
    $<HTMLInputElement>("#seed").value = "1";
    restart();
    $<HTMLSelectElement>("#speed").value = "10";
    demo = DEMO.map((d) => ({ ...d, at: Infinity }));
    if (!(jumpTo > 0)) return;
    while (state.t < jumpTo && !state.finished) {
      api.advance(0.5);
      runDue();
      state = json("kl_state");
      absorb(state);
    }
    // Follow the least certain drone still flying.
    let worst = -1;
    state.agents.forEach((a, i) => { if (a.alive && (worst < 0 || a.sigma > state.agents[worst].sigma)) worst = i; });
    if (worst >= 0) selected = worst;
    fit();
    setPlaying(false);
    renderPanel();
    scrollTo(0, 0);
  }

  function restart() {
    demo = null;
    const key = $<HTMLSelectElement>("#preset").value;
    const seed = Math.max(1, Math.min(9999, parseInt($<HTMLInputElement>("#seed").value, 10) || 1));
    if (api.create(presets[key].text, seed) !== 0) {
      flash("Could not start: " + api.text("kl_error"));
      return;
    }
    layers = json("kl_layers");
    state = json("kl_state");
    history = state.agents.map(() => []);
    trails = state.agents.map(() => []);
    selected = 0;
    $("#log").textContent = "";
    absorb(state);
    fit();
    renderZones();
    setPlaying(true);
  }

  function absorb(s: State) {
    s.agents.forEach((a, i) => {
      const h = history[i];
      if (!h.length || s.t - h[h.length - 1].t >= 0.25) h.push({ t: s.t, err: a.err, sigma: a.sigma });
      while (h.length && s.t - h[0].t > 120) h.shift();
      const tr = trails[i];
      if (a.alive && (!tr.length || s.t - tr[tr.length - 1][0] >= 0.5)) tr.push([s.t, a.p[0], a.p[1]]);
      while (tr.length && s.t - tr[0][0] > 90) tr.shift();
    });
    for (const [t, who, kind, detail] of s.events.slice().sort((a, b) => a[0] - b[0])) {
      if (kind === "behavior" || kind === "waypoint_skipped") continue;
      const li = document.createElement("li");
      const tt = document.createElement("span");
      tt.className = "t";
      tt.textContent = t.toFixed(1) + " s";
      const w = document.createElement("span");
      w.className = "who";
      w.textContent = who >= 0 ? "D" + who : "";
      if (who >= 0) w.style.color = PALETTE[who % PALETTE.length];
      const d = document.createElement("span");
      d.textContent = kind.replace(/_/g, " ") + (detail ? ": " + detail : "");
      li.append(tt, w, d);
      $("#log").prepend(li);
    }
    while ($("#log").children.length > 120) $("#log").lastChild!.remove();
  }

  function setPlaying(on: boolean) {
    playing = on;
    $("#play").textContent = on ? "Pause" : "Play";
  }

  function flash(text: string) {
    $("#hint").textContent = text;
    setTimeout(() => { $("#hint").textContent = HINTS[tool] || "Drag on the map to place a " + ZONE[tool as ZoneKind].label.toLowerCase() + "."; }, 3500);
  }

  // ---------- view ----------
  const pressed = pressWatch();
  const map = $<HTMLCanvasElement>("#map"), ctx = map.getContext("2d")!;
  let view = { cx: 0, cy: 0, k: 1, W: 0, H: 0 };
  let colors: Record<string, string> = {};
  function readColors() {
    const cs = getComputedStyle(document.documentElement);
    for (const n of ["bg", "ink", "muted", "edge", "bad", "mono"]) colors[n] = cs.getPropertyValue("--" + n).trim();
  }
  function fit() {
    const dpr = window.devicePixelRatio || 1;
    const r = map.getBoundingClientRect();
    map.width = Math.round(r.width * dpr);
    map.height = Math.round(r.height * dpr);
    view.W = r.width;
    view.H = r.height;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    // Frame the survey, home and every zone; drones that stray outside stretch the frame.
    const [n0, e0, n1, e1] = layers.survey;
    let lo = [Math.min(n0, n1, 0), Math.min(e0, e1, 0)], hi = [Math.max(n0, n1, 0), Math.max(e0, e1, 0)];
    for (const key of Object.keys(ZONE) as ZoneKind[]) for (const [n, e, rad] of layers[key]) {
      lo = [Math.min(lo[0], n - rad), Math.min(lo[1], e - rad)];
      hi = [Math.max(hi[0], n + rad), Math.max(hi[1], e + rad)];
    }
    if (state) for (const a of state.agents) {
      lo = [Math.min(lo[0], a.p[0]), Math.min(lo[1], a.p[1])];
      hi = [Math.max(hi[0], a.p[0]), Math.max(hi[1], a.p[1])];
    }
    const pad = 80;
    view.cx = (lo[1] + hi[1]) / 2;
    view.cy = (lo[0] + hi[0]) / 2;
    view.k = Math.min((view.W - 2 * pad) / Math.max(hi[1] - lo[1], 50), (view.H - 2 * pad) / Math.max(hi[0] - lo[0], 50));
  }
  const X = (e: number) => view.W / 2 + (e - view.cx) * view.k;
  const Y = (n: number) => view.H / 2 - (n - view.cy) * view.k;
  const toWorld = (x: number, y: number) => [view.cy - (y - view.H / 2) / view.k, view.cx + (x - view.W / 2) / view.k];

  // 3-sigma ellipse of a north/east covariance [pnn, pne, pee] in screen space.
  function ellipse(n: number, e: number, P: number[], scale: number) {
    const [a, b, c] = P;  // [[a b][b c]] in (north, east)
    const tr = a + c, det = a * c - b * b, disc = Math.sqrt(Math.max(0, tr * tr / 4 - det));
    const l1 = tr / 2 + disc, l2 = Math.max(0, tr / 2 - disc);
    const angNE = Math.abs(b) > 1e-12 ? Math.atan2(l1 - a, b) : (a >= c ? 0 : Math.PI / 2);  // major axis angle from north toward east
    ctx.beginPath();
    ctx.ellipse(X(e), Y(n), Math.max(2, scale * Math.sqrt(l1) * view.k), Math.max(2, scale * Math.sqrt(l2) * view.k), angNE - Math.PI / 2, 0, 2 * Math.PI);
  }

  function circle(n: number, e: number, r: number) {
    ctx.beginPath();
    ctx.arc(X(e), Y(n), Math.max(1, r * view.k), 0, 2 * Math.PI);
  }

  function draw() {
    if (!state) return;
    ctx.fillStyle = colors.bg;
    ctx.fillRect(0, 0, view.W, view.H);
    // grid every 100 m
    ctx.strokeStyle = colors.edge;
    ctx.lineWidth = 1;
    const [tn, te] = toWorld(0, 0), [bn, be] = toWorld(view.W, view.H);
    for (let e = Math.ceil(te / 100) * 100; e <= be; e += 100) { ctx.beginPath(); ctx.moveTo(X(e), 0); ctx.lineTo(X(e), view.H); ctx.stroke(); }
    for (let n = Math.ceil(bn / 100) * 100; n <= tn; n += 100) { ctx.beginPath(); ctx.moveTo(0, Y(n)); ctx.lineTo(view.W, Y(n)); ctx.stroke(); }
    ctx.fillStyle = colors.muted;
    ctx.font = "11px " + colors.mono;
    ctx.fillText("100 m grid · north up", 8, view.H - 8);
    // fence and survey area
    ctx.setLineDash([6, 5]);
    ctx.strokeStyle = colors.muted;
    circle(0, 0, layers.fence);
    ctx.stroke();
    ctx.setLineDash([]);
    const [n0, e0, n1, e1] = layers.survey;
    ctx.strokeRect(X(Math.min(e0, e1)), Y(Math.max(n0, n1)), Math.abs(e1 - e0) * view.k, Math.abs(n1 - n0) * view.k);
    // lanes: owner's color while planned, solid once flown
    if (layers.mission !== "track") layers.lanes.forEach((l, j) => {
      const [owner, done] = state.lanes[j] || [-1, -1];
      const who = done >= 0 ? done : owner;
      ctx.strokeStyle = who >= 0 ? PALETTE[who % PALETTE.length] : colors.muted;
      ctx.globalAlpha = done >= 0 ? 0.55 : 0.3;
      ctx.lineWidth = done >= 0 ? 4 : 2;
      ctx.setLineDash(done >= 0 ? [] : [8, 6]);
      ctx.beginPath(); ctx.moveTo(X(l[1]), Y(l[0])); ctx.lineTo(X(l[3]), Y(l[2])); ctx.stroke();
    });
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    // zones and threats
    for (const key of Object.keys(ZONE) as ZoneKind[]) {
      const color = ZONE[key].color;
      for (const [n, e, r, from, until] of layers[key]) {
        const active = state.t >= from && (until === null || state.t < until);
        ctx.globalAlpha = active ? 0.16 : 0.05;
        ctx.fillStyle = color;
        circle(n, e, r);
        ctx.fill();
        ctx.globalAlpha = active ? 0.9 : 0.3;
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.5;
        if (key === "comm_jammers") ctx.setLineDash([4, 4]);
        circle(n, e, r);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.globalAlpha = active ? 1 : 0.4;
        ctx.fillStyle = color;
        ctx.font = "11px " + colors.mono;
        ctx.fillText(ZONE[key].label + (active ? "" : " (off)"), X(e) - 30, Y(n) + 4);
      }
    }
    ctx.globalAlpha = 1;
    // ground vehicles and their tracks
    state.vehicles.forEach(([n, e], k) => {
      ctx.fillStyle = colors.ink;
      ctx.fillRect(X(e) - 4, Y(n) - 4, 8, 8);
      const tr = state.tracks[k];
      if (!tr) return;
      ctx.strokeStyle = colors.muted;
      ctx.setLineDash([3, 3]);
      ellipse(tr[0], tr[1], [tr[2], tr[3], tr[4]], 3);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = colors.muted;
      ctx.fillText("V" + k, X(e) + 7, Y(n) - 6);
    });
    // drones
    state.agents.forEach((a, i) => {
      const color = PALETTE[i % PALETTE.length];
      const tr = trails[i];
      ctx.strokeStyle = color;
      ctx.globalAlpha = 0.35;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      tr.forEach(([, n, e], q) => (q ? ctx.lineTo(X(e), Y(n)) : ctx.moveTo(X(e), Y(n))));
      ctx.stroke();
      ctx.globalAlpha = 1;
      if (!a.alive) {
        ctx.strokeStyle = color;
        ctx.lineWidth = 3;
        const x = X(a.p[1]), y = Y(a.p[0]);
        ctx.beginPath(); ctx.moveTo(x - 7, y - 7); ctx.lineTo(x + 7, y + 7); ctx.moveTo(x + 7, y - 7); ctx.lineTo(x - 7, y + 7); ctx.stroke();
        return;
      }
      if (a.task >= 0 && state.tracks[a.task]) {
        const t = state.tracks[a.task];
        ctx.strokeStyle = color;
        ctx.setLineDash([2, 4]);
        ctx.beginPath(); ctx.moveTo(X(a.p[1]), Y(a.p[0])); ctx.lineTo(X(t[1]), Y(t[0])); ctx.stroke();
        ctx.setLineDash([]);
      }
      // estimate: 3-sigma ellipse and ring, linked to the truth
      ctx.fillStyle = color;
      ctx.globalAlpha = 0.12;
      ellipse(a.e[0], a.e[1], a.P, 3);
      ctx.fill();
      ctx.globalAlpha = 0.8;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1;
      ellipse(a.e[0], a.e[1], a.P, 3);
      ctx.stroke();
      ctx.beginPath(); ctx.moveTo(X(a.p[1]), Y(a.p[0])); ctx.lineTo(X(a.e[1]), Y(a.e[0])); ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(X(a.e[1]), Y(a.e[0]), 6, 0, 2 * Math.PI); ctx.stroke();
      // truth: dot and heading
      const speed = Math.hypot(a.v[0], a.v[1]);
      const x = X(a.p[1]), y = Y(a.p[0]);
      if (a.avoiding || a.safety) {
        ctx.strokeStyle = a.safety ? colors.bad : colors.ink;
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(x, y, 11, 0, 2 * Math.PI); ctx.stroke();
      }
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(x, y, i === selected ? 6 : 5, 0, 2 * Math.PI); ctx.fill();
      if (speed > 0.5) {
        ctx.strokeStyle = color;
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + (a.v[1] / speed) * 16, y - (a.v[0] / speed) * 16); ctx.stroke();
      }
      ctx.fillStyle = colors.ink;
      ctx.font = (i === selected ? "600 " : "") + "12px " + colors.mono;
      ctx.fillText("D" + i, x + 9, y + 14);
    });
    // zone being drawn
    if (drag && drag.r > 0) {
      ctx.strokeStyle = ZONE[tool as ZoneKind].color;
      ctx.setLineDash([5, 4]);
      circle(drag.n, drag.e, drag.r);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = colors.ink;
      ctx.fillText(Math.round(drag.r) + " m", X(drag.e) + 6, Y(drag.n) - 6);
    }
  }

  // ---------- side panel ----------
  function chip(text: string, cls: string) {
    const c = document.createElement("span");
    c.className = "chip " + cls;
    c.textContent = text;
    return c;
  }
  function renderPanel() {
    $("#clock").textContent = "t = " + Math.round(state.t) + " s of " + Math.round(layers.duration);
    const scrub = $<HTMLInputElement>("#scrub");
    if (document.activeElement !== scrub) {
      scrub.max = String(Math.max(1, Math.floor(state.t)));
      scrub.value = String(Math.floor(state.t));
    }
    refill($("#drones"), state.agents.map((a, i) => {
      const li = document.createElement("li");
      li.dataset.drone = String(i);
      li.setAttribute("aria-selected", String(i === selected));
      li.tabIndex = 0;
      li.onclick = () => { selected = i; renderPanel(); };
      li.onkeydown = (ev) => { if (ev.key === "Enter") { selected = i; renderPanel(); } };
      const head = document.createElement("div");
      head.className = "drone-head";
      const dot = document.createElement("span");
      dot.className = "dot";
      dot.style.background = PALETTE[i % PALETTE.length];
      const num = document.createElement("span");
      num.className = "num";
      num.textContent = a.alive ? "error " + a.err.toFixed(1) + " m · 3σ " + (3 * a.sigma).toFixed(1) + " m · " + Math.round(a.battery) + "%" : "lost";
      head.append(dot, document.createTextNode("Drone " + i), num);
      const sub = document.createElement("div");
      sub.className = "drone-sub";
      sub.textContent = a.outcome !== "flying" ? a.outcome.replace(/_/g, " ").replace("rth:", "returned: ") : a.behavior.split(" > ").slice(1).join(" › ");
      const chips = document.createElement("div");
      chips.className = "chips";
      if (a.alive) {
        chips.append(chip("GPS", a.gps_used ? "on" : "off"), chip("VO", a.vo ? "on" : "off"), chip("C2 link", a.link ? "on" : "off"));
        if (a.wing) chips.append(chip("wing flight", "note"));
        if (a.avoiding) chips.append(chip("avoiding", "note"));
        if (a.safety) chips.append(chip("safety override", "off"));
        if (a.spoof > 10) chips.append(chip("spoof test " + a.spoof.toFixed(0), "off"));
        if (a.fusions) chips.append(chip(a.fusions + " ranges fused", "note"));
        if (a.task >= 0) chips.append(chip("tracking V" + a.task, "note"));
      }
      li.append(head, sub, chips);
      return li;
    }));
    $("#chart-title").textContent = "Navigation error · drone " + selected;
    drawChart();
  }

  function renderZones() {
    const ul = $("#zones");
    ul.textContent = "";
    for (const key of Object.keys(ZONE) as ZoneKind[]) {
      layers[key].forEach(([n, e, r, from, until, index]) => {
        const li = document.createElement("li");
        li.append(document.createTextNode(ZONE[key].label + " at " + Math.round(n) + " N, " + Math.round(e) + " E, r " + Math.round(r) + " m" + (until !== null ? " (off at " + Math.round(until) + " s)" : "")));
        if (index >= 0 && until === null) {  // placed during the run: can be switched off
          const b = document.createElement("button");
          b.type = "button";
          b.textContent = "Switch off";
          b.onclick = () => command(api.endZone(key, index));
          li.append(b);
        }
        ul.append(li);
      });
    }
  }

  const chart = $<HTMLCanvasElement>("#chart"), cctx = chart.getContext("2d")!;
  function drawChart() {
    const dpr = window.devicePixelRatio || 1;
    const W = chart.getBoundingClientRect().width, H = 130;
    if (chart.width !== Math.round(W * dpr)) { chart.width = Math.round(W * dpr); chart.height = Math.round(H * dpr); }
    cctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cctx.clearRect(0, 0, W, H);
    const h = history[selected] || [];
    if (h.length < 2) return;
    const t1 = h[h.length - 1].t, t0 = Math.max(0, t1 - 120);
    const ymax = Math.max(2, ...h.map((p) => Math.max(p.err, 3 * p.sigma))) * 1.1;
    const x = (t: number) => 30 + (t - t0) / Math.max(1, t1 - t0) * (W - 36);
    const y = (v: number) => H - 18 - v / ymax * (H - 26);
    cctx.fillStyle = PALETTE[selected % PALETTE.length];
    cctx.globalAlpha = 0.15;
    cctx.beginPath();
    h.forEach((p, q) => (q ? cctx.lineTo(x(p.t), y(3 * p.sigma)) : cctx.moveTo(x(p.t), y(3 * p.sigma))));
    cctx.lineTo(x(t1), y(0)); cctx.lineTo(x(h[0].t), y(0)); cctx.fill();
    cctx.globalAlpha = 1;
    cctx.strokeStyle = colors.ink;
    cctx.lineWidth = 1.5;
    cctx.beginPath();
    h.forEach((p, q) => (q ? cctx.lineTo(x(p.t), y(p.err)) : cctx.moveTo(x(p.t), y(p.err))));
    cctx.stroke();
    cctx.fillStyle = colors.muted;
    cctx.font = "11px " + colors.mono;
    cctx.fillText(ymax.toFixed(0) + " m", 0, 10);
    cctx.fillText("0", 18, H - 18);
    cctx.fillText(Math.round(t0) + " s", 30, H - 4);
    cctx.fillText(Math.round(t1) + " s", W - 40, H - 4);
  }

  // ---------- loop ----------
  function frame(now: number) {
    requestAnimationFrame(frame);
    if (!api || busy) return;
    const dt = lastFrame ? Math.min(0.25, (now - lastFrame) / 1000) : 0;  // a stalled tab does not jump ahead
    lastFrame = now;
    if (playing && state && !state.finished) {
      api.advance(dt * parseFloat($<HTMLSelectElement>("#speed").value));
      runDue();
      state = json("kl_state");
      absorb(state);
      if (state.finished) setPlaying(false);
    }
    draw();
    if (now - lastPanel > 200 && !pressed()) {
      lastPanel = now;
      if (state) renderPanel();
    }
  }

  // ---------- input ----------
  function pick(x: number, y: number) {
    let best = -1, bestD = 22;
    state.agents.forEach((a, i) => {
      const d = Math.hypot(X(a.p[1]) - x, Y(a.p[0]) - y);
      if (d < bestD) { bestD = d; best = i; }
    });
    return best;
  }
  function local(ev: PointerEvent) {
    const r = map.getBoundingClientRect();
    return [ev.clientX - r.left, ev.clientY - r.top];
  }
  map.addEventListener("pointerdown", (ev) => {
    if (!state) return;
    const [x, y] = local(ev);
    if (tool === "select" || tool === "kill") {
      const i = pick(x, y);
      if (i < 0) return;
      if (tool === "kill") command(api.fail(i));
      selected = i;
      renderPanel();
      return;
    }
    const [n, e] = toWorld(x, y);
    drag = { n, e, r: 0 };
    map.setPointerCapture(ev.pointerId);
  });
  map.addEventListener("pointermove", (ev) => {
    if (!drag) return;
    const [x, y] = local(ev);
    const [n, e] = toWorld(x, y);
    drag.r = Math.hypot(n - drag.n, e - drag.e);
  });
  map.addEventListener("pointerup", () => {
    if (!drag) return;
    if (drag.r >= 15) command(api.zone(tool, drag.n, drag.e, drag.r));
    else flash("Drag outward to set the radius (at least 15 m).");
    drag = null;
  });

  document.querySelectorAll<HTMLElement>("[data-tool]").forEach((b) => b.addEventListener("click", () => {
    tool = b.dataset.tool as Tool;
    map.style.touchAction = tool === "select" || tool === "kill" ? "" : "none"; // or a finger scrolls the page instead
    document.querySelectorAll("[data-tool]").forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
    $("#hint").textContent = HINTS[tool] || "Drag on the map to place a " + ZONE[tool as ZoneKind].label.toLowerCase() + ".";
  }));
  document.querySelectorAll<HTMLElement>("[data-outage]").forEach((b) => b.addEventListener("click", () => command(api.outage(b.dataset.outage!, parseFloat(b.dataset.seconds!)))));
  $("#wind-speed").addEventListener("input", (ev) => { $("#wind-speed-out").textContent = (ev.target as HTMLInputElement).value + " m/s"; });
  $("#wind-apply").addEventListener("click", () => command(api.wind(parseFloat($<HTMLInputElement>("#wind-speed").value), parseFloat($<HTMLInputElement>("#wind-from").value) || 0)));
  $("#play").addEventListener("click", () => setPlaying(!playing));
  $("#restart").addEventListener("click", restart);
  $("#demo").addEventListener("click", () => startDemo(0));
  $("#preset").addEventListener("change", restart);
  $("#scrub").addEventListener("change", (ev) => {
    const target = parseFloat((ev.target as HTMLInputElement).value);
    if (!(target < state.t - 0.5)) return;
    busy = true;
    $("#overlay-text").textContent = "Replaying to " + Math.round(target) + " s…";
    $("#overlay").hidden = false;
    setTimeout(() => {
      api.rewind(target);
      // The engine forgets what was done from there on, so the demo's events run again.
      for (const d of demo ?? []) if (d.at > target - 0.001) d.at = Infinity;
      layers = json("kl_layers");
      state = json("kl_state");
      history = history.map((h) => h.filter((p) => p.t <= target));
      trails = trails.map((tr) => tr.filter((p) => p[0] <= target));
      document.querySelectorAll("#log li").forEach((li) => { if (parseFloat(li.firstChild!.textContent!) > target) li.remove(); });
      renderZones();
      $("#overlay").hidden = true;
      busy = false;
    }, 30);
  });
  $("#export").addEventListener("click", () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([api.text("kl_export")], { type: "text/plain" }));
    a.download = "kestrel-live-" + $<HTMLSelectElement>("#preset").value + "-seed" + $<HTMLInputElement>("#seed").value + ".cfg";
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === " " && ev.target === document.body) { ev.preventDefault(); setPlaying(!playing); }
  });
  addEventListener("resize", () => { if (layers) fit(); });

  const themeButton = $("#theme"), root = document.documentElement;
  // The station's night and day themes; "light" was saved by earlier versions of this page.
  const isDark = () => root.dataset.theme !== "day";
  try { const saved = localStorage.getItem("kestrel-theme"); if (saved === "day" || saved === "light") root.dataset.theme = "day"; } catch (_) { /* storage blocked */ }
  const syncTheme = () => { themeButton.textContent = isDark() ? "Day theme" : "Night theme"; readColors(); };
  themeButton.addEventListener("click", () => {
    root.dataset.theme = isDark() ? "day" : "night";
    try { localStorage.setItem("kestrel-theme", root.dataset.theme!); } catch (_) { /* storage blocked */ }
    syncTheme();
  });
  syncTheme();

  // ---------- start ----------
  const select = $("#preset");
  for (const [key, p] of Object.entries(presets)) {
    const o = document.createElement("option");
    o.value = key;
    o.textContent = p.title;
    select.append(o);
  }
  if (typeof window.KestrelLive !== "function") {
    $("#overlay-text").textContent = "The WebAssembly module (kestrel_live.js) is missing. Build it with emcmake; see the README.";
    $("#overlay").hidden = false;
    return;
  }
  $("#overlay").hidden = false;
  window.KestrelLive().then((module) => {
    bind(module);
    $("#overlay").hidden = true;
    const jump = /^#demo(?:@(\d+))?$/.exec(location.hash);
    if (jump) startDemo(parseFloat(jump[1] || "0")); else restart();
    requestAnimationFrame(frame);
  }, () => ($("#overlay-text").textContent = "The flight engine did not load. Reload the page to try again."));
})();
