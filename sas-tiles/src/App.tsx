import { useCallback, useMemo, useState } from "react";
import { MapCanvas, type OverlayTile } from "./MapCanvas";
import { fetchArcGisMetadata, getCachedArcGisMetadata, type ArcGisMetadata } from "./lib/arcgis";
import { remainingBudget } from "./lib/budget";
import { downloadBlob, buildExportZip } from "./lib/export-pack";
import { AuthError, LimitError, loadTile } from "./lib/fetch-tile";
import { assertExportAllowed, assertSavePlan, clampRadius, MAX_RADIUS, tilesLabel } from "./lib/limits";
import { stitchMosaic } from "./lib/mosaic";
import {
  PREVIEW_SOURCES,
  SAVE_SOURCES,
  clampZoom,
  hostBudgetRows,
  sourceById,
  type SourceId,
  type TileSource,
} from "./lib/sources";
import { readHostStats } from "./lib/stats";
import {
  MAX_ZOOM,
  MIN_ZOOM,
  clampLat,
  formatCoord,
  lonLatToTile,
  neighborhood,
  parseCoordPair,
  tileCount,
  wrapLon,
} from "./lib/tile-math";

const DEFAULT_LAT = 55.7558;
const DEFAULT_LON = 37.6173;
const GRID_RANGE = { minZoom: MIN_ZOOM, maxZoom: 18 };

type BasemapChoice = "none" | "osm" | "esri-world-imagery";
type SavedTile = { z: number; x: number; y: number; blob: Blob };

