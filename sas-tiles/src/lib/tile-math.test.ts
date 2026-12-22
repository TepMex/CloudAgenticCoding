import { describe, expect, test } from "bun:test";
import {
  lonLatToTile,
  neighborhood,
  parseCoordPair,
  tileCount,
  wrapTileX,
} from "./tile-math";

describe("tile math", () => {
  test("Omsk at zoom 10 lands in a stable tile", () => {
    const tile = lonLatToTile(73.3242, 54.9885, 10);
    expect(tile.z).toBe(10);
    expect(tile.x).toBeGreaterThan(700);
    expect(tile.x).toBeLessThan(740);
    expect(tile.y).toBeGreaterThan(300);
    expect(tile.y).toBeLessThan(340);
  });

  test("neighborhood radius 1 is 9 tiles", () => {
    const tiles = neighborhood({ z: 10, x: 10, y: 10 }, 1);
    expect(tiles).toHaveLength(9);
    expect(tileCount(1)).toBe(9);
  });

  test("neighborhood wraps across the antimeridian", () => {
    const tiles = neighborhood({ z: 3, x: 0, y: 3 }, 1);
    expect(tiles.some((tile) => tile.x === 7)).toBe(true);
    expect(wrapTileX(-1, 3)).toBe(7);
  });

  test("parseCoordPair reads decimal and hemisphere forms", () => {
    expect(parseCoordPair("54.9885, 73.3242")).toEqual({ lat: 54.9885, lon: 73.3242 });
    expect(parseCoordPair("54.9885 N 73.3242 E")).toEqual({ lat: 54.9885, lon: 73.3242 });
    expect(parseCoordPair("nope")).toBeNull();
  });
});
