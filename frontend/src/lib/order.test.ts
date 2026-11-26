import { describe, expect, it } from "vitest";
import { validateOrder } from "./order";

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
