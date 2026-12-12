"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  ArrowLeft,
  ChevronDown,
  Check,
  QrCode,
  LogOut,
  Compass,
  Sparkles,
  MessageSquare,
  UploadCloud,
  Palette,
  SlidersHorizontal,
  Lock,
} from "lucide-react";
import { BrandProfile, MomentStatus, TeamRole } from "@/types/contracts";
import { getFestivalLogoSrc } from "@/features/ingest-brand/FestivalMark";

export type ActiveTab =
  | "festivals"
  | "for-you"
  | "upload"
  | "brand"
  | "chat"
  | "control-room";

interface TopCommandBarProps {
  festivals: BrandProfile[];
  activeBrand: BrandProfile;
  unlockedFestivalIds: Record<string, boolean>;
  onSelectFestival: (festivalId: string) => void;
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  assetCount: number;
  hasStudioPackage?: boolean;
  studioStatus?: MomentStatus;
  onOpenQr: () => void;
  allowedTabs?: ActiveTab[];
  homeTab?: ActiveTab;
  userName?: string;
  userRole?: string;
  userRoleId?: TeamRole;
  userRoleCode?: string;
  onLogout?: () => void;
}

/**
 * Two-mode psychologically structured navigation chrome:
 *
 * MODE A — GLOBAL HUB (Communities & For You):
 *   Clean 2-item switcher (Hick's Law: minimal cognitive load, zero community-only actions).
 *
 * MODE B — INSIDE COMMUNITY WORKSPACE (Live Ops / Media Desk, Studio, Brand DNA, Team Chat):
 *   Chrome transforms into a dedicated festival production bar:
 *   Left: "← Communities" + Official Festival Logo Switcher
 *   Center: Role-tailored production workflow tabs (left -> right progression)
 *   Right: Contextual Mobile QR + quick Explore jump + Role/Sign out
 */
