import { tileKey } from "./sas-path";
import type { CachedTile } from "./cache";
import type { TileCoord } from "./tile-math";

export const MAX_MEMORY_TILES = 192;

const memory = new Map<string, CachedTile>();

export function readMemoryTile(sourceId: string, tile: TileCoord): CachedTile | null {
  const key = tileKey(sourceId, tile);
  const cached = memory.get(key);
  if (!cached) return null;
  if (cached.expiresAt <= Date.now()) {
    memory.delete(key);
    return null;
  }
  memory.delete(key);
  memory.set(key, cached);
  return cached;
}

export function writeMemoryTile(record: CachedTile): void {
  if (memory.has(record.key)) memory.delete(record.key);
  memory.set(record.key, record);
  evictMemoryTiles();
}

export function evictMemoryTiles(limit = MAX_MEMORY_TILES): void {
  while (memory.size > limit) {
    const oldest = memory.keys().next().value;
    if (oldest === undefined) break;
    memory.delete(oldest);
  }
}

export function clearMemoryTiles(sourceId?: string): void {
  if (!sourceId) {
    memory.clear();
    return;
  }
  for (const key of [...memory.keys()]) {
    if (key.startsWith(`${sourceId}/`)) memory.delete(key);
  }
}

export function memoryTileCount(): number {
  return memory.size;
}
