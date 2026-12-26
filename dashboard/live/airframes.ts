import type { AgentReport } from "./recorder.ts";
// Small renderer for Kestrel's own Blender assets. Static geometry is batched once.
// The only moving nodes are rotors with a translated pivot and a known shaft axis.

/** The physics class an aircraft flies in the engine (its `airframe` config key). */
export type Airframe = "multirotor" | "vtol" | "tailsitter";
/** [avg cost, max speed, max height, max range], as display strings. */
export type Specs = [cost: string, speed: string, height: string, range: string];
export type HangarGroup = "single" | "reusable" | "";
export type HangarSort = keyof typeof hangarSorts;
/** First flight or reveal of an aircraft, from aircraft.json. */
export interface AircraftDebut {
  year: number;
  estimated?: boolean;
  basis: string;
  source?: string;
}
/** An aircraft preset in aircraft.json `models`: what the hangar shows and the config lines it flies. */
export interface AircraftPreset {
  id: string;
  debut?: AircraftDebut;
  name: string;
  maker: string;
  summary: string;
  published?: Record<string, number | number[] | string[]>;
  assumed?: string;
  /** Survey cruise speed, m/s. */
  cruise_ms: number;
  /** Scenario config lines ("key = value") this preset adds. */
  lines: string[];
}
export type Vec3 = [number, number, number];
/** Maps a model-space axis to view space. */
export type Basis = (x: number, y: number, z: number) => Vec3;
/** One draw batch of a decoded .glb: the static body, one rotor about its pivot, a hinged part (beam-surfaces.ts), the landing
 *  gear, the bay doors that take its place once it is stowed, or the see-through canopy, which comes last. */
export interface MeshPart {
  name: string;
  pivot: number[];
  /** What it turns about, and how far a nozzle's petals reach behind their hinge. */
  axis: number[];
  reach: number;
  /** Interleaved position, normal, colour and finish: 10 floats per vertex. The finish is the roughness, plus 1 on
   *  clear-coated paint or 2 on bare metal, which both reflect their surroundings. */
  vertices: Float32Array<ArrayBuffer>;
  /** 32-bit where a batch has more vertices than 16 bits can count. */
  indices: Uint16Array<ArrayBuffer> | Uint32Array<ArrayBuffer>;
}
export interface PreviewFit {
  offset: Vec3;
  scale: number;
}
/** The agent fields the 3D drawing reads. */
export type PosedAgent = Pick<AgentReport, "attitude" | "model" | "p" | "outcome">;

// recorder.ts brings this module into the batch worker's build, which has no DOM types, so the
// canvas surfaces drawn on here are described by what they need. Only the pages draw.
interface Canvas extends EventTarget {
  width: number;
  height: number;
  getContext(id: "2d"): Context2D | null;
  getContext(id: "webgl", options?: WebGLContextAttributes): WebGLRenderingContext | null;
}
type Context2D = Pick<
  OffscreenCanvasRenderingContext2D,
  "clearRect" | "save" | "restore" | "shadowColor" | "shadowOffsetY" | "shadowBlur" | "drawImage"
> & { canvas: { width: number; height: number } };
/** A canvas that can also be drawn onto another (an HTMLCanvasElement in the pages). */
type SourceCanvas = Canvas & CanvasImageSource;
declare const document: { createElement(tag: "canvas"): SourceCanvas };