export function TopCommandBar({
  festivals,
  activeBrand,
  unlockedFestivalIds,
  onSelectFestival,
  activeTab,
  onSelectTab,
  assetCount,
  hasStudioPackage = false,
  studioStatus = "idle",
  onOpenQr,
  allowedTabs,
  homeTab = "festivals",
  userName,
  userRole,
  userRoleId,
  userRoleCode,
  onLogout,
}: TopCommandBarProps) {
  const [festOpen, setFestOpen] = useState(false);
  const festRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (festRef.current && !festRef.current.contains(e.target as Node)) {
        setFestOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  const isGlobalMode = activeTab === "festivals" || activeTab === "for-you";
  const isFieldCrew =
    userRoleId === "photographer" || userRoleId === "videographer";
  const isSmm = userRoleId === "social_media";

  const canSeeTab = (tab: ActiveTab) =>
    !allowedTabs || allowedTabs.includes(tab);

  const globalItems: {
    id: ActiveTab;
    label: string;
    icon: React.ReactNode;
  }[] = (
    [
      {
        id: "festivals" as ActiveTab,
        label: "Communities",
        icon: <Compass className="h-3.5 w-3.5" />,
      },
      {
        id: "for-you" as ActiveTab,
        label: "For You",
        icon: <Sparkles className="h-3.5 w-3.5" />,
      },
    ] as { id: ActiveTab; label: string; icon: React.ReactNode }[]
  ).filter((item) => canSeeTab(item.id));

  const isStudioProcessing =
    studioStatus === "uploading" ||
    studioStatus === "analyzing_ai" ||
    studioStatus === "rendering_media";
  const isStudioReady = studioStatus === "ready" || hasStudioPackage;

  const workspaceItems: {
    id: ActiveTab;
    label: string;
    count?: number;
    badge?: "ready" | "processing" | "error";
    icon: React.ReactNode;
  }[] = (
    [
      {
        id: "brand" as ActiveTab,
        label: "Brand DNA",
        icon: <Palette className="h-3.5 w-3.5" />,
      },
      {
        id: "upload" as ActiveTab,
        label: isSmm ? "Live Ops" : isFieldCrew ? "Quick Drop" : "Media Desk",
        count: assetCount,
        icon: <UploadCloud className="h-3.5 w-3.5" />,
      },
      {
        id: "control-room" as ActiveTab,
        label: "Studio",
        badge: isStudioProcessing
          ? ("processing" as const)
          : studioStatus === "error"
          ? ("error" as const)
          : isStudioReady
          ? ("ready" as const)
          : undefined,
        icon: <SlidersHorizontal className="h-3.5 w-3.5" />,
      },
      {
        id: "chat" as ActiveTab,
        label: "Team Chat",
        icon: <MessageSquare className="h-3.5 w-3.5" />,
      },
    ] as {
      id: ActiveTab;
      label: string;
      count?: number;
      badge?: "ready" | "processing" | "error";
      icon: React.ReactNode;
    }[]
  ).filter((item) => canSeeTab(item.id));

  const activeLogoSrc = getFestivalLogoSrc(activeBrand);
  const isActiveUntold = activeBrand.festival_id.includes("untold");

  return (
    <header className="sticky top-0 z-40 w-full border-b border-ink/[0.09] bg-canvas/80 backdrop-blur-xl">
      <div className="flex h-16 w-full items-center justify-between gap-4 px-5 sm:px-8 lg:px-12 xl:px-16 2xl:px-20">
        {/* LEFT SECTION — Transforms completely between Global Hub & Community Workspace */}
        {isGlobalMode ? (
          <div className="flex items-center gap-3 shrink-0">
            <button
              type="button"
              onClick={() => onSelectTab(homeTab)}
              className="flex items-center rounded-lg py-1 transition-opacity hover:opacity-85"
              aria-label="RUSH — Home"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/brand/rush-logo-dark.png"
                alt="rush"
                className="h-7 w-auto object-contain"
              />
            </button>
          </div>
        ) : (
          <div className="flex items-center gap-2.5 shrink-0">
            {canSeeTab("festivals") ? (
              <button
                type="button"
                onClick={() => onSelectTab("festivals")}
                className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.09] bg-surface px-3 py-1.5 text-[12.5px] font-medium text-ink-soft transition-colors hover:border-ink/[0.2] hover:text-ink"
                title="Back to all communities"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Communities</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => onSelectTab(homeTab)}
                className="flex items-center py-1 transition-opacity hover:opacity-85"
                aria-label="RUSH — Home"
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src="/brand/rush-logo-dark.png"
                  alt="rush"
                  className="h-6 w-auto object-contain"
                />
              </button>
            )}

            <span className="text-ink/18 select-none">/</span>

            {/* Official Festival Logo Switcher (No plain colored dots!) */}
            <div className="relative" ref={festRef}>
              <button
                type="button"
                onClick={() => setFestOpen((v) => !v)}
                className="group flex items-center gap-2.5 rounded-full border border-ink/[0.09] bg-surface px-3 py-1.5 text-[13px] font-medium text-ink transition-colors hover:border-ink/[0.22]"
                aria-expanded={festOpen}
                aria-label="Switch festival community"
              >
                {activeLogoSrc ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={activeLogoSrc}
                    alt={activeBrand.name}
                    className={`${
                      isActiveUntold ? "h-3 max-w-[74px]" : "h-5 max-w-[72px]"
                    } w-auto object-contain`}
                  />
                ) : (
                  <span
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: activeBrand.primary_color }}
                  />
                )}
                <span className="hidden sm:inline max-w-[130px] truncate text-[12.5px] font-semibold">
                  {activeBrand.name}
                </span>
                <ChevronDown className="h-3.5 w-3.5 text-ink-2 group-hover:text-ink" />
              </button>

              {festOpen && (
                <div className="absolute left-0 mt-2 w-64 overflow-hidden rounded-2xl border border-ink/[0.1] bg-surface p-1.5 shadow-[0_24px_60px_rgba(0,0,0,0.65)]">
                  <div className="px-3 py-1.5 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ink-2">
                    Switch community
                  </div>
                  {festivals.map((fest) => {
                    const isSelected =
                      fest.festival_id === activeBrand.festival_id;
                    const isUnlocked =
                      !fest.has_password ||
                      Boolean(unlockedFestivalIds[fest.festival_id]);
                    const logoSrc = getFestivalLogoSrc(fest);
                    const isUntold = fest.festival_id.includes("untold");
                    return (
                      <button
                        key={fest.festival_id}
                        type="button"
                        onClick={() => {
                          onSelectFestival(fest.festival_id);
                          setFestOpen(false);
                        }}
                        className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left transition-colors ${
                          isSelected
                            ? "bg-accent/18 text-ink"
                            : "text-ink-2 hover:bg-elevated hover:text-ink"
                        }`}
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <div className="flex h-8 w-10 shrink-0 items-center justify-center rounded-lg bg-well px-1.5 border border-ink/[0.07]">
                            {logoSrc ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img
                                src={logoSrc}
                                alt={fest.name}
                                className={`${
                                  isUntold ? "h-2.5" : "h-5"
                                } w-auto max-w-full object-contain`}
                              />
                            ) : (
                              <span
                                className="h-2.5 w-2.5 rounded-full"
                                style={{ backgroundColor: fest.primary_color }}
                              />
                            )}
                          </div>
                          <div className="min-w-0">
                            <div className="truncate text-[13px] font-semibold text-ink">
                              {fest.name}
                            </div>
                            <div className="truncate text-[11px] text-ink-2">
                              {isUnlocked ? fest.location : "Locked · Access code required"}
                            </div>
                          </div>
                        </div>
                        {isSelected ? (
                          <Check className="h-3.5 w-3.5 shrink-0 text-accent" />
                        ) : !isUnlocked ? (
                          <Lock className="h-3.5 w-3.5 shrink-0 text-ink-2" />
                        ) : null}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}

        {/* CENTER SECTION — Context-Aware Navigation Pills */}
        <nav
          className="hidden md:flex items-center rounded-full border border-ink/[0.08] bg-surface p-1"
          aria-label={isGlobalMode ? "Global navigation" : "Community workspace"}
        >
          {(isGlobalMode ? globalItems : workspaceItems).map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                aria-current={active ? "page" : undefined}
                className={`flex h-9 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-4 text-[13px] font-medium transition-colors ${
                  active
                    ? "bg-ink text-canvas"
                    : "text-ink-2 hover:text-ink"
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
                {"count" in item &&
                  typeof item.count === "number" &&
                  item.count > 0 && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 text-[10.5px] tabular-nums ${
                        active
                          ? "bg-canvas/10 text-canvas"
                          : "bg-well text-ink-2"
                      }`}
                    >
                      {item.count}
                    </span>
                  )}
                {"badge" in item && item.badge === "ready" && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.04em] ${
                      active
                        ? "bg-black/25 text-emerald-200"
                        : "bg-emerald-500/20 text-emerald-300"
                    }`}
                  >
                    Ready
                  </span>
                )}
                {"badge" in item && item.badge === "processing" && (
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.04em] ${
                      active
                        ? "bg-black/25 text-amber-200"
                        : "bg-amber-500/20 text-amber-300"
                    }`}
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-amber-400 animate-pulse" />
                    Processing
                  </span>
                )}
                {"badge" in item && item.badge === "error" && (
                  <span className="h-2 w-2 rounded-full bg-rose-500" />
                )}
              </button>
            );
          })}
        </nav>

        {/* RIGHT SECTION — Contextual Actions + Role Profile */}
        <div className="flex items-center gap-2 shrink-0">
          {/* Inside a community: show contextual Mobile QR & quick For You button */}
          {!isGlobalMode && (
            <>
              {canSeeTab("for-you") && (
                <button
                  type="button"
                  onClick={() => onSelectTab("for-you")}
                  title="Explore For You Feed"
                  className="hidden lg:inline-flex items-center gap-1.5 rounded-full border border-ink/[0.09] bg-surface px-3 py-1.5 text-[12.5px] font-medium text-ink-soft transition-colors hover:border-ink/[0.2] hover:text-ink"
                >
                  <Sparkles className="h-3.5 w-3.5 text-accent" />
                  <span>For You</span>
                </button>
              )}

              <button
                type="button"
                onClick={onOpenQr}
                aria-label="Mobile QR Upload"
                title="Upload from phone via QR"
                className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.09] bg-surface px-3 py-1.5 text-[12.5px] font-medium text-ink transition-colors hover:border-ink/[0.22] hover:bg-accent/15"
              >
                <QrCode className="h-3.5 w-3.5 text-accent" />
                <span className="hidden xl:inline">Mobile QR</span>
              </button>
            </>
          )}

          {onLogout && (
            <button
              type="button"
              onClick={onLogout}
              title={
                userName
                  ? `${userName}${userRole ? ` · ${userRole}` : ""} — Switch role / Sign out`
                  : "Sign out"
              }
              aria-label="Sign out"
              className="inline-flex items-center gap-2 rounded-full border border-ink/[0.09] bg-surface px-3 py-1.5 text-[12.5px] font-medium text-ink-soft transition-colors hover:border-ink/[0.22] hover:text-ink"
            >
              {userRoleCode && (
                <span className="rounded-full bg-accent/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-accent-soft">
                  {userRoleCode}
                </span>
              )}
              <span className="hidden xl:inline">{userName || "Sign out"}</span>
              <LogOut className="h-3.5 w-3.5 text-ink-2" />
            </button>
          )}
        </div>
      </div>

      {/* Mobile horizontal nav rail */}
      <div className="no-scrollbar fade-x flex md:hidden items-center gap-1.5 overflow-x-auto px-4 pb-2.5">
        {(isGlobalMode ? globalItems : workspaceItems).map((item) => {
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTab(item.id)}
              aria-current={active ? "page" : undefined}
              className={`shrink-0 inline-flex h-10 items-center gap-1.5 whitespace-nowrap rounded-full px-4 text-[13px] font-medium ${
                active
                  ? "bg-ink text-canvas"
                  : "bg-surface text-ink-2"
              }`}
            >
              {item.icon}
              <span>{item.label}</span>
              {"badge" in item && item.badge === "ready" && (
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              )}
              {"badge" in item && item.badge === "processing" && (
                <span className="h-1.5 w-1.5 rounded-full bg-amber-400 animate-pulse" />
              )}
            </button>
          );
        })}
      </div>
    </header>
  );
}
