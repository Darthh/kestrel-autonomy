# Mission Commander

In Kestrel Command, open **Plan**, draw a survey rectangle and optionally a priority box, then choose **Mission Commander**. Choose a goal, a work window measured from launch, a coverage target and the battery reserve. Inspect the proposed flight, choose **Use proposal**, then review preflight and launch. The normal map, failure controls, replay, JSON plans, sharing and debrief remain available.

| Objective | Generated plan |
| --- | --- |
| Search area | Split the field into survey rows sized from weather, altitude and the coverage target. |
| Monitor area | Narrow the field to the priority box if present. Repeat two to four sweeps and score cells observed within 90 seconds. |
| Inspect structure | Fly one timed orbit around the centre of the priority box or survey. Inspect the selected location visually. |
| Search and rescue | Search for ten simulated people with the whole team and inspect the [shared rescue tracks](RESCUE_WORLD.md). |
| Maintain coverage | Repeat two to four sweeps. Change the preferred aircraft for each row between passes. Score repeat observations. |
| Map terrain | Use the atlas elevation grid, allow for the sampled relief, increase overlap and export the surveyed surface in Debrief. |

## Engine behaviour

The optional `survey_priority` rectangle gives matching rows four times their normal value in the decentralized auction. The whole row receives the weight. A row already in progress keeps its place. Ordinary plans retain the original scoring-only priority box.

`survey_passes` adds distinct tasks for each repeated row. Each aircraft opens its next sweep from completion messages it has received. A rotating bid preference favors different aircraft on successive passes while preserving reassignment on failure. This is rotation of work among available aircraft, with no battery swaps or relaunch after landing.

`survey_until` requests recovery through the flight controller at the work limit. The simulation clock leaves time to fly home. A return can happen sooner if the flight completes or a safety rule triggers. The coverage goal guides planning and scores results. It does not guarantee completion, and the route can finish with unobserved cells. Monitor coverage can decay during recovery. The simulator uses generic aircraft models for proposals.

Run `node --test tools/tests/commander.test.ts` with the WebAssembly build in `build-wasm`. Native tests with Commander in their names exercise auction weights, pass eligibility and recovery.
