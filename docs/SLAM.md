# Stereo SLAM in flight

Build the Python extension and set PYTHONPATH as in [Flight experiments](FLIGHT_LAB.md). From the repository root run

```sh
python -m kestrel_tools.slam experiments/visual_loop.cfg --seconds 45 --output loop.npz
```

The survey removes GPS after four seconds. The JSON counts successful geometric loop closures, recoveries after losing the track, and position fixes accepted by the primary filter. The NPZ stores corrected 4×4 camera poses and sparse XYZ landmark observations in metres relative to the first keyframe. The archive includes the keyframe descriptors, camera-space landmarks and original NED alignment for relocalization. Multiple observations of the same feature can appear in the cloud.

Run a second flight over the same area with different exposure gain and focal length. It must recognize a saved keyframe before producing a map position. The original map frame is preserved. Use a new output path if saving the extended map.

```sh
python -m kestrel_tools.slam experiments/visual_loop.cfg --seconds 15 --map-in loop.npz --gain .74 --focal 225
```

StereoMap sees only rectified stereo frames and timestamps. It integrates frame-to-frame motion, stores ORB descriptors and triangulated landmarks, and verifies old views with RANSAC PnP. On a revisit it distributes the pose correction along the intervening keyframes. After tracking loss it withholds map poses until a previously mapped place matches. Raw local velocities stay separate from position corrections.

The 20 Hz runner aligns the first keyframe with the current estimated navigation pose. The filter gates horizontal fixes with a nominal 2 m standard deviation. This uncertainty is illustrative and ignores correlations with odometry. A bad initial alignment persists. Use short surveys with distinctive texture. Matching scans the keyframes linearly, repeated texture can produce false matches, and correction uses interpolation without global bundle adjustment. Ground truth is used to render images only.

## Independent atlas observations

The native map matcher can render its camera from a second orthophoto while keeping the reference fixed. Supply a north-up image registered to exactly the same site extent and pixel grid as aerial.webp. The importer checks dimensions only. An image shift will appear as a navigation error.

```sh
python -m kestrel_tools.atlas mission-bay --observation another-date.tif
./build/kestrel_sim scenarios/map_nav_mission_bay.cfg --set map_camera_alt=1 --out runs/alternate
```

The importer writes the site's ignored observation.gray. The camera uses this raster only when explicitly requested and refuses missing or incorrectly sized observations. Keep the default for a same-photo baseline. The existing water mask and synthetic scene changes still apply. No extra aerial photographs are bundled.
