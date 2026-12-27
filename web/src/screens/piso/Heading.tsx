import type React from "react";

export function Heading({ controls }: { controls?: React.ReactNode }) {
  return (
    <div className="page-heading">
      <div>
        <p className="eyebrow">Inversión</p>
        <h1>Piso</h1>
        <p className="lede">Lo que entra y lo que sale del banco por el piso alquilado.</p>
      </div>
      {controls && <div className="page-controls">{controls}</div>}
    </div>
  );
}
