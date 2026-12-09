import type { components } from "../../api/schema.ts";

type LoggedChange = components["schemas"]["LoggedChange"];

export function RecentChanges({
  changes,
  busy,
  onUndo,
}: {
  changes: LoggedChange[];
  busy: boolean;
  onUndo: (id: number) => void;
}) {
  return (
    <section className="card">
      <h2>Cambios recientes</h2>
      {changes.length === 0 ? (
        <p className="muted">Todavía no has cambiado nada.</p>
      ) : (
        <ul className="rows" aria-label="Cambios recientes">
          {changes.map((change) => (
            <li key={change.id}>
              <span>{change.summary}</span>
              <span className="muted">{change.changed_at}</span>
              {change.is_undo ? null : change.undone ? (
                <span className="muted">Ya deshecho</span>
              ) : (
                <button type="button" disabled={busy} onClick={() => onUndo(change.id)}>
                  Deshacer
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
