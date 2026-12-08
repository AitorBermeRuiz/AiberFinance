import { useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type Inbox = components["schemas"]["Inbox"];
type InboxMovement = components["schemas"]["InboxMovement"];

type InboxRead = { state: "reading" } | { state: "failed" } | { state: "read"; inbox: Inbox };

export function InboxScreen() {
  const [read, setRead] = useState<InboxRead>({ state: "reading" });

  useEffect(() => {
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

  return (
    <section className="card" aria-busy={read.state === "reading"}>
      <h1>Bandeja</h1>
      <p className="muted" role="status">
        {describe(read)}
      </p>
      {read.state === "read" && read.inbox.movements.length > 0 && (
        <ul className="movements">
          {read.inbox.movements.map((movement) => (
            <MovementRow key={movement.id} movement={movement} />
          ))}
        </ul>
      )}
    </section>
  );
}

function MovementRow({ movement }: { movement: InboxMovement }) {
  const categories = movement.splits.map((split) => split.category ?? "Reembolso").join(", ");
  return (
    <li>
      <span className="merchant">{movement.merchant ?? "Sin comercio"}</span>
      <span className="amount">{formatCents(movement.amount_cents)}</span>
      <span className="muted">{movement.date}</span>
      <span className="muted">{categories}</span>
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