export const models: Record<string, string> = {
  vbat: "V-BAT",
  xbat: "X-BAT",
  ghostx: "Ghost-X",
  bolt: "Bolt",
  mq9: "MQ-9 Reaper",
  mq1b: "MQ-1B Predator",
  mq8b: "MQ-8B Fire Scout",
  rq4b: "RQ-4B Global Hawk",
  rq7b: "RQ-7B Shadow",
  mq8c: "MQ-8C Fire Scout",
  lucas: "LUCAS",
  x47b: "X-47B",
  neuron: "nEUROn",
  avenger: "Avenger",
  akinci: "Bayraktar AKINCI",
  aksungur: "TAI Aksungur",
  mavic3: "DJI Mavic 3",
  evomax: "Autel EVO Max",
  mq28: "MQ-28 Ghost Bat",
  vampire: "Vampire",
  orlan10: "Orlan-10",
  leleka: "Leleka-100",
  shark: "Shark",
  tb2: "Bayraktar TB2",
  mohajer6: "Mohajer-6",
  ch95: "CH-95",
  wingloong2: "Wing Loong II",
  hermes900: "Hermes 900",
  shahed238: "Shahed-238",
  shahed136: "Shahed-136",
  lancet: "Lancet",
  switchblade600: "Switchblade 600",
  hx2: "HX-2",
  warmate: "Warmate",
  hornet: "Hornet",
  harop: "Harop",
  fp1: "FP-1",
  liutyi: "AN-196 Liutyi",
  gerbera: "Gerbera",
  molniya: "Molniya",
  ram2x: "RAM II",
  fpv: "FPV quadcopter",
};
// One-way attack and loitering drones start in the hangar's Single-use group, the rest in
// Reusable. Groups are a local gallery preference and do not change how an aircraft flies.
const singleUse = new Set(["lucas", "shahed238", "shahed136", "lancet", "switchblade600", "hx2", "warmate", "hornet", "harop", "fp1", "liutyi", "gerbera", "molniya", "ram2x", "fpv"]);
export function hangarGroup(id: string, choices: Record<string, string> = {}): HangarGroup {
  const group = choices[id];
  if (group === "single" || group === "reusable" || group === "") return group;
  return singleUse.has(id) ? "single" : Object.hasOwn(models, id) ? "reusable" : "";
}
// Avg cost, max speed, max height (ceiling) and max range from public reports.
// "~" marks an estimate where sources disagree or publish no figure.
export const specs: Record<string, Specs> = {
  vbat: ["~$1 million", "~150 km/h", "6,100 m", "130 km"],
  xbat: ["~$27 million", "~1,000 km/h", "15,200 m", "3,700 km"],
  ghostx: ["~$150,000", "~100 km/h", "~3,000 m", "25 km"],
  bolt: ["~$40,000", "~65 km/h", "~1,500 m", "20 km"],
  mq9: ["$32 million", "480 km/h", "15,200 m", "1,900 km"],
  mq1b: ["$4 million", "215 km/h", "7,600 m", "1,100 km"],
  mq8b: ["~$15 million", "215 km/h", "6,100 m", "200 km"],
  mq8c: ["~$24 million", "215 km/h", "4,900 m", "~280 km"],
  rq4b: ["$130 million", "575 km/h", "18,300 m", "23,000 km"],
  rq7b: ["$750,000", "205 km/h", "4,500 m", "110 km"],
  lucas: ["$35,000", "190 km/h", "~3,000 m", "800 km"],
  x47b: ["~$400 million", "~1,000 km/h", "12,200 m", "3,900 km"],
  neuron: ["~$450 million", "~980 km/h", "~14,000 m", "~3,000 km"],
  avenger: ["~$15 million", "740 km/h", "15,200 m", "~2,900 km"],
  akinci: ["~$15 million", "360 km/h", "12,200 m", "~7,500 km"],
  aksungur: ["~$5 million", "215 km/h", "12,000 m", "~3,300 km"],
  mavic3: ["$2,200", "75 km/h", "6,000 m", "30 km"],
  evomax: ["~$10,000", "~80 km/h", "7,000 m", "20 km"],
  mq28: ["~$12 million", "~970 km/h", "~12,200 m", "3,700 km"],
  vampire: ["~$10,000", "~80 km/h", "~500 m", "~40 km"],
  orlan10: ["~$100,000", "150 km/h", "5,000 m", "120 km"],
  leleka: ["~$80,000", "140 km/h", "1,500 m", "~100 km"],
  shark: ["~$300,000", "130 km/h", "3,000 m", "60 km"],
  tb2: ["~$5 million", "220 km/h", "7,600 m", "150 km"],
  mohajer6: ["~$1 million", "200 km/h", "5,500 m", "200 km"],
  ch95: ["~$2 million", "~280 km/h", "5,000 m", "~4,000 km"],
  wingloong2: ["~$2 million", "370 km/h", "9,000 m", "~4,000 km"],
  hermes900: ["~$6.8 million", "220 km/h", "9,100 m", "1,000 km"],
  shahed238: ["~$1.4 million", "~600 km/h", "~9,000 m", "~1,500 km"],
  shahed136: ["~$35,000", "185 km/h", "~4,000 m", "~2,500 km"],
  lancet: ["~$35,000", "~300 km/h", "~5,000 m", "40 km"],
  switchblade600: ["~$100,000", "185 km/h", "~1,500 m", "40 km"],
  hx2: ["~$19,000", "220 km/h", "~1,000 m", "100 km"],
  warmate: ["~$33,000", "150 km/h", "~1,000 m", "30 km"],
  hornet: ["~$5,000", "~250 km/h", "~1,000 m", "~150 km"],
  harop: ["~$1 million", "415 km/h", "4,600 m", "1,000 km"],
  fp1: ["~$55,000", "~400 km/h", "~3,000 m", "1,600 km"],
  liutyi: ["~$200,000", "~160 km/h", "~2,000 m", "~2,500 km"],
  gerbera: ["~$10,000", "~160 km/h", "~3,000 m", "~300 km"],
  molniya: ["~$1,600", "~120 km/h", "~1,000 m", "~50 km"],
  ram2x: ["~$15,000", "~150 km/h", "~1,500 m", "~30 km"],
  fpv: ["~$400", "~140 km/h", "~500 m", "~10 km"],
};
/** The fastest an aircraft flies, m/s. */
export const topSpeed = (id: string) => parseFloat(specs[id][1].replace(/[~,]/g, "")) / 3.6;
// Battery-powered aircraft. The rest burn fuel, which the instruments label FUEL.
export const electric = new Set([
  "ghostx", "bolt", "mavic3", "evomax", "vampire", "leleka", "shark",
  "lancet", "switchblade600", "hx2", "warmate", "hornet", "molniya", "ram2x", "fpv",
]);
export const countries: Record<string, string> = {
  us: "United States", fr: "France", ir: "Iran", tr: "Türkiye", cn: "China", ru: "Russia",
  de: "Germany", pl: "Poland", il: "Israel", ua: "Ukraine", au: "Australia",
};
// The flag represents the lead developer's country, independent of the livery.
export const origins: Record<string, string> = {
  vbat: "us", xbat: "us", ghostx: "us", bolt: "us",
  mq9: "us", mq1b: "us", mq8b: "us", rq4b: "us", rq7b: "us", mq8c: "us",
  lucas: "us", x47b: "us", neuron: "fr", shahed238: "ir", shahed136: "ir",
  avenger: "us", akinci: "tr", aksungur: "tr", mavic3: "cn", evomax: "cn",
  lancet: "ru", switchblade600: "us", hx2: "de", warmate: "pl", hornet: "us", harop: "il",
  fp1: "ua", liutyi: "ua", gerbera: "ru", molniya: "ru", ram2x: "ua", mq28: "au",
  fpv: "ru", vampire: "ua", orlan10: "ru", leleka: "ua", shark: "ua", tb2: "tr",
  mohajer6: "ir", ch95: "cn", wingloong2: "cn", hermes900: "il",
};
export function aircraftFlag(id: string, code = origins[id]) {
  const country = countries[code];
  return `<img class="aircraft-flag" src="assets/vendor/flag-${code}.svg" alt="${country}" title="${country}">`;
}
export const hangarSorts = {
  name: "Name",
  country: "Country",
  date: "Creation date",
  cost: "Avg cost",
  speed: "Max speed",
  range: "Max range",
  height: "Max height",
};
const specIndex = { cost: 0, speed: 1, height: 2, range: 3 };
const alphabet = new Intl.Collator("en", { numeric: true, sensitivity: "base" });
export const hangarAscending = (by: HangarSort) => by === "name" || by === "country";

