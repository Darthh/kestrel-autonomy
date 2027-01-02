// Everyone else over the city: the people on this server of KestrelBeam (worker/beam.ts passes on where
// they fly) and the two AI pilots (beam-tours.ts). Draws their aircraft, their names and the list of them.
import { accounts, onSignedIn } from "../account.ts";
import { Craft, Flight } from "./beam-flight.ts";
import type { World } from "./beam-flight.ts";
import { project } from "./beam-labels.ts";
import type { BeamScene, Shot } from "./beam-scene.ts";
import { tours } from "./beam-tours.ts";
import type { Tour } from "./beam-tours.ts";
import type { How } from "./beam-tankers.ts";
import { names } from "./jets.ts";

/** x, y, z, yaw, pitch, roll */
type Place = number[];
/** ms between two reports of one's own place. */
const EVERY = 100,
  /** ms that others are shown late, so that the next report is there to fly towards. */
  LATE = 220,
  /** ms without a report, after which someone is no longer shown. */
  GONE = 6000,
  /** ms without a word from the server, not even a pong, after which the connection is dead. */
  SILENT = 65_000;

/** Where someone was, by the reports so far. */
export class Track {
  reports: { t: number; place: Place }[] = [];
  /** ms from the sender's clock to ours, by the quickest report. */
  lag = Infinity;
  heard = 0;
  add(t: number, place: Place, now: number) {
    if (t <= (this.reports.at(-1)?.t ?? -Infinity)) return;
    this.heard = now;
    this.lag = Math.min(this.lag + 0.05, now - t); // it may grow a little: no two clocks run alike
    this.reports.push({ t, place });
    if (this.reports.length > 12) this.reports.shift();
  }
  at(now: number): Place | null {
    const { reports } = this;
    if (!reports.length || now - this.heard > GONE) return null;
    const t = now - this.lag - LATE;
    let k = reports.findIndex((r) => r.t > t);
    if (k === 0) return reports[0].place;
    if (k < 0) k = reports.length - 1; // the next report is late: fly on for a moment
    const [a, b] = [reports[Math.max(0, k - 1)], reports[k]],
      share = a === b ? 1 : Math.min((t - a.t) / (b.t - a.t), 1 + 300 / (b.t - a.t));
    // Someone who began again elsewhere does not fly there. The fastest jet makes 42 m a ms at 50 times its speed.
    if (Math.hypot(...[0, 1, 2].map((i) => b.place[i] - a.place[i])) > 60 + 45 * (b.t - a.t)) return share < 1 ? a.place : b.place;
    return a.place.map((v, i) => v + (b.place[i] - v) * share);
  }
}

interface Pilot {
  id: number;
  name: string;
  tour?: Tour;
  track: Track | null;
  /** What it flies, or "" for someone who only looks round. */
  aircraft: string;
  /** Null while it is not in the air. */
  flight: Flight | null;
  craft: Craft | null;
  tag: HTMLButtonElement;
}
/** What the server says, besides where people are. */
interface News {
  you?: number;
  name?: string;
  server?: string;
  places?: number;
  people?: { id: number; name: string }[];
  join?: number;
  leave?: number;
  /** Where a bomb has gone off, and on joining all of the last minutes, each with how many ms ago. */
  hit?: Flight["p"];
  hits?: [...Flight["p"], number][];
  /** A tanker that someone hit and with what, who it was, and what oil costs now. On joining, the price and all that were hit lately, each
   *  with how many ms ago. */
  sunk?: [id: number, how: How];
  price?: number;
  by?: string;
  oil?: { price: number; sunk: [id: number, ago: number][] };
}

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;

export class People {
  pilots = new Map<number, Pilot>();
  /** Whose aircraft the map's camera goes with. */
  followed: Pilot | null = null;
  declare scene: BeamScene;
  declare world: World;
  declare area: string;
  declare go: (place: Flight["p"], away: number) => void;
  me: { name: string; server: string; places: number } | null = null;
  account = false;
  socket: WebSocket | null = null;
  /** Whether the page is in sight, and with it the wish for a place. */
  wanted = false;
  tries = 0;
  again = 0;
  dead = 0;
  told = "";
  sent = 0;
  listed = "";
  /** Somebody's bomb has gone off, so many ms ago. */
  struck: (at: Flight["p"], ago: number) => void = () => {};
  /** Somebody, maybe oneself, has hit a tanker. And how things stood with the oil when one came. */
  sunk: (id: number, how: How, price: number, by: string) => void = () => {};
  oil: (price: number, sunk: [id: number, ago: number][]) => void = () => {};

  /** `spot` places a landmark on the map, and `go` moves the map's camera to someone. */
  constructor(scene: BeamScene, world: World, area: string, spot: (landmark: string) => [number, number] | null, go: People["go"]) {
    Object.assign(this, { scene, world, area, go });
    tours(spot, Date.now()).forEach((tour, i) => {
      const pilot = this.add(-1 - i, tour.name);
      pilot.tour = tour;
      pilot.aircraft = tour.style.aircraft;
    });
    $("people").hidden = false;
    void this.meet();
  }

