export type TeamRole =
  | "organizer"
  | "social_media"
  | "photographer"
  | "videographer";

export type VisualPresetId =
  | "neon_high_contrast"
  | "warm_sunset_film"
  | "clean_editorial"
  | "monochrome_stage";

export type WatermarkPosition =
  | "top_left"
  | "top_right"
  | "bottom_left"
  | "bottom_right";

export type AssetSource = "photographer" | "videographer" | "livestream";

export type CropFocus = "center" | "top" | "left" | "right";

export type MomentStatus =
  | "idle"
  | "uploading"
  | "analyzing_ai"
  | "rendering_media"
  | "ready"
  | "error";

/**
 * Contract #1 — Brand DNA per festival (izolat per festival_id)
 */
export interface BrandProfile {
  festival_id: string;
  name: string;
  edition: string;
  location: string;
  primary_color: string;
  secondary_color: string;
  font_family:
    | "Bricolage Grotesque"
    | "Space Grotesk"
    | "Montserrat"
    | "Syne"
    | "Inter"
    | "Bebas Neue";
  logo_path: string;
  logo_custom_data_url?: string;
  visual_preset: VisualPresetId;
  tone_of_voice: string;
  mandatory_hashtags: string[];
  watermark_position: WatermarkPosition;
  reference_examples: {
    id: string;
    name: string;
    preview_url: string;
  }[];
  ai_style_notes?: string;
  posts_count?: number;
  assets_count?: number;
  has_password?: boolean;
  /** Demo convenience password for local offline mode; real validation happens server-side */
  demo_password?: string;
}

export type LocationSource =
  | "exif_gps"
  | "device_gps"
  | "manual"
  | "unlocated";

export interface IngestAsset {
  file_id: string;
  name: string;
  title?: string;
  source: AssetSource;
  media_type: "photo" | "video";
  size_bytes: number;
  preview_url: string;
  thumb_url?: string;
  proxy_url?: string;
  duration_sec?: number;
  width?: number;
  height?: number;
  captured_at?: string;
  latitude?: number;
  longitude?: number;
  location_label?: string;
  zone_id?: string;
  location_source?: LocationSource;
  location_confidence?: number;
  creator_name?: string;
  creator_role?: "photographer" | "videographer";
  contributor_tag: string;
  uploaded_at: string;
  is_demo_sample?: boolean;
}

/**
 * Contract #1B — Batch-ul de materiale brute pentru un singur moment de scenă
 */
export interface IngestBatch {
  moment_id: string;
  festival_id: string;
  artist_name: string;
  stage_name: string;
  moment_type: string;
  target_sla_sec: number;
  created_at: string;
  assets: IngestAsset[];
}

/**
 * Contract #2 — ai_package.json (Predat de Omul 2 -> consumat de Omul 4 și Omul 1)
 */
export interface SelectedPhoto {
  file_id: string;
  order: number;
  score: number;
  role: string;
  crop_focus: CropFocus;
  reason: string;
}

export interface RejectedPhoto {
  file_id: string;
  score: number;
  reason: string;
}

export interface ReelSegment {
  source: AssetSource;
  file_id: string;
  start_sec: number;
  end_sec: number;
  reason: string;
}

export interface CopyPackage {
  caption: string;
  hashtags: string[];
  variants: string[];
}

export type PipelineMode = "photo_only" | "video_only" | "full";

export type CaptionStyle = "hype" | "funny" | "emotional";

export interface LivestreamCaptionOption {
  on_screen: string[];
  description: string;
  hashtags: string[];
  post_description: string;
}

export interface LivestreamClipItem {
  rank: number;
  source_file_id: string;
  file: string;
  clip_url: string;
  start_sec: number;
  end_sec: number;
  trigger_sec: number;
  drop_sec?: number | null;
  moment_type: string;
  reason: string;
  crowd: string;
  ending_cue: string;
  shown_caption: CaptionStyle;
  captions: Record<CaptionStyle, LivestreamCaptionOption>;
}

export interface AIMeta {
  model: string;
  vertex_ai: boolean;
  ai_mode: string;
  ai_fallback: boolean;
  calibrated: boolean;
  calibration_profile: string;
  hype_windows_used: boolean;
  livestream_eligible: boolean;
  burst_stats: {
    total_photos: number;
    selected_count: number;
    rejected_count: number;
    duplicates_collapsed: number;
    quality_rejected: number;
  };
}

