// Reads the .glb files that Blender exports, and packs them for the pages (pack_models.ts), which read them with unpack() of airframes.ts.
import type { MeshPart, PackedPart } from "../dashboard/live/airframes.ts";

/** The parts of a glTF 2 document that decode() reads. */
interface Gltf {
  accessors: { bufferView: number; byteOffset?: number; componentType: number; count: number; type: string }[];
  bufferViews: { byteOffset?: number; byteStride?: number }[];
  nodes: {
    name: string;
    mesh: number;
    translation?: number[];
    rotation?: number[];
    scale?: number[];
    matrix?: number[];
    children?: number[];
    extras?: { axis?: number[]; reach?: number };
  }[];
  meshes: { primitives: { attributes: { POSITION: number; NORMAL: number; COLOR_0?: number }; indices: number; material: number }[] }[];
  materials: {
    name?: string;
    pbrMetallicRoughness: { baseColorFactor?: number[]; metallicFactor?: number; roughnessFactor?: number };
    extras?: { patrolHeat?: number };
    extensions?: { KHR_materials_clearcoat?: object };
  }[];
}
type MeshArray = Uint16Array | Uint32Array | Float32Array;
/** `glow` marks materials whose name starts with Glow as self-lit (finish 6.5) for the ship shader. */
export function decode(buffer: ArrayBuffer, glow = false): MeshPart[] {
  const h = new DataView(buffer);
  if (h.getUint32(0, true) !== 0x46546c67 || h.getUint32(4, true) !== 2)
    throw Error("Expected a glTF 2 binary.");
  const length = h.getUint32(12, true),
    data = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 20, length))) as Gltf;
  function read(i: number) {
    const a = data.accessors[i],
      v = data.bufferViews[a.bufferView];
    const Type = (
      { 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array } as Partial<
        Record<number, new (buffer: ArrayBuffer, byteOffset: number, length: number) => MeshArray>
      >
    )[a.componentType];
    if (!Type || v.byteStride) throw Error("Unsupported mesh data layout.");
    return new Type(
      buffer,
      28 + length + (v.byteOffset || 0) + (a.byteOffset || 0),
      a.count * ({ SCALAR: 1, VEC4: 4 }[a.type] ?? 3)
    );
  }
  const groups = new Map<string, Omit<MeshPart, "vertices" | "indices"> & { vertices: number[]; indices: number[] }>();
  /** Blender's axis of a rotor, in the axes of glTF. */
  const shafts: Record<string, number[]> = { X: [1, 0, 0], Y: [0, 0, -1], Z: [0, 1, 0] };
  for (const node of data.nodes) {
    const rotor = node.name.startsWith("Rotor_"),
      hinge = /^Hinge_[a-z]+_[A-Z]+/.exec(node.name)?.[0],
      name = rotor ? node.name : (hinge ?? /^Screen_[a-z0-9]+/.exec(node.name)?.[0] ?? /^(Gear|Stowed|Glass|Crew|Pylon)_/.exec(node.name)?.[1] ?? "Body");
    if (node.rotation || node.scale || node.matrix || node.children || (!rotor && !hinge && node.translation))
      throw Error("Bake static node transforms before export.");
    if (!groups.has(name))
      groups.set(name, {
        name,
        pivot: node.translation || [0, 0, 0],
        axis: (rotor ? shafts[node.name.split("_")[1]] : node.extras?.axis) ?? [0, 1, 0],
        reach: node.extras?.reach ?? 0,
        vertices: [],
        indices: [],
      });
    const batch = groups.get(name)!;
    for (const prim of data.meshes[node.mesh].primitives) {
      const pos = read(prim.attributes.POSITION),
        normal = read(prim.attributes.NORMAL),
        // The detailed models carry their contact shadows as 16-bit greys, four numbers a vertex.
        shade = prim.attributes.COLOR_0 === undefined ? null : read(prim.attributes.COLOR_0);
      if (shade && !(shade instanceof Uint16Array && shade.length === (pos.length / 3) * 4)) throw Error("Unsupported vertex colors.");
      const { name, pbrMetallicRoughness: mat, extensions, extras } = data.materials[prim.material];
      const shiny = (mat.metallicFactor ?? 1) > 0.9 ? 2 : extensions?.KHR_materials_clearcoat ? 1 : 0; // glTF leaves out a metalness of 1
      const [r, g, b] = mat.baseColorFactor || [1, 1, 1],
        offset = batch.vertices.length / 10;
      for (let i = 0; i < pos.length; i += 3) {
        const light = shade ? shade[(i / 3) * 4] / 65535 : 1;
        batch.vertices.push(
          pos[i],
          pos[i + 1],
          pos[i + 2],
          normal[i],
          normal[i + 1],
          normal[i + 2],
          r * light,
          g * light,
          b * light,
          glow && (name?.startsWith("Glow") ?? false) ? 6.5 : extras?.patrolHeat ?? (Math.min(mat.roughnessFactor ?? 0.5, 0.99) + shiny)
        );
      }
      for (const index of read(prim.indices)) batch.indices.push(index + offset);
    }
  }
  return [...groups.values()].sort((a, b) => Number(a.name === "Glass") - Number(b.name === "Glass")).map((b) => {
    const Index = b.vertices.length / 10 > 65535 ? Uint32Array : Uint16Array;
    return { ...b, vertices: new Float32Array(b.vertices), indices: new Index(b.indices) };
  });
}

