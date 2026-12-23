import { TILE_SIZE, worldSize, type TileCoord } from "./tile-math";

/** Half the Web Mercator world width, EPSG:3857 metres. */
export const MERCATOR_ORIGIN = 20037508.342789244;

export const EPSG_3857_PRJ =
  'PROJCS["WGS 84 / Pseudo-Mercator",GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563,AUTHORITY["EPSG","7030"]],AUTHORITY["EPSG","6326"]],PRIMEM["Greenwich",0,AUTHORITY["EPSG","8901"]],UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],AUTHORITY["EPSG","4326"]],PROJECTION["Mercator_1SP"],PARAMETER["central_meridian",0],PARAMETER["scale_factor",1],PARAMETER["false_easting",0],PARAMETER["false_northing",0],UNIT["metre",1,AUTHORITY["EPSG","9001"]],AXIS["Easting",EAST],AXIS["Northing",NORTH],AUTHORITY["EPSG","3857"]]';

export type GeoRef = {
  width: number;
  height: number;
  pixelSize: number;
  originX: number;
  originY: number;
};

export function mercatorResolution(zoom: number): number {
  return (2 * MERCATOR_ORIGIN) / worldSize(zoom);
}

export function tileGeoRef(tile: TileCoord, width = TILE_SIZE, height = TILE_SIZE): GeoRef {
  const pixelSize = mercatorResolution(tile.z) * (TILE_SIZE / width);
  return {
    width,
    height,
    pixelSize,
    originX: -MERCATOR_ORIGIN + tile.x * TILE_SIZE * mercatorResolution(tile.z),
    originY: MERCATOR_ORIGIN - tile.y * TILE_SIZE * mercatorResolution(tile.z),
  };
}

export function mosaicBounds(tiles: TileCoord[]): {
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
  z: number;
} {
  if (tiles.length === 0) throw new Error("Нет тайлов для привязки");
  const xs = tiles.map((tile) => tile.x);
  const ys = tiles.map((tile) => tile.y);
  return {
    minX: Math.min(...xs),
    maxX: Math.max(...xs),
    minY: Math.min(...ys),
    maxY: Math.max(...ys),
    z: tiles[0]!.z,
  };
}

export function mosaicGeoRef(
  tiles: TileCoord[],
  width: number,
  height: number,
): GeoRef {
  const bounds = mosaicBounds(tiles);
  const cols = bounds.maxX - bounds.minX + 1;
  const pixelSize = mercatorResolution(bounds.z) * ((cols * TILE_SIZE) / width);
  const northWest = tileGeoRef({ z: bounds.z, x: bounds.minX, y: bounds.minY });
  return {
    width,
    height,
    pixelSize,
    originX: northWest.originX,
    originY: northWest.originY,
  };
}

function formatNumber(value: number): string {
  return value.toFixed(12);
}

/** ESRI world file: pixel size, rotation, centre of the upper-left pixel. */
export function worldFileText(geo: GeoRef): string {
  return [
    formatNumber(geo.pixelSize),
    "0.0",
    "0.0",
    formatNumber(-geo.pixelSize),
    formatNumber(geo.originX + geo.pixelSize / 2),
    formatNumber(geo.originY - geo.pixelSize / 2),
    "",
  ].join("\n");
}

export function prjFileText(): string {
  return `${EPSG_3857_PRJ}\n`;
}

export function encodeUtf8(text: string): Uint8Array {
  return new TextEncoder().encode(text);
}
