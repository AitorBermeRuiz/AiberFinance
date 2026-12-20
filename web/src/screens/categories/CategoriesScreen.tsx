import "./categories.css";
import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, useWriting, type Written, whileReadAgain, write } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { RecentChanges } from "../inbox/RecentChanges.tsx";
import { type Category, CategoryForm, type Mode } from "./CategoryForms.tsx";
import { CategoryName } from "./CategoryName.tsx";
import { Origins } from "./Origins.tsx";

type Change = components["schemas"]["Change"];

/** The categories the system classifies into, and the cap of each expense one: the list, and the
 * form that adds one or changes the one chosen. Every change can be undone from the recent ones. */
export function CategoriesScreen() {
  const [categories, readCategories] = useRead(
    "/api/categories",
    "No se han podido leer las categorías.",
  );
  const [changes, readChanges] = useRead(
    "/api/changes",
    "No se han podido leer los cambios recientes.",
  );
  const [assets, readAssets] = useRead("/api/assets", "No se han podido leer los orígenes.");
  const [outcome, setOutcome] = useState("");
  const [mode, setMode] = useState<Mode>({ form: "new" });
  const busy = useWriting();
  // Noon, as the budget does: no time zone moves the first of the month into the month before.
  const month = new Date().toLocaleDateString("sv-SE").slice(0, 7);

  // Whether the service made the change. After every change, refused ones too: only the service
  // knows which categories there are now. A form that empties once its change is made does so with
  // the status, not after the read: what is typed while the list arrives is kept.
  async function change(sent: Promise<Written<Change> | null>, clear = () => {}) {
    const answer = await sent;
    if (answer === null) return false;
    setOutcome("made" in answer ? answer.made.summary : answer.refused);
    if ("made" in answer) clear();
    await whileReadAgain(readCategories(), readChanges());
    return "made" in answer;
  }
  // The form goes back to a new category once its change is made.
  const done = async (sent: Promise<Written<Change> | null>, clear?: () => void) => {
    const made = await change(sent, clear);
    if (made) setMode({ form: "new" });
    return made;
  };
  // Adding an origin is no change to undo: the service answers the asset, not a change.
  async function addOrigin(name: string, clear: () => void) {
    const answer = await write("POST", "/api/assets", "No se ha podido añadir el origen.", {
      name,
    });
    if (answer === null) return false;
    setOutcome("made" in answer ? `Añadido el origen «${answer.made.name}».` : answer.refused);
    if ("made" in answer) clear();
    await whileReadAgain(readAssets());
    return "made" in answer;
  }
  const undo = (id: number) =>
    change(write("POST", `/api/changes/${id}/undo`, "No se ha podido deshacer."));

  const list = categories.state === "read" ? categories.data.categories : [];
  return (
    <section aria-busy={categories.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Clasificación</p>
          <h1>Categorías</h1>
          <p className="lede">
            Las categorías en las que se clasifica y el tope mensual de cada gasto.
          </p>
        </div>
      </div>
      <div className="splitview categories">
        <div>
          <section className="card">
            <h2>Categorías de gasto</h2>
            <p role="status">{categories.state === "failed" ? categories.why : outcome}</p>
            <Rows
              label="Categorías de gasto"
              categories={list.filter((c) => c.kind === "expense")}
              busy={busy}
              onMode={setMode}
            />
          </section>
          <section className="card">
            <h2>Categorías de ingresos</h2>
            <Rows
              label="Categorías de ingresos"
              categories={list.filter((c) => c.kind === "income")}
              busy={busy}
              onMode={setMode}
            />
            <h3>Orígenes de Rentas</h3>
            <Origins assets={assets.state === "read" ? assets.data.assets : []} onAdd={addOrigin} />
          </section>
        </div>
        <aside>
          <CategoryForm
            // A new form for each choice, filled with it.
            key={mode.form === "new" ? "new" : `${mode.form}-${mode.category.id}`}
            mode={mode}
            categories={list}
            month={month}
            onAdd={(category, clear) =>
              done(
                write("POST", "/api/categories", "No se ha podido añadir la categoría.", category),
                clear,
              )
            }
            onEdit={(id, patch) =>
              done(
                write(
                  "PATCH",
                  `/api/categories/${id}`,
                  "No se ha podido cambiar la categoría.",
                  patch,
                ),
              )
            }
            onCap={(id, cap) =>
              done(
                write("PUT", `/api/categories/${id}/cap`, "No se ha podido guardar el tope.", cap),
              )
            }
            onRetire={(id, mergeInto) =>
              done(
                write(
                  "POST",
                  `/api/categories/${id}/retire`,
                  "No se ha podido retirar la categoría.",
                  { merge_into: mergeInto },
                ),
              )
            }
            onCancel={() => setMode({ form: "new" })}
            onOutcome={setOutcome}
          />
          <RecentChanges changes={changes} onUndo={undo} />
        </aside>
      </div>
    </section>
  );
}

function Rows({
  label,
  categories,
  busy,
  onMode,
}: {
  label: string;
  categories: Category[];
  busy: boolean;
  onMode: (mode: Mode) => void;
}) {
  return (
    <ul className="rows" aria-label={label}>
      {categories.map((category) => (
        <li key={category.id}>
          <span className="merchant">
            <CategoryName name={category.name} />
          </span>
          {category.kind === "expense" && (
            <span className="muted caps">
              {category.cap_cents === null ? "Sin tope" : formatCents(category.cap_cents)}
            </span>
          )}
          <div className="actions">
            <button
              type="button"
              className="link"
              disabled={busy}
              aria-label={`Editar ${category.name}`}
              onClick={() => onMode({ form: "edit", category })}
            >
              Editar
            </button>
            {category.kind === "expense" && (
              <button
                type="button"
                className="link"
                disabled={busy}
                aria-label={`Tope de ${category.name}`}
                onClick={() => onMode({ form: "cap", category })}
              >
                Tope
              </button>
            )}
            {!category.fixed && (
              <button
                type="button"
                className="link muted"
                disabled={busy}
                aria-label={`Retirar ${category.name}`}
                onClick={() => onMode({ form: "retire", category })}
              >
                Retirar
              </button>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
