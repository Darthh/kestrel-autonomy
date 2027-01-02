# Kestrel Command

[Open the station](https://kestrel-autonomy.com/live/) · [Source](../dashboard/live/) · [Map attribution](../dashboard/live/assets/atlas/README.md)

Kestrel runs a seeded civilian research simulation in your browser. The aircraft, telemetry, weather and incidents are simulated. The local survey maps use aerial imagery and elevation data.

## Fly drones over the Donbas front

Open [Ukraine Sim](https://kestrel-autonomy.com/live/#ukraine-sim) beside **Monte Carlo** in Chrome with graphics acceleration enabled. The station pauses your mission and keeps your draft. Leaving the flight view or switching browser tabs pauses the drone. A crash does not.

You start in a **V-BAT** 900 m over Kramatorsk, with a mission: a Russian SA-11 Buk air defence launcher stands somewhere behind the front line.

1. Follow the arrow over the front to the yellow circle on the map, 19 to 25 km away. Set **Speed** to 3× or 10× for the long stretches. It returns to 1× when there is something to see.
2. Search the circle with the camera: drag to look, scroll to zoom, **I** for infrared. The launcher's engine is hot. It stands in one of 30 places, chosen at random.
3. Put the cross on it, zoom in until you can tell what it is and press **X** to mark it for HIMARS. A mark with nothing under it only costs time.
4. The camera follows the launcher. The rocket hits 30 seconds later. Drag to look elsewhere.
5. Fly back to Lazurnyi Field. The V-BAT lands itself within 250 m of it.

The V-BAT holds its height and speed when you release the controls: **W** and **S** move a throttle that stays where you put it. It flies 28 m/s in Normal and 41.7 m/s in Sport. The launchers' places, the answer times and the hit are made up, and nothing shoots at you.

Every other drone starts in a hover 38 m over the streets, with a landing to practise. Follow the gold arrows to Lazurnyi Field, 2.05 km away on the edge of the city. The mini-map zooms in as you approach. In Normal, release the sticks to slow down before the pad. When the guidance turns green, descend gently inside the 24 m circle. A soft landing elsewhere lets you take off again. Open **Mission** to restart the route or switch to free flight.

### Land, and what happens in a crash

Ukraine Sim and [KestrelBeam](#land-on-a-runway) share these rules, which are kinder than real landing gear. [V-BAT Sim](#fly-a-night-patrol-from-a-coast-guard-cutter) lands on its cutter and crashes the same way.

- **Landing help.** Close to the ground the autopilot slows your descent by itself, so holding the descend control ends in a soft touchdown. **FPV** has no such help.
- **A good landing** is on ground that rises less than 8 cm in a metre, roughly level, and not faster than the aircraft's wheels or skids bear. You can take off again.
- **A bump.** Below 9 m/s a drone that touches a wall or a roof edge bounces off.
- **A crash.** Faster than that, too steep, on a slope or in the water, the aircraft explodes. A message says why and counts down from five. Then you fly again, while everything round you goes on. **R** skips the wait in Ukraine Sim and KestrelBeam.

| Action | Keys |
| --- | --- |
| Move forward or back, left or right | W / S, A / D |
| Turn left or right | ← / → |
| Climb or descend | Q / E or Space / Shift |
| Tilt the camera down or up | [ / ] |
| Look around, zoom | Drag the view, scroll or + / − |
| Daylight camera, and again to recentre it | C (double-click also recentres) |
| Infrared (V-BAT, Mavic 3T, Reaper), heat in white or black | I, B |
| Ping: mark the place under the cross, with its grid reference | P |
| Mark a target for HIMARS (V-BAT) | X |
| Fly or pause, restart | Enter, R |
| Map, fullscreen, toggle the flight display | M, F, H |
| Mission briefing or free flight | G |

**Controls**, at the top left, lists the keys. Select its title to fold it away. **Camera**, **Infrared** and **Ping** are also buttons over the picture. Pings show in the picture and on both maps until you restart.

The compass at the top shows where the camera looks, and the blue triangle on it where the drone points. V-BAT Sim, KestrelBeam and KestrelNav have the same one.

Movement keys start the flight. With a standard gamepad, select **Fly**. The left stick controls lift and yaw, the right controls pitch and roll. The on-screen sticks work the same way.

Changing the **Drone** restarts the flight with a fresh pack. Each profile has its own mass, motor response, battery draw, camera and instrument layout.

| Practice drone | Display | Normal | Sport |
| --- | --- | --- | --- |
| V-BAT | Gimbal view with grid references and slant range, thermal, to 60x | 28 m/s | 41.7 m/s |
| Scout | Green horizon and moving scales | 15 m/s | 30 m/s |
| Swift FPV | Wide view and white dotted horizon | 18 m/s | 34 m/s |
| Atlas | Stabilised survey view and amber framing guides | 10 m/s | 20 m/s |
| Mavic 3T | DJI Pilot 2 style: tele frame, zoom presets to 56x, H / D / HS / VS, white or black hot | 15 m/s | 21 m/s |
| Kolibri 15 fiber FPV | Analog video with a Betaflight OSD, letter-spaced callsign and fiber left on a 20 km spool | 24 m/s | 30 m/s |
| MQ-9 Reaper | MTS-B style green symbology: KIAS and MSL tapes, MGRS grid references, slant range, engine gauges, to 160x | 51 m/s | 87 m/s |
| SHARK | Fixed-wing operator feed with a moving map, compass, airspeed (AS), ground speed (GS) and 1× to 30× zoom | 21 m/s | 36 m/s |
| Wild Hornets FPV | Dotted guides, speed in km/h, estimated throttle, pack voltage, flight time and clearance | 22 m/s | 33 m/s |

**SHARK** opens at 400 m. The split screen and five zoom buttons follow [a January 2023 operator recording over Donetsk](https://en.defence-ua.com/weapon_and_tech/how_the_newest_ukrainian_shark_uav_works_over_donetsk_and_why_its_really_cool_video-5438.html). Slant range estimates the distance along the centre of the view to the terrain. On narrow screens, use the map button or press **M**. The [manufacturer’s published speeds](https://ukrspecsystems.com/drones/shark-uas) inform the practice speeds. Like the Reaper, SHARK uses the simulator’s simplified flight model and can hover.

**Wild Hornets FPV** takes its guides, speedometer and throttle display from [a flight test published by Kyiv Post](https://www.kyivpost.com/post/39057). The lower readouts follow [common Betaflight displays](https://oscarliang.com/betaflight-osd/). Practice speeds and power draw are illustrative. Both views use simulated telemetry and show mission guidance in the top bar.

The Reaper starts and stays at least 1,500 m up. It uses the quad flight model with far less drag, so it can hover where the real aircraft cannot. The interfaces are redrawn from published footage and manuals; none is an exact copy. Motor sound follows each airframe's estimated blade-pass tone, which rises with thrust; the Reaper's constant-speed propeller keeps its pitch. Scroll on either map to zoom, or use its **+** and **−** buttons. The keys **+** and **−** zoom the **40 × 40 km** map while it is open.

**Normal** and **Sport** command ground speed. Release the controls to brake and hover. The quad holds vertical speed near zero while the terrain rises or falls beneath it. **FPV** is a separate control mode available on every drone. It uses a body-mounted camera, self-levelling tilt controls and direct collective thrust centred on hover. Add lift as you bank and apply opposite tilt to brake.

**ALT AGL** reports clearance over the terrain mesh. Over a flat building the display switches to **ROOF** and measures clearance above that surface. **Home** shows horizontal distance to launch and **Trip** integrates the three-dimensional path.

The map holds 40 × 40 km of Donetsk Oblast, Ukraine, from Kramatorsk in the north west to Bakhmut in the east. Buildings, streets, names and terrain are real. A red area and line show the ground that Russian troops held in December 2026, traced from [liveuamap.com](https://liveuamap.com/). Towns look as they did before the full-scale invasion, also those that have been destroyed since. The page starts with the ground round you and loads the rest as you fly. Names stand over the towns and landmarks as you fly. **M** opens the flight map with 5 km grid squares. Zoom in for streets, parks, lakes and hills. Select a name to see its Ukrainian spelling. Gold markers give most towns and districts a flat practice roof. Pick **10 m** and **Start here** to approach from above, or **On the roof** to practise takeoff. Pitched roofs, walls, fences and trees are obstacles. A new start opens free flight with a fresh battery. The small quads cannot cross the whole map on one battery.

**Time of day** moves the sun from dawn to night. Light, sky, shadows, glow and reflections are those of [KestrelBeam](https://kestrel-autonomy.com/live/#kestrelbeam). Towns near the front are blacked out at night, so use infrared there. Where the graphics card cannot keep up, the picture gets coarser by itself.

The practice drones use Kestrel's C++ rotor dynamics and battery model in WebAssembly. The 120 Hz browser loop supplies stick commands, gusts, drag, motion and collision checks independently of the mission clock. The airframes, controls, wind and batteries use illustrative parameters. [Map sources and limits](../dashboard/live/assets/plains/README.md)

## Fly a night patrol from a Coast Guard cutter

Open [V-BAT Sim](https://kestrel-autonomy.com/live/#v-bat-sim) between **Ukraine Sim** and **KestrelBeam**. You stand on the flight deck of the national security cutter Stone at two in the morning, north of the Galápagos. Two smuggling boats without lights cross a box of 40 × 40 km, a fast skiff and a low-profile vessel. Fishermen and a container ship are there too. The patrol is fictional and differs each time.

Stone leads Bertholf and Waesche in a V. Drag to orbit and zoom toward the landing mark before launch. After launch, choose **Bertholf** or **Waesche** under **Send a cutter to search**. One escort leaves formation, sweeps the patrol box, and reports new radar contacts. Its dashed line on the radar shows the current leg. **Recall to formation** brings it back to its place alongside Stone. The other escort stays with Stone throughout.

1. **Launch the V-BAT.** It climbs on its tail and tips over onto its wing.
2. **Sea search** (**V**) scans the half of the sea ahead and flies an expanding square. New contacts appear on the radar and in the list. **5×** and **20×** speed up time. It returns to 1× when a boat runs or a boarding team arrives.
3. Select a contact and press **Track** (**T**). The camera follows it. Boats without lights only show in **Infrared** (**I**). Get closer or zoom in until the name of its type appears. Within 1 km a smuggler hears the drone and runs, so **Orbit** (**O**) circles at 1.8 km.
4. Send an alert, as many as you need: **1** suspect vessel, send a boat, **2** it is running, **3** packages overboard, **4** request the helicopter, **5** harmless, stand down. A wrong alert costs points, and the trip of a boat.
5. **Ping** (**P**) marks the place in the reticle. Boats steer to the last position you saw. When they cannot find the target, they ask for a ping.
6. **Land** (**L**) flies back to the Stone. The V-BAT stands up on its tail over the flight deck, sets down and is refuelled. **L** launches it again. After the debrief, **Keep flying** leaves you time to bring it home.

The autopilot stops descending at 150 m. Hold **E** down there and you go on into the sea. A V-BAT that hits the water or a ship is lost, and five seconds later the next one launches. The boats, the smugglers and the clock do not wait.

| Key | Action |
|---|---|
| **A** / **D** | Turn the drone |
| **W** / **S** | Faster, slower |
| **Q** / **E** | Climb, descend |
| **C** | Camera or the view from behind the drone |
| **B** | Heat in white or black |
| Drag or arrow keys | Look around, which lets go of a tracked contact |
| Scroll, **+** / **−** | Zoom |
| **N** | Next contact |
| **L** | Land on the cutter, launch again |
| **Space** | Launch, then pause |

The radar has north up and the drone in the middle. Its antenna turns once in 2.5 seconds, and echoes fade until it comes round again. A line shows where a contact will be in three minutes. Water that the sea search has covered turns blue. Select open water to fly there. Scroll on the radar to change its range.

These figures are published:

| What | Figure | Source |
|---|---|---|
| V-BAT | More than 12 hours, ducted fan, launch from a 15 × 15 ft deck, infrared camera | [Shield AI](https://shield.ai/v-bat/) |
| Passive wide-area sea search | The idea of ViDAR, a camera that finds small dark vessels over a wide area | [Shield AI](https://shield.ai/vidar/) |
| Legend-class cutter | 418 ft long, 54 ft wide, 28 kn | [Coast Guard](https://www.dcms.uscg.mil/Portals/10/CG-9/Acquisition%20PDFs/Factsheets/NSC_0625.pdf) |
| Long Range Interceptor and Over the Horizon boat | 35 ft and 26 ft, both 40 kn | [Coast Guard](https://www.dcms.uscg.mil/Portals/10/CG-9/Acquisition%20PDFs/Factsheets/CutterBoats_0822.pdf) |
| V-BAT aboard the Stone | Drug patrols in the eastern Pacific in 2025 | [Defense News](https://www.defensenews.com/unmanned/2025/11/21/this-drone-is-helping-the-coast-guard-track-down-drug-smugglers/) |
| MH-65 helicopter | Hails, fires warning shots, then disables the engines | [HITRON](https://en.wikipedia.org/wiki/Helicopter_Interdiction_Tactical_Squadron) |

These are estimates: the V-BAT's cruise of 54 kn and top speed of 81 kn, rounded from secondary sources, its climb and bank, the speeds of the smugglers (skiff 18 and 34 kn, low-profile vessel 10 and 13 kn), the helicopter's 140 kn, how far off each sensor picks up a vessel and how far off a drone is heard. The vessels are simplified models. The simulation leaves out weather and sea state limits.

## Explore San Diego County in 3D

Open [KestrelBeam](https://kestrel-autonomy.com/live/#kestrelbeam) to the right of **Hormuz Sim**. It is a 3D model of San Diego County in two halves of 56 × 43 km, and **Area** switches between them. The terrain and photos are USGS survey data. Building heights and pitched roofs were measured by aerial lidar where it covers them. Photos, houses and trees load around the place you are looking at, those ahead first, and are freed again when you have moved on.

| Area | Holds |
| --- | --- |
| San Diego | From Del Mar and Poway to Coronado, Chula Vista and Otay Ranch: La Jolla, Miramar, Mission Bay, downtown and the bay |
| North County | From San Onofre and Oceanside to Solana Beach and Rancho Bernardo: Camp Pendleton, Carlsbad, Vista, San Marcos, Escondido and Encinitas |

The buttons under **Area** go to a few of its best known places, and the names on the map lead to all the others. Zoom out for the names of the cities, and select one to go there. Hundreds of buildings, bridges, piers and ships have detailed models, such as USS Midway with its aircraft, downtown's towers, Snapdragon Stadium, the fleet at Naval Base San Diego, the flight lines at Miramar and Camp Pendleton, San Diego Airport, Legoland, Scripps Pier, Geisel Library, Oceanside Pier and the domes of San Onofre.

Within about a kilometer of you, roads show their real lanes, turn arrows, crosswalks and stop lines, with traffic signals, street lamps, barriers and the green signs over the freeways. Traffic runs on the freeways, and cars stand in the car parks.

**Landmarks** shows or hides the names of towns, neighborhoods and well-known places, such as La Jolla Cove, Petco Park, the San Diego Zoo and Legoland. **Companies** does the same for the logo and name of companies with their headquarters there, such as Sempra and Shield AI downtown, and Qualcomm and LPL Financial near UTC. Where two would overlap, the better known one shows until you come closer.

**How to get around**, on the left, lists the controls below, and those of your aircraft while you fly. Select its title to fold it away.

| Action | Mouse or touch | Keys |
| --- | --- | --- |
| Turn and tilt | Drag | Q / E, R / F |
| Move | Right-drag, or Shift-drag, or two fingers | W A S D or arrows |
| Zoom | Scroll or pinch | + / − |
| Map of the area | **Map** | M |

**Time** moves the sun from 05:00 to 22:00 solar time. After sunset the windows and street lights come on. **Mesh** shows the triangles around the point you are looking at. [How the city is built, and its limits](../dashboard/live/assets/beam/README.md)

### Fly a jet or a drone round the city

**Fly a Drone/Jet** opens the hangar, which shows each aircraft with the flag of its lead developer's country, all together or by **Reusable drones**, **Single-use drones** and **Jets**. The jets fly only in KestrelBeam. Pick one and select **Fly it** to start above the place you were looking at. **C** changes between the view from the nose and the view from behind.

In the F-16C, F-35A, F-15C, F-15E, F-15EX, F/A-18C and F/A-18E, **C** puts you in the pilot's seat instead. Each has a cockpit of its own, whose stick, throttle, dials and screens follow your flight. The head-up display marks the horizon, where the jet really goes, your starting point and your target over the land itself. In the F-35A the helmet shows it. Drag to look round, and let go to look ahead again. Scroll to lean in to an instrument. Aircraft without a pilot on board keep the view from the nose.

| Action | Keys | Gamepad and touch |
| --- | --- | --- |
| Multirotors and helicopters: fly ahead, back and sideways | W A S D | Right stick |
| Multirotors and helicopters: climb and descend, and turn | Q / E or Space / Shift, and ← / → | Left stick |
| Fixed wings: set the speed, and bank | W / S, and A / D | Right stick |
| Fixed wings: climb and dive | Q / E or Space / Shift | Left stick |
| Look round, move closer | | Drag, scroll |
| Map, restart, change aircraft, leave | M, R, H, Esc | Buttons |

A small map in the bottom left corner follows you while you fly, and on wide screens also before that. The orange arrow is your aircraft and the way it points, or the place you are looking at when you are not flying. The light angle in front of it is what you see, so it turns as you look round. **M**, or a click on the small map, opens a large one of the whole area. The flight goes on meanwhile. **M** or **Esc** closes it.

Scroll on either map to zoom, or use its **+** and **−** buttons. On the large one the keys **+** and **−** do the same, and you can drag it. Closer in, both show sharper photos and the names of neighborhoods. Phones have the large map only.

The instruments show the horizon, speed, climb, heading, pitch, roll, throttle, flight time, coordinates and the way back to where you started. Four figures tell how high you are:

| Figure | Meters above |
| --- | --- |
| Height AGL | The ground below you |
| Altitude | Sea level |
| Elevation | Sea level, for the ground itself |
| Clearance | Whatever is below you, such as a roof or a bridge |

**Battery** or **Fuel** shows what is left and for how long. A full one lasts for the aircraft's published range at its top speed: 24 minutes for a Mavic 3, four hours for an MQ-9. Empty, a multirotor sinks to the ground and a fixed wing glides down. **Restart** fills it up. In a race it stays full.

#### Land on a runway

Fighters and fixed wings can land on every runway in the area, such as San Diego International, Miramar and North Island, and on any other ground that is flat, long and dry enough.

1. Line up with the runway from 1 or 2 km out and hold **S** until the speed no longer drops.
2. Hold **E**. The aircraft levels its wings, raises its nose and touches down softly. Wheels come out below 120 m.
3. Keep **S** down to brake. **A** and **D** steer on the ground.
4. To take off, hold **W**, then **Q** once you are fast enough.

Too much speed at touchdown, a slope, a building or water ends in [a crash](#land-and-what-happens-in-a-crash). The fighters' wheels are simple models of the real ones.

#### Fighter jets

| Jet | At sea level | From 11 km up | Load limit | Ceiling |
| --- | --- | --- | --- | --- |
| F-16C Fighting Falcon | 1,480 km/h | 2,178 km/h | 9 g | 15,240 m |
| F-35A Lightning II | 1,300 km/h | 1,976 km/h | 9 g | 15,240 m |
| F/A-18E Super Hornet | 1,310 km/h | 1,915 km/h | 7.5 g | 15,940 m |
| F/A-18C Hornet | 1,345 km/h | 1,915 km/h | 7.5 g | 15,240 m |
| F-15C Eagle | 1,480 km/h | 2,655 km/h | 9 g | 19,800 m |
| F-15E Strike Eagle, F-15EX Eagle II | 1,480 km/h | 2,655 km/h | 9 g | 18,290 m |

A fighter is fastest in thin air, so climb for its full speed. The figures are for a clean aircraft. Those high up are published; few sea-level speeds are, so these follow the airspeed limits quoted most. It gains at most 1 g along its path, about half a minute from cruising to top speed. It turns as tightly as its load limit allows and wider when it is slow, and the instruments show its Mach number. Above 70% throttle it lights its afterburners.

What moves on the real aircraft moves here too: ailerons, flaps or flaperons, leading-edge flaps, tailplanes and rudders follow the stick and the speed, the speed brakes open when it has to slow down, and the nozzles draw in with dry power and open wide with the afterburner. The pilot looks into the turn. In the hangar each jet runs through a check of its controls. The angles are estimates within the limits of the real surfaces.

#### How real it is

This is a light flight model for fun. Each aircraft has its real size and top speed and never stalls. A wing turns as its bank and speed allow: at 60% throttle, a quarter turn takes the X-BAT 7 seconds, an MQ-9 16 and an RQ-4B 40. How steeply and how quickly each drone banks is an estimate by its kind, because the makers publish neither; the fighters bank to their published load limits. All jets show their exhaust, stronger with more throttle. Above 70% the X-BAT lights its afterburner too, and its nozzle draws in and opens as it does so. The V-BAT and X-BAT fly as fixed wings. Buildings and bridges are solid. Trees and traffic are not. Use the **Ukraine Sim** for real rotor dynamics.

### Race against your best run, and everyone else's

**Race** opens the hangar with a course picked. You can also choose one under **Course** after **Fly a Drone/Jet**.

| Area | Course | Length | Way |
| --- | --- | --- | --- |
| San Diego | Downtown Towers | 4.8 km | Up Broadway, into Petco Park, over the Convention Center, between the Grand Hyatt's towers and across USS Midway |
| San Diego | Coronado Bridge | 10.9 km | Down the bay, under the bridge, along the fleet and to the Hotel del Coronado |
| San Diego | La Jolla Coast | 13.8 km | From Crystal Pier past La Jolla Cove and Scripps Pier, up the cliffs and over Geisel Library |
| North County | Oceanside Harbor | 6.8 km | From the pier through the harbor and back over the city |
| North County | Coast Run | 21.2 km | From Oceanside Pier past the Flower Fields and Batiquitos Lagoon to Moonlight Beach |

You start in the air a few seconds before the first ring. Fly through the orange ring; the next one is white. A tag shows how far it is, and an arrow points the way when it is out of view. The clock starts at the first ring and stops at the last, and a missed ring has to be flown through before the next one counts. **R** starts again.

Each aircraft has its own best time on each course, because a jet's says nothing about a quadcopter's. The best run flies along as a blue ghost, which is not solid. Your runs are kept in your browser, and clearing the site's data removes them. When they take up much room, the oldest ghosts go and their times stay. The courses are in [`beam-race.ts`](../dashboard/live/beam-race.ts), and a test flies each one with a quadcopter and a wing. Downtown Towers is too tight for a jet to stay on course.

The hangar shows a **leaderboard** for the course and aircraft you picked: the ten best times, one for each pilot. Everyone can read it. A race you finish while signed in goes on it under your username if it is your best, and you are told your place. Times flown before you signed in stay on your device. The server ([`worker/races.ts`](../worker/races.ts)) takes the page's word for how long a race took and refuses only what the aircraft could not fly at its top speed, so someone who tampers with the page can put up a false time.

### See who else is flying

On [kestrel-autonomy.com](https://kestrel-autonomy.com/live/#kestrelbeam), up to ten pilots share one server of each area, two of them AI, and everyone sees the others' aircraft with the pilot's name over it. You get the first free place. When every server is full, a new one opens for you, and the next people to come join you there. The list at the top right shows your server's code, such as 5DF54H, how many of its ten places are taken, and who is on it. Select a name, there or on the map, to go along with that aircraft, and move the map to let go.

Signed in, you fly under your username. Without an account you are Guest and four digits. Other people's aircraft are not solid, so you cannot crash into them.

Two AI pilots are always in the air, each named Pilot and four digits: an X-BAT that tours the coast in wide banked turns, and a Ghost-X that circles downtown's sights and stops to look at them. Their tours are worked out from the date and the clock, so everyone sees them in the same place, and they are new every day. They take two of the ten places on every server, and rest while **Traffic** is off.

The servers are one Durable Object of Cloudflare's for each area ([`worker/beam.ts`](../worker/beam.ts)). A page reports its place ten times a second and shows the others about a fifth of a second late, so that they move smoothly. Nothing is stored. A local copy has the AI pilots only.

## Fly from Florida to Havana

Open [Florida Sim](https://kestrel-autonomy.com/live/#florida-sim) to the right of **V-BAT Sim**. It is KestrelBeam on a map of 280 × 336 km, from Miami in Florida over the Keys and the Florida Strait to Havana, Cuba, with the same hangar, controls, instruments and servers. From Homestead's runway to the Capitolio it is 328 km.

| Part | Holds |
| --- | --- |
| Miami | Downtown and Brickell, the port, South Beach, Key Biscayne, Coral Gables and Kendall. The map ends at 25.79° N, just short of Miami International Airport |
| Homestead | Homestead Air Reserve Base with its flight line, the speedway, Turkey Point, Florida City and the edge of the Everglades |
| Florida Keys | Key Largo to Key West along the Overseas Highway: the Seven Mile Bridge, the old rail bridge at Bahia Honda, the reef lighthouses, Naval Air Station Key West and the old town. Fort Jefferson in the Dry Tortugas lies 110 km further west |
| Cuba | Havana from Marina Hemingway to Cojímar, with El Morro, El Capitolio, Vedado and José Martí Airport, the port with its piers, the Casablanca shipyard, the container terminal and the refinery, then the bridge at Bacunayagua, Matanzas and Varadero. West of Havana to the port of Mariel, and the towns of the plain to the south, from Artemisa to Güines and Jovellanos |

Fly low to see the detail. Within about 500 m the houses get balconies, porches, shutters, water tanks and air conditioners, and within 60 m of the ground, except on a phone, the grass is made of blades that bend in the wind. That grass grows on the San Diego maps too.

The Casablanca shipyard is the one that the United States struck on December 28, 2026. The map shows it as it was before.

**Borders.** The large map (**M**) shows the agreed sea borders between the United States, Cuba and the Bahamas in yellow, and a dashed line 12 nautical miles off each coast. Inside it lie a country's own waters, tinted, and beyond it international waters. The strip at the bottom says whose waters you are over, and **Borders** turns all this off. International waters here still belong to a country's economic zone, which covers fishing and drilling but not passing through or flying over.

**Bombs.** The F-35A, F-15E, F-15EX and F-16C carry GBU-39 glide bombs on this map: 8, 16, 16 and 8. Click or tap a target and press **B**, the **Bomb** button or the first button of a gamepad. The orange diamond shows the target, how far it is and the seconds until the bomb hits. Without a target the bomb goes to the white ring, where it would fall by itself. Click the target again to clear it. A message says when a target is too far, too close, too low or behind you. New bombs come 20 seconds after the last one.

A bomb tears a hole about 26 m wide through buildings, piers and ships, with floors, rubble and soot, and leaves a crater on open ground. You can fly through a hole. After 5 minutes everything grows back. Everyone on your server sees the same damage, and so does whoever joins within those 5 minutes. This is a game: the size of the hole, the bomb's path and the smoke are made up for it, and Kestrel's own simulator has nothing of the kind. The real F-35 carries these bombs inside, where you could not see them.

Only what is near you loads: photos, houses, trees and the shore within 5 km, coarser photos of the land out to 30 km, and one picture of everything beyond. The open sea needs no files. What you leave behind is freed.

**1×, 5×, 10×, 20× and 50×**, above the flight's buttons or on keys **1** to **5**, run the flight that many times faster. The aircraft flies as it would in that time, so at 50× a second on the stick is most of a minute of turning: slow down to steer closely or land. After a crash the speed is back at 1×. An F-16 at full throttle low over the sea crosses in 13 minutes, or 16 seconds at 50×, and a Mavic 3 in over four hours, or five minutes. No tank or battery runs empty here, because most drones could not cross. [How the map is built, and its limits](../dashboard/live/assets/beam/README.md#florida-sim)

## Fly the Strait of Hormuz

Open [Hormuz Sim](https://kestrel-autonomy.com/live/#hormuz-sim) to the right of **Florida Sim**. It works the same way on a map of 304 × 304 km, from the mountains behind Bandar Abbas in Iran to the desert south of Dubai, with the same hangar, controls, instruments, servers and the speeds from 1× to 50×. No tank or battery runs empty here either. Dubai to Bandar Abbas is 241 km.

**Aircraft with wings start over Dubai International Airport**, above runway 30L and heading for the Creek, wherever you were looking. Drones that hover start where the camera looks.

| Part | Holds |
| --- | --- |
| Dubai | Every building on the map, 390,000 in all, with Burj Khalifa, Burj Al Arab, both Atlantis hotels on the Palm, the Dubai Frame, the Museum of the Future, the Emirates Towers, Ain Dubai, the towers of the Marina, Downtown and Sheikh Zayed Road in the looks of their districts, the Opus, the DIFC Gate, Madinat Jumeirah and Al Fahidi with their wind towers, the golden metro stations, the Creek with its dhows, Meydan, Expo City, the airport with its concourses and airliners, and Jebel Ali Port |
| The Emirates | Sharjah, Ajman, Umm Al Quwain, Ras Al Khaimah with Jebel Jais, and on the other coast Dibba, Khor Fakkan, Fujairah and its oil terminal, and Hatta |
| Oman | The fjords of Musandam, Khasab with its castle, and Shinas |
| Iran | Bandar Abbas with Shahid Rajaee Port and the refinery, Qeshm, Hormuz, Larak and Hengam, Minab, and the coast to Bandar Lengeh and Sirik |
| The strait | The shipping lanes with [oil tankers](#fly-the-strait-of-hormuz) that sail, container ships and gas carriers, ships at anchor off Fujairah, and the islands of Abu Musa, the Tunbs and Siri |

There are two races: **Dubai Coast**, 26 km through the Dubai Frame, along the beaches and over the Palm to Atlantis, and **Musandam Fjords**, 18 km between cliffs.

**Borders.** The large map (**M**) shows the waters of the Emirates, Oman and Iran to 12 nautical miles and the agreed lines between them. The waters round Abu Musa and the Tunbs, which Iran holds and the Emirates claim, are marked as disputed.

**Oil tankers.** About 80 sail in and out through the strait, and 13 lie at anchor. Everyone on a server sees the same ones in the same places, and the maps show them in orange. You can sink them in four ways:

- **Missiles.** Jets carry four and large drones, such as the MQ-9, two. Point the nose at a tanker within 30 km, or select one. Yellow brackets close in on it with faster and faster beeps, and after 1.4 seconds they turn red with a long tone: it is locked. Press **F**, the **Missile** button or the second button of a gamepad. You hear the missile leave and its motor draw away, and the box counts the seconds until it hits. New missiles come 20 seconds after the last one.
- **Bombs.** Every aircraft carries some here, and small drones carry small ones. Press **B** or the **Bomb** button while a tanker is locked and the bomb follows it. Without a lock, or when the locked one is out of a bomb's reach, bombs work as over [Florida](#fly-from-florida-to-havana).
- **Crashing into one** with a drone or a jet.

The tanker blows up, burns and goes down, and another sails in its place after 5 minutes. Each one that is hit raises the **price of oil**, which stands below the compass, by $2 for everyone on the server. It starts at $90 a barrel, and a notice says what it costs now and who hit the tanker with what. The price lasts for as long as someone is on the server. This is a game: the ships, the missile and the price are made up, and Kestrel's own simulator has nothing of the kind.

**What is not real.** The ships, the aircraft at the gates, the containers and the parked cars are made up. No open map has more than a few buildings in Iran, and some new quarters of the Emirates are missing too, so the houses there stand by rule along streets that are mapped. [How the map is built, and its limits](../dashboard/live/assets/beam/README.md#hormuz-sim)

## Fly San Diego without GPS

Open [KestrelNav](https://kestrel-autonomy.com/live/#kestrelnav) to the right of **KestrelBeam**. First set a route on the map, then a simulated drone flies it with GPS jammed from takeoff. The standard route is 13 km, from the bay side of Point Loma over the ridge, North Island and the bay to downtown San Diego. It knows where it starts. After that it goes by what it sees, on Kestrel's own [navigation filter](REFERENCE.md#navigation-filter), and lands at the last point.

**The route** can go anywhere between Pacific Beach, the end of Point Loma and Balboa Park, 12 by 16 km:

- Select the map to add a point at the end, or select a leg to put one into it. Drag a point, or the start, to move it.
- Each point has a height over the ground, 40 to 400 m. A leg that would pass less than 40 m over a hill is raised, and so is a point lower than the start.
- **Speed** and **Wind** hold for the whole flight. The wind blows from the west, and the drone makes 19.5 m/s through the air, so it is slow on its way west in a strong one.
- **Start the flight** stays off, with the reason beside it, while the route begins or ends on water or within 18 m of a building, has a point inside a tower, goes further than 12 km north, south, east or west of its start, or is longer than the battery.
- **Standard** brings the standard route back. After takeoff, **Change route** returns to the map.

**Real place** (**V**) shows San Diego itself, in 3D as in KestrelBeam, instead of the map that the drone carries. It is on while the route is set, and can be switched on in flight.

The black map with its wire mesh is the map that the drone carries. The aerial photo appears where its camera has been. The orange line is where it thinks it is, and the green one where it is. **Position error** at the bottom is the distance between the two. Over eight flights of the standard route it was 6 m at most, and the drone landed within 5 m of its mark. On ten random routes, some between the towers and some from the top of Point Loma, it was 8 m at most, and every flight landed within 5 m of its last point.

| Aid | What it does | Where it fails |
|---|---|---|
| **Visual odometry** (**2**) | Measures the drone's motion from picture to picture | It drifts, because it never sees a place it knows |
| **Optical flow** (**3**) | Measures speed over the ground from the downward camera, scaled by the altimeter | With a wrong height, its speed is wrong too |
| **Terrain matching** (**4**) | Compares the ground's height under the drone with the map | On flat ground and over roofs |
| **Photo matching** (**5**) | Finds the camera's picture in an aerial photo | Over water and bare concrete, where every place looks alike |

Select an aid to switch it off or on. **GPS** (**1**) can be switched on as well. **Compare without each aid** flies the same route four more times, and draws their errors beside this flight's.

**Jam it** (**J**) starts a repeater that plays the radar altimeter's signal back late, so that the ground seems up to 80 m further down. The altimeter tells the false echo by three things: it has no tail, it does not flicker, and it is too strong for its range. The panel shows echoes that it believes in green and the others in red. Switch the **Echo check** (**K**) off, and the altimeter follows the strongest echo.

**Downtown** is not on the drone's map. Its lidar finds the towers in blocks of 2 m, and an A* search plans a way between them again each time something new stands in the way. Select the ground anywhere to send the drone there, and **Back to route** (**R**) to let it go on.

**Downward camera** shows the ground at 0.6 m per pixel. The points are corners in the picture, each with its motion over half a second. A small neural network marks aircraft on the ground, and the [data page](../dashboard/live/assets/nav/README.md) says how well it does.

| Key | Action |
|---|---|
| **1** to **5** | Switch GPS and the four aids |
| **J** / **K** | Jam the altimeter, check its echoes |
| **V** | The real place, or the drone's map |
| **T** | View from the top |
| **R** | Back to the route |
| **Delete**, **Shift** + arrow keys | While the route is set: remove or move the picked point |
| Drag or arrow keys | Look around. While the route is set, a drag moves the map and **Shift** + drag turns it |
| Scroll, **+** / **−** | Zoom |
| **Space** | Start, then pause |

What is real: the terrain, the photos, the building outlines and the estimator, planner and lidar map, which are the ones that Kestrel flies everywhere. What is simplified: the sensors are models with noise. Visual odometry and optical flow are computed from the simulated motion and not from the pictures. The matcher compares a picture of 24 × 24 pixels with the photo that it was cut from, after noise, changed detail and a registration error of about a metre are added. A real flight would do worse.

The idea comes from four projects by Ajinkya Patil: [flying without GNSS](https://github.com/Ajinkya-001/LRLA), [occupancy mapping with A* planning](https://github.com/Ajinkya-001/Autonomous-UAV-Navigation-System), [telling false radar echoes from real ones](https://github.com/Ajinkya-001/An-AI-Based-FMCW-Radar-Jammer-Detector) and [finding aircraft in satellite pictures](https://github.com/Ajinkya-001/Identifying-Military-Assets-with-Satellite-Image-Analysis). KestrelNav shares no code, data or pictures with them.

## Fly over the real city

Missions based at **Mission Bay**, **Downtown San Diego**, **Pacific Beach**, **La Jolla**, **Miramar** and **Oceanside** fly in the same world that KestrelBeam shows. Downtown flights start from Tuna Harbor Park beside the USS Midway, Pacific Beach's from the sand beside Crystal Pier, La Jolla's from Kellogg Park, Miramar's from a business park on Miramar Road and Oceanside's from the beach by the pier.

- **On screen.** With the aerial map on, **3D** shows the city under the drones, lanes and zones. The chase, cockpit, color and thermal cameras look at it too. In 2D, sharper photos appear as you zoom in.
- **In the simulation.** The ground is surveyed every 10 m, and buildings, docks and bridge decks are solid. Quads fly between, around or over buildings, and wings go around them. A drone that hits one crashes, and one behind a tower can lose the radio. The dotted line ahead of a drone is its planned detour. The laser altimeter measures roofs, and cameras cannot see people behind walls.
- **Radio.** The ground station has a 10 m mast at the launch point. Downtown it also has relays on up to seven tall roofs over the plan, at least 300 m apart.

The preflight brief counts the buildings that reach the planned altitude. To fly over open, flat ground instead, clear **Fly over the real ground and among the real buildings** in the plan. Ship missions, aircraft survey presets and the other bases do not use the city.

## Start at Mission Bay

The station opens **Shoreline survey** with three Shield AI V-BATs. Each of the seven survey legs is 750 m long. Adjacent legs are 150 m apart, spanning 900 m across the survey. The planned legs total 5.25 km across the fleet. The recorder also counts travel to the survey, turns and returns to base, so recorded distances vary.

**Plan → Review preflight** shows the route dimensions. The optional **Load survey preset** button replaces the shoreline route with a separate aircraft example. Shared links and saved plans retain their own geometry.

![Mission Bay shoreline survey with three V-BATs](assets/live-ground-station.png)

## Read the operator display

The **Command** view (the default) draws the picture an operator's C2 software would.

- **Tracks.** Each aircraft is a friendly air track in MIL-STD-2525 style: a dome frame with an airframe glyph and a speed leader showing where it will be in 30 s. A data block gives altitude (`A040`), ground speed (`G18`) and, for the selected aircraft, heading, 2σ position uncertainty and a 10 m MGRS reference. History dots mark the last three minutes. A dashed amber frame means no telemetry; red means lost.
- **Geometry.** Range rings and a compass rose surround HOME. A line from HOME to the selected aircraft is labelled with bearing and range. The selected aircraft also shows its camera footprint on the ground (the synthetic nadir camera's frame, with its centre marked) and a dotted line to the point its guidance is flying to.
- **Grid and cursor.** The MGRS grid follows UTM, drawn from a local fit that is good to well under a metre across a field map. Move the cursor to read MGRS, latitude and longitude, ground elevation, and range and bearing from HOME.
- **Status strip.** Across the top of the map for the selected aircraft: flight mode (`MISSION`, `RTL`, `LAND · EMERG`, `NO TLM`), navigation source and 2σ (`GPS UNCHECKED` once a spoofed GPS could lead the aircraft far off unnoticed), link bars against the radio range, fuel or battery with minutes left, wind (direction it blows from), remaining lanes and distance to the next waypoint, and mission elapsed time.
- **Master warning and caution.** Left of the survey figures, red for critical alerts and amber for warnings. They flash until you select them, which acknowledges every alert of that level. Advisories are cyan in the log.
- **Instruments and camera.** The detail panel's primary flight display draws attitude from the engine's quaternion, with ground-speed and height tapes and a heading tape. **Camera** shows the synthetic feed with a full-motion-video overlay: sensor and frame-centre MGRS, height, slant range, field of view, UTC and a reticle.
- **Dark streets.** **Layers → Dark streets** inverts OpenStreetMap to grey, the dark basemap of C2 displays. `?basemap=dark` in the address opens with it.

![The Command view on the dark-streets basemap: tracks with data blocks, range rings, MGRS grid, status strip, master annunciators and the primary flight display](assets/live-ground-station-dark.png)

## Follow a handoff

1. Choose **Menu → Guided demo → Start guided simulation**. **Wildfire Watch** opens 50 seconds into a three-aircraft survey at Lake Cuyamaca. Use **Restart** to see the launch. Keep the default seed and settings for this walkthrough.
2. At 55 seconds KST-02 stops reporting. Select the alert. Check the timestamp of its last report, then select a remaining aircraft and open **Behavior tree** to inspect its current activity. The tree is the engine's own, with every node's status as of the last change of path: which conditions failed (so no emergency or return was needed), which actions succeeded and which one is running. **Operator** shows estimates. The truth view is for evaluating simulation errors.
3. Open **Fleet** and watch two unfinished lanes change hands. Bookmark the handoff with **B**. Use **Run to end** to finish the exercise.
4. Open **Debrief**. The two remaining aircraft complete all seven lanes, yet some ground stays unobserved. Lane completion counts finished assignments. Coverage counts sample points in the estimated camera footprint on a 32 × 24 grid. Turn on **Coverage** to find the gaps.
   If you made instructor changes (a failure, a jammer, an outage), **Fly it without them** reruns the same plan and seed without them in a background worker and reports the difference in survey time.
5. Choose **View report → Print or save PDF** for an instructor summary. The report follows the current playback time.

## Build a different exercise

**Plan** offers 13 templates and seven sites. Start with a survey to edit the fleet and geometry. Some exercises, including moving-deck recovery, use one aircraft.

- Use **Draw area** to replace the survey rectangle. **Priority box** measures a smaller area separately. It leaves the assignment order unchanged. Check the route preview after an edit and use undo or redo as needed.
- Select an aircraft for the whole team or enable **Choose each aircraft** for a mixed fleet. **Load survey preset** applies optional example parameters for V-BAT, Ghost-X or Bolt on eligible surveys.
- **Use map elevations in the simulation** passes a 65 × 65 sampled grid to the engine on eligible sites. With the flat surface, the map can still display terrain. Review apparent ground clearance with that difference in mind.
- Set conditions and a seed, add a briefing or markers, then choose **Review preflight**. Duration, energy and coverage forecasts are estimates.
- **Save plan** keeps up to 30 plans in this browser. Download the plan JSON to move it elsewhere. A shared link includes the plan, notes, markers, bookmarks and instructor actions through the selected time. Anyone with the link can read that information. The receiving browser repeats the run with its installed build, so results can change between versions. Captured images stay out of links.

## Inspect the aircraft

The **Drone type** buttons beside **Under** filter the aircraft dropdown and the gallery together. Choose **All** to see everything. Every model starts in a group. **Single-use drones** holds the one-way and loitering designs, such as the Shahed-136, Lancet and FP-1. **Reusable drones** holds aircraft that land and fly again. Every aircraft in both groups can fly in a plan. To reorganize the collection, select an aircraft and change **Group** below the preview. Group choices stay in this browser and have no effect on a plan or on the aircraft’s behavior.

Open **Menu → Aircraft hangar** and select one of 47 aircraft from the gallery or the dropdown. Each flag shows the lead developer’s country. Choose **Studio**, **Top**, **Side** or **Under**, then drag or use the arrow keys to orbit. Beside the aircraft name, the hangar lists its average cost, maximum speed, maximum height (service ceiling) and maximum range from public reports; a "~" marks an estimate where sources disagree or publish no figure. Every aircraft offers **Use in plan**, and the preflight review repeats the reported figures. In the simulator a single-use drone flies the same unarmed survey as any other aircraft and returns to base; no warhead or strike is modelled.

**Sort by** orders the gallery and aircraft dropdown together. The hangar opens with **Name** sorted A–Z. Choose **Country** to group aircraft alphabetically by country, **Creation date** for newest debuts first, or **Avg cost**, **Max speed**, **Max range** or **Max height** for highest values first. Use the arrow to reverse the order. Sorting keeps your selection and **Drone type** filter.

Hover over or tap **Aircraft** or **Sort by** to open the list below the field. From the keyboard, press **Enter** to open, use the arrow keys or type the start of a name, then press **Enter** to select. **Escape** closes the list without changing the selection.

The debut year refers to a first flight, public unveiling or release. When an exact year is unclear, a `~` marks the estimate. Select the aircraft to see the event used and follow the link below **Use in plan** for the source of the estimate.

![Aircraft hangar sorted by debut year with the DJI Mavic 3 selected](assets/aircraft-hangar.png)

[Open X-BAT in the hangar](https://kestrel-autonomy.com/live/?hangar=xbat) to inspect the model in its gray digital camouflage, measured from photographs of the first full-size prototype, its bay doors shut. [Shield AI describes X-BAT](https://shield.ai/shield-ai-unveils-x-bat-an-ai-piloted-vtol-fighter-jet-for-contested-environments/) as an uncrewed jet designed for vertical takeoff and landing with Hivemind autonomy. The hangar and preflight panel show [Shield AI’s published cruise speed of Mach 0.80](https://shield.ai/x-bat/) for reference, and its plan flies the tail-sitter model at 250 m/s. Opening the preview leaves the default Mission Bay survey and its three V-BATs unchanged.

All 47 models are unarmed visual approximations in normalized display units. V-BAT, X-BAT, Omen and Roadrunner use the tail-sitter simulation. Ghost-X, Bolt, Anvil, both Fire Scout variants, the DJI Mavic 3, Autel EVO Max, Vampire and the FPV quadcopter use generic rotor dynamics. The other fixed-wing aircraft, from the MQ-9 Reaper to the Shahed-136, use a generic VTOL wing approximation.

Five aircraft of Anduril's that are new or still to come, the YFQ-44A Fury, Omen, Roadrunner, Anvil and Altius-600, were measured from public photos: the cameras of the photos were worked out, and each model's outline was laid over them. What no photo shows, such as Omen's belly and the insides of ducts, is made up. Anduril publishes few figures, so most of those in the hangar are estimates, marked with ~. Measured against the missile of known length under its wing in an Air Force photo, the Fury is about 32 ft long, not the 20 ft that is often repeated.

### Each aircraft flies its own survey

Choosing an aircraft in the plan, or **Use in plan** in the hangar, replaces the survey with one sized to that aircraft. It flies at its cruise speed, from 15 m/s for a DJI Mavic 3 to 140 m/s for the jet Shahed-238 and 250 m/s for X-BAT. Its lanes are spaced for its camera footprint and its turn. Its fuel or battery drains over its reported endurance. A Mavic 3 surveys about 1.5 × 0.6 km near the base; an MQ-9 Reaper about 9 × 7 km; an X-47B four lanes across most of the 32 km field map. The preflight review lists each preset's cruise, turn radius, endurance and survey size. **Load survey preset** restores it after you redraw the area.

Winged aircraft follow each lane as a line and turn between lanes at their bank limit: 35° for most, 45° to 65° for the RQ-4B and the jets. A jet turns about 2–3 km wide, so its lanes sit kilometres apart and its first lane may start with a loop to line up. Each winged aircraft flies high enough for its camera strip to span its lanes: jets at 3,000 to 4,400 m, an MQ-9 at 1,700 m. Plans can fly up to 6,000 m. A VTOL cruising above 500 m climbs in hover to 150 m, then climbs the rest on the wing at about 15% of its speed. Coming home, it circles down on the wing to 150 m before it slows to hover and lands. Mixed fleets, ship exercises and skills keep the exercise's area and generic physics. Cruise speeds, banks and endurance are illustrative estimates from public reports, not flight-test data.

### Edit the models in Blender

Open the [fleet scene](../design/Kestrel-Fleet.blend) to compare all 47 models. Each aircraft has its own collection and a parent object named after its model ID. The individual files below include a camera, lighting and a studio floor. Press **F12** in any one of them to render the aircraft.

![Blender studio renders of the ten Kestrel aircraft](assets/blender-fleet.jpg)

| Hangar preview | Editable scene | Web model |
| --- | --- | --- |
| [Shield AI V-BAT](https://kestrel-autonomy.com/live/?hangar=vbat) | [V-BAT.blend](../design/V-BAT.blend) | [vbat.glb](../dashboard/live/assets/aircraft/vbat.glb) |
| [Shield AI X-BAT](https://kestrel-autonomy.com/live/?hangar=xbat) | [X-BAT.blend](../design/X-BAT.blend) | [xbat.glb](../dashboard/live/assets/aircraft/xbat.glb) |
| [Ghost-X](https://kestrel-autonomy.com/live/?hangar=ghostx) | [Ghost-X.blend](../design/Ghost-X.blend) | [ghostx.glb](../dashboard/live/assets/aircraft/ghostx.glb) |
| [Bolt](https://kestrel-autonomy.com/live/?hangar=bolt) | [Bolt.blend](../design/Bolt.blend) | [bolt.glb](../dashboard/live/assets/aircraft/bolt.glb) |
| [MQ-8B Fire Scout](https://kestrel-autonomy.com/live/?hangar=mq8b) | [MQ-8B.blend](../design/MQ-8B.blend) | [mq8b.glb](../dashboard/live/assets/aircraft/mq8b.glb) |
| [MQ-8C Fire Scout](https://kestrel-autonomy.com/live/?hangar=mq8c) | [MQ-8C.blend](../design/MQ-8C.blend) | [mq8c.glb](../dashboard/live/assets/aircraft/mq8c.glb) |
| [MQ-9 Reaper](https://kestrel-autonomy.com/live/?hangar=mq9) | [MQ-9.blend](../design/MQ-9.blend) | [mq9.glb](../dashboard/live/assets/aircraft/mq9.glb) |
| [MQ-1B Predator](https://kestrel-autonomy.com/live/?hangar=mq1b) | [MQ-1B.blend](../design/MQ-1B.blend) | [mq1b.glb](../dashboard/live/assets/aircraft/mq1b.glb) |
| [RQ-4B Global Hawk](https://kestrel-autonomy.com/live/?hangar=rq4b) | [RQ-4B.blend](../design/RQ-4B.blend) | [rq4b.glb](../dashboard/live/assets/aircraft/rq4b.glb) |
| [RQ-7B Shadow](https://kestrel-autonomy.com/live/?hangar=rq7b) | [RQ-7B.blend](../design/RQ-7B.blend) | [rq7b.glb](../dashboard/live/assets/aircraft/rq7b.glb) |

#### Gallery models

![Studio renders of the first eight gallery scenes](assets/blender-exhibits.jpg)

| Hangar preview | Editable scene | Web model |
| --- | --- | --- |
| [Northrop Grumman X-47B](https://kestrel-autonomy.com/live/?hangar=x47b) | [X-47B.blend](../design/X-47B.blend) | [x47b.glb](../dashboard/live/assets/aircraft/x47b.glb) |
| [Anduril YFQ-44A Fury](https://kestrel-autonomy.com/live/?hangar=fury) | [YFQ-44A-Fury.blend](../design/YFQ-44A-Fury.blend) | [fury.glb](../dashboard/live/assets/aircraft/fury.glb) |
| [Anduril Omen](https://kestrel-autonomy.com/live/?hangar=omen) | [Omen.blend](../design/Omen.blend) | [omen.glb](../dashboard/live/assets/aircraft/omen.glb) |
| [Anduril Roadrunner](https://kestrel-autonomy.com/live/?hangar=roadrunner) | [Roadrunner.blend](../design/Roadrunner.blend) | [roadrunner.glb](../dashboard/live/assets/aircraft/roadrunner.glb) |
| [Anduril Anvil](https://kestrel-autonomy.com/live/?hangar=anvil) | [Anvil.blend](../design/Anvil.blend) | [anvil.glb](../dashboard/live/assets/aircraft/anvil.glb) |
| [Anduril Altius-600](https://kestrel-autonomy.com/live/?hangar=altius600) | [Altius-600.blend](../design/Altius-600.blend) | [altius600.glb](../dashboard/live/assets/aircraft/altius600.glb) |
| [Dassault nEUROn](https://kestrel-autonomy.com/live/?hangar=neuron) | [nEUROn.blend](../design/nEUROn.blend) | [neuron.glb](../dashboard/live/assets/aircraft/neuron.glb) |
| [General Atomics Avenger](https://kestrel-autonomy.com/live/?hangar=avenger) | [Avenger.blend](../design/Avenger.blend) | [avenger.glb](../dashboard/live/assets/aircraft/avenger.glb) |
| [LUCAS](https://kestrel-autonomy.com/live/?hangar=lucas) | [LUCAS.blend](../design/LUCAS.blend) | [lucas.glb](../dashboard/live/assets/aircraft/lucas.glb) |
| [Shahed-238](https://kestrel-autonomy.com/live/?hangar=shahed238) | [Shahed-238.blend](../design/Shahed-238.blend) | [shahed238.glb](../dashboard/live/assets/aircraft/shahed238.glb) |
| [Shahed-136](https://kestrel-autonomy.com/live/?hangar=shahed136) | [Shahed-136.blend](../design/Shahed-136.blend) | [shahed136.glb](../dashboard/live/assets/aircraft/shahed136.glb) |
| [Bayraktar AKINCI](https://kestrel-autonomy.com/live/?hangar=akinci) | [Bayraktar-Akinci.blend](../design/Bayraktar-Akinci.blend) | [akinci.glb](../dashboard/live/assets/aircraft/akinci.glb) |
| [TAI Aksungur](https://kestrel-autonomy.com/live/?hangar=aksungur) | [TAI-Aksungur.blend](../design/TAI-Aksungur.blend) | [aksungur.glb](../dashboard/live/assets/aircraft/aksungur.glb) |
| [DJI Mavic 3](https://kestrel-autonomy.com/live/?hangar=mavic3) | [DJI-Mavic-3.blend](../design/DJI-Mavic-3.blend) | [mavic3.glb](../dashboard/live/assets/aircraft/mavic3.glb) |
| [Autel EVO Max](https://kestrel-autonomy.com/live/?hangar=evomax) | [Autel-EVO-Max.blend](../design/Autel-EVO-Max.blend) | [evomax.glb](../dashboard/live/assets/aircraft/evomax.glb) |
| [ZALA Lancet](https://kestrel-autonomy.com/live/?hangar=lancet) | [ZALA-Lancet.blend](../design/ZALA-Lancet.blend) | [lancet.glb](../dashboard/live/assets/aircraft/lancet.glb) |
| [AeroVironment Switchblade 600](https://kestrel-autonomy.com/live/?hangar=switchblade600) | [Switchblade-600.blend](../design/Switchblade-600.blend) | [switchblade600.glb](../dashboard/live/assets/aircraft/switchblade600.glb) |
| [Helsing HX-2](https://kestrel-autonomy.com/live/?hangar=hx2) | [Helsing-HX-2.blend](../design/Helsing-HX-2.blend) | [hx2.glb](../dashboard/live/assets/aircraft/hx2.glb) |
| [WB Electronics Warmate](https://kestrel-autonomy.com/live/?hangar=warmate) | [Warmate.blend](../design/Warmate.blend) | [warmate.glb](../dashboard/live/assets/aircraft/warmate.glb) |
| [Hornet](https://kestrel-autonomy.com/live/?hangar=hornet) | [Hornet.blend](../design/Hornet.blend) | [hornet.glb](../dashboard/live/assets/aircraft/hornet.glb) |
| [IAI Harop](https://kestrel-autonomy.com/live/?hangar=harop) | [IAI-Harop.blend](../design/IAI-Harop.blend) | [harop.glb](../dashboard/live/assets/aircraft/harop.glb) |
| [Fire Point FP-1](https://kestrel-autonomy.com/live/?hangar=fp1) | [FP-1.blend](../design/FP-1.blend) | [fp1.glb](../dashboard/live/assets/aircraft/fp1.glb) |
| [Antonov AN-196 Liutyi](https://kestrel-autonomy.com/live/?hangar=liutyi) | [Liutyi.blend](../design/Liutyi.blend) | [liutyi.glb](../dashboard/live/assets/aircraft/liutyi.glb) |
| [Gerbera](https://kestrel-autonomy.com/live/?hangar=gerbera) | [Gerbera.blend](../design/Gerbera.blend) | [gerbera.glb](../dashboard/live/assets/aircraft/gerbera.glb) |
| [Molniya](https://kestrel-autonomy.com/live/?hangar=molniya) | [Molniya.blend](../design/Molniya.blend) | [molniya.glb](../dashboard/live/assets/aircraft/molniya.glb) |
| [RAM II](https://kestrel-autonomy.com/live/?hangar=ram2x) | [RAM-2X.blend](../design/RAM-2X.blend) | [ram2x.glb](../dashboard/live/assets/aircraft/ram2x.glb) |
| [FPV quadcopter](https://kestrel-autonomy.com/live/?hangar=fpv) | [FPV-Quad.blend](../design/FPV-Quad.blend) | [fpv.glb](../dashboard/live/assets/aircraft/fpv.glb) |
| [Boeing MQ-28 Ghost Bat](https://kestrel-autonomy.com/live/?hangar=mq28) | [MQ-28-Ghost-Bat.blend](../design/MQ-28-Ghost-Bat.blend) | [mq28.glb](../dashboard/live/assets/aircraft/mq28.glb) |
| [SkyFall Vampire](https://kestrel-autonomy.com/live/?hangar=vampire) | [Vampire.blend](../design/Vampire.blend) | [vampire.glb](../dashboard/live/assets/aircraft/vampire.glb) |
| [STC Orlan-10](https://kestrel-autonomy.com/live/?hangar=orlan10) | [Orlan-10.blend](../design/Orlan-10.blend) | [orlan10.glb](../dashboard/live/assets/aircraft/orlan10.glb) |
| [DeViRo Leleka-100](https://kestrel-autonomy.com/live/?hangar=leleka) | [Leleka-100.blend](../design/Leleka-100.blend) | [leleka.glb](../dashboard/live/assets/aircraft/leleka.glb) |
| [Ukrspecsystems Shark](https://kestrel-autonomy.com/live/?hangar=shark) | [Shark.blend](../design/Shark.blend) | [shark.glb](../dashboard/live/assets/aircraft/shark.glb) |
| [Bayraktar TB2](https://kestrel-autonomy.com/live/?hangar=tb2) | [Bayraktar-TB2.blend](../design/Bayraktar-TB2.blend) | [tb2.glb](../dashboard/live/assets/aircraft/tb2.glb) |
| [Qods Mohajer-6](https://kestrel-autonomy.com/live/?hangar=mohajer6) | [Mohajer-6.blend](../design/Mohajer-6.blend) | [mohajer6.glb](../dashboard/live/assets/aircraft/mohajer6.glb) |
| [CH-95](https://kestrel-autonomy.com/live/?hangar=ch95) | [CH-95.blend](../design/CH-95.blend) | [ch95.glb](../dashboard/live/assets/aircraft/ch95.glb) |
| [AVIC Wing Loong II](https://kestrel-autonomy.com/live/?hangar=wingloong2) | [Wing-Loong-II.blend](../design/Wing-Loong-II.blend) | [wingloong2.glb](../dashboard/live/assets/aircraft/wingloong2.glb) |
| [Elbit Hermes 900](https://kestrel-autonomy.com/live/?hangar=hermes900) | [Hermes-900.blend](../design/Hermes-900.blend) | [hermes900.glb](../dashboard/live/assets/aircraft/hermes900.glb) |

For more on the civilian camera drones, see [DJI’s Mavic 3 introduction](https://www.dji.com/newsroom/news/dji-mavic-3-release) and [Autel Robotics’ EVO Max 4T overview](https://www.autelrobotics.com/productdetail/evo-max-4t/). The gallery also draws on [Dassault’s flight history](https://www.dassault-aviation.com/en/group/news/ten-years-of-neuron-flights/), [Baykar’s account of earthquake relief](https://www.baykartech.com/en/press/bayraktar-uavs-provide-uninterrupted-support-for-earthquake-relief-in-turkiye/) and [Anadolu’s account of wildfire monitoring in Türkiye](https://www.aa.com.tr/en/turkiye/turkiyes-unmanned-aerial-vehicles-active-in-dousing-over-2-000-wildfires-in-2023/3248417).

#### Regenerate the artwork

The [Fury](../tools/fine_fury.py), [Omen](../tools/fine_omen.py), [Roadrunner](../tools/fine_roadrunner.py), [Anvil](../tools/fine_anvil.py), [Altius-600](../tools/fine_altius.py), [detailed MQ-9 Reaper](../tools/fine_reaper.py), [detailed X-BAT and V-BAT](../tools/fine_models.py), [detailed jets](../tools/fine_jets.py), [cockpits of the fighters](../tools/fine_cockpits.py), [detailed Predator, Fire Scouts, Ghost-X and LUCAS](../tools/fine_us.py), [detailed Ukrainian drones](../tools/fine_ukraine.py), [detailed Russian drones](../tools/fine_russia.py), [detailed Turkish drones](../tools/fine_turkey.py), [detailed Iranian and Chinese drones](../tools/fine_asia.py), [detailed Hermes 900, Shadow and Ghost Bat](../tools/fine_allied.py), [detailed Mavic 3, EVO Max and Bolt](../tools/fine_cameras.py), [detailed Shahed drones and Gerbera](../tools/fine_deltas.py) and [detailed Switchblade 600, HX-2, Warmate, Hornet and Harop](../tools/fine_loiter.py) share a [studio setup](../tools/aircraft_studio.py). The generator writes the 47 standalone scenes, the combined fleet and the web models. KestrelBeam's crewed jets, the [F-16C](../tools/fine_f16.py), [F-35A](../tools/fine_f35.py), [F-15C, E and EX](../tools/fine_f15.py) and [F/A-18C and E](../tools/fine_hornets.py), share a [fighter toolkit](../tools/fighter_kit.py). They They are built only by name, with `-- --only f16`, `f35`, `f15c`, `f15e`, `f15ex`, `fa18c` or `fa18e`. Aircraft with wheels, skids or detachable legs hold two versions in one file: parts named `Gear_` belong to the version on the ground, and parts named `Stowed_`, the shut bay doors, to the version in the air. The live 3D view shows the second above 8 m. In a Blender scene they are the "gear down" and "gear up" collections. Back up any hand edits first. Run this command from the repository root with Blender 5.2.

```sh
blender --background --factory-startup --python-exit-code 1 --python tools/aircraft_models.py
```

Append `-- --only vbat` to regenerate just the V-BAT scene and its GLB. Substitute any model ID from the GLB filenames above. The original `-- --xbat-only` option still works. Append `-- --exhibits` to regenerate the 32 gallery scenes and their GLBs. Each rebuild also redraws that aircraft's small picture for the hangar's gallery; append `-- --thumbs` to redraw all 42 from the existing scenes, for example after a hand edit. Append `-- --assemble` to rebuild the combined fleet from existing Blender scenes, including edits to each aircraft collection.

The offline hangar includes the [flag-icons](https://github.com/lipis/flag-icons) SVGs for the United States, France, Iran, Türkiye and China under their [MIT license](../dashboard/live/assets/vendor/flag-icons-LICENSE.txt). The flags of Russia, Ukraine, Germany, Poland, Israel and Australia are simplified drawings made for Kestrel.

## Review a recording

| View | What to inspect |
| --- | --- |
| Command | Aircraft list, last valid reports, alerts, decisions and coverage on the map |
| Survey | Survey imagery, relief, flight paths and elevation profile |
| Flight review | Maneuver measurements, flagged values and time-linked notes alongside the 3D scene |
| Cockpit | Selected aircraft's synthetic feed and instruments |
| Split cameras | Two perspectives at the same simulation time |

**Debrief** holds the results and, below **View report**, the flight recorder. Its buttons and the timeline move the instruments, map, alerts and cameras together. The recorder samples at half-second intervals. Historical frames keep their original reports. Return to the latest frame before making instructor changes. Export the recording as JSON for analysis, telemetry as CSV or the scenario as a configuration file. To reopen an exercise in the station, use its plan or shared link.

The 3D view combines mapped terrain with illustrative objects, effects and models. The thermal-style view is a visual filter. These images cannot validate a real camera, detector, fire model or weather forecast.

**Menu** or **Ctrl+K** opens the command palette. **Save site offline** caches the selected site's map, models and simulator on HTTPS or localhost; the [Windows app](APP.md) has all of them already. Keep the shared link to reopen the same plan offline. Online street tiles and external links still need a connection. Browser storage limits and clearing site data affect saved plans, results and offline files.

## Compare two runs

**Studio** starts fresh runs of the active plan in the background, on up to eight processor cores at once. Choose one difference, keep **1 pair** for a quick check, then run the comparison. The baseline and variant use matching seeds. Studio excludes instructor actions from the interactive session.

- Compare completion, recovery, duration, horizontal error, energy and outcomes by seed. For a maritime exercise, inspect the on-deck recovery count.
- Scrub the first pair's synchronized traces. The first reported difference is a sampled change in activity or availability, or more than one metre of horizontal separation between estimates. Its timestamp depends on the sampling interval.
- Compare the same plan against a previous baseline stored in this browser. Save the results JSON for a durable record. Batches can reach 1,000 pairs and can take considerable time.
- The performance display measures the time the browser spends advancing the simulation each frame. It cannot measure whole-machine CPU utilization.

## Extend the simulator

The [C++ skill interface](../include/kestrel/autonomy_api.hpp) exposes `kestrel::api::registerSkill` and `kVersion`. See [built-in examples](../src/mission/skills.cpp). A factory creates a new skill for each instance. While active, the simulator calls it at 10 Hz with time, position and velocity estimates in local north/east/down coordinates, horizontal uncertainty, energy percentage and mission altitude.

A C++ skill can also be a shared library, so Kestrel itself is not rebuilt. [`examples/figure_eight.cpp`](../examples/figure_eight.cpp) is a complete one in 70 lines: include the header, write the skill, and list it with `KESTREL_PLUGIN`.

```sh
c++ -std=c++17 -O2 -shared -fPIC -I include -I /usr/include/eigen3 examples/figure_eight.cpp -o figure_eight.so
./build/kestrel_sim scenarios/nominal.cfg --plugin ./figure_eight.so --set skill=figure_eight --set "skill_args=250 0 60 1"
```

Use the compiler and settings Kestrel was built with. A plug-in for another interface version or C++ library is refused with the reason. Only the command line can load one: a scenario file never does.

Build with `-DKESTREL_PYTHON=ON` and the Python dependencies in [requirements.txt](../requirements.txt). Run from the repository root with `PYTHONPATH=tools`. This Python example holds for three simulation seconds, then finishes.

```python
from kestrel_tools.contingency import kestrel_py

sdk = kestrel_py()

def sample(args):
    start = None

    def tick(view):
        nonlocal start
        if start is None:
            start = view["t"]
        active = view["t"] - start < args[0]
        return {"kind": "hold" if active else "done", "status": "sampling"}

    return tick

assert sdk.register_skill("sample", sample, sdk.API_VERSION)
flight = sdk.Flight("name=demo\nskill=sample\nskill_args=3\n", 1)
flight.advance(300)
print(flight.result()["outcome"])
```

API version 1 accepts `hold`, `done` or `goto` with a finite local target. Duplicate names and incompatible versions are rejected. Only run trusted local code. The browser station does not load native or Python plug-ins from shared links.

## Interpret the recorded-data evaluation

In Studio, open **Real-world validation → Open flight benchmarks** to compare sensor-only drift with simulated drift. Select a tunnel recording to play or scrub individual windows. **Largest drift** jumps to the worst five-second endpoint. The [benchmark guide](RECORDINGS.md) covers data sources, holdouts and excluded intervals.

### Earlier EuRoC tests with aiding

[Published scores](results/validation.json) cover four EuRoC sequences from two rooms. Ten seeds per condition produce 260 replays. The recorded IMU and reference trajectory come from each log. Position and velocity aids are synthetic except where the velocity source is marked as stereo. The two stereo conditions use the reference sequence only.

| Sequence | Aided horizontal RMSE | Denied horizontal RMSE | Denied NEES inside bounds |
| --- | ---: | ---: | ---: |
| V1_01_easy | 0.048 m | 0.409 m | 32.3% |
| V1_02_medium | 0.032 m | 0.124 m | 87.5% |
| V1_03_difficult | 0.030 m | 0.128 m | 94.7% |
| V2_02_medium | 0.032 m | 0.326 m | 17.7% |

These rows use synthetic velocity and the same 8× IMU noise setting. The denied runs lose horizontal position aiding at 15 seconds. The low fractions of normalized estimation error squared (NEES) inside the statistical bounds on V1_01 and V2_02 show that uncertainty calibration varies sharply across recordings. This evaluation covers estimator replay only.

With the native replay program built and `PYTHONPATH=tools`, run `python -m kestrel_tools.validation --fetch` to fetch the logs and score them. Stereo evaluation also requires the precomputed `vo_stereo.csv` file in the reference log directory. The output records hashes of the inputs used and machine-dependent timings.
