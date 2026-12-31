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

## Typed orders

Type an order such as "survey the north half with 4 aircraft, be back with 30% battery within 20 minutes" and choose **Read order**. The dialog lists each setting it read, the words it did not use and the settings it left as they were, then fills in the form and updates the proposal. Nothing changes in the plan until **Use proposal**, and nothing flies until you launch from preflight.

This is a fixed phrase parser, not AI: a table of phrases in `src/mission/commander.cpp` that runs in the page as WebAssembly, with no language model and no network call.

| Setting | Phrases it reads |
| --- | --- |
| Objective | search, survey, scan, sweep, cover; monitor, watch, patrol, keep an eye on; inspect, orbit, circle; rescue, search and rescue, search for missing hikers; maintain coverage, keep the area covered; map, survey the terrain |
| Work window | within 20 minutes, no more than 45 min, half an hour, an hour and a half, 1 hour 15 minutes |
| Coverage goal | 95% coverage, cover 80%, 90% of the area, full coverage |
| Reserve | with 30% battery, 30% left, keep 25 percent battery, reserve 35% |
| Area | north, south, east or west half; north-east, NE corner and the other three quarters; the centre (half as long and half as wide); the whole area. All are parts of the drawn survey rectangle. |
| Team | 4 drones, a single drone, a team of five |
| Altitude | at 60 m, 200 feet high, altitude 60, no lower than 50 m |

Numbers can be digits or words up to a hundred. The work window is when the return starts, as in the form, so "be back within 20 minutes" lands a little later than that.

It sets nothing from:

- A clause with "do not", "avoid", "except", "without" or similar, and a sentence that depends on "if", "unless", "when" or "after". A plan has no field for places to avoid, so "avoid the jammer" is handed back. Draw the survey area clear of them.
- A setting given two different values in one order.
- A number whose meaning the words around it change, such as "at 60 m spacing", "10 to 20 minutes" or "at least 20 minutes".
- Place names, compass directions without "half", aircraft models, weather, speed, lane spacing and launch times.

Numbers outside the station's limits are refused by the same checks as the form. The proposal says so when an objective cannot follow the order, for example a second aircraft on an inspection or an altitude above 150 m.

## Engine behaviour

The optional `survey_priority` rectangle gives matching rows four times their normal value in the decentralized auction. The whole row receives the weight. A row already in progress keeps its place. Ordinary plans retain the original scoring-only priority box.

`survey_passes` adds distinct tasks for each repeated row. Each aircraft opens its next sweep from completion messages it has received. A rotating bid preference favors different aircraft on successive passes while preserving reassignment on failure. This is rotation of work among available aircraft, with no battery swaps or relaunch after landing.

`survey_until` requests recovery through the flight controller at the work limit. The simulation clock leaves time to fly home. A return can happen sooner if the flight completes or a safety rule triggers. The coverage goal guides planning and scores results. It does not guarantee completion, and the route can finish with unobserved cells. Monitor coverage can decay during recovery. The simulator uses generic aircraft models for proposals.

Run `node --test tools/tests/commander.test.ts` with the WebAssembly build in `build-wasm`. Native tests with Commander in their names exercise auction weights, pass eligibility and recovery.
