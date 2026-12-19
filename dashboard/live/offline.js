// Opt-in cache limited to this station, same-origin simulator and chosen atlas.
const name = "kestrel-command-1-" + self.registration.scope;
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("message", (e) => {
  const site = e.data,
    port = e.ports[0];
  if (!port || typeof site !== "string" || !/^[a-z-]+$/.test(site)) return;
  const files = [
    "./",
    "index.html",
    "aircraft.json",
    "presets.js",
    "kestrel_live.js",
    "kestrel_live.wasm",
    "station.js",
    "tutorial.js",
    "station.css",
    "identity.css",
    "hud.js",
    "motion.js",
    "missions.mjs",
    "recorder.mjs",
    "geography.mjs",
    "pilot.html",
    "pilot.css",
    "pilot.js",
    "pilot-model.mjs",
    "pilot-scene.js",
    "pilot-shaders.js",
    "pilot-hud.js",
    "assets/plains/fields.webp",
    "assets/plains/surface.bin",
    "assets/plains/cover.bin",
    "terrain.js",
    "profile.js",
    "airframes.mjs",
    ...[
      "vbat", "xbat", "ghostx", "bolt", "mq9", "mq1b", "mq8b", "rq4b", "rq7b", "mq8c",
      "lucas", "x47b", "neuron", "shahed238", "shahed136", "avenger", "akinci", "aksungur",
      "mavic3", "evomax",
      "lancet", "switchblade600", "hx2", "warmate", "hornet", "harop",
      "fp1", "liutyi", "gerbera", "molniya", "ram2x", "mq28",
      "fpv", "vampire", "orlan10", "leleka", "shark",
      "tb2", "mohajer6", "ch95", "wingloong2", "hermes900",
    ].map((x) => "assets/aircraft/" + x + ".glb"),
    "scene.js",
    "survey-map.js",
    "tactical.js",
    "reports.js",
    "layouts.js",
    "views.js",
    "studio.js",
    "exploration.html",
    "exploration.css",
    "exploration.mjs",
    "exploration-view.js",
    "exploration.js",
    "worker.js",
    "validation.json",
    "validation.html",
    "validation.css",
    "validation.js",
    "recordings.json",
    "ntnu-notice.txt",
    "assets/icons.svg",
    "assets/kestrel-autonomy.svg?v=wing-k",
    "assets/kestrel-icon.svg?v=wing-k",
    ...[
      "leaflet.js",
      "leaflet.css",
      "flag-us.svg",
      "flag-fr.svg",
      "flag-ir.svg",
      "flag-tr.svg",
      "flag-cn.svg",
      "flag-ru.svg",
      "flag-ua.svg",
      "flag-de.svg",
      "flag-pl.svg",
      "flag-il.svg",
      "flag-au.svg",
      ...[400, 500, 600, 700].map((x) => "barlow-latin-" + x + "-normal.woff2"),
      ...[400, 500].map((x) => "ibm-plex-mono-latin-" + x + "-normal.woff2"),
    ].map((x) => "assets/vendor/" + x),
    ...["site.json", "aerial.webp", "height.i16", "relief.webp", "water.png"].map(
      (x) => "assets/atlas/" + site + "/" + x
    ),
  ];
  e.waitUntil(
    caches
      .open(name)
      .then((cache) => cache.addAll(files))
      .then(() =>
        port.postMessage("Site saved. Bookmark the shared simulation link to reopen this plan offline.")
      )
      .catch(() => port.postMessage("Could not store all files. Check the connection and available space."))
  );
});
self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET" || !e.request.url.startsWith(self.registration.scope)) return;
  e.respondWith(
    fetch(e.request).catch(async () => {
      const cache = await caches.open(name);
      return (
        (await cache.match(e.request, { ignoreSearch: e.request.mode === "navigate" })) || Response.error()
      );
    })
  );
});
