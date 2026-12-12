"use client";

import React, { useState } from "react";
import { ArrowUpRight, Plus, X, Check, Lock, Unlock, Loader2 } from "lucide-react";
import { BrandProfile } from "@/types/contracts";
import { getFestivalLogoSrc } from "@/features/ingest-brand/FestivalMark";

interface FestivalSelectorPageProps {
  festivals: BrandProfile[];
  activeFestivalId: string;
  unlockedFestivalIds: Record<string, boolean>;
  postCountByFestival: Record<string, number>;
  assetCountByFestival: Record<string, number>;
  canCreateFestival?: boolean;
  onEnterFestival: (festivalId: string) => void;
  onUnlockFestival: (festivalId: string, password: string) => Promise<boolean>;
  onCreateFestival: (newFestival: BrandProfile, password?: string) => void;
}

const COVER_BY_FESTIVAL: Record<string, string> = {
  "beach-please": "/demo/stage-hero.jpg",
  "beach-please-demo": "/demo/stage-hero.jpg",
  untold: "/demo/stage-closeup.jpg",
  "untold-demo": "/demo/stage-closeup.jpg",
  tomorrowland: "/demo/stage-crowd.jpg",
  "tomorrowland-demo": "/demo/stage-crowd.jpg",
};

const NEW_COLORS = [
  "#F0521A",
  "#00E5FF",
  "#FF3CAC",
  "#F59E0B",
  "#E11D48",
  "#7C3AED",
];

