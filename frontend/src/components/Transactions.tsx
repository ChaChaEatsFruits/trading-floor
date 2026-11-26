import type { Transaction } from "../api";

const MAX_ROWS = 12;

// A trader's recent trades, newest first.
export function Transactions({ transactions }: { transactions: Transaction[] }) {
  return (
    <div className="panel-transactions txns">
      {transactions.length === 0 ? (
        <div className="txn-empty">No trades yet</div>
      ) : (
        transactions
          .slice(-MAX_ROWS)
          .reverse()
          .map((t, i) => (
            <div className="txn-row" key={`${t.timestamp}-${t.symbol}-${i}`}>
              <span className="txn-date">{dateOf(t.timestamp)}</span>
              <span className="txn-side" data-side={t.quantity >= 0 ? "buy" : "sell"}>
                {t.quantity >= 0 ? "BUY" : "SELL"}
              </span>
              <span className="txn-detail">
                {Math.abs(t.quantity)} {t.symbol} @ ${t.price.toFixed(2)}
              </span>
            </div>
          ))
      )}
    </div>
  );
}

function dateOf(stamp: string): string {
  // "YYYY-MM-DD HH:MM:SS" -> "MM-DD"
  const parts = stamp.split(" ")[0].split("-");
  return parts.length === 3 ? `${parts[1]}-${parts[2]}` : stamp;
}
