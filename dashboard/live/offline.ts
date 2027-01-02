// Opt-in cache limited to this station, same-origin simulator and chosen atlas.
// A classic service-worker script: self is the ServiceWorkerGlobalScope (the webworker lib types it as a plain worker).
const sw = self as unknown as ServiceWorkerGlobalScope;
const cacheName = "kestrel-command-1-" + sw.registration.scope;
sw.addEventListener("activate", (e) => e.waitUntil(sw.clients.claim()));
sw.addEventListener("message", (e) => {
  // The folder of the site's wider map and, where it has one, the files of its part of KestrelBeam.
  const { atlas, city } = (e.data ?? {}) as { atlas?: unknown; city?: unknown },
    port = e.ports[0],
    folder = (v: unknown): v is string => typeof v === "string" && /^[a-z-]+$/.test(v);
  if (!port || !folder(atlas)) return;
  if (city !== undefined && !(Array.isArray(city) && city.every((v) => typeof v === "string" && /^assets\/beam\/[a-z-]+\/[a-z0-9-]+\.[a-z0-9]+$/.test(v)))) return;
  const files = [
    "./",
    "index.html",
    "aircraft.json",
    "presets.js",
    "kestrel_live.js",
    "kestrel_live.wasm",
    "station.js",
    "kestrel.css",
    "kestrel.js",
    "kestrel-places.js",
    "kestrel-tools.js",
    "station-kestrel.js",
    "pilot-kestrel.js",
    "vbat-kestrel.js",
    "autopilot.js",
    "demo-link.js",
    "tutorial.js",
    "station.css",
    "identity.css",
    "loading.css",
    "loading.js",
    "hud.js",
    "motion.js",
    "missions.js",
    "commander.js",
    "recorder.js",
    "geography.js",
    "pilot.html",
    "pilot.css",
    "pilot.js",
    "pilot-model.js",
    "pilot-scene.js",
    "pilot-shaders.js",
    "pilot-hud.js",
    "pilot-ground.js",
    "pilot-strike.js",
    "pilot-target.js",
    "buk.js",
    "shapes.js",
    "lighting.js",
    "beam-effects.js",
    "photo-layers.js",
    "shaders/airframe.js",
    "shaders/beam.js",
    "shaders/effects.js",
    "shaders/explosion.js",
    "shaders/lighting.js",
    "shaders/pilot.js",
    "shaders/target.js",
    "shaders/terrain.js",
    "shaders/vbat.js",
    "compass.js",
    "explosion.js",
    "touchdown.js",
    "assets/flight/sky.bin",
    "assets/flight/ground.bin",
    "assets/plains/fields-preview.webp",
    "assets/plains/overview.bin",
    ...Array.from({ length: 400 }, (_, i) => [Math.floor(i / 20), i % 20].map((v) => String(v).padStart(2, "0")).join("")).flatMap((tile) => ["assets/plains/tile-" + tile + ".bin", "assets/plains/photo-" + tile + ".webp"]),
    "terrain.js",
    "city.js",
    "city-view.js",
    "vbat.html",
    "vbat.css",
    "vbat.js",
    "vbat-model.js",
    "vbat-scene.js",
    "assets/patrol/lri.mesh",
    "assets/patrol/oth.mesh",
    "beam-area.js",
    "beam-detail.js",
    "beam-near.js",
    "beam-model.js",
    "beam-scene.js",
    "beam-shaders.js",
    "streets.js",
    "landmarks.js",
    "landmark-worker.js",
    "profile.js",
    "airframes.js",
    ...[
      "vbat", "xbat", "ghostx", "bolt", "fury", "omen", "roadrunner", "anvil", "altius600", "mq9", "mq1b", "mq8b", "rq4b", "rq7b", "mq8c",
      "lucas", "x47b", "neuron", "shahed238", "shahed136", "avenger", "akinci", "aksungur",
      "mavic3", "evomax",
      "lancet", "switchblade600", "hx2", "warmate", "hornet", "harop",
      "fp1", "liutyi", "gerbera", "molniya", "ram2x", "mq28",
      "fpv", "vampire", "orlan10", "leleka", "shark",
      "tb2", "mohajer6", "ch95", "wingloong2", "hermes900",
    ].flatMap((x) => ["assets/aircraft/" + x + ".mesh", "assets/aircraft/thumb/" + x + ".webp"]),
    "assets/ships/nsc_758.mesh",
    "assets/ships/nsc_750.mesh",
    "assets/ships/nsc_751.mesh",
    "scene.js",
    "survey-map.js",
    "tactical.js",
    "reports.js",
    "rescue-world.js",
    "rescue-view.js",
    "layouts.js",
    "views.js",
    "studio.js",
    "worker.js",
    "decision-policy.js",
    "decision-center.js",
    "decision-worker.js",
    "decision-forecast.js",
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
    ...["site.json", "aerial.avif", "aerial-small.webp", "height.i16", "relief.webp", "water.png"].map(
      (x) => "assets/atlas/" + atlas + "/" + x
    ),
    ...((city as string[] | undefined) ?? []),
  ];
  e.waitUntil(
    caches
      .open(cacheName)
      .then((cache) => cache.addAll(files))
      .then(() =>
        port.postMessage("Site saved. Bookmark the shared simulation link to reopen this plan offline.")
      )
      .catch(() => port.postMessage("Could not store all files. Check the connection and available space."))
  );
});
sw.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET" || !e.request.url.startsWith(sw.registration.scope)) return;
  e.respondWith(
    fetch(e.request).catch(async () => {
      const cache = await caches.open(cacheName);
      const page = e.request.mode === "navigate";
      // Cloudflare redirects pilot.html to pilot: a reload asks for pilot, which is saved as pilot.html,
      // and a browser won't open a page from a redirected response.
      const hit =
        (await cache.match(e.request, { ignoreSearch: page })) ||
        (page ? await cache.match(new URL(e.request.url).pathname + ".html") : undefined);
      return hit?.redirected ? new Response(hit.body, hit) : hit || Response.error();
    })
  );
});
