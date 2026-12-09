import { useCallback, useEffect, useState } from "react";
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

  // After every change, refused ones too: only the service knows what is pending now.
  const load = useCallback(() => {
    fetch("/api/changes")
      .then((response) => (response.ok ? response.json() : null))
      .then((body) => body && setChanges(body.changes))
      .catch(() => {}); // the list is a convenience: the inbox says when the service is down
    fetch("/api/inbox")
      .then((response) => {
        if (!response.ok) throw new Error(`GET /api/inbox answered ${response.status}`);
        return response.json() as Promise<Inbox>;
      })
      .then(
        (inbox) => setRead({ state: "read", inbox }),
        () => setRead({ state: "failed" }),
      );
  }, []);

  useEffect(load, [load]);

  async function confirm(id: number) {
    const answer = await postChange(`/api/movements/${id}/confirm`, "No se ha podido confirmar.");
    setOutcome(
      "change" in answer
        ? { text: answer.change.summary, undo: answer.change.change_id }
        : { text: answer.refused },
    );
    load();
  }

  async function undo(changeId: number) {
    const answer = await postChange(`/api/changes/${changeId}/undo`, "No se ha podido deshacer.");
    setOutcome({ text: "change" in answer ? answer.change.summary : answer.refused });
    load();
  }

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
                onConfirm={() => confirm(movement.id)}
              />
            ))}
          </ul>
        )}
      </section>
      <RecentChanges changes={changes} onUndo={undo} />
    </>
  );
}

function MovementRow({ movement, onConfirm }: { movement: InboxMovement; onConfirm: () => void }) {
  const categories = movement.splits.map((split) => split.category ?? "Reembolso").join(", ");
  return (
    <li>
      <span className="merchant">{movement.merchant ?? "Sin comercio"}</span>
      <span className="amount">{formatCents(movement.amount_cents)}</span>
      <span className="muted">{movement.date}</span>
      <span className="muted">{categories}</span>
      <button type="button" onClick={onConfirm}>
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
