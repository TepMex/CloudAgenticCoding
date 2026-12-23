type Job<T> = {
  run: () => Promise<T>;
  resolve: (value: T) => void;
  reject: (reason: unknown) => void;
  shouldRun?: () => boolean;
  skipValue?: T;
};

export class HostQueue {
  private queues = new Map<string, Job<unknown>[]>();
  private active = new Set<string>();
  private lastStart = new Map<string, number>();
  private pausedUntil = new Map<string, number>();

  pause(host: string, ms: number): void {
    const until = Date.now() + Math.max(0, ms);
    this.pausedUntil.set(host, Math.max(this.pausedUntil.get(host) ?? 0, until));
  }

  enqueue<T>(
    host: string,
    minIntervalMs: number,
    run: () => Promise<T>,
    options?: { shouldRun?: () => boolean; skipValue?: T },
  ): Promise<T> {
    return new Promise<T>((resolve, reject) => {
      const queue = this.queues.get(host) ?? [];
      queue.push({
        run: run as () => Promise<unknown>,
        resolve: resolve as (value: unknown) => void,
        reject,
        shouldRun: options?.shouldRun,
        skipValue: options?.skipValue,
      });
      this.queues.set(host, queue);
      void this.pump(host, minIntervalMs);
    });
  }

  private async pump(host: string, minIntervalMs: number): Promise<void> {
    if (this.active.has(host)) return;
    this.active.add(host);
    try {
      while (true) {
        const queue = this.queues.get(host);
        const job = queue?.shift();
        if (!job) break;
        if (job.shouldRun && !job.shouldRun()) {
          job.resolve(job.skipValue);
          continue;
        }
        const pauseLeft = (this.pausedUntil.get(host) ?? 0) - Date.now();
        if (pauseLeft > 0) await sleep(pauseLeft);
        const elapsed = Date.now() - (this.lastStart.get(host) ?? 0);
        if (elapsed < minIntervalMs) await sleep(minIntervalMs - elapsed);
        if (job.shouldRun && !job.shouldRun()) {
          job.resolve(job.skipValue);
          continue;
        }
        this.lastStart.set(host, Date.now());
        try {
          job.resolve(await job.run());
        } catch (error) {
          job.reject(error);
        }
      }
    } finally {
      this.active.delete(host);
      if ((this.queues.get(host)?.length ?? 0) > 0) {
        void this.pump(host, minIntervalMs);
      }
    }
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export const hostQueue = new HostQueue();
