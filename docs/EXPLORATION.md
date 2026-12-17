# Indoor exploration

Open **Studio → Open 3D mapping lab**. The lab opens in its own tab. Select a layout and a team of one to three aircraft. Use **Start** or step through the run, select an aircraft to isolate its observations, then switch back to the shared map. Change the slice height to inspect obstacles above or below the flight plane. Use the ground truth view to evaluate agreement on observed cells. Export the local or shared point cloud in PLY format.

## What the drones can see

The simulated LiDAR sends 864 beams per scan out to 6.5 m. Each ray marks free space up to the first measured surface. Hits add occupied evidence to a 3D voxel grid. The team combines the individual grids and searches known free space for reachable cells beside unknown areas. The aircraft reserve their next steps and favor different frontiers. When no frontier can be reached, the team tries to return to its starting positions. Contact stops the experiment.

Disable loop closure and repeat the same layout to see how drift affects mapping. With closure enabled, scan matching recognizes revisits and adjusts translational odometry along the loop. The mapper reprojects the corrected scans. Ground truth is used to generate measurements, stop on collisions and score map agreement.

## Limits and checks

This is a discrete indoor experiment with fixed heading, known initial alignment, horizontal motion and a shared coordinate frame. The map and scans are three-dimensional. The lab runs independently of the native flight dynamics and outdoor navigation filter. Matching can fail or produce incorrect corrections in similar-looking rooms. Agreement excludes unobserved cells.

Run `node --test tools/tests/exploration.test.mjs` to check ray occlusion, occupancy, drift correction, local and shared maps, mission completion and PLY export.
