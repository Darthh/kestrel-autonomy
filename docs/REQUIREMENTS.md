# Requirements and traceability

Every requirement names what verifies it. `python -m kestrel_tools.trace` checks this table on every
CI run (through `tools/tests/test_trace.py`). It fails when a reference points at nothing, when a
requirement has no verification, or when a scenario or C++ test traces to no requirement.

Reference forms:

| Form | Means |
|---|---|
| `cpp:Suite.Name` | a GoogleTest case in `tests/` (`cpp:Suite.*` is every case in the suite) |
| `py:file.py::test_name` | a pytest test in `tools/tests/` |
| `scenario:name` | `scenarios/name.cfg`, checked by its `expect_*` rules on every seed |
| `ci:job` | a job in `.github/workflows/` |

## Navigation

| ID | Requirement | Verified by |
|---|---|---|
| NAV-1 | Measurement updates use the correct Kalman gain and Jacobians for every sensor model. | `cpp:Eskf.GpsUpdateMatchesTheScalarKalmanGain`, `cpp:Ukf.MatchesTheKalmanFilterOnALinearMeasurement`, `cpp:NavModel.JacobiansMatchFiniteDifferences`, `cpp:NavModel.BoxMinusInvertsBoxPlus` |
| NAV-2 | The sparse covariance propagation equals the dense reference, and the covariance stays symmetric positive definite. | `cpp:NavModel.SparseCovariancePropagationMatchesDense`, `cpp:AllFilters.CovarianceStaysSymmetricPositiveDefinite`, `cpp:AllFilters.NoiseFreeImuAtRestKeepsTheStateFixed` |
| NAV-3 | With GPS jammed for four minutes, drift stays inside the scenario limit and the filter's covariance stays consistent with its error. | `scenario:gps_denied_survey`, `py:test_scenarios.py::test_filter_is_consistent_across_seeds` |
| NAV-4 | When GPS and visual odometry are both lost, the covariance grows honestly and the vehicle goes home. | `scenario:gps_vo_loss` |
| NAV-5 | A late measurement is fused at the time it was taken; one older than the history is refused. | `cpp:AllFilters.DelayedUpdateEqualsFusingItOnTime`, `cpp:AllFilters.AnOlderDelayedUpdateKeepsANewerOne`, `cpp:NavFilter.RejectsMeasurementsOlderThanItsHistory`, `scenario:vo_latency` |
| NAV-6 | Heading is corrected by the magnetometer, and wind is estimated from rotor drag. | `cpp:AllFilters.MagnetometerCorrectsYaw`, `scenario:high_wind` |
| NAV-7 | Terrain-aided navigation pulls a drifting estimate back without GPS. | `cpp:Terrain.IsZeroAtHomeAndHasTheRequestedRelief`, `cpp:TerrainNav.ConvergesOnTheTrueTrackFromAWrongStart`, `cpp:Terrain.PlaneFitsTheLocalSlopeAndReportsCurvature`, `cpp:TerrainNav.ALaserHeightPullsTheEstimateAlongTheSlope`, `scenario:terrain_nav` |
| NAV-8 | The ESKF, iterated ESKF, UKF and invariant EKF are interchangeable and each meets the same expectations. | `cpp:NavFilter.FactoryRejectsUnknownFilters`, `cpp:Iekf.InvariantTransitionMatchesFiniteDifferences`, `cpp:Iekf.HoveringOnGpsDoesNotInventYaw`, `cpp:Iekf.InvariantCoordinatesRoundTrip`, `py:test_filters.py::test_alternative_filter_meets_scenario_expectations` |
| NAV-9 | On real IMU data (EuRoC V1_02_medium) the aided filter is within 0.1 m RMS and consistent, and with position fixes cut it stays within 1 m on real stereo visual odometry from the sequence's cameras. Skipped when the data has not been fetched. | `py:test_euroc.py::test_replay_on_real_imu_is_accurate_and_consistent`, `py:test_euroc.py::test_stream_members_reads_data_descriptor_members_in_order`, `py:test_euroc.py::test_second_sequence_stays_accurate_though_8x_is_not_enough_to_be_consistent` |
| NAV-10 | With GPS and visual odometry gone, matching a nadir camera image against a reference map gives absolute position fixes with honest uncertainty, so the survey completes. Over featureless ground, or with a badly turned image, the matcher refuses rather than accept a false match. This holds on a real orthophoto too: over a ground-station atlas site (`map_source = atlas:<site>`) the camera and map sample the site's aerial photo at the station's own geometry, and water and uniform ground are refused. | `cpp:MapNav.*`, `scenario:map_nav`, `scenario:map_nav_featureless`, `scenario:map_nav_mission_bay` |
| NAV-11 | Built in single precision (`KESTREL_SCALAR=float`), every filter stays as consistent as in double through a GPS outage, its covariance stays symmetric and positive definite, and the float firmware cross-compiles. | `cpp:Precision.FilterStaysConsistentThroughAGpsOutage`, `ci:embedded` |
| NAV-12 | Real PX4 ULog and ArduPilot DataFlash logs replay through `kestrel_replay` in Kestrel's frames and units; with GPS, baro and magnetometer, and IMU noise inflated to match the log, Kestrel stays within 3 m RMS of the autopilot's own EKF and consistent with it. Skipped offline. | `py:test_flightlog.py::test_ulog_reader_decodes_nested_types_arrays_and_dropped_trailing_padding`, `py:test_flightlog.py::test_dataflash_reader_scales_columns_and_resynchronises_after_garbage`, `py:test_flightlog.py::test_local_frame_is_north_east_down_about_the_origin`, `py:test_flightlog.py::test_kestrel_follows_px4s_ekf_on_a_real_flight_once_the_imu_noise_is_honest`, `py:test_flightlog.py::test_kestrel_follows_ardupilots_ekf_on_an_autotest_flight` |
| NAV-13 | The optional sensors (pitot, optical flow, lidar) are off unless a scenario turns them on, and then draw from their own random stream, so every other run replays unchanged. | `cpp:OptionalSensors.AreOffUnlessAScenarioAsks`, `cpp:Raycast.*`, `cpp:Lidar.FanRunsFromStraightDownToJustBelowTheNose` |
| NAV-14 | A pitot makes wind observable in wing flight, where rotor drag does not apply, and an iced pitot is isolated and re-admitted. Optical flow with its rangefinder carries a survey without GPS or visual odometry, with honest uncertainty. | `cpp:Pitot.ReadsTheAirRelativeSpeedAlongTheNose`, `cpp:OptionalSensors.APitotMakesWindObservableInWingFlight`, `cpp:OpticalFlow.*`, `scenario:airspeed_survey`, `scenario:flow_survey` |
| NAV-15 | A lidar fan adds terrain heights ahead of the vehicle to terrain navigation, staying consistent, and shows the safety monitor rising ground before the altimeter does. | `cpp:OptionalSensors.TheLidarFanShowsTheSafetyMonitorRisingGroundAhead`, `scenario:lidar_terrain_nav` |

