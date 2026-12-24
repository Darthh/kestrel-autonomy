// Isolate the batch engine from the operator's WebAssembly instance.
importScripts("./kestrel_live.js");
// What studio.ts experiment() posts: the scenario configs of both sides, the first seed, the number
// of seeds, and side A's earlier trials when comparing against a saved build (sent back unchanged).
// Workers that share the seeds each fly every stride-th one, from their own first.
async function run({ configs, seed, n, previous, first = 0, stride = 1 }: { configs: string[]; seed: number; n: number; previous?: unknown[]; first?: number; stride?: number }) {
  const { Engine } = await import("./recorder.ts");
  const engine = new Engine(await self.KestrelLive());
  const series = [];
  for (let i = first; i < n; i += stride) {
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
        alerts = 0;
      const step = Math.max(2, Math.ceil(duration / 550)),
        trace = [];
      for (let j = 0; j <= Math.ceil(duration / step) + 1; j++) {
        for (const a of f.agents)
          if (a.alive && a.outcome === "flying") {
            sum += a.err ** 2;
            samples++;
          }
        for (const [, , kind] of f.events) {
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
      const complete = f.lanes.length ? f.surveyed != null : f.agents.every((a) => a.outcome === "completed");
      pair.push({
        t: f.t,
        complete,
        returned,
        survey: f.surveyed,
        alerts,
        outcomes: f.agents.map((a) => a.outcome),
        touchdown: f.agents[0].touchdown,
        rmse: Math.sqrt(sum / Math.max(1, samples)),
        energy: 100 - f.agents.reduce((s, a) => s + a.battery, 0) / f.agents.length,
        ...(i ? {} : { trace }),
      });
    }
    series.push(pair);
    postMessage({ progress: series.length });
  }
  postMessage({ series });
}
self.onmessage = ({ data }) => run(data).catch((e) => postMessage({ error: e.message }));