// Sort a copy for both hangar controls. Keep the plan's catalogue order intact.
export function hangarOrder(
  entries: { id: string; debut?: Pick<AircraftDebut, "year" | "estimated"> }[],
  by: HangarSort = "name",
  ascending = hangarAscending(by)
) {
  const rows = entries.map(({ id, debut }) => {
    if (by === "name") return { id, value: models[id], label: "" };
    if (by === "country") return { id, value: countries[origins[id]], label: "" };
    if (by === "date") {
      const label = debut ? (debut.estimated ? "~" : "") + debut.year : "";
      return { id, value: debut?.year, label };
    }
    const label = specs[id][specIndex[by]];
    const amount = parseFloat(label.replace(/[~$,]/g, ""));
    return { id, value: label.endsWith(" million") ? amount * 1e6 : amount, label };
  });
  return rows.sort((a, b) => {
    if ((a.value == null) !== (b.value == null)) return a.value == null ? 1 : -1;
    const delta =
      typeof a.value === "string" ? alphabet.compare(a.value, b.value as string) : (a.value as number) - (b.value as number);
    return (ascending ? delta : -delta) || alphabet.compare(models[a.id], models[b.id]);
  });
}

export const proxy: Record<string, Airframe> = {
  vbat: "tailsitter",
  xbat: "tailsitter",
  bolt: "multirotor",
  ghostx: "multirotor",
  mq9: "vtol",
  mq1b: "vtol",
  mq8b: "multirotor",
  rq4b: "vtol",
  rq7b: "vtol",
  mq8c: "multirotor",
  // The rest fly the physics of their class: rotorcraft hover, fixed wings use the VTOL model.
  mavic3: "multirotor", evomax: "multirotor", vampire: "multirotor",
  lucas: "vtol", x47b: "vtol", neuron: "vtol", avenger: "vtol", akinci: "vtol", aksungur: "vtol",
  mq28: "vtol", orlan10: "vtol", leleka: "vtol", shark: "vtol", tb2: "vtol", mohajer6: "vtol",
  ch95: "vtol", wingloong2: "vtol", hermes900: "vtol",
  shahed238: "vtol", shahed136: "vtol", lancet: "vtol", switchblade600: "vtol", hx2: "vtol", warmate: "vtol",
  hornet: "vtol", harop: "vtol", fp1: "vtol", liutyi: "vtol", gerbera: "vtol", molniya: "vtol", ram2x: "vtol",
  fpv: "multirotor",
};
// Largest horizontal extent of each model, which sizes its map symbol.
const spans: Record<string, number> = {
  vbat: 3.1,
  xbat: 3.67,
  bolt: 2.4,
  ghostx: 2.35,
  mq9: 3.9,
  mq1b: 4.1,
  mq8b: 2.87,
  rq4b: 4.9,
  rq7b: 3.19,
  mq8c: 3.04,
  lucas: 2.99, x47b: 4.05, neuron: 3.98, avenger: 4.26, akinci: 4.28, aksungur: 4.79,
  mavic3: 2.55, evomax: 2.86, mq28: 3.34, vampire: 2.86, orlan10: 3.11, leleka: 2.39,
  shark: 3.48, tb2: 4.0, mohajer6: 3.67, ch95: 4.1, wingloong2: 4.3, hermes900: 4.05,
  shahed238: 3.01, shahed136: 2.92, lancet: 2.99, switchblade600: 3.08, hx2: 2.51, warmate: 3.2,
  hornet: 3.52, harop: 3.45, fp1: 3.61, liutyi: 4.04, gerbera: 2.44, molniya: 2.06, ram2x: 1.87, fpv: 1.09,
};
const vertex = `
attribute vec3 position,normal;
attribute vec4 finish;
uniform mat3 basis;
uniform vec3 offset,pivot,axis;
uniform vec2 turn,iris; // about the axis: cosine and sine; and of a nozzle: how far its petals reach, and by what share they open
uniform vec2 scale;
uniform float perspective;
varying vec3 N;
varying vec4 paint;
varying vec3 skin;
vec3 rotate(vec3 p){ return p*turn.x + cross(axis,p)*turn.y + axis*dot(axis,p)*(1.-turn.x); }
void main(){
  vec3 own = position;
  if(iris.y!=0. && own.x<0.) own.yz *= 1.-iris.y*own.x/iris.x;
  skin = position+pivot;
  vec3 p = basis*(rotate(own)+pivot) + offset;
  N=basis*rotate(normal);
  paint=finish;
  if(perspective>0.) gl_Position=vec4(p.xy*scale,p.z*1.0005-.08,p.z);
  else gl_Position=vec4(p.xy*scale,p.z*.08,1.);
}`;
/** Years of service on a fighter's skin, by where it lies on the aircraft in metres: streaks along the airflow, clouds of faded
 *  paint, panels that were replaced, grit, and sheets that are not quite flat between their frames. Metal is stained by heat.
 *  `near` is 0 where a pixel is too large for the finest of it. Needs hash(vec3) and noise(vec2). */
