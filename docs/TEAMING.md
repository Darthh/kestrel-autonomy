# Wildfire teaming

In Kestrel Command, open **Fleet → Wildfire teaming exercise**. The station pauses its survey. The exercise inherits the active site's map and seed. It uses a dedicated six-aircraft roster, six survey lanes and its own clock. Closing the exercise discards its run and leaves the original mission paused. The [standalone page](../dashboard/live/teaming.html) defaults to Lake Cuyamaca and seed 1.

## Try a handoff

1. Press **Start** or step forward in ten-second increments. The map shows assigned routes, recent travel, sampled points and the direct radio boundary. Select an aircraft to highlight its path, inspect its capabilities and read its latest dispatch message.
2. With seed 1, KST-01 reports a possible hotspot at 00:24. KST-02 diverts to check it. KST-03 inherits KST-02's lane. At 00:49 the first scout needs its return reserve and KST-06 takes over at the next unvisited point. These events follow from motion, observations and remaining energy.
3. After the relay comes online, select KST-05 and press **Recall**. KST-06 can replace it. Aircraft needing the link hold until the relay reaches its station. A recalled aircraft remains out of service for this run.
4. Select **Ridgeline** and **Add heat report** to send another field observation. Watch a thermal aircraft verify the location, Ghost-X inspect it and the long-endurance V-BAT maintain a fire watch. The three survey discoveries include a simulated false alarm that needs only the thermal check.
5. Select **Run to end**. The team must recover every aircraft. Removing the only available inspector can leave unresolved reports and an incomplete exercise. Use **Export JSON** to keep the timestamped assignment history, final roster, sample count and reports before closing the dialog.

## What the model measures

The [dispatcher](../dashboard/live/teaming.mjs) advances once per simulated second, independently of playback speed. It assigns the radio bridge first, then observed incidents, then at most two simultaneous survey lanes. It ranks compatible aircraft by travel time with explicit costs for interrupting a survey, deploying a reserve or displacing a specialist. There is no access to hidden hotspots during assignment. A lane keeps its sample cursor when reassigned.

A scan visits a point on a lane. A reported source requires six seconds of thermal observation. Confirmed sources add eight seconds of close inspection and forty seconds of observation. Flight time is charged against an illustrative pack duration. The first scout starts partially depleted. Each assignment must allow a trip to the requested point and back with a 20% reserve. En route, a guard rechecks the return time every second, including while waiting for a link.

This is a browser-based scheduling exercise. The dispatcher uses ideal positions, constant ground speeds and a fixed one-hop radio bridge. The aircraft move on a plane without a terrain, wind or traffic model. Detection and confirmation are synthetic. USGS [survey imagery](../dashboard/live/assets/atlas/README.md) is a backdrop, and the incidents have no connection to actual fires or people. This exercise runs independently from the C++ flight model, native survey auction, main station recorder and Monte Carlo runs.

## Verification

Run `node --test tools/tests/teaming.test.mjs` to check dispatch, discovery, capability restrictions, link loss, reserve protection, incomplete work and replay determinism.
