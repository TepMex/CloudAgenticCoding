import { TILE_SIZE, type TileCoord } from "./tile-math";

export async function stitchMosaic(
  tiles: { tile: TileCoord; blob: Blob }[],
): Promise<Blob> {
  if (tiles.length === 0) throw new Error("Нет тайлов для склейки");
  const xs = tiles.map((item) => item.tile.x);
  const ys = tiles.map((item) => item.tile.y);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const canvas = document.createElement("canvas");
  canvas.width = (maxX - minX + 1) * TILE_SIZE;
  canvas.height = (maxY - minY + 1) * TILE_SIZE;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas недоступен");
  ctx.fillStyle = "#1b2420";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  for (const item of tiles) {
    const bitmap = await createImageBitmap(item.blob);
    ctx.drawImage(
      bitmap,
      (item.tile.x - minX) * TILE_SIZE,
      (item.tile.y - minY) * TILE_SIZE,
    );
    bitmap.close();
  }

  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("Не удалось собрать PNG");
  return blob;
}
