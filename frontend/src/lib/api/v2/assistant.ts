import api from "@/lib/api";
import type { AssistantMessage } from "@/lib/api/v2/types";

/** Turnos previos que se envian al asistente (los mas recientes). */
export const ASSISTANT_MAX_HISTORY = 10;
/** Longitud maxima de la pregunta. */
export const ASSISTANT_MAX_QUESTION = 2000;
/** Longitud maxima del contenido de cada turno del historial. */
export const ASSISTANT_MAX_CONTENT = 4000;
/** Espera maxima de la respuesta: por encima del tope del servidor (ASSISTANT_TIMEOUT_SECONDS, 45 s). */
export const ASSISTANT_TIMEOUT_MS = 50_000;

/**
 * POST /v2/assistant/ask. Solo envia pregunta e historial: rol y empresa los
 * resuelve el backend desde la sesion. No notifica errores (silent): los gestiona el chat.
 */
export const askAssistant = async (
    question: string,
    history: AssistantMessage[],
): Promise<string> => {
    const body = {
        question: question.slice(0, ASSISTANT_MAX_QUESTION),
        history: history.slice(-ASSISTANT_MAX_HISTORY).map((turn) => ({
            role: turn.role,
            content: turn.content.slice(0, ASSISTANT_MAX_CONTENT),
        })),
    };
    const response = await api.post<{ answer: string }>("/v2/assistant/ask", body, {
        meta: { silent: true },
        timeout: ASSISTANT_TIMEOUT_MS,
    });
    return response.data.answer;
};