## Integrity and fault handling

| ID | Requirement | Verified by |
|---|---|---|
| INT-1 | The innovation gate refuses a GPS jump. | `cpp:AllFilters.GateRejectsAGpsOutlier`, `scenario:gps_glitch` |
| INT-2 | A sensor that keeps failing the gate is isolated, and is re-admitted once it is healthy. | `cpp:SensorHealth.*`, `scenario:baro_fault`, `scenario:mag_disturbance` |
| INT-3 | A slow GPS spoof that passes the gate is detected, with no false alarm on honest GPS. | `cpp:SpoofMonitor.*`, `scenario:gps_spoof`, `scenario:gps_spoof_unmonitored` |
| INT-4 | A frozen IMU axis is detected and the vehicle lands in place. | `cpp:StuckDetector.IgnoresNoiseAndCatchesAFrozenAxis`, `cpp:AllFilters.AGyroFaultWideningSurvivesADelayedReplay`, `cpp:Simulation.AnImuFaultDuringTheClimbStillLandsInPlace`, `scenario:imu_fault` |
| INT-5 | With pseudorange GNSS, RAIM excludes a satellite whose range drifts and keeps the fix accurate; ranges shifted consistently (spoofing the whole solution) pass it, and a fault with only five satellites is detected but refused. | `cpp:Gnss.*`, `scenario:gnss_raim`, `scenario:gnss_raim_off` |

## Mission and autonomy

