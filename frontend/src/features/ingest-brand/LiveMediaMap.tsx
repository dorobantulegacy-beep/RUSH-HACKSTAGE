"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Camera,
  Video,
  Plus,
  Minus,
  Crosshair,
  MapPin,
  Clock,
  Radio,
  Shield,
  Move,
  Maximize2,
  Minimize2,
} from "lucide-react";
import { BrandProfile, IngestAsset } from "@/types/contracts";
import { resolveMediaUrl } from "@/lib/api";
import { getFestivalLogoSrc } from "@/features/ingest-brand/FestivalMark";
import {
  findNearestZoneByPercent,
  resolveFestivalMapConfig,
  VenueZoneConfig,
} from "@/data/festival-map";

interface LiveMediaMapProps {
  brand: BrandProfile;
  assets: IngestAsset[];
  selectedAssetId: string | null;
  onSelectAsset: (fileId: string) => void;
  activeZoneFilter?: string;
  onZoneFilterChange?: (zoneId: string) => void;
  onAssignLocation?: (
    fileId: string,
    lat: number,
    lng: number,
    zoneId?: string,
    locationLabel?: string
  ) => void;
}

const MIN_ZOOM = 1;
const MAX_ZOOM = 3.5;

function clamp(val: number, min: number, max: number) {
  return Math.max(min, Math.min(max, val));
}

function resolveAssetZone(
  asset: IngestAsset,
  slotIndexInZone: number,
  zones: VenueZoneConfig[]
): {
  mapped: boolean;
  x: number;
  y: number;
  zoneId: string;
  zoneLabel: string;
} {
  if (asset.zone_id === "off-site") {
    return {
      mapped: false,
      x: 0,
      y: 0,
      zoneId: "off-site",
      zoneLabel: asset.location_label || "Off-site",
    };
  }
  if (asset.zone_id === "unlocated") {
    return {
      mapped: false,
      x: 0,
      y: 0,
      zoneId: "unlocated",
      zoneLabel: "Unlocated",
    };
  }

  let matched = asset.zone_id
    ? zones.find((z) => z.id === asset.zone_id)
    : undefined;

  if (!matched && asset.location_label) {
    const label = asset.location_label.toLowerCase();
    matched = zones.find(
      (z) =>
        z.label.toLowerCase() === label ||
        z.keywords.some((kw) => label.includes(kw))
    );
  }

  if (!matched) {
    return {
      mapped: false,
      x: 0,
      y: 0,
      zoneId: "unlocated",
      zoneLabel: asset.location_label || "Unlocated",
    };
  }

  // Spread individual pins cleanly in rings around the zone center when zoomed in
  const ring = Math.floor(slotIndexInZone / 6);
  const angle = ((slotIndexInZone % 6) / 6) * Math.PI * 2 + ring * 0.45;
  const radiusX = slotIndexInZone === 0 ? 0 : 2.8 + ring * 2.1;
  const radiusY = slotIndexInZone === 0 ? 4.2 : 3.4 + ring * 2.4;

  return {
    mapped: true,
    x: clamp(matched.x + Math.cos(angle) * radiusX, 5, 95),
    y: clamp(matched.y + Math.sin(angle) * radiusY, 8, 92),
    zoneId: matched.id,
    zoneLabel: matched.label,
  };
}

function formatLocationSourceBadge(asset: IngestAsset): string | null {
  if (asset.location_source === "exif_gps") {
    if (typeof asset.location_confidence === "number" && asset.location_confidence > 0) {
      return `EXIF GPS · ${Math.round(asset.location_confidence * 100)}%`;
    }
    return "EXIF GPS";
  }
  if (asset.location_source === "device_gps") return "Phone GPS";
  if (asset.location_source === "manual") return "Manual Pin";
  return null;
}

