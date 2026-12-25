import test from "node:test";
import assert from "node:assert/strict";
import { mgrs, utm } from "../../dashboard/live/geography.ts";
import { annunciation, flightMode, statusBar } from "../../dashboard/live/hud.ts";
import type { Frame, Layers, RecordedEvent, TrackPoint } from "../../dashboard/live/recorder.ts";

test("MGRS: the origin, a central meridian and the southern hemisphere", () => {
  assert.equal(mgrs(0, 0), "31N AA 66021 00000");
  assert.equal(mgrs(0, 3), "31N EA 00000 00000"); // zone 31's central meridian is easting 500 000
  const south = utm(-33.8568, 151.2153); // Sydney Opera House
  assert.equal(south.zone, 56);
  assert.equal(south.band, "H");
  assert.ok(Math.abs(south.x - 334873) < 30 && Math.abs(south.y - 6252266) < 30, JSON.stringify(south));
  assert.equal(mgrs(32.7733, -117.2177, 4).slice(0, 6), "11S MS");
});

const report = (over = {}) => ({
  p: [300, 400, 40], v: [10, 0], alive: 1, lost: false, outcome: "flying", behavior: "Root > Mission > Survey",
  gps_used: 1, vo: 1, sigma: 0.5, battery: 80, wind: [0, -4], goal: [600, 400], model: "bolt", seen: 30, ...over,
});

test("flight modes read like an autopilot's", () => {
  assert.equal(flightMode(report()), "MISSION");
  assert.equal(flightMode(report({ behavior: "Root > ReturnToHome > FlyHome" })), "RTL");
  assert.equal(flightMode(report({ behavior: "Root > EmergencyLand > LandInPlace" })), "LAND · EMERG");
  assert.equal(flightMode(report({ outcome: "completed" })), "ON GROUND");
  assert.equal(flightMode(report({ lost: true, alive: 1 })), "NO TLM");
  assert.equal(flightMode(report({ lost: true, alive: 0 })), "LOST");
});

test("the status strip and the master lights", () => {
  const frame = { t: 75, lanes: [[0, -1], [0, 2], [1, -1]], reports: [report()], eventCount: 3 } as Frame;
  const rec = {
    frames: [frame],
    layers: { limits: { comm_range: 1000, battery_reserve: 12 } } as Layers,
    history: [[{ t: 0, battery: 100 } as TrackPoint]],
    events: [{ level: "Critical", key: "a" }, { level: "Warning", key: "b" }, { level: "Warning", key: "c" }] as RecordedEvent[],
  };
  const html = statusBar(rec, 0, 0);
  for (const s of ["MISSION", "GPS · 2σ 1.0 M", "0.50 KM", "80%", "1 LANE · WP 300 M", "T+01:15", "090° / 4.0"])
    assert.ok(html.includes(s), s + " in " + html);
  const unchecked = { ...rec, frames: [{ ...frame, reports: [report({ gps_checked: 0 })] } as Frame] };
  assert.ok(statusBar(unchecked, 0, 0).includes("GPS UNCHECKED · 2σ 1.0 M"));
  assert.deepEqual(annunciation(rec, 0, new Set(["b"])), { warning: 1, caution: 1, advisory: 0 });
});
