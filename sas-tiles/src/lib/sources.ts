import { buildArcGisTileUrl, normalizeArcGisUrl } from "./arcgis";
import { TILE_SIZE } from "./tile-math";

export type SourceId =
  | "osm"
  | "esri-world-imagery"
  | "gibs-blue-marble"
  | "gibs-viirs"
  | "gibs-weld"
  | "usgs-imagery"
  | "usgs-topo";

export type SourceCapabilities = {
  preview: boolean;
  persistentCache: boolean;
  saveArea: boolean;
  exportFiles: boolean;
};

export type ServiceType = "xyz" | "wmts" | "arcgis-mapserver";

export type TileSource = {
  id: SourceId;
  title: string;
  shortTitle: string;
  attribution: string;
  attributionUrl: string;
  host: string;
  minZoom: number;
  maxZoom: number;
  ext: "png" | "jpg";
  cacheName: string;
  saveAllowed: boolean;
  capabilities: SourceCapabilities;
  coverage: "global" | "us";
  minIntervalMs: number;
  dailyBudget: number;
  fallbackTtlMs: number;
  note: string;
  serviceType: ServiceType;
  projection: string;
  tileSize: number;
  baseUrl?: string;
  tileUrl: (z: number, x: number, y: number) => string;
};

export type ArcGisSourceConfig = {
  id: SourceId;
  title: string;
  shortTitle: string;
  attribution: string;
  attributionUrl: string;
  host: string;
  baseUrl: string;
  minZoom: number;
  maxZoom: number;
  ext: "png" | "jpg";
  cacheName: string;
  capabilities: SourceCapabilities;
  coverage: "global" | "us";
  minIntervalMs: number;
  dailyBudget: number;
  fallbackTtlMs: number;
  note: string;
};

const DAY = 24 * 60 * 60 * 1000;

const OSM_CAPABILITIES: SourceCapabilities = {
  preview: true,
  persistentCache: true,
  saveArea: false,
  exportFiles: false,
};

const SAVE_CAPABILITIES: SourceCapabilities = {
  preview: false,
  persistentCache: true,
  saveArea: true,
  exportFiles: true,
};

const PREVIEW_AND_SAVE: SourceCapabilities = {
  preview: true,
  persistentCache: true,
  saveArea: true,
  exportFiles: true,
};

export function createArcGisSource(config: ArcGisSourceConfig): TileSource {
  const baseUrl = normalizeArcGisUrl(config.baseUrl);
  return {
    id: config.id,
    title: config.title,
    shortTitle: config.shortTitle,
    attribution: config.attribution,
    attributionUrl: config.attributionUrl,
    host: config.host,
    minZoom: config.minZoom,
    maxZoom: config.maxZoom,
    ext: config.ext,
    cacheName: config.cacheName,
    saveAllowed: config.capabilities.saveArea,
    capabilities: config.capabilities,
    coverage: config.coverage,
    minIntervalMs: config.minIntervalMs,
    dailyBudget: config.dailyBudget,
    fallbackTtlMs: config.fallbackTtlMs,
    note: config.note,
    serviceType: "arcgis-mapserver",
    projection: "EPSG:3857",
    tileSize: TILE_SIZE,
    baseUrl,
    tileUrl: (z, x, y) => buildArcGisTileUrl(baseUrl, z, x, y),
  };
}

