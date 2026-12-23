import { describe, expect, test } from "bun:test";
import { HostQueue } from "./host-queue";

describe("host queue", () => {
  test("drops stale jobs without waiting for the host interval", async () => {
    const queue = new HostQueue();
    const ran: string[] = [];
    let current = "keep";

    const stale = queue.enqueue(
      "tile.example",
      80,
      async () => {
        ran.push("stale");
        return "stale";
      },
      { shouldRun: () => current === "stale", skipValue: "skipped" },
    );
    const keep = queue.enqueue(
      "tile.example",
      80,
      async () => {
        ran.push("keep");
        return "keep";
      },
      { shouldRun: () => current === "keep", skipValue: "skipped" },
    );

    current = "keep";
    const started = Date.now();
    expect(await stale).toBe("skipped");
    expect(await keep).toBe("keep");
    expect(ran).toEqual(["keep"]);
    expect(Date.now() - started).toBeLessThan(80);
  });
});
