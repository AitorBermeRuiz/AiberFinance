import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { monthName } from "../../format/month.ts";

/** What is left over in each month the upload settled, when its reminder said another figure. */
export function FirmSurpluses({ file }: { file: components["schemas"]["ImportedFile"] }) {
  return file.firm_surpluses.map(({ month, surplus_cents, reminded_cents }) => (
    <span className="wide" key={month}>
      {surplus_cents > 0
        ? `Excedente firme de ${monthName(month)}: ${formatCents(surplus_cents)}.`
        : `Al final no hay excedente en ${monthName(month)}.`}{" "}
      El recordatorio dijo {formatCents(reminded_cents)}.
    </span>
  ));
}
