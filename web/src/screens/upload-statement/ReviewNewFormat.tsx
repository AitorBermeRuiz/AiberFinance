import { type FormEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, useUploading, type Written, write } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";
import { formatDay } from "../../format/day.ts";
import { UNANSWERED } from "./sentences.ts";

type NeedsReview = components["schemas"]["NeedsReviewFile"];
type Answered = Written<components["schemas"]["UploadAnswer"]>;

/** A file of a format no template reads: what the AI's template reads of it, and the account it
 * goes to, the one suggested or one that exists, for the owner to approve. Approving saves the
 * template, so the bank's next file is read without the AI. `outcome`: why the last approval was
 * refused, or empty. */
export function ReviewNewFormat({
  file,
  outcome,
  onAnswered,
}: {
  file: NeedsReview;
  outcome: string;
  onAnswered: (answer: Answered) => void;
}) {
  const suggested = file.suggested_account;
  const [accounts] = useRead("/api/accounts", "No se han podido leer las cuentas.");
  const [creating, setCreating] = useState(true);
  const [name, setName] = useState(suggested.name);
  const [startDate, setStartDate] = useState(suggested.start_date);
  const [existing, setExisting] = useState("");
  const uploading = useUploading();
  const banks =
    accounts.state === "read" ? accounts.data.accounts.filter((a) => a.kind === "bank") : [];

  async function approve(event: FormEvent) {
    event.preventDefault();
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
    if (answer !== null) onAnswered(answer);
  }

  return (
    <li>
      <span className="merchant wide">{file.file_name}</span>
      <span className="muted wide">
        No se conocía este formato. La IA propone leerlo así: {file.lines_read}{" "}
        {file.lines_read === 1 ? "línea" : "líneas"}. Revisa las primeras y elige la cuenta.
      </span>
      <ul className="rows wide" aria-label={`Vista previa de ${file.file_name}`}>
        {file.lines.map((line, index) => (
          // Identical lines may share day, text and amount: the preview keeps their order.
          <li key={index}>
            <span className="merchant">{line.text}</span>
            <span className="amount">{formatCents(line.amount_cents)}</span>
            <span className="muted">{formatDay(line.date)}</span>
          </li>
        ))}
      </ul>
      <form className="entry wide" onSubmit={approve}>
        <label>
          <span>
            <input type="radio" checked={creating} onChange={() => setCreating(true)} /> Crear la
            cuenta sugerida
          </span>
        </label>
        {creating && (
          <>
            <label>
              Nombre de la cuenta
              <input value={name} onChange={(event) => setName(event.currentTarget.value)} />
            </label>
            <label>
              Día de arranque
              <input
                type="date"
                value={startDate}
                onChange={(event) => setStartDate(event.currentTarget.value)}
              />
            </label>
            <p className="muted">Saldo inicial: {formatCents(suggested.opening_balance_cents)}</p>
          </>
        )}
        <label>
          <span>
            <input type="radio" checked={!creating} onChange={() => setCreating(false)} /> Usar una
            cuenta que ya existe
          </span>
        </label>
        {!creating && (
          <label>
            Cuenta
            <select value={existing} onChange={(event) => setExisting(event.currentTarget.value)}>
              <option value="">Elige una</option>
              {banks.map((account) => (
                <option key={account.name}>{account.name}</option>
              ))}
            </select>
          </label>
        )}
        <WriteButton
          type="submit"
          className="primary"
          disabled={creating ? name === "" : existing === ""}
        >
          Aprobar y subir
        </WriteButton>
        <p role="status">{uploading ? "" : outcome}</p>
      </form>
    </li>
  );
}
