// The accounts Worker on a real SQLite database (D1 is SQLite), with Resend and Google played by the test.
import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import worker, { googleEmail, ownPage, visitor, type Env } from "../../worker/accounts.ts";
import { passwordError, passwordStrength } from "../../dashboard/password-rules.ts";
import { usernameError } from "../../dashboard/username-rules.ts";
import { d1 } from "./d1.ts";

const SITE = "https://kestrel-autonomy.com",
  PASSWORD = "falcon-dive-9",
  MINUTE = 60_000;

/** A visitor with a cookie jar, a mailbox and a clock. */
function site(extra: Partial<Env> = {}) {
  const env: Env = { DB: d1(), EMAIL_FROM: "Kestrel <a@b.c>", RESEND_API_KEY: "test", ...extra },
    mail: { to: string; text: string; html: string; code: string }[] = [],
    jar = new Map<string, string>();
  const s = {
    env, mail, jar, now: Date.UTC(2026, 11, 24), delivers: true,
    async ask(path: string, body?: unknown, { origin = SITE, ip = "192.0.2.1" }: { origin?: string; ip?: string } = {}) {
      const real = globalThis.fetch;
      globalThis.fetch = async (url, init) => {
        assert.equal(String(url), "https://api.resend.com/emails");
        const m = JSON.parse(String(init!.body)) as { to: string; text: string; html: string };
        if (s.delivers) mail.push({ ...m, code: m.text.match(/\d{6}/)![0] });
        return new Response("{}", { status: s.delivers ? 200 : 500 });
      };
      try {
        const headers = new Headers({ cookie: [...jar].map(([k, v]) => `${k}=${v}`).join("; "), "cf-connecting-ip": ip });
        if (body !== undefined) headers.set("origin", origin);
        const r = await worker.fetch(new Request(SITE + path, { method: body === undefined ? "GET" : "POST", headers, body: body === undefined ? undefined : JSON.stringify(body) }), s.env, undefined, s.now);
        for (const c of r.headers.getSetCookie()) {
          assert.match(c, /; HttpOnly; Secure; SameSite=(Lax|None)$/);
          const [, name, value] = c.match(/^([^=]+)=([^;]*)/)!;
          if (value) jar.set(name, value);
          else jar.delete(name);
        }
        const text = await r.text();
        return { status: r.status, headers: r.headers, body: text.startsWith("{") ? (JSON.parse(text) as Record<string, string>) : {} };
      } finally {
        globalThis.fetch = real;
      }
    },
    who: async () => (await s.ask("/api/auth/session")).body.email,
    name: async () => (await s.ask("/api/auth/session")).body.username,
    async join(email = "ada@example.com", password = PASSWORD, username?: string) {
      const { challenge } = (await s.ask("/api/auth/register", { email, username, password })).body;
      return s.ask("/api/auth/verify", { challenge, code: mail.at(-1)!.code });
    },
  };
  return s;
}

test("the password rules are FearGreedFlow's, and the meter says what is missing", () => {
  for (const [password, label, score, ok] of [["", "", 0, false], ["a", "Too short", 1, false], ["abcdefgh", "Add a number", 1, false], ["abcdefg1", "Add a symbol", 2, false],
    ["abcdef1!", "Good", 3, true], ["Abcdef1!", "Strong", 4, true], ["abcdefghij1!", "Strong", 4, true]] as const) {
    assert.deepEqual(passwordStrength(password), { score, ok, label });
    assert.equal(passwordError(password) === null, ok);
  }
  assert.ok(passwordError("1!" + "a".repeat(127)) && passwordError(12345678) && passwordError("pass word1"));
});

