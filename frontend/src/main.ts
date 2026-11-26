// App entry point: build a panel per trader, then listen on one Server-Sent Events
// stream that pushes every trader's data and logs when they change. The trading
// floor runs on its own; this only reads.

import { getMarket, getTraders, type Snapshot } from "./api";
import { TraderPanel } from "./panel";
import { TraderState } from "./state";
import { initTheme } from "./theme";

initTheme(document.getElementById("btn-theme") as HTMLButtonElement);

const panelHost = document.getElementById("panels")!;
const states = new Map<string, TraderState>();
const panels = new Map<string, TraderPanel>();

async function loadMarket(): Promise<void> {
  try {
    const market = await getMarket();
    const badge = document.getElementById("market-badge")!;
    badge.dataset.source = market.source;
    document.getElementById("market-source")!.textContent =
      market.source === "massive" ? "Live market" : "Simulated";
    document.getElementById("market-status")!.textContent = market.is_market_open
      ? "Market open"
      : "Market closed";
  } catch (err) {
    console.error("market fetch failed", err);
  }
}

async function buildPanels(): Promise<void> {
  const traders = await getTraders();
  for (const info of traders) {
    const state = new TraderState(info);
    const panel = new TraderPanel(state);
    states.set(info.name, state);
    panels.set(info.name, panel);
    panelHost.append(panel.root);
    panel.mount();
  }
}

function applySnapshot(snapshot: Snapshot): void {
  for (const [name, { detail, logs }] of Object.entries(snapshot)) {
    const state = states.get(name);
    const panel = panels.get(name);
    if (!state || !panel) continue; // a trader the page didn't build a panel for
    state.recordDetail(detail);
    panel.update();
    panel.renderLogs(logs);
  }
  markLeader();
  renderReturns();
}

function renderReturns(): void {
  const list = document.getElementById("returns-list")!;
  const rows = [...states.values()]
    .map((s) => s.detail)
    .filter((d): d is NonNullable<typeof d> => d !== null)
    .map((d) => {
      const initial = d.portfolio_value - d.pnl; // each trader started with this
      return { name: d.name, pct: initial > 0 ? (d.pnl / initial) * 100 : 0 };
    })
    .sort((a, b) => b.pct - a.pct);
  list.innerHTML = "";
  for (const r of rows) {
    const li = document.createElement("li");
    li.className = "returns-row";
    const name = document.createElement("span");
    name.className = "returns-name";
    name.textContent = r.name;
    const pct = document.createElement("span");
    pct.className = "returns-pct";
    pct.dataset.trend = r.pct >= 0 ? "up" : "down";
    pct.textContent = `${r.pct >= 0 ? "+" : ""}${r.pct.toFixed(1)}%`;
    li.append(name, pct);
    list.append(li);
  }
}

function markLeader(): void {
  const values = [...states.values()].map((s) => s.detail?.portfolio_value).filter((v): v is number => v !== undefined);
  const best = Math.max(...values);
  // Only crown a single clear leader; a tie (e.g. before any trading) highlights nobody.
  const unique = values.filter((v) => v === best).length === 1;
  for (const [name, state] of states) {
    panels.get(name)!.setLeader(unique && state.detail?.portfolio_value === best);
  }
}

async function main(): Promise<void> {
  await loadMarket();
  await buildPanels();
  const stream = new EventSource("/api/stream");
  stream.onmessage = (event) => applySnapshot(JSON.parse(event.data) as Snapshot);
  // EventSource reconnects by itself; just record that the connection dropped.
  stream.onerror = () => console.warn("live stream disconnected, retrying");
}

main().catch((err) => console.error("startup failed", err));
