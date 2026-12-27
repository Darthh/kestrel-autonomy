// KestrelBeam's maps from above, north up: the small one in the corner and the large one on M.
import type { Area } from "./beam-area.ts";
import { picture } from "./beam-scene.ts";
import { measure, zoomMap } from "./compass.ts";
import type { MapView } from "./compass.ts";

/** Tiles on each side of one of the photos that show when a map is zoomed in. */
const SIDE = 4;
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
  /** Shared by all maps: null while a photo is on its way. */
  static photos = new Map<string, ImageBitmap | null>();

  /** `arrived` runs when a photo has come that a map was waiting for. */
  constructor(canvas: HTMLCanvasElement, area: Area, towns: Town[], size: number, arrived: () => void) {
    Object.assign(this, { canvas, area, towns, arrived, view: { size, x: 0, y: 0 } });
  }
  private photo(url: string) {
    const { photos } = Chart;
    if (!photos.has(url)) {
      photos.set(url, null);
      picture(url).then((image) => (photos.set(url, image), this.arrived()), () => setTimeout(() => photos.delete(url), 4000)); // and then it is asked for again
    }
    return photos.get(url);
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
    const lay = (url: string, west: number, north: number, across: number, down: number) => {
      const photo = this.photo(url);
      if (photo) c.drawImage(photo, x(west), y(north), across * scale, down * scale);
    };
    // Each photo is laid only where the one below it is too coarse.
    lay(area.path + "whole-small.webp", -wide / 2, high / 2, wide, high);
    if (view.size < 24000) lay(area.path + "whole.webp", -wide / 2, high / 2, wide, high);
    if (view.size < 9000) {
      const metres = SIDE * 1000,
        across = Math.ceil(area.cols / SIDE),
        down = Math.ceil(area.rows / SIDE),
        tall = (view.size * h) / w;
      for (let row = Math.max(0, Math.floor((high / 2 - view.y - tall / 2) / metres)); row < Math.min(down, (high / 2 - view.y + tall / 2) / metres); row++)
        for (let col = Math.max(0, Math.floor((wide / 2 + view.x - view.size / 2) / metres)); col < Math.min(across, (wide / 2 + view.x + view.size / 2) / metres); col++) {
          // Open sea has no photo.
          const land = area.meta.kinds.slice(row * SIDE, (row + 1) * SIDE).some((line) => /[^0]/.test(line.slice(col * SIDE, (col + 1) * SIDE)));
          if (land) lay(area.file("mid", col, row), col * metres - wide / 2, high / 2 - row * metres, metres, metres);
        }
    }

    const { heading, yaw, half } = me,
      [mx, my] = [x(me.x), y(me.y)],
      reach = Math.min(110, Math.min(w, h) * 0.42),
      glow = c.createRadialGradient(mx, my, 0, mx, my, reach);
    glow.addColorStop(0, "#ffffffb0");
    glow.addColorStop(1, "#ffffff10");
    c.fillStyle = glow;
    c.strokeStyle = "#ffffffc0";
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(mx, my);
    c.arc(mx, my, reach, yaw - half - Math.PI / 2, yaw + half - Math.PI / 2);
    c.closePath();
    c.fill();
    c.stroke();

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
    for (const town of this.towns) {
      const [tx, ty] = [x(town.x), y(town.y)];
      if (scale < (town.small ? 0.06 : w < 300 ? 0.012 : 0) || tx < 0 || tx > w || ty < 0 || ty > h) continue;
      const font = `600 ${town.small ? 11 : 12}px Barlow,"Segoe UI",sans-serif`;
      c.font = font;
      const room = c.measureText(town.name).width / 2 + 5; // near an edge the name lies inside it
      write(town.name, Math.max(room, Math.min(w - room, tx)), Math.max(9, Math.min(h - 9, ty)), font);
    }

    c.save();
    c.translate(mx, my);
    c.rotate(heading);
    c.beginPath();
    for (const [px, py] of [[0, -11], [8, 10], [0, 5.5], [-8, 10]]) c.lineTo(px, py);
    c.closePath();
    c.fillStyle = "#ff6a3d";
    c.strokeStyle = "#fff";
    c.lineWidth = 1.8;
    c.fill();
    c.stroke();
    c.restore();

    const span = measure(view.size),
      mono = '600 11px "IBM Plex Mono",monospace';
    write("N", 13, 13, mono);
    c.fillStyle = "#fff";
    c.fillRect(10, h - 12, span * scale, 2);
    write(span < 1000 ? `${span} m` : `${span / 1000} km`, 10 + (span * scale) / 2, h - 22, mono);
  }
}
