import { describe, expect, test } from "bun:test";
import { tileGeoRef } from "./georef";
import { encodeGeoTiff, readTiffTag, rgbaToRgb } from "./geotiff";
import { geotiffEntries } from "./export-pack";

function sampleRgb(width: number, height: number): Uint8Array {
  const rgb = new Uint8Array(width * height * 3);
  for (let i = 0; i < rgb.length; i += 1) rgb[i] = i % 251;
  return rgb;
}

describe("geotiff", () => {
  test("rgba drops alpha against the mosaic background", () => {
    const rgba = new Uint8ClampedArray([10, 20, 30, 255, 0, 0, 0, 0]);
    const rgb = rgbaToRgb(rgba, 2, 1);
    expect([...rgb.subarray(0, 3)]).toEqual([10, 20, 30]);
    expect([...rgb.subarray(3, 6)]).toEqual([27, 36, 32]);
  });

  test("encoder writes a little-endian GeoTIFF with EPSG:3857 tie point", () => {
    const geo = tileGeoRef({ z: 3, x: 2, y: 1 }, 2, 2);
    const tiff = encodeGeoTiff(sampleRgb(2, 2), geo);
    expect(tiff[0]).toBe(0x49);
    expect(tiff[1]).toBe(0x49);
    expect(tiff[2]).toBe(0x2a);

    const width = readTiffTag(tiff, 256);
    const height = readTiffTag(tiff, 257);
    expect(width).not.toBeNull();
    expect(height).not.toBeNull();
    const widthView = new DataView(width!.buffer, width!.byteOffset, width!.byteLength);
    const heightView = new DataView(height!.buffer, height!.byteOffset, height!.byteLength);
    expect(widthView.getUint32(0, true)).toBe(2);
    expect(heightView.getUint32(0, true)).toBe(2);

    const scale = readTiffTag(tiff, 33550);
    const tie = readTiffTag(tiff, 33922);
    const keys = readTiffTag(tiff, 34735);
    expect(scale).not.toBeNull();
    expect(tie).not.toBeNull();
    expect(keys).not.toBeNull();
    const scaleView = new DataView(scale!.buffer, scale!.byteOffset, scale!.byteLength);
    const tieView = new DataView(tie!.buffer, tie!.byteOffset, tie!.byteLength);
    const keyView = new DataView(keys!.buffer, keys!.byteOffset, keys!.byteLength);
    expect(scaleView.getFloat64(0, true)).toBeCloseTo(geo.pixelSize, 8);
    expect(tieView.getFloat64(24, true)).toBeCloseTo(geo.originX, 6);
    expect(tieView.getFloat64(32, true)).toBeCloseTo(geo.originY, 6);
    expect(keyView.getUint16(24, true)).toBe(3072);
    expect(keyView.getUint16(30, true)).toBe(3857);
  });

  test("sidecar pack writes tif, tfw and prj", () => {
    const geo = tileGeoRef({ z: 2, x: 1, y: 1 }, 1, 1);
    const entries = geotiffEntries("geotiff/2/1/1", {
      width: 1,
      height: 1,
      data: new Uint8ClampedArray([1, 2, 3, 255]),
    }, geo);
    expect(entries.map((entry) => entry.path)).toEqual([
      "geotiff/2/1/1.tif",
      "geotiff/2/1/1.tfw",
      "geotiff/2/1/1.prj",
    ]);
    expect(new TextDecoder().decode(entries[1]!.data)).toContain("\n");
    expect(new TextDecoder().decode(entries[2]!.data)).toContain("3857");
  });
});
