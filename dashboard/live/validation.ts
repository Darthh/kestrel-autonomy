export {}; // an ES module: validation.html loads it with type="module"

/** One recorded flight in recordings.json (tools/kestrel_tools/recordings.py). */
interface Recording {
  id: string;
  title: string;
  split: string;
  dataset: string;
  aircraft: string;
  reference: string;
  source: string;
  duration: number;
  hz: number;
  accel_rms: number;
  gyro_rms: number;
  /** Scored five-second windows; 0 for an unscored flight. */
  windows: number;
  gaps: number;
  // Scored flights only: per-window start times, and recorded / simulated / baseline errors.
  starts: number[];
  endpoint_rms: number[];
  endpoint_max: number[];
  endpoint: number[][];
  curve: number[][];
  /** Replay samples per window, columns as trace_columns. */
  traces?: number[][][];
  profile_rms?: number[];
  // Unscored flights only.
  reason?: string;
  start_offset_days?: number;
}

/** recordings.json: the IMU coast benchmark. */
interface Report {
  protocol: string;
  seconds: number;
  time: number[];
  series: string[];
  study?: { profiles: string[]; trials: number };
  rows: Recording[];
}

interface Line {
  color: string;
  points: number[][];
}

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const colors = ["real", "sim", "base"];
const metres = (n: number) => n.toFixed(2) + " m";
const svgNS = "http://www.w3.org/2000/svg";

function draw(svg: Element, tag: string, attrs: Record<string, string | number>, text?: string | number) {
  const el = document.createElementNS(svgNS, tag);
  for (const [name, value] of Object.entries(attrs)) el.setAttribute(name, String(value));
  if (text !== undefined) el.textContent = String(text);
  svg.append(el);
  return el;
}

function readings(id: string, entries: string[][]) {
  $(id).replaceChildren(...entries.map(([name, value, color]) => {
    const pair = document.createElement("div");
    const label = document.createElement("dt");
    const amount = document.createElement("dd");
    label.textContent = name;
    if (color) label.className = color;
    amount.textContent = value;
    pair.append(label, amount);
    return pair;
  }));
}

// Both spatial axes use the same scale, with +y upward. Time plots start at zero.
function plot(id: string, lines: Line[], spatial = false) {
  const svg = $(id);
  svg.replaceChildren();
  const points = lines.flatMap((l) => l.points);
  const xs = points.map(([x]) => x), ys = points.map(([, y]) => y);
  const width = 452, height = 156, left = 50, top = 14;
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const unit = Math.max((x1-x0)/width, (y1-y0)/height, .001) * 1.12;
  const ceiling = Math.max(.1, Math.ceil(y1 * 10) / 10);
  const x = (n: number) => left + (spatial ? width/2 + (n - (x0+x1)/2)/unit : width*n/x1);
  const y = (n: number) => top + (spatial ? height/2 - (n - (y0+y1)/2)/unit : height*(1 - n/ceiling));
  const tick = (n: number) => +n.toFixed(unit < .01 ? 2 : 1);
  for (let i = 0; i <= 4; i++) {
    const cy = top + height*i/4;
    draw(svg, "line", {x1:left, x2:left+width, y1:cy, y2:cy, class:"grid"});
    const v = spatial ? tick((y0+y1)/2 + height*(.5-i/4)*unit) : +(ceiling*(1-i/4)).toFixed(2);
    draw(svg, "text", {x:left-8, y:cy+4, "text-anchor":"end"}, v);
  }
  for (let i = 0; i <= 5; i++) {
    const cx = left + width*i/5;
    draw(svg, "line", {x1:cx, x2:cx, y1:top, y2:top+height, class:"grid"});
    const v = spatial ? tick((x0+x1)/2 + width*(i/5-.5)*unit) : x1*i/5 + " s";
    draw(svg, "text", {x:cx, y:top+height+22, "text-anchor":"middle"}, v);
  }
  const markers = lines.map(({points, color}) => {
    const coords = points.map(([a,b]) => [x(a), y(b)]);
    draw(svg, "polyline", {
      points: coords.map(([a,b]) => a.toFixed(2) + "," + b.toFixed(2)).join(" "),
      fill:"none", class:color, stroke:"currentColor", "stroke-width":color === "ref" ? 5 : 2.4,
      "stroke-dasharray":color === "sim" ? "7 4" : color === "base" ? "2 4" : "none",
      "stroke-linejoin":"round", opacity:color === "ref" ? .65 : 1,
    });
    const dot = draw(svg, "circle", {r:4, class:color, fill:"currentColor", stroke:"#101010"});
    return (i: number) => {
      dot.setAttribute("cx", String(coords[i][0]));
      dot.setAttribute("cy", String(coords[i][1]));
    };
  });
  const move = (i: number) => markers.forEach((mark) => mark(i));
  move(lines[0].points.length - 1);
  return move;
}

