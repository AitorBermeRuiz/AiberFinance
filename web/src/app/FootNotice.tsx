import { useBehind, useOffline } from "../api/connection.ts";
import { useUploading } from "../api/service.ts";

/** At the foot of every screen, one notice at a time. While the service is out of reach: every
 * dimmed control points to it, so it also says why they are. While statements are uploaded, which
 * may take minutes: why nothing can be changed meanwhile. And for as long as something on screen
 * could not be read again. */
export function FootNotice() {
  const offline = useOffline();
  const uploading = useUploading();
  const behind = useBehind();
  if (offline) {
    return (
      <p className="foot-notice" id="offline-notice" role="status">
        <strong>Sin conexión</strong> <span>Ves lo último que se guardó.</span>{" "}
        <span>Para cambiar algo hace falta conexión.</span>
      </p>
    );
  }
  if (uploading) {
    return (
      <p className="foot-notice" role="status">
        <strong>Subiendo extractos</strong> <span>Puede tardar unos minutos.</span>{" "}
        <span>Hasta que termine no se puede cambiar nada.</span>
      </p>
    );
  }
  if (!behind) return null;
  return (
    <p className="foot-notice" role="status">
      <strong>Sin actualizar</strong>{" "}
      <span>No se ha podido leer todo de nuevo. Se vuelve a intentar.</span>
    </p>
  );
}
