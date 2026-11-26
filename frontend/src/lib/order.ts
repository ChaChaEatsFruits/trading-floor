// Client-side checks that mirror the API's OrderIn rules, so the form can explain
// a mistake before sending anything. The server still validates everything.

const SYMBOL = /^[A-Z.]{1,10}$/;

export function normaliseSymbol(symbol: string): string {
  return symbol.trim().toUpperCase();
}

/** Synchronous in-flight flag: React state only updates on the next render, so two clicks in
 *  the same tick would both see "not sending". A plain field is checked and set at once. */
export class SubmitGuard {
  private busy = false;

  begin(): boolean {
    if (this.busy) return false;
    this.busy = true;
    return true;
  }

  end(): void {
    this.busy = false;
  }
}

export function validateOrder(symbol: string, quantity: number): string | null {
  if (!SYMBOL.test(normaliseSymbol(symbol))) return "Enter a symbol like AAPL or BRK.B";
  if (!Number.isInteger(quantity) || quantity < 1 || quantity > 10_000) return "Quantity must be a whole number from 1 to 10,000";
  return null;
}
