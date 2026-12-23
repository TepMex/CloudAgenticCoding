import type { GeoRef } from "./georef";

const TYPE_ASCII = 2;
const TYPE_SHORT = 3;
const TYPE_LONG = 4;
const TYPE_RATIONAL = 5;
const TYPE_DOUBLE = 12;

type IfdEntry = {
  tag: number;
  type: number;
  count: number;
  payload: Uint8Array;
};

function u16(value: number): Uint8Array {
  const out = new Uint8Array(2);
  out[0] = value & 0xff;
  out[1] = (value >>> 8) & 0xff;
  return out;
}

function u32(value: number): Uint8Array {
  const out = new Uint8Array(4);
  out[0] = value & 0xff;
  out[1] = (value >>> 8) & 0xff;
  out[2] = (value >>> 16) & 0xff;
  out[3] = (value >>> 24) & 0xff;
  return out;
}

function concat(parts: Uint8Array[]): Uint8Array {
  const total = parts.reduce((sum, part) => sum + part.length, 0);
  const out = new Uint8Array(total);
  let offset = 0;
  for (const part of parts) {
    out.set(part, offset);
    offset += part.length;
  }
  return out;
}

function shorts(values: number[]): Uint8Array {
  const out = new Uint8Array(values.length * 2);
  const view = new DataView(out.buffer);
  values.forEach((value, index) => view.setUint16(index * 2, value, true));
  return out;
}

function longs(values: number[]): Uint8Array {
  const out = new Uint8Array(values.length * 4);
  const view = new DataView(out.buffer);
  values.forEach((value, index) => view.setUint32(index * 4, value, true));
  return out;
}

function doubles(values: number[]): Uint8Array {
  const out = new Uint8Array(values.length * 8);
  const view = new DataView(out.buffer);
  values.forEach((value, index) => view.setFloat64(index * 8, value, true));
  return out;
}

function rationals(pairs: Array<[number, number]>): Uint8Array {
  const out = new Uint8Array(pairs.length * 8);
  const view = new DataView(out.buffer);
  pairs.forEach(([num, den], index) => {
    view.setUint32(index * 8, num, true);
    view.setUint32(index * 8 + 4, den, true);
  });
  return out;
}

function ascii(text: string): Uint8Array {
  const encoded = new TextEncoder().encode(text);
  const out = new Uint8Array(encoded.length + 1);
  out.set(encoded);
  return out;
}

function inlineValue(payload: Uint8Array): Uint8Array {
  const out = new Uint8Array(4);
  out.set(payload.subarray(0, Math.min(4, payload.length)));
  return out;
}

function geoKeyDirectory(): Uint8Array {
  return shorts([
    1, 1, 0, 4,
    1024, 0, 1, 1,
    1025, 0, 1, 1,
    3072, 0, 1, 3857,
    3076, 0, 1, 9001,
  ]);
}

export function rgbaToRgb(
  rgba: Uint8ClampedArray | Uint8Array,
  width: number,
  height: number,
  background: [number, number, number] = [27, 36, 32],
): Uint8Array {
  const rgb = new Uint8Array(width * height * 3);
  for (let i = 0, p = 0; i < width * height; i += 1, p += 4) {
    const alpha = rgba[p + 3]! / 255;
    rgb[i * 3] = Math.round(rgba[p]! * alpha + background[0] * (1 - alpha));
    rgb[i * 3 + 1] = Math.round(rgba[p + 1]! * alpha + background[1] * (1 - alpha));
    rgb[i * 3 + 2] = Math.round(rgba[p + 2]! * alpha + background[2] * (1 - alpha));
  }
  return rgb;
}

