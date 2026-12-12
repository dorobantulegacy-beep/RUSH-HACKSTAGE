"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  Camera,
  Check,
  Film,
  Lock,
  MapPin,
  Radio,
  Upload,
  X,
  ArrowLeft,
  Loader2,
} from "lucide-react";
import { INITIAL_FESTIVALS } from "@/data/presets";
import { BrandProfile } from "@/types/contracts";
import {
  extractApiErrorMessage,
  getFestivalAccessToken,
  rushApi,
  setFestivalAccessToken,
} from "@/lib/api";
import { getFestivalLogoSrc } from "@/features/ingest-brand/FestivalMark";

interface QueuedFile {
  id: string;
  file: File;
  previewUrl: string;
  kind: "photo" | "video" | "live";
}

const RAW_PHOTO_EXT_RE = /\.(arw|dng|tif|tiff|bmp|heic|heif)$/i;
const VIDEO_EXT_RE = /\.(mp4|mov|m4v|webm|mkv|avi)$/i;

function isSupportedPhoto(file: File): boolean {
  return file.type.startsWith("image/") || RAW_PHOTO_EXT_RE.test(file.name);
}

function isSupportedVideo(file: File): boolean {
  return file.type.startsWith("video/") || VIDEO_EXT_RE.test(file.name);
}

function classifyFile(file: File): "photo" | "video" | "live" {
  if (isSupportedPhoto(file)) return "photo";
  const lower = file.name.toLowerCase();
  if (
    lower.includes("live") ||
    lower.includes("pgm") ||
    lower.includes("stream") ||
    file.size > 20 * 1024 * 1024
  ) {
    return "live";
  }
  return "video";
}

