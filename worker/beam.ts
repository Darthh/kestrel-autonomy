// People over KestrelBeam together. One Durable Object for each area holds its servers of ten pilots, two of them AI: whoever
// comes takes the first free place, and a new server opens when all are full. It passes on who is there
// and where each one flies, and keeps nothing: dashboard/live/beam-people.ts is the other end.
import { signedIn, visitor, type Env as AccountsEnv } from "./accounts.ts";

/** The areas of dashboard/live/beam.ts; a test compares them. Any other name would open servers of its own. */
export const AREAS = ["san-diego", "north-county", "florida", "hormuz"];
/** Pilots on one server, and how many of them are people. The others are the AI pilots of dashboard/live/beam-tours.ts; a test compares them. */
export const PLACES = 10,
  PEOPLE = 8;
/** What a server's code is made of: no vowels, so that it spells no word, and nothing that looks like another. */
const SIGNS = "23456789BCDFGHJKMNPQRSTVWXYZ";
/** Connections from one address, so that nobody fills the servers alone. */
const PER_VISITOR = 10;
/** Messages a second from one person. The page sends ten. */
const FASTEST = 30;
/** Messages a second that end the connection: Cloudflare charges for those that are passed over too. */
const FLOOD = 100;
/** The areas with bombs, and metres from their middles to their east and north edges, as in their site.json; a test compares them. */
export const BOMBED: Record<string, [number, number]> = { florida: [140_000, 168_000], hormuz: [152_000, 152_000] };
/** The area with oil tankers, how many sail there and what can hit one, as in dashboard/live/beam-tankers.ts; a test compares them. A sunk
 *  one comes back after MEND. */
export const TANKERS = { area: "hormuz", count: 92 },
  HOWS = ["missile", "bomb", "drone", "jet"];
/** Dollars for a barrel of oil on a new server, and how much each tanker that is hit adds. */
export const OIL = 90,
  RISE = 2;
/** Tankers that one visitor can sink in a minute: more than anyone who flies there hits. */
export const FEATS = 15;
/** ms for which a bomb's hole stays on the map, as in dashboard/live/beam-damage.ts; a test compares them. And the most holes that a server
 *  remembers, in all and of one visitor. */
export const MEND = 300_000,
  HOLES = 240,
  EACH = 60;
/** ms without a word, after which a place is given away. The page sends a ping every 30 s. */
const SILENT = 90_000;

// What is used of Cloudflare's WebSockets and Durable Objects.
export interface Socket {
  readonly readyState: number;
  send(message: string): void;
  close(code?: number, reason?: string): void;
  serializeAttachment(value: unknown): void;
  deserializeAttachment(): unknown;
}
export interface Context {
  acceptWebSocket(socket: Socket): void;
  getWebSockets(): Socket[];
  setWebSocketAutoResponse(pair: unknown): void;
  getWebSocketAutoResponseTimestamp(socket: Socket): Date | null;
}
export interface Env extends Pick<AccountsEnv, "DB"> {
  BEAM: { idFromName(name: string): unknown; get(id: unknown): { fetch(url: string, init: RequestInit): Promise<Response> } };
}
declare const WebSocketPair: new () => [Socket, Socket];
declare const WebSocketRequestResponsePair: new (request: string, response: string) => unknown;

interface Seat {
  id: number;
  name: string;
  /** The code of the server, six letters and digits. */
  server: string;
  visitor: string;
  since: number;
  area: string;
  /** The price of oil on this server and the tankers that were hit lately, each with when. Every seat holds them, so that they outlast the
   *  object's sleep for as long as someone is there. */
  oil?: Oil;
}
interface Oil {
  price: number;
  /** 100 x when + which for each, as Cloudflare keeps 2,048 bytes for a seat. */
  sunk: number[];
}
const wrecks = ({ sunk }: Oil, now: number) => sunk.map((n) => ({ n, id: n % 100, ago: now - Math.floor(n / 100) })).filter(({ ago }) => ago < MEND);