export function encodeGeoTiff(rgb: Uint8Array, geo: GeoRef): Uint8Array {
  const expected = geo.width * geo.height * 3;
  if (rgb.length !== expected) {
    throw new Error(`RGB length ${rgb.length} does not match ${geo.width}x${geo.height}`);
  }

  const entries: IfdEntry[] = [
    { tag: 256, type: TYPE_LONG, count: 1, payload: longs([geo.width]) },
    { tag: 257, type: TYPE_LONG, count: 1, payload: longs([geo.height]) },
    { tag: 258, type: TYPE_SHORT, count: 3, payload: shorts([8, 8, 8]) },
    { tag: 259, type: TYPE_SHORT, count: 1, payload: shorts([1]) },
    { tag: 262, type: TYPE_SHORT, count: 1, payload: shorts([2]) },
    { tag: 273, type: TYPE_LONG, count: 1, payload: longs([0]) },
    { tag: 277, type: TYPE_SHORT, count: 1, payload: shorts([3]) },
    { tag: 278, type: TYPE_LONG, count: 1, payload: longs([geo.height]) },
    { tag: 279, type: TYPE_LONG, count: 1, payload: longs([rgb.length]) },
    { tag: 282, type: TYPE_RATIONAL, count: 1, payload: rationals([[72, 1]]) },
    { tag: 283, type: TYPE_RATIONAL, count: 1, payload: rationals([[72, 1]]) },
    { tag: 284, type: TYPE_SHORT, count: 1, payload: shorts([1]) },
    { tag: 296, type: TYPE_SHORT, count: 1, payload: shorts([1]) },
    { tag: 33550, type: TYPE_DOUBLE, count: 3, payload: doubles([geo.pixelSize, geo.pixelSize, 0]) },
    { tag: 33922, type: TYPE_DOUBLE, count: 6, payload: doubles([0, 0, 0, geo.originX, geo.originY, 0]) },
    { tag: 34735, type: TYPE_SHORT, count: 20, payload: geoKeyDirectory() },
    { tag: 34737, type: TYPE_ASCII, count: 7, payload: ascii("WGS 84") },
  ];

  const ifdSize = 2 + entries.length * 12 + 4;
  let extraOffset = 8 + ifdSize;
  const extras: Uint8Array[] = [];
  const placed = entries.map((entry) => {
    if (entry.payload.length <= 4) {
      return { ...entry, valueOrOffset: inlineValue(entry.payload), offset: 0 };
    }
    if (extraOffset % 2 === 1) extraOffset += 1;
    const offset = extraOffset;
    extras.push(entry.payload);
    extraOffset += entry.payload.length;
    if (entry.payload.length % 2 === 1) {
      extras.push(new Uint8Array(1));
      extraOffset += 1;
    }
    return { ...entry, valueOrOffset: u32(offset), offset };
  });

  if (extraOffset % 2 === 1) extraOffset += 1;
  const stripOffset = extraOffset;
  const stripEntry = placed.find((entry) => entry.tag === 273);
  if (!stripEntry) throw new Error("StripOffsets missing");
  stripEntry.payload = longs([stripOffset]);
  stripEntry.valueOrOffset = longs([stripOffset]);

  const ifdParts: Uint8Array[] = [u16(placed.length)];
  for (const entry of placed) {
    ifdParts.push(u16(entry.tag), u16(entry.type), u32(entry.count), entry.valueOrOffset);
  }
  ifdParts.push(u32(0));

  return concat([
    new Uint8Array([0x49, 0x49, 0x2a, 0x00]),
    u32(8),
    ...ifdParts,
    ...extras,
    rgb,
  ]);
}

export function readTiffTag(tiff: Uint8Array, tag: number): Uint8Array | null {
  if (tiff[0] !== 0x49 || tiff[1] !== 0x49) return null;
  const view = new DataView(tiff.buffer, tiff.byteOffset, tiff.byteLength);
  const ifd = view.getUint32(4, true);
  const count = view.getUint16(ifd, true);
  for (let i = 0; i < count; i += 1) {
    const entry = ifd + 2 + i * 12;
    if (view.getUint16(entry, true) !== tag) continue;
    const type = view.getUint16(entry + 2, true);
    const n = view.getUint32(entry + 4, true);
    const size = type === TYPE_SHORT ? 2 : type === TYPE_LONG ? 4 : type === TYPE_DOUBLE ? 8 : type === TYPE_RATIONAL ? 8 : 1;
    const bytes = n * size;
    const start = bytes <= 4 ? entry + 8 : view.getUint32(entry + 8, true);
    return tiff.subarray(start, start + bytes);
  }
  return null;
}
