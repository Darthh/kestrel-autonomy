import { Coverage, Recorder } from "./recorder.ts";
import type { CommandKind, Engine } from "./recorder.ts";
import type { FieldSite } from "./geography.ts";
import type { Plan, ReplayCommand } from "./missions.ts";

/** What the Decision Center asks its worker to fly. */
export interface ForecastJob {
  cfg: string;
  plan: Plan;
  commands: ReplayCommand[];
  /** The frame the return would be ordered at, and the aircraft. */
  frame: number;
  id: number;
}
export interface Forecast {
  coverage: number;
  lanes: number;
  total: number;
  end: number;
  energy: number;
  minimum: number;
  outcome: string;
}

// Fly both alternatives in an isolated module. Reapply the actual commands at
// their original sample boundaries, including failures and changes in weather.
export function forecast(engine: Engine, site: FieldSite, { cfg, plan, commands, frame, id }: ForecastJob): Forecast[] {
  return [false, true].map((recall) => {
    const layers = engine.start(cfg, plan.seed);
    const recorder = new Recorder(plan, layers, site);
    let action = 0;
    for (let k = 0; k <= 2 * layers.duration + 2; k++) {
      const f = engine.state();
      recorder.push(f);
      while (commands[action]?.[0] === k) engine.command(...(commands[action++].slice(1) as [CommandKind, ...(string | number)[]]));
      if (k === frame && recall) engine.command("recall", id);
      if (f.finished) {
        if (k < frame) throw Error("Run ended before the decision frame.");
        return {
          coverage: new Coverage(recorder).seek(k).pct,
          lanes: f.lanes.filter(x => x[1] >= 0).length,
          total: f.lanes.length,
          end: f.t,
          energy: f.agents[id].battery,
          minimum: Math.min(...f.agents.filter(a => a.alive).map(a => a.battery)),
          outcome: f.agents[id].outcome,
        };
      }
      engine.advance(0.5);
    }
    throw Error("Forecast exceeded the scenario clock.");
  });
}