export function App() {
  const [lat, setLat] = useState(DEFAULT_LAT);
  const [lon, setLon] = useState(DEFAULT_LON);
  const [latText, setLatText] = useState(String(DEFAULT_LAT));
  const [lonText, setLonText] = useState(String(DEFAULT_LON));
  const [paste, setPaste] = useState("");
  const [zoom, setZoom] = useState(10);
  const [radius, setRadius] = useState(1);
  const [saveId, setSaveId] = useState<SourceId>("gibs-weld");
  const [basemapChoice, setBasemapChoice] = useState<BasemapChoice>("none");
  const [mapShown, setMapShown] = useState(false);
  const [log, setLog] = useState<string[]>([
    "До кнопок страница никуда не ходит. Подложка нужна, чтобы выбрать точку. Тайлы слоя сохранения грузятся отдельно.",
  ]);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState({ done: 0, total: 0 });
  const [saved, setSaved] = useState<SavedTile[]>([]);
  const [savedZoom, setSavedZoom] = useState<number | null>(null);
  const [savedSourceId, setSavedSourceId] = useState<SourceId | null>(null);
  const [mosaicUrl, setMosaicUrl] = useState<string | null>(null);
  const [arcgisMeta, setArcgisMeta] = useState<Record<string, ArcGisMetadata>>({});
  const [budgetTick, setBudgetTick] = useState(0);

  const saveSource = sourceById(saveId);
  const selectedBasemap = basemapChoice === "none" ? null : sourceById(basemapChoice);
  const activeBasemap = mapShown ? selectedBasemap : null;
  const viewRange = zoomRange(activeBasemap ?? selectedBasemap, arcgisMeta);
  const viewZoom = clampZoom(viewRange, zoom);
  const saveZoom = clampZoom(zoomRange(saveSource, arcgisMeta), zoom);
  const plan = useMemo(() => {
    const center = lonLatToTile(lon, lat, saveZoom);
    return neighborhood(center, radius);
  }, [lat, lon, radius, saveZoom]);
  const overlay: OverlayTile[] = useMemo(() => {
    if (savedZoom === null || !savedSourceId) return [];
    return saved.map((tile) => ({ ...tile, z: savedZoom, sourceId: savedSourceId }));
  }, [saved, savedSourceId, savedZoom]);
  const budgetRows = hostBudgetRows();
  const diagnosticSource = selectedBasemap ?? saveSource;
  const diagnosticMeta = diagnosticSource.baseUrl
    ? arcgisMeta[diagnosticSource.id] ?? getCachedArcGisMetadata(diagnosticSource.baseUrl)
    : null;

  const pushLog = useCallback((line: string) => {
    setLog((prev) => [line, ...prev].slice(0, 40));
  }, []);

  const refreshBudget = useCallback(() => {
    setBudgetTick((value) => value + 1);
  }, []);

  const clearSaved = useCallback(() => {
    setSaved([]);
    setSavedZoom(null);
    setSavedSourceId(null);
    setMosaicUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
  }, []);

  const applyPoint = useCallback((nextLat: number, nextLon: number) => {
    const safeLat = clampLat(nextLat);
    const safeLon = wrapLon(nextLon);
    setLat(safeLat);
    setLon(safeLon);
    setLatText(safeLat.toFixed(5));
    setLonText(safeLon.toFixed(5));
  }, []);

  const onViewChange = useCallback(
    (nextLat: number, nextLon: number, nextZoom: number) => {
      applyPoint(nextLat, nextLon);
      setZoom(clampZoom(viewRange, nextZoom));
      clearSaved();
    },
    [applyPoint, clearSaved, viewRange],
  );

  const applyFormPoint = () => {
    const parsedLat = Number(latText.replace(",", "."));
    const parsedLon = Number(lonText.replace(",", "."));
    if (!Number.isFinite(parsedLat) || !Number.isFinite(parsedLon)) {
      pushLog("Широта и долгота должны быть числами.");
      return;
    }
    applyPoint(parsedLat, parsedLon);
    clearSaved();
  };

  const applyPaste = () => {
    const parsed = parseCoordPair(paste);
    if (!parsed) {
      pushLog("Не разобрал координаты. Пример: 55.7558, 37.6173");
      return;
    }
    applyPoint(parsed.lat, parsed.lon);
    clearSaved();
  };

  const ensureArcGisMetadata = async (source: TileSource): Promise<ArcGisMetadata | null> => {
    if (source.serviceType !== "arcgis-mapserver" || !source.baseUrl) return null;
    const cached = arcgisMeta[source.id] ?? getCachedArcGisMetadata(source.baseUrl);
    if (cached) {
      setArcgisMeta((prev) => (prev[source.id] ? prev : { ...prev, [source.id]: cached }));
      return cached;
    }
    pushLog(`Загружаю метаданные ${source.shortTitle}…`);
    const parsed = await fetchArcGisMetadata(source.baseUrl);
    refreshBudget();
    if (!parsed.ok) {
      pushLog(parsed.reason);
      return null;
    }
    setArcgisMeta((prev) => ({ ...prev, [source.id]: parsed.metadata }));
    if (parsed.metadata.skippedLods.length > 0) {
      pushLog(`В метаданных ${source.shortTitle} пропущены уровни LOD: ${parsed.metadata.skippedLods.join(", ")}.`);
    }
    pushLog(
      `${source.shortTitle}: ${parsed.metadata.projectionLabel}, тайлы ${parsed.metadata.tileSize}×${parsed.metadata.tileSize}, масштабы ${parsed.metadata.minZoom}–${parsed.metadata.maxZoom}.`,
    );
    return parsed.metadata;
  };

  const showMap = async () => {
    if (basemapChoice === "none" || !selectedBasemap) {
      pushLog("Выберите подложку OpenStreetMap или Esri World Imagery.");
      return;
    }
    if (selectedBasemap.serviceType === "arcgis-mapserver") {
      const metadata = await ensureArcGisMetadata(selectedBasemap);
      if (!metadata) return;
      setZoom((current) => clampZoom({ minZoom: Math.max(1, metadata.minZoom), maxZoom: metadata.maxZoom }, current));
    }
    setMapShown(true);
    pushLog(`Подложка ${selectedBasemap.shortTitle} включена. Тайлы слоя сохранения по-прежнему ждут своей кнопки.`);
    refreshBudget();
  };

  const changeBasemap = async (next: BasemapChoice) => {
    setBasemapChoice(next);
    const nextSource = next === "none" ? null : sourceById(next);
    if (nextSource?.serviceType === "arcgis-mapserver" && mapShown) {
      const metadata = await ensureArcGisMetadata(nextSource);
      if (!metadata) {
        setMapShown(false);
        return;
      }
      setZoom((current) =>
        clampZoom({ minZoom: Math.max(1, metadata.minZoom), maxZoom: metadata.maxZoom }, current),
      );
    } else {
      setZoom((current) => clampZoom(zoomRange(nextSource, arcgisMeta), current));
    }
    if (next === "none") {
      setMapShown(false);
      pushLog("Подложка выключена. Карта снова локальная сетка.");
    } else if (mapShown && nextSource) {
      pushLog(`Подложка переключена на ${nextSource.shortTitle}. Центр сохранён.`);
    }
    refreshBudget();
  };

  const saveTiles = async () => {
    const problem = assertSavePlan(plan.length, saveSource.capabilities.saveArea);
    if (problem) {
      pushLog(problem);
      return;
    }
    let zoomForSave = saveZoom;
    let tilesToSave = plan;
    if (saveSource.serviceType === "arcgis-mapserver") {
      const metadata = await ensureArcGisMetadata(saveSource);
      if (!metadata) return;
      zoomForSave = clampZoom(
        { minZoom: Math.max(MIN_ZOOM, metadata.minZoom), maxZoom: metadata.maxZoom },
        zoom,
      );
      tilesToSave = neighborhood(lonLatToTile(lon, lat, zoomForSave), radius);
      const metadataProblem = assertSavePlan(tilesToSave.length, saveSource.capabilities.saveArea);
      if (metadataProblem) {
        pushLog(metadataProblem);
        return;
      }
    }
    setBusy(true);
    setProgress({ done: 0, total: tilesToSave.length });
    const collected: SavedTile[] = [];
    try {
      for (const tile of tilesToSave) {
        const result = await loadTile(saveSource, tile);
        refreshBudget();
        if (!result.ok) {
          pushLog(result.reason);
          if (result.stop) break;
          continue;
        }
        collected.push({ ...tile, blob: result.tile.blob });
        pushLog(
          `${result.fromCache ? "кэш" : "сеть"} ${saveSource.shortTitle} ${tile.z}/${tile.x}/${tile.y}`,
        );
        setProgress({ done: collected.length, total: tilesToSave.length });
      }
      setSaved(collected);
      setSavedZoom(zoomForSave);
      setSavedSourceId(saveSource.id);
      if (collected.length > 0) {
        const mosaic = await stitchMosaic(collected.map((item) => ({ tile: item, blob: item.blob })));
        setMosaicUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return URL.createObjectURL(mosaic);
        });
        pushLog(`Сохранено ${collected.length} из ${tilesToSave.length} тайлов.`);
      }
    } catch (error) {
      pushLog(
        error instanceof LimitError || error instanceof AuthError ? error.message : "Сохранение прервано.",
      );
    } finally {
      setBusy(false);
      refreshBudget();
    }
  };

  const exportZip = async () => {
    const denied = assertExportAllowed(saveSource);
    if (denied) {
      pushLog(denied);
      return;
    }
    if (saved.length === 0 || savedZoom === null) return;
    try {
      const zip = await buildExportZip({
        source: saveSource,
        tiles: saved.map((item) => ({ tile: item, blob: item.blob })),
        lat,
        lon,
        zoom: savedZoom,
        radius,
      });
      downloadBlob(zip, `sas-tiles-${saveSource.cacheName}-z${savedZoom}.zip`);
      pushLog("ZIP собран: GeoTIFF тайлов и склейки, файлы привязки .tfw и .prj.");
    } catch (error) {
      pushLog(error instanceof Error ? error.message : "Не удалось собрать ZIP с GeoTIFF.");
    }
  };

  const stats = diagnosticSource ? readHostStats(diagnosticSource.host) : null;
  void budgetTick;

  return (
    <div className="shell">
      <header className="top">
        <div>
          <p className="eyebrow">SAS.Planet · slippy tiles</p>
          <h1>Тайлы местности</h1>
          <p className="lead">
            Сначала точка на сетке или на подложке. Тайлы выбранного слоя сохранения грузятся только после кнопки.
          </p>
        </div>
        <p className="budget">
          Остаток на сегодня:{" "}
          {budgetRows
            .map((row) => `${row.label} ${remainingBudget(row.host, row.dailyBudget)}`)
            .join(" · ")}
        </p>
      </header>

      <main className="layout">
        <section className="panel">
          <label>
            Широта
            <input value={latText} onChange={(event) => setLatText(event.target.value)} inputMode="decimal" />
          </label>
          <label>
            Долгота
            <input value={lonText} onChange={(event) => setLonText(event.target.value)} inputMode="decimal" />
          </label>
          <button type="button" onClick={applyFormPoint}>
            Показать точку
          </button>
          <label>
            Вставить пару
            <input
              value={paste}
              onChange={(event) => setPaste(event.target.value)}
              placeholder="55.7558, 37.6173"
            />
          </label>
          <button type="button" className="ghost" onClick={applyPaste}>
            Разобрать координаты
          </button>

          <label>
            Масштаб {viewZoom}
            <input
              type="range"
              min={viewRange.minZoom}
              max={viewRange.maxZoom}
              value={viewZoom}
              onChange={(event) => {
                setZoom(Number(event.target.value));
                clearSaved();
              }}
            />
          </label>
          <label>
            Радиус {radius} · {tilesLabel(tileCount(radius))}
            <input
              type="range"
              min={0}
              max={MAX_RADIUS}
              value={radius}
              onChange={(event) => {
                setRadius(clampRadius(Number(event.target.value)));
                clearSaved();
              }}
            />
          </label>

          <label>
            Подложка
            <select
              value={basemapChoice}
              onChange={(event) => {
                void changeBasemap(event.target.value as BasemapChoice);
              }}
            >
              <option value="none">Без подложки</option>
              {PREVIEW_SOURCES.map((source) => (
                <option key={source.id} value={source.id}>
                  {source.title}
                </option>
              ))}
            </select>
          </label>
          <button type="button" onClick={() => void showMap()} disabled={mapShown || basemapChoice === "none"}>
            {mapShown ? "Карта на экране" : "Показать карту"}
          </button>
          <p className="note">{selectedBasemap?.note ?? "Без подложки карта остаётся локальной сеткой и не ходит в сеть."}</p>

          <label>
            Слой сохранения
            <select
              value={saveId}
              onChange={(event) => {
                setSaveId(event.target.value as SourceId);
                clearSaved();
              }}
            >
              {SAVE_SOURCES.map((source) => (
                <option key={source.id} value={source.id}>
                  {source.title}
                </option>
              ))}
            </select>
          </label>
          {saveZoom !== zoom ? (
            <p className="note">Для сохранения масштаб слоя ограничен {saveZoom}.</p>
          ) : null}

          <dl className="meta">
            <div>
              <dt>Точка</dt>
              <dd>{formatCoord(lat, lon)}</dd>
            </div>
            <div>
              <dt>Центр тайла</dt>
              <dd>
                {saveZoom}/{lonLatToTile(lon, lat, saveZoom).x}/{lonLatToTile(lon, lat, saveZoom).y}
              </dd>
            </div>
            <div>
              <dt>План</dt>
              <dd>{tilesLabel(plan.length)}</dd>
            </div>
          </dl>

          <div className="actions">
            <button
              type="button"
              className="primary"
              disabled={busy || !saveSource.capabilities.saveArea}
              onClick={() => void saveTiles()}
            >
              {busy ? `Загружаю ${progress.done}/${progress.total}` : `Загрузить ${tilesLabel(plan.length)}`}
            </button>
            <button
              type="button"
              disabled={saved.length === 0 || !saveSource.capabilities.exportFiles}
              onClick={() => void exportZip()}
            >
              Скачать ZIP: SAS.Planet и GeoTIFF
            </button>
            <p className="note">
              В архиве тайлы GeoTIFF в EPSG:3857 и файлы привязки .tfw и .prj, плюс склеенный mosaic.tif.
            </p>
          </div>
          <p className="note">{saveSource.note}</p>
          {mosaicUrl ? <img className="mosaic" src={mosaicUrl} alt="Склейка сохранённых тайлов" /> : null}

          <section className="diag" aria-label="Сведения об источнике">
            <h2>Источник</h2>
            <dl className="meta">
              <div>
                <dt>Название</dt>
                <dd>{diagnosticSource.title}</dd>
              </div>
              <div>
                <dt>Тип</dt>
                <dd>{serviceTypeLabel(diagnosticSource)}</dd>
              </div>
              <div>
                <dt>Хост</dt>
                <dd>{diagnosticSource.host}</dd>
              </div>
              <div>
                <dt>Формат</dt>
                <dd>{diagnosticMeta?.tileFormat ?? diagnosticSource.ext.toUpperCase()}</dd>
              </div>
              <div>
                <dt>Проекция</dt>
                <dd>{diagnosticMeta?.projectionLabel ?? diagnosticSource.projection}</dd>
              </div>
              <div>
                <dt>Тайл</dt>
                <dd>
                  {diagnosticMeta?.tileSize ?? diagnosticSource.tileSize}×
                  {diagnosticMeta?.tileSize ?? diagnosticSource.tileSize}
                </dd>
              </div>
              <div>
                <dt>Масштабы</dt>
                <dd>
                  {diagnosticMeta
                    ? `${Math.max(1, diagnosticMeta.minZoom)}–${diagnosticMeta.maxZoom}`
                    : `${diagnosticSource.minZoom}–${diagnosticSource.maxZoom}`}
                </dd>
              </div>
              <div>
                <dt>Бюджет</dt>
                <dd>{remainingBudget(diagnosticSource.host, diagnosticSource.dailyBudget)}</dd>
              </div>
              <div>
                <dt>Сохранение</dt>
                <dd>{diagnosticSource.capabilities.saveArea ? "доступно" : "выключено"}</dd>
              </div>
              <div>
                <dt>Экспорт</dt>
                <dd>{diagnosticSource.capabilities.exportFiles ? "доступен" : "выключен"}</dd>
              </div>
              <div>
                <dt>Атрибуция</dt>
                <dd>{diagnosticMeta?.copyrightText || diagnosticSource.attribution}</dd>
              </div>
            </dl>
            {stats ? (
              <p className="note">
                Сессия {diagnosticSource.host}: сеть {stats.sent}, успех {stats.success}, кэш {stats.cacheHits}, ошибки{" "}
                {stats.errors}, снято {stats.skipped}.
              </p>
            ) : null}
          </section>
        </section>

        <section className="map-wrap">
          <MapCanvas
            lat={lat}
            lon={lon}
            zoom={viewZoom}
            saveZoom={saveZoom}
            radius={radius}
            basemap={activeBasemap}
            overlay={overlay}
            onViewChange={onViewChange}
            onPick={(nextLat, nextLon) => {
              applyPoint(nextLat, nextLon);
              clearSaved();
            }}
            onBasemapIssue={(message) => {
              pushLog(message);
              refreshBudget();
            }}
            onBasemapActivity={refreshBudget}
          />
          <p className="attrib">
            {activeBasemap ? (
              <a href={activeBasemap.attributionUrl} target="_blank" rel="noreferrer">
                {diagnosticMeta?.copyrightText || activeBasemap.attribution}
              </a>
            ) : (
              "Подложка ещё не загружалась"
            )}
            {saved.length > 0 ? ` · сохранение: ${saveSource.attribution}` : ""}
          </p>
        </section>
      </main>

      <section className="log" aria-live="polite">
        <h2>Журнал</h2>
        <ol>
          {log.map((line, index) => (
            <li key={`${index}-${line}`}>{line}</li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function zoomRange(
  source: TileSource | null,
  metadata: Record<string, ArcGisMetadata>,
): { minZoom: number; maxZoom: number } {
  if (!source) return GRID_RANGE;
  const meta = metadata[source.id];
  if (meta) {
    return {
      minZoom: Math.max(MIN_ZOOM, meta.minZoom),
      maxZoom: Math.min(MAX_ZOOM, meta.maxZoom),
    };
  }
  return { minZoom: source.minZoom, maxZoom: source.maxZoom };
}

function serviceTypeLabel(source: TileSource): string {
  if (source.serviceType === "arcgis-mapserver") return "ArcGIS MapServer";
  if (source.serviceType === "wmts") return "WMTS";
  return "XYZ";
}
