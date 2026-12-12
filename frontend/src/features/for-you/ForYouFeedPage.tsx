"use client";

import React, { useMemo, useState } from "react";
import {
  Heart,
  MessageCircle,
  Clock,
  Play,
  Send,
  Layers,
  LayoutGrid,
  Rows3,
  Bookmark,
  Share2,
  X,
  Check,
} from "lucide-react";
import { FeedPost } from "@/data/community";
import { BrandProfile } from "@/types/contracts";
import { resolveMediaUrl } from "@/lib/api";
import { OFFICIAL_FESTIVAL_LOGOS } from "@/features/ingest-brand/FestivalMark";

interface ForYouFeedPageProps {
  posts: FeedPost[];
  festivals: BrandProfile[];
  onToggleLike: (postId: string) => void;
  onAddComment: (postId: string, text: string) => void;
  onSelectFestival: (festivalId: string) => void;
}

export function ForYouFeedPage({
  posts,
  festivals,
  onToggleLike,
  onAddComment,
  onSelectFestival,
}: ForYouFeedPageProps) {
  const [filter, setFilter] = useState<"all" | "fastest" | "reel" | "carousel">(
    "all"
  );
  const [selectedFestival, setSelectedFestival] = useState<string>("all");
  const [viewMode, setViewMode] = useState<"explore" | "stream">("explore");
  const [modalPostId, setModalPostId] = useState<string | null>(null);
  const [savedIds, setSavedIds] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [commentDraft, setCommentDraft] = useState("");
  const [openCommentsId, setOpenCommentsId] = useState<string | null>(null);

  const festivalHighlights = useMemo(() => {
    return festivals
      .map((f) => {
        const fPosts = posts.filter((p) => p.festival_id === f.festival_id);
        const totalLikes = fPosts.reduce((sum, p) => sum + p.likes, 0);
        const fastest =
          fPosts.length > 0
            ? Math.min(...fPosts.map((p) => p.turnaround_sec))
            : null;
        return {
          festival: f,
          postsCount: fPosts.length,
          totalLikes,
          fastest,
        };
      })
      .sort((a, b) => b.totalLikes - a.totalLikes);
  }, [festivals, posts]);

  const displayedPosts = useMemo(() => {
    let list = [...posts];
    if (selectedFestival !== "all") {
      list = list.filter((p) => p.festival_id === selectedFestival);
    }
    if (filter === "reel") list = list.filter((p) => p.format === "reel");
    if (filter === "carousel")
      list = list.filter((p) => p.format === "carousel");
    if (filter === "fastest") {
      list.sort((a, b) => a.turnaround_sec - b.turnaround_sec);
    }
    return list;
  }, [posts, filter, selectedFestival]);

  const modalPost = useMemo(
    () => posts.find((p) => p.id === modalPostId) ?? null,
    [posts, modalPostId]
  );

  const submitComment = (postId: string) => {
    const trimmed = commentDraft.trim();
    if (!trimmed) return;
    onAddComment(postId, trimmed);
    setCommentDraft("");
  };

  const handleShare = (post: FeedPost) => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard
        .writeText(`${post.festival_name} — ${post.headline}\n${post.caption}`)
        .catch(() => {});
    }
    setCopiedId(post.id);
    setTimeout(() => setCopiedId((prev) => (prev === post.id ? null : prev)), 1800);
  };

  const isPlayableReel = (post: FeedPost) =>
    post.format === "reel" &&
    Boolean(post.media_url) &&
    (post.media_url!.endsWith(".mp4") ||
      post.media_url!.startsWith("blob:") ||
      post.media_url!.includes("/storage/"));

  return (
    <div className="w-full pt-6 pb-20">
      {/* Instagram-style Festival Story Rings Header */}
      <div className="mb-7 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-3xl sm:text-[38px] font-bold tracking-[-0.03em] text-ink">
            For You
          </h1>
          <p className="mt-1 text-[14.5px] text-ink-2">
            Live festival drops from every stage — tap any drop to watch, like,
            or inspect turnaround speed.
          </p>
        </div>

        {/* View Toggle: Instagram Explore Grid vs Classic Stream */}
        <div className="inline-flex self-start rounded-full border border-ink/[0.08] bg-surface p-1">
          <button
            type="button"
            onClick={() => setViewMode("explore")}
            className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12.5px] font-medium transition-colors ${
              viewMode === "explore"
                ? "bg-ink text-canvas"
                : "text-ink-2 hover:text-ink"
            }`}
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            <span>Explore</span>
          </button>
          <button
            type="button"
            onClick={() => setViewMode("stream")}
            className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[12.5px] font-medium transition-colors ${
              viewMode === "stream"
                ? "bg-ink text-canvas"
                : "text-ink-2 hover:text-ink"
            }`}
          >
            <Rows3 className="h-3.5 w-3.5" />
            <span>Feed</span>
          </button>
        </div>
      </div>

      {/* Festival Stories / Leaderboard Strip (with Real Official Logos — zero plain dots!) */}
      <div className="no-scrollbar mb-7 flex items-center gap-3 overflow-x-auto pb-2">
        <button
          type="button"
          onClick={() => setSelectedFestival("all")}
          className={`flex shrink-0 items-center gap-3 rounded-2xl border px-4 py-3 text-left transition-all ${
            selectedFestival === "all"
              ? "border-ink/50 bg-ink/[0.06] text-ink"
              : "border-ink/[0.08] bg-surface text-ink-2 hover:border-ink/[0.18]"
          }`}
        >
          <div className="flex h-11 w-11 items-center justify-center rounded-full border-2 border-accent bg-well text-[12px] font-bold text-ink">
            ALL
          </div>
          <div>
            <div className="text-[13.5px] font-semibold text-ink">
              All Festivals
            </div>
            <div className="text-[11.5px] text-ink-2">
              {posts.length} live drops
            </div>
          </div>
        </button>

        {festivalHighlights.map((row, idx) => {
          const logoSrc = OFFICIAL_FESTIVAL_LOGOS[row.festival.festival_id];
          const isUntold = row.festival.festival_id.includes("untold");
          const isSelected = selectedFestival === row.festival.festival_id;
          return (
            <button
              key={row.festival.festival_id}
              type="button"
              onClick={() =>
                setSelectedFestival(isSelected ? "all" : row.festival.festival_id)
              }
              className={`flex shrink-0 items-center gap-3.5 rounded-2xl border px-4 py-3 text-left transition-all ${
                isSelected
                  ? "border-ink/50 bg-ink/[0.06]"
                  : "border-ink/[0.08] bg-surface hover:border-ink/[0.2]"
              }`}
            >
              {/* Instagram Story Ring Avatar with Official Festival Logo */}
              <div
                className="relative flex h-12 w-12 shrink-0 items-center justify-center rounded-full p-[2px]"
                style={{
                  background: isSelected
                    ? "var(--color-accent)"
                    : "linear-gradient(135deg, var(--color-accent) 0%, var(--color-accent-soft) 100%)",
                }}
              >
                <div className="flex h-full w-full items-center justify-center rounded-full bg-well p-1.5">
                  {logoSrc ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={logoSrc}
                      alt={row.festival.name}
                      className={`${
                        isUntold ? "h-2.5" : "h-7"
                      } w-auto max-w-full object-contain ${
                        row.festival.festival_id.includes("tomorrowland")
                          ? "brightness-0 invert"
                          : ""
                      }`}
                    />
                  ) : (
                    <span className="text-[10px] font-bold text-ink">
                      {row.festival.name.slice(0, 2)}
                    </span>
                  )}
                </div>
                <span className="absolute -bottom-1.5 -right-2 flex h-5 min-w-6 items-center justify-center rounded-full border-2 border-well bg-ink px-1 text-[10px] font-bold text-canvas">
                  #{idx + 1}
                </span>
              </div>

              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  {/* Name as text: the logo already sits in the ring, and dark logos vanish on the dark card */}
                  <span className="whitespace-nowrap text-[13.5px] font-semibold text-ink">
                    {row.festival.name}
                  </span>
                </div>
                <div className="mt-0.5 flex items-center gap-2 text-[11.5px] text-ink-2">
                  <span className="tabular-nums text-ink font-medium">
                    {row.totalLikes.toLocaleString("en-US")} likes
                  </span>
                  {row.fastest !== null && (
                    <>
                      <span>·</span>
                      <span className="tabular-nums text-accent-soft">
                        {row.fastest.toFixed(1)}s best
                      </span>
                    </>
                  )}
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Category Filter Pills */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { id: "all", label: "For You" },
              { id: "reel", label: "Reels" },
              { id: "carousel", label: "Carousels" },
              { id: "fastest", label: "Fastest Drops" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setFilter(tab.id)}
              className={`rounded-full px-4 py-1.5 text-[13px] font-medium transition-colors ${
                filter === tab.id
                  ? "bg-ink text-canvas"
                  : "border border-ink/[0.07] bg-surface text-ink-2 hover:text-ink"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <span className="text-[12px] text-ink-2">
          {displayedPosts.length} {displayedPosts.length === 1 ? "drop" : "drops"}
        </span>
      </div>

      {/* EMPTY STATE when live DB has no published drops yet */}
      {displayedPosts.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-[22px] border border-dashed border-ink/[0.1] bg-surface px-6 py-14 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-well text-accent">
            <Layers className="h-5 w-5" />
          </div>
          <h2 className="mt-4 text-lg font-semibold text-ink">
            No published drops yet
          </h2>
          <p className="mt-1.5 max-w-sm text-[13.5px] leading-relaxed text-ink-2">
            Upload real stage photos or videos inside a festival workspace, generate a package in Studio, and hit{" "}
            <strong className="text-ink">Publish to For You</strong> to see drops go live here.
          </p>
        </div>
      ) : viewMode === "explore" ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 2xl:grid-cols-4">
          {displayedPosts.map((post) => {
            const logoSrc = OFFICIAL_FESTIVAL_LOGOS[post.festival_id];
            const isUntold = post.festival_id.includes("untold");
            return (
              <div
                key={post.id}
                role="button"
                tabIndex={0}
                onClick={() => setModalPostId(post.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setModalPostId(post.id);
                  }
                }}
                className="group relative aspect-[4/5] w-full cursor-pointer overflow-hidden rounded-[14px] sm:rounded-[18px] bg-surface border border-ink/[0.06] focus:outline-none focus:ring-2 focus:ring-accent"
              >
                {/* Media Thumbnail */}
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={resolveMediaUrl(post.image_url)}
                  alt={post.headline}
                  className="h-full w-full object-cover transition-transform duration-500 ease-out group-hover:scale-[1.04]"
                />
                <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/85 via-black/10 to-black/25" />

                {/* Top-right Instagram Format Icon (Reel Play vs Multi-Slide Carousel) */}
                <div className="absolute right-3 top-3 flex items-center gap-1.5">
                  <span className="inline-flex items-center gap-1 rounded-full bg-black/55 px-2 py-0.5 text-[10.5px] font-medium text-white backdrop-blur-md">
                    <Clock className="h-2.5 w-2.5 text-accent-soft" />
                    {post.turnaround_sec.toFixed(0)}s
                  </span>
                  <span className="flex h-7 w-7 items-center justify-center rounded-full bg-black/55 text-white backdrop-blur-md">
                    {post.format === "reel" ? (
                      <Play className="h-3.5 w-3.5 fill-white" />
                    ) : (
                      <Layers className="h-3.5 w-3.5" />
                    )}
                  </span>
                </div>

                {/* Top-left Official Festival Logo */}
                <div className="absolute left-3 top-3 rounded-full bg-black/50 px-2.5 py-1 backdrop-blur-md">
                  {logoSrc ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={logoSrc}
                      alt={post.festival_name}
                      className={`${
                        isUntold ? "h-2.5 max-w-[66px]" : "h-4 max-w-[68px]"
                      } w-auto object-contain`}
                    />
                  ) : (
                    <span className="text-[10.5px] font-semibold text-white">
                      {post.festival_name}
                    </span>
                  )}
                </div>

                {/* Bottom Overlay: Headline + Quick Hover Stats */}
                <div className="absolute inset-x-3.5 bottom-3.5">
                  <div className="text-[10px] font-medium uppercase tracking-[0.08em] text-white/75">
                    {post.stage_name}
                  </div>
                  <div className="mt-0.5 text-[16px] sm:text-[18px] font-bold uppercase leading-tight tracking-[-0.02em] text-white">
                    {post.headline}
                  </div>

                  <div className="mt-2 flex items-center justify-between text-[12px] font-semibold text-white/90">
                    <div className="flex items-center gap-3">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onToggleLike(post.id);
                        }}
                        className={`inline-flex items-center gap-1 transition-colors ${
                          post.liked_by_me
                            ? "text-accent"
                            : "text-white/90 hover:text-accent"
                        }`}
                      >
                        <Heart
                          className={`h-3.5 w-3.5 ${
                            post.liked_by_me ? "fill-accent" : ""
                          }`}
                        />
                        <span className="tabular-nums">
                          {post.likes.toLocaleString("en-US")}
                        </span>
                      </button>
                      <span className="inline-flex items-center gap-1 text-white/80">
                        <MessageCircle className="h-3.5 w-3.5" />
                        <span className="tabular-nums">
                          {post.comments.length}
                        </span>
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        /* VIEW 2: INSTAGRAM FEED STREAM (Single-column centered mobile-like feed) */
        <div className="mx-auto max-w-[540px] space-y-6">
          {displayedPosts.map((post) => {
            const logoSrc = OFFICIAL_FESTIVAL_LOGOS[post.festival_id];
            const isUntold = post.festival_id.includes("untold");
            const commentsOpen = openCommentsId === post.id;
            const playable = isPlayableReel(post);
            return (
              <article
                key={post.id}
                className="overflow-hidden rounded-[24px] border border-ink/[0.08] bg-surface"
              >
                {/* Post Header */}
                <div className="flex items-center justify-between px-4 py-3">
                  <button
                    type="button"
                    onClick={() => onSelectFestival(post.festival_id)}
                    className="flex items-center gap-2.5 text-left hover:opacity-80"
                  >
                    <div className="flex h-9 w-9 items-center justify-center rounded-full border border-accent/60 bg-well p-1">
                      {logoSrc ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={logoSrc}
                          alt={post.festival_name}
                          className={`${
                            isUntold ? "h-2" : "h-5"
                          } w-auto object-contain`}
                        />
                      ) : (
                        <span className="text-[10px] font-bold">
                          {post.festival_name.slice(0, 2)}
                        </span>
                      )}
                    </div>
                    <div>
                      <div className="text-[13.5px] font-semibold text-ink">
                        {post.festival_name}
                      </div>
                      <div className="text-[11px] text-ink-2">
                        {post.stage_name} · {post.artist_name}
                      </div>
                    </div>
                  </button>
                  <span className="inline-flex items-center gap-1 rounded-full bg-well px-2.5 py-1 text-[11px] font-medium text-accent-soft">
                    <Clock className="h-3 w-3" />
                    {post.turnaround_label}
                  </span>
                </div>

                {/* Media Frame */}
                <div className="relative aspect-[4/5] w-full bg-well">
                  {playable ? (
                    <video
                      src={resolveMediaUrl(post.media_url!)}
                      poster={resolveMediaUrl(post.image_url)}
                      controls
                      playsInline
                      muted
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={resolveMediaUrl(post.image_url)}
                      alt={post.headline}
                      className="h-full w-full object-cover"
                    />
                  )}
                  <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/75 via-transparent to-transparent" />
                  <div
                    className={`pointer-events-none absolute inset-x-4 ${
                      playable ? "bottom-14" : "bottom-4"
                    }`}
                  >
                    <div className="text-[20px] font-bold uppercase tracking-[-0.02em] text-white">
                      {post.headline}
                    </div>
                  </div>
                </div>

                {/* Instagram Action Row */}
                <div className="p-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-4">
                      <button
                        type="button"
                        onClick={() => onToggleLike(post.id)}
                        className={`transition-transform active:scale-110 ${
                          post.liked_by_me
                            ? "text-accent"
                            : "text-ink hover:text-accent"
                        }`}
                        aria-label="Like"
                      >
                        <Heart
                          className={`h-5 w-5 ${
                            post.liked_by_me ? "fill-accent" : ""
                          }`}
                        />
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setOpenCommentsId(commentsOpen ? null : post.id)
                        }
                        className="text-ink hover:text-accent-soft"
                        aria-label="Comments"
                      >
                        <MessageCircle className="h-5 w-5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleShare(post)}
                        className="text-ink hover:text-accent-soft"
                        aria-label="Share"
                      >
                        {copiedId === post.id ? (
                          <Check className="h-5 w-5 text-emerald-400" />
                        ) : (
                          <Share2 className="h-5 w-5" />
                        )}
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setSavedIds((prev) => ({
                          ...prev,
                          [post.id]: !prev[post.id],
                        }))
                      }
                      className="text-ink hover:text-accent"
                      aria-label="Save"
                    >
                      <Bookmark
                        className={`h-5 w-5 ${
                          savedIds[post.id] ? "fill-accent text-accent" : ""
                        }`}
                      />
                    </button>
                  </div>

                  <div className="mt-2.5 text-[13px] font-semibold tabular-nums text-ink">
                    {post.likes.toLocaleString("en-US")} likes
                  </div>

                  <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-soft">
                    <span className="mr-1.5 font-semibold text-ink">
                      {post.festival_name}
                    </span>
                    {post.caption}
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5 text-[12px] text-accent-soft">
                    {post.hashtags.map((tag) => (
                      <span key={tag}>{tag}</span>
                    ))}
                  </div>

                  {commentsOpen && (
                    <div className="mt-3.5 space-y-2.5 border-t border-ink/[0.07] pt-3">
                      {post.comments.map((c) => (
                        <div key={c.id} className="text-[12.5px]">
                          <span className="font-semibold text-ink">
                            {c.author}
                          </span>{" "}
                          <span className="text-ink-soft">{c.text}</span>
                        </div>
                      ))}
                      <div className="flex items-center gap-2 pt-1">
                        <input
                          type="text"
                          value={commentDraft}
                          onChange={(e) => setCommentDraft(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") {
                              e.preventDefault();
                              submitComment(post.id);
                            }
                          }}
                          placeholder="Add a comment..."
                          className="flex-1 rounded-full border border-ink/[0.1] bg-well px-3.5 py-2 text-[12.5px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => submitComment(post.id)}
                          className="flex h-8 w-8 items-center justify-center rounded-full bg-accent text-on-accent"
                          aria-label="Post comment"
                        >
                          <Send className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* INSTAGRAM POST LIGHTBOX MODAL (when tapping any tile in Explore Grid) */}
      {modalPost && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-md"
          onClick={() => setModalPostId(null)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="grid max-h-[90vh] w-full max-w-[920px] grid-cols-1 overflow-hidden rounded-[26px] border border-ink/[0.12] bg-surface shadow-2xl md:grid-cols-12"
          >
            {/* Left: Full Media Player */}
            <div className="relative flex items-center justify-center bg-well md:col-span-7">
              {isPlayableReel(modalPost) ? (
                <video
                  src={resolveMediaUrl(modalPost.media_url!)}
                  poster={resolveMediaUrl(modalPost.image_url)}
                  controls
                  autoPlay
                  playsInline
                  muted
                  className="max-h-[82vh] w-full object-contain"
                />
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={resolveMediaUrl(modalPost.image_url)}
                  alt={modalPost.headline}
                  className="max-h-[82vh] w-full object-cover"
                />
              )}
            </div>

            {/* Right: Instagram Details & Comments Panel */}
            <div className="flex flex-col justify-between border-t border-ink/[0.08] md:col-span-5 md:border-l md:border-t-0">
              <div>
                {/* Modal Top Bar */}
                <div className="flex items-center justify-between border-b border-ink/[0.08] px-5 py-4">
                  <button
                    type="button"
                    onClick={() => {
                      setModalPostId(null);
                      onSelectFestival(modalPost.festival_id);
                    }}
                    className="flex items-center gap-2.5 text-left hover:opacity-85"
                  >
                    {OFFICIAL_FESTIVAL_LOGOS[modalPost.festival_id] ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={OFFICIAL_FESTIVAL_LOGOS[modalPost.festival_id]}
                        alt={modalPost.festival_name}
                        className={`${
                          modalPost.festival_id.includes("untold")
                            ? "h-3.5 max-w-[90px]"
                            : "h-6 max-w-[96px]"
                        } w-auto object-contain`}
                      />
                    ) : (
                      <span className="text-[14px] font-bold text-ink">
                        {modalPost.festival_name}
                      </span>
                    )}
                    <span className="rounded-full bg-accent/15 px-2 py-0.5 text-[10.5px] font-semibold text-accent-soft">
                      {modalPost.turnaround_sec.toFixed(1)}s
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setModalPostId(null)}
                    className="rounded-full p-1.5 text-ink-2 hover:bg-elevated hover:text-ink"
                    aria-label="Close"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                {/* Caption + Comments */}
                <div className="max-h-[380px] space-y-4 overflow-y-auto px-5 py-4">
                  <div>
                    <div className="text-[11px] font-medium uppercase tracking-[0.08em] text-ink-2">
                      {modalPost.stage_name} · {modalPost.artist_name}
                    </div>
                    <h3 className="mt-1 text-lg font-bold uppercase tracking-[-0.02em] text-ink">
                      {modalPost.headline}
                    </h3>
                    <p className="mt-2 text-[13.5px] leading-relaxed text-ink-soft">
                      {modalPost.caption}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5 text-[12px] text-accent-soft">
                      {modalPost.hashtags.map((tag) => (
                        <span key={tag}>{tag}</span>
                      ))}
                    </div>
                  </div>

                  <div className="border-t border-ink/[0.07] pt-3 space-y-3">
                    {modalPost.comments.length === 0 ? (
                      <p className="text-[12.5px] text-ink-2">
                        No comments yet. Start the thread below.
                      </p>
                    ) : (
                      modalPost.comments.map((c) => (
                        <div key={c.id} className="text-[13px] leading-snug">
                          <span className="font-semibold text-ink">
                            {c.author}
                          </span>{" "}
                          <span className="text-[11px] text-ink-2">
                            {c.festival_tag}
                          </span>
                          <p className="mt-0.5 text-ink-soft">{c.text}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>

              {/* Bottom Actions & Comment Composer */}
              <div className="border-t border-ink/[0.08] px-5 py-3.5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-4">
                    <button
                      type="button"
                      onClick={() => onToggleLike(modalPost.id)}
                      className={`inline-flex items-center gap-1.5 text-[13px] font-semibold ${
                        modalPost.liked_by_me
                          ? "text-accent"
                          : "text-ink hover:text-accent"
                      }`}
                    >
                      <Heart
                        className={`h-5 w-5 ${
                          modalPost.liked_by_me ? "fill-accent" : ""
                        }`}
                      />
                      <span className="tabular-nums">
                        {modalPost.likes.toLocaleString("en-US")}
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleShare(modalPost)}
                      className="text-ink-2 hover:text-ink"
                      aria-label="Copy caption"
                    >
                      {copiedId === modalPost.id ? (
                        <Check className="h-4 w-4 text-emerald-400" />
                      ) : (
                        <Share2 className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      setSavedIds((prev) => ({
                        ...prev,
                        [modalPost.id]: !prev[modalPost.id],
                      }))
                    }
                    className="text-ink-2 hover:text-accent"
                    aria-label="Save drop"
                  >
                    <Bookmark
                      className={`h-5 w-5 ${
                        savedIds[modalPost.id]
                          ? "fill-accent text-accent"
                          : ""
                      }`}
                    />
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={commentDraft}
                    onChange={(e) => setCommentDraft(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        submitComment(modalPost.id);
                      }
                    }}
                    placeholder="Add a comment..."
                    className="flex-1 rounded-full border border-ink/[0.1] bg-well px-3.5 py-2 text-[12.5px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => submitComment(modalPost.id)}
                    className="flex h-8 w-8 items-center justify-center rounded-full bg-accent text-on-accent hover:bg-accent-hover"
                    aria-label="Post comment"
                  >
                    <Send className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
