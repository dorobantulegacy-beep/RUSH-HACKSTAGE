/**
 * Centralized Festival Venue Map Configuration (positions in % of map container
 * + real-world WGS84 GPS centroids matching backend/api/geolocation.py).
 *
 * Beach, Please! 2026 layout follows the official 2026 NIBIRU Costinești map
 * (July 8–12, 2026 · GPS 43.9679, 28.6449 · North up, Black Sea bottom-right).
 */

export type VenueZoneKind =
  | "mainstage"
  | "stage"
  | "vip"
  | "attraction"
  | "hospitality"
  | "camping"
  | "entrance"
  | "rush_internal";

export interface VenueZoneConfig {
  id: string;
  label: string;
  sublabel: string;
  kind: VenueZoneKind;
  /** Horizontal position in % (0..100) relative to the map container */
  x: number;
  /** Vertical position in % (0..100) relative to the map container */
  y: number;
  /** Real-world GPS centroid (WGS84) matching backend/api/geolocation.py */
  lat: number;
  lng: number;
  /** Keywords used to auto-match uploaded assets by location_label or title */
  keywords: string[];
  /** Marks RUSH-internal crew points not present on the public festival map */
  isInternalRushZone?: boolean;
  /** Whether this zone appears in the top stage/zone filter pill bar */
  showInFilters?: boolean;
}

export interface FestivalMapConfig {
  festivalId: string;
  title: string;
  subtitle: string;
  mapImage: string;
  /** Aspect ratio class for the interactive map viewport */
  aspectClass: string;
  /** Base GPS center used when assigning manual pins */
  gpsCenter: { lat: number; lng: number };
  zones: VenueZoneConfig[];
}

