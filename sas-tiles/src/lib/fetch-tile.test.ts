import { afterEach, beforeEach, describe, expect, test } from "bun:test";
import { remainingBudget } from "./budget";
import type { CachedTile } from "./cache";
import { loadTile, resetInflightTiles, setTileCacheAdapter } from "./fetch-tile";
import { clearMemoryTiles } from "./memory-cache";
import { tileKey } from "./sas-path";
import { createArcGisSource, sourceById, type TileSource } from "./sources";
import { resetHostStats } from "./stats";
import { BasemapGeneration, tileViewKey } from "./tile-view";
import { buildExportZip } from "./export-pack";

const memoryStore = new Map<string, string>();
const disk = new Map<string, CachedTile>();

function installBrowserStubs() {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: {
      getItem: (key: string) => memoryStore.get(key) ?? null,
      setItem: (key: string, value: string) => {
        memoryStore.set(key, value);
      },
      removeItem: (key: string) => {
        memoryStore.delete(key);
      },
      clear: () => memoryStore.clear(),
      key: () => null,
      length: 0,
    },
  });
  globalThis.createImageBitmap = (async () =>
    ({
      width: 256,
      height: 256,
      close() {},
    })) as typeof createImageBitmap;
}

function png256(): Uint8Array {
  const ihdr = new Uint8Array(13);
  const view = new DataView(ihdr.buffer);
  view.setUint32(0, 256);
  view.setUint32(4, 256);
  ihdr[8] = 8;
  ihdr[9] = 2;
  const chunk = (type: string, data: Uint8Array) => {
    const out = new Uint8Array(12 + data.length);
    const chunkView = new DataView(out.buffer);
    chunkView.setUint32(0, data.length);
    out.set(new TextEncoder().encode(type), 4);
    out.set(data, 8);
    return out;
  };
  const signature = Uint8Array.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  const parts = [signature, chunk("IHDR", ihdr), chunk("IEND", new Uint8Array())];
  const total = parts.reduce((sum, part) => sum + part.length, 0);
  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const part of parts) {
    bytes.set(part, offset);
    offset += part.length;
  }
  return bytes;
}

function jpeg256(): Uint8Array {
  return Uint8Array.from([
    0xff, 0xd8, 0xff, 0xc0, 0x00, 0x11, 0x08, 0x01, 0x00, 0x01, 0x00, 0x03, 0x01, 0x22, 0x00, 0x02, 0x11, 0x01,
    0x03, 0x11, 0x01, 0xff, 0xd9,
  ]);
}

function testSource(overrides: Partial<TileSource> & Pick<TileSource, "id" | "host">): TileSource {
  return {
    title: "Test",
    shortTitle: "Test",
    attribution: "Test",
    attributionUrl: "https://example.test",
    minZoom: 1,
    maxZoom: 18,
    ext: "png",
    cacheName: "Test",
    saveAllowed: true,
    capabilities: { preview: true, persistentCache: true, saveArea: true, exportFiles: true },
    coverage: "global",
    minIntervalMs: 0,
    dailyBudget: 50,
    fallbackTtlMs: 60_000,
    note: "",
    serviceType: "xyz",
    projection: "EPSG:3857",
    tileSize: 256,
    tileUrl: (z, x, y) => `https://${overrides.host}/${z}/${x}/${y}.png`,
    ...overrides,
  };
}

beforeEach(() => {
  installBrowserStubs();
  memoryStore.clear();
  disk.clear();
  clearMemoryTiles();
  resetHostStats();
  resetInflightTiles();
  setTileCacheAdapter({
    read: async (sourceId, tile) => disk.get(tileKey(sourceId, tile)) ?? null,
    write: async (record) => {
      disk.set(record.key, record);
    },
  });
});

afterEach(() => {
  setTileCacheAdapter(null);
});

