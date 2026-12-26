// Local east / north / up metres. Land cover cells are 10 m wide.
// The surface is a vertex grid. Contacts must interpolate the triangles actually drawn.
import { SECTIONS, SIZE, cityMesh, footprints, unpack } from "./beam-model.ts";
import type { City, Footprint } from "./beam-model.ts";
import type { Strike } from "./pilot-strike.ts";
import { BUMP, flare, touchdown } from "./touchdown.ts";

export const WIDTH = 40000,
  HALF = WIDTH / 2,
  CELLS = 1280,
  STEP = WIDTH / CELLS,
  /** Land cover cells per side. */
  COVER = WIDTH / 10;
/** Buildings, streets and trees come in blocks of this many metres. */
export const BLOCK = 1000;
/** The map comes in this many tiles along each side, numbered row by row from the north-west. Until a tile is here, the overview
 *  stands in for it: the height of every eighth point and a small photo. KestrelBeam's cities load the same way. */
export const TILES = 20;
export const TILE = WIDTH / TILES;
const COARSE = 8;
/** Metres round the start whose tiles the first picture waits for. The others follow as the camera needs them. */
const FIRST = 500;
/** A tile's row and column, as its files are called. */
export const tileName = (tile: number) => [Math.floor(tile / TILES), tile % TILES].map((v) => String(v).padStart(2, "0")).join("");
/** The tiles that reach within `reach` metres of a point, east and north. */
export function tilesAt(x: number, y: number, reach: number) {
  const cells = (v: number) => [v - reach, v + reach].map((edge) => clamp(Math.floor((edge + HALF) / TILE), 0, TILES - 1));
  const [[west, east], [north, south]] = [cells(x), cells(-y)];
  const tiles: number[] = [];
  for (let row = north; row <= south; row++) for (let col = west; col <= east; col++) tiles.push(row * TILES + col);
  return tiles;
}
export const DT = 1 / 120,
  DEG = Math.PI / 180;
