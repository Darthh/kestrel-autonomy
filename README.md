<p align="center">
  <a href="https://darthh.github.io/kestrel-autonomy/">
    <img src="docs/assets/kestrel-banner.jpg" width="100%" alt="Kestrel Autonomy — a simulated drone flying over Mission Bay, California">
  </a>
</p>

<h1 align="center">Kestrel</h1>

<p align="center">
  <strong>Test drone navigation without GPS.</strong><br>
  Plan a simulated survey in your browser, then replay it to compare each drone’s estimated and actual paths.
</p>

<p align="center">
  <a href="https://darthh.github.io/kestrel-autonomy/live/"><strong>Launch simulator</strong></a> ·
  <a href="https://darthh.github.io/kestrel-autonomy/live/#monte-carlo">Results</a> ·
  <a href="#run-locally">Run locally</a>
</p>

## Mission Bay survey

**Operate in 2D** &nbsp; Two minutes into the survey, three drones have covered 58% of the area.

![Kestrel’s 2D map showing three drones, seven survey lanes and camera coverage in green](docs/assets/live-ground-station.png)

**Operate in 3D** &nbsp; At the same moment, colored trails trace each drone’s turn between lanes.

![The same flight in 3D with orange, blue and purple tracks over the Mission Bay shoreline](docs/assets/live-ground-station-3d.png)

**[Aircraft hangar](https://darthh.github.io/kestrel-autonomy/live/?hangar=vbat)** &nbsp; Rotate the V-BAT from the survey or choose another aircraft to fly.

![The Hangar showing a 3D view of the V-BAT beside the aircraft gallery](docs/assets/hangar-vbat.png)

## Run locally

Kestrel runs in the browser via WebAssembly. Local builds require CMake 3.20+ and a C++17 compiler.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target kestrel_sim --parallel
./build/kestrel_sim scenarios/gps_denied_survey.cfg --seed 1 --out runs/demo
```

GPS drops out for four minutes in [this survey](scenarios/gps_denied_survey.cfg). Check `runs/demo/events.csv` or [replay the flight](https://darthh.github.io/kestrel-autonomy/live/#monte-carlo/gps_denied_survey/1).

[Station guide](docs/COMMAND.md) · [Technical reference](docs/REFERENCE.md) · [Design notes](docs/DESIGN.md) · [Requirements](docs/REQUIREMENTS.md) · [MIT license](LICENSE)
