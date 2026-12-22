import { useCallback, useMemo, useState } from "react";
import { MapCanvas } from "./MapCanvas";
import { remainingBudget } from "./lib/budget";
import { downloadBlob, buildExportZip } from "./lib/export-pack";
import { LimitError, loadTile } from "./lib/fetch-tile";
import { assertSavePlan, clampRadius, MAX_RADIUS, tilesLabel } from "./lib/limits";
import { stitchMosaic } from "./lib/mosaic";
import {
  SAVE_SOURCES,
  SOURCES,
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

const DEFAULT_LAT = 54.9885;
const DEFAULT_LON = 73.3242;

type SavedTile = { z: number; x: number; y: number; blob: Blob };

export function App() {
  const [lat, setLat] = useState(DEFAULT_LAT);
  const [lon, setLon] = useState(DEFAULT_LON);
  const [latText, setLatText] = useState(String(DEFAULT_LAT));
  const [lonText, setLonText] = useState(String(DEFAULT_LON));
  const [paste, setPaste] = useState("");
  const [zoom, setZoom] = useState(10);
  const [radius, setRadius] = useState(1);
  const [viewId, setViewId] = useState<SourceId>("osm");
  const [saveId, setSaveId] = useState<SourceId>("gibs-weld");
  const [log, setLog] = useState<string[]>([
    "Карта OSM только показывает место. Сохранение идёт в выбранный открытый слой.",
  ]);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState({ done: 0, total: 0 });
  const [saved, setSaved] = useState<SavedTile[]>([]);
  const [mosaicUrl, setMosaicUrl] = useState<string | null>(null);

  const viewSource = sourceById(viewId);
  const saveSource = sourceById(saveId);
  const saveZoom = clampZoom(saveSource, zoom);
  const plan = useMemo(() => {
    const center = lonLatToTile(lon, lat, saveZoom);
    return neighborhood(center, radius);
  }, [lat, lon, radius, saveZoom]);

  const pushLog = useCallback((line: string) => {
    setLog((prev) => [line, ...prev].slice(0, 40));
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
      setZoom(clampZoom(viewSource, nextZoom));
    },
    [applyPoint, viewSource],
  );

  const applyFormPoint = () => {
    const parsedLat = Number(latText.replace(",", "."));
    const parsedLon = Number(lonText.replace(",", "."));
    if (!Number.isFinite(parsedLat) || !Number.isFinite(parsedLon)) {
      pushLog("Широта и долгота должны быть числами.");
      return;
    }
    applyPoint(parsedLat, parsedLon);
  };

  const applyPaste = () => {
    const parsed = parseCoordPair(paste);
    if (!parsed) {
      pushLog("Не разобрал координаты. Пример: 54.9885, 73.3242");
      return;
    }
    applyPoint(parsed.lat, parsed.lon);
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
    if (saved.length === 0) return;
    const mosaic = mosaicUrl ? await fetch(mosaicUrl).then((response) => response.blob()) : null;
    const zip = await buildExportZip({
      source: saveSource,
      tiles: saved.map((item) => ({ tile: item, blob: item.blob })),
      mosaic,
      lat,
      lon,
      zoom: saveZoom,
      radius,
    });
    downloadBlob(zip, `sas-tiles-${saveSource.cacheName}-z${saveZoom}.zip`);
  };

  return (
    <div className="shell">
      <header className="top">
        <div>
          <p className="eyebrow">SAS.Planet · slippy tiles</p>
          <h1>Тайлы местности</h1>
          <p className="lead">
            Точка и масштаб задают маленький квадрат. Сохраняются только слои с открытыми правилами
            загрузки.
          </p>
        </div>
        <p className="budget">
          Остаток на сегодня: OSM {remainingBudget("tile.openstreetmap.org", sourceById("osm").dailyBudget)} ·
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
              placeholder="54.9885, 73.3242"
            />
          </label>
          <button type="button" className="ghost" onClick={applyPaste}>
            Разобрать координаты
          </button>

          <label>
            Масштаб {zoom}
            <input
              type="range"
              min={viewSource.minZoom}
              max={viewSource.maxZoom}
              value={Math.min(zoom, viewSource.maxZoom)}
              onChange={(event) => setZoom(Number(event.target.value))}
            />
          </label>
          <label>
            Радиус {radius} · {tilesLabel(tileCount(radius))}
            <input
              type="range"
              min={0}
              max={MAX_RADIUS}
              value={radius}
              onChange={(event) => setRadius(clampRadius(Number(event.target.value)))}
            />
          </label>

          <label>
            Слой карты
            <select value={viewId} onChange={(event) => setViewId(event.target.value as SourceId)}>
              {SOURCES.map((source) => (
                <option key={source.id} value={source.id}>
                  {source.title}
                </option>
              ))}
            </select>
          </label>
          <p className="note">{viewSource.note}</p>

          <label>
            Слой сохранения
            <select value={saveId} onChange={(event) => setSaveId(event.target.value as SourceId)}>
              {SAVE_SOURCES.map((source) => (
                <option key={source.id} value={source.id}>
                  {source.title}
                </option>
              ))}
            </select>
          </label>
          {saveSource.id === viewSource.id ? null : <p className="note">{saveSource.note}</p>}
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

          <button type="button" className="primary" disabled={busy} onClick={() => void saveTiles()}>
            {busy ? `Сохраняю ${progress.done}/${progress.total}` : `Сохранить ${tilesLabel(plan.length)}`}
          </button>
          <button type="button" disabled={saved.length === 0} onClick={() => void exportZip()}>
            Скачать ZIP для SAS.Planet
          </button>
          {mosaicUrl ? <img className="mosaic" src={mosaicUrl} alt="Склейка сохранённых тайлов" /> : null}
        </section>

        <section className="map-wrap">
          <MapCanvas
            lat={lat}
            lon={lon}
            zoom={clampZoom(viewSource, zoom)}
            saveZoom={saveZoom}
            radius={radius}
            source={viewSource}
            onViewChange={onViewChange}
            onPick={applyPoint}
          />
          <p className="attrib">
            <a href={viewSource.attributionUrl} target="_blank" rel="noreferrer">
              {viewSource.attribution}
            </a>
            {viewSource.id !== saveSource.id ? ` · сохранение: ${saveSource.attribution}` : ""}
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
