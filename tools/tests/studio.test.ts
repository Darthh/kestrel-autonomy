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
  // A stand-in worker that answers each request at once, with the build names as its trials. Several share the seeds.
  globalThis.Worker = class {
    declare onmessage: (e: { data: { series: string[][] } }) => void;
    postMessage({ n, previous, first, stride }: { n: number; previous?: string[]; first: number; stride: number }) {
      const series: string[][] = [];
      for (let i = first; i < n; i += stride)
        series.push([previous ? previous[i] : "A" + i, window.KESTREL_BUILD + (previous ? "" : "-variant") + i]);
      this.onmessage({ data: { series } });
    }
    terminate() {}
  } as unknown as typeof Worker;
  for (const build of ["A", "B", "C"]) {
    window.KESTREL_BUILD = build;
    experiment(plan, 20, build === "A" ? "load" : "build", () => "", () => {}, (error, result) => {
      assert.ifError(error);
      saved.unshift(result!);
    });
  }
  const pairs = (a: string, b: string) => Array.from({ length: 20 }, (_, i) => [a + i, b + i]);
  assert.equal(saved.length, 3);
  assert.deepEqual(saved[1].series, pairs("A", "B"));
  assert.deepEqual(saved[0].series, pairs("B", "C"));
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
