import { useEffect, useRef, useState, type FormEvent } from "react";
import { createAlert, deleteAlert, getAlerts, type Alert, type AlertKind, type FiredAlert, type TraderInfo } from "../api";
import { alertForm, takeUnseen } from "../lib/alerts";

const TOAST_MS = 6000;
const KIND_LABELS: Record<AlertKind, string> = {
  drawdown: "Drawdown %",
  trade: "Trades a symbol",
  price_above: "Price above",
  price_below: "Price below",
};

// Sidebar alerts: create a rule, see which have fired, delete them. Newly fired alerts
// arrive on the live stream and pop up as toasts.
export function Alerts({ traders, fired }: { traders: TraderInfo[]; fired: FiredAlert[] }) {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [kind, setKind] = useState<AlertKind>("drawdown");
  const [trader, setTrader] = useState("Warren");
  const [symbol, setSymbol] = useState("");
  const [threshold, setThreshold] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<FiredAlert[]>([]);
  const seen = useRef(new Set<number>());
  const fields = alertForm(kind);

  const refresh = () => getAlerts().then(setAlerts).catch(() => undefined);
  useEffect(() => {
    refresh();
  }, []);

  useEffect(() => {
    const fresh = takeUnseen(fired, seen.current);
    if (fresh.length === 0) return;
    setToasts((t) => [...t, ...fresh]);
    refresh(); // show them as fired in the list too
    const timer = setTimeout(() => setToasts((t) => t.filter((x) => !fresh.includes(x))), TOAST_MS);
    return () => clearTimeout(timer);
  }, [fired]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await createAlert({
        kind,
        trader: fields.trader ? trader : undefined,
        symbol: fields.symbol ? symbol.trim().toUpperCase() : undefined,
        threshold: fields.threshold ? Number(threshold) : undefined,
      });
      setSymbol("");
      setThreshold("");
      refresh();
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <div className="alerts">
      <span className="returns-label">Alerts</span>
      <form className="alert-form" onSubmit={submit}>
        <select aria-label="Alert type" value={kind} onChange={(e) => setKind(e.target.value as AlertKind)}>
          {Object.entries(KIND_LABELS).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>
        {fields.trader && (
          <select aria-label="Trader" value={trader} onChange={(e) => setTrader(e.target.value)}>
            {traders.map((t) => (
              <option key={t.name}>{t.name}</option>
            ))}
          </select>
        )}
        {fields.symbol && <input aria-label="Symbol" placeholder="TSLA" value={symbol} onChange={(e) => setSymbol(e.target.value)} />}
        {fields.threshold && (
          <input
            aria-label={kind === "drawdown" ? "Percent" : "Price"}
            placeholder={kind === "drawdown" ? "5 (%)" : "200 ($)"}
            type="number"
            min={0}
            step="any"
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
          />
        )}
        <button type="submit">Add alert</button>
        {error && <span className="alert-error">{error}</span>}
      </form>
      <ul className="alert-list">
        {alerts.map((a) => (
          <li key={a.id} data-fired={a.fired_at ? "true" : undefined}>
            <span title={a.message ?? undefined}>{a.fired_at ? `✓ ${a.message}` : describe(a)}</span>
            <button type="button" aria-label="Delete alert" onClick={() => deleteAlert(a.id).then(refresh)}>
              ×
            </button>
          </li>
        ))}
      </ul>
      <div className="toasts" aria-live="polite">
        {toasts.map((t) => (
          <div className="toast" key={t.id}>
            {t.message}
          </div>
        ))}
      </div>
    </div>
  );
}

function describe(a: Alert): string {
  switch (a.kind) {
    case "drawdown":
      return `${a.trader} down ${a.threshold}%`;
    case "trade":
      return `${a.trader} trades ${a.symbol}`;
    case "price_above":
      return `${a.symbol} ≥ $${a.threshold}`;
    case "price_below":
      return `${a.symbol} ≤ $${a.threshold}`;
  }
}
