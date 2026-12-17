import { callsign, clock, colors } from "./geography.mjs";
import { drawCamera } from "./scene.js";
import { previewModel, models } from "./airframes.mjs";
import { activity } from "./recorder.mjs";
import { drawPFD } from "./hud.js";
import { esc, stats, table, btn, options } from "./views.js";

const $ = (id) => document.getElementById(id);
const layouts = {
  command: ["Command", "Dark map, aircraft list and live inspector"],
  survey: ["Survey", "Full-color atlas and compact telemetry"],
  review: ["Flight review", "Chase camera, maneuvers and notes"],
  cockpit: ["Cockpit", "Forward view and flight instruments"],
  dual: ["Split cameras", "Synchronized views of two aircraft or sensors"],
};
const frameName = (a) => models[a.model];
const cinematic = (name) => ["review", "cockpit", "dual"].includes(name);
const deg = (a) => Math.round((Math.atan2(a.v[1], a.v[0]) * 180) / Math.PI + 360) % 360;
const bearing = (a) => (Math.hypot(...a.v) > 0.45 ? String(deg(a)).padStart(3, "0") + "°" : "—");
const phase = (a) =>
  a.lost ? "No contact" : a.outcome !== "flying" ? activity(a) : a.behavior.split(" > ").at(-1) || "Start";
const tone = (state) =>
  ({
    Survey: "#70cfb4",
    Takeoff: "#c6aeff",
    Skill: "#76d4f4",
    FlyHome: "#e9bb70",
    Land: "#799de9",
    "No contact": "#ea8277",
  })[state] || "#788889";

