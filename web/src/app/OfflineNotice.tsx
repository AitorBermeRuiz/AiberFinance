import { useOffline } from "../api/connection.ts";

/** On every screen while the service is out of reach. Every dimmed control points to it, so it
 * also says why they are. */
export function OfflineNotice() {
  if (!useOffline()) return null;
  return (
    <p className="offline-notice" id="offline-notice" role="status">
      <strong>Sin conexión</strong> <span>Ves lo último que se guardó.</span>{" "}
      <span>Para cambiar algo hace falta conexión.</span>
    </p>
  );
}
