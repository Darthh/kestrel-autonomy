// Accounts for kestrel-autonomy.com: a username, email and password with an emailed six-digit code, or Google.
// Public simulator pages and their text versions are handled separately in index.ts.
// Setting it up: docs/ACCOUNTS.md.
import { createHash, randomBytes, randomInt, scrypt, timingSafeEqual } from "node:crypto";
import { passwordError } from "../dashboard/password-rules.ts";
import { usernameError } from "../dashboard/username-rules.ts";

interface Statement {
  bind(...values: unknown[]): Statement;
  first(): Promise<Record<string, unknown> | null>;
  all(): Promise<{ results: Record<string, unknown>[] }>;
  run(): Promise<unknown>;
}
export interface Env {
  DB: { prepare(sql: string): Statement; batch(statements: Statement[]): Promise<unknown> };
  EMAIL_FROM: string;
  /** Public. Empty until there is one: the Google button is then hidden. */
  GOOGLE_CLIENT_ID?: string;
  /** A secret. Without it no code is sent: an account opens at once, unverified, and a forgotten password cannot be replaced. */
  RESEND_API_KEY?: string;
}

const MINUTE = 60_000,
  HOUR = 60 * MINUTE;
export const DAY = 24 * HOUR;
const CODE_MINUTES = 10,
  CODE_TRIES = 5,
  SESSION_DAYS = 30;
const SESSION = "__Host-kestrel-session",
  GOOGLE = "__Host-kestrel-google";

/** An answer to give the person as it is. */
export class Refusal extends Error {
  status: number;
  constructor(message: string, status = 400) {
    super(message);
    this.status = status;
  }
}

const sha256 = (value: string) => createHash("sha256").update(value).digest("hex");
const token = () => randomBytes(32).toString("base64url");
const same = (a: string, b: string) => a.length === b.length && timingSafeEqual(Buffer.from(a), Buffer.from(b));

// scrypt at one of OWASP's settings: 16 MB and about 0.1 s of processor time a try.
const COST = { N: 2 ** 14, r: 8, p: 5 };
const derive = (password: string, salt: string) =>
  new Promise<string>((done, fail) => scrypt(password.normalize("NFKC"), salt, 32, COST, (error, key) => (error ? fail(error) : done(key.toString("base64url")))));
async function hashPassword(password: string) {
  const salt = randomBytes(16).toString("base64url");
  return `${salt}:${await derive(password, salt)}`;
}
async function passwordMatches(password: string, stored: unknown) {
  // With no account the same work is done, so the time taken does not tell which addresses have one.
  const [salt, key] = typeof stored === "string" ? stored.split(":") : ["AAAAAAAAAAAAAAAAAAAAAA", ""];
  return same(await derive(password, salt), key);
}

/** Counts this request against `key`, in one statement so that requests at once cannot share a count, and says how many are left. */
export async function limit(db: Env["DB"], now: number, key: string, most: number, window: number, message: string, status = 429) {
  const row = await db
    .prepare(
      `INSERT INTO RateLimit (key, count, resetAt) VALUES (?1, 1, ?2) ON CONFLICT(key) DO UPDATE SET
         count = CASE WHEN resetAt <= ?3 THEN 1 ELSE count + 1 END,
         resetAt = CASE WHEN resetAt <= ?3 THEN ?2 ELSE resetAt END
       RETURNING count`,
    )
    .bind(key, now + window, now)
    .first();
  if (Number(row?.count) > most) throw new Refusal(message, status);
  return most - Number(row?.count);
}
/** The visitor's address as Cloudflare saw it; IPv6 by its /64, all of which one subscriber holds. */
export function visitor(request: Request) {
  const ip = request.headers.get("cf-connecting-ip") ?? "unknown";
  if (!ip.includes(":")) return ip;
  const mapped = ip.match(/^(?:::ffff:|(?:0+:){5}ffff:)(\d+\.\d+\.\d+\.\d+)$/i);
  if (mapped) return mapped[1];
  const [head, tail] = ip.split("::");
  const left = head ? head.split(":") : [],
    right = tail ? tail.split(":") : [];
  const groups = tail === undefined ? left : [...left, ...Array<string>(Math.max(0, 8 - left.length - right.length)).fill("0"), ...right];
  if (groups.length < 4) return ip;
  const parsed = groups.slice(0, 4).map((g) => (/^[0-9a-fA-F]{1,4}$/.test(g) ? parseInt(g, 16).toString(16) : null));
  return parsed.includes(null) ? ip : parsed.join(":");
}

