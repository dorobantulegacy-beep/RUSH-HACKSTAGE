import { BrandProfile, IngestAsset, TeamRole, VisualPresetId } from "@/types/contracts";

export interface VisualPresetMeta {
  id: VisualPresetId;
  label: string;
  code: string;
  description: string;
  cssFilter: string;
  overlayGradient: string;
}

export const VISUAL_PRESETS: VisualPresetMeta[] = [
  {
    id: "neon_high_contrast",
    label: "Stage Contrast",
    code: "LUT-01",
    description: "Deep blacks, razor-sharp strobes, controlled night stage saturation.",
    cssFilter: "contrast(1.18) saturate(1.14) brightness(0.96)",
    overlayGradient: "linear-gradient(180deg, rgba(6,7,10,0.08) 0%, rgba(6,7,10,0.72) 100%)",
  },
  {
    id: "warm_sunset_film",
    label: "35mm Analog",
    code: "LUT-02",
    description: "Warm film tones, subtle grain, soft highlight roll-off.",
    cssFilter: "contrast(1.06) saturate(1.05) sepia(0.16) brightness(0.98)",
    overlayGradient: "linear-gradient(180deg, rgba(24,14,8,0.12) 0%, rgba(10,8,7,0.74) 100%)",
  },
  {
    id: "clean_editorial",
    label: "Clean Editorial",
    code: "LUT-03",
    description: "True-to-life color, magazine clarity, natural skin tones.",
    cssFilter: "contrast(1.08) saturate(0.94) brightness(1.02)",
    overlayGradient: "linear-gradient(180deg, rgba(8,10,16,0.05) 0%, rgba(8,10,16,0.68) 100%)",
  },
  {
    id: "monochrome_stage",
    label: "Noir Backstage",
    code: "LUT-04",
    description: "Crisp dramatic monochrome, ideal for artist portraits and encores.",
    cssFilter: "grayscale(1) contrast(1.28) brightness(0.96)",
    overlayGradient: "linear-gradient(180deg, rgba(0,0,0,0.1) 0%, rgba(0,0,0,0.78) 100%)",
  },
];

export const ROLE_META: Record<
  TeamRole,
  {
    label: string;
    short: string;
    clearance: string;
    scopeNote: string;
  }
> = {
  organizer: {
    label: "Organizer",
    short: "ORG",
    clearance: "Full access",
    scopeNote: "Create festival communities, configure Brand DNA, and manage team spaces.",
  },
  social_media: {
    label: "Social Media Manager",
    short: "SMM",
    clearance: "Live Ops & Publishing",
    scopeNote: "Coordinate crew on the Venue Map, curate AI drops, manage Brand DNA, and publish live.",
  },
  photographer: {
    label: "Stage Photographer",
    short: "PHOTO",
    clearance: "Field Photo Drop",
    scopeNote: "Upload raw selects straight from the pit (C2C / card / mobile QR).",
  },
  videographer: {
    label: "Videographer / Live",
    short: "VIDEO",
    clearance: "Field Video Drop",
    scopeNote: "Upload vertical 9:16 pit clips and authorized livestream segments.",
  },
};

