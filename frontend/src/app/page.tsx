"use client";

import React, { useState, useMemo, useEffect, useCallback, useRef } from "react";
import Link from "next/link";
import {
  X,
  ExternalLink,
  Copy,
  Check,
  Lock,
  Loader2,
  AlertCircle,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import {
  AIPackage,
  AIStatusResponse,
  AssetSource,
  BrandExtractionResult,
  BrandProfile,
  BrandSocialsPayload,
  BrandStyleAnalysis,
  CaptionStyle,
  FestivalMomentSummary,
  IngestAsset,
  IngestBatch,
  LivestreamClipItem,
  MomentStatus,
  RegenerateCopyResponse,
  RenderedPackage,
} from "@/types/contracts";
import { createDemoSampleAssets, INITIAL_FESTIVALS } from "@/data/presets";
import {
  ChatChannel,
  FeedPost,
  INITIAL_CHAT_CHANNELS,
  INITIAL_FEED_POSTS,
} from "@/data/community";
import {
  ActiveTab,
  TopCommandBar,
} from "@/features/ingest-brand/TopCommandBar";
import { FestivalSelectorPage } from "@/features/festivals/FestivalSelectorPage";
import { ForYouFeedPage } from "@/features/for-you/ForYouFeedPage";
import { BrandDnaStudio } from "@/features/ingest-brand/BrandDnaStudio";
import { UploadHub, UploadMetadataInput } from "@/features/ingest-brand/UploadHub";
import { ChatPage } from "@/features/chat/ChatPage";
import { ControlRoomHandoff } from "@/features/control-room/ControlRoomHandoff";
import {
  LoginScreen,
  ROLE_POLICIES,
  RushUserSession,
} from "@/features/auth/LoginScreen";
import {
  clearAllFestivalTokens,
  extractApiErrorMessage,
  getFestivalAccessToken,
  rushApi,
  setFestivalAccessToken,
} from "@/lib/api";
import { getFestivalLogoSrc } from "@/features/ingest-brand/FestivalMark";
import {
  buildFallbackAIPackage,
  buildFallbackBrandAnalysis,
  buildFallbackRegeneratedCopy,
  buildFallbackRenderedPackage,
} from "@/lib/demoFallback";

export default function RushAppPage() {
  const [userSession, setUserSession] = useState<RushUserSession | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [festivals, setFestivals] = useState<BrandProfile[]>(INITIAL_FESTIVALS);
  const [activeFestivalId, setActiveFestivalId] = useState<string>(
    INITIAL_FESTIVALS[0].festival_id
  );
  const [activeTab, setActiveTab] = useState<ActiveTab>("festivals");
  const [qrOpen, setQrOpen] = useState(false);
  const [lanOrigin, setLanOrigin] = useState("http://localhost:3000");
  const [copiedUrl, setCopiedUrl] = useState(false);

  const [isBackendLive, setIsBackendLive] = useState(false);
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
  const [unlockedFestivals, setUnlockedFestivals] = useState<
    Record<string, boolean>
  >({});
  const [pendingUnlockFestival, setPendingUnlockFestival] =
    useState<BrandProfile | null>(null);
  const [gatePass, setGatePass] = useState("");
  const [gateError, setGateError] = useState<string | null>(null);
  const [gateUnlocking, setGateUnlocking] = useState(false);

  const [posts, setPosts] = useState<FeedPost[]>(INITIAL_FEED_POSTS);
  const [channels, setChannels] = useState<ChatChannel[]>(INITIAL_CHAT_CHANNELS);

  const [assetsByFestival, setAssetsByFestival] = useState<
    Record<string, IngestAsset[]>
  >({
    "beach-please-demo": [],
    "untold-demo": [],
    tomorrowland: [],
  });
  const [momentIdByFestival, setMomentIdByFestival] = useState<
    Record<string, string>
  >({});
  const [momentsByFestival, setMomentsByFestival] = useState<
    Record<string, FestivalMomentSummary[]>
  >({});
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isImportingYoutube, setIsImportingYoutube] = useState(false);
  const [apiErrorBanner, setApiErrorBanner] = useState<string | null>(null);

  const [artistName, setArtistName] = useState("Set Finale");
  const [stageName, setStageName] = useState("Main Stage");
  const [dispatchedAt, setDispatchedAt] = useState<string | null>(null);

  // Control Room pipeline state
  const [momentStatus, setMomentStatus] = useState<MomentStatus>("idle");
  const [aiPackage, setAiPackage] = useState<AIPackage | null>(null);
  const [renderedPackage, setRenderedPackage] =
    useState<RenderedPackage | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [pipelineError, setPipelineError] = useState<string | null>(null);

  const timerStartRef = useRef<number | null>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const activeMomentIdRef = useRef<Record<string, string>>({});
  const newMomentDraftRef = useRef<Record<string, boolean>>({});
  const lastAutoLoadedMomentRef = useRef<Record<string, string>>({});

  useEffect(() => {
    activeMomentIdRef.current = momentIdByFestival;
  }, [momentIdByFestival]);

  const showApiError = useCallback((err: unknown, fallback: string) => {
    setApiErrorBanner(extractApiErrorMessage(err, fallback));
  }, []);

  const hydrateMomentIntoWorkspace = useCallback(
    (moment: FestivalMomentSummary) => {
      newMomentDraftRef.current[moment.festival_id] = false;
      lastAutoLoadedMomentRef.current[moment.festival_id] = moment.moment_id;
      setMomentIdByFestival((prev) => ({
        ...prev,
        [moment.festival_id]: moment.moment_id,
      }));
      setAssetsByFestival((prev) => ({
        ...prev,
        [moment.festival_id]: moment.assets,
      }));
      setArtistName(moment.artist_name || "Set Finale");
      setStageName(moment.stage_name || "Main Stage");
      setMomentStatus(moment.status);
      setAiPackage(moment.ai_package ?? null);
      setRenderedPackage(moment.rendered_package ?? null);
      setPipelineError(moment.error ?? moment.error_message ?? null);
      setElapsedSec(
        moment.rendered_package?.processing_time_sec ??
          moment.processing_time_sec ??
          0
      );
    },
    []
  );

  // Detect browser origin & hydrate from FastAPI (:8000) if running
  useEffect(() => {
    let mounted = true;
    (async () => {
      await Promise.resolve();
      if (!mounted) return;
      if (typeof window !== "undefined") {
        try {
          const saved = window.sessionStorage.getItem("rush_user_session");
          if (saved) {
            const parsed = JSON.parse(saved) as RushUserSession;
            setUserSession(parsed);
            const policy = ROLE_POLICIES[parsed.role] ?? ROLE_POLICIES.organizer;
            const savedTab = window.sessionStorage.getItem(
              "rush_active_tab"
            ) as ActiveTab | null;
            const savedFest = window.sessionStorage.getItem(
              "rush_active_festival_id"
            );
            if (savedFest) {
              setActiveFestivalId(savedFest);
            }
            if (savedTab && policy.allowedTabs.includes(savedTab)) {
              setActiveTab(savedTab);
            } else {
              setActiveTab(policy.defaultTab);
            }
          }
        } catch {
          // Ignore malformed sessionStorage
        }
        setAuthChecked(true);
        setLanOrigin(window.location.origin);
        // Only resolve local LAN IPv4 when opened on localhost/127.0.0.1;
        // preserve public HTTPS domains (e.g. https://*.trycloudflare.com) and explicit LAN IPs!
        if (
          window.location.hostname === "localhost" ||
          window.location.hostname === "127.0.0.1"
        ) {
          fetch("/api/lan-ip")
            .then((r) => (r.ok ? r.json() : null))
            .then((data) => {
              if (mounted && data?.origin) {
                setLanOrigin(data.origin);
              }
            })
            .catch(() => {});
        }

        const restored: Record<string, boolean> = {};
        INITIAL_FESTIVALS.forEach((f) => {
          if (getFestivalAccessToken(f.festival_id)) {
            restored[f.festival_id] = true;
          }
        });
        setUnlockedFestivals(restored);
      }

      try {
        const liveFestivals = await rushApi.listFestivals();
        if (!mounted) return;
        setIsBackendLive(true);
        rushApi
          .getAiStatus()
          .then((st) => {
            if (mounted) setAiStatus(st);
          })
          .catch(() => {});
        if (Array.isArray(liveFestivals) && liveFestivals.length > 0) {
          const enriched = liveFestivals.map((fest, idx) => {
            const template =
              INITIAL_FESTIVALS.find(
                (t) =>
                  t.festival_id === fest.festival_id ||
                  t.name.toLowerCase() === fest.name.toLowerCase()
              ) ?? INITIAL_FESTIVALS[idx % INITIAL_FESTIVALS.length];
            return {
              ...fest,
              secondary_color: fest.secondary_color || template.secondary_color,
              reference_examples:
                fest.reference_examples.length > 0
                  ? fest.reference_examples
                  : template.reference_examples,
              demo_password: template.demo_password,
            };
          });
          setFestivals(enriched);
          setActiveFestivalId((prev) =>
            enriched.some((f) => f.festival_id === prev)
              ? prev
              : enriched[0].festival_id
          );
          const nextUnlocked: Record<string, boolean> = {};
          enriched.forEach((f) => {
            if (!f.has_password || getFestivalAccessToken(f.festival_id)) {
              nextUnlocked[f.festival_id] = true;
            }
          });
          setUnlockedFestivals(nextUnlocked);
        }
        try {
          const feedResp = await rushApi.getFeed();
          if (mounted) {
            const feedList = Array.isArray(feedResp)
              ? feedResp
              : feedResp.posts;
            if (Array.isArray(feedList)) {
              setPosts(feedList);
            }
          }
        } catch {
          // Keep initial posts if feed endpoint isn't populated yet
        }
      } catch {
        if (mounted) setIsBackendLive(false);
      }
    })();

    return () => {
      mounted = false;
    };
  }, []);

  const activeBrand = useMemo(
    () =>
      festivals.find((f) => f.festival_id === activeFestivalId) ?? festivals[0],
    [festivals, activeFestivalId]
  );

  const isActiveFestivalUnlocked = Boolean(
    activeBrand &&
      (!activeBrand.has_password ||
        unlockedFestivals[activeBrand.festival_id] ||
        getFestivalAccessToken(activeBrand.festival_id))
  );

  // Live Crew Inbox sync: fetch festival moments on entry & poll every 3s while tab is visible
  const refreshFestivalMoments = useCallback(
    async (festivalId: string, options?: { autoHydrate?: boolean }) => {
      if (!isBackendLive || !festivalId) return;
      try {
        const list = await rushApi.listFestivalMoments(festivalId, 30);
        setMomentsByFestival((prev) => ({ ...prev, [festivalId]: list }));
        if (list.length === 0) return;

        const currentSelectedId = activeMomentIdRef.current[festivalId];
        if (currentSelectedId) {
          const match = list.find((m) => m.moment_id === currentSelectedId);
          if (match) {
            setAssetsByFestival((prev) => ({
              ...prev,
              [festivalId]: match.assets,
            }));
            // Keep studio state synced for currently selected moment
            setMomentStatus((prevStatus) =>
              prevStatus === "uploading" ? prevStatus : match.status
            );
            if (match.ai_package) setAiPackage(match.ai_package);
            if (match.rendered_package) setRenderedPackage(match.rendered_package);
            if (match.status === "error") {
              setPipelineError(match.error ?? match.error_message ?? null);
            }
          }
          return;
        }

        if (
          options?.autoHydrate !== false &&
          !newMomentDraftRef.current[festivalId]
        ) {
          hydrateMomentIntoWorkspace(list[0]);
        }
      } catch {
        // Ignore transient polling failures
      }
    },
    [isBackendLive, hydrateMomentIntoWorkspace]
  );

  useEffect(() => {
    if (!isBackendLive || !userSession || !activeBrand?.festival_id) return;
    if (!isActiveFestivalUnlocked) return;
    const festivalId = activeBrand.festival_id;

    const initialTimer = setTimeout(() => {
      void refreshFestivalMoments(festivalId, { autoHydrate: true });
    }, 0);

    const intervalId = setInterval(() => {
      if (
        typeof document === "undefined" ||
        document.visibilityState === "visible"
      ) {
        refreshFestivalMoments(festivalId, { autoHydrate: true });
      }
    }, 3000);

    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        refreshFestivalMoments(festivalId, { autoHydrate: true });
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      clearTimeout(initialTimer);
      clearInterval(intervalId);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [
    isBackendLive,
    userSession,
    activeBrand?.festival_id,
    isActiveFestivalUnlocked,
    refreshFestivalMoments,
  ]);

  // Load chat channels from backend ONLY for unlocked communities (zero pre-unlock 401!)
  useEffect(() => {
    if (!isBackendLive || !userSession) return;
    let mounted = true;
    (async () => {
      const fid = activeBrand?.festival_id;
      const canLoadPrivate = Boolean(fid && isActiveFestivalUnlocked);
      const [festCh, interCh] = await Promise.all([
        canLoadPrivate
          ? rushApi.getChatChannels("festival", fid).catch(() => [])
          : Promise.resolve([]),
        rushApi.getChatChannels("inter").catch(() => []),
      ]);
      if (!mounted) return;
      setChannels([...festCh, ...interCh]);
    })();
    return () => {
      mounted = false;
    };
  }, [isBackendLive, activeBrand?.festival_id, isActiveFestivalUnlocked, userSession]);

  // Live stopwatch ticking every 100ms while processing
  useEffect(() => {
    const running =
      momentStatus === "uploading" ||
      momentStatus === "analyzing_ai" ||
      momentStatus === "rendering_media";
    if (!running) return;
    if (!timerStartRef.current) {
      timerStartRef.current = Date.now();
    }
    const id = setInterval(() => {
      if (timerStartRef.current) {
        setElapsedSec((Date.now() - timerStartRef.current) / 1000);
      }
    }, 100);
    return () => clearInterval(id);
  }, [momentStatus]);

  // Clean up status polling on unmount
  useEffect(() => {
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, []);

  const currentAssets = useMemo(
    () => assetsByFestival[activeBrand.festival_id] ?? [],
    [assetsByFestival, activeBrand.festival_id]
  );
  const activeMomentId =
    momentIdByFestival[activeBrand.festival_id] ??
    `moment_${activeBrand.festival_id}_01`;

  const handleTabChange = (tab: ActiveTab) => {
    setActiveTab(tab);
    if (typeof window !== "undefined") {
      try {
        window.sessionStorage.setItem("rush_active_tab", tab);
      } catch {
        // Ignore storage errors
      }
      window.scrollTo({ top: 0, behavior: "instant" });
    }
  };

  const handleEnterFestival = (festivalId: string) => {
    const target = festivals.find((f) => f.festival_id === festivalId);
    const isUnlocked =
      !target?.has_password ||
      Boolean(unlockedFestivals[festivalId]) ||
      Boolean(getFestivalAccessToken(festivalId));
    if (target && !isUnlocked) {
      setPendingUnlockFestival(target);
      setGatePass("");
      setGateError(null);
      return;
    }
    setActiveFestivalId(festivalId);
    if (typeof window !== "undefined") {
      try {
        window.sessionStorage.setItem("rush_active_festival_id", festivalId);
      } catch {
        // Ignore storage errors
      }
    }
    setDispatchedAt(null);
    setPipelineError(null);
    setApiErrorBanner(null);
    const existingMoments = momentsByFestival[festivalId];
    if (existingMoments && existingMoments.length > 0) {
      hydrateMomentIntoWorkspace(existingMoments[0]);
    } else {
      setMomentStatus("idle");
      setAiPackage(null);
      setRenderedPackage(null);
    }
    handleTabChange("upload");
  };

  const handleSelectInboxMoment = (
    moment: FestivalMomentSummary,
    openStudio = false
  ) => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
    setApiErrorBanner(null);
    hydrateMomentIntoWorkspace(moment);
    if (openStudio) {
      handleTabChange("control-room");
    }
  };

  const handleStartNewMoment = () => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
    newMomentDraftRef.current[activeBrand.festival_id] = true;
    setMomentIdByFestival((prev) => {
      const next = { ...prev };
      delete next[activeBrand.festival_id];
      return next;
    });
    setAssetsByFestival((prev) => ({
      ...prev,
      [activeBrand.festival_id]: [],
    }));
    setArtistName("Set Finale");
    setStageName("Main Stage");
    setMomentStatus("idle");
    setAiPackage(null);
    setRenderedPackage(null);
    setPipelineError(null);
    setElapsedSec(0);
    setApiErrorBanner(null);
  };

  const handleUnlockFestival = async (
    festivalId: string,
    password: string
  ): Promise<boolean> => {
    const fest = festivals.find((f) => f.festival_id === festivalId);
    if (isBackendLive) {
      try {
        const res = await rushApi.unlockFestival(festivalId, password, {
          displayName: userSession?.name,
          role: userSession?.role === "organizer" ? "organizer" : "member",
        });
        if (res.unlocked) {
          setFestivalAccessToken(festivalId, res.token ?? password);
          setUnlockedFestivals((prev) => ({ ...prev, [festivalId]: true }));
          return true;
        }
        return false;
      } catch (err) {
        showApiError(err, "Could not unlock festival community.");
        return false;
      }
    }
    const expected = fest?.demo_password ?? "RUSH26";
    if (password.trim().toUpperCase() === expected.toUpperCase()) {
      setFestivalAccessToken(festivalId, password.trim());
      setUnlockedFestivals((prev) => ({ ...prev, [festivalId]: true }));
      return true;
    }
    return false;
  };

  const handleCreateFestival = async (
    newFest: BrandProfile,
    password?: string
  ) => {
    setApiErrorBanner(null);
    let createdFest = newFest;
    if (isBackendLive) {
      try {
        createdFest = await rushApi.createFestival({
          festival_id: newFest.festival_id,
          name: newFest.name,
          edition: newFest.edition,
          location: newFest.location,
          primary_color: newFest.primary_color,
          secondary_color: newFest.secondary_color,
          font_family: newFest.font_family,
          visual_preset: newFest.visual_preset,
          tone_of_voice: newFest.tone_of_voice,
          mandatory_hashtags: newFest.mandatory_hashtags,
          watermark_position: newFest.watermark_position,
          password,
        });
      } catch (err) {
        showApiError(err, "Could not create festival community.");
        return;
      }
    }

    setFestivals((prev) => [...prev, createdFest]);
    setAssetsByFestival((prev) => ({ ...prev, [createdFest.festival_id]: [] }));
    setUnlockedFestivals((prev) => ({
      ...prev,
      [createdFest.festival_id]: true,
    }));
    // Preserve the real server-issued bearer token saved by rushApi.createFestival();
    // only store the raw password when offline and no server token exists.
    if (password && !getFestivalAccessToken(createdFest.festival_id)) {
      setFestivalAccessToken(createdFest.festival_id, password);
    }

    setChannels((prev) => [
      ...prev,
      {
        id: `ch-${createdFest.festival_id}-general`,
        name: "general",
        topic: `Live coordination · ${createdFest.name}`,
        scope: "festival",
        festival_id: createdFest.festival_id,
        messages: [
          {
            id: `welcome-${Date.now()}`,
            author: "RUSH",
            role_or_festival: "Workspace created",
            accent_color: createdFest.primary_color,
            text: `Private workspace for ${createdFest.name} is live. Invite your photographers, videographers, and social team here.`,
            time: "just now",
          },
        ],
      },
      {
        id: `ch-${createdFest.festival_id}-foto`,
        name: "foto-video",
        topic: "Stage transfers and live frames",
        scope: "festival",
        festival_id: createdFest.festival_id,
        messages: [],
      },
      {
        id: `ch-${createdFest.festival_id}-aprobare`,
        name: "aprobare-live",
        topic: "Fast sign-off before publishing",
        scope: "festival",
        festival_id: createdFest.festival_id,
        messages: [],
      },
    ]);
    setActiveFestivalId(createdFest.festival_id);
    handleTabChange("upload");
  };

  const handleUpdateBrand = (updated: BrandProfile) => {
    setFestivals((prev) =>
      prev.map((f) => (f.festival_id === updated.festival_id ? updated : f))
    );
    if (isBackendLive) {
      rushApi.updateBrand(updated.festival_id, updated).catch((err) => {
        showApiError(err, "Could not save Brand DNA changes.");
      });
    }
  };

  const handleUploadLogo = async (file: File) => {
    // Immediate local preview
    const dataUrl = await new Promise<string>((resolve) => {
      const reader = new FileReader();
      reader.onload = () =>
        resolve(typeof reader.result === "string" ? reader.result : "");
      reader.readAsDataURL(file);
    });
    let logoPath = `/uploads/brands/${file.name}`;
    if (isBackendLive) {
      try {
        const res = await rushApi.uploadLogo(activeBrand.festival_id, file);
        logoPath = res.logo_path || logoPath;
      } catch {
        // Keep local dataUrl fallback
      }
    }
    handleUpdateBrand({
      ...activeBrand,
      logo_custom_data_url: dataUrl || activeBrand.logo_custom_data_url,
      logo_path: logoPath,
    });
  };

  const handleAnalyzeBrandStyle = async (
    files: File[]
  ): Promise<BrandStyleAnalysis> => {
    if (isBackendLive) {
      try {
        return await rushApi.analyzeBrandStyle(activeBrand.festival_id, files);
      } catch {
        // Fall through to realistic local analysis
      }
    }
    await new Promise((r) => setTimeout(r, 950));
    return buildFallbackBrandAnalysis(activeBrand);
  };

  const handleExtractBrandbook = async (
    file: File
  ): Promise<BrandExtractionResult> => {
    if (isBackendLive) {
      const res = await rushApi.extractBrandbook(activeBrand.festival_id, file);
      if (res.brand_profile) {
        setFestivals((prev) =>
          prev.map((f) =>
            f.festival_id === activeBrand.festival_id
              ? { ...f, ...res.brand_profile }
              : f
          )
        );
      }
      return res;
    }
    await new Promise((r) => setTimeout(r, 900));
    const fb = buildFallbackBrandAnalysis(activeBrand);
    return {
      ...fb,
      primary_color: activeBrand.primary_color,
      secondary_color: activeBrand.secondary_color,
      color_palette: [activeBrand.primary_color, "#0B0B0C", "#F2F1EC", "#F59E0B"],
      font_family: "Bricolage Grotesque",
      tone_of_voice: activeBrand.tone_of_voice,
      mandatory_hashtags: activeBrand.mandatory_hashtags,
      watermark_position: activeBrand.watermark_position,
      detected_sources: [`Brandbook (${file.name})`],
    };
  };

  const handleExtractBrandSocials = async (
    payload: BrandSocialsPayload
  ): Promise<BrandExtractionResult> => {
    if (isBackendLive) {
      const res = await rushApi.extractBrandSocials(
        activeBrand.festival_id,
        payload
      );
      if (res.brand_profile) {
        setFestivals((prev) =>
          prev.map((f) =>
            f.festival_id === activeBrand.festival_id
              ? { ...f, ...res.brand_profile }
              : f
          )
        );
      }
      return res;
    }
    await new Promise((r) => setTimeout(r, 900));
    const fb = buildFallbackBrandAnalysis(activeBrand);
    return {
      ...fb,
      primary_color: activeBrand.primary_color,
      secondary_color: activeBrand.secondary_color,
      color_palette: [activeBrand.primary_color, "#0B0B0C", "#F2F1EC", "#FF9B73"],
      font_family: "Bricolage Grotesque",
      tone_of_voice: activeBrand.tone_of_voice,
      mandatory_hashtags: activeBrand.mandatory_hashtags,
      watermark_position: activeBrand.watermark_position,
      detected_sources: [payload.website || "Social Channels"],
    };
  };

  const ensureMomentId = async (): Promise<string> => {
    const existing = momentIdByFestival[activeBrand.festival_id];
    if (existing) return existing;
    if (isBackendLive) {
      const created = await rushApi.createMoment({
        festival_id: activeBrand.festival_id,
        artist_name: artistName || "Set Finale",
        stage_name: stageName || "Main Stage",
      });
      newMomentDraftRef.current[activeBrand.festival_id] = false;
      setMomentIdByFestival((prev) => ({
        ...prev,
        [activeBrand.festival_id]: created.moment_id,
      }));
      return created.moment_id;
    }
    const localId = `moment_${activeBrand.festival_id}_${Date.now().toString(36).slice(-4)}`;
    setMomentIdByFestival((prev) => ({
      ...prev,
      [activeBrand.festival_id]: localId,
    }));
    return localId;
  };

  const handleUploadFiles = async (
    files: File[],
    meta?: UploadMetadataInput
  ) => {
    const localCreated: IngestAsset[] = files.map((file) => {
      const isImage =
        file.type.startsWith("image/") ||
        /\.(arw|dng|tif|tiff|bmp|heic|heif)$/i.test(file.name);
      let source: AssetSource = "photographer";
      if (!isImage) {
        const lower = file.name.toLowerCase();
        const looksLive =
          lower.includes("live") ||
          lower.includes("pgm") ||
          lower.includes("stream") ||
          file.size > 15 * 1024 * 1024;
        source = looksLive ? "livestream" : "videographer";
      }
      const role =
        meta?.creatorRole ?? (isImage ? "photographer" : "videographer");
      const fallbackTag =
        source === "photographer"
          ? "Photographer"
          : source === "livestream"
          ? "Livestream"
          : "Videographer";
      return {
        file_id: `${source}_${Date.now()}_${Math.random()
          .toString(36)
          .slice(2, 6)}`,
        name: file.name,
        title: file.name.replace(/\.[^.]+$/, ""),
        source,
        media_type: isImage ? "photo" : "video",
        size_bytes: file.size,
        preview_url: URL.createObjectURL(file),
        duration_sec:
          source === "livestream"
            ? 75
            : source === "videographer"
            ? 15
            : undefined,
        location_label: meta?.locationLabel || stageName || undefined,
        creator_name: meta?.creatorName,
        creator_role: role,
        contributor_tag: meta?.creatorName || fallbackTag,
        uploaded_at: new Date().toISOString(),
      };
    });

    if (isBackendLive) {
      setApiErrorBanner(null);
      setUploadProgress(5);
      try {
        const momentId = await ensureMomentId();
        const resp = await rushApi.uploadMomentAssets(momentId, files, {
          festivalId: activeBrand.festival_id,
          source: "desktop",
          creatorName: meta?.creatorName,
          creatorRole: meta?.creatorRole,
          contributorTag: meta?.creatorName,
          locationLabel: meta?.locationLabel,
          onProgress: (pct) => setUploadProgress(Math.max(10, pct)),
        });
        const uploadedAssets = resp.assets ?? [];
        setAssetsByFestival((prev) => ({
          ...prev,
          [activeBrand.festival_id]: [
            ...(prev[activeBrand.festival_id] ?? []),
            ...uploadedAssets,
          ],
        }));
        refreshFestivalMoments(activeBrand.festival_id, { autoHydrate: false });
      } catch (err) {
        showApiError(err, "Upload failed on server.");
      } finally {
        setUploadProgress(null);
      }
      return;
    }

    // Smooth instant local add when backend is offline
    setAssetsByFestival((prev) => ({
      ...prev,
      [activeBrand.festival_id]: [
        ...(prev[activeBrand.festival_id] ?? []),
        ...localCreated,
      ],
    }));
  };

  const handleIngestYoutubeUrl = async (
    url: string,
    options?: {
      clipDurationSec?: number;
      creatorName?: string;
      locationLabel?: string;
    }
  ): Promise<boolean> => {
    const cleanUrl = url.trim();
    if (!cleanUrl) return false;
    if (!isBackendLive) {
      setApiErrorBanner("Backend offline — reconnect server to import YouTube Live streams.");
      return false;
    }
    setApiErrorBanner(null);
    setIsImportingYoutube(true);
    try {
      const momentId = await ensureMomentId();
      const resp = await rushApi.ingestYoutubeStream(
        momentId,
        {
          url: cleanUrl,
          clipDurationSec: options?.clipDurationSec ?? 90,
          creatorName: options?.creatorName,
          locationLabel: options?.locationLabel,
        },
        activeBrand.festival_id
      );
      setAssetsByFestival((prev) => ({
        ...prev,
        [activeBrand.festival_id]: [
          ...(prev[activeBrand.festival_id] ?? []),
          resp.asset,
        ],
      }));
      refreshFestivalMoments(activeBrand.festival_id, { autoHydrate: false });
      return true;
    } catch (err) {
      showApiError(err, "Could not import YouTube Live stream.");
      return false;
    } finally {
      setIsImportingYoutube(false);
    }
  };

  const handleAssignAssetLocation = (
    fileId: string,
    lat: number,
    lng: number,
    zoneId?: string,
    locationLabel?: string
  ) => {
    setAssetsByFestival((prev) => ({
      ...prev,
      [activeBrand.festival_id]: (prev[activeBrand.festival_id] ?? []).map(
        (asset) =>
          asset.file_id === fileId
            ? {
                ...asset,
                latitude: lat,
                longitude: lng,
                zone_id: zoneId ?? asset.zone_id,
                location_label:
                  locationLabel || asset.location_label || "Manual venue pin",
                location_source: "manual",
              }
            : asset
      ),
    }));
    const existingMoment = momentIdByFestival[activeBrand.festival_id];
    if (isBackendLive && existingMoment) {
      rushApi
        .updateAssetLocation(
          existingMoment,
          fileId,
          {
            latitude: lat,
            longitude: lng,
            zone_id: zoneId,
            location_label: locationLabel,
          },
          activeBrand.festival_id
        )
        .then((updated) => {
          setAssetsByFestival((prev) => ({
            ...prev,
            [activeBrand.festival_id]: (
              prev[activeBrand.festival_id] ?? []
            ).map((a) => (a.file_id === fileId ? updated : a)),
          }));
        })
        .catch((err) => {
          showApiError(err, "Could not save manual map pin.");
        });
    }
  };

  const handleRemoveAsset = (fileId: string) => {
    setAssetsByFestival((prev) => ({
      ...prev,
      [activeBrand.festival_id]: (prev[activeBrand.festival_id] ?? []).filter(
        (a) => a.file_id !== fileId
      ),
    }));
    const existingMoment = momentIdByFestival[activeBrand.festival_id];
    if (isBackendLive && existingMoment) {
      rushApi
        .deleteMomentAsset(existingMoment, fileId, activeBrand.festival_id)
        .catch(() => {});
    }
  };

  const handleClearAssets = () => {
    setAssetsByFestival((prev) => ({
      ...prev,
      [activeBrand.festival_id]: [],
    }));
    setMomentIdByFestival((prev) => {
      const next = { ...prev };
      delete next[activeBrand.festival_id];
      return next;
    });
  };

  const handleLoadDemoKit = async () => {
    const sampleMeta = createDemoSampleAssets();
    if (!isBackendLive) {
      setAssetsByFestival((prev) => ({
        ...prev,
        [activeBrand.festival_id]: sampleMeta,
      }));
      return;
    }

    setApiErrorBanner(null);
    setUploadProgress(5);
    try {
      const demoSpecs = [
        { url: "/demo/stage-hero.jpg", name: "DSC_4821_Mainstage_Silhouette.jpg", type: "image/jpeg" },
        { url: "/demo/stage-crowd.jpg", name: "DSC_4829_Crowd_Strobes.jpg", type: "image/jpeg" },
        { url: "/demo/stage-closeup.jpg", name: "DSC_4844_Wide_Pyro_Drop.jpg", type: "image/jpeg" },
        { url: "/demo/stage-pyro-wide.jpg", name: "DSC_4845_Pyro_Wide_Arena.jpg", type: "image/jpeg" },
        { url: "/demo/stage-blur-backup.jpg", name: "DSC_4849_Burst_Blur.jpg", type: "image/jpeg" },
        { url: "/demo/demo-vert-pit.mp4", name: "FX3_Vertical_Artist_Close_01.mp4", type: "video/mp4" },
        { url: "/demo/demo-live-pgm.mp4", name: "PGM_Mainstage_Livestream_Last12s.mp4", type: "video/mp4" },
      ];
      const files: File[] = await Promise.all(
        demoSpecs.map(async (spec) => {
          const resp = await fetch(spec.url);
          if (!resp.ok) {
            throw new Error(`Could not fetch demo asset ${spec.url}`);
          }
          const blob = await resp.blob();
          return new File([blob], spec.name, { type: spec.type });
        })
      );

      // Always create a fresh moment for a clean demo kit run
      const created = await rushApi.createMoment({
        festival_id: activeBrand.festival_id,
        artist_name: artistName || "Set Finale",
        stage_name: stageName || "Main Stage",
      });
      newMomentDraftRef.current[activeBrand.festival_id] = false;
      setMomentIdByFestival((prev) => ({
        ...prev,
        [activeBrand.festival_id]: created.moment_id,
      }));
      setMomentStatus("uploading");
      setAiPackage(null);
      setRenderedPackage(null);
      setPipelineError(null);

      const uploaded = await rushApi.uploadMomentAssets(created.moment_id, files, {
        festivalId: activeBrand.festival_id,
        source: "desktop",
        creatorName: userSession?.name || "Vlad",
        creatorRole: "photographer",
        locationLabel: stageName || "Main Stage",
        onProgress: (pct) => setUploadProgress(Math.max(12, pct)),
      });

      const merged: IngestAsset[] = (uploaded.assets || []).map((asset, idx) => {
        const meta = sampleMeta[idx];
        return {
          ...asset,
          title: meta?.title || asset.title,
          location_label: asset.location_label || meta?.location_label || stageName,
          latitude: asset.latitude ?? meta?.latitude,
          longitude: asset.longitude ?? meta?.longitude,
          captured_at: asset.captured_at ?? meta?.captured_at,
          creator_name: meta?.creator_name || asset.creator_name,
          creator_role: meta?.creator_role || asset.creator_role,
        };
      });

      setAssetsByFestival((prev) => ({
        ...prev,
        [activeBrand.festival_id]: merged,
      }));
      refreshFestivalMoments(activeBrand.festival_id, { autoHydrate: false });
    } catch (err) {
      showApiError(err, "Could not upload demo kit to server.");
    } finally {
      setUploadProgress(null);
    }
  };

  const currentBatch: IngestBatch = useMemo(
    () => ({
      moment_id: activeMomentId,
      festival_id: activeBrand.festival_id,
      artist_name: artistName || "Set Mainstage",
      stage_name: stageName || "Mainstage",
      moment_type: "Final de set",
      target_sla_sec: 300,
      created_at: dispatchedAt ?? "pending-dispatch",
      assets: currentAssets,
    }),
    [
      activeMomentId,
      activeBrand.festival_id,
      artistName,
      stageName,
      dispatchedAt,
      currentAssets,
    ]
  );

  const startPipeline = async () => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
    setDispatchedAt(new Date().toISOString());
    setPipelineError(null);
    setAiPackage(null);
    setRenderedPackage(null);
    setElapsedSec(0);
    timerStartRef.current = Date.now();
    setMomentStatus("uploading");
    handleTabChange("control-room");

    if (isBackendLive) {
      setApiErrorBanner(null);
      try {
        const momentId = await ensureMomentId();
        setMomentStatus("analyzing_ai");
        await rushApi.processMoment(momentId, activeBrand.festival_id);
        refreshFestivalMoments(activeBrand.festival_id, { autoHydrate: false });

        pollingRef.current = setInterval(async () => {
          try {
            const st = await rushApi.getMomentStatus(
              momentId,
              activeBrand.festival_id
            );
            setMomentStatus(st.status);
            if (st.ai_package) setAiPackage(st.ai_package);
            if (st.rendered_package) setRenderedPackage(st.rendered_package);

            if (st.status === "ready") {
              if (pollingRef.current) {
                clearInterval(pollingRef.current);
                pollingRef.current = null;
              }
              if (st.rendered_package?.processing_time_sec) {
                setElapsedSec(st.rendered_package.processing_time_sec);
              } else if (timerStartRef.current) {
                setElapsedSec((Date.now() - timerStartRef.current) / 1000);
              }
              refreshFestivalMoments(activeBrand.festival_id, {
                autoHydrate: false,
              });
            } else if (st.status === "error") {
              if (pollingRef.current) {
                clearInterval(pollingRef.current);
                pollingRef.current = null;
              }
              const errMsg =
                st.error || "The AI/Media pipeline returned an error.";
              setPipelineError(errMsg);
              setApiErrorBanner(errMsg);
              refreshFestivalMoments(activeBrand.festival_id, {
                autoHydrate: false,
              });
            }
          } catch {
            // Keep polling on transient single-tick errors
          }
        }, 1200);
        return;
      } catch (err) {
        const msg = extractApiErrorMessage(
          err,
          "Could not start AI/Media processing on server."
        );
        setMomentStatus("error");
        setPipelineError(msg);
        setApiErrorBanner(msg);
        return;
      }
    }

    // Local preview simulation (2.4s total so UI stepper & live stopwatch are verifiable immediately)
    setTimeout(() => setMomentStatus("analyzing_ai"), 400);
    setTimeout(() => setMomentStatus("rendering_media"), 1300);
    setTimeout(() => {
      const totalSec = timerStartRef.current
        ? (Date.now() - timerStartRef.current) / 1000
        : 2.4;
      const demoAi = buildFallbackAIPackage(activeBrand, currentBatch);
      const demoRendered = buildFallbackRenderedPackage(
        currentBatch,
        demoAi,
        totalSec
      );
      setAiPackage(demoAi);
      setRenderedPackage(demoRendered);
      setElapsedSec(totalSec);
      setMomentStatus("ready");
    }, 2400);
  };

  const handleRegenerateCopy = async (
    instruction: string
  ): Promise<RegenerateCopyResponse> => {
    if (isBackendLive && momentIdByFestival[activeBrand.festival_id]) {
      setApiErrorBanner(null);
      try {
        return await rushApi.regenerateCopy(
          momentIdByFestival[activeBrand.festival_id],
          instruction,
          activeBrand.festival_id
        );
      } catch (err) {
        const msg = extractApiErrorMessage(err, "Copy regeneration failed.");
        setApiErrorBanner(msg);
        throw new Error(msg);
      }
    }
    await new Promise((r) => setTimeout(r, 750));
    return buildFallbackRegeneratedCopy(
      activeBrand,
      artistName || "Set Finale",
      stageName || "Main Stage",
      instruction
    );
  };

  const handleRerenderCarousel = async (
    selectedPhotoIds: string[],
    coverHeadline: string
  ): Promise<void> => {
    if (isBackendLive && momentIdByFestival[activeBrand.festival_id]) {
      setApiErrorBanner(null);
      try {
        const updatedRendered = await rushApi.rerenderCarousel(
          momentIdByFestival[activeBrand.festival_id],
          {
            selected_photo_ids: selectedPhotoIds,
            cover_headline: coverHeadline,
          },
          activeBrand.festival_id
        );
        setRenderedPackage(updatedRendered);
        refreshFestivalMoments(activeBrand.festival_id, { autoHydrate: false });
        return;
      } catch (err) {
        const msg = extractApiErrorMessage(err, "Carousel re-render failed.");
        setApiErrorBanner(msg);
        throw new Error(msg);
      }
    }
    await new Promise((r) => setTimeout(r, 450));
    const assetById = new Map(currentAssets.map((a) => [a.file_id, a]));
    const nextUrls = selectedPhotoIds
      .map((id) => assetById.get(id)?.preview_url ?? "")
      .filter(Boolean);
    setRenderedPackage((prev) =>
      prev
        ? { ...prev, carousel_urls: nextUrls }
        : {
            moment_id: activeMomentId,
            mode: "photo_only",
            processing_time_sec: elapsedSec,
            reel_url: null,
            carousel_urls: nextUrls,
            download_zip_url: "",
          }
    );
  };

  const handleToggleLike = (postId: string) => {
    const target = posts.find((p) => p.id === postId);
    if (!target) return;
    if (target.liked_by_me) {
      setPosts((prev) =>
        prev.map((p) =>
          p.id === postId
            ? { ...p, liked_by_me: false, likes: Math.max(0, p.likes - 1) }
            : p
        )
      );
      return;
    }
    setPosts((prev) =>
      prev.map((p) =>
        p.id === postId ? { ...p, liked_by_me: true, likes: p.likes + 1 } : p
      )
    );
    if (isBackendLive) {
      rushApi
        .toggleFeedLike(postId)
        .then((res) => {
          if (typeof res?.likes === "number") {
            setPosts((prev) =>
              prev.map((p) =>
                p.id === postId ? { ...p, likes: res.likes } : p
              )
            );
          }
        })
        .catch(() => {});
    }
  };

  const handleAddComment = (postId: string, text: string) => {
    const authorName = userSession?.name || "You";
    const optimistic = {
      id: `c-${Date.now()}`,
      author: authorName,
      festival_tag: activeBrand.name,
      text,
      time: "just now",
    };
    setPosts((prev) =>
      prev.map((p) =>
        p.id === postId
          ? { ...p, comments: [...p.comments, optimistic] }
          : p
      )
    );
    if (isBackendLive) {
      rushApi
        .addFeedComment(postId, {
          author: authorName,
          festival_tag: activeBrand.name,
          text,
        })
        .catch(() => {});
    }
  };

  const handleRefreshChannel = useCallback(
    (channelId: string) => {
      if (!isBackendLive) return;
      rushApi
        .getChatMessages(channelId, activeFestivalId)
        .then((msgs) => {
          if (!Array.isArray(msgs)) return;
          setChannels((prev) =>
            prev.map((ch) => (ch.id === channelId ? { ...ch, messages: msgs } : ch))
          );
        })
        .catch(() => {});
    },
    [isBackendLive, activeFestivalId]
  );

  const handleSendMessage = (channelId: string, text: string) => {
    const now = new Date();
    const timeStr = `${String(now.getHours()).padStart(2, "0")}:${String(
      now.getMinutes()
    ).padStart(2, "0")}`;

    const targetChannel = channels.find((c) => c.id === channelId);
    const authorName = userSession?.name || "You";
    const roleOrFestival =
      targetChannel?.scope === "inter"
        ? activeBrand.name
        : userSession?.roleLabel || "Social Media Manager";

    setChannels((prev) =>
      prev.map((ch) =>
        ch.id === channelId
          ? {
              ...ch,
              unread: 0,
              messages: [
                ...ch.messages,
                {
                  id: `msg-${Date.now()}`,
                  author: authorName,
                  role_or_festival: roleOrFestival,
                  accent_color: activeBrand.primary_color,
                  text,
                  time: timeStr,
                  is_me: true,
                },
              ],
            }
          : ch
      )
    );

    if (isBackendLive) {
      rushApi
        .sendChatMessage(
          channelId,
          {
            author: authorName,
            role_or_festival: roleOrFestival,
            accent_color: activeBrand.primary_color,
            text,
          },
          activeBrand.festival_id
        )
        .catch(() => {});
    }
  };

  const handlePublishToForYou = async (payload: {
    headline: string;
    caption: string;
    hashtags: string[];
    format: "reel" | "carousel";
    image_url: string;
    media_url: string;
    turnaround_sec: number;
  }) => {
    const turnaroundLabel =
      payload.turnaround_sec >= 60
        ? `${Math.floor(payload.turnaround_sec / 60)}m ${
            payload.turnaround_sec % 60
          }s after set`
        : `${payload.turnaround_sec}s after set`;

    const newPost: FeedPost = {
      id: `post-${Date.now()}`,
      festival_id: activeBrand.festival_id,
      festival_name: activeBrand.name,
      festival_color: activeBrand.primary_color,
      artist_name: artistName || "Mainstage Set",
      stage_name: stageName || "Main Stage",
      format: payload.format,
      image_url: payload.image_url,
      media_url: payload.media_url,
      headline: payload.headline,
      caption: payload.caption,
      hashtags:
        payload.hashtags.length > 0
          ? payload.hashtags
          : activeBrand.mandatory_hashtags,
      posted_ago: "just now",
      turnaround_label: turnaroundLabel,
      turnaround_sec: payload.turnaround_sec,
      likes: 1,
      liked_by_me: true,
      comments: [],
    };

    if (isBackendLive) {
      setApiErrorBanner(null);
      try {
        const persisted = await rushApi.publishToFeed({
          festival_id: activeBrand.festival_id,
          moment_id: activeMomentId,
          artist_name: newPost.artist_name,
          stage_name: newPost.stage_name,
          format: payload.format,
          media_url: payload.media_url,
          cover_url: payload.image_url,
          headline: payload.headline,
          caption: payload.caption,
          hashtags: newPost.hashtags,
          turnaround_sec: payload.turnaround_sec,
        });
        setPosts((prev) => [persisted, ...prev]);
        handleTabChange("for-you");
        return;
      } catch (err) {
        showApiError(err, "Could not publish post to For You.");
        return;
      }
    }

    setPosts((prev) => [newPost, ...prev]);
    handleTabChange("for-you");
  };

  const postCountByFestival = useMemo(() => {
    const counts: Record<string, number> = {};
    posts.forEach((p) => {
      counts[p.festival_id] = (counts[p.festival_id] ?? 0) + 1;
    });
    return counts;
  }, [posts]);

  const assetCountByFestival = useMemo(() => {
    const counts: Record<string, number> = {};
    Object.entries(assetsByFestival).forEach(([id, arr]) => {
      counts[id] = arr.length;
    });
    return counts;
  }, [assetsByFestival]);

  const mobileUploadUrl = `${lanOrigin.replace(/\/+$/, "")}/mobile-upload/${
    activeBrand.festival_id
  }`;

  const handleCopyMobileUrl = () => {
    navigator.clipboard?.writeText(mobileUploadUrl).catch(() => {});
    setCopiedUrl(true);
    setTimeout(() => setCopiedUrl(false), 1800);
  };

  const handleLogin = (session: RushUserSession) => {
    clearAllFestivalTokens();
    setUnlockedFestivals({});
    setUserSession(session);
    const policy = ROLE_POLICIES[session.role] ?? ROLE_POLICIES.organizer;
    setActiveTab(policy.defaultTab);
    try {
      window.sessionStorage.setItem("rush_user_session", JSON.stringify(session));
    } catch {
      // Ignore storage errors
    }
  };

  const handleLogout = () => {
    clearAllFestivalTokens();
    setUnlockedFestivals({});
    setPendingUnlockFestival(null);
    setAiPackage(null);
    setRenderedPackage(null);
    setMomentStatus("idle");
    setUserSession(null);
    setActiveTab("festivals");
    try {
      window.sessionStorage.removeItem("rush_user_session");
      window.sessionStorage.removeItem("rush_active_tab");
      window.sessionStorage.removeItem("rush_active_festival_id");
    } catch {
      // Ignore storage errors
    }
  };

  if (!authChecked) {
    return <div className="min-h-screen" />;
  }

  if (!userSession) {
    return <LoginScreen onLogin={handleLogin} />;
  }

  const rolePolicy = ROLE_POLICIES[userSession.role] ?? ROLE_POLICIES.organizer;
  const isWorkspaceTab =
    activeTab === "upload" ||
    activeTab === "brand" ||
    activeTab === "chat" ||
    activeTab === "control-room";
  const activeBrandUnlocked =
    !activeBrand.has_password ||
    Boolean(unlockedFestivals[activeBrand.festival_id]) ||
    Boolean(getFestivalAccessToken(activeBrand.festival_id));

  const effectiveTab: ActiveTab =
    isWorkspaceTab && !activeBrandUnlocked
      ? "festivals"
      : rolePolicy.allowedTabs.includes(activeTab)
      ? activeTab
      : rolePolicy.defaultTab;

  return (
    <div className="min-h-screen w-full text-ink">
      <TopCommandBar
        festivals={festivals}
        activeBrand={activeBrand}
        unlockedFestivalIds={unlockedFestivals}
        onSelectFestival={(id) => {
          handleEnterFestival(id);
        }}
        activeTab={effectiveTab}
        onSelectTab={(tab) => {
          if (rolePolicy.allowedTabs.includes(tab)) {
            handleTabChange(tab);
          }
        }}
        assetCount={currentAssets.length}
        hasStudioPackage={Boolean(aiPackage) || momentStatus === "ready"}
        studioStatus={momentStatus}
        onOpenQr={() => setQrOpen(true)}
        allowedTabs={rolePolicy.allowedTabs}
        homeTab={rolePolicy.defaultTab}
        userName={userSession.name}
        userRole={userSession.roleLabel}
        userRoleId={userSession.role}
        userRoleCode={rolePolicy.shortCode}
        onLogout={handleLogout}
      />

      {apiErrorBanner && (
        <div className="mx-auto w-full max-w-[1160px] px-5 sm:px-8 lg:px-10 pt-3">
          <div className="flex items-center justify-between gap-3 rounded-2xl border border-rose-500/35 bg-rose-950/70 px-4 py-3 text-[13px] text-rose-100 shadow-lg">
            <div className="flex items-center gap-2.5 min-w-0">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
              <span className="truncate">{apiErrorBanner}</span>
            </div>
            <button
              type="button"
              onClick={() => setApiErrorBanner(null)}
              className="rounded-full p-1 text-rose-200 hover:bg-rose-900/60"
              aria-label="Dismiss error"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      <main className="mx-auto w-full max-w-[1160px] px-5 sm:px-8 lg:px-10">
        {effectiveTab === "festivals" && (
          <FestivalSelectorPage
            festivals={festivals}
            activeFestivalId={activeBrand.festival_id}
            unlockedFestivalIds={unlockedFestivals}
            postCountByFestival={postCountByFestival}
            assetCountByFestival={assetCountByFestival}
            canCreateFestival={rolePolicy.canCreateFestival}
            onEnterFestival={handleEnterFestival}
            onUnlockFestival={handleUnlockFestival}
            onCreateFestival={handleCreateFestival}
          />
        )}

        {effectiveTab === "for-you" && (
          <ForYouFeedPage
            posts={posts}
            festivals={festivals}
            onToggleLike={handleToggleLike}
            onAddComment={handleAddComment}
            onSelectFestival={handleEnterFestival}
          />
        )}

        {effectiveTab === "upload" && (
          <UploadHub
            key={`${userSession.role}-${userSession.name}`}
            brand={activeBrand}
            artistName={artistName}
            onArtistNameChange={setArtistName}
            stageName={stageName}
            onStageNameChange={setStageName}
            assets={currentAssets}
            uploadProgress={uploadProgress}
            onUploadFiles={handleUploadFiles}
            onIngestYoutubeUrl={handleIngestYoutubeUrl}
            isImportingYoutube={isImportingYoutube}
            onRemoveAsset={handleRemoveAsset}
            onClearAssets={handleClearAssets}
            onLoadDemoKit={handleLoadDemoKit}
            onDispatchToPipeline={startPipeline}
            onAssignAssetLocation={handleAssignAssetLocation}
            userRole={userSession.role}
            userName={userSession.name}
            canSeeVenueMap={rolePolicy.canSeeVenueMap}
            canApproveAndPublish={rolePolicy.canApproveAndPublish}
            isBackendLive={isBackendLive}
            moments={momentsByFestival[activeBrand.festival_id] ?? []}
            activeMomentId={momentIdByFestival[activeBrand.festival_id] ?? ""}
            onSelectMoment={handleSelectInboxMoment}
            onNewMoment={handleStartNewMoment}
            onRefreshMoments={() =>
              refreshFestivalMoments(activeBrand.festival_id, {
                autoHydrate: false,
              })
            }
            aiStatus={aiStatus}
          />
        )}

        {effectiveTab === "brand" && (
          <BrandDnaStudio
            brand={activeBrand}
            onUpdateBrand={handleUpdateBrand}
            onUploadLogo={handleUploadLogo}
            onAnalyzeBrandStyle={handleAnalyzeBrandStyle}
            onExtractBrandbook={handleExtractBrandbook}
            onExtractBrandSocials={handleExtractBrandSocials}
            onGoToUpload={() => handleTabChange("upload")}
          />
        )}

        {effectiveTab === "chat" && (
          <ChatPage
            activeBrand={activeBrand}
            channels={channels}
            isBackendLive={isBackendLive}
            isFestivalLocked={
              Boolean(activeBrand.has_password) &&
              !unlockedFestivals[activeBrand.festival_id]
            }
            canAccessCrossFestival={
              userSession.role === "organizer" ||
              userSession.role === "social_media"
            }
            onUnlockFestival={handleUnlockFestival}
            onRefreshChannel={handleRefreshChannel}
            onSendMessage={handleSendMessage}
          />
        )}

        {effectiveTab === "control-room" && (
          <ControlRoomHandoff
            key={`${activeMomentId}-${aiPackage ? "loaded" : "pending"}-${renderedPackage?.mode ?? "none"}`}
            brand={activeBrand}
            batch={currentBatch}
            momentStatus={momentStatus}
            aiPackage={aiPackage}
            renderedPackage={renderedPackage}
            elapsedSec={elapsedSec}
            isBackendLive={isBackendLive}
            canApproveAndPublish={rolePolicy.canApproveAndPublish}
            errorMessage={pipelineError}
            aiStatus={aiStatus}
            onRetryProcess={startPipeline}
            onRegenerateCopy={handleRegenerateCopy}
            onRerenderCarousel={handleRerenderCarousel}
            onExtractLivestreamClips={async (): Promise<LivestreamClipItem[]> => {
              const momentId = await ensureMomentId();
              const res = await rushApi.extractLivestreamClips(
                momentId,
                activeBrand.festival_id
              );
              setAiPackage((prev) =>
                prev
                  ? { ...prev, livestream_clips: res.clips }
                  : {
                      moment_id: momentId,
                      artist_name: artistName || "Mainstage Set",
                      stage_name: stageName || "Main Stage",
                      mode: "video_only",
                      livestream_clips: res.clips,
                      copy: {
                        caption:
                          res.clips[0]?.captions?.[res.clips[0].shown_caption]
                            ?.description ?? "",
                        hashtags:
                          res.clips[0]?.captions?.[res.clips[0].shown_caption]
                            ?.hashtags ?? activeBrand.mandatory_hashtags,
                        variants: [],
                      },
                    }
              );
              return res.clips;
            }}
            onSwitchClipStyle={async (
              rank: number,
              style: CaptionStyle
            ): Promise<LivestreamClipItem | null> => {
              const momentId = await ensureMomentId();
              const res = await rushApi.updateLivestreamClipStyle(
                momentId,
                rank,
                style,
                activeBrand.festival_id
              );
              setAiPackage((prev) =>
                prev ? { ...prev, livestream_clips: res.clips } : prev
              );
              return res.clip ?? null;
            }}
            onUpdateAIPackage={setAiPackage}
            onBackToUpload={() => handleTabChange("upload")}
            onPublishToForYou={handlePublishToForYou}
          />
        )}
      </main>

      {/* Real Scannable Mobile Upload QR Modal */}
      {qrOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4 backdrop-blur-sm"
          onClick={() => setQrOpen(false)}
        >
          <div
            className="w-full max-w-sm overflow-hidden rounded-[28px] border border-ink/[0.1] bg-surface p-6 text-center shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/brand/rush-logo-dark.png"
                alt="rush"
                className="h-6 w-auto object-contain"
              />
              <button
                type="button"
                onClick={() => setQrOpen(false)}
                className="rounded-full p-1.5 text-ink-2 hover:bg-ink/[0.08] hover:text-ink"
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <h3 className="text-lg font-semibold text-ink">
              Upload from phone
            </h3>
            <p className="mt-1 text-[13px] text-ink-2">
              Scan this QR code on the same Wi-Fi to drop media directly into{" "}
              <strong className="text-ink">{activeBrand.name}</strong>.
            </p>

            <div className="my-5 flex items-center justify-center rounded-2xl bg-ink p-5">
              <QRCodeSVG
                value={mobileUploadUrl}
                size={164}
                bgColor="#F2F1EC"
                fgColor="#0B0B0C"
                level="M"
              />
            </div>

            <div className="text-left">
              <label
                htmlFor="lan-origin-input"
                className="block text-[11px] font-medium text-ink-2"
              >
                {lanOrigin.startsWith("https://")
                  ? "Public HTTPS mobile upload origin (works on 4G/5G)"
                  : "Server URL (auto-detected LAN IP for Wi-Fi scanning)"}
              </label>
              <div className="mt-1 flex items-center gap-1.5">
                <input
                  id="lan-origin-input"
                  type="text"
                  value={lanOrigin}
                  onChange={(e) => setLanOrigin(e.target.value)}
                  className="flex-1 rounded-xl border border-ink/[0.09] bg-well px-3 py-1.5 font-mono text-[11.5px] text-ink focus:border-accent focus:outline-none"
                />
                <button
                  type="button"
                  onClick={handleCopyMobileUrl}
                  className="flex h-8 w-8 items-center justify-center rounded-xl border border-ink/[0.09] bg-surface text-ink hover:bg-ink/[0.06]"
                  title="Copy link"
                >
                  {copiedUrl ? (
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                </button>
              </div>
            </div>

            <div className="mt-4 flex items-center justify-center">
              <Link
                href={`/mobile-upload/${activeBrand.festival_id}`}
                onClick={() => setQrOpen(false)}
                className="inline-flex items-center gap-1.5 rounded-full bg-accent px-4 py-2 text-[12.5px] font-semibold text-on-accent hover:bg-accent-hover"
              >
                <span>Open mobile upload page</span>
                <ExternalLink className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        </div>
      )}

      {/* Global Password Gate Modal (for Switcher Dropdown & For You Festival Jumps) */}
      {pendingUnlockFestival && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-sm"
          onClick={() => setPendingUnlockFestival(null)}
        >
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!gatePass.trim()) return;
              setGateUnlocking(true);
              setGateError(null);
              const targetId = pendingUnlockFestival.festival_id;
              const ok = await handleUnlockFestival(targetId, gatePass.trim());
              setGateUnlocking(false);
              if (ok) {
                setPendingUnlockFestival(null);
                setGatePass("");
                setActiveFestivalId(targetId);
                try {
                  window.sessionStorage.setItem(
                    "rush_active_festival_id",
                    targetId
                  );
                } catch {
                  // Ignore storage errors
                }
                setDispatchedAt(null);
                setMomentStatus("idle");
                setAiPackage(null);
                setRenderedPackage(null);
                handleTabChange("upload");
              } else {
                setGateError("Incorrect access code for this community.");
              }
            }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-sm rounded-[28px] border border-ink/[0.1] bg-surface p-7 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Lock className="h-4 w-4 text-accent" />
                {getFestivalLogoSrc(pendingUnlockFestival) ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={getFestivalLogoSrc(pendingUnlockFestival)!}
                    alt={pendingUnlockFestival.name}
                    className="h-5 w-auto object-contain"
                  />
                ) : (
                  <h3 className="text-base font-semibold text-ink">
                    {pendingUnlockFestival.name}
                  </h3>
                )}
              </div>
              <button
                type="button"
                onClick={() => setPendingUnlockFestival(null)}
                className="rounded-full p-1.5 text-ink-2 hover:bg-elevated hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-3 text-[13px] leading-relaxed text-ink-2">
              This festival community is private. Enter its access code to
              switch workspaces.
            </p>
            <input
              type="password"
              value={gatePass}
              onChange={(e) => setGatePass(e.target.value)}
              placeholder="Enter community access code..."
              autoFocus
              className="mt-4 w-full rounded-2xl border border-ink/[0.12] bg-well px-4 py-2.5 text-[14px] text-ink focus:border-accent focus:outline-none"
            />
            {gateError && (
              <p className="mt-2 text-[12px] text-rose-400">{gateError}</p>
            )}
            <button
              type="submit"
              disabled={gateUnlocking || !gatePass.trim()}
              className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent py-2.5 text-[13.5px] font-semibold text-on-accent hover:bg-accent-hover disabled:opacity-40"
            >
              {gateUnlocking && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>Unlock & Switch</span>
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
