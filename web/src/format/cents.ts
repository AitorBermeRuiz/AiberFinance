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
