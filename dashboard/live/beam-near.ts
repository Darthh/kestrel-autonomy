// What KestrelBeam draws within a kilometre or so of the camera: roads with their lanes, painted from above into a texture that the
// ground and the bridges look up, lamps, signals, signs, boats and parked cars, and the traffic on the freeways.
import { TILE } from "./beam-area.ts";
import { CELL, TRACE, boardSize, drive, hang, lots, ribbonMesh, solids, streams } from "./beam-detail.ts";
import type { Board, Detail, Stand, Stream } from "./beam-detail.ts";
import { apart } from "./beam-model.ts";
import type { BeamScene, Program, Shot } from "./beam-scene.ts";
import * as shader from "./beam-shaders.ts";
import { MARK_STRIDE, landmarkMesh, readLandmarks } from "./landmarks.ts";

/** Texture units of the roads and of the freeway signs. */
const LANES = 22,
  WORDS = 23;
/** Pixels a side of a tile's picture of its roads. */
const PX = 1024;
/** Metres within which each kind of thing shows. Boats and pylons, which are not named here, show wherever a tile is loaded. */
const REACH: Record<string, number> = { hydrant: 220, busstop: 320, stop: 380, lamp: 700, mast: 950, signal5: 800, signal8: 800, signal11: 800, signal14: 800, pole: 1000, skiff: 1100, balcony: 480, balcony2: 480, arcade: 700, awning: 500, awning2: 500, watertank: 900, cistern: 800, stairhut: 1200, laundry: 420, rooftop: 900, condenser: 220, windowunit: 260, porch: 700, picket: 300, gardenwall: 420, gateway: 420, carshade: 500, dish: 260, mailbox: 160, wheeliebin: 200, dumpster: 400, seat: 220, shrub: 380, shrub2: 380, flowers: 380 };
/** Rows of the materials table (tools/beam_landmarks/kit.py). */
export const CONCRETE = 4,
  STEEL = 8;
/** The most vehicles on the freeways at a time. */
const STREAM = 2400;
/** Grass stands in clumps of so many blades on two grids: metres a cell, and metres from the eye where each starts and ends. */
const BLADES = 7,
  LAWNS = [
    [0.22, 0, 16],
    [0.5, 14, 60],
  ] as const;

interface Mesh {
  vao: WebGLVertexArrayObject;
  /** The first index of each level of detail, and the end. */
  levels: number[];
  reach: number;
}
/** A tile's detail on the graphics card. */
interface Close {
  tile: number;
  x: number;
  y: number;
  z: number;
  /** When a camera last wanted it. */
  seen: number;
  loading: boolean;
  /** Layers of the roads on the ground and on bridges, or -1. */
  layers: [ground: number, raised: number];
  buffers: WebGLBuffer[];
  things?: WebGLBuffer;
  stands: Stand[];
  cars?: WebGLBuffer;
  lots: Omit<Stand, "prop">[];
  streams: Stream[];
  /** Barriers and the frames of signs, and the signs. */
  solid?: { vao: WebGLVertexArrayObject; count: number };
  boards?: { vao: WebGLVertexArrayObject; count: number; words: WebGLTexture };
  wires?: { vao: WebGLVertexArrayObject; count: number };
}

export class Near {
  readonly scene: BeamScene;
  /** Metres ahead of the camera within which tiles are wanted, how many at most, and how many of them may have bridges. */
  readonly limit: number;
  readonly most: number;
  readonly tiles = new Map<number, Close>();
  /** Layers that no tile uses: for the ground, then for bridges. */
  readonly spare: [number[], number[]];
  /** Whether this graphics card can paint the roads. */
  readonly paints: boolean;
  props: Mesh[] = [];
  /** The lorry among them, which only the freeways use. */
  lorry = -1;
  declare trace: Program;
  declare board: Program;
  declare wire: Program;
  /** Grass, but not on a phone. */
  grass?: Program;
  declare clump: WebGLVertexArrayObject;
  declare frame: WebGLFramebuffer;
  /** The freeways' cars, then their lorries. */
  readonly flow = { cars: new Float32Array(5 * STREAM), lorries: new Float32Array(5 * STREAM), counts: [0, 0] };
  declare buffers: [WebGLBuffer, WebGLBuffer];

