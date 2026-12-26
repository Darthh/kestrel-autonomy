// The leaderboards of KestrelBeam's races: one for each course and aircraft, with the best time of everyone who is signed in.
// dashboard/live/beam-race.ts is the other end.
import { specs, topSpeed } from "../dashboard/live/airframes.ts";
import { COURSES, quickest } from "../dashboard/live/beam-race.ts";
import type { Board } from "../dashboard/live/beam-race.ts";
import { signedIn, type Env, type Person } from "./accounts.ts";

/** Names on a board. */
const SHOWN = 10;
const DAY = 86_400;
const courses = Object.values(COURSES).flat();

/** An account whose username was taken away keeps its times, and is on no board until it has another one. */
const NAMED = "Race JOIN User ON User.id = Race.userId WHERE Race.course = ?1 AND Race.aircraft = ?2 AND User.username IS NOT NULL";

async function board(db: Env["DB"], course: string, aircraft: string, person: Person | null): Promise<Board> {
  const { results } = await db.prepare(`SELECT User.username AS name, Race.time FROM ${NAMED} ORDER BY Race.time, Race.at LIMIT ${SHOWN}`).bind(course, aircraft).all();
  const you = person?.username ?? null;
  const own = you && (await db.prepare("SELECT time, at FROM Race WHERE course = ? AND aircraft = ? AND userId = ?").bind(course, aircraft, person!.id).first());
  const ahead = own && (await db.prepare(`SELECT COUNT(*) AS count FROM ${NAMED} AND (Race.time < ?3 OR (Race.time = ?3 AND Race.at < ?4))`).bind(course, aircraft, own.time, own.at).first());
  return { you, top: results as Board["top"], mine: own && ahead ? { place: Number(ahead.count) + 1, time: Number(own.time) } : null };
}

/** GET ?course=&aircraft= shows a board to anyone. POST { course, aircraft, time } puts a time on it first, if it is the pilot's best.
 *  shortcut: the page says how long a race took, and only what no aircraft could fly is refused. Have it send the run, and check that against the rings, before a prize hangs on it. */
export async function races(request: Request, env: Pick<Env, "DB">, now = Date.now()) {
  const url = new URL(request.url),
    answer = (body: object, status = 200) => Response.json(body, { status, headers: { "cache-control": "no-store" } });
  const posted = request.method === "POST";
  if (!posted && request.method !== "GET") return answer({ error: "Not found" }, 404);
  // Another site's page would come with its visitor's cookie.
  if (posted && request.headers.get("origin") !== url.origin) return answer({ error: "Open this from the Kestrel site." }, 403);
  const asked = (posted ? await request.json().catch(() => null) : Object.fromEntries(url.searchParams)) as Record<string, unknown> | null;
  const { course: id, aircraft, time } = asked ?? {},
    course = courses.find((c) => c.id === id);
  if (!course || typeof aircraft !== "string" || !Object.hasOwn(specs, aircraft)) return answer({ error: "No such race." }, 404);
  const person = await signedIn(request, env, now);
  if (posted) {
    if (!person?.username) return answer({ error: "Sign in first." }, 401);
    if (typeof time !== "number" || !(time >= quickest(course, topSpeed(aircraft)) && time < DAY)) return answer({ error: "Nobody flies that." }, 400);
    await env.DB.prepare(
      `INSERT INTO Race (course, aircraft, userId, time, at) VALUES (?, ?, ?, ?, ?)
       ON CONFLICT DO UPDATE SET time = excluded.time, at = excluded.at WHERE excluded.time < time`,
    )
      .bind(course.id, aircraft, person.id, Math.round(time * 1000) / 1000, now)
      .run();
  }
  return answer(await board(env.DB, course.id, aircraft, person));
}
