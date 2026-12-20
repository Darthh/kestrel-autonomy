import { callsign, clock, distance } from "./geography.ts";
import type { FieldSite } from "./geography.ts";
import type { TrackPoint } from "./recorder.ts";

export class FlightProfile {
  declare canvas: HTMLCanvasElement;
  declare ctx: CanvasRenderingContext2D;
  /** The inspected fraction of the flown distance, or null for the latest sample. */
  declare fraction: number | null;
  declare samples?: TrackPoint[];
  declare site?: FieldSite;
  declare selected?: number;
  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d")!;
    this.fraction = null;
    const inspect = (event: PointerEvent) => {
      const r = canvas.getBoundingClientRect();
      this.fraction = Math.max(0, Math.min(1, (event.clientX - r.left - 46) / (r.width - 66)));
      this.draw();
    };
    canvas.addEventListener("pointermove", inspect);
    canvas.addEventListener("pointerdown", inspect);
    canvas.addEventListener("pointerleave", () => this.clear());
    canvas.addEventListener("blur", () => this.clear());
    canvas.addEventListener("keydown", (e) => {
      if (e.key === "Escape") this.clear();
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      this.fraction = Math.max(0, Math.min(1, (this.fraction ?? 1) + (e.key === "ArrowLeft" ? -0.025 : 0.025)));
      this.draw();
    });
    new ResizeObserver(() => this.draw()).observe(canvas);
  }
  clear() {
    this.fraction = null;
    this.draw();
  }
  update(samples: TrackPoint[], site: FieldSite, selected: number) {
    if (this.site !== site || this.selected !== selected) this.fraction = null;
    this.samples = samples;
    this.site = site;
    this.selected = selected;
    this.draw();
  }
  draw() {
    if (!this.samples?.length) return;
    const { canvas, ctx, samples, site } = this as this & { site: FieldSite; samples: TrackPoint[] }; // update() sets both
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(2, devicePixelRatio || 1);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const last = samples.at(-1)!,
      total = Math.max(1, last.d);
    let low = site.baseHeight,
      high = low;
    for (const p of samples) {
      low = Math.min(low, p.ground ?? Infinity, site.baseHeight + p.alt);
      high = Math.max(high, p.ground ?? -Infinity, site.baseHeight + p.alt);
    }
    const rough = Math.max(10, high - low) / 3;
    const unit = 10 ** Math.floor(Math.log10(rough));
    const tick = [1, 2, 5, 10].find((f) => f * unit >= rough)! * unit;
    low = Math.floor((low - 1) / tick) * tick;
    high = Math.ceil((high + 1) / tick) * tick;
    const left = 46,
      right = w - 20,
      top = 8,
      bottom = h - 20;
    const x = (d: number) => left + (d / total) * (right - left),
      y = (v: number) => bottom - ((v - low) / (high - low)) * (bottom - top);
    ctx.font = '10px "IBM Plex Mono",monospace';
    ctx.fillStyle = "#a3b0b5";
    ctx.lineWidth = 1;
    for (let z = low; z <= high; z += tick) {
      ctx.strokeStyle = "#354246";
      ctx.beginPath();
      ctx.moveTo(left, y(z));
      ctx.lineTo(right, y(z));
      ctx.stroke();
      ctx.textAlign = "right";
      ctx.fillText(Math.round(z).toString(), left - 7, y(z) + 3);
    }
    for (let i = 0; i <= 4; i++) {
      const xx = x((total * i) / 4);
      ctx.strokeStyle = "#2d393d";
      ctx.beginPath();
      ctx.moveTo(xx, top);
      ctx.lineTo(xx, bottom);
      ctx.stroke();
      ctx.textAlign = i === 0 ? "left" : i === 4 ? "right" : "center";
      ctx.fillText(distance((last.d * i) / 4), xx, h - 3);
    }
    // Each run of known ground is independent. Missing elevation leaves a gap.
    let i = 0;
    while (i < samples.length) {
      if (samples[i].ground === null) {
        i++;
        continue;
      }
      const start = i;
      ctx.beginPath();
      ctx.moveTo(x(samples[i].d), y(samples[i].ground!));
      i++;
      while (i < samples.length && samples[i].ground !== null) {
        ctx.lineTo(x(samples[i].d), y(samples[i].ground!));
        i++;
      }
      ctx.strokeStyle = "#c9ac7e";
      ctx.lineWidth = 1.8;
      ctx.stroke();
      ctx.lineTo(x(samples[i - 1].d), bottom);
      ctx.lineTo(x(samples[start].d), bottom);
      ctx.closePath();
      ctx.fillStyle = "#c9ac7e36";
      ctx.fill();
    }
    ctx.beginPath();
    samples.forEach((p, i) => {
      const xx = x(p.d),
        yy = y(site.baseHeight + p.alt);
      if (i) ctx.lineTo(xx, yy);
      else ctx.moveTo(xx, yy);
    });
    ctx.strokeStyle = "#82dce2";
    ctx.lineWidth = 2;
    ctx.stroke();
    const point = this.fraction === null ? last : samples.find((p) => p.d >= total * this.fraction!) || last;
    const xx = x(point.d),
      yy = y(site.baseHeight + point.alt);
    ctx.strokeStyle = "#93a2a6";
    ctx.setLineDash([2, 3]);
    ctx.beginPath();
    ctx.moveTo(xx, top);
    ctx.lineTo(xx, bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(xx, yy, 3.3, 0, Math.PI * 2);
    ctx.fillStyle = "#82dce2";
    ctx.fill();
    const detail =
      this.fraction === null
        ? callsign(this.selected!) + " · recorded flight path"
        : clock(point.t) +
          " · aircraft " +
          Math.round(site.baseHeight + point.alt) +
          " m · ground " +
          (point.ground === null ? "—" : Math.round(point.ground) + " m");
    document.getElementById("profile-sub")!.textContent = detail;
    document.getElementById("flown")!.textContent = distance(last.d);
    if (this.fraction !== null) canvas.setAttribute("aria-label", detail);
    else
      canvas.setAttribute(
        "aria-label",
        "Recorded aircraft and ground elevation. Use the arrow keys to inspect samples."
      );
  }
}
