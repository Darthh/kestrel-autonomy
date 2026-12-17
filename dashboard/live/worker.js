// Isolate the batch engine from the operator's WebAssembly instance.
importScripts("./kestrel_live.js");
async function run({ configs, seed, n, previous }) {
  const { Engine } = await import("./recorder.mjs");
  const engine = new Engine(await self.KestrelLive());
  const series = [];
  for (let i = 0; i < n; i++) {
    const pair = [];
    for (const [side, cfg] of configs.entries()) {
      if (side === 0 && previous) {
        pair.push(previous[i]);
        continue;
      }
      const { duration } = engine.start(cfg, seed + i);
      let f = engine.state(),
        sum = 0,
        samples = 0,
        alerts = 0,
        survey = null;
      const step = Math.max(2, Math.ceil(duration / 550)),
        trace = [];
      for (let j = 0; j <= Math.ceil(duration / step) + 1; j++) {
        for (const a of f.agents)
          if (a.alive && a.outcome === "flying") {
            sum += a.err ** 2;
            samples++;
          }
        for (const [t, , kind] of f.events) {
          if (kind === "lane_done") survey = t;
          if (["rth", "emergency", "agent_failed", "shot_down", "crashed"].includes(kind)) alerts++;
        }
        if (i === 0)
          trace.push([f.t, ...f.agents.map((a) => [...a.e, a.alive, a.behavior.split(" > ").at(-1)])]);
        if (f.finished) break;
        engine.advance(step);
        f = engine.state();
      }
      if (!f.finished) throw Error("The experiment exceeded its scenario clock.");
      const returned = f.agents.filter((a) => a.outcome === "completed" || a.outcome.startsWith("rth:")).length;
      const complete = f.lanes.length ? f.lanes.every((l) => l[1] >= 0) : f.agents.every((a) => a.outcome === "completed");
      pair.push({
        t: f.t,
        complete,
        returned,
        survey,
        alerts,
        outcomes: f.agents.map((a) => a.outcome),
        touchdown: f.agents[0].touchdown,
        rmse: Math.sqrt(sum / Math.max(1, samples)),
        energy: 100 - f.agents.reduce((s, a) => s + a.battery, 0) / f.agents.length,
        ...(i ? {} : { trace }),
      });
    }
    series.push(pair);
    postMessage({ progress: i + 1 });
  }
  postMessage({ series });
}
self.onmessage = ({ data }) => run(data).catch((e) => postMessage({ error: e.message }));
