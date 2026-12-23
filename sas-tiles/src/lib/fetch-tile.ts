import { addBudget, remainingBudget } from "./budget";
import { readCachedTile, writeCachedTile, type CachedTile } from "./cache";
import { hostQueue } from "./host-queue";
import { decodeImageBlob, inspectImageBytes } from "./image-validate";
import { cacheControlNoStore, cacheTtlMs, parseRetryAfterMs, TILE_FETCH_TIMEOUT_MS } from "./limits";
import { readMemoryTile, writeMemoryTile } from "./memory-cache";
import { tileKey } from "./sas-path";
import type { TileSource } from "./sources";
import { bumpHostStat } from "./stats";
import type { TileCoord } from "./tile-math";

export type TileLoadResult =
  | { ok: true; tile: CachedTile; fromCache: boolean }
  | { ok: false; reason: string; status?: number; skipped?: boolean; stop?: boolean };

export type LoadTileOptions = {
  signal?: AbortSignal;
  isCurrent?: () => boolean;
};

export type TileCacheAdapter = {
  read: (sourceId: string, tile: TileCoord) => Promise<CachedTile | null>;
  write: (record: CachedTile) => Promise<void>;
};

const STALE_TILE: TileLoadResult = {
  ok: false,
  skipped: true,
  reason: "Тайл больше не нужен текущему окну карты.",
};

const defaultCache: TileCacheAdapter = {
  read: readCachedTile,
  write: writeCachedTile,
};

let cacheAdapter: TileCacheAdapter = defaultCache;
const inflight = new Map<string, Promise<TileLoadResult>>();

export function setTileCacheAdapter(adapter: TileCacheAdapter | null): void {
  cacheAdapter = adapter ?? defaultCache;
}

export function resetInflightTiles(): void {
  inflight.clear();
}

export class LimitError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "LimitError";
  }
}

export class AuthError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "AuthError";
  }
}

export async function loadTile(
  source: TileSource,
  tile: TileCoord,
  options: LoadTileOptions = {},
): Promise<TileLoadResult> {
  const { signal, isCurrent } = options;
  const key = tileKey(source.id, tile);

  const memoryHit = readMemoryTile(source.id, tile);
  if (memoryHit) {
    bumpHostStat(source.host, "cacheHits");
    return { ok: true, tile: memoryHit, fromCache: true };
  }

  if (source.capabilities.persistentCache) {
    const cached = await cacheAdapter.read(source.id, tile);
    if (cached) {
      writeMemoryTile(cached);
      bumpHostStat(source.host, "cacheHits");
      return { ok: true, tile: cached, fromCache: true };
    }
  }

  if (isCurrent && !isCurrent()) {
    bumpHostStat(source.host, "skipped");
    return STALE_TILE;
  }

  const pending = inflight.get(key);
  if (pending) return pending;

  const task = enqueueLoad(source, tile, key, signal, isCurrent);
  inflight.set(key, task);
  try {
    const result = await task;
    if (!result.ok && result.skipped) bumpHostStat(source.host, "skipped");
    return result;
  } finally {
    if (inflight.get(key) === task) inflight.delete(key);
  }
}

async function enqueueLoad(
  source: TileSource,
  tile: TileCoord,
  key: string,
  signal: AbortSignal | undefined,
  isCurrent: (() => boolean) | undefined,
): Promise<TileLoadResult> {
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
      if (isCurrent && !isCurrent()) {
        return STALE_TILE;
      }

      const memoryHit = readMemoryTile(source.id, tile);
      if (memoryHit) {
        bumpHostStat(source.host, "cacheHits");
        return { ok: true, tile: memoryHit, fromCache: true };
      }

      if (source.capabilities.persistentCache) {
        const again = await cacheAdapter.read(source.id, tile);
        if (again) {
          writeMemoryTile(again);
          bumpHostStat(source.host, "cacheHits");
          return { ok: true, tile: again, fromCache: true };
        }
      }

      if (remainingBudget(source.host, source.dailyBudget) <= 0) {
        return {
          ok: false,
          reason: `Суточный лимит ${source.dailyBudget} сетевых тайлов для ${source.host} исчерпан.`,
        };
      }

      if (signal?.aborted) {
        return { ok: false, skipped: true, reason: "Запрос тайла отменён." };
      }

      return fetchAndValidate(source, tile, key, signal);
    },
    { shouldRun: isCurrent, skipValue: STALE_TILE },
  );
}