export function MobileUploadClient() {
  const params = useParams<{ festivalId: string }>();
  const festivalId = params?.festivalId ?? INITIAL_FESTIVALS[0].festival_id;

  const [brand, setBrand] = useState<BrandProfile>(
    () =>
      INITIAL_FESTIVALS.find((f) => f.festival_id === festivalId) ?? {
        ...INITIAL_FESTIVALS[0],
        festival_id: festivalId,
        name: festivalId.replace(/-/g, " ").toUpperCase(),
      }
  );
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);

  const [unlocked, setUnlocked] = useState(false);
  const [passwordInput, setPasswordInput] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(false);

  const [artistName, setArtistName] = useState("Set Finale");
  const [stageName, setStageName] = useState("Main Stage");
  const [manualZone, setManualZone] = useState("");
  const [deviceGps, setDeviceGps] = useState<{ lat: number; lng: number } | null>(
    null
  );
  const [contributor, setContributor] = useState("Field Crew (Mobile)");
  const [queue, setQueue] = useState<QueuedFile[]>([]);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [doneMessage, setDoneMessage] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  // Silent phone GPS backup (used by backend ONLY if photo/video lacks EXIF GPS)
  useEffect(() => {
    if (!unlocked || typeof navigator === "undefined" || !navigator.geolocation) {
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setDeviceGps({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
        });
      },
      () => {
        // User denied or unavailable; EXIF GPS inside files still works automatically
      },
      { enableHighAccuracy: true, timeout: 6000, maximumAge: 60000 }
    );
  }, [unlocked]);

  useEffect(() => {
    let active = true;
    rushApi
      .listFestivals()
      .then((list) => {
        if (!active) return;
        setBackendOnline(true);
        const match = list.find((f) => f.festival_id === festivalId);
        if (match) {
          setBrand(match);
          if (!match.has_password) {
            setUnlocked(true);
          }
        }
      })
      .catch(() => {
        if (!active) return;
        setBackendOnline(false);
      })
      .finally(() => {
        if (!active) return;
        if (getFestivalAccessToken(festivalId)) {
          setUnlocked(true);
        }
      });
    return () => {
      active = false;
    };
  }, [festivalId]);

  const demoPassHint = useMemo(() => {
    if (festivalId.includes("beach-please")) return "BEACH26";
    if (festivalId.includes("untold")) return "UNTOLD26";
    if (festivalId.includes("tomorrowland")) return "TOMORROW26";
    return "RUSH26";
  }, [festivalId]);

  const handleUnlock = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = passwordInput.trim();
    if (!trimmed) return;
    setCheckingAuth(true);
    setAuthError(null);
    try {
      if (backendOnline) {
        const res = await rushApi.unlockFestival(festivalId, trimmed);
        if (res.unlocked) {
          setFestivalAccessToken(festivalId, res.token ?? trimmed);
          setUnlocked(true);
        } else {
          setAuthError("Incorrect access code for this community.");
        }
      } else {
        if (trimmed.toUpperCase() === demoPassHint) {
          setFestivalAccessToken(festivalId, trimmed);
          setUnlocked(true);
        } else {
          setAuthError("Incorrect access code for this community.");
        }
      }
    } catch {
      if (trimmed.toUpperCase() === demoPassHint) {
        setFestivalAccessToken(festivalId, trimmed);
        setUnlocked(true);
      } else {
        setAuthError("Incorrect access code.");
      }
    } finally {
      setCheckingAuth(false);
    }
  };

  const handleAddFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setDoneMessage(null);
    setErrorMsg(null);
    const items: QueuedFile[] = [];
    Array.from(files).forEach((file) => {
      if (!isSupportedPhoto(file) && !isSupportedVideo(file)) {
        return;
      }
      items.push({
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        file,
        previewUrl: URL.createObjectURL(file),
        kind: classifyFile(file),
      });
    });
    setQueue((prev) => [...prev, ...items]);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleUpload = async () => {
    if (queue.length === 0 || uploading) return;
    setUploading(true);
    setProgress(5);
    setErrorMsg(null);
    setDoneMessage(null);

    try {
      if (backendOnline) {
        const moment = await rushApi.createMoment({
          festival_id: festivalId,
          artist_name: artistName.trim() || "Stage Moment",
          stage_name: stageName.trim() || "Main Stage",
        });
        const uploaded = await rushApi.uploadMomentAssets(
          moment.moment_id,
          queue.map((q) => q.file),
          {
            festivalId,
            source: "mobile_qr",
            contributorTag: contributor.trim() || "Mobile QR",
            creatorName: contributor.trim() || "Field Crew (Mobile)",
            creatorRole: queue.some((q) => q.kind !== "photo")
              ? "videographer"
              : "photographer",
            locationLabel: manualZone.trim() || undefined,
            latitude: deviceGps?.lat,
            longitude: deviceGps?.lng,
            onProgress: (pct) => setProgress(Math.max(10, pct)),
          }
        );
        const detectedZones = Array.from(
          new Set(
            (uploaded.assets || [])
              .map((a) => a.location_label)
              .filter((v): v is string => Boolean(v))
          )
        );
        setProgress(100);
        setDoneMessage(
          `${queue.length} files uploaded to ${brand.name}${
            detectedZones.length > 0 ? ` · Auto-tagged: ${detectedZones.join(", ")}` : ""
          } (${moment.moment_id}).`
        );
        setQueue([]);
      } else {
        for (const p of [25, 55, 85, 100]) {
          await new Promise((r) => setTimeout(r, 180));
          setProgress(p);
        }
        setDoneMessage(
          `${queue.length} files staged (preview mode — start FastAPI on :8000 for live handoff).`
        );
        setQueue([]);
      }
    } catch (err) {
      setErrorMsg(
        extractApiErrorMessage(
          err,
          "Upload failed. Check your Wi-Fi / 5G connection."
        )
      );
    } finally {
      setUploading(false);
    }
  };

  const brandLogo = getFestivalLogoSrc(brand);

  return (
    <div className="min-h-screen px-4 py-6 text-ink">
      <div className="mx-auto max-w-md space-y-5">
        {/* Compact Header */}
        <header className="flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-2 text-[13px] font-medium text-ink-2 hover:text-ink"
            aria-label="Back to RUSH"
          >
            <ArrowLeft className="h-4 w-4" />
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/brand/rush-logo-dark.png"
              alt="rush"
              className="h-6 w-auto object-contain"
            />
          </Link>

          <span className="inline-flex items-center gap-2 rounded-full bg-surface border border-ink/[0.09] px-3 py-1.5 text-[12px] font-semibold">
            {brandLogo ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={brandLogo}
                alt={brand.name}
                className="h-4 w-auto object-contain"
              />
            ) : (
              brand.name
            )}
          </span>
        </header>

        {!unlocked ? (
          <form
            onSubmit={handleUnlock}
            className="rounded-[28px] border border-ink/[0.09] bg-surface p-6 space-y-5"
          >
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-well">
              <Lock className="h-5 w-5 text-accent" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-[-0.03em]">
                {brand.name} Community Access
              </h1>
              <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-2">
                Enter the organizer access code to drop full-resolution photos
                and clips straight from your phone.
              </p>
            </div>

            <div>
              <label
                htmlFor="mobile-pass"
                className="block text-[12.5px] font-medium text-ink"
              >
                Private workspace code
              </label>
              <input
                id="mobile-pass"
                type="password"
                value={passwordInput}
                onChange={(e) => setPasswordInput(e.target.value)}
                placeholder="Enter community access code..."
                className="mt-1.5 w-full rounded-2xl border border-ink/[0.12] bg-well px-4 py-3 text-[15px] text-ink focus:border-accent focus:outline-none"
                autoFocus
              />
              {authError && (
                <p className="mt-2 text-[12.5px] text-rose-400">{authError}</p>
              )}
            </div>

            <button
              type="submit"
              disabled={checkingAuth || !passwordInput.trim()}
              className="flex w-full items-center justify-center gap-2 rounded-full bg-accent py-3.5 text-[14px] font-semibold text-on-accent hover:bg-accent-hover disabled:cursor-not-allowed disabled:bg-elevated disabled:text-ink-2"
            >
              {checkingAuth && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>Unlock Upload Desk</span>
            </button>
          </form>
        ) : (
          <div className="space-y-4">
            <div className="rounded-[28px] border border-ink/[0.09] bg-surface p-5 space-y-4">
              <div>
                <h1 className="text-2xl font-bold tracking-[-0.03em]">
                  Drop from the field
                </h1>
                <p className="mt-1 text-[13px] text-ink-2">
                  Photos and clips land directly in the {brand.name} media desk
                  at original quality.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="mob-artist"
                    className="block text-[11.5px] font-medium text-ink-2"
                  >
                    Artist / Moment
                  </label>
                  <input
                    id="mob-artist"
                    type="text"
                    value={artistName}
                    onChange={(e) => setArtistName(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-ink/[0.09] bg-well px-3 py-2 text-[14px] font-medium text-ink focus:border-accent focus:outline-none"
                  />
                </div>
                <div>
                  <label
                    htmlFor="mob-stage"
                    className="block text-[11.5px] font-medium text-ink-2"
                  >
                    Stage
                  </label>
                  <input
                    id="mob-stage"
                    type="text"
                    value={stageName}
                    onChange={(e) => setStageName(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-ink/[0.09] bg-well px-3 py-2 text-[14px] font-medium text-ink focus:border-accent focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="mob-zone"
                    className="block text-[11.5px] font-medium text-[#8A8A93]"
                  >
                    Zone override (optional — auto-detected from EXIF GPS)
                  </label>
                  <span className="inline-flex items-center gap-1 text-[10.5px] text-emerald-300">
                    <MapPin className="h-3 w-3" />
                    {deviceGps ? "Phone GPS ready" : "EXIF auto"}
                  </span>
                </div>
                <input
                  id="mob-zone"
                  type="text"
                  value={manualZone}
                  onChange={(e) => setManualZone(e.target.value)}
                  placeholder="Leave empty for EXIF GPS, or type Food Court / VIP..."
                  className="mt-1 w-full rounded-xl border border-[#F2F1EC]/[0.09] bg-[#0B0B0C] px-3 py-2 text-[13px] text-[#F2F1EC] placeholder-[#5C5C66] focus:border-[#F0521A] focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="mob-contrib"
                  className="block text-[11.5px] font-medium text-ink-2"
                >
                  Name / Role
                </label>
                <input
                  id="mob-contrib"
                  type="text"
                  value={contributor}
                  onChange={(e) => setContributor(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-ink/[0.09] bg-well px-3 py-2 text-[13.5px] text-ink focus:border-accent focus:outline-none"
                />
              </div>

              <input
                ref={fileInputRef}
                type="file"
                accept="image/*,video/*"
                multiple
                className="hidden"
                onChange={(e) => handleAddFiles(e.target.files)}
              />

              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="flex w-full flex-col items-center justify-center rounded-2xl border-2 border-dashed border-ink/[0.16] bg-surface px-4 py-8 text-center transition-colors hover:border-ink/[0.22] hover:bg-elevated active:scale-[0.99]"
              >
                <div className="flex h-12 w-12 items-center justify-center rounded-full bg-accent text-on-accent">
                  <Upload className="h-5 w-5" />
                </div>
                <span className="mt-3 text-[16px] font-semibold">
                  Select photos or clips
                </span>
                <span className="mt-1 text-[12px] text-ink-2">
                  JPG, PNG, HEIC, MP4, MOV · multi-select
                </span>
              </button>

              {queue.length > 0 && (
                <div className="space-y-2.5 pt-1">
                  <div className="flex items-center justify-between text-[12px] text-ink-2">
                    <span>{queue.length} files staged</span>
                    <button
                      type="button"
                      onClick={() => setQueue([])}
                      className="hover:text-ink"
                    >
                      Clear
                    </button>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {queue.map((item) => (
                      <div
                        key={item.id}
                        className="relative aspect-[4/5] overflow-hidden rounded-xl bg-well"
                      >
                        {item.kind === "photo" ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={item.previewUrl}
                            alt={item.file.name}
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <video
                            src={item.previewUrl}
                            muted
                            className="h-full w-full object-cover"
                          />
                        )}
                        <span className="absolute left-1.5 bottom-1.5 inline-flex items-center gap-1 rounded-full bg-black/65 px-2 py-0.5 text-[10px] font-medium text-white">
                          {item.kind === "photo" && <Camera className="h-2.5 w-2.5" />}
                          {item.kind === "video" && <Film className="h-2.5 w-2.5" />}
                          {item.kind === "live" && <Radio className="h-2.5 w-2.5" />}
                          {item.kind === "photo"
                            ? "Photo"
                            : item.kind === "live"
                            ? "Live"
                            : "Video"}
                        </span>
                        <button
                          type="button"
                          onClick={() =>
                            setQueue((prev) =>
                              prev.filter((x) => x.id !== item.id)
                            )
                          }
                          className="absolute right-1.5 top-1.5 flex h-6 w-6 items-center justify-center rounded-full bg-black/65 text-white"
                          aria-label="Remove"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {uploading && (
                <div className="space-y-1.5">
                  <div className="flex justify-between text-[12px] font-medium">
                    <span>Uploading...</span>
                    <span className="tabular-nums">{progress}%</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-ink/[0.10]">
                    <div
                      className="h-full rounded-full transition-all duration-200 bg-accent"
                      style={{ width: `${progress}%` }}
                    />
                  </div>
                </div>
              )}

              {doneMessage && (
                <div className="flex items-start gap-2.5 rounded-2xl bg-emerald-950/60 border border-emerald-500/30 p-3.5 text-[13px] text-emerald-200">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  <span>{doneMessage}</span>
                </div>
              )}

              {errorMsg && (
                <div className="rounded-2xl bg-rose-950/60 border border-rose-500/35 p-3.5 text-[13px] text-rose-200">
                  {errorMsg}
                </div>
              )}

              <button
                type="button"
                disabled={queue.length === 0 || uploading}
                onClick={handleUpload}
                className="flex w-full items-center justify-center gap-2 rounded-full bg-accent py-3.5 text-[14px] font-semibold text-on-accent hover:bg-accent-hover disabled:cursor-not-allowed disabled:bg-elevated disabled:text-ink-2"
              >
                {uploading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Uploading ({progress}%)...</span>
                  </>
                ) : (
                  <span>
                    Send {queue.length > 0 ? `(${queue.length})` : ""} to{" "}
                    {brand.name}
                  </span>
                )}
              </button>
            </div>

            <div className="flex items-center justify-center gap-2 text-[12px] text-ink-2">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  backendOnline === null
                    ? "bg-ink-2"
                    : backendOnline
                    ? "bg-emerald-400"
                    : "bg-accent-soft"
                }`}
              />
              {backendOnline === null
                ? "Connecting to the media desk…"
                : backendOnline
                ? "Connected to the media desk"
                : "Preview mode — media desk offline"}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