test("a six-digit code from the email makes the account, and only then", async () => {
  const s = site();
  assert.equal(await s.who(), null);
  const asked = await s.ask("/api/auth/register", { email: " Ada@Example.com ", password: PASSWORD });
  assert.equal(asked.status, 200);
  assert.equal(s.mail[0].to, "ada@example.com");
  assert.ok(s.mail[0].html.includes(s.mail[0].code) && !JSON.stringify(asked.body).includes(s.mail[0].code));
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ada@example.com", password: PASSWORD })).status, 401);
  assert.equal((await s.ask("/api/auth/verify", { challenge: asked.body.challenge, code: s.mail[0].code })).status, 200);
  assert.equal(await s.who(), "ada@example.com");
  assert.equal((await s.ask("/api/auth/verify", { challenge: asked.body.challenge, code: s.mail[0].code })).status, 401); // used
  await s.ask("/api/auth/sign-out", {});
  assert.equal(await s.who(), null);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ADA@example.com", password: "falcon-dive-8" })).status, 401);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ADA@example.com", password: PASSWORD })).status, 200);
  assert.equal(await s.who(), "ada@example.com");
  s.now += 31 * 24 * 60 * MINUTE;
  assert.equal(await s.who(), null); // a session lasts 30 days
});

test("a code gets five tries and ten minutes", async () => {
  const s = site();
  const start = async () => (s.now += 2 * MINUTE, (await s.ask("/api/auth/register", { email: "ada@example.com", password: PASSWORD })).body.challenge);
  let challenge = await start();
  const { code } = s.mail.at(-1)!,
    wrong = code === "000000" ? "000001" : "000000";
  for (let i = 0; i < 5; i++) assert.equal((await s.ask("/api/auth/verify", { challenge, code: wrong })).status, 401);
  assert.equal((await s.ask("/api/auth/verify", { challenge, code })).status, 401);
  challenge = await start();
  s.now += 11 * MINUTE;
  assert.equal((await s.ask("/api/auth/verify", { challenge, code: s.mail.at(-1)!.code })).status, 401);
  for (const bad of ["12345", "abcdef", 123456, null]) assert.equal((await s.ask("/api/auth/verify", { challenge, code: bad })).status, 400);
});

test("signing up again with the same address sets a new password and ends the old sessions", async () => {
  const s = site(), other = site();
  await s.join();
  other.env = s.env;
  other.jar.set("__Host-kestrel-session", s.jar.get("__Host-kestrel-session")!);
  assert.equal(await other.who(), "ada@example.com");
  s.now += 2 * MINUTE;
  const again = await s.ask("/api/auth/register", { email: "ada@example.com", password: "new-wings-22" });
  assert.deepEqual(Object.keys(again.body), ["challenge", "email"]); // the same answer as for a new address
  assert.match(s.mail[1].text, /new password/);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ada@example.com", password: PASSWORD })).status, 200); // unchanged until the code comes back
  await s.ask("/api/auth/verify", { challenge: again.body.challenge, code: s.mail[1].code });
  assert.equal(await other.who(), null);
  assert.equal(await s.who(), "ada@example.com");
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ada@example.com", password: PASSWORD })).status, 401);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ada@example.com", password: "new-wings-22" })).status, 200);
});

test("bad details, other sites, floods and a mail failure are refused", async () => {
  const s = site();
  for (const body of [{ email: "nobody", password: PASSWORD }, { email: "a@b.co", password: "short1!" }, { email: "a@b.co", password: "nosymbol1" }, { email: "<x>@b.co", password: PASSWORD }, [], "x"])
    assert.equal((await s.ask("/api/auth/register", body)).status, 400);
  assert.equal((await s.ask("/api/auth/register", { email: "a@b.co", password: PASSWORD }, { origin: "https://evil.example" })).status, 403);
  assert.equal(s.mail.length, 0);
  await s.ask("/api/auth/register", { email: "a@b.co", password: PASSWORD });
  assert.equal((await s.ask("/api/auth/register", { email: "a@b.co", password: PASSWORD })).status, 429); // twice in a minute
  for (let i = 0; i < 12; i++) await s.ask("/api/auth/register", { email: `a${i}@b.co`, password: PASSWORD });
  assert.equal(s.mail.length, 9); // ten requests a day from one visitor, and the refused one counts
  // Username checks happen after the per-IP limit, so probing taken names is also capped.
  const prober = site();
  await prober.join("taken@example.com", PASSWORD, "TakenName");
  for (let i = 0; i < 9; i++) assert.equal((await prober.ask("/api/auth/register", { email: `p${i}@b.co`, username: "TakenName", password: PASSWORD })).status, 409);
  assert.equal((await prober.ask("/api/auth/register", { email: "p99@b.co", username: "TakenName", password: PASSWORD })).status, 429);
  for (let i = 0; i < 10; i++) assert.equal((await s.ask("/api/auth/sign-in", { email: "a@b.co", password: "guess" })).status, 401);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "a@b.co", password: "guess" })).status, 429);
  const down = site();
  down.delivers = false;
  assert.equal((await down.ask("/api/auth/register", { email: "a@b.co", password: PASSWORD })).status, 502);
  assert.equal((await down.env.DB.prepare("SELECT count FROM RateLimit WHERE key = 'code:all'").first())!.count, 0);
  assert.equal((await s.ask("/api/nothing")).status, 404);
});

