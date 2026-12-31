import test from "node:test";
import assert from "node:assert/strict";
import { models, proxy, specs } from "../../dashboard/live/airframes.ts";
import type { World } from "../../dashboard/live/beam-flight.ts";
import { LANDMARKS } from "../../dashboard/live/beam-labels.ts";
import { People, Track } from "../../dashboard/live/beam-people.ts";
import { jets } from "../../dashboard/live/jets.ts";
import { STYLES, Tour, tours } from "../../dashboard/live/beam-tours.ts";

const DAY = 86400_000,
  NOON = Date.UTC(2026, 11, 24, 12);
/** Metres round downtown San Diego. */
const spot = (name: string): [number, number] | null => {
  const [lat, lon] = LANDMARKS.find((l) => l.name === name)!.at;
  return [(lon + 117.16) * 93600, (lat - 32.72) * 110900];
};
const hill: World = { half: [40000, 40000], ground: (x, y) => 60 + 50 * Math.sin(x / 900) * Math.cos(y / 700), parts: () => [] };
const turn = (a: number, b: number) => Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)));

test("the AI pilots fly aircraft and places there are, in every part of the county", () => {
  for (const { aircraft, hovers, speed, rounds } of STYLES) {
    assert.ok(Object.hasOwn(models, aircraft) && hovers === (proxy[aircraft] === "multirotor"), aircraft);
    assert.ok(speed * 1.6 < parseFloat(specs[aircraft][1].replace(/[~,]/g, "")) / 3.6, aircraft);
    for (const name of rounds.flat()) assert.ok(LANDMARKS.some((l) => l.name === name), name);
  }
  const pilots = tours(spot, NOON);
  assert.equal(pilots.length, 2);
  for (const { name } of pilots) assert.match(name, /^Pilot [1-9]\d{3}$/);
  assert.notEqual(pilots[0].name, pilots[1].name);
  const north = (name: string) => (STYLES.some((s) => s.rounds[1].includes(name)) ? spot(name) : null);
  assert.equal(tours(north, NOON).length, 2);
  assert.equal(tours(() => null, NOON).length, 0);
});

test("everyone sees the same pilot in the same place, and another day another tour", () => {
  const [a, b] = [tours(spot, NOON), tours(spot, NOON + 3600_000)],
    next = tours(spot, NOON + DAY);
  a.forEach((tour, i) => {
    assert.deepEqual(tour.at(45000), b[i].at(45000));
    assert.equal(tour.name, b[i].name);
    assert.notDeepEqual(tour.at(45000), next[i].at(45000));
  });
});

test("they fly in curves at a believable speed, bank into them, and never touch the ground", () => {
  for (let day = 0; day < 6; day++)
    for (const tour of tours(spot, NOON + day * DAY)) {
      const { hovers, speed, radius } = tour.style,
        round = tour.times.at(-1)!,
        dt = 0.1;
      let last = tour.pose(NOON, hill, 0),
        straight = 0,
        longest = 0,
        course = NaN,
        fastest = 0;
      const banks: number[] = [];
      for (let t = dt; t < round; t += dt) {
        const now = tour.pose(NOON + t * 1000, hill, dt),
          [dx, dy, dz] = now.p.map((v, i) => v - last.p[i]),
          v = Math.hypot(dx, dy) / dt,
          heading = Math.atan2(dx, dy);
        fastest = Math.max(fastest, v);
        assert.ok(Math.abs(dz / dt) < 25, `climbs at ${dz / dt} m/s`);
        assert.ok(turn(now.yaw, last.yaw) < 0.35 && Math.abs(now.roll - last.roll) < 0.12 && Math.abs(now.pitch - last.pitch) < 0.12, "turns without a jerk");
        assert.ok(now.p[2] > hill.ground(now.p[0], now.p[1]) + 12, "clear of the ground");
        // On one course to within 3 degrees.
        if (turn(heading, course) < 0.05) straight += v * dt;
        else [course, straight] = [heading, 0];
        longest = Math.max(longest, straight);
        banks.push(Math.abs(now.roll));
        last = now;
      }
      assert.ok(round > 240 && round < 3600, `a round takes ${round} s`);
      assert.ok(fastest < speed * 1.6, `${fastest} m/s`);
      assert.ok(longest < radius * 3, `${tour.style.aircraft} flew ${longest} m straight on`);
      if (!hovers) assert.ok(Math.max(...banks) > 0.6 && Math.max(...banks) < 1.17, `banks up to ${Math.max(...banks)}`);
    }
});

test("they go over a tower in the way, and look at what they circle", () => {
  const [, drone] = tours(spot, NOON);
  const [x, y] = drone.at(43200 + 60);
  const city: World = { half: [40000, 40000], ground: () => 5, parts: (a, b) => (Math.hypot(a - x, b - y) < 30 ? [[5, 190]] : []) };
  let over = Infinity,
    looks = 0,
    near = 0;
  drone.pose(NOON, city, 0);
  for (let t = 0.1; t < 1200; t += 0.1) {
    const { p, yaw } = drone.pose(NOON + t * 1000, city, 0.1);
    if (Math.hypot(p[0] - x, p[1] - y) < 28) over = Math.min(over, p[2]);
    for (const [cx, cy] of drone.stops) {
      const off = Math.hypot(cx - p[0], cy - p[1]);
      if (off > 130 || off < 40) continue;
      near++;
      if (turn(yaw, Math.atan2(cx - p[0], cy - p[1])) < 0.6) looks++;
    }
  }
  assert.ok(over > 190 && over < Infinity, `${over} m over the tower of 190 m`);
  assert.ok(near > 500 && looks / near > 0.8, `${looks} of ${near}`);
});

