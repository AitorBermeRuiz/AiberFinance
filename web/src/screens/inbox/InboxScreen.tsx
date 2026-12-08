import { useCallback, useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type Inbox = components["schemas"]["Inbox"];
type InboxMovement = components["schemas"]["InboxMovement"];
type Change = components["schemas"]["Change"];

type InboxRead = { state: "reading" } | { state: "failed" } | { state: "read"; inbox: Inbox };

export function InboxScreen() {
  const [read, setRead] = useState<InboxRead>({ state: "reading" });
  // The summary of the last change, or why it could not be done.
  const [outcome, setOutcome] = useState("");

  // Also after a refused confirm: only the service knows what is still pending.
  const load = useCallback(() => {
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
    // null when the service cannot be reached or does not answer JSON.
    const response = await fetch(`/api/movements/${id}/confirm`, { method: "POST" }).catch(
      () => null,
    );
    const body = await response?.json().catch(() => null);
    setOutcome(
      response?.ok ? (body as Change).summary : (body?.detail ?? "No se ha podido confirmar."),
    );
    if (response?.ok) {
      setRead((current) =>
        current.state === "read" ? { ...current, inbox: without(current.inbox, id) } : current,
      );
    } else {
      load();
    }
  }

  return (
    <section className="card" aria-busy={read.state === "reading"}>
      <h1>Bandeja</h1>
      <p className="muted" role="status">
        {describe(read)}
      </p>
      <p role="status">{outcome}</p>
      {read.state === "read" && read.inbox.movements.length > 0 && (
        <ul className="rows">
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

function without(inbox: Inbox, id: number): Inbox {
  const movements = inbox.movements.filter((movement) => movement.id !== id);
  return { count: movements.length, movements };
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