function select(report: Report, row: Recording) {
  for (const b of $("flightsBody").querySelectorAll("button"))
    b.setAttribute("aria-pressed", String(b.value === row.id));
  $("split").textContent = row.split + " / " + row.dataset;
  $("selected").textContent = row.title;
  $("reference").textContent = row.aircraft + " · " + row.reference;
  $<HTMLAnchorElement>("source").href = row.source;
  $("scored").hidden = !row.windows;
  if (row.windows) {
    plot("curve", colors.map((color,i) => ({
      color, points: report.time.map((t,k) => [t, row.curve[k][i]]),
    })));
    readings("scores", report.series.map((s,i) => [s, metres(row.endpoint_rms[i]), colors[i]]));
    const [real, sim, base] = row.endpoint_rms;
    $("note").textContent = "At 5 s, recorded IMU error was " + (real/sim).toFixed(2) +
      "× the simulated error and " + (real < base ? "below" : "at or above") +
      " the constant-velocity baseline. Worst recorded endpoint " + metres(row.endpoint_max[0]) + "." +
      (row.gaps ? " Excluded " + row.gaps + " windows with gaps." : "");
  } else {
    $("note").textContent = row.reason + " " +
      (row.start_offset_days ? "The start times differ by " + Math.abs(row.start_offset_days) + " days. " : "") +
      "Only sensor statistics are reported." + (row.id === "bull-rock" ? " This sample covers the first GiB of the cave bag." : "");
  }
  readings("sensors", [["IMU span", row.duration.toFixed(1) + " s"], ["Sample rate", row.hz.toFixed(1) + " Hz"],
    ["Accel. RMS", row.accel_rms.toFixed(2) + " m/s²"], ["Gyro RMS", row.gyro_rms.toFixed(3) + " rad/s"]]);
}

function tunnel(report: Report) {
  const pick = $<HTMLSelectElement>("window"), time = $<HTMLInputElement>("time"), play = $("play");
  let frame: number | null | undefined, update: (k: number) => void, row: Recording;
  time.max = String(report.time.length - 1);
  function stop() {
    cancelAnimationFrame(frame!);
    frame = null;
    play.textContent = "Play";
    play.setAttribute("aria-label", "Play window");
  }
  function showWindow(i: number) {
    stop();
    pick.value = String(i);
    const samples = row.traces![i];
    const path = plot("path", ["ref", "sim", "real"].map((color, j) => {
      const col = [0, 4, 2][j];
      return {color, points:samples.map((s) => s.slice(col,col+2))};
    }), true);
    const drift = [2,4].map((col) => samples.map((s) => Math.hypot(s[0]-s[col],s[1]-s[col+1])));
    const error = plot("error", drift.map((values, j) => ({
      color:colors[j], points:values.map((v,k) => [report.time[k],v]),
    })));
    update = (k) => {
      time.value = String(k);
      $<HTMLOutputElement>("stamp").value = report.time[k].toFixed(1) + " / " + report.seconds + " s";
      time.setAttribute("aria-valuetext", $<HTMLOutputElement>("stamp").value);
      path(k);
      error(k);
      readings("readings", [["Recorded drift", metres(drift[0][k])], ["Simulated drift", metres(drift[1][k])],
        ["Acceleration", samples[k][6].toFixed(2) + " m/s²"], ["Angular rate", samples[k][7].toFixed(3) + " rad/s"]]);
    };
    update(+time.max);
  }
  time.oninput = () => { stop(); update(+time.value); };
  pick.onchange = () => showWindow(+pick.value);
  $("worst").onclick = () => showWindow(row.endpoint.findIndex(([v]) => v === row.endpoint_max[0]));
  play.onclick = () => {
    if (frame != null) return stop();
    const offset = time.value === time.max ? 0 : report.time[+time.value];
    const start = performance.now();
    play.textContent = "Pause";
    play.setAttribute("aria-label", "Pause window");
    function tick(now: number) {
      const elapsed = offset + Math.max(0, now-start)/1000;
      const k = Math.min(+time.max, Math.floor(elapsed/report.seconds * +time.max));
      if (k !== +time.value) update(k);
      if (k < +time.max) frame = requestAnimationFrame(tick);
      else stop();
    }
    frame = requestAnimationFrame(tick);
  };
  document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); });
  return (selection: Recording) => {
    stop();
    row = selection;
    $("tunnel").hidden = !row.traces;
    if (!row.traces) return;
    $("replayTitle").textContent = row.title + " replay";
    pick.replaceChildren();
    row.starts.forEach((t, i) => pick.add(new Option("Window " + (i+1) + " · " + t.toFixed(2) + " s", String(i))));
    showWindow(Math.floor(row.windows/2));
  };
}