export const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
// Settlements, districts, parks, waters and hills from Overture Maps (OpenStreetMap, ODbL), in metres from
// the map centre. tools/build_flight_map.py prints the settlements and the flat roof nearest to each.
export type PlaceKind = "city" | "town" | "village" | "district" | "park" | "water" | "hill";
/** A named place, in local metres. */
export interface Place {
  id: number;
  name: string;
  uk: string;
  kind: PlaceKind;
  x: number;
  y: number;
}
/** A launch point: a named place, a field, a town rooftop or a map pin. */
export interface Site {
  name: string;
  x: number;
  y: number;
  /** Heading in degrees. */
  yaw: number;
  id?: number;
  uk?: string;
  rooftop?: boolean;
  radius?: number;
}
export type Town = Place & { yaw: number; rooftop: boolean };
type Row = [name: string, uk: string, kind: PlaceKind, x: number, y: number, roofX?: number, roofY?: number];
const gazetteer: Row[] = [
  ["Kramatorsk", "Краматорськ", "city", -13000, 12000, -13063.9, 11983.7],
  ["Bakhmut", "Бахмут", "town", 17493, -5105, 17579.5, -5055.9],
  ["Bilenke", "Біленьке", "town", -10505, 14210, -10481.9, 14073.5],
  ["Chasiv Yar", "Часів Яр", "town", 5340, -5158, 5473.2, -5069.4],
  ["Druzhkivka", "Дружківка", "town", -17626, -1151, -17695.8, -1184.6],
  ["Kostiantynivka", "Костянтинівка", "town", -5449, -10820, -5376.8, -10837.0],
  ["Krasna Hora", "Красна Гора", "town", 18595, 3027, 18533.4, 2983.6],
  ["Krasnotorka", "Красноторка", "town", -17785, 5529, -17990, 5608.9],
  ["Kurdiumivka", "Курдюмівка", "town", 13975, -18523, 13941.4, -18567.9],
  ["Malotaranivka", "Малотаранівка", "town", -18367, 4167, -18182.6, 4013.6],
  ["Oleksiievo-Druzhkivka", "Олексієво-Дружківка", "town", -11850, -5850, -11640.2, -6115.0],
  ["Sofiivka", "Софіївка", "town", -18203, 12343, -18152.3, 12443.4],
  ["Yasna Poliana", "Ясна Поляна", "town", -17166, 12636, -17356.1, 12363.1],
  ["Yasnohirka", "Ясногірка", "town", -15176, 16460, -15035.9, 16540.8],
  ["Andriivka", "Андріївка", "village", 14769, -14856],
  ["Ashurkove", "Ашуркове", "village", -9446, 2868],
  ["Berestok", "Бересток", "village", -5381, -17104, -5363.4, -17181.1],
  ["Berkhivka", "Берхівка", "village", 14609, 910],
  ["Bila Hora", "Біла Гора", "village", 6526, -16382, 6575.2, -16341.9],
  ["Bilokuzmynivka", "Білокузьминівка", "village", -6399, 2418, -6384.5, 2415.2],
  ["Blahodatne", "Благодатне", "village", 18681, 6715, 18488.5, 6386.8],
  ["Bohdanivka", "Богданівка", "village", 9704, -1989, 9287.5, -2471.6],
  ["Chervone", "Червоне", "village", 1500, -7781, 1158.6, -7745.5],
  ["Dovha Balka", "Довга Балка", "village", -11884, -15426, -11871.2, -15374.3],
  ["Druzhkivske", "Дружківське", "village", -12891, -39, -12889.2, -169.8],
  ["Dyliivka", "Диліївка", "village", 8493, -19014, 8440.7, -18974.7],
  ["Fedorivka Druha", "Федорівка Друга", "village", 6945, 14055, 6747.5, 13756.1],
  ["Hryhorivka", "Григорівка", "village", 6630, 566],
  ["Illinivka", "Іллінівка", "village", -7435, -15305, -7402.3, -15325.9],
  ["Ivanhrad", "Іванград", "village", 19232, -8467, 18823.6, -8726.4],
  ["Ivanivske", "Іванівське", "village", 11756, -6637, 11835.2, -6698.1],
  ["Ivanopillia", "Іванопілля", "village", -243, -17725, -261.9, -17754.2],
  ["Izhevka", "Іжевка", "village", -6930, -5080],
  ["Kalynivka", "Калинівка", "village", 6973, -2683, 7009.8, -2606.0],
  ["Khromove", "Хромове", "village", 13321, -3977, 13549.4, -3941.5],
  ["Kindrativka", "Кіндратівка", "village", -13962, -4469, -13965.4, -4519.3],
  ["Klishchiivka", "Кліщіївка", "village", 14169, -11899, 14139.2, -11871.6],
  ["Kurtivka", "Куртівка", "village", -10231, -2269, -10098.6, -2370.1],
  ["Maiske", "Майське", "village", 936, -968, 1248.1, -1172.7],
  ["Malynivka", "Малинівка", "village", 1246, 11548, 1126.8, 11557.1],
  ["Markove", "Маркове", "village", 1744, 2330, 1649.4, 2238.1],
  ["Minkivka", "Міньківка", "village", 6568, 7361, 6614.1, 7367.6],
  ["Molocharka", "Молочарка", "village", -4030, -8112, -4086.0, -8095.4],
  ["Mykolaipillia", "Миколайпілля", "village", -15426, -11543, -15429.9, -11573.1],
  ["Mykolaivka", "Миколаївка", "village", 2252, -6196, 2003.5, -6216.0],
  ["Novodmytrivka", "Новодмитрівка", "village", -2810, -9152, -2859.4, -9056.4],
  ["Novomarkove", "Новомаркове", "village", 4642, 4117, 4253.5, 4203.9],
  ["Nykonorivka", "Никонорівка", "village", -1213, 15166, -1202.9, 15285.5],
  ["Nykyforivka", "Никифорівка", "village", 10060, 15231, 10074.0, 15225.5],
  ["Odradivka", "Одрадівка", "village", 18799, -14867, 18652.1, -14423.0],
  ["Oleksandro-Shultyne", "Олександро-Шультине", "village", 4410, -16301, 4449.8, -16288.2],
  ["Opytne", "Опитне", "village", 18816, -9311, 18744.0, -9260.6],
  ["Orikhovo-Vasylivka", "Оріхово-Василівка", "village", 9326, 4668, 9298.4, 4960.8],
  ["Orikhuvatka", "Оріхуватка", "village", 1220, 19335],
  ["Osykove", "Осикове", "village", -10587, -7321, -10462.2, -7524.4],
  ["Paraskoviivka", "Парасковіївка", "village", 17359, 2828, 17334.6, 2728.1],
  ["Pershomarivka", "Першомар’ївка", "village", -4402, 11397],
  ["Podilske", "Подільське", "village", 265, -6679],
  ["Predtechyne", "Предтечине", "village", 3756, -12235, 3738.1, -12172.1],
  ["Pryvillia", "Привілля", "village", 7890, 10109, 7869.2, 9772.0],
  ["Rozkishne", "Розкішне", "village", -12930, -14720, -12797.7, -14621.7],
  ["Semenivka", "Семенівка", "village", -8388, 4025, -9017.6, 4059.7],
  ["Stepanivka", "Степанівка", "village", -11275, -18223, -11350.4, -18216.8],
  ["Stinky", "Стінки", "village", -1998, -5997, -1736.9, -6199.0],
  ["Stupochky", "Ступочки", "village", 4487, -10788, 4811.6, -10794.4],
  ["Tykhonivka", "Тихонівка", "village", 1648, 9422, 1594.8, 9480.7],
  ["Vasiukivka", "Васюківка", "village", 17242, 11687, 16752.8, 11736.1],
  ["Vasiutynske", "Васютинське", "village", -2255, 9047, -2362.2, 8916.3],
  ["Vasylivska Pustosh", "Василівська Пустош", "village", -4538, 14281, -4370.7, 14049.4],
  ["Viroliubivka", "Віролюбівка", "village", -3700, -2177, -3732.2, -2602.0],
  ["Yahidne", "Ягідне", "village", 16108, -503, 16112.3, -532.2],
  ["Zelenopillia", "Зеленопілля", "village", 14447, -18164, 14568.3, -18031.2],
  ["Damanskyi", "Даманський", "district", -11999, 10120, -11966.6, 10073.5],
  ["Ivanivka", "Іванівка", "district", -17648, 8117, -17481, 8214.5],
  ["Lazurnyi", "Лазурний", "district", -10715, 13093, -10713.3, 13043.5],
  ["Novyi Svit", "Новий Світ", "district", -13538, 9691, -13349.5, 9615.6],
  ["Old Town", "Старе місто", "district", -17140, 11075, -17104.6, 11131.8],
  ["Partyzanskyi", "Партизанський", "district", -15530, 8952, -15518.2, 9140],
  ["Sotsmistechko", "Соцмістечко", "district", -12189, 11701, -12204.5, 11741.5],
  ["Stankobud", "Станкобуд", "district", -12481, 14692, -12479.3, 14719.9],
  ["Stara Petrivka", "Стара Петрівка", "district", -14856, 10266, -14762.1, 10161.3],
  ["Bernatskyi Garden", "Сад Бернацького", "park", -15458, 9695],
  ["Family Park", "Парк культури і відпочинку", "park", -12870, 13058],
  ["Jubilee Park", "Ювілейний парк", "park", -12987, 10799],
  ["Myru Square", "Площа Миру", "park", -12966, 11985],
  ["Abazivka Reservoir", "Абазівка", "water", -11447, 6190],
  ["Berkhivka Reservoir", "Берхівське водосховище", "water", 13596, 273],
  ["Kazennyi Torets", "Казенний Торець", "water", -15175, 12575],
  ["Pustosh Pond", "Ставок Пустош", "water", -4024, 15288],
  ["Trykutne Lake", "Трикутне озеро", "water", -16697, 17317],
  ["Dragon’s Ridge", "Хребет дракона", "hill", -9294, 15670],
  ["Lypova Valley", "Липова балка", "hill", -7789, 9389],
  ["Morozova Hill", "Морозова гора", "hill", -7684, 14519],
  ["Zmiina Hill", "Зміїна гора", "hill", -4658, 12172],
];
export const places: Place[] = gazetteer.map(([name, uk, kind, x, y], i) => ({ id: i + 1, name, uk, kind, x, y }));
const origin = { ...places.find((p) => p.name === "Sotsmistechko")!, rooftop: false };
export const pad = { name: "Lazurnyi Field", x: -10346, y: 12600, radius: 12, yaw: 0 };
export const course = Math.atan2(pad.x - origin.x, pad.y - origin.y);
export const courseLength = Math.hypot(pad.x - origin.x, pad.y - origin.y);
export const starts: Site[] = [
  { name: origin.name + " streets", x: origin.x, y: origin.y, yaw: course / DEG },
  { name: "Farm fields", x: -6000, y: 6500, yaw: 60 },
  { name: "Chalk hills", x: -10000, y: 15300, yaw: 20 },
  { name: "Reservoir shore", x: -10945, y: 6015, yaw: 289 },
  { name: "Lake meadow", x: -16605, y: 17585, yaw: 199 },
  pad,
];
export interface ModeLimits {
  /** m/s */
  speed: number;
  climb: number;
  descent: number;
  /** Degrees. */
  tilt: number;
  /** Degrees per second. */
  yaw: number;
}
export type FlightMode = "normal" | "sport" | "fpv";
/** An airframe: limits per flight mode, camera, and sound. */
export interface Drone {
  id: number;
  name: string;
  callsign?: string;
  camera: string;
  lens: number;
  angle: number;
  pitch: number;
  bank: number;
  tone: number;
  zoom: number;
  thermal?: boolean;
  turbine?: boolean;
  altitude?: number;
  /** Metres from wingtip to wingtip, of those that land on wheels or a belly and not straight down. */
  span?: number;
  drag?: number;
  /** Forward and back move a throttle that stays where it is put, so a long flight needs no held key. */
  throttle?: boolean;
  spool?: number;
  normal: ModeLimits;
  sport: ModeLimits;
  fpv: Pick<ModeLimits, "tilt" | "yaw">;
}
export const drones = {
  scout: {
    id: 0,
    name: "Scout",
    camera: "Horizon",
    lens: 1,
    angle: -9,
    pitch: 0.18,
    bank: 0.53,
    tone: 217,
    zoom: 4,
    normal: { speed: 15, climb: 5, descent: 3, tilt: 29, yaw: 70 },
    sport: { speed: 30, climb: 9, descent: 6, tilt: 48, yaw: 85 },
    fpv: { tilt: 45, yaw: 85 },
  },
  swift: {
    id: 1,
    name: "Swift FPV",
    camera: "Wide",
    lens: 0.76,
    angle: 0,
    pitch: 0.57,
    bank: 1,
    tone: 650,
    zoom: 2,
    normal: { speed: 18, climb: 6, descent: 3, tilt: 36, yaw: 95 },
    sport: { speed: 34, climb: 11, descent: 7, tilt: 55, yaw: 130 },
    fpv: { tilt: 55, yaw: 145 },
  },
  atlas: {
    id: 2,
    name: "Atlas",
    camera: "Survey",
    lens: 1.38,
    angle: -16,
    pitch: 0.035,
    bank: 0.055,
    tone: 133,
    zoom: 8,
    normal: { speed: 10, climb: 4, descent: 2.5, tilt: 20, yaw: 45 },
    sport: { speed: 20, climb: 6, descent: 4, tilt: 34, yaw: 60 },
    fpv: { tilt: 32, yaw: 60 },
  },
  // Published limits: Mavic 3T 15 / 21 m/s with a 7x tele and 56x hybrid zoom; 15-17 inch
  // fiber FPVs cruise about 85 km/h, 110 km/h flat out; MQ-9 loiters near 100 kt and cruises
  // near 170 kt. Tone is the hover blade-pass frequency (blades x rpm / 60), estimated.
  mavic: {
    id: 3,
    name: "Mavic 3T",
    camera: "Wide / 56x zoom / thermal",
    lens: 1.12,
    angle: -20,
    pitch: 0,
    bank: 0,
    tone: 183,
    zoom: 56,
    thermal: true,
    normal: { speed: 15, climb: 6, descent: 6, tilt: 30, yaw: 90 },
    sport: { speed: 21, climb: 8, descent: 6, tilt: 35, yaw: 200 },
    fpv: { tilt: 35, yaw: 200 },
  },
  kolibri: {
    id: 4,
    name: "Kolibri 15 fiber FPV",
    callsign: "KOLIBRI_15_OPTO",
    camera: "Analog",
    lens: 0.72,
    angle: 0,
    pitch: 0.6,
    bank: 1,
    tone: 225,
    zoom: 2,
    spool: 20000,
    normal: { speed: 24, climb: 7, descent: 5, tilt: 42, yaw: 110 },
    sport: { speed: 30, climb: 10, descent: 7, tilt: 55, yaw: 150 },
    fpv: { tilt: 55, yaw: 150 },
  },
  reaper: {
    id: 5,
    name: "MQ-9 Reaper",
    camera: "MTS-B EO/IR",
    lens: 3,
    angle: -35,
    pitch: 0,
    bank: 0,
    tone: 100,
    zoom: 160,
    thermal: true,
    turbine: true,
    // A fixed-wing loiter at a safe height. The quad model stands in for the airframe,
    // with far less drag. shortcut: it can still hover; add a stall speed if that matters.
    altitude: 1500,
    span: 20,
    drag: 0.05,
    normal: { speed: 51, climb: 15, descent: 10, tilt: 30, yaw: 6 },
    sport: { speed: 87, climb: 20, descent: 15, tilt: 30, yaw: 8 },
    fpv: { tilt: 30, yaw: 8 },
  },
  shark: {
    id: 6,
    name: "SHARK",
    camera: "Operator feed",
    lens: 1.9,
    angle: -64,
    pitch: 0,
    bank: 0,
    tone: 148,
    zoom: 30,
    altitude: 400,
    span: 3.4,
    drag: 0.3,
    normal: { speed: 21, climb: 5, descent: 4, tilt: 30, yaw: 14 },
    sport: { speed: 36, climb: 7, descent: 6, tilt: 35, yaw: 18 },
    fpv: { tilt: 35, yaw: 18 },
  },
  hornet: {
    id: 7,
    name: "Wild Hornets FPV",
    camera: "Analog pilot HUD",
    lens: 0.8,
    angle: -4,
    pitch: 0.62,
    bank: 1,
    tone: 380,
    zoom: 2,
    normal: { speed: 22, climb: 7, descent: 4, tilt: 40, yaw: 110 },
    sport: { speed: 33, climb: 11, descent: 7, tilt: 54, yaw: 145 },
    fpv: { tilt: 56, yaw: 155 },
  },
  // Shield AI's figures and secondary sources: 54 kn cruise, 81 kn flat out, over 12 h of fuel. It does hover, on its tail.
  // The gimbal's field of view, the climb rate and the turn rates are estimates.
  vbat: {
    id: 8,
    name: "V-BAT",
    camera: "EO/IR gimbal",
    lens: 1.6,
    angle: -22,
    pitch: 0,
    bank: 0,
    tone: 172,
    zoom: 60,
    thermal: true,
    altitude: 900,
    span: 3,
    drag: 0.12,
    throttle: true,
    normal: { speed: 28, climb: 5, descent: 5, tilt: 30, yaw: 12 },
    sport: { speed: 41.7, climb: 7, descent: 7, tilt: 32, yaw: 12 },
    fpv: { tilt: 30, yaw: 12 },
  },
} satisfies Record<string, Drone>;
export type DroneName = keyof typeof drones;

