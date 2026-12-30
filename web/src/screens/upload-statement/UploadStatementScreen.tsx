import type { ChangeEvent, Dispatch, SetStateAction } from "react";
import { useChange } from "../../api/connection.ts";
import type { components } from "../../api/schema.ts";
import { useRead, useUploading, useUploadSteps, whileReadAgain, write } from "../../api/service.ts";
import { useWriteControl } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";
import { formatDay } from "../../format/day.ts";
import { FirmSurpluses } from "./FirmSurpluses.tsx";
import { LoadBeforeStart, type LoadingBefore, NOT_LOADING } from "./LoadBeforeStart.tsx";
import { type Approval, ReviewNewFormat, suggestedApproval } from "./ReviewNewFormat.tsx";
import { UNANSWERED } from "./sentences.ts";
import { UploadPanel } from "./UploadPanel.tsx";

type AnsweredFile = components["schemas"]["UploadAnswer"]["files"][number];
type NeedsReview = components["schemas"]["NeedsReviewFile"];
type ImportedFile = components["schemas"]["ImportedFile"];
type RecurringChange = components["schemas"]["RecurringChange"];
type SentFile = components["schemas"]["StatementFile"];

/** The last upload: whether it is on its way, what became of it (each file's answer, or why there
 * is none), how the owner is approving its previews, by their id, and what was sent, for loading
 * what a file left out: as each file and its loading, by its position. */
type LastUpload = {
  sent: boolean;
  files: AnsweredFile[];
  outcome: string;
  approvals: Record<number, Approval>;
  contents: SentFile[];
  loadings: Record<number, LoadingBefore>;
};
export const NO_UPLOAD: LastUpload = {
  sent: false,
  files: [],
  outcome: "",
  approvals: {},
  contents: [],
  loadings: {},
};

/** Upload statement: the owner picks one or several files downloaded from the bank, in any
 * order, and reads what became of each; below, the files uploaded so far. The app keeps what
 * became of the last upload, so one that ends while the owner is on another screen is told.
 * `opened` changes when the screen is asked for again while it is open: the list is read again. */
