import { useCallback, useMemo, useState } from "react";
import { MapCanvas, type OverlayTile } from "./MapCanvas";
import { remainingBudget } from "./lib/budget";
import { downloadBlob, buildExportZip } from "./lib/export-pack";
import { LimitError, loadTile } from "./lib/fetch-tile";
import { assertSavePlan, clampRadius, MAX_RADIUS, tilesLabel } from "./lib/limits";
import { stitchMosaic } from "./lib/mosaic";
import {
  SAVE_SOURCES,
  clampZoom,
  sourceById,
  type SourceId,
} from "./lib/sources";
import {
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
const OSM = sourceById("osm");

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
  const [osmEnabled, setOsmEnabled] = useState(false);
  const [log, setLog] = useState<string[]>([
    "До кнопок страница никуда не ходит. OSM нужен, чтобы выбрать точку. Тайлы слоя грузятся отдельно.",
  ]);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState({ done: 0, total: 0 });
  const [saved, setSaved] = useState<SavedTile[]>([]);
  const [savedZoom, setSavedZoom] = useState<number | null>(null);
  const [mosaicUrl, setMosaicUrl] = useState<string | null>(null);

  const saveSource = sourceById(saveId);
  const saveZoom = clampZoom(saveSource, zoom);
  const plan = useMemo(() => {
    const center = lonLatToTile(lon, lat, saveZoom);
    return neighborhood(center, radius);
  }, [lat, lon, radius, saveZoom]);
  const overlay: OverlayTile[] = useMemo(() => {
    if (savedZoom === null) return [];
    return saved.map((tile) => ({ ...tile, z: savedZoom }));
  }, [saved, savedZoom]);

  const pushLog = useCallback((line: string) => {
    setLog((prev) => [line, ...prev].slice(0, 40));
  }, []);

  const clearSaved = useCallback(() => {
    setSaved([]);
    setSavedZoom(null);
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
      setZoom(clampZoom(OSM, nextZoom));
      clearSaved();
    },
    [applyPoint, clearSaved],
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

  const showOsm = () => {
    setOsmEnabled(true);
    pushLog("Подложка OSM включена. Тайлы слоя сохранения по-прежнему ждут своей кнопки.");
  };

  const saveTiles = async () => {
    const problem = assertSavePlan(plan.length, saveSource.saveAllowed);
    if (problem) {
      pushLog(problem);
      return;
    }
    setBusy(true);
    setProgress({ done: 0, total: plan.length });
    const collected: SavedTile[] = [];
    try {
      for (const tile of plan) {
        const result = await loadTile(saveSource, tile);
        if (!result.ok) {
          pushLog(result.reason);
          continue;
        }
        collected.push({ ...tile, blob: result.tile.blob });
        pushLog(
          `${result.fromCache ? "кэш" : "сеть"} ${saveSource.shortTitle} ${tile.z}/${tile.x}/${tile.y}`,
        );
        setProgress({ done: collected.length, total: plan.length });
      }
      setSaved(collected);
      setSavedZoom(saveZoom);
      if (collected.length > 0) {
        const mosaic = await stitchMosaic(collected.map((item) => ({ tile: item, blob: item.blob })));
        setMosaicUrl((prev) => {
          if (prev) URL.revokeObjectURL(prev);
          return URL.createObjectURL(mosaic);
        });
        pushLog(`Сохранено ${collected.length} из ${plan.length} тайлов.`);
      }
    } catch (error) {
      pushLog(error instanceof LimitError ? error.message : "Сохранение прервано.");
    } finally {
      setBusy(false);
    }
  };

  const exportZip = async () => {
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
    } catch {
      pushLog("Не удалось собрать ZIP с GeoTIFF.");
    }
  };

  return (
    <div className="shell">
      <header className="top">
        <div>
          <p className="eyebrow">SAS.Planet · slippy tiles</p>
          <h1>Тайлы местности</h1>
          <p className="lead">
            Сначала точка на сетке или на OSM. Тайлы выбранного слоя грузятся только после кнопки.
          </p>
        </div>
        <p className="budget">
          Остаток на сегодня: OSM {remainingBudget("tile.openstreetmap.org", OSM.dailyBudget)} ·
          GIBS {remainingBudget("gibs.earthdata.nasa.gov", sourceById("gibs-weld").dailyBudget)} · USGS{" "}
          {remainingBudget("basemap.nationalmap.gov", sourceById("usgs-imagery").dailyBudget)}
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
            Масштаб {zoom}
            <input
              type="range"
              min={OSM.minZoom}
              max={OSM.maxZoom}
              value={Math.min(zoom, OSM.maxZoom)}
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

          <button type="button" onClick={showOsm} disabled={osmEnabled}>
            {osmEnabled ? "OSM на карте" : "Показать OSM"}
          </button>
          <p className="note">{OSM.note}</p>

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
            <button type="button" className="primary" disabled={busy} onClick={() => void saveTiles()}>
              {busy ? `Загружаю ${progress.done}/${progress.total}` : `Загрузить ${tilesLabel(plan.length)}`}
            </button>
            <button type="button" disabled={saved.length === 0} onClick={() => void exportZip()}>
              Скачать ZIP: SAS.Planet и GeoTIFF
            </button>
            <p className="note">
              В архиве тайлы GeoTIFF в EPSG:3857 и файлы привязки .tfw и .prj, плюс склеенный mosaic.tif.
            </p>
          </div>
          <p className="note">{saveSource.note}</p>
          {mosaicUrl ? <img className="mosaic" src={mosaicUrl} alt="Склейка сохранённых тайлов" /> : null}
        </section>

        <section className="map-wrap">
          <MapCanvas
            lat={lat}
            lon={lon}
            zoom={clampZoom(OSM, zoom)}
            saveZoom={saveZoom}
            radius={radius}
            osmEnabled={osmEnabled}
            overlay={overlay}
            onViewChange={onViewChange}
            onPick={(nextLat, nextLon) => {
              applyPoint(nextLat, nextLon);
              clearSaved();
            }}
          />
          <p className="attrib">
            {osmEnabled ? (
              <a href={OSM.attributionUrl} target="_blank" rel="noreferrer">
                {OSM.attribution}
              </a>
            ) : (
              "OSM ещё не загружался"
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
