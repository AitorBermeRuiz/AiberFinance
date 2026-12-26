import type { FormEvent } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, useUploading, write } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";
import { formatDay } from "../../format/day.ts";
import { UNANSWERED } from "./sentences.ts";

type NeedsReview = components["schemas"]["NeedsReviewFile"];
type Answered = components["schemas"]["UploadAnswer"]["files"];

/** What the owner has chosen for a preview, and why its last approval was refused, or empty. The
 * app keeps it with the preview, so a retry after coming back goes to the same account. */
export type Approval = {
  creating: boolean;
  name: string;
  startDate: string;
  existing: string;
  refused: string;
  /** Whether it is on its way: its file's steps are then the ones of the upload. */
  sent: boolean;
};
export const suggestedApproval = ({ suggested_account }: NeedsReview): Approval => ({
  creating: true,
  name: suggested_account.name,
  startDate: suggested_account.start_date,
  existing: "",
  refused: "",
  sent: false,
});

/** A file of a format no template reads: what the AI's template reads of it, and the account it
 * goes to, the one suggested or one that exists, for the owner to approve. Approving saves the
 * template, so the bank's next file is read without the AI. */
export function ReviewNewFormat({
  file,
  approval,
  change,
  onApproved,
}: {
  file: NeedsReview;
  approval: Approval;
  change: (changed: Partial<Approval>) => void;
  onApproved: (files: Answered) => void;
}) {
  const suggested = file.suggested_account;
  const [accounts, readAccounts] = useRead("/api/accounts", "No se han podido leer las cuentas.");
  const { creating, name, startDate, existing, refused } = approval;
  const uploading = useUploading();
  const banks =
    accounts.state === "read" ? accounts.data.accounts.filter((a) => a.kind === "bank") : [];

  async function approve(event: FormEvent) {
    event.preventDefault();
    change({ refused: "", sent: true }); // and keeps what is sent, also for a form nobody touched
    const chosen = creating
      ? {
          new_account: {
            name,
            start_date: startDate,
            opening_balance_cents: suggested.opening_balance_cents,
          },
        }
      : { account: existing };
    const answer = await write(
      "POST",
      `/api/statements/previews/${file.preview_id}/accept`,
      { refused: "No se ha podido aprobar el formato.", unanswered: UNANSWERED },
      chosen,
    );
    if (answer !== null && "made" in answer) onApproved(answer.made.files);
    else change({ refused: answer?.refused ?? "", sent: false });
  }

  return (
    <div className="file-result">
      <span className="muted">
        No se conocía este formato. La IA propone leerlo así: {file.lines_read}{" "}
        {file.lines_read === 1 ? "línea" : "líneas"}. Revisa las primeras y elige la cuenta.
      </span>
      <ul className="rows" aria-label={`Vista previa de ${file.file_name}`}>
        {file.lines.map((line, index) => (
          // Identical lines may share day, text and amount: the preview keeps their order.
          <li key={index}>
            <span className="merchant">{line.text}</span>
            <span className="amount">{formatCents(line.amount_cents)}</span>
            <span className="muted">{formatDay(line.date)}</span>
          </li>
        ))}
      </ul>
      <form className="entry" onSubmit={approve}>
        <label>
          <span>
            <input type="radio" checked={creating} onChange={() => change({ creating: true })} />{" "}
            Crear la cuenta sugerida
          </span>
        </label>
        {creating && (
          <>
            <label>
              Nombre de la cuenta
              <input
                value={name}
                onChange={(event) => change({ name: event.currentTarget.value })}
              />
            </label>
            <label>
              Día de arranque
              <input
                type="date"
                value={startDate}
                onChange={(event) => change({ startDate: event.currentTarget.value })}
              />
            </label>
            <p className="muted">Saldo inicial: {formatCents(suggested.opening_balance_cents)}</p>
          </>
        )}
        <label>
          <span>
            <input type="radio" checked={!creating} onChange={() => change({ creating: false })} />{" "}
            Usar una cuenta que ya existe
          </span>
        </label>
        {!creating && (
          <label>
            Cuenta
            <select
              value={existing}
              onChange={(event) => change({ existing: event.currentTarget.value })}
            >
              <option value="">Elige una</option>
              {banks.map((account) => (
                <option key={account.name}>{account.name}</option>
              ))}
            </select>
          </label>
        )}
        {!creating && accounts.state === "failed" && (
          <p className="muted">
            {accounts.why}{" "}
            <button type="button" className="link" onClick={() => void readAccounts()}>
              Reintentar
            </button>
          </p>
        )}
        <WriteButton
          type="submit"
          className="primary"
          // The choice outlives the screen, and the accounts are read again: only one in sight goes.
          disabled={creating ? name === "" : !banks.some((account) => account.name === existing)}
        >
          Aprobar y subir
        </WriteButton>
        <p role="status">{uploading ? "" : refused}</p>
      </form>
    </div>
  );
}
