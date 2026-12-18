import { useRead } from "../../api/service.ts";
import { returnReading } from "./returnReading.ts";

/** The flat's return over its last twelve complete months, honest about the data behind it. */
export function FlatReturn({ assetId }: { assetId: number }) {
  const [read] = useRead(`/api/assets/${assetId}/return`, "No se ha podido leer el rendimiento.");
  return (
    <section className="card" aria-labelledby="return-title">
      <h2 id="return-title">Rendimiento</h2>
      {read.state !== "read" ? (
        <p className="muted" role="status">
          {read.state === "reading" ? "Leyendo…" : read.why}
        </p>
      ) : (
        <ReturnBody read={read.data} />
      )}
    </section>
  );
}

function ReturnBody({ read }: { read: Parameters<typeof returnReading>[0] }) {
  const { headline, notSquared } = returnReading(read);
  return (
    <>
      <p className="total">{headline}</p>
      <p className="muted">Resultado de los últimos doce meses completos entre lo puesto</p>
      {notSquared.length > 0 && (
        <p className="rent-notice" role="status">
          Con meses sin cuadrar: {notSquared.join(", ")}
        </p>
      )}
    </>
  );
}
