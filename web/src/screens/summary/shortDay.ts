const dayAndMonth = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short" });

/** 'YYYY-MM-DD' as "6 dic". Noon, so no time zone moves a date into the day before. */
export const shortDay = (date: string) => dayAndMonth.format(new Date(`${date}T12:00`));
