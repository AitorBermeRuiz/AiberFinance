import "./reminders.css";
import { useEffect, useState } from "react";
import { useRead, whileReadAgain, write } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import {
  readThisDevice,
  subscribe,
  type ThisDevice,
  toRegister,
  unsubscribe,
} from "./this-device.ts";

const NOT_ON = "No se han podido activar los recordatorios.";
const NOT_OFF = "No se han podido desactivar los recordatorios.";

/** The switch that turns the reminders on and off on this device; the others keep theirs. */
export function RemindersScreen() {
  const [reminders, readReminders] = useRead(
    "/api/reminders",
    "No se han podido leer los recordatorios.",
  );
  const known = reminders.state === "read" ? reminders.data : null;
  const [device, setDevice] = useState<ThisDevice | null>(null);
  const [outcome, setOutcome] = useState("");
  // The browser takes its time too, before and after the service is asked.
  const [turning, setTurning] = useState(false);

  useEffect(() => {
    if (!known) return;
    let newest = 0;
    const look = async () => {
      const mine = ++newest;
      const read = await readThisDevice(known);
      if (mine === newest) setDevice(read);
    };
    void look();
    // Back from the device's settings, where the permission may have changed.
    document.addEventListener("visibilitychange", look);
    return () => {
      newest = -1;
      document.removeEventListener("visibilitychange", look);
    };
  }, [known]);

  async function turnOn(publicKey: string): Promise<string> {
    const subscribed = await subscribe(publicKey);
    if (!subscribed) return "Sin tu permiso, este dispositivo no puede recibir recordatorios.";
    const answer = await write(
      "POST",
      "/api/reminders/devices",
      NOT_ON,
      toRegister(subscribed.subscription),
    );
    if (answer && "made" in answer) {
      // Should the service still have the old one, as after a change of key: the push services may
      // refuse it without saying that it expired.
      const { replaced } = subscribed;
      if (replaced) await write("DELETE", `/api/reminders/devices/${replaced}`, NOT_OFF);
      return "Recordatorios activados en este dispositivo.";
    }
    await unsubscribe();
    return answer?.refused ?? NOT_ON;
  }
  async function turnOff(id: string): Promise<string> {
    const answer = await write("DELETE", `/api/reminders/devices/${id}`, NOT_OFF);
    if (!answer || "refused" in answer) return answer?.refused ?? NOT_OFF;
    // Already off for the service, whatever the browser says.
    await unsubscribe().catch(() => {});
    return "Recordatorios desactivados en este dispositivo.";
  }
  async function turn() {
    if (!known?.public_key || !device || device.state === "unable") return;
    setTurning(true);
    try {
      setOutcome(await (device.state === "on" ? turnOff(device.id) : turnOn(known.public_key)));
    } catch {
      // The browser could not subscribe, as when its push service is out of reach.
      setOutcome(NOT_ON);
    }
    await whileReadAgain(readReminders());
    setTurning(false);
  }

  const why = device?.state === "unable" ? device.why : undefined;
  return (
    <section
      className="reminders"
      aria-busy={reminders.state === "reading" || (known !== null && device === null)}
    >
      <div className="page-heading">
        <div>
          <p className="eyebrow">Bandeja</p>
          <h1>Recordatorios</h1>
          <p className="lede">
            A las 8:00 y a las 18:00, si hay algo en la Bandeja, te llega un recordatorio con
            cuántas cosas te esperan. Solo dice el número: ni importes ni nombres. El último día del
            mes a las 18:00, si sobra dinero, llega otro con el excedente y los pagos que descuenta.
          </p>
        </div>
      </div>
      <p role="status">{reminders.state === "failed" ? reminders.why : outcome}</p>
      {known && device && (
        <div className="card">
          <div className="reminders-switch">
            <span id="reminders-label">Recibirlos en este dispositivo</span>
            <WriteButton
              role="switch"
              aria-checked={device.state === "on"}
              aria-labelledby="reminders-label"
              disabled={turning}
              unchanged={why}
              onClick={turn}
            />
          </div>
          <p className="muted">{why ?? "Cada dispositivo decide por su cuenta."}</p>
        </div>
      )}
    </section>
  );
}
