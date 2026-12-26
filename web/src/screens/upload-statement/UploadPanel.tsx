import "./upload-panel.css";
import { type ReactNode, useEffect, useRef, useState } from "react";
import type { components } from "../../api/schema.ts";
import { uploadSeconds, useUploading } from "../../api/service.ts";
import { type StepColumn, type StepLine, stepColumns } from "./stepColumns.ts";

type FileSteps = components["schemas"]["FileSteps"];

/** An upload, under way or ended: how far it has got, and each file's steps with what became of
 * it below. */
export function UploadPanel({
  isUnderWay,
  files,
}: {
  isUnderWay: boolean;
  files: { steps: FileSteps; key: number; result?: ReactNode }[];
}) {
  const panel = useRef<HTMLElement>(null);
  // What starts it, the picker or an approval, is below: on a phone the steps would be out of sight.
  useEffect(() => {
    if (isUnderWay) panel.current?.scrollIntoView({ block: "start" });
  }, [isUnderWay]);
  return (
    <section ref={panel} className="card upload-panel" aria-labelledby="upload-title">
      <div className="panel-header">
        <h2 id="upload-title">
          {title(
            files.map((file) => file.steps),
            isUnderWay,
          )}
        </h2>
        <Seconds />
      </div>
      {files.length > 0 && (
        <ul className="files" aria-label={isUnderWay ? "Subiendo ahora" : "Subidos ahora"}>
          {files.map(({ steps, key, result }) => (
            <li key={key} className="file">
              <p className="panel-header">
                <span className="file-name">{steps.file_name}</span>
                <span className={noteOf(steps).tone}>{noteOf(steps).text}</span>
              </p>
              {steps.step !== "waiting" && <Steps columns={stepColumns(steps)} />}
              {result}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Seconds() {
  const uploading = useUploading();
  const [, tick] = useState(0);
  useEffect(() => {
    if (!uploading) return;
    const ticking = setInterval(() => tick((ticks) => ticks + 1), 1_000);
    return () => clearInterval(ticking);
  }, [uploading]);
  return <span className="muted seconds">{uploadSeconds()} s</span>;
}

const SAID: Record<StepColumn["state"], string> = {
  pending: "pendiente",
  running: "en marcha",
  done: "hecho",
  refused: "no se ha podido",
  yours: "te toca a ti",
};
const MARKS: Partial<Record<StepColumn["state"], string>> = {
  done: "M5 12l5 5 9-10",
  refused: "M6 6l12 12 M18 6L6 18",
};

function Steps({ columns }: { columns: StepColumn[] }) {
  return (
    <ol className="steps">
      {columns.map(({ name, state, lines }) => (
        <li key={name} className={`step ${state}`}>
          <span className="node" role="img" aria-label={SAID[state]}>
            {MARKS[state] && (
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d={MARKS[state]} />
              </svg>
            )}
          </span>
          <h3>{name}</h3>
          {lines.map((line, index) => (
            // A line is only ever added after the others, or changes its count in its place.
            <Line key={index} line={line} />
          ))}
        </li>
      ))}
    </ol>
  );
}

function Line({ line: { text, tone, progress, columns } }: { line: StepLine }) {
  return (
    <div className={`step-line ${tone ?? ""}`}>
      {text}
      {progress && (
        <span className="progress">
          <span style={{ width: `${(100 * progress.done) / progress.total}%` }} />
        </span>
      )}
      {columns && (
        <dl>
          {columns.map(({ datum, header }) => (
            <div key={datum}>
              <dt>{datum}</dt> <dd>en «{header}»</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

function noteOf({ step, outcome }: FileSteps): { text: string; tone: string } {
  if (outcome === "imported") return { text: "Subido", tone: "good" };
  if (outcome === "needs_review") return { text: "Te toca a ti", tone: "good" };
  if (outcome === "refused") return { text: "No subido", tone: "bad" };
  return { text: step === "waiting" ? "En espera" : "En marcha", tone: "muted" };
}

const extracts = (n: number) => (n === 1 ? "1 extracto" : `${n} extractos`);

function title(files: FileSteps[], isUnderWay: boolean): string {
  const total = files.length;
  if (isUnderWay) {
    if (total === 0) return "Subiendo";
    const at = files.findIndex((file) => file.outcome === null);
    if (total === 1) return "Subiendo 1 extracto";
    return `Subiendo el ${at === -1 ? total : at + 1} de ${total}`;
  }
  if (files.some((file) => file.outcome === "needs_review")) return "Revisa lo leído para seguir";
  const uploaded = files.filter((file) => file.outcome === "imported").length;
  if (uploaded === 0) return total === 1 ? "Extracto no subido" : "Ningún extracto subido";
  const isPlural = uploaded > 1;
  const said = `${extracts(uploaded)} ${isPlural ? "subidos" : "subido"}`;
  return uploaded === total ? said : `${said} y ${total - uploaded} no`;
}
