import { TILE_SIZE, type TileCoord } from "./tile-math";
import { mosaicBounds } from "./georef";
import type { RgbaImage } from "./raster";

export type MosaicImage = RgbaImage & {
  minX: number;
  minY: number;
};

async function drawMosaic(
  tiles: { tile: TileCoord; blob: Blob }[],
): Promise<MosaicImage> {
  if (tiles.length === 0) throw new Error("Нет тайлов для склейки");
  const bounds = mosaicBounds(tiles.map((item) => item.tile));
  const canvas = document.createElement("canvas");
  canvas.width = (bounds.maxX - bounds.minX + 1) * TILE_SIZE;
  canvas.height = (bounds.maxY - bounds.minY + 1) * TILE_SIZE;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas недоступен");
  ctx.fillStyle = "#1b2420";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  for (const item of tiles) {
    const bitmap = await createImageBitmap(item.blob);
    ctx.drawImage(
      bitmap,
      (item.tile.x - bounds.minX) * TILE_SIZE,
      (item.tile.y - bounds.minY) * TILE_SIZE,
    );
    bitmap.close();
  }

  const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
  return {
    width: image.width,
    height: image.height,
    data: image.data,
    minX: bounds.minX,
    minY: bounds.minY,
  };
}

export async function stitchMosaicRgba(
  tiles: { tile: TileCoord; blob: Blob }[],
): Promise<MosaicImage> {
  return drawMosaic(tiles);
}

export async function stitchMosaic(
  tiles: { tile: TileCoord; blob: Blob }[],
): Promise<Blob> {
  const mosaic = await drawMosaic(tiles);
  const canvas = document.createElement("canvas");
  canvas.width = mosaic.width;
  canvas.height = mosaic.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas недоступен");
  const image = ctx.createImageData(mosaic.width, mosaic.height);
  image.data.set(mosaic.data);
  ctx.putImageData(image, 0, 0);
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("Не удалось собрать PNG");
  return blob;
}