/** A model in about a quarter of the bytes once compressed: places to 1/65535 of the part's size, normals to 1/1023 and colors to 12 bits. */
export function pack(parts: MeshPart[]): Uint8Array {
  const columns: Uint8Array[] = [];
  const column = (values: number[], wide: number) => {
    const bytes = new Uint8Array(wide * values.length),
      spare = 32 - 8 * wide;
    let last = 0;
    values.forEach((value, i) => {
      if (!(value >= 0 && value < 2 ** (8 * wide))) throw Error("A number does not fit: " + value);
      const step = ((value - last) << spare) >> spare,
        folded = (step << 1) ^ (step >> 31); // small steps down are small numbers too
      for (let b = 0; b < wide; b++) bytes[b * values.length + i] = folded >> (8 * b);
      last = value;
    });
    columns.push(bytes);
  };
  const heads = parts.map(({ vertices, indices, ...part }): PackedPart => {
    const corners = vertices.length / 10,
      slot = (k: number) => Array.from({ length: corners }, (_, i) => vertices[10 * i + k]),
      low: number[] = [],
      size: number[] = [],
      finishes = [...new Set(slot(9))];
    for (let k = 0; k < 3; k++) {
      const values = slot(k);
      low[k] = values.reduce((a, b) => Math.min(a, b), Infinity);
      size[k] = values.reduce((a, b) => Math.max(a, b), -Infinity) - low[k];
      column(values.map((v) => Math.round(((v - low[k]) / (size[k] || 1)) * 65535)), 2);
    }
    for (let k = 3; k < 6; k++) column(slot(k).map((v) => Math.round((v + 2) * 1023)), 2);
    for (let k = 6; k < 9; k++) column(slot(k).map((v) => Math.round(Math.sqrt(v) * 4095)), 2);
    column(slot(9).map((v) => finishes.indexOf(v)), 1);
    column([...indices], 3);
    return { ...part, corners, count: indices.length, low, size, finishes };
  });
  const head = new TextEncoder().encode(JSON.stringify(heads)),
    file = new Uint8Array(4 + head.length + columns.reduce((sum, c) => sum + c.length, 0));
  new DataView(file.buffer).setUint32(0, head.length, true);
  let at = 4;
  for (const piece of [head, ...columns]) {
    file.set(piece, at);
    at += piece.length;
  }
  return file;
}