const cookie = (request: Request, name: string) =>
  request.headers.get("cookie")?.split(/;\s*/).find((c) => c.startsWith(name + "="))?.slice(name.length + 1);
const setCookie = (name: string, value: string, seconds: number, sameSite = "Lax") =>
  `${name}=${value}; Path=/; Max-Age=${seconds}; HttpOnly; Secure; SameSite=${sameSite}`;

const WRONG = "Incorrect username, email or password.";
/** Someone who came in with a password gives its hash too: if it was replaced since it was checked, by a
 *  code or by Google proving the address, they get no session. */
async function startSession(db: Env["DB"], userId: unknown, now: number, passwordHash?: unknown) {
  const id = token();
  await db.batch([db.prepare("DELETE FROM Session WHERE expiresAt <= ?").bind(now), db.prepare("DELETE FROM RateLimit WHERE resetAt <= ?").bind(now)]);
  const begun = await db
    .prepare("INSERT INTO Session (id, userId, expiresAt) SELECT ?1, id, ?2 FROM User WHERE id = ?3 AND (?4 IS NULL OR passwordHash = ?4) RETURNING id")
    .bind(sha256(id), now + SESSION_DAYS * DAY, userId, passwordHash ?? null)
    .first();
  if (!begun) throw new Refusal(WRONG, 401);
  return setCookie(SESSION, id, (SESSION_DAYS * DAY) / 1000);
}

export function json(body: unknown, status = 200, cookies: string[] = []) {
  const headers = new Headers({ "content-type": "application/json", "cache-control": "no-store" });
  for (const c of cookies) headers.append("set-cookie", c);
  return new Response(JSON.stringify(body), { status, headers });
}

// --- email and password

