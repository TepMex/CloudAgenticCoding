import { useEffect, useRef } from "react";
import { AuthError, LimitError, loadTile } from "./lib/fetch-tile";
import type { TileSource } from "./lib/sources";
import {
  TILE_SIZE,
  lonLatToTile,
  lonLatToWorld,
  neighborhood,
  worldToLonLat,
  wrapTileX,
  type TileCoord,
} from "./lib/tile-math";
import { tileViewKey } from "./lib/tile-view";

export type OverlayTile = { z: number; x: number; y: number; blob: Blob; sourceId: string };

type Props = {
  lat: number;
  lon: number;
  zoom: number;
  saveZoom: number;
  radius: number;
  basemap: TileSource | null;
  overlay: OverlayTile[];
  onViewChange: (lat: number, lon: number, zoom: number) => void;
  onPick: (lat: number, lon: number) => void;
  onBasemapIssue?: (message: string) => void;
  onBasemapActivity?: () => void;
};

type BitmapEntry = { bitmap: ImageBitmap; expiresAt: number; sourceId: string };

const MAX_BITMAPS = 192;

export function MapCanvas({
  lat,
  lon,
  zoom,
  saveZoom,
  radius,
  basemap,
  overlay,
  onViewChange,
  onPick,
  onBasemapIssue,
  onBasemapActivity,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const viewRef = useRef({ lat, lon, zoom, saveZoom, radius, basemap });
  const overlayRef = useRef(overlay);
  const basemapBitmaps = useRef(new Map<string, BitmapEntry>());
  const overlayBitmaps = useRef(new Map<string, ImageBitmap>());
  const inflight = useRef(new Set<string>());
  const failed = useRef(new Set<string>());
  const neededTiles = useRef(new Set<string>());
  const abortRef = useRef<AbortController | null>(null);
  const blockedSource = useRef<string | null>(null);
  const drag = useRef<{ x: number; y: number; lat: number; lon: number } | null>(null);
  const frame = useRef(0);
  const scheduleRef = useRef<() => void>(() => undefined);
  const issueRef = useRef(onBasemapIssue);
  const activityRef = useRef(onBasemapActivity);
  const sourceIdRef = useRef<string | null>(basemap?.id ?? null);
  const lastIssue = useRef<string>("");
  const generationRef = useRef(0);

  viewRef.current = { lat, lon, zoom, saveZoom, radius, basemap };
  overlayRef.current = overlay;
  issueRef.current = onBasemapIssue;
  activityRef.current = onBasemapActivity;

  useEffect(() => {
    scheduleRef.current();
  }, [lat, lon, zoom, saveZoom, radius, basemap, overlay]);

  useEffect(() => {
    const nextId = basemap?.id ?? null;
    if (sourceIdRef.current !== nextId) {
      abortRef.current?.abort();
      abortRef.current = new AbortController();
      generationRef.current += 1;
      neededTiles.current.clear();
      failed.current.clear();
      inflight.current.clear();
      blockedSource.current = null;
      lastIssue.current = "";
      sourceIdRef.current = nextId;
      for (const [key, entry] of basemapBitmaps.current) {
        if (entry.sourceId !== nextId) {
          entry.bitmap.close();
          basemapBitmaps.current.delete(key);
        }
      }
    }
    if (!abortRef.current) abortRef.current = new AbortController();
    scheduleRef.current();
  }, [basemap]);

  useEffect(() => {
    let cancelled = false;
    const nextKeys = new Set(overlay.map((tile) => overlayKey(tile)));

    for (const [key, bitmap] of overlayBitmaps.current) {
      if (!nextKeys.has(key)) {
        bitmap.close();
        overlayBitmaps.current.delete(key);
      }
    }

    void Promise.all(
      overlay.map(async (tile) => {
        const key = overlayKey(tile);
        if (overlayBitmaps.current.has(key)) return;
        const bitmap = await createImageBitmap(tile.blob);
        if (cancelled) {
          bitmap.close();
          return;
        }
        overlayBitmaps.current.get(key)?.close();
        overlayBitmaps.current.set(key, bitmap);
      }),
    ).then(() => {
      if (!cancelled) scheduleRef.current();
    });

    return () => {
      cancelled = true;
    };
  }, [overlay]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const draw = () => {
      const view = viewRef.current;
      const dpr = window.devicePixelRatio || 1;
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      if (width === 0 || height === 0) return;
      if (canvas.width !== Math.floor(width * dpr) || canvas.height !== Math.floor(height * dpr)) {
        canvas.width = Math.floor(width * dpr);
        canvas.height = Math.floor(height * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.fillStyle = "#121814";
      ctx.fillRect(0, 0, width, height);

      const center = lonLatToWorld(view.lon, view.lat, view.zoom);
      const originX = center.x - width / 2;
      const originY = center.y - height / 2;
      const minTileX = Math.floor(originX / TILE_SIZE);
      const maxTileX = Math.floor((originX + width) / TILE_SIZE);
      const minTileY = Math.max(0, Math.floor(originY / TILE_SIZE));
      const maxTileY = Math.min(2 ** view.zoom - 1, Math.floor((originY + height) / TILE_SIZE));
      neededTiles.current.clear();
      const source = view.basemap;

      for (let ty = minTileY; ty <= maxTileY; ty += 1) {
        for (let tx = minTileX; tx <= maxTileX; tx += 1) {
          const tile: TileCoord = { z: view.zoom, x: wrapTileX(tx, view.zoom), y: ty };
          const key = source ? tileViewKey(source.id, tile) : `grid/${tile.z}/${tile.x}/${tile.y}`;
          const entry = source ? basemapBitmaps.current.get(key) : undefined;
          const dx = tx * TILE_SIZE - originX;
          const dy = ty * TILE_SIZE - originY;
          if (source) neededTiles.current.add(key);
          if (source && entry && entry.sourceId === source.id && entry.expiresAt > Date.now()) {
            ctx.drawImage(entry.bitmap, dx, dy, TILE_SIZE, TILE_SIZE);
          } else {
            const painted = source
              ? drawAncestor(ctx, basemapBitmaps.current, source, tx, ty, view.zoom, dx, dy) ||
                drawDescendants(ctx, basemapBitmaps.current, source, tx, ty, view.zoom, dx, dy)
              : false;
            if (!painted) {
              ctx.fillStyle = "#1c2620";
              ctx.fillRect(dx, dy, TILE_SIZE, TILE_SIZE);
              ctx.strokeStyle = "#2b3830";
              ctx.strokeRect(dx + 0.5, dy + 0.5, TILE_SIZE - 1, TILE_SIZE - 1);
            }
            if (source) requestBasemapTile(source, tile, key);
          }
        }
      }

      evictBitmaps(basemapBitmaps.current, neededTiles.current);
      drawOverlay(ctx, view, originX, originY, overlayRef.current, overlayBitmaps.current);
      drawPlan(ctx, view, originX, originY);

      ctx.fillStyle = "#d7b56d";
      ctx.beginPath();
      ctx.arc(width / 2, height / 2, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#1b2420";
      ctx.lineWidth = 2;
      ctx.stroke();

      if (!source) {
        ctx.fillStyle = "rgba(18, 24, 20, 0.72)";
        ctx.fillRect(16, 16, Math.min(width - 32, 460), 52);
        ctx.fillStyle = "#eef3ea";
        ctx.font = "14px Segoe UI, PT Sans, Noto Sans, sans-serif";
        ctx.fillText("Сеть пока не используется.", 28, 38);
        ctx.fillStyle = "#b7c2b4";
        ctx.fillText("Нажмите «Показать карту», чтобы выбрать точку на подложке.", 28, 56);
      }
    };

    const requestBasemapTile = (source: TileSource, tile: TileCoord, key: string) => {
      if (blockedSource.current === source.id) return;
      if (inflight.current.has(key) || failed.current.has(key)) return;
      inflight.current.add(key);
      const signal = abortRef.current?.signal;
      const generation = generationRef.current;
      void loadTile(source, tile, {
        signal,
        isCurrent: () =>
          generationRef.current === generation &&
          neededTiles.current.has(key) &&
          viewRef.current.basemap?.id === source.id,
      })
        .then(async (result) => {
          if (viewRef.current.basemap?.id !== source.id) return;
          if (!result.ok) {
            if (!result.skipped) failed.current.add(key);
            if (!result.skipped && lastIssue.current !== result.reason) {
              lastIssue.current = result.reason;
              issueRef.current?.(result.reason);
            }
            return;
          }
          const bitmap = await createImageBitmap(result.tile.blob);
          if (viewRef.current.basemap?.id !== source.id) {
            bitmap.close();
            return;
          }
          basemapBitmaps.current.get(key)?.bitmap.close();
          basemapBitmaps.current.set(key, {
            bitmap,
            expiresAt: result.tile.expiresAt,
            sourceId: source.id,
          });
          scheduleRef.current();
        })
        .catch((error: unknown) => {
          if (error instanceof AuthError || error instanceof LimitError) {
            blockedSource.current = source.id;
            lastIssue.current = error.message;
            issueRef.current?.(error.message);
            return;
          }
          failed.current.add(key);
        })
        .finally(() => {
          inflight.current.delete(key);
          activityRef.current?.();
        });
    };

    scheduleRef.current = () => {
      if (frame.current) return;
      frame.current = requestAnimationFrame(() => {
        frame.current = 0;
        draw();
      });
    };

    const resize = new ResizeObserver(() => scheduleRef.current());
    resize.observe(canvas);
    scheduleRef.current();

    const onPointerDown = (event: PointerEvent) => {
      canvas.setPointerCapture(event.pointerId);
      drag.current = {
        x: event.clientX,
        y: event.clientY,
        lat: viewRef.current.lat,
        lon: viewRef.current.lon,
      };
    };
    const onPointerMove = (event: PointerEvent) => {
      if (!drag.current) return;
      const dx = event.clientX - drag.current.x;
      const dy = event.clientY - drag.current.y;
      if (Math.hypot(dx, dy) < 3) return;
      const start = lonLatToWorld(drag.current.lon, drag.current.lat, viewRef.current.zoom);
      const next = worldToLonLat(start.x - dx, start.y - dy, viewRef.current.zoom);
      onViewChange(next.lat, next.lon, viewRef.current.zoom);
    };
    const onPointerUp = (event: PointerEvent) => {
      if (!drag.current) return;
      const moved = Math.hypot(event.clientX - drag.current.x, event.clientY - drag.current.y);
      drag.current = null;
      if (moved < 4) {
        const rect = canvas.getBoundingClientRect();
        const view = viewRef.current;
        const center = lonLatToWorld(view.lon, view.lat, view.zoom);
        const worldX = center.x - rect.width / 2 + (event.clientX - rect.left);
        const worldY = center.y - rect.height / 2 + (event.clientY - rect.top);
        const picked = worldToLonLat(worldX, worldY, view.zoom);
        onPick(picked.lat, picked.lon);
      }
    };
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const nextZoom = viewRef.current.zoom + (event.deltaY < 0 ? 1 : -1);
      onViewChange(viewRef.current.lat, viewRef.current.lon, nextZoom);
    };

    canvas.addEventListener("pointerdown", onPointerDown);
    canvas.addEventListener("pointermove", onPointerMove);
    canvas.addEventListener("pointerup", onPointerUp);
    canvas.addEventListener("wheel", onWheel, { passive: false });

    return () => {
      resize.disconnect();
      canvas.removeEventListener("pointerdown", onPointerDown);
      canvas.removeEventListener("pointermove", onPointerMove);
      canvas.removeEventListener("pointerup", onPointerUp);
      canvas.removeEventListener("wheel", onWheel);
      if (frame.current) cancelAnimationFrame(frame.current);
      frame.current = 0;
    };
  }, [onPick, onViewChange]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      basemapBitmaps.current.forEach((entry) => entry.bitmap.close());
      basemapBitmaps.current.clear();
      overlayBitmaps.current.forEach((bitmap) => bitmap.close());
      overlayBitmaps.current.clear();
    };
  }, []);

  return <canvas ref={canvasRef} className="map-canvas" aria-label="Карта местности" />;
}