export const WEAR = `
void wear(vec3 m,float near,bool metal,inout vec3 base,inout float rough,inout vec3 n) {
  float around = m.y*1.3+m.z;
  float streak = noise(vec2(m.x*.8,around*13.)), cloud = noise(vec2(m.x*1.3+m.y,around*1.6)), grit = noise(vec2(m.x*70.,around*70.));
  vec3 bend = vec3(noise(vec2(m.x*2.6,around*2.1)),noise(vec2(m.x*2.6+17.,around*2.1)),noise(vec2(m.x*2.6,around*2.1+31.)))-.5;
  if (metal) {
    float heat = noise(vec2(m.x*4.3,around*2.2));
    base *= mix(vec3(1.05,.98,.87),vec3(.86,.94,1.07),smoothstep(.25,.75,heat))*(.86+.28*streak)*(1.+(grit-.5)*.16*near);
    rough = clamp(rough+(cloud-.5)*.22+(grit-.5)*.12*near,.08,.95);
    n = normalize(n+bend*.05);
    return;
  }
  float patch_ = hash(vec3(floor(vec2(m.x/.66,around/.47)),4.));
  base *= 1.+(streak-.5)*.075+(cloud-.5)*.08+(patch_-.5)*.045+(grit-.5)*.07*near;
  rough = clamp(rough+(cloud-.5)*.18+(streak-.5)*.10+(patch_-.5)*.06,.12,.95);
  n = normalize(n+bend*.022+(vec3(grit,streak,cloud)-.5)*.012*near);
}`;
const fragment = `
precision highp float;
varying vec3 N;
varying vec4 paint;
varying vec3 skin;
uniform float glass,worn;
float hash(vec3 p){ p=fract(p*vec3(.1031,.1030,.0973)); p+=dot(p,p.yxz+33.33); return fract((p.x+p.y)*p.z); }
float noise(vec2 p){
  vec2 i=floor(p),f=fract(p);
  f*=f*(3.-2.*f);
  return mix(mix(hash(vec3(i,1.)),hash(vec3(i+vec2(1.,0.),1.)),f.x),mix(hash(vec3(i+vec2(0.,1.),1.)),hash(vec3(i+1.,1.)),f.x),f.y);
}
${WEAR}
const vec3 l=normalize(vec3(.55,.88,-.46));
// What a shiny surface sees of the studio: a pale ceiling over a dark floor, the key light and a tall strip light.
vec3 studio(vec3 r,float rough){
  vec3 up=mix(vec3(.60,.64,.68),vec3(.17,.25,.36),smoothstep(0.,1.,r.y));
  vec3 down=mix(vec3(.21,.20,.19),vec3(.05,.055,.06),smoothstep(0.,.9,-r.y));
  float soft=.04+.75*rough;
  vec3 c=mix(down,up,smoothstep(-soft,soft,r.y));
  c+=vec3(2.5,2.35,2.1)*smoothstep(.93-.45*rough,.985,dot(r,l))*(1.-.7*rough);
  c+=vec3(.75,.85,1.)*(1.-smoothstep(.12,.30+.3*rough,abs(r.x+.72)))*smoothstep(-.35,.1,r.y)*(1.-smoothstep(.6,1.,r.y));
  return c;
}
void main(){
  vec3 n=normalize(N),base=paint.rgb;
  float rough=fract(paint.a);
  if(worn>0.) wear(skin*4.8,.6,paint.a>=2.,base,rough,n); // about the metres of every fighter
  float diffuse=max(0.,dot(n,l));
  float rim=pow(1.-abs(n.z),3.);
  float gloss=pow(max(0.,dot(n,normalize(l+vec3(0.,0.,-1.)))),mix(64.,10.,rough));
  float fill=max(0.,dot(n,normalize(vec3(-.78,.42,-.24))));
  vec3 light=vec3(.28,.32,.38)+.26*fill+vec3(1.04,.95,.84)*diffuse;
  vec3 c=base*light+vec3(.23*gloss+.06*rim);
  if(paint.a>=1.){
    vec3 seen=studio(reflect(vec3(0.,0.,1.),n),rough);
    float edge=pow(1.-abs(n.z),5.);
    if(paint.a>=2.) c=mix(base,vec3(1.),edge*.6)*(seen*1.15+.12*light);
    else c+=seen*(.075+.55*edge);
  }
  gl_FragColor=vec4(pow(c,vec3(1./2.2)),1.);
  if(glass>0.){
    // A tinted pane: more of a mirror the flatter one looks along it.
    float edge=pow(1.-abs(n.z),3.);
    vec3 seen=studio(reflect(vec3(0.,0.,1.),n),.05)*(.06+.5*edge)+vec3(.5*gloss);
    float a=clamp(.30+.5*edge+.4*gloss,0.,1.);
    gl_FragColor=vec4(pow(paint.rgb*light+seen/a,vec3(1./2.2))*a,a);
  }
}`;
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
    pbrMetallicRoughness: { baseColorFactor?: number[]; metallicFactor?: number; roughnessFactor?: number };
    extensions?: { KHR_materials_clearcoat?: object };
  }[];
}
type MeshArray = Uint16Array | Uint32Array | Float32Array;
export function decode(buffer: ArrayBuffer): MeshPart[] {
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
      name = rotor ? node.name : (hinge ?? /^(Gear|Stowed|Glass)_/.exec(node.name)?.[1] ?? "Body");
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
      const { pbrMetallicRoughness: mat, extensions } = data.materials[prim.material];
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
          Math.min(mat.roughnessFactor ?? 0.5, 0.99) + shiny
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

function renderer(canvas: SourceCanvas) {
  // Checked just below; `!` keeps that for the hoisted helpers, which lose the narrowing.
  const gl = canvas.getContext("webgl", { alpha: true, antialias: true })!;
  if (!gl) throw Error("Aircraft previews need WebGL.");
  const program = gl.createProgram();
  for (const [kind, source] of [
    [gl.VERTEX_SHADER, vertex],
    [gl.FRAGMENT_SHADER, fragment],
  ] as const) {
    const shader = gl.createShader(kind)!; // null only when the context is lost
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader)!);
    gl.attachShader(program, shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program)!);
  gl.useProgram(program);
  gl.enable(gl.DEPTH_TEST);
  // Every browser with WebGL has had this since 2014.
  if (!gl.getExtension("OES_element_index_uint")) throw Error("Aircraft previews need 32-bit indices.");
  const uniforms = Object.fromEntries(
    ["basis", "offset", "pivot", "axis", "turn", "iris", "scale", "perspective", "glass", "worn"].map((s) => [
      s,
      gl.getUniformLocation(program, s),
    ])
  );
  const attributes = ["position", "normal", "finish"].map((s) => gl.getAttribLocation(program, s));
  const load = (target: GLenum, data: BufferSource) => {
    const storage = gl.createBuffer();
    gl.bindBuffer(target, storage);
    gl.bufferData(target, data, gl.STATIC_DRAW);
    return storage;
  };
  const batches = new Map<
    string,
    {
      points: Float32Array;
      meshes: (Omit<MeshPart, "vertices" | "indices"> & { vertex: WebGLBuffer; index: WebGLBuffer; count: number; type: GLenum })[];
      frame?: PreviewFit & { yaw: number; pitch: number; aspect: number };
    }
  >();
  function upload(name: string, buffer: ArrayBuffer) {
    const parts = decode(buffer);
    batches.set(name, {
      points: previewPoints(parts),
      meshes: parts.map(({ vertices, indices, ...part }) => ({
        ...part,
        vertex: load(gl.ARRAY_BUFFER, vertices),
        index: load(gl.ELEMENT_ARRAY_BUFFER, indices),
        count: indices.length,
        type: indices instanceof Uint32Array ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT,
      })),
    });
  }
  function frame(id: string, basis: Basis, yaw: number, pitch: number, aspect: number) {
    const batch = batches.get(id);
    if (!batch) return null;
    const last = batch.frame;
    if (!last || last.yaw !== yaw || last.pitch !== pitch || last.aspect !== aspect) {
      batch.frame = { yaw, pitch, aspect, ...previewFrame(batch.points, basis, aspect) };
    }
    return batch.frame;
  }
  function draw(
    ctx: Context2D,
    name: string,
    transform: Basis,
    offset: number[],
    zoom: number,
    t: number,
    airborne: boolean,
    w: number,
    h: number,
    perspective: boolean,
    pose?: (part: string) => number
  ) {
    if (!batches.has(name) || gl.isContextLost()) return false;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    gl.viewport(0, 0, w, h);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniformMatrix3fv(uniforms.basis, false, [
      ...transform(1, 0, 0),
      ...transform(0, 1, 0),
      ...transform(0, 0, 1),
    ]);
    gl.uniform3fv(uniforms.offset, offset);
    gl.uniform1f(uniforms.perspective, perspective ? 1 : 0);
    gl.uniform2f(uniforms.scale, zoom, (zoom * w) / h);
    gl.uniform1f(uniforms.worn, batches.get(name)!.meshes.some((part) => part.name.startsWith("Hinge_")) ? 1 : 0);
    for (const part of batches.get(name)!.meshes) {
      if (part.name === (airborne ? "Gear" : "Stowed")) continue;
      const pane = part.name === "Glass";
      gl.uniform1f(uniforms.glass, pane ? 1 : 0);
      gl[pane ? "enable" : "disable"](gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.depthMask(!pane);
      gl.bindBuffer(gl.ARRAY_BUFFER, part.vertex);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, part.index);
      attributes.forEach((loc, i) => {
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, i === 2 ? 4 : 3, gl.FLOAT, false, 40, i * 12);
      });
      const spin = part.name.startsWith("Rotor_");
      const nozzle = part.reach > 0;
      const posed = (part.name.startsWith("Hinge_") && pose?.(part.name)) || 0;
      const a = spin ? t * 11.3 * (part.name.includes("CCW") ? -1 : 1) : nozzle ? 0 : posed;
      gl.uniform3fv(uniforms.pivot, part.pivot);
      gl.uniform3fv(uniforms.axis, part.axis);
      gl.uniform2f(uniforms.turn, Math.cos(a), Math.sin(a));
      gl.uniform2f(uniforms.iris, part.reach, nozzle ? posed : 0);
      gl.drawElements(gl.TRIANGLES, part.count, part.type, 0);
    }
    gl.depthMask(true); // clearing the picture needs it
    ctx.drawImage(canvas, 0, 0);
    return true;
  }
  const hasRotors = (id: string) => !!batches.get(id)?.meshes.some((part) => part.name.startsWith("Rotor_"));
  return { upload, draw, frame, hasRotors };
}
let gpu: ReturnType<typeof renderer> | null | undefined, previewCanvas: SourceCanvas | undefined;
const requests = new Map<string, "loading" | "ready">();
export const modelLoading = (id: string) => requests.get(id) === "loading";
export async function loadModels(onchange: (id: string) => void, ids = Object.keys(models)): Promise<void> {
  if (!previewCanvas) {
    const canvas = document.createElement("canvas");
    gpu = renderer(canvas);
    previewCanvas = canvas;
    canvas.addEventListener("webglcontextlost", (event) => {
      event.preventDefault();
      gpu = null;
    });
    canvas.addEventListener("webglcontextrestored", () => {
      // Buffers belonged to the lost context. Reload finished requests from the
      // browser cache. In-flight requests can upload into the new context.
      gpu = renderer(canvas);
      const ready = [...requests.keys()].filter((id) => !modelLoading(id));
      for (const id of ready) requests.delete(id);
      loadModels(onchange, ready).catch((error) => console.warn(error.message));
    });
  }
  await Promise.all(
    ids.map(async (id) => {
      if (requests.has(id)) return;
      requests.set(id, "loading");
      try {
        const r = await fetch("assets/aircraft/" + id + ".glb");
        if (!r.ok) throw Error("Unavailable aircraft model " + id);
        const buffer = await r.arrayBuffer();
        gpu?.upload(id, buffer);
        requests.set(id, "ready");
      } catch (error) {
        requests.delete(id); // Retry a missing model the next time it is needed.
        throw error;
      } finally {
        onchange(id);
      }
    })
  );
}
// Bound each spinning part by its full sweep. The camera stays still as the
// blades turn, even when a long blade would otherwise extend beyond the frame.
export function previewPoints(parts: { name: string; pivot: number[]; vertices: ArrayLike<number> }[]) {
  const points: number[] = [];
  for (const { name, pivot, vertices } of parts) {
    if (!name.startsWith("Rotor_")) {
      for (let i = 0; i < vertices.length; i += 10) points.push(vertices[i] + pivot[0], vertices[i + 1] + pivot[1], vertices[i + 2] + pivot[2]);
      continue;
    }
    const axis = ({ X: 0, Y: 2, Z: 1 } as Record<string, number>)[name.split("_")[1]]; // Blender Z-up to glTF Y-up
    const u = (axis + 1) % 3,
      v = (axis + 2) % 3;
    let radius = 0,
      half = 0;
    for (let i = 0; i < vertices.length; i += 10) {
      radius = Math.max(radius, Math.hypot(vertices[i + u], vertices[i + v]));
      half = Math.max(half, Math.abs(vertices[i + axis]));
    }
    const sides = 48;
    radius /= Math.cos(Math.PI / sides);
    for (const h of [-half, half]) {
      const p = [...pivot];
      p[axis] += h;
      for (let i = 0; i < sides; i++) {
        const a = (2 * Math.PI * i) / sides;
        p[u] = pivot[u] + radius * Math.cos(a);
        p[v] = pivot[v] + radius * Math.sin(a);
        points.push(...p);
      }
    }
  }
  return new Float32Array(points);
}
export function previewFrame(vertices: ArrayLike<number>, basis: Basis, aspect: number): PreviewFit {
  const axes = [basis(1, 0, 0), basis(0, 1, 0), basis(0, 0, 1)];
  let left = Infinity,
    right = -Infinity,
    bottom = Infinity,
    top = -Infinity;
  for (let i = 0; i < vertices.length; i += 3) {
    const x = vertices[i],
      y = vertices[i + 1],
      z = vertices[i + 2];
    const u = axes[0][0] * x + axes[1][0] * y + axes[2][0] * z;
    const v = axes[0][1] * x + axes[1][1] * y + axes[2][1] * z;
    left = Math.min(left, u);
    right = Math.max(right, u);
    bottom = Math.min(bottom, v);
    top = Math.max(top, v);
  }
  return {
    offset: [-(left + right) / 2, -(bottom + top) / 2, 0],
    scale: 1.72 / Math.max(right - left, aspect * (top - bottom)),
  };
}

