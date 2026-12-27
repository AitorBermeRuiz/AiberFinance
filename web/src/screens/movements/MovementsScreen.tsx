import "../inbox/inbox.css";
import "./movements.css";
import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, type Written, whileReadAgain, write } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";
import { spanishMonth } from "../../format/month.ts";
import { MovementDetail } from "./MovementDetail.tsx";

type Movement = components["schemas"]["Movement"];
type Change = components["schemas"]["Change"];

/** This month in Madrid as "2026-12": the month the list opens on. */
const thisMonth = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid", year: "numeric", month: "2-digit" })
    .format(new Date())
    .slice(0, 7);

/** What the owner called the movement, else what the bank wrote. */
export function nameOf(movement: Movement): string {
  return (
    movement.display_name ??
    movement.merchant ??
    movement.contact ??
    movement.memo ??
    "Sin comercio"
  );
}

/** Anything that was recorded, found by month, account, category, state and text, newest first;
 * a movement opens its detail with the actions that belong to it. */
export function MovementsScreen({
  initialMonth,
  initialCategory,
}: {
  /** The month to open on; "" is this one. */
  initialMonth: string;
  initialCategory: string;
}) {
  const [filters, setFilters] = useState({
    month: initialMonth || thisMonth(),
    account: "",
    category: initialCategory,
    status: "",
    text: "",
  });
  const query = new URLSearchParams(
    Object.entries(filters).filter(([, value]) => value !== ""),
  ).toString();
  const [movements, readMovements] = useRead(
    `/api/movements?${query}`,
    "No se han podido leer los movimientos.",
  );
  const [categories] = useRead("/api/categories", "No se han podido leer las categorías.");
  const [accounts] = useRead("/api/accounts", "No se han podido leer las cuentas.");
  const [open, setOpen] = useState<number | null>(null);
  // The summary of the last change, or why it could not be done; undo: the change it made.
  const [outcome, setOutcome] = useState<{ text: string; undo?: number }>({ text: "" });
  // Counts the changes made: the open detail reads itself again on each.
  const [revision, setRevision] = useState(0);

  /** Whether the service made the change; the list is read again either way, as only the
   * service knows what is there now. */
  async function change(undoable: boolean, sent: Promise<Written<Change> | null>) {
    const answer = await sent;
    if (answer === null) return false;
    setOutcome(
      "made" in answer
        ? { text: answer.made.summary, ...(undoable && { undo: answer.made.change_id }) }
        : { text: answer.refused },
    );
    setRevision((n) => n + 1);
    await whileReadAgain(readMovements());
    return "made" in answer;
  }
  const undo = (changeId: number) =>
    change(false, write("POST", `/api/changes/${changeId}/undo`, "No se ha podido deshacer."));
  const set = (name: keyof typeof filters) => (value: string) =>
    setFilters({ ...filters, [name]: value });

  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Todo lo apuntado</p>
          <h1>Movimientos</h1>
          <p className="lede">Busca cualquier movimiento y mira de dónde sale.</p>
        </div>
      </div>
      <div className="splitview">
        <section className="card" aria-busy={movements.state === "reading"}>
          <form className="filters" aria-label="Filtros" onSubmit={(e) => e.preventDefault()}>
            <label>
              Mes
              <input
                type="month"
                name="month"
                value={filters.month}
                onChange={(e) => set("month")(e.currentTarget.value)}
              />
              {/* The native picker writes the month in the browser's language. */}
              {filters.month && <small className="muted">{spanishMonth(filters.month)}</small>}
            </label>
            <label>
              Cuenta
              <select
                name="account"
                value={filters.account}
                onChange={(e) => set("account")(e.currentTarget.value)}
              >
                <option value="">Todas</option>
                {accounts.state === "read" &&
                  accounts.data.accounts.map((account) => (
                    <option key={account.name}>{account.name}</option>
                  ))}
              </select>
            </label>
            <label>
              Categoría
              <select
                name="category"
                value={filters.category}
                onChange={(e) => set("category")(e.currentTarget.value)}
              >
                <option value="">Todas</option>
                {categories.state === "read" &&
                  categories.data.categories.map((category) => (
                    <option key={`${category.kind}-${category.name}`}>{category.name}</option>
                  ))}
              </select>
            </label>
            <label>
              Estado
              <select
                name="status"
                value={filters.status}
                onChange={(e) => set("status")(e.currentTarget.value)}
              >
                <option value="">Todos</option>
                <option value="pending">Pendiente</option>
                <option value="confirmed">Confirmado</option>
              </select>
            </label>
            <label>
              Texto
              <input
                type="search"
                name="text"
                maxLength={200}
                placeholder="Comercio, contacto o nota"
                value={filters.text}
                onChange={(e) => set("text")(e.currentTarget.value)}
              />
            </label>
          </form>
          <p className="info-tag" role="status">
            {movements.state === "reading"
              ? "Leyendo…"
              : movements.state === "failed"
                ? movements.why
                : `${movements.data.length} ${movements.data.length === 1 ? "movimiento" : "movimientos"}`}
          </p>
          <div className="outcome">
            <p role="status">{outcome.text}</p>
            {outcome.undo !== undefined && (
              <WriteButton
                className="link"
                aria-label="Deshacer el último cambio"
                onClick={() => outcome.undo !== undefined && undo(outcome.undo)}
              >
                Deshacer
              </WriteButton>
            )}
          </div>
          {movements.state === "read" && (
            <ul className="rows" aria-label="Movimientos">
              {movements.data.map((movement) => (
                <li key={movement.id}>
                  <span className="merchant">
                    {nameOf(movement)}
                    {movement.recurring && (
                      <span
                        className="recurring-mark"
                        role="img"
                        aria-label="Recurrente"
                        title="Recurrente"
                      >
                        {" "}
                        ↻
                      </span>
                    )}
                  </span>
                  <span className="amount">{formatCents(movement.amount_cents)}</span>
                  <span className="muted">{movement.date}</span>
                  <span className="muted">
                    {movement.transfer
                      ? "Traspaso"
                      : movement.splits.map((split) => split.category ?? "Reembolso").join(", ")}
                    {" · "}
                    {movement.status === "pending" ? "Pendiente" : "Confirmado"}
                    {movement.reconciled && " · Cuadrado"}
                  </span>
                  <button
                    type="button"
                    aria-expanded={open === movement.id}
                    onClick={() => setOpen(open === movement.id ? null : movement.id)}
                  >
                    Ver detalle
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
        <aside>
          {open === null ? (
            <p className="card muted detail-hint">Elige un movimiento para ver aquí su detalle.</p>
          ) : (
            <MovementDetail
              key={open}
              id={open}
              revision={revision}
              categories={categories.state === "read" ? categories.data.categories : null}
              onChange={(sent) => change(true, sent)}
              onGone={() => setOpen(null)}
            />
          )}
        </aside>
      </div>
    </>
  );
}
