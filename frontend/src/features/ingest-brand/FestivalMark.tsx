"use client";

import React from "react";
import { BrandProfile } from "@/types/contracts";
import { resolveMediaUrl } from "@/lib/api";

interface FestivalMarkProps {
  brand: BrandProfile;
  size?: "xs" | "sm" | "md" | "lg";
  inverted?: boolean;
  className?: string;
}

export const OFFICIAL_FESTIVAL_LOGOS: Record<string, string> = {
  "beach-please": "/brands/beach-please.png",
  "beach-please-demo": "/brands/beach-please.png",
  untold: "/brands/untold.png",
  "untold-demo": "/brands/untold.png",
  tomorrowland: "/brands/tomorrowland.png",
  "tomorrowland-demo": "/brands/tomorrowland.png",
};

export function getFestivalLogoSrc(brand: {
  festival_id: string;
  logo_custom_data_url?: string;
  logo_path?: string;
}): string | null {
  if (brand.logo_custom_data_url) return brand.logo_custom_data_url;
  if (brand.logo_path) {
    if (
      brand.logo_path.startsWith("/storage/") ||
      brand.logo_path.startsWith("/brands/") ||
      brand.logo_path.startsWith("http")
    ) {
      return resolveMediaUrl(brand.logo_path);
    }
  }
  return OFFICIAL_FESTIVAL_LOGOS[brand.festival_id] ?? null;
}

export function getBrandFontClass(font: BrandProfile["font_family"]): string {
  switch (font) {
    case "Montserrat":
      return "font-brand-montserrat";
    case "Syne":
      return "font-brand-syne";
    case "Inter":
      return "font-brand-inter";
    case "Bebas Neue":
      return "font-brand-bebas";
    case "Space Grotesk":
      return "font-brand-space";
    case "Bricolage Grotesque":
    default:
      return "font-brand-bricolage";
  }
}

export function FestivalMark({
  brand,
  size = "md",
  inverted = false,
  className = "",
}: FestivalMarkProps) {
  const logoSrc = getFestivalLogoSrc(brand);

  if (logoSrc) {
    const sizeClass =
      size === "xs"
        ? "h-4 max-w-[82px]"
        : size === "sm"
        ? "h-6 max-w-[116px]"
        : size === "lg"
        ? "h-12 max-w-[190px]"
        : "h-7 max-w-[140px]";
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={logoSrc}
        alt={brand.name}
        className={`${sizeClass} w-auto object-contain drop-shadow-[0_2px_8px_rgba(0,0,0,0.45)] ${className}`}
      />
    );
  }

  const fontClass = getBrandFontClass(brand.font_family);
  const textSize =
    size === "xs"
      ? "text-[10.5px] tracking-[0.1em]"
      : size === "sm"
      ? "text-[11px] tracking-[0.12em]"
      : size === "lg"
      ? "text-[15px] tracking-[0.12em]"
      : "text-[12.5px] tracking-[0.11em]";

  return (
    <span
      className={`inline-flex items-center gap-2 uppercase font-bold select-none leading-none ${fontClass} ${textSize} ${
        inverted ? "text-white" : "text-ink"
      } ${className}`}
    >
      <span
        className="inline-block h-2 w-2 rounded-full shrink-0"
        style={{ backgroundColor: brand.primary_color }}
      />
      <span>{brand.name}</span>
    </span>
  );
}
