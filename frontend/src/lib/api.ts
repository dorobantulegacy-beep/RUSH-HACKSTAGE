import {
  AIPackage,
  AIStatusResponse,
  AssetSource,
  BrandExtractionResult,
  BrandProfile,
  BrandSocialsPayload,
  BrandStyleAnalysis,
  CaptionStyle,
  CreateFestivalRequest,
  CreateMomentRequest,
  FestivalMomentSummary,
  IngestAsset,
  LivestreamClipItem,
  LocationSource,
  MomentStatus,
  MomentStatusResponse,
  PublishFeedRequest,
  RegenerateCopyResponse,
  RenderedPackage,
  RerenderCarouselRequest,
  VisualPresetId,
  WatermarkPosition,
} from "@/types/contracts";
import type { ChatChannel, ChatMessage, FeedPost } from "@/data/community";

/**
 * Single HTTP client for RUSH Backend (FastAPI on :8000).
 * Automatically uses the current LAN hostname when opened from a phone via QR,
 * unless NEXT_PUBLIC_API_URL is explicitly configured.
 */
export function getApiBaseUrl(): string {
  if (process.env.NEXT_PUBLIC_API_URL) {
    return process.env.NEXT_PUBLIC_API_URL.replace(/\/+$/, "");
  }
  if (typeof window !== "undefined") {
    // Use same-origin Next.js reverse proxy rewrites so localhost, LAN Wi-Fi,
    // and public HTTPS tunnels (e.g. Cloudflare Tunnel) work over 1 single URL
    // with zero mixed-content or cross-port issues.
    return "";
  }
  return "http://127.0.0.1:8000";
}

/**
 * Resolves relative backend storage URLs (/storage/...) against the FastAPI host,
 * while leaving local Next.js assets (/demo/...), blob:, data:, and http(s): intact.
 */
export function resolveMediaUrl(url: string | undefined | null): string {
  if (!url) return "";
  if (
    url.startsWith("http://") ||
    url.startsWith("https://") ||
    url.startsWith("blob:") ||
    url.startsWith("data:") ||
    url.startsWith("/demo/")
  ) {
    return url;
  }
  if (url.startsWith("/storage/") || url.startsWith("/api/")) {
    return `${getApiBaseUrl()}${url}`;
  }
  return url;
}

const TOKEN_STORAGE_PREFIX = "rush_festival_token_";

export function getFestivalAccessToken(festivalId: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(`${TOKEN_STORAGE_PREFIX}${festivalId}`);
  } catch {
    return null;
  }
}

export function setFestivalAccessToken(
  festivalId: string,
  token: string
): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(`${TOKEN_STORAGE_PREFIX}${festivalId}`, token);
  } catch {
    // Ignore storage quota / private mode failures
  }
}

export function clearAllFestivalTokens(): void {
  if (typeof window === "undefined") return;
  try {
    const keysToRemove: string[] = [];
    for (let i = 0; i < window.sessionStorage.length; i++) {
      const k = window.sessionStorage.key(i);
      if (k && k.startsWith(TOKEN_STORAGE_PREFIX)) {
        keysToRemove.push(k);
      }
    }
    keysToRemove.forEach((k) => window.sessionStorage.removeItem(k));
  } catch {
    // Ignore storage failures
  }
}

