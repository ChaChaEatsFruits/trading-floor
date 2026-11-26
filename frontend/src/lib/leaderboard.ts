export type Direction = "asc" | "desc";

/** Sort table rows by one column; null values always sink to the bottom. */
export function sortRows<T extends object>(rows: T[], key: keyof T, dir: Direction): T[] {
  const sign = dir === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const x: unknown = a[key];
    const y: unknown = b[key];
    if (x === null || x === undefined) return y === null || y === undefined ? 0 : 1;
    if (y === null || y === undefined) return -1;
    if (typeof x === "string" && typeof y === "string") return sign * x.localeCompare(y);
    return sign * ((x as number) - (y as number));
  });
}
