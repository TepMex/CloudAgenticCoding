import { tileKey } from "./sas-path";
import type { TileCoord } from "./tile-math";

const DB_NAME = "sas-tiles";
const STORE = "tiles";
const DB_VERSION = 1;

export type CachedTile = {
  key: string;
  sourceId: string;
  z: number;
  x: number;
  y: number;
  blob: Blob;
  contentType: string;
  savedAt: number;
  expiresAt: number;
};

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(STORE)) {
        db.createObjectStore(STORE, { keyPath: "key" });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("IndexedDB open failed"));
  });
}

function requestToPromise<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("IndexedDB request failed"));
  });
}

export async function readCachedTile(sourceId: string, tile: TileCoord): Promise<CachedTile | null> {
  const db = await openDb();
  try {
    const tx = db.transaction(STORE, "readonly");
    const record = await requestToPromise(tx.objectStore(STORE).get(tileKey(sourceId, tile)));
    if (!record) return null;
    const cached = record as CachedTile;
    if (cached.expiresAt <= Date.now()) return null;
    return cached;
  } finally {
    db.close();
  }
}

export async function writeCachedTile(record: CachedTile): Promise<void> {
  const db = await openDb();
  try {
    const tx = db.transaction(STORE, "readwrite");
    await requestToPromise(tx.objectStore(STORE).put(record));
  } finally {
    db.close();
  }
}

export async function readCachedTiles(
  sourceId: string,
  tiles: TileCoord[],
): Promise<Map<string, CachedTile>> {
  const found = new Map<string, CachedTile>();
  for (const tile of tiles) {
    const cached = await readCachedTile(sourceId, tile);
    if (cached) found.set(tileKey(sourceId, tile), cached);
  }
  return found;
}
