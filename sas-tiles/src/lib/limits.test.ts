import { describe, expect, test } from "bun:test";
import { assertSavePlan, cacheTtlMs, clampRadius, parseRetryAfterMs, tilesLabel } from "./limits";

describe("limits", () => {
  test("radius stays within 0..2", () => {
    expect(clampRadius(-4)).toBe(0);
    expect(clampRadius(1.4)).toBe(1);
    expect(clampRadius(9)).toBe(2);
  });

  test("OSM save is rejected", () => {
    expect(assertSavePlan(9, false)).toContain("смотреть");
    expect(assertSavePlan(9, true)).toBeNull();
    expect(assertSavePlan(26, true)).toContain("25");
  });

  test("cache ttl honours max-age and fallback", () => {
    expect(cacheTtlMs("max-age=60", 1000)).toBe(60_000);
    expect(cacheTtlMs("no-store", 5000)).toBe(5000);
  });

  test("tile count uses Russian plural", () => {
    expect(tilesLabel(1)).toBe("1 тайл");
    expect(tilesLabel(2)).toBe("2 тайла");
    expect(tilesLabel(9)).toBe("9 тайлов");
    expect(tilesLabel(25)).toBe("25 тайлов");
  });

  test("retry-after seconds become milliseconds", () => {
    expect(parseRetryAfterMs("3")).toBe(3000);
  });
});
