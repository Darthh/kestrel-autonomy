// KestrelNav's engine, away from the page. The page starts two of these: one flies, the other looks at the camera's pictures and flies
// the comparisons. Like the other workers it is a script and not a module, so what it shares with the page is imported as it runs.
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
  const bitmap = async (path: string) => createImageBitmap(await (await file(path)).blob());

  let model: Model, area: import("./beam-area.ts").Area, nav: import("./nav-model.ts").NavEngine;
  let sure = 1;
  /** Pixels in a metre of the sharp photos. */
  const DENSE = 1.664;

  async function load(eyes: boolean) {
    const { Area } = await import("./beam-area.ts");
    model = await import("./nav-model.ts");
    area = await Area.read(model.AREA);
    nav = new model.NavEngine(await self.KestrelLive(), area);
    let classes: string[] = [];
    if (eyes) {
      const [net, about] = await Promise.all([file("assets/nav/overhead.bin").then((r) => r.arrayBuffer()), file("assets/nav/overhead.json").then((r) => r.json())]);
      nav.loadNet(new Uint8Array(net));
      ({ classes, sure } = about);
    } else await chart();
    say({ tell: "ready", datum: nav.datum, classes });
  }

  let charted: Promise<void> | undefined;
  /** Give the engine the map that the drone carries and the buildings that it can meet. */
  const chart = () =>
    (charted ??= (async () => {
      const { footprints } = await import("./beam-model.ts"),
        { AREA, GROUND, HOME, PHOTO, SPAN, WATER, cityTiles } = model;
      const side = (4000 / SPAN) * PHOTO,
        canvas = new OffscreenCanvas(side, side),
        ctx = canvas.getContext("2d", { willReadFrequently: true })!;
      const grey = new Uint8Array(PHOTO ** 2).fill(127); // where there is no photo there is nothing to match
      const [width, height] = area.meta.size;
      const photos = [];
      for (let north = GROUND.north; north > GROUND.south; north -= 4000) for (let west = GROUND.west; west < GROUND.east; west += 4000) photos.push([west, north]);
      const images = Promise.all(photos.map(([west, north]) => bitmap(area.file("mid", (west + width / 2) / 4000, (height / 2 - north) / 4000))));
      const [districts, blocks, sea] = await Promise.all([area.districts(), Promise.all(cityTiles(area).map((tile) => area.block(tile))), bitmap(`assets/beam/${AREA}/water.png`)]);
      area.fine.clear(); // the drone's map has the ground 50 m apart everywhere
      for (const [i, image] of (await images).entries()) {
        ctx.drawImage(image, 0, 0, side, side);
        const { data } = ctx.getImageData(0, 0, side, side),
          [west, north] = photos[i],
          left = Math.round(((west - HOME.x) / SPAN + 0.5) * PHOTO),
          top = Math.round(((HOME.y - north) / SPAN + 0.5) * PHOTO);
        for (let row = Math.max(0, -top); row < Math.min(side, PHOTO - top); row++)
          for (let col = Math.max(0, -left); col < Math.min(side, PHOTO - left); col++) {
            const k = 4 * (row * side + col);
            grey[(top + row) * PHOTO + left + col] = 0.299 * data[k] + 0.587 * data[k + 1] + 0.114 * data[k + 2];
          }
      }
      const metres = width / sea.width,
        wet = new OffscreenCanvas(WATER, WATER).getContext("2d", { willReadFrequently: true })!;
      wet.drawImage(sea, (HOME.x - SPAN / 2 + width / 2) / metres, (height / 2 - HOME.y - SPAN / 2) / metres, SPAN / metres, SPAN / metres, 0, 0, WATER, WATER);
      const water = new Uint8Array(WATER ** 2),
        { data } = wet.getImageData(0, 0, WATER, WATER);
      for (let i = 0; i < water.length; i++) water[i] = data[4 * i];
      const buildings = [...districts, ...blocks.map(({ part }) => part)].flatMap(({ x, y, span, city }) => footprints(nav.engine, city, span, x, y));
      nav.load(area, grey, water, buildings);
    })());

  let rate = 0,
    last = 0,
    count = 0,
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
    const found = nav.found(),
      blocks = found === count ? null : nav.blocks();
    count = found;
    say({ tell: "moment", moment: nav.now(), profile: nav.profile(), blocks });
  }

  const tiles = new Map<string, Promise<ImageBitmap | null>>();
  /** The sharpest photo of a tile, or null over the sea. The last few are kept. */
  function photo(col: number, row: number) {
    const kind = area.kind(area.tile(col, row)),
      path = area.file(kind === 2 ? "photo" : "far", col, row);
    if (!tiles.has(path)) tiles.set(path, kind ? bitmap(path).catch(() => null) : Promise.resolve(null));
    if (tiles.size > 8) tiles.delete(tiles.keys().next().value!);
    return tiles.get(path)!;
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
  /** The comparisons fly one after another, as there is one engine here. A new flight on the page drops those still to come. */
  let line: Promise<unknown> = Promise.resolve(),
    round = 0;
  /** Fly the whole route with something switched off, and say how far off the estimate was every five seconds. */
  async function compare(seed: number, name: string, off: Switch[]) {
    const mine = round;
    await chart();
    if (mine !== round) return;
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
      await new Promise((next) => setTimeout(next)); // the camera comes first
      if (mine !== round) return;
    }
  }

  /** One thing after another, so that nothing meets a half-loaded engine. */
  let queue: Promise<unknown> = Promise.resolve();
  self.onmessage = ({ data }: MessageEvent<import("./nav-model.ts").Ask>) => {
    const run = async () => {
      if (data.do === "load") await load(data.eyes);
      else if (data.do === "look") await look(data.x, data.y, data.wide);
      else if (data.do === "start") {
        nav.start(data.seed);
        [flying, count, last] = [true, 0, performance.now()];
        fly();
      } else if (data.do === "rate") {
        [rate, last] = [data.rate, performance.now()];
        fly();
      } else if (data.do === "use") nav.use(data.name, data.on), report();
      else if (data.do === "resume") nav.resume();
      else if (data.do === "drop") round++;
      else if (data.do === "go" && !nav.go(data.x, data.y, data.z)) say({ tell: "refused" });
    };
    const failed = (error: unknown) => say({ tell: "error", message: error instanceof Error ? error.message : String(error) });
    // A comparison takes a while and gives way by itself.
    if (data.do === "compare") line = line.then(() => compare(data.seed, data.name, data.off)).catch(failed);
    else queue = queue.then(run).catch(failed);
  };
}
