# Stereo SLAM in flight

Build the Python extension and set PYTHONPATH as in [Flight experiments](FLIGHT_LAB.md). From the repository root run

```sh
python -m kestrel_tools.slam experiments/visual_loop.cfg --seconds 45 --output loop.npz
```

The survey removes GPS after four seconds. The JSON counts successful geometric loop closures, recoveries after losing the track, and position fixes accepted by the primary filter. The NPZ stores corrected 4×4 camera poses and sparse XYZ landmark observations in metres relative to the first keyframe. The map lives for one flight. Multiple observations of the same feature can appear in the cloud.

StereoMap sees only rectified stereo frames and timestamps. It integrates frame-to-frame motion, stores ORB descriptors and triangulated landmarks, and verifies old views with RANSAC PnP. On a revisit it distributes the pose correction along the intervening keyframes. After tracking loss it withholds map poses until a previously mapped place matches. Raw local velocities stay separate from position corrections.

The 20 Hz runner aligns the first keyframe with the current estimated navigation pose. The filter gates horizontal fixes with a nominal 2 m standard deviation. This uncertainty is illustrative and ignores correlations with odometry. A bad initial alignment persists. Use short surveys with distinctive texture. Matching scans the keyframes linearly, repeated texture can produce false matches, and correction uses interpolation without global bundle adjustment. Ground truth is used to render images only.
