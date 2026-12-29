/** A day as the owner reads it: '2026-03-01' → "01/03/2026". */
export function formatDay(day: string): string {
  const [year, month, date] = day.split("-");
  return `${date}/${month}/${year}`;
}

const dayAndMonth = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short" });
const dayMonthAndYear = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium" });

/** A day in a few words: '2026-12-06' → "6 dic". Given another day, it says its year when it is
 * not that one's: "6 dic 2025". */
export function shortDay(day: string, from = day): string {
  const format = day.slice(0, 4) === from.slice(0, 4) ? dayAndMonth : dayMonthAndYear;
  // Noon, so no time zone moves a date into the day before.
  return format.format(new Date(`${day}T12:00`));
}
