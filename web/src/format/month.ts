const monthName = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });

/** 'YYYY-MM' as "diciembre de 2026". */
export const spanishMonth = (month: string) =>
  // Noon, so no time zone moves the first of the month into the month before.
  monthName.format(new Date(`${month}-01T12:00`));
