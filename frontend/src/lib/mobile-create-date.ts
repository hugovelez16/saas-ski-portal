// Issue #822: fecha que el calendario beta publica para el "+" de la barra movil.
let publishedDate: Date | null = null;

export function setMobileCreateDate(date: Date | null): void {
  publishedDate = date;
}

/** Copia a mediodia local: el dialogo usa toISOString y a medianoche retrocede un dia. */
export function getMobileCreateDate(): Date | null {
  if (!publishedDate) return null;
  return new Date(publishedDate.getFullYear(), publishedDate.getMonth(), publishedDate.getDate(), 12);
}