test("another pilot moves smoothly between late and uneven reports", () => {
  const track = new Track();
  // Someone on a clock 5000 s ahead, 200 m/s to the north, whose reports take 40 to 130 ms.
  let last = -Infinity;
  const queue = Array.from({ length: 60 }, (_, i) => ({ t: 5e6 + i * 100, here: i * 100 + 40 + ((i * 37) % 90) })).sort((a, b) => a.here - b.here);
  for (let now = 0; now < 6000; now += 16) {
    while (queue.length && queue[0].here <= now) {
      const { t, here } = queue.shift()!;
      track.add(t, [0, (t - 5e6) * 0.2, 100, 0, 0, 0], here);
    }
    const place = track.at(now);
    if (now < 1000 || !place) continue;
    if (last > -Infinity) assert.ok(place[1] - last > 1.5 && place[1] - last < 5, `moved ${place[1] - last} m in 16 ms`);
    last = place[1];
  }
  assert.ok(Math.abs(last - (6000 - 260) * 0.2) < 12);
  assert.equal(track.at(20000), null); // no longer heard of
});

test("a jet at 50 times its speed moves as smoothly", () => {
  const track = new Track(),
    speed = (50 * Math.max(...Object.values(jets).map(({ high }) => high))) / 3.6e3; // m a ms
  let last = NaN;
  for (let now = 0; now < 3000; now += 20) {
    if (now % 100 === 0) track.add(now, [0, now * speed, 100, 0, 0, 0], now);
    const y = track.at(now)?.[1] ?? NaN;
    if (now > 1000) assert.ok(Math.abs(y - last - 20 * speed) < 1, `moved ${y - last} m in 20 ms`);
    last = y;
  }
});

test("a pilot who begins again elsewhere is there at once", () => {
  const track = new Track();
  track.add(0, [0, 0, 50, 0, 0, 0], 0);
  track.add(100, [5000, 0, 50, 0, 0, 0], 100);
  assert.equal(track.at(250)![0], 0);
  assert.equal(track.at(330)![0], 5000);
  track.add(90, [1, 1, 1, 0, 0, 0], 340); // an old report changes nothing
  assert.equal(track.at(330)![0], 5000);
});

/** The people of a page that is connected, without a page or a server. */
function connected() {
  const sent: unknown[] = [],
    closed: Socket[] = [];
  class Socket {
    readyState = 1;
    declare onmessage: (e: { data: string }) => void;
    declare onclose: () => void;
    send = (message: string) => void sent.push(JSON.parse(message));
    close() {
      if (this.readyState === 3) return;
      this.readyState = 3;
      closed.push(this);
      this.onclose();
    }
  }
  const element = () => ({ append() {}, remove() {}, style: {} });
  Object.assign(globalThis, { WebSocket: Socket, window: globalThis, location: { origin: "https://localhost" }, document: { createElement: element, getElementById: element } });
  const people = Object.create(People.prototype) as People;
  Object.assign(people, { pilots: new Map(), socket: null, wanted: true, tries: 0, again: 0, dead: 0, told: "", sent: 0, area: "san-diego", scene: {} });
  people.add(-1, "Pilot 1000").tour = {} as Tour;
  people.open();
  const say = (news: object) => (people.socket as unknown as Socket).onmessage({ data: JSON.stringify(news) });
  say({ you: 1, name: "Guest 1", server: "B2", places: 10, people: [] });
  return { people, sent, closed, say };
}

test("one's place goes out only while someone else is there, and at once when they come", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { people, sent, say } = connected(),
    flight = { id: "mavic3", p: [1, 2, 3], yaw: 0, pitch: 0, roll: 0 } as any;
  people.report(flight, 5000);
  assert.equal(sent.length, 0); // the AI pilots do not listen
  say({ join: 7, name: "Guest 7" });
  people.report(flight, 5001);
  people.report(flight, 5090);
  assert.equal(sent.length, 1);
  say({ join: 8, name: "Guest 8" });
  people.report(flight, 5091); // the same place, and too soon but for the one who has just come
  assert.equal(sent.length, 2);
  say({ leave: 7 });
  say({ leave: 8 });
  people.report(flight, 9000);
  assert.equal(sent.length, 2);
});

test("a connection on which not even a pong comes is closed and opened anew", (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const { people, closed } = connected(),
    first = people.socket as any;
  for (let s = 0; s < 120; s += 30) {
    t.mock.timers.tick(30_000);
    first.onmessage({ data: "pong" });
  }
  assert.equal(closed.length, 0);
  t.mock.timers.tick(64_000);
  assert.equal(closed.length, 0);
  t.mock.timers.tick(1000);
  assert.deepEqual(closed, [first]);
  t.mock.timers.tick(1000); // it comes back within the second
  assert.ok(people.socket && (people.socket as any) !== first);
});

test("an aircraft that did not load is asked for again after a while, not in every picture", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  t.mock.method(console, "warn", () => {});
  const { people } = connected();
  let asked = 0;
  const pilot = people.pilots.get(-1)!;
  Object.assign(pilot, {
    aircraft: "mq9",
    flight: { id: "mq9", p: [0, 100, 0], size: 20 },
    tag: { style: {}, lastChild: {} },
    craft: { id: "", load: async (id: string) => ((pilot.craft!.id = id), asked++, assert.fail("no file")) },
  });
  const look = async () => {
    people.show({ eye: [0, 0, 0], right: [1, 0, 0], up: [0, 0, 1], forward: [0, 1, 0], lens: [1, 1] } as any, 800, 600);
    await Promise.resolve();
    await Promise.resolve();
  };
  for (let i = 0; i < 5; i++) await look();
  assert.equal(asked, 1);
  t.mock.timers.tick(5000);
  await look();
  assert.equal(asked, 2);
});
