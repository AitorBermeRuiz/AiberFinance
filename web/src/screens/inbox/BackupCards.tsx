import type { components } from "../../api/schema.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatDay } from "../../format/day.ts";

type BackupReminder = components["schemas"]["BackupReminder"];

/** «Copia sin hacer»: two days without a backup confirmed outside the server. It has no button, as
 * only the next confirmation removes it. */
export function BackupNotDoneCard({ reminder: { last } }: { reminder: BackupReminder }) {
  return (
    <li aria-label="Copia sin hacer">
      <h2 className="wide">Copia sin hacer</h2>
      <p className="muted wide">
        {last === null
          ? "Todavía no hay ninguna copia confirmada fuera del servidor."
          : `La última copia confirmada fuera del servidor es del ${formatDay(last)}.`}{" "}
        Este aviso se quita solo con la próxima.
      </p>
    </li>
  );
}

/** «Toca probar una copia»: three months since the last restore test. */
export function BackupTestDueCard({
  reminder: { last },
  onTested,
}: {
  reminder: BackupReminder;
  onTested: () => void;
}) {
  return (
    <li aria-label="Toca probar una copia">
      <h2 className="wide">Toca probar una copia</h2>
      <p className="muted wide">
        {last === null
          ? "Todavía no has probado ninguna."
          : `La última la probaste el ${formatDay(last)}.`}{" "}
        Los pasos están en docs/backups.md, en «Test one».
      </p>
      <div className="actions">
        <WriteButton className="primary" onClick={onTested}>
          Ya la he probado
        </WriteButton>
      </div>
    </li>
  );
}
