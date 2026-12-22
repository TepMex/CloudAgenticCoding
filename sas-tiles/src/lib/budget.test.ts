import { describe, expect, test } from "bun:test";
import { addBudget, remainingBudget } from "./budget";

function memoryStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => {
      data.set(key, value);
    },
  };
}

describe("daily budget", () => {
  test("counts network tiles per host", () => {
    const storage = memoryStorage();
    expect(remainingBudget("gibs.earthdata.nasa.gov", 3, storage)).toBe(3);
    addBudget("gibs.earthdata.nasa.gov", storage);
    addBudget("gibs.earthdata.nasa.gov", storage);
    expect(remainingBudget("gibs.earthdata.nasa.gov", 3, storage)).toBe(1);
  });
});
