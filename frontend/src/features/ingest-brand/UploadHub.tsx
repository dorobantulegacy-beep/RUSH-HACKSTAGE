"use client";

import React, { useMemo, useRef, useState } from "react";
import {
  Upload,
  X,
  ArrowRight,
  Play,
  Plus,
  Loader2,
  MapPin,
  ArrowUpDown,
  Search,
  Camera,
  Video,
  Map as MapIcon,
  Clock,
  Check,
  Sparkles,
  RefreshCw,
  Radio,
  Images,
  Film,
  Layers,
  Inbox,
  ChevronDown,
  ChevronUp,
  AlertCircle,
  SlidersHorizontal,
} from "lucide-react";
import {
  AIStatusResponse,
  AssetSource,
  BrandProfile,
  FestivalMomentSummary,
  IngestAsset,
  MomentStatus,
  PipelineMode,
  TeamRole,
} from "@/types/contracts";
import { resolveMediaUrl } from "@/lib/api";
import { LiveMediaMap } from "@/features/ingest-brand/LiveMediaMap";

export interface UploadMetadataInput {
  creatorName?: string;
  creatorRole?: "photographer" | "videographer";
  locationLabel?: string;
}

type SortKey = "captured_desc" | "captured_asc" | "location" | "title";

interface UploadHubProps {
  brand: BrandProfile;
  artistName: string;
  onArtistNameChange: (v: string) => void;
  stageName: string;
  onStageNameChange: (v: string) => void;
  assets: IngestAsset[];
  uploadProgress: number | null;
  onUploadFiles: (files: File[], meta?: UploadMetadataInput) => void;
  onIngestYoutubeUrl?: (
    url: string,
    options?: {
      clipDurationSec?: number;
      creatorName?: string;
      locationLabel?: string;
    }
  ) => Promise<boolean>;
  isImportingYoutube?: boolean;
  onRemoveAsset: (fileId: string) => void;
  onClearAssets: () => void;
  onLoadDemoKit: () => void;
  onDispatchToPipeline: () => void;
  onAssignAssetLocation?: (
    fileId: string,
    lat: number,
    lng: number,
    zoneId?: string,
    locationLabel?: string
  ) => void;
  userRole?: TeamRole;
  userName?: string;
  canSeeVenueMap?: boolean;
  canApproveAndPublish?: boolean;
  isBackendLive?: boolean;
  moments?: FestivalMomentSummary[];
  activeMomentId?: string;
  onSelectMoment?: (moment: FestivalMomentSummary, openStudio?: boolean) => void;
  onNewMoment?: () => void;
  onRefreshMoments?: () => void;
  aiStatus?: AIStatusResponse | null;
}

