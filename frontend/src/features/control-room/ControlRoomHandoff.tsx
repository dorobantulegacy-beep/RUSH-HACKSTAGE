"use client";

import React, { useState, useMemo } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpDown,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  Film,
  Images,
  Loader2,
  RefreshCw,
  Sparkles,
  Timer,
  X,
  AlertCircle,
  Plus,
  Columns2,
  Eye,
  Shield,
  Radio,
  Volume2,
  Wand2,
} from "lucide-react";
import {
  AIPackage,
  AIStatusResponse,
  BrandProfile,
  CaptionStyle,
  IngestBatch,
  LivestreamClipItem,
  MomentStatus,
  PipelineMode,
  RegenerateCopyResponse,
  RenderedPackage,
} from "@/types/contracts";
import { VISUAL_PRESETS } from "@/data/presets";
import {
  FestivalMark,
  getBrandFontClass,
} from "@/features/ingest-brand/FestivalMark";
import { resolveMediaUrl } from "@/lib/api";

interface ControlRoomHandoffProps {
  brand: BrandProfile;
  batch: IngestBatch;
  momentStatus: MomentStatus;
  aiPackage: AIPackage | null;
  renderedPackage: RenderedPackage | null;
  elapsedSec: number;
  isBackendLive: boolean;
  canApproveAndPublish?: boolean;
  errorMessage?: string | null;
  aiStatus?: AIStatusResponse | null;
  onRetryProcess: () => void;
  onRegenerateCopy: (instruction: string) => Promise<RegenerateCopyResponse>;
  onRerenderCarousel: (
    selectedPhotoIds: string[],
    coverHeadline: string
  ) => Promise<void>;
  onExtractLivestreamClips?: () => Promise<LivestreamClipItem[]>;
  onSwitchClipStyle?: (
    rank: number,
    style: CaptionStyle
  ) => Promise<LivestreamClipItem | null>;
  onUpdateAIPackage: (next: AIPackage) => void;
  onBackToUpload: () => void;
  onPublishToForYou: (payload: {
    headline: string;
    caption: string;
    hashtags: string[];
    format: "reel" | "carousel";
    image_url: string;
    media_url: string;
    turnaround_sec: number;
  }) => void;
}

const STEPS: { id: MomentStatus; label: string }[] = [
  { id: "uploading", label: "Upload" },
  { id: "analyzing_ai", label: "AI Analysis" },
  { id: "rendering_media", label: "Brand Render" },
  { id: "ready", label: "Ready" },
];

const QUICK_COPY_PROMPTS = [
  "Shorter & punchier",
  "High-energy mainstage hype",
  "Cinematic aftermovie vibe",
];

function getStepIndex(status: MomentStatus): number {
  switch (status) {
    case "uploading":
      return 0;
    case "analyzing_ai":
      return 1;
    case "rendering_media":
      return 2;
    case "ready":
      return 3;
    default:
      return 0;
  }
}

function formatTimer(sec: number): string {
  const safe = Math.max(0, sec);
  if (safe >= 60) {
    const m = Math.floor(safe / 60);
    const s = (safe % 60).toFixed(1).padStart(4, "0");
    return `${m}m ${s}s`;
  }
  return `${safe.toFixed(1)}s`;
}

function formatTimeRange(start: number, end: number): string {
  const fmt = (v: number) => {
    const m = Math.floor(v / 60);
    const s = (v % 60).toFixed(1).padStart(4, "0");
    return m > 0 ? `${m}:${s}` : `${v.toFixed(1)}s`;
  };
  return `${fmt(start)} → ${fmt(end)}`;
}

