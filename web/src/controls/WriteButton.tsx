import "./write-button.css";
import type { ComponentProps } from "react";
import { NEEDS_CONNECTION, useOffline } from "../api/connection.ts";
import { useWriting } from "../api/service.ts";

/** What a control that sends a change carries: disabled while another is on its way, and, with
 * no connection, dimmed in its place and saying why. `disabled`: its screen's own reason. */
export function useWriteControl(disabled = false) {
  const busy = useWriting();
  const offline = useOffline();
  return {
    disabled: disabled || busy || offline,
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
      {...(unchanged !== undefined && { title: unchanged, "data-unchanged": true })}
      {...control}
    />
  );
}