// Local metres to an MGRS reference. The map centre is UTM 37U 408920 E, 5387400 N.
export function mgrs(x: number, y: number) {
  const e = 408920 + x,
    n = 5387400 + y;
  const digits = (v: number) => String(Math.floor(v % 100000)).padStart(5, "0");
  return (
    "37U " +
    "ABCDEFGH"[Math.floor(e / 100000) - 1] +
    "ABCDEFGHJKLMNPQRSTUV"[Math.floor(n / 100000) % 20] +
    " " +
    digits(e) +
    " " +
    digits(n)
  );
}

// Roof practice starts stand on the flat roof nearest to the settlement. The other places start over open ground.
export const towns: Town[] = places.flatMap((place, i) => {
  const [, , , , , x, y] = gazetteer[i];
  return x === undefined || y === undefined ? [] : [{ ...place, x, y, yaw: 30, rooftop: true }];
});
const open: Site[] = places.filter((p) => !towns.some((t) => t.id === p.id)).map(({ id, name, uk, x, y }) => ({ id, name, uk, x, y, yaw: 0 }));
export const sites: Site[] = [...starts, ...open, ...towns];
/** What guidance needs of a flight. The tests pass bare positions. */
export interface GuidanceInput {
  x: number;
  y: number;
  yaw: number;
  aboveRoof?: boolean;
  grounded?: boolean;
}
export function guidance(f: GuidanceInput) {
  const dx = pad.x - f.x,
    dy = pad.y - f.y;
  const range = Math.hypot(dx, dy);
  const angle = Math.atan2(dx, dy) - f.yaw;
  return {
    range,
    turn: Math.atan2(Math.sin(angle), Math.cos(angle)),
    over: range <= pad.radius,
    complete: range <= pad.radius && !f.aboveRoof && !!f.grounded,
  };
}