function formatDuration(sec?: number): string {
  if (!sec) return "";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function formatShortTime(iso?: string | null): string | null {
  if (!iso) return null;
  const normalized = iso.includes("T") ? iso : iso.replace(" ", "T");
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return iso.slice(11, 16) || null;
  return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
}

function getStatusPill(status: MomentStatus): {
  label: string;
  classes: string;
  pulsing?: boolean;
} {
  switch (status) {
    case "ready":
      return {
        label: "Ready",
        classes: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
      };
    case "analyzing_ai":
      return {
        label: "AI Analysis",
        classes: "bg-amber-500/20 text-amber-300 border-amber-500/30",
        pulsing: true,
      };
    case "rendering_media":
      return {
        label: "Rendering",
        classes: "bg-amber-500/20 text-amber-300 border-amber-500/30",
        pulsing: true,
      };
    case "error":
      return {
        label: "Error",
        classes: "bg-rose-500/20 text-rose-300 border-rose-500/30",
      };
    default:
      return {
        label: "Inbox",
        classes: "bg-ink/[0.08] text-ink-soft border-ink/[0.1]",
      };
  }
}

export function UploadHub({
  brand,
  artistName,
  onArtistNameChange,
  stageName,
  onStageNameChange,
  assets,
  uploadProgress,
  onUploadFiles,
  onIngestYoutubeUrl,
  isImportingYoutube = false,
  onRemoveAsset,
  onClearAssets,
  onLoadDemoKit,
  onDispatchToPipeline,
  onAssignAssetLocation,
  userRole = "organizer",
  userName = "",
  canSeeVenueMap = false,
  canApproveAndPublish = true,
  isBackendLive = false,
  moments = [],
  activeMomentId = "",
  onSelectMoment,
  onNewMoment,
  onRefreshMoments,
  aiStatus,
}: UploadHubProps) {
  const [dragging, setDragging] = useState(false);
  const [filter, setFilter] = useState<"all" | AssetSource>("all");
  const [zoneFilter, setZoneFilter] = useState<string>("all");
  const [sortBy, setSortBy] = useState<SortKey>("captured_desc");
  const [searchQuery, setSearchQuery] = useState("");
  const [onlyGps, setOnlyGps] = useState(false);
  const [showMap, setShowMap] = useState(false);
  const [selectedMapAssetId, setSelectedMapAssetId] = useState<string | null>(
    null
  );
  const [preferredMode, setPreferredMode] = useState<PipelineMode>("full");
  const [handoffSent, setHandoffSent] = useState(false);

  const [creatorName, setCreatorName] = useState(userName);
  const [creatorRole, setCreatorRole] = useState<"photographer" | "videographer">(
    userRole === "videographer" ? "videographer" : "photographer"
  );
  const [locationLabel, setLocationLabel] = useState("");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [youtubeDurationSec, setYoutubeDurationSec] = useState<number>(90);

  const handleSubmitYoutube = async () => {
    if (!onIngestYoutubeUrl || !youtubeUrl.trim() || isImportingYoutube) return;
    const ok = await onIngestYoutubeUrl(youtubeUrl.trim(), {
      clipDurationSec: youtubeDurationSec,
      creatorName: creatorName.trim() || undefined,
      locationLabel: locationLabel.trim() || undefined,
    });
    if (ok) {
      setYoutubeUrl("");
    }
  };

  const fileInputRef = useRef<HTMLInputElement>(null);

  const photoCount = assets.filter((a) => a.media_type === "photo").length;
  const videoCount = assets.filter((a) => a.source === "videographer").length;
  const liveCount = assets.filter((a) => a.source === "livestream").length;
  const totalVideos = assets.filter((a) => a.media_type === "video").length;
  const gpsCount = assets.filter(
    (a) => typeof a.latitude === "number" && typeof a.longitude === "number"
  ).length;
  const exifGpsCount = assets.filter(
    (a) => a.location_source === "exif_gps"
  ).length;
  const isUploading = uploadProgress !== null;

  // Dynamic zone counts across current moment (synced 2-way with 2.5D Map)
  const zoneSummaryPills = useMemo(() => {
    const counts = new Map<string, { id: string; label: string; count: number }>();
    assets.forEach((a) => {
      const id = a.zone_id || (a.location_label ? a.location_label.toLowerCase() : "unlocated");
      const label =
        id === "unlocated"
          ? "Unlocated"
          : id === "off-site"
          ? "Off-site"
          : a.location_label || id;
      const existing = counts.get(id);
      if (existing) {
        existing.count += 1;
      } else {
        counts.set(id, { id, label, count: 1 });
      }
    });
    return Array.from(counts.values()).sort((a, b) => {
      const rank = (id: string) => (id === "unlocated" ? 2 : id === "off-site" ? 1 : 0);
      if (rank(a.id) !== rank(b.id)) return rank(a.id) - rank(b.id);
      return b.count - a.count;
    });
  }, [assets]);

  const detectedZoneNames = useMemo(
    () =>
      zoneSummaryPills
        .filter((z) => z.id !== "unlocated" && z.id !== "off-site")
        .map((z) => z.label),
    [zoneSummaryPills]
  );

  // Auto-detect real backend pipeline mode from uploaded assets
  const detectedMode: PipelineMode | null =
    photoCount >= 4 && totalVideos >= 1
      ? "full"
      : photoCount >= 4
      ? "photo_only"
      : totalVideos >= 1
      ? "video_only"
      : null;

  const canRunAi = detectedMode !== null && !isUploading && !isImportingYoutube;

  const detectedModeLabel =
    detectedMode === "full"
      ? "Full Package (Carousel + Reel)"
      : detectedMode === "photo_only"
      ? "Photo Burst → Carousel"
      : detectedMode === "video_only"
      ? "Live & Video → TikTok Reel"
      : preferredMode === "photo_only"
      ? `Add ${Math.max(1, 4 - photoCount)} more photo(s) for Carousel`
      : preferredMode === "video_only"
      ? "Drop 1+ video clip or paste a YouTube Live link for Reel"
      : "Drop 4+ photos and/or 1+ video clip (or YouTube Live)";

  const visibleAssets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const filtered = assets.filter((item) => {
      if (filter !== "all" && item.source !== filter) return false;
      if (zoneFilter !== "all") {
        const itemZone =
          item.zone_id ||
          (item.location_label ? item.location_label.toLowerCase() : "unlocated");
        if (itemZone !== zoneFilter) return false;
      }
      if (
        onlyGps &&
        (typeof item.latitude !== "number" || typeof item.longitude !== "number")
      ) {
        return false;
      }
      if (q) {
        const hay =
          `${item.title ?? ""} ${item.name} ${item.location_label ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const sorted = [...filtered];
    sorted.sort((a, b) => {
      if (sortBy === "captured_desc") {
        const ta = a.captured_at ?? a.uploaded_at ?? "";
        const tb = b.captured_at ?? b.uploaded_at ?? "";
        return tb.localeCompare(ta);
      }
      if (sortBy === "captured_asc") {
        const ta = a.captured_at ?? a.uploaded_at ?? "";
        const tb = b.captured_at ?? b.uploaded_at ?? "";
        return ta.localeCompare(tb);
      }
      if (sortBy === "location") {
        const la = (a.location_label ?? "zzzz").toLowerCase();
        const lb = (b.location_label ?? "zzzz").toLowerCase();
        return la.localeCompare(lb, "en");
      }
      const na = (a.title ?? a.name).toLowerCase();
      const nb = (b.title ?? b.name).toLowerCase();
      return na.localeCompare(nb, "en");
    });
    return sorted;
  }, [assets, filter, zoneFilter, onlyGps, searchQuery, sortBy]);

  const ingestMixedFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const rawPhotoRe = /\.(arw|dng|tif|tiff|bmp|heic|heif)$/i;
    const videoRe = /\.(mp4|mov|m4v|webm|mkv|avi)$/i;
    const isPhotoFile = (f: File) =>
      f.type.startsWith("image/") || rawPhotoRe.test(f.name);
    const isVideoFile = (f: File) =>
      f.type.startsWith("video/") || videoRe.test(f.name);
    const valid = Array.from(files).filter((f) => {
      if (preferredMode === "photo_only") return isPhotoFile(f);
      if (preferredMode === "video_only") return isVideoFile(f);
      return isPhotoFile(f) || isVideoFile(f);
    });
    if (valid.length > 0) {
      onUploadFiles(valid, {
        creatorName: creatorName.trim() || undefined,
        creatorRole,
        locationLabel: locationLabel.trim() || undefined,
      });
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    ingestMixedFiles(e.dataTransfer.files);
  };

  const modeAccept =
    preferredMode === "photo_only"
      ? "image/*,.arw,.dng,.tif,.tiff,.bmp"
      : preferredMode === "video_only"
      ? "video/*,.mp4,.mov,.m4v,.webm,.mkv"
      : "image/*,video/*,.arw,.dng,.tif,.tiff,.bmp";

  const isBeachPleaseCalibrated = Boolean(
    aiStatus?.photo_scorer?.loaded &&
      (brand.festival_id.toLowerCase().includes("beach") ||
        brand.name.toLowerCase().includes("beach"))
  );

  return (
    <div
      className="w-full pb-32"
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget.contains(e.relatedTarget as Node)) return;
        setDragging(false);
      }}
      onDrop={handleDrop}
    >
      <input
        ref={fileInputRef}
        type="file"
        accept={modeAccept}
        multiple
        className="hidden"
        onChange={(e) => ingestMixedFiles(e.target.files)}
      />

      {/* Moment Title Header */}
      <div className="pt-4 pb-5 sm:pt-7 sm:pb-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="flex-1 min-w-0">
            <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-ink-2">
              Current moment · click to rename
            </div>
            <input
              type="text"
              value={artistName}
              onChange={(e) => onArtistNameChange(e.target.value)}
              placeholder="Artist or stage moment name..."
              aria-label="Artist or stage moment name"
              className="-mx-2 w-full rounded-xl bg-transparent px-2 text-3xl sm:text-[40px] font-bold tracking-[-0.03em] text-ink placeholder-ink-2 transition-colors hover:bg-ink/[0.04] focus:bg-ink/[0.04] focus:outline-none"
            />
            <div className="mt-2 flex flex-wrap items-center gap-2 text-[14px] text-ink-2">
              <input
                type="text"
                value={stageName}
                onChange={(e) => onStageNameChange(e.target.value)}
                placeholder="Stage"
                aria-label="Stage"
                className="-mx-1 min-w-[5ch] rounded-md bg-transparent px-1 font-medium text-ink placeholder-ink-2 [field-sizing:content] transition-colors hover:bg-ink/[0.04] focus:bg-ink/[0.04] focus:outline-none"
              />
              <span className="text-ink/20">·</span>
              <span>{brand.name}</span>
              {activeMomentId && (
                <>
                  <span className="text-ink/20">·</span>
                  <span className="font-mono text-[11.5px] text-ink-2">
                    {activeMomentId}
                  </span>
                </>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {canSeeVenueMap && (
              <button
                type="button"
                onClick={() => setShowMap((v) => !v)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-2 text-[12.5px] font-medium transition-colors ${
                  showMap
                    ? "border-transparent bg-ink text-canvas"
                    : "border-ink/[0.12] bg-surface text-ink-soft hover:border-ink/[0.22] hover:text-ink"
                }`}
              >
                <MapIcon className={`h-3.5 w-3.5 ${showMap ? "text-canvas" : "text-accent"}`} />
                <span>{showMap ? "Hide 2.5D Map" : "2.5D Venue Map"}</span>
                {showMap ? (
                  <ChevronUp className="h-3.5 w-3.5" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" />
                )}
              </button>
            )}
            {onNewMoment && (
              <button
                type="button"
                onClick={onNewMoment}
                className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.12] bg-surface px-4 py-2 text-[13px] font-medium text-ink transition-colors hover:border-ink/[0.22] hover:bg-elevated"
              >
                <Plus className="h-3.5 w-3.5" />
                New moment
              </button>
            )}
            {assets.length > 0 && (
              <button
                type="button"
                onClick={onClearAssets}
                className="rounded-full px-3 py-2 text-[13px] text-ink-2 transition-colors hover:bg-ink/[0.06] hover:text-ink"
              >
                Clear batch
              </button>
            )}
          </div>
        </div>
      </div>

      {/* MAIN 2-COLUMN COMMAND DECK (Dropzone Left + Live Crew Inbox Right) */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12 lg:items-start">
        {/* LEFT COLUMN (7 cols): Mode Selector + Dropzone + Generate CTA */}
        <div className="lg:col-span-7 space-y-3.5">
          {/* Quick Mode Selector */}
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {(
              [
                {
                  id: "photo_only" as PipelineMode,
                  title: "Photo Burst → Carousel",
                  sub: "4+ photos · 4:5 Brand DNA",
                  icon: <Images className="h-3.5 w-3.5" />,
                },
                {
                  id: "video_only" as PipelineMode,
                  title: "Live & Video → TikTok Reel",
                  sub: "1+ clip · 9:16 Highlight",
                  icon: <Film className="h-3.5 w-3.5" />,
                },
                {
                  id: "full" as PipelineMode,
                  title: "Full Package",
                  sub: "4+ photos & 1+ video",
                  icon: <Layers className="h-3.5 w-3.5" />,
                },
              ] as const
            ).map((opt) => {
              const active = preferredMode === opt.id;
              const isAutoMatched = detectedMode === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setPreferredMode(opt.id)}
                  className={`flex flex-col items-start rounded-2xl border p-3 text-left transition-all ${
                    active
                      ? "border-ink bg-ink text-canvas"
                      : "border-ink/[0.08] bg-surface text-ink-2 hover:border-ink/[0.22] hover:text-ink"
                  }`}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 text-[12.5px] font-semibold ${
                        active ? "text-canvas" : "text-ink-soft"
                      }`}
                    >
                      <span className={active ? "text-canvas" : "text-accent"}>{opt.icon}</span>
                      <span>{opt.title}</span>
                    </span>
                    {isAutoMatched && (
                      <span
                        className={`rounded-full px-1.5 py-0.5 text-[9.5px] font-semibold uppercase tracking-[0.04em] ${
                          active
                            ? "bg-canvas/15 text-canvas"
                            : "bg-emerald-500/20 text-emerald-300"
                        }`}
                      >
                        Active
                      </span>
                    )}
                  </div>
                  <span
                    className={`mt-1 text-[11px] ${
                      active ? "text-canvas/70" : "text-ink-2"
                    }`}
                  >
                    {opt.sub}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Ingest Dropzone Card */}
          <div
            onClick={() => fileInputRef.current?.click()}
            className={`group relative cursor-pointer rounded-[22px] border transition-all duration-200 px-5 py-5 ${
              dragging
                ? "border-accent bg-surface scale-[0.995]"
                : "border-ink/[0.09] bg-surface hover:border-ink/[0.22] hover:bg-surface"
            }`}
          >
            <div className="flex flex-col items-center text-center sm:flex-row sm:items-center sm:justify-between sm:text-left gap-5">
              <div className="flex flex-col sm:flex-row items-center gap-4">
                <div className="flex h-13 w-13 shrink-0 items-center justify-center rounded-2xl bg-well border border-ink/[0.08] text-accent transition-transform duration-200 group-hover:scale-105">
                  <Upload className="h-5 w-5 stroke-[1.75]" />
                </div>
                <div>
                  <h2 className="text-lg sm:text-xl font-semibold tracking-[-0.02em] text-ink">
                    {assets.length > 0
                      ? `${assets.length} files loaded (${photoCount} photos · ${totalVideos} videos)`
                      : preferredMode === "photo_only"
                      ? "Drop raw stage photos here"
                      : preferredMode === "video_only"
                      ? "Drop video clips or paste a YouTube Live link"
                      : "Drop raw stage photos & clips here"}
                  </h2>
                  <p className="mt-1 text-[13px] text-ink-2">
                    {preferredMode === "photo_only"
                      ? "4–300 raw photos (JPG, PNG, Sony .ARW, HEIC) · EXIF GPS zone tagging & AI culling for 4:5 Carousel."
                      : preferredMode === "video_only"
                      ? "Upload MP4/MOV clips or import directly from YouTube Live below · AI hype scan for 9:16 TikTok Reel."
                      : "Up to 300 raw files (JPG, PNG, Sony .ARW, MP4/MOV) or YouTube Live · generates 4:5 Carousel + 9:16 Reel."}
                  </p>
                  {aiStatus && (
                    <div className="mt-2.5 flex flex-wrap items-center justify-center sm:justify-start gap-1.5">
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.1] bg-well px-2.5 py-0.5 text-[10.5px] font-medium text-ink">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                        {aiStatus.model}
                        {aiStatus.vertex_ai ? " · Vertex AI" : ""}
                      </span>
                      {isBeachPleaseCalibrated && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-accent/18 px-2.5 py-0.5 text-[10.5px] font-semibold text-accent-soft">
                          <Sparkles className="h-2.5 w-2.5" />
                          Beach, Please! Calibrated ({aiStatus.photo_scorer.fit_examples?.positive ?? 540} ref photos)
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </div>

              <div
                className="flex flex-wrap items-center justify-center gap-2 shrink-0"
                onClick={(e) => e.stopPropagation()}
              >
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="rounded-full border border-ink/[0.14] bg-well px-4 py-2.5 text-[13px] font-medium text-ink hover:border-ink/[0.22] hover:bg-elevated"
                >
                  {assets.length > 0
                    ? "+ Add files"
                    : preferredMode === "photo_only"
                    ? "Choose photos"
                    : preferredMode === "video_only"
                    ? "Choose videos"
                    : "Choose files"}
                </button>
                <button
                  type="button"
                  disabled={isUploading}
                  onClick={onLoadDemoKit}
                  className="rounded-full border border-ink/[0.1] bg-well px-4 py-2.5 text-[13px] font-medium text-ink-soft transition-colors hover:border-ink/[0.22] hover:text-ink disabled:opacity-40"
                >
                  Load demo kit
                </button>
              </div>
            </div>

            {/* YouTube Live / Stream URL Import Bar — ONLY in Video/Live or Full Package modes */}
            {onIngestYoutubeUrl && preferredMode !== "photo_only" && (
              <div
                className={`mt-5 rounded-2xl border p-3 transition-colors ${
                  preferredMode === "video_only"
                    ? "border-accent/45 bg-well"
                    : "border-ink/[0.08] bg-well/80"
                }`}
                onClick={(e) => e.stopPropagation()}
              >
                <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                  <div className="inline-flex shrink-0 items-center gap-1.5 px-1 text-[11.5px] font-semibold text-ink">
                    <Radio className="h-3.5 w-3.5 text-rose-400" />
                    <span>YouTube Live</span>
                  </div>
                  <input
                    type="url"
                    value={youtubeUrl}
                    onChange={(e) => setYoutubeUrl(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        void handleSubmitYoutube();
                      }
                    }}
                    disabled={isImportingYoutube}
                    placeholder="Paste YouTube Live or video URL (youtube.com/live/... or watch?v=...)"
                    aria-label="YouTube Live or video URL"
                    className="min-w-0 flex-1 rounded-full border border-ink/[0.09] bg-surface px-3.5 py-1.5 text-[12.5px] text-ink placeholder-ink-2 focus:border-accent/60 focus:outline-none disabled:opacity-50"
                  />
                  <div className="flex items-center gap-1.5 shrink-0">
                    <select
                      aria-label="YouTube capture window"
                      value={youtubeDurationSec}
                      onChange={(e) =>
                        setYoutubeDurationSec(Number(e.target.value))
                      }
                      disabled={isImportingYoutube}
                      className="rounded-full border border-ink/[0.09] bg-surface px-2.5 py-1.5 text-[11.5px] font-medium text-ink focus:outline-none"
                    >
                      <option value={60}>60s clip</option>
                      <option value={90}>90s clip</option>
                      <option value={180}>3 min</option>
                      <option value={300}>5 min</option>
                    </select>
                    <button
                      type="button"
                      disabled={!youtubeUrl.trim() || isImportingYoutube}
                      onClick={() => void handleSubmitYoutube()}
                      className="inline-flex items-center gap-1.5 rounded-full bg-ink px-3.5 py-1.5 text-[12px] font-semibold text-canvas transition-opacity hover:opacity-90 disabled:opacity-35"
                    >
                      {isImportingYoutube ? (
                        <>
                          <Loader2 className="h-3 w-3 animate-spin" />
                          <span>Capturing...</span>
                        </>
                      ) : (
                        <>
                          <Play className="h-3 w-3 fill-current" />
                          <span>Import Live</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* Primary Generate Bar inside Ingest Card */}
            <div
              className="mt-6 flex flex-col gap-3 rounded-2xl border border-ink/[0.08] bg-well p-3.5 sm:flex-row sm:items-center sm:justify-between"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <span
                  className={`h-2.5 w-2.5 shrink-0 rounded-full ${
                    canRunAi ? "bg-emerald-400" : "bg-ink-2"
                  }`}
                />
                <span className="truncate text-[12.5px] font-medium text-ink-soft">
                  {detectedModeLabel}
                </span>
              </div>

              {canApproveAndPublish ? (
                <button
                  type="button"
                  disabled={!canRunAi}
                  onClick={onDispatchToPipeline}
                  className="group inline-flex shrink-0 items-center justify-center gap-2 rounded-full bg-accent px-6 py-2.5 text-[13.5px] font-semibold text-on-accent transition-all hover:bg-accent-hover active:scale-[0.98] disabled:opacity-35"
                >
                  <Sparkles className="h-4 w-4" />
                  <span>Generate with RUSH AI</span>
                  <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                </button>
              ) : (
                <button
                  type="button"
                  disabled={assets.length === 0 || isUploading}
                  onClick={() => {
                    setHandoffSent(true);
                    setTimeout(() => setHandoffSent(false), 3500);
                  }}
                  className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full bg-accent px-5 py-2.5 text-[13px] font-semibold text-on-accent hover:bg-accent-hover disabled:opacity-35"
                >
                  {handoffSent ? (
                    <>
                      <Check className="h-4 w-4" />
                      <span>Synced to Live Crew Inbox</span>
                    </>
                  ) : (
                    <>
                      <span>Handoff to Social Media</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </>
                  )}
                </button>
              )}
            </div>

            {/* Upload Progress */}
            {isUploading && (
              <div
                className="mt-4 rounded-xl border border-ink/[0.09] bg-surface px-4 py-3"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="flex items-center justify-between text-[12px] font-medium text-ink">
                  <span className="inline-flex items-center gap-2">
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-accent" />
                    Uploading raw media &amp; generating thumbnails/proxies...
                  </span>
                  <span className="tabular-nums">{uploadProgress}%</span>
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-ink/[0.09]">
                  <div
                    className="h-full rounded-full bg-accent transition-all duration-200"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}
          </div>

          {/* Compact Upload Credit Strip */}
          <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-ink/[0.08] bg-surface px-3.5 py-2.5">
            <span className="text-[11.5px] font-medium text-ink-2">
              Crew credit:
            </span>
            <div className="inline-flex rounded-full bg-well p-0.5 text-[11.5px]">
              <button
                type="button"
                onClick={() => setCreatorRole("photographer")}
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-medium transition-colors ${
                  creatorRole === "photographer"
                    ? "bg-ink text-canvas"
                    : "text-ink-2 hover:text-ink"
                }`}
              >
                <Camera className="h-3 w-3" />
                Photo
              </button>
              <button
                type="button"
                onClick={() => setCreatorRole("videographer")}
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-medium transition-colors ${
                  creatorRole === "videographer"
                    ? "bg-ink text-canvas"
                    : "text-ink-2 hover:text-ink"
                }`}
              >
                <Video className="h-3 w-3" />
                Video
              </button>
            </div>
            <input
              type="text"
              value={creatorName}
              onChange={(e) => setCreatorName(e.target.value)}
              placeholder="Name (e.g. Vlad)"
              aria-label="Credit name"
              className="min-w-[130px] flex-1 rounded-full bg-well px-3 py-1.5 text-[12px] text-ink placeholder-ink-2 focus:outline-none focus:ring-1 focus:ring-ink/30"
            />
            <input
              type="text"
              value={locationLabel}
              onChange={(e) => setLocationLabel(e.target.value)}
              placeholder="Zone override (empty = EXIF GPS auto)"
              aria-label="Optional shooting zone override"
              className="min-w-[160px] flex-1 rounded-full bg-well px-3 py-1.5 text-[12px] text-ink placeholder-ink-2 focus:outline-none focus:ring-1 focus:ring-ink/30"
            />
          </div>
        </div>

        {/* RIGHT COLUMN (5 cols): LIVE CREW INBOX (Synced with SQLite + Mobile QR every 3s) */}
        <div className="lg:col-span-5 rounded-[22px] border border-ink/[0.09] bg-surface p-4">
          <div className="flex items-center justify-between gap-2 pb-3.5 border-b border-ink/[0.07]">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-well text-accent">
                <Inbox className="h-4 w-4" />
              </div>
              <div>
                <h3 className="text-[14.5px] font-semibold text-ink">
                  Live Crew Inbox
                </h3>
                <p className="text-[11.5px] text-ink-2">
                  Laptop &amp; Phone QR drops · persists across refresh
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              {isBackendLive ? (
                <span className="inline-flex shrink-0 whitespace-nowrap items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/12 px-2.5 py-1 text-[10.5px] font-medium text-emerald-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  Live · 3s
                </span>
              ) : (
                <span className="rounded-full bg-well px-2.5 py-1 text-[10.5px] text-ink-2">
                  Offline
                </span>
              )}
              {onRefreshMoments && (
                <button
                  type="button"
                  onClick={onRefreshMoments}
                  className="flex h-7 w-7 items-center justify-center rounded-full border border-ink/[0.09] bg-well text-ink-2 hover:border-ink/[0.22] hover:text-ink"
                  title="Sync now"
                  aria-label="Sync Live Crew Inbox"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          <div className="mt-3 max-h-[380px] space-y-2 overflow-y-auto pr-0.5">
            {moments.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-ink/[0.09] bg-well/60 px-5 py-7 text-center">
                <Radio className="h-5 w-5 text-ink-2" />
                <p className="mt-2.5 text-[13px] font-medium text-ink-soft">
                  Waiting for crew drops...
                </p>
                <p className="mt-1 text-[11.5px] text-ink-2 max-w-[240px]">
                  Scan Mobile QR from a phone or drop files on the left — every moment syncs here automatically.
                </p>
              </div>
            ) : (
              moments.map((m) => {
                const isSelected = m.moment_id === activeMomentId;
                const pill = getStatusPill(m.status);
                const mPhotos = m.assets.filter(
                  (a) => a.media_type === "photo"
                ).length;
                const mVideos = m.assets.filter(
                  (a) => a.media_type === "video"
                ).length;
                const timeStr = formatShortTime(m.created_at);
                const firstPhoto = m.assets.find(
                  (a) => a.media_type === "photo"
                );
                const firstThumb = firstPhoto
                  ? resolveMediaUrl(
                      firstPhoto.thumb_url ?? firstPhoto.preview_url
                    )
                  : null;
                const isVideoOnlyRow = !firstThumb && mVideos > 0;
                const detectedZones = Array.from(
                  new Set(
                    m.assets
                      .filter(
                        (a) =>
                          a.zone_id &&
                          a.zone_id !== "unlocated" &&
                          a.zone_id !== "off-site" &&
                          a.location_label
                      )
                      .map((a) => a.location_label as string)
                  )
                );
                const zoneSummaryText =
                  detectedZones.length > 0
                    ? detectedZones.slice(0, 2).join(" · ") +
                      (detectedZones.length > 2
                        ? ` +${detectedZones.length - 2}`
                        : "")
                    : m.stage_name;

                return (
                  <div
                    key={m.moment_id}
                    onClick={() => onSelectMoment?.(m, false)}
                    className={`group flex cursor-pointer items-center gap-3 rounded-2xl border p-3 transition-all ${
                      isSelected
                        ? "border-ink/40 bg-elevated"
                        : "border-ink/[0.07] bg-well hover:border-ink/[0.22] hover:bg-surface"
                    }`}
                  >
                    {/* Mini Thumbnail */}
                    <div className="relative h-12 w-12 shrink-0 overflow-hidden rounded-xl bg-surface border border-ink/[0.06]">
                      {firstThumb ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={firstThumb}
                          alt={m.artist_name}
                          className="h-full w-full object-cover"
                        />
                      ) : isVideoOnlyRow ? (
                        <div className="flex h-full w-full items-center justify-center bg-accent/12 text-accent">
                          <Film className="h-4 w-4" />
                        </div>
                      ) : (
                        <div className="flex h-full w-full items-center justify-center text-ink-2">
                          <Upload className="h-4 w-4" />
                        </div>
                      )}
                    </div>

                    {/* Details */}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-[13px] font-semibold text-ink">
                          {m.artist_name}
                        </span>
                        <span
                          className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${pill.classes}`}
                        >
                          {pill.pulsing && (
                            <span className="h-1.5 w-1.5 rounded-full bg-current animate-pulse" />
                          )}
                          {pill.label}
                        </span>
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11.5px] text-ink-2">
                        <span className="inline-flex items-center gap-1 truncate">
                          {detectedZones.length > 0 && (
                            <MapPin className="h-3 w-3 shrink-0 text-accent" />
                          )}
                          <span className="truncate">{zoneSummaryText}</span>
                        </span>
                        <span className="text-ink/20">·</span>
                        <span className="tabular-nums">
                          {m.assets_count} files
                          {(mPhotos > 0 || mVideos > 0) &&
                            ` (${mPhotos}p/${mVideos}v)`}
                        </span>
                        {timeStr && (
                          <>
                            <span className="text-ink/20">·</span>
                            <span className="tabular-nums">{timeStr}</span>
                          </>
                        )}
                      </div>
                      {m.status === "error" && m.error && (
                        <div className="mt-1 flex items-center gap-1 truncate text-[11px] text-rose-300">
                          <AlertCircle className="h-3 w-3 shrink-0" />
                          <span className="truncate">{m.error}</span>
                        </div>
                      )}
                    </div>

                    {/* Direct Studio Jump when Ready */}
                    {m.status === "ready" && onSelectMoment && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectMoment(m, true);
                        }}
                        className="inline-flex shrink-0 items-center gap-1 rounded-full bg-accent px-2.5 py-1.5 text-[11px] font-semibold text-on-accent hover:bg-accent-hover"
                        title="Open in Studio"
                      >
                        <SlidersHorizontal className="h-3 w-3" />
                        <span>Studio</span>
                      </button>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* COLLAPSIBLE 2.5D VENUE OPERATIONS MAP (Organizer + Social Media Manager) */}
      {canSeeVenueMap && (
        <div className="mt-6">
          {showMap ? (
            <LiveMediaMap
              brand={brand}
              assets={assets}
              selectedAssetId={selectedMapAssetId}
              onSelectAsset={setSelectedMapAssetId}
              activeZoneFilter={zoneFilter}
              onZoneFilterChange={setZoneFilter}
              onAssignLocation={onAssignAssetLocation}
            />
          ) : (
            <button
              type="button"
              onClick={() => setShowMap(true)}
              className="flex w-full items-center justify-between rounded-2xl border border-ink/[0.08] bg-surface px-5 py-3.5 text-left transition-colors hover:border-ink/[0.22] hover:bg-elevated"
            >
              <div className="flex items-center gap-3">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-well text-accent">
                  <MapIcon className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-[13.5px] font-semibold text-ink">
                    {brand.name} · Interactive 2.5D Venue Map
                  </div>
                  <div className="text-[12px] text-ink-2">
                    {detectedZoneNames.length > 0
                      ? `${detectedZoneNames.length} festival zone${
                          detectedZoneNames.length === 1 ? "" : "s"
                        } tagged (${detectedZoneNames.slice(0, 3).join(", ")}${
                          detectedZoneNames.length > 3 ? "…" : ""
                        })${exifGpsCount > 0 ? ` · ${exifGpsCount} via EXIF GPS` : ""}`
                      : gpsCount > 0
                      ? `${gpsCount} geolocated crew drops ready to inspect — pan, zoom & fullscreen`
                      : "Expand live 2.5D festival grounds map for EXIF GPS zone pins & crew dispatch"}
                  </div>
                </div>
              </div>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.1] bg-well px-3.5 py-1.5 text-[12px] font-medium text-ink">
                Open map
                <ChevronDown className="h-3.5 w-3.5" />
              </span>
            </button>
          )}
        </div>
      )}

      {/* LOADED MEDIA BATCH GRID */}
      {assets.length > 0 && (
        <div className="mt-6 space-y-5">
          {/* Filtering & Sorting Toolbar */}
          <div className="flex flex-col gap-3 rounded-2xl border border-ink/[0.08] bg-surface p-3.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  { id: "all", label: `All (${assets.length})` },
                  { id: "photographer", label: `Photos (${photoCount})` },
                  { id: "videographer", label: `Videos (${videoCount})` },
                  { id: "livestream", label: `Live (${liveCount})` },
                ] as const
              ).map((pill) => {
                const active = filter === pill.id;
                return (
                  <button
                    key={pill.id}
                    type="button"
                    onClick={() => setFilter(pill.id)}
                    className={`rounded-full px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                      active
                        ? "bg-ink text-canvas"
                        : "text-ink-2 hover:text-ink"
                    }`}
                  >
                    {pill.label}
                  </button>
                );
              })}

              {canSeeVenueMap && (
                <button
                  type="button"
                  onClick={() => setOnlyGps((v) => !v)}
                  className={`inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                    onlyGps
                      ? "bg-ink text-canvas"
                      : "border border-ink/[0.09] text-ink-2 hover:text-ink"
                  }`}
                >
                  <MapPin className="h-3 w-3" />
                  Pinned ({gpsCount})
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative flex-1 sm:w-[190px] sm:flex-none">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-2" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search title / stage..."
                  className="w-full rounded-full bg-well py-1.5 pl-8 pr-3 text-[12.5px] text-ink placeholder-ink-2 focus:outline-none"
                />
              </div>

              <div className="inline-flex items-center gap-1.5 rounded-full bg-well px-3 py-1.5 text-[12.5px] text-ink">
                <ArrowUpDown className="h-3.5 w-3.5 text-ink-2" />
                <select
                  aria-label="Sort media assets"
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value as SortKey)}
                  className="bg-transparent font-medium text-ink focus:outline-none"
                >
                  <option value="captured_desc">Capture time (newest)</option>
                  <option value="captured_asc">Capture time (oldest)</option>
                  <option value="location">Stage / Zone (A–Z)</option>
                  <option value="title">Title (A–Z)</option>
                </select>
              </div>
            </div>
          </div>

          {/* Festival Zone Filter Bar (synced with 2.5D Venue Map) */}
          {zoneSummaryPills.length > 0 && (
            <div className="no-scrollbar flex items-center gap-1.5 overflow-x-auto pb-0.5">
              <button
                type="button"
                onClick={() => setZoneFilter("all")}
                className={`shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11.5px] font-medium transition-colors ${
                  zoneFilter === "all"
                    ? "border-accent bg-accent text-on-accent"
                    : "border-ink/[0.09] bg-surface text-ink-2 hover:text-ink"
                }`}
              >
                <MapPin className="h-3 w-3" />
                <span>All Zones ({assets.length})</span>
              </button>
              {zoneSummaryPills.map((z) => {
                const active = zoneFilter === z.id;
                const isUnlocated = z.id === "unlocated";
                return (
                  <button
                    key={z.id}
                    type="button"
                    onClick={() => setZoneFilter(active ? "all" : z.id)}
                    className={`shrink-0 inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11.5px] font-medium transition-colors ${
                      active
                        ? "border-ink bg-ink text-canvas"
                        : isUnlocated
                        ? "border-amber-500/30 bg-amber-500/12 text-amber-200 hover:bg-amber-500/20"
                        : "border-ink/[0.09] bg-surface text-ink-soft hover:border-ink/[0.22] hover:text-ink"
                    }`}
                  >
                    <span>{z.label}</span>
                    <span
                      className={`rounded-full px-1.5 text-[10px] tabular-nums ${
                        active
                          ? "bg-canvas/15 text-canvas"
                          : "bg-well text-ink-2"
                      }`}
                    >
                      {z.count}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          {dragging && (
            <div className="text-center text-[12.5px] font-medium text-ink">
              Drop files anywhere to add them to this batch
            </div>
          )}

          {/* Media Grid */}
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6">
            {visibleAssets.map((item) => {
              const isVideo = item.media_type === "video";
              const isLive = item.source === "livestream";
              const isSelected = selectedMapAssetId === item.file_id;
              const src = resolveMediaUrl(item.thumb_url ?? item.preview_url);
              const captureTime = formatShortTime(item.captured_at);
              const roleLabel =
                item.creator_role === "videographer"
                  ? "Videographer"
                  : "Photographer";
              const creatorLabel =
                item.creator_name || item.contributor_tag || roleLabel;

              return (
                <div
                  key={item.file_id}
                  onClick={() =>
                    canSeeVenueMap && setSelectedMapAssetId(item.file_id)
                  }
                  className={`group relative aspect-[4/5] overflow-hidden rounded-2xl bg-well transition-all ${
                    isSelected
                      ? "ring-2 ring-accent ring-offset-2 ring-offset-well"
                      : ""
                  } ${canSeeVenueMap ? "cursor-pointer" : ""}`}
                >
                  {isVideo && !item.is_demo_sample && !item.thumb_url ? (
                    <video
                      src={resolveMediaUrl(item.proxy_url ?? item.preview_url)}
                      muted
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={src}
                      alt={item.title || item.name}
                      className="h-full w-full object-cover transition-transform duration-500 ease-out group-hover:scale-[1.03]"
                    />
                  )}

                  <div className="pointer-events-none absolute inset-x-0 bottom-0 h-32 bg-gradient-to-t from-black/85 via-black/35 to-transparent" />

                  <div className="absolute left-3 top-3 flex flex-wrap items-center gap-1.5">
                    {isVideo && (
                      <div className="inline-flex items-center gap-1.5 rounded-full bg-black/60 px-2.5 py-1 text-[11px] font-medium text-white backdrop-blur-md">
                        {isLive ? (
                          <span className="h-1.5 w-1.5 rounded-full bg-accent" />
                        ) : (
                          <Play className="h-2.5 w-2.5 fill-white" />
                        )}
                        <span>
                          {isLive ? "Live" : "Video"}{" "}
                          {formatDuration(item.duration_sec)}
                        </span>
                      </div>
                    )}
                  </div>

                  <div className="absolute inset-x-3 bottom-3 space-y-1.5">
                    <div className="truncate text-[12.5px] font-semibold text-white">
                      {item.title || item.name}
                    </div>
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[10.5px] text-white/80">
                      <span
                        className={`inline-flex max-w-full items-center gap-1 truncate ${
                          item.zone_id === "unlocated"
                            ? "text-amber-200/85"
                            : "text-white/90"
                        }`}
                      >
                        <MapPin className="h-2.5 w-2.5 shrink-0 text-accent" />
                        <span className="truncate">
                          {item.location_label || "Unlocated"}
                        </span>
                      </span>
                      {item.location_source === "exif_gps" && (
                        <span className="rounded bg-accent/85 px-1 py-0.2 text-[8.5px] font-bold uppercase tracking-wider text-on-accent">
                          EXIF
                        </span>
                      )}
                      {item.location_source === "device_gps" && (
                        <span className="rounded bg-white/20 px-1 py-0.2 text-[8.5px] font-semibold uppercase tracking-wider text-white">
                          GPS
                        </span>
                      )}
                      {captureTime && (
                        <span className="inline-flex items-center gap-0.5 tabular-nums text-white/75">
                          <Clock className="h-2.5 w-2.5" />
                          {captureTime}
                        </span>
                      )}
                    </div>
                    <div>
                      <span className="inline-flex max-w-full items-center gap-1 rounded-full bg-white/18 px-2 py-0.5 text-[10.5px] font-medium text-white backdrop-blur-md">
                        {item.creator_role === "videographer" ? (
                          <Video className="h-2.5 w-2.5 shrink-0" />
                        ) : (
                          <Camera className="h-2.5 w-2.5 shrink-0" />
                        )}
                        <span className="truncate">
                          {roleLabel} · {creatorLabel}
                        </span>
                      </span>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onRemoveAsset(item.file_id);
                    }}
                    className="absolute right-3 top-3 flex h-7 w-7 items-center justify-center rounded-full bg-black/55 text-white opacity-0 backdrop-blur-md transition-opacity group-hover:opacity-100 hover:bg-black/80"
                    aria-label={`Remove ${item.name}`}
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })}

            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="flex aspect-[4/5] flex-col items-center justify-center rounded-2xl border border-dashed border-ink/[0.16] bg-surface/60 text-ink-2 transition-colors hover:border-ink/[0.22] hover:bg-elevated hover:text-ink"
            >
              <Plus className="h-5 w-5" />
              <span className="mt-2 text-[12.5px] font-medium">Add more</span>
            </button>
          </div>
        </div>
      )}

      {/* Floating Single Primary Action Pill */}
      {assets.length > 0 && canApproveAndPublish && (
        <div className="fixed inset-x-0 bottom-0 z-30 flex justify-center px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pointer-events-none md:bottom-6 md:px-4 md:pb-0">
          <div className="pointer-events-auto flex w-full items-center justify-between gap-4 rounded-full border border-ink/[0.1] bg-surface/95 py-2 pl-5 pr-2 shadow-[0_14px_40px_rgba(0,0,0,0.45)] backdrop-blur-xl md:w-auto md:justify-start">
            <span className="text-[13px] text-ink-2">
              <strong className="font-semibold text-ink tabular-nums">
                {assets.length}
              </strong>{" "}
              files ·{" "}
              <strong className="font-medium text-ink">
                {detectedMode === "photo_only"
                  ? "Carousel"
                  : detectedMode === "video_only"
                  ? "TikTok Reel"
                  : detectedMode === "full"
                  ? "Full Pack"
                  : brand.name}
              </strong>
            </span>
            <button
              type="button"
              disabled={!canRunAi}
              onClick={onDispatchToPipeline}
              className="group inline-flex items-center gap-2 rounded-full bg-accent px-5 py-2.5 text-[13px] font-semibold text-on-accent hover:bg-accent-hover transition-all active:scale-[0.98] disabled:opacity-40"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>Generate with RUSH AI</span>
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
