import { describe, expect, it } from "vitest";
import { sortRows } from "./leaderboard";

const rows = [
  { name: "A", return_pct: 2, win_rate_pct: null },
  { name: "B", return_pct: -1, win_rate_pct: 50 },
  { name: "C", return_pct: 5, win_rate_pct: 80 },
];

describe("sortRows", () => {
  it("sorts descending by a numeric column", () => {
    expect(sortRows(rows, "return_pct", "desc").map((r) => r.name)).toEqual(["C", "A", "B"]);
  });

  it("sorts ascending", () => {
    expect(sortRows(rows, "return_pct", "asc").map((r) => r.name)).toEqual(["B", "A", "C"]);
  });

  it("keeps missing values last in both directions", () => {
    expect(sortRows(rows, "win_rate_pct", "desc").map((r) => r.name)).toEqual(["C", "B", "A"]);
    expect(sortRows(rows, "win_rate_pct", "asc").map((r) => r.name)).toEqual(["B", "C", "A"]);
  });

  it("sorts names alphabetically", () => {
    expect(sortRows(rows, "name", "asc").map((r) => r.name)).toEqual(["A", "B", "C"]);
  });
});
