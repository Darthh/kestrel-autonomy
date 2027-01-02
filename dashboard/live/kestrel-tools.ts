// What Kestrel, the assistant in the simulators, can do in each of them. The Worker shows this to Claude (worker/kestrel.ts), and each
// page carries it out (kestrel.ts and the pages' own handlers). A tool that is not listed for a simulator does not exist there.

/** The most characters of a question. */
export const LONGEST = 500;
/** The most answers of Claude to one question, each of which may ask for tools. */
export const STEPS = 8;

const number = (description: string) => ({ type: "number", description }) as const,
  text = (description: string) => ({ type: "string", description }) as const,
  flag = (description: string) => ({ type: "boolean", description }) as const,
  one = (description: string, ...choices: string[]) => ({ type: "string", enum: choices, description }) as const;
/** What find_places knows by kind. All but the first four are in assets/places.json. */
export const KINDS = [
  "airfield", "beach", "town", "landmark", "stadium", "golf course", "marina", "water park", "park", "nature reserve", "zoo", "aquarium", "theme park", "museum", "viewpoint", "campground", "hotel",
  "lighthouse", "pier", "bridge", "hospital", "university", "ferry terminal", "helipad", "lake", "bay", "mall", "fort", "ruins", "shipwreck", "island", "dam",
];
const at = { lat: number("Latitude in degrees, north positive"), lon: number("Longitude in degrees, east positive") };

const tool = (description: string, properties: Record<string, object> = {}, required: string[] = []) => ({ description, input_schema: { type: "object" as const, properties, required, additionalProperties: false } });

export const TOOLS = {
  measure: tool(
    "Measure the great-circle distance and bearing from the aircraft (or from another point) to a point anywhere on Earth, with the flight time and the share of the battery or fuel that this takes. Use it for every distance: do not work distances out yourself. For a city or airport off the map, give its coordinates from your own knowledge.",
    { ...at, from_lat: number("Start here instead of at the aircraft"), from_lon: number("Start here instead of at the aircraft") },
    ["lat", "lon"],
  ),
  find_places: tool(
    "Find places on this simulator's map by name or by kind, the nearest first, with their coordinates, distance and bearing. For 'find a place with a ...' or 'somewhere with a ...', use the kind. If nothing fits, it lists well-known places near there to recognize the right one in.",
    { search: text("Part of a name. Leave it out for any name"), kind: one("Leave it out for all kinds", ...KINDS), near_lat: number("Search near here instead of near the aircraft"), near_lon: number("Search near here instead of near the aircraft") },
  ),
  find_buildings: tool(
    "Search the 3D map for buildings by their number of floors, the nearest first. Floors are worked out from measured heights at 3.2 m each, so they can be off by one. The map does not say what a building is used for, only its height and footprint: a detached house covers less than about 400 square metres.",
    {
      min_floors: number("Fewest floors"), max_floors: number("Most floors"),
      largest_m2: number("Largest footprint in square metres, to leave out blocks and halls"),
      beach_within_m: number("Only buildings within this many metres of a mapped beach. 300 suits 'near a beach'"),
      water_within_m: number("Only buildings within this many metres of any water: the sea, a bay, a harbor or a lake. 200 suits 'by the water' or 'on the bay'"),
      near_lat: number("Search near here instead of near the aircraft"), near_lon: number("Search near here instead of near the aircraft"),
    },
  ),
  start_flight: tool("Put an aircraft in the air over the place the map shows. Needed before any other flying when none is up, and to change the aircraft.", { aircraft: text("Name of the aircraft, such as Mavic 3, MQ-9 Reaper or F-16. A small drone that can hover is best for looking at buildings") }, ["aircraft"]),
  fly_to: tool(
    "Turn the autopilot on and fly to a point on the map. It keeps clear of buildings and hills. What can hover stops there, facing a building at the point; an aircraft with wings circles it. Returns at once with the distance and time, while the flight goes on. The pilot takes over by touching the controls.",
    { ...at, name: text("What is there, in a few words, to show the pilot"), height_m: number("Metres above the ground to fly at. Leave it out for the usual height") },
    ["lat", "lon", "name"],
  ),
  cruise_around: tool(
    "Take the controls and fly round the sights by itself, one after another, until told otherwise. For 'cruise around', 'take control', 'you fly', 'show me around'. Returns the sights on the way.",
    { kind: one("Only sights of this kind, such as beach to follow the coast. Leave it out for the best known ones", ...KINDS), near_lat: number("Round here instead of round the aircraft"), near_lon: number("Round here instead of round the aircraft") },
  ),
  land: tool(
    "Land with the autopilot, on open ground beside whatever stands at the place. With keep_percent it goes on with the present flight, or lets the pilot fly on, and turns for the nearest airfield just in time to stand there with that much battery or fuel left.",
    { where: one("Where to land", "nearest_airfield", "here", "home", "point"), lat: number("For point"), lon: number("For point"), name: text("For point: what is there"), on_roof: flag("Land on top of the building there. Only when the pilot asks for the roof"), keep_percent: number("Only with nearest_airfield: the percentage of battery or fuel to have left after landing") },
    ["where"],
  ),
  adjust_flight: tool("Change how the aircraft flies, now and on the rest of the way. Give only what should change.", {
    height_m: number("Metres above the ground to keep"), heading_deg: number("Leave the present destination and hold this compass heading"),
    speed_percent: number("20 to 100: the share of its usual full speed to use"), time_speed: number("How many times faster than life the simulation runs, if this simulator can"),
  }),
  stop: tool("Stop the autopilot's task. hold: stay about here, hovering or circling. release: give the controls back to the pilot.", { then: one("What to do instead", "hold", "release") }, ["then"]),
  navigation_aid: tool("Switch one of the drone's navigation aids on or off, jam its altimeter, or switch the check that catches the jamming.", { aid: one("Which", "gps", "vo", "flow", "terrain", "map", "spoof", "check"), on: flag("On or off") }, ["aid", "on"]),
  resume_route: tool("Let the drone fly its planned route by itself, which ends with a landing at Tuna Harbor. Also for 'take over' and 'cruise around'."),
  sea_search: tool("Start or stop the autopilot's search pattern over the sea. Also for 'take over' and 'cruise around'.", { on: flag("On or off") }, ["on"]),
  circle_contact: tool("Circle a contact on the radar and point the camera at it.", { id: text("The contact's id, as in the flight state") }, ["id"]),
  plan_mission: tool("Read an order in plain English into a drone survey plan: search, monitor, inspect, map terrain; the area; the number of drones; the altitude; minutes; coverage and battery to keep. Shows the plan on the map without flying it, and returns what was read and what was not.", { order: text("The order in one sentence, such as: search the northern half with 3 drones at 60 m within 20 minutes and keep 25% battery") }, ["order"]),
  fly_mission: tool("Launch the plan that is shown on the map."),
  playback: tool("Control the running mission.", { play: flag("Play or pause"), speed: one("Speed of time", "1", "2", "5", "10", "30", "60"), recall_drone: number("Send this drone home now, by its number from 1") }),
} as const;
export type ToolName = keyof typeof TOOLS;

