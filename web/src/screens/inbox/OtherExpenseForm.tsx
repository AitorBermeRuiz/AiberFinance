import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, useReading } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";
import { shortDay } from "../../format/day.ts";
import { nearestFirst } from "./nearestFirst.ts";
import { isRefund } from "./refunds.ts";
import { SplitForm } from "./SplitForm.tsx";

type Movement = components["schemas"]["Movement"];
type PaymentSplit = components["schemas"]["PaymentSplit"];
type Candidate = components["schemas"]["Candidate"];
type Category = components["schemas"]["Category"];
type ChosenPart = components["schemas"]["ChosenPart"];

/** How many expenses show before the owner asks for the rest. */
const SHOWN = 6;

/** The expenses a refund may pay back instead, or a payment without one pays back, nearest in date
 * first: pressing one saves it. One with too little left opens the split among several, with it
 * ticked. */
export function OtherExpenseForm({
  movement,
  who,
  expenses,
  onChoose,
  onSplit,
}: {
  movement: Movement;
  who: string;
  /** The expense categories, which the split may pay back. */
  expenses: Category[];
  /** Makes the whole payment the refund of that expense, which confirms it; whether it did. */
  onChoose: (expense: number) => Promise<boolean>;
  onSplit: (parts: ChosenPart[]) => void;
}) {
  const [text, setText] = useState("");
  const [showsAll, setShowsAll] = useState(false);
  // The expense that does not hold the whole payment, once chosen.
  const [splitWith, setSplitWith] = useState<number | null>(null);
  // The expense all of it pays back now. A payment of several may still go whole to one of them.
  const now = movement.splits.length === 1 ? (movement.splits[0]?.refund_of ?? null) : null;
  // A payment that pays back none yet has no other: it is asked for its first.
  const [title, search, none] = isRefund(movement)
    ? ["Es de otro gasto", "Buscar otro gasto", "Ningún otro gasto"]
    : ["Elegir gasto", "Buscar gasto", "Ningún gasto"];
  const searched = text.trim();
  const query = new URLSearchParams([
    ...(searched ? [["q", searched]] : []),
    // Ticked, it is listed whatever its date and the search.
    ...(now === null ? [] : [["ticked", String(now)]]),
  ]).toString();
  // The last answer stays while another is on its way, with the search it answers.
  const [shown, setShown] = useState<{ searched: string; read: Read<PaymentSplit> }>({
    searched,
    read: { state: "reading" },
  });
  const readAgain = useReading(
    `/api/movements/${movement.id}/refund-candidates?${query}`,
    "No se han podido leer los gastos.",
    (read) => setShown({ searched, read }),
  );
  if (splitWith !== null)
    return (
      <SplitForm
        movement={movement}
        who={who}
        expenses={expenses}
        startWith={splitWith}
        onSplit={onSplit}
      />
    );

  const candidates = shown.read.state === "read" ? shown.read.data.candidates : [];
  const current = candidates.find((candidate) => candidate.id === now);
  const others = nearestFirst(
    candidates.filter((candidate) => candidate !== current),
    movement.date,
  );
  const listed = showsAll ? others : others.slice(0, SHOWN);
  const choose = async (expense: number) => {
    // Refused, what it had left has changed.
    if (!(await onChoose(expense))) void readAgain();
  };
  return (
    <form className="wide" aria-label={title} onSubmit={(event) => event.preventDefault()}>
      <h2>{title}</h2>
      <p className="muted">
        Elige el gasto que devuelve y queda confirmado. Aquí salen los de los 30 días anteriores;
        busca para ver cualquier otro.
      </p>
      <label>
        {search}
        <input
          type="search"
          maxLength={200}
          placeholder="Comercio o concepto"
          value={text}
          onChange={(event) => setText(event.currentTarget.value)}
        />
      </label>
      {shown.read.state === "failed" && (
        <>
          <p role="status">{shown.read.why}</p>
          <button type="button" onClick={() => void readAgain()}>
            Volver a intentarlo
          </button>
        </>
      )}
      {candidates.length > 0 && (
        <ul className="rows pressed" aria-label="Gastos">
          {current && (
            <li>
              <WriteButton unchanged="Ya es la devolución de este gasto.">
                <Expense expense={current} from={movement.date} isCurrent />
              </WriteButton>
            </li>
          )}
          {listed.map((expense) => (
            <li key={expense.id}>
              {expense.remaining_cents >= movement.amount_cents ? (
                <WriteButton onClick={() => void choose(expense.id)}>
                  <Expense expense={expense} from={movement.date} />
                </WriteButton>
              ) : (
                <button type="button" onClick={() => setSplitWith(expense.id)}>
                  <Expense
                    expense={expense}
                    from={movement.date}
                    note="No cabe: repartir en partes"
                  />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {shown.read.state === "read" && others.length === 0 && (
        <p className="muted" role="status">
          {shown.searched
            ? `${none} con «${shown.searched}» al que le quede algo por devolver.`
            : `${none} en los 30 días anteriores. Búscalo por su comercio o concepto.`}
        </p>
      )}
      {listed.length < others.length && (
        <button type="button" className="link" onClick={() => setShowsAll(true)}>
          Ver {others.length - listed.length} más
        </button>
      )}
    </form>
  );
}

/** An expense inside the button that chooses it. */
function Expense({
  expense,
  from,
  note,
  isCurrent = false,
}: {
  expense: Candidate;
  from: string;
  note?: string;
  /** What it has left would leave out this payment, so it is not said. */
  isCurrent?: boolean;
}) {
  const said = isCurrent ? "El gasto de ahora" : note;
  return (
    <>
      <span className="merchant">{expense.merchant ?? "Sin comercio"}</span>
      {!isCurrent && <span className="amount">quedan {formatCents(expense.remaining_cents)}</span>}
      <span className="muted wide">
        {shortDay(expense.date, from)}
        {said && ` · ${said}`}
      </span>
    </>
  );
}
