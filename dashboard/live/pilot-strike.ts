// The front line that the V-BAT crosses in Ukraine Sim. The rules of its mission, and where the launcher may stand, are in src/pages/sortie.cpp.
import { HALF, inset } from "./pilot-model.ts";

type Point = [x: number, y: number];
/** The edge of the ground that Russian troops held in December 2026, from north to south in metres from the map centre. Traced from a
 *  picture of liveuamap.com, so it is right to about 200 m on that day. South of -18 km it is a guess. */
export const fronts: Point[][] = [
  [
    [7080, 19900], [7040, 17630], [7130, 16750], [9910, 16710], [10550, 15820], [10260, 14870], [9160, 13900], [7790, 13800], [7030, 13460], [6310,
    12690], [6290, 11350], [3160, 9770], [2340, 8770], [1470, 8430], [760, 7760], [310, 6460], [260, 3810], [2040, 2800], [1820, 1720], [810, 1490],
    [1350, -1220], [-1140, -1710], [-1160, -2950], [-2610, -3250], [-4230, -3050], [-5290, -4540], [-3990, -5550], [-2010, -4900], [1150, -5710],
    [1470, -6120], [1380, -7280], [1820, -7940], [3390, -7970], [4140, -8460], [4120, -9930], [2260, -10680], [30, -12140], [-1210, -10600], [-1950,
    -9400], [-2330, -9140], [-2790, -9440], [-3850, -8960], [-5190, -8790], [-5340, -7620], [-5660, -6580], [-6290, -5130], [-9500, -5990], [-10340,
    -6580], [-9460, -6790], [-9000, -7860], [-8530, -8710], [-7480, -9560], [-6450, -10210], [-4760, -10340], [-4230, -10930], [-4220, -11810],
    [-5320, -12330], [-5900, -12160], [-6260, -12310], [-7470, -12060], [-7840, -11250], [-7870, -10280], [-8940, -10190], [-9720, -8580], [-9680,
    -8000], [-10890, -7600], [-11720, -7060], [-13010, -5570], [-12940, -4460], [-13570, -4250], [-13980, -3350], [-14910, -3160], [-15900, -4450],
    [-17020, -4860], [-17240, -5490], [-18220, -6580], [-15600, -8630], [-14750, -10490], [-14520, -13400], [-13290, -15450], [-11460, -16670],
    [-11730, -17680], [-11820, -22430],
  ],
  [
    [-23200, -7270], [-21890, -7570], [-20600, -10400], [-19610, -11530], [-17210, -12080], [-18050, -15860], [-16810, -17580], [-16900, -22340],
  ],
];
const [EAST, SOUTH] = [HALF + 4000, -HALF - 2500];
/** The same ground as closed shapes. */
export const occupied: Point[][] = [
  [...fronts[0], [EAST, SOUTH], [EAST, -SOUTH]],
  [...fronts[1], [-EAST, SOUTH], [-EAST, fronts[1][0][1]]],
];
export const held = (x: number, y: number) => occupied.some((ring) => inset(ring, x, y) >= 0);

/** Seconds from the confirmed mark to the hit. */
export const DELAY = 30;
/** Metres round the middle of a search area in which the launcher stands. */
export const RADIUS = 1200;