/** Phones and tablets have less memory and slower graphics: they get a smaller photo, fewer pixels and thinner grass. */
export const touch = () => matchMedia("(pointer: coarse)").matches;

async function data(name: string) {
  const response = await fetch("assets/plains/" + name + ".bin");
  if (!response.ok) throw Error("Could not load " + name + " data.");
  return new Response(response.body!.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
}

/** The sharp photo of one tile. */
export const photoFile = (tile: number) => `assets/plains/photo-${tileName(tile)}.webp`;
async function picture(url: string) {
  const image = new Image();
  image.src = url;
  await image.decode();
  return image;
}

export function seed(i: number, j: number) {
  let a = Math.imul(i, 1597334677) ^ Math.imul(j, 3812015801);
  a = Math.imul(a ^ (a >>> 16), 0x7feb352d);
  a = Math.imul(a ^ (a >>> 15), 0x846ca68b);
  return (a ^ (a >>> 16)) >>> 0;
}

/** A tree or shrub in one 10 m cell. */
export interface Tree {
  x: number;
  y: number;
  z: number;
  r: number;
  height: number;
}
/** A building, a fence or a bridge deck, in local metres. */
export interface Solid extends Footprint {
  box: [west: number, south: number, east: number, north: number];
  /** Metres across its first four corners: the ridge of a hipped roof stands over the middle. */
  across: number;
  fence: boolean;
}
/** One square kilometre of the map. */
export interface Block {
  /** Its middle. */
  x: number;
  y: number;
  city: City | null;
  solids: Solid[];
}
/** What a flight needs of the ground. live_smoke.cts flies over a flat stand-in. */
export interface Terrain {
  ground(e: number, n: number): number;
  land(e: number, n: number): number;
  collision(x: number, y: number, z: number): string;
  roof?(x: number, y: number): number | null;
}

/** How far a point inside a ring lies from its nearest side, or -1 outside. */
export function inset(ring: Footprint["ring"], x: number, y: number) {
  let inside = false,
    near = Infinity;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [ax, ay] = ring[j],
      [bx, by] = ring[i];
    if (ay > y !== by > y && x < ax + ((y - ay) / (by - ay)) * (bx - ax)) inside = !inside;
    const dx = bx - ax,
      dy = by - ay;
    const t = clamp(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1), 0, 1);
    near = Math.min(near, Math.hypot(x - ax - t * dx, y - ay - t * dy));
  }
  return inside ? near : -1;
}

// A city file opens with an index: how many blocks, then the column, row and section counts of each.
const WORDS = [4, 1, 2, 3, 4, 3, 4, 2, 3];

