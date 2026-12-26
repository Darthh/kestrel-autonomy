// The leaderboards of worker/races.ts on a real SQLite database.
import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { models, topSpeed } from "../../dashboard/live/airframes.ts";
import { COURSES, leaders, quickest } from "../../dashboard/live/beam-race.ts";
import type { Board } from "../../dashboard/live/beam-race.ts";
import { races } from "../../worker/races.ts";
import { d1 } from "./d1.ts";

const SITE = "https://kestrel-autonomy.com",
  [course, other] = COURSES["san-diego"];

/** A database with these pilots, each signed in with a session called after them. */
async function site(...pilots: (string | null)[]) {
  const DB = d1();
  for (const [i, name] of pilots.entries()) {
    await DB.prepare("INSERT INTO User (id, email, username, createdAt) VALUES (?, ?, ?, 0)").bind(`u${i}`, `${i}@example.com`, name).run();
    await DB.prepare("INSERT INTO Session (id, userId, expiresAt) VALUES (?, ?, 1e15)").bind(createHash("sha256").update(`s${i}`).digest("hex"), `u${i}`).run();
  }
  let now = 1e12;
  const ask = async (who: number | null, body?: object, origin = SITE, query = `?course=${course.id}&aircraft=mavic3`) => {
    const headers = { ...(who !== null && { cookie: `__Host-kestrel-session=s${who}` }), ...(body && { origin }) };
    const reply = await races(new Request(`${SITE}/api/races${body ? "" : query}`, { method: body ? "POST" : "GET", headers, body: body && JSON.stringify(body) }), { DB }, now++);
    return { status: reply.status, board: (await reply.json()) as Board };
  };
  const fly = (who: number | null, time: unknown, aircraft: unknown = "mavic3", id: unknown = course.id) => ask(who, { course: id, aircraft, time });
  return { DB, ask, fly };
}

test("a board ranks each pilot's best time, and who was first where two are the same", async () => {
  const s = await site("Ada", "Bo", "Cy");
  assert.deepEqual((await s.ask(null)).board, { you: null, top: [], mine: null });
  assert.deepEqual((await s.fly(0, 300)).board, { you: "Ada", top: [{ name: "Ada", time: 300 }], mine: { place: 1, time: 300 } });
  await s.fly(1, 280.12345);
  await s.fly(0, 310); // no better
  assert.deepEqual((await s.fly(2, 300)).board.mine, { place: 3, time: 300 });
  assert.deepEqual((await s.ask(null)).board.top, [{ name: "Bo", time: 280.123 }, { name: "Ada", time: 300 }, { name: "Cy", time: 300 }]);
  assert.deepEqual((await s.fly(0, 270)).board.mine, { place: 1, time: 270 });
  // Another aircraft and another course have boards of their own.
  assert.deepEqual((await s.fly(2, 100, "xbat")).board.top, [{ name: "Cy", time: 100 }]);
  assert.equal((await s.fly(2, 900, "mavic3", other.id)).board.top.length, 1);
  assert.equal((await s.ask(1)).board.top.length, 3);
});

test("ten names show, and whoever is further down still learns their place", async () => {
  const s = await site(...Array.from({ length: 12 }, (_, i) => `Pilot_${i}`));
  for (let i = 0; i < 12; i++) await s.fly(i, 300 + i);
  const { top, mine } = (await s.ask(11)).board;
  assert.ok(top.length === 10 && top[9].name === "Pilot_9");
  assert.deepEqual(mine, { place: 12, time: 311 });
});

test("only a signed-in pilot of this site puts up a time that can be flown", async () => {
  const s = await site("Ada", null);
  assert.equal((await s.fly(null, 300)).status, 401);
  assert.equal((await s.fly(1, 300)).status, 401, "without a username there is nothing to show");
  assert.equal((await s.ask(0, { course: course.id, aircraft: "mavic3", time: 300 }, "https://evil.example")).status, 403);
  for (const time of [0, -5, 10, 1e9, "300", null, undefined]) assert.equal((await s.fly(0, time)).status, 400, String(time));
  for (const [aircraft, id] of [["ufo", course.id], ["toString", course.id], [7, course.id], ["mavic3", "nowhere"], ["mavic3", null]]) assert.equal((await s.fly(0, 300, aircraft, id)).status, 404);
  assert.equal((await s.ask(0, undefined, SITE, "")).status, 404);
  assert.deepEqual((await s.ask(0)).board.top, []);
  // A username that was taken away leaves the board, and an account that is deleted takes its times along.
  await s.fly(0, 300);
  await s.DB.prepare("UPDATE User SET username = NULL").run();
  assert.deepEqual((await s.ask(0)).board, { you: null, top: [], mine: null });
  await s.DB.prepare("DELETE FROM User").run();
  assert.equal((await s.DB.prepare("SELECT COUNT(*) AS count FROM Race").first())!.count, 0);
});

test("the quickest time leaves every aircraft room to be fast, and no course can be done at once", () => {
  for (const course of Object.values(COURSES).flat())
    for (const id of Object.keys(models)) {
      const least = quickest(course, topSpeed(id)),
        length = course.rings.slice(1).reduce((sum, [x, y, z], i) => sum + Math.hypot(x - course.rings[i][0], y - course.rings[i][1], z - course.rings[i][2]), 0);
      assert.ok(least > 10 && least < length / topSpeed(id), `${course.name}, ${id}: ${least} s`);
    }
});

test("the page tells a guest from a site without a server", async () => {
  const real = globalThis.fetch;
  const answers = (reply: () => Response) => (globalThis.fetch = (async () => reply()) as typeof fetch);
  try {
    answers(() => Response.json({ error: "Sign in first." }, { status: 401 }));
    assert.equal(await leaders(course, "mavic3", 300), "guest");
    answers(() => new Response("<!doctype html>", { status: 200 }));
    assert.equal(await leaders(course, "mavic3"), null);
    answers(() => new Response(null, { status: 404 }));
    assert.equal(await leaders(course, "mavic3"), null);
    answers(() => assert.fail("offline"));
    assert.equal(await leaders(course, "mavic3"), null);
  } finally {
    globalThis.fetch = real;
  }
});
