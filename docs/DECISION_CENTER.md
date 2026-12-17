# Decision Center

Open **Decisions** next to **Share** during a survey in Kestrel Command. At about 48 seconds in the default Shoreline survey, look for KST-03. The controller estimates two energy margins for each connected aircraft. One assumes it finishes its assigned route and returns. The other assumes it returns now. Both subtract the mission reserve from the estimated landing charge.

Adjust the additional buffer in percentage points. Select a different aircraft under **Modify aircraft** to compare or approve an operator choice. **Simulate both options** runs the current plan twice in a separate worker with the same seed, weather, failures and commands up to this frame. Only the second flight receives the proposed recall. It reports sampled coverage, completed lanes, end time and energy. These are deterministic simulation outcomes and include any future events scripted into the exercise. The live flight stays paused and unchanged.

## Authority

- **Manual** is the default on every launch. The operator initiates decisions.
- **Supervised** pauses to offer an early return if completing assigned lanes projects a margin below the buffer, returning would improve it and return margin is still positive. The lowest eligible margin comes first. Declining keeps that aircraft on task. Closing defers the prompt until a buffer change or a new run. Operators can still recall it manually.
- **Autonomous** allows at most one automatic early return per run and requires another connected survey aircraft above the buffer. Remaining proposals require review. The comparison worker runs only on request. It never issues commands.

This bounded rule uses the flight controller's estimates. It does not train a new policy. Independent emergency, battery, navigation and geofence controls stay active. Recall routes through the existing mission tree. The aircraft releases unfinished lanes and broadcasts its updated claims. The auction chooses who can pick them up. Link loss, insufficient energy or a shortage of eligible aircraft can prevent completion.

The decision history and recording JSON include authority changes and approvals. Shared links reproduce actual recall commands, without enabling automatic authority for the recipient. Exported scenario text stores each recall as an `agent_returns` entry with a zero-based aircraft index and time. Replaying recorded samples never issues a new decision.

Run `node --test tools/tests/decision-center.test.mjs` with the WebAssembly build in `build-wasm` and the native test `LiveSession.RecallReleasesClaimsAndSurvivesReplay`.
