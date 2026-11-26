// Percent return per trader for the sidebar leaderboard, best first.

export interface ReturnInput {
  name: string;
  portfolio_value: number;
  pnl: number;
}

export function computeReturns(details: ReturnInput[]): { name: string; pct: number }[] {
  return details
    .map((d) => {
      const initial = d.portfolio_value - d.pnl; // each trader started with this
      return { name: d.name, pct: initial > 0 ? (d.pnl / initial) * 100 : 0 };
    })
    .sort((a, b) => b.pct - a.pct);
}
