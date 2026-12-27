/** A share as the owner reads it, always with one decimal so a column lines up: 0.5 → "50,0 %". */
export const percent = new Intl.NumberFormat("es-ES", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
