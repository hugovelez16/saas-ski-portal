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

const NETWORK_ERROR_MESSAGE = "No se ha podido conectar con el servidor. Comprueba tu conexión.";
const OFFLINE_ERROR_MESSAGE = "Sin conexión. Comprueba tu conexión a internet e inténtalo de nuevo.";
const RATE_ERROR_MESSAGE =
    "No se puede guardar: El usuario no tiene tarifas configuradas para este tipo de turno. Por favor, configura sus tarifas primero.";

/**
 * Texto para el usuario de un error al guardar o recalcular un turno.
 * Un error de axios sin respuesta indica la conexion; con respuesta usa `detail` o `fallback`.
 * Los errores del propio cliente usan `fallback`: el turno puede haberse guardado.
 */
export function describeSaveError(error: any, fallback: string): string {
    if (!error?.response) {
        if (!(error?.code || error?.request)) return fallback;
        // #764: sin conexion del navegador, el texto indica que falta la red.
        if (typeof navigator !== "undefined" && navigator.onLine === false) return OFFLINE_ERROR_MESSAGE;
        return NETWORK_ERROR_MESSAGE;
    }

    const msg = extractDetailMessage(error.response.data?.detail) || fallback;

    // Error de validacion de tarifas: se sustituye por un mensaje accionable
    const lowercaseMsg = msg.toLowerCase();
    if (lowercaseMsg.includes("precio") || lowercaseMsg.includes("rate") || lowercaseMsg.includes("tarifa")) {
        return RATE_ERROR_MESSAGE;
    }
    return msg;
}
