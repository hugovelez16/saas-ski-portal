// Issue #247: color estable por monitor para distinguir eventos de cada persona en el calendario.
import type { WorkLogEventColor } from "./work-log-events";

const MEMBER_PALETTE: WorkLogEventColor[] = ["sky", "emerald", "rose", "amber", "violet", "orange"];

/**
 * Asigna un color por posicion en la lista ordenada de usuarios, ciclando por la paleta.
 * Si el usuario no esta en la lista, devuelve el primer color de la paleta.
 */
export function colorForMember(userId: string, orderedUserIds: string[]): WorkLogEventColor {
  const index = orderedUserIds.indexOf(userId);
  if (index < 0) return MEMBER_PALETTE[0];
  return MEMBER_PALETTE[index % MEMBER_PALETTE.length];
}
