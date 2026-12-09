// "always": Spanish leaves four-digit amounts ungrouped by default ("1234,56 €").
const euros = new Intl.NumberFormat("es-ES", {
  style: "currency",
  currency: "EUR",
  useGrouping: "always",
});

/** Integer cents from the API, as the owner reads them: -1240 → "-12,40 €". */
export function formatCents(cents: number): string {
  return euros.format(cents / 100);
}

/** Euros as the owner types them, in integer cents: "12,40" → 1240; null when it is not an
 * amount. Read from the text, never through a float, so no cent is lost (ADR 0007). */
export function parseCents(typed: string): number | null {
  const match = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(typed.trim());
  if (!match) return null;
  return Number(match[1]) * 100 + Number((match[2] ?? "").padEnd(2, "0"));
}