const FLY = ["measure", "find_places", "start_flight", "fly_to", "cruise_around", "land", "adjust_flight", "stop"] as const;
/** Each simulator: what Claude should know of it, and its tools. */
export const SIMS = {
  kestrelbeam: {
    about: "KestrelBeam: free flight in some 50 drones and fighter jets over a 3D map of San Diego County, built from survey data. Races and other pilots share the map. The pilot may be looking at the map with no aircraft up.",
    tools: [...FLY, "find_buildings"],
  },
  florida: {
    about: "Florida Sim: free flight in some 50 drones and fighter jets over a 3D map from Miami and Homestead, Florida, over the Keys, the Dry Tortugas and the strait to Mariel, Havana and Varadero, Cuba. Batteries and tanks never run down here, and time can run 1, 5, 10, 20 or 50 times faster. Some jets carry bombs, which only the pilot drops.",
    tools: [...FLY, "find_buildings"],
  },
  hormuz: {
    about: "Hormuz Sim: free flight in some 50 drones and fighter jets over a 3D map of 304 by 304 km round the Strait of Hormuz, from Bandar Abbas, Iran, over Qeshm and Hormuz Island, the shipping lanes and Oman's Musandam fjords to Ras Al Khaimah, Fujairah, Sharjah and a detailed Dubai. Aircraft with wings start over Dubai International Airport. Oil tankers sail through the strait. In this game the pilot can sink them with missiles (F, once locked on), bombs (B) or by crashing into them, and each one raises the price of oil by $2; you can fly there, but firing is the pilot's own task. Batteries and tanks never run down here, and time can run 1, 5, 10, 20 or 50 times faster.",
    tools: [...FLY, "find_buildings"],
  },
  ukraine: {
    about: "Ukraine Sim: eight drones over a real 40 by 40 km map round Kramatorsk in Donetsk Oblast. All of them can hover here. The V-BAT's mission is to find a launcher; finding and marking it is the pilot's own task, so do not do it or give away where it is. Time can run faster.",
    tools: ["measure", "find_places", "fly_to", "cruise_around", "land", "adjust_flight", "stop"],
  },
  nav: {
    about: "KestrelNav: a small quadcopter crosses San Diego Bay without GPS by its cameras, radar and maps. The pilot sets its route on the map before takeoff. It flies that route by itself and lands at the end of it. It can be sent elsewhere and back. The state shows where it thinks it is and how far off that is.",
    tools: ["measure", "find_places", "fly_to", "resume_route", "navigation_aid", "adjust_flight"],
  },
  vbat: {
    about: "V-BAT Sim: a night patrol of a V-BAT from the Coast Guard cutter Stone in the eastern Pacific, north of the Galápagos, looking for smuggling boats. Telling what a contact is and alerting the cutter is the pilot's own task. Contacts are in the state.",
    tools: ["measure", "start_flight", "fly_to", "land", "sea_search", "circle_contact", "adjust_flight"],
  },
  station: {
    about: "Kestrel Command: a ground station where a team of drones flies planned survey missions over real field maps. Drones are KST-01, KST-02 and so on. The other simulators are tabs along the top, each with its own Kestrel: Ukraine Sim, V-BAT Sim, KestrelBeam, Florida Sim, Hormuz Sim and KestrelNav.",
    tools: ["measure", "plan_mission", "fly_mission", "playback"],
  },
} satisfies Record<string, { about: string; tools: readonly ToolName[] }>;
export type SimName = keyof typeof SIMS;
/** The tools that a simulator's page must carry out. kestrel.ts measures for all of them. */
export type Handlers<N extends SimName> = Record<Exclude<(typeof SIMS)[N]["tools"][number], "measure">, (input: Record<string, any>) => unknown>;
