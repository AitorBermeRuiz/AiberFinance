import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, useWriting } from "../../api/service.ts";

type Changes = components["schemas"]["RecentChanges"];

const OPEN_KEY = "inbox.recentChanges.open";

// The owner's choice survives visits; a browser that refuses storage just starts closed.
function wasOpen(): boolean {
  try {
    return localStorage.getItem(OPEN_KEY) === "1";
  } catch {
    return false;
  }
}

function rememberOpen(open: boolean) {
  try {
    localStorage.setItem(OPEN_KEY, open ? "1" : "0");
  } catch {
    // Not remembered, nothing else lost.
  }
}

export function RecentChanges({
  changes,
  onUndo,
}: {
  changes: Read<Changes>;
  onUndo: (id: number) => void;
}) {
  const busy = useWriting();
  const [open, setOpen] = useState(wasOpen);
  const count = changes.state === "read" ? changes.data.changes.length : null;
  return (
    <details
      className="card changes"
      open={open}
      onToggle={(event) => {
        const now = event.currentTarget.open;
        setOpen(now);
        rememberOpen(now);
      }}
    >
      <summary>
        <h2>Cambios recientes</h2>
        {count !== null && <span className="muted">{count}</span>}
        <span className="muted toggle" aria-hidden="true">
          {open ? "Ocultar" : "Mostrar"}
        </span>
      </summary>
      {changes.state === "failed" && <p className="muted">{changes.why}</p>}
      {changes.state === "read" &&
        (changes.data.changes.length === 0 ? (
          <p className="muted">Todavía no has cambiado nada.</p>
        ) : (
          <ul className="rows" aria-label="Cambios recientes">
            {changes.data.changes.map((change) => (
              <li key={change.id}>
                <span className="summary">{change.summary}</span>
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
                <small className="muted when">{change.changed_at}</small>
              </li>
            ))}
          </ul>
        ))}
    </details>
  );
}
