// Client-side checks that mirror the API's OrderIn rules, so the form can explain
// a mistake before sending anything. The server still validates everything.

const SYMBOL = /^[A-Z.]{1,10}$/;

export function normaliseSymbol(symbol: string): string {
  return symbol.trim().toUpperCase();
}

export function validateOrder(symbol: string, quantity: number): string | null {
  if (!SYMBOL.test(normaliseSymbol(symbol))) return "Enter a symbol like AAPL or BRK.B";
  if (!Number.isInteger(quantity) || quantity < 1 || quantity > 10_000) return "Quantity must be a whole number from 1 to 10,000";
  return null;
}
