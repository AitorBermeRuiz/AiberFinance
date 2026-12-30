import { describe, expect, test } from "vitest";
import type { components } from "../../api/schema.ts";
import { stepColumns } from "./stepColumns.ts";

type FileSteps = components["schemas"]["FileSteps"];

const NONE = { total: 0, asked: 0, failed: 0 };
const steps = (known: Partial<FileSteps>): FileSteps => ({
  file_name: "extracto.xls",
  step: "waiting",
  outcome: null,
  detail: null,
  template: null,
  asked_columns: false,
  columns: null,
  lines_read: null,
  lines_new: null,
  expenses: NONE,
  payments: NONE,
  lines_joined: null,
  movements_created: null,
  ...known,
});
const states = (known: Partial<FileSteps>) => stepColumns(steps(known)).map((c) => c.state);
const texts = (known: Partial<FileSteps>) =>
  stepColumns(steps(known)).map((c) => c.lines.map((line) => line.text));

describe("the steps of a file", () => {
  test("none has started while the file waits", () => {
    expect(states({})).toEqual(["pending", "pending", "pending", "pending"]);
  });

  test("a known template never says that the AI is asked for the columns", () => {
    const known = { step: "classifying", template: "Openbank, cuenta", lines_read: 3 } as const;
    expect(states(known)).toEqual(["done", "done", "running", "pending"]);
    expect(texts(known)[0]).toEqual(["Openbank, cuenta"]);
  });

  test("the questions to the AI are counted, and those it does not answer told", () => {
    const expenses = { total: 4, asked: 2, failed: 1 };
    const known = { step: "classifying", lines_read: 6, lines_new: 5, expenses } as const;
    expect(texts(known)[2]).toEqual([
      "5 líneas nuevas y 1 ya subida",
      "Categorías con la IA: 1 de 4",
      "1 sin respuesta: se deciden sin la IA",
    ]);
  });

  test("the lines left out are told where the file is read, and are no line already uploaded", () => {
    const before_start = { lines: 3, start_date: "2026-11-01" };
    const known = { step: "saving", lines_read: 6, lines_new: 2, before_start } as const;
    expect(texts(known)[1]).toEqual(["6 líneas leídas", "3 anteriores al arranque, descartadas"]);
    expect(texts(known)[2]?.[0]).toBe("2 líneas nuevas y 1 ya subida");
  });

  test("a bar shows the questions without an answer apart from the answered ones", () => {
    const payments = { total: 20, asked: 20, failed: 5 };
    const known = { step: "saving", lines_read: 20, lines_new: 20, payments } as const;
    const bar = stepColumns(steps(known))[2]?.lines[1];
    expect(bar?.text).toBe("Cobros con la IA: 15 de 20");
    expect(bar?.progress).toEqual({ answered: 15, failed: 5, total: 20 });
    // Every question is settled: nothing is still being asked.
    expect(bar?.tone).toBeUndefined();
  });

  test("a new format shows its columns and waits for the owner", () => {
    const columns = { booking_date: "Fecha op.", text: "Concepto", amount: "Importe EUR" };
    const known = {
      step: "reading",
      outcome: "needs_review",
      asked_columns: true,
      columns,
      lines_read: 1,
    } as const;
    expect(states(known)).toEqual(["done", "yours", "pending", "pending"]);
    expect(stepColumns(steps(known))[0]?.lines.at(-1)?.columns).toEqual([
      { datum: "Fecha", header: "Fecha op." },
      { datum: "Texto", header: "Concepto" },
      { datum: "Importe", header: "Importe EUR" },
    ]);
    expect(texts(known)[1]).toEqual(["1 línea leída", "Falta tu visto bueno"]);
  });

  test("a refused file stops at its step", () => {
    const known = { step: "template", outcome: "refused", asked_columns: true } as const;
    expect(states(known)).toEqual(["refused", "pending", "pending", "pending"]);
    expect(texts(known)[0]?.at(-1)).toBe("No ha dado con las columnas");
  });

  test("a step that ended is never still at work", () => {
    expect(texts({ step: "saving", lines_read: 2 })[2]).toEqual([]);
  });

  test("a file with nothing new says so", () => {
    const known = { step: "saving", outcome: "imported", lines_read: 2, lines_new: 0 } as const;
    expect(texts(known).slice(2)).toEqual([
      ["0 líneas nuevas y 2 ya subidas", "Sin preguntas para la IA"],
      ["Nada nuevo que guardar"],
    ]);
  });
});