async function fetchAndValidate(
  source: TileSource,
  tile: TileCoord,
  key: string,
  signal: AbortSignal | undefined,
): Promise<TileLoadResult> {
  const timeout = AbortSignal.timeout(TILE_FETCH_TIMEOUT_MS);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;

  if (signal?.aborted) {
    return { ok: false, skipped: true, reason: "Запрос тайла отменён." };
  }

  let response: Response;
  try {
    bumpHostStat(source.host, "sent");
    addBudget(source.host);
    response = await fetch(source.tileUrl(tile.z, tile.x, tile.y), {
      signal: combined,
      credentials: "omit",
      referrerPolicy: "strict-origin-when-cross-origin",
    });
  } catch (error) {
    bumpHostStat(source.host, "errors");
    if (isAbortError(error)) {
      if (signal?.aborted) {
        return { ok: false, skipped: true, reason: "Запрос тайла отменён." };
      }
      return { ok: false, reason: `Превышено время ожидания ответа ${source.host}.` };
    }
    return { ok: false, reason: `Не удалось получить тайл с ${source.host}: сеть или CORS.` };
  }

  if (response.status === 429 || response.status === 503) {
    bumpHostStat(source.host, "errors");
    const wait = parseRetryAfterMs(response.headers.get("Retry-After"));
    hostQueue.pause(source.host, wait);
    throw new LimitError(
      `${source.host} ответил ${response.status}. Очередь остановлена на ${Math.ceil(wait / 1000)} с.`,
    );
  }

  if (response.status === 401 || response.status === 403) {
    bumpHostStat(source.host, "errors");
    const reason = `${source.host} ответил ${response.status}. Доступ к тайлам закрыт, операция остановлена.`;
    throw new AuthError(reason);
  }

  if (!response.ok) {
    bumpHostStat(source.host, "errors");
    return {
      ok: false,
      status: response.status,
      reason:
        response.status === 404
          ? `Нет покрытия: тайл ${tile.z}/${tile.x}/${tile.y} отсутствует у слоя ${source.shortTitle}.`
          : `Сервер ${source.host} ответил ${response.status}.`,
    };
  }

  const blob = await response.blob();
  if (blob.size === 0) {
    bumpHostStat(source.host, "errors");
    return { ok: false, reason: `Ответ ${source.host} пустой.` };
  }

  const bytes = new Uint8Array(await blob.arrayBuffer());
  const contentType = (response.headers.get("Content-Type") ?? blob.type ?? "").toLowerCase();
  if (contentType.includes("json") || contentType.includes("html") || contentType.includes("text/")) {
    bumpHostStat(source.host, "errors");
    const inspected = inspectImageBytes(bytes, source.tileSize);
    return {
      ok: false,
      reason: inspected.ok
        ? `Ответ ${source.host} имеет тип ${contentType || "неизвестный"}, а не изображение.`
        : inspected.reason,
    };
  }

  const inspected = inspectImageBytes(bytes, source.tileSize);
  if (!inspected.ok) {
    bumpHostStat(source.host, "errors");
    return { ok: false, reason: inspected.reason };
  }

  const decoded = await decodeImageBlob(blob, source.tileSize);
  if (!decoded.ok) {
    bumpHostStat(source.host, "errors");
    return { ok: false, reason: decoded.reason };
  }

  const cacheControl = response.headers.get("Cache-Control");
  const ttl = cacheTtlMs(cacheControl, source.fallbackTtlMs);
  const record: CachedTile = {
    key,
    sourceId: source.id,
    z: tile.z,
    x: tile.x,
    y: tile.y,
    blob,
    contentType: blob.type || contentType || `image/${source.ext === "jpg" ? "jpeg" : "png"}`,
    savedAt: Date.now(),
    expiresAt: Date.now() + Math.max(ttl, source.capabilities.persistentCache ? 0 : source.fallbackTtlMs),
  };
  writeMemoryTile({
    ...record,
    expiresAt: Date.now() + (ttl > 0 ? ttl : source.fallbackTtlMs),
  });

  const persist =
    source.capabilities.persistentCache && !cacheControlNoStore(cacheControl) && ttl > 0;
  if (persist) await cacheAdapter.write(record);

  bumpHostStat(source.host, "success");
  return { ok: true, tile: record, fromCache: false };
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException
    ? error.name === "AbortError" || error.name === "TimeoutError"
    : error instanceof Error && (error.name === "AbortError" || error.name === "TimeoutError");
}