  // --- the server

  async meet() {
    this.list();
    const state = await accounts();
    if (!state) return; // a mirror or a local copy, which has no server
    this.account = Boolean(state.username);
    let away = 0,
      inView = true;
    const look = () => {
      clearTimeout(away);
      if (inView && !document.hidden) {
        this.wanted = true;
        this.open();
      } else away = window.setTimeout(() => ((this.wanted = false), this.socket?.close()), 30_000); // the place is for someone who looks
    };
    document.addEventListener("visibilitychange", look);
    // Also when the station shows another of its views.
    new IntersectionObserver(([entry]) => ((inView = entry.isIntersecting), look())).observe($("city"));
    setInterval(() => this.socket?.readyState === 1 && this.socket.send("ping"), 30_000);
    onSignedIn(() => {
      this.account = true;
      this.tries = 0;
      this.socket?.close(); // and come back under the new name
    });
  }
  open() {
    clearTimeout(this.again);
    if (this.socket || !this.wanted) return;
    const socket = (this.socket = new WebSocket(`${location.origin.replace(/^http/, "ws")}/api/beam?area=${this.area}`));
    const alive = () => {
      clearTimeout(this.dead);
      this.dead = window.setTimeout(() => socket.close(), SILENT);
    };
    alive();
    socket.onmessage = ({ data }) => {
      alive();
      if (data !== "pong") this.hear(JSON.parse(data as string) as News | [number, ...unknown[]], performance.now());
    };
    socket.onclose = () => {
      this.socket = this.me = null;
      for (const pilot of [...this.pilots.values()]) if (!pilot.tour) this.remove(pilot);
      // A new version of the site closes every connection at once: do not all come back together.
      if (this.wanted) this.again = window.setTimeout(() => this.open(), Math.min(60_000, 500 * 2 ** this.tries++) * (0.5 + Math.random()));
    };
  }
  hear(news: News | [number, ...unknown[]], now: number) {
    if (Array.isArray(news)) {
      const [id, aircraft, t, ...place] = news as [number, string?, number?, ...number[]],
        pilot = this.pilots.get(id);
      if (!pilot) return;
      if (!aircraft || !Object.hasOwn(names, aircraft)) {
        pilot.aircraft = "";
        pilot.track = null;
        return;
      }
      if (pilot.aircraft !== aircraft) pilot.track = null;
      pilot.aircraft = aircraft;
      (pilot.track ??= new Track()).add(t!, place, now);
    } else if (news.you) {
      this.tries = 0;
      this.told = "";
      this.me = { name: news.name!, server: news.server!, places: news.places! };
      for (const { id, name } of news.people!) this.add(id, name);
      for (const [x, y, z, ago] of news.hits ?? []) this.struck([x, y, z], ago);
      if (news.oil) this.oil(news.oil.price, news.oil.sunk);
    } else if (news.hit) this.struck(news.hit, 0);
    else if (news.sunk) this.sunk(...news.sunk, news.price!, news.by!);
    else if (news.join) {
      this.add(news.join, news.name!);
      this.sent = -Infinity; // they have not heard where one is
    } else if (news.leave && this.pilots.has(news.leave)) this.remove(this.pilots.get(news.leave)!);
  }
  /** Tell the others, if there are any, where one flies, or that one does not. */
  report(flight: Flight | null, now: number) {
    if (!this.me || this.socket?.readyState !== 1 || [...this.pilots.values()].every((p) => p.tour)) return;
    if (!flight) {
      if (this.told) this.socket.send("[]");
      this.told = "";
      return;
    }
    if (now - this.sent < EVERY) return;
    const place = [...flight.p.map((v) => v.toFixed(2)), ...[flight.yaw, flight.pitch, flight.roll].map((v) => v.toFixed(3))].map(Number),
      here = flight.id + place;
    if (here === this.told && now - this.sent < 2000) return; // within GONE, though one stands still
    this.told = here;
    this.sent = now;
    this.socket.send(JSON.stringify([flight.id, Math.round(now), ...place]));
  }

  /** Tell the others where one's bomb has gone off. The server remembers it for who comes later. */
  strike(at: Flight["p"]) {
    if (this.socket?.readyState === 1) this.socket.send(JSON.stringify({ hit: at.map((v) => Number(v.toFixed(2))) }));
  }

  /** Tell the server that one has hit a tanker. False where there is none to tell. */
  sink(id: number, how: How) {
    if (!this.me || this.socket?.readyState !== 1) return false;
    this.socket.send(JSON.stringify({ sink: [id, how] }));
    return true;
  }

