import { type FormEvent, type ReactNode, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useWriting, type Written, whileReadAgain, write } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents, parseCents, typedCents } from "../../format/cents.ts";
import { formatDay } from "../../format/day.ts";

type Asset = components["schemas"]["Asset"];
type Change = components["schemas"]["Change"];
type Figure = "capital" | "loan" | "deposit";

const NOT_WRITTEN = "Sin apuntar";

/** «Lo que escribes tú»: the three figures the system does not manage. Each is written by hand,
 * reads «Sin apuntar» until then, and changes no total. Every change can be undone from here. */
export function OwnFigures({ flat, readAgain }: { flat: Asset; readAgain: () => Promise<void> }) {
  const [open, setOpen] = useState<Figure | null>(null);
  const [outcome, setOutcome] = useState({ text: "", undo: undefined as number | undefined });
  const busy = useWriting();

  async function change(sent: Promise<Written<Change> | null>, undoable = true) {
    const answer = await sent;
    if (answer === null) return false;
    const made = "made" in answer;
    setOutcome(
      made
        ? { text: answer.made.summary, undo: undoable ? answer.made.change_id : undefined }
        : { text: answer.refused, undo: undefined },
    );
    await whileReadAgain(readAgain());
    if (made) setOpen(null);
    return made;
  }
  const writeFigure = (figure: "capital_cents" | "deposit_cents", cents: number) =>
    change(
      write("PATCH", `/api/assets/${flat.id}`, "No se ha podido apuntar la cifra.", {
        [figure]: cents,
      }),
    );
  const writeBalance = (day: string, cents: number) =>
    change(
      write(
        "PUT",
        `/api/assets/${flat.id}/loan-balances/${day}`,
        "No se ha podido apuntar la deuda.",
        { amount_cents: cents },
      ),
    );
  const undo = (id: number) =>
    change(write("POST", `/api/changes/${id}/undo`, "No se ha podido deshacer el cambio."), false);

  const latest = flat.loan_balances.at(-1);
  const row = (
    figure: Figure,
    label: string,
    hint: string,
    value: ReactNode,
    written: boolean,
    action: string,
  ) => (
    <li>
      <span className="merchant">
        {label}
        <span className="muted"> · {hint}</span>
      </span>
      <span className="amount">{value}</span>
      <button
        type="button"
        className="link"
        aria-label={`${written ? "Cambiar" : "Apuntar"} ${action}`}
        disabled={busy}
        onClick={() => setOpen(figure)}
      >
        {written ? "Cambiar" : "Apuntar"}
      </button>
    </li>
  );
  return (
    <section className="card" aria-labelledby="own-figures-title">
      <h2 id="own-figures-title">Lo que escribes tú</h2>
      {outcome.text !== "" && (
        <div className="outcome-bar">
          <p role="status">{outcome.text}</p>
          {outcome.undo !== undefined && (
            <WriteButton
              className="link"
              aria-label="Deshacer el último cambio"
              onClick={() => undo(outcome.undo as number)}
            >
              Deshacer
            </WriteButton>
          )}
        </div>
      )}
      <ul className="rows">
        {row(
          "capital",
          "Lo puesto",
          "entrada, gastos de la compra y reformas",
          flat.capital_cents === null ? NOT_WRITTEN : formatCents(flat.capital_cents),
          flat.capital_cents !== null,
          "lo puesto",
        )}
        {row(
          "loan",
          "Deuda del préstamo",
          "con dos apuntes dice cuánto has devuelto",
          latest ? `${formatCents(latest.amount_cents)} · ${formatDay(latest.date)}` : NOT_WRITTEN,
          false,
          "la deuda del préstamo",
        )}
        {row(
          "deposit",
          "Fianza guardada",
          "del inquilino; no cuenta en nada",
          flat.deposit_cents === null ? NOT_WRITTEN : formatCents(flat.deposit_cents),
          flat.deposit_cents !== null,
          "la fianza",
        )}
      </ul>
      {flat.repaid && (
        <p>
          {flat.repaid.cents >= 0
            ? `Has devuelto ${formatCents(flat.repaid.cents)}`
            : `La deuda ha subido ${formatCents(-flat.repaid.cents)}`}{" "}
          desde {formatDay(flat.repaid.since)}
        </p>
      )}
      {open === "capital" && (
        <FigureForm
          label="Lo puesto"
          start={flat.capital_cents}
          isWritten={(cents) => cents === flat.capital_cents}
          onSave={(cents) => writeFigure("capital_cents", cents)}
          onCancel={() => setOpen(null)}
          onProblem={(text) => setOutcome({ text, undo: undefined })}
        />
      )}
      {open === "deposit" && (
        <FigureForm
          label="Fianza guardada"
          start={flat.deposit_cents}
          isWritten={(cents) => cents === flat.deposit_cents}
          onSave={(cents) => writeFigure("deposit_cents", cents)}
          onCancel={() => setOpen(null)}
          onProblem={(text) => setOutcome({ text, undo: undefined })}
        />
      )}
      {open === "loan" && (
        <FigureForm
          label="Deuda del préstamo"
          start={latest?.amount_cents ?? null}
          withDay
          isWritten={(cents, day) =>
            flat.loan_balances.some((b) => b.date === day && b.amount_cents === cents)
          }
          onSave={(cents, day) => writeBalance(day, cents)}
          onCancel={() => setOpen(null)}
          onProblem={(text) => setOutcome({ text, undo: undefined })}
        />
      )}
    </section>
  );
}

/** One amount in euros, and for the loan the day it was owed. Refused, it keeps what was typed.
 * Guardar is dimmed while it would change nothing. */
function FigureForm({
  label,
  start,
  withDay = false,
  isWritten,
  onSave,
  onCancel,
  onProblem,
}: {
  label: string;
  start: number | null;
  withDay?: boolean;
  /** Whether the service already has this figure (of that day). */
  isWritten: (cents: number, day: string) => boolean;
  onSave: (cents: number, day: string) => Promise<boolean>;
  onCancel: () => void;
  onProblem: (text: string) => void;
}) {
  const [typed, setTyped] = useState(start === null ? "" : typedCents(start));
  const [day, setDay] = useState("");
  const cents = parseCents(typed);
  const unchanged = cents !== null && isWritten(cents, day);

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (cents === null) {
      onProblem("Escribe la cifra en euros, como 1.234,56.");
      return;
    }
    await onSave(cents, day);
  }
  return (
    <form className="entry" aria-label={label} onSubmit={send}>
      {withDay && (
        <label>
          Fecha del apunte
          <input type="date" required value={day} onChange={(e) => setDay(e.currentTarget.value)} />
        </label>
      )}
      <label>
        {label}
        <input
          inputMode="decimal"
          placeholder="Como 1.234,56"
          required
          value={typed}
          onChange={(e) => setTyped(e.currentTarget.value)}
        />
      </label>
      <WriteButton
        type="submit"
        className="primary"
        disabled={unchanged}
        data-unchanged={unchanged || undefined}
      >
        Guardar
      </WriteButton>
      <button type="button" onClick={onCancel}>
        Cancelar
      </button>
    </form>
  );
}
