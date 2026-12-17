// Deliberately independent of engineering truth. Margins are the controller's
// estimated battery on landing minus its configured reserve (percentage points).
export function choices(frame, sent = new Set()) {
  return frame.reports.filter(a => !a.lost && a.alive && a.outcome === "flying" &&
    a.behavior.endsWith("Survey") && !sent.has(a.id) &&
    Number.isFinite(a.finishMargin) && Number.isFinite(a.returnMargin));
}

export function assess(frame, policy) {
  const crew = choices(frame, policy.sent);
  const candidates = crew.filter(a =>
    frame.lanes.some(([owner, done]) => owner === a.id && done < 0) &&
    !policy.declined.has(a.id) && a.finishMargin < policy.buffer &&
    a.returnMargin > a.finishMargin && a.returnMargin > 0);
  const pilot = candidates.sort((a, b) => a.finishMargin - b.finishMargin)[0];
  if (!pilot) return null;
  const backup = crew.some(a => a.id !== pilot.id && a.finishMargin >= policy.buffer);
  return {
    id: pilot.id,
    reason: `After the assigned work, projected landing energy is ${Math.abs(pilot.finishMargin).toFixed(1)} points ${pilot.finishMargin < 0 ? "below" : "above"} reserve. The extra buffer is ${policy.buffer} points. Returning now projects ${pilot.returnMargin.toFixed(1)} points.`,
    automatic: backup && !policy.sent.size && policy.mode === "autonomous",
    backup,
  };
}

export function newPolicy() {
  return { mode: "manual", buffer: 20, sent: new Set(), declined: new Set(), log: [] };
}
