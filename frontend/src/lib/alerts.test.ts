import { describe, expect, it } from "vitest";
import { alertForm, takeUnseen } from "./alerts";

const fired = (id: number) => ({ id, kind: "drawdown" as const, message: `alert ${id}`, fired_at: "2026-11-27 10:00:00" });

describe("takeUnseen", () => {
  it("returns only alerts not seen before, and remembers them", () => {
    const seen = new Set<number>();
    expect(takeUnseen([fired(1), fired(2)], seen).map((a) => a.id)).toEqual([1, 2]);
    // A reconnect resends the same recent alerts: no repeat toasts.
    expect(takeUnseen([fired(1), fired(2), fired(3)], seen).map((a) => a.id)).toEqual([3]);
  });
});

describe("alertForm", () => {
  it("says which fields each kind needs", () => {
    expect(alertForm("drawdown")).toEqual({ trader: true, symbol: false, threshold: true });
    expect(alertForm("trade")).toEqual({ trader: true, symbol: true, threshold: false });
    expect(alertForm("price_above")).toEqual({ trader: false, symbol: true, threshold: true });
  });
});