  constructor(scene: BeamScene) {
    const { gl, small } = scene;
    this.scene = scene;
    this.limit = small ? 800 : 1500;
    this.most = small ? 5 : 12;
    const bridges = small ? 2 : 7;
    this.spare = [Array.from({ length: this.most }, (_, i) => i), Array.from({ length: bridges }, (_, i) => this.most + i)];
    this.paints = !!(gl.getExtension("EXT_color_buffer_float") ?? gl.getExtension("EXT_color_buffer_half_float"));
    gl.activeTexture(gl.TEXTURE0 + LANES);
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, gl.createTexture());
    if (this.paints) gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.RGBA16F, PX, PX, this.most + bridges);
    else gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.RGBA8, 1, 1, 1); // the shaders have the sampler all the same
    for (const p of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D_ARRAY, p, gl.NEAREST);
    this.frame = gl.createFramebuffer();
  }

  async load(props: ArrayBuffer) {
    const { scene } = this,
      { gl } = scene;
    const { materials, models } = await readLandmarks(props);
    const made = models.map((model) => {
      const { marks, vertices, indices } = landmarkMesh({ materials, models: [model] });
      return { vao: this.mesh(vertices, indices).vao, levels: marks[0].levels, reach: REACH[model.entry.name] ?? this.limit };
    });
    this.lorry = models.findIndex(({ entry }) => entry.name === "semi");
    ({ trace: this.trace, board: this.board, wire: this.wire } = await scene.ready({
      trace: scene.link(shader.traceVertex, shader.traceFragment),
      board: scene.link(shader.boardVertex, shader.boardFragment),
      wire: scene.link(shader.wireVertex, shader.wireFragment),
    }));
    if (!scene.small) this.sow((await scene.ready({ grass: scene.link(shader.grassVertex, shader.grassFragment) })).grass);
    this.buffers = [gl.createBuffer(), gl.createBuffer()];
    for (const buffer of this.buffers) {
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(gl.ARRAY_BUFFER, this.flow.cars.byteLength, gl.DYNAMIC_DRAW);
    }
    this.props = made; // now that all is ready, tiles may come
  }

  /** Vertices as landmarks have them. */
  mesh(vertices: ArrayBuffer, indices: Uint32Array) {
    const { gl } = this.scene,
      vao = gl.createVertexArray(),
      buffers = [gl.createBuffer(), gl.createBuffer()];
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffers[0]);
    gl.bufferData(gl.ARRAY_BUFFER, vertices, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffers[1]);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
    for (const [slot, size, type, normalized, offset] of [[0, 3, gl.FLOAT, false, 0], [1, 3, gl.BYTE, true, 12], [2, 2, gl.SHORT, false, 16], [3, 1, gl.UNSIGNED_SHORT, false, 20]] as [number, number, GLenum, boolean, number][]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, type, normalized, MARK_STRIDE, offset);
    }
    gl.bindVertexArray(null);
    return { vao, buffers };
  }

  /** Name the files a camera needs next, and free what it has left behind. */
  stream(shot: Shot, now: number, files: { away: number; fetch: () => Promise<void> | undefined }[]) {
    if (!this.props.length) return;
    const { quarters } = this.scene;
    const wanted = [...this.scene.held]
      .map((quarter) => ({ quarter, away: apart(shot, quarter) }))
      .filter(({ away }) => away < this.limit)
      .sort((a, b) => a.away - b.away)
      .slice(0, this.most);
    for (const { quarter } of wanted) {
      const close = this.tiles.get(quarter.tile);
      if (close) close.seen = now;
    }
    // A tile without its own ground would leave its things in the air, or in it.
    for (const close of this.tiles.values()) if (!close.loading && (now - close.seen > 700 || quarters[close.tile].plot < 0)) this.leave(close);
    for (const { quarter, away } of wanted) {
      if (this.tiles.has(quarter.tile) || this.tiles.size >= this.most) continue;
      files.push({ away: away + 400, fetch: () => this.settle(quarter.tile, now) });
    }
  }

  async settle(tile: number, now: number) {
    const { scene, tiles } = this,
      [x, y] = scene.area.middle(tile);
    if (tiles.has(tile) || tiles.size >= this.most) return;
    const close: Close = { tile, x, y, z: scene.height(x, y), seen: now, loading: true, layers: [-1, -1], buffers: [], stands: [], lots: [], streams: [] };
    tiles.set(tile, close);
    try {
      const detail = await scene.area.detail(tile);
      close.loading = false;
      if (scene.quarters[tile].plot < 0) this.leave(close);
      else this.place(close, detail);
    } catch (error) {
      tiles.delete(tile);
      throw error;
    }
  }

  /** Put a tile's detail on the graphics card. */
  place(close: Close, detail: Detail) {
    const { scene } = this,
      { gl } = scene,
      { x, y } = close,
      height = (x: number, y: number) => scene.height(x, y);
    const buffer = (data: ArrayBufferView) => {
      const made = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, made);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      close.buffers.push(made);
      return made;
    };
    gl.bindVertexArray(null);
    if (this.paints) this.paint(close, detail);
    if (detail.stands.length) {
      // The page's ground is smoother than the survey's: what stands on it goes with it, and what stands on a bridge stays up.
      const { things } = detail;
      for (let i = 0; i < things.length; i += 5) {
        const z = height(things[i], things[i + 1]);
        if (Math.abs(things[i + 2] - z) < 2.5) things[i + 2] = z;
      }
      close.things = buffer(things);
      close.stands = detail.stands;
    }
    const parked = lots(detail, x, y, height);
    if (parked.stands.length) {
      close.cars = buffer(parked.places);
      close.lots = parked.stands;
    }
    close.streams = streams(detail, x, y, height);
    const solid = solids(detail, CONCRETE, STEEL);
    if (solid.count) {
      const { vao, buffers } = this.mesh(solid.bytes.slice(0, 4 * solid.count * MARK_STRIDE), solid.indices());
      close.solid = { vao, count: 6 * solid.count };
      close.buffers.push(...buffers);
    }
    if (detail.wires.length) {
      const lines = hang(detail.wires),
        vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      buffer(lines);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      gl.bindVertexArray(null);
      close.wires = { vao, count: lines.length / 3 };
    }
    if (detail.boards.length) this.write(close, detail.boards);
    scene.fresh ||= scene.shades({ x, y, z: close.z, reach: TILE / 2 });
  }

  /** Paint a tile's roads from above, on the ground and then on bridges. */
  paint(close: Close, detail: Detail) {
    const { scene, trace, frame, spare } = this,
      { gl } = scene,
      { mesh, raised } = ribbonMesh(detail),
      corners = mesh.length / TRACE;
    if (!corners) return;
    const vao = gl.createVertexArray(),
      data = gl.createBuffer();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, data);
    gl.bufferData(gl.ARRAY_BUFFER, mesh, gl.STREAM_DRAW);
    for (const [slot, size, offset] of [[0, 2, 0], [1, 4, 8]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 4 * TRACE, offset);
    }
    gl.useProgram(trace.program);
    gl.activeTexture(gl.TEXTURE0 + LANES);
    const lanes = gl.getParameter(gl.TEXTURE_BINDING_2D_ARRAY) as WebGLTexture;
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
    gl.viewport(0, 0, PX, PX);
    gl.disable(gl.DEPTH_TEST);
    for (const [level, first, end] of [[0, 0, raised], [1, raised, corners]] as const) {
      if (end === first || !spare[level].length) continue;
      const layer = (close.layers[level] = spare[level].pop()!);
      gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, lanes, 0, layer);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      for (const margin of [1, 0]) {
        gl.uniform1i(trace.at("margin"), margin);
        gl.drawArrays(gl.TRIANGLES, first, end - first);
      }
      scene.mark(close.tile, 1, 4 + level, layer);
    }
    gl.enable(gl.DEPTH_TEST);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.bindVertexArray(null);
    gl.deleteVertexArray(vao);
    gl.deleteBuffer(data);
  }

  /** Letter the freeway signs of a tile onto one picture, and hang them up. */
  write(close: Close, boards: Board[]) {
    const { gl } = this.scene,
      [wide, high] = [512, 192],
      canvas = document.createElement("canvas"),
      c = canvas.getContext("2d")!;
    canvas.width = 2 * wide;
    canvas.height = high * Math.ceil(boards.length / 2);
    const data: number[] = [];
    boards.forEach((board, i) => {
      const size = boardSize(board),
        [left, top] = [(i % 2) * wide, Math.floor(i / 2) * high],
        px = Math.min((wide - 8) / size.wide, (high - 8) / size.high), // pixels a metre
        [w, h] = [size.wide * px, size.high * px];
      c.fillStyle = "#0b6e45";
      c.fillRect(left, top, w, h);
      c.strokeStyle = c.fillStyle = "#f4f6f2";
      c.lineWidth = 0.06 * px;
      c.beginPath();
      c.roundRect(left + 0.1 * px, top + 0.1 * px, w - 0.2 * px, h - 0.2 * px, 0.25 * px);
      c.stroke();
      c.textAlign = "center";
      c.textBaseline = "middle";
      c.font = `600 ${0.5 * px}px "Highway Gothic", "Overpass", Arial, sans-serif`;
      board.text.forEach((line, k) => c.fillText(line, left + w / 2, top + (0.5 + 0.75 * k) * px, w - 0.5 * px));
      c.font = `600 ${0.34 * px}px Arial, sans-serif`;
      c.textAlign = "right";
      c.fillText(board.exit ? `EXIT ${board.exit}  ↗` : "↗", left + w - 0.3 * px, top + h - 0.3 * px);
      // It faces the traffic, a little beyond the post at the shoulder and out over the lanes to its left.
      const [ax, ay] = [Math.cos(board.turn), Math.sin(board.turn)],
        at = (across: number, up: number, back: number) => [board.x - ay * across - ax * back, board.y + ax * across - ay * back, board.z + size.over + up];
      const [near, far] = [0.9, 0.9 + size.wide],
        [u0, u1, v0, v1] = [left / canvas.width, (left + w) / canvas.width, (top + h) / canvas.height, top / canvas.height];
      const front = [[...at(far, 0, 0.2), u0, v0], [...at(near, 0, 0.2), u1, v0], [...at(near, size.high, 0.2), u1, v1], [...at(far, size.high, 0.2), u0, v1]],
        back = [at(near, 0, 0.12), at(far, 0, 0.12), at(far, size.high, 0.12), at(near, size.high, 0.12)].map((p) => [...p, -1, -1]);
      for (const quad of [front, back]) for (const k of [0, 1, 2, 0, 2, 3]) data.push(...quad[k]);
    });
    const vao = gl.createVertexArray(),
      buffer = gl.createBuffer(),
      words = gl.createTexture();
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    for (const [slot, size, offset] of [[0, 3, 0], [1, 2, 12]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 20, offset);
    }
    gl.bindVertexArray(null);
    gl.activeTexture(gl.TEXTURE0 + WORDS);
    gl.bindTexture(gl.TEXTURE_2D, words);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, canvas);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    close.buffers.push(buffer);
    close.boards = { vao, count: data.length / 5, words };
  }

  leave(close: Close) {
    const { scene, spare } = this,
      { gl } = scene;
    close.layers.forEach((layer, level) => {
      if (layer < 0) return;
      spare[level].push(layer);
      scene.mark(close.tile, 1, 4 + level, -1);
    });
    for (const buffer of close.buffers) gl.deleteBuffer(buffer);
    for (const shape of [close.solid, close.boards, close.wires]) if (shape) gl.deleteVertexArray(shape.vao);
    if (close.boards) gl.deleteTexture(close.boards.words);
    this.tiles.delete(close.tile);
  }

  /** Draw copies of a prop at the places in a buffer, from the first on. */
  copies({ vao, levels }: Mesh, places: WebGLBuffer, first: number, count: number, level: number) {
    const { gl } = this.scene;
    gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, places);
    for (const [slot, size, offset] of [[4, 4, 0], [5, 1, 16]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 20, 20 * first + offset);
      gl.vertexAttribDivisor(slot, 1);
    }
    gl.drawElementsInstanced(gl.TRIANGLES, levels[level] - levels[0], gl.UNSIGNED_INT, 4 * levels[0], count);
  }

  /** One clump of grass: each blade is a tapering strip with a tip. */
  sow(grass: Program) {
    const { gl } = this.scene,
      leaf = [-1, 0, 1, 0, -1, 0.55, 1, 0.55, 0, 1],
      corners = Array.from({ length: BLADES }, (_, i) => Array.from({ length: 5 }, (_, k) => [leaf[2 * k], leaf[2 * k + 1], i]).flat()).flat(),
      order = Array.from({ length: BLADES }, (_, i) => [0, 1, 2, 1, 3, 2, 2, 3, 4].map((k) => 5 * i + k)).flat();
    this.clump = gl.createVertexArray();
    gl.bindVertexArray(this.clump);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(corners), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint8Array(order), gl.STATIC_DRAW);
    for (const [slot, size, offset] of [[0, 2, 0], [1, 1, 8]]) {
      gl.enableVertexAttribArray(slot);
      gl.vertexAttribPointer(slot, size, gl.FLOAT, false, 12, offset);
    }
    gl.bindVertexArray(null);
    this.grass = grass;
  }
  /** Grass in front of a camera that is near the ground. */
  mow(use: (p: Program) => void, { eye, forward }: Shot) {
    const { scene, grass } = this,
      { gl } = scene;
    if (!grass || !scene.area.has(eye[0], eye[1]) || eye[2] - scene.height(eye[0], eye[1]) > LAWNS[1][2]) return;
    use(grass);
    gl.bindVertexArray(this.clump);
    for (const [cell, start, end] of LAWNS) {
      const across = Math.round((1.6 * end) / cell),
        [x, y] = [0, 1].map((k) => Math.floor((eye[k] + 0.55 * end * forward[k]) / cell) - Math.floor(across / 2));
      gl.uniform4f(grass.at("lawn"), x, y, cell, across);
      gl.uniform2f(grass.at("ring"), start, end);
      gl.drawElementsInstanced(gl.TRIANGLES, 9 * BLADES, gl.UNSIGNED_BYTE, 0, across * across);
    }
  }

  /** All that stands still. The wide shadow map is too coarse for it. */
  draw(casting: number, use: (p: Program) => void, { eye }: Shot, seen: (x: number, y: number, z: number, reach: number) => boolean) {
    const { scene, props } = this,
      { gl } = scene,
      { marks, cars } = scene.programs;
    if (casting === 1 || !this.tiles.size) return;
    const away = (x: number, y: number, z: number, reach: number) => Math.max(0, Math.hypot(x - eye[0], y - eye[1], z - eye[2]) - reach),
      square = 0.71 * CELL,
      shown = [...this.tiles.values()].filter(({ loading, x, y, z }) => !loading && seen(x, y, z, 0.75 * TILE));
    use(marks);
    gl.uniform1i(marks.at("materials"), 10);
    gl.vertexAttrib4f(4, 0, 0, 0, 0);
    gl.vertexAttrib1f(5, 1);
    for (const { solid } of shown) {
      if (!solid) continue;
      gl.bindVertexArray(solid.vao);
      gl.drawElements(gl.TRIANGLES, solid.count, gl.UNSIGNED_INT, 0);
    }
    for (const { things, stands, z } of shown)
      for (const { prop, x, y, first, count } of stands) {
        const far = away(x, y, z, square);
        if (far < props[prop].reach && seen(x, y, z, square + 30)) this.copies(props[prop], things!, first, count, far < 160 ? 3 : 1);
      }
    use(cars);
    gl.uniform1f(cars.at("moving"), 1);
    gl.bindVertexArray(scene.movers[0].vao);
    for (const { cars: places, lots, z } of shown)
      for (const { x, y, first, count } of lots) {
        const far = away(x, y, z, square);
        if (far > 900 || !seen(x, y, z, square)) continue;
        this.park(places!, first);
        gl.drawArraysInstanced(gl.TRIANGLES, 0, scene.corners(far), count);
      }
    this.park(scene.movers[0].buffer, 0);
    if (casting) return;
    use(this.board);
    gl.uniform1i(this.board.at("words"), WORDS);
    gl.activeTexture(gl.TEXTURE0 + WORDS);
    for (const { boards } of shown) {
      if (!boards) continue;
      gl.bindTexture(gl.TEXTURE_2D, boards.words);
      gl.bindVertexArray(boards.vao);
      gl.drawArrays(gl.TRIANGLES, 0, boards.count);
    }
    use(this.wire);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    for (const { wires } of shown) {
      if (!wires) continue;
      gl.bindVertexArray(wires.vao);
      gl.drawArrays(gl.LINES, 0, wires.count);
    }
    gl.disable(gl.BLEND);
  }
  /** Let the cars' shape, which is bound, take its places from a buffer. */
  park(places: WebGLBuffer, first: number) {
    const { gl } = this.scene;
    gl.bindBuffer(gl.ARRAY_BUFFER, places);
    gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 20, 20 * first);
    gl.vertexAttribPointer(3, 1, gl.FLOAT, false, 20, 20 * first + 16);
  }

  /** Move the freeways' traffic to a time. */
  flows(seconds: number | null) {
    const { flow, scene } = this,
      { gl } = scene,
      { cars, lorries, counts } = flow;
    counts.fill(0);
    if (seconds === null || !this.props.length) return;
    for (const { streams, x, y } of this.tiles.values())
      for (const stream of streams)
        drive(stream, seconds, x, y, (px, py, z, turn, looks, lorry) => {
          const kind = Number(lorry);
          if (counts[kind] < STREAM) (lorry ? lorries : cars).set([px, py, z, turn, lorry ? 1 : looks], 5 * counts[kind]++);
        });
    this.buffers.forEach((buffer, kind) => {
      if (!counts[kind]) return;
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, kind ? lorries : cars, 0, 5 * counts[kind]);
    });
  }
  drawFlows(use: (p: Program) => void, height: number) {
    const { scene, buffers } = this,
      { gl } = scene,
      [cars, lorries] = this.flow.counts;
    if (cars) {
      use(scene.programs.cars);
      gl.uniform1f(scene.programs.cars.at("moving"), 1);
      gl.bindVertexArray(scene.movers[0].vao);
      this.park(buffers[0], 0);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, scene.corners(height), cars);
      this.park(scene.movers[0].buffer, 0);
    }
    if (lorries) {
      use(scene.programs.marks);
      gl.uniform1i(scene.programs.marks.at("materials"), 10);
      this.copies(this.props[this.lorry], buffers[1], 0, lorries, 3);
    }
  }
}
