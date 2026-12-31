# Shared rescue tracks in Kestrel Command

## Try the exercise

1. Choose **Menu → Shared world model → Plan mountain rescue**. Keep the default three aircraft and seed 1. Review preflight and launch.
2. Select a cross on the map or choose **Menu → Shared world model**. Each R label represents a rescue candidate. Green means a detection within 15 seconds, blue means aging and amber means over 90 seconds old. Switch off **Layers → Shared rescue tracks** to hide the overlay.
3. Choose a track to see its north-up history, contributing aircraft, optical and thermal sensor reports, last detection and reception times. Rings mark projected source positions. A dashed line indicates predicted movement since the last update. **Position uncertainty** toggles the 2σ map ellipses and **Flight trails** toggles the track history.
4. Compare the shared picture with an **onboard** view. The latter is an engineering view of a single simulated aircraft, including reports that have yet to reach the station. Each perspective assigns its own track IDs.
5. During a live survey, use the instructor's link loss control to withhold reports. The station ages its last received estimates. When a link returns it accepts newer cumulative reports with their original detection times. Replay before the reconnection to check what the operator knew then.
6. **Export tracks** saves the current perspective as JSON. Coordinates are local north and east metres, covariance entries are NN, NE and EE in square metres, and times are seconds from launch. **Review imagery** retains each detector's independent review status.
7. Try **Maritime rescue** for drifting candidates and a single aircraft.

For the default Mountain rescue exercise, a local WebAssembly run at seed 1 produced 29 detector tracks grouped into 10 shared tracks. Results may vary across builds. An equal count of tracks and simulated people does not establish correct identity.

## Model and limits

The simulation places one set of people for the entire fleet. Each aircraft has independent optical and thermal detector noise. The thermal proxy uses 80% of the optical field angle, twice its angular noise and the same weather-dependent detection probability. Both detectors use the existing simulated bearing and geolocation model and share the aircraft's estimated pose. There is no radiometric simulation or image classifier. A camera fixed to a wing looks far to the side in a turn. Its position error is stretched along that line of sight, and it drops looks more than 60 degrees from straight down. Existing optical-only reference metrics retain their original meaning.

The browser receives confirmed local tracks with their last detection time, estimated position and horizontal covariance. It associates new sources by the nearest compatible estimate inside a two-dimensional 99% chi-square gate. It never merges two different IDs from the same detector. Each new cumulative report replaces the previous one from that source. Equal weights on the inverse covariances limit overconfidence from correlated navigation error.

The station propagates estimates using the scenario's known surface drift and adds 0.05 m² of variance per second per axis between reports. A sensor score of `(1 − exp(−hits / 4)) × 2^(−age / 90)` decays with a 90-second half-life. The display uses the strongest source score, capped at 99%. This heuristic indicates recent supporting evidence. It has no calibration against real search outcomes.

The model assumes stationary people or a common surface current. A mistaken first association can persist, and nearby people or fragmented local tracks may be confused. Tracks remain visible for review. Histories retain up to 240 received updates per track. Link restoration shares the latest onboard estimates without backfilling withheld history. Each displayed time is reconstructed from the recorder's half-second frames.

## Checks

Run `node --test tools/tests/rescue-world.test.ts` after building `kestrel_live` in `build-wasm`. It skips without WebAssembly. The tracks are kept by `src/pages/rescue_picture.cpp`, which `tests/test_rescue_picture.cpp` checks. The native test `LiveSession.RescueAircraftSeeOneSceneThroughSeparateDetectors` checks the shared scene and live report fields.
