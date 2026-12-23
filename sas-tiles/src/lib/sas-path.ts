import type { TileCoord } from "./tile-math";

export function sasCachePath(cacheName: string, tile: TileCoord, ext: string): string {
  const folderZ = tile.z + 1;
  const xBand = Math.floor(tile.x / 1024);
  const yBand = Math.floor(tile.y / 1024);
  const suffix = ext.startsWith(".") ? ext : `.${ext}`;
  return `cache/${cacheName}/z${folderZ}/${xBand}/x${tile.x}/${yBand}/y${tile.y}${suffix}`;
}

export function xyzPath(tile: TileCoord, ext: string): string {
  const suffix = ext.startsWith(".") ? ext : `.${ext}`;
  return `xyz/${tile.z}/${tile.x}/${tile.y}${suffix}`;
}

export function geotiffTileBase(tile: TileCoord): string {
  return `geotiff/${tile.z}/${tile.x}/${tile.y}`;
}

export function tileKey(sourceId: string, tile: TileCoord): string {
  return `${sourceId}/${tile.z}/${tile.x}/${tile.y}`;
}
