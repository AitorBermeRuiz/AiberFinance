import { type ChangeEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, useWriting, whileReadAgain, write } from "../../api/service.ts";
import { ReviewNewFormat } from "./ReviewNewFormat.tsx";

type AnsweredFile = components["schemas"]["UploadAnswer"]["files"][number];

/** Upload statement: the owner picks one or several files downloaded from the bank, in any
 * order, and reads what became of each; below, the files uploaded so far. */
export function UploadStatementScreen() {
  const [statements, readStatements] = useRead(
    "/api/statements",
    "No se han podido leer los extractos subidos.",
  );
  const [answered, setAnswered] = useState<AnsweredFile[]>([]);
  const [outcome, setOutcome] = useState("");
  const busy = useWriting();

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const chosen = [...(input.files ?? [])];
    if (chosen.length === 0) return;
    const files = await Promise.all(
      chosen.map(async (file) => ({ name: file.name, content: await base64(file) })),
    ).catch(() => null);
    input.value = ""; // so the same file can be chosen again
    if (files === null) {
      setOutcome("No se han podido leer los ficheros elegidos.");
      return;
    }
    const answer = await write("POST", "/api/statements", "No se han podido subir los extractos.", {
      files,
    });
    if (answer === null) return;
    setAnswered("made" in answer ? answer.made.files : []);
    setOutcome("made" in answer ? "" : answer.refused);
    await whileReadAgain(readStatements());
  }

  return (
    <section className="card" aria-busy={statements.state === "reading"}>
      <h1>Subir extracto</h1>
      <label className="entry">
        Ficheros del banco
        <input type="file" multiple disabled={busy} onChange={upload} />
      </label>
      <p role="status">{statements.state === "failed" ? statements.why : outcome}</p>
      {answered.length > 0 && (
        <ul className="rows" aria-label="Subidos ahora">
          {answered.map((file, index) =>
            file.outcome === "needs_review" ? (
              <ReviewNewFormat
                // Two files may share a name; the answer keeps the order they were sent in.
                key={index}
                file={file}
                onAnswered={async (files) => {
                  // The approved file's own answer takes the place of its preview.
                  setAnswered(answered.flatMap((one, i) => (i === index ? files : [one])));
                  await whileReadAgain(readStatements());
                }}
              />
            ) : (
              <li key={index}>
                <span className="merchant wide">{file.file_name}</span>
                <span className="muted wide">
                  {file.outcome === "imported" ? file.summary : file.detail}
                </span>
              </li>
            ),
          )}
        </ul>
      )}
      {statements.state === "read" && statements.data.statements.length > 0 && (
        <>
          <h2>Extractos subidos</h2>
          <ul className="rows" aria-label="Extractos subidos">
            {statements.data.statements.map((statement) => (
              <li key={statement.id}>
                <span className="merchant">{statement.file_name}</span>
                <span>{statement.account}</span>
                <span className="muted wide">hasta el {day(statement.covers_until)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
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

/** '2026-11-05' as '05/11/2026'. */
function day(iso: string): string {
  return iso.split("-").reverse().join("/");
}