export async function enterBeam(request: Request, env: Env, now = Date.now()) {
  const url = new URL(request.url),
    area = url.searchParams.get("area") ?? "";
  if (request.headers.get("upgrade")?.toLowerCase() !== "websocket") return new Response("This address takes WebSockets.", { status: 426 });
  // Another site's page would come with its visitor's cookie.
  if (request.headers.get("origin") !== url.origin) return new Response("Open this from the Kestrel site.", { status: 403 });
  if (!AREAS.includes(area)) return new Response("No such area.", { status: 404 });
  const person = await signedIn(request, env, now);
  // Fresh headers: the object believes these.
  const headers = { upgrade: "websocket", "x-kestrel-name": person?.username ?? "", "x-kestrel-visitor": visitor(request), "x-kestrel-area": area };
  return env.BEAM.get(env.BEAM.idFromName(area)).fetch("https://beam/", { headers });
}

/** shortcut: one object passes on about 1,000 messages a second, some ten full servers in the air; give each server its own object beyond that. */
export class BeamServers {
  declare context: Context;
  seats = new Map<Socket, Seat>();
  /** Messages in the second that began at the first number. */
  pace = new Map<Socket, [since: number, count: number]>();
  /** Where bombs went off on each server. shortcut: forgotten when the object sleeps, some seconds after the last word; store them if that shows. */
  holes = new Map<string, { at: number[]; since: number; visitor: string }[]>();
  /** Who has hit a tanker in the last minute. */
  feats: { visitor: string; since: number }[] = [];

  constructor(context: Context) {
    this.context = context;
    // Pings are answered without waking the object, which sleeps while nobody flies and wakes up here.
    context.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
    for (const socket of context.getWebSockets()) {
      const seat = socket.deserializeAttachment() as Seat | null;
      if (seat) this.seats.set(socket, seat);
    }
  }

  fetch(request: Request) {
    const from = request.headers.get("x-kestrel-visitor") ?? "",
      [client, server] = new WebSocketPair();
    if (!this.join(server, request.headers.get("x-kestrel-name") ?? "", from, request.headers.get("x-kestrel-area") ?? "")) return new Response("Too many connections from here.", { status: 429 });
    return new Response(null, { status: 101, webSocket: client } as ResponseInit);
  }

  join(socket: Socket, username: string, from: string, area: string, now = Date.now()) {
    for (const [other, seat] of this.seats)
      if (other.readyState > 1 || now - Math.max(seat.since, this.context.getWebSocketAutoResponseTimestamp(other)?.getTime() ?? 0) > SILENT) this.leave(other);
    const all = [...this.seats.values()];
    if (all.filter((s) => s.visitor === from).length >= PER_VISITOR) return false;
    const any = (from: number, count: number) => from + (crypto.getRandomValues(new Uint32Array(1))[0] % count);
    let server = all.map((s) => s.server).find((code) => all.filter((s) => s.server === code).length < PEOPLE);
    while (!server) {
      const code = Array.from({ length: 6 }, () => SIGNS[any(0, SIGNS.length)]).join("");
      if (/\d/.test(code) && /[A-Z]/.test(code) && !all.some((s) => s.server === code)) server = code;
    }
    let name = username;
    while (!name || (!username && all.some((s) => s.name === name))) name = `Guest ${any(1000, 9000)}`;
    let id = 0;
    while (!id || all.some((s) => s.id === id)) id = any(1, 1e9);
    const seat: Seat = { id, name, server, visitor: from, since: now, area };
    if (area === TANKERS.area) seat.oil = all.find((s) => s.server === server)?.oil ?? { price: OIL, sunk: [] };
    this.context.acceptWebSocket(socket);
    socket.serializeAttachment(seat);
    const people = all.filter((s) => s.server === server).map((s) => ({ id: s.id, name: s.name }));
    this.seats.set(socket, seat);
    const hits = this.standing(server, now).map(({ at, since }) => [...at, now - since]);
    const oil = seat.oil && { price: seat.oil.price, sunk: wrecks(seat.oil, now).map(({ id, ago }) => [id, ago]) };
    this.send(socket, JSON.stringify({ you: id, name, server, places: PLACES, people, ...(hits.length && { hits }), ...(oil && { oil }) }));
    this.tell(socket, JSON.stringify({ join: id, name }));
    return true;
  }