function overlayKey(tile: OverlayTile): string {
  return `${tile.sourceId}/${tile.z}/${tile.x}/${tile.y}`;
}

function evictBitmaps(bitmaps: Map<string, BitmapEntry>, needed: Set<string>): void {
  if (bitmaps.size <= MAX_BITMAPS) return;
  for (const [key, entry] of bitmaps) {
    if (bitmaps.size <= MAX_BITMAPS) break;
    if (needed.has(key)) continue;
    entry.bitmap.close();
    bitmaps.delete(key);
  }
}

function drawAncestor(
  ctx: CanvasRenderingContext2D,
  bitmaps: Map<string, BitmapEntry>,
  source: TileSource,
  tileX: number,
  tileY: number,
  zoom: number,
  dx: number,
  dy: number,
): boolean {
  for (let parentZoom = zoom - 1; parentZoom >= source.minZoom; parentZoom -= 1) {
    const scale = 2 ** (zoom - parentZoom);
    const parentX = wrapTileX(Math.floor(tileX / scale), parentZoom);
    const parentY = Math.floor(tileY / scale);
    if (parentY < 0 || parentY >= 2 ** parentZoom) continue;
    const entry = bitmaps.get(tileViewKey(source.id, { z: parentZoom, x: parentX, y: parentY }));
    if (!entry || entry.sourceId !== source.id || entry.expiresAt <= Date.now()) continue;
    const sub = TILE_SIZE / scale;
    const sx = (((tileX % scale) + scale) % scale) * sub;
    const sy = (((tileY % scale) + scale) % scale) * sub;
    ctx.drawImage(entry.bitmap, sx, sy, sub, sub, dx, dy, TILE_SIZE, TILE_SIZE);
    return true;
  }
  return false;
}

