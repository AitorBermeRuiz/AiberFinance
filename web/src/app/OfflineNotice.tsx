import { useBehind, useOffline } from "../api/connection.ts";

/** On every screen while the service is out of reach. Every dimmed control points to it, so it
 * also says why they are. Then, for as long as something on screen could not be read again. */
export function OfflineNotice() {
  const offline = useOffline();
  const behind = useBehind();
  if (!offline) {
    return behind ? (
      <p className="offline-notice" role="status">
        <strong>Sin actualizar</strong>{" "}
        <span>No se ha podido leer todo de nuevo. Se vuelve a intentar.</span>
      </p>
    ) : null;
  }
  return (
    <p className="offline-notice" id="offline-notice" role="status">
      <strong>Sin conexión</strong> <span>Ves lo último que se guardó.</span>{" "}
      <span>Para cambiar algo hace falta conexión.</span>
    </p>
  );
}
