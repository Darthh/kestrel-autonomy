// The names over a KestrelBeam area: its towns and landmarks, and the companies of feargreedflow.com/company-world-map that have their
// headquarters there.
import type { Vec3 } from "./beam-model.ts";
import type { Shot } from "./beam-scene.ts";

export interface Landmark {
  name: string;
  /** Latitude and longitude. */
  at: [number, number];
  /** How far off to look at it from, in metres. */
  away?: number;
}
export interface Company extends Landmark {
  /** Its stock symbol, unless it is private. */
  symbol?: string;
  /** Its logo in assets/companies. */
  logo: string;
}
/** Cities, whose names show from far off, and then the neighborhoods and smaller towns. */
export const CITIES: Landmark[] = [
  { name: "Downtown San Diego", at: [32.7157, -117.161] }, { name: "La Jolla", at: [32.8402, -117.2741] }, { name: "Chula Vista", at: [32.6401, -117.0842] },
  { name: "Coronado", at: [32.6915, -117.1767] }, { name: "National City", at: [32.6781, -117.0992] }, { name: "La Mesa", at: [32.7678, -117.0231] },
  { name: "Santee", at: [32.8384, -116.9739] }, { name: "Poway", at: [32.9628, -117.0359] }, { name: "Del Mar", at: [32.9595, -117.2653] },
  { name: "Mira Mesa", at: [32.9156, -117.1439] }, { name: "Otay Ranch", at: [32.6214, -116.9709] }, { name: "Oceanside", at: [33.1959, -117.3795] },
  { name: "Carlsbad", at: [33.1605, -117.3480] }, { name: "Encinitas", at: [33.0432, -117.285] }, { name: "Vista", at: [33.2021, -117.2425] },
  { name: "San Marcos", at: [33.1353, -117.1743] }, { name: "Escondido", at: [33.1217, -117.0815] }, { name: "Solana Beach", at: [32.9919, -117.2678] },
  { name: "Rancho Bernardo", at: [33.0228, -117.0744] }, { name: "Valley Center", at: [33.2184, -117.0342] },
  // Florida Sim, from Miami to Havana.
  { name: "Miami", at: [25.7742, -80.1936] }, { name: "Coral Gables", at: [25.7331, -80.2585] }, { name: "Kendall", at: [25.6793, -80.3173] },
  { name: "Homestead", at: [25.4687, -80.4776] }, { name: "Key Largo", at: [25.0995, -80.4333] }, { name: "Islamorada", at: [24.9168, -80.6339] },
  { name: "Marathon", at: [24.7199, -81.0755] }, { name: "Big Pine Key", at: [24.6719, -81.3540] }, { name: "Key West", at: [24.5579, -81.7900] },
  { name: "Havana", at: [23.1330, -82.3660] }, { name: "Matanzas", at: [23.0480, -81.5775] }, { name: "Varadero", at: [23.1540, -81.2510] },
  { name: "Cárdenas", at: [23.0385, -81.2035] }, { name: "Santa Cruz del Norte", at: [23.1553, -81.9240] },
  { name: "Mariel", at: [22.9891, -82.7544] }, { name: "Artemisa", at: [22.8128, -82.7631] }, { name: "San Antonio de los Baños", at: [22.8889, -82.5045] },
  { name: "Güines", at: [22.8371, -82.0285] }, { name: "Jovellanos", at: [22.8052, -81.1968] },
  // Hormuz Sim, from Bandar Abbas to Dubai.
  { name: "Dubai", at: [25.23000, 55.29000] }, { name: "Sharjah", at: [25.34630, 55.42090] }, { name: "Ajman", at: [25.40520, 55.51360] },
  { name: "Umm Al Quwain", at: [25.56470, 55.55520] }, { name: "Ras Al Khaimah", at: [25.78950, 55.94320] }, { name: "Fujairah", at: [25.12880, 56.32650] },
  { name: "Khor Fakkan", at: [25.33930, 56.35600] }, { name: "Dibba", at: [25.61900, 56.27200] }, { name: "Khasab", at: [26.17990, 56.24770] },
  { name: "Hatta", at: [24.80000, 56.12600] }, { name: "Shinas", at: [24.74300, 56.46600] }, { name: "Bandar Abbas", at: [27.18320, 56.26660] },
  { name: "Qeshm", at: [26.94920, 56.26910] }, { name: "Minab", at: [27.13100, 57.08000] }, { name: "Bandar Lengeh", at: [26.55790, 54.88070] },
  { name: "Bandar Khamir", at: [26.95200, 55.58500] }, { name: "Sirik", at: [26.51700, 57.11100] }, { name: "Dargahan", at: [26.96500, 56.07900] },
];
export const TOWNS: Landmark[] = [
  { name: "Pacific Beach", at: [32.7978, -117.2403] }, { name: "Mission Beach", at: [32.771, -117.252] }, { name: "Ocean Beach", at: [32.748, -117.248] },
  { name: "Point Loma", at: [32.7265, -117.2445] }, { name: "Mission Hills", at: [32.753, -117.1835] }, { name: "Hillcrest", at: [32.7483, -117.161] },
  { name: "North Park", at: [32.7484, -117.1302] }, { name: "University Heights", at: [32.76, -117.145] }, { name: "Normal Heights", at: [32.7633, -117.1184] },
  { name: "Kensington", at: [32.764, -117.106] }, { name: "City Heights", at: [32.7497, -117.101] }, { name: "College Area", at: [32.77, -117.075] },
  { name: "South Park", at: [32.724, -117.1295] }, { name: "Golden Hill", at: [32.7162, -117.1361] }, { name: "East Village", at: [32.712, -117.151] },
  { name: "Barrio Logan", at: [32.6939, -117.138] }, { name: "Logan Heights", at: [32.7012, -117.1296] }, { name: "Encanto", at: [32.7113, -117.0581] },
  { name: "Mission Valley", at: [32.7705, -117.1523] }, { name: "Linda Vista", at: [32.7898, -117.1676] }, { name: "Clairemont", at: [32.8195, -117.1823] },
  { name: "Kearny Mesa", at: [32.8289, -117.1424] }, { name: "Serra Mesa", at: [32.8029, -117.1388] }, { name: "Tierrasanta", at: [32.8292, -117.1036] },
  { name: "Bird Rock", at: [32.815, -117.27] }, { name: "La Jolla Shores", at: [32.858, -117.255] }, { name: "University City", at: [32.8672, -117.2136] },
  { name: "Sorrento Valley", at: [32.8942, -117.216] }, { name: "Sorrento Mesa", at: [32.9001, -117.1895] }, { name: "Carmel Valley", at: [32.9434, -117.214] },
  { name: "Rancho Peñasquitos", at: [32.9577, -117.1285] }, { name: "Scripps Ranch", at: [32.915, -117.1025] }, { name: "Carmel Mountain Ranch", at: [32.9804, -117.0784] },
  { name: "San Carlos", at: [32.8043, -117.0375] }, { name: "Allied Gardens", at: [32.7927, -117.0804] }, { name: "Lemon Grove", at: [32.7426, -117.0314] },
  { name: "Spring Valley", at: [32.7308, -116.9714] }, { name: "Bonita", at: [32.6578, -117.03] }, { name: "Eastlake", at: [32.651, -116.9662] },
  { name: "Paradise Hills", at: [32.6784, -117.057] }, { name: "Silver Strand", at: [32.642, -117.147] }, { name: "Coronado Cays", at: [32.6252, -117.1372] },
  { name: "Rancho Santa Fe", at: [33.0203, -117.2028] }, { name: "Cardiff-by-the-Sea", at: [33.0225, -117.28] }, { name: "Leucadia", at: [33.069, -117.3036] },
  { name: "La Costa", at: [33.0818, -117.2369] }, { name: "Olivenhain", at: [33.0461, -117.2345] }, { name: "San Elijo Hills", at: [33.0984, -117.2] },
  { name: "Lake San Marcos", at: [33.1236, -117.2072] }, { name: "4S Ranch", at: [33.0199, -117.1103] }, { name: "Harmony Grove", at: [33.0991, -117.1351] },
  { name: "Hidden Meadows", at: [33.2253, -117.1125] }, { name: "Bonsall", at: [33.2887, -117.2259] }, { name: "Pala", at: [33.3653, -117.0767] },
  { name: "Pauma Valley", at: [33.3034, -116.9814] }, { name: "San Pasqual Valley", at: [33.091, -116.999] },
  { name: "Florida City", at: [25.4479, -80.4792] }, { name: "Naranja", at: [25.5180, -80.4230] }, { name: "Cutler Bay", at: [25.5808, -80.3469] }, { name: "Goulds", at: [25.5621, -80.3823] },
  { name: "Brickell", at: [25.7602, -80.1935] }, { name: "South Beach", at: [25.7800, -80.1330] }, { name: "Coconut Grove", at: [25.7276, -80.2420] }, { name: "Little Havana", at: [25.7655, -80.2190] },
  { name: "Key Biscayne", at: [25.6968, -80.1635] }, { name: "South Miami", at: [25.7076, -80.2934] }, { name: "Pinecrest", at: [25.6670, -80.3081] }, { name: "Palmetto Bay", at: [25.6218, -80.3248] },
  { name: "Sweetwater", at: [25.7634, -80.3731] }, { name: "Dry Tortugas", at: [24.6300, -82.8700] },
  { name: "Ocean Reef", at: [25.3120, -80.2830] }, { name: "Tavernier", at: [25.0119, -80.5150] }, { name: "Plantation Key", at: [24.9730, -80.5570] }, { name: "Layton", at: [24.8238, -80.8150] },
  { name: "Duck Key", at: [24.7750, -80.9130] }, { name: "Key Colony Beach", at: [24.7207, -81.0187] }, { name: "Summerland Key", at: [24.6610, -81.4460] }, { name: "Cudjoe Key", at: [24.6715, -81.4984] },
  { name: "Sugarloaf Key", at: [24.6480, -81.5700] }, { name: "Big Coppitt Key", at: [24.5960, -81.6590] }, { name: "Stock Island", at: [24.5670, -81.7370] },
  { name: "Old Havana", at: [23.1365, -82.3525] }, { name: "Centro Habana", at: [23.1385, -82.3665] }, { name: "Vedado", at: [23.1390, -82.3930] }, { name: "Miramar", at: [23.1180, -82.4250] },
  { name: "Regla", at: [23.1290, -82.3300] }, { name: "Guanabacoa", at: [23.1240, -82.3010] }, { name: "Cojímar", at: [23.1624, -82.3001] }, { name: "Alamar", at: [23.1610, -82.2760] },
  { name: "Marianao", at: [23.0820, -82.4310] }, { name: "Boyeros", at: [23.0070, -82.4030] }, { name: "Guanabo", at: [23.1720, -82.1250] },
  { name: "Guanajay", at: [22.9266, -82.6887] }, { name: "Caimito", at: [22.9516, -82.5938] }, { name: "Bejucal", at: [22.9285, -82.3884] }, { name: "Güira de Melena", at: [22.7933, -82.5073] },
  { name: "Alquízar", at: [22.8048, -82.5837] }, { name: "Quivicán", at: [22.8232, -82.3553] }, { name: "Melena del Sur", at: [22.7879, -82.1514] }, { name: "San Nicolás", at: [22.7849, -81.9171] },
  { name: "Madruga", at: [22.9099, -81.8564] }, { name: "Unión de Reyes", at: [22.7964, -81.5381] }, { name: "Perico", at: [22.7703, -81.0188] },
  { name: "Downtown Dubai", at: [25.19500, 55.27600] }, { name: "Dubai Marina", at: [25.08000, 55.14000] }, { name: "Palm Jumeirah", at: [25.11800, 55.13300] },
  { name: "Deira", at: [25.27100, 55.32000] }, { name: "Bur Dubai", at: [25.25800, 55.29600] }, { name: "Jumeirah", at: [25.20100, 55.23800] },
  { name: "Business Bay", at: [25.18500, 55.26800] }, { name: "Jebel Ali", at: [25.00000, 55.10000] }, { name: "Al Barsha", at: [25.10600, 55.20000] },
  { name: "Al Quoz", at: [25.13900, 55.24000] }, { name: "Mirdif", at: [25.21800, 55.42000] }, { name: "Dubai Silicon Oasis", at: [25.12100, 55.38000] },
  { name: "Dubai Creek Harbour", at: [25.20600, 55.34500] }, { name: "Jumeirah Village Circle", at: [25.05700, 55.20800] }, { name: "Arabian Ranches", at: [25.05400, 55.26800] },
  { name: "International City", at: [25.16400, 55.40900] }, { name: "Umm Suqeim", at: [25.15000, 55.20800] }, { name: "Dubai Islands", at: [25.29800, 55.31200] },
  { name: "The World Islands", at: [25.22300, 55.16500] }, { name: "Palm Jebel Ali", at: [25.00600, 54.98800] }, { name: "Bluewaters Island", at: [25.08000, 55.12100] },
  { name: "Dubai South", at: [24.89000, 55.16000] }, { name: "Al Khawaneej", at: [25.24400, 55.49000] }, { name: "Al Dhaid", at: [25.28800, 55.88100] },
  { name: "Masafi", at: [25.31300, 56.16400] }, { name: "Kalba", at: [25.07400, 56.35500] }, { name: "Al Madam", at: [24.96300, 55.79300] },
  { name: "Al Hamra Village", at: [25.69300, 55.78300] }, { name: "Al Jazirah Al Hamra", at: [25.70800, 55.80000] }, { name: "Ghantoot", at: [24.88800, 54.85700] },
  { name: "Bukha", at: [26.14300, 56.15300] }, { name: "Kumzar", at: [26.33800, 56.41200] }, { name: "Lima", at: [25.94300, 56.42300] },
  { name: "Hormuz", at: [27.09500, 56.45200] }, { name: "Larak", at: [26.88900, 56.38800] }, { name: "Hengam", at: [26.67400, 55.90100] },
  { name: "Suza", at: [26.78500, 56.06400] }, { name: "Laft", at: [26.90000, 55.75600] }, { name: "Abu Musa Island", at: [25.87700, 55.03300] },
  { name: "Greater Tunb", at: [26.26400, 55.30700] }, { name: "Lesser Tunb", at: [26.24100, 55.14600] }, { name: "Siri Island", at: [25.90900, 54.53900] },
  { name: "Forur Island", at: [26.28500, 54.51500] }, { name: "Kong", at: [26.59500, 54.93600] }, { name: "Tazian", at: [27.28000, 56.15000] },
  { name: "Bandzarak", at: [27.10600, 56.95400] }, { name: "Kargan", at: [26.78000, 57.08000] }, { name: "Kohestak", at: [26.80400, 57.02200] },
];
/** The best known first: where two labels would overlap, the first one stays. */
export const LANDMARKS: Landmark[] = [
  { name: "USS Midway", at: [32.71374, -117.17521] },
  { name: "Burj Khalifa", at: [25.19721, 55.27416], away: 9000 }, { name: "Burj Al Arab", at: [25.14131, 55.18535], away: 7000 }, { name: "Dubai International Airport", at: [25.25280, 55.36440], away: 6000 },
  { name: "Atlantis, The Palm", at: [25.13048, 55.11716], away: 3200 }, { name: "Museum of the Future", at: [25.21911, 55.28183], away: 1500 }, { name: "Dubai Frame", at: [25.23546, 55.30037], away: 2600 },
  { name: "Ain Dubai", at: [25.08005, 55.12379], away: 3000 }, { name: "Emirates Towers", at: [25.21760, 55.28300], away: 1700 }, { name: "The Dubai Mall", at: [25.19722, 55.27881], away: 900 },
  { name: "Dubai Fountain", at: [25.19560, 55.27530], away: 700 }, { name: "Dubai Opera", at: [25.19564, 55.27192], away: 700 }, { name: "Atlantis The Royal", at: [25.13826, 55.12779], away: 1800 },
  { name: "Jumeirah Beach Hotel", at: [25.14157, 55.19073], away: 1600 }, { name: "Cayan Tower", at: [25.08685, 55.14517], away: 1100 }, { name: "Princess Tower", at: [25.08865, 55.14677], away: 1500 },
  { name: "Address Beach Resort", at: [25.07236, 55.12689], away: 1400 }, { name: "JW Marriott Marquis", at: [25.18570, 55.25811], away: 1500 }, { name: "Gevora Hotel", at: [25.21237, 55.27714], away: 900 },
  { name: "Index Tower", at: [25.20746, 55.27772], away: 900 }, { name: "One Za'abeel", at: [25.22738, 55.29190], away: 1400 }, { name: "Dubai World Trade Centre", at: [25.22448, 55.28801], away: 900 },
  { name: "Jumeirah Mosque", at: [25.23396, 55.26553], away: 600 }, { name: "Dubai Creek Dhow Wharf", at: [25.26450, 55.30000], away: 1100 }, { name: "Queen Elizabeth 2", at: [25.26229, 55.28098], away: 1500 },
  { name: "Mall of the Emirates", at: [25.11810, 55.20060], away: 1000 }, { name: "Meydan Racecourse", at: [25.15726, 55.30138], away: 2400 }, { name: "Dragon Mart", at: [25.17375, 55.41727], away: 900 },
  { name: "Expo City Dubai", at: [24.96085, 55.15074], away: 2400 }, { name: "Al Maktoum International Airport", at: [24.89660, 55.16110], away: 5000 }, { name: "Jebel Ali Port", at: [25.01200, 55.05500], away: 6000 },
  { name: "Mohammed bin Rashid Solar Park", at: [24.75500, 55.36500], away: 6000 }, { name: "Almas Tower", at: [25.06912, 55.14111], away: 1200 }, { name: "Uptown Tower", at: [25.06069, 55.14157], away: 1100 },
  { name: "Ras Al Khor Wildlife Sanctuary", at: [25.19300, 55.33000], away: 1600 }, { name: "Al Minhad Air Base", at: [25.02690, 55.36640], away: 4000 }, { name: "Sharjah International Airport", at: [25.33050, 55.51860], away: 4000 },
  { name: "Sharjah Mosque", at: [25.24085, 55.57056], away: 1800 }, { name: "Eye of the Emirates", at: [25.32280, 55.37560], away: 800 }, { name: "Jebel Jais", at: [25.94735, 56.13998], away: 6000 },
  { name: "Ras Al Khaimah International Airport", at: [25.61350, 55.93880], away: 4000 }, { name: "Fujairah International Airport", at: [25.11030, 56.32740], away: 4000 }, { name: "Fujairah Oil Terminal", at: [25.18500, 56.35000], away: 4000 },
  { name: "Fujairah Fort", at: [25.13863, 56.33715], away: 900 }, { name: "Sheikh Zayed Mosque, Fujairah", at: [25.12612, 56.32725], away: 1000 }, { name: "Khor Fakkan Port", at: [25.35300, 56.36900], away: 2500 },
  { name: "Khasab Fort", at: [26.19819, 56.24915], away: 900 }, { name: "Khasab Airport", at: [26.17100, 56.24060], away: 2500 }, { name: "Khor ash Sham Fjord", at: [26.21300, 56.38000], away: 6000 },
  { name: "Bandar Abbas International Airport", at: [27.21830, 56.37780], away: 4000 }, { name: "Shahid Rajaee Port", at: [27.10500, 56.05900], away: 6000 }, { name: "Bandar Abbas Refinery", at: [27.17200, 56.07000], away: 3000 },
  { name: "Portuguese Castle, Hormuz", at: [27.10055, 56.45227], away: 1200 }, { name: "Hara Mangrove Forest", at: [26.87000, 55.70000], away: 6000 }, { name: "Qeshm International Airport", at: [26.75460, 55.90240], away: 4000 },
  { name: "Strait of Hormuz Shipping Lanes", at: [26.54000, 56.50000], away: 16000 },
  { name: "Al Fahidi Fort", at: [25.26307, 55.29726], away: 700 }, { name: "Dhayah Fort", at: [25.88429, 56.06053], away: 1200 }, { name: "Bukha Fort", at: [26.14214, 56.15841], away: 900 },
  { name: "Qeshm Portuguese Castle", at: [26.95997, 56.27772], away: 900 },
  { name: "Petco Park", at: [32.70735, -117.15705] },
  { name: "Coronado Bridge", at: [32.68971, -117.15334], away: 1900 },
  { name: "Hotel del Coronado", at: [32.68091, -117.17835] },
  { name: "San Diego Airport", at: [32.7334, -117.195], away: 1700 },
  { name: "Balboa Park", at: [32.7312, -117.1503], away: 700 },
  { name: "San Diego Zoo", at: [32.736, -117.1507], away: 900 },
  { name: "San Diego Convention Center", at: [32.7063, -117.1615], away: 700 },
  { name: "Naval Base San Diego", at: [32.679, -117.127], away: 1500 },
  { name: "Naval Air Station North Island", at: [32.6991, -117.2053], away: 2400 },
  { name: "Marine Corps Recruit Depot", at: [32.7402, -117.1965], away: 1200 },
  { name: "Liberty Station", at: [32.7381, -117.2143], away: 1000 },
  { name: "SeaWorld", at: [32.766, -117.2264], away: 800 },
  { name: "Old Town", at: [32.7543, -117.1969], away: 700 },
  { name: "Snapdragon Stadium", at: [32.7842, -117.12234] },
  { name: "Cabrillo National Monument", at: [32.67336, -117.23935] },
  { name: "Old Point Loma Lighthouse", at: [32.67199, -117.24101], away: 260 },
  { name: "Fort Rosecrans National Cemetery", at: [32.68575, -117.24397], away: 700 },
  { name: "Naval Amphibious Base Coronado", at: [32.6719, -117.1677], away: 1300 },
  { name: "Point Loma Submarine Base", at: [32.68886, -117.23665], away: 700 },
  { name: "San Diego Shipyards", at: [32.68907, -117.13674], away: 700 },
  { name: "Coast Guard Sector San Diego", at: [32.72671, -117.18171], away: 400 },
  { name: "Navy Marine Mammal Pens", at: [32.69765, -117.23844], away: 350 },
  { name: "Marine Corps Air Station Camp Pendleton", at: [33.30134, -117.35062], away: 800 },
  { name: "Navy Hovercraft Base", at: [33.2605, -117.43268], away: 450 },
  { name: "Del Mar Boat Basin", at: [33.21672, -117.40041], away: 600 },
  { name: "Chicano Park", at: [32.7, -117.143], away: 350 },
  { name: "Coronado Ferry Landing", at: [32.7, -117.169], away: 400 },
  { name: "Star of India", at: [32.72021, -117.17357], away: 300 },
  { name: "Seaport Village", at: [32.70903, -117.17062], away: 400 },
  { name: "Rady Shell", at: [32.70472, -117.16581], away: 400 },
  { name: "Gaslamp Quarter", at: [32.70812, -117.15981], away: 400 },
  { name: "Little Italy", at: [32.7236, -117.16838], away: 400 },
  { name: "Central Library", at: [32.70888, -117.15409], away: 400 },
  { name: "County Administration Center", at: [32.72195, -117.1721] },
  { name: "Mission San Diego de Alcalá", at: [32.78486, -117.10644], away: 300 },
  { name: "San Diego State University", at: [32.77631, -117.07175], away: 800 },
  { name: "University of San Diego", at: [32.77222, -117.19073] },
  { name: "Belmont Park", at: [32.77122, -117.25162], away: 330 },
  { name: "Ocean Beach Pier", at: [32.74922, -117.25696], away: 700 },
  { name: "Crystal Pier", at: [32.79605, -117.2581], away: 400 },
  { name: "Pechanga Arena", at: [32.75536, -117.21221] },
  { name: "Gaylord Pacific Resort", at: [32.62819, -117.10423], away: 700 },
  { name: "La Jolla Cove", at: [32.85045, -117.27298], away: 800 },
  { name: "Geisel Library", at: [32.88108, -117.23758], away: 330 },
  { name: "Scripps Pier", at: [32.86665, -117.25579], away: 600 },
  { name: "Torrey Pines Golf Course", at: [32.901, -117.247], away: 1500 },
  { name: "Torrey Pines State Reserve", at: [32.9169, -117.2487], away: 1500 },
  { name: "Mount Soledad Cross", at: [32.83981, -117.24468], away: 240 },
  { name: "Salk Institute", at: [32.88709, -117.24617], away: 280 },
  { name: "San Diego Temple", at: [32.8664, -117.2287], away: 420 },
  { name: "Birch Aquarium", at: [32.8659, -117.25063], away: 300 },
  { name: "Children's Pool", at: [32.84756, -117.27863], away: 260 },
  { name: "Marine Corps Air Station Miramar", at: [32.87408, -117.14498], away: 900 },
  { name: "Oceanside Pier", at: [33.1931, -117.38643], away: 700 },
  { name: "Oceanside Harbor", at: [33.2078, -117.395], away: 1200 },
  { name: "Mission San Luis Rey", at: [33.23229, -117.31962], away: 260 },
  { name: "Top Gun House", at: [33.1944, -117.3832], away: 200 },
  { name: "UC San Diego", at: [32.8794, -117.2359], away: 1300 },
  { name: "Aventine", at: [32.87105, -117.2267], away: 420 },
  { name: "Westfield UTC", at: [32.87105, -117.21134], away: 700 },
  { name: "Fiesta Island", at: [32.7765, -117.2145], away: 1700 },
  { name: "Sail Bay", at: [32.7853, -117.2459], away: 1300 },
  { name: "Garnet Avenue", at: [32.7979, -117.2508], away: 620 },
  { name: "Kate Sessions Park", at: [32.81111, -117.23726], away: 900 },
  { name: "Fashion Valley", at: [32.76817, -117.16703], away: 800 },
  { name: "Torrey Pines Gliderport", at: [32.88988, -117.25115], away: 600 },
  { name: "Lake Miramar", at: [32.9138, -117.099], away: 1700 },
  { name: "Montgomery-Gibbs Airport", at: [32.8157, -117.1396], away: 1500 },
  { name: "Mission Trails", at: [32.8221, -117.0627], away: 2400 },
  { name: "Cowles Mountain", at: [32.8128, -117.0319], away: 1800 },
  { name: "Lake Murray", at: [32.7862, -117.0415], away: 1700 },
  { name: "Santee Lakes", at: [32.8475, -117.0045], away: 1500 },
  { name: "Mount Helix", at: [32.767, -116.9832], away: 700 },
  { name: "Sweetwater Reservoir", at: [32.6969, -116.987], away: 2400 },
  { name: "Living Coast Discovery Center", at: [32.64007, -117.11041], away: 600 },
  { name: "Chula Vista Marina", at: [32.62606, -117.10217], away: 900 },
  { name: "Otay Ranch Town Center", at: [32.6243, -116.9673], away: 800 },
  { name: "Old Poway Park", at: [32.96971, -117.03635], away: 500 },
  { name: "Lake Poway", at: [33.0045, -117.0085], away: 1500 },
  { name: "San Onofre Nuclear Generating Station", at: [33.36891, -117.55487], away: 700 },
  { name: "San Onofre State Beach", at: [33.3476, -117.5208], away: 1400 },
  { name: "Legoland California", at: [33.12618, -117.31105], away: 900 },
  { name: "Carlsbad Flower Fields", at: [33.1236, -117.3178], away: 900 },
  { name: "McClellan–Palomar Airport", at: [33.1279, -117.2792], away: 1700 },
  { name: "Batiquitos Lagoon", at: [33.0897, -117.2881], away: 2000 },
  { name: "Moonlight Beach", at: [33.0475, -117.2977], away: 700 },
  { name: "Self-Realization Fellowship", at: [33.0347, -117.2937], away: 500 },
  { name: "San Elijo Lagoon", at: [33.0097, -117.2622], away: 2000 },
  { name: "Del Mar Fairgrounds", at: [32.9742, -117.2628], away: 1100 },
  { name: "San Diego Zoo Safari Park", at: [33.0973, -116.997], away: 1500 },
  { name: "Lake Hodges", at: [33.0634, -117.1127], away: 2400 },
  { name: "Cal State San Marcos", at: [33.1287, -117.1597], away: 900 },
  { name: "California Center for the Arts", at: [33.1222, -117.0848], away: 500 },
  { name: "Palomar Medical Center", at: [33.12199, -117.12158], away: 600 },
  { name: "Westfield North County", at: [33.0707, -117.0654], away: 800 },
  { name: "Dixon Lake", at: [33.1602, -117.0434], away: 1500 },
  { name: "Lake Calavera", at: [33.1697, -117.2862], away: 1300 },
  { name: "Gillespie Field", at: [32.8262, -116.9724], away: 900 },
  { name: "Carlsbad Premium Outlets", at: [33.1257, -117.321], away: 500 },
  { name: "Fallbrook Airpark", at: [33.3542, -117.2508], away: 600 },
  { name: "Oceanside Airport", at: [33.2179, -117.3515], away: 1300 },
  { name: "Homestead Air Reserve Base", at: [25.4895, -80.3930], away: 1500 },
  { name: "PortMiami", at: [25.7745, -80.1710], away: 1700 },
  { name: "Fort Jefferson", at: [24.6281, -82.8732], away: 420 },
  { name: "Seven Mile Bridge", at: [24.7010, -81.1650], away: 2600 },
  { name: "El Capitolio", at: [23.13525, -82.35965], away: 620 },
  { name: "Castillo del Morro", at: [23.15045, -82.35680], away: 700 },
  { name: "Casablanca Shipyard", at: [23.1431, -82.3316], away: 800 },
  { name: "Havana Container Terminal", at: [23.1250, -82.3390], away: 900 },
  { name: "Ñico López Refinery", at: [23.1385, -82.3265], away: 900 },
  { name: "Key West Lighthouse", at: [24.55063, -81.80088], away: 300 },
  { name: "Southernmost Point", at: [24.54654, -81.79747], away: 160 },
  { name: "Homestead-Miami Speedway", at: [25.45185, -80.40956], away: 1300 },
  { name: "Turkey Point Nuclear Station", at: [25.4348, -80.3313], away: 900 },
  { name: "Coral Castle", at: [25.50067, -80.44424], away: 160 },
  { name: "Boca Chita Lighthouse", at: [25.52473, -80.17607], away: 350 },
  { name: "Card Sound Bridge", at: [25.28730, -80.36855], away: 900 },
  { name: "Jewfish Creek Bridge", at: [25.18246, -80.38520], away: 1100 },
  { name: "Carysfort Reef Light", at: [25.2217, -80.2111], away: 300 },
  { name: "Alligator Reef Light", at: [24.85180, -80.61885], away: 300 },
  { name: "Pigeon Key", at: [24.7041, -81.1555], away: 700 },
  { name: "Sombrero Key Light", at: [24.62784, -81.11084], away: 300 },
  { name: "Marathon Airport", at: [24.7262, -81.0513], away: 1300 },
  { name: "Bahia Honda Rail Bridge", at: [24.65511, -81.28969], away: 900 },
  { name: "Bahia Honda State Park", at: [24.6570, -81.2750], away: 900 },
  { name: "American Shoal Light", at: [24.52513, -81.51944], away: 300 },
  { name: "Fat Albert", at: [24.6975, -81.5050], away: 700 },
  { name: "Naval Air Station Key West", at: [24.5770, -81.6950], away: 1700 },
  { name: "Key West International Airport", at: [24.5550, -81.7560], away: 1200 },
  { name: "Hemingway Home", at: [24.55120, -81.80061], away: 200 },
  { name: "Fort Zachary Taylor", at: [24.54792, -81.81002], away: 500 },
  { name: "Mallory Square", at: [24.55940, -81.80760], away: 400 },
  { name: "Custom House", at: [24.55835, -81.80694], away: 250 },
  { name: "Sand Key Light", at: [24.45554, -81.87769], away: 300 },
  { name: "Malecón", at: [23.14210, -82.37000], away: 900 },
  { name: "Cristo de La Habana", at: [23.14399, -82.34495], away: 200 },
  { name: "La Cabaña", at: [23.1470, -82.3493], away: 900 },
  { name: "Catedral de La Habana", at: [23.14135, -82.35186], away: 240 },
  { name: "Castillo de la Real Fuerza", at: [23.14110, -82.34968], away: 260 },
  { name: "Castillo de la Punta", at: [23.14619, -82.35750], away: 350 },
  { name: "Museo de la Revolución", at: [23.14159, -82.35669], away: 300 },
  { name: "Edificio Bacardí", at: [23.13889, -82.35704], away: 260 },
  { name: "Hotel Nacional de Cuba", at: [23.14350, -82.38068], away: 420 },
  { name: "Edificio FOCSA", at: [23.14293, -82.38407], away: 520 },
  { name: "Hotel Habana Libre", at: [23.13960, -82.38224], away: 480 },
  { name: "Torre K", at: [23.13842, -82.38418], away: 560 },
  { name: "Hospital Hermanos Ameijeiras", at: [23.13946, -82.37120], away: 520 },
  { name: "Hotel Habana Riviera", at: [23.13966, -82.40418], away: 420 },
  { name: "Plaza de la Revolución", at: [23.12264, -82.38653], away: 700 },
  { name: "Universidad de La Habana", at: [23.13620, -82.38209], away: 500 },
  { name: "Estadio Latinoamericano", at: [23.11839, -82.37600], away: 520 },
  { name: "Colón Cemetery", at: [23.12588, -82.39871], away: 500 },
  { name: "Russian Embassy", at: [23.11326, -82.43532], away: 420 },
  { name: "Marina Hemingway", at: [23.0900, -82.4995], away: 1300 },
  { name: "José Martí International Airport", at: [22.99720, -82.40740], away: 1500 },
  { name: "Puente de Bacunayagua", at: [23.13235, -81.68015], away: 700 },
  { name: "Castillo de San Severino", at: [23.05601, -81.55940], away: 400 },
  { name: "Mansión Xanadú", at: [23.17341, -81.21525], away: 300 },
];
/** The largest first. Places are the map's own, moved onto the right roof. */
export const COMPANIES: Company[] = [
  { name: "Qualcomm", symbol: "QCOM", logo: "qcom", at: [32.89594, -117.1957] },
  { name: "Sempra", symbol: "SRE", logo: "sre", at: [32.71034, -117.15747] },
  { name: "Illumina", symbol: "ILMN", logo: "ilmn", at: [32.86937, -117.19849] },
  { name: "Dexcom", symbol: "DXCM", logo: "dxcm", at: [32.90701, -117.186] },
  { name: "LPL Financial", symbol: "LPLA", logo: "lpla", at: [32.87598, -117.20496] },
  { name: "Shield AI", logo: "shield-ai", at: [32.7161, -117.16882] },
  { name: "Biosplice Therapeutics", logo: "biosplice", at: [32.88684, -117.18092] },
];