export class Plains implements Terrain {
  declare z: Int16Array;
  /** What grows or stands in each 10 m cell, or 0 until its tile is here. */
  declare cover: Uint8Array;
  /** The whole map, 20 m to a pixel. The sharp photos come in tiles. */
  declare photo: HTMLImageElement;
  /** Reads the buildings' outlines. Whoever makes this sets it before the first block is asked for. */
  declare engine: KestrelModule;
  /** Each block's words, and how many each section has. */
  index = new Map<number, { words: Uint16Array; counts: Record<keyof City, number> }>();
  /** Each block's streets, paths, squares and water, which only the page paints (pilot-ground.ts). */
  streets = new Map<number, Uint16Array>();
  blocks = new Map<number, Block>();
  /** Tiles that are here. shortcut: kept once loaded, as all of them take 35 MB. */
  settled = new Set<number>();
  /** Those that the renderer has not taken over yet. */
  fresh: number[] = [];
  /** Sharp photos for the maps. The browser unpacks and drops their pixels as it sees fit. */
  photos = new Map<number, HTMLImageElement>();
  /** Files on their way. */
  fetching = new Set<string>();
  /** No file is asked for before this time, after one did not load. */
  quiet = 0;
  /** Called when a file has arrived, so that a still picture can be drawn again. */
  arrived = () => {};
  static async load({ x, y }: Site) {
    const first = tilesAt(x, y, FIRST);
    const [overview, photo, ...tiles] = await Promise.all([data("overview"), picture("assets/plains/fields-preview.webp"), ...first.map((tile) => data("tile-" + tileName(tile)))]);
    const plains = new Plains(new Int16Array(overview), photo);
    first.forEach((tile, i) => plains.settle(tile, new Uint16Array(tiles[i])));
    return plains;
  }
  // The Node tests build terrain without the photo; only the renderer and maps read it.
  constructor(overview: Int16Array, photo?: HTMLImageElement) {
    const side = CELLS / COARSE + 1;
    if (overview.length !== side ** 2) throw Error("Incomplete map data.");
    this.z = new Int16Array((CELLS + 1) ** 2);
    this.cover = new Uint8Array(COVER * COVER);
    this.photo = photo!;
    for (let j = 0, k = 0; j <= CELLS; j++) {
      const row = Math.min(side - 2, Math.floor(j / COARSE)) * side,
        v = j / COARSE - row / side;
      for (let i = 0; i <= CELLS; i++, k++) {
        const col = Math.min(side - 2, Math.floor(i / COARSE)),
          u = i / COARSE - col,
          at = row + col;
        this.z[k] = Math.round((overview[at] * (1 - u) + overview[at + 1] * u) * (1 - v) + (overview[at + side] * (1 - u) + overview[at + side + 1] * u) * v);
      }
    }
  }
  /** Take in one tile: its heights with those of its edges, its land cover, its buildings and its streets. */
  settle(tile: number, words: Uint16Array) {
    const [row, col] = [Math.floor(tile / TILES), tile % TILES],
      n = CELLS / TILES,
      m = COVER / TILES,
      ground = (n + 1) ** 2 + (m * m) / 2;
    const heights = new Int16Array(words.buffer, words.byteOffset, (n + 1) ** 2),
      land = new Uint8Array(words.buffer, words.byteOffset + heights.byteLength, m * m),
      city = words.subarray(ground);
    const head = 2 + SECTIONS.length;
    let at = 1 + head * city[0];
    for (let i = 0; i < city[0]; i++) {
      const [col, row, ...counts] = city.subarray(1 + head * i, 1 + head * (i + 1));
      const words = city.subarray(at, (at += counts.reduce((sum, count, k) => sum + count * WORDS[k], 0)));
      this.index.set(this.key(col, row), { words, counts: Object.fromEntries(SECTIONS.map((name, k) => [name, counts[k]])) as Record<keyof City, number> });
    }
    const flat = city.subarray(at);
    at = 1 + 3 * flat[0];
    for (let i = 0; i < flat[0]; i++) {
      const [col, row, count] = flat.subarray(1 + 3 * i, 4 + 3 * i);
      this.streets.set(this.key(col, row), flat.subarray(at, (at += count)));
    }
    if (at !== flat.length) throw Error("Incomplete map tile.");
    for (let j = 0; j <= n; j++) this.z.set(heights.subarray(j * (n + 1), (j + 1) * (n + 1)), (row * n + j) * (CELLS + 1) + col * n);
    for (let j = 0; j < m; j++) this.cover.set(land.subarray(j * m, (j + 1) * m), (row * m + j) * COVER + col * m);
    this.settled.add(tile);
    this.fresh.push(tile);
  }
  /** Start on a file, unless it is on its way, six others are, or one has just failed. A later picture asks again. */
  bring(name: string, load: () => Promise<unknown>) {
    if (this.fetching.has(name) || this.fetching.size >= 6 || performance.now() < this.quiet) return;
    this.fetching.add(name);
    load()
      .catch((e) => {
        console.warn(e.message);
        this.quiet = performance.now() + 4000;
        setTimeout(() => this.arrived(), 4100);
      })
      .finally(() => {
        this.fetching.delete(name);
        this.arrived();
      });
  }
  /** Whether the tiles within `reach` metres of a point are here. Asks for those that are not. A building stands up to 250 m
   *  outside the block that holds it. */
  built(x: number, y: number, reach = 250) {
    const missing = tilesAt(x, y, reach).filter((tile) => !this.settled.has(tile));
    for (const tile of missing) this.bring("tile-" + tileName(tile), async () => this.settle(tile, new Uint16Array(await data("tile-" + tileName(tile)))));
    return !missing.length;
  }
  /** One tile's sharp photo for the maps, or nothing yet. */
  sharp(tile: number) {
    const url = photoFile(tile);
    if (!this.photos.has(tile)) this.bring("map " + url, async () => this.photos.set(tile, await picture(url)));
    return this.photos.get(tile);
  }
  key = (col: number, row: number) => row * (WIDTH / BLOCK) + col;
  /** Whether a block's tile is here. */
  here = (col: number, row: number) => this.settled.has(Math.floor((row * BLOCK) / TILE) * TILES + Math.floor((col * BLOCK) / TILE));
  /** A block by its column from the west and row from the north, or nothing before its tile is here. Its solids are kept
   *  until the renderer leaves it. */
  block(col: number, row: number): Block | undefined {
    if (col < 0 || row < 0 || col >= WIDTH / BLOCK || row >= WIDTH / BLOCK) return;
    const key = this.key(col, row);
    let block = this.blocks.get(key);
    if (block) return block;
    const x = (col + 0.5) * BLOCK - HALF,
      y = HALF - (row + 0.5) * BLOCK;
    if (!this.here(col, row)) return;
    const entry = this.index.get(key);
    block = { x, y, city: null, solids: [] };
    if (entry) {
      block.city = unpack(entry.words.slice().buffer, SECTIONS.map((name) => entry.counts[name])).city;
      block.solids = footprints(this.engine, block.city, SIZE, x, y).map((part) => {
        const { ring } = part;
        const xs = ring.map((p) => p[0]),
          ys = ring.map((p) => p[1]);
        const side = (i: number) => Math.hypot(ring[i + 1][0] - ring[i][0], ring[i + 1][1] - ring[i][1]);
        const across = Math.min(side(0), side(1));
        return { ...part, across, fence: ring.length === 4 && across < 0.6, box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] };
      });
    }
    this.blocks.set(key, block);
    return block;
  }
  /** Everything solid over or under a point. A block also holds what reaches out of it by up to 250 m. */
  *under(x: number, y: number): Generator<[solid: Solid, inset: number]> {
    const [west, east] = [x - 250, x + 250].map((v) => Math.floor((v + HALF) / BLOCK)),
      [north, south] = [y + 250, y - 250].map((v) => Math.floor((HALF - v) / BLOCK));
    for (let row = north; row <= south; row++)
      for (let col = west; col <= east; col++)
        for (const solid of this.block(col, row)?.solids ?? []) {
          const [x0, y0, x1, y1] = solid.box;
          if (x < x0 || x > x1 || y < y0 || y > y1) continue;
          const d = inset(solid.ring, x, y);
          if (d >= 0 && !solid.holes?.some((hole) => inset(hole, x, y) >= 0)) yield [solid, d];
        }
  }
  /** One block's triangles for the renderer. */
  mesh(block: Block) {
    return block.city && cityMesh(block.city, (x, y) => this.ground(x + block.x, y + block.y));
  }
  ground(e: number, n: number) {
    const x = clamp((e + HALF) / STEP, 0, CELLS),
      y = clamp((HALF - n) / STEP, 0, CELLS);
    const i = Math.min(CELLS - 1, Math.floor(x)),
      j = Math.min(CELLS - 1, Math.floor(y));
    const u = x - i,
      v = y - j,
      k = j * (CELLS + 1) + i;
    const a = this.z[k],
      b = this.z[k + 1],
      c = this.z[k + CELLS + 1],
      d = this.z[k + CELLS + 2];
    return (u + v < 1 ? a + u * (b - a) + v * (c - a) : d + (1 - v) * (b - d) + (1 - u) * (c - d)) / 10;
  }
  land(e: number, n: number) {
    const i = clamp(Math.floor((e + HALF) / 10), 0, COVER - 1);
    const j = clamp(Math.floor((HALF - n) / 10), 0, COVER - 1);
    return this.cover[j * COVER + i];
  }
  // Stable trees from the same 10 m cells for the renderer and collision tests: 10 is woodland, 12 a garden
  // tree and 30 grassland with a rare shrub. The builder has cleared the cells whose tree would stand in a
  // street or a house, so this scatter must stay as it is.
  object(i: number, j: number): Tree | null {
    if (i < 0 || j < 0 || i >= COVER || j >= COVER) return null;
    const land = this.cover[j * COVER + i];
    if (land !== 10 && land !== 12 && land !== 30) return null;
    const hash = seed(i, j),
      r = (hash & 255) / 256;
    if (land === 30 && r > 0.012) return null;
    const x = i * 10 - HALF + 2 + (6 * ((hash >>> 8) & 255)) / 255;
    const y = HALF - j * 10 - 2 - (6 * ((hash >>> 16) & 255)) / 255;
    if (Math.hypot(x - pad.x, y - pad.y) < pad.radius + 8) return null;
    const h = (hash >>> 24) / 255;
    return { x, y, z: this.ground(x, y), r, height: land === 30 ? 1.5 + 4 * h : land === 12 ? 3.5 + 6 * h : 7 + 11 * h };
  }
  /** The flat roof under a point. */
  roof(x: number, y: number) {
    let top: number | null = null;
    for (const [solid] of this.under(x, y)) if (!solid.rise && !solid.fence && (top === null || solid.top > top)) top = solid.top;
    return top;
  }
  collision(x: number, y: number, z: number) {
    if (z - this.ground(x, y) > 120) return "";
    for (const [solid, d] of this.under(x, y)) {
      const top = solid.top - solid.rise * (1 - Math.min(1, d / (solid.across / 2)));
      if (z < top + 0.1 && z > solid.base) return solid.fence ? "Hit a fence" : "Hit a building";
    }
    const col = Math.floor((x + HALF) / 10),
      row = Math.floor((HALF - y) / 10);
    for (let j = row - 1; j <= row + 1; j++) {
      for (let i = col - 1; i <= col + 1; i++) {
        const tree = this.object(i, j);
        if (!tree) continue;
        const h = (z - tree.z - 0.15) / tree.height;
        if (h > 1) continue;
        const crown = Math.sqrt(Math.max(0, 1 - ((h - 0.64) / 0.36) ** 2));
        if (Math.hypot(x - tree.x, y - tree.y) < 0.34 + tree.height * 0.29 * crown) return "Hit a tree";
      }
    }
    return "";
  }
}