export const INITIAL_FESTIVALS: BrandProfile[] = [
  {
    festival_id: "beach-please",
    name: "BEACH, PLEASE!",
    edition: "COSTINEȘTI '26",
    location: "Costinești, Romania",
    primary_color: "#FF5A1F",
    secondary_color: "#F2F1EC",
    font_family: "Bricolage Grotesque",
    logo_path: "/brands/beach-please.png",
    visual_preset: "neon_high_contrast",
    tone_of_voice:
      "Raw beachside hype, punchy, street-smart mainstage energy. Zero corporate cliches.",
    mandatory_hashtags: ["#BeachPlease", "#Mainstage", "#Costinesti"],
    watermark_position: "bottom_right",
    reference_examples: [
      { id: "ref-bp-1", name: "BP25_Mainstage_Drop.jpg", preview_url: "/demo/stage-hero.jpg" },
      { id: "ref-bp-2", name: "BP25_Crowd_Night.jpg", preview_url: "/demo/stage-crowd.jpg" },
    ],
    ai_style_notes:
      "2-4 word ALL CAPS cover headlines. High-contrast stage silhouettes, pyro bursts, and front-pit crowd reactions in the first 2 seconds.",
    has_password: true,
    demo_password: "BEACH26",
  },
  {
    festival_id: "untold",
    name: "UNTOLD",
    edition: "CLUJ ARENA '26",
    location: "Cluj-Napoca, Romania",
    primary_color: "#8B5CF6",
    secondary_color: "#E7D9FF",
    font_family: "Montserrat",
    logo_path: "/brands/untold.png",
    visual_preset: "clean_editorial",
    tone_of_voice:
      "Cinematic, epic, atmospheric stadium storytelling highlighting scale, lasers, and crowd euphoria.",
    mandatory_hashtags: ["#UNTOLD", "#ClujArena", "#Mainstage"],
    watermark_position: "bottom_left",
    reference_examples: [
      { id: "ref-ut-1", name: "UNTOLD_Arena_Wide.jpg", preview_url: "/demo/stage-closeup.jpg" },
      { id: "ref-ut-2", name: "UNTOLD_Crowd_Lasers.jpg", preview_url: "/demo/stage-crowd.jpg" },
    ],
    ai_style_notes:
      "Lead with wide illuminated stadium frames as slide 1. Clean beat cuts and concise aftermovie-style English copy.",
    has_password: true,
    demo_password: "UNTOLD26",
  },
  {
    festival_id: "tomorrowland",
    name: "TOMORROWLAND",
    edition: "BOOM '26",
    location: "Boom, Belgium",
    primary_color: "#F59E0B",
    secondary_color: "#FEF3C7",
    font_family: "Montserrat",
    logo_path: "/brands/tomorrowland.png",
    visual_preset: "warm_sunset_film",
    tone_of_voice:
      "Epic, euphoric, iconic global Mainstage storytelling built around People of Tomorrow unity.",
    mandatory_hashtags: ["#Tomorrowland", "#PeopleOfTomorrow", "#Mainstage"],
    watermark_position: "top_right",
    reference_examples: [
      { id: "ref-tml-1", name: "TML_Mainstage_Hero.jpg", preview_url: "/demo/stage-hero.jpg" },
      { id: "ref-tml-2", name: "TML_Fireworks_Crowd.jpg", preview_url: "/demo/stage-closeup.jpg" },
    ],
    ai_style_notes:
      "Grand amphitheater frames, warm golden fireworks over Mainstage, subtle top-right watermark, memorable short headlines.",
    has_password: true,
    demo_password: "TOMORROW26",
  },
];

export const STAGE_OPTIONS = [
  "Main Stage",
  "NIBIRU Arena",
  "The Essence",
  "VIP",
  "Hype Play",
];

export const MOMENT_TYPE_OPTIONS = [
  "Set Finale",
  "Main Drop",
  "Encore / Pyro",
  "Artist Walkout",
];

