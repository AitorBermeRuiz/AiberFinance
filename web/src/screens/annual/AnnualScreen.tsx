import "./annual.css";
import { useRef, useState } from "react";
import { useRead } from "../../api/service.ts";
import { FiveYears } from "./FiveYears.tsx";
import { NetWorth } from "./NetWorth.tsx";
import { OneYear } from "./OneYear.tsx";

type View = "one" | "five";

/** The annual Summary, which is also the Budget's Year view: one year at a glance, or the
 * last five closed years side by side. */
export function AnnualScreen() {
  const [view, setView] = useState<View>("one");
  // Empty: the service says which year is this one, on its own clock.
  const [chosen, setChosen] = useState("");
  const [read] = useRead(
    chosen === "" ? "/api/budget/year" : `/api/budget/year?year=${chosen}`,
    "No se ha podido leer el Resumen anual.",
  );
  // The years last read: the picker stays while a year is read and when it cannot be.
  const lastYears = useRef<number[]>([]);
  if (read.state === "read") lastYears.current = read.data.years;
  // Until the service says which year is this one, on its own clock, none is shown.
  const shown = read.state === "read" ? read.data.year : chosen === "" ? null : Number(chosen);
  return (
    <section aria-busy={read.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Perspectiva</p>
          <h1>Resumen anual</h1>
          <p className="lede">Un año de un vistazo, o los últimos cinco años cerrados.</p>
        </div>
        {/* Always both, in place: the year picker dims in the five-year view, it never leaves. */}
        <div className="annual-controls">
          <div className="views">
            {(["one", "five"] as const).map((name) => (
              <button
                key={name}
                type="button"
                aria-pressed={view === name}
                onClick={() => setView(name)}
              >
                {name === "one" ? "Un año" : "Últimos 5 años"}
              </button>
            ))}
          </div>
          <label className={view === "five" ? "dimmed" : undefined}>
            Año
            <select
              value={shown ?? ""}
              disabled={view === "five" || shown === null}
              onChange={(event) => setChosen(event.currentTarget.value)}
            >
              {shown === null && <option value="" />}
              {[...new Set([...lastYears.current, ...(shown === null ? [] : [shown])])]
                .sort()
                .map((year) => (
                  <option key={year} value={year}>
                    {year}
                  </option>
                ))}
            </select>
          </label>
        </div>
      </div>
      {read.state !== "read" ? (
        <p className="muted" role="status">
          {read.state === "reading" ? "Leyendo…" : read.why}
        </p>
      ) : view === "one" ? (
        <OneYear year={read.data} />
      ) : (
        <FiveYears year={read.data} />
      )}
      {view === "one" && shown !== null && <NetWorth year={shown} />}
    </section>
  );
}