export function UploadStatementScreen({
  last,
  setLast,
  opened,
}: {
  last: LastUpload;
  setLast: Dispatch<SetStateAction<LastUpload>>;
  opened: number;
}) {
  const [statements, readStatements] = useRead(
    "/api/statements",
    "No se han podido leer los extractos subidos.",
  );
  useChange(opened, () => void readStatements());
  const control = useWriteControl();
  const uploading = useUploading();
  const steps = useUploadSteps();
  const approvalOf = (file: NeedsReview) =>
    last.approvals[file.preview_id] ?? suggestedApproval(file);
  const loadingOf = (key: number) => last.loadings[key] ?? NOT_LOADING;
  const isSent = (file: AnsweredFile, key: number) =>
    file.outcome === "needs_review" ? approvalOf(file).sent : loadingOf(key).sent;
  // A file's new answer takes the place of the one it had.
  const replaceAnswer = (key: number, files: AnsweredFile[]) =>
    setLast((before) => ({
      ...before,
      files: before.files.flatMap((one, i) => (i === key ? files : [one])),
    }));

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const chosen = [...(input.files ?? [])];
    if (chosen.length === 0) return;
    const files = await Promise.all(
      chosen.map(async (file) => ({
        name: file.name,
        content: await base64(file),
        load_before_start: false,
      })),
    ).catch(() => null);
    input.value = ""; // so the same file can be chosen again
    if (files === null) {
      setLast((before) => ({
        ...before,
        outcome: "No se han podido leer los ficheros elegidos.",
      }));
      return;
    }
    const before = last;
    setLast({ ...NO_UPLOAD, sent: true });
    const answer = await write(
      "POST",
      "/api/statements",
      { refused: "No se han podido subir los extractos.", unanswered: UNANSWERED },
      { files },
    );
    if (answer === null) {
      setLast(before);
      return;
    }
    setLast(
      "made" in answer
        ? { ...NO_UPLOAD, files: answer.made.files, contents: files }
        : { ...NO_UPLOAD, outcome: answer.refused },
    );
    await whileReadAgain(readStatements());
  }

  /** Uploads the file again with the lines it left out: those it brought are known by now. */
  async function loadBefore(key: number) {
    const file = last.contents[key];
    if (!file) return;
    const loading = (now: LoadingBefore) =>
      setLast((before) => ({ ...before, loadings: { ...before.loadings, [key]: now } }));
    loading({ sent: true, refused: "" });
    const answer = await write(
      "POST",
      "/api/statements",
      { refused: "No se ha podido cargar lo anterior.", unanswered: UNANSWERED },
      { files: [{ ...file, load_before_start: true }] },
    );
    if (answer !== null && "made" in answer) replaceAnswer(key, answer.made.files);
    loading({ sent: false, refused: answer !== null && "refused" in answer ? answer.refused : "" });
    if (answer !== null && "made" in answer) await whileReadAgain(readStatements());
  }

  return (
    <section aria-busy={statements.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Importación</p>
          <h1>Subir extracto</h1>
          <p className="lede">Revisa qué cambia al incorporar los ficheros del banco.</p>
        </div>
      </div>
      {(last.sent || last.files.length > 0) && (
        <UploadPanel
          isUnderWay={last.sent || last.files.some(isSent)}
          files={
            last.sent
              ? steps.map((one, key) => ({
                  key,
                  steps: one,
                  result: one.detail && (
                    <div className="file-result">
                      <span className="muted">{one.detail}</span>
                    </div>
                  ),
                }))
              : last.files.map((file, key) => ({
                  // Two files may share a name; the answer keeps the order they were sent in.
                  key,
                  // Sent again, it is no longer at its end, also before its steps are read.
                  steps: isSent(file, key)
                    ? (steps[0] ?? { ...file.steps, step: "reading", outcome: null })
                    : file.steps,
                  result:
                    file.outcome === "needs_review" ? (
                      <ReviewNewFormat
                        file={file}
                        approval={approvalOf(file)}
                        change={(changed) =>
                          setLast((before) => {
                            const latest =
                              before.approvals[file.preview_id] ?? suggestedApproval(file);
                            const approval = { ...latest, ...changed };
                            return {
                              ...before,
                              approvals: { ...before.approvals, [file.preview_id]: approval },
                            };
                          })
                        }
                        onApproved={async (files) => {
                          replaceAnswer(key, files);
                          await whileReadAgain(readStatements());
                        }}
                      />
                    ) : (
                      <div className="file-result">
                        <span className="muted">
                          {file.outcome === "imported" ? file.summary : file.detail}
                        </span>
                        <LoadBeforeStart
                          file={file}
                          refused={loadingOf(key).refused}
                          load={() => void loadBefore(key)}
                        />
                        {file.outcome === "imported" && file.warning && <span>{file.warning}</span>}
                        {file.outcome === "imported" && <BudgetChanges file={file} />}
                        {file.outcome === "imported" && <FirmSurpluses file={file} />}
                        {file.outcome === "imported" && <RecurringChanges file={file} />}
                      </div>
                    ),
                }))
          }
        />
      )}
      <div className="splitview">
        <section className="card">
          <label className="entry">
            Ficheros del banco
            <input type="file" multiple {...control} onChange={upload} />
          </label>
          <p role="status">
            {uploading
              ? "Subiendo. Cuando termine, verás el resumen."
              : [last.outcome, statements.state === "failed" && statements.why]
                  .filter(Boolean)
                  .join(" ")}
          </p>
        </section>
        {statements.state === "read" && statements.data.statements.length > 0 && (
          <section className="card">
            <h2>Extractos subidos</h2>
            <ul className="rows" aria-label="Extractos subidos">
              {statements.data.statements.map((statement) => (
                <li key={statement.id}>
                  <span className="merchant wide">{statement.file_name}</span>
                  <span className="muted">hasta el {formatDay(statement.covers_until)}</span>
                  <span>{statement.account}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </section>
  );
}

/** What the upload changed of what each expense category spent, per month: before and after,
 * and how far past its cap it went, when it did. */
function BudgetChanges({ file }: { file: ImportedFile }) {
  if (file.categories_changed.length === 0) {
    return <span className="muted wide">Nada cambia en el presupuesto.</span>;
  }
  return (
    <ul className="rows wide" aria-label={`Presupuesto tras ${file.file_name}`}>
      {file.categories_changed.map((changed) => (
        <li key={changed.month + changed.category}>
          <span className="merchant">
            {changed.category} · {changed.month.split("-").reverse().join("/")}
          </span>
          <span className="amount">
            {formatCents(changed.before_cents)} → {formatCents(changed.after_cents)}
          </span>
          {changed.over_cap_cents !== null && (
            <span className="wide">Pasa su tope en {formatCents(changed.over_cap_cents)}</span>
          )}
        </li>
      ))}
    </ul>
  );
}

/** The recurring payments the upload declared «No llegó», and those whose charge arrived with
 * another amount. */
function RecurringChanges({ file }: { file: ImportedFile }) {
  const month = (change: RecurringChange) => change.month.split("-").reverse().join("/");
  if (
    file.recurring_missed.length +
      file.recurring_changed.length +
      file.repeat_suggestions.length ===
    0
  )
    return null;
  return (
    <ul className="rows wide" aria-label={`Pagos recurrentes tras ${file.file_name}`}>
      {file.recurring_missed.map((change) => (
        <li key={`missed${change.month}${change.display_name}`}>
          <span className="merchant">{change.display_name}</span>
          <span className="amount">{formatCents(change.amount_cents)}</span>
          <span className="wide">No llegó en {month(change)}</span>
        </li>
      ))}
      {file.repeat_suggestions.map((suggestion) => (
        <li key={`repeat${suggestion.merchant}${suggestion.amount_cents}`}>
          <span className="merchant">{suggestion.merchant}</span>
          <span className="amount">{formatCents(suggestion.amount_cents)}</span>
          <span className="wide">¿Se repite cada mes? Responde en la bandeja</span>
        </li>
      ))}
      {file.recurring_changed.map((change) => (
        <li key={`changed${change.month}${change.display_name}`}>
          <span className="merchant">{change.display_name}</span>
          <span className="amount">{formatCents(change.amount_cents)}</span>
          <span className="wide">
            Llegó con otro importe en {month(change)} · antes{" "}
            {formatCents(change.previous_amount_cents ?? 0)}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** A file's bytes in base64, as the service takes them: a bank's file is not always UTF-8. */
function base64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    // A data URL: "data:<type>;base64,<the bytes>".
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