export const SOURCES: TileSource[] = [
  {
    id: "osm",
    title: "OpenStreetMap · только просмотр",
    shortTitle: "OSM",
    attribution: "© OpenStreetMap contributors",
    attributionUrl: "https://www.openstreetmap.org/copyright",
    host: "tile.openstreetmap.org",
    minZoom: 1,
    maxZoom: 18,
    ext: "png",
    cacheName: "OSM",
    saveAllowed: false,
    capabilities: OSM_CAPABILITIES,
    coverage: "global",
    minIntervalMs: 220,
    dailyBudget: 2000,
    fallbackTtlMs: 7 * DAY,
    note: "Подложка для поиска места. Политика OSM запрещает сохранение области и prefetch.",
    serviceType: "xyz",
    projection: "EPSG:3857",
    tileSize: TILE_SIZE,
    tileUrl: (z, x, y) => `https://tile.openstreetmap.org/${z}/${x}/${y}.png`,
  },
  createArcGisSource({
    id: "esri-world-imagery",
    title: "Esri World Imagery",
    shortTitle: "Esri",
    attribution: "Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community",
    attributionUrl: "https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9",
    host: "server.arcgisonline.com",
    baseUrl: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer",
    minZoom: 1,
    maxZoom: 19,
    ext: "jpg",
    cacheName: "Esri_World_Imagery",
    capabilities: PREVIEW_AND_SAVE,
    coverage: "global",
    minIntervalMs: 280,
    dailyBudget: 500,
    fallbackTtlMs: DAY,
    note: "Публичная спутниковая подложка Esri. Можно смотреть, сохранить небольшой квадрат и экспортировать GeoTIFF. Нужна атрибуция Esri и поставщиков снимков. Локальные лимиты приложения — 1 запрос, 280 мс и 500 сетевых тайлов в сутки — не являются официальной квотой Esri.",
  }),
  {
    id: "gibs-blue-marble",
    title: "NASA Blue Marble",
    shortTitle: "Blue Marble",
    attribution: "NASA GIBS / Blue Marble",
    attributionUrl: "https://nasa-gibs.github.io/gibs-api-docs/",
    host: "gibs.earthdata.nasa.gov",
    minZoom: 1,
    maxZoom: 8,
    ext: "jpg",
    cacheName: "GIBS_BlueMarble",
    saveAllowed: true,
    capabilities: SAVE_CAPABILITIES,
    coverage: "global",
    minIntervalMs: 280,
    dailyBudget: 220,
    fallbackTtlMs: 30 * DAY,
    note: "Глобальная мозаика, масштаб до 8. Данные CC0, нужна атрибуция NASA.",
    serviceType: "wmts",
    projection: "EPSG:3857",
    tileSize: TILE_SIZE,
    tileUrl: (z, x, y) =>
      `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_NextGeneration/default/default/GoogleMapsCompatible_Level8/${z}/${y}/${x}.jpg`,
  },
  {
    id: "gibs-viirs",
    title: "NASA VIIRS True Color",
    shortTitle: "VIIRS",
    attribution: "NASA GIBS / VIIRS SNPP",
    attributionUrl: "https://nasa-gibs.github.io/gibs-api-docs/",
    host: "gibs.earthdata.nasa.gov",
    minZoom: 1,
    maxZoom: 9,
    ext: "jpg",
    cacheName: "GIBS_VIIRS",
    saveAllowed: true,
    capabilities: SAVE_CAPABILITIES,
    coverage: "global",
    minIntervalMs: 280,
    dailyBudget: 220,
    fallbackTtlMs: DAY,
    note: "Ежедневная съёмка, масштаб до 9. Зимой и в облачность кадр может быть светлым.",
    serviceType: "wmts",
    projection: "EPSG:3857",
    tileSize: TILE_SIZE,
    tileUrl: (z, x, y) =>
      `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/VIIRS_SNPP_CorrectedReflectance_TrueColor/default/default/GoogleMapsCompatible_Level9/${z}/${y}/${x}.jpg`,
  },
  {
    id: "gibs-weld",
    title: "NASA Landsat WELD Annual",
    shortTitle: "Landsat",
    attribution: "NASA GIBS / Landsat WELD",
    attributionUrl: "https://nasa-gibs.github.io/gibs-api-docs/",
    host: "gibs.earthdata.nasa.gov",
    minZoom: 1,
    maxZoom: 12,
    ext: "jpg",
    cacheName: "GIBS_WELD",
    saveAllowed: true,
    capabilities: SAVE_CAPABILITIES,
    coverage: "global",
    minIntervalMs: 280,
    dailyBudget: 220,
    fallbackTtlMs: 30 * DAY,
    note: "Годовая мозаика Landsat, масштаб до 12. Основной глобальный слой сохранения.",
    serviceType: "wmts",
    projection: "EPSG:3857",
    tileSize: TILE_SIZE,
    tileUrl: (z, x, y) =>
      `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/Landsat_WELD_CorrectedReflectance_TrueColor_Global_Annual/default/default/GoogleMapsCompatible_Level12/${z}/${y}/${x}.jpg`,
  },
  createArcGisSource({
    id: "usgs-imagery",
    title: "USGS Imagery",
    shortTitle: "USGS фото",
    attribution: "USDA, USGS The National Map: Orthoimagery",
    attributionUrl: "https://www.usgs.gov/programs/national-geospatial-program/national-map",
    host: "basemap.nationalmap.gov",
    baseUrl: "https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer",
    minZoom: 1,
    maxZoom: 16,
    ext: "jpg",
    cacheName: "USGS_Imagery",
    capabilities: SAVE_CAPABILITIES,
    coverage: "us",
    minIntervalMs: 320,
    dailyBudget: 120,
    fallbackTtlMs: DAY,
    note: "Ортофото США, масштаб до 16. Вне покрытия сервер отвечает отказом.",
  }),
  createArcGisSource({
    id: "usgs-topo",
    title: "USGS Topo",
    shortTitle: "USGS топо",
    attribution: "Map services and data available from U.S. Geological Survey, National Geospatial Program",
    attributionUrl: "https://www.usgs.gov/programs/national-geospatial-program/national-map",
    host: "basemap.nationalmap.gov",
    baseUrl: "https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer",
    minZoom: 1,
    maxZoom: 16,
    ext: "jpg",
    cacheName: "USGS_Topo",
    capabilities: SAVE_CAPABILITIES,
    coverage: "us",
    minIntervalMs: 320,
    dailyBudget: 120,
    fallbackTtlMs: DAY,
    note: "Топокарты США, масштаб до 16. Вне покрытия сервер отвечает отказом.",
  }),
];

export const SAVE_SOURCES = SOURCES.filter((source) => source.capabilities.saveArea);
export const PREVIEW_SOURCES = SOURCES.filter((source) => source.capabilities.preview);

export function sourceById(id: SourceId): TileSource {
  const source = SOURCES.find((item) => item.id === id);
  if (!source) throw new Error(`unknown source ${id}`);
  return source;
}

export function clampZoom(source: Pick<TileSource, "minZoom" | "maxZoom">, zoom: number): number {
  return Math.min(source.maxZoom, Math.max(source.minZoom, Math.round(zoom)));
}

export function hostBudgetRows(sources: TileSource[] = SOURCES): {
  host: string;
  label: string;
  dailyBudget: number;
}[] {
  const rows = new Map<string, { host: string; label: string; dailyBudget: number }>();
  for (const source of sources) {
    const existing = rows.get(source.host);
    if (existing) {
      existing.dailyBudget = Math.min(existing.dailyBudget, source.dailyBudget);
      continue;
    }
    rows.set(source.host, {
      host: source.host,
      label: hostBudgetLabel(source.host, source.shortTitle),
      dailyBudget: source.dailyBudget,
    });
  }
  return [...rows.values()];
}

function hostBudgetLabel(host: string, fallback: string): string {
  if (host === "tile.openstreetmap.org") return "OSM";
  if (host === "server.arcgisonline.com") return "Esri";
  if (host === "gibs.earthdata.nasa.gov") return "GIBS";
  if (host === "basemap.nationalmap.gov") return "USGS";
  return fallback;
}
