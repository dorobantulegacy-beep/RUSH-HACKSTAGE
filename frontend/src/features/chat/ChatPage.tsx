"use client";

import React, { useState, useMemo, useRef, useEffect } from "react";
import { Hash, Send, Lock, Globe, Paperclip } from "lucide-react";
import { ChatChannel } from "@/data/community";
import { BrandProfile } from "@/types/contracts";
import { getFestivalLogoSrc } from "@/features/ingest-brand/FestivalMark";

interface ChatPageProps {
  activeBrand: BrandProfile;
  channels: ChatChannel[];
  isBackendLive: boolean;
  isFestivalLocked?: boolean;
  canAccessCrossFestival?: boolean;
  onUnlockFestival?: (festivalId: string, password: string) => Promise<boolean>;
  onRefreshChannel?: (channelId: string) => void;
  onSendMessage: (channelId: string, text: string) => void;
}

export function ChatPage({
  activeBrand,
  channels,
  isBackendLive,
  isFestivalLocked = false,
  canAccessCrossFestival = true,
  onUnlockFestival,
  onRefreshChannel,
  onSendMessage,
}: ChatPageProps) {
  const [scope, setScope] = useState<"festival" | "inter">("festival");
  const [selectedChannelId, setSelectedChannelId] = useState<string>("");
  const [draft, setDraft] = useState("");
  const [unlockPass, setUnlockPass] = useState("");
  const [unlockErr, setUnlockErr] = useState<string | null>(null);
  const [unlocking, setUnlocking] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  const cleanChannelName = (name: string) => name.replace(/^#/, "");
  const formatMsgTime = (raw: string) => {
    if (!raw || raw.length <= 8) return raw;
    const d = new Date(raw);
    if (Number.isNaN(d.getTime())) return raw;
    return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  };

  const scopedChannels = useMemo(() => {
    if (scope === "inter") {
      return channels.filter((c) => c.scope === "inter");
    }
    return channels.filter(
      (c) => c.scope === "festival" && c.festival_id === activeBrand.festival_id
    );
  }, [channels, scope, activeBrand.festival_id]);

  const activeChannel = useMemo(() => {
    return (
      scopedChannels.find((c) => c.id === selectedChannelId) ??
      scopedChannels[0]
    );
  }, [scopedChannels, selectedChannelId]);

  useEffect(() => {
    if (!isBackendLive || !activeChannel?.id || !onRefreshChannel) return;
    onRefreshChannel(activeChannel.id);
    const id = setInterval(() => {
      onRefreshChannel(activeChannel.id);
    }, 3000);
    return () => clearInterval(id);
  }, [isBackendLive, activeChannel?.id, onRefreshChannel]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activeChannel?.messages.length, activeChannel?.id]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = draft.trim();
    if (!trimmed || !activeChannel) return;
    onSendMessage(activeChannel.id, trimmed);
    setDraft("");
  };

  const brandLogo = getFestivalLogoSrc(activeBrand);

  return (
    <div className="w-full pt-6 pb-16">
      {/* Header + Scope Toggle */}
      <div className="flex flex-col gap-4 pb-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-3xl sm:text-[38px] font-bold tracking-[-0.035em] text-ink">
            Team Chat
          </h1>
          <p className="mt-1.5 text-[14.5px] text-ink-2">
            {scope === "festival"
              ? `Private isolated channels for the ${activeBrand.name} crew.`
              : "Direct cross-festival rooms connecting media teams on RUSH."}
          </p>
        </div>

        {canAccessCrossFestival && (
          <div className="inline-flex self-start rounded-full border border-ink/[0.08] bg-surface p-1">
            <button
              type="button"
              onClick={() => setScope("festival")}
              className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-[13px] font-medium transition-all ${
                scope === "festival"
                  ? "bg-ink text-canvas"
                  : "text-ink-2 hover:text-ink"
              }`}
            >
              <Lock className="h-3.5 w-3.5" />
              <span>{activeBrand.name}</span>
            </button>
            <button
              type="button"
              onClick={() => setScope("inter")}
              className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-[13px] font-medium transition-all ${
                scope === "inter"
                  ? "bg-ink text-canvas"
                  : "text-ink-2 hover:text-ink"
              }`}
            >
              <Globe className="h-3.5 w-3.5" />
              <span>Cross-Festival</span>
            </button>
          </div>
        )}
      </div>

      {/* Main 2-Pane Chat Card */}
      <div className="grid min-h-[calc(100vh-270px)] max-h-[600px] grid-cols-1 overflow-hidden rounded-[22px] border border-ink/[0.09] bg-surface/92 backdrop-blur-sm md:grid-cols-12">
        {/* Left Sidebar: Channels */}
        <aside className="border-b border-ink/[0.07] bg-surface p-4 md:col-span-4 md:border-b-0 md:border-r lg:col-span-3">
          <div className="px-2.5 pb-2.5 text-[11.5px] font-medium uppercase tracking-[0.06em] text-ink-2">
            {scope === "festival" ? "Private channels" : "Shared rooms"}
          </div>

          <div className="space-y-1">
            {scopedChannels.map((ch) => {
              const selected = activeChannel?.id === ch.id;
              return (
                <button
                  key={ch.id}
                  type="button"
                  onClick={() => setSelectedChannelId(ch.id)}
                  className={`flex w-full items-center justify-between rounded-2xl px-3 py-2.5 text-left transition-colors ${
                    selected
                      ? "bg-ink text-canvas"
                      : "text-ink-soft hover:bg-ink/[0.06] hover:text-ink"
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <Hash
                      className={`h-3.5 w-3.5 shrink-0 ${
                        selected ? "text-canvas/60" : "text-ink-2"
                      }`}
                    />
                    <span className="truncate text-[13.5px] font-medium">
                      {cleanChannelName(ch.name)}
                    </span>
                  </div>
                  {ch.unread && !selected ? (
                    <span
                      className="h-2 w-2 rounded-full shrink-0"
                      style={{ backgroundColor: activeBrand.primary_color }}
                    />
                  ) : null}
                </button>
              );
            })}
          </div>

          <div className="mt-6 rounded-2xl bg-elevated p-3.5 text-[12px] leading-relaxed text-ink-2">
            {scope === "festival" ? (
              <>
                Only the{" "}
                <strong className="text-ink">{activeBrand.name}</strong>{" "}
                team can read these messages.
              </>
            ) : (
              <>
                Posting on behalf of{" "}
                <strong className="text-ink">{activeBrand.name}</strong>{" "}
                to all festival teams.
              </>
            )}
          </div>
        </aside>

        {/* Right Pane: Conversation Stream */}
        <section className="flex flex-col md:col-span-8 lg:col-span-9">
          {activeChannel ? (
            <>
              {/* Channel Header */}
              <div className="flex items-center justify-between border-b border-ink/[0.07] px-6 py-4">
                <div>
                  <div className="flex items-center gap-1.5 text-[15px] font-semibold text-ink">
                    <Hash className="h-4 w-4 text-ink-2" />
                    <span>{cleanChannelName(activeChannel.name)}</span>
                  </div>
                  <p className="mt-0.5 text-[12.5px] text-ink-2">
                    {activeChannel.topic}
                  </p>
                </div>

                <div className="hidden sm:flex items-center gap-2">
                  {isBackendLive && (
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-accent/18 px-2.5 py-1 text-[11px] font-medium text-accent-soft">
                      <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                      Live 3s
                    </span>
                  )}
                  <span className="inline-flex items-center gap-2 rounded-full bg-well px-3 py-1.5 text-[11.5px] font-medium text-ink-2">
                    {scope === "festival" && brandLogo ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={brandLogo}
                        alt={activeBrand.name}
                        className="h-4 w-auto object-contain"
                      />
                    ) : (
                      <span>
                        {scope === "festival"
                          ? activeBrand.name
                          : "All Festivals"}
                      </span>
                    )}
                  </span>
                </div>
              </div>

              {/* Messages */}
              <div className="flex-1 space-y-5 overflow-y-auto px-6 py-6 max-h-[430px]">
                {activeChannel.messages.length === 0 ? (
                  <div className="flex h-full min-h-[260px] flex-col items-center justify-center text-center text-[13.5px] text-ink-2">
                    <p className="font-medium text-ink">
                      No messages in #{cleanChannelName(activeChannel.name)} yet.
                    </p>
                    <p className="mt-1 max-w-xs text-[12.5px]">
                      Send the first update below for the{" "}
                      {scope === "festival" ? activeBrand.name : "RUSH"} crew.
                    </p>
                  </div>
                ) : (
                  activeChannel.messages.map((msg) => (
                    <div
                      key={msg.id}
                      className={`flex flex-col ${
                        msg.is_me ? "items-end" : "items-start"
                      }`}
                    >
                      <div className="mb-1 flex items-center gap-2 text-[11.5px]">
                        <span
                          className="h-1.5 w-1.5 rounded-full"
                          style={{ backgroundColor: msg.accent_color }}
                        />
                        <span className="font-semibold text-ink">
                          {msg.author}
                        </span>
                        <span className="text-ink-2">
                          {msg.role_or_festival}
                        </span>
                        <span className="text-ink-soft">
                          · {formatMsgTime(msg.time)}
                        </span>
                      </div>

                      <div
                        className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-[13.5px] leading-relaxed ${
                          msg.is_me
                            ? "bg-elevated text-ink ring-1 ring-ink/10"
                            : "bg-well text-ink"
                        }`}
                      >
                        <p>{msg.text}</p>
                        {msg.attachment_label && (
                          <div className="mt-2 inline-flex items-center gap-1.5 rounded-full bg-surface/92 px-3 py-1 text-[11.5px] font-medium text-ink">
                            <Paperclip className="h-3 w-3 text-ink-2" />
                            {msg.attachment_label}
                          </div>
                        )}
                      </div>
                    </div>
                  ))
                )}
                <div ref={bottomRef} />
              </div>

              {/* Composer */}
              <form
                onSubmit={handleSubmit}
                className="border-t border-ink/[0.07] px-5 py-4"
              >
                <div className="flex items-center gap-2.5 rounded-full bg-well py-1.5 pl-4 pr-1.5">
                  <input
                    type="text"
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    placeholder={`Message #${cleanChannelName(activeChannel.name)}...`}
                    className="flex-1 bg-transparent text-[13.5px] text-ink placeholder-ink-2 focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={!draft.trim()}
                    className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-accent text-on-accent transition-opacity hover:bg-accent-hover disabled:opacity-30"
                    aria-label="Send message"
                  >
                    <Send className="h-3.5 w-3.5" />
                  </button>
                </div>
              </form>
            </>
          ) : scope === "festival" && isFestivalLocked && onUnlockFestival ? (
            <div className="flex flex-1 flex-col items-center justify-center p-8 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-accent/15 text-accent">
                <Lock className="h-5 w-5" />
              </div>
              <h3 className="mt-4 text-lg font-semibold text-ink">
                Private Chat · {activeBrand.name}
              </h3>
              <p className="mt-1 max-w-xs text-[13px] text-ink-2">
                Enter the community access code to unlock{" "}
                <strong className="text-ink">#general</strong>,{" "}
                <strong className="text-ink">#photo-video</strong>, and{" "}
                <strong className="text-ink">#live-approval</strong>.
              </p>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!unlockPass.trim()) return;
                  setUnlocking(true);
                  setUnlockErr(null);
                  const ok = await onUnlockFestival(
                    activeBrand.festival_id,
                    unlockPass.trim()
                  );
                  setUnlocking(false);
                  if (!ok) {
                    setUnlockErr("Incorrect access code for this community.");
                  } else {
                    setUnlockPass("");
                  }
                }}
                className="mt-5 flex w-full max-w-xs flex-col gap-2.5"
              >
                <input
                  type="password"
                  value={unlockPass}
                  onChange={(e) => setUnlockPass(e.target.value)}
                  placeholder="Enter community access code..."
                  className="w-full rounded-2xl border border-ink/[0.1] bg-well px-4 py-2.5 text-[13.5px] text-ink focus:border-accent focus:outline-none"
                />
                {unlockErr && (
                  <p className="text-[12px] text-rose-400">{unlockErr}</p>
                )}
                <button
                  type="submit"
                  disabled={unlocking || !unlockPass.trim()}
                  className="rounded-full bg-accent py-2.5 text-[13px] font-semibold text-on-accent hover:bg-accent-hover disabled:opacity-40"
                >
                  {unlocking ? "Verifying..." : "Unlock channels"}
                </button>
              </form>
            </div>
          ) : (
            <div className="flex flex-1 items-center justify-center p-8 text-[14px] text-ink-2">
              Select a channel on the left.
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
