import { describe, expect, it } from "vitest";
import { priceRange } from "./candles";

describe("priceRange", () => {
  it("covers every wick with 5% padding", () => {
    expect(priceRange([95, 90, 99], [110, 101, 105])).toEqual([89, 111]);
  });

  it("gives a flat series some height", () => {
    expect(priceRange([100], [100])).toEqual([99, 101]);
  });

  it("ignores missing values", () => {
    expect(priceRange([null, 90], [null, 110])).toEqual([89, 111]);
  });
});
