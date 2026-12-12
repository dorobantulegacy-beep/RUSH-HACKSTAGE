"use client";

import React, { useState } from "react";
import { ArrowRight, Eye, EyeOff, Lock, ShieldCheck, User } from "lucide-react";
import { TeamRole } from "@/types/contracts";
import type { ActiveTab } from "@/features/ingest-brand/TopCommandBar";

export interface RushUserSession {
  name: string;
  email: string;
  role: TeamRole;
  roleLabel: string;
  loggedInAt: string;
}

export interface RoleAccessPolicy {
  id: TeamRole;
  label: string;
  shortCode: string;
  defaultTab: ActiveTab;
  allowedTabs: ActiveTab[];
  canCreateFestival: boolean;
  canApproveAndPublish: boolean;
  canSeeVenueMap: boolean;
  summary: string;
}

export const ROLE_POLICIES: Record<TeamRole, RoleAccessPolicy> = {
  organizer: {
    id: "organizer",
    label: "Organizer",
    shortCode: "ORG",
    defaultTab: "festivals",
    allowedTabs: ["festivals", "for-you", "upload", "brand", "chat", "control-room"],
    canCreateFestival: true,
    canApproveAndPublish: true,
    canSeeVenueMap: true,
    summary: "Full Access · Create spaces, 2.5D Venue Map, Brand DNA, Studio AI & Team Chat",
  },
  social_media: {
    id: "social_media",
    label: "Social Media",
    shortCode: "SMM",
    defaultTab: "festivals",
    allowedTabs: ["festivals", "for-you", "upload", "brand", "chat", "control-room"],
    canCreateFestival: false,
    canApproveAndPublish: true,
    canSeeVenueMap: true,
    summary: "Live Ops & Publishing · 2.5D Venue Map, Brand DNA, Studio AI & Team Chat",
  },
  photographer: {
    id: "photographer",
    label: "Photographer",
    shortCode: "PHOTO",
    defaultTab: "festivals",
    allowedTabs: ["festivals", "upload", "control-room", "chat", "for-you"],
    canCreateFestival: false,
    canApproveAndPublish: false,
    canSeeVenueMap: false,
    summary: "Field Photo Crew · Quick Drop uploads, Studio AI preview & private Team Chat",
  },
  videographer: {
    id: "videographer",
    label: "Videographer",
    shortCode: "VIDEO",
    defaultTab: "festivals",
    allowedTabs: ["festivals", "upload", "control-room", "chat", "for-you"],
    canCreateFestival: false,
    canApproveAndPublish: false,
    canSeeVenueMap: false,
    summary: "Field Video Crew · Quick Drop 9:16/Live uploads, Studio AI preview & private Team Chat",
  },
};

const ROLE_OPTIONS: RoleAccessPolicy[] = [
  ROLE_POLICIES.organizer,
  ROLE_POLICIES.social_media,
  ROLE_POLICIES.photographer,
  ROLE_POLICIES.videographer,
];

interface LoginScreenProps {
  onLogin: (session: RushUserSession) => void;
}