export const FESTIVAL_MAPS: Record<string, FestivalMapConfig> = {
  "beach-please": {
    festivalId: "beach-please",
    title: "BEACH, PLEASE! 2026 · NIBIRU Festival Grounds",
    subtitle: "Costinești, Romania (43.9679, 28.6449) · EXIF GPS Auto-Geofencing",
    mapImage: "/maps/beach-please-map.jpg",
    aspectClass: "aspect-[4/3]",
    gpsCenter: { lat: 43.9679, lng: 28.6449 },
    zones: [
      {
        id: "main-stage",
        label: "Main Stage",
        sublabel: "Beach, Please! Main Stage & Catwalk",
        kind: "mainstage",
        x: 43,
        y: 70,
        lat: 43.9665,
        lng: 28.6435,
        keywords: ["main", "mainstage", "catwalk", "pit", "golden", "meadow"],
        showInFilters: true,
      },
      {
        id: "nibiru-arena",
        label: "NIBIRU Arena",
        sublabel: "South-Center Stage & Lateral VIP Platforms",
        kind: "stage",
        x: 57,
        y: 78,
        lat: 43.9657,
        lng: 28.6454,
        keywords: ["nibiru", "arena", "south"],
        showInFilters: true,
      },
      {
        id: "the-essence",
        label: "The Essence",
        sublabel: "East Beachside Stage Structure",
        kind: "stage",
        x: 83,
        y: 55,
        lat: 43.9677,
        lng: 28.6487,
        keywords: ["essence", "east", "beachside"],
        showInFilters: true,
      },
      {
        id: "vip",
        label: "VIP",
        sublabel: "West Elevated VIP Building",
        kind: "vip",
        x: 39,
        y: 54,
        lat: 43.9678,
        lng: 28.643,
        keywords: ["vip", "terrace", "west"],
        showInFilters: true,
      },
      {
        id: "hype-play",
        label: "Hype Play",
        sublabel: "5,000 m² Entertainment & Activity Zone",
        kind: "attraction",
        x: 66,
        y: 80,
        lat: 43.9655,
        lng: 28.6468,
        keywords: ["hype", "play", "gaming", "activity"],
        showInFilters: true,
      },
      {
        id: "food-court",
        label: "Food Court",
        sublabel: "Semicircle Pavilions & Geodesic Dome",
        kind: "hospitality",
        x: 70,
        y: 62,
        lat: 43.9671,
        lng: 28.6469,
        keywords: ["food", "court", "dome", "zipline", "bar"],
        showInFilters: true,
      },
      {
        id: "camping",
        label: "Camping",
        sublabel: "Pre-Pitched Tents & Glamping Field",
        kind: "camping",
        x: 57,
        y: 24,
        lat: 43.9706,
        lng: 28.6456,
        keywords: ["camp", "camping", "glamping", "tent"],
        showInFilters: true,
      },
      {
        id: "main-entrance",
        label: "Main Entrance",
        sublabel: "North-West Fast Lane & Railway Crossing",
        kind: "entrance",
        x: 45,
        y: 30,
        lat: 43.9702,
        lng: 28.6438,
        keywords: ["main entrance", "entrance", "fast lane", "parking", "shuttle"],
        showInFilters: true,
      },
      {
        id: "beach-entrance",
        label: "Beach Entrance",
        sublabel: "South-East Fast Lane & Black Sea Access",
        kind: "entrance",
        x: 74,
        y: 89,
        lat: 43.9646,
        lng: 28.6476,
        keywords: ["beach entrance", "beach", "sea", "coast"],
        showInFilters: true,
      },
      {
        id: "media-point",
        label: "Media Point",
        sublabel: "RUSH Internal Crew Check-In & 5G Uplink",
        kind: "rush_internal",
        x: 48,
        y: 37,
        lat: 43.969,
        lng: 28.6443,
        keywords: ["media", "press", "crew", "uplink", "foh", "live", "regie"],
        isInternalRushZone: true,
        showInFilters: false,
      },
    ],
  },

  untold: {
    festivalId: "untold",
    title: "UNTOLD · Cluj Arena & Central Park",
    subtitle: "Cluj-Napoca (46.7688, 23.5724) · EXIF GPS Auto-Geofencing",
    mapImage: "/maps/untold-map.jpg",
    aspectClass: "aspect-[16/9]",
    gpsCenter: { lat: 46.7688, lng: 23.5724 },
    zones: [
      {
        id: "mainstage",
        label: "Cluj Arena Mainstage",
        sublabel: "70k Stadium & Pit",
        kind: "mainstage",
        x: 33,
        y: 47,
        lat: 46.7685,
        lng: 23.5724,
        keywords: ["main", "arena", "cluj", "pit", "golden"],
        showInFilters: true,
      },
      {
        id: "galaxy",
        label: "Galaxy Stage",
        sublabel: "BT Arena Dome",
        kind: "stage",
        x: 71,
        y: 31,
        lat: 46.7669,
        lng: 23.5709,
        keywords: ["galaxy", "bt", "techno", "vip"],
        showInFilters: true,
      },
      {
        id: "alchemy",
        label: "Alchemy Stage",
        sublabel: "Central Park Clearing",
        kind: "stage",
        x: 73,
        y: 71,
        lat: 46.7697,
        lng: 23.5776,
        keywords: ["alchemy", "foh", "essence"],
        showInFilters: true,
      },
      {
        id: "daydreaming",
        label: "Daydreaming",
        sublabel: "Lakeside Pavilion",
        kind: "vip",
        x: 30,
        y: 78,
        lat: 46.7688,
        lng: 23.5806,
        keywords: ["daydream", "lake", "live"],
        showInFilters: true,
      },
      {
        id: "media-point",
        label: "Media Point",
        sublabel: "RUSH Internal Press & Production Compound",
        kind: "rush_internal",
        x: 89,
        y: 55,
        lat: 46.7678,
        lng: 23.5746,
        keywords: ["media", "press", "hq"],
        isInternalRushZone: true,
        showInFilters: true,
      },
    ],
  },

  tomorrowland: {
    festivalId: "tomorrowland",
    title: "TOMORROWLAND · De Schorre Park",
    subtitle: "Boom, Belgium (51.0913, 4.3854) · EXIF GPS Auto-Geofencing",
    mapImage: "/maps/tomorrowland-map.jpg",
    aspectClass: "aspect-[16/9]",
    gpsCenter: { lat: 51.0913, lng: 4.3854 },
    zones: [
      {
        id: "mainstage",
        label: "Mainstage Bowl",
        sublabel: "Amphitheater & Pyro Pit",
        kind: "mainstage",
        x: 76,
        y: 31,
        lat: 51.0914,
        lng: 4.3854,
        keywords: ["main", "pit", "golden", "bowl"],
        showInFilters: true,
      },
      {
        id: "freedom",
        label: "Freedom Stage",
        sublabel: "Indoor LED Hall",
        kind: "stage",
        x: 20,
        y: 30,
        lat: 51.0894,
        lng: 4.3792,
        keywords: ["freedom", "vip", "foh"],
        showInFilters: true,
      },
      {
        id: "atmosphere",
        label: "Atmosphere",
        sublabel: "Techno Big Top",
        kind: "stage",
        x: 20,
        y: 71,
        lat: 51.0883,
        lng: 4.3822,
        keywords: ["atmosphere", "essence", "live"],
        showInFilters: true,
      },
      {
        id: "core",
        label: "Core Stage",
        sublabel: "Pine Forest Clearing",
        kind: "vip",
        x: 52,
        y: 68,
        lat: 51.0898,
        lng: 4.3869,
        keywords: ["core", "woods", "forest"],
        showInFilters: true,
      },
      {
        id: "crystal",
        label: "Crystal Garden",
        sublabel: "Waterfront & Press",
        kind: "hospitality",
        x: 86,
        y: 76,
        lat: 51.0906,
        lng: 4.3828,
        keywords: ["crystal", "library", "press"],
        showInFilters: true,
      },
    ],
  },
};

export function findNearestZoneByPercent(
  zones: VenueZoneConfig[],
  xPct: number,
  yPct: number
): VenueZoneConfig | null {
  if (zones.length === 0) return null;
  let best = zones[0];
  let bestDist = Infinity;
  for (const z of zones) {
    const d = Math.hypot(z.x - xPct, z.y - yPct);
    if (d < bestDist) {
      bestDist = d;
      best = z;
    }
  }
  return best;
}

export function resolveFestivalMapConfig(
  festivalId: string,
  festivalName: string,
  festivalLocation?: string
): FestivalMapConfig {
  const id = festivalId.toLowerCase();
  if (id.includes("untold")) return FESTIVAL_MAPS.untold;
  if (id.includes("tomorrowland")) return FESTIVAL_MAPS.tomorrowland;
  if (id.includes("beach-please")) return FESTIVAL_MAPS["beach-please"];
  return {
    ...FESTIVAL_MAPS["beach-please"],
    festivalId,
    title: `${festivalName} · Festival Grounds`,
    subtitle: `${festivalLocation || "Festival Site"} · EXIF GPS Auto-Geofencing`,
  };
}
