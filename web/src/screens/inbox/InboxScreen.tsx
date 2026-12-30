import "./inbox.css";
import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, useRead, type Written, whileReadAgain, write } from "../../api/service.ts";
import { Held, WriteButton } from "../../controls/WriteButton.tsx";
import { AdvanceNoticeCard } from "./AdvanceNoticeCard.tsx";
import { BackupNotDoneCard, BackupTestDueCard } from "./BackupCards.tsx";
import { ByExpenseView } from "./ByExpenseView.tsx";
import { MonthTotals } from "./MonthTotals.tsx";
import { type Form, MovementRow } from "./MovementRow.tsx";
import { OneByOneView } from "./OneByOneView.tsx";
import { RecentChanges } from "./RecentChanges.tsx";
import { RepeatSuggestionCard } from "./RepeatSuggestionCard.tsx";
import { SameAsCard } from "./SameAsCard.tsx";

type Inbox = components["schemas"]["Inbox"];
type Movement = components["schemas"]["Movement"];
type Change = components["schemas"]["Change"];
type ExpectedRefund = components["schemas"]["ExpectedRefund"];
type ChosenPart = components["schemas"]["ChosenPart"];
type NoticeAnswer = components["schemas"]["AdvanceNoticeAnswer"];

/** The inbox is the app's own read, so its number here and beside «Bandeja» are always the same. */
export function InboxScreen({
  inbox,
  problem,
  refreshing,
  readInbox,
}: {
  inbox: Read<Inbox>;
  /** Why it could not be read again, while the last one read is still shown; or empty. */
  problem: string;
  /** Whether it is being read again because what is shown may be out of date. */
  refreshing: boolean;
  readInbox: () => Promise<void>;
}) {
  const [changes, readChanges] = useRead(
    "/api/changes",
    "No se han podido leer los cambios recientes.",
  );
  // Never shown failed: without them the owner can still confirm what is proposed.
  const [categories] = useRead("/api/categories", "No se han podido leer las categorías.");
  // Nor these: without them the owner can still do everything but make a transfer.
  const [assets] = useRead("/api/assets", "No se han podido leer los orígenes.");
  const [accounts] = useRead("/api/accounts", "No se han podido leer las cuentas.");
  // The summary of the last change, or why it could not be done; undo: the change it made.
  const [outcome, setOutcome] = useState<{ text: string; undo?: number }>({ text: "" });
  // The view by expense opens by default.
  const [view, setView] = useState<"expense" | "one">("expense");

  // undoable: whether the change made can itself be undone (an undo cannot). Whether the
  // service made the change.
  async function change(undoable: boolean, sent: Promise<Written<Change> | null>) {
    const answer = await sent;
    if (answer === null) return false;
    setOutcome(
      "made" in answer
        ? { text: answer.made.summary, ...(undoable && { undo: answer.made.change_id }) }
        : { text: answer.refused },
    );
    // After every change, refused ones too: only the service knows what is pending now. Until
    // it has said, a row already confirmed would still offer its Confirmar.
    await whileReadAgain(readInbox(), readChanges());
    return "made" in answer;
  }
  const confirm = (id: number) =>
    change(true, write("POST", `/api/movements/${id}/confirm`, "No se ha podido confirmar."));
  // Both ids: the card answers the question it showed, not the one asked now.
  const same = (notice: number, entered: number) =>
    change(
      true,
      write("POST", `/api/movements/${notice}/same-as`, "No se ha podido juntar.", { entered }),
    );
  const two = (notice: number, entered: number) =>
    change(
      true,
      write("POST", `/api/movements/${notice}/not-same`, "No se ha podido guardar que son dos.", {
        entered,
      }),
    );
  // The announced charge repeats: the service adds the payment, expected from that month.
  const acceptNotice = (id: number, answer: NoticeAnswer) =>
    change(
      true,
      write("POST", `/api/advance-notices/${id}/accept`, "No se ha podido añadir el pago.", answer),
    );
  const ignoreNotice = (id: number) =>
    change(
      true,
      write("POST", `/api/advance-notices/${id}/ignore`, "No se ha podido ignorar el aviso."),
    );
  // «Sí» is «Se repite» on the latest charge; «No» is remembered by merchant.
  const repeats = (movementId: number) =>
    change(
      true,
      write("POST", `/api/movements/${movementId}/recurring`, "No se ha podido añadir el pago.", {
        frequency: "monthly",
      }),
    );
  const doesNotRepeat = (merchant: string) =>
    change(
      true,
      write("POST", "/api/repeat-suggestions/dismiss", "No se ha podido guardar la respuesta.", {
        merchant,
      }),
    );
  const backupTested = () =>
    change(true, write("POST", "/api/backups/tested", "No se ha podido guardar la prueba."));
  const choose = (id: number, category: string, note: string, asset: string | null) =>
    change(
      true,
      write("PUT", `/api/movements/${id}/splits`, "No se ha podido cambiar la categoría.", {
        category,
        note,
        asset,
      }),
    );
  const refund = (id: number, refund_category: string, note: string) =>
    change(
      true,
      write("PUT", `/api/movements/${id}/splits`, "No se ha podido guardar el reembolso.", {
        refund_category,
        note,
      }),
    );
  const expect = (id: number, expected: ExpectedRefund) =>
    change(
      true,
      write(
        "PUT",
        `/api/movements/${id}/expected-refund`,
        "No se ha podido marcar por cobrar.",
        expected,
      ),
    );
  const transfer = (id: number, account: string) =>
    change(
      true,
      write("PUT", `/api/movements/${id}/transfer`, "No se ha podido marcar el traspaso.", {
        account,
      }),
    );
  // The note stays: left out, the service would clear it. A refund that went back to pending, as
  // when its expense is deleted, may have one.
  const split = ({ id, note }: Movement, parts: ChosenPart[]) =>
    change(
      true,
      write("PUT", `/api/movements/${id}/splits`, "No se ha podido repartir.", { parts, note }),
    );
  const refundOf = ({ id, note }: Movement, expense: number) =>
    change(
      true,
      write("PUT", `/api/movements/${id}/splits`, "No se ha podido cambiar el gasto.", {
        refund_of: expense,
        note,
      }),
    );
  // The rule confirms this expense and every other pending one it matches: they leave the list.
  const addRule = (match_text: string, category: string) =>
    change(
      true,
      write("POST", "/api/rules", "No se ha podido crear la regla.", {
        kind: "expense",
        match_text,
        category,
      }),
    );
  // The expense's rule gains the frequency, and confirms the pending expenses it matches.
  const repeat = (id: number, frequency: "monthly" | "yearly") =>
    change(
      true,
      write("POST", `/api/movements/${id}/recurring`, "No se ha podido marcar que se repite.", {
        frequency,
      }),
    );
  const undo = (changeId: number) =>
    change(false, write("POST", `/api/changes/${changeId}/undo`, "No se ha podido deshacer."));

  const row = (movement: Movement, under: boolean, startOpen: Form | null) => (
    <MovementRow
      key={movement.id}
      under={under}
      startOpen={startOpen}
      movement={movement}
      categories={categories.state === "read" ? categories.data.categories : null}
      assets={assets.state === "read" ? assets.data.assets : []}
      onConfirm={() => confirm(movement.id)}
      onChoose={(category, note, asset) => choose(movement.id, category, note, asset)}
      onRefund={(category, note) => refund(movement.id, category, note)}
      accounts={
        accounts.state === "read" ? accounts.data.accounts.map((account) => account.name) : null
      }
      onExpect={(expected) => expect(movement.id, expected)}
      onTransfer={(account) => transfer(movement.id, account)}
      onSplit={(parts) => split(movement, parts)}
      onOther={(expense) => refundOf(movement, expense)}
      onAddRule={addRule}
      onRepeat={(frequency) => repeat(movement.id, frequency)}
    />
  );

  const lastChangeId = outcome.undo;
  const held = problem || refreshing;
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Por revisar</p>
          <h1>Bandeja</h1>
          <p className="lede">Comprueba cada propuesta antes de confirmarla.</p>
        </div>
        {inbox.state === "read" && (
          <div className="views">
            {(["expense", "one"] as const).map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={view === name}
                onClick={() => setView(name)}
              >
                {name === "expense" ? "Por gasto" : "Una a una"}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="splitview">
        <section className="card" aria-busy={inbox.state === "reading" || refreshing}>
          <p className="info-tag" role="status">
            {problem || describe(inbox)}
          </p>
          <div className="outcome">
            <p role="status">{outcome.text}</p>
            {lastChangeId !== undefined && (
              <WriteButton
                className="link"
                aria-label="Deshacer el último cambio"
                onClick={() => undo(lastChangeId)}
              >
                Deshacer
              </WriteButton>
            )}
          </div>
          <Held value={held}>
            {inbox.state === "read" &&
              (inbox.data.same_as.length > 0 ||
                inbox.data.advance_notices.length > 0 ||
                inbox.data.repeat_suggestions.length > 0 ||
                inbox.data.backup_not_done ||
                inbox.data.backup_test_due) && (
                <ul className="rows" aria-label="Preguntas">
                  {inbox.data.backup_not_done && (
                    <BackupNotDoneCard reminder={inbox.data.backup_not_done} />
                  )}
                  {inbox.data.backup_test_due && (
                    <BackupTestDueCard
                      reminder={inbox.data.backup_test_due}
                      onTested={backupTested}
                    />
                  )}
                  {inbox.data.advance_notices.map((question) => (
                    <AdvanceNoticeCard
                      key={`notice-${question.id}`}
                      question={question}
                      categories={
                        categories.state === "read"
                          ? categories.data.categories.filter((c) => c.kind === "expense")
                          : []
                      }
                      onAccept={(category, frequency) =>
                        acceptNotice(question.id, { category, frequency })
                      }
                      onIgnore={() => ignoreNotice(question.id)}
                    />
                  ))}
                  {inbox.data.repeat_suggestions.map((suggestion) => (
                    <RepeatSuggestionCard
                      key={`repeat-${suggestion.merchant}-${suggestion.amount_cents}`}
                      suggestion={suggestion}
                      onYes={() => repeats(suggestion.movement_id)}
                      onNo={() => doesNotRepeat(suggestion.merchant)}
                    />
                  ))}
                  {inbox.data.same_as.map((question) => (
                    <SameAsCard
                      key={question.notice.id}
                      question={question}
                      onSame={() => same(question.notice.id, question.entered.id)}
                      onTwo={() => two(question.notice.id, question.entered.id)}
                    />
                  ))}
                </ul>
              )}
            {inbox.state === "read" && view === "expense" && inbox.data.movements.length > 0 && (
              <ByExpenseView
                inbox={inbox.data}
                renderRow={(movement, under) => row(movement, under, null)}
              />
            )}
            {inbox.state === "read" && view === "one" && (
              <OneByOneView
                movements={inbox.data.movements}
                // A swipe goes through no button.
                onConfirm={(movement) => !held && void confirm(movement.id)}
                renderRow={(movement, startOpen) => row(movement, false, startOpen)}
              />
            )}
          </Held>
        </section>
        <aside>
          <RecentChanges changes={changes} onUndo={undo} />
          {inbox.state === "read" && <MonthTotals totals={inbox.data.month} />}
        </aside>
      </div>
    </>
  );
}

function describe(inbox: Read<Inbox>): string {
  switch (inbox.state) {
    case "reading":
      return "Leyendo…";
    case "failed":
      return inbox.why;
    case "read":
      return inbox.data.count === 0 ? "Nada que revisar" : `${inbox.data.count} por revisar`;
  }
}
