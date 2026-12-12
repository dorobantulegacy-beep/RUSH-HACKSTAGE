"use client";

import React, { useState, useRef } from "react";
import {
  Upload,
  Plus,
  X,
  ArrowRight,
  Sparkles,
  Loader2,
  Check,
  FileText,
  Globe,
  Camera,
  PlayCircle,
  Share2,
} from "lucide-react";
import {
  BrandExtractionResult,
  BrandProfile,
  BrandSocialsPayload,
  BrandStyleAnalysis,
  WatermarkPosition,
} from "@/types/contracts";
import { VISUAL_PRESETS } from "@/data/presets";
import { FestivalMark, getBrandFontClass } from "./FestivalMark";

interface BrandDnaStudioProps {
  brand: BrandProfile;
  onUpdateBrand: (updated: BrandProfile) => void;
  onUploadLogo: (file: File) => Promise<void>;
  onAnalyzeBrandStyle: (files: File[]) => Promise<BrandStyleAnalysis>;
  onExtractBrandbook: (file: File) => Promise<BrandExtractionResult>;
  onExtractBrandSocials: (
    payload: BrandSocialsPayload
  ) => Promise<BrandExtractionResult>;
  onGoToUpload: () => void;
}

const ACCENT_SWATCHES = [
  "#F0521A",
  "#FF5A1F",
  "#8B5CF6",
  "#F59E0B",
  "#E11D48",
  "#00E5FF",
];

const WATERMARK_OPTIONS: { id: WatermarkPosition; label: string }[] = [
  { id: "top_left", label: "Top Left" },
  { id: "top_right", label: "Top Right" },
  { id: "bottom_left", label: "Bottom Left" },
  { id: "bottom_right", label: "Bottom Right" },
];

const DEFAULT_SOCIALS_BY_FESTIVAL: Record<string, BrandSocialsPayload> = {
  "beach-please": {
    instagram: "https://instagram.com/beachplease",
    facebook: "https://facebook.com/beachpleasefestival",
    tiktok: "https://tiktok.com/@beachplease",
    youtube: "https://youtube.com/@beachpleasefestival",
    website: "https://beach-please.ro",
  },
  untold: {
    instagram: "https://instagram.com/untoldfestival",
    facebook: "https://facebook.com/UNTOLDFestival",
    tiktok: "https://tiktok.com/@untoldfestival",
    youtube: "https://youtube.com/@UNTOLDFestival",
    website: "https://untold.com",
  },
  tomorrowland: {
    instagram: "https://instagram.com/tomorrowland",
    facebook: "https://facebook.com/tomorrowland",
    tiktok: "https://tiktok.com/@tomorrowland",
    youtube: "https://youtube.com/@tomorrowland",
    website: "https://tomorrowland.com",
  },
};

function getDefaultSocials(festivalId: string): BrandSocialsPayload {
  const id = festivalId.toLowerCase();
  if (id.includes("untold")) return DEFAULT_SOCIALS_BY_FESTIVAL.untold;
  if (id.includes("tomorrowland")) return DEFAULT_SOCIALS_BY_FESTIVAL.tomorrowland;
  if (id.includes("beach-please")) return DEFAULT_SOCIALS_BY_FESTIVAL["beach-please"];
  return { instagram: "", facebook: "", tiktok: "", youtube: "", website: "" };
}

