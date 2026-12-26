// The accounts database for the tests of the Worker: D1 is SQLite.
import { readFileSync } from "node:fs";
import { DatabaseSync, type SQLInputValue } from "node:sqlite";
import type { Env } from "../../worker/accounts.ts";

export function d1(): Env["DB"] {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("../../worker/schema.sql", import.meta.url), "utf8"));
  const statement = (sql: string, values: SQLInputValue[] = []) => ({
    bind: (...v: unknown[]) => statement(sql, v as SQLInputValue[]),
    first: async () => (db.prepare(sql).get(...values) as Record<string, unknown> | undefined) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...values) as Record<string, unknown>[] }),
    run: async () => db.prepare(sql).run(...values),
  });
  return { prepare: (sql) => statement(sql), batch: async (all) => { for (const s of all) await s.run(); } };
}
