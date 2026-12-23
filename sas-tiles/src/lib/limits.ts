import type { TileSource } from "./sources";

export const MAX_RADIUS = 2;
export const MAX_SAVE_TILES = 25;
export const MIN_SAVE_INTERVAL_MS = 280;
export const TILE_FETCH_TIMEOUT_MS = 12_000;

export function clampRadius(radius: number): number {
  if (!Number.isFinite(radius)) return 1;
  return Math.min(MAX_RADIUS, Math.max(0, Math.round(radius)));
}

export function assertSavePlan(tileTotal: number, saveAllowed: boolean): string | null {
  if (!saveAllowed) {
    return "Этот слой можно только смотреть. Сохранение для него выключено правилами сервиса.";
  }
  if (tileTotal <= 0) return "План сохранения пуст.";
  if (tileTotal > MAX_SAVE_TILES) {
    return `За одно сохранение можно взять не больше ${MAX_SAVE_TILES} тайлов.`;
  }
  return null;
}

export function assertExportAllowed(source: Pick<TileSource, "capabilities" | "shortTitle">): string | null {
  if (!source.capabilities.exportFiles) {
    return `Экспорт слоя ${source.shortTitle} выключен: нет подтверждённых прав на сохранение файлов.`;
  }
  return null;
}

export function tilesLabel(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return `${count} тайл`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${count} тайла`;
  return `${count} тайлов`;
}

export function utcDayStamp(now = new Date()): string {
  return now.toISOString().slice(0, 10);
}

export function parseRetryAfterMs(header: string | null, now = Date.now()): number {
  if (!header) return 2000;
  const seconds = Number(header);
  if (Number.isFinite(seconds)) return Math.max(0, seconds * 1000);
  const date = Date.parse(header);
  if (Number.isFinite(date)) return Math.max(0, date - now);
  return 2000;
}

export function cacheControlNoStore(cacheControl: string | null): boolean {
  return Boolean(cacheControl && /(?:^|,)\s*no-store(?:\s|,|$)/i.test(cacheControl));
}

export function cacheTtlMs(cacheControl: string | null, fallbackMs: number): number {
  if (!cacheControl) return fallbackMs;
  if (cacheControlNoStore(cacheControl)) return 0;
  const match = cacheControl.match(/max-age=(\d+)/i);
  if (match) {
    const maxAge = Number(match[1]) * 1000;
    if (Number.isFinite(maxAge) && maxAge > 0) return Math.max(maxAge, fallbackMs);
  }
  if (/no-cache/i.test(cacheControl)) return fallbackMs;
  return fallbackMs;
}
