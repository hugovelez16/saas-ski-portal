import { ASSISTANT_MAX_HISTORY } from "@/lib/api/v2/assistant";
import type { AssistantMessage } from "@/lib/api/v2/types";

/** Clave de sessionStorage de la conversacion del asistente (solo en la pestana actual). */
export const ASSISTANT_STORAGE_KEY = "assistant-conversation";

export type AssistantConversation = {
    history: AssistantMessage[];
    draft: string;
};

type StoredConversation = AssistantConversation & { owner: string };

function esTurno(valor: unknown): valor is AssistantMessage {
    if (typeof valor !== "object" || valor === null) return false;
    const turno = valor as Record<string, unknown>;
    return (turno.role === "user" || turno.role === "assistant") && typeof turno.content === "string";
}

/** Devuelve la conversacion guardada si pertenece a `owner`; null en cualquier otro caso. */
export function loadAssistantConversation(owner: string): AssistantConversation | null {
    try {
        const bruto = sessionStorage.getItem(ASSISTANT_STORAGE_KEY);
        if (bruto === null) return null;
        const datos: unknown = JSON.parse(bruto);
        if (typeof datos !== "object" || datos === null) return null;
        const { owner: propietario, history, draft } = datos as Record<string, unknown>;
        if (propietario !== owner || !Array.isArray(history) || typeof draft !== "string") return null;
        if (!history.every(esTurno)) return null;
        return { history: history.slice(-ASSISTANT_MAX_HISTORY), draft };
    } catch {
        return null;
    }
}

/** Guarda la conversacion del propietario, con los ultimos ASSISTANT_MAX_HISTORY turnos. */
export function saveAssistantConversation(owner: string, conversacion: AssistantConversation): void {
    try {
        const guardado: StoredConversation = {
            owner,
            history: conversacion.history.slice(-ASSISTANT_MAX_HISTORY),
            draft: conversacion.draft,
        };
        sessionStorage.setItem(ASSISTANT_STORAGE_KEY, JSON.stringify(guardado));
    } catch {
        // Almacenamiento no disponible: la conversacion sigue solo en memoria.
    }
}

export function clearAssistantConversation(): void {
    try {
        sessionStorage.removeItem(ASSISTANT_STORAGE_KEY);
    } catch {
        // Almacenamiento no disponible: nada que borrar.
    }
}
