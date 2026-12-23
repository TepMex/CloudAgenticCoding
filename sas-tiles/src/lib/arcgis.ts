import { MERCATOR_ORIGIN } from "./georef";
import { TILE_SIZE } from "./tile-math";

export const WEB_MERCATOR_WKIDS = new Set([3857, 102100, 102113]);

const ORIGIN_TOLERANCE_M = 1;
const RESOLUTION_REL_TOLERANCE = 1e-6;

export type ArcGisLod = {
  level: number;
  resolution: number;
  scale: number;
};

export type ArcGisSpatialReference = {
  wkid?: number;
  latestWkid?: number;
};

export type ArcGisTileInfo = {
  rows: number;
  cols: number;
  format?: string;
  origin?: { x: number; y: number };
  spatialReference?: ArcGisSpatialReference;
  lods?: ArcGisLod[];
};

export type ArcGisExtent = {
  xmin: number;
  ymin: number;
  xmax: number;
  ymax: number;
  spatialReference?: ArcGisSpatialReference;
};

export type ArcGisMetadata = {
  serviceDescription: string;
  copyrightText: string;
  singleFusedMapCache: boolean;
  tileInfo: ArcGisTileInfo | null;
  fullExtent: ArcGisExtent | null;
  minScale: number | null;
  maxScale: number | null;
  exportTilesAllowed: boolean | null;
  maxExportTilesCount: number | null;
  minZoom: number;
  maxZoom: number;
  skippedLods: number[];
  projectionLabel: string;
  tileFormat: string;
  tileSize: number;
};

export type ArcGisParseResult =
  | { ok: true; metadata: ArcGisMetadata }
  | { ok: false; reason: string };

const metadataCache = new Map<string, ArcGisMetadata>();

export function normalizeArcGisUrl(url: string): string {
  const trimmed = url.trim();
  if (!trimmed) throw new Error("Пустой URL ArcGIS MapServer.");
  const withoutQuery = trimmed.split("?")[0] ?? trimmed;
  return withoutQuery.replace(/\/+$/, "");
}

export function buildArcGisTileUrl(baseUrl: string, z: number, x: number, y: number): string {
  return `${normalizeArcGisUrl(baseUrl)}/tile/${z}/${y}/${x}`;
}

export function arcGisMetadataUrl(baseUrl: string): string {
  return `${normalizeArcGisUrl(baseUrl)}?f=json`;
}

export function getCachedArcGisMetadata(baseUrl: string): ArcGisMetadata | null {
  return metadataCache.get(normalizeArcGisUrl(baseUrl)) ?? null;
}

export function rememberArcGisMetadata(baseUrl: string, metadata: ArcGisMetadata): void {
  metadataCache.set(normalizeArcGisUrl(baseUrl), metadata);
}

export function clearArcGisMetadataCache(): void {
  metadataCache.clear();
}

export function isWebMercator(spatialReference: ArcGisSpatialReference | undefined): boolean {
  if (!spatialReference) return false;
  const ids = [spatialReference.wkid, spatialReference.latestWkid].filter(
    (value): value is number => typeof value === "number",
  );
  return ids.some((id) => WEB_MERCATOR_WKIDS.has(id));
}

export function expectedLodResolution(level: number): number {
  return (2 * MERCATOR_ORIGIN) / (TILE_SIZE * 2 ** level);
}

export function parseArcGisMetadata(payload: unknown): ArcGisParseResult {
  if (!payload || typeof payload !== "object") {
    return { ok: false, reason: "Метаданные ArcGIS пришли не в виде JSON-объекта." };
  }
  const data = payload as Record<string, unknown>;
  if (data.error && typeof data.error === "object") {
    const error = data.error as { message?: unknown; code?: unknown };
    const message = typeof error.message === "string" ? error.message : "ошибка сервиса";
    return { ok: false, reason: `ArcGIS вернул ошибку метаданных: ${message}.` };
  }

  const tileInfoRaw = data.tileInfo;
  if (!tileInfoRaw || typeof tileInfoRaw !== "object") {
    return {
      ok: false,
      reason: "У сервиса нет tileInfo. Нужен кешированный ArcGIS MapServer со стандартной сеткой тайлов.",
    };
  }
  const tileInfo = tileInfoRaw as Record<string, unknown>;
  const rows = Number(tileInfo.rows);
  const cols = Number(tileInfo.cols);
  if (rows !== TILE_SIZE || cols !== TILE_SIZE) {
    return {
      ok: false,
      reason: `Несовместимая тайловая сетка: сервис отдаёт ${cols}×${rows}, приложение работает с тайлами 256×256.`,
    };
  }

  const spatialReference = asSpatialReference(tileInfo.spatialReference) ?? asSpatialReference(data.spatialReference);
  if (!isWebMercator(spatialReference ?? undefined)) {
    const wkid = spatialReference?.latestWkid ?? spatialReference?.wkid ?? "не указан";
    return {
      ok: false,
      reason: `Несовместимая проекция: WKID ${wkid}. Нужна Web Mercator (3857, 102100 или 102113).`,
    };
  }

  const origin = asOrigin(tileInfo.origin);
  if (!origin) {
    return { ok: false, reason: "В метаданных нет начала координат тайловой сетки (tileInfo.origin)." };
  }
  if (
    Math.abs(origin.x + MERCATOR_ORIGIN) > ORIGIN_TOLERANCE_M ||
    Math.abs(origin.y - MERCATOR_ORIGIN) > ORIGIN_TOLERANCE_M
  ) {
    return {
      ok: false,
      reason:
        "Несовместимое начало координат тайловой сетки. Нужна стандартная схема XYZ Web Mercator с началом в северо-западном углу мира.",
    };
  }

  const lods = asLods(tileInfo.lods);
  if (lods.length === 0) {
    return { ok: false, reason: "В метаданных нет уровней LOD тайловой сетки." };
  }

  const compatible: ArcGisLod[] = [];
  for (const lod of lods) {
    const expected = expectedLodResolution(lod.level);
    const delta = Math.abs(lod.resolution - expected) / expected;
    if (delta > RESOLUTION_REL_TOLERANCE) {
      return {
        ok: false,
        reason: `Несовместимое разрешение LOD ${lod.level}: сервис задаёт ${lod.resolution}, для сетки XYZ ожидается ${expected}.`,
      };
    }
    compatible.push(lod);
  }

  compatible.sort((a, b) => a.level - b.level);
  const minZoom = compatible[0]!.level;
  const maxZoom = compatible[compatible.length - 1]!.level;
  const present = new Set(compatible.map((lod) => lod.level));
  const skippedLods: number[] = [];
  for (let level = minZoom; level <= maxZoom; level += 1) {
    if (!present.has(level)) skippedLods.push(level);
  }

  const singleFusedMapCache = data.singleFusedMapCache === true;
  if (!singleFusedMapCache) {
    return {
      ok: false,
      reason: "Сервис не использует единый кеш тайлов (singleFusedMapCache). Нужен кешированный MapServer.",
    };
  }

  const format = typeof tileInfo.format === "string" ? tileInfo.format : "unknown";
  return {
    ok: true,
    metadata: {
      serviceDescription: stripHtml(asString(data.serviceDescription)),
      copyrightText: stripHtml(asString(data.copyrightText)),
      singleFusedMapCache,
      tileInfo: {
        rows,
        cols,
        format,
        origin,
        spatialReference: spatialReference ?? undefined,
        lods: compatible,
      },
      fullExtent: asExtent(data.fullExtent),
      minScale: asNumberOrNull(data.minScale),
      maxScale: asNumberOrNull(data.maxScale),
      exportTilesAllowed: typeof data.exportTilesAllowed === "boolean" ? data.exportTilesAllowed : null,
      maxExportTilesCount: asNumberOrNull(data.maxExportTilesCount),
      minZoom,
      maxZoom,
      skippedLods,
      projectionLabel: "EPSG:3857 Web Mercator",
      tileFormat: format,
      tileSize: TILE_SIZE,
    },
  };
}

