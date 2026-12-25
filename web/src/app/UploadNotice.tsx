import { useOffline } from "../api/connection.ts";
import { useUploading } from "../api/service.ts";

/** On every screen while statements are being uploaded, which may take minutes: it says why
 * nothing can be changed meanwhile. With no connection, that notice already does. */
export function UploadNotice() {
  const uploading = useUploading();
  const offline = useOffline();
  if (!uploading || offline) return null;
  return (
    <p className="foot-notice" role="status">
      <strong>Subiendo extractos</strong> <span>Puede tardar unos minutos.</span>{" "}
      <span>Hasta que termine no se puede cambiar nada.</span>
    </p>
  );
}
