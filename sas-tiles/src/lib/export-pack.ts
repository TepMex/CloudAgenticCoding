import { encodeGeoTiff, rgbaToRgb } from "./geotiff";
import {
  encodeUtf8,
  mosaicGeoRef,
  prjFileText,
  tileGeoRef,
  worldFileText,
  type GeoRef,
} from "./georef";
import { stitchMosaicRgba } from "./mosaic";
import { blobToRgba, type RgbaImage } from "./raster";
import { assertExportAllowed } from "./limits";
import { geotiffTileBase, sasCachePath, xyzPath } from "./sas-path";
import type { TileSource } from "./sources";
import type { TileCoord } from "./tile-math";
import { buildZip, type ZipEntry } from "./zip";

export async function blobToBytes(blob: Blob): Promise<Uint8Array> {
  return new Uint8Array(await blob.arrayBuffer());
}

export function geotiffEntries(basePath: string, image: RgbaImage, geo: GeoRef): ZipEntry[] {
  const tiff = encodeGeoTiff(rgbaToRgb(image.data, image.width, image.height), geo);
  return [
    { path: `${basePath}.tif`, data: tiff },
    { path: `${basePath}.tfw`, data: encodeUtf8(worldFileText(geo)) },
    { path: `${basePath}.prj`, data: encodeUtf8(prjFileText()) },
  ];
}

export async function buildExportZip(options: {
  source: TileSource;
  tiles: { tile: TileCoord; blob: Blob }[];
  lat: number;
  lon: number;
  zoom: number;
  radius: number;
}): Promise<Blob> {
  const denied = assertExportAllowed(options.source);
  if (denied) throw new Error(denied);
  const entries: ZipEntry[] = [];
  for (const item of options.tiles) {
    const data = await blobToBytes(item.blob);
    entries.push({ path: sasCachePath(options.source.cacheName, item.tile, options.source.ext), data });
    entries.push({ path: xyzPath(item.tile, options.source.ext), data });
    const rgba = await blobToRgba(item.blob);
    entries.push(
      ...geotiffEntries(
        geotiffTileBase(item.tile),
        rgba,
        tileGeoRef(item.tile, rgba.width, rgba.height),
      ),
    );
  }
  if (options.tiles.length > 0) {
    const mosaic = await stitchMosaicRgba(options.tiles);
    entries.push(
      ...geotiffEntries(
        "mosaic",
        mosaic,
        mosaicGeoRef(
          options.tiles.map((item) => item.tile),
          mosaic.width,
          mosaic.height,
        ),
      ),
    );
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
    "",
    "GeoTIFF EPSG:3857:",
    "geotiff/{z}/{x}/{y}.tif — тайл с внутренней привязкой",
    "geotiff/{z}/{x}/{y}.tfw — файл привязки world file",
    "geotiff/{z}/{x}/{y}.prj — проекция EPSG:3857",
    "mosaic.tif, mosaic.tfw, mosaic.prj — склеенный растр той же области",
  ].join("\n");
  entries.push({ path: "README.txt", data: encodeUtf8(note) });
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
