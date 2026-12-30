import type { components } from "../../api/schema.ts";

type FileSteps = components["schemas"]["FileSteps"];

/** One line of what a step does or found; with `progress`, how many of its questions the AI has
 * answered and how many it failed to. */
export type StepLine = {
  text: string;
  tone?: "now" | "bad";
  progress?: { answered: number; failed: number; total: number };
  /** Which column of the file each datum is in. */
  columns?: { datum: string; header: string }[];
};
export type StepColumn = {
  name: string;
  state: "pending" | "running" | "done" | "refused" | "yours";
  lines: StepLine[];
};

const STEPS = ["template", "reading", "classifying", "saving"] as const;
const NAMES = {
  template: "Plantilla",
  reading: "Lectura",
  classifying: "Clasificación",
  saving: "Guardado",
};
const DATA = [
  ["booking_date", "Fecha"],
  ["value_date", "Fecha valor"],
  ["text", "Texto"],
  ["more_text", "Más texto"],
  ["amount", "Importe"],
  ["balance", "Saldo"],
] as const;
const AT_ITS_STEP = { imported: "done", needs_review: "yours", refused: "refused" } as const;

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** A file's four steps as the panel shows them, one column each: what is being done, what was
 * found, and nothing yet in those that wait. */
export function stepColumns(steps: FileSteps): StepColumn[] {
  const at = (STEPS as readonly string[]).indexOf(steps.step);
  return STEPS.map((step, index) => {
    const here = steps.outcome === null ? "running" : AT_ITS_STEP[steps.outcome];
    const state = index < at ? "done" : index === at ? here : "pending";
    return {
      name: NAMES[step],
      state,
      lines: state === "pending" ? [] : LINES[step](steps, state),
    };
  });
}

const LINES: Record<
  (typeof STEPS)[number],
  (steps: FileSteps, state: StepColumn["state"]) => StepLine[]
> = {
  template(steps, state) {
    if (!steps.asked_columns) {
      if (steps.template) return [{ text: steps.template }];
      return state === "refused"
        ? [{ text: "Ninguna plantilla lo lee", tone: "bad" }]
        : [{ text: "Buscando una plantilla que lo lea", tone: "now" }];
    }
    const lines: StepLine[] = [
      { text: "Ninguna plantilla guardada lo lee" },
      { text: "La IA mira la cabecera y unas filas, con los números largos tapados" },
    ];
    const { columns } = steps;
    if (columns) {
      lines.push({
        text: "Columnas reconocidas",
        columns: DATA.flatMap(([key, datum]) =>
          columns[key] ? [{ datum, header: columns[key] }] : [],
        ),
      });
    } else if (state === "refused") {
      lines.push({ text: "No ha dado con las columnas", tone: "bad" });
    }
    if (steps.template) lines.push({ text: `Guardada como «${steps.template}»` });
    return lines;
  },
  reading({ lines_read, before_start }, state) {
    const lines: StepLine[] =
      lines_read === null ? [] : [{ text: count(lines_read, "línea leída", "líneas leídas") }];
    if (before_start) {
      const [one, many] = [
        "anterior al arranque, descartada",
        "anteriores al arranque, descartadas",
      ];
      lines.push({ text: count(before_start.lines, one, many) });
    }
    if (state === "running") lines.push({ text: "Leyendo el fichero", tone: "now" });
    if (state === "yours") lines.push({ text: "Falta tu visto bueno", tone: "now" });
    if (state === "refused") lines.push({ text: "Se ha parado aquí", tone: "bad" });
    return lines;
  },
  classifying({ lines_read, before_start, lines_new, expenses, payments }, state) {
    if (lines_new === null) {
      // Without an AI it is known only once saved, a step later.
      return state === "running" ? [{ text: "Buscando qué hay de nuevo", tone: "now" }] : [];
    }
    const already = (lines_read ?? lines_new) - (before_start?.lines ?? 0) - lines_new;
    const lines: StepLine[] = [
      {
        text:
          count(lines_new, "línea nueva", "líneas nuevas") +
          (already > 0 ? ` y ${count(already, "ya subida", "ya subidas")}` : ""),
      },
    ];
    for (const [what, { asked, failed, total }] of [
      ["Categorías", expenses],
      ["Cobros", payments],
    ] as const) {
      if (total === 0) continue;
      const answered = asked - failed;
      lines.push({
        text: `${what} con la IA: ${answered} de ${total}`,
        progress: { answered, failed, total },
        ...(asked < total && { tone: "now" }),
      });
    }
    const failed = expenses.failed + payments.failed;
    if (failed > 0) lines.push({ text: `${failed} sin respuesta: se deciden sin la IA` });
    if (state === "done" && expenses.total + payments.total === 0) {
      lines.push({ text: "Sin preguntas para la IA" });
    }
    return lines;
  },
  saving({ lines_new, lines_joined, movements_created }, state) {
    if (state === "running") return [{ text: "Guardando", tone: "now" }];
    if (lines_new === 0) return [{ text: "Nada nuevo que guardar" }];
    return [
      { text: count(lines_joined ?? 0, "línea juntada", "líneas juntadas") },
      { text: count(movements_created ?? 0, "movimiento nuevo", "movimientos nuevos") },
    ];
  },
};
