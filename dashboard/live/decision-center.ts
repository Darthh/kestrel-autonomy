import { assess, choices, newPolicy } from "./decision-policy.ts";
import type { Mode } from "./decision-policy.ts";
import type { Forecast, ForecastJob } from "./decision-forecast.ts";
import { callsign, clock } from "./geography.ts";
import type { ReplayCommand } from "./missions.ts";
import type { Recorder } from "./recorder.ts";
import { choose, esc, stats, table } from "./views.ts";

/** What the Decision Center needs from the station. */
interface Station {
  modal: HTMLDialogElement;
  show(title: string, html: string): void;
  read(): { rec: Recorder; k: number; commands: ReplayCommand[]; selected: number; config(): string; live: boolean };
  /** Issue the recall as a recorded command. */
  send(id: number): void;
}

const modes: Record<Mode, string> = { manual: "Manual", supervised: "Supervised", autonomous: "Autonomous" };
const rules: Record<Mode, string> = {
  manual: "Choose a connected survey aircraft to recall. Recommendations never interrupt playback.",
  supervised: "Pause for review when projected landing energy falls below the buffer. Decline to leave that aircraft on task.",
  autonomous: "Allow one early return if a connected teammate is above the buffer. Other proposals pause for review.",
};
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const pct = (x: number) => Number.isFinite(x) ? x.toFixed(1) + "%" : "—";
const signed = (x: number) => (x > 0 ? "+" : "") + x.toFixed(1) + " pts";
function comparison(results: Forecast[], id: number) {
  const row = (name: string, format: (f: Forecast) => string) => [name, ...results.map(format)];
  return table(["Simulated outcome", "Continue", "Recall " + callsign(id)], [
    row("Camera coverage", f => pct(f.coverage)),
    row("Lanes complete", f => f.lanes + " / " + f.total),
    row("End of run", f => clock(f.end)),
    row(callsign(id) + " energy", f => pct(f.energy)),
    row("Lowest remaining energy · survivors", f => pct(f.minimum)),
    row(callsign(id) + " outcome", f => esc(f.outcome)),
  ]);
}

