import { describe, expect, test } from "bun:test";
import {
  MERCATOR_ORIGIN,
  mosaicGeoRef,
  prjFileText,
  tileGeoRef,
  worldFileText,
} from "./georef";
import { lonLatToTile } from "./tile-math";

describe("georef", () => {
  test("zoom 0 tile covers the whole Web Mercator world", () => {
    const geo = tileGeoRef({ z: 0, x: 0, y: 0 });
    expect(geo.originX).toBeCloseTo(-MERCATOR_ORIGIN, 6);
    expect(geo.originY).toBeCloseTo(MERCATOR_ORIGIN, 6);
    expect(geo.pixelSize).toBeCloseTo((2 * MERCATOR_ORIGIN) / 256, 8);
  });

  test("Moscow tile at zoom 10 sits in the northern eastern quadrant", () => {
    const tile = lonLatToTile(37.6173, 55.7558, 10);
    const geo = tileGeoRef(tile);
    expect(geo.originX).toBeGreaterThan(0);
    expect(geo.originY).toBeGreaterThan(0);
    expect(geo.pixelSize).toBeGreaterThan(100);
    expect(geo.pixelSize).toBeLessThan(200);
  });

  test("world file stores pixel centre of the upper-left corner", () => {
    const geo = tileGeoRef({ z: 1, x: 0, y: 0 });
    const lines = worldFileText(geo).trim().split("\n");
    expect(lines).toHaveLength(6);
    expect(Number(lines[0])).toBeCloseTo(geo.pixelSize, 8);
    expect(Number(lines[3])).toBeCloseTo(-geo.pixelSize, 8);
    expect(Number(lines[4])).toBeCloseTo(geo.originX + geo.pixelSize / 2, 6);
    expect(Number(lines[5])).toBeCloseTo(geo.originY - geo.pixelSize / 2, 6);
  });

  test("mosaic georef starts at the north-west tile", () => {
    const tiles = [
      { z: 4, x: 8, y: 5 },
      { z: 4, x: 9, y: 6 },
    ];
    const mosaic = mosaicGeoRef(tiles, 512, 512);
    const northWest = tileGeoRef({ z: 4, x: 8, y: 5 });
    expect(mosaic.originX).toBeCloseTo(northWest.originX, 8);
    expect(mosaic.originY).toBeCloseTo(northWest.originY, 8);
    expect(mosaic.pixelSize).toBeCloseTo(northWest.pixelSize, 8);
  });

  test("prj names EPSG:3857", () => {
    expect(prjFileText()).toContain("EPSG");
    expect(prjFileText()).toContain("3857");
    expect(prjFileText()).toContain("Pseudo-Mercator");
  });
});
