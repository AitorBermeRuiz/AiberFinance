import { useEffect, useRef } from "react";
import type { components } from "../../api/schema.ts";

export type Asset = components["schemas"]["Asset"];

/** The income category whose every income says what paid it: the service refuses it without. */
export const RENTAS = "Rentas";

/** What paid an income in Rentas, chosen from the assets there are. */
export function AssetField({
  assets,
  value,
  onChange,
}: {
  assets: Asset[];
  value: string;
  onChange: (asset: string) => void;
}) {
  // It appears when Rentas is chosen: the owner's next move.
  const field = useRef<HTMLSelectElement>(null);
  useEffect(() => field.current?.focus(), []);
  return (
    <label>
      Origen
      <select
        ref={field}
        name="asset"
        required
        value={value}
        onChange={(event) => onChange(event.currentTarget.value)}
      >
        <option value="">Elige un origen</option>
        {assets.map((asset) => (
          <option key={asset.id}>{asset.name}</option>
        ))}
      </select>
    </label>
  );
}
