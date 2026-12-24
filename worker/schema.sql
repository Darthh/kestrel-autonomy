-- The accounts database (Cloudflare D1). Safe to run again:
--   npx wrangler@4.177.0 d1 execute kestrel-accounts --remote --file worker/schema.sql
-- Times are epoch milliseconds. Session tokens, challenges and codes are kept only as SHA-256 hashes.
CREATE TABLE IF NOT EXISTS User (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  passwordHash TEXT, -- NULL: signs in with Google only
  verified INTEGER NOT NULL DEFAULT 0, -- whether a code or Google has proved the address
  createdAt INTEGER NOT NULL
);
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
