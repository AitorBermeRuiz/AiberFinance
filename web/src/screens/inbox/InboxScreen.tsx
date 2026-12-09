import { useCallback, useEffect, useRef, useState } from "react";
import { sendChange } from "../../api/change.ts";
import type { components } from "../../api/schema.ts";
import { MovementRow } from "./MovementRow.tsx";
import { RecentChanges } from "./RecentChanges.tsx";

type Inbox = components["schemas"]["Inbox"];
type Categories = components["schemas"]["Categories"];
type Category = components["schemas"]["Category"];
type LoggedChange = components["schemas"]["LoggedChange"];
type ExpectedRefund = components["schemas"]["ExpectedRefund"];

type InboxRead = { state: "reading" } | { state: "failed" } | { state: "read"; inbox: Inbox };

export function InboxScreen() {
  const [read, setRead] = useState<InboxRead>({ state: "reading" });
  // The summary of the last change, or why it could not be done; undo: the change it made.
  const [outcome, setOutcome] = useState<{ text: string; undo?: number }>({ text: "" });
  const [changes, setChanges] = useState<LoggedChange[]>([]);
  // While a change is on its way: a second tap would be refused and hide the first's summary.
  const [busy, setBusy] = useState(false);
  const lastLoad = useRef(0);
  const [categories, setCategories] = useState<Category[]>([]);

  useEffect(() => {
    fetch("/api/categories")
      .then((response) => (response.ok ? (response.json() as Promise<Categories>) : null))
      .then((body) => body && setCategories(body.categories))
      .catch(() => {}); // without them the owner can still confirm what is proposed
  }, []);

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

  // undoable: whether the change made can itself be undone (an undo cannot). put: the body of
  // a PUT; without one, a POST. Whether the service made the change.
  async function change(path: string, fallback: string, undoable: boolean, put?: object) {
    setBusy(true);
    const answer = await sendChange(path, fallback, put);
    setOutcome(
      "change" in answer
        ? { text: answer.change.summary, ...(undoable && { undo: answer.change.change_id }) }
        : { text: answer.refused },
    );
    setBusy(false);
    load();
    return "change" in answer;
  }
  const confirm = (id: number) =>
    change(`/api/movements/${id}/confirm`, "No se ha podido confirmar.", true);
  const choose = (id: number, category: string, note: string) =>
    change(`/api/movements/${id}/splits`, "No se ha podido cambiar la categoría.", true, {
      category,
      note,
    });
  const expect = (id: number, expected: ExpectedRefund) =>
    change(
      `/api/movements/${id}/expected-refund`,
      "No se ha podido marcar por cobrar.",
      true,
      expected,
    );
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
                categories={categories}
                busy={busy}
                onConfirm={() => confirm(movement.id)}
                onChoose={(category, note) => choose(movement.id, category, note)}
                onExpect={(expected) => expect(movement.id, expected)}
              />
            ))}
          </ul>
        )}
      </section>
      <RecentChanges changes={changes} busy={busy} onUndo={undo} />
    </>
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
