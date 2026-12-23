import { tileKey } from "./sas-path";
import type { TileCoord } from "./tile-math";

export function tileViewKey(sourceId: string, tile: TileCoord): string {
  return tileKey(sourceId, tile);
}

export class BasemapGeneration {
  private generation = 0;
  private sourceId: string | null = null;

  begin(sourceId: string | null): number {
    this.generation += 1;
    this.sourceId = sourceId;
    return this.generation;
  }

  current(): { generation: number; sourceId: string | null } {
    return { generation: this.generation, sourceId: this.sourceId };
  }

  isCurrent(generation: number, sourceId: string | null): boolean {
    return this.generation === generation && this.sourceId === sourceId;
  }
}
