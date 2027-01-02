import { callsign, colors, dms, mgrs } from "./geography.ts";
import { bearingTo, drawGrid, drawRings, drawTracks } from "./tactical.ts";
import { TerrainView } from "./terrain.ts";
import { CityView, cityWorld } from "./city-view.ts";
import { mapModel } from "./airframes.ts";
import { drawExercise, drawUncertainty, drawRect } from "./scene.ts";
import { drawRescue } from "./rescue-view.ts";
import type { RescueHit } from "./rescue-view.ts";
import type { RescueTrack } from "./rescue-world.ts";
import type { FieldSite } from "./geography.ts";
import type { Plan } from "./missions.ts";
import type { AgentReport, Coverage, EngineState, FrameAgent, Layers, TrackPoint, ZoneKey } from "./recorder.ts";

/** An aircraft as the map draws it: a report (estimate, with lost and seen) or the engine's truth. */
export type MapAgent = FrameAgent & Partial<Pick<AgentReport, "lost" | "seen">>;
/** The frame the map draws. */
export interface MapState {
  t: number;
  lanes: EngineState["lanes"];
  agents: MapAgent[];
  /** Fused rescue tracks, in a rescue exercise. */
  rescue?: RescueTrack[];
}
/** A drawn aircraft or label, for picking by click. Tactical tracks also record their label height. */
export interface Hit {
  i: number;
  x: number;
  y: number;
  left: number;
  top: number;
  w: number;
  h?: number;
}
/** A zone, area or measurement being dragged out: centre (or first corner), radius and the pointer. */
export interface Draft {
  key: string;
  n: number;
  e: number;
  r: number;
  end: number[];
}
export interface Zone {
  label: string;
  color: string;
}
/** ZONES looked up by a tool or draft key, which need not be a zone. */
type ZoneTable = Partial<Record<string, Zone>>;

const $ = (id: string) => document.getElementById(id)!;
const attribution: Record<string, string> = {
  aerial:
    '<a href="https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer">USDA NAIP / USGS</a>',
  topo: '<a href="https://www.usgs.gov/3d-elevation-program">USGS 3DEP</a>',
  city: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>, <a href="https://overturemaps.org/">Overture</a>',
  water:
    '<a href="https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html">U.S. Census TIGER/Line</a>',
  street: '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>',
  dark: '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>',
};
// Online basemaps; the atlas imagery and relief work offline. "Dark streets" is the same
// OpenStreetMap tiles inverted to grey (station.css .dark-tiles), the look of a C2 basemap.
const TILES: Record<string, string> = {
  street: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  dark: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
};
const TACTICAL: Record<string, string> = {
  gps_jammers: "EW · GPS JAM",
  gps_spoofers: "EW · GPS SPOOF",
  comm_jammers: "EW · C2 JAM",
  no_fly_zones: "NFZ",
  air_defenses: "AD · SAM",
};
// Threats an operator can draw, as LiveSession scenario keys.
export const ZONES: Record<ZoneKey, Zone> = {
  gps_jammers: { label: "GPS jammer", color: "#ff6b6b" },
  gps_spoofers: { label: "GPS spoofer", color: "#f2b03d" },
  comm_jammers: { label: "Radio jammer", color: "#b98cff" },
  no_fly_zones: { label: "No-fly zone", color: "#3ddc97" },
  air_defenses: { label: "Air defense", color: "#ff3b30" },
};
const metricStep = (m: number) => {
  const unit = 10 ** Math.floor(Math.log10(Math.max(m, 0.01)));
  return ([5, 2, 1].find((v) => v <= m / unit) || 1) * unit;
};

