/** What the income card says when no category has a positive amount to draw: an empty month and
 * a month whose lines are all at or below zero (the flat only paid) are different news. */
export function noIncomeSentence(lineCount: number): string {
  return lineCount === 0
    ? "Aún no hay ingresos este mes."
    : "Este mes no ha entrado nada en positivo.";
}
