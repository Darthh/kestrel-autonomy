// Shapes are lists of triangles, ten numbers a corner as in decode(): x ahead, y up, z to the right, the normal, a colour, and warmth.
export type Paint = [r: number, g: number, b: number, heat: number];
const SKIN: Paint = [0.3, 0.2, 0.15, 0.98];

export class Shape {
  data: number[] = [];
  face(points: number[][], [r, g, b, heat]: Paint): void {
    const [a, b_, c] = points,
      u = b_.map((v, i) => v - a[i]),
      w = c.map((v, i) => v - a[i]);
    const n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]],
      size = Math.hypot(...n);
    if (size < 1e-9) return points.length > 3 ? this.face([a, c, points[3]], [r, g, b, heat]) : undefined;
    for (let k = 1; k + 1 < points.length; k++) for (const p of [a, points[k], points[k + 1]]) this.data.push(p[0], p[1], p[2], n[0] / size, n[1] / size, n[2] / size, r, g, b, heat);
  }
  /** A block between two corners. Its top is drawn in by `slope` metres ahead, behind and to the sides. */
  box([x0, x1]: number[], [y0, y1]: number[], [z0, z1]: number[], paint: Paint, slope: number[] = [0, 0, 0]) {
    const [front, rear, side] = slope;
    const low = [[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]],
      top = [[x0 + rear, y1, z0 + side], [x1 - front, y1, z0 + side], [x1 - front, y1, z1 - side], [x0 + rear, y1, z1 - side]];
    this.face(top, paint);
    this.face(low, paint);
    for (let k = 0; k < 4; k++) this.face([low[k], low[(k + 1) % 4], top[(k + 1) % 4], top[k]], paint);
  }
  /** A round bar from one point to another. */
  bar(from: number[], to: number[], thick: number, paint: Paint, end = thick, sides = 8) {
    const along = to.map((v, i) => v - from[i]),
      long = Math.hypot(...along),
      d = along.map((v) => v / long),
      s = Math.abs(d[1]) > 0.9 ? [1, 0, 0] : [0, 1, 0];
    let a = [d[1] * s[2] - d[2] * s[1], d[2] * s[0] - d[0] * s[2], d[0] * s[1] - d[1] * s[0]];
    a = a.map((v) => v / Math.hypot(...a));
    const b = [d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0]];
    const ring = (p: number[], r: number) => Array.from({ length: sides }, (_, k) => p.map((v, i) => v + r * (a[i] * Math.cos((2 * Math.PI * k) / sides) + b[i] * Math.sin((2 * Math.PI * k) / sides))));
    const [low, high] = [ring(from, thick), ring(to, end)];
    this.face(low, paint);
    this.face(high, paint);
    for (let k = 0; k < sides; k++) this.face([low[k], low[(k + 1) % sides], high[(k + 1) % sides], high[k]], paint);
  }
  person(x: number, y: number, z: number) {
    this.box([x - 0.16, x + 0.16], [y, y + 0.95], [z - 0.24, z + 0.24], [0.05, 0.06, 0.08, 0.8], [0.03, 0.03, 0.05]);
    this.bar([x, y + 0.95, z], [x, y + 1.22, z], 0.12, SKIN);
  }
  outboard(x: number, y: number, z: number) {
    this.box([x - 0.5, x + 0.15], [y, y + 0.62], [z - 0.21, z + 0.21], [0.04, 0.04, 0.045, 1.05], [0.08, 0.12, 0.04]);
    this.box([x - 0.25, x], [y - 0.9, y], [z - 0.09, z + 0.09], [0.06, 0.06, 0.06, 0.7]);
  }
}
