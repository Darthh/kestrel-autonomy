// KestrelBeam's maps from above, north up: the small one in the corner and the large one on M.
import type { Area } from "./beam-area.ts";
import { drawBorders } from "./beam-borders.ts";
import type { Borders } from "./beam-borders.ts";
import { picture } from "./beam-scene.ts";
import { drawArrow, drawCone, measure, zoomMap } from "./compass.ts";
import type { MapView } from "./compass.ts";

/** Tiles on each side of one of the photos that show when a map is zoomed in. */
const SIDE = 4;
/** Photos that the maps hold on to: more than both can show at once. */
const KEPT = 120;
/** One's own place: where the arrow points, where the picture looks, and half of the angle that it shows, in radians. */
export interface Me {
  x: number;
  y: number;
  heading: number;
  yaw: number;
  half: number;
}
export interface Town {
  name: string;
  x: number;
  y: number;
  /** Shows only when zoomed in. */
  small: boolean;
}

export class Chart {
  declare canvas: HTMLCanvasElement;
  declare area: Area;
  declare towns: Town[];
  declare arrived: () => void;
  declare view: MapView;
  /** Shown while there are any. */
  borders: Borders | null = null;
  /** Ships to show, and the one that is aimed at. */
  ships: () => { p: number[]; yaw: number; aimed: boolean }[] = () => [];
  /** Shared by all maps, the one used last at the end: null while a photo is on its way. */
  static photos = new Map<string, ImageBitmap | null>();

  /** `arrived` runs when a photo has come that a map was waiting for. */
  constructor(canvas: HTMLCanvasElement, area: Area, towns: Town[], size: number, arrived: () => void) {
    Object.assign(this, { canvas, area, towns, arrived, view: { size, x: 0, y: 0 } });
  }
  /** The photo of a key, which is read once. */
  private photo(url: string, read: () => Promise<ImageBitmap>) {
    const { photos } = Chart,
      held = photos.get(url);
    if (held !== undefined) {
      photos.delete(url); // and to the end: the first in line was used longest ago
      photos.set(url, held);
      return held;
    }
    photos.set(url, null);
    read().then((image) => (photos.set(url, image), this.arrived()), () => setTimeout(() => photos.delete(url), 4000)); // and then it is asked for again
    const [[oldest, image]] = photos;
    if (photos.size > KEPT) {
      image?.close();
      photos.delete(oldest);
    }
    return null;
  }
  zoom(by: number, u = 0, v = 0) {
    this.view = zoomMap(this.view, by, u, v, 800, this.area.meta.size, this.canvas.clientHeight / this.canvas.clientWidth);
  }
  /** Zoom about a place on the ground, or about the edge nearest to it. */
  zoomTo(by: number, { x, y }: { x: number; y: number }) {
    const { view, canvas } = this,
      tall = canvas.clientHeight / canvas.clientWidth / 2;
    this.zoom(by, Math.max(-0.5, Math.min(0.5, (x - view.x) / view.size)), Math.max(-tall, Math.min(tall, (view.y - y) / view.size)));
  }
  /** Put a place in the middle, or as near to it as the edge of the area allows. */
  centre(x: number, y: number) {
    this.view = { ...this.view, x, y };
    this.zoom(1);
  }