test("until codes can be emailed, a new address gets its account at once, and a taken one cannot be taken over", async () => {
  const s = site({ RESEND_API_KEY: undefined });
  assert.deepEqual((await s.ask("/api/auth/session")).body, { email: null, username: null, google: false, codes: false });
  assert.deepEqual((await s.ask("/api/auth/register", { email: "ada@example.com", username: "Ada_L", password: PASSWORD })).body, { email: "ada@example.com", username: "Ada_L" });
  assert.equal(await s.who(), "ada@example.com");
  const stranger = site();
  stranger.env = s.env;
  assert.equal((await stranger.ask("/api/auth/register", { email: "ada@example.com", password: "stolen-wings-1" })).status, 409);
  assert.equal(await stranger.who(), null);
  assert.equal((await stranger.ask("/api/auth/sign-in", { email: "ada@example.com", password: "stolen-wings-1" })).status, 401);
  // A class behind one address gets in, and somebody who tries without end does not. Refused tries count.
  for (let i = 3; i <= 50; i++) assert.equal((await s.ask("/api/auth/register", { email: `a${i}@b.co`, username: "ada_l", password: PASSWORD })).status, 409);
  assert.equal((await s.ask("/api/auth/register", { email: "last@b.co", password: PASSWORD })).status, 429);
  // Once there are codes, one proves the address and sets the password.
  s.env.RESEND_API_KEY = "test";
  await s.join("ada@example.com", "new-wings-22");
  assert.equal((await s.env.DB.prepare("SELECT verified FROM User").first())!.verified, 1);
  assert.equal(await s.name(), null); // whoever opened it unproved could have chosen the name too
});

test("the limits on signing in never tell which email goes with a username", async () => {
  const s = site();
  await s.join("ada@example.com", PASSWORD, "Ada_L");
  const guess = async (email: string, ip: string) => (await s.ask("/api/auth/sign-in", { email, password: "guess" }, { ip })).status;
  for (let i = 0; i < 10; i++) assert.equal(await guess("ada@example.com", "198.51.100.1"), 401);
  assert.equal(await guess("ada@example.com", "198.51.100.1"), 429);
  assert.equal(await guess("ada_l", "198.51.100.1"), 401); // as for any other name
  // The count for the whole account is reached from many addresses, and looks like a wrong password.
  for (let i = 0; i < 90; i++) assert.equal(await guess("ada@example.com", "203.0.113." + i), 401);
  for (const name of ["ada_l", "nobody"]) assert.equal(await guess(name, "192.0.2.9"), 401);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ada_l", password: PASSWORD }, { ip: "192.0.2.9" })).status, 401);
  s.now += 61 * MINUTE;
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ada_l", password: PASSWORD }, { ip: "192.0.2.9" })).status, 200);
});

test("a password replaced while it is being checked opens no session", async () => {
  // Just before the session is written, a code or Google proves the address and the password goes.
  const overtake = (s: ReturnType<typeof site>) => {
    const { prepare } = s.env.DB;
    s.env.DB.prepare = (sql) => {
      const statement = prepare(sql);
      if (!sql.startsWith("INSERT INTO Session")) return statement;
      return { ...statement, bind: (...v) => ({ ...statement.bind(...v), first: async () => (await prepare("UPDATE User SET passwordHash = NULL, verified = 1").run(), statement.bind(...v).first()) }) };
    };
  };
  const signingIn = site({ RESEND_API_KEY: undefined }), signingUp = site({ RESEND_API_KEY: undefined });
  await signingIn.ask("/api/auth/register", { email: "ada@example.com", password: PASSWORD });
  await signingIn.ask("/api/auth/sign-out", {});
  overtake(signingIn);
  assert.equal((await signingIn.ask("/api/auth/sign-in", { email: "ada@example.com", password: PASSWORD })).status, 401);
  overtake(signingUp);
  assert.equal((await signingUp.ask("/api/auth/register", { email: "ada@example.com", password: PASSWORD })).status, 401);
  for (const s of [signingIn, signingUp]) {
    assert.equal(await s.who(), null);
    assert.equal((await s.env.DB.prepare("SELECT count(*) AS n FROM Session").first())!.n, 0);
  }
});