export async function fetchArcGisMetadata(
  baseUrl: string,
  options: { signal?: AbortSignal; fetchImpl?: typeof fetch } = {},
): Promise<ArcGisParseResult> {
  const normalized = normalizeArcGisUrl(baseUrl);
  const cached = metadataCache.get(normalized);
  if (cached) return { ok: true, metadata: cached };

  const fetchImpl = options.fetchImpl ?? fetch;
  let response: Response;
  try {
    response = await fetchImpl(arcGisMetadataUrl(normalized), {
      signal: options.signal,
      credentials: "omit",
      referrerPolicy: "strict-origin-when-cross-origin",
    });
  } catch (error) {
    if (isAbortError(error)) {
      return { ok: false, reason: "Запрос метаданных ArcGIS отменён." };
    }
    return { ok: false, reason: "Не удалось получить метаданные ArcGIS: сеть или CORS." };
  }

  if (response.status === 401 || response.status === 403) {
    return {
      ok: false,
      reason: `Сервер метаданных ответил ${response.status}. Доступ к сервису закрыт, операция остановлена.`,
    };
  }
  if (!response.ok) {
    return { ok: false, reason: `Сервер метаданных ответил ${response.status}.` };
  }

  const text = await response.text();
  let payload: unknown;
  try {
    payload = JSON.parse(text) as unknown;
  } catch {
    return { ok: false, reason: "Метаданные ArcGIS пришли не в формате JSON." };
  }
  const parsed = parseArcGisMetadata(payload);
  if (parsed.ok) rememberArcGisMetadata(normalized, parsed.metadata);
  return parsed;
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function asNumberOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function asSpatialReference(value: unknown): ArcGisSpatialReference | null {
  if (!value || typeof value !== "object") return null;
  const data = value as Record<string, unknown>;
  return {
    wkid: typeof data.wkid === "number" ? data.wkid : undefined,
    latestWkid: typeof data.latestWkid === "number" ? data.latestWkid : undefined,
  };
}

function asOrigin(value: unknown): { x: number; y: number } | null {
  if (!value || typeof value !== "object") return null;
  const data = value as Record<string, unknown>;
  if (typeof data.x !== "number" || typeof data.y !== "number") return null;
  return { x: data.x, y: data.y };
}

function asLods(value: unknown): ArcGisLod[] {
  if (!Array.isArray(value)) return [];
  const lods: ArcGisLod[] = [];
  for (const item of value) {
    if (!item || typeof item !== "object") continue;
    const data = item as Record<string, unknown>;
    if (typeof data.level !== "number" || typeof data.resolution !== "number") continue;
    lods.push({
      level: data.level,
      resolution: data.resolution,
      scale: typeof data.scale === "number" ? data.scale : 0,
    });
  }
  return lods;
}

function asExtent(value: unknown): ArcGisExtent | null {
  if (!value || typeof value !== "object") return null;
  const data = value as Record<string, unknown>;
  if (
    typeof data.xmin !== "number" ||
    typeof data.ymin !== "number" ||
    typeof data.xmax !== "number" ||
    typeof data.ymax !== "number"
  ) {
    return null;
  }
  return {
    xmin: data.xmin,
    ymin: data.ymin,
    xmax: data.xmax,
    ymax: data.ymax,
    spatialReference: asSpatialReference(data.spatialReference) ?? undefined,
  };
}

function stripHtml(value: string): string {
  return value.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException
    ? error.name === "AbortError"
    : error instanceof Error && error.name === "AbortError";
}