export function FestivalSelectorPage({
  festivals,
  activeFestivalId,
  unlockedFestivalIds,
  postCountByFestival,
  assetCountByFestival,
  canCreateFestival = true,
  onEnterFestival,
  onUnlockFestival,
  onCreateFestival,
}: FestivalSelectorPageProps) {
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState("");
  const [location, setLocation] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [color, setColor] = useState(NEW_COLORS[0]);

  const [lockedTarget, setLockedTarget] = useState<BrandProfile | null>(null);
  const [unlockPass, setUnlockPass] = useState("");
  const [unlockError, setUnlockError] = useState<string | null>(null);
  const [unlocking, setUnlocking] = useState(false);

  const handleCardClick = (fest: BrandProfile) => {
    const isUnlocked =
      !fest.has_password || Boolean(unlockedFestivalIds[fest.festival_id]);
    if (isUnlocked) {
      onEnterFestival(fest.festival_id);
      return;
    }
    setLockedTarget(fest);
    setUnlockPass("");
    setUnlockError(null);
  };

  const handleUnlockSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!lockedTarget || !unlockPass.trim()) return;
    setUnlocking(true);
    setUnlockError(null);
    try {
      const ok = await onUnlockFestival(
        lockedTarget.festival_id,
        unlockPass.trim()
      );
      if (ok) {
        const targetId = lockedTarget.festival_id;
        setLockedTarget(null);
        setUnlockPass("");
        onEnterFestival(targetId);
      } else {
        setUnlockError("Incorrect access code for this community.");
      }
    } finally {
      setUnlocking(false);
    }
  };

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    const slug = trimmed
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/(^-|-$)/g, "");
    const cleanTag = `#${trimmed.replace(/[^a-zA-Z0-9]/g, "")}`;
    const trimmedPass = newPassword.trim();

    const created: BrandProfile = {
      festival_id: `${slug || "festival"}-${Date.now().toString(36).slice(-3)}`,
      name: trimmed.toUpperCase(),
      edition: "2026",
      location: location.trim() || "Main Stage",
      primary_color: color,
      secondary_color: "#F2F1EC",
      font_family: "Bricolage Grotesque",
      logo_path: `/assets/brands/${slug || "custom"}.svg`,
      visual_preset: "neon_high_contrast",
      tone_of_voice:
        "Direct, punchy, authentic backstage festival energy. Zero corporate fluff.",
      mandatory_hashtags: [cleanTag, "#LiveNow"],
      watermark_position: "bottom_right",
      reference_examples: [
        {
          id: `ref-new-${Date.now()}`,
          name: "Reference_Mainstage.jpg",
          preview_url: "/demo/stage-hero.jpg",
        },
      ],
      has_password: Boolean(trimmedPass),
      demo_password: trimmedPass || undefined,
    };

    onCreateFestival(created, trimmedPass || undefined);
    setName("");
    setLocation("");
    setNewPassword("");
    setCreateOpen(false);
  };

  return (
    <div className="flex min-h-[calc(100vh-64px)] w-full flex-col justify-center py-8 pb-16">
      {/* Editorial Header */}
      <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between pb-8">
        <div>
          <h1 className="text-3xl sm:text-[44px] xl:text-[50px] font-bold tracking-[-0.03em] text-ink">
            Choose your festival
          </h1>
          <p className="mt-2 max-w-2xl text-[15.5px] leading-relaxed text-ink-2">
            Private password-protected spaces — isolated crew, Brand DNA, live
            media desk, and team chat for each event.
          </p>
        </div>

        {canCreateFestival && (
          <button
            type="button"
            onClick={() => setCreateOpen(true)}
            className="inline-flex items-center gap-2 self-start rounded-full bg-accent px-5 py-2.5 text-[13.5px] font-semibold text-on-accent hover:bg-accent-hover transition-all active:scale-[0.98]"
          >
            <Plus className="h-4 w-4" />
            Create new space
          </button>
        )}
      </div>

      {/* Editorial Festival Cards */}
      <div className="grid w-full grid-cols-1 gap-5 md:grid-cols-3 xl:gap-6">
        {festivals.map((fest) => {
          const isCurrent = fest.festival_id === activeFestivalId;
          const isUnlocked =
            !fest.has_password || Boolean(unlockedFestivalIds[fest.festival_id]);
          const cover =
            COVER_BY_FESTIVAL[fest.festival_id] ??
            fest.reference_examples?.[0]?.preview_url ??
            "/demo/stage-hero.jpg";
          const postsCount =
            fest.posts_count ?? postCountByFestival[fest.festival_id] ?? 0;
          const assetsCount =
            fest.assets_count ?? assetCountByFestival[fest.festival_id] ?? 0;

          return (
            <button
              key={fest.festival_id}
              type="button"
              onClick={() => handleCardClick(fest)}
              className="group relative flex aspect-[4/4.3] xl:aspect-[4/4.4] w-full flex-col justify-between overflow-hidden rounded-[22px] bg-surface p-5 xl:p-6 text-left shadow-[0_24px_64px_rgba(0,0,0,0.45)] transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_32px_80px_rgba(0,0,0,0.6)]"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={cover}
                alt={fest.name}
                className="absolute inset-0 h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.04]"
              />
              <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/90 via-black/35 to-black/15" />

              {/* Top row: active badge + lock + enter arrow */}
              <div className="relative z-10 flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-2 rounded-full bg-black/50 px-3 py-1 text-[11.5px] font-medium text-white backdrop-blur-md">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: fest.primary_color }}
                  />
                  {isCurrent && isUnlocked ? "Unlocked workspace" : fest.edition}
                </span>

                <div className="flex items-center gap-1.5">
                  {fest.has_password && (
                    <span
                      className="flex h-8 w-8 items-center justify-center rounded-full bg-black/50 text-white/90 backdrop-blur-md"
                      title={
                        isUnlocked
                          ? "Unlocked community"
                          : "Password-protected community"
                      }
                    >
                      {isUnlocked ? (
                        <Unlock className="h-3.5 w-3.5" />
                      ) : (
                        <Lock className="h-3.5 w-3.5" />
                      )}
                    </span>
                  )}
                  <span className="flex h-9 w-9 items-center justify-center rounded-full bg-white/15 text-white backdrop-blur-md transition-all group-hover:bg-accent group-hover:text-ink">
                    <ArrowUpRight className="h-4 w-4" />
                  </span>
                </div>
              </div>

              {/* Bottom row: official logo & live stats */}
              <div className="relative z-10">
                {(() => {
                  const logoUrl = getFestivalLogoSrc(fest);
                  if (logoUrl) {
                    const isWideWordmark = fest.festival_id.includes("untold");
                    return (
                      <div className="mb-2.5 flex items-end">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={logoUrl}
                          alt={fest.name}
                          className={`${
                            isWideWordmark
                              ? "h-7 max-w-[175px]"
                              : "h-14 max-w-[185px]"
                          } w-auto object-contain object-left drop-shadow-[0_4px_16px_rgba(0,0,0,0.85)]`}
                        />
                      </div>
                    );
                  }
                  return (
                    <h2 className="text-2xl font-bold tracking-[-0.02em] text-white">
                      {fest.name}
                    </h2>
                  );
                })()}
                <p className="text-[13px] text-white/75">{fest.location}</p>

                <div className="mt-4 flex items-center gap-4 border-t border-white/15 pt-3.5 text-[12px] text-white/80">
                  <span>
                    <strong className="font-semibold text-white">{postsCount}</strong> in For You
                  </span>
                  {assetsCount > 0 ? (
                    <>
                      <span className="text-white/30">·</span>
                      <span>
                        <strong className="font-semibold text-white">{assetsCount}</strong> assets today
                      </span>
                    </>
                  ) : null}
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Password Unlock Modal */}
      {lockedTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm"
          onClick={() => setLockedTarget(null)}
        >
          <form
            onSubmit={handleUnlockSubmit}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-sm rounded-[28px] border border-ink/[0.1] bg-surface p-7 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                {getFestivalLogoSrc(lockedTarget) ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={getFestivalLogoSrc(lockedTarget)!}
                    alt={lockedTarget.name}
                    className="h-6 w-auto object-contain"
                  />
                ) : (
                  <h2 className="text-lg font-semibold text-ink">
                    {lockedTarget.name}
                  </h2>
                )}
              </div>
              <button
                type="button"
                onClick={() => setLockedTarget(null)}
                className="rounded-full p-1.5 text-ink-2 hover:bg-elevated hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <p className="mt-3 text-[13.5px] leading-relaxed text-ink-2">
              Private password-protected workspace. Enter the community code to
              access media drops, Brand DNA, and team chat.
            </p>

            <div className="mt-5">
              <label
                htmlFor="unlock-fest-pass"
                className="block text-[12.5px] font-medium text-ink"
              >
                Community access code
              </label>
              <input
                id="unlock-fest-pass"
                type="password"
                value={unlockPass}
                onChange={(e) => setUnlockPass(e.target.value)}
                placeholder="Enter community access code..."
                autoFocus
                className="mt-1.5 w-full rounded-2xl border border-ink/[0.12] bg-well px-4 py-2.5 text-[14px] text-ink focus:border-accent focus:outline-none"
              />
              {unlockError && (
                <p className="mt-2 text-[12px] text-rose-400">{unlockError}</p>
              )}
            </div>

            <div className="mt-6 flex items-center justify-end gap-2">
              <button
                type="submit"
                disabled={unlocking || !unlockPass.trim()}
                className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent px-5 py-2.5 text-[13.5px] font-semibold text-on-accent hover:bg-accent-hover disabled:opacity-40"
              >
                {unlocking && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                <span>Unlock & Enter Workspace</span>
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Create New Festival Modal */}
      {createOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm"
          onClick={() => setCreateOpen(false)}
        >
          <form
            onSubmit={handleCreate}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-[28px] border border-ink/[0.1] bg-surface p-7 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-semibold text-ink">
                New festival workspace
              </h2>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="rounded-full p-1.5 text-ink-2 hover:bg-elevated hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-1 text-[13.5px] text-ink-2">
              Instantly spin up an isolated Brand DNA studio, upload hub, and
              private team chat.
            </p>

            <div className="mt-6 space-y-4">
              <div>
                <label
                  htmlFor="new-fest-name"
                  className="block text-[12.5px] font-medium text-ink"
                >
                  Festival name
                </label>
                <input
                  id="new-fest-name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Electric Castle"
                  className="mt-1.5 w-full rounded-2xl border border-ink/[0.12] bg-well px-4 py-2.5 text-[14px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="new-fest-loc"
                  className="block text-[12.5px] font-medium text-ink"
                >
                  City / Venue
                </label>
                <input
                  id="new-fest-loc"
                  type="text"
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  placeholder="e.g. Bonțida, Cluj"
                  className="mt-1.5 w-full rounded-2xl border border-ink/[0.12] bg-well px-4 py-2.5 text-[14px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="new-fest-pass"
                  className="block text-[12.5px] font-medium text-ink"
                >
                  Private community password
                </label>
                <input
                  id="new-fest-pass"
                  type="text"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="e.g. CASTLE26 (optional)"
                  className="mt-1.5 w-full rounded-2xl border border-ink/[0.12] bg-well px-4 py-2.5 text-[14px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </div>

              <div>
                <span className="block text-[12.5px] font-medium text-ink">
                  Signature accent color
                </span>
                <div className="mt-2.5 flex items-center gap-2.5">
                  {NEW_COLORS.map((hex) => (
                    <button
                      key={hex}
                      type="button"
                      onClick={() => setColor(hex)}
                      className={`flex h-7 w-7 items-center justify-center rounded-full transition-transform hover:scale-105 ${
                        color === hex
                          ? "ring-2 ring-accent ring-offset-2 ring-offset-surface"
                          : ""
                      }`}
                      style={{ backgroundColor: hex }}
                    >
                      {color === hex && (
                        <Check className="h-3.5 w-3.5 text-white" />
                      )}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="mt-7 flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="rounded-full px-4 py-2 text-[13px] font-medium text-ink-2 hover:text-ink"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-full bg-accent px-5 py-2.5 text-[13px] font-semibold text-on-accent hover:bg-accent-hover"
              >
                Create workspace
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
