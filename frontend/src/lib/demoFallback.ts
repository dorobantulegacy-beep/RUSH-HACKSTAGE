import {
  AIPackage,
  BrandProfile,
  BrandStyleAnalysis,
  IngestBatch,
  RegenerateCopyResponse,
  RenderedPackage,
} from "@/types/contracts";

/**
 * Local fallback package generator used ONLY when FastAPI (:8000) is offline
 * during standalone frontend testing.
 */
export function buildFallbackAIPackage(
  brand: BrandProfile,
  batch: IngestBatch
): AIPackage {
  const photos = batch.assets.filter((a) => a.media_type === "photo");
  const videos = batch.assets.filter((a) => a.media_type === "video");
  const liveVideo = videos.find((v) => v.source === "livestream") ?? videos[0];
  const vertVideo =
    videos.find((v) => v.source === "videographer") ?? videos[0];

  const nonBlur = photos.filter(
    (p) => !p.name.toLowerCase().includes("blur")
  );
  const blurred = photos.filter((p) => p.name.toLowerCase().includes("blur"));

  const roles = ["cover", "artist", "crowd", "detail", "crowd", "final"];
  const cropCycle: ("top" | "center" | "left" | "right")[] = [
    "top",
    "center",
    "top",
    "left",
    "center",
    "right",
  ];
  const reasons = [
    "Strong stage key light on artist, crowd visible, razor sharp",
    "Authentic expression and clean backlit silhouette contrast",
    "Explosive front-row crowd reaction, peak mainstage energy",
    "Wide frame showcasing stage scale and pyro effects",
    "Atmospheric detail keeping carousel pacing tight",
    "Memorable closing shot for set finale",
  ];

  const selectedSource = nonBlur.slice(0, 6);

  const rejectedSource = blurred.length > 0 ? blurred : nonBlur.slice(6);
  const stageUpper = (batch.stage_name || "MAINSTAGE").toUpperCase();
  const coverHeadline = `${stageUpper} ON FIRE`;
  const caption = `${batch.artist_name} just turned ${batch.stage_name} at ${brand.name} into pure electricity. Culled, graded, and ready to post before the house lights came up.`;

  return {
    moment_id: batch.moment_id,
    artist_name: batch.artist_name,
    stage_name: batch.stage_name,
    carousel: {
      cover_headline: coverHeadline,
      selected_photos: selectedSource.map((item, idx) => ({
        file_id: item.file_id,
        order: idx + 1,
        score: Math.max(76, 97 - idx * 4),
        role: roles[idx] ?? "final",
        crop_focus: cropCycle[idx % cropCycle.length],
        reason: reasons[idx % reasons.length],
      })),
      rejected_photos: rejectedSource.map((item, idx) => ({
        file_id: item.file_id,
        score: Math.max(18, 34 - idx * 5),
        reason: item.name.toLowerCase().includes("blur")
          ? "Heavy camera motion blur"
          : "Near-duplicate with weaker exposure",
      })),
    },
    reel_edl: {
      target_duration_sec: 17,
      segments: [
        {
          source: "livestream",
          file_id: liveVideo?.file_id ?? "live_01_feed.mp4",
          start_sec: 12.0,
          end_sec: 16.5,
          reason: "Wide program intro — stage lights explode on the drop",
        },
        {
          source: "videographer",
          file_id: vertVideo?.file_id ?? "vert_01_pit.mp4",
          start_sec: 1.5,
          end_sec: 5.5,
          reason: "Vertical 9:16 pit close-up on artist energy",
        },
        {
          source: "livestream",
          file_id: liveVideo?.file_id ?? "live_01_feed.mp4",
          start_sec: 42.5,
          end_sec: 47.0,
          reason: "Audio drop + strobe sweep across the crowd",
        },
        {
          source: "videographer",
          file_id: vertVideo?.file_id ?? "vert_01_pit.mp4",
          start_sec: 7.0,
          end_sec: 11.0,
          reason: "Close artist + crowd reaction closing shot",
        },
      ],
    },
    copy: {
      caption,
      hashtags:
        brand.mandatory_hashtags.length > 0
          ? brand.mandatory_hashtags
          : ["#RUSH", "#LiveNow"],
      variants: [
        `Unstoppable energy on ${batch.stage_name}. ${batch.artist_name} owned the night.`,
        `${batch.artist_name} × ${batch.stage_name}. Enough said.`,
      ],
    },
  };
}

