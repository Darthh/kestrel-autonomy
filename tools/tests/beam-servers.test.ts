// The servers of KestrelBeam, with Cloudflare's sockets played by the test.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { serialize } from "node:v8";
import { STYLES } from "../../dashboard/live/beam-tours.ts";
import { AREAS, BeamServers, BOMBED, EACH, enterBeam, FEATS, HOLES, MEND, OIL, PEOPLE, PLACES, RISE, TANKERS, type Env, type Socket } from "../../worker/beam.ts";

Object.assign(globalThis, { WebSocketRequestResponsePair: class {} });

class Fake implements Socket {
  readyState = 1;
  got: any[] = [];
  seat: unknown = null;
  pinged: Date | null = null;
  send(message: string) {
    if (this.readyState > 1) throw new Error("closed");
    this.got.push(JSON.parse(message));
  }
  close() {
    this.readyState = 3;
  }
  serializeAttachment(value: unknown) {
    this.seat = structuredClone(value);
  }
  deserializeAttachment() {
    return structuredClone(this.seat);
  }
}
function area() {
  const sockets: Fake[] = [];
  const context = {
    acceptWebSocket: (s: Socket) => void sockets.push(s as Fake),
    getWebSockets: () => sockets.filter((s) => s.readyState === 1),
    setWebSocketAutoResponse() {},
    getWebSocketAutoResponseTimestamp: (s: Socket) => (s as Fake).pinged,
  };
  const a = {
    now: 1e12,
    servers: new BeamServers(context),
    /** The object is dropped from memory and built again, as after a sleep. */
    sleep: () => (a.servers = new BeamServers(context)),
    come(name = "", from = String(Math.random()), area = "florida") {
      const socket = new Fake();
      return a.servers.join(socket, name, from, area, a.now) ? socket : null;
    },
    crowd: (count: number) => Array.from({ length: count }, () => a.come()!),
  };
  return a;
}
const HERE = ["mavic3", 1000, 1, 2, 30, 0.5, 0, 0];

test("ten pilots to a server with the AI ones, the next one opens a new one, and a place that comes free is filled first", () => {
  assert.equal(PEOPLE + STYLES.length, PLACES);
  const a = area(),
    people = a.crowd(20),
    [one, two, three] = [0, 8, 16].map((k) => people[k].got[0].server);
  assert.equal(new Set([one, two, three]).size, 3);
  assert.deepEqual(people.map((p) => p.got[0].server), [...Array(8).fill(one), ...Array(8).fill(two), ...Array(4).fill(three)]);
  assert.equal(people[0].got[0].places, PLACES);
  assert.equal(people[7].got[0].people.length, PEOPLE - 1);
  assert.equal(people[8].got[0].people.length, 0); // alone until others come
  assert.equal(people[8].got.filter((m) => m.join).length, 7);
  a.servers.webSocketClose(people[3]);
  assert.equal(people[0].got.at(-1).leave, people[3].got[0].you);
  assert.equal(people[10].got.filter((m) => m.leave).length, 0); // another server does not hear of it
  assert.equal(a.come()!.got[0].server, one);
  assert.equal(a.come()!.got[0].server, three);
});

test("each server has a code of its own, of six letters and digits", () => {
  const a = area(),
    codes = new Set(a.crowd(400).map((p) => p.got[0].server));
  assert.equal(codes.size, 50);
  for (const code of codes) assert.match(code, /^(?=.*\d)(?=.*[A-Z])[0-9A-Z]{6}$/);
});

test("without an account one is Guest and four digits, each another, and with one the username", () => {
  const a = area(),
    names = a.crowd(60).map((p) => p.got[0].name);
  for (const name of names) assert.match(name, /^Guest [1-9]\d{3}$/);
  assert.equal(new Set(names).size, 60);
  const ada = a.come("Ada_L")!,
    next = a.come()!;
  assert.equal(ada.got[0].name, "Ada_L");
  assert.ok(next.got[0].people.some((p: { name: string }) => p.name === "Ada_L"));
});

test("where one flies reaches the same server only, and what makes no sense reaches nobody", () => {
  const a = area(),
    [me, friend, ...rest] = a.crowd(PEOPLE + 1);
  const say = (message: unknown) => a.servers.webSocketMessage(me, typeof message === "string" ? message : JSON.stringify(message), (a.now += 1000));
  say(HERE);
  assert.deepEqual(friend.got.at(-1), [me.got[0].you, ...HERE]);
  assert.ok(!rest.at(-1)!.got.some(Array.isArray) && !me.got.some(Array.isArray));
  say([]);
  assert.deepEqual(friend.got.at(-1), [me.got[0].you]);
  const heard = friend.got.length;
  for (const bad of ["{", "null", "5", { join: 1 }, ["mavic3"], ["<b>", ...HERE.slice(1)], [...HERE, 1], ["mavic3", 1, "2", 3, 4, 5, 6, 7], ["mavic3", 1, 1e300, 3, 4, 5, 6, 7], "[" + " ".repeat(400) + "]"]) say(bad);
  a.servers.webSocketMessage(me, new ArrayBuffer(8), (a.now += 1000));
  assert.equal(friend.got.length, heard);
  for (let i = 0; i < 100; i++) a.servers.webSocketMessage(me, JSON.stringify(HERE), a.now + 1000);
  assert.equal(friend.got.length, heard + 30); // a flood is cut off
  assert.equal(me.readyState, 1);
  a.servers.webSocketMessage(me, JSON.stringify(HERE), a.now + 1000);
  assert.equal(me.readyState, 3); // and a greater one ends the connection
  assert.deepEqual(friend.got.at(-1), { leave: me.got[0].you });
});

