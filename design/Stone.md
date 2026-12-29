# V-BAT Sim vessel models

The [Coast Guard national security cutter profile](https://www.dcms.uscg.mil/Our-Organization/Assistant-Commandant-for-Acquisitions-CG-9/Programs/Surface-Programs/National-Security-Cutter/) lists USCGC Stone as WMSL 758. The model uses the class length of 418 ft and beam of 54 ft. Safety nets extend beyond the hull. The [cutter boat fact sheet](https://www.dcms.uscg.mil/Portals/10/CG-9/Acquisition%20PDFs/Factsheets/CutterBoats_0822.pdf) gives 35 ft for LRI-II and 26 ft for OTH-IV, with twin and single waterjets respectively. The V-BAT is scaled uniformly to the [manufacturer’s 2.9 m height](https://shield.ai/wp-content/uploads/2026/12/V-BAT-Specifications-Sheet.pdf), giving 3.79 m across the wings.

The landing mark is 40 m aft of midships at 7.4 m above the water, matching the simulation. The two boats occupy separate berths while aboard. Small boat beams, mast heights, hull sections, individual fittings and equipment positions are visual estimates. Boat registry numbers are examples from reference photos. Heat values and water effects are illustrative. The simulation retains its existing flight dynamics and collision volumes.

## Photographic references

- [Stone on acceptance trials](https://www.marinelink.com/news/uscg-national-security-cutter-stone-482152) shows the hull flare, service markings, mast profile, open waist, and the spread of the wash in a turn.
- [USCG footage from above Stone](https://www.dvidshub.net/video/783088/b-roll-uscgc-stone-wmsl-758-underway-honoring-elmer-stone) shows the landing circle, grid, tie-downs and arrangement of the stern gantry.
- [Stern view of sister ship Stratton](https://news.usni.org/wp-content/uploads/2016/04/hires_111031-D-0193C-002a.jpg) and [James on trials](https://www.hii.com/news/photo-release-ingalls-shipbuilding-awarded-499-8-million-construction-contract-for-eighth-nsc) show the shutter panels, deck nets, bridge wings, rails and foredeck.
- [MetalCraft’s interceptor](https://www.metalcraftmarine.com/html/long-range-interceptor-35.html) and [Stratton’s small boat from the side](https://www.dvidshub.net/image/5625308/coast-guard-cutter-stratton-crew-conducts-small-boat-training) and [from above](https://www.dvidshub.net/image/7012489/uscgc-stratton-conduct-oth-boat-training) show the collars, strakes, window rake, aft canopy, console and seats.

## Rebuilding

Run `blender -b -P tools/build_cutters.py` from the repository root with Blender 5.2. This regenerates the three editable scenes here and the metre-scale GLBs in `dashboard/live/assets/ships/nsc_758.glb` and `dashboard/live/assets/patrol`. It overwrites manual edits to those six files. The Blender models use +X forward, +Y port, +Z up and the waterline at Z = 0. The exporter converts to +X forward, +Y up, +Z starboard.

The escorts Bertholf and Waesche retain their individual models from `tools/nsc_models.py`. The renderer batches static parts, hides meshes prefixed `Crew_` while stowed, and reads the `patrolHeat` material property separately from visible colour. The shader in `dashboard/live/shaders/vbat.glsl` uses recent stern positions, speed and beam for each Coast Guard vessel. The editable Blender scenes contain the vessel geometry. The animated ocean runs in WebGL.

Run `npm run build` and `npm test` to check the dashboard and assets.