test("a visitor over the limit cannot use up someone else's codes", async () => {
  const s = site();
  const ask = (email: string, ip: string) => (s.now += 2 * MINUTE, s.ask("/api/auth/register", { email, password: PASSWORD }, { ip }));
  for (let i = 0; i < 25; i++) await ask("ada@example.com", "198.51.100.9");
  assert.equal(s.mail.length, 5);
  assert.equal((await ask("ada@example.com", "192.0.2.1")).status, 200);
});

test("a username is unique whatever its case, signs in like the email, and is kept through a new password", async () => {
  for (const good of ["Ada", "ada_lovelace_1815", "x_1", "pilotka"]) assert.equal(usernameError(good), null, good);
  for (const bad of ["ab", "a".repeat(21), "Ada L", "ada@x", "Adä", "guest", "Guest_4821", "Admin", "KestrelTeam", "Pilot4821", "pilot_1", "", null, 123, undefined]) assert.ok(usernameError(bad), String(bad));
  const s = site(), other = site();
  other.env = s.env;
  assert.equal((await s.ask("/api/auth/register", { email: "ada@example.com", username: "no spaces", password: PASSWORD })).status, 400);
  await s.join("ada@example.com", PASSWORD, "Ada_L");
  assert.equal(await s.name(), "Ada_L");
  assert.equal((await other.ask("/api/auth/register", { email: "bob@example.com", username: "ADA_l", password: PASSWORD })).status, 409);
  await s.ask("/api/auth/sign-out", {});
  assert.equal((await s.ask("/api/auth/sign-in", { email: " ada_l ", password: "falcon-dive-8" })).status, 401);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "nobody", password: PASSWORD })).status, 401);
  assert.deepEqual((await s.ask("/api/auth/sign-in", { email: " ada_l ", password: PASSWORD })).body, { email: "ada@example.com", username: "Ada_L" });
  // A forgotten password, and someone signing up again with another name.
  for (const username of [undefined, "Somebody"]) {
    s.now += 2 * MINUTE;
    await s.join("ada@example.com", "new-wings-22", username);
    assert.equal(await s.name(), "Ada_L");
  }
});

test("someone without a username chooses one, once", async () => {
  const s = site(), other = site();
  other.env = s.env;
  assert.equal((await s.ask("/api/auth/username", { username: "Ada_L" })).status, 401);
  await s.join();
  assert.equal(await s.name(), null);
  assert.equal((await s.ask("/api/auth/username", { username: "guest1" })).status, 400);
  assert.equal((await s.ask("/api/auth/username", {})).status, 400);
  assert.equal((await s.ask("/api/auth/username", { username: "Ada_L" }, { origin: "https://evil.example" })).status, 403);
  assert.equal((await s.ask("/api/auth/username", { username: "Ada_L" })).body.username, "Ada_L");
  assert.equal((await s.ask("/api/auth/username", { username: "Changed" })).body.username, "Ada_L");
  await other.join("bob@example.com");
  assert.equal((await other.ask("/api/auth/username", { username: "ada_L" })).status, 409);
  assert.equal(await other.name(), null);
  // The name goes while the code is on its way: the account opens without one.
  const late = site();
  late.env = s.env;
  const { challenge } = (await late.ask("/api/auth/register", { email: "eve@example.com", username: "Same", password: PASSWORD })).body;
  assert.equal((await other.ask("/api/auth/username", { username: "same" })).status, 200);
  const opened = await late.ask("/api/auth/verify", { challenge, code: late.mail.at(-1)!.code });
  assert.deepEqual([opened.status, opened.body.username], [200, null]);
});