// Original schematic, oriented nose-up and shaded to separate the lifting surfaces.
function aircraft(type) {
  const booms = [-1, 1]
    .flatMap((i) =>
      [-1, 1].map((j) => {
        const x = 67 * i,
          y = j * 26;
        return (
          '<g transform="translate(' +
          x +
          " " +
          y +
          ')"><path d="M0 0L' +
          -x +
          " " +
          -y +
          '" stroke="#8b9ca5" stroke-width="6"/><ellipse rx="28" ry="17" fill="#8ca4ae22" stroke="#a6bbc6" stroke-width=".8"/><path d="M-24 -6L24 6" stroke="#bfcbcf" stroke-width="2.5"/><circle r="5" fill="url(#metal)"/></g>'
        );
      })
    )
    .join("");
  const wings =
    '<path d="M0 -21L105 15 104 22 16 9 10 16 -10 16 -16 9 -104 22 -105 15Z" fill="url(#wing)" stroke="#ccd8db"/><path d="M0 -21L105 15 13 2 0 4 -13 2 -105 15Z" fill="#dae1e4"/><path d="M0 32L31 44 28 49 0 45 -28 49 -31 44Z" fill="url(#metal)"/>';
  return (
    '<svg class="model" viewBox="-136 -58 272 116" aria-label="Aircraft schematic" role="img"><defs>' +
    '<linearGradient id="metal"><stop stop-color="#57676f"/><stop offset=".37" stop-color="#edf4f6"/><stop offset="1" stop-color="#61727e"/></linearGradient>' +
    '<linearGradient id="wing" x2="0" y2="1"><stop stop-color="#bbc9cd"/><stop offset="1" stop-color="#465762"/></linearGradient></defs>' +
    '<g stroke="#91a2ab55" stroke-width=".6" fill="none"><path d="M-127 0H127M0 -56V56" stroke-dasharray="3 5"/><ellipse rx="94" ry="42"/><ellipse rx="69" ry="30"/></g>' +
    (type === "multirotor" ? booms : wings + (type === "vtol" ? booms : "")) +
    '<path d="M0 -44C-18 -41 -17 9 -6 30L0 46 6 30C17 9 18 -41 0 -44" fill="url(#metal)"/><path d="M0 -32Q-10 -31 -9 -15L0 -19 9 -15Q10 -31 0 -32" fill="#29363d"/><path d="M-7 4H7" stroke="#ffb460" stroke-width="3"/></svg>'
  );
}
function inspector(rec, f, id) {
  const a = f.reports[id],
    last = a.seen === null ? "None" : clock(a.seen);
  const d = f.lanes.filter((x) => x[1] === id).length,
    o = f.lanes.filter((x) => x[0] === id && x[1] < 0).length;
  const turn = a.lost ? 0 : deg(a);
  const pos = rec.site
    .latLng(...a.p)
    .map((n) => n.toFixed(5))
    .join(", ");
  return (
    '<div class="panel-head"><h2>Aircraft details</h2><button data-act="collapse">Hide</button></div>' +
    '<button class="model-box" data-act="models" aria-label="Inspect 3D aircraft models"><canvas width="600" height="260" id="previewModel" class="model" hidden></canvas>' +
    aircraft(a.airframe) +
    "<small>" +
    esc(frameName(a)) +
    " · Inspect 3D</small></button>" +
    '<div class="compass-row"><div class="bearing" style="--turn:' +
    turn +
    'deg"><b>' +
    (a.lost ? "—" : bearing(a)) +
    "</b></div>" +
    stats([
      ["Activity", esc(activity(a))],
      ["Work", f.lanes.length ? d + " done / " + o + " open" : "Skill"],
      ["Last report", last],
    ]) +
    "</div>" +
    '<canvas id="pfd" class="pfd" width="600" height="300" role="img" aria-label="Primary flight display: attitude, ground speed, height and heading of the selected aircraft"></canvas>' +
    '<div class="spread coords"><small>' +
    pos +
    '</small><button data-act="center">Center</button></div>'
  );
}
function aircraftRows(f, selected) {
  return (
    f.reports
      .map(
        (a, id) =>
          '<button data-select="' +
          id +
          '" aria-pressed="' +
          (id === selected) +
          '" style="--tone:' +
          (a.outcome === "shot_down" ? "#ff3b30;--friend:#ff3b30" : colors[id]) +
          '">' +
          '<div class="spread"><b>' +
          callsign(id) +
          "</b><span>" +
          (a.lost ? "Last known" : Math.round(a.battery) + "%") +
          "</span></div>" +
          "<small>" +
          esc(frameName(a)) +
          '</small><div class="spread"><span>' +
          esc(activity(a)) +
          "</span><small>" +
          (a.lost ? "OFFLINE" : bearing(a)) +
          "</small></div></button>"
      )
      .join("") + '<button class="planFleet" data-go="plan">＋ Configure fleet</button>'
  );
}
function phases(rec, id) {
  const groups = [];
  for (const [i, f] of rec.frames.entries()) {
    const a = f.reports[id],
      name = phase(a);
    if (!groups.length || groups.at(-1).name !== name) groups.push({ name, start: i, end: i, t: f.t });
    groups.at(-1).end = i;
  }
  return groups;
}
function maneuvers(rec, k, id, groups, marks, flagged) {
  const rows = groups
    .map((g) => {
      const index = Math.min(g.end, Math.max(g.start, k)),
        f = rec.frames[index],
        a = f.reports[id];
      const cruise = ["Survey", "Skill"].includes(g.name);
      const active = g.start <= k && k <= g.end;
      const height = a.surveyAlt ?? rec.plan.alt;
      const bad = a.lost || a.safety || !a.gps_used || (cruise && Math.abs(a.p[2] - height) > 5);
      if (flagged && !bad) return "";
      const values = a.lost
        ? "<p>Last known position only.</p>"
        : table(
            ["Parameter", "Actual", "Plan", "Delta"],
            [
              [
                "Height (m)",
                a.p[2].toFixed(1),
                cruise ? height : "—",
                cruise ? (a.p[2] - height).toFixed(1) : "—",
              ],
              ["Speed (m/s)", Math.hypot(...a.v).toFixed(1), "—", "—"],
              ["3σ (m)", (a.sigma * 3).toFixed(2), "—", "—"],
              ["Energy", a.battery + "%", "—", "—"],
              ["Source", a.gps_used ? "GPS" : a.vo ? "VO" : "IMU", "—", "—"],
            ]
          );
      return (
        '<div class="maneuver ' +
        (active ? "active" : "") +
        '"><button class="spread" data-time="' +
        g.t +
        '"><b>' +
        esc(g.name) +
        "</b><small>" +
        (bad ? "Flag · " : "") +
        clock(g.t) +
        "</small></button>" +
        (active ? values : "") +
        "</div>"
      );
    })
    .join("");
  return (
    '<div class="panel-head"><h2>Maneuvers</h2><button data-act="filterFlags">' +
    (flagged ? "Show all" : "Flagged only") +
    '</button></div><div class="maneuvers">' +
    (rows || '<p class="pad">No flagged samples.</p>') +
    '</div><div class="panel-head"><h2>Notes</h2>' +
    btn("annotate", "＋ Note") +
    "</div>" +
    '<div class="pad">' +
    (marks
      .map(
        (m) =>
          '<button class="event" data-time="' +
          m.t +
          '" data-agent="' +
          m.selected +
          '"><small>' +
          clock(m.t) +
          "</small> " +
          esc(m.label) +
          "</button>"
      )
      .join("") || '<p class="muted">Bookmark a frame to add a note.</p>') +
    "</div>"
  );
}
export function setupViews(prefs, save, open, refresh) {
  prefs.view = Object.hasOwn(layouts, prefs.view) ? prefs.view : "command";
  const popup = $("viewList");
  popup.innerHTML =
    '<small class="caption">Station view</small>' +
    Object.entries(layouts)
      .map(
        ([id, [name, desc]]) =>
          '<button data-view="' + id + '"><b>' + name + "</b><small>" + desc + "</small></button>"
      )
      .join("") +
    '<label><input id="labels" type="checkbox"> Aircraft telemetry labels</label>';
  $("labels").checked = prefs.labels !== false;
  $("labels").onchange = () => {
    prefs.labels = $("labels").checked;
    save();
    refresh();
  };
  function toggle(on) {
    popup.hidden = !on;
    $("viewButton").setAttribute("aria-expanded", on);
  }
  $("viewButton").onclick = () => {
    toggle(popup.hidden);
  };
  document.addEventListener("click", (e) => {
    const id = e.target.closest("[data-view]")?.dataset.view;
    if (id) {
      prefs.view = id;
      save();
      toggle(false);
      open();
    } else if (!e.target.closest("#views")) toggle(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !popup.hidden) {
      toggle(false);
      $("viewButton").focus();
    }
  });
  $("foldAircraft").onclick = () => {
    const collapsed = ($("aircraftList").hidden = !$("aircraftList").hidden);
    $("foldAircraft").setAttribute("aria-expanded", !collapsed);
    $("foldAircraft").textContent = collapsed ? "＋" : "−";
  };
}

