import type { components } from "../../api/schema.ts";
import { type Read, useWriting } from "../../api/service.ts";

type Changes = components["schemas"]["RecentChanges"];

export function RecentChanges({
  changes,
  onUndo,
}: {
  changes: Read<Changes>;
  onUndo: (id: number) => void;
}) {
  const busy = useWriting();
  return (
    <section className="card changes">
      <h2>Cambios recientes</h2>
      {changes.state === "failed" && <p className="muted">{changes.why}</p>}
      {changes.state === "read" &&
        (changes.data.changes.length === 0 ? (
          <p className="muted">Todavía no has cambiado nada.</p>
        ) : (
          <ul className="rows" aria-label="Cambios recientes">
            {changes.data.changes.map((change) => (
              <li key={change.id}>
                <span>{change.summary}</span>
                <span className="muted">{change.changed_at}</span>
                {change.is_undo ? null : change.undone ? (
                  <span className="muted">Ya deshecho</span>
                ) : (
                  <button
                    type="button"
                    className="link"
                    disabled={busy}
                    onClick={() => onUndo(change.id)}
                  >
                    Deshacer
                  </button>
                )}
              </li>
            ))}
          </ul>
        ))}
    </section>
  );
}