function drawDescendants(
  ctx: CanvasRenderingContext2D,
  bitmaps: Map<string, BitmapEntry>,
  source: TileSource,
  tileX: number,
  tileY: number,
  zoom: number,
  dx: number,
  dy: number,
): boolean {
  const maxDelta = Math.min(4, source.maxZoom - zoom);
  for (let delta = 1; delta <= maxDelta; delta += 1) {
    const childZoom = zoom + delta;
    const scale = 2 ** delta;
    const size = TILE_SIZE / scale;
    let painted = false;
    for (let oy = 0; oy < scale; oy += 1) {
      for (let ox = 0; ox < scale; ox += 1) {
        const childX = wrapTileX(tileX * scale + ox, childZoom);
        const childY = tileY * scale + oy;
        if (childY < 0 || childY >= 2 ** childZoom) continue;
        const entry = bitmaps.get(tileViewKey(source.id, { z: childZoom, x: childX, y: childY }));
        if (!entry || entry.sourceId !== source.id || entry.expiresAt <= Date.now()) continue;
        ctx.drawImage(entry.bitmap, dx + ox * size, dy + oy * size, size, size);
        painted = true;
      }
    }
    if (painted) return true;
  }
  return false;
}

function wrappedDrawX(tileX: number, viewLon: number, viewLat: number, tileZoom: number): number {
  let drawX = tileX;
  const viewCenterX = Math.floor(lonLatToWorld(viewLon, viewLat, tileZoom).x / TILE_SIZE);
  if (drawX - viewCenterX > 2 ** (tileZoom - 1)) drawX -= 2 ** tileZoom;
  if (viewCenterX - drawX > 2 ** (tileZoom - 1)) drawX += 2 ** tileZoom;
  return drawX;
}