function formatCaptureTime(iso?: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function LiveMediaMap({
  brand,
  assets,
  selectedAssetId,
  onSelectAsset,
  activeZoneFilter: controlledZoneFilter,
  onZoneFilterChange,
  onAssignLocation,
}: LiveMediaMapProps) {
  const mapConfig = useMemo(
    () =>
      resolveFestivalMapConfig(
        brand.festival_id,
        brand.name,
        brand.location
      ),
    [brand.festival_id, brand.name, brand.location]
  );

  const viewportRef = useRef<HTMLDivElement>(null);
  const mapStageRef = useRef<HTMLDivElement>(null);

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const [animateTransform, setAnimateTransform] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const [internalZoneFilter, setInternalZoneFilter] = useState<string>("all");
  const activeZoneFilter = controlledZoneFilter ?? internalZoneFilter;
  const setActiveZoneFilter = useCallback(
    (next: string) => {
      setInternalZoneFilter(next);
      onZoneFilterChange?.(next);
    },
    [onZoneFilterChange]
  );
  const [placingPin, setPlacingPin] = useState(false);
  const [customCoords, setCustomCoords] = useState<
    Record<string, { x: number; y: number; zoneId?: string; zoneLabel?: string }>
  >({});

  // Keep live refs for synchronous wheel & pinch-zoom math
  const zoomRef = useRef(zoom);
  const panRef = useRef(pan);
  useEffect(() => {
    zoomRef.current = zoom;
  }, [zoom]);
  useEffect(() => {
    panRef.current = pan;
  }, [pan]);

  const [prevFestivalId, setPrevFestivalId] = useState(brand.festival_id);
  if (prevFestivalId !== brand.festival_id) {
    setPrevFestivalId(brand.festival_id);
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setActiveZoneFilter("all");
    setPlacingPin(false);
  }

  // Escape key exits map fullscreen mode + lock body scroll while fullscreen
  useEffect(() => {
    if (!isFullscreen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setIsFullscreen(false);
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [isFullscreen]);

  // Clamp pan so the user can pan smoothly across the full cover-filled map without losing it off-screen
  const clampPan = useCallback((x: number, y: number, scale: number) => {
    const vp = viewportRef.current;
    const stage = mapStageRef.current;
    if (!vp) return { x, y };
    const stageW = (stage?.offsetWidth ?? vp.clientWidth) * scale;
    const stageH = (stage?.offsetHeight ?? vp.clientHeight) * scale;
    const maxX = Math.max(0, (stageW - vp.clientWidth) / 2) + 80;
    const maxY = Math.max(0, (stageH - vp.clientHeight) / 2) + 80;
    return {
      x: clamp(x, -maxX, maxX),
      y: clamp(y, -maxY, maxY),
    };
  }, []);

  // Focal-point zoom around a viewport client coordinate (mouse cursor or pinch midpoint)
  const zoomAroundPoint = useCallback(
    (nextZoomRaw: number, clientX: number, clientY: number, smooth = false) => {
      const vp = viewportRef.current;
      const prevZoom = zoomRef.current;
      const nextZoom = clamp(Number(nextZoomRaw.toFixed(3)), MIN_ZOOM, MAX_ZOOM);
      if (!vp || Math.abs(nextZoom - prevZoom) < 0.001) return;

      const rect = vp.getBoundingClientRect();
      const cx = clientX - (rect.left + rect.width / 2);
      const cy = clientY - (rect.top + rect.height / 2);
      const ratio = nextZoom / prevZoom;

      const nextX = cx - (cx - panRef.current.x) * ratio;
      const nextY = cy - (cy - panRef.current.y) * ratio;

      setAnimateTransform(smooth);
      setZoom(nextZoom);
      setPan(nextZoom <= 1.01 ? { x: 0, y: 0 } : clampPan(nextX, nextY, nextZoom));
    },
    [clampPan]
  );

  const resetCamera = useCallback(() => {
    setAnimateTransform(true);
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, []);

  // Smoothly pan & zoom directly onto a selected stage/zone
  const focusZone = useCallback(
    (zone: VenueZoneConfig) => {
      const stage = mapStageRef.current;
      if (!stage) return;
      const targetZoom = 1.95;
      // Offset in pixels from center of unscaled mapStage
      const baseW = stage.offsetWidth;
      const baseH = stage.offsetHeight;
      const dx = ((50 - zone.x) / 100) * baseW * targetZoom;
      const dy = ((50 - zone.y) / 100) * baseH * targetZoom;
      setAnimateTransform(true);
      setZoom(targetZoom);
      setPan(clampPan(dx, dy, targetZoom));
    },
    [clampPan]
  );

  // Non-passive wheel listener for smooth mouse-wheel & Mac trackpad pinch-to-zoom
  useEffect(() => {
    const vp = viewportRef.current;
    if (!vp) return;
    const handleWheel = (e: WheelEvent) => {
      e.preventDefault();
      // Trackpad pinch emits ctrlKey=true with smaller deltaY; standard mouse wheel has larger deltaY
      const sensitivity = e.ctrlKey ? 0.012 : 0.0022;
      const factor = Math.exp(-e.deltaY * sensitivity);
      zoomAroundPoint(zoomRef.current * factor, e.clientX, e.clientY, false);
    };
    vp.addEventListener("wheel", handleWheel, { passive: false });
    return () => vp.removeEventListener("wheel", handleWheel);
  }, [zoomAroundPoint]);

  // Unified Pointer + Touch gestures (mouse drag, 1-finger touch drag, 2-finger pinch-to-zoom)
  const pointersRef = useRef<Map<number, { x: number; y: number }>>(new Map());
  const dragStartRef = useRef<{
    startX: number;
    startY: number;
    panX: number;
    panY: number;
    moved: boolean;
  } | null>(null);
  const pinchStartRef = useRef<{
    dist: number;
    zoom: number;
    midX: number;
    midY: number;
    panX: number;
    panY: number;
  } | null>(null);
  const suppressClickRef = useRef(false);

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    // Allow clicking interactive pin/landmark buttons unless user drags
    if (e.pointerType === "mouse" && e.button !== 0) return;
    const vp = viewportRef.current;
    if (!vp) return;

    pointersRef.current.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (pointersRef.current.size === 1) {
      pinchStartRef.current = null;
      dragStartRef.current = {
        startX: e.clientX,
        startY: e.clientY,
        panX: panRef.current.x,
        panY: panRef.current.y,
        moved: false,
      };
    } else if (pointersRef.current.size === 2) {
      // Begin 2-finger touch pinch-to-zoom
      const pts = Array.from(pointersRef.current.values());
      const dist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
      const midX = (pts[0].x + pts[1].x) / 2;
      const midY = (pts[0].y + pts[1].y) / 2;
      dragStartRef.current = null;
      setIsDragging(true);
      setAnimateTransform(false);
      pinchStartRef.current = {
        dist: Math.max(dist, 1),
        zoom: zoomRef.current,
        midX,
        midY,
        panX: panRef.current.x,
        panY: panRef.current.y,
      };
      try {
        vp.setPointerCapture(e.pointerId);
      } catch {
        // Ignore if already captured
      }
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!pointersRef.current.has(e.pointerId)) return;
    pointersRef.current.set(e.pointerId, { x: e.clientX, y: e.clientY });

    // 2-finger pinch zoom + two-finger pan on touchscreens
    if (pointersRef.current.size === 2 && pinchStartRef.current) {
      const vp = viewportRef.current;
      if (!vp) return;
      const pts = Array.from(pointersRef.current.values());
      const dist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
      const midX = (pts[0].x + pts[1].x) / 2;
      const midY = (pts[0].y + pts[1].y) / 2;

      const init = pinchStartRef.current;
      const nextZoom = clamp(
        Number((init.zoom * (dist / init.dist)).toFixed(3)),
        MIN_ZOOM,
        MAX_ZOOM
      );
      const rect = vp.getBoundingClientRect();
      const cx = init.midX - (rect.left + rect.width / 2);
      const cy = init.midY - (rect.top + rect.height / 2);
      const ratio = nextZoom / init.zoom;

      const panX = cx - (cx - init.panX) * ratio + (midX - init.midX);
      const panY = cy - (cy - init.panY) * ratio + (midY - init.midY);

      suppressClickRef.current = true;
      setAnimateTransform(false);
      setZoom(nextZoom);
      setPan(clampPan(panX, panY, nextZoom));
      return;
    }

    // 1-finger touch drag or mouse drag
    if (pointersRef.current.size === 1 && dragStartRef.current && !placingPin) {
      const dx = e.clientX - dragStartRef.current.startX;
      const dy = e.clientY - dragStartRef.current.startY;
      if (!dragStartRef.current.moved && Math.hypot(dx, dy) > 5) {
        dragStartRef.current.moved = true;
        suppressClickRef.current = true;
        setIsDragging(true);
        setAnimateTransform(false);
        try {
          viewportRef.current?.setPointerCapture(e.pointerId);
        } catch {
          // Ignore capture failures on child buttons
        }
      }
      if (dragStartRef.current.moved) {
        const nextPan = clampPan(
          dragStartRef.current.panX + dx,
          dragStartRef.current.panY + dy,
          zoomRef.current
        );
        setPan(nextPan);
      }
    }
  };

  const handlePointerUpOrCancel = (e: React.PointerEvent<HTMLDivElement>) => {
    pointersRef.current.delete(e.pointerId);
    try {
      if (viewportRef.current?.hasPointerCapture(e.pointerId)) {
        viewportRef.current.releasePointerCapture(e.pointerId);
      }
    } catch {
      // Ignore
    }

    if (pointersRef.current.size < 2) {
      pinchStartRef.current = null;
    }
    if (pointersRef.current.size === 1) {
      // Seamlessly continue 1-finger pan after lifting second finger from pinch
      const remaining = Array.from(pointersRef.current.values())[0];
      dragStartRef.current = {
        startX: remaining.x,
        startY: remaining.y,
        panX: panRef.current.x,
        panY: panRef.current.y,
        moved: true,
      };
    } else {
      dragStartRef.current = null;
      setIsDragging(false);
      // Clear click suppression right after the synthetic click tick
      setTimeout(() => {
        suppressClickRef.current = false;
      }, 40);
    }
  };

  const handleDoubleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (placingPin) return;
    if (zoomRef.current >= 2.4) {
      resetCamera();
    } else {
      zoomAroundPoint(zoomRef.current + 0.85, e.clientX, e.clientY, true);
    }
  };

  const filterZones = useMemo(
    () => mapConfig.zones.filter((z) => z.showInFilters !== false),
    [mapConfig.zones]
  );

  const pinnedAssets = useMemo(() => {
    const perZoneIndex: Record<string, number> = {};
    return assets.map((asset) => {
      const override = customCoords[asset.file_id];
      const provisionalZone = asset.zone_id || "unknown";
      const slotIdx = perZoneIndex[provisionalZone] ?? 0;
      const resolved = resolveAssetZone(asset, slotIdx, mapConfig.zones);
      perZoneIndex[resolved.zoneId] = (perZoneIndex[resolved.zoneId] ?? 0) + 1;

      if (override) {
        return {
          asset,
          mapped: true,
          x: override.x,
          y: override.y,
          zoneId: override.zoneId ?? resolved.zoneId,
          zoneLabel: override.zoneLabel ?? resolved.zoneLabel,
        };
      }

      return {
        asset,
        mapped: resolved.mapped,
        x: resolved.x,
        y: resolved.y,
        zoneId: resolved.zoneId,
        zoneLabel: resolved.zoneLabel,
      };
    });
  }, [assets, mapConfig.zones, customCoords]);

  const mappedPins = useMemo(
    () => pinnedAssets.filter((p) => p.mapped),
    [pinnedAssets]
  );

  const visiblePins = useMemo(() => {
    if (activeZoneFilter === "all") return mappedPins;
    if (activeZoneFilter === "unlocated" || activeZoneFilter === "off-site") {
      return [];
    }
    return mappedPins.filter((p) => p.zoneId === activeZoneFilter);
  }, [mappedPins, activeZoneFilter]);

  const shouldClusterZones = zoom < 1.75 && activeZoneFilter === "all";

  const { zoneClusters, individualPins } = useMemo(() => {
    if (!shouldClusterZones) {
      return {
        zoneClusters: [] as {
          zone: VenueZoneConfig;
          items: typeof visiblePins;
        }[],
        individualPins: visiblePins,
      };
    }

    const grouped: Record<string, typeof visiblePins> = {};
    visiblePins.forEach((pin) => {
      if (!grouped[pin.zoneId]) grouped[pin.zoneId] = [];
      grouped[pin.zoneId].push(pin);
    });

    const clusters: { zone: VenueZoneConfig; items: typeof visiblePins }[] = [];
    const singles: typeof visiblePins = [];

    Object.entries(grouped).forEach(([zoneId, items]) => {
      const zone = mapConfig.zones.find((z) => z.id === zoneId);
      if (zone && items.length >= 2) {
        clusters.push({ zone, items });
      } else {
        singles.push(...items);
      }
    });

    return { zoneClusters: clusters, individualPins: singles };
  }, [shouldClusterZones, visiblePins, mapConfig.zones]);

  const activePin =
    pinnedAssets.find((p) => p.asset.file_id === selectedAssetId) ??
    visiblePins[0] ??
    pinnedAssets[0] ??
    null;

  const zoneCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    pinnedAssets.forEach((p) => {
      counts[p.zoneId] = (counts[p.zoneId] || 0) + 1;
    });
    return counts;
  }, [pinnedAssets]);

  const unlocatedCount = zoneCounts["unlocated"] || 0;
  const offSiteCount = zoneCounts["off-site"] || 0;

  const handleStageClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (suppressClickRef.current) return;
    if (!placingPin || assets.length === 0) return;
    const stage = mapStageRef.current;
    if (!stage) return;

    // getBoundingClientRect() already includes pan & zoom transforms — percentages stay 100% exact!
    const rect = stage.getBoundingClientRect();
    const xPct = clamp(((e.clientX - rect.left) / rect.width) * 100, 4, 96);
    const yPct = clamp(((e.clientY - rect.top) / rect.height) * 100, 6, 94);

    const targetAsset =
      assets.find((a) => a.file_id === selectedAssetId) ??
      pinnedAssets.find((p) => !p.mapped)?.asset ??
      assets[0];
    if (!targetAsset) return;

    const nearestZone = findNearestZoneByPercent(mapConfig.zones, xPct, yPct);

    setCustomCoords((prev) => ({
      ...prev,
      [targetAsset.file_id]: {
        x: xPct,
        y: yPct,
        zoneId: nearestZone?.id,
        zoneLabel: nearestZone?.label,
      },
    }));

    const baseLat = nearestZone?.lat ?? mapConfig.gpsCenter.lat;
    const baseLng = nearestZone?.lng ?? mapConfig.gpsCenter.lng;
    const dxPct = nearestZone ? xPct - nearestZone.x : xPct - 50;
    const dyPct = nearestZone ? nearestZone.y - yPct : 50 - yPct;
    const lat = Number((baseLat + dyPct * 0.00004).toFixed(5));
    const lng = Number((baseLng + dxPct * 0.00005).toFixed(5));

    onAssignLocation?.(
      targetAsset.file_id,
      lat,
      lng,
      nearestZone?.id,
      nearestZone?.label
    );
    setPlacingPin(false);
  };

  const handleSelectZoneFilter = (zone: VenueZoneConfig | null) => {
    if (!zone || activeZoneFilter === zone.id) {
      setActiveZoneFilter("all");
      resetCamera();
    } else {
      setActiveZoneFilter(zone.id);
      focusZone(zone);
    }
  };

  // Keep badges & pins crisp at high zoom without blowing up
  const markerCounterScale = Number((1 / Math.pow(zoom, 0.55)).toFixed(3));
  const brandLogo = getFestivalLogoSrc(brand);

  return (
    <div
      className={
        isFullscreen
          ? "fixed inset-0 z-50 flex h-screen w-screen flex-col overflow-hidden bg-well"
          : "mb-6 overflow-hidden rounded-[22px] border border-ink/[0.1] bg-surface/95 shadow-[0_24px_64px_rgba(0,0,0,0.45)]"
      }
    >
      {/* SMM Operations Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ink/[0.08] px-5 py-3.5">
        <div className="flex items-center gap-3 min-w-0">
          {brandLogo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={brandLogo}
              alt={brand.name}
              className={`${
                brand.festival_id.includes("untold") ? "h-3.5" : "h-6"
              } w-auto object-contain shrink-0`}
            />
          ) : null}
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="truncate text-[14px] font-semibold text-ink">
                {mapConfig.title}
              </span>
              <span className="inline-flex items-center gap-1 shrink-0 whitespace-nowrap rounded-full bg-accent/18 px-2 py-0.5 text-[10.5px] font-semibold text-accent-soft">
                <Shield className="h-2.5 w-2.5" />
                OPS VIEW
              </span>
            </div>
            <p className="truncate text-[11.5px] text-ink-2">
              {mapConfig.subtitle}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {assets.length > 0 && (
            <button
              type="button"
              onClick={() => setPlacingPin((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[11.5px] font-medium transition-colors ${
                placingPin
                  ? "bg-ink text-canvas"
                  : "border border-ink/[0.1] bg-well text-ink-soft hover:text-ink"
              }`}
            >
              <MapPin className="h-3 w-3" />
              {placingPin ? "Click map to place pin" : "Relocate pin"}
            </button>
          )}

          <div className="inline-flex items-center gap-0.5 rounded-full border border-ink/[0.1] bg-well p-0.5">
            <button
              type="button"
              onClick={() => {
                const vp = viewportRef.current;
                if (!vp) return;
                const r = vp.getBoundingClientRect();
                zoomAroundPoint(
                  zoomRef.current + 0.35,
                  r.left + r.width / 2,
                  r.top + r.height / 2,
                  true
                );
              }}
              className="rounded-full p-1.5 text-ink-2 hover:text-ink"
              aria-label="Zoom in"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
            <span className="min-w-[38px] text-center font-mono text-[10.5px] tabular-nums text-ink-soft">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => {
                const vp = viewportRef.current;
                if (!vp) return;
                const r = vp.getBoundingClientRect();
                zoomAroundPoint(
                  zoomRef.current - 0.35,
                  r.left + r.width / 2,
                  r.top + r.height / 2,
                  true
                );
              }}
              className="rounded-full p-1.5 text-ink-2 hover:text-ink"
              aria-label="Zoom out"
            >
              <Minus className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => {
                setActiveZoneFilter("all");
                resetCamera();
              }}
              className="rounded-full p-1.5 text-ink-2 hover:text-ink"
              aria-label="Reset venue view"
              title="Reset zoom & pan"
            >
              <Crosshair className="h-3.5 w-3.5" />
            </button>
          </div>

          <button
            type="button"
            onClick={() => {
              setIsFullscreen((v) => !v);
              setAnimateTransform(true);
              setPan({ x: 0, y: 0 });
            }}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[11.5px] font-medium transition-colors ${
              isFullscreen
                ? "border-ink bg-ink text-canvas"
                : "border-ink/[0.12] bg-well text-ink hover:border-ink/[0.22]"
            }`}
            aria-label={isFullscreen ? "Exit fullscreen" : "Fullscreen map"}
            title={isFullscreen ? "Exit fullscreen (Esc)" : "Open map fullscreen"}
          >
            {isFullscreen ? (
              <>
                <Minimize2 className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Exit Fullscreen</span>
              </>
            ) : (
              <>
                <Maximize2 className="h-3.5 w-3.5 text-accent" />
                <span className="hidden sm:inline">Fullscreen</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Stage & Zone Coverage Filter Bar */}
      <div className="no-scrollbar fade-x flex items-center gap-1.5 overflow-x-auto border-b border-ink/[0.07] bg-canvas px-5 py-2.5">
        <button
          type="button"
          onClick={() => handleSelectZoneFilter(null)}
          className={`shrink-0 rounded-full px-3.5 py-1 text-[11.5px] font-medium transition-colors ${
            activeZoneFilter === "all"
              ? "bg-ink text-canvas"
              : "bg-elevated text-ink-2 hover:text-ink"
          }`}
        >
          All Stages ({pinnedAssets.length})
        </button>
        {filterZones.map((z) => {
          const count = zoneCounts[z.id] || 0;
          const active = activeZoneFilter === z.id;
          return (
            <button
              key={z.id}
              type="button"
              onClick={() => handleSelectZoneFilter(z)}
              className={`shrink-0 inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11.5px] font-medium transition-colors ${
                active
                  ? "bg-ink text-canvas"
                  : "bg-elevated text-ink-2 hover:text-ink"
              }`}
            >
              <span>{z.label}</span>
              <span
                className={`rounded-full px-1.5 text-[10px] tabular-nums ${
                  active
                    ? "bg-canvas/10 text-canvas"
                    : count > 0
                    ? "bg-accent/20 text-accent-soft"
                    : "bg-white/5 text-ink-2"
                }`}
              >
                {count}
              </span>
            </button>
          );
        })}
        {unlocatedCount > 0 && (
          <button
            type="button"
            onClick={() => {
              const next = activeZoneFilter === "unlocated" ? "all" : "unlocated";
              setActiveZoneFilter(next);
              resetCamera();
            }}
            className={`shrink-0 inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11.5px] font-medium transition-colors ${
              activeZoneFilter === "unlocated"
                ? "bg-amber-400 text-canvas"
                : "bg-amber-500/15 text-amber-200 hover:bg-amber-500/25"
            }`}
          >
            <span>Unlocated</span>
            <span className="rounded-full bg-black/20 px-1.5 text-[10px] tabular-nums">
              {unlocatedCount}
            </span>
          </button>
        )}
        {offSiteCount > 0 && (
          <button
            type="button"
            onClick={() => {
              const next = activeZoneFilter === "off-site" ? "all" : "off-site";
              setActiveZoneFilter(next);
              resetCamera();
            }}
            className={`shrink-0 inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11.5px] font-medium transition-colors ${
              activeZoneFilter === "off-site"
                ? "bg-ink text-canvas"
                : "bg-elevated text-ink-2 hover:text-ink"
            }`}
          >
            <span>Off-site</span>
            <span className="rounded-full bg-white/10 px-1.5 text-[10px] tabular-nums">
              {offSiteCount}
            </span>
          </button>
        )}
      </div>

      {/* Interactive Pan & Pinch-Zoom Map Viewport (Full edge-to-edge width, zero black sidebars!) */}
      <div
        ref={viewportRef}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUpOrCancel}
        onPointerCancel={handlePointerUpOrCancel}
        onDoubleClick={handleDoubleClick}
        className={`relative flex w-full items-center justify-center overflow-hidden bg-well touch-none select-none ${
          isFullscreen
            ? "flex-1 min-h-0"
            : "h-[440px] sm:h-[500px] lg:h-[540px] xl:h-[580px]"
        } ${
          placingPin
            ? "cursor-crosshair"
            : isDragging
            ? "cursor-grabbing"
            : "cursor-grab"
        }`}
      >
        {/* Transformed Pan + Zoom Stage (w-full cover-fill so ZERO black pillarboxes appear!) */}
        <div
          ref={mapStageRef}
          onClick={handleStageClick}
          className={`relative min-h-full min-w-full w-full shrink-0 ${mapConfig.aspectClass} will-change-transform ${
            animateTransform
              ? "transition-transform duration-300 ease-out"
              : "transition-none"
          }`}
          style={{
            transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
            transformOrigin: "center center",
          }}
        >
          {/* 2.5D Night Illustrated Festival Grounds Image */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={mapConfig.mapImage}
            alt={mapConfig.title}
            draggable={false}
            className="h-full w-full object-fill pointer-events-none select-none"
          />

          {/* Subtle vignette */}
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/35 via-transparent to-black/15" />

          {/* Floating Zone / Stage Landmark Pills (positioned strictly in %) */}
          {mapConfig.zones.map((z) => {
            const count = zoneCounts[z.id] || 0;
            const isSelectedZone = activeZoneFilter === z.id;
            const dimmed =
              activeZoneFilter !== "all" && activeZoneFilter !== z.id;
            const isMain = z.kind === "mainstage";
            const isInternal = Boolean(z.isInternalRushZone);

            return (
              <button
                key={z.id}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  if (suppressClickRef.current || placingPin) return;
                  handleSelectZoneFilter(z);
                }}
                style={{
                  left: `${z.x}%`,
                  top: `${z.y}%`,
                  transform: `translate(-50%, -50%) scale(${markerCounterScale})`,
                }}
                className={`absolute flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10.5px] sm:text-[11px] font-semibold tracking-[0.01em] shadow-[0_8px_24px_rgba(0,0,0,0.72)] backdrop-blur-md transition-opacity ${
                  isSelectedZone
                    ? "z-25 border-accent bg-accent text-on-accent"
                    : isMain
                    ? "z-15 border-accent/85 bg-canvas/90 text-ink hover:border-accent"
                    : isInternal
                    ? "z-10 border-dashed border-accent-soft/55 bg-canvas/80 text-accent-soft hover:border-accent"
                    : "z-10 border-white/22 bg-canvas/84 text-ink hover:border-white/50"
                } ${dimmed ? "opacity-30" : "opacity-100"}`}
                title={`${z.label} — ${z.sublabel}`}
              >
                <span
                  className={`h-2 w-2 rounded-full shrink-0 ${
                    count > 0
                      ? "bg-accent animate-pulse"
                      : isMain
                      ? "bg-accent-soft"
                      : isInternal
                      ? "bg-accent-soft/75"
                      : "bg-white/60"
                  } ${isSelectedZone ? "!bg-white" : ""}`}
                />
                <span className="whitespace-nowrap">{z.label}</span>
                {isInternal && (
                  <span className="rounded bg-accent/20 px-1 py-0.2 text-[8.5px] uppercase tracking-wider text-accent-soft">
                    RUSH
                  </span>
                )}
                {count > 0 && (
                  <span
                    className={`rounded-full px-1.5 py-0.2 text-[9.5px] font-bold tabular-nums ${
                      isSelectedZone
                        ? "bg-black/25 text-white"
                        : "bg-accent text-on-accent"
                    }`}
                  >
                    {count}
                  </span>
                )}
              </button>
            );
          })}

          {/* Zone Cluster Badges (when zoomed out and >= 2 files share a zone) */}
          {zoneClusters.map(({ zone, items }) => {
            const lead = items[0].asset;
            const thumb = resolveMediaUrl(lead.thumb_url ?? lead.preview_url);
            const hasSelected = items.some(
              (p) => p.asset.file_id === selectedAssetId
            );
            return (
              <button
                key={`cluster-${zone.id}`}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  if (suppressClickRef.current || placingPin) return;
                  handleSelectZoneFilter(zone);
                  onSelectAsset(lead.file_id);
                }}
                style={{
                  left: `${clamp(zone.x, 8, 92)}%`,
                  top: `${clamp(zone.y + 6.5, 10, 92)}%`,
                  transform: `translate(-50%, -50%) scale(${markerCounterScale})`,
                }}
                className={`group absolute z-20 flex items-center gap-2 rounded-2xl border bg-canvas/92 p-1.5 pr-2.5 shadow-[0_14px_34px_rgba(0,0,0,0.85)] backdrop-blur-md transition-all hover:border-accent ${
                  hasSelected
                    ? "border-accent ring-4 ring-accent/30"
                    : "border-white/25"
                }`}
                title={`${items.length} drops at ${zone.label} — click to zoom & inspect`}
              >
                <div className="relative h-9 w-9 shrink-0 overflow-hidden rounded-lg border border-white/20 bg-well">
                  {lead.media_type === "video" && !lead.thumb_url ? (
                    <video
                      src={resolveMediaUrl(lead.preview_url)}
                      muted
                      playsInline
                      preload="metadata"
                      className="h-full w-full object-cover pointer-events-none"
                    />
                  ) : (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={thumb}
                      alt={zone.label}
                      draggable={false}
                      className="h-full w-full object-cover pointer-events-none"
                    />
                  )}
                </div>
                <div className="text-left leading-tight">
                  <div className="text-[11px] font-bold text-ink tabular-nums">
                    {items.length} drops
                  </div>
                  <div className="text-[9.5px] font-medium text-accent-soft">
                    Inspect →
                  </div>
                </div>
              </button>
            );
          })}

          {/* Live Pinned Crew Media Thumbnails (strictly % anchored) */}
          {individualPins.map(({ asset, x, y }) => {
            const isSelected = activePin?.asset.file_id === asset.file_id;
            const pinScale = isSelected
              ? markerCounterScale * 1.12
              : markerCounterScale;
            return (
              <button
                key={asset.file_id}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  if (suppressClickRef.current) return;
                  onSelectAsset(asset.file_id);
                }}
                style={{
                  left: `${x}%`,
                  top: `${y}%`,
                  transform: `translate(-50%, -50%) scale(${pinScale})`,
                }}
                className={`group absolute transition-shadow ${
                  isSelected ? "z-30" : "z-20"
                }`}
                title={`${asset.title ?? asset.name} — ${asset.creator_name ?? "Crew"}`}
              >
                <div
                  className={`relative h-11 w-11 sm:h-12 sm:w-12 overflow-hidden rounded-xl border-2 bg-well shadow-[0_12px_28px_rgba(0,0,0,0.85)] ${
                    isSelected
                      ? "border-accent ring-4 ring-accent/35"
                      : "border-white/90"
                  }`}
                >
                  {asset.media_type === "video" && !asset.thumb_url ? (
                    <video
                      src={resolveMediaUrl(asset.preview_url)}
                      muted
                      playsInline
                      preload="metadata"
                      className="h-full w-full object-cover pointer-events-none"
                    />
                  ) : (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={resolveMediaUrl(
                        asset.thumb_url ?? asset.preview_url
                      )}
                      alt={asset.title ?? asset.name}
                      draggable={false}
                      className="h-full w-full object-cover pointer-events-none"
                    />
                  )}
                  <span className="absolute bottom-0.5 right-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-accent text-on-accent">
                    {asset.source === "livestream" ? (
                      <Radio className="h-2.5 w-2.5" />
                    ) : asset.media_type === "video" ? (
                      <Video className="h-2.5 w-2.5" />
                    ) : (
                      <Camera className="h-2.5 w-2.5" />
                    )}
                  </span>
                </div>
              </button>
            );
          })}
        </div>

        {/* Subtle Pan/Zoom Gesture Hint (Top-Right inside Viewport) */}
        <div className="pointer-events-none absolute right-4 top-3.5 z-30 hidden sm:inline-flex items-center gap-1.5 rounded-full border border-ink/[0.1] bg-surface/80 px-3 py-1 text-[11px] text-ink-2 backdrop-blur-md">
          <Move className="h-3 w-3 text-accent" />
          <span>Drag to pan · Scroll / pinch to zoom</span>
        </div>

        {/* Selected Drop Inspection Card (Bottom-Left HUD) */}
        {activePin ? (
          <div
            onPointerDown={(e) => e.stopPropagation()}
            className="absolute bottom-4 left-4 z-30 flex max-w-[380px] items-center gap-3 rounded-2xl border border-ink/[0.15] bg-surface/92 p-2.5 pr-4 shadow-2xl backdrop-blur-md"
          >
            <div className="h-12 w-12 shrink-0 overflow-hidden rounded-xl bg-well">
              {activePin.asset.media_type === "video" &&
              !activePin.asset.thumb_url ? (
                <video
                  src={resolveMediaUrl(activePin.asset.preview_url)}
                  muted
                  playsInline
                  preload="metadata"
                  className="h-full w-full object-cover"
                />
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={resolveMediaUrl(
                    activePin.asset.thumb_url ?? activePin.asset.preview_url
                  )}
                  alt={activePin.asset.title ?? activePin.asset.name}
                  className="h-full w-full object-cover"
                />
              )}
            </div>
            <div className="min-w-0">
              <div className="truncate text-[13px] font-semibold text-ink">
                {activePin.asset.title ?? activePin.asset.name}
              </div>
              <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-ink-2">
                <span className="inline-flex items-center gap-1 text-accent-soft">
                  <MapPin className="h-3 w-3" />
                  {activePin.asset.location_label || activePin.zoneLabel}
                </span>
                {formatLocationSourceBadge(activePin.asset) && (
                  <span className="rounded-full border border-accent/35 bg-accent/15 px-1.5 py-0.2 text-[9.5px] font-semibold text-accent-soft">
                    {formatLocationSourceBadge(activePin.asset)}
                  </span>
                )}
                {formatCaptureTime(activePin.asset.captured_at) && (
                  <span className="inline-flex items-center gap-1 tabular-nums">
                    <Clock className="h-3 w-3" />
                    {formatCaptureTime(activePin.asset.captured_at)}
                  </span>
                )}
              </div>
              {typeof activePin.asset.latitude === "number" &&
                typeof activePin.asset.longitude === "number" && (
                  <div className="mt-0.5 font-mono text-[10px] tabular-nums text-ink-2">
                    {activePin.asset.latitude.toFixed(4)}° N,{" "}
                    {activePin.asset.longitude.toFixed(4)}° E
                  </div>
                )}
              <div className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-well/90 px-2 py-0.5 text-[10.5px] font-medium text-ink">
                {activePin.asset.creator_role === "videographer" ? (
                  <Video className="h-2.5 w-2.5 text-accent" />
                ) : (
                  <Camera className="h-2.5 w-2.5 text-accent" />
                )}
                <span>
                  {activePin.asset.creator_role === "videographer"
                    ? "Videographer"
                    : "Photographer"}{" "}
                  ·{" "}
                  {activePin.asset.creator_name ||
                    activePin.asset.contributor_tag}
                </span>
              </div>
            </div>
          </div>
        ) : (
          <div className="pointer-events-none absolute bottom-4 left-4 z-30 rounded-full border border-ink/[0.14] bg-surface/90 px-4 py-1.5 text-[12px] text-ink-soft backdrop-blur-md">
            Drop media or load the demo kit to track live crew positions across
            the venue.
          </div>
        )}
      </div>
    </div>
  );
}
