import { utcDayStamp } from "./limits";

const PREFIX = "sas-tiles-budget:";

export function budgetKey(host: string, day = utcDayStamp()): string {
  return `${PREFIX}${host}:${day}`;
}

export function readBudget(host: string, storage: Pick<Storage, "getItem"> = localStorage): number {
  const raw = storage.getItem(budgetKey(host));
  const value = raw ? Number(raw) : 0;
  return Number.isFinite(value) ? value : 0;
}

export function addBudget(
  host: string,
  storage: Pick<Storage, "getItem" | "setItem"> = localStorage,
): number {
  const next = readBudget(host, storage) + 1;
  storage.setItem(budgetKey(host), String(next));
  return next;
}

export function remainingBudget(
  host: string,
  dailyBudget: number,
  storage: Pick<Storage, "getItem"> = localStorage,
): number {
  return Math.max(0, dailyBudget - readBudget(host, storage));
}
