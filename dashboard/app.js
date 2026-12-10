"use strict";
// Kestrel dashboard: renders window.KESTREL (written by tools/kestrel_tools/dashboard.py)
// as plain SVG. No dependencies, so it works from file:// and on GitHub Pages.
(function () {
  const D = window.KESTREL;
  if (!D) {
    document.querySelector("main").textContent = "data.js is missing. Build it with: python -m kestrel_tools.dashboard";
    return;
  }

  const NS = "http://www.w3.org/2000/svg";
  const ORDER = ["nominal", "gps_denied_survey", "gps_vo_loss", "gps_glitch", "link_loss", "low_battery", "geofence"];
  const BRANCH = { Mission: "var(--s1)", ReturnToHome: "var(--s2)", EmergencyLand: "var(--s3)" };
  const BRANCH_LABEL = { Mission: "Mission", ReturnToHome: "Return to home", EmergencyLand: "Emergency land" };
  const LEAF_LABEL = { FlyHome: "Fly home", LandInPlace: "Land in place" };
  const WINDOW_LABEL = { gps: "GPS lost", vo: "VO lost", link: "Link lost", glitch: "GPS glitch" };
  const EVENT_LABEL = {
    takeoff_complete: "Takeoff complete", survey_complete: "Survey complete", rth: "Return home decided",
    emergency: "Emergency landing decided", landed: "Landed", finished: "Run finished",
    gps_lost: "GPS lost", gps_restored: "GPS restored", vo_lost: "Visual odometry lost",
    vo_restored: "Visual odometry restored", link_lost: "C2 link lost", link_restored: "C2 link restored",
    gps_rejected: "GPS rejected by innovation gate", gps_accepted: "GPS accepted again",
  };

  D.scenarios.sort((a, b) => rank(a.name) - rank(b.name));
  function rank(name) { const i = ORDER.indexOf(name); return i < 0 ? ORDER.length : i; }

  // ---------- small helpers ----------
  const $ = (sel) => document.querySelector(sel);
  function h(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function s(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function label(parent, x, y, text, attrs) {
    const t = s("text", Object.assign({ x, y }, attrs || {}), parent);
    t.textContent = text;
    return t;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  const fmt = (v, d = 1) => (v == null || Number.isNaN(v) ? "–" : Number(v).toFixed(d).replace("-", "−"));
  const pct = (v) => (v == null ? "–" : Math.round(v * 100) + "%");

  function linear(d0, d1, r0, r1) {
    const k = (r1 - r0) / ((d1 - d0) || 1);
    const f = (v) => r0 + (v - d0) * k;
    f.invert = (p) => d0 + (p - r0) / k;
    return f;
  }
  function nice(lo, hi, count) {
    if (!(hi > lo)) hi = lo + 1;
    const raw = (hi - lo) / count;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const r = raw / mag;
    const step = (r >= 7.5 ? 10 : r >= 3.5 ? 5 : r >= 1.5 ? 2 : 1) * mag;
    const a = Math.floor(lo / step + 1e-9) * step;
    const b = Math.ceil(hi / step - 1e-9) * step;
    const ticks = [];
    for (let v = a; v <= b + step * 1e-6; v += step) ticks.push(Math.round(v / step) * step);
    return { lo: a, hi: b, ticks, step };
  }
  function tickText(v, step) {
    const digits = step < 1 ? Math.min(3, Math.ceil(-Math.log10(step) - 1e-9)) : 0;
    return v.toFixed(digits).replace("-", "−");
  }
  function nearest(t, v) {
    let lo = 0, hi = t.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (t[mid] < v) lo = mid; else hi = mid;
    }
    return Math.abs(t[lo] - v) <= Math.abs(t[hi] - v) ? lo : hi;
  }
  function linePath(t, v, X, Y) {
    let d = "", pen = false;
    for (let i = 0; i < t.length; i++) {
      if (v[i] == null) { pen = false; continue; }
      d += (pen ? "L" : "M") + X(t[i]).toFixed(1) + "," + Y(v[i]).toFixed(1);
      pen = true;
    }
    return d;
  }
  let clipId = 0;
  function clipTo(svg, x, y, w, hgt) {
    const id = "clip" + ++clipId;
    const cp = s("clipPath", { id }, s("defs", {}, svg));
    s("rect", { x, y, width: w, height: hgt }, cp);
    return "url(#" + id + ")";
  }
  function frame(svg, height) {
    clear(svg);
    const W = Math.max(300, Math.round(svg.getBoundingClientRect().width || svg.parentNode.clientWidth));
    svg.setAttribute("viewBox", "0 0 " + W + " " + height);
    svg.setAttribute("height", height);
    return W;
  }
  function legend(id, items) {
    const ul = document.getElementById(id);
    clear(ul);
    for (const it of items) {
      const li = h("li");
      const key = h("span", it.rect ? "key-rect" : "key-line");
      key.style.background = it.color;
      if (it.opacity) key.style.opacity = it.opacity;
      li.append(key, document.createTextNode(it.label));
      ul.append(li);
    }
  }
  function statusChip(ok, text) {
    const chip = h("span", "status " + (ok ? "ok" : "bad"));
    const icon = h("span", "icon", ok ? "✓" : "✕");
    icon.setAttribute("aria-hidden", "true");
    chip.append(icon, document.createTextNode(ok ? text : text + " · failing"));
    return chip;
  }

  // ---------- tooltip ----------
  const tip = $("#tooltip");
  function showTip(x, y, title, rows) {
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

  // ---------- generic time-series chart ----------
  // o: { t, xMax, yMin, yMax, unit, series:[{values,color,width,opacity,faint}], area:{hi,lo,color},
  //      bands:[{label, windows}], refs:[{y,label}], tip(i) -> rows, height }
  function timeChart(svg, o) {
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
    let idx = null;
    function show(i, cx, cy) {
      idx = i;
      const xi = X(o.t[i]);
      hover.setAttribute("visibility", "visible");
      vline.setAttribute("x1", xi);
      vline.setAttribute("x2", xi);
      for (const { se, c } of dots) {
        const v = se.values[i];
        c.setAttribute("visibility", v == null ? "hidden" : "visible");
        if (v != null) { c.setAttribute("cx", xi); c.setAttribute("cy", Y(Math.min(Math.max(v, ys.lo), ys.hi))); }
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

  function bandsFor(sc) {
    return Object.keys(WINDOW_LABEL).map((k) => ({ label: WINDOW_LABEL[k], windows: sc.windows[k] }));
  }

  // ---------- map ----------
  function mapChart(svg, sc, tr) {
    const H = 400;
    const W = frame(svg, H);
    const m = { l: 56, r: 16, t: 14, b: 34 };
    const pw = W - m.l - m.r, ph = H - m.t - m.b;
    const E = tr.te.concat(tr.ee, sc.waypoints.map((w) => w[1]), [0]);
    const N = tr.tn.concat(tr.en, sc.waypoints.map((w) => w[0]), [0]);
    let e0 = Math.min(...E), e1 = Math.max(...E), n0 = Math.min(...N), n1 = Math.max(...N);
    const pad = Math.max(20, 0.06 * Math.max(e1 - e0, n1 - n0));
    e0 -= pad; e1 += pad; n0 -= pad; n1 += pad;
    const k = Math.min(pw / (e1 - e0), ph / (n1 - n0));  // same metres per pixel on both axes
    const ec = (e0 + e1) / 2, nc = (n0 + n1) / 2;
    const X = (e) => m.l + pw / 2 + (e - ec) * k;
    const Y = (n) => m.t + ph / 2 - (n - nc) * k;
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
    s("circle", { cx: X(0), cy: Y(0), r: fenceR, fill: "none", stroke: "var(--ink-2)", "stroke-width": 1 }, plot);
    const fx = X(0) + fenceR * Math.SQRT1_2, fy = Y(0) - fenceR * Math.SQRT1_2;
    if (fx > m.l && fx < W - m.r - 50 && fy > m.t + 10 && fy < H - m.b) label(plot, fx + 6, fy, "geofence " + fmt(sc.fence_radius, 0) + " m");

    const route = [[0, 0]].concat(sc.waypoints, [[0, 0]]);
    s("path", { d: route.map((p, i) => (i ? "L" : "M") + X(p[1]).toFixed(1) + "," + Y(p[0]).toFixed(1)).join(""), fill: "none", stroke: "var(--axis)", "stroke-width": 1 }, plot);
    for (const w of sc.waypoints) s("circle", { cx: X(w[1]), cy: Y(w[0]), r: 2.5, fill: "var(--axis)" }, plot);

    const path = (east, north) => east.map((e, i) => (i ? "L" : "M") + X(e).toFixed(1) + "," + Y(north[i]).toFixed(1)).join("");
    s("path", { d: path(tr.ee, tr.en), fill: "none", stroke: "var(--s2)", "stroke-width": 2, "stroke-linejoin": "round" }, plot);
    s("path", { d: path(tr.te, tr.tn), fill: "none", stroke: "var(--s1)", "stroke-width": 2, "stroke-linejoin": "round" }, plot);

    s("rect", { x: X(0) - 5, y: Y(0) - 5, width: 10, height: 10, rx: 2, fill: "var(--ink)", stroke: "var(--surface)", "stroke-width": 2 }, plot);
    label(plot, X(0) + 10, Y(0) + 16, "home", { class: "ink" });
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
      for (const [el, ex, ny] of [[dotT, tr.te[i], tr.tn[i]], [dotE, tr.ee[i], tr.en[i]]]) { el.setAttribute("cx", X(ex)); el.setAttribute("cy", Y(ny)); }
      link.setAttribute("x1", X(tr.te[i])); link.setAttribute("y1", Y(tr.tn[i]));
      link.setAttribute("x2", X(tr.ee[i])); link.setAttribute("y2", Y(tr.en[i]));
      showTip(e.clientX, e.clientY, "t = " + fmt(tr.t[i]) + " s", [
        { value: fmt(tr.err[i], 2) + " m", label: "estimate off by", color: "var(--s2)" },
        { value: fmt(tr.sig3[i], 1) + " m", label: "filter 3-sigma" },
        { value: fmt(tr.tn[i], 0) + " N, " + fmt(tr.te[i], 0) + " E", label: "true position", color: "var(--s1)" },
      ]);
    });
    hit.addEventListener("pointerleave", () => { hover.setAttribute("visibility", "hidden"); hideTip(); });
  }

  // ---------- behavior + sensor timeline ----------
  function timelineChart(svg, sc, tr) {
    const rows = [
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

    function hoverable(el, title, rows) {
      el.setAttribute("tabindex", "0");
      el.setAttribute("aria-label", title + ": " + rows.map((r) => r.value + " " + r.label).join(", "));
      el.style.cursor = "default";
      el.addEventListener("pointermove", (e) => showTip(e.clientX, e.clientY, title, rows));
      el.addEventListener("pointerleave", hideTip);
      el.addEventListener("focus", () => { const b = el.getBoundingClientRect(); showTip(b.left + b.width / 2, b.bottom, title, rows); });
      el.addEventListener("blur", hideTip);
    }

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
      { label: "Closest approach to the geofence", value: fmt(o.fence_margin) + " m", note: "Left inside the boundary, worst seed" },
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
    for (const sc of D.scenarios) {
      const tr = h("tr", "selectable");
      tr.setAttribute("aria-selected", String(sc.name === state.scenario));
      const name = h("td");
      const button = h("button", "row-button", sc.name);
      button.type = "button";
      button.addEventListener("click", () => select(sc.name));
      name.append(button, h("span", "desc", sc.description));
      const expected = h("td");
      expected.append(h("code", null, sc.expected));
      const runs = h("td", "num");
      runs.append(statusChip(sc.passed === sc.total, sc.passed + "/" + sc.total));
      const nees = h("td", "num");
      if (sc.ensemble_passed === null) nees.textContent = "not checked";
      else nees.append(statusChip(sc.ensemble_passed, pct(sc.ensemble.inside)));
      const landing = h("td", "num", fmt(Math.max(...sc.per_seed.map((p) => p.landing_error)), 1) + " m");
      tr.append(name, expected, runs, nees, landing);
      tr.addEventListener("click", (e) => { if (e.target !== button) select(sc.name); });
      body.append(tr);
    }
  }

  function checksTable(sc) {
    const body = $("#checks tbody");
    clear(body);
    for (const c of sc.checks) {
      const row = h("tr");
      const worst = typeof c.worst === "number" ? fmt(c.worst, c.worst < 10 ? 2 : 1) : String(c.worst);
      const passing = h("td", "num");
      passing.append(statusChip(c.passed === c.total, c.total === 1 ? (c.passed ? "pass" : "fail") : c.passed + "/" + c.total));
      row.append(h("td", null, c.label), h("td", "num", worst), h("td", "num", c.limit), passing);
      body.append(row);
    }
  }

  function eventsTable(tr) {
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
    const sc = D.scenarios.find((x) => x.name === state.scenario);
    const seeds = Object.keys(sc.traces);
    if (!sc.traces[state.seed]) state.seed = seeds[0];
    const tr = sc.traces[state.seed];
    const tEnd = tr.t[tr.t.length - 1];
    $("#scenario-desc").textContent = sc.description;

    const seedPick = $("#pick-seed");
    clear(seedPick);
    for (const seed of seeds) {
      const opt = h("option", null, "Seed " + seed);
      opt.value = seed;
      seedPick.append(opt);
    }
    seedPick.value = state.seed;
    $("#pick-scenario").value = sc.name;

    legend("map-legend", [
      { label: "True path", color: "var(--s1)" },
      { label: "Estimated path", color: "var(--s2)" },
      { label: "Planned route", color: "var(--axis)" },
    ]);
    mapChart($("#map"), sc, tr);

    legend("err-legend", [
      { label: "Position error", color: "var(--s1)" },
      { label: "Filter 3-sigma bound", color: "var(--s2)", rect: true, opacity: 0.35 },
      { label: "Sensor outage", color: "var(--band)", rect: true },
    ]);
    timeChart($("#err"), {
      t: tr.t, xMax: tEnd, yMax: Math.max(1, ...tr.err, ...tr.sig3), unit: "m", bands: bandsFor(sc), height: 360,
      area: { hi: tr.sig3, color: "var(--s2)" },
      series: [{ values: tr.err, color: "var(--s1)" }],
      tip: (i) => [
        { value: fmt(tr.err[i], 2) + " m", label: "position error", color: "var(--s1)" },
        { value: fmt(tr.sig3[i], 2) + " m", label: "3-sigma bound", color: "var(--s2)" },
      ],
    });

    legend("timeline-legend", [
      { label: "Mission branch", color: BRANCH.Mission, rect: true },
      { label: "Return-to-home branch", color: BRANCH.ReturnToHome, rect: true },
      { label: "Emergency-land branch", color: BRANCH.EmergencyLand, rect: true },
      { label: "Sensor or link lost", color: "var(--ink-2)", rect: true },
    ]);
    timelineChart($("#timeline"), sc, tr);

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
    timeChart($("#ens"), {
      t: ens.t, xMax: ens.t[ens.t.length - 1], yMax: Math.max(1, ...worst, ...ens.sig3_median), unit: "m", bands: bandsFor(sc),
      series: ens.err.map((e) => ({ values: e, color: "var(--s1)", width: 1, opacity: 0.22, faint: true }))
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
    timeChart($("#nees"), {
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
    timeChart($("#bias"), {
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

  // ---------- state, controls, theme ----------
  const state = { scenario: D.scenarios[0].name, seed: null };
  const fromHash = decodeURIComponent(location.hash.slice(1)).split("/");
  if (D.scenarios.some((x) => x.name === fromHash[0])) {
    state.scenario = fromHash[0];
    state.seed = fromHash[1] || null;
  } else if (D.scenarios.some((x) => x.name === "gps_denied_survey")) {
    state.scenario = "gps_denied_survey";
  }

  function select(name, seed) {
    state.scenario = name;
    state.seed = seed || null;
    renderAll();
  }
  function renderAll() {
    scenarioTable();
    renderExplorer();
    history.replaceState(null, "", "#" + state.scenario + "/" + state.seed);
  }

  const scenarioPick = $("#pick-scenario");
  for (const sc of D.scenarios) {
    const opt = h("option", null, sc.name);
    opt.value = sc.name;
    scenarioPick.append(opt);
  }
  scenarioPick.addEventListener("change", () => select(scenarioPick.value));
  $("#pick-seed").addEventListener("change", (e) => select(state.scenario, e.target.value));

  const themeButton = $("#theme");
  const root = document.documentElement;
  try { const saved = localStorage.getItem("kestrel-theme"); if (saved) root.dataset.theme = saved; } catch (_) { /* storage blocked */ }
  const isDark = () => (root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
  const syncTheme = () => { themeButton.textContent = isDark() ? "Light theme" : "Dark theme"; };
  themeButton.addEventListener("click", () => {
    root.dataset.theme = isDark() ? "light" : "dark";
    try { localStorage.setItem("kestrel-theme", root.dataset.theme); } catch (_) { /* storage blocked */ }
    syncTheme();
  });
  syncTheme();

  let resizeTimer = 0;
  addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(renderExplorer, 150);
  });

  tiles();
  renderAll();
})();
