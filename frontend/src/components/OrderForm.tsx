import { useEffect, useRef, useState, type FormEvent } from "react";
import { getQuote, placeOrder, resetYou, type Quote, type Side } from "../api";
import { normaliseSymbol, SubmitGuard, validateOrder } from "../lib/order";

const QUOTE_DEBOUNCE_MS = 300;

// Your order ticket: symbol, side, quantity and a live cost estimate (including slippage).
// A double-click is blocked by the in-flight guard; a network retry of one order reuses its
// idempotency key (see placeOrder), so the server trades it at most once.
export function OrderForm({ symbol, onSymbolChange }: { symbol: string; onSymbolChange: (s: string) => void }) {
  const guard = useRef(new SubmitGuard());
  const [side, setSide] = useState<Side>("buy");
  const [quantity, setQuantity] = useState(10);
  const [quote, setQuote] = useState<Quote | null>(null);
  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const problem = validateOrder(symbol, quantity);

  useEffect(() => {
    setQuote(null);
    if (problem) return;
    const timer = setTimeout(() => {
      getQuote(normaliseSymbol(symbol), side, quantity).then(setQuote).catch(() => setQuote(null));
    }, QUOTE_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [symbol, side, quantity, problem]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (problem || !guard.current.begin()) return;
    setSending(true);
    setMessage(null);
    try {
      const result = await placeOrder({ symbol: normaliseSymbol(symbol), side, quantity }, crypto.randomUUID());
      setMessage({
        kind: "ok",
        text: `${result.side === "buy" ? "Bought" : "Sold"} ${result.quantity} ${result.symbol} @ $${result.fill_price.toFixed(2)}`,
      });
    } catch (err) {
      setMessage({ kind: "error", text: (err as Error).message });
    } finally {
      guard.current.end();
      setSending(false);
    }
  }

  async function reset() {
    if (!confirm("Reset your account to $10,000 and clear your holdings and history?")) return;
    await resetYou().catch((err) => setMessage({ kind: "error", text: (err as Error).message }));
  }

  return (
    <form className="order-form" onSubmit={submit}>
      <div className="order-row">
        <input
          className="order-symbol"
          aria-label="Symbol"
          value={symbol}
          onChange={(e) => onSymbolChange(e.target.value.toUpperCase())}
          placeholder="AAPL"
          maxLength={10}
        />
        <div className="order-side" role="group" aria-label="Side">
          {(["buy", "sell"] as const).map((s) => (
            <button type="button" key={s} data-side={s} aria-pressed={side === s} onClick={() => setSide(s)}>
              {s === "buy" ? "Buy" : "Sell"}
            </button>
          ))}
        </div>
        <input
          className="order-qty"
          aria-label="Quantity"
          type="number"
          min={1}
          max={10_000}
          step={1}
          value={Number.isNaN(quantity) ? "" : quantity}
          onChange={(e) => setQuantity(e.target.valueAsNumber)}
        />
        <button className="order-submit" type="submit" data-side={side} disabled={!!problem || sending}>
          {sending ? "Sending…" : side === "buy" ? "Buy" : "Sell"}
        </button>
      </div>
      <div className="order-info">
        {problem ? (
          <span className="order-hint">{problem}</span>
        ) : quote ? (
          <span className="order-hint">
            ${quote.price.toFixed(2)} → est. fill ${quote.estimated_fill.toFixed(2)} · total $
            {quote.estimated_total.toLocaleString("en-US", { maximumFractionDigits: 0 })}
            {quote.source === "simulator" ? " · simulated" : ""}
          </span>
        ) : (
          <span className="order-hint">Getting a quote…</span>
        )}
        {message && (
          <span className="order-message" data-kind={message.kind} role="status">
            {message.text}
          </span>
        )}
        <button type="button" className="order-reset" onClick={reset}>
          Reset
        </button>
      </div>
    </form>
  );
}
