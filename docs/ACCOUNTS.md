# Accounts

[kestrel-autonomy.com](https://kestrel-autonomy.com) lets visitors use everything for twenty minutes, then asks them to sign in. This page says how that works and how to set it up.

## What visitors see

- **Sign-up.** A username, an email address and a password of 8 to 128 characters with a number and a symbol. A meter shows which rules are met. A six-digit code goes to the address, and the account exists only once it comes back. It lasts ten minutes and five tries.
- **Google.** One button. It leads to the same account as a password with the same address.
- **Username.** 3 to 20 letters, numbers or underscores, each only once whatever its case. Other people see it over your drone and beside your race times in KestrelBeam. Signing in takes the username or the email. Google does not give one, so whoever comes with Google, or has an account from before there were usernames, is asked to choose one before going on. It is chosen once. Names that start with Guest, Admin, Moderator or Kestrel, or look like an AI pilot's, are refused.
- **A forgotten password.** The same code sets a new one and signs out every other browser.
- **Twenty minutes free.** The time counts on every page but the landing page, the policies and the sign-in page, while the page is on screen. Then the form comes up over the page, which stays as it was. The time is not given again on the next visit.
- **Twenty minutes without input.** Anyone, signed in or not, goes back to the landing page. A notice counts down the last minute. Mouse, keys, touch and gamepad all count as input. The [Windows app](APP.md) stays where it is.

## What it is made of

| Part | Where |
| --- | --- |
| The server: a Cloudflare Worker behind `/api/auth/` | `worker/accounts.ts` |
| Its database: Cloudflare D1, `kestrel-accounts` | `worker/schema.sql` |
| The leaderboards of the races, in the same database | `worker/races.ts` |
| The form, the sign-in page | `dashboard/account.ts`, `dashboard/sign-in.html` |
| The two timers | `dashboard/gate.ts` |
| The password and username rules, for both sides | `dashboard/password-rules.ts`, `dashboard/username-rules.ts` |

Passwords are kept as scrypt hashes, and session tokens and codes as SHA-256 hashes. The session cookie cannot be read by scripts and lasts 30 days.

**The timer asks; it does not guard.** The site's files are public and so is this repository, and the time used is kept in the visitor's browser. Someone who clears it gets twenty more minutes. A local copy and the saved offline station have no accounts and no time limit.

## Setting it up

Email and password work without any setup, but without Resend no code is sent: a new address gets its account at once and unverified, an address that has one is refused, and there is no way to replace a forgotten password. Codes start by themselves once the key is there. If Google or a code later proves an unverified address, whoever opened the account before loses it.

### Email codes, through Resend

1. In [Resend](https://resend.com/domains), add the domain `kestrel-autonomy.com` and let it add its records to Cloudflare. Wait until it says *Verified*.
2. In [API keys](https://resend.com/api-keys), create a key with sending access for that domain only.
3. Give it to the Worker. The command asks for the key; paste it there and nowhere else.

```sh
npx wrangler@4.177.0 secret put RESEND_API_KEY --name kestrel-autonomy
```

At most 90 codes go out a day, which stays inside Resend's free plan of 100.

### Google

Done on 2026-12-24, in the Google Cloud project `kestrel-autonomy`. For a new one:

1. In the [Google Cloud console](https://console.cloud.google.com/auth/clients), create a client of type *Web application*. The first time, it asks for the app's name and contact first; choose *External* and publish it.
2. Add these redirect addresses:
   - `https://kestrel-autonomy.com/api/auth/google/callback`
   - `https://www.kestrel-autonomy.com/api/auth/google/callback`
3. Put the client ID into `GOOGLE_CLIENT_ID` in `wrangler.jsonc` and deploy. The ID is public. The client secret is not used.

### The database

It exists already. After a change to `worker/schema.sql`:

```sh
npx wrangler@4.177.0 d1 execute kestrel-accounts --remote --file worker/schema.sql
```

A database from before 2026-12-24 needs its username columns first:

```sh
npx wrangler@4.177.0 d1 execute kestrel-accounts --remote --command "ALTER TABLE User ADD COLUMN username TEXT COLLATE NOCASE; ALTER TABLE Pending ADD COLUMN username TEXT"
```

**An offensive username.** Usernames are not checked for bad words. This takes one away, and its owner is asked for another on the next visit:

```sh
npx wrangler@4.177.0 d1 execute kestrel-accounts --remote --command "UPDATE User SET username = NULL WHERE username = 'the_name'"
```

**A false race time.** The times on the leaderboards come from the pages and are not checked against the flight. This removes one pilot's times on a course; leave out the course for all of them:

```sh
npx wrangler@4.177.0 d1 execute kestrel-accounts --remote --command "DELETE FROM Race WHERE course = 'towers-2' AND userId = (SELECT id FROM User WHERE username = 'the_name')"
```

## Limits on requests

Cloudflare charges for each request that reaches the Worker: the pages, `/api/`, `/mcp` and `/a2a`. Other files are free. There are two limits.

**At Cloudflare's edge, before the Worker.** Only this one keeps the bill down, since a request refused by the Worker has been charged already. It is a rate limiting rule of the domain, which `wrangler deploy` does not set. In the dashboard: *kestrel-autonomy.com → Security → Security rules → Create rule → Rate limiting rules*. The free plan has one rule, by address, over 10 seconds:

- Expression: `(http.request.uri.path in {"/" "/guide" "/privacy-policy" "/terms-of-use" "/sign-in" "/monte-carlo" "/live/" "/live/lab" "/live/pilot" "/live/vbat" "/live/beam" "/live/nav" "/live/runs" "/live/validation" "/mcp" "/a2a"}) or (starts_with(http.request.uri.path, "/api/"))`. Keep it like `run_worker_first` in `wrangler.jsonc`. A rule for every path would stop the station, which loads hundreds of files.
- More than 50 requests in 10 seconds from one address: block for 10 seconds.

**In the Worker** (`worker/index.ts`), sparing the database, the email and the servers of KestrelBeam. Over the limit the answer is 429.

| Who | Requests a minute |
| --- | --- |
| A guest, by address (IPv6 by its /64) | 100 |
| A free account | 300 |

The numbers are in `wrangler.jsonc`. Cloudflare counts in each of its locations separately and not exactly. Signing in, codes and new accounts have stricter limits of their own (`worker/accounts.ts`). In KestrelBeam an address gets ten connections, and one that sends over 100 messages in a second is closed.

## Testing

`node --test tools/tests/accounts.test.ts tools/tests/races.test.ts` runs the Worker on SQLite with Resend and Google played by the test. To try it in Cloudflare's own runtime, put a `RESEND_API_KEY` line in `.dev.vars` (never committed), run the command above with `--local` in place of `--remote`, then `npx wrangler@4.177.0 dev`.
