export const TILE_SIZE = 256;
export const MAX_LAT = 85.05112878;
export const MIN_ZOOM = 1;
export const MAX_ZOOM = 23;

export type TileCoord = { z: number; x: number; y: number };

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function wrapLon(lon: number): number {
  let wrapped = lon;
  while (wrapped < -180) wrapped += 360;
  while (wrapped > 180) wrapped -= 360;
  return wrapped;
}

export function clampLat(lat: number): number {
  return clamp(lat, -MAX_LAT, MAX_LAT);
}

export function worldSize(zoom: number): number {
  return TILE_SIZE * 2 ** zoom;
}

export function lonLatToWorld(lon: number, lat: number, zoom: number): { x: number; y: number } {
  const size = worldSize(zoom);
  const clampedLat = clampLat(lat);
  const x = ((wrapLon(lon) + 180) / 360) * size;
  const sin = Math.sin((clampedLat * Math.PI) / 180);
  const y = (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * size;
  return { x, y };
}

export function worldToLonLat(x: number, y: number, zoom: number): { lon: number; lat: number } {
  const size = worldSize(zoom);
  const lon = wrapLon((x / size) * 360 - 180);
  const n = Math.PI - (2 * Math.PI * y) / size;
  const lat = (180 / Math.PI) * Math.atan(Math.sinh(n));
  return { lon, lat };
}

export function lonLatToTile(lon: number, lat: number, zoom: number): TileCoord {
  const scale = 2 ** zoom;
  const world = lonLatToWorld(lon, lat, zoom);
  const x = clamp(Math.floor(world.x / TILE_SIZE), 0, scale - 1);
  const y = clamp(Math.floor(world.y / TILE_SIZE), 0, scale - 1);
  return { z: zoom, x, y };
}

export function wrapTileX(x: number, zoom: number): number {
  const scale = 2 ** zoom;
  return ((x % scale) + scale) % scale;
}

export function neighborhood(center: TileCoord, radius: number): TileCoord[] {
  const tiles: TileCoord[] = [];
  const scale = 2 ** center.z;
  for (let dy = -radius; dy <= radius; dy += 1) {
    const y = center.y + dy;
    if (y < 0 || y >= scale) continue;
    for (let dx = -radius; dx <= radius; dx += 1) {
      tiles.push({ z: center.z, x: wrapTileX(center.x + dx, center.z), y });
    }
  }
  return tiles;
}

export function tileCount(radius: number): number {
  const side = radius * 2 + 1;
  return side * side;
}

export function parseCoordPair(text: string): { lat: number; lon: number } | null {
  const cleaned = text
    .trim()
    .replace(/[°º]/g, " ")
    .replace(/,/g, " ")
    .replace(/\s+/g, " ");
  const match = cleaned.match(
    /^(-?\d+(?:\.\d+)?)\s*([NSns])?\s+(-?\d+(?:\.\d+)?)\s*([EWew])?$/,
  );
  if (!match) return null;
  let lat = Number(match[1]);
  let lon = Number(match[3]);
  if (match[2]?.toUpperCase() === "S") lat = -Math.abs(lat);
  if (match[2]?.toUpperCase() === "N") lat = Math.abs(lat);
  if (match[4]?.toUpperCase() === "W") lon = -Math.abs(lon);
  if (match[4]?.toUpperCase() === "E") lon = Math.abs(lon);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
  return { lat: clampLat(lat), lon: wrapLon(lon) };
}

export function formatCoord(lat: number, lon: number): string {
  return `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
}
