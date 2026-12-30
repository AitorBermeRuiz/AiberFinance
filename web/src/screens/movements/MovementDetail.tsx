import { useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, type Written, write } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";
import { CategoryForm } from "../inbox/CategoryForm.tsx";
import { RepeatForm, RuleForm } from "../inbox/MovementRow.tsx";
import { OtherExpenseForm } from "../inbox/OtherExpenseForm.tsx";
import { isRefund, paysBackCategory, splitName } from "../inbox/refunds.ts";
import { SplitForm } from "../inbox/SplitForm.tsx";

type Category = components["schemas"]["Category"];
type ChosenPart = components["schemas"]["ChosenPart"];
type Change = components["schemas"]["Change"];
type Frequency = components["schemas"]["Marked"]["frequency"];

/** One movement in full: where it comes from (its statement line and refunds), what the
 * code or the AI proposed, and the actions that belong to it. No action edits the amount or
 * the date: a wrong movement is deleted («No existió») and entered again. */
export function MovementDetail({
  id,
  revision,
  categories,
  onChange,
  onGone,
}: {
  id: number;
  /** Changes whenever any change was made: the detail then reads itself again. */
  revision: number;
  /** Null until they arrive; the detail then offers no rule, nor the refund of a category. */
  categories: Category[] | null;
  /** Sends a change; whether the service made it. */
  onChange: (sent: Promise<Written<Change> | null>) => Promise<boolean>;
  /** The movement no longer exists. */
  onGone: () => void;
}) {
  const [read, readAgain] = useRead(`/api/movements/${id}`, "No se ha podido leer el movimiento.");
  useEffect(() => {
    if (revision > 0) void readAgain();
  }, [revision, readAgain]);
  const [form, setForm] = useState<"other" | "refund" | "repeat" | "rule" | "split" | null>(null);
  if (read.state !== "read") {
    return (
      <section className="card" aria-label="Detalle" aria-busy={read.state === "reading"}>
        <p className="muted" role="status">
          {read.state === "reading" ? "Leyendo…" : read.why}
        </p>
      </section>
    );
  }
  const movement = read.data;
  const name = movement.display_name ?? movement.merchant ?? movement.contact ?? movement.memo;
  const isExpense = movement.splits.some((split) => split.kind === "expense");
  const choices = categories?.filter((category) => category.kind === "expense") ?? [];
  // A rule looks for the bank's text, which only a captured expense has.
  const canAddRule =
    choices.length > 0 && isExpense && movement.splits.length === 1 && movement.merchant !== null;

  // As in the Inbox: a payment turned into a transfer is one again when it pays back a category.
  const canPayBack = movement.amount_cents > 0 && movement.transfer?.side !== "created";
  const paysBack = isRefund(movement) || movement.splits.some(paysBackCategory);
  const split = (parts: ChosenPart[]) =>
    void act(
      write("PUT", `/api/movements/${id}/splits`, "No se ha podido repartir.", {
        parts,
        // Left out, the service would clear it.
        note: movement.note,
      }),
    );

  async function act(sent: Promise<Written<Change> | null>, gone = false) {
    const made = await onChange(sent);
    if (!made) return false;
    if (gone) onGone();
    setForm(null);
    return true;
  }

  return (
    <section className="card" aria-label="Detalle">
      <div className="panel-header">
        <h2>{name ?? "Sin comercio"}</h2>
        <span className="amount">{formatCents(movement.amount_cents)}</span>
      </div>
      <dl>
        <Fact label="Fecha">
          {movement.date}
          {movement.time && ` ${movement.time}`}
        </Fact>
        <Fact label="Cuenta">
          {movement.card ? `${movement.account}, ${movement.card}` : movement.account}
        </Fact>
        {movement.display_name && movement.merchant && (
          <Fact label="Texto del banco">{movement.merchant}</Fact>
        )}
        {movement.contact && <Fact label="Contacto">{movement.contact}</Fact>}
        {movement.memo && <Fact label="Concepto">{movement.memo}</Fact>}
        {movement.note && <Fact label="Nota">{movement.note}</Fact>}
        <Fact label="Estado">
          {movement.status === "pending" ? "Pendiente" : "Confirmado"}
          {movement.recurring && " · ↻ Recurrente"}
        </Fact>
        <Fact label="Categoría">
          {movement.transfer
            ? `Traspaso ${movement.transfer.direction === "out" ? "a" : "desde"} ${movement.transfer.other_account}`
            : movement.splits
                .map((split) => `${splitName(split)} ${formatCents(split.amount_cents)}`)
                .join(", ")}
        </Fact>
        {movement.proposal && (
          <Fact label="Propuesta">
            {movement.proposal.reason}
            {movement.proposal.alternative &&
              "category" in movement.proposal.alternative &&
              ` La IA propone ${movement.proposal.alternative.category}.`}
          </Fact>
        )}
        <Fact label="Extracto">
          {movement.statement_line
            ? `${movement.statement_line.text}. Operación ${movement.statement_line.booking_date}${
                movement.statement_line.value_date
                  ? `, valor ${movement.statement_line.value_date}`
                  : ""
              }`
            : "Sin línea del extracto"}
        </Fact>
        {movement.refunded_cents !== null && movement.refunded_cents > 0 && (
          <Fact label="Reembolsos">
            <ul>
              {movement.refunds.map((refund) => (
                <li key={refund.movement_id}>
                  {formatCents(refund.amount_cents)} del {refund.date}
                  {refund.who && `, ${refund.who}`}
                </li>
              ))}
            </ul>
            Cuenta {formatCents(movement.remaining_cents ?? 0)} de{" "}
            {formatCents(-movement.amount_cents)}
          </Fact>
        )}
        {(movement.owed_cents ?? 0) > 0 && (
          <Fact label="Por cobrar">{formatCents(movement.owed_cents ?? 0)}</Fact>
        )}
      </dl>
      <ul className="rows">
        <li>
          <div className="actions">
            {paysBack && (
              <button
                type="button"
                aria-expanded={form === "other"}
                onClick={() => setForm(form === "other" ? null : "other")}
              >
                {isRefund(movement) ? "Es de otro gasto" : "Elegir gasto"}
              </button>
            )}
            {canPayBack && choices.length > 0 && (
              <button
                type="button"
                aria-expanded={form === "refund"}
                onClick={() => setForm(form === "refund" ? null : "refund")}
              >
                Reembolsa una categoría
              </button>
            )}
            {canPayBack && (
              <button
                type="button"
                aria-expanded={form === "split"}
                onClick={() => setForm(form === "split" ? null : "split")}
              >
                Repartir en partes
              </button>
            )}
            {canAddRule && !movement.recurring && (
              <button
                type="button"
                aria-expanded={form === "repeat"}
                onClick={() => setForm(form === "repeat" ? null : "repeat")}
              >
                Se repite
              </button>
            )}
            {canAddRule && (
              <button
                type="button"
                aria-expanded={form === "rule"}
                onClick={() => setForm(form === "rule" ? null : "rule")}
              >
                Añadir regla
              </button>
            )}
            <WriteButton
              onClick={() =>
                void act(write("DELETE", `/api/movements/${id}`, "No se ha podido borrar."), true)
              }
            >
              No existió
            </WriteButton>
          </div>
          {form === "other" && (
            <OtherExpenseForm
              movement={movement}
              who={name ?? "Sin contacto"}
              expenses={choices}
              onChoose={(expense) =>
                act(
                  write("PUT", `/api/movements/${id}/splits`, "No se ha podido cambiar el gasto.", {
                    refund_of: expense,
                    // Left out, the service would clear it.
                    note: movement.note,
                  }),
                )
              }
              onSplit={split}
            />
          )}
          {form === "split" && (
            <SplitForm
              movement={movement}
              who={name ?? "Sin contacto"}
              expenses={choices}
              onSplit={split}
            />
          )}
          {form === "refund" && (
            <CategoryForm
              label="Reembolsa una categoría"
              proposed={movement.splits[0]?.category ?? null}
              proposedNote={movement.note ?? ""}
              choices={choices}
              onChoose={(refund_category, note) =>
                void act(
                  write(
                    "PUT",
                    `/api/movements/${id}/splits`,
                    "No se ha podido guardar el reembolso.",
                    { refund_category, note },
                  ),
                )
              }
            />
          )}
          {form === "repeat" && (
            <RepeatForm
              onRepeat={(frequency: Frequency) =>
                void act(
                  write(
                    "POST",
                    `/api/movements/${id}/recurring`,
                    "No se ha podido marcar que se repite.",
                    {
                      frequency,
                    },
                  ),
                )
              }
            />
          )}
          {form === "rule" && (
            <RuleForm
              id={id}
              proposed={movement.splits[0]?.category ?? null}
              choices={choices}
              onAddRule={(match_text, category) =>
                void act(
                  write("POST", "/api/rules", "No se ha podido crear la regla.", {
                    kind: "expense",
                    match_text,
                    category,
                  }),
                )
              }
            />
          )}
        </li>
      </ul>
    </section>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="row">
      <dt className="muted">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}
