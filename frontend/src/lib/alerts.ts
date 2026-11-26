import type { AlertKind, FiredAlert } from "../api";

/** Fired alerts not toasted yet; marks them seen so a stream reconnect doesn't repeat them. */
export function takeUnseen(fired: FiredAlert[], seen: Set<number>): FiredAlert[] {
  const fresh = fired.filter((a) => !seen.has(a.id));
  for (const a of fresh) seen.add(a.id);
  return fresh;
}

/** Which inputs the alert form shows for each kind (mirrors the API's required fields). */
export function alertForm(kind: AlertKind): { trader: boolean; symbol: boolean; threshold: boolean } {
  return {
    trader: kind === "drawdown" || kind === "trade",
    symbol: kind !== "drawdown",
    threshold: kind !== "trade",
  };
}
