# The Windows app

[Kestrel-Setup.exe](https://github.com/Darthh/kestrel-autonomy/releases/download/app/Kestrel-Setup.exe) (about 800 MB) installs Kestrel on Windows 10 or 11 for one person, without an administrator. It takes 940 MB on disk and shows up in the Start menu, on the desktop and under *Installed apps*, where it can be removed.

Windows warns about it on the first start, because it is not signed with a paid certificate: choose *More info*, then *Run anyway*.

It has the same pages as [kestrel-autonomy.com](https://kestrel-autonomy.com/live/), opens at the station, and works without a connection. With one, accounts, leaderboards and the servers of KestrelBeam work as on the site. The street map behind some views still comes from OpenStreetMap.

To update, download it again and install over it. CI replaces the download with every change to `main`.

## How fast

Seconds until each page shows its picture, on a Core Ultra 9 285 with a GeForce RTX 5070 Ti at 2560 × 1440, on 27 December 2026. The site was in Chrome, on a first visit, before the changes below reached it.

| | Site, fast connection | Site, 25 Mbit/s and 40 ms | App |
| --- | --- | --- | --- |
| Station, from starting the program | 1.4 | 4.0 | 0.74 |
| KestrelBeam | 2.1 to 2.7 | 2.2 | 0.56 |
| KestrelBeam, all landmarks and photos | 5.1 to 5.7 | 10.5 | 3.6 |
| Ukraine Sim | 1.6 to 1.9 | 1.8 | 0.63 |
| V-BAT Sim | 0.65 | 0.87 | 0.15 |
| KestrelNav | 0.6 | 0.95 | 0.28 |

In the three seconds after KestrelBeam opened, the app drew 190 pictures a second and the longest freeze was 0.12 s. The site drew 42 to 53, with a freeze of 0.52 to 0.64 s. The very first start of the app takes 1 to 4 s, and a simulator picked in its first seconds up to 2.3 s.

## How it works

`apps/kestrel_app.cpp` is a window with WebView2, the browser engine that Windows brings along. The built site lies beside it in one uncompressed zip, which the program maps into memory. It answers every request to `https://kestrel-autonomy.com/` out of that file and lets the rest, above all `/api/`, go to the real site. The pages so have the site's own address, which the server asks for, and need no second version.

- **Shaders.** The graphics driver takes seconds to compile the shaders of KestrelBeam and Ukraine Sim the first time. After an install the app opens the simulators once out of sight, in a process of their own, so that they are ready. Nothing those pages ask for leaves the PC.
- **Tabs.** A simulator starts to load when the pointer comes to its tab.
- **Not in the app:** the return to the landing page after twenty minutes without input, and *Save site offline*, as everything is there. The sign-in prompt after twenty minutes of use is the same.
- **Why an installer.** With the site inside the program, the first start took 17 s: Windows reads a new program from end to end before it lets it run.

What made the pages themselves slow is fixed for the site too: simulators in tabs that are not on screen no longer draw, KestrelBeam unpacks its landmarks in a worker and compiles the aircraft's shaders without holding up the page, Ukraine Sim no longer calls `closePath()` on paths of whole towns, and each page names its modules in its head, so that the browser fetches them together.

## Building it

With Visual Studio 2022 or its Build Tools, after [building the site](REFERENCE.md):

```powershell
cmake -S . -B build-app -DKESTREL_APP=ON -DKESTREL_BUILD_TESTS=OFF
cmake --build build-app --config Release --target kestrel_app
$env:PYTHONPATH = "tools"; python -m kestrel_tools.app --exe build-app/Release/Kestrel.exe --site site --out dist/Kestrel
```

`dist\Kestrel\Kestrel.exe` runs as it is. The installer needs [Inno Setup](https://jrsoftware.org/isinfo.php): `iscc /DFolder=<full path of dist\Kestrel> /DVersion=2026.12.27 apps\kestrel_app.iss`.

`node --test tools/tests/app.test.ts` runs the program on a site of four files. To look inside a running app, start it with `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9222` and open `chrome://inspect`.