export class SurveyMap {
  declare selectAircraft: (i: number) => void;
  declare map: L.Map;
  declare overlay: HTMLCanvasElement;
  declare ctx: CanvasRenderingContext2D;
  declare canvas: HTMLCanvasElement;
  /** aerial | topo | street | dark */
  declare mode: string;
  declare in3D: boolean;
  /** The layer menu's checkboxes, by data-layer. */
  declare flags: Record<string, boolean>;
  declare hits: Hit[];
  /** The rescue markers drawn over them. */
  declare rescueHits?: RescueHit[];
  /** select | kill | pin | area | priority | measure | a ZONES key. */
  declare tool: string;
  declare draft: Draft | null;
  declare observer: ResizeObserver;
  // Set by setSite() before anything is drawn; draw() and the handlers check for it.
  declare site: FieldSite;
  declare images: Record<string, L.ImageOverlay>;
  declare cameraTexture: HTMLImageElement;
  declare tiles?: Record<string, L.TileLayer>;
  /** The plain terrain, and KestrelBeam's city over it where there is one. */
  declare terrain?: TerrainView | null;
  declare city?: CityView;
  declare cityCanvas: HTMLCanvasElement;
  /** City photos laid over the 2D map, by tile. */
  photos = new Map<string, L.ImageOverlay>();
  declare layers: Layers;
  declare state: MapState;
  /** Each aircraft's track so far. */
  declare samples: TrackPoint[][];
  declare selected: number;
  /** Screen pixels per metre. */
  declare pixelScale: number;
  declare noticeTimer?: number;
  declare dirty: boolean;
  declare pending?: number;
  declare w: number;
  declare h: number;
  declare hatch?: CanvasPattern;
  // Set by the station and its layouts.
  declare plan: Plan;
  declare planning?: boolean;
  /** The plan's weather visibility, scaling the camera swath drawn while planning. */
  declare visibility: number;
  declare command?: boolean;
  declare labels?: boolean;
  declare movie?: boolean;
  declare review?: boolean;
  declare engineering?: boolean;
  /** A measured line, [north, east, north, east]. */
  declare measure?: number[] | null;
  declare coverage?: Coverage;
  /** The chase camera's angle round the aircraft, radians. */
  declare orbit?: number;
  declare samplesForCamera?: TrackPoint[];
  declare onSketch?: (kind: string, points: number[]) => void;
  declare onZone?: (draft: Draft) => void;
  declare onKill?: (i: number) => void;
  declare onRescue?: (id: number) => void;
  constructor(selectAircraft: (i: number) => void) {
    this.selectAircraft = selectAircraft;
    this.map = L.map("geo-map", {
      attributionControl: false,
      zoomControl: false,
      zoomSnap: 0.25,
      zoomDelta: 0.5,
      zoomAnimation: false,
      fadeAnimation: false,
      minZoom: 2,
      maxZoom: 19,
      worldCopyJump: true,
    });
    this.overlay = $("flight-overlay") as HTMLCanvasElement;
    this.ctx = this.overlay.getContext("2d")!;
    this.canvas = $("terrain") as HTMLCanvasElement;
    // ?basemap=aerial|topo|street|dark picks the starting basemap (for shared views).
    const wanted = new URLSearchParams(location.search).get("basemap");
    this.mode = ["aerial", "topo", "street", "dark"].includes(wanted as string) ? (wanted as string) : "aerial";
    this.in3D = false;
    // The city is drawn over the plain terrain's canvas, which keeps taking the drags.
    this.cityCanvas = document.createElement("canvas");
    this.cityCanvas.id = "city-map";
    this.cityCanvas.hidden = true;
    this.canvas.after(this.cityCanvas);
    this.flags = Object.fromEntries(
      [...document.querySelectorAll<HTMLInputElement>("[data-layer]")].map((box): [string, boolean] => [box.dataset.layer!, box.checked])
    );
    this.hits = [];
    this.tool = "select";
    this.draft = null;
    this.map.on("move zoom resize", () => this.invalidate());
    this.map.on("click", (event) => this.pick(event.containerPoint.x, event.containerPoint.y));
    this.bindDrawing();
    this.map.on("zoomend", () => this.updateScale());
    this.map.on("moveend", () => this.sharpen());
    // Cursor readout, as on an operator map: MGRS, latitude/longitude, ground height, and range
    // and bearing from HOME.
    this.map.on("mousemove", (event) => {
      const out = $("cursor");
      if (!out || !this.site) return;
      const { lat, lng } = event.latlng,
        [n, e] = this.site.local(lat, lng),
        ground = this.site.ground(n, e);
      out.textContent = [
        mgrs(lat, lng),
        dms(lat, "N", "S") + " " + dms(lng, "E", "W"),
        "ELEV " + (ground === null ? "—" : Math.round(ground) + " M"),
        String(Math.round(bearingTo(n, e)) % 360).padStart(3, "0") + "° " + (Math.hypot(n, e) / 1000).toFixed(2) + " KM FROM HOME",
      ].join("   ");
    });
    this.map.on("mouseout", () => {
      if ($("cursor")) $("cursor").textContent = "";
    });
    this.map.setView([32.776, -117.218], 16);
    this.bindControls();
    this.observer = new ResizeObserver(() => {
      this.map.invalidateSize({ pan: true, animate: false });
      if (this.site && this.images[this.mode]) this.localBounds();
      this.invalidate();
    });
    this.observer.observe(this.overlay.parentElement!);
  }
  setSite(site: FieldSite) {
    for (const layer of Object.values(this.images || {})) layer.remove();
    this.site = site;
    this.hits = [];
    // A small photo shows at once and the full one takes its place. A restart at the same site keeps the full one.
    const full = new URL(site.path + "aerial.avif", location.href).href,
      loaded = this.cameraTexture?.src === full;
    if (!loaded) {
      this.cameraTexture = new Image();
      this.photograph(site, "aerial-small.webp")
        .catch(() => {})
        .then(() => this.photograph(site, "aerial.avif"))
        .catch(() => this.notice("Could not load the full aerial photo. Reload to retry."));
    }
    const opts = { interactive: false };
    this.images = {
      aerial: L.imageOverlay(loaded ? full : site.path + "aerial-small.webp", site.bounds, opts),
      topo: L.imageOverlay(site.path + "relief.webp", site.bounds, opts),
      water: L.imageOverlay(site.path + "water.png", site.bounds, { ...opts, zIndex: 2 }),
    };
    for (const [name, layer] of Object.entries(this.images)) {
      layer.on("load", () => this.invalidate());
      layer.on("error", () => this.notice("Could not load the " + name + " layer. Reload to retry."));
    }
    for (const photo of this.photos.values()) photo.remove();
    this.photos.clear();
    this.city = undefined;
    if (this.in3D) this.terrain!.setSite(site);
    this.setMode(this.mode);
    this.fit();
  }
  /** Show one of the site's aerial photos on the map and in the cameras, once it is ready to draw. */
  async photograph(site: FieldSite, name: string) {
    const photo = new Image();
    photo.src = site.path + name;
    await photo.decode();
    if (this.site !== site) return;
    this.cameraTexture = photo;
    this.images.aerial.setUrl(photo.src);
    this.invalidate();
  }
  setMission(layers: Layers) {
    this.layers = layers;
    this.fit();
  }
  setLayers(layers: Layers) {
    if (this.layers === layers) return;
    this.layers = layers;
    this.invalidate();
  }
  // select | kill | a ZONES key. Drawing a zone takes the drag, so the map does not pan.
  setTool(tool: string) {
    this.tool = tool;
    this.draft = null;
    if ((ZONES as ZoneTable)[tool] || ["area", "priority", "measure"].includes(tool)) this.map.dragging.disable();
    else this.map.dragging.enable();
    this.map.getContainer().classList.toggle("drawing", tool !== "select");
  }
  bindDrawing() {
    const box = this.map.getContainer();
    const local = (ev: MouseEvent) => {
      const ll = this.map.mouseEventToLatLng(ev);
      return this.site.local(ll.lat, ll.lng);
    };
    box.addEventListener("pointerdown", (ev) => {
      if (this.in3D || !this.site || ev.button !== 0) return;
      if (this.tool === "pin") {
        this.onSketch?.("pin", local(ev).map(Math.round));
        return;
      }
      if (!(ZONES as ZoneTable)[this.tool] && !["area", "priority", "measure"].includes(this.tool)) return;
      const [n, e] = local(ev);
      this.draft = { key: this.tool, n, e, r: 0, end: [n, e] };
      box.setPointerCapture(ev.pointerId);
      ev.stopPropagation();
    });
    box.addEventListener("pointermove", (ev) => {
      if (!this.draft) return;
      const [n, e] = local(ev);
      this.draft.end = [n, e];
      this.draft.r = Math.hypot(n - this.draft.n, e - this.draft.e);
      this.invalidate();
    });
    const finish = () => {
      if (!this.draft) return;
      const draft = this.draft;
      this.draft = null;
      this.invalidate();
      if ((ZONES as ZoneTable)[draft.key]) this.onZone?.(draft);
      else this.onSketch?.(draft.key, [draft.n, draft.e, ...draft.end].map(Math.round));
    };
    box.addEventListener("pointerup", finish);
    box.addEventListener("pointercancel", () => {
      this.draft = null;
      this.invalidate();
    });
  }
  localBounds() {
    const bounds = L.latLngBounds(this.site.bounds);
    this.map.setMinZoom(Math.min(18, this.map.getBoundsZoom(bounds, true)));
    this.map.setMaxBounds(bounds);
  }
  setMode(mode: string) {
    if (!this.site) return;
    if (TILES[mode] && this.in3D) this.perspective(false);
    this.mode = mode;
    for (const layer of Object.values(this.images)) layer.remove();
    this.tiles ||= {};
    for (const layer of Object.values(this.tiles)) layer.remove();
    if (TILES[mode]) {
      this.map.setMaxBounds(null);
      this.map.setMinZoom(2);
      if (!this.tiles[mode]) {
        this.tiles[mode] = L.tileLayer(TILES[mode], { maxZoom: 19, className: mode + "-tiles" });
        this.tiles[mode].on("tileerror", () => {
          if (this.mode !== mode) return;
          this.setMode("aerial");
          this.fit();
          this.notice("Online map tiles are unavailable. Showing the local aerial map.");
        });
      }
      this.tiles[mode].addTo(this.map);
    } else {
      this.localBounds();
      this.images[mode].addTo(this.map);
    }
    if (this.flags.water || this.in3D) this.images.water.addTo(this.map).setOpacity(this.flags.water ? 1 : 0);
    document.querySelector<HTMLInputElement>(`input[name="basemap"][value="${mode}"]`)!.checked = true;
    this.updateScale();
    this.sharpen();
    this.invalidate();
  }
  fit() {
    if (!this.site || !this.layers) return;
    let [n0, e0, n1, e1] = this.layers.survey;
    if (this.state?.agents[0]?.deck) {
      n1 = Math.max(n1, this.state.agents[0].deck.n + 100);
      e1 = Math.max(e1, this.state.agents[0].deck.e + 100);
    }
    n0 = Math.min(n0, 0);
    e0 = Math.min(e0, 0);
    n1 = Math.max(n1, 0);
    e1 = Math.max(e1, 0);
    if (this.flags.fence) {
      const r = this.layers.fence;
      n0 = Math.min(n0, -r);
      e0 = Math.min(e0, -r);
      n1 = Math.max(n1, r);
      e1 = Math.max(e1, r);
    }
    const size = this.map.getSize();
    const px = Math.min(68, size.x * 0.12),
      py = Math.min(60, size.y * 0.16);
    this.map.fitBounds([this.site.latLng(n0, e0), this.site.latLng(n1, e1)], {
      paddingTopLeft: [this.command && innerWidth > 850 ? Math.min(220, size.x * 0.28) : px, py],
      paddingBottomRight: [px, py],
      animate: false,
    });
    this.invalidate();
  }
  perspective(on: boolean) {
    if (!this.site || this.in3D === on) return;
    if (on) {
      try {
        this.terrain ||= new TerrainView(this.canvas);
        this.terrain.setSite(this.site);
      } catch (_) {
        this.notice("3D terrain needs WebGL. The 2D map is available.");
        return;
      }
      if (!this.images[this.mode]) {
        this.setMode("aerial");
        this.fit();
      }
      this.images.water.addTo(this.map).setOpacity(this.flags.water ? 1 : 0);
    }
    this.in3D = on;
    this.canvas.hidden = !on;
    if (!on) this.cityCanvas.hidden = true;
    this.map.getContainer().setAttribute("aria-hidden", String(on));
    this.map.getContainer().tabIndex = on ? -1 : 0;
    $("flat").setAttribute("aria-pressed", String(!on));
    $("relief").setAttribute("aria-pressed", String(on));
    this.updateScale();
    this.sharpen();
    this.invalidate();
  }
  /** What 3D shows: the city on the aerial map once it has loaded, else the plain terrain. */
  get scene(): TerrainView | CityView {
    const world = this.mode === "aerial" ? cityWorld(this.site, () => this.invalidate()) : undefined;
    if (!world?.ready) return this.terrain!;
    if (this.city?.world !== world || this.city.site !== this.site) {
      const { bearing, pitch } = this.city ?? this.terrain!;
      this.city = Object.assign(new CityView(world), { bearing, pitch });
    }
    return this.city;
  }
  /** Lay the city's 1 m photos over the 5 m field photo where the 2D map is zoomed in. */
  sharpen() {
    const { city } = this.site ?? {};
    if (!city || this.in3D || this.mode !== "aerial" || this.map.getZoom() < 15) {
      for (const photo of this.photos.values()) photo.remove();
      return;
    }
    const view = this.map.getBounds().pad(0.2);
    for (const { name, read, box: [south, west, north, east] } of city.photos()) {
      const bounds = L.latLngBounds(this.site.latLng(south, west), this.site.latLng(north, east));
      if (!view.intersects(bounds)) continue;
      if (!this.photos.has(name)) {
        const empty = L.imageOverlay("data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==", bounds, { interactive: false });
        this.photos.set(name, empty);
        read().then(
          (blob) => empty.setUrl(URL.createObjectURL(blob)),
          () => (empty.remove(), this.photos.delete(name)) // and then it is asked for again
        );
      }
      const photo = this.photos.get(name)!;
      if (!this.map.hasLayer(photo)) photo.addTo(this.map);
    }
  }
  notice(message: string) {
    const el = $("map-notice");
    el.textContent = message;
    el.hidden = false;
    clearTimeout(this.noticeTimer);
    this.noticeTimer = setTimeout(() => {
      el.hidden = true;
    }, 5000);
  }
  updateScale() {
    if (!this.site) return;
    const center = this.map.getCenter();
    this.pixelScale =
      (256 * 2 ** this.map.getZoom()) / (40075016.6856 * Math.cos((center.lat * Math.PI) / 180));
    const scale = metricStep(88 / this.pixelScale);
    $("scale-text").textContent = scale < 1000 ? scale + " m" : scale / 1000 + " km";
    $("scale-bar").style.width = scale * this.pixelScale + "px";
    const grid = this.flags.grid ? ` · ${this.gridSize()} m grid` : "";
    const caption: Record<string, string> = { aerial: "Aerial imagery", topo: "Relief · 20 m contours", street: "OpenStreetMap", dark: "Dark streets" };
    $("map-source").textContent = caption[this.mode] + (this.in3D ? " · 3D" : "") + grid;
    $("height-key").hidden = this.mode !== "topo";
    $("low-height").textContent = this.site.meta.minM + " m";
    $("high-height").textContent = this.site.meta.maxM + " m";
    const credits = [attribution[this.mode]];
    if (this.in3D && this.mode !== "topo") credits.push(attribution.topo);
    if (this.flags.water || this.mode === "topo") credits.push(attribution.water);
    if (!this.cityCanvas.hidden) credits.push(attribution.city);
    $("map-credit").innerHTML = credits.join(" · ");
  }
  gridSize() {
    return Math.max(25, metricStep(130 / this.pixelScale));
  }
  bindControls() {
    const menu = $("layer-menu"),
      button = $("layers-button");
    const closeMenu = () => {
      menu.hidden = true;
      button.setAttribute("aria-expanded", "false");
    };
    button.onclick = () => {
      menu.hidden = !menu.hidden;
      button.setAttribute("aria-expanded", String(!menu.hidden));
    };
    document.addEventListener("pointerdown", (e) => {
      if (!menu.hidden && !menu.contains(e.target as Node) && !button.contains(e.target as Node)) closeMenu();
    });
    document
      .querySelectorAll<HTMLInputElement>("input[name=basemap]")
      .forEach((el) => (el.onchange = () => this.setMode(el.value)));
    document.querySelectorAll<HTMLInputElement>("[data-layer]").forEach(
      (el) =>
        (el.onchange = () => {
          this.flags[el.dataset.layer!] = el.checked;
          if (el.dataset.layer === "water") this.setMode(this.mode);
          if (el.dataset.layer === "fence") this.fit();
          this.updateScale();
          this.invalidate();
        })
    );
    $("flat").onclick = () => this.perspective(false);
    $("relief").onclick = () => this.perspective(true);
    $("zoom-in").onclick = () => this.map.zoomIn(0.5, { animate: false });
    $("zoom-out").onclick = () => this.map.zoomOut(0.5, { animate: false });
    $("fit").onclick = () => this.fit();
    $("north").onclick = () => {
      if (this.in3D) this.scene.bearing = 0;
      this.invalidate();
    };
    const expand = () => {
      const expanded = $("mission").classList.toggle("expanded");
      $("expand").setAttribute("aria-pressed", String(expanded));
      const label = expanded ? "Restore map size" : "Expand mission map";
      $("expand").setAttribute("aria-label", label);
      $("expand").title = label;
    };
    $("expand").onclick = expand;
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (!menu.hidden) {
        closeMenu();
        button.focus();
      } else if ($("mission").classList.contains("expanded")) {
        expand();
        $("expand").focus();
      }
    });
    const orbit = (dx: number, dy: number) => {
      const { scene } = this;
      scene.bearing = (scene.bearing + dx + 360) % 360;
      scene.pitch = Math.max(20, Math.min(78, scene.pitch + dy));
      this.invalidate();
    };
    let drag: { x: number; y: number; travel: number } | null | undefined;
    this.canvas.onpointerdown = (e) => {
      drag = { x: e.clientX, y: e.clientY, travel: 0 };
      this.canvas.setPointerCapture(e.pointerId);
    };
    this.canvas.onpointermove = (e) => {
      if (!drag) return;
      const x = e.clientX - drag.x,
        y = e.clientY - drag.y;
      drag.travel += Math.abs(x) + Math.abs(y);
      orbit(x * 0.35, y * 0.2);
      drag.x = e.clientX;
      drag.y = e.clientY;
    };
    this.canvas.onpointerup = (e) => {
      if (drag && drag.travel < 5) {
        const r = this.canvas.getBoundingClientRect();
        this.pick(e.clientX - r.left, e.clientY - r.top);
      }
      drag = null;
    };
    this.canvas.onpointercancel = () => {
      drag = null;
    };
    this.canvas.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        this.map.setZoom(this.map.getZoom() - Math.sign(e.deltaY) * 0.25);
      },
      { passive: false }
    );
    this.canvas.onkeydown = (e) => {
      const dirs: Record<string, [number, number]> = { ArrowLeft: [-8, 0], ArrowRight: [8, 0], ArrowUp: [0, 5], ArrowDown: [0, -5] };
      if (dirs[e.key]) {
        e.preventDefault();
        orbit(...dirs[e.key]);
      }
      if (["+", "=", "-"].includes(e.key)) {
        e.preventDefault();
        this.map.setZoom(this.map.getZoom() + (e.key === "-" ? -0.5 : 0.5));
      }
    };
    this.canvas.addEventListener("webglcontextlost", (e) => {
      e.preventDefault();
      this.perspective(false);
      this.notice("3D graphics were interrupted. Showing the 2D map.");
    });
    this.canvas.addEventListener("webglcontextrestored", () => {
      this.terrain = null;
    });
  }
  pick(x: number, y: number) {
    if (this.tool === "select" && !this.planning && this.flags.rescue) {
      const rescue = this.rescueHits?.findLast(
        (h) => Math.hypot(h.x - x, h.y - y) <= 9 ||
          (h.w && x >= h.left && x <= h.left + h.w && y >= h.top && y <= h.top + 18)
      );
      if (rescue) return this.onRescue?.(rescue.id);
    }
    const hit = this.hits.findLast(
      (p) =>
        Math.hypot(p.x - x, p.y - y) < 17 || (x >= p.left && x <= p.left + p.w && y >= p.top && y <= p.top + 18)
    );
    if (!hit) return;
    if (this.tool === "kill") this.onKill?.(hit.i);
    else this.selectAircraft(hit.i);
  }
  update(state: MapState, samples: TrackPoint[][], selected: number) {
    this.state = state;
    this.samples = samples;
    this.selected = selected;
    this.queue();
  }
  invalidate() {
    this.dirty = true;
    this.queue();
  }
  queue() {
    if (!this.pending)
      this.pending = requestAnimationFrame(() => {
        this.pending = 0;
        this.draw();
      });
  }
  /** Whether an aircraft is more than 8 m above the ground, where its landing gear is stowed. */
  airborne([n, e, alt]: number[]) {
    const base = this.site.baseHeight;
    return alt + base - (this.plan.grid ? (this.site.ground(n, e) ?? base) : base) > 8;
  }
  position(n: number, e: number, altitude?: number): [number, number] {
    if (this.in3D) return this.scene.project(n, e, altitude ?? this.site.ground(n, e) ?? this.site.baseHeight);
    const p = this.map.latLngToContainerPoint(this.site.latLng(n, e));
    return [p.x, p.y];
  }
  path(points: number[][], close = false) {
    const ctx = this.ctx;
    ctx.beginPath();
    points.forEach(([n, e, z], i) => {
      const [x, y] = this.position(n, e, z);
      if (i) ctx.lineTo(x, y);
      else ctx.moveTo(x, y);
    });
    if (close) ctx.closePath();
  }
  groundLine(a: number[], b: number[]) {
    const segments = this.in3D ? Math.max(1, Math.ceil(Math.hypot(a[0] - b[0], a[1] - b[1]) / 40)) : 1;
    return Array.from({ length: segments + 1 }, (_, i) => [
      a[0] + ((b[0] - a[0]) * i) / segments,
      a[1] + ((b[1] - a[1]) * i) / segments,
    ]);
  }
  drawGround() {
    const ctx = this.ctx,
      layers = this.layers;
    if (this.flags.grid && this.pixelScale > 0.012) {
      const step = this.gridSize();
      const [sn, we] = this.site.local(...this.site.bounds[0]),
        [no, ea] = this.site.local(...this.site.bounds[1]);
      ctx.strokeStyle = "#ecf0dd65";
      ctx.lineWidth = 0.8;
      for (let e = Math.ceil(we / step) * step; e <= ea; e += step) {
        this.path(this.groundLine([sn, e], [no, e]));
        ctx.stroke();
      }
      for (let n = Math.ceil(sn / step) * step; n <= no; n += step) {
        this.path(this.groundLine([n, we], [n, ea]));
        ctx.stroke();
      }
    }
    if (this.flags.fence) {
      this.path(
        Array.from({ length: 120 }, (_, i) => [
          layers.fence * Math.cos((i * Math.PI) / 60),
          layers.fence * Math.sin((i * Math.PI) / 60),
        ]),
        true
      );
      ctx.strokeStyle = "#ffaf85";
      ctx.lineWidth = 2;
      ctx.setLineDash([7, 6]);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    this.drawZones();
    if (!this.flags.lanes || this.pixelScale < 0.025) return;
    const [n0, e0, n1, e1] = layers.survey;
    const corners = [
      [n0, e0],
      [n1, e0],
      [n1, e1],
      [n0, e1],
    ];
    this.path(
      corners.flatMap((p, i) => this.groundLine(p, corners[(i + 1) % 4])),
      true
    );
    ctx.fillStyle = "#ffe4a310";
    ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = "#fff1d5ca";
    ctx.stroke();
    for (const [i, l] of layers.lanes.entries()) {
      const [owner, done] = this.state.lanes[i] || [-1, -1];
      const a = l.slice(0, 2) as [number, number],
        b = l.slice(2, 4) as [number, number];
      this.path(this.groundLine(a, b));
      const ink = colors[(done >= 0 ? done : owner) % colors.length] || "#efead9";
      if (this.planning && this.plan.skill === "survey") {
        ctx.save();
        const radius = this.plan.alt * Math.tan((40 * Math.PI) / 180) * this.visibility;
        this.path(
          [
            [a[0], a[1] - radius],
            [b[0], b[1] - radius],
            [b[0], b[1] + radius],
            [a[0], a[1] + radius],
          ],
          true
        );
        ctx.fillStyle = "#7cd8d426";
        ctx.fill();
        ctx.restore();
        this.path(this.groundLine(a, b));
      }
      ctx.setLineDash(done >= 0 ? [] : this.command ? [3, 5] : [6, 5]);
      ctx.strokeStyle = ink;
      ctx.lineWidth = done >= 0 ? 2.3 : 1.6;
      ctx.stroke();
      ctx.setLineDash([]);
      if (this.command && this.pixelScale > 0.06) {
        const [x, y] = this.position(...a);
        ctx.fillStyle = "#050506";
        ctx.strokeStyle = done >= 0 ? "#eaeaea" : "#eaeaea90";
        ctx.lineWidth = 1;
        ctx.fillRect(x - 9, y - 7, 18, 14);
        ctx.strokeRect(x - 8.5, y - 6.5, 17, 13);
        ctx.font = '500 9px "IBM Plex Mono", monospace';
        ctx.fillStyle = "#eaeaea";
        ctx.textAlign = "center";
        ctx.fillText("L" + (i + 1), x, y + 3);
        ctx.textAlign = "start";
      } else if (this.pixelScale > 0.18)
        for (const p of [a, b]) {
          const [x, y] = this.position(...p);
          ctx.beginPath();
          ctx.arc(x, y, 2.7, 0, Math.PI * 2);
          ctx.fillStyle = "#263332";
          ctx.fill();
          ctx.strokeStyle = "#e5e6c9";
          ctx.lineWidth = 1;
          ctx.stroke();
        }
    }
  }
  circle(n: number, e: number, r: number) {
    this.path(
      Array.from({ length: 72 }, (_, i) => [
        n + r * Math.cos((i * Math.PI) / 36),
        e + r * Math.sin((i * Math.PI) / 36),
      ]),
      true
    );
  }
  drawZones() {
    const ctx = this.ctx,
      t = this.state.t;
    const zones: { key: string; z: Zone; n: number; e: number; r: number; on: boolean; draft?: boolean }[] = (
      Object.entries(ZONES) as [ZoneKey, Zone][]
    ).flatMap(([key, z]) =>
      (this.layers[key] || []).map(([n, e, r, from, until]) => ({
        key,
        z,
        n,
        e,
        r,
        on: t >= from && (until === null || t < until),
      }))
    );
    if (this.draft && (ZONES as ZoneTable)[this.draft.key])
      zones.push({ key: this.draft.key, z: (ZONES as ZoneTable)[this.draft.key]!, ...(this.draft as Omit<Draft, "key">), on: true, draft: true });
    else if (this.draft) drawRect(this, [this.draft.n, this.draft.e, ...this.draft.end], this.draft.key);
    for (const { key, z, n, e, r, on, draft } of zones) {
      if (r <= 0) continue;
      this.circle(n, e, r);
      ctx.globalAlpha = on ? 0.2 : 0.07;
      ctx.fillStyle = z.color;
      if (this.command && key === "no_fly_zones") {
        ctx.globalAlpha = on ? 0.55 : 0.2;
        ctx.fillStyle = (this.hatch ||= hatch(z.color));
      }
      ctx.fill();
      ctx.globalAlpha = on ? 0.95 : 0.4;
      ctx.strokeStyle = z.color;
      ctx.lineWidth = 2;
      ctx.setLineDash(draft || key === "comm_jammers" ? [6, 5] : []);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
      const [x, y] = this.position(n, e);
      const size = r >= 1000 ? (r / 1000).toFixed(2) + " km" : Math.round(r) + " m";
      const label = draft
        ? z.label + " · " + size
        : this.command
          ? TACTICAL[key] + " · R " + size.toUpperCase() + (on ? "" : " · OFF")
          : z.label + (on ? "" : " · off");
      this.tag(label, x - 34, y - 9, z.color);
    }
  }
  tag(text: string, x: number, y: number, color: string) {
    const ctx = this.ctx;
    ctx.font = '500 10px "IBM Plex Mono", monospace';
    const w = Math.ceil(ctx.measureText(text).width) + 12;
    ctx.fillStyle = "#172022ed";
    ctx.fillRect(x, y, w, 18);
    ctx.fillStyle = color;
    ctx.fillText(text, x + 6, y + 12.5);
    return w;
  }
  drawAircraft() {
    const ctx = this.ctx,
      base = this.site.baseHeight;
    const [bx, by] = this.position(0, 0, base);
    if (this.flags.tracks)
      this.samples.forEach((samples, i) => {
        const recent = samples.slice(-720);
        ctx.beginPath();
        for (const [j, p] of recent.entries()) {
          const [x, y] = this.position(p.n, p.e, base + p.alt);
          if (!j || p.lost || recent[j - 1].lost) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = "#101a20c9";
        ctx.lineWidth = 4;
        ctx.stroke();
        ctx.strokeStyle = colors[i % colors.length];
        ctx.lineWidth = 2;
        ctx.stroke();
      });
    ctx.fillStyle = "#173630";
    ctx.strokeStyle = "#a8e8cf";
    ctx.lineWidth = 1.6;
    ctx.fillRect(bx - 8, by - 8, 16, 16);
    ctx.strokeRect(bx - 8, by - 8, 16, 16);
    ctx.font = "600 11px Barlow, sans-serif";
    ctx.fillStyle = "#c8f6dc";
    ctx.fillText("H", bx - 3.7, by + 4);
    this.tag("BASE", bx - 20, by + 12, "#bbf2d5");
    this.hits = [];
    const order = this.state.agents
      .map((_, i) => i)
      .filter((i) => i !== this.selected)
      .concat(this.selected);
    for (const i of order) {
      const a = this.state.agents[i],
        color = colors[i % colors.length];
      const [n, e, alt] = a.p,
        z = base + alt,
        [x, y] = this.position(n, e, z);
      if (x < -50 || y < -30 || x > this.w + 50 || y > this.h + 30) continue;
      if (this.in3D) {
        const [gx, gy] = this.position(n, e);
        ctx.strokeStyle = color;
        ctx.lineWidth = 1;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(gx, gy);
        ctx.lineTo(x, y);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      const active = i === this.selected;
      if (a.lost) {
        const down = a.outcome === "shot_down";
        ctx.save();
        ctx.strokeStyle = down ? "#ff3b30" : "#ff9781";
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(x - 6, y - 6);
        ctx.lineTo(x + 6, y + 6);
        ctx.moveTo(x - 6, y + 6);
        ctx.lineTo(x + 6, y - 6);
        ctx.stroke();
        ctx.restore();
        const left = x + 11,
          top = y - 9,
          w = this.tag(callsign(i) + (down ? "  DOWN" : "  LAST"), left, top, down ? "#ff3b30" : "#ffac91");
        this.hits.push({ i, x, y, left, top, w });
        continue;
      }
      if (this.flags.confidence) drawUncertainty(this, a, z);
      const [tx, ty] = this.position(n + a.v[0] * 8, e + a.v[1] * 8, z);
      ctx.save();
      ctx.translate(x, y);
      if (active) {
        ctx.beginPath();
        ctx.arc(0, 0, 14, 0, 2 * Math.PI);
        ctx.strokeStyle = color;
        ctx.fillStyle = "#172022a3";
        ctx.lineWidth = 1;
        ctx.fill();
        ctx.stroke();
      }
      if (!this.in3D || !mapModel(ctx, a, 0, 0, this.state.t, this.scene, active, this.airborne(a.p))) {
        ctx.rotate(Math.hypot(...a.v) > 0.45 ? Math.atan2(tx - x, y - ty) : 0);
        ctx.beginPath();
        ctx.moveTo(0, -10);
        ctx.lineTo(7, 8);
        ctx.lineTo(0, 4);
        ctx.lineTo(-7, 8);
        ctx.closePath();
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#182023";
        ctx.fillStyle = color;
        ctx.fill();
        ctx.stroke();
      }
      ctx.restore();
      let left = x + (this.in3D ? 30 : 14);
      let top = y - 10;
      const expanded = this.labels && active && this.w > 560;
      if (expanded) {
        top = Math.max(6, top - 58);
        if (x > 140 && x < this.w / 2 + 55) left = x - 129;
        if (left + 122 > this.w) left = x - 129;
      }
      while (this.hits.some((h) => Math.abs(left - h.left) < 60 && Math.abs(top - h.top) < 19)) top += 19;
      const w = this.tag(callsign(i), left, top, color);
      if (expanded) {
        ctx.strokeStyle = color;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x + (left < x ? -9 : 9), y - 8);
        ctx.lineTo(left + (left < x ? 106 : 0), top + 36);
        ctx.stroke();
        this.tag(
          Math.round(alt) + " m  ·  " + Math.hypot(...a.v).toFixed(1) + " m/s",
          left,
          top + 18,
          "#f9fbff"
        );
      }
      this.hits.push({ i, x, y, left, top, w });
    }
  }
  draw() {
    if (!this.site || !this.layers || !this.state) return;
    const { width: w, height: h } = this.overlay.getBoundingClientRect();
    if (!w || !h) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    this.w = w;
    this.h = h;
    for (const el of [this.overlay, this.canvas]) {
      if (el.width !== Math.round(w * dpr) || el.height !== Math.round(h * dpr)) {
        el.width = Math.round(w * dpr);
        el.height = Math.round(h * dpr);
        this.dirty = true;
      }
    }
    // The city's streets move with the flight's clock.
    if (this.in3D && this.cityCanvas.hidden === false && this.city?.world.beam.clock !== this.state.t) this.dirty = true;
    if (this.in3D && this.dirty) {
      const center = this.map.getCenter(),
        [n, e] = this.site.local(center.lat, center.lng);
      const { scene } = this;
      if (this.cityCanvas.hidden !== (scene !== this.city)) {
        this.cityCanvas.hidden = scene !== this.city;
        this.updateScale();
      }
      scene.camera(n, e, this.pixelScale, w, h);
      if (scene === this.city) {
        if (this.cityCanvas.width !== this.canvas.width || this.cityCanvas.height !== this.canvas.height)
          [this.cityCanvas.width, this.cityCanvas.height] = [this.canvas.width, this.canvas.height];
        this.city.world.light(this.plan?.weather === "night" ? 20 : 15, this.state.t);
        this.city.draw(this.cityCanvas.getContext("2d")!);
      } else this.terrain!.draw(this.images[this.mode].getElement()!, this.images.water.getElement()!, this.flags.water);
    }
    $("north").querySelector("i")!.style.transform = `rotate(${this.in3D ? -this.scene.bearing : 0}deg)`;
    this.dirty = false;
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.ctx.clearRect(0, 0, w, h);
    const tactical = this.command && !this.in3D && !this.planning;
    if (tactical && this.flags.mgrs) drawGrid(this);
    drawExercise(this);
    this.drawGround();
    if (tactical && this.flags.rings) drawRings(this);
    if (tactical) drawTracks(this);
    else if (!this.planning) this.drawAircraft();
    this.rescueHits = !this.planning && this.flags.rescue && this.state.rescue?.length
      ? drawRescue(this, this.state.rescue) : [];
  }
}

// Diagonal hatching for no-fly zones, as aeronautical charts draw restricted airspace.
function hatch(color: string) {
  const tile = document.createElement("canvas");
  tile.width = tile.height = 10;
  const c = tile.getContext("2d")!;
  c.strokeStyle = color;
  c.lineWidth = 1.2;
  c.beginPath();
  c.moveTo(0, 10);
  c.lineTo(10, 0);
  c.stroke();
  return c.createPattern(tile, "repeat")!; // null only for an empty canvas
}