test("a bomb's hole is told to the same server, and to who comes in the next five minutes", () => {
  const a = area(),
    people = a.crowd(9),
    say = (i: number, message: unknown) => a.servers.webSocketMessage(people[i], JSON.stringify(message), a.now),
    hits = (i: number) => people[i].got.filter((m) => m.hit).map((m) => m.hit);
  say(0, { hit: [10.5, -20, 3] });
  assert.deepEqual([hits(0), hits(1), hits(7), hits(8)], [[], [[10.5, -20, 3]], [[10.5, -20, 3]], []]);
  a.now += 60_000;
  a.servers.webSocketClose(people[7]);
  assert.deepEqual(a.come()!.got[0].hits, [[10.5, -20, 3, 60_000]]);
  a.now += MEND;
  for (const person of people) person.pinged = new Date(a.now);
  a.servers.webSocketClose(people[6]);
  assert.equal(a.come()!.got[0].hits, undefined, "it has mended");
  const sizes = Object.fromEntries(Object.keys(BOMBED).map((name) => [name, JSON.parse(readFileSync(new URL(`../../dashboard/live/assets/beam/${name}/site.json`, import.meta.url), "utf8")).size])),
    size = sizes.florida;
  for (const name in BOMBED) assert.deepEqual(BOMBED[name], sizes[name].map((v: number) => v / 2));
  for (const wrong of [{ hit: [1, 2] }, { hit: [1, 2, "3"] }, { hit: [1, 2, 1e9] }, { hit: [size[0], 0, 0] }, { hit: [0, -size[1], 0] }, { hit: "x" }, null, 5]) say(0, wrong);
  assert.equal(hits(1).length, 1);
  // One person cannot fill the server's memory, and all together only so far.
  const bomb = (i: number) => {
    for (let k = 0; k < 2 * EACH; k++) {
      a.now += 50;
      say(i, { hit: [k, i, 0] });
    }
  };
  bomb(0);
  assert.equal(hits(1).length, 1 + EACH);
  for (const i of [2, 3, 4, 5]) bomb(i);
  assert.equal(hits(1).length, 1 + HOLES);
});

test("where there are no bombs nobody hears of one", () => {
  const a = area(),
    [one, two] = [a.come("", "x", "san-diego")!, a.come("", "y", "san-diego")!];
  a.servers.webSocketMessage(one, JSON.stringify({ hit: [1, 2, 3] }), a.now);
  assert.equal(two.got.filter((m) => m.hit).length, 0);
});

test("oil costs 2 dollars more for the whole server with every tanker that is hit, and the price outlasts a nap", () => {
  const a = area(),
    people = Array.from({ length: 9 }, (_, i) => a.come(i ? "" : "ace", `h${i}`, "hormuz")!),
    say = (i: number, message: unknown) => a.servers.webSocketMessage(people[i], JSON.stringify(message), a.now),
    news = (i: number) => people[i].got.filter((m) => m.sunk);
  assert.deepEqual(people[0].got[0].oil, { price: OIL, sunk: [] });
  say(0, { sink: [7, "missile"] });
  // Also to the one who did it, and not to another server.
  for (const i of [0, 1, 7]) assert.deepEqual(news(i), [{ sunk: [7, "missile"], price: OIL + RISE, by: "ace" }]);
  assert.equal(news(8).length, 0);
  say(1, { sink: [7, "bomb"] }); // she has sunk already
  for (const wrong of [{ sink: [TANKERS.count, "bomb"] }, { sink: [-1, "bomb"] }, { sink: [1.5, "bomb"] }, { sink: [3, "magic"] }, { sink: "x" }, { sink: [3] }]) say(1, wrong);
  assert.equal(news(0).length, 1);
  a.now += 30_000;
  say(2, { sink: [8, "drone"] });
  assert.equal(news(0).at(-1)!.price, OIL + 2 * RISE);
  // Whoever comes later hears what it costs and which lie there. Cloudflare puts the object to sleep in between and wakes another.
  a.servers.webSocketClose(people[7]);
  a.sleep();
  const late = a.come("", "late", "hormuz")!;
  assert.deepEqual(late.got[0].oil, { price: OIL + 2 * RISE, sunk: [[7, 30_000], [8, 0]] });
  a.now += MEND;
  say(2, { sink: [7, "jet"] }); // another sails in her place
  assert.equal(news(0).at(-1)!.price, OIL + 3 * RISE);
  // No tankers sail anywhere else.
  const [one, two] = [a.come("", "x", "florida")!, a.come("", "y", "florida")!];
  a.servers.webSocketMessage(one, JSON.stringify({ sink: [1, "bomb"] }), a.now);
  assert.equal(one.got[0].oil ?? two.got.find((m) => m.sunk), undefined);
});