export function buildFallbackRenderedPackage(
  batch: IngestBatch,
  aiPkg: AIPackage,
  processingSec: number
): RenderedPackage {
  const assetById = new Map(batch.assets.map((a) => [a.file_id, a]));
  const carouselUrls = (aiPkg.carousel?.selected_photos ?? [])
    .map((sp) => assetById.get(sp.file_id)?.preview_url ?? "")
    .filter(Boolean);

  const firstRealVideo = batch.assets.find(
    (a) => a.media_type === "video" && !a.is_demo_sample
  );

  return {
    moment_id: batch.moment_id,
    mode: aiPkg.mode ?? "full",
    processing_time_sec: Number(processingSec.toFixed(1)),
    reel_url: firstRealVideo?.preview_url ?? null,
    carousel_urls: carouselUrls,
    download_zip_url: "",
  };
}

export function buildFallbackBrandAnalysis(
  brand: BrandProfile
): BrandStyleAnalysis {
  if (brand.festival_id.includes("untold")) {
    return {
      ai_style_notes:
        "Wide cinematic stadium frames for slide 1, balanced contrast preserving violet and cyan lasers. Short ALL CAPS English titles with epic aftermovie tone.",
      recommended_visual_preset: "clean_editorial",
      tone_rules: [
        "Write in natural, cinematic English focused on arena scale.",
        "Keep emojis minimal; lock to 3 official festival hashtags.",
        "Lead carousels with a wide crowd/stage frame before close-ups.",
      ],
      suggested_cover_style: "2-3 ALL CAPS words bottom-left, watermark bottom-right",
      color_mood: "Electric violet, deep arena blacks, cool laser accents",
    };
  }
  if (brand.festival_id.includes("tomorrowland")) {
    return {
      ai_style_notes:
        "Iconic global festival aesthetic with warm golden lights and fireworks over Mainstage. Short euphoric copy celebrating People of Tomorrow energy.",
      recommended_visual_preset: "warm_sunset_film",
      tone_rules: [
        "Euphoric, cinematic tone with punchy 1-2 line captions.",
        "Alternate panoramic Mainstage views with intimate crowd emotion.",
        "Keep logo watermark subtle top-right so fireworks stay unobstructed.",
      ],
      suggested_cover_style: "Epic 2-4 word ALL CAPS headline in clean white/gold",
      color_mood: "Warm amber gold, sunset haze, night pyro highlights",
    };
  }
  return {
    ai_style_notes:
      "High-contrast night silhouettes with intense red and amber strobes. Slide 1 must capture a peak crowd moment; punchy, street-smart English copy.",
    recommended_visual_preset: "neon_high_contrast",
    tone_rules: [
      "Punchy 1-2 line captions with zero corporate fluff.",
      "Open Reels with maximum crowd/pyro energy inside the first 2 seconds.",
      "Always include #BeachPlease and the active stage hashtag.",
    ],
    suggested_cover_style: "Bold 2-4 word ALL CAPS title over subtle bottom scrim",
    color_mood: "Matte black shadows, punchy stage orange-red, crisp highlights",
  };
}

export function buildFallbackRegeneratedCopy(
  brand: BrandProfile,
  artistName: string,
  stageName: string,
  instruction: string
): RegenerateCopyResponse {
  const lower = instruction.toLowerCase();
  const isShort = lower.includes("short") || lower.includes("punch");
  const isHype = lower.includes("hype") || lower.includes("ener");

  return {
    cover_headline: isHype
      ? `${stageName.toUpperCase()} EXPLODED`
      : isShort
      ? `${artistName.toUpperCase()} LIVE`
      : `${stageName.toUpperCase()} ON FIRE`,
    caption: isShort
      ? `${artistName} on ${stageName}. Enough said.`
      : isHype
      ? `Pure chaos on ${stageName}! ${artistName} sent the entire crowd into orbit — live on ${brand.name} seconds after the drop.`
      : `${artistName} just set the bar on ${stageName} — straight from the pit to your feed in seconds.`,
    hashtags: brand.mandatory_hashtags,
    variants: [
      `Zero sleep, maximum volume on ${stageName}. ${artistName} owned the night.`,
      `You had to be on ${stageName} for this ${artistName} drop.`,
    ],
  };
}
