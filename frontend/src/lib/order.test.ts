import { describe, expect, it } from "vitest";
import { SubmitGuard, validateOrder } from "./order";

describe("SubmitGuard", () => {
  it("lets only one submit through until the first one finishes", () => {
    const guard = new SubmitGuard();
    expect(guard.begin()).toBe(true);
    expect(guard.begin()).toBe(false); // a second click in the same tick
    guard.end();
    expect(guard.begin()).toBe(true);
  });
});

describe("validateOrder", () => {
  it("accepts a normal order, ignoring case and spaces", () => {
    expect(validateOrder(" aapl ", 5)).toBeNull();
  });

  it("rejects an empty or malformed symbol", () => {
    expect(validateOrder("", 5)).toMatch(/symbol/i);
    expect(validateOrder("AAPL1", 5)).toMatch(/symbol/i);
  });

  it("rejects quantities outside 1 to 10,000 and fractions", () => {
    expect(validateOrder("AAPL", 0)).toMatch(/quantity/i);
    expect(validateOrder("AAPL", 10_001)).toMatch(/quantity/i);
    expect(validateOrder("AAPL", 1.5)).toMatch(/quantity/i);
  });
});