test("nothing that opens an account is stored in the clear", async () => {
  const s = site();
  const { challenge } = (await s.ask("/api/auth/register", { email: "ada@example.com", password: PASSWORD })).body;
  const pending = JSON.stringify(await s.env.DB.prepare("SELECT * FROM Pending").first());
  for (const secret of [challenge, s.mail[0].code, PASSWORD]) assert.ok(!pending.includes(secret));
  await s.ask("/api/auth/verify", { challenge, code: s.mail[0].code });
  const kept = JSON.stringify([await s.env.DB.prepare("SELECT * FROM User").first(), await s.env.DB.prepare("SELECT * FROM Session").first()]);
  for (const secret of [PASSWORD, s.jar.get("__Host-kestrel-session")!]) assert.ok(!kept.includes(secret));
});

test("Google's token counts only if Google signed it, for this site, this browser and a verified address", async () => {
  const rsa = { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]) };
  const [pair, stranger] = [await crypto.subtle.generateKey(rsa, true, ["sign", "verify"]), await crypto.subtle.generateKey(rsa, true, ["sign", "verify"])];
  const keys = [{ ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "k1" }];
  const now = Date.UTC(2026, 11, 24),
    good = { iss: "https://accounts.google.com", aud: "client", nonce: "n", exp: now / 1000 + 60, email: "Ada@Example.com", email_verified: true };
  const sign = async (claims: object, head: object = { alg: "RS256", kid: "k1" }, key = pair.privateKey) => {
    const text = [head, claims].map((x) => Buffer.from(JSON.stringify(x)).toString("base64url")).join(".");
    return `${text}.${Buffer.from(await crypto.subtle.sign(rsa, key, Buffer.from(text))).toString("base64url")}`;
  };
  const read = (t: string) => googleEmail(t, "client", "n", keys, now);
  assert.equal(await read(await sign(good)), "ada@example.com");
  for (const wrong of [{ iss: "https://evil.example" }, { aud: "another" }, { nonce: "m" }, { exp: now / 1000 - 1 }, { email_verified: false }, { email: undefined }])
    assert.equal(await read(await sign({ ...good, ...wrong })), null, JSON.stringify(wrong));
  assert.equal(await read(await sign(good, undefined, stranger.privateKey)), null);
  assert.equal(await read(await sign(good, { alg: "none", kid: "k1" })), null);
  assert.equal(await read(await sign(good, { alg: "RS256", kid: "k2" })), null);
  for (const junk of ["", "a.b.c", "a.b"]) assert.equal(await read(junk), null);

  // The whole way round: out with a nonce, back with the token, into the account the password made.
  const s = site({ GOOGLE_CLIENT_ID: "client" });
  s.now = now;
  await s.join();
  await s.ask("/api/auth/sign-out", {});
  const comeBack = async (query: string) => {
    const out = await s.ask("/api/auth/google" + query),
      to = new URL(out.headers.get("location")!);
    assert.equal(to.origin, "https://accounts.google.com");
    assert.equal(to.searchParams.get("redirect_uri"), SITE + "/api/auth/google/callback");
    const [nonce] = JSON.parse(decodeURIComponent(s.jar.get("__Host-kestrel-google")!)) as string[];
    assert.equal(to.searchParams.get("nonce"), createHash("sha256").update(nonce).digest("hex"));
    const real = globalThis.fetch;
    globalThis.fetch = async () => Response.json({ keys });
    try {
      return await worker.fetch(
        new Request(SITE + "/api/auth/google/callback", {
          method: "POST",
          headers: { origin: "https://accounts.google.com", cookie: `__Host-kestrel-google=${s.jar.get("__Host-kestrel-google")}` },
          body: new URLSearchParams({ id_token: await sign({ ...good, nonce: to.searchParams.get("nonce") }) }),
        }),
        s.env, undefined, now,
      );
    } finally {
      globalThis.fetch = real;
    }
  };
  const back = await comeBack("?next=" + encodeURIComponent("/live/?hangar=vbat#fleet"));
  assert.equal(back.headers.get("location"), SITE + "/live/?hangar=vbat#fleet");
  s.jar.set("__Host-kestrel-session", back.headers.getSetCookie().at(-1)!.match(/=([^;]+)/)![1]);
  assert.equal(await s.who(), "ada@example.com");
  assert.equal((await s.env.DB.prepare("SELECT count(*) AS n FROM User").first())!.n, 1);
  assert.match(await (await comeBack("?popup=1")).text(), /BroadcastChannel/);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ada@example.com", password: PASSWORD })).status, 200); // a proven password stays

  // Someone else opened an account with this address before it could be proved: Google's answer ends their hold on it.
  await s.env.DB.prepare("UPDATE User SET verified = 0, username = 'Squatter'").run();
  const squatter = s.jar.get("__Host-kestrel-session")!;
  assert.equal((await comeBack("?next=/")).status, 303);
  s.jar.set("__Host-kestrel-session", squatter);
  assert.equal(await s.who(), null);
  assert.equal((await s.env.DB.prepare("SELECT username FROM User").first())!.username, null);
  assert.equal((await s.ask("/api/auth/sign-in", { email: "ada@example.com", password: PASSWORD })).status, 401);

  // Without the cookie of the browser that asked, a good token is worth nothing.
  const stolen = await worker.fetch(new Request(SITE + "/api/auth/google/callback", { method: "POST", body: new URLSearchParams({ id_token: await sign(good) }) }), s.env, undefined, now);
  assert.equal(stolen.headers.get("location"), "/sign-in.html?error=google");
});