export class ApiError extends Error {
  status: number;
  detail?: unknown;
  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function extractApiErrorMessage(
  err: unknown,
  fallback = "Unexpected server error."
): string {
  if (err instanceof ApiError) {
    const raw = err.detail;
    if (typeof raw === "string" && raw.trim()) {
      try {
        const parsed = JSON.parse(raw) as { detail?: unknown; message?: unknown };
        if (typeof parsed.detail === "string" && parsed.detail.trim()) {
          return parsed.detail.trim();
        }
        if (typeof parsed.message === "string" && parsed.message.trim()) {
          return parsed.message.trim();
        }
      } catch {
        return raw.trim();
      }
    }
    if (raw && typeof raw === "object") {
      const obj = raw as { detail?: unknown; message?: unknown };
      if (typeof obj.detail === "string" && obj.detail.trim()) {
        return obj.detail.trim();
      }
      if (typeof obj.message === "string" && obj.message.trim()) {
        return obj.message.trim();
      }
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

// --- Normalizers between FastAPI backend shapes and UI contracts ---

const PRESET_TO_UI: Record<string, VisualPresetId> = {
  "stage contrast": "neon_high_contrast",
  neon_high_contrast: "neon_high_contrast",
  "35mm analog": "warm_sunset_film",
  warm_sunset_film: "warm_sunset_film",
  "clean editorial": "clean_editorial",
  clean_editorial: "clean_editorial",
  "noir backstage": "monochrome_stage",
  monochrome_stage: "monochrome_stage",
};

const VALID_FONTS = new Set([
  "Bricolage Grotesque",
  "Space Grotesk",
  "Montserrat",
  "Syne",
  "Inter",
  "Bebas Neue",
]);

function normalizePresetToUi(raw: unknown): VisualPresetId {
  if (typeof raw !== "string") return "neon_high_contrast";
  return PRESET_TO_UI[raw.trim().toLowerCase()] ?? "neon_high_contrast";
}

function normalizeWatermarkToUi(raw: unknown): WatermarkPosition {
  const normalized =
    typeof raw === "string" ? raw.trim().toLowerCase().replace(/-/g, "_") : "";
  if (
    normalized === "top_left" ||
    normalized === "top_right" ||
    normalized === "bottom_left" ||
    normalized === "bottom_right"
  ) {
    return normalized;
  }
  return "bottom_right";
}

function parseHashtags(raw: unknown, jsonRaw?: unknown): string[] {
  if (Array.isArray(raw)) {
    return raw.filter((x): x is string => typeof x === "string");
  }
  if (typeof jsonRaw === "string" && jsonRaw.trim()) {
    try {
      const parsed = JSON.parse(jsonRaw);
      if (Array.isArray(parsed)) {
        return parsed.filter((x): x is string => typeof x === "string");
      }
    } catch {
      // Ignore malformed JSON
    }
  }
  return [];
}

function normalizeFestival(raw: Record<string, unknown>): BrandProfile {
  const fontRaw =
    typeof raw.font_family === "string"
      ? raw.font_family
      : "Bricolage Grotesque";
  const font_family = (
    VALID_FONTS.has(fontRaw) ? fontRaw : "Bricolage Grotesque"
  ) as BrandProfile["font_family"];
  return {
    festival_id: String(raw.festival_id ?? ""),
    name: String(raw.name ?? "Festival"),
    edition: String(raw.edition ?? "2026"),
    location: String(raw.location ?? ""),
    primary_color: String(raw.primary_color ?? "#E11D48"),
    secondary_color: String(raw.secondary_color ?? "#F4F4F6"),
    font_family,
    logo_path: typeof raw.logo_path === "string" ? raw.logo_path : "",
    visual_preset: normalizePresetToUi(raw.visual_preset),
    tone_of_voice: String(raw.tone_of_voice ?? ""),
    mandatory_hashtags: parseHashtags(
      raw.mandatory_hashtags,
      raw.mandatory_hashtags_json
    ),
    watermark_position: normalizeWatermarkToUi(raw.watermark_position),
    reference_examples: Array.isArray(raw.reference_examples)
      ? (raw.reference_examples as BrandProfile["reference_examples"])
      : [],
    ai_style_notes:
      typeof raw.ai_style_notes === "string" ? raw.ai_style_notes : undefined,
    posts_count:
      typeof raw.posts_count === "number" ? raw.posts_count : undefined,
    assets_count:
      typeof raw.assets_count === "number" ? raw.assets_count : undefined,
    has_password: Boolean(raw.has_password),
  };
}

export function normalizeAsset(raw: Record<string, unknown>): IngestAsset {
  const backendMediaType = String(raw.media_type ?? "photo");
  const isPhoto = backendMediaType === "photo";
  const isLive = backendMediaType === "live";
  const source: AssetSource = isPhoto
    ? "photographer"
    : isLive
    ? "livestream"
    : "videographer";
  const originalPath = typeof raw.original_path === "string" ? raw.original_path : "";
  const thumbPath =
    typeof raw.thumb_url === "string"
      ? raw.thumb_url
      : typeof raw.thumb_path === "string"
      ? raw.thumb_path
      : undefined;
  const proxyPath =
    typeof raw.proxy_url === "string"
      ? raw.proxy_url
      : typeof raw.proxy_path === "string"
      ? raw.proxy_path
      : undefined;
  const fallbackName =
    originalPath.split("/").pop() || String(raw.file_id ?? "asset");
  const creatorRole =
    raw.creator_role === "photographer" || raw.creator_role === "videographer"
      ? raw.creator_role
      : isPhoto
      ? "photographer"
      : "videographer";

  return {
    file_id: String(raw.file_id ?? ""),
    name: typeof raw.name === "string" ? raw.name : fallbackName,
    title: typeof raw.title === "string" ? raw.title : undefined,
    source,
    media_type: isPhoto ? "photo" : "video",
    size_bytes: typeof raw.size_bytes === "number" ? raw.size_bytes : 0,
    preview_url:
      typeof raw.preview_url === "string"
        ? raw.preview_url
        : thumbPath || proxyPath || originalPath || "",
    thumb_url: thumbPath,
    proxy_url: proxyPath,
    duration_sec:
      typeof raw.duration_sec === "number" ? raw.duration_sec : undefined,
    width: typeof raw.width === "number" ? raw.width : undefined,
    height: typeof raw.height === "number" ? raw.height : undefined,
    captured_at:
      typeof raw.captured_at === "string" ? raw.captured_at : undefined,
    latitude: typeof raw.latitude === "number" ? raw.latitude : undefined,
    longitude: typeof raw.longitude === "number" ? raw.longitude : undefined,
    location_label:
      typeof raw.location_label === "string" ? raw.location_label : undefined,
    zone_id: typeof raw.zone_id === "string" ? raw.zone_id : undefined,
    location_source:
      raw.location_source === "exif_gps" ||
      raw.location_source === "device_gps" ||
      raw.location_source === "manual" ||
      raw.location_source === "unlocated"
        ? (raw.location_source as LocationSource)
        : undefined,
    location_confidence:
      typeof raw.location_confidence === "number"
        ? raw.location_confidence
        : undefined,
    creator_name:
      typeof raw.creator_name === "string" ? raw.creator_name : undefined,
    creator_role: creatorRole,
    contributor_tag:
      typeof raw.contributor_tag === "string" && raw.contributor_tag.trim()
        ? raw.contributor_tag
        : typeof raw.creator_name === "string" && raw.creator_name.trim()
        ? raw.creator_name
        : isPhoto
        ? "Photographer"
        : isLive
        ? "Livestream"
        : "Videographer",
    uploaded_at: String(raw.uploaded_at ?? raw.created_at ?? new Date().toISOString()),
  };
}

function formatTurnaroundLabel(sec: number): string {
  if (!Number.isFinite(sec) || sec <= 0) return "Live";
  const rounded = Math.round(sec);
  return `${Math.floor(rounded / 60)}m ${rounded % 60}s after set`;
}

function normalizeComment(raw: Record<string, unknown>) {
  return {
    id: String(raw.comment_id ?? raw.id ?? `c-${Date.now()}`),
    author: String(raw.author ?? "Team"),
    festival_tag: String(raw.festival_tag ?? ""),
    text: String(raw.text ?? ""),
    time: String(raw.time ?? raw.created_at ?? "just now"),
  };
}

function normalizeFeedPost(raw: Record<string, unknown>): FeedPost {
  const turnaround =
    typeof raw.turnaround_sec === "number" ? raw.turnaround_sec : 60;
  const mediaUrl = typeof raw.media_url === "string" ? raw.media_url : "";
  const coverUrl = typeof raw.cover_url === "string" ? raw.cover_url : "";
  const rawComments = Array.isArray(raw.comments) ? raw.comments : [];
  return {
    id: String(raw.post_id ?? raw.id ?? ""),
    festival_id: String(raw.festival_id ?? ""),
    festival_name: String(raw.festival_name ?? raw.festival_id ?? "RUSH"),
    festival_color: String(raw.festival_color ?? "#F0521A"),
    artist_name: String(raw.artist_name ?? "Mainstage Set"),
    stage_name: String(raw.stage_name ?? "Main Stage"),
    format: raw.format === "carousel" ? "carousel" : "reel",
    image_url: coverUrl || mediaUrl || "",
    media_url: mediaUrl || undefined,
    headline: String(raw.headline ?? "LIVE SET"),
    caption: String(raw.caption ?? ""),
    hashtags: parseHashtags(raw.hashtags, raw.hashtags_json),
    posted_ago: String(raw.posted_ago ?? "live"),
    turnaround_label:
      typeof raw.turnaround_label === "string"
        ? raw.turnaround_label
        : formatTurnaroundLabel(turnaround),
    turnaround_sec: turnaround,
    likes: typeof raw.likes === "number" ? raw.likes : 0,
    comments: rawComments.map((c) =>
      normalizeComment(c as Record<string, unknown>)
    ),
  };
}

function normalizeChatMessage(raw: Record<string, unknown>): ChatMessage {
  const created = String(raw.time ?? raw.created_at ?? "now");
  const shortTime =
    created.includes(" ") && created.length >= 16
      ? created.slice(11, 16)
      : created;
  return {
    id: String(raw.message_id ?? raw.id ?? `msg-${Date.now()}`),
    author: String(raw.author ?? "Team"),
    role_or_festival: String(raw.role_or_festival ?? ""),
    accent_color: String(raw.accent_color ?? "#111113"),
    text: String(raw.text ?? ""),
    time: shortTime,
    attachment_label:
      typeof raw.attachment_label === "string"
        ? raw.attachment_label
        : undefined,
    is_me: raw.author === "You",
  };
}

function normalizeChatChannel(raw: Record<string, unknown>): ChatChannel {
  const rawName = String(raw.name ?? "general");
  return {
    id: String(raw.channel_id ?? raw.id ?? ""),
    name: rawName.replace(/^#/, ""),
    topic: String(raw.topic ?? ""),
    scope: raw.scope === "inter" ? "inter" : "festival",
    festival_id:
      typeof raw.festival_id === "string" ? raw.festival_id : undefined,
    messages: Array.isArray(raw.messages)
      ? raw.messages.map((m) => normalizeChatMessage(m as Record<string, unknown>))
      : [],
  };
}

async function request<T>(
  path: string,
  options: RequestInit & { festivalId?: string; timeoutMs?: number } = {}
): Promise<T> {
  const { festivalId, timeoutMs = 15000, headers, ...init } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  const mergedHeaders = new Headers(headers);
  if (
    !(init.body instanceof FormData) &&
    init.body !== undefined &&
    !mergedHeaders.has("Content-Type")
  ) {
    mergedHeaders.set("Content-Type", "application/json");
  }
  if (festivalId) {
    const token = getFestivalAccessToken(festivalId);
    if (token) {
      mergedHeaders.set("X-Festival-Token", token);
    }
  }

  try {
    const res = await fetch(`${getApiBaseUrl()}${path}`, {
      ...init,
      headers: mergedHeaders,
      signal: controller.signal,
    });
    if (!res.ok) {
      let detail: unknown;
      try {
        detail = await res.json();
      } catch {
        detail = await res.text();
      }
      throw new ApiError(
        `API ${res.status} on ${path}`,
        res.status,
        detail
      );
    }
    if (res.status === 204) {
      return undefined as T;
    }
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

export const rushApi = {
  /** Quick connectivity check to detect whether FastAPI (:8000) is live */
  async checkHealth(): Promise<boolean> {
    try {
      await request("/api/health", { timeoutMs: 2500 });
      return true;
    } catch {
      return false;
    }
  },

  /** Returns active calibrated AI model, Vertex AI status, scorer & playbook info */
  getAiStatus(): Promise<AIStatusResponse> {
    return request<AIStatusResponse>("/api/ai/status", { timeoutMs: 5000 });
  },

  // --- 1–5. FESTIVALS & BRAND DNA ---

  async listFestivals(): Promise<BrandProfile[]> {
    const resp = await request<
      { festivals?: Record<string, unknown>[] } | Record<string, unknown>[]
    >("/api/festivals");
    const list = Array.isArray(resp) ? resp : resp.festivals ?? [];
    return list.map(normalizeFestival);
  },

  async createFestival(payload: CreateFestivalRequest): Promise<BrandProfile> {
    const resp = await request<
      { festival?: Record<string, unknown>; token?: string } & Record<string, unknown>
    >("/api/festivals", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const normalized = normalizeFestival(
      (resp.festival ?? resp) as Record<string, unknown>
    );
    if (typeof resp.token === "string" && resp.token && normalized.festival_id) {
      setFestivalAccessToken(normalized.festival_id, resp.token);
    }
    return normalized;
  },

  async unlockFestival(
    festivalId: string,
    password: string,
    options?: { displayName?: string; role?: string }
  ): Promise<{ unlocked: boolean; token?: string; role?: string }> {
    const requestedRole = options?.role || "member";
    const bodyPayload: Record<string, string> = {
      password,
      role: requestedRole,
    };
    if (options?.displayName?.trim()) {
      bodyPayload.display_name = options.displayName.trim();
    }
    try {
      return await request<{ unlocked: boolean; token?: string; role?: string }>(
        `/api/festivals/${encodeURIComponent(festivalId)}/unlock`,
        {
          method: "POST",
          festivalId,
          body: JSON.stringify(bodyPayload),
        }
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        return { unlocked: false };
      }
      // If an organizer already exists for this festival, fall back cleanly to member token
      if (
        err instanceof ApiError &&
        err.status === 403 &&
        requestedRole === "organizer"
      ) {
        return await request<{
          unlocked: boolean;
          token?: string;
          role?: string;
        }>(`/api/festivals/${encodeURIComponent(festivalId)}/unlock`, {
          method: "POST",
          body: JSON.stringify({
            password,
            role: "member",
            ...(options?.displayName?.trim()
              ? { display_name: options.displayName.trim() }
              : {}),
          }),
        });
      }
      throw err;
    }
  },

  async updateBrand(
    festivalId: string,
    brand: Partial<BrandProfile>
  ): Promise<BrandProfile> {
    const resp = await request<
      { festival?: Record<string, unknown> } & Record<string, unknown>
    >(`/api/festivals/${encodeURIComponent(festivalId)}/brand`, {
      method: "PUT",
      festivalId,
      body: JSON.stringify(brand),
    });
    return normalizeFestival(
      (resp.festival ?? resp) as Record<string, unknown>
    );
  },

  uploadLogo(
    festivalId: string,
    file: File
  ): Promise<{ logo_path: string; logo_url?: string }> {
    const form = new FormData();
    form.append("file", file);
    return request<{ logo_path: string; logo_url?: string }>(
      `/api/festivals/${encodeURIComponent(festivalId)}/logo`,
      {
        method: "POST",
        festivalId,
        body: form,
        timeoutMs: 30000,
      }
    );
  },

  analyzeBrandStyle(
    festivalId: string,
    files?: File[]
  ): Promise<BrandStyleAnalysis> {
    if (files && files.length > 0) {
      const form = new FormData();
      files.forEach((f) => form.append("files", f));
      return request<BrandStyleAnalysis>(
        `/api/festivals/${encodeURIComponent(festivalId)}/brand/analyze`,
        {
          method: "POST",
          festivalId,
          body: form,
          timeoutMs: 45000,
        }
      );
    }
    return request<BrandStyleAnalysis>(
      `/api/festivals/${encodeURIComponent(festivalId)}/brand/analyze`,
      {
        method: "POST",
        festivalId,
        body: JSON.stringify({}),
        timeoutMs: 45000,
      }
    );
  },

  extractBrandbook(
    festivalId: string,
    file: File
  ): Promise<BrandExtractionResult> {
    const form = new FormData();
    form.append("file", file);
    return request<BrandExtractionResult>(
      `/api/festivals/${encodeURIComponent(festivalId)}/brand/extract-brandbook`,
      {
        method: "POST",
        festivalId,
        body: form,
        timeoutMs: 60000,
      }
    );
  },

  extractBrandSocials(
    festivalId: string,
    payload: BrandSocialsPayload
  ): Promise<BrandExtractionResult> {
    return request<BrandExtractionResult>(
      `/api/festivals/${encodeURIComponent(festivalId)}/brand/extract-socials`,
      {
        method: "POST",
        festivalId,
        body: JSON.stringify(payload),
        timeoutMs: 60000,
      }
    );
  },

  async listFestivalMoments(
    festivalId: string,
    limit = 30
  ): Promise<FestivalMomentSummary[]> {
    const resp = await request<{
      festival_id?: string;
      moments?: Record<string, unknown>[];
    }>(
      `/api/festivals/${encodeURIComponent(festivalId)}/moments?limit=${encodeURIComponent(
        String(limit)
      )}`,
      {
        festivalId,
        timeoutMs: 10000,
      }
    );
    const list = Array.isArray(resp.moments) ? resp.moments : [];
    return list.map((raw) => {
      const rawAssets = Array.isArray(raw.assets) ? raw.assets : [];
      const assets = rawAssets.map((a) =>
        normalizeAsset(a as Record<string, unknown>)
      );
      const errMsg =
        typeof raw.error === "string"
          ? raw.error
          : typeof raw.error_message === "string"
          ? raw.error_message
          : null;
      return {
        moment_id: String(raw.moment_id ?? ""),
        festival_id: String(raw.festival_id ?? festivalId),
        artist_name: String(raw.artist_name ?? "Stage Moment"),
        stage_name: String(raw.stage_name ?? "Main Stage"),
        status: (typeof raw.status === "string"
          ? raw.status
          : "uploading") as MomentStatus,
        processing_time_sec:
          typeof raw.processing_time_sec === "number"
            ? raw.processing_time_sec
            : null,
        error_message: errMsg,
        error: errMsg,
        created_at:
          typeof raw.created_at === "string" ? raw.created_at : null,
        assets_count:
          typeof raw.assets_count === "number"
            ? raw.assets_count
            : assets.length,
        assets,
        ai_package: (raw.ai_package as AIPackage | null) ?? null,
        rendered_package:
          (raw.rendered_package as RenderedPackage | null) ?? null,
      };
    });
  },

  // --- 6–12. MOMENTS, ASSETS & AI PIPELINE ---

  createMoment(
    payload: CreateMomentRequest
  ): Promise<{ moment_id: string; festival_id: string; status: string }> {
    return request("/api/moments", {
      method: "POST",
      festivalId: payload.festival_id,
      body: JSON.stringify(payload),
    });
  },

  /**
   * Real multipart/form-data upload with automatic batching (<= 40 MB / 10 files per POST)
   * so large bursts of 50–300 raw DSLR photos never trigger Cloudflare's 100 MB 413 limit,
   * with smooth cumulative progress reporting (0–100) for Desktop and Mobile QR Upload.
   */
  async uploadMomentAssets(
    momentId: string,
    files: File[],
    options?: {
      festivalId?: string;
      source?: string;
      contributorTag?: string;
      creatorName?: string;
      creatorRole?: "photographer" | "videographer";
      locationLabel?: string;
      latitude?: number;
      longitude?: number;
      onProgress?: (percent: number) => void;
    }
  ): Promise<{ assets: IngestAsset[] }> {
    const MAX_BATCH_BYTES = 40 * 1024 * 1024; // Keep well below Cloudflare's 100 MB per-request limit
    const MAX_BATCH_FILES = 10;

    const batches: File[][] = [];
    let currentBatch: File[] = [];
    let currentBytes = 0;

    for (const file of files) {
      const fSize = Math.max(file.size || 0, 1);
      if (
        currentBatch.length > 0 &&
        (currentBytes + fSize > MAX_BATCH_BYTES ||
          currentBatch.length >= MAX_BATCH_FILES)
      ) {
        batches.push(currentBatch);
        currentBatch = [];
        currentBytes = 0;
      }
      currentBatch.push(file);
      currentBytes += fSize;
    }
    if (currentBatch.length > 0) {
      batches.push(currentBatch);
    }

    const totalBytes = Math.max(
      1,
      files.reduce((sum, f) => sum + Math.max(f.size || 0, 1), 0)
    );
    let completedBytes = 0;
    const allAssets: IngestAsset[] = [];

    const uploadSingleBatch = (
      batchFiles: File[],
      batchBytes: number
    ): Promise<IngestAsset[]> =>
      new Promise((resolve, reject) => {
        const form = new FormData();
        batchFiles.forEach((file) => form.append("files", file));
        if (options?.source) {
          form.append("source", options.source);
        }
        if (options?.contributorTag) {
          form.append("contributor_tag", options.contributorTag);
        }
        if (options?.creatorName) {
          form.append("creator_name", options.creatorName);
        }
        if (options?.creatorRole) {
          form.append("creator_role", options.creatorRole);
        }
        if (options?.locationLabel) {
          form.append("location_label", options.locationLabel);
        }
        if (
          typeof options?.latitude === "number" &&
          typeof options?.longitude === "number"
        ) {
          form.append("latitude", String(options.latitude));
          form.append("longitude", String(options.longitude));
        }

        const xhr = new XMLHttpRequest();
        xhr.open(
          "POST",
          `${getApiBaseUrl()}/api/moments/${encodeURIComponent(momentId)}/assets`
        );

        if (options?.festivalId) {
          const token = getFestivalAccessToken(options.festivalId);
          if (token) {
            xhr.setRequestHeader("X-Festival-Token", token);
          }
        }

        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable && options?.onProgress) {
            const batchFraction = ev.total > 0 ? ev.loaded / ev.total : 0;
            const overall = Math.min(
              99,
              Math.round(
                ((completedBytes + batchFraction * batchBytes) / totalBytes) *
                  100
              )
            );
            options.onProgress(overall);
          }
        };

        xhr.onload = () => {
          if (xhr.status >= 200 && xhr.status < 300) {
            try {
              const parsed = JSON.parse(xhr.responseText);
              const rawList = Array.isArray(parsed)
                ? parsed
                : parsed.assets ?? [];
              resolve(
                rawList.map((item: Record<string, unknown>) =>
                  normalizeAsset(item)
                )
              );
            } catch {
              resolve([]);
            }
          } else if (xhr.status === 413) {
            reject(
              new ApiError(
                "Single file exceeds Cloudflare's 100 MB tunnel limit — use a smaller clip, YouTube Live URL, or upload directly on http://localhost:3001.",
                413
              )
            );
          } else {
            const rawText = (xhr.responseText || "").trim();
            const isHtml = rawText.startsWith("<");
            reject(
              new ApiError(
                isHtml
                  ? `Upload failed with HTTP ${xhr.status}. Please retry.`
                  : `Upload failed (${xhr.status})`,
                xhr.status,
                isHtml ? undefined : rawText
              )
            );
          }
        };

        xhr.onerror = () =>
          reject(new ApiError("Network error while uploading assets", 0));
        xhr.ontimeout = () => reject(new ApiError("Upload timed out", 408));
        xhr.timeout = 180000;
        xhr.send(form);
      });

    for (const batch of batches) {
      const batchBytes = batch.reduce(
        (sum, f) => sum + Math.max(f.size || 0, 1),
        0
      );
      const uploaded = await uploadSingleBatch(batch, batchBytes);
      allAssets.push(...uploaded);
      completedBytes += batchBytes;
      options?.onProgress?.(
        Math.min(100, Math.round((completedBytes / totalBytes) * 100))
      );
    }

    return { assets: allAssets };
  },

  deleteMomentAsset(
    momentId: string,
    fileId: string,
    festivalId?: string
  ): Promise<{ deleted: boolean }> {
    return request(
      `/api/moments/${encodeURIComponent(momentId)}/assets/${encodeURIComponent(fileId)}`,
      {
        method: "DELETE",
        festivalId,
      }
    );
  },

  async updateAssetLocation(
    momentId: string,
    fileId: string,
    payload: {
      latitude?: number;
      longitude?: number;
      location_label?: string;
      zone_id?: string;
    },
    festivalId?: string
  ): Promise<IngestAsset> {
    const resp = await request<{ asset: Record<string, unknown> }>(
      `/api/moments/${encodeURIComponent(momentId)}/assets/${encodeURIComponent(fileId)}/location`,
      {
        method: "PATCH",
        festivalId,
        body: JSON.stringify(payload),
      }
    );
    return normalizeAsset(resp.asset);
  },

  async ingestYoutubeStream(
    momentId: string,
    payload: {
      url: string;
      clipDurationSec?: number;
      startSec?: number;
      creatorName?: string;
      locationLabel?: string;
    },
    festivalId?: string
  ): Promise<{
    moment_id: string;
    asset: IngestAsset;
    youtube: { title: string; uploader: string; is_live: boolean };
  }> {
    const resp = await request<{
      moment_id: string;
      asset: Record<string, unknown>;
      youtube: { title: string; uploader: string; is_live: boolean };
    }>(`/api/moments/${encodeURIComponent(momentId)}/youtube-ingest`, {
      method: "POST",
      festivalId,
      timeoutMs: 240000,
      body: JSON.stringify({
        url: payload.url,
        clip_duration_sec: payload.clipDurationSec ?? 90,
        ...(typeof payload.startSec === "number"
          ? { start_sec: payload.startSec }
          : {}),
        ...(payload.creatorName ? { creator_name: payload.creatorName } : {}),
        ...(payload.locationLabel
          ? { location_label: payload.locationLabel }
          : {}),
      }),
    });
    return {
      moment_id: resp.moment_id,
      asset: normalizeAsset(resp.asset),
      youtube: resp.youtube,
    };
  },

  processMoment(
    momentId: string,
    festivalId?: string
  ): Promise<{ moment_id: string; status: string }> {
    return request(`/api/moments/${encodeURIComponent(momentId)}/process`, {
      method: "POST",
      festivalId,
      timeoutMs: 15000,
    });
  },

  async getMomentStatus(
    momentId: string,
    festivalId?: string
  ): Promise<MomentStatusResponse & { assets?: IngestAsset[] }> {
    const resp = await request<
      MomentStatusResponse & {
        error_message?: string;
        assets?: Record<string, unknown>[];
      }
    >(`/api/moments/${encodeURIComponent(momentId)}/status`, {
      festivalId,
      timeoutMs: 10000,
    });
    return {
      ...resp,
      error: resp.error ?? resp.error_message,
      assets: Array.isArray(resp.assets)
        ? resp.assets.map(normalizeAsset)
        : undefined,
    };
  },

  regenerateCopy(
    momentId: string,
    instruction: string,
    festivalId?: string
  ): Promise<RegenerateCopyResponse> {
    return request<RegenerateCopyResponse>(
      `/api/moments/${encodeURIComponent(momentId)}/regenerate-copy`,
      {
        method: "POST",
        festivalId,
        body: JSON.stringify({ instruction }),
        timeoutMs: 25000,
      }
    );
  },

  async rerenderCarousel(
    momentId: string,
    payload: RerenderCarouselRequest,
    festivalId?: string
  ): Promise<RenderedPackage> {
    const resp = await request<
      RenderedPackage & { rendered_package?: RenderedPackage }
    >(`/api/moments/${encodeURIComponent(momentId)}/rerender-carousel`, {
      method: "POST",
      festivalId,
      body: JSON.stringify(payload),
      timeoutMs: 25000,
    });
    return resp.rendered_package ?? resp;
  },

  extractLivestreamClips(
    momentId: string,
    festivalId?: string
  ): Promise<{
    moment_id: string;
    source_file_id: string;
    clips: LivestreamClipItem[];
    processing_time_sec: number;
  }> {
    return request(`/api/moments/${encodeURIComponent(momentId)}/livestream-clips`, {
      method: "POST",
      festivalId,
      timeoutMs: 240000,
    });
  },

  updateLivestreamClipStyle(
    momentId: string,
    rank: number,
    style: CaptionStyle,
    festivalId?: string
  ): Promise<{
    moment_id: string;
    clip: LivestreamClipItem;
    clips: LivestreamClipItem[];
  }> {
    return request(
      `/api/moments/${encodeURIComponent(momentId)}/livestream-clips/${encodeURIComponent(
        String(rank)
      )}/style`,
      {
        method: "POST",
        festivalId,
        body: JSON.stringify({ style }),
        timeoutMs: 45000,
      }
    );
  },

  // --- 13–16. FOR YOU FEED ---

  async getFeed(): Promise<{ posts: FeedPost[] }> {
    const resp = await request<
      { posts?: Record<string, unknown>[] } | Record<string, unknown>[]
    >("/api/feed");
    const list = Array.isArray(resp) ? resp : resp.posts ?? [];
    return { posts: list.map(normalizeFeedPost) };
  },

  async publishToFeed(payload: PublishFeedRequest): Promise<FeedPost> {
    const resp = await request<
      { post?: Record<string, unknown> } & Record<string, unknown>
    >("/api/feed", {
      method: "POST",
      festivalId: payload.festival_id,
      body: JSON.stringify(payload),
    });
    return normalizeFeedPost((resp.post ?? resp) as Record<string, unknown>);
  },

  toggleFeedLike(
    postId: string
  ): Promise<{ post_id: string; likes: number; liked_by_me?: boolean }> {
    return request(`/api/feed/${encodeURIComponent(postId)}/like`, {
      method: "POST",
    });
  },

  async addFeedComment(
    postId: string,
    payload: { author: string; festival_tag: string; text: string }
  ): Promise<{
    id: string;
    author: string;
    festival_tag: string;
    text: string;
    time: string;
  }> {
    const resp = await request<
      { comment?: Record<string, unknown> } & Record<string, unknown>
    >(`/api/feed/${encodeURIComponent(postId)}/comments`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return normalizeComment((resp.comment ?? resp) as Record<string, unknown>);
  },

  // --- 17–19. CHAT (ISOLATED + INTER-FESTIVAL) ---

  async getChatChannels(
    scope: "festival" | "inter",
    festivalId?: string
  ): Promise<ChatChannel[]> {
    const params = new URLSearchParams({ scope });
    if (scope === "festival" && festivalId) {
      params.set("festival_id", festivalId);
    }
    const resp = await request<
      { channels?: Record<string, unknown>[] } | Record<string, unknown>[]
    >(`/api/chat/channels?${params.toString()}`, {
      festivalId,
    });
    const list = Array.isArray(resp) ? resp : resp.channels ?? [];
    return list.map(normalizeChatChannel);
  },

  async getChatMessages(
    channelId: string,
    festivalId?: string
  ): Promise<ChatMessage[]> {
    const resp = await request<
      { messages?: Record<string, unknown>[] } | Record<string, unknown>[]
    >(`/api/chat/channels/${encodeURIComponent(channelId)}/messages`, {
      festivalId,
    });
    const list = Array.isArray(resp) ? resp : resp.messages ?? [];
    return list.map(normalizeChatMessage);
  },

  async sendChatMessage(
    channelId: string,
    payload: {
      author: string;
      role_or_festival: string;
      accent_color: string;
      text: string;
      attachment_label?: string;
    },
    festivalId?: string
  ): Promise<ChatMessage> {
    const resp = await request<
      { message?: Record<string, unknown> } & Record<string, unknown>
    >(`/api/chat/channels/${encodeURIComponent(channelId)}/messages`, {
      method: "POST",
      festivalId,
      body: JSON.stringify(payload),
    });
    return normalizeChatMessage((resp.message ?? resp) as Record<string, unknown>);
  },
};
