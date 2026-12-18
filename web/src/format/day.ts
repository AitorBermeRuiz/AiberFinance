/** A day as the owner reads it: '2026-03-01' → "01/03/2026". */
export function formatDay(day: string): string {
  const [year, month, date] = day.split("-");
  return `${date}/${month}/${year}`;
}