  draw(me: Me) {
    const { canvas, area, view } = this,
      [w, h] = [canvas.clientWidth, canvas.clientHeight],
      dense = Math.min(2, devicePixelRatio);
    if (!w) return;
    if (canvas.width !== Math.round(w * dense) || canvas.height !== Math.round(h * dense)) [canvas.width, canvas.height] = [Math.round(w * dense), Math.round(h * dense)];
    const c = canvas.getContext("2d")!,
      scale = w / view.size,
      [wide, high] = area.meta.size,
      x = (east: number) => w / 2 + (east - view.x) * scale,
      y = (north: number) => h / 2 - (north - view.y) * scale;
    c.setTransform(dense, 0, 0, dense, 0, 0);
    c.fillStyle = "#16263a";
    c.fillRect(0, 0, w, h);
    const lay = (url: string, west: number, north: number, across: number, down: number, read = () => picture(url)) => {
      const photo = this.photo(url, read);
      if (photo) c.drawImage(photo, x(west), y(north), across * scale, down * scale);
    };
    // Each photo is laid only where the one below it is too coarse.
    lay(area.path + "whole-small.webp", -wide / 2, high / 2, wide, high);
    if (view.size < 0.43 * wide) lay(area.path + "whole.webp", -wide / 2, high / 2, wide, high);
    if (view.size < (area.step > 50 ? 16000 : 9000)) {
      const metres = SIDE * 1000,
        across = Math.ceil(area.cols / SIDE),
        down = Math.ceil(area.rows / SIDE),
        tall = (view.size * h) / w;
      for (let row = Math.max(0, Math.floor((high / 2 - view.y - tall / 2) / metres)); row < Math.min(down, (high / 2 - view.y + tall / 2) / metres); row++)
        for (let col = Math.max(0, Math.floor((wide / 2 + view.x - view.size / 2) / metres)); col < Math.min(across, (wide / 2 + view.x + view.size / 2) / metres); col++) {
          // Open sea has no photo.
          const land = area.meta.kinds.slice(row * SIDE, (row + 1) * SIDE).some((line) => /[^0]/.test(line.slice(col * SIDE, (col + 1) * SIDE)));
          if (land) lay(`${area.path}mid ${col} ${row}`, col * metres - wide / 2, high / 2 - row * metres, metres, metres, async () => createImageBitmap(await area.picture("mid", col, row)));
        }
    }

    c.textBaseline = "middle";
    c.textAlign = "center";
    c.lineJoin = "round";
    const write = (text: string, tx: number, ty: number, font: string) => {
      c.font = font;
      c.lineWidth = 3;
      c.strokeStyle = "#000c";
      c.strokeText(text, tx, ty);
      c.fillStyle = "#fff";
      c.fillText(text, tx, ty);
    };
    if (this.borders) drawBorders(c, this.borders, x, y, w, h, write);
    const [mx, my] = [x(me.x), y(me.y)];
    drawCone(c, mx, my, me.yaw, me.half, Math.min(110, Math.min(w, h) * 0.42));
    for (const town of this.towns) {
      const [tx, ty] = [x(town.x), y(town.y)];
      if (scale < (town.small ? 0.06 : w < 300 ? 0.012 : 0) || tx < 0 || tx > w || ty < 0 || ty > h) continue;
      const font = `600 ${town.small ? 11 : 12}px Barlow,"Segoe UI",sans-serif`;
      c.font = font;
      const room = c.measureText(town.name).width / 2 + 5; // near an edge the name lies inside it
      write(town.name, Math.max(room, Math.min(w - room, tx)), Math.max(9, Math.min(h - 9, ty)), font);
    }

    for (const { p, yaw, aimed } of this.ships()) {
      const [sx, sy] = [x(p[0]), y(p[1])];
      if (sx < -4 || sx > w + 4 || sy < -4 || sy > h + 4) continue;
      const long = Math.max(w < 300 ? 3.2 : 4.5, 159 * scale);
      c.save();
      c.translate(sx, sy);
      c.rotate(yaw);
      c.beginPath();
      c.moveTo(0, -long);
      c.lineTo(0.42 * long, -0.35 * long);
      c.lineTo(0.42 * long, long);
      c.lineTo(-0.42 * long, long);
      c.lineTo(-0.42 * long, -0.35 * long);
      c.closePath();
      c.fillStyle = aimed ? "#ff3b2f" : "#ffb35c";
      c.strokeStyle = "#000b";
      c.lineWidth = 1;
      c.stroke();
      c.fill();
      c.restore();
    }
    drawArrow(c, mx, my, me.heading);

    const span = measure(view.size),
      mono = '600 11px "IBM Plex Mono",monospace';
    write("N", 13, 13, mono);
    c.fillStyle = "#fff";
    c.fillRect(10, h - 12, span * scale, 2);
    write(span < 1000 ? `${span} m` : `${span / 1000} km`, 10 + (span * scale) / 2, h - 22, mono);
  }
}