test("signing in leads only to a page of this site, and an IPv6 subscriber is one visitor", () => {
  assert.equal(ownPage("/live/beam.html#x", SITE), SITE + "/live/beam.html#x");
  for (const bad of ["https://evil.example/", "//evil.example", "/\\evil.example", "javascript:alert(1)", null]) assert.equal(ownPage(bad, SITE), SITE + "/", String(bad));
  // These are pages of this site whose path starts with two slashes. Read again, as a browser reads a redirect, they must still be.
  for (const sly of ["/.//evil.example", SITE + "//evil.example", "/.//kestrel-autonomy.com//evil.example", "/live/..//evil.example"])
    for (let next = sly, i = 0; i < 3; i++) assert.equal(new URL((next = ownPage(next, SITE)), SITE + "/api/auth/google/callback").origin, SITE, sly);
  const from = (ip: string) => visitor(new Request(SITE, { headers: { "cf-connecting-ip": ip } }));
  assert.equal(from("192.0.2.7"), "192.0.2.7");
  assert.equal(from("2001:db8:0:1:aaaa::1"), from("2001:0db8::1:bbbb:0:0:2"));
  assert.notEqual(from("2001:db8:0:1::1"), from("2001:db8:0:2::1"));
  assert.equal(from("::ffff:1.2.3.4"), "1.2.3.4");
  assert.equal(from("0:0:0:0:0:ffff:1.2.3.4"), "1.2.3.4");
  assert.notEqual(from("::ffff:1.2.3.4"), from("::ffff:5.6.7.8"));
  assert.equal(from("foo:bar"), "foo:bar");
  assert.notEqual(from("foo:bar"), from("baz:qux"));
});

test("the simulator has timers while the landing page, guide, policies and sign-in stay public", () => {
  const root = new URL("../../dashboard/", import.meta.url);
  const pages = ["", "live/"].flatMap((folder) => readdirSync(new URL(folder, root)).filter((f) => f.endsWith(".html")).map((f) => folder + f));
  const without = pages.filter((page) => !/<script type="module" src="(\.\.\/)?gate\.js"><\/script>/.test(readFileSync(new URL(page, root), "utf8")));
  assert.deepEqual(without.sort(), ["404.html", "guide.html", "index.html", "privacy-policy.html", "sign-in.html", "terms-of-use.html"]);
  // The Worker sends plain HTTP on to HTTPS, but only where wrangler.jsonc lets it answer before the files.
  const config = readFileSync(new URL("../wrangler.jsonc", root), "utf8");
  for (const page of [...pages.filter((p) => !without.includes(p)), "sign-in.html"])
    assert.ok(config.includes(`"/${page.replace(/(index)?\.html$/, "")}"`), page + " can be typed into over plain HTTP");
});
