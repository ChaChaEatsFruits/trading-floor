import { describe, expect, it } from "vitest";
import { computeReturns } from "./returns";

describe("computeReturns", () => {
  it("gives each trader's percent return, best first", () => {
    const rows = computeReturns([
      { name: "Warren", portfolio_value: 10_500, pnl: 500 },
      { name: "George", portfolio_value: 11_000, pnl: 1_000 },
    ]);
    expect(rows).toEqual([
      { name: "George", pct: 10 },
      { name: "Warren", pct: 5 },
    ]);
  });

  it("treats a zero starting value as a 0% return", () => {
    expect(computeReturns([{ name: "Ray", portfolio_value: 0, pnl: 0 }])).toEqual([{ name: "Ray", pct: 0 }]);
  });
});
