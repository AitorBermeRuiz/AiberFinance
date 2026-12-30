import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { type Asset, AssetField, RENTAS } from "../assets/AssetField.tsx";

type Category = components["schemas"]["Category"];

/** Another category for a movement, and why. What it shows chosen is what it sends: the
 * proposed category or, when that is not one of the choices, the permanent one, listed last. */
export function CategoryForm({
  label,
  proposed,
  proposedAsset = "",
  proposedNote = "",
  choices,
  assets = [],
  onChoose,
}: {
  /** The form's name, when it does something else than change the category. */
  label?: string;
  proposed: string | null;
  /** The asset the proposal carries, if any. */
  proposedAsset?: string;
  /** The note the movement has: saved empty, the service would clear it. */
  proposedNote?: string;
  choices: Category[];
  /** Every asset, which only an income asks for. */
  assets?: Asset[];
  onChoose: (category: string, note: string, asset: string | null) => void;
}) {
  // null until the owner picks one, or types something for the one shown: an upload that ends may
  // change the proposal, and with it the category, under what is typed.
  const [picked, setPicked] = useState<string | null>(null);
  const [note, setNote] = useState(proposedNote);
  const [asset, setAsset] = useState(proposedAsset);
  const category = picked ?? preselected(proposed, choices);
  const keepCategory = () => setPicked(category ?? null);
  const typeAsset = (typed: string) => {
    setAsset(typed);
    keepCategory();
  };
  return (
    <form
      className="actions"
      aria-label={label}
      onSubmit={(event) => {
        event.preventDefault();
        if (category !== undefined)
          onChoose(category, note, category === RENTAS ? asset || null : null);
      }}
    >
      <label>
        Categoría
        <select
          name="category"
          value={category}
          onChange={(event) => setPicked(event.currentTarget.value)}
        >
          {choices.map((choice) => (
            <option key={choice.name} title={choice.description}>
              {choice.name}
            </option>
          ))}
        </select>
      </label>
      {category === RENTAS && <AssetField assets={assets} value={asset} onChange={typeAsset} />}
      <label>
        Nota
        <input
          name="note"
          maxLength={500}
          placeholder="Opcional"
          value={note}
          onChange={(event) => {
            setNote(event.currentTarget.value);
            keepCategory();
          }}
        />
      </label>
      <WriteButton type="submit" className="primary">
        Guardar y confirmar
      </WriteButton>
    </form>
  );
}

/** The proposed category when it is one of the choices; otherwise the permanent one, listed last. */
export function preselected(proposed: string | null, choices: Category[]): string | undefined {
  const offered = choices.find((choice) => choice.name === proposed) ?? choices.at(-1);
  return offered?.name;
}