// One controller per running session. A replay is driven by recorded commands
// only. The next live session always starts in manual mode.
export function decisionCenter({ read, show, send, modal }: Station) {
  let policy = newPolicy(),
    worker: Worker | null = null;
  const stop = () => {
    worker?.terminate();
    worker = null;
  };
  modal.addEventListener("close", stop);
  function log(text: string) {
    const { rec, k } = read();
    policy.log.push({ k, t: rec.frames[k].t, text });
  }
  function issue(id: number, reason: string) {
    const { k, rec, commands, live } = read();
    if (!live || commands.length >= 48 || !choices(rec.frames[k], policy.sent).some(a => a.id === id))
      throw Error("Return to an eligible live survey frame to approve a recall.");
    send(id);
    policy.sent.add(id);
    log(`${modes[policy.mode]} · ${callsign(id)} recalled. ${reason}`);
  }
  function open(preferred?: number, prompted = false) {
    stop();
    const { rec, k, live, commands, config, selected } = read();
    const f = rec.frames[k];
    const active = live && commands.length < 48;
    const advice = active && assess(f, policy);
    const crew = active ? choices(f, policy.sent) : [];
    const selectedId = preferred ?? (advice ? advice.id : selected);
    const pilot = crew.find(a => a.id === selectedId) || crew[0];
    const id = pilot?.id;
    const proposed = advice && advice.id === id ? advice : null;
    const history = policy.log.filter(x => x.k <= k).slice(-12).reverse();
    const summary = !active ? "Review only. Commands require the latest unfinished frame and an available command slot." :
      !pilot ? "No connected aircraft is currently surveying lanes." :
      proposed ? proposed.reason + " " + (proposed.backup ? "A teammate is above the buffer." : "No teammate meets the backup threshold.") :
      "Operator selection. An early return releases unfinished lanes for the team to bid on.";
    show("Decision Center", `<div class="stack">
      <div class="spread"><h2>Return planning</h2><small>${clock(f.t)} · ${active ? "Paused" : "Review"}</small></div>
      ${active ? '<div class="pair">' + choose("authority", "Decision authority", modes, policy.mode) +
        choose("buffer", "Extra landing buffer", Object.fromEntries([5,10,15,20,25,30,40,50,60].map(x => [x, x + " points"])), policy.buffer) +
        '</div><p>' + rules[policy.mode] + '</p>' : ""}
      <p class="muted">The buffer is added to the ${f.layers!.limits.battery_reserve}% reserve. Flight safety rules stay active in every mode.</p>
      ${pilot ? choose("recallPilot", "Modify aircraft", Object.fromEntries(crew.map(a =>
        [a.id, callsign(a.id) + (advice && a.id === advice.id ? " · Recommended" : "")])), pilot.id) : ""}
      <h3>${pilot ? (proposed ? "Recommended return · " : "Return · ") + callsign(pilot.id) : "No action available"}</h3>
      <p>${esc(summary)}</p>
      ${pilot ? stats([
        ["Estimated margin after current assignments", signed(pilot.finishMargin)],
        ["Estimated margin returning now", signed(pilot.returnMargin)],
        ["Lanes released", f.lanes.filter(([owner, done]) => owner === id && done < 0).length],
      ]) + '<div class="row"><button id="compareReturn" class="button">Simulate both options</button>' +
        '<button id="approveReturn" class="primary">Approve return</button><button id="declineReturn" class="button">Decline</button></div>' +
        '<div id="returnForecast" aria-live="polite"></div>' : ""}
      ${history.length ? "<h3>Decision history</h3>" + history.map(x =>
        "<p>" + clock(x.t) + " · " + esc(x.text) + "</p>").join("") : ""}
    </div>`);
    if (prompted && pilot) policy.declined.add(pilot.id);
    if (!active) return;
    $("authority").onchange = () => {
      policy.mode = $<HTMLSelectElement>("authority").value as Mode;
      policy.declined.clear();
      log(modes[policy.mode] + " control selected.");
      open();
    };
    $("buffer").onchange = () => {
      policy.buffer = Number($<HTMLSelectElement>("buffer").value);
      policy.declined.clear();
      log("Landing buffer set to " + policy.buffer + " points.");
      open();
    };
    if (id === undefined) return;
    $("recallPilot").onchange = () => open(Number($<HTMLSelectElement>("recallPilot").value));
    $("declineReturn").onclick = () => {
      policy.declined.add(id);
      log(callsign(id) + " retained on task. " + summary);
      modal.close();
    };
    $("approveReturn").onclick = () => {
      try {
        issue(id, proposed ? proposed.reason : "Operator selection.");
        modal.close();
      } catch (e) {
        $("returnForecast").textContent = (e as Error).message;
      }
    };
    $("compareReturn").onclick = () => {
      stop();
      const target = $("returnForecast");
      target.textContent = "Flying two seeded simulations…";
      const job = worker = new Worker("./decision-worker.js");
      job.onerror = () => {
        if (job !== worker) return;
        target.textContent = "Could not start the simulation worker.";
        stop();
      };
      job.onmessage = ({ data }) => {
        if (job !== worker) return;
        if (data.error) target.textContent = data.error;
        else target.innerHTML = comparison(data.result, id) +
          '<p class="muted">Same seed and scripted events, with no further operator actions. This is a simulation comparison, not a probability estimate.</p>';
        stop();
      };
      const request: ForecastJob = { cfg: config(), plan: rec.plan, commands, frame: k, id };
      job.postMessage(request);
    };
  }
  return {
    reset() { stop(); policy = newPolicy(); },
    replay(id: number) { policy.sent.add(id); log(callsign(id) + " recalled by recording."); },
    history(k: number) { return policy.log.filter(x => x.k <= k); },
    open,
    step() {
      if (policy.mode === "manual") return false;
      const { rec, k, live, commands } = read();
      if (!live || commands.length >= 48) return false;
      const advice = assess(rec.frames[k], policy);
      if (!advice) return false;
      if (advice.automatic) {
        issue(advice.id, advice.reason);
        return false;
      }
      // Closing a proposal defers it. A buffer change enables fresh proposals.
      open(advice.id, true);
      return true;
    },
  };
}
