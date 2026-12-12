"use client";

import React, { useState } from "react";
import { X, Copy, Check } from "lucide-react";
import { BrandProfile, IngestBatch } from "@/types/contracts";

interface ContractsDrawerProps {
  open: boolean;
  onClose: () => void;
  brand: BrandProfile;
  batch: IngestBatch;
}

export function ContractsDrawer({
  open,
  onClose,
  brand,
  batch,
}: ContractsDrawerProps) {
  const [tab, setTab] = useState<"brand" | "batch">("brand");
  const [copied, setCopied] = useState(false);

  if (!open) return null;

  const cleanBrand = {
    festival_id: brand.festival_id,
    name: brand.name,
    primary_color: brand.primary_color,
    secondary_color: brand.secondary_color,
    font_family: brand.font_family,
    logo_path: brand.logo_path,
    visual_preset: brand.visual_preset,
    tone_of_voice: brand.tone_of_voice,
    mandatory_hashtags: brand.mandatory_hashtags,
    watermark_position: brand.watermark_position,
    ai_style_notes: brand.ai_style_notes,
  };

  const cleanBatch = {
    ...batch,
    assets: batch.assets.map((a) => ({
      file_id: a.file_id,
      name: a.name,
      source: a.source,
      media_type: a.media_type,
      size_bytes: a.size_bytes,
      duration_sec: a.duration_sec,
      contributor_tag: a.contributor_tag,
    })),
  };

  const content = JSON.stringify(
    tab === "brand" ? cleanBrand : cleanBatch,
    null,
    2
  );

  const handleCopy = () => {
    navigator.clipboard.writeText(content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/70 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="flex h-full w-full max-w-xl flex-col border-l border-white/[0.1] bg-[#080A0F] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-white/[0.08] px-6 py-4">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-ink-2">
              Contracte Integrare · Cap. 1 → Cap. 2, 3, 4
            </div>
            <h2 className="mt-1 font-brand-bricolage text-[16px] font-semibold text-white">
              Payload JSON Live
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1.5 text-ink-2 hover:bg-white/[0.08] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex items-center justify-between border-b border-white/[0.07] px-6 py-3">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setTab("brand")}
              className={`rounded-md px-3 py-1.5 font-mono text-[11px] transition-colors ${
                tab === "brand"
                  ? "bg-white/[0.1] text-white"
                  : "text-ink-2 hover:text-white"
              }`}
            >
              brand_profile.json
            </button>
            <button
              type="button"
              onClick={() => setTab("batch")}
              className={`rounded-md px-3 py-1.5 font-mono text-[11px] transition-colors ${
                tab === "batch"
                  ? "bg-white/[0.1] text-white"
                  : "text-ink-2 hover:text-white"
              }`}
            >
              ingest_batch.json
            </button>
          </div>
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 rounded-md border border-white/[0.1] bg-white/[0.03] px-2.5 py-1 font-mono text-[11px] text-ink-soft hover:border-white/25 hover:text-white"
          >
            {copied ? (
              <>
                <Check className="h-3.5 w-3.5" />
                Copiat
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5" />
                Copiază
              </>
            )}
          </button>
        </div>

        <div className="flex-1 overflow-auto p-6">
          <pre className="whitespace-pre-wrap break-words rounded-lg border border-white/[0.08] bg-[#050608] p-4 font-mono text-[11.5px] leading-relaxed text-ink-soft">
            {content}
          </pre>
        </div>
      </div>
    </div>
  );
}
