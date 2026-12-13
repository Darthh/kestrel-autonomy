// Smoke test of the WebAssembly live session, run in CI with Node:
//   node tools/live_smoke.cjs build-wasm/kestrel_live.js scenarios/swarm_search.cfg
const assert = require("assert");
const fs = require("fs");
const path = require("path");

const KestrelLive = require(path.resolve(process.argv[2]));
KestrelLive().then((M) => {
  const call = (name, ret, args, values) => M.ccall(name, ret, args, values);
  const text = (name) => M.UTF8ToString(call(name, "number", [], []));
  assert.strictEqual(call("kl_create", "number", ["string", "number"], [fs.readFileSync(process.argv[3], "utf8"), 1]), 0, text("kl_error"));

  const start = Date.now();
  call("kl_advance", null, ["number"], [60]);
  const speed = 60000 / Math.max(1, Date.now() - start);
  let state = JSON.parse(text("kl_state"));
  assert.ok(Math.abs(state.t - 60) < 0.01, "time advanced");
  assert.ok(state.agents.length >= 1 && state.agents.every((a) => a.alive), "drones flying");

  assert.strictEqual(call("kl_zone", "number", ["string", "number", "number", "number"], ["gps_jammers", 300, 0, 120]), 0);
  assert.strictEqual(call("kl_zone", "number", ["string", "number", "number", "number"], ["gps_jammers", 0, 0, -1]), 1, "bad radius refused");
  const tree = JSON.parse(M.UTF8ToString(call("kl_tree", "number", ["number"], [0])));
  assert.strictEqual(tree.name, "Root", "behavior tree");
  assert.ok(tree.children.some((c) => c.status === "running"), "a running branch");
  assert.strictEqual(M.UTF8ToString(call("kl_tree", "number", ["number"], [99])), "null", "no such drone");
  assert.ok(JSON.parse(text("kl_layers")).limits.nav_sigma_max > 0, "mission limits");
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
  console.log(`live session smoke test passed (${speed.toFixed(0)}x real time)`);
});
