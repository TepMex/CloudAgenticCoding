import { describe, expect, test } from "bun:test";
import { geotiffTileBase, sasCachePath, xyzPath } from "./sas-path";

describe("SAS.Planet paths", () => {
  test("CacheType 2 uses z+1 and 1024 bands", () => {
    expect(sasCachePath("GIBS_WELD", { z: 10, x: 720, y: 323 }, "jpg")).toBe(
      "cache/GIBS_WELD/z11/0/x720/0/y323.jpg",
    );
    expect(sasCachePath("USGS_Imagery", { z: 12, x: 1174, y: 1565 }, ".jpg")).toBe(
      "cache/USGS_Imagery/z13/1/x1174/1/y1565.jpg",
    );
  });

  test("XYZ path keeps slippy numbering", () => {
    expect(xyzPath({ z: 10, x: 720, y: 323 }, "jpg")).toBe("xyz/10/720/323.jpg");
  });

  test("GeoTIFF tiles keep slippy numbering", () => {
    expect(geotiffTileBase({ z: 10, x: 720, y: 323 })).toBe("geotiff/10/720/323");
  });
});