| ID | Requirement | Verified by |
|---|---|---|
| MIS-1 | The behavior tree resumes running work and lets higher-priority branches pre-empt it. | `cpp:BehaviorTree.*` |
| MIS-2 | The nominal survey completes and lands at home. | `cpp:Simulation.NominalSurveyCompletesAndLandsAtHome`, `scenario:nominal` |
| MIS-3 | Losing the command link starts a return home within the timeout. | `cpp:Simulation.LostLinkTriggersReturnWithinTheTimeout`, `scenario:link_loss` |
| MIS-4 | A low battery sends the vehicle home; a critical one lands it in place. | `cpp:Simulation.CriticalBatteryLandsInPlace`, `cpp:Simulation.AbortedTakeoffLandsDirectlyOnThePad`, `scenario:low_battery`, `scenario:multirotor_long_survey` |
| MIS-5 | The vehicle never leaves the geofence. | `scenario:geofence` |
| MIS-6 | The VTOL flies the survey on the wing and lands in hover. | `scenario:vtol_survey` |
| MIS-8 | A learned contingency policy, flying inside a battery safety floor, covers more of a battery-limited survey than the hand-written rules and never comes down away from home on held-out flights. Its Gymnasium environment passes Gymnasium's checks. | `cpp:Contingency.ALearnedOrOutsideDecisionReplacesTheBatteryAndNavigationRules`, `py:test_contingency.py::test_the_shield_keeps_the_learned_policy_from_running_out_of_battery_away_from_home`, `py:test_contingency.py::test_environment_passes_gymnasiums_checks`, `py:test_contingency.py::test_rewards_add_up_to_the_episode_score`, `py:test_contingency.py::test_published_results_match_the_committed_policies` |
| MIS-9 | A vehicle launched from a moving ship comes back and lands on its heaving deck: it holds over the landing spot matching the ship's speed, descends only into a predicted quiet spell of deck motion (waving off if the deck moves more than predicted), and without GPS finds the deck again with ship-relative beacons. | `cpp:Ship.*`, `cpp:Simulation.HighShipSurveyReturnsToTheMovingDeck`, `cpp:Simulation.SmallDeckUpdatesReuseTheReturnRoute`, `cpp:DeckPredictor.*`, `scenario:ship_recovery`, `scenario:ship_recovery_rough`, `scenario:ship_recovery_no_window`, `scenario:ship_recovery_gps_denied` |
| MIS-10 | Outside autonomy plugs in as a skill through a versioned interface: it sees only estimates and can only request motion. A misbehaving skill is contained by the behavior tree's contingency rules above it and the runtime safety monitor below it, and a malformed request is refused. | `cpp:Skills.*`, `scenario:skill_orbit`, `scenario:skill_rogue`, `scenario:skill_rogue_fence` |
| MIS-7 | A tail-sitter takes off standing on its tail, pitches over into wing flight and back, and keeps its heading with a 3-axis magnetometer, which works nose-up where a yaw angle does not. Its gyros report every turn it makes, however many transitions it flies. | `cpp:TailSitter.StandsOnItsTailThenPitchesOverForWingFlight`, `cpp:TailSitter.GyroAccountsForEveryRotationThroughRepeatedTransitions`, `scenario:tailsitter_survey` |
| MIS-11 | Each aircraft flies at its own cruise, up to 70 m/s on rotors and 300 m/s on the wing, with its own bank limit and acceleration. A wing that turns wider than 300 m follows each survey lane as a line, and flies on before turning when a waypoint lies inside its tightest turn, rather than circling it. A solo VTOL cruising above 500 m climbs in hover to 150 m and flies the rest on the wing. It returns to that height before slowing to hover. Fleet wings also offset their transition heights by pad position. | `cpp:Simulation.AJetFliesItsLanesAtCruise`, `cpp:Simulation.AHighFlyingJetClimbsAndDescendsOnTheWing`, `cpp:Simulation.HighVtolWithoutAWingDrainStartsItsSurvey`, `cpp:Simulation.WingStaysInHoverForAShortReturnHome`, `cpp:Simulation.AReassignedLaneInsideTheTurnDoesNotTrapASurveyWing` |
| MIS-12 | The contingencies see only usable charge: discharge follows power draw, the cell voltage sags under load, and a cold or hot pack locks charge away, so a cold pack that would finish the survey warm turns home early and still lands above the reserve. | `cpp:Battery.*`, `scenario:cold_battery` |
| MIS-13 | Rotor-borne flight has a thrust limit and a motor lag: past the limit the vehicle gives up horizontal acceleration before height, and the motors' spin-up lag sits in series with the attitude response. Every scenario meets its expectations with the default limits. | `cpp:Vehicle.*`, `py:test_scenarios.py::test_run_meets_its_expectations` |
| MIS-14 | The batched learning environment steps N flights in one native call and matches Gymnasium's SyncVectorEnv over single environments bit for bit, autoreset included, at any thread count; its domain randomization stays inside the stated ranges. | `py:test_vector_env.py::test_batched_env_is_bit_for_bit_a_sync_vector_env_of_single_envs`, `py:test_vector_env.py::test_seeded_runs_repeat_exactly_at_any_thread_count`, `py:test_vector_env.py::test_episode_returns_add_up_to_the_score_and_infos_carry_results`, `py:test_vector_env.py::test_domain_randomization_stays_in_its_stated_ranges_and_leaves_the_rest_alone`, `py:test_vector_env.py::test_bad_actions_and_slots_are_refused` |