export function BrandDnaStudio({
  brand,
  onUpdateBrand,
  onUploadLogo,
  onExtractBrandbook,
  onExtractBrandSocials,
  onGoToUpload,
}: BrandDnaStudioProps) {
  const [hashtagInput, setHashtagInput] = useState("");
  const [uploadingLogo, setUploadingLogo] = useState(false);

  // Single Brandbook AI state
  const [brandbookName, setBrandbookName] = useState<string | null>(null);
  const [extractingBook, setExtractingBook] = useState(false);

  // Social Media + Website AI Auto-Extract state
  const [socials, setSocials] = useState<BrandSocialsPayload>(() =>
    getDefaultSocials(brand.festival_id)
  );
  const [extractingSocials, setExtractingSocials] = useState(false);

  // Unified AI Extraction Result Banner
  const [extractionResult, setExtractionResult] =
    useState<BrandExtractionResult | null>(null);
  const [extractError, setExtractError] = useState<string | null>(null);

  const logoInputRef = useRef<HTMLInputElement>(null);
  const brandbookInputRef = useRef<HTMLInputElement>(null);

  const [prevFestivalId, setPrevFestivalId] = useState(brand.festival_id);
  if (prevFestivalId !== brand.festival_id) {
    setPrevFestivalId(brand.festival_id);
    setSocials(getDefaultSocials(brand.festival_id));
    setExtractionResult(null);
    setExtractError(null);
    setBrandbookName(null);
  }

  const activePreset =
    VISUAL_PRESETS.find((p) => p.id === brand.visual_preset) ??
    VISUAL_PRESETS[0];

  const handleLogoFile = async (file: File | undefined) => {
    if (!file) return;
    setUploadingLogo(true);
    try {
      await onUploadLogo(file);
    } finally {
      setUploadingLogo(false);
    }
  };

  const applyExtraction = (result: BrandExtractionResult) => {
    setExtractionResult(result);
    onUpdateBrand({
      ...brand,
      primary_color: result.primary_color || brand.primary_color,
      secondary_color: result.secondary_color || brand.secondary_color,
      font_family: result.font_family || brand.font_family,
      visual_preset: result.recommended_visual_preset || brand.visual_preset,
      tone_of_voice: result.tone_of_voice || brand.tone_of_voice,
      mandatory_hashtags:
        result.mandatory_hashtags && result.mandatory_hashtags.length > 0
          ? result.mandatory_hashtags
          : brand.mandatory_hashtags,
      watermark_position: result.watermark_position || brand.watermark_position,
      ai_style_notes: result.ai_style_notes || brand.ai_style_notes,
    });
  };

  const handleBrandbookUpload = async (file: File | undefined) => {
    if (!file || extractingBook) return;
    setExtractError(null);
    setBrandbookName(file.name);
    setExtractingBook(true);
    try {
      const result = await onExtractBrandbook(file);
      applyExtraction(result);
    } catch (err) {
      setExtractError(
        err instanceof Error
          ? err.message
          : "Could not analyze the brandbook file. Try a PDF, PNG, or JPG."
      );
    } finally {
      setExtractingBook(false);
    }
  };

  const handleExtractFromSocials = async () => {
    if (extractingSocials) return;
    setExtractError(null);
    setExtractingSocials(true);
    try {
      const result = await onExtractBrandSocials(socials);
      applyExtraction(result);
    } catch (err) {
      setExtractError(
        err instanceof Error
          ? err.message
          : "Could not extract Brand DNA from socials & website."
      );
    } finally {
      setExtractingSocials(false);
    }
  };

  const addHashtag = () => {
    const clean = hashtagInput.trim().replace(/\s+/g, "");
    if (!clean) return;
    const formatted = clean.startsWith("#") ? clean : `#${clean}`;
    if (!brand.mandatory_hashtags.includes(formatted)) {
      onUpdateBrand({
        ...brand,
        mandatory_hashtags: [...brand.mandatory_hashtags, formatted],
      });
    }
    setHashtagInput("");
  };

  const watermarkClass: Record<WatermarkPosition, string> = {
    top_left: "top-5 left-5",
    top_right: "top-5 right-5",
    bottom_left: "bottom-20 left-5",
    bottom_right: "bottom-20 right-5",
  };

  const extractedPalette =
    extractionResult?.color_palette && extractionResult.color_palette.length > 0
      ? extractionResult.color_palette
      : ACCENT_SWATCHES;

  return (
    <div className="w-full pt-6 pb-24">
      {/* Header */}
      <div className="flex flex-col gap-4 pb-8 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-3xl sm:text-[40px] font-bold tracking-[-0.03em] text-ink">
            {brand.name} Brand DNA
          </h1>
          <p className="mt-1.5 max-w-xl text-[15px] text-ink-2">
            Upload a single Brandbook or let Gemini auto-extract colors, tone,
            and visual style directly from official socials and website.
          </p>
        </div>

        <button
          type="button"
          onClick={onGoToUpload}
          className="inline-flex items-center gap-2 self-start rounded-full bg-accent px-5 py-2.5 text-[13.5px] font-semibold text-on-accent hover:bg-accent-hover transition-colors"
        >
          <span>Continue to Media</span>
          <ArrowRight className="h-4 w-4" />
        </button>
      </div>

      {/* Main 2-Column Studio Grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* LEFT COLUMN: AI Extraction + Brand Controls */}
        <div className="space-y-4 lg:col-span-7">
          {/* AI EXTRACTION MODULE 1: Single Brandbook Upload */}
          <section className="rounded-[20px] border border-ink/[0.09] bg-surface p-5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.08em] text-accent-soft">
                  <FileText className="h-3.5 w-3.5" />
                  <span>Option 1 · Single Brandbook</span>
                </div>
                <h2 className="mt-1 text-[17px] font-semibold text-ink">
                  Upload Official Brandbook
                </h2>
                <p className="mt-1 text-[13px] text-ink-2">
                  Drop 1 PDF or visual guide sheet — AI reads color palettes,
                  typography, tone of voice, watermark placement, and hashtags
                  automatically.
                </p>
              </div>
            </div>

            <input
              ref={brandbookInputRef}
              type="file"
              accept=".pdf,image/png,image/jpeg,image/webp"
              className="hidden"
              onChange={(e) => {
                handleBrandbookUpload(e.target.files?.[0]);
                e.target.value = "";
              }}
            />

            <button
              type="button"
              disabled={extractingBook}
              onClick={() => brandbookInputRef.current?.click()}
              className="mt-4 flex w-full items-center justify-between gap-4 rounded-2xl border border-dashed border-ink/[0.18] bg-well px-5 py-4 text-left transition-colors hover:border-accent hover:bg-surface disabled:opacity-60"
            >
              <div className="flex items-center gap-3.5 min-w-0">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent/15 text-accent">
                  {extractingBook ? (
                    <Loader2 className="h-5 w-5 animate-spin" />
                  ) : (
                    <Upload className="h-5 w-5" />
                  )}
                </div>
                <div className="min-w-0">
                  <div className="truncate text-[13.5px] font-semibold text-ink">
                    {extractingBook
                      ? `Gemini is parsing ${brandbookName}...`
                      : brandbookName
                      ? `Loaded: ${brandbookName} (click to replace)`
                      : "Upload Brandbook (PDF, PNG, JPG)"}
                  </div>
                  <div className="text-[12px] text-ink-2">
                    Single file · up to 20 MB · extracts full palette & rules
                  </div>
                </div>
              </div>
              <span className="shrink-0 rounded-full bg-accent px-3.5 py-1.5 text-[12px] font-semibold text-on-accent">
                {extractingBook ? "Parsing..." : "Select file"}
              </span>
            </button>
          </section>

          {/* AI EXTRACTION MODULE 2: Auto-Extract from Social Media & Website */}
          <section className="rounded-[20px] border border-ink/[0.09] bg-surface p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.08em] text-accent-soft">
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Option 2 · Zero-File Auto-Discovery</span>
                </div>
                <h2 className="mt-1 text-[17px] font-semibold text-ink">
                  Auto-Extract from Socials & Website
                </h2>
                <p className="mt-1 text-[13px] text-ink-2">
                  Paste the festival&apos;s Instagram, Facebook, TikTok, YouTube,
                  and official website — AI extracts colors, tone, and visual
                  DNA automatically.
                </p>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1 flex items-center gap-1.5 text-[11.5px] font-medium text-ink-2">
                  <Camera className="h-3 w-3 text-accent" />
                  Instagram
                </span>
                <input
                  type="text"
                  value={socials.instagram}
                  onChange={(e) =>
                    setSocials((s) => ({ ...s, instagram: e.target.value }))
                  }
                  placeholder="https://instagram.com/..."
                  className="w-full rounded-xl border border-ink/[0.1] bg-well px-3 py-2 text-[13px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </label>

              <label className="block">
                <span className="mb-1 flex items-center gap-1.5 text-[11.5px] font-medium text-ink-2">
                  <Share2 className="h-3 w-3 text-accent" />
                  Facebook
                </span>
                <input
                  type="text"
                  value={socials.facebook}
                  onChange={(e) =>
                    setSocials((s) => ({ ...s, facebook: e.target.value }))
                  }
                  placeholder="https://facebook.com/..."
                  className="w-full rounded-xl border border-ink/[0.1] bg-well px-3 py-2 text-[13px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </label>

              <label className="block">
                <span className="mb-1 flex items-center gap-1.5 text-[11.5px] font-medium text-ink-2">
                  <Sparkles className="h-3 w-3 text-accent" />
                  TikTok
                </span>
                <input
                  type="text"
                  value={socials.tiktok}
                  onChange={(e) =>
                    setSocials((s) => ({ ...s, tiktok: e.target.value }))
                  }
                  placeholder="https://tiktok.com/@..."
                  className="w-full rounded-xl border border-ink/[0.1] bg-well px-3 py-2 text-[13px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </label>

              <label className="block">
                <span className="mb-1 flex items-center gap-1.5 text-[11.5px] font-medium text-ink-2">
                  <PlayCircle className="h-3 w-3 text-accent" />
                  YouTube
                </span>
                <input
                  type="text"
                  value={socials.youtube}
                  onChange={(e) =>
                    setSocials((s) => ({ ...s, youtube: e.target.value }))
                  }
                  placeholder="https://youtube.com/@..."
                  className="w-full rounded-xl border border-ink/[0.1] bg-well px-3 py-2 text-[13px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </label>

              <label className="block sm:col-span-2">
                <span className="mb-1 flex items-center gap-1.5 text-[11.5px] font-medium text-ink-2">
                  <Globe className="h-3 w-3 text-accent" />
                  Official Website
                </span>
                <input
                  type="text"
                  value={socials.website}
                  onChange={(e) =>
                    setSocials((s) => ({ ...s, website: e.target.value }))
                  }
                  placeholder="https://beach-please.ro"
                  className="w-full rounded-xl border border-ink/[0.1] bg-well px-3 py-2 text-[13px] text-ink placeholder-ink-2 focus:border-accent focus:outline-none"
                />
              </label>
            </div>

            <button
              type="button"
              disabled={extractingSocials}
              onClick={handleExtractFromSocials}
              className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-full bg-accent py-3 text-[13.5px] font-semibold text-on-accent hover:bg-accent-hover transition-colors disabled:opacity-55"
            >
              {extractingSocials ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Analyzing website & social channels with Gemini...</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  <span>Auto-Extract Style with AI</span>
                </>
              )}
            </button>
          </section>

          {/* Error or Live AI Extraction Summary Card */}
          {extractError && (
            <div className="rounded-2xl border border-rose-500/35 bg-rose-950/40 px-4 py-3 text-[13px] text-rose-200">
              {extractError}
            </div>
          )}

          {extractionResult && (
            <div className="rounded-[22px] border border-ink/[0.08] bg-surface p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-accent-soft">
                  <Check className="h-3.5 w-3.5" />
                  Brand DNA Extracted & Applied
                </span>
                <span className="text-[11px] text-ink-2">
                  {extractionResult.detected_sources.slice(0, 3).join(" · ")}
                </span>
              </div>
              <p className="text-[13px] leading-relaxed text-ink-soft">
                {extractionResult.ai_style_notes}
              </p>
              {extractionResult.tone_rules?.length > 0 && (
                <ul className="space-y-1 text-[12px] text-ink-2">
                  {extractionResult.tone_rules.map((rule, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="mt-1.5 h-1.5 w-1.5 rounded-full bg-accent shrink-0" />
                      <span>{rule}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {/* Color Palette + Typography + Logo */}
          <section className="rounded-[20px] border border-ink/[0.09] bg-surface p-5 space-y-4">
            <h2 className="text-[15.5px] font-semibold text-ink">
              Palette, Logo & Typography
            </h2>

            {/* Extracted or Preset Color Palette */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <span className="text-[12px] font-medium text-ink-2">
                  Brand color palette (click to set primary)
                </span>
                <span className="font-mono text-[11.5px] text-ink">
                  {brand.primary_color}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                {extractedPalette.map((hex) => {
                  const active =
                    brand.primary_color.toUpperCase() === hex.toUpperCase();
                  return (
                    <button
                      key={hex}
                      type="button"
                      onClick={() =>
                        onUpdateBrand({ ...brand, primary_color: hex })
                      }
                      className={`flex h-9 items-center gap-2 rounded-full border px-3 text-[11.5px] font-mono transition-all ${
                        active
                          ? "border-accent bg-well text-ink"
                          : "border-ink/[0.08] bg-well text-ink-2 hover:text-ink"
                      }`}
                    >
                      <span
                        className="h-4 w-4 rounded-full border border-white/20"
                        style={{ backgroundColor: hex }}
                      />
                      <span>{hex}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Logo Upload + Watermark Corner */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <span className="block text-[12px] font-medium text-ink-2">
                  Official Watermark Logo
                </span>
                <input
                  ref={logoInputRef}
                  type="file"
                  accept="image/png,image/svg+xml,image/jpeg,image/webp"
                  className="hidden"
                  onChange={(e) => handleLogoFile(e.target.files?.[0])}
                />
                <button
                  type="button"
                  onClick={() => logoInputRef.current?.click()}
                  className="mt-2 flex w-full items-center justify-between rounded-xl border border-ink/[0.1] bg-well px-3.5 py-2.5 text-[12.5px] text-ink hover:border-ink/[0.22]"
                >
                  <span className="truncate">
                    {uploadingLogo ? "Uploading logo..." : "Replace logo PNG/SVG"}
                  </span>
                  <Upload className="h-3.5 w-3.5 text-accent shrink-0" />
                </button>
              </div>

              <div>
                <span className="block text-[12px] font-medium text-ink-2">
                  Watermark Corner
                </span>
                <div className="mt-2 grid grid-cols-2 gap-1.5">
                  {WATERMARK_OPTIONS.map((pos) => (
                    <button
                      key={pos.id}
                      type="button"
                      onClick={() =>
                        onUpdateBrand({ ...brand, watermark_position: pos.id })
                      }
                      className={`rounded-xl px-2.5 py-2 text-[11.5px] font-medium transition-colors ${
                        brand.watermark_position === pos.id
                          ? "bg-ink text-canvas"
                          : "bg-well text-ink-2 hover:text-ink"
                      }`}
                    >
                      {pos.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Visual Grading Preset */}
            <div>
              <span className="block text-[12px] font-medium text-ink-2">
                Color Grading Preset (LUT)
              </span>
              <div className="mt-2 grid grid-cols-2 gap-2">
                {VISUAL_PRESETS.map((preset) => {
                  const active = brand.visual_preset === preset.id;
                  return (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() =>
                        onUpdateBrand({ ...brand, visual_preset: preset.id })
                      }
                      className={`rounded-2xl border p-3 text-left transition-all ${
                        active
                          ? "border-accent bg-accent/10"
                          : "border-ink/[0.08] bg-well hover:border-ink/[0.18]"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-[13px] font-semibold text-ink">
                          {preset.label}
                        </span>
                        <span className="font-mono text-[10px] text-ink-2">
                          {preset.code}
                        </span>
                      </div>
                      <p className="mt-1 text-[11.5px] leading-snug text-ink-2">
                        {preset.description}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Tone of Voice & Mandatory Hashtags */}
            <div>
              <label
                htmlFor="brand-tone"
                className="block text-[12px] font-medium text-ink-2"
              >
                Editorial Tone of Voice
              </label>
              <textarea
                id="brand-tone"
                rows={2}
                value={brand.tone_of_voice}
                onChange={(e) =>
                  onUpdateBrand({ ...brand, tone_of_voice: e.target.value })
                }
                className="mt-1.5 w-full rounded-2xl border border-ink/[0.1] bg-well px-3.5 py-2.5 text-[13px] text-ink focus:border-accent focus:outline-none"
              />
            </div>

            <div>
              <span className="block text-[12px] font-medium text-ink-2">
                Mandatory Hashtags
              </span>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {brand.mandatory_hashtags.map((tag) => (
                  <span
                    key={tag}
                    className="inline-flex items-center gap-1.5 rounded-full border border-ink/[0.1] bg-well px-3 py-1 text-[12px] text-ink"
                  >
                    <span>{tag}</span>
                    <button
                      type="button"
                      onClick={() =>
                        onUpdateBrand({
                          ...brand,
                          mandatory_hashtags: brand.mandatory_hashtags.filter(
                            (t) => t !== tag
                          ),
                        })
                      }
                      className="text-ink-2 hover:text-rose-400"
                      aria-label={`Remove ${tag}`}
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}

                <div className="inline-flex items-center gap-1 rounded-full border border-ink/[0.1] bg-well pl-3 pr-1 py-0.5">
                  <input
                    type="text"
                    value={hashtagInput}
                    onChange={(e) => setHashtagInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        addHashtag();
                      }
                    }}
                    placeholder="#AddTag"
                    className="w-24 bg-transparent text-[12px] text-ink placeholder-ink-2 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={addHashtag}
                    className="flex h-6 w-6 items-center justify-center rounded-full bg-accent text-on-accent"
                    aria-label="Add hashtag"
                  >
                    <Plus className="h-3 w-3" />
                  </button>
                </div>
              </div>
            </div>
          </section>
        </div>

        {/* RIGHT COLUMN: Live 4:5 On-Brand Preview */}
        <div className="lg:col-span-5">
          <div className="sticky top-24 space-y-4">
            <div className="flex items-center justify-between text-[12px] text-ink-2">
              <span className="font-medium text-ink">
                Live 4:5 Post Preview
              </span>
              <span>{activePreset.label}</span>
            </div>

            <div className="relative mx-auto aspect-[4/5] w-full max-w-[380px] overflow-hidden rounded-[22px] border border-ink/[0.1] bg-well">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src="/demo/stage-hero.jpg"
                alt="Live brand preview"
                className="h-full w-full object-cover transition-all duration-300"
                style={{ filter: activePreset.cssFilter }}
              />
              <div
                className="pointer-events-none absolute inset-0"
                style={{ background: activePreset.overlayGradient }}
              />

              {/* Live Watermark Position */}
              <div
                className={`absolute z-10 rounded-full bg-black/50 px-3 py-1.5 backdrop-blur-md ${
                  watermarkClass[brand.watermark_position]
                }`}
              >
                <FestivalMark brand={brand} size="sm" inverted />
              </div>

              {/* Cover Headline Preview */}
              <div className="absolute inset-x-6 bottom-6 z-10">
                <div className="inline-flex items-center gap-1.5 rounded-full bg-black/55 px-2.5 py-1 text-[10.5px] font-medium uppercase tracking-[0.08em] text-white/90 backdrop-blur-md">
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: brand.primary_color }}
                  />
                  <span>MAIN STAGE · LIVE</span>
                </div>
                <div
                  className={`mt-2 text-2xl font-bold uppercase tracking-[-0.02em] text-white ${getBrandFontClass(
                    brand.font_family
                  )}`}
                >
                  MAINSTAGE ON FIRE
                </div>
              </div>
            </div>

            {brand.ai_style_notes && (
              <div className="rounded-2xl border border-ink/[0.08] bg-surface p-4">
                <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-accent-soft">
                  Active AI Style Guide
                </div>
                <p className="mt-1.5 text-[12.5px] leading-relaxed text-ink-soft">
                  {brand.ai_style_notes}
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