export function LoginScreen({ onLogin }: LoginScreenProps) {
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<TeamRole>("social_media");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedPolicy = ROLE_POLICIES[role];

  const completeLogin = (rawIdentifier: string, chosenRole: TeamRole) => {
    const clean = rawIdentifier.trim();
    const isEmail = clean.includes("@");
    const displayName = isEmail
      ? clean
          .split("@")[0]
          .replace(/[._-]+/g, " ")
          .replace(/\b\w/g, (c) => c.toUpperCase())
      : clean;
    const email = isEmail
      ? clean
      : `${clean.toLowerCase().replace(/[^a-z0-9]+/g, ".") || "team"}@rush.live`;
    const policy = ROLE_POLICIES[chosenRole];

    onLogin({
      name: displayName || policy.label,
      email,
      role: chosenRole,
      roleLabel: policy.label,
      loggedInAt: new Date().toISOString(),
    });
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!identifier.trim()) {
      setError("Enter your name or email address.");
      return;
    }
    if (password.trim().length < 3) {
      setError("Enter your password (at least 3 characters).");
      return;
    }
    completeLogin(identifier, role);
  };

  const handleQuickDemo = () => {
    const demoNames: Record<TeamRole, string> = {
      organizer: "Tudor",
      social_media: "Mara",
      photographer: "Vlad",
      videographer: "Alex",
    };
    completeLogin(demoNames[role], role);
  };

  return (
    <div className="flex min-h-screen w-full items-center justify-center px-5 py-6 text-ink">
      {/* Moderately scaled on tablet/desktop so the whole card fits cleanly above the fold */}
      <div className="w-full max-w-[400px] md:[zoom:1.15]">
        {/* Official RUSH Wordmark */}
        <div className="mb-5 flex flex-col items-center text-center">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src="/brand/rush-logo-dark.png"
            alt="rush"
            className="h-14 w-auto object-contain"
          />
          <p className="mt-2 text-[13px] text-ink-2">
            From stage to social in seconds.
          </p>
        </div>

        {/* Matte Login Card */}
        <div className="rounded-[22px] border border-ink/[0.08] bg-surface p-6">
          <div className="mb-4">
            <h1 className="text-[20px] font-semibold tracking-[-0.025em] text-ink">
              Sign in to workspace
            </h1>
            <p className="mt-1 text-[13px] text-ink-2">
              Select your role to launch your tailored festival command deck.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {/* Role Selector + Live Permission Preview */}
            <div>
              <span className="block text-[12px] font-medium text-ink-2">
                Team role
              </span>
              <div className="mt-2 grid grid-cols-2 gap-1.5">
                {ROLE_OPTIONS.map((opt) => {
                  const active = role === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setRole(opt.id)}
                      className={`flex items-center justify-between rounded-xl px-3 py-2.5 text-[12.5px] font-medium transition-all ${
                        active
                          ? "bg-ink text-canvas"
                          : "border border-ink/[0.08] bg-well text-ink-2 hover:border-ink/[0.18] hover:text-ink"
                      }`}
                    >
                      <span>{opt.label}</span>
                      <span
                        className={`text-[10px] font-mono ${
                          active ? "text-canvas/60" : "text-ink-2"
                        }`}
                      >
                        {opt.shortCode}
                      </span>
                    </button>
                  );
                })}
              </div>
              <div className="mt-2 rounded-xl border border-ink/[0.07] bg-well px-3 py-2 text-[12px] leading-snug text-ink-2">
                {selectedPolicy.summary}
              </div>
            </div>

            {/* Email / Name */}
            <div>
              <label
                htmlFor="rush-login-id"
                className="block text-[12.5px] font-medium text-ink"
              >
                Email or name
              </label>
              <div className="relative mt-1.5">
                <User className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-2" />
                <input
                  id="rush-login-id"
                  type="text"
                  autoComplete="username"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="e.g. mara@rush.live"
                  autoFocus
                  className="w-full rounded-2xl border border-ink/[0.1] bg-well py-2.5 pl-10 pr-4 text-[14px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </div>
            </div>

            {/* Password */}
            <div>
              <label
                htmlFor="rush-login-pass"
                className="block text-[12.5px] font-medium text-ink"
              >
                Password
              </label>
              <div className="relative mt-1.5">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-2" />
                <input
                  id="rush-login-pass"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full rounded-2xl border border-ink/[0.1] bg-well py-2.5 pl-10 pr-10 text-[14px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-2 hover:text-ink"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>

            {error && (
              <p className="rounded-xl border border-rose-500/30 bg-rose-950/50 px-3.5 py-2 text-[12.5px] text-rose-200">
                {error}
              </p>
            )}

            <button
              type="submit"
              className="group mt-2 flex w-full items-center justify-center gap-2 rounded-full bg-accent py-3 text-[14px] font-semibold text-on-accent transition-all hover:bg-accent-hover active:scale-[0.99]"
            >
              <span>Continue as {selectedPolicy.label}</span>
              <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </button>
          </form>

          <div className="mt-4 border-t border-ink/[0.07] pt-4 text-center">
            <button
              type="button"
              onClick={handleQuickDemo}
              className="w-full rounded-full border border-ink/[0.1] bg-well py-2.5 text-[12.5px] font-medium text-ink-soft transition-colors hover:border-ink/[0.22] hover:text-ink"
            >
              Quick Demo Access ({selectedPolicy.label})
            </button>
          </div>
        </div>

        <div className="mt-5 flex items-center justify-center gap-2 text-[11.5px] text-ink-2">
          <ShieldCheck className="h-3.5 w-3.5 text-accent" />
          <span>Isolated festival workspaces · Role-based permissions</span>
        </div>
      </div>
    </div>
  );
}