## Vehicle physics

| ID | Requirement | Verified by |
|---|---|---|
| PHY-1 | With `rotor_model`, a multirotor is a six-degree-of-freedom rigid body with per-rotor thrust behind a motor lag, flown by attitude and rate loops through a mixer that keeps thrust, roll and pitch before yaw; it flies the nominal survey to the same expectations as the simple model. | `cpp:Rotor.HealthyQuadHoversLevelAndTurnsToItsHeading`, `cpp:Rotor.MixerGivesTheWrenchWhenItFitsAndGivesUpYawFirst` |
| PHY-2 | When a rotor fails, the flight controller re-allocates over the rest: a hexacopter keeps attitude and heading, a quadcopter gives up its heading and spins with its thrust held up; the tree lands in place, and a touchdown faster than 3 m/s counts as a crash, which a quad without thrust margin suffers. | `cpp:Rotor.HexKeepsFlyingAndHoldsHeadingWithARotorOut`, `cpp:Rotor.QuadWithARotorOutSpinsButKeepsItsThrustUp`, `scenario:motor_failure_hex`, `scenario:motor_failure_quad`, `scenario:motor_failure_quad_weak` |
| PHY-3 | With `wind_model = dryden`, the wind follows a logarithmic height profile with MIL-F-8785C Dryden turbulence of the stated intensity in all three axes, and the filter, kept on its simpler wind model, still estimates the wind and stays consistent. | `cpp:Aero.DrydenGustsHaveTheirStatedIntensity`, `scenario:dryden_wind` |
| PHY-4 | Rotors near the ground make more thrust (ground effect), and a rotorcraft's wake pushes down on one hovering below it, fading to the side. | `cpp:Rotor.GroundEffectAndWake`, `cpp:VehiclePhysics.GroundEffectLiftsAHoverNearTheGround`, `cpp:VehiclePhysics.RotorWakeAbovePushesDownAndFadesToTheSide` |
| PHY-6 | With `trajectory = minsnap`, a multirotor flies its survey as one minimum-snap trajectory that passes every waypoint, comes to rest at corners sharper than 45 degrees, flies through gentler ones without a kink in velocity or acceleration, stays within 10 % of the speed and acceleration limits, and is tracked with feed-forward. | `cpp:MinSnap.*`, `scenario:minsnap_survey` |
| PHY-5 | With `wing_aero`, wing flight takes lift and drag from coefficients on the air-relative velocity: the wing stalls when slow and the rotors make up its missing lift at hover power, so a survey in strong wind costs more energy than the kinematic model says, and still completes. | `cpp:Aero.WingLiftsAtCruiseAndStallsWhenSlow`, `scenario:vtol_aero_wind` |

## Planning and assurance

| ID | Requirement | Verified by |
|---|---|---|
| PLN-1 | Paths route around no-fly zones, including zones that appear mid-flight, and an unreachable goal is reported. | `cpp:Planner.*`, `scenario:no_fly_zone`, `scenario:no_fly_popup` |
| SAF-1 | The runtime monitor checks rotor and wing commands against restricted zones and terrain, braking in hover and turning away at the bank limit in wing flight. Unexpected surface contact during flight ends the simulation as a crash. | `cpp:SafetyMonitor.*`, `cpp:Simulation.TerrainImpactEndsTheFlight`, `cpp:Simulation.RepeatedTerrainHoldsReturnBeforeTheBatteryRunsLow`, `scenario:nfz_unplanned`, `scenario:nfz_unplanned_wing` |
| EW-1 | Transit legs route around a known GPS jammer when the detour costs less than the jamming, and fly through it when it does not. | `cpp:Planner.GoesAroundAJammerOnlyWhenTheDetourIsWorthIt`, `scenario:ew_transit`, `scenario:ew_transit_unrouted` |