function drawOverlay(
  ctx: CanvasRenderingContext2D,
  view: { lat: number; lon: number; zoom: number },
  originX: number,
  originY: number,
  overlay: OverlayTile[],
  bitmaps: Map<string, ImageBitmap>,
) {
  if (overlay.length === 0) return;
  const overlayZoom = overlay[0]?.z;
  if (overlayZoom === undefined) return;
  const scale = 2 ** (view.zoom - overlayZoom);
  for (const tile of overlay) {
    const bitmap = bitmaps.get(overlayKey(tile));
    if (!bitmap) continue;
    const drawX = wrappedDrawX(tile.x, view.lon, view.lat, overlayZoom);
    const x = drawX * TILE_SIZE * scale - originX;
    const y = tile.y * TILE_SIZE * scale - originY;
    const size = TILE_SIZE * scale;
    ctx.drawImage(bitmap, x, y, size, size);
  }
}

function drawPlan(
  ctx: CanvasRenderingContext2D,
  view: { lat: number; lon: number; zoom: number; saveZoom: number; radius: number },
  originX: number,
  originY: number,
) {
  const center = lonLatToTile(view.lon, view.lat, view.saveZoom);
  const plan = neighborhood(center, view.radius);
  const scale = 2 ** (view.zoom - view.saveZoom);
  ctx.strokeStyle = "rgba(215, 181, 109, 0.95)";
  ctx.lineWidth = 2;
  for (const tile of plan) {
    const drawX = wrappedDrawX(tile.x, view.lon, view.lat, view.saveZoom);
    const x = drawX * TILE_SIZE * scale - originX;
    const y = tile.y * TILE_SIZE * scale - originY;
    const size = TILE_SIZE * scale;
    ctx.strokeRect(x + 1, y + 1, size - 2, size - 2);
  }
}
