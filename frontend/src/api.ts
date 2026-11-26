// Client for the trading floor HTTP API. All paths are relative; in dev the Vite
// proxy forwards /api to the FastAPI backend, so the browser sees one origin.

export interface TraderInfo {
  name: string;
  lastname: string;
  model_name: string;
  kind: "human" | "agent" | "algo";
}

export interface Holding {
  symbol: string;
  quantity: number;
  price: number;
  avg_cost: number;
  market_value: number;
  unrealized_pnl: number;
}

export interface Transaction {
  symbol: string;
  quantity: number;
  price: number;
  timestamp: string;
  rationale: string;
}

export interface TimePoint {
  datetime: string;
  value: number;
}

// Mirrors the full backend payload; the dashboard renders a subset of these fields.
export interface TraderDetail extends Omit<TraderInfo, "kind"> {
  balance: number;
  strategy: string;
  portfolio_value: number;
  pnl: number;
  holdings: Holding[];
  transactions: Transaction[];
  time_series: TimePoint[];
}

export interface LogRow {
  datetime: string;
  type: string;
  message: string;
  color: string;
}

export interface MarketInfo {
  source: "massive" | "simulator";
  is_market_open: boolean;
}

// Performance stats per account (see backend/analytics.py); null where there are no sells yet.
export interface Stats {
  return_pct: number;
  max_drawdown_pct: number;
  volatility_pct: number;
  trades: number;
  win_rate_pct: number | null;
  best_trade: number | null;
  worst_trade: number | null;
}

export type AlertKind = "drawdown" | "trade" | "price_above" | "price_below";

export interface Alert {
  id: number;
  kind: AlertKind;
  trader: string | null;
  symbol: string | null;
  threshold: number | null;
  created_at: string;
  fired_at: string | null;
  message: string | null;
}

export interface FiredAlert {
  id: number;
  kind: AlertKind;
  message: string;
  fired_at: string;
}

// One message on /api/stream: every trader's detail, recent logs and stats, keyed by name,
// plus alerts fired in the last few minutes.
export interface Snapshot {
  traders: Record<string, { detail: TraderDetail; logs: LogRow[] }>;
  analytics: Record<string, Stats>;
  alerts: FiredAlert[];
}

export function getAlerts(): Promise<Alert[]> {
  return get("/api/alerts");
}

export async function createAlert(alert: { kind: AlertKind; trader?: string; symbol?: string; threshold?: number }): Promise<Alert> {
  const r = await fetch("/api/alerts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(alert),
  });
  if (!r.ok) throw new Error(await errorMessage(r));
  return r.json() as Promise<Alert>;
}

export async function deleteAlert(id: number): Promise<void> {
  const r = await fetch(`/api/alerts/${id}`, { method: "DELETE" });
  if (!r.ok && r.status !== 404) throw new Error(await errorMessage(r));
}

export type Side = "buy" | "sell";

export type Interval = "5m" | "1h" | "1d";

// One OHLC candle plus indicators; indicators are null until there is enough history.
export interface Candle {
  t: number;
  open: number;
  high: number;
  low: number;
  close: number;
  sma20: number | null;
  sma50: number | null;
  rsi14: number | null;
  bb_upper: number | null;
  bb_lower: number | null;
}

export function getCandles(symbol: string, interval: Interval, limit = 120): Promise<Candle[]> {
  return get(`/api/candles/${encodeURIComponent(symbol)}?interval=${interval}&limit=${limit}`);
}

export interface Quote {
  symbol: string;
  price: number;
  estimated_fill: number;
  estimated_total: number;
  source: "massive" | "simulator";
}

export interface OrderResult {
  order_id: string;
  symbol: string;
  side: Side;
  quantity: number;
  fill_price: number;
  notional: number;
  balance: number;
}

// The API answers errors as {"detail": "..."} (or a list of validation errors for 422).
async function errorMessage(r: Response): Promise<string> {
  try {
    const body = await r.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return body.detail.map((d: { msg: string }) => d.msg).join("; ");
  } catch {
    // not JSON; fall through
  }
  return `Request failed (${r.status})`;
}

async function get<T>(path: string): Promise<T> {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path} failed: ${r.status}`);
  return r.json() as Promise<T>;
}

export function getTraders(): Promise<TraderInfo[]> {
  return get("/api/traders");
}

export function getMarket(): Promise<MarketInfo> {
  return get("/api/market");
}

export function getQuote(symbol: string, side: Side, quantity: number): Promise<Quote> {
  const params = new URLSearchParams({ side, quantity: String(quantity) });
  return get(`/api/quote/${encodeURIComponent(symbol)}?${params}`);
}

// One Idempotency-Key per order attempt; a network retry resends the same key, so the
// server trades at most once even if the first response was lost.
export async function placeOrder(order: { symbol: string; side: Side; quantity: number }, key: string): Promise<OrderResult> {
  const send = () =>
    fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": key },
      body: JSON.stringify(order),
    });
  let r: Response;
  try {
    r = await send();
  } catch {
    r = await send(); // one retry on a network error, same key
  }
  if (!r.ok) throw new Error(await errorMessage(r));
  return r.json() as Promise<OrderResult>;
}

export async function resetYou(): Promise<void> {
  const r = await fetch("/api/you/reset", { method: "POST" });
  if (!r.ok) throw new Error(await errorMessage(r));
}