export function setView(prefs, tab, map, rec, id) {
  const name = tab === "operate" ? prefs.view : "survey",
    movie = cinematic(name);
  document.body.dataset.viewMode = name;
  $("viewName").textContent = layouts[name][0];
  document
    .querySelectorAll("#viewList [data-view]")
    .forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === name));
  $("aircraftBar").hidden = $("detailPanel").hidden = name !== "command";
  $("reviewPanel").hidden = name !== "review";
  $("cinema").hidden = !movie;
  $("secondFeed").hidden = name !== "dual";
  map.command = name === "command";
  map.movie = movie;
  if (!movie) {
    map.invalidate();
    return;
  }
  const feeds = { chase: "Chase", cockpit: "Cockpit", rgb: "RGB", thermal: "Thermal" };
  if (rec.frames[0].agents[0].deck) feeds.deck = "Deck";
  const list = Object.fromEntries(rec.history.map((_, i) => [i, callsign(i)]));
  const picker = (k, which, feed) =>
    '<select id="subject' +
    k +
    '" aria-label="Aircraft ' +
    k +
    '">' +
    options(list, which) +
    "</select>" +
    '<select id="camera' +
    k +
    '" aria-label="Perspective ' +
    k +
    '">' +
    options(feeds, feed) +
    "</select>";
  $("movieTools").innerHTML =
    picker(1, id, name === "cockpit" ? "cockpit" : "chase") +
    (name === "dual"
      ? picker(2, (id + 1) % rec.history.length, rec.history.length > 1 ? "chase" : "thermal")
      : "") +
    '<button class="outline" data-act="mapView">Return to map</button>';
}
export function renderView(rec, k, id, marks, prefs, map, flagged) {
  const f = rec.frames[k];
  map.labels = prefs.labels !== false;
  if (map.command) {
    $("aircraftList").innerHTML = aircraftRows(f, id);
    $("detailPanel").innerHTML = inspector(rec, f, id);
    const r = f.reports[id],
      ground = rec.plan.grid ? rec.site.ground(r.p[0], r.p[1]) ?? rec.site.baseHeight : rec.site.baseHeight;
    drawPFD($("pfd"), r, r.p[2] + rec.site.baseHeight - ground);
    const canvas = $("previewModel");
    if (previewModel(canvas, f.reports[id].model)) {
      canvas.hidden = false;
      canvas.nextElementSibling.style.display = "none";
    }
  }
  const name = document.body.dataset.viewMode;
  const groups = phases(rec, id);
  const duration = Number($("timeline").max) || 1;
  $("segments").innerHTML = groups
    .map(
      (g) =>
        '<i style="background:' +
        tone(g.name) +
        ";left:" +
        (100 * g.t) / duration +
        "%;width:" +
        (100 * (rec.frames[g.end].t - g.t)) / duration +
        '%"></i>'
    )
    .join("");
  if (!map.movie) return;
  $("subject1").value = id;
  map.samplesForCamera = rec.history[id].slice(Math.max(0, k - 300), k + 1);
  map.review = name === "review";
  drawCamera($("mainFeed"), $("camera1").value, map, f.reports[id], f.t);
  if (name === "dual") {
    const second = +$("subject2").value;
    map.samplesForCamera = rec.history[second].slice(Math.max(0, k - 300), k + 1);
    drawCamera($("secondFeed"), $("camera2").value, map, f.reports[second], f.t);
  }
  if (name === "review") $("reviewPanel").innerHTML = maneuvers(rec, k, id, groups, marks, flagged);
}
