import { sasCachePath, xyzPath } from "./sas-path";
import type { TileSource } from "./sources";
import type { TileCoord } from "./tile-math";
import { buildZip, type ZipEntry } from "./zip";

export async function blobToBytes(blob: Blob): Promise<Uint8Array> {
  return new Uint8Array(await blob.arrayBuffer());
}

export async function buildExportZip(options: {
  source: TileSource;
  tiles: { tile: TileCoord; blob: Blob }[];
  mosaic: Blob | null;
  lat: number;
  lon: number;
  zoom: number;
  radius: number;
}): Promise<Blob> {
  const entries: ZipEntry[] = [];
  for (const item of options.tiles) {
    const data = await blobToBytes(item.blob);
    entries.push({ path: sasCachePath(options.source.cacheName, item.tile, options.source.ext), data });
    entries.push({ path: xyzPath(item.tile, options.source.ext), data });
  }
  if (options.mosaic) {
    entries.push({ path: "mosaic.png", data: await blobToBytes(options.mosaic) });
  }
  const note = [
    "sas-tiles export",
    `source: ${options.source.title}`,
    `attribution: ${options.source.attribution}`,
    `point: ${options.lat}, ${options.lon}`,
    `zoom: ${options.zoom}`,
    `radius: ${options.radius}`,
    `tiles: ${options.tiles.length}`,
    "",
    "SAS.Planet CacheType 2:",
    `cache/${options.source.cacheName}/z{z+1}/{x/1024}/x{x}/{y/1024}/y{y}.${options.source.ext}`,
    "Скопируйте папку cache в каталог кэша SAS.Planet и откройте слой с тем же NameInCache.",
    "",
    "XYZ: xyz/{z}/{x}/{y}",
  ].join("\n");
  entries.push({ path: "README.txt", data: new TextEncoder().encode(note) });
  const zip = buildZip(entries);
  const copy = new Uint8Array(zip.byteLength);
  copy.set(zip);
  return new Blob([copy], { type: "application/zip" });
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
