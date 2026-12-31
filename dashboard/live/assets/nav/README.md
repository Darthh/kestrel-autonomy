# KestrelNav's aircraft detector

`overhead.bin` is a convolutional network of eight layers and 37,000 weights that finds aircraft on the ground in [KestrelNav's](../../../../docs/COMMAND.md#fly-san-diego-without-gps) downward camera. `overhead.json` holds its classes, the score that counts as found, and its test. [`overhead.cpp`](../../../../src/perception/overhead.cpp) runs it in the browser, about five pictures a second.

[`train_overhead.py`](../../../../tools/train_overhead.py) trains it in about ten minutes on a graphics card. It learns from KestrelBeam's 2024 [NAIP](https://planetarycomputer.microsoft.com/dataset/naip) photos at 0.6 m per pixel. The labels are the places where KestrelBeam's [aircraft models](../../../../tools/beam_landmarks) were set by hand on the ones in the photo ([`overhead_labels.py`](../../../../tools/overhead_labels.py)): 360 helicopters, tiltrotors, jets, propeller aircraft and airliners at Miramar, San Diego International, the civil airfields and the northern ramp of North Island. Some 7,000 pictures of streets, hills, water and runways show it what is not an aircraft.

It was tested on the rest of North Island, 5.6 km² that it had not seen:

| Aircraft there | Found | Of those, the right class | False alarms |
| --- | --- | --- | --- |
| 66 | 38 | 28 | 20 |

So it misses four in ten, and a third of what it marks is not a labelled aircraft. It is weakest on helicopters that stand folded or close to clutter, and on propeller aircraft under sunshades. Light aircraft are left out: at this resolution they look much like the dashes on a runway. Ships are not among the classes because KestrelBeam's photos have had them removed from the water.

The photos are in the public domain.