export function hasRotors(id: string) {
  return gpu?.hasRotors(id) ?? false;
}

export const studioAngles: [yaw: number, pitch: number] = [2.51, 0.55];

export function previewBasis(yaw: number, pitch: number): Basis {
  const sn = Math.sin(yaw),
    cs = Math.cos(yaw),
    sp = Math.sin(pitch),
    cp = Math.cos(pitch);
  return (x, y, z) => [cs * z - sn * x, (x * cs + z * sn) * sp + y * cp, (x * cs + z * sn) * cp - y * sp];
}
/** `pose` says how each hinged part stands (beam-surfaces.ts). */
export function previewModel(canvas: Canvas, id: string, yaw = studioAngles[0], pitch = studioAngles[1], t = 0, pose?: (part: string) => number) {
  const basis = previewBasis(yaw, pitch);
  const ctx = canvas.getContext("2d")!,
    { width: w, height: h } = canvas;
  ctx.clearRect(0, 0, w, h);
  const fit = gpu?.frame(id, basis, yaw, pitch, w / h);
  return !!fit && gpu!.draw(ctx, id, basis, fit.offset, fit.scale, t, false, w, h, false, pose);
}
/** Rotate body axes (forward, up, right) by the attitude quaternion [w, x, y, z] into north, east, down. */
export function pose([q, r, s, f]: number[], x: number, up: number, y: number): Vec3 {
  const z = -up;
  return [
    (1 - 2 * (s * s + f * f)) * x + 2 * (r * s - q * f) * y + 2 * (r * f + q * s) * z,
    2 * (r * s + q * f) * x + (1 - 2 * (r * r + f * f)) * y + 2 * (s * f - q * r) * z,
    -2 * (r * f - q * s) * x - 2 * (s * f + q * r) * y - (1 - 2 * (r * r + s * s)) * z,
  ];
}
export function flightModel(
  ctx: Context2D,
  a: PosedAgent,
  t: number,
  eye: number[],
  sn: number,
  cs: number,
  sp: number,
  cp: number,
  airborne: boolean
) {
  const view = ([n, e, u]: number[]): Vec3 => {
    const forward = n * cs + e * sn;
    return [e * cs - n * sn, forward * sp + u * cp, forward * cp - u * sp];
  };
  const basis = (...axis: Vec3) => view(pose(a.attitude, ...axis));
  return gpu?.draw(
    ctx,
    a.model,
    basis,
    view(a.p.map((v, i) => v - eye[i])),
    1.28,
    a.outcome === "flying" ? t : 0,
    airborne,
    ctx.canvas.width,
    ctx.canvas.height,
    true
  );
}

