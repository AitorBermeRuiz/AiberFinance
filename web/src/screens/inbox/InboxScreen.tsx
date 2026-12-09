import { useCallback, useEffect, useRef, useState } from "react";
import { postChange } from "../../api/change.ts";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { RecentChanges } from "./RecentChanges.tsx";

type Inbox = components["schemas"]["Inbox"];
type InboxMovement = components["schemas"]["InboxMovement"];
type LoggedChange = components["schemas"]["LoggedChange"];

type InboxRead = { state: "reading" } | { state: "failed" } | { state: "read"; inbox: Inbox };

export function InboxScreen() {
  const [read, setRead] = useState<InboxRead>({ state: "reading" });
  // The summary of the last change, or why it could not be done; undo: the change it made.
  const [outcome, setOutcome] = useState<{ text: string; undo?: number }>({ text: "" });
  const [changes, setChanges] = useState<LoggedChange[]>([]);
  // While a change is on its way: a second tap would be refused and hide the first's summary.
  const [busy, setBusy] = useState(false);
  const lastLoad = useRef(0);

  // After every change, refused ones too: only the service knows what is pending now.
  const load = useCallback(() => {
    // Only the newest load may show: an older answer arriving late would bring back the past.
    const thisLoad = ++lastLoad.current;
    const newest = () => thisLoad === lastLoad.current;
    fetch("/api/changes")
      .then((response) => (response.ok ? response.json() : null))
      .then((body) => body && newest() && setChanges(body.changes))
      .catch(() => {}); // the list is a convenience: the inbox says when the service is down
    fetch("/api/inbox")
      .then((response) => {
        if (!response.ok) throw new Error(`GET /api/inbox answered ${response.status}`);
        return response.json() as Promise<Inbox>;
      })
      .then(
        (inbox) => newest() && setRead({ state: "read", inbox }),
        () => newest() && setRead({ state: "failed" }),
      );
  }, []);

  useEffect(load, [load]);

  // undoable: whether the change made can itself be undone (an undo cannot).
  async function change(path: string, fallback: string, undoable: boolean) {
    setBusy(true);
    const answer = await postChange(path, fallback);
    setOutcome(
      "change" in answer
        ? { text: answer.change.summary, ...(undoable && { undo: answer.change.change_id }) }
        : { text: answer.refused },
    );
    setBusy(false);
    load();
  }
  const confirm = (id: number) =>
    change(`/api/movements/${id}/confirm`, "No se ha podido confirmar.", true);
  const undo = (changeId: number) =>
    change(`/api/changes/${changeId}/undo`, "No se ha podido deshacer.", false);

  const lastChangeId = outcome.undo;
  return (
    <>
      <section className="card" aria-busy={read.state === "reading"}>
        <h1>Bandeja</h1>
        <p className="muted" role="status">
          {describe(read)}
        </p>
        <div className="outcome">
          <p role="status">{outcome.text}</p>
          {lastChangeId !== undefined && (
            <button
              type="button"
              aria-label="Deshacer el último cambio"
              disabled={busy}
              onClick={() => undo(lastChangeId)}
            >
              Deshacer
            </button>
          )}
        </div>
        {read.state === "read" && read.inbox.movements.length > 0 && (
          <ul className="rows" aria-label="Por revisar">
            {read.inbox.movements.map((movement) => (
              <MovementRow
                key={movement.id}
                movement={movement}
                busy={busy}
                onConfirm={() => confirm(movement.id)}
              />
            ))}
          </ul>
        )}
      </section>
      <RecentChanges changes={changes} busy={busy} onUndo={undo} />
    </>
  );
}

function MovementRow({
  movement,
  busy,
  onConfirm,
}: {
  movement: InboxMovement;
  busy: boolean;
  onConfirm: () => void;
}) {
  const categories = movement.splits.map((split) => split.category ?? "Reembolso").join(", ");
  // Money in names its contact. A transfer says neither who nor what.
  const who =
    movement.merchant ??
    movement.contact ??
    (movement.amount_cents < 0 ? "Sin comercio" : "Sin contacto");
  return (
    <li>
      <span className="merchant">{who}</span>
      <span className="amount">{formatCents(movement.amount_cents)}</span>
      <span className="muted">{movement.date}</span>
      <span className="muted">{categories}</span>
      {movement.memo && <span className="muted">{movement.memo}</span>}
      <button type="button" disabled={busy} onClick={onConfirm}>
        Confirmar
      </button>
    </li>
  );
}

function describe(read: InboxRead): string {
  switch (read.state) {
    case "reading":
      return "Leyendo…";
    case "failed":
      return "No se ha podido leer la Bandeja.";
    case "read":
      return read.inbox.count === 0 ? "Nada que revisar" : `${read.inbox.count} por revisar`;
  }
}
