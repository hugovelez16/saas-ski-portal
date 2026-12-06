// Issue #247: visibilidad de importes y del detalle de turnos en el calendario.
// R-ACC-62, R-TUR-32: solo manager y platform_admin ven importes; el worker solo abre su propio turno.
// Esta logica solo oculta en la UI; el backend sigue siendo quien decide el acceso.

export type CalendarRole = "worker" | "manager" | "platform_admin";

export interface CalendarViewer {
  userId: string;
  role: CalendarRole | null;
}

const AMOUNT_KEYS = ["netAmount", "grossAmount"] as const;

export function canSeeAmounts(viewer: CalendarViewer): boolean {
  return viewer.role === "manager" || viewer.role === "platform_admin";
}

export function canOpenLogDetail(viewer: CalendarViewer, log: { userId: string }): boolean {
  if (viewer.role === null) return false;
  if (viewer.role === "worker") return log.userId === viewer.userId;
  return true;
}

/** Devuelve una copia del log sin las claves de importe. No muta el original. */
export function stripAmounts<T extends object>(log: T): Omit<T, (typeof AMOUNT_KEYS)[number]> {
  const copy: Record<string, unknown> = { ...(log as Record<string, unknown>) };
  for (const key of AMOUNT_KEYS) {
    delete copy[key];
  }
  return copy as Omit<T, (typeof AMOUNT_KEYS)[number]>;
}
