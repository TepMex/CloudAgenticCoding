export type HostStats = {
  sent: number;
  success: number;
  cacheHits: number;
  errors: number;
  skipped: number;
};

const stats = new Map<string, HostStats>();

function emptyStats(): HostStats {
  return { sent: 0, success: 0, cacheHits: 0, errors: 0, skipped: 0 };
}

export function readHostStats(host: string): HostStats {
  return { ...(stats.get(host) ?? emptyStats()) };
}

export function bumpHostStat(host: string, field: keyof HostStats): HostStats {
  const next = readHostStats(host);
  next[field] += 1;
  stats.set(host, next);
  return next;
}

export function resetHostStats(): void {
  stats.clear();
}
