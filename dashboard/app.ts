"use strict";
// Kestrel dashboard: renders window.KESTREL (written by tools/kestrel_tools/dashboard.py)
// as plain SVG. No dependencies, so it works from file:// too.
(function () {
  // The shape of window.KESTREL, from build() and extras() in tools/kestrel_tools/dashboard.py.
  // Declared in here: this classic script shares the global scope with the other pages' scripts.
  type Span = [number, number];
  type WindowKey = "gps" | "vo" | "link" | "glitch";
  interface SeedResult {
    seed: number;
    passed: boolean;
    outcome: string;
    rmse_h: number | null;
    max_err: number | null;
    landing_error: number | null;
    rth_time: number | null;
    min_battery: number | null;
    max_err_denied: number | null;
    max_range: number | null;
    rth_after_link_loss: number | null;
    end_time: number;
    failed: string[];
  }
  interface Check {
    label: string;
    limit: string;
    passed: number;
    total: number;
    /** The worst seed's value: a number, a text result, or null when missing. */
    worst: number | string | boolean | null;
  }
  interface TraceEvent {
    t: number;
    kind: string;
    detail: string;
  }
  /** One run at 2 Hz: truth (tn, te) and estimate (en, ee) north/east. */
  interface Trace {
    t: number[];
    tn: number[];
    te: number[];
    en: number[];
    ee: number[];
    err: number[];
    sig3: number[];
    bvo_t: number[];
    bvo_e: number[];
    battery: number[];
    /** [start, end, branch, leaf] of the active behavior. */
    segments: [number, number, string, string][];
    events: TraceEvent[];
    /** [north, east] of each person to find. */
    sar_targets?: number[][];
    /** [north, east, sigma, confirmed at]. */
    sar_tracks?: [number, number, number, number][];
  }
  interface Scenario {
    name: string;
    description: string;
    expected: string;
    passed: number;
    total: number;
    /** null: the scenario declares no consistency check. */
    ensemble_passed: boolean | null;
    checks: Check[];
    per_seed: SeedResult[];
    home: number[];
    fence_radius: number;
    /** [north, east, ...] */
    waypoints: number[][];
    /** [north, east, radius, from, until or null] */
    no_fly_zones?: [number, number, number, number, number | null][];
    windows: Record<WindowKey, Span[]>;
    ensemble: {
      t: number[];
      err: number[][];
      sig3_median: number[];
      anees: number[];
      bounds: Span;
      inside: number;
      mean: number;
    };
    /** By seed. */
    traces: Record<string, Trace>;
  }
  interface SwarmAgent {
    id: number;
    failed_at: number | null;
    outcome: string;
    /** [t, north, east] */
    track: number[][];
  }
  interface Swarm {
    failures: string[];
    name: string;
    description: string;
    seeds: number;
    lanes_completed_min: number | null;
    duplicates_max: number;
    reassigned: number[];
    coverage_time: (number | null)[];
    completed_min: number;
    min_separation: number;
    max_nav_error: number;
    range_fusions: number;
    custody: number | null;
    example: {
      /** [n0, e0, n1, e1] */
      lanes: number[][];
      lane_done_by: number[];
      lane_done_at: number[];
      agents: SwarmAgent[];
      events: TraceEvent[];
    };
  }
  interface PolicyScore {
    score: number;
    survey_flown: number;
    came_down_away: number;
    landed_off_home: number;
  }
  interface RealDataRow {
    sequence: string;
    mode: string;
    filter: string;
    seeds: number;
    imu_noise_scale: number;
    velocity: string;
    duration: number;
    rmse_h: number;
    max_h: number;
    nees_inside: number;
    anees: number;
  }
  interface KestrelData {
    meta: { generated: string; commit: string; seeds: number; runs: number; wall_seconds: number; simulated_minutes: number };
    overview: {
      runs_passed: number;
      runs_total: number;
      ensemble_checked: number;
      ensemble_passed: number;
      anees_mean: number | null;
      worst_denied_error: number | null;
      denied_seconds: number;
      worst_link_reaction: number | null;
      fence_margin: number | null;
    };
    scenarios: Scenario[];
    // extras(): absent or null when that study was not run.
    contingency?: ({ episodes: number } & Partial<Record<"rules" | "learned" | "shielded", PolicyScore>>) | null;
    filters?: {
      seeds: number;
      rows: { scenario: string; filter: string; inside: number; anees: number; rmse: number; worst: number }[];
      bench: { filter: string; op: string; us: number; allocations: number; accepted?: number; calls?: number }[];
    } | null;
    sweep?: { seeds: number; lengths: number[]; biases: number[]; worst: number[][] } | null;
    swarm?: Swarm[] | null;
    real_data?: { rows: RealDataRow[] } | null;
  }
  interface LegendItem {
    label: string;
    color: string;
    rect?: boolean;
    opacity?: number;
  }
  interface TipRow {
    value: string;
    label: string;
    color?: string;
    rect?: boolean;
  }
  interface Series {
    values: (number | null)[];
    color: string;
    width?: number;
    opacity?: number;
    faint?: boolean;
  }
  interface ChartOptions {
    t: number[];
    xMax: number;
    yMin?: number;
    yMax: number;
    unit?: string;
    series: Series[];
    area?: { hi: number[]; lo?: number[]; color: string };
    bands?: { label: string; windows: Span[] }[];
    refs?: { y: number; label?: string }[];
    tip: (i: number) => TipRow[];
    height?: number;
  }
  type Scale = (v: number) => number;

  const D = window.KESTREL as KestrelData; // undefined without data.js: checked just below
  document.body.removeAttribute("data-loading");
  if (!D?.scenarios?.length) {
    document.querySelector("#meta")!.textContent = "Batch unavailable";
    document.querySelector("main")!.textContent = "No batch results in this build. Run python -m kestrel_tools.dashboard to generate the Monte Carlo dataset.";
    document.querySelector<HTMLElement>("#download-csv")!.hidden = true;
    document.querySelector<HTMLElement>(".foot")!.hidden = true;
    return;
  }

  const NS = "http://www.w3.org/2000/svg";
  const ORDER = ["nominal", "gps_denied_survey", "gps_vo_loss", "gps_glitch", "link_loss", "low_battery", "geofence"];
  const BRANCH: Record<string, string> = { Mission: "var(--s1)", ReturnToHome: "var(--s2)", EmergencyLand: "var(--s3)" };
  const BRANCH_LABEL: Record<string, string> = { Mission: "Mission", ReturnToHome: "Return to home", EmergencyLand: "Emergency land" };
  const LEAF_LABEL: Record<string, string> = { FlyHome: "Fly home", LandInPlace: "Land in place" };
  const WINDOW_LABEL: Record<WindowKey, string> = { gps: "GPS lost", vo: "VO lost", link: "Link lost", glitch: "GPS glitch" };
  const EVENT_LABEL: Record<string, string> = {
    takeoff_complete: "Takeoff complete", survey_complete: "Survey complete", rth: "Return home decided",
    emergency: "Emergency landing decided", landed: "Landed", finished: "Run finished",
    gps_lost: "GPS lost", gps_restored: "GPS restored", vo_lost: "Visual odometry lost",
    vo_restored: "Visual odometry restored", link_lost: "C2 link lost", link_restored: "C2 link restored",
    gps_rejected: "GPS rejected by innovation gate", gps_accepted: "GPS accepted again",
  };

  D.scenarios.sort((a, b) => rank(a.name) - rank(b.name));
  function rank(name: string) { const i = ORDER.indexOf(name); return i < 0 ? ORDER.length : i; }

  // ---------- small helpers ----------
  const $ = <T extends Element = HTMLElement>(sel: string) => document.querySelector(sel) as T;
  function h<K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string | null, text?: string | null) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function s(tag: string, attrs: Record<string, string | number>, parent?: Element) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, String(attrs[k]));
    if (parent) parent.appendChild(n);
    return n;
  }
  function label(parent: Element, x: number, y: number, text: string, attrs?: Record<string, string | number>) {
    const t = s("text", Object.assign({ x, y }, attrs || {}), parent);
    t.textContent = text;
    return t;
  }
  function clear(n: Node) { while (n.firstChild) n.removeChild(n.firstChild); }
  const fmt = (v: number | null | undefined, d = 1) => (v == null || Number.isNaN(v) ? "–" : Number(v).toFixed(d).replace("-", "−"));
  const pct = (v: number | null | undefined) => (v == null ? "–" : Math.round(v * 100) + "%");

  function linear(d0: number, d1: number, r0: number, r1: number) {
    const k = (r1 - r0) / ((d1 - d0) || 1);
    const f = (v: number) => r0 + (v - d0) * k;
    f.invert = (p: number) => d0 + (p - r0) / k;
    return f;
  }
  function nice(lo: number, hi: number, count: number) {
    if (!(hi > lo)) hi = lo + 1;
    const raw = (hi - lo) / count;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const r = raw / mag;
    const step = (r >= 7.5 ? 10 : r >= 3.5 ? 5 : r >= 1.5 ? 2 : 1) * mag;
    const a = Math.floor(lo / step + 1e-9) * step;
    const b = Math.ceil(hi / step - 1e-9) * step;
    const ticks: number[] = [];
    for (let v = a; v <= b + step * 1e-6; v += step) ticks.push(Math.round(v / step) * step);
    return { lo: a, hi: b, ticks, step };
  }
  function tickText(v: number, step: number) {
    const digits = step < 1 ? Math.min(3, Math.ceil(-Math.log10(step) - 1e-9)) : 0;
    return v.toFixed(digits).replace("-", "−");
  }
  function nearest(t: number[], v: number) {
    let lo = 0, hi = t.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (t[mid] < v) lo = mid; else hi = mid;
    }
    return Math.abs(t[lo] - v) <= Math.abs(t[hi] - v) ? lo : hi;
  }
  function linePath(t: number[], v: (number | null)[], X: Scale, Y: Scale) {
    let d = "", pen = false;
    for (let i = 0; i < t.length; i++) {
      if (v[i] == null) { pen = false; continue; }
      d += (pen ? "L" : "M") + X(t[i]).toFixed(1) + "," + Y(v[i]!).toFixed(1);
      pen = true;
    }
    return d;
  }
  let clipId = 0;
  function clipTo(svg: Element, x: number, y: number, w: number, hgt: number) {
    const id = "clip" + ++clipId;
    const cp = s("clipPath", { id }, s("defs", {}, svg));
    s("rect", { x, y, width: w, height: hgt }, cp);
    return "url(#" + id + ")";
  }
  function frame(svg: SVGSVGElement, height: number) {
    clear(svg);
    const W = Math.max(300, Math.round(svg.getBoundingClientRect().width || (svg.parentNode as Element).clientWidth));
    svg.setAttribute("viewBox", "0 0 " + W + " " + height);
    svg.setAttribute("height", String(height));
    return W;
  }
  function legend(id: string, items: LegendItem[]) {
    const ul = document.getElementById(id)!;
    clear(ul);
    for (const it of items) {
      const li = h("li");
      const key = h("span", it.rect ? "key-rect" : "key-line");
      key.style.background = it.color;
      if (it.opacity) key.style.opacity = String(it.opacity);
      li.append(key, document.createTextNode(it.label));
      ul.append(li);
    }
  }
  function statusChip(ok: boolean, text: string, badWord = "failing") {
    const chip = h("span", "status " + (ok ? "ok" : "bad"));
    const icon = h("span", "icon", ok ? "✓" : "✕");
    icon.setAttribute("aria-hidden", "true");
    chip.append(icon, document.createTextNode(ok ? text : text + " · " + badWord));
    return chip;
  }

  // ---------- tooltip ----------
  const tip = $("#tooltip");
  function showTip(x: number, y: number, title: string, rows: TipRow[]) {
    clear(tip);
    tip.append(h("div", "tip-title", title));
    for (const r of rows) {
      const row = h("div", "tip-row");
      if (r.color) {
        const key = h("span", r.rect ? "key-rect" : "key-line");
        key.style.background = r.color;
        row.append(key);
      }
      row.append(h("strong", null, r.value), h("span", "tip-label", r.label));
      tip.append(row);
    }
    tip.hidden = false;
    const b = tip.getBoundingClientRect();
    let left = x + 14, top = y + 14;
    if (left + b.width > innerWidth - 8) left = x - b.width - 14;
    if (top + b.height > innerHeight - 8) top = y - b.height - 14;
    tip.style.left = Math.max(8, left) + "px";
    tip.style.top = Math.max(8, top) + "px";
  }
  function hideTip() { tip.hidden = true; }
  function hoverable(el: SVGElement, title: string, rows: TipRow[]) {
    el.setAttribute("tabindex", "0");
    el.setAttribute("aria-label", title + ": " + rows.map((r) => r.value + " " + r.label).join(", "));
    el.style.cursor = "default";
    el.addEventListener("pointermove", (e) => showTip(e.clientX, e.clientY, title, rows));
    el.addEventListener("pointerleave", hideTip);
    el.addEventListener("focus", () => { const b = el.getBoundingClientRect(); showTip(b.left + b.width / 2, b.bottom, title, rows); });
    el.addEventListener("blur", hideTip);
  }

  // ---------- generic time-series chart ----------
  // o: { t, xMax, yMin, yMax, unit, series:[{values,color,width,opacity,faint}], area:{hi,lo,color},
  //      bands:[{label, windows}], refs:[{y,label}], tip(i) -> rows, height }
  function timeChart(svg: SVGSVGElement, o: ChartOptions) {
    const H = o.height || 250;
    const W = frame(svg, H);
    const m = { l: 52, r: 16, t: 14, b: 30 };
    const X = linear(0, o.xMax, m.l, W - m.r);
    const ys = nice(o.yMin || 0, o.yMax, 4);
    const Y = linear(ys.lo, ys.hi, H - m.b, m.t);
    const pw = W - m.l - m.r, ph = H - m.t - m.b;

    const axes = s("g", {}, svg);
    ys.ticks.forEach((v, i) => {
      const isZero = Math.abs(v) < 1e-12 && ys.lo < 0;
      s("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: isZero ? "var(--axis)" : "var(--grid)", "shape-rendering": "crispEdges" }, axes);
      const text = tickText(v, ys.step) + (i === ys.ticks.length - 1 && o.unit ? " " + o.unit : "");
      label(axes, m.l - 8, Y(v) + 4, text, { "text-anchor": "end" });
    });
    s("line", { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b, stroke: "var(--axis)", "shape-rendering": "crispEdges" }, axes);
    const xs = nice(0, o.xMax, Math.max(3, Math.floor(pw / 80)));
    for (const v of xs.ticks) if (v <= o.xMax + 1e-9) label(axes, X(v), H - m.b + 16, tickText(v, xs.step), { "text-anchor": "middle" });
    label(axes, W - m.r, H - 1, "time (s)", { "text-anchor": "end" });

    const plot = s("g", { "clip-path": clipTo(svg, m.l, m.t, pw, ph) }, svg);
    let row = 0;
    for (const band of o.bands || []) {
      if (!band.windows.length) continue;
      for (const [a, b] of band.windows) {
        const x0 = X(Math.max(0, a)), x1 = X(Math.min(o.xMax, b));
        if (x1 <= x0) continue;
        s("rect", { x: x0, y: m.t, width: x1 - x0, height: ph, fill: "var(--band)" }, plot);
        if (x1 - x0 > band.label.length * 6 + 10) label(plot, x0 + 5, m.t + 12 + row * 13, band.label);
      }
      row++;
    }
    if (o.area) {
      const { hi, lo, color } = o.area;
      let d = "";
      for (let i = 0; i < o.t.length; i++) d += (i ? "L" : "M") + X(o.t[i]).toFixed(1) + "," + Y(hi[i]).toFixed(1);
      for (let i = o.t.length - 1; i >= 0; i--) d += "L" + X(o.t[i]).toFixed(1) + "," + Y(lo ? lo[i] : Math.max(0, ys.lo)).toFixed(1);
      s("path", { d: d + "Z", fill: color, "fill-opacity": 0.12 }, plot);
      s("path", { d: linePath(o.t, hi, X, Y), fill: "none", stroke: color, "stroke-opacity": 0.55, "stroke-width": 1 }, plot);
      if (lo) s("path", { d: linePath(o.t, lo, X, Y), fill: "none", stroke: color, "stroke-opacity": 0.55, "stroke-width": 1 }, plot);
    }
    for (const ref of o.refs || []) {
      s("line", { x1: m.l, x2: W - m.r, y1: Y(ref.y), y2: Y(ref.y), stroke: "var(--ink-2)", "stroke-width": 1 }, plot);
    }
    for (const se of o.series) {
      s("path", {
        d: linePath(o.t, se.values, X, Y), fill: "none", stroke: se.color, "stroke-width": se.width || 2,
        "stroke-opacity": se.opacity == null ? 1 : se.opacity, "stroke-linejoin": "round", "stroke-linecap": "round",
      }, plot);
    }

    const hover = s("g", { visibility: "hidden" }, svg);
    const vline = s("line", { y1: m.t, y2: H - m.b, stroke: "var(--axis)" }, hover);
    const dots = o.series.filter((se) => !se.faint).map((se) => ({
      se, c: s("circle", { r: 4, fill: se.color, stroke: "var(--surface)", "stroke-width": 2 }, hover),
    }));
    const hit = s("rect", { x: m.l, y: m.t, width: pw, height: ph, fill: "transparent" }, svg);
    let idx: number | null = null;
    function show(i: number, cx: number, cy: number) {
      idx = i;
      const xi = X(o.t[i]);
      hover.setAttribute("visibility", "visible");
      vline.setAttribute("x1", String(xi));
      vline.setAttribute("x2", String(xi));
      for (const { se, c } of dots) {
        const v = se.values[i];
        c.setAttribute("visibility", v == null ? "hidden" : "visible");
        if (v != null) { c.setAttribute("cx", String(xi)); c.setAttribute("cy", String(Y(Math.min(Math.max(v, ys.lo), ys.hi)))); }
      }
      showTip(cx, cy, "t = " + fmt(o.t[i]) + " s", o.tip(i));
    }
    function hide() { hover.setAttribute("visibility", "hidden"); hideTip(); }
    hit.addEventListener("pointermove", (e) => {
      const r = svg.getBoundingClientRect();
      show(nearest(o.t, X.invert((e.clientX - r.left) * (W / r.width))), e.clientX, e.clientY);
    });
    hit.addEventListener("pointerleave", hide);
    svg.onkeydown = (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      const step = Math.max(1, Math.round(o.t.length / 60));
      const i = Math.min(o.t.length - 1, Math.max(0, (idx == null ? 0 : idx) + (e.key === "ArrowRight" ? step : -step)));
      const r = svg.getBoundingClientRect();
      show(i, r.left + X(o.t[i]) * (r.width / W), r.top + 24);
    };
    svg.onblur = hide;
  }

  function bandsFor(sc: Scenario) {
    return (Object.keys(WINDOW_LABEL) as WindowKey[]).map((k) => ({ label: WINDOW_LABEL[k], windows: sc.windows[k] }));
  }

  // ---------- map ----------
  function mapChart(svg: SVGSVGElement, sc: Scenario, tr: Trace, cmp: Trace | null) {
    const H = 400;
    const W = frame(svg, H);
    const m = { l: 56, r: 16, t: 14, b: 34 };
    const pw = W - m.l - m.r, ph = H - m.t - m.b;
    const zones = sc.no_fly_zones || [];
    const [homeN, homeE] = sc.home || [0, 0];
    const E = tr.te.concat(tr.ee, sc.waypoints.map((w) => w[1]), [homeE], zones.flatMap((z) => [z[1] - z[2], z[1] + z[2]]));
    const N = tr.tn.concat(tr.en, sc.waypoints.map((w) => w[0]), [homeN], zones.flatMap((z) => [z[0] - z[2], z[0] + z[2]]));
    let e0 = Math.min(...E), e1 = Math.max(...E), n0 = Math.min(...N), n1 = Math.max(...N);
    const pad = Math.max(20, 0.06 * Math.max(e1 - e0, n1 - n0));
    e0 -= pad; e1 += pad; n0 -= pad; n1 += pad;
    const k = Math.min(pw / (e1 - e0), ph / (n1 - n0));  // same metres per pixel on both axes
    const ec = (e0 + e1) / 2, nc = (n0 + n1) / 2;
    const X = (e: number) => m.l + pw / 2 + (e - ec) * k;
    const Y = (n: number) => m.t + ph / 2 - (n - nc) * k;
    const eLo = ec - pw / 2 / k, eHi = ec + pw / 2 / k, nLo = nc - ph / 2 / k, nHi = nc + ph / 2 / k;
    const step = nice(eLo, eHi, Math.max(3, Math.floor(pw / 90))).step;

    const axes = s("g", {}, svg);
    for (let v = Math.ceil(eLo / step) * step; v <= eHi; v += step) {
      s("line", { x1: X(v), x2: X(v), y1: m.t, y2: H - m.b, stroke: "var(--grid)", "shape-rendering": "crispEdges" }, axes);
      label(axes, X(v), H - m.b + 16, tickText(v, step), { "text-anchor": "middle" });
    }
    for (let v = Math.ceil(nLo / step) * step; v <= nHi; v += step) {
      s("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: "var(--grid)", "shape-rendering": "crispEdges" }, axes);
      label(axes, m.l - 8, Y(v) + 4, tickText(v, step), { "text-anchor": "end" });
    }
    label(axes, W - m.r, H - 1, "east (m)", { "text-anchor": "end" });
    label(axes, m.l - 8, m.t - 3, "north (m)", { "text-anchor": "end" });

    const plot = s("g", { "clip-path": clipTo(svg, m.l, m.t, pw, ph) }, svg);
    const fenceR = sc.fence_radius * k;
    s("circle", { cx: X(homeE), cy: Y(homeN), r: fenceR, fill: "none", stroke: "var(--ink-2)", "stroke-width": 1 }, plot);
    const fx = X(homeE) + fenceR * Math.SQRT1_2, fy = Y(homeN) - fenceR * Math.SQRT1_2;
    if (fx > m.l && fx < W - m.r - 50 && fy > m.t + 10 && fy < H - m.b) label(plot, fx + 6, fy, "geofence " + fmt(sc.fence_radius, 0) + " m");

    for (const [zn, ze, zr, popAt, until] of zones) {
      const timing = until != null ? " " + fmt(popAt, 0) + "–" + fmt(until, 0) + " s" : popAt > 0 ? " from " + fmt(popAt, 0) + " s" : "";
      s("circle", { cx: X(ze), cy: Y(zn), r: zr * k, fill: "var(--s3)", "fill-opacity": 0.14, stroke: "var(--s3)", "stroke-width": 1.5 }, plot);
      label(plot, X(ze), Y(zn) + 4, "no-fly" + timing, { "text-anchor": "middle", class: "ink" });
    }
    const route = [[homeN, homeE], ...sc.waypoints, [homeN, homeE]];
    s("path", { d: route.map((p, i) => (i ? "L" : "M") + X(p[1]).toFixed(1) + "," + Y(p[0]).toFixed(1)).join(""), fill: "none", stroke: "var(--axis)", "stroke-width": 1 }, plot);
    for (const w of sc.waypoints) s("circle", { cx: X(w[1]), cy: Y(w[0]), r: 2.5, fill: "var(--axis)" }, plot);

    const path = (east: number[], north: number[]) => east.map((e, i) => (i ? "L" : "M") + X(e).toFixed(1) + "," + Y(north[i]).toFixed(1)).join("");
    s("path", { d: path(tr.ee, tr.en), fill: "none", stroke: "var(--s2)", "stroke-width": 2, "stroke-linejoin": "round" }, plot);
    s("path", { d: path(tr.te, tr.tn), fill: "none", stroke: "var(--s1)", "stroke-width": 2, "stroke-linejoin": "round" }, plot);
    if (cmp) {
      s("path", { d: path(cmp.ee, cmp.en), fill: "none", stroke: "var(--s2)", "stroke-width": 1.5, "stroke-dasharray": "5 4", "stroke-opacity": 0.8 }, plot);
      s("path", { d: path(cmp.te, cmp.tn), fill: "none", stroke: "var(--s1)", "stroke-width": 1.5, "stroke-dasharray": "5 4", "stroke-opacity": 0.8 }, plot);
    }
    for (const [pn, pe] of tr.sar_targets || []) {
      const g = s("g", { stroke: "var(--ink)", "stroke-width": 2 }, plot);
      s("line", { x1: X(pe) - 4, x2: X(pe) + 4, y1: Y(pn) - 4, y2: Y(pn) + 4 }, g);
      s("line", { x1: X(pe) - 4, x2: X(pe) + 4, y1: Y(pn) + 4, y2: Y(pn) - 4 }, g);
    }
    for (const [kn, ke, ksig, kt] of tr.sar_tracks || []) {
      const c = s("circle", { cx: X(ke), cy: Y(kn), r: Math.max(4, 3 * ksig * k), fill: "none", stroke: "var(--s2)", "stroke-width": 1.5 }, plot);
      hoverable(c, "Track confirmed at " + fmt(kt, 1) + " s", [{ value: fmt(3 * ksig, 1) + " m", label: "3-sigma geolocation", color: "var(--s2)" }]);
    }

    s("rect", { x: X(homeE) - 5, y: Y(homeN) - 5, width: 10, height: 10, rx: 2, fill: "var(--ink)", stroke: "var(--surface)", "stroke-width": 2 }, plot);
    label(plot, X(homeE) + 10, Y(homeN) + 16, "home", { class: "ink" });
    const decision = tr.events.find((e) => e.kind === "rth" || e.kind === "emergency");
    if (decision) {
      const i = nearest(tr.t, decision.t);
      s("circle", { cx: X(tr.te[i]), cy: Y(tr.tn[i]), r: 5, fill: "var(--ink)", stroke: "var(--surface)", "stroke-width": 2 }, plot);
      const reason = decision.kind === "rth" ? "return home: " + decision.detail.split(":")[0].replace("_", " ") : "emergency landing";
      const right = X(tr.te[i]) < W - 190;
      label(plot, X(tr.te[i]) + (right ? 10 : -10), Y(tr.tn[i]) - 8, reason, { class: "ink", "text-anchor": right ? "start" : "end" });
    }

    const hover = s("g", { visibility: "hidden" }, svg);
    const link = s("line", { stroke: "var(--ink-2)", "stroke-width": 1 }, hover);
    const dotT = s("circle", { r: 4, fill: "var(--s1)", stroke: "var(--surface)", "stroke-width": 2 }, hover);
    const dotE = s("circle", { r: 4, fill: "var(--s2)", stroke: "var(--surface)", "stroke-width": 2 }, hover);
    const hit = s("rect", { x: m.l, y: m.t, width: pw, height: ph, fill: "transparent" }, svg);
    hit.addEventListener("pointermove", (e) => {
      const r = svg.getBoundingClientRect();
      const px = (e.clientX - r.left) * (W / r.width), py = (e.clientY - r.top) * (W / r.width);
      let best = 0, bestD = Infinity;
      for (let i = 0; i < tr.t.length; i++) {
        const d = (X(tr.te[i]) - px) ** 2 + (Y(tr.tn[i]) - py) ** 2;
        if (d < bestD) { bestD = d; best = i; }
      }
      if (bestD > 40 * 40) { hover.setAttribute("visibility", "hidden"); hideTip(); return; }
      const i = best;
      hover.setAttribute("visibility", "visible");
      for (const [el, ex, ny] of [[dotT, tr.te[i], tr.tn[i]], [dotE, tr.ee[i], tr.en[i]]] as const) { el.setAttribute("cx", String(X(ex))); el.setAttribute("cy", String(Y(ny))); }
      link.setAttribute("x1", String(X(tr.te[i]))); link.setAttribute("y1", String(Y(tr.tn[i])));
      link.setAttribute("x2", String(X(tr.ee[i]))); link.setAttribute("y2", String(Y(tr.en[i])));
      showTip(e.clientX, e.clientY, "t = " + fmt(tr.t[i]) + " s", [
        { value: fmt(tr.err[i], 2) + " m", label: "estimate off by", color: "var(--s2)" },
        { value: fmt(tr.sig3[i], 1) + " m", label: "filter 3-sigma" },
        { value: fmt(tr.tn[i], 0) + " N, " + fmt(tr.te[i], 0) + " E", label: "true position", color: "var(--s1)" },
      ]);
    });
    hit.addEventListener("pointerleave", () => { hover.setAttribute("visibility", "hidden"); hideTip(); });

    const now = s("g", { "pointer-events": "none" }, svg);
    const ring = s("circle", { fill: "var(--s2)", "fill-opacity": 0.12, stroke: "var(--s2)", "stroke-width": 1 }, now);
    const nowE = s("circle", { r: 5, fill: "var(--s2)", stroke: "var(--surface)", "stroke-width": 2 }, now);
    const nowT = s("circle", { r: 5, fill: "var(--s1)", stroke: "var(--surface)", "stroke-width": 2 }, now);
    return (i: number) => {
      nowT.setAttribute("cx", String(X(tr.te[i]))); nowT.setAttribute("cy", String(Y(tr.tn[i])));
      nowE.setAttribute("cx", String(X(tr.ee[i]))); nowE.setAttribute("cy", String(Y(tr.en[i])));
      ring.setAttribute("cx", String(X(tr.ee[i]))); ring.setAttribute("cy", String(Y(tr.en[i]))); ring.setAttribute("r", String(Math.max(0, tr.sig3[i] * k)));
    };
  }

  // ---------- behavior + sensor timeline ----------
  function timelineChart(svg: SVGSVGElement, sc: Scenario, tr: Trace) {
    const rows: { key: "behavior" | WindowKey; label: string; h: number }[] = [
      { key: "behavior", label: "Behavior tree", h: 28 },
      { key: "gps", label: "GPS", h: 8 },
      { key: "vo", label: "Visual odometry", h: 8 },
      { key: "link", label: "C2 link", h: 8 },
    ];
    if (sc.windows.glitch.length) rows.push({ key: "glitch", label: "GPS glitch", h: 8 });
    const gap = 16, m = { l: 118, r: 16, t: 6, b: 30 };
    const H = m.t + rows.reduce((a, r) => a + r.h, 0) + gap * (rows.length - 1) + m.b;
    const W = frame(svg, H);
    const tEnd = tr.t[tr.t.length - 1];
    const X = linear(0, tEnd, m.l, W - m.r);
    const xs = nice(0, tEnd, Math.max(3, Math.floor((W - m.l - m.r) / 80)));
    for (const v of xs.ticks) {
      if (v > tEnd + 1e-9) continue;
      s("line", { x1: X(v), x2: X(v), y1: m.t, y2: H - m.b, stroke: "var(--grid)", "shape-rendering": "crispEdges" }, svg);
      label(svg, X(v), H - m.b + 16, tickText(v, xs.step), { "text-anchor": "middle" });
    }
    label(svg, W - m.r, H - 1, "time (s)", { "text-anchor": "end" });


    let y = m.t;
    for (const row of rows) {
      label(svg, m.l - 12, y + row.h / 2 + 4, row.label, { "text-anchor": "end", class: "ink" });
      if (row.key === "behavior") {
        for (const [t0, t1, branch, leaf] of tr.segments) {
          const x0 = X(t0) + 1, w = Math.max(1, X(t1) - X(t0) - 2);
          const block = s("rect", { x: x0, y, width: w, height: row.h, rx: 4, fill: BRANCH[branch] || "var(--ink-2)" }, svg);
          const name = LEAF_LABEL[leaf] || leaf;
          if (name.length * 6.6 + 14 < w) label(svg, x0 + 7, y + row.h / 2 + 4, name, { class: "in-fill" }).style.pointerEvents = "none";
          hoverable(block, name, [
            { value: fmt(t0) + "–" + fmt(t1) + " s", label: BRANCH_LABEL[branch] || branch, color: BRANCH[branch], rect: true },
          ]);
        }
      } else {
        s("rect", { x: m.l, y, width: W - m.l - m.r, height: row.h, rx: 4, fill: "var(--track)" }, svg);
        for (const [a, b] of sc.windows[row.key]) {
          const t0 = Math.max(0, a), t1 = Math.min(tEnd, b);
          if (t1 <= t0) continue;
          const lost = s("rect", { x: X(t0), y, width: Math.max(2, X(t1) - X(t0)), height: row.h, rx: 4, fill: "var(--ink-2)" }, svg);
          hoverable(lost, row.key === "glitch" ? "GPS glitch" : row.label + " lost", [
            { value: fmt(a, 0) + "–" + fmt(b, 0) + " s", label: "scheduled in the scenario", color: "var(--ink-2)", rect: true },
          ]);
        }
      }
      y += row.h + gap;
    }
  }

  // ---------- tables and tiles ----------
  function tiles() {
    const o = D.overview, box = $("#tiles");
    clear(box);
    const allPass = o.runs_passed === o.runs_total;
    const items = [
      { hero: true, label: "Runs meeting every expectation", value: o.runs_passed + " / " + o.runs_total,
        note: D.scenarios.length + " scenarios × " + D.meta.seeds + " seeds · " + D.meta.simulated_minutes + " simulated minutes", ok: allPass },
      { label: "Average NEES across seeds", value: fmt(o.anees_mean, 2), note: "A consistent filter scores 3.00 · in bounds for " + o.ensemble_passed + " of " + o.ensemble_checked + " checked scenarios" },
      { label: "Worst drift without GPS", value: fmt(o.worst_denied_error) + " m", note: fmt(o.denied_seconds, 0) + " s of jamming, worst of " + D.meta.seeds + " seeds" },
      { label: "Lost-link decision time", value: fmt(o.worst_link_reaction) + " s", note: "From link loss to the return-home decision, worst seed" },
      { label: "Geofence margin", value: fmt(o.fence_margin) + " m", note: "Closest approach to the boundary across all seeds" },
    ];
    for (const it of items) {
      const tile = h("div", "tile" + (it.hero ? " hero" : ""));
      tile.append(h("p", "label", it.label), h("p", "value", it.value));
      const note = h("p", "note");
      if (it.hero) note.append(statusChip(it.ok, it.ok ? "all passing" : "some failing"), document.createTextNode(" · "));
      note.append(document.createTextNode(it.note));
      tile.append(note);
      box.append(tile);
    }
    $("#meta").textContent = D.meta.runs + " closed-loop runs in " + D.meta.wall_seconds + " s · build " + D.meta.commit + " · generated " + D.meta.generated;
  }

  function scenarioTable() {
    const body = $("#scenario-table tbody");
    clear(body);
    const failingOnly = $<HTMLInputElement>("#failing-only").checked;
    for (const sc of D.scenarios) {
      if (failingOnly && sc.passed === sc.total && sc.ensemble_passed !== false) continue;
      const tr = h("tr", "selectable");
      tr.setAttribute("aria-selected", String(sc.name === state.scenario));
      const name = h("td");
      const button = h("button", "row-button", sc.name);
      button.type = "button";
      name.append(button, h("span", "desc", sc.description));
      const expected = h("td");
      expected.append(h("code", null, sc.expected));
      const runs = h("td", "num");
      runs.append(statusChip(sc.passed === sc.total, sc.passed + "/" + sc.total));
      const nees = h("td", "num");
      if (sc.ensemble_passed === null) nees.textContent = "not checked";
      else nees.append(statusChip(sc.ensemble_passed, pct(sc.ensemble.inside)));
      const errors = sc.per_seed.map((p) => p.landing_error).filter(Number.isFinite) as number[];
      const landing = h("td", "num", errors.length ? fmt(Math.max(...errors), 1) + " m" : "–");
      tr.append(name, expected, runs, nees, landing);
      tr.addEventListener("click", () => {
        showView("explorer");
        select(sc.name);
        $("#pick-scenario").focus({ preventScroll: true });
        window.scrollTo(0, 0);
      });
      body.append(tr);
    }
    if (!body.children.length) {
      const empty = h("td", "sub", "No failing scenarios in this build.");
      empty.colSpan = 5;
      const row = h("tr");
      row.append(empty);
      body.append(row);
    }
  }

  function checksTable(sc: Scenario) {
    const body = $("#checks tbody");
    clear(body);
    for (const c of sc.checks) {
      const row = h("tr");
      const worst = c.worst == null ? "Missing" : typeof c.worst === "number" ? fmt(c.worst, c.worst < 10 ? 2 : 1) : String(c.worst);
      const passing = h("td", "num");
      passing.append(statusChip(c.passed === c.total, c.total === 1 ? (c.passed ? "pass" : "fail") : c.passed + "/" + c.total));
      row.append(h("td", null, c.label), h("td", "num", worst), h("td", "num", c.limit), passing);
      body.append(row);
    }
  }

  function eventsTable(tr: Trace) {
    const body = $("#events tbody");
    clear(body);
    for (const e of tr.events) {
      const row = h("tr");
      row.append(h("td", "num", fmt(e.t)), h("td", null, EVENT_LABEL[e.kind] || e.kind), h("td", null, e.detail));
      body.append(row);
    }
  }

  // ---------- explorer ----------
  function renderExplorer() {
    const sc = D.scenarios.find((x) => x.name === state.scenario)!;
    const seeds = Object.keys(sc.traces);
    if (!sc.traces[state.seed!]) state.seed = seeds[0];
    const tr = sc.traces[state.seed!];
    const tEnd = tr.t[tr.t.length - 1];
    $("#scenario-desc").textContent = sc.description;

    const seedPick = $<HTMLSelectElement>("#pick-seed");
    clear(seedPick);
    for (const seed of seeds) {
      const opt = h("option", null, "Seed " + seed);
      opt.value = seed;
      seedPick.append(opt);
    }
    seedPick.value = state.seed!;
    $<HTMLSelectElement>("#pick-scenario").value = sc.name;
    const cmpPick = $<HTMLSelectElement>("#pick-compare");
    clear(cmpPick);
    cmpPick.append(Object.assign(h("option", null, "None"), { value: "" }));
    for (const seed of seeds) if (seed !== state.seed) cmpPick.append(Object.assign(h("option", null, "Seed " + seed), { value: seed }));
    if (!sc.traces[state.compare] || state.compare === state.seed) state.compare = "";
    cmpPick.value = state.compare;
    const cmp = state.compare ? sc.traces[state.compare] : null;

    legend("map-legend", ([
      { label: "True path", color: "var(--s1)" },
      { label: "Estimated path", color: "var(--s2)" },
      { label: "Planned route", color: "var(--axis)" },
    ] as LegendItem[]).concat(cmp ? [{ label: "Seed " + state.compare + " (dashed)", color: "var(--ink-2)" }] : [],
      (sc.no_fly_zones || []).length ? [{ label: "No-fly zone", color: "var(--s3)", rect: true, opacity: 0.4 }] : [],
      (tr.sar_targets || []).length && !inDepth() ? [{ label: "Person (×) and track", color: "var(--s2)" }] : [],
      inDepth() ? [{ label: "Other seeds, by number", color: "var(--ink)", opacity: 0.4 }] : [], inDepth() && sc.passed < sc.total ? [{ label: "Failed seeds", color: "var(--critical-text)" }] : []));
    const place = mapChart($<SVGSVGElement>("#map"), sc, tr, cmp);
    showRun(sc, tr);
    scrubber(tr, place);

    legend("err-legend", [
      { label: "Position error", color: "var(--s1)" },
      { label: "Filter 3-sigma bound", color: "var(--s2)", rect: true, opacity: 0.35 },
      { label: "Sensor outage", color: "var(--band)", rect: true },
    ]);
    timeChart($<SVGSVGElement>("#err"), {
      t: tr.t, xMax: tEnd, yMax: Math.max(1, ...tr.err, ...tr.sig3), unit: "m", bands: bandsFor(sc), height: 360,
      area: { hi: tr.sig3, color: "var(--s2)" },
      series: ([{ values: tr.err, color: "var(--s1)" }] as Series[]).concat(cmp ? [{ values: tr.t.map((t) => cmp.err[nearest(cmp.t, t)]), color: "var(--s1)", width: 1.5, opacity: 0.5 }] : []),
      tip: (i) => ([
        { value: fmt(tr.err[i], 2) + " m", label: "position error", color: "var(--s1)" },
      ] as TipRow[]).concat(cmp ? [{ value: fmt(cmp.err[nearest(cmp.t, tr.t[i])], 2) + " m", label: "seed " + state.compare }] : [], [

        { value: fmt(tr.sig3[i], 2) + " m", label: "3-sigma bound", color: "var(--s2)" },
      ]),
    });

    legend("timeline-legend", [
      { label: "Mission branch", color: BRANCH.Mission, rect: true },
      { label: "Return-to-home branch", color: BRANCH.ReturnToHome, rect: true },
      { label: "Emergency-land branch", color: BRANCH.EmergencyLand, rect: true },
      { label: "Sensor or link lost", color: "var(--ink-2)", rect: true },
    ]);
    timelineChart($<SVGSVGElement>("#timeline"), sc, tr);

    const ens = sc.ensemble;
    const median = ens.t.map((_, i) => {
      const v = ens.err.map((e) => e[i]).sort((a, b) => a - b);
      return v[Math.floor(v.length / 2)];
    });
    const worst = ens.t.map((_, i) => Math.max(...ens.err.map((e) => e[i])));
    $("#ens-sub").textContent = "Each faint line is one of " + ens.err.length + " seeds. Same scenario, different sensor noise and biases.";
    legend("ens-legend", [
      { label: "One seed", color: "var(--s1)", opacity: 0.35 },
      { label: "Median error", color: "var(--s1)" },
      { label: "Median 3-sigma bound", color: "var(--s2)" },
    ]);
    timeChart($<SVGSVGElement>("#ens"), {
      t: ens.t, xMax: ens.t[ens.t.length - 1], yMax: Math.max(1, ...worst, ...ens.sig3_median), unit: "m", bands: bandsFor(sc),
      series: ens.err.map((e): Series => ({ values: e, color: "var(--s1)", width: 1, opacity: 0.22, faint: true }))
        .concat([{ values: median, color: "var(--s1)" }, { values: ens.sig3_median, color: "var(--s2)" }]),
      tip: (i) => [
        { value: fmt(median[i], 2) + " m", label: "median error", color: "var(--s1)" },
        { value: fmt(worst[i], 2) + " m", label: "worst seed" },
        { value: fmt(ens.sig3_median[i], 2) + " m", label: "median 3-sigma", color: "var(--s2)" },
      ],
    });

    const [lo, hi] = ens.bounds;
    $("#nees-sub").textContent = "Averaged over " + ens.err.length + " seeds. Inside the 95% band " + pct(ens.inside) +
      " of the time; mean " + fmt(ens.mean, 2) + ". Above the band means the filter is overconfident.";
    legend("nees-legend", [
      { label: "Average NEES", color: "var(--s1)" },
      { label: "95% chi-square band", color: "var(--ink-2)", rect: true, opacity: 0.3 },
      { label: "Ideal value, 3", color: "var(--ink-2)" },
    ]);
    timeChart($<SVGSVGElement>("#nees"), {
      t: ens.t, xMax: ens.t[ens.t.length - 1], yMax: Math.max(hi * 1.5, Math.min(12, Math.max(...ens.anees))),
      bands: bandsFor(sc), area: { hi: ens.t.map(() => hi), lo: ens.t.map(() => lo), color: "var(--ink-2)" },
      refs: [{ y: 3 }],
      series: [{ values: ens.anees, color: "var(--s1)" }],
      tip: (i) => [
        { value: fmt(ens.anees[i], 2), label: "average NEES", color: "var(--s1)" },
        { value: fmt(lo, 2) + "–" + fmt(hi, 2), label: "95% band" },
      ],
    });

    const lim = Math.max(0.05, ...tr.bvo_t.map(Math.abs), ...tr.bvo_e.map(Math.abs)) * 1.15;
    legend("bias-legend", [
      { label: "True bias", color: "var(--s1)" },
      { label: "Filter estimate", color: "var(--s2)" },
    ]);
    timeChart($<SVGSVGElement>("#bias"), {
      t: tr.t, xMax: tEnd, yMin: -lim, yMax: lim, unit: "m/s", bands: bandsFor(sc),
      series: [{ values: tr.bvo_t, color: "var(--s1)" }, { values: tr.bvo_e, color: "var(--s2)" }],
      tip: (i) => [
        { value: fmt(tr.bvo_t[i], 3) + " m/s", label: "true bias", color: "var(--s1)" },
        { value: fmt(tr.bvo_e[i], 3) + " m/s", label: "estimate", color: "var(--s2)" },
      ],
    });

    checksTable(sc);
    eventsTable(tr);
  }

  // ---------- state and run selection ----------
  // The run on show: scenario name, seed (a key of its traces; null for the first) and the seed overlaid, if any.
  const state: { scenario: string; seed: string | null; compare: string } = { scenario: D.scenarios[0].name, seed: null, compare: "" };
  const fromHash = location.hash.slice(1).split("/");
  if (D.scenarios.some((x) => x.name === fromHash[0])) {
    state.scenario = fromHash[0];
    state.seed = fromHash[1] || null;
  } else if (D.scenarios.some((x) => x.name === "gps_denied_survey")) {
    state.scenario = "gps_denied_survey";
  }

  function select(name: string, seed?: string) {
    if (name !== state.scenario) state.compare = "";
    state.scenario = name;
    state.seed = seed || null;
    renderAll();
  }

  // ---------- 3D ----------
  // live/runs.ts flies every seed in a frame of its own. It gets the run on show and the time, and rests while it is not on screen.
  const runs = $<HTMLIFrameElement>("#runs");
  const inDepth = () => !runs.hidden;
  let sendRun = () => {};
  function showRun(sc: Scenario, tr: Trace) {
    sendRun = () => runs.dispatchEvent(new CustomEvent("show-run", { detail: {
      scenario: sc.name, seed: Number(state.seed), home: sc.home || [0, 0], fence_radius: sc.fence_radius, waypoints: sc.waypoints, no_fly_zones: sc.no_fly_zones || [], windows: sc.windows,
      t: tr.t, en: tr.en, ee: tr.ee, err: tr.err, sig3: tr.sig3, segments: tr.segments, events: tr.events,
    } }));
    if (inDepth()) sendRun();
  }
  function setDepth(on: boolean) {
    if (on && !runs.hasAttribute("src")) runs.src = "live/runs.html";
    if (!on) runs.dispatchEvent(new Event("rest"));
    runs.hidden = !on;
    $("#map").toggleAttribute("hidden", on);
    $("#flight").classList.toggle("wide", on);
    $("#flat").setAttribute("aria-pressed", String(!on));
    $("#solid").setAttribute("aria-pressed", String(on));
    renderExplorer();
  }
  runs.addEventListener("view-ready", () => { sendRun(); $("#scrub").dispatchEvent(new Event("input")); });
  $("#flat").addEventListener("click", () => setDepth(false));
  $("#solid").addEventListener("click", () => setDepth(true));
  $("#dimensions").hidden = location.protocol === "file:"; // a page from disk may not read the 3D world's files

  // ---------- playback ----------
  let playTimer = 0;
  function scrubber(tr: Trace, place: (i: number) => void) {
    const range = $<HTMLInputElement>("#scrub"), play = $("#play"), out = $("#scrub-label");
    cancelAnimationFrame(playTimer);
    play.textContent = "Play";
    const end = tr.t[tr.t.length - 1];
    if (+range.value > end) range.value = "0";
    range.max = String(end);
    const show = () => {
      const i = nearest(tr.t, +range.value);
      place(i);
      runs.dispatchEvent(new CustomEvent("show-time", { detail: +range.value }));
      out.textContent = "t = " + fmt(tr.t[i], 0) + " s · off by " + fmt(tr.err[i], 1) + " m";
    };
    range.oninput = show;
    play.onclick = () => {
      if (play.textContent === "Pause") { cancelAnimationFrame(playTimer); play.textContent = "Play"; return; }
      if (+range.value >= end) range.value = "0";
      play.textContent = "Pause";
      let t = +range.value, last = performance.now();
      const tick = (now: number) => {
        // A page that was away for a while goes on from where it was.
        t = Math.min(end, t + Math.min(100, Math.max(0, now - last)) / 1000 * +$<HTMLSelectElement>("#rate").value);
        last = now;
        range.value = String(t);
        show();
        if (t < end) playTimer = requestAnimationFrame(tick); else play.textContent = "Play";
      };
      playTimer = requestAnimationFrame(tick);
    };
    show();
  }

  // ---------- CSV ----------
  function downloadCsv() {
    const cols: (keyof SeedResult)[] = ["seed", "passed", "outcome", "rmse_h", "max_err", "landing_error", "rth_time", "min_battery"];
    const quote = (v: unknown) => (v == null ? "" : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v));
    const lines = [["scenario"].concat(cols, ["failed"]).join(",")];
    for (const sc of D.scenarios) for (const p of sc.per_seed) lines.push(([sc.name] as unknown[]).concat(cols.map((c) => p[c]), [p.failed.join("; ")]).map(quote).join(","));
    const a = h("a");
    a.href = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/csv" }));
    a.download = "kestrel-" + D.meta.commit + "-per-seed.csv";
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  // ---------- studies ----------
  function tableRows(id: string, rows: (string | number | Node)[][], numFrom = 2) {
    const body = $(id + " tbody");
    clear(body);
    for (const cells of rows) {
      const tr = h("tr");
      cells.forEach((c, i) => {
        const td = h("td", i >= numFrom || typeof c === "number" ? "num" : null);
        if (c instanceof Node) td.append(c); else td.textContent = String(c ?? ""); // JSON may hold null: shown empty, as before
        tr.append(td);
      });
      body.append(tr);
    }
  }

  function swarmStudy() {
    const sw = (D.swarm || []).find((x) => x.name === "swarm_search") || (D.swarm || [])[0];
    const card = $("#swarm-map").closest("article")!;
    if (!sw) { card.hidden = true; return; }
    const ex = sw.example;
    $("#swarm-sub").textContent = sw.description + " Across " + sw.seeds + " seeds every lane was finished in " +
      (sw.lanes_completed_min === 1 ? "every run" : pct(sw.lanes_completed_min ?? 0) + " of the worst run") +
      ", with " + (sw.duplicates_max ? "at most " + sw.duplicates_max : "no") + " lanes flown twice. Shown: seed 1.";
    const colors = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--ink-2)"];
    legend("swarm-legend", ex.agents.map((a, i) => ({
      label: "Drone " + a.id + (a.failed_at != null && a.failed_at >= 0 ? " (fails at " + fmt(a.failed_at, 0) + " s)" : ""), color: colors[i % colors.length],
    })).concat([{ label: "Survey lane", color: "var(--axis)" }]));
    const svg = $<SVGSVGElement>("#swarm-map"), H = 360, W = frame(svg, H), m = { l: 56, r: 16, t: 14, b: 34 };
    // track samples are [t, north, east]; lanes are [n0, e0, n1, e1]
    const pts = ex.agents.flatMap((a) => a.track.map((p) => [p[1], p[2]])).concat(ex.lanes.flatMap((l) => [[l[0], l[1]], [l[2], l[3]]]));
    const n0 = Math.min(...pts.map((p) => p[0])) - 20, n1 = Math.max(...pts.map((p) => p[0])) + 20;
    const e0 = Math.min(...pts.map((p) => p[1])) - 20, e1 = Math.max(...pts.map((p) => p[1])) + 20;
    const k = Math.min((W - m.l - m.r) / (e1 - e0), (H - m.t - m.b) / (n1 - n0));
    const X = (e: number) => m.l + (e - e0) * k, Y = (n: number) => H - m.b - (n - n0) * k;
    const nt = nice(n0, n1, 4), et = nice(e0, e1, 5);
    for (const v of et.ticks) if (v >= e0 && v <= e1) label(svg, X(v), H - m.b + 16, tickText(v, et.step), { "text-anchor": "middle" });
    for (const v of nt.ticks) if (v >= n0 && v <= n1) label(svg, m.l - 8, Y(v) + 4, tickText(v, nt.step), { "text-anchor": "end" });
    label(svg, W - m.r, H - 1, "east (m)", { "text-anchor": "end" });
    ex.lanes.forEach((l, i) => {
      const by = ex.lane_done_by[i];
      const line = s("line", { x1: X(l[1]), y1: Y(l[0]), x2: X(l[3]), y2: Y(l[2]), stroke: by >= 0 ? colors[by % colors.length] : "var(--axis)", "stroke-width": 8, "stroke-opacity": 0.18, "stroke-linecap": "round" }, svg);
      hoverable(line, "Lane " + (i + 1), [{ value: by >= 0 ? "drone " + by : "not finished", label: by >= 0 ? "finished it at " + fmt(ex.lane_done_at[i], 0) + " s" : "" }]);
    });
    ex.agents.forEach((a, i) => {
      s("path", { d: a.track.map((p, j) => (j ? "L" : "M") + X(p[2]).toFixed(1) + "," + Y(p[1]).toFixed(1)).join(""), fill: "none", stroke: colors[i % colors.length], "stroke-width": 1.8, "stroke-linejoin": "round" }, svg);
      if (a.failed_at != null && a.failed_at >= 0) {
        const p = a.track[a.track.length - 1];
        label(svg, X(p[2]) + 6, Y(p[1]) - 6, "✕ drone " + a.id + " lost", { class: "ink" });
      }
    });
    tableRows("#swarm-table", ex.agents.map((a) => [
      "Drone " + a.id, a.outcome, ex.lane_done_by.filter((b) => b === a.id).length,
      a.failed_at != null && a.failed_at >= 0 ? fmt(a.failed_at, 0) + " s" : "–",
    ]));
  }

  function filterStudy() {
    const f = D.filters;
    const card = $("#filters-table").closest("article")!;
    if (!f) { card.hidden = true; return; }
    const NAME: Record<string, string> = { eskf: "Error-state EKF", ieskf: "Iterated ESKF", ukf: "Unscented (UKF)", iekf: "Invariant EKF" };
    $("#filters-sub").textContent = "Same scenarios and seeds (" + f.seeds + " each); only the filter changes. NEES in band is the share of time the seed-averaged NEES sits inside its 95% chi-square band.";
    tableRows("#filters-table", f.rows.map((r) => [r.scenario, NAME[r.filter] || r.filter, pct(r.inside), fmt(r.anees, 2), fmt(r.rmse, 2) + " m", fmt(r.worst, 1) + " m"]));
    const bench = $("#bench-table");
    bench.hidden = !f.bench.length;
    tableRows("#bench-table", f.bench.map((b) => [
      NAME[b.filter] || b.filter, b.op, fmt(b.us, 2) + " µs", b.allocations,
      b.calls && !b.op.startsWith("predict") ? b.accepted + "/" + b.calls : "–",
    ]));
  }

  function sweepStudy() {
    const sw = D.sweep;
    const card = $("#sweep").closest("article")!;
    if (!sw) { card.hidden = true; return; }
    $("#sweep-sub").textContent = "gps_denied_survey with the outage and VO bias changed; each cell is the worst of " + sw.seeds + " seeds. Stronger colour means more drift.";
    const svg = $<SVGSVGElement>("#sweep"), H = 300, W = frame(svg, H), m = { l: 70, r: 16, t: 10, b: 44 };
    const cw = (W - m.l - m.r) / sw.biases.length, ch = (H - m.t - m.b) / sw.lengths.length;
    const all = sw.worst.flat(), lo = Math.min(...all), hi = Math.max(...all);
    sw.lengths.forEach((len, r) => {
      label(svg, m.l - 8, m.t + (r + 0.5) * ch + 4, len + " s", { "text-anchor": "end" });
      sw.biases.forEach((b, c) => {
        const v = sw.worst[r][c], f = (v - lo) / ((hi - lo) || 1);
        const x = m.l + c * cw, y = m.t + r * ch;
        const cell = s("rect", { x: x + 1, y: y + 1, width: cw - 2, height: ch - 2, rx: 3, fill: "var(--s1)", "fill-opacity": 0.12 + 0.88 * f }, svg);
        label(svg, x + cw / 2, y + ch / 2 + 4, fmt(v, 1) + " m", { "text-anchor": "middle", class: f > 0.55 ? "in-fill" : "ink" }).style.pointerEvents = "none";
        hoverable(cell, len + " s without GPS, VO bias σ " + b + " m/s", [{ value: fmt(v, 2) + " m", label: "worst horizontal error" }]);
      });
    });
    sw.biases.forEach((b, c) => label(svg, m.l + (c + 0.5) * cw, H - m.b + 16, String(b), { "text-anchor": "middle" }));
    label(svg, m.l + (W - m.l - m.r) / 2, H - 6, "VO bias sigma (m/s)", { "text-anchor": "middle" });
    label(svg, 4, m.t + 10, "outage", {});
  }

  function swarmsStudy() {
    const list = D.swarm || [];
    const card = $("#swarms-table").closest("article")!;
    if (!list.length) { card.hidden = true; return; }
    $("#swarms-sub").textContent = "Each scenario flown on " + list[0].seeds + " seeds. Pairs such as swarm_contested and swarm_contested_solo differ in one switch (here cooperative localization), so the difference is that feature's effect.";
    const dash = "–";
    tableRows("#swarms-table", list.map((s) => [
      s.name, s.custody == null && s.lanes_completed_min != null ? pct(s.lanes_completed_min) : dash, pct(s.completed_min), fmt(s.min_separation, 1) + " m",
      fmt(s.max_nav_error, 1) + " m", s.range_fusions ? fmt(s.range_fusions, 0) : dash, s.custody == null ? dash : pct(s.custody),
    ]), 1);
  }

  function contingencyStudy() {
    const c = D.contingency;
    const card = $("#contingency-table").closest("article")!;
    if (!c) { card.hidden = true; return; }
    $("#contingency-sub").textContent = c.episodes + " held-out flights, each battery-limited and often without GPS or visual odometry. A linear policy over six mission features was trained with the cross-entropy method; the shielded version keeps the battery rule as a hard floor, which is the one that can be trusted.";
    const NAME = { rules: "Hand-written behavior-tree rules", learned: "Learned policy", shielded: "Learned policy inside a battery floor" };
    tableRows("#contingency-table", (["rules", "learned", "shielded"] as const).filter((k) => c[k]).map((k) => [
      NAME[k], fmt(c[k]!.score, 3), pct(c[k]!.survey_flown), pct(c[k]!.came_down_away), pct(c[k]!.landed_off_home),
    ]), 1);
  }

  function realDataStudy() {
    const rd = D.real_data;
    const card = $("#real-table").closest("article")!;
    if (!rd) { card.hidden = true; return; }
    const r0 = rd.rows[0];
    $("#real-sub").textContent = "Real ADIS16448 IMU data from " + [...new Set(rd.rows.map((r) => r.sequence))].join(" and ") + " (ETH Zurich, non-commercial licence), scored against motion-capture truth over " +
      r0.seeds + " seeds of synthetic aiding. With datasheet IMU noise the filter is overconfident; inflating it 8× makes the aided flights consistent and all of them more accurate. The free-inertial seeds share one IMU log and drift the same way, so they are no test of consistency. Rows marked stereo VO replace the synthetic velocity with visual odometry computed from the sequence's own stereo cameras.";
    const MODE: Record<string, string> = { aided: "Aided throughout", denied: "Position fixes stop at 15 s", inertial: "Free-inertial after 15 s" };
    tableRows("#real-table", rd.rows.map((r) => [
      r.sequence + (r.imu_noise_scale === 1 ? " · datasheet noise" : " · noise ×" + r.imu_noise_scale) + (r.velocity === "stereo VO" ? " · stereo VO" : ""), MODE[r.mode] || r.mode,
      fmt(r.duration, 0) + " s", fmt(r.rmse_h, 3) + " m", fmt(r.max_h, 2) + " m", r.mode === "inertial" ? "ANEES " + fmt(r.anees, 2) : statusChip(r.anees > 1.5 && r.anees < 4.5, pct(r.nees_inside) + " · ANEES " + fmt(r.anees, 2), r.anees >= 4.5 ? "overconfident" : "underconfident"),
    ]));
  }
  function renderAll() {
    scenarioTable();
    renderExplorer();
    syncRun();
  }
  function syncRun() {
    const run = state.scenario + "/" + state.seed;
    if (frameElement) frameElement.dispatchEvent(new CustomEvent("run-selected", { detail: run }));
    else history.replaceState(null, "", "#" + run);
  }

  const scenarioPick = $<HTMLSelectElement>("#pick-scenario");
  for (const sc of D.scenarios) {
    const opt = h("option", null, sc.name);
    opt.value = sc.name;
    scenarioPick.append(opt);
  }
  scenarioPick.addEventListener("change", () => select(scenarioPick.value));
  $("#pick-seed").addEventListener("change", (e) => select(state.scenario, (e.target as HTMLSelectElement).value));
  $("#pick-compare").addEventListener("change", (e) => { state.compare = (e.target as HTMLSelectElement).value; renderExplorer(); });
  $("#failing-only").addEventListener("change", scenarioTable);
  $("#download-csv").addEventListener("click", downloadCsv);

  function pauseReview() {
    cancelAnimationFrame(playTimer);
    $("#play").textContent = "Play";
  }
  function showView(id: string | null) {
    pauseReview();
    if (id !== "explorer") runs.dispatchEvent(new Event("rest"));
    for (const button of document.querySelectorAll("nav button[aria-controls]")) {
      const panel = document.getElementById(button.getAttribute("aria-controls")!)!;
      panel.hidden = panel.id !== id;
      button.setAttribute("aria-pressed", String(!panel.hidden));
    }
    // Charts measure their own containers, so draw them only when the panel has a width.
    if (id === "studies") { swarmStudy(); sweepStudy(); }
    if (id === "explorer") renderExplorer();
  }
  for (const button of document.querySelectorAll("nav button[aria-controls]")) {
    button.addEventListener("click", () => showView(button.getAttribute("aria-controls")));
  }
  frameElement?.addEventListener("pause-review", () => { pauseReview(); runs.dispatchEvent(new Event("rest")); });
  frameElement?.addEventListener("open-run", (({ detail }: CustomEvent<string>) => {
    const [name, seed] = detail.split("/");
    if (D.scenarios.some((x) => x.name === name) && (name !== state.scenario || seed !== state.seed)) {
      showView("explorer");
      select(name, seed);
      window.scrollTo(0, 0);
    } else {
      syncRun();
    }
  }) as EventListener);

  let resizeTimer = 0;
  addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (!innerWidth) return;
      if (!$("#explorer").hidden) renderExplorer();
      if (!$("#studies").hidden) { swarmStudy(); sweepStudy(); }
    }, 150);
  });

  tiles();
  renderAll();
  filterStudy();
  swarmsStudy();
  contingencyStudy();
  realDataStudy();
})();