  add(id: number, name: string) {
    const tag = document.createElement("button"),
      away = document.createElement("small");
    tag.type = "button";
    tag.append(name, away);
    tag.style.visibility = "hidden";
    const pilot: Pilot = { id, name, track: null, aircraft: "", flight: null, craft: null, tag };
    tag.onclick = () => this.follow(pilot);
    $("pilots").append(tag);
    this.pilots.set(id, pilot);
    return pilot;
  }
  remove(pilot: Pilot) {
    pilot.craft?.drop();
    pilot.tag.remove();
    this.pilots.delete(pilot.id);
    if (this.followed === pilot) this.followed = null;
  }
  follow(pilot: Pilot) {
    if (!pilot.flight) return;
    this.go(pilot.flight.p, Math.max(45, pilot.flight.size * 9));
    this.followed = pilot;
  }

  // --- the picture

  /** Move everyone to where they are now. The AI pilots rest with the traffic. */
  move(now: number, dt: number, traffic: boolean) {
    for (const pilot of this.pilots.values()) {
      const { tour, track, aircraft } = pilot;
      let place: { p: Flight["p"]; yaw: number; pitch: number; roll: number } | null = null;
      if (tour) place = traffic ? tour.pose(performance.timeOrigin + now, this.world, dt) : null;
      else if (track) {
        const [x, y, z, yaw, pitch, roll] = track.at(now) ?? [];
        if (x !== undefined) place = { p: [x, y, z], yaw, pitch, roll };
      }
      if (!place) {
        pilot.flight = null;
        if (this.followed === pilot) this.followed = null;
        continue;
      }
      if (pilot.flight?.id !== aircraft) pilot.flight = new Flight(aircraft, this.world, [0, 0], 0);
      // Nobody sends the throttle: how fast someone goes says enough for the jet behind.
      const { flight } = pilot,
        speed = Math.hypot(...place.p.map((v, i) => v - flight.p[i])) / Math.max(dt, 0.001);
      flight.throttle += (Math.max(0, Math.min(1, (speed - flight.slow) / (flight.top - flight.slow))) - flight.throttle) * Math.min(1, dt * 2);
      Object.assign(flight, place);
      pilot.flight.live(dt);
    }
    this.list();
  }
  /** Put the names over the aircraft in this shot. True while one is near enough to be drawn. */
  show(shot: Shot, width: number, height: number) {
    let near = false;
    for (const pilot of this.pilots.values()) {
      const { flight, tag, aircraft } = pilot;
      const away = flight ? Math.hypot(...flight.p.map((v, i) => v - shot.eye[i])) : Infinity,
        drawn = !!flight && away < flight.size * 900; // smaller than a pixel from further off
      near ||= drawn;
      if (drawn) {
        const craft = (pilot.craft ??= new Craft(this.scene));
        if (craft.id !== aircraft)
          craft.load(aircraft).catch((error) => {
            console.warn(error);
            setTimeout(() => craft.id === aircraft && (craft.id = ""), 5000); // then it is asked for again
          });
      }
      if (pilot.craft) pilot.craft.flight = drawn ? flight : null;
      let visible = false;
      if (flight) {
        const { u, v, z } = project(shot, [flight.p[0], flight.p[1], flight.p[2] + flight.size * 0.4]);
        visible = z > 1 && u > -0.05 && u < 1.05 && v > 0 && v < 1.05;
        if (visible) {
          tag.style.transform = `translate(${(u * width).toFixed(1)}px,${(v * height).toFixed(1)}px) translate(-50%,-100%)`;
          const far = away < 500 ? "" : away < 10_000 ? `${(away / 1000).toFixed(1)} km` : `${Math.round(away / 1000)} km`;
          if (tag.lastChild!.textContent !== far) tag.lastChild!.textContent = far;
        }
      }
      tag.style.visibility = visible ? "visible" : "hidden";
    }
    return near;
  }

  /** Who is here, whenever that changes. */
  list() {
    const { me } = this,
      all = [...this.pilots.values()],
      others = all.filter((p) => !p.tour);
    const now = JSON.stringify([me, this.account, all.map((p) => [p.id, p.name, p.flight?.id])]);
    if (now === this.listed) return;
    this.listed = now;
    $("server").textContent = me ? `Server ${me.server} · ${all.length + 1}/${me.places}` : "Pilots";
    const row = (name: string, does: string, pilot?: Pilot) => {
      const item = document.createElement("li"),
        who = document.createElement(pilot?.flight ? "button" : "span"),
        what = document.createElement("small");
      who.textContent = name;
      what.textContent = does;
      if (pilot?.flight) {
        (who as HTMLButtonElement).type = "button";
        who.title = "Go there";
        who.onclick = () => this.follow(pilot);
      }
      item.append(who, what);
      return item;
    };
    const doing = (p: Pilot) => p.flight ? names[p.flight.id] : p.tour ? "resting" : "looking round";
    $("roster").replaceChildren(...(me ? [row(me.name, "you")] : []), ...[...others, ...all.filter((p) => p.tour)].map((p) => row(p.name, doing(p), p)));
    $("join").hidden = !me || this.account;
  }
}
