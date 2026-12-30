import test from "node:test";
import assert from "node:assert/strict";

test("someone who signs in on another tab is not asked to on this one", async (t) => {
  t.mock.timers.enable({ apis: ["setInterval", "Date"] });
  let session = { email: null as string | null, username: null as string | null, google: false, codes: false },
    asked = 0;
  const channels: { onmessage?: (message: { data: string }) => unknown }[] = [];
  const page = {
    hidden: false,
    body: { append() {} },
    addEventListener() {},
    createElement: (tag: string) => {
      if (tag === "dialog") throw (asked++, Error("asked to sign in"));
      return { setAttribute() {}, remove() {}, style: {} };
    },
  };
  Object.assign(globalThis, {
    window: globalThis,
    top: globalThis,
    document: page,
    addEventListener() {},
    BroadcastChannel: class {
      constructor() { channels.push(this); }
    },
    fetch: async () => Response.json(session),
  });
  const used = 19 * 60_000;
  Object.defineProperty(globalThis, "localStorage", { value: { getItem: () => String(used), setItem() {} } });
  const answered = () => new Promise((done) => setImmediate(() => setImmediate(done)));
  await import("../../dashboard/gate.ts");
  await answered();
  session = { ...session, email: "a@example.com", username: "ada" };
  for (const channel of channels) channel.onmessage?.({ data: "signed-in" });
  await answered();
  for (let s = 0; s < 120; s++) t.mock.timers.tick(1000); // past the free minutes
  assert.equal(asked, 0);
});
