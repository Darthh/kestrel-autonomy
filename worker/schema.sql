-- The accounts database (Cloudflare D1). Safe to run again:
--   npx wrangler@4.177.0 d1 execute kestrel-accounts --remote --file worker/schema.sql
-- Times are epoch milliseconds. Session tokens, challenges and codes are kept only as SHA-256 hashes.
CREATE TABLE IF NOT EXISTS User (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  username TEXT COLLATE NOCASE, -- public; NULL until chosen: Google does not give one, and the first accounts had none
  passwordHash TEXT, -- NULL: signs in with Google only
  verified INTEGER NOT NULL DEFAULT 0, -- whether a code or Google has proved the address
  createdAt INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS User_username ON User (username);
CREATE TABLE IF NOT EXISTS Session (
  id TEXT PRIMARY KEY,
  userId TEXT NOT NULL REFERENCES User(id) ON DELETE CASCADE,
  expiresAt INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS Session_userId ON Session (userId);
-- Sign-ups and password resets waiting for the code that was emailed.
CREATE TABLE IF NOT EXISTS Pending (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL,
  username TEXT,
  passwordHash TEXT NOT NULL,
  codeHash TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  expiresAt INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS RateLimit (
  key TEXT PRIMARY KEY,
  count INTEGER NOT NULL,
  resetAt INTEGER NOT NULL
);
-- The best time of each pilot on each course of KestrelBeam with each aircraft (worker/races.ts).
CREATE TABLE IF NOT EXISTS Race (
  course TEXT NOT NULL,
  aircraft TEXT NOT NULL,
  userId TEXT NOT NULL REFERENCES User(id) ON DELETE CASCADE,
  time REAL NOT NULL, -- seconds
  at INTEGER NOT NULL,
  PRIMARY KEY (course, aircraft, userId)
);
CREATE INDEX IF NOT EXISTS Race_time ON Race (course, aircraft, time);
