import type { components } from "../../api/schema.ts";
import { useUploading } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";

/** How the owner is loading what a file left out: whether it is on its way, and why the last try
 * was refused, or empty. */
export type LoadingBefore = { sent: boolean; refused: string };
export const NOT_LOADING: LoadingBefore = { sent: false, refused: "" };

/** Loads the lines a file left out for being from before the start date, when it left some. */
export function LoadBeforeStart({
  file,
  refused,
  load,
}: {
  file: components["schemas"]["ImportedFile"] | components["schemas"]["RefusedFile"];
  refused: string;
  load: () => void;
}) {
  const uploading = useUploading();
  if (!file.steps.before_start) return null;
  return (
    <>
      <WriteButton className="load-before" onClick={load}>
        Cargar también lo anterior
      </WriteButton>
      <span role="status">{uploading ? "" : refused}</span>
    </>
  );
}
