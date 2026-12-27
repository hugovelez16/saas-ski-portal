"use client";

import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { MessageCircle, Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/context/AuthContext";
import { useMobileLayout } from "@/hooks/use-mobile-layout";
import { useSupportWhatsAppUrl } from "@/hooks/use-support-whatsapp-url";
import { useVisualViewport } from "@/hooks/use-visual-viewport";
import { askAssistant, ASSISTANT_MAX_QUESTION } from "@/lib/api/v2/assistant";
import type { AssistantMessage } from "@/lib/api/v2/types";
import {
    clearAssistantConversation,
    loadAssistantConversation,
    saveAssistantConversation,
} from "@/lib/assistant-conversation";

export { ASSISTANT_NAME } from "@/lib/assistant-name";

const GENERIC_ERROR = "No se ha podido obtener respuesta. Inténtalo de nuevo.";
const RATE_LIMIT_LATER = "Has alcanzado el límite de preguntas. Vuelve a intentarlo más tarde.";
const UNAVAILABLE = "El asistente no está disponible en este momento. Inténtalo más tarde.";
const TIMEOUT = "La respuesta tarda demasiado, inténtalo de nuevo.";
const WELCOME = "¿En qué puedo ayudarte?";
const EXAMPLE_QUESTIONS = [
    "¿Cómo registro una jornada?",
    "¿Cómo cambio de empresa?",
    "¿Dónde veo mis turnos?",
] as const;
/** Por debajo de estos caracteres restantes se muestra el contador. */
const CONTADOR_UMBRAL = 200;

type HttpErrorLike = {
    response?: { status?: number; headers?: Record<string, string> };
    code?: string;
};

/** Traduce el error de la peticion a un texto para el usuario. */
function errorMessage(error: unknown): string {
    const { response, code } = (error as HttpErrorLike | null) ?? {};
    if (response?.status === 504 || code === "ECONNABORTED" || code === "ETIMEDOUT") return TIMEOUT;
    if (response?.status === 429) {
        const raw = response.headers?.["retry-after"];
        const seconds = raw?.trim() ? Number(raw) : NaN;
        if (Number.isFinite(seconds) && seconds >= 0) {
            return `Has alcanzado el límite de preguntas. Vuelve a intentarlo en ${seconds} segundos.`;
        }
        return RATE_LIMIT_LATER;
    }
    if (response?.status === 503) return UNAVAILABLE;
    return GENERIC_ERROR;
}

/**
 * Chat de ayuda. La conversacion vive en memoria y en sessionStorage, solo para el
 * usuario de sesion (usuario, empresa y rol): se conserva al cambiar de pagina en la
 * pestana y se borra al cerrar sesion o con "Nueva conversacion".
 */
export function AssistantChat() {
    // Solo intercambios completados: es el historial que se envia al backend.
    const [history, setHistory] = useState<AssistantMessage[]>([]);
    // Pregunta en curso o fallida; se muestra en la conversacion hasta que hay respuesta.
    const [pending, setPending] = useState<string | null>(null);
    const [draft, setDraft] = useState("");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    // Propietario cuya conversacion esta cargada en memoria: no se guarda antes de restaurar.
    const [cargadoPara, setCargadoPara] = useState<string | null>(null);
    const logRef = useRef<HTMLDivElement>(null);
    const ultimoAsistenteRef = useRef<HTMLDivElement>(null);
    // Se incrementa al vaciar la conversacion o cambiar de propietario: descarta respuestas tardias.
    const generacionRef = useRef(0);
    const { user } = useAuth();
    const owner = user ? JSON.stringify([user.id, user.activeCompanyId ?? null, user.activeRole ?? null]) : null;
    const { height: viewportHeight, keyboardOpen } = useVisualViewport();
    // Dispositivo que se envia al backend para elegir el prompt (#621).
    const isMobileLayout = useMobileLayout();
    const whatsAppUrl = useSupportWhatsAppUrl();

    // Guardado. Va antes de la restauracion: en el montaje aun no hay nada cargado y no escribe.
    useEffect(() => {
        if (owner === null || cargadoPara !== owner) return;
        if (history.length === 0 && pending === null && draft === "") {
            clearAssistantConversation();
            return;
        }
        // Con una peticion en curso o fallida y el campo vacio, la pregunta queda como borrador.
        const borrador = draft.trim() === "" && pending !== null ? pending : draft;
        saveAssistantConversation(owner, { history, draft: borrador });
    }, [owner, cargadoPara, history, pending, draft]);

    // Restauracion al montar y al cambiar de usuario, empresa o rol (tras la carga de sesion).
    useEffect(() => {
        generacionRef.current += 1;
        const guardado = owner === null ? null : loadAssistantConversation(owner);
        setHistory(guardado?.history ?? []);
        setDraft(guardado?.draft ?? "");
        setPending(null);
        setError(null);
        setLoading(false);
        setCargadoPara(owner);
    }, [owner]);

    // Auto-scroll: a la respuesta si es mas alta que el log; si no, al final del historial.
    useEffect(() => {
        const log = logRef.current;
        if (!log) return;
        let destino = log.scrollHeight;
        const ultimo = history[history.length - 1];
        const respuesta = ultimoAsistenteRef.current;
        if (
            pending === null &&
            !loading &&
            ultimo?.role === "assistant" &&
            respuesta !== null &&
            respuesta.offsetHeight > log.clientHeight
        ) {
            destino = log.scrollTop + respuesta.getBoundingClientRect().top - log.getBoundingClientRect().top;
        }
        if (typeof log.scrollTo === "function") {
            log.scrollTo({ top: destino });
        } else {
            log.scrollTop = destino;
        }
    }, [history, pending, loading, error, viewportHeight, keyboardOpen]);

    // Envia una pregunta. Si venia del campo, al fallar se devuelve al campo salvo que el usuario haya escrito otra cosa.
    const enviarPregunta = async (question: string, textoDelCampo: string | null) => {
        const generacion = generacionRef.current;
        setPending(question);
        setError(null);
        setLoading(true);
        try {
            const reply = await askAssistant(question, history, isMobileLayout ? "mobile" : "desktop");
            if (generacion !== generacionRef.current) return;
            setHistory((prev) => [
                ...prev,
                { role: "user", content: question },
                { role: "assistant", content: reply.answer, ...(reply.needsHuman ? { needsHuman: true } : {}) },
            ]);
            setPending(null);
        } catch (err) {
            if (generacion !== generacionRef.current) return;
            setError(errorMessage(err));
            if (textoDelCampo !== null) {
                setDraft((prev) => (prev === "" ? textoDelCampo : prev));
            }
        } finally {
            if (generacion === generacionRef.current) setLoading(false);
        }
    };

    // Con texto explicito (ejemplos) se envia esa pregunta y el borrador no se toca.
    const send = async (text?: string) => {
        if (loading) return;
        if (text === undefined) {
            if (draft.length > ASSISTANT_MAX_QUESTION) return;
            const question = draft.trim();
            if (!question) return;
            const original = draft;
            setDraft("");
            await enviarPregunta(question, original);
            return;
        }
        const question = text.trim();
        if (!question) return;
        await enviarPregunta(question, null);
    };

    // Reenvia la pregunta fallida. Si el campo contiene esa misma pregunta, se vacia y se restaura si vuelve a fallar.
    const reintentar = () => {
        if (pending === null || loading) return;
        const original = draft.trim() === pending ? pending : null;
        if (original !== null) setDraft("");
        void enviarPregunta(pending, original);
    };

    const nuevaConversacion = () => {
        generacionRef.current += 1;
        setHistory([]);
        setPending(null);
        setError(null);
        setDraft("");
        setLoading(false);
        clearAssistantConversation();
    };

    const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
        // Enter envia; Shift+Enter inserta salto de linea. Ignora la confirmacion de IME.
        if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            void send();
        }
    };

    const restante = ASSISTANT_MAX_QUESTION - draft.length;
    const ultimoIndice = history.length - 1;

    return (
        <section
            data-tutorial="assistant-chat"
            data-keyboard-open={keyboardOpen ? "true" : undefined}
            className="flex min-h-0 flex-1 flex-col gap-3"
        >
            {(history.length > 0 || pending !== null) && (
                <div className="flex justify-end">
                    <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="min-h-11"
                        onClick={nuevaConversacion}
                    >
                        Nueva conversación
                    </Button>
                </div>
            )}
            <div
                ref={logRef}
                role="log"
                aria-live="polite"
                className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto overscroll-contain rounded-lg border border-slate-200 bg-white p-4"
            >
                <div data-role="assistant" className="max-w-[85%] self-start rounded-lg bg-slate-100 px-3 py-2 text-slate-900">
                    <p className="whitespace-pre-wrap text-sm">{WELCOME}</p>
                    <div className="mt-2 flex flex-col items-start gap-2">
                        {EXAMPLE_QUESTIONS.map((example) => (
                            <Button
                                key={example}
                                type="button"
                                variant="outline"
                                size="sm"
                                className="h-auto min-h-11 whitespace-normal text-left"
                                disabled={loading}
                                onClick={() => void send(example)}
                            >
                                {example}
                            </Button>
                        ))}
                    </div>
                </div>
                {history.map((turn, index) => (
                    <div
                        key={index}
                        ref={index === ultimoIndice && turn.role === "assistant" ? ultimoAsistenteRef : undefined}
                        data-role={turn.role}
                        className={
                            turn.role === "user"
                                ? "max-w-[85%] self-end rounded-lg bg-slate-900 px-3 py-2 text-slate-50"
                                : "max-w-[85%] self-start rounded-lg bg-slate-100 px-3 py-2 text-slate-900"
                        }
                    >
                        <p className="whitespace-pre-wrap text-sm" data-sensitive>{turn.content}</p>
                        {turn.role === "assistant" && turn.needsHuman === true && (
                            <div className="mt-2">
                                <Button asChild variant="outline" size="sm" className="min-h-11">
                                    <a
                                        href={whatsAppUrl}
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        className="ph-no-capture"
                                    >
                                        <MessageCircle className="h-4 w-4" aria-hidden="true" />
                                        Escribir por WhatsApp
                                    </a>
                                </Button>
                            </div>
                        )}
                    </div>
                ))}
                {pending !== null && (
                    <div data-role="user" className="max-w-[85%] self-end rounded-lg bg-slate-900 px-3 py-2 text-slate-50">
                        <p className="whitespace-pre-wrap text-sm" data-sensitive>{pending}</p>
                    </div>
                )}
                {loading && (
                    <div data-role="assistant" className="max-w-[85%] self-start rounded-lg bg-slate-100 px-3 py-2 text-slate-900">
                        <p role="status" className="text-sm text-slate-500">Pensando...</p>
                    </div>
                )}
            </div>
            {error !== null && (
                <div className="flex flex-wrap items-center gap-2">
                    <div role="alert" data-sensitive className="text-sm text-red-700">
                        {error}
                    </div>
                    {pending !== null && (
                        <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className="min-h-11"
                            disabled={loading}
                            onClick={reintentar}
                        >
                            Reintentar
                        </Button>
                    )}
                </div>
            )}
            {restante < 0 && (
                <p className="text-xs text-red-700">{`Sobran ${-restante} caracteres`}</p>
            )}
            {restante >= 0 && restante <= CONTADOR_UMBRAL && (
                <p className="text-xs text-slate-500">{`Quedan ${restante} caracteres`}</p>
            )}

            <form
                className="flex shrink-0 items-end gap-2"
                onSubmit={(event) => {
                    event.preventDefault();
                    void send();
                }}
            >
                <Textarea
                    aria-label="Pregunta"
                    rows={1}
                    placeholder="Escribe tu pregunta..."
                    className="min-h-11 resize-none"
                    value={draft}
                    onChange={(event) => setDraft(event.target.value)}
                    onKeyDown={handleKeyDown}
                />
                <Button
                    type="submit"
                    size="icon"
                    aria-label="Enviar"
                    className="min-h-11 min-w-11"
                    disabled={loading || draft.trim() === "" || restante < 0}
                >
                    <Send className="h-4 w-4" />
                </Button>
            </form>
        </section>
    );
}
