import "./piso.css";
import { monthName } from "../../format/month.ts";

/** The notice both the Piso screen and the Summary raise when a month has no rent dated in it
 * and its tenth day has gone by. */
export function RentNotCollected({ month }: { month: string }) {
  return (
    <p className="rent-notice" role="status">
      Alquiler de {monthName(month)} sin cobrar
    </p>
  );
}