export function ControlRoomHandoff({
  brand,
  batch,
  momentStatus,
  aiPackage,
  renderedPackage,
  elapsedSec,
  isBackendLive,
  canApproveAndPublish = true,
  errorMessage,
  aiStatus,
  onRetryProcess,
  onRegenerateCopy,
  onRerenderCarousel,
  onExtractLivestreamClips,
  onSwitchClipStyle,
  onUpdateAIPackage,
  onBackToUpload,
  onPublishToForYou,
}: ControlRoomHandoffProps) {
  const selectedPhotos = aiPackage?.carousel?.selected_photos ?? [];
  const rejectedPhotos = aiPackage?.carousel?.rejected_photos ?? [];
  const edlSegments = aiPackage?.reel_edl?.segments ?? [];
  const livestreamClips = aiPackage?.livestream_clips ?? [];
  const aiMeta = aiPackage?.ai_meta ?? null;

  const hasCarouselOutput =
    selectedPhotos.length > 0 ||
    (renderedPackage?.carousel_urls?.length ?? 0) > 0;
  const hasReelOutput =
    edlSegments.length > 0 || Boolean(renderedPackage?.reel_url);

  const pipelineMode: PipelineMode =
    renderedPackage?.mode ??
    aiPackage?.mode ??
    (hasCarouselOutput && hasReelOutput
      ? "full"
      : hasReelOutput
      ? "video_only"
      : "photo_only");

  const defaultFormat: "reel" | "carousel" =
    pipelineMode === "photo_only"
      ? "carousel"
      : pipelineMode === "video_only"
      ? "reel"
      : hasReelOutput
      ? "reel"
      : "carousel";

  const [format, setFormat] = useState<"reel" | "carousel">(defaultFormat);
  const [compareMode, setCompareMode] = useState<"after" | "before" | "split">(
    "after"
  );
  const [activeSlideIdx, setActiveSlideIdx] = useState(0);
  const [rejectedDrawerOpen, setRejectedDrawerOpen] = useState(false);

  const effectiveFormat: "reel" | "carousel" =
    pipelineMode === "photo_only"
      ? "carousel"
      : pipelineMode === "video_only"
      ? "reel"
      : format;

  // Copy editor state synced from aiPackage
  const [headline, setHeadline] = useState(
    aiPackage?.carousel?.cover_headline ??
      aiPackage?.cover_headline ??
      (batch.artist_name || "SET FINALE").toUpperCase()
  );
  const [caption, setCaption] = useState(
    aiPackage?.copy?.caption ??
      `${batch.artist_name} at ${batch.stage_name}. Fresh selects straight from the stage are ready to publish.`
  );
  const [hashtags, setHashtags] = useState<string[]>(
    aiPackage?.copy?.hashtags ?? brand.mandatory_hashtags
  );
  const [variants, setVariants] = useState<string[]>(
    aiPackage?.copy?.variants ?? []
  );
  const [hashtagDraft, setHashtagDraft] = useState("");
  const [regenInstruction, setRegenInstruction] = useState("");
  const [regenerating, setRegenerating] = useState(false);
  const [rerendering, setRerendering] = useState(false);
  const [extractingClips, setExtractingClips] = useState(false);
  const [switchingStyle, setSwitchingStyle] = useState<CaptionStyle | null>(null);
  const [activeClipIdx, setActiveClipIdx] = useState(0);
  const [previewCaptionStyle, setPreviewCaptionStyle] = useState<CaptionStyle | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  const assetMap = useMemo(() => {
    const map = new Map<string, string>();
    batch.assets.forEach((a) => map.set(a.file_id, a.thumb_url ?? a.preview_url));
    return map;
  }, [batch.assets]);

  const activePreset =
    VISUAL_PRESETS.find((p) => p.id === brand.visual_preset) ??
    VISUAL_PRESETS[0];

  const isProcessing =
    momentStatus === "uploading" ||
    momentStatus === "analyzing_ai" ||
    momentStatus === "rendering_media";
  const isReady = momentStatus === "ready";
  const isEmptyStudio =
    momentStatus === "idle" && !aiPackage && !renderedPackage;
  const currentStepIdx = getStepIndex(momentStatus);

  const safeSlideIdx = Math.min(
    activeSlideIdx,
    Math.max(0, Math.max(selectedPhotos.length, renderedPackage?.carousel_urls?.length ?? 0) - 1)
  );
  const currentSelected = selectedPhotos[safeSlideIdx];

  const hasServerRenderedCarousel = Boolean(
    renderedPackage?.carousel_urls?.[safeSlideIdx]?.startsWith("/storage/")
  );

  const getRawSlideImageUrl = (idx: number): string => {
    const sp = selectedPhotos[idx];
    if (sp && assetMap.has(sp.file_id)) {
      return resolveMediaUrl(assetMap.get(sp.file_id));
    }
    const fallbackAsset = batch.assets.filter((a) => a.media_type === "photo")[idx];
    if (fallbackAsset) {
      return resolveMediaUrl(fallbackAsset.thumb_url ?? fallbackAsset.preview_url);
    }
    return "";
  };

  const getSlideImageUrl = (idx: number): string => {
    const rendered = renderedPackage?.carousel_urls?.[idx];
    if (rendered) return resolveMediaUrl(rendered);
    return getRawSlideImageUrl(idx);
  };

  const getRejectedImageUrl = (fileId: string): string => {
    if (assetMap.has(fileId)) return resolveMediaUrl(assetMap.get(fileId));
    return "";
  };

  const reelSrc = renderedPackage?.reel_url
    ? resolveMediaUrl(renderedPackage.reel_url)
    : "";
  const isPlayableReel = Boolean(
    reelSrc &&
      (reelSrc.endsWith(".mp4") ||
        reelSrc.endsWith(".mov") ||
        reelSrc.endsWith(".webm") ||
        reelSrc.startsWith("blob:") ||
        reelSrc.includes("/storage/"))
  );

  const displayTimeSec =
    isReady && renderedPackage?.processing_time_sec
      ? renderedPackage.processing_time_sec
      : elapsedSec;
  const manualBaselineSec = 45 * 60;
  const speedupX = Math.max(
    1,
    Math.round(manualBaselineSec / Math.max(displayTimeSec, 1))
  );

  const handleRegenerate = async (customPrompt?: string) => {
    const instruction = (customPrompt ?? regenInstruction).trim();
    if (!instruction || regenerating || !canApproveAndPublish) return;
    setRegenerating(true);
    setStatusNotice(null);
    try {
      const updated = await onRegenerateCopy(instruction);
      setHeadline(updated.cover_headline || headline);
      setCaption(updated.caption);
      if (updated.hashtags?.length) setHashtags(updated.hashtags);
      if (updated.variants?.length) setVariants(updated.variants);
      setRegenInstruction("");
      setStatusNotice("Copy regenerated with AI.");
    } catch (err) {
      setStatusNotice(
        err instanceof Error
          ? err.message
          : "Could not regenerate copy. Please try again."
      );
    } finally {
      setRegenerating(false);
    }
  };

  const triggerRerender = async (
    nextSelectedIds: string[],
    nextHeadline: string
  ) => {
    if (!canApproveAndPublish) return;
    setRerendering(true);
    setStatusNotice(null);
    try {
      await onRerenderCarousel(nextSelectedIds, nextHeadline);
      setStatusNotice("Carousel re-rendered with updated sequence.");
    } catch (err) {
      setStatusNotice(
        err instanceof Error ? err.message : "Could not re-render carousel."
      );
    } finally {
      setRerendering(false);
    }
  };

  const handleMoveSlide = async (idx: number, direction: -1 | 1) => {
    if (!aiPackage?.carousel || !canApproveAndPublish) return;
    const target = idx + direction;
    if (target < 0 || target >= selectedPhotos.length) return;
    const next = [...selectedPhotos];
    const [moved] = next.splice(idx, 1);
    next.splice(target, 0, moved);
    const reordered = next.map((item, i) => ({
      ...item,
      order: i + 1,
      role: i === 0 ? "cover" : item.role === "cover" ? "artist" : item.role,
    }));
    const updatedPkg: AIPackage = {
      ...aiPackage,
      carousel: {
        ...aiPackage.carousel,
        cover_headline: headline,
        selected_photos: reordered,
      },
    };
    onUpdateAIPackage(updatedPkg);
    setActiveSlideIdx(target);
    await triggerRerender(
      reordered.map((p) => p.file_id),
      headline
    );
  };

  const handleSwapRejected = async (rejectedFileId: string) => {
    if (!aiPackage?.carousel || selectedPhotos.length === 0 || !canApproveAndPublish) {
      return;
    }
    const rejectedObj = rejectedPhotos.find((r) => r.file_id === rejectedFileId);
    const replacedObj = selectedPhotos[safeSlideIdx];
    if (!rejectedObj || !replacedObj) return;

    const nextSelected = selectedPhotos.map((sp, i) =>
      i === safeSlideIdx
        ? {
            file_id: rejectedObj.file_id,
            order: sp.order,
            score: Math.max(rejectedObj.score, 75),
            role: sp.role,
            crop_focus: "center" as const,
            reason: "Manually restored by editor from Rejected drawer",
          }
        : sp
    );
    const nextRejected = [
      ...rejectedPhotos.filter((r) => r.file_id !== rejectedFileId),
      {
        file_id: replacedObj.file_id,
        score: replacedObj.score,
        reason: "Swapped out manually in Studio",
      },
    ];

    const updatedPkg: AIPackage = {
      ...aiPackage,
      carousel: {
        ...aiPackage.carousel,
        cover_headline: headline,
        selected_photos: nextSelected,
        rejected_photos: nextRejected,
      },
    };
    onUpdateAIPackage(updatedPkg);
    await triggerRerender(
      nextSelected.map((p) => p.file_id),
      headline
    );
  };

  const handleAddHashtag = () => {
    const clean = hashtagDraft.trim().replace(/\s+/g, "");
    if (!clean) return;
    const formatted = clean.startsWith("#") ? clean : `#${clean}`;
    if (!hashtags.includes(formatted)) {
      setHashtags([...hashtags, formatted]);
    }
    setHashtagDraft("");
  };

  const handleDownloadZip = () => {
    if (renderedPackage?.download_zip_url) {
      const url = resolveMediaUrl(renderedPackage.download_zip_url);
      const a = document.createElement("a");
      a.href = url;
      a.download = `rush_pack_${batch.moment_id}.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      return;
    }
    const summary = [
      `RUSH — Social Package (${brand.name})`,
      `Artist: ${batch.artist_name} | Stage: ${batch.stage_name}`,
      `Cover Headline: ${headline}`,
      "",
      caption,
      "",
      hashtags.join(" "),
    ].join("\n");
    const blob = new Blob([summary], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `rush_caption_${batch.moment_id}.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    setStatusNotice(
      "Media backend is offline — downloaded caption.txt instead."
    );
  };

  const coverPreviewUrl = hasCarouselOutput ? getSlideImageUrl(0) : "";

  const photoCount = batch.assets.filter((a) => a.media_type === "photo").length;
  const videoCount = batch.assets.filter((a) => a.media_type === "video").length;
  const longestVideoSec = batch.assets
    .filter((a) => a.media_type === "video")
    .reduce((max, a) => Math.max(max, a.duration_sec ?? 0), 0);
  const canExtractLivestreamClips =
    isBackendLive &&
    Boolean(onExtractLivestreamClips) &&
    videoCount > 0 &&
    (longestVideoSec >= 19 || Boolean(aiMeta?.livestream_eligible));
  const safeClipIdx = Math.min(
    activeClipIdx,
    Math.max(0, livestreamClips.length - 1)
  );
  const activeClip = livestreamClips[safeClipIdx] ?? null;
  const activeStyle: CaptionStyle =
    previewCaptionStyle ?? activeClip?.shown_caption ?? "hype";
  const activeClipCaptionObj = activeClip?.captions?.[activeStyle] ?? null;

  const handleExtractClips = async () => {
    if (!onExtractLivestreamClips || extractingClips) return;
    setExtractingClips(true);
    setStatusNotice(null);
    try {
      const clips = await onExtractLivestreamClips();
      setActiveClipIdx(0);
      setPreviewCaptionStyle(null);
      if (clips.length === 0) {
        setStatusNotice(
          "No distinct above-average crowd highlights passed phrase-boundary verification in this recording."
        );
      } else {
        setStatusNotice(
          `Extracted ${clips.length} verified viral clip${clips.length > 1 ? "s" : ""} with 3 caption styles (Hype, Funny, Emotional).`
        );
      }
    } catch (err) {
      setStatusNotice(
        err instanceof Error
          ? err.message
          : "Could not extract livestream highlights."
      );
    } finally {
      setExtractingClips(false);
    }
  };

  const handleApplyClipStyle = async (style: CaptionStyle) => {
    if (!activeClip || !onSwitchClipStyle || switchingStyle) return;
    setSwitchingStyle(style);
    setStatusNotice(null);
    try {
      await onSwitchClipStyle(activeClip.rank, style);
      setPreviewCaptionStyle(style);
      setStatusNotice(`Re-rendered clip #${activeClip.rank} with ${style.toUpperCase()} on-screen hook.`);
    } catch (err) {
      setStatusNotice(
        err instanceof Error ? err.message : "Could not re-render clip style."
      );
    } finally {
      setSwitchingStyle(null);
    }
  };

  const canGenerateFromIdle =
    canApproveAndPublish && (photoCount >= 4 || videoCount >= 1);

  // Empty Studio View (when Studio tab is clicked before any moment is generated)
  if (isEmptyStudio) {
    return (
      <div className="mx-auto max-w-lg py-10 text-center">
        <div className="rounded-[22px] border border-ink/[0.09] bg-surface p-6 sm:p-8">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-well border border-ink/[0.08] text-accent">
            <Sparkles className="h-6 w-6" />
          </div>
          <h1 className="mt-5 font-brand-bricolage text-2xl sm:text-3xl font-bold tracking-[-0.03em] text-ink">
            RUSH AI Studio
          </h1>
          <p className="mt-2 text-[14px] leading-relaxed text-ink-2">
            {batch.assets.length > 0
              ? `${batch.assets.length} files (${photoCount} photos · ${videoCount} videos) are loaded for ${batch.artist_name}. Launch RUSH AI to cull photos, cut a 9:16 Reel, apply Brand DNA, and export a ready-to-post ZIP.`
              : "Drop a photo burst (4+ photos), a video/live clip, or select a moment from the Live Crew Inbox to generate a Brand DNA social package."}
          </p>
          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
            {canGenerateFromIdle && (
              <button
                type="button"
                onClick={onRetryProcess}
                className="inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-[13.5px] font-semibold text-on-accent hover:bg-accent-hover"
              >
                <Sparkles className="h-4 w-4" />
                <span>Generate with RUSH AI</span>
              </button>
            )}
            <button
              type="button"
              onClick={onBackToUpload}
              className="inline-flex items-center gap-2 rounded-full border border-ink/[0.12] bg-well px-5 py-3 text-[13.5px] font-medium text-ink hover:border-ink/[0.22]"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Go to Ingest &amp; Live Inbox</span>
            </button>
          </div>
        </div>
      </div>
    );
  }

  const modeBadgeText =
    pipelineMode === "photo_only"
      ? "Photo Burst → Carousel"
      : pipelineMode === "video_only"
      ? "Live & Video → TikTok Reel"
      : "Full Package (Carousel + Reel)";

  return (
    <div className="w-full pt-4 pb-24">
      {/* Top Bar: Live Stopwatch + Manual Comparison + Stepper */}
      <div className="mb-8 rounded-[24px] border border-ink/[0.08] bg-surface p-5 sm:p-6">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-4">
            <div className="flex items-center gap-3 rounded-2xl border border-ink/[0.08] bg-well px-4 py-3 text-ink">
              <div className="relative flex h-9 w-9 items-center justify-center rounded-full bg-white/10">
                {isProcessing ? (
                  <Loader2 className="h-4 w-4 animate-spin text-white" />
                ) : (
                  <Timer className="h-4 w-4 text-white" />
                )}
                {isProcessing && (
                  <span
                    className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full animate-pulse"
                    style={{ backgroundColor: brand.primary_color }}
                  />
                )}
              </div>
              <div>
                <div className="text-[11px] uppercase tracking-[0.08em] text-white/60">
                  {isProcessing ? "Live Stopwatch" : "Total RUSH Time"}
                </div>
                <div className="font-brand-bricolage text-2xl font-bold tabular-nums leading-tight">
                  {formatTimer(displayTimeSec)}
                </div>
              </div>
            </div>

            <div className="rounded-2xl bg-well px-4 py-3">
              <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-[0.06em] text-ink-2">
                <Clock className="h-3.5 w-3.5" />
                <span>vs. Manual workflow (~45 min)</span>
              </div>
              <div className="mt-0.5 flex flex-wrap items-baseline gap-2">
                <span className="font-brand-bricolage text-lg font-bold tabular-nums text-ink">
                  {isReady ? `${speedupX}× faster` : "Target: 15–35s"}
                </span>
                <span className="text-[12px] text-ink-2">
                  · {modeBadgeText}
                </span>
              </div>
            </div>
          </div>

          {/* 4-Step Pipeline Stepper */}
          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            {STEPS.map((step, idx) => {
              const done =
                isReady || (isProcessing && idx < currentStepIdx);
              const active = isProcessing && idx === currentStepIdx;
              const isFinal = idx === STEPS.length - 1;
              return (
                <React.Fragment key={step.id}>
                  <div
                    className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[12px] font-medium transition-colors ${
                      done && isFinal
                        ? "bg-accent text-on-accent font-semibold"
                        : done
                        ? "bg-elevated text-ink"
                        : active
                        ? "bg-accent/25 text-ink"
                        : "bg-well text-ink-2"
                    }`}
                  >
                    {done ? (
                      <Check className="h-3 w-3" />
                    ) : active ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <span className="text-[10.5px] tabular-nums">
                        {idx + 1}
                      </span>
                    )}
                    <span>{step.label}</span>
                  </div>
                  {idx < STEPS.length - 1 && (
                    <span className="hidden sm:inline text-ink/20">→</span>
                  )}
                </React.Fragment>
              );
            })}
          </div>
        </div>

        {/* Calibrated AI Engine Telemetry Strip */}
        {(aiMeta || aiStatus) && (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-ink/[0.07] pt-3.5 text-[11.5px]">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.1] bg-well px-3 py-1 font-medium text-ink">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  aiMeta?.ai_fallback ? "bg-amber-400" : "bg-emerald-400"
                }`}
              />
              <span>
                {aiMeta?.ai_fallback
                  ? "Local Resilient Fallback"
                  : `${aiMeta?.model ?? aiStatus?.model ?? "gemini-3.8-flash"}${
                      (aiMeta?.vertex_ai ?? aiStatus?.vertex_ai) ? " · Vertex AI" : ""
                    }`}
              </span>
            </span>

            {aiMeta?.calibrated && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-accent/18 px-3 py-1 font-semibold text-accent-soft">
                <Sparkles className="h-3 w-3" />
                <span>{aiMeta.calibration_profile}</span>
              </span>
            )}

            {aiMeta && aiMeta.burst_stats.total_photos > 0 && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.08] bg-well px-3 py-1 text-ink-soft tabular-nums">
                <span>
                  Burst Prefilter: {aiMeta.burst_stats.total_photos} →{" "}
                  {aiMeta.burst_stats.selected_count} selected
                  {aiMeta.burst_stats.duplicates_collapsed > 0
                    ? ` · ${aiMeta.burst_stats.duplicates_collapsed} dupes`
                    : ""}
                  {aiMeta.burst_stats.quality_rejected > 0
                    ? ` · ${aiMeta.burst_stats.quality_rejected} blur/exp`
                    : ""}
                </span>
              </span>
            )}

            {aiMeta?.hype_windows_used && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.08] bg-well px-3 py-1 text-ink-soft">
                <Volume2 className="h-3 w-3 text-accent" />
                <span>Audio Hype Windows</span>
              </span>
            )}
          </div>
        )}

        {/* Read-Only Role Preview Notice */}
        {!canApproveAndPublish && (
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-ink/[0.08] bg-well px-3.5 py-2 text-[12px] text-ink-soft">
            <Shield className="h-3.5 w-3.5 text-accent" />
            <span>
              Studio Preview Mode — you can inspect Before/After results, Reel playback, and download the ZIP. Social Media Manager / Organizer approves and publishes to For You.
            </span>
          </div>
        )}

        {!isBackendLive && (
          <div className="mt-4 flex items-center justify-between rounded-xl bg-well px-3.5 py-2 text-[12px] text-ink-2">
            <span>
              Offline preview mode (FastAPI backend on{" "}
              <code className="font-mono text-ink">:8000</code> not
              detected).
            </span>
          </div>
        )}

        {momentStatus === "error" && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/35 bg-rose-950/60 px-4 py-3 text-[13px] text-rose-200">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
              <span>
                {errorMessage ||
                  "An error occurred while processing the AI package."}
              </span>
            </div>
            {canApproveAndPublish && (
              <button
                type="button"
                onClick={onRetryProcess}
                className="inline-flex items-center gap-1.5 rounded-full bg-rose-600 px-3.5 py-1.5 text-[12px] font-medium text-white hover:bg-rose-700"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry
              </button>
            )}
          </div>
        )}
      </div>

      {/* Main 2-Column Control Room */}
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start lg:gap-10">
        {/* LEFT COLUMN (5 cols): Mode-aware Reel 9:16 + Swipeable 4:5 Carousel w/ Before-After + Rejected Drawer */}
        <div className="lg:col-span-5 space-y-5">
          {/* Mode-Aware Format Switcher */}
          {pipelineMode === "full" ? (
            <div className="inline-flex w-full rounded-full border border-ink/[0.08] bg-surface p-1">
              <button
                type="button"
                onClick={() => setFormat("reel")}
                className={`flex flex-1 items-center justify-center gap-2 rounded-full px-4 py-2 text-[13px] font-medium transition-all ${
                  effectiveFormat === "reel"
                    ? "bg-ink text-canvas"
                    : "text-ink-2 hover:text-ink"
                }`}
              >
                <Film className="h-3.5 w-3.5" />
                <span>
                  Reel 9:16 ({aiPackage?.reel_edl?.target_duration_sec ?? 17}s)
                </span>
              </button>
              <button
                type="button"
                onClick={() => setFormat("carousel")}
                className={`flex flex-1 items-center justify-center gap-2 rounded-full px-4 py-2 text-[13px] font-medium transition-all ${
                  effectiveFormat === "carousel"
                    ? "bg-ink text-canvas"
                    : "text-ink-2 hover:text-ink"
                }`}
              >
                <Images className="h-3.5 w-3.5" />
                <span>
                  Carousel 4:5 (
                  {selectedPhotos.length ||
                    renderedPackage?.carousel_urls?.length ||
                    4}
                  )
                </span>
              </button>
            </div>
          ) : (
            <div className="flex items-center justify-between rounded-2xl border border-ink/[0.08] bg-surface px-4 py-2.5 text-[13px] font-medium text-ink">
              <span className="inline-flex items-center gap-2">
                {pipelineMode === "photo_only" ? (
                  <Images className="h-4 w-4 text-accent" />
                ) : (
                  <Film className="h-4 w-4 text-accent" />
                )}
                <span>{modeBadgeText}</span>
              </span>
              <span className="rounded-full bg-well px-2.5 py-0.5 text-[11px] text-ink-2">
                {pipelineMode === "photo_only"
                  ? `${selectedPhotos.length || renderedPackage?.carousel_urls?.length || 4} slides · 4:5`
                  : `${aiPackage?.reel_edl?.target_duration_sec ?? 17}s · 9:16`}
              </span>
            </div>
          )}

          {isProcessing ? (
            <div className="relative flex aspect-[4/5] w-full flex-col items-center justify-center overflow-hidden rounded-[26px] bg-well p-8 text-center text-white shadow-[0_24px_60px_rgba(0,0,0,0.14)]">
              <Loader2 className="h-8 w-8 animate-spin text-accent" />
              <div className="mt-4 font-brand-bricolage text-xl font-semibold">
                {momentStatus === "uploading" && "Preparing assets..."}
                {momentStatus === "analyzing_ai" &&
                  "Gemini is analyzing photos & clips..."}
                {momentStatus === "rendering_media" &&
                  "Rendering Brand DNA package..."}
              </div>
              <p className="mt-2 max-w-xs text-[13px] text-white/65">
                AI culling, smart cropping, Brand DNA grading, and ZIP export
                are running in parallel.
              </p>
            </div>
          ) : effectiveFormat === "reel" ? (
            /* REEL 9:16 VIEW */
            <div className="space-y-4">
              <div className="relative mx-auto aspect-[9/16] max-h-[540px] w-full max-w-[320px] overflow-hidden rounded-[26px] bg-well shadow-[0_24px_60px_rgba(0,0,0,0.16)]">
                {isPlayableReel ? (
                  <video
                    key={reelSrc}
                    src={reelSrc}
                    poster={coverPreviewUrl || undefined}
                    controls
                    playsInline
                    className="h-full w-full bg-black object-contain"
                  />
                ) : (
                  <>
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={coverPreviewUrl}
                      alt={headline}
                      className="h-full w-full object-cover"
                      style={{ filter: activePreset.cssFilter }}
                    />
                    <div
                      className="pointer-events-none absolute inset-0"
                      style={{ background: activePreset.overlayGradient }}
                    />
                    <div className="absolute left-4 top-4 rounded-full bg-black/50 px-3 py-1.5 backdrop-blur-md">
                      <FestivalMark brand={brand} size="sm" inverted />
                    </div>
                    <div className="absolute right-4 top-4 rounded-full bg-black/55 px-2.5 py-1 text-[11px] font-medium text-white backdrop-blur-md">
                      9:16 · {aiPackage?.reel_edl?.target_duration_sec ?? 17}s
                    </div>
                    <div className="absolute inset-x-5 bottom-6">
                      <div className="inline-flex items-center gap-1.5 rounded-full bg-black/55 px-3 py-1 text-[11px] font-medium uppercase tracking-[0.06em] text-white/90 backdrop-blur-md">
                        <span
                          className="h-1.5 w-1.5 rounded-full"
                          style={{ backgroundColor: brand.primary_color }}
                        />
                        {batch.artist_name} · {batch.stage_name}
                      </div>
                      <div
                        className={`mt-2.5 text-2xl font-bold uppercase tracking-[-0.02em] text-white ${getBrandFontClass(
                          brand.font_family
                        )}`}
                      >
                        {headline}
                      </div>
                    </div>
                  </>
                )}
              </div>

              {/* AI-Chosen EDL Segments */}
              {edlSegments.length > 0 && (
                <div className="rounded-[22px] border border-ink/[0.08] bg-surface p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <span className="text-[12.5px] font-semibold text-ink">
                      AI-Selected Segments (Reel EDL)
                    </span>
                    <span className="text-[11.5px] tabular-nums text-ink-2">
                      {edlSegments.length} cuts ·{" "}
                      {aiPackage?.reel_edl?.target_duration_sec ?? 17}s
                    </span>
                  </div>
                  <div className="space-y-2">
                    {edlSegments.map((seg, i) => (
                      <div
                        key={`${seg.file_id}-${seg.start_sec}-${i}`}
                        className="rounded-xl bg-well px-3.5 py-2.5"
                      >
                        <div className="flex items-center justify-between gap-2 text-[11.5px]">
                          <div className="flex items-center gap-2 min-w-0">
                            <span className="font-brand-bricolage font-semibold tabular-nums text-ink">
                              0{i + 1}
                            </span>
                            <span className="rounded-full bg-surface px-2 py-0.5 text-[10.5px] font-medium text-ink border border-ink/[0.07]">
                              {seg.source === "livestream"
                                ? "Livestream"
                                : "Videographer"}
                            </span>
                            <span className="truncate font-mono text-[11px] text-ink-2">
                              {seg.file_id}
                            </span>
                          </div>
                          <span className="shrink-0 font-mono text-[11px] font-medium tabular-nums text-ink">
                            {formatTimeRange(seg.start_sec, seg.end_sec)}
                          </span>
                        </div>
                        <p className="mt-1 text-[12px] text-ink-soft">
                          {seg.reason}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Livestream Viral Highlights (Multi-Clip AI + 3 Caption Styles) */}
              {videoCount > 0 && (
                <div className="rounded-[22px] border border-ink/[0.09] bg-surface p-4 space-y-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Radio className="h-4 w-4 text-accent" />
                      <div>
                        <div className="text-[13px] font-semibold text-ink">
                          Livestream Viral Clips AI
                        </div>
                        <div className="text-[11px] text-ink-2">
                          Stereo crowd audio scan · phrase-cut · 3 caption styles
                        </div>
                      </div>
                    </div>

                    {canApproveAndPublish && (
                      <button
                        type="button"
                        disabled={!canExtractLivestreamClips || extractingClips}
                        onClick={handleExtractClips}
                        className="inline-flex items-center gap-1.5 rounded-full bg-accent px-3.5 py-1.5 text-[11.5px] font-semibold text-on-accent hover:bg-accent-hover disabled:opacity-40"
                        title={
                          canExtractLivestreamClips
                            ? "Scan full livestream for up to 5 standalone viral clips"
                            : "Requires a video or livestream clip of at least 19 seconds"
                        }
                      >
                        {extractingClips ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Wand2 className="h-3.5 w-3.5" />
                        )}
                        <span>
                          {extractingClips
                            ? "Scanning audio..."
                            : livestreamClips.length > 0
                            ? "Re-scan clips"
                            : "Extract Viral Clips"}
                        </span>
                      </button>
                    )}
                  </div>

                  {!canExtractLivestreamClips && livestreamClips.length === 0 && (
                    <p className="rounded-xl bg-well px-3 py-2 text-[11.5px] text-ink-2">
                      Upload a livestream or stage video ≥ 19s to auto-extract standalone viral drops &amp; crowd singalongs with Hype / Funny / Emotional hooks.
                    </p>
                  )}

                  {activeClip && (
                    <div className="space-y-3">
                      {/* Clip Selector Tabs */}
                      {livestreamClips.length > 1 && (
                        <div className="no-scrollbar flex gap-1.5 overflow-x-auto pb-0.5">
                          {livestreamClips.map((clip, idx) => {
                            const selected = idx === safeClipIdx;
                            return (
                              <button
                                key={`${clip.rank}-${clip.file}`}
                                type="button"
                                onClick={() => {
                                  setActiveClipIdx(idx);
                                  setPreviewCaptionStyle(clip.shown_caption);
                                }}
                                className={`shrink-0 rounded-full px-3 py-1 text-[11px] font-medium transition-colors ${
                                  selected
                                    ? "bg-ink text-canvas"
                                    : "bg-well text-ink-2 hover:text-ink"
                                }`}
                              >
                                #{clip.rank} {clip.moment_type.replace("_", " ").toUpperCase()} ·{" "}
                                {formatTimeRange(clip.start_sec, clip.end_sec)}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      {/* Active Viral Clip Video Player */}
                      <div className="relative mx-auto aspect-[9/16] max-h-[380px] w-full max-w-[225px] overflow-hidden rounded-2xl bg-black border border-ink/[0.1]">
                        <video
                          key={activeClip.clip_url}
                          src={resolveMediaUrl(activeClip.clip_url)}
                          controls
                          playsInline
                          className="h-full w-full object-contain"
                        />
                      </div>

                      {/* Clip Evidence & Phrase-Cut Metadata */}
                      <div className="rounded-xl bg-well p-3 space-y-1.5 text-[12px]">
                        <div className="flex flex-wrap items-center gap-1.5 text-[10.5px]">
                          <span className="rounded-full bg-accent/20 px-2 py-0.5 font-semibold uppercase text-accent-soft">
                            {activeClip.moment_type.replace("_", " ")}
                          </span>
                          <span className="rounded-full bg-surface px-2 py-0.5 font-medium text-ink border border-ink/[0.08]">
                            Crowd: {activeClip.crowd.replace("_", " ")}
                          </span>
                          <span className="font-mono text-ink-2 tabular-nums">
                            {formatTimeRange(activeClip.start_sec, activeClip.end_sec)}
                          </span>
                        </div>
                        <p className="text-ink">{activeClip.reason}</p>
                        <p className="text-[11px] text-ink-2">
                          Cut cue: {activeClip.ending_cue}
                        </p>
                      </div>

                      {/* 3-Style Caption Switcher (Hype / Funny / Emotional) */}
                      <div className="rounded-xl border border-ink/[0.08] bg-well p-3 space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold uppercase tracking-[0.05em] text-ink-2">
                            On-Screen Hook &amp; Caption Style
                          </span>
                          <div className="inline-flex rounded-full bg-surface p-0.5 border border-ink/[0.07]">
                            {(["hype", "funny", "emotional"] as CaptionStyle[]).map(
                              (styleKey) => {
                                const isSel = activeStyle === styleKey;
                                const isBurned = activeClip.shown_caption === styleKey;
                                return (
                                  <button
                                    key={styleKey}
                                    type="button"
                                    onClick={() => setPreviewCaptionStyle(styleKey)}
                                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium capitalize transition-colors ${
                                      isSel
                                        ? "bg-ink text-canvas"
                                        : "text-ink-2 hover:text-ink"
                                    }`}
                                  >
                                    {styleKey}
                                    {isBurned ? " ✓" : ""}
                                  </button>
                                );
                              }
                            )}
                          </div>
                        </div>

                        {activeClipCaptionObj && (
                          <div className="space-y-2">
                            <div className="rounded-lg bg-surface px-3 py-2 text-center font-brand-bricolage text-[13px] font-bold uppercase tracking-[0.04em] text-ink border border-ink/[0.07]">
                              {activeClipCaptionObj.on_screen.join(" / ")}
                            </div>
                            <p className="text-[12px] text-ink-soft">
                              {activeClipCaptionObj.post_description}
                            </p>
                            <div className="flex flex-wrap items-center gap-1.5 pt-1">
                              {canApproveAndPublish &&
                                activeStyle !== activeClip.shown_caption && (
                                  <button
                                    type="button"
                                    disabled={switchingStyle !== null}
                                    onClick={() => handleApplyClipStyle(activeStyle)}
                                    className="inline-flex items-center gap-1 rounded-full bg-accent px-3 py-1 text-[11px] font-semibold text-on-accent hover:bg-accent-hover disabled:opacity-40"
                                  >
                                    {switchingStyle === activeStyle && (
                                      <Loader2 className="h-3 w-3 animate-spin" />
                                    )}
                                    <span>Burn {activeStyle} onto video</span>
                                  </button>
                                )}
                              {canApproveAndPublish && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setHeadline(
                                      activeClipCaptionObj.on_screen.join(" ")
                                    );
                                    setCaption(activeClipCaptionObj.description);
                                    if (activeClipCaptionObj.hashtags.length > 0) {
                                      setHashtags(activeClipCaptionObj.hashtags);
                                    }
                                    setStatusNotice(
                                      `Loaded ${activeStyle.toUpperCase()} clip copy into the Post Editor.`
                                    );
                                  }}
                                  className="rounded-full border border-ink/[0.12] bg-surface px-3 py-1 text-[11px] font-medium text-ink hover:border-ink/[0.22]"
                                >
                                  Use in Post Caption
                                </button>
                              )}
                              {canApproveAndPublish && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    onPublishToForYou({
                                      headline:
                                        activeClipCaptionObj.on_screen.join(" "),
                                      caption: activeClipCaptionObj.description,
                                      hashtags:
                                        activeClipCaptionObj.hashtags.length > 0
                                          ? activeClipCaptionObj.hashtags
                                          : hashtags,
                                      format: "reel",
                                      image_url: coverPreviewUrl,
                                      media_url: resolveMediaUrl(activeClip.clip_url),
                                      turnaround_sec: Math.max(
                                        1,
                                        Math.round(displayTimeSec)
                                      ),
                                    })
                                  }
                                  className="rounded-full border border-ink/[0.12] bg-surface px-3 py-1 text-[11px] font-medium text-ink hover:border-ink/[0.22]"
                                >
                                  Publish Clip
                                </button>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            /* SWIPEABLE 4:5 CAROUSEL VIEW WITH BEFORE/AFTER COMPARE */
            <div className="space-y-4">
              {/* Before / After Comparison Toggle */}
              <div className="flex items-center justify-between gap-2 rounded-2xl border border-ink/[0.08] bg-surface p-1.5">
                <button
                  type="button"
                  onClick={() => setCompareMode("after")}
                  className={`flex flex-1 items-center justify-center gap-1.5 rounded-xl py-1.5 text-[11.5px] font-medium transition-colors ${
                    compareMode === "after"
                      ? "bg-ink text-canvas"
                      : "text-ink-2 hover:text-ink"
                  }`}
                >
                  <Sparkles className="h-3 w-3" />
                  <span>Brand DNA</span>
                </button>
                <button
                  type="button"
                  onClick={() => setCompareMode("before")}
                  className={`flex flex-1 items-center justify-center gap-1.5 rounded-xl py-1.5 text-[11.5px] font-medium transition-colors ${
                    compareMode === "before"
                      ? "bg-ink text-canvas"
                      : "text-ink-2 hover:text-ink"
                  }`}
                >
                  <Eye className="h-3 w-3" />
                  <span>Raw Original</span>
                </button>
                <button
                  type="button"
                  onClick={() => setCompareMode("split")}
                  className={`flex flex-1 items-center justify-center gap-1.5 rounded-xl py-1.5 text-[11.5px] font-medium transition-colors ${
                    compareMode === "split"
                      ? "bg-ink text-canvas"
                      : "text-ink-2 hover:text-ink"
                  }`}
                >
                  <Columns2 className="h-3 w-3" />
                  <span>Before / After</span>
                </button>
              </div>

              {compareMode === "split" ? (
                /* Side-by-Side Before / After Split */
                <div className="grid grid-cols-2 gap-2.5">
                  <div className="relative aspect-[4/5] overflow-hidden rounded-[22px] border border-ink/[0.09] bg-well">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={getRawSlideImageUrl(safeSlideIdx)}
                      alt="Raw original"
                      className="h-full w-full object-cover"
                    />
                    <span className="absolute left-3 top-3 rounded-full bg-black/75 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.06em] text-ink-soft backdrop-blur-md">
                      Before · Raw
                    </span>
                  </div>
                  <div className="relative aspect-[4/5] overflow-hidden rounded-[22px] border border-ink/[0.16] bg-well">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={getSlideImageUrl(safeSlideIdx)}
                      alt="Brand DNA rendered"
                      className="h-full w-full object-cover"
                      style={
                        hasServerRenderedCarousel
                          ? undefined
                          : { filter: activePreset.cssFilter }
                      }
                    />
                    <span className="absolute left-3 top-3 rounded-full bg-accent px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.06em] text-on-accent">
                      After · Brand DNA
                    </span>
                  </div>
                </div>
              ) : (
                <div className="relative aspect-[4/5] w-full overflow-hidden rounded-[26px] bg-well shadow-[0_24px_60px_rgba(0,0,0,0.14)]">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={
                      compareMode === "before"
                        ? getRawSlideImageUrl(safeSlideIdx)
                        : getSlideImageUrl(safeSlideIdx)
                    }
                    alt={currentSelected?.file_id ?? headline}
                    className="h-full w-full object-cover transition-all duration-300"
                    style={
                      compareMode === "before" || hasServerRenderedCarousel
                        ? undefined
                        : {
                            filter: activePreset.cssFilter,
                            objectPosition:
                              currentSelected?.crop_focus === "top"
                                ? "center top"
                                : currentSelected?.crop_focus === "left"
                                ? "left center"
                                : currentSelected?.crop_focus === "right"
                                ? "right center"
                                : "center center",
                          }
                    }
                  />

                  {compareMode === "before" && (
                    <div className="absolute left-4 top-4 rounded-full bg-black/70 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.06em] text-ink-soft backdrop-blur-md">
                      Before · Raw Original
                    </div>
                  )}

                  {compareMode === "after" && !hasServerRenderedCarousel && (
                    <>
                      <div
                        className="pointer-events-none absolute inset-0"
                        style={{ background: activePreset.overlayGradient }}
                      />
                      <div className="absolute left-4 top-4 rounded-full bg-black/45 px-3 py-1.5 backdrop-blur-md">
                        <FestivalMark brand={brand} size="sm" inverted />
                      </div>
                      {safeSlideIdx === 0 && (
                        <div className="absolute inset-x-5 bottom-6">
                          <div className="text-[11px] font-medium uppercase tracking-[0.08em] text-white/75">
                            {batch.stage_name} · {brand.name}
                          </div>
                          <div
                            className={`mt-1 text-2xl font-bold uppercase tracking-[-0.02em] text-white ${getBrandFontClass(
                              brand.font_family
                            )}`}
                          >
                            {headline}
                          </div>
                        </div>
                      )}
                    </>
                  )}

                  {/* Slide Badge */}
                  <div className="absolute right-4 top-4 flex items-center gap-1.5 rounded-full bg-black/60 px-3 py-1 text-[11px] font-medium text-white backdrop-blur-md">
                    <span>
                      {safeSlideIdx + 1}/{Math.max(selectedPhotos.length, 1)}
                    </span>
                    {currentSelected && (
                      <>
                        <span className="text-white/40">·</span>
                        <span className="uppercase">{currentSelected.role}</span>
                        <span className="text-white/40">·</span>
                        <span className="tabular-nums">
                          {currentSelected.score}
                        </span>
                      </>
                    )}
                  </div>

                  {/* Rerendering Overlay */}
                  {rerendering && (
                    <div className="absolute inset-0 flex items-center justify-center bg-black/50 backdrop-blur-xs">
                      <div className="inline-flex items-center gap-2 rounded-full bg-surface px-4 py-2 text-[12.5px] font-medium text-ink">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Re-rendering carousel...
                      </div>
                    </div>
                  )}

                  {/* Prev / Next Arrows */}
                  {selectedPhotos.length > 1 && (
                    <>
                      <button
                        type="button"
                        onClick={() =>
                          setActiveSlideIdx((i) =>
                            i > 0 ? i - 1 : selectedPhotos.length - 1
                          )
                        }
                        className="absolute left-3 top-1/2 -translate-y-1/2 flex h-9 w-9 items-center justify-center rounded-full bg-black/50 text-white backdrop-blur-md hover:bg-black/75"
                        aria-label="Previous slide"
                      >
                        <ChevronLeft className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setActiveSlideIdx((i) =>
                            i < selectedPhotos.length - 1 ? i + 1 : 0
                          )
                        }
                        className="absolute right-3 top-1/2 -translate-y-1/2 flex h-9 w-9 items-center justify-center rounded-full bg-black/50 text-white backdrop-blur-md hover:bg-black/75"
                        aria-label="Next slide"
                      >
                        <ChevronRight className="h-4 w-4" />
                      </button>
                    </>
                  )}
                </div>
              )}

              {/* Active Slide AI Reason + Reorder Controls */}
              {currentSelected && (
                <div className="rounded-2xl border border-ink/[0.08] bg-surface px-4 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11.5px] font-medium uppercase tracking-[0.05em] text-ink-2">
                      AI Selection Note · crop: {currentSelected.crop_focus}
                    </span>
                    {canApproveAndPublish && (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          disabled={safeSlideIdx === 0 || rerendering}
                          onClick={() => handleMoveSlide(safeSlideIdx, -1)}
                          className="rounded-full border border-ink/[0.09] px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-ink/[0.06] disabled:opacity-35"
                          title="Move left"
                        >
                          ← Move
                        </button>
                        <button
                          type="button"
                          disabled={
                            safeSlideIdx >= selectedPhotos.length - 1 ||
                            rerendering
                          }
                          onClick={() => handleMoveSlide(safeSlideIdx, 1)}
                          className="rounded-full border border-ink/[0.09] px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-ink/[0.06] disabled:opacity-35"
                          title="Move right"
                        >
                          Move →
                        </button>
                      </div>
                    )}
                  </div>
                  <p className="mt-1 text-[13px] text-ink">
                    {currentSelected.reason}
                  </p>
                </div>
              )}

              {/* Thumbnail Strip */}
              {selectedPhotos.length > 0 && (
                <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
                  {selectedPhotos.map((sp, idx) => {
                    const active = idx === safeSlideIdx;
                    return (
                      <button
                        key={sp.file_id}
                        type="button"
                        onClick={() => setActiveSlideIdx(idx)}
                        className={`relative h-20 w-16 shrink-0 overflow-hidden rounded-xl transition-all ${
                          active
                            ? "ring-2 ring-accent ring-offset-2 ring-offset-well"
                            : "opacity-70 hover:opacity-100"
                        }`}
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={getSlideImageUrl(idx)}
                          alt={sp.file_id}
                          className="h-full w-full object-cover"
                        />
                        <span className="absolute left-1 top-1 rounded-full bg-black/65 px-1.5 py-0.5 text-[10px] font-semibold tabular-nums text-white">
                          {idx + 1}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Rejected Photos Drawer */}
              <div className="overflow-hidden rounded-[22px] border border-ink/[0.09] bg-surface">
                <button
                  type="button"
                  onClick={() => setRejectedDrawerOpen((v) => !v)}
                  className="flex w-full items-center justify-between px-4 py-3.5 text-left hover:bg-ink/[0.03]"
                >
                  <div className="flex items-center gap-2">
                    <ArrowUpDown className="h-3.5 w-3.5 text-ink-2" />
                    <span className="text-[13px] font-semibold text-ink">
                      Rejected by AI ({rejectedPhotos.length})
                    </span>
                  </div>
                  <span className="text-[12px] text-ink-2">
                    {rejectedDrawerOpen ? "Hide" : "Inspect & swap"}
                  </span>
                </button>

                {rejectedDrawerOpen && (
                  <div className="border-t border-ink/[0.07] p-3.5 space-y-2.5">
                    {rejectedPhotos.length === 0 ? (
                      <p className="text-[12.5px] text-ink-2">
                        No rejected photos in this batch.
                      </p>
                    ) : (
                      rejectedPhotos.map((rej) => (
                        <div
                          key={rej.file_id}
                          className="flex items-center gap-3 rounded-xl bg-well p-2.5"
                        >
                          <div className="h-14 w-12 shrink-0 overflow-hidden rounded-lg bg-well">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img
                              src={getRejectedImageUrl(rej.file_id)}
                              alt={rej.file_id}
                              className="h-full w-full object-cover opacity-80"
                            />
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <span className="truncate text-[12px] font-medium text-ink">
                                {rej.file_id}
                              </span>
                              <span className="rounded-full bg-ink/[0.09] px-2 py-0.5 text-[10.5px] tabular-nums text-ink-2">
                                score {rej.score}
                              </span>
                            </div>
                            <p className="mt-0.5 text-[11.5px] text-ink-2">
                              {rej.reason}
                            </p>
                          </div>
                          {canApproveAndPublish && (
                            <button
                              type="button"
                              disabled={rerendering}
                              onClick={() => handleSwapRejected(rej.file_id)}
                              className="shrink-0 rounded-full bg-accent px-3 py-1.5 text-[11.5px] font-semibold text-on-accent hover:bg-accent-hover disabled:opacity-40"
                            >
                              Swap #{safeSlideIdx + 1}
                            </button>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* RIGHT COLUMN (7 cols): Copy Editor, Regenerate AI, Download ZIP & Publish */}
        <div className="lg:col-span-7 space-y-6">
          <div>
            <h1 className="font-brand-bricolage text-3xl font-bold tracking-[-0.03em] text-ink">
              Review &amp; Export
            </h1>
            <p className="mt-1 text-[14px] text-ink-2">
              Review the AI-assembled package for{" "}
              <strong className="text-ink">{batch.artist_name}</strong> at{" "}
              <strong className="text-ink">{batch.stage_name}</strong>,
              fine-tune copy, then publish or export the complete ZIP.
            </p>
          </div>

          {statusNotice && (
            <div className="flex items-center justify-between rounded-2xl bg-surface border border-ink/[0.09] px-4 py-2.5 text-[12.5px] text-ink">
              <span>{statusNotice}</span>
              <button
                type="button"
                onClick={() => setStatusNotice(null)}
                className="text-ink-2 hover:text-ink"
                aria-label="Dismiss notice"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          {/* Editorial Copy Card */}
          <div className="rounded-[26px] border border-ink/[0.09] bg-surface p-6 space-y-5">
            {/* Cover Headline */}
            <div>
              <div className="flex items-center justify-between">
                <label
                  htmlFor="pub-headline"
                  className="block text-[13px] font-medium text-ink"
                >
                  Cover Headline (2–4 words)
                </label>
                {canApproveAndPublish && selectedPhotos.length > 0 && (
                  <button
                    type="button"
                    disabled={rerendering || isProcessing}
                    onClick={() =>
                      triggerRerender(
                        selectedPhotos.map((p) => p.file_id),
                        headline
                      )
                    }
                    className="text-[12px] font-medium text-accent-soft hover:text-ink disabled:opacity-40"
                  >
                    Apply to cover
                  </button>
                )}
              </div>
              <input
                id="pub-headline"
                type="text"
                readOnly={!canApproveAndPublish}
                value={headline}
                onChange={(e) => setHeadline(e.target.value)}
                className="mt-1.5 w-full rounded-2xl border border-ink/[0.09] bg-well px-4 py-2.5 text-[14.5px] font-semibold uppercase tracking-[-0.01em] text-ink focus:border-accent focus:bg-surface focus:outline-none"
              />
            </div>

            {/* Caption */}
            <div>
              <label
                htmlFor="pub-caption"
                className="block text-[13px] font-medium text-ink"
              >
                Post Caption
              </label>
              <textarea
                id="pub-caption"
                rows={3}
                readOnly={!canApproveAndPublish}
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
                className="mt-1.5 w-full rounded-2xl border border-ink/[0.09] bg-well px-4 py-3 text-[14px] leading-relaxed text-ink focus:border-accent focus:bg-surface focus:outline-none"
              />

              {variants.length > 0 && (
                <div className="mt-2.5 space-y-1.5">
                  <span className="text-[11.5px] font-medium text-ink-2">
                    AI alternate captions {canApproveAndPublish ? "(click to apply)" : ""}:
                  </span>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {variants.map((variant, idx) => (
                      <button
                        key={idx}
                        type="button"
                        disabled={!canApproveAndPublish}
                        onClick={() => canApproveAndPublish && setCaption(variant)}
                        className="rounded-xl border border-ink/[0.08] bg-surface px-3 py-2 text-left text-[12px] leading-snug text-ink-soft transition-colors hover:border-ink/[0.22] hover:bg-elevated hover:text-ink disabled:opacity-60"
                      >
                        <span className="block text-[10.5px] font-semibold uppercase tracking-[0.05em] text-ink-2">
                          Option {idx + 1}
                        </span>
                        <span className="mt-0.5 line-clamp-2 block">
                          {variant}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Regenerate Copy Prompt Bar */}
            {canApproveAndPublish && (
              <div className="rounded-2xl bg-well p-3.5 space-y-2.5">
                <div className="flex items-center gap-1.5 text-[12px] font-medium text-ink">
                  <Sparkles className="h-3.5 w-3.5 text-accent" />
                  <span>Ask AI for another take (~1.5s)</span>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={regenInstruction}
                    onChange={(e) => setRegenInstruction(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleRegenerate();
                      }
                    }}
                    placeholder="e.g. Shorter, focus on crowd energy..."
                    className="flex-1 rounded-full bg-surface border border-ink/[0.09] px-4 py-2 text-[13px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={regenerating || !regenInstruction.trim()}
                    onClick={() => handleRegenerate()}
                    className="inline-flex items-center gap-1.5 rounded-full bg-accent px-4 py-2 text-[12.5px] font-semibold text-on-accent hover:bg-accent-hover disabled:opacity-35"
                  >
                    {regenerating ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Sparkles className="h-3.5 w-3.5" />
                    )}
                    <span>Regenerate</span>
                  </button>
                </div>
                <div className="no-scrollbar flex flex-wrap gap-1.5">
                  {QUICK_COPY_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      disabled={regenerating}
                      onClick={() => handleRegenerate(prompt)}
                      className="rounded-full bg-surface/85 border border-ink/[0.07] px-2.5 py-1 text-[11px] text-ink-2 hover:bg-elevated hover:text-ink"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Editable Hashtags */}
            <div>
              <span className="block text-[12.5px] font-medium text-ink">
                Hashtags
              </span>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {hashtags.map((tag) => (
                  <span
                    key={tag}
                    className="inline-flex items-center gap-1.5 rounded-full bg-well border border-ink/[0.07] px-3 py-1 text-[12px] text-ink"
                  >
                    {tag}
                    {canApproveAndPublish && (
                      <button
                        type="button"
                        onClick={() =>
                          setHashtags(hashtags.filter((t) => t !== tag))
                        }
                        className="text-ink-2 hover:text-ink"
                        aria-label={`Remove ${tag}`}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    )}
                  </span>
                ))}
                {canApproveAndPublish && (
                  <div className="inline-flex items-center gap-1 rounded-full border border-dashed border-ink/[0.16] px-2.5 py-1">
                    <Plus className="h-3 w-3 text-ink-2" />
                    <input
                      type="text"
                      value={hashtagDraft}
                      onChange={(e) => setHashtagDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          handleAddHashtag();
                        }
                      }}
                      placeholder="add tag"
                      className="w-20 bg-transparent text-[12px] text-ink placeholder-ink-2 focus:outline-none"
                    />
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Bottom Export & Publish Actions */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <button
              type="button"
              onClick={onBackToUpload}
              className="inline-flex items-center gap-2 rounded-full border border-ink/[0.12] bg-surface px-5 py-3 text-[13.5px] font-medium text-ink hover:bg-ink/[0.05]"
            >
              <ArrowLeft className="h-4 w-4" />
              Back to Media
            </button>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                disabled={isProcessing}
                onClick={handleDownloadZip}
                className="inline-flex items-center gap-2 rounded-full border border-ink/[0.14] bg-surface px-5 py-3 text-[13.5px] font-medium text-ink transition-colors hover:bg-ink/[0.06] disabled:opacity-40"
              >
                <Download className="h-4 w-4" />
                <span>Download .ZIP</span>
              </button>

              {canApproveAndPublish && (
                <button
                  type="button"
                  disabled={isProcessing || !isReady}
                  onClick={() =>
                    onPublishToForYou({
                      headline: headline.trim() || batch.artist_name,
                      caption: caption.trim(),
                      hashtags,
                      format: effectiveFormat,
                      image_url: coverPreviewUrl,
                      media_url:
                        effectiveFormat === "reel" && reelSrc
                          ? reelSrc
                          : coverPreviewUrl,
                      turnaround_sec: Math.max(1, Math.round(displayTimeSec)),
                    })
                  }
                  className="group inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-[13.5px] font-semibold text-on-accent hover:bg-accent-hover transition-all active:scale-[0.98] disabled:opacity-40"
                >
                  <span>Publish to For You</span>
                  <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