## Multi-drone search and perception

| ID | Requirement | Verified by |
|---|---|---|
| SWM-1 | Drones agree on disjoint lane assignments that cover the search. | `cpp:Cbba.AgentsConvergeToDisjointBundlesThatCoverEveryLane`, `cpp:Cbba.ALaterBidOnlyWinsIfItFinishesSooner`, `cpp:Cbba.DoneFlagsSpreadAndAreFinal` |
| SWM-2 | When a drone is lost, its lanes are re-auctioned and the search still completes. | `cpp:Cbba.ForgottenAgentsLanesGoBackToAuction`, `cpp:Cbba.LosingALaneReleasesEverythingBidAfterIt`, `cpp:Cbba.ALaneInProgressIsScoredOnWhatIsLeftAndKept`, `scenario:swarm_search`, `py:test_swarm.py::test_swarm_meets_its_expectations` |
| SWM-3 | A drone without GPS or visual odometry bounds its drift by ranging to drones that have GPS, and information never flows back to its source. Repeated ranges to one anchor are fused by covariance intersection, so its error is not counted again with every range. | `cpp:CooperativeLocalization.RepeatedRangesToOneAnchorDoNotCollapseTheCovariance`, `scenario:swarm_contested`, `scenario:swarm_contested_solo` |
| SWM-4 | Drones keep their separation (a radius plus both drones' 3-sigma, and a height above and below) when their paths cross, leave vehicles at other altitudes alone, and clear a non-cooperative intruder they see only through a sensor track. | `cpp:Avoidance.*`, `scenario:swarm_dense`, `scenario:swarm_intruder` |
| SWM-5 | On a slow, lossy, rate-limited radio whose range does not span the search, the drones still cover every lane once with no lane flown twice: late or relayed copies of old claims are ignored, own claims are sent before beacons and relays, and an old beacon counts as an uncertain one. | `cpp:Cbba.ALateOrRelayedOldCopyOfClaimsDoesNotUndoNewerOnes`, `cpp:Cbba.IgnoresAMessageThatDoesNotFitItsAuction`, `cpp:SwarmWorld.LateRateLimitedRelayedMessagesStillReachTheAuction`, `scenario:swarm_ddil` |
| SWM-6 | In a mixed fleet each drone bids at the speed its own airframe flies lanes, so a lane goes to whichever drone finishes it sooner, and every wing has its own altitude band even in an all-wing fleet. | `cpp:Cbba.AFasterAirframeWinsALaneItFinishesSooner`, `cpp:SwarmWorld.EachAirframeBidsAtItsOwnSpeedAndWingsFlyAboveRotors`, `scenario:swarm_mixed` |
| SWM-7 | When the drones' broadcast routes predict that a teammate will fly out of range of the rest, or it has gone silent (claims and beacons) for 5 s, the multirotor nearest the hold point flies out in time and holds as a relay until the teammate is predicted to stay within reach of the rest, or nothing is heard for 10 s after the relay is in place. Lanes a drone finishes out of range then reach the others, so if it fails out there only its unfinished lanes are flown again. The relay announces whom it holds for and whom it gave up, so no second drone flies out for the same teammate. | `cpp:SwarmWorld.AnIdleMultirotorHoldsAsARelaySoTheFarDronesClaimsGetThrough`, `cpp:SwarmWorld.APlannedRelayIsInPlaceBeforeTheRadioSplits`, `cpp:SwarmWorld.ARelayAnnouncesItselfSoNoSecondDroneFliesOutForTheSameTeammate`, `scenario:swarm_ddil_relay`, `scenario:swarm_ddil_relay_off` |
| PER-1 | People are geolocated through the estimated pose, and the covariance reflects the navigation error. | `cpp:SarCamera.*` |
| PER-2 | Tracks are confirmed by repeated detections, split tracks merge, and nearby people stay apart. | `cpp:TargetTracker.*`, `scenario:sar_search`, `scenario:sar_gps_denied` |
| PER-4 | At sea, a drifting expanding-square search from a ship finds people carried by the current, with tracks carried along by it, despite sea clutter, and the vehicle lands back on the deck. | `cpp:TargetTracker.FollowsPeopleDriftingWithAKnownCurrent`, `scenario:sea_search` |
| PER-3 | Drones keep moving ground vehicles in custody from rough cues and detections that carry no identity (associated to tracks by global nearest neighbour), tasked by expected information gain weighted by the chance of finding the vehicle; the naive nearest-vehicle rule is the baseline. | `cpp:GroundTracking.*`, `scenario:track_vehicles`, `scenario:track_vehicles_nearest` |

## Verification

| ID | Requirement | Verified by |
|---|---|---|
| VER-1 | A search over a scenario's operating envelope finds flights that break its expectations, scores them by how far they miss, and writes each one out as a scenario file that reproduces it. | `py:test_falsify.py::test_search_finds_a_failure_and_the_written_scenario_reproduces_it`, `py:test_falsify.py::test_margins_agree_with_pass_and_fail`, `py:test_falsify.py::test_templates_fill_ordered_windows_and_reject_bad_specs` |

## Software

| ID | Requirement | Verified by |
|---|---|---|
| SW-1 | A run is deterministic: the same seed reproduces it bit for bit, also when seeds run side by side on a thread pool. | `cpp:Simulation.SameSeedReplaysBitForBit`, `cpp:Simulation.ThreadedSeedsMatchOneThreadExactly` |
| SW-2 | Malformed configuration is rejected with an error, never undefined behavior. | `cpp:Config.*`, `cpp:Scenario.*`, `py:test_scenarios.py::test_simulator_rejects_unknown_scenario_keys`, `ci:fuzz` |
| SW-3 | The filter's per-sample loop makes no heap allocation. | `ci:build-test` |
| SW-4 | The code is free of memory errors and undefined behavior under test, and builds on Linux, macOS and Windows. | `ci:sanitizers`, `ci:matrix`, `ci:clang-tidy` |
| SW-5 | The firmware build matches the desktop filter exactly and survives corrupted serial frames. | `py:test_hil.py::test_device_matches_the_desktop_filter`, `cpp:Simulation.StartsFromTheSharedDefaultCovariance`, `py:test_hil.py::test_device_survives_corrupted_frames`, `py:test_hil.py::test_device_ignores_frames_with_insane_values`, `py:test_hil.py::test_cobs_round_trip`, `ci:embedded` |
| SW-6 | Runs export to MCAP for Foxglove with every telemetry column, and to a versioned binary log whose diff reports the first record and field where two runs part. | `py:test_mcap.py::test_export_has_every_topic_with_the_right_counts`, `py:test_mcap.py::test_unknown_numeric_columns_flow_through`, `cpp:TelemetryLog.*` |
| SW-7 | The stack closes the loop over ROS 2 topics, and the PX4 bridge builds against px4_msgs. | `ci:sil`, `ci:px4-bridge` |
| SW-9 | Kestrel's PX4 bridge flies with PX4's SIH simulator: its estimate agrees with PX4's own through takeoff and hover, and PX4's EKF2 fuses its velocity as external vision without a navigation failure. | `ci:sitl` |
| SW-8 | The live ground station records every operator action as a timed scenario item: an exported session replays bit for bit, rewinding replays the actions before the target from the nearest sim-state checkpoint and reaches the same state as a replay from the start, and a refused action changes nothing. The WebAssembly build is smoke-tested in Node. The session reports each vehicle's behavior tree with every node's last status, and the scenario's limits the station explains decisions against. Each aircraft preset flies its default survey at the stated cruise speed, keeping more than 10 m between airborne aircraft in the regression run. | `cpp:LiveSession.*`, `cpp:Simulation.ACopiedRunFliesOnExactlyAsTheOriginal`, `py:test_aircraft.py::test_each_aircraft_flies_its_survey_at_its_cruise_speed`, `ci:build-test` |
| SW-10 | Python skills use versioned, estimate-only inputs and reject non-finite requests. | `py:test_command.py::test_python_skill_observes_estimates_and_releases_control`, `py:test_command.py::test_python_skill_rejects_a_nonfinite_request` |
| SW-11 | The recorded-flight comparison includes the same baseline modes, noise scales and seed counts for each log. | `py:test_command.py::test_recorded_scores_include_complete_comparable_cases` |
| SW-12 | Every pull request gets a regression report: each scenario flown by the base branch's build and by the pull request's, with the same scenario files and seeds, comparing the seeds that pass every check and the headline metrics. A build that cannot fly a scenario is reported, not fatal. | `py:test_compare.py::test_the_report_marks_regressions_improvements_and_new_scenarios`, `ci:regression` |