export function createDemoSampleAssets(): IngestAsset[] {
  const now = new Date().toISOString();
  return [
    {
      file_id: "foto_01_mainstage.jpg",
      name: "DSC_4821_Mainstage_Silhouette.jpg",
      title: "Main Stage Silhouette",
      source: "photographer",
      media_type: "photo",
      size_bytes: 3_420_000,
      preview_url: "/demo/stage-hero.jpg",
      width: 2400,
      height: 3000,
      captured_at: "2026-07-10T22:14:12",
      latitude: 43.9669,
      longitude: 28.6441,
      location_label: "Main Stage · Catwalk Pit",
      creator_name: "Vlad Ionescu",
      creator_role: "photographer",
      contributor_tag: "Sony A7IV • C2C Pit",
      uploaded_at: now,
      is_demo_sample: true,
    },
    {
      file_id: "foto_02_crowd.jpg",
      name: "DSC_4829_Crowd_Strobes.jpg",
      title: "Crowd Strobes Wave",
      source: "photographer",
      media_type: "photo",
      size_bytes: 2_890_000,
      preview_url: "/demo/stage-crowd.jpg",
      width: 2400,
      height: 3000,
      captured_at: "2026-07-10T22:15:40",
      latitude: 43.9661,
      longitude: 28.6458,
      location_label: "NIBIRU Arena · South Pit",
      creator_name: "Ana Popescu",
      creator_role: "photographer",
      contributor_tag: "Sony A7IV • C2C Pit",
      uploaded_at: now,
      is_demo_sample: true,
    },
    {
      file_id: "foto_03_wide.jpg",
      name: "DSC_4844_Wide_Pyro_Drop.jpg",
      title: "Wide Pyro Drop",
      source: "photographer",
      media_type: "photo",
      size_bytes: 4_110_000,
      preview_url: "/demo/stage-closeup.jpg",
      width: 3840,
      height: 2160,
      captured_at: "2026-07-10T22:17:05",
      latitude: 43.9675,
      longitude: 28.6484,
      location_label: "The Essence · Beachside",
      creator_name: "Elena Marin",
      creator_role: "photographer",
      contributor_tag: "Canon R5 • FOH",
      uploaded_at: now,
      is_demo_sample: true,
    },
    {
      file_id: "foto_04_pyro_wide.jpg",
      name: "DSC_4845_Pyro_Wide_Arena.jpg",
      title: "Mainstage Pyro Finale",
      source: "photographer",
      media_type: "photo",
      size_bytes: 2_150_000,
      preview_url: "/demo/stage-pyro-wide.jpg",
      width: 2400,
      height: 3000,
      captured_at: "2026-07-10T22:18:18",
      latitude: 43.9698,
      longitude: 28.6445,
      location_label: "Main Entrance · Fast Lane",
      creator_name: "Vlad Ionescu",
      creator_role: "photographer",
      contributor_tag: "Sony A7IV • C2C Pit",
      uploaded_at: now,
      is_demo_sample: true,
    },
    {
      file_id: "foto_05_blur_reject.jpg",
      name: "DSC_4849_Burst_Blur.jpg",
      title: "Pit Motion Blur Frame",
      source: "photographer",
      media_type: "photo",
      size_bytes: 1_120_000,
      preview_url: "/demo/stage-blur-backup.jpg",
      width: 2400,
      height: 3000,
      captured_at: "2026-07-10T22:12:08",
      latitude: 43.9671,
      longitude: 28.6449,
      location_label: "Main Stage · Media Pit",
      creator_name: "Vlad Ionescu",
      creator_role: "photographer",
      contributor_tag: "Sony A7IV • C2C Pit",
      uploaded_at: now,
      is_demo_sample: true,
    },
    {
      file_id: "vert_01_pit.mp4",
      name: "FX3_Vertical_Artist_Close_01.mp4",
      title: "Artist Close-Up 9:16",
      source: "videographer",
      media_type: "video",
      size_bytes: 9_450_000,
      preview_url: "/demo/stage-hero.jpg",
      duration_sec: 14,
      width: 1080,
      height: 1920,
      captured_at: "2026-07-10T22:16:22",
      latitude: 43.9677,
      longitude: 28.6435,
      location_label: "VIP · West Terrace",
      creator_name: "Daria Dumitrescu",
      creator_role: "videographer",
      contributor_tag: "Sony FX3 • 9:16 Pit",
      uploaded_at: now,
      is_demo_sample: true,
    },
    {
      file_id: "live_01_feed.mp4",
      name: "PGM_Mainstage_Livestream_Last90s.mp4",
      title: "Livestream Program Feed",
      source: "livestream",
      media_type: "video",
      size_bytes: 22_800_000,
      preview_url: "/demo/stage-closeup.jpg",
      duration_sec: 84,
      width: 1920,
      height: 1080,
      captured_at: "2026-07-10T22:18:00",
      location_label: "Food Court · Geodesic Dome",
      creator_name: "Radu Stancu",
      creator_role: "videographer",
      contributor_tag: "Live Control • Program Feed",
      uploaded_at: now,
      is_demo_sample: true,
    },
  ];
}