describe("tile fetch validation and budgets", () => {
  test("HTTP 200 JSON error is rejected", async () => {
    const source = testSource({ id: "osm", host: "json.example" });
    globalThis.fetch = (async () =>
      new Response(JSON.stringify({ error: { code: 404, message: "Tile not found" } }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })) as typeof fetch;
    const result = await loadTile(source, { z: 2, x: 1, y: 1 });
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.reason).toContain("JSON");
    expect(disk.size).toBe(0);
  });

  test("HTTP 200 HTML larger than 64 bytes is rejected", async () => {
    const source = testSource({ id: "osm", host: "html.example" });
    const html = `<!DOCTYPE html><html><body>${"missing tile ".repeat(20)}</body></html>`;
    expect(html.length).toBeGreaterThan(64);
    globalThis.fetch = (async () =>
      new Response(html, { status: 200, headers: { "Content-Type": "text/html" } })) as typeof fetch;
    const result = await loadTile(source, { z: 2, x: 1, y: 1 });
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.reason.toLowerCase()).toContain("html");
  });

  test("accepts valid PNG and JPEG tiles", async () => {
    const pngSource = testSource({ id: "osm", host: "png.example" });
    globalThis.fetch = (async () =>
      new Response(png256(), { status: 200, headers: { "Content-Type": "image/png" } })) as typeof fetch;
    const png = await loadTile(pngSource, { z: 3, x: 1, y: 2 });
    expect(png.ok).toBe(true);

    const jpegSource = testSource({
      id: "gibs-weld",
      host: "jpeg.example",
      ext: "jpg",
      tileUrl: (z, x, y) => `https://jpeg.example/${z}/${y}/${x}`,
    });
    globalThis.fetch = (async () =>
      new Response(jpeg256(), { status: 200, headers: { "Content-Type": "image/jpeg" } })) as typeof fetch;
    const jpeg = await loadTile(jpegSource, { z: 3, x: 1, y: 2 });
    expect(jpeg.ok).toBe(true);
  });

  test("rejects a corrupt image", async () => {
    const source = testSource({ id: "osm", host: "corrupt.example" });
    globalThis.fetch = (async () =>
      new Response(Uint8Array.from([0xff, 0xd8, 0xff, 0x00, 0x01, 0x02]), {
        status: 200,
        headers: { "Content-Type": "image/jpeg" },
      })) as typeof fetch;
    const result = await loadTile(source, { z: 2, x: 1, y: 1 });
    expect(result.ok).toBe(false);
    expect(disk.size).toBe(0);
  });

  test("HTTP 404 consumes daily budget", async () => {
    const source = testSource({ id: "usgs-imagery", host: "missing.example", dailyBudget: 10 });
    globalThis.fetch = (async () => new Response("nope", { status: 404 })) as typeof fetch;
    expect(remainingBudget(source.host, source.dailyBudget)).toBe(10);
    const result = await loadTile(source, { z: 4, x: 2, y: 2 });
    expect(result.ok).toBe(false);
    expect(remainingBudget(source.host, source.dailyBudget)).toBe(9);
  });

  test("cache hit does not consume budget", async () => {
    const source = testSource({ id: "gibs-weld", host: "cache.example", dailyBudget: 10 });
    const tile = { z: 5, x: 3, y: 4 };
    disk.set(tileKey(source.id, tile), {
      key: tileKey(source.id, tile),
      sourceId: source.id,
      z: tile.z,
      x: tile.x,
      y: tile.y,
      blob: new Blob([png256()], { type: "image/png" }),
      contentType: "image/png",
      savedAt: Date.now(),
      expiresAt: Date.now() + 60_000,
    });
    let fetches = 0;
    globalThis.fetch = (async () => {
      fetches += 1;
      return new Response(png256(), { status: 200, headers: { "Content-Type": "image/png" } });
    }) as typeof fetch;
    const result = await loadTile(source, tile);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.fromCache).toBe(true);
    expect(fetches).toBe(0);
    expect(remainingBudget(source.host, source.dailyBudget)).toBe(10);
  });

  test("source without persistent cache does not write IndexedDB", async () => {
    const source = sourceById("esri-world-imagery");
    const fast = {
      ...source,
      minIntervalMs: 0,
      host: "esri-preview.example",
      capabilities: { ...source.capabilities, persistentCache: false },
    };
    globalThis.fetch = (async () =>
      new Response(jpeg256(), { status: 200, headers: { "Content-Type": "image/jpeg" } })) as typeof fetch;
    const result = await loadTile(fast, { z: 4, x: 8, y: 5 });
    expect(result.ok).toBe(true);
    expect(disk.size).toBe(0);
  });

  test("Esri World Imagery writes IndexedDB when persistent cache is enabled", async () => {
    const source = sourceById("esri-world-imagery");
    const fast = { ...source, minIntervalMs: 0, host: "esri-cache.example" };
    globalThis.fetch = (async () =>
      new Response(jpeg256(), { status: 200, headers: { "Content-Type": "image/jpeg" } })) as typeof fetch;
    const result = await loadTile(fast, { z: 4, x: 8, y: 5 });
    expect(result.ok).toBe(true);
    expect(source.capabilities.persistentCache).toBe(true);
    expect(disk.size).toBe(1);
  });

  test("OSM cannot be exported", async () => {
    const source = sourceById("osm");
    await expect(
      buildExportZip({
        source,
        tiles: [{ tile: { z: 1, x: 0, y: 0 }, blob: new Blob([png256()]) }],
        lat: 0,
        lon: 0,
        zoom: 1,
        radius: 0,
      }),
    ).rejects.toThrow("Экспорт");
  });

  test("Esri World Imagery export is allowed by source capabilities", () => {
    const source = sourceById("esri-world-imagery");
    expect(source.capabilities.exportFiles).toBe(true);
    expect(source.capabilities.saveArea).toBe(true);
  });

  test("cache keys stay independent across sources", async () => {
    const osm = testSource({ id: "osm", host: "shared-a.example" });
    const other = testSource({ id: "gibs-weld", host: "shared-b.example" });
    const tile = { z: 6, x: 10, y: 11 };
    disk.set(tileKey(osm.id, tile), {
      key: tileKey(osm.id, tile),
      sourceId: osm.id,
      z: tile.z,
      x: tile.x,
      y: tile.y,
      blob: new Blob([png256()], { type: "image/png" }),
      contentType: "image/png",
      savedAt: Date.now(),
      expiresAt: Date.now() + 60_000,
    });
    globalThis.fetch = (async () =>
      new Response(png256(), { status: 200, headers: { "Content-Type": "image/png" } })) as typeof fetch;
    const hit = await loadTile(osm, tile);
    const miss = await loadTile(other, tile);
    expect(hit.ok && hit.fromCache).toBe(true);
    expect(miss.ok && !miss.fromCache).toBe(true);
    expect(tileViewKey("osm", tile)).not.toBe(tileViewKey("esri-world-imagery", tile));
  });

  test("switching basemap marks in-flight generation stale", () => {
    const session = new BasemapGeneration();
    const first = session.begin("osm");
    expect(session.isCurrent(first, "osm")).toBe(true);
    const second = session.begin("esri-world-imagery");
    expect(session.isCurrent(first, "osm")).toBe(false);
    expect(session.isCurrent(second, "esri-world-imagery")).toBe(true);
  });

  test("Esri tile URL keeps ArcGIS Z/Y/X order", () => {
    const source = createArcGisSource({
      id: "esri-world-imagery",
      title: "Esri World Imagery",
      shortTitle: "Esri",
      attribution: "Esri",
      attributionUrl: "https://example.test",
      host: "server.arcgisonline.com",
      baseUrl: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/",
      minZoom: 1,
      maxZoom: 19,
      ext: "jpg",
      cacheName: "Esri_World_Imagery",
      capabilities: { preview: true, persistentCache: true, saveArea: true, exportFiles: true },
      coverage: "global",
      minIntervalMs: 280,
      dailyBudget: 500,
      fallbackTtlMs: 1000,
      note: "",
    });
    expect(source.tileUrl(14, 9908, 5135)).toBe(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/14/5135/9908",
    );
  });
});