/** Where a point lands in a shot, as shares of the picture from its top left, and how far ahead of the camera it is. */
export function project({ eye, right, up, forward, lens }: Pick<Shot, "eye" | "right" | "up" | "forward" | "lens">, p: Vec3) {
  const [x, y, z] = [right, up, forward].map((axis) => axis.reduce((sum, a, i) => sum + a * (p[i] - eye[i]), 0));
  return { u: 0.5 + (0.5 * x * lens[0]) / z, v: 0.5 - (0.5 * y * lens[1]) / z, z };
}

type Kind = "town" | "landmark" | "company";
export class Labels {
  /** `reach` is how far off a name still shows, in metres. */
  declare marks: { place: Vec3; label: HTMLButtonElement; kind: Kind; reach: number }[];
  declare roof: (x: number, y: number) => number;
  /** `spot` turns a latitude and longitude into metres in the area, or null outside it, and `roof` gives the height there. */
  constructor(layer: HTMLElement, spot: (lat: number, lon: number) => [number, number] | null, roof: (x: number, y: number) => number, visit: (place: Vec3, away: number) => void) {
    this.roof = roof;
    const add = (sights: Landmark[], kind: Kind, reach: number, usual: number) =>
      sights.flatMap((sight) => {
        const here = spot(...sight.at);
        if (!here) return [];
        const place: Vec3 = [...here, roof(...here)];
        const label = document.createElement("button");
        label.type = "button";
        label.className = kind;
        label.append(sight.name);
        if (kind === "company") {
          const { name, symbol, logo } = sight as Company;
          label.title = symbol ? `${name} (${symbol})` : `${name}, private company`;
          const image = new Image(24, 24);
          image.src = `assets/companies/${logo}.png`;
          image.alt = "";
          label.prepend(image);
        }
        label.onclick = () => visit(place, sight.away ?? usual);
        layer.append(label);
        return [{ place, label, kind, reach }];
      });
    this.marks = [...add(CITIES, "town", 600000, 2300), ...add(LANDMARKS, "landmark", 14000, 520), ...add(COMPANIES, "company", 14000, 520), ...add(TOWNS, "town", 14000, 1700)];
  }

  /** Lift the labels onto roofs that have loaded since. */
  measure() {
    for (const { place } of this.marks) place[2] = Math.max(place[2], this.roof(place[0], place[1]));
  }

  /** Move every label to its place in this shot, and hide what is behind the camera, far off, under another label or
   *  under one of `over`, the page's own boxes on the map: [left, top, right, bottom]. */
  show(shot: Shot, width: number, height: number, over: number[][] = []) {
    const taken = [...over];
    for (const { place, label, reach } of this.marks) {
      if (label.hidden) continue;
      const { u, v, z } = project(shot, place);
      const [x, y] = [u * width, v * height];
      let hidden = z < 5 || z > reach || x < -200 || x > width + 200 || y < 0 || y > height + 80;
      if (!hidden) {
        const w = label.offsetWidth || 150,
          box = [x - w / 2, y - 80, x + w / 2, y - 44];
        hidden = box[2] < 0 || box[0] > width || box[1] > height || taken.some((b) => b[0] < box[2] && b[2] > box[0] && b[1] < box[3] && b[3] > box[1]);
        if (!hidden) {
          taken.push(box);
          label.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-80px)`;
        }
      }
      label.style.visibility = hidden ? "hidden" : "visible";
    }
  }
}