const g = 9.80665,
  skid = 0.2;

// Rotate about the airframe's right axis. Adding the camera mount to Euler pitch
// alone would keep the view pointing straight ahead even in a steep bank.
// Pan turns the view about the vertical, as a gimbal or head tracker does.
export interface CameraPose {
  yaw: number;
  pitch: number;
  roll: number;
  zoom?: number;
}
/** The projection FlightScene.draw returns, with the look state the HUD needs. */
export interface HudView {
  focal: number;
  axes: number[];
  zoom?: number;
  pan?: number;
  yaw?: number;
  throttle?: number;
}
/** The overview map's window: centre and width in metres. */
export interface MapView {
  size: number;
  x: number;
  y: number;
}
/** A clickable town label or marker on the overview map, in canvas pixels. */
export interface MapLabel {
  town: Place;
  x: number;
  y: number;
  width: number;
  height: number;
}

/** The box round the camera, one metre each way at most, outside which no ground nearer than that is in the picture: west, east,
 *  south and north. */
export function inView(axes: number[], wide: number, tall: number) {
  // The rays through the four corners of the picture, seen from above.
  const rays = [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([a, b]) => [0, 1].map((i) => axes[6 + i] + (a * axes[i]) / wide + (b * axes[3 + i]) / tall)),
    turns = rays.map(([x, y]) => Math.atan2(x, y)),
    ahead = Math.atan2(axes[6], axes[7]),
    off = turns.map((turn) => Math.abs(Math.atan2(Math.sin(turn - ahead), Math.cos(turn - ahead))));
  const widest = Math.max(...off);
  if (widest > 1.45) return [-1, 1, -1, 1]; // it looks down to what is under it
  // Two to one side and two to the other, and the arc between them, which bulges out where it crosses an axis.
  const edge = [0, ahead - widest, ahead + widest, ...[-2, -1, 0, 1, 2, 3, 4].map((k) => (k * Math.PI) / 2).filter((turn) => Math.abs(turn - ahead) < widest)],
    [xs, ys] = [edge.map((turn, i) => (i ? Math.sin(turn) : 0)), edge.map((turn, i) => (i ? Math.cos(turn) : 0))];
  return [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
}

export function cameraPose(
  f: Pick<Flight, "drone" | "mode" | "roll" | "pitch" | "yaw">,
  tilt: number,
  pan = 0
): CameraPose {
  if (f.mode !== "fpv")
    return {
      yaw: f.yaw + pan,
      pitch: clamp(tilt + f.pitch * f.drone.pitch, -Math.PI * 0.499, Math.PI * 0.499),
      roll: f.roll * f.drone.bank,
    };
  const cr = Math.cos(f.roll),
    sr = Math.sin(f.roll);
  const cp = Math.cos(f.pitch),
    sp = Math.sin(f.pitch);
  const ct = Math.cos(tilt),
    st = Math.sin(tilt);
  return {
    yaw: f.yaw + pan + Math.atan2(sr * st, cp * ct - sp * cr * st),
    pitch: Math.asin(clamp(sp * ct + cp * cr * st, -1, 1)),
    roll: Math.atan2(cp * sr, cp * cr * ct - sp * st),
  };
}

/** The flight engine exported by kestrel_live.js (apps/kestrel_live_wasm.cpp). */
export interface PilotWasm {
  _kl_pilot_reset(yaw: number, profile: number): void;
  /** Returns a byte pointer to 8 doubles: acceleration xyz, yaw, pitch, roll, battery, voltage. */
  _kl_pilot_step(tx: number, ty: number, up: number, yaw: number, agl: number, air: number, dt: number): number;
  HEAPF64: Float64Array;
}
/** Stick positions, each -1 to 1. */
export interface Sticks {
  forward: number;
  right: number;
  lift: number;
  turn: number;
}

export class Flight<T extends Terrain = Terrain> {
  declare wasm: PilotWasm;
  declare terrain: T;
  declare drone: Drone;
  declare mission: boolean;
  /** The V-BAT's mission, while it flies one. */
  strike?: Strike;
  declare mode: FlightMode;
  declare wind: number;
  declare start: Site;
  declare height: number;
  declare x: number;
  declare y: number;
  declare z: number;
  declare agl: number;
  declare aboveRoof: boolean;
  declare yaw: number;
  declare pitch: number;
  declare roll: number;
  declare battery: number;
  declare voltage: number;
  declare vx: number;
  declare vy: number;
  declare vz: number;
  declare v: number;
  declare trip: number;
  declare time: number;
  declare windX: number;
  declare windY: number;
  declare power: number;
  /** Why the flight is over, or "" while it lasts. */
  declare outcome: string;
  /** What is left after a crash: where, for how many seconds, and whether it burns. Time goes on. */
  wreck?: { at: number[]; since: number; burns: boolean };
  /** It stands on the ground with its engine at rest. */
  declare grounded: boolean;
  /** It has touched down and slides or rolls to a stop. */
  declare rolling: boolean;
  /** m/s at which it last touched down. */
  declare touch: number;
  declare path: [number, number][];
  constructor(wasm: PilotWasm, terrain: T, start = starts[0], height = 38) {
    this.wasm = wasm;
    this.terrain = terrain;
    this.drone = drones.scout;
    this.mission = false;
    this.mode = "normal";
    this.wind = 0;
    this.reset(start, height);
  }
  reset(start = this.start, height = this.height) {
    this.start = start;
    this.height = height;
    this.x = start.x;
    this.y = start.y;
    this.agl = Math.max(height, this.drone.altitude ?? 0);
    const roof = this.terrain.roof?.(this.x, this.y);
    this.aboveRoof = roof != null;
    this.z = (roof ?? this.terrain.ground(this.x, this.y)) + this.agl + skid;
    this.yaw = start.yaw * DEG;
    this.battery = 100;
    this.voltage = 4.1;
    this.pitch = this.roll = this.vx = this.vy = this.vz = this.v = 0;
    this.trip = this.time = this.windX = this.windY = this.power = 0;
    this.outcome = "";
    this.wreck = undefined;
    this.grounded = this.agl === 0;
    this.rolling = false;
    this.touch = 0;
    this.path = [[this.x, this.y]];
    this.wasm._kl_pilot_reset(this.yaw, this.drone.id);
  }
  get home() {
    return Math.hypot(this.x - this.start.x, this.y - this.start.y);
  }
  get margin() {
    return HALF - Math.max(Math.abs(this.x), Math.abs(this.y));
  }

  /** The flight is over, and what is left of it lies here. */
  private lose(reason: string, burns: boolean) {
    this.outcome = reason;
    this.wreck = { at: [this.x, this.y, this.z], since: 0, burns };
  }

  // Fixed simulation ticks. Normal/Sport command ground velocity, FPV commands tilt and
  // collective around hover. All use the same actual rotor lag, attitude, drag and contact.
  step({ forward, right, lift, turn }: Sticks) {
    if (this.wreck) {
      this.wreck.since += DT;
      this.time += DT;
    }
    if (this.outcome) return;
    if (this.grounded) {
      if (lift <= 0.05) return;
      this.grounded = false;
    }
    if (lift > 0.05) this.rolling = false;
    // With nothing left to run on, it comes down where it is.
    const empty = this.battery <= 0,
      mode = empty ? "normal" : this.mode;
    if (empty) [forward, right, turn, lift] = [0, 0, 0, -1];
    // FPV reads only tilt and yaw.
    const m = this.drone[mode] as ModeLimits,
      c = Math.cos(this.yaw),
      s = Math.sin(this.yaw);
    const input = Math.max(1, Math.hypot(forward, right));
    const east = (forward * s + right * c) / input,
      north = (forward * c - right * s) / input;
    const t = this.time;
    // Westerly mean plus correlated gusts, weak near the surface.
    const wind = this.wind * clamp(Math.log1p(this.agl * 5) / Math.log(51), 0.2, 1.4);
    this.windX = wind * (1 + 0.18 * Math.sin(t * 0.71) + 0.07 * Math.sin(t * 2.1));
    this.windY = wind * (0.19 * Math.sin(t * 1.1) + 0.08 * Math.sin(t * 3.4));
    const ax = this.vx - this.windX,
      ay = this.vy - this.windY;
    const air = Math.hypot(ax, ay);
    const drag = (0.088 + 0.0074 * air) * (this.drone.drag ?? 1);
    const dragZ = this.vz * (0.18 + 0.034 * Math.abs(this.vz));
    let tx: number, ty: number, up: number;
    if (this.rolling) {
      const brake = Math.min(1, (this.drone.span ? 4 : 7) / Math.max(this.v, 0.1));
      [tx, ty, up] = [0, 0, g];
      this.vx -= this.vx * brake * DT;
      this.vy -= this.vy * brake * DT;
    } else if (mode === "fpv") {
      const angle = Math.hypot(east, north) * m.tilt * DEG;
      const collective = g * (1 + lift * (lift > 0 ? 1.6 : 0.92));
      const k = (collective * Math.sin(angle)) / Math.max(1e-6, Math.hypot(east, north));
      tx = east * k;
      ty = north * k;
      up = collective * Math.cos(angle);
    } else {
      // The landing help slows the descent over the last metres. FPV has none.
      const target = lift * (lift > 0 ? m.climb : Math.min(m.descent, flare(this.agl)));
      up = g + clamp((target - this.vz) * 3.1 + dragZ, -6, 10);
      tx = (m.speed * east - this.vx) * 1.65 + drag * ax;
      ty = (m.speed * north - this.vy) * 1.65 + drag * ay;
      const factor = Math.max(1, Math.hypot(tx, ty) / (up * Math.tan(m.tilt * DEG)));
      tx /= factor;
      ty /= factor;
    }
    // Convert the yaw stick to a heading error for Rotorcraft's 2.5/s yaw loop.
    const yaw = this.yaw + (m.yaw * DEG * turn) / 2.5;
    const ptr = this.wasm._kl_pilot_step(tx, ty, up, yaw, this.agl + skid, air, DT) / 8;
    const a = this.wasm.HEAPF64;
    this.yaw = a[ptr + 3];
    this.pitch = a[ptr + 4];
    this.roll = a[ptr + 5];
    this.battery = a[ptr + 6];
    this.voltage = a[ptr + 7];
    this.power = Math.hypot(a[ptr], a[ptr + 1], a[ptr + 2] + g) / g;
    if (!this.rolling) {
      this.vx += (a[ptr] - drag * ax) * DT;
      this.vy += (a[ptr + 1] - drag * ay) * DT;
      this.vz += (a[ptr + 2] - dragZ) * DT;
    }
    this.v = Math.hypot(this.vx, this.vy);
    const oldX = this.x,
      oldY = this.y,
      oldZ = this.z,
      overRoof = this.aboveRoof;
    // At the edge of the map it can go no further.
    this.x = clamp(this.x + this.vx * DT, -HALF, HALF);
    this.y = clamp(this.y + this.vy * DT, -HALF, HALF);
    if (Math.abs(this.x) === HALF) this.vx = 0;
    if (Math.abs(this.y) === HALF) this.vy = 0;
    this.z += this.vz * DT;
    // Approaching a roof from the side below its eaves is an impact, never
    // a snap upwards through the building. Use the roof for landing flare too.
    const roof = this.terrain.roof?.(this.x, this.y);
    this.aboveRoof = roof != null && oldZ >= roof + skid - 1e-5;
    const floor = (this.aboveRoof ? roof! : this.terrain.ground(this.x, this.y)) + skid;
    // On its wheels it follows the ground, unless that drops away as at the edge of a roof.
    this.z = this.rolling && this.z - floor < 0.3 ? floor : Math.max(floor, this.z);
    this.agl = this.z - floor;
    if (this.agl > 0) this.rolling = false;
    this.trip += Math.hypot(this.x - oldX, this.y - oldY, this.z - oldZ);
    this.time += DT;
    const last = this.path.at(-1)!;
    if (Math.hypot(this.x - last[0], this.y - last[1]) > 12) this.path.push([this.x, this.y]);
    const hit = this.terrain.collision(this.x, this.y, this.z);
    if (hit) {
      if (Math.hypot(this.v, this.vz) >= BUMP) return this.lose(hit, true);
      // A slow aircraft is pushed back, unless it began inside.
      if (this.terrain.collision(oldX, oldY, oldZ)) return;
      [this.x, this.y, this.z] = [oldX, oldY, oldZ];
      [this.vx, this.vy, this.vz] = [this.vx * -0.4, this.vy * -0.4, this.vz * -0.4];
      return;
    }
    if (this.agl > 0) return;
    if (!this.rolling) {
      const { terrain, drone } = this,
        rise = (x: number, y: number) => terrain.ground(this.x + x, this.y + y) - terrain.ground(this.x - x, this.y - y),
        // Ground that comes up under it counts as well.
        sink = -this.vz + (this.aboveRoof || overRoof ? 0 : Math.max(0, terrain.ground(this.x, this.y) - terrain.ground(oldX, oldY)) / DT),
        water = !this.aboveRoof && terrain.land(this.x, this.y) === 80,
        slope = drone.span && !this.aboveRoof ? Math.hypot(rise(4, 0), rise(0, 4)) / 8 : 0,
        wrong = touchdown({ sink, speed: this.v, lean: Math.hypot(this.pitch, this.roll), slope }, drone.span ? 1.25 * drone.normal.speed : BUMP);
      this.touch = sink;
      if (wrong || water) return this.lose(water ? "Lost in the water" : wrong, !!wrong);
      this.rolling = true;
      this.vz = 0;
    }
    if (this.v > 0.4) return;
    this.rolling = false;
    this.grounded = true;
    this.vx = this.vy = this.vz = this.v = 0;
    if (empty) return this.lose("Battery empty", false);
    // The practice mission ends on the pad.
    if (this.mission && !this.strike && guidance(this).complete) this.outcome = "Landed on the pad";
  }
}
