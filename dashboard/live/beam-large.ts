// The large maps of KestrelBeam, which are simulators of their own by name: Florida Sim and Hormuz Sim. Time can run faster there, and no
// battery or tank runs empty. tools/build_florida.py and tools/build_hormuz.py make their maps.

export interface Large {
  name: string;
  /** What the page is called, from where to where the map goes, and its tab in the station. */
  title: string;
  reach: string;
  tab: string;
  /** What to ask the assistant first. */
  ideas: string[];
  /** Jets carry bombs there. */
  bombs?: boolean;
  /** Oil tankers sail there, all aircraft carry bombs, and the larger ones missiles that lock on to them. */
  tankers?: boolean;
  /** Where every aircraft with wings takes the air, as latitude and longitude, and its heading in degrees. Others start where the camera looks. */
  spawn?: { at: [number, number]; heading: number };
}
export const LARGE: Record<string, Large> = {
  florida: {
    name: "Florida Sim", title: "Florida Sim | Fly from Homestead, Florida, to Havana, Cuba", reach: "Miami to Havana", tab: "florida-sim", bombs: true,
    ideas: ["Take control and cruise around", "Find a place with a lighthouse", "How far is Havana from here?"],
  },
  hormuz: {
    name: "Hormuz Sim", title: "Hormuz Sim | Fly from Dubai over the Strait of Hormuz to Bandar Abbas", reach: "Bandar Abbas to Dubai", tab: "hormuz-sim", bombs: true, tankers: true,
    ideas: ["Take control and cruise around", "Fly past Burj Khalifa", "How far is Bandar Abbas from here?"],
    spawn: { at: [25.2359, 55.3949], heading: 301.5 }, // runway 30L of Dubai International
  },
};
