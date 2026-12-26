// Smoke test of the WebAssembly live session, run in CI with Node:
//   node tools/live_smoke.cts build-wasm/kestrel_live.js scenarios/swarm_search.cfg
const assert: typeof import("assert") = require("assert");
const fs: typeof import("fs") = require("fs");
const path: typeof import("path") = require("path");

import type { Drone, PilotWasm, Site, Sticks } from "../dashboard/live/pilot-model.ts";

/** kl_state, as far as this test reads it. */
interface LiveState {
  t: number;
  agents: { alive: number }[];
}
/** A behavior-tree node from kl_tree. */
interface TreeNode {
  name: string;
  status: string;
  children: TreeNode[];
}

// The same module also exports the pilot's flight-model entry points.
const KestrelLive: (options?: object) => Promise<KestrelModule & PilotWasm> = require(path.resolve(process.argv[2]));
KestrelLive().then(async (M) => {
  const call = M.ccall.bind(M);
  const text = (name: string) => M.UTF8ToString(call(name, "number", [], []));
  assert.strictEqual(call("kl_create", "number", ["string", "number"], [fs.readFileSync(process.argv[3], "utf8"), 1]), 0, text("kl_error"));

  const start = Date.now();
  call("kl_advance", null, ["number"], [60]);
  const speed = 60000 / Math.max(1, Date.now() - start);
  let state = JSON.parse(text("kl_state")) as LiveState;
  assert.ok(Math.abs(state.t - 60) < 0.01, "time advanced");
  assert.ok(state.agents.length >= 1 && state.agents.every((a) => a.alive), "drones flying");

  assert.strictEqual(call("kl_zone", "number", ["string", "number", "number", "number"], ["gps_jammers", 300, 0, 120]), 0);
  assert.strictEqual(call("kl_zone", "number", ["string", "number", "number", "number"], ["gps_jammers", 0, 0, -1]), 1, "bad radius refused");
  const tree = JSON.parse(M.UTF8ToString(call("kl_tree", "number", ["number"], [0]))) as TreeNode;
  assert.strictEqual(tree.name, "Root", "behavior tree");
  assert.ok(tree.children.some((c) => c.status === "running"), "a running branch");
  assert.strictEqual(M.UTF8ToString(call("kl_tree", "number", ["number"], [99])), "null", "no such drone");
  assert.ok((JSON.parse(text("kl_layers")) as { limits: { nav_sigma_max: number } }).limits.nav_sigma_max > 0, "mission limits");
  assert.strictEqual(call("kl_fail", "number", ["number"], [0]), 0);
  call("kl_advance", null, ["number"], [20]);
  state = JSON.parse(text("kl_state"));
  assert.strictEqual(state.agents[0].alive, 0, "drone 0 failed");
  const exported = text("kl_export");
  assert.ok(/gps_jammers = 300\.0 0\.0 120\.0@60\.00/.test(exported), exported);
  assert.ok(/agent_failures = .*\b0@60\.00/.test(exported), exported);

  assert.strictEqual(call("kl_rewind", "number", ["number"], [30]), 0);
  state = JSON.parse(text("kl_state"));
  assert.ok(Math.abs(state.t - 30) < 0.01 && state.agents[0].alive === 1, "rewound before the failure");
  // Drive the actual browser controller against the compiled quad, with a flat test field.
  const { Flight, DT, HALF, drones, Plains, TILES, tileName, towns, starts, guidance } = await import("../dashboard/live/pilot-model.ts");
  const terrain = { ground: () => 0, land: () => 40, collision: () => "" };
  // A Site without a name: the flight reads only its position and heading.
  const startPoint = { x: 0, y: 0, yaw: 0 } as Site;
  const f = new Flight(M, terrain, startPoint, 38);
  const fly = (seconds: number, input: Partial<Sticks> = {}) => {
    const stick = { forward: 0, right: 0, lift: 0, turn: 0, ...input };
    for (let i = 0; i < seconds / DT; i++) f.step(stick);
  };
  fly(5);
  assert.ok(f.trip < .01 && Math.abs(f.agl - 38) < .01 && f.battery < 100, "hover and battery drain");
  for (const [mode, speed] of [["normal", 15], ["sport", 30]] as const) {
    f.mode = mode;
    f.reset();
    fly(8, { forward: 1 });
    assert.ok(f.v > speed-.1 && f.v < speed+.1 && f.y < speed*8 && f.pitch < 0, "acceleration and pitch");
    const before = f.y;
    fly(60, { forward: 1 });
    assert.ok(Math.abs(f.y-before-speed*60) < .2, "one minute of cruise covers the right metres");
    assert.ok(Math.abs(f.trip-f.y)<.1 && Math.abs(f.home-f.y)<.1 && Math.abs(f.time-68)<.001);
    const cruise = f.y;
    fly(7);
    assert.ok(f.v < .05 && f.y > cruise + 3, "braking takes distance");
  }
  f.reset(startPoint, 10);
  f.mode = "normal";
  fly(10, { lift: -1 });
  assert.ok(f.grounded && !f.outcome && f.touch < 2, "a soft landing, and the flight goes on");
  fly(2, { lift: 1 });
  assert.ok(f.agl > 6 && !f.grounded, "take off again");
  fly(1, { turn: 1 });
  assert.ok(f.yaw > .8 && f.yaw < 1.4, "turn clockwise");
  f.mode = "fpv";
  f.reset(startPoint, 38);
  fly(2, { right: 1 });
  assert.ok(f.roll > .5 && f.x > 5 && f.agl < 36, "uncompensated tilt costs altitude");
  fly(8, { lift: -1 });
  assert.ok(f.outcome && f.wreck?.burns, "a fall wrecks it");
  const { time } = f, { since } = f.wreck;
  fly(1);
  assert.ok(Math.abs(f.time - time - 1) < .01 && Math.abs(f.wreck.since - since - 1) < .01, "time goes on after a crash");
  f.reset({ ...startPoint, y: HALF-3 }, 30);
  f.mode = "normal";
  fly(3, { forward: 1 });
  assert.ok(f.y === HALF && !f.outcome && f.v < 1, "it goes no further than the map");
  fly(3, { forward: -1 });
  assert.ok(f.y < HALF - 10);
  for (const drone of [drones.shark, drones.hornet]) {
    f.drone = drone;
    f.mode = "sport";
    f.reset(startPoint, 38);
    fly(14, { forward: 1 });
    assert.ok(Math.abs(f.v - drone.sport.speed) < .1 && f.battery < 100, drone.name + " sport speed and drain");
  }
  // Fly the actual practice terrain with every profile. Release the sticks on
  // approach and descend manually. No position snapping or auto-landing.
  const read = <T,>(name: string, Type: { new (buffer: ArrayBufferLike, byteOffset: number, length: number): T; BYTES_PER_ELEMENT: number }) => {
    const file = path.resolve(__dirname, "../dashboard/live/assets/plains", name + ".bin");
    const bytes = (require("zlib") as typeof import("zlib")).gunzipSync(fs.readFileSync(file));
    return new Type(bytes.buffer, bytes.byteOffset, bytes.length / Type.BYTES_PER_ELEMENT);
  };
  const plains = new Plains(read("overview", Int16Array));
  plains.engine = M;
  for (let tile = 0; tile < TILES ** 2; tile++) plains.settle(tile, read("tile-" + tileName(tile), Uint16Array));
  const practice = new Flight(M, plains);
  const drive = (forward = 0, lift = 0) => practice.step({ forward, lift, right: 0, turn: 0 });
  const remaining: number[] = [];
  for (const drone of Object.values<Drone>(drones)) {
    if (drone.altitude) continue;
    practice.drone = drone;
    practice.mission = true;
    practice.reset();
    const speed = drone.normal.speed;
    for (let i = 0; i < 10 / DT; i++) drive(1);
    assert.ok(Math.abs(practice.v - speed) < .1, drone.name + " cruise");
    remaining.push(practice.battery);
    for (let i = 0; i < 220 / DT && !practice.outcome && guidance(practice).range > speed ** 2 / (2 * 9.81 * Math.tan(drone.normal.tilt * Math.PI / 180)); i++) drive(1);
    for (let i = 0; i < 6 / DT; i++) drive();
    for (let i = 0; i < 22 / DT && !practice.outcome; i++) drive(0, -1);
    assert.ok(guidance(practice).complete, drone.name + " lands inside the ring");
  }
  assert.ok(remaining[1] < remaining[0] && remaining[0] < remaining[2], "airframes draw different power");
  // The Reaper starts at its loiter height whatever the requested start, and reaches 100 kt.
  practice.drone = drones.reaper;
  practice.reset(practice.start, 0);
  assert.ok(Math.abs(practice.agl - 1500) < .01 && !practice.grounded, "Reaper loiter height");
  for (let i = 0; i < 40 / DT; i++) drive(1);
  assert.ok(Math.abs(practice.v - 51) < .5 && practice.battery > 99 && !practice.outcome, "Reaper loiter speed");
  practice.drone = drones.shark;
  practice.reset(practice.start, 0);
  assert.ok(Math.abs(practice.agl - 400) < .01 && !practice.grounded, "SHARK loiter height");
  for (let i = 0; i < 12 / DT; i++) drive(1);
  assert.ok(Math.abs(practice.v - 21) < .1 && !practice.outcome, "SHARK cruise");
  // The V-BAT cruises at 28 m/s, 900 m up, and has the battery for a mission of an hour.
  practice.drone = drones.vbat;
  practice.mode = "normal";
  practice.reset(practice.start, 0);
  assert.ok(Math.abs(practice.agl - 900) < .01 && !practice.grounded, "V-BAT height");
  for (let i = 0; i < 60 / DT; i++) drive(1);
  assert.ok(Math.abs(practice.v - drones.vbat.normal.speed) < .5 && practice.battery > 97 && !practice.outcome, `V-BAT cruise ${practice.v} m/s, ${practice.battery} %`);
  practice.mission = false;
  practice.drone = drones.scout;
  practice.reset(towns[0], 10);
  for (let i = 0; i < 12 / DT; i++) drive(0, -1);
  assert.ok(practice.grounded && !practice.outcome);
  assert.ok(practice.aboveRoof && practice.agl === 0 && practice.z > plains.ground(practice.x, practice.y) + 5);
  for (let i = 0; i < 2 / DT; i++) drive(0, 1);
  assert.ok(practice.agl > 6 && practice.aboveRoof && !practice.outcome);
  practice.reset(towns[0], 10);
  practice.mode = "sport";
  for (let i = 0; i < 12 / DT; i++) drive(0, -1);
  assert.ok(practice.grounded && practice.aboveRoof && practice.touch < 2, "the landing help works in Sport too");
  // The large ones touch down at flying speed and roll out. A battery that runs out brings any of them down.
  for (const drone of [drones.reaper, drones.shark, drones.vbat]) {
    practice.drone = drone;
    practice.mode = "normal";
    practice.reset(starts[1], 0);
    practice.z -= practice.agl - 60;
    practice.agl = 60;
    for (let i = 0; i < 90 / DT && !practice.grounded && !practice.outcome; i++) drive(1, -1);
    assert.ok(practice.grounded, `${drone.name} lands: ${practice.outcome} at ${practice.touch} m/s`);
  }
  assert.strictEqual(JSON.parse(text("kl_state")).t, state.t, "practice leaves the mission clock alone");
  console.log(`live session smoke test passed (${speed.toFixed(0)}x real time)`);
});