  /** The holes that have not mended yet. */
  standing(server: string, now: number) {
    const left = (this.holes.get(server) ?? []).filter(({ since }) => now - since < MEND);
    if (left.length) this.holes.set(server, left);
    else this.holes.delete(server);
    return left;
  }

  /** Somebody has hit a tanker: oil costs more for everyone on the server. */
  sink(seat: Seat, sunk: unknown, now: number) {
    const [id, how] = Array.isArray(sunk) ? sunk : [];
    if (!seat.oil || !Number.isInteger(id) || id < 0 || id >= TANKERS.count || !HOWS.includes(how)) return;
    const left = wrecks(seat.oil, now);
    if (left.some((wreck) => wreck.id === id)) return; // she lies on the ground already
    this.feats = this.feats.filter(({ since }) => now - since < 60_000);
    if (this.feats.filter(({ visitor }) => visitor === seat.visitor).length >= FEATS) return;
    this.feats.push({ visitor: seat.visitor, since: now });
    const oil: Oil = { price: seat.oil.price + RISE, sunk: [...left.map(({ n }) => n), 100 * now + (id as number)] },
      news = JSON.stringify({ sunk: [id, how], price: oil.price, by: seat.name });
    for (const [socket, other] of this.seats) {
      if (other.server !== seat.server) continue;
      other.oil = oil;
      socket.serializeAttachment(other);
      this.send(socket, news);
    }
  }

  /** `[]` from someone who is only looking, `[aircraft, ms, x, y, z, yaw, pitch, roll]` from someone who flies, `{hit:[x,y,z]}` from someone
   *  whose bomb has gone off, and `{sink:[tanker, how]}` from someone who has hit a tanker. */
  webSocketMessage(socket: Socket, message: unknown, now = Date.now()) {
    const seat = this.seats.get(socket);
    if (!seat) return;
    const pace = this.pace.get(socket);
    if (!pace || now - pace[0] >= 1000) this.pace.set(socket, [now, 1]);
    else if (++pace[1] > FLOOD) return this.leave(socket);
    else if (pace[1] > FASTEST) return;
    if (typeof message !== "string" || message.length > 300) return;
    let place: unknown;
    try {
      place = JSON.parse(message);
    } catch {
      return;
    }
    const { hit, sink } = (place ?? {}) as { hit?: unknown; sink?: unknown };
    if (sink) return this.sink(seat, sink, now);
    if (Array.isArray(hit)) {
      const [x, y] = BOMBED[seat.area] ?? [0, 0];
      if (hit.length !== 3 || !hit.every((n, i) => typeof n === "number" && Math.abs(n) < [x, y, 10_000][i])) return;
      const holes = this.standing(seat.server, now);
      if (holes.length >= HOLES || holes.filter(({ visitor }) => visitor === seat.visitor).length >= EACH) return;
      this.holes.set(seat.server, [...holes, { at: hit as number[], since: now, visitor: seat.visitor }]);
      return this.tell(socket, JSON.stringify({ hit }));
    }
    if (!Array.isArray(place)) return;
    const [aircraft, ...numbers] = place as unknown[];
    const flies = typeof aircraft === "string" && /^[a-z0-9]{2,20}$/.test(aircraft) && numbers.length === 7 && numbers.every((n) => typeof n === "number" && Math.abs(n) < 1e11);
    if (place.length && !flies) return;
    this.tell(socket, JSON.stringify([seat.id, ...place]));
  }
  webSocketClose(socket: Socket) {
    this.leave(socket);
  }
  webSocketError(socket: Socket) {
    this.leave(socket);
  }

  leave(socket: Socket) {
    const seat = this.seats.get(socket);
    if (!seat) return;
    this.tell(socket, JSON.stringify({ leave: seat.id }));
    this.seats.delete(socket);
    this.pace.delete(socket);
    try {
      socket.close(1000);
    } catch {} // closed already
  }
  /** Everyone else on the same server. */
  tell(from: Socket, message: string) {
    const server = this.seats.get(from)!.server;
    for (const [socket, seat] of this.seats) if (socket !== from && seat.server === server) this.send(socket, message);
  }
  send(socket: Socket, message: string) {
    try {
      socket.send(message);
    } catch {} // it is closing; webSocketClose follows
  }
}
