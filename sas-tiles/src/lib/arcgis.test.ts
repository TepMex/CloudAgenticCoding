import { describe, expect, test } from "bun:test";
import {
  buildArcGisTileUrl,
  clearArcGisMetadataCache,
  fetchArcGisMetadata,
  normalizeArcGisUrl,
  parseArcGisMetadata,
} from "./arcgis";
import { expectedLodResolution } from "./arcgis";

const BASE = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer";

function lods(levels: number[]) {
  return levels.map((level) => ({
    level,
    resolution: expectedLodResolution(level),
    scale: 1,
  }));
}

function validMetadata(overrides: Record<string, unknown> = {}) {
  return {
    serviceDescription: "World Imagery",
    copyrightText: "Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community",
    singleFusedMapCache: true,
    minScale: 0,
    maxScale: 0,
    exportTilesAllowed: false,
    fullExtent: {
      xmin: -20037508.34,
      ymin: -20037508.34,
      xmax: 20037508.34,
      ymax: 20037508.34,
      spatialReference: { wkid: 102100, latestWkid: 3857 },
    },
    tileInfo: {
      rows: 256,
      cols: 256,
      format: "JPEG",
      origin: { x: -20037508.342787, y: 20037508.342787 },
      spatialReference: { wkid: 102100, latestWkid: 3857 },
      lods: lods([0, 1, 2, 3]),
    },
    ...overrides,
  };
}

describe("ArcGIS adapter", () => {
  test("builds tile URL in Z/Y/X order", () => {
    expect(buildArcGisTileUrl(BASE, 14, 9908, 5135)).toBe(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/14/5135/9908",
    );
  });

  test("normalizes trailing slash without a double slash", () => {
    expect(normalizeArcGisUrl(`${BASE}/`)).toBe(BASE);
    expect(buildArcGisTileUrl(`${BASE}/`, 14, 9908, 5135)).toBe(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/14/5135/9908",
    );
    expect(buildArcGisTileUrl(`${BASE}/`, 14, 9908, 5135).includes("//tile")).toBe(false);
  });

  test("parses compatible metadata with WKID 102100", () => {
    const parsed = parseArcGisMetadata(validMetadata());
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) return;
    expect(parsed.metadata.minZoom).toBe(0);
    expect(parsed.metadata.maxZoom).toBe(3);
    expect(parsed.metadata.tileFormat).toBe("JPEG");
    expect(parsed.metadata.exportTilesAllowed).toBe(false);
    expect(parsed.metadata.copyrightText).toContain("Esri");
  });

  test("accepts WKID 3857", () => {
    const parsed = parseArcGisMetadata(
      validMetadata({
        tileInfo: {
          rows: 256,
          cols: 256,
          format: "PNG",
          origin: { x: -20037508.342787, y: 20037508.342787 },
          spatialReference: { wkid: 3857 },
          lods: lods([1, 2]),
        },
      }),
    );
    expect(parsed.ok).toBe(true);
  });

  test("rejects incompatible projection", () => {
    const parsed = parseArcGisMetadata(
      validMetadata({
        tileInfo: {
          rows: 256,
          cols: 256,
          format: "JPEG",
          origin: { x: -20037508.342787, y: 20037508.342787 },
          spatialReference: { wkid: 4326 },
          lods: lods([1, 2]),
        },
      }),
    );
    expect(parsed.ok).toBe(false);
    if (parsed.ok) return;
    expect(parsed.reason).toContain("проекция");
  });

  test("rejects incompatible tile grid", () => {
    const parsed = parseArcGisMetadata(
      validMetadata({
        tileInfo: {
          rows: 512,
          cols: 512,
          format: "JPEG",
          origin: { x: -20037508.342787, y: 20037508.342787 },
          spatialReference: { wkid: 3857 },
          lods: lods([1, 2]),
        },
      }),
    );
    expect(parsed.ok).toBe(false);
    if (parsed.ok) return;
    expect(parsed.reason).toContain("256");
  });

  test("rejects missing tileInfo", () => {
    const parsed = parseArcGisMetadata({ singleFusedMapCache: true });
    expect(parsed.ok).toBe(false);
    if (parsed.ok) return;
    expect(parsed.reason).toContain("tileInfo");
  });

  test("reports skipped LOD levels", () => {
    const parsed = parseArcGisMetadata(
      validMetadata({
        tileInfo: {
          rows: 256,
          cols: 256,
          format: "JPEG",
          origin: { x: -20037508.342787, y: 20037508.342787 },
          spatialReference: { wkid: 102100, latestWkid: 3857 },
          lods: lods([1, 2, 4]),
        },
      }),
    );
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) return;
    expect(parsed.metadata.skippedLods).toEqual([3]);
  });

  test("fetchArcGisMetadata uses mock fetch and caches the result", async () => {
    clearArcGisMetadataCache();
    let calls = 0;
    const fetchImpl: typeof fetch = async (input) => {
      calls += 1;
      expect(String(input)).toBe(`${BASE}?f=json`);
      return new Response(JSON.stringify(validMetadata()), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    };
    const first = await fetchArcGisMetadata(`${BASE}/`, { fetchImpl });
    const second = await fetchArcGisMetadata(BASE, { fetchImpl });
    expect(first.ok).toBe(true);
    expect(second.ok).toBe(true);
    expect(calls).toBe(1);
  });
});
