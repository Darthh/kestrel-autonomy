importScripts("./kestrel_live.js");

self.onmessage = async ({ data }) => {
  try {
    const { Engine } = await import("./recorder.mjs");
    const { FieldSite } = await import("./geography.mjs");
    const { forecast } = await import("./decision-forecast.mjs");
    const engine = new Engine(await self.KestrelLive());
    const site = await FieldSite.load(data.plan.site);
    self.postMessage({ result: forecast(engine, site, data) });
  } catch (err) {
    self.postMessage({ error: String(err.message || err) });
  }
};
