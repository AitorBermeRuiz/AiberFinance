const monthAndYear = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });
const monthOnly = new Intl.DateTimeFormat("es-ES", { month: "long" });

// Noon, so no time zone moves the first of the month into the month before.
const firstOf = (month: string) => new Date(`${month}-01T12:00`);

/** 'YYYY-MM' as "diciembre de 2026". */
export const spanishMonth = (month: string) => monthAndYear.format(firstOf(month));

/** 'YYYY-MM' as "diciembre". */
export const monthName = (month: string) => monthOnly.format(firstOf(month));
