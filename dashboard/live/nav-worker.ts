// KestrelNav's engine, away from the page. The page starts two of these: one flies, the other looks at the camera's pictures. Each flight
// of a comparison gets one more. Like the other workers it is a script and not a module, so what it shares with the page is imported as it runs.
importScripts("./kestrel_live.js");
{
  type Model = typeof import("./nav-model.ts");
  type Tell = import("./nav-model.ts").Tell;
  type Switch = import("./nav-model.ts").Switch;
  const say = (message: Tell, give: Transferable[] = []) => self.postMessage(message, { transfer: give });
  const file = async (path: string) => {
    const response = await fetch(path);
    if (!response.ok) throw new Error(`Could not load ${path.split("/").pop()} (${response.status})`);
    return response;
  };
  const bitmap = async (path: string) => createImageBitmap(await (await file(path)).blob()),
    tile = async (...which: Parameters<import("./beam-area.ts").Area["picture"]>) => createImageBitmap(await area.picture(...which));

  let model: Model, area: import("./beam-area.ts").Area, nav: import("./nav-model.ts").NavEngine;
  let sure = 1;
  /** Pixels in a metre of the sharp photos. */
  const DENSE = 1.664;

  async function load(eyes: boolean) {
    const { Area } = await import("./beam-area.ts");
    model = await import("./nav-model.ts");
    area = await Area.read(model.AREA);
    nav = new model.NavEngine(await self.KestrelLive());
    let classes: string[] = [];
    if (eyes) {
      const [net, about] = await Promise.all([file("assets/nav/overhead.bin").then((r) => r.arrayBuffer()), file("assets/nav/overhead.json").then((r) => r.json())]);
      nav.loadNet(new Uint8Array(net));
      ({ classes, sure } = about);
    } else [chart, buildings] = await Promise.all([map(), area.districts().then(solid)]);
    say({ tell: "ready", classes });
  }

  type Plan = import("./nav-model.ts").Plan;
  let chart: import("./nav-model.ts").Chart;
  /** The buildings that are loaded: what is tall anywhere, and with each plan the tiles that it touches. */
  let buildings: import("./beam-model.ts").Footprint[] = [];
  const tilesLoaded = new Set<number>();
  async function solid(parts: import("./beam-area.ts").Part[]) {
    const { footprints } = await import("./beam-model.ts");
    return parts.flatMap(({ x, y, span, city }) => footprints(nav.engine, city, span, x, y));
  }
  /** The map that the drone carries, for all of the ground that is drawn. */
  async function map() {
    const { AREA, GROUND, chartSize } = model,
      [width, height] = area.meta.size,
      [wide, high] = chartSize("photo"),
      side = (4000 * wide) / (GROUND.east - GROUND.west);
    const ctx = new OffscreenCanvas(side, side).getContext("2d", { willReadFrequently: true })!,
      grey = new Uint8Array(wide * high),
      photos = [];
    for (let top = 0; top < high; top += side) for (let left = 0; left < wide; left += side) photos.push([left, top]);
    const metres = 4000 / side,
      images = Promise.all(photos.map(([left, top]) => tile("mid", (left * metres + GROUND.west + width / 2) / 4000, (top * metres + height / 2 - GROUND.north) / 4000)));
    const sea = await bitmap(`assets/beam/${AREA}/water.png`);
    for (const [i, image] of (await images).entries()) {
      ctx.drawImage(image, 0, 0, side, side);
      image.close();
      const { data } = ctx.getImageData(0, 0, side, side),
        [left, top] = photos[i];
      for (let k = 0; k < side * side; k++) grey[(top + Math.floor(k / side)) * wide + left + (k % side)] = 0.299 * data[4 * k] + 0.587 * data[4 * k + 1] + 0.114 * data[4 * k + 2];
    }
    const [cols, rows] = chartSize("water"),
      wet = new OffscreenCanvas(cols, rows).getContext("2d", { willReadFrequently: true })!,
      spot = width / sea.width;
    wet.drawImage(sea, (GROUND.west + width / 2) / spot, (height / 2 - GROUND.north) / spot, (GROUND.east - GROUND.west) / spot, (GROUND.north - GROUND.south) / spot, 0, 0, cols, rows);
    const { data } = wet.getImageData(0, 0, cols, rows);
    return { grey, water: Uint8Array.from({ length: cols * rows }, (_, i) => data[4 * i]) };
  }
  /** Load the buildings that a plan can meet, and say what is wrong with it, or "". */
  async function check(plan: Plan) {
    const { GROUND, chartSize, cityTiles, flaw } = model,
      more = cityTiles(area, plan).filter((tile) => !tilesLoaded.has(tile));
    const blocks = await Promise.all(more.map((tile) => area.block(tile)));
    area.fine.clear(); // the drone's map has the ground 50 m apart everywhere
    buildings = buildings.concat(await solid(blocks.map(({ part }) => part)));
    for (const tile of more) tilesLoaded.add(tile);
    const [cols, rows] = chartSize("water"),
      sea = (x: number, y: number) => chart.water[Math.floor(((GROUND.north - y) / (GROUND.north - GROUND.south)) * rows) * cols + Math.floor(((x - GROUND.west) / (GROUND.east - GROUND.west)) * cols)] > 127;
    return flaw(area, plan, buildings, (x, y) => area.wet(x, y) ?? sea(x, y));
  }
  /** Have the engine ready for a plan. The same one again costs nothing. */
  let ready = "";
  async function prepare(plan: Plan) {
    const wanted = JSON.stringify(plan);
    if (wanted === ready) return;
    const wrong = await check(plan);
    if (wrong) throw new Error(wrong);
    nav.load(area, chart, plan, buildings);
    ready = wanted;
  }

  let rate = 0,
    last = 0,
    shown = 0, // when the lidar's blocks were last sent
    flying = false,
    timer: ReturnType<typeof setTimeout> | undefined;
  function fly() {
    const now = performance.now();
    // What the processor cannot keep up with is left out rather than put off.
    let left = Math.min(0.25, (now - last) / 1000) * rate;
    last = now;
    while (left > 0 && flying && performance.now() - now < 60) {
      flying = nav.advance(Math.min(0.1, left));
      left -= 0.1;
    }
    report();
    clearTimeout(timer);
    if (flying && rate) timer = setTimeout(fly, 50);
  }
  function report() {
    const now = performance.now(),
      due = now - shown > 500 || !flying;
    if (due) shown = now;
    const blocks = due ? nav.blocks() : null;
    say({ tell: "moment", moment: nav.now(), profile: nav.profile(), blocks }, blocks ? [blocks.buffer] : []);
  }

  const tiles = new Map<string, Promise<ImageBitmap | null>>();
  /** The sharpest photo of a tile, or null over the sea. The last few are kept. */
  function photo(col: number, row: number) {
    const kind = area.kind(area.tile(col, row)),
      key = `${col} ${row}`;
    if (!tiles.has(key)) tiles.set(key, kind ? tile(kind === 2 ? "photo" : "far", col, row).catch(() => null) : Promise.resolve(null));
    if (tiles.size > 8) tiles.delete(tiles.keys().next().value!);
    return tiles.get(key)!;
  }
  /** The downward camera's picture, north up: `wide` metres across round a place, with corners that motion can be read from and aircraft. */
  async function look(x: number, y: number, wide: number) {
    const side = Math.round(wide * DENSE),
      canvas = new OffscreenCanvas(side, side),
      ctx = canvas.getContext("2d", { willReadFrequently: true })!,
      [width, height] = area.meta.size;
    ctx.fillStyle = "#1d2f3a";
    ctx.fillRect(0, 0, side, side);
    const [west, north] = [x - wide / 2 + width / 2, height / 2 - y - wide / 2]; // from the area's north-west corner
    for (let row = Math.floor(north / 1000); row * 1000 < north + wide; row++)
      for (let col = Math.floor(west / 1000); col * 1000 < west + wide; col++) {
        const image = await photo(col, row);
        if (image) ctx.drawImage(image, (col * 1000 - west) * DENSE, (row * 1000 - north) * DENSE, 1000 * DENSE, 1000 * DENSE);
      }
    const { data } = ctx.getImageData(0, 0, side, side),
      found = nav.find(data, side, side, sure).map(({ kind, score, x: right, y: down }) => ({ kind, score, x: x - wide / 2 + right / DENSE, y: y + wide / 2 - down / DENSE }));
    const image = canvas.transferToImageBitmap();
    say({ tell: "picture", image, x, y, wide, corners: model.corners(data, side), found }, [image]);
  }
  /** Fly the whole route with something switched off, and say how far off the estimate was every five seconds. */
  function compare(seed: number, name: string, off: Switch[]) {
    nav.start(seed);
    for (const what of off) nav.use(what, what === "spoof");
    const missed: number[] = [];
    for (let more = true; more; ) {
      const from = performance.now();
      while (more && performance.now() - from < 120) {
        more = nav.advance(5);
        missed.push(model.missed(nav.now()));
      }
      say({ tell: "run", name, missed, over: !more });
    }
  }

  /** One thing after another, so that nothing meets a half-loaded engine. */
  let queue: Promise<unknown> = Promise.resolve();
  self.onmessage = ({ data }: MessageEvent<import("./nav-model.ts").Ask>) => {
    const run = async () => {
      if (data.do === "load") await load(data.eyes);
      else if (data.do === "look") await look(data.x, data.y, data.wide);
      else if (data.do === "check") say({ tell: "checked", plan: data.plan, flaw: await check(data.plan) });
      else if (data.do === "start") {
        await prepare(data.plan);
        nav.start(data.seed);
        [flying, shown, last] = [true, 0, performance.now()];
        fly();
      } else if (data.do === "rate") {
        [rate, last] = [data.rate, performance.now()];
        if (flying) fly();
      } else if (data.do === "use") nav.use(data.name, data.on), report();
      else if (data.do === "resume") nav.resume();
      else if (data.do === "compare") await prepare(data.plan), compare(data.seed, data.name, data.off);
      else if (data.do === "go" && !nav.go(data.x, data.y, data.z)) say({ tell: "refused" });
    };
    const failed = (error: unknown) => say({ tell: "error", message: error instanceof Error ? error.message : String(error) });
    queue = queue.then(run).catch(failed);
  };
}
