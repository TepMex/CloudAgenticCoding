export type SourceId =
  | "osm"
  | "gibs-blue-marble"
  | "gibs-viirs"
  | "gibs-weld"
  | "usgs-imagery"
  | "usgs-topo";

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
  coverage: "global" | "us";
  minIntervalMs: number;
  dailyBudget: number;
  fallbackTtlMs: number;
  note: string;
  tileUrl: (z: number, x: number, y: number) => string;
};

const DAY = 24 * 60 * 60 * 1000;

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
    coverage: "global",
    minIntervalMs: 220,
    dailyBudget: 2000,
    fallbackTtlMs: 7 * DAY,
    note: "Подложка для поиска места. Политика OSM запрещает сохранение области и prefetch.",
    tileUrl: (z, x, y) => `https://tile.openstreetmap.org/${z}/${x}/${y}.png`,
  },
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
    coverage: "global",
    minIntervalMs: 280,
    dailyBudget: 220,
    fallbackTtlMs: 30 * DAY,
    note: "Глобальная мозаика, масштаб до 8. Данные CC0, нужна атрибуция NASA.",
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
    coverage: "global",
    minIntervalMs: 280,
    dailyBudget: 220,
    fallbackTtlMs: DAY,
    note: "Ежедневная съёмка, масштаб до 9. Зимой и в облачность кадр может быть светлым.",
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
    coverage: "global",
    minIntervalMs: 280,
    dailyBudget: 220,
    fallbackTtlMs: 30 * DAY,
    note: "Годовая мозаика Landsat, масштаб до 12. Основной глобальный слой сохранения.",
    tileUrl: (z, x, y) =>
      `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/Landsat_WELD_CorrectedReflectance_TrueColor_Global_Annual/default/default/GoogleMapsCompatible_Level12/${z}/${y}/${x}.jpg`,
  },
  {
    id: "usgs-imagery",
    title: "USGS Imagery",
    shortTitle: "USGS фото",
    attribution: "USDA, USGS The National Map: Orthoimagery",
    attributionUrl: "https://www.usgs.gov/programs/national-geospatial-program/national-map",
    host: "basemap.nationalmap.gov",
    minZoom: 1,
    maxZoom: 16,
    ext: "jpg",
    cacheName: "USGS_Imagery",
    saveAllowed: true,
    coverage: "us",
    minIntervalMs: 320,
    dailyBudget: 120,
    fallbackTtlMs: DAY,
    note: "Ортофото США, масштаб до 16. Вне покрытия сервер отвечает отказом.",
    tileUrl: (z, x, y) =>
      `https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/${z}/${y}/${x}`,
  },
  {
    id: "usgs-topo",
    title: "USGS Topo",
    shortTitle: "USGS топо",
    attribution: "Map services and data available from U.S. Geological Survey, National Geospatial Program",
    attributionUrl: "https://www.usgs.gov/programs/national-geospatial-program/national-map",
    host: "basemap.nationalmap.gov",
    minZoom: 1,
    maxZoom: 16,
    ext: "jpg",
    cacheName: "USGS_Topo",
    saveAllowed: true,
    coverage: "us",
    minIntervalMs: 320,
    dailyBudget: 120,
    fallbackTtlMs: DAY,
    note: "Топокарты США, масштаб до 16. Вне покрытия сервер отвечает отказом.",
    tileUrl: (z, x, y) =>
      `https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/${z}/${y}/${x}`,
  },
];

export const SAVE_SOURCES = SOURCES.filter((source) => source.saveAllowed);

export function sourceById(id: SourceId): TileSource {
  const source = SOURCES.find((item) => item.id === id);
  if (!source) throw new Error(`unknown source ${id}`);
  return source;
}

export function clampZoom(source: TileSource, zoom: number): number {
  return Math.min(source.maxZoom, Math.max(source.minZoom, Math.round(zoom)));
}
