import { useState } from "react";
import { useWriting } from "../../api/service.ts";
import type { Asset } from "../assets/AssetField.tsx";

/** What pays the income of Rentas, and the form that adds one. A new origin counts whole in the
 * income: only the flat measures a result. */
export function Origins({
  assets,
  onAdd,
}: {
  assets: Asset[];
  onAdd: (name: string, clear: () => void) => Promise<boolean>;
}) {
  const busy = useWriting();
  const [name, setName] = useState("");
  return (
    <>
      <ul className="rows" aria-label="Orígenes de Rentas">
        {assets.map((asset) => (
          <li key={asset.id}>
            <span className="merchant">{asset.name}</span>
            {asset.fixed && <span className="muted">Fijo</span>}
          </li>
        ))}
      </ul>
      <form
        className="actions"
        onSubmit={(event) => {
          event.preventDefault();
          // Emptied as the status shows, so what is typed while the list is read again is kept.
          void onAdd(name, () => setName(""));
        }}
      >
        <label>
          Nuevo origen
          <input
            name="origin"
            required
            placeholder="Como una cuenta remunerada"
            value={name}
            onChange={(event) => setName(event.currentTarget.value)}
          />
        </label>
        <button type="submit" className="primary" disabled={busy}>
          Añadir origen
        </button>
      </form>
    </>
  );
}
