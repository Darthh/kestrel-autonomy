import assert from "node:assert/strict";
import test from "node:test";
import { AGAIN, countdown, flare, touchdown } from "../../dashboard/live/touchdown.ts";

test("The landing help always ends in a touchdown that holds, from any height", () => {
  let height = 300;
  for (let t = 0; height > 0; t += 1 / 120) {
    height -= flare(height) / 120;
    assert.ok(t < 30, "and it does not take forever");
  }
  assert.equal(touchdown({ sink: flare(0), speed: 20, lean: 0.1, slope: 0.02 }, 25), "");
});

test("Speed, a hard fall, a lean and a slope each wreck it", () => {
  const good = { sink: 1, speed: 20, lean: 0, slope: 0 };
  assert.match(touchdown({ ...good, sink: 6 }, 25), /hard/);
  assert.match(touchdown({ ...good, speed: 26 }, 25), /fast/);
  assert.match(touchdown({ ...good, lean: 0.6 }, 25), /level/);
  assert.match(touchdown({ ...good, slope: 0.2 }, 25), /uneven/);
});

test("The countdown goes from five to one", () => {
  assert.deepEqual([0, 0.99, 1.01, 4.5, AGAIN, 9].map(countdown), ["5", "5", "4", "1", "1", "1"].map((n) => "Restarting in " + n));
});
