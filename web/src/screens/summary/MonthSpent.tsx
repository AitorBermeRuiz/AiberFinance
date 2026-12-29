import { type KeyboardEvent, type PointerEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { shortDay } from "../../format/day.ts";
import { budgetSentence } from "./budgetSentence.ts";

type Schemas = components["schemas"];
type Day = Schemas["DaySpent"];

/** The screen's answer: what the month has spent and what is left of its budget, how it got there
 * day by day, and the way to what waits for review. */
export function MonthSpent({
  summary,
  personal,
  budgetProblem,
  onRetryBudget,
  pending,
  onOpenInbox,
}: {
  summary: Schemas["Summary"];
  /** The month against its budget, or null when there is none to show. */
  personal: Schemas["Budget"]["personal"] | null;
  /** Why the budget could not be read, or empty. */
  budgetProblem: string;
  onRetryBudget: () => void;
  /** The Bandeja's number, or null while it is not known. */
  pending: number | null;
  onOpenInbox: () => void;
}) {
  // The day under the finger, while there is one.
  const [picked, setPicked] = useState<Day | null>(null);
  const today = summary.days.at(-1);
  const total = summary.year.find((m) => m.month === summary.month)?.expenses_cents ?? 0;
  const shown = picked ?? today;
  // Its cents are set smaller: "1.115" and ",18 €".
  const [euros, cents] = formatCents(picked?.spent_cents ?? total).split(/(?=,)/);
  const budget = personal && budgetSentence(personal);
  return (
    <section className="card spent" aria-label="Gastos del mes">
      <p className="muted">Gastos del mes{shown && ` · hasta el ${shortDay(shown.date)}`}</p>
      <p className="spent-total">
        {euros}
        <small>{cents}</small>
      </p>
      {/* It speaks of today: quiet while another day is picked. */}
      {budget && (
        <p className={picked ? "muted" : budget.over ? "over" : undefined}>{budget.text}</p>
      )}
      {budgetProblem && (
        <p>
          {budgetProblem}{" "}
          <button type="button" className="link" onClick={onRetryBudget}>
            Volver a intentarlo
          </button>
        </p>
      )}
      {today && (
        <Pace
          days={summary.days}
          today={today}
          budget={personal?.budget_cents ?? 0}
          picked={picked}
          onPick={setPicked}
        />
      )}
      <ReviewButton expenses={summary.pending_expenses} pending={pending} onOpen={onOpenInbox} />
    </section>
  );
}

/** Opens the Bandeja. With nothing waiting it stays in its place, dimmed. */
function ReviewButton({
  expenses,
  pending,
  onOpen,
}: {
  expenses: number;
  pending: number | null;
  onOpen: () => void;
}) {
  const text =
    expenses > 0
      ? `Revisar ${expenses} ${expenses === 1 ? "gasto pendiente" : "gastos pendientes"}`
      : pending
        ? `Revisar ${pending} ${pending === 1 ? "pendiente" : "pendientes"}`
        : null;
  return (
    <button
      type="button"
      className="primary"
      disabled={text === null}
      data-dimmed={text === null || undefined}
      onClick={onOpen}
    >
      {text ?? "Nada por revisar"}
    </button>
  );
}

/** The month's net spending added up day by day under its budget. Sliding over it, or the arrow
 * keys, picks a day. */
function Pace({
  days,
  today,
  budget,
  picked,
  onPick,
}: {
  days: Day[];
  today: Day;
  budget: number;
  picked: Day | null;
  onPick: (day: Day | null) => void;
}) {
  const month = today.date.slice(0, 7);
  // Day 0 of the next month is this month's last day.
  const daysInMonth = new Date(Number(month.slice(0, 4)), Number(month.slice(5)), 0).getDate();
  // Both in percent of the plot; what is highest leaves a little air over it.
  const highest = Math.max(budget, ...days.map((day) => day.spent_cents), 1) * 1.08;
  const x = (day: Day) => ((Number(day.date.slice(8)) - 1) * 100) / (daysInMonth - 1);
  const y = (cents: number) => 100 - (Math.max(cents, 0) * 100) / highest;
  const line = days.map((day) => `${x(day)},${y(day.spent_cents)}`).join(" ");
  const at = picked ?? today;

  function pick(event: PointerEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const day = Math.round(((event.clientX - box.left) / box.width) * (daysInMonth - 1));
    onPick(days[Math.max(0, Math.min(day, days.length - 1))] ?? null);
  }
  function step(event: KeyboardEvent) {
    const by = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[event.key];
    if (by === undefined) return;
    event.preventDefault(); // The arrows scroll the page too.
    onPick(days[days.indexOf(at) + by] ?? at);
  }
  return (
    <div
      className="pace"
      role="slider"
      tabIndex={0}
      aria-label="Gasto acumulado por día"
      aria-valuemin={1}
      aria-valuemax={days.length}
      aria-valuenow={days.indexOf(at) + 1}
      aria-valuetext={`${shortDay(at.date)}: ${formatCents(at.spent_cents)}`}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId);
        pick(event);
      }}
      onPointerMove={pick}
      onPointerUp={(event) => event.pointerType !== "mouse" && onPick(null)}
      onPointerCancel={() => onPick(null)}
      onPointerLeave={() => onPick(null)}
      onKeyDown={step}
      onBlur={() => onPick(null)}
    >
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <polygon points={`0,100 ${line} ${x(today)},100`} />
        <polyline points={line} />
      </svg>
      {budget > 0 && (
        <span className="pace-budget" style={{ top: `${y(budget)}%` }}>
          Presupuesto {formatCents(budget)}
        </span>
      )}
      <i style={{ left: `${x(at)}%`, top: `${y(at.spent_cents)}%` }} />
      <span className="pace-days">
        {[1, Math.ceil(daysInMonth / 2), daysInMonth].map((day) => (
          <span key={day}>{shortDay(`${month}-${String(day).padStart(2, "0")}`)}</span>
        ))}
      </span>
    </div>
  );
}
