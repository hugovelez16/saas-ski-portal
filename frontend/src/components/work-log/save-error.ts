import { formatErrorDetail } from "@/lib/api";

/**
 * Convierte `detail` de una respuesta de error (string, lista de errores de validacion
 * o objeto) en un texto para el usuario. Devuelve null si no hay nada que mostrar.
 */
export function extractDetailMessage(detail: unknown): string | null {
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return formatErrorDetail(detail) || null;
    if (detail && typeof detail === 'object') {
        const message = (detail as { message?: unknown }).message;
        return typeof message === 'string' ? message : JSON.stringify(detail);
    }
    return null;
}
