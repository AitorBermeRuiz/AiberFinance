import { formatCents } from "../../format/cents.ts";

/** What the paid total includes when a yearly payment fell in the month, so an odd month
 * explains itself; null when none did. */
export function yearlyNote(
  paid: { name: string; cents: number; yearly: boolean }[],
): string | null {
  const yearly = paid.filter((line) => line.yearly);
  if (yearly.length === 0) return null;
  return `Incluye ${yearly.map((line) => `${line.name} anual: ${formatCents(line.cents)}`).join("; ")}.`;
}