export interface AIStatusResponse {
  ai_mode: string;
  model: string;
  fallback_model: string;
  vertex_ai: boolean;
  project?: string | null;
  calibrated_profiles: string[];
  photo_scorer: {
    loaded: boolean;
    version?: number;
    algorithm?: string;
    fit_examples?: { positive?: number; comparison?: number };
    feature_count?: number;
  };
  playbook: {
    loaded: boolean;
    festival?: string;
    photo_caption_examples?: number;
    video_caption_examples?: number;
    mean_reel_duration_sec?: number | null;
    mean_shot_duration_sec?: number | null;
    mean_cuts_per_reel?: number | null;
  };
  supported_raw_formats: string[];
  features: {
    burst_prefilter: boolean;
    photo_scorer: boolean;
    hype_detector: boolean;
    livestream_clips: boolean;
    beach_please_playbook: boolean;
  };
}

export interface AIPackage {
  moment_id: string;
  artist_name: string;
  stage_name: string;
  mode?: PipelineMode;
  cover_headline?: string;
  ai_fallback?: boolean;
  ai_meta?: AIMeta | null;
  livestream_clips?: LivestreamClipItem[] | null;
  carousel?: {
    cover_headline: string;
    selected_photos: SelectedPhoto[];
    rejected_photos: RejectedPhoto[];
  } | null;
  reel_edl?: {
    target_duration_sec: number;
    segments: ReelSegment[];
  } | null;
  copy: CopyPackage;
}

/**
 * Contract #3 — rendered_package.json (Predat de Omul 4 -> servit de Omul 3 -> afișat de Omul 1)
 */
export interface RenderedPackage {
  moment_id: string;
  mode?: PipelineMode;
  processing_time_sec: number;
  reel_url: string | null;
  carousel_urls: string[];
  download_zip_url: string;
  cached?: boolean;
}

export interface FestivalMomentSummary {
  moment_id: string;
  festival_id: string;
  artist_name: string;
  stage_name: string;
  status: MomentStatus;
  processing_time_sec?: number | null;
  error_message?: string | null;
  error?: string | null;
  created_at?: string | null;
  assets_count: number;
  assets: IngestAsset[];
  ai_package?: AIPackage | null;
  rendered_package?: RenderedPackage | null;
}

export interface MomentStatusResponse {
  moment_id: string;
  festival_id?: string;
  artist_name?: string;
  stage_name?: string;
  status: MomentStatus;
  elapsed_sec?: number;
  processing_time_sec?: number;
  error?: string;
  ai_package?: AIPackage | null;
  rendered_package?: RenderedPackage | null;
}

export interface BrandStyleAnalysis {
  ai_style_notes: string;
  recommended_visual_preset: VisualPresetId;
  tone_rules: string[];
  suggested_cover_style?: string;
  color_mood?: string;
}

export interface BrandExtractionResult extends BrandStyleAnalysis {
  primary_color: string;
  secondary_color: string;
  color_palette: string[];
  font_family: BrandProfile["font_family"];
  tone_of_voice: string;
  mandatory_hashtags: string[];
  watermark_position: WatermarkPosition;
  detected_sources: string[];
  brand_profile?: BrandProfile;
}

export interface BrandSocialsPayload {
  instagram: string;
  facebook: string;
  tiktok: string;
  youtube: string;
  website: string;
}

export interface RegenerateCopyResponse {
  cover_headline: string;
  caption: string;
  hashtags: string[];
  variants: string[];
}

export interface RerenderCarouselRequest {
  selected_photo_ids: string[];
  cover_headline?: string;
  crop_overrides?: Record<string, CropFocus>;
}

export interface CreateFestivalRequest {
  festival_id?: string;
  name: string;
  edition?: string;
  location: string;
  primary_color: string;
  secondary_color?: string;
  font_family?: BrandProfile["font_family"];
  visual_preset?: VisualPresetId;
  tone_of_voice?: string;
  mandatory_hashtags?: string[];
  watermark_position?: WatermarkPosition;
  password?: string;
}

export interface CreateMomentRequest {
  festival_id: string;
  artist_name: string;
  stage_name: string;
  moment_type?: string;
}

export interface PublishFeedRequest {
  festival_id: string;
  moment_id: string;
  artist_name: string;
  stage_name: string;
  format: "reel" | "carousel";
  media_url: string;
  cover_url: string;
  headline: string;
  caption: string;
  hashtags: string[];
  turnaround_sec: number;
}