let symbol: SourceCanvas | undefined;
export function mapModel(
  ctx: Context2D,
  a: PosedAgent,
  x: number,
  y: number,
  t: number,
  scene: { sb: number; cb: number; sp: number; cp: number },
  selected: boolean,
  airborne: boolean
) {
  if (!gpu) return false;
  if (!symbol) symbol = document.createElement("canvas");
  const size = selected ? 60 : 43;
  symbol.width = symbol.height = 104;
  const basis = (...axis: Vec3): Vec3 => {
    const [n, e, z] = pose(a.attitude, ...axis);
    const front = e * scene.sb + n * scene.cb;
    return [e * scene.cb - n * scene.sb, front * scene.cp + z * scene.sp, front * scene.sp - z * scene.cp];
  };
  const c = symbol.getContext("2d")!;
  if (
    !gpu.draw(
      c,
      a.model,
      basis,
      [0, 0, 0],
      1.85 / spans[a.model],
      a.outcome === "flying" ? t : 0,
      airborne,
      104,
      104,
      false
    )
  )
    return false;
  ctx.save();
  ctx.shadowColor = "#080b0c";
  ctx.shadowOffsetY = 2;
  ctx.shadowBlur = 4;
  ctx.drawImage(symbol, x - size / 2, y - size / 2, size, size);
  ctx.restore();
  return true;
}
