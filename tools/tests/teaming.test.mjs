import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { assignment, bridge, energy, home, radioRange, reserve, WildfireTeam } from "../../dashboard/live/teaming.mjs";

function advance(team, stop = Infinity) {
  const initial = team.t;
  while (!team.finished && team.t - initial < stop) {
    assert.ok(team.t < 4000, "The exercise stalled");
    const start = team.fleet.map(({ x, y }) => ({ x, y }));
    const samples = team.samples;
    team.advance();
    assert.ok(team.samples >= samples, "A completed sample was lost");
    for (const a of team.fleet) {
      const old = start[a.id];
      assert.ok(Math.hypot(a.x - old.x, a.y - old.y) <= a.speed + 1e-8, a.name + " teleported");
      assert.ok(energy(a) >= reserve, a.name + " used its reserve");
      if (a.job) {
        assert.equal(a.job.owner, a.id);
        assert.ok(a.skills.includes(a.job.role));
        assert.ok(!a.recalled);
      }
    }
    for (const job of [...team.lanes, ...team.pending, team.relay])
      if (job.owner !== null) assert.equal(team.fleet[job.owner].job, job);
  }
  if (team.finished)
    for (const a of team.fleet) assert.deepEqual({ x: a.x, y: a.y }, home);
  return team;
}

test("Sensor observations trigger a thermal check, inspection and fire watch. False alarms close early", () => {
  const team = advance(new WildfireTeam());
  assert.equal(team.status, "complete");
  assert.equal(team.samples, team.total);
  assert.equal(team.reports.length, 3);
  assert.equal(team.pending.length, 0);
  for (const [role, expected] of [["detected", 3], ["verify", 3], ["inspect", 2], ["watch", 2]]) {
    assert.equal(team.events.filter((e) => e.kind === role).length, expected);
  }
  assert.deepEqual(team.events.filter((e) => e.reason.startsWith("H1")).map((e) => e.kind),
    ["verify", "inspect", "watch"]);
  assert.deepEqual(team.events.filter((e) => e.reason.startsWith("H2")).map((e) => e.kind), ["verify"]);
  const end = team.t;
  team.advance();
  assert.equal(team.t, end);
});

test("Handoffs preserve survey progress. The reserve automatically launches a new aircraft", () => {
  const team = advance(new WildfireTeam(), 23);
  assert.equal(team.reports.length, 0);
  assert.equal(team.lanes[1].owner, 1);
  advance(team, 1);
  assert.equal(team.reports[0].owner, 1);
  assert.equal(team.lanes[1].owner, 2);
  assert.equal(team.fleet[1].job.role, "verify");
  advance(team, 26);
  assert.ok(team.fleet[0].recalled);
  assert.equal(team.lanes[0].owner, 5);
  assert.ok(team.lanes[0].cursor > 0);
  assert.ok(team.fleet[5].x > 0);
  assert.equal(team.handoffs, 2);
});

test("Relay position gates the far lanes, and a second loadout replaces a recalled relay", () => {
  const team = advance(new WildfireTeam(), 46);
  assert.equal(assignment(team.fleet[0]), "Waiting for relay");
  assert.ok(Math.hypot(team.fleet[0].x, team.fleet[0].y) <= radioRange);
  assert.ok(Math.hypot(bridge.x, bridge.y) <= radioRange);
  for (const lane of team.lanes)
    for (const p of lane.points) assert.ok(Math.hypot(p.x - bridge.x, p.y - bridge.y) <= radioRange);
  advance(team, 12);
  assert.ok(team.connected);
  team.recall(4);
  assert.equal(team.connected, false);
  assert.equal(team.relay.owner, 5);
  advance(team, 65);
  assert.ok(team.connected);
  assert.equal(advance(team).status, "complete");
});

test("Losing a unique capability leaves unresolved work and recovers the rest of the fleet", () => {
  const team = advance(new WildfireTeam(), 60);
  team.recall(2);
  advance(team);
  assert.equal(team.status, "incomplete");
  assert.ok(team.pending.some((r) => r.role === "inspect"));
  assert.ok(team.events.some((e) => e.kind === "blocked"));
});

test("Field reports create additional work and replay deterministically", () => {
  function exercise(seed) {
    const team = advance(new WildfireTeam(seed), 30);
    team.report({ x: 930, y: 830 });
    team.dispatch();
    return advance(team);
  }
  const first = exercise(7);
  assert.equal(first.status, "complete");
  assert.equal(first.reports.length, 4);
  assert.deepEqual(exercise(7).events, first.events);
  assert.notDeepEqual(exercise(8).events, first.events);
  for (let seed = 0; seed < 12; seed++) assert.equal(advance(new WildfireTeam(seed)).status, "complete");
});

test("Fleet can launch the exercise and cache all its files offline", () => {
  const live = new URL("../../dashboard/live/", import.meta.url);
  const read = (name) => readFileSync(new URL(name, live), "utf8");
  assert.match(read("station.js"), /teaming\.html/);
  const manifest = read("offline.js");
  for (const ext of ["html", "js", "css", "mjs"]) {
    const file = "teaming." + ext;
    assert.ok(read(file).length > 0);
    assert.ok(manifest.includes(JSON.stringify(file)));
  }
});
