import test from "node:test";
import assert from "node:assert/strict";
import { divergence, experiment } from "../../dashboard/live/studio.ts";
import type { Experiment, TraceRow } from "../../dashboard/live/studio.ts";
import type { Plan } from "../../dashboard/live/missions.ts";

test("each build compares the previous build's unchanged plan for every seed", () => {
  const plan = { id: "sandbox", seed: 1 } as Plan;
  const saved: Experiment[] = [];
  Object.defineProperty(globalThis, "localStorage", { value: { getItem: () => JSON.stringify(saved) } });
  globalThis.window = {} as Window & typeof globalThis;
  // A stand-in worker that answers each request at once, with the build names as its trials.
  globalThis.Worker = class {
    declare onmessage: (e: { data: { series: string[][] } }) => void;
    postMessage({ n, previous }: { n: number; previous?: string[] }) {
      const series = Array.from({ length: n }, (_, i) => [
        previous ? previous[i] : "A" + i,
        window.KESTREL_BUILD + (previous ? "" : "-variant") + i,
      ]);
      this.onmessage({ data: { series } });
    }
    terminate() {}
  } as unknown as typeof Worker;
  for (const build of ["A", "B", "C"]) {
    window.KESTREL_BUILD = build;
    experiment(plan, 2, build === "A" ? "load" : "build", () => "", () => {}, (error, result) => {
      assert.ifError(error);
      saved.unshift(result!);
    });
  }
  assert.deepEqual(saved[1].series, [["A0", "B0"], ["A1", "B1"]]);
  assert.deepEqual(saved[0].series, [["B0", "C0"], ["B1", "C1"]]);
  assert.match(saved[0].title, /B vs C/);
});

test("trace comparison uses a common time and preserves discrete events", () => {
  const path = (times: number[]) => ({ trace: times.map((t): TraceRow => [t, [t * 10, t * 2, 1, "Survey"]]) });
  const b = path([0, 3, 6]);
  const data = { series: [[path([0, 2, 4, 6]), b]] } as Pick<Experiment, "series">;
  assert.equal(divergence(data), null);
  b.trace[1][1][3] = "Return";
  assert.equal(divergence(data), 3);
  b.trace[1][1][3] = "Survey";
  b.trace[2][1][0] += 2;
  assert.equal(divergence(data), 6);
});
