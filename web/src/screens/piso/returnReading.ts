import type { components } from "../../api/schema.ts";
import { monthName } from "../../format/month.ts";

type AssetReturn = components["schemas"]["AssetReturn"];

/** What the return card says: a headline, and the months «sin cuadrar» beside a percentage. */
export function returnReading(read: AssetReturn): { headline: string; notSquared: string[] } {
  const none = { notSquared: [] };
  if (read.months_missing > 0) {
    const n = read.months_missing;
    return { ...none, headline: n === 1 ? "Falta 1 mes" : `Faltan ${n} meses` };
  }
  if (read.percent === null || read.capital_cents === null)
    return { ...none, headline: "Apunta lo puesto para ver el rendimiento" };
  return {
    headline: `${read.percent.toFixed(2).replace(".", ",")} %`,
    notSquared: read.not_squared.map(monthName),
  };
}
