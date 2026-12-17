import { assess, choices, newPolicy } from "./decision-policy.mjs";
import { callsign, clock } from "./geography.mjs";
import { choose, esc, stats, table } from "./views.js";

const modes = { manual: "Manual", supervised: "Supervised", autonomous: "Autonomous" };
const rules = {
  manual: "Choose a connected survey aircraft to recall. Recommendations never interrupt playback.",
  supervised: "Pause for review when projected landing energy falls below the buffer. Decline to leave that aircraft on task.",
  autonomous: "Allow one early return if a connected teammate is above the buffer. Other proposals pause for review.",
};
const $ = id => document.getElementById(id);
const pct = x => Number.isFinite(x) ? x.toFixed(1) + "%" : "—";
const signed = x => (x > 0 ? "+" : "") + x.toFixed(1) + " pts";
function comparison(results, id) {
  const row = (name, format) => [name, ...results.map(format)];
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
export function decisionCenter({ read, show, send, modal }) {
  let policy = newPolicy(), worker;
  const stop = () => {
    worker?.terminate();
    worker = null;
  };
  modal.addEventListener("close", stop);
  function log(text) {
    const { rec, k } = read();
    policy.log.push({ k, t: rec.frames[k].t, text });
  }
  function issue(id, reason) {
    const { k, rec, commands, live } = read();
    if (!live || commands.length >= 48 || !choices(rec.frames[k], policy.sent).some(a => a.id === id))
      throw Error("Return to an eligible live survey frame to approve a recall.");
    send(id);
    policy.sent.add(id);
    log(`${modes[policy.mode]} · ${callsign(id)} recalled. ${reason}`);
  }
  function open(preferred, prompted = false) {
    stop();
    const { rec, k, live, commands, config, selected } = read();
    const f = rec.frames[k];
    const active = live && commands.length < 48;
    const advice = active && assess(f, policy);
    const crew = active ? choices(f, policy.sent) : [];
    const selectedId = preferred ?? advice?.id ?? selected;
    const pilot = crew.find(a => a.id === selectedId) || crew[0];
    const id = pilot?.id;
    const proposed = advice && advice.id === id;
    const history = policy.log.filter(x => x.k <= k).slice(-12).reverse();
    const summary = !active ? "Review only. Commands require the latest unfinished frame and an available command slot." :
      !pilot ? "No connected aircraft is currently surveying lanes." :
      proposed ? advice.reason + " " + (advice.backup ? "A teammate is above the buffer." : "No teammate meets the backup threshold.") :
      "Operator selection. An early return releases unfinished lanes for the team to bid on.";
    show("Decision Center", `<div class="stack">
      <div class="spread"><h2>Return planning</h2><small>${clock(f.t)} · ${active ? "Paused" : "Review"}</small></div>
      ${active ? '<div class="pair">' + choose("authority", "Decision authority", modes, policy.mode) +
        choose("buffer", "Extra landing buffer", Object.fromEntries([5,10,15,20,25,30,40,50,60].map(x => [x, x + " points"])), policy.buffer) +
        '</div><p>' + rules[policy.mode] + '</p>' : ""}
      <p class="muted">The buffer is added to the ${f.layers.limits.battery_reserve}% reserve. Flight safety rules stay active in every mode.</p>
      ${pilot ? choose("recallPilot", "Modify aircraft", Object.fromEntries(crew.map(a =>
        [a.id, callsign(a.id) + (a.id === advice?.id ? " · Recommended" : "")])), id) : ""}
      <h3>${pilot ? (proposed ? "Recommended return · " : "Return · ") + callsign(id) : "No action available"}</h3>
      <p>${esc(summary)}</p>
      ${pilot ? stats([
        ["Estimated margin after current assignments", signed(pilot.finishMargin)],
        ["Estimated margin returning now", signed(pilot.returnMargin)],
        ["Lanes released", f.lanes.filter(([owner, done]) => owner === id && done < 0).length],
      ]) + '<div class="row"><button id="compareReturn">Simulate both options</button>' +
        '<button id="approveReturn" class="primary">Approve return</button><button id="declineReturn">Decline</button></div>' +
        '<div id="returnForecast" aria-live="polite"></div>' : ""}
      ${history.length ? "<h3>Decision history</h3>" + history.map(x =>
        "<p>" + clock(x.t) + " · " + esc(x.text) + "</p>").join("") : ""}
    </div>`);
    if (prompted) policy.declined.add(id);
    if (!active) return;
    $("authority").onchange = () => {
      policy.mode = $("authority").value;
      policy.declined.clear();
      log(modes[policy.mode] + " control selected.");
      open();
    };
    $("buffer").onchange = () => {
      policy.buffer = Number($("buffer").value);
      policy.declined.clear();
      log("Landing buffer set to " + policy.buffer + " points.");
      open();
    };
    if (!pilot) return;
    $("recallPilot").onchange = () => open(Number($("recallPilot").value));
    $("declineReturn").onclick = () => {
      policy.declined.add(id);
      log(callsign(id) + " retained on task. " + summary);
      modal.close();
    };
    $("approveReturn").onclick = () => {
      try {
        issue(id, proposed ? advice.reason : "Operator selection.");
        modal.close();
      } catch (e) {
        $("returnForecast").textContent = e.message;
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
      job.postMessage({ cfg: config(), plan: rec.plan, commands, frame: k, id });
    };
  }
  return {
    reset() { stop(); policy = newPolicy(); },
    replay(id) { policy.sent.add(id); log(callsign(id) + " recalled by recording."); },
    history(k) { return policy.log.filter(x => x.k <= k); },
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
