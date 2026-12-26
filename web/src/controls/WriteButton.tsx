import "./write-button.css";
import { type ComponentProps, createContext, useContext } from "react";
import { NEEDS_CONNECTION, useOffline } from "../api/connection.ts";
import { useWriting } from "../api/service.ts";

/** Whether nothing may be sent from the controls inside, as what they act on may be out of date:
 * true while it is read again, dimmed only if that takes long, or why. */
export const Held = createContext<boolean | string>(false);

/** What a control that sends a change carries: disabled while another is on its way, and, with
 * no connection, dimmed in its place and saying why. `disabled`: its screen's own reason. */
export function useWriteControl(disabled = false) {
  const busy = useWriting();
  const offline = useOffline();
  const held = useContext(Held);
  return {
    disabled: disabled || busy || offline || held !== false,
    ...(typeof held === "string" && { title: held, "data-dimmed": true }),
    ...(held === true && { title: "Se está actualizando.", "data-dimmed": "late" }),
    ...(offline && {
      title: NEEDS_CONNECTION,
      "aria-describedby": "offline-notice",
      "data-offline": true,
    }),
  };
}

/** A button that sends a change. One that only opens a form is a plain button. `unchanged`: why
 * it would change nothing now, if so; it is dimmed and says it. */
export function WriteButton({
  disabled = false,
  unchanged,
  type = "button",
  ...button
}: Omit<ComponentProps<"button">, "title" | "aria-describedby"> & { unchanged?: string }) {
  const control = useWriteControl(disabled || unchanged !== undefined);
  return (
    <button
      type={type}
      {...button}
      {...(unchanged !== undefined && { title: unchanged, "data-dimmed": true })}
      {...control}
    />
  );
}
