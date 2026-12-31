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

## Flying on camera frames

```sh
python -m kestrel_tools.atlas mission-bay          # from tools/, once: decodes the photos
./build/kestrel_sim scenarios/camera_flight.cfg --check --out runs/camera_flight
```

![What the camera saw at four moments of a flight with the corners it tracked, over the same ground on the drone's map](assets/camera-flight.jpg)

With `camera_flight = 1` a drone surveys the shore of Mission Bay from take-off to landing without GPS, and everything its filter learns from the camera comes out of pixels. The model of a camera's velocity and the one of a map match are switched off: a test makes that model absurdly noisy and gets the same flight to the last bit.

**What the camera sees.** Ten times a second a frame of 320 × 240 pixels, 90° across, is made at the drone's true pose from KestrelBeam's aerial photo of 2024 (USDA NAIP, 0.6 m per pixel) laid over the site's elevation, so hills give parallax. The camera adds:

| Effect | Size |
| --- | --- |
| Barrel distortion, darker corners | 8 % at 45° off the axis, 30 % |
| Exposure | 2 ms in full daylight, up to 15 ms in less, smeared over the motion in that time. Automatic, and it takes a few frames to settle |
| Noise | Shot noise of 8,000 electrons in a white pixel by day, and 8 of read noise |
| Rolling shutter | 10 ms from the first row to the last |
| Calibration | Focal length off by 0.3 %, and the direction in the airframe by 0.1° per axis, drawn for each flight |
| Water | The photo's own waves, travelling downwind at 2.5 m/s and changing every 4 s, because a real sea does not stand still |

**What the drone makes of it.** [`visual_odometry.cpp`](../src/navigation/visual_odometry.cpp) finds the best corner in each cell of the frame, follows it into the next one and back again, and takes the turn between them from the gyro. RANSAC then finds the velocity that most tracks agree on. How far off the ground is comes from the estimated height and an elevation map. The noise it states grows with what is not known: the fit, the gyro, the camera's direction, and how uneven the ground is within the uncertainty of the position. Corners on water are left out, since the map says where water is. Every two seconds [`mapnav.cpp`](../src/navigation/mapnav.cpp) lays the same frame flat on the ground and searches for it on the drone's map. Tracking takes 2.6 ms per frame on one desktop core.

**The map is another capture.** It is the atlas's photo of the site, which has 4.4 m pixels and comes from the USGS mosaic without a date. Smoothed to one resolution, 53 textured patches of 200 m on the two photos correlate by 0.88 in the median. At Oceanside, where both come from the same 2024 photo, it is 0.997. The two are also shifted against each other by 2.5 m in the median, as real maps are.

### How well it goes

`python -m kestrel_tools.camera_flight study` flies this. In the first two rows each of the 24 flights has its own wind (up to 10 m/s) and light (from full daylight to a hundredth of it). All numbers are in [camera_flight.json](results/camera_flight.json).

| | Finished | Position error, rms | Worst | Landing, mean | NEES (3 is ideal) |
| --- | --- | --- | --- | --- | --- |
| **On camera frames** | 24 of 24 | **2.0 m** | 5.6 m | 3.3 m | 3.8 |
| The same flights on the velocity model | 24 of 24 | 2.4 m | 11.6 m | 1.8 m | 3.4 |
| Torrey Pines, 130 m of relief | 12 of 12 | 4.1 m | 19.9 m | 2.5 m | 5.1 |
| Light after sunset (0.3 % of daylight) | 12 of 12 | 2.2 m | 16.8 m | 7.7 m | 3.0 |
| Camera mounted 0.5° off instead of 0.1° | 12 of 12 | 2.6 m | 18.5 m | 4.9 m | 4.7 |
| Survey 700 to 1,500 m out at sea | 0 of 12 | 30 m | 195 m | 6.1 m | 2.8 |

The velocity model matches its map against the same photo, so it has the easier map. In the first row, 97 % of the frames above 10 m gave a velocity:

| In the picture | Frames | With a velocity | Error, rms over the axes | Stated |
| --- | --- | --- | --- | --- |
| Land, fields included | 77,812 | 98 % | 0.10 m/s | 0.15 m/s |
| Shore (10 to 90 % water) | 31,586 | 95 % | 0.19 m/s | 0.36 m/s |
| Turning faster than 10°/s | 6,487 | 99 % | 0.24 m/s | 0.37 m/s |
| Open water (sea survey) | 12,298 | next to none | | |

The map gave a fix for 90 % of the frames it was asked about at Mission Bay, 2.0 m off in the median and never more than 15 m. At Torrey Pines, where the two photos look less alike, it was 21 %, and 14 of 623 fixes were more than 15 m off.

### On a real drone's frames

The same C++ code measures the velocity of the drone that recorded EuRoC's `V1_02_medium`, from its own two cameras and gyro. The second camera gives the distances here. Against motion capture:

| | Frame pairs with a velocity | Error, rms |
| --- | --- | --- |
| This front end, with the gyro | 1,709 of 1,709 | 0.050 m/s |
| `kestrel_tools.stereo_vo` (OpenCV), pictures only | 1,682 of 1,709 | 0.132 m/s |

`python -m kestrel_tools.camera_flight euroc data/euroc/V1_02_medium` repeats it once the frames are fetched (`python -m kestrel_tools.euroc V1_02_medium --cameras`, about 1 GB). It is a room and not a landscape.

### On photos taken outdoors

The [VPAIR sample](https://zenodo.org/records/6473989) has 199 photos that a light aircraft took straight down over the Rhine valley, 320 m up and about 45 m apart, over 9 km. They were taken in autumn. The map they are matched with is an older orthophoto taken in summer, with green trees, other shadows and other ships on the river. `python -m kestrel_tools.outdoor` sends them through the same C++ code as `camera_flight`, with the same settings, and nothing was tuned on them:

| | |
| --- | --- |
| Pairs of photos that gave a velocity | 193 of 197, 1.2 % off (rms per axis) |
| Photos that gave a map fix, asked from 20 m off | 80 of 199, 3.2 m off in the median, never more than 15 m |
| Fixes when asked kilometres away, where any fix is wrong | 0 of 199 |
| The whole 9 km on the camera's velocity alone | ends 107 m off, 1.2 % of the way |
| **The whole 9 km with the map** | **7.6 m** off (rms), 18 m at worst, 4 m at the end |

There is no fix for 2.9 km in the middle, over the river, bare fields and an overexposed stretch of railway; the camera's velocity carries it across. All numbers are in [outdoor.json](results/outdoor.json).

What this does not show:

- **It is a replay.** The aircraft flew where it flew, and Kestrel only worked out where that was. A small filter in the tool adds up the velocities and the fixes; without an IMU log, Kestrel's own cannot run.
- **Height and attitude are the aircraft's own.** The sample has no IMU log and no times, so the turn between two photos and the height come from its GPS and inertial navigation. The position does not, apart from the start, where the speed is given too (that first pair is not counted above).
- **It is higher and faster than the flights here,** with 45 m between photos instead of 1 m, from a better camera.
- **The map is a strip.** It is put together from views rendered along the same track, 340 m wide, so there is less around it to be mistaken for the right place.

To repeat it, unpack the sample (861 MB) into `data/vpair` and run `python -m kestrel_tools.outdoor data/vpair/vpair_sample`. Zenodo lists it under CC BY 4.0, its authors' page for academic use only, so this repository holds only the scores.

### Where it fails

- **Below 10 to 15 m it is blind.** The photo has no detail finer than 0.6 m, so the last seconds before touchdown are flown on the IMU. That is why the landings are less exact than with the velocity model.
- **Over open water it has nothing to go by.** The drone notices and turns back, always within the uncertainty it states. All 12 flights come home, 6 m from the pad on average and 29 m at worst.
- **A camera that is mounted badly contradicts the IMU** whenever the drone brakes hard. For those seconds it is left out (`camera_doubted`), and then used again. That happened in 1 of 12 flights with a mount 0.5° off.
- **It is a little too sure of itself.** The shift between the two photos is a steady error, and the filter is not told about it.
- **Houses and trees are flat.** They are in the photo but not in the elevation, so they give no parallax and hide nothing. The drone's elevation map is also the very surface that the frames are made from, unless [`terrain_map_error`](REFERENCE.md#terrain-maps-that-are-wrong) makes it a worse one.
