// Fly the comparison in its own WebAssembly instance, away from the live flight.
importScripts("./kestrel_live.js");

self.onmessage = async ({ data }) => {
  try {
    const { Engine } = await import("./recorder.ts");
    const { FieldSite } = await import("./geography.ts");
    const { forecast } = await import("./decision-forecast.ts");
    const engine = new Engine(await self.KestrelLive());
    const site = await FieldSite.load(data.plan.site, engine.module);
    self.postMessage({ result: forecast(engine, site, data) });
  } catch (err) {
    self.postMessage({ error: err instanceof Error ? err.message : String(err) });
  }
};