test("all tankers of a server fit into what Cloudflare keeps for a seat", () => {
  const a = area(), one = a.come("a-rather-long-user-name", "z", "hormuz")!;
  // One after another, as nobody can sink them all at once.
  for (let id = 0; id < 2 * FEATS; id++) a.servers.webSocketMessage(one, JSON.stringify({ sink: [id, "missile"] }), a.now + 100 * id);
  assert.equal(one.got.filter((m) => m.sunk).length, FEATS);
  a.now += 62_000;
  for (let id = FEATS; id < TANKERS.count; id++) a.servers.webSocketMessage(one, JSON.stringify({ sink: [id, "missile"] }), (a.now += 2_900));
  assert.ok(one.got.filter((m) => m.sunk).length > 50);
  assert.ok(serialize(one.deserializeAttachment()).length < 2048, `${serialize(one.deserializeAttachment()).length} bytes`);
});

test("nobody fills the servers alone, and whoever has gone silent loses the place", () => {
  const a = area(),
    crowd = Array.from({ length: 10 }, () => a.come("", "192.0.2.1")!);
  assert.equal(a.come("", "192.0.2.1"), null);
  assert.equal(a.come("", "192.0.2.2")!.got[0].server, crowd[9].got[0].server);
  a.now += 60_000;
  const [first] = a.servers.seats.keys();
  (first as Fake).pinged = new Date(a.now);
  a.now += 60_000;
  assert.equal(a.come("", "192.0.2.1")!.got[0].people.length, 1); // only the one that still pings
  assert.equal(a.servers.seats.size, 2);
});

test("everyone keeps the place through a sleep of the object", () => {
  const a = area(),
    [me, friend] = a.crowd(2);
  a.sleep();
  a.servers.webSocketMessage(me, JSON.stringify(HERE), a.now);
  assert.equal(friend.got.at(-1)[0], me.got[0].you);
  const next = a.come()!.got[0];
  assert.equal(next.people.length, 2);
  assert.equal(next.server, me.got[0].server);
});

test("there are servers for the areas the page offers, and no others", () => {
  const page = readFileSync(new URL("../../dashboard/live/beam.ts", import.meta.url), "utf8").match(/^const AREAS[^]*?^};/m)![0];
  assert.deepEqual([...page.matchAll(/^  "?([a-z-]+)"?: \{ name:/gm)].map((m) => m[1]).sort(), [...AREAS].sort());
});

test("only this site's pages get in, and nobody names himself", async () => {
  const asked: { area: unknown; headers: Record<string, string> }[] = [];
  const env = {
    DB: { prepare: () => ({ bind: () => ({ first: async () => ({ id: "1", email: "ada@example.com", username: "Ada_L" }) }) }) },
    BEAM: { idFromName: (name: string) => name, get: (area: unknown) => ({ fetch: async (_: string, { headers }: RequestInit) => (asked.push({ area, headers: headers as Record<string, string> }), new Response("in")) }) },
  } as unknown as Env;
  const SITE = "https://kestrel-autonomy.com";
  const enter = async (query: string, headers: Record<string, string>) => (await enterBeam(new Request(SITE + "/api/beam" + query, { headers }), env)).status;
  const good = { upgrade: "websocket", origin: SITE };
  assert.equal(await enter("?area=san-diego", { origin: SITE }), 426);
  assert.equal(await enter("?area=san-diego", { upgrade: "websocket", origin: "https://evil.example" }), 403);
  assert.equal(await enter("?area=san-diego", { upgrade: "websocket" }), 403);
  for (const bad of ["", "?area=", "?area=../x", "?area=another", "?area=San-Diego"]) assert.equal(await enter(bad, good), 404);
  assert.equal(asked.length, 0);
  assert.equal(await enter("?area=san-diego", { ...good, "x-kestrel-name": "Boss", "cf-connecting-ip": "192.0.2.1" }), 200);
  assert.equal(await enter("?area=san-diego", { ...good, cookie: "__Host-kestrel-session=x" }), 200);
  assert.deepEqual(asked.map((a) => [a.area, a.headers["x-kestrel-name"]]), [["san-diego", ""], ["san-diego", "Ada_L"]]); // never the email
  assert.ok(!JSON.stringify(asked).includes("@"));
});
