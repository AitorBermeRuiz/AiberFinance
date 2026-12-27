const DAY_MS = 24 * 60 * 60 * 1000;

/** What is dated ("2026-11-19") nearest to a day first, before or after it. Those as many days
 * away keep the order they came in. */
export function nearestFirst<T extends { date: string }>(dated: T[], day: string): T[] {
  // Both are read as midnight UTC, so the distance is in whole days.
  const away = ({ date }: T) => Math.abs(Date.parse(date) - Date.parse(day)) / DAY_MS;
  return dated.toSorted((a, b) => away(a) - away(b));
}