function profileStudy(report: Report): (row: Recording) => void {
  const flights = report.rows.filter((row) => row.profile_rms);
  if (!report.study || !flights.length) return () => {};
  const picker = $<HTMLSelectElement>("holdout"), {profiles, trials} = report.study;
  for (const flight of flights) picker.add(new Option(flight.title, flight.id));
  function show(row: Recording) {
    if (!row.profile_rms) return;
    picker.value = row.id;
    const recorded = row.endpoint_rms[0];
    const values = [recorded, ...row.profile_rms];
    const maximum = Math.max(...values, .01);
    $("studyMethod").textContent = "Five-second horizontal RMS across " + row.windows +
      " windows. Each simulated profile uses " + trials + " paired seeds per window on the same reference motion.";
    $("profiles").replaceChildren(...["Recorded IMU", ...profiles].map((name, i) => {
      const line = document.createElement("div");
      const label = document.createElement("span");
      const track = document.createElement("span");
      const bar = document.createElement("span");
      const score = document.createElement("strong");
      label.textContent = name;
      bar.className = ["real", "ref", "sim", "base"][i];
      bar.style.width = (100 * values[i] / maximum) + "%";
      track.append(bar);
      score.textContent = metres(values[i]);
      line.append(label, track, score);
      return line;
    }));
    const gap = row.profile_rms.map((v) => Math.abs(v - recorded));
    $("profileGap").textContent = "The default model differs from recorded drift by " + metres(gap[0]) +
      ". With the EuRoC bias, the gap is " + metres(gap[2]) + ".";
  }
  picker.onchange = () => show(flights[picker.selectedIndex]);
  show(flights[0]);
  $("study").hidden = false;
  return show;
}

async function load() {
  const response = await fetch("recordings.json");
  if (!response.ok) throw Error("Benchmark request failed");
  const report = (await response.json()) as Report;
  if (report.protocol !== "imu-coast-v1") throw Error("Unexpected report version");
  const rows = report.rows, scored = rows.filter((r) => r.windows);
  const count = rows.reduce((n,r) => n+r.windows,0);
  for (const [n, label] of [[scored.length, "scored flights"], [rows.length-scored.length, "unscored"],
    [count, "windows"], [count*report.seconds + " s", "scored time"]] as [number | string, string][]) {
    const group = document.createElement("span");
    const num = document.createElement("strong");
    num.textContent = String(n);
    group.append(num, label);
    $("summary").append(group);
  }
  const showReplay = tunnel(report);
  const showProfiles = profileStudy(report);
  for (const row of [...scored, ...rows.filter((r) => !r.windows)]) {
    const tr = $<HTMLTableSectionElement>("flightsBody").insertRow();
    const label = tr.insertCell();
    const button = document.createElement("button");
    button.value = row.id;
    button.textContent = row.title;
    const meta = document.createElement("span");
    meta.textContent = row.dataset + " · " + row.split;
    label.append(button, meta);
    tr.insertCell().textContent = String(row.windows);
    const score = tr.insertCell();
    score.textContent = row.windows ? metres(row.endpoint_rms[0]) : "Unscored";
    if (!row.windows) score.className = "pending";
    tr.onclick = () => {
      select(report, row);
      showReplay(row);
      showProfiles(row);
    };
  }
  select(report, rows[0]);
  showReplay(rows[0]);
  $("results").hidden = false;
  $("status").hidden = true;
}
load().catch((error) => {
  $("status").textContent = "Could not load the report. Serve the generated site over HTTP or download the results file.";
  console.error(error);
});