function address(value: unknown) {
  const email = String(value ?? "").trim().toLowerCase();
  if (email.length > 254 || !/^[^\s@<>"]+@[^\s@<>"]+\.[^\s@<>"]+$/.test(email)) throw new Refusal("Enter a valid email address.");
  return email;
}

const TAKEN = "That username is taken. Pick another.";
/** The username asked for, if it is free. Null where none was sent: a new password for an old account. */
async function freeName(db: Env["DB"], username: unknown) {
  if (username === undefined) return null;
  const wrong = usernameError(username);
  if (wrong) throw new Refusal(wrong);
  if (await db.prepare("SELECT 1 AS yes FROM User WHERE username = ?").bind(username).first()) throw new Refusal(TAKEN, 409);
  return username as string;
}

/** With no way to send a code yet, a new address gets its account at once. One that has an account is
 *  refused: without the code, anyone could set its password. */
async function openUnverified(env: Env, email: string, username: string | null, password: string, now: number) {
  const hash = await hashPassword(password);
  const user = await env.DB.prepare("INSERT INTO User (id, email, username, passwordHash, createdAt) VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING RETURNING id")
    .bind(crypto.randomUUID(), email, username, hash, now)
    .first();
  if (!user && !(await env.DB.prepare("SELECT 1 AS yes FROM User WHERE email = ?").bind(email).first())) throw new Refusal(TAKEN, 409);
  if (!user) throw new Refusal(`This address already has an account. Sign in${env.GOOGLE_CLIENT_ID ? ", or continue with Google" : ""}.`, 409);
  return json({ email, username }, 200, [await startSession(env.DB, user.id, now, hash)]);
}

/** Emails a code. Nothing is created or changed until it comes back. An address that has an account
 *  gets a code too, and gives it a new password: that is also how a forgotten one is replaced, and
 *  the answer never tells who has an account. */
async function register(env: Env, request: Request, body: Record<string, unknown>, now: number) {
  const email = address(body.email),
    wrong = passwordError(body.password);
  if (wrong) throw new Refusal(wrong);
  if (!env.RESEND_API_KEY) {
    // Refused tries count too, and a school or an office may share one address.
    await limit(env.DB, now, `new:${visitor(request)}`, 50, DAY, "Too many accounts were made from here today. Try again tomorrow.");
    return openUnverified(env, email, await freeName(env.DB, body.username), body.password as string, now);
  }
  const daily = "Too many codes were requested today. Try again tomorrow.";
  // By visitor first, so one over the limit cannot probe usernames or use up someone else's codes.
  await limit(env.DB, now, `code:ip:${visitor(request)}`, 10, DAY, daily);
  const username = await freeName(env.DB, body.username);
  await limit(env.DB, now, `code:${email}:${visitor(request)}`, 5, DAY, daily);
  await limit(env.DB, now, `code:${email}`, 1, MINUTE, "A code was sent less than a minute ago. Check your inbox, or try again in a minute.");
  await limit(env.DB, now, `code:day:${email}`, 20, DAY, daily);
  await limit(env.DB, now, "code:all", 90, DAY, daily); // Resend's free plan sends 100 a day
  const known = await env.DB.prepare("SELECT 1 AS yes FROM User WHERE email = ?").bind(email).first();
  const challenge = token(),
    code = String(randomInt(1_000_000)).padStart(6, "0");
  await env.DB.batch([
    env.DB.prepare("DELETE FROM Pending WHERE expiresAt <= ?").bind(now),
    env.DB
      .prepare("INSERT INTO Pending (id, email, username, passwordHash, codeHash, expiresAt) VALUES (?, ?, ?, ?, ?, ?)")
      .bind(sha256(challenge), email, username, await hashPassword(body.password as string), sha256(`${challenge}:${code}`), now + CODE_MINUTES * MINUTE),
  ]);
  const why = known
    ? "Someone asked to set a new password for your Kestrel Autonomy account. If it was not you, ignore this email and do not share the code: your password stays as it is."
    : "Enter it where you started signing up for Kestrel Autonomy. If you did not ask for it, you can ignore this email.";
  const sent = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${env.RESEND_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({
      from: env.EMAIL_FROM,
      to: email,
      subject: "Your Kestrel verification code",
      text: `Your Kestrel verification code is ${code}. It expires in ${CODE_MINUTES} minutes.\n\n${why}`,
      html: `<div style="background:#050506;color:#eaeaea;font:16px/1.5 Helvetica,Arial,sans-serif;padding:40px 24px"><div style="max-width:440px;margin:auto">
<p style="margin:0 0 28px;font-size:20px">Kestrel Autonomy</p>
<p style="margin:0 0 12px;color:#a5a5a5">Your verification code</p>
<p style="margin:0 0 12px;padding:18px 0;border:1px solid #ff6343;text-align:center;font:500 34px/1 Consolas,Menlo,monospace;letter-spacing:10px;text-indent:10px">${code}</p>
<p style="margin:0 0 28px;color:#a5a5a5">It expires in ${CODE_MINUTES} minutes.</p>
<p style="margin:0;color:#a5a5a5;font-size:14px">${why}</p></div></div>`,
    }),
  }).then(
    (r) => r.ok || (console.error("Resend answered", r.status), false),
    () => false,
  );
  if (!sent) {
    await env.DB.prepare("UPDATE RateLimit SET count = MAX(0, count - 1) WHERE key = 'code:all'").run();
    throw new Refusal("Could not send the email. Try again in a minute.", 502);
  }
  return json({ challenge, email });
}

async function verify(env: Env, body: Record<string, unknown>, now: number) {
  const { challenge, code } = body;
  if (typeof challenge !== "string" || typeof code !== "string" || !/^\d{6}$/.test(code)) throw new Refusal("Enter the six-digit code from your email.");
  // Every try counts, the right one too, so a code never gets more than five, even all at once.
  const row = await env.DB.prepare(
    "UPDATE Pending SET attempts = attempts + 1 WHERE id = ? AND attempts < ? AND expiresAt > ? RETURNING email, username, passwordHash, codeHash",
  )
    .bind(sha256(challenge), CODE_TRIES, now)
    .first();
  if (!row || !same(String(row.codeHash), sha256(`${challenge}:${code}`))) throw new Refusal("That code is wrong, used or expired. Check your email or start over.", 401);
  // A proven account keeps the username it has. One that somebody opened with this address before it was
  // proved loses theirs, like the password. A name taken meanwhile is left out, and asked for again.
  const user = await env.DB.prepare(
    `INSERT INTO User (id, email, username, passwordHash, verified, createdAt)
       VALUES (?1, ?2, (SELECT ?5 WHERE NOT EXISTS (SELECT 1 FROM User WHERE username = ?5)), ?3, 1, ?4)
     ON CONFLICT(email) DO UPDATE SET passwordHash = ?3, verified = 1,
       username = CASE WHEN verified THEN COALESCE(username, excluded.username) ELSE excluded.username END RETURNING id, username`,
  )
    .bind(crypto.randomUUID(), row.email, row.passwordHash, now, row.username)
    .first();
  // A new password ends every session the old one started.
  await env.DB.batch([
    env.DB.prepare("DELETE FROM Pending WHERE email = ?").bind(row.email),
    env.DB.prepare("DELETE FROM Session WHERE userId = ?").bind(user!.id),
  ]);
  return json({ email: row.email, username: user!.username }, 200, [await startSession(env.DB, user!.id, now)]);
}

async function signIn(env: Env, request: Request, body: Record<string, unknown>, now: number) {
  const login = String(body.email ?? "").trim().toLowerCase().slice(0, 254), // or the username, which has no @
    password = String(body.password ?? "").slice(0, 1000),
    ip = visitor(request),
    slow = "Too many tries. Wait a while, or set a new password.";
  await limit(env.DB, now, `in:ip:${ip}`, 20, 15 * MINUTE, slow);
  await limit(env.DB, now, `in:${login}:${ip}`, 10, HOUR, slow);
  const user = await env.DB.prepare(`SELECT id, email, username, passwordHash FROM User WHERE ${login.includes("@") ? "email" : "username"} = ?`).bind(login).first(),
    matches = await passwordMatches(password, user?.passwordHash);
  // One count for both ways in, and loose, so a stranger cannot easily lock someone out. Reaching it looks
  // like a wrong password: anything else would tell whose email goes with a public username.
  await limit(env.DB, now, `in:${user?.email ?? login}`, 100, HOUR, WRONG, 401);
  if (!matches || !user) throw new Refusal(WRONG, 401);
  return json({ email: user.email, username: user.username }, 200, [await startSession(env.DB, user.id, now, user.passwordHash)]);
}

// --- Google, by OpenID Connect's implicit flow: Google posts a signed token straight back, so there
// is no client secret to keep. The nonce ties the token to the browser that asked for it.

/** Only a page of this site, as a whole address: the path alone may start with two slashes, which a browser
 *  reads as another site ("/.//evil.example"). */
export function ownPage(next: unknown, origin: string) {
  try {
    const url = new URL(String(next ?? "/"), origin);
    if (url.origin === origin) return url.href;
  } catch {} // not an address
  return origin + "/";
}

const goTo = (location: string, headers = new Headers()) => {
  headers.set("location", location);
  headers.set("cache-control", "no-store");
  return new Response(null, { status: 303, headers });
};
const FAILED = "/sign-in.html?error=google";

function toGoogle(env: Env, url: URL) {
  if (!env.GOOGLE_CLIENT_ID) return goTo(FAILED);
  const nonce = token(),
    next = url.searchParams.has("popup") ? "" : ownPage(url.searchParams.get("next"), url.origin),
    to = new URL("https://accounts.google.com/o/oauth2/v2/auth");
  to.search = new URLSearchParams({
    client_id: env.GOOGLE_CLIENT_ID,
    redirect_uri: `${url.origin}/api/auth/google/callback`,
    response_type: "id_token",
    response_mode: "form_post",
    scope: "openid email",
    nonce: sha256(nonce),
    prompt: "select_account",
  }).toString();
  // SameSite=None: Google's answer is a POST from its own site, which a Lax cookie would not come with.
  return goTo(to.href, new Headers({ "set-cookie": setCookie(GOOGLE, encodeURIComponent(JSON.stringify([nonce, next])), 600, "None") }));
}

/** The verified email in Google's token, or null. */
export async function googleEmail(idToken: string, clientId: string, nonce: string, keys: (JsonWebKey & { kid?: string })[], now: number) {
  try {
    const [head, body, signature] = idToken.split("."),
      part = (s: string) => JSON.parse(Buffer.from(s, "base64url").toString()) as Record<string, unknown>;
    const { alg, kid } = part(head),
      claims = part(body),
      jwk = keys.find((k) => k.kid === kid);
    if (alg !== "RS256" || !jwk) return null;
    const rsa = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
      key = await crypto.subtle.importKey("jwk", jwk, rsa, false, ["verify"]);
    if (!(await crypto.subtle.verify(rsa, key, Buffer.from(signature, "base64url"), Buffer.from(`${head}.${body}`)))) return null;
    const ours =
      (claims.iss === "https://accounts.google.com" || claims.iss === "accounts.google.com") &&
      claims.aud === clientId &&
      claims.nonce === nonce &&
      Number(claims.exp) * 1000 > now &&
      claims.email_verified === true;
    return ours ? address(claims.email) : null;
  } catch {
    return null;
  }
}

async function fromGoogle(env: Env, request: Request, url: URL, now: number) {
  const headers = new Headers({ "set-cookie": setCookie(GOOGLE, "", 0, "None") });
  let nonce: unknown, next: unknown;
  try {
    [nonce, next] = JSON.parse(decodeURIComponent(cookie(request, GOOGLE)!)) as unknown[];
  } catch {
    return goTo(FAILED, headers); // it took over ten minutes, or did not start here
  }
  const answer = (await request.formData().catch(() => null))?.get("id_token");
  if (!env.GOOGLE_CLIENT_ID || typeof answer !== "string") return goTo(FAILED, headers);
  const { keys } = await fetch("https://www.googleapis.com/oauth2/v3/certs").then((r) => r.json() as Promise<{ keys: JsonWebKey[] }>);
  const email = await googleEmail(answer, env.GOOGLE_CLIENT_ID, sha256(String(nonce)), keys, now);
  if (!email) return goTo(FAILED, headers);
  // A code and Google both prove the address, so they lead to the same account. Someone else may have
  // opened an unverified one with this address: its password, username and sessions end here, in one transaction.
  await env.DB.batch([
    env.DB.prepare("DELETE FROM Session WHERE userId IN (SELECT id FROM User WHERE email = ? AND verified = 0)").bind(email),
    env.DB
      .prepare(
        `INSERT INTO User (id, email, verified, createdAt) VALUES (?, ?, 1, ?)
         ON CONFLICT(email) DO UPDATE SET passwordHash = CASE WHEN verified THEN passwordHash END, username = CASE WHEN verified THEN username END, verified = 1`,
      )
      .bind(crypto.randomUUID(), email, now),
  ]);
  const user = await env.DB.prepare("SELECT id FROM User WHERE email = ?").bind(email).first();
  headers.append("set-cookie", await startSession(env.DB, user!.id, now));
  if (next !== "") return goTo(ownPage(next, url.origin), headers);
  // The small window the 10-minute prompt opened: tell the page behind it, and close.
  headers.set("content-type", "text/html; charset=utf-8");
  headers.set("cache-control", "no-store");
  const page = `<!doctype html><title>Signed in</title><body style="background:#050506;color:#eaeaea;font:18px sans-serif;padding:2em">Signed in. You can close this window.
<script>new BroadcastChannel("kestrel-account").postMessage("signed-in");close()</script>`;
  return new Response(page, { headers });
}

// --- the Worker

export interface Person {
  id: string;
  email: string;
  username: string | null;
}
export async function signedIn(request: Request, env: Pick<Env, "DB">, now: number) {
  const id = cookie(request, SESSION);
  if (!id) return null;
  return (await env.DB.prepare("SELECT User.id, User.email, User.username FROM Session JOIN User ON User.id = Session.userId WHERE Session.id = ? AND Session.expiresAt > ?")
    .bind(sha256(id), now)
    .first()) as Person | null;
}

/** For an account that has no username yet. It is chosen once. */
async function chooseName(env: Env, request: Request, body: Record<string, unknown>, now: number) {
  const user = await signedIn(request, env, now);
  if (!user) throw new Refusal("Sign in first.", 401);
  if (user.username) return json({ email: user.email, username: user.username });
  const username = await freeName(env.DB, body.username ?? "");
  const named = await env.DB.prepare("UPDATE OR IGNORE User SET username = ? WHERE id = ? AND username IS NULL RETURNING username").bind(username, user.id).first();
  if (!named) throw new Refusal(TAKEN, 409);
  return json({ email: user.email, username });
}

async function handle(request: Request, env: Env, now: number): Promise<Response> {
  const url = new URL(request.url),
    route = `${request.method} ${url.pathname}`;
  if (route === "GET /api/auth/session") {
    const user = await signedIn(request, env, now);
    return json({ email: user?.email ?? null, username: user?.username ?? null, google: Boolean(env.GOOGLE_CLIENT_ID), codes: Boolean(env.RESEND_API_KEY) });
  }
  if (route === "GET /api/auth/google") return toGoogle(env, url);
  if (route === "POST /api/auth/google/callback") return fromGoogle(env, request, url, now);
  if (request.method === "POST" && url.pathname.startsWith("/api/auth/")) {
    // Our own pages only: another site cannot sign anyone in or out.
    if (request.headers.get("origin") !== url.origin) throw new Refusal("Open this from the Kestrel site.", 403);
    if (route === "POST /api/auth/sign-out") {
      await env.DB.prepare("DELETE FROM Session WHERE id = ?")
        .bind(sha256(cookie(request, SESSION) ?? ""))
        .run();
      return json({ email: null }, 200, [setCookie(SESSION, "", 0)]);
    }
    const body = (await request.json().catch(() => null)) as Record<string, unknown> | null;
    if (!body || typeof body !== "object") throw new Refusal("That request could not be read.");
    if (route === "POST /api/auth/register") return await register(env, request, body, now);
    if (route === "POST /api/auth/verify") return await verify(env, body, now);
    if (route === "POST /api/auth/sign-in") return await signIn(env, request, body, now);
    if (route === "POST /api/auth/username") return await chooseName(env, request, body, now);
  }
  return url.pathname.startsWith("/api/") ? json({ error: "Not found" }, 404) : new Response("Not found", { status: 404 });
}

export default {
  async fetch(request: Request, env: Env, _context?: unknown, now = Date.now()) {
    try {
      return await handle(request, env, now);
    } catch (error) {
      if (error instanceof Refusal) return json({ error: error.message }, error.status);
      console.error(error);
      return json({ error: "Something went wrong. Please try again." }, 500);
    }
  },
};
