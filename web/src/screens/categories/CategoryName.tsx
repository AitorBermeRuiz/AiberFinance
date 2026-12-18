import { createContext, useContext, useEffect, useRef, useState } from "react";

/** Each category's description by its name, read once by the app: what a name shows on demand. */
export const Descriptions = createContext<ReadonlyMap<string, string>>(new Map());

const LONG_PRESS_MS = 500;

/** A category's name. Its description shows on hover, and on a long press where there is no hover
 * (a title never shows on a phone); the next touch anywhere hides it. A name with no description,
 * like a made-up slice of several categories, is plain text. */
export function CategoryName({ name }: { name: string }) {
  const description = useContext(Descriptions).get(name);
  const [shown, setShown] = useState(false);
  const pressing = useRef(0);
  useEffect(() => {
    if (!shown) return;
    const hide = () => setShown(false);
    document.addEventListener("pointerdown", hide, { once: true });
    return () => document.removeEventListener("pointerdown", hide);
  }, [shown]);
  if (!description) return name;
  const stop = () => window.clearTimeout(pressing.current);
  return (
    <span
      className="category-name"
      title={description}
      onPointerDown={(event) => {
        if (event.pointerType === "touch") {
          pressing.current = window.setTimeout(() => setShown(true), LONG_PRESS_MS);
        }
      }}
      onPointerUp={stop}
      onPointerCancel={stop}
      onPointerLeave={stop}
    >
      {name}
      {shown && (
        <span role="tooltip" className="category-tip">
          {description}
        </span>
      )}
    </span>
  );
}
