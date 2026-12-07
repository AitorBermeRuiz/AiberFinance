import { useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";

type Inbox = components["schemas"]["Inbox"];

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
    </section>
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
