import { describe, expect, test } from "bun:test";
import { buildZip, crc32 } from "./zip";

describe("zip", () => {
  test("crc32 matches the empty and known vectors", () => {
    expect(crc32(new Uint8Array())).toBe(0);
    expect(crc32(new TextEncoder().encode("123456789"))).toBe(0xcbf43926);
  });

  test("store zip contains local header and file name", () => {
    const zip = buildZip([{ path: "xyz/1/2/3.jpg", data: new Uint8Array([1, 2, 3]) }]);
    expect(zip[0]).toBe(0x50);
    expect(zip[1]).toBe(0x4b);
    const text = new TextDecoder().decode(zip);
    expect(text).toContain("xyz/1/2/3.jpg");
  });
});
