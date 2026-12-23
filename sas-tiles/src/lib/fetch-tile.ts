import { addBudget, remainingBudget } from "./budget";
import { readCachedTile, writeCachedTile, type CachedTile } from "./cache";
import { hostQueue } from "./host-queue";
import { cacheTtlMs, parseRetryAfterMs } from "./limits";
import { tileKey } from "./sas-path";
import type { TileSource } from "./sources";
import type { TileCoord } from "./tile-math";

export type TileLoadResult =
  | { ok: true; tile: CachedTile; fromCache: boolean }
  | { ok: false; reason: string; status?: number; skipped?: boolean };

export type LoadTileOptions = {
  signal?: AbortSignal;
  isCurrent?: () => boolean;
};

const STALE_TILE: TileLoadResult = {
  ok: false,
  skipped: true,
  reason: "Тайл больше не нужен текущему окну карты.",
};

export class LimitError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "LimitError";
  }
}

export async function loadTile(
  source: TileSource,
  tile: TileCoord,
  options: LoadTileOptions = {},
): Promise<TileLoadResult> {
  const { signal, isCurrent } = options;
  const cached = await readCachedTile(source.id, tile);
  if (cached) return { ok: true, tile: cached, fromCache: true };

  if (isCurrent && !isCurrent()) return STALE_TILE;

  if (remainingBudget(source.host, source.dailyBudget) <= 0) {
    return {
      ok: false,
      reason: `Суточный лимит ${source.dailyBudget} сетевых тайлов для ${source.host} исчерпан.`,
    };
  }

  return hostQueue.enqueue(
    source.host,
    source.minIntervalMs,
    async () => {
      if (isCurrent && !isCurrent()) return STALE_TILE;

      const again = await readCachedTile(source.id, tile);
      if (again) return { ok: true, tile: again, fromCache: true };

      if (remainingBudget(source.host, source.dailyBudget) <= 0) {
        return {
          ok: false,
          reason: `Суточный лимит ${source.dailyBudget} сетевых тайлов для ${source.host} исчерпан.`,
        };
      }

      const response = await fetch(source.tileUrl(tile.z, tile.x, tile.y), {
        signal,
        credentials: "omit",
        referrerPolicy: "strict-origin-when-cross-origin",
      });

      if (response.status === 429 || response.status === 503) {
        const wait = parseRetryAfterMs(response.headers.get("Retry-After"));
        hostQueue.pause(source.host, wait);
        throw new LimitError(
          `${source.host} ответил ${response.status}. Очередь остановлена на ${Math.ceil(wait / 1000)} с.`,
        );
      }

      if (!response.ok) {
        return {
          ok: false,
          status: response.status,
          reason:
            response.status === 404
              ? `Нет тайла ${tile.z}/${tile.x}/${tile.y} у слоя ${source.shortTitle}.`
              : `Сервер ${source.host} ответил ${response.status}.`,
        };
      }

      const blob = await response.blob();
      if (!blob.type.startsWith("image/") && blob.size < 64) {
        return { ok: false, reason: `Ответ ${source.host} не похож на изображение.` };
      }

      addBudget(source.host);
      const ttl = cacheTtlMs(response.headers.get("Cache-Control"), source.fallbackTtlMs);
      const record: CachedTile = {
        key: tileKey(source.id, tile),
        sourceId: source.id,
        z: tile.z,
        x: tile.x,
        y: tile.y,
        blob,
        contentType: blob.type || `image/${source.ext === "jpg" ? "jpeg" : "png"}`,
        savedAt: Date.now(),
        expiresAt: Date.now() + ttl,
      };
      await writeCachedTile(record);
      return { ok: true, tile: record, fromCache: false };
    },
    { shouldRun: isCurrent, skipValue: STALE_TILE },
  );
}
