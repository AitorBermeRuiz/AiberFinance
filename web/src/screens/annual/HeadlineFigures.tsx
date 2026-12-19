import type { ReactNode } from "react";

export type Headline = { name: string; value: ReactNode; note?: string };

/** The year's main figures in an even grid: the same size each, a smaller muted line under a
 * figure for what qualifies it, and the card's own footnote attached below. */
export function HeadlineFigures({
  label,
  figures,
  footnote,
}: {
  label: string;
  figures: Headline[];
  footnote?: ReactNode;
}) {
  return (
    <div className="card annual-figures">
      <dl aria-label={label}>
        {figures.map((f) => (
          <div key={f.name}>
            <dt>{f.name}</dt>
            <dd>{f.value}</dd>
            {f.note && <dd className="note">{f.note}</dd>}
          </div>
        ))}
      </dl>
      {footnote}
    </div>
  );
}
